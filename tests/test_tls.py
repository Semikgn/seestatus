import ssl

import pytest

from seestatus.crawler.tls import _classify


@pytest.mark.parametrize(
    ("code", "message", "expected"),
    [
        (62, "Hostname mismatch, certificate is not valid for 'x.com'.", "hostname_mismatch"),
        (10, "certificate has expired", "expired"),
        (19, "self-signed certificate in certificate chain", "self_signed"),
        (20, "unable to get local issuer certificate", "incomplete_chain"),
        (99, "something else", "other"),
    ],
)
def test_classify_verification_errors(code, message, expected):
    err = ssl.SSLCertVerificationError(1, message)
    err.verify_code, err.verify_message = code, message
    assert _classify(err) == expected
