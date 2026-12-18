"""See Status prototip CLI."""

import asyncio
import dataclasses
import logging
from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.table import Table

from seestatus.pipeline.scan import ScanSummary, run_scans
from seestatus.settings import CrawlSettings
from seestatus.store.db import make_engine, make_session_factory
from seestatus.store.repo import recent_scans

app = typer.Typer(no_args_is_help=True, help="See Status prototipi: site tarama motoru.")
console = Console()

DEFAULT_DB = Path("data/seestatus.db")
DbOpt = Annotated[Path, typer.Option("--db", help="SQLite dosyasi")]
MaxPagesOpt = Annotated[int, typer.Option("--max-pages", help="Site basina en fazla sayfa")]
DelayOpt = Annotated[int, typer.Option("--delay-ms", help="Site basina istekler arasi bekleme")]


def _settings(max_pages: int, delay_ms: int) -> CrawlSettings:
    return dataclasses.replace(CrawlSettings(), max_pages=max_pages, per_site_delay_ms=delay_ms)


def _run(urls: list[str], db: Path, settings: CrawlSettings) -> None:
    logging.basicConfig(level=logging.WARNING)
    session_factory = make_session_factory(make_engine(db))

    def on_done(s: ScanSummary) -> None:
        blocker = f" [yellow]engel: {s.blocker}[/]" if s.blocker else ""
        if s.js_shell:
            shell = " [yellow]JS kabuğu[/]"
        elif s.thin_content:
            shell = " [yellow]ana sayfa çok az metin içeriyor[/]"
        else:
            shell = ""
        err = f" [red]{s.error}[/]" if s.error else ""
        console.print(
            f"[bold]{s.site_url}[/] → {s.status}, {s.pages_fetched} sayfa, "
            f"{s.duration_s:.0f} sn{blocker}{shell}{err}"
        )

    console.print(f"{len(urls)} site taranacak (aynı anda {settings.global_site_concurrency}).")
    summaries = asyncio.run(run_scans(urls, session_factory, settings, on_done=on_done))
    _print_summary(summaries)


def _print_summary(summaries: list[ScanSummary]) -> None:
    table = Table(title="Tarama özeti")
    table.add_column("Site", no_wrap=True)
    for col in ("Durum", "Engel", "JS", "İnce", "Sayfa", "Keşif", "Hatalı", "Süre", "Gecikme"):
        table.add_column(col)
    for s in summaries:
        table.add_row(
            s.site_url,
            s.status,
            s.blocker or "",
            "evet" if s.js_shell else "",
            "evet" if s.thin_content else "",
            str(s.pages_fetched),
            str(s.pages_discovered),
            str(s.error_pages),
            f"{s.duration_s:.0f} sn",
            f"{s.crawl_delay_s:g} sn",
        )
    console.print(table)
    ok = sum(1 for s in summaries if s.status in ("ok", "partial") and not s.blocker)
    console.print(f"Engelsiz taranan: {ok}/{len(summaries)}")


@app.command()
def scan(
    url: str,
    db: DbOpt = DEFAULT_DB,
    max_pages: MaxPagesOpt = 200,
    delay_ms: DelayOpt = 1000,
) -> None:
    """Tek bir siteyi tarar."""
    _run([url], db, _settings(max_pages, delay_ms))


@app.command()
def batch(
    file: Annotated[Path, typer.Argument(help="Her satırda bir site; # ile başlayan satır yorum")],
    db: DbOpt = DEFAULT_DB,
    max_pages: MaxPagesOpt = 200,
    delay_ms: DelayOpt = 1000,
) -> None:
    """Dosyadaki tüm siteleri tarar."""
    lines = file.read_text(encoding="utf-8").splitlines()
    urls = list(dict.fromkeys(ln.strip() for ln in lines if ln.strip() and not ln.startswith("#")))
    if not urls:
        raise typer.BadParameter("Dosyada site yok.")
    _run(urls, db, _settings(max_pages, delay_ms))


@app.command()
def scans(db: DbOpt = DEFAULT_DB, limit: int = 20) -> None:
    """Son taramaları listeler."""
    session_factory = make_session_factory(make_engine(db))
    table = Table(title="Son taramalar")
    table.add_column("Başlangıç", no_wrap=True)
    table.add_column("Site", no_wrap=True)
    for col in ("Tür", "Durum", "Engel", "Sayfa", "Süre", "Scan ID"):
        table.add_column(col)
    with session_factory() as session:
        for sc, site in recent_scans(session, limit):
            table.add_row(
                sc.started_at.strftime("%Y-%m-%d %H:%M"),
                site.url,
                sc.kind,
                sc.status,
                sc.blocker or "",
                f"{sc.pages_fetched}/{sc.pages_discovered}",
                f"{sc.duration_s:.0f} sn",
                str(sc.id)[:8],
            )
    console.print(table)


if __name__ == "__main__":
    app()
