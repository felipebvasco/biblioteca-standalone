"""Load test for the "large library" (requirements §8.1).

Needs the dataset from `manage.py seed_mass` (full size) and the load-test stack
(compose.loadtest.yaml). See loadtest/README.md for the exact commands.

Mix of 200 users: members browsing and borrowing (85%), desk staff (10%), managers
reading reports and the audit log (5%). Business refusals (no free copy, limit reached,
already in line...) are correct answers, not failures: only 5xx, timeouts and unexpected
codes count as errors.

Write rate: members ask for a book (and cancel it, so the data stays put) in about 1 of
90 actions and join a line in 1 of 180. With 170 members acting every ~3 s that is about
2 loan operations per second, or ~7,000 an hour: some 50 times the busiest hour the
dataset implies (1,000,000 loans in 3 years is ~900 a day). Loan operations are
serialized per library (services.lock_library), so this is the figure to watch.
"""

import random

from locust import HttpUser, between, events, task

PASSWORD = "Seed#2026!"
MEMBERS = 50_000
WORDS = ["amor", "mar", "noite", "cidade", "silva", "sol", "caminho", "rio", "história", "lua"]
BUSINESS = {400, 403, 404, 409}  # refusals with a code the app explains


def cpf_for(n: int) -> str:
    """Same rule as seed_mass.cpf_for."""
    digits = [int(d) for d in f"{200_000_000 + n:09d}"]
    for length in (9, 10):
        total = sum(d * w for d, w in zip(digits, range(length + 1, 1, -1), strict=False))
        rest = (total * 10) % 11
        digits.append(0 if rest == 10 else rest)
    return "".join(map(str, digits))


@events.init_command_line_parser.add_listener
def _(parser):
    parser.add_argument("--members", type=int, default=MEMBERS, help="seeded members")


class AppUser(HttpUser):
    abstract = True
    wait_time = between(1, 5)

    def cpf(self) -> str:
        raise NotImplementedError

    def on_start(self) -> None:
        self.client.get("/api/auth/csrf/", name="auth/csrf")
        token = self.client.cookies.get("csrftoken", "")
        self.client.headers["X-CSRFToken"] = token
        with self.client.post(
            "/api/auth/login/",
            json={"cpf": self.cpf(), "password": PASSWORD},
            name="auth/login",
            catch_response=True,
        ) as response:
            if response.status_code != 200:
                response.failure(f"login {response.status_code}: {response.text[:120]}")
                self.stop()
                return
        # Login rotates the CSRF token.
        self.client.headers["X-CSRFToken"] = self.client.cookies.get("csrftoken", token)
        self.client.get("/api/auth/me/", name="auth/me")
        self.client.get("/api/library/", name="library")

    def get(self, url: str, name: str, **params):
        return self.client.get(url, params=params or None, name=name)

    def act(self, method: str, url: str, name: str, ok=BUSINESS, **kwargs):
        with self.client.request(method, url, name=name, catch_response=True, **kwargs) as r:
            if r.status_code < 300 or r.status_code in ok:
                r.success()
            return r


class Member(AppUser):
    weight = 85

    def cpf(self) -> str:
        return cpf_for(100 + random.randrange(self.environment.parsed_options.members))

    def on_start(self) -> None:
        super().on_start()
        self.seen: list[int] = []

    @task(40)
    def browse_catalog(self) -> None:
        page = random.randint(1, 50)
        response = self.get("/api/library/books/", "books (page)", page=page)
        if response.ok:
            self.seen = [book["id"] for book in response.json()["results"]]

    @task(32)
    def search_catalog(self) -> None:
        response = self.get("/api/library/books/", "books (search)", q=random.choice(WORDS))
        if response.ok and response.json()["results"]:
            self.seen = [book["id"] for book in response.json()["results"]]

    @task(12)
    def available_only(self) -> None:
        self.get("/api/library/books/", "books (available)", available="1")

    @task(8)
    def magazines(self) -> None:
        self.get("/api/library/magazines/", "magazines")

    @task(32)
    def book_detail(self) -> None:
        if self.seen:
            book = random.choice(self.seen)
            self.get(f"/api/library/books/{book}/", "books/:id")

    @task(24)
    def my_loans(self) -> None:
        self.get("/api/loans/", "loans (mine)")
        self.get("/api/reservations/", "reservations (mine)")

    @task(8)
    def history(self) -> None:
        self.get("/api/loans/", "loans (mine, history)", scope="history")

    @task(12)
    def card(self) -> None:
        self.get("/api/card/", "card")

    @task(8)
    def fines_and_blocks(self) -> None:
        self.get("/api/fines/", "fines (mine)")
        self.get("/api/blocks/", "blocks (mine)")

    @task(2)
    def borrow_and_cancel(self) -> None:
        """Ask for a book and cancel the request, so the data stays about the same."""
        if not self.seen:
            return
        book = random.choice(self.seen)
        r = self.act("post", f"/api/library/books/{book}/loan/", "books/:id/loan [write]")
        if r.status_code == 201:
            loan = r.json().get("id")
            if loan:
                self.act("post", f"/api/loans/{loan}/cancel/", "loans/:id/cancel [write]")

    @task(1)
    def join_and_leave_line(self) -> None:
        if not self.seen:
            return
        book = random.choice(self.seen)
        r = self.act("post", f"/api/library/books/{book}/reserve/", "books/:id/reserve [write]")
        if r.status_code == 201:
            reservation = r.json().get("id")
            if reservation:
                self.act(
                    "post",
                    f"/api/reservations/{reservation}/cancel/",
                    "reservations/:id/cancel [write]",
                )


