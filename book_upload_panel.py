#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
局域网图书上传面板 —— 单文件、仅标准库。

用法:
    python3 book_upload_panel.py [--host 0.0.0.0] [--port 8765] [--dir uploads]
                                 [--download-dir .] [--processed-dir processed]

启动后在局域网内用浏览器访问 http://<本机局域网IP>:8765 即可拖拽上传书籍，
并在页面上直接下载"已上传"、"处理好的小说"以及"可下载目录"里的文件。
上传文件保存在 --dir 指定的目录（默认 ./uploads），重名自动追加序号。
可下载目录由 --download-dir 指定（默认是上传目录的上级目录），只暴露书籍类
扩展名的普通文件。
处理好的小说目录由 --processed-dir 指定（默认 ./processed），在页面上单独列出。
"""

import argparse
import fcntl
import json
import mimetypes
import mmap
import os
import re
import socket
import struct
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, quote, unquote, urlsplit

MAX_FILE_SIZE = 300 * 1024 * 1024          # 单文件 300 MB
MAX_BODY_SIZE = 1024 * 1024 * 1024         # 单次请求 1 GB
CHUNK = 1024 * 1024

ALLOWED_EXT = {
    '.txt', '.epub', '.mobi', '.azw', '.azw3', '.pdf',
    '.zip', '.rar', '.7z', '.cbz', '.cbr',
    '.doc', '.docx', '.md', '.json', '.html',
}

UPLOAD_DIR = os.path.abspath('uploads')
LIBRARY_DIR = os.path.abspath('uploads')   # 可下载目录，main() 中按参数覆盖
PROCESSED_DIR = os.path.abspath('processed')  # 处理好的小说目录，main() 中按参数覆盖
NAME_LOCK = threading.Lock()


# ---------------------------- multipart 解析 ----------------------------

def parse_content_disposition(raw):
    """解析 Content-Disposition，返回 name / filename 等参数。"""
    s = raw.decode('utf-8', 'replace')
    params = {}
    for part in s.split(';')[1:]:
        if '=' not in part:
            continue
        k, v = part.split('=', 1)
        k = k.strip().lower()
        v = v.strip()
        if len(v) >= 2 and v[0] == '"' and v[-1] == '"':
            v = v[1:-1].replace('\\"', '"')
        if k == 'filename*':
            # RFC 5987: UTF-8''%E4%B8%AD%E6%96%87.txt
            params['filename'] = unquote(v.split("''", 1)[-1])
        elif k == 'filename':
            params.setdefault('_raw_filename', v)
        else:
            params[k] = v
    if 'filename' not in params and '_raw_filename' in params:
        params['filename'] = params['_raw_filename']
    return params


def sanitize_filename(name):
    name = name.replace('\\', '/').split('/')[-1]
    name = re.sub(r'[\x00-\x1f\x7f]', '', name).strip().strip('.')
    if not name:
        name = 'unnamed'
    if len(name) > 180:
        stem, ext = os.path.splitext(name)
        name = stem[:180 - len(ext)] + ext
    return name


def copy_range(mm, start, end, dest_path):
    with open(dest_path, 'wb') as out:
        while start < end:
            piece = mm[start:min(start + CHUNK, end)]
            out.write(piece)
            start += len(piece)


def process_multipart(tmp_path, boundary):
    """解析 multipart body（落盘为临时文件后 mmap 扫描），返回 (saved, rejected)。"""
    saved, rejected = [], []
    boundary_b = boundary.encode('latin-1')
    delim = b'--' + boundary_b

    with open(tmp_path, 'rb') as f:
        size = os.fstat(f.fileno()).st_size
        if size == 0:
            return saved, rejected
        with mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as mm:
            pos = mm.find(delim)
            if pos < 0:
                raise ValueError('multipart boundary not found')
            while True:
                pos += len(delim)
                if mm[pos:pos + 2] == b'--':
                    break
                if mm[pos:pos + 2] == b'\r\n':
                    pos += 2
                else:
                    nl = mm.find(b'\r\n', pos)
                    if nl < 0:
                        break
                    pos = nl + 2
                hend = mm.find(b'\r\n\r\n', pos)
                if hend < 0:
                    raise ValueError('bad multipart headers')
                header_block = mm[pos:hend]
                data_start = hend + 4
                nxt = mm.find(b'\r\n' + delim, data_start)
                if nxt < 0:
                    raise ValueError('unterminated multipart part')
                data_end = nxt

                headers = {}
                for line in header_block.split(b'\r\n'):
                    if b':' in line:
                        k, v = line.split(b':', 1)
                        headers[k.strip().lower()] = v.strip()
                disp = parse_content_disposition(headers.get(b'content-disposition', b''))
                filename = disp.get('filename')
                field = disp.get('name', '')

                # 非文件字段（例如普通表单值）直接跳过
                if filename is not None:
                    safe = sanitize_filename(filename)
                    ext = os.path.splitext(safe)[1].lower()
                    length = data_end - data_start
                    if ext not in ALLOWED_EXT:
                        rejected.append({
                            'name': safe,
                            'reason': f'不支持的文件类型（{ext or "无扩展名"}）',
                        })
                    elif length == 0:
                        rejected.append({'name': safe, 'reason': '空文件'})
                    elif length > MAX_FILE_SIZE:
                        rejected.append({
                            'name': safe,
                            'reason': f'超过单文件上限 {MAX_FILE_SIZE // 1024 // 1024} MB',
                        })
                    else:
                        dest = allocate_path(safe)
                        try:
                            copy_range(mm, data_start, data_end, dest)
                            saved.append({
                                'name': os.path.basename(dest),
                                'size': length,
                            })
                        except OSError as exc:
                            try:
                                os.unlink(dest)
                            except OSError:
                                pass
                            rejected.append({'name': safe, 'reason': f'写入失败：{exc}'})
                pos = nxt + 2  # 指向下一个 '--boundary'
    return saved, rejected


def allocate_path(name):
    """生成不冲突的目标路径（原子占位）。"""
    stem, ext = os.path.splitext(name)
    with NAME_LOCK:
        i = 0
        while True:
            cand_name = name if i == 0 else f'{stem} ({i}){ext}'
            cand = os.path.join(UPLOAD_DIR, cand_name)
            try:
                fd = os.open(cand, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
            except FileExistsError:
                i += 1
                continue
            os.close(fd)
            return cand


def list_dir_entries(root):
    """列出目录下可下载的文件（仅允许的扩展名，跳过隐藏文件）。"""
    out = []
    if not root:
        return out
    try:
        with os.scandir(root) as it:
            for e in it:
                if e.name.startswith('.'):
                    continue
                if os.path.splitext(e.name)[1].lower() not in ALLOWED_EXT:
                    continue
                try:
                    if not e.is_file(follow_symlinks=False):
                        continue
                    st = e.stat(follow_symlinks=False)
                except OSError:
                    continue
                out.append({'name': e.name, 'size': st.st_size, 'mtime': int(st.st_mtime)})
    except OSError:
        pass
    out.sort(key=lambda x: x['mtime'], reverse=True)
    return out


def resolve_servable(root, name):
    """把下载请求的文件名解析为 root 下的真实文件；非法或越界返回 None。"""
    if not root or not name or '\x00' in name or name.startswith('.'):
        return None
    if '/' in name or '\\' in name:
        return None
    if os.path.splitext(name)[1].lower() not in ALLOWED_EXT:
        return None
    try:
        root_real = os.path.realpath(root)
        path = os.path.realpath(os.path.join(root_real, name))
    except OSError:
        return None
    if os.path.dirname(path) != root_real or not os.path.isfile(path):
        return None
    return path


def parse_range(header, size):
    """解析单段 Range，返回 (start, end)；None=忽略；'invalid'=不可满足。"""
    if not header:
        return None
    h = header.strip()
    if not h.lower().startswith('bytes='):
        return None
    spec = h[6:].strip()
    if ',' in spec:
        spec = spec.split(',', 1)[0].strip()
    if '-' not in spec:
        return None
    first, last = spec.split('-', 1)
    first, last = first.strip(), last.strip()
    try:
        if first == '':
            suffix = int(last)
            if suffix <= 0:
                return None
            if size <= 0:
                return 'invalid'
            start = max(0, size - suffix)
            end = size - 1
        else:
            start = int(first)
            if start < 0:
                return None
            if last:
                end = int(last)
                if end < start:
                    return None
            else:
                end = size - 1
            if size <= 0 or start >= size:
                return 'invalid'
    except ValueError:
        return None
    return start, min(end, size - 1)


# ---------------------------- HTTP 面板 ----------------------------

PAGE = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>图书上传面板</title>
<style>
:root { color-scheme: dark; --bg:#0f1218; --card:#171b24; --line:#273041;
  --text:#e6e9ef; --muted:#8b94a7; --accent:#4f8cff; --ok:#3fb970; --err:#ff5f5f; }
* { box-sizing: border-box; }
body { margin:0; padding:28px 16px 60px; background:var(--bg); color:var(--text);
  font:15px/1.6 -apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif; }
.wrap { max-width: 860px; margin: 0 auto; }
h1 { font-size: 22px; margin: 0 0 4px; }
.sub { color: var(--muted); font-size: 13px; margin-bottom: 22px; }
.card { background: var(--card); border: 1px solid var(--line); border-radius: 14px;
  padding: 18px; margin-bottom: 16px; }
#drop { border: 2px dashed #33405a; border-radius: 12px; padding: 34px 16px;
  text-align: center; cursor: pointer; transition: .15s; }
#drop.hover { border-color: var(--accent); background: rgba(79,140,255,.08); }
#drop .big { font-size: 16px; margin-bottom: 6px; }
#drop .hint { color: var(--muted); font-size: 12px; }
button { background: var(--accent); color: #fff; border: 0; border-radius: 8px;
  padding: 8px 16px; font-size: 14px; cursor: pointer; }
button.ghost { background: transparent; border: 1px solid var(--line); color: var(--text); }
button:disabled { opacity: .5; cursor: not-allowed; }
.row { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
.progress { height: 8px; border-radius: 4px; background: #242c3a; overflow: hidden;
  margin-top: 12px; display: none; }
.progress > i { display: block; height: 100%; width: 0; background: var(--accent);
  transition: width .1s; }
#status { margin-top: 10px; font-size: 13px; }
#status div { white-space: pre-wrap; word-break: break-all; }
#status .ok { color: var(--ok); }
#status .err { color: var(--err); }
table { width: 100%; border-collapse: collapse; font-size: 13px; }
th, td { text-align: left; padding: 8px 6px; border-bottom: 1px solid var(--line); }
th { color: var(--muted); font-weight: 500; }
td.size, td.time { white-space: nowrap; color: var(--muted); }
.empty { color: var(--muted); text-align: center; padding: 18px 0; }
.dl { display: inline-block; padding: 2px 10px; border: 1px solid var(--line); border-radius: 6px;
  color: var(--text); text-decoration: none; font-size: 12px; white-space: nowrap; }
.dl:hover { border-color: var(--accent); color: var(--accent); }
</style>
</head>
<body>
<div class="wrap">
  <h1>图书上传面板</h1>
  <div class="sub">局域网服务 · 拖拽或选择文件上传，支持多选下载</div>

  <div class="card">
    <div id="drop">
      <div class="big">把书拖到这里，或点击选择文件</div>
      <div class="hint">支持 .txt .epub .mobi .azw3 .pdf .zip .rar .7z .cbz .cbr .doc .docx .md · 单文件最大 __MAX_MB__ MB</div>
    </div>
    <input id="file" type="file" multiple hidden
      accept=".txt,.epub,.mobi,.azw,.azw3,.pdf,.zip,.rar,.7z,.cbz,.cbr,.doc,.docx,.md,.json,.html">
    <div class="progress" id="prog"><i></i></div>
    <div id="status"></div>
  </div>

  <div class="card">
    <div class="row" style="justify-content:space-between">
      <strong>已上传</strong>
      <button class="ghost" id="refresh" type="button">刷新</button>
    </div>
    <table>
      <thead><tr><th>文件名</th><th>大小</th><th>时间</th><th>操作</th></tr></thead>
      <tbody id="list"><tr><td colspan="4" class="empty">加载中…</td></tr></tbody>
    </table>
  </div>

  <div class="card" id="procCard">
    <div class="row" style="justify-content:space-between">
      <strong>处理好的小说</strong>
      <button class="ghost" id="refresh3" type="button">刷新</button>
    </div>
    <table>
      <thead><tr><th>文件名</th><th>大小</th><th>时间</th><th>操作</th></tr></thead>
      <tbody id="procList"><tr><td colspan="4" class="empty">加载中…</td></tr></tbody>
    </table>
  </div>

  <div class="card" id="libCard">
    <div class="row" style="justify-content:space-between">
      <strong>可下载文件</strong>
      <button class="ghost" id="refresh2" type="button">刷新</button>
    </div>
    <table>
      <thead><tr><th>文件名</th><th>大小</th><th>时间</th><th>操作</th></tr></thead>
      <tbody id="libList"><tr><td colspan="4" class="empty">加载中…</td></tr></tbody>
    </table>
  </div>
</div>
<script>
const MAX_MB = __MAX_MB__;
const drop = document.getElementById('drop');
const input = document.getElementById('file');
const prog = document.getElementById('prog');
const bar = prog.querySelector('i');
const statusEl = document.getElementById('status');
const listEl = document.getElementById('list');
const libCard = document.getElementById('libCard');
const libList = document.getElementById('libList');
const procCard = document.getElementById('procCard');
const procList = document.getElementById('procList');

function fmtSize(n) {
  if (n < 1024) return n + ' B';
  if (n < 1048576) return (n/1024).toFixed(1) + ' KB';
  if (n < 1073741824) return (n/1048576).toFixed(1) + ' MB';
  return (n/1073741824).toFixed(2) + ' GB';
}
function fmtTime(t) {
  const d = new Date(t * 1000);
  const p = x => String(x).padStart(2, '0');
  return `${d.getFullYear()}-${p(d.getMonth()+1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}`;
}
function setStatus(text, cls) {
  const div = document.createElement('div');
  if (cls) div.className = cls;
  div.textContent = text;
  statusEl.textContent = '';
  statusEl.appendChild(div);
}
function renderRows(el, files, source) {
  if (!files.length) {
    el.innerHTML = '<tr><td colspan="4" class="empty">还没有文件</td></tr>';
    return;
  }
  el.innerHTML = '';
  for (const f of files) {
    const tr = document.createElement('tr');
    const td1 = document.createElement('td'); td1.textContent = f.name;
    const td2 = document.createElement('td'); td2.className = 'size'; td2.textContent = fmtSize(f.size);
    const td3 = document.createElement('td'); td3.className = 'time'; td3.textContent = fmtTime(f.mtime);
    const td4 = document.createElement('td');
    const a = document.createElement('a');
    a.className = 'dl';
    a.textContent = '下载';
    a.href = '/api/download?' + new URLSearchParams({ source, name: f.name }).toString();
    a.download = f.name;
    td4.appendChild(a);
    tr.append(td1, td2, td3, td4);
    el.appendChild(tr);
  }
}
async function refresh() {
  try {
    const r = await fetch('/api/files');
    const data = await r.json();
    renderRows(listEl, data.files || [], 'uploads');
    if (data.library_same) {
      libCard.hidden = true;
    } else {
      libCard.hidden = false;
      renderRows(libList, data.library || [], 'library');
    }
    if (data.processed_same) {
      procCard.hidden = true;
    } else {
      procCard.hidden = false;
      renderRows(procList, data.processed || [], 'processed');
    }
  } catch (e) {
    listEl.innerHTML = '<tr><td colspan="4" class="empty">读取失败</td></tr>';
  }
}
function upload(files) {
  if (!files.length) return;
  const fd = new FormData();
  for (const f of files) fd.append('files', f, f.name);
  prog.style.display = 'block';
  bar.style.width = '0%';
  setStatus(`正在上传 ${files.length} 个文件…`);
  const xhr = new XMLHttpRequest();
  xhr.open('POST', '/api/upload');
  xhr.upload.onprogress = e => {
    if (e.lengthComputable) {
      const pct = Math.round(e.loaded / e.total * 100);
      bar.style.width = pct + '%';
      setStatus(`正在上传… ${pct}%  (${fmtSize(e.loaded)} / ${fmtSize(e.total)})`);
    }
  };
  xhr.onload = () => {
    let data = null;
    try { data = JSON.parse(xhr.responseText); } catch (e) {}
    if (xhr.status === 200 && data && data.ok) {
      statusEl.textContent = '';
      for (const s of (data.saved || [])) {
        const d = document.createElement('div');
        d.className = 'ok';
        d.textContent = `✓ ${s.name}  (${fmtSize(s.size)})`;
        statusEl.appendChild(d);
      }
      for (const x of (data.rejected || [])) {
        const d = document.createElement('div');
        d.className = 'err';
        d.textContent = `✗ ${x.name}：${x.reason}`;
        statusEl.appendChild(d);
      }
      if (!statusEl.children.length) setStatus('上传完成', 'ok');
    } else if (data && data.error) {
      setStatus('上传失败：' + data.error, 'err');
    } else {
      setStatus('上传失败：HTTP ' + xhr.status, 'err');
    }
    prog.style.display = 'none';
    refresh();
  };
  xhr.onerror = () => {
    prog.style.display = 'none';
    setStatus('上传失败：网络错误', 'err');
  };
  xhr.send(fd);
}
drop.addEventListener('click', () => input.click());
input.addEventListener('change', () => { upload(input.files); input.value = ''; });
drop.addEventListener('dragover', e => { e.preventDefault(); drop.classList.add('hover'); });
drop.addEventListener('dragleave', () => drop.classList.remove('hover'));
drop.addEventListener('drop', e => {
  e.preventDefault();
  drop.classList.remove('hover');
  upload(e.dataTransfer.files);
});
['dragover', 'drop'].forEach(ev => {
  window.addEventListener(ev, e => e.preventDefault());
});
document.getElementById('refresh').addEventListener('click', refresh);
document.getElementById('refresh2').addEventListener('click', refresh);
document.getElementById('refresh3').addEventListener('click', refresh);
refresh();
</script>
</body>
</html>
"""


