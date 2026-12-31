"""一次性：查東海附近路殺紀錄的資料來源與筆數（GBIF、TBN、iNaturalist、路殺社）"""
import json, re, urllib.request, urllib.parse
UA = {"User-Agent": "thu-biology-site (biology.thu.edu.tw)"}
def get(url, raw=False):
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
            b = r.read()
            return b.decode("utf-8", "replace") if raw else json.loads(b)
    except Exception as ex:
        return {"error": str(ex)[:200]}
q = lambda base, **kw: base + "?" + urllib.parse.urlencode(kw)
out = {}
# 範圍：校園（約 24.173–24.189N, 120.593–120.608E）；周邊含台灣大道、中港交流道、東大溪（約 24.160–24.200N, 120.580–120.620E）
CAMPUS = (24.1735, 120.5935, 24.1885, 120.6075)
NEAR = (24.160, 120.580, 24.200, 120.620)
def wkt(b): s, w, n, e = b; return f"POLYGON(({w} {s},{e} {s},{e} {n},{w} {n},{w} {s}))"
# GBIF：找路殺社資料集
ds = get(q("https://api.gbif.org/v1/dataset/search", q="roadkill Taiwan", limit=10))
out["gbif_datasets"] = [{"key": d.get("key"), "title": d.get("title"), "publisher": d.get("publishingOrganizationTitle"), "license": d.get("license")} for d in ds.get("results", [])] if "results" in ds else ds
for name, b in (("campus", CAMPUS), ("near", NEAR)):
    for d in (out["gbif_datasets"] if isinstance(out["gbif_datasets"], list) else []):
        r = get(q("https://api.gbif.org/v1/occurrence/search", datasetKey=d["key"], geometry=wkt(b), limit=0))
        d[f"n_{name}"] = r.get("count")
    r = get(q("https://api.gbif.org/v1/occurrence/search", geometry=wkt(NEAR), limit=0, facet="datasetKey", facetLimit=15, q="roadkill"))
    out[f"gbif_q_roadkill_{name}"] = r.get("count") if isinstance(r, dict) else r
# 取樣幾筆看欄位
if isinstance(out["gbif_datasets"], list) and out["gbif_datasets"]:
    best = max(out["gbif_datasets"], key=lambda d: d.get("n_near") or 0)
    r = get(q("https://api.gbif.org/v1/occurrence/search", datasetKey=best["key"], geometry=wkt(NEAR), limit=5))
    out["gbif_sample"] = [{k: o.get(k) for k in ("scientificName", "vernacularName", "eventDate", "decimalLatitude", "decimalLongitude", "locality", "license", "recordedBy", "class")} for o in r.get("results", [])]
    out["gbif_best_meta"] = {k: v for k, v in get(f"https://api.gbif.org/v1/dataset/{best['key']}").items() if k in ("title", "license", "modified", "pubDate", "citation", "homepage")}
# TBN
for path in ["dataset?keyword=%E8%B7%AF%E6%AE%BA", "dataset?keyword=roadkill"]:
    r = get("https://www.tbn.org.tw/api/v25/" + path)
    out["tbn_" + path] = r if "error" in r else {"count": r.get("meta", {}).get("total") if isinstance(r, dict) else None, "data": [{k: x.get(k) for k in ("datasetUUID", "datasetTitle", "datasetName", "license", "datasetLicense")} for x in (r.get("data") or [])[:8]] if isinstance(r, dict) else str(r)[:300]}
# iNaturalist：註記 Alive or Dead = Dead（term_id 17, value 19）
for name, extra in (("place", {"place_id": 128110}), ("near", dict(swlat=NEAR[0], swlng=NEAR[1], nelat=NEAR[2], nelng=NEAR[3]))):
    r = get(q("https://api.inaturalist.org/v1/observations", term_id=17, term_value_id=19, per_page=1, **extra))
    out["inat_dead_" + name] = r.get("total_results") if isinstance(r, dict) else r
# 路殺社網站
h = get("https://roadkill.tw/", raw=True)
out["roadkill_home"] = h if isinstance(h, dict) else {"len": len(h), "links": sorted(set(re.findall(r'href="([^"]*(?:api|open|data|download|export)[^"]*)"', h, re.I)))[:20]}
print("JSONOUT", json.dumps(out, ensure_ascii=False))
