from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import cm
from reportlab.lib import colors
from reportlab.platypus import (SimpleDocTemplate, Paragraph, Spacer, PageBreak, Table, TableStyle,
                                Image, Preformatted, KeepTogether)
from PIL import Image as PILImage

TEAM = [("Thokozani", "[STUDENT NUMBER 1]"), ("[PARTNER NAME]", "[STUDENT NUMBER 2]")]
GITHUB = "https://github.com/[your-username]/legal-status-checker"

ss = getSampleStyleSheet()
B = ParagraphStyle("B", parent=ss["BodyText"], fontSize=10.5, leading=15, spaceAfter=7)
H1 = ParagraphStyle("H1", parent=ss["Heading1"], fontSize=17, textColor=colors.HexColor("#12355b"), spaceBefore=6, spaceAfter=10)
H2 = ParagraphStyle("H2", parent=ss["Heading2"], fontSize=13, textColor=colors.HexColor("#12355b"), spaceBefore=8, spaceAfter=6)
H3 = ParagraphStyle("H3", parent=ss["Heading3"], fontSize=11, spaceBefore=6, spaceAfter=3)
BL = ParagraphStyle("BL", parent=B, leftIndent=14, bulletIndent=4, spaceAfter=3)
CAP = ParagraphStyle("CAP", parent=B, fontSize=9, textColor=colors.grey, alignment=1)
CODE = ParagraphStyle("CODE", fontName="Courier", fontSize=8, leading=10, backColor=colors.HexColor("#f3f5f8"), borderPadding=4, spaceAfter=8)
TC = ParagraphStyle("TC", parent=B, fontSize=8.5, leading=11, spaceAfter=0)

story = []
P = lambda t, s=B: story.append(Paragraph(t, s))
def bullets(items):
    for i in items: story.append(Paragraph(i, BL, bulletText="\u2022"))
    story.append(Spacer(1, 4))
def table(rows, widths, header=True):
    data = [[Paragraph(str(c), TC) for c in r] for r in rows]
    t = Table(data, colWidths=[w*cm for w in widths], repeatRows=1 if header else 0)
    st = [("GRID", (0,0), (-1,-1), 0.4, colors.grey), ("VALIGN", (0,0), (-1,-1), "TOP"),
          ("LEFTPADDING", (0,0), (-1,-1), 4), ("RIGHTPADDING", (0,0), (-1,-1), 4)]
    if header: st.append(("BACKGROUND", (0,0), (-1,0), colors.HexColor("#dbe8f7")))
    t.setStyle(TableStyle(st)); story.append(t); story.append(Spacer(1, 8))
def img(path, caption, width=16.5):
    w, h = PILImage.open(path).size
    story.append(KeepTogether([Image(path, width=width*cm, height=width*cm*h/w), Paragraph(caption, CAP)]))
def code(txt): story.append(Preformatted(txt, CODE))

# ------------------------------------------------------------------ cover
story += [Spacer(1, 3*cm),
          Paragraph("Immigration and Labour Laws Compliance", ParagraphStyle("T", parent=ss["Title"], fontSize=26, textColor=colors.HexColor("#12355b"))),
          Paragraph("Development of a REST-Based Tool to Check the Legal Status of Individuals and Companies", ParagraphStyle("T2", parent=ss["Title"], fontSize=15, leading=20)),
          Paragraph("Integrating the Ministry of Commerce, Industry &amp; Trade, the Police and the Ministry of Home Affairs", ParagraphStyle("T3", parent=B, alignment=1, fontSize=12)),
          Spacer(1, 2*cm)]
table([["Team member", "Student number"]] + [[n, s] for n, s in TEAM], [8, 6])
P("University of Eswatini, Department of Computer Science", ParagraphStyle("c", parent=B, alignment=1))
P("Submission date: 4 November 2026", ParagraphStyle("c", parent=B, alignment=1))
P("Project repository: " + GITHUB, ParagraphStyle("c", parent=B, alignment=1))
story.append(PageBreak())

# ------------------------------------------------------------------ contents
P("Table of Contents", H1)
bullets(["1. Introduction", "2. Requirement Analysis (inter-institutional process, stakeholders, DFD)",
         "3. System Design (functional and non-functional requirements, architecture, patterns, technology, class diagram)",
         "4. Implementation Details", "5. Conclusion", "6. References", "Appendix A - Seed data and test scenarios", "Appendix B - How to run"])
story.append(PageBreak())

# ------------------------------------------------------------------ 1 intro
P("1. Introduction", H1)
P("Employers, regulators and border officials regularly need to answer one deceptively simple question: <i>is this person, or this company, "
  "operating lawfully?</i> Today the answer is scattered over several institutions. The Ministry of Home Affairs knows whether a foreign national holds a valid "
  "residence or work permit. The Police know whether the person has an outstanding warrant or a conviction. The Ministry of Commerce, Industry &amp; Trade "
  "knows whether a company is registered, holds a valid trading licence, is tax-compliant and has been cited by labour inspectors. Each institution runs its "
  "own system, so an officer must visit or phone several offices, wait for paper confirmation, and manually reconcile the results.")
P("This project designs and implements a <b>legal-status checking tool</b> that automates this inter-institutional process. Each institution keeps authority over "
  "its own data and exposes it through a REST API; an integration gateway orchestrates the calls, applies a transparent rules engine for immigration and "
  "labour-law compliance, enforces role-based access and records every check in an audit log. The result is a single compliance verdict - "
  "<b>COMPLIANT</b>, <b>REVIEW</b> or <b>NON_COMPLIANT</b> - together with the specific findings that justify it.")