class Handler(BaseHTTPRequestHandler):
    server_version = 'BookUpload/1.0'
    protocol_version = 'HTTP/1.1'

    # ---- 响应工具 ----
    def _send(self, status, body=b'', ctype='text/plain; charset=utf-8', close=False):
        if isinstance(body, str):
            body = body.encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        if close:
            self.send_header('Connection', 'close')
            self.close_connection = True
        self.end_headers()
        if body:
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError):
                pass

    def _json(self, status, obj, close=False):
        self._send(status, json.dumps(obj, ensure_ascii=False).encode('utf-8'),
                   'application/json; charset=utf-8', close=close)

    def _serve_file(self, path, name, head_only=False):
        """流式发送文件，支持单段 Range 断点续传。"""
        try:
            size = os.path.getsize(path)
        except OSError:
            self._send(404, 'file not found')
            return
        rng = parse_range(self.headers.get('Range'), size)
        if rng == 'invalid':
            self.send_response(416)
            self.send_header('Content-Range', f'bytes */{size}')
            self.send_header('Content-Length', '0')
            self.end_headers()
            return
        if isinstance(rng, tuple):
            start, end = rng
            status = 206
        else:
            start, end = 0, size - 1
            status = 200
        length = end - start + 1 if size else 0
        ctype = mimetypes.guess_type(name)[0] or 'application/octet-stream'
        if ctype.startswith('text/') or ctype in ('application/json', 'application/xhtml+xml'):
            ctype += '; charset=utf-8'
        ascii_name = (name.encode('ascii', 'replace').decode('ascii')
                      .replace('"', "'").replace('\\', '_'))
        self.send_response(status)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(length))
        self.send_header('Accept-Ranges', 'bytes')
        if status == 206:
            self.send_header('Content-Range', f'bytes {start}-{end}/{size}')
        self.send_header('Content-Disposition',
                         f"attachment; filename=\"{ascii_name}\"; "
                         f"filename*=UTF-8''{quote(name, safe='')}")
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.end_headers()
        if head_only or length <= 0:
            return
        try:
            with open(path, 'rb') as f:
                f.seek(start)
                remaining = length
                while remaining > 0:
                    piece = f.read(min(CHUNK, remaining))
                    if not piece:
                        break
                    self.wfile.write(piece)
                    remaining -= len(piece)
        except (BrokenPipeError, ConnectionResetError):
            self.close_connection = True

    def _download_target(self, qs):
        source = (qs.get('source') or ['uploads'])[0]
        name = (qs.get('name') or [''])[0]
        if source == 'library':
            root = LIBRARY_DIR
        elif source == 'processed':
            root = PROCESSED_DIR
        elif source == 'uploads':
            root = UPLOAD_DIR
        else:
            return None, None
        return resolve_servable(root, name), name

    # ---- 路由 ----
    def do_GET(self):
        parsed = urlsplit(self.path)
        path = parsed.path
        qs = parse_qs(parsed.query)
        if path in ('/', '/index.html'):
            page = PAGE.replace('__MAX_MB__', str(MAX_FILE_SIZE // 1024 // 1024))
            self._send(200, page, 'text/html; charset=utf-8')
        elif path == '/api/files':
            uploads = list_dir_entries(UPLOAD_DIR)
            same = os.path.realpath(LIBRARY_DIR) == os.path.realpath(UPLOAD_DIR)
            library = uploads if same else list_dir_entries(LIBRARY_DIR)
            processed = list_dir_entries(PROCESSED_DIR)
            processed_same = os.path.realpath(PROCESSED_DIR) in (
                os.path.realpath(UPLOAD_DIR), os.path.realpath(LIBRARY_DIR))
            self._json(200, {
                'files': uploads, 'library': library, 'library_same': same,
                'processed': processed, 'processed_same': processed_same,
            })
        elif path == '/api/download':
            target, name = self._download_target(qs)
            if not target:
                self._send(404, 'file not found or not downloadable')
            else:
                self._serve_file(target, name)
        elif path == '/health':
            self._json(200, {'ok': True})
        else:
            self._send(404, 'not found')

    def do_HEAD(self):
        parsed = urlsplit(self.path)
        if parsed.path == '/api/download':
            target, name = self._download_target(parse_qs(parsed.query))
            if target:
                self._serve_file(target, name, head_only=True)
            else:
                self._send(404, 'file not found or not downloadable')
        else:
            self._send(404, 'not found')

    def do_POST(self):
        path = self.path.split('?', 1)[0]
        if path != '/api/upload':
            self._send(404, 'not found', close=True)
            return

        ctype = self.headers.get('Content-Type', '')
        if not ctype.lower().startswith('multipart/form-data'):
            self._json(400, {'ok': False, 'error': '需要 multipart/form-data'}, close=True)
            return
        m = re.search(r'boundary=(?:"([^"]+)"|([^;]+))', ctype)
        if not m:
            self._json(400, {'ok': False, 'error': '缺少 boundary'}, close=True)
            return
        boundary = (m.group(1) or m.group(2)).strip()

        try:
            length = int(self.headers.get('Content-Length', '0') or 0)
        except ValueError:
            length = 0
        if length <= 0:
            self._json(411, {'ok': False, 'error': '缺少 Content-Length'}, close=True)
            return
        if length > MAX_BODY_SIZE:
            self._json(413, {'ok': False, 'error': '请求体过大'}, close=True)
            return

        tmp_path = None
        try:
            fd, tmp_path = tempfile.mkstemp(prefix='.upload-', suffix='.part', dir=UPLOAD_DIR)
            remaining = length
            with os.fdopen(fd, 'wb') as tf:
                while remaining > 0:
                    chunk = self.rfile.read(min(CHUNK, remaining))
                    if not chunk:
                        raise ConnectionError('客户端提前断开连接')
                    tf.write(chunk)
                    remaining -= len(chunk)

            saved, rejected = process_multipart(tmp_path, boundary)
            self._json(200, {'ok': True, 'saved': saved, 'rejected': rejected})
        except Exception as exc:  # noqa: BLE001
            self._json(500, {'ok': False, 'error': f'上传处理失败：{exc}'}, close=True)
        finally:
            if tmp_path:
                try:
                    os.unlink(tmp_path)
                except OSError:
                    pass

    def log_message(self, fmt, *args):
        print(f'[{time.strftime("%H:%M:%S")}] {self.address_string()} {fmt % args}', flush=True)


# ---------------------------- 启动 ----------------------------

def iface_ip(name):
    """取指定网卡的 IPv4 地址（Linux ioctl）。"""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        res = fcntl.ioctl(s.fileno(), 0x8915, struct.pack('256s', name[:15].encode()))
        return socket.inet_ntoa(res[20:24])
    except OSError:
        return None
    finally:
        s.close()


def lan_ips():
    """返回非回环 IPv4 列表，默认路由网卡排在最前。"""
    default_if = None
    try:
        with open('/proc/net/route', encoding='ascii') as f:
            next(f, None)
            for line in f:
                cols = line.split()
                if len(cols) >= 8 and cols[1] == '00000000' and cols[7] == '00000000':
                    default_if = cols[0]
                    break
    except OSError:
        pass

    ips = []
    try:
        for _, name in sorted(socket.if_nameindex(), key=lambda x: x[1] != default_if):
            ip = iface_ip(name)
            if ip and not ip.startswith('127.') and ip not in ips:
                ips.append(ip)
    except OSError:
        pass
    return ips


def main():
    global UPLOAD_DIR, LIBRARY_DIR, PROCESSED_DIR
    ap = argparse.ArgumentParser(description='局域网图书上传面板')
    ap.add_argument('--host', default='0.0.0.0', help='监听地址，默认 0.0.0.0（局域网可访问）')
    ap.add_argument('--port', type=int, default=8765, help='监听端口，默认 8765')
    ap.add_argument('--dir', default='uploads', help='上传文件保存目录，默认 ./uploads')
    ap.add_argument('--download-dir', default='',
                    help='可下载目录，默认是上传目录的上级目录')
    ap.add_argument('--processed-dir', default='processed',
                    help='处理好的小说目录，默认 ./processed')
    args = ap.parse_args()

    UPLOAD_DIR = os.path.abspath(args.dir)
    os.makedirs(UPLOAD_DIR, exist_ok=True)
    LIBRARY_DIR = os.path.abspath(args.download_dir) if args.download_dir \
        else os.path.dirname(UPLOAD_DIR)
    PROCESSED_DIR = os.path.abspath(args.processed_dir)
    os.makedirs(PROCESSED_DIR, exist_ok=True)

    httpd = ThreadingHTTPServer((args.host, args.port), Handler)
    print('图书上传面板已启动', flush=True)
    print(f'保存目录: {UPLOAD_DIR}', flush=True)
    print(f'下载目录: {LIBRARY_DIR}', flush=True)
    print(f'已处理目录: {PROCESSED_DIR}', flush=True)
    if args.host in ('0.0.0.0', ''):
        for ip in lan_ips():
            print(f'局域网访问: http://{ip}:{args.port}', flush=True)
        print(f'本机访问:   http://127.0.0.1:{args.port}', flush=True)
    else:
        print(f'访问地址:   http://{args.host}:{args.port}', flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print('\n收到 Ctrl+C，正在关闭…', flush=True)
    finally:
        httpd.server_close()


if __name__ == '__main__':
    main()
