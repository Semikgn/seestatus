"""Detector testleri: sabit HTML'ler respx ile sunulur, gercek crawler'dan gecer."""

from datetime import UTC, datetime, timedelta

import pytest

from seestatus.crawler.crawler import crawl_site
from seestatus.crawler.fetcher import SiteFetcher
from seestatus.crawler.tls import SslInfo
from seestatus.detectors import ScanContext, run_detectors

FILLER = "Bu sayfada ziyaretçinin okuyacağı yeterince uzun ve gerçek bir metin var. " * 6
GOOD_HEADERS = {
    "Strict-Transport-Security": "max-age=31536000",
    "X-Frame-Options": "SAMEORIGIN",
    "X-Content-Type-Options": "nosniff",
}


def page(
    title="Sayfa",
    body="",
    desc="Açıklama metni",
    head_extra="",
    lang="tr",
    canonical: str | None = "self",
    url="https://e.com/",
    h1="Başlık",
    text=FILLER,
) -> str:
    canon = ""
    if canonical == "self":
        canon = f'<link rel="canonical" href="{url}">'
    elif canonical:
        canon = f'<link rel="canonical" href="{canonical}">'
    desc_tag = f'<meta name="description" content="{desc}">' if desc is not None else ""
    title_tag = f"<title>{title}</title>" if title is not None else ""
    lang_attr = f' lang="{lang}"' if lang else ""
    h1_tag = f"<h1>{h1}</h1>" if h1 else ""
    return (
        f"<html{lang_attr}><head>{title_tag}{desc_tag}{canon}"
        f'<link rel="icon" href="/favicon.png">{head_extra}</head>'
        f"<body>{h1_tag}{body}<p>{text}</p></body></html>"
    )


SITEMAP_TPL = '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{}</urlset>'


def sitemap(*paths: str) -> str:
    return SITEMAP_TPL.format("".join(f"<url><loc>https://e.com{p}</loc></url>" for p in paths))


def base_routes(mock, robots="User-agent: *\nAllow: /\n", sitemap_paths=()):
    mock.get("https://e.com/robots.txt").respond(200, text=robots)
    if sitemap_paths is not None:
        mock.get("https://e.com/sitemap.xml").respond(200, text=sitemap(*sitemap_paths))
    mock.head("https://e.com/favicon.png").respond(200)


def ssl_ok(days=200) -> SslInfo:
    return SslInfo(host="e.com", ok=True, expires_at=datetime.now(UTC) + timedelta(days=days),
                   issuer="Test CA")  # fmt: skip


async def scan(client, settings, config, url="https://e.com", ssl=None):
    fetcher = SiteFetcher(client, settings)
    crawl = await crawl_site(url, client, settings, fetcher)
    ctx = ScanContext(
        site_url=url, crawl=crawl, config=config, settings=settings,
        fetcher=fetcher, client=client, ssl=ssl or ssl_ok(),
    )  # fmt: skip
    return ctx, await run_detectors(ctx)


def targets(outcome) -> set[str]:
    return {f.target for f in outcome.findings}


async def test_healthy_site(mock, client, settings, config):
    mock.get("https://e.com/").respond(
        200,
        headers=GOOD_HEADERS,
        html=page(body='<nav><a href="/hakkimizda">Hakkımızda</a></nav>'),
    )
    mock.get("https://e.com/hakkimizda").respond(
        200, html=page("Hakkımızda", url="https://e.com/hakkimizda")
    )
    base_routes(mock, sitemap_paths=("/hakkimizda",))
    mock.route().respond(404)

    _, out = await scan(client, settings, config)

    for check_id in (
        "reachability", "ssl_expiry", "ssl_chain", "accidental_noindex", "nav_404",
        "broken_internal_link", "missing_title", "missing_meta_desc", "h1_problem",
        "canonical_problem", "mixed_content", "security_headers", "sitemap_missing",
        "missing_favicon", "missing_lang", "missing_alt", "duplicate_title",
        "maintenance_mode", "demo_content", "redirect_chain", "redirect_loop",
    ):  # fmt: skip
        assert out[check_id].result == "pass", (check_id, out[check_id])
    assert out["wp_readme_exposed"].result == "skipped"  # WordPress degil
    # Her kontrol bir sonuc uretir (check_runs kaydi icin)
    assert len(out) == len([c for c in config.catalog if not c.startswith(
        ("cookie_", "privacy_", "form_consent", "contact_"))])  # fmt: skip


