#!/usr/bin/env python3
"""自動更新每位老師的近期論文 → data/publications.json

資料來源優先順序：
  1. ORCID 公開 API（老師本人維護的著作清單，最準確）
  2. OpenAlex 作者編號（可限定作者單位為東海大學）
  3. OpenAlex 姓名＋東海大學單位搜尋（沒有任何編號時的備案）

每位老師保留近 YEARS 年內最新 MAX_ITEMS 篇；排除 people.json 中 scholar.exclude_doi 的 DOI，
並合併 scholar.extra 手動補充的論文。抓取失敗時保留舊資料，不會把清單清空。
同時輸出 publications_report.md，列出本次新增的論文供系辦檢查。

用法：python3 update_publications.py   （只用標準函式庫）
"""
import difflib
import html
import json
import time
import urllib.parse
import urllib.request
from datetime import date
from pathlib import Path

ROOT = Path(__file__).parent
PEOPLE = ROOT / "data/people.json"
OUT = ROOT / "data/publications.json"
REPORT = ROOT / "publications_report.md"

TUNGHAI = "I169090423"          # OpenAlex 東海大學機構編號
YEARS = 5
MAX_ITEMS = 10
MAILTO = "biology@thu.edu.tw"   # OpenAlex 禮貌池
SKIP_TYPES = {"editorial", "erratum", "paratext", "dataset", "letter", "peer-review",
              "conference-abstract", "retraction", "other", "supplementary-materials"}


def get_json(url, headers=None):
    req = urllib.request.Request(url, headers={"User-Agent": f"THU-Biology-site ({MAILTO})", **(headers or {})})
    with urllib.request.urlopen(req, timeout=40) as r:
        return json.loads(r.read().decode("utf-8"))


def norm_doi(d):
    d = (d or "").strip().lower()
    for p in ("https://doi.org/", "http://doi.org/", "doi:"):
        if d.startswith(p):
            d = d[len(p):]
    return d


# ---------------------------------------------------------------- ORCID
def from_orcid(orcid, since, with_type=False):
    data = get_json(f"https://pub.orcid.org/v3.0/{orcid}/works", {"Accept": "application/json"})
    out = []
    for g in data.get("group", []):
        s = g["work-summary"][0]
        wtype = (s.get("type") or "").lower()
        if wtype not in ("journal-article", "review", "preprint", "book", "book-chapter", ""):
            continue
        pd = s.get("publication-date") or {}
        y = int((pd.get("year") or {}).get("value") or 0)
        if y < since:
            continue
        m = (pd.get("month") or {}).get("value") or "01"
        dd = (pd.get("day") or {}).get("value") or "01"
        doi = ""
        for eid in (s.get("external-ids") or {}).get("external-id", []):
            if eid.get("external-id-type") == "doi":
                doi = norm_doi(eid.get("external-id-value"))
                break
        title = ((s.get("title") or {}).get("title") or {}).get("value", "").strip()
        if not title:
            continue
        it = {"year": y, "date": f"{y}-{m}-{dd}" if y else "", "title": title,
              "journal": ((s.get("journal-title") or {}) or {}).get("value", "") if s.get("journal-title") else "",
              "doi": doi}
        if with_type:
            it["_type"] = wtype
        out.append(it)
    return out


# ---------------------------------------------------------------- OpenAlex
def oa_query(filters):
    q = urllib.parse.urlencode({
        "filter": ",".join(filters), "sort": "publication_date:desc", "per_page": 50,
        "select": "title,publication_date,publication_year,doi,primary_location,type", "mailto": MAILTO})
    res = get_json("https://api.openalex.org/works?" + q)
    out = []
    for w in res.get("results", []):
        if w.get("type") in SKIP_TYPES or not w.get("title"):
            continue
        src = ((w.get("primary_location") or {}).get("source") or {}).get("display_name", "")
        out.append({"year": w.get("publication_year"), "date": w.get("publication_date", ""),
                    "title": w["title"].strip(), "journal": src, "doi": norm_doi(w.get("doi"))})
    return out


def from_openalex(sch, name_en, since):
    today = date.today().isoformat()
    base = [f"from_publication_date:{since}-01-01", f"to_publication_date:{today}"]
    if sch.get("openalex"):
        f = base + ["author.id:" + "|".join(sch["openalex"])]
    else:
        f = base + [f"raw_author_name.search:{name_en}"]
    if sch.get("tunghai_only", True) or not sch.get("openalex"):
        f.append(f"authorships.institutions.lineage:{TUNGHAI}")
    return oa_query(f)


