# -*- coding: utf-8 -*-
import json, os, re, shutil, uuid, zipfile, html
import xml.etree.ElementTree as ET

ROOT = '/home/shial/Project/duokan_novel'
WORK = os.path.join(ROOT, 'work')
STAGE = os.path.join(WORK, 'epub_build')
OUT = os.path.join(ROOT, '武神风暴（多看适配）.epub')
BOOK = json.load(open(os.path.join(WORK, 'book.json'), encoding='utf-8'))

TITLE = BOOK['title']
AUTHOR = BOOK['author']
INTRO = BOOK['intro']
VOLUMES = BOOK['volumes']
AFTERWORD = BOOK['afterword']
UID = 'urn:uuid:' + str(uuid.uuid5(uuid.NAMESPACE_URL, 'dsh:duokan:wushen-fengbao:2015'))

def clean(s):
    s = s.replace('\r', '').replace('\n', ' ')
    s = re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]', '', s)
    return s.strip()

def esc(s):
    return html.escape(clean(s), quote=False)

def esc_attr(s):
    return html.escape(clean(s), quote=True)

def xhtml(title, body, cls):
    return ('<?xml version="1.0" encoding="utf-8"?>\n'
            '<!DOCTYPE html PUBLIC "-//W3C//DTD XHTML 1.1//EN" '
            '"http://www.w3.org/TR/xhtml11/DTD/xhtml11.dtd">\n'
            '<html xmlns="http://www.w3.org/1999/xhtml" xml:lang="zh-CN" lang="zh-CN">\n'
            '<head>\n'
            '<meta http-equiv="Content-Type" content="text/html; charset=utf-8" />\n'
            '<title>' + esc(title) + '</title>\n'
            '<link rel="stylesheet" type="text/css" href="../Styles/style.css" />\n'
            '</head>\n'
            '<body class="' + cls + '">\n' + body + '\n</body>\n</html>\n')