P("<b>Objectives.</b>", B)
bullets(["Describe the inter-institutional process, its stakeholders and information flows (Section 2).",
         "Design an integrated, REST-based architecture and justify the design elements (Section 3).",
         "Implement a working demonstration with three ministry services, a gateway and a web client (Section 4).",
         "Verify the behaviour with an automated integration test-suite and demonstrate it in a recorded presentation."])
P("<b>Scope and assumptions.</b> All persons, companies and records in the demo are fictitious. Authentication uses API keys and a shared service key to keep the demo "
  "self-contained; Section 3 explains the production alternatives (OAuth 2.0 / mutual TLS). Labour-inspection data is held by the Commerce, Industry &amp; Trade "
  "service because the assignment groups labour-law compliance with that ministry. The compliance rules are a simplified model of typical immigration and labour "
  "requirements, not a statement of the exact law of Eswatini, and would be replaced by the legal rules supplied by the institutions in a real deployment.")
P("<b>Report structure.</b> Section 2 analyses the current process; Section 3 presents the design; Section 4 explains the implementation and testing; Section 5 concludes.")
story.append(PageBreak())

# ------------------------------------------------------------------ 2 requirement analysis
P("2. Requirement Analysis", H1)
P("2.1 The multi-institutional process", H2)
P("The process begins when someone with a legitimate interest - an immigration officer at a checkpoint, a labour inspector visiting a workplace, a police "
  "officer verifying an employer, or a licensing officer - needs to establish the legal standing of a person or a company. In the current (manual) process the "
  "activities are as follows.")
table([["Step", "Activity", "Institution", "Typical delay / problem"],
       ["1", "Receive request and identify the subject (ID or passport number; company registration number)", "Requesting officer", "Subject identifiers captured on paper"],
       ["2", "Verify identity, passport validity and residence / work permit (type, expiry, employer it is tied to)", "Home Affairs", "Letter or phone call; days of waiting"],
       ["3", "Verify police clearance: convictions, pending cases, outstanding warrants", "Police", "Separate request; case details may be over-shared"],
       ["4", "Verify company registration, trading licence validity, tax status, directors", "Commerce &amp; Industry", "Registry visited in person"],
       ["5", "Obtain the declared employee list and inspection findings (undeclared workers, open violations)", "Commerce &amp; Industry (labour inspection)", "Inspection records not linked to permit data"],
       ["6", "Cross-check: is every foreign employee on a valid work permit tied to <i>this</i> employer? Are directors cleared?", "Officer (manual)", "Error-prone, rarely done"],
       ["7", "Decide: compliant, needs further review, or non-compliant; take enforcement action", "Officer / institution", "Inconsistent decisions"],
       ["8", "Record the check", "Officer", "No central audit trail"]],
      [1.1, 7.2, 3.6, 4.8])
P("2.2 Stakeholders and their roles", H2)
table([["Stakeholder", "Role in the process", "Data owned / needs"],
       ["Ministry of Home Affairs", "Authority on identity, passports, residence, work and visitor permits.", "Owns persons and permits. Needs to know which employer uses which permit holder."],
       ["Royal Eswatini Police Service", "Authority on criminal records, pending cases and warrants.", "Owns case records. Needs to confirm clearance of employees and directors; must protect case detail."],
       ["Ministry of Commerce, Industry &amp; Trade (incl. labour inspection)", "Registers companies and licences, records tax standing, declared employees and labour violations.", "Owns company registry. Needs permit validity for foreign employees."],
       ["Compliance officers (immigration officer, police officer, labour inspector)", "Primary users: request checks and act on the verdict.", "Fast, unambiguous verdict with reasons; only the data their role permits."],
       ["Companies / employers", "Declare employees, renew licences, hold permits for foreign staff.", "Clear communication of non-compliance reasons (indirect stakeholder)."],
       ["Individuals (citizens and foreign nationals)", "Data subjects: their status determines their right to work and reside.", "Accuracy, privacy, a route to correct records (indirect stakeholder)."],
       ["System administrator / auditor", "Operates the platform; reviews the audit trail.", "Full audit log, health monitoring."]],
      [4.2, 6.3, 6.2])
P("2.3 Problems with the current process", H2)
bullets(["<b>Fragmentation</b> - three authoritative sources, no common interface, no automatic cross-checking.",
         "<b>Latency</b> - verification takes days instead of seconds, which delays hiring and enforcement.",
         "<b>Inconsistency</b> - the same facts are judged differently by different officers.",
         "<b>Weak privacy control</b> - officers receive complete files when a yes/no clearance would suffice.",
         "<b>No accountability</b> - there is no central record of who checked whom and why."])
P("2.4 Data flow diagram of the inter-organizational process", H2)
P("Figure 1 is a level-1 data flow diagram of the automated process. External entities are the compliance officer and the company; the data stores are owned by the "
  "three institutions plus the audit log. Process 4.0 feeds employee identifiers into process 2.0 - this is the cross-institutional check that the manual process rarely performs.")
img("docs/dfd.png", "Figure 1 - Level-1 data flow diagram (DFD) of the inter-organizational compliance process", 17)
P("2.5 Compliance rules derived from the process", H2)
table([["Rule", "Condition", "Outcome"],
       ["R1", "Foreign national with no permit, or only an expired permit", "NON_COMPLIANT"],
       ["R2", "Passport expired", "NON_COMPLIANT"],
       ["R3", "Valid permit that is not a work permit (e.g. visitor) when employment is assessed", "REVIEW (individual) / NON_COMPLIANT (employment)"],
       ["R4", "Police status ADVERSE (conviction or active warrant)", "NON_COMPLIANT"],
       ["R5", "Police status PENDING_CASE", "REVIEW"],
       ["R6", "Company trading licence expired or suspended", "NON_COMPLIANT"],
       ["R7", "Tax status DEFAULTER / PENDING", "NON_COMPLIANT / REVIEW"],
       ["R8", "Open labour violation or undeclared workers found by inspectors", "NON_COMPLIANT"],
       ["R9", "Foreign employee without valid work permit, or permit tied to a different employer", "NON_COMPLIANT"],
       ["R10", "A director fails the individual check (R1-R5)", "Inherits the director's status"],
       ["R11", "A source system is unavailable", "REVIEW (never silently 'compliant')"]],
      [1.5, 10.5, 4.7])
