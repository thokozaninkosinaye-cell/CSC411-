"use strict";
/* Legal Status Checker web client. No inline handlers (strict CSP); token is kept in memory only. */
const $ = (id) => document.getElementById(id);
const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
const LEVELS = new Set(["COMPLIANT", "REVIEW", "NON_COMPLIANT", "UP", "DOWN", "DEGRADED", "ERROR"]);
const badge = (v, extra) => `<span class="badge ${LEVELS.has(v) ? v : ""}"${extra ? ` style="${extra}"` : ""}>${esc(v)}</span>`;

const session = {token: null, expiresAt: 0, label: "", mode: null, apiKey: null};
let auditOffset = 0;

async function rawFetch(method, path, body, withToken) {
  const headers = {"Content-Type": "application/json"};
  if (withToken && session.token) headers["Authorization"] = "Bearer " + session.token;
  try {
    const r = await fetch(path, {method, headers, body: body === undefined ? undefined : JSON.stringify(body)});
    const data = await r.json().catch(() => ({}));
    return {status: r.status, data};
  } catch (e) {
    return {status: 0, data: {error: {code: "NETWORK", message: e.message}}};
  }
}

/* ---- authentication: the token lives in memory only; reloading the page signs the user out ---- */
function applySession(d) {
  session.token = d.access_token;
  session.expiresAt = Date.now() + d.expires_in * 1000;
  session.label = `${d.officer} (${d.role})`;
  session.mode = session.mode || "key";
}

function showView(signedIn) {
  $("auth-view").hidden = signedIn;
  $("app-view").hidden = !signedIn;
  if (signedIn) { showSession(); actions.health(); }
}

function authMessage(text, good) {
  $("auth-msg").className = "auth-msg " + (good ? "ok" : "bad");
  $("auth-msg").textContent = text;
}

/* Demo path: exchange an API key for a token. Also used to refresh a key-based session. */
async function signIn() {
  const key = (session.apiKey || $("apikey").value).trim();
  try {
    const r = await fetch("/api/v1/auth/token", {method: "POST", headers: {"X-API-Key": key}});
    const d = await r.json();
    if (!r.ok) throw new Error(d.error ? d.error.message : "sign-in failed");
    session.mode = "key";
    session.apiKey = key;
    applySession(d);
  } catch (e) {
    session.token = null;
    session.label = "";
    authMessage("Sign-in failed: " + e.message, false);
    showView(false);
    return false;
  }
  authMessage("", true);
  showView(true);
  return true;
}

/* Password path: login or register. Passwords are never kept after the request completes. */
async function credentialsAuth(path, body) {
  const res = await rawFetch("POST", path, body, false);
  if (res.status === 200 || res.status === 201) {
    session.mode = "password";
    session.apiKey = null;
    applySession(res.data);
    authMessage("", true);
    showView(true);
    return true;
  }
  authMessage(res.data.error ? res.data.error.message : "Could not reach the server", false);
  return false;
}

function logout() {
  session.token = null; session.apiKey = null; session.mode = null; session.label = "";
  for (const id of ["li-pass", "su-pass", "su-pass2"]) $(id).value = "";
  authMessage("You have been logged out.", true);
  showView(false);
}

function showTab(which) {
  const login = which === "login";
  $("login-form").hidden = !login;
  $("signup-form").hidden = login;
  $("tab-login").classList.toggle("active", login);
  $("tab-signup").classList.toggle("active", !login);
  $("tab-login").setAttribute("aria-selected", String(login));
  $("tab-signup").setAttribute("aria-selected", String(!login));
  authMessage("", true);
}

function showSession() {
  if (!session.token) { $("session").textContent = "Not signed in"; return; }
  const left = Math.max(0, Math.round((session.expiresAt - Date.now()) / 1000));
  $("session").innerHTML = `<span class="ok">Signed in as ${esc(session.label)}</span> - session refreshes automatically (token expires in ${left}s)`;
}

