/* Data quality: the score history and the issue categories of every dataset. */
(function () {
  "use strict";

  function csrf() {
    var match = document.cookie.match(/(?:^|;\s*)dahema_csrf=([^;]+)/);
    return match ? decodeURIComponent(match[1]) : "";
  }

  function alertBox(message, kind) {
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

  function formatWhen(iso) {
    if (!iso) return "—";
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
    body.innerHTML = datasets
      .map(function (item) {
        return (
          "<tr>" +
          "<td>" + item.name +
            ' <button class="btn btn-ghost btn-small" data-reimport="' + item.dataset_id + '">' +
            "Replace file</button>" +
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
      wrap.innerHTML = '<div class="empty" data-i18n="quality.history.empty">No import run has been recorded yet.</div>';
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
          '<th>Run</th><th>Score</th><th>Accepted</th><th>Rejected</th>' +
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

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", function () { wireReimport(); init(); });
  else { wireReimport(); init(); }
})();
