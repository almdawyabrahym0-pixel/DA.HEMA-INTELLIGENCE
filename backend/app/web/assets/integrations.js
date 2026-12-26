/* Integrations: API keys and webhooks, with every secret shown once. */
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
    /* A success is confirmed by a toast, and every message also lands in the
       page's own box: an error there is scrolled into view and toasted by the
       shared helper (sweep items 11, 12, 18). */
    if (window.DAHEMA_UI && window.DAHEMA_UI.toast && (kind === "ok" || kind === "good")) {
      window.DAHEMA_UI.toast(message, "ok");
    }
    if (window.DAHEMA_UI) window.DAHEMA_UI.alert("integrations-alert", message, kind);
  }
  function messageOf(payload) {
    if (!payload) return "";
    if (payload.error && payload.error.message) return payload.error.message;
    if (typeof payload.detail === "string") return payload.detail;
    return "";
  }
  function send(url, method, body) {
    return fetch(url, {
      method: method,
      headers: headers({ "Content-Type": "application/json" }),
      credentials: "same-origin",
      body: body ? JSON.stringify(body) : undefined
    }).then(function (response) {
      return response.text().then(function (text) {
        var payload = text ? JSON.parse(text) : null;
        if (!response.ok) throw new Error(messageOf(payload) || t("integrations.refused"));
        return payload;
      });
    });
  }
  function showSecret(boxId, valueId, secret) {
    var box = document.getElementById(boxId);
    var value = document.getElementById(valueId);
    if (!box || !value) return;
    value.textContent = secret;
    box.classList.remove("hidden");
  }
  function copy(id) {
    var element = document.getElementById(id);
    if (!element) return;
    var text = element.textContent;
    if (navigator.clipboard) {
      navigator.clipboard.writeText(text).then(function () { alertBox(t("keys.copied"), "ok"); });
    }
  }

  function loadKeys() {
    if (window.DAHEMA_UI && window.DAHEMA_UI.skeleton) window.DAHEMA_UI.skeleton("keys-body", 2);
    return fetch("/api/v1/api-keys", { headers: headers({}), credentials: "same-origin", cache: "no-store" })
      .then(function (response) { return response.ok ? response.json() : []; })
      .then(function (keys) {
        var body = document.getElementById("keys-body");
        var empty = document.getElementById("keys-empty");
        if (!body) return;
        body.textContent = "";
        if (!keys.length) { if (empty) empty.classList.remove("hidden"); return; }
        if (empty) empty.classList.add("hidden");
        keys.forEach(function (key) {
          var row = node("tr");
          row.appendChild(node("td", null, key.name));
          row.appendChild(node("td", "mono", key.prefix + "…"));
          row.appendChild(node("td", null, key.scope));
          row.appendChild(node("td", "mono nowrap", window.DAHEMA_DATE.format(key.created_at)));
          row.appendChild(node("td", "mono nowrap", key.last_used_at ? window.DAHEMA_DATE.format(key.last_used_at) : "—"));
          row.appendChild(node("td", null, key.revoked_at ? t("keys.revoked") : t("keys.active")));
          var actions = node("td", "row-actions");
          if (!key.revoked_at) {
            var revoke = node("button", "btn btn-ghost", t("keys.revoke"));
            revoke.type = "button";
            revoke.addEventListener("click", function () {
              ask({
                title: t("confirm.revokeKey.title"),
                body: t("confirm.revokeKey.body"),
                /* «إلغاء» on both buttons read as two ways to cancel: the
                   dialog's own cancel and the revoke label were the same word
                   (sweep item 13). */
                confirmLabel: t("keys.delete")
              }).then(function (yes) {
                if (!yes) return;
                send("/api/v1/api-keys/" + key.id, "DELETE")
                  .then(function () { alertBox(t("keys.revokedNow"), "ok"); loadKeys(); })
                  .catch(function (error) { alertBox(error.message, "error"); });
              });
            });
            actions.appendChild(revoke);
          }
          row.appendChild(actions);
          body.appendChild(row);
        });
      })
      .catch(function () {});
  }

  function createKey() {
    var name = document.getElementById("key-name");
    var scope = document.getElementById("key-scope");
    if (!name || !name.value.trim()) { alertBox(t("keys.needName"), "error"); return; }
    send("/api/v1/api-keys", "POST", { name: name.value.trim(), scope: scope ? scope.value : "read" })
      .then(function (created) {
        showSecret("key-secret", "key-secret-value", created.secret);
        alertBox(t("keys.created"), "ok");
        name.value = "";
        loadKeys();
      })
      .catch(function (error) { alertBox(error.message, "error"); });
  }

  function loadEvents() {
    return fetch("/api/v1/webhooks/events", { headers: headers({}), credentials: "same-origin" })
      .then(function (response) { return response.ok ? response.json() : { events: [] }; })
      .then(function (payload) {
        var holder = document.getElementById("hook-events");
        if (!holder || holder.children.length) return;
        (payload.events || []).forEach(function (event, index) {
          var label = node("label", "check");
          var box = node("input");
          box.type = "checkbox";
          box.value = event;
          box.checked = index === 0;
          label.appendChild(box);
          label.appendChild(node("span", null, " " + event));
          holder.appendChild(label);
        });
      })
      .catch(function () {});
  }

  function loadHooks() {
    if (window.DAHEMA_UI && window.DAHEMA_UI.skeleton) window.DAHEMA_UI.skeleton("hooks-body", 2);
    return fetch("/api/v1/webhooks", { headers: headers({}), credentials: "same-origin", cache: "no-store" })
      .then(function (response) { return response.ok ? response.json() : []; })
      .then(function (hooks) {
        var body = document.getElementById("hooks-body");
        var empty = document.getElementById("hooks-empty");
        if (!body) return;
        body.textContent = "";
        if (!hooks.length) { if (empty) empty.classList.remove("hidden"); return; }
        if (empty) empty.classList.add("hidden");
        hooks.forEach(function (hook) {
          var row = node("tr");
          row.appendChild(node("td", "mono", hook.url));
          row.appendChild(node("td", null, hook.events.join(", ")));
          row.appendChild(node("td", "mono nowrap", window.DAHEMA_DATE.format(hook.created_at)));
          var actions = node("td", "row-actions");
          var show = node("button", "btn btn-ghost", t("hooks.deliveries"));
          show.type = "button";
          show.addEventListener("click", function () { showDeliveries(hook); });
          actions.appendChild(show);
          var remove = node("button", "btn btn-ghost", t("hooks.remove"));
          remove.type = "button";
          remove.addEventListener("click", function () {
            ask({
              title: t("confirm.removeHook.title"),
              body: t("confirm.removeHook.body"),
              confirmLabel: t("hooks.remove")
            }).then(function (yes) {
              if (!yes) return;
              send("/api/v1/webhooks/" + hook.id, "DELETE")
                .then(function () { alertBox(t("hooks.removed"), "ok"); loadHooks(); })
                .catch(function (error) { alertBox(error.message, "error"); });
            });
          });
          actions.appendChild(remove);
          row.appendChild(actions);
          body.appendChild(row);
        });
      })
      .catch(function () {});
  }

  function showDeliveries(hook) {
    var holder = document.getElementById("hook-deliveries");
    if (!holder) return;
    holder.textContent = "";
    fetch("/api/v1/webhooks/" + hook.id + "/deliveries", { headers: headers({}), credentials: "same-origin" })
      .then(function (response) { return response.ok ? response.json() : []; })
      .then(function (records) {
        holder.appendChild(node("h3", null, t("hooks.deliveriesFor") + " " + hook.url));
        if (!records.length) {
          holder.appendChild(node("p", "muted", t("hooks.noDeliveries")));
          return;
        }
        var table = node("table", "grid");
        var head = node("tr");
        [t("hooks.col.event"), t("hooks.col.status"), t("hooks.col.when")].forEach(function (label) {
          head.appendChild(node("th", null, label));
        });
        table.appendChild(head);
        records.forEach(function (record) {
          var row = node("tr");
          row.appendChild(node("td", null, record.event));
          row.appendChild(node("td", "mono", record.status_code === null ? (record.error || "—") : record.status_code));
          row.appendChild(node("td", "mono nowrap", window.DAHEMA_DATE.format(record.created_at)));
          table.appendChild(row);
        });
        holder.appendChild(table);
      })
      .catch(function () {});
  }

  function createHook() {
    var url = document.getElementById("hook-url");
    if (!url || !url.value.trim()) { alertBox(t("hooks.needUrl"), "error"); return; }
    var events = Array.from(document.querySelectorAll("#hook-events input:checked")).map(function (box) { return box.value; });
    if (!events.length) { alertBox(t("hooks.needEvent"), "error"); return; }
    send("/api/v1/webhooks", "POST", { url: url.value.trim(), events: events })
      .then(function (created) {
        showSecret("hook-secret", "hook-secret-value", created.secret);
        alertBox(t("hooks.created"), "ok");
        url.value = "";
        loadHooks();
      })
      .catch(function (error) { alertBox(error.message, "error"); });
  }

  function init() {
    var keyButton = document.getElementById("key-create");
    if (keyButton) keyButton.addEventListener("click", createKey);
    var copyButton = document.getElementById("key-copy");
    if (copyButton) copyButton.addEventListener("click", function () { copy("key-secret-value"); });
    var hookButton = document.getElementById("hook-create");
    if (hookButton) hookButton.addEventListener("click", createHook);
    var hookCopy = document.getElementById("hook-copy");
    if (hookCopy) hookCopy.addEventListener("click", function () { copy("hook-secret-value"); });
    loadKeys();
    loadHooks();
    loadEvents();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
