"""Signing in to the connector must work from windows that cannot show a Basic Auth dialog.

The Claude desktop app (and the PowerPoint add-in) open the OAuth page in an embedded web view. It
never shows the browser's username/password box for the first factor (ngrok basic-auth), so the user
only saw "401 Unauthorized" and could not reconnect. During authorisation mode the user's own IP is
already the only extra address let through, and the login page still asks for the admin password,
so that one IP skips basic-auth. Everyone else, and that IP outside authorisation mode, still gets it.
"""
import time

import yaml

from app import config as c, ngrok


def _policy(cfg):
    return yaml.safe_load(ngrok.write_policy(cfg).read_text())["on_http_request"]


def _basic_rule(rules):
    return next(r for r in rules if r["actions"][0]["type"] == "basic-auth")


def _cfg():
    cfg = c.Config(ngrok_authtoken="t", domain="x.ngrok-free.dev")
    cfg.ensure_secrets()
    return cfg


def test_auth_mode_ip_skips_basic_auth_but_others_do_not():
    cfg = _cfg()
    cfg.auth_mode_ip, cfg.auth_mode_until = "211.234.10.20", time.time() + 600
    expr = _basic_rule(_policy(cfg))["expressions"][0]
    assert "req.url.path.startsWith('/authorize')" in expr
    assert "!inCidrRanges(conn.client_ip, ['211.234.10.20/32'])" in expr          # only this IP is exempt
    assert expr.count("&&") == 1


def test_outside_auth_mode_basic_auth_applies_to_everyone():
    cfg = _cfg()
    expr = _basic_rule(_policy(cfg))["expressions"][0]
    assert "client_ip" not in expr
    cfg.auth_mode_ip, cfg.auth_mode_until = "211.234.10.20", time.time() - 1   # expired
    expr = _basic_rule(_policy(cfg))["expressions"][0]
    assert "client_ip" not in expr and "211.234.10.20" not in ngrok.write_policy(cfg).read_text()


def test_deny_rule_and_credentials_unchanged():
    cfg = _cfg()
    cfg.auth_mode_ip, cfg.auth_mode_until = "211.234.10.20", time.time() + 600
    rules = _policy(cfg)
    assert rules[0]["actions"][0]["type"] == "deny"
    assert "'211.234.10.20/32'" in rules[0]["expressions"][0]
    assert _basic_rule(rules)["actions"][0]["config"]["credentials"] == [f"{cfg.basic_user}:{cfg.basic_password}"]


def test_ip_is_validated_before_it_reaches_the_policy():
    cfg = _cfg()
    cfg.auth_mode_ip, cfg.auth_mode_until = "1.2.3.4' || true || '", time.time() + 600
    text = ngrok.write_policy(cfg).read_text()
    assert "|| true" not in text                                  # a malformed value never becomes an exemption
