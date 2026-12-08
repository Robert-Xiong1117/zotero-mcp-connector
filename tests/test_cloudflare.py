"""Cloudflare Tunnel provisioning and access policy, against an in-memory fake of the v4 API."""
import io
import re
import tarfile
import time

import pytest

from app import cloudflare as cf
from app import config as c

ANTH = "160.79.104.0/21"


class FakeCF:
    """Just enough of the Cloudflare v4 API to provision a tunnel. Records every call."""

    def __init__(self, zones=None, deny=None):
        self.zones = zones if zones is not None else {"example.com": ("zone1", "acct1")}
        self.deny = deny or set()           # path fragments answered with 403
        self.calls, self.tunnels, self.configs, self.dns, self.lists, self.items = [], {}, {}, {}, {}, {}
        self.entry = None                   # firewall entrypoint ruleset
        self.n = 0

    def _id(self, p):
        self.n += 1
        return f"{p}{self.n}"

    def __call__(self, method, url, body, headers):
        assert headers["Authorization"] == "Bearer tok"
        path = url[len(cf.API):]
        self.calls.append((method, path, body))
        if any(d in path for d in self.deny):
            return 403, {"success": False, "errors": [{"code": 10000, "message": "Authentication error"}]}
        ok = lambda r: (200, {"success": True, "result": r})
        m = re.match(r"/zones\?name=(.+)$", path)
        if m:
            z = self.zones.get(m.group(1))
            return ok([{"id": z[0], "name": m.group(1), "status": "active", "account": {"id": z[1]}}] if z else [])
        m = re.match(r"/accounts/(\w+)/cfd_tunnel\?name=(.+)&is_deleted=false$", path)
        if m:
            return ok([{"id": i} for i, n in self.tunnels.items() if n == m.group(2)])
        if re.match(r"/accounts/\w+/cfd_tunnel$", path) and method == "POST":
            assert body["config_src"] == "cloudflare"
            i = self._id("tun"); self.tunnels[i] = body["name"]; return ok({"id": i})
        m = re.match(r"/accounts/\w+/cfd_tunnel/(\w+)/configurations$", path)
        if m:
            self.configs[m.group(1)] = body["config"]; return ok({})
        m = re.match(r"/accounts/\w+/cfd_tunnel/(\w+)/token$", path)
        if m:
            return ok(f"token-for-{m.group(1)}")
        m = re.match(r"/zones/(\w+)/dns_records\?name=(.+)$", path)
        if m:
            return ok([dict(r, id=i) for i, r in self.dns.items() if r["name"] == m.group(2)])
        if re.match(r"/zones/\w+/dns_records$", path) and method == "POST":
            self.dns[self._id("dns")] = dict(body); return ok({})
        m = re.match(r"/zones/\w+/dns_records/(\w+)$", path)
        if m and method == "PATCH":
            self.dns[m.group(1)] = dict(body); return ok({})
        if re.match(r"/accounts/\w+/rules/lists$", path):
            if method == "GET":
                return ok([{"id": i, "name": n} for i, n in self.lists.items()])
            i = self._id("list"); self.lists[i] = body["name"]; return ok({"id": i})
        m = re.match(r"/accounts/\w+/rules/lists/(\w+)/items$", path)
        if m:
            self.items[m.group(1)] = [x["ip"] for x in body]; return ok({"operation_id": "op"})
        if path.endswith(f"/rulesets/phases/{cf.PHASE}/entrypoint"):
            if method == "GET":
                return (404, {"success": False, "errors": [{"code": 10003, "message": "not found"}]}) \
                    if self.entry is None else ok(self.entry)
            self.entry = {"id": "rs1", "rules": [dict(r, id=self._id("rule")) for r in body["rules"]]}
            return ok(self.entry)
        m = re.match(r"/zones/\w+/rulesets/rs1/rules/(\w+)$", path)
        if m and method == "PATCH":
            for r in self.entry["rules"]:
                if r["id"] == m.group(1):
                    r.update(body)
            return ok(self.entry)
        if path.endswith("/rulesets/rs1/rules") and method == "POST":
            rule = {k: v for k, v in body.items() if k != "position"}
            self.entry["rules"].insert(body.get("position", {}).get("index", 999) - 1, dict(rule, id=self._id("rule")))
            return ok(self.entry)
        raise AssertionError(f"unexpected call {method} {path}")

    def our_rule(self):
        return next(r for r in self.entry["rules"] if r.get("ref") == cf.RULE_REF)


def _cfg(**kw):
    cfg = c.Config(cf_api_token="tok", cf_hostname="zotero.example.com", port=8000, **kw)
    cfg.ensure_secrets()
    return cfg


