import re, html, urllib.request, sys

def fetch(url):
    req = urllib.request.Request(url, headers={
        'User-Agent': 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126 Safari/537.36',
        'Referer': 'https://ixdzs.tw/read/61250/',
    })
    with urllib.request.urlopen(req, timeout=30) as f:
        return f.read().decode('utf-8', errors='replace')

def parse(h):
    t = re.search(r'<title>(.*?)</title>', h, re.S)
    title = html.unescape(t.group(1)).strip() if t else '?'
    h2 = re.sub(r'(?is)<(script|style)[^>]*>.*?</\1>', '', h)
    txt = html.unescape(re.sub(r'(?s)<[^>]+>', '\n', h2))
    lines = [l.strip() for l in txt.splitlines() if l.strip()]
    return title, lines

s = open('/home/shial/Project/duokan_novel/武神風暴.txt','rb').read().decode('gb18030')
lines = s.splitlines()
pat = re.compile(r'^第([0-9]+)章(.*)$')
heads = []
for i,l in enumerate(lines):
    m = pat.match(l.strip())
    if m: heads.append((i, int(m.group(1)), m.group(2).strip()))

print('TXT around 55:')
for i,n,t in heads:
    if 53 <= n <= 58:
        print(' ', n, t, 'line', i+1)
for p in range(54, 59):
    title, ls = parse(fetch(f'https://ixdzs.tw/read/61250/p{p}.html'))
    print('--- site p%d ---' % p)
    print(' title:', title)
    print(' first:', ls[4:8])
    print(' last :', ls[-8:-3])
