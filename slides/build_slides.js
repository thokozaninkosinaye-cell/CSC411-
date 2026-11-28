const pptxgen = require("pptxgenjs");
const pres = new pptxgen();
pres.layout = "LAYOUT_16x9";
pres.title = "Immigration and Labour Laws Compliance - Legal Status Checker";
const NAVY = "12355B", LIGHT = "F3F5F8", GREEN = "1E8E3E", AMBER = "E8A200", RED = "C5221F";
const F = "Calibri";
let n = 0;
function base(title) {
  const s = pres.addSlide(); n++;
  s.background = { color: "FFFFFF" };
  s.addShape(pres.ShapeType.rect, { x: 0, y: 0, w: 10, h: 0.8, fill: { color: NAVY }, line: { color: NAVY } });
  s.addText(title, { x: 0.4, y: 0.1, w: 9.2, h: 0.6, fontFace: F, fontSize: 24, bold: true, color: "FFFFFF", isTextBox: true, margin: 0 });
  s.addText("Legal Status Checker  |  " + n, { x: 0.4, y: 5.25, w: 9.2, h: 0.3, fontFace: F, fontSize: 10, color: "888888", isTextBox: true, margin: 0 });
  return s;
}
function bullets(s, items, opt) {
  s.addText(items.map((t, i) => ({ text: t, options: { bullet: true, breakLine: i < items.length - 1 } })),
    Object.assign({ x: 0.5, y: 1.1, w: 9, h: 3.9, fontFace: F, fontSize: 18, color: "1B2430", valign: "top", paraSpaceAfter: 8, isTextBox: true }, opt || {}));
}
// 1 title
let s = pres.addSlide(); n++;
s.background = { color: NAVY };
s.addText("Immigration and Labour Laws Compliance", { x: 0.6, y: 1.2, w: 8.8, h: 1.0, fontFace: F, fontSize: 36, bold: true, color: "FFFFFF", isTextBox: true });
s.addText("A REST-based tool to check the legal status of individuals and companies", { x: 0.6, y: 2.3, w: 8.8, h: 0.7, fontFace: F, fontSize: 20, color: "DBE8F7", isTextBox: true });
s.addText("Commerce & Industry  |  Police  |  Home Affairs", { x: 0.6, y: 3.2, w: 8.8, h: 0.4, fontFace: F, fontSize: 16, color: "FFFFFF", isTextBox: true });
s.addText("[Name 1, Student No.]   [Name 2, Student No.]\nUniversity of Eswatini, Department of Computer Science", { x: 0.6, y: 4.2, w: 8.8, h: 0.8, fontFace: F, fontSize: 14, color: "DBE8F7", isTextBox: true });
s.addNotes("Introduce yourselves and the project. State both names and student numbers.");
// 2 problem
s = base("The problem");
bullets(s, ["Legal status is spread over three institutions: Home Affairs, Police, Commerce & Industry",
  "Officers phone or visit each office - verification takes days",
  "Nobody cross-checks: is every foreign employee on a valid permit for THIS employer?",
  "Officers get full files when a yes/no would do; no central audit trail",
  "Goal: one request, one verdict, with reasons, in seconds"]);
s.addNotes("Explain the manual process from Section 2 of the report.");
// 3 stakeholders
s = base("Stakeholders and roles");
const rows = [["Stakeholder", "Role"],
  ["Home Affairs", "Identity, passports, residence / work permits"],
  ["Police", "Criminal records, pending cases, warrants"],
  ["Commerce & Industry", "Company registry, licences, tax, labour inspections"],
  ["Officers (immigration, police, labour)", "Request checks, act on the verdict"],
  ["Companies and individuals", "Data subjects; affected by the verdict"],
  ["Administrator / auditor", "Operates system, reviews audit trail"]];
s.addTable(rows.map((r, i) => r.map(c => ({ text: c, options: { bold: i === 0, color: i === 0 ? "FFFFFF" : "1B2430", fill: { color: i === 0 ? NAVY : (i % 2 ? "FFFFFF" : LIGHT) }, fontFace: F, fontSize: 15 } }))),
  { x: 0.5, y: 1.1, w: 9, colW: [3.6, 5.4], border: { type: "solid", color: "CCCCCC", pt: 0.5 }, rowH: 0.5 });
// 4 DFD
s = base("Inter-organizational process (DFD)");
s.addImage({ path: "docs/dfd.png", x: 0.3, y: 1.3, w: 9.4, h: 9.4 * 360 / 1568 });
s.addText("Process 4.0 feeds employee IDs to Home Affairs: the cross-institution check the manual process rarely does.", { x: 0.5, y: 4.2, w: 9, h: 0.8, fontFace: F, fontSize: 16, color: "1B2430", isTextBox: true });
// 5 architecture
s = base("Integrated REST architecture");
s.addImage({ path: "docs/architecture.png", x: 0.3, y: 0.95, w: 5.6, h: 5.6 * 770 / 1190 });
s.addText([{ text: "Gateway orchestrates 3 independent ministry services", options: { bullet: true, breakLine: true } },
  { text: "REST + JSON, versioned /api/v1", options: { bullet: true, breakLine: true } },
  { text: "API key + RBAC; service key between tiers", options: { bullet: true, breakLine: true } },
  { text: "Parallel calls, timeout, retry, circuit breaker", options: { bullet: true, breakLine: true } },
  { text: "Rules engine + audit log", options: { bullet: true } }],
  { x: 6.1, y: 1.1, w: 3.6, h: 3.8, fontFace: F, fontSize: 14, color: "1B2430", valign: "top", paraSpaceAfter: 6, isTextBox: true });
