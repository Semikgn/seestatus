"""Bulgu yasam dongusu: dedup, durum makinesi, kaybolma, yaslanma, kovalar, retry.

Spec §5, §8, §9, §10 ve progress.md kararlari K-01, K-03, K-07, K-08, K-12.
"""

import hashlib
import uuid
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from seestatus.catalog import Config, retry_policy_for
from seestatus.detectors.base import RECHECKS, CheckOutcome
from seestatus.store.models import CheckRun, Finding, Scan, Site

# Dedup sorgusunun baktigi durumlar. dismissed dahil: reddedilen bulgu tekrar uretilmez (K-07).
ACTIVE_STATES = ("pending", "open", "agency_closed", "reopened", "dismissed",
                 "resolved_unclaimed")  # fmt: skip
# Panelde gorunen durumlar
VISIBLE_STATES = ("open", "reopened", "agency_closed")
# Taramada gorulmezse "kayboldu" islemi uygulanan durumlar
DISAPPEARING_STATES = ("pending", "open", "reopened")


def dedup_key(site_id: uuid.UUID, check_id: str, target: str) -> str:
    return hashlib.sha256(f"{site_id}|{check_id}|{target}".encode()).hexdigest()


def aware(dt: datetime | None) -> datetime | None:
    """SQLite saat dilimini saklamaz; okunan degerleri UTC kabul et."""
    if dt is None or dt.tzinfo is not None:
        return dt
    return dt.replace(tzinfo=UTC)


@dataclass
class LifecycleStats:
    new_open: int = 0
    new_pending: int = 0
    confirmed: int = 0  # pending -> open
    reopened: int = 0
    seen_again: int = 0
    disappeared: int = 0  # open/reopened -> resolved_unclaimed
    discarded: int = 0  # pending -> discarded
    expired: int = 0
    by_check: dict[str, int] = field(default_factory=dict)


def apply_scan(
    session: Session,
    site: Site,
    scan: Scan,
    outcomes: dict[str, CheckOutcome],
    config: Config,
    now: datetime | None = None,
) -> LifecycleStats:
    """Bir taramanin detector sonuclarini check_runs ve findings tablolarina isler."""
    now = now or datetime.now(UTC)
    stats = LifecycleStats()
    is_baseline = scan.kind == "baseline"
    seen_ids: set[uuid.UUID] = set()

    existing = {
        f.dedup_key: f
        for f in session.scalars(
            select(Finding).where(Finding.site_id == site.id, Finding.state.in_(ACTIVE_STATES))
        )
    }

    for check_id, outcome in outcomes.items():
        check = config.catalog[check_id]
        session.add(
            CheckRun(
                scan_id=scan.id,
                check_id=check_id,
                result=outcome.result,
                detail={**outcome.detail, "findings": len(outcome.findings)},
                ran_at=now,
            )
        )
        if not check.produces_findings:
            continue  # check_only: sadece kontrol kaydi (K-06)
        stats.by_check[check_id] = len(outcome.findings)

        for draft in outcome.findings:
            key = dedup_key(site.id, check_id, draft.target)
            severity = draft.severity or check.severity
            f = existing.get(key)
            if f is not None:
                seen_ids.add(f.id)
                f.last_seen = now
                f.last_scan_id = scan.id
                if f.state == "dismissed":
                    continue  # reddedildi; sayac ve durum degismez
                f.confirm_count += 1
                f.evidence = draft.evidence
                f.severity = severity  # siddet degisimi yeni kayit acmaz (spec §9)
                stats.seen_again += 1
                if f.state == "pending" and f.confirm_count >= check.confirm_scans:
                    f.state, f.opened_at, f.next_retry_at = "open", now, None
                    stats.confirmed += 1
                elif f.state == "agency_closed":
                    f.state = "open"  # dogrulama gecikse de tarama sorunu goruyor (K-08)
                elif f.state == "resolved_unclaimed":
                    f.state, f.resolved_at, f.opened_at = "open", None, now
                    f.flap_count += 1
                    stats.reopened += 1
                continue

            closed = session.scalar(
                select(Finding)
                .where(Finding.dedup_key == key, Finding.state == "verified_closed")
                .order_by(Finding.verified_at.desc())
                .limit(1)
            )
            if closed is not None:
                closed.state = "reopened"
                closed.last_seen, closed.last_scan_id = now, scan.id
                closed.evidence, closed.severity = draft.evidence, severity
                closed.confirm_count += 1
                closed.flap_count += 1
                seen_ids.add(closed.id)
                existing[key] = closed
                stats.reopened += 1
                continue

            state = "open" if check.confirm_scans <= 1 else "pending"
            f = Finding(
                site_id=site.id,
                check_id=check_id,
                dedup_key=key,
                target=draft.target,
                severity=severity,
                state=state,
                mode=check.mode,
                evidence=draft.evidence,
                first_seen=now,
                last_seen=now,
                confirm_count=1,
                last_scan_id=scan.id,
                baseline=is_baseline,
                opened_at=now if state == "open" else None,
                next_retry_at=_first_retry(check_id, check, config, now) if state == "pending"
                else None,
            )  # fmt: skip
            session.add(f)
            session.flush()
            existing[key] = f
            seen_ids.add(f.id)
            if state == "open":
                stats.new_open += 1
            else:
                stats.new_pending += 1

    _handle_disappeared(existing.values(), seen_ids, outcomes, now, stats)
    _expire(session, site, config, now, stats)
    session.flush()
    assign_buckets(_site_findings(session, site), config, now)
    return stats


