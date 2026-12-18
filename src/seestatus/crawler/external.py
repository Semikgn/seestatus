"""Dis link kontrolu. Sayfa limitinden ayri butce, host basina sinir ve bekleme (K-05).

Once HEAD; HEAD'i desteklemeyen ya da bot gibi davranan sunucular icin (405, 403, 501)
GET ile tekrar denenir. Hedef sitelerin bot korumasi yuzunden yanlis pozitif riski
yuksek oldugu icin sadece 404/410 ve DNS hatasi "kirik" sayilir.
"""

import asyncio
import dataclasses
from collections import defaultdict
from dataclasses import dataclass
from urllib.parse import urlsplit

import httpx

from seestatus.crawler.fetcher import FetchResult, SiteFetcher
from seestatus.settings import CrawlSettings

BROKEN_STATUSES = frozenset({404, 410})
GET_FALLBACK_STATUSES = frozenset({403, 405, 501})
HOST_CONCURRENCY = 5


@dataclass
class ExternalCheck:
    url: str
    status: int | None
    error: str | None
    broken: bool
    method: str


def is_broken(r: FetchResult) -> bool:
    if r.error:
        return r.error.startswith("dns")
    return r.status in BROKEN_STATUSES


async def check_one(fetcher: SiteFetcher, url: str) -> ExternalCheck:
    r = await fetcher.fetch(url, method="HEAD", allow_cross_origin=True)
    method = "HEAD"
    if r.error is None and r.status in GET_FALLBACK_STATUSES | BROKEN_STATUSES:
        # 404'u da GET ile teyit et: bazi sunucular HEAD'e yanlis yanit veriyor
        r = await fetcher.fetch(url, method="GET", allow_cross_origin=True)
        method = "GET"
    return ExternalCheck(url, r.status, r.error, is_broken(r), method)


def external_settings(settings: CrawlSettings) -> CrawlSettings:
    return dataclasses.replace(
        settings,
        per_site_delay_ms=settings.external_per_host_delay_ms,
        request_timeout_s=settings.external_timeout_s,
        backoff_attempts=0,  # dis sitede 429 beklemeyiz, sonucu "bilinmiyor" sayariz
        max_redirect_hops=5,
    )


def select_urls(urls: list[str], settings: CrawlSettings) -> tuple[list[str], int]:
    """Host basina ve toplam butceye gore kontrol edilecek URL'leri secer."""
    per_host: dict[str, int] = defaultdict(int)
    selected: list[str] = []
    skipped = 0
    for url in urls:
        host = urlsplit(url).hostname or ""
        if per_host[host] >= settings.external_per_host or len(selected) >= (
            settings.max_external_checks
        ):
            skipped += 1
            continue
        per_host[host] += 1
        selected.append(url)
    return selected, skipped


async def check_external_links(
    urls: list[str], client: httpx.AsyncClient, settings: CrawlSettings
) -> tuple[list[ExternalCheck], int]:
    selected, skipped = select_urls(urls, settings)
    by_host: dict[str, list[str]] = defaultdict(list)
    for url in selected:
        by_host[urlsplit(url).hostname or ""].append(url)

    ext = external_settings(settings)
    sem = asyncio.Semaphore(HOST_CONCURRENCY)
    results: list[ExternalCheck] = []

    async def host_worker(host_urls: list[str]) -> None:
        async with sem:
            fetcher = SiteFetcher(client, ext)  # host basina ayri kibarlik sayaci
            for url in host_urls:
                results.append(await check_one(fetcher, url))

    await asyncio.gather(*(host_worker(u) for u in by_host.values()))
    return results, skipped