// 6 requirements
s = base("Requirements");
s.addText("Functional", { x: 0.5, y: 1.0, w: 4.4, h: 0.4, fontFace: F, fontSize: 18, bold: true, color: NAVY, isTextBox: true });
s.addText(["Check an individual", "Check a company (licence, tax, violations, directors, employees)", "Check an employment relationship", "Ministry services expose REST APIs", "Verdict with findings; audit log"].map((t, i, a) => ({ text: t, options: { bullet: true, breakLine: i < a.length - 1 } })),
  { x: 0.5, y: 1.4, w: 4.4, h: 3.5, fontFace: F, fontSize: 14, color: "1B2430", valign: "top", paraSpaceAfter: 5, isTextBox: true });
s.addText("Non-functional", { x: 5.1, y: 1.0, w: 4.4, h: 0.4, fontFace: F, fontSize: 18, bold: true, color: NAVY, isTextBox: true });
s.addText(["Security and role-based access", "Privacy: data minimisation", "Resilience: one ministry down is not a failure", "Performance: parallel calls", "Maintainability: isolated rules", "Auditability"].map((t, i, a) => ({ text: t, options: { bullet: true, breakLine: i < a.length - 1 } })),
  { x: 5.1, y: 1.4, w: 4.4, h: 3.5, fontFace: F, fontSize: 14, color: "1B2430", valign: "top", paraSpaceAfter: 5, isTextBox: true });
// 7 class diagram
s = base("Class diagram");
s.addImage({ path: "docs/classes.png", x: 0.4, y: 1.0, w: 9.2, h: 9.2 * 733 / 1456 });
// 8 design decisions
s = base("Design patterns and technology");
bullets(s, ["Patterns: API Gateway, orchestration, circuit breaker, RBAC, database per service, app factory",
  "Python 3 + Flask, requests, ThreadPoolExecutor, SQLite audit log",
  "HTML + JavaScript client; Postman collection; unittest",
  "Git + GitHub for team collaboration",
  "Why REST? Simple, firewall-friendly, each ministry keeps ownership of its data"], { fontSize: 17 });
// 9 verdicts
s = base("How a verdict is decided");
const vr = [["Verdict", "Examples"],
  ["COMPLIANT", "Valid work permit tied to the employer, clear police record, valid licence"],
  ["REVIEW", "Pending criminal case; tax pending; a ministry unavailable"],
  ["NON_COMPLIANT", "Expired permit, warrant, expired licence, open labour violation, wrong employer on permit"]];
const col = { COMPLIANT: GREEN, REVIEW: AMBER, NON_COMPLIANT: RED };
s.addTable(vr.map((r, i) => r.map((c, j) => ({ text: c, options: { bold: i === 0 || j === 0, color: i === 0 || j === 0 ? "FFFFFF" : "1B2430", fill: { color: i === 0 ? NAVY : (j === 0 ? col[r[0]] : "FFFFFF") }, fontFace: F, fontSize: 15 } }))),
  { x: 0.5, y: 1.2, w: 9, colW: [2.2, 6.8], border: { type: "solid", color: "CCCCCC", pt: 0.5 }, rowH: 0.7 });
s.addText("Overall verdict = worst finding. Missing data is never treated as compliant.", { x: 0.5, y: 4.3, w: 9, h: 0.5, fontFace: F, fontSize: 16, bold: true, color: NAVY, isTextBox: true });
// 10 demo
s = base("Live demonstration");
bullets(s, ["Start:  python run_all.py   ->  http://127.0.0.1:5000",
  "Individual: Thandi (compliant), Li Wei (expired permit), John Banda (warrant)",
  "Role difference: police role sees case detail, labour role does not",
  "Company: Swazi Tech fails because employee Li Wei's permit expired",
  "Employment check: Maria Santos at the wrong employer",
  "Audit trail as administrator; stop Police service -> verdict becomes REVIEW"], { fontSize: 16 });
// 11 testing
s = base("Testing and results");
bullets(s, ["19 automated integration tests: all pass",
  "Covers authentication, RBAC, privacy, every scenario, permit revocation flowing through, audit, health, degraded mode",
  "Run:  python -m unittest discover -s tests -t ."]);
// 12 conclusion
s = base("Conclusion and future work");
bullets(s, ["Integrated process automated with independent REST services and an orchestrating gateway",
  "Cross-institution checks, data minimisation, resilience and audit achieved",
  "Future: OAuth2/JWT + mutual TLS, real ministry databases, OpenAPI, webhooks, Docker deployment",
  "Thank you - questions?"]);
pres.writeFile({ fileName: "slides/Presentation_Legal_Status_Checker.pptx" }).then(() => console.log("done"));
