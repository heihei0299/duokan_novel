---
name: upload-panel-maintenance
description: "Maintain, run, debug, and test the LAN book upload/download panel (book_upload_panel.py) in this repository, including routes, limits, download Range support, security checks, and safe restart. Use when asked to 改进上传面板/下载功能, fix the panel, or verify uploads/downloads in this project."
---

# Upload panel maintenance

Target: `book_upload_panel.py` at the repository root (`/home/shial/Project/duokan_novel`).
Single-file HTTP server using only the Python standard library; Linux-only network enumeration (`fcntl` ioctl + `/proc/net/route`).

## Layout and runtime

- `--host` default `0.0.0.0`, `--port` default `8765`, `--dir` default `uploads`, `--download-dir` default = parent of the upload dir, `--processed-dir` default `processed` (set in `main()` into globals `UPLOAD_DIR`, `LIBRARY_DIR`, `PROCESSED_DIR`; the upload and processed dirs are created on start).
- Log when started detached: `work/upload_panel.log`. Banner prints LAN URLs (`lan_ips()` orders the default-route NIC first) plus `http://127.0.0.1:<port>`.
- Uploads are streaming: multipart parts go through a temp file scanned with `mmap`; files never loaded whole into memory. Limits: `MAX_FILE_SIZE` 300 MB, `MAX_BODY_SIZE` 1 GB, `CHUNK` 1 MB.
- Allowed extensions (`ALLOWED_EXT`, enforced on upload **and** download): `.txt .epub .mobi .azw .azw3 .pdf .zip .rar .7z .cbz .cbr .doc .docx .md .json .html`.
- Duplicate names become `stem (1).ext`, allocated with `O_EXCL` under a lock (`allocate_path`); names are path-sanitized.
- Download serving (`resolve_servable`, `_serve_file`) only serves regular, non-hidden, allow-listed files whose `realpath` stays inside the selected root (`uploads`, `library`, or `processed`); one-shot `Range` (`parse_range`) returns 206 or 416, `HEAD` returns headers only. Failures are 404/400 JSON — do not leak paths.

## Routes

| Method | Path | Purpose |
|---|---|---|
| GET | `/` | Single-page UI (inline CSS/JS only) |
| GET | `/api/files` | JSON `{files, library, library_same, processed, processed_same}` |
| POST | `/api/upload` | multipart field `files`; JSON `{ok, saved, rejected}` |
| GET/HEAD | `/api/download?source=uploads\|library\|processed&name=...` | streamed download |
| GET | `/health` | `{"ok": true}` |

`PAGE` contains the literal token `__MAX_MB__`, replaced with `MAX_FILE_SIZE // 1024 // 1024` in `do_GET`. Keep both in sync when limits change. The page's JS posts to `/api/upload` and builds `/api/download` URLs with `URLSearchParams({source, name})`; update JS whenever an endpoint changes.

The page renders three lists: 已上传 (`files`), 处理好的小说 (`processed`), and 可下载文件 (`library`). `library_same` / `processed_same` hide a card when its directory resolves to the upload dir or another listed root. Generated 《…（多看适配）<YYMMDD>.epub》 files belong in `processed/` and are listed only in its own section.

## Start / restart (safe)

```bash
python3 -m py_compile book_upload_panel.py
setsid nohup python3 book_upload_panel.py --port 8765 --dir uploads --download-dir . \
  --processed-dir processed \
  > work/upload_panel.log 2>&1 < /dev/null &
sleep 1; cat work/upload_panel.log
```

- Never run `pkill -f book_upload_panel.py` inside a chat shell: the shell's own command line matches the pattern and the shell kills itself (SIGTERM). A `pgrep -f` pattern can also match the same shell when that command line contains the script name (for example `py_compile` or the start command), so resolve the listener PID from `ss -ltnp | grep ':8765'` and kill that PID.
- Check the port with `ss -ltn | grep ':8765'` before starting; wait briefly after kill.
- Pass `--download-dir .` when the page must offer repo-root files (source TXT/ZIP, docs); the generated EPUBs are served from `--processed-dir` instead.

## Verification checklist (run after every change)

1. `python3 -m py_compile book_upload_panel.py`.
2. `curl -s http://127.0.0.1:8765/health` → `{"ok": true}`.
3. Page: `GET /` returns 200; contains the download UI; contains no unreplaced `__...__` token (check `__MAX_MB__` was replaced).
4. `GET /api/files` JSON parses; `processed` lists the expected 《…（多看适配）<YYMMDD>.epub》 files, `library` no longer lists them, and `library_same` / `processed_same` are correct.
5. Upload a temp file → appears in `saved`; reject a bad extension (`bad.exe`) → `rejected` with reason. Delete the test file from `uploads/` afterwards (the directory is git-ignored, but keep it clean).
6. Download must be byte-identical to source for `source=uploads`, `source=library`, and `source=processed` with Chinese filenames (use `urllib.parse.urlencode`).
7. `Range: bytes=100-199` → 206 with `Content-Range` and correct bytes; suffix range; out-of-range → 416; `HEAD` → 200 with length and empty body.
8. Traversal and whitelist rejection for every source: `../etc/passwd`, `book_upload_panel.py`, a directory name, absolute path, unknown source, unknown extension → 404/400, never file content.

Run checks in a throwaway python3 script via `bash`, comparing downloaded bytes with the local files; clean `/tmp` test inputs and `uploads/` test outputs afterwards.

## Editing rules

- Stay stdlib-only; do not add frameworks, CDNs, or external JS/CSS.
- Preserve both upload and download capabilities and the single-page UI; new features must keep the paths encoded (`source` + `name`) and the allowlist validated on the server side.
- Keep `resolve_servable` constraints (inside-root, regular file, no hidden, allow-listed) intact when routing `uploads`, `library`, and `processed`.
- Keep response streaming and Range support; do not buffer entire files in memory.
- The panel has no authentication by design; default binding stays `0.0.0.0` for LAN use. Do not present its URL outside the LAN.
- Committed files are source only (`.gitignore` ignores uploads, logs, data, and EPUBs). Do not commit test files or generated books; commit only when the user asks.
