/* Settings: the caller's own language, timezone, date format and currency label. */
(function () {
  "use strict";

  function token() {
    var match = document.cookie.match(/(?:^|;\s*)dahema_csrf=([^;]+)/);
    return match ? decodeURIComponent(match[1]) : "";
  }
  function headers(extra) {
    var result = extra || {};
    if (token()) result["X-CSRF-Token"] = token();
    return result;
  }
  function alertBox(message, ok) {
    var box = document.getElementById("settings-alert");
    if (!box) return;
    box.textContent = message;
    box.classList.toggle("hidden", !message);
    box.style.borderColor = ok ? "rgba(80, 200, 140, .5)" : "";
  }

  function load() {
    fetch("/api/v1/me/preferences", { headers: headers({}), credentials: "same-origin", cache: "no-store" })
      .then(function (response) { return response.ok ? response.json() : null; })
      .then(function (prefs) {
        if (!prefs) return;
        document.getElementById("language").value = prefs.language || "en";
        document.getElementById("timezone").value = prefs.timezone || "UTC";
        document.getElementById("date_format").value = prefs.date_format || "YYYY-MM-DD";
        document.getElementById("currency").value = prefs.currency || "";
      });
  }

  function save(event) {
    event.preventDefault();
    var button = document.getElementById("settings-save");
    button.disabled = true;
    fetch("/api/v1/me/preferences", {
      method: "PUT",
      headers: headers({ "Content-Type": "application/json" }),
      credentials: "same-origin",
      body: JSON.stringify({
        language: document.getElementById("language").value,
        timezone: document.getElementById("timezone").value || "UTC",
        date_format: document.getElementById("date_format").value,
        currency: document.getElementById("currency").value
      })
    })
      .then(function (response) {
        return response.json().then(function (body) {
          if (!response.ok) {
            var detail = body.error ? body.error.message : (body.detail || "failed");
            throw new Error(typeof detail === "object" ? JSON.stringify(detail) : detail);
          }
          return body;
        });
      })
      .then(function () {
        button.disabled = false;
        alertBox("Saved.", true);
        if (window.DAHEMA_SET_LANG) window.DAHEMA_SET_LANG(document.getElementById("language").value);
      })
      .catch(function (error) {
        button.disabled = false;
        alertBox(error.message || "The settings could not be saved.");
      });
  }

  function init() {
    if (!token()) { window.location.replace("/login"); return; }
    document.getElementById("settings-form").addEventListener("submit", save);
    fetch("/api/v1/auth/me", { headers: headers({}), credentials: "same-origin", cache: "no-store" })
      .then(function (response) { return response.ok ? response.json() : null; })
      .then(function (principal) {
        var who = document.getElementById("who");
        if (who && principal) who.textContent = principal.email + " · " + principal.role;
      });
    load();
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();
