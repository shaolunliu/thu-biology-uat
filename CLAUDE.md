# 東海大學生命科學系系網：維護說明（給 Claude）

這是靜態網站。**內容全部在 `data/` 的 JSON 檔**，版面在 `build.py`，樣式在 `assets/style.css`。
改完內容一律執行 `python3 build.py`，輸出在 `dist/`（正式網站）與 `dist/preview.html`（單檔預覽）。

## Repo 位置

- GitHub：`thu-biology/thu-biology-site`（2026-12-08 由 shaolunliu 轉移到組織）；測試站 https://thu-biology.github.io/thu-biology-site/
- Claude 對話請以 `thu-biology/thu-biology-site` 為來源開啟。

## 常見工作對照

| 使用者說 | 要改的檔案 |
|---|---|
| 新增公告、實習、演講、專題報導 | `data/news.json` 的 `items`（同類別中新的放最上面） |
| 新老師到職、老師退休、職稱或專長更新 | `data/people.json` 的 `faculty` |
| 系主任的話、兩組介紹、捐款說明 | `data/pages.json` → `about` |
| 課程、招生、研究成果、實習連結 | `data/pages.json` 對應區塊的 `sections` |
| 電話、地址、社群、首頁標語與快捷入口 | `data/site.json` |
| 四季／節慶配色、祝賀橫幅 | `data/site.json` → `themes`（配色 `palettes`、季節 `seasons`、節慶 `festivals`；農曆節日由瀏覽器自動換算）；網址加 `?theme=newyear` 等可預覽；新增配色前先確認文字對比度 ≥ 4.5 |
| 顏色、字級 | `assets/style.css` 最上方 `:root` |
| 某老師的論文清單有誤收／漏收 | `data/people.json` 該老師的 `scholar.exclude_doi`／`scholar.extra`，再跑 `python3 update_publications.py` |
| 師長過世 | 從 `retired` 移到 `memorial`（id 改為 memorial-NN），可填 `years`、`tribute` |
| 新老師到職 | `people.json` 新增一筆（含 `name_en`、`slug`、`scholar.orcid`），個人頁會自動產生 |
| 搜尋結果摘要文字、首頁標題 | `data/site.json` 的 `seo` |
| 流量統計（訪客國家、縣市、頁面瀏覽） | `data/site.json` → `analytics.ga4_id` 填 Google Analytics 4 評估 ID（G- 開頭）；測試站與 `preview.html` 不載入 |
| 課程地圖（各學期課程、學分結構、畢業出路） | `data/courses.json` |
| 課程與修業子頁（學生手冊、必修科目表、碩博士班規定、學程、網路資源） | `data/academic_pages.json`；附件放 `files`、圖片放 `images`，`_核對` 只給系辦看 |
| 獎學金、捐款、年度報告、高中生專區、系學會、研究成果清單、實習辦法等子頁 | `data/subpages.json`（parent 決定所屬主頁，網址為 `<parent>-<id>.html`） |
| 研究亮點（介紹文字、示意圖） | `data/pages.json` → `highlights.items`；插畫放 `assets/figures/<id>-art.svg`（`figure` 欄位指向它），沒有插畫時依 `figure_spec` 自動產生流程圖 |
| 教學助教 | `data/people.json` → `assistants` |
| 招生常見問題 | `data/pages.json` → `admissions.faq` |
| 學名斜體（論文標題、研究亮點、消息等出現新的學名） | `data/scinames.json`：完整學名加到 `names`，單獨出現的屬名加到 `genera`；顯示時自動斜體，每週重算論文也會維持 |

## 照片總覽

| 照片 | 本機檔名（assets/img/） | 原始網址欄位 |
|---|---|---|
| 專任教師 | `<slug>.jpg` | people.json `faculty[].photo_source` |
| 兼任／榮譽講座／退休教師、懷念師長、行政人員 | `<id>.jpg`（如 `adjunct-01.jpg`、`memorial-01.jpg`） | `adjunct`／`honorary`／`retired`／`memorial`／`staff` 的 `photo_source` |
| 首頁輪播大圖 | `slide-*.jpg` | site.json `hero_slides` |
| 快捷入口橫幅 | `ql-*.jpg` | site.json `quick_links[].image_source` |
| 消息縮圖 | `news-<id>.jpg` | news.json `items[].image_source` |
| 系上風采相簿 | `gallery/<說明文字>.jpg` | 直接放檔案，檔名即說明 |

消息縮圖有內容時，在 news.json 該則加 `image_alt` 寫簡短描述（只寫看得到或內文寫明的）；沒有就留空白 alt。網站標誌、快捷入口橫幅與系主任頭像旁都有文字，維持空白 alt。

行政人員舊站沒有照片，目前顯示姓氏圓章；收到照片後存成 `staff-01.jpg`、`staff-02.jpg` 即可。

