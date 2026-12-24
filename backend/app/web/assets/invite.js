/* Accepting an invitation: the token comes from the path, nothing is stored here. */
(function () {
  "use strict";

  var token = (window.location.pathname.split("/invite/")[1] || "").split("/")[0];

  function alertBox(message) {
    var box = document.getElementById("invite-alert");
    if (!box) return;
    box.textContent = message;
    box.classList.remove("hidden");
  }

  function loadPreview() {
    if (!token) { alertBox("This invitation link is incomplete."); return; }
    fetch("/api/v1/invitations/" + encodeURIComponent(token) + "/preview", { cache: "no-store" })
      .then(function (response) {
        return response.json().then(function (body) {
          if (!response.ok) throw new Error(body.error ? body.error.message : "invalid");
          return body;
        });
      })
      .then(function (preview) {
        document.getElementById("invite-who").textContent =
          preview.email + " · " + preview.organization + " · " + preview.role;
        document.getElementById("invite-form").classList.remove("hidden");
      })
      .catch(function () {
        document.getElementById("invite-who").textContent = "";
        alertBox("This invitation is not valid, has expired, or has already been used.");
      });
  }

  function accept(event) {
    event.preventDefault();
    var button = document.getElementById("invite-submit");
    button.disabled = true;
    fetch("/api/v1/invitations/" + encodeURIComponent(token) + "/accept", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      credentials: "same-origin",
      body: JSON.stringify({
        full_name: document.getElementById("full_name").value,
        password: document.getElementById("password").value
      })
    })
      .then(function (response) {
        return response.json().then(function (body) {
          if (!response.ok) throw new Error(body.error ? body.error.message : "failed");
          return body;
        });
      })
      .then(function () { window.location.replace("/app"); })
      .catch(function (error) {
        button.disabled = false;
        alertBox(error.message || "The invitation could not be accepted.");
      });
  }

  var form = document.getElementById("invite-form");
  if (form) form.addEventListener("submit", accept);
  loadPreview();
})();
