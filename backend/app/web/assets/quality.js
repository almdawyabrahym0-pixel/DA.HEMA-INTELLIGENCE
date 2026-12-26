/* Data quality: the score history and the issue categories of every dataset. */
(function () {
  "use strict";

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
    if (window.DAHEMA_UI && window.DAHEMA_UI.toast && (kind === "ok" || kind === "good")) window.DAHEMA_UI.toast(message, "ok");
    if (window.DAHEMA_UI) window.DAHEMA_UI.alert("quality-alert", message, kind);
  }

  function formatScore(score) {
    return score === null || score === undefined ? "—" : (Math.round(score * 10) / 10) + "%";
  }

  function formatChange(current, previous) {
    if (current === null || previous === null || previous === undefined) return "—";
    var delta = Math.round((current - previous) * 10) / 10;
    if (delta === 0) return "0";
    return (delta > 0 ? "+" : "") + delta;
  }

  /* One date format for the whole app: the one saved in settings, the same
     helper every other table uses. toLocaleString() alone gave an American
     date on this page while the rest of the app followed the preference. */
  function formatWhen(iso) {
    if (!iso) return "—";
    if (window.DAHEMA_DATE && window.DAHEMA_DATE.format) return window.DAHEMA_DATE.format(iso);
    var when = new Date(iso);
    return isNaN(when.getTime()) ? "—" : when.toLocaleString();
  }

  function categoryChips(categories) {
    if (!categories || !categories.length) return '<span class="muted">—</span>';
    return categories
      .map(function (item) {
        return '<span class="pill">' + item.type + " · " + item.count + "</span>";
      })
      .join(" ");
  }

  function renderTable(datasets) {
    var body = document.getElementById("quality-body");
    var table = document.getElementById("quality-table");
    if (!body || !table) return;
    if (!datasets.length) {
      table.classList.add("hidden");
      if (window.DAHEMA_UI) window.DAHEMA_UI.empty("quality-empty", "", true);
      return;
    }
    table.classList.remove("hidden");
    if (window.DAHEMA_UI) window.DAHEMA_UI.empty("quality-empty", "", false);
    var fixSelect = document.getElementById("fix-dataset");
    if (fixSelect) {
      var keep = fixSelect.value;
      fixSelect.innerHTML = "";
      datasets.forEach(function (item) {
        var option = document.createElement("option");
        option.value = item.dataset_id;
        option.textContent = item.name;
        fixSelect.appendChild(option);
      });
      if (keep) fixSelect.value = keep;
    }
    body.innerHTML = datasets
      .map(function (item) {
        return (
          "<tr>" +
          '<td><span class="ds-name">' + item.name + "</span>" +
            ' <button class="btn btn-ghost btn-small ds-replace" data-reimport="' + item.dataset_id + '">' +
            (window.DAHEMA_I18N && (window.DAHEMA_I18N[document.documentElement.lang || "en"] || {})["quality.replaceFile"] || "Replace file") + "</button>" +
            '<input type="file" class="hidden" id="file-' + item.dataset_id + '" accept=".csv,.xlsx,.json" />' +
            "</td>" +
          '<td dir="ltr">' + formatScore(item.latest_score) + "</td>" +
          '<td dir="ltr">' + formatChange(item.latest_score, item.previous_score) + "</td>" +
          '<td dir="ltr">' + (item.rows_accepted === null ? "—" : item.rows_accepted) + "</td>" +
          '<td dir="ltr">' + (item.rows_rejected === null ? "—" : item.rows_rejected) + "</td>" +
          '<td dir="ltr">' + formatWhen(item.latest_run_at) + "</td>" +
          "<td>" + categoryChips(item.issue_categories) + "</td>" +
          "</tr>"
        );
      })
      .join("");
  }

  function renderHistory(datasets) {
    var wrap = document.getElementById("quality-history");
    if (!wrap) return;
    var withRuns = datasets.filter(function (item) { return item.history && item.history.length; });
    if (!withRuns.length) {
      wrap.innerHTML = '<div class="empty">' + t("quality.history.empty") + "</div>";
      return;
    }
    wrap.innerHTML = withRuns
      .map(function (item) {
        var rows = item.history
          .map(function (run) {
            return (
              "<tr><td dir=\"ltr\">" + formatWhen(run.at) + "</td>" +
              '<td dir="ltr">' + formatScore(run.score) + "</td>" +
              '<td dir="ltr">' + run.accepted + "</td>" +
              '<td dir="ltr">' + run.rejected + "</td></tr>"
            );
          })
          .join("");
        return (
          '<h3 style="margin-block:18px 6px">' + item.name + "</h3>" +
          '<table class="grid"><thead><tr>' +
          "<th>" + t("quality.history.col.run") + "</th>" +
          "<th>" + t("quality.history.col.score") + "</th>" +
          "<th>" + t("quality.history.col.accepted") + "</th>" +
          "<th>" + t("quality.history.col.rejected") + "</th>" +
          "</tr></thead><tbody>" + rows + "</tbody></table>"
        );
      })
      .join("");
  }

  function reimport(datasetId, file) {
    var body = new FormData();
    body.append("file", file);
    alertBox("Importing the new file over this dataset...", "info");
    fetch("/api/v1/data/datasets/" + datasetId + "/reimport", {
      method: "POST",
      headers: { "X-CSRF-Token": csrf() },
      credentials: "same-origin",
      body: body
    })
      .then(function (response) {
        return response.json().then(function (payload) {
          if (!response.ok) {
            var detail = payload && payload.error ? payload.error.message : "The file was refused.";
            throw new Error(detail);
          }
          return payload;
        });
      })
      .then(function (payload) {
        alertBox("Re-imported: " + payload.rows + " rows, quality " + Math.round(payload.quality_score) + "%.", "ok");
        load();
      })
      .catch(function (error) { alertBox(error.message, "error"); });
  }

  function wireReimport() {
    document.addEventListener("click", function (event) {
      var button = event.target.closest ? event.target.closest("[data-reimport]") : null;
      if (!button) return;
      var input = document.getElementById("file-" + button.getAttribute("data-reimport"));
      if (input) input.click();
    });
    document.addEventListener("change", function (event) {
      var input = event.target;
      if (!input.id || input.id.indexOf("file-") !== 0 || !input.files || !input.files.length) return;
      reimport(input.id.slice(5), input.files[0]);
    });
  }

  function proposeCorrection() {
    var datasetId = document.getElementById("fix-dataset").value;
    if (!datasetId) { alertBox("Import a dataset first.", "error"); return; }
    var body = {
      correction: document.getElementById("fix-kind").value,
      column: document.getElementById("fix-column").value.trim() || null
    };
    var button = document.getElementById("fix-propose");
    button.disabled = true;
    fetch("/api/v1/data/datasets/" + datasetId + "/corrections", {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-CSRF-Token": csrf() },
      credentials: "same-origin",
      body: JSON.stringify(body)
    })
      .then(function (response) {
        return response.json().then(function (payload) {
          if (!response.ok) {
            var detail = payload && payload.error ? payload.error.message : (payload.detail || "The correction was refused.");
            throw new Error(typeof detail === "object" ? JSON.stringify(detail) : detail);
          }
          return payload;
        });
      })
      .then(function (decision) {
        button.disabled = false;
        alertBox(decision.summary + " Approve it on the Decisions page.", "ok");
      })
      .catch(function (error) {
        button.disabled = false;
        alertBox(error.message, "error");
      });
  }

  function load() {
    fetch("/api/v1/data/quality", {
      headers: { "X-CSRF-Token": csrf() },
      credentials: "same-origin",
      cache: "no-store"
    })
      .then(function (response) {
        if (response.status === 401 || response.status === 403) {
          window.location.replace("/login");
          return null;
        }
        return response.ok ? response.json() : Promise.reject(new Error("The quality report could not be loaded."));
      })
      .then(function (payload) {
        if (!payload) return;
        renderTable(payload.datasets || []);
        renderHistory(payload.datasets || []);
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
    load();
  }

  function boot() {
    var button = document.getElementById("fix-propose");
    if (button) button.addEventListener("click", proposeCorrection);
    wireReimport();
    init();
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