P("The overall verdict is the <i>worst</i> status of all findings (COMPLIANT &lt; REVIEW &lt; NON_COMPLIANT).")
P("2.6 The automated (to-be) process", H2)
P("In the automated process the officer enters one identifier and the integrated system performs steps 2 to 8 of the manual process in seconds. The activities are:")
bullets(["<b>A1 Authenticate and authorise</b> - the gateway identifies the officer and checks that the role may perform this type of check.",
         "<b>A2 Fan out</b> - the gateway calls the relevant ministry services in parallel, each over REST with a service credential.",
         "<b>A3 Domain verdicts</b> - each ministry evaluates its own data and returns a status (permit status, clearance status, company standing).",
         "<b>A4 Cross-check</b> - for a company, employee identifiers from Commerce are sent to Home Affairs, and director identifiers to Home Affairs and Police.",
         "<b>A5 Apply rules</b> - the rules engine converts the statuses into a verdict and findings (rules R1-R11).",
         "<b>A6 Minimise</b> - the response is shaped to the caller's role (police case detail removed for non-police roles).",
         "<b>A7 Audit and respond</b> - the check is logged and the report returned; officers act on the verdict outside the system (renew permit, inspect, prosecute)."])
P("2.7 Main use cases", H2)
table([["Use case", "Actor", "Trigger and main flow", "Alternative flows"],
       ["UC1 Check individual", "Immigration officer, police officer, labour inspector", "Enters ID/passport. System gathers immigration and police status and returns verdict.", "Unknown ID: 404. Police down: verdict REVIEW. Role lacks case detail: status only."],
       ["UC2 Check company", "Labour inspector, immigration officer", "Enters registration number. System checks licence, tax, violations, directors and every declared employee's permit.", "Company not registered: 404. Employee data unavailable: REVIEW."],
       ["UC3 Check employment", "Labour inspector, immigration officer", "Enters person and company. System checks declaration, licence, work permit tied to employer, individual compliance.", "Not declared, wrong employer, expired permit: not permitted with reasons."],
       ["UC4 Maintain records", "Ministry staff", "Issue/revoke permit, register police case, record violation using ministry endpoints.", "Duplicate or invalid input: 409 / 400."],
       ["UC5 Review audit trail", "Administrator", "Requests the audit log and sees who checked whom.", "Other roles: 403."]],
      [3.0, 3.6, 6.1, 4.0])
P("2.8 Information exchanged between institutions", H2)
table([["From", "To", "Information", "Purpose"],
       ["Officer", "Gateway", "ID / passport number or registration number", "Identify the subject"],
       ["Gateway", "Home Affairs", "Person identifier", "Obtain permit and passport validity, work authorisation, authorised employer"],
       ["Gateway", "Police", "Person identifier", "Obtain clearance status (and case detail for authorised roles)"],
       ["Gateway", "Commerce &amp; Industry", "Company registration number", "Obtain licence, tax, violation and employee register"],
       ["Commerce &amp; Industry (via Gateway)", "Home Affairs", "Employee identifiers", "Verify each foreign employee's work permit and employer"],
       ["Gateway", "Officer", "Verdict and findings", "Support the officer's decision"]],
      [3.6, 3.0, 5.2, 4.9])
story.append(PageBreak())

# ------------------------------------------------------------------ 3 design
P("3. System Design", H1)
P("3.1 Functional requirements", H2)
table([["ID", "Requirement", "Priority"],
       ["FR1", "The system shall check the compliance status of an individual by ID or passport number, combining immigration and police data.", "Must"],
       ["FR2", "The system shall check the compliance status of a company by registration number: licence, tax, labour violations, directors and all declared employees.", "Must"],
       ["FR3", "The system shall check whether a named person may lawfully work for a named company (declared, licensed employer, permit tied to that employer).", "Must"],
       ["FR4", "Each ministry shall expose its data through its own REST service and remain the single source of truth.", "Must"],
       ["FR5", "The gateway shall return a verdict (COMPLIANT / REVIEW / NON_COMPLIANT) with a list of human-readable findings.", "Must"],
       ["FR6", "The system shall authenticate callers and authorise each check by role.", "Must"],
       ["FR7", "The system shall record every check in an audit log, viewable by administrators.", "Must"],
       ["FR8", "Ministry services shall support maintenance operations: issue/revoke permits, register police cases, record labour violations.", "Should"],
       ["FR9", "The system shall provide a web client and a documented API collection (Postman).", "Should"],
       ["FR10", "The system shall report the health of each component.", "Should"]],
      [1.4, 13.4, 1.9])
