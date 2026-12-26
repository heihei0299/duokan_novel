# -*- coding: utf-8 -*-
import re, html, urllib.request, json, opencc

def fetch(url):
    req = urllib.request.Request(url, headers={
        'User-Agent': 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126 Safari/537.36',
        'Referer': 'https://ixdzs.tw/read/61250/',
    })
    with urllib.request.urlopen(req, timeout=30) as f:
        return f.read().decode('utf-8', errors='replace')

def extract(h):
    m = re.search(r'(?is)<article[^>]*class="page-content"[^>]*>(.*?)</article>', h)
    art = m.group(1)
    t = re.search(r'(?is)<h2>(.*?)</h2>', art)
    title = html.unescape(re.sub(r'(?s)<[^>]+>', '', t.group(1))).strip()
    ps = re.findall(r'(?is)<p[^>]*>(.*?)</p>', art)
    out = []
    for p in ps:
        x = re.sub(r'(?is)<br\s*/?>', ' ', p)
        x = html.unescape(re.sub(r'(?s)<[^>]+>', '', x)).strip()
        if x:
            out.append(x)
    return title, out

conv = opencc.OpenCC('t2s')
for p in (810, 2103):
    title, ps = extract(fetch('https://ixdzs.tw/read/61250/p%d.html' % p))
    simp = [conv.convert(x) for x in ps]
    print('=== page p%d title=%s paras=%d' % (p, title, len(ps)))
    print('first:', simp[0][:120])
    print('second:', simp[1][:120] if len(simp)>1 else '')
    print('last :', simp[-1][:120])
    json.dump({'title': title, 'paras': simp}, open('/home/shial/Project/duokan_novel/work/gap_%d.json' % p, 'w', encoding='utf-8'), ensure_ascii=False)
