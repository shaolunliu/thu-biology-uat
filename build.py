#!/usr/bin/env python3
"""東海大學生命科學系 系網產生器

讀取 data/*.json，產生：
  dist/            正式網站（多頁靜態 HTML，可放 GitHub Pages 或學校主機）
  dist/preview.html 單一檔案預覽版（所有頁面合成一頁，方便手機或寄送檢視）

用法：python3 build.py
只用 Python 標準函式庫，不需安裝任何套件。
"""
import calendar
import json
import re
import os
import figgen
import shutil
from datetime import date, datetime, timedelta, timezone
from html import escape
from pathlib import Path

ROOT = Path(__file__).parent
DATA = ROOT / "data"
DIST = ROOT / "dist"
# 測試站：SITE_STAGING=1 時全站加 noindex，避免 Google 收錄測試網址而和正式站搶排名
STAGING = os.environ.get("SITE_STAGING") == "1"
# 網站所在路徑：GitHub Pages 專案網址為 /<repo名稱>/，正式網域為 /
BASE_PATH = "/" + os.environ.get("BASE_PATH", "").strip("/") + "/" if os.environ.get("BASE_PATH", "").strip("/") else "/"


def load(name):
    return json.loads((DATA / f"{name}.json").read_text(encoding="utf-8"))


SITE = load("site")
PEOPLE = load("people")
NEWS = load("news")
PAGES = load("pages")
PUBS = load("publications")["by_teacher"]
PROJECTS = load("projects") if (DATA / "projects.json").exists() else {}
PUB_N = load("publications").get("counts", {})
INAT = load("inat") if (DATA / "inat.json").exists() else None
ROADKILL = load("roadkill") if (DATA / "roadkill.json").exists() else None


def npubs(slug):
    """近五年論文總數"""
    return PUB_N[slug] if slug in PUB_N else len(PUBS.get(slug, []))


def is_recent(i, years=5):
    return int(i.get("year") or 0) >= date.today().year - years
COURSES = load("courses") if (DATA / "courses.json").exists() else None
ACAD = {x["id"]: x for x in load("academic_pages")["pages"]} if (DATA / "academic_pages.json").exists() else {}
SUB = {f'{x["parent"]}-{x["id"]}': x for x in load("subpages")["pages"]} if (DATA / "subpages.json").exists() else {}
PARENT_TITLE = {"about": "關於本系", "admissions": "招生資訊", "research": "研究成果", "careers": "實習與就業"}


def page_ref(pid):
    """把 academics-x、admissions-x、news-x、news#course 這類代號轉成 (標題, 說明, 連結)"""
    page, _, anc = pid.partition("#")
    if page.startswith("academics-") and page[10:] in ACAD:
        a = ACAD[page[10:]]
        return a["title"], a.get("lead", ""), href(page, anc)
    if page in SUB:
        return SUB[page]["title"], SUB[page].get("lead", ""), href(page, anc)
    if page.startswith("news-"):
        it = next((i for i in NEWS["items"] if i["id"] == page[5:]), None)
        if it:
            return it["title"], (it.get("body") or [""])[0][:60] + "…", href(page, anc)
    if page == "news" and anc in CATS:
        return CATS[anc]["name"], "最新" + CATS[anc]["name"] + "與報名資訊", href("news", anc)
    return pid, "", href(page, anc)


def child_ref(parent, c):
    """子頁代號：先找同一主頁下的子頁，找不到再找其他主頁（例如獎助學金子頁放在 admissions 底下）"""
    if c.split("-")[0] in PARENT_TITLE or c in SUB:
        return c
    if f"{parent}-{c}" in SUB:
        return f"{parent}-{c}"
    return next((k for k, v in SUB.items() if v["id"] == c), f"{parent}-{c}")


def page_cards(ids):
    lis = ""
    for pid in ids:
        t, lead, h = page_ref(pid)
        lis += f'<li><a href="{h}"><strong>{e(t)}</strong><span>{e(lead)}</span></a></li>'
    return f'<ul class="page-cards">{lis}</ul>' if lis else ""
GROUPS = {g["id"]: g for g in PEOPLE["groups"]}
CATS = {c["id"]: c for c in NEWS["categories"]}

e = lambda s: escape(str(s or ""), quote=True)
_SAFE_SCHEME = re.compile(r"^(https?|mailto|tel):", re.I)


def safe_url(u, fallback="#"):
    """只允許 https/http/mailto/tel、錨點或相對路徑，阻斷 javascript:/data: 等危險協定。"""
    s = str(u or "").strip()
    if not s:
        return fallback
    norm = re.sub(r"[\x00-\x20]+", "", s)
    if norm.startswith("//"):
        return fallback
    head_part = norm.split("/", 1)[0].split("?", 1)[0].split("#", 1)[0]
    if ":" in head_part:
        return s if _SAFE_SCHEME.match(norm) else fallback
    return s


# 論文標題裡的學名常帶 <i>…</i>（Crossref／OpenAlex 原樣提供）：先全部跳脫，再只放回幾個無屬性的排版標籤
_RICH_TAGS = re.compile(r"&lt;(/?)(i|em|sub|sup)&gt;", re.I)
# 學名斜體：data/scinames.json 列的學名與屬名在顯示時自動加 <i>，已在 <i>／<em> 裡的不重複處理
_SCI = load("scinames") if (DATA / "scinames.json").exists() else {"names": [], "genera": []}
_SCI_TERMS = sorted(set(_SCI.get("names", []) + _SCI.get("genera", [])), key=len, reverse=True)
_SCI_RE = (re.compile(r"(?<![A-Za-z0-9_.])(" + "|".join(re.escape(t).replace(r"\ ", r"\s+") for t in _SCI_TERMS) + r")(?![A-Za-z0-9_])")
           if _SCI_TERMS else None)
_SCI_SKIP = re.compile(r"(<(i|em)>.*?</\2>|<[^>]+>)", re.S)
_SCI_PLAIN = re.compile(r"^(var\.|subsp\.|ssp\.|f\.|cf\.|aff\.|sp\.|spp\.)$")


def _sci_wrap(m):
    """學名中的屬、種、種下名用斜體；var.、subsp. 等縮寫與括號不斜體"""
    out = re.sub(r"[^\s()]+", lambda w: w.group(0) if _SCI_PLAIN.match(w.group(0)) else f"<i>{w.group(0)}</i>", m.group(1))
    return re.sub(r"</i>(\s+)<i>", r"\1", out)


def sci(html):
    """對已跳脫的 HTML 加學名斜體，只處理標籤外、且不在 <i>／<em> 內的文字"""
    if not _SCI_RE:
        return html
    parts = _SCI_SKIP.split(html)
    out, i = [], 0
    while i < len(parts):
        out.append(_SCI_RE.sub(_sci_wrap, parts[i]))
        if i + 1 < len(parts):
            out.append(parts[i + 1])
        i += 3  # split 會多回傳內層 group
    return "".join(out)


rich = lambda s: sci(_RICH_TAGS.sub(lambda m: f"<{m.group(1)}{m.group(2).lower()}>", e(s)))

# ---------------------------------------------------------------- links
MODE = {"preview": False}


def href(page, anchor=""):
    """站內連結：正式版為 page.html#anchor，預覽版為 #/page/anchor"""
    if MODE["preview"]:
        return f"#/{page}" + (f"/{anchor}" if anchor else "")
    file = "index.html" if page == "index" else f"{page}.html"
    return file + (f"#{anchor}" if anchor else "")


def ext_link(url, label, cls=""):
    url = safe_url(url)
    is_ext = url.startswith(("http://", "https://"))
    if not is_ext and url.endswith(".html") or (".html#" in url and not is_ext):
        page, _, anc = url.partition("#")   # 站內頁面：預覽版也要能切換
        url = href(page[:-5], anc)
    attrs = ' target="_blank" rel="noopener noreferrer"' if is_ext else ""
    c = f' class="{cls}"' if cls else ""
    icon = '<span class="ext" aria-hidden="true">↗</span>' if is_ext else ""
    sr = '<span class="sr">（另開新視窗）</span>' if is_ext else ""
    return f'<a href="{e(url)}"{c}{attrs}>{rich(label)}{icon}{sr}</a>'


def item_link(item, inner=None):
    label = inner if inner is not None else rich(item["title"])
    if item.get("body"):
        return f'<a href="{href("news-" + item["id"])}">{label}</a>'
    return f'<a href="{e(safe_url(item.get("url", "#")))}" target="_blank" rel="noopener noreferrer">{label}</a>'


# ---------------------------------------------------------------- nav
NAV = [
    ("index", "首頁", []),
    ("about", "關於本系", [("chair", "系主任的話"), ("divisions", "兩組特色"), ("giving", "基金捐款")]),
    ("faculty", "師資陣容", [("biomed", "生物醫學組"), ("ecology", "生態暨生物多樣性組"), ("adjunct", "兼任教師"), ("honorary", "榮譽講座教授"), ("retired", "退休教師"), ("memorial", "懷念師長"), ("staff", "行政人員"), ("assistants", "教學助教")]),
    ("research", "研究成果", [("collab", "合作網絡"), ("highlights", "研究亮點"), ("by-faculty", "各實驗室論文"), ("outputs", "學術成果")]),
    ("news", "最新消息", [(c["id"], c["name"]) for c in NEWS["categories"]]),
    ("academics", "課程與修業", [(s["id"], s["title"]) for s in PAGES["academics"]["sections"]]),
    ("admissions", "招生資訊", [(s["id"], s["title"]) for s in PAGES["admissions"]["sections"]]),
    ("careers", "實習與就業", []),
    ("contact", "聯絡我們", []),
    ("admissions-prospective", "Prospective Students", []),
]

# 系徽：橘紅木棉花（外圈跟著季節主題色變化）
def _ver(name):
    """資源檔內容雜湊，改了樣式瀏覽器就會重新下載"""
    import hashlib
    return hashlib.md5((ROOT / "assets" / name).read_bytes()).hexdigest()[:8]


SEARCH_BTN = ('<a class="search-btn" href="search.html" aria-label="站內搜尋" title="站內搜尋">'
              '<svg viewBox="0 0 24 24" width="22" height="22" aria-hidden="true"><circle cx="10.5" cy="10.5" r="6.5" fill="none" stroke="currentColor" stroke-width="2.4"/>'
              '<path d="M15.5 15.5 21 21" stroke="currentColor" stroke-width="2.6" stroke-linecap="round"/></svg><span class="search-lbl">搜尋</span></a>')
LOGO = '<img class="logo" src="assets/logo.svg" alt="" width="54" height="54">'


def nav_html(current):
    lis = []
    for pid, label, subs in NAV:
        cur = ' aria-current="page"' if pid == current else ""
        sub = ""
        if subs:
            sub = '<ul class="sub">' + "".join(
                f'<li><a href="{href(pid, a)}">{e(l)}</a></li>' for a, l in subs) + "</ul>"
        cls = ' class="has-sub"' if subs else ""
        lis.append(f'<li{cls}><a href="{href(pid)}"{cur}>{e(label)}</a>{sub}</li>')
    return "".join(lis)


def header(current):
    social = "".join(ext_link(s["url"], s["label"]) for s in SITE["social"])
    return f"""
<a class="skip" href="#main">跳到主要內容</a>
<div class="utility"><div class="wrap">
  <span class="u-left">{e(SITE['name_en'])}</span>
  <span class="u-right">{social}</span>
</div></div>
<header class="site-header"><div class="wrap header-row">
  <a class="brand" href="{href('index')}">{LOGO}
    <span><strong>{e(SITE['name'])}</strong><small>{e(SITE['name_en'])}</small></span></a>
  <button class="menu-btn" aria-expanded="false" aria-controls="nav-{current}"><svg viewBox="0 0 24 24" width="22" height="22" aria-hidden="true"><path d="M4 6.5h16M4 12h16M4 17.5h16" stroke="currentColor" stroke-width="2.4" stroke-linecap="round"/></svg><span class="menu-lbl">選單</span></button>
  <nav id="nav-{current}" class="main-nav" aria-label="主選單"><ul>{nav_html(current)}</ul></nav>
  {"" if MODE["preview"] else SEARCH_BTN}
</div></header>"""


def footer():
    social = "".join(f"<li>{ext_link(s['url'], s['label'])}</li>" for s in SITE["social"])
    return f"""
<footer class="site-footer"><div class="wrap foot-grid">
  <div><p class="foot-name">{e(SITE['name'])}</p>
    <p>{e(SITE['address'])}</p>
    <p>電話 {e(SITE['phone'])}<br>傳真 {e(SITE['fax'])}<br>
    Email <a href="mailto:{e(SITE['email'])}">{e(SITE['email'])}</a></p></div>
  <div><p class="foot-h">社群</p><ul class="plain">{social}</ul></div>
  <div><p class="foot-h">快速連結</p><ul class="plain">
    <li><a href="{href('admissions')}">招生資訊</a></li>
    <li><a href="{href('academics')}">課程與修業</a></li>
    <li><a href="{href('about', 'giving')}">基金捐款</a></li>
    <li><a href="{href('contact')}">聯絡我們</a></li></ul></div>
</div><div class="wrap copyright">© {date.today().year} {e(SITE["name"])}<span class="theme-note"></span></div></footer>"""


def page_head(title, inner):
    return f"""<div class="page-head"><div class="wrap"><h1>{e(title)}</h1>{f'<p class="lead">{e(inner)}</p>' if inner else ''}</div></div>"""


# ---------------------------------------------------------------- pieces
def fmt_date(d):
    if not d:
        return ""
    y, m, dd = d.split("-")
    return f"{y}.{m}.{dd}"