## 教師照片

- 照片放 `assets/img/<slug>.jpg`（slug 見 people.json，例如 `shao-lun-liu.jpg`），存在就優先使用，直接覆蓋即可換照片。
- 沒有本機照片時，網頁會顯示 `photo_source`（舊系網照片網址）；照片載入失敗會自動退回姓氏圓章。
- `fetch_photos.py` 會把 `photo_source` 下載成本機照片（GitHub Actions 自動執行）。建議照片為直式、臉部在上方 1/3，寬 400px 以上。

## 論文自動更新

- `update_publications.py` 每週由 GitHub Actions 執行：ORCID 優先，其次 OpenAlex（預設只收作者單位含東海大學的論文），每人保留近 5 年最新 10 篇，近 5 年總篇數另存在 `counts`（研究成果頁與師資頁顯示總數）。
- 結果寫入 `data/publications.json`（不要手改）與 `publications_report.md`（本週新增清單，給系辦檢查）。
- 目前的 ORCID／OpenAlex 編號是依姓名比對取得，**請各老師確認**；同名作者或合併錯誤的資料庫檔案會造成誤收，處理方式是加 `exclude_doi` 或改填正確的 ORCID。
- 建議請每位老師維護自己的 ORCID 公開著作清單，這是最準確的來源。
- 老師本人確認 ORCID 後，在 `scholar.confirmed` 填確認日期：除了 ORCID 清單，也會用 OpenAlex 依同一 ORCID 補齊漏列的論文（不限東海單位）。Google Scholar 沒有公開 API，無法自動抓取，只做連結。
- 老師提供 Google Scholar 個人頁時，填在 `scholar.google_scholar`，個人頁的「Google Scholar 搜尋」會換成她／他的個人頁連結（不影響論文自動更新）。

## SEO 注意事項

- 每頁都有獨立 title、description、canonical、Open Graph 與 schema.org 結構化資料（系所、教師 Person、演講 Event、FAQ）。
- `build.py` 會產生 `sitemap.xml`、`robots.txt`、`404.html`（舊網址 JS 轉址）、`.htaccess`（Apache 主機 301 轉址）。
- 改版時務必保留 `biology.thu.edu.tw` 網域，且舊網址要轉到新頁（`OLD_MAP`），否則既有的搜尋排名會流失。
- 新增內容時，標題與內文自然寫出「東海大學」「生命科學系」「台中」等詞，不要堆砌關鍵字。

## 資料格式

- 消息 `items`：`id`（唯一，用舊站 Sn 或日期如 `20261205-1`）、`category`（announce／course／seminar／feature）、`title`，可選 `date`、`deadline`、`event_date`（皆為 YYYY-MM-DD）、`speaker`、`pinned`、`url`、`seo_title`（標題太長時另訂的搜尋標題，約 30 字內，只影響 <title> 與 og:title）。
  - 有 `body`（段落陣列）時會產生站內頁 `news-<id>.html`；沒有就連到 `url`。新消息請優先寫 `body`，逐步脫離舊站。
  - `deadline` 過期、`event_date` 已過，網頁會自動標示「已截止」「已結束」，不需手動改。
- 教師：`group` 為 `biomed` 或 `ecology`；`photo` 可填 `assets/img/xxx.jpg`，沒填會顯示姓氏圓章。
- 檔案（PDF、照片）放 `assets/files/`、`assets/img/`，連結寫相對路徑如 `assets/files/handbook.pdf`。
- 舊站檔案的原始網址一律寫 `https://biology-o.thu.edu.tw/...`（`biology.thu.edu.tw` 已是新站，舊路徑會 404）。GitHub Actions 建置時下載後會自動提交進 repo；只在內文連結用到、沒掛在 `files` 清單的檔案，登記在 `data/legacy_files.json`。

## 寫作規範

- 繁體中文、台灣用語與語氣；中文與英數字之間加半形空格。
- 不要捏造日期、人名、名額；資料不明就問使用者或連回原始公告。
- 圖表與圖片需對老花與色盲友善：字要大，顏色一定搭配文字標示。
- 學名（屬、種、種下名）一律斜體；科、目等高於屬的分類群、命名者與 sp.、var. 等縮寫不斜體。SVG 圖裡的學名用 `font-style="italic"`。
- 劉老師要求（2026-12-15）：研究亮點的圖與頁面不要出現「示意」「示意圖」「not to scale」之類的標註或說明。

## 每次修改的流程

1. 改 `data/*.json`（保持合法 JSON）。
2. `python3 build.py`，確認沒有錯誤。
3. 若有 Playwright，截圖 `dist/index.html` 確認版面。
4. 若此資料夾是 Git repo：commit 並 push，GitHub Actions 會自動部署到 GitHub Pages。
