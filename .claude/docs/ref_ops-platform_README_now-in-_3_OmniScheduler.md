# Ops platform: sales leads, production residues, LP planner, dashboard

FastAPI + PostgreSQL + Keycloak (login) + Casbin (permissions). Excel is the data-entry interface for now.

| Module | What it does |
|---|---|
| Sales leads | Each salesperson keeps their own leads. Download a template, fill it in, import it. Managers export one workbook with a sheet per salesperson. |
| Residues | Production operators log residue/recyclable material per batch (type, qty, % recoverable, status) via Excel. Stored recoverable residue feeds the LP. |
| LP planner | **Standalone**: catalogue and stock only. **Integrated**: demand from the sales pipeline, supply boosted by recoverable residue. |
| Dashboard | `/`: pipeline, residue and LP results in one page, scoped to the user's role. |

## Run

```bash
docker compose up --build        # Postgres, Keycloak :8180, app :8000
```
Open http://localhost:8000 and sign in (all demo passwords `ChangeMe!1`, change before any real use):
`asha.sales`, `ravi.sales` (sales_rep) · `kiran.prod` (production_operator) · `meera.manager` (manager) · `admin.user` (admin).
Keycloak admin console: http://localhost:8180 (`admin` / `admin_dev_password`). Override secrets via `.env` (`DB_PASSWORD`, `KEYCLOAK_ADMIN_PASSWORD`).

No Docker / no Keycloak (development only):
```bash
python -m venv .venv && .venv/Scripts/pip install -r backend/requirements.txt
cd backend && AUTH_DISABLED=true SEED_DEMO=true ../.venv/Scripts/python -m uvicorn app.main:app --port 8000
```
`AUTH_DISABLED` trusts `X-Dev-User` / `X-Dev-Roles` headers. Never set it in production. Tests: `cd backend && ../.venv/Scripts/python -m pytest`.

## Permissions (Casbin)
Roles are Keycloak realm roles; rules live in [backend/casbin/policy.csv](backend/casbin/policy.csv).
`read_all` means "see everyone's rows". Without it a user only sees their own leads/residues, and the API forbids editing others'.

| | leads | residues | catalogue | LP | dashboard |
|---|---|---|---|---|---|
| sales_rep | own | – | read | – | own leads only |
| production_operator | – | own | read | – | own residues only |
| manager | all | all | edit | run | everything |
| admin | all | all | all | all | everything |

## Excel workflow
- `GET /api/excel/leads/template | export`, `POST /api/excel/leads/import`
- `GET /api/excel/residues/template | export`, `POST /api/excel/residues/import`
- `GET /api/excel/catalog/export`, `POST /api/excel/catalog/import` (Materials, Products, BOM sheets: managers/admin)

Rows with an `id` update that record; rows without create one. Imports are all-or-nothing: any invalid row rejects the file and the error lists row numbers. A rep's imported leads are always assigned to themselves; a residue import always records the logged-in operator. Examples are in [samples/](samples/).

## LP model ([backend/app/lp.py](backend/app/lp.py))
Maximise `Σ price·x − Σ cost·buy` s.t. `Σ bom·x − buy ≤ stock (+ recovered residue)` per material, plant hours ≤ capacity, `x ≤ demand cap`, `buy ≤ max_purchase`.
- **Standalone** `POST /api/lp/standalone`: demand cap is `product.max_demand` (if set).
- **Integrated** `POST /api/lp/integrated`: demand cap = Σ `expected_qty × stage probability` over leads; recovered residue = `qty × recoverable% × efficiency` of *stored* entries mapped to a material. Also reports the profit without residue (`residue_uplift`), shadow prices per material, and committed (won) quantity vs plan.
- Stage probabilities are in `models.STAGE_PROBABILITY`; adjust to your sales history.

## Assumptions to confirm
- The supplied zip (school timetable + meal planner) has no manufacturing, sales or residue domain, so the catalogue (`app/seed.py`: healthy-snack products, materials, BOM) is **demo data**. Replace it through the catalogue Excel import.
- A residue's material must be named in the sheet for the LP to reuse it; unmapped residue is only reported.
- Residue reuse is modelled as a recovered input of the same material. Turning residue into a different "mixed" product (e.g. a new recipe made from offcuts) would need extra BOM rows.
