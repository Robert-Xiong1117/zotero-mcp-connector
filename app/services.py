"""Start/stop/health-check of the MCP server and the ngrok tunnel, plus a watchdog."""
import json
import logging
import os
import subprocess
import threading
import time
import urllib.error
import urllib.request

from . import autostart, bridge
from . import config as cfgmod
from . import cloudflare, ngrok, providers
from .paths import IS_WIN, logs_dir, self_command

log = logging.getLogger("zotero-mcp-connector")
_NOPROXY = urllib.request.build_opener(urllib.request.ProxyHandler({}))
ZOTERO_API = "http://127.0.0.1:23119/api/users/0/items?limit=1"
NGROK_API = "http://127.0.0.1:4040/api"


def http_code(url: str, timeout: float = 5.0, headers=None, method: str = "GET", data: bytes = None) -> int:
    req = urllib.request.Request(url, headers=headers or {}, method=method, data=data)
    try:
        with _NOPROXY.open(req, timeout=timeout) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code
    except Exception:
        return 0


def mcp_server_up(port: int, timeout: float = 3.0) -> bool:
    """The MCP server is up and still behind OAuth: an unauthenticated POST gets 401.

    POST, not GET: the server runs stateless HTTP, where GET /mcp is 405 (no stream to open)
    before auth is even checked, so a GET probe would report a healthy server as down."""
    return http_code(f"http://127.0.0.1:{port}/mcp", timeout, method="POST", data=b"{}",
                     headers={"Content-Type": "application/json",
                              "Accept": "application/json, text/event-stream"}) == 401


def http_json(url: str, timeout: float = 3.0):
    try:
        with _NOPROXY.open(url, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))
    except Exception:
        return None


PUBLIC_IP_SERVICES = (
    "https://api.ipify.org",
    "https://ifconfig.me/ip",
    "https://icanhazip.com",
    "https://checkip.amazonaws.com",
    # Last resort, over plain HTTP: still answers when HTTPS fails (e.g. a machine without CA certificates).
    # The address is not secret; a forged answer would only open the allow-list to a wrong IP for 15 minutes.
    "http://checkip.amazonaws.com",
)


def valid_public_ipv4(value: str):
    """The address as a string if it is one public IPv4 address, else None."""
    import ipaddress
    try:
        ip = ipaddress.IPv4Address((value or "").strip())
    except ValueError:
        return None
    return str(ip) if ip.is_global else None


def lookup_public_ip() -> tuple:
    """(ip, errors): this machine's public IPv4 address, or "" plus why each service failed."""
    errors = []
    for url in PUBLIC_IP_SERVICES:
        try:
            with urllib.request.urlopen(url, timeout=10) as r:
                ip = valid_public_ipv4(r.read().decode(errors="replace")[:64])
            if ip:
                return ip, errors
            errors.append(f"{url}: 返回的不是公网 IPv4 地址")
        except Exception as e:
            errors.append(f"{url}: {type(e).__name__}: {e}")
    log.warning("public IP lookup failed: %s", "; ".join(errors))
    return "", errors


def public_ip() -> str:
    return lookup_public_ip()[0]


