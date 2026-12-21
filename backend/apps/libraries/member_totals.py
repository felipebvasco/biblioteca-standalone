"""All-time totals kept on each membership (loans picked up, places taken in a line, last
pickup), so the staff Membros page sorts 50,000 members by them without counting a million
loans on every visit. Updated by the loan services; rebuilt from the loans and lines by the
migration that added them, by seed_mass and by `manage.py rebuild_member_totals`."""

from django.db import connection

REBUILD_SQL = """
UPDATE libraries_librarymember AS m
SET loans_total = COALESCE(l.n, 0),
    last_loan_at = l.last,
    reservations_total = COALESCE(r.n, 0)
FROM libraries_librarymember AS m2
LEFT JOIN (
    SELECT library_id, member_id, COUNT(*) AS n, MAX(picked_up_at) AS last
    FROM loans_loan WHERE picked_up_at IS NOT NULL
    GROUP BY library_id, member_id
) AS l ON l.library_id = m2.library_id AND l.member_id = m2.user_id
LEFT JOIN (
    SELECT library_id, member_id, COUNT(*) AS n
    FROM loans_reservation GROUP BY library_id, member_id
) AS r ON r.library_id = m2.library_id AND r.member_id = m2.user_id
WHERE m.id = m2.id
"""


def rebuild(schema_editor=None) -> int:
    """Recount every membership's totals from the loans and lines (one statement); returns
    the number of memberships (0 when run by a migration)."""
    if schema_editor is not None:
        schema_editor.execute(REBUILD_SQL)
        return 0
    with connection.cursor() as cursor:
        cursor.execute(REBUILD_SQL)
        return cursor.rowcount
