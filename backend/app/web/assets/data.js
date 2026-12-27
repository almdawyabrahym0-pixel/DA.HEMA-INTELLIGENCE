/* Data management UI: upload, quality report, dashboard.
   Runs after app.js. Reads the same token cookie that app.js writes, so a
   refresh keeps the session, and calls only the public API. */
(function () {
  "use strict";

  var state = { datasets: [], current: null, dashboard: null, pendingFile: null, uploading: "" };

  function dict() {
    return (window.DAHEMA_I18N || { en: {}, ar: {} });
  }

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
    var table = dict()[lang()] || dict().en || {};
    if (Object.prototype.hasOwnProperty.call(table, key)) return table[key];
    var fallback = dict().en || {};
    return Object.prototype.hasOwnProperty.call(fallback, key) ? fallback[key] : key;
  }

  function token() {
    var match = document.cookie.match(/(?:^|;\s*)dahema_csrf=([^;]+)/);
    return match ? decodeURIComponent(match[1]) : "";
  }

  function authHeaders(extra) {
    var headers = extra || {};
    var current = token();
    if (current) headers["X-CSRF-Token"] = current;
    return headers;
  }

  function number(value) {
    if (value === null || value === undefined || value === "") return "-";
    var numeric = Number(value);
    if (isNaN(numeric)) return String(value);
    return numeric.toLocaleString(undefined, { maximumFractionDigits: 2 });
  }

  function when(iso) {
    if (!iso) return "-";
    var text = String(iso);
    if (!/(Z|[+-]\d{2}:?\d{2})$/.test(text)) text += "Z";
    var at = new Date(text);
    if (isNaN(at.getTime())) return String(iso);
    return window.DAHEMA_DATE ? window.DAHEMA_DATE.format(iso) : at.toLocaleString();
  }

  function node(tag, className, text) {
    var element = document.createElement(tag);
    if (className) element.className = className;
    if (text !== undefined && text !== null) element.textContent = String(text);
    return element;
  }

  function alertBox(message, kind) {
    /* A success is confirmed by a toast, and every message also lands in the
       page's own box: an error there is scrolled into view and toasted by the
       shared helper (sweep items 11, 12, 18). */
    if (window.DAHEMA_UI && window.DAHEMA_UI.toast && (kind === "ok" || kind === "good")) {
      window.DAHEMA_UI.toast(message, "ok");
    }
    if (window.DAHEMA_UI) window.DAHEMA_UI.alert("data-alert", message, kind);
  }

  /* Count the rows before a big CSV leaves the browser. A 250,000-row file was
     uploaded, ran for about forty seconds and answered nothing at all: the
     server's refusal never arrived and the page said nothing (sweep item 15).
     Ten per cent of slack, so a quoted cell holding a line break cannot make a
     file that is under the limit look over it. */
  function countRows(file) {
    if (!/\.(csv|tsv|txt)$/i.test(file.name || "")) return Promise.resolve(null);
    if (file.size > 40 * 1024 * 1024) return Promise.resolve(null);
    return new Promise(function (resolve) {
      var reader = new FileReader();
      reader.onload = function () {
        var text = String(reader.result || "");
        resolve(text.split("\n").length - 1);
      };
      reader.onerror = function () { resolve(null); };
      reader.readAsText(file);
    });
  }

  function clearAlert() {
    var box = document.getElementById("data-alert");
    if (box) {
      box.textContent = "";
      box.className = "alert hidden";
    }
  }


  /* An XLSX may hold several worksheets, so the user picks one before the
     import starts. A CSV is imported straight away. */
  function chooseFile(file) {
    var allSheets = document.getElementById("all-sheets");
    if (allSheets && allSheets.checked && /\.xlsx$/i.test(file.name)) {
      upload(file, null, true);
      return;
    }
    if (!/\.xlsx$/i.test(file.name)) {
      upload(file);
      return;
    }
    state.pendingFile = file;
    var body = new FormData();
    body.append("file", file);
    fetch("/api/v1/data/sheets", { method: "POST", headers: authHeaders({}), body: body, cache: "no-store" })
      .then(function (response) { return response.ok ? response.json() : null; })
      .then(function (payload) {
        if (!payload || !payload.sheets || !payload.sheets.length) {
          upload(file);
          return;
        }
        if (payload.sheets.length === 1) {
          upload(file, payload.sheets[0]);
          return;
        }
        showSheetRow(payload.sheets);
      })
      .catch(function () { upload(file); });
  }

  function showSheetRow(sheets) {
    var row = document.getElementById("sheet-row");
    var select = document.getElementById("sheet");
    if (!row || !select) return;
    select.innerHTML = "";
    sheets.forEach(function (name) {
      var option = node("option", null, name);
      option.value = name;
      select.appendChild(option);
    });
    row.classList.remove("hidden");
  }

  function hideSheetRow() {
    var row = document.getElementById("sheet-row");
    if (row) row.classList.add("hidden");
    state.pendingFile = null;
  }

  /* ---------------- upload ---------------- */

  function initUpload() {
    var zone = document.getElementById("dropzone");
    var input = document.getElementById("file");
    if (!zone || !input) return;

    zone.addEventListener("click", function () { input.click(); });
    zone.addEventListener("keydown", function (event) {
      if (event.key === "Enter" || event.key === " ") {
        event.preventDefault();
        input.click();
      }
    });
    zone.addEventListener("dragover", function (event) {
      event.preventDefault();
      zone.classList.add("over");
    });
    zone.addEventListener("dragleave", function () { zone.classList.remove("over"); });
    zone.addEventListener("drop", function (event) {
      event.preventDefault();
      zone.classList.remove("over");
      if (event.dataTransfer && event.dataTransfer.files.length) chooseFile(event.dataTransfer.files[0]);
    });
    input.addEventListener("change", function () {
      if (input.files.length) chooseFile(input.files[0]);
      input.value = "";
    });

    var go = document.getElementById("sheet-go");
    if (go) {
      go.addEventListener("click", function () {
        var select = document.getElementById("sheet");
        if (state.pendingFile && select && select.value) upload(state.pendingFile, select.value);
      });
    }
  }

  function upload(file, sheet, allSheets) {
    /* A second file dropped while the first is still going used to start a
       second import of the same rows. One at a time, and the reader is told
       why instead of watching two spinners. */
    if (state.uploading) {
      alertBox(t("data.upload.busy"), "info");
      return;
    }
    countRows(file).then(function (rows) {
      if (rows !== null && rows > 220000) {
        alertBox(t("data.tooManyRows"), "bad");
        return;
      }
      sendUpload(file, sheet, allSheets);
    });
  }

  /* The same file selected again is the same import. The reference travels
     with the upload, so a retry after an answer that never arrived opens the
     dataset the server already stored instead of creating a second one. */
  function uploadRef(file) {
    return [file.name, file.size, file.lastModified || 0].join(":");
  }

  /* An answer that was not data leaves the import unconfirmed: the file may
     well be on the server. The list is the truth, so it is asked, and a file
     that arrived is opened instead of uploaded again. */
  function confirmArrived(file) {
    var stem = file.name.replace(/\.[^.]+$/, "");
    return fetch("/api/v1/data/datasets", { headers: authHeaders({}), cache: "no-store" })
      .then(function (response) { return response.ok ? response.json() : null; })
      .then(function (payload) {
        var list = (payload && payload.datasets) || [];
        state.datasets = list;
        renderDatasets();
        loadOverview();
        var found = null;
        for (var i = 0; i < list.length; i += 1) {
          if (list[i].name === stem || list[i].source_filename === file.name) { found = list[i]; break; }
        }
        if (!found) return null;
        alertBox(t("data.duplicate"), "good");
        return openDataset(found.id);
      })
      .catch(function () {});
  }

  function sendUpload(file, sheet, allSheets) {
    var zone = document.getElementById("dropzone");
    var body = new FormData();
    body.append("file", file);
    body.append("name", file.name.replace(/\.[^.]+$/, ""));
    body.append("client_ref", uploadRef(file));
    if (sheet) body.append("sheet", sheet);
    if (allSheets) body.append("all_sheets", "true");
    clearAlert();
    if (zone) zone.classList.add("busy");
    state.uploading = file.name;

    fetch("/api/v1/data/datasets", {
      method: "POST",
      headers: authHeaders({}),
      body: body,
      cache: "no-store"
    })
      .then(function (response) {
        /* The body is read once and parsed here. Handing it straight to
           response.json() meant a proxy's HTML error page surfaced as
           "Unexpected token '<' ... is not valid JSON" in English, on an
           Arabic screen, with nothing to do about it. */
        var ui = window.DAHEMA_UI;
        if (!ui || !ui.readJson) {
          if (response.ok) return response.json();
          return response.json().then(function (payload) {
            var message = payload && payload.error ? payload.error.message : t("data.failed");
            throw new Error(message);
          });
        }
        return ui.readJson(response).then(function (result) {
          if (result.ok && result.data) return result.data;
          var message = result.data && result.data.error && result.data.error.message
            ? result.data.error.message
            : (result.html ? t("data.error.page") : t("data.failed"));
          var failure = new Error(message);
          /* No usable answer at all: the import may have landed anyway. */
          failure.unconfirmed = result.html || result.status >= 500 || result.status === 0;
          throw failure;
        });
      })
      .then(function (dataset) {
        if (zone) zone.classList.remove("busy");
        state.uploading = "";
        hideSheetRow();
        if (dataset && dataset.datasets) {
          alertBox(t("data.all.sheets.done") + " " + dataset.count, "good");
          loadDatasets();
          return;
        }
        alertBox(t("data.imported"), "good");
        /* A file that is not a business table is imported but said out loud:
           "hello,world" came in looking like a healthy import (sweep item 14). */
        var issues = (dataset && dataset.issues) || [];
        for (var i = 0; i < issues.length; i += 1) {
          if (issues[i].issue_type === "not_business_data" || issues[i].code === "not_business_data") {
            alertBox(t("data.notBusinessData"), "bad");
            break;
          }
        }
        showReport(dataset);
        showDashboard(dataset.id);
        loadAnalytics(dataset.id);
        loadDatasets();
        /* The cards at the top of the page count what is in the workspace, so
           they have to be asked again after an import: they used to sit at zero
           until the page was reloaded. */
        loadOverview();
      })
      .catch(function (error) {
        if (zone) zone.classList.remove("busy");
        state.uploading = "";
        if (error && error.unconfirmed) {
          alertBox(t("data.error.page"), "bad");
          confirmArrived(file);
          return;
        }
        alertBox(error.message || t("data.failed"), "bad");
      });
  }

  /* ---------------- dataset list ---------------- */

  function loadDatasets() {
    var wrap = document.getElementById("datasets");
    if (!wrap) return;
    fetch("/api/v1/data/datasets", { headers: authHeaders({}), cache: "no-store" })
      .then(function (response) { return response.ok ? response.json() : null; })
      .then(function (payload) {
        if (!payload) return;
        state.datasets = payload.datasets || [];
        var counter = document.getElementById("kpi-datasets");
        if (counter) counter.textContent = state.datasets.length ? number(state.datasets.length) : t("app.nodata");
        renderDatasets();
        if (window.DAHEMA_ONBOARDING) window.DAHEMA_ONBOARDING(state.datasets.length);
        // Open the newest dataset straight away so the page shows real numbers
        // instead of an empty shell when data already exists.
        if (!state.current && state.datasets.length) openDataset(state.datasets[0].id);
      })
      .catch(function () { /* the panel stays empty; the upload still works */ });
  }

  function renderDatasets() {
    var wrap = document.getElementById("datasets");
    if (!wrap) return;
    wrap.innerHTML = "";
    if (!state.datasets.length) {
      var empty = node("div", "empty", t("data.none"));
      wrap.appendChild(empty);
      return;
    }
    var table = node("table", "grid");
    var head = node("tr");
    [t("data.col.name"), t("data.col.rows"), t("data.col.columns"), t("data.col.quality"), t("data.col.when"), ""].forEach(function (label) {
      head.appendChild(node("th", null, label));
    });
    var thead = node("thead");
    thead.appendChild(head);
    table.appendChild(thead);
    var tbody = node("tbody");
    state.datasets.forEach(function (dataset) {
      var row = node("tr");
      row.appendChild(node("td", null, dataset.name));
      row.appendChild(node("td", "mono", number(dataset.rows)));
      row.appendChild(node("td", "mono", number(dataset.columns)));
      row.appendChild(node("td", "mono", number(dataset.quality_score)));
      row.appendChild(node("td", "mono", when(dataset.created_at)));
      var action = node("td");
      var button = node("button", "btn btn-ghost", t("data.open"));
      button.type = "button";
      button.addEventListener("click", function () { openDataset(dataset.id); });
      action.appendChild(button);
      var remove = node("button", "btn btn-ghost", t("data.delete"));
      remove.type = "button";
      remove.setAttribute("data-dataset", dataset.id);
      remove.addEventListener("click", function () { removeDataset(dataset); });
      action.appendChild(remove);
      row.appendChild(action);
      tbody.appendChild(row);
    });
    table.appendChild(tbody);
    wrap.appendChild(table);
  }


  /* Deleting a dataset takes its rows and everything computed from them with
     it. The dialog says what will go and how many rows, reports and decisions
     are affected, and says that it cannot be undone (Phase 3). */
  function removeDataset(dataset) {
    fetch("/api/v1/data/datasets/" + dataset.id + "/impact", { headers: authHeaders({}), cache: "no-store" })
      .then(function (response) { return response.ok ? response.json() : null; })
      .then(function (impact) {
        if (!impact) {
          alertBox(t("data.delete.failed"), "bad");
          return null;
        }
        var counts = [
          t("data.delete.rows") + " " + number(impact.rows),
          t("data.delete.reports") + " " + number(impact.reports),
          t("data.delete.decisions") + " " + number(impact.decisions)
        ].join(" · ");
        var body = t("data.delete.body")
          .replace("{name}", dataset.name)
          .replace("{counts}", counts);
        var ask = window.DAHEMA_UI && window.DAHEMA_UI.confirm
          ? window.DAHEMA_UI.confirm({
              title: t("data.delete.title"),
              body: body,
              confirmLabel: t("data.delete.confirm"),
              cancelLabel: t("data.cancel"),
              danger: true
            })
          : Promise.resolve(window.confirm(body));
        return ask.then(function (answer) {
          if (!answer) return null;
          return fetch("/api/v1/data/datasets/" + dataset.id, {
            method: "DELETE",
            headers: authHeaders({}),
            cache: "no-store"
          }).then(function (response) {
            if (!response.ok) throw new Error("delete_failed");
            if (state.current && state.current.id === dataset.id) state.current = null;
            clearAfterDelete();
            loadDatasets();
            loadOverview();  // the totals changed; recount instead of leaving the old ones
            alertBox(t("data.delete.done"), "good");
          }).catch(function () {
            alertBox(t("data.delete.failed"), "bad");
          });
        });
      })
      .catch(function () { alertBox(t("data.delete.failed"), "bad"); });
  }

  /* Whatever was on screen came from the dataset that just went away. Empty it
     instead of leaving numbers that no longer have data behind them. */
  function clearAfterDelete() {
    ["report-title", "report-kpis", "report-columns", "report-issues", "report-history",
     "kpi-grid", "kpi-rows", "analytics-trend", "dash-trend", "dash-top"].forEach(function (id) {
      var el = document.getElementById(id);
      if (el) el.innerHTML = "";
    });
    var rows = document.getElementById("kpi-detail-rows");
    if (rows) rows.innerHTML = "";
  }


  /* The organisation at a glance: counts the server computed, each one from
     this organisation's own rows. A number nobody measured says so. */
  /* A deployment that keeps its database on the container filesystem loses
     every account and every row on the next deploy. That is not something a
     person should find out afterwards, so the page says it. */
  function warnAboutStorage() {
    var box = document.getElementById("storage-warning");
    if (!box) return;
    fetch("/api/v1/meta", { credentials: "same-origin", cache: "no-store" })
      .then(function (response) { return response.ok ? response.json() : null; })
      .then(function (body) {
        var persistent = body && body.database ? body.database.persistent : null;
        if (persistent !== false) return;
        box.textContent = t("storage.atRisk");
        box.className = "alert error";
      })
      .catch(function () { /* the page works without the warning */ });
  }

  function loadOverview() {
    var cards = document.getElementById("ov-cards");
    if (!cards) return;
    fetch("/api/v1/overview", { headers: authHeaders({}), cache: "no-store" })
      .then(function (response) { return response.ok ? response.json() : null; })
      .then(function (data) {
        if (!data) return;
        var items = [
          [t("ov.datasets"), data.datasets],
          [t("ov.rows"), data.rows],
          [t("ov.quality"), data.quality_score === null || data.quality_score === undefined ? null : data.quality_score + "%"],
          [t("ov.reports"), data.reports],
          [t("ov.decisions"), data.decisions_pending],
          [t("ov.forecast"), data.datasets_with_dates]
        ];
        cards.innerHTML = "";
        items.forEach(function (pair) {
          var card = node("div", "kpi");
          card.appendChild(node("div", "label", pair[0]));
          card.appendChild(node("div", "value", pair[1] === null || pair[1] === undefined
            ? t("ov.notavailable")
            : (typeof pair[1] === "number" ? number(pair[1]) : pair[1])));
          cards.appendChild(card);
        });
        var health = document.getElementById("ov-health");
        if (health) {
          var info = data.health || {};
          var engines = { postgresql: "PostgreSQL", sqlite: "SQLite", mysql: "MySQL" };
          var storage = info.persistent === true
            ? t("ov.storage.persistent")
            : (info.persistent === false ? t("ov.storage.atrisk") : t("ov.storage.unknown"));
          health.textContent = info.database
            ? t("ov.healthy")
                .replace("{engine}", engines[info.engine] || info.engine || t("ov.storage.unknown"))
                .replace("{storage}", storage)
                .replace("{version}", info.version || "-")
            : t("ov.unhealthy");
          health.className = info.database ? "muted" : "alert error";
        }
        var activity = document.getElementById("ov-activity");
        if (activity) {
          activity.innerHTML = "";
          if (!data.activity || !data.activity.length) {
            activity.appendChild(node("div", "empty", t("ov.nothing")));
            return;
          }
          var table = node("table", "audit");
          var head = node("tr");
          [t("app.audit.action"), t("app.audit.entity"), t("app.audit.when")].forEach(function (label) {
            head.appendChild(node("th", null, label));
          });
          var thead = node("thead");
          thead.appendChild(head);
          table.appendChild(thead);
          var body = node("tbody");
          data.activity.forEach(function (entry) {
            var row = node("tr");
            var action = node("td");
            action.appendChild(node("span", "mono", entry.action));
            row.appendChild(action);
            row.appendChild(node("td", null, entry.entity_type || "-"));
            row.appendChild(node("td", "mono", when(entry.created_at)));
            body.appendChild(row);
          });
          table.appendChild(body);
          activity.appendChild(table);
        }
      })
      .catch(function () {});
  }

  function openDataset(id) {
    fetch("/api/v1/data/datasets/" + id, { headers: authHeaders({}), cache: "no-store" })
      .then(function (response) { return response.ok ? response.json() : null; })
      .then(function (dataset) {
        if (!dataset) return;
        showReport(dataset);
        showDashboard(dataset.id);
        loadAnalytics(dataset.id);
      });
  }


  /* Turn a coded issue into a sentence in the current language. The server
     sentence is only a fallback for a code this page does not know yet. */
  function issueText(issue) {
    if (!issue || !issue.code) return issue && issue.message ? issue.message : "";
    var template = t("issue." + issue.code);
    if (!template || template === "issue." + issue.code) return issue.message || "";
    var params = issue.params || {};
    return template.replace(/\{(\w+)\}/g, function (match, name) {
      return params[name] === undefined || params[name] === null ? match : String(params[name]);
    });
  }


  /* Rename, retype or drop one column. Each action calls the API and then
     reloads the dataset, so the table always shows what the server stored. */
  function columnActions(dataset, column) {
    var cell = node("td", "col-actions");

    var nameInput = document.createElement("input");
    nameInput.type = "text";
    nameInput.value = column.name;
    nameInput.setAttribute("aria-label", t("data.action.rename"));
    nameInput.className = "mini-input";
    cell.appendChild(nameInput);

    var save = node("button", "btn btn-ghost mini", t("data.action.save"));
    save.type = "button";
    save.addEventListener("click", function () {
      columnRequest(dataset.id, { action: "rename", position: column.position, name: nameInput.value });
    });
    cell.appendChild(save);

    var typeSelect = document.createElement("select");
    typeSelect.className = "mini-input";
    ["integer", "number", "date", "boolean", "text"].forEach(function (type) {
      var option = node("option", null, t("data.type." + type));
      option.value = type;
      if (column.detected_type === type) option.selected = true;
      typeSelect.appendChild(option);
    });
    typeSelect.setAttribute("aria-label", t("data.col.type"));
    typeSelect.addEventListener("change", function () {
      columnRequest(dataset.id, {
        action: "type",
        position: column.position,
        column_type: typeSelect.value
      });
    });
    cell.appendChild(typeSelect);

    var drop = node("button", "btn btn-ghost mini danger", t("data.action.drop"));
    drop.type = "button";
    drop.addEventListener("click", function () {
      columnRequest(dataset.id, { action: "drop", position: column.position });
    });
    cell.appendChild(drop);
    return cell;
  }

  function columnRequest(datasetId, body) {
    fetch("/api/v1/data/datasets/" + datasetId + "/columns", {
      method: "POST",
      headers: authHeaders({ "Content-Type": "application/json" }),
      body: JSON.stringify(body),
      cache: "no-store"
    })
      .then(function (response) {
        if (response.ok) return response.json();
        return response.json().then(function (payload) {
          var message = payload && payload.error ? payload.error.message : t("data.failed");
          throw new Error(message);
        });
      })
      .then(function (dataset) {
        alertBox(t("data.column.saved"), "good");
        showReport(dataset);
        showDashboard(dataset.id);
        loadDatasets();
      })
      .catch(function (error) { alertBox(error.message || t("data.failed"), "bad"); });
  }

  /* ---------------- import history ---------------- */
  function loadHistory(datasetId) {
    var wrap = document.getElementById("report-history");
    if (!wrap) return;
    wrap.innerHTML = "";
    fetch("/api/v1/data/datasets/" + datasetId + "/runs", { headers: authHeaders({}), cache: "no-store" })
      .then(function (response) { return response.ok ? response.json() : null; })
      .then(function (payload) {
        if (!payload || !payload.runs || !payload.runs.length) {
          wrap.appendChild(node("p", "muted", t("data.history.none")));
          return;
        }
        var table = node("table", "grid");
        var thead = node("thead");
        var head = node("tr");
        [t("data.history.when"), t("data.history.rows"), t("data.history.quality")].forEach(function (label) {
          head.appendChild(node("th", null, label));
        });
        thead.appendChild(head);
        table.appendChild(thead);
        var tbody = node("tbody");
        payload.runs.forEach(function (run) {
          var row = node("tr");
          row.appendChild(node("td", "mono", when(run.created_at)));
          row.appendChild(node("td", "mono", run.rows_accepted + " / " + run.rows_total));
          row.appendChild(node("td", "mono", number(run.quality_score)));
          tbody.appendChild(row);
        });
        table.appendChild(tbody);
        wrap.appendChild(table);
      })
      .catch(function () { wrap.appendChild(node("p", "muted", t("data.history.none"))); });
  }


  /* ---------------- analytics ---------------- */
  function initAnalytics() {
    var apply = document.getElementById("apply");
    if (apply) {
      apply.addEventListener("click", function () {
        if (state.current) loadAnalytics(state.current.id);
      });
    }
  }

  function loadAnalytics(datasetId) {
    var section = document.getElementById("analytics");
    var grid = document.getElementById("kpi-grid");
    if (!section || !grid) return;
    var start = document.getElementById("start");
    var end = document.getElementById("end");
    var compare = document.getElementById("compare");
    var query = [];
    if (start && start.value) query.push("start=" + encodeURIComponent(start.value));
    if (end && end.value) query.push("end=" + encodeURIComponent(end.value));
    query.push("compare=" + (compare && compare.checked ? "previous" : "none"));

    fetch("/api/v1/data/datasets/" + datasetId + "/analytics?" + query.join("&"), {
      headers: authHeaders({}),
      cache: "no-store"
    })
      .then(function (response) { return response.ok ? response.json() : null; })
      .then(function (payload) {
        if (!payload) return;
        section.classList.remove("hidden");
        renderAnalytics(payload);
      });
  }

  function renderAnalytics(payload) {
    var grid = document.getElementById("kpi-grid");
    if (!grid) return;
    grid.innerHTML = "";
    (payload.kpis || []).forEach(function (kpi) {
      var card = node("div", "kpi-card" + (kpi.available ? "" : " muted-card"));
      if (kpi.available) {
        card.classList.add("clickable");
        card.setAttribute("role", "button");
        card.setAttribute("tabindex", "0");
        card.title = t("analytics.rows.open");
        card.addEventListener("click", function () {
          loadRows(state.current ? state.current.id : null, kpi);
        });
        card.addEventListener("keydown", function (event) {
          if (event.key === "Enter" || event.key === " ") {
            event.preventDefault();
            loadRows(state.current ? state.current.id : null, kpi);
          }
        });
      }
      card.appendChild(node("div", "kpi-name", kpi.name));

      if (!kpi.available) {
        card.appendChild(node("div", "kpi-value faint", t("analytics.unavailable")));
        /* "Not available" on its own left a person with the equation and no
           way forward: say where the column is mapped, and link there
           (launch check, item 3). */
        var fix = node("a", "kpi-fix", t("analytics.unavailable.fix"));
        fix.href = "/app#data";
        card.appendChild(fix);
      } else {
        card.appendChild(node("div", "kpi-value", number(kpi.value)));
        if (kpi.change_percent !== null && kpi.change_percent !== undefined) {
          var trend = node("div", "kpi-change" + (kpi.change_percent >= 0 ? " up" : " down"),
            (kpi.change_percent >= 0 ? "+" : "") + kpi.change_percent + "% " + t("analytics.vs.previous"));
          card.appendChild(trend);
        }
      }
      if (kpi.warning) {
        var caution = node("div", "kpi-warning", kpi.warning);
        card.appendChild(caution);
      }
      card.appendChild(node("div", "kpi-def", kpi.definition));
      card.appendChild(node("div", "kpi-formula", t("analytics.formula") + ": " + kpi.formula));
      if (kpi.columns_used && kpi.columns_used.length) {
        card.appendChild(node("div", "kpi-source", t("analytics.columns") + ": " + kpi.columns_used.join(", ")));
      }
      grid.appendChild(card);
    });

    var trend = document.getElementById("analytics-trend");
    if (trend) {
      trend.innerHTML = "";
      if (!payload.series || !payload.series.length) {
        trend.appendChild(node("p", "muted", t("data.no.trend")));
      } else {
        var points = payload.series.map(function (point) {
          return { period: point.period, measure: point.value, rows: point.rows };
        });
        trend.appendChild(barChart(points, true, trend));
      }
      var source = node("p", "muted", t("analytics.source") + ": " + payload.dataset_name + " (" + payload.source_file + ")");
      trend.appendChild(source);
    }
  }


  /* The rows a KPI was computed from, so a number can be checked instead of
     trusted. Uses the same period filter as the cards above it. */
  function loadRows(datasetId, kpi) {
    var wrap = document.getElementById("kpi-detail-rows");
    if (!wrap || !datasetId) return;
    var start = document.getElementById("start");
    var end = document.getElementById("end");
    var query = ["limit=50"];
    if (start && start.value) query.push("start=" + encodeURIComponent(start.value));
    if (end && end.value) query.push("end=" + encodeURIComponent(end.value));

    wrap.innerHTML = "";
    wrap.appendChild(node("p", "muted", t("data.loading")));

    fetch("/api/v1/data/datasets/" + datasetId + "/rows?" + query.join("&"), {
      headers: authHeaders({}),
      cache: "no-store"
    })
      .then(function (response) { return response.ok ? response.json() : null; })
      .then(function (payload) {
        wrap.innerHTML = "";
        if (!payload) {
          wrap.appendChild(node("p", "muted", t("data.failed")));
          return;
        }
        var heading = node("h3", null, t("analytics.rows.title") + " " + kpi.name + " (" + payload.total + ")");
        wrap.appendChild(heading);

        var table = node("table", "grid");
        var thead = node("thead");
        var head = node("tr");
        head.appendChild(node("th", null, "#"));
        (payload.columns || []).forEach(function (name) { head.appendChild(node("th", null, name)); });
        thead.appendChild(head);
        table.appendChild(thead);
        var tbody = node("tbody");
        (payload.rows || []).forEach(function (row) {
          var tr = node("tr");
          /* The file's totals row and its exact duplicates are not counted, so
             they stay visible here with the reason instead of disappearing
             (content review, 27 Dec 2026). */
          if (row.excluded) {
            tr.className = "row-excluded";
          }
          var number = node("td", "mono", row.row_number);
          if (row.excluded) {
            number.appendChild(
              node("span", "map-tag", t(row.excluded === "totals" ? "data.row.totals" : "data.row.duplicate"))
            );
          }
          tr.appendChild(number);
          (row.values || []).forEach(function (value) { tr.appendChild(node("td", "mono", value)); });
          tbody.appendChild(tr);
        });
        table.appendChild(tbody);
        wrap.appendChild(table);

        if (payload.total > (payload.rows || []).length) {
          wrap.appendChild(node("p", "muted", t("analytics.rows.more")));
        }
      })
      .catch(function () {
        wrap.innerHTML = "";
        wrap.appendChild(node("p", "muted", t("data.failed")));
      });
  }


  function renderFillControls(dataset) {
    var select = document.getElementById("fill-column");
    if (!select) return;
    select.innerHTML = "";
    (dataset.column_profiles || []).forEach(function (column) {
      var option = node("option", null, column.name);
      option.value = column.name;
      select.appendChild(option);
    });
  }

  var MAPPABLE = ["date", "revenue", "units", "stock", "reorder", "cost", "sku", "region"];

  /* How a money column is read. The same rule the server applies: an explicit
     word in the name decides, and anything else is a line total. Shown beside
     the mapping so nobody has to guess which reading the figures used. */
  function basisOverride(spec) {
    var lowered = String(spec || "").toLowerCase();
    if (lowered.indexOf("unit:") === 0) return "per_unit";
    if (lowered.indexOf("total:") === 0) return "total";
    return null;
  }

  /* "unit:cost" in the saved mapping is the cost column read per unit; the
     dropdown shows the column itself. */
  function stripBasis(spec) {
    return String(spec || "").replace(/^(unit|total):/i, "");
  }

  function basisOf(name) {
    var lowered = String(name || "").toLowerCase();
    var total = ["total", "cogs", "line", "amount", "sum", "اجمالي", "إجمالي", "مجموع"];
    var unit = ["unit", "per unit", "per_unit", "perunit", "each", "price", "سعر", "للوحدة", "للوحده", "الوحدة"];
    var hasUnit = unit.some(function (word) { return lowered.indexOf(word) !== -1; });
    var hasTotal = total.some(function (word) { return lowered.indexOf(word) !== -1; });
    if (hasTotal && lowered.indexOf("unit") === -1) return "total";
    if (hasUnit) return "per_unit";
    return "total";
  }

  function fillColumnSelect(select, columns, preferred) {
    if (!select) return;
    select.innerHTML = "";
    columns.forEach(function (column) {
      var option = node("option", null, column.name);
      option.value = column.name;
      select.appendChild(option);
    });
    if (preferred) select.value = preferred;
  }

  function looksLike(name, words) {
    var lowered = String(name || "").toLowerCase();
    return words.some(function (word) { return lowered.indexOf(word) !== -1; });
  }

  function renderMapping(dataset) {
    var grid = document.getElementById("map-grid");
    if (!grid) return;
    grid.innerHTML = "";
    var current = dataset.column_roles || {};
    /* What the engine is really using: the saved mapping, plus the column the
       name detection picks for every role left alone. Showing an empty
       dropdown while the dashboard reads that column made the page look like
       it had not understood the file (launch check, item 3). */
    var detected = dataset.detected_roles || {};
    var columns = dataset.column_profiles || [];
    MAPPABLE.forEach(function (role) {
      var cell = node("div", "map-cell");
      cell.appendChild(node("span", "map-role", t("data.role." + role)));
      var select = document.createElement("select");
      select.className = "mini-input";
      select.setAttribute("data-role", role);
      var none = node("option", null, t("data.map.none"));
      none.value = "";
      select.appendChild(none);
      var saved = stripBasis(current[role]);
      /* Revenue may be computed rather than named: "quantity*unit_price" has no
         column of its own, so the dropdown shows the price column the sum is
         built from instead of falling back to "not mapped". */
      var parts = saved.indexOf("*") !== -1 ? saved.split("*") : null;
      if (parts) saved = parts[1].trim();
      columns.forEach(function (column) {
        var option = node("option", null, column.name);
        option.value = column.name;
        if (saved === column.name) option.selected = true;
        else if (!saved && detected[role] === column.name) option.selected = true;
        select.appendChild(option);
      });
      cell.appendChild(select);
      /* The dropdown was filled by the engine, not by the reader. Saying so
         turns a silent default into something they can check, and it is the
         difference between "it understood my file" and "it left everything
         unmapped" (first-60-seconds review, 27 Dec 2026). */
      if (parts) {
        cell.appendChild(node("span", "map-tag", t("data.map.derived")));
      } else if (!current[role] && detected[role]) {
        cell.appendChild(node("span", "map-tag", t("data.map.auto")));
      }
      if (role === "revenue" || role === "cost") {
        /* Whether a money column is one unit or a whole line decides profit:
           reading a unit cost as a line total reported a 99.9% margin on the
           live site. It used to be a read-only hint; it is now a choice that
           is saved with the mapping (smoke test, item 1). */
        var basisSelect = document.createElement("select");
        basisSelect.className = "mini-input map-basis";
        basisSelect.setAttribute("data-basis-role", role);
        var unitOption = node("option", null, t("data.map.perUnit"));
        unitOption.value = "unit";
        var totalOption = node("option", null, t("data.map.lineTotal"));
        totalOption.value = "total";
        basisSelect.appendChild(unitOption);
        basisSelect.appendChild(totalOption);
        var chosen = basisOverride(current[role]) || basisOf(current[role] || detected[role] || "");
        basisSelect.value = chosen === "per_unit" ? "unit" : "total";
        cell.appendChild(basisSelect);
      }
      grid.appendChild(cell);
    });

    /* Revenue can be computed when the file has a quantity and a price but no
       revenue column: quantity times price is the line's revenue. */
    var note = document.getElementById("map-auto-note");
    if (note) {
      var anyRole = Object.keys(current).length + Object.keys(detected).length;
      note.textContent = anyRole ? "" : t("data.map.nonefound");
      note.classList.toggle("hidden", !!anyRole);
    }

    var deriveBox = document.getElementById("map-derive-on");
    var unitsSelect = document.getElementById("map-derive-units");
    var priceSelect = document.getElementById("map-derive-price");
    if (!deriveBox || !unitsSelect || !priceSelect) return;
    var spec = String(current.revenue || "");
    var parts = spec.indexOf("*") !== -1 ? spec.split("*") : null;
    var quantityGuess = (columns.filter(function (column) {
      return looksLike(column.name, ["quantity", "units", "qty", "sold", "كمية", "وحدات"]);
    })[0] || {}).name;
    var priceGuess = (columns.filter(function (column) {
      return looksLike(column.name, ["price", "سعر"]);
    })[0] || {}).name;
    fillColumnSelect(unitsSelect, columns, parts ? parts[0].trim() : quantityGuess);
    fillColumnSelect(priceSelect, columns, parts ? parts[1].trim() : priceGuess);
    var hasRevenueColumn = columns.some(function (column) {
      return looksLike(column.name, ["revenue", "sales", "amount", "income", "ايراد", "إيراد", "مبيعات"]);
    });
    deriveBox.checked = parts !== null || (!current.revenue && !hasRevenueColumn && !!(quantityGuess && priceGuess));
  }

  function refreshBasisHints() {
    /* Kept for the callers that still ask; the basis is a choice now. */
  }

  function applyFill() {
    if (!state.current) return;
    var column = document.getElementById("fill-column");
    var strategy = document.getElementById("fill-strategy");
    var value = document.getElementById("fill-value");
    if (!column || !column.value) return;
    var body = { fill: { column: column.value, strategy: strategy ? strategy.value : "constant" } };
    if (body.fill.strategy === "constant") body.fill.value = value ? value.value : "";
    fetch("/api/v1/data/datasets/" + state.current.id + "/clean", {
      method: "POST",
      headers: authHeaders({ "Content-Type": "application/json" }),
      body: JSON.stringify(body),
      cache: "no-store"
    })
      .then(function (response) {
        if (response.ok) return response.json();
        return response.json().then(function (payload) {
          throw new Error(payload && payload.error ? payload.error.message : t("data.failed"));
        });
      })
      .then(function (dataset) {
        alertBox(t("data.fill.done"), "good");
        showReport(dataset);
        showDashboard(dataset.id);
        loadAnalytics(dataset.id);
        loadDatasets();
      })
      .catch(function (error) { alertBox(error.message, "bad"); });
  }

  function saveMapping() {
    if (!state.current) return;
    var mapping = {};
    var selects = document.querySelectorAll("#map-grid select[data-role]");
    for (var index = 0; index < selects.length; index += 1) {
      var role = selects[index].getAttribute("data-role");
      if (!selects[index].value) continue;
      mapping[role] = selects[index].value;
      if (role === "revenue" || role === "cost") {
        var basis = document.querySelector('#map-grid select[data-basis-role="' + role + '"]');
        if (basis && selects[index].value.indexOf("*") === -1) {
          mapping[role] = (basis.value === "unit" ? "unit:" : "total:") + selects[index].value;
        }
      }
    }
    /* A computed revenue replaces whatever column was chosen for it: the file
       has no revenue column, so quantity times price is the revenue. */
    var deriveBox = document.getElementById("map-derive-on");
    if (deriveBox && deriveBox.checked) {
      var units = document.getElementById("map-derive-units");
      var price = document.getElementById("map-derive-price");
      if (units && price && units.value && price.value) {
        mapping.revenue = units.value + "*" + price.value;
      }
    }
    fetch("/api/v1/data/datasets/" + state.current.id + "/mapping", {
      method: "POST",
      headers: authHeaders({ "Content-Type": "application/json" }),
      body: JSON.stringify({ mapping: mapping }),
      cache: "no-store"
    })
      .then(function (response) {
        if (response.ok) return response.json();
        return response.json().then(function (payload) {
          throw new Error(payload && payload.error ? payload.error.message : t("data.failed"));
        });
      })
      .then(function (dataset) {
        alertBox(t("data.map.saved"), "good");
        showReport(dataset);
        loadAnalytics(dataset.id);
      })
      .catch(function (error) { alertBox(error.message, "bad"); });
  }

  /* ---------------- quality report ---------------- */

  function showReport(dataset) {
    var section = document.getElementById("report");
    if (!section) return;
    state.current = dataset;
    section.classList.remove("hidden");

    var title = document.getElementById("report-title");
    if (title) title.textContent = dataset.name;
    var sub = document.getElementById("report-sub");
    if (sub) {
      sub.textContent =
        dataset.source_filename +
        (dataset.sheet_name ? " · " + dataset.sheet_name : "") +
        " · " + t("data.report.sub");
    }

    var kpis = document.getElementById("report-kpis");
    if (kpis) {
      kpis.innerHTML = "";
      [
        [t("data.kpi.rows"), number(dataset.rows)],
        [t("data.kpi.columns"), number(dataset.columns)],
        [t("data.kpi.quality"), number(dataset.quality_score)],
        [t("data.kpi.missing"), number(dataset.missing_cells)],
        [t("data.kpi.duplicates"), number(dataset.duplicate_rows)]
      ].forEach(function (pair) {
        var card = node("div", "kpi");
        card.appendChild(node("div", "label", pair[0]));
        card.appendChild(node("div", "value", pair[1]));
        kpis.appendChild(card);
      });
    }

    var columns = document.getElementById("report-columns");
    if (columns) {
      columns.innerHTML = "";
      var table = node("table", "grid");
      var thead = node("thead");
      var head = node("tr");
      [t("data.col.column"), t("data.col.type"), t("data.col.missing"), t("data.col.distinct"), t("data.col.sample"), t("data.col.actions")].forEach(function (label) {
        head.appendChild(node("th", null, label));
      });
      thead.appendChild(head);
      table.appendChild(thead);
      var tbody = node("tbody");
      (dataset.column_profiles || []).forEach(function (column) {
        var row = node("tr");
        row.appendChild(node("td", null, column.name));
        row.appendChild(node("td", null, t("data.type." + column.detected_type) || column.detected_type));
        row.appendChild(node("td", "mono", number(column.null_count)));
        row.appendChild(node("td", "mono", number(column.distinct_count)));
        row.appendChild(node("td", "mono", (column.sample_values || []).slice(0, 3).join(", ")));
        row.appendChild(columnActions(dataset, column));
        tbody.appendChild(row);
      });
      table.appendChild(tbody);
      columns.appendChild(table);
    }

    loadHistory(dataset.id);
    renderFillControls(dataset);
    renderMapping(dataset);

    var issues = document.getElementById("report-issues");
    if (issues) {
      issues.innerHTML = "";
      var heading = node("h3", null, t("data.issues"));
      issues.appendChild(heading);
      if (!dataset.issues || !dataset.issues.length) {
        issues.appendChild(node("p", "muted", t("data.issues.none")));
      } else {
        var list = node("ul", "issues");
        dataset.issues.forEach(function (issue) {
          var item = node("li", null, issueText(issue));
          if (issue.column_name) item.setAttribute("data-column", issue.column_name);
          list.appendChild(item);
        });
        issues.appendChild(list);
      }
    }
  }

  /* ---------------- dashboard ---------------- */

  function showDashboard(id) {
    var section = document.getElementById("dashboard");
    if (!section) return;
    fetch("/api/v1/data/datasets/" + id + "/dashboard", { headers: authHeaders({}), cache: "no-store" })
      .then(function (response) { return response.ok ? response.json() : null; })
      .then(function (payload) {
        if (!payload) return;
        state.dashboard = payload;
        section.classList.remove("hidden");
        renderDashboard(payload);
      });
  }

  function renderDashboard(payload) {
    var rows = document.getElementById("kpi-rows");
    if (rows) rows.textContent = number(payload.rows);
    var quality = document.getElementById("kpi-quality");
    var dataset = state.current;
    if (quality && dataset) quality.textContent = number(dataset.quality_score) + "%";

    var measure = payload.measure_column;
    var total = measure && payload.numeric_totals ? payload.numeric_totals[measure] : null;
    var measureCard = document.getElementById("kpi-measure");
    if (measureCard) {
      measureCard.textContent = measure ? number(total) : t("app.nodata");
      var label = measureCard.parentNode ? measureCard.parentNode.querySelector(".label") : null;
      if (label && measure) label.textContent = t("data.total.ofColumn").replace("{column}", measure);
    }

    var trend = document.getElementById("dash-trend");
    if (trend) {
      trend.innerHTML = "";
      if (!payload.trend || !payload.trend.length) {
        trend.appendChild(node("p", "muted", t("data.no.trend")));
      } else {
        trend.appendChild(node("h3", null, t("data.trend") + (payload.date_column ? " · " + payload.date_column : "")));
        trend.appendChild(barChart(payload.trend, measure, trend));
      }
    }

    var top = document.getElementById("dash-top");
    if (top) {
      top.innerHTML = "";
      var names = Object.keys(payload.top_values || {});
      if (!names.length) {
        top.appendChild(node("p", "muted", t("data.no.top")));
      }
      names.forEach(function (name) {
        top.appendChild(node("h3", null, t("data.by") + " " + name));
        var max = 1;
        payload.top_values[name].forEach(function (item) { if (item.count > max) max = item.count; });
        var list = node("div", "bars");
        payload.top_values[name].forEach(function (item) {
          var row = node("div", "bar-row");
          row.appendChild(node("span", "bar-label", item.value));
          var track = node("span", "bar-track");
          var fill = node("span", "bar-fill");
          fill.style.width = Math.max(4, Math.round((item.count / max) * 100)) + "%";
          track.appendChild(fill);
          row.appendChild(track);
          row.appendChild(node("span", "bar-value mono", number(item.count)));
          list.appendChild(row);
        });
        top.appendChild(list);
      });
    }
  }

  /* A trend chart that stays readable on a phone. The chart used to be a fixed
     720x220 drawing stretched or squeezed to the panel, so on a narrow screen
     its 12px labels came out around 6px and the numbers ran into each other. It
     is now drawn at the width it will actually be shown at, with a minimum slot
     per bar: a series too wide for the screen scrolls sideways instead of
     shrinking, and a tight slot shortens the period label to its month. */
  function barChart(points, measure, host) {
    var available = host && host.clientWidth ? host.clientWidth : 0;
    if (!available || available < 240) available = 320;
    var padding = 24;
    var height = 220;
    var minSlot = 40;
    var width = Math.max(available, Math.round(points.length * minSlot + padding * 2));
    var max = 0;
    points.forEach(function (point) {
      var value = point.measure === null || point.measure === undefined ? point.rows : point.measure;
      if (value > max) max = value;
    });
    if (max <= 0) max = 1;
    var slot = (width - padding * 2) / points.length;
    var barWidth = Math.max(8, Math.min(56, slot * 0.6));
    var shortLabel = slot < 56;

    var svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("width", width);
    svg.setAttribute("height", height);
    svg.setAttribute("viewBox", "0 0 " + width + " " + height);
    svg.setAttribute("class", "chart chart-fixed");
    svg.setAttribute("role", "img");
    svg.setAttribute("aria-label", t("data.trend"));

    points.forEach(function (point, index) {
      var value = point.measure === null || point.measure === undefined ? point.rows : point.measure;
      var barHeight = Math.round(((height - padding * 2) * value) / max);
      var x = padding + slot * index + (slot - barWidth) / 2;
      var y = height - padding - barHeight;

      var bar = document.createElementNS("http://www.w3.org/2000/svg", "rect");
      bar.setAttribute("x", x);
      bar.setAttribute("y", y);
      bar.setAttribute("width", barWidth);
      bar.setAttribute("height", Math.max(2, barHeight));
      bar.setAttribute("rx", 6);
      bar.setAttribute("class", "bar");
      svg.appendChild(bar);

      var label = document.createElementNS("http://www.w3.org/2000/svg", "text");
      label.setAttribute("x", x + barWidth / 2);
      label.setAttribute("y", height - padding + 16);
      label.setAttribute("text-anchor", "middle");
      label.setAttribute("class", "axis");
      label.textContent = shortLabel ? String(point.period).replace(/^\d{4}[-/]/, "") : String(point.period);
      var full = document.createElementNS("http://www.w3.org/2000/svg", "title");
      full.textContent = point.period;
      label.appendChild(full);
      svg.appendChild(label);

      var amount = document.createElementNS("http://www.w3.org/2000/svg", "text");
      amount.setAttribute("x", x + barWidth / 2);
      amount.setAttribute("y", Math.max(14, y - 8));
      amount.setAttribute("text-anchor", "middle");
      amount.setAttribute("class", "axis strong");
      amount.textContent = number(value);
      svg.appendChild(amount);
    });

    if (width > available + 2) {
      var scroller = document.createElement("div");
      scroller.className = "chart-wrap";
      scroller.appendChild(svg);
      return scroller;
    }
    return svg;
  }

  function refreshLanguage() {
    if (state.current) showReport(state.current);
    if (state.dashboard) renderDashboard(state.dashboard);
    renderDatasets();
  }

  function init() {
    if (window.DAHEMA_PAGE !== "app") return;
    if (!document.getElementById("dropzone")) return;
    initUpload();
    initAnalytics();
    var fillButton = document.getElementById("fill-apply");
    if (fillButton) fillButton.addEventListener("click", applyFill);
    var mapButton = document.getElementById("map-save");
    if (mapButton) mapButton.addEventListener("click", saveMapping);
    var mapGrid = document.getElementById("map-grid");
    if (mapGrid) mapGrid.addEventListener("change", refreshBasisHints);
    var deriveBox = document.getElementById("map-derive-on");
    var deriveUnits = document.getElementById("map-derive-units");
    var derivePrice = document.getElementById("map-derive-price");
    function syncDerive() {
      var on = !!(deriveBox && deriveBox.checked);
      if (deriveUnits) deriveUnits.disabled = !on;
      if (derivePrice) derivePrice.disabled = !on;
    }
    if (deriveBox) deriveBox.addEventListener("change", syncDerive);
    syncDerive();
    loadDatasets();
    loadOverview();
    warnAboutStorage();
    var langButton = document.getElementById("lang");
    if (langButton) langButton.addEventListener("click", function () { setTimeout(refreshLanguage, 0); });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
