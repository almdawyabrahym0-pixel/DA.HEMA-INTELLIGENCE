/* The query builder: group, aggregate, run, and keep the query. */
(function () {
  "use strict";

  var columns = [];

  function t(key) {
    var dict = window.DAHEMA_I18N || { en: {}, ar: {} };
    var match = document.cookie.match(/(?:^|;\s*)dahema_lang=([^;]+)/);
    var current = match && decodeURIComponent(match[1]) === "ar" ? "ar" : "en";
    var table = dict[current] || dict.en || {};
    if (Object.prototype.hasOwnProperty.call(table, key)) return table[key];
    var fallback = dict.en || {};
    return Object.prototype.hasOwnProperty.call(fallback, key) ? fallback[key] : key;
  }


  /* A sentence with the numbers filled in, in the reader's language. The
     English text is the fallback, so a missing translation shows a real
     sentence and never the key. */
  function phrase(key, fallback, params) {
    var template = t(key);
    if (!template || template === key) template = fallback;
    return template.replace(/\{(\w+)\}/g, function (match, name) {
      return params[name] === undefined || params[name] === null ? match : String(params[name]);
    });
  }
  function aggregationLabel(name) {
    var text = t("builder.agg." + name);
    return text === "builder.agg." + name ? name : text;
  }
  function csrf() {
    var match = document.cookie.match(/(?:^|;\s*)dahema_csrf=([^;]+)/);
    return match ? decodeURIComponent(match[1]) : "";
  }

  function ask(options) {
    if (window.DAHEMA_UI && window.DAHEMA_UI.confirm) return window.DAHEMA_UI.confirm(options);
    return Promise.resolve(window.confirm(options.title || "Are you sure?"));
  }

  function alertBox(message, kind) {
    if (window.DAHEMA_UI && window.DAHEMA_UI.toast && (kind === "ok" || kind === "good")) window.DAHEMA_UI.toast(message, "ok");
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

  function readFilters() {
    var filters = [];
    var first = document.getElementById("q-filter-column");
    if (first && first.value) {
      filters.push({
        column: first.value,
        operator: document.getElementById("q-filter-op").value,
        value: document.getElementById("q-filter-value").value
      });
    }
    Array.prototype.forEach.call(document.querySelectorAll("#q-extra-filters .q-filter-extra"), function (row) {
      var column = row.querySelector(".q-extra-column").value;
      if (!column) return;
      filters.push({
        column: column,
        operator: row.querySelector(".q-extra-op").value,
        value: row.querySelector(".q-extra-value").value
      });
    });
    return filters;
  }

  function addFilterRow() {
    var host = document.getElementById("q-extra-filters");
    if (!host) return;
    var row = document.createElement("div");
    row.className = "q-filter-extra builder-grid";

    var columnCtl = document.createElement("div");
    columnCtl.className = "ctl";
    var columnLabel = document.createElement("label");
    columnLabel.textContent = t("builder.filter");
    var column = document.createElement("select");
    column.className = "q-extra-column";
    Array.prototype.forEach.call(document.getElementById("q-filter-column").options, function (option) {
      column.appendChild(option.cloneNode(true));
    });
    columnCtl.appendChild(columnLabel);
    columnCtl.appendChild(column);

    var opCtl = document.createElement("div");
    opCtl.className = "ctl";
    var opLabel = document.createElement("label");
    opLabel.textContent = t("builder.op");
    var op = document.createElement("select");
    op.className = "q-extra-op";
    Array.prototype.forEach.call(document.getElementById("q-filter-op").options, function (option) {
      op.appendChild(option.cloneNode(true));
    });
    opCtl.appendChild(opLabel);
    opCtl.appendChild(op);

    var valueCtl = document.createElement("div");
    valueCtl.className = "ctl";
    var valueLabel = document.createElement("label");
    valueLabel.textContent = t("builder.filter.value");
    var value = document.createElement("input");
    value.type = "text";
    value.dir = "ltr";
    value.className = "q-extra-value";
    valueCtl.appendChild(valueLabel);
    valueCtl.appendChild(value);

    var removeCtl = document.createElement("div");
    removeCtl.className = "ctl";
    var remove = document.createElement("button");
    remove.type = "button";
    remove.className = "btn btn-ghost";
    remove.textContent = t("builder.filter.remove");
    remove.addEventListener("click", function () { host.removeChild(row); });
    removeCtl.appendChild(remove);

    row.appendChild(columnCtl);
    row.appendChild(opCtl);
    row.appendChild(valueCtl);
    row.appendChild(removeCtl);
    host.appendChild(row);
    column.focus();
  }

  function spec() {
    var filters = readFilters();
    return {
      group_by: document.getElementById("q-group").value || null,
      group_by_2: document.getElementById("q-group2").value || null,
      metric: document.getElementById("q-metric").value || null,
      /* With no value column chosen the only honest aggregation is a count.
         Sending "sum" with no column was a 422 the moment anyone pressed Run
         before touching the builder. */
      aggregation: document.getElementById("q-metric").value
        ? document.getElementById("q-agg").value
        : "count",
      filters: filters,
      limit: 50
    };
  }

  function themeColor(name, fallback) {
    var value = "";
    try {
      value = getComputedStyle(document.documentElement).getPropertyValue(name).trim();
    } catch (error) {
      value = "";
    }
    return value || fallback;
  }

  function withAlpha(color, alpha) {
    var hex = String(color).replace("#", "");
    if (hex.length === 3) { hex = hex[0] + hex[0] + hex[1] + hex[1] + hex[2] + hex[2]; }
    var r = parseInt(hex.slice(0, 2), 16), g = parseInt(hex.slice(2, 4), 16), b = parseInt(hex.slice(4, 6), 16);
    if (isNaN(r) || isNaN(g) || isNaN(b)) { return color; }
    return "rgba(" + r + ", " + g + ", " + b + ", " + alpha + ")";
  }

  // Series colours come from the theme sheet so the charts and the rest of the
  // app cannot drift apart. Warm first: the primary series is the accent.
  var SERIES = [
    themeColor("--series-1", "#ff6a00"),
    themeColor("--series-2", "#ffb066"),
    themeColor("--series-3", "#ffd9a3"),
    themeColor("--series-4", "#7fb2ff"),
    themeColor("--series-5", "#6ee7c0"),
    themeColor("--series-6", "#c9a2ff"),
    themeColor("--series-7", "#ff9db0"),
    themeColor("--series-8", "#9fb0c9")
  ];
  var AXIS = themeColor("--line-strong", "rgba(255,255,255,.16)");

  var PALETTE = SERIES;

  function renderPie(container, results) {
    var total = results.reduce(function (sum, item) { return sum + (item.value || 0); }, 0);
    if (total <= 0) { container.textContent = "Nothing to show: the values sum to zero."; return; }
    var radius = 70;
    var circumference = 2 * Math.PI * radius;
    var offset = 0;
    var svg = ['<svg viewBox="0 0 200 200" width="200" height="200" role="img">'];
    results.forEach(function (item, index) {
      var share = (item.value || 0) / total;
      var length = share * circumference;
      svg.push(
        '<circle r="' + radius + '" cx="100" cy="100" fill="none" stroke="' +
        PALETTE[index % PALETTE.length] + '" stroke-width="34" stroke-dasharray="' +
        length.toFixed(2) + " " + (circumference - length).toFixed(2) +
        '" stroke-dashoffset="' + (-offset).toFixed(2) + '" transform="rotate(-90 100 100)"></circle>'
      );
      offset += length;
    });
    svg.push("</svg>");
    var legend = results.map(function (item, index) {
      var share = Math.round(((item.value || 0) / total) * 1000) / 10;
      return '<span class="legend-item"><i style="background:' + PALETTE[index % PALETTE.length] +
        '"></i>' + item.group + " · " + share + "%</span>";
    }).join("");
    container.innerHTML = svg.join("") + '<div class="legend">' + legend + "</div>";
  }

  function renderStacked(container, results) {
    var total = results.reduce(function (sum, item) { return sum + (item.value || 0); }, 0);
    if (total <= 0) { container.textContent = "Nothing to show: the values sum to zero."; return; }
    var bar = results.map(function (item, index) {
      var share = ((item.value || 0) / total) * 100;
      return '<span style="width:' + share.toFixed(2) + "%;background:" + PALETTE[index % PALETTE.length] +
        '" title="' + item.group + ": " + (item.value || 0) + '"></span>';
    }).join("");
    var legend = results.map(function (item, index) {
      return '<span class="legend-item"><i style="background:' + PALETTE[index % PALETTE.length] +
        '"></i>' + item.group + "</span>";
    }).join("");
    container.innerHTML = '<div class="stacked-bar">' + bar + '</div><div class="legend">' + legend + "</div>";
  }

  function renderArea(container, results) {
    var points = results.filter(function (item) { return item.value !== null; });
    if (points.length < 2) {
      container.textContent = "An area chart needs at least two groups with values.";
      return;
    }
    var max = Math.max.apply(null, points.map(function (item) { return item.value; }));
    var min = Math.min.apply(null, points.map(function (item) { return item.value; }));
    var span = max - min || 1;
    var width = 520;
    var height = 160;
    var step = width / (points.length - 1);
    var coords = points.map(function (item, index) {
      var x = index * step;
      var y = height - ((item.value - min) / span) * (height - 20) - 10;
      return { x: x, y: y, item: item };
    });
    var line = coords.map(function (point) { return point.x.toFixed(1) + "," + point.y.toFixed(1); }).join(" ");
    var area = "0," + height + " " + line + " " + width + "," + height;
    var dots = coords.map(function (point) {
      return '<circle cx="' + point.x.toFixed(1) + '" cy="' + point.y.toFixed(1) + '" r="3" fill="' + SERIES[1] + '"></circle>';
    }).join("");
    container.innerHTML =
      '<svg viewBox="0 0 ' + width + " " + height + '" width="100%" height="180" preserveAspectRatio="none" role="img">' +
      '<polygon points="' + area + '" fill="' + withAlpha(SERIES[0], 0.22) + '"></polygon>' +
      '<polyline points="' + line + '" fill="none" stroke="' + SERIES[0] + '" stroke-width="2"></polyline>' +
      dots + "</svg>" +
      '<div class="legend">' + points.map(function (point) {
        return '<span class="legend-item">' + point.group + " · " + point.value + "</span>";
      }).join("") + "</div>";
  }

  function renderScatter(container, payload) {
    if (!payload.points || !payload.points.length) {
      container.textContent = "No row has both numbers, so there is nothing to plot.";
      return;
    }
    var xs = payload.points.map(function (point) { return point.x; });
    var ys = payload.points.map(function (point) { return point.y; });
    var minX = Math.min.apply(null, xs), maxX = Math.max.apply(null, xs);
    var minY = Math.min.apply(null, ys), maxY = Math.max.apply(null, ys);
    var spanX = maxX - minX || 1, spanY = maxY - minY || 1;
    var width = 520, height = 220;
    var dots = payload.points.map(function (point) {
      var x = ((point.x - minX) / spanX) * (width - 20) + 10;
      var y = height - (((point.y - minY) / spanY) * (height - 20) + 10);
      return '<circle cx="' + x.toFixed(1) + '" cy="' + y.toFixed(1) + '" r="4" fill="' + SERIES[1] + '" opacity="0.85"></circle>';
    }).join("");
    container.innerHTML =
      '<svg viewBox="0 0 ' + width + " " + height + '" width="100%" height="240" role="img">' +
      '<line x1="10" y1="' + (height - 10) + '" x2="' + (width - 10) + '" y2="' + (height - 10) + '" stroke="' + AXIS + '"></line>' +
      '<line x1="10" y1="10" x2="10" y2="' + (height - 10) + '" stroke="' + AXIS + '"></line>' +
      dots + "</svg>" +
      '<p class="muted">' + payload.points_drawn + " of " + payload.points_total + " points drawn; " +
      payload.skipped_rows + " rows had no number in one of the two columns and were not plotted." +
      " X: " + payload.x_column + ", Y: " + payload.y_column + ".</p>";
  }

  function renderHeatmap(container, payload) {
    var heatmap = payload.heatmap;
    if (!heatmap || !heatmap.rows.length) {
      container.textContent = "Choose a second group to draw a heatmap.";
      return;
    }
    var values = [];
    heatmap.cells.forEach(function (row) {
      row.forEach(function (value) { if (value !== null) values.push(Math.abs(value)); });
    });
    var max = values.length ? Math.max.apply(null, values) : 0;
    var html = ['<table class="grid heatmap"><thead><tr><th></th>'];
    heatmap.columns.forEach(function (column) { html.push("<th>" + column + "</th>"); });
    html.push("</tr></thead><tbody>");
    heatmap.rows.forEach(function (rowKey, rowIndex) {
      html.push("<tr><th>" + rowKey + "</th>");
      heatmap.columns.forEach(function (column, columnIndex) {
        var value = heatmap.cells[rowIndex][columnIndex];
        var intensity = value === null || max === 0 ? 0 : Math.abs(value) / max;
        var background = value === null ? "transparent" : withAlpha(SERIES[0], (0.1 + intensity * 0.62).toFixed(2));
        html.push('<td style="background:' + background + '" dir="ltr">' + (value === null ? "—" : value) + "</td>");
      });
      html.push("</tr>");
    });
    html.push("</tbody></table>");
    container.innerHTML = html.join("");
  }

  function renderResult(payload) {
    var table = document.getElementById("q-table");
    var body = document.getElementById("q-body");
    var chart = document.getElementById("q-chart-area");
    var evidence = document.getElementById("q-evidence");
    body.innerHTML = "";
    chart.innerHTML = "";
    var placeholder = document.getElementById("q-placeholder");
    if (placeholder) placeholder.classList.add("hidden");

    evidence.textContent = phrase(
      "builder.evidence",
      "{read} rows read, {matched} matched, {groups} groups. Grouped by {group}, {aggregation} of {metric}.",
      {
        read: payload.rows_read,
        matched: payload.rows_matched,
        groups: payload.groups,
        group: payload.query.group_by || t("builder.evidence.nothing"),
        aggregation: aggregationLabel(payload.query.aggregation),
        metric: payload.query.metric || t("builder.evidence.rows")
      }
    );

    if (!payload.results.length) {
      table.classList.add("hidden");
      if (window.DAHEMA_UI) window.DAHEMA_UI.empty("q-empty", "", true);
      return;
    }

    var chartType = document.getElementById("q-chart").value;
    if (chartType === "pie") renderPie(chart, payload.results);
    if (chartType === "stacked") renderStacked(chart, payload.results);
    if (chartType === "heatmap") renderHeatmap(chart, payload);
    if (chartType === "area") renderArea(chart, payload.results);
    table.classList.remove("hidden");
    if (window.DAHEMA_UI) window.DAHEMA_UI.empty("q-empty", "", false);

    var max = 0;
    payload.results.forEach(function (item) {
      if (item.value !== null && Math.abs(item.value) > max) max = Math.abs(item.value);
    });

    payload.results.forEach(function (item) {
      if (chartType === "bars") {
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
      }
      var row = document.createElement("tr");
      var value = item.value === null ? "—" : item.value;
      row.innerHTML =
        "<td>" + item.group + "</td>" +
        '<td dir="ltr">' + value + "</td>" +
        '<td dir="ltr">' + item.rows + "</td>";
      body.appendChild(row);
    });
  }

  function runScatter(datasetId) {
    var x = document.getElementById("q-x").value;
    var y = document.getElementById("q-y").value;
    if (!x || !y) { alertBox("Choose a column for X and a column for Y.", "error"); return; }
    api("/api/v1/analytics/scatter", {
      method: "POST",
      body: JSON.stringify({ dataset_id: datasetId, x_column: x, y_column: y })
    })
      .then(function (payload) {
        document.getElementById("q-evidence").textContent = phrase(
          "builder.evidence.scatter",
          "{read} rows read, {points} with both numbers, {skipped} skipped.",
          { read: payload.rows_read, points: payload.points_total, skipped: payload.skipped_rows }
        );
        document.getElementById("q-table").classList.add("hidden");
        renderScatter(document.getElementById("q-chart-area"), payload);
      })
      .catch(function (error) { alertBox(error.message, "error"); });
  }

  function run() {
    var datasetId = document.getElementById("q-dataset").value;
    if (!datasetId) { alertBox("Import a dataset first.", "error"); return; }
    if (document.getElementById("q-chart").value === "scatter") { runScatter(datasetId); return; }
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
        alertBox(t("builder.saved.ok").replace("{name}", saved.name), "ok");
        loadSaved();
      })
      .catch(function (error) { alertBox(error.message, "error"); });
  }

  function statusLabel(status) {
    /* The status is a word a person reads: an Arabic page was showing
       "critical" beside Arabic labels (sweep items 7 and 9). */
    var key = "kpi.status." + status;
    var text = t(key);
    return text === key ? status : text;
  }

  function loadKpis() {
    return api("/api/v1/analytics/kpis")
      .then(function (payload) {
        var body = document.getElementById("kpi-body");
        var table = document.getElementById("kpi-table");
        body.innerHTML = "";
        if (!payload.count) {
          table.classList.add("hidden");
          if (window.DAHEMA_UI) window.DAHEMA_UI.empty("kpi-empty", "", true);
          return;
        }
        table.classList.remove("hidden");
        if (window.DAHEMA_UI) window.DAHEMA_UI.empty("kpi-empty", "", false);
        payload.kpis.forEach(function (item) {
          var row = document.createElement("tr");
          row.innerHTML =
            "<td>" + item.name + "</td>" +
            '<td dir="ltr">' + (item.value === null ? "—" : item.value + (item.unit ? " " + item.unit : "")) + "</td>" +
            '<td dir="ltr">' + (item.target === null ? "—" : item.target) + "</td>" +
            '<td class="status-' + item.status + '">' + statusLabel(item.status) + "</td>" +
            "<td>" + (item.owner_name || "—") + (item.department ? " · " + item.department : "") + "</td>" +
            '<td dir="ltr">v' + item.version + "</td>" +
            '<td class="row-actions"></td>';
          var actions = row.querySelector(".row-actions");

          var history = document.createElement("button");
          history.className = "btn btn-ghost btn-small";
          history.type = "button";
          history.textContent = t("kpi.history");
          history.addEventListener("click", function () {
            api("/api/v1/analytics/kpis/" + item.kpi_id + "/versions")
              .then(function (versions) {
                var lines = versions.map(function (version) {
                  return "v" + version.version + " · target " + version.snapshot.target +
                    " · " + (version.note || "no note") +
                    (version.changed_at ? " · " + new Date(version.changed_at).toLocaleString() : "");
                });
                alertBox(item.name + ": " + lines.join(" | "), "info");
              })
              .catch(function (error) { alertBox(error.message, "error"); });
          });
          actions.appendChild(history);

          var remove = document.createElement("button");
          remove.className = "btn btn-ghost btn-small";
          remove.type = "button";
          remove.textContent = t("kpi.delete");
          remove.addEventListener("click", function () {
            /* An in-page dialog, not window.confirm: the browser dialog is
               suppressed in some sessions, which made this button look dead
               (sweep item 16). */
            ask({
              title: t("kpi.delete.title"),
              body: t("kpi.delete.body").replace("{name}", item.name),
              confirmLabel: t("kpi.delete")
            }).then(function (yes) {
              if (!yes) return;
              api("/api/v1/analytics/kpis/" + item.kpi_id, { method: "DELETE" })
                .then(function () { alertBox(t("kpi.deleted"), "ok"); loadKpis(); })
                .catch(function (error) { alertBox(error.message || t("kpi.delete.failed"), "error"); });
            });
          });
          actions.appendChild(remove);

          body.appendChild(row);
        });
      })
      .catch(function (error) { alertBox(error.message, "error"); });
  }

  function createKpi() {
    var datasetId = document.getElementById("q-dataset").value;
    var name = document.getElementById("kpi-name").value.trim();
    var target = document.getElementById("kpi-target").value;
    if (!datasetId) { alertBox("Import a dataset first.", "error"); return; }
    if (!name) { alertBox("Give the KPI a name.", "error"); return; }
    if (target === "") { alertBox("A KPI needs a target, or it cannot be judged.", "error"); return; }
    var warning = document.getElementById("kpi-warning").value;
    var critical = document.getElementById("kpi-critical").value;
    var body = {
      dataset_id: datasetId,
      name: name,
      spec: spec(),
      target: parseFloat(target),
      direction: document.getElementById("kpi-direction").value,
      warning_at: warning === "" ? null : parseFloat(warning),
      critical_at: critical === "" ? null : parseFloat(critical),
      owner_name: document.getElementById("kpi-owner").value || null,
      department: document.getElementById("kpi-department").value || null
    };
    api("/api/v1/analytics/kpis", { method: "POST", body: JSON.stringify(body) })
      .then(function (kpi) {
        alertBox(
          t("kpi.defined").replace("{name}", kpi.name).replace("{version}", kpi.version),
          "ok"
        );
        loadKpis();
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
          remove.textContent = t("kpi.delete");
          remove.addEventListener("click", function () {
            ask({
              title: t("saved.delete.title"),
              body: t("saved.delete.body").replace("{name}", item.name),
              confirmLabel: t("kpi.delete")
            }).then(function (yes) {
              if (!yes) return;
              api("/api/v1/analytics/queries/" + item.id, { method: "DELETE" })
                .then(function () { alertBox(t("saved.deleted"), "ok"); loadSaved(); })
                .catch(function (error) { alertBox(error.message || t("saved.delete.failed"), "error"); });
            });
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
        fill(document.getElementById("q-group"), columns, t("builder.default.group"));
        fill(document.getElementById("q-group2"), columns, t("builder.default.group2"));
        fill(document.getElementById("q-x"), columns, null);
        fill(document.getElementById("q-y"), columns, null);
        fill(document.getElementById("q-metric"), columns, t("builder.default.metric"));
        fill(document.getElementById("q-filter-column"), columns, t("builder.default.filter"));
        Array.prototype.forEach.call(document.querySelectorAll("#q-extra-filters .q-extra-column"), function (select) {
          fill(select, columns, t("builder.default.filter"));
        });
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
    var addFilter = document.getElementById("q-filter-add");
    if (addFilter) addFilter.addEventListener("click", addFilterRow);
    fetch("/api/v1/auth/me", { credentials: "same-origin", cache: "no-store" })
      .then(function (response) { return response.ok ? response.json() : null; })
      .then(function (principal) {
        var who = document.getElementById("who");
        if (who && principal) who.textContent = principal.email + " · " + principal.role;
      });
    document.getElementById("q-dataset").addEventListener("change", loadColumns);
    document.getElementById("q-run").addEventListener("click", run);
    document.getElementById("q-save").addEventListener("click", saveQuery);
    document.getElementById("kpi-create").addEventListener("click", createKpi);
    loadDatasets();
    loadSaved();
    loadKpis();
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();
