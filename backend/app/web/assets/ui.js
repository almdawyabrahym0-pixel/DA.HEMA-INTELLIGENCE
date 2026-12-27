/* One place for the states every page shows: a message box, an empty list, a
   toast, a confirmation before something destructive, and a loading skeleton.
   Pages pass an element id and a kind; the classes are the same everywhere so
   an error looks like an error on every screen. */
(function () {
  "use strict";

  var KINDS = { ok: "ok", error: "error", info: "info", bad: "error", good: "ok" };

  /* The two buttons of a confirmation are words a person reads, so they come
     from the dictionary. They used to be hard-coded English, which put a
     "Cancel" button in the middle of an Arabic page (QA item 5). */
  function word(key, fallback) {
    var dict = window.DAHEMA_I18N || {};
    var match = document.cookie.match(/(?:^|;\s*)dahema_lang=([^;]+)/);
    var lang = match && decodeURIComponent(match[1]) === "ar" ? "ar" : "en";
    var table = dict[lang] || {};
    if (typeof table[key] === "string") return table[key];
    var english = dict.en || {};
    return typeof english[key] === "string" ? english[key] : fallback;
  }

  function alert(id, message, kind) {
    var box = document.getElementById(id);
    if (!box) return;
    if (!message) {
      box.className = "alert hidden";
      box.textContent = "";
      return;
    }
    box.className = "alert " + (KINDS[kind] || "info");
    box.textContent = String(message);
    /* A message written into a box at the top of the page is missed by
       someone working halfway down it: an error also shows as a toast, and a
       notice scrolls the box into view. Three reports of a "silent" button
       were this box being off-screen (sweep items 11, 12, 18). */
    var shown = KINDS[kind] || "info";
    if (shown === "error") toast(String(message), "error");
    else if (box.scrollIntoView) box.scrollIntoView({ block: "center" });
  }

  function empty(id, message, show) {
    var box = document.getElementById(id);
    if (!box) return;
    if (message) box.textContent = String(message);
    box.classList.toggle("hidden", !show);
  }

  /* ---------- toasts ---------- */
  function stack() {
    var el = document.getElementById("toast-stack");
    if (!el) {
      el = document.createElement("div");
      el.id = "toast-stack";
      el.className = "toast-stack";
      el.setAttribute("role", "status");
      el.setAttribute("aria-live", "polite");
      document.body.appendChild(el);
    }
    return el;
  }

  function toast(message, kind, options) {
    if (!message) return;
    var opts = options || {};
    /* The same message used to stack three or four deep: one action fired the
       inline box, the page's own notice and the request error, and a person saw
       a wall of identical toasts (launch check, item 7). One message, one
       toast: an identical live toast is reused and its timer restarted. */
    var existing = stack().querySelectorAll(".toast");
    for (var i = 0; i < existing.length; i += 1) {
      var label = existing[i].querySelector(".toast-text");
      if (label && label.textContent === String(message)) {
        if (existing[i].dataset && existing[i].dataset.timer) clearTimeout(Number(existing[i].dataset.timer));
        existing[i].classList.remove("toast-out");
        if (existing[i].dataset) {
          existing[i].dataset.timer = String(setTimeout(function () { existing[i].classList.add("toast-out"); }, opts.duration || 5000));
        }
        return existing[i];
      }
    }
    var box = document.createElement("div");
    box.className = "toast toast-" + (KINDS[kind] || "info");
    var text = document.createElement("span");
    text.className = "toast-text";
    text.textContent = String(message);
    box.appendChild(text);
    var close = document.createElement("button");
    close.type = "button";
    close.className = "toast-close";
    close.setAttribute("aria-label", word("ui.dismiss", "Dismiss"));
    close.textContent = "\u00d7";
    box.appendChild(close);
    var timer = null;
    function dismiss() {
      if (timer) clearTimeout(timer);
      box.classList.add("toast-out");
      setTimeout(function () { if (box.parentNode) box.parentNode.removeChild(box); }, 200);
    }
    close.addEventListener("click", dismiss);
    stack().appendChild(box);
    timer = setTimeout(dismiss, opts.duration || 5000);
    return box;
  }

  /* ---------- confirmation before something destructive ---------- */
  function confirmAction(options) {
    var opts = options || {};
    return new Promise(function (resolve) {
      var backdrop = document.createElement("div");
      backdrop.className = "dialog-backdrop";
      var dialog = document.createElement("div");
      dialog.className = "dialog";
      dialog.setAttribute("role", "dialog");
      dialog.setAttribute("aria-modal", "true");

      var title = document.createElement("h2");
      title.className = "dialog-title";
      title.textContent = opts.title || "";
      dialog.appendChild(title);

      if (opts.body) {
        var body = document.createElement("p");
        body.className = "dialog-body";
        body.textContent = opts.body;
        dialog.appendChild(body);
      }

      var actions = document.createElement("div");
      actions.className = "dialog-actions";
      var cancel = document.createElement("button");
      cancel.type = "button";
      cancel.className = "btn btn-ghost";
      cancel.textContent = opts.cancelLabel || word("ui.cancel", "Cancel");
      var confirm = document.createElement("button");
      confirm.type = "button";
      confirm.className = "btn " + (opts.danger === false ? "btn-primary" : "btn-danger");
      confirm.textContent = opts.confirmLabel || word("ui.confirm", "Confirm");
      actions.appendChild(cancel);
      actions.appendChild(confirm);
      dialog.appendChild(actions);
      backdrop.appendChild(dialog);

      var previous = document.activeElement;
      function close(answer) {
        document.removeEventListener("keydown", onKey);
        if (backdrop.parentNode) backdrop.parentNode.removeChild(backdrop);
        if (previous && previous.focus) previous.focus();
        resolve(answer);
      }
      function onKey(event) {
        if (event.key === "Escape") { event.preventDefault(); close(false); }
        if (event.key === "Tab") {
          event.preventDefault();
          (document.activeElement === cancel ? confirm : cancel).focus();
        }
      }
      cancel.addEventListener("click", function () { close(false); });
      confirm.addEventListener("click", function () { close(true); });
      backdrop.addEventListener("click", function (event) {
        if (event.target === backdrop) close(false);
      });
      document.addEventListener("keydown", onKey);
      document.body.appendChild(backdrop);
      cancel.focus();
    });
  }

  /* ---------- loading skeleton ---------- */
  function skeleton(id, rows) {
    var box = document.getElementById(id);
    if (!box) return;
    var count = rows || 3;
    var html = "";
    for (var i = 0; i < count; i += 1) {
      html += '<div class="skeleton-row"><span class="skeleton-bar"></span>' +
        '<span class="skeleton-bar short"></span><span class="skeleton-bar tiny"></span></div>';
    }
    box.innerHTML = '<div class="skeleton" aria-hidden="true">' + html + "</div>";
  }

  function clearSkeleton(id) {
    var box = document.getElementById(id);
    if (!box) return;
    var inner = box.querySelector(".skeleton");
    if (inner) box.innerHTML = "";
  }

  window.DAHEMA_UI = {
    alert: alert,
    empty: empty,
    toast: toast,
    confirm: confirmAction,
    skeleton: skeleton,
    clearSkeleton: clearSkeleton
  };
})();

