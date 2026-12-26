# -*- coding: utf-8 -*-
import re, json

SRC = '/home/shial/Project/duokan_novel/武神风暴_校对版.txt'
OUT = '/home/shial/Project/duokan_novel/work/book.json'

raw = open(SRC, 'rb').read().decode('gb18030')
lines = raw.splitlines()

chap_re = re.compile(r'^第([0-9]+)章\s*(.*)$')
vol_re = re.compile(r'^第([一二三四五六七八九十百零〇0-9]+)卷[：:]\s*(.*)$')

# front matter: title, author, intro
title = '武神风暴'
author = '实验小白鼠'
intro = []
intro_start = None
for i, l in enumerate(lines[:60]):
    if l.strip().startswith('内容简介'):
        intro_start = i
        break
if intro_start is not None:
    for l in lines[intro_start+1:]:
        t = l.strip()
        if not t:
            if intro:
                break
            continue
        if vol_re.match(t) or chap_re.match(t):
            break
        intro.append(t.lstrip('\u3000 ').strip())

# collect headings
volumes = []
chapters = []
afterword_line = None
for i, l in enumerate(lines):
    t = l.strip()
    vm = vol_re.match(t)
    if vm:
        volumes.append({'line': i, 'title': '第%s卷' % vm.group(1), 'name': vm.group(2).strip(), 'chapters': []})
        continue
    cm = chap_re.match(t)
    if cm:
        chapters.append({'line': i, 'num': int(cm.group(1)), 'title': cm.group(2).strip(), 'paras': []})
        continue
    if t.startswith('《武神风暴》附言'):
        afterword_line = i
        break

# assign volume by line
if not volumes:
    volumes = [{'line': 0, 'title': '正文', 'name': '', 'chapters': []}]
for ch in chapters:
    vi = 0
    for k, v in enumerate(volumes):
        if v['line'] <= ch['line']:
            vi = k
    volumes[vi]['chapters'].append(ch)

# parse bodies: chapter body ends at next chapter/volume/afterword
starts = sorted([c['line'] for c in chapters] + [v['line'] for v in volumes] + ([afterword_line] if afterword_line else []))
start_set = set(starts)
for ch in chapters:
    end = next((s for s in starts if s > ch['line']), len(lines))
    paras = []
    for l in lines[ch['line']+1:end]:
        t = l.strip()
        if not t:
            continue
        if t.startswith('====') or '更多精校小说' in t or 'zxcs.me' in t:
            continue
        t = t.lstrip('\u3000 ').strip()
        if not t:
            continue
        paras.append(t)
    ch['paras'] = paras

# afterword
afterword = None
if afterword_line is not None:
    paras = []
    for l in lines[afterword_line+1:]:
        t = l.strip()
        if not t or t.startswith('====') or '更多精校小说' in t or 'zxcs.me' in t:
            continue
        paras.append(t.lstrip('\u3000 ').strip())
    afterword = {'title': '附言', 'paras': paras}

# drop empty chapters? keep but flag
for v in volumes:
    for ch in v['chapters']:
        ch['heading'] = ('第%d章' % ch['num']) + ((' ' + ch['title']) if ch['title'] else '')

# stats
all_ch = [c for v in volumes for c in v['chapters']]
nums = [c['num'] for c in all_ch]
from collections import Counter
cnt = Counter(nums)
dups = {n: k for n, k in cnt.items() if k > 1}
missing = [n for n in range(1, max(nums)+1) if n not in cnt]
total_chars = sum(len(p) for c in all_ch for p in c['paras']) + sum(len(c['heading']) for c in all_ch)
print('title', title, 'author', author)
print('volumes', [(v['title'], v['name'], len(v['chapters'])) for v in volumes])
print('chapters', len(all_ch), 'numbers', min(nums), max(nums))
print('dups', sorted(dups.items()))
print('missing', missing)
print('intro paras', len(intro), 'afterword paras', len(afterword['paras']) if afterword else 0)
print('total chars (body+headings)', total_chars)
print('empty chapters', [(c['num'], c['title']) for c in all_ch if not c['paras']][:10])
print('max paras', max(len(c['paras']) for c in all_ch), 'min paras', min(len(c['paras']) for c in all_ch))
print('sample first', all_ch[0]['heading'], all_ch[0]['paras'][0][:50])
print('sample 810', [(c['num'], c['heading'], len(c['paras'])) for c in all_ch if 808 <= c['num'] <= 812])
print('sample dup 283', [(c['num'], c['heading'], len(c['paras']), c['paras'][0][:30]) for c in all_ch if c['num'] == 283])

book = {
    'title': title,
    'author': author,
    'intro': intro,
    'volumes': volumes,
    'afterword': afterword,
}
json.dump(book, open(OUT, 'w', encoding='utf-8'), ensure_ascii=False)
print('saved', OUT)