def news_row(item, show_cat=False):
    meta = []
    if show_cat:
        meta.append(f'<span class="tag">{e(CATS[item["category"]]["name"])}</span>')
    if item.get("pinned") and not is_past(item):
        meta.append('<span class="tag tag-pin">置頂</span>')
    if item.get("event_date"):
        meta.append(f'<time class="when" datetime="{e(item["event_date"])}" data-event="{e(item["event_date"])}">{fmt_date(item["event_date"])}</time>')
    elif item.get("date"):
        meta.append(f'<time class="when" datetime="{e(item["date"])}">{fmt_date(item["date"])}</time>')
    if item.get("deadline"):
        meta.append(f'<span class="deadline" data-deadline="{e(item["deadline"])}">截止 {fmt_date(item["deadline"])}</span>')
    dl = (f' data-dl="{e(item.get("deadline", ""))}" data-date="{e(item.get("date", ""))}" data-cat="{e(CATS[item["category"]]["name"])}"'
          + (' data-pin="1"' if item.get("pinned") and not is_past(item) else ""))
    speaker = f'<span class="speaker">{e(item["speaker"])}</span>' if item.get("speaker") else ""
    src = img_src("news-" + item["id"], item.get("image_source"))
    if src:
        thumb = f'<img class="n-thumb" src="{e(src)}" alt="{e(item.get("image_alt", ""))}" loading="lazy" referrerpolicy="no-referrer" onerror="this.remove()">'
        return (f'<li class="news-row has-thumb"{dl}>{thumb}<div><div class="meta">{"".join(meta)}</div>'
                f'<div class="news-title">{speaker}{item_link(item)}</div></div></li>')
    return f'<li class="news-row"{dl}><div class="meta">{"".join(meta)}</div><div class="news-title">{speaker}{item_link(item)}</div></li>'


# 有截止日的消息過了截止日（台灣時間）就收進「過往消息」：建置時先分好，網頁再依瀏覽當天日期補做（見 site.js）
TODAY_TW = datetime.now(timezone(timedelta(hours=8))).date().isoformat()


def is_past(item):
    return bool(item.get("deadline")) and item["deadline"] < TODAY_TW


PAST_MONTHS = 2  # 過往消息只列截止後兩個月內的；更早的從列表拿掉，內容頁仍保留


def months_ago(iso, n):
    y, m, d = map(int, iso.split("-"))
    m -= n
    while m < 1:
        m += 12
        y -= 1
    return f"{y:04d}-{m:02d}-{min(d, calendar.monthrange(y, m)[1]):02d}"


def past_items():
    cut = months_ago(TODAY_TW, PAST_MONTHS)
    return sorted((i for i in NEWS["items"] if is_past(i) and i["deadline"] >= cut), key=lambda i: i["deadline"], reverse=True)


def items_of(cat):
    its = [i for i in NEWS["items"] if i["category"] == cat and not is_past(i)]
    if cat == "seminar":
        its.sort(key=lambda i: i.get("event_date", ""), reverse=True)
    if cat == "course":  # 課務／實習：尚未截止的依截止日由近到遠，其次無截止日（新的在前），已截止的放最後
        today = date.today().isoformat()
        def dl_key(i):
            d = i.get("deadline")
            if d and d >= today:
                return (0, d)
            if not d:
                return (1, "".join(chr(0x10FFFF - ord(c)) for c in i.get("date", "")))
            return (2, "".join(chr(0x10FFFF - ord(c)) for c in d))
        its.sort(key=dl_key)
    its.sort(key=lambda i: not i.get("pinned"))
    return its


def link_list(links):
    return '<ul class="link-list">' + "".join(f"<li>{ext_link(l['url'], l['label'])}</li>" for l in links) + "</ul>"


IMG_EXT = (".jpg", ".jpeg", ".png", ".webp", ".gif")


def img_src(key, source=""):
    """本機照片優先（assets/img/<key>.*），沒有就用原始網址"""
    for ext in IMG_EXT:
        if (ROOT / "assets/img" / (key + ext)).exists():
            return f"assets/img/{key}{ext}"
    return safe_url(source, fallback="")


def photo_url(p):
    return img_src(p.get("slug") or p["id"], p.get("photo") or p.get("photo_source"))


def gallery_files():
    d = ROOT / "assets/img/gallery"
    return sorted(x for x in d.iterdir() if x.suffix.lower() in IMG_EXT) if d.exists() else []


def gallery_caption(stem):
    """檔名格式：NN-說明｜攝影者；NN 只用來排序，不顯示"""
    t = re.sub(r"^\d+-", "", stem)
    cap, _, credit = t.partition("｜")
    return cap, credit


def avatar(p, cls=""):
    """照片載入失敗時自動退回姓氏圓章"""
    init = f'<span class="avatar-init avatar-{e(p.get("group", "other"))}" aria-hidden="true">{e(p["name"][:1])}</span>'
    url = photo_url(p)
    img = (f'<img src="{e(url)}" alt="{e(p["name"])}老師照片" loading="lazy" decoding="async" '
           f'referrerpolicy="no-referrer" onerror="this.remove()">' if url else "")
    return f'<div class="avatar {cls}">{init}{img}</div>'


def faculty_card(p):
    g = GROUPS[p["group"]]
    tags = "".join(f"<li>{rich(t)}</li>" for t in p.get("expertise", []))
    site = f'<p class="f-web">{ext_link(p["website"], "實驗室網站")}</p>' if p.get("website") else ""
    photo = avatar(p)
    return f"""<article class="f-card">
  {photo}
  <div class="f-body"><h3><a href="{href('faculty-' + p['slug'])}">{e(p['name'])}</a> <span class="f-en" lang="en">{e(p['name_en'])}</span></h3>
  <p class="f-title">{e(p['title'])}<span class="f-group">｜{e(g['name'])}</span></p>
  <ul class="tags">{tags}</ul>
  <p class="f-contact"><a href="mailto:{e(p['email'])}">{e(p['email'])}</a><br>分機 {e(p['ext'])}</p>{site}
  <p class="f-more"><a href="{href('faculty-' + p['slug'])}">研究與近期論文{f"（{npubs(p['slug'])} 篇）" if npubs(p['slug']) else ""}</a></p></div>
</article>"""


# ---------------------------------------------------------------- pages
def hero_slides():
    sl = [x for x in SITE.get("hero_slides", []) if img_src(x["id"], x.get("image_source"))]
    if not sl:
        return ""
    imgs = "".join(f'<img class="slide{" on" if i == 0 else ""}" src="{e(img_src(x["id"], x.get("image_source")))}" alt="{e(x["caption"])}"'
                   + (f' style="object-position:{e(x["position"])}"' if x.get("position") else "")  # 照片主體位置，避免被裁掉
                   + f' referrerpolicy="no-referrer" onerror="this.remove()">' for i, x in enumerate(sl))
    return f'<div class="hero-bg" aria-hidden="false">{imgs}</div>'


def gallery_html():
    files = gallery_files()
    if not files:
        return ""
    figs = ""
    for f in files[:12]:
        cap, credit = gallery_caption(f.stem)
        figs += (f'<figure><img src="assets/img/gallery/{e(f.name)}" alt="{e(cap)}" loading="lazy"><figcaption>{e(cap)}'
                 + (f'<span class="g-credit">{e(credit)}</span>' if credit else "") + "</figcaption></figure>")
    return f'<section class="wrap gallery-sec"><h2 class="section-title">系上風采</h2><div class="gallery">{figs}</div></section>'


def fig_path(it):
    return it.get("figure") or f"assets/figures/{it['id']}.svg"


def highlights_html(home=True):
    H = PAGES.get("highlights")
    if not H:
        return ""
    fac = {f["slug"]: f for f in PEOPLE["faculty"]}
    groups = ""
    show = H.get("show_per_group", 3)
    for g in PEOPLE["groups"]:
        cards = ""
        gi = [x for x in H["items"] if x["group"] == g["id"]]
        if not home:  # 研究成果頁：依師資順序列出全部
            order = [f["slug"] for f in PEOPLE["faculty"]]
            gi.sort(key=lambda x: order.index(x["teacher"]) if x["teacher"] in order else 99)
        for k, it in enumerate(gi):
            t = fac[it["teacher"]]
            hidden = " hl-off" if home and k >= show else ""
            paras = "".join(f"<p>{rich(p)}</p>" for p in it["summary"])
            skills = "".join(f"<li>{e(k)}</li>" for k in it["skills"])
            pp = it["paper"]
            if home:  # 首頁精簡卡：插圖、標題、一句話，點進研究成果頁看全文
                first = ""
                for sent in it["summary"][0].split("。"):  # 取開頭句子，至少約 40 字，讓一句話有內容
                    if sent:
                        first += sent + "。"
                    if len(first) >= 40:
                        break
                cards += f"""<article class="hl-card hl-mini hl-{e(g['id'])}{hidden}" data-lab="{e(it['teacher'])}">
<a class="hl-mini-link" href="{href('research', it['id'])}"><img src="{e(fig_path(it))}" alt="{e(it['alt'])}" loading="lazy" width="640" height="360">
<span class="hl-body"><span class="hl-tags"><span class="tag">{e(it['topic'])}</span></span>
<strong class="hl-mini-h">{rich(it['headline'])}</strong>
<span class="hl-who">{e(t['name'])}老師實驗室</span><span class="hl-mini-p">{rich(first)}</span><span class="hl-more">閱讀全文</span></span></a></article>"""
                continue
            cards += f"""<article class="hl-card hl-{e(g['id'])}{hidden}" id="{e(it['id'])}" data-lab="{e(it['teacher'])}">
<figure><a href="{e(fig_path(it))}" target="_blank" rel="noopener noreferrer" title="開新視窗放大圖片"><img src="{e(fig_path(it))}" alt="{e(it['alt'])}" loading="lazy" width="640" height="360"></a><figcaption>點圖可放大</figcaption></figure>
<div class="hl-body"><p class="hl-tags"><span class="tag">{e(it['topic'])}</span><span class="tag tag-role">{e(it['role'])}</span></p>
<h4>{rich(it['headline'])}</h4>
<p class="hl-who"><a href="{href('faculty-' + t['slug'])}">{e(t['name'])}老師實驗室</a></p>{paras}
<p class="hl-skill-h">在這個實驗室你會學到</p><ul class="tags">{skills}</ul>
<p class="hl-cite"><a href="https://doi.org/{e(pp['doi'])}" target="_blank" rel="noopener noreferrer">{rich(pp['title'])}</a>　<em>{e(pp['journal'])}</em> {e(pp['year'])}</p></div></article>"""
        groups += f'<div class="hl-group"><h3 class="hl-gh hl-gh-{e(g["id"])}">{e(g["name"])}</h3><div class="hl-grid">{cards}</div></div>'
    n_labs = len({x["teacher"] for x in H["items"]})
    ctrl = (f'<div class="pub-ctrl hl-ctrl"><button type="button" class="hl-next">換一批</button>'
            f'<button type="button" class="hl-pause" aria-pressed="false">暫停輪播</button>'
            f'<a class="more" href="{href("research", "highlights")}">看全部 {len(H["items"])} 篇</a></div>'
            f'<p class="pub-note">從 {len(H["items"])} 篇研究亮點中隨機挑選，每組 {show} 篇，每 15 秒自動更換。</p>') if home else ""
    lead = H["lead"] if home else "各實驗室近年的代表性研究，依師資順序排列。"
    rot = f' data-rotate="{show}"' if home else ""
    return f"""<section class="wrap highlights" id="highlights"{rot}><p class="eyebrow">Research Highlights</p><h2>{e(H['title'])}</h2>
<p class="lead-dark">{e(lead)}</p>{ctrl}{groups}</section>"""


def file_href(f):
    for ext in (f.get("ext", ""), ".pdf", ".doc", ".docx"):
        if ext and (ROOT / "assets/files" / (f["id"] + ext)).exists():
            return f"assets/files/{f['id']}{ext}"
    return safe_url(f.get("file_source", ""), fallback="")


def course_map_html():
    C = COURSES
    if not C:
        return ""
    cols = {c["id"]: c["name"] for c in C["columns"]}
    rows = "".join(f'<tr><th scope="row">{e(r["name"])}{f"<small>{e(r[chr(110)+chr(111)+chr(116)+chr(101)])}</small>" if r.get("note") else ""}</th>'
                   f'<td>{r["biomed"]}</td><td>{r["ecology"]}</td></tr>' for r in C["credits"]["rows"])
    tb = sum(r["biomed"] for r in C["credits"]["rows"]); te = sum(r["ecology"] for r in C["credits"]["rows"])
    table = f"""<div class="table-wrap"><table class="credit-table"><caption>各類必修與選修學分</caption>
<thead><tr><th scope="col">類別</th><th scope="col">生醫組</th><th scope="col">生態組</th></tr></thead><tbody>{rows}</tbody>
<tfoot><tr><th scope="row">合計</th><td>{tb}</td><td>{te}</td></tr></tfoot></table></div>"""

    def term_card(t):
        blocks = ""
        for cid in ("core", "basic", "biomed", "ecology", "general"):
            items = t.get(cid) or []
            if not items:
                continue
            chips = "".join(f"<li>{e(x)}</li>" for x in items)
            blocks += f'<div class="cm-block cm-{cid}" data-col="{cid}"><p class="cm-label"><span class="cm-mark" aria-hidden="true"></span>{e(cols[cid])}</p><ul class="cm-chips">{chips}</ul></div>'
        return f'<article class="cm-term"><h4>{e(t["term"])}</h4>{blocks}</article>'
    ug = "".join(term_card(t) for t in C["semesters"] if t.get("level") != "grad")
    gr = "".join(term_card(t) for t in C["semesters"] if t.get("level") == "grad")
    careers = "".join(f"<li>{e(x)}</li>" for x in C.get("careers", []))
    files = "".join(f'<li><a href="{e(file_href(f))}">{e(f["label"])}</a></li>' for f in C.get("files", []))
    return f"""<p>依學期列出兩組建議修習的課程。同一門課出現在不同學年，代表可依興趣與時程安排修習；實際開課以當學期課表為準。</p>
{table}
<div class="cm-filter filter" role="group" aria-label="依組別顯示"><button type="button" data-cm="all" aria-pressed="true">兩組都顯示</button><button type="button" data-cm="biomed" aria-pressed="false">只看生醫組</button><button type="button" data-cm="ecology" aria-pressed="false">只看生態組</button></div>
<h3>大學部</h3><div class="cm-grid">{ug}</div>
<h3>碩士班</h3><div class="cm-grid">{gr}</div>
<h3>畢業出路</h3><ul class="plain-list">{careers}</ul>
{f'<h3>相關辦法</h3><ul class="plain-list">{files}</ul>' if files else ''}
<p class="note">課程資料最後核對日期 {e(C.get('source_checked', ''))}。</p>"""


