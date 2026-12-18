"""WordPress modulu. Sadece platformu wordpress olarak tespit edilen sitelerde calisir."""

import json
import re
from typing import Any

from seestatus.catalog import Config
from seestatus.crawler.fetcher import SiteFetcher
from seestatus.detectors.base import (
    CheckOutcome,
    FindingDraft,
    ScanContext,
    detector,
    recheck,
)

WP_VERSION = re.compile(r"wordpress\s+(\d+\.\d+(?:\.\d+)?)", re.IGNORECASE)
XMLRPC_OPEN_TEXT = b"xml-rpc server accepts post requests only"


async def _probe(ctx: ScanContext, path: str):
    """Robots'a uyarak site kokunde bir yolu ceker. Izin yoksa None."""
    if ctx.fetcher is None or not ctx.origin:
        return None
    url = ctx.origin + path
    robots = ctx.crawl.robots
    if robots is not None and not robots.allowed(url, ctx.settings.user_agent):
        return None
    return await ctx.fetcher.fetch(url, body_mode="always")


@detector("wp_readme_exposed")
async def wp_readme_exposed(ctx: ScanContext) -> CheckOutcome:
    r = await _probe(ctx, "/readme.html")
    if r is None:
        return CheckOutcome.skipped("robots_or_no_fetcher")
    exposed = r.status == 200 and b"wordpress" in (r.body or b"").lower()
    findings = [FindingDraft(evidence={"url": r.final_url, "status": r.status})] if exposed else []
    return CheckOutcome.from_findings(findings, status=r.status)


@detector("wp_users_endpoint")
async def wp_users_endpoint(ctx: ScanContext) -> CheckOutcome:
    r = await _probe(ctx, "/wp-json/wp/v2/users")
    if r is None:
        return CheckOutcome.skipped("robots_or_no_fetcher")
    slugs: list[str] = []
    if r.status == 200 and r.body:
        try:
            data = json.loads(r.body)
        except ValueError:
            data = None
        if isinstance(data, list):
            slugs = [str(u.get("slug")) for u in data if isinstance(u, dict) and u.get("slug")]
    findings = (
        [FindingDraft(evidence={"url": r.final_url, "count": len(slugs), "slugs": slugs[:5]})]
        if slugs
        else []
    )
    return CheckOutcome.from_findings(findings, status=r.status)


@detector("wp_xmlrpc_open")
async def wp_xmlrpc_open(ctx: ScanContext) -> CheckOutcome:
    # POST atmadan: acik xmlrpc.php GET'e 405 ve sabit bir metinle yanit verir.
    r = await _probe(ctx, "/xmlrpc.php")
    if r is None:
        return CheckOutcome.skipped("robots_or_no_fetcher")
    is_open = r.status in (200, 405) and XMLRPC_OPEN_TEXT in (r.body or b"").lower()
    findings = [FindingDraft(evidence={"url": r.final_url, "status": r.status})] if is_open else []
    return CheckOutcome.from_findings(findings, status=r.status)


@detector("wp_version_leak")
async def wp_version_leak(ctx: ScanContext) -> CheckOutcome:
    for p in ctx.html_pages:
        m = WP_VERSION.search(p.parsed.generator or "")
        if m:
            evidence = {"generator": p.parsed.generator, "version": m.group(1),
                        "url": p.fetch.final_url}  # fmt: skip
            return CheckOutcome.from_findings([FindingDraft(evidence=evidence)])
    return CheckOutcome.from_findings([])


def _php_error(body: bytes | None, config: Config) -> str | None:
    if not body:
        return None
    text = body[:2_000_000].decode("utf-8", "ignore")
    for pattern in config.patterns.php_errors:
        m = pattern.search(text)
        if m:
            snippet = re.sub(r"<[^>]+>", "", m.group(0))
            return " ".join(snippet.split())[:300]
    return None


@detector("wp_debug_output")
async def wp_debug_output(ctx: ScanContext) -> CheckOutcome:
    pages = ctx.html_pages
    findings = []
    for p in pages:
        snippet = _php_error(p.fetch.body, ctx.config)
        if snippet:
            findings.append(
                FindingDraft(p.fetch.final_url, {"url": p.fetch.final_url, "snippet": snippet})
            )
    return CheckOutcome.from_findings(findings, {p.fetch.final_url for p in pages})


@recheck("wp_debug_output")
async def recheck_wp_debug(
    fetcher: SiteFetcher, target: str, evidence: dict[str, Any], config: Config
) -> bool | None:
    r = await fetcher.fetch(evidence.get("url") or target)
    if r.error or not r.body:
        return None
    return _php_error(r.body, config) is not None
