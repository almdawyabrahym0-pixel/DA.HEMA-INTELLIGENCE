/* Self-service sign-up: name, email, password, and straight into the product.

   The page does no validation the server also does; it only gives the person an
   immediate, readable answer. Every refusal comes from the API's own error
   envelope, so the wording is the same as everywhere else in the product. */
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
  function message(body, status) {
    if (body && body.error && body.error.message) return body.error.message;
    if (status === 409) return t("signup.exists");
    return t("signup.error");
  }
  function translate() {
    if (window.DAHEMA_APPLY_LANG) window.DAHEMA_APPLY_LANG();
  }

  document.addEventListener("DOMContentLoaded", function () {
    translate();

    /* The language switch is wired once, in lang.js: a second handler here
       flipped the cookie back on the same click (final review, item 1). */

    var form = document.getElementById("signup-form");
    if (!form) return;
    form.addEventListener("submit", function (event) {
      event.preventDefault();
      var name = document.getElementById("full-name").value.trim();
      var email = document.getElementById("email").value.trim();
      var password = document.getElementById("password").value;
      var claimField = document.getElementById("claim-token");
      var claimToken = claimField ? claimField.value.trim() : "";
      var button = document.getElementById("submit");
      if (window.DAHEMA_UI) window.DAHEMA_UI.alert("error", "");
      if (!name || !email) {
        if (window.DAHEMA_UI) window.DAHEMA_UI.alert("error", t("signup.needFields"), "error");
        return;
      }
      /* The server refuses a bad address too, but a person reading the page
         should be told before the round trip, in their own language
         (launch check, item 4). */
      if (!/^[^@\s]+@[^@\s.]+(\.[^@\s.]+)+$/.test(email)) {
        if (window.DAHEMA_UI) window.DAHEMA_UI.alert("error", t("signup.badEmail"), "error");
        return;
      }
      if (password.length < 10) {
        if (window.DAHEMA_UI) window.DAHEMA_UI.alert("error", t("signup.short"), "error");
        return;
      }
      button.disabled = true;
      fetch("/api/v1/auth/signup", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(
          claimToken
            ? { full_name: name, email: email, password: password, claim_token: claimToken }
            : { full_name: name, email: email, password: password }
        )
      })
        .then(function (response) {
          return response.json().then(function (body) {
            return { status: response.status, body: body };
          });
        })
        .then(function (result) {
          if (result.status === 201) {
            window.location.assign("/app");
            return;
          }
          if (window.DAHEMA_UI) {
            window.DAHEMA_UI.alert("error", message(result.body, result.status), "error");
          }
          button.disabled = false;
        })
        .catch(function () {
          if (window.DAHEMA_UI) window.DAHEMA_UI.alert("error", t("signup.error"), "error");
          button.disabled = false;
        });
    });
  });
})();
