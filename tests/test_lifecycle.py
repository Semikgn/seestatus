"""Bulgu yasam dongusu testleri. Spec §18 test kriterleri ve progress.md kararlari."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select

from seestatus.detectors.base import CheckOutcome, FindingDraft
from seestatus.lifecycle import apply_recheck, apply_scan, assign_buckets, aware, due_retries
from seestatus.store.db import make_engine, make_session_factory
from seestatus.store.models import CheckRun, Finding, Scan, Site

T0 = datetime(2026, 12, 1, 3, 0, tzinfo=UTC)


@pytest.fixture
def db(tmp_path):
    sf = make_session_factory(make_engine(tmp_path / "t.db"))
    with sf() as s:
        site = Site(url="https://e.com", label="e.com")
        s.add(site)
        s.commit()
        yield s, site


def run_scan(db, config, outcomes, week=0):
    """Bir taramayi simule eder; `week` T0'dan itibaren hafta."""
    session, site = db
    now = T0 + timedelta(weeks=week)
    kind = "weekly" if session.scalar(select(Scan.id).where(Scan.site_id == site.id)) else (
        "baseline")  # fmt: skip
    scan = Scan(site_id=site.id, kind=kind, status="ok", started_at=now)
    session.add(scan)
    session.flush()
    stats = apply_scan(session, site, scan, outcomes, config, now=now)
    session.commit()
    return stats


def fail(*targets, checked=None, **evidence):
    drafts = [FindingDraft(t, dict(evidence)) for t in targets] or [FindingDraft("", evidence)]
    return CheckOutcome.from_findings(drafts, checked)


def ok(checked=None):
    return CheckOutcome.from_findings([], checked)


def findings(db, check_id=None):
    session, site = db
    stmt = select(Finding).where(Finding.site_id == site.id)
    if check_id:
        stmt = stmt.where(Finding.check_id == check_id)
    return list(session.scalars(stmt))


# --- Spec §18 ------------------------------------------------------------------------


def test_same_finding_four_scans_one_record(db, config):
    """Dedup: ayni bulgu 4 ardisik taramada 1 kayit, confirm_count 4."""
    for week in range(4):
        run_scan(db, config, {"missing_title": fail("https://e.com/a")}, week)
    (f,) = findings(db)
    assert f.confirm_count == 4
    assert f.state == "open"
    assert f.baseline is True  # ilk kez baseline'da goruldu


def test_site_down_four_scans_does_not_stay_pending(db, config):
    """Yanlis negatif: 4 taramada 5xx veren site pending'de takilmaz."""
    states = []
    for week in range(4):
        run_scan(db, config, {"reachability": fail(status=503, kind="http_503")}, week)
        states.append(findings(db, "reachability")[0].state)
    assert states == ["pending", "open", "open", "open"]
    assert findings(db, "reachability")[0].bucket == "now"


def test_timeout_then_successful_retry_produces_no_finding(db, config):
    """Yanlis pozitif: tek seferlik hata retry'da duzelirse bulgu panele dusmez."""
    session, _ = db
    run_scan(db, config, {"reachability": fail(kind="timeout")})
    (f,) = findings(db)
    assert f.state == "pending" and f.next_retry_at is not None
    assert f.bucket is None  # pending panele dusmez

    due = due_retries(session, T0 + timedelta(hours=3))
    assert [d.id for d in due] == [f.id]
    apply_recheck(f, present=False, config=config, now=T0 + timedelta(hours=3))
    session.commit()

    assert f.state == "discarded"
    assert f.evidence["discarded_by"] == "retry"
    # Sonraki temiz tarama hicbir sey acmaz
    run_scan(db, config, {"reachability": ok()}, week=1)
    assert [x.state for x in findings(db)] == ["discarded"]


def test_retry_still_present_schedules_next_attempt(db, config):
    session, _ = db
    run_scan(db, config, {"slow_ttfb": fail("https://e.com/a", ttfb_ms=4000)})
    (f,) = findings(db)
    first = f.next_retry_at
    apply_recheck(f, present=True, config=config, now=T0 + timedelta(hours=2))
    assert f.state == "pending" and f.retry_count == 1
    assert aware(f.next_retry_at) > aware(first)  # 2. deneme 6 saat sonra
    apply_recheck(f, present=True, config=config, now=T0 + timedelta(hours=8))
    assert f.next_retry_at is None  # denemeler bitti, onay sonraki taramadan gelir


def test_verified_closed_reappears_as_reopened(db, config):
    """Durum makinesi: verified_closed tekrar gorulurse reopened, yeni kayit acilmaz."""
    session, _ = db
    run_scan(db, config, {"missing_title": fail("https://e.com/a")})
    (f,) = findings(db)
    f.state, f.verified_at = "verified_closed", T0 + timedelta(days=2)
    session.commit()

    stats = run_scan(db, config, {"missing_title": fail("https://e.com/a")}, week=1)

    assert len(findings(db)) == 1
    assert f.state == "reopened" and stats.reopened == 1
    assert f.bucket == "now"


# --- progress.md kararlari -----------------------------------------------------------


def test_dismissed_is_not_recreated(db, config):
    """K-07: reddedilen bulgu tekrar uretilmez."""
    session, _ = db
    run_scan(db, config, {"missing_title": fail("https://e.com/a")})
    findings(db)[0].state = "dismissed"
    session.commit()
    run_scan(db, config, {"missing_title": fail("https://e.com/a")}, week=1)
    (f,) = findings(db)
    assert f.state == "dismissed" and f.bucket is None


