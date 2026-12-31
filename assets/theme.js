/* 依台灣日期套用四季／節慶配色；設定在 data/site.json 的 themes。網址加 ?theme=<id> 可預覽。 */
(function () {
  var T = window.SITE_THEMES; if (!T) return;
  var now = new Date(), q = "";
  var sq = "";
  try { var U = new URLSearchParams(location.search); q = U.get("theme") || ""; sq = U.get("season") || ""; } catch (e) {}
  if (!q && sq && T.palettes[sq]) q = sq;
  function parts(cal) {
    var opt = { timeZone: "Asia/Taipei", month: "numeric", day: "numeric", year: "numeric" };
    var fmt = new Intl.DateTimeFormat(cal === "lunar" ? "en-u-ca-chinese" : "en-US", opt), o = {};
    fmt.formatToParts(now).forEach(function (p) { o[p.type] = p.value; });
    return { m: parseInt(o.month, 10), d: parseInt(o.day, 10), y: parseInt(o.relatedYear || o.year, 10), leap: /bis|閏/.test(o.month || "") };
  }
  function inRange(p, s, e) {
    var v = p.m * 100 + p.d, a = s[0] * 100 + s[1], b = e[0] * 100 + e[1];
    return a <= b ? (v >= a && v <= b) : (v >= a || v <= b);
  }
  var solar = parts("solar"), lunar = null;
  var ymd = solar.y + "-" + ("0" + solar.m).slice(-2) + "-" + ("0" + solar.d).slice(-2);
  try { lunar = parts("lunar"); if (isNaN(lunar.m) || lunar.leap) lunar = null; } catch (e) {}
  var season = null;
  (T.seasons || []).forEach(function (s) { if (s.months.indexOf(solar.m) >= 0) season = s; });
  var fest = null;
  (T.festivals || []).forEach(function (f) {
    if (fest) return;
    var hit;
    if (q) hit = f.id === q;
    else if (f.calendar === "date") hit = !!(f.start && ymd >= f.start && ymd <= (f.end || f.start));
    else if (f.calendar === "lunar") hit = lunar && inRange(lunar, f.start, f.end);
    else hit = inRange(solar, f.start, f.end);
    if (hit) fest = f;
  });
  var pid = (fest && fest.palette) || (q && T.palettes[q] ? q : null) || (season && season.palette);
  var pal = T.palettes[pid];
  if (pal) {
    var r = document.documentElement.style;
    Object.keys(pal).forEach(function (k) { if (k !== "name") r.setProperty("--" + k, pal[k]); });
    document.documentElement.setAttribute("data-theme", pid);
  }
  if (fest && fest.decor) document.documentElement.classList.add("decor-" + fest.decor);
  var ZOD = "鼠牛虎兔龍蛇馬羊猴雞狗豬";
  function lights() {
    var hdr = document.querySelector(".site-header"); if (!hdr) return;
    var n = 36, cols = ["#E69F00", "#56B4E9", "#D55E00", "#F0E442", "#009E73", "#CC79A7"];
    var s = '<svg viewBox="0 0 1000 34" preserveAspectRatio="none" aria-hidden="true" focusable="false"><path d="M0 4';
    for (var i = 0; i < n; i++) s += " Q" + ((i + .5) * 1000 / n) + " 22 " + ((i + 1) * 1000 / n) + " 4";
    s += '" fill="none" stroke="#3a3a3a" stroke-width="1.6" vector-effect="non-scaling-stroke"/></svg><div class="bulbs">';
    for (var k = 0; k < n; k++) s += '<i style="left:' + ((k + .5) * 100 / n) + '%;background:' + cols[k % cols.length] + ';color:' + cols[k % cols.length] + ';animation-delay:' + ((k * 0.37) % 2).toFixed(2) + 's"></i>';
    var el = document.createElement("div"); el.className = "xmas-lights"; el.innerHTML = s + "</div>";
    hdr.appendChild(el);
  }
  /* 聖誕音樂：〈平安夜〉與〈普世歡騰〉（皆為公版）的音樂盒版本，assets/audio/xmas.mp3，循環播放。
     用 <audio> 播放，手機（含 iPhone 靜音鍵）較穩定；瀏覽器規定要在訪客第一次點擊後才能出聲。 */
  function music(M) {
    var au = new Audio(); au.src = M.src || "assets/audio/xmas.mp3"; au.loop = true; au.preload = "none"; au.volume = 0.6;
    au.setAttribute("playsinline", "");
    var on = false, btn = document.createElement("button");
    btn.type = "button"; btn.className = "xmas-music"; btn.setAttribute("aria-pressed", "false");
    function label() { btn.textContent = (on ? "♪ 暫停" : "♪ 播放") + M.label; btn.setAttribute("aria-pressed", on ? "true" : "false"); }
    function setOn(v) {
      if (v) { var pr = au.play(); on = true; if (pr && pr.catch) pr.catch(function () { on = false; label(); }); }
      else { au.pause(); on = false; }
      label();
    }
    var KEY = "xmas-music-off", off = false, EVTS = ["touchend", "click", "keydown"];
    try { off = localStorage.getItem(KEY) === "1"; } catch (e) {}
    function stopAuto() { EVTS.forEach(function (t) { document.removeEventListener(t, go, true); }); }
    function go(ev) {
      if (ev && ev.target && btn.contains(ev.target)) return; /* 直接按音樂按鈕時交給按鈕處理 */
      stopAuto(); if (!on) setOn(true);
    }
    btn.addEventListener("click", function (ev) {
      ev.stopPropagation(); stopAuto(); setOn(!on);
      try { if (on) localStorage.removeItem(KEY); else localStorage.setItem(KEY, "1"); } catch (e) {}
    });
    label(); document.body.appendChild(btn);
    if (!off) EVTS.forEach(function (t) { document.addEventListener(t, go, true); });
  }

  /* 首頁季節飄落：冬（12–2 月）雪花、春（3–5 月）櫻花、夏（6–8 月）鳳凰花瓣、秋（9–11 月）落葉。
     網址加 ?season=winter|spring|summer|autumn 可預覽，?season=off 關閉。訪客按左下角按鈕可關閉，記在 localStorage。 */
  var FX = { winter: { icon: "❄", label: "飄雪" }, spring: { icon: "🌸", label: "櫻花" }, autumn: { icon: "🍂", label: "落葉" }, summer: { icon: "🌺", label: "鳳凰花" } };
  function seasonFx() {
    if (document.body.getAttribute("data-page") !== "index") return;
    try { if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return; } catch (e) {}
    var kind = sq || ({ 12: "winter", 1: "winter", 2: "winter", 3: "spring", 4: "spring", 5: "spring", 6: "summer", 7: "summer", 8: "summer", 9: "autumn", 10: "autumn", 11: "autumn" })[solar.m];
    var cfg = FX[kind]; if (!cfg) return;
    var KEY = "season-fx-off", off = false;
    try { off = localStorage.getItem(KEY) === "1"; } catch (e) {}
    if (sq) off = false;
    var cv = document.createElement("canvas"); cv.className = "season-fx"; cv.setAttribute("aria-hidden", "true");
    var ctx = cv.getContext("2d"); if (!ctx) return;
    var W = 0, H = 0, dpr = 1, ps = [], raf = 0, last = 0;
    var LEAF = ["#D55E00", "#E69F00", "#B5651D", "#A63D1A"], FLAME = ["#D9381E", "#E5502A", "#C62A12", "#EE6A2C"];
    function size() {
      dpr = Math.min(window.devicePixelRatio || 1, 2); W = window.innerWidth; H = window.innerHeight;
      cv.width = W * dpr; cv.height = H * dpr; ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    }
    function rnd(a, b) { return a + Math.random() * (b - a); }
    function make(top) {
      var r = kind === "winter" ? rnd(4, 8) : rnd(6, 10);
      return { x: rnd(0, W), y: top ? rnd(-H, 0) : rnd(0, H), r: r, vy: kind === "winter" ? rnd(18, 38) : rnd(26, 48),
        sw: rnd(10, 30), ph: rnd(0, 6.28), fq: rnd(.4, 1), a: rnd(0, 6.28), va: rnd(-1.2, 1.2), c: (kind === "summer" ? FLAME : LEAF)[(Math.random() * 4) | 0] };
    }
    function init() { ps = []; var n = W < 700 ? 12 : 22; for (var i = 0; i < n; i++) ps.push(make(false)); }
    function flake(p) {
      ctx.strokeStyle = "rgba(90,135,180,.75)"; ctx.lineWidth = 1.3; ctx.lineCap = "round"; ctx.beginPath();
      for (var k = 0; k < 6; k++) {
        var t = p.a + k * Math.PI / 3, cx = Math.cos(t), sy = Math.sin(t);
        ctx.moveTo(0, 0); ctx.lineTo(cx * p.r, sy * p.r);
        var bx = cx * p.r * .55, by = sy * p.r * .55, t1 = t + .6, t2 = t - .6, b = p.r * .3;
        ctx.moveTo(bx, by); ctx.lineTo(bx + Math.cos(t1) * b, by + Math.sin(t1) * b);
        ctx.moveTo(bx, by); ctx.lineTo(bx + Math.cos(t2) * b, by + Math.sin(t2) * b);
      }
      ctx.stroke(); ctx.fillStyle = "rgba(255,255,255,.9)"; ctx.beginPath(); ctx.arc(0, 0, p.r * .22, 0, 6.28); ctx.fill();
    }
    function petal(p) {
      var r = p.r; ctx.rotate(p.a); ctx.scale(1, .55 + .45 * Math.abs(Math.sin(p.ph)));
      ctx.beginPath(); ctx.moveTo(0, r); ctx.bezierCurveTo(r * .9, r * .5, r * .8, -r * .7, r * .2, -r);
      ctx.lineTo(0, -r * .7); ctx.lineTo(-r * .2, -r); ctx.bezierCurveTo(-r * .8, -r * .7, -r * .9, r * .5, 0, r); ctx.closePath();
      ctx.fillStyle = "rgba(246,183,201,.88)"; ctx.fill(); ctx.strokeStyle = "rgba(205,110,140,.75)"; ctx.lineWidth = 1; ctx.stroke();
    }
    function leaf(p) {
      var r = p.r * 1.1; ctx.rotate(p.a); ctx.scale(.6 + .4 * Math.abs(Math.cos(p.ph)), 1);
      ctx.beginPath(); ctx.moveTo(0, -r); ctx.quadraticCurveTo(r * .75, -r * .1, 0, r); ctx.quadraticCurveTo(-r * .75, -r * .1, 0, -r); ctx.closePath();
      ctx.globalAlpha = .85; ctx.fillStyle = p.c; ctx.fill(); ctx.globalAlpha = 1;
      ctx.strokeStyle = "rgba(70,35,10,.6)"; ctx.lineWidth = 1; ctx.beginPath(); ctx.moveTo(0, -r); ctx.lineTo(0, r * 1.25); ctx.stroke();
    }
    function flame(p) {
      var r = p.r * 1.05; ctx.rotate(p.a); ctx.scale(.55 + .45 * Math.abs(Math.sin(p.ph)), 1);
      ctx.beginPath(); ctx.moveTo(0, r); ctx.bezierCurveTo(r * .25, r * .3, r * 1, -r * .2, r * .7, -r * .75);
      ctx.bezierCurveTo(r * .45, -r * 1.1, -r * .45, -r * 1.1, -r * .7, -r * .75); ctx.bezierCurveTo(-r * 1, -r * .2, -r * .25, r * .3, 0, r); ctx.closePath();
      ctx.globalAlpha = .88; ctx.fillStyle = p.c; ctx.fill(); ctx.globalAlpha = 1;
      ctx.strokeStyle = "rgba(120,20,5,.6)"; ctx.lineWidth = 1; ctx.stroke();
    }
    var draw = kind === "winter" ? flake : kind === "spring" ? petal : kind === "summer" ? flame : leaf;
    function frame(ts) {
      var dt = last ? Math.min((ts - last) / 1000, .05) : .016; last = ts;
      ctx.clearRect(0, 0, W, H);
      for (var i = 0; i < ps.length; i++) {
        var p = ps[i]; p.ph += p.fq * dt; p.y += p.vy * dt; p.a += p.va * dt;
        var x = p.x + Math.sin(p.ph) * p.sw;
        if (p.y > H + 20) { ps[i] = make(true); ps[i].y = -20; continue; }
        ctx.save(); ctx.translate(x, p.y); draw(p); ctx.restore();
      }
      raf = requestAnimationFrame(frame);
    }
    function start() { if (raf || off || document.hidden) return; last = 0; cv.style.display = ""; raf = requestAnimationFrame(frame); }
    function stop() { if (raf) cancelAnimationFrame(raf); raf = 0; }
    var btn = document.createElement("button"); btn.type = "button"; btn.className = "season-fx-toggle";
    function label() { btn.textContent = cfg.icon + (off ? " 開啟" : " 關閉") + cfg.label; btn.setAttribute("aria-pressed", off ? "false" : "true"); }
    btn.addEventListener("click", function () {
      off = !off; try { if (off) localStorage.setItem(KEY, "1"); else localStorage.removeItem(KEY); } catch (e) {}
      if (off) { stop(); ctx.clearRect(0, 0, W, H); cv.style.display = "none"; } else start();
      label();
    });
    size(); init(); label();
    document.body.appendChild(cv); document.body.appendChild(btn);
    if (off) cv.style.display = "none";
    var rt = 0;
    window.addEventListener("resize", function () { clearTimeout(rt); rt = setTimeout(function () { var w = W; size(); if (Math.abs(W - w) > 80) init(); }, 150); });
    document.addEventListener("visibilitychange", function () { if (document.hidden) stop(); else start(); });
    start();
  }
  document.addEventListener("DOMContentLoaded", function () {
    seasonFx();
    var M = T.music, mq = false;
    try { mq = new URLSearchParams(location.search).get("music") === "1"; } catch (e) {}
    if (M && (mq || (ymd >= M.start && ymd <= M.end))) music(M);
    var note = document.querySelector(".theme-note");
    if (note && pal) note.textContent = "　目前配色：" + pal.name;
    if (fest && fest.decor === "lights") lights();
    if (!fest || !fest.banner) return;
    var key = "fb-" + fest.id + "-" + solar.y, closed = false;
    try { closed = sessionStorage.getItem(key) === "1"; } catch (e) {}
    if (closed && !q) return;
    var ly = lunar ? (lunar.m === 12 ? lunar.y + 1 : lunar.y) : solar.y;
    var gy = solar.m === 12 ? solar.y + 1 : solar.y;
    var text = fest.banner.replace("{zodiac}", ZOD.charAt(((ly - 4) % 12 + 12) % 12)).replace("{year}", gy);
    var bar = document.createElement("div");
    bar.className = "festive-bar"; bar.setAttribute("role", "note");
    bar.innerHTML = '<div class="wrap"><span class="fb-icon" aria-hidden="true"></span><span class="fb-text"></span><button type="button">關閉</button></div>';
    if (fest.url && /^https?:\/\//.test(fest.url)) {
      var a = document.createElement("a"); a.href = fest.url; a.target = "_blank"; a.rel = "noopener"; a.textContent = "活動資訊 ↗";
      bar.querySelector(".fb-text").after(a);
    }
    bar.querySelector(".fb-icon").textContent = fest.icon || "";
    bar.querySelector(".fb-text").textContent = text;
    bar.querySelector("button").addEventListener("click", function () {
      bar.remove(); try { sessionStorage.setItem(key, "1"); } catch (e) {}
    });
    var hdr = document.querySelector(".site-header") || document.body.firstChild;
    hdr.parentNode.insertBefore(bar, hdr);
  });
})();
