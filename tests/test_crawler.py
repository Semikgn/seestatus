import dataclasses

import httpx

from seestatus.crawler.crawler import crawl_site
from tests.conftest import html

SITEMAP = """<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
<url><loc>https://www.example.com/hizmetler</loc></url>
<url><loc>https://www.example.com/katalog.pdf</loc></url>
</urlset>"""


async def test_full_crawl(mock, client, settings):
    # http -> https -> www yonlendirmesi; site origin'i www olmali
    mock.get("http://example.com/").respond(301, headers={"Location": "https://example.com/"})
    mock.get("https://example.com/").respond(301, headers={"Location": "https://www.example.com/"})
    mock.get("https://www.example.com/").respond(
        200,
        html=html(
            '<nav><a href="/hakkimizda">Hakkimizda</a></nav>'
            '<a href="/gizli/x">Gizli</a><a href="https://baska.com/">Dis</a>'
        ),
    )
    mock.get("https://www.example.com/robots.txt").respond(
        200,
        text="User-agent: *\nDisallow: /gizli/\nSitemap: https://www.example.com/sitemap.xml\n",
    )
    mock.get("https://www.example.com/sitemap.xml").respond(200, text=SITEMAP)
    mock.get("https://www.example.com/hizmetler").respond(
        200, html=html('<a href="/hizmetler/implant">Implant</a>')
    )
    mock.get("https://www.example.com/hakkimizda").respond(200, html=html(""))
    mock.get("https://www.example.com/hizmetler/implant").respond(404, html=html("Yok"))
    baska = mock.get("https://baska.com/").respond(200)
    gizli = mock.get("https://www.example.com/gizli/x").respond(200)
    mock.route().respond(404)

    r = await crawl_site("http://example.com", client, settings)

    assert r.status == "ok", r.error
    assert r.origin == "https://www.example.com"
    assert r.blocker is None
    assert [h.status for h in r.pages[0].fetch.hops] == [301, 301]
    fetched = {p.url: p for p in r.pages}
    assert set(fetched) == {
        "https://www.example.com/",
        "https://www.example.com/hizmetler",
        "https://www.example.com/hakkimizda",
        "https://www.example.com/hizmetler/implant",
    }
    assert fetched["https://www.example.com/hizmetler"].source == "sitemap"
    assert fetched["https://www.example.com/hizmetler/implant"].fetch.status == 404
    assert r.skipped_by_robots == 1
    assert not gizli.called  # robots'a uyuldu
    assert not baska.called  # dis link taranmadi
    assert r.sitemap_url_count == 2
    assert fetched["https://www.example.com/"].fetch.ttfb_ms is not None


async def test_max_pages_and_depth(mock, client, settings):
    settings = dataclasses.replace(settings, max_pages=3, max_depth=1)
    mock.get("https://e.com/").respond(
        200, html=html("".join(f'<a href="/s{i}">s</a>' for i in range(10)))
    )
    mock.get(url__regex=r"https://e\.com/s\d+").respond(200, html=html('<a href="/derin">d</a>'))
    derin = mock.get("https://e.com/derin").respond(200, html=html(""))
    mock.route().respond(404)

    r = await crawl_site("e.com", client, settings)
    assert len(r.pages) == 3
    assert not derin.called


async def test_fallback_sitemap_probe(mock, client, settings):
    mock.get("https://e.com/").respond(200, html=html(""))
    mock.get("https://e.com/robots.txt").respond(404)
    mock.get("https://e.com/sitemap.xml").respond(404)
    mock.get("https://e.com/sitemap_index.xml").respond(
        200,
        text='<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
        "<sitemap><loc>https://e.com/page-sitemap.xml</loc></sitemap></sitemapindex>",
    )
    mock.get("https://e.com/page-sitemap.xml").respond(
        200,
        text='<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
        "<url><loc>https://e.com/a</loc></url></urlset>",
    )
    wp = mock.get("https://e.com/wp-sitemap.xml").respond(200, text="")
    mock.get("https://e.com/a").respond(200, html=html(""))
    mock.route().respond(404)

    r = await crawl_site("https://e.com", client, settings)
    assert [p.url for p in r.pages] == ["https://e.com/", "https://e.com/a"]
    assert r.sitemap_sources == [
        "https://e.com/sitemap_index.xml",
        "https://e.com/page-sitemap.xml",
    ]
    assert not wp.called  # ilk bulunan sitemap'ten sonra deneme durur


async def test_redirect_loop_is_recorded(mock, client, settings):
    mock.get("https://e.com/").respond(200, html=html('<a href="/a">a</a>'))
    mock.get("https://e.com/a").respond(302, headers={"Location": "/b"})
    mock.get("https://e.com/b").respond(302, headers={"Location": "/a"})
    mock.route().respond(404)

    r = await crawl_site("https://e.com", client, settings)
    page = next(p for p in r.pages if p.url == "https://e.com/a")
    assert page.fetch.redirect_loop
    assert len(page.fetch.hops) == 2


async def test_backoff_on_429_then_success(mock, client, settings):
    mock.get("https://e.com/").mock(
        side_effect=[httpx.Response(429), httpx.Response(429), httpx.Response(200, html=html(""))]
    )
    mock.route().respond(404)

    r = await crawl_site("https://e.com", client, settings)
    assert r.status == "ok"
    assert r.pages[0].fetch.status == 200


async def test_persistent_429_marks_failed(mock, client, settings):
    mock.get("https://e.com/").respond(429)
    r = await crawl_site("https://e.com", client, settings)
    assert r.status == "failed"
    assert r.blocker == "rate_limited"


async def test_cloudflare_challenge_blocks(mock, client, settings):
    mock.get("https://e.com/").respond(
        403,
        headers={"server": "cloudflare", "cf-ray": "x", "content-type": "text/html"},
        text="<title>Just a moment...</title>",
    )
    r = await crawl_site("https://e.com", client, settings)
    assert r.status == "failed"
    assert r.blocker == "cloudflare_challenge"


async def test_dns_failure(mock, client, settings):
    mock.get("https://yok.example/").mock(
        side_effect=httpx.ConnectError("[Errno 11001] getaddrinfo failed")
    )
    r = await crawl_site("yok.example", client, settings)
    assert r.status == "failed"
    assert r.error.startswith("dns:")


async def test_robots_disallow_all_stops(mock, client, settings):
    mock.get("https://e.com/").respond(200, html=html('<a href="/a">a</a>'))
    mock.get("https://e.com/robots.txt").respond(200, text="User-agent: *\nDisallow: /\n")
    a = mock.get("https://e.com/a").respond(200)
    r = await crawl_site("https://e.com", client, settings)
    assert r.status == "partial"
    assert r.blocker == "robots_disallow_all"
    assert not a.called
