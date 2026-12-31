"""一次性：找失效連結的官方新網址（只讀）。"""
import json, re, ssl, urllib.request, urllib.parse, html
H = {"User-Agent": "Mozilla/5.0 (link scout)"}
ctx = ssl.create_default_context(); ctx.check_hostname = False; ctx.verify_mode = ssl.CERT_NONE
def get(u):
    try:
        r = urllib.request.urlopen(urllib.request.Request(u, headers=H), timeout=25, context=ctx)
        return r.status, r.geturl(), r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, u, ""
    except Exception as e:
        return 0, u, type(e).__name__
SCOUT = {
 "https://oir.thu.edu.tw/": r"僑生|陸生|外國|境外|Overseas|Mainland|International|Degree",
 "https://www.thu.edu.tw/": r"交通|地圖|Map|新生|獎學金",
 "https://registcourse.thu.edu.tw/": r"輔系|雙主修|學程|跨校",
 "https://agr.thu.edu.tw/": r"生物技術|學程",
 "https://aca.thu.edu.tw/": r"實習|職涯|isac",
 "https://isac.thu.edu.tw/": r"實習|職涯",
 "https://career.thu.edu.tw/": r"實習|職涯",
 "https://stulife.thu.edu.tw/": r"獎學金|新生",
 "https://admission.thu.edu.tw/": r"獎學金|新生|僑生|陸生",
}
CHECK = ["https://tai2.ntu.edu.tw/", "https://about.ebsco.com/products/research-databases/biosis-previews",
 "https://mycology.sinica.edu.tw/TaiwanMycoSoc/", "https://www.thu.edu.tw/web/guide/", "https://oir.thu.edu.tw/"]
out = {"scout": {}, "check": {}}
for u, pat in SCOUT.items():
    st, fin, body = get(u)
    hits = []
    for m in re.finditer(r'<a\b[^>]*href=["\']([^"\']+)["\'][^>]*>(.*?)</a>', body, re.S | re.I):
        t = html.unescape(re.sub(r"<[^>]+>", " ", m.group(2))).strip()
        t = re.sub(r"\s+", " ", t)
        if re.search(pat, t + " " + m.group(1)):
            hits.append([t[:60], urllib.parse.urljoin(fin, html.unescape(m.group(1)))])
    out["scout"][u] = {"status": st, "final": fin, "hits": hits[:60], "len": len(body)}
for u in CHECK:
    st, fin, body = get(u)
    t = re.search(r"<title[^>]*>(.*?)</title>", body, re.S | re.I)
    out["check"][u] = [st, fin, (t.group(1).strip()[:80] if t else "")]
print("JSONOUT" + json.dumps(out, ensure_ascii=False))