ACAD_SECTION = {"undergrad": "大學部", "master": "碩士班", "phd": "博士班", "programs": "學程", "resources": "網路資源"}


def page_academic(a):
    out = ""
    for b in a.get("blocks", []):
        h = f'<h2>{e(b["h"])}</h2>' if b.get("h") else ""
        paras = "".join(f"<p>{rich(x)}</p>" for x in b.get("paragraphs", []))
        lst = ('<ul class="rule-list">' + "".join(f"<li>{e(x)}</li>" for x in b["list"]) + "</ul>") if b.get("list") else ""
        tbl = ""
        if b.get("table"):
            t = b["table"]
            tbl = ('<div class="table-wrap"><table class="credit-table data-table"><thead><tr>' + "".join(f'<th scope="col">{e(c)}</th>' for c in t["head"])
                   + "</tr></thead><tbody>" + "".join("<tr>" + "".join(f"<td>{e(c)}</td>" for c in r) + "</tr>" for r in t["rows"]) + "</tbody></table></div>")
        out += f"<section>{h}{tbl}{paras}{lst}</section>"
    for g in a.get("groups", []):
        out += f'<section><h2>{e(g["h"])}</h2>' + link_list([{"label": n, "url": u} for n, u in g["items"]]) + "</section>"
    if a.get("images"):
        imgs = "".join(f'<figure class="doc-img"><a href="{e(img_src(i["id"], i.get("image_source")))}" target="_blank" rel="noopener noreferrer">'
                       f'<img src="{e(img_src(i["id"], i.get("image_source")))}" alt="{e(i.get("alt", ""))}" loading="lazy" referrerpolicy="no-referrer"></a>'
                       f'<figcaption>{e(i.get("alt", ""))}（點圖可放大）</figcaption></figure>' for i in a["images"])
        out += f'<section class="doc-imgs">{imgs}</section>'
    if a.get("files"):
        lis = "".join(f'<li><a href="{e(file_href(f))}" download><span class="f-ext">{e(f.get("ext", "").lstrip(".").upper())}</span>{e(f["label"])}</a></li>' for f in a["files"])
        out += f'<section><h2>表單與文件下載</h2><ul class="file-list">{lis}</ul></section>'
    if a.get("links"):
        out += f'<section><h2>相關系統與網站</h2>{link_list(a["links"])}</section>'
    sec = a.get("section", "")
    back = f'<p><a href="{href("academics", sec)}">← 回到課程與修業：{e(ACAD_SECTION.get(sec, ""))}</a></p>'
    return (f'<div class="page-head"><div class="wrap"><p class="crumb"><a href="{href("academics")}">課程與修業</a> ／ {e(ACAD_SECTION.get(sec, ""))}</p>'
            f'<h1>{e(a["title"])}</h1>{f"<p class=lead>{e(a[chr(108)+chr(101)+chr(97)+chr(100)])}</p>" if a.get("lead") else ""}</div></div>'
            f'<div class="wrap content narrow">{out}{back}</div>')


def all_pubs_html():
    rows = []
    for f in PEOPLE["faculty"]:
        for i in PUBS.get(f["slug"], [])[:10]:  # 研究成果頁維持每位老師最多 10 篇
            if not is_recent(i):
                continue
            rows.append((i.get("date") or str(i.get("year")), i, f))
    rows.sort(key=lambda x: x[0], reverse=True)
    out, year = "", None
    for _, i, f in rows:
        y = i.get("year")
        if y != year:
            out += ("</ul>" if year else "") + f'<h2>{e(y)}</h2><ul class="pub-list">'
            year = y
        out += pub_li(i, f'<a href="{href("faculty-" + f["slug"])}">{e(f["name"])}</a>')
    return out + ("</ul>" if year else "") + f'<p class="note">資料來源：各老師 ORCID／OpenAlex，每週自動更新（最近更新 {e(load("publications").get("updated", ""))}）。同一篇論文有多位本系作者時會重複列出。</p>'


def page_sub(pid, a):
    parent = a["parent"]
    body = ""
    if a.get("builtin") == "all-pubs":
        body += all_pubs_html()
    for b in a.get("blocks", []):
        h = f'<h2>{e(b["h"])}</h2>' if b.get("h") else ""
        paras = "".join(f"<p>{rich(x)}</p>" for x in b.get("paragraphs", []))
        lst = ('<ul class="rule-list">' + "".join(f"<li>{rich(x)}</li>" for x in b["list"]) + "</ul>") if b.get("list") else ""
        vids = ""
        if b.get("videos"):  # YouTube 影片：使用 youtube-nocookie，延遲載入
            vids = '<div class="video-grid">' + "".join(yt_fig(v) for v in b["videos"]) + "</div>"
        emb = ""
        if b.get("embed"):  # 站內互動頁（如招生短劇），用 iframe 嵌入並提供開新視窗連結
            m = b["embed"]
            msrc = safe_url(m["src"])
            emb = (f'<figure class="embed"><div class="embed-frame"><iframe src="{e(msrc)}" title="{e(m["title"])}" loading="lazy" allow="autoplay; fullscreen" allowfullscreen></iframe></div>'
                   f'<figcaption><a href="{e(msrc)}" target="_blank" rel="noopener noreferrer">開新視窗全螢幕觀看</a></figcaption></figure>')
        if b.get("image"):  # 區塊配圖：站內圖片加圖說
            im = b["image"]
            emb += f'<figure class="block-image"><img src="{e(safe_url(im["src"], ""))}" alt="{e(im["alt"])}" loading="lazy"><figcaption>{rich(im.get("caption", ""))}</figcaption></figure>'
        blinks = ('<ul class="block-links">' + "".join(f"<li>{ext_link(l['url'], l['label'])}</li>" for l in b["links"]) + "</ul>") if b.get("links") else ""
        bfiles = ""
        if b.get("files"):  # 區塊內附件：引用頁面 files 的 id，放在該區塊下載
            fmap = {f["id"]: f for f in a.get("files", [])}
            bfiles = doc_extras({"files": [fmap[i] for i in b["files"] if i in fmap]})
        note = f'<p class="block-note">{e(b["note"])}</p>' if b.get("note") else ""
        sid = f' id="{e(b["id"])}"' if b.get("id") else ""  # 區塊錨點，供其他頁直接連到此段
        if b.get("toc"):  # 本頁目錄：格狀連結到各區塊錨點（高中生專區 13 項對照圖資處記錄表）
            cells = "".join(f'<li><a href="#{e(x[1])}">{e(x[0])}</a></li>' for x in b["toc"])
            body += f'<nav class="toc-grid" aria-label="本頁目錄">{h}<ol>{cells}</ol></nav>'
            continue
        money = money_html() if b.get("builtin") == "money" else (outcomes_html() if b.get("builtin") == "outcomes" else "")
        body += f"<section{sid}>{h}{money}{doc_extras({'table': b['table']}) if b.get('table') else ''}{paras}{emb}{lst}{vids}{bfiles}{note}{blinks}</section>"
    for g in a.get("groups", []):
        body += f'<section><h2>{e(g["h"])}</h2>' + link_list([{"label": n, "url": u} for n, u in g["items"]]) + "</section>"
    if a.get("children"):
        body += '<section><h2>' + ("冠名獎助學金" if a["id"] in ("scholarships", "fund-regulations") else "相關頁面") + "</h2>" + page_cards(
            [child_ref(parent, c) for c in a["children"]]) + "</section>"
    used = {i for blk in a.get("blocks", []) for i in blk.get("files", [])}
    rest = dict((k, a[k]) for k in ("images", "files", "links") if k in a)
    if "files" in rest:
        rest["files"] = [f for f in rest["files"] if f["id"] not in used]
        if not rest["files"]:
            del rest["files"]
    body += doc_extras(rest)
    if a.get("group"):
        back_t, _, back_h = page_ref(f"{parent}-{a['group']}")
    else:
        back_t, back_h = PARENT_TITLE.get(parent, ""), href(parent)
    lang = ' lang="en"' if a.get("lang") == "en" else ""
    return (f'<div class="page-head"{lang}><div class="wrap"><p class="crumb"><a href="{href(parent)}">{e(PARENT_TITLE.get(parent, ""))}</a></p>'
            f'<h1>{e(a["title"])}</h1>{f"<p class=lead>{e(a[chr(108)+chr(101)+chr(97)+chr(100)])}</p>" if a.get("lead") else ""}</div></div>'
            f'<div class="wrap content narrow"{lang}>{body}<p><a href="{back_h}">← 回到{e(back_t)}</a></p></div>')


def page_index():
    ext_attrs = ' target="_blank" rel="noopener noreferrer"'
    quick = "".join(
        f'<li><a class="quick" href="{href(q["page"], q.get("anchor", "")) if q.get("page") else e(safe_url(q["url"]))}"'
        f'{"" if q.get("page") else ext_attrs}>'
        + (f'<img class="q-img" src="{e(img_src(q["id"], q.get("image_source")))}" alt="" loading="lazy" referrerpolicy="no-referrer" onerror="this.remove()">' if q.get("image_source") or img_src(q.get("id", "")) else "")
        + f'<strong>{e(q["label"])}</strong><span>{e(q["desc"])}</span></a></li>'
        for q in SITE["quick_links"])
    hl = "".join(
        f'<article class="hl"><h3>{ext_link(h["url"], h["title"])}</h3><p>{e(h["text"])}</p></article>'
        for h in SITE["highlights"])

    def news_card(cat, n=2):
        its = items_of(cat)[:n + 3]  # 多放 3 則備用：瀏覽當天有消息剛截止時，site.js 拿掉它並補上下一則
        if not its:
            return ""
        c = CATS[cat]["name"]
        src = img_src("news-" + its[0]["id"], its[0].get("image_source"))
        top = (f'<img class="nc-img" src="{e(src)}" alt="{e(its[0].get("image_alt", ""))}" loading="lazy" referrerpolicy="no-referrer" onerror="this.remove()">' if src and n == 1 else "")
        rows = ""
        for k, it in enumerate(its):
            when = it.get("event_date") or it.get("date")
            meta = (f'<time class="when" datetime="{e(when)}"{f" data-event={e(when)}" if it.get("event_date") else ""}>{fmt_date(when)}</time>' if when else "")
            if it.get("deadline"):
                meta += f'<span class="deadline" data-deadline="{e(it["deadline"])}">截止 {fmt_date(it["deadline"])}</span>'
            sp = f'<span class="speaker">{e(it["speaker"])}</span>' if it.get("speaker") else ""
            dl = f' data-dl="{e(it["deadline"])}"' if it.get("deadline") else ""
            rows += f'<li{dl}{" hidden" if k >= n else ""}><div class="meta">{meta}</div><h3 class="news-title">{sp}{item_link(it)}</h3></li>'
        return (f'<article class="news-card nc-{e(cat)}"><p class="nc-cat">{e(c)}</p>{top}<div class="nc-body"><ul class="nc-list" data-show="{n}">{rows}</ul>'
                f'<a class="more" href="{href("news", cat)}">更多{e(c)}</a></div></article>')

    def stat_band():
        st = SITE.get("home_stats")
        if not st:
            return ""
        cells = "".join(
            f'<div class="hs-item"><a href="{href(x["page"], x.get("anchor", ""))}"><strong>{e(x["value"].replace("{n_fac}", str(len(PEOPLE["faculty"]))))}</strong><span>{e(x["label"])}</span></a></div>'
            for x in st["items"])
        return (f'<section class="home-stats"><div class="wrap"><h2 class="section-title">{e(st["title"])}</h2>'
                f'<div class="hs-grid">{cells}</div><p class="hs-note">{e(st["note"])}</p></div></section>')

    chair = PAGES["about"]["chair"]
    _cs = img_src(chair["photo"]) if chair.get("photo") else ""
    chair_avatar = (f'<img class="chair-avatar" src="{e(_cs)}" alt="" width="64" height="64">' if _cs else "")
    divs = "".join(
        f'<article class="div-card div-{d["group"]}">'
        + (f'<img class="div-photo" src="{e(img_src("div-" + d["group"]))}" alt="{e(d.get("photo_alt", ""))}" loading="lazy">' if img_src("div-" + d["group"]) else "")
        + f'<p class="eyebrow">{e(GROUPS[d["group"]]["name_en"])}</p><h3>{e(d["name"])}</h3>'
        + (f'<p class="div-tagline">{e(d["tagline"])}</p>' if d.get("tagline") else "")
        + (f'<p class="div-slogan">{e(d["slogan"])}</p>' if d.get("slogan") else "")
        + (('<dl class="div-facts">' + "".join(f'<div><dt>{e(k)}</dt><dd>{e(d["facts"][k])}</dd></div>' for k in d["facts"]) + "</dl>")
           if d.get("facts") else f'<p>{e(d["text"])}</p>')
        + '<p class="div-links">'
        + (f'<a class="btn" href="{href(d["apply"]["page"], d["apply"].get("anchor", ""))}">{e(d["apply"]["label"])}</a>' if d.get("apply") else "")
        + f'<a href="{href("faculty", d["group"])}">認識{e(d["name"])}老師</a></p></article>'
        for d in PAGES["about"]["divisions"])
    n_fac = len(PEOPLE["faculty"])
    return f"""
<section class="hero">{hero_slides()}<div class="wrap hero-grid">
  <div><p class="eyebrow">Department of Life Science · Tunghai University</p>
  <h1>{e(SITE['hero_title'])}<span class="h1-sub">{e(SITE['tagline'])}</span></h1><p class="hero-text">{e(SITE['hero_intro'])}</p>
  <p class="hero-cta"><a class="btn" href="{href('admissions')}">招生資訊</a>
  <a class="btn btn-ghost" href="{href('admissions-highschool')}">高中生專區</a>
  <a class="btn btn-ghost" href="{href('admissions-prospective')}" lang="en">Prospective Students</a>
  <a class="btn btn-ghost" href="{e(safe_url(SITE['quick_links'][1]['url']))}" target="_blank" rel="noopener noreferrer">線上參觀系館</a></p></div>
</div></section>
<section class="wrap"><h2 class="sr">快速入口</h2><ul class="quick-grid">{quick}</ul></section>
{stat_band()}
<section class="band"><div class="wrap">
  <h2 class="section-title">兩組專業，一個生命科學</h2><div class="div-grid">{divs}</div>{('<p class="div-note">' + e(PAGES["about"]["divisions_note"]) + "</p>") if PAGES["about"].get("divisions_note") else ""}</div></section>
<section class="wrap money-home"><div class="box-head"><h2>{e(PAGES['admissions']['money']['title'])}</h2>
<a class="more" href="{href('admissions', 'scholarship')}">所有獎學金與資格</a></div>
<p class="money-lead">{e(PAGES['admissions']['money']['lead'])}{(' <strong>' + e(PAGES['admissions']['money']['proof']) + '</strong>') if PAGES['admissions']['money'].get('proof') else ''}</p>{money_html(compact=True)}</section>
{highlights_html()}
<section class="wrap news-home"><div class="box-head"><h2>最新消息</h2><a class="more" href="{href('news')}">全部消息</a></div>
<div class="news-cards">{news_card('announce')}{news_card('course')}{news_card('seminar')}{news_card('feature', 1)}</div></section>
{inat_home()}
{gallery_html()}
<section class="wrap chair-teaser">
  <div><p class="eyebrow">系主任的話</p><h2 class="chair-name">{chair_avatar}{e(chair['name'])} {e(chair['title'])}</h2>
  <p>{e(chair['paragraphs'][0])}</p><a href="{href('about', 'chair')}">閱讀全文</a></div>
  <div class="hl-grid">{hl}</div>
</section>"""


