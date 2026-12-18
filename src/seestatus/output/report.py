"""Admin icin HTML bulgu dokumu: site sayfasi ve tum sitelerin genel bakisi.

Sunucu yok; tek dosyalik HTML'ler uretilir ve tarayicida acilir. Sprint 3'te etiketleme
butonlari bu sayfalara eklenecek.
"""

import json
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from jinja2 import Environment, PackageLoader, select_autoescape
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from seestatus.catalog import Config
from seestatus.store.models import CheckRun, Finding, Page, Scan, Site

CHECK_LABELS = {
    "reachability": "Site erişilemiyor",
    "ssl_expiry": "SSL sertifikasının süresi doluyor",
    "ssl_chain": "SSL sertifika zinciri hatalı",
    "accidental_noindex": "Site arama motorlarına kapalı",
    "nav_404": "Menüdeki link kırık",
    "maintenance_mode": "Site bakım modunda",
    "form_action_broken": "Form gönderimi bozuk",
    "redirect_loop": "Yönlendirme döngüsü",
    "mixed_content": "Güvensiz (http) kaynak",
    "broken_internal_link": "Kırık iç link",
    "missing_title": "Sayfa başlığı yok",
    "slow_ttfb": "Sunucu yavaş yanıt veriyor",
    "canonical_problem": "Canonical etiketi sorunlu",
    "missing_meta_desc": "Meta açıklama yok",
    "redirect_chain": "Uzun yönlendirme zinciri",
    "sitemap_missing": "Sitemap bulunamadı",
    "h1_problem": "H1 başlığı yok ya da birden fazla",
    "security_headers": "Güvenlik başlıkları eksik",
    "heavy_image": "Çok büyük görsel",
    "broken_external_link": "Kırık dış link",
    "demo_content": "Tema demo içeriği yayında",
    "analytics_missing": "Analytics etiketi eksik",
    "duplicate_title": "Aynı başlık birden fazla sayfada",
    "missing_alt": "Görselde alt metni yok",
    "duplicate_meta_desc": "Aynı açıklama birden fazla sayfada",
    "missing_lang": "Sayfa dili belirtilmemiş",
    "missing_favicon": "Favicon yok",
    "wp_users_endpoint": "WordPress kullanıcı listesi açık",
    "wp_debug_output": "Sayfada PHP hata çıktısı",
    "wp_readme_exposed": "WordPress readme.html açık",
    "wp_xmlrpc_open": "WordPress XML-RPC açık",
    "wp_version_leak": "WordPress sürümü görünüyor",
    "cookie_notice_missing": "Çerez bildirimi",
    "privacy_policy_missing": "Gizlilik politikası",
    "form_consent_missing": "Form rıza kutusu",
    "contact_info_missing": "İletişim bilgisi",
}
STATE_LABELS = {
    "pending": "Onay bekliyor",
    "open": "Açık",
    "agency_closed": "Ajans kapattı",
    "verified_closed": "Doğrulandı",
    "reopened": "Yeniden açıldı",
    "dismissed": "Reddedildi",
    "expired": "Süresi doldu",
    "resolved_unclaimed": "Kendiliğinden düzeldi",
    "discarded": "Elendi (FP filtresi)",
}
RESULT_LABELS = {"pass": "geçti", "fail": "sorun", "skipped": "atlandı", "error": "hata"}
SEVERITY_LABELS = {"critical": "Kritik", "medium": "Orta", "low": "Düşük"}
BUCKETS = (("now", "Şimdi"), ("next", "Sırada"), ("archive", "Arşiv"), ("info", "Bilgi"))


def label(check_id: str) -> str:
    return CHECK_LABELS.get(check_id, check_id)


@dataclass
class Group:
    check_id: str
    severity: str
    findings: list[Finding]

    @property
    def label(self) -> str:
        return label(self.check_id)

    @property
    def first_seen(self) -> datetime:
        return min(f.first_seen for f in self.findings)

    @property
    def any_baseline(self) -> bool:
        return any(f.baseline for f in self.findings)


