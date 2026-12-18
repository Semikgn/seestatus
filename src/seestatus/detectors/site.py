"""Site geneli kontroller: erisim, SSL, indekslenme, guvenlik basliklari, sitemap, favicon."""

from datetime import UTC, datetime
from typing import Any

from seestatus.catalog import Config
from seestatus.crawler.crawler import FALLBACK_SITEMAPS
from seestatus.crawler.fetcher import SiteFetcher
from seestatus.crawler.urls import same_site
from seestatus.detectors.base import (
    CheckOutcome,
    FindingDraft,
    ScanContext,
    detector,
    recheck,
)

# Ana sayfa bu hatalarla acilmiyorsa site erisilemez sayilir.
REACHABILITY_ERRORS = ("dns", "refused", "timeout", "connect", "protocol", "no_response",
                       "redirect_limit", "error")  # fmt: skip


def _home_failure(status: int | None, error: str | None) -> str | None:
    if error:
        if error.startswith("ssl"):
            return None  # ssl_chain kontrolu raporlar; ayni sorun iki kez yazilmasin
        return error.split(":")[0] if error.startswith(REACHABILITY_ERRORS) else None
    if status is not None and status >= 500:
        return f"http_{status}"
    return None


@detector("reachability", needs_pages=False)
async def reachability(ctx: ScanContext) -> CheckOutcome:
    home = ctx.home
    status = home.fetch.status if home else None
    error = home.fetch.error if home else ctx.crawl.error
    if ctx.crawl.error == "invalid_url":
        return CheckOutcome.skipped("invalid_url")
    failure = _home_failure(status, error)
    if failure is None:
        return CheckOutcome.from_findings([], status=status)
    return CheckOutcome.from_findings(
        [
            FindingDraft(
                evidence={
                    "status": status,
                    "error": error,
                    "kind": failure,
                    "attempts": ctx.crawl.home_attempts,
                    "url": ctx.origin or ctx.site_url,
                }
            )
        ]
    )


@recheck("reachability")
async def recheck_reachability(
    fetcher: SiteFetcher, target: str, evidence: dict[str, Any], config: Config
) -> bool | None:
    url = evidence.get("url")
    if not url:
        return None
    r = await fetcher.fetch(url, allow_cross_origin=True)
    return _home_failure(r.status, r.error) is not None


def _https(ctx: ScanContext) -> bool:
    url = ctx.origin or ctx.site_url
    return url.startswith("https://")


@detector("ssl_expiry", needs_pages=False)
async def ssl_expiry(ctx: ScanContext) -> CheckOutcome:
    info = ctx.ssl
    if not _https(ctx):
        return CheckOutcome.skipped("not_https")
    if info is None:
        return CheckOutcome.skipped("no_ssl_probe")
    if info.unreachable:
        return CheckOutcome.skipped("ssl_unreachable", error=info.error)
    if info.error_type == "expired":
        return CheckOutcome.from_findings(
            [FindingDraft(evidence={"expired": True, "error": info.error}, severity="critical")]
        )
    if not info.ok:
        return CheckOutcome.skipped("chain_invalid", error_type=info.error_type)
    days = info.days_left(datetime.now(UTC))
    steps = sorted(ctx.thresholds.get("ssl_expiry_days", [30, 14, 7]), reverse=True)
    detail = {"days_left": days, "expires_at": info.expires_at.isoformat()
              if info.expires_at else None, "issuer": info.issuer}  # fmt: skip
    if days is None or days > steps[0]:
        return CheckOutcome.from_findings([], **detail)
    threshold = min(s for s in steps if days <= s)
    severity = "medium" if len(steps) > 1 and days > steps[1] else "critical"
    return CheckOutcome.from_findings(
        [FindingDraft(evidence={**detail, "threshold": threshold}, severity=severity)], **detail
    )


