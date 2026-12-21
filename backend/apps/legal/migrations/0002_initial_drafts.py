"""Publish the draft Terms of Use and Privacy Policy (apps/legal/drafts) as version 1.

Later versions are published from the app by the library's owners, never by editing
these files: a published version is a record of what people agreed to.
"""

from pathlib import Path

from django.db import migrations

DRAFTS = Path(__file__).resolve().parent.parent / "drafts"

TITLES = {
    "terms": ("Termos de Uso", "Terms of Use"),
    "privacy": ("Política de Privacidade", "Privacy Policy"),
}


def publish_drafts(apps, schema_editor):
    LegalDocument = apps.get_model("legal", "LegalDocument")
    for kind, (title_pt, title_en) in TITLES.items():
        if LegalDocument.objects.filter(kind=kind).exists():
            continue
        LegalDocument.objects.create(
            kind=kind,
            version=1,
            title_pt=title_pt,
            title_en=title_en,
            content_pt=(DRAFTS / f"{kind}.pt-BR.md").read_text(encoding="utf-8"),
            content_en=(DRAFTS / f"{kind}.en.md").read_text(encoding="utf-8"),
        )


def remove_drafts(apps, schema_editor):
    LegalDocument = apps.get_model("legal", "LegalDocument")
    LegalDocument.objects.filter(version=1, consents__isnull=True).delete()


class Migration(migrations.Migration):
    dependencies = [("legal", "0001_initial")]

    operations = [migrations.RunPython(publish_drafts, remove_drafts)]
