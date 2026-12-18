import pytest

from seestatus.crawler.urls import (
    is_static,
    normalize_url,
    origin_of,
    rebase_to_origin,
    same_site,
)


@pytest.mark.parametrize(
    ("raw", "base", "expected"),
    [
        ("HTTPS://Example.COM", None, "https://example.com/"),
        ("https://example.com:443/a", None, "https://example.com/a"),
        ("http://example.com:8080/a", None, "http://example.com:8080/a"),
        ("https://example.com/a#bolum", None, "https://example.com/a"),
        (
            "https://example.com/a?utm_source=x&b=2&a=1&gclid=z",
            None,
            "https://example.com/a?a=1&b=2",
        ),
        ("/hakkimizda", "https://example.com/x/y", "https://example.com/hakkimizda"),
        ("iletisim", "https://example.com/x/y", "https://example.com/x/iletisim"),
        ("//cdn.example.com/a", "https://example.com/", "https://cdn.example.com/a"),
        ("mailto:a@b.com", None, None),
        ("javascript:void(0)", None, None),
        ("", None, None),
        ("https://", None, None),
        ("https://example.com:abc/", None, None),
    ],
)
def test_normalize_url(raw, base, expected):
    assert normalize_url(raw, base) == expected


def test_same_site_treats_www_and_scheme_as_same():
    assert same_site("http://www.example.com/a", "https://example.com")
    assert not same_site("https://blog.example.com/", "https://example.com")
    assert not same_site("https://example.com.tr/", "https://example.com")


def test_rebase_and_origin():
    assert rebase_to_origin("http://example.com/a?x=1", "https://www.example.com") == (
        "https://www.example.com/a?x=1"
    )
    assert origin_of("https://example.com:8443/a/b") == "https://example.com:8443"


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("https://e.com/logo.PNG", True),
        ("https://e.com/katalog.pdf", True),
        ("https://e.com/hizmetler", False),
        ("https://e.com/v1.2/sayfa", False),
        ("https://e.com/sayfa.html", False),
    ],
)
def test_is_static(url, expected):
    assert is_static(url) is expected
