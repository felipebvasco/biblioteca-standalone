"""A "large library" dataset for load tests (requirements §8.1), and its removal.

    manage.py seed_mass                 # the full dataset (several minutes)
    manage.py seed_mass --scale 0.01    # 1% of it, for a quick look
    manage.py seed_mass --remove        # delete everything it created

Everything it creates is marked so it can be removed without touching real data: people
have an email at seed.invalid, titles have the shelf location SEED and audit events have
"seed" in their details. Every seeded person has the password SEED_PASSWORD. Never run it
on a library in use: it refuses unless --yes is given when the library has real members.
"""

import random
from contextlib import contextmanager
from datetime import date, datetime, time, timedelta
from decimal import Decimal

from django.contrib.auth.hashers import make_password
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction
from django.db.models import Q
from django.utils import timezone

from apps.accounts.models import Guardian, User
from apps.audit.models import Action, AuditEvent
from apps.catalog.models import Book, Copy, Genre, Issue, Magazine
from apps.fines.models import Fine, FineReason, FineStatus, PaymentMethod
from apps.legal.models import Consent
from apps.legal.services import current_documents
from apps.libraries import member_totals
from apps.libraries.models import (
    Library,
    LibraryCard,
    LibraryMember,
    LibraryStaff,
    MembershipRequest,
    StaffRole,
)
from apps.loans.models import Loan, LoanSettings, LoanStatus, Reservation

SEED_PASSWORD = "Seed#2026!"  # noqa: S105 - test data only, printed on purpose
SEED_DOMAIN = "seed.invalid"
SEED_SHELF = "SEED"
BATCH = 5000

# Full size (scale 1.0), from requirements §8.1.
FULL = {
    "members": 50_000,
    "books": 55_000,
    "book_copies": 170_000,
    "magazines": 5_000,
    "issues": 20_000,
    "issue_copies": 30_000,
    "history_loans": 1_000_000,
    "active_loans": 15_000,
    "requested_loans": 5_000,
    "reservations": 5_000,
    "fines": 30_000,
    "audit_events": 1_000_000,
    "pending_minors": 300,
}

WORDS = [
    "amor",
    "tempo",
    "casa",
    "noite",
    "mar",
    "sol",
    "vida",
    "terra",
    "cidade",
    "sombra",
    "luz",
    "caminho",
    "rio",
    "jardim",
    "estrela",
    "memória",
    "silêncio",
    "vento",
    "fogo",
    "pedra",
    "segredo",
    "viagem",
    "sonho",
    "janela",
    "inverno",
    "verão",
    "menina",
    "menino",
    "lobo",
    "rainha",
    "rei",
    "guerra",
    "paz",
    "floresta",
    "ilha",
    "montanha",
    "deserto",
    "cartas",
    "diário",
    "história",
    "mistério",
    "cozinha",
    "ciência",
    "música",
    "corpo",
    "mente",
    "mundo",
    "brasil",
    "sertão",
    "lua",
    "chuva",
]
FIRST = [
    "Ana",
    "Bruno",
    "Carla",
    "Diego",
    "Eduarda",
    "Felipe",
    "Gabriela",
    "Heitor",
    "Isabela",
    "João",
    "Karina",
    "Lucas",
    "Mariana",
    "Nicolas",
    "Olívia",
    "Pedro",
    "Rafaela",
    "Samuel",
    "Tatiana",
    "Vinícius",
    "Yasmin",
    "Arthur",
    "Beatriz",
    "Caio",
    "Débora",
]
LAST = [
    "Silva",
    "Santos",
    "Oliveira",
    "Souza",
    "Rodrigues",
    "Ferreira",
    "Alves",
    "Pereira",
    "Lima",
    "Gomes",
    "Costa",
    "Ribeiro",
    "Martins",
    "Carvalho",
    "Almeida",
    "Lopes",
    "Soares",
    "Fernandes",
    "Vieira",
    "Barbosa",
    "Rocha",
    "Dias",
    "Nascimento",
]
PUBLISHERS = ["Companhia", "Rocco", "Record", "Sextante", "Intrínseca"]
AUTHORS = [f"{f} {last}" for f in FIRST for last in LAST]
AGE_RATINGS = ["L", "L", "L", "10", "12", "14", "16", "18"]
AUDIT_ACTIONS = [
    Action.LOGIN,
    Action.LOGIN,
    Action.LOGIN,
    Action.LOAN_REQUESTED,
    Action.LOAN_PICKED_UP,
    Action.LOAN_RETURNED,
    Action.LOAN_RENEWED,
    Action.RESERVATION_CREATED,
    Action.FINE_CHARGED,
    Action.FINE_PAID_COUNTER,
    Action.PERSONAL_DATA_VIEWED,
    Action.PROFILE_UPDATED,
    Action.LOGIN_FAILED,
]


