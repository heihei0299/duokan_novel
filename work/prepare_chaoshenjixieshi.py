# -*- coding: utf-8 -*-
"""把上传的《超神机械师》EPUB 解析为 book.json（供 epub_builder.py 使用）。

源 EPUB 的 OEBPS/chapter0.html 是 EasyPub 生成的简介页（h2"序" + 书名/作者/
内容简介），这里把其中的简介段落抽为 intro，不当作正文章节。
chapter1 起是卷首页与章节页，卷首页无正文段落。
"""
import html
import json
import os
import re
import zipfile

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(BASE, 'uploads', '超神机械师_齐佩甲_z_library_sk,_1lib_sk,_z_lib_sk.epub')
OUT_DIR = os.path.join(BASE, 'work', 'chaoshenjixieshi')
OUT = os.path.join(OUT_DIR, 'book.json')

VOL_RE = re.compile(r'^第\s*([零〇一二两三四五六七八九十百千万亿0-9]+)\s*卷\s*(.*)$')
CHAP_RE = re.compile(r'^第\s*([零〇一二两三四五六七八九十百千万亿0-9]+)\s*章\s*(.*)$')

CN_DIGITS = {'零': 0, '〇': 0, '一': 1, '二': 2, '两': 2, '三': 3, '四': 4,
             '五': 5, '六': 6, '七': 7, '八': 8, '九': 9}
CN_UNITS = {'十': 10, '百': 100, '千': 1000}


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
            raise ValueError('无法解析编号: %r' % s)
    return total + section + num


def text_of(fragment):
    s = re.sub(r'<[^>]+>', '', fragment)
    s = html.unescape(s).replace('\xa0', ' ')
    return s.strip().lstrip('\u3000 ').strip()


def split_ps(data):
    return [text_of(x) for x in re.findall(r'<p[^>]*>(.*?)</p>', data, re.S)]


def main():
    z = zipfile.ZipFile(SRC)
    opf = z.read('OEBPS/content.opf').decode('utf-8-sig')

    m = re.search(r'<dc:title>(.*?)</dc:title>', opf, re.S)
    title = html.unescape(m.group(1)).strip()
    m = re.search(r'<dc:creator[^>]*>(.*?)</dc:creator>', opf, re.S)
    author = html.unescape(m.group(1)).strip()

    chapter_items = []
    for href in re.findall(r'<item[^>]*href="([^"]+)"', opf):
        cm = re.match(r'^chapter(\d+)\.html$', href)
        if cm:
            chapter_items.append((int(cm.group(1)), href))
    chapter_items.sort()
    assert chapter_items and chapter_items[0][0] == 0, '源 EPUB 章节列表异常'

    # 简介页（chapter0.html）
    p0 = [p for p in split_ps(z.read('OEBPS/' + chapter_items[0][1]).decode('utf-8-sig')) if p]
    k = next(i for i, p in enumerate(p0) if p.rstrip('：:') == '内容简介')
    intro = p0[k + 1:]
    assert intro, '未从简介页取到内容简介'

    volumes = []
    current = None
    for idx, href in chapter_items[1:]:
        data = z.read('OEBPS/' + href).decode('utf-8-sig')
        hm = re.search(r'<h2[^>]*>(.*?)</h2>', data, re.S)
        heading = text_of(hm.group(1)) if hm else ''
        paras = [p for p in split_ps(data) if p]
        if not paras:
            vm = VOL_RE.match(heading)
            assert vm, '非卷首页的章节无正文: chapter%d %r' % (idx, heading)
            current = {'title': '第%s卷' % vm.group(1), 'name': vm.group(2).strip(),
                       'chapters': []}
            volumes.append(current)
            continue
        cm = CHAP_RE.match(heading)
        assert cm, '无法解析章节标题: chapter%d %r' % (idx, heading)
        if current is None:
            current = {'title': '', 'name': '', 'chapters': []}
            volumes.append(current)
        current['chapters'].append({
            'num': cn2int(cm.group(1)),
            'title': cm.group(2).strip(),
            'heading': heading,
            'paras': paras,
        })

    for v in volumes:
        assert v['chapters'], '卷没有章节: %r' % v['title']

    book = {
        'title': title,
        'author': author,
        'intro': intro,
        'subjects': ['科幻', '星际', '游戏'],
        'volumes': volumes,
    }

    os.makedirs(OUT_DIR, exist_ok=True)
    with open(OUT, 'w', encoding='utf-8') as f:
        json.dump(book, f, ensure_ascii=False)

    chapters = [c for v in volumes for c in v['chapters']]
    chars = sum(len(p) for c in chapters for p in c['paras'])
    print('title=%s author=%s' % (title, author))
    print('volumes=%d chapters=%d paras=%d chars=%d' % (
        len(volumes), len(chapters), sum(len(c['paras']) for c in chapters), chars))
    print('volumes:', [(v['title'], v['name'], len(v['chapters'])) for v in volumes])
    print('intro paras=%d first=%r' % (len(intro), intro[0][:40]))
    print('first: %s | last: %s' % (chapters[0]['heading'], chapters[-1]['heading']))
    print('bytes=%d -> %s' % (os.path.getsize(OUT), OUT))


if __name__ == '__main__':
    main()
