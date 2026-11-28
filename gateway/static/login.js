"use strict";
/* Login page. No inline handlers (strict CSP). The session lives in an HttpOnly cookie set by the server,
   so this script never handles the token. */
const $ = (id) => document.getElementById(id);

function show(id, text) {
  const el = $(id);
  el.textContent = text;
  el.hidden = !text;
}

async function alreadySignedIn() {
  try {
    const r = await fetch("/api/v1/auth/me", {credentials: "same-origin"});
    if (r.ok) window.location.replace("/");
  } catch (e) { /* offline: stay on the form */ }
}

async function submit(ev) {
  ev.preventDefault();
  const username = $("username").value.trim();
  const password = $("password").value;
  show("login-error", "");
  if (!username || !password) { show("login-error", "Enter your username and password."); return; }
  const btn = $("login-submit");
  btn.disabled = true;
  try {
    const r = await fetch("/api/v1/auth/login", {
      method: "POST", credentials: "same-origin",
      headers: {"Content-Type": "application/json"}, body: JSON.stringify({username, password})});
    const d = await r.json().catch(() => ({}));
    if (r.ok) { window.location.replace("/"); return; }
    $("password").value = "";
    show("login-error", d.error ? d.error.message : "Sign-in failed (" + r.status + ")");
    $("password").focus();
  } catch (e) {
    show("login-error", "Cannot reach the server: " + e.message);
  } finally {
    btn.disabled = false;
  }
}

$("login-form").addEventListener("submit", submit);
$("pw-toggle").addEventListener("click", () => {
  const hidden = $("password").type === "password";
  $("password").type = hidden ? "text" : "password";
  $("pw-toggle").textContent = hidden ? "Hide" : "Show";
  $("pw-toggle").setAttribute("aria-pressed", String(hidden));
});

const q = new URLSearchParams(window.location.search);
if (q.get("expired")) show("login-info", "Your session has ended. Please sign in again.");
else if (q.get("loggedout")) show("login-info", "You have been logged out.");
alreadySignedIn();
