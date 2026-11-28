# Legal Status Checker – Immigration & Labour Laws Compliance

A REST-based integration of **Home Affairs**, **Police**, and **Commerce & Industry** to check the legal status of individuals and companies.

**Institution:** University of Eswatini  
**Department:** Computer Science  
**Assignment due date:** 4 November 2026

## Team Members

| Full Name | Student Number | GitHub Username |
|---|---:|---|
| Dlamini Thokozani Nkosinaye | 142972 | .[@thokozaninkosinaye-cell](https://github.com/thokozaninkosinaye-cell) |
| Mkhonta Sihlanganisiwe | 202203677 | [@mkhontasihlanganisiwe-tech](https://github.com/mkhontasihlanganisiwe-tech) |
| Vilane Wandile Ntokozo | 202401117 | [@Ntokovila](https://github.com/Ntokovila) |
| Magagula Wandile | 202303787 | [@Wandilesandzisomagagula](https://github.com/Wandilesandzisomagagula) |
| Gina Thandolwethu | 202004162 | [@teedogina](https://github.com/teedogina.)|

*Please update the entries marked **Pending** when the outstanding details are confirmed.*

## Architecture
```
Web client / Postman --> Gateway :5000 (auth, RBAC, orchestration, rules, audit)
                           |--> Home Affairs :5001   immigration status, permits
                           |--> Police :5002         clearance, cases
                           '--> Commerce & Ind. :5003 company standing, employees, violations
```
Diagrams (DOT + PNG) are in `docs/`; the full report is `docs/Report_Legal_Status_Checker.pdf`.

## Run
```bash
python -m venv venv && source venv/bin/activate      # Windows: venv\Scripts\activate
pip install -r requirements.txt
python run_all.py                                    # open http://127.0.0.1:5000
python -m unittest discover -s tests -t .            # 19 tests
```
Or run each service separately: `python -m services.home_affairs.app`, `python -m services.police.app`,
`python -m services.commerce.app`, `python -m gateway.app` (ports 5001, 5002, 5003, 5000).

## Accounts: sign up and log in
Open http://127.0.0.1:5000 - the first screen is **Log in / Sign up**. Create an account (username, password, ministry),
and you are signed in immediately; next time just log in with the same username and password.
- `POST /api/v1/auth/register` and `POST /api/v1/auth/login` return the same short-lived bearer token as the API-key route.
- Passwords are stored only as salted hashes (`data/users.db`). Sign-up can create Police, Immigration or Labour accounts, never Administrator.
- Set `ALLOW_SIGNUP=0` to close self-registration. The demo API keys remain available under "Use a demo API key instead".

## API keys (demo)
`key-immigration`, `key-police`, `key-labour`, `key-admin` sent as header `X-API-Key`.

## Try it
```bash
curl -H "X-API-Key: key-labour" http://127.0.0.1:5000/api/v1/compliance/individuals/CN5566772
curl -H "X-API-Key: key-labour" http://127.0.0.1:5000/api/v1/compliance/companies/C-2019-001
curl -X POST -H "X-API-Key: key-labour" -H "Content-Type: application/json" \
     -d '{"id_number":"PT9900114","company_reg":"C-2019-001"}' \
     http://127.0.0.1:5000/api/v1/compliance/employment-checks
```
Import `postman/legal-status-checker.postman_collection.json` into Postman or Insomnia.

## Demo data
| ID | Subject | Verdict |
|----|---------|---------|
| 8001015800081 | Thandi Dlamini (citizen) | COMPLIANT |
| EG7788991 | Ahmed Hassan, valid work permit | COMPLIANT |
| CN5566772 | Li Wei, expired work permit | NON_COMPLIANT |
| 8505125800082 | Sipho Nkosi, pending case | REVIEW |
| ZM3344553 | John Banda, visitor permit + warrant | NON_COMPLIANT |
| C-2019-001 | Swazi Tech (employee with expired permit) | NON_COMPLIANT |
| C-2020-014 | Kingdom Traders (expired licence) | NON_COMPLIANT |
| C-2021-077 | Mbabane Logistics (labour violation) | NON_COMPLIANT |

All data is fictitious. Rules are a simplified model, not the exact law of Eswatini.

## Push to GitHub
```bash
git init && git add . && git commit -m "Legal Status Checker"
git branch -M main
git remote add origin https://github.com/<you>/legal-status-checker.git
git push -u origin main        # then add your partner as a collaborator
```
