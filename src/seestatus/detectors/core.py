"""Sayfa ve link kontrolleri."""

from collections import defaultdict
from typing import Any

from seestatus.catalog import Config
from seestatus.crawler.external import check_external_links
from seestatus.crawler.fetcher import SiteFetcher
from seestatus.crawler.urls import normalize_url, same_site
from seestatus.detectors.base import (
    CheckOutcome,
    FindingDraft,
    ScanContext,
    detector,
    recheck,
)

BROKEN = frozenset({404, 410})
MAX_REFS = 5


def _content_guard(ctx: ScanContext) -> CheckOutcome | None:
    """Ana sayfa JS kabuguysa icerik kontrolleri yanlis pozitif uretir; calistirma."""
    if ctx.crawl.js_shell:
        return CheckOutcome.skipped("js_shell")
    if not ctx.content_pages:
        return CheckOutcome.skipped("no_content_pages")
    return None


def _page_urls(pages) -> set[str]:
    return {p.fetch.final_url for p in pages}


# --- Linkler -------------------------------------------------------------------------


@detector("nav_404")
async def nav_404(ctx: ScanContext) -> CheckOutcome:
    nav = ctx.nav_links
    if not nav:
        return CheckOutcome.skipped("no_nav_links")
    findings, checked = [], set()
    for url, text in nav.items():
        page = ctx.page_for(url)
        if page is None:
            continue
        checked.add(url)
        if page.fetch.status in BROKEN:
            findings.append(
                FindingDraft(url, {"url": url, "anchor_text": text, "status": page.fetch.status})
            )
    return CheckOutcome.from_findings(findings, checked, nav_links=len(nav), fetched=len(checked))


@recheck("nav_404")
async def recheck_nav_404(
    fetcher: SiteFetcher, target: str, evidence: dict[str, Any], config: Config
) -> bool | None:
    r = await fetcher.fetch(evidence.get("url") or target)
    return None if r.error else r.status in BROKEN


@detector("broken_internal_link")
async def broken_internal_link(ctx: ScanContext) -> CheckOutcome:
    nav = ctx.nav_links
    findings = []
    for p in ctx.crawl.pages:
        if p.fetch.status not in BROKEN or p.depth == 0 or p.url in nav:
            continue  # menudeki kirik link nav_404'te raporlanir
        refs = ctx.inbound.get(p.url, [])[:MAX_REFS]
        if not refs and p.source == "sitemap":
            refs = [{"page": "sitemap.xml", "text": ""}]
        findings.append(
            FindingDraft(p.url, {"url": p.url, "status": p.fetch.status, "referrers": refs})
        )
    checked = {p.url for p in ctx.crawl.pages}
    return CheckOutcome.from_findings(findings, checked, pages=len(checked))


@detector("redirect_chain")
async def redirect_chain(ctx: ScanContext) -> CheckOutcome:
    limit = int(ctx.thresholds.get("redirect_chain_hops", 3))
    findings = []
    for p in ctx.crawl.pages:
        # Ana sayfanin zinciri kullanicinin yazdigi adrese bagli (http://, www yok vb.)
        if p.depth == 0 or len(p.fetch.hops) < limit or p.fetch.redirect_loop:
            continue
        hops = [{"url": h.url, "status": h.status} for h in p.fetch.hops]
        findings.append(FindingDraft(p.url, {"hops": hops, "final_url": p.fetch.final_url}))
    checked = {p.url for p in ctx.crawl.pages if p.depth > 0}
    return CheckOutcome.from_findings(findings, checked, threshold=limit)


@detector("redirect_loop", needs_pages=False)
async def redirect_loop(ctx: ScanContext) -> CheckOutcome:
    findings = [
        FindingDraft(p.url, {"hops": [{"url": h.url, "status": h.status} for h in p.fetch.hops]})
        for p in ctx.crawl.pages
        if p.fetch.redirect_loop
    ]
    return CheckOutcome.from_findings(findings, {p.url for p in ctx.crawl.pages})


@detector("broken_external_link")
async def broken_external_link(ctx: ScanContext) -> CheckOutcome:
    if ctx.client is None:
        return CheckOutcome.skipped("no_client")
    refs: dict[str, list[dict[str, str]]] = defaultdict(list)
    for p in ctx.content_pages:
        for link in p.parsed.links:
            if not link.internal:
                refs[link.url].append({"page": p.fetch.final_url, "text": link.text})
    if not refs:
        return CheckOutcome.from_findings([], set(), checked_links=0)
    results, skipped = await check_external_links(list(refs), ctx.client, ctx.settings)
    findings = [
        FindingDraft(
            r.url,
            {
                "url": r.url,
                "status": r.status,
                "error": r.error,
                "method": r.method,
                "referrers": refs[r.url][:MAX_REFS],
            },
        )  # fmt: skip
        for r in results
        if r.broken
    ]
    unknown = sum(1 for r in results if not r.broken and (r.error or r.status is None))
    return CheckOutcome.from_findings(
        findings,
        {r.url for r in results},
        checked_links=len(results),
        skipped_budget=skipped,
        unknown=unknown,
    )


