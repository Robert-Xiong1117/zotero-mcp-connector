# Changelog

## 1.5.1 — 2026-12-30
### 修复
- **「服务出现异常，正在自动恢复」误报。** 以前任何一项检查有一次在 3 秒内没回应就弹通知。现在同一项连续 3 次（约 30 秒）失败才通知，
  每次中断只通知一次，并写明是 Zotero、MCP 服务器还是隧道，以及电脑是否断网。程序自己重启期间不计入。
- **断网时越修越坏**（日志里的 `Cloudflare 启动失败：[Errno 8] nodename nor servname provided`，常见于 Mac 睡眠前后）。
  看门狗会关掉本可自行重连的隧道，又因为没网而启动失败。现在没网时不重启，等联网；进程还在但没回应时，连续两次检查（约 2 分钟）失败才重启；进程已退出则立即重启。
- **Cloudflare 规则因断网更新失败时不再放弃启动隧道**：沿用 Cloudflare 上已有的规则，之后每分钟补更新一次。Cloudflare 明确拒绝（例如令牌权限不足）时仍会停止并报错。
- 授权模式若在断网时到期，联网后会补上收回临时 IP 的规则更新，不再遗漏。
### 变更
- 短暂的检查失败和恢复也写进 `manager.log`，包含是哪一项、持续多久。

## 1.5.0 — 2026-12-08
### 新增
- **Cloudflare Tunnel，可替代 ngrok，没有浏览器提示页。** ngrok 免费版的「You are about to visit…」页面
  让 Claude 桌面端和 PPT 加载项的登录窗口无法完成授权。填一个主机名和 Cloudflare API 令牌，程序自动创建命名隧道、
  DNS 记录、IP 列表和防火墙规则，并下载、运行 cloudflared（隧道令牌通过环境变量传入，不出现在命令行）。
- 防火墙规则：不在白名单里的来源一律拦截；`/authorize` 登录页平时完全关闭，只在授权模式下对你的 IP 开放
  （比 ngrok 的第一道凭证更严）。授权模式只更新规则，不重启隧道。规则使用免费套餐可用的 `contains`，不用 `starts_with()`。
- 面板新增「隧道」卡片：配置 / 修复 Cloudflare、切回 ngrok；首次设置页也可直接选 Cloudflare。

### 修复
- **「查看登录凭证」点开是空的**（v1.4.0 起）：面板按「主界面第一个折叠框」挂载凭证，加入「本机 AI 客户端」卡片后挂到了别的折叠框上。改为按 id 挂载；Cloudflare 模式下只显示管理员密码。

### 测试
- `tests/test_cloudflare.py`（25 项）：用内存中的模拟 Cloudflare API 验证全流程创建、重复运行不产生重复资源、深层子域名、
  域名不在账户时的提示、不覆盖已有非 CNAME 记录、缺权限时指出具体权限、规则表达式、授权模式只放行一个 IP 且到期收回、
  异常 IP 不进入规则、规则排第一且保留用户已有规则、ChatGPT 地址段进入列表、CIDR 规范化、cloudflared 解压、令牌不上命令行。

## 1.4.2 — 2026-12-08
### 修复
- **在 Claude 桌面端或 PPT 加载项里重新连接时，登录页只显示「401 Unauthorized」，无法登录。**
  第一道凭证是浏览器自带的用户名/密码框（ngrok basic-auth），而桌面端和 Office 加载项用内嵌网页窗口打开登录页，
  这种窗口不会弹出这个框。现在授权模式开启期间，**只对被放行的那个 IP** 跳过这一道：
  这时白名单只额外放行了这一个 IP，登录页仍然要求管理员密码。其他所有来源、以及授权模式结束后的这个 IP，照旧需要两道凭证。
- 授权模式的 IP 写进 ngrok 规则前再校验一次，格式不对的值不会进入规则。

### 测试
- `tests/test_auth_mode_login.py`：只有授权模式的 IP 跳过 basic-auth；模式外或过期后所有人都要 basic-auth；白名单与凭证不变；异常 IP 不会写进规则。

## 1.4.1 — 2026-12-08
### 修复
- **Zotero 没开时连接器整个不可用，且不会自行恢复**（所有工具报 `WinError 10061 目标计算机积极拒绝`）。两个原因：
  - 登录时「顺带启动 Zotero」从未生效：判断 Zotero 是否在运行用的是「进程名以 zotero 开头」，
    ZoteroMCP 自己的 `ZoteroMCP.exe` 也符合，于是每次都以为 Zotero 已开着。现在只认 `zotero.exe` / `zotero`。
  - Zotero 中途被关掉后，看门狗只等待不处理。现在会自动重新启动 Zotero（后台启动，最多每 10 分钟一次），并在控制面板的事件记录里写一条。