def test_agency_closed_but_still_seen_returns_to_open(db, config):
    """K-08."""
    session, _ = db
    run_scan(db, config, {"missing_title": fail("https://e.com/a")})
    findings(db)[0].state = "agency_closed"
    session.commit()
    run_scan(db, config, {"missing_title": fail("https://e.com/a")}, week=1)
    assert findings(db)[0].state == "open"


def test_open_finding_disappears_then_comes_back(db, config):
    """K-01: kendiliginden duzelen bulgu resolved_unclaimed; geri gelirse open + flap."""
    run_scan(db, config, {"missing_title": fail("https://e.com/a", checked={"https://e.com/a"})})
    run_scan(db, config, {"missing_title": ok(checked={"https://e.com/a"})}, week=1)
    (f,) = findings(db)
    assert f.state == "resolved_unclaimed" and f.resolved_at is not None
    assert f.bucket is None

    run_scan(db, config, {"missing_title": fail("https://e.com/a")}, week=2)
    assert f.state == "open" and f.flap_count == 1


def test_unchecked_target_is_not_resolved(db, config):
    """Sayfa limiti yuzunden cekilmeyen sayfadaki bulgu 'duzeldi' sayilmaz."""
    run_scan(db, config, {"missing_title": fail("https://e.com/a", checked={"https://e.com/a"})})
    run_scan(db, config, {"missing_title": ok(checked={"https://e.com/b"})}, week=1)
    assert findings(db)[0].state == "open"


def test_skipped_check_does_not_resolve(db, config):
    run_scan(db, config, {"missing_title": fail("https://e.com/a")})
    run_scan(db, config, {"missing_title": CheckOutcome.skipped("blocked")}, week=1)
    assert findings(db)[0].state == "open"


def test_pending_not_seen_again_is_discarded(db, config):
    run_scan(db, config, {"slow_ttfb": fail("https://e.com/a", checked={"https://e.com/a"})})
    stats = run_scan(db, config, {"slow_ttfb": ok(checked={"https://e.com/a"})}, week=1)
    (f,) = findings(db)
    assert f.state == "discarded" and stats.discarded == 1


def test_severity_change_updates_same_record(db, config):
    run_scan(db, config, {"ssl_expiry": CheckOutcome.from_findings(
        [FindingDraft("", {"days_left": 25}, severity="medium")])})  # fmt: skip
    run_scan(db, config, {"ssl_expiry": CheckOutcome.from_findings(
        [FindingDraft("", {"days_left": 5}, severity="critical")])}, week=1)  # fmt: skip
    (f,) = findings(db)
    assert f.severity == "critical" and f.bucket == "now"


def test_expired_after_90_days(db, config):
    run_scan(db, config, {"missing_title": fail("https://e.com/a")})
    # 14 hafta boyunca kontrol hic calismiyor (orn. site JS'e gecti)
    stats = run_scan(db, config, {}, week=14)
    assert findings(db)[0].state == "expired" and stats.expired == 1


def test_check_only_writes_check_run_but_no_finding(db, config):
    session, _ = db
    run_scan(db, config, {"cookie_notice_missing": fail()})
    assert findings(db) == []
    assert session.scalar(select(func.count()).select_from(CheckRun)) == 1


def test_info_mode_goes_to_info_bucket(db, config):
    run_scan(db, config, {"broken_external_link": fail("https://olu.com/x")})
    run_scan(db, config, {"broken_external_link": fail("https://olu.com/x")}, week=1)
    (f,) = findings(db)
    assert f.state == "open" and f.mode == "info" and f.bucket == "info"


# --- Kovalar -------------------------------------------------------------------------


def _f(check_id, severity, first_seen=T0, state="open", mode="finding"):
    return Finding(check_id=check_id, severity=severity, state=state, mode=mode,
                   first_seen=first_seen, dedup_key=check_id, target="")  # fmt: skip


def test_buckets_criticals_always_now_capacity_by_check(config):
    fs = [_f("reachability", "critical"), _f("nav_404", "critical")]
    # 7 farkli orta kontrol, en dusuk agirliklilar next'e kalmali (kapasite 8 - 2 kritik)
    mediums = ["form_action_broken", "redirect_loop", "mixed_content", "broken_internal_link",
               "missing_title", "slow_ttfb", "security_headers"]  # fmt: skip
    fs += [_f(c, "medium") for c in mediums]
    # Ayni kontrolun 10 bulgusu tek "is" sayilir
    fs += [_f("missing_meta_desc", "medium") for _ in range(10)]
    fs += [_f("missing_alt", "low"), _f("x", "medium", state="pending")]

    assign_buckets(fs, config, T0)

    bucket = {f.check_id: f.bucket for f in fs}
    assert bucket["reachability"] == bucket["nav_404"] == "now"
    now_mediums = {f.check_id for f in fs if f.bucket == "now" and f.severity == "medium"}
    assert len(now_mediums) == 6
    assert bucket["security_headers"] == "next"  # en dusuk agirlik (30)
    assert bucket["missing_alt"] == "archive"
    assert bucket["x"] is None  # pending gorunmez


def test_aging_lifts_old_low_weight_finding(config):
    """K-03: haftalarca bekleyen dusuk agirlikli madde yukari cikar."""
    old = _f("security_headers", "medium", first_seen=T0 - timedelta(weeks=8))  # 30 + 40
    newer = [_f(c, "medium") for c in ("missing_title", "slow_ttfb", "canonical_problem",
             "missing_meta_desc", "redirect_chain", "sitemap_missing", "h1_problem",
             "mixed_content")]  # fmt: skip
    assign_buckets([old, *newer], config, T0)
    assert old.bucket == "now"