def from_openalex_orcid(orcid, since):
    """用 ORCID 編號查 OpenAlex（作者本人確認過 ORCID 時使用，不限東海單位）"""
    today = date.today().isoformat()
    return oa_query([f"from_publication_date:{since}-01-01", f"to_publication_date:{today}",
                     f"author.orcid:https://orcid.org/{orcid}"])


# ---------------------------------------------------------------- main
def tidy(t):
    """去掉多餘空白、換行與 HTML 符號（&amp; 等）"""
    return html.unescape(" ".join(str(t or "").split()))


def clean(items, sch):
    for it in items:
        it["title"], it["journal"] = tidy(it.get("title")), tidy(it.get("journal"))
    excl = {norm_doi(d) for d in sch.get("exclude_doi", [])}
    seen, out = set(), []
    # 有 DOI 的先處理；沒有 DOI 的論文若與已收論文同標題（去標點、不分大小寫）就略過
    allitems = sorted(items + sch.get("extra", []), key=lambda i: not i.get("doi"))
    for it in allitems:
        doi = norm_doi(it.get("doi"))
        tkey = "t:" + "".join(ch for ch in it["title"].lower() if ch.isalnum())
        if (doi and (doi in seen or doi in excl)) or (not doi and tkey in seen):
            continue
        seen.update(k for k in (doi, tkey) if k)
        out.append(it)
    out.sort(key=lambda i: (i.get("date") or str(i.get("year") or "")), reverse=True)
    return out  # 完整清單；網站只列前 MAX_ITEMS 篇，總數另存 counts


# ---------------------------------------------------------------- 全部著作（確認過 ORCID 的老師）
PREPRINT_PREFIX = ("10.1101/", "10.21203/", "10.22541/", "10.48550/", "10.2139/", "10.20944/")


def tkey(t):
    return "".join(ch for ch in (t or "").lower() if ch.isalnum())


def similar(a, b):
    a, b = tkey(a)[:120], tkey(b)[:120]
    return bool(a) and bool(b) and difflib.SequenceMatcher(None, a, b).ratio() >= 0.93


def fill_from_openalex(items):
    """ORCID 缺年份或期刊時，依 DOI 向 OpenAlex 補（只補欄位，不新增論文）"""
    need = [i for i in items if i.get("doi") and (not i.get("year") or not i.get("journal"))]
    for k in range(0, len(need), 40):
        chunk = need[k:k + 40]
        q = urllib.parse.urlencode({"filter": "doi:" + "|".join("https://doi.org/" + i["doi"] for i in chunk),
                                    "per_page": 50, "select": "doi,publication_year,publication_date,primary_location",
                                    "mailto": MAILTO})
        res = None
        for n in range(5):
            try:
                res = get_json("https://api.openalex.org/works?" + q)
                break
            except Exception:
                time.sleep(5 * (n + 1))
        found = {norm_doi(w.get("doi")): w for w in (res or {}).get("results", [])}
        for i in chunk:
            w = found.get(i["doi"])
            if not w:
                continue
            if not i.get("year") and w.get("publication_year"):
                i["year"], i["date"] = w["publication_year"], w.get("publication_date") or str(w["publication_year"])
            if not i.get("journal"):
                i["journal"] = ((w.get("primary_location") or {}).get("source") or {}).get("display_name", "") or ""


def full_list(sch):
    """老師 ORCID 上的全部著作：排除 exclude_doi、更正啟事、已正式刊出的預印本與重複條目"""
    items = from_orcid(sch["orcid"], 0, with_type=True)
    for it in items:
        it["title"], it["journal"] = tidy(it.get("title")), tidy(it.get("journal"))
    excl = {norm_doi(d) for d in sch.get("exclude_doi", [])}
    items = [i for i in items + [dict(x) for x in sch.get("extra", [])]
             if norm_doi(i.get("doi")) not in excl
             and not tkey(i["title"]).startswith(("authorcorrection", "correction", "erratum", "corrigendum"))]
    is_pre = lambda i: i.get("_type") == "preprint" or norm_doi(i.get("doi")).startswith(PREPRINT_PREFIX)
    pubd = [i for i in items if not is_pre(i)]
    items = [i for i in items if not (is_pre(i) and any(similar(i["title"], j["title"]) for j in pubd))]
    out, seen = [], set()
    for it in sorted(items, key=lambda i: not i.get("doi")):  # 有 DOI 的優先保留
        doi = norm_doi(it.get("doi"))
        if (doi and doi in seen) or (not doi and any(similar(it["title"], o["title"]) for o in out)):
            continue
        seen.add(doi)
        it.pop("_type", None)
        out.append(it)
    try:
        fill_from_openalex(out)
    except Exception as ex:
        print(f"! OpenAlex 補年份失敗：{ex}")
    out.sort(key=lambda i: (int(i.get("year") or 0), i.get("date") or ""), reverse=True)
    return out


