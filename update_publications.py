#!/usr/bin/env python3
"""自動更新每位老師的近期論文 → data/publications.json

資料來源優先順序：
  1. ORCID 公開 API（老師本人維護的著作清單，最準確）
  2. OpenAlex 作者編號（可限定作者單位為東海大學）
  3. OpenAlex 姓名＋東海大學單位搜尋（沒有任何編號時的備案）

每位老師保留近 YEARS 年內的全部論文；排除 people.json 中 scholar.exclude_doi 的 DOI，
並合併 scholar.extra 手動補充的論文。抓取失敗時保留舊資料，不會把清單清空。
同時輸出 publications_report.md，列出本次新增的論文供系辦檢查。

用法：python3 update_publications.py   （只用標準函式庫）
"""
import html
import json
import re
import time
import unicodedata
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
DROPPED = []  # OpenAlex 回傳但作者名字對不上、被濾掉的論文（寫進報告供人工檢查）


def _tokens(name):
    """名字拆成小寫字母片段：去重音，連字號、句點、逗號、空白都當分隔"""
    name = unicodedata.normalize("NFKD", str(name or ""))
    name = "".join(ch for ch in name if not unicodedata.combining(ch)).lower()
    return [t for t in re.split(r"[^a-z]+", name) if t]


def name_matches(raw, name_en, name_zh=""):
    """raw（論文上的作者寫法）是否就是這位老師：姓要對，名字的每個字都要對上。
    接受 Hui-Chen / Huichen / Hui Chen / H.-C. / H. C. / HC 等寫法，姓在前或在後都可以；
    英文名加中文名（Colin Kuo-Chang Wen）時，只寫其中一段也接受。"""
    raw = str(raw or "")
    if name_zh and name_zh in raw.replace(" ", ""):
        return True
    words = str(name_en or "").split()
    if len(words) < 2:
        return False
    surname = _tokens(words[-1])
    rt = _tokens(raw)
    if not surname or not rt:
        return False
    # 拿掉姓（不論在前或在後）
    s = surname[-1]
    if s not in rt:
        return False
    idx = len(rt) - 1 - rt[::-1].index(s) if rt[-1] == s else rt.index(s)
    given = rt[:idx] + rt[idx + 1:]
    if not given:
        return False
    gwords = words[:-1]
    variants = [gwords] + ([[w] for w in gwords] if len(gwords) > 1 else [])
    for v in variants:
        syl = [t for w in v for t in _tokens(w)]  # Hui-Chen → hui, chen
        if "".join(given) == "".join(syl):                       # huichen / hui chen
            return True
        if (len(syl) > 1 or v is gwords) and len(given) == len(syl) and all(g == y or g == y[0] for g, y in zip(given, syl)):
            return True                                          # h c / hui c
        if len(given) == 1 and given[0] == "".join(y[0] for y in syl) and len(syl) > 1:
            return True                                          # hc
    return False


def oa_query(filters, keep=None, who=""):
    """keep(authorships) 回傳 (是否保留, 作者寫法)；None 表示不檢查作者名字"""
    q = urllib.parse.urlencode({
        "filter": ",".join(filters), "sort": "publication_date:desc", "per_page": 50,
        "select": "title,publication_date,publication_year,doi,primary_location,type,authorships", "mailto": MAILTO})
    res = get_json("https://api.openalex.org/works?" + q)
    out = []
    for w in res.get("results", []):
        if w.get("type") in SKIP_TYPES or not w.get("title"):
            continue
        src = ((w.get("primary_location") or {}).get("source") or {}).get("display_name", "")
        item = {"year": w.get("publication_year"), "date": w.get("publication_date", ""),
                "title": w["title"].strip(), "journal": src, "doi": norm_doi(w.get("doi"))}
        if keep:
            ok, raw = keep(w.get("authorships") or [])
            if not ok:
                DROPPED.append(dict(item, who=who, raw=raw))
                continue
        out.append(item)
    return out


def _keep_by(pick, name_en, name_zh):
    """pick(authorship) 選出代表這位老師的作者；他的寫法要對得上老師的名字"""
    def keep(auths):
        mine = [a for a in auths if pick(a)]
        if not mine:
            # 大型合作論文的作者名單 OpenAlex 只回前 100 位，找不到老師時無法比對，照收
            return len(auths) >= 100, "（作者名單中找不到）"
        raws = [a.get("raw_author_name") or (a.get("author") or {}).get("display_name", "") for a in mine]
        return any(name_matches(r, name_en, name_zh) for r in raws), " / ".join(raws)
    return keep