def _first_retry(check_id: str, check, config: Config, now: datetime) -> datetime | None:
    if check_id not in RECHECKS:
        return None
    delays = retry_policy_for(check, config.scanning).get("delays_s", [])
    return now + timedelta(seconds=delays[0]) if delays else None


def _handle_disappeared(findings, seen_ids, outcomes, now, stats: LifecycleStats) -> None:
    for f in findings:
        if f.id in seen_ids or f.state not in DISAPPEARING_STATES:
            continue
        outcome = outcomes.get(f.check_id)
        # Kontrol bu taramada calismadiysa ya da hedef degerlendirilmediyse dokunma.
        if outcome is None or outcome.result not in ("pass", "fail"):
            continue
        if outcome.checked is not None and f.target not in outcome.checked:
            continue
        if f.state == "pending":
            f.state, f.next_retry_at = "discarded", None
            f.evidence = {**f.evidence, "discarded_by": "next_scan"}
            stats.discarded += 1
        else:
            f.state, f.resolved_at = "resolved_unclaimed", now
            stats.disappeared += 1


def _expire(session: Session, site: Site, config: Config, now: datetime, stats) -> None:
    days = int(config.scanning.get("findings", {}).get("expire_after_days", 90))
    cutoff = now - timedelta(days=days)
    for f in session.scalars(
        select(Finding).where(
            Finding.site_id == site.id,
            Finding.state.in_(("pending", "open", "reopened", "resolved_unclaimed")),
            Finding.last_seen < cutoff,
        )
    ):
        f.state = "expired"
        stats.expired += 1


def _site_findings(session: Session, site: Site) -> list[Finding]:
    return list(session.scalars(select(Finding).where(Finding.site_id == site.id)))


def assign_buckets(findings: list[Finding], config: Config, now: datetime) -> None:
    """Spec §10 + yaslanma (K-03).

    Prototip karari: kapasite bulgu basina degil kontrol basina sayilir. "14 sayfada meta
    description yok" ajans icin tek istir (genelde tema sablonu); bulgu basina sayilirsa
    tek bir kontrol `now` kovasini doldurur.
    """
    b = config.scanning.get("buckets", {})
    capacity = int(b.get("now_capacity", 8))
    aging = float(b.get("aging_weight_per_week", 0))
    aging_cap = float(b.get("aging_cap", 0))

    groups: dict[tuple[str, str], list[Finding]] = defaultdict(list)
    for f in findings:
        if f.state not in VISIBLE_STATES:
            f.bucket = None
        elif f.mode == "info":
            f.bucket = "info"  # ajansin kontrolunde degil, ayri sekme (K-05)
        else:
            groups[(f.severity, f.check_id)].append(f)

    def score(item: tuple[tuple[str, str], list[Finding]]) -> tuple[float, datetime]:
        (_, check_id), fs = item
        oldest = min(aware(f.first_seen) for f in fs)
        weeks = (now - oldest).days / 7
        weight = config.catalog[check_id].weight if check_id in config.catalog else 0
        return (-(weight + min(aging_cap, aging * weeks)), oldest)

    crit = [g for g in groups.items() if g[0][0] == "critical"]
    med = sorted((g for g in groups.items() if g[0][0] == "medium"), key=score)
    low = [g for g in groups.items() if g[0][0] not in ("critical", "medium")]

    for _, fs in crit:
        for f in fs:
            f.bucket = "now"  # kritik asla kuyruga girmez
    slots = max(0, capacity - len(crit))
    for i, (_, fs) in enumerate(med):
        for f in fs:
            f.bucket = "now" if i < slots else "next"
    for _, fs in low:
        for f in fs:
            f.bucket = "archive"


# --- Retry ---------------------------------------------------------------------------


@dataclass
class RecheckResult:
    finding_id: str
    check_id: str
    target: str
    present: bool | None
    new_state: str


def due_retries(session: Session, now: datetime, force: bool = False) -> list[Finding]:
    stmt = select(Finding).where(
        Finding.state == "pending", Finding.next_retry_at.is_not(None)
    )  # fmt: skip
    if not force:
        stmt = stmt.where(Finding.next_retry_at <= now)
    return list(session.scalars(stmt))


def apply_recheck(f: Finding, present: bool | None, config: Config, now: datetime) -> str:
    """Retry sonucunu bulguya isler. Spec §8: retry'da kaybolan aday bulgu uretmez."""
    log: list[dict[str, Any]] = list(f.evidence.get("retries", []))
    log.append({"at": now.isoformat(), "present": present})
    f.evidence = {**f.evidence, "retries": log}
    if present is False:
        f.state, f.next_retry_at = "discarded", None
        f.evidence = {**f.evidence, "discarded_by": "retry"}
        return f.state
    f.retry_count += 1
    check = config.catalog[f.check_id]
    delays = retry_policy_for(check, config.scanning).get("delays_s", [])
    f.next_retry_at = (
        now + timedelta(seconds=delays[f.retry_count]) if f.retry_count < len(delays) else None
    )
    return f.state
