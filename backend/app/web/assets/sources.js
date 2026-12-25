/* Data sources: register a database, test it, and read rows into a dataset. */
(function () {
  "use strict";

  var current = [];

  function csrf() {
    var match = document.cookie.match(/(?:^|;\s*)dahema_csrf=([^;]+)/);
    return match ? decodeURIComponent(match[1]) : "";
  }

  function alertBox(message, kind) {
    if (window.DAHEMA_UI && window.DAHEMA_UI.toast && (kind === "ok" || kind === "good")) window.DAHEMA_UI.toast(message, "ok");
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

  function formatWhen(iso) {
    if (!iso) return "—";
    var when = new Date(iso);
    return isNaN(when.getTime()) ? "—" : when.toLocaleString();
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
          ? (source.last_test_ok ? "ok · " : "failed · ") + formatWhen(source.last_test_at)
          : "—") +
        "</td>" +
        '<td class="row-actions"></td>';
      var actions = row.querySelector(".row-actions");

      var test = document.createElement("button");
      test.className = "btn btn-ghost btn-small";
      test.type = "button";
      test.textContent = "Test";
      test.addEventListener("click", function () { testSource(source); });
      actions.appendChild(test);

      var remove = document.createElement("button");
      remove.className = "btn btn-ghost btn-small";
      remove.type = "button";
      remove.textContent = "Delete";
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
    alertBox("Testing " + source.name + "...", "info");
    api("/api/v1/data/sources/" + source.id + "/test", { method: "POST" })
      .then(function (result) {
        alertBox(result.ok ? "Connected: " + result.message : "Failed: " + result.message, result.ok ? "ok" : "error");
        load();
      })
      .catch(function (error) { alertBox(error.message, "error"); });
  }

  function deleteSource(source) {
    if (!window.confirm("Remove " + source.name + "? Its password goes with it.")) return;
    api("/api/v1/data/sources/" + source.id, { method: "DELETE" })
      .then(function () { alertBox("Removed " + source.name + ".", "ok"); load(); })
      .catch(function (error) { alertBox(error.message, "error"); });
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
        alertBox("Saved " + source.name + ". Its password will not be shown again.", "ok");
        load();
      })
      .catch(function (error) {
        button.disabled = false;
        alertBox(error.message, "error");
      });
  }

  function pull() {
    var sourceId = document.getElementById("pull-source").value;
    if (!sourceId) { alertBox("Add a source first.", "error"); return; }
    var text = document.getElementById("pull-table").value.trim();
    if (!text) { alertBox("Give a table name or a query.", "error"); return; }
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
