# 002 — Single library

Roadmap step 2 ([requirements §10](../requirements.md#10-roadmap)).

## Asked

Turn the copied multi-tenant code into one library per installation: remove the platform admin, the library list,
joining/leaving and the library switcher; the library becomes a singleton; sign-up = membership; owners take over
the legal documents; one card per member; audit visibility for owners and managers. The rules are in requirements
§2.1.1, §3.1–§3.3, §4–§7.

## Done

### Backend

- **The library is a singleton.** `Library` gains a `singleton` field (always true, unique, with a check
  constraint), so the database itself refuses a second row; `Library.get_solo()` returns it and raises
  `LibraryNotConfigured` before the setup. `is_active` (suspension by the platform) is gone. A data migration stops
  with a clear message if an existing database holds more than one library.
- **All library foreign keys stay.** Copies, loans, fines, staff roles, audit events… still point to the library.
  This keeps every carried-over rule and its tests unchanged and costs one indexed column; the alternative (dropping
  the column from about thirty tables) would rewrite most of the code for no gain.
- **API without library ids**: `/api/libraries/<id>/...` became `/api/library/...` (catalog, loans, fines, members,
  staff, schedule, branding, reports, audit, privacy). The member's card is `/api/card/`, `/api/card/qr.svg`,
  `/api/card/pdf/`. Every scoped view gets the library from `LibraryScopedMixin` (the singleton; 404 before setup).
- **Removed**: platform views and URLs (`/api/platform/...`), the library list and search, join/leave, the
  platform-admin flag and permission, the library's own privacy policy (models, acceptance and its checks on
  borrowing), and the audit actions that only existed for them.
- **Membership**:
  - `GET /api/library/` is public: name, address, contact, look and the reader's `membership` status
    (`anonymous`, `member`, `pending`, `rejected`, `none`).
  - Sign-up creates the membership in the same transaction (adults: member at once, with a card; ages 15–17: a
    request for staff approval). Before setup the sign-up answers 503 `not_configured`.
  - `POST /api/library/membership/` starts a membership for accounts without one (staff-only accounts, a minor asking
    again after a refusal). It applies the sign-up rules: the profile must be complete (birth date, phone, address;
    otherwise `profile_incomplete`), ages 15–17 need their guardian's data on file (`guardian_required`) and get a
    request for staff approval, one at a time (`request_pending`); members get `already_member`. Recorded as
    *Member joined* or *Membership requested*, with the person as the actor. Step 5 closes it in desk-only mode.
  - The daily `end_guardianships` job also starts the membership of people who turned 18 while their request was
    waiting (audit: "Automatic").
  - Ending a membership = deleting the account in Meu perfil (the existing blockers apply: items on loan, fines
    unpaid or awaiting confirmation, a staff role). Logging in within 30 days cancels the deletion and the
    membership and the same card come back; anonymization after 30 days revokes the card. Requesting and cancelling
    the deletion are recorded.
  - Membership events in the audit log: sign-up (*Registered* plus *Member joined* or *Membership requested*),
    `POST /api/library/membership/`, staff approval or refusal, a request approved because the person turned 18,
    account deletion and its cancellation, anonymization.
  - `GET /api/library/` must stay public when step 5 lets owners close the catalog: the login page needs it.
- **`/api/auth/me/`** returns `staff_role` (role and the badge counts, or null) and `membership` instead of the lists
  of libraries.
- **Owners** (`IsOwner`):
  - `GET/PATCH /api/library/registration/`: name, CNPJ, address and contact, recorded in the audit log with what
    changed.
  - `GET/POST /api/library/legal/`: the version history of the Terms and the Privacy Policy and publishing a new
    version (same accept-or-logout flow as before). The draft texts now name the library as the controller, with
    placeholders the owner fills in (name, legal name, CNPJ, address, where the server is hosted, DPO name, email and
    phone, the city of jurisdiction in the Terms).
  - Editing the DPO; managers see it read-only (`can_edit` in `GET /api/library/privacy/manage/dpo/`, which also
    returns how many members accepted the privacy policy in force).
- **Audit log**: owners also see two new categories, including events with no library:
  - *Accounts and security*: logins, failed logins and lockouts, password and email changes, Meu perfil changes,
    terms accepted, card photos added, data downloads, account deletion, its cancellation and anonymization.
  - *Administração*: the library's registration data changed or created, and (from step 4) the setup and the
    Administração settings.

  Managers see every other category. Legal documents published and DPO changes are in *Personal data and privacy*,
  which managers see (requirements §7.2: they handle the data requests).
  New readable details: the CPF typed at a failed login, the documents accepted, "Done on the server" for commands.
- **Data requests (LGPD)**: anyone logged in may make one (the DPO is public); requests are created under a row lock
  on the person, so two quick clicks cannot open two.
- A Django superuser (development only) gets no role in the app: no staff role, no membership.
- The message for people who are not members trying to borrow now says "Torne-se membro…" instead of "Entre nesta
  biblioteca…".
- **Interim commands until the setup wizard (step 4)**: `manage.py init_library` (creates the library, only once) and
  `manage.py create_owner --cpf ... [--name --email]` (promotes an account or invites a new one, prints a link to set
  the password, recorded in the audit log). `create_owner` stays after step 4 as the recovery path when every owner
  loses access (requirements §3.2).
- Translations (`django.po`) updated; no fuzzy entries.

### Frontend

- API helpers no longer take a library id; routes are `/catalog`, `/catalog/:id`, `/magazines/:id`, `/library`,
  `/library/privacy`, `/loans`, `/card` and, for staff, `/staff/...` (`/staff/team`, `/staff/library-data`,
  `/staff/legal` for owners).
- `LibraryProvider` loads `GET /api/library/` once for the whole app, public pages included, so the library's name,
  color and logo appear everywhere, **the login screen included**. It reloads on login/logout, when the membership
  changes and after the look or the registration data is saved.
- **Views instead of library contexts**: *Área da equipe* (staff role) and *Minha área de membro*; the header switcher only
  appears for staff who are also members. People waiting for approval, or refused, have a third view (*Minha
  conta*) with the catalog, the library page and their data requests.
- New owner pages: **Dados da biblioteca** (registration data) and **Documentos legais** (adapted from the platform
  page). Managers see the DPO read-only and the policy acceptance count.
- **Tornar-se membro** banner/button for accounts without a membership (replaces "join library"); one card on
  Carteirinha; My loans and the catalog lost their per-library blocks and filters.
- Removed: platform pages, the library list, leaving a library, the library policy prompt and tab.
- Texts updated in `pt-BR.json` and `en.json` (every literal key checked in both languages).

### Docs

- README: status, local setup with `init_library` and `create_owner` (Django admin only for development), the daily
  and recovery commands.
- Requirements, after the neutral review: §3.1 (a development superuser has no role in the app), §7.2 (what managers
  and owners see in the audit log; the leftover "library policies" phrase), §7.3 (during the 30-day window of a
  deletion, logging in cancels it, so the person writes to the DPO by email), §10 step 5 (desk registration and its
  details, desk-only mode closing self-service membership, `GET /api/library/` staying public).

### Deliberately left out

- **Desk registration** (a worker registering a member in person) was never implemented in the multi-tenant edition;
  it is part of step 5 with the sign-up modes.
- **Load test**: from step 3 on (requirements §9). Step 3 measures everything carried over, this step included.
- The setup wizard and the Administração panel are step 4; until then the commands above stand in for them.

## How to test

```bash
docker compose up -d          # migrations run when the backend starts
docker compose exec backend python manage.py init_library --name "Biblioteca Central" \
  --cnpj 11222333000181 --phone 1133334444 --email contato@central.example --cep 01310100 \
  --street "Avenida Paulista" --number 1000 --neighborhood "Bela Vista" --city "São Paulo" --state SP
docker compose exec backend python manage.py create_owner --cpf 52998224725 \
  --name "Dona Teste" --email dona@example.com
```

1. Open the printed link, set a password, log in with the CPF and accept the two documents.
2. The menu shows the staff pages plus *Equipe* (the team page), *Dados da biblioteca* and *Documentos legais*; there is no library
   list or switcher. Change the name in *Dados da biblioteca*: the header follows.
3. *Configurações › Identidade visual*: pick a color and log out; the login screen shows the library's look.
4. Sign up as an adult with another valid CPF (e.g. `111.444.777-35`): the account is a member at once and has a
   card. A person aged 15–17 sees "Aguardando aprovação" until staff approve the request in *Aprovações*.
5. As a manager (add one in *Equipe*): *LGPD › Encarregado* is read-only; *Auditoria* has no *Contas e segurança* or
   *Administração* categories, which the owner sees; publishing a document or changing the DPO (as the owner) shows
   up for the manager under *Dados pessoais e privacidade*.
6. Before `init_library`, `GET /api/library/` answers 404 and sign-up answers 503.

## Unit tests

- Backend: **423 passed** (`docker compose exec backend pytest -q`); the copied suite had 436. Deleted with the
  features they tested: `test_platform.py` (the platform admin: library list, creation, suspension, platform legal
  documents and audit) and the tests of joining, leaving, the library list and the library's own privacy policy.
  New or rewritten:
  - the singleton constraint; the data migration refusing a database with more than one library;
  - the multi-tenant routes (`/api/platform/...`, `/api/libraries/...`, `/api/cards/<id>/`, the library policy)
    answering 404; a Django superuser has no role in the app;
  - the public library page; "not set up" answers (404/503); sign-up with a library and no owner yet (the
    `init_library` state) creating the membership (adult, with card) or the request (15–17);
  - `POST /api/library/membership/`: incomplete profile, guardian missing, request already pending, already a
    member, recorded in the audit log; staff who are also members; no leave route;
  - minors waiting for approval or refused cannot borrow or reserve (the catalog stays open);
  - account deletion ending the membership, logging in bringing back the membership and the same card, the terms
    still enforced (`consent_required`) until accepted; anonymization revoking the card;
  - registration data (owner only, audited), `create_owner`, `init_library`; owner-published legal documents and data
    requests before accepting them; minors turning 18 while waiting (daily job);
  - audit categories: managers see legal publications and DPO changes but not *Administração* or account events;
  - query counts (below).

  Tests that used "leave the library" now delete the account and check the same blockers.
- Frontend: **156 passed** (`docker compose exec frontend npm test`). Typecheck, lint and
  build clean. Deleted: the library list, the platform pages, leaving, several libraries on Carteirinha, My loans
  and the catalog, the library policy prompt. New or rewritten: views and menus per role, the view switcher
  (*Área da equipe* / *Minha área de membro*), route guards for `/staff/...`, *Dados da biblioteca*, *Documentos
  legais* (owners only), the library look on the login page, *Tornar-se membro* (staff-only account, minor asking
  again after a refusal), the single card (blocked, and none yet), the read-only DPO for managers.
- `ruff check`, `ruff format --check`, `makemigrations --check` and `manage.py check` clean. CI on the pull request: both
  required checks passed on `2efa864` ([run](https://github.com/felipebvasco/biblioteca-standalone/actions/runs/50875916608)).

## Mass and load tests

Not in this step (requirements §9: load tests start at step 3, which measures everything carried over, this step
included). Query-count tests added now: `GET /api/library/` takes at most 2 queries anonymous and 4 for a logged-in
member, whatever the number of members; a scoped view (the catalog) looks the library up once per request.

## Neutral review

A fresh agent read only the documentation (requirements, README, the change index, 001 and this file) with the
owner's original request. **Verdict: APPROVED WITH CHANGES.** It found nothing multi-tenant left behind and no role
doing what it should not. Its 14 findings and what was done:

1. *Rules of `POST /api/library/membership/`* — documented (profile, guardian, one request at a time) and tested;
   desk-only mode added to step 5.
2. *Deletion and the membership* — documented and tested: the membership and the same card come back when a deletion
   is cancelled, anonymization revokes the card; blocker worded "unpaid or awaiting confirmation".
3. *Membership events in the audit log* — listed above and tested (sign-up, `POST membership`, deletion, cancellation).
4. *Audit categories vs §7.2* — legal documents published and DPO changes moved from *Administração* to *Personal
   data and privacy*, so managers see them (code and test); each owner-only category is listed; §7.2 fixed.
5. *Draft placeholders* — the drafts already had the DPO and the jurisdiction; the list here now names them.
6. *"Equipe" named two things* — the view is now *Área da equipe*; *Equipe* stays the team page.
7. *Step 5 did not track the deferred desk registration* — §10 step 5 now lists it with its details.
8. *"Query counts did not grow" without evidence* — query-count tests added.
9. *Missing tests* — added: the migration refusing several libraries, the removed routes, `consent_required` still
   enforced, minors waiting or refused unable to borrow or reserve, sign-up before an owner exists; test counts and
   deleted tests stated.
10. *README status* — updated.
11. *Superuser vs §3.1* — §3.1 says a development superuser has no role in the app; tested.
12. *Manual `migrate`* — removed (migrations run on start); the daily and recovery commands are in the README.
13. *`GET /api/library/` must stay public in step 5* — noted here and in §10 step 5.
14. *Former members in the 30-day window* — §7.3 now says logging in cancels the deletion, so they write to the DPO by
    email.

**Second round** (same agent, same five files): **APPROVED WITH CHANGES**, four documentation fixes, all applied:

1. *Terms accepted*: they stay an account event (owners only); §7.2 no longer lists acceptances among library events.
2. §7.2's filter list names the two owner-only categories.
3. The CI result is recorded in the pull request (required checks "Backend (lint + tests)" and "Frontend (lint +
   typecheck + tests + build)").
4. This second round is recorded here and in the pull request body; §7.3 wording clarified.
