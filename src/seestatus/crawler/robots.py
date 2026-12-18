"""robots.txt sarmalayicisi."""

from dataclasses import dataclass, field
from urllib.robotparser import RobotFileParser


@dataclass
class Robots:
    status: int | None
    text: str
    _parser: RobotFileParser = field(repr=False)

    @classmethod
    def from_fetch(cls, status: int | None, body: bytes | None) -> "Robots":
        """robots.txt yanitindan olusturur.

        2xx disindaki her durum (404, 5xx, baglanti hatasi) "her sey serbest" sayilir.
        Google da 4xx'i boyle yorumluyor; 5xx icin daha temkinli davranmak sprint 2'de
        reachability kontroluyle birlikte ele alinacak.
        """
        parser = RobotFileParser()
        text = ""
        if status is not None and 200 <= status < 300 and body:
            text = body.decode("utf-8", errors="ignore").lstrip("﻿")
            parser.parse(text.splitlines())
        else:
            parser.parse([])
        return cls(status=status, text=text, _parser=parser)

    def allowed(self, url: str, user_agent: str) -> bool:
        return self._parser.can_fetch(user_agent, url)

    def crawl_delay(self, user_agent: str) -> float | None:
        delay = self._parser.crawl_delay(user_agent)
        return float(delay) if delay is not None else None

    def sitemaps(self) -> list[str]:
        return list(self._parser.site_maps() or [])
