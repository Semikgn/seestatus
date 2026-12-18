"""Kontrol katalogu ve tarama politikalarinin yuklenmesi.

Katalog `config/checks.yml` dosyasindan okunur, koda gomulmez (teknik spec §16).
Bu modul sadece standart kutuphane ve PyYAML kullanir, boylece veritabani ve
HTTP katmani olmadan test edilebilir.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal, get_args

import yaml

Severity = Literal["critical", "medium", "low"]
FpRisk = Literal["high", "medium", "low"]
TargetType = Literal["site", "url", "asset", "group"]
Module = Literal["core", "wordpress", "kvkk"]
Mode = Literal["finding", "info", "check_only"]
Notify = Literal["immediate", "none"]

DEFAULT_CONFIG_DIR = Path(__file__).resolve().parents[2] / "config"


class CatalogError(ValueError):
    """Katalog dosyasi bozuk ya da eksik."""


@dataclass(frozen=True, slots=True)
class Check:
    """Katalogdaki tek bir kontrol."""

    check_id: str
    severity: Severity
    fp_risk: FpRisk
    confirm_scans: int
    target_type: TargetType
    weight: int
    module: Module
    mode: Mode
    notify: Notify

    @property
    def is_critical(self) -> bool:
        return self.severity == "critical"

    @property
    def produces_findings(self) -> bool:
        """check_only kontroller panele bulgu dusurmez, sadece check_runs kaydi yazar."""
        return self.mode in ("finding", "info")


def _require(mapping: dict[str, Any], key: str, check_id: str) -> Any:
    if key not in mapping:
        raise CatalogError(f"{check_id}: '{key}' alani eksik")
    return mapping[key]


def _validate_literal(value: Any, allowed: tuple[str, ...], field: str, check_id: str) -> str:
    if value not in allowed:
        raise CatalogError(
            f"{check_id}: {field} '{value}' gecersiz, beklenen: {', '.join(allowed)}"
        )
    return str(value)


def _build_check(check_id: str, raw: Any) -> Check:
    if not isinstance(raw, dict):
        raise CatalogError(f"{check_id}: kontrol tanimi sozluk olmali")

    confirm_scans = _require(raw, "confirm_scans", check_id)
    if not isinstance(confirm_scans, int) or confirm_scans < 1:
        raise CatalogError(f"{check_id}: confirm_scans 1 veya daha buyuk bir tam sayi olmali")

    weight = _require(raw, "weight", check_id)
    if not isinstance(weight, int) or not 0 <= weight <= 100:
        raise CatalogError(f"{check_id}: weight 0 ile 100 arasinda bir tam sayi olmali")

    fp_risk = _validate_literal(
        _require(raw, "fp_risk", check_id), get_args(FpRisk), "fp_risk", check_id
    )
    if fp_risk == "high" and confirm_scans < 2:
        raise CatalogError(
            f"{check_id}: fp_risk 'high' olan kontrol en az 2 taramada onaylanmali (spec §8)"
        )

    return Check(
        check_id=check_id,
        severity=_validate_literal(
            _require(raw, "severity", check_id), get_args(Severity), "severity", check_id
        ),  # type: ignore[arg-type]
        fp_risk=fp_risk,  # type: ignore[arg-type]
        confirm_scans=confirm_scans,
        target_type=_validate_literal(
            _require(raw, "target_type", check_id), get_args(TargetType), "target_type", check_id
        ),  # type: ignore[arg-type]
        weight=weight,
        module=_validate_literal(
            _require(raw, "module", check_id), get_args(Module), "module", check_id
        ),  # type: ignore[arg-type]
        mode=_validate_literal(_require(raw, "mode", check_id), get_args(Mode), "mode", check_id),  # type: ignore[arg-type]
        notify=_validate_literal(
            _require(raw, "notify", check_id), get_args(Notify), "notify", check_id
        ),  # type: ignore[arg-type]
    )


def _read_yaml(path: Path) -> dict[str, Any]:
    if not path.exists():
        raise CatalogError(f"konfigurasyon dosyasi bulunamadi: {path}")
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise CatalogError(f"{path.name}: dosyanin kokunde sozluk beklenir")
    return data


def load_catalog(config_dir: Path | None = None) -> dict[str, Check]:
    """`checks.yml` dosyasini okur ve check_id -> Check sozlugu doner."""
    path = (config_dir or DEFAULT_CONFIG_DIR) / "checks.yml"
    data = _read_yaml(path)
    checks = data.get("checks")
    if not isinstance(checks, dict) or not checks:
        raise CatalogError(f"{path.name}: 'checks' bolumu bos")
    return {check_id: _build_check(check_id, raw) for check_id, raw in checks.items()}


def load_scanning_config(config_dir: Path | None = None) -> dict[str, Any]:
    """`scanning.yml` dosyasini okur. Icerik dogrulamasi ilgili modullerde yapilir."""
    return _read_yaml((config_dir or DEFAULT_CONFIG_DIR) / "scanning.yml")


def retry_policy_for(check: Check, scanning_config: dict[str, Any]) -> dict[str, Any]:
    """Kontrolun fp_risk degerine karsilik gelen retry politikasi."""
    policies = scanning_config.get("retry", {})
    if check.fp_risk not in policies:
        raise CatalogError(f"retry politikasi eksik: {check.fp_risk}")
    policy: dict[str, Any] = policies[check.fp_risk]
    return policy


@dataclass(frozen=True)
class Patterns:
    """`patterns.yml` icerigi; regex'ler derlenmis halde."""

    maintenance_text: tuple[str, ...]
    maintenance_html: tuple[str, ...]
    demo_paths: tuple[str, ...]
    demo_text: tuple[str, ...]
    analytics: dict[str, re.Pattern[str]]
    php_errors: tuple[re.Pattern[str], ...]
    wordpress_html: tuple[str, ...]


def load_patterns(config_dir: Path | None = None) -> Patterns:
    data = _read_yaml((config_dir or DEFAULT_CONFIG_DIR) / "patterns.yml")

    def words(key: str) -> tuple[str, ...]:
        values = data.get(key) or []
        if not isinstance(values, list):
            raise CatalogError(f"patterns.yml: '{key}' liste olmali")
        return tuple(str(v).lower() for v in values)

    try:
        analytics = {k: re.compile(v) for k, v in (data.get("analytics") or {}).items()}
        php_errors = tuple(
            re.compile(p, re.IGNORECASE | re.DOTALL) for p in data.get("php_errors") or []
        )
    except re.error as exc:
        raise CatalogError(f"patterns.yml: gecersiz regex: {exc}") from exc
    return Patterns(
        maintenance_text=words("maintenance_text"),
        maintenance_html=words("maintenance_html"),
        demo_paths=words("demo_paths"),
        demo_text=words("demo_text"),
        analytics=analytics,
        php_errors=php_errors,
        wordpress_html=words("wordpress_html"),
    )


@dataclass(frozen=True)
class Config:
    """Detector'larin ve bulgu yasam dongusunun ihtiyac duydugu tum konfigurasyon."""

    catalog: dict[str, Check]
    scanning: dict[str, Any]
    patterns: Patterns

    @property
    def thresholds(self) -> dict[str, Any]:
        return self.scanning.get("thresholds", {})


def load_config(config_dir: Path | None = None) -> Config:
    return Config(
        catalog=load_catalog(config_dir),
        scanning=load_scanning_config(config_dir),
        patterns=load_patterns(config_dir),
    )
