#!/usr/bin/env python3
"""把資料檔中所有照片的原始網址下載到 assets/img/<編號>.<副檔名>

涵蓋：專任教師（photo_source，檔名用 slug）、兼任／榮譽講座／退休教師、行政人員（檔名用 id）、
首頁輪播 hero_slides、快捷入口 quick_links、消息 image_source（檔名 news-<id>）。
已存在的照片不會覆蓋；要換照片時直接用新檔覆蓋 assets/img/<編號>.jpg 即可。
加 --force 會重新下載全部。只用標準函式庫。
"""
import json
import shutil
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).parent
IMG = ROOT / "assets/img"
TYPES = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp", "image/gif": ".gif"}
MAX_IMAGE_BYTES = 20 * 1024 * 1024   # 單張照片上限 20 MB
MAX_FILE_BYTES = 50 * 1024 * 1024    # 單一附件上限 50 MB


def _is_safe_http_url(url):
    p = urllib.parse.urlparse(str(url or "").strip())
    return p.scheme in ("http", "https") and bool(p.netloc)


def _safe_id(name):
    s = str(name or "")
    return bool(s) and "/" not in s and "\\" not in s and ".." not in s


def _read_limited(resp, max_bytes):
    data = resp.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise ValueError(f"檔案超過上限（>{max_bytes // (1024 * 1024)} MB）")
    return data


def _valid_image_magic(ctype, data):
    if ctype == "image/jpeg":
        return data.startswith(b"\xff\xd8\xff")
    if ctype == "image/png":
        return data.startswith(b"\x89PNG\r\n\x1a\n")
    if ctype == "image/gif":
        return data.startswith((b"GIF87a", b"GIF89a"))
    if ctype == "image/webp":
        return len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP"
    return False


def load(name):
    return json.loads((ROOT / "data" / f"{name}.json").read_text(encoding="utf-8"))


def targets():
    people, site, news = load("people"), load("site"), load("news")
    for f in people["faculty"]:
        yield f["slug"], f.get("photo_source"), f["name"]
    for key in ("adjunct", "honorary", "retired", "memorial", "staff"):
        for x in people.get(key, []):
            yield x["id"], x.get("photo_source"), x["name"]
    for x in site.get("hero_slides", []) + site.get("quick_links", []):
        if x.get("id"):
            yield x["id"], x.get("image_source"), x.get("caption") or x.get("label")
    for x in news["items"]:
        yield "news-" + x["id"], x.get("image_source"), x["title"]
        for im in x.get("images", []):
            yield im["id"], im.get("image_source"), im.get("alt") or x["title"]
    for name in ("academic_pages", "subpages"):
        ap = ROOT / "data" / f"{name}.json"
        if not ap.exists():
            continue
        for pg in json.loads(ap.read_text(encoding="utf-8"))["pages"]:
            for im in pg.get("images", []):
                yield im["id"], im.get("image_source"), im.get("alt") or pg["title"]


