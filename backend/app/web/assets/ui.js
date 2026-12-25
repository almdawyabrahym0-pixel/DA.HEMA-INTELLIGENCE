/* One place for the states every page shows: a message box, an empty list, a
   toast, a confirmation before something destructive, and a loading skeleton.
   Pages pass an element id and a kind; the classes are the same everywhere so
   an error looks like an error on every screen. */
(function () {
  "use strict";

  var KINDS = { ok: "ok", error: "error", info: "info", bad: "error", good: "ok" };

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
    var box = document.createElement("div");
    box.className = "toast toast-" + (KINDS[kind] || "info");
    var text = document.createElement("span");
    text.className = "toast-text";
    text.textContent = String(message);
    box.appendChild(text);
    var close = document.createElement("button");
    close.type = "button";
    close.className = "toast-close";
    close.setAttribute("aria-label", "Dismiss");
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
      cancel.textContent = opts.cancelLabel || "Cancel";
      var confirm = document.createElement("button");
      confirm.type = "button";
      confirm.className = "btn " + (opts.danger === false ? "btn-primary" : "btn-danger");
      confirm.textContent = opts.confirmLabel || "Confirm";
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
