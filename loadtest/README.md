# Load test (requirements §8.1)

A "large library" dataset, the API on the minimum server of §8.2, and 200 simultaneous users.

## 1. The dataset

```bash
docker compose up -d --build
docker compose exec backend python manage.py init_library          # if not done yet
docker compose exec backend python manage.py seed_mass             # ~6 minutes
```

`seed_mass` creates 50,000 members (3% aged 15–17, with a guardian), 300 minors waiting for approval,
14 staff (2 managers, 12 desk staff; the owner is whoever `init_library`/the setup made), 55,000 books and 5,000 magazines (20,000 issues), 200,000 copies, 1,000,000 past loans, 20,000 open
loans and requests, 5,000 places in waiting lines, 30,000 fines and 1,000,000 audit events. Every seeded
person has the password `Seed#2026!` and an email at `seed.invalid`; titles have the shelf location `SEED`.

- `--scale 0.01` for 1% of it (a few seconds); `--seed N` for another (repeatable) draw.
- `--remove` deletes everything it created, plus what was created during a run by or for the seeded people
  and items (requests and places in line made and cancelled, fines, audit events where a seeded person acted or
  marked as seeded), and nothing else. Audit events of the real owner during a run (e.g. browsing the seeded
  data) stay, as any other event. This is the one deliberate exception to soft delete and to the append-only log
  besides those in requirements §2.1 and §3.3.
- Seeded people get no email: their addresses are on the reserved `.invalid` domain, which the app skips
  (otherwise the scheduler's daily reminders would try to write to thousands of them).
- It refuses to run when seeded data exists, or when the library has more than 50 real members (unless
  `--yes`). **Never run it on a library in use.**

Accounts: managers `200.000.001-08` and `200.000.002-99`, desk staff `200.000.003-70` to `200.000.014-22`, members from
`200.000.100-90` (CPFs are generated from a sequence: see `cpf_for` in `seed_mass.py` and in `locustfile.py`).

## 2. The stack under test

```bash
docker compose -f compose.yaml -f compose.loadtest.yaml up -d --build db backend scheduler
docker compose exec db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" \
  -c "CREATE EXTENSION IF NOT EXISTS pg_stat_statements; SELECT pg_stat_statements_reset();"'
```

`compose.loadtest.yaml` runs the API under gunicorn (5 processes × 4 threads) with `DEBUG` off, and pins the
database, the API and the scheduler to **the same 2 CPU threads** (`cpuset: "0,1"`; check with
`cat /sys/devices/system/cpu/cpu{0,1}/topology/thread_siblings_list` that they are on separate physical cores,
as a 2-vCPU server would give) with memory limits adding up to
**4 GB**: the minimum server of §8.2. Until the production compose exists (roadmap step 6), this is the
"production setup" the load test runs against. It also raises the per-IP login limit, since every Locust user
comes from one address.

When done: `docker compose up -d` brings back the development stack.

## 3. The run

```bash
docker run --rm --network host -v "$PWD/loadtest:/mnt/locust:z" locustio/locust \
  -f /mnt/locust/locustfile.py --headless -u 200 -r 2 -t 12m --reset-stats \
  -H http://127.0.0.1:8000 --csv /mnt/locust/results/run
```

Locust runs outside the container limits (on the host). Users join at 2 per second; `--reset-stats` starts
counting once all 200 are logged in, so the ~100 s of logins (password hashing is slow on purpose) are not
mixed with normal use. The run then measures about 10 minutes.

**Mix and rate:** think time 1–5 s for members, 2–6 s for desk staff, 3–8 s for managers; most actions are one
request (a few are two: a list and then an item from it). 200 users make about 70 requests a second. Members 85% (browse and search the catalog, open items, their loans, lines, card, fines; ask for a
book and cancel it; join a line and leave it), desk staff 10% (Balcão, find members and copies, Empréstimos,
pickups and returns, Filas, Multas), managers 5% (Painel, overdue list, Membros with filters and sorting,
Auditoria, CSV and Excel exports). Business refusals (no copy free, limit reached…) count as correct answers.

**Where the database spends its time** (after the run):

```sql
SELECT calls, round(total_exec_time) AS total_ms, round(mean_exec_time::numeric, 1) AS mean_ms,
       left(query, 120) FROM pg_stat_statements ORDER BY total_exec_time DESC LIMIT 20;
```

Results of each run go in the change document of the pull request (with the machine and limits used).
