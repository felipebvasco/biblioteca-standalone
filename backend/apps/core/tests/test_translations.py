from pathlib import Path

from django.conf import settings

PO_FILE = Path(settings.BASE_DIR) / "locale" / "pt_BR" / "LC_MESSAGES" / "django.po"


def test_no_fuzzy_or_missing_translations() -> None:
    """Fuzzy entries are skipped by gettext, so the English text would leak into the app."""
    entries = PO_FILE.read_text(encoding="utf-8").split("\n\n")[1:]  # skip the header
    fuzzy = [
        e
        for e in entries
        if any(line.startswith("#,") and "fuzzy" in line for line in e.splitlines())
    ]
    empty = [e for e in entries if e.rstrip().endswith('msgstr ""') and "msgid_plural" not in e]
    assert not fuzzy, fuzzy[:3]
    assert not empty, empty[:3]
