from urllib.parse import urlsplit

from sqlalchemy import select
from sqlalchemy.orm import Session

from seestatus.crawler.crawler import CrawlResult
from seestatus.crawler.urls import normalize_url, origin_of
from seestatus.store.models import Page, Scan, Site


def site_key(url: str) -> str | None:
    """Kullanicinin girdigi adresten site anahtari (origin)."""
    url = url.strip()
    n = normalize_url(url if "://" in url else "https://" + url)
    return origin_of(n) if n else None


def get_or_create_site(session: Session, url: str) -> Site:
    key = site_key(url) or url.strip()
    site = session.scalar(select(Site).where(Site.url == key))
    if site is None:
        site = Site(url=key, label=urlsplit(key).hostname or key)
        session.add(site)
        session.flush()
    return site


def find_site(session: Session, url: str) -> Site | None:
    key = site_key(url)
    site = session.scalar(select(Site).where(Site.url == key)) if key else None
    if site is None and key:
        # www'li/www'suz ve http/https farki: host ile ara
        host = (urlsplit(key).hostname or "").removeprefix("www.")
        for candidate in session.scalars(select(Site)):
            if (urlsplit(candidate.url).hostname or "").removeprefix("www.") == host:
                return candidate
    return site


def save_crawl(session: Session, site: Site, crawl: CrawlResult) -> Scan:
    has_previous = session.scalar(select(Scan.id).where(Scan.site_id == site.id).limit(1))
    scan = Scan(
        site_id=site.id,
        kind="weekly" if has_previous else "baseline",
        started_at=crawl.started_at,
        finished_at=crawl.finished_at,
        status=crawl.status,
        pages_discovered=crawl.discovered,
        pages_fetched=len(crawl.pages),
        error=crawl.error,
        origin=crawl.origin,
        blocker=crawl.blocker,
        js_shell=crawl.js_shell,
        thin_content=crawl.thin_content,
        duration_s=crawl.duration_s,
        request_count=crawl.request_count,
        crawl_delay_s=crawl.crawl_delay_s,
        sitemap_url_count=crawl.sitemap_url_count,
        skipped_by_robots=crawl.skipped_by_robots,
    )
    session.add(scan)
    session.flush()
    for p in crawl.pages:
        f = p.fetch
        session.add(
            Page(
                scan_id=scan.id,
                url=p.url,
                final_url=f.final_url,
                status_code=f.status,
                content_type=(f.content_type or "")[:200] or None,
                content_hash=p.content_hash,
                ttfb_ms=f.ttfb_ms,
                total_ms=f.total_ms,
                bytes=f.size,
                depth=p.depth,
                fetch_error=f.error,
                source=p.source,
                redirect_hops=len(f.hops),
                redirect_loop=f.redirect_loop,
                title=((p.parsed.title or "")[:500] or None) if p.parsed else None,
                js_shell=bool(p.parsed and p.parsed.js_shell),
                thin_content=bool(p.parsed and p.parsed.thin_content),
                visible_text_len=p.parsed.visible_text_len if p.parsed else None,
            )
        )
    return scan


def recent_scans(session: Session, limit: int = 20) -> list[tuple[Scan, Site]]:
    stmt = (
        select(Scan, Site)
        .join(Site, Scan.site_id == Site.id)
        .order_by(Scan.started_at.desc())
        .limit(limit)
    )
    return list(session.execute(stmt).tuples())
