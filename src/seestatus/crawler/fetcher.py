"""Site basina kibar HTTP istemcisi.

- Site basina sirali istek, istekler arasi en az `delay_s` saniye
- Yonlendirmeler elle takip edilir (zincir ve dongu kaydedilir)
- 429/503 icin exponential backoff (WAF challenge haric)
- TTFB (yanit basliklarina kadar gecen sure) ve toplam sure olculur
"""

import asyncio
import time
from dataclasses import dataclass, field
from typing import Literal

import httpx

from seestatus.crawler.blockers import detect_waf
from seestatus.crawler.urls import normalize_url, same_site
from seestatus.settings import CrawlSettings

REDIRECT_CODES = frozenset({301, 302, 303, 307, 308})
BodyMode = Literal["html", "always"]


@dataclass
class Hop:
    url: str
    status: int


@dataclass
class FetchResult:
    url: str
    final_url: str
    status: int | None = None
    headers: dict[str, str] = field(default_factory=dict)
    body: bytes | None = None
    content_type: str | None = None
    ttfb_ms: int | None = None
    total_ms: int | None = None
    size: int | None = None  # cozulmus (decompressed) govde boyutu
    truncated: bool = False
    hops: list[Hop] = field(default_factory=list)
    error: str | None = None
    redirect_loop: bool = False
    offsite_redirect: bool = False
    rate_limited: bool = False

    @property
    def is_html(self) -> bool:
        return _is_html(self.content_type)


def _is_html(content_type: str | None) -> bool:
    ct = (content_type or "").lower()
    return "text/html" in ct or "application/xhtml" in ct


def _ms(t0: float) -> int:
    return int((time.perf_counter() - t0) * 1000)


def classify_error(exc: Exception) -> str:
    msg = str(exc) or exc.__class__.__name__
    low = msg.lower()
    if isinstance(exc, httpx.TimeoutException):
        kind = "timeout"
    elif any(
        m in low
        for m in ("getaddrinfo", "name or service not known", "nodename nor servname",
                  "no address associated", "11001")
    ):  # fmt: skip
        kind = "dns"
    elif "certificate" in low or "ssl" in low:
        kind = "ssl"
    elif "refused" in low or "10061" in low:
        kind = "refused"
    elif isinstance(exc, httpx.RemoteProtocolError):
        kind = "protocol"
    elif isinstance(exc, httpx.ConnectError):
        kind = "connect"
    else:
        kind = "error"
    return f"{kind}: {msg[:300]}"


class SiteFetcher:
    def __init__(self, client: httpx.AsyncClient, settings: CrawlSettings):
        self.client = client
        self.settings = settings
        self.delay_s = settings.per_site_delay_ms / 1000
        self.request_count = 0
        self._last_request: float | None = None

    async def fetch(
        self,
        url: str,
        *,
        body_mode: BodyMode = "html",
        allow_cross_origin: bool = False,
        method: Literal["GET", "HEAD"] = "GET",
    ) -> FetchResult:
        hops: list[Hop] = []
        visited = {url}
        current = url
        for _ in range(self.settings.max_redirect_hops + 1):
            r = await self._request(current, body_mode, method)
            location = r.headers.get("location")
            if r.error or r.status not in REDIRECT_CODES or not location:
                return self._finalize(r, url, current, hops)
            nxt = normalize_url(location, current)
            if nxt is None:
                return self._finalize(r, url, current, hops)
            hops.append(Hop(current, r.status))
            if nxt in visited:
                r.redirect_loop = True
                return self._finalize(r, url, nxt, hops)
            if not allow_cross_origin and not same_site(nxt, url):
                r.offsite_redirect = True
                return self._finalize(r, url, nxt, hops)
            visited.add(nxt)
            current = nxt
        return FetchResult(url=url, final_url=current, hops=hops, error="redirect_limit")

    @staticmethod
    def _finalize(r: FetchResult, url: str, final_url: str, hops: list[Hop]) -> FetchResult:
        r.url = url
        r.final_url = final_url
        r.hops = hops
        return r

    async def _request(self, url: str, body_mode: BodyMode, method: str = "GET") -> FetchResult:
        attempts = self.settings.backoff_attempts
        for attempt in range(attempts + 1):
            r = await self._once(url, body_mode, method)
            if r.status not in (429, 503) or detect_waf(r.status, r.headers, r.body):
                return r
            if attempt == attempts:
                r.rate_limited = True
                return r
            await asyncio.sleep(self._backoff_delay(r.headers.get("retry-after"), attempt))
        raise AssertionError("unreachable")

    def _backoff_delay(self, retry_after: str | None, attempt: int) -> float:
        try:
            delay = float(retry_after) if retry_after else None
        except ValueError:
            delay = None
        if delay is None:
            delay = self.settings.backoff_base_s * (2**attempt)
        return min(max(delay, 0.0), self.settings.backoff_max_s)

    async def _throttle(self) -> None:
        if self._last_request is not None:
            wait = self.delay_s - (time.monotonic() - self._last_request)
            if wait > 0:
                await asyncio.sleep(wait)
        self._last_request = time.monotonic()

    async def _once(self, url: str, body_mode: BodyMode, method: str = "GET") -> FetchResult:
        await self._throttle()
        self.request_count += 1
        t0 = time.perf_counter()
        try:
            # httpx timeout'u islem basinadir; yavas damlayan yanitlar icin toplam sinir.
            async with (
                asyncio.timeout(self.settings.request_timeout_s * 2),
                self.client.stream(method, url) as resp,
            ):
                ttfb_ms = _ms(t0)
                headers = {k.lower(): v for k, v in resp.headers.items()}
                ctype = headers.get("content-type")
                body = None
                truncated = False
                if method != "HEAD" and (body_mode == "always" or _is_html(ctype)):
                    cap = self.settings.max_body_bytes
                    buf = bytearray()
                    async for chunk in resp.aiter_bytes():
                        buf.extend(chunk)
                        if len(buf) > cap:
                            truncated = True
                            del buf[cap:]
                            break
                    body = bytes(buf)
                return FetchResult(
                    url=url,
                    final_url=url,
                    status=resp.status_code,
                    headers=headers,
                    body=body,
                    content_type=ctype,
                    ttfb_ms=ttfb_ms,
                    total_ms=_ms(t0),
                    size=len(body) if body is not None else None,
                    truncated=truncated,
                )
        except httpx.HTTPError as exc:
            return FetchResult(url=url, final_url=url, error=classify_error(exc), total_ms=_ms(t0))
        except TimeoutError:
            return FetchResult(url=url, final_url=url, error="timeout: total", total_ms=_ms(t0))
        except (httpx.InvalidURL, ValueError) as exc:
            return FetchResult(url=url, final_url=url, error=f"invalid_url: {exc}")
