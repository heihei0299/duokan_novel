# -*- coding: utf-8 -*-
"""把上传的《唯我独尊》TXT 解析为 book.json（供 epub_builder.py 使用）。"""
import json
import os
import re

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(BASE, 'uploads', '唯我独尊_小刀锋利_z_library_sk,_1lib_sk,_z_lib_sk（1）.txt')
OUT_DIR = os.path.join(BASE, 'work', 'wowoduzun')
OUT = os.path.join(OUT_DIR, 'book.json')

CN_DIGITS = {'零': 0, '〇': 0, '一': 1, '二': 2, '两': 2, '三': 3, '四': 4,
             '五': 5, '六': 6, '七': 7, '八': 8, '九': 9}
CN_UNITS = {'十': 10, '百': 100, '千': 1000}
CHAP_RE = re.compile(r'^\s*第\s*([零〇一二两三四五六七八九十百千万亿0-9]+)\s*章[\s:：、．.\-]*(.*)$')
VOL_RE = re.compile(r'^\s*第\s*([零〇一二两三四五六七八九十百千万亿0-9]+)\s*卷')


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


def main():
    raw = open(SRC, 'rb').read()
    text = raw.decode('gb18030')
    lines = text.splitlines()

    title = None
    author = None
    for l in lines[:20]:
        t = l.strip()
        m = re.match(r'^《(.+?)》$', t)
        if m and not title:
            title = m.group(1).strip()
        m = re.match(r'^作\s*者[：:]\s*(.+)$', t)
        if m and not author:
            author = m.group(1).strip()
    assert title and author, (title, author)

    # 内容简介：从"内容简介"到第一个章节标题之前
    chap_idx = [i for i, l in enumerate(lines) if CHAP_RE.match(l)]
    intro_idx = next(i for i, l in enumerate(lines) if l.strip() == '内容简介')
    intro = []
    for l in lines[intro_idx + 1:chap_idx[0]]:
        t = l.strip()
        if t:
            intro.append(t)

    # 章节
    chapters = []
    expected = 1
    for k, si in enumerate(chap_idx):
        ei = chap_idx[k + 1] if k + 1 < len(chap_idx) else len(lines)
        m = CHAP_RE.match(lines[si])
        num = cn2int(m.group(1))
        ctitle = m.group(2).strip()
        if num != expected:
            raise SystemExit('章节号不连续: 期望 %d 实际 %d (line %d)' % (expected, num, si + 1))
        expected += 1
        paras = [l.strip() for l in lines[si + 1:ei] if l.strip()]
        chapters.append({
            'line': si + 1,
            'num': num,
            'title': ctitle,
            'paras': paras,
            'heading': ('第%d章 %s' % (num, ctitle)).strip(),
        })

    # 结局标记之后是作者的完本附言，单独成节
    afterword = None
    end_mark = '（全书完）'
    last = chapters[-1]
    for i, p in enumerate(last['paras']):
        if end_mark in p:
            tail = last['paras'][i + 1:]
            last['paras'] = last['paras'][:i + 1]
            if tail:
                afterword = {'title': '附言', 'paras': tail}
            break
    assert afterword, '未找到全书完标记'

    book = {
        'title': title,
        'author': author,
        'intro': intro,
        'subjects': ['东方玄幻', '玄幻', '热血'],
        'volumes': [{'line': chap_idx[0] + 1, 'title': '', 'name': '', 'chapters': chapters}],
    }
    if afterword:
        book['afterword'] = afterword

    os.makedirs(OUT_DIR, exist_ok=True)
    with open(OUT, 'w', encoding='utf-8') as f:
        json.dump(book, f, ensure_ascii=False)

    chars = sum(len(p) for c in chapters for p in c['paras'])
    af_chars = sum(len(p) for p in afterword['paras'])
    print('title=%s author=%s' % (title, author))
    print('intro paras=%d, chapters=%d, paras=%d, chars=%d (+afterword %d)' % (
        len(intro), len(chapters), sum(len(c['paras']) for c in chapters), chars, af_chars))
    print('first:', chapters[0]['heading'], '| last:', chapters[-1]['heading'])
    print('bytes=%d -> %s' % (os.path.getsize(OUT), OUT))


if __name__ == '__main__':
    main()