/* One date and time format for the whole app, and the Settings choice is what
   decides it (review item 14). Three tables showed three shapes for the same
   timestamp: "2026-12-25 21:40", "12/25/2026, 9:46:26 PM" and "12/25/2026,
   11:46:26 PM". Every table now calls this. */
(function () {
  var patterns = ["YYYY-MM-DD", "DD/MM/YYYY", "MM/DD/YYYY", "DD-MM-YYYY"];
  var current = "YYYY-MM-DD";

  function pad(n) { return (n < 10 ? "0" : "") + n; }

  function format(iso) {
    if (!iso) return "—";
    var text = String(iso);
    var dateOnly = text.length <= 10;
    if (!/(Z|[+-]\d{2}:?\d{2})$/.test(text)) text += "Z";
    var at = new Date(text);
    if (isNaN(at.getTime())) return String(iso);
    var y = at.getFullYear(), m = at.getMonth() + 1, d = at.getDate();
    var date;
    if (current === "DD/MM/YYYY") date = pad(d) + "/" + pad(m) + "/" + y;
    else if (current === "MM/DD/YYYY") date = pad(m) + "/" + pad(d) + "/" + y;
    else if (current === "DD-MM-YYYY") date = pad(d) + "-" + pad(m) + "-" + y;
    else date = y + "-" + pad(m) + "-" + pad(d);
    if (dateOnly) return date;
    return date + " " + pad(at.getHours()) + ":" + pad(at.getMinutes());
  }

  window.DAHEMA_DATE = {
    format: format,
    pattern: function () { return current; },
    setPattern: function (value) { if (patterns.indexOf(value) >= 0) current = value; },
    load: function () {
      /* Nothing to read before a session exists, and asking anyway answered 401
         in the console of the public pages. */
      if (!/(?:^|;\s*)dahema_csrf=/.test(document.cookie)) return Promise.resolve(current);
      return fetch("/api/v1/me/preferences", { credentials: "same-origin", cache: "no-store" })
        .then(function (r) { return r.ok ? r.json() : null; })
        .then(function (prefs) {
          if (prefs && prefs.date_format) current = prefs.date_format;
          return current;
        })
        .catch(function () { return current; });
    }
  };
})();

