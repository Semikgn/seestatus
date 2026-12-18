"""Birden fazla siteyi paralel (global 3 site) tarar ve sonuclari DB'ye yazar."""

import asyncio
import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime

import httpx
from sqlalchemy.orm import sessionmaker

from seestatus.crawler.crawler import CrawlResult, crawl_site
from seestatus.settings import CrawlSettings
from seestatus.store.repo import get_or_create_site, save_crawl

log = logging.getLogger(__name__)


@dataclass
class ScanSummary:
    site_url: str
    scan_id: str | None
    status: str
    blocker: str | None
    js_shell: bool
    thin_content: bool
    pages_fetched: int
    pages_discovered: int
    error_pages: int
    duration_s: float
    crawl_delay_s: float
    error: str | None


def make_client(settings: CrawlSettings) -> httpx.AsyncClient:
    return httpx.AsyncClient(
        http2=True,
        follow_redirects=False,
        timeout=httpx.Timeout(settings.request_timeout_s),
        headers={
            "User-Agent": settings.user_agent,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "tr-TR,tr;q=0.9,en;q=0.8",
        },
        limits=httpx.Limits(max_connections=settings.global_site_concurrency * 2),
    )


async def run_scans(
    urls: list[str],
    session_factory: sessionmaker,
    settings: CrawlSettings,
    on_done: Callable[[ScanSummary], None] | None = None,
    client: httpx.AsyncClient | None = None,
) -> list[ScanSummary]:
    sem = asyncio.Semaphore(settings.global_site_concurrency)
    own_client = client is None
    client = client or make_client(settings)

    async def one(url: str) -> ScanSummary:
        async with sem:
            try:
                crawl = await crawl_site(url, client, settings)
            except Exception as exc:  # bir sitenin hatasi toplu taramayi durdurmasin
                log.exception("crawl crashed for %s", url)
                now = datetime.now(UTC)
                crawl = CrawlResult(
                    start_url=url, started_at=now, finished_at=now, status="failed",
                    error=f"crash: {exc!r}"[:500],
                )  # fmt: skip
            summary = _persist(url, crawl, session_factory)
            if on_done:
                on_done(summary)
            return summary

    try:
        return await asyncio.gather(*(one(u) for u in urls))
    finally:
        if own_client:
            await client.aclose()


def _persist(url: str, crawl: CrawlResult, session_factory: sessionmaker) -> ScanSummary:
    with session_factory() as session, session.begin():
        site = get_or_create_site(session, url)
        scan = save_crawl(session, site, crawl)
        scan_id = str(scan.id)
        site_url = site.url
    error_pages = sum(1 for p in crawl.pages if p.fetch.error or (p.fetch.status or 0) >= 400)
    return ScanSummary(
        site_url=site_url,
        scan_id=scan_id,
        status=crawl.status,
        blocker=crawl.blocker,
        js_shell=crawl.js_shell,
        thin_content=crawl.thin_content,
        pages_fetched=len(crawl.pages),
        pages_discovered=crawl.discovered,
        error_pages=error_pages,
        duration_s=crawl.duration_s,
        crawl_delay_s=crawl.crawl_delay_s,
        error=crawl.error,
    )
