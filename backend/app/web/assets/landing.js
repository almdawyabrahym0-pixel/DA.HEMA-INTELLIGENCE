/* ==========================================================================
   DA.HEMA Intelligence — landing page motion
   Plain JavaScript, no library. Loaded by index.html only.

   Three behaviours, all of them slow and tied to the reader's scroll:
     1. sections fade and rise the first time they enter the viewport;
     2. the hero's product frame scales and straightens over the first screen;
     3. the oversized background word drifts at a fraction of the content's
        speed, and the numbers count up once.

   With prefers-reduced-motion, or with JavaScript off, nothing is hidden and
   nothing moves: the page is a static document.
   ========================================================================== */
(function () {
  "use strict";

  window.__DAHEMA_LANDING = true;

  var doc = document;
  var root = doc.documentElement;
  var reduceQuery =
    window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)");
  var reduce = !!(reduceQuery && reduceQuery.matches);
  var motion = root.classList.contains("motion") && !reduce && "IntersectionObserver" in window;

  function pad2(n) {
    return n < 10 ? "0" + n : String(n);
  }

  /* ---------- numbers that count up once ---------- */
  function countUp(el) {
    var target = parseInt(el.getAttribute("data-count"), 10);
    if (!target) return;
    var duration = 900;
    var start = null;
    function step(now) {
      if (start === null) start = now;
      var p = Math.min(1, (now - start) / duration);
      var eased = 1 - Math.pow(1 - p, 3);
      el.textContent = pad2(Math.round(target * eased));
      if (p < 1) {
        window.requestAnimationFrame(step);
      } else {
        el.textContent = pad2(target);
      }
    }
    el.textContent = pad2(0);
    window.requestAnimationFrame(step);
  }

  function startCounters(scope) {
    if (!motion) return;
    var nodes = scope.hasAttribute("data-count")
      ? [scope]
      : [].slice.call(scope.querySelectorAll("[data-count]"));
    if (!nodes.length) return;
    window.setTimeout(function () {
      nodes.forEach(countUp);
    }, 240);
  }

  /* ---------- reveal on first entry ---------- */
  var revealables = [].slice.call(doc.querySelectorAll("[data-reveal]"));

  function reveal(el) {
    if (el.classList.contains("is-in")) return;
    el.classList.add("is-in");
    startCounters(el);
  }

  if (!motion) {
    revealables.forEach(function (el) {
      el.classList.add("is-in");
    });
  } else {
    var observer = new IntersectionObserver(
      function (entries) {
        entries.forEach(function (entry) {
          if (entry.isIntersecting) {
            reveal(entry.target);
            observer.unobserve(entry.target);
          }
        });
      },
      { rootMargin: "0px 0px -6% 0px", threshold: 0.06 }
    );
    /* The hero is the first screen, so it is revealed on load instead of on an
       intersection. At 1280x720 the action row sits a few pixels under the
       sweep line, so the primary button stayed at opacity 0 on a window where
       the visitor may never scroll (visitor round 2). The stagger still plays
       from each element's own --d delay. */
    [].slice.call(doc.querySelectorAll(".hero [data-reveal]")).forEach(reveal);

    revealables.forEach(function (el) {
      observer.observe(el);
    });

    /* Failsafe. The observer is the only thing that reveals a section, so a
       callback that never arrives would leave that section blank. Sweep
       whatever is in or above the viewport on load and on scroll, and reveal
       the whole page if the observer never reported at all. */
    var sweeping = false;

    function sweep() {
      sweeping = false;
      var limit = window.innerHeight * 0.94;
      revealables.forEach(function (el) {
        if (el.classList.contains("is-in")) return;
        if (el.getBoundingClientRect().top < limit) reveal(el);
      });
    }

    function queueSweep() {
      if (sweeping) return;
      sweeping = true;
      window.requestAnimationFrame(sweep);
    }

    window.addEventListener("scroll", queueSweep, { passive: true });
    window.addEventListener("resize", queueSweep);
    queueSweep();

    window.setTimeout(function () {
      if (doc.querySelector("[data-reveal].is-in")) {
        sweep();
      } else {
        revealables.forEach(reveal);
      }
    }, 2000);
  }

  /* ---------- scroll-linked work ---------- */
  var nav = doc.getElementById("site-nav");
  var dock = doc.getElementById("hero-dock") || doc.querySelector(".hero-dock");
  var hero = doc.querySelector(".hero");
  var frame = doc.querySelector("[data-scroll-frame]");
  var words = [].slice.call(doc.querySelectorAll("[data-parallax]")).map(function (el) {
    return {
      el: el,
      speed: parseFloat(el.getAttribute("data-parallax")) || 0.08,
      section: el.parentElement
    };
  });

  var queued = false;

  function update() {
    queued = false;
    var y = window.pageYOffset || root.scrollTop || 0;

    if (nav) {
      if (y > 6) nav.classList.add("is-stuck");
      else nav.classList.remove("is-stuck");
    }

    /* The floating dock is a second navigation bar over the first screen, and
       it sat on top of the hero's own button row. It comes in once the hero is
       behind the reader, where it is the only navigation on a phone. */
    if (dock) {
      var heroBox = hero || doc.querySelector(".hero");
      var limit = heroBox ? heroBox.offsetHeight - 140 : 420;
      dock.classList.toggle("is-hidden", y < limit);
    }

    if (!motion) return;

    var vh = window.innerHeight || 800;
    var rtl = root.dir === "rtl";

    if (frame) {
      // 0 at the top of the page, 1 once most of one screen has been scrolled:
      // the frame starts tilted back and settles square as it comes up.
      var p = Math.min(1, Math.max(0, y / (vh * 0.85)));
      var eased = 1 - Math.pow(1 - p, 2);
      frame.style.setProperty("--tilt-x", (7 * (1 - eased)).toFixed(2));
      frame.style.setProperty("--tilt-z", (3.4 * (1 - eased) * (rtl ? -1 : 1)).toFixed(2));
      frame.style.setProperty("--tilt-s", (0.945 + 0.055 * eased).toFixed(3));
    }

    var mid = vh / 2;
    words.forEach(function (w) {
      var rect = w.section.getBoundingClientRect();
      var centre = rect.top + rect.height / 2;
      var offset = (centre - mid) * -w.speed;
      // A very tall section must not fling its word off the canvas.
      var limit = Math.min(150, rect.height * 0.18);
      if (offset > limit) offset = limit;
      if (offset < -limit) offset = -limit;
      w.el.style.setProperty("--py", offset.toFixed(1) + "px");
    });
  }

  function onScroll() {
    if (queued) return;
    queued = true;
    window.requestAnimationFrame(update);
  }

  window.addEventListener("scroll", onScroll, { passive: true });
  window.addEventListener("resize", onScroll, { passive: true });
  // Once more when every asset is in: the first call can run before the last
  // fonts and images have settled the hero's height.
  window.addEventListener("load", update);

  // The language switch flips the document direction; the tilt has to follow.
  if (window.MutationObserver) {
    new MutationObserver(update).observe(root, {
      attributes: true,
      attributeFilter: ["dir"]
    });
  }

  if (reduceQuery && reduceQuery.addEventListener) {
    reduceQuery.addEventListener("change", function () {
      // A reader who turns reduced motion on mid-visit gets a still page.
      if (reduceQuery.matches) {
        revealables.forEach(function (el) {
          el.classList.add("is-in");
        });
        if (frame) frame.removeAttribute("style");
      }
    });
  }

  update();
})();

