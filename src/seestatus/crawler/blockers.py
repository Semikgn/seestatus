"""Taramayi engelleyen WAF / bot korumasi tespiti.

Engel bulgu degildir; ayri kaydedilir ve "taranabilen site orani" olcumunu besler.
"""

from collections.abc import Mapping

CLOUDFLARE_CHALLENGE_MARKERS = (
    "cf-chl",
    "challenge-platform",
    "just a moment",
    "attention required",
    "cf-browser-verification",
)


def detect_waf(status: int | None, headers: Mapping[str, str], body: bytes | None) -> str | None:
    if status is None:
        return None
    server = headers.get("server", "").lower()
    text = (body or b"")[:50_000].decode("utf-8", errors="ignore").lower()
    is_cloudflare = "cf-ray" in headers or "cloudflare" in server
    has_cf_challenge = any(m in text for m in CLOUDFLARE_CHALLENGE_MARKERS)

    if status in (403, 429, 503):
        if is_cloudflare and has_cf_challenge:
            return "cloudflare_challenge"
        if is_cloudflare and status == 403:
            return "cloudflare_block"
        if "sucuri" in server or "sucuri website firewall" in text:
            return "sucuri"
        if "x-iinfo" in headers or "incapsula incident" in text:
            return "imperva"
        if "akamaighost" in server and status == 403:
            return "akamai"
    elif status == 200 and is_cloudflare and "challenge-platform" in text and "cf-chl" in text:
        return "cloudflare_challenge"
    return None
