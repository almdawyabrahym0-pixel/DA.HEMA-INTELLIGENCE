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
  function alertBox(message, kind) {
    if (window.DAHEMA_UI && window.DAHEMA_UI.toast && (kind === "ok" || kind === "good")) window.DAHEMA_UI.toast(message, "ok");
    if (window.DAHEMA_UI) window.DAHEMA_UI.alert("settings-alert", message, kind);
  }

  function t(key) {
    var dict = window.DAHEMA_I18N || { en: {}, ar: {} };
    var match = document.cookie.match(/(?:^|;\s*)dahema_lang=([^;]+)/);
    var current = match && decodeURIComponent(match[1]) === "ar" ? "ar" : "en";
    var table = dict[current] || {};
    return Object.prototype.hasOwnProperty.call(table, key) ? table[key] : key;
  }

  /* The zone list carries an Arabic name and the IANA name; an English page
     shows the IANA name only (final review, item 9). */
  function applyZoneLabels() {
    var select = document.getElementById("timezone");
    if (!select) return;
    /* The page's own direction is the truth here: this runs before the
       preferences arrive, and a stale cookie made an English page show Arabic
       zone names (final review, item 9). */
    var arabic = document.documentElement.lang === "ar";
    Array.prototype.forEach.call(select.options, function (option) {
      var ar = option.getAttribute("data-ar");
      if (!ar) return;
      option.textContent = arabic ? ar + " (" + option.value + ")" : option.value;
    });
  }

  function load() {
    fetch("/api/v1/me/preferences", { headers: headers({}), credentials: "same-origin", cache: "no-store" })
      .then(function (response) { return response.ok ? response.json() : null; })
      .then(function (prefs) {
        if (!prefs) return;
        document.getElementById("language").value = prefs.language || "en";
        applyZoneLabels();
        var zone = document.getElementById("timezone");
        zone.value = prefs.timezone || "UTC";
        if (zone.value !== (prefs.timezone || "UTC")) {
          /* A zone saved before this was a list: keep it, do not overwrite it
             with the first option. */
          var extra = document.createElement("option");
          extra.value = prefs.timezone;
          extra.textContent = prefs.timezone;
          zone.appendChild(extra);
          zone.value = prefs.timezone;
        }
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
        alertBox(t("settings.saved"), "ok");
        if (window.DAHEMA_SET_LANG) window.DAHEMA_SET_LANG(document.getElementById("language").value);
      })
      .catch(function (error) {
        button.disabled = false;
        alertBox(error.message || "The settings could not be saved.", "error");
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
    /* The zone names follow the page's direction as soon as it is known. */
    applyZoneLabels();
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();
