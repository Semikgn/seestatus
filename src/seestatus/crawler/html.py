"""Sayfa HTML'inden link ve temel sinyalleri cikarir."""

import hashlib
from dataclasses import dataclass, field
from urllib.parse import urljoin

from selectolax.lexbor import LexborHTMLParser

from seestatus.crawler.urls import normalize_url, same_site

SKIP_PREFIXES = (
    "#", "mailto:", "tel:", "javascript:", "data:", "sms:", "whatsapp:", "callto:", "skype:",
    "viber:", "fax:",
)  # fmt: skip

# Gorunur metni bu esigin altinda kalan sayfa "ince icerik" sayilir.
THIN_TEXT_THRESHOLD = 200

# Ince icerik + bu isaretlerden biri = JS ile cizilen bos kabuk (SPA). Sadece kisa metin
# yetmez: bakim modu sayfalari ve sade sayfalar da kisadir ama HTML'leri eksiksizdir.
SPA_MOUNT_SELECTOR = (
    "#__next, #root, #app, #__nuxt, #___gatsby, #svelte, app-root, [ng-version], [data-reactroot]"
)
NOSCRIPT_JS_MARKERS = (
    "enable javascript",
    "javascript'i etkinle",
    "javascript etkin",
    "requires javascript",
)

NAV_SELECTOR = "nav a[href], header a[href], [role=navigation] a[href]"


@dataclass
class Link:
    url: str
    raw: str
    text: str
    internal: bool
    in_nav: bool


@dataclass
class ParsedPage:
    title: str | None
    links: list[Link] = field(default_factory=list)
    script_count: int = 0
    visible_text_len: int = 0
    thin_content: bool = False
    js_shell: bool = False
    # Gorunur metnin hash'i. Ham HTML'deki nonce/token gibi her yuklemede degisen
    # kisimlardan etkilenmez; "sayfa degisti mi?" karsilastirmasi bunu kullanir.
    text_hash: str = ""


def parse_html(body: bytes, page_url: str, origin: str) -> ParsedPage:
    # encoding=True: windows-1254 / iso-8859-9 gibi kodlamalar da dogru okunur.
    tree = LexborHTMLParser(body, encoding=True)

    title_node = tree.css_first("title")
    title = title_node.text(strip=True) if title_node else None

    base = page_url
    base_node = tree.css_first("base[href]")
    if base_node is not None:
        base = urljoin(page_url, (base_node.attributes.get("href") or "").strip())

    nav_urls = set()
    for a in tree.css(NAV_SELECTOR):
        url = _link_url(a.attributes.get("href"), base)
        if url:
            nav_urls.add(url)

    links: dict[str, Link] = {}
    for a in tree.css("a[href]"):
        raw = (a.attributes.get("href") or "").strip()
        url = _link_url(raw, base)
        if not url or url in links:
            continue
        links[url] = Link(
            url=url,
            raw=raw,
            text=a.text(strip=True)[:200],
            internal=same_site(url, origin),
            in_nav=url in nav_urls,
        )

    script_count = len(tree.css("script"))
    noscript_text = " ".join(n.text() for n in tree.css("noscript")).lower()
    spa_marker = tree.css_first(SPA_MOUNT_SELECTOR) is not None or any(
        m in noscript_text for m in NOSCRIPT_JS_MARKERS
    )

    for node in tree.css("script, style, noscript, template, svg"):
        node.decompose()
    raw_text = tree.body.text(separator=" ", strip=True) if tree.body else ""
    text = " ".join(raw_text.split())
    thin = len(text) < THIN_TEXT_THRESHOLD

    return ParsedPage(
        title=title,
        links=list(links.values()),
        script_count=script_count,
        visible_text_len=len(text),
        thin_content=thin,
        js_shell=thin and script_count > 0 and spa_marker,
        text_hash=hashlib.sha256(text.encode("utf-8")).hexdigest(),
    )


def _link_url(raw: str | None, base: str) -> str | None:
    raw = (raw or "").strip()
    if not raw or raw.lower().startswith(SKIP_PREFIXES):
        return None
    return normalize_url(raw, base)
