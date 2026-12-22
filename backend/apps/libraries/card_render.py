"""The card's QR code (SVG, for the app) and its printable PDF."""

from io import BytesIO

from django.utils import formats, timezone
from django.utils.translation import gettext as _
from reportlab.graphics import renderPDF, renderSVG
from reportlab.graphics.barcode.qr import QrCodeWidget
from reportlab.graphics.shapes import Drawing
from reportlab.lib.colors import HexColor, white
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen import canvas

from .branding import accent
from .models import LibraryCard

CARD_COLOR = HexColor("#8E5F5B")
INK = HexColor("#1F2232")


def fit(text: str, size: float, width: float, font: str = "Helvetica-Bold") -> str:
    """The text, cut with an ellipsis if it is still wider than `width` at `size`."""
    if stringWidth(text, font, size) <= width:
        return text
    while text and stringWidth(text + "…", font, size) > width:
        text = text[:-1]
    return text.rstrip() + "…"


def _qr_drawing(number: str, size: float) -> Drawing:
    # The QR holds only the card number: barcode readers type it into the desk search.
    widget = QrCodeWidget(number, barLevel="M")
    x0, y0, x1, y1 = widget.getBounds()
    drawing = Drawing(size, size, transform=[size / (x1 - x0), 0, 0, size / (y1 - y0), 0, 0])
    drawing.add(widget)
    return drawing


def qr_svg(card: LibraryCard) -> str:
    return renderSVG.drawToString(_qr_drawing(card.number, 240))


def card_pdf(card: LibraryCard) -> bytes:
    """An A4 page with the card at its real size (85.6 x 54 mm), ready to print and cut."""
    user, library = card.user, card.library
    buffer = BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=A4)
    pdf.setTitle(_("Library card - %(library)s") % {"library": library.brand_name})
    page_w, page_h = A4
    w, h = 85.6 * mm, 54 * mm
    x, y = 20 * mm, page_h - 20 * mm - h

    color = accent(library)
    pdf.setFillColor(HexColor(color) if color else CARD_COLOR)
    pdf.roundRect(x, y, w, h, 3 * mm, stroke=0, fill=1)
    name_width = w - 8 * mm
    logo = None
    if library.logo:
        try:
            with library.logo.open("rb") as f:
                logo = ImageReader(BytesIO(f.read()))
        except OSError:
            logo = None  # the file went missing: print the card without it
    if logo is not None:
        # The logo on a white tile in the top-right corner (it may be dark or transparent).
        side = 10 * mm
        logo_x, logo_y = x + w - 4 * mm - side, y + h - 4 * mm - side
        pdf.setFillColor(white)
        pdf.roundRect(logo_x, logo_y, side, side, 1.5 * mm, stroke=0, fill=1)
        pad = 0.8 * mm
        pdf.drawImage(
            logo,
            logo_x + pad,
            logo_y + pad,
            side - 2 * pad,
            side - 2 * pad,
            mask="auto",
            preserveAspectRatio=True,
            anchor="c",
        )
        name_width -= side + 3 * mm
    pdf.setFillColor(white)
    pdf.setFont("Helvetica-Bold", 6)
    pdf.drawString(x + 4 * mm, y + h - 6 * mm, "HUB DOS LIVROS")
    library_size = 10.0
    while (
        library_size > 6
        and stringWidth(library.brand_name, "Helvetica-Bold", library_size) > name_width
    ):
        library_size -= 0.5
    pdf.setFont("Helvetica-Bold", library_size)
    pdf.drawString(x + 4 * mm, y + h - 11 * mm, fit(library.brand_name, library_size, name_width))

    photo_w, photo_h = 18 * mm, 22.5 * mm
    photo_x, photo_y = x + 4 * mm, y + 5 * mm
    if user.photo:
        with user.photo.open("rb") as f:
            pdf.drawImage(ImageReader(BytesIO(f.read())), photo_x, photo_y, photo_w, photo_h)
    else:
        pdf.setStrokeColor(white)
        pdf.setDash(2, 2)
        pdf.roundRect(photo_x, photo_y, photo_w, photo_h, 2 * mm, stroke=1, fill=0)
        pdf.setDash()
        parts = user.full_name.split()
        initials = "".join(p[0] for p in (parts[:1] + parts[-1:] if len(parts) > 1 else parts))
        initials = initials.upper()
        pdf.setFont("Helvetica-Bold", 14)
        pdf.drawCentredString(photo_x + photo_w / 2, photo_y + photo_h / 2 - 5, initials)

    # The name gets its own line across the card, shrunk to fit if long.
    name_size, name_width = 11.0, w - 8 * mm
    while name_size > 6 and stringWidth(user.full_name, "Helvetica-Bold", name_size) > name_width:
        name_size -= 0.5
    pdf.setFont("Helvetica-Bold", name_size)
    pdf.drawString(x + 4 * mm, y + 33 * mm, user.full_name)

    text_x = photo_x + photo_w + 4 * mm
    pdf.setFont("Helvetica", 5.5)
    pdf.drawString(text_x, y + 23.5 * mm, _("Member number").upper())
    pdf.setFont("Helvetica-Bold", 10)
    pdf.drawString(text_x, y + 19.5 * mm, card.display_number)
    membership = user.memberships.filter(library=library).first()
    if membership:
        pdf.setFont("Helvetica", 5.5)
        pdf.drawString(text_x, y + 12 * mm, _("Member since").upper())
        pdf.setFont("Helvetica-Bold", 7.5)
        joined = formats.date_format(timezone.localdate(membership.joined_at), "SHORT_DATE_FORMAT")
        pdf.drawString(text_x, y + 8.5 * mm, joined)

    qr = 24 * mm
    pdf.setFillColor(white)
    pdf.roundRect(x + w - qr - 4 * mm, y + 5 * mm, qr, qr, 1.5 * mm, stroke=0, fill=1)
    renderPDF.draw(_qr_drawing(card.number, qr), pdf, x + w - qr - 4 * mm, y + 5 * mm)

    pdf.setFillColor(INK)
    pdf.setFont("Helvetica", 9)
    hint = _("Print at actual size, cut along the edge and show it at the desk.")
    pdf.drawString(x, y - 8 * mm, hint)
    pdf.drawString(x, y - 13 * mm, _("Blocks and other status changes are only shown in the app."))
    pdf.showPage()
    pdf.save()
    return buffer.getvalue()
