/* Decisions: run the optimiser, propose what it recommends, approve or reject. */
(function () {
  "use strict";

  var state = { plan: null, orderDecision: null, order: null };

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

  /* Decisions carry a status identifier; the table shows the word for it. */
  function statusLabel(status) {
    var text = t("decision.status." + status);
    return text === "decision.status." + status ? String(status).replace(/_/g, " ") : text;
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
    /* One format for the whole site: Latin digits with grouping, the same as
       the dashboard (final review, item 10). */
    return Number(value).toLocaleString("en-US", { maximumFractionDigits: 2 });
  }
  function node(tag, cls, text) {
    var element = document.createElement(tag);
    if (cls) element.className = cls;
    if (text !== undefined && text !== null) element.textContent = String(text);
    return element;
  }
  function alertBox(message, kind) {
    if (window.DAHEMA_UI && window.DAHEMA_UI.toast && (kind === "ok" || kind === "good")) window.DAHEMA_UI.toast(message, "ok");
    if (window.DAHEMA_UI) window.DAHEMA_UI.alert("dec-alert", message, kind);
  }

  /* Review item 5: the result rendered far below the button that produced it,
     so a person pressed Run and saw nothing happen. Every completed action
     now brings its own result into view and moves focus there. */
  function reveal(element) {
    if (!element) return;
    try {
      element.scrollIntoView({ block: "start", behavior: "smooth" });
    } catch (error) {
      element.scrollIntoView();
    }
    if (!element.hasAttribute("tabindex")) element.setAttribute("tabindex", "-1");
    try { element.focus({ preventScroll: true }); } catch (error) { element.focus(); }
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

  /* Solver statuses and constraint names arrive as identifiers ("optimal",
     "budget"). They are interface text like any other, so they go through the
     dictionary; an identifier with no entry falls back to itself rather than
     showing a key. */
  function label(prefix, value) {
    if (value === null || value === undefined || value === "") return "";
    var key = prefix + "." + String(value).replace(/\s+/g, "_");
    var text = t(key);
    return text === key ? String(value) : text;
  }

  function renderPlan(plan) {
    var host = document.getElementById("plan");
    host.textContent = "";
    state.plan = plan;
    var panel = node("section", "panel");
    panel.appendChild(node("h2", null, t("opt.result")));
    var cards = node("div", "kpi-grid");
    [["opt.status", label("opt.status", plan.status)], ["opt.objective", number(plan.objective)],
     ["opt.planMargin", number(plan.plan_margin)], ["opt.planSpend", number(plan.plan_spend)],
     ["opt.binding", (plan.binding_constraints || []).map(function (c) { return label("opt.constraint", c); }).join(", ") || t("opt.none")]].forEach(function (pair) {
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
    reveal(panel);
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
            var error = body.error || {};
            var detail = error.details || error.detail;
            /* The reason lives in the detail, not in the envelope: the
               envelope only carries the HTTP status (http_400), so reading the
               code from it made every refusal look alike and the "map the
               column" way out never appeared (launch check, item 2). */
            var code = (detail && typeof detail === "object" && detail.code) || error.code || "";
            var text = (detail && typeof detail === "object" && detail.message) || error.message ||
              (typeof detail === "string" ? detail : "") || t("opt.failed");
            /* The server names the column that is missing ("this model needs a
               stock column"); replacing it with the whole list of roles told a
               person nothing about which one to map (smoke test, item 3). */
            if (code === "missing_role") text = text + " " + t("opt.saveMappingHint");
            var failure = new Error(text);
            failure.code = code;
            throw failure;
          }
          return body;
        });
      })
      .then(renderPlan)
      .catch(function (error) {
        alertBox(error.message, "error");
        // The usual reason a purchase plan cannot run is an unmapped column,
        // and the fix lives on the dataset page. Say so and offer the way there.
        if (error.code === "missing_role") {
          var box = document.getElementById("dec-alert");
          if (box) {
            var link = node("a", "link-quiet", t("opt.mapColumns"));
            link.href = "/app#data";
            box.appendChild(document.createTextNode(" "));
            box.appendChild(link);
          }
        }
      });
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
      .then(function () {
        alertBox(t("opt.proposed"), "ok");
        return loadDecisions().then(function () { reveal(document.getElementById("dec-table")); });
      })
      .catch(function (error) { alertBox(error.message, "error"); });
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
      .catch(function (error) { alertBox(error.message, "error"); });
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
        chooseDefaultOrderTarget(decisions);
        decisions.forEach(function (decision) {
          var row = node("tr");
          row.appendChild(node("td", null, decisionTitle(decision.title)));
          row.appendChild(node("td", null, statusLabel(decision.status)));
          var ownerCell = node("td", null, decision.assigned_to_name || "—");
          row.appendChild(ownerCell);
          var margin = decision.payload && decision.payload.plan_margin !== undefined ? number(decision.payload.plan_margin) : "—";
          row.appendChild(node("td", "mono", margin));
          var outcome = decision.outcome_value !== null && decision.outcome_value !== undefined
            ? String(decision.outcome_value)
            : (decision.outcome_note ? t("dec.outcome.noted") : "—");
          var outcomeCell = node("td", "mono", outcome);
          row.appendChild(outcomeCell);
          row.appendChild(node("td", "mono", window.DAHEMA_DATE.format(decision.created_at)));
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
            if (decision.status === "approved") {
              var start = node("button", "btn btn-ghost", t("dec.start"));
              start.type = "button";
              start.addEventListener("click", function () { post(decision.id, "start"); });
              actions.appendChild(start);
            }
            if (decision.status === "approved" || decision.status === "in_progress") {
              /* One button says what it does: this decision is the one the
                 order is prepared from. The old label ("Execute") did not, and
                 the panel then refused with "choose an approved decision"
                 while nothing on the page looked like a choice (QA item 2). */
              var pick = node("button", "btn btn-ghost", t("decisions.order.pick"));
              pick.type = "button";
              pick.addEventListener("click", function () { chooseOrderTarget(decision); });
              actions.appendChild(pick);
            }
            if (decision.status === "approved" || decision.status === "in_progress") {
              var complete = node("button", "btn btn-primary", t("dec.complete"));
              complete.type = "button";
              complete.addEventListener("click", function () {
                editOutcome(decision, outcomeCell, actions);
              });
              actions.appendChild(complete);
            }
            if (decision.status !== "completed" && decision.status !== "rejected") {
              var assign = node("button", "btn btn-ghost", t("dec.assign"));
              assign.type = "button";
              assign.addEventListener("click", function () {
                editOwner(decision, ownerCell);
              });
              actions.appendChild(assign);
            }
            actions.appendChild(node("span", "muted", decision.decided_at ? window.DAHEMA_DATE.format(decision.decided_at) : ""));
          }
          // A record nobody can clear stays wrong forever. Removing one asks
          // first and says that it cannot be undone (review item: cleanup).
          var remove = node("button", "btn btn-ghost", t("dec.delete"));
          remove.type = "button";
          remove.addEventListener("click", function () { removeDecision(decision); });
          actions.appendChild(remove);
          row.appendChild(actions);
          body.appendChild(row);
        });
        loadNotifications();
      });
  }

  function removeDecision(decision) {
    var ask = window.DAHEMA_UI && window.DAHEMA_UI.confirm
      ? window.DAHEMA_UI.confirm({
          title: t("dec.delete.title"),
          body: t("dec.delete.body").replace("{title}", decision.title),
          confirmLabel: t("dec.delete"),
          cancelLabel: t("dec.cancel"),
          danger: true
        })
      : Promise.resolve(window.confirm(t("dec.delete.body").replace("{title}", decision.title)));
    ask.then(function (answer) {
      if (!answer) return null;
      return fetch("/api/v1/decisions/" + decision.id, {
        method: "DELETE",
        headers: headers({}),
        credentials: "same-origin"
      }).then(function (response) {
        if (!response.ok && response.status !== 204) throw new Error(t("dec.delete.failed"));
        alertBox(t("dec.delete.done"), "ok");
        return loadDecisions();
      });
    }).catch(function (error) { alertBox(error.message, "error"); });
  }

  function editOwner(decision, cell) {
    cell.textContent = "";
    var input = node("input", "inline-input");
    input.type = "text";
    input.value = decision.assigned_to_name || "";
    input.placeholder = t("dec.assign.placeholder");
    var save = node("button", "btn btn-primary", t("dec.save"));
    save.type = "button";
    var cancel = node("button", "btn btn-ghost", t("dec.cancel"));
    cancel.type = "button";
    var wrap = node("span", "inline-edit");
    wrap.appendChild(input);
    wrap.appendChild(save);
    wrap.appendChild(cancel);
    cell.appendChild(wrap);
    input.focus();
    cancel.addEventListener("click", function () { loadDecisions(); });
    save.addEventListener("click", function () {
      var name = input.value.trim();
      if (!name) { alertBox(t("dec.assign.required"), "error"); return; }
      send("/api/v1/decisions/" + decision.id + "/assign", { name: name });
    });
  }

  function editOutcome(decision, cell, actions) {
    cell.textContent = "";
    var value = node("input", "inline-input");
    value.type = "number";
    value.step = "any";
    value.placeholder = t("dec.complete.value");
    var note = node("input", "inline-input");
    note.type = "text";
    note.placeholder = t("dec.complete.note");
    var save = node("button", "btn btn-primary", t("dec.save"));
    save.type = "button";
    var cancel = node("button", "btn btn-ghost", t("dec.cancel"));
    cancel.type = "button";
    var wrap = node("span", "inline-edit");
    wrap.appendChild(value);
    wrap.appendChild(note);
    wrap.appendChild(save);
    wrap.appendChild(cancel);
    cell.appendChild(wrap);
    value.focus();
    cancel.addEventListener("click", function () { loadDecisions(); });
    save.addEventListener("click", function () {
      var noteText = note.value.trim();
      if (!value.value && !noteText) { alertBox(t("dec.complete.required"), "error"); return; }
      send("/api/v1/decisions/" + decision.id + "/complete", {
        outcome_value: value.value ? parseFloat(value.value) : null,
        outcome_note: noteText || null
      });
    });
  }

  function send(url, payload) {
    fetch(url, {
      method: "POST",
      headers: headers({ "Content-Type": "application/json" }),
      credentials: "same-origin",
      body: JSON.stringify(payload)
    })
      .then(function (response) {
        if (!response.ok) throw new Error(t("dec.refused"));
        return loadDecisions();
      })
      .catch(function (error) { alertBox(error.message, "error"); });
  }

  function post(decisionId, action) {
    fetch("/api/v1/decisions/" + decisionId + "/" + action, {
      method: "POST",
      headers: headers({ "Content-Type": "application/json" }),
      credentials: "same-origin",
      body: "{}"
    })
      .then(function (response) {
        if (!response.ok) throw new Error("The change was refused.");
        loadDecisions();
      })
      .catch(function (error) { alertBox(error.message, "error"); });
  }

  function detect() {
    var select = document.getElementById("detect-dataset");
    if (!select || !select.value) { alertBox("Import a dataset first.", "error"); return; }
    fetch("/api/v1/decisions/detect", {
      method: "POST",
      headers: headers({ "Content-Type": "application/json" }),
      credentials: "same-origin",
      body: JSON.stringify({ dataset_id: select.value })
    })
      .then(function (response) { return response.json(); })
      .then(function (result) {
        var count = (result.proposed || []).length;
        alertBox(
          count
            ? "Proposed " + count + ": " + result.proposed.map(function (item) { return item.title; }).join(", ") + "."
            : "Nothing to propose. " + (result.skipped || []).map(function (item) { return item.reason; }).join("; "),
          count ? "ok" : "info"
        );
        loadDecisions();
      })
      .catch(function (error) { alertBox(error.message, "error"); });
  }

  function chooseOrderTarget(decision, quiet) {
    state.orderDecision = decision;
    state.order = null;
    var target = document.getElementById("order-target");
    if (target) target.textContent = t("decisions.order.chosen") + " " + decision.title;
    renderOrder();
    if (quiet) return;
    var panel = document.getElementById("order-supplier");
    if (panel) panel.focus();
  }

  /* With an approved decision on the page and none chosen, the newest one is
     the obvious target: the panel says so instead of waiting for a click that
     had no button (QA item 2). */
  function chooseDefaultOrderTarget(decisions) {
    if (state.orderDecision) return;
    var approved = decisions.filter(function (decision) {
      return decision.status === "approved" || decision.status === "in_progress";
    })[0];
    if (approved) chooseOrderTarget(approved, true);
  }

  function renderOrder() {
    var body = document.getElementById("order-body");
    if (!body) return;
    body.textContent = "";
    var order = state.order;
    if (!order) return;
    var summary = node("p", "muted");
    summary.textContent = t("decisions.order.state") + " " + orderState(order.status) +
      " · " + t("decisions.order.total") + " " + number(order.total_cost);
    body.appendChild(summary);
    var table = node("table", "grid");
    var head = node("tr");
    ["SKU", t("decisions.order.qty"), t("decisions.order.unit"), t("decisions.order.line")].forEach(function (label) {
      head.appendChild(node("th", null, label));
    });
    table.appendChild(head);
    order.lines.forEach(function (line) {
      var row = node("tr");
      row.appendChild(node("td", null, line.sku));
      row.appendChild(node("td", "mono", number(line.quantity)));
      row.appendChild(node("td", "mono", number(line.unit_cost)));
      row.appendChild(node("td", "mono", number(line.line_total)));
      table.appendChild(row);
    });
    body.appendChild(table);
    var actions = node("div", "row-actions");
    var confirm = node("button", "btn btn-primary", t("decisions.order.confirm"));
    confirm.type = "button";
    confirm.disabled = order.status !== "prepared";
    confirm.addEventListener("click", confirmOrder);
    actions.appendChild(confirm);
    var download = node("a", "btn btn-ghost", t("decisions.order.download"));
    download.href = "/api/v1/orders/" + order.id + "/eml";
    actions.appendChild(download);
    body.appendChild(actions);
    if (order.error) {
      var note = node("p", "muted", order.error);
      body.appendChild(note);
    }
  }

  function prepareOrder() {
    if (!state.orderDecision) { alertBox(t("decisions.order.pick"), "error"); return; }
    var supplier = document.getElementById("order-supplier");
    var email = document.getElementById("order-email");
    if (!supplier || !supplier.value.trim()) { alertBox(t("decisions.order.supplierRequired"), "error"); return; }
    fetch("/api/v1/decisions/" + state.orderDecision.id + "/order", {
      method: "POST",
      headers: headers({ "Content-Type": "application/json" }),
      credentials: "same-origin",
      body: JSON.stringify({ supplier_name: supplier.value.trim(), supplier_email: (email && email.value.trim()) || null })
    })
      .then(function (response) {
        return response.json().then(function (payload) {
          if (!response.ok) {
            var message = (payload.error && payload.error.message) || (typeof payload.detail === "string" ? payload.detail : "");
            throw new Error(message || t("dec.refused"));
          }
          return payload;
        });
      })
      .then(function (order) {
        state.order = order;
        renderOrder();
        alertBox(t("decisions.order.prepared"), "ok");
      })
      .catch(function (error) { alertBox(error.message, "error"); });
  }

  function confirmOrder() {
    if (!state.order) return;
    fetch("/api/v1/orders/" + state.order.id + "/confirm", {
      method: "POST",
      headers: headers({ "Content-Type": "application/json" }),
      credentials: "same-origin",
      body: "{}"
    })
      .then(function (response) { return response.json(); })
      .then(function (result) {
        state.order = result.order;
        renderOrder();
        alertBox(result.message || t("decisions.order.confirmed"), result.order.status === "sent" ? "ok" : "info");
      })
      .catch(function (error) { alertBox(error.message, "error"); });
  }

  function notifStatus(status) {
    var key = "decisions.notif.status." + status;
    var text = t(key);
    return text === key ? String(status || "—") : text;
  }

  function orderState(status) {
    var key = "order.status." + status;
    var text = t(key);
    return text === key ? String(status || "—") : text;
  }

  /* A generated title is stored in the language it was made in; the prefix is
     ours, so it follows the page (final review, item 9). */
  function decisionTitle(title) {
    var text = String(title || "");
    var mine = t("opt.proposalTitle") + " · ";
    var other = (lang() === "ar" ? "Purchase plan" : "خطة شراء") + " · ";
    return text.indexOf(other) === 0 ? mine + text.slice(other.length) : text;
  }

  function loadNotifications() {
    var list = document.getElementById("notif-list");
    if (!list) return;
    fetch("/api/v1/notifications", { headers: headers({}), credentials: "same-origin", cache: "no-store" })
      .then(function (r) { return r.ok ? r.json() : []; })
      .then(function (items) {
        list.textContent = "";
        var unread = items.filter(function (item) { return !item.read_at; }).length;
        var count = document.getElementById("notif-count");
        if (count) count.textContent = items.length ? "(" + unread + " " + t("decisions.notif.unread") + " / " + items.length + ")" : "";
        if (!items.length) {
          list.appendChild(node("p", "muted", t("decisions.notif.empty")));
          return;
        }
        items.forEach(function (item) {
          var row = node("div", "notif-item" + (item.read_at ? "" : " unread"));
          row.appendChild(node("strong", null, item.subject));
          var meta = node("div", "muted");
          meta.textContent = notifStatus(item.status) + " · " + (item.email || "—") + " · " + window.DAHEMA_DATE.format(item.created_at);
          row.appendChild(meta);
          var actions = node("div", "row-actions");
          if (!item.read_at) {
            var mark = node("button", "btn btn-ghost", t("decisions.notif.read"));
            mark.type = "button";
            mark.addEventListener("click", function () {
              fetch("/api/v1/notifications/" + item.id + "/read", {
                method: "POST",
                headers: headers({ "Content-Type": "application/json" }),
                credentials: "same-origin",
                body: "{}"
              }).then(function () { loadNotifications(); }).catch(function () {});
            });
            actions.appendChild(mark);
          }
          var file = node("a", "btn btn-ghost", t("decisions.notif.download"));
          file.href = "/api/v1/notifications/" + item.id + "/eml";
          actions.appendChild(file);
          row.appendChild(actions);
          list.appendChild(row);
        });
      })
      .catch(function () {});
  }

  function init() {
    if (!token()) { window.location.replace("/login"); return; }
    var button = document.getElementById("run");
    if (button) button.addEventListener("click", run);
    var detectButton = document.getElementById("detect");
    if (detectButton) detectButton.addEventListener("click", detect);
    var orderButton = document.getElementById("order-prepare");
    if (orderButton) orderButton.addEventListener("click", prepareOrder);
    fetch("/api/v1/auth/me", { headers: headers({}), credentials: "same-origin", cache: "no-store" })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (principal) {
        var who = document.getElementById("who");
        if (who && principal) who.textContent = principal.email + " · " + principal.role;
      });
    loadDatasets().then(function () {
      var source = document.getElementById("dataset");
      var target = document.getElementById("detect-dataset");
      if (source && target) target.innerHTML = source.innerHTML;
      return loadDecisions();
    });
    loadNotifications();
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();