P("3.2 Non-functional requirements", H2)
table([["Attribute", "Requirement", "How the design meets it"],
       ["Security", "Only authenticated, authorised callers; backend services not publicly reachable.", "API key + RBAC at gateway; X-Service-Key between gateway and services; error messages leak no internals."],
       ["Privacy / data minimisation", "Officers see only what they need.", "Police case details returned only to police and admin roles; others receive the clearance status."],
       ["Performance", "A check should complete in about a second.", "Upstream calls issued in parallel (thread pool); 3 s timeout per call."],
       ["Availability / resilience", "One failing ministry must not take down the tool.", "Timeout, retry, circuit breaker; degraded result is REVIEW with an explanation."],
       ["Interoperability", "Heterogeneous ministry systems must integrate easily.", "Stateless REST, JSON, uniform error envelope, versioned URLs (/api/v1)."],
       ["Maintainability", "Law changes should not require redeploying every service.", "Rules isolated in a pure-function rules engine with unit-testable behaviour."],
       ["Auditability", "Every check traceable.", "Append-only audit table (time, officer, role, action, subject, result)."],
       ["Scalability", "Handle growth in checks.", "Stateless gateway and services can be scaled horizontally behind a load balancer."],
       ["Usability", "Non-technical officers can use it.", "Single-page web client with colour-coded verdicts."]],
      [3.0, 5.7, 8.0])
P("3.3 Architecture and component communication", H2)
P("The solution uses a <b>three-tier, service-oriented architecture</b> (Figure 2). The client tier is a browser application or any REST client. The integration tier is an "
  "<b>API gateway / orchestrator</b>. The service tier contains one independently deployable REST service per institution. All communication is synchronous HTTP with JSON "
  "payloads; resources are nouns under a versioned path (for example <font face='Courier'>GET /api/v1/compliance/individuals/{id}</font>), and standard HTTP status codes convey results "
  "(200, 201, 400, 401, 403, 404, 409).")
img("docs/architecture.png", "Figure 2 - Integrated REST architecture (client, integration and ministry service tiers)", 14.5)
P("<b>Why this style?</b> Integrating the databases directly would couple the institutions and violate their legal ownership of the data. A message bus would add "
  "operational complexity unnecessary for a request/response lookup. REST over HTTP is simple, well understood by every ministry's IT staff, works through "
  "firewalls, is testable with Postman, and fits the assignment brief. Because the services are independent, a ministry can replace its internal system without "
  "affecting the others, provided the REST contract is respected.")
P("3.3.1 Service contracts", H3)
table([["Service", "Endpoint", "Purpose"],
       ["Home Affairs :5001", "GET /api/v1/persons/{id}/immigration-status", "Status NOT_REQUIRED / VALID / EXPIRED / NONE, work authorisation, authorised employer, passport validity"],
       ["", "GET /api/v1/persons/{id}/permits; POST /api/v1/permits; DELETE /api/v1/permits/{no}", "List, issue, revoke permits"],
       ["Police :5002", "GET /api/v1/clearance/{id}", "CLEAR / PENDING_CASE / ADVERSE with case list"],
       ["", "POST /api/v1/cases", "Register a case, warrant or conviction"],
       ["Commerce &amp; Industry :5003", "GET /api/v1/companies/{reg}/standing", "Licence status, tax, directors, violations, undeclared workers"],
       ["", "GET /api/v1/companies/{reg}/employees; GET /api/v1/employees/{id}/employers", "Declared employees; employers of a person"],
       ["", "POST /api/v1/companies/{reg}/violations", "Record a labour violation"],
       ["Gateway :5000", "GET /api/v1/compliance/individuals/{id}", "Individual verdict"],
       ["", "GET /api/v1/compliance/companies/{reg}", "Company verdict (includes directors and employees)"],
       ["", "POST /api/v1/compliance/employment-checks", "Person-at-company verdict"],
       ["", "GET /api/v1/audit; GET /api/v1/health", "Audit trail (admin); component health"]],
      [3.4, 7.2, 6.1])
P("3.3.2 Interaction example", H3)
P("Figure 3 shows an employment check. The gateway first obtains the company standing and employee register from Commerce, then calls Home Affairs and Police in parallel, "
  "passes the results to the rules engine, records the audit entry and returns the report.")
img("docs/sequence.png", "Figure 3 - Interaction flow for an employment check", 17)
P("3.4 Design patterns and design decisions", H2)
table([["Pattern / decision", "Where used", "Justification"],
       ["API Gateway", "gateway/app.py", "Single entry point; hides three back-ends; central place for security, orchestration and audit."],
       ["Service orchestration (aggregator)", "check_company, check_employment", "Combines data from several services into one response, with parallel fan-out."],
       ["Application factory (create_app)", "All Flask apps", "Allows several instances in tests with different ports and configuration."],
       ["Circuit breaker, timeout and retry", "gateway/clients.py", "Prevents cascading failures when a ministry is slow or down."],
       ["Strategy / rules as pure functions", "gateway/rules.py", "Compliance logic is isolated, deterministic and easy to unit test or replace."],
       ["Role-based access control (RBAC)", "USERS / PERMISSIONS tables", "Least privilege; different officers see different detail."],
       ["Data minimisation (DTO shaping)", "shape_individual()", "Gateway returns only fields the caller's role needs."],
       ["Database per service", "Each service owns its store", "Respects institutional data ownership; no shared schema."],
       ["Uniform error envelope", "common/security.py", "Clients parse one error format for every service."],
       ["Repository-style audit log", "gateway/audit.py", "Encapsulates persistence of audit events."]],
      [4.4, 4.6, 7.7])
P("3.5 Technology stack and tools", H2)
table([["Concern", "Choice", "Justification"],
       ["Language / framework", "Python 3 + Flask", "Light-weight, quick to learn, ideal for small REST services; allowed by the brief. FastAPI or Spring Boot would be a natural production alternative."],
       ["Inter-service calls", "requests (HTTP/REST + JSON)", "Simple, mature client with timeout support."],
       ["Concurrency", "concurrent.futures.ThreadPoolExecutor", "Parallel I/O-bound upstream calls."],
       ["Audit storage", "SQLite (sqlite3)", "Zero-configuration SQL store; swap for PostgreSQL in production."],
       ["Client", "HTML + JavaScript (fetch API)", "No build tooling; served by the gateway so there are no CORS issues."],
       ["API testing", "Postman collection, unittest", "Manual exploration plus automated regression tests."],
       ["Version control", "Git + GitHub", "Collaboration between the two team members; source and documentation in the repository."],
       ["Diagrams", "Graphviz (DOT)", "Diagrams as code, versioned with the project."],
       ["Documentation", "README.md, this report", ""]],
      [3.6, 4.6, 8.5])
