"""東海路殺觀察：整理東海校園與周邊道路的野生動物路殺紀錄，寫成 data/roadkill.json。

資料來源
- 台灣動物路死觀察網公開資料集（GBIF，CC BY 4.0，只到 2017 年）
- iNaturalist 註記為死亡、說明寫到路殺或車輛的脊椎動物紀錄（補充）
校園範圍用 iNaturalist 的「東海大學」地點邊界；熱點路段用約 150 公尺網格統計，路名以 OpenStreetMap（Nominatim）反查。
資料不會再變，一次產生後提交即可：
  python3 update_roadkill.py            # 寫入 data/roadkill.json（需要外部網路）
  python3 update_roadkill.py --stdout   # 只印出（UAT 一次性腳本用）
"""
import json
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

UA = {"User-Agent": "thu-biology-site (biology.thu.edu.tw)"}
DATASET = "db09684b-0fd1-431e-b5fa-4c1532fbdb14"
DATASET_DOI = "https://doi.org/10.15468/cidkqi"
PLACE = 128110
AREA = (24.160, 120.580, 24.200, 120.620)   # 南、西、北、東：東海校園與周邊道路
CELL = 0.0015                              # 熱點網格約 150 公尺
OUT = Path(__file__).resolve().parent / "data" / "roadkill.json"
GROUP = {"Aves": "鳥類", "Mammalia": "哺乳類", "Amphibia": "兩棲類", "Reptilia": "爬行類",
         "Squamata": "爬行類", "Testudines": "爬行類", "Crocodylia": "爬行類"}


def get(url, **q):
    full = url + ("?" + urllib.parse.urlencode(q, doseq=True) if q else "")
    for attempt in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(full, headers=UA), timeout=60) as r:
                return json.load(r)
        except Exception:
            if attempt == 2:
                raise
            time.sleep(5)


def wkt(b):
    s, w, n, e = b
    return f"POLYGON(({w} {s},{e} {s},{e} {n},{w} {n},{w} {s}))"


def in_ring(lng, lat, ring):
    inside = False
    for (x1, y1), (x2, y2) in zip(ring, ring[1:] + ring[:1]):
        if (y1 > lat) != (y2 > lat) and lng < (x2 - x1) * (lat - y1) / (y2 - y1) + x1:
            inside = not inside
    return inside


def in_campus(lng, lat, polys):
    return any(in_ring(lng, lat, p[0]) and not any(in_ring(lng, lat, h) for h in p[1:]) for p in polys)


# iNaturalist 的中文名與台灣常用名不同，或查不到時補上
ZH = {"Paguma larvata": "白鼻心", "Apus nipalensis": "小雨燕"}


def zh_name(name, rank):
    if name in ZH:
        return ZH[name]
    zh = ""
    try:
        r = get("https://api.inaturalist.org/v1/taxa", q=name, locale="zh-TW", per_page=5)
        for t in r["results"]:
            if t.get("name") == name:
                zh = t.get("preferred_common_name") or ""
                break
    except Exception:
        pass
    time.sleep(1)
    ZH[name] = zh
    return zh


