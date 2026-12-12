/* MAKRON — small enhancements for the server-rendered pages.
   Every page works without this file; it adds the theme switch, the full-screen
   menu, scroll effects and the home page hero. */
(function () {
  "use strict";
  var root = document.documentElement;
  var reduceMotion = matchMedia("(prefers-reduced-motion: reduce)").matches;

  /* ---------- Colour theme ---------- */
  function applyTheme(theme) {
    root.dataset.theme = theme;
    var meta = document.querySelector('meta[name="theme-color"]');
    if (meta) meta.setAttribute("content", theme === "dark" ? "#101827" : "#F8F3E8");
    document.querySelectorAll("[data-theme-toggle]").forEach(function (b) { b.textContent = theme === "dark" ? "☀" : "☾"; });
  }
  applyTheme(root.dataset.theme === "dark" ? "dark" : "light");
  document.addEventListener("click", function (e) {
    var btn = e.target.closest("[data-theme-toggle]");
    if (!btn) return;
    var next = root.dataset.theme === "dark" ? "light" : "dark";
    try { localStorage.setItem("makron-theme", next); } catch (err) { /* private mode */ }
    applyTheme(next);
  });

  /* ---------- Full-screen menu ---------- */
  var nav = document.querySelector("[data-nav]");
  var menu = document.querySelector("[data-menu]");
  var burger = document.querySelector("[data-burger]");
  function setMenu(open) {
    if (!nav || !menu || !burger) return;
    nav.classList.toggle("open", open);
    menu.classList.toggle("on", open);
    menu.inert = !open;
    burger.setAttribute("aria-expanded", open ? "true" : "false");
    document.body.style.overflow = open ? "hidden" : "";
  }
  if (burger) burger.addEventListener("click", function () { setMenu(!nav.classList.contains("open")); });
  document.addEventListener("keydown", function (e) { if (e.key === "Escape") setMenu(false); });

  /* ---------- Scroll progress line and transparent home bar ---------- */
  function onScroll() {
    var max = root.scrollHeight - innerHeight;
    root.style.setProperty("--progress", String(max > 0 ? scrollY / max : 0));
    root.classList.toggle("scrolled", scrollY > 40);
  }
  addEventListener("scroll", onScroll, { passive: true });
  onScroll();

  /* ---------- Reveal on scroll ---------- */
  if ("IntersectionObserver" in window && !reduceMotion) {
    root.classList.add("anim");
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (entry) {
        if (entry.isIntersecting) { entry.target.dataset.reveal = "in"; io.unobserve(entry.target); }
      });
    }, { rootMargin: "0px 0px -8% 0px" });
    document.querySelectorAll('[data-reveal=""]').forEach(function (el) { io.observe(el); });
  }

  /* ---------- Flash messages fade after a while ---------- */
  document.querySelectorAll("[data-toast]").forEach(function (t) {
    setTimeout(function () { t.remove(); }, 6000);
  });

  /* ---------- Home hero ---------- */
  var typer = document.querySelector("[data-typewriter]");
  var timer = null;
  function typeText(text, delay) {
    if (!typer) return;
    clearTimeout(timer);
    typer.setAttribute("aria-label", text);  /* screen readers get the whole sentence at once */
    if (reduceMotion) { typer.textContent = text; return; }
    var chars = Array.from(text), i = 0;
    var shown = document.createTextNode("");
    var caret = document.createElement("span");
    caret.className = "x-caret";
    caret.setAttribute("aria-hidden", "true");
    typer.textContent = "";
    typer.append(shown, caret);
    function step() {
      i += 1;
      shown.nodeValue = chars.slice(0, i).join("");
      if (i < chars.length) timer = setTimeout(step, 38); else caret.remove();
    }
    timer = setTimeout(step, delay);
  }
  if (typer) typeText(typer.textContent.trim(), 600);

  var go = document.querySelector("[data-pill-go]");
  document.querySelectorAll("[data-pill-text]").forEach(function (pill) {
    pill.addEventListener("click", function () {
      typeText(pill.dataset.pillText, 120);
      if (go) { go.href = pill.dataset.pillUrl; go.hidden = false; }
    });
  });

  var copy = document.querySelector("[data-copy]");
  if (copy && navigator.clipboard) {
    copy.addEventListener("click", function (e) {
      e.preventDefault();
      navigator.clipboard.writeText(copy.dataset.copy).then(function () {
        var label = copy.querySelector("[data-copy-label]");
        var before = label.textContent;
        label.textContent = copy.dataset.copiedLabel;
        setTimeout(function () { label.textContent = before; }, 2000);
      }, function () { location.href = copy.href; });
    });
  }

  /* Hero video: scrubbed by sideways pointer movement; plays on touch screens. */
  var video = document.querySelector("[data-scrub]");
  if (video) {
    var touch = matchMedia("(pointer: coarse)").matches;
    if (reduceMotion) {
      /* Leave the first frame still. */
    } else if (touch) {
      video.loop = true;
      video.play().catch(function () {});
    } else {
      var prev = null, target = 0, last = 0, seeking = false;
      addEventListener("pointermove", function (e) {
        var x = e.clientX;
        if (!isFinite(video.duration) || video.duration <= 0 || prev === null) { prev = x; return; }
        var delta = x - prev; prev = x;
        if (!delta) return;
        target = Math.max(0, Math.min(video.duration, target + (delta / innerWidth) * 0.8 * video.duration));
        if (!seeking) { seeking = true; last = target; video.currentTime = target; }
      }, { passive: true });
      video.addEventListener("seeked", function () {
        if (Math.abs(last - target) > 0.001) { last = target; video.currentTime = target; } else seeking = false;
      });
    }
  }
})();
