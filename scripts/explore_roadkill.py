"""一次性：查 TBN（台灣生物多樣性網絡）API 有沒有東海附近較新的路殺紀錄"""
import json, urllib.request, urllib.parse
UA = {"User-Agent": "thu-biology-site (biology.thu.edu.tw)"}
def get(url):
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
            t = r.read().decode("utf-8", "replace")
            try:
                return json.loads(t)
            except Exception:
                return {"text": t[:400]}
    except Exception as ex:
        return {"error": str(ex)[:200]}
W = "POLYGON((120.580 24.160,120.620 24.160,120.620 24.200,120.580 24.200,120.580 24.160))"
out = {}
tries = {
    "ds_list": "https://www.tbn.org.tw/api/v25/dataset?limit=5",
    "ds_kw": "https://www.tbn.org.tw/api/v25/dataset?" + urllib.parse.urlencode({"keyword": "路殺"}),
    "ds_title": "https://www.tbn.org.tw/api/v25/dataset?" + urllib.parse.urlencode({"datasetTitle": "路死"}),
    "occ_wkt": "https://www.tbn.org.tw/api/v25/occurrence?" + urllib.parse.urlencode({"wkt": W, "limit": 3}),
    "occ_wkt_kw": "https://www.tbn.org.tw/api/v25/occurrence?" + urllib.parse.urlencode({"wkt": W, "limit": 3, "keyword": "路殺"}),
    "v3": "https://www.tbn.org.tw/api/v3/dataset?limit=3",
}
for k, u in tries.items():
    r = get(u)
    if isinstance(r, dict) and "data" in r:
        out[k] = {"meta": r.get("meta"), "first": r["data"][:3]}
    else:
        out[k] = r
print("JSONOUT", json.dumps(out, ensure_ascii=False)[:20000])