def page_about():
    a = PAGES["about"]
    c = a["chair"]
    paras = "".join(f"<p>{e(p)}</p>" for p in c["paragraphs"])
    src = img_src(c["photo"]) if c.get("photo") else ""
    chair_photo = (f'<img class="chair-photo" src="{e(src)}" alt="{e(c["name"])}主任" width="220" height="220">' if src else "")
    divs = "".join(
        f'<article class="div-card div-{d["group"]}"><h3>{e(d["name"])}</h3>'
        + (f'<p class="div-tagline">{e(d["tagline"])}</p>' if d.get("tagline") else "")
        + f'<p>{e(d["text"])}</p></article>'
        for d in a["divisions"])
    return page_head(a["title"], a["lead"]) + f"""
<div class="wrap content">
<section id="chair"><h2>系主任的話</h2>{chair_photo}<p class="byline">{e(c['name'])}｜{e(c['title'])}</p>{paras}</section>
<section id="divisions"><h2>兩組特色</h2><div class="div-grid">{divs}</div></section>
<section id="giving"><h2>基金捐款</h2><p>{e(a['giving']['text'])}</p>{page_cards(a['giving'].get('pages', []))}</section>
</div>"""


def page_faculty():
    secs = []
    for g in PEOPLE["groups"]:
        cards = "".join(faculty_card(p) for p in PEOPLE["faculty"] if p["group"] == g["id"])
        secs.append(f'<section id="{g["id"]}"><h2>{e(g["name"])} <small>{e(g["name_en"])}</small></h2><div class="f-grid">{cards}</div></section>')
    staff = "".join(
        f'<article class="staff staff-p">{avatar(s)}<div><h3>{e(s["name"])}</h3><p class="f-title">{e(s["title"])}</p><p>{e(s["duties"])}</p></div></article>'
        for s in PEOPLE["staff"])

    def mini(lst):
        return '<div class="m-grid">' + "".join(
            f'<article class="m-card">{avatar(x, "avatar-md")}<div><h3>{e(x["name"])}</h3>'
            f'<p class="f-title">{e("｜".join(v for v in [x.get("title"), x.get("affiliation")] if v))}</p>'
            f'<ul class="tags">{"".join(f"<li>{rich(t)}</li>" for t in x.get("expertise", []))}</ul></div></article>'
            for x in lst) + "</div>"
    extra_secs = (f'<section id="adjunct"><h2>兼任教師</h2>{mini(PEOPLE.get("adjunct", []))}</section>'
                  f'<section id="honorary"><h2>榮譽講座教授</h2>{mini(PEOPLE.get("honorary", []))}</section>'
                  f'<section id="retired"><h2>退休教師</h2>{mini(PEOPLE.get("retired", []))}</section>'
                  + (f'<section id="memorial" class="memorial"><h2>懷念師長</h2><p class="mem-intro">{e(PEOPLE.get("memorial_intro", ""))}</p>'
                     + '<div class="m-grid">' + "".join(
                         f'<article class="m-card mem-card">{avatar(x, "avatar-md")}<div><h3>{e(x["name"])}'
                         f'{f" <span class=mem-years>{e(x["years"])}</span>" if x.get("years") else ""}</h3>'
                         f'<p class="f-title">{e(x.get("title", ""))}</p>'
                         f'<ul class="tags">{"".join(f"<li>{rich(t)}</li>" for t in x.get("expertise", []))}</ul>'
                         f'{f"<p class=mem-tribute>{e(x["tribute"])}</p>" if x.get("tribute") else ""}</div></article>'
                         for x in PEOPLE["memorial"]) + "</div></section>" if PEOPLE.get("memorial") else ""))
    filt = "".join(f'<button type="button" data-filter="{g["id"]}">{e(g["name"])}</button>' for g in PEOPLE["groups"])
    return page_head("師資陣容", "依研究領域分為生物醫學組與生態暨生物多樣性組。") + f"""
<div class="wrap content">
<div class="filter" role="group" aria-label="依組別篩選"><button type="button" data-filter="all" aria-pressed="true">全部</button>{filt}</div>
{''.join(secs)}
<section id="staff"><h2>行政人員</h2><p>系辦電話 {e(SITE['phone'])}，Email <a href="mailto:{e(SITE['email'])}">{e(SITE['email'])}</a></p><div class="staff-grid">{staff}</div></section>
{extra_secs}
<section id="assistants"><h2>教學助教</h2><div class="staff-grid">{"".join(f'<article class="staff staff-p">{avatar(x)}<div><h3>{e(x["name"])}</h3><p class="f-title">{e(x["title"])}</p><p>{e(x["duties"])}</p></div></article>' for x in PEOPLE.get("assistants", []))}</div></section>
</div>"""


def page_news():
    empty = '<li class="news-empty">目前沒有進行中的消息，已截止的消息請見過往消息。</li>'
    secs = "".join(
        f'<section id="{c["id"]}"><h2>{e(c["name"])}</h2><ul class="news-list" data-current{' data-sort="deadline"' if c["id"] == "course" else ""}>'
        f'{"".join(news_row(i) for i in items_of(c["id"])) or empty}</ul></section>'
        for c in NEWS["categories"])
    past = past_items()
    secs += (f'<section id="past"{"" if past else " hidden"}><h2>過往消息</h2><p class="news-note">截止日已過的消息會移到這裡保留兩個月，之後從列表拿掉，內容頁面仍保留。</p>'
             f'<ul class="news-list past-list" data-keep="{PAST_MONTHS}">{"".join(news_row(i, show_cat=True) for i in past)}</ul></section>')
    toc = "".join(f'<li><a href="{href("news", c["id"])}">{e(c["name"])}</a></li>' for c in NEWS["categories"])
    toc += f'<li class="toc-past"{"" if past else " hidden"}><a href="{href("news", "past")}">過往消息</a></li>'
    return page_head("最新消息", "公告、課務實習、專題演講與專題報導。") + f"""
<div class="wrap content"><ul class="toc">{toc}</ul>{secs}
</div>"""


def money_html(compact=False):
    """招生用獎學金數字卡：大字金額＋文字條件（不只靠顏色）。compact=True 給首頁用，只放三張卡。"""
    m = PAGES["admissions"].get("money")
    if not m:
        return ""
    cards = "".join(
        f'<li class="money-card"><a href="{href(c["link"])}">'
        + (f'<span class="m-stage"><span class="m-step" aria-hidden="true">{i}</span>{e(c["stage"])}</span>' if c.get("stage") else "")
        + f'<span class="m-amt">{e(c["amount"])}</span>'
        f'<span class="m-label">{e(c["label"])}</span><span class="m-who">{e(c["who"])}</span></a></li>'
        for i, c in enumerate(m["cards"], 1))
    tag = "ol" if any(c.get("stage") for c in m["cards"]) else "ul"  # 有年級就是時間軸
    out = f'<{tag} class="money-grid{" money-steps" if tag == "ol" else ""}">{cards}</{tag}>'
    if m.get("steps_note"):  # 給不是前幾名的同學：成績進步也有獎學金
        out += f'<p class="m-steps-note"><a href="{href("admissions-scholarships")}">{e(m["steps_note"])}</a></p>'
    if compact:
        return out
    r = m.get("record")
    if r:  # 實際發放紀錄：比辦法更有說服力
        out += (f'<h3 class="money-sub">{e(r["title"])}</h3><ul class="money-record">'
                + "".join(f'<li><span class="m-amt">{e(f["value"])}</span><span class="m-label">{e(f["label"])}</span>'
                          f'<span class="m-who">{e(f["sub"])}</span></li>' for f in r["figures"])
                + f'</ul><p class="m-source">{e(r["source"])}</p>')
    if m.get("growth"):
        out += bar_chart(m["growth"])
    more = ""
    for key in ("after", "grad"):
        g = m.get(key)
        if g:
            more += (f'<h3 class="money-sub">{e(g["title"])}</h3><dl class="money-list">'
                     + "".join(f'<div><dt>{e(k)}</dt><dd>{e(v)}</dd></div>' for k, v in g["items"]) + "</dl>")
    if more:  # 次要資訊收進可展開區塊，避免頁面太長
        out += f'<details class="more-box"><summary>入學後與研究所的獎學金</summary>{more}</details>'
    if m.get("note"):
        out += f'<p class="block-note">{e(m["note"])}</p>'
    return out


def bar_chart(c):
    """長條圖（SVG）：大字、每根長條直接標數值，不靠顏色辨識；對老花與色盲友善"""
    bars = c["bars"]
    n = len(bars)
    W, H, top, bottom, left = 720, 330, 50, 64, 20
    bw = (W - left * 2) / n
    vmax = max(b[1] for b in bars) * 1.12
    g = ""
    for i, (lab, val, disp) in enumerate(bars):
        h = (H - top - bottom) * val / vmax
        x = left + i * bw + bw * 0.16
        w = bw * 0.68
        y = H - bottom - h
        g += (f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="4" class="bc-bar"/>'
              f'<text x="{x + w / 2:.1f}" y="{y - 10:.1f}" class="bc-val" text-anchor="middle">{e(disp)}</text>'
              f'<text x="{x + w / 2:.1f}" y="{H - bottom + 30:.1f}" class="bc-lab" text-anchor="middle">{e(lab)}</text>')
    axis = f'<line x1="{left}" y1="{H - bottom}" x2="{W - left}" y2="{H - bottom}" class="bc-axis"/>'
    xl = (f'<text x="{W / 2}" y="{H - 8}" class="bc-lab" text-anchor="middle">{e(c["xlabel"])}</text>' if c.get("xlabel") else "")
    desc = "、".join(f"{b[0]} {b[2]}{'' if b[2].endswith(c['unit']) else c['unit']}" for b in bars)
    # 手機版改成橫條圖，字才夠大
    rh, lw, mw = 46, 150, 420
    mh = rh * n + 10
    mg = ""
    for i, (lab, val, disp) in enumerate(bars):
        y = 6 + i * rh
        w = (mw - lw - 130) * val / vmax * 1.12
        lab2 = lab + (" " + c["xlabel"] if c.get("xlabel") else "")
        mg += (f'<text x="{lw - 10}" y="{y + 28}" class="bc-lab" text-anchor="end">{e(lab2)}</text>'
               f'<rect x="{lw}" y="{y + 6}" width="{w:.1f}" height="{rh - 14}" rx="4" class="bc-bar"/>'
               f'<text x="{lw + w + 8:.1f}" y="{y + 29}" class="bc-val">{e(disp)}</text>')
    return (f'<figure class="bar-chart"><figcaption class="bc-title">{e(c["title"])}</figcaption>'
            f'<svg class="bc-wide" viewBox="0 0 {W} {H}" role="img" aria-label="{e(c["title"] + "：" + desc)}">{axis}{g}{xl}</svg>'
            f'<svg class="bc-narrow" viewBox="0 0 {mw} {mh}" aria-hidden="true">{mg}</svg>'
            + (f'<p class="m-source">{e(c["note"])}</p>' if c.get("note") else "") + "</figure>")


