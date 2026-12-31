"""一次性：檢查系網對外連結是否還能開（年度總體檢）。"""
import json, sys, concurrent.futures as cf, urllib.request, ssl
from pathlib import Path
urls = [u for u in Path(__file__).with_name("linkcheck_urls.txt").read_text().split("\n") if u.strip()]
H = {"User-Agent": "Mozilla/5.0 (link check)"}
def chk(u):
    for m in ("HEAD", "GET"):
        try:
            r = urllib.request.urlopen(urllib.request.Request(u, method=m, headers=H), timeout=20)
            return u, r.status, ""
        except urllib.error.HTTPError as e:
            if m == "HEAD" and e.code in (403, 404, 405, 400, 501): continue
            return u, e.code, ""
        except Exception as e:
            if m == "HEAD": continue
            return u, 0, type(e).__name__ + ":" + str(e)[:80]
with cf.ThreadPoolExecutor(16) as ex:
    res = list(ex.map(chk, urls))
bad = [r for r in res if not (200 <= r[1] < 400)]
print("JSONOUT" + json.dumps({"total": len(res), "bad": bad}, ensure_ascii=False))
