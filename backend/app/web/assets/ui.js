/* One place for the states every page shows: a message box, and an empty list.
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

  window.DAHEMA_UI = { alert: alert, empty: empty };
})();