def outcomes_html():
    """畢業生考取研究所人數（只放人數與學校，不放姓名）"""
    o = PAGES.get("outcomes")
    if not o:
        return ""
    figs = "".join(f'<li><span class="m-amt">{e(f["value"])}</span><span class="m-label">{e(f["label"])}</span></li>' for f in o["figures"])
    return (f'<p>{e(o["lead"])}</p><ul class="money-record outcome-record">{figs}</ul>'
            f'<p>{e(o["schools"])}</p><p class="m-source">{e(o["source"])}</p>'
            + (bar_chart(o["trend"]) if o.get("trend") else ""))


def collab_html(s):
    # 圖直接內嵌，中心圓與底色跟著四季／節慶配色（CSS 變數）變化；單獨開檔時用預設色
    svg = (ROOT / s["figure"]).read_text(encoding="utf-8")
    svg = svg.replace("<svg ", f'<svg role="img" aria-label="{e(s["alt"])}" ', 1)
    cases = "".join(
        f'<article class="collab-case hl-{e(c["group"])}"><h3>{e(c["title"])}</h3><p>{e(c["text"])}</p></article>'
        for c in s.get("cases", []))
    return f"""<section id="{s['id']}" class="collab"><h2>{e(s['title'])}</h2><p>{e(s['lead'])}</p>
<figure><a href="{e(s['figure'])}" target="_blank" rel="noopener noreferrer" title="開新視窗放大圖片">{svg}</a>
<figcaption>{e(s['caption'])}</figcaption></figure><div class="collab-cases">{cases}</div></section>"""


def page_sections(key):
    p = PAGES[key]
    toc = "".join(f'<li><a href="{href(key, s["id"])}">{e(s["title"])}</a></li>' for s in p["sections"]) if len(p["sections"]) > 1 else ""
    secs = ""
    for s in p["sections"]:
        if s.get("builtin") == "collab":
            secs += collab_html(s)
            continue
        if s.get("builtin") == "coursemap":
            secs += f'<section id="{s["id"]}"><h2>{e(s["title"])}</h2>{course_map_html()}</section>'
            continue
        paras = "".join(f"<p>{rich(x)}</p>" for x in s.get("paragraphs", []))
        if s.get("list"):
            paras += '<ul class="rule-list">' + "".join(f"<li>{e(x)}</li>" for x in s["list"]) + "</ul>"
        links = link_list(s["links"]) if s.get("links") else ""
        if s.get("pages"):
            links += page_cards(["academics-" + x if x.partition("#")[0] in ACAD else x for x in s["pages"]])
        money = money_html() if s.get("builtin") == "money" else (outcomes_html() if s.get("builtin") == "outcomes" else "")
        secs += f'<section id="{s["id"]}"><h2>{e(s["title"])}</h2>{paras}{money}{links}</section>'
    if p.get("faq"):
        qa = "".join(f'<details class="faq"><summary>{e(f["q"])}</summary><p>{e(f["a"])}</p></details>' for f in p["faq"])
        secs += f'<section id="faq"><h2>常見問題</h2>{qa}</section>'
    return page_head(p["title"], p["lead"]) + f'<div class="wrap content">{f"<ul class=toc>{toc}</ul>" if toc else ""}{secs}</div>'


def page_contact():
    return page_head("聯絡我們", "") + f"""
<div class="wrap content contact-grid">
<section><h2>系辦公室</h2><dl class="kv">
<dt>地址</dt><dd>{e(SITE['address'])}</dd>
<dt>電話</dt><dd>{e(SITE['phone'])}<br><small>{e(SITE['phone_intl'])}</small></dd>
<dt>傳真</dt><dd>{e(SITE['fax'])}</dd>
<dt>Email</dt><dd><a href="mailto:{e(SITE['email'])}">{e(SITE['email'])}</a></dd></dl>
<p>{ext_link(SITE['map_url'], '在 Google 地圖開啟', 'btn')}</p></section>
<section><h2>業務窗口</h2>{''.join(f'<article class="staff"><h3>{e(s["name"])}｜{e(s["title"])}</h3><p>{e(s["duties"])}</p></article>' for s in PEOPLE['staff'])}</section>
</div>"""


def doc_extras(a):
    """共用：表格、圖片、附件、外部系統連結"""
    out = ""
    if a.get("table"):
        t = a["table"]
        out += ('<div class="table-wrap"><table class="credit-table data-table"><thead><tr>' + "".join(f'<th scope="col">{e(c)}</th>' for c in t["head"])
                + "</tr></thead><tbody>" + "".join("<tr>" + "".join(f"<td>{e(c)}</td>" for c in r) + "</tr>" for r in t["rows"]) + "</tbody></table></div>")
    if a.get("images"):
        out += '<section class="doc-imgs">' + "".join(
            f'<figure class="doc-img"><a href="{e(img_src(i["id"], i.get("image_source")))}" target="_blank" rel="noopener noreferrer">'
            f'<img src="{e(img_src(i["id"], i.get("image_source")))}" alt="{e(i.get("alt", ""))}" loading="lazy" referrerpolicy="no-referrer" onerror="this.parentNode.parentNode.remove()"></a>'
            f'<figcaption>{e(i.get("alt", ""))}（點圖可放大）</figcaption></figure>' for i in a["images"]) + "</section>"
    previews = [f for f in a.get("files", []) if f.get("preview") and img_src(f["id"] + "-preview")]
    if previews:
        out += '<section class="doc-imgs">' + "".join(
            f'<figure class="doc-img"><a href="{e(file_href(f))}" target="_blank" rel="noopener noreferrer">'
            f'<img src="{e(img_src(f["id"] + "-preview"))}" alt="{e(f["label"])}" loading="lazy"></a>'
            f'<figcaption>{e(f["label"])}（點圖可開啟 PDF）</figcaption></figure>' for f in previews) + "</section>"
    if a.get("files"):
        out += '<section><h2>附件下載</h2><ul class="file-list">' + "".join(
            f'<li><a href="{e(file_href(f))}" download><span class="f-ext">{e(f.get("ext", "").lstrip(".").upper())}</span>{e(f["label"])}</a></li>'
            for f in a["files"]) + "</ul></section>"
    if a.get("links"):
        out += f'<section><h2>相關連結</h2>{link_list(a["links"])}</section>'
    return out


def yt_fig(v):
    """YouTube 影片：使用 youtube-nocookie，延遲載入，16:9 隨寬度縮放。"""
    return (f'<figure class="video"><div class="video-frame"><iframe src="https://www.youtube-nocookie.com/embed/{e(v["youtube"])}" title="{e(v["title"])}" loading="lazy" allow="encrypted-media; picture-in-picture" allowfullscreen></iframe></div>'
            f'<figcaption>{e(v["title"])}</figcaption></figure>')


def profile_hero(item):
    """人物特寫：專題開頭放老師照片、職稱與專長。"""
    pf = item.get("profile")
    if not pf:
        return ""
    tags = "".join(f"<li>{rich(t)}</li>" for t in pf.get("tags", []))
    lead = f'<p class="ph-lead">{rich(item["summary"])}</p>' if item.get("summary") else ""
    return (f'<div class="profile-hero"><img src="{e(pf["photo"])}" alt="{e(pf["name"])}老師" width="375" height="500">'
            f'<div><p class="ph-kicker">人物特寫</p><p class="ph-name">{e(pf["name"])}<span>{e(pf["role"])}</span></p>{lead}'
            + (f'<ul class="tags">{tags}</ul>' if tags else "") + "</div></div>")


def page_news_detail(item):
    paras = ""
    for x in item["body"]:  # 字串為段落；dict 為專題小節（h 標題、p 段落、figs 照片）或 YouTube 影片（youtube、title）
        if isinstance(x, str):
            paras += f"<p>{rich(x)}</p>"
            continue
        if x.get("youtube"):
            paras += f'<div class="story-video">{yt_fig(x)}</div>'
            continue
        if x.get("pull"):  # 人物特寫的重點句（不是引言，不標說話者）
            paras += f'<p class="story-pull">{rich(x["pull"])}</p>'
            continue
        figs = "".join(
            (f'<figure><video src="{e(f["video"])}" poster="{e(f["src"])}" controls muted playsinline preload="none" aria-label="{e(f["caption"])}"></video>'
             if f.get("video") else f'<figure><img src="{e(f["src"])}" alt="{e(f["caption"])}" loading="lazy">')
            + f'<figcaption>{rich(f["caption"])}'
            + (f'<span class="g-credit">{e(f["credit"])}</span>' if f.get("credit") else "") + "</figcaption></figure>"
            for f in x.get("figs", []))
        paras += (f'<section class="story-sec"><h2>{rich(x["h"])}</h2>' + "".join(f"<p>{rich(t)}</p>" for t in x.get("p", []))
                  + (f'<div class="lab-photos story-figs">{figs}</div>' if figs else "") + "</section>")
    return page_head(item["title"], CATS[item["category"]]["name"]) + f"""
<div class="wrap content narrow"><ul class="news-list">{news_row(item)}</ul>{profile_hero(item)}{paras}{doc_extras(item)}
<p><a href="{href('news', item['category'])}">← 回到{e(CATS[item['category']]['name'])}</a></p></div>"""


def pub_li(i, who=None):
    doi = i.get("doi")
    url = f"https://doi.org/{doi}" if doi else i.get("url")
    safe = safe_url(url, fallback="") if url else ""
    t = (f'<a href="{e(safe)}" target="_blank" rel="noopener noreferrer">{rich(i["title"])}</a>' if safe else rich(i["title"]))
    w = f'<span class="p-who">{who}</span>' if who else ""
    return f'<li class="pub">{w}<span class="p-title">{t}</span><span class="p-meta"><em>{e(i.get("journal", ""))}</em> {e(i.get("year", ""))}</span></li>'


def latest_pubs_html(n=6, recent_years=3):
    """各實驗室近 recent_years 年的論文組成候選池；頁面先放每個實驗室最新一篇（給搜尋引擎與不支援 JS 時），
    瀏覽器端再隨機混合、每次每個實驗室最多一篇，並自動輪換。"""
    cutoff = date.today().year - recent_years
    pool, first = [], []
    for f in PEOPLE["faculty"]:
        items = PUBS.get(f["slug"], [])
        recent = [i for i in items if (i.get("year") or 0) >= cutoff] or [i for i in items[:1] if is_recent(i)]
        for k, i in enumerate(recent[:5]):
            rec = {"t": i["title"], "j": i.get("journal", ""), "y": i.get("year", ""), "d": i.get("doi", ""),
                   "n": f["name"], "g": GROUPS[f["group"]]["name"], "u": href("faculty-" + f["slug"])}
            pool.append(rec)
            if k == 0:
                first.append((i.get("date") or str(i.get("year")), rec))
    if not pool:
        return ""
    first.sort(key=lambda x: x[0], reverse=True)

    def li(r):
        t = (f'<a href="https://doi.org/{e(r["d"])}" target="_blank" rel="noopener noreferrer">{rich(r["t"])}</a>' if r["d"] else rich(r["t"]))
        return (f'<li class="pub"><span class="p-who"><a href="{e(r["u"])}">{e(r["n"])}</a>'
                f'<span class="p-group">｜{e(r["g"])}</span></span><span class="p-title">{t}</span>'
                f'<span class="p-meta"><em>{e(r["j"])}</em> {e(r["y"])}</span></li>')
    lis = "".join(li(r) for _, r in first[:n])
    data = json.dumps(pool, ensure_ascii=False).replace("</", "<\\/")
    return f"""<section class="wrap latest-pubs" data-show="{n}"><div class="box-head"><h2>最新研究發表</h2>
<span class="pub-ctrl"><button type="button" class="pub-next">換一批</button><button type="button" class="pub-pause" aria-pressed="false">暫停輪播</button>
<a class="more" href="{href('research', 'by-faculty')}">各實驗室論文</a></span></div>
<p class="pub-note">從 {len({r["n"] for r in pool})} 個實驗室近 {recent_years} 年的論文中隨機挑選，每 12 秒自動更換。</p>
<ul class="pub-list">{lis}</ul><script type="application/json" class="pub-pool">{data}</script></section>"""