async def test_page_level_problems(mock, client, settings, config):
    home = page(
        body=(
            '<nav><a href="/iletisim">İletişim</a><a href="/hizmetler">Hizmetler</a></nav>'
            '<a href="/eski-kampanya">Kampanya</a><a href="/yonlen">Yönlen</a>'
            '<img src="/a.jpg"><img src="/b.jpg" alt="">'
            '<img src="http://e.com/c.jpg" alt="c">'
            '<form action="mailto:info@e.com" method="post"></form>'
        ),
    )
    mock.get("https://e.com/").respond(200, html=home)
    mock.get("https://e.com/iletisim").respond(404, html="yok")
    mock.get("https://e.com/eski-kampanya").respond(404, html="yok")
    mock.get("https://e.com/hizmetler").respond(
        200,
        html=page(title=None, desc=None, lang=None, canonical="https://baska.com/x",
                  h1=None, url="https://e.com/hizmetler", body="<h1>a</h1><h1>b</h1>"),
    )  # fmt: skip
    mock.get("https://e.com/yonlen").respond(301, headers={"Location": "/y1"})
    mock.get("https://e.com/y1").respond(301, headers={"Location": "/y2"})
    mock.get("https://e.com/y2").respond(301, headers={"Location": "/son"})
    mock.get("https://e.com/son").respond(200, html=page("Sayfa", url="https://e.com/son"))
    base_routes(mock, sitemap_paths=None)
    mock.route().respond(404)

    _, out = await scan(client, settings, config)

    assert targets(out["nav_404"]) == {"https://e.com/iletisim"}
    assert out["nav_404"].findings[0].evidence["anchor_text"] == "İletişim"
    # Menudeki kirik link nav_404'te; burada sadece menu disindaki
    assert targets(out["broken_internal_link"]) == {"https://e.com/eski-kampanya"}
    refs = out["broken_internal_link"].findings[0].evidence["referrers"]
    assert refs[0]["page"] == "https://e.com/"
    assert targets(out["missing_title"]) == {"https://e.com/hizmetler"}
    assert targets(out["missing_meta_desc"]) == {"https://e.com/hizmetler"}
    assert targets(out["missing_lang"]) == {"https://e.com/hizmetler"}
    assert out["h1_problem"].findings[0].evidence["h1_count"] == 2
    assert out["canonical_problem"].findings[0].evidence["problem"] == "other_origin"
    # alt="" dekoratif gorsel icin gecerli; sadece hic alt olmayan sayilir
    alt = out["missing_alt"].findings[0].evidence
    assert alt["count"] == 1 and alt["examples"] == ["https://e.com/a.jpg"]
    assert out["mixed_content"].findings[0].evidence["resources"] == ["http://e.com/c.jpg"]
    assert out["form_action_broken"].findings[0].evidence["problem"] == "mailto"
    assert targets(out["redirect_chain"]) == {"https://e.com/yonlen"}
    assert len(out["redirect_chain"].findings[0].evidence["hops"]) == 3
    # Sitemap yok
    assert out["sitemap_missing"].result == "fail"
    # Guvenlik basliklari yok
    assert set(out["security_headers"].findings[0].evidence["missing"]) == {
        "Strict-Transport-Security", "X-Frame-Options", "X-Content-Type-Options"}  # fmt: skip


