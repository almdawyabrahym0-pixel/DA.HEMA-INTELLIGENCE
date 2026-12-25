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
    var button = document.getElementById("lang");
    if (button) button.textContent = current === "ar" ? "English" : "العربية";
  }

  window.DAHEMA_APPLY_LANG = translate;
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", translate);
  } else {
    translate();
  }
})();
