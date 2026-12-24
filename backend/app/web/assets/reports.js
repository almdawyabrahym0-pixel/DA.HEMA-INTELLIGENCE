/* Reports: generate a frozen set of figures, list what is stored, download it. */
(function () {
  "use strict";

  function dict() { return window.DAHEMA_I18N || { en: {}, ar: {} }; }
  function lang() {
    var saved = localStorage.getItem("dahema_lang");
    if (!saved) {
      var match = document.cookie.match(/(?:^|;\s*)dahema_lang=([^;]+)/);
      saved = match ? decodeURIComponent(match[1]) : "";
    }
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
  function alertBox(message) {
    var box = document.getElementById("reports-alert");
    if (!box) return;
    if (!message) { box.classList.add("hidden"); box.textContent = ""; return; }
    box.textContent = message;
    box.classList.remove("hidden");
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
    return fetch("/api/v1/reports", { headers: headers({}), cache: "no-store" })
      .then(function (response) { return response.ok ? response.json() : { reports: [] }; })
      .then(function (payload) {
        var body = document.getElementById("reports-body");
        var empty = document.getElementById("reports-empty");
        if (!body) return;
        body.textContent = "";
        var reports = payload.reports || [];
        if (!reports.length) {
          if (empty) empty.classList.remove("hidden");
          return;
        }
        if (empty) empty.classList.add("hidden");
        reports.forEach(function (report) {
          var row = node("tr");
          row.appendChild(node("td", null, report.name));
          row.appendChild(node("td", null, report.dataset_name));
          row.appendChild(node("td", "mono", periodLabel(report)));
          row.appendChild(node("td", "mono", report.created_at.replace("T", " ").slice(0, 16)));
          row.appendChild(node("td", "mono", report.kpi_count));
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
          var email = node("button", "btn btn-ghost", t("reports.email"));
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

  function download(id, format) {
    fetch("/api/v1/reports/" + id + "/download." + format, { headers: headers({}), cache: "no-store" })
      .then(function (response) {
        if (!response.ok) throw new Error(t("reports.downloadFailed"));
        var disposition = response.headers.get("content-disposition") || "";
        var match = disposition.match(/filename="([^"]+)"/);
        return response.blob().then(function (blob) {
          return { blob: blob, name: match ? match[1] : "report." + format };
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
        alertBox(t("reports.downloaded") + " " + result.name);
      })
      .catch(function (error) { alertBox(error.message); });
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
          var detail = body.error ? body.error.detail || body.error.message : body.detail;
          if (detail && detail.code === "smtp_not_configured") {
            return { sent: false, message: detail.message, fallback: true };
          }
          throw new Error(typeof detail === "object" ? detail.message : (detail || t("reports.emailFailed")));
        });
      })
      .then(function (result) {
        if (result.sent) { alertBox(t("reports.sentTo") + " " + address); return; }
        alertBox(result.message + " " + t("reports.fallbackNote"));
        downloadEml(id, address);
      })
      .catch(function (error) { alertBox(error.message); });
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
      .catch(function (error) { alertBox(error.message); });
  }

  function removeReport(id) {
    fetch("/api/v1/reports/" + id, { method: "DELETE", headers: headers({}), cache: "no-store" })
      .then(function (response) {
        if (!response.ok && response.status !== 204) throw new Error(t("reports.deleteFailed"));
        return loadReports();
      })
      .catch(function (error) { alertBox(error.message); });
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
          if (!response.ok) throw new Error(body.detail || t("reports.generateFailed"));
          return body;
        });
      })
      .then(function (report) {
        alertBox(t("reports.generated") + " " + report.name);
        return loadReports();
      })
      .catch(function (error) { alertBox(error.message); });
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
    loadDatasets().then(loadReports);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();