/* A password session cannot silently re-exchange a key. When its token runs out the user must log in again. */
async function refreshSession() {
  if (session.mode === "key") return signIn();
  logout();
  authMessage("Your session expired - please log in again.", false);
  return false;
}

/* Calls the API with the bearer token; if it expired, signs in again once and retries. */
async function api(method, path, body) {
  if (!session.token || Date.now() >= session.expiresAt - 2000) {
    if (!(await refreshSession())) return {error: {code: "UNAUTHORISED", message: "Please log in again"}};
  }
  let res = await rawFetch(method, path, body, true);
  if (res.status === 401 && (await refreshSession())) res = await rawFetch(method, path, body, true);
  return res.data;
}

function renderReport(r, title) {
  if (r.error) { $("out").innerHTML = `<b>${esc(r.error.code)}</b>: ${esc(r.error.message)}`; return; }
  const findings = (r.findings || []).map((f) =>
    `<li>${badge(f.level, "font-size:11px")} ${esc(f.message)}${f.advisory ? " <small class='muted'>(advisory)</small>" : ""}</li>`).join("");
  $("out").innerHTML = `<h3>${esc(title)} ${badge(r.status)}</h3><ul>${findings}</ul>` +
    `<details><summary>Raw JSON</summary><pre>${esc(JSON.stringify(r, null, 2))}</pre></details>`;
}

const val = (id) => $(id).value.trim();
const enc = encodeURIComponent;

const actions = {
  signin: signIn,
  logout,
  "show-login"() { showTab("login"); },
  "show-signup"() { showTab("signup"); },
  async indiv() { renderReport(await api("GET", "/api/v1/compliance/individuals/" + enc(val("pid"))), "Individual " + val("pid")); },
  async comp() { renderReport(await api("GET", "/api/v1/compliance/companies/" + enc(val("reg"))), "Company " + val("reg")); },
  async emp() {
    const r = await api("POST", "/api/v1/compliance/employment-checks", {id_number: val("pid"), company_reg: val("reg")});
    renderReport(r, `Employment ${val("pid")} @ ${val("reg")}`);
  },

  async health() {
    const r = await rawFetch("GET", "/api/v1/health", undefined, false);
    if (!r.data.components) { $("health").innerHTML = badge("DOWN") + " gateway unreachable"; return; }
    const names = {gateway: "Gateway", home_affairs: "Home Affairs", police: "Police", commerce: "Commerce & Industry"};
    $("health").innerHTML = Object.entries(r.data.components).map(([k, up]) =>
      `<span>${badge(up ? "UP" : "DOWN")} ${esc(names[k] || k)}</span>`).join("") + `<span>Overall: ${badge(r.data.status)}</span>`;
  },

  async bulk() {
    const ids = $("bulk-ids").value.split(/[\s,;]+/).filter(Boolean);
    const r = await api("POST", "/api/v1/compliance/individuals/bulk-checks", {id_numbers: ids});
    if (r.error) { $("bulk-out").innerHTML = `<p class="bad">${esc(r.error.code)}: ${esc(r.error.message)}</p>`; return; }
    const s = r.summary;
    const rows = r.results.map((x) => x.error
      ? `<tr><td>${esc(x.id_number)}</td><td>${badge("ERROR")}</td><td>${esc(x.error.message)}</td></tr>`
      : `<tr><td>${esc(x.id_number)}</td><td>${badge(x.status)}</td><td>${esc(x.findings.map((f) => f.message).join("; "))}</td></tr>`).join("");
    $("bulk-out").innerHTML = `<p>${r.count} checked: ${badge("COMPLIANT")} ${s.COMPLIANT} ${badge("REVIEW")} ${s.REVIEW} ` +
      `${badge("NON_COMPLIANT")} ${s.NON_COMPLIANT} ${badge("ERROR")} ${s.ERROR}</p><table><tr><th>ID</th><th>Verdict</th><th>Findings</th></tr>${rows}</table>`;
  },

  async "permit-issue"() {
    const body = {number: val("mp-number"), holder: val("mp-holder"), type: val("mp-type"), expiry: val("mp-expiry")};
    if (val("mp-employer")) body.employer_reg = val("mp-employer");
    maintResult(await api("POST", "/api/v1/maintenance/permits", body), "Permit issued");
  },
  async "permit-revoke"() { maintResult(await api("DELETE", "/api/v1/maintenance/permits/" + enc(val("mr-number"))), "Permit revoked"); },
  async case() {
    maintResult(await api("POST", "/api/v1/maintenance/police-cases",
      {id_number: val("mc-id"), case_no: val("mc-case"), offence: val("mc-offence"), state: val("mc-state")}), "Case saved");
  },
  async violation() {
    maintResult(await api("POST", `/api/v1/maintenance/companies/${enc(val("mv-reg"))}/violations`,
      {ref: val("mv-ref"), description: val("mv-desc")}), "Violation recorded");
  },

  async "aud-load"() { auditOffset = 0; await loadAudit(); },
  async "aud-next"() { auditOffset += Number(val("aud-limit")); await loadAudit(); },
  async "aud-prev"() { auditOffset = Math.max(0, auditOffset - Number(val("aud-limit"))); await loadAudit(); },
};