P("3.6 Security design", H2)
P("The demo uses two simple mechanisms. Callers authenticate to the gateway with an <font face='Courier'>X-API-Key</font> that maps to an officer identity and role; the gateway "
  "authenticates to each ministry with an <font face='Courier'>X-Service-Key</font>. In a real deployment these would be replaced by OAuth 2.0 / OpenID Connect tokens "
  "(JWT) for users and mutual TLS between services, all traffic would use HTTPS, and personal identifiers in logs would be protected in line with data-protection law. "
  "Role permissions are summarised below.")
table([["Role", "Individual check", "Company check", "Employment check", "Police case detail", "Audit log"],
       ["Immigration officer", "Yes", "Yes", "Yes", "No (status only)", "No"],
       ["Police officer", "Yes", "No", "No", "Yes", "No"],
       ["Labour inspector", "Yes", "Yes", "Yes", "No (status only)", "No"],
       ["Administrator", "Yes", "Yes", "Yes", "Yes", "Yes"]],
      [3.4, 2.6, 2.6, 2.9, 3.0, 2.2])
P("3.7 Class diagram", H2)
P("Figure 4 shows the domain model underlying the process of Section 2: persons hold permits and are the subject of police cases; companies have a licence, violations and "
  "employees; the gateway uses the rules engine, an audit log and three service clients to produce a compliance report.")
img("docs/classes.png", "Figure 4 - Class diagram of the compliance domain and gateway components", 16.5)
P("3.8 Data model of each service", H2)
P("Each institution owns a private data model; no database is shared. The tables below describe the logical entities held by each service (the demo keeps them in memory, a production system would map them to each ministry's database).")
table([["Service", "Entity", "Key attributes"],
       ["Home Affairs", "Person", "id_number (PK: national ID or passport no.), full_name, nationality, citizen (bool), passport.number, passport.expiry"],
       ["", "Permit", "number (PK), holder (FK Person), type (WORK / RESIDENCE / VISITOR), employer_reg (nullable), issued, expiry, revoked"],
       ["Police", "PoliceCase", "case_no, id_number (subject), offence, state (PENDING / CONVICTED / WARRANT / CLOSED), date"],
       ["Commerce &amp; Industry", "Company", "registration_no (PK), name, sector, directors (list of person IDs), tax_status (CLEAR / PENDING / DEFAULTER), undeclared_workers_found"],
       ["", "TradingLicence", "number, expiry, suspended (one per company; status derived: VALID / EXPIRED / SUSPENDED)"],
       ["", "LabourViolation", "ref, description, opened (many per company)"],
       ["", "Employment", "company registration_no, id_number, role (declared employee register)"],
       ["Gateway", "Audit", "id, timestamp (UTC), officer, role, action, subject, result"]],
      [3.2, 3.2, 10.3])
P("The person identifier is the join key across institutions: a national ID number for citizens and the passport number for foreign nationals. In a real deployment a national identifier would be agreed between the ministries and mapped to each internal key.")
P("3.9 Example request and response", H2)
P("The following real response is produced by the implementation for an immigration officer checking the foreign national whose work permit has expired. Note that the police block contains only the clearance status, because the immigration role is not entitled to case details.")
code("""GET /api/v1/compliance/individuals/CN5566772
X-API-Key: key-immigration

200 OK
{
  "id_number": "CN5566772",
  "status": "NON_COMPLIANT",
  "findings": [ {"level": "NON_COMPLIANT", "message": "Immigration permit has expired"} ],
  "immigration": { "full_name": "Li Wei", "citizen": false, "status": "EXPIRED",
                   "work_authorised": false, "passport_valid": true,
                   "permit": {"number": "WP-0002", "type": "WORK", "employer_reg": "C-2019-001", ...} },
  "police": { "status": "CLEAR" }
}""")
P("A company check returns the findings that justify the verdict, for example for Mbabane Logistics:")
code("""GET /api/v1/compliance/companies/C-2021-077        X-API-Key: key-labour
{ "registration_no": "C-2021-077", "status": "NON_COMPLIANT", "employees_checked": 0,
  "findings": [
    {"level": "REVIEW",        "message": "Tax clearance pending"},
    {"level": "NON_COMPLIANT", "message": "Open labour violation LI-2026-031: Employment of undeclared workers"},
    {"level": "NON_COMPLIANT", "message": "3 undeclared worker(s) found by inspectors"} ],
  "company": { ... } }""")
P("3.10 HTTP status codes and error handling policy", H2)
table([["Code", "Meaning in this system", "Example"],
       ["200 OK", "Check performed; the verdict (including NON_COMPLIANT) is in the body.", "Individual with expired permit - the request succeeded, the person is not compliant."],
       ["201 Created", "A maintenance resource was created.", "POST /api/v1/permits"],
       ["400 Bad Request", "Missing or invalid fields.", "Employment check without company_reg."],
       ["401 Unauthorised", "Missing or invalid API key / service key.", "Call without X-API-Key."],
       ["403 Forbidden", "Valid caller whose role is not permitted.", "Police officer requesting a company check."],
       ["404 Not Found", "Subject unknown to the authoritative service.", "Unknown ID or company registration number."],
       ["409 Conflict", "Duplicate resource.", "Issuing a permit number that already exists."],
       ["500 Internal Error", "Unexpected failure; no stack trace is exposed.", "Programming error."]],
      [3.0, 7.2, 6.5])