/* Read the saved date format once, so the first table drawn already uses it. */
if (window.DAHEMA_DATE && window.DAHEMA_DATE.load) {
  window.DAHEMA_DATE.load();
}

/* ==========================================================================
   Launch-blocker fixes after the first-60-seconds review (27 Dec 2026)
   ========================================================================== */

(function () {
  "use strict";

  function word(key, fallback) {
    var dict = window.DAHEMA_I18N || {};
    var match = document.cookie.match(/(?:^|;\s*)dahema_lang=([^;]+)/);
    var lang = match && decodeURIComponent(match[1]) === "ar" ? "ar" : "en";
    var table = dict[lang] || {};
    if (typeof table[key] === "string") return table[key];
    var english = dict.en || {};
    return typeof english[key] === "string" ? english[key] : fallback;
  }

  /* A proxy answers with an HTML error page when the app is restarting, and the
     page used to hand that body to response.json(): the reader got
     "Unexpected token '<', "<!DOCTYPE "... is not valid JSON" in English, on an
     Arabic screen, with no idea what to do. This reads the body once and says
     whether it was data at all. */
  function readJson(response) {
    return response.text().then(function (text) {
      var body = String(text || "").trim();
      if (!body) return { ok: response.ok, status: response.status, data: null, html: false };
      try {
        return { ok: response.ok, status: response.status, data: JSON.parse(body), html: false };
      } catch (error) {
        return { ok: response.ok, status: response.status, data: null, html: true };
      }
    });
  }

  /* ---------- wide tables ---------- */
  /* A table wider than its box scrolls sideways. On a phone that looked like a
     table with three columns and no more, so a scrollable table gets one line
     saying the rest is a swipe away. */
  var watched = typeof WeakSet === "function" ? new WeakSet() : null;

  function markTables() {
    var tables = document.querySelectorAll("table.grid, table.audit, table");
    for (var i = 0; i < tables.length; i += 1) {
      var table = tables[i];
      var box = table.parentElement;
      if (!box) continue;
      var scrolls = box.scrollWidth > box.clientWidth + 4;
      if (!scrolls) continue;
      if (watched && watched.has(table)) continue;
      if (watched) watched.add(table);
      var hint = document.createElement("p");
      hint.className = "table-scroll-hint";
      hint.textContent = word("table.scroll", "Swipe sideways to see the rest of the columns");
      var host = box.parentNode;
      if (!host) continue;
      host.insertBefore(hint, box);
    }
  }

  var pending = null;
  function scheduleMark() {
    if (pending) return;
    pending = window.setTimeout(function () {
      pending = null;
      markTables();
    }, 220);
  }

  if (window.MutationObserver && document.body) {
    new MutationObserver(scheduleMark).observe(document.body, { childList: true, subtree: true });
  }
  window.addEventListener("resize", scheduleMark, { passive: true });
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", scheduleMark);
  else scheduleMark();

  window.DAHEMA_UI = window.DAHEMA_UI || {};
  window.DAHEMA_UI.readJson = readJson;
  window.DAHEMA_UI.markTables = markTables;
})();
