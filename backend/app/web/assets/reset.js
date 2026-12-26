/* Password reset: ask for a link, or set a new password from one.

   Two panels, one page. The confirm panel is only shown when the URL carries a
   token, so the same page serves the "forgot" step and the "set a new one" step
   without a second route. Nothing here decides anything: the server refuses an
   unknown, used or expired token, and the page only shows what came back. */
(function () {
  "use strict";

  function dict() { return window.DAHEMA_I18N || { en: {}, ar: {} }; }
  function lang() {
    /* One source of truth: the cookie (see app.js). A stored copy in
       localStorage made a page paint English labels inside an Arabic shell
       whenever the two disagreed (BUG-QA-008). */
    if (window.DAHEMA_LANG) return window.DAHEMA_LANG();
    var match = document.cookie.match(/(?:^|;\s*)dahema_lang=([^;]+)/);
    var saved = match ? decodeURIComponent(match[1]) : "";
    return saved === "ar" ? "ar" : "en";
  }
  function t(key) {
    var table = dict()[lang()] || {};
    if (Object.prototype.hasOwnProperty.call(table, key)) return table[key];
    var fallback = dict().en || {};
    return Object.prototype.hasOwnProperty.call(fallback, key) ? fallback[key] : key;
  }
  function token() {
    var match = location.search.match(/[?&]token=([^&]+)/);
    return match ? decodeURIComponent(match[1]) : "";
  }
  function show(id, message) {
    if (window.DAHEMA_UI) window.DAHEMA_UI.alert(id, message, id.indexOf("error") >= 0 ? "error" : "ok");
  }
  function translate() {
    if (window.DAHEMA_APPLY_LANG) window.DAHEMA_APPLY_LANG();
  }
  function toggleLanguage() {
    var next = lang() === "ar" ? "en" : "ar";
    document.cookie = "dahema_lang=" + next + "; path=/; max-age=31536000; samesite=lax";
    translate();
  }

  document.addEventListener("DOMContentLoaded", function () {
    translate();
    var langButton = document.getElementById("lang");
    if (langButton) langButton.addEventListener("click", toggleLanguage);

    var requestPanel = document.getElementById("request-panel");
    var confirmPanel = document.getElementById("confirm-panel");
    var link = token();
    if (link) {
      if (requestPanel) requestPanel.classList.add("hidden");
      if (confirmPanel) confirmPanel.classList.remove("hidden");
    }

    var requestForm = document.getElementById("request-form");

    /* The page asks first whether this installation can send mail at all. With
       no sender there is nothing to wait for, so the form goes away and the
       page says so instead of promising a link that would never arrive. */
    if (requestForm && !link) {
      fetch("/api/v1/auth/password-reset/available")
        .then(function (response) { return response.json(); })
        .then(function (body) {
          if (body && body.mail === false) {
            requestForm.classList.add("hidden");
            var sub = document.getElementById("request-sub");
            if (sub) sub.classList.add("hidden");
            var note = document.getElementById("request-nomail");
            if (note) note.classList.remove("hidden");
          }
        })
        .catch(function () {});
    }

    if (requestForm) {
      requestForm.addEventListener("submit", function (event) {
        event.preventDefault();
        var email = document.getElementById("email").value.trim();
        var button = document.getElementById("request-submit");
        button.disabled = true;
        fetch("/api/v1/auth/password-reset/request", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ email: email })
        })
          .then(function (response) {
            if (response.status === 429) throw new Error(t("login.down"));
            if (response.status >= 400 && response.status !== 202) throw new Error(t("login.down"));
            return response.json().catch(function () { return {}; });
          })
          .then(function (body) {
            if (body && body.mail_sent === false) {
              requestForm.classList.add("hidden");
              var sub = document.getElementById("request-sub");
              if (sub) sub.classList.add("hidden");
              var note = document.getElementById("request-nomail");
              if (note) note.classList.remove("hidden");
              return;
            }
            show("request-ok", t("reset.sent"));
            requestForm.reset();
          })
          .catch(function () { show("request-error", t("login.down")); })
          .then(function () { button.disabled = false; });
      });
    }

    var confirmForm = document.getElementById("confirm-form");
    if (confirmForm) {
      confirmForm.addEventListener("submit", function (event) {
        event.preventDefault();
        var password = document.getElementById("new-password").value;
        var repeat = document.getElementById("repeat-password").value;
        show("confirm-error", "");
        show("confirm-ok", "");
        if (password.length < 10) { show("confirm-error", t("reset.short")); return; }
        if (password !== repeat) { show("confirm-error", t("reset.mismatch")); return; }
        var button = document.getElementById("confirm-submit");
        button.disabled = true;
        fetch("/api/v1/auth/password-reset/confirm", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ token: link, new_password: password })
        })
          .then(function (response) {
            return response.json().then(function (body) { return { status: response.status, body: body }; });
          })
          .then(function (result) {
            if (result.status === 200) {
              show("confirm-ok", t("reset.done"));
              confirmForm.reset();
              return;
            }
            var message = (result.body && result.body.error && result.body.error.message) || t("login.down");
            show("confirm-error", message);
          })
          .catch(function () { show("confirm-error", t("login.down")); })
          .then(function () { button.disabled = false; });
      });
    }
  });
})();