def cpf_for(n: int) -> str:
    """A valid CPF from a sequence number (check digits computed; all different)."""
    base = f"{200_000_000 + n:09d}"
    digits = [int(d) for d in base]
    for length in (9, 10):
        total = sum(d * w for d, w in zip(digits, range(length + 1, 1, -1), strict=False))
        rest = (total * 10) % 11
        digits.append(0 if rest == 10 else rest)
    return "".join(map(str, digits))


@contextmanager
def manual_dates(*models_and_fields):
    """Lets bulk_create keep the dates given (auto_now_add would overwrite them)."""
    fields = [model._meta.get_field(name) for model, name in models_and_fields]
    saved = [(f, f.auto_now_add, f.auto_now) for f in fields]
    for field in fields:
        field.auto_now_add = field.auto_now = False
    try:
        yield
    finally:
        for field, add, now in saved:
            field.auto_now_add, field.auto_now = add, now


def at(day: date, rng: random.Random) -> datetime:
    """A moment during opening hours on that day (São Paulo time)."""
    moment = datetime.combine(day, time(9)) + timedelta(minutes=rng.randrange(9 * 60))
    return timezone.make_aware(moment)


class Command(BaseCommand):
    help = "Create (or --remove) the large-library dataset used by the load tests."

    def add_arguments(self, parser):
        parser.add_argument("--scale", type=float, default=1.0, help="1.0 = requirements §8.1")
        parser.add_argument("--remove", action="store_true", help="delete the seeded data")
        parser.add_argument("--seed", type=int, default=2026, help="random seed")
        parser.add_argument("--yes", action="store_true", help="run even with real members")

    def handle(self, *args, scale, remove, seed, yes, **options):
        library = Library.solo_or_none()
        if library is None:
            raise CommandError("Create the library first (manage.py init_library).")
        if remove:
            self.remove(library)
            return
        if User.objects.filter(email__iendswith=f"@{SEED_DOMAIN}").exists():
            raise CommandError("Seeded data already exists. Run with --remove first.")
        real = LibraryMember.objects.exclude(user__email__iendswith=f"@{SEED_DOMAIN}").count()
        if real > 50 and not yes:
            raise CommandError(f"The library has {real} real members. Use --yes to seed anyway.")
        self.rng = random.Random(seed)  # noqa: S311 - repeatable test data, not secrets
        self.n = {key: max(1, round(value * scale)) for key, value in FULL.items()}
        self.library = library
        self.today = timezone.localdate()
        self.password = make_password(SEED_PASSWORD)
        LoanSettings.objects.get_or_create(library=library)

        started = timezone.now()
        self.people()
        self.catalog()
        self.loans()
        self.fines()
        self.reservations()
        member_totals.rebuild()
        self.audit()
        with connection.cursor() as cursor:
            cursor.execute("ANALYZE")
        took = (timezone.now() - started).total_seconds()
        self.stdout.write(self.style.SUCCESS(f"Done in {took:.0f} s. Password: {SEED_PASSWORD}"))
        for role, cpf in self.staff_cpfs.items():
            self.stdout.write(f"  {role}: CPF {cpf}")
        self.stdout.write(f"  members: CPF {cpf_for(100)} ... {cpf_for(99 + self.n['members'])}")

    def log(self, message: str) -> None:
        self.stdout.write(f"{timezone.localtime():%H:%M:%S} {message}")

    # --- People -----------------------------------------------------------------------------------

    def person(self, n: int, *, age: int) -> User:
        rng = self.rng
        name = f"{rng.choice(FIRST)} {rng.choice(LAST)} {rng.choice(LAST)}"
        born = self.today.replace(year=self.today.year - age) - timedelta(days=rng.randrange(360))
        return User(
            cpf=cpf_for(n),
            full_name=name,
            email=f"pessoa{n}@{SEED_DOMAIN}",
            password=self.password,
            birth_date=born,
            phone=f"119{n:08d}"[:11],
            cep="01310100",
            street="Avenida Paulista",
            number=str(n % 3000 + 1),
            neighborhood="Bela Vista",
            city="São Paulo",
            state="SP",
            email_verified_at=timezone.now(),
            email_reminders=rng.random() < 0.8,
            date_joined=timezone.now() - timedelta(days=rng.randrange(1500)),
        )

    def people(self) -> None:
        self.log("people")
        staff = {StaffRole.MANAGER: [1, 2], StaffRole.WORKER: list(range(3, 15))}
        self.staff_cpfs = {
            "manager": cpf_for(1),
            "worker": cpf_for(3),
        }
        staff_users = [self.person(n, age=35) for ids in staff.values() for n in ids]
        User.objects.bulk_create(staff_users, batch_size=BATCH)
        by_cpf = {u.cpf: u for u in User.objects.filter(email__iendswith=f"@{SEED_DOMAIN}")}
        LibraryStaff.objects.bulk_create(
            LibraryStaff(library=self.library, user=by_cpf[cpf_for(n)], role=role)
            for role, ids in staff.items()
            for n in ids
        )

        total = self.n["members"]
        pending = self.n["pending_minors"]
        for start in range(0, total + pending, BATCH):
            numbers = range(100 + start, 100 + min(start + BATCH, total + pending))
            users = [
                self.person(
                    n,
                    age=self.rng.randint(15, 17)
                    if (n - 100) >= total or self.rng.random() < 0.03
                    else self.rng.randint(18, 80),
                )
                for n in numbers
            ]
            User.objects.bulk_create(users, batch_size=BATCH)
        seeded = list(
            User.objects.filter(email__iendswith=f"@{SEED_DOMAIN}")
            .exclude(cpf__in=[u.cpf for u in staff_users])
            .order_by("cpf")
            .values_list("pk", "cpf", "birth_date")
        )
        member_rows = seeded[:total]
        waiting_rows = seeded[total:]
        self.members = [pk for pk, _cpf, _born in member_rows]
        adult_cutoff = self.today.replace(year=self.today.year - 18)
        minors = [pk for pk, _cpf, born in seeded if born > adult_cutoff]

        with manual_dates((LibraryMember, "joined_at")):
            for start in range(0, len(self.members), BATCH):
                LibraryMember.objects.bulk_create(
                    LibraryMember(
                        library=self.library,
                        user_id=pk,
                        joined_at=timezone.now() - timedelta(days=self.rng.randrange(1500)),
                    )
                    for pk in self.members[start : start + BATCH]
                )
        taken = set(LibraryCard.objects.values_list("number", flat=True))
        numbers = (f"{n:08d}" for n in range(90_000_000, 99_999_999) if f"{n:08d}" not in taken)
        for start in range(0, len(self.members), BATCH):
            LibraryCard.objects.bulk_create(
                LibraryCard(library=self.library, user_id=pk, number=next(numbers))
                for pk in self.members[start : start + BATCH]
            )
        Guardian.objects.bulk_create(
            (
                Guardian(
                    minor_id=pk,
                    full_name=f"Responsável {pk}",
                    cpf=cpf_for(900_000 + pk % 90_000),
                    phone="11988887777",
                    email=f"responsavel{pk}@{SEED_DOMAIN}",
                    relationship="mother",
                )
                for pk in minors
            ),
            batch_size=BATCH,
        )
        MembershipRequest.objects.bulk_create(
            MembershipRequest(library=self.library, user_id=pk) for pk, _c, _b in waiting_rows
        )
        documents = current_documents()
        everyone = [pk for pk, _c, _b in seeded] + [u.pk for u in by_cpf.values()]
        everyone = list(dict.fromkeys(everyone))
        for start in range(0, len(everyone), BATCH):
            Consent.objects.bulk_create(
                Consent(user_id=pk, document=doc)
                for pk in everyone[start : start + BATCH]
                for doc in documents
            )
        self.minors = set(minors)
        self.log(f"  {len(self.members)} members, {len(waiting_rows)} minors waiting")

    # --- Catalog ----------------------------------------------------------------------------------

    def title(self) -> str:
        words = self.rng.sample(WORDS, self.rng.choice([1, 2, 2, 3]))
        return " ".join(words).capitalize()

    def catalog(self) -> None:
        self.log("catalog")
        rng = self.rng
        genres = list(Genre.objects.filter(library__isnull=True).values_list("pk", flat=True))
        for start in range(0, self.n["books"], BATCH):
            Book.objects.bulk_create(
                Book(
                    library=self.library,
                    title=f"{self.title()} {start + i}",
                    authors=";".join(rng.sample(AUTHORS, rng.choice([1, 1, 1, 2]))),
                    publisher=rng.choice(PUBLISHERS),
                    year=rng.randint(1950, self.today.year),
                    age_rating=rng.choice(AGE_RATINGS),
                    shelf_location=SEED_SHELF,
                )
                for i in range(min(BATCH, self.n["books"] - start))
            )
        books = list(Book.objects.filter(shelf_location=SEED_SHELF).values_list("pk", flat=True))
        through = Book.genres.through
        if genres:
            for start in range(0, len(books), BATCH):
                through.objects.bulk_create(
                    through(book_id=pk, genre_id=g)
                    for pk in books[start : start + BATCH]
                    for g in rng.sample(genres, rng.choice([1, 1, 2]))
                )
        Magazine.objects.bulk_create(
            (
                Magazine(
                    library=self.library,
                    title=f"Revista {self.title()} {i}",
                    publisher="Editora Abril",
                    age_rating=rng.choice(AGE_RATINGS),
                    shelf_location=SEED_SHELF,
                )
                for i in range(self.n["magazines"])
            ),
            batch_size=BATCH,
        )
        magazines = list(
            Magazine.objects.filter(shelf_location=SEED_SHELF).values_list("pk", flat=True)
        )
        per_magazine = max(1, self.n["issues"] // len(magazines))
        Issue.objects.bulk_create(
            (
                Issue(magazine_id=m, number=str(k + 1), year=self.today.year - k // 12)
                for m in magazines
                for k in range(per_magazine)
            ),
            batch_size=BATCH,
        )
        issues = list(
            Issue.objects.filter(magazine__shelf_location=SEED_SHELF).values_list("pk", flat=True)
        )

        last = Copy.objects.filter(library=self.library).order_by("-registration_number").first()
        number = last.registration_number if last else 0
        copies = []
        for k in range(self.n["book_copies"]):
            number += 1
            book = books[k] if k < len(books) else rng.choice(books)
            copies.append(Copy(library=self.library, book_id=book, registration_number=number))
        for k in range(self.n["issue_copies"]):
            number += 1
            issue = issues[k] if k < len(issues) else rng.choice(issues)
            copies.append(Copy(library=self.library, issue_id=issue, registration_number=number))
        Copy.objects.bulk_create(copies, batch_size=BATCH)
        self.book_copies = list(
            Copy.objects.filter(book__shelf_location=SEED_SHELF).values_list("pk", "book_id")
        )
        self.issue_copies = list(
            Copy.objects.filter(issue__magazine__shelf_location=SEED_SHELF).values_list(
                "pk", "issue_id"
            )
        )
        self.log(f"  {len(books)} books, {len(magazines)} magazines, {len(copies)} copies")

    # --- Loans ------------------------------------------------------------------------------------

    def member(self) -> int:
        """Some people borrow much more than others."""
        return self.members[int(len(self.members) * self.rng.random() ** 2)]

    def loans(self) -> None:
        self.log("loans (history)")
        rng = self.rng
        all_copies = [pk for pk, _ in self.book_copies] + [pk for pk, _ in self.issue_copies]
        staff = list(
            LibraryStaff.objects.filter(library=self.library).values_list("user_id", flat=True)
        )
        dated = manual_dates((Loan, "requested_at"))
        with dated:
            for start in range(0, self.n["history_loans"], BATCH):
                rows = []
                for _ in range(min(BATCH, self.n["history_loans"] - start)):
                    picked = self.today - timedelta(days=rng.randrange(8, 3 * 365))
                    due = picked + timedelta(days=7)
                    returned = picked + timedelta(days=rng.choice([3, 5, 6, 7, 7, 8, 10, 15]))
                    status = LoanStatus.RETURNED
                    if rng.random() < 0.08:
                        status = rng.choice([LoanStatus.CANCELLED, LoanStatus.EXPIRED])
                    done = status == LoanStatus.RETURNED
                    rows.append(
                        Loan(
                            library=self.library,
                            member_id=self.member(),
                            copy_id=rng.choice(all_copies),
                            status=status,
                            requested_at=at(picked - timedelta(days=1), rng),
                            hold_until=picked,
                            picked_up_at=at(picked, rng) if done else None,
                            picked_up_by_id=rng.choice(staff) if done else None,
                            # As at a real pickup: the rules in force are kept on the loan.
                            rule_loan_days=7 if done else None,
                            rule_renewals=1 if done else None,
                            rule_fine_days=30 if done else None,
                            due_date=due if done else None,
                            returned_at=at(returned, rng) if done else None,
                            returned_by_id=rng.choice(staff) if done else None,
                            closed_at=None if done else at(picked + timedelta(days=1), rng),
                        )
                    )
                Loan.objects.bulk_create(rows)
                if start and start % 200_000 == 0:
                    self.log(f"  {start}")

            self.log("loans (open)")
            open_count = self.n["active_loans"] + self.n["requested_loans"]
            held = rng.sample([pk for pk, _ in self.book_copies], open_count)
            per_member: dict[int, int] = {}
            rows = []
            for k, copy in enumerate(held):
                member = self.member()
                while per_member.get(member, 0) >= 5:
                    member = self.member()
                per_member[member] = per_member.get(member, 0) + 1
                if k < self.n["active_loans"]:
                    picked = self.today - timedelta(days=rng.randrange(0, 10))
                    rows.append(
                        Loan(
                            library=self.library,
                            member_id=member,
                            copy_id=copy,
                            status=LoanStatus.ACTIVE,
                            requested_at=at(picked - timedelta(days=1), rng),
                            hold_until=picked,
                            picked_up_at=at(picked, rng),
                            picked_up_by_id=rng.choice(staff),
                            rule_loan_days=7,
                            rule_renewals=1,
                            rule_fine_days=30,
                            due_date=picked + timedelta(days=rng.choice([7, 7, 7, 14])),
                        )
                    )
                else:
                    rows.append(
                        Loan(
                            library=self.library,
                            member_id=member,
                            copy_id=copy,
                            status=LoanStatus.REQUESTED,
                            requested_at=timezone.now() - timedelta(hours=rng.randrange(20)),
                            hold_until=self.today + timedelta(days=1),
                        )
                    )
            Loan.objects.bulk_create(rows, batch_size=BATCH)
        self.held_copies = set(held)

    def fines(self) -> None:
        self.log("fines")
        rng = self.rng
        late = list(
            Loan.objects.filter(
                library=self.library,
                status=LoanStatus.RETURNED,
                member__email__iendswith=f"@{SEED_DOMAIN}",
            )
            .order_by("?")
            .values_list("pk", "member_id", "returned_at")[: self.n["fines"]]
        )
        shares = [
            (FineStatus.OPEN, 0.14),
            (FineStatus.PENDING, 0.03),
            (FineStatus.PAID, 0.73),
            (FineStatus.WAIVED, 0.10),
        ]
        rows = []
        with manual_dates((Fine, "created_at")):
            for pk, member, returned in late:
                status = rng.choices([s for s, _ in shares], [w for _, w in shares])[0]
                days = rng.randint(1, 20)
                amount = Decimal(min(50, days * 50 / 30)).quantize(Decimal("0.01"))
                closed = status in (FineStatus.PAID, FineStatus.WAIVED)
                rows.append(
                    Fine(
                        library=self.library,
                        member_id=member,
                        loan_id=pk,
                        reason=FineReason.LATE,
                        days_late=days,
                        late_fee=amount,
                        amount=amount,
                        status=status,
                        created_at=returned,
                        paid_at=returned + timedelta(days=2) if status == FineStatus.PAID else None,
                        payment_method=PaymentMethod.PIX if status == FineStatus.PAID else "",
                        waive_reason="Primeira vez" if status == FineStatus.WAIVED else "",
                        closed_at=returned + timedelta(days=2) if closed else None,
                    )
                )
            Fine.objects.bulk_create(rows, batch_size=BATCH)

    def reservations(self) -> None:
        self.log("waiting lines")
        rng = self.rng
        busy_books = list({book for pk, book in self.book_copies if pk in self.held_copies})
        seen = set()
        rows = []
        with manual_dates((Reservation, "created_at")):
            while len(rows) < self.n["reservations"]:
                member, book = self.member(), rng.choice(busy_books)
                if (member, book) in seen:
                    continue
                seen.add((member, book))
                rows.append(
                    Reservation(
                        library=self.library,
                        member_id=member,
                        book_id=book,
                        created_at=timezone.now() - timedelta(hours=rng.randrange(24 * 20)),
                    )
                )
            Reservation.objects.bulk_create(rows, batch_size=BATCH)

    # --- Audit log --------------------------------------------------------------------------------

    def audit(self) -> None:
        self.log("audit log")
        rng = self.rng
        with manual_dates((AuditEvent, "created_at")):
            for start in range(0, self.n["audit_events"], BATCH):
                rows = []
                for _ in range(min(BATCH, self.n["audit_events"] - start)):
                    action = rng.choice(AUDIT_ACTIONS)
                    rows.append(
                        AuditEvent(
                            created_at=timezone.now() - timedelta(minutes=rng.randrange(525_600)),
                            actor_id=self.member(),
                            action=action,
                            library=None if action.startswith("auth.") else self.library,
                            target_type="loan" if action.startswith("loans.") else "",
                            target_id=str(rng.randrange(1, 1_000_000)),
                            ip_address=f"10.0.{rng.randrange(256)}.{rng.randrange(1, 255)}",
                            user_agent="Mozilla/5.0 (seed)",
                            metadata={"seed": True},
                        )
                    )
                AuditEvent.objects.bulk_create(rows)
                if start and start % 200_000 == 0:
                    self.log(f"  {start}")

    # --- Removal ----------------------------------------------------------------------------------

    def remove(self, library: Library) -> None:
        people = User.objects.filter(email__iendswith=f"@{SEED_DOMAIN}")
        ids = list(people.values_list("pk", flat=True))
        self.log(f"removing {len(ids)} people and their data")
        with transaction.atomic(), connection.cursor() as cursor:
            # Audit events are append-only in the app: the seeded ones go with raw SQL.
            cursor.execute("DELETE FROM audit_auditevent WHERE metadata @> '{\"seed\": true}'")
            seed_copies = Copy.objects.filter(
                Q(book__shelf_location=SEED_SHELF) | Q(issue__magazine__shelf_location=SEED_SHELF)
            )
            loans = Loan.objects.filter(member_id__in=ids) | Loan.objects.filter(
                copy__in=seed_copies
            )
            Fine.objects.filter(loan__in=loans).delete()
            Reservation.objects.filter(member_id__in=ids).delete()
            Reservation.objects.filter(book__shelf_location=SEED_SHELF).delete()
            Reservation.objects.filter(issue__magazine__shelf_location=SEED_SHELF).delete()
            loans.delete()
            seed_copies.delete()
            Issue.objects.filter(magazine__shelf_location=SEED_SHELF).delete()
            Book.genres.through.objects.filter(book__shelf_location=SEED_SHELF).delete()
            Book.objects.filter(shelf_location=SEED_SHELF).delete()
            Magazine.objects.filter(shelf_location=SEED_SHELF).delete()
            for model in (LibraryCard, LibraryMember, LibraryStaff, MembershipRequest, Consent):
                model.objects.filter(user_id__in=ids).delete()
            Guardian.objects.filter(minor_id__in=ids).delete()
            cursor.execute(
                "DELETE FROM audit_auditevent WHERE actor_id = ANY(%s)", [ids]
            )  # e.g. logins made during a load test
            people.delete()
        self.log("removed")
