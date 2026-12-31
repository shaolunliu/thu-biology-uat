"""每月檢查系網對外連結（GitHub Actions：.github/workflows/linkcheck.yml）。

先 `python3 build.py`，再執行本程式：從 dist/ 的網頁找出所有對外連結逐一測試，
結果寫到 linkcheck_report.md（也會放進 Actions 執行摘要）。
加 --issue 時，有失效連結就開／更新 GitHub issue 通知；全部正常就把舊 issue 關掉。

分類：
- 失效：404、410、400、5xx（重試後仍失敗）、網域不存在。會發通知。
- 擋自動程式：出版社（DOI）、Google Scholar、ORCID、iNaturalist 等回 401／403／429，
  訪客用瀏覽器可以正常開，不算失效，只記數量。
- 其他 401／403／429、連線逾時、憑證錯誤：列在報告供抽查，不發通知
  （學校系統常擋國外主機，GitHub Actions 在美國）。
"""
import argparse, collections, json, os, socket, ssl, sys, time
import concurrent.futures as cf
import urllib.error, urllib.request
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit

DIST = Path(__file__).with_name("dist")
REPORT = Path(__file__).with_name("linkcheck_report.md")
ISSUE_TITLE = "系網對外連結檢查：有失效連結"

# 自己的網域與地圖圖磚不測
SKIP_HOSTS = {"biology.thu.edu.tw", "tile.openstreetmap.org"}
# 這些網站會擋自動程式（403 等），瀏覽器正常；連到它們的 401/403/429 不算失效
BOT_BLOCK_HOSTS = (
    "doi.org", "scholar.google.com", "orcid.org", "inaturalist.org", "researchgate.net",
    "wiley.com", "sciencedirect.com", "elsevier.com", "springer.com", "springeropen.com",
    "nature.com", "tandfonline.com", "oup.com", "science.org", "pnas.org", "cell.com",
    "mdpi.com", "frontiersin.org", "acs.org", "rsc.org", "cambridge.org", "sagepub.com",
    "jstor.org", "biomedcentral.com", "plos.org", "iop.org", "ieee.org", "annualreviews.org",
    "bioone.org", "asm.org", "jbc.org", "aip.org", "degruyter.com", "karger.com",
    "thieme-connect.com", "lww.com", "jamanetwork.com", "nejm.org", "thelancet.com",
    "facebook.com", "instagram.com", "linkedin.com", "x.com", "twitter.com",
)
BLOCK_CODES = {401, 403, 429, 999}
UA = "Mozilla/5.0 (compatible; thu-biology-linkcheck; +https://biology.thu.edu.tw/)"
TW = timezone(timedelta(hours=8))


def host_of(u):
    return (urlsplit(u).hostname or "").lower()


def is_bot_host(h):
    return any(h == d or h.endswith("." + d) for d in BOT_BLOCK_HOSTS)


class _Links(HTMLParser):
    def __init__(self, page, out):
        super().__init__()
        self.page, self.out = page, out

    def handle_starttag(self, tag, attrs):
        rel = (dict(attrs).get("rel") or "").lower()
        if tag == "link" and ("preconnect" in rel or "dns-prefetch" in rel):
            return  # 只是預先連線，不是給人點的連結
        for k, v in attrs:
            if k in ("href", "src") and v and v.startswith(("http://", "https://")):
                if host_of(v) not in SKIP_HOSTS:
                    self.out[v.strip()].add(self.page)


def collect():
    out = collections.defaultdict(set)
    for f in sorted(DIST.rglob("*.html")):
        if f.name == "preview.html":  # 單檔預覽，內容與各頁重複
            continue
        _Links(str(f.relative_to(DIST)), out).feed(f.read_text(errors="ignore"))
    return out


def probe(u):
    """回傳 (狀態碼, 最後網址, 錯誤種類)。錯誤種類：''、dns、timeout、ssl、conn。"""
    last = (0, u, "conn")
    for method in ("HEAD", "GET"):
        req = urllib.request.Request(u, method=method, headers={"User-Agent": UA, "Accept": "*/*"})
        try:
            with urllib.request.urlopen(req, timeout=25) as r:
                return r.status, r.geturl(), ""
        except urllib.error.HTTPError as e:
            last = (e.code, e.geturl() or u, "")
            if method == "HEAD":  # 很多網站不接受 HEAD，改用 GET 再試
                continue
            return last
        except urllib.error.URLError as e:
            r = e.reason
            if isinstance(r, socket.gaierror):
                kind = "dns"
            elif isinstance(r, ssl.SSLError):
                kind = "ssl"
            elif isinstance(r, (socket.timeout, TimeoutError)):
                kind = "timeout"
            else:
                kind = "conn"
            last = (0, u, kind)
        except (socket.timeout, TimeoutError):
            last = (0, u, "timeout")
        except Exception:
            last = (0, u, "conn")
    return last


def classify(u, code, final, kind):
    if kind == "dns":
        return "broken", "網域不存在"
    if kind:
        return "unreachable", {"timeout": "連線逾時", "ssl": "憑證錯誤", "conn": "連不上"}[kind]
    if 200 <= code < 400:
        return "ok", str(code)
    if code in BLOCK_CODES:
        if is_bot_host(host_of(u)) or is_bot_host(host_of(final)):
            return "blocked", str(code)
        return "check", str(code)
    return "broken", str(code)


def check(u):
    code, final, kind = probe(u)
    cat, why = classify(u, code, final, kind)
    if cat in ("broken", "unreachable") and kind != "dns":
        time.sleep(20)  # 暫時性錯誤再試一次
        code, final, kind = probe(u)
        cat, why = classify(u, code, final, kind)
    return u, cat, why