/* The landing preview is a picture of the product, so it follows the language of
   the page: the English composition for English, the Arabic one for Arabic. The
   language switch reloads the page, so this only has to be right on load. */
(function () {
  "use strict";
  function lang() {
    var match = document.cookie.match(/(?:^|;\s*)dahema_lang=([^;]+)/);
    return match && decodeURIComponent(match[1]) === "ar" ? "ar" : "en";
  }
  function apply() {
    var img = document.querySelector("img[data-preview-en]");
    if (!img) return;
    var wanted = lang() === "ar" ? img.getAttribute("data-preview-ar") : img.getAttribute("data-preview-en");
    if (wanted && img.getAttribute("src") !== wanted) img.setAttribute("src", wanted);
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", apply);
  else apply();
})();

/* The phone menu (27 Dec 2026). The header used to hide its four links below
   900px and offer nothing in their place, so a visitor on a phone had no way to
   reach Pricing or the product sections except by scrolling. One button opens a
   panel; Escape, a click outside, or following a link closes it. */
(function () {
  "use strict";
  var toggle = document.getElementById("nav-toggle");
  var panel = document.getElementById("nav-panel");
  if (!toggle || !panel) return;

  function word(key, fallback) {
    var dict = window.DAHEMA_I18N || {};
    var match = document.cookie.match(/(?:^|;\s*)dahema_lang=([^;]+)/);
    var lang = match && decodeURIComponent(match[1]) === "ar" ? "ar" : "en";
    var table = dict[lang] || {};
    if (typeof table[key] === "string") return table[key];
    return fallback;
  }

  function setOpen(open) {
    panel.hidden = !open;
    toggle.setAttribute("aria-expanded", open ? "true" : "false");
    toggle.setAttribute("aria-label", word(open ? "nav.menu.close" : "nav.menu", open ? "Close the menu" : "Open the menu"));
  }

  toggle.addEventListener("click", function () {
    setOpen(panel.hidden);
  });

  panel.addEventListener("click", function (event) {
    if (event.target && event.target.tagName === "A") setOpen(false);
  });

  document.addEventListener("keydown", function (event) {
    if (event.key === "Escape" && !panel.hidden) {
      setOpen(false);
      toggle.focus();
    }
  });

  document.addEventListener("click", function (event) {
    if (panel.hidden) return;
    if (panel.contains(event.target) || toggle.contains(event.target)) return;
    setOpen(false);
  });

  setOpen(false);
})();
