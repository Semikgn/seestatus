"""Detector arayuzu, kayit mekanizmasi ve tarama baglami (spec §16).

Yeni kontrol = `config/checks.yml` icine bir satir + `@detector("check_id")` ile isaretli
bir fonksiyon. Her detector her taramada bir `CheckOutcome` doner; bulgu uretsin ya da
uretmesin `check_runs` satiri yazilir.
"""

import logging
from collections import defaultdict
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from functools import cached_property
from typing import Any, Literal
from urllib.parse import urlsplit, urlunsplit

import httpx

from seestatus.catalog import Config
from seestatus.crawler.crawler import CrawlResult, PageData
from seestatus.crawler.fetcher import SiteFetcher
from seestatus.crawler.tls import SslInfo
from seestatus.crawler.urls import rebase_to_origin
from seestatus.settings import CrawlSettings

log = logging.getLogger(__name__)

Result = Literal["pass", "fail", "skipped", "error"]

# Bulgu degil, "taranamiyor" durumu (K-15). Bu engellerde hicbir kontrol calismaz.
WAF_BLOCKERS = frozenset({"cloudflare_challenge", "cloudflare_block", "sucuri", "imperva",
                          "akamai", "rate_limited"})  # fmt: skip


def norm_target(target: str) -> str:
    """Spec §9: URL hedeflerde origin + path; query ve fragment atilir."""
    if not target.startswith(("http://", "https://")):
        return target
    parts = urlsplit(target)
    return urlunsplit((parts.scheme, parts.netloc, parts.path or "/", "", ""))


@dataclass
class FindingDraft:
    target: str = ""  # hedefsiz kontrollerde bos
    evidence: dict[str, Any] = field(default_factory=dict)
    severity: str | None = None  # katalogdaki degeri ezer (orn. SSL 30 gun -> medium)


@dataclass
class CheckOutcome:
    result: Result
    findings: list[FindingDraft] = field(default_factory=list)
    detail: dict[str, Any] = field(default_factory=dict)
    # Bu taramada degerlendirilen hedefler. None = tum site. Bir bulgunun "kayboldu"
    # sayilabilmesi icin hedefinin bu kumede olmasi gerekir (sayfa limiti yuzunden
    # cekilmeyen sayfadaki bulgu "duzeldi" sanilmasin).
    checked: set[str] | None = None

    @classmethod
    def skipped(cls, reason: str, **detail: Any) -> "CheckOutcome":
        return cls("skipped", detail={"reason": reason, **detail})

    @classmethod
    def from_findings(
        cls, findings: list[FindingDraft], checked: set[str] | None = None, **detail: Any
    ) -> "CheckOutcome":
        # Ayni hedef iki kez uretildiyse ilki kalir
        unique: dict[str, FindingDraft] = {}
        for f in findings:
            f.target = norm_target(f.target)
            unique.setdefault(f.target, f)
        return cls(
            "fail" if unique else "pass",
            findings=list(unique.values()),
            detail=detail,
            checked={norm_target(t) for t in checked} if checked is not None else None,
        )


