"""HTTPS from the packaged macOS app must verify certificates.

The macOS build's Python has no usable default CA file (it does not read the Keychain), so every
urllib HTTPS call failed with CERTIFICATE_VERIFY_FAILED: downloading ngrok, the ngrok API, the
public-IP lookup for authorisation mode. ensure_ca_bundle() points OpenSSL at the bundled certifi file.
"""
import os
import ssl
from types import SimpleNamespace

import certifi
import pytest

from app import tls


@pytest.fixture
def clean_env(monkeypatch):
    monkeypatch.delenv("SSL_CERT_FILE", raising=False)
    monkeypatch.setattr(tls, "IS_WIN", False)


def _no_system_cas(monkeypatch):
    monkeypatch.setattr(ssl, "get_default_verify_paths",
                        lambda: SimpleNamespace(cafile="/nonexistent/cert.pem", capath="/nonexistent/certs"))


def test_uses_certifi_when_python_has_no_ca_file(clean_env, monkeypatch):
    _no_system_cas(monkeypatch)
    assert tls.ensure_ca_bundle() == certifi.where()
    assert os.environ["SSL_CERT_FILE"] == certifi.where()
    assert os.path.exists(os.environ["SSL_CERT_FILE"])


def test_certifi_bundle_actually_loads_into_a_context(clean_env, monkeypatch):
    _no_system_cas(monkeypatch)
    tls.ensure_ca_bundle()
    ctx = ssl.create_default_context(cafile=os.environ["SSL_CERT_FILE"])
    assert ctx.cert_store_stats()["x509_ca"] > 50


def test_keeps_an_explicit_ssl_cert_file(clean_env, monkeypatch, tmp_path):
    own = tmp_path / "corp.pem"; own.write_text("x")
    monkeypatch.setenv("SSL_CERT_FILE", str(own))
    _no_system_cas(monkeypatch)
    assert tls.ensure_ca_bundle() is None
    assert os.environ["SSL_CERT_FILE"] == str(own)


def test_leaves_working_system_cas_alone(clean_env, monkeypatch, tmp_path):
    ca = tmp_path / "system.pem"; ca.write_text("x")
    monkeypatch.setattr(ssl, "get_default_verify_paths", lambda: SimpleNamespace(cafile=str(ca), capath=None))
    assert tls.ensure_ca_bundle() is None
    assert "SSL_CERT_FILE" not in os.environ


def test_windows_untouched(clean_env, monkeypatch):
    monkeypatch.setattr(tls, "IS_WIN", True)            # urllib reads the Windows certificate store itself
    _no_system_cas(monkeypatch)
    assert tls.ensure_ca_bundle() is None
    assert "SSL_CERT_FILE" not in os.environ


def test_main_sets_it_up_before_anything_else(monkeypatch):
    import app.__main__ as m
    called = []
    monkeypatch.setattr(tls, "ensure_ca_bundle", lambda: called.append(1))
    monkeypatch.setattr(m.sys, "argv", ["app", "serve-mcp", "--help-not-a-real-flag"])
    monkeypatch.setattr(m, "_serve_mcp", lambda argv: None)
    m.main()
    assert called == [1]
