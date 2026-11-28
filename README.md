# Legal Status Checker – Immigration & Labour Laws Compliance

A REST-based integration of **Home Affairs**, **Police**, and **Commerce & Industry** to check the legal status of individuals and companies.

**Institution:** University of Eswatini  
**Department:** Computer Science  
**Assignment due date:** 4 November 2026

## Team Members

| Full Name | Student Number | GitHub Username |
|---|---:|---|
| Dlamini Thokozani | 142972 | .[@thokozaninkosinaye-cell](https://github.com/thokozaninkosinaye-cell) |
| Mkhonta Sihlanganisiwe | 202203677 | [@mkhontasihlanganisiwe-tech](https://github.com/mkhontasihlanganisiwe-tech) |
| Vilane Wandile Ntokozo | 202401117 | [@Ntokovila](https://github.com/Ntokovila) |
| Magagula Wandile | 202303787 | [@Wandilesandzisomagagula](https://github.com/Wandilesandzisomagagula) |
| Gina Thandolwethu | 202004162 | [@teedogina](https://github.com/teedogina.)|

*Please update the entries marked **Pending** when the outstanding details are confirmed.*

## Project Architecture

```text
Web client / Postman --> Gateway :5000 (auth, RBAC, orchestration, rules, audit)
                           |--> Home Affairs :5001   immigration status, permits
                           |--> Police :5002         clearance, cases
                           '--> Commerce & Ind. :5003 company standing, employees, violations
```

Architecture and design diagrams (DOT and PNG) are in `docs/`. The project report is available at `docs/Report_Legal_Status_Checker.pdf`.

## Requirements

- Python 3
- Dependencies listed in `requirements.txt`

## Installation and Running the Project

Create and activate a virtual environment, then install the dependencies:

```bash
python -m venv venv

# macOS / Linux
source venv/bin/activate

# Windows
venv\Scripts\activate

pip install -r requirements.txt
```

Start all services:

```bash
python run_all.py
```

Open the application at `http://127.0.0.1:5000`.

Run the integration tests:

```bash
python -m unittest discover -s tests -t .
```

Alternatively, run each service separately:

```bash
python -m services.home_affairs.app
python -m services.police.app
python -m services.commerce.app
python -m gateway.app
```

The individual services use ports `5001`, `5002`, `5003`, and `5000` for the gateway, respectively.

## Demo API Keys

The demonstration API keys are sent in the `X-API-Key` request header:

- `key-immigration`
- `key-police`
- `key-labour`
- `key-admin`

These are demonstration credentials only. Do not use real or production credentials in this project repository.

## Example API Requests

Check an individual's compliance status:

```bash
curl -H "X-API-Key: key-labour" \
  http://127.0.0.1:5000/api/v1/compliance/individuals/CN5566772
```

Check a company's compliance status:

```bash
curl -H "X-API-Key: key-labour" \
  http://127.0.0.1:5000/api/v1/compliance/companies/C-2019-001
```

Run an employment check:

```bash
curl -X POST \
  -H "X-API-Key: key-labour" \
  -H "Content-Type: application/json" \
  -d '{"id_number":"PT9900114","company_reg":"C-2019-001"}' \
  http://127.0.0.1:5000/api/v1/compliance/employment-checks
```

The Postman collection is located at `postman/legal-status-checker.postman_collection.json` and can be imported into Postman or Insomnia.

## Demonstration Data

| ID | Subject | Verdict |
|---|---|---|
| 8001015800081 | Thandinkosi Dlamini (citizen) | COMPLIANT |
| EG7788991 | Ahmed Hassan, valid work permit | COMPLIANT |
| CN5566772 | Li Wei, expired work permit | NON_COMPLIANT |
| 8505125800082 | Sipho Nkosi, pending case | REVIEW |
| ZM3344553 | John Banda, visitor permit + warrant | NON_COMPLIANT |
| C-2019-001 | Swazi Tech (employee with expired permit) | NON_COMPLIANT |
| C-2020-014 | Kingdom Traders (expired licence) | NON_COMPLIANT |
| C-2021-077 | Mbabane Logistics (labour violation) | NON_COMPLIANT |

**Note:** All demonstration data is fictitious. The rules are a simplified model and should not be treated as an exact statement of Eswatini law.

## Repository Contents

- `gateway/` – API gateway, authentication, access control, orchestration, rules, and audit functions.
- `services/` – Home Affairs, Police, and Commerce & Industry services.
- `common/` – shared project functionality, including security.
- `tests/` – integration tests.
- `postman/` – API testing collection.
- `docs/` – architecture and design diagrams and the project report.
- `slides/` – presentation file and its build script.
- `report/` – report-generation script and PDF report.
- `run_all.py` – starts the project services.
- `requirements.txt` – Python dependencies.

## Disclaimer

This project is an academic demonstration. It does not connect to official government systems, and its sample records and compliance rules are for demonstration purposes only.
