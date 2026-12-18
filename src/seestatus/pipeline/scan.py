"""Birden fazla siteyi paralel (global 3 site) tarar, kontrolleri calistirir ve
sonuclari DB'ye yazar. Ayrica zamani gelen retry'lari kosar."""

import asyncio
import logging
from collections import defaultdict
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from urllib.parse import urlsplit

import httpx
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from seestatus.catalog import Config, load_config
from seestatus.crawler.crawler import CrawlResult, crawl_site
from seestatus.crawler.fetcher import SiteFetcher
from seestatus.crawler.tls import SslInfo, probe_ssl_async
from seestatus.detectors.base import RECHECKS, CheckOutcome, ScanContext, run_detectors
from seestatus.lifecycle import (
    LifecycleStats,
    RecheckResult,
    apply_recheck,
    apply_scan,
    due_retries,
)
from seestatus.settings import CrawlSettings
from seestatus.store.models import Finding, Site
from seestatus.store.repo import get_or_create_site, save_crawl

SslProbe = Callable[[str], Awaitable[SslInfo]]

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
    platform: str = "unknown"
    checks: dict[str, str] = field(default_factory=dict)  # check_id -> pass/fail/...
    lifecycle: LifecycleStats | None = None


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
    config: Config | None = None,
    ssl_probe: SslProbe | None = probe_ssl_async,
    run_checks: bool = True,
) -> list[ScanSummary]:
    sem = asyncio.Semaphore(settings.global_site_concurrency)
    own_client = client is None
    client = client or make_client(settings)
    config = config or load_config()

    async def one(url: str) -> ScanSummary:
        async with sem:
            fetcher = SiteFetcher(client, settings)
            outcomes: dict[str, CheckOutcome] = {}
            platform = "unknown"
            try:
                crawl = await crawl_site(url, client, settings, fetcher)
                if run_checks:
                    ssl = await _ssl_for(crawl, url, ssl_probe)
                    ctx = ScanContext(
                        site_url=url, crawl=crawl, config=config, settings=settings,
                        fetcher=fetcher, client=client, ssl=ssl,
                    )  # fmt: skip
                    outcomes = await run_detectors(ctx)
                    platform = ctx.platform
                    crawl.request_count = fetcher.request_count
            except Exception as exc:  # bir sitenin hatasi toplu taramayi durdurmasin
                log.exception("crawl crashed for %s", url)
                now = datetime.now(UTC)
                crawl = CrawlResult(
                    start_url=url, started_at=now, finished_at=now, status="failed",
                    error=f"crash: {exc!r}"[:500],
                )  # fmt: skip
                outcomes = {}
            summary = _persist(url, crawl, outcomes, platform, config, session_factory)
            if on_done:
                on_done(summary)
            return summary

    try:
        return await asyncio.gather(*(one(u) for u in urls))
    finally:
        if own_client:
            await client.aclose()


async def _ssl_for(crawl: CrawlResult, url: str, probe: SslProbe | None) -> SslInfo | None:
    if probe is None:
        return None
    base = crawl.origin or (url if "://" in url else "https://" + url)
    parts = urlsplit(base)
    ssl_error = (crawl.error or "").startswith("ssl")
    if parts.scheme != "https" and not ssl_error:
        return None
    if not parts.hostname:
        return None
    try:
        return await probe(parts.hostname)
    except Exception as exc:  # olcum araci; tarama dusmesin
        log.warning("ssl probe failed for %s: %r", parts.hostname, exc)
        return None


def _persist(
    url: str,
    crawl: CrawlResult,
    outcomes: dict[str, CheckOutcome],
    platform: str,
    config: Config,
    session_factory: sessionmaker,
) -> ScanSummary:
    with session_factory() as session, session.begin():
        site = get_or_create_site(session, url)
        if platform != "unknown":
            site.platform = platform
        scan = save_crawl(session, site, crawl)
        stats = apply_scan(session, site, scan, outcomes, config) if outcomes else None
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
        platform=platform,
        checks={k: o.result for k, o in outcomes.items()},
        lifecycle=stats,
    )


async def run_rechecks(
    session_factory: sessionmaker,
    settings: CrawlSettings,
    config: Config | None = None,
    client: httpx.AsyncClient | None = None,
    force: bool = False,
    now: datetime | None = None,
) -> list[RecheckResult]:
    """Zamani gelen retry'lari kosar (spec §8). `force` zamani beklemeden hepsini kosar."""
    config = config or load_config()
    now = now or datetime.now(UTC)
    own_client = client is None
    client = client or make_client(settings)
    results: list[RecheckResult] = []
    try:
        with session_factory() as session, session.begin():
            by_site: dict[object, list[Finding]] = defaultdict(list)
            for f in due_retries(session, now, force):
                by_site[f.site_id].append(f)
            sites = {
                s.id: s for s in session.scalars(select(Site).where(Site.id.in_(list(by_site))))
            }
            for site_id, findings in by_site.items():
                fetcher = SiteFetcher(client, settings)  # site basina kibarlik
                for f in findings:
                    fn = RECHECKS.get(f.check_id)
                    present = None
                    if fn is not None:
                        try:
                            present = await fn(fetcher, f.target or sites[site_id].url,
                                               f.evidence, config)  # fmt: skip
                        except Exception:
                            log.exception("recheck failed for %s", f.id)
                    state = apply_recheck(f, present, config, now)
                    results.append(RecheckResult(str(f.id), f.check_id, f.target, present, state))
    finally:
        if own_client:
            await client.aclose()
    return results