@detector("ssl_chain", needs_pages=False)
async def ssl_chain(ctx: ScanContext) -> CheckOutcome:
    info = ctx.ssl
    if info is None or not _https(ctx):
        return CheckOutcome.skipped("not_https")
    if info.unreachable:
        return CheckOutcome.skipped("ssl_unreachable", error=info.error)
    if info.ok or info.error_type == "expired":  # suresi gecmis sertifika ssl_expiry'de
        return CheckOutcome.from_findings([], issuer=info.issuer)
    return CheckOutcome.from_findings(
        [
            FindingDraft(
                evidence={
                    "error_type": info.error_type,
                    "error": info.error,
                    "host": info.host,
                }
            )
        ]
    )


@detector("accidental_noindex", needs_pages=False)
async def accidental_noindex(ctx: ScanContext) -> CheckOutcome:
    sources: list[dict[str, str]] = []
    robots = ctx.crawl.robots
    if robots is not None and ctx.origin and not robots.allowed(ctx.origin + "/", "Googlebot"):
        sources.append({"source": "robots.txt", "directive": "Disallow: /"})
    home = ctx.home
    if home is not None:
        header = home.fetch.headers.get("x-robots-tag", "")
        if "noindex" in header.lower():
            sources.append({"source": "x-robots-tag", "directive": header[:200]})
        meta = (home.parsed.meta_robots or "") if home.parsed else ""
        if "noindex" in meta.lower():
            sources.append({"source": "meta robots", "directive": meta[:200]})
    if robots is None and home is None:
        return CheckOutcome.skipped("no_data")
    findings = [FindingDraft(evidence={"sources": sources})] if sources else []
    return CheckOutcome.from_findings(findings)


@detector("security_headers")
async def security_headers(ctx: ScanContext) -> CheckOutcome:
    home = ctx.home
    if home is None or home.fetch.status is None or home.fetch.status >= 400:
        return CheckOutcome.skipped("no_home")
    h = home.fetch.headers
    missing = []
    if _https(ctx) and "strict-transport-security" not in h:
        missing.append("Strict-Transport-Security")
    csp = h.get("content-security-policy", "").lower()
    if "x-frame-options" not in h and "frame-ancestors" not in csp:
        missing.append("X-Frame-Options")
    if h.get("x-content-type-options", "").lower() != "nosniff":
        missing.append("X-Content-Type-Options")
    findings = [FindingDraft(evidence={"missing": missing})] if missing else []
    return CheckOutcome.from_findings(findings)


@detector("sitemap_missing")
async def sitemap_missing(ctx: ScanContext) -> CheckOutcome:
    if ctx.crawl.robots is None or ctx.crawl.blocker == "robots_disallow_all":
        return CheckOutcome.skipped("discovery_not_run")
    if ctx.crawl.sitemap_sources:
        return CheckOutcome.from_findings(
            [], sources=ctx.crawl.sitemap_sources, urls=ctx.crawl.sitemap_url_count
        )
    declared = ctx.crawl.robots.sitemaps()
    evidence = {"declared_in_robots": declared, "tried": declared or list(FALLBACK_SITEMAPS)}
    return CheckOutcome.from_findings([FindingDraft(evidence=evidence)])


@detector("missing_favicon")
async def missing_favicon(ctx: ScanContext) -> CheckOutcome:
    home = ctx.home
    if ctx.fetcher is None or home is None or home.parsed is None or not ctx.origin:
        return CheckOutcome.skipped("no_fetcher")
    href = home.parsed.favicon
    if href and not same_site(href, ctx.origin):
        return CheckOutcome.from_findings([], favicon=href, note="external_not_checked")
    url = href or ctx.origin + "/favicon.ico"
    r = await ctx.fetcher.fetch(url, method="HEAD")
    if r.status == 405:
        r = await ctx.fetcher.fetch(url)
    if r.error is None and r.status is not None and r.status < 400:
        return CheckOutcome.from_findings([], favicon=url)
    evidence = {"declared": href, "url": url, "status": r.status, "error": r.error}
    return CheckOutcome.from_findings([FindingDraft(evidence=evidence)])
