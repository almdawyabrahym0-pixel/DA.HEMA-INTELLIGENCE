/* The signed-in shell's own wiring, for pages that are not the overview.

   app.js owns the shell on /app; every other page gets this, so the identity,
   the language switch and sign out behave identically everywhere. It reads the
   same endpoints app.js reads and never decides anything itself. */
(function () {
  "use strict";

  if (window.DAHEMA_PAGE === "app") return; // app.js already owns this page

  function lang() {
    /* One source of truth: the cookie (see app.js). A stored copy in
       localStorage made a page paint English labels inside an Arabic shell
       whenever the two disagreed (BUG-QA-008). */
    if (window.DAHEMA_LANG) return window.DAHEMA_LANG();
    var match = document.cookie.match(/(?:^|;\s*)dahema_lang=([^;]+)/);
    var saved = match ? decodeURIComponent(match[1]) : "";
    return saved === "ar" ? "ar" : "en";
  }

  function applyLanguage() {
    if (window.DAHEMA_APPLY_LANG) window.DAHEMA_APPLY_LANG();
    var button = document.getElementById("lang");
    if (button) button.textContent = lang() === "ar" ? "English" : "العربية";
  }

  function wireLanguage() {
    if (window.DAHEMA_LANG_WIRED) return;
    var button = document.getElementById("lang");
    if (!button) return;
    window.DAHEMA_LANG_WIRED = true;
    button.addEventListener("click", function () {
      var next = lang() === "ar" ? "en" : "ar";
        document.cookie = "dahema_lang=" + next + "; path=/; max-age=31536000; samesite=lax";
      applyLanguage();
      // Page scripts read the dictionary when they render, so re-render them.
      window.location.reload();
    });
  }


  /* The phone menu (review item 9). The sidebar becomes a drawer below 960 px;
     this is what opens and closes it. Everything degrades quietly: if the
     button or the sidebar is not on the page, nothing is wired. */
  function wireDrawer() {
    var sidebar = document.getElementById("sidebar");
    var toggle = document.getElementById("menu-toggle");
    if (!sidebar || !toggle) return;
    var backdrop = document.createElement("div");
    backdrop.className = "drawer-backdrop";
    document.body.appendChild(backdrop);

    function setOpen(open) {
      sidebar.classList.toggle("open", open);
      backdrop.classList.toggle("open", open);
      document.body.classList.toggle("drawer-open", open);
      toggle.setAttribute("aria-expanded", open ? "true" : "false");
      if (open) {
        var first = sidebar.querySelector("nav a");
        if (first) first.focus({ preventScroll: true });
      } else {
        toggle.focus({ preventScroll: true });
      }
    }

    toggle.addEventListener("click", function () {
      setOpen(!sidebar.classList.contains("open"));
    });
    backdrop.addEventListener("click", function () { setOpen(false); });
    var close = document.getElementById("drawer-close");
    if (close) close.addEventListener("click", function () { setOpen(false); });
    Array.prototype.forEach.call(sidebar.querySelectorAll("a"), function (link) {
      link.addEventListener("click", function () { setOpen(false); });
    });
    document.addEventListener("keydown", function (event) {
      if (event.key === "Escape" && sidebar.classList.contains("open")) setOpen(false);
    });
  }

  function wireIdentity() {
    fetch("/api/v1/auth/me", { credentials: "same-origin" })
      .then(function (response) {
        if (response.status === 401) {
          window.location.assign("/login");
          return null;
        }
        return response.json();
      })
      .then(function (body) {
        if (!body) return;
        var email = document.getElementById("who-email");
        var role = document.getElementById("who-role");
        if (email) email.textContent = body.email || "-";
        if (role) {
          // The badge is a word a person reads, so it follows the language.
          var key = "role." + (body.role || "");
          var dict = window.DAHEMA_I18N || { en: {}, ar: {} };
          var match = document.cookie.match(/(?:^|;\s*)dahema_lang=([^;]+)/);
          var current = match && decodeURIComponent(match[1]) === "ar" ? "ar" : "en";
          var table = dict[current] || {};
          role.textContent = table[key] || body.role || "-";
        }
      })
      .catch(function () {
        /* the page still works without the identity chip */
      });
  }

  function wireSignOut() {
    var button = document.getElementById("signout");
    if (!button) return;
    button.addEventListener("click", function () {
      var csrf = document.cookie.match(/(?:^|;\s*)dahema_csrf=([^;]+)/);
      fetch("/api/v1/auth/logout", {
        method: "POST",
        credentials: "same-origin",
        headers: csrf ? { "X-CSRF-Token": decodeURIComponent(csrf[1]) } : {}
      }).then(function () {
        window.location.assign("/login");
      });
    });
  }

  document.addEventListener("DOMContentLoaded", function () {
    applyLanguage();
    wireLanguage();
    wireIdentity();
    wireDrawer();
    wireSignOut();
  });
})();
