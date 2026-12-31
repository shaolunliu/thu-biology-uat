/* 東海生科系網互動：手機選單、師資篩選、截止日／演講狀態、預覽版頁面切換 */
(function () {
  var today = new Date(); today.setHours(0, 0, 0, 0);
  function parse(d) { var p = d.split("-"); return new Date(+p[0], +p[1] - 1, +p[2]); }

  // 截止日：過期自動標示
  // 過往消息：建置後才過截止日的消息，依瀏覽當天日期移到「過往消息」（最新消息頁）或從首頁卡片拿掉
  function expired(li) { return li.dataset.dl && parse(li.dataset.dl) < today; }
  var pastUl = document.querySelector("#past .past-list");
  document.querySelectorAll("ul[data-current]").forEach(function (ul) {
    Array.prototype.slice.call(ul.children).forEach(function (li) {
      if (!expired(li) || !pastUl) return;
      var meta = li.querySelector(".meta"), tag = document.createElement("span");
      tag.className = "tag"; tag.textContent = li.dataset.cat || "";
      if (meta) meta.insertBefore(tag, meta.firstChild);
      var pin = li.querySelector(".tag-pin"); if (pin) pin.remove();
      var after = Array.prototype.find.call(pastUl.children, function (x) { return (x.dataset.dl || "") < li.dataset.dl; });
      pastUl.insertBefore(li, after || null);
      document.querySelectorAll("#past, .toc-past").forEach(function (x) { x.hidden = false; });
    });
    if (!ul.children.length) {
      var em = document.createElement("li"); em.className = "news-empty";
      em.textContent = "目前沒有進行中的消息，已截止的消息請見過往消息。"; ul.appendChild(em);
    }
  });
  // 過往消息只保留截止後兩個月內的（data-keep 個月）；更早的從列表拿掉，內容頁仍在
  if (pastUl) {
    var cut = new Date(today); cut.setDate(1); cut.setMonth(cut.getMonth() - (+pastUl.dataset.keep || 2));
    cut.setDate(Math.min(today.getDate(), new Date(cut.getFullYear(), cut.getMonth() + 1, 0).getDate()));
    Array.prototype.slice.call(pastUl.children).forEach(function (li) { if (li.dataset.dl && parse(li.dataset.dl) < cut) li.remove(); });
    if (!pastUl.children.length) document.querySelectorAll("#past, .toc-past").forEach(function (x) { x.hidden = true; });
  }
  document.querySelectorAll(".nc-list[data-show]").forEach(function (ul) {
    var n = +ul.dataset.show, k = 0;
    Array.prototype.slice.call(ul.children).forEach(function (li) {
      if (expired(li)) { li.remove(); return; }
      li.hidden = k++ >= n;
    });
  });
  // 課務／實習：依當天日期重新排序（未截止依截止日由近到遠 → 無截止日 → 已截止），置頂優先
  document.querySelectorAll('ul[data-sort="deadline"]').forEach(function (ul) {
    var lis = Array.prototype.slice.call(ul.children), t = today.getTime();
    function key(li) {
      var d = li.dataset.dl, pin = li.dataset.pin ? 0 : 1;
      if (d && parse(d) >= t) return [pin, 0, parse(d)];
      if (!d) return [pin, 1, -(li.dataset.date ? parse(li.dataset.date) : 0)];
      return [pin, 2, -parse(d)];
    }
    lis.sort(function (a, b) { var x = key(a), y = key(b); return x[0] - y[0] || x[1] - y[1] || x[2] - y[2]; });
    var show = +ul.dataset.show || 0;
    lis.forEach(function (li, k) { ul.appendChild(li); if (show) li.hidden = k >= show; });
  });
  document.querySelectorAll("[data-deadline]").forEach(function (el) {
    if (parse(el.dataset.deadline) < today) { el.classList.add("closed"); el.textContent += "（已截止）"; }
  });
  // 演講：即將舉行／已結束
  document.querySelectorAll("[data-event]").forEach(function (el) {
    var s = document.createElement("span");
    var past = parse(el.dataset.event) < today;
    s.className = "status " + (past ? "past" : "upcoming");
    s.textContent = past ? "已結束" : "即將舉行";
    el.after(s);
  });

  // 首頁輪播（每 6 秒切換；開啟「減少動態效果」時改為每 10 秒直接換圖、不淡入淡出）
  document.querySelectorAll(".hero-bg").forEach(function (bg) {
    var calm = window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches;
    setInterval(function () {
      var s = bg.querySelectorAll(".slide"); if (s.length < 2) return;
      var i = Array.prototype.findIndex.call(s, function (x) { return x.classList.contains("on"); });
      s[i < 0 ? 0 : i].classList.remove("on"); s[(i + 1) % s.length].classList.add("on");
    }, calm ? 10000 : 6000);
  });

  // 最新研究發表：各實驗室隨機混合、每個實驗室一次最多一篇，自動輪換
  document.querySelectorAll(".latest-pubs").forEach(function (box) {
    var poolEl = box.querySelector(".pub-pool"); if (!poolEl) return;
    var pool = JSON.parse(poolEl.textContent), n = +box.dataset.show || 6;
    var list = box.querySelector(".pub-list"), pauseBtn = box.querySelector(".pub-pause");
    var paused = window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches, hover = false, last = [];
    if (paused && pauseBtn) { pauseBtn.setAttribute("aria-pressed", "true"); pauseBtn.textContent = "繼續輪播"; }
    function esc(s) { return String(s == null ? "" : s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;").replace(/'/g, "&#39;"); }
    // 論文標題中的學名斜體：跳脫後只放回 <i> <em> <sub> <sup>
    function rich(s) { return esc(s).replace(/&lt;(\/?)(i|em|sub|sup)&gt;/gi, function (m, sl, tg) { return "<" + sl + tg.toLowerCase() + ">"; }); }
    function shuffle(a) { for (var i = a.length - 1; i > 0; i--) { var k = Math.floor(Math.random() * (i + 1)), t = a[i]; a[i] = a[k]; a[k] = t; } return a; }
    function pick() {
      // 依實驗室分組，隨機選實驗室，再從每個實驗室隨機挑一篇；盡量避開上一輪出現過的論文
      var byLab = {}; pool.forEach(function (p) { (byLab[p.n] = byLab[p.n] || []).push(p); });
      var labs = shuffle(Object.keys(byLab)).slice(0, n);
      return labs.map(function (lab) {
        var c = byLab[lab].filter(function (p) { return last.indexOf(p.t) < 0; });
        c = c.length ? c : byLab[lab];
        return c[Math.floor(Math.random() * c.length)];
      });
    }
    function safeUrl(u) {
      var s = String(u == null ? "" : u).trim(), n = s.replace(/[\x00-\x20]+/g, "");
      if (!s || n.indexOf("//") === 0) return "#";
      var head = n.split(/[/?#]/)[0];
      return head.indexOf(":") >= 0 ? (/^(https?|mailto|tel):/i.test(n) ? s : "#") : s;
    }
    function render() {
      var picks = pick(); last = picks.map(function (p) { return p.t; });
      list.classList.add("fading");
      setTimeout(function () {
        list.innerHTML = picks.map(function (p) {
          var t = p.d ? '<a href="' + esc(safeUrl("https://doi.org/" + p.d)) + '" target="_blank" rel="noopener noreferrer">' + rich(p.t) + "</a>" : rich(p.t);
          return '<li class="pub"><span class="p-who"><a href="' + esc(safeUrl(p.u)) + '">' + esc(p.n) + '</a><span class="p-group">｜' + esc(p.g) +
            '</span></span><span class="p-title">' + t + '</span><span class="p-meta"><em>' + esc(p.j) + "</em> " + esc(p.y) + "</span></li>";
        }).join("");
        list.classList.remove("fading");
      }, 300);
    }
    render();
    box.addEventListener("mouseenter", function () { hover = true; });
    box.addEventListener("mouseleave", function () { hover = false; });
    box.addEventListener("focusin", function () { hover = true; });
    box.addEventListener("focusout", function () { hover = false; });
    box.querySelector(".pub-next").addEventListener("click", render);
    if (pauseBtn) pauseBtn.addEventListener("click", function () {
      paused = !paused; pauseBtn.setAttribute("aria-pressed", paused); pauseBtn.textContent = paused ? "繼續輪播" : "暫停輪播";
    });
    setInterval(function () { if (!paused && !hover && !document.hidden) render(); }, 12000);
  });

  // 課程地圖：依組別篩選
  document.querySelectorAll(".cm-filter").forEach(function (bar) {
    bar.addEventListener("click", function (ev) {
      var b = ev.target.closest("button"); if (!b) return;
      bar.querySelectorAll("button").forEach(function (x) { x.setAttribute("aria-pressed", x === b); });
      var f = b.dataset.cm, root = bar.parentElement;
      root.querySelectorAll(".cm-block").forEach(function (blk) {
        var c = blk.dataset.col;
        blk.hidden = (f === "biomed" && c === "ecology") || (f === "ecology" && c === "biomed");
      });
    });
  });

  // 研究亮點：每組隨機挑幾篇，同一實驗室一次只出現一篇，自動輪換
  document.querySelectorAll(".highlights[data-rotate]").forEach(function (sec) {
    var show = +sec.dataset.rotate || 3, paused = window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches, hover = false, last = [];
    var pauseBtn = sec.querySelector(".hl-pause");
    if (paused && pauseBtn) { pauseBtn.setAttribute("aria-pressed", "true"); pauseBtn.textContent = "繼續輪播"; }
    function shuffle(a) { for (var i = a.length - 1; i > 0; i--) { var k = Math.floor(Math.random() * (i + 1)), t = a[i]; a[i] = a[k]; a[k] = t; } return a; }
    function render() {
      var now = [];
      sec.querySelectorAll(".hl-grid").forEach(function (grid) {
        var cards = Array.prototype.slice.call(grid.querySelectorAll(".hl-card"));
        var fresh = cards.filter(function (c) { return last.indexOf(c.id) < 0; });
        var pool = shuffle(fresh.length >= show ? fresh : cards), picked = [], labs = [];
        pool.forEach(function (c) { if (picked.length < show && labs.indexOf(c.dataset.lab) < 0) { picked.push(c); labs.push(c.dataset.lab); } });
        pool.forEach(function (c) { if (picked.length < show && picked.indexOf(c) < 0) picked.push(c); });
        grid.classList.add("fading");
        setTimeout(function () {
          cards.forEach(function (c) { c.classList.toggle("hl-off", picked.indexOf(c) < 0); });
          picked.forEach(function (c) { grid.appendChild(c); });
          grid.classList.remove("fading");
        }, 300);
        now = now.concat(picked.map(function (c) { return c.id; }));
      });
      last = now;
    }
    render();
    sec.addEventListener("mouseenter", function () { hover = true; });
    sec.addEventListener("mouseleave", function () { hover = false; });
    sec.addEventListener("focusin", function () { hover = true; });
    sec.addEventListener("focusout", function () { hover = false; });
    var nb = sec.querySelector(".hl-next"); if (nb) nb.addEventListener("click", render);
    if (pauseBtn) pauseBtn.addEventListener("click", function () {
      paused = !paused; pauseBtn.setAttribute("aria-pressed", paused); pauseBtn.textContent = paused ? "繼續輪播" : "暫停輪播";
    });
    setInterval(function () { if (!paused && !hover && !document.hidden) render(); }, 15000);
  });

  // 手機選單
  document.querySelectorAll(".menu-btn").forEach(function (btn) {
    btn.addEventListener("click", function () {
      var nav = btn.parentElement.querySelector(".main-nav");
      var open = nav.classList.toggle("open");
      btn.setAttribute("aria-expanded", open);
    });
  });

  // 師資篩選
  document.querySelectorAll(".filter").forEach(function (bar) {
    bar.addEventListener("click", function (ev) {
      var b = ev.target.closest("button"); if (!b) return;
      bar.querySelectorAll("button").forEach(function (x) { x.setAttribute("aria-pressed", x === b); });
      var f = b.dataset.filter;
      ["biomed", "ecology"].forEach(function (g) {
        var sec = bar.parentElement.querySelector("#" + g);
        if (sec) sec.hidden = !(f === "all" || f === g);
      });
    });
  });

  // 預覽版（單一檔案）：#/page/anchor 切換頁面
  if (window.PREVIEW) {
    var pages = document.querySelectorAll(".pv-page");
    function route() {
      var h = location.hash;
      if (h.indexOf("#/") !== 0) return;
      var parts = h.slice(2).split("/");
      var pid = parts[0] || "index", anchor = parts[1];
      var target = null;
      pages.forEach(function (p) { var on = p.dataset.page === pid; p.hidden = !on; if (on) target = p; });
      if (!target) { pages[0].hidden = false; }
      document.querySelectorAll(".main-nav.open").forEach(function (n) { n.classList.remove("open"); });
      var el = anchor && target && target.querySelector("#" + CSS.escape(anchor));
      if (el) { el.scrollIntoView(); } else { window.scrollTo(0, 0); }
    }
    window.addEventListener("hashchange", route);
    route();
  }
})();

/* 站內搜尋：search.html 讀取 build 時產生的 search-index.json，在瀏覽器端比對 */
(function () {
  var form = document.querySelector(".site-search"); if (!form) return;
  var input = form.querySelector("input"), list = document.querySelector(".search-results"),
      count = document.querySelector(".search-count"), data = null;
  function esc(s) { return s.replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; }); }
  function safeUrl(u) {
    var s = String(u == null ? "" : u).trim(), n = s.replace(/[\x00-\x20]+/g, "");
    if (!s || n.indexOf("//") === 0) return "#";
    var head = n.split(/[/?#]/)[0];
    return head.indexOf(":") >= 0 ? (/^(https?|mailto|tel):/i.test(n) ? s : "#") : s;
  }
  function terms(q) { return q.toLowerCase().split(/\s+/).filter(Boolean); }
  function snippet(x, ts) {
    var lx = x.toLowerCase(), i = lx.indexOf(ts[0]); if (i < 0) i = 0;
    var a = Math.max(0, i - 40), s = (a ? "…" : "") + x.slice(a, i + 80) + (i + 80 < x.length ? "…" : "");
    var pat = ts.slice().sort(function (u, v) { return v.length - u.length; }).map(function (t) {
      return t.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
    }).filter(Boolean);
    if (!pat.length) return esc(s);
    var re = new RegExp(pat.join("|"), "gi"), out = "", last = 0, m;
    while ((m = re.exec(s)) !== null) {
      if (m.index > last) out += esc(s.slice(last, m.index));
      out += "<mark>" + esc(m[0]) + "</mark>";
      last = m.index + m[0].length;
    }
    return out + esc(s.slice(last));
  }
  function run(q) {
    var ts = terms(q); list.innerHTML = "";
    if (!ts.length) { count.textContent = ""; return; }
    var hits = [];
    data.forEach(function (d) {
      var lt = d.t.toLowerCase(), lx = d.x.toLowerCase(), score = 0;
      for (var i = 0; i < ts.length; i++) {
        var inT = lt.indexOf(ts[i]) >= 0, inX = lx.indexOf(ts[i]) >= 0;
        if (!inT && !inX) return;
        score += (inT ? 10 : 0) + (inX ? 1 : 0) + Math.min(lx.split(ts[i]).length - 1, 5) * 0.2;
      }
      if (d.k === "師資") score += 0.5;
      hits.push([score, d]);
    });
    hits.sort(function (a, b) { return b[0] - a[0]; });
    count.textContent = hits.length ? "找到 " + hits.length + " 筆結果" : "找不到符合「" + q + "」的內容，試試其他關鍵字。";
    list.innerHTML = hits.slice(0, 60).map(function (h) {
      var d = h[1];
      return '<li><span class="sr-kind">' + esc(d.k) + '</span><a href="' + esc(safeUrl(d.u)) + '">' + esc(d.t) + "</a><p>" + snippet(d.x, ts) + "</p></li>";
    }).join("");
  }
  var q = new URLSearchParams(location.search).get("q") || "";
  input.value = q;
  fetch("search-index.json").then(function (r) { return r.json(); }).then(function (j) { data = j; run(input.value); });
  form.addEventListener("submit", function (ev) {
    ev.preventDefault(); if (!data) return;
    history.replaceState(null, "", "?q=" + encodeURIComponent(input.value)); run(input.value);
  });
  var t; input.addEventListener("input", function () { clearTimeout(t); t = setTimeout(function () { if (data) run(input.value); }, 200); });
  if (!q) input.focus();
})();