function maintResult(r, okText) {
  $("maint-out").innerHTML = r.error
    ? `<p class="bad">${esc(r.error.code)}: ${esc(r.error.message)}</p>`
    : `<p class="ok">${esc(okText)}.</p><details><summary>Response</summary><pre>${esc(JSON.stringify(r, null, 2))}</pre></details>`;
  actions.health();
}

async function loadAudit() {
  const limit = Number(val("aud-limit"));
  const q = new URLSearchParams({limit, offset: auditOffset});
  if (val("aud-action")) q.set("action", val("aud-action"));
  const r = await api("GET", "/api/v1/audit?" + q.toString());
  if (r.error) { $("aud-out").innerHTML = `<p class="bad">${esc(r.error.message)}</p>`; return; }
  const rows = r.map((a) => `<tr><td>${esc(a.timestamp)}</td><td>${esc(a.officer)}</td><td>${esc(a.action)}</td>` +
    `<td>${esc(a.subject)}</td><td>${esc(a.result)}</td><td>${esc(a.request_id || "")}</td></tr>`).join("");
  $("aud-out").innerHTML = `<table><tr><th>Time</th><th>Officer</th><th>Action</th><th>Subject</th><th>Result</th><th>Request</th></tr>${rows}</table>`;
  $("aud-page").textContent = `page ${Math.floor(auditOffset / limit) + 1}` + (r.length < limit ? " (last)" : "");
}

document.addEventListener("click", (ev) => {
  const btn = ev.target.closest("[data-action]");
  if (btn && actions[btn.dataset.action]) actions[btn.dataset.action]();
});
$("role").addEventListener("change", () => { $("apikey").value = $("role").value; });

$("login-form").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  const ok = await credentialsAuth("/api/v1/auth/login", {username: $("li-user").value.trim(), password: $("li-pass").value});
  if (ok) $("li-pass").value = "";
});

$("signup-form").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  if ($("su-pass").value !== $("su-pass2").value) { authMessage("The two passwords do not match", false); return; }
  const ok = await credentialsAuth("/api/v1/auth/register", {
    full_name: $("su-name").value.trim(), username: $("su-user").value.trim(),
    role: $("su-role").value, password: $("su-pass").value});
  if (ok) { $("su-pass").value = ""; $("su-pass2").value = ""; }
});

const nextYear = new Date(); nextYear.setFullYear(nextYear.getFullYear() + 1);
$("mp-expiry").value = nextYear.toISOString().slice(0, 10);
setInterval(showSession, 1000);
setInterval(() => { if (session.token) actions.health(); }, 30000);
showView(false);
