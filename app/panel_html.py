PAGE = r"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Zotero MCP</title>
<style>
:root{--bg:#f6f6f4;--card:#fff;--fg:#1d1d1f;--muted:#6e6e73;--line:#e3e3e0;--brand:#cc2936;--ok:#2ea043;--warn:#e6a21e;--bad:#da3633;--idle:#8c8c8c;--btn:#f0f0ee;--link:#0a5bc4}
@media (prefers-color-scheme:dark){:root{--bg:#1c1c1e;--card:#262628;--fg:#ececec;--muted:#9a9a9f;--line:#3a3a3c;--btn:#333336;--link:#6cb2ff}}
*{box-sizing:border-box}a{color:var(--link)}body{margin:0;background:var(--bg);color:var(--fg);font:14px/1.5 -apple-system,"Segoe UI","Microsoft YaHei UI","PingFang SC",sans-serif}
.wrap{max-width:760px;margin:0 auto;padding:24px 16px 48px}
header{display:flex;align-items:center;gap:12px;margin-bottom:16px}
.logo{width:40px;height:40px;border-radius:10px;background:var(--brand);color:#fff;font-weight:700;font-size:24px;display:grid;place-items:center;position:relative}
.logo i{position:absolute;right:-4px;bottom:-4px;width:16px;height:16px;border-radius:50%;border:3px solid var(--bg);background:var(--idle)}
h1{font-size:20px;margin:0}.sub{color:var(--muted);font-size:13px}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:16px;margin-bottom:12px}
.card h2{font-size:13px;color:var(--muted);font-weight:600;margin:0 0 10px;text-transform:none}
.rows div{display:flex;justify-content:space-between;padding:6px 0;border-bottom:1px solid var(--line)}.rows div:last-child{border:0}
.dot{display:inline-block;width:9px;height:9px;border-radius:50%;margin-right:8px;background:var(--idle)}
.v{color:var(--muted)}
.url{display:flex;gap:8px}.url input{flex:1;min-width:0;font:12.5px ui-monospace,Consolas,monospace;padding:8px;border:1px solid var(--line);border-radius:8px;background:var(--bg);color:var(--fg)}
button{font:inherit;padding:8px 14px;border-radius:8px;border:1px solid var(--line);background:var(--btn);color:var(--fg);cursor:pointer}
button.primary{background:var(--brand);border-color:var(--brand);color:#fff}button:disabled{opacity:.5;cursor:default}
.btns{display:flex;flex-wrap:wrap;gap:8px}
table{width:100%;border-collapse:collapse;font:12px ui-monospace,Consolas,monospace}td{padding:4px 6px;border-bottom:1px solid var(--line);white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:260px}
.events{font:12px ui-monospace,Consolas,monospace;color:var(--muted);white-space:pre-wrap;max-height:140px;overflow:auto}
label{display:block;margin:10px 0 4px;font-weight:600}label small{font-weight:400;color:var(--muted)}
input[type=text],input[type=password]{width:100%;padding:9px;border:1px solid var(--line);border-radius:8px;background:var(--bg);color:var(--fg);font:inherit}
.note{font-size:12.5px;color:var(--muted);margin-top:8px}.hide{display:none}
.banner{padding:10px 12px;border-radius:8px;background:color-mix(in srgb,var(--warn) 18%,transparent);margin-bottom:12px}
.cred{font:12.5px ui-monospace,Consolas,monospace;display:grid;grid-template-columns:auto 1fr auto;gap:6px 10px;align-items:center}
details summary{cursor:pointer;color:var(--muted)}
</style></head><body><div class="wrap">
<header><div class="logo">Z<i id="logoDot"></i></div><div><h1>Zotero MCP</h1><div class="sub" id="summary">检查中…</div></div></header>

<div id="setup" class="card hide">
  <h2>首次设置</h2>
  <label>ngrok Authtoken <small>dashboard.ngrok.com → Your Authtoken</small></label>
  <input type="password" id="tok" autocomplete="off">
  <label>固定域名 <small>dashboard.ngrok.com → Domains，例如 xxx.ngrok-free.dev</small></label>
  <input type="text" id="dom" placeholder="xxxx.ngrok-free.dev">
  <div class="btns" style="margin-top:12px"><button class="primary" id="btnSetup">保存并启动</button></div>
  <details style="margin-top:12px"><summary>改用 Cloudflare 隧道（自己的域名，没有 ngrok 提示页）</summary>
    <div class="note">需要一个已添加到 Cloudflare（免费套餐）的域名。程序会自动创建隧道、DNS 记录、IP 白名单和防火墙规则；登录页平时完全关闭，只在授权模式下对你的 IP 开放。</div>
    <label>主机名 <small>你在 Cloudflare 上的域名下的一个子域名，例如 zotero.example.com</small></label>
    <input type="text" id="cfHost0" placeholder="zotero.example.com">
    <label>Cloudflare API 令牌 <small>权限：Cloudflare Tunnel、Account Filter Lists、DNS、Zone WAF（均为 Edit）</small></label>
    <input type="password" id="cfTok0" autocomplete="off" placeholder="">
    <div class="btns" style="margin-top:8px"><button class="primary" id="btnCf0">配置 Cloudflare 并启动</button></div>
  </details>
  <details style="margin-top:8px"><summary>从旧版脚本迁移（E:\zotero_mcp）</summary>
    <label>旧版文件夹</label><input type="text" id="legacy" value="E:\zotero_mcp">
    <div class="note">会读取旧的管理员密码和第一道用户名密码，沿用后 claude.ai 连接器无需改 URL。迁移前请先停止旧版（运行 stop.ps1 和 remove-autostart.cmd）。</div>
    <div class="btns" style="margin-top:8px"><button id="btnLegacy">读取旧版配置</button></div>
  </details>
  <details style="margin-top:8px"><summary>从配置包导入（换电脑）</summary>
    <label>配置包 (.zmcp)</label><input type="file" id="impFile" accept=".zmcp">
    <label>口令</label><input type="password" id="impPw">
    <div class="btns" style="margin-top:8px"><button id="btnImport">导入并启动</button></div>
  </details>
</div>

<div id="main" class="hide">
  <div class="card"><h2>状态</h2><div class="rows">
    <div><span><span class="dot" id="d_zotero"></span>Zotero 本地 API</span><span class="v" id="v_zotero">…</span></div>
    <div><span><span class="dot" id="d_server"></span>MCP 服务器（仅本机）</span><span class="v" id="v_server">…</span></div>
    <div><span><span class="dot" id="d_tunnel"></span><span id="tunnelLabel">隧道</span></span><span class="v" id="v_tunnel">…</span></div>
    <div><span><span class="dot" id="d_auth"></span>白名单</span><span class="v" id="v_auth">…</span></div>
    <div><span><span class="dot" id="d_ai4"></span>AI4Paper 代理</span><span class="v" id="v_ai4">…</span></div>
    <div><span><span class="dot" id="d_bridge"></span>Zotero 桥接插件</span><span class="v" id="v_bridge">…</span></div>
  </div></div>

  <div class="card"><h2>连接器 URL（claude.ai → 设置 → 连接器 → 添加自定义连接器）</h2>
    <div class="url"><input id="url" readonly><button id="btnCopy">复制</button></div></div>

  <div class="card"><h2>操作</h2><div class="btns">
    <button class="primary" id="btnStart">启动 / 重启</button><button id="btnStop">停止</button>
    <button id="btnAuth">进入授权模式 15 分钟</button><button id="btnAuthEnd" class="hide">结束授权模式</button>
  </div><div class="note">授权模式：临时放行本机公网 IP，用于在 claude.ai 首次连接或重新授权；到时自动恢复，只留 Anthropic 的 IP。</div></div>

  <div class="card"><h2>隧道</h2>
    <div class="note" style="margin-top:0" id="tunnelNow"></div>
    <details style="margin-top:8px"><summary>Cloudflare 隧道设置（没有 ngrok 提示页）</summary>
    <div class="note">切换后连接器 URL 会变成你的域名，需要在 claude.ai 里用新地址重新添加一次连接器。登录页平时完全关闭，只在授权模式下对你的 IP 开放，所以不再需要第一道凭证。</div>
    <label>主机名 <small>你在 Cloudflare 上的域名下的一个子域名，例如 zotero.example.com</small></label>
    <input type="text" id="cfHost" placeholder="zotero.example.com">
    <label>Cloudflare API 令牌 <small>权限：Cloudflare Tunnel、Account Filter Lists、DNS、Zone WAF（均为 Edit）</small></label>
    <input type="password" id="cfTok" autocomplete="off" placeholder="已保存时可留空">
    <div class="btns" style="margin-top:8px"><button class="primary" id="btnCf">配置 / 修复 Cloudflare</button></div>
    <div class="btns" style="margin-top:8px"><button id="btnUseNgrok" class="hide">切回 ngrok</button></div>
    </details>
  </div>

  <div class="card"><h2>其他 AI 平台</h2>
    <label><input type="checkbox" id="oaOn"> 允许 ChatGPT 访问（自定义连接器 / 开发者模式）</label>
    <div class="note" id="oaMsg"></div>
    <div class="note">白名单只放行 OpenAI 官方发布的服务器 IP（<a href="https://developers.openai.com/api/docs/guides/ip-addresses" target="_blank" rel="noopener">chatgpt-connectors.json</a>），每天自动更新；能否使用仍由同一套 OAuth 与两道密码决定。
      在 ChatGPT 中添加连接器时 URL 与上面相同；首次授权前先点「进入授权模式」。</div>
    <div class="note">DeepSeek Harness 等本机客户端不经过隧道，见下方「本机 AI 客户端」。</div>
  </div>

  <div class="card"><h2>本机 AI 客户端（DeepSeek Harness 等）</h2>
    <div class="note" style="margin-top:0">本机客户端直接启动 ZoteroMCP 的 stdio 模式，工具与 claude.ai 相同（含 PDF 高亮、查找 PDF、实时批注、AI4Paper）。
      不经过网络，不需要 OAuth 或白名单；桥接 Token 等从本软件的配置读取，无需复制。</div>
    <details style="margin-top:10px"><summary>DeepSeek Harness：插件 patch（cordis.patch.yml）</summary>
      <pre id="dsYml" style="font:12px ui-monospace,Consolas,monospace;white-space:pre-wrap;margin:8px 0"></pre>
      <div class="btns"><button id="btnDsCopy">复制</button></div></details>
    <details style="margin-top:8px"><summary>其他客户端（Claude Desktop、Cursor 等 JSON 配置）</summary>
      <pre id="mcpJson" style="font:12px ui-monospace,Consolas,monospace;white-space:pre-wrap;margin:8px 0"></pre>
      <div class="btns"><button id="btnJsonCopy">复制</button></div></details>
  </div>

  <div class="card"><h2>AI4Paper（通过同一个连接器调用）</h2>
    <label><input type="checkbox" id="ai4On"> 启用：工具以 <code>ai4paper_</code> 前缀出现在 claude.ai / PPT / 手机</label>
    <label>AI4Paper MCP Token <small>Zotero → 设置 → AI4Paper → 工具与连接 → 外部 AI 工具连接（需开启「启用认证」）</small></label>
    <div class="url"><input type="password" id="ai4Tok" placeholder="a4p-mcp-…（已保存时可留空）"><button id="btnAi4Test">测试连接</button></div>
    <div class="note" id="ai4Msg"></div>
    <details style="margin-top:10px"><summary>开放哪些工具（默认：读取 + 导入/整理）</summary>
      <div id="ai4Tools" style="columns:2;font:12px ui-monospace,Consolas,monospace;margin-top:8px"></div>
      <div class="note">红色 = 批量/破坏性操作，建议保持关闭。写入类工具请在 claude.ai 连接器里设为「需要批准」。</div>
    </details>
    <div class="btns" style="margin-top:10px"><button class="primary" id="btnAi4Save">保存并重启服务</button></div>
  </div>

  <div class="card"><h2>Zotero 桥接插件（PDF 高亮 · 查找 PDF）</h2>
    <div class="note" style="margin-top:0">提供 <code>zotero_highlight_quote</code> 与 <code>zotero_find_pdf</code>。Zotero 本地 API 只读，写批注须由 Zotero 内的插件完成；插件只在本机 127.0.0.1 响应，且每个请求都校验下面的 Token。</div>
    <ol style="margin:8px 0 0;padding-left:20px;font-size:13px">
      <li>从 <a id="xpiLink" target="_blank" rel="noopener">Releases</a> 下载 <code>ZoteroMCP-Bridge-__VERSION__.xpi</code>。</li>
      <li>Zotero → 工具 → 插件 → 齿轮 →「从文件安装附加组件…」，选择该 .xpi。</li>
      <li>Zotero → 设置 → 高级 →「设置编辑器」，搜索 <code>extensions.zmc-bridge.token</code>，双击后粘贴下面的 Token。</li>
      <li>回到本面板，状态行显示「已连接」即可；claude.ai 中把这两个工具设为「需要批准」。</li>
    </ol>
    <label>桥接 Token</label>
    <div class="url"><input type="password" id="brTok" readonly><button id="btnBrShow">显示</button><button id="btnBrCopy">复制</button></div>
    <div class="note" id="brMsg"></div>
  </div>

  <div class="card"><h2>最近请求</h2><table id="reqs"></table></div>
  <div class="card"><h2>事件</h2><div class="events" id="events"></div></div>

  <div class="card"><h2>设置</h2>
    <label><input type="checkbox" id="auto"> 开机自动启动（同时会打开 Zotero）</label>
    <details id="credDetails" style="margin-top:10px"><summary>查看登录凭证（授权时使用）</summary><div class="cred" id="cred" style="margin-top:8px"></div></details>
    <details style="margin-top:10px"><summary>导出配置包（换电脑用）</summary>
      <label>设置口令 <small>至少 8 位，导入时需要</small></label><input type="password" id="expPw">
      <div class="btns" style="margin-top:8px"><button id="btnExport">导出 .zmcp</button></div>
      <div class="note">配置包包含 ngrok 令牌、所有密码和 claude.ai 授权记录，已用口令加密。新电脑导入后无需重新授权。</div></details>
    <div class="btns" style="margin-top:12px"><button id="btnLogs">打开日志文件夹</button><button id="btnNgrok">更新 ngrok</button></div>
    <div class="note" id="ver"></div>
  </div>
</div>
</div>
<script>
const T="__TOKEN__";const H={"X-Token":T,"Content-Type":"application/json"};
const $=id=>document.getElementById(id);
const C={ok:"var(--ok)",warn:"var(--warn)",bad:"var(--bad)",idle:"var(--idle)"};
async function api(p,b){const r=await fetch(p,{method:b===undefined?"GET":"POST",headers:H,body:b===undefined?undefined:JSON.stringify(b)});const j=await r.json().catch(()=>({}));if(!r.ok)throw new Error(j.error||r.status);return j}
function row(k,lv,txt){$("d_"+k).style.background=C[lv];$("v_"+k).textContent=txt}
let authOn=false;
async function refresh(){try{const s=await api("/api/status");
 $("setup").classList.toggle("hide",s.configured);$("main").classList.toggle("hide",!s.configured);
 $("logoDot").style.background=C[s.level];
 $("summary").textContent=!s.configured?"尚未设置":s.paused?"已停止（自动守护已暂停）":s.level=="ok"?"在线：claude.ai / 手机 / Office 均可访问":s.zotero!=200?"等待 Zotero 启动…":"部分异常，可点「启动 / 重启」";
 row("zotero",s.zotero==200?"ok":"bad",s.zotero==200?"正常":s.zotero==0?"未运行":"HTTP "+s.zotero);
 row("server",s.server?"ok":"bad",s.server?"运行中，要求认证":"未运行");
 row("tunnel",s.tunnel?"ok":"bad",s.tunnel?"在线":"未连接");
 authOn=s.auth_mode_left>0;
 row("auth",authOn?"warn":"ok",authOn?`授权模式：放行 ${s.auth_mode_ip}，剩 ${Math.ceil(s.auth_mode_left/60)} 分钟`:
  (s.openai&&s.openai.enabled?`Anthropic + ChatGPT（${s.openai.count} 段）`:"仅 Anthropic"));
 if(s.openai&&document.activeElement!==$("oaOn")){$("oaOn").checked=s.openai.enabled;
  $("oaMsg").textContent=s.openai.enabled?`已放行 ChatGPT：${s.openai.count} 个 IP 段，OpenAI 发布于 ${s.openai.list_time}，每天自动检查更新。`:"未开启：ChatGPT 的请求会被白名单拦截。"}
 const cf=s.tunnel_kind=="cloudflare";$("tunnelLabel").textContent=cf?"Cloudflare 隧道":"ngrok 隧道";
 $("tunnelNow").textContent=cf?("当前：Cloudflare 隧道（"+s.cf_hostname+"）"):"当前：ngrok 隧道";
 $("btnUseNgrok").classList.toggle("hide",!cf);if(cf&&!$("cfHost").value)$("cfHost").value=s.cf_hostname||"";
 $("btnAuth").classList.toggle("hide",authOn);$("btnAuthEnd").classList.toggle("hide",!authOn);
 if(document.activeElement!==$("url"))$("url").value=s.url;
 $("reqs").innerHTML=(s.requests.length?s.requests:[{time:"",method:"",path:"（暂无）",status:"",from:""}]).map(q=>`<tr><td>${q.time}</td><td>${q.method}</td><td>${q.path}</td><td>${q.status}</td><td>${q.from}</td></tr>`).join("");
 $("events").textContent=s.events.join("\n")||"（暂无）";
 row("ai4",!s.ai4paper_enabled?"idle":s.ai4paper_reachable?"ok":"warn",!s.ai4paper_enabled?"未启用":s.ai4paper_reachable?`已启用，开放 ${s.ai4paper_tool_count} 个工具`:"已启用，但 AI4Paper 未响应（Zotero 未开？）");
 const b=s.bridge||{},bv=b.version&&b.version!=="__VERSION__";
 row("bridge",b.state=="ok"?(bv?"warn":"ok"):b.state=="offline"?"idle":b.state=="forbidden"?"bad":"warn",
  b.state=="ok"?(bv?`已连接 v${b.version}，建议更新到 __VERSION__`:`已连接 v${b.version}`):b.state=="offline"?"Zotero 未运行":
  b.state=="missing"?"未安装（见下方「Zotero 桥接插件」）":b.state=="forbidden"?"Token 不匹配：请重新粘贴":b.state=="no-token"?"未生成 Token（点「启动 / 重启」）":(b.message||"异常"));
 $("auto").checked=s.autostart;$("ver").textContent="版本 __VERSION__ · "+(s.ngrok_version||"ngrok 未安装");
}catch(e){$("summary").textContent="面板连接中断："+e.message}}
async function act(btn,fn){btn.disabled=true;try{await fn()}catch(e){alert(e.message)}finally{btn.disabled=false;refresh()}}
async function cfSetup(host,tok){const r=await api("/api/setup-cloudflare",{hostname:host.trim(),api_token:tok.trim()});
  alert("Cloudflare 已配置。\n新的连接器 URL："+r.url+"\n\n请在 claude.ai → 设置 → 连接器 中用这个新地址重新添加连接器。授权模式会自动开启 30 分钟。")}
$("btnCf0").onclick=e=>act(e.target,()=>cfSetup($("cfHost0").value,$("cfTok0").value));
$("btnCf").onclick=e=>act(e.target,()=>cfSetup($("cfHost").value,$("cfTok").value));
$("btnUseNgrok").onclick=e=>act(e.target,async()=>{const r=await api("/api/use-ngrok",{});alert("已切回 ngrok。连接器 URL："+r.url)});
$("btnSetup").onclick=e=>act(e.target,()=>api("/api/setup",{ngrok_authtoken:$("tok").value,domain:$("dom").value}));
$("btnLegacy").onclick=e=>act(e.target,async()=>{const r=await api("/api/import-legacy",{folder:$("legacy").value});if(r.domain&&!$("dom").value)$("dom").value=r.domain;alert(`已读取：域名 ${r.domain||"无"}；管理员密码 ${r.found_password?"有":"无"}；第一道凭证 ${r.found_basic?"有":"无"}。\n请填写 ngrok Authtoken 后点「保存并启动」。`)});
$("btnImport").onclick=e=>act(e.target,async()=>{const f=$("impFile").files[0];if(!f)throw new Error("请选择配置包");const r=await fetch("/api/import",{method:"POST",headers:{"X-Token":T,"X-Passphrase":$("impPw").value},body:await f.arrayBuffer()});if(!r.ok)throw new Error((await r.json()).error)});
$("btnStart").onclick=e=>act(e.target,()=>api("/api/start",{}));
$("btnStop").onclick=e=>act(e.target,()=>api("/api/stop",{}));
$("btnAuth").onclick=e=>act(e.target,async()=>{try{await api("/api/auth-mode",{minutes:15})}catch(err){
  // Lookup failed: let the user type the address (shown at https://api.ipify.org in any browser).
  const ip=prompt(err.message+"\n\n请在浏览器打开 https://api.ipify.org ，把显示的公网 IP 填在下面：");
  if(!ip)return;
  await api("/api/auth-mode",{minutes:15,ip:ip.trim()});
}});
$("btnAuthEnd").onclick=e=>act(e.target,()=>api("/api/auth-mode-end",{}));
$("btnCopy").onclick=()=>{navigator.clipboard.writeText($("url").value);$("btnCopy").textContent="已复制";setTimeout(()=>$("btnCopy").textContent="复制",1500)};
$("auto").onchange=e=>api("/api/autostart",{enabled:e.target.checked}).then(refresh);
$("btnLogs").onclick=()=>api("/api/open-logs",{});
$("btnNgrok").onclick=e=>act(e.target,async()=>{const r=await api("/api/ngrok-update",{});alert(r.output||"完成")});
$("btnExport").onclick=e=>act(e.target,async()=>{const r=await fetch("/api/export",{method:"POST",headers:H,body:JSON.stringify({passphrase:$("expPw").value})});if(!r.ok)throw new Error((await r.json()).error);const b=await r.blob();const a=document.createElement("a");a.href=URL.createObjectURL(b);a.download="zotero-mcp-backup.zmcp";a.click()});
document.querySelector("details summary").parentElement;
$("credDetails").addEventListener("toggle",async ev=>{if(!ev.target.open)return;const c=await api("/api/credentials");
 const items=(c.basic_user?[["第一道 用户名",c.basic_user],["第一道 密码",c.basic_password]]:[]).concat([["管理员密码",c.admin_password]]);
 $("cred").innerHTML="";items.forEach(([k,v])=>{const a=document.createElement("span");a.textContent=k;const b=document.createElement("code");b.textContent=v;const btn=document.createElement("button");btn.textContent="复制";btn.onclick=()=>navigator.clipboard.writeText(v);$("cred").append(a,b,btn)})});
let ai4={};
function renderAi4(names){const sel=new Set(ai4.selected),w=new Set(ai4.write),r=new Set(ai4.risky);
 $("ai4Tools").innerHTML="";names.forEach(n=>{const l=document.createElement("label");l.style.cssText="display:block;margin:2px 0;font-weight:400;"+(r.has(n)?"color:var(--bad)":"");
  const c=document.createElement("input");c.type="checkbox";c.value=n;c.checked=sel.has(n);l.append(c," "+n.replace(/^zotero_/,"")+(w.has(n)?" ✎":""));$("ai4Tools").append(l)})}
async function loadAi4(){ai4=await api("/api/ai4paper");$("ai4On").checked=ai4.enabled;renderAi4(ai4.known);
 $("ai4Msg").textContent=ai4.has_token?`Token 已保存（认证方式：${ai4.scheme||"未测试"}）`:"尚未填写 Token"}
$("btnAi4Test").onclick=e=>act(e.target,async()=>{$("ai4Msg").textContent="连接中…";const r=await api("/api/ai4paper-test",{token:$("ai4Tok").value});
 if(!r.ok){$("ai4Msg").textContent="连接失败："+r.error;return}
 $("ai4Tok").value="";ai4.has_token=true;ai4.scheme=r.scheme;const all=[...new Set([...ai4.known,...r.tools])].sort();ai4.known=all;
 const cur=new Set([...document.querySelectorAll("#ai4Tools input:checked")].map(c=>c.value));ai4.selected=[...cur];renderAi4(all);
 $("ai4Msg").textContent=`连接成功：AI4Paper 提供 ${r.tools.length} 个工具（认证方式：${r.scheme}）。勾选后点「保存并重启服务」。`});
$("btnAi4Save").onclick=e=>act(e.target,async()=>{const tools=[...document.querySelectorAll("#ai4Tools input:checked")].map(c=>c.value);
 await api("/api/ai4paper-save",{enabled:$("ai4On").checked,tools});$("ai4Msg").textContent="已保存，服务正在重启（约 20 秒）。claude.ai 里重新打开对话即可看到新工具。"});
async function loadBridge(){const r=await api("/api/bridge");$("brTok").value=r.token||"";$("xpiLink").href=r.xpi;
 $("brMsg").textContent=r.token?"":"尚未生成，点「启动 / 重启」后刷新本页"}
$("btnBrShow").onclick=()=>{const i=$("brTok");i.type=i.type=="password"?"text":"password";$("btnBrShow").textContent=i.type=="password"?"显示":"隐藏"};
$("btnBrCopy").onclick=()=>{navigator.clipboard.writeText($("brTok").value);$("btnBrCopy").textContent="已复制";setTimeout(()=>$("btnBrCopy").textContent="复制",1500)};
$("oaOn").onchange=e=>act(e.target,async()=>{$("oaMsg").textContent="正在下载 ChatGPT IP 列表并重载隧道…";
 const r=await api("/api/providers",{openai:e.target.checked});e.target.checked=r.openai.enabled});
api("/api/local-client").then(r=>{$("dsYml").textContent=r.deepseek_yml;$("mcpJson").textContent=r.json}).catch(()=>{});
function copyBtn(b,src){b.onclick=()=>{navigator.clipboard.writeText($(src).textContent);b.textContent="已复制";setTimeout(()=>b.textContent="复制",1500)}}
copyBtn($("btnDsCopy"),"dsYml");copyBtn($("btnJsonCopy"),"mcpJson");
refresh();setInterval(refresh,5000);loadAi4().catch(()=>{});loadBridge().catch(()=>{});
</script></body></html>"""
