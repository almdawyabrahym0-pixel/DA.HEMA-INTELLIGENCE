/* Planning: forecast, reorder points, scenario comparison. */
(function () {
  "use strict";

  var scenarios = [];

  /* The language lives in one place: the cookie the server reads too. */
  function label(key, fallback) {
    var match = document.cookie.match(/(?:^|;\s*)dahema_lang=([^;]+)/);
    var lang = match && decodeURIComponent(match[1]) === "ar" ? "ar" : "en";
    var dict = window.DAHEMA_I18N || {};
    var table = dict[lang] || {};
    return typeof table[key] === "string" ? table[key] : fallback;
  }

  /* A sentence with values filled in, in the page's language. The English text
     is the fallback, so a missing translation still shows a sentence. */
  function phrase(key, fallback, params) {
    var template = label(key, fallback);
    return template.replace(/\{(\w+)\}/g, function (match, name) {
      return params[name] === undefined || params[name] === null ? match : String(params[name]);
    });
  }
  function money(value) {
    return value === null || value === undefined ? "—" : String(value);
  }

  /* Review item 6: the parameters column printed {} for every model, which
     reads as a bug rather than as "this model has no settings". A model with
     settings gets them named; one without says so in words. */
  function modelLabel(name) {
    var key = "forecast.model." + name;
    var text = label(key, name);
    return text === key ? name : text;
  }

  function describeParameters(parameters) {
    var keys = Object.keys(parameters || {});
    if (!keys.length) return label("plan.noParameters", "No parameters");
    return keys.map(function (key) {
      var value = parameters[key];
      if (value !== null && typeof value === "object") value = JSON.stringify(value);
      return key + ": " + value;
    }).join(" · ");
  }
  function csrf() {
    var match = document.cookie.match(/(?:^|;\s*)dahema_csrf=([^;]+)/);
    return match ? decodeURIComponent(match[1]) : "";
  }
  function alertBox(message, kind) {
    if (window.DAHEMA_UI && window.DAHEMA_UI.toast) {
      window.DAHEMA_UI.toast(message, kind === "error" || kind === "bad" ? "error" : "ok");
    }
    if (window.DAHEMA_UI) window.DAHEMA_UI.alert("plan-alert", message, kind);
  }

  /* An error about the comparison belongs next to the comparison. The page
     banner sits at the top, off-screen from the scenarios panel, so a refused
     comparison read as a button that did nothing (QA item 4). */
  function comparisonError(message) {
    var box = document.getElementById("s-compare");
    if (!box) return;
    box.innerHTML = "";
    var note = document.createElement("div");
    note.className = "alert error";
    note.textContent = message + " ";
    var link = document.createElement("a");
    link.href = "/app";
    link.textContent = label("plan.compare.openDataset", "Open the dataset page");
    note.appendChild(link);
    box.appendChild(note);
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

  /* Fill a dataset select without losing the person's choice.
     The list used to be cleared and rebuilt on every load, so a response that
     arrived after somebody had picked a dataset threw the choice away and the
     control fell back to the first dataset - and a result on screen then
     belonged to a different dataset from the one the select named. The list is
     only rebuilt when it actually changed, and the choice is carried over. */
  function fillDatasets(select) {
    return api("/api/v1/data/datasets").then(function (payload) {
      var datasets = payload.datasets || [];
      var ids = datasets.map(function (dataset) { return dataset.id; });
      var same = select.options.length === ids.length;
      if (same) {
        for (var index = 0; index < ids.length; index += 1) {
          if (select.options[index].value !== ids[index]) { same = false; break; }
        }
      }
      if (same) return;
      var chosen = select.value;
      select.innerHTML = "";
      datasets.forEach(function (dataset) {
        var option = document.createElement("option");
        option.value = dataset.id;
        option.textContent = dataset.name;
        select.appendChild(option);
      });
      if (chosen && ids.indexOf(chosen) !== -1) select.value = chosen;
    });
  }

  function runForecast() {
    var datasetId = document.getElementById("f-dataset").value;
    if (!datasetId) { alertBox(label("plan.needDataset", "Import a dataset first."), "error"); return; }
    var periods = document.getElementById("f-periods").value || 3;
    var holdout = document.getElementById("f-holdout").value || 3;
    api("/api/v1/data/datasets/" + datasetId + "/forecast?periods=" + periods + "&holdout=" + holdout)
      .then(function (payload) {
        document.getElementById("f-note").textContent = payload.note || "";
        var body = document.getElementById("f-body");
        var table = document.getElementById("f-models");
        body.innerHTML = "";
        if (!(payload.models || []).length) {
          table.classList.add("hidden");
        } else {
          table.classList.remove("hidden");
          payload.models.forEach(function (model) {
            var row = document.createElement("tr");
            row.innerHTML =
              "<td>" + modelLabel(model.name) + "</td>" +
              '<td dir="ltr">' + model.mae + "</td>" +
              '<td dir="ltr">' + (model.mape === null ? "—" : model.mape) + "</td>" +
              '<td dir="ltr">' + describeParameters(model.parameters) + "</td>" +
              "<td>" + (model.name === payload.chosen ? "✓" : "") + "</td>";
            body.appendChild(row);
          });
        }
        var values = document.getElementById("f-values-body");
        var valuesTable = document.getElementById("f-values");
        var flatNote = document.getElementById("f-flat");
        if (flatNote) {
          var values_ = (payload.forecast || []).map(function (point) { return point.value; });
          var flat = values_.length > 1 && values_.every(function (v) { return v === values_[0]; });
          flatNote.textContent = flat ? label("plan.flatProjection", "") : "";
          flatNote.className = flat ? "muted" : "muted hidden";
        }
        values.innerHTML = "";
        if (!(payload.forecast || []).length) {
          valuesTable.classList.add("hidden");
        } else {
          valuesTable.classList.remove("hidden");
          payload.forecast.forEach(function (point) {
            var row = document.createElement("tr");
            row.innerHTML =
              '<td dir="ltr">' + point.period + "</td>" +
              '<td dir="ltr">' + point.value + "</td>" +
              '<td dir="ltr">' + point.low + "</td>" +
              '<td dir="ltr">' + point.high + "</td>";
            values.appendChild(row);
          });
        }
      })
      .catch(function (error) { alertBox(error.message, "error"); });
  }

  function runReorder() {
    var datasetId = document.getElementById("r-dataset").value;
    if (!datasetId) { alertBox(label("plan.needDataset", "Import a dataset first."), "error"); return; }
    api("/api/v1/optimize/reorder", {
      method: "POST",
      body: JSON.stringify({
        dataset_id: datasetId,
        lead_time_periods: parseFloat(document.getElementById("r-lead").value) || 1,
        service_level: parseFloat(document.getElementById("r-service").value)
      })
    })
      .then(function (payload) {
        document.getElementById("r-note").textContent = phrase(
          "plan.reorder.note",
          "z = {z} (service level {level}). {note}",
          { z: payload.z, level: payload.z_from_table, note: payload.note || "" }
        );
        var body = document.getElementById("r-body");
        var table = document.getElementById("r-table");
        body.innerHTML = "";
        table.classList.remove("hidden");
        payload.items.forEach(function (item) {
          var row = document.createElement("tr");
          row.innerHTML =
            "<td>" + item.item + "</td>" +
            '<td dir="ltr">' + item.mean_demand + "</td>" +
            '<td dir="ltr">' + item.demand_spread + "</td>" +
            '<td dir="ltr">' + item.safety_stock + "</td>" +
            '<td dir="ltr">' + item.reorder_point + "</td>";
          body.appendChild(row);
        });
      })
      .catch(function (error) { alertBox(error.message, "error"); });
  }

  /* The comparison, said in a way that cannot be read backwards: each plan is
     named with its own figures, the gap is given as an absolute number, and the
     sentence says which plan is above which. The API's signed difference is
     right minus left, which a reader takes as left minus right when the two are
     printed left-then-right (the sign looked inverted in QA). */
  function renderComparison(result) {
    var box = document.getElementById("s-compare");
    if (!box) return;
    var left = result.left || {};
    var right = result.right || {};
    var leftMargin = Number(left.expected_margin);
    var rightMargin = Number(right.expected_margin);
    var known = left.expected_margin !== null && left.expected_margin !== undefined &&
      right.expected_margin !== null && right.expected_margin !== undefined;
    var gap = result.margin_gap;
    if (gap === null || gap === undefined) {
      gap = known ? Math.abs(rightMargin - leftMargin) : null;
    }
    if (gap !== null && gap !== undefined) gap = Math.round(gap * 100) / 100;

    var lines = [
      phrase("plan.compare.left", "{name}: margin {margin}, spend {spend}.",
        { name: left.name, margin: money(left.expected_margin), spend: money(left.spend) }),
      phrase("plan.compare.right", "{name}: margin {margin}, spend {spend}.",
        { name: right.name, margin: money(right.expected_margin), spend: money(right.spend) })
    ];
    if (!known || rightMargin === leftMargin) {
      lines.push(label("plan.compare.same", "Both plans land on the same margin."));
    } else if (rightMargin > leftMargin) {
      lines.push(phrase("plan.compare.gap.above", "{right} is {gap} above {left} on margin.",
        { right: right.name, gap: gap, left: left.name }));
    } else {
      lines.push(phrase("plan.compare.gap.below", "{right} is {gap} below {left} on margin.",
        { right: right.name, gap: gap, left: left.name }));
    }
    lines.push(phrase("plan.compare.better", "Better margin: {name}.", { name: result.better_margin }));

    box.innerHTML = "";
    var paragraph = document.createElement("p");
    paragraph.className = "muted";
    paragraph.textContent = lines.join(" ") + " " + (result.note || "");
    box.appendChild(paragraph);
  }

  function loadScenarios() {
    return api("/api/v1/optimize/scenarios").then(function (payload) {
      scenarios = payload.scenarios || [];
      var body = document.getElementById("s-body");
      var table = document.getElementById("s-table");
      body.innerHTML = "";
      if (!scenarios.length) {
        table.classList.add("hidden");
        if (window.DAHEMA_UI) window.DAHEMA_UI.empty("s-empty", "", true);
        return;
      }
      table.classList.remove("hidden");
      if (window.DAHEMA_UI) window.DAHEMA_UI.empty("s-empty", "", false);
      scenarios.forEach(function (scenario) {
        var row = document.createElement("tr");
        row.innerHTML =
          "<td>" + scenario.name + "</td>" +
          '<td dir="ltr">' + scenario.assumptions.budget + "</td>" +
          '<td dir="ltr">' + scenario.assumptions.capacity + "</td>" +
          '<td class="row-actions"></td>';
        var actions = row.querySelector(".row-actions");
        var compare = document.createElement("button");
        compare.className = "btn btn-ghost btn-small";
        compare.type = "button";
        compare.textContent = label("plan.compare.button", "Compare with the other");
        compare.addEventListener("click", function () {
          var other = scenarios.filter(function (item) { return item.id !== scenario.id; })[0];
          if (!other) { alertBox(label("plan.compare.needSecond", "Save a second scenario to compare against."), "error"); return; }
          api("/api/v1/optimize/scenarios/compare?left=" + scenario.id + "&right=" + other.id)
            .then(function (result) {
              renderComparison(result);
              if (window.DAHEMA_UI) window.DAHEMA_UI.alert("plan-alert", "", "info");
            })
            .catch(function (error) {
              comparisonError(phrase("plan.compare.error", "The comparison could not be computed: {message}",
                { message: error.message }));
              alertBox(error.message, "error");
            });
        });
        actions.appendChild(compare);

        var remove = document.createElement("button");
        remove.className = "btn btn-ghost btn-small";
        remove.type = "button";
        remove.textContent = label("plan.delete", "Delete");
        remove.addEventListener("click", function () {
          /* Deleting a scenario used to happen on the click itself, while a
             report or a dataset asked first. One rule for every destructive
             button (sweep item 17). */
          var ask = window.DAHEMA_UI && window.DAHEMA_UI.confirm
            ? window.DAHEMA_UI.confirm({
                title: label("plan.delete.title", "Delete this scenario?"),
                body: label("plan.delete.body", "Deleting \"{name}\" removes the scenario and the figures it stored.")
                  .replace("{name}", scenario.name),
                confirmLabel: label("plan.delete", "Delete")
              })
            : Promise.resolve(window.confirm(label("plan.delete.title", "Delete this scenario?")));
          ask.then(function (yes) {
            if (!yes) return;
            api("/api/v1/optimize/scenarios/" + scenario.id, { method: "DELETE" })
              .then(function () { loadScenarios(); })
              .catch(function (error) { alertBox(error.message, "error"); });
          });
        });
        actions.appendChild(remove);
        body.appendChild(row);
      });
    });
  }

  function saveScenario() {
    var datasetId = document.getElementById("s-dataset").value;
    var name = document.getElementById("s-name").value.trim();
    var budget = document.getElementById("s-budget").value;
    var capacity = document.getElementById("s-capacity").value;
    if (!datasetId) { alertBox(label("plan.needDataset", "Import a dataset first."), "error"); return; }
    if (!name) { alertBox(label("plan.needName", "Give the scenario a name."), "error"); return; }
    if (!budget || !capacity) { alertBox(label("plan.needBudget", "A scenario needs a budget and a storage limit."), "error"); return; }
    api("/api/v1/optimize/scenarios", {
      method: "POST",
      body: JSON.stringify({
        dataset_id: datasetId,
        name: name,
        assumptions: { budget: parseFloat(budget), capacity: parseFloat(capacity) }
      })
    })
      .then(function (scenario) {
        alertBox(phrase("plan.saved", "Saved {name}.", { name: scenario.name }), "ok");
        loadScenarios();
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
    fillDatasets(document.getElementById("f-dataset"));
    fillDatasets(document.getElementById("r-dataset"));
    fillDatasets(document.getElementById("s-dataset"));
    document.getElementById("f-run").addEventListener("click", runForecast);
    document.getElementById("r-run").addEventListener("click", runReorder);
    document.getElementById("s-save").addEventListener("click", saveScenario);
    loadScenarios();
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();
