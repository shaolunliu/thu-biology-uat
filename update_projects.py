#!/usr/bin/env python3
"""從東海大學教師歷程系統（resume.thu.edu.tw）抓各專任老師的「研究計畫」，寫入 data/projects.json。

只收老師已公開的資料，內容照學校頁面原樣保存（計畫名稱、類別或補助單位、執行期間），不增補、不推論。
老師未公開或抓取失敗時，該老師不寫資料，系網個人頁就不顯示「研究計畫」區塊。
抓取失敗（例如連不上學校網站）時保留上一次的資料，不會把已有的資料清掉。

用法：python3 update_projects.py
帳號對照：先看 data/people.json 該老師的 "resume" 欄位，沒有就從生科系教師清單頁比對姓名，再沒有就用 email 帳號。
"""
import html, json, re, sys, time, urllib.parse, urllib.request
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BASE = "https://resume.thu.edu.tw"
DEPT = BASE + "/dept/" + urllib.parse.quote("37-生科系")
OUT = ROOT / "data" / "projects.json"


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (thu-biology-site project sync)"})
    with urllib.request.urlopen(req, timeout=40) as r:
        return r.read().decode("utf-8", errors="replace")


def text(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", s))).strip()


def dept_accounts(people):
    """生科系教師清單頁上的 /portfolio/main/<帳號> 連結，依姓名對照"""
    try:
        s = get(DEPT)
    except Exception as ex:
        print(f"::warning::教師清單頁抓不到：{ex}")
        return {}
    found = {}
    for m in re.finditer(r'href="/portfolio/main/([A-Za-z0-9._-]+)[^"]*"', s):
        near = text(s[m.start(): m.end() + 600])[:200]  # 連結本身與緊接的文字
        for p in people:
            if p["name"] in near and p["name"] not in found:
                found[p["name"]] = m.group(1)
                break
    return found


def parse(s):
    secs = []
    parts = re.split(r'<div class="pf-section" data-section-id="section-(A\d\d)">', s)
    for code, body in zip(parts[1::2], parts[2::2]):
        tm = re.search(r'<div class="pf-section-title">(.*?)<span class="pf-section-count"', body, re.S)
        title = text(tm.group(1)) if tm else code
        items = []
        for raw in re.findall(r'<span class="pf-list-text">(.*?)</span>', body, re.S):
            sm = re.search(r"<strong>(.*?)</strong>", raw, re.S)
            if sm:
                who = text(raw[: sm.start()]).rstrip("，, ")
                rest = text(raw[sm.end():]).lstrip("，, ")
                items.append({"who": who, "name": text(sm.group(1)), "rest": rest})
            else:
                items.append({"who": "", "name": text(raw), "rest": ""})
        if items:
            secs.append({"code": code, "title": title, "items": items})
    if secs:
        return "public", secs
    return ("not_public" if "尚未公開" in s else "empty"), []


def main():
    people = json.loads((ROOT / "data" / "people.json").read_text(encoding="utf-8"))["faculty"]
    old = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {"faculty": {}}
    accts = dept_accounts(people)
    res, report = {}, []
    for p in people:
        acct = p.get("resume") or accts.get(p["name"])
        if not acct and p.get("email", "").split("@")[-1] in ("thu.edu.tw", "go.thu.edu.tw"):
            acct = p["email"].split("@")[0]
        if not acct:
            report.append((p["name"], "找不到帳號"))
            continue
        url = f"{BASE}/portfolio/main/{acct}/A00"
        try:
            status, secs = parse(get(url))
        except Exception as ex:
            status, secs = "error", []
            print(f"::warning::{p['name']}（{acct}）抓取失敗：{ex}")
        if status == "error" and p["slug"] in old.get("faculty", {}):
            res[p["slug"]] = old["faculty"][p["slug"]]  # 這次連不上，保留上次資料
        elif status == "public":
            res[p["slug"]] = {"account": acct, "url": url, "sections": secs}
        n = sum(len(x["items"]) for x in secs)
        report.append((p["name"], {"public": f"已公開 {n} 筆", "not_public": "尚未公開", "empty": "頁面沒有計畫資料",
                                   "error": "抓取失敗"}[status] + f"（{acct}）"))
        time.sleep(0.5)
    if not res and old.get("faculty"):
        print("::warning::這次一筆都沒抓到，保留舊資料")
        return
    changed = res != old.get("faculty")
    data = {"_說明": "由 update_projects.py 從 resume.thu.edu.tw 自動產生，請勿手動修改。只收老師已公開的研究計畫。",
            "updated": date.today().isoformat() if changed else old.get("updated", date.today().isoformat()),
            "faculty": res}
    OUT.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print("帳號對照（教師清單頁）：", json.dumps(accts, ensure_ascii=False))
    for name, r in report:
        print(f"{name}：{r}")


if __name__ == "__main__":
    sys.exit(main())
