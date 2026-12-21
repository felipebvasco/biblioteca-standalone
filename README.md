# Hub dos Livros

_Repository: `biblioteca-reassembled`._

A multi-tenant library management system for private libraries in Brazil, built to comply with the
**LGPD** and Brazilian data standards.

> 🚧 **Status:** Phases 1 (foundation) and 2 (library operations) are complete. Phase 3
> (management) is in review: **dashboard and reports**, the **audit log viewer**, the **LGPD
> panel** and **per-library branding** are done, each in its own pull request.

## Features

- Independent libraries sharing one platform, each with its own staff, collection and members
- Roles: platform admin, library owner, manager, worker and member; members aged 15–17 join with
  guardian data and staff approval
- LGPD: versioned Terms of Use and Privacy Policy with consent records, audit log (1-year
  retention), soft delete, "Meu perfil" with data download (JSON/PDF) and account deletion
- Catalog of books and magazines (title → issues → copies), automatic ISBN lookup, covers,
  genres, registration numbers (tombo)
- Loans requested in the app and picked up at the counter, renewals, waiting lines, fines
  (simulated online payment), member blocks, email notices, digital library card with QR code
- Per-library loan rules and rule profiles, opening hours, national holidays and special days
- **Painel** (owners and managers): loans, fine revenue, new members and most borrowed items
  per period, with charts and PDF/Excel export; CSV/PDF export of the Empréstimos page
- **Auditoria**: the library's audit log for owners and managers (filters, readable details, IP;
  viewing it is recorded too) and a platform audit log for the platform admin, without members' data
- **LGPD panel** (owners and managers): members' data requests (all art. 18 rights, 15-day
  countdown, email at every change), the library's own versioned privacy policy (accepted when
  joining and at each new version) and its data protection officer
- **Identidade visual** (owners and managers): each library's display name, logo and primary
  color (shades generated, always readable in light and dark mode), applied to the app while it is
  the active context, the digital card, PDFs and emails
- Interface in Português (pt-BR) and English, light and dark themes

See [docs/requirements.md](docs/requirements.md) for the full requirements and roadmap.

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

Create a platform admin (manages libraries at http://localhost:5173/platform/libraries and has
Django admin access):

```bash
docker compose exec backend python manage.py createsuperuser
```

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
docker compose exec backend python manage.py end_guardianships  # delete guardian data of members who turned 18 (run daily in production)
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
```

## Contributing

- `main` is protected: open a pull request from a branch such as `feat/...` or `fix/...`.
- Commit messages follow [Conventional Commits](https://www.conventionalcommits.org/).
- CI must pass before merging: "Backend (lint + tests)" and "Frontend (lint + typecheck + tests +
  build)".