class Desk(AppUser):
    weight = 10
    wait_time = between(2, 6)

    def cpf(self) -> str:
        return cpf_for(random.randint(3, 14))

    @task(5)
    def circulation(self) -> None:
        self.get("/api/library/circulation/", "staff/circulation")

    @task(6)
    def find_member(self) -> None:
        q = random.choice(["ana", "silva", "pedro", "lima", "costa", "200000"])
        r = self.get("/api/library/circulation/members/", "staff/circulation/members", q=q)
        if r.ok and r.json():
            person = random.choice(r.json())
            self.get(
                f"/api/library/circulation/members/{person['id']}/", "staff/circulation/:member"
            )

    @task(4)
    def find_copy(self) -> None:
        number = random.randint(1, 200_000)
        r = self.client.get(
            f"/api/library/circulation/copies/{number}/",
            name="staff/circulation/copies/:n",
            catch_response=True,
        )
        with r as response:
            if response.status_code in (200, 404):
                response.success()

    @task(4)
    def loans_list(self) -> None:
        status = random.choice(["all", "requested", "late", "due"])
        r = self.get("/api/library/loans/", "staff/loans", status=status)
        if r.ok and random.random() < 0.5:
            self.handle_one(r.json()["results"])

    def handle_one(self, loans: list) -> None:
        """Pick up a request or take a book back, as at the desk."""
        if not loans:
            return
        loan = random.choice(loans)
        if loan.get("status") == "requested":
            self.act(
                "post",
                f"/api/library/loans/{loan['id']}/pickup/",
                "staff/pickup [write]",
                json={"condition": "good"},
            )
        elif loan.get("status") == "active":
            self.act(
                "post",
                f"/api/library/loans/{loan['id']}/return/",
                "staff/return [write]",
                json={"condition": "good"},
            )

    @task(2)
    def queues(self) -> None:
        self.get("/api/library/queues/", "staff/queues")

    @task(2)
    def fines(self) -> None:
        self.get("/api/library/fines/", "staff/fines")

    @task(1)
    def members(self) -> None:
        self.get("/api/library/members/", "staff/members", q=random.choice(["ana", "silva"]))


class Manager(AppUser):
    weight = 5
    wait_time = between(3, 8)

    def cpf(self) -> str:
        return cpf_for(random.choice([1, 2]))

    @task(4)
    def dashboard(self) -> None:
        self.get("/api/library/dashboard/", "manager/dashboard")
        self.get("/api/library/dashboard/overdue/", "manager/dashboard/overdue")

    @task(4)
    def members(self) -> None:
        params = {
            "filter": random.choice(["all", "late", "fines", "active", "inactive"]),
            "sort": random.choice(["name", "loans", "last_loan"]),
            "page": random.randint(1, 20),
        }
        self.get("/api/library/members/", "manager/members", **params)

    @task(3)
    def audit(self) -> None:
        self.get("/api/library/audit/", "manager/audit")
        self.get("/api/library/audit/", "manager/audit (filtered)", category="loans")

    @task(1)
    def loans_export(self) -> None:
        self.get("/api/library/loans/export/", "manager/loans/export [report]", kind="csv")

    @task(1)
    def dashboard_export(self) -> None:
        self.get("/api/library/dashboard/export/", "manager/dashboard/export [report]", kind="xlsx")
