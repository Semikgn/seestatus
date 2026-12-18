"""See Status prototip CLI."""

import asyncio
import dataclasses
import json
import logging
import webbrowser
from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.table import Table

from seestatus.catalog import load_config
from seestatus.output.report import export_json, write_reports
from seestatus.pipeline.scan import ScanSummary, run_rechecks, run_scans
from seestatus.settings import CrawlSettings
from seestatus.store.db import make_engine, make_session_factory
from seestatus.store.repo import find_site, recent_scans

app = typer.Typer(no_args_is_help=True, help="See Status prototipi: site tarama motoru.")
console = Console()

DEFAULT_DB = Path("data/seestatus.db")
DEFAULT_OUT = Path("data/out")
DbOpt = Annotated[Path, typer.Option("--db", help="SQLite dosyasi")]
MaxPagesOpt = Annotated[int, typer.Option("--max-pages", help="Site basina en fazla sayfa")]
DelayOpt = Annotated[int, typer.Option("--delay-ms", help="Site basina istekler arasi bekleme")]
OutOpt = Annotated[Path, typer.Option("--out", help="HTML ciktilarin klasoru")]
NoChecksOpt = Annotated[
    bool, typer.Option("--no-checks", help="Sadece tara, kontrolleri calistirma")
]


def _settings(max_pages: int, delay_ms: int) -> CrawlSettings:
    return dataclasses.replace(CrawlSettings(), max_pages=max_pages, per_site_delay_ms=delay_ms)


def _run(
    urls: list[str], db: Path, settings: CrawlSettings, out: Path, run_checks: bool = True
) -> None:
    logging.basicConfig(level=logging.WARNING)
    session_factory = make_session_factory(make_engine(db))
    config = load_config()

    def on_done(s: ScanSummary) -> None:
        blocker = f" [yellow]engel: {s.blocker}[/]" if s.blocker else ""
        if s.js_shell:
            shell = " [yellow]JS kabuğu[/]"
        elif s.thin_content:
            shell = " [yellow]ana sayfa çok az metin içeriyor[/]"
        else:
            shell = ""
        err = f" [red]{s.error}[/]" if s.error else ""
        found = ""
        if s.lifecycle:
            lc = s.lifecycle
            found = f", yeni bulgu {lc.new_open} (+{lc.new_pending} onay bekliyor)"
        console.print(
            f"[bold]{s.site_url}[/] → {s.status}, {s.pages_fetched} sayfa, "
            f"{s.duration_s:.0f} sn{found}{blocker}{shell}{err}"
        )

    console.print(f"{len(urls)} site taranacak (aynı anda {settings.global_site_concurrency}).")
    summaries = asyncio.run(
        run_scans(
            urls, session_factory, settings, on_done=on_done, config=config,
            run_checks=run_checks,
        )
    )  # fmt: skip
    _print_summary(summaries)
    with session_factory() as session:
        index, _ = write_reports(session, config, out)
    console.print(f"Rapor: [link={index.resolve().as_uri()}]{index}[/]")


def _print_summary(summaries: list[ScanSummary]) -> None:
    table = Table(title="Tarama özeti")
    table.add_column("Site", no_wrap=True)
    for col in ("Durum", "Engel", "JS", "İnce", "Sayfa", "Keşif", "Hatalı", "Süre", "Gecikme",
                "Platform", "Sorunlu kontrol"):  # fmt: skip
        table.add_column(col)
    for s in summaries:
        fails = sum(1 for r in s.checks.values() if r == "fail")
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
            s.platform if s.platform != "unknown" else "",
            f"{fails}/{len(s.checks)}" if s.checks else "",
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
    out: OutOpt = DEFAULT_OUT,
    no_checks: NoChecksOpt = False,
) -> None:
    """Tek bir siteyi tarar ve kontrolleri çalıştırır."""
    _run([url], db, _settings(max_pages, delay_ms), out, not no_checks)


