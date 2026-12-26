import re, html, urllib.request

def fetch(url):
    req = urllib.request.Request(url, headers={
        'User-Agent': 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126 Safari/537.36',
        'Referer': 'https://ixdzs.tw/read/61250/',
    })
    with urllib.request.urlopen(req, timeout=30) as f:
        return f.read().decode('utf-8', errors='replace')

def extract(h):
    m = re.search(r'(?is)<article[^>]*class="page-content"[^>]*>(.*?)</article>', h)
    if not m:
        return ('NO ARTICLE', [])
    art = m.group(1)
    t = re.search(r'(?is)<h2>(.*?)</h2>', art)
    title = re.sub(r'(?s)<[^>]+>', '', t.group(1)).strip() if t else '?'
    title = html.unescape(title)
    ps = re.findall(r'(?is)<p[^>]*>(.*?)</p>', art)
    out = []
    for p in ps:
        x = re.sub(r'(?is)<br\s*/?>', '\n', p)
        x = re.sub(r'(?s)<[^>]+>', '', x)
        x = html.unescape(x).strip()
        if x:
            out.append(x)
    return (title, out)

s = open('/home/shial/Project/duokan_novel/武神風暴.txt','rb').read().decode('gb18030')
lines = s.splitlines()
pat = re.compile(r'^第([0-9]+)章(.*)$')
heads = []
for i,l in enumerate(lines):
    m = pat.match(l.strip())
    if m: heads.append((i, int(m.group(1)), m.group(2).strip()))

def txt_between(a, b):
    return [l.strip() for l in lines[a+1:b] if l.strip()]

for n in (54, 55, 56, 57):
    # site page = n+1 (p2 == ch1), except the preview
    title, ps = extract(fetch('https://ixdzs.tw/read/61250/p%d.html' % (n+1)))
    print('=== site p%d 第%d章 ===' % (n+1, n))
    print('title:', title, 'paras:', len(ps))
    print('first:', ps[0][:90] if ps else '')
    print('second:', ps[1][:90] if len(ps)>1 else '')
    print('last:', ps[-1][:90] if ps else '')

print()
for i,n,t in heads:
    if 54 <= n <= 58:
        nxt = next((hh[0] for hh in heads if hh[0] > i), len(lines))
        body = txt_between(i, nxt)
        print('=== TXT 第%d章 %s line %d paras %d ===' % (n, t, i+1, len(body)))
        print('first:', body[0][:90] if body else '')
        print('second:', body[1][:90] if len(body)>1 else '')
        print('last:', body[-1][:90] if body else '')
