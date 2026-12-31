"""一次性：找東海大學在 iNaturalist 的 place 與校園範圍內的紀錄數"""
import json, urllib.request, urllib.parse
def get(path, **q):
    url = "https://api.inaturalist.org/v1/" + path + ("?" + urllib.parse.urlencode(q) if q else "")
    req = urllib.request.Request(url, headers={"User-Agent": "thu-biology-site"})
    return json.load(urllib.request.urlopen(req, timeout=60))
out = {}
for q in ["Tunghai", "東海大學", "Tunghai University"]:
    r = get("places/autocomplete", q=q)
    out[q] = [{k: p.get(k) for k in ("id", "display_name", "place_type", "bbox_area", "admin_level", "location")} for p in r["results"]]
r = get("projects", q="Tunghai", per_page=10)
out["projects"] = [{k: p.get(k) for k in ("id", "slug", "title", "project_type", "observations_count")} for p in r["results"]]
# 校園大致範圍（東海大學，約 24.175–24.188N, 120.594–120.607E）
bb = dict(nelat=24.1885, nelng=120.6075, swlat=24.1735, swlng=120.5935)
for qg in ["research,needs_id", "research"]:
    r = get("observations", per_page=1, quality_grade=qg, **bb)
    out["bbox_" + qg] = r["total_results"]
r = get("observations", per_page=3, quality_grade="research,needs_id", order_by="observed_on", photo_license="cc-by,cc-by-nc,cc0,cc-by-sa,cc-by-nc-sa", locale="zh-TW", **bb)
out["bbox_licensed"] = r["total_results"]
out["sample"] = [{"date": o.get("observed_on"), "taxon": (o.get("taxon") or {}).get("name"), "zh": (o.get("taxon") or {}).get("preferred_common_name"), "user": o["user"]["login"], "lic": [p.get("license_code") for p in o.get("photos", [])], "place_guess": o.get("place_guess")} for o in r["results"]]
r = get("observations/species_counts", per_page=5, quality_grade="research,needs_id", locale="zh-TW", **bb)
out["species_total"] = r["total_results"]
out["top"] = [(x["count"], x["taxon"]["name"], x["taxon"].get("preferred_common_name")) for x in r["results"]]
print("JSONOUT", json.dumps(out, ensure_ascii=False))
