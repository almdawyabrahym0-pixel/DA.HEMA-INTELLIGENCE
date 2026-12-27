/* Applies the saved language to the three pages that do not load the full
   shell (alerts, invite, setup). app.js does this for every other page; without
   it those pages stayed LTR in Arabic and their static strings stayed English
   even though the dictionary had the translations. */
(function () {
  "use strict";

  /* The cookie is the only copy: it is what the server receives, so a page
     can never disagree with the sentences the server writes (BUG-QA-003). */
  function lang() {
    var match = document.cookie.match(/(?:^|;\s*)dahema_lang=([^;]+)/);
    var saved = match ? decodeURIComponent(match[1]) : "";
    return saved === "ar" ? "ar" : "en";
  }

  function translate() {
    var current = lang();
    document.documentElement.lang = current;
    document.documentElement.dir = current === "ar" ? "rtl" : "ltr";
    var dict = window.DAHEMA_I18N || { en: {}, ar: {} };
    var table = dict[current] || dict.en || {};
    var fallback = dict.en || {};
    var nodes = document.querySelectorAll("[data-i18n]");
    for (var i = 0; i < nodes.length; i += 1) {
      var key = nodes[i].getAttribute("data-i18n");
      if (!key) continue;
      var value = Object.prototype.hasOwnProperty.call(table, key) ? table[key] : fallback[key];
      if (typeof value === "string") nodes[i].textContent = value;
    }
    /* The same three attribute carriers app.js already translates. Sign-in,
       sign-up and reset do not load app.js, so the email placeholder stayed
       "Your work email" on the Arabic page (visitor round 2, item 2). */
    var word = function (key) {
      if (!key) return null;
      var value = Object.prototype.hasOwnProperty.call(table, key) ? table[key] : fallback[key];
      return typeof value === "string" ? value : null;
    };
    var holders = document.querySelectorAll("[data-i18n-placeholder]");
    for (var j = 0; j < holders.length; j += 1) {
      var pvalue = word(holders[j].getAttribute("data-i18n-placeholder"));
      if (pvalue) holders[j].setAttribute("placeholder", pvalue);
    }
    var named = document.querySelectorAll("[data-i18n-aria-label]");
    for (var n = 0; n < named.length; n += 1) {
      var avalue = word(named[n].getAttribute("data-i18n-aria-label"));
      if (avalue) named[n].setAttribute("aria-label", avalue);
    }
    var titled = document.querySelectorAll("[data-i18n-title]");
    for (var q = 0; q < titled.length; q += 1) {
      var tvalue = word(titled[q].getAttribute("data-i18n-title"));
      if (tvalue) titled[q].setAttribute("title", tvalue);
    }
    var button = document.getElementById("lang");
    if (button) button.textContent = current === "ar" ? "English" : "العربية";
  }

  /* The language button on the three pages that do not load app.js had no
     click handler at all: the page it was on stayed English while Settings
     saved the choice (sweep item 4). One switch, the same behaviour as
     everywhere else: set the cookie, save the preference, start the page
     again so the panels are built in the chosen language. */
  function toggle() {
    var next = lang() === "ar" ? "en" : "ar";
    document.cookie = "dahema_lang=" + next + "; path=/; max-age=31536000; samesite=lax";
    translate();
    save(next).then(function () { window.location.reload(); }, function () { window.location.reload(); });
  }

  function save(next) {
    var match = document.cookie.match(/(?:^|;\s*)dahema_csrf=([^;]+)/);
    if (!match) return Promise.resolve(null);
    var csrf = decodeURIComponent(match[1]);
    return fetch("/api/v1/me/preferences", {
      headers: { Accept: "application/json" },
      credentials: "same-origin",
      cache: "no-store"
    })
      .then(function (response) { return response.ok ? response.json() : null; })
      .then(function (prefs) {
        if (!prefs) return null;
        return fetch("/api/v1/me/preferences", {
          method: "PUT",
          headers: { "Content-Type": "application/json", "X-CSRF-Token": csrf, Accept: "application/json" },
          credentials: "same-origin",
          body: JSON.stringify({
            language: next,
            timezone: prefs.timezone || "UTC",
            date_format: prefs.date_format || "YYYY-MM-DD",
            currency: prefs.currency || ""
          })
        });
      })
      .catch(function () { return null; });
  }

  window.DAHEMA_APPLY_LANG = translate;
  /* The account's saved language wins over a browser with no cookie: a fresh
     browser used to come back in Arabic while the account said English
     (final review, item 12). */
  function adoptSaved() {
    if (!/(?:^|;\s*)dahema_csrf=/.test(document.cookie)) return;
    fetch("/api/v1/me/preferences", { headers: { Accept: "application/json" }, credentials: "same-origin", cache: "no-store" })
      .then(function (response) { return response.ok ? response.json() : null; })
      .then(function (prefs) {
        if (!prefs || (prefs.language !== "ar" && prefs.language !== "en")) return;
        if (prefs.language === lang()) return;
        document.cookie = "dahema_lang=" + prefs.language + "; path=/; max-age=31536000; samesite=lax";
        window.location.reload();
      })
      .catch(function () {});
  }

  function start() {
    translate();
    adoptSaved();
    /* Three files can be on the same page and each used to bind this button:
       two handlers flipped the language twice, so the cookie ended where it
       started and the page reloaded in the same language - the switch looked
       dead on /alerts (sweep item 4). Whoever gets here first owns it. */
    if (window.DAHEMA_LANG_WIRED) return;
    var button = document.getElementById("lang");
    if (!button) return;
    window.DAHEMA_LANG_WIRED = true;
    button.addEventListener("click", toggle);
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", start);
  } else {
    start();
  }
})();
