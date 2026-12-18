from sqlalchemy import func, select

from seestatus.pipeline.scan import run_scans
from seestatus.store.db import make_engine, make_session_factory
from seestatus.store.models import Page, Scan, Site
from tests.conftest import fake_ssl_probe, html


async def test_two_scans_same_site_baseline_then_weekly(tmp_path, mock, client, settings):
    mock.get("https://e.com/").respond(200, html=html('<a href="/a">a</a>'))
    mock.get("https://e.com/a").respond(200, html=html(""))
    mock.route().respond(404)
    sf = make_session_factory(make_engine(tmp_path / "t.db"))

    first = await run_scans(["e.com"], sf, settings, client=client, ssl_probe=fake_ssl_probe)
    second = await run_scans(
        ["https://e.com/"], sf, settings, client=client, ssl_probe=fake_ssl_probe
    )

    assert first[0].status == second[0].status == "ok"
    with sf() as s:
        assert s.scalar(select(func.count()).select_from(Site)) == 1
        kinds = s.scalars(select(Scan.kind).order_by(Scan.started_at)).all()
        assert kinds == ["baseline", "weekly"]
        assert s.scalar(select(func.count()).select_from(Page)) == 4


async def test_one_failing_site_does_not_stop_batch(tmp_path, mock, client, settings):
    mock.get("https://iyi.com/").respond(200, html=html(""))
    mock.get("https://kotu.com/").respond(500)
    mock.route().respond(404)
    sf = make_session_factory(make_engine(tmp_path / "t.db"))

    out = await run_scans(
        ["iyi.com", "kotu.com"], sf, settings, client=client, ssl_probe=fake_ssl_probe
    )
    assert [s.status for s in out] == ["ok", "ok"]
    assert out[1].error_pages == 1


async def test_end_to_end_findings_report_and_retry(tmp_path, mock, client, settings, config):
    from seestatus.output.report import write_reports
    from seestatus.pipeline.scan import run_rechecks
    from seestatus.store.models import CheckRun, Finding

    mock.get("https://e.com/").respond(
        200, html=html('<nav><a href="/iletisim">İletişim</a></nav>', title="Ana")
    )
    mock.get("https://e.com/iletisim").respond(404, html="yok")
    mock.route().respond(404)
    sf = make_session_factory(make_engine(tmp_path / "t.db"))

    out = await run_scans(["e.com"], sf, settings, client=client, ssl_probe=fake_ssl_probe)
    assert out[0].checks["nav_404"] == "fail"
    assert out[0].lifecycle.new_pending >= 1  # nav_404 iki taramada onaylanir

    with sf() as s:
        nav = s.scalars(select(Finding).where(Finding.check_id == "nav_404")).one()
        assert nav.state == "pending" and nav.baseline
        assert s.scalar(select(func.count()).select_from(CheckRun)) == len(out[0].checks)

    # Retry: link duzelmis -> aday elenir, panele hic dusmez
    mock.get("https://e.com/iletisim").respond(200, html=html("Artık var"))
    results = await run_rechecks(sf, settings, config=config, client=client, force=True)
    assert [(r.check_id, r.present, r.new_state) for r in results] == [
        ("nav_404", False, "discarded")
    ]

    with sf() as s:
        index, paths = write_reports(s, config, tmp_path / "out")
    page = paths[0].read_text(encoding="utf-8")
    assert "Meta açıklama yok" in page  # html() yardimcisi meta description uretmiyor
    assert "Yapılan kontroller" in page
    assert "e.com" in index.read_text(encoding="utf-8")


async def test_page_inventory_diff(tmp_path, mock, client, settings, config):
    from seestatus.output.report import build_site_report
    from seestatus.store.repo import find_site

    mock.get("https://e.com/").respond(200, html=html('<a href="/eski">eski</a>'))
    mock.get("https://e.com/eski").respond(200, html=html("eski"))
    mock.get("https://e.com/yeni").respond(200, html=html("yeni"))
    mock.route().respond(404)  # respx sirayla eslestirir; catch-all en sonda
    sf = make_session_factory(make_engine(tmp_path / "t.db"))
    await run_scans(["e.com"], sf, settings, client=client, ssl_probe=fake_ssl_probe)

    mock.get("https://e.com/").respond(200, html=html('<a href="/yeni">yeni</a>'))
    await run_scans(["e.com"], sf, settings, client=client, ssl_probe=fake_ssl_probe)

    with sf() as s:
        rep = build_site_report(s, find_site(s, "e.com"), config)
    assert rep.pages_added == ["https://e.com/yeni"]
    assert rep.pages_removed == ["https://e.com/eski"]