async def test_duplicate_titles_grouped(mock, client, settings, config):
    mock.get("https://e.com/").respond(
        200, html=page("Ana", body='<a href="/a">a</a><a href="/b">b</a>')
    )
    mock.get("https://e.com/a").respond(200, html=page("Aynı Başlık", url="https://e.com/a"))
    mock.get("https://e.com/b").respond(200, html=page("Aynı  başlık", url="https://e.com/b"))
    base_routes(mock)
    mock.route().respond(404)

    _, out = await scan(client, settings, config)

    f = out["duplicate_title"].findings
    assert len(f) == 1 and f[0].evidence["count"] == 2
    assert out["duplicate_title"].checked is None  # grup hedefi: tum site


async def test_js_shell_skips_content_checks(mock, client, settings, config):
    mock.get("https://e.com/").respond(
        200,
        html='<html><head></head><body><div id="__next"></div><script src="/app.js"></script>'
        "</body></html>",
    )
    base_routes(mock)
    mock.route().respond(404)

    _, out = await scan(client, settings, config)

    for check_id in ("missing_title", "missing_meta_desc", "h1_problem", "missing_lang"):
        assert out[check_id].result == "skipped"
        assert out[check_id].detail["reason"] == "js_shell"


async def test_waf_block_is_not_a_finding(mock, client, settings, config):
    mock.get("https://e.com/").respond(
        403, headers={"cf-ray": "x", "server": "cloudflare"},
        html="<title>Just a moment...</title><div id='challenge-form'></div>",
    )  # fmt: skip
    mock.route().respond(404)

    ctx, out = await scan(client, settings, config)

    assert ctx.crawl.blocker == "cloudflare_challenge"
    assert all(o.result == "skipped" for o in out.values())
    assert out["reachability"].detail["reason"] == "blocked"


async def test_reachability_server_error(mock, client, settings, config):
    mock.get("https://e.com/").respond(500, html="Internal Server Error")
    mock.route().respond(404)

    _, out = await scan(client, settings, config)

    assert out["reachability"].result == "fail"
    assert out["reachability"].findings[0].evidence["kind"] == "http_500"


async def test_reachability_timeout_retried_once(mock, client, settings, config):
    import httpx

    route = mock.get("https://e.com/")
    route.side_effect = [httpx.ConnectTimeout("t"), httpx.Response(200, html=page())]
    base_routes(mock)
    mock.route().respond(404)

    ctx, out = await scan(client, settings, config)

    assert ctx.crawl.home_attempts == 2
    assert out["reachability"].result == "pass"


async def test_accidental_noindex(mock, client, settings, config):
    mock.get("https://e.com/").respond(
        200, html=page(head_extra='<meta name="robots" content="noindex, nofollow">')
    )
    base_routes(mock, robots="User-agent: *\nDisallow: /\n")
    mock.route().respond(404)

    _, out = await scan(client, settings, config)

    sources = {s["source"] for s in out["accidental_noindex"].findings[0].evidence["sources"]}
    assert sources == {"robots.txt", "meta robots"}


async def test_robots_blocking_only_us_is_not_noindex(mock, client, settings, config):
    mock.get("https://e.com/").respond(200, html=page())
    base_routes(mock, robots="User-agent: SeeStatusBot\nDisallow: /\n")
    mock.route().respond(404)

    ctx, out = await scan(client, settings, config)

    assert ctx.crawl.blocker == "robots_disallow_all"
    assert out["accidental_noindex"].result == "pass"


@pytest.mark.parametrize(
    ("days", "result", "severity"),
    [(60, "pass", None), (20, "fail", "medium"), (10, "fail", "critical")],
)
async def test_ssl_expiry_thresholds(mock, client, settings, config, days, result, severity):
    mock.get("https://e.com/").respond(200, html=page())
    base_routes(mock)
    mock.route().respond(404)

    _, out = await scan(client, settings, config, ssl=ssl_ok(days))

    assert out["ssl_expiry"].result == result
    if severity:
        assert out["ssl_expiry"].findings[0].severity == severity


