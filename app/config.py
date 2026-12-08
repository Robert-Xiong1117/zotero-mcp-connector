import json
import secrets
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .paths import config_dir, restrict_permissions

ANTHROPIC_CIDR = "160.79.104.0/21"


@dataclass
class Config:
    ngrok_authtoken: str = ""
    domain: str = ""                      # e.g. foo.ngrok-free.dev
    admin_password: str = ""              # 2nd factor: zotero-mcp-lite login page
    basic_user: str = ""                  # 1st factor: ngrok basic-auth on login paths
    basic_password: str = ""
    port: int = 8000
    allow_cidrs: list = field(default_factory=lambda: [ANTHROPIC_CIDR])
    login_paths: list = field(default_factory=lambda: ["/authorize"])
    auth_mode_until: float = 0.0          # epoch seconds; personal IP allowed until then
    auth_mode_ip: str = ""
    paused: bool = False
    autostart: bool = True
    ai4paper_enabled: bool = False
    ai4paper_token: str = ""
    ai4paper_url: str = "http://127.0.0.1:23119/ai4paper/mcp"
    ai4paper_scheme: str = ""             # resolved by probe: bearer | x-api-key | query
    ai4paper_tools: list = field(default_factory=list)   # empty = defaults
    zmc_bridge_token: str = ""
    openai_enabled: bool = False          # also allow ChatGPT's published connector egress ranges
    openai_cidrs: list = field(default_factory=list)      # last good copy of that list
    openai_list_time: str = ""            # its creationTime, as published by OpenAI
    openai_checked_at: float = 0.0        # epoch seconds of the last successful download
    tunnel: str = "ngrok"                 # "ngrok" | "cloudflare"
    cf_api_token: str = ""                # Cloudflare API token (Tunnel, Filter Lists, DNS, Zone WAF: edit)
    cf_hostname: str = ""                 # e.g. zotero.example.com
    cf_account_id: str = ""               # filled in by cloudflare.provision()
    cf_zone_id: str = ""
    cf_tunnel_id: str = ""
    cf_tunnel_token: str = ""
    cf_list_id: str = ""

    @property
    def public_host(self) -> str:
        return self.cf_hostname if self.tunnel == "cloudflare" else self.domain

    @property
    def public_url(self) -> str:
        return f"https://{self.public_host}" if self.public_host else ""

    @property
    def configured(self) -> bool:
        if self.tunnel == "cloudflare":
            return bool(self.cf_api_token and self.cf_hostname and self.cf_tunnel_token
                        and self.cf_zone_id and self.cf_list_id and self.admin_password)
        return bool(self.ngrok_authtoken and self.domain and self.admin_password
                    and self.basic_user and self.basic_password)

    def ensure_secrets(self) -> None:
        if not self.admin_password:
            self.admin_password = secrets.token_urlsafe(32)
        if not self.basic_user:
            self.basic_user = "zotero-" + secrets.token_hex(3)
        if not self.basic_password:
            self.basic_password = secrets.token_urlsafe(24)
        if not self.zmc_bridge_token:
            self.zmc_bridge_token = "zmc-" + secrets.token_urlsafe(24)


TOOL_ENV_KEYS = ("ZMC_BRIDGE_TOKEN", "ZMC_AI4PAPER_TOKEN", "ZMC_AI4PAPER_URL", "ZMC_AI4PAPER_SCHEME",
                 "ZMC_AI4PAPER_TOOLS")


def tool_env(cfg: "Config") -> dict:
    """Env the tool layer reads: bridge token and (if enabled) the AI4Paper proxy settings."""
    env = {"ZMC_BRIDGE_TOKEN": cfg.zmc_bridge_token}
    if cfg.ai4paper_enabled and cfg.ai4paper_token:
        env.update({"ZMC_AI4PAPER_TOKEN": cfg.ai4paper_token, "ZMC_AI4PAPER_URL": cfg.ai4paper_url,
                    "ZMC_AI4PAPER_SCHEME": cfg.ai4paper_scheme or "bearer",
                    "ZMC_AI4PAPER_TOOLS": ",".join(ai4paper_tools(cfg))})
    return env


def ai4paper_tools(cfg: "Config") -> list:
    from .ai4paper import DEFAULT_TOOLS
    return list(cfg.ai4paper_tools) if cfg.ai4paper_tools else list(DEFAULT_TOOLS)


def config_path() -> Path:
    return config_dir() / "config.json"


def load() -> Config:
    p = config_path()
    if not p.exists():
        return Config()
    data = json.loads(p.read_text(encoding="utf-8"))
    known = {k: v for k, v in data.items() if k in Config.__dataclass_fields__}
    return Config(**known)


def save(cfg: Config) -> None:
    p = config_path()
    p.write_text(json.dumps(asdict(cfg), ensure_ascii=False, indent=2), encoding="utf-8")
    restrict_permissions(p)


def normalize_domain(value: str) -> str:
    v = value.strip()
    for prefix in ("https://", "http://"):
        if v.lower().startswith(prefix):
            v = v[len(prefix):]
    return v.split("/")[0].strip()


def import_legacy(folder: str) -> Config:
    """Import settings from the earlier script-based setup (E:\\zotero_mcp)."""
    import re
    f = Path(folder)
    cfg = load()
    env = f / ".env"
    if env.exists():
        for line in env.read_text(encoding="utf-8", errors="ignore").splitlines():
            if line.startswith("ZOTERO_MCP_ADMIN_PASSWORD="):
                cfg.admin_password = line.split("=", 1)[1].strip()
            elif line.startswith("ZOTERO_MCP_PUBLIC_URL="):
                cfg.domain = normalize_domain(line.split("=", 1)[1])
    pol = f / "ngrok-policy.yml"
    if pol.exists():
        m = re.search(r'^\s+- "([^":]+):([^"]+)"\s*$', pol.read_text(encoding="utf-8", errors="ignore"), re.M)
        if m:
            cfg.basic_user, cfg.basic_password = m.group(1), m.group(2)
    return cfg