def main():
    g = get("https://api.inaturalist.org/v1/places/" + str(PLACE))["results"][0]["geometry_geojson"]
    polys = g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]
    recs = []
    r = get("https://api.gbif.org/v1/occurrence/search", datasetKey=DATASET, geometry=wkt(AREA), limit=300)
    for o in r["results"]:
        if o.get("decimalLatitude") is None:
            continue
        rank = (o.get("taxonRank") or "").lower()
        name = o.get("species") if rank in ("species", "subspecies") and o.get("species") else (o.get("genericName") if rank == "genus" else None) or o.get("scientificName", "").split(" (")[0]
        if rank not in ("species", "subspecies", "genus"):
            name = o.get(rank) or o.get("family") or o.get("order") or o.get("class") or name
        recs.append({"src": "TaiRON", "id": o["gbifID"], "date": (o.get("eventDate") or "")[:10], "year": o.get("year"),
                     "lat": round(o["decimalLatitude"], 5), "lng": round(o["decimalLongitude"], 5),
                     "name": name, "rank": "species" if rank == "subspecies" else rank,
                     "group": GROUP.get(o.get("class")) or GROUP.get(o.get("order")) or "其他"})
    # iNaturalist：只收說明寫到路殺或車輛的脊椎動物死亡紀錄
    r = get("https://api.inaturalist.org/v1/observations", term_id=17, term_value_id=19, per_page=200, locale="zh-TW",
            iconic_taxa="Aves,Mammalia,Reptilia,Amphibia", swlat=AREA[0], swlng=AREA[1], nelat=AREA[2], nelng=AREA[3])
    for o in r["results"]:
        if not re.search(r"路殺|路死|被車|機車|摩托車|汽車|撞|road", o.get("description") or "", re.I) or not o.get("geojson"):
            continue
        t = o["taxon"]
        lng, lat = o["geojson"]["coordinates"]
        rank = t.get("rank", "")
        name = " ".join(t["name"].split()[:2]) if rank in ("subspecies", "variety") else t["name"]
        recs.append({"src": "iNaturalist", "id": o["id"], "date": o.get("observed_on") or "", "year": int((o.get("observed_on") or "0")[:4]),
                     "lat": round(lat, 5), "lng": round(lng, 5), "name": name, "rank": "species" if rank in ("subspecies", "variety") else rank,
                     "group": {"Aves": "鳥類", "Mammalia": "哺乳類", "Reptilia": "爬行類", "Amphibia": "兩棲類"}.get(t.get("iconic_taxon_name"), "其他"),
                     "url": f"https://www.inaturalist.org/observations/{int(o['id'])}"})
    for x in recs:
        x["zh"] = zh_name(x["name"], x["rank"])
        x["campus"] = in_campus(x["lng"], x["lat"], polys)
    recs.sort(key=lambda x: x["date"])
    # 物種排行
    sp = {}
    for x in recs:
        k = x["name"]
        sp.setdefault(k, {"name": k, "zh": x["zh"], "rank": x["rank"], "group": x["group"], "count": 0})["count"] += 1
    top = sorted(sp.values(), key=lambda s: (-s["count"], s["name"]))
    # 熱點網格
    cells = {}
    for x in recs:
        key = (int(x["lat"] // CELL), int(x["lng"] // CELL))
        cells.setdefault(key, []).append(x)
    hot = []
    for key, xs in sorted(cells.items(), key=lambda kv: -len(kv[1])):
        if len(xs) < 2 or len(hot) >= 6:
            continue
        lat = sum(x["lat"] for x in xs) / len(xs)
        lng = sum(x["lng"] for x in xs) / len(xs)
        road = ""
        try:
            a = get("https://nominatim.openstreetmap.org/reverse", format="jsonv2", lat=lat, lon=lng, zoom=17, **{"accept-language": "zh-TW"})
            ad = a.get("address", {})
            road = ad.get("road") or ad.get("pedestrian") or ad.get("footway") or ""
            near = ad.get("amenity") or ad.get("university") or ""
            if near and near not in road:
                road = f"{road}（{near}附近）" if road else f"{near}附近"
        except Exception:
            pass
        time.sleep(1.2)
        hot.append({"lat": round(lat, 5), "lng": round(lng, 5), "count": len(xs), "road": road,
                    "groups": sorted({x["group"] for x in xs}), "campus": any(x["campus"] for x in xs)})
    years = sorted({x["year"] for x in recs if x["src"] == "TaiRON" and x["year"]})
    data = {"area": AREA, "campus_polygons": [[[[round(a, 5), round(b, 5)] for a, b in ring] for ring in p] for p in polys],
            "dataset_doi": DATASET_DOI, "years": [years[0], years[-1]] if years else [],
            "total": len(recs), "taiRON": sum(x["src"] == "TaiRON" for x in recs),
            "inat": sum(x["src"] == "iNaturalist" for x in recs), "in_campus": sum(x["campus"] for x in recs),
            "species": len(top), "records": recs, "top": top, "hotspots": hot}
    if data["taiRON"] == 0:
        raise SystemExit("沒有抓到路殺社資料，保留上次的檔案")
    if "--stdout" in sys.argv:
        print("JSONOUT", json.dumps(data, ensure_ascii=False))
        return
    OUT.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"路殺紀錄 {data['total']} 筆（校園內 {data['in_campus']}）、{data['species']} 類")


if __name__ == "__main__":
    main()