def write_file(rel, content):
    path = os.path.join(STAGE, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        f.write(content)

# ---------- clean staging ----------
if os.path.isdir(STAGE):
    shutil.rmtree(STAGE)
os.makedirs(STAGE)

# ---------- assign sequence ----------
seq = 0
for vi, v in enumerate(VOLUMES, 1):
    v['seq'] = vi
    for ch in v['chapters']:
        seq += 1
        ch['seq'] = seq
        ch['heading'] = '第%d章%s' % (ch['num'], (' ' + ch['title']) if ch['title'] else '')
TOTAL_CH = seq
TOTAL_CHARS = sum(len(p) for v in VOLUMES for c in v['chapters'] for p in c['paras'])

# ---------- CSS ----------
css = '''@charset "utf-8";

html, body {
    margin: 0;
    padding: 0;
}

body {
    font-family: "Noto Serif CJK SC", "Source Han Serif SC", "Songti SC", "SimSun", serif;
    font-size: 1em;
    line-height: 1.8;
    text-align: justify;
    -webkit-text-size-adjust: 100%;
    word-wrap: break-word;
}

body.chapter, body.afterword {
    margin: 0 5%;
    padding: 0.6em 0 2em;
}

body.info {
    margin: 0 7%;
    padding: 2.2em 0 3em;
}

body.volume {
    margin: 0;
    padding: 0;
}

body.cover {
    margin: 0;
    padding: 0;
    text-align: center;
}

h1.chapter-title {
    font-size: 1.45em;
    font-weight: bold;
    text-align: center;
    line-height: 1.5;
    margin: 0.9em 0 1.15em;
    padding-bottom: 0.35em;
    border-bottom: 1px solid #d8d0c0;
    page-break-after: avoid;
}

p {
    margin: 0.5em 0;
    text-indent: 2em;
    line-height: 1.8;
}

p.note {
    font-size: 0.88em;
    color: #777777;
    text-indent: 2em;
}

body.cover img {
    width: 100%;
    height: auto;
}

body.volume {
    text-align: center;
    padding-top: 30%;
}

h1.volume-title {
    font-size: 2.2em;
    letter-spacing: 0.3em;
    margin: 0 0 0.6em;
    color: #3a3226;
}

p.volume-name {
    font-size: 1.5em;
    letter-spacing: 0.2em;
    color: #6b5d45;
    text-indent: 0;
}

div.volume-rule {
    width: 3em;
    height: 2px;
    margin: 1.4em auto;
    background: #b9a273;
}

h1.book-title {
    font-size: 2.2em;
    text-align: center;
    margin: 0.8em 0 0.3em;
    letter-spacing: 0.08em;
}

p.book-author {
    text-align: center;
    text-indent: 0;
    color: #5c5346;
    margin-bottom: 2.2em;
}

h2.section-title {
    font-size: 1.2em;
    margin: 1.6em 0 0.8em;
    border-left: 4px solid #b9a273;
    padding-left: 0.55em;
}

div.intro p {
    text-indent: 2em;
}

p.book-meta {
    text-align: center;
    text-indent: 0;
    color: #888888;
    font-size: 0.9em;
    margin-top: 2.8em;
}
'''
write_file('OEBPS/Styles/style.css', css)

# ---------- cover ----------
os.makedirs(os.path.join(STAGE, 'OEBPS/Images'), exist_ok=True)
shutil.copyfile(os.path.join(WORK, 'cover.jpg'), os.path.join(STAGE, 'OEBPS/Images/cover.jpg'))
cover_body = '<div class="cover"><img src="../Images/cover.jpg" alt="《武神风暴》封面" /></div>'
write_file('OEBPS/Text/cover.xhtml', xhtml(TITLE + ' · 封面', cover_body, 'cover'))

# ---------- info ----------
info = ['<h1 class="book-title">' + esc(TITLE) + '</h1>',
        '<p class="book-author">' + esc(AUTHOR) + ' 著</p>',
        '<h2 class="section-title">内容简介</h2>',
        '<div class="intro">']
for p in INTRO:
    info.append('<p>' + esc(p) + '</p>')
info.append('</div>')
info.append('<p class="book-meta">全 %d 卷 · 约 %d 万字</p>' % (len(VOLUMES), int(round(TOTAL_CHARS / 10000.0))))
write_file('OEBPS/Text/info.xhtml', xhtml(TITLE, '\n'.join(info), 'info'))

# ---------- volumes & chapters ----------
manifest = []
spine = []

manifest.append(('ncx', 'toc.ncx', 'application/x-dtbncx+xml'))
manifest.append(('css', 'Styles/style.css', 'text/css'))
manifest.append(('cover-image', 'Images/cover.jpg', 'image/jpeg'))
manifest.append(('cover', 'Text/cover.xhtml', 'application/xhtml+xml'))
manifest.append(('info', 'Text/info.xhtml', 'application/xhtml+xml'))
spine.extend(['cover', 'info'])

toc_items = []  # (id, label, href, children)

for v in VOLUMES:
    vid = 'vol%d' % v['seq']
    vfile = 'Text/vol%d.xhtml' % v['seq']
    vol_body = ['<h1 class="volume-title">' + esc(v['title']) + '</h1>']
    if v['name']:
        vol_body.append('<p class="volume-name">' + esc(v['name']) + '</p>')
    vol_body.append('<div class="volume-rule"></div>')
    write_file('OEBPS/' + vfile.replace('Text/', 'Text/'),
               xhtml(v['title'] + (' ' + v['name'] if v['name'] else ''), '\n'.join(vol_body), 'volume'))
    manifest.append((vid, vfile, 'application/xhtml+xml'))
    spine.append(vid)

    children = []
    for ch in v['chapters']:
        cid = 'ch%04d' % ch['seq']
        cfile = 'Text/ch%04d.xhtml' % ch['seq']
        parts = ['<h1 class="chapter-title">' + esc(ch['heading']) + '</h1>']
        for p in ch['paras']:
            cls = ' class="note"' if re.match(r'^(?:PS|P|ps|p)[：:]', p) else ''
            parts.append('<p' + cls + '>' + esc(p) + '</p>')
        write_file('OEBPS/' + cfile, xhtml(ch['heading'], '\n'.join(parts), 'chapter'))
        manifest.append((cid, cfile, 'application/xhtml+xml'))
        spine.append(cid)
        children.append((cid, ch['heading'], cfile))

    toc_items.append((vid, v['title'] + ((' ' + v['name']) if v['name'] else ''), vfile, children))

# afterword
if AFTERWORD:
    aid = 'afterword'
    afile = 'Text/afterword.xhtml'
    ap = ['<h1 class="chapter-title">' + esc(AFTERWORD['title']) + '</h1>']
    for p in AFTERWORD['paras']:
        ap.append('<p>' + esc(p) + '</p>')
    write_file('OEBPS/' + afile, xhtml(AFTERWORD['title'], '\n'.join(ap), 'afterword'))
    manifest.append((aid, afile, 'application/xhtml+xml'))
    spine.append(aid)
    toc_items.append((aid, AFTERWORD['title'], afile, []))

# ---------- OPF ----------
manifest_xml = '\n'.join('    <item id="%s" href="%s" media-type="%s" />' % (i, esc_attr(h), m) for i, h, m in manifest)
spine_xml = '\n'.join('    <itemref idref="%s" />' % i for i in spine)
desc = '\n'.join(INTRO)
opf = '''<?xml version="1.0" encoding="utf-8"?>
<package xmlns="http://www.idpf.org/2007/opf" version="2.0" unique-identifier="BookId">
  <metadata xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:opf="http://www.idpf.org/2007/opf">
    <dc:title>%s</dc:title>
    <dc:creator opf:role="aut" opf:file-as="%s">%s</dc:creator>
    <dc:language>zh-CN</dc:language>
    <dc:identifier id="BookId">%s</dc:identifier>
    <dc:date opf:event="publication">2015-11-30</dc:date>
    <dc:description>%s</dc:description>
    <dc:subject>玄幻</dc:subject>
    <dc:subject>东方玄幻</dc:subject>
    <dc:subject>热血</dc:subject>
    <meta name="cover" content="cover-image" />
    <meta name="generator" content="DSH Duokan EPUB Builder" />
  </metadata>
  <manifest>
%s
  </manifest>
  <spine toc="ncx">
%s
  </spine>
  <guide>
    <reference type="cover" title="封面" href="Text/cover.xhtml" />
    <reference type="text" title="正文" href="Text/ch0001.xhtml" />
  </guide>
</package>
''' % (esc(TITLE), esc_attr(AUTHOR), esc(AUTHOR), UID, esc(desc), manifest_xml, spine_xml)
write_file('OEBPS/content.opf', opf)

# ---------- NCX ----------
order = [0]
def navpoint(idx, label, href, children, level):
    order[0] += 1
    pad = '  ' * level
    s = pad + '<navPoint id="np-%s" playOrder="%d">\n' % (idx, order[0])
    s += pad + '  <navLabel><text>%s</text></navLabel>\n' % esc(label)
    s += pad + '  <content src="%s" />\n' % esc_attr(href)
    for c in children:
        s += navpoint(c[0], c[1], c[2], (), level + 1)
    s += pad + '</navPoint>\n'
    return s

nav = ['  <navMap>']
nav.append(navpoint('info', '书籍简介', 'Text/info.xhtml', [], 2))
for vid, label, vfile, children in toc_items:
    nav.append(navpoint(vid, label, vfile, children, 2))
nav.append('  </navMap>')

ncx = '''<?xml version="1.0" encoding="utf-8"?>
<!DOCTYPE ncx PUBLIC "-//NISO//DTD ncx 2005-1//EN" "http://www.daisy.org/z3986/2005/ncx-2005-1.dtd">
<ncx xmlns="http://www.daisy.org/z3986/2005/ncx/" version="2005-1" xml:lang="zh-CN">
  <head>
    <meta name="dtb:uid" content="%s" />
    <meta name="dtb:depth" content="2" />
    <meta name="dtb:totalPageCount" content="0" />
    <meta name="dtb:maxPageNumber" content="0" />
  </head>
  <docTitle><text>%s</text></docTitle>
  <docAuthor><text>%s</text></docAuthor>
%s
</ncx>
''' % (UID, esc(TITLE), esc(AUTHOR), '\n'.join(nav))
write_file('OEBPS/toc.ncx', ncx)

# ---------- container ----------
container = '''<?xml version="1.0" encoding="UTF-8"?>
<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">
  <rootfiles>
    <rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml" />
  </rootfiles>
</container>
'''
write_file('META-INF/container.xml', container)

# ---------- zip ----------
if os.path.exists(OUT):
    os.remove(OUT)
with zipfile.ZipFile(OUT, 'w') as z:
    zi = zipfile.ZipInfo('mimetype')
    zi.compress_type = zipfile.ZIP_STORED
    z.writestr(zi, b'application/epub+zip')
    # deterministic-ish order
    paths = []
    for base, dirs, files in os.walk(STAGE):
        dirs.sort()
        for fn in sorted(files):
            full = os.path.join(base, fn)
            rel = os.path.relpath(full, STAGE).replace(os.sep, '/')
            if rel == 'mimetype':
                continue
            paths.append(rel)
    for rel in paths:
        z.write(os.path.join(STAGE, rel), rel, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)

print('chapters', TOTAL_CH, 'volumes', len(VOLUMES), 'chars', TOTAL_CHARS)
print('manifest', len(manifest), 'spine', len(spine), 'toc', order[0])
print('epub', OUT, os.path.getsize(OUT))
