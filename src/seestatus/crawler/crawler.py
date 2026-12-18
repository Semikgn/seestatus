"""Tek bir sitenin taranmasi: kesif, sayfa cekme, engel tespiti."""

import asyncio
import hashlib
import re
import time
from collections import deque
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Literal

import httpx

from seestatus.crawler.blockers import detect_waf
from seestatus.crawler.fetcher import FetchResult, SiteFetcher
from seestatus.crawler.html import ParsedPage, parse_html
from seestatus.crawler.robots import Robots
from seestatus.crawler.sitemap import SitemapDoc, parse_sitemap
from seestatus.crawler.urls import (
    is_static,
    normalize_url,
    origin_of,
    rebase_to_origin,
    same_site,
)
from seestatus.settings import CrawlSettings

# Ana sayfa ag hatasinda (timeout, baglanti) bir kez daha denenir; gece yuku
# kaynakli tek seferlik hatalar "site cokmus" sayilmasin.
HOME_RETRY_ERRORS = ("timeout", "connect", "protocol", "refused")

FALLBACK_SITEMAPS = ("/sitemap.xml", "/sitemap_index.xml", "/wp-sitemap.xml")
_WS = re.compile(rb"\s+")

ScanStatus = Literal["running", "ok", "partial", "failed"]


@dataclass
class PageData:
    url: str
    depth: int
    source: Literal["root", "sitemap", "link"]
    fetch: FetchResult
    parsed: ParsedPage | None

    @property
    def content_hash(self) -> str | None:
        if self.parsed is not None:
            return self.parsed.text_hash
        if not self.fetch.body:
            return None
        return hashlib.sha256(_WS.sub(b" ", self.fetch.body).strip()).hexdigest()


@dataclass
class CrawlResult:
    start_url: str
    started_at: datetime
    status: ScanStatus = "running"
    origin: str | None = None
    finished_at: datetime | None = None
    duration_s: float = 0.0
    error: str | None = None
    blocker: str | None = None
    js_shell: bool = False
    thin_content: bool = False
    robots: Robots | None = None
    crawl_delay_s: float = 0.0
    sitemap_sources: list[str] = field(default_factory=list)
    sitemap_url_count: int = 0
    sitemap_urls: list[str] = field(default_factory=list)
    home_attempts: int = 0
    pages: list[PageData] = field(default_factory=list)
    discovered: int = 0
    skipped_by_robots: int = 0
    request_count: int = 0


async def crawl_site(
    start_url: str,
    client: httpx.AsyncClient,
    settings: CrawlSettings,
    fetcher: SiteFetcher | None = None,
) -> CrawlResult:
    """Siteyi tarar. `fetcher` verilirse (detector'lar ayni kibarlik kurallariyla devam
    etsin diye) onu kullanir."""
    t0 = time.perf_counter()
    result = CrawlResult(start_url=start_url, started_at=datetime.now(UTC))
    fetcher = fetcher or SiteFetcher(client, settings)
    try:
        await _crawl(result, fetcher, settings)
    finally:
        result.request_count = fetcher.request_count
        result.finished_at = datetime.now(UTC)
        result.duration_s = round(time.perf_counter() - t0, 2)
        if result.status == "running":
            result.status = "ok"
    return result


