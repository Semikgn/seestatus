import gzip

from seestatus.crawler.blockers import detect_waf
from seestatus.crawler.html import parse_html
from seestatus.crawler.robots import Robots
from seestatus.crawler.sitemap import parse_sitemap

UA = "SeeStatusBot/0.1 (site health prototype)"

# --- robots ---


def test_robots_rules_delay_and_sitemaps():
    body = b"""\xef\xbb\xbfUser-agent: *
Disallow: /wp-admin/
Crawl-delay: 3
Sitemap: https://example.com/sitemap_index.xml
"""
    r = Robots.from_fetch(200, body)
    assert not r.allowed("https://example.com/wp-admin/x", UA)
    assert r.allowed("https://example.com/hizmetler", UA)
    assert r.crawl_delay(UA) == 3.0
    assert r.sitemaps() == ["https://example.com/sitemap_index.xml"]


def test_robots_missing_or_error_allows_all():
    for status in (404, 500, None):
        r = Robots.from_fetch(status, b"User-agent: *\nDisallow: /")
        assert r.allowed("https://example.com/", UA)
        assert r.sitemaps() == []


def test_robots_disallow_all():
    r = Robots.from_fetch(200, b"User-agent: *\nDisallow: /\n")
    assert not r.allowed("https://example.com/", UA)


# --- sitemap ---

URLSET = b"""<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"
        xmlns:image="http://www.google.com/schemas/sitemap-image/1.1">
  <url><loc>https://example.com/</loc>
    <image:image><image:loc>https://example.com/a.jpg</image:loc></image:image></url>
  <url><loc> https://example.com/hizmetler </loc></url>
</urlset>"""

INDEX = b"""<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
  <sitemap><loc>https://example.com/page-sitemap.xml</loc></sitemap>
</sitemapindex>"""


def test_sitemap_urlset_ignores_image_locs():
    doc = parse_sitemap(URLSET)
    assert doc.kind == "urlset"
    assert doc.locs == ["https://example.com/", "https://example.com/hizmetler"]


def test_sitemap_index_and_gzip():
    doc = parse_sitemap(gzip.compress(INDEX))
    assert doc.kind == "index"
    assert doc.locs == ["https://example.com/page-sitemap.xml"]


def test_sitemap_invalid():
    assert parse_sitemap(b"<html>404</html>").kind == "invalid"
    assert parse_sitemap(b"not xml").kind == "invalid"


# --- html ---


def test_parse_html_links_nav_and_base():
    body = (
        b"""<html><head><title> Ana Sayfa </title><base href="/tr/"></head><body>
    <header><nav><a href="hakkimizda">Hakkimizda</a></nav></header>
    <a href="hakkimizda">Tekrar</a>
    <a href="https://www.example.com/iletisim#form">Iletisim</a>
    <a href="https://baska.com/">Dis</a>
    <a href="#ust">Yukari</a><a href="tel:+90">Ara</a><a>bos</a>
    <p>"""
        + b"metin " * 100
        + b"""</p></body></html>"""
    )
    p = parse_html(body, "https://example.com/", "https://example.com")
    assert p.title == "Ana Sayfa"
    by_url = {link.url: link for link in p.links}
    assert set(by_url) == {
        "https://example.com/tr/hakkimizda",
        "https://www.example.com/iletisim",
        "https://baska.com/",
    }
    assert by_url["https://example.com/tr/hakkimizda"].in_nav
    assert by_url["https://www.example.com/iletisim"].internal
    assert not by_url["https://baska.com/"].internal
    assert not p.js_shell


def test_parse_html_detects_js_shell():
    body = b"""<html><body><div id="__next"></div>
    <script src="/_next/main.js"></script><script>window.x=1</script></body></html>"""
    p = parse_html(body, "https://example.com/", "https://example.com")
    assert p.js_shell
    assert p.script_count == 2


# --- waf ---


def test_detect_cloudflare_challenge():
    headers = {"server": "cloudflare", "cf-ray": "abc"}
    body = b"<title>Just a moment...</title><script src='/cdn-cgi/challenge-platform/x'>"
    assert detect_waf(403, headers, body) == "cloudflare_challenge"


def test_normal_cloudflare_page_is_not_blocked():
    assert detect_waf(200, {"server": "cloudflare", "cf-ray": "a"}, b"<html>ok</html>") is None
    assert detect_waf(503, {"server": "nginx"}, b"Service Unavailable") is None


def test_thin_page_without_spa_marker_is_not_js_shell():
    # Bakim modu / sade sayfa: kisa metin ve script var ama SPA mount noktasi yok.
    body = b"""<html><body><h1>Bakimdayiz</h1><p>Yakinda donecegiz.</p>
    <script src="/wp-includes/js/jquery.js"></script></body></html>"""
    p = parse_html(body, "https://example.com/", "https://example.com")
    assert p.thin_content
    assert not p.js_shell


def test_text_hash_ignores_script_nonces():
    a = b"<html><body><p>Ayni icerik</p><script nonce='111'>x=1</script></body></html>"
    b = b"<html><body><p>Ayni icerik</p><script nonce='222'>x=2</script></body></html>"
    c = b"<html><body><p>Farkli icerik</p></body></html>"
    h = [parse_html(x, "https://e.com/", "https://e.com").text_hash for x in (a, b, c)]
    assert h[0] == h[1] != h[2]