P("Important design decision: a <i>non-compliant</i> subject is not an HTTP error. The request succeeded, and the compliance state is a business result in the body. Upstream failures never become 5xx for the officer; they surface as a REVIEW verdict whose finding explains which source was unavailable, so that the officer can retry or escalate.")
P("3.11 Deployment and scalability view", H2)
P("Each component is stateless apart from its data store, so it can be packaged as a container and run on the institution's own infrastructure. The gateway is hosted in a shared government cloud or data centre; the three ministry services remain inside each ministry's network and are reachable from the gateway only through a secured link. Figure 2 therefore also represents the trust boundaries: the client tier is outside, the gateway sits in a demilitarised zone, and the ministry services sit behind it. Horizontal scaling is achieved by running several gateway instances behind a load balancer; the circuit-breaker state is per instance, which is acceptable for this workload. Audit data would move to a central relational database so all gateway instances write to one trail. Monitoring uses the <font face='Courier'>/api/v1/health</font> endpoint, which aggregates the health of every component.")
P("3.12 Alternatives considered", H2)
table([["Alternative", "Why it was not chosen"],
       ["Central shared database containing all ministries' data", "Violates institutional data ownership and legal mandates; creates a single point of failure and a large privacy risk."],
       ["Point-to-point calls from the client to each ministry", "Pushes orchestration, security and rule logic into every client; no central audit; the client must know all three APIs."],
       ["Message broker / event streaming", "Valuable for notifications (permit revoked) but needless complexity for a synchronous lookup; listed as future work."],
       ["SOAP / XML web services", "Heavier tooling and verbosity; the brief asks for a REST-based design."],
       ["GraphQL gateway", "Flexible querying is not needed; fixed compliance reports are easier to secure and audit."],
       ["Spring Boot or Node.js/Express", "Equally valid; Python/Flask chosen for team familiarity and speed of development. Because the contract is REST/JSON, services in different stacks can be mixed."]],
      [6.0, 10.7])
P("3.13 Requirements traceability", H2)
P("The matrix shows how each requirement is satisfied by design elements and implementation, and by which tests it is verified.")
table([["Requirement", "Design element", "Implementation", "Verified by"],
       ["FR1 Individual check", "Gateway orchestration, rules R1-R5", "gateway/app.py check_individual; rules.assess_individual", "test_citizen_compliant, test_expired_permit, test_pending_case_needs_review, test_warrant_and_visitor_permit"],
       ["FR2 Company check", "Cross-institution fan-out, rules R6-R10", "check_company; rules.assess_company", "test_company_* (3 tests)"],
       ["FR3 Employment check", "Rule set for employment", "check_employment; rules.assess_employment", "test_employment_lawful, test_employment_wrong_employer"],
       ["FR4 Independent services", "Database per service", "services/*/app.py", "test_backend_requires_service_key; permit revocation test"],
       ["FR5 Verdict and findings", "Report object", "rules.py", "All verdict tests"],
       ["FR6 AuthN / AuthZ", "RBAC, service key", "USERS, PERMISSIONS, require_service_key", "test_auth_required, test_rbac_company_forbidden_for_police"],
       ["FR7 Audit", "Audit log", "gateway/audit.py", "test_audit_trail_admin_only"],
       ["FR8 Maintenance operations", "Write endpoints per service", "POST/DELETE permits, POST cases, POST violations", "test_permit_revocation_flows_through"],
       ["FR9 Client and collection", "Web UI, Postman", "static/index.html; postman/*.json", "Manual demonstration"],
       ["FR10 Health", "Aggregated health endpoint", "/api/v1/health", "test_health"],
       ["NFR Resilience", "Circuit breaker, REVIEW on failure", "clients.py", "DegradedModeTest"],
       ["NFR Privacy", "Role-based DTO shaping", "shape_individual", "test_police_details_minimised"]],
      [3.0, 4.0, 4.8, 4.9])
P("3.14 Gateway API specification", H2)
table([["Operation", "Request", "Success response", "Errors"],
       ["Check individual", "GET /api/v1/compliance/individuals/{id_number}<br/>Header X-API-Key", "200: id_number, status, findings[], immigration{}, police{status[, cases[]]}", "401, 403, 404 PERSON_NOT_FOUND"],
       ["Check company", "GET /api/v1/compliance/companies/{reg}<br/>Header X-API-Key", "200: registration_no, status, findings[], company{licence, tax_status, violations, ...}, employees_checked", "401, 403, 404 COMPANY_NOT_FOUND"],
       ["Check employment", "POST /api/v1/compliance/employment-checks<br/>Body {id_number, company_reg}", "200: id_number, company_reg, declared_employee, employment_permitted, status, findings[]", "400 VALIDATION_ERROR, 401, 403, 404"],
       ["Audit trail", "GET /api/v1/audit (admin)", "200: array of {timestamp, officer, role, action, subject, result}", "401, 403"],
       ["Health", "GET /api/v1/health", "200: status UP or DEGRADED, components{}", "-"]],
      [2.7, 5.0, 6.0, 3.0])
P("Common conventions: all bodies are JSON (UTF-8); identifiers appear in the URL path for reads and in the JSON body for the employment check; dates are ISO-8601 (YYYY-MM-DD); every error uses the envelope <font face='Courier'>{\"error\": {\"code\": \"...\", \"message\": \"...\"}}</font>; and the API is versioned in the path (/api/v1) so that breaking changes can be introduced as /api/v2 while existing clients continue to work. Finding objects have the shape <font face='Courier'>{\"level\": \"COMPLIANT|REVIEW|NON_COMPLIANT\", \"message\": \"...\"}</font>.")
P("3.15 Design summary", H2)
P("The design separates three concerns. <b>Authority</b> over data stays with each ministry service. <b>Coordination</b> - authentication, orchestration, resilience, minimisation and audit - lives in the gateway. <b>Judgement</b> - how raw statuses become a compliance verdict - lives in a small, replaceable rules engine. This separation is what lets the system satisfy the functional requirements while meeting the security, privacy and resilience requirements that matter most when personal and legal data from several institutions is combined.")
story.append(PageBreak())

