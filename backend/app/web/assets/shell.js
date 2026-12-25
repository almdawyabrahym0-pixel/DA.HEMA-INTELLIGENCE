/* The signed-in shell's own wiring, for pages that are not the overview.

   app.js owns the shell on /app; every other page gets this, so the identity,
   the language switch and sign out behave identically everywhere. It reads the
   same endpoints app.js reads and never decides anything itself. */
(function () {
  "use strict";

  if (window.DAHEMA_PAGE === "app") return; // app.js already owns this page

  function lang() {
    var saved = localStorage.getItem("dahema_lang");
    if (!saved) {
      var match = document.cookie.match(/(?:^|;\s*)dahema_lang=([^;]+)/);
      saved = match ? decodeURIComponent(match[1]) : "";
    }
    return saved === "ar" ? "ar" : "en";
  }

  function applyLanguage() {
    if (window.DAHEMA_APPLY_LANG) window.DAHEMA_APPLY_LANG();
    var button = document.getElementById("lang");
    if (button) button.textContent = lang() === "ar" ? "English" : "العربية";
  }

  function wireLanguage() {
    var button = document.getElementById("lang");
    if (!button) return;
    button.addEventListener("click", function () {
      var next = lang() === "ar" ? "en" : "ar";
      localStorage.setItem("dahema_lang", next);
      document.cookie = "dahema_lang=" + next + "; path=/; max-age=31536000; samesite=lax";
      applyLanguage();
      // Page scripts read the dictionary when they render, so re-render them.
      window.location.reload();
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
        if (role) role.textContent = body.role || "-";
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
    wireSignOut();
  });
})();
