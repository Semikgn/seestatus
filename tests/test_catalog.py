"""Katalog dogrulama testleri.

Bu testler urunun degismez kurallarini konfigurasyon seviyesinde korur. Katalog
elle duzenlenen bir dosya, bir yazim hatasi uretimde yanlis bulgu demek.
"""

from __future__ import annotations

import pytest

from seestatus.catalog import (
    CatalogError,
    load_catalog,
    load_scanning_config,
    retry_policy_for,
)


@pytest.fixture(scope="module")
def catalog():
    return load_catalog()


@pytest.fixture(scope="module")
def scanning():
    return load_scanning_config()


def test_catalog_loads(catalog):
    assert len(catalog) >= 30
    assert catalog["reachability"].is_critical


def test_check_id_matches_key(catalog):
    for check_id, check in catalog.items():
        assert check.check_id == check_id


def test_high_fp_risk_needs_two_scans(catalog):
    """Yanlis pozitif riski yuksek kontrol tek taramada open olamaz (spec §8)."""
    for check in catalog.values():
        if check.fp_risk == "high":
            assert check.confirm_scans >= 2, check.check_id


def test_ssl_expiry_is_deterministic(catalog):
    """Sertifika verisi kesin, bu kontrol asla pending durumunda beklemez (spec §8)."""
    assert catalog["ssl_expiry"].confirm_scans == 1
    assert catalog["ssl_expiry"].fp_risk == "low"


def test_criticals_notify_immediately(catalog):
    """Kritik bulgular kuyruga girmez, uretildigi anda bildirim tetikler (spec §2.6)."""
    for check in catalog.values():
        if check.is_critical:
            assert check.notify == "immediate", check.check_id
        else:
            assert check.notify == "none", check.check_id


def test_kvkk_module_is_check_only(catalog):
    """KVKK kontrolleri panele bulgu dusurmez, sadece kontrol kaydi uretir (karar K-06)."""
    kvkk = [c for c in catalog.values() if c.module == "kvkk"]
    assert kvkk
    for check in kvkk:
        assert check.mode == "check_only", check.check_id
        assert check.weight == 0, check.check_id


def test_only_findings_carry_weight(catalog):
    """Kova siralamasi sadece panele dusen bulgular icin anlamli."""
    for check in catalog.values():
        if check.mode == "check_only":
            assert check.weight == 0, check.check_id
        if check.mode == "finding" and check.module != "kvkk":
            assert check.weight > 0, check.check_id


def test_every_check_has_retry_policy(catalog, scanning):
    for check in catalog.values():
        policy = retry_policy_for(check, scanning)
        assert policy["attempts"] >= 1
        assert len(policy["delays_s"]) == policy["attempts"] - 1, check.check_id


def test_retry_delays_are_long_enough(scanning):
    """30 saniyelik retry gece yuku kaynakli timeout u elemiyor (spec §8)."""
    assert min(scanning["retry"]["high"]["delays_s"]) >= 3600


def test_report_offsets_are_ordered(scanning):
    """Hatirlatma, taslak ve gonderim bu sirada olmali: -8, -6, -3."""
    report = scanning["report"]
    assert report["reminder_offset_days"] < report["draft_offset_days"]
    assert report["draft_offset_days"] < report["send_offset_days"]
    assert report["send_offset_days"] < 0


def test_invalid_check_is_rejected(tmp_path):
    (tmp_path / "checks.yml").write_text(
        "version: 1\nchecks:\n  bad_check:\n    severity: catastrophic\n", encoding="utf-8"
    )
    with pytest.raises(CatalogError):
        load_catalog(tmp_path)


def test_high_fp_risk_with_single_scan_is_rejected(tmp_path):
    (tmp_path / "checks.yml").write_text(
        "version: 1\n"
        "checks:\n"
        "  sloppy:\n"
        "    severity: medium\n"
        "    fp_risk: high\n"
        "    confirm_scans: 1\n"
        "    target_type: url\n"
        "    weight: 10\n"
        "    module: core\n"
        "    mode: finding\n"
        "    notify: none\n",
        encoding="utf-8",
    )
    with pytest.raises(CatalogError, match="2 taramada"):
        load_catalog(tmp_path)
