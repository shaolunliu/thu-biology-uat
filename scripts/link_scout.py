"""一次性：找失效連結的官方新網址（只讀）。第二輪：列出各站全部連結。"""
import json, re, ssl, urllib.request, urllib.parse, html
H = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130 Safari/537.36",
     "Accept": "text/html,application/xhtml+xml", "Accept-Language": "zh-TW,zh;q=0.9"}
ctx = ssl.create_default_context(); ctx.check_hostname = False; ctx.verify_mode = ssl.CERT_NONE
def get(u):
    try:
        r = urllib.request.urlopen(urllib.request.Request(u, headers=H), timeout=25, context=ctx)
        return r.status, r.geturl(), r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, u, ""
    except Exception as e:
        return 0, u, type(e).__name__
def links(fin, body):
    out = []
    for m in re.finditer(r'<a\b([^>]*)>(.*?)</a>', body, re.S | re.I):
        h = re.search(r'href=["\']([^"\']+)["\']', m.group(1))
        if not h: continue
        t = html.unescape(re.sub(r"<[^>]+>", " ", m.group(2)))
        ti = re.search(r'title=["\']([^"\']+)["\']', m.group(1))
        t = re.sub(r"\s+", " ", (t + " " + (ti.group(1) if ti else ""))).strip()
        out.append([t[:60], urllib.parse.urljoin(fin, html.unescape(h.group(1)))])
    return out
SITES = ["https://www.thu.edu.tw/", "https://www.thu.edu.tw/web/", "https://registcourse.thu.edu.tw/", "https://agr.thu.edu.tw/",
         "https://aca.thu.edu.tw/", "https://stulife.thu.edu.tw/", "https://aca.thu.edu.tw/web/isac/"]
out = {}
for u in SITES:
    st, fin, body = get(u)
    out[u] = {"status": st, "final": fin, "len": len(body), "links": links(fin, body)[:400]}
print("JSONOUT" + json.dumps(out, ensure_ascii=False))