def main():
    people = json.loads(PEOPLE.read_text(encoding="utf-8"))
    old = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {"by_teacher": {}}
    since = date.today().year - YEARS
    result, counts, report, allpubs = {}, {}, [], {}
    for f in people["faculty"]:
        sch = f.get("scholar", {})
        slug, items, src = f["slug"], [], ""
        if sch.get("confirmed") and sch.get("orcid"):
            try:
                allpubs[slug] = full_list(sch)
                print(f"✓ {f['name']}: 全部著作 {len(allpubs[slug])} 篇")
            except Exception as ex:
                print(f"! {f['name']}: 全部著作抓取失敗（{ex}），沿用舊資料")
                prev = old.get("all_by_teacher")
                if isinstance(prev, dict) and slug in prev:
                    allpubs[slug] = prev[slug]
        try:
            if sch.get("orcid"):
                items, src = from_orcid(sch["orcid"], since), "ORCID"
                if sch.get("confirmed") and not sch.get("orcid_only"):
                    # 老師本人確認過 ORCID：ORCID 清單不完整時，用 OpenAlex 依同一 ORCID 補齊
                    try:
                        more = from_openalex_orcid(sch["orcid"], since)
                        if more:
                            items, src = items + more, "ORCID＋OpenAlex"
                    except Exception as ex:
                        print(f"! {f['name']}: OpenAlex 補充失敗（{ex}），只用 ORCID")
            if not items:
                items, src = from_openalex(sch, f["name_en"], since), "OpenAlex"
        except Exception as ex:  # 網路錯誤：沿用舊資料
            print(f"! {f['name']}: {ex}；沿用舊資料")
            result[slug] = old["by_teacher"].get(slug, [])
            if slug in old.get("counts", {}):
                counts[slug] = old["counts"][slug]
            continue
        full = clean(items, sch)
        recent = [i for i in full if int(i.get("year") or 0) >= since]
        # 近五年沒有論文、只有手動補充的較早論文時，全部列出（網頁標題改為「發表論文」）
        items = recent[:MAX_ITEMS] if recent else full
        counts[slug] = len(recent)
        if not items and old["by_teacher"].get(slug):
            items = old["by_teacher"][slug]  # 新來源查無資料時不清空
            counts[slug] = old.get("counts", {}).get(slug, len(items))
        old_keys = {norm_doi(i.get("doi")) or i["title"].lower() for i in old["by_teacher"].get(slug, [])}
        new = [i for i in items if (norm_doi(i.get("doi")) or i["title"].lower()) not in old_keys]
        for i in new:
            report.append(f"- **{f['name']}**（{src}）{i.get('year')}：{i['title']} — {i.get('journal','')} {('https://doi.org/' + i['doi']) if i.get('doi') else ''}")
        result[slug] = items
        print(f"✓ {f['name']}: {counts[slug]} 篇（列出 {len(items)}）（{src}，新增 {len(new)}）")
        time.sleep(0.3)
    OUT.write_text(json.dumps({
        "_說明": old.get("_說明", "由 update_publications.py 自動產生"),
        "updated": date.today().isoformat(),
        "source_note": "以各老師 ORCID 為主，無 ORCID 時使用 OpenAlex；老師確認過 ORCID 者另以 OpenAlex 依 ORCID 補齊。",
        "counts": counts,
        "by_teacher": result,
        "all_by_teacher": allpubs}, ensure_ascii=False, indent=2), encoding="utf-8")
    REPORT.write_text(f"# 論文更新報告 {date.today().isoformat()}\n\n"
                      + ("\n".join(report) if report else "本次沒有新增論文。")
                      + "\n\n若有誤收的論文，請把 DOI 加到 data/people.json 該老師的 scholar.exclude_doi。\n",
                      encoding="utf-8")


if __name__ == "__main__":
    main()
