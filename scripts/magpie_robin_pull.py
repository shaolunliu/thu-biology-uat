"""一次性：抓東海大學（iNat place 128110）全部鳥類觀察的日期、觀察者、物種、品質等級，給兩種鵲鴝時序分析用"""
import base64, gzip, json, time, urllib.parse, urllib.request
UA = {"User-Agent": "thu-biology-site (biology.thu.edu.tw)"}
def get(path, **q):
    url = "https://api.inaturalist.org/v1/" + path + "?" + urllib.parse.urlencode(q)
    for a in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=90) as r:
                return json.load(r)
        except Exception:
            time.sleep(5 * (a + 1))
    raise SystemExit("API 失敗：" + url)
taxa = {}
for n in ["Copsychus malabaricus", "Copsychus saularis"]:
    for t in get("taxa", q=n, rank="species", per_page=5)["results"]:
        if t["name"] == n:
            taxa[n] = t["id"]
rows, last = [], 0
while True:
    r = get("observations", place_id=128110, iconic_taxa="Aves", quality_grade="any", per_page=200,
            order_by="id", order="asc", id_above=last)
    res = r["results"]
    if not res:
        break
    for o in res:
        t = o.get("taxon") or {}
        anc = t.get("ancestor_ids") or []
        rows.append([o["id"], o.get("observed_on") or "", (o.get("user") or {}).get("id"), t.get("id"), t.get("rank"),
                     o.get("quality_grade"), o.get("created_at", "")[:10],
                     next((k for k, v in taxa.items() if v == t.get("id") or v in anc), "")])
    last = res[-1]["id"]
    time.sleep(1)
out = {"taxa": taxa, "n": len(rows), "cols": ["id", "observed_on", "user", "taxon_id", "rank", "quality", "created", "target"], "rows": rows}
print("B64GZ", base64.b64encode(gzip.compress(json.dumps(out).encode())).decode())
print("N", len(rows), taxa)
