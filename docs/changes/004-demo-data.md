# 004 — Demo library for manual testing

A development tool, outside the roadmap steps: the owner asked to try every user type by hand on a library with
real books, with a guide of what to test.

## Asked

"Fill the database with real books, give me credentials to test each type of user, and a guide of what to test
and how." The owner chose a clean demo: the load-test data (`seed_mass`) removed from the development database
(it can be recreated in about 6 minutes) and a separate command for a small, realistic library.

## Done

- **`manage.py seed_demo [--covers]`** (`apps/core/management/commands/seed_demo.py`, data in
  `apps/core/demo_data.py`):
  - **Catalog:** 111 real titles, from Brazilian literature, foreign classics, science fiction, fantasy,
    children's books, crime fiction, non-fiction and comics. Each has its author, year of first publication,
    built-in genres, an age rating and a one-line synopsis.
    - Three reference works (dictionary, spelling vocabulary, atlas) use a "reading at the library only" rule
      profile.
    - Five real magazines with a few issues.
    - No ISBN or publisher for the books: those depend on the edition, and the demo does not claim to hold a
      specific one.
  - **People:** an owner, a manager, a desk worker and nine members, each set up in a situation worth trying:
    - a loan on time, a request to pick up, and a place in a waiting line;
    - an overdue loan plus an unpaid fine;
    - a staff block;
    - a minor (16) who was approved, and a minor (15) waiting for approval;
    - the first and second places in the line for a title with a single copy, and the person holding that copy;
    - a fine paid online awaiting confirmation;
    - someone who has not accepted the legal documents yet.

    There are also 20 members with history only, and 420 returned loans over 6 months, so the dashboard and
    Membros have data. The situations are built through the app's own services (request, pickup, return, line,
    block, approval, online payment), so they follow the real rules. Only the dates are moved back afterwards.
  - **Accounts:** everyone has the password `Demo#2026!` and an email at `biblioteca-demo.example`. The
    reserved `.example` domain never reaches a real inbox. It was chosen over `.invalid` (which the app skips,
    003) so that the demo's emails show up in Mailpit, where they are part of what is tested.
  - **Made-up people:** the names are invented, not real people. So are the minors' guardians and their contact
    details. CPFs are generated test numbers from the range `300.000.001-16` onwards (check digits computed;
    `seed_mass` uses `200.000.…`). Any CPF with valid check digits might belong to someone, which is acceptable
    only in a development database.
  - **Catalog text:** titles, authors and years are public facts. The synopses were written for the demo, not
    copied from publishers or shops. The magazines' issue numbers are illustrative.
  - **Covers (optional):** `--covers` is an explicit developer opt-in, outside the Integrações switches (which
    arrive in step 4). It searches Open Library by title and author, sending nothing else. Images go
    through the app's own cover download (public HTTPS only, resized to JPEG). A title without a match keeps no
    cover. In the first run 53 of 111 got one; 3 of them were the wrong book (a page of text, and another
    volume of the same series). They were removed, and those titles are on a skip list (`COVER_SKIP`) so a rerun
    does not bring them back. Staff can always change a cover. The unit tests do not use `--covers` (no network).
  - **Library:** if none exists yet, it creates a fictional one ("Biblioteca Comunitária Jardim das Letras",
    with the documentation's example CNPJ). So after `docker compose down -v` a single command rebuilds the demo.
    It refuses to run twice.
  - **Development only:**
    - It refuses to run unless `DJANGO_DEBUG=True`: its owner, manager and worker share a published password,
      and on a server before the setup it would create the owner without the setup code (§3.2.4).
    - It also refuses when the library already has staff or members (any it did not create), unless given
      `--yes`.
  - **Legal documents:** version 1 of the Terms and the Privacy Policy is already published by a migration (the
    drafts). The demo records everyone's acceptance of the current versions, except Igor's.
  - **Dates:** the loans, pickups and due dates of the situations are moved back after being created, but their
    audit events keep the time the command ran. Auditoria shows them all at that moment.
- **README:** the command in the list of useful commands.
- **Manual test guide (PDF):** given to the owner outside the repository. It covers addresses (app, Mailpit),
  accounts and step-by-step scripts per role with expected results, permission checks and a checklist.

### Deliberately left out

- A `--remove`: the demo is for a development database, which is reset with `docker compose down -v`.

## How to test

```bash
docker compose exec backend python manage.py seed_demo --covers
```

Log in at http://localhost:5173 (password `Demo#2026!` for all); emails at http://localhost:8025.

| Role | Name | CPF | Situation |
|---|---|---|---|
| Owner | Olívia Martins | 300.000.001-16 | Everything, including Equipe, Dados da biblioteca, Documentos legais |
| Manager | Marcos Lima | 300.000.002-05 | Painel, Configurações, Auditoria, LGPD |
| Worker | Juliana Souza | 300.000.003-88 | Balcão, Empréstimos, Filas, Membros, Multas, Aprovações, Acervo |
| Member | Ana Beatriz Costa | 300.000.004-69 | Loan on time, request to pick up, 2nd in a line |
| Member | Bruno Henrique Alves | 300.000.005-40 | Overdue loan and an unpaid fine |
| Member | Carla Ribeiro | 300.000.006-20 | Blocked by the desk for 15 days |
| Member (16) | Diego Fernandes | 300.000.007-01 | Approved minor; 18+ titles refused |
| Applicant (15) | Elisa Moraes | 300.000.008-92 | Membership waiting for approval |
| Member | Fábio Nogueira | 300.000.009-73 | 1st in the line for a single-copy title |
| Member | Gabriela Rocha | 300.000.010-07 | Holds that single copy |
| Member | Igor Santos | 300.000.011-98 | Has not accepted the legal documents |
| Member | Laura Pinto | 300.000.012-79 | Fine paid online, awaiting confirmation |

The guide given to the owner walks through each one, with the expected result of every step.

> **Updated by [006](006-test-log-round-1.md):** Juliana is also a member (to try "Acessar como"), the demo names a
> data protection officer (Renato Prado), and loans moved back in time fall due on a day the library opens.
>
> **Updated by [009](009-test-log-round-3.md):** every membership starts 20 to 700 days before the member's first
> loan of the history, so "Membro desde" no longer reads the day of the seed, and the Painel's "new members" no
> longer counts every demo member as new.

## Unit tests

- `apps/core/tests/test_seed_demo.py` runs the command and checks:
  - the 3 staff, at least 100 titles, and the 3 reference works using the local-only profile;
  - each member situation (request, overdue loan, open fine, pending online payment, block, approved minor,
    pending minor, 2 places in line, 420 history loans);
  - that it refuses a second run, refuses outside development (`DEBUG` off), and refuses a library that
    already has people unless given `--yes`.
- Backend: **444 passed**. Frontend unchanged (156 passed in step 3).

## Mass and load tests

Not applicable: a development tool that adds no endpoint or query to the app.

## Neutral review

A fresh agent read only the documentation (requirements, README, the change index, 003 and this file).
**Verdict: APPROVED WITH CHANGES.** The demo fits a study project and the owner's request, keeps soft delete, and
rightly skips load tests. Its 10 findings, and what was done about each:

1. *Nothing stopped it on a real installation* (an owner with a published password, skipping the setup code).
   Fixed in the code, with tests:
   - it runs only with `DEBUG` on;
   - it refuses a library that already has people, unless given `--yes`;
   - the README line says "development only".
2. *`.example` emails with a real SMTP server.* Covered by 1. The doc explains why `.example` and not `.invalid`
   (Mailpit).
3. *How the people's data was made.* Stated: invented names and guardians, generated CPFs from a documented range,
   acceptable only in development.
4. *Catalog text.* Stated: synopses written for the demo, illustrative issue numbers, a fictional library name.
5. *`--covers` and the integrations switch.* Stated: an explicit developer opt-in, outside the Integrações
   switches (step 4); the unit tests make no network calls.
6. *Wrong covers come back on a rerun.* Fixed: a skip list (`COVER_SKIP`) in the demo data.
7. *Legal documents.* Stated: version 1 is published by a migration, and everyone but Igor has accepted it.
8. *Backdated loans vs audit times.* Stated under Done.
9. *Change numbers vs roadmap steps.* The index now says files are numbered by pull request, and 004 is marked
   "outside the roadmap".
10. *The guide lives outside the repository.* The accounts table with each situation is now in "How to test".

