"""URL normalizasyonu ve origin yardimcilari."""

from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit, urlunsplit

STATIC_EXTENSIONS = frozenset(
    {
        ".jpg", ".jpeg", ".png", ".gif", ".webp", ".avif", ".svg", ".ico", ".bmp",
        ".css", ".js", ".mjs", ".map",
        ".woff", ".woff2", ".ttf", ".otf", ".eot",
        ".pdf", ".zip", ".rar", ".7z", ".gz", ".tar",
        ".mp4", ".webm", ".mov", ".avi", ".mp3", ".wav", ".ogg",
        ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx",
    }
)  # fmt: skip

TRACKING_PARAMS = frozenset({"gclid", "fbclid", "msclkid", "yclid", "_ga", "mc_cid", "mc_eid"})


def _is_tracking(key: str) -> bool:
    k = key.lower()
    return k.startswith("utm_") or k in TRACKING_PARAMS


def normalize_url(url: str, base: str | None = None) -> str | None:
    """Mutlak, karsilastirilabilir URL dondurur; http(s) degilse None.

    Sema ve host kucuk harfe cevrilir, varsayilan port, fragment ve izleme
    parametreleri atilir, kalan query parametreleri siralanir.
    """
    url = (url or "").strip()
    if not url:
        return None
    if base:
        url = urljoin(base, url)
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError:
        return None
    scheme = parts.scheme.lower()
    if scheme not in ("http", "https"):
        return None
    host = (parts.hostname or "").lower().rstrip(".")
    if not host:
        return None
    if ":" in host:  # IPv6
        host = f"[{host}]"
    netloc = host
    if port and not ((scheme == "http" and port == 80) or (scheme == "https" and port == 443)):
        netloc = f"{host}:{port}"
    path = parts.path or "/"
    query = sorted(
        (k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True) if not _is_tracking(k)
    )
    return urlunsplit((scheme, netloc, path, urlencode(query), ""))


def origin_of(url: str) -> str:
    parts = urlsplit(url)
    return f"{parts.scheme}://{parts.netloc}"


def _site_key(url: str) -> tuple[str, int | None]:
    parts = urlsplit(url)
    host = (parts.hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    try:
        port = parts.port
    except ValueError:
        port = None
    return host, port


def same_site(url: str, origin: str) -> bool:
    """Ayni site mi? http/https ve www farki ayni site sayilir, diger subdomain'ler sayilmaz."""
    return _site_key(url) == _site_key(origin)


def rebase_to_origin(url: str, origin: str) -> str:
    """Ayni sitedeki bir URL'yi taranan origin'in sema ve host'una tasir."""
    parts = urlsplit(url)
    o = urlsplit(origin)
    return urlunsplit((o.scheme, o.netloc, parts.path or "/", parts.query, ""))


def is_static(url: str) -> bool:
    path = urlsplit(url).path.lower()
    dot = path.rfind(".")
    if dot == -1 or "/" in path[dot:]:
        return False
    return path[dot:] in STATIC_EXTENSIONS