@app.command()
def batch(
    file: Annotated[Path, typer.Argument(help="Her satırda bir site; # ile başlayan satır yorum")],
    db: DbOpt = DEFAULT_DB,
    max_pages: MaxPagesOpt = 200,
    delay_ms: DelayOpt = 1000,
    out: OutOpt = DEFAULT_OUT,
    no_checks: NoChecksOpt = False,
) -> None:
    """Dosyadaki tüm siteleri tarar ve kontrolleri çalıştırır."""
    lines = file.read_text(encoding="utf-8").splitlines()
    urls = list(dict.fromkeys(ln.strip() for ln in lines if ln.strip() and not ln.startswith("#")))
    if not urls:
        raise typer.BadParameter("Dosyada site yok.")
    _run(urls, db, _settings(max_pages, delay_ms), out, not no_checks)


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


@app.command()
def show(
    site: Annotated[str, typer.Argument(help="Site adresi, örn. ornek.com")],
    db: DbOpt = DEFAULT_DB,
    out: OutOpt = DEFAULT_OUT,
    open_browser: Annotated[bool, typer.Option("--open/--no-open")] = True,
) -> None:
    """Sitenin bulgu sayfasını üretir ve tarayıcıda açar."""
    session_factory = make_session_factory(make_engine(db))
    with session_factory() as session:
        found = find_site(session, site)
        if found is None:
            raise typer.BadParameter(f"{site} veritabanında yok. Önce tarayın.")
        _, paths = write_reports(session, load_config(), out, [found])
    console.print(f"Yazıldı: {paths[0]}")
    if open_browser:
        webbrowser.open(paths[0].resolve().as_uri())


@app.command()
def report(
    db: DbOpt = DEFAULT_DB,
    out: OutOpt = DEFAULT_OUT,
    open_browser: Annotated[bool, typer.Option("--open/--no-open")] = False,
) -> None:
    """Tüm siteler için HTML sayfalarını ve genel bakışı (index.html) üretir."""
    session_factory = make_session_factory(make_engine(db))
    with session_factory() as session:
        index, paths = write_reports(session, load_config(), out)
    console.print(f"{len(paths)} site sayfası ve {index} yazıldı.")
    if open_browser:
        webbrowser.open(index.resolve().as_uri())


@app.command()
def recheck(
    db: DbOpt = DEFAULT_DB,
    force: Annotated[
        bool, typer.Option("--force", help="Zamanı gelmemiş retry'ları da şimdi koş")
    ] = False,
    delay_ms: DelayOpt = 1000,
) -> None:
    """Onay bekleyen bulguların zamanı gelen retry'larını koşar (yanlış pozitif filtresi)."""
    logging.basicConfig(level=logging.WARNING)
    session_factory = make_session_factory(make_engine(db))
    settings = _settings(200, delay_ms)
    results = asyncio.run(run_rechecks(session_factory, settings, force=force))
    if not results:
        console.print("Zamanı gelen retry yok.")
        return
    table = Table(title="Retry sonuçları")
    for col in ("Kontrol", "Hedef", "Hâlâ var mı", "Durum"):
        table.add_column(col)
    for r in results:
        present = {True: "evet", False: "hayır", None: "bilinmiyor"}[r.present]
        table.add_row(r.check_id, r.target or "(site)", present, r.new_state)
    console.print(table)


@app.command()
def export(
    site: Annotated[str, typer.Argument(help="Site adresi")],
    db: DbOpt = DEFAULT_DB,
    out: Annotated[Path | None, typer.Option("--out", help="JSON dosyası")] = None,
) -> None:
    """Sitenin tüm bulgularını JSON olarak verir."""
    session_factory = make_session_factory(make_engine(db))
    with session_factory() as session:
        found = find_site(session, site)
        if found is None:
            raise typer.BadParameter(f"{site} veritabanında yok.")
        data = json.dumps(export_json(session, found), ensure_ascii=False, indent=2)
    if out:
        out.write_text(data, encoding="utf-8")
        console.print(f"Yazıldı: {out}")
    else:
        print(data)


if __name__ == "__main__":
    app()
