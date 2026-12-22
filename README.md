# Hub dos Livros — self-hosted edition

_Repository: `biblioteca-standalone`._

Library management for **one library in Brazil**, built to comply with the **LGPD** and Brazilian data
standards. It is **not a SaaS**: the library downloads it, hosts it on its own server, configures everything in the
app and uses it only for itself. Derived from the multi-tenant
[Hub dos Livros](https://github.com/felipebvasco/biblioteca-reassembled).

> 🚧 **Status:** being adapted from the multi-tenant edition. The roadmap is in
> [docs/requirements.md §10](docs/requirements.md#10-roadmap); each step is documented in [docs/changes/](docs/changes/).
> The code serves a single library (step 2); until the setup wizard (step 4) the library and its first owner are
> created from the command line (below). Study project.

## Features

- **One installation = one library**: roles owner, manager, worker and member
- **Setup wizard** on first access and an **Administração** panel for the owner: library data, email server
  (SMTP), outside integrations, sign-up mode (open or desk only), public catalog, legal documents, staff
- LGPD: the library's own versioned Terms of Use and Privacy Policy with consent records, audit log (1-year
  retention), soft delete, "Meu perfil" with data download (JSON/PDF) and account deletion, LGPD panel for data
  requests and the DPO
- Catalog of books and magazines (title → issues → copies), automatic ISBN lookup, covers, genres, registration
  numbers (tombo); public catalog that can be turned off
- Loans requested in the app and picked up at the counter, renewals, waiting lines, fines (simulated online
  payment), member blocks, email notices, digital library card with QR code; members aged 15–17 with guardian data
  and staff approval
- Loan rules and rule profiles, opening hours, national holidays and special days
- **Painel** (dashboard and reports with PDF/Excel export), **Auditoria** (audit log viewer), **Identidade visual**
  (display name, logo and primary color across the whole app, header and browser tab, card, PDFs and emails)
- Interface in Português (pt-BR) and English, light and dark themes
- Built for a large library: load-tested with 50,000 members, 200,000 copies and 1,000,000 loans. A 2-vCPU server
  holds about 150 simultaneous users (every target met at 100; at 150 all but the Membros page); details in
  [docs/changes/003](docs/changes/003-scalability.md). Which server to pick for each library size:
  [requirements §8.3](docs/requirements.md#83-server-sizing-by-library-size)
- Self-hosted deployment with automatic HTTPS, backups and upgrades

See [docs/requirements.md](docs/requirements.md) for the full requirements.

## Tech stack

Django + Django REST Framework · React + TypeScript (Vite) · Mantine · PostgreSQL · Docker Compose

## Running locally

Requirements: Docker with the Compose plugin.

```bash
cp .env.example .env        # first time only; adjust values if you like
docker compose up --build
```

| Service | URL |
|---|---|
| Frontend (React) | http://localhost:5173 |
| API (Django) | http://localhost:8000/api/ |
| Health check | http://localhost:8000/api/health/ |
| Mailpit (emails sent by the app) | http://localhost:8025 |
| Django admin | http://localhost:8000/admin/ |

During development no email really leaves your machine: confirmation and password-reset emails
appear in Mailpit, so any made-up address works.

Until the setup wizard exists (roadmap step 4), create the library and its first owner from the command line
(each installation serves exactly one library):

```bash
docker compose exec backend python manage.py init_library --name "Biblioteca Central" \
  --cnpj 11222333000181 --phone 1133334444 --email contato@central.example --cep 01310100 \
  --street "Avenida Paulista" --number 1000 --neighborhood "Bela Vista" --city "São Paulo" --state SP
docker compose exec backend python manage.py create_owner --cpf 52998224725 \
  --name "Maria da Silva" --email maria@example.com
```

Migrations run when the backend starts. `create_owner` prints a link to set the password (the email also arrives in Mailpit). It is also the way back in
if every owner loses access: it promotes an existing account or invites a new one. Django admin is for development
only: `docker compose exec backend python manage.py createsuperuser`.

CPFs are validated with their check digits. For testing, use generated numbers such as
`529.982.247-25` or `111.444.777-35`, or any online CPF generator.

Useful commands:

```bash
docker compose exec backend pytest                         # backend tests
docker compose exec backend ruff check .                   # backend lint
docker compose exec backend python manage.py makemigrations
docker compose exec frontend npm test                      # frontend tests
docker compose exec frontend npm run lint
docker compose exec backend python manage.py axes_reset   # clear login lockouts
docker compose exec backend python manage.py prune_audit_log  # delete audit events older than 1 year (run daily in production)
docker compose exec backend python manage.py end_guardianships  # delete guardian data of members who turned 18 and start pending memberships of people now 18 (daily)
docker compose exec backend python manage.py anonymize_deleted_accounts  # anonymize accounts deleted more than 30 days ago (daily)
docker compose exec backend python manage.py init_library --help  # create the library (once; until the setup wizard)
docker compose exec backend python manage.py create_owner --cpf <CPF>  # make someone an owner (recovery when every owner lost access)
docker compose exec backend python manage.py seed_demo --covers  # demo library with real titles and an account per role (development only; see docs/changes/004 and 006)
docker compose exec backend python manage.py seed_mass     # "large library" test data (never on a library in use; --remove deletes it)
docker compose exec backend python manage.py rebuild_member_totals  # recount the Membros totals after loading data outside the app
# (the scheduler service runs the daily jobs automatically)
docker compose down                                        # stop (add -v to also wipe the database)
```

After backend dependencies change (`requirements.txt`), rebuild the image:
`docker compose up -d --build backend scheduler`.

After frontend dependencies change (`package.json`), rebuild with fresh `node_modules`:

```bash
docker compose up -d --build --renew-anon-volumes frontend
```

Translations: backend texts are in English in the code and translated in
`backend/locale/pt_BR/LC_MESSAGES/django.po`; after adding texts run
`docker compose exec backend python manage.py makemessages -l pt_BR --no-obsolete --ignore=conftest.py`,
translate the new entries, and restart the backend (it compiles them on start).
Frontend texts live in `frontend/src/locales/*.json`.

## Project structure

```
backend/    Django + Django REST Framework API
  config/   settings and root URLs
  apps/     Django apps: accounts, libraries, legal, audit, catalog, loans, fines,
            notifications, reports (dashboard and exports), privacy (LGPD panel),
            core (shared helpers)
frontend/   React + TypeScript (Vite) app with Mantine and i18n (pt-BR / en)
docs/       requirements and design documents
loadtest/   Locust scenarios and how to run the load test (loadtest/README.md)
```

## Contributing

- `main` is protected: open a pull request from a branch such as `feat/...` or `fix/...`.
- Commit messages follow [Conventional Commits](https://www.conventionalcommits.org/).
- Every pull request has its documentation file in `docs/changes/` (with unit and load test results and a
  neutral reviewer's verdict), as described in [docs/requirements.md §9](docs/requirements.md#9-development-workflow).
- CI must pass before merging: "Backend (lint + tests)" and "Frontend (lint + typecheck + tests +
  build)".