@dataclass
class SiteReport:
    site: Site
    scan: Scan | None
    buckets: dict[str, list[Group]] = field(default_factory=dict)
    pending: list[Finding] = field(default_factory=list)
    resolved: list[Finding] = field(default_factory=list)
    discarded: list[Finding] = field(default_factory=list)
    check_runs: list[CheckRun] = field(default_factory=list)
    scan_count: int = 0
    # Onceki taramaya gore sayfa envanteri farki (None: karsilastirilacak tarama yok)
    pages_added: list[str] | None = None
    pages_removed: list[str] | None = None

    @property
    def counts(self) -> dict[str, int]:
        return {k: sum(len(g.findings) for g in v) for k, v in self.buckets.items()}

    @property
    def task_counts(self) -> dict[str, int]:
        return {k: len(v) for k, v in self.buckets.items()}

    @property
    def critical_count(self) -> int:
        return sum(1 for g in self.buckets.get("now", []) if g.severity == "critical")


def build_site_report(session: Session, site: Site, config: Config) -> SiteReport:
    scan = session.scalar(
        select(Scan).where(Scan.site_id == site.id).order_by(Scan.started_at.desc()).limit(1)
    )
    rep = SiteReport(site=site, scan=scan)
    rep.scan_count = session.scalar(
        select(func.count()).select_from(Scan).where(Scan.site_id == site.id)
    )
    findings = list(session.scalars(select(Finding).where(Finding.site_id == site.id)))
    grouped: dict[tuple[str, str, str], list[Finding]] = defaultdict(list)
    for f in findings:
        if f.bucket:
            grouped[(f.bucket, f.check_id, f.severity)].append(f)
        elif f.state == "pending":
            rep.pending.append(f)
        elif f.state == "resolved_unclaimed":
            rep.resolved.append(f)
        elif f.state == "discarded":
            rep.discarded.append(f)
    for key, _ in BUCKETS:
        groups = [
            Group(check_id, sev, sorted(fs, key=lambda f: f.target))
            for (bucket, check_id, sev), fs in grouped.items()
            if bucket == key
        ]
        weight = {c: config.catalog[c].weight if c in config.catalog else 0 for c in
                  {g.check_id for g in groups}}  # fmt: skip
        groups.sort(key=lambda g: (g.severity != "critical", -weight[g.check_id]))
        rep.buckets[key] = groups
    _inventory_diff(session, site, scan, rep)
    if scan is not None:
        rep.check_runs = sorted(
            session.scalars(select(CheckRun).where(CheckRun.scan_id == scan.id)),
            key=lambda r: (("fail", "error", "pass", "skipped").index(r.result), r.check_id),
        )
    return rep


def _inventory_diff(session: Session, site: Site, scan: Scan | None, rep: SiteReport) -> None:
    """Son iki basarili taramanin sayfa listesini karsilastirir. Iki tarama da sayfa
    limitine takildiysa fark kesif sirasindan da gelebilir; o yuzden sadece 200 donen
    sayfalara bakilir ve sonuc bilgi amaclidir."""
    if scan is None:
        return
    prev = session.scalar(
        select(Scan)
        .where(Scan.site_id == site.id, Scan.started_at < scan.started_at,
               Scan.status.in_(("ok", "partial")))
        .order_by(Scan.started_at.desc())
        .limit(1)
    )  # fmt: skip
    if prev is None:
        return

    def urls(sc: Scan) -> set[str]:
        return set(
            session.scalars(select(Page.url).where(Page.scan_id == sc.id, Page.status_code == 200))
        )

    now_urls, prev_urls = urls(scan), urls(prev)
    rep.pages_added = sorted(now_urls - prev_urls)
    rep.pages_removed = sorted(prev_urls - now_urls)


def _env() -> Environment:
    env = Environment(
        loader=PackageLoader("seestatus.output", "templates"),
        autoescape=select_autoescape(["html", "j2"]),
        trim_blocks=True,
        lstrip_blocks=True,
    )
    env.globals.update(
        label=label,
        STATE_LABELS=STATE_LABELS,
        RESULT_LABELS=RESULT_LABELS,
        SEVERITY_LABELS=SEVERITY_LABELS,
        BUCKETS=BUCKETS,
    )
    env.filters["dt"] = lambda d: d.strftime("%d.%m.%Y %H:%M") if d else "—"
    env.filters["day"] = lambda d: d.strftime("%d.%m.%Y") if d else "—"
    env.filters["host"] = lambda u: urlsplit(u).hostname or u
    env.filters["path"] = _short_path
    env.filters["evidence"] = evidence_items
    env.filters["detail"] = detail_text
    return env


def _short_path(url: str) -> str:
    if not url.startswith(("http://", "https://")):
        return url
    parts = urlsplit(url)
    return (parts.path or "/") + (f"?{parts.query}" if parts.query else "")


