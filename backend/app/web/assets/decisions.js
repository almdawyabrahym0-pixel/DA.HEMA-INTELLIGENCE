/* Decisions: run the optimiser, propose what it recommends, approve or reject. */
(function () {
  "use strict";

  var state = { plan: null };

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
  function number(value) {
    if (value === null || value === undefined || value === "") return "-";
    return Number(value).toLocaleString(lang() === "ar" ? "ar-EG" : "en-US", { maximumFractionDigits: 2 });
  }
  function node(tag, cls, text) {
    var element = document.createElement(tag);
    if (cls) element.className = cls;
    if (text !== undefined && text !== null) element.textContent = String(text);
    return element;
  }
  function alertBox(message) {
    var box = document.getElementById("dec-alert");
    if (!box) return;
    if (!message) { box.classList.add("hidden"); box.textContent = ""; return; }
    box.textContent = message;
    box.classList.remove("hidden");
  }

  function loadDatasets() {
    return fetch("/api/v1/data/datasets", { headers: headers({}), credentials: "same-origin", cache: "no-store" })
      .then(function (r) { return r.ok ? r.json() : { datasets: [] }; })
      .then(function (payload) {
        var select = document.getElementById("dataset");
        (payload.datasets || []).forEach(function (dataset) {
          var option = node("option", null, dataset.name);
          option.value = dataset.id;
          select.appendChild(option);
        });
      });
  }

  function renderPlan(plan) {
    var host = document.getElementById("plan");
    host.textContent = "";
    state.plan = plan;
    var panel = node("section", "panel");
    panel.appendChild(node("h2", null, t("opt.result")));
    var cards = node("div", "kpi-grid");
    [["opt.status", plan.status], ["opt.objective", number(plan.objective)],
     ["opt.planMargin", number(plan.plan_margin)], ["opt.planSpend", number(plan.plan_spend)],
     ["opt.binding", (plan.binding_constraints || []).join(", ") || t("opt.none")]].forEach(function (pair) {
      var card = node("div", "kpi");
      card.appendChild(node("div", "label", t(pair[0])));
      card.appendChild(node("div", "value", pair[1]));
      cards.appendChild(card);
    });
    panel.appendChild(cards);
    panel.appendChild(node("p", "muted", plan.note || ""));

    if ((plan.allocation || []).length) {
      var table = node("table", "grid");
      var head = node("thead");
      var headRow = node("tr");
      [t("opt.col.sku"), t("opt.col.qty"), t("opt.col.unitCost"), t("opt.col.cost"), t("opt.col.margin"), t("opt.col.shortfall")].forEach(function (label) {
        headRow.appendChild(node("th", null, label));
      });
      head.appendChild(headRow);
      table.appendChild(head);
      var body = node("tbody");
      plan.allocation.forEach(function (line) {
        var row = node("tr");
        [line.sku, number(line.quantity), number(line.unit_cost), number(line.cost), number(line.margin), number(line.shortfall)].forEach(function (value) {
          row.appendChild(node("td", null, value));
        });
        body.appendChild(row);
      });
      table.appendChild(body);
      panel.appendChild(table);

      var sensitivity = plan.sensitivity || {};
      var lines = Object.keys(sensitivity).map(function (key) {
        return t("opt." + key) + ": +" + number(sensitivity[key].extra_margin);
      });
      if (lines.length) panel.appendChild(node("p", "muted", lines.join(" · ")));

      var propose = node("button", "btn btn-primary", t("opt.propose"));
      propose.type = "button";
      propose.addEventListener("click", function () { proposePlan(plan); });
      panel.appendChild(propose);
    }
    host.appendChild(panel);
  }

  function run() {
    var select = document.getElementById("dataset");
    if (!select || !select.value) { alertBox(t("opt.pickDataset")); return; }
    alertBox("");
    fetch("/api/v1/optimize", {
      method: "POST",
      headers: headers({ "Content-Type": "application/json" }),
      credentials: "same-origin",
      body: JSON.stringify({
        dataset_id: select.value,
        budget: Number(document.getElementById("budget").value || 0),
        capacity: Number(document.getElementById("capacity").value || 0)
      })
    })
      .then(function (response) {
        return response.json().then(function (body) {
          if (!response.ok) {
            var detail = body.error ? body.error.detail || body.error.message : body.detail;
            throw new Error(typeof detail === "object" ? detail.message : (detail || t("opt.failed")));
          }
          return body;
        });
      })
      .then(renderPlan)
      .catch(function (error) { alertBox(error.message); });
  }

  function proposePlan(plan) {
    var select = document.getElementById("dataset");
    var name = select && select.selectedIndex >= 0 ? select.options[select.selectedIndex].text : "";
    fetch("/api/v1/decisions", {
      method: "POST",
      headers: headers({ "Content-Type": "application/json" }),
      credentials: "same-origin",
      body: JSON.stringify({
        title: t("opt.proposalTitle") + " · " + name,
        summary: t("opt.proposalSummary"),
        kind: "purchase_plan",
        dataset_id: select ? select.value : null,
        payload: plan
      })
    })
      .then(function (response) {
        return response.json().then(function (body) {
          if (!response.ok) throw new Error((body.error && body.error.message) || t("dec.failed"));
          return body;
        });
      })
      .then(function () { alertBox(t("opt.proposed")); return loadDecisions(); })
      .catch(function (error) { alertBox(error.message); });
  }

  function decide(id, action) {
    fetch("/api/v1/decisions/" + id + "/" + action, {
      method: "POST",
      headers: headers({ "Content-Type": "application/json" }),
      credentials: "same-origin",
      body: JSON.stringify({ note: "" })
    })
      .then(function (response) {
        return response.json().then(function (body) {
          if (!response.ok) {
            var detail = body.error ? body.error.detail || body.error.message : body.detail;
            throw new Error(typeof detail === "object" ? detail.message : (detail || t("dec.failed")));
          }
          return body;
        });
      })
      .then(function () { return loadDecisions(); })
      .catch(function (error) { alertBox(error.message); });
  }

  function loadDecisions() {
    return fetch("/api/v1/decisions", { headers: headers({}), credentials: "same-origin", cache: "no-store" })
      .then(function (r) { return r.ok ? r.json() : []; })
      .then(function (decisions) {
        var body = document.getElementById("dec-body");
        var empty = document.getElementById("dec-empty");
        body.textContent = "";
        if (!decisions.length) { if (empty) empty.classList.remove("hidden"); return; }
        if (empty) empty.classList.add("hidden");
        decisions.forEach(function (decision) {
          var row = node("tr");
          row.appendChild(node("td", null, decision.title));
          row.appendChild(node("td", null, decision.status));
          var margin = decision.payload && decision.payload.plan_margin !== undefined ? number(decision.payload.plan_margin) : "-";
          row.appendChild(node("td", "mono", margin));
          row.appendChild(node("td", "mono", decision.created_at.replace("T", " ").slice(0, 16)));
          var actions = node("td", "row-actions");
          if (decision.status === "proposed") {
            var approve = node("button", "btn btn-primary", t("dec.approve"));
            approve.type = "button";
            approve.addEventListener("click", function () { decide(decision.id, "approve"); });
            var reject = node("button", "btn btn-ghost", t("dec.reject"));
            reject.type = "button";
            reject.addEventListener("click", function () { decide(decision.id, "reject"); });
            actions.appendChild(approve);
            actions.appendChild(reject);
          } else {
            actions.appendChild(node("span", "muted", decision.decided_at ? decision.decided_at.slice(0, 16).replace("T", " ") : ""));
          }
          row.appendChild(actions);
          body.appendChild(row);
        });
      });
  }

  function init() {
    if (!token()) { window.location.replace("/login"); return; }
    var button = document.getElementById("run");
    if (button) button.addEventListener("click", run);
    fetch("/api/v1/auth/me", { headers: headers({}), credentials: "same-origin", cache: "no-store" })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (principal) {
        var who = document.getElementById("who");
        if (who && principal) who.textContent = principal.email + " · " + principal.role;
      });
    loadDatasets().then(loadDecisions);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();
