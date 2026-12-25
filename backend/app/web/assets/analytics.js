/* The query builder: group, aggregate, run, and keep the query. */
(function () {
  "use strict";

  var columns = [];

  function csrf() {
    var match = document.cookie.match(/(?:^|;\s*)dahema_csrf=([^;]+)/);
    return match ? decodeURIComponent(match[1]) : "";
  }

  function alertBox(message, kind) {
    if (window.DAHEMA_UI) window.DAHEMA_UI.alert("builder-alert", message, kind);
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

  function fill(select, items, blankLabel) {
    select.innerHTML = "";
    if (blankLabel !== null) {
      var blank = document.createElement("option");
      blank.value = "";
      blank.textContent = blankLabel;
      select.appendChild(blank);
    }
    items.forEach(function (item) {
      var option = document.createElement("option");
      option.value = item;
      option.textContent = item;
      select.appendChild(option);
    });
  }

  function spec() {
    var filterColumn = document.getElementById("q-filter-column").value;
    var filters = [];
    if (filterColumn) {
      filters.push({
        column: filterColumn,
        operator: document.getElementById("q-filter-op").value,
        value: document.getElementById("q-filter-value").value
      });
    }
    return {
      group_by: document.getElementById("q-group").value || null,
      metric: document.getElementById("q-metric").value || null,
      aggregation: document.getElementById("q-agg").value,
      filters: filters,
      limit: 50
    };
  }

  function renderResult(payload) {
    var table = document.getElementById("q-table");
    var body = document.getElementById("q-body");
    var chart = document.getElementById("q-chart");
    var evidence = document.getElementById("q-evidence");
    body.innerHTML = "";
    chart.innerHTML = "";

    evidence.textContent =
      payload.rows_read + " rows read, " + payload.rows_matched + " matched, " +
      payload.groups + " groups. Grouped by " +
      (payload.query.group_by || "nothing") + ", " + payload.query.aggregation +
      " of " + (payload.query.metric || "rows") + ".";

    if (!payload.results.length) {
      table.classList.add("hidden");
      if (window.DAHEMA_UI) window.DAHEMA_UI.empty("q-empty", "", true);
      return;
    }
    table.classList.remove("hidden");
    if (window.DAHEMA_UI) window.DAHEMA_UI.empty("q-empty", "", false);

    var max = 0;
    payload.results.forEach(function (item) {
      if (item.value !== null && Math.abs(item.value) > max) max = Math.abs(item.value);
    });

    payload.results.forEach(function (item) {
      var row = document.createElement("tr");
      var value = item.value === null ? "—" : item.value;
      row.innerHTML =
        "<td>" + item.group + "</td>" +
        '<td dir="ltr">' + value + "</td>" +
        '<td dir="ltr">' + item.rows + "</td>";
      body.appendChild(row);

      var line = document.createElement("div");
      line.className = "bar-row";
      var label = document.createElement("span");
      label.className = "bar-label";
      label.textContent = item.group;
      var bar = document.createElement("span");
      bar.className = "bar";
      var width = item.value === null || max === 0 ? 0 : Math.round((Math.abs(item.value) / max) * 100);
      bar.style.width = width + "%";
      var number = document.createElement("span");
      number.className = "bar-value";
      number.textContent = item.value === null ? "—" : item.value;
      line.appendChild(label);
      line.appendChild(bar);
      line.appendChild(number);
      chart.appendChild(line);
    });
  }

  function run() {
    var datasetId = document.getElementById("q-dataset").value;
    if (!datasetId) { alertBox("Import a dataset first.", "error"); return; }
    api("/api/v1/analytics/query", {
      method: "POST",
      body: JSON.stringify({ dataset_id: datasetId, spec: spec() })
    })
      .then(renderResult)
      .catch(function (error) { alertBox(error.message, "error"); });
  }

  function saveQuery() {
    var datasetId = document.getElementById("q-dataset").value;
    var name = document.getElementById("q-name").value.trim();
    if (!datasetId) { alertBox("Import a dataset first.", "error"); return; }
    if (!name) { alertBox("Give the query a name so it can be found again.", "error"); return; }
    api("/api/v1/analytics/queries", {
      method: "POST",
      body: JSON.stringify({ dataset_id: datasetId, name: name, spec: spec() })
    })
      .then(function (saved) {
        alertBox("Saved \"" + saved.name + "\".", "ok");
        loadSaved();
      })
      .catch(function (error) { alertBox(error.message, "error"); });
  }

  function loadSaved() {
    return api("/api/v1/analytics/queries")
      .then(function (payload) {
        var body = document.getElementById("saved-body");
        var table = document.getElementById("saved-table");
        body.innerHTML = "";
        if (!payload.count) {
          table.classList.add("hidden");
          if (window.DAHEMA_UI) window.DAHEMA_UI.empty("saved-empty", "", true);
          return;
        }
        table.classList.remove("hidden");
        if (window.DAHEMA_UI) window.DAHEMA_UI.empty("saved-empty", "", false);
        payload.queries.forEach(function (item) {
          var row = document.createElement("tr");
          row.innerHTML =
            "<td>" + item.name + "</td>" +
            "<td>" + (item.spec.group_by || "—") + "</td>" +
            '<td dir="ltr">' + (item.spec.aggregation || "") + " " + (item.spec.metric || "rows") + "</td>" +
            '<td class="row-actions"></td>';
          var actions = row.querySelector(".row-actions");

          var runButton = document.createElement("button");
          runButton.className = "btn btn-ghost btn-small";
          runButton.type = "button";
          runButton.textContent = "Run";
          runButton.addEventListener("click", function () {
            api("/api/v1/analytics/queries/" + item.id + "/run", { method: "POST" })
              .then(renderResult)
              .catch(function (error) { alertBox(error.message, "error"); });
          });
          actions.appendChild(runButton);

          var remove = document.createElement("button");
          remove.className = "btn btn-ghost btn-small";
          remove.type = "button";
          remove.textContent = "Delete";
          remove.addEventListener("click", function () {
            if (!window.confirm("Delete the saved query \"" + item.name + "\"?")) return;
            api("/api/v1/analytics/queries/" + item.id, { method: "DELETE" })
              .then(function () { alertBox("Deleted.", "ok"); loadSaved(); })
              .catch(function (error) { alertBox(error.message, "error"); });
          });
          actions.appendChild(remove);

          body.appendChild(row);
        });
      })
      .catch(function (error) { alertBox(error.message, "error"); });
  }

  function loadColumns() {
    var datasetId = document.getElementById("q-dataset").value;
    if (!datasetId) return Promise.resolve();
    return api("/api/v1/data/datasets/" + datasetId)
      .then(function (dataset) {
        columns = (dataset.column_profiles || []).map(function (column) { return column.name; });
        fill(document.getElementById("q-group"), columns, "No grouping (one total)");
        fill(document.getElementById("q-metric"), columns, "No value (count rows)");
        fill(document.getElementById("q-filter-column"), columns, "No filter");
      })
      .catch(function (error) { alertBox(error.message, "error"); });
  }

  function loadDatasets() {
    return api("/api/v1/data/datasets")
      .then(function (payload) {
        var select = document.getElementById("q-dataset");
        select.innerHTML = "";
        (payload.datasets || []).forEach(function (dataset) {
          var option = document.createElement("option");
          option.value = dataset.id;
          option.textContent = dataset.name;
          select.appendChild(option);
        });
        return loadColumns();
      })
      .catch(function (error) { alertBox(error.message, "error"); });
  }

  function init() {
    if (!csrf()) { window.location.replace("/login"); return; }
    fetch("/api/v1/auth/me", { credentials: "same-origin", cache: "no-store" })
      .then(function (response) { return response.ok ? response.json() : null; })
      .then(function (principal) {
        var who = document.getElementById("who");
        if (who && principal) who.textContent = principal.email + " · " + principal.role;
      });
    document.getElementById("q-dataset").addEventListener("change", loadColumns);
    document.getElementById("q-run").addEventListener("click", run);
    document.getElementById("q-save").addEventListener("click", saveQuery);
    loadDatasets();
    loadSaved();
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();
