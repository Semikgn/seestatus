"""Veri modeli. Teknik spec'teki tablolarin prototip alt kumesi.

Prototipte ajans/kiraci yok; `agencies`, `reports`, `report_items` eklenmedi.
Prototip olcumleri icin spec'te olmayan birkac kolon var (blocker, js_shell, sure, kaynak).
Sema Postgres'e tasinabilir sekilde tutuldu.
"""

import uuid
from datetime import UTC, datetime

from sqlalchemy import JSON, ForeignKey, Index, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def _now() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    pass


class Site(Base):
    __tablename__ = "sites"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    url: Mapped[str] = mapped_column(String(500), unique=True)  # normalize edilmis origin
    label: Mapped[str] = mapped_column(String(200))
    platform: Mapped[str] = mapped_column(String(20), default="unknown")
    owner_email: Mapped[str | None] = mapped_column(String(200))
    owner_name: Mapped[str | None] = mapped_column(String(200))
    is_active: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = mapped_column(default=_now)

    scans: Mapped[list["Scan"]] = relationship(back_populates="site")


class Scan(Base):
    __tablename__ = "scans"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    site_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("sites.id"), index=True)
    kind: Mapped[str] = mapped_column(String(20))  # baseline | weekly | targeted
    started_at: Mapped[datetime] = mapped_column(default=_now)
    finished_at: Mapped[datetime | None]
    status: Mapped[str] = mapped_column(String(20))  # running | ok | partial | failed
    pages_discovered: Mapped[int] = mapped_column(default=0)
    pages_fetched: Mapped[int] = mapped_column(default=0)
    error: Mapped[str | None] = mapped_column(Text)
    # Prototip olcumleri
    origin: Mapped[str | None] = mapped_column(String(500))
    blocker: Mapped[str | None] = mapped_column(String(50))
    js_shell: Mapped[bool] = mapped_column(default=False)
    thin_content: Mapped[bool] = mapped_column(default=False)  # ana sayfa
    duration_s: Mapped[float] = mapped_column(default=0.0)
    request_count: Mapped[int] = mapped_column(default=0)
    crawl_delay_s: Mapped[float] = mapped_column(default=0.0)
    sitemap_url_count: Mapped[int] = mapped_column(default=0)
    skipped_by_robots: Mapped[int] = mapped_column(default=0)

    site: Mapped[Site] = relationship(back_populates="scans")
    pages: Mapped[list["Page"]] = relationship(back_populates="scan")


class Page(Base):
    __tablename__ = "pages"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    scan_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("scans.id"), index=True)
    url: Mapped[str] = mapped_column(Text)
    final_url: Mapped[str | None] = mapped_column(Text)
    status_code: Mapped[int | None]
    content_type: Mapped[str | None] = mapped_column(String(200))
    content_hash: Mapped[str | None] = mapped_column(String(64))
    ttfb_ms: Mapped[int | None]
    total_ms: Mapped[int | None]
    bytes: Mapped[int | None]
    depth: Mapped[int] = mapped_column(default=0)
    fetch_error: Mapped[str | None] = mapped_column(Text)
    # Prototip olcumleri
    source: Mapped[str] = mapped_column(String(20))  # root | sitemap | link
    redirect_hops: Mapped[int] = mapped_column(default=0)
    redirect_loop: Mapped[bool] = mapped_column(default=False)
    title: Mapped[str | None] = mapped_column(String(500))
    js_shell: Mapped[bool] = mapped_column(default=False)
    thin_content: Mapped[bool] = mapped_column(default=False)
    visible_text_len: Mapped[int | None]

    scan: Mapped[Scan] = relationship(back_populates="pages")


class Finding(Base):
    """Sprint 2'de doldurulacak."""

    __tablename__ = "findings"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    site_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("sites.id"), index=True)
    check_id: Mapped[str] = mapped_column(String(50))
    dedup_key: Mapped[str] = mapped_column(String(64), index=True)
    target: Mapped[str] = mapped_column(Text, default="")
    severity: Mapped[str] = mapped_column(String(10))  # critical | medium | low
    # pending | open | agency_closed | verified_closed | reopened | dismissed | expired
    state: Mapped[str] = mapped_column(String(20))
    bucket: Mapped[str | None] = mapped_column(String(10))  # now | next | archive
    evidence: Mapped[dict] = mapped_column(JSON, default=dict)
    first_seen: Mapped[datetime] = mapped_column(default=_now)
    last_seen: Mapped[datetime] = mapped_column(default=_now)
    confirm_count: Mapped[int] = mapped_column(default=1)
    retry_count: Mapped[int] = mapped_column(default=0)
    closed_claimed_at: Mapped[datetime | None]
    verified_at: Mapped[datetime | None]
    agency_note: Mapped[str | None] = mapped_column(Text)
    show_as_ongoing: Mapped[bool] = mapped_column(default=False)

    __table_args__ = (Index("ix_findings_site_check", "site_id", "check_id"),)


class CheckRun(Base):
    """Sprint 2'de doldurulacak."""

    __tablename__ = "check_runs"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    scan_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("scans.id"), index=True)
    check_id: Mapped[str] = mapped_column(String(50))
    result: Mapped[str] = mapped_column(String(10))  # pass | fail | skipped | error
    detail: Mapped[dict] = mapped_column(JSON, default=dict)
    ran_at: Mapped[datetime] = mapped_column(default=_now)
