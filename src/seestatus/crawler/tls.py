"""SSL sertifika bilgisi: bitis tarihi, zincir ve hostname dogrulamasi.

Python'un `ssl` modulu tarayicilar gibi eksik ara sertifikayi (AIA) kendisi indirmez.
Bu yuzden eksik intermediate burada hata olarak gorunur; bazi masaustu tarayicilar
bunu tolere etse de mobil cihazlar ve botlar genelde edemez, yani gercek bir sorundur.

Guven deposu olarak certifi kullanilir (httpx ile ayni). Isletim sisteminin deposu
makineden makineye degisir; Windows deposunda eksik bir kok sertifika, sitede sorun
yokken "zincir hatali" kritik bulgusu uretiyordu (prototip sprint 2'de goruldu).
"""

import asyncio
import socket
import ssl
from dataclasses import dataclass, field
from datetime import UTC, datetime

import certifi


@dataclass
class SslInfo:
    host: str
    ok: bool  # zincir ve hostname dogrulandi
    expires_at: datetime | None = None
    issuer: str | None = None
    subject_cn: str | None = None
    san: list[str] = field(default_factory=list)
    # Dogrulama hatasi: hostname_mismatch | expired | incomplete_chain | self_signed | other
    error_type: str | None = None
    error: str | None = None
    # Baglanti kurulamadi (port kapali, timeout); sertifika hakkinda bilgi yok
    unreachable: bool = False

    def days_left(self, now: datetime | None = None) -> int | None:
        if self.expires_at is None:
            return None
        now = now or datetime.now(UTC)
        return (self.expires_at - now).days


def _classify(err: ssl.SSLCertVerificationError) -> str:
    msg = (err.verify_message or str(err)).lower()
    code = err.verify_code
    if "hostname" in msg or "ip address mismatch" in msg or code == 62:
        return "hostname_mismatch"
    if "expired" in msg or code == 10:
        return "expired"
    if "self-signed" in msg or "self signed" in msg or code in (18, 19):
        return "self_signed"
    if "local issuer" in msg or "issuer certificate" in msg or code in (2, 20, 21):
        return "incomplete_chain"
    return "other"


def _name(parts) -> str | None:
    for rdn in parts or ():
        for key, value in rdn:
            if key in ("commonName", "organizationName"):
                return value
    return None


def probe_ssl(host: str, port: int = 443, timeout: float = 10.0) -> SslInfo:
    ctx = ssl.create_default_context(cafile=certifi.where())
    try:
        with (
            socket.create_connection((host, port), timeout=timeout) as sock,
            ctx.wrap_socket(sock, server_hostname=host) as tls,
        ):
            cert = tls.getpeercert() or {}
    except ssl.SSLCertVerificationError as exc:
        return SslInfo(host=host, ok=False, error_type=_classify(exc), error=str(exc)[:300])
    except (OSError, ssl.SSLError) as exc:
        return SslInfo(host=host, ok=False, unreachable=True, error=str(exc)[:300])

    expires = None
    if cert.get("notAfter"):
        expires = datetime.fromtimestamp(ssl.cert_time_to_seconds(cert["notAfter"]), UTC)
    subject_cn = None
    for rdn in cert.get("subject", ()):
        for key, value in rdn:
            if key == "commonName":
                subject_cn = value
    return SslInfo(
        host=host,
        ok=True,
        expires_at=expires,
        issuer=_name(cert.get("issuer")),
        subject_cn=subject_cn,
        san=[v for k, v in cert.get("subjectAltName", ()) if k == "DNS"],
    )


async def probe_ssl_async(host: str, port: int = 443, timeout: float = 10.0) -> SslInfo:
    return await asyncio.to_thread(probe_ssl, host, port, timeout)
