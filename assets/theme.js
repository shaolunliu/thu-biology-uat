/* 依台灣日期套用四季／節慶配色；設定在 data/site.json 的 themes。網址加 ?theme=<id> 可預覽。 */
(function () {
  var T = window.SITE_THEMES; if (!T) return;
  var now = new Date(), q = "";
  try { q = new URLSearchParams(location.search).get("theme") || ""; } catch (e) {}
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
  /* 聖誕音樂：訪客按下才播放，用 Web Audio 即時合成柔和的音樂盒音色；曲目〈平安夜〉與〈普世歡騰〉輪流循環（皆為公版），無音檔 */
  var SN_MEL = "G4 1.5,A4 .5,G4 1,E4 3,G4 1.5,A4 .5,G4 1,E4 3,D5 2,D5 1,B4 3,C5 2,C5 1,G4 3,"
    + "A4 2,A4 1,C5 1.5,B4 .5,A4 1,G4 1.5,A4 .5,G4 1,E4 3,A4 2,A4 1,C5 1.5,B4 .5,A4 1,G4 1.5,A4 .5,G4 1,E4 3,"
    + "D5 2,D5 1,F5 1.5,D5 .5,B4 1,C5 3,E5 3,C5 1,G4 1,E4 1,G4 1.5,F4 .5,D4 1,C4 6,- 3";
  var SN_BASS = "C3 3,C3 3,C3 3,C3 3,G2 3,G2 3,C3 3,C3 3,F2 3,F2 3,C3 3,C3 3,F2 3,F2 3,C3 3,C3 3,G2 3,G2 3,C3 3,C3 3,C3 3,G2 3,C3 6,- 3";
  var JW_MEL = "C5 2,B4 1.5,A4 .5,G4 3,F4 1,E4 2,D4 2,C4 3,G4 1,A4 3,A4 1,B4 3,B4 1,C5 6,"
    + "C5 1,C5 1,B4 1,A4 1,G4 1,G4 1.5,F4 .5,E4 1,C5 1,C5 1,B4 1,A4 1,G4 1,G4 1.5,F4 .5,E4 1,"
    + "E4 1,E4 1,E4 1,E4 .5,F4 .5,G4 3,F4 .5,E4 .5,D4 1,D4 1,D4 1,D4 .5,E4 .5,F4 3,E4 .5,D4 .5,"
    + "C4 1,C5 2,A4 1,G4 1.5,F4 .5,E4 1,F4 1,E4 2,D4 2,C4 4,- 4";
  function parse(str) {
    var S = { C: 0, D: 2, E: 4, F: 5, G: 7, A: 9, B: 11 };
    return str.split(",").map(function (x) {
      var p = x.trim().split(" "), m = /^([A-G])(s?)(\d)$/.exec(p[0]);
      return [m ? 12 * (parseInt(m[3], 10) + 1) + S[m[1]] + (m[2] ? 1 : 0) : null, parseFloat(p[1])];
    });
  }
  function music(M) {
    var AC = window.AudioContext || window.webkitAudioContext; if (!AC) return;
    /* 兩首輪流循環：〈平安夜〉（1818）、〈普世歡騰〉（1839），皆為公版 */
    var SONGS = [[[SN_MEL, 0.09], [SN_BASS, 0.035]], [[JW_MEL, 0.095]]].map(function (song) {
      var ev = [], len = 0;
      song.forEach(function (tr) {
        var t = 0;
        parse(tr[0]).forEach(function (n) { if (n[0] !== null) ev.push([t, n[0], n[1], tr[1]]); t += n[1]; });
        len = Math.max(len, t);
      });
      ev.sort(function (x, y) { return x[0] - y[0]; });
      return { ev: ev, len: len };
    });
    var cur = 0, ei = 0, base = 0;
    var ctx = null, out = null, timer = null, on = false, beat = 60 / 76;
    function tone(midi, t, d, vol) {
      var f = 440 * Math.pow(2, (midi - 69) / 12), g = ctx.createGain(), o = ctx.createOscillator(), o2 = ctx.createOscillator(), g2 = ctx.createGain();
      o.type = "sine"; o.frequency.value = f; o2.type = "sine"; o2.frequency.value = f * 2; g2.gain.value = 0.08;
      var len = Math.max(1.2, d * beat * 1.3);
      g.gain.setValueAtTime(0.0001, t); g.gain.exponentialRampToValueAtTime(vol, t + 0.04); g.gain.exponentialRampToValueAtTime(0.0001, t + len);
      o.connect(g); o2.connect(g2); g2.connect(g); g.connect(out);
      o.start(t); o2.start(t); o.stop(t + len + 0.1); o2.stop(t + len + 0.1);
    }
    function schedule() {
      for (;;) {
        var S = SONGS[cur];
        if (ei >= S.ev.length) {
          if (base + S.len * beat > ctx.currentTime + 0.8) return;
          base += S.len * beat; cur = (cur + 1) % SONGS.length; ei = 0; continue;
        }
        var e = S.ev[ei], t = base + e[0] * beat;
        if (t > ctx.currentTime + 0.8) return;
        tone(e[1], t, e[2], e[3]); ei++;
      }
    }
    var btn = document.createElement("button");
    btn.type = "button"; btn.className = "xmas-music"; btn.setAttribute("aria-pressed", "false");
    function label() { btn.innerHTML = (on ? "♪ 暫停" : "♪ 播放") + M.label; btn.setAttribute("aria-pressed", on ? "true" : "false"); }
    function setOn(v) {
      if (v === on) return;
      if (!ctx) {
        /* iPhone：設為播放型音訊，靜音鍵開著也能出聲（Safari 16.4 以上） */
        try { if (navigator.audioSession) navigator.audioSession.type = "playback"; } catch (e) {}
        ctx = new AC(); out = ctx.createBiquadFilter(); out.type = "lowpass"; out.frequency.value = 2200; out.connect(ctx.destination);
        /* 在使用者手勢中播一段無聲緩衝，iOS 才會解鎖音訊 */
        try { var bs = ctx.createBufferSource(); bs.buffer = ctx.createBuffer(1, 1, 22050); bs.connect(ctx.destination); bs.start(0); } catch (e) {}
      }
      on = v;
      if (on) { ctx.resume(); cur = 0; ei = 0; base = ctx.currentTime + 0.15; schedule(); timer = setInterval(schedule, 250); }
      else { clearInterval(timer); ctx.suspend(); }
      label();
    }
    var KEY = "xmas-music-off", off = false, EVTS_OFF = function () {};
    try { off = localStorage.getItem(KEY) === "1"; } catch (e) {}
    btn.addEventListener("click", function (ev) {
      ev.stopPropagation(); setOn(!on);
      if (on) EVTS_OFF();
      try { if (on) localStorage.removeItem(KEY); else localStorage.setItem(KEY, "1"); } catch (e) {}
    });
    label(); document.body.appendChild(btn);
    document.addEventListener("visibilitychange", function () { if (on && ctx && document.visibilityState === "visible") ctx.resume(); });
    /* 瀏覽器不允許網頁一打開就出聲，所以在訪客第一次點擊或按鍵時自動開始；按過暫停的人不再自動播放 */
    if (!off) {
      /* 手機只認 touchend／click 為可出聲的手勢，所以不用 pointerdown */
      var EVTS = ["touchend", "click", "keydown"];
      var go = function (ev) {
        if (ev && ev.target && btn.contains(ev.target)) return; /* 直接按音樂按鈕時交給按鈕處理 */
        setOn(true);
        if (ctx && ctx.state === "running") EVTS.forEach(function (t) { document.removeEventListener(t, go, true); });
        else if (ctx) ctx.resume();
      };
      EVTS.forEach(function (t) { document.addEventListener(t, go, true); });
      EVTS_OFF = function () { EVTS.forEach(function (t) { document.removeEventListener(t, go, true); }); };
      try { var probe = new AC(); if (probe.state === "running") { probe.close(); go(); } else probe.close(); } catch (e) {}
    }
  }
  document.addEventListener("DOMContentLoaded", function () {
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