@dataclass
class ScanContext:
    site_url: str
    crawl: CrawlResult
    config: Config
    settings: CrawlSettings
    fetcher: SiteFetcher | None = None
    client: httpx.AsyncClient | None = None
    ssl: SslInfo | None = None

    @property
    def origin(self) -> str | None:
        return self.crawl.origin

    @property
    def thresholds(self) -> dict[str, Any]:
        return self.config.thresholds

    @property
    def home(self) -> PageData | None:
        return self.crawl.pages[0] if self.crawl.pages else None

    @property
    def blocked(self) -> bool:
        return self.crawl.blocker in WAF_BLOCKERS

    @cached_property
    def html_pages(self) -> list[PageData]:
        """Basariyla cekilip ayristirilan HTML sayfalar; ayni son URL bir kez."""
        out: dict[str, PageData] = {}
        for p in self.crawl.pages:
            if p.parsed is not None:
                out.setdefault(p.fetch.final_url, p)
        return list(out.values())

    @cached_property
    def content_pages(self) -> list[PageData]:
        """Icerik kontrollerine uygun sayfalar: JS ile cizilen bos kabuklar haric."""
        return [p for p in self.html_pages if not p.parsed.js_shell]

    @cached_property
    def page_index(self) -> dict[str, PageData]:
        idx: dict[str, PageData] = {}
        for p in self.crawl.pages:
            idx.setdefault(p.url, p)
        return idx

    def page_for(self, url: str) -> PageData | None:
        if self.origin:
            url = rebase_to_origin(url, self.origin)
        return self.page_index.get(url)

    @cached_property
    def inbound(self) -> dict[str, list[dict[str, str]]]:
        """Ic link hedefi -> o linki iceren sayfalar."""
        refs: dict[str, list[dict[str, str]]] = defaultdict(list)
        for p in self.html_pages:
            for link in p.parsed.links:
                if not link.internal:
                    continue
                key = rebase_to_origin(link.url, self.origin) if self.origin else link.url
                refs[key].append({"page": p.fetch.final_url, "text": link.text})
        return refs

    @cached_property
    def nav_links(self) -> dict[str, str]:
        """Ana sayfa navigasyonundaki ic linkler: url -> link metni."""
        home = self.home
        if home is None or home.parsed is None:
            return {}
        out: dict[str, str] = {}
        for link in home.parsed.links:
            if link.internal and link.in_nav:
                key = rebase_to_origin(link.url, self.origin) if self.origin else link.url
                out.setdefault(key, link.text)
        return out

    @cached_property
    def platform(self) -> str:
        markers = self.config.patterns.wordpress_html
        for p in self.html_pages:
            gen = (p.parsed.generator or "").lower()
            if gen.startswith("wordpress"):
                return "wordpress"
            body = (p.fetch.body or b"")[:400_000].decode("utf-8", "ignore").lower()
            if any(m in body for m in markers):
                return "wordpress"
        return "unknown"


DetectorFn = Callable[[ScanContext], Awaitable[CheckOutcome]]
RecheckFn = Callable[[SiteFetcher, str, dict[str, Any], Config], Awaitable[bool | None]]


@dataclass
class DetectorSpec:
    check_id: str
    fn: DetectorFn
    # True: siteden en az bir HTML sayfa gerekir (cekilemeyen sitede "skipped")
    needs_pages: bool


DETECTORS: dict[str, DetectorSpec] = {}
# Retry icin hedefli tekrar kontrol: True = bulgu hala var, False = yok, None = bilinmiyor
RECHECKS: dict[str, RecheckFn] = {}


def detector(check_id: str, *, needs_pages: bool = True):
    def wrap(fn: DetectorFn) -> DetectorFn:
        if check_id in DETECTORS:
            raise ValueError(f"detector iki kez kaydedildi: {check_id}")
        DETECTORS[check_id] = DetectorSpec(check_id, fn, needs_pages)
        return fn

    return wrap


def recheck(check_id: str):
    def wrap(fn: RecheckFn) -> RecheckFn:
        RECHECKS[check_id] = fn
        return fn

    return wrap


async def run_detectors(ctx: ScanContext) -> dict[str, CheckOutcome]:
    """Katalogdaki ve detector'u olan her kontrolu calistirir. Bir detector'un
    hatasi digerlerini durdurmaz, o kontrol icin `error` kaydi yazilir."""
    _ensure_loaded()
    outcomes: dict[str, CheckOutcome] = {}
    for check_id, check in ctx.config.catalog.items():
        spec = DETECTORS.get(check_id)
        if spec is None:
            continue
        if ctx.blocked:
            outcomes[check_id] = CheckOutcome.skipped("blocked", blocker=ctx.crawl.blocker)
            continue
        if spec.needs_pages and not ctx.html_pages:
            outcomes[check_id] = CheckOutcome.skipped("no_pages")
            continue
        if check.module == "wordpress" and ctx.platform != "wordpress":
            outcomes[check_id] = CheckOutcome.skipped("not_wordpress")
            continue
        try:
            outcomes[check_id] = await spec.fn(ctx)
        except Exception as exc:
            log.exception("detector %s failed", check_id)
            outcomes[check_id] = CheckOutcome("error", detail={"error": repr(exc)[:500]})
    return outcomes


def _ensure_loaded() -> None:
    # Detector modulleri import edilince kendilerini kaydeder.
    from seestatus.detectors import content, core, site, wordpress  # noqa: F401