- **Mac 版所有 HTTPS 请求报 `CERTIFICATE_VERIFY_FAILED: unable to get local issuer certificate`**（下载 ngrok、设置 IP 白名单、授权模式查询公网 IP 都失败）。
  Mac 打包版里的 Python 不读取 macOS 钥匙串，自带的默认证书文件在用户电脑上也不存在。现在启动时改用随程序打包的 certifi 证书，
  并传给服务器子进程。Windows 版使用系统证书库，不受影响；用户自己设置了 `SSL_CERT_FILE` 时保持不变。

- **授权模式报「无法获取本机公网 IP」后无路可走。** 查询公网 IP 的服务从 2 个增加到 5 个，HTTPS 全部失败时再用一个普通 HTTP 服务兜底；
  失败时报错里写明真实原因并记入日志；仍然查不到时，面板让你手动填入公网 IP（只接受单个公网 IPv4，内网地址会被拒绝）。

### 测试
- `tests/test_public_ip.py`：HTTPS 失败时用 HTTP 兜底；全部失败时报出真实原因；拒绝非 IP 的返回内容；手动填写只接受公网 IPv4，且不再自动查询。
- `tests/test_tls.py`：没有系统证书时改用 certifi，且证书能被正常加载；保留用户自己的 `SSL_CERT_FILE`；Windows 不改动。
- `tests/test_zotero_launch.py`：ZoteroMCP 进程不再被误认为 Zotero；只有连接器在运行时会启动 Zotero；看门狗重启 Zotero 的频率限制。

## 1.4.0 — 2026-11-16
### 新增
- **本机 stdio 模式** `ZoteroMCP.exe serve-stdio`，供 DeepSeek Harness 等本机 AI 客户端使用。工具与隧道服务器相同
  （共用同一个 `add_tools`）：zotero-mcp-lite 的工具 + PDF 高亮 + 查找 PDF + 实时批注 + AI4Paper 代理。
  不经过网络，不需要 OAuth；桥接 Token 与 AI4Paper 设置从本软件配置读取。
- 窗口版（无控制台）程序在 stdio 模式下会接回父进程传入的标准输入/输出管道，日志写到 stderr 或 `logs/stdio.log`。
- 控制面板新增「本机 AI 客户端」卡片：按安装路径生成 DeepSeek Harness 插件 patch 和通用 `mcpServers` JSON，可一键复制。

## 1.3.0 — 2026-11-16
### 新增
- **允许 ChatGPT 访问**（控制面板 →「其他 AI 平台」，默认关闭）。开启后从 OpenAI 官方发布的
  `chatgpt-connectors.json` 下载 ChatGPT 连接器出站 IP 段并加入 ngrok 白名单；启动时及每天检查更新，
  只有列表变化才重载隧道；下载失败保留上次的列表，明显异常（少于 10 段）的列表不会被采用。
- 状态行「白名单」显示 `Anthropic + ChatGPT（N 段）`。
- 白名单改为一条 `inCidrRanges(conn.client_ip, [...])` 拒绝规则，不再用 ngrok 的 `restrict-ips` 动作：
  后者最多 10 条（ERR_NGROK_2218），实测放入 ChatGPT 的 290 段时隧道无法启动。新规则已在真实隧道上验证：
  ngrok 接受 290 段；不在列表内的 IP 返回 403；在列表内的 IP 正常到达服务器（OAuth 返回 401）。
- DeepSeek Harness 在本机运行、不经过隧道，因此不在白名单中；面板与 README 中加以说明。

## 1.2.2 — 2026-11-15
### 修复
- **Claude for PowerPoint 加载项调用工具时报 `HTTP 400: Missing session ID`**，重连也无效。
  原因：MCP 服务器默认是「有状态」模式，要求每个请求都带初始化时下发的 `Mcp-Session-Id`；
  PowerPoint 加载项不带这个头（claude.ai 网页端会带，所以网页端一直正常），每次调用都被拒绝。
  服务器每次重启后旧的会话 ID 也会全部失效。现在改为**无状态 HTTP**（`stateless_http=True`），
  每个请求独立处理，不再需要会话 ID。所有工具本来就不保存会话状态，没有功能损失；OAuth 认证不受影响。