# Kanit alanlarinin Turkce adlari; listede olmayanlar ham adla gosterilir.
EVIDENCE_LABELS = {
    "status": "HTTP durumu", "error": "Hata", "kind": "Tür", "attempts": "Deneme",
    "anchor_text": "Link metni", "referrers": "Linkin bulunduğu sayfalar", "hops": "Zincir",
    "final_url": "Son adres", "h1_count": "H1 sayısı", "problem": "Sorun",
    "canonical": "Canonical", "resources": "Kaynaklar", "count": "Adet", "total": "Toplam",
    "examples": "Örnekler", "action": "Form action", "ttfb_ms": "İlk bayt (ms)",
    "threshold_ms": "Eşik (ms)", "bytes": "Boyut", "pages": "Sayfalar", "missing": "Eksik",
    "days_left": "Kalan gün", "expires_at": "Bitiş", "issuer": "Veren",
    "error_type": "Hata türü", "sources": "Kaynak", "slugs": "Kullanıcılar",
    "version": "Sürüm", "generator": "Generator", "snippet": "Çıktı", "signals": "Sinyaller",
    "same_as_home": "Ana sayfayla aynı", "text_sample": "Metin", "title": "Başlık",
    "urls": "Adresler", "pages_with_text": "Demo metinli sayfalar", "coverage": "Kapsam",
    "pages_without": "Etiketsiz sayfalar", "tags": "Bulunan etiketler", "value": "Değer",
    "declared_in_robots": "robots.txt'te", "tried": "Denenen", "retries": "Retry geçmişi",
    "discarded_by": "Eleyen", "method": "Yöntem", "declared": "Tanımlı",
}  # fmt: skip
HIDDEN_EVIDENCE = {"url", "patterns", "url_hits", "text_hits", "coverage_ratio", "threshold"}


def evidence_items(evidence: dict[str, Any]) -> list[tuple[str, Any]]:
    out = []
    for key, value in evidence.items():
        if key in HIDDEN_EVIDENCE or value in (None, "", [], {}):
            continue
        if key == "bytes" and isinstance(value, int):
            value = f"{value / 1024 / 1024:.1f} MB"
        out.append((EVIDENCE_LABELS.get(key, key), value))
    return out


def detail_text(detail: dict[str, Any]) -> str:
    parts = []
    for key, value in detail.items():
        if key == "findings" or value in (None, "", [], {}):
            continue
        if isinstance(value, (dict, list)):
            value = json.dumps(value, ensure_ascii=False)
        parts.append(f"{key}: {value}")
    return " · ".join(parts)


def render_site(rep: SiteReport) -> str:
    return _env().get_template("site.html.j2").render(r=rep)


def render_index(reports: list[SiteReport], generated_at: datetime) -> str:
    return _env().get_template("index.html.j2").render(reports=reports, now=generated_at)


def site_filename(site: Site) -> str:
    host = urlsplit(site.url).hostname or "site"
    return f"{host}.html"


def write_reports(
    session: Session, config: Config, out_dir: Path, sites: list[Site] | None = None
) -> tuple[Path, list[Path]]:
    """Secilen (varsayilan: tum) siteler icin site sayfalari ve index.html yazar."""
    out_dir.mkdir(parents=True, exist_ok=True)
    all_sites = list(session.scalars(select(Site).order_by(Site.url)))
    reports = [build_site_report(session, s, config) for s in all_sites]
    wanted = {s.id for s in (sites or all_sites)}
    paths = []
    for rep in reports:
        if rep.site.id in wanted:
            path = out_dir / site_filename(rep.site)
            path.write_text(render_site(rep), encoding="utf-8")
            paths.append(path)
    index = out_dir / "index.html"
    index.write_text(render_index(reports, datetime.now()), encoding="utf-8")
    return index, paths


def export_json(session: Session, site: Site) -> dict[str, Any]:
    findings = session.scalars(select(Finding).where(Finding.site_id == site.id))
    return {
        "site": site.url,
        "platform": site.platform,
        "findings": [
            {
                "id": str(f.id),
                "check_id": f.check_id,
                "label": label(f.check_id),
                "severity": f.severity,
                "state": f.state,
                "bucket": f.bucket,
                "mode": f.mode,
                "target": f.target,
                "evidence": f.evidence,
                "first_seen": f.first_seen.isoformat(),
                "last_seen": f.last_seen.isoformat(),
                "confirm_count": f.confirm_count,
                "baseline": f.baseline,
                "flap_count": f.flap_count,
            }
            for f in findings
        ],
    }