class Services:
    def __init__(self):
        self.lock = threading.RLock()
        self.server = None
        self.tunnel = None
        self.last_status = {}
        self.events = []          # short history shown in the panel
        self._stop = threading.Event()
        self._providers_tried = 0.0
        self._zotero_launch_tried = 0.0
        self.last_ip_errors = []

    # ---------- helpers ----------
    ZOTERO_RELAUNCH_INTERVAL = 600   # seconds; gives a slow start time to finish and doesn't fight a user who quit it

    def relaunch_zotero_if_down(self, st: dict) -> None:
        """Every tool needs Zotero's local API, so a closed Zotero makes the connector useless:
        start it again, at most once every ten minutes."""
        if st.get("zotero") == 200 or time.time() - self._zotero_launch_tried < self.ZOTERO_RELAUNCH_INTERVAL:
            return
        self._zotero_launch_tried = time.time()
        if autostart.launch_zotero_if_needed():
            self.note("Zotero 未运行，已自动启动")

    def note(self, msg: str) -> None:
        stamp = time.strftime("%H:%M:%S")
        self.events.append(f"{stamp}  {msg}")
        self.events = self.events[-30:]
        log.info(msg)

    @staticmethod
    def _kill(proc):
        if proc and proc.poll() is None:
            try:
                proc.terminate()
                proc.wait(timeout=8)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass

    def _kill_strays(self, port: int) -> None:
        """Kill leftovers (e.g. from a crashed manager) holding our port / an orphan ngrok."""
        try:
            import psutil
            me = os.getpid()
            for p in psutil.process_iter(["pid"]):
                if p.pid in (0, 4, me):
                    continue
                try:
                    for c in p.net_connections(kind="tcp"):
                        if c.laddr and c.laddr.port == port and c.status == psutil.CONN_LISTEN:
                            p.kill()
                            break
                except (psutil.AccessDenied, psutil.NoSuchProcess):
                    continue
            for p in psutil.process_iter(["name"]):
                if (p.info.get("name") or "").lower() in ("ngrok", "ngrok.exe"):
                    p.kill()
                elif (p.info.get("name") or "").lower() in ("cloudflared", "cloudflared.exe"):
                    try:                                  # only ours: the one using our metrics address
                        if cloudflare.METRICS in " ".join(p.cmdline()):
                            p.kill()
                    except (psutil.AccessDenied, psutil.NoSuchProcess):
                        pass
        except Exception:
            pass

    # ---------- lifecycle ----------
    def start(self) -> bool:
        with self.lock:
            cfg = cfgmod.load()
            if not cfg.configured:
                self.note("尚未完成设置")
                return False
            cfg.paused = False
            cfg.ensure_secrets()          # upgrades from <1.2.0 get a bridge token here
            self._refresh_providers(cfg)
            cfgmod.save(cfg)
            self.stop(keep_paused_flag=True)
            self._kill_strays(cfg.port)

            env = dict(os.environ)
            env["ZOTERO_MCP_ADMIN_PASSWORD"] = cfg.admin_password
            env["ZOTERO_MCP_PUBLIC_URL"] = cfg.public_url
            for k in cfgmod.TOOL_ENV_KEYS:
                env.pop(k, None)
            env.update(cfgmod.tool_env(cfg))
            out = open(logs_dir() / "server.log", "ab")
            kw = {"creationflags": 0x08000000} if IS_WIN else {"start_new_session": True}
            cmd = self_command() + ["serve-connector", str(cfg.port)]
            self.server = subprocess.Popen(cmd, env=env, stdin=subprocess.DEVNULL,
                                           stdout=out, stderr=out, **kw)
            for _ in range(90):
                if mcp_server_up(cfg.port, 2):
                    break
                if self.server.poll() is not None:
                    self.note("MCP 服务器启动失败，查看 logs/server.log")
                    return False
                time.sleep(1)
            else:
                self.note("MCP 服务器 90 秒内未就绪")
                return False

            name = "Cloudflare" if cfg.tunnel == "cloudflare" else "ngrok"
            try:
                if cfg.tunnel == "cloudflare":
                    cloudflare.apply_policy(cfg)          # allow-list may have changed while we were off
                self.tunnel = self._start_tunnel(cfg)
            except Exception as e:
                self.note(f"{name} 启动失败：{e}")
                return False
            for _ in range(45):
                if self._tunnel_up(cfg):
                    self.note("已启动：服务器与隧道在线")
                    return True
                if self.tunnel.poll() is not None:
                    break
                time.sleep(1)
            self.note(f"{name} 隧道未建立，查看 logs/{'cloudflared' if cfg.tunnel == 'cloudflare' else 'ngrok'}.log")
            return False

    def stop(self, keep_paused_flag: bool = False) -> None:
        with self.lock:
            self._kill(self.tunnel)
            self._kill(self.server)
            self.tunnel = self.server = None
            if not keep_paused_flag:
                cfg = cfgmod.load()
                cfg.paused = True
                cfgmod.save(cfg)
                self.note("已停止（自动守护已暂停）")

    def _refresh_providers(self, cfg, force: bool = False) -> bool:
        """Refresh ChatGPT's ranges into cfg (not saved). True if the allow-list changed."""
        self._providers_tried = time.time()
        try:
            changed = providers.refresh_openai(cfg, force=force)
        except providers.ProviderError as e:
            self.note(f"{e}；ChatGPT 暂不可用")
            return False
        if changed:
            self.note(f"ChatGPT IP 列表已更新：{len(cfg.openai_cidrs)} 条（OpenAI 发布于 {cfg.openai_list_time[:10]}）")
        return changed

    def set_openai(self, enabled: bool) -> dict:
        """Panel switch: turn ChatGPT access on/off and reload the tunnel."""
        cfg = cfgmod.load()
        cfg.openai_enabled = enabled
        if enabled:
            try:
                providers.refresh_openai(cfg, force=True)
            except providers.ProviderError as e:
                cfg.openai_enabled = False
                cfgmod.save(cfg)
                raise ValueError(str(e)) from None
        cfgmod.save(cfg)
        if cfg.configured and not cfg.paused:
            self.restart_tunnel()
        self.note(f"ChatGPT 访问已{'开启' if enabled else '关闭'}")
        return {"enabled": cfg.openai_enabled, "count": len(cfg.openai_cidrs), "list_time": cfg.openai_list_time}

    @staticmethod
    def _start_tunnel(cfg):
        return cloudflare.start(cfg) if cfg.tunnel == "cloudflare" else ngrok.start(cfg)

    def restart_tunnel(self) -> None:
        """Re-apply the access policy (auth mode on/off, allow-list change) without touching the server.
        ngrok reads its policy at start, so it restarts; Cloudflare's policy is a WAF rule, updated in place."""
        with self.lock:
            cfg = cfgmod.load()
            if cfg.tunnel == "cloudflare":
                cloudflare.apply_policy(cfg)
                return
            self._kill(self.tunnel)
            self.tunnel = ngrok.start(cfg)

    # ---------- auth mode ----------
    def enter_auth_mode(self, minutes: int = 15, ip: str = None) -> str:
        """Allow this machine's public IP for `minutes`. `ip`, when given, is one the user typed in
        (used when every lookup service fails); it must be a single public IPv4 address."""
        if ip:
            ip = valid_public_ipv4(ip)
            if not ip:
                raise ValueError("请填写一个公网 IPv4 地址（例如 211.234.10.20），不能是 192.168.x.x、10.x.x.x 这类内网地址")
        else:
            ip, self.last_ip_errors = lookup_public_ip()
            if not ip:
                return ""
        cfg = cfgmod.load()
        cfg.auth_mode_ip = ip
        cfg.auth_mode_until = time.time() + minutes * 60
        cfgmod.save(cfg)
        self.restart_tunnel()
        self.note(f"授权模式开启 {minutes} 分钟（临时放行 {ip}）")
        return ip

    def exit_auth_mode(self) -> None:
        cfg = cfgmod.load()
        cfg.auth_mode_ip, cfg.auth_mode_until = "", 0.0
        cfgmod.save(cfg)
        self.restart_tunnel()
        self.note("授权模式已结束，白名单只保留 Anthropic")

    # ---------- health ----------
    @staticmethod
    def _tunnel_up(cfg) -> bool:
        if cfg.tunnel == "cloudflare":
            return http_code(f"http://{cloudflare.METRICS}/ready", 3) == 200
        data = http_json(f"{NGROK_API}/tunnels")
        if not data:
            return False
        return any(t.get("public_url", "").rstrip("/") == cfg.public_url for t in data.get("tunnels", []))

    def status(self) -> dict:
        cfg = cfgmod.load()
        st = {
            "configured": cfg.configured,
            "paused": cfg.paused,
            "url": f"{cfg.public_url}/mcp" if cfg.public_host else "",
            "zotero": http_code(ZOTERO_API, 3),
            "server": mcp_server_up(cfg.port, 3),
            "tunnel": self._tunnel_up(cfg) if cfg.configured else False,
            "auth_mode_left": max(0, int(cfg.auth_mode_until - time.time())),
            "auth_mode_ip": cfg.auth_mode_ip,
            "openai": {"enabled": cfg.openai_enabled, "count": len(cfg.openai_cidrs),
                       "list_time": cfg.openai_list_time[:10]},
            "ai4paper_enabled": cfg.ai4paper_enabled and bool(cfg.ai4paper_token),
            "ai4paper_reachable": http_code(cfg.ai4paper_url, 3) != 0 if cfg.ai4paper_enabled else False,
            "ai4paper_tool_count": len(cfgmod.ai4paper_tools(cfg)),
            "bridge": bridge.ping(cfg.zmc_bridge_token) if cfg.configured else {"state": "no-token"},
            "events": list(self.events[-10:]),
            "requests": [],
        }
        if st["tunnel"]:
            data = http_json(f"{NGROK_API}/requests/http?limit=10") or {}
            for q in data.get("requests", []):
                ip = (q.get("remote_addr") or "").split(":")[0]
                st["requests"].append({
                    "time": (q.get("start") or "")[11:19],
                    "method": (q.get("request") or {}).get("method", ""),
                    "path": ((q.get("request") or {}).get("uri", "")).split("?")[0],
                    "status": (q.get("response") or {}).get("status_code", ""),
                    "from": "Claude" if ip.startswith("160.79.") else ip,
                })
        if not cfg.configured:
            st["level"] = "idle"
        elif cfg.paused:
            st["level"] = "idle"
        elif st["zotero"] == 200 and st["server"] and st["tunnel"]:
            st["level"] = "ok"
        elif st["server"] or st["tunnel"]:
            st["level"] = "warn"
        else:
            st["level"] = "bad"
        self.last_status = st
        return st

    # ---------- watchdog ----------
    def watchdog(self, interval: int = 60) -> None:
        def loop():
            time.sleep(5)
            while not self._stop.is_set():
                try:
                    cfg = cfgmod.load()
                    if cfg.auth_mode_until and cfg.auth_mode_until < time.time():
                        self.exit_auth_mode()
                    if cfg.openai_enabled and time.time() - self._providers_tried > 3600:
                        if self._refresh_providers(cfg):
                            cfgmod.save(cfg)
                            if cfg.configured and not cfg.paused:
                                self.restart_tunnel()
                        elif cfg.openai_checked_at > self._providers_tried - 5:
                            cfgmod.save(cfg)      # unchanged, but remember when we last checked
                    if cfg.configured and not cfg.paused:
                        st = self.status()
                        if st["zotero"] != 200:
                            self.relaunch_zotero_if_down(st)   # server/tunnel can't help until Zotero is back
                        elif not (st["server"] and st["tunnel"]):
                            self.note("检测到异常，自动重启")
                            self.start()
                except Exception as e:
                    log.exception("watchdog: %s", e)
                self._stop.wait(interval)
        threading.Thread(target=loop, daemon=True, name="watchdog").start()

    def shutdown(self) -> None:
        self._stop.set()
        with self.lock:
            self._kill(self.tunnel)
            self._kill(self.server)
