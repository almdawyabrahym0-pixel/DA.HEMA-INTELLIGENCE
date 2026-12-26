/* Scheduled sync: create, run now, delete. */
(function () {
  "use strict";

  var schedules = [];

  /* This page had no dictionary lookup of its own, so a message it asked for
     threw "t is not defined" and the whole script stopped there. */
  function lang() {
    var match = document.cookie.match(/(?:^|;\s*)dahema_lang=([^;]+)/);
    return match && decodeURIComponent(match[1]) === "ar" ? "ar" : "en";
  }
  function t(key) {
    var dict = window.DAHEMA_I18N || { en: {}, ar: {} };
    var table = dict[lang()] || dict.en || {};
    if (Object.prototype.hasOwnProperty.call(table, key)) return table[key];
    var fallback = dict.en || {};
    return Object.prototype.hasOwnProperty.call(fallback, key) ? fallback[key] : key;
  }
  function csrf() {
    var match = document.cookie.match(/(?:^|;\s*)dahema_csrf=([^;]+)/);
    return match ? decodeURIComponent(match[1]) : "";
  }

  function alertBox(message, kind) {
    if (window.DAHEMA_UI && window.DAHEMA_UI.toast && (kind === "ok" || kind === "good")) window.DAHEMA_UI.toast(message, "ok");
    if (window.DAHEMA_UI) window.DAHEMA_UI.alert("sync-alert", message, kind);
  }

  function api(path, options) {
    var settings = options || {};
    settings.headers = settings.headers || {};
    if (settings.method && settings.method !== "GET") settings.headers["X-CSRF-Token"] = csrf();
    if (settings.body) settings.headers["Content-Type"] = "application/json";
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

  function when(iso) {
    if (!iso) return "—";
    if (window.DAHEMA_DATE && window.DAHEMA_DATE.format) return window.DAHEMA_DATE.format(iso);
    var date = new Date(iso);
    return isNaN(date.getTime()) ? "—" : date.toLocaleString();
  }

  function render() {
    var body = document.getElementById("sync-body");
    var table = document.getElementById("sync-table");
    body.innerHTML = "";
    if (!schedules.length) {
      table.classList.add("hidden");
      if (window.DAHEMA_UI) window.DAHEMA_UI.empty("sync-empty", "", true);
      return;
    }
    table.classList.remove("hidden");
    if (window.DAHEMA_UI) window.DAHEMA_UI.empty("sync-empty", "", false);

    schedules.forEach(function (item) {
      var row = document.createElement("tr");
      row.innerHTML =
        "<td>" + (item.dataset_name || "—") + "</td>" +
        '<td dir="ltr">' + (item.table_name || item.query || "—") + "</td>" +
        '<td dir="ltr">' + item.interval_minutes + "</td>" +
        '<td dir="ltr">' + when(item.last_run_at) + " · " + (item.last_status || "—") + "</td>" +
        '<td dir="ltr">' + when(item.next_run_at) + "</td>" +
        '<td class="row-actions"></td>';

      var actions = row.querySelector(".row-actions");
      var run = document.createElement("button");
      run.className = "btn btn-ghost btn-small";
      run.type = "button";
      run.textContent = "Run now";
      run.addEventListener("click", function () { runNow(item); });
      actions.appendChild(run);

      var remove = document.createElement("button");
      remove.className = "btn btn-ghost btn-small";
      remove.type = "button";
      remove.textContent = "Delete";
      remove.addEventListener("click", function () { removeSchedule(item); });
      actions.appendChild(remove);

      body.appendChild(row);
    });
  }

  function loadSchedules() {
    return api("/api/v1/data/sync")
      .then(function (payload) {
        schedules = payload.schedules || [];
        render();
      })
      .catch(function (error) { alertBox(error.message, "error"); });
  }

  function loadSources() {
    return api("/api/v1/data/sources")
      .then(function (payload) {
        var select = document.getElementById("sync-source");
        select.innerHTML = "";
        (payload.sources || []).forEach(function (source) {
          var option = document.createElement("option");
          option.value = source.id;
          option.textContent = source.name;
          select.appendChild(option);
        });
        if (!(payload.sources || []).length) {
          alertBox(t("sync.noSource"), "info");
        }
      })
      .catch(function (error) { alertBox(error.message, "error"); });
  }

  function create() {
    var sourceId = document.getElementById("sync-source").value;
    if (!sourceId) { alertBox(t("sync.noSource"), "error"); return; }
    var text = document.getElementById("sync-target").value.trim();
    if (!text) { alertBox("Give a table name or a query.", "error"); return; }
    var body = {
      source_id: sourceId,
      interval_minutes: parseInt(document.getElementById("sync-interval").value, 10) || 1440
    };
    if (/^\s*(select|with)\b/i.test(text)) body.query = text;
    else body.table = text;

    var button = document.getElementById("sync-create");
    button.disabled = true;
    api("/api/v1/data/sync", { method: "POST", body: JSON.stringify(body) })
      .then(function (schedule) {
        button.disabled = false;
        alertBox("Scheduled. " + (schedule.last_message || "") + " Next run " + when(schedule.next_run_at) + ".", "ok");
        loadSchedules();
      })
      .catch(function (error) {
        button.disabled = false;
        alertBox(error.message, "error");
      });
  }

  function runNow(item) {
    alertBox("Running now...", "info");
    api("/api/v1/data/sync/" + item.id + "/run", { method: "POST" })
      .then(function (result) {
        alertBox(result.ok ? "Ran: " + result.message : "Failed: " + result.message, result.ok ? "ok" : "error");
        loadSchedules();
      })
      .catch(function (error) { alertBox(error.message, "error"); });
  }

  function removeSchedule(item) {
    /* Every other destructive button in the app asks in an in-page dialog; the
       browser dialog is suppressed in some sessions, which made this one look
       dead (sweep item 16). */
    var ask = window.DAHEMA_UI && window.DAHEMA_UI.confirm
      ? window.DAHEMA_UI.confirm({
          title: t("sync.remove.title"),
          body: t("sync.remove.body"),
          confirmLabel: t("sync.remove.confirm")
        })
      : Promise.resolve(window.confirm(t("sync.remove.body")));
    ask.then(function (yes) {
      if (!yes) return;
      api("/api/v1/data/sync/" + item.id, { method: "DELETE" })
        .then(function () { alertBox(t("sync.removed") || "Schedule removed.", "ok"); loadSchedules(); })
        .catch(function (error) { alertBox(error.message || t("sync.remove.failed"), "error"); });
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
    document.getElementById("sync-create").addEventListener("click", create);
    loadSources();
    loadSchedules();
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();
