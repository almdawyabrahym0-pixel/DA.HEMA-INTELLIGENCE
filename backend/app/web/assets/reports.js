/* Reports: generate a frozen set of figures, list what is stored, download it. */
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
  function ask(options) {
    if (window.DAHEMA_UI && window.DAHEMA_UI.confirm) return window.DAHEMA_UI.confirm(options);
    return Promise.resolve(window.confirm(options.title || "Are you sure?"));
  }

  function alertBox(message, kind) {
    if (window.DAHEMA_UI && window.DAHEMA_UI.toast && (kind === "ok" || kind === "good")) window.DAHEMA_UI.toast(message, "ok");
    if (window.DAHEMA_UI) window.DAHEMA_UI.alert("reports-alert", message, kind);
  }
  function periodLabel(report) {
    if (!report.period_start && !report.period_end) return t("reports.allData");
    return (report.period_start || "…") + " → " + (report.period_end || "…");
  }

  function loadDatasets() {
    return fetch("/api/v1/data/datasets", { headers: headers({}), cache: "no-store" })
      .then(function (response) { return response.ok ? response.json() : { datasets: [] }; })
      .then(function (payload) {
        var select = document.getElementById("dataset");
        if (!select) return;
        (payload.datasets || []).forEach(function (dataset) {
          var option = node("option", null, dataset.name);
          option.value = dataset.id;
          select.appendChild(option);
        });
      });
  }

  function loadReports() {
    if (window.DAHEMA_UI && window.DAHEMA_UI.skeleton) window.DAHEMA_UI.skeleton("reports-body", 3);
    return fetch("/api/v1/reports", { headers: headers({}), cache: "no-store" })
      .then(function (response) { return response.ok ? response.json() : { reports: [] }; })
      .then(function (payload) {
        var body = document.getElementById("reports-body");
        var empty = document.getElementById("reports-empty");
        if (!body) return;
        body.textContent = "";
        var reports = payload.reports || [];
        window.__reports = reports;
        if (!reports.length) {
          if (empty) empty.classList.remove("hidden");
          return;
        }
        if (empty) empty.classList.add("hidden");
        reports.forEach(function (report) {
          var row = node("tr");
          [
            [null, report.name],
            [null, report.dataset_name],
            ["mono nowrap", periodLabel(report)],
            ["mono", window.DAHEMA_DATE.format(report.created_at)],
            ["mono", report.kpi_count]
          ].forEach(function (pair, index) {
            var cell = node("td", pair[0], pair[1]);
            cell.setAttribute("data-label", columnNames()[index] || "");
            row.appendChild(cell);
          });
          var actions = node("td", "row-actions");
          ["csv", "xlsx", "pdf"].forEach(function (format) {
            var link = node("a", "btn btn-ghost", format.toUpperCase());
            link.href = "/api/v1/reports/" + report.id + "/download." + format;
            link.addEventListener("click", function (event) {
              event.preventDefault();
              download(report.id, format);
            });
            actions.appendChild(link);
          });
          var email = node("button", "btn btn-ghost",
            mailConfigured === false ? t("reports.emailDownload") : t("reports.email"));
          email.type = "button";
          email.addEventListener("click", function () { emailReport(report.id); });
          actions.appendChild(email);
          var remove = node("button", "btn btn-ghost", t("reports.delete"));
          remove.type = "button";
          remove.addEventListener("click", function () { removeReport(report.id); });
          actions.appendChild(remove);
          row.appendChild(actions);
          body.appendChild(row);
        });
      });
  }

  /* The header of each column, so a card on a phone still says what a value
     is (review item 10). */
  function columnNames() {
    var table = document.getElementById("reports-table");
    if (!table || !table.tHead) return [];
    return Array.prototype.map.call(table.tHead.rows[0].cells, function (cell) {
      return cell.textContent.trim();
    });
  }

  function download(id, format) {
    fetch("/api/v1/reports/" + id + "/download." + format, { headers: headers({}), cache: "no-store" })
      .then(function (response) {
        if (!response.ok) throw new Error(t("reports.downloadFailed"));
        var disposition = response.headers.get("content-disposition") || "";
        /* The real name is the RFC 5987 one; the plain filename is the ASCII
           fallback, which is all a client could read before a report called
           "تقرير QA" downloaded as "QA---2026.pdf" (QA item 3). */
        var utf8 = disposition.match(/filename\*=UTF-8''([^;]+)/i);
        var plain = disposition.match(/filename="([^"]+)"/);
        var name = plain ? plain[1] : "report." + format;
        if (utf8) {
          try { name = decodeURIComponent(utf8[1]); } catch (error) { /* keep the fallback */ }
        }
        return response.blob().then(function (blob) {
          return { blob: blob, name: name };
        });
      })
      .then(function (result) {
        var url = URL.createObjectURL(result.blob);
        var link = document.createElement("a");
        link.href = url;
        link.download = result.name;
        document.body.appendChild(link);
        link.click();
        document.body.removeChild(link);
        setTimeout(function () { URL.revokeObjectURL(url); }, 2000);
        alertBox(t("reports.downloaded") + " " + result.name, "ok");
      })
      .catch(function (error) { alertBox(error.message, "error"); });
  }

  /* Review item 12: the Email button downloaded an .eml and then printed an
     instruction about .env, which is a build note shown to a customer. The
     page now asks the server whether mail is configured and labels the button
     for what it will actually do. */
  var mailConfigured = null;
  function loadMailState() {
    return fetch("/api/v1/meta", { credentials: "same-origin", cache: "no-store" })
      .then(function (response) { return response.ok ? response.json() : null; })
      .then(function (body) {
        mailConfigured = !!(body && body.mail && body.mail.configured);
        var row = document.getElementById("email-row");
        if (row) row.className = mailConfigured ? "form-row" : "form-row hidden";
        var note = document.getElementById("mail-note");
        if (note) {
          note.textContent = mailConfigured ? "" : t("reports.mailOffNote");
          note.className = mailConfigured ? "muted hidden" : "muted";
        }
        return mailConfigured;
      })
      .catch(function () { return null; });
  }

  function emailReport(id) {
    var field = document.getElementById("email-to");
    var address = field && field.value.trim() ? field.value.trim() : "";
    if (!address || address.indexOf("@") < 0) { alertBox(t("reports.needAddress")); return; }
    fetch("/api/v1/reports/" + id + "/send", {
      method: "POST",
      headers: headers({ "Content-Type": "application/json" }),
      credentials: "same-origin",
      body: JSON.stringify({ to: address })
    })
      .then(function (response) {
        return response.json().then(function (body) {
          if (response.ok) return { sent: true };
          if (body.code === "smtp_not_configured") {
            return { sent: false, message: body.message, fallback: true };
          }
          var detail = body.error ? body.error.message : (body.message || body.detail);
          throw new Error(typeof detail === "object" ? detail.message : (detail || t("reports.emailFailed")));
        });
      })
      .then(function (result) {
        if (result.sent) { alertBox(t("reports.sentTo") + " " + address, "ok"); return; }
        alertBox(t("reports.fallbackNote"));
        downloadEml(id, address);
      })
      .catch(function (error) { alertBox(error.message, "error"); });
  }

  function downloadEml(id, address) {
    fetch("/api/v1/reports/" + id + "/email.eml?to=" + encodeURIComponent(address) +
          "&sender=" + encodeURIComponent("reports@localhost"), { headers: headers({}), credentials: "same-origin" })
      .then(function (response) {
        if (!response.ok) throw new Error(t("reports.downloadFailed"));
        return response.blob();
      })
      .then(function (blob) {
        var url = URL.createObjectURL(blob);
        var link = document.createElement("a");
        link.href = url;
        link.download = "report.eml";
        document.body.appendChild(link);
        link.click();
        document.body.removeChild(link);
        setTimeout(function () { URL.revokeObjectURL(url); }, 2000);
      })
      .catch(function (error) { alertBox(error.message, "error"); });
  }

  function removeReport(id) {
    ask({
      title: t("confirm.deleteReport.title"),
      body: t("confirm.deleteReport.body"),
      confirmLabel: t("reports.delete")
    }).then(function (yes) {
      if (!yes) return;
      deleteReport(id);
    });
  }

  function deleteReport(id) {
    fetch("/api/v1/reports/" + id, { method: "DELETE", headers: headers({}), cache: "no-store" })
      .then(function (response) {
        if (!response.ok && response.status !== 204) throw new Error(t("reports.deleteFailed"));
        return loadReports();
      })
      .catch(function (error) { alertBox(error.message, "error"); });
  }

  function generate() {
    var select = document.getElementById("dataset");
    var name = document.getElementById("name");
    var start = document.getElementById("start");
    var end = document.getElementById("end");
    if (!select || !select.value) { alertBox(t("reports.pickDataset")); return; }
    var label = (name && name.value.trim()) || (select.options[select.selectedIndex].text + " report");
    alertBox("");
    fetch("/api/v1/reports", {
      method: "POST",
      headers: headers({ "Content-Type": "application/json" }),
      body: JSON.stringify({
        dataset_id: select.value,
        name: label,
        start: start && start.value ? start.value : null,
        end: end && end.value ? end.value : null
      })
    })
      .then(function (response) {
        return response.json().then(function (body) {
          if (!response.ok) {
            var detail = body && body.error ? body.error.message : (body.detail || t("reports.generateFailed"));
            throw new Error(typeof detail === "object" ? JSON.stringify(detail) : detail);
          }
          return body;
        });
      })
      .then(function (report) {
        alertBox(t("reports.generated") + " " + report.name, "ok");
        return loadReports();
      })
      .catch(function (error) { alertBox(error.message, "error"); });
  }

  function loadSchedules() {
    return fetch("/api/v1/report-schedules", { headers: headers({}), cache: "no-store" })
      .then(function (response) { return response.ok ? response.json() : []; })
      .then(function (schedules) {
        var body = document.getElementById("schedules-body");
        var empty = document.getElementById("schedules-empty");
        var select = document.getElementById("schedule-report");
        if (!body) return;
        body.textContent = "";
        if (select) {
          var current = select.value;
          select.textContent = "";
          (window.__reports || []).forEach(function (report) {
            var option = node("option", null, report.name);
            option.value = report.id;
            select.appendChild(option);
          });
          if (current) select.value = current;
        }
        if (!schedules.length) { if (empty) empty.classList.remove("hidden"); return; }
        if (empty) empty.classList.add("hidden");
        schedules.forEach(function (schedule) {
          var row = node("tr");
          row.appendChild(node("td", null, schedule.name));
          row.appendChild(node("td", null, schedule.recipients.join(", ")));
          row.appendChild(node("td", "mono nowrap", (schedule.next_run_at || "").replace("T", " ").slice(0, 16)));
          row.appendChild(node("td", "mono nowrap", schedule.last_run_at ? schedule.last_run_at.replace("T", " ").slice(0, 16) : "—"));
          row.appendChild(node("td", null, schedule.last_status || "—"));
          var actions = node("td", "row-actions");
          var now = node("button", "btn btn-ghost", t("delivery.runNow"));
          now.type = "button";
          now.addEventListener("click", function () {
            fetch("/api/v1/report-schedules/" + schedule.id + "/run-now", {
              method: "POST",
              headers: headers({ "Content-Type": "application/json" }),
              credentials: "same-origin",
              body: "{}"
            })
              .then(function (response) { return response.json(); })
              .then(function (result) {
                alertBox(
                  result.status === "sent"
                    ? t("delivery.sent")
                    : (result.error || t("delivery.notSent")),
                  result.status === "sent" ? "ok" : "info"
                );
                loadSchedules();
              })
              .catch(function () {});
          });
          actions.appendChild(now);
          var remove = node("button", "btn btn-ghost", t("delivery.remove"));
          remove.type = "button";
          remove.addEventListener("click", function () {
            fetch("/api/v1/report-schedules/" + schedule.id, {
              method: "DELETE",
              headers: headers({}),
              credentials: "same-origin"
            }).then(function () { loadSchedules(); }).catch(function () {});
          });
          actions.appendChild(remove);
          row.appendChild(actions);
          body.appendChild(row);
        });
      })
      .catch(function () {});
  }

  function createSchedule() {
    var select = document.getElementById("schedule-report");
    var to = document.getElementById("schedule-to");
    var hours = document.getElementById("schedule-hours");
    if (!select || !select.value) { alertBox(t("delivery.needReport"), "error"); return; }
    if (!to || !to.value) { alertBox(t("delivery.needAddress"), "error"); return; }
    fetch("/api/v1/report-schedules", {
      method: "POST",
      headers: headers({ "Content-Type": "application/json" }),
      credentials: "same-origin",
      body: JSON.stringify({
        report_id: select.value,
        name: select.options[select.selectedIndex].textContent,
        recipients: to.value.split(",").map(function (item) { return item.trim(); }),
        interval_hours: parseInt(hours && hours.value ? hours.value : "24", 10)
      })
    })
      .then(function (response) {
        return response.json().then(function (payload) {
          if (!response.ok) {
            var message = (payload.error && payload.error.message) || (typeof payload.detail === "string" ? payload.detail : "");
            throw new Error(message || t("delivery.refused"));
          }
          return payload;
        });
      })
      .then(function () {
        if (to) to.value = "";
        alertBox(t("delivery.created"), "ok");
        loadSchedules();
      })
      .catch(function (error) { alertBox(error.message, "error"); });
  }

  function init() {
    if (!token()) { window.location.replace("/login"); return; }
    var button = document.getElementById("generate");
    if (button) button.addEventListener("click", generate);
    fetch("/api/v1/auth/me", { headers: headers({}), cache: "no-store" })
      .then(function (response) { return response.ok ? response.json() : null; })
      .then(function (principal) {
        var who = document.getElementById("who");
        if (who && principal) who.textContent = principal.email + " · " + principal.role;
      });
    var scheduleButton = document.getElementById("schedule-create");
    if (scheduleButton) scheduleButton.addEventListener("click", createSchedule);
    loadMailState().then(loadDatasets).then(loadReports).then(loadSchedules);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();
