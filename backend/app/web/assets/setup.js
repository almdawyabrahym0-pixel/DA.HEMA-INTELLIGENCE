/* First-run setup: one form, then the sign-in page. */
(function () {
  "use strict";

  function alertBox(message, ok) {
    var box = document.getElementById("setup-alert");
    if (!box) return;
    box.textContent = message;
    box.classList.toggle("hidden", !message);
    box.style.borderColor = ok ? "rgba(80, 200, 140, .5)" : "";
  }

  function check() {
    fetch("/api/v1/setup", { cache: "no-store" })
      .then(function (response) { return response.ok ? response.json() : { needed: false }; })
      .then(function (state) {
        if (!state.needed) {
          document.getElementById("setup-form").classList.add("hidden");
          alertBox("This installation already has an account. Open /login to sign in.", true);
        }
      });
  }

  function submit(event) {
    event.preventDefault();
    var button = document.getElementById("setup-submit");
    button.disabled = true;
    fetch("/api/v1/setup", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        email: document.getElementById("email").value,
        full_name: document.getElementById("full_name").value,
        organization: document.getElementById("organization").value,
        password: document.getElementById("password").value
      })
    })
      .then(function (response) {
        return response.json().then(function (body) {
          if (!response.ok) {
            var detail = body.error ? body.error.message : (body.detail || "failed");
            throw new Error(typeof detail === "object" ? JSON.stringify(detail) : detail);
          }
          return body;
        });
      })
      .then(function () { window.location.replace("/login"); })
      .catch(function (error) {
        button.disabled = false;
        alertBox(error.message || "The account could not be created.");
      });
  }

  var form = document.getElementById("setup-form");
  if (form) form.addEventListener("submit", submit);
  check();
})();
