"""Cover images: downloaded once and stored by us, never shown from third-party servers
(that would send every visitor's IP address to them). Uploads and downloads are always
re-encoded, which also strips metadata such as the GPS location of a phone photo."""

import ipaddress
import socket
from io import BytesIO
from urllib.parse import urlparse

import requests
from django.core.files.base import ContentFile
from PIL import Image, UnidentifiedImageError

MAX_BYTES = 5 * 1024 * 1024
MAX_SIZE = (600, 900)
TIMEOUT_SECONDS = 6


class InvalidImage(ValueError):
    pass


def to_jpeg(raw: bytes) -> bytes:
    """Validate and normalize an image: JPEG, at most 600x900, no metadata."""
    if len(raw) > MAX_BYTES:
        raise InvalidImage("too large")
    try:
        image = Image.open(BytesIO(raw))
        image.load()
    except (UnidentifiedImageError, OSError) as exc:
        raise InvalidImage("not an image") from exc
    image = image.convert("RGB")
    image.thumbnail(MAX_SIZE)
    out = BytesIO()
    image.save(out, format="JPEG", quality=85, optimize=True)
    return out.getvalue()


def _is_public_host(host: str) -> bool:
    try:
        addresses = {info[4][0] for info in socket.getaddrinfo(host, 443)}
    except socket.gaierror:
        return False
    return all(ipaddress.ip_address(a).is_global for a in addresses)


def download(url: str) -> bytes:
    """Fetch a cover URL returned by a lookup service. Only public HTTPS hosts (no SSRF),
    checked again at every redirect (Open Library covers redirect to archive.org)."""
    for _ in range(4):
        parsed = urlparse(url)
        if parsed.scheme != "https" or not parsed.hostname or not _is_public_host(parsed.hostname):
            raise InvalidImage("refused url")
        with requests.get(url, timeout=TIMEOUT_SECONDS, stream=True, allow_redirects=False) as r:
            if r.is_redirect:
                url = requests.compat.urljoin(url, r.headers["Location"])
                continue
            r.raise_for_status()
            return to_jpeg(r.raw.read(MAX_BYTES + 1, decode_content=True))
    raise InvalidImage("too many redirects")


def as_file(jpeg: bytes, name: str) -> ContentFile:
    return ContentFile(jpeg, name=f"{name}.jpg")
