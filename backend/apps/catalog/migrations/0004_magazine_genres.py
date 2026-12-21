"""Magazine topics join the standard genre list (books and magazines share it)."""

from django.db import migrations

TOPICS = [
    ("Ciência", "Science"),
    ("Tecnologia", "Technology"),
    ("Esportes", "Sports"),
    ("Notícias e Atualidades", "News and current affairs"),
    ("Moda", "Fashion"),
    ("Culinária", "Cooking"),
    ("Games", "Games"),
    ("Variedades", "Entertainment"),
    ("Negócios", "Business"),
    ("Saúde", "Health"),
    ("Viagem", "Travel"),
]


def add_topics(apps, schema_editor):
    Genre = apps.get_model("catalog", "Genre")
    for name_pt, name_en in TOPICS:
        Genre.objects.get_or_create(library=None, name_pt=name_pt, defaults={"name_en": name_en})


def remove_topics(apps, schema_editor):
    Genre = apps.get_model("catalog", "Genre")
    Genre.objects.filter(
        library=None,
        name_pt__in=[pt for pt, _ in TOPICS],
        books__isnull=True,
        magazines__isnull=True,
    ).delete()


class Migration(migrations.Migration):
    dependencies = [("catalog", "0003_magazines")]

    operations = [migrations.RunPython(add_topics, remove_topics)]