def pages_str(pages, n=3):
    p = sorted(pages)
    return "、".join(p[:n]) + (f" 等 {len(p)} 頁" if len(p) > n else "")


def report(links, results, run_url):
    by = collections.defaultdict(list)
    for u, cat, why in results:
        by[cat].append((u, why))
    now = datetime.now(TW).strftime("%Y-%m-%d %H:%M")
    L = [f"檢查時間 {now}（台灣時間），共 {len(results)} 個對外連結。", ""]
    L.append(f"- 失效：**{len(by['broken'])}** 個")
    L.append(f"- 正常：{len(by['ok'])} 個")
    L.append(f"- 擋自動程式（出版社、Google Scholar、ORCID、iNaturalist 等，瀏覽器可開，不算失效）：{len(by['blocked'])} 個")
    L.append(f"- 請抽查（其他網站回 401／403／429）：{len(by['check'])} 個")
    L.append(f"- 連不上（逾時、憑證錯誤；學校系統可能擋國外主機）：{len(by['unreachable'])} 個")
    if run_url:
        L.append(f"- 執行紀錄：{run_url}")
    L.append("")
    if by["broken"]:
        L += ["## 失效連結", "", "| 狀況 | 連結 | 所在頁面 |", "|---|---|---|"]
        for u, why in sorted(by["broken"], key=lambda x: (x[1], x[0])):
            L.append(f"| {why} | {u.replace('|', '%7C')} | {pages_str(links[u])} |")
        L.append("")
        L.append("修法：在 `data/` 找到這個網址（`grep -rn '網址' data/`），換成新網址或拿掉。")
        L.append("")
    for cat, title in (("check", "請抽查（用瀏覽器開開看）"), ("unreachable", "連不上")):
        if by[cat]:
            L += [f"<details><summary>{title}：{len(by[cat])} 個</summary>", "",
                  "| 狀況 | 連結 | 所在頁面 |", "|---|---|---|"]
            for u, why in sorted(by[cat], key=lambda x: (x[1], x[0])):
                L.append(f"| {why} | {u.replace('|', '%7C')} | {pages_str(links[u])} |")
            L += ["", "</details>", ""]
    if by["blocked"]:
        c = collections.Counter(host_of(u) for u, _ in by["blocked"])
        L += [f"<details><summary>擋自動程式：{len(by['blocked'])} 個（依網站）</summary>", ""]
        L += [f"- {h}：{n}" for h, n in c.most_common()]
        L += ["", "</details>", ""]
    return "\n".join(L), by


def gh(method, path, body=None):
    url = f"https://api.github.com/repos/{os.environ['GITHUB_REPOSITORY']}{path}"
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers={
        "Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "Content-Type": "application/json",
    })
    with urllib.request.urlopen(req, timeout=30) as r:
        t = r.read()
        return json.loads(t) if t else None


def notify(md, n_broken):
    """有失效：開新 issue（指派給負責人）或更新舊 issue 並留言；沒有失效：關掉舊 issue。"""
    month = datetime.now(TW).strftime("%Y-%m")
    issues = gh("GET", "/issues?state=open&per_page=100&creator=github-actions%5Bbot%5D")
    old = next((i for i in issues if i.get("title") == ISSUE_TITLE and "pull_request" not in i), None)
    who = os.environ.get("LINKCHECK_ASSIGNEE", "").strip()
    head = "每月自動檢查（.github/workflows/linkcheck.yml）。修好後不用手動關，下次檢查全部正常會自動關閉。\n\n"
    if n_broken:
        if old:
            gh("PATCH", f"/issues/{old['number']}", {"body": head + md})
            gh("POST", f"/issues/{old['number']}/comments",
               {"body": f"{month} 檢查：仍有 {n_broken} 個失效連結，明細已更新在上方。"})
            print(f"已更新 issue #{old['number']}")
        else:
            body = {"title": ISSUE_TITLE, "body": head + md}
            try:
                new = gh("POST", "/issues", dict(body, assignees=[who] if who else []))
            except urllib.error.HTTPError as e:
                if e.code != 422 or not who:
                    raise
                new = gh("POST", "/issues", dict(body, body=f"@{who}\n\n" + body["body"]))
            print(f"已開 issue #{new['number']}：{new['html_url']}")
    elif old:
        gh("POST", f"/issues/{old['number']}/comments", {"body": f"{month} 檢查：對外連結全部正常，自動關閉。"})
        gh("PATCH", f"/issues/{old['number']}", {"state": "closed", "state_reason": "completed"})
        print(f"全部正常，已關閉 issue #{old['number']}")
    else:
        print("全部正常，不需通知")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--issue", action="store_true", help="依結果開／更新／關閉 GitHub issue")
    a = ap.parse_args()
    if not DIST.exists():
        sys.exit("找不到 dist/，請先執行 python3 build.py")
    links = collect()
    with cf.ThreadPoolExecutor(12) as ex:
        results = list(ex.map(check, sorted(links)))
    run_url = ""
    if os.environ.get("GITHUB_RUN_ID"):
        run_url = f"{os.environ['GITHUB_SERVER_URL']}/{os.environ['GITHUB_REPOSITORY']}/actions/runs/{os.environ['GITHUB_RUN_ID']}"
    md, by = report(links, results, run_url)
    REPORT.write_text(md + "\n")
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as f:
            f.write("# 系網對外連結檢查\n\n" + md + "\n")
    print(md)
    print("JSONOUT" + json.dumps({k: len(v) for k, v in by.items()}))
    if a.issue:
        try:
            notify(md, len(by["broken"]))
        except urllib.error.HTTPError as e:
            if e.code == 410:
                sys.exit("::error::這個 repo 沒有開啟 Issues，無法發通知（Settings → General → Features → Issues）")
            raise


if __name__ == "__main__":
    main()
