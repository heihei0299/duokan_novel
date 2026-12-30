# -*- coding: utf-8 -*-
"""把上传的《盗天仙途》TXT 解析为 book.json（供 epub_builder.py 使用）。"""
import json
import os
import re

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(BASE, 'uploads', '盗天仙途.txt')
OUT_DIR = os.path.join(BASE, 'work', 'daotianxiantu')
OUT = os.path.join(OUT_DIR, 'book.json')

CN_DIGITS = {'零': 0, '〇': 0, '一': 1, '二': 2, '两': 2, '三': 3, '四': 4,
             '五': 5, '六': 6, '七': 7, '八': 8, '九': 9}
CN_UNITS = {'十': 10, '百': 100, '千': 1000}
CHAP_RE = re.compile(r'^第\s*([零〇一二两三四五六七八九十百千万亿0-9]+)\s*章[\s:：、．.\-]*(.*)$')
VOL_RE = re.compile(r'^第\s*([零〇一二两三四五六七八九十百千万亿0-9]+)\s*卷[\s:：、．.\-]*(.*)$')
TITLE_RES = (
    re.compile(r'^《(.+?)》\s*[-—]\s*作\s*者\s*[：:]\s*(.+?)\s*$'),
    re.compile(r'^(.+?)\s+作\s*者\s*[：:]\s*(.+?)\s*$'),
)
SECTION_MARKERS = {'正文'}


def cn2int(s):
    s = s.strip()
    if s.isdigit():
        return int(s)
    total = section = num = 0
    for ch in s:
        if ch in CN_DIGITS:
            num = CN_DIGITS[ch]
        elif ch in CN_UNITS:
            u = CN_UNITS[ch]
            if num == 0:
                num = 1
            section += num * u
            num = 0
        elif ch == '万':
            total += (section + num) * 10000
            section = num = 0
        elif ch == '亿':
            total = (total + section + num) * 100000000
            section = num = 0
        else:
            raise ValueError('无法解析章节号: %r' % s)
    return total + section + num


def ad_line(t):
    """站内上传声明 / 广告行（不能出现在成书可见文本里）。"""
    low = t.lower()
    if 'www.' in low or 'http' in low:
        return True
    if t.startswith('声明：') or re.match(r'^-{5,}', t):
        return True
    if t.startswith('====') or '更多精校小说' in t or 'zxcs.me' in t:
        return True
    return False


def structural_event(raw):
    """仅识别顶格的卷/章/序标题；正文段落均带全角缩进。"""
    if raw != raw.lstrip():
        return None
    s = raw.strip()
    if s == '序':
        return ('chapter', 1, '序', '序')
    if s in SECTION_MARKERS:
        return None
    m = VOL_RE.match(s)
    if m:
        return ('volume', '第%s卷' % m.group(1), m.group(2).strip())
    m = CHAP_RE.match(s)
    if m:
        num = cn2int(m.group(1))
        ctitle = m.group(2).strip()
        heading = ('第%d章 %s' % (num, ctitle) if ctitle else '第%d章' % num)
        return ('chapter', num, ctitle, heading)
    return None


def main():
    lines = open(SRC, 'rb').read().decode('gb18030').splitlines()

    title = author = None
    for l in lines[:30]:
        t = l.strip()
        if not t:
            continue
        for rx in TITLE_RES:
            m = rx.match(t)
            if m:
                title, author = m.group(1).strip(), m.group(2).strip()
                break
        if title:
            break
    assert title and author, (title, author)

    intro = []
    for i, l in enumerate(lines[:60]):
        if l.strip().startswith('内容简介'):
            for l2 in lines[i + 1:]:
                t = l2.strip()
                if not t:
                    continue
                if t in SECTION_MARKERS or structural_event(l2):
                    break
                intro.append(t.lstrip('\u3000 ').strip())
            break

    events = []
    for i, l in enumerate(lines):
        ev = structural_event(l)
        if ev:
            events.append((i, ev))
    assert events, '未找到章节标题'

    volumes = []
    current = {'title': '', 'name': '', 'chapters': []}
    for k, (si, ev) in enumerate(events):
        if ev[0] == 'volume':
            if current['chapters']:
                volumes.append(current)
            current = {'title': ev[1], 'name': ev[2], 'chapters': []}
            continue
        _, num, ctitle, heading = ev
        ei = events[k + 1][0] if k + 1 < len(events) else len(lines)
        paras = []
        for l in lines[si + 1:ei]:
            t = l.strip()
            if not t or ad_line(t):
                continue
            paras.append(t.lstrip('\u3000 ').strip())
        assert paras, '空章节: line %d %r' % (si + 1, lines[si])
        current['chapters'].append({
            'num': num,
            'title': ctitle,
            'heading': heading,
            'paras': paras,
        })
    if current['chapters']:
        volumes.append(current)

    # 末章的"（全书完）"行归末章，之后若还有正文则单独成附言
    afterword = None
    last = volumes[-1]['chapters'][-1]
    marker_at = next((i for i, p in enumerate(last['paras']) if '（全书完）' in p), None)
    assert marker_at is not None, '未找到全书完标记'
    tail = last['paras'][marker_at + 1:]
    last['paras'] = last['paras'][:marker_at + 1]
    if tail:
        afterword = {'title': '附言', 'paras': tail}

    book = {
        'title': title,
        'author': author,
        'intro': intro,
        'subjects': ['仙侠', '东方玄幻', '修真'],
        'volumes': volumes,
    }
    if afterword:
        book['afterword'] = afterword

    os.makedirs(OUT_DIR, exist_ok=True)
    with open(OUT, 'w', encoding='utf-8') as f:
        json.dump(book, f, ensure_ascii=False)

    chapters = [c for v in volumes for c in v['chapters']]
    chars = sum(len(p) for c in chapters for p in c['paras'])
    print('title=%s author=%s' % (title, author))
    print('intro_paras=%d volumes=%d chapters=%d paras=%d chars=%d' % (
        len(intro), len(volumes), len(chapters),
        sum(len(c['paras']) for c in chapters), chars))
    print('volumes: %s' % [(v['title'], v['name'], len(v['chapters'])) for v in volumes])
    print('first: %s | last: %s' % (chapters[0]['heading'], chapters[-1]['heading']))
    print('afterword:', afterword)
    print('bytes=%d -> %s' % (os.path.getsize(OUT), OUT))


if __name__ == '__main__':
    main()
