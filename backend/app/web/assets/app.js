(function () {
  "use strict";

  var LANG_KEY = "dahema_lang";
  var TOKEN_KEY = "dahema_token";
  var dict = window.DAHEMA_I18N;
  var page = window.DAHEMA_PAGE;

  /* One source of truth: the cookie. It is what the server receives, so the
     sentences the server writes and the labels the page writes always agree.
     localStorage used to hold a second copy and the two drifted apart
     (BUG-QA-003). */
  function lang() {
    var match = document.cookie.match(/(?:^|;\s*)dahema_lang=([^;]+)/);
    var saved = match ? decodeURIComponent(match[1]) : "";
    return saved === "ar" ? "ar" : "en";
  }

  function hasExplicitLang() {
    return /(?:^|;\s*)dahema_lang=/.test(document.cookie);
  }

  /* The language saved on the settings page is the default. The local toggle
     still wins, so a visitor who flipped the switch on the public site keeps
     their choice. */
  function adoptSavedLanguage() {
    /* The saved preference wins over a browser that has no cookie yet: a new
       browser used to come back in Arabic while the account said English
       (final review, item 12). One reload settles it, and after that the two
       agree, so this cannot loop. */
    if (page === "login" || page === "signup" || page === "reset" || page === "home") return;
    if (!token()) return;
    fetch("/api/v1/me/preferences", { headers: { Accept: "application/json" }, credentials: "same-origin" })
      .then(function (response) { return response.ok ? response.json() : null; })
      .then(function (prefs) {
        if (!prefs || (prefs.language !== "ar" && prefs.language !== "en")) return;
        if (prefs.language === lang()) return;
        document.cookie = "dahema_lang=" + prefs.language + "; path=/; max-age=31536000; samesite=lax";
        window.location.reload();
      })
      .catch(function () {});
    return;
    // Only a signed-in visitor has saved preferences. Asking on the public site
    // sent an unauthenticated request that answered 401 on every visit, which
    // showed up as an error in the browser console of a page nobody is signed
    // in on.
    if (page === "login" || page === "signup" || page === "reset" || page === "home") return;
    if (!token()) return;
    fetch("/api/v1/me/preferences", { headers: { Accept: "application/json" }, credentials: "same-origin" })
      .then(function (response) { return response.ok ? response.json() : null; })
      .then(function (prefs) {
        if (!prefs || (prefs.language !== "ar" && prefs.language !== "en")) return;
        // A switch clicked while this request was in flight has already chosen
        // a language: do not overwrite it with the stored one.
        if (hasExplicitLang()) return;
        document.cookie = "dahema_lang=" + prefs.language + "; path=/; max-age=31536000; samesite=lax";
        applyLanguage();
      })
      .catch(function () {});
  }

  function setLanguage(next) {
    document.cookie = "dahema_lang=" + next + "; path=/; max-age=31536000; samesite=lax";
    // Cards, tables and charts are built once, in the language that was active
    // when the page loaded, so switching has to start the page again; otherwise
    // the shell turns Arabic around English content.
    window.location.reload();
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
    var holders = document.querySelectorAll("[data-i18n-placeholder]");
    for (var j = 0; j < holders.length; j += 1) {
      var pkey = holders[j].getAttribute("data-i18n-placeholder");
      if (pkey) holders[j].setAttribute("placeholder", t(pkey));
    }
    /* Attributes that carry a word, not text: the play button's accessible
       name and the phone menu's label were English on an Arabic page. */
    var named = document.querySelectorAll("[data-i18n-aria-label]");
    for (var n = 0; n < named.length; n += 1) {
      var akey = named[n].getAttribute("data-i18n-aria-label");
      if (akey) named[n].setAttribute("aria-label", t(akey));
    }
    var titles = document.querySelectorAll("[data-i18n-title]");
    for (var q = 0; q < titles.length; q += 1) {
      var tkey = titles[q].getAttribute("data-i18n-title");
      if (tkey) titles[q].setAttribute("title", t(tkey));
    }
    var button = document.getElementById("lang");
    if (button) button.textContent = current === "ar" ? "English" : "العربية";
    /* A native date field shows its format in the browser's own locale, which
       put mm/dd/yyyy inside an Arabic page. The element's language is set to
       match the page, and a line beside the fields says how they read, so the
       format is never a guess (QA item 5). Chrome ignores the element's lang
       for this (checked 27 Dec 2026), so the field's own label also carries
       the order in words: "من (يوم/شهر/سنة)". */
    var dates = document.querySelectorAll('input[type="date"]');
    for (var k = 0; k < dates.length; k += 1) {
      if (current === "ar") dates[k].setAttribute("lang", "ar-EG");
      else dates[k].removeAttribute("lang");
      var field = dates[k];
      if (field.id) {
        var label = document.querySelector('label[for="' + field.id + '"]');
        if (label) {
          if (current === "ar") label.setAttribute("data-format", t("date.format.inline"));
          else label.removeAttribute("data-format");
        }
      }
    }
    var hints = document.querySelectorAll("[data-date-hint]");
    var order = browserDateOrder();
    for (var h = 0; h < hints.length; h += 1) {
      hints[h].textContent = order ? t("date.format." + order) : "";
    }
    if (page === "home") renderIndustries();
  }

  /* The order a native date field prints, taken from the browser's own locale.
     Setting the element's language does not change it in Chrome, so the page
     says what the field does instead of promising a different order. */
  function browserDateOrder() {
    try {
      var parts = new Intl.DateTimeFormat(undefined, {
        year: "numeric", month: "2-digit", day: "2-digit"
      }).formatToParts(new Date(2026, 10, 22));
      var order = parts
        .filter(function (part) { return part.type === "year" || part.type === "month" || part.type === "day"; })
        .map(function (part) { return part.type.charAt(0); })
        .join("");
      return order === "mdy" || order === "dmy" || order === "ymd" ? order : "";
    } catch (error) {
      return "";
    }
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
    document.cookie = "dahema_lang=" + next + "; path=/; max-age=31536000; samesite=lax";
    applyLanguage();
    /* Cards, tables and charts are built once, in the language that was
       active when the page loaded. Translating only the static labels left
       the overview's cards in the old language until a manual reload, so the
       switch saves the preference and then starts the page again. The public
       landing page re-renders in place, so it is not reloaded. */
    if (page === "home") {
      saveLanguage(next);
      return;
    }
    saveLanguage(next).then(function () { window.location.reload(); },
      function () { window.location.reload(); });
  }

  /* The switch used to change only the cookie while the server kept its own
     copy in the saved preferences, and the sentences the server writes came
     back in the other language. Saving here makes the preference the one
     source of truth, so the two can never disagree (BUG-QA-003). */
  function saveLanguage(next) {
    return fetch("/api/v1/me/preferences", {
      headers: { Accept: "application/json" },
      credentials: "same-origin",
      cache: "no-store"
    })
      .then(function (response) { return response.ok ? response.json() : null; })
      .then(function (prefs) {
        if (!prefs) return null;
        return api("/api/v1/me/preferences", {
          method: "PUT",
          body: {
            language: next,
            timezone: prefs.timezone || "UTC",
            date_format: prefs.date_format || "YYYY-MM-DD",
            currency: prefs.currency || ""
          }
        });
      })
      .catch(function () {});
  }

  /* The session token lives in an httpOnly cookie, so this page cannot read it
     and does not try. What it can read is the CSRF cookie, which must be sent
     back in a header on anything that changes state. */
  function csrfToken() {
    var match = document.cookie.match(/(?:^|;\s*)dahema_csrf=([^;]+)/);
    return match ? decodeURIComponent(match[1]) : "";
  }

  function token() {
    return csrfToken();
  }

  function rememberToken() {
    // Kept for callers: the server sets the cookies, the page stores nothing.
  }

  function forgetToken() {
    sessionStorage.removeItem(TOKEN_KEY);
    // The CSRF cookie outlives the session, and the sign-in page treats its
    // presence as "already signed in". Leaving it behind after the session is
    // refused sent the browser /app -> /login -> /app for ever, so the form
    // could never be reached (BUG-QA-006).
    document.cookie = "dahema_csrf=; path=/; max-age=0; samesite=lax";
  }

  function api(path, options) {
    var settings = options || {};
    var headers = Object.assign({ "Content-Type": "application/json" }, settings.headers || {});
    var csrf = csrfToken();
    if (csrf) headers["X-CSRF-Token"] = csrf;
    return fetch(path, {
      method: settings.method || "GET",
      headers: headers,
      credentials: "same-origin",
      body: settings.body ? JSON.stringify(settings.body) : undefined,
      cache: "no-store"
    });
  }

  /* A write is refused when the CSRF cookie and the session disagree - what a
     redeploy used to cause, and what a page that cleared the cookie leaves
     behind. Any read re-issues the cookie (the server repairs the pair), so one
     GET fixes it and the write is tried again instead of showing the visitor a
     red bar they cannot act on (BUG-QA-007). */
  (function () {
    var raw = window.fetch ? window.fetch.bind(window) : null;
    if (!raw) return;

    function isWrite(method) {
      return method !== "GET" && method !== "HEAD" && method !== "OPTIONS";
    }

    function sameOrigin(url) {
      return url.charAt(0) === "/" || url.indexOf(window.location.origin) === 0;
    }

    function withToken(settings) {
      var csrf = csrfToken();
      if (!csrf) return settings;
      settings.headers = Object.assign({}, settings.headers || {});
      if (!settings.headers["X-CSRF-Token"]) settings.headers["X-CSRF-Token"] = csrf;
      return settings;
    }

    window.fetch = function (input, init) {
      var settings = init || {};
      var url = typeof input === "string" ? input : (input && input.url) || "";
      var method = String(settings.method || "GET").toUpperCase();
      if (!isWrite(method) || !sameOrigin(url)) return raw(input, settings);

      return raw(input, withToken(settings)).then(function (response) {
        if (response.status !== 403) return response;
        return response.clone().json().then(function (payload) {
          var message = (payload && payload.error && payload.error.message) || "";
          if (message.toLowerCase().indexOf("csrf") === -1) return response;
          return raw("/api/v1/auth/me", { credentials: "same-origin", cache: "no-store" })
            .then(function () { return raw(input, withToken(settings)); })
            .catch(function () { return response; });
        }).catch(function () { return response; });
      });
    };
  })();

  /* ---------------- login page ---------------- */
  function initLogin() {
    var form = document.getElementById("login-form");
    var errorBox = document.getElementById("error");
    var submit = document.getElementById("submit");
    if (!form) return;

    /* A visitor bounced here from a page that needed a session is told why,
       instead of landing on an empty form with no explanation (BUG-QA-006). */
    if (/[?&]reason=expired/.test(window.location.search)) {
      var notice = t("login.expired");
      if (window.DAHEMA_UI) window.DAHEMA_UI.alert("error", notice, "warn");
      else if (errorBox) {
        errorBox.textContent = notice;
        errorBox.classList.remove("hidden");
      }
    }

    if (token()) {
      // A CSRF cookie alone does not prove a session: ask the server before
      // sending the visitor to a page that would only bounce them back.
      api("/api/v1/auth/me")
        .then(function (response) {
          if (response.ok) {
            window.location.replace("/app");
            return;
          }
          // Only the server saying the session is gone clears the cookie. A
          // failed request (a redeploy in the middle of a page load) used to
          // delete it too, and then every write was refused until the visitor
          // signed in again.
          if (response.status === 401 || response.status === 403) forgetToken();
        })
        .catch(function () {});
    }

    form.addEventListener("submit", function (event) {
      event.preventDefault();
      errorBox.classList.add("hidden");
      /* The browser's own "Please fill out this field" bubble is English
         whatever the page says, so the form is novalidate and this is the
         check (final review, item 11). */
      var emailField = document.getElementById("email");
      var passwordField = document.getElementById("password");
      if (!emailField.value.trim() || !passwordField.value) {
        var missing = t("login.needBoth");
        if (window.DAHEMA_UI) window.DAHEMA_UI.alert("error", missing, "error");
        else { errorBox.textContent = missing; errorBox.classList.remove("hidden"); }
        return;
      }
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
          rememberToken();
          window.location.replace("/app");
        })
        .catch(function (failure) {
          var message = failure && failure.message && failure.message !== "login_failed"
            ? failure.message
            : t("login.failed");
          if (window.DAHEMA_UI) window.DAHEMA_UI.alert("error", message, "error");
          else { errorBox.textContent = message; errorBox.classList.remove("hidden"); }
          submit.disabled = false;
          submit.textContent = t("login.submit");
        });
    });
  }

  /* ---------------- app page ---------------- */
  function initApp() {
    if (!token()) {
      window.location.replace("/login?reason=expired");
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
          window.location.replace("/login?reason=expired");
          return null;
        }
        return response.json();
      })
      .then(function (principal) {
        if (!principal) return;
        var email = document.getElementById("who-email");
        var role = document.getElementById("who-role");
        if (email) email.textContent = principal.email;
        if (role) {
          // The badge is a word a person reads, so it follows the language.
          var key = "role." + principal.role;
          var translated = t(key);
          role.textContent = translated === key ? principal.role : translated;
        }
        loadAudit(principal);
      })
      .catch(function () {
        var email = document.getElementById("who-email");
        if (email) email.textContent = t("login.down");
      });
  }

  /* The overview shows guidance instead of a wall of "No data" while the
     organisation has nothing in it. data.js calls this once it knows how many
     datasets exist. */
  window.DAHEMA_ONBOARDING = function (count) {
    var box = document.getElementById("onboarding");
    if (!box) return;
    box.classList.toggle("hidden", count > 0);
  };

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
            var when = entry.created_at ? window.DAHEMA_DATE.format(entry.created_at) : "";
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
  /* A copy of the language used to live in localStorage as well, and the page
     scripts read that copy first: a browser that had switched to Arabic kept
     painting the panels English because the stored copy still said "en"
     (BUG-QA-008). The cookie is the only copy now; the stale key goes. */
  try {
    window.localStorage.removeItem(LANG_KEY);
  } catch (error) {
    /* private mode with storage disabled: nothing to clean */
  }

  window.DAHEMA_SET_LANG = setLanguage;
  window.DAHEMA_LANG = lang;
  applyLanguage();
  adoptSavedLanguage();
  var langButton = document.getElementById("lang");
  if (langButton && !window.DAHEMA_LANG_WIRED) {
    window.DAHEMA_LANG_WIRED = true;
    langButton.addEventListener("click", toggleLanguage);
  }

  if (page === "home") renderIndustries();
  if (page === "login") initLogin();
  if (page === "app") initApp();
})();
