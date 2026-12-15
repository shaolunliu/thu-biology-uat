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
  /* 聖誕音樂：訪客按下才播放，用 Web Audio 合成音樂盒音色（公版曲目，無音檔） */
  function music(M) {
    var AC = window.AudioContext || window.webkitAudioContext; if (!AC) return;
    var N = { C5: 72, D5: 74, E5: 76, F5: 77, Fs5: 78, G5: 79, A5: 81, B5: 83, C6: 84, D6: 86, E6: 88 };
    var jb = "E5 1,E5 1,E5 2,E5 1,E5 1,E5 2,E5 1,G5 1,C5 1.5,D5 .5,E5 4,F5 1,F5 1,F5 1.5,F5 .5,F5 1,E5 1,E5 1,E5 .5,E5 .5,E5 1,D5 1,D5 1,E5 1,D5 2,G5 2,"
      + "E5 1,E5 1,E5 2,E5 1,E5 1,E5 2,E5 1,G5 1,C5 1.5,D5 .5,E5 4,F5 1,F5 1,F5 1.5,F5 .5,F5 1,E5 1,E5 1,E5 .5,E5 .5,G5 1,G5 1,F5 1,D5 1,C5 4,- 2";
    var ww = "D5 1,G5 1,G5 .5,A5 .5,G5 .5,Fs5 .5,E5 1,E5 1,E5 1,A5 1,A5 .5,B5 .5,A5 .5,G5 .5,Fs5 1,D5 1,D5 1,B5 1,B5 .5,C6 .5,B5 .5,A5 .5,G5 1,E5 1,D5 .5,D5 .5,E5 1,A5 1,Fs5 1,G5 3,- 2";
    var song = (jb + "," + ww).split(",").map(function (x) { var a = x.trim().split(" "); return [a[0], parseFloat(a[1])]; });
    var ctx = null, timer = null, on = false, idx = 0, t0 = 0, beat = 60 / 132;
    function tone(midi, t, d) {
      var f = 440 * Math.pow(2, (midi - 69) / 12), g = ctx.createGain(), o1 = ctx.createOscillator(), o2 = ctx.createOscillator(), g2 = ctx.createGain();
      o1.type = "sine"; o1.frequency.value = f; o2.type = "sine"; o2.frequency.value = f * 2; g2.gain.value = 0.25;
      g.gain.setValueAtTime(0.0001, t); g.gain.exponentialRampToValueAtTime(0.16, t + 0.01); g.gain.exponentialRampToValueAtTime(0.0001, t + Math.max(0.5, d * 1.6));
      o1.connect(g); o2.connect(g2); g2.connect(g); g.connect(ctx.destination);
      o1.start(t); o2.start(t); o1.stop(t + 2); o2.stop(t + 2);
    }
    function schedule() {
      while (t0 < ctx.currentTime + 0.6) {
        var n = song[idx], d = n[1] * beat;
        if (n[0] !== "-") tone(N[n[0]], t0, d);
        t0 += d; idx = (idx + 1) % song.length;
      }
    }
    var btn = document.createElement("button");
    btn.type = "button"; btn.className = "xmas-music"; btn.setAttribute("aria-pressed", "false");
    function label() { btn.innerHTML = (on ? "⏸ <span class=\"xm-long\">暫停</span>" : "♪ <span class=\"xm-long\">播放</span>") + M.label; btn.setAttribute("aria-pressed", on ? "true" : "false"); }
    btn.addEventListener("click", function () {
      if (!ctx) ctx = new AC();
      on = !on;
      if (on) { ctx.resume(); t0 = ctx.currentTime + 0.1; schedule(); timer = setInterval(schedule, 200); }
      else { clearInterval(timer); ctx.suspend(); }
      label();
    });
    label(); document.body.appendChild(btn);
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