def page_faculty_detail(p):
    g = GROUPS[p["group"]]
    sch = p.get("scholar", {})
    pubs = PUBS.get(p["slug"], [])
    old_only = bool(pubs) and not any(is_recent(i) for i in pubs)  # 只有較早的手動補充論文
    src_note = ("資料來源：經 PubMed 核對整理。" if old_only
                else f"資料來源：ORCID／OpenAlex，每週自動更新（最近更新 {e(load('publications').get('updated', ''))}）。")
    plist = (f'<ul class="pub-list">{"".join(pub_li(i) for i in pubs)}</ul>' if pubs
             else '<p class="note">論文清單將於下次自動更新後顯示。</p>')
    links = []
    if p.get("website"):
        links.append({"label": "實驗室網站", "url": p["website"]})
    if sch.get("orcid"):
        links.append({"label": "ORCID", "url": f"https://orcid.org/{sch['orcid']}"})
    if sch.get("google_scholar"):
        links.append({"label": "Google Scholar", "url": sch["google_scholar"]})
    else:
        links.append({"label": "Google Scholar 搜尋", "url": "https://scholar.google.com/scholar?q=" + p["name_en"].replace(" ", "+") + "+Tunghai"})
    tags = "".join(f"<li>{rich(t)}</li>" for t in p.get("expertise", []))
    photo = avatar(p, "avatar-lg")
    lab = ""
    if p.get("lab_photos"):  # 照片取自系上各年度月曆
        figs = "".join(
            f'<figure><img src="assets/img/lab/{e(x["file"])}" alt="{e(x["caption"])}" loading="lazy">'
            f'<figcaption>{rich(x["caption"])}<span class="g-credit">{e(x["credit"])}{("｜" + e(x["year"]) + " 系曆") if x.get("year") else ""}</span></figcaption></figure>'
            for x in p["lab_photos"])
        lab = f'<section id="lab-photos"><h2>實驗室剪影</h2><div class="lab-photos">{figs}</div></section>'
    # 相關消息：消息的 links 指向這位老師個人頁者，自動列在這裡（由新到舊）
    rel = sorted((it for it in NEWS["items"] if it.get("body") and any(
        (l.get("url") if isinstance(l, dict) else "") == f"faculty-{p['slug']}.html" for l in it.get("links", []))),
        key=lambda it: it.get("date", ""), reverse=True)
    # 專題報導（feature）另成一區，並帶出專題內的 YouTube 影片；其餘列在相關消息
    feats = [it for it in rel if it["category"] == "feature"]
    others = [it for it in rel if it["category"] != "feature"]
    news_sec = ""
    if feats:
        news_sec += '<section id="features"><h2>專題報導</h2>' + "".join(
            f'<ul class="news-list">{news_row(it)}</ul>'
            + "".join(f'<div class="story-video">{yt_fig(x)}</div>' for x in it["body"] if isinstance(x, dict) and x.get("youtube"))
            for it in feats) + "</section>"
    if others:
        news_sec += f'<section id="news"><h2>相關消息</h2><ul class="news-list">{"".join(news_row(it, True) for it in others)}</ul></section>'
    # 研究計畫：只有老師在東海教師歷程系統公開的才顯示（update_projects.py 產生 data/projects.json）
    pj = PROJECTS.get("faculty", {}).get(p["slug"])
    proj_sec = ""
    if pj:
        blocks = ""
        for sec in pj["sections"]:
            li = [f'<li><strong>{rich(it["name"])}</strong>{("，" + rich(it["rest"])) if it["rest"] else ""}'
                  f'{("（" + e(it["who"]) + "）") if it["who"] and it["who"] != p["name"] else ""}</li>'
                  for it in sec["items"]]
            more = (f'<details class="proj-more"><summary>顯示其餘 {len(li) - 10} 筆</summary><ul class="proj-list">{"".join(li[10:])}</ul></details>'
                    if len(li) > 12 else "")
            shown = li if len(li) <= 12 else li[:10]
            blocks += f'<h3>{e(sec["title"])}（{len(li)} 筆）</h3><ul class="proj-list">{"".join(shown)}</ul>{more}'
        proj_sec = (f'<section id="projects"><h2>研究計畫</h2>{blocks}'
                    f'<p class="note">資料來源：<a href="{e(safe_url(pj["url"]))}" target="_blank" rel="noopener noreferrer">東海大學教師歷程系統</a>（最近更新 {e(PROJECTS.get("updated", ""))}）。</p></section>')
    # 代表著作：老師指定的 DOI（people.json scholar.selected），列在近期論文之前
    sel = [x for x in sch.get("selected", []) if x.get("title")]
    sel_sec = (f'<section id="selected-publications"><h2>代表著作</h2><ul class="pub-list">{"".join(pub_li(x) for x in sel)}</ul></section>'
               if sel else "")
    return f"""<div class="page-head"><div class="wrap"><p class="crumb"><a href="{href('faculty')}">師資陣容</a> ／ {e(g['name'])}</p>
<h1>{e(p['name'])} <span class="h1-en" lang="en">{e(p['name_en'])}</span></h1><p class="lead">{e(p['title'])}｜東海大學生命科學系 {e(g['name'])}</p></div></div>
<div class="wrap content narrow">
<section class="prof">{photo}<div><h2>研究專長</h2><ul class="tags">{tags}</ul>
<p>Email <a href="mailto:{e(p['email'])}">{e(p['email'])}</a>　分機 {e(p['ext'])}</p></div></section>
{lab}{news_sec}{sel_sec}<section id="publications"><h2>{"發表論文" if old_only else "近期論文"}</h2>{f'<p class="note">近五年共 {npubs(p["slug"])} 篇，以下列出最近 {len(PUBS.get(p["slug"], []))} 篇。</p>' if npubs(p["slug"]) > len(PUBS.get(p["slug"], [])) else ""}{plist}
<p class="note">{src_note}</p></section>
{proj_sec}<section><h2>相關連結</h2>{link_list(links)}</section>
<p><a href="{href('faculty', p['group'])}">← 回到{e(g['name'])}師資</a></p></div>"""


def page_search():
    return page_head("站內搜尋", "搜尋老師、消息、論文與各頁內容") + """<div class="wrap content narrow">
<form class="site-search" action="search.html" method="get" role="search">
<label class="sr" for="sq">搜尋關鍵字</label>
<input id="sq" name="q" type="search" placeholder="例如：寬尾鳳蝶、獎學金、劉少倫" autocomplete="off">
<button type="submit">搜尋</button></form>
<p class="note search-count" aria-live="polite"></p><ol class="search-results"></ol>
<noscript><p class="note">站內搜尋需要開啟 JavaScript。</p></noscript></div>"""


def search_index(pages):
    """站內搜尋索引：每頁的標題、類別與純文字（build 時產生，瀏覽器端比對）"""
    import html as _h
    out = []
    for pid, (title, body) in pages.items():
        if pid in ("index", "search"):
            continue
        txt = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", body, flags=re.S)
        txt = re.sub(r"<[^>]+>", " ", txt)
        txt = re.sub(r"\s+", " ", _h.unescape(txt)).strip()
        kind = ("師資" if pid.startswith("faculty-") else "消息" if pid.startswith("news-") else "頁面")
        if pid.startswith("news-"):
            it = next((x for x in NEWS["items"] if "news-" + x["id"] == pid), None)
            if it:
                kind = CATS[it["category"]]["name"]
        out.append({"t": title, "u": f"{pid}.html", "k": kind, "x": txt})
    return out


def research_by_faculty():
    rows = ""
    for g in PEOPLE["groups"]:
        lis = "".join(
            f'<li><a href="{href("faculty-" + f["slug"])}">{e(f["name"])}</a>：{e("、".join(f["expertise"][:3]))}'
            f'{f"（近五年論文 {npubs(f["slug"])} 篇）" if npubs(f["slug"]) else ""}</li>'
            for f in PEOPLE["faculty"] if f["group"] == g["id"])
        rows += f'<h3>{e(g["name"])}</h3><ul class="by-fac">{lis}</ul>'
    return f'<section id="by-faculty"><h2>各實驗室研究與論文</h2>{rows}</section>'


# ---------------------------------------------------------------- 東海校園生物觀察（iNaturalist）
INAT_ITALIC = {"genus", "subgenus", "section", "subsection", "complex", "species", "hybrid", "subspecies", "variety", "form"}
INAT_PLACE_URL = "https://www.inaturalist.org/observations?place_id=128110&subview=grid"


def inat_name(t):
    sci_name = f"<i>{e(t['name'])}</i>" if t.get("rank") in INAT_ITALIC else e(t["name"])
    return (f'<strong>{e(t["zh"])}</strong><span class="inat-sci">{sci_name}</span>' if t.get("zh")
            else f'<strong class="inat-sci-only">{sci_name}</strong>')


def inat_card(o):
    t = o["taxon"]
    return (f'<li class="inat-card"><a href="{e(safe_url(o["url"]))}" target="_blank" rel="noopener noreferrer">'
            f'<img src="{e(safe_url(o["photo"]["url"]))}" alt="{e(t.get("zh") or t["name"])}" loading="lazy" referrerpolicy="no-referrer">'
            f'<span class="inat-name">{inat_name(t)}</span>'
            f'<span class="inat-meta">{e(fmt_date(o["date"]))}｜{e(o["observer"])} 攝 · {e(o["photo"]["license"])}</span></a></li>')


def inat_pick(items, n, per_observer=2):
    """挑鑑定到屬以下、不同物種的紀錄，同一位拍攝者有上限，畫面比較多樣"""
    out, taxa, by = [], set(), {}
    for o in items:
        if (o["taxon"].get("rank") not in INAT_ITALIC or o["taxon"]["name"] in taxa
                or by.get(o["observer"], 0) >= per_observer):
            continue
        out.append(o)
        taxa.add(o["taxon"]["name"])
        by[o["observer"]] = by.get(o["observer"], 0) + 1
        if len(out) == n:
            break
    return out


def nature_tabs(active):
    tabs = [("week", "本週新紀錄", href("campus-nature", "week")), ("top", "物種排行", href("campus-nature", "top"))]
    if ROADKILL:
        tabs.append(("roadkill", "路殺觀察", href("roadkill")))
    items = "".join(f'<li><a href="{u}"{" aria-current=page" if k == active else ""}>{e(t)}</a></li>' for k, t, u in tabs)
    return f'<nav class="nature-tabs" aria-label="校園生物觀察"><ul>{items}</ul></nav>'


def rk_card():
    if not ROADKILL:
        return ""
    d = ROADKILL
    return (f'<aside class="rk-card"><div><h2>路殺觀察</h2><p>東海校園與周邊道路的野生動物路殺紀錄，'
            f'<strong>{d["total"]}</strong> 筆、<strong>{d["species"]}</strong> 類、<strong>{len(d["hotspots"])}</strong> 處熱點路段。</p></div>'
            f'<a class="btn" href="{href("roadkill")}">看路殺地圖</a></aside>')


def inat_home():
    if not INAT or not INAT.get("recent"):
        return ""
    cards = "".join(inat_card(o) for o in inat_pick(INAT["recent"], 6))
    return (f'<section class="wrap inat-home"><div class="box-head"><h2>東海校園生物觀察</h2>'
            f'</div>'
            f'<p class="inat-lead">師生在校園拍下的動植物，透過 iNaturalist 記錄，目前累積 {INAT["total"]:,} 筆、{INAT["species"]:,} 種。</p>'
            f'<p class="inat-cta"><a class="btn" href="{href("campus-nature")}">本週紀錄與物種排行</a>'
            + (f'<a class="btn btn-ghost" href="{href("roadkill")}">路殺觀察</a>' if ROADKILL else "") + '</p>'
            f'<ul class="inat-grid">{cards}</ul></section>')


def page_campus_nature():
    d = INAT
    stats = "".join(f'<li><strong>{v:,}</strong><span>{e(k)}</span></li>' for k, v in [
        ("筆校園紀錄", d["total"]), ("個物種", d["species"]), ("筆本週紀錄", d["week_total"]), ("個本週物種", d["week_species"])])
    week = inat_pick(d["week"], 12, 4) or inat_pick(d["recent"], 12, 4)
    rows = "".join(f'<tr><td>{i}</td><td><a href="{e(safe_url(x["url"]))}" target="_blank" rel="noopener noreferrer">{inat_name(x["taxon"])}</a></td>'
                   f'<td>{x["count"]:,}</td></tr>' for i, x in enumerate(d["top"], 1))
    return page_head("東海校園生物觀察", "師生在東海校園拍下的動植物紀錄，資料來自 iNaturalist，每天自動更新。") + f"""
<div class="wrap content">
{nature_tabs("")}
{rk_card()}
<ul class="inat-stats">{stats}</ul>
<section id="week"><h2>本週新紀錄</h2><p>{e(fmt_date(d["week_from"]))} 起拍到的紀錄，點照片可到 iNaturalist 看完整資料。</p><ul class="inat-grid">{''.join(inat_card(o) for o in week)}</ul></section>
<section id="top"><h2>物種排行</h2><p>校園裡被記錄最多次的 {len(d["top"])} 個物種。</p>
<div class="table-wrap"><table class="data-table inat-top"><thead><tr><th scope="col">名次</th><th scope="col">物種</th><th scope="col">紀錄數</th></tr></thead><tbody>{rows}</tbody></table></div></section>
<section id="join"><h2>一起記錄</h2><p>用 iNaturalist App 在東海校園拍照上傳，紀錄就會出現在這裡。照片版權屬拍攝者，依各圖標示的授權使用。</p>
<p>{ext_link(INAT_PLACE_URL, "在 iNaturalist 看全部校園紀錄", "btn")}</p></section>
<p class="note">資料更新：{e(fmt_date(d["updated"]))}。只收研究級與待鑑定紀錄，物種數以 iNaturalist 統計為準。</p>
</div>"""


# ---------------------------------------------------------------- 東海路殺觀察（台灣動物路死觀察網公開資料）
import math

RK_STYLE = {  # Okabe-Ito 色盲友善配色，另用形狀區分
    "鳥類": ("#0072B2", "circle"), "爬行類": ("#D55E00", "triangle"),
    "兩棲類": ("#009E73", "square"), "哺乳類": ("#CC79A7", "diamond"), "其他": ("#555555", "circle")}
RK_ZOOM = 15


def _merc(lat, lng, z=RK_ZOOM):
    n = 256 * 2 ** z
    x = (lng + 180) / 360 * n
    y = (1 - math.log(math.tan(math.radians(lat)) + 1 / math.cos(math.radians(lat))) / math.pi) / 2 * n
    return x, y


def _rk_shape(kind, x, y, s, color):
    st = f'fill="{color}" stroke="#fff" stroke-width="2.5"'
    if kind == "triangle":
        return f'<polygon points="{x:.1f},{y - s * 1.2:.1f} {x - s * 1.1:.1f},{y + s * .8:.1f} {x + s * 1.1:.1f},{y + s * .8:.1f}" {st}/>'
    if kind == "square":
        return f'<rect x="{x - s * .85:.1f}" y="{y - s * .85:.1f}" width="{s * 1.7:.1f}" height="{s * 1.7:.1f}" {st}/>'
    if kind == "diamond":
        return f'<polygon points="{x:.1f},{y - s * 1.2:.1f} {x + s * 1.2:.1f},{y:.1f} {x:.1f},{y + s * 1.2:.1f} {x - s * 1.2:.1f},{y:.1f}" {st}/>'
    return f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{s:.1f}" {st}/>'


