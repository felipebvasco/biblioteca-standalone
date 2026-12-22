"""A small, realistic library for trying the app by hand (development only).

    manage.py seed_demo            # once, on a library without the demo yet
    manage.py seed_demo --covers   # also fetch covers from Open Library (internet)

Creates an owner, a manager and a desk worker, members in the situations worth trying (a
loan on time, a request to pick up, an overdue loan and an unpaid fine, a staff block, a
minor approved and one waiting, two people in a waiting line, a fine paid online awaiting
confirmation, someone who has not accepted the documents yet), about 110 real titles and 5
magazines, and six months of loan history for the dashboard. Everyone has the password
DEMO_PASSWORD and an email at DEMO_DOMAIN (in development those emails land in Mailpit).

Not for an installation in use. To start over: `docker compose down -v`, `docker compose up`,
then this command again (it creates the library too when there is none).
"""

import random
from datetime import timedelta

import requests
from django.conf import settings
from django.contrib.auth.hashers import make_password
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models import Min
from django.utils import timezone

from apps.accounts.models import Guardian, GuardianRelationship, User
from apps.catalog import covers
from apps.catalog import services as catalog
from apps.catalog.models import Book, Copy, Genre
from apps.core.demo_data import BOOKS, COVER_SKIP, MAGAZINES, REFERENCE, DemoBook
from apps.core.management.commands.seed_mass import at, manual_dates
from apps.fines import services as fines
from apps.fines.models import Fine
from apps.legal.models import Consent
from apps.legal.services import current_documents
from apps.libraries import blocks, member_totals
from apps.libraries import services as libraries
from apps.libraries.models import (
    Library,
    LibraryMember,
    LibraryStaff,
    MembershipRequest,
    StaffRole,
)
from apps.libraries.schedule import next_open_day
from apps.libraries.serializers import LibraryRegistrationSerializer
from apps.loans import services as loans
from apps.loans.models import Loan, LoanRuleProfile, LoanStatus
from apps.privacy.models import DataProtectionOfficer

DEMO_PASSWORD = "Demo#2026!"  # noqa: S105 - demo data only, printed on purpose
DEMO_DOMAIN = "biblioteca-demo.example"
SHELVES = {
    "Infantil": "Infantil",
    "Juvenil": "Juvenil",
    "Quadrinhos": "Quadrinhos",
    "Poesia": "Literatura brasileira",
    "Didático": "Referência",
}

# (key, name, age): the people of the demo, in the order shown at the end.
PEOPLE = [
    ("owner", "Olívia Martins", 45),
    ("manager", "Marcos Lima", 38),
    ("worker", "Juliana Souza", 29),
    ("ana", "Ana Beatriz Costa", 31),
    ("bruno", "Bruno Henrique Alves", 42),
    ("carla", "Carla Ribeiro", 27),
    ("diego", "Diego Fernandes", 16),
    ("elisa", "Elisa Moraes", 15),
    ("fabio", "Fábio Nogueira", 35),
    ("gabriela", "Gabriela Rocha", 23),
    ("igor", "Igor Santos", 52),
    ("laura", "Laura Pinto", 60),
]
# Members with only a loan history, so Membros and the dashboard are not empty.
EXTRA = [
    "Paulo Mendes",
    "Renata Carvalho",
    "Sérgio Teixeira",
    "Tânia Barros",
    "Vinícius Araújo",
    "Beatriz Cardoso",
    "Rafael Dias",
    "Camila Freitas",
    "Lucas Monteiro",
    "Patrícia Duarte",
    "Henrique Batista",
    "Mariana Lopes",
    "Eduardo Pires",
    "Fernanda Castro",
    "Gustavo Melo",
    "Isabela Ramos",
    "Thiago Correia",
    "Larissa Vieira",
    "Rodrigo Farias",
    "Natália Moreira",
]


def demo_cpf(n: int) -> str:
    """A valid CPF from a sequence number, apart from the load-test ones."""
    digits = [int(d) for d in f"{300_000_000 + n:09d}"]
    for length in (9, 10):
        total = sum(d * w for d, w in zip(digits, range(length + 1, 1, -1), strict=False))
        rest = (total * 10) % 11
        digits.append(0 if rest == 10 else rest)
    return "".join(map(str, digits))


def formatted(cpf: str) -> str:
    return f"{cpf[:3]}.{cpf[3:6]}.{cpf[6:9]}-{cpf[9:]}"