async def _crawl(result: CrawlResult, fetcher: SiteFetcher, settings: CrawlSettings) -> None:
    ua = settings.user_agent
    start = normalize_url(_with_scheme(result.start_url))
    if start is None:
        result.status, result.error = "failed", "invalid_url"
        return

    # 1) Ana sayfa: sitenin gercek origin'i yonlendirmelerden sonra belli olur.
    home = await fetcher.fetch(start, allow_cross_origin=True)
    result.home_attempts = 1
    if home.error and home.error.startswith(HOME_RETRY_ERRORS):
        await asyncio.sleep(settings.home_retry_delay_s)
        home = await fetcher.fetch(start, allow_cross_origin=True)
        result.home_attempts = 2
    if home.error or home.status is None:
        result.status, result.error = "failed", home.error or "no_response"
        return
    origin = origin_of(home.final_url)
    result.origin = origin
    home_page = _make_page(home.final_url, 0, "root", home, origin)
    result.pages.append(home_page)

    waf = detect_waf(home.status, home.headers, home.body)
    if waf:
        result.status, result.blocker = "failed", waf
        return
    if home.rate_limited:
        result.status, result.blocker = "failed", "rate_limited"
        return
    result.js_shell = bool(home_page.parsed and home_page.parsed.js_shell)
    result.thin_content = bool(home_page.parsed and home_page.parsed.thin_content)

    # 2) robots.txt
    robots_res = await fetcher.fetch(origin + "/robots.txt", body_mode="always")
    robots = Robots.from_fetch(None if robots_res.error else robots_res.status, robots_res.body)
    result.robots = robots
    delay = robots.crawl_delay(ua)
    if delay:
        # Spec: Crawl-delay varsa o kullanilir. Varsayilandan dusukse varsayilanda kaliriz.
        fetcher.delay_s = max(fetcher.delay_s, delay)
    result.crawl_delay_s = fetcher.delay_s
    if not robots.allowed(origin + "/", ua):
        result.status, result.blocker = "partial", "robots_disallow_all"
        return

    # 3) Kesif kuyrugu
    seen: set[str] = {start, home.final_url}
    queue: deque[tuple[str, int, str]] = deque()

    def enqueue(url: str, depth: int, source: str) -> None:
        if not same_site(url, origin) or len(seen) >= settings.max_discovered:
            return
        url = rebase_to_origin(url, origin)
        if url in seen:
            return
        seen.add(url)
        if is_static(url):
            return
        if not robots.allowed(url, ua):
            result.skipped_by_robots += 1
            return
        queue.append((url, depth, source))

    sitemap_urls = await _collect_sitemap_urls(fetcher, origin, robots, settings, result)
    result.sitemap_urls = sitemap_urls
    # Navigasyon linkleri once: sayfa limiti sitemap'le dolsa bile menudeki her link
    # mutlaka cekilir (nav_404 kontrolu buna dayaniyor).
    _enqueue_links(home_page, enqueue, settings, nav_only=True)
    for u in sitemap_urls:
        enqueue(u, 1, "sitemap")
    _enqueue_links(home_page, enqueue, settings)

    # 4) Sayfalari cek
    while queue and len(result.pages) < settings.max_pages:
        url, depth, source = queue.popleft()
        r = await fetcher.fetch(url)
        seen.add(r.final_url)
        waf = detect_waf(r.status, r.headers, r.body)
        if waf:
            result.status, result.blocker = "partial", waf
            break
        if r.rate_limited:
            result.status, result.blocker = "partial", "rate_limited"
            break
        page = _make_page(url, depth, source, r, origin)
        result.pages.append(page)
        _enqueue_links(page, enqueue, settings)

    result.discovered = len(seen)


def _enqueue_links(
    page: PageData, enqueue, settings: CrawlSettings, nav_only: bool = False
) -> None:
    if page.parsed is None or page.depth >= settings.max_depth:
        return
    for link in page.parsed.links:
        if link.internal and (link.in_nav or not nav_only):
            enqueue(link.url, page.depth + 1, "link")


def _make_page(url: str, depth: int, source, r: FetchResult, origin: str) -> PageData:
    parsed = None
    if r.body and r.is_html and r.status is not None and r.status < 400:
        parsed = parse_html(r.body, r.final_url, origin)
    return PageData(url=url, depth=depth, source=source, fetch=r, parsed=parsed)


async def _collect_sitemap_urls(
    fetcher: SiteFetcher,
    origin: str,
    robots: Robots,
    settings: CrawlSettings,
    result: CrawlResult,
) -> list[str]:
    urls: dict[str, None] = {}
    pending: deque[str] = deque()
    loaded: set[str] = set()
    docs = 0

    async def load(sm_url: str) -> SitemapDoc | None:
        nonlocal docs
        n = normalize_url(sm_url)
        if n is None or n in loaded or not same_site(n, origin):
            return None
        loaded.add(n)
        docs += 1
        r = await fetcher.fetch(rebase_to_origin(n, origin), body_mode="always")
        if r.status != 200 or not r.body:
            return None
        doc = parse_sitemap(r.body)
        if doc.kind == "invalid":
            return None
        result.sitemap_sources.append(n)
        return doc

    def absorb(doc: SitemapDoc) -> None:
        if doc.kind == "index":
            pending.extend(doc.locs)
            return
        for loc in doc.locs:
            n = normalize_url(loc)
            if n and same_site(n, origin):
                urls[n] = None
                if len(urls) >= settings.max_sitemap_urls:
                    return

    declared = robots.sitemaps()
    if declared:
        pending.extend(declared)
    else:
        for path in FALLBACK_SITEMAPS:
            doc = await load(origin + path)
            if doc:
                absorb(doc)
                break

    while pending and docs < settings.max_sitemap_docs and len(urls) < settings.max_sitemap_urls:
        doc = await load(pending.popleft())
        if doc:
            absorb(doc)

    result.sitemap_url_count = len(urls)
    return list(urls)


def _with_scheme(url: str) -> str:
    url = url.strip()
    return url if "://" in url else "https://" + url
