from sqlalchemy import func, select

from seestatus.pipeline.scan import run_scans
from seestatus.store.db import make_engine, make_session_factory
from seestatus.store.models import Page, Scan, Site
from tests.conftest import html


async def test_two_scans_same_site_baseline_then_weekly(tmp_path, mock, client, settings):
    mock.get("https://e.com/").respond(200, html=html('<a href="/a">a</a>'))
    mock.get("https://e.com/a").respond(200, html=html(""))
    mock.route().respond(404)
    sf = make_session_factory(make_engine(tmp_path / "t.db"))

    first = await run_scans(["e.com"], sf, settings, client=client)
    second = await run_scans(["https://e.com/"], sf, settings, client=client)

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

    out = await run_scans(["iyi.com", "kotu.com"], sf, settings, client=client)
    assert [s.status for s in out] == ["ok", "ok"]
    assert out[1].error_pages == 1