def rk_map(d):
    pad = 0.002  # 邊緣留白，熱點圈與編號才不會被切掉
    s, w, n, east = d["area"][0] - pad, d["area"][1] - pad, d["area"][2] + pad, d["area"][3] + pad
    x0, y0 = _merc(n, w)
    x1, y1 = _merc(s, east)
    W, H = x1 - x0, y1 - y0
    tiles = ""
    for tx in range(int(x0 // 256), int(x1 // 256) + 1):
        for ty in range(int(y0 // 256), int(y1 // 256) + 1):
            tiles += (f'<img src="https://tile.openstreetmap.org/{RK_ZOOM}/{tx}/{ty}.png" alt="" loading="lazy" '
                      f'style="left:{(tx * 256 - x0) / W * 100:.3f}%;top:{(ty * 256 - y0) / H * 100:.3f}%;'
                      f'width:{256 / W * 100:.3f}%;height:{256 / H * 100:.3f}%">')
    P = lambda lat, lng: (lambda p: (p[0] - x0, p[1] - y0))(_merc(lat, lng))
    campus = ""
    for poly in d.get("campus_polygons", []):
        for ring in poly:
            pts = " ".join("%.1f,%.1f" % P(lat, lng) for lng, lat in ring)
            campus += f'<polygon points="{pts}" fill="rgba(255,255,255,.18)" stroke="#1d2320" stroke-width="3" stroke-dasharray="10 6"/>'
    hot = ""
    for i, h in enumerate(d["hotspots"], 1):
        x, y = P(h["lat"], h["lng"])
        hot += (f'<circle cx="{x:.1f}" cy="{y:.1f}" r="30" fill="none" stroke="#1d2320" stroke-width="3"/>'
                f'<circle cx="{x + 26:.1f}" cy="{y - 26:.1f}" r="13" fill="#1d2320"/>'
                f'<text x="{x + 26:.1f}" y="{y - 21:.1f}" text-anchor="middle" font-size="15" font-weight="700" fill="#fff">{i}</text>')
    pts = "".join(_rk_shape(RK_STYLE.get(r["group"], RK_STYLE["其他"])[1], *P(r["lat"], r["lng"]), 8,
                            RK_STYLE.get(r["group"], RK_STYLE["其他"])[0]) for r in d["records"])
    svg = (f'<svg viewBox="0 0 {W:.1f} {H:.1f}" role="img" aria-label="東海校園與周邊道路的路殺紀錄地圖">'
           f'{campus}{pts}{hot}</svg>')
    groups = [g for g in RK_STYLE if any(r["group"] == g for r in d["records"])]
    legend = "".join(f'<li><svg viewBox="0 0 24 24" aria-hidden="true">{_rk_shape(RK_STYLE[g][1], 12, 12, 7, RK_STYLE[g][0])}</svg>{e(g)}</li>' for g in groups)
    legend += '<li><svg viewBox="0 0 24 24" aria-hidden="true"><rect x="2" y="5" width="20" height="14" fill="none" stroke="#1d2320" stroke-width="2.5" stroke-dasharray="5 3"/></svg>東海校園</li>'
    legend += '<li><svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="9" fill="none" stroke="#1d2320" stroke-width="2.5"/></svg>熱點路段</li>'
    return (f'<figure class="rk-map"><div class="rk-canvas" style="aspect-ratio:{W:.0f}/{H:.0f}">{tiles}{svg}</div>'
            f'<figcaption><ul class="rk-legend">{legend}</ul><span class="rk-osm">底圖 © '
            f'{ext_link("https://www.openstreetmap.org/copyright", "OpenStreetMap")} 貢獻者</span></figcaption></figure>')


def rk_name(t):
    sci_name = f"<i>{e(t['name'])}</i>" if t.get("rank") in INAT_ITALIC else e(t["name"])
    return f'{e(t["zh"])} {sci_name}' if t.get("zh") else sci_name


def page_roadkill():
    d = ROADKILL
    y0, y1 = d["years"]
    stats = "".join(f'<li><strong>{v}</strong><span>{e(k)}</span></li>' for k, v in [
        ("筆路殺紀錄", d["total"]), ("筆在校園內", d["in_campus"]), ("類動物", d["species"]), ("資料年份", f"{y0}–{y1}")])
    top = [t for t in d["top"] if t["count"] >= 2]
    rest = len(d["top"]) - len(top)
    rows = "".join(f'<tr><td>{rk_name(t)}</td><td>{e(t["group"])}</td><td>{t["count"]}</td></tr>' for t in top)
    hot = "".join(f'<li><strong>{i}．{"校園內" if h["campus"] else "校園外"}</strong>，{h["count"]} 筆'
                  f'{("，靠近" + e(h["road"])) if h["road"] else ""}（{e("、".join(h["groups"]))}）</li>'
                  for i, h in enumerate(d["hotspots"], 1))
    recs = "".join(f'<tr><td>{e(fmt_date(r["date"]))}</td><td>{rk_name(r)}</td><td>{"校園內" if r["campus"] else "周邊"}</td>'
                   f'<td>{ext_link(r["url"], "iNaturalist") if r.get("url") else "路死觀察網"}</td></tr>'
                   for r in sorted(d["records"], key=lambda r: r["date"], reverse=True))
    return page_head("東海路殺觀察", f"東海校園與周邊道路的野生動物路殺紀錄，主要資料是台灣動物路死觀察網 {y0}–{y1} 年的公開資料。") + f"""
<div class="wrap content">
{nature_tabs("roadkill")}
<ul class="inat-stats">{stats}</ul>
<section id="map"><h2>路殺地圖</h2><p>每個符號是一筆紀錄，形狀和顏色代表動物類群；粗圈是紀錄比較集中的熱點路段。</p>{rk_map(d)}</section>
<section id="hotspots"><h2>熱點路段</h2><p>以約 150 公尺的格子統計，有 2 筆以上紀錄的地點。路名依 OpenStreetMap 查最近的道路。</p><ol class="rk-hot">{hot}</ol></section>
<section id="species"><h2>常見的受害物種</h2><p>記錄 2 次以上的物種，另有 {rest} 類各記錄 1 次。</p>
<div class="table-wrap"><table class="data-table"><thead><tr><th scope="col">物種</th><th scope="col">類群</th><th scope="col">紀錄數</th></tr></thead><tbody>{rows}</tbody></table></div></section>
<section id="records"><details><summary>全部 {d["total"]} 筆紀錄</summary>
<div class="table-wrap"><table class="data-table"><thead><tr><th scope="col">日期</th><th scope="col">物種</th><th scope="col">位置</th><th scope="col">來源</th></tr></thead><tbody>{recs}</tbody></table></div></details></section>
<section id="source"><h2>資料來源</h2>
<p>台灣動物路死觀察網公開資料集（Lin T, The Taiwan Roadkill Observation Network Data Set，CC BY 4.0），目前公開到 {y1} 年，{ext_link(d["dataset_doi"], "資料集頁面")}。另收 {d["inat"]} 筆 iNaturalist 上註明遭車輛撞擊的紀錄。校園範圍依 iNaturalist 的東海大學地點邊界。</p>
<p>開車、騎車經過校園道路時請放慢速度。看到路殺動物，可以拍照上傳到{ext_link("https://roadkill.tw/", "台灣動物路死觀察網")}。</p></section>
</div>"""


def page_research():
    base = page_sections("research")
    return base[:-6] + research_by_faculty() + "</div>" + highlights_html(False)


def all_pages():
    pages = {
        "index": ("首頁", page_index()),
        "about": ("關於本系", page_about()),
        "faculty": ("師資陣容", page_faculty()),
        "news": ("最新消息", page_news()),
        "academics": ("課程與修業", page_sections("academics")),
        "admissions": ("招生資訊", page_sections("admissions")),
        "research": ("研究成果", page_research()),
        "careers": ("實習與就業", page_sections("careers")),
        "contact": ("聯絡我們", page_contact()),
    }
    if INAT:
        pages["campus-nature"] = ("東海校園生物觀察", page_campus_nature())
    if ROADKILL:
        pages["roadkill"] = ("東海路殺觀察", page_roadkill())
    for aid, a in ACAD.items():
        pages["academics-" + aid] = (a["title"], page_academic(a))
    for sid, a in SUB.items():
        pages[sid] = (a["title"], page_sub(sid, a))
    for f in PEOPLE["faculty"]:
        pages["faculty-" + f["slug"]] = (f"{f['name']} {f['name_en']}｜{f['title']}", page_faculty_detail(f))
    for it in NEWS["items"]:
        if it.get("body"):
            pages["news-" + it["id"]] = (it["title"], page_news_detail(it))
    if not MODE["preview"]:
        pages["search"] = ("站內搜尋", page_search())
    return pages


# ---------------------------------------------------------------- output
# ---------------------------------------------------------------- SEO
def page_url(pid):
    return SITE["site_url"].rstrip("/") + "/" + ("" if pid == "index" else f"{pid}.html")


def ld(obj):
    return '<script type="application/ld+json">' + json.dumps(obj, ensure_ascii=False).replace("</", "<\\/") + "</script>"


ORG = {
    "@context": "https://schema.org", "@type": "CollegeOrUniversity", "@id": SITE["site_url"] + "#org",
    "name": SITE["name"], "alternateName": [SITE["name_en"], "東海生科", "東海大學生科系", "Tunghai University Department of Life Science"],
    "url": SITE["site_url"], "logo": SITE["site_url"] + "assets/logo-512.png", "email": SITE["email"],
    "telephone": "+886-4-23590121", "faxNumber": SITE["fax"],
    "address": {"@type": "PostalAddress", "streetAddress": "臺灣大道四段 1727 號", "addressLocality": "西屯區",
                "addressRegion": "台中市", "postalCode": "407224", "addressCountry": "TW"},
    "parentOrganization": {"@type": "CollegeOrUniversity", "name": "東海大學 Tunghai University", "url": "https://www.thu.edu.tw/"},
    "sameAs": [s["url"] for s in SITE["social"]],
}


def jsonld_for(pid, title):
    out = []
    if pid == "index":
        out.append(ORG)
        out.append({"@context": "https://schema.org", "@type": "WebSite", "name": SITE["name"], "url": SITE["site_url"], "inLanguage": "zh-Hant-TW"})
    crumbs = [{"@type": "ListItem", "position": 1, "name": "首頁", "item": page_url("index")}]
    if pid != "index":
        if pid.startswith("faculty-"):
            crumbs.append({"@type": "ListItem", "position": 2, "name": "師資陣容", "item": page_url("faculty")})
        if pid.startswith("academics-"):
            crumbs.append({"@type": "ListItem", "position": 2, "name": "課程與修業", "item": page_url("academics")})
        crumbs.append({"@type": "ListItem", "position": len(crumbs) + 1, "name": title, "item": page_url(pid)})
        out.append({"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": crumbs})
    if pid.startswith("faculty-"):
        f = next(x for x in PEOPLE["faculty"] if "faculty-" + x["slug"] == pid)
        same = [u for u in [f.get("website"), ("https://orcid.org/" + f["scholar"]["orcid"]) if f.get("scholar", {}).get("orcid") else ""] if u]
        out.append({"@context": "https://schema.org", "@type": "Person", "name": f["name"], "alternateName": f["name_en"],
                    "jobTitle": f["title"], "email": f["email"],
                    **({"image": (photo_url(f) if photo_url(f).startswith("http") else SITE["site_url"] + photo_url(f))} if photo_url(f) else {}), "url": page_url(pid), "knowsAbout": f["expertise"],
                    "worksFor": {"@id": SITE["site_url"] + "#org"}, "sameAs": same,
                    "subjectOf": [{"@type": "ScholarlyArticle", "headline": re.sub(r"</?(i|em|sub|sup)>", "", i["title"], flags=re.I), "datePublished": i.get("date") or str(i.get("year")),
                                   **({"sameAs": "https://doi.org/" + i["doi"]} if i.get("doi") else {})} for i in PUBS.get(f["slug"], [])]})
    if pid == "news":
        for i in NEWS["items"]:
            if i["category"] == "seminar" and i.get("event_date"):
                out.append({"@context": "https://schema.org", "@type": "Event", "name": f'{i["speaker"]}：{i["title"]}',
                            "startDate": i["event_date"], "eventAttendanceMode": "https://schema.org/OfflineEventAttendanceMode",
                            "location": {"@type": "Place", "name": "東海大學生命科學系", "address": SITE["address"]},
                            "organizer": {"@id": SITE["site_url"] + "#org"}, "url": i.get("url", page_url("news"))})
    if pid == "admissions" and PAGES["admissions"].get("faq"):
        out.append({"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [
            {"@type": "Question", "name": q["q"], "acceptedAnswer": {"@type": "Answer", "text": q["a"]}} for q in PAGES["admissions"]["faq"]]})
    return "".join(ld(o) for o in out)


def description_for(pid):
    d = SITE["seo"]["descriptions"]
    if pid in d:
        return d[pid]
    if pid in SUB:
        a = SUB[pid]
        return f"東海大學生命科學系{a['title']}。{a.get('lead', '')}"
    if pid.startswith("academics-") and pid[10:] in ACAD:
        a = ACAD[pid[10:]]
        return f"東海大學生命科學系{a['title']}。{a.get('lead', '')}"
    if pid.startswith("faculty-"):
        f = next(x for x in PEOPLE["faculty"] if "faculty-" + x["slug"] == pid)
        return (f"{f['name']}（{f['name_en']}），東海大學生命科學系{f['title']}，研究專長："
                f"{'、'.join(f['expertise'])}。實驗室介紹、聯絡方式與近期發表論文。")
    return SITE["seo"]["descriptions"]["index"]


def theme_script():
    T = SITE.get("themes")
    if not T:
        return ""
    data = json.dumps({k: v for k, v in T.items() if not k.startswith("_")}, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    js = (ROOT / "assets/theme.js").read_text(encoding="utf-8")
    return f"<script>window.SITE_THEMES={data};{js}</script>"


def analytics_script(preview=False):
    """Google Analytics 4：site.json 的 analytics.ga4_id 有填才載入；測試站與單檔預覽不載入。"""
    gid = (SITE.get("analytics") or {}).get("ga4_id", "").strip()
    if preview or STAGING or not re.fullmatch(r"G-[A-Z0-9]+", gid):
        return ""
    return (f'<script async src="https://www.googletagmanager.com/gtag/js?id={gid}"></script>'
            "<script>window.dataLayer=window.dataLayer||[];function gtag(){dataLayer.push(arguments);}"
            f"gtag('js',new Date());gtag('config','{gid}');</script>")


# 內容安全政策：只允許本站、Google 字型、YouTube 影片與 Google Analytics。
# GitHub Pages 不能設 HTTP 標頭，所以用 meta；網頁仍有內嵌程式，script 需保留 'unsafe-inline'。
CSP = "; ".join([
    "default-src 'self'",
    "script-src 'self' 'unsafe-inline' https://www.googletagmanager.com",
    "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com",
    "font-src 'self' https://fonts.gstatic.com",
    "img-src 'self' data: https:",
    "media-src 'self'",
    "frame-src 'self' https://www.youtube-nocookie.com https://www.youtube.com",
    "connect-src 'self' https://*.google-analytics.com https://*.analytics.google.com https://www.googletagmanager.com",
    "object-src 'none'",
    "base-uri 'self'",
    "form-action 'self'",
    "upgrade-insecure-requests",
])


def head(title, css, pid="index", preview=False):
    # 消息可用 seo_title 另訂較短的搜尋標題（頁面內文標題不變）
    seo_t = next((i.get("seo_title") for i in NEWS["items"] if pid == f"news-{i['id']}"), None)
    t = SITE["seo"]["home_title"] if pid == "index" else (seo_t or f"{title}｜{SITE['name']}")
    desc = description_for(pid)
    seo = "" if preview else f"""
<link rel="canonical" href="{e(page_url(pid))}">
<meta property="og:type" content="website"><meta property="og:site_name" content="{e(SITE['name'])}">
<meta property="og:title" content="{e(t)}"><meta property="og:description" content="{e(desc)}">
<meta property="og:url" content="{e(page_url(pid))}"><meta property="og:image" content="{e(SITE['site_url'])}assets/og.png">
<meta property="og:locale" content="zh_TW"><meta name="twitter:card" content="summary_large_image">
<link rel="icon" href="assets/favicon.svg" type="image/svg+xml"><link rel="apple-touch-icon" href="assets/apple-touch-icon.png">
{jsonld_for(pid, title)}"""
    return f"""<!DOCTYPE html>
<html lang="zh-Hant-TW"><head><meta charset="utf-8">
{'' if preview else f'<meta http-equiv="Content-Security-Policy" content="{CSP}">'}
<meta name="referrer" content="strict-origin-when-cross-origin">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(t)}</title>
<meta name="description" content="{e(desc)}">{'<meta name="robots" content="noindex, nofollow">' if STAGING else ''}{seo}
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Noto+Sans+TC:wght@400;500;700&family=Noto+Serif+TC:wght@600;700&display=swap" rel="stylesheet">
{css}{theme_script()}{analytics_script(preview)}</head>"""


# 舊站網址 → 新頁面（給 404.html 與 .htaccess 用）
OLD_MAP = [
    ("scholarship2", "about-giving-methods.html"), ("deve1", "about-giving-methods.html"), ("Regulation", "about-fund-regulations.html"),
    ("About3", "about-annual-reports.html"), ("scholarship5", "admissions-sch-dev-fund.html"), ("scholarship6", "admissions-sch-chen.html"),
    ("scholarship7", "admissions-sch-yu.html"), ("scholarship8", "admissions-sch-paul.html"), ("scholarship9", "admissions-sch-innovation.html"),
    ("scholarship10", "admissions-sch-newstudent.html"), ("scholarship12", "admissions-sch-sun.html"), ("shaolunliu", "admissions-sch-kengmei.html"),
    ("scholarship01", "admissions-sch-ma.html"), ("54734434", "admissions-sch-jinshan.html"), ("3645352254657", "admissions-sch-jen.html"),
    ("36547532", "admissions-sch-boyuan.html"), ("scholarship", "admissions-scholarships.html"), ("11", "admissions-sch-liu-chia.html"),
    ("highschool", "admissions-highschool.html"), ("student", "admissions-student-association.html"), ("34656757", "admissions-prospective.html"),
    ("enrollnews", "news.html#announce"), ("writingjournal", "research-publications.html"), ("Seminarpaper", "research-presentations.html"),
    ("Selectedbook", "research-books.html"), ("Patent", "research-patents.html"), ("Honor", "research-honors.html"), ("others", "news-60th.html"),
    ("practical", "careers-internship-rules.html"), ("intern-company", "careers-internship-sites.html"), ("Internship3", "careers-internship-sites.html"),
    ("THU-resource", "careers-career-resources.html"), ("Internship1", "careers.html"),
    ("Course16", "academics-handbook.html"), ("Course11", "academics-required-biomed.html"), ("Course12", "academics-required-ecology.html"),
    ("Course13", "academics-minor.html"), ("Course14", "academics-double-major.html"), ("Course15", "academics-master-prereq.html"),
    ("Course17", "academics-course-list.html"), ("dualdegree", "academics-dual-degree.html"),
    ("course21", "academics-master-required.html"), ("course22", "academics-master-notes.html"), ("course23", "academics-master-graduation.html"),
    ("course24", "academics-master-other.html"), ("course25", "academics-master-prereq.html"),
    ("course31", "academics-phd-required.html"), ("course32", "academics-phd-regulations.html"), ("course33", "academics-phd-notes.html"),
    ("course34", "academics-phd-graduation.html"), ("course41", "academics-eco-industry.html"), ("course42", "academics-education-program.html"),
    ("course51", "academics-campus-resources.html"), ("course52", "academics-external-resources.html"),
    ("999", "about.html#chair"), ("deve", "about.html#giving"), ("Regulation", "about.html#giving"), ("About3", "about.html#giving"),
    ("news1", "news.html#announce"), ("news3", "news.html#feature"), ("news4", "news.html#seminar"), ("news5", "news.html#course"),
    ("enrollnews", "admissions.html#undergrad"), ("Admission", "admissions.html"), ("page", "admissions.html#international"),
    ("highschool", "admissions.html#highschool"), ("scholarship", "admissions.html#scholarship"), ("student", "admissions.html"),
    ("course1", "academics.html#undergrad"), ("Course1", "academics.html#undergrad"), ("dualdegree", "academics.html#undergrad"),
    ("course2", "academics.html#master"), ("course3", "academics.html#phd"), ("course4", "academics.html#programs"),
    ("course5", "academics.html#resources"), ("practical", "careers.html"), ("Internship", "careers.html"),
    ("intern-company", "careers.html"), ("Methods", "careers.html"), ("THU-resource", "careers.html"),
    ("per", "research.html"), ("writingjournal", "research.html"), ("Seminarpaper", "research.html"), ("Selectedbook", "research.html"),
    ("Patent", "research.html"), ("Honor", "research.html"), ("others", "research.html"), ("contact", "contact.html"),
]


def write_seo_files(page_ids):
    base = SITE["site_url"].rstrip("/")
    today = date.today().isoformat()
    urls = "".join(f"<url><loc>{e(page_url(p))}</loc><lastmod>{today}</lastmod>"
                   f"<priority>{'1.0' if p == 'index' else '0.8' if not p.startswith(('faculty-', 'news-')) else '0.6'}</priority></url>"
                   for p in page_ids)
    (DIST / "sitemap.xml").write_text('<?xml version="1.0" encoding="UTF-8"?>\n'
                                      f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{urls}</urlset>\n', encoding="utf-8")
    robots = ("User-agent: *\nDisallow: /\n" if STAGING
              else f"User-agent: *\nAllow: /\nDisallow: /preview.html\nSitemap: {base}/sitemap.xml\n")
    (DIST / "robots.txt").write_text(robots, encoding="utf-8")
    # 404.html：靜態主機（GitHub Pages）以 JS 轉址舊網址
    js_map = json.dumps(OLD_MAP, ensure_ascii=False)
    (DIST / "404.html").write_text(f"""<!DOCTYPE html><html lang="zh-Hant-TW"><head><meta charset="utf-8"><title>頁面已搬移｜{e(SITE['name'])}</title>
<meta name="referrer" content="strict-origin-when-cross-origin"><meta name="robots" content="noindex"><meta name="viewport" content="width=device-width, initial-scale=1"><link rel="stylesheet" href="{BASE_PATH}assets/style.css"></head>
<body><main class="wrap content"><h1>頁面已搬移</h1><p>系網已改版，正在帶您前往新頁面……</p><p><a href="{BASE_PATH}">回到首頁</a></p></main>
<script>(function(){{var m={js_map};var q=new URLSearchParams(location.search),id=q.get("ID")||"",p=location.pathname,t="";
if(/member/i.test(p))t="faculty.html";else if(/coursemap/i.test(p))t="academics.html#map";else if(/contact/i.test(p))t="contact.html";
else if(id){{for(var i=0;i<m.length;i++){{if(id===m[i][0]||id.indexOf(m[i][0])===0){{t=m[i][1];break;}}}}}}
var sn=q.get("Sn");var known={json.dumps([i["id"] for i in NEWS["items"]])};var alias={{"1309":"60th","1726":"field-course","1303":"coral-workshop"}};
var snpage={{"1595":"research.html#hl-tsai-3"}};
if(sn){{if(snpage[sn])t=snpage[sn];else if(alias[sn])t="news-"+alias[sn]+".html";else if(known.indexOf(sn)>=0)t="news-"+sn+".html";}}
if(!t&&/member5/i.test(p))t="faculty.html#assistants";
if(t)location.replace("{BASE_PATH}"+t);}})();</script></body></html>""", encoding="utf-8")
    # .htaccess：若放在學校 Apache 主機，提供 301 轉址與基礎 HTTP 安全標頭
    sec_headers = (
        "<IfModule mod_headers.c>\n"
        'Header always set X-Content-Type-Options "nosniff"\n'
        'Header always set X-Frame-Options "SAMEORIGIN"\n'
        'Header always set Referrer-Policy "strict-origin-when-cross-origin"\n'
        'Header always set Permissions-Policy "camera=(), microphone=(), geolocation=()"\n'
        "</IfModule>\n\n"
    )
    rules = "".join(f"RewriteCond %{{QUERY_STRING}} (^|&)ID={k}[^&]*(&|$) [NC]\nRewriteRule ^redirect\\.php$ /{v.split('#')[0]}? [R=301,L]\n"
                    for k, v in OLD_MAP)
    (DIST / ".htaccess").write_text(sec_headers
                                    + "RewriteEngine On\n" + rules
                                    + "RewriteRule ^(en/)?front/member/ /faculty.html? [R=301,L,NC]\n"
                                    + "RewriteRule ^(en/)?front/test/coursemap /academics.html? [R=301,L,NC]\n"
                                    + "ErrorDocument 404 /404.html\n", encoding="utf-8")


def build():
    css = (ROOT / "assets/style.css").read_text(encoding="utf-8")
    js = (ROOT / "assets/site.js").read_text(encoding="utf-8")
    # 研究亮點示意圖：依 figure_spec 產生 SVG
    for it in PAGES.get("highlights", {}).get("items", []):
        if it.get("figure_spec") and not it.get("figure"):
            (ROOT / "assets/figures" / f"{it['id']}.svg").write_text(figgen.svg(it["figure_spec"], it["group"]), encoding="utf-8")
    if DIST.exists():
        shutil.rmtree(DIST)
    DIST.mkdir()
    shutil.copytree(ROOT / "assets", DIST / "assets")

    def cur_of(pid):
        if pid in SUB:
            return SUB[pid]["parent"]
        return ("news" if pid.startswith("news-") else "faculty" if pid.startswith("faculty-")
                else "academics" if pid.startswith("academics-") else pid)

    # 正式版：多頁
    MODE["preview"] = False
    pages = all_pages()
    for pid, (title, body) in pages.items():
        html = (head(title, f'<link rel="stylesheet" href="assets/style.css?v={_ver("style.css")}">', pid)
                + f"<body data-page=\"{pid}\">{header(cur_of(pid))}<main id=\"main\">{body}</main>{footer()}"
                + f'<script src="assets/site.js?v={_ver("site.js")}"></script></body></html>')
        (DIST / ("index.html" if pid == "index" else f"{pid}.html")).write_text(html, encoding="utf-8")
    (DIST / "search-index.json").write_text(json.dumps(search_index(pages), ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    write_seo_files([p for p in pages.keys() if p != "search"])

    # 預覽版：單一檔案
    MODE["preview"] = True
    pages = all_pages()
    secs = "".join(
        f'<div class="pv-page" data-page="{pid}"{" hidden" if pid != "index" else ""}>'
        f'{header(cur_of(pid))}<main id="main-{pid}">{body}</main></div>'
        for pid, (title, body) in pages.items())
    html = (head("首頁", f"<style>{css}</style>", "index", preview=True)
            + f'<body class="preview">{secs}{footer()}<script>window.PREVIEW=true;{js}</script></body></html>')
    (DIST / "preview.html").write_text(html, encoding="utf-8")
    print(f"完成：{len(pages)} 頁 → {DIST}/（另有 preview.html、sitemap.xml、robots.txt、404.html、.htaccess）")


if __name__ == "__main__":
    build()
