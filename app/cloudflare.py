"""Cloudflare Tunnel: an alternative to ngrok with no browser warning page.

ngrok's free plan puts an interstitial ("You are about to visit…") in front of every browser request.
The OAuth sign-in is the one step that runs in a browser, and the embedded windows of the Claude
desktop app and the Office add-in cannot get past it. A Cloudflare named tunnel on the user's own
domain has no such page.

Everything is set up through the Cloudflare API with one token the user creates:
  zone lookup -> named tunnel (remotely managed) -> ingress to 127.0.0.1:<port> -> DNS CNAME
  -> tunnel token -> IP list "zoteromcp_allow" -> WAF custom rule.

Protection mirrors the ngrok policy, one step stricter:
  * any source not on the allow-list is blocked at Cloudflare (never reaches this computer);
  * the sign-in pages (/authorize...) are blocked for everyone, except the one IP allowed during
    authorisation mode. This replaces ngrok's basic-auth first factor; the admin password and the
    per-request OAuth token still apply behind it.
Authorisation mode only rewrites the WAF rule, so the tunnel never restarts.
"""
import ipaddress
import json
import os
import platform
import shutil
import stat
import subprocess
import tarfile
import time
import urllib.error
import urllib.request
from pathlib import Path

from .paths import IS_MAC, IS_WIN, bin_dir, logs_dir

API = "https://api.cloudflare.com/client/v4"
LIST_NAME = "zoteromcp_allow"
RULE_REF = "zoteromcp_allowlist"
PHASE = "http_request_firewall_custom"
METRICS = "127.0.0.1:20241"            # cloudflared's local metrics / readiness endpoint
LOGIN_PREFIX = "/authorize"

DOWNLOADS = {
    ("win", "amd64"): "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-windows-amd64.exe",
    ("win", "arm64"): "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-windows-amd64.exe",
    ("mac", "arm64"): "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-darwin-arm64.tgz",
    ("mac", "amd64"): "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-darwin-amd64.tgz",
    ("linux", "amd64"): "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64",
    ("linux", "arm64"): "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-arm64",
}


class CloudflareError(Exception):
    pass


# ---------------------------------------------------------------- API
class Client:
    """Minimal Cloudflare v4 client. `transport(method, url, body, headers) -> (status, dict)` can be
    replaced in tests."""

    def __init__(self, token: str, transport=None):
        if not token:
            raise CloudflareError("请填写 Cloudflare API 令牌")
        self.token = token
        self.transport = transport or _urllib_transport

    def call(self, method: str, path: str, body=None, ok404: bool = False):
        status, data = self.transport(method, API + path, body,
                                      {"Authorization": f"Bearer {self.token}", "Content-Type": "application/json"})
        if ok404 and status == 404:
            return None
        if not (data or {}).get("success", False):
            errs = "; ".join(f"{e.get('code')}: {e.get('message')}" for e in (data or {}).get("errors", [])) or f"HTTP {status}"
            raise CloudflareError(_explain(path, status, errs))
        return data.get("result")


def _urllib_transport(method, url, body, headers):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, json.loads(r.read().decode() or "{}")
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read().decode() or "{}")
        except ValueError:
            return e.code, {}


def _explain(path: str, status: int, errs: str) -> str:
    if status in (401, 403) or "Authentication" in errs or "10000" in errs:
        need = ("Cloudflare Tunnel · Edit" if "/cfd_tunnel" in path else
                "Account Filter Lists · Edit" if "/rules/lists" in path else
                "Zone WAF · Edit" if "/rulesets" in path else
                "DNS · Edit" if "/dns_records" in path else "对应权限")
        return f"Cloudflare 拒绝了请求（{errs}）。请检查 API 令牌是否包含权限：{need}"
    return f"Cloudflare API 错误（{path}）：{errs}"


# ---------------------------------------------------------------- pure helpers
def apex_candidates(hostname: str) -> list:
    """zotero.lab.example.co.uk -> [lab.example.co.uk, example.co.uk, co.uk] (longest first, >=2 labels)."""
    labels = hostname.strip(".").lower().split(".")
    return [".".join(labels[i:]) for i in range(len(labels) - 1)]


def normalize_hostname(value: str) -> str:
    v = (value or "").strip().lower()
    for prefix in ("https://", "http://"):
        if v.startswith(prefix):
            v = v[len(prefix):]
    v = v.split("/")[0].strip(".")
    if v.count(".") < 1 or any(not part or len(part) > 63 for part in v.split(".")) \
            or not all(c.isalnum() or c in "-." for c in v):
        raise CloudflareError("请填写完整的主机名，例如 zotero.example.com")
    return v


