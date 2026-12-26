# -*- coding: utf-8 -*-
import json, os, re, zipfile, html
import xml.etree.ElementTree as ET

ROOT = '/home/shial/Project/duokan_novel'
EPUB = os.path.join(ROOT, '武神风暴（多看适配）.epub')
BOOK = json.load(open(os.path.join(ROOT, 'work/book.json'), encoding='utf-8'))
NS_OPF = {'opf': 'http://www.idpf.org/2007/opf'}
NS_NCX = {'ncx': 'http://www.daisy.org/z3986/2005/ncx/'}
XHTML_NS = '{http://www.w3.org/1999/xhtml}'

errors = []
warnings = []

z = zipfile.ZipFile(EPUB)
names = z.namelist()
print('zip entries', len(names), 'size', os.path.getsize(EPUB))
print('first 5', names[:5])
if names[0] != 'mimetype':
    errors.append('mimetype not first')
zi = z.getinfo('mimetype')
if zi.compress_type != zipfile.ZIP_STORED:
    errors.append('mimetype compressed')
if z.read('mimetype') != b'application/epub+zip':
    errors.append('mimetype content wrong')
if not z.read('META-INF/container.xml'):
    errors.append('empty container')

# parse OPF
opf = ET.fromstring(z.read('OEBPS/content.opf'))
manifest = {}
for item in opf.find('opf:manifest', NS_OPF):
    mid = item.get('id'); href = item.get('href'); mt = item.get('media-type')
    if mid in manifest: errors.append('duplicate manifest id ' + mid)
    manifest[mid] = (href, mt)
    if 'OEBPS/' + href not in names:
        errors.append('missing file for manifest item %s: %s' % (mid, href))
spine = [ir.get('idref') for ir in opf.find('opf:spine', NS_OPF)]
for ir in spine:
    if ir not in manifest:
        errors.append('spine idref not in manifest: ' + ir)
if len(spine) != len(set(spine)):
    warnings.append('duplicate spine idrefs')

uid = opf.find('.//{http://purl.org/dc/elements/1.1/}identifier').text
title = opf.find('.//{http://purl.org/dc/elements/1.1/}title').text
creator = opf.find('.//{http://purl.org/dc/elements/1.1/}creator').text
print('title', title, 'creator', creator, 'uid', uid)
print('manifest', len(manifest), 'spine', len(spine))

# parse NCX
ncx = ET.fromstring(z.read('OEBPS/toc.ncx'))
dtb_uid = ncx.find(".//ncx:meta[@name='dtb:uid']", NS_NCX).get('content')
if dtb_uid != uid: errors.append('ncx uid mismatch')
navpoints = ncx.findall('.//ncx:navPoint', NS_NCX)
print('navpoints', len(navpoints))
orders = [int(n.get('playOrder')) for n in navpoints]
if orders != list(range(1, len(orders)+1)):
    errors.append('playOrder not sequential')
for n in navpoints:
    src = n.find('ncx:content', NS_NCX).get('src')
    if 'OEBPS/' + src.split('#')[0] not in names:
        errors.append('navpoint missing target: ' + src)
labels = [n.find('ncx:navLabel/ncx:text', NS_NCX).text for n in navpoints]
print('first labels', labels[:4])
print('last labels', labels[-3:])

# parse all xhtml
xhtml_files = [n for n in names if n.endswith('.xhtml')]
print('xhtml files', len(xhtml_files))
chap_count = 0; vol_count = 0; total_paras = 0; total_chars = 0
for fn in xhtml_files:
    data = z.read(fn)
    try:
        root = ET.fromstring(data)
    except Exception as e:
        errors.append('XML parse fail %s: %s' % (fn, e)); continue
    if root.tag != XHTML_NS + 'html':
        errors.append('bad root ' + fn)
    body = root.find(XHTML_NS + 'body')
    if body is None:
        errors.append('no body ' + fn); continue
    cls = body.get('class', '')
    ps = body.findall('.//' + XHTML_NS + 'p')
    if cls == 'chapter':
        total_paras += len(ps)
        total_chars += sum(len(''.join(p.itertext())) for p in ps)
    h1 = body.find('.//' + XHTML_NS + 'h1')
    if h1 is None or not ''.join(h1.itertext()).strip():
        warnings.append('no h1 ' + fn)
    if cls == 'chapter': chap_count += 1
    elif cls == 'volume': vol_count += 1
    text = ''.join(root.itertext())
    if 'http://' in text or 'https://' in text:
        bad.append('url ' + fn)

print('chapter files', chap_count, 'volume files', vol_count)
print('total <p>', total_paras, 'chars in <p>', total_chars)
json_chars = sum(len(p) for v in BOOK['volumes'] for c in v['chapters'] for p in c['paras'])
json_paras = sum(len(c['paras']) for v in BOOK['volumes'] for c in v['chapters'])
print('json chars', json_chars, 'json paras', json_paras)
if total_paras != json_paras:
    errors.append('paragraph count mismatch %d vs %d' % (total_paras, json_paras))
if total_chars != json_chars:
    errors.append('char count mismatch %d vs %d' % (total_chars, json_chars))

# empty paragraphs / empty chapters
for v in BOOK['volumes']:
    for c in v['chapters']:
        if not c['paras']:
            errors.append('empty chapter %d' % c['num'])
        if not c['heading'].strip():
            errors.append('empty heading %d' % c['num'])

# content sanity: no script, no external links, no replacement chars
bad = []
for fn in xhtml_files:
    data = z.read(fn)
    if b'<script' in data: bad.append('script ' + fn)
    if b'http://' in data or b'https://' in data: bad.append('url ' + fn)
    if b'\xef\xbf\xbd' in data: bad.append('replacement char ' + fn)
if bad:
    warnings.append('content flags: ' + str(bad[:5]))

# cover
cover = z.read('OEBPS/Images/cover.jpg')
print('cover bytes', len(cover), 'jpeg', cover[:2] == b'\xff\xd8')
if len(cover) > 2_000_000:
    warnings.append('cover too large')

# guide
for ref in opf.find('opf:guide', NS_OPF):
    href = ref.get('href')
    if 'OEBPS/' + href not in names:
        errors.append('guide target missing: ' + href)

print()
print('ERRORS', len(errors))
for e in errors: print('  E', e)
print('WARNINGS', len(warnings))
for w in warnings[:20]: print('  W', w)
