from datetime import date

from django.utils import timezone

from apps.accounts.models import User
from apps.accounts.tests.factories import PASSWORD
from apps.libraries.models import Library, LibraryMember, LibraryStaff, StaffRole

# Generated test CPFs (valid check digits; they belong to nobody).
CPFS = ["52998224725", "11144477735", "39053344705", "15350946056", "71428793860", "86288366757"]


def make_person(n: int = 0, *, complete: bool = True, **extra) -> User:
    data = {
        "full_name": f"Pessoa Teste {n}",
        "email_verified_at": timezone.now(),
    }
    if complete:
        data.update(
            birth_date=date(1990, 1, 1),
            phone="11987654321",
            cep="01310100",
            street="Avenida Paulista",
            number="1000",
            neighborhood="Bela Vista",
            city="São Paulo",
            state="SP",
        )
    data.update(extra)
    return User.objects.create_user(
        cpf=CPFS[n], email=f"pessoa{n}@example.com", password=PASSWORD, **data
    )


def make_library(name: str = "Biblioteca Central", cnpj: str = "11222333000181", **extra):
    """The installation's library (there is only one): created the first time."""
    existing = Library.objects.first()
    if existing is not None:
        # A second library cannot exist: tests about other libraries no longer apply.
        assert cnpj == existing.cnpj, "This edition has a single library."
        return existing
    data = {
        "phone": "1133334444",
        "email": "contato@biblioteca.example",
        "cep": "01310100",
        "street": "Avenida Paulista",
        "number": "500",
        "neighborhood": "Bela Vista",
        "city": "São Paulo",
        "state": "SP",
    }
    data.update(extra)
    return Library.objects.create(name=name, cnpj=cnpj, **data)


def give_role(user: User, library: Library, role: str = StaffRole.WORKER) -> LibraryStaff:
    return LibraryStaff.objects.create(user=user, library=library, role=role)


def make_member(user: User, library: Library) -> LibraryMember:
    return LibraryMember.objects.create(user=user, library=library)


LIBRARY_PAYLOAD = {
    "name": "Biblioteca do Bairro",
    "cnpj": "11.222.333/0001-81",
    "phone": "(11) 3333-4444",
    "email": "contato@bairro.example",
    "cep": "01310-100",
    "street": "Avenida Paulista",
    "number": "200",
    "complement": "",
    "neighborhood": "Bela Vista",
    "city": "São Paulo",
    "state": "SP",
}
