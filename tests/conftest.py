import dataclasses

import httpx
import pytest
import respx

from seestatus.settings import CrawlSettings


@pytest.fixture
def settings() -> CrawlSettings:
    # Testlerde bekleme yok.
    return dataclasses.replace(CrawlSettings(), per_site_delay_ms=0, backoff_base_s=0.0)


@pytest.fixture
def mock():
    with respx.mock(assert_all_called=False) as m:
        yield m


@pytest.fixture
async def client(settings):
    async with httpx.AsyncClient(follow_redirects=False) as c:
        yield c


def html(body: str, title: str = "Sayfa") -> str:
    filler = "Bu sayfada yeterince gorunur metin var. " * 10
    return f"<html><head><title>{title}</title></head><body>{body}<p>{filler}</p></body></html>"