async def test_ssl_chain_error(mock, client, settings, config):
    mock.get("https://e.com/").respond(200, html=page())
    base_routes(mock)
    mock.route().respond(404)
    bad = SslInfo(host="e.com", ok=False, error_type="incomplete_chain", error="x")

    _, out = await scan(client, settings, config, ssl=bad)

    assert out["ssl_chain"].findings[0].evidence["error_type"] == "incomplete_chain"
    assert out["ssl_expiry"].result == "skipped"


async def test_wordpress_checks(mock, client, settings, config):
    wp_head = '<meta name="generator" content="WordPress 6.4.2">'
    mock.get("https://e.com/").respond(
        200,
        html=page(head_extra=wp_head,
                  body='<link href="/wp-content/themes/x/style.css"><a href="/hata">h</a>'),
    )  # fmt: skip
    mock.get("https://e.com/hata").respond(
        200,
        html=page("Hata", url="https://e.com/hata",
                  body="<b>Warning</b>:  Undefined variable $x in <b>/var/www/wp-content/"
                       "plugins/foo/foo.php</b> on line <b>12</b>"),
    )  # fmt: skip
    mock.get("https://e.com/readme.html").respond(200, html="<h1>WordPress</h1> readme")
    mock.get("https://e.com/wp-json/wp/v2/users").respond(
        200, json=[{"id": 1, "slug": "admin"}, {"id": 2, "slug": "editor"}]
    )
    mock.get("https://e.com/xmlrpc.php").respond(
        405, text="XML-RPC server accepts POST requests only."
    )
    base_routes(mock)
    mock.route().respond(404)

    ctx, out = await scan(client, settings, config)

    assert ctx.platform == "wordpress"
    assert out["wp_readme_exposed"].result == "fail"
    assert out["wp_users_endpoint"].findings[0].evidence["slugs"] == ["admin", "editor"]
    assert out["wp_xmlrpc_open"].result == "fail"
    assert out["wp_version_leak"].findings[0].evidence["version"] == "6.4.2"
    dbg = out["wp_debug_output"].findings
    assert [f.target for f in dbg] == ["https://e.com/hata"]
    assert "Undefined variable" in dbg[0].evidence["snippet"]


async def test_wordpress_hardened(mock, client, settings, config):
    mock.get("https://e.com/").respond(200, html=page(body='<link href="/wp-content/x.css">'))
    mock.get("https://e.com/readme.html").respond(404)
    mock.get("https://e.com/wp-json/wp/v2/users").respond(401, json={"code": "rest_forbidden"})
    mock.get("https://e.com/xmlrpc.php").respond(403, text="Forbidden")
    base_routes(mock)
    mock.route().respond(404)

    _, out = await scan(client, settings, config)

    for check_id in ("wp_readme_exposed", "wp_users_endpoint", "wp_xmlrpc_open",
                     "wp_version_leak", "wp_debug_output"):  # fmt: skip
        assert out[check_id].result == "pass", check_id


async def test_maintenance_mode(mock, client, settings, config):
    maint = page("Bakımdayız", text="Sitemiz bakımda, çok yakında hizmetinizde!", canonical=None)
    mock.get("https://e.com/").respond(200, html=maint)
    for p in ("/a", "/b", "/c"):
        mock.get(f"https://e.com{p}").respond(200, html=maint)
    base_routes(mock, sitemap_paths=("/a", "/b", "/c"))
    mock.route().respond(404)

    _, out = await scan(client, settings, config)

    ev = out["maintenance_mode"].findings[0].evidence
    assert set(ev["signals"]) == {"pattern_on_thin_home", "same_content_everywhere"}


async def test_coming_soon_text_on_real_site_is_not_maintenance(mock, client, settings, config):
    mock.get("https://e.com/").respond(
        200, html=page(body="<p>Yeni şubemiz çok yakında açılıyor.</p>", canonical=None)
    )
    base_routes(mock)
    mock.route().respond(404)

    _, out = await scan(client, settings, config)

    assert out["maintenance_mode"].result == "pass"


