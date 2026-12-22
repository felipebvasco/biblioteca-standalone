"""A library's own look: display name, one primary color and a logo.

The palette is derived from the single color chosen, like the frontend preview does
(frontend/src/utils/palette.ts mirrors this file; tests pin both to the same values):
ten shades from light to dark, with the chosen color as shade 6, and the shade each
mode uses picked so its text passes WCAG AA (4.5:1). A color is never refused: a
shade of it that passes is used instead.
"""

from io import BytesIO

from django.core.cache import cache
from django.core.files.base import ContentFile
from django.db import transaction
from django.http import HttpRequest
from django.utils.translation import gettext_lazy as _
from PIL import Image, ImageDraw, ImageOps, UnidentifiedImageError

from apps.audit.log import record
from apps.audit.models import Action
from apps.core.mail import app_link

from .models import Library
from .services import RuleViolation

WHITE = "#FFFFFF"
INK = "#1F2232"  # dark-mode background and the text on light fills
# The app's real backgrounds (theme.ts): links in the library color sit on these too.
LIGHT_BACKGROUND = "#FDE8E9"  # light body, the darkest light surface
DARK_SURFACE = "#2A2E42"  # dark cards, the lightest dark surface
AA = 4.5
# The theme's autoContrast puts dark text on dark-mode primary fills (it decides from the Hub
# palette, whose dark shade is bright); a shade brighter than this reads well with it.
LUMINANCE_THRESHOLD = 0.3
TINTS = (0.92, 0.82, 0.62, 0.42, 0.22, 0.1)  # toward white: shades 0-5
SHADES = (0.18, 0.34, 0.5)  # toward black: shades 7-9
BASE = 6

LOGO_MAX_BYTES = 1024 * 1024
LOGO_MIN_SIDE = 64
LOGO_SIDE = 512
# Enough for any real logo; larger pictures would cost too much memory to decode.
LOGO_MAX_SIDE = 4096


def _rgb(color: str) -> tuple[int, int, int]:
    n = int(color[1:], 16)
    return (n >> 16) & 255, (n >> 8) & 255, n & 255


def _hex(rgb) -> str:
    return "#" + "".join(f"{max(0, min(255, round(v))):02X}" for v in rgb)


def mix(color: str, other: str, amount: float) -> str:
    a, b = _rgb(color), _rgb(other)
    return _hex(x + (y - x) * amount for x, y in zip(a, b, strict=True))


def luminance(color: str) -> float:
    def channel(v: int) -> float:
        v /= 255
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4

    r, g, b = (channel(v) for v in _rgb(color))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a: str, b: str) -> float:
    la, lb = luminance(a), luminance(b)
    return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)


def _light_ok(color: str) -> bool:
    # White text on the button, and the color as link text on the light backgrounds.
    return contrast(color, WHITE) >= AA and contrast(color, LIGHT_BACKGROUND) >= AA


def _dark_ok(color: str) -> bool:
    # Dark text on the button (so it must be bright enough for Mantine to pick dark text),
    # and the color as link text on the dark background.
    return (
        contrast(color, INK) >= AA
        and contrast(color, DARK_SURFACE) >= AA
        and luminance(color) > LUMINANCE_THRESHOLD
    )


def palette(color: str) -> dict:
    """{"shades": [10 hex], "light": index, "dark": index, "adjusted": bool}."""
    shades = [mix(color, WHITE, t) for t in TINTS] + [color]
    shades += [mix(color, "#000000", t) for t in SHADES]
    light = next((i for i in range(BASE, 10) if _light_ok(shades[i])), None)
    if light is None:
        # Very bright colors: darken the last shade until white text passes.
        step = SHADES[-1]
        while not _light_ok(shades[9]) and step < 0.95:
            step += 0.05
            shades[9] = mix(color, "#000000", step)
        light = 9
    dark = next((i for i in range(4, -1, -1) if _dark_ok(shades[i])), 0)
    return {"shades": shades, "light": light, "dark": dark, "adjusted": light != BASE}


def logo_url(library: Library, *, absolute: bool = False) -> str | None:
    if not library.logo:
        return None
    path = f"/api/library/logo/?v={library.logo_version}"
    return app_link(path) if absolute else path


def favicon_url(library: Library) -> str | None:
    if not library.logo:
        return None
    return f"/api/library/favicon.png?v={library.logo_version}"


FAVICON_SIZES = (32, 180)  # the browser tab; phones' home screen (apple-touch-icon)


