/* Data sources: register a database, test it, and read rows into a dataset. */
(function () {
  "use strict";

  var current = [];

  function dict() { return window.DAHEMA_I18N || { en: {}, ar: {} }; }
  function lang() {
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
  function ask(options) {
    if (window.DAHEMA_UI && window.DAHEMA_UI.confirm) return window.DAHEMA_UI.confirm(options);
    return Promise.resolve(window.confirm(options.title || "Are you sure?"));
  }

  function csrf() {
    var match = document.cookie.match(/(?:^|;\s*)dahema_csrf=([^;]+)/);
    return match ? decodeURIComponent(match[1]) : "";
  }

  function alertBox(message, kind) {
    /* A success is confirmed by a toast, and every message also lands in the
       page's own box: an error there is scrolled into view and toasted by the
       shared helper (sweep items 11, 12, 18). */
    if (window.DAHEMA_UI && window.DAHEMA_UI.toast && (kind === "ok" || kind === "good")) {
      window.DAHEMA_UI.toast(message, "ok");
    }
    if (window.DAHEMA_UI) window.DAHEMA_UI.alert("sources-alert", message, kind);
  }

  function api(path, options) {
    var settings = options || {};
    settings.headers = settings.headers || {};
    if (settings.method && settings.method !== "GET") settings.headers["X-CSRF-Token"] = csrf();
    if (settings.body && !(settings.body instanceof FormData)) {
      settings.headers["Content-Type"] = "application/json";
    }
    settings.credentials = "same-origin";
    return fetch(path, settings).then(function (response) {
      if (response.status === 204) return null;
      return response.json().then(function (payload) {
        if (!response.ok) {
          var detail = payload && payload.error ? payload.error.message : (payload.detail || "The request failed.");
          throw new Error(typeof detail === "object" ? JSON.stringify(detail) : detail);
        }
        return payload;
      });
    });
  }

  /* One date format for the whole app: the one saved in settings. The cell
     used to print 12/26/2026, 5:25:30 PM on a page whose date format was
     DD/MM/YYYY (sweep item 5). */
  function formatWhen(iso) {
    if (!iso) return "—";
    if (window.DAHEMA_DATE && window.DAHEMA_DATE.format) return window.DAHEMA_DATE.format(iso);
    var when = new Date(iso);
    /* No toLocaleString() here: it printed an American date whatever the app
       said (sweep item 5). The fallback is a fixed shape. */
    return isNaN(when.getTime()) ? "—" : when.toISOString().slice(0, 16).replace("T", " ");
  }

  function render() {
    var body = document.getElementById("sources-body");
    var table = document.getElementById("sources-table");
    var select = document.getElementById("pull-source");
    body.innerHTML = "";
    select.innerHTML = "";
    if (!current.length) {
      table.classList.add("hidden");
      if (window.DAHEMA_UI) window.DAHEMA_UI.empty("sources-empty", "", true);
      return;
    }
    table.classList.remove("hidden");
    if (window.DAHEMA_UI) window.DAHEMA_UI.empty("sources-empty", "", false);

    current.forEach(function (source) {
      var row = document.createElement("tr");
      row.innerHTML =
        "<td>" + source.name + "</td>" +
        "<td>" + source.kind + "</td>" +
        '<td dir="ltr">' + source.database + "</td>" +
        '<td dir="ltr">' +
        (source.last_test_at
          ? (source.last_test_ok ? t("sources.state.ok") : t("sources.state.failed")) +
            " · " + formatWhen(source.last_test_at)
          : "—") +
        "</td>" +
        '<td class="row-actions"></td>';
      if (!source.last_test_ok && source.last_test_message) {
        var reason = document.createElement("div");
        reason.className = "muted";
        reason.textContent = source.last_test_message;
        row.children[3].appendChild(reason);
      }
      var actions = row.querySelector(".row-actions");

      var test = document.createElement("button");
      test.className = "btn btn-ghost btn-small";
      test.type = "button";
      test.textContent = t("sources.test");
      test.addEventListener("click", function () { testSource(source); });
      actions.appendChild(test);

      var remove = document.createElement("button");
      remove.className = "btn btn-ghost btn-small";
      remove.type = "button";
      remove.textContent = t("sources.delete");
      remove.addEventListener("click", function () { deleteSource(source); });
      actions.appendChild(remove);

      body.appendChild(row);

      var option = document.createElement("option");
      option.value = source.id;
      option.textContent = source.name;
      select.appendChild(option);
    });
  }

  function load() {
    api("/api/v1/data/sources")
      .then(function (payload) {
        current = payload.sources || [];
        render();
      })
      .catch(function (error) { alertBox(error.message, "error"); });
  }

  function testSource(source) {
    alertBox(t("sources.testing").replace("{name}", source.name), "info");
    api("/api/v1/data/sources/" + source.id + "/test", { method: "POST" })
      .then(function (result) {
        alertBox(
          (result.ok ? t("sources.connected") : t("sources.failed")).replace("{message}", result.message),
          result.ok ? "ok" : "error"
        );
        load();
      })
      .catch(function (error) { alertBox(error.message, "error"); });
  }

  function deleteSource(source) {
    /* The browser dialog is suppressed in some sessions, which made this
       button look dead: nothing opened, nothing was removed (sweep item 16). */
    ask({
      title: t("sources.remove.title"),
      body: t("sources.remove.body").replace("{name}", source.name),
      confirmLabel: t("sources.remove.confirm")
    }).then(function (yes) {
      if (!yes) return;
      api("/api/v1/data/sources/" + source.id, { method: "DELETE" })
        .then(function () {
          alertBox(t("sources.removed").replace("{name}", source.name), "ok");
          load();
        })
        .catch(function (error) { alertBox(error.message || t("sources.delete.failed"), "error"); });
    });
  }

  function save(event) {
    event.preventDefault();
    var port = document.getElementById("src-port").value;
    var body = {
      name: document.getElementById("src-name").value,
      kind: document.getElementById("src-kind").value,
      host: document.getElementById("src-host").value || null,
      port: port ? parseInt(port, 10) : null,
      database: document.getElementById("src-database").value,
      username: document.getElementById("src-username").value || null,
      password: document.getElementById("src-password").value || null
    };
    var button = document.getElementById("src-save");
    button.disabled = true;
    api("/api/v1/data/sources", { method: "POST", body: JSON.stringify(body) })
      .then(function (source) {
        button.disabled = false;
        document.getElementById("source-form").reset();
        alertBox(t("sources.saved").replace("{name}", source.name), "ok");
        load();
      })
      .catch(function (error) {
        button.disabled = false;
        alertBox(error.message, "error");
      });
  }

  function pull() {
    var sourceId = document.getElementById("pull-source").value;
    if (!sourceId) { alertBox(t("sources.needSource"), "error"); return; }
    var text = document.getElementById("pull-table").value.trim();
    if (!text) { alertBox(t("sources.needTable"), "error"); return; }
    var body = {
      max_rows: parseInt(document.getElementById("pull-max").value, 10) || 20000
    };
    if (/^\s*(select|with)\b/i.test(text)) body.query = text;
    else body.table = text;

    var button = document.getElementById("pull-go");
    button.disabled = true;
    api("/api/v1/data/sources/" + sourceId + "/pull", { method: "POST", body: JSON.stringify(body) })
      .then(function (dataset) {
        button.disabled = false;
        alertBox("Imported " + dataset.rows + " rows into \"" + dataset.name + "\".", "ok");
      })
      .catch(function (error) {
        button.disabled = false;
        alertBox(error.message, "error");
      });
  }

  function init() {
    if (!csrf()) { window.location.replace("/login"); return; }
    fetch("/api/v1/auth/me", { credentials: "same-origin", cache: "no-store" })
      .then(function (response) { return response.ok ? response.json() : null; })
      .then(function (principal) {
        var who = document.getElementById("who");
        if (who && principal) who.textContent = principal.email + " · " + principal.role;
      });
    document.getElementById("source-form").addEventListener("submit", save);
    document.getElementById("pull-go").addEventListener("click", pull);
    load();
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();
