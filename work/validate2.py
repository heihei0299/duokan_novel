# -*- coding: utf-8 -*-
import json, os, zipfile
import xml.etree.ElementTree as ET

ROOT = '/home/shial/Project/duokan_novel'
EPUB = os.path.join(ROOT, '武神风暴（多看适配）.epub')
BOOK = json.load(open(os.path.join(ROOT, 'work/book.json'), encoding='utf-8'))
X = '{http://www.w3.org/1999/xhtml}'
z = zipfile.ZipFile(EPUB)
for v in BOOK['volumes']:
    for c in v['chapters']:
        c.setdefault('seq', 0)
_seq = 0
for v in BOOK['volumes']:
    for c in v['chapters']:
        _seq += 1
        c['seq'] = _seq

chap_paras = 0; chap_chars = 0; chapters = 0; empty = []
for v in BOOK['volumes']:
    for c in v['chapters']:
        chapters += 1
        fn = 'OEBPS/Text/ch%04d.xhtml' % c['seq']
        root = ET.fromstring(z.read(fn))
        body = root.find(X + 'body')
        ps = body.findall(X + 'p')
        chap_paras += len(ps)
        chap_chars += sum(len(''.join(p.itertext())) for p in ps)
        if not ps: empty.append(fn)
        h1 = body.find(X + 'h1')
        heading = ''.join(h1.itertext()).strip() if h1 is not None else ''
        if heading != c['heading']:
            print('HEADING MISMATCH', fn, repr(heading), repr(c['heading']))

json_chars = sum(len(p) for v in BOOK['volumes'] for c in v['chapters'] for p in c['paras'])
json_paras = sum(len(c['paras']) for v in BOOK['volumes'] for c in v['chapters'])
print('chapters', chapters, 'paras', chap_paras, 'chars', chap_chars)
print('json paras', json_paras, 'json chars', json_chars)
print('empty chapter files', empty)

# URLs in source
for v in BOOK['volumes']:
    for c in v['chapters']:
        for p in c['paras']:
            if 'http' in p.lower() or 'www.' in p.lower():
                print('URL in', c['heading'], ':', p[:160])
for i,p in enumerate(BOOK['intro']):
    if 'http' in p.lower(): print('URL intro', i, p[:160])
for p in BOOK['afterword']['paras']:
    if 'http' in p.lower() or 'www.' in p.lower(): print('URL afterword:', p[:200])
