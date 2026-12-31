"""一次性：查東海附近路殺紀錄（第二輪：年份分布、路殺社 open API、iNaturalist 死亡紀錄）"""
import json, re, urllib.request, urllib.parse
UA = {"User-Agent": "Mozilla/5.0 (compatible; thu-biology-site; +https://biology.thu.edu.tw)"}
def get(url, raw=False):
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
            b = r.read()
            return b.decode("utf-8", "replace") if raw else json.loads(b)
    except Exception as ex:
        return {"error": str(ex)[:200]}
q = lambda base, **kw: base + "?" + urllib.parse.urlencode(kw, doseq=True)
NEAR = (24.160, 120.580, 24.200, 120.620)
CAMPUS = (24.1735, 120.5935, 24.1885, 120.6075)
def wkt(b): s, w, n, e = b; return f"POLYGON(({w} {s},{e} {s},{e} {n},{w} {n},{w} {s}))"
DS = "db09684b-0fd1-431e-b5fa-4c1532fbdb14"
out = {}
r = get(q("https://api.gbif.org/v1/occurrence/search", datasetKey=DS, limit=0, facet=["year"], facetLimit=40))
out["gbif_all_years"] = sorted((f["name"], f["count"]) for f in r.get("facets", [{}])[0].get("counts", [])) if "facets" in r else r
out["gbif_all_total"] = r.get("count")
r = get(q("https://api.gbif.org/v1/occurrence/search", datasetKey=DS, geometry=wkt(NEAR), limit=300))
recs = r.get("results", [])
out["near_years"] = sorted({(o.get("year")) for o in recs if o.get("year")})
out["near_by_class"] = {}
for o in recs:
    out["near_by_class"][o.get("class")] = out["near_by_class"].get(o.get("class"), 0) + 1
out["near_species"] = sorted({o.get("species") or o.get("scientificName") for o in recs})[:60]
out["coord_uncertainty"] = sorted({o.get("coordinateUncertaintyInMeters") for o in recs}, key=lambda x: (x is None, x))[:10]
out["sample_keys"] = sorted(recs[0].keys())[:80] if recs else []
# 路殺社 open API
for u in ["https://roadkill.tw/en/openapi", "https://roadkill.tw/openapi", "https://roadkill.tw/api", "https://api.roadkill.tw/", "https://roadkill.tw/robots.txt"]:
    h = get(u, raw=True)
    out[u] = h if isinstance(h, dict) else {"len": len(h), "head": re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", h))[:1500]}
# iNaturalist 死亡紀錄（Alive or Dead = Dead）
r = get(q("https://api.inaturalist.org/v1/observations", term_id=17, term_value_id=19, per_page=50, locale="zh-TW",
          swlat=NEAR[0], swlng=NEAR[1], nelat=NEAR[2], nelng=NEAR[3]))
out["inat_dead"] = [(o.get("observed_on"), (o.get("taxon") or {}).get("preferred_common_name"), (o.get("taxon") or {}).get("name"), o.get("quality_grade"), (o.get("description") or "")[:40]) for o in r.get("results", [])] if "results" in r else r
print("JSONOUT", json.dumps(out, ensure_ascii=False))
