from datetime import date

from django.utils import timezone

from apps.accounts.models import User

PASSWORD = "Biblioteca#2026"

# Valid test CPFs (generated; they belong to nobody).
CPF_1 = "52998224725"
CPF_2 = "11144477735"
CPF_3 = "39053344705"


def registration_payload(**overrides) -> dict:
    from apps.legal.services import current_documents

    payload = {
        "accepted_document_ids": [doc.pk for doc in current_documents()],
        "cpf": "529.982.247-25",
        "full_name": "Maria da Silva",
        "email": "Maria@Example.com",
        "birth_date": "1990-05-20",
        "phone": "(11) 98765-4321",
        "cep": "01310-100",
        "street": "Avenida Paulista",
        "number": "1000",
        "complement": "Apto 12",
        "neighborhood": "Bela Vista",
        "city": "São Paulo",
        "state": "SP",
        "password": PASSWORD,
    }
    payload.update(overrides)
    return payload


def make_user(
    *, cpf: str = CPF_1, email: str = "maria@example.com", verified: bool = True, **extra
):
    defaults = {
        "full_name": "Maria da Silva",
        "birth_date": date(1990, 5, 20),
        "email_verified_at": timezone.now() if verified else None,
    }
    defaults.update(extra)
    return User.objects.create_user(cpf=cpf, email=email, password=PASSWORD, **defaults)
