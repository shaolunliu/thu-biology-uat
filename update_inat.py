"""東海校園生物觀察：從 iNaturalist 公開 API 抓東海大學校園（place 128110）的觀察紀錄，寫成 data/inat.json。

只收研究級與待鑑定紀錄；照片只收可再利用的 CC 授權（不含 ND 與保留所有權利），網頁上標示拍攝者與授權並連回 iNaturalist。
連不上或資料異常時保留上次的檔案，不中斷建置。
  python3 update_inat.py            # 寫入 data/inat.json
  python3 update_inat.py --stdout   # 只印出（UAT 一次性腳本用）
"""
import json
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

PLACE = 128110          # iNaturalist place「東海大學 Tunghai University, TW」
QG = "research,needs_id"
LICENSES = ["cc0", "cc-by", "cc-by-sa", "cc-by-nc", "cc-by-nc-sa"]
LIC_LABEL = {"cc0": "CC0", "cc-by": "CC BY", "cc-by-sa": "CC BY-SA", "cc-by-nc": "CC BY-NC", "cc-by-nc-sa": "CC BY-NC-SA"}
OUT = Path(__file__).resolve().parent / "data" / "inat.json"
TW = timezone(timedelta(hours=8))


def get(path, **q):
    url = "https://api.inaturalist.org/v1/" + path + "?" + urllib.parse.urlencode(q)
    req = urllib.request.Request(url, headers={"User-Agent": "thu-biology-site (biology.thu.edu.tw)"})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.load(r)
        except Exception:
            if attempt == 2:
                raise
            time.sleep(5)


def taxon(t):
    return {"name": t.get("name", ""), "rank": t.get("rank", ""), "zh": t.get("preferred_common_name") or "",
            "group": t.get("iconic_taxon_name") or ""}


def photo(p, size="medium"):
    lic = (p or {}).get("license_code")
    if lic not in LICENSES or not p.get("url"):
        return None
    url = p["url"].replace("/square.", f"/{size}.")
    if not url.startswith("https://"):
        return None
    return {"url": url, "license": LIC_LABEL[lic]}


def obs_list(**q):
    r = get("observations", place_id=PLACE, quality_grade=QG, photos="true", photo_license=",".join(LICENSES),
            locale="zh-TW", order_by="observed_on", order="desc", **q)
    out = []
    for o in r["results"]:
        if not o.get("taxon"):
            continue
        ph = next((x for x in (photo(p) for p in o.get("photos", [])) if x), None)
        if not ph:
            continue
        u = o.get("user") or {}
        out.append({"id": o["id"], "url": f"https://www.inaturalist.org/observations/{int(o['id'])}",
                    "date": o.get("observed_on") or "", "taxon": taxon(o["taxon"]),
                    "observer": u.get("name") or u.get("login") or "", "photo": ph,
                    "grade": o.get("quality_grade")})
    return out


def main():
    today = datetime.now(TW).date()
    d1 = (today - timedelta(days=6)).isoformat()
    total = get("observations", place_id=PLACE, quality_grade=QG, per_page=1)["total_results"]
    species = get("observations/species_counts", place_id=PLACE, quality_grade=QG, per_page=1)["total_results"]
    week_total = get("observations", place_id=PLACE, quality_grade=QG, d1=d1, per_page=1)["total_results"]
    week_species = get("observations/species_counts", place_id=PLACE, quality_grade=QG, d1=d1, per_page=1)["total_results"]
    recent = obs_list(per_page=12)
    week = obs_list(d1=d1, per_page=30)
    sc = get("observations/species_counts", place_id=PLACE, quality_grade=QG, locale="zh-TW", per_page=20)
    top = []
    for x in sc["results"]:
        t = x["taxon"]
        top.append({"count": x["count"], "taxon": taxon(t), "url": f"https://www.inaturalist.org/taxa/{int(t['id'])}",
                    "photo": photo(t.get("default_photo"), "square")})
    data = {"place_id": PLACE, "updated": datetime.now(TW).strftime("%Y-%m-%d"), "week_from": d1,
            "total": total, "species": species, "week_total": week_total, "week_species": week_species,
            "recent": recent, "week": week, "top": top}
    if total <= 0 or not recent:
        raise SystemExit("iNaturalist 回傳資料異常，保留上次的檔案")
    if "--stdout" in sys.argv:
        print("JSONOUT", json.dumps(data, ensure_ascii=False))
        return
    OUT.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"校園觀察 {total} 筆、{species} 種；本週 {week_total} 筆")


if __name__ == "__main__":
    main()