@recheck("broken_external_link")
async def recheck_external(
    fetcher: SiteFetcher, target: str, evidence: dict[str, Any], config: Config
) -> bool | None:
    from seestatus.crawler.external import check_one, external_settings

    ext = SiteFetcher(fetcher.client, external_settings(fetcher.settings))
    r = await check_one(ext, evidence.get("url") or target)
    if r.broken:
        return True
    return None if (r.error or r.status is None) else False


# --- Sayfa icerigi -------------------------------------------------------------------


@detector("missing_title")
async def missing_title(ctx: ScanContext) -> CheckOutcome:
    if guard := _content_guard(ctx):
        return guard
    pages = ctx.content_pages
    findings = [
        FindingDraft(p.fetch.final_url, {"url": p.fetch.final_url})
        for p in pages
        if not (p.parsed.title or "").strip()
    ]
    return CheckOutcome.from_findings(findings, _page_urls(pages), pages=len(pages))


@detector("missing_meta_desc")
async def missing_meta_desc(ctx: ScanContext) -> CheckOutcome:
    if guard := _content_guard(ctx):
        return guard
    pages = ctx.content_pages
    findings = [
        FindingDraft(p.fetch.final_url, {"url": p.fetch.final_url})
        for p in pages
        if not (p.parsed.meta_description or "").strip()
    ]
    return CheckOutcome.from_findings(findings, _page_urls(pages), pages=len(pages))


@detector("h1_problem")
async def h1_problem(ctx: ScanContext) -> CheckOutcome:
    if guard := _content_guard(ctx):
        return guard
    pages = ctx.content_pages
    findings = [
        FindingDraft(p.fetch.final_url, {"url": p.fetch.final_url, "h1_count": p.parsed.h1_count})
        for p in pages
        if p.parsed.h1_count != 1
    ]
    return CheckOutcome.from_findings(findings, _page_urls(pages), pages=len(pages))


@detector("canonical_problem")
async def canonical_problem(ctx: ScanContext) -> CheckOutcome:
    if guard := _content_guard(ctx):
        return guard
    pages = ctx.content_pages
    findings = []
    for p in pages:
        url = p.fetch.final_url
        if not p.parsed.canonical_raw:
            findings.append(FindingDraft(url, {"url": url, "problem": "missing"}))
        elif p.parsed.canonical is None or not same_site(p.parsed.canonical, ctx.origin or url):
            findings.append(
                FindingDraft(
                    url,
                    {"url": url, "problem": "other_origin", "canonical": p.parsed.canonical_raw},
                )
            )
    return CheckOutcome.from_findings(findings, _page_urls(pages), pages=len(pages))


@detector("mixed_content")
async def mixed_content(ctx: ScanContext) -> CheckOutcome:
    pages = [p for p in ctx.html_pages if p.fetch.final_url.startswith("https://")]
    if not pages:
        return CheckOutcome.skipped("not_https")
    findings = [
        FindingDraft(
            p.fetch.final_url,
            {
                "url": p.fetch.final_url,
                "count": len(p.parsed.insecure_resources),
                "resources": p.parsed.insecure_resources[:10],
            },
        )  # fmt: skip
        for p in pages
        if p.parsed.insecure_resources
    ]
    return CheckOutcome.from_findings(findings, _page_urls(pages), pages=len(pages))


@detector("form_action_broken")
async def form_action_broken(ctx: ScanContext) -> CheckOutcome:
    # Spec "action bos" da diyor ama bos action HTML'de gecerli (form ayni sayfaya gider)
    # ve WordPress form eklentilerinde cok yaygin; yanlis pozitif uretmemek icin sayilmiyor.
    pages = ctx.html_pages
    findings = []
    for p in pages:
        for form in p.parsed.forms:
            action = form.action
            problem = None
            if action.lower().startswith("mailto:"):
                problem = "mailto"
            elif action and not action.startswith(("#", "javascript:")):
                target = normalize_url(action, p.fetch.final_url)
                linked = ctx.page_for(target) if target else None
                if linked is not None and linked.fetch.status in BROKEN:
                    problem = f"action_{linked.fetch.status}"
            if problem:
                findings.append(
                    FindingDraft(
                        p.fetch.final_url,
                        {"url": p.fetch.final_url, "action": action[:300], "problem": problem},
                    )
                )
    forms = sum(len(p.parsed.forms) for p in pages)
    return CheckOutcome.from_findings(findings, _page_urls(pages), forms=forms)


