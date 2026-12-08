"""Authorisation mode must not dead-end on "无法获取本机公网 IP".

On the macOS build every HTTPS lookup failed (no CA file), public_ip() swallowed the reason, and the
user had no way forward. Now: more lookup services, a plain-HTTP fallback, the real reason in the
error, and a public IPv4 the user types in themselves is accepted.
"""
import pytest

from app import services as svc


class _Resp:
    def __init__(self, body): self.body = body
    def read(self): return self.body.encode()
    def __enter__(self): return self
    def __exit__(self, *a): return False


def _fake_urlopen(monkeypatch, answers):
    seen = []
    def urlopen(url, timeout=0):
        seen.append(url)
        a = answers(url)
        if isinstance(a, Exception):
            raise a
        return _Resp(a)
    monkeypatch.setattr(svc.urllib.request, "urlopen", urlopen)
    return seen


def test_falls_back_to_plain_http_when_every_https_lookup_fails(monkeypatch):
    ssl_err = OSError("[SSL: CERTIFICATE_VERIFY_FAILED] unable to get local issuer certificate")
    seen = _fake_urlopen(monkeypatch, lambda u: "211.234.10.20\n" if u.startswith("http://") else ssl_err)
    ip, errors = svc.lookup_public_ip()
    assert ip == "211.234.10.20"
    assert any(u.startswith("https://") for u in seen)


def test_reports_the_real_reason_when_nothing_works(monkeypatch):
    _fake_urlopen(monkeypatch, lambda u: OSError("CERTIFICATE_VERIFY_FAILED"))
    ip, errors = svc.lookup_public_ip()
    assert ip == ""
    assert any("CERTIFICATE_VERIFY_FAILED" in e for e in errors)


def test_rejects_garbage_answers(monkeypatch):
    _fake_urlopen(monkeypatch, lambda u: "<html>captive portal</html>")
    assert svc.lookup_public_ip()[0] == ""


@pytest.mark.parametrize("value,ok", [
    ("211.234.10.20", True), (" 8.8.8.8 ", True),
    ("192.168.0.10", False), ("10.0.0.1", False), ("127.0.0.1", False),
    ("0.0.0.0", False), ("not-an-ip", False), ("", False), ("8.8.8.0/24", False),
])
def test_manual_ip_must_be_a_single_public_ipv4(value, ok):
    assert (svc.valid_public_ipv4(value) is not None) == ok


def test_auth_mode_accepts_a_typed_ip_without_any_lookup(monkeypatch, tmp_path):
    from app import config as cfgmod
    saved = {}
    cfg = cfgmod.Config() if hasattr(cfgmod, "Config") else None
    monkeypatch.setattr(svc.cfgmod, "load", lambda: cfg)
    monkeypatch.setattr(svc.cfgmod, "save", lambda c: saved.setdefault("cfg", c))
    monkeypatch.setattr(svc, "lookup_public_ip", lambda: pytest.fail("must not look up when an IP is given"))
    s = svc.Services()
    monkeypatch.setattr(s, "restart_tunnel", lambda: None)
    ip = s.enter_auth_mode(15, ip="211.234.10.20")
    assert ip == "211.234.10.20" and saved["cfg"].auth_mode_ip == "211.234.10.20"


def test_auth_mode_refuses_a_private_typed_ip(monkeypatch):
    monkeypatch.setattr(svc, "lookup_public_ip", lambda: pytest.fail("no lookup"))
    s = svc.Services()
    with pytest.raises(ValueError):
        s.enter_auth_mode(15, ip="192.168.0.10")