def valid_cidrs(cidrs) -> list:
    """Keep entries Cloudflare IP lists accept (IPv4 /8–/32, IPv6 /12–/64), normalised."""
    out = []
    for c in cidrs:
        try:
            n = ipaddress.ip_network(str(c).strip(), strict=False)
        except ValueError:
            continue
        lo, hi = (8, 32) if n.version == 4 else (12, 64)
        if n.prefixlen < lo:
            continue
        if n.prefixlen > hi:
            n = n.supernet(new_prefix=hi)
        s = str(n.network_address) if n.prefixlen == (32 if n.version == 4 else 128) else str(n)
        if s not in out:
            out.append(s)
    return out


def auth_ip(cfg) -> str:
    """The authorisation-mode IP while the mode is on (validated), else ""."""
    if not (cfg.auth_mode_ip and cfg.auth_mode_until > time.time()):
        return ""
    try:
        return str(ipaddress.IPv4Address(cfg.auth_mode_ip.strip()))
    except ValueError:
        return ""


def rule_expression(hostname: str, auth: str = "") -> str:
    """Block = not on the allow-list, or a sign-in page; the auth-mode IP (if any) is exempt from both."""
    host = f'(http.host eq "{hostname}")'
    # `contains`, not starts_with(): reported to fail to parse in Free-plan custom rules. A path that merely
    # contains "/authorize" elsewhere does not exist on this server, so the wider match blocks nothing real.
    blocked = f'((not ip.src in ${LIST_NAME}) or http.request.uri.path contains "{LOGIN_PREFIX}")'
    if auth:
        return f"{host} and not ip.src in {{{auth}}} and {blocked}"
    return f"{host} and {blocked}"


def firewall_rule(hostname: str, auth: str = "") -> dict:
    return {"ref": RULE_REF, "action": "block", "enabled": True,
            "description": "ZoteroMCP: allow-list, sign-in only in authorisation mode",
            "expression": rule_expression(hostname, auth)}


# ---------------------------------------------------------------- provisioning
def find_zone(cl: Client, hostname: str) -> dict:
    for name in apex_candidates(hostname):
        zones = cl.call("GET", f"/zones?name={name}") or []
        if zones:
            z = zones[0]
            return {"zone_id": z["id"], "account_id": z["account"]["id"], "zone_name": z["name"],
                    "status": z.get("status", "")}
    raise CloudflareError(f"在这个 Cloudflare 账户里找不到 {hostname} 所属的域名。请先把域名添加到 Cloudflare，"
                          "并确认 API 令牌的「Zone Resources」包含它")


def ensure_tunnel(cl: Client, account: str, hostname: str) -> str:
    name = f"zoteromcp-{hostname}"
    found = cl.call("GET", f"/accounts/{account}/cfd_tunnel?name={name}&is_deleted=false") or []
    if found:
        return found[0]["id"]
    return cl.call("POST", f"/accounts/{account}/cfd_tunnel", {"name": name, "config_src": "cloudflare"})["id"]


def set_ingress(cl: Client, account: str, tunnel_id: str, hostname: str, port: int) -> None:
    cl.call("PUT", f"/accounts/{account}/cfd_tunnel/{tunnel_id}/configurations",
            {"config": {"ingress": [{"hostname": hostname, "service": f"http://127.0.0.1:{port}"},
                                    {"service": "http_status:404"}]}})


def ensure_dns(cl: Client, zone: str, hostname: str, tunnel_id: str) -> None:
    target = f"{tunnel_id}.cfargotunnel.com"
    record = {"type": "CNAME", "name": hostname, "content": target, "proxied": True,
              "comment": "ZoteroMCP tunnel"}
    existing = cl.call("GET", f"/zones/{zone}/dns_records?name={hostname}") or []
    if existing:
        r = existing[0]
        if r.get("type") != "CNAME":
            raise CloudflareError(f"{hostname} 已有一条 {r.get('type')} 记录，请换一个主机名，或先在 Cloudflare 删除它")
        if r.get("content") != target or not r.get("proxied"):
            cl.call("PATCH", f"/zones/{zone}/dns_records/{r['id']}", record)
        return
    cl.call("POST", f"/zones/{zone}/dns_records", record)


def tunnel_token(cl: Client, account: str, tunnel_id: str) -> str:
    return cl.call("GET", f"/accounts/{account}/cfd_tunnel/{tunnel_id}/token")


def ensure_list(cl: Client, account: str) -> str:
    for lst in cl.call("GET", f"/accounts/{account}/rules/lists") or []:
        if lst.get("name") == LIST_NAME:
            return lst["id"]
    return cl.call("POST", f"/accounts/{account}/rules/lists",
                   {"name": LIST_NAME, "kind": "ip", "description": "ZoteroMCP allow-list (managed by the app)"})["id"]


def set_list_items(cl: Client, account: str, list_id: str, cidrs) -> int:
    items = [{"ip": c} for c in valid_cidrs(cidrs)]
    if not items:
        raise CloudflareError("白名单为空，拒绝写入（会把 Anthropic 也挡在外面）")
    cl.call("PUT", f"/accounts/{account}/rules/lists/{list_id}/items", items)
    return len(items)