# ------------------------------------------------------------------ 4 implementation
P("4. Implementation Details", H1)
P("4.1 Project structure", H2)
code("""legal-status-checker/
  common/security.py          shared auth decorator, error envelope, date helpers
  services/home_affairs/app.py  Home Affairs REST service  (port 5001)
  services/police/app.py        Police REST service         (port 5002)
  services/commerce/app.py      Commerce & Industry service (port 5003)
  gateway/app.py                orchestrating API gateway   (port 5000)
  gateway/rules.py              compliance rules engine
  gateway/clients.py            REST clients with circuit breaker
  gateway/audit.py              SQLite audit log
  gateway/static/index.html     web client
  tests/test_integration.py     19 automated tests
  postman/*.json                Postman collection
  docs/                         diagrams (DOT + PNG)
  run_all.py                    starts all four processes""")
P("4.2 Ministry services", H2)
P("Each ministry service is a self-contained Flask application built by a <font face='Courier'>create_app()</font> factory. Each holds its own in-memory seed data and computes "
  "the <i>domain verdict itself</i>: Home Affairs returns an immigration status (for example VALID, EXPIRED, NONE, or NOT_REQUIRED for citizens) and whether work is authorised; "
  "Police returns CLEAR, PENDING_CASE or ADVERSE; Commerce returns the licence status and standing. The gateway therefore does not need to know how each ministry derives these values. "
  "Dates in the seed data are generated relative to the current day so the demonstration stays valid. All endpoints except <font face='Courier'>/health</font> require the service key.")
P("4.3 Gateway and rules engine", H2)
P("The gateway issues the Home Affairs and Police calls for a person concurrently, then applies <font face='Courier'>rules.assess_individual</font>. For a company it fetches the standing, "
  "the employee list and the directors, then checks every employee against Home Affairs and every director against Home Affairs and Police in parallel, and finally applies "
  "<font face='Courier'>rules.assess_company</font>. This is the key inter-institutional step: a foreign employee whose permit has expired, is not a work permit, or is tied to another employer "
  "makes the <i>company</i> non-compliant. The rules engine is made of pure functions that return a status and a list of findings:")
code("""def worst(*statuses):
    return max(statuses, key=lambda s: RANK[s])

# in assess_company(): the cross-institution check (rule R9)
elif not imm["work_authorised"]:
    add("NON_COMPLIANT", f"Foreign employee {imm['full_name']} has no valid work permit")
elif imm["authorised_employer"] != standing["registration_no"]:
    add("NON_COMPLIANT", "... is permitted to work for another employer")""")
P("4.4 Resilience and privacy", H2)
P("<font face='Courier'>ServiceClient</font> wraps every outbound call with a 3-second timeout, one retry and a circuit breaker that opens for 15 seconds after three consecutive failures. If a ministry "
  "cannot be reached the verdict becomes REVIEW with the finding that the source was unavailable; the system never reports a subject as compliant on missing data. "
  "Police case details are removed from the response unless the caller's role is police or administrator.")
P("4.5 Web client and API collection", H2)
P("The web client (a single HTML file served at <font face='Courier'>/</font>) lets an officer pick a role, enter an ID or registration number and obtain a colour-coded verdict with findings and "
  "the raw JSON. It can also run an employment check and show the audit trail. A Postman collection in <font face='Courier'>postman/</font> exercises the same endpoints with the demo roles.")
P("4.6 Testing", H2)
P("An integration test-suite (<font face='Courier'>python -m unittest discover -s tests -t .</font>) starts all four servers on spare ports and verifies the behaviour end to end. "
  "All 19 tests pass. They cover authentication (401), service-key protection, role-based access (403), data minimisation, every individual and company scenario, "
  "the employment check, propagation of a permit revocation from Home Affairs to the verdict, the audit trail, health reporting and degraded mode when the Police service is shut down.")
table([["Scenario (demo data)", "Expected result", "Reason"],
       ["8001015800081 Thandi Dlamini (citizen)", "COMPLIANT", "Citizen, clear police record"],
       ["EG7788991 Ahmed Hassan", "COMPLIANT", "Valid work permit for Swazi Tech, clear record"],
       ["CN5566772 Li Wei", "NON_COMPLIANT", "Work permit expired"],
       ["8505125800082 Sipho Nkosi", "REVIEW", "Pending fraud case"],
       ["ZM3344553 John Banda", "NON_COMPLIANT", "Visitor permit only; outstanding warrant"],
       ["Company C-2019-001 Swazi Tech", "NON_COMPLIANT", "Employee Li Wei's permit expired"],
       ["Company C-2020-014 Kingdom Traders", "NON_COMPLIANT", "Licence expired"],
       ["Company C-2021-077 Mbabane Logistics", "NON_COMPLIANT", "Open violation, undeclared workers"],
       ["Employment PT9900114 at C-2019-001", "Not permitted", "Not declared; permit tied to C-2020-014"]],
      [6.2, 3.5, 7.0])
P("4.7 Version control and collaboration", H2)
P("The project is kept in a GitHub repository shared by both team members, each with their own GitHub account. Work was divided so that one member owned the ministry services and "
  "the other the gateway, rules engine and client, with changes merged through pull requests. The repository link and each member's profile link are listed on the submission page.")
