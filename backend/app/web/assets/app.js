(function () {
  "use strict";

  var LANG_KEY = "dahema_lang";
  var TOKEN_KEY = "dahema_token";
  var dict = window.DAHEMA_I18N;
  var page = window.DAHEMA_PAGE;

  function lang() {
    var saved = localStorage.getItem(LANG_KEY);
    if (!saved) {
      var match = document.cookie.match(/(?:^|;\s*)dahema_lang=([^;]+)/);
      saved = match ? decodeURIComponent(match[1]) : "";
    }
    return saved === "ar" ? "ar" : "en";
  }

  function t(key) {
    var table = dict[lang()] || dict.en;
    return Object.prototype.hasOwnProperty.call(table, key) ? table[key] : (dict.en[key] || key);
  }

  function applyLanguage() {
    var current = lang();
    document.documentElement.lang = current;
    document.documentElement.dir = current === "ar" ? "rtl" : "ltr";
    var nodes = document.querySelectorAll("[data-i18n]");
    for (var i = 0; i < nodes.length; i += 1) {
      var key = nodes[i].getAttribute("data-i18n");
      if (key) nodes[i].textContent = t(key);
    }
    var button = document.getElementById("lang");
    if (button) button.textContent = current === "ar" ? "English" : "العربية";
    if (page === "home") renderIndustries();
  }

  function renderIndustries() {
    var grid = document.getElementById("industries-grid");
    if (!grid) return;
    var items = t("industries.items");
    if (!Array.isArray(items)) return;
    grid.innerHTML = "";
    items.forEach(function (name) {
      var cell = document.createElement("div");
      cell.textContent = name;
      grid.appendChild(cell);
    });
  }

  function toggleLanguage() {
    var next = lang() === "ar" ? "en" : "ar";
    localStorage.setItem(LANG_KEY, next);
    document.cookie = "dahema_lang=" + next + "; path=/; max-age=31536000; samesite=lax";
    applyLanguage();
  }

  function cookieToken() {
    var match = document.cookie.match(/(?:^|;\s*)dahema_token=([^;]+)/);
    return match ? decodeURIComponent(match[1]) : "";
  }

  function token() {
    return sessionStorage.getItem(TOKEN_KEY) || cookieToken() || "";
  }

  function rememberToken(value) {
    sessionStorage.setItem(TOKEN_KEY, value);
    // A cookie on the same host survives a tab close, so a refresh does not
    // sign the user out. It is not httpOnly because the API is called from the
    // browser with a bearer header, not a cookie.
    document.cookie = "dahema_token=" + encodeURIComponent(value) + "; path=/; max-age=43200; samesite=lax";
  }

  function forgetToken() {
    sessionStorage.removeItem(TOKEN_KEY);
    document.cookie = "dahema_token=; path=/; max-age=0";
  }

  function api(path, options) {
    var settings = options || {};
    var headers = Object.assign({ "Content-Type": "application/json" }, settings.headers || {});
    var current = token();
    if (current) headers.Authorization = "Bearer " + current;
    return fetch(path, {
      method: settings.method || "GET",
      headers: headers,
      body: settings.body ? JSON.stringify(settings.body) : undefined,
      cache: "no-store"
    });
  }

  /* ---------------- login page ---------------- */
  function initLogin() {
    var form = document.getElementById("login-form");
    var errorBox = document.getElementById("error");
    var submit = document.getElementById("submit");
    if (!form) return;

    if (token()) {
      window.location.replace("/app");
      return;
    }

    form.addEventListener("submit", function (event) {
      event.preventDefault();
      errorBox.classList.add("hidden");
      submit.disabled = true;
      submit.textContent = t("login.busy");

      api("/api/v1/auth/login", {
        method: "POST",
        body: {
          email: document.getElementById("email").value,
          password: document.getElementById("password").value
        }
      })
        .then(function (response) {
          if (response.ok) return response.json();
          return response.json().then(function (payload) {
            throw new Error(payload && payload.error ? payload.error.message : "login_failed");
          });
        })
        .then(function (payload) {
          rememberToken(payload.access_token);
          window.location.replace("/app");
        })
        .catch(function (failure) {
          errorBox.textContent = failure && failure.message && failure.message !== "login_failed"
            ? failure.message
            : t("login.failed");
          errorBox.classList.remove("hidden");
          submit.disabled = false;
          submit.textContent = t("login.submit");
        });
    });
  }

  /* ---------------- app page ---------------- */
  function initApp() {
    if (!token()) {
      window.location.replace("/login");
      return;
    }

    var signOut = document.getElementById("signout");
    if (signOut) {
      signOut.addEventListener("click", function () {
        api("/api/v1/auth/logout", { method: "POST" }).finally(function () {
          forgetToken();
          window.location.replace("/login");
        });
      });
    }

    api("/api/v1/auth/me")
      .then(function (response) {
        if (response.status === 401) {
          forgetToken();
          window.location.replace("/login");
          return null;
        }
        return response.json();
      })
      .then(function (principal) {
        if (!principal) return;
        var email = document.getElementById("who-email");
        var role = document.getElementById("who-role");
        if (email) email.textContent = principal.email;
        if (role) role.textContent = principal.role;
        loadAudit(principal);
      })
      .catch(function () {
        var email = document.getElementById("who-email");
        if (email) email.textContent = t("login.down");
      });
  }

  function loadAudit(principal) {
    var wrap = document.getElementById("audit-wrap");
    var note = document.getElementById("audit-note");
    if (!wrap) return;

    api("/api/v1/audit?limit=25")
      .then(function (response) {
        if (response.status === 403) {
          note.textContent = t("app.audit.denied");
          note.classList.remove("hidden");
          wrap.innerHTML = "";
          return null;
        }
        return response.json();
      })
      .then(function (payload) {
        if (!payload) return;
        if (!payload.entries || payload.entries.length === 0) {
          wrap.innerHTML = '<div class="empty">' + t("app.audit.empty") + "</div>";
          return;
        }
        var rows = payload.entries
          .map(function (entry) {
            var when = entry.created_at ? new Date(entry.created_at).toLocaleString() : "";
            var entity = entry.entity_type + (entry.entity_id ? " · " + String(entry.entity_id).slice(0, 8) : "");
            return (
              "<tr><td><span class='mono'>" + entry.action + "</span></td><td>" + entity + "</td><td dir='ltr'>" + when + "</td></tr>"
            );
          })
          .join("");
        wrap.innerHTML =
          "<table class='audit'><thead><tr><th>" +
          t("app.audit.action") +
          "</th><th>" +
          t("app.audit.entity") +
          "</th><th>" +
          t("app.audit.when") +
          "</th></tr></thead><tbody>" +
          rows +
          "</tbody></table>";
      })
      .catch(function () {
        if (note) {
          note.textContent = t("login.down");
          note.classList.remove("hidden");
        }
      });
  }

  /* ---------------- boot ---------------- */
  applyLanguage();
  var langButton = document.getElementById("lang");
  if (langButton) langButton.addEventListener("click", toggleLanguage);

  if (page === "home") renderIndustries();
  if (page === "login") initLogin();
  if (page === "app") initApp();
})();
