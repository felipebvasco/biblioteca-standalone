import django.contrib.postgres.indexes
import django.db.models.functions.text
from django.db import migrations, models


def trigram(model_name: str, field: str, name: str) -> migrations.AddIndex:
    return migrations.AddIndex(
        model_name=model_name,
        index=django.contrib.postgres.indexes.GinIndex(
            django.contrib.postgres.indexes.OpClass(
                django.db.models.functions.text.Upper(field), name="gin_trgm_ops"
            ),
            name=name,
        ),
    )


class Migration(migrations.Migration):
    dependencies = [
        ("accounts", "0007_search_indexes"),  # creates the pg_trgm extension
        ("catalog", "0009_book_rule_profile_magazine_rule_profile"),
    ]

    operations = [
        migrations.AddIndex(
            model_name="book",
            index=models.Index(fields=["title", "id"], name="catalog_book_title_order"),
        ),
        trigram("book", "title", "catalog_book_title_trgm"),
        trigram("book", "subtitle", "catalog_book_subtitle_trgm"),
        trigram("book", "authors", "catalog_book_authors_trgm"),
        trigram("book", "publisher", "catalog_book_publisher_trgm"),
        trigram("magazine", "title", "catalog_magazine_title_trgm"),
    ]
