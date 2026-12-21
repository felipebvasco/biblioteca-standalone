"""Give every current member a digital card (new members get one when they join)."""

import secrets

from django.db import migrations


def create_cards(apps, schema_editor):
    LibraryMember = apps.get_model("libraries", "LibraryMember")
    LibraryCard = apps.get_model("libraries", "LibraryCard")
    used = set(LibraryCard.objects.values_list("number", flat=True))
    has_card = set(
        LibraryCard.objects.filter(revoked_at__isnull=True).values_list("library_id", "user_id")
    )
    for member in LibraryMember.objects.filter(is_active=True):
        if (member.library_id, member.user_id) in has_card:
            continue
        number = str(secrets.randbelow(9 * 10**7) + 10**7)
        while number in used:
            number = str(secrets.randbelow(9 * 10**7) + 10**7)
        used.add(number)
        LibraryCard.objects.create(library_id=member.library_id, user_id=member.user_id, number=number)


class Migration(migrations.Migration):
    dependencies = [("libraries", "0004_librarycard")]

    operations = [migrations.RunPython(create_cards, migrations.RunPython.noop)]
