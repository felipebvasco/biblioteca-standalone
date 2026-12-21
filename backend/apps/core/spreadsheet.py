"""Spreadsheet safety for CSV and Excel exports.

Text that starts like a formula (=, +, -, @, tab, carriage return) would run as one when staff
open the file, so a member who named themselves "=HYPERLINK(...)" could plant a link or worse
(CSV/formula injection, OWASP). CSV cells get a leading apostrophe; Excel cells are stored as text.
"""

FORMULA_START = ("=", "+", "-", "@", "\t", "\r")


def is_risky(value: object) -> bool:
    return isinstance(value, str) and value.startswith(FORMULA_START)


def csv_safe(value: object) -> object:
    return f"'{value}" if is_risky(value) else value


def store_as_text(worksheet) -> None:
    """Keep every formula-looking string in an openpyxl sheet as plain text."""
    for row in worksheet.iter_rows():
        for cell in row:
            if is_risky(cell.value):
                cell.data_type = "s"
