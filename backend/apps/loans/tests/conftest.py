import pytest

from apps.catalog import services as catalog
from apps.catalog.models import Book
from apps.libraries.models import StaffRole
from apps.libraries.tests.factories import give_role, make_library, make_member, make_person


@pytest.fixture
def library():
    return make_library()


@pytest.fixture
def worker(library):
    person = make_person(0)
    give_role(person, library, StaffRole.WORKER)
    return person


@pytest.fixture
def member(library):
    person = make_person(1)
    make_member(person, library)
    return person


@pytest.fixture
def book(library):
    book = Book.objects.create(library=library, title="Dom Casmurro", age_rating="L")
    catalog.add_copies(book, 2)
    return book