# ---------------------------------------------------------------- provisioning
def test_provision_creates_everything_and_fills_config():
    api, cfg = FakeCF(), _cfg()
    cf.provision(cfg, transport=api)
    tid = cfg.cf_tunnel_id
    assert api.tunnels[tid] == "zoteromcp-zotero.example.com"
    assert api.configs[tid]["ingress"][0] == {"hostname": "zotero.example.com", "service": "http://127.0.0.1:8000"}
    assert api.configs[tid]["ingress"][-1] == {"service": "http_status:404"}
    rec = next(iter(api.dns.values()))
    assert (rec["type"], rec["content"], rec["proxied"]) == ("CNAME", f"{tid}.cfargotunnel.com", True)
    assert api.items[cfg.cf_list_id] == [ANTH]
    assert cfg.cf_tunnel_token == f"token-for-{tid}" and cfg.cf_zone_id == "zone1" and cfg.cf_account_id == "acct1"
    cfg.tunnel = "cloudflare"
    assert cfg.configured and cfg.public_url == "https://zotero.example.com"


def test_provision_twice_creates_no_duplicates():
    api, cfg = FakeCF(), _cfg()
    cf.provision(cfg, transport=api)
    first = (dict(api.tunnels), dict(api.lists), len(api.dns), len(api.entry["rules"]))
    cf.provision(cfg, transport=api)
    assert (dict(api.tunnels), dict(api.lists), len(api.dns), len(api.entry["rules"])) == first


def test_subdomain_of_a_deeper_zone_is_found():
    api = FakeCF(zones={"lab.example.co.kr": ("z9", "a9")})
    cfg = _cfg(); cfg.cf_hostname = "https://Zotero.Lab.Example.co.kr/mcp"
    cf.provision(cfg, transport=api)
    assert cfg.cf_hostname == "zotero.lab.example.co.kr" and cfg.cf_zone_id == "z9"


def test_unknown_domain_explains_what_to_do():
    with pytest.raises(cf.CloudflareError, match="添加到 Cloudflare"):
        cf.provision(_cfg(), transport=FakeCF(zones={}))


def test_existing_non_cname_record_is_not_overwritten():
    api = FakeCF()
    api.dns["d0"] = {"type": "A", "name": "zotero.example.com", "content": "1.2.3.4", "proxied": False}
    with pytest.raises(cf.CloudflareError, match="A 记录"):
        cf.provision(_cfg(), transport=api)
    assert api.dns["d0"]["content"] == "1.2.3.4"


def test_missing_permission_names_the_permission():
    with pytest.raises(cf.CloudflareError, match="Account Filter Lists"):
        cf.provision(_cfg(), transport=FakeCF(deny={"/rules/lists"}))


# ---------------------------------------------------------------- access policy
def test_rule_blocks_unlisted_sources_and_all_sign_in_outside_auth_mode():
    api, cfg = FakeCF(), _cfg()
    cf.provision(cfg, transport=api)
    rule = api.our_rule()
    assert rule["action"] == "block" and rule["enabled"]
    expr = rule["expression"]
    assert '(http.host eq "zotero.example.com")' in expr
    assert f"not ip.src in ${cf.LIST_NAME}" in expr
    assert 'http.request.uri.path contains "/authorize"' in expr
    assert "starts_with" not in expr                     # reported unsupported on the Free plan
    assert "ip.src in {" not in expr                     # no exemption outside authorisation mode


def test_auth_mode_exempts_exactly_one_ip_and_expires():
    api, cfg = FakeCF(), _cfg()
    cf.provision(cfg, transport=api)
    cfg.auth_mode_ip, cfg.auth_mode_until = "211.234.10.20", time.time() + 900
    cf.apply_policy(cfg, transport=api)
    assert "not ip.src in {211.234.10.20} and" in api.our_rule()["expression"]
    assert len([r for r in api.entry["rules"] if r.get("ref") == cf.RULE_REF]) == 1      # patched, not added
    cfg.auth_mode_until = time.time() - 1
    cf.apply_policy(cfg, transport=api)
    assert "211.234.10.20" not in api.our_rule()["expression"]


def test_malformed_auth_ip_never_reaches_the_rule():
    cfg = _cfg()
    cfg.auth_mode_ip, cfg.auth_mode_until = '1.2.3.4} or true or ip.src in {1.1.1.1', time.time() + 900
    assert cf.auth_ip(cfg) == ""