def from_openalex(sch, name_en, since, name_zh="", who=""):
    today = date.today().isoformat()
    base = [f"from_publication_date:{since}-01-01", f"to_publication_date:{today}"]
    if sch.get("openalex"):
        f = base + ["author.id:" + "|".join(sch["openalex"])]
        ids = {"https://openalex.org/" + i for i in sch["openalex"]}
        keep = _keep_by(lambda a: (a.get("author") or {}).get("id") in ids, name_en, name_zh)
    else:
        f = base + [f"raw_author_name.search:{name_en}"]
        keep = _keep_by(lambda a: name_matches(a.get("raw_author_name"), name_en, name_zh), name_en, name_zh)
    if sch.get("tunghai_only", True) or not sch.get("openalex"):
        f.append(f"authorships.institutions.lineage:{TUNGHAI}")
    return oa_query(f, keep, who)


def from_openalex_orcid(orcid, since, name_en="", name_zh="", who=""):
    """用 ORCID 編號查 OpenAlex（作者本人確認過 ORCID 時使用，不限東海單位）。
    OpenAlex 偶爾把同名作者的論文掛到同一個 ORCID，所以掛這個 ORCID 的作者寫法也要對得上老師名字。"""
    today = date.today().isoformat()
    oid = f"https://orcid.org/{orcid}"
    keep = _keep_by(lambda a: (a.get("author") or {}).get("orcid") == oid, name_en, name_zh) if name_en else None
    return oa_query([f"from_publication_date:{since}-01-01", f"to_publication_date:{today}",
                     f"author.orcid:{oid}"], keep, who)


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
    return out  # 完整清單；網站列近 YEARS 年全部，總數另存 counts


def main():
    people = json.loads(PEOPLE.read_text(encoding="utf-8"))
    old = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {"by_teacher": {}}
    since = date.today().year - YEARS
    result, counts, report = {}, {}, []
    for f in people["faculty"]:
        sch = f.get("scholar", {})
        slug, items, src = f["slug"], [], ""
        try:
            if sch.get("orcid"):
                items, src = from_orcid(sch["orcid"], since), "ORCID"
                if sch.get("confirmed") and not sch.get("orcid_only"):
                    # 老師本人確認過 ORCID：ORCID 清單不完整時，用 OpenAlex 依同一 ORCID 補齊
                    try:
                        more = from_openalex_orcid(sch["orcid"], since, f["name_en"], f["name"], f["name"])
                        if more:
                            items, src = items + more, "ORCID＋OpenAlex"
                    except Exception as ex:
                        print(f"! {f['name']}: OpenAlex 補充失敗（{ex}），只用 ORCID")
            if not items:
                items, src = from_openalex(sch, f["name_en"], since, f["name"], f["name"]), "OpenAlex"
        except Exception as ex:  # 網路錯誤：沿用舊資料
            print(f"! {f['name']}: {ex}；沿用舊資料")
            result[slug] = old["by_teacher"].get(slug, [])
            if slug in old.get("counts", {}):
                counts[slug] = old["counts"][slug]
            continue
        full = clean(items, sch)
        recent = [i for i in full if int(i.get("year") or 0) >= since]
        # 近五年沒有論文、只有手動補充的較早論文時，全部列出（網頁標題改為「發表論文」）
        items = recent if recent else full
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
        "by_teacher": result}, ensure_ascii=False, indent=2), encoding="utf-8")
    excl = {f["name"]: {norm_doi(d) for d in f.get("scholar", {}).get("exclude_doi", [])} for f in people["faculty"]}
    shown = [d for d in DROPPED if norm_doi(d.get("doi")) not in excl.get(d["who"], set())]
    REPORT.write_text(f"# 論文更新報告 {date.today().isoformat()}\n\n"
                      + ("\n".join(report) if report else "本次沒有新增論文。")
                      + ("\n\n## 作者名字對不上、未收錄（OpenAlex）\n\n" + "\n".join(
                          f"- **{d['who']}**：論文上寫「{d['raw']}」｜{d.get('year')}：{d['title']} — {d.get('journal','')} "
                          + (f"https://doi.org/{d['doi']}" if d.get('doi') else "") for d in shown) if shown else "")
                      + "\n\n若有誤收的論文，請把 DOI 加到 data/people.json 該老師的 scholar.exclude_doi。\n",
                      encoding="utf-8")


if __name__ == "__main__":
    main()
