# -*- coding: utf-8 -*-
"""把上传的《盗天仙途》TXT 解析为 book.json（供 epub_builder.py 使用）。"""
import json
import os
import re

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(BASE, 'uploads', '盗天仙途 (荆轲守) (z-library.sk, 1lib.sk, z-lib.sk).txt')
OUT_DIR = os.path.join(BASE, 'work', 'daotianxiantu')
OUT = os.path.join(OUT_DIR, 'book.json')

CN_DIGITS = {'零': 0, '〇': 0, '一': 1, '二': 2, '两': 2, '三': 3, '四': 4,
             '五': 5, '六': 6, '七': 7, '八': 8, '九': 9}
CN_UNITS = {'十': 10, '百': 100, '千': 1000}
CHAP_RE = re.compile(r'^\s*第\s*([零〇一二两三四五六七八九十百千万亿0-9]+)\s*章[\s:：、．.\-]*(.*)$')
TITLE_RE = re.compile(r'^《(.+?)》\s*[-—]\s*作\s*者\s*[：:]\s*(.+?)\s*$')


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


def main():
    lines = open(SRC, 'rb').read().decode('gb18030').splitlines()

    title = author = None
    for l in lines[:20]:
        m = TITLE_RE.match(l.strip())
        if m:
            title, author = m.group(1).strip(), m.group(2).strip()
            break
    assert title and author, (title, author)

    hits = [(i, CHAP_RE.match(l)) for i, l in enumerate(lines) if CHAP_RE.match(l)]
    assert hits, '未找到章节标题'

    chapters = []
    for k, (si, m) in enumerate(hits):
        ei = hits[k + 1][0] if k + 1 < len(hits) else len(lines)
        num = cn2int(m.group(1))
        ctitle = m.group(2).strip()
        paras = []
        for l in lines[si + 1:ei]:
            t = l.strip()
            if not t or ad_line(t):
                continue
            paras.append(t.lstrip('\u3000 ').strip())
        assert paras, '空章节: line %d %r' % (si + 1, lines[si])
        chapters.append({
            'num': num,
            'title': ctitle,
            'heading': ('第%d章 %s' % (num, ctitle) if ctitle else '第%d章' % num),
            'paras': paras,
        })

    # 末章的"（全书完）"之后是作者附言，单独成节
    afterword = None
    last = chapters[-1]
    for i, p in enumerate(last['paras']):
        if '（全书完）' in p:
            tail = last['paras'][i + 1:]
            last['paras'] = last['paras'][:i + 1]
            if tail:
                afterword = {'title': '附言', 'paras': tail}
            break
    assert afterword, '未找到全书完标记'

    book = {
        'title': title,
        'author': author,
        'intro': [],
        'subjects': ['仙侠', '东方玄幻', '修真'],
        'volumes': [{'title': '', 'name': '', 'chapters': chapters}],
        'afterword': afterword,
    }

    os.makedirs(OUT_DIR, exist_ok=True)
    with open(OUT, 'w', encoding='utf-8') as f:
        json.dump(book, f, ensure_ascii=False)

    chars = sum(len(p) for c in chapters for p in c['paras'])
    print('title=%s author=%s' % (title, author))
    print('chapters=%d paras=%d chars=%d afterword_paras=%d' % (
        len(chapters), sum(len(c['paras']) for c in chapters), chars,
        len(afterword['paras'])))
    print('first: %s | last: %s' % (chapters[0]['heading'], chapters[-1]['heading']))
    print('afterword:', afterword['paras'])
    print('bytes=%d -> %s' % (os.path.getsize(OUT), OUT))


if __name__ == '__main__':
    main()
