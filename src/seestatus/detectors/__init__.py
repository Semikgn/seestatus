"""Kontrol detector'lari. Kayit ve calistirma `base` modulunde."""

# Detector modulleri import edilince kendilerini kaydeder (DETECTORS, RECHECKS).
from seestatus.detectors import content, core, site, wordpress  # noqa: E402, F401
from seestatus.detectors.base import (
    DETECTORS,
    RECHECKS,
    CheckOutcome,
    FindingDraft,
    ScanContext,
    norm_target,
    run_detectors,
)

__all__ = [
    "DETECTORS",
    "RECHECKS",
    "CheckOutcome",
    "FindingDraft",
    "ScanContext",
    "norm_target",
    "run_detectors",
]
