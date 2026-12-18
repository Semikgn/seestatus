"""Tarama ayarlari. Degerler teknik spec'in politeness bolumunden gelir."""

from dataclasses import dataclass

USER_AGENT = "SeeStatusBot/0.1 (site health prototype)"


@dataclass(frozen=True)
class CrawlSettings:
    per_site_delay_ms: int = 1000
    global_site_concurrency: int = 3
    request_timeout_s: float = 20.0
    max_pages: int = 200
    max_depth: int = 3
    max_sitemap_urls: int = 200
    max_sitemap_docs: int = 10
    max_redirect_hops: int = 10
    max_body_bytes: int = 5 * 1024 * 1024
    backoff_attempts: int = 3
    backoff_base_s: float = 2.0
    backoff_max_s: float = 60.0
    # Bellek korumasi: kesfedilen URL kumesinin ust siniri.
    max_discovered: int = 10_000
    # Ana sayfa ag hatasinda tekrar denemeden once bekleme
    home_retry_delay_s: float = 5.0
    # Detector istek butceleri (sayfa limitine dahil degil)
    max_image_checks: int = 40
    max_external_checks: int = 150
    external_per_host: int = 5
    external_per_host_delay_ms: int = 2000
    external_timeout_s: float = 10.0
    user_agent: str = USER_AGENT
