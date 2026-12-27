/* Executive dashboard: the KPI catalogue, a trend and the top items for one
   dataset, with one definition per figure. */
(function () {
  "use strict";

  var state = { datasets: [], current: null };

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
  function number(value) {
    if (value === null || value === undefined || value === "") return "-";
    var numeric = Number(value);
    return isNaN(numeric) ? String(value) : numeric.toLocaleString(undefined, { maximumFractionDigits: 2 });
  }
  /* A model's name as a phrase. A model the dictionary has no entry for shows
     its own name in words instead of the raw key "forecast.model.holt". */
  function modelLabel(name) {
    var text = t("forecast.model." + name);
    if (text === "forecast.model." + name) return String(name).replace(/_/g, " ");
    return text;
  }
  function node(tag, cls, text) {
    var element = document.createElement(tag);
    if (cls) element.className = cls;
    if (text !== undefined && text !== null) element.textContent = String(text);
    return element;
  }
  function alertBox(message, kind) {
    if (window.DAHEMA_UI && window.DAHEMA_UI.toast && (kind === "ok" || kind === "good")) window.DAHEMA_UI.toast(message, "ok");
    if (window.DAHEMA_UI) window.DAHEMA_UI.alert("exec-alert", message, kind);
  }

  function loadDatasets() {
    fetch("/api/v1/data/datasets", { headers: headers({}), cache: "no-store" })
      .then(function (response) { return response.ok ? response.json() : null; })
      .then(function (payload) {
        if (!payload) return;
        state.datasets = payload.datasets || [];
        var select = document.getElementById("dataset");
        if (!select) return;
        select.innerHTML = "";
        state.datasets.forEach(function (dataset) {
          var option = node("option", null, dataset.name);
          option.value = dataset.id;
          select.appendChild(option);
        });
        if (state.datasets.length) load(state.datasets[0].id);
        else alertBox(t("data.none"), "bad");
      });
  }

  function load(datasetId) {
    state.current = datasetId;
    var start = document.getElementById("start");
    var end = document.getElementById("end");
    var query = ["compare=previous"];
    if (start && start.value) query.push("start=" + encodeURIComponent(start.value));
    if (end && end.value) query.push("end=" + encodeURIComponent(end.value));

    fetch("/api/v1/data/datasets/" + datasetId + "/analytics?" + query.join("&"), {
      headers: headers({}), cache: "no-store"
    })
      .then(function (response) { return response.ok ? response.json() : null; })
      .then(function (payload) { if (payload) render(payload); });

    fetch("/api/v1/data/datasets/" + datasetId + "/forecast?periods=3&holdout=3", {
      headers: headers({}), cache: "no-store"
    })
      .then(function (response) { return response.ok ? response.json() : null; })
      .then(function (payload) { if (payload) renderForecast(payload); });

    fetch("/api/v1/data/datasets/" + datasetId + "/dashboard", {
      headers: headers({}), cache: "no-store"
    })
      .then(function (response) { return response.ok ? response.json() : null; })
      .then(function (payload) { if (payload) renderTop(payload); });
  }

  function render(payload) {
    var grid = document.getElementById("kpi-grid");
    grid.innerHTML = "";
    (payload.kpis || []).forEach(function (kpi) {
      var card = node("div", "kpi-card" + (kpi.available ? "" : " muted-card"));
      card.appendChild(node("div", "kpi-name", kpi.name));
      if (!kpi.available) {
        card.appendChild(node("div", "kpi-value faint", t("analytics.unavailable")));
        /* "Not available" on its own leaves the reader guessing. A file with no
           revenue column can still have one: mapped, or computed from the
           quantity and the price on the dataset page (QA item 4). */
        if (kpi.code === "revenue" || kpi.code === "gross_profit") {
          var why = kpi.reason === "cost_column" ? "exec.hint.cost_column" : "exec.hint.revenue_column";
          var hint = node("div", "kpi-hint muted", t(why) + " ");
          var open = node("a", null, t("plan.compare.openDataset"));
          open.href = "/app";
          hint.appendChild(open);
          card.appendChild(hint);
        }
      } else {
        card.appendChild(node("div", "kpi-value", number(kpi.value) + (kpi.unit === "percent" ? "%" : "")));
        if (kpi.change_percent !== null && kpi.change_percent !== undefined) {
          card.appendChild(node("div", "kpi-change" + (kpi.change_percent >= 0 ? " up" : " down"),
            (kpi.change_percent >= 0 ? "+" : "") + kpi.change_percent + "% " + t("analytics.vs.previous")));
        }
      }
      card.appendChild(node("div", "kpi-def", kpi.definition));
      card.appendChild(node("div", "kpi-formula", t("analytics.formula") + ": " + kpi.formula));
      if (kpi.columns_used && kpi.columns_used.length) {
        card.appendChild(node("div", "kpi-source", t("analytics.columns") + ": " + kpi.columns_used.join(", ")));
      }
      grid.appendChild(card);
    });

    var trend = document.getElementById("trend");
    trend.innerHTML = "";
    if (!payload.series || !payload.series.length) {
      var emptyTrend = node("div", "empty trend-empty");
      emptyTrend.appendChild(node("p", "muted", t("data.no.trend")));
      trend.appendChild(emptyTrend);
    } else {
      trend.appendChild(chart(payload.series.map(function (point) {
        return { period: point.period, measure: point.value, rows: point.rows };
      }), trend));
    }

    var source = document.getElementById("source");
    if (source) {
      var period = t("exec.all.time");
      if (payload.period.start || payload.period.end) {
        period = (payload.period.start || "…") + " → " + (payload.period.end || "…");
      }
      source.textContent = t("analytics.source") + ": " + payload.dataset_name + " (" + payload.source_file + ") · " +
        t("exec.period") + ": " + period;
    }
  }

  function renderTop(payload) {
    var top = document.getElementById("top");
    top.innerHTML = "";
    var names = Object.keys(payload.top_values || {});
    if (!names.length) {
      top.appendChild(node("p", "muted", t("data.no.top")));
      return;
    }
    names.slice(0, 2).forEach(function (name) {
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

  /* Drawn at the width it is shown at, with a minimum slot per bar: a series
     too wide for a phone scrolls sideways instead of shrinking its labels to
     nothing, and a tight slot shortens the period label to its month. */
  function chart(points, host) {
    var available = host && host.clientWidth ? host.clientWidth : 0;
    if (!available || available < 240) available = 320;
    var height = 220, padding = 24, minSlot = 40;
    var width = Math.max(available, Math.round(points.length * minSlot + padding * 2));
    var max = 0;
    points.forEach(function (point) { if (point.measure > max) max = point.measure; });
    if (max <= 0) max = 1;
    var slot = (width - padding * 2) / points.length;
    var barWidth = Math.max(8, Math.min(54, slot * 0.6));
    var shortLabel = slot < 56;
    // A long series cannot carry a label on every bar without the numbers
    // running into each other, so thin them out rather than shrink the type.
    var labelEvery = points.length > 30 ? 3 : (points.length > 14 ? 2 : 1);
    var showAmounts = points.length <= 14;
    var svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("width", width);
    svg.setAttribute("height", height);
    svg.setAttribute("viewBox", "0 0 " + width + " " + height);
    svg.setAttribute("class", "chart chart-fixed");
    points.forEach(function (point, index) {
      var value = point.measure === null || point.measure === undefined ? point.rows : point.measure;
      var barHeight = Math.round(((height - padding * 2) * value) / max);
      var x = padding + slot * index + (slot - barWidth) / 2;
      var y = height - padding - barHeight;
      var bar = document.createElementNS("http://www.w3.org/2000/svg", "rect");
      bar.setAttribute("x", x); bar.setAttribute("y", y);
      bar.setAttribute("width", barWidth); bar.setAttribute("height", Math.max(2, barHeight));
      bar.setAttribute("rx", 6); bar.setAttribute("class", "bar");
      svg.appendChild(bar);
      var label = document.createElementNS("http://www.w3.org/2000/svg", "text");
      label.setAttribute("x", x + barWidth / 2); label.setAttribute("y", height - padding + 16);
      label.setAttribute("text-anchor", "middle"); label.setAttribute("class", "axis");
      label.textContent = index % labelEvery === 0
        ? (shortLabel ? String(point.period).replace(/^\d{4}[-/]/, "") : String(point.period))
        : "";
      svg.appendChild(label);
      if (!showAmounts) { return; }
      var amount = document.createElementNS("http://www.w3.org/2000/svg", "text");
      amount.setAttribute("x", x + barWidth / 2); amount.setAttribute("y", Math.max(14, y - 8));
      amount.setAttribute("text-anchor", "middle"); amount.setAttribute("class", "axis strong");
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

  function loadViews() {
    var wrap = document.getElementById("views");
    if (!wrap) return;
    fetch("/api/v1/data/views", { headers: headers({}), cache: "no-store" })
      .then(function (response) { return response.ok ? response.json() : null; })
      .then(function (payload) {
        wrap.innerHTML = "";
        if (!payload || !payload.views || !payload.views.length) {
          wrap.appendChild(node("span", "muted", t("exec.view.none")));
          return;
        }
        payload.views.forEach(function (view) {
          var chip = node("span", "view-chip");
          var open = node("button", "link-button", view.name);
          open.type = "button";
          open.addEventListener("click", function () {
            var select = document.getElementById("dataset");
            if (select) select.value = view.dataset_id;
            var start = document.getElementById("start");
            var end = document.getElementById("end");
            if (start) start.value = view.start || "";
            if (end) end.value = view.end || "";
            load(view.dataset_id);
          });
          chip.appendChild(open);
          var remove = node("button", "link-button danger", "×");
          remove.type = "button";
          remove.title = t("exec.view.delete");
          remove.addEventListener("click", function () {
            fetch("/api/v1/data/views/" + view.id, { method: "DELETE", headers: headers({}), cache: "no-store" })
              .then(function () { loadViews(); });
          });
          chip.appendChild(remove);
          wrap.appendChild(chip);
        });
      });
  }

  function saveView() {
    var input = document.getElementById("view-name");
    var select = document.getElementById("dataset");
    var start = document.getElementById("start");
    var end = document.getElementById("end");
    if (!input || !select || !select.value) return;
    var name = input.value.trim();
    if (!name) {
      alertBox(t("exec.view.need.name"), "bad");
      return;
    }
    fetch("/api/v1/data/views", {
      method: "POST",
      headers: headers({ "Content-Type": "application/json" }),
      body: JSON.stringify({
        name: name,
        dataset_id: select.value,
        start: start && start.value ? start.value : null,
        end: end && end.value ? end.value : null,
        compare: "previous"
      }),
      cache: "no-store"
    })
      .then(function (response) {
        if (response.ok) {
          input.value = "";
          loadViews();
          alertBox(t("exec.view.saved"), "good");
          return;
        }
        return response.json().then(function (payload) {
          throw new Error(payload && payload.error ? payload.error.message : t("data.failed"));
        });
      })
      .catch(function (error) { alertBox(error.message, "bad"); });
  }


  function renderForecast(payload) {
    var wrap = document.getElementById("forecast");
    if (!wrap) return;
    wrap.innerHTML = "";

    if (!payload.forecast || !payload.forecast.length) {
      wrap.appendChild(node("p", "muted", payload.note || t("forecast.none")));
      return;
    }

    var table = node("table", "grid");
    var thead = node("thead");
    var head = node("tr");
    [t("forecast.period"), t("forecast.value"), t("forecast.range")].forEach(function (label) {
      head.appendChild(node("th", null, label));
    });
    thead.appendChild(head);
    table.appendChild(thead);
    var tbody = node("tbody");
    payload.forecast.forEach(function (point) {
      var row = node("tr");
      row.appendChild(node("td", "mono", point.period));
      row.appendChild(node("td", "mono", number(point.value)));
      row.appendChild(node("td", "mono", number(point.low) + " – " + number(point.high)));
      tbody.appendChild(row);
    });
    table.appendChild(tbody);
    wrap.appendChild(table);

    var models = node("table", "grid");
    var mhead = node("thead");
    var mrow = node("tr");
    [t("forecast.model"), t("forecast.mae"), t("forecast.mape")].forEach(function (label) {
      mrow.appendChild(node("th", null, label));
    });
    mhead.appendChild(mrow);
    models.appendChild(mhead);
    var mbody = node("tbody");
    (payload.models || []).forEach(function (model) {
      var row = node("tr");
      row.appendChild(node("td", null, modelLabel(model.name) + (model.name === payload.chosen ? " ✓" : "")));
      row.appendChild(node("td", "mono", number(model.mae)));
      row.appendChild(node("td", "mono", model.mape === null ? "-" : number(model.mape) + "%"));
      mbody.appendChild(row);
    });
    models.appendChild(mbody);
    wrap.appendChild(node("h3", null, t("forecast.models")));
    wrap.appendChild(models);
    wrap.appendChild(node("p", "muted", payload.note || ""));
  }

  function init() {
    if (!token()) { window.location.replace("/login"); return; }
    var apply = document.getElementById("apply");
    if (apply) {
      apply.addEventListener("click", function () {
        var select = document.getElementById("dataset");
        if (select && select.value) load(select.value);
      });
    }
    var select = document.getElementById("dataset");
    if (select) select.addEventListener("change", function () { load(select.value); });
    fetch("/api/v1/auth/me", { headers: headers({}), cache: "no-store" })
      .then(function (response) { return response.ok ? response.json() : null; })
      .then(function (principal) {
        var who = document.getElementById("who");
        if (who && principal) who.textContent = principal.email + " · " + principal.role;
      });
    var save = document.getElementById("view-save");
    if (save) save.addEventListener("click", saveView);
    loadViews();
    loadDatasets();
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();
