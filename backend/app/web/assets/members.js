/* Members: the people in the organisation, their roles, and their access. */
(function () {
  "use strict";

  var ROLES = ["owner", "administrator", "executive", "manager", "analyst", "operational_user", "viewer"];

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
  /* Roles and states are stored as identifiers and shown as words. The
     dictionary already had role.* entries; the table printed the raw slug. */
  function roleLabel(slug) {
    var text = t("role." + slug);
    return text === "role." + slug ? String(slug).replace(/_/g, " ") : text;
  }
  function statusLabel(status) {
    var text = t("member.status." + status);
    return text === "member.status." + status ? String(status) : text;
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
    if (window.DAHEMA_UI) window.DAHEMA_UI.alert("members-alert", message, kind);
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
      body: JSON.stringify(body || {})
    }).then(function (response) {
      return response.json().then(function (payload) {
        if (!response.ok) throw new Error(messageOf(payload) || t("members.refused"));
        return payload;
      });
    });
  }

  function load() {
    if (window.DAHEMA_UI && window.DAHEMA_UI.skeleton) window.DAHEMA_UI.skeleton("members-body", 3);
    return fetch("/api/v1/members", { headers: headers({}), credentials: "same-origin", cache: "no-store" })
      .then(function (response) {
        if (!response.ok) throw new Error(t("members.refused"));
        return response.json();
      })
      .then(function (members) {
        var body = document.getElementById("members-body");
        var empty = document.getElementById("members-empty");
        body.textContent = "";
        if (!members.length) { if (empty) empty.classList.remove("hidden"); return; }
        if (empty) empty.classList.add("hidden");
        members.forEach(function (member) {
          var row = node("tr");
          row.appendChild(node("td", null, member.full_name));
          row.appendChild(node("td", null, member.email));
          var roleCell = node("td");
          var select = node("select", "mini-input");
          ROLES.forEach(function (slug) {
            var option = node("option", null, roleLabel(slug));
            option.value = slug;
            if (slug === member.role_slug) option.selected = true;
            select.appendChild(option);
          });
          roleCell.appendChild(select);
          row.appendChild(roleCell);
          var statusCell = node("td", null, "");
          statusCell.appendChild(node("span", "state-pill " + (member.status === "active" ? "state-ok" : "state-off"), statusLabel(member.status)));
          row.appendChild(statusCell);
          row.appendChild(node("td", "mono", member.last_login_at ? window.DAHEMA_DATE.format(member.last_login_at) : "—"));
          var actions = node("td", "row-actions");
          var save = node("button", "btn btn-ghost", t("members.saveRole"));
          save.type = "button";
          save.addEventListener("click", function () {
            send("/api/v1/members/" + member.user_id + "/role", "PATCH", { role_slug: select.value })
              .then(function (result) {
                alertBox(member.full_name + ": " + t("members.roleChanged") + " " + roleLabel(result.role_slug), "ok");
                load();
              })
              .catch(function (error) { alertBox(error.message, "error"); load(); });
          });
          actions.appendChild(save);
          if (member.status === "active") {
            var suspend = node("button", "btn btn-ghost", t("members.suspend"));
            suspend.type = "button";
            suspend.addEventListener("click", function () {
              ask({
                title: t("confirm.suspend.title"),
                body: member.full_name + " " + t("confirm.suspend.body"),
                confirmLabel: t("members.suspend")
              }).then(function (yes) {
                if (!yes) return;
                send("/api/v1/members/" + member.user_id + "/suspend", "POST")
                  .then(function () { alertBox(member.full_name + ": " + t("members.suspended"), "ok"); load(); })
                  .catch(function (error) { alertBox(error.message, "error"); });
              });
            });
            actions.appendChild(suspend);
          } else {
            var reactivate = node("button", "btn btn-ghost", t("members.reactivate"));
            reactivate.type = "button";
            reactivate.addEventListener("click", function () {
              send("/api/v1/members/" + member.user_id + "/reactivate", "POST")
                .then(function () { alertBox(member.full_name + ": " + t("members.reactivated"), "ok"); load(); })
                .catch(function (error) { alertBox(error.message, "error"); });
            });
            actions.appendChild(reactivate);
          }
          row.appendChild(actions);
          body.appendChild(row);
        });
      })
      .catch(function (error) { alertBox(error.message, "error"); });
  }

  function init() { load(); }
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
