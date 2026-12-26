# -*- coding: utf-8 -*-
"""通用 EPUB 校验器：python3 work/validate_epub.py --epub X.epub --book book.json"""
import argparse
import json
import os
import re
import zipfile
import xml.etree.ElementTree as ET

NS_OPF = '{http://www.idpf.org/2007/opf}'
NS_NCX = '{http://www.daisy.org/z3986/2005/ncx/}'
X = '{http://www.w3.org/1999/xhtml}'
DC = '{http://purl.org/dc/elements/1.1/}'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--epub', required=True)
    ap.add_argument('--book', required=True)
    args = ap.parse_args()

    errors = []
    warnings = []
    z = zipfile.ZipFile(args.epub)
    names = z.namelist()
    BOOK = json.load(open(args.book, encoding='utf-8'))

    print('epub', args.epub, 'size', os.path.getsize(args.epub))
    print('zip entries', len(names), 'first 3', names[:3])

    if names[0] != 'mimetype':
        errors.append('mimetype not first')
    if z.getinfo('mimetype').compress_type != zipfile.ZIP_STORED:
        errors.append('mimetype compressed')
    if z.read('mimetype') != b'application/epub+zip':
        errors.append('mimetype content wrong')
    if not z.read('META-INF/container.xml'):
        errors.append('empty container')

    opf = ET.fromstring(z.read('OEBPS/content.opf'))
    manifest = {}
    for item in opf.find(NS_OPF + 'manifest'):
        mid, href, mt = item.get('id'), item.get('href'), item.get('media-type')
        if mid in manifest:
            errors.append('duplicate manifest id ' + mid)
        manifest[mid] = (href, mt)
        if 'OEBPS/' + href not in names:
            errors.append('missing file for manifest item %s: %s' % (mid, href))
    spine = [ir.get('idref') for ir in opf.find(NS_OPF + 'spine')]
    for ir in spine:
        if ir not in manifest:
            errors.append('spine idref not in manifest: ' + ir)
    if len(spine) != len(set(spine)):
        errors.append('duplicate spine idrefs')
    # manifest 必须覆盖 OEBPS 下全部文件，且不能有未引用文件
    listed = set('OEBPS/' + h for h, _ in manifest.values())
    orphans = [n for n in names if n.startswith('OEBPS/') and n != 'OEBPS/content.opf' and n not in listed]
    if orphans:
        errors.append('unlisted files: %s' % orphans[:5])

    uid = opf.find('.//' + DC + 'identifier').text
    title = opf.find('.//' + DC + 'title').text
    creator = opf.find('.//' + DC + 'creator').text
    print('title', title, 'creator', creator, 'uid', uid)
    print('manifest', len(manifest), 'spine', len(spine))
    if title != BOOK['title'] or creator != BOOK['author']:
        errors.append('metadata mismatch')

    ncx = ET.fromstring(z.read('OEBPS/toc.ncx'))
    dtb_uid = ncx.find(".//{%s}meta[@name='dtb:uid']" % NS_NCX[1:-1]).get('content')
    if dtb_uid != uid:
        errors.append('ncx uid mismatch')
    navpoints = ncx.findall('.//' + NS_NCX + 'navPoint')
    orders = [int(n.get('playOrder')) for n in navpoints]
    if orders != list(range(1, len(orders) + 1)):
        errors.append('playOrder not sequential')
    labels = []
    for n in navpoints:
        src = n.find(NS_NCX + 'content').get('src')
        if 'OEBPS/' + src.split('#')[0] not in names:
            errors.append('navpoint missing target: ' + src)
        labels.append(n.find(NS_NCX + 'navLabel/' + NS_NCX + 'text').text)
    n_ch = sum(len(v['chapters']) for v in BOOK['volumes'])
    expect_nav = 1 + n_ch + (1 if BOOK.get('afterword') else 0) + sum(
        1 for v in BOOK['volumes'] if v.get('title'))
    if len(navpoints) != expect_nav:
        errors.append('navpoint count %d != %d' % (len(navpoints), expect_nav))
    print('navpoints', len(navpoints), 'depth', ncx.find(".//{%s}meta[@name='dtb:depth']" % NS_NCX[1:-1]).get('content'))
    print('first labels', labels[:3], '... last', labels[-2:])

    # chapters / afterword
    seq = 0
    chap_paras = chap_chars = chapters = 0
    for v in BOOK['volumes']:
        for c in v['chapters']:
            seq += 1
            chapters += 1
            fn = 'OEBPS/Text/ch%04d.xhtml' % seq
            root = ET.fromstring(z.read(fn))
            if root.tag != X + 'html':
                errors.append('bad root ' + fn)
            body = root.find(X + 'body')
            if body is None or body.get('class') != 'chapter':
                errors.append('bad body ' + fn)
                continue
            ps = body.findall(X + 'p')
            chap_paras += len(ps)
            chap_chars += sum(len(''.join(p.itertext())) for p in ps)
            h1 = body.find(X + 'h1')
            heading = ''.join(h1.itertext()).strip() if h1 is not None else ''
            if heading != c['heading']:
                errors.append('heading mismatch %s: %r vs %r' % (fn, heading, c['heading']))
            if not ps:
                errors.append('empty chapter ' + fn)
            if root.find('.//' + X + 'script') is not None:
                errors.append('script in ' + fn)
    json_paras = sum(len(c['paras']) for v in BOOK['volumes'] for c in v['chapters'])
    json_chars = sum(len(p) for v in BOOK['volumes'] for c in v['chapters'] for p in c['paras'])
    print('chapters', chapters, 'paras', chap_paras, 'chars', chap_chars)
    print('json     ', 'paras', json_paras, 'chars', json_chars)
    if chap_paras != json_paras:
        errors.append('paragraph count mismatch %d vs %d' % (chap_paras, json_paras))
    if chap_chars != json_chars:
        errors.append('char count mismatch %d vs %d' % (chap_chars, json_chars))

    af = BOOK.get('afterword')
    if af:
        root = ET.fromstring(z.read('OEBPS/Text/afterword.xhtml'))
        body = root.find(X + 'body')
        ps = body.findall(X + 'p')
        chars = sum(len(''.join(p.itertext())) for p in ps)
        af_chars = sum(len(p) for p in af['paras'])
        print('afterword paras', len(ps), 'chars', chars)
        if len(ps) != len(af['paras']) or chars != af_chars:
            errors.append('afterword mismatch')
        h1 = body.find(X + 'h1')
        if h1 is None or ''.join(h1.itertext()).strip() != af['title']:
            errors.append('afterword title mismatch')

    # xhtml count = chapters + 1 cover + 1 info + afterword + volumes
    vol_pages = sum(1 for v in BOOK['volumes'] if v.get('title'))
    expect_xhtml = 2 + chapters + vol_pages + (1 if af else 0)
    got_xhtml = sum(1 for n in names if n.endswith('.xhtml'))
    if got_xhtml != expect_xhtml:
        errors.append('xhtml file count %d != %d' % (got_xhtml, expect_xhtml))

    # content flags（只看正文文本，DOCTYPE/xmlns 里的 URL 不算）
    flags = []
    for n in names:
        if not n.endswith('.xhtml'):
            continue
        data = z.read(n)
        if b'<script' in data:
            flags.append('script ' + n)
        if b'\xef\xbf\xbd' in data:
            flags.append('replacement char ' + n)
        try:
            text = ''.join(ET.fromstring(data).itertext())
        except ET.ParseError:
            flags.append('parse error ' + n)
            continue
        if re.search(r'https?://|www\.', text, re.I):
            flags.append('url in text ' + n)
    if flags:
        errors.append('content flags: %s' % flags[:5])

    cover_bytes = z.read('OEBPS/Images/cover.jpg')
    print('cover bytes', len(cover_bytes), 'jpeg', cover_bytes[:2] == b'\xff\xd8')
    if cover_bytes[:2] != b'\xff\xd8':
        errors.append('cover not jpeg')
    if len(cover_bytes) > 2_000_000:
        warnings.append('cover too large')

    for ref in opf.find(NS_OPF + 'guide'):
        href = ref.get('href')
        if 'OEBPS/' + href not in names:
            errors.append('guide target missing: ' + href)

    # 原文 URL / 敏感残留检查
    for v in BOOK['volumes']:
        for c in v['chapters']:
            for p in c['paras']:
                if 'http' in p.lower() or 'www.' in p.lower():
                    warnings.append('url in %s: %s' % (c['heading'], p[:80]))
    for p in BOOK['intro'] + (af['paras'] if af else []):
        if 'http' in p.lower() or 'www.' in p.lower():
            warnings.append('url in front/back matter: ' + p[:80])

    print()
    print('ERRORS', len(errors))
    for e in errors:
        print('  E', e)
    print('WARNINGS', len(warnings))
    for w in warnings[:20]:
        print('  W', w)
    if errors:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