def existing(key):
    return [p for p in IMG.glob(key + ".*") if p.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp", ".gif")]


def fetch_files():
    """courses.json 的 files：下載到 assets/files/<id><ext>"""
    items = []
    p = ROOT / "data/courses.json"
    if p.exists():
        items += json.loads(p.read_text(encoding="utf-8")).get("files", [])
    for name in ("academic_pages", "subpages"):
        ap = ROOT / "data" / f"{name}.json"
        if ap.exists():
            for pg in json.loads(ap.read_text(encoding="utf-8"))["pages"]:
                items += pg.get("files", [])
    for it in json.loads((ROOT / "data/news.json").read_text(encoding="utf-8"))["items"]:
        items += it.get("files", [])
    lf = ROOT / "data/legacy_files.json"
    if lf.exists():
        items += json.loads(lf.read_text(encoding="utf-8")).get("files", [])
    d = ROOT / "assets/files"
    d.mkdir(parents=True, exist_ok=True)
    seen, todo = set(), []
    for f in items:
        if f["id"] in seen or not _safe_id(f["id"]):
            continue
        seen.add(f["id"])
        ext = f.get("ext", ".pdf")
        if not ext.startswith(".") or "/" in ext or "\\" in ext or ".." in ext:
            continue
        out = d / (f["id"] + ext)
        if not out.exists() and f.get("file_source"):
            todo.append((f, out))

    def one(job):
        f, out = job
        t0 = time.time()
        try:
            if not _is_safe_http_url(f["file_source"]):
                return f"! {f['label']}: 略過非 http/https 網址"
            req = urllib.request.Request(f["file_source"], headers={"User-Agent": "THU-Biology-site"})
            with urllib.request.urlopen(req, timeout=60) as r:
                data = _read_limited(r, MAX_FILE_BYTES)
            head = data[:15].lstrip().lower()
            if len(data) < 1000 or head.startswith((b"<!doctype", b"<html")):
                return f"! {f['label']}: 下載內容不是檔案（{len(data)} bytes，{r.headers.get_content_type()}，開頭 {data[:80]!r}）"
            if out.suffix.lower() == ".pdf" and not data.lstrip().startswith(b"%PDF-"):
                return f"! {f['label']}: 下載內容不是有效 PDF（{r.headers.get_content_type()}）"
            out.write_bytes(data)
            return f"✓ {f['label']} → {out.relative_to(ROOT)}（{len(data) // 1024} KB，{time.time() - t0:.0f} 秒）"
        except Exception as ex:
            return f"! {f['label']}: {ex}（{time.time() - t0:.0f} 秒）"

    print(f"附件：需下載 {len(todo)} 個", flush=True)
    with ThreadPoolExecutor(8) as pool:
        for msg in pool.map(one, todo):
            print(msg, flush=True)

OLD_SITE = "biology-o.thu.edu.tw"


def legacy_downloaded():
    """從舊站下載到本機的照片與附件（給 GitHub Actions 提交進 repo，讓新站不再依賴舊站）"""
    out = [p for key, url, _ in targets() if url and OLD_SITE in url for p in existing(key)]
    items = []
    p = ROOT / "data/courses.json"
    if p.exists():
        items += json.loads(p.read_text(encoding="utf-8")).get("files", [])
    for name in ("academic_pages", "subpages"):
        ap = ROOT / "data" / f"{name}.json"
        if ap.exists():
            for pg in json.loads(ap.read_text(encoding="utf-8"))["pages"]:
                items += pg.get("files", [])
    items += [f for it in json.loads((ROOT / "data/news.json").read_text(encoding="utf-8"))["items"] for f in it.get("files", [])]
    lf = ROOT / "data/legacy_files.json"
    if lf.exists():
        items += json.loads(lf.read_text(encoding="utf-8")).get("files", [])
    for f in items:
        q = ROOT / "assets/files" / (f["id"] + f.get("ext", ".pdf"))
        if OLD_SITE in (f.get("file_source") or "") and q.exists():
            out.append(q)
    return sorted({str(x.relative_to(ROOT)) for x in out})


def main():
    if "--list-legacy" in sys.argv:
        print("\n".join(legacy_downloaded()))
        return
    force = "--force" in sys.argv
    IMG.mkdir(parents=True, exist_ok=True)
    jobs = [(k, u, l) for k, u, l in targets() if u and _safe_id(k) and (force or not existing(k))]

    def one(job):
        key, url, label = job
        try:
            if not _is_safe_http_url(url):
                return False, f"! {label}: 略過非 http/https 網址"
            req = urllib.request.Request(url, headers={"User-Agent": "THU-Biology-site"})
            with urllib.request.urlopen(req, timeout=30) as r:
                ctype, data = r.headers.get_content_type(), _read_limited(r, MAX_IMAGE_BYTES)
            if ctype not in TYPES or len(data) < 1500 or not _valid_image_magic(ctype, data):
                return False, f"! {label}: 不是有效圖片（{ctype}, {len(data)} bytes）"
            for old in existing(key):
                old.unlink()
            (IMG / (key + TYPES[ctype])).write_bytes(data)
            return True, f"✓ {label} → assets/img/{key}{TYPES[ctype]}"
        except Exception as ex:
            return False, f"! {label}: {ex}"

    ok = fail = 0
    print(f"照片：需下載 {len(jobs)} 張", flush=True)
    with ThreadPoolExecutor(8) as pool:
        for good, msg in pool.map(one, jobs):
            ok += good
            fail += not good
            print(msg, flush=True)
    print(f"完成：下載 {ok} 張，失敗 {fail} 張")
    fetch_files()
    make_previews()


def make_previews():
    """files 標記 preview: true 的 PDF，把第一頁轉成 assets/img/<id>-preview.png，讓頁面直接顯示（需 pdftoppm）"""
    if not shutil.which("pdftoppm"):
        print("! 找不到 pdftoppm，略過 PDF 預覽圖")
        return
    items = json.loads((ROOT / "data/news.json").read_text(encoding="utf-8"))["items"]
    for name in ("academic_pages", "subpages"):
        p = ROOT / "data" / f"{name}.json"
        if p.exists():
            items += json.loads(p.read_text(encoding="utf-8"))["pages"]
    for it in items:
        for f in it.get("files", []):
            if not f.get("preview"):
                continue
            pdf = ROOT / "assets/files" / (f["id"] + f.get("ext", ".pdf"))
            out = IMG / (f["id"] + "-preview")
            if not pdf.exists() or (IMG / (f["id"] + "-preview.png")).exists():
                continue
            r = subprocess.run(["pdftoppm", "-png", "-r", "120", "-f", "1", "-l", "1", "-singlefile", str(pdf), str(out)],
                               capture_output=True, text=True)
            print(("✓ 預覽圖 " if r.returncode == 0 else "! 預覽圖失敗 ") + f["label"])


if __name__ == "__main__":
    main()
