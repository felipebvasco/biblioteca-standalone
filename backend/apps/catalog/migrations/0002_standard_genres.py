"""The standard genre list shared by every library (libraries can add their own)."""

from django.db import migrations

STANDARD = [
    ("Romance", "Romance"),
    ("Aventura", "Adventure"),
    ("Policial", "Crime"),
    ("Suspense", "Thriller"),
    ("Terror", "Horror"),
    ("Fantasia", "Fantasy"),
    ("Ficção científica", "Science fiction"),
    ("Drama", "Drama"),
    ("Humor", "Humor"),
    ("Poesia", "Poetry"),
    ("Biografia", "Biography"),
    ("História", "History"),
    ("Autoajuda", "Self-help"),
    ("Religião", "Religion"),
    ("Infantil", "Children's"),
    ("Juvenil", "Young adult"),
    ("Didático", "Textbook"),
    ("Quadrinhos", "Comics"),
]


def add_genres(apps, schema_editor):
    Genre = apps.get_model("catalog", "Genre")
    for name_pt, name_en in STANDARD:
        Genre.objects.get_or_create(library=None, name_pt=name_pt, defaults={"name_en": name_en})


def remove_genres(apps, schema_editor):
    Genre = apps.get_model("catalog", "Genre")
    Genre.objects.filter(library=None, books__isnull=True).delete()


class Migration(migrations.Migration):
    dependencies = [("catalog", "0001_initial")]

    operations = [migrations.RunPython(add_genres, remove_genres)]
