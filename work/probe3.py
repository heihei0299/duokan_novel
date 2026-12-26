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
    title = html.unescape(re.sub(r'(?s)<[^>]+>', '', t.group(1))).strip() if t else '?'
    ps = re.findall(r'(?is)<p[^>]*>(.*?)</p>', art)
    out = []
    for p in ps:
        x = re.sub(r'(?is)<br\s*/?>', '\n', p)
        x = html.unescape(re.sub(r'(?s)<[^>]+>', '', x)).strip()
        if x:
            out.append(x)
    return title, out

s = open('/home/shial/Project/duokan_novel/武神風暴.txt','rb').read().decode('gb18030')
lines = s.splitlines()
pat = re.compile(r'^[第度]([0-9]+)章(.*)$')
heads = []
for i,l in enumerate(lines):
    m = pat.match(l.strip())
    if m: heads.append((i,int(m.group(1)),m.group(2).strip()))

# TXT section bodies
def body_first(n):
    for k,(i,num,t) in enumerate(heads):
        if num == n and (k == 0 or heads[k-1][1] != n):
            nxt = heads[k+1][0] if k+1 < len(heads) else len(lines)
            b = [x.strip() for x in lines[i+1:nxt] if x.strip()]
            return t, (b[0] if b else ''), (b[-1] if b else ''), len(b)
    return None

targets = [57, 58, 59, 100, 1000, 2646, 2647]
for n in targets:
    info = body_first(n)
    print('TXT ch%d %s' % (n, info[0]))
    print('   first:', info[1][:80])
    print('   last :', info[2][:80])
    print('   paras:', info[3])

print('--- site samples ---')
for ch in [58, 59, 100, 1001, 2646, 2647]:
    for p in (ch+1, ch+2):
        try:
            title, ps = extract(fetch('https://ixdzs.tw/read/61250/p%d.html' % p))
        except Exception as e:
            print('p%d ERR %s' % (p, e)); continue
        print('site p%d ch%d title=%s paras=%d' % (p, ch, title, len(ps)))
        print('   first:', ps[0][:80] if ps else '')
        print('   last :', ps[-1][:80] if ps else '')