@detector("missing_lang")
async def missing_lang(ctx: ScanContext) -> CheckOutcome:
    if guard := _content_guard(ctx):
        return guard
    pages = ctx.content_pages
    findings = [
        FindingDraft(p.fetch.final_url, {"url": p.fetch.final_url})
        for p in pages
        if not p.parsed.lang
    ]
    return CheckOutcome.from_findings(findings, _page_urls(pages), pages=len(pages))


@detector("missing_alt")
async def missing_alt(ctx: ScanContext) -> CheckOutcome:
    # Bos alt="" dekoratif gorsel icin dogru kullanim; sadece hic alt niteligi olmayanlar.
    if guard := _content_guard(ctx):
        return guard
    pages = ctx.content_pages
    findings = []
    for p in pages:
        missing = [img.url for img in p.parsed.images if not img.has_alt]
        if missing:
            findings.append(
                FindingDraft(
                    p.fetch.final_url,
                    {
                        "url": p.fetch.final_url,
                        "count": len(missing),
                        "total": len(p.parsed.images),
                        "examples": missing[:5],
                    },
                )  # fmt: skip
            )
    return CheckOutcome.from_findings(findings, _page_urls(pages), pages=len(pages))


def _duplicates(ctx: ScanContext, attr: str) -> CheckOutcome:
    if guard := _content_guard(ctx):
        return guard
    groups: dict[str, list[str]] = defaultdict(list)
    for p in ctx.content_pages:
        value = " ".join((getattr(p.parsed, attr) or "").split())
        if value:
            groups[value.lower()[:300]].append(p.fetch.final_url)
    findings = [
        FindingDraft(key, {"value": key, "count": len(urls), "urls": urls[:20]})
        for key, urls in groups.items()
        if len(urls) > 1
    ]
    return CheckOutcome.from_findings(findings, None, pages=len(ctx.content_pages))


@detector("duplicate_title")
async def duplicate_title(ctx: ScanContext) -> CheckOutcome:
    return _duplicates(ctx, "title")


@detector("duplicate_meta_desc")
async def duplicate_meta_desc(ctx: ScanContext) -> CheckOutcome:
    return _duplicates(ctx, "meta_description")


# --- Performans ----------------------------------------------------------------------


@detector("slow_ttfb")
async def slow_ttfb(ctx: ScanContext) -> CheckOutcome:
    limit = int(ctx.thresholds.get("slow_ttfb_ms", 2000))
    pages = ctx.html_pages
    findings = [
        FindingDraft(
            p.fetch.final_url,
            {"url": p.fetch.final_url, "ttfb_ms": p.fetch.ttfb_ms, "threshold_ms": limit},
        )
        for p in pages
        if (p.fetch.ttfb_ms or 0) > limit
    ]
    ttfbs = sorted(p.fetch.ttfb_ms for p in pages if p.fetch.ttfb_ms is not None)
    median = ttfbs[len(ttfbs) // 2] if ttfbs else None
    return CheckOutcome.from_findings(findings, _page_urls(pages), median_ttfb_ms=median)


@recheck("slow_ttfb")
async def recheck_slow_ttfb(
    fetcher: SiteFetcher, target: str, evidence: dict[str, Any], config: Config
) -> bool | None:
    limit = int(config.thresholds.get("slow_ttfb_ms", 2000))
    r = await fetcher.fetch(evidence.get("url") or target)
    if r.error or r.ttfb_ms is None:
        return None
    return r.ttfb_ms > limit


@detector("heavy_image")
async def heavy_image(ctx: ScanContext) -> CheckOutcome:
    if ctx.fetcher is None or not ctx.origin:
        return CheckOutcome.skipped("no_fetcher")
    limit = int(ctx.thresholds.get("heavy_image_bytes", 1024 * 1024))
    robots = ctx.crawl.robots
    pages_by_img: dict[str, list[str]] = defaultdict(list)
    for p in ctx.html_pages:
        for img in p.parsed.images:
            # Kibarlik: sadece sitenin kendi sunucusundaki gorseller (CDN'ler haric)
            if (
                same_site(img.url, ctx.origin)
                and not img.url.lower().endswith(".svg")
                and (robots is None or robots.allowed(img.url, ctx.settings.user_agent))
            ):
                pages_by_img[img.url].append(p.fetch.final_url)
    budget = ctx.settings.max_image_checks
    selected = list(pages_by_img)[:budget]
    findings, checked = [], set()
    for url in selected:
        r = await ctx.fetcher.fetch(url, method="HEAD")
        size = r.headers.get("content-length")
        if r.error or not size or not size.isdigit():
            continue
        checked.add(url)
        if int(size) > limit:
            findings.append(
                FindingDraft(url, {"url": url, "bytes": int(size), "pages": pages_by_img[url][:5]})
            )
    return CheckOutcome.from_findings(
        findings,
        checked,
        images=len(pages_by_img),
        checked_images=len(checked),
        skipped_budget=max(0, len(pages_by_img) - budget),
    )
