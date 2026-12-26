/* Alerts: sweep the KPIs and list what measured at a level someone set. */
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
    var match = document.cookie.match(/(?:^|;\s*)dahema_csrf=([^;]+)/);
    return match ? decodeURIComponent(match[1]) : "";
  }
  function headers(extra) {
    var result = extra || {};
    if (token()) result["X-CSRF-Token"] = token();
    return result;
  }
  function node(tag, cls, text) {
    var element = document.createElement(tag);
    if (cls) element.className = cls;
    if (text !== undefined && text !== null) element.textContent = String(text);
    return element;
  }
  function alertBox(message, kind) {
    if (window.DAHEMA_UI && window.DAHEMA_UI.toast && (kind === "ok" || kind === "good")) window.DAHEMA_UI.toast(message, "ok");
    var box = document.getElementById("alerts-alert");
    if (!box) return;
    box.textContent = message;
    box.className = "alert " + (kind === "ok" ? "ok" : kind === "info" ? "info" : "error");
  }
  /* Latin digits everywhere. The Arabic page used to print ٩٦٤ and ٤٬٠٠٠ in a
     table of otherwise Latin numbers, which read as two different numbers
     beside each other (sweep item 9). */
  function number(value) {
    if (value === null || value === undefined || value === "") return "—";
    return Number(value).toLocaleString("en-US", { maximumFractionDigits: 2 });
  }

  /* A level and a state are words a person reads, so they follow the page's
     language instead of showing the code the API stores (sweep item 9). */
  function word(prefix, value) {
    var key = prefix + "." + value;
    var table = dict()[lang()] || {};
    if (Object.prototype.hasOwnProperty.call(table, key)) return table[key];
    return value;
  }

  function loadEvents() {
    var select = document.getElementById("state");
    var state = select && select.value ? "?state=" + encodeURIComponent(select.value) : "";
    return fetch("/api/v1/alerts/events" + state, {
      headers: headers({}),
      credentials: "same-origin",
      cache: "no-store"
    })
      .then(function (response) { return response.ok ? response.json() : []; })
      .then(function (events) {
        var body = document.getElementById("alerts-body");
        var empty = document.getElementById("alerts-empty");
        if (!body) return;
        body.textContent = "";
        if (!events.length) {
          if (empty) empty.classList.remove("hidden");
          return;
        }
        if (empty) empty.classList.add("hidden");
        events.forEach(function (event) {
          var row = node("tr");
          row.appendChild(node("td", null, event.kpi_name));
          row.appendChild(node("td", null, word("alerts.level", event.level)));
          row.appendChild(node("td", "mono", number(event.observed_value)));
          row.appendChild(node("td", "mono", number(event.target)));
          row.appendChild(node("td", null, word("alerts.state", event.state)));
          row.appendChild(node("td", "mono", window.DAHEMA_DATE.format(event.created_at)));
          var actions = node("td", "row-actions");
          if (event.state === "open") {
            var acknowledge = node("button", "btn btn-ghost", t("alerts.acknowledge"));
            acknowledge.type = "button";
            acknowledge.addEventListener("click", function () {
              fetch("/api/v1/alerts/events/" + event.id + "/acknowledge", {
                method: "POST",
                headers: headers({ "Content-Type": "application/json" }),
                credentials: "same-origin",
                body: "{}"
              })
                .then(function () { loadEvents(); })
                .catch(function () {});
            });
            actions.appendChild(acknowledge);
          }
          row.appendChild(actions);
          body.appendChild(row);
        });
      });
  }

  function sweep() {
    fetch("/api/v1/alerts/sweep", {
      method: "POST",
      headers: headers({ "Content-Type": "application/json" }),
      credentials: "same-origin",
      body: "{}"
    })
      .then(function (response) { return response.json(); })
      .then(function (result) {
        var message = t("alerts.swept").replace("%s", result.checked).replace("%s", result.raised.length);
        alertBox(message, result.raised.length ? "ok" : "info");
        var summary = document.getElementById("alerts-summary");
        if (summary) {
          /* Latin digits and translated words, like the table beside it
             (sweep item 9): the line used to read "KPI: critical (964 vs 1000)". */
          summary.textContent = result.raised
            .map(function (item) {
              return item.kpi + ": " + word("alerts.level", item.level) +
                " (" + number(item.observed_value) + " / " + number(item.target) + ")";
            })
            .join(" · ");
        }
        return loadEvents();
      })
      .catch(function (error) { alertBox(error.message, "error"); });
  }

  function init() {
    var button = document.getElementById("sweep");
    if (button) button.addEventListener("click", sweep);
    var select = document.getElementById("state");
    if (select) select.addEventListener("change", loadEvents);
    loadEvents();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
