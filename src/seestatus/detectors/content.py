"""Prototipte eklenen icerik kontrolleri: bakim modu, demo icerik, analytics kapsami."""

from collections import Counter
from typing import Any
from urllib.parse import unquote, urlsplit

from seestatus.catalog import Config
from seestatus.crawler.fetcher import SiteFetcher
from seestatus.crawler.html import parse_html
from seestatus.detectors.base import (
    CheckOutcome,
    FindingDraft,
    ScanContext,
    detector,
    recheck,
)


def _maintenance_text_hits(title: str | None, text: str, body: bytes | None, config: Config):
    hay = f"{title or ''} {text}".lower()
    hits = [w for w in config.patterns.maintenance_text if w in hay]
    html = (body or b"")[:400_000].decode("utf-8", "ignore").lower()
    hits += [f"html:{w}" for w in config.patterns.maintenance_html if w in html]
    return hits


@detector("maintenance_mode")
async def maintenance_mode(ctx: ScanContext) -> CheckOutcome:
    home = ctx.home
    if home is None or home.parsed is None:
        return CheckOutcome.skipped("no_home")
    t = ctx.thresholds
    signals: list[str] = []

    hits = _maintenance_text_hits(
        home.parsed.title, home.parsed.text_sample, home.fetch.body, ctx.config
    )
    # Desen tek basina yetmez ("yeni urunumuz cok yakinda" gibi metinler): ana sayfa da
    # ince olmali.
    if hits and home.parsed.thin_content:
        signals.append("pattern_on_thin_home")

    pages = ctx.html_pages
    same = sum(1 for p in pages if p.parsed.text_hash == home.parsed.text_hash)
    min_pages = int(t.get("maintenance_min_pages", 3))
    ratio = float(t.get("maintenance_same_content_ratio", 0.8))
    if len(pages) >= min_pages and same / len(pages) >= ratio:
        signals.append("same_content_everywhere")

    detail = {"pages": len(pages), "same_as_home": same, "patterns": hits[:10]}
    if not signals:
        return CheckOutcome.from_findings([], **detail)
    evidence = {**detail, "signals": signals, "url": home.fetch.final_url,
                "title": home.parsed.title,
                "text_sample": home.parsed.text_sample[:300]}  # fmt: skip
    return CheckOutcome.from_findings([FindingDraft(evidence=evidence)], **detail)


@recheck("maintenance_mode")
async def recheck_maintenance(
    fetcher: SiteFetcher, target: str, evidence: dict[str, Any], config: Config
) -> bool | None:
    # Hedefli tekrar: sadece ana sayfa. Tum sitenin ayni icerigi verdigini tek istekle
    # dogrulayamayiz; ana sayfa hala ince + desenliyse ya da ayni metni veriyorsa var say.
    url = evidence.get("url") or target or None
    if not url:
        return None
    r = await fetcher.fetch(url, allow_cross_origin=True)
    if r.error or not r.body or r.status is None or r.status >= 400:
        return None
    parsed = parse_html(r.body, r.final_url, url)
    hits = _maintenance_text_hits(parsed.title, parsed.text_sample, r.body, config)
    return bool(hits and parsed.thin_content) or parsed.text_sample[:300] == evidence.get(
        "text_sample"
    )


def _demo_path(url: str, patterns: tuple[str, ...]) -> str | None:
    path = unquote(urlsplit(url).path).rstrip("/").lower()
    last = path.rsplit("/", 1)[-1]
    for pat in patterns:
        if (pat.endswith("-") and last.startswith(pat)) or last == pat:
            return pat
    return None


@detector("demo_content")
async def demo_content(ctx: ScanContext) -> CheckOutcome:
    pats = ctx.config.patterns
    gone = {p.url for p in ctx.crawl.pages if (p.fetch.status or 0) >= 400}
    candidates = dict.fromkeys(ctx.crawl.sitemap_urls + [p.url for p in ctx.crawl.pages])
    url_hits = [
        {"url": u, "pattern": pat}
        for u in candidates
        if u not in gone and (pat := _demo_path(u, pats.demo_paths))
    ]
    text_hits = []
    for p in ctx.content_pages:
        sample = p.parsed.text_sample.lower()
        found = [w for w in pats.demo_text if w in sample]
        if found:
            text_hits.append({"url": p.fetch.final_url, "patterns": found})
    detail = {"url_hits": len(url_hits), "text_hits": len(text_hits)}
    if not url_hits and not text_hits:
        return CheckOutcome.from_findings([], **detail)
    evidence = {"urls": url_hits[:20], "pages_with_text": text_hits[:10], **detail}
    return CheckOutcome.from_findings([FindingDraft(evidence=evidence)], **detail)


@detector("analytics_missing")
async def analytics_missing(ctx: ScanContext) -> CheckOutcome:
    pages = ctx.content_pages
    if not pages:
        return CheckOutcome.skipped("no_content_pages")
    tag_counts: Counter[str] = Counter()
    without: list[str] = []
    for p in pages:
        html = (p.fetch.body or b"")[:2_000_000].decode("utf-8", "ignore")
        found = [name for name, rx in ctx.config.patterns.analytics.items() if rx.search(html)]
        tag_counts.update(found)
        if not found:
            without.append(p.fetch.final_url)
    covered = len(pages) - len(without)
    coverage = covered / len(pages)
    detail = {
        "coverage": f"{covered}/{len(pages)}",
        "coverage_ratio": round(coverage, 3),
        "tags": dict(tag_counts),
    }
    if coverage >= float(ctx.thresholds.get("analytics_min_coverage", 0.9)):
        return CheckOutcome.from_findings([], **detail)
    evidence = {**detail, "pages_without": without[:20]}
    return CheckOutcome.from_findings([FindingDraft(evidence=evidence)], **detail)