def set_firewall(cl: Client, zone: str, hostname: str, auth: str = "") -> None:
    rule = firewall_rule(hostname, auth)
    entry = cl.call("GET", f"/zones/{zone}/rulesets/phases/{PHASE}/entrypoint", ok404=True)
    if not entry:
        cl.call("PUT", f"/zones/{zone}/rulesets/phases/{PHASE}/entrypoint", {"rules": [rule]})
        return
    mine = next((r for r in entry.get("rules") or [] if r.get("ref") == RULE_REF), None)
    if mine:
        cl.call("PATCH", f"/zones/{zone}/rulesets/{entry['id']}/rules/{mine['id']}", rule)
    else:
        # first in the phase, so no other custom rule can "skip" it
        cl.call("POST", f"/zones/{zone}/rulesets/{entry['id']}/rules", {**rule, "position": {"index": 1}})


def provision(cfg, transport=None, progress=None) -> None:
    """Create or repair everything on Cloudflare for cfg.cf_hostname; fills the cf_* fields of cfg
    (caller saves). Safe to run again: each step finds what exists before creating."""
    from .providers import allow_list
    say = progress or (lambda m: None)
    cl = Client(cfg.cf_api_token, transport)
    host = normalize_hostname(cfg.cf_hostname)
    say("正在查找域名…")
    z = find_zone(cl, host)
    say("正在创建隧道…")
    tid = ensure_tunnel(cl, z["account_id"], host)
    set_ingress(cl, z["account_id"], tid, host, cfg.port)
    say("正在设置 DNS…")
    ensure_dns(cl, z["zone_id"], host, tid)
    token = tunnel_token(cl, z["account_id"], tid)
    say("正在设置 IP 白名单与防火墙…")
    list_id = ensure_list(cl, z["account_id"])
    set_list_items(cl, z["account_id"], list_id, allow_list(cfg))
    set_firewall(cl, z["zone_id"], host, auth_ip(cfg))
    cfg.cf_hostname, cfg.cf_account_id, cfg.cf_zone_id = host, z["account_id"], z["zone_id"]
    cfg.cf_tunnel_id, cfg.cf_tunnel_token, cfg.cf_list_id = tid, token, list_id
    if z.get("status") and z["status"] != "active":
        say(f"提示：域名 {z['zone_name']} 在 Cloudflare 的状态是「{z['status']}」，nameserver 生效前外部还访问不到")


def apply_policy(cfg, transport=None) -> None:
    """Re-apply allow-list + firewall rule (auth mode on/off, ChatGPT list change). No tunnel restart."""
    from .providers import allow_list
    cl = Client(cfg.cf_api_token, transport)
    set_list_items(cl, cfg.cf_account_id, cfg.cf_list_id, allow_list(cfg))
    set_firewall(cl, cfg.cf_zone_id, cfg.cf_hostname, auth_ip(cfg))


# ---------------------------------------------------------------- cloudflared
def _platform_key():
    osname = "win" if IS_WIN else "mac" if IS_MAC else "linux"
    m = platform.machine().lower()
    return osname, "arm64" if m in ("arm64", "aarch64") else "amd64"


def exe_path() -> Path:
    return bin_dir() / ("cloudflared.exe" if IS_WIN else "cloudflared")


def ensure_installed(progress=None) -> Path:
    exe = exe_path()
    if exe.exists():
        return exe
    url = DOWNLOADS[_platform_key()]
    if progress:
        progress(f"正在下载 cloudflared：{url}")
    with urllib.request.urlopen(url, timeout=180) as r:
        data = r.read()
    tmp = exe.with_suffix(".download")
    if url.endswith(".tgz"):
        import io
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as t:
            member = next(m for m in t.getmembers() if m.isfile() and Path(m.name).name == "cloudflared")
            tmp.write_bytes(t.extractfile(member).read())
    else:
        tmp.write_bytes(data)
    if not IS_WIN:
        tmp.chmod(tmp.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    shutil.move(str(tmp), str(exe))
    return exe


def start(cfg) -> subprocess.Popen:
    if not cfg.cf_tunnel_token:
        raise CloudflareError("Cloudflare 隧道尚未配置")
    exe = ensure_installed()
    env = dict(os.environ)
    env["TUNNEL_TOKEN"] = cfg.cf_tunnel_token            # not on the command line, so not in process lists
    log = logs_dir() / "cloudflared.log"
    args = [str(exe), "tunnel", "--no-autoupdate", "--metrics", METRICS, "--logfile", str(log), "run"]
    kw = {"creationflags": 0x08000000} if IS_WIN else {"start_new_session": True}
    return subprocess.Popen(args, env=env, stdin=subprocess.DEVNULL,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **kw)


def version() -> str:
    try:
        r = subprocess.run([str(exe_path()), "--version"], capture_output=True, text=True, timeout=20,
                           creationflags=0x08000000 if IS_WIN else 0)
        return r.stdout.strip().splitlines()[0] if r.stdout.strip() else ""
    except Exception:
        return ""
