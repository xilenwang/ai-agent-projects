"""零依赖可视化看板：标准库 HTTP 服务 + 前端轮询，无需 FastAPI/uvicorn。"""
from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread


_HTML = """<!doctype html>
<html lang="zh">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>多智能体协作 · 人机控制台</title>
<style>
  body{font-family:-apple-system,"Segoe UI","Microsoft YaHei",sans-serif;margin:0;background:#0f1115;color:#e6e6e6}
  header{padding:14px 20px;background:#171a21;border-bottom:1px solid #262a33}
  h1{font-size:16px;margin:0}
  .wrap{display:grid;grid-template-columns:1fr 1fr;gap:16px;padding:16px;max-width:1100px;margin:0 auto}
  .card{background:#171a21;border:1px solid #262a33;border-radius:10px;padding:14px}
  .card h2{font-size:13px;margin:0 0 10px;color:#9aa4b2;text-transform:uppercase;letter-spacing:.5px}
  .agent{display:flex;justify-content:space-between;padding:8px 10px;border-radius:6px;margin-bottom:6px;background:#1e222b}
  .status{font-size:12px;padding:2px 8px;border-radius:10px}
  .idle{background:#333;color:#aaa}.working{background:#123a1f;color:#4ade80}
  .done{background:#12324f;color:#60a5fa}.queued{background:#333;color:#ccc}
  .approval{background:#1e222b;border:1px solid #2f3540;border-radius:8px;padding:10px;margin-bottom:8px}
  .approval .q{font-weight:600;margin-bottom:6px}
  .approval .ctx{font-size:12px;color:#9aa4b2;margin-bottom:8px}
  button{border:0;border-radius:6px;padding:6px 12px;cursor:pointer;font-size:13px;margin-right:6px}
  .ok{background:#16a34a;color:#fff}.no{background:#dc2626;color:#fff}
  #log{height:320px;overflow:auto;font-size:12px;font-family:ui-monospace,Consolas,monospace;background:#0d0f13;border-radius:6px;padding:8px}
  #log div{padding:2px 0;border-bottom:1px solid #14171c}
  .level-warn{color:#fbbf24}.level-status{color:#60a5fa}.level-approval_pending{color:#f87171}
  .level-tool{color:#a78bfa}.level-redirect{color:#f472b6}
  form{display:flex;gap:8px;margin-top:10px;flex-wrap:wrap}
  input,select{background:#0d0f13;color:#e6e6e6;border:1px solid #2f3540;border-radius:6px;padding:7px}
  #injectText{flex:1;min-width:180px}
</style>
</head>
<body>
<header><h1>多智能体协作 · 人机控制台</h1></header>
<div class="wrap">
  <div class="card"><h2>智能体状态</h2><div id="agents"></div></div>
  <div class="card">
    <h2>待审批</h2><div id="approvals"></div>
    <h2>介入 / 改派</h2>
    <form onsubmit="return inject(event)">
      <select id="agentSel"></select>
      <select id="kindSel">
        <option value="message">介入消息</option>
        <option value="redirect">改派指令</option>
      </select>
      <input id="injectText" placeholder="输入给该智能体的内容">
      <button class="ok" type="submit">发送</button>
    </form>
  </div>
  <div class="card" style="grid-column:1 / -1"><h2>事件日志</h2><div id="log"></div></div>
</div>
<script>
async function poll(){
  try{
    const s = await (await fetch('/api/state')).json();
    renderAgents(s.agents); renderApprovals(s.approvals); renderLog(s.log); renderSelect(s.agents);
  }catch(e){}
}
function renderAgents(agents){
  document.getElementById('agents').innerHTML =
    Object.entries(agents).map(([n,st])=>
      `<div class="agent"><span>${n}</span><span class="status ${st}">${st}</span></div>`).join('')
    || '<div style="color:#666">无</div>';
}
function renderApprovals(list){
  document.getElementById('approvals').innerHTML =
    list.map(a=>`<div class="approval"><div class="q">${a.question}</div>
      <div class="ctx">来自 ${a.source}${a.context ? ' · '+a.context : ''}</div>
      <button class="ok" onclick="resolve('${a.id}',true)">批准</button>
      <button class="no" onclick="resolve('${a.id}',false)">拒绝</button></div>`).join('')
    || '<div style="color:#666">暂无</div>';
}
function renderLog(log){
  const el = document.getElementById('log');
  el.innerHTML = [...log].reverse().slice(0,120)
    .map(l=>`<div><span class="level-${l.level}">[${l.ts}] ${l.source}</span> ${l.message}</div>`).join('');
  el.scrollTop = 0;
}
function renderSelect(agents){
  document.getElementById('agentSel').innerHTML =
    Object.keys(agents).map(n=>`<option value="${n}">${n}</option>`).join('');
}
async function resolve(id, approve){
  await fetch('/api/approve',{method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({id,approve})});
}
async function inject(ev){
  ev.preventDefault();
  const agent = document.getElementById('agentSel').value;
  const text = document.getElementById('injectText').value;
  const kind = document.getElementById('kindSel').value;
  if(!text) return false;
  await fetch('/api/inject',{method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({agent,text,kind})});
  document.getElementById('injectText').value='';
  return false;
}
// 每秒轮询一次后端状态，实现看板的实时刷新
setInterval(poll,1000); poll();
</script>
</body>
</html>
"""


class DashboardServer:
    """零依赖 Web 看板：提供状态轮询、审批与介入/改派操作。"""

    def __init__(self, control, port: int = 8765):
        """保存控制面与监听端口。"""
        self.control = control
        self.port = port

    def start(self) -> None:
        """在后台线程启动 ThreadingHTTPServer，不阻塞调用线程。"""
        cp = self.control

        class Handler(BaseHTTPRequestHandler):
            """看板的 HTTP 请求处理器。"""

            def _send(self, code, body, ctype="application/json"):
                """发送固定的 JSON/HTML 响应。"""
                data = body if isinstance(body, bytes) else body.encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self):
                """GET /api/state 返回控制面快照，其余路径返回看板 HTML。"""
                if self.path == "/api/state":
                    self._send(200, json.dumps(cp.snapshot(), ensure_ascii=False))
                else:
                    self._send(200, _HTML, "text/html; charset=utf-8")

            def do_POST(self):
                """POST /api/approve 审批；POST /api/inject 注入人类消息或改派。"""
                length = int(self.headers.get("Content-Length", 0))
                try:
                    body = json.loads(self.rfile.read(length) or b"{}")
                except json.JSONDecodeError:
                    body = {}
                if self.path == "/api/approve":
                    ok = cp.resolve_approval(body.get("id", ""), bool(body.get("approve")))
                    self._send(200, json.dumps({"ok": ok}))
                elif self.path == "/api/inject":
                    cp.inject(body.get("agent", ""), body.get("text", ""), body.get("kind", "message"))
                    self._send(200, json.dumps({"ok": True}))
                else:
                    self._send(404, json.dumps({"error": "not found"}))

            def log_message(self, *args):
                """屏蔽默认访问日志输出。"""
                pass  # 静默访问日志

        self._httpd = ThreadingHTTPServer(("127.0.0.1", self.port), Handler)
        Thread(target=self._httpd.serve_forever, daemon=True).start()

    def stop(self) -> None:
        """停止 HTTP 服务。"""
        self._httpd.shutdown()
