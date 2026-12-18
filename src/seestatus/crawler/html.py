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

# (secici, URL tasiyan nitelik). Pasif ve aktif karisik icerik birlikte.
RESOURCE_SELECTORS = (
    ("img[src]", "src"),
    ("script[src]", "src"),
    ("link[rel=stylesheet][href]", "href"),
    ("iframe[src]", "src"),
    ("source[src]", "src"),
    ("video[src]", "src"),
    ("audio[src]", "src"),
    ("embed[src]", "src"),
)
TEXT_SAMPLE_CHARS = 1000


@dataclass
class Link:
    url: str
    raw: str
    text: str
    internal: bool
    in_nav: bool


@dataclass
class Image:
    url: str
    has_alt: bool  # alt="" gecerli (dekoratif gorsel); sadece hic olmayan alt sayilir


@dataclass
class Form:
    action: str  # ham deger
    method: str


@dataclass
class ParsedPage:
    title: str | None
    links: list[Link] = field(default_factory=list)
    meta_description: str | None = None
    meta_robots: str | None = None
    generator: str | None = None
    canonical: str | None = None  # normalize edilmis mutlak URL
    canonical_raw: str | None = None
    lang: str | None = None
    h1_count: int = 0
    images: list[Image] = field(default_factory=list)
    forms: list[Form] = field(default_factory=list)
    # HTTPS sayfada http:// ile yuklenen kaynaklar (img, script, stylesheet, iframe...)
    insecure_resources: list[str] = field(default_factory=list)
    favicon: str | None = None
    # Gorunur metnin basi; bakim modu ve demo icerik desenleri icin
    text_sample: str = ""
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

    meta = _meta_map(tree)
    canonical_raw = _attr(tree.css_first("link[rel=canonical][href]"), "href")
    html_node = tree.css_first("html")
    favicon = _attr(
        tree.css_first('link[rel="icon"][href], link[rel="shortcut icon"][href], '
                       'link[rel="apple-touch-icon"][href]'),
        "href",
    )  # fmt: skip

    images = []
    for img in tree.css("img"):
        src = img.attributes.get("src") or img.attributes.get("data-src")
        url = _link_url(src, base)
        if url:
            images.append(Image(url=url, has_alt="alt" in img.attributes))

    forms = [
        Form(
            action=(f.attributes.get("action") or "").strip(),
            method=(f.attributes.get("method") or "get").strip().lower(),
        )
        for f in tree.css("form")
    ]

    insecure: dict[str, None] = {}
    if page_url.startswith("https://"):
        for selector, attr in RESOURCE_SELECTORS:
            for node in tree.css(selector):
                raw = (node.attributes.get(attr) or "").strip()
                if raw.lower().startswith("http://"):
                    insecure[raw] = None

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
        meta_description=meta.get("description"),
        meta_robots=meta.get("robots"),
        generator=meta.get("generator"),
        canonical=normalize_url(canonical_raw, base) if canonical_raw else None,
        canonical_raw=canonical_raw,
        lang=((html_node.attributes.get("lang") or "").strip() or None) if html_node else None,
        h1_count=len(tree.css("h1")),
        images=images,
        forms=forms,
        insecure_resources=list(insecure),
        favicon=_link_url(favicon, base) if favicon else None,
        text_sample=text[:TEXT_SAMPLE_CHARS],
        script_count=script_count,
        visible_text_len=len(text),
        thin_content=thin,
        js_shell=thin and script_count > 0 and spa_marker,
        text_hash=hashlib.sha256(text.encode("utf-8")).hexdigest(),
    )


def _meta_map(tree: LexborHTMLParser) -> dict[str, str]:
    out: dict[str, str] = {}
    for m in tree.css("meta[name]"):
        name = (m.attributes.get("name") or "").strip().lower()
        if name and name not in out:
            out[name] = (m.attributes.get("content") or "").strip()
    return out


def _attr(node, name: str) -> str | None:
    if node is None:
        return None
    return (node.attributes.get(name) or "").strip() or None


def _link_url(raw: str | None, base: str) -> str | None:
    raw = (raw or "").strip()
    if not raw or raw.lower().startswith(SKIP_PREFIXES):
        return None
    return normalize_url(raw, base)