def favicon_png(library: Library, size: int) -> bytes:
    """The logo on a white rounded square, as in the header (logos may be dark or transparent),
    for the browser tab. Computed from the stored logo (at most 512 px), so it is cheap."""
    with library.logo.open("rb") as stored:
        logo = Image.open(stored, formats=["PNG"])
        logo.load()
    big = 512
    tile = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    mask = Image.new("L", (big, big), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, big - 1, big - 1), radius=big // 5, fill=255)
    tile.paste((255, 255, 255, 255), (0, 0), mask)
    inner = int(big * 0.84)
    logo = logo.convert("RGBA")
    logo.thumbnail((inner, inner))
    tile.alpha_composite(logo, ((big - logo.width) // 2, (big - logo.height) // 2))
    out = BytesIO()
    tile.resize((size, size), Image.Resampling.LANCZOS).save(out, format="PNG", optimize=True)
    return out.getvalue()


def cached_favicon(library: Library, size: int) -> bytes:
    """The icon is drawn once per logo version and size, then kept in the shared cache."""
    key = f"favicon:{library.pk}:{library.logo_version}:{size}"
    png = cache.get(key)
    if png is None:
        png = favicon_png(library, size)
        cache.set(key, png, 60 * 60 * 24 * 30)
    return png


def branding_data(library: Library) -> dict:
    """What the app needs to show the library's look (null palette: the Hub's own)."""
    return {
        "name": library.brand_name,
        "primary_color": library.primary_color or None,
        "palette": palette(library.primary_color) if library.primary_color else None,
        "logo_url": logo_url(library),
        "favicon_url": favicon_url(library),
    }


def accent(library: Library | None) -> str | None:
    """The library's color for white text on it (PDFs, emails), or None for the Hub's."""
    if library is None or not library.primary_color:
        return None
    p = palette(library.primary_color)
    return p["shades"][p["light"]]


# --- Saving ----------------------------------------------------------------------------------


@transaction.atomic
def save_branding(library: Library, by, request: HttpRequest | None, data: dict) -> Library:
    """data: validated display_name and primary_color ("" = back to the Hub's)."""
    library = Library.objects.select_for_update(no_key=True).get(pk=library.pk)
    changes = {
        field: [getattr(library, field) or None, data[field] or None]
        for field in ("display_name", "primary_color")
        if field in data and getattr(library, field) != data[field]
    }
    if changes:
        for field, (_before, after) in changes.items():
            setattr(library, field, after or "")
        library.save(update_fields=[*changes, "updated_at"])
        record(
            Action.LIBRARY_BRANDING_UPDATED,
            request=request,
            actor=by,
            library=library,
            target=library,
            changes=changes,
        )
    return library


def logo_png(raw: bytes) -> bytes:
    """Check an upload is a real PNG, JPEG or WebP image and re-encode it as a PNG of at
    most 512 px a side, keeping transparency and dropping metadata (EXIF, GPS)."""
    if len(raw) > LOGO_MAX_BYTES:
        raise RuleViolation("logo_too_large", str(_("Use an image up to 1 MB.")), "logo")
    format_error = RuleViolation(
        "logo_format", str(_("Use a PNG, JPG or WebP image (SVG is not accepted).")), "logo"
    )
    try:
        # Only these decoders ever see the bytes (no PSD, EPS, ICO...).
        image = Image.open(BytesIO(raw), formats=["PNG", "JPEG", "WEBP"])
        if max(image.size) > LOGO_MAX_SIDE:
            raise RuleViolation(
                "logo_too_big",
                str(_("The image is too big (at most 4096 x 4096 px).")),
                "logo",
            )
        if min(image.size) < LOGO_MIN_SIDE:
            raise RuleViolation(
                "logo_too_small", str(_("The image is too small (at least 64 x 64 px).")), "logo"
            )
        # JPEG can decode straight at a smaller size, saving memory.
        image.draft("RGB", (LOGO_SIDE, LOGO_SIDE))
        image.load()
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
        raise format_error from exc
    image = ImageOps.exif_transpose(image)
    image = image.convert("RGBA")
    image.thumbnail((LOGO_SIDE, LOGO_SIDE))
    # Drop everything but the pixels (EXIF, XMP, text chunks and the ICC profile).
    image.info = {}
    out = BytesIO()
    image.save(out, format="PNG", optimize=True)
    return out.getvalue()


@transaction.atomic
def set_logo(library: Library, by, request: HttpRequest | None, raw: bytes) -> Library:
    png = logo_png(raw)
    library = Library.objects.select_for_update(no_key=True).get(pk=library.pk)
    old = library.logo.name
    library.logo_version += 1
    library.logo.save(f"library-{library.pk}-{library.logo_version}.png", ContentFile(png), False)
    library.save(update_fields=["logo", "logo_version", "updated_at"])
    if old and old != library.logo.name:
        storage = library.logo.storage
        transaction.on_commit(lambda: storage.delete(old))
    record(Action.LIBRARY_LOGO_UPDATED, request=request, actor=by, library=library, target=library)
    return library


@transaction.atomic
def remove_logo(library: Library, by, request: HttpRequest | None) -> bool:
    library = Library.objects.select_for_update(no_key=True).get(pk=library.pk)
    if not library.logo:
        return False
    old, storage = library.logo.name, library.logo.storage
    library.logo = ""
    library.logo_version += 1
    library.save(update_fields=["logo", "logo_version", "updated_at"])
    transaction.on_commit(lambda: storage.delete(old))
    record(Action.LIBRARY_LOGO_REMOVED, request=request, actor=by, library=library, target=library)
    return True