class Command(BaseCommand):
    help = "Create a small demo library with real titles and test accounts (development only)."

    def add_arguments(self, parser):
        parser.add_argument(
            "--covers", action="store_true", help="Fetch covers from Open Library (internet)."
        )
        parser.add_argument("--seed", type=int, default=7)
        parser.add_argument(
            "--yes",
            action="store_true",
            help="Run even though the library already has staff or members of its own.",
        )

    def handle(self, *args, covers: bool, seed: int, yes: bool, **options):
        # Its owner, manager and worker share a published password: never on a real server.
        if not settings.DEBUG:
            raise CommandError("seed_demo only runs in development (DJANGO_DEBUG=True).")
        if User.objects.filter(email__iendswith=f"@{DEMO_DOMAIN}").exists():
            raise CommandError("The demo is already here. To start over: docker compose down -v.")
        others = LibraryStaff.objects.count() + LibraryMember.objects.count()
        if others and not yes:
            raise CommandError(
                f"The library already has {others} staff roles or memberships. The demo is for an "
                "empty development database; add --yes to add it anyway."
            )
        self.rng = random.Random(seed)  # noqa: S311 - demo data, not security
        self.today = timezone.localdate()
        self.password = make_password(DEMO_PASSWORD)
        with transaction.atomic():
            self.library = self.ensure_library()
            self.people()
            self.catalog()
            self.history()
            self.backdate_members()
            self.situations()
            member_totals.rebuild()
        if covers:
            self.fetch_covers()
        self.report()

    # --- Library and people ------------------------------------------------------------------

    def ensure_library(self) -> Library:
        library = Library.objects.first()
        if library:
            return library
        serializer = LibraryRegistrationSerializer(
            data={
                "name": "Biblioteca Comunitária Jardim das Letras",
                "cnpj": "11222333000181",
                "phone": "1133334444",
                "email": f"contato@{DEMO_DOMAIN}",
                "cep": "01310100",
                "street": "Avenida Paulista",
                "number": "1000",
                "neighborhood": "Bela Vista",
                "city": "São Paulo",
                "state": "SP",
            }
        )
        serializer.is_valid(raise_exception=True)
        return serializer.save()

    def user(self, n: int, name: str, age: int) -> User:
        born = self.today.replace(year=self.today.year - age) - timedelta(days=40 + n)
        first = name.split()[0].lower()
        for accented, plain in zip("áéíóúâêôãõç", "aeiouaeoaoc", strict=True):
            first = first.replace(accented, plain)
        return User.objects.create(
            cpf=demo_cpf(n),
            full_name=name,
            email=f"{first}.{n}@{DEMO_DOMAIN}",
            password=self.password,
            birth_date=born,
            phone=f"1198765{n:04d}",
            cep="01310100",
            street="Avenida Paulista",
            number=str(100 + n),
            neighborhood="Bela Vista",
            city="São Paulo",
            state="SP",
            email_verified_at=timezone.now(),
        )

    def people(self) -> None:
        self.p: dict[str, User] = {}
        for n, (key, name, age) in enumerate(PEOPLE, start=1):
            self.p[key] = self.user(n, name, age)
        for role, key in (
            (StaffRole.OWNER, "owner"),
            (StaffRole.MANAGER, "manager"),
            (StaffRole.WORKER, "worker"),
        ):
            LibraryStaff.objects.create(library=self.library, user=self.p[key], role=role)
        for key in ("diego", "elisa"):
            Guardian.objects.create(
                minor=self.p[key],
                full_name=f"Responsável de {self.p[key].get_short_name()}",
                cpf=demo_cpf(900 + len(key)),
                phone="11988887777",
                email=f"responsavel.{key}@{DEMO_DOMAIN}",
                relationship=GuardianRelationship.MOTHER,
            )
        # Juliana is staff and also a member: she switches between the two areas ("Acessar como").
        members = ["worker", "ana", "bruno", "carla", "fabio", "gabriela", "igor", "laura"]
        for key in members:
            libraries.join_library(self.p[key], self.library)
        request = libraries.join_library(self.p["diego"], self.library)
        libraries.approve_request(request, self.p["worker"], guardian_authorized=True)
        libraries.join_library(self.p["elisa"], self.library)  # stays waiting for approval
        self.extra = []
        for k, name in enumerate(EXTRA):
            person = self.user(100 + k, name, self.rng.randint(19, 75))
            libraries.join_library(person, self.library)
            self.extra.append(person)
        # An existing library may already have named one.
        DataProtectionOfficer.objects.get_or_create(
            library=self.library,
            defaults={
                "name": "Renato Prado",
                "email": f"encarregado@{DEMO_DOMAIN}",
                "phone": "1133335555",
            },
        )
        documents = current_documents()
        everyone = [u for key, u in self.p.items() if key != "igor"] + self.extra
        Consent.objects.bulk_create(
            Consent(user=person, document=doc) for person in everyone for doc in documents
        )

    # --- Catalog -----------------------------------------------------------------------------

    def create(self, item: DemoBook, genres: dict[str, Genre], **extra) -> Book:
        shelf = next((SHELVES[g] for g in item.genres if g in SHELVES), None)
        return catalog.create_book(
            self.library,
            created_by=self.p["owner"],
            genres=[genres[g] for g in item.genres if g in genres],
            copies=item.copies,
            title=item.title,
            authors=item.authors,
            year=item.year,
            synopsis=item.synopsis,
            age_rating=item.rating,
            language="Português",
            shelf_location=shelf or ("Ficção" if item.year else ""),
            **extra,
        )

    def catalog(self) -> None:
        genres = {g.name_pt: g for g in Genre.objects.filter(library__isnull=True)}
        self.books = {item.title: self.create(item, genres) for item in BOOKS}
        reference = LoanRuleProfile.objects.create(
            library=self.library, name="Obras de referência", local_only=True
        )
        for item in REFERENCE:
            self.create(item, genres, rule_profile=reference)
        for title, publisher, rating, kinds, issues in MAGAZINES:
            magazine = catalog.create_magazine(
                self.library,
                created_by=self.p["owner"],
                genres=[genres[g] for g in kinds if g in genres],
                title=title,
                publisher=publisher,
                age_rating=rating,
                shelf_location="Periódicos",
            )
            for number, year in issues:
                catalog.create_issue(magazine, copies=2, number=number, year=year)

    # --- Six months of returned loans (dashboard, Membros, most borrowed) --------------------

    def history(self) -> None:
        rng = self.rng
        readers = [self.p[k] for k in ("ana", "bruno", "carla", "fabio", "gabriela", "laura")]
        readers += self.extra
        # Popular titles come up more often, as in a real library.
        copies = list(Copy.objects.filter(book__isnull=False).values_list("pk", flat=True))
        weights = [1 + (k % 7 == 0) * 6 for k in range(len(copies))]
        staff = [self.p["worker"].pk, self.p["manager"].pk]
        rows = []
        for _ in range(420):
            picked = self.today - timedelta(days=rng.randrange(8, 180))
            returned = picked + timedelta(days=rng.choice([4, 6, 7, 7, 9, 12, 14]))
            rows.append(
                Loan(
                    library=self.library,
                    member=rng.choice(readers),
                    copy_id=rng.choices(copies, weights)[0],
                    status=LoanStatus.RETURNED,
                    requested_at=at(picked - timedelta(days=1), rng),
                    hold_until=picked,
                    picked_up_at=at(picked, rng),
                    picked_up_by_id=rng.choice(staff),
                    rule_loan_days=14,
                    rule_renewals=1,
                    rule_fine_days=30,
                    due_date=picked + timedelta(days=14),
                    returned_at=at(returned, rng),
                    returned_by_id=rng.choice(staff),
                )
            )
        with manual_dates((Loan, "requested_at")):
            Loan.objects.bulk_create(rows)

    def backdate_members(self) -> None:
        """Everyone joined before their first loan of the history (Membros shows "Membro desde"),
        from a few weeks to about two years before it, as in a library that has been running."""
        first = {
            row["member"]: row["first"]
            for row in Loan.objects.filter(library=self.library)
            .values("member")
            .annotate(first=Min("picked_up_at"))
        }
        now = timezone.now()
        for membership in LibraryMember.objects.filter(library=self.library).order_by("pk"):
            start = first.get(membership.user_id) or now
            joined = start - timedelta(days=self.rng.randint(20, 700))
            LibraryMember.objects.filter(pk=membership.pk).update(joined_at=joined)
            User.objects.filter(pk=membership.user_id, date_joined__gt=joined).update(
                date_joined=joined
            )

    # --- The situations to try ---------------------------------------------------------------

    def borrow(self, key: str, title: str, *, days_ago: int = 0) -> Loan:
        """Request and pick up, then move the pickup back `days_ago` days."""
        loan = loans.request_loan(self.p[key], self.books[title])
        loan = loans.confirm_pickup(loan.pk, self.library, by=self.p["worker"], condition="good")
        if days_ago:
            length = (loan.due_date - self.today).days
            loan.picked_up_at = timezone.now() - timedelta(days=days_ago)
            # As at the counter: a due date never falls on a day the library is closed.
            loan.due_date = next_open_day(
                self.library, self.today - timedelta(days=days_ago) + timedelta(days=length)
            )
            loan.save(update_fields=["picked_up_at", "due_date"])
        return loan

    def overdue(self, loan: Loan, days_late: int) -> Loan:
        loan.due_date = self.today - timedelta(days=days_late)
        loan.picked_up_at = timezone.now() - timedelta(days=days_late + 14)
        loan.save(update_fields=["picked_up_at", "due_date"])
        return loan

    def give_back(self, loan: Loan) -> Fine:
        loans.register_return(loan.pk, self.library, by=self.p["worker"], condition="good")
        return Fine.objects.get(loan=loan)

    def situations(self) -> None:
        # Ana: a book on loan (on time) and a request waiting for pickup.
        self.borrow("ana", "Torto Arado", days_ago=3)
        loans.request_loan(self.p["ana"], self.books["Duna"])
        # Bruno: one loan 6 days late, and an unpaid fine for an earlier late return.
        late = self.borrow("bruno", "1984")
        earlier = self.borrow("bruno", "Fahrenheit 451")
        self.overdue(late, 6)
        self.overdue(earlier, 4)
        self.give_back(earlier)
        # Laura: a fine paid online, waiting for the desk to confirm it.
        laura = self.overdue(self.borrow("laura", "O Hobbit"), 3)
        fines.pay_online(self.give_back(laura))
        # Gabriela holds the only copy of the first Harry Potter; Fábio and Ana wait in line.
        self.borrow("gabriela", "Harry Potter e a Pedra Filosofal", days_ago=5)
        loans.reserve(self.p["fabio"], self.books["Harry Potter e a Pedra Filosofal"])
        loans.reserve(self.p["ana"], self.books["Harry Potter e a Pedra Filosofal"])
        # Diego (16) has a loan; Carla is blocked by the desk for 15 days.
        self.borrow("diego", "Percy Jackson e o Ladrão de Raios", days_ago=2)
        blocks.block_member(
            self.library,
            self.p["carla"],
            by=self.p["worker"],
            reason="Devolveu O Cortiço com páginas arrancadas. Procure o balcão.",
            ends_on=self.today + timedelta(days=15),
        )

    # --- Covers (optional, from the internet) ------------------------------------------------

    def fetch_covers(self) -> None:
        """Open Library's search by title and author; a title without a match keeps no cover.
        Only the title and author are sent."""
        found = 0
        books = Book.objects.filter(cover="", created_by=self.p["owner"])
        for book in books.exclude(title__in=COVER_SKIP):
            params = {"title": book.title, "author": book.authors.split(";")[0]}
            try:
                response = requests.get(
                    "https://openlibrary.org/search.json",
                    params={**params, "limit": 1, "fields": "cover_i"},
                    timeout=10,
                )
                response.raise_for_status()
                docs = response.json().get("docs") or []
                cover_id = docs[0].get("cover_i") if docs else None
                if not cover_id:
                    continue
                # The app's own cover download: public HTTPS only, resized to a JPEG.
                jpeg = covers.download(f"https://covers.openlibrary.org/b/id/{cover_id}-L.jpg")
                book.cover.save(f"book-{book.pk}.jpg", covers.as_file(jpeg, f"book-{book.pk}"))
                found += 1
            except (requests.RequestException, covers.InvalidImage, ValueError):
                continue
        self.stdout.write(f"covers: {found} found")

    # --- What to log in with -----------------------------------------------------------------

    def report(self) -> None:
        self.stdout.write(self.style.SUCCESS(f"Demo ready in {self.library.name}."))
        self.stdout.write(f"Password for everyone: {DEMO_PASSWORD}")
        for key, name, _age in PEOPLE:
            self.stdout.write(f"  {key:9} {formatted(self.p[key].cpf)}  {name}")
        pending = MembershipRequest.objects.filter(user=self.p["elisa"]).exists()
        self.stdout.write(f"  (Elisa's membership request waiting: {pending})")
