"""Notifications only for real outages, and no restarts that make an offline spell worse."""
import logging
import urllib.error

import pytest

from app import cloudflare
from app import config as cfgmod
from app import services as svc

OFFLINE = urllib.error.URLError(OSError(8, "nodename nor servname provided, or not known"))


def st(zotero=200, server=True, tunnel=True, **kw):
    ok = zotero == 200 and server and tunnel
    return {"zotero": zotero, "server": server, "tunnel": tunnel, "tunnel_name": "Cloudflare",
            "level": "ok" if ok else "warn", "starting": False, **kw}


class Proc:
    def __init__(self, code=None):
        self.code = code

    def poll(self):
        return self.code

    def terminate(self):
        self.code = 0

    def wait(self, timeout=None):
        return self.code


# ---------- notifications ----------
def test_short_glitch_is_logged_but_not_notified(caplog):
    caplog.set_level(logging.INFO)
    a = svc.HealthAlerts()
    assert a.update(st()) == a.update(st(zotero=0)) == a.update(st(zotero=0)) == a.update(st()) == []
    assert "检查未通过：Zotero 本地接口" in caplog.text and "已恢复：Zotero 本地接口" in caplog.text


def test_third_failure_in_a_row_notifies_once_per_outage():
    a = svc.HealthAlerts()
    assert [a.update(st(tunnel=False)) for _ in range(5)] == [[], [], ["tunnel"], [], []]
    a.update(st())
    assert [a.update(st(tunnel=False)) for _ in range(3)] == [[], [], ["tunnel"]]


def test_failures_of_different_parts_do_not_add_up():
    a = svc.HealthAlerts()
    assert [a.update(s) for s in (st(zotero=0), st(server=False), st(tunnel=False))] == [[], [], []]


def test_own_restart_and_paused_state_do_not_count():
    a = svc.HealthAlerts()
    assert all(a.update(st(server=False, tunnel=False, starting=True)) == [] for _ in range(9))
    assert all(a.update(st(server=False, tunnel=False, level="idle")) == [] for _ in range(9))


def test_text_names_the_part_and_the_cause():
    assert svc.alert_text(["tunnel"], st(), online=False) == "Cloudflare 隧道已断开，电脑没有网络，联网后自动恢复。"
    assert "正在自动恢复" in svc.alert_text(["server"], st(), online=True)
    z = svc.alert_text(["zotero"], st(), online=True)
    assert "Zotero 没有响应" in z and "正在自动恢复" not in z


# ---------- watchdog ----------
@pytest.fixture
def s(monkeypatch):
    s = svc.Services()
    s.server, s.tunnel = Proc(), Proc()
    s.started = []
    monkeypatch.setattr(s, "start", lambda: s.started.append(1))
    s.online = True
    monkeypatch.setattr(svc, "network_up", lambda: s.online)
    return s


CFG = cfgmod.Config(tunnel="cloudflare")


def test_offline_never_restarts_and_says_so_once(s):
    s.online = False
    for _ in range(10):
        s.recover(CFG, st(tunnel=False))
    assert s.started == [] and len([e for e in s.events if "没有网络" in e]) == 1


def test_tunnel_gets_time_to_reconnect_after_coming_online(s):
    s.online = False
    s.recover(CFG, st(tunnel=False))
    s.online = True
    s.recover(CFG, st(tunnel=False))
    s.recover(CFG, st())
    assert s.started == []


def test_unresponsive_for_two_checks_restarts(s):
    s.recover(CFG, st(server=False))
    assert s.started == []
    s.recover(CFG, st(server=False))
    assert s.started == [1] and "MCP 服务器" in s.events[-1]


def test_exited_process_restarts_at_once(s):
    s.tunnel = Proc(code=1)
    s.recover(CFG, st(tunnel=False))
    assert s.started == [1]


# ---------- start / policy ----------
@pytest.fixture
def real(monkeypatch):
    cfg = cfgmod.Config(tunnel="cloudflare", cf_hostname="z.example.com", cf_tunnel_token="t",
                        cf_api_token="a", admin_password="p", cf_tunnel_id="i", cf_account_id="acc",
                        cf_zone_id="zone", cf_list_id="list")
    monkeypatch.setattr(cfgmod, "load", lambda: cfg)
    monkeypatch.setattr(cfgmod, "save", lambda c: None)
    assert cfg.configured
    s = svc.Services()
    monkeypatch.setattr(s, "_kill_strays", lambda port: None)
    monkeypatch.setattr(s, "_refresh_providers", lambda c: False)
    monkeypatch.setattr(svc.subprocess, "Popen", lambda *a, **k: Proc())
    monkeypatch.setattr(svc, "mcp_server_up", lambda *a: True)
    monkeypatch.setattr(s, "_tunnel_up", lambda c: True)
    monkeypatch.setattr(cloudflare, "start", lambda c: Proc())
    s.cfg = cfg
    return s


def policy(monkeypatch, error=None):
    calls = []

    def apply(cfg):
        calls.append(cfg.auth_mode_ip)
        if error:
            raise error
    monkeypatch.setattr(cloudflare, "apply_policy", apply)
    return calls


def test_start_survives_offline_policy_update_and_sends_it_later(real, monkeypatch):
    policy(monkeypatch, OFFLINE)
    assert real.start() is True and real.tunnel is not None and real.starting is False
    real.retry_policy(real.cfg)                       # still offline: stays pending, no exception
    calls = policy(monkeypatch)
    real.retry_policy(real.cfg)
    real.retry_policy(real.cfg)
    assert calls == [""]


def test_start_still_stops_when_cloudflare_refuses(real, monkeypatch):
    policy(monkeypatch, cloudflare.CloudflareError("令牌权限不足"))
    assert real.start() is False and real.tunnel is None and "令牌权限不足" in real.events[-1]


def test_auth_mode_ending_offline_is_revoked_once_online(real, monkeypatch):
    real.cfg.auth_mode_ip, real.cfg.auth_mode_until = "8.8.8.8", 1.0
    policy(monkeypatch, OFFLINE)
    with pytest.raises(urllib.error.URLError):
        real.exit_auth_mode()
    calls = policy(monkeypatch)
    real.retry_policy(real.cfg)
    assert calls == [""] and real._policy_pending is False


def test_network_up(monkeypatch):
    def fail(*a, **k):
        raise OSError(8, "nodename nor servname provided")
    monkeypatch.setattr(svc.socket, "getaddrinfo", fail)
    assert svc.network_up() is False
    monkeypatch.setattr(svc.socket, "getaddrinfo", lambda *a, **k: [1])
    assert svc.network_up() is True