P("4.8 Limitations and future work", H2)
bullets(["Replace API keys with OAuth 2.0 / JWT and use mutual TLS between services.",
         "Replace in-memory stores with each ministry's real database; add pagination and search endpoints.",
         "Publish an OpenAPI specification and add contract tests for each ministry.",
         "Add asynchronous notifications (for example webhooks when a permit is revoked) and caching of recent checks.",
         "Load rules from configuration so legal changes do not need code changes; add a legal-review workflow for REVIEW cases.",
         "Containerise each service (Docker) and deploy behind a load balancer."])
story.append(PageBreak())

# ------------------------------------------------------------------ 5 conclusion
P("5. Conclusion", H1)
P("The project analysed the multi-institutional process by which the legal status of individuals and companies is verified, identified its stakeholders and information flows, and "
  "showed that the main weaknesses of the manual process are fragmentation, delay, inconsistency and lack of accountability. An integrated REST architecture was designed in which "
  "Home Affairs, the Police and Commerce &amp; Industry keep ownership of their data behind independent services, while an API gateway orchestrates them, applies a transparent "
  "rules engine, enforces role-based access and audits every request.")
P("The implemented demonstration meets the functional requirements: it produces verdicts for individuals, companies and employment relationships, performs the cross-institutional "
  "checks that the manual process rarely does (for example matching foreign employees' permits to their employer), minimises the personal data disclosed, and degrades safely when a "
  "ministry is unavailable. Nineteen automated tests confirm this behaviour. The prototype uses fictitious data and simplified rules and authentication; the future-work list "
  "describes the steps needed for production use. The design shows that meaningful automation of inter-agency legal checks is achievable with simple, standard web technology.")

# ------------------------------------------------------------------ 6 references
P("6. References", H1)
refs = ["Fielding, R. T. (2000). <i>Architectural Styles and the Design of Network-based Software Architectures</i> (Doctoral dissertation). University of California, Irvine.",
        "Richardson, C. (2018). <i>Microservices Patterns</i>. Manning Publications. (API Gateway, Circuit Breaker, Database per Service.)",
        "Newman, S. (2021). <i>Building Microservices</i> (2nd ed.). O'Reilly Media.",
        "Nygard, M. T. (2018). <i>Release It!</i> (2nd ed.). Pragmatic Bookshelf. (Timeouts and circuit breakers.)",
        "Fowler, M. (2002). <i>Patterns of Enterprise Application Architecture</i>. Addison-Wesley.",
        "Hohpe, G., &amp; Woolf, B. (2003). <i>Enterprise Integration Patterns</i>. Addison-Wesley.",
        "Pallets Projects. <i>Flask Documentation</i>. https://flask.palletsprojects.com/",
        "Python Software Foundation. <i>requests</i> and <i>concurrent.futures</i> documentation. https://docs.python.org/3/",
        "Fielding, R., &amp; Reschke, J. (2014). RFC 7231: HTTP/1.1 Semantics and Content. IETF.",
        "Jones, M., Bradley, J., &amp; Sakimura, N. (2015). RFC 7519: JSON Web Token (JWT). IETF.",
        "Postman. <i>Postman Learning Center</i>. https://learning.postman.com/",
        "Graphviz. <i>DOT Language</i>. https://graphviz.org/doc/info/lang.html",
        "Yourdon, E., &amp; DeMarco, T. (1979). <i>Structured Analysis and System Specification</i>. Prentice Hall. (Data flow diagrams.)"]
for i, r in enumerate(refs, 1): P(f"[{i}] {r}", ParagraphStyle("r", parent=B, leftIndent=18, firstLineIndent=-18))

# ------------------------------------------------------------------ appendices
story.append(PageBreak())
P("Appendix A - Demo identifiers and API keys", H1)
table([["API key", "Role"], ["key-immigration", "Immigration officer"], ["key-police", "Police officer"], ["key-labour", "Labour inspector"], ["key-admin", "Administrator"]], [5, 6])
table([["Identifier", "Subject"], ["8001015800081, 8505125800082", "Citizens Thandi Dlamini, Sipho Nkosi"], ["EG7788991, CN5566772, ZM3344553, PT9900114", "Foreign nationals Ahmed Hassan, Li Wei, John Banda, Maria Santos"],
       ["C-2019-001, C-2020-014, C-2021-077, C-2018-005", "Swazi Tech, Kingdom Traders, Mbabane Logistics, Lubombo Farms"]], [8, 8.7])
P("Appendix B - How to run", H1)
code("""git clone """ + GITHUB + """
cd legal-status-checker
python -m venv venv && source venv/bin/activate     (Windows: venv\\Scripts\\activate)
pip install -r requirements.txt
python run_all.py                                   # open http://127.0.0.1:5000
python -m unittest discover -s tests -t .           # run the tests

curl -H "X-API-Key: key-labour" http://127.0.0.1:5000/api/v1/compliance/individuals/CN5566772""")

def footer(c, d):
    c.saveState(); c.setFont("Helvetica", 8); c.setFillColor(colors.grey)
    c.drawString(2*cm, 1.2*cm, "Immigration and Labour Laws Compliance - Legal Status Checker")
    c.drawRightString(A4[0]-2*cm, 1.2*cm, f"Page {d.page}"); c.restoreState()

doc = SimpleDocTemplate("report/Report_Legal_Status_Checker.pdf", pagesize=A4, leftMargin=2*cm, rightMargin=2*cm,
                        topMargin=2*cm, bottomMargin=2*cm, title="Immigration and Labour Laws Compliance - Legal Status Checker",
                        author="; ".join(n for n, _ in TEAM))
doc.build(story, onFirstPage=footer, onLaterPages=footer)