async def test_demo_content(mock, client, settings, config):
    mock.get("https://e.com/").respond(200, html=page())
    mock.get("https://e.com/hello-world").respond(
        200, html=page("Hello", url="https://e.com/hello-world",
                       text="Lorem ipsum dolor sit amet. " * 10)
    )  # fmt: skip
    mock.get("https://e.com/sample-page").respond(404)
    base_routes(mock, sitemap_paths=("/hello-world", "/sample-page"))
    mock.route().respond(404)

    _, out = await scan(client, settings, config)

    ev = out["demo_content"].findings[0].evidence
    # 404 donen demo sayfasi zaten kaldirilmis; sayilmaz
    assert [u["url"] for u in ev["urls"]] == ["https://e.com/hello-world"]
    assert ev["pages_with_text"][0]["patterns"] == ["lorem ipsum", "dolor sit amet"]


async def test_analytics_coverage(mock, client, settings, config):
    tag = '<script async src="https://www.googletagmanager.com/gtag/js?id=G-ABCD123456"></script>'
    mock.get("https://e.com/").respond(
        200, html=page(head_extra=tag, body='<a href="/a">a</a><a href="/b">b</a>')
    )
    mock.get("https://e.com/a").respond(200, html=page("A", head_extra=tag))
    mock.get("https://e.com/b").respond(200, html=page("B"))  # etiket yok
    base_routes(mock)
    mock.route().respond(404)

    _, out = await scan(client, settings, config)

    o = out["analytics_missing"]
    assert o.result == "fail"
    assert o.detail["coverage"] == "2/3"
    assert o.findings[0].evidence["pages_without"] == ["https://e.com/b"]
    assert o.detail["tags"]["ga4"] == 2


async def test_external_links(mock, client, settings, config):
    mock.get("https://e.com/").respond(
        200,
        html=page(body='<a href="https://olu.com/x">ölü</a><a href="https://bot.com/">bot</a>'
                       '<a href="https://iyi.com/">iyi</a>'),
    )  # fmt: skip
    mock.head("https://olu.com/x").respond(404)
    mock.get("https://olu.com/x").respond(404)
    mock.head("https://bot.com/").respond(403)  # HEAD'e kizan sunucu
    mock.get("https://bot.com/").respond(200)
    mock.head("https://iyi.com/").respond(200)
    base_routes(mock)
    mock.route().respond(404)

    _, out = await scan(client, settings, config)

    o = out["broken_external_link"]
    assert targets(o) == {"https://olu.com/x"}
    assert o.detail["checked_links"] == 3
    assert o.checked == {"https://olu.com/x", "https://bot.com/", "https://iyi.com/"}


async def test_heavy_image_and_missing_favicon(mock, client, settings, config):
    mock.get("https://e.com/").respond(
        200,
        html='<html lang="tr"><head><title>T</title></head><body>'
        f'<img src="/buyuk.jpg" alt="b"><img src="/kucuk.jpg" alt="k"><p>{FILLER}</p>'
        "</body></html>",
    )
    mock.head("https://e.com/buyuk.jpg").respond(200, headers={"Content-Length": "2500000"})
    mock.head("https://e.com/kucuk.jpg").respond(200, headers={"Content-Length": "90000"})
    mock.head("https://e.com/favicon.ico").respond(404)
    base_routes(mock)
    mock.route().respond(404)

    _, out = await scan(client, settings, config)

    assert targets(out["heavy_image"]) == {"https://e.com/buyuk.jpg"}
    assert out["missing_favicon"].findings[0].evidence["url"] == "https://e.com/favicon.ico"


async def test_detector_crash_is_isolated(mock, client, settings, config, monkeypatch):
    from seestatus.detectors.base import DETECTORS

    async def boom(ctx):
        raise RuntimeError("bozuk")

    monkeypatch.setattr(DETECTORS["missing_title"], "fn", boom)
    mock.get("https://e.com/").respond(200, html=page())
    base_routes(mock)
    mock.route().respond(404)

    _, out = await scan(client, settings, config)

    assert out["missing_title"].result == "error"
    assert out["missing_meta_desc"].result == "pass"
