# 003 — Scalability

Roadmap step 3 ([requirements §10](../requirements.md#10-roadmap)): the tooling of §8.1 (mass dataset, load test,
query-count tests) and the fixes it showed in everything carried over.

## Asked

Measure the app as a "large library" (§8.1: 50,000 members, 200,000 copies, 1,000,000 loans, 200 simultaneous
users, p95 under 500 ms for reads and 1 s for writes, p99 under 2 s except exports under 10 s, errors under 1%,
no N+1) on the minimum server (2 vCPU, 4 GB), and fix what does not hold.

## Done

### Tooling

- **`manage.py seed_mass`** ([loadtest/README.md](../../loadtest/README.md)): the §8.1 dataset in about 6 minutes
  (bulk inserts), every row marked (`@seed.invalid` emails, shelf location `SEED`, `{"seed": true}` in audit
  events) so `--remove` deletes it and nothing else. `--scale` for smaller sets (the tests use 0.001), `--seed` for
  another repeatable draw. It refuses to run twice, or on a library with more than 50 real members without
  `--yes`.
- **`loadtest/locustfile.py`**: 200 users: members 85% (catalog, items, own loans, lines, card, fines; requests and
  places in line, cancelled again so the data stays put), desk staff 10% (Balcão, Empréstimos, pickups and
  returns, Filas, Multas), managers 5% (Painel, overdue list, Membros, Auditoria, exports). Think time 1–5 s
  (members), 2–6 s (desk), 3–8 s (managers).
  Business refusals count as correct answers.
- **`compose.loadtest.yaml`**: the API under gunicorn (5 processes × 4 threads, `DEBUG` off), and the database, API
  and scheduler **sharing the same 2 CPU cores** (`cpuset`) within 4 GB of memory: the minimum server of §8.2,
  standing in for the production compose until step 6. `pg_stat_statements` on, to see where the database
  spends its time.
- **Query-count tests** (`apps/core/tests/test_query_counts.py`): each list is requested with few rows and with
  many (seeded data), and must take **the same number of queries** both times, under a ceiling (20; the dashboard
  40). They cover the catalog (books, magazines, item page, its line), the member's loans, history and lines, the
  staff Empréstimos, Membros, Multas, Filas and Balcão pages, the audit log, the dashboard and its overdue list,
  and the documents check on every request.

### What the measurements found, and the fixes

The first run with 20 users had the catalog's first page at 23 s. In order of cost:

- **Per-row counts over every row.** The catalog counted free copies for every title before cutting the page, and
  so did the magazines, the Membros page (loans, lines, last loan) and the audit viewer (names). Now each list is
  cut first and the per-row numbers are read **for the rows on the page only**, in one query (`fill_page`).
- **Membership totals kept, not computed.** Membros sorts by number of loans, places in line and last pickup:
  `LibraryMember` now keeps `loans_total`, `reservations_total` and `last_loan_at`, updated when a pickup or a
  place in line happens (migration fills them from the history; `member_totals.rebuild()` recomputes them).
  The page's filters (late, fines, blocked) start from those few loans, fines and blocks, and its seven tab
  counts are one pass over the members, kept for a minute.
- **Search without indexes.** Trigram indexes (`pg_trgm`) on book title, subtitle, authors and publisher, magazine
  title and member name; genres are matched first (a short list) and only add their books. Report and filter
  dates are compared as ranges of instants (indexable) instead of "the date of".
- **N+1 queries.** Loan and line lists read each row's rules, queue position, "anyone waiting?" and member checks
  once per row; now once per list (a window function gives every position at once). The library's loan settings
  are read once per request (a request-scoped cache), and the documents check is one query instead of three.
- **One lock for the whole library.** Loan operations lock the library row to serve the last copy fairly; that
  `FOR UPDATE` also blocked every insert that points to the library (loans, audit events) until the end of the
  transaction. It is now `FOR NO KEY UPDATE`, which serializes the loan operations without blocking those inserts.
- **Unbounded lists.** Filas (50 per page), the dashboard's overdue list (50 per page) and the Balcão's two lists
  (the 30 most urgent of each, with totals and a link to Empréstimos) were whole lists. Counts of very long lists
  stop at a cap: catalog 2,400 (24 per page), audit 10,000; the screen then asks for a narrower search. The count of
  a given list is kept for 60 seconds (the rows are always current).
- **The dashboard** runs about 25 sums over up to a million loans: kept for 5 minutes per period, and the screen
  says when the numbers were taken. The overdue list is always current.
- **Exports.** The loans CSV built a model object per row; it now reads plain values (2.2 s → 0.3 s of CPU for
  20,000 loans).
- **Missing indexes** on loans (by library and pickup time, member, copy, status and due date or pickup deadline,
  and the Balcão's "most urgent first"), books by title, members by name.
- **The audit viewer** named every member listed in an event: an export of 20,000 loans meant 20,000 names
  to look up. It names the first 20 and says how many more; the event keeps them all.
- **One shared cache.** The cache was kept in each process: with 5 gunicorn processes the per-IP login limit
  was in effect five times higher, each process had its own dashboard numbers, and a cover uploaded through
  one process could not be found by another. It is now a database table (`app_cache`, created by a migration:
  no extra service), shared by all processes.
- **No email to test accounts.** Addresses on the reserved `.invalid` domain (RFC 2606; the seeded accounts)
  are skipped, so the scheduler's reminders do not try to write to thousands of seeded members.
- **`manage.py rebuild_member_totals`** recounts the membership totals, for data loaded outside the app.
- **Infrastructure:** persistent database connections (`DB_CONN_MAX_AGE`, 60 s), gunicorn (added to the
  requirements for step 6), and the per-IP login limit configurable (`LOGIN_RATE_PER_IP`, 30 a minute by default;
  every Locust user comes from one address, and so does a school network).

### API changes

| Endpoint | Before | Now |
|---|---|---|
| `GET /api/library/loans/queues/` | a list | paginated (`count`, `next`, `previous`, `results`), 50 per page |
| `GET /api/library/circulation/` | every pickup waiting and every overdue loan | the 30 most urgent of each, plus `totals` |
| `GET /api/library/dashboard/overdue/` | a list | paginated, 50 per page |
| `GET /api/library/dashboard/` | computed on each call | kept 5 minutes per period; `generated_at` says when |
| catalog (`books`, `magazines`), `audit/` | exact `count` | `count` up to 2,400 / 10,000, with `count_capped` |

### Frontend

Filas, the dashboard's overdue list: page controls. Balcão: totals in the headings and "Ver todos em Empréstimos".
Catalog and Auditoria: "more than N results, narrow the search". Painel: "números de 14:05, atualizados a cada 5
minutos".

### Docs

[requirements](../requirements.md) §2.1 and §3.3 (`seed_mass --remove` as an exception to soft delete and to the
append-only log), §3.2.2 (login limit per IP, across processes), §3.2.4 (`LOGIN_RATE_PER_IP` among the `.env`
settings), §4.4 (catalog page size, cap, cached count), §5 (Balcão, Filas, Membros counts and totals), §7.1
(overdue pages, the 5-minute numbers), §7.2 (audit count cap, events listing many members, what is cached), §8.1
(targets per endpoint, the first measurement), §10 step 6 (real client IP, load test on the production compose);
README; [loadtest/README.md](../../loadtest/README.md); `.env.example`.

### Deliberately left out

- Redis: the shared cache is a database table, enough on one server (one indexed read per cached value).
- The dashboard PDF export (2.2 s of CPU, mostly drawing the PDF) stays as it is: it is under the 10 s target.

## How to test

See [loadtest/README.md](../../loadtest/README.md). In short:

```bash
docker compose exec backend python manage.py seed_mass --scale 0.01     # seconds; full size: ~6 minutes
docker compose exec backend python manage.py rebuild_member_totals
docker compose exec backend pytest -q apps/core/tests/test_query_counts.py
docker compose exec backend python manage.py seed_mass --remove
```

With the seeded data, log in as manager `200.000.001-08` (password `Seed#2026!`): the catalog, Membros (sort by
loans, filter by late), Filas, Balcão, Auditoria and Painel open in well under a second.

## Unit tests

- Backend: **441 passed**. New: `test_query_counts.py` (14 tests, above), membership totals kept on pickups and
  places in line and recounted by `rebuild_member_totals` (`test_members_page.py`), no email to `.invalid`
  addresses and the shared cache (`test_mail_and_cache.py`); updated for the paginated Filas and overdue list. The query-count tests
  compare the same member (or the same staff list) with few and many rows: two different members can differ by a
  query for a legitimate reason (the borrowing checks stop at the first problem found).
- Frontend: **156 passed**; typecheck, lint and build clean. Updated: Filas and overdue pagination, Balcão totals,
  the dashboard's "numbers from" line.
- `ruff check`, `ruff format --check`, `makemigrations --check` clean.

## Mass and load tests

**Machine:** AMD Ryzen 5 5500 (6 cores / 12 threads), 16 GB, Fedora 44, Docker 29.10. **Limits**
(`compose.loadtest.yaml`, standing in for the production compose of step 6): database, API and scheduler pinned to
the same 2 CPU threads (`cpuset: "0,1"`, on two separate physical cores), memory 1.5 GB + 2.25 GB + 256 MB;
Locust on the other threads. **Dataset:** the full `seed_mass` (50,000 members, 200,000 copies, 1,025,905 loans,
1,021,905 audit events; database 976 MB). **Each run:** users join at 2 per second, statistics reset once all are
in, then **10 minutes** measured. Think time 1–5 s (members), 2–6 s (desk), 3–8 s (managers); most actions are one
request: 200 users make about 70 requests a second (250,000 an hour). The per-endpoint results of the final runs
are in [loadtest/results/2026-12-21](../../loadtest/results/2026-12-21/).

### Before and after (200 users)

| Run | Throughput | p50 | p95 | p99 | Errors |
|---|---|---|---|---|---|
| First (20 users), before the fixes | — | 23 s (catalog) | — | — | — |
| Halfway through the fixes | 42 req/s | 1.7 s | 5.7 s | — | 33 dropped connections |
| After the catalog search and the lock | 65 req/s | 270 ms | 1.7 s | 3.2 s | 0 |
| **Final** | **71.5 req/s** | **98 ms** | **730 ms** | **1.5 s** | **0** |

The database's total time in a run went from 1,326 s to 464 s.

### Final code: 100, 150 and 200 users (10 minutes each)

| Users | Throughput | p50 | p95 | p99 | Errors | CPU: API + database (of 200%) |
|---|---|---|---|---|---|---|
| 100 | 37.7 req/s | 26 ms | 86 ms | 180 ms | 0 | 57% + 34% |
| 150 | 56.3 req/s | 34 ms | 190 ms | 440 ms | 0 | 84% + 52% |
| 200 | 71.5 req/s | 98 ms | 730 ms | 1.5 s | 0 | 113% + 66% |

### Against the targets (§8.1, per endpoint)

- **Errors under 1%: met** at every load (0 errors).
- **No N+1: met** (query-count tests).
- **Exports under 10 s: met** (200 users: dashboard PDF p99 4.6 s, loans CSV p99 4.9 s).
- **p95 under 500 ms (reads) and 1 s (writes), p99 under 2 s:**
  - **100 users: all met.** Membros p95 270 ms; every other p99 under 450 ms; exports p99 under 1.4 s.
  - **150 users: met by every endpoint but one.** Membros has p95 540 ms (p99 820 ms). Every other read is under
    500 ms, every write under 1 s, every p99 under 2 s apart from exports (under 3 s).
  - **200 users: not met.**
    - Reads: member pages have p95 480–780 ms (most over 500 ms); staff and manager pages 620 ms–1.3 s.
    - Writes: p95 710–970 ms, except confirming a pickup at 1.4 s.
    - p99 over 2 s: Membros (2.3 s), and the login (3.8 s) and its first `auth/me` (3.4 s). The login figures
      come from only 6–9 requests: every login happens while the users join, before the statistics reset.

**Why:** at 200 users the 2 CPU threads are saturated (the API averaged 113% and the database 66%, which is 179%
of the 200% available). Single requests are quick (catalog page ~15 ms of API time, Membros ~170 ms,
Empréstimos ~25 ms); the tail is time spent waiting for a CPU. More code changes would shave a few percent. What
changes the picture is more CPU (the same app with 4 threads), or fewer requests per user.

**Open decision for the owner:** the §8.1 target as written (200 simultaneous users on 2 vCPU, per endpoint) is not
reached. Each simulated user acts every ~3 s, without pause, for 10 minutes. That is about 50 times the busiest
hour the dataset implies (1,000,000 loans in 3 years). Options:
- **(a)** keep 2 vCPU as the minimum server and state the measured capacity: about 150 simultaneous users, or 55
  requests a second;
- **(b)** make the reference server 4 vCPU for a "large library" (§8.2 and the install guide would follow);
- **(c)** keep the target and keep optimizing in a later step.

> **Decided in [007](007-server-sizing.md):** 2 vCPU is rated for about 150 users, and the 200-user target belongs to
> the 4 vCPU size (options a and b together). "The minimum server of §8.2" above now lives in §8.3.

## Neutral review

A fresh agent read only the documentation (requirements, README, the change index, 001, 002, this file and
loadtest/README) along with the owner's original request. **Verdict: APPROVED WITH CHANGES.** The tooling, the
fixes and the honest reporting of the 200-user gap fit the scope, and nothing makes the product a SaaS or adds
outside calls. Its 15 findings, and what was done about each:

1. *Owner decision on the 200-user target before merging.* Left to the owner (options a–c above). The pull request
   says so, and §8.1 points here.
2. *"Met up to 150" overstated; short runs on older code; no per-endpoint p99.*
   - 100, 150 and 200 users were re-run for 10 minutes each on the final code.
   - Results are reported per endpoint (p95 and p99), and the CSVs are kept in the repository.
   - §8.1 now says the targets apply per endpoint and records what was met.
3. *README overclaimed.* It now says the targets hold up to about 150 users on 2 vCPU.
4. *Not run on the real production setup.* Step 6 now includes repeating the load test on `compose.prod.yaml`.
   §8.1 notes that the stand-in was used.
5. *Per-process caches and limits.* Fixed in the code:
   - The cache is shared by all processes (a database table), so the login limit is 30 a minute in total.
   - Everyone sees the same dashboard numbers within the 5 minutes.
   - This also fixed cover uploads across processes.
   - §3.2.2 and §7.1 say so.
6. *Cached counts not in the requirements.* §4.4, §5 and §7.2 now list the cached counts (catalog searches,
   Membros tabs, audit total; up to a minute, rows always current) and say that no other count, money total or
   badge is cached.
7. *`LOGIN_RATE_PER_IP` vs "infrastructure only"; real IP behind a proxy.* It is listed in §3.2.4 as a network
   setting. Step 6 now checks that the limit sees the real client IP behind Caddy.
8. *`seed_mass --remove` vs soft delete and append-only.* Added as an explicit, seed-only exception in §2.1 and
   §3.3. loadtest/README says what happens to rows created during a run.
9. *Seeded accounts and scheduled emails.* Fixed in the code: addresses on the reserved `.invalid` domain get no
   email (with a test). Documented in loadtest/README.
10. *Staff count (12 vs 14); no owner in the seed.* Corrected to 14 (2 managers, 12 desk staff). The owner is
    whoever ran the setup.
11. *Request rate does not add up with 1–8 s think time.* The think time is per role (members 1–5 s, ~3 s on
    average, 85% of users), and most actions are one request. Stated here and in loadtest/README.
12. *Cores vs threads.* Recorded as 2 threads, `cpuset: "0,1"`, on two separate physical cores (checked with the
    sibling list), with the same wording in both documents.
13. *Docs list incomplete.* Added a Done item for the 20-names audit display, and §8.1 and the other sections to
    the Docs list.
14. *`pg_stat_statements` command used host variables.* It now runs inside the container's shell.
15. *No repair path for membership totals; "reservations" undefined.* New `manage.py rebuild_member_totals` (with
    a test, listed in the README). §5 defines the totals: loans picked up, places taken in a line.