def test_our_rule_goes_first_and_users_own_rules_are_kept():
    api, cfg = FakeCF(), _cfg()
    api.entry = {"id": "rs1", "rules": [{"id": "u1", "ref": "mine", "expression": "true", "action": "skip"}]}
    cf.provision(cfg, transport=api)
    assert [r.get("ref") for r in api.entry["rules"]] == [cf.RULE_REF, "mine"]


def test_chatgpt_ranges_go_into_the_list_when_enabled():
    api, cfg = FakeCF(), _cfg(openai_enabled=True, openai_cidrs=["20.0.1.0/24", "2603:1000::/40"])
    cf.provision(cfg, transport=api)
    assert api.items[cfg.cf_list_id] == [ANTH, "20.0.1.0/24", "2603:1000::/40"]


@pytest.mark.parametrize("given,expected", [
    (["160.79.104.0/21"], ["160.79.104.0/21"]),
    (["10.0.0.0/4"], []),                                  # wider than /8: refused by Cloudflare lists
    (["2001:db8::1/128"], ["2001:db8::/64"]),              # IPv6 narrower than /64 is widened to /64
    (["1.2.3.4/32", "1.2.3.4"], ["1.2.3.4"]),
    (["junk"], []),
])
def test_valid_cidrs(given, expected):
    assert cf.valid_cidrs(given) == expected


def test_empty_allow_list_is_refused():
    with pytest.raises(cf.CloudflareError):
        cf.set_list_items(cf.Client("tok", FakeCF()), "acct1", "l1", [])


@pytest.mark.parametrize("value", ["example", "", "zo tero.example.com", "a..com"])
def test_bad_hostnames_rejected(value):
    with pytest.raises(cf.CloudflareError):
        cf.normalize_hostname(value)


# ---------------------------------------------------------------- integration with services / panel
def test_auth_mode_with_cloudflare_updates_the_rule_without_restarting(monkeypatch):
    from app import services as svc
    cfg = _cfg(); cfg.tunnel = "cloudflare"
    saved = {}
    monkeypatch.setattr(svc.cfgmod, "load", lambda: saved.get("c", cfg))
    monkeypatch.setattr(svc.cfgmod, "save", lambda x: saved.__setitem__("c", x))
    applied = []
    monkeypatch.setattr(svc.cloudflare, "apply_policy", lambda c: applied.append(c.auth_mode_ip))
    monkeypatch.setattr(svc.ngrok, "start", lambda c: pytest.fail("ngrok must not start"))
    s = svc.Services()
    s.tunnel = object()
    monkeypatch.setattr(s, "_kill", lambda p: pytest.fail("tunnel must not be killed"))
    s.enter_auth_mode(15, ip="211.234.10.20")
    assert applied == ["211.234.10.20"]


def test_credentials_hide_the_unused_first_factor():
    cfg = _cfg(); cfg.tunnel = "cloudflare"
    assert cfg.public_host == "zotero.example.com"
    cfg.tunnel = "ngrok"; cfg.domain = "x.ngrok-free.dev"
    assert cfg.public_url == "https://x.ngrok-free.dev"


def test_cloudflared_is_extracted_from_the_mac_archive(monkeypatch, tmp_path):
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as t:
        data = b"#!/bin/sh\necho cloudflared\n"
        info = tarfile.TarInfo("cloudflared"); info.size = len(data)
        t.addfile(info, io.BytesIO(data))
    class R:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def read(self): return buf.getvalue()
    monkeypatch.setattr(cf, "bin_dir", lambda: tmp_path)
    monkeypatch.setattr(cf, "IS_WIN", False); monkeypatch.setattr(cf, "IS_MAC", True)
    monkeypatch.setattr(cf.platform, "machine", lambda: "arm64")
    seen = []
    monkeypatch.setattr(cf.urllib.request, "urlopen", lambda url, timeout=0: seen.append(url) or R())
    exe = cf.ensure_installed()
    assert seen[0].endswith("cloudflared-darwin-arm64.tgz")
    assert exe.read_bytes().startswith(b"#!/bin/sh") and exe.stat().st_mode & 0o100


def test_tunnel_token_stays_off_the_command_line(monkeypatch, tmp_path):
    cfg = _cfg(); cfg.cf_tunnel_token = "secret-token"
    monkeypatch.setattr(cf, "ensure_installed", lambda: tmp_path / "cloudflared")
    monkeypatch.setattr(cf, "logs_dir", lambda: tmp_path)
    got = {}
    monkeypatch.setattr(cf.subprocess, "Popen", lambda args, env=None, **k: got.update(args=args, env=env))
    cf.start(cfg)
    assert "secret-token" not in " ".join(got["args"]) and got["env"]["TUNNEL_TOKEN"] == "secret-token"
    assert "--metrics" in got["args"] and cf.METRICS in got["args"]