- 健康检查同步修正：无状态模式下 `GET /mcp` 返回 405（在认证之前），旧的「GET 返回 401 才算在线」会把正常的服务器判定为离线，
  导致看门狗反复重启。现在改为用 POST 探测（返回 401 = 在线且认证开启）。
- 锁定 `fastmcp==4.2.0`、`mcp==2.3.0`。zotero-mcp-lite 没有限定这两个依赖的版本，每次打包都会装最新版，默认行为可能随之改变。

### 测试
- `tests/test_stateless.py`：复现有状态模式下的 400 错误；验证不带会话 ID 的 `tools/call` 返回 200；
  验证正式启动方式下 OAuth 仍然拦截未认证请求、健康检查判断正确。

## 1.2.1 — 2026-11-03
### 修复
- **批注读取改走 Zotero 本地 API**（`zotero_search_annotations`，以及 `zotero_get_item_children` 的批注部分）。
  zotero-mcp-lite 直接读 `zotero.sqlite`：它不读 Zotero 设置中的数据目录（如 `D:\Zotero`），可能读到 `~/Zotero` 下的旧副本；
  即使路径正确，Zotero 运行时也无法以只读方式打开数据库，最新的批注还在 WAL 中读不到。现在批注总是来自正在运行的文库，输出格式不变。
- 已知限制：搜索非常常见的词时（数百条匹配）可能需要数秒，因为 Zotero 的批注搜索会连同 PDF 全文一起匹配，需要逐页筛选。

## 1.2.0 — 2026-11-03
### 新增
- **PDF 原文高亮**：MCP 工具 `zotero_highlight_quote(item_key, quote, comment="", color="#ffd400")`。
  用 PyMuPDF 在 PDF 中定位原句（先精确匹配，再做空白 / 连字符 / 跨行跨页规范化匹配），
  换算为 PDF 坐标后写入 Zotero 高亮批注；返回页码、匹配方式、批注 key。找不到时只返回最接近的候选句，不写入。
- **查找可用 PDF**：MCP 工具 `zotero_find_pdf(item_key)`，调用 Zotero 的「查找可用 PDF」。
- **Zotero 桥接插件** `zotero-plugin/`（Zotero 7，无界面）：在 Zotero 本机服务器上注册
  `GET /zmc/ping`、`POST /zmc/annotate`、`POST /zmc/find-pdf`，每个请求校验 `X-ZMC-Token`。
  Releases 附带 `ZoteroMCP-Bridge-x.y.z.xpi` 与自动更新用的 `updates.json`。
- 配置新增 `zmc_bridge_token`（自动生成；旧版本升级后首次启动时生成）。
- 控制面板：「Zotero 桥接插件」状态行（已连接 / 未安装 / Token 不匹配 / Zotero 未运行）、安装步骤、Token 复制按钮。
- `skills/ppt-evidence-to-zotero`：PPT 论点 → 文献原句 → 高亮 + 子笔记的工作流。

### 修复
- 测试在 Windows 上会读写真实的 `%APPDATA%\ZoteroMCP` 配置和 OAuth 数据库（platformdirs 在 Windows 上不读环境变量）。
  现在所有测试通过 `tests/conftest.py` 强制隔离，路径越界时直接失败。

## 1.1.0 — 2026-11-02
### 新增
- AI4Paper 代理：把 AI4Paper 的本机 MCP（`127.0.0.1:23119/ai4paper/mcp`）以 `ai4paper_` 前缀挂载进同一个受 OAuth 保护的连接器。
- 工具白名单（默认读取 + 导入/整理），Token 本地保存，认证方式自动探测；控制面板新增 AI4Paper 卡片。
- AI4Paper 离线时 zotero-mcp-lite 原有工具不受影响。

## 1.0.0 — 2026-10-29
### 首个版本
- 打包 zotero-mcp-lite 0.2.0（内置 OAuth 2.1）+ ngrok 管理程序，提供 Windows 安装包与 Apple Silicon dmg。
- 首次设置向导、启动 / 停止、自检与自动重启、托盘 / 菜单栏图标、本地控制面板。
- ngrok IP 白名单（仅 Anthropic）+ Basic Auth + 管理员密码；授权模式临时放行本机 IP。
- 开机自启、加密导出 / 导入配置包、从旧版脚本迁移。
- GitHub Actions：推送到 main 自动构建并按版本号发布 Release。
