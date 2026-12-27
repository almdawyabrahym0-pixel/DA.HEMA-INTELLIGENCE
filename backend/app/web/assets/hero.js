/* ==========================================================================
   Hero video modal.
   The play button opens a dialog holding one <video>. The source is left
   empty on purpose: a single data-video-src attribute is the one place to put
   the recording when it exists. Until then the dialog says so plainly.
   Nothing is fetched until the button is pressed.
   ========================================================================== */
(function () {
  "use strict";

  var VIDEO_SRC_MP4 = "/assets/walkthrough-ar-720.mp4?v=1";
  var VIDEO_SRC_WEBM = ""; /* one source only: every current browser plays H.264 */
  var POSTER_SRC = "/assets/walkthrough-poster.jpg?v=1";

  var modal = document.getElementById("video-modal");
  var openers = [].slice.call(document.querySelectorAll("[data-video-open]"));
  if (!modal || !openers.length) return;

  /* The dictionary the page already loads, so the failure text is not the one
     English sentence left on an Arabic screen (visitor round 2, item 2). */
  function word(key, fallback) {
    try {
      var dict = window.DAHEMA_I18N || {};
      var lang = (window.DAHEMA_LANG && window.DAHEMA_LANG()) || document.documentElement.lang || "ar";
      var table = dict[lang] || {};
      if (Object.prototype.hasOwnProperty.call(table, key) && typeof table[key] === "string") return table[key];
      var english = dict.en || {};
      if (Object.prototype.hasOwnProperty.call(english, key) && typeof english[key] === "string") return english[key];
    } catch (error) {
      /* no dictionary: the English sentence below is the last resort */
    }
    return fallback;
  }

  var stage = modal.querySelector("[data-video-stage]");
  var placeholder = modal.querySelector("[data-video-placeholder]");
  var title = modal.querySelector("[data-video-title]");
  var closeBtn = modal.querySelector("[data-video-close]");
  var video = null;
  var lastFocus = null;

  function build() {
    if (video || !VIDEO_SRC_MP4) return;
    video = document.createElement("video");
    video.controls = true;
    video.playsInline = true;
    video.preload = "none";
    video.setAttribute("controlsList", "nodownload");
    if (POSTER_SRC) video.poster = POSTER_SRC;
    if (VIDEO_SRC_WEBM) {
      var webm = document.createElement("source");
      webm.src = VIDEO_SRC_WEBM;
      webm.type = "video/webm";
      video.appendChild(webm);
    }
    var mp4 = document.createElement("source");
    mp4.src = VIDEO_SRC_MP4;
    mp4.type = "video/mp4";
    video.appendChild(mp4);
    video.addEventListener("error", function () {
      if (!placeholder) return;
      placeholder.hidden = false;
      placeholder.textContent = "";
      var head = document.createElement("strong");
      head.textContent = word("hero.video.title", "Product walkthrough");
      var body = document.createElement("span");
      body.textContent = word("hero.video.error", "The video could not load in this browser. ") + " ";
      var link = document.createElement("a");
      link.href = VIDEO_SRC_MP4;
      link.textContent = word("hero.video.open", "Open the recording directly");
      body.appendChild(link);
      placeholder.appendChild(head);
      placeholder.appendChild(body);
    });
    stage.appendChild(video);
    if (placeholder) placeholder.hidden = true;
  }

  function open() {
    lastFocus = document.activeElement;
    build();
    if (typeof modal.showModal === "function") {
      modal.showModal();
    } else {
      modal.setAttribute("open", "");
    }
    if (video) {
      /* the click is the load trigger: nothing is fetched before this point */
      try {
        video.load();
        var p = video.play();
        if (p && p.catch) p.catch(function () {});
      } catch (e) {}
    } else if (closeBtn) {
      closeBtn.focus();
    }
  }

  function close() {
    if (video) {
      try {
        video.pause();
        video.currentTime = 0;
      } catch (e) {}
    }
    if (typeof modal.close === "function" && modal.open) {
      modal.close();
    } else {
      modal.removeAttribute("open");
    }
    if (lastFocus && lastFocus.focus) lastFocus.focus();
  }

  openers.forEach(function (btn) {
    btn.addEventListener("click", function (ev) {
      ev.preventDefault();
      open();
    });
  });

  if (closeBtn) closeBtn.addEventListener("click", close);

  modal.addEventListener("click", function (ev) {
    if (ev.target === modal) close();
  });

  modal.addEventListener("cancel", function (ev) {
    ev.preventDefault();
    close();
  });

  modal.addEventListener("close", function () {
    if (video) {
      try {
        video.pause();
      } catch (e) {}
    }
  });

  /* the dock belongs to the first screen: hide it once the hero is behind you */
  var dock = document.querySelector(".hero-dock");
  var hero = document.getElementById("top");
  if (dock && hero) {
    var dockQueued = false;
    function syncDock() {
      dockQueued = false;
      var past = window.pageYOffset > hero.offsetHeight * 0.72;
      dock.classList.toggle("is-hidden", past);
    }
    window.addEventListener("scroll", function () {
      if (dockQueued) return;
      dockQueued = true;
      window.requestAnimationFrame(syncDock);
    }, { passive: true });
    window.addEventListener("resize", syncDock);
    syncDock();
  }

  if (title) title.textContent = title.getAttribute("data-label") || title.textContent;
})();
