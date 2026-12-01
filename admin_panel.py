#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
图形化后台（标准库 http.server，免第三方依赖）。

对接 wechat-ilink-muse-bridge 的运行状态与数据文件：
- 进程状态 / 主人 / 登录时间 / 当前模型
- 收发审计记录（send_audit.jsonl）
- 对话历史（llm_history.json）
- 运行日志（data/daemon.log）
- 修改模型 / BaseURL / 合并窗口 / 提示词，保存并重启桥、仅重启、清空历史

默认监听 127.0.0.1:8088；外网访问需在主机防火墙放行对应端口。
页面每小时自动刷新。
"""

import json
import os
import subprocess
import sys
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import urlparse, parse_qs

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
BRIDGE_DIR = os.path.join(BASE_DIR, "bridge")
DATA_DIR = os.environ.get("ILINK_DATA_DIR", os.path.join(BRIDGE_DIR, "data"))
ENV_FILE = os.path.join(BRIDGE_DIR, ".env.llm")

HOST = "127.0.0.1"
PORT = int(os.environ.get("ADMIN_PORT", "8088"))

# 桥守护进程命令（--llm 模式）
DAEMON_CMD = [sys.executable, os.path.join(BRIDGE_DIR, "daemon.py"), "--llm"]


# ---------- 读取运行数据 ----------

def _read_json(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, type(default)) else default
    except Exception:
        return default


def load_session():
    return _read_json(os.path.join(DATA_DIR, "session.json"), {})


def load_owner():
    return _read_json(os.path.join(DATA_DIR, "owner.json"), {})


def load_history():
    return _read_json(os.path.join(DATA_DIR, "llm_history.json"), {})


def load_audit(limit=80):
    path = os.path.join(DATA_DIR, "send_audit.jsonl")
    rows = []
    if os.path.exists(path):
        try:
            with open(path, encoding="utf-8") as f:
                lines = f.readlines()
            for line in lines[-limit:]:
                line = line.strip()
                if not line:
                    continue
                try:
                    rows.append(json.loads(line))
                except Exception:
                    continue
        except Exception:
            pass
    return rows


def load_log(limit=120):
    path = os.path.join(DATA_DIR, "daemon.log")
    if not os.path.exists(path):
        return "（暂无 daemon.log，桥进程尚未启动或日志未生成）"
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            lines = f.readlines()
        return "".join(lines[-limit:])
    except Exception as e:
        return f"日志读取失败：{e}"


def load_env():
    """读取 .env.llm 为字典；缺失时返回默认空配置。"""
    env = {
        "LLM_API_KEY": "",
        "LLM_BASE_URL": "https://api.siliconflow.cn/v1",
        "LLM_MODEL": "Qwen/Qwen2.5-7B-Instruct",
        "LLM_SYSTEM_PROMPT": "你是一个微信聊天助手，回复简短、口语化，用中文，像朋友发消息一样自然分段。",
        "MERGE_WINDOW": "1",
    }
    if os.path.exists(ENV_FILE):
        try:
            with open(ENV_FILE, encoding="utf-8") as f:
                for raw in f:
                    raw = raw.strip()
                    if not raw or raw.startswith("#") or "=" not in raw:
                        continue
                    k, v = raw.split("=", 1)
                    env[k.strip()] = v.strip().strip('"').strip("'")
        except Exception:
            pass
    return env


def save_env(env):
    os.makedirs(BRIDGE_DIR, exist_ok=True)
    keys = ["LLM_API_KEY", "LLM_BASE_URL", "LLM_MODEL", "LLM_SYSTEM_PROMPT", "MERGE_WINDOW"]
    with open(ENV_FILE, "w", encoding="utf-8") as f:
        for k in keys:
            v = env.get(k, "")
            f.write(f'{k}="{v}"\n')


def daemon_running():
    """检测 daemon.py --llm 进程是否在运行。"""
    try:
        out = subprocess.run(
            ["pgrep", "-af", "daemon.py"],
            capture_output=True, text=True, timeout=10,
        )
        return bool(out.stdout.strip())
    except Exception:
        return False


def restart_daemon():
    """用 setsid 脱离会话重启桥，避免 SSH 断开后进程被杀。"""
    stop_daemon()
    time.sleep(1)
    cmd = (
        f"setsid bash -c 'set -a; source {ENV_FILE}; set +a; "
        f"cd {BRIDGE_DIR} && {sys.executable} daemon.py --llm > data/daemon.log 2>&1' "
        f"< /dev/null &"
    )
    subprocess.run(cmd, shell=True, timeout=15)


def stop_daemon():
    try:
        subprocess.run(["pkill", "-f", "daemon.py"], timeout=10)
    except Exception:
        pass


def clear_history():
    path = os.path.join(DATA_DIR, "llm_history.json")
    try:
        if os.path.exists(path):
            os.remove(path)
        return True
    except Exception:
        return False


# ---------- 页面渲染 ----------

PAGE_HEAD = """<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="refresh" content="3600">
<title>微信 AI 分身 · 后台</title>
<style>
:root{--bg:#0f1115;--card:#171a21;--line:#2c313c;--txt:#f2f4f8;--sub:#9aa3b2;--blue:#4f8cff;--green:#34d399;--red:#f87171;}
*{box-sizing:border-box;margin:0;padding:0}
body{font-family:"Noto Sans SC",-apple-system,"PingFang SC",system-ui,sans-serif;background:var(--bg);color:var(--txt);line-height:1.7}
.wrap{max-width:860px;margin:0 auto;padding:28px 20px 60px}
h1{font-size:24px;margin-bottom:12px}
h2{font-size:17px;margin:24px 0 10px;color:var(--blue)}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:16px;margin:12px 0}
.row{display:flex;flex-wrap:wrap;gap:14px}
.kv{min-width:180px}
.kv b{color:var(--txt)} .kv span{color:var(--sub);font-size:14px}
label{display:block;color:var(--sub);font-size:13px;margin:10px 0 4px}
input,textarea{width:100%;background:#0b0d11;border:1px solid var(--line);border-radius:8px;color:var(--txt);padding:8px 10px;font-size:14px}
textarea{min-height:72px;resize:vertical}
button{background:var(--blue);border:0;border-radius:8px;color:#fff;padding:9px 16px;font-size:14px;cursor:pointer;margin:8px 8px 0 0}
button.ghost{background:transparent;border:1px solid var(--line);color:var(--sub)}
button.danger{background:var(--red)}
table{width:100%;border-collapse:collapse;font-size:13px}
th,td{border:1px solid var(--line);padding:7px 9px;color:var(--sub);text-align:left}
th{color:var(--txt);background:#0b0d11}
pre{background:#0b0d11;border:1px solid var(--line);border-radius:10px;padding:12px;overflow:auto;font-size:13px;color:var(--sub);white-space:pre-wrap}
.tag{display:inline-block;border-radius:999px;padding:2px 10px;font-size:12px}
.ok{color:var(--green)} .bad{color:var(--red)}
.msg{color:var(--green);font-size:14px;margin:8px 0}
</style></head><body><div class="wrap">"""


def render_status():
    sess = load_session()
    owner = load_owner()
    running = daemon_running()
    login_at = sess.get("login_at")
    login_txt = "未登录"
    if login_at:
        age = int(time.time()) - int(login_at)
        mins = age // 60
        login_txt = f"已登录（约 {mins} 分钟前扫码）"
    owner_id = owner.get("owner_id") or (owner.get("owner_ids") or [""])[0]
    env = load_env()
    return f"""
<h1>微信 AI 分身 · 后台</h1>
<div class="card">
  <div class="row">
    <div class="kv"><b>桥进程</b><br><span class="{'ok' if running else 'bad'}">{'运行中' if running else '未运行'}</span></div>
    <div class="kv"><b>登录状态</b><br><span>{login_txt}</span></div>
    <div class="kv"><b>主人白名单</b><br><span>{owner_id or '未绑定'}</span></div>
    <div class="kv"><b>当前模型</b><br><span>{env.get('LLM_MODEL','')}</span></div>
  </div>
</div>"""


def render_form(msg=""):
    env = load_env()
    msg_html = f'<div class="msg">{msg}</div>' if msg else ""
    return f"""
<h2>模型与提示词配置</h2>
<div class="card">
{msg_html}
<form method="post" action="/save">
<label>LLM API Key（硅基流动）</label>
<input name="LLM_API_KEY" value="{env.get('LLM_API_KEY','')}" type="password">
<label>Base URL</label>
<input name="LLM_BASE_URL" value="{env.get('LLM_BASE_URL','')}">
<label>模型名（仅免费档）</label>
<input name="LLM_MODEL" value="{env.get('LLM_MODEL','')}">
<label>连发合并窗口 MERGE_WINDOW（秒）</label>
<input name="MERGE_WINDOW" value="{env.get('MERGE_WINDOW','')}">
<label>系统提示词</label>
<textarea name="LLM_SYSTEM_PROMPT">{env.get('LLM_SYSTEM_PROMPT','')}</textarea>
<button type="submit">保存并重启桥</button>
<button class="ghost" type="submit" formaction="/restart">仅重启桥</button>
<button class="danger" type="submit" formaction="/clear-history">清空对话历史</button>
</form>
</div>"""


def render_audit():
    rows = load_audit()
    if not rows:
        return '<h2>收发记录</h2><div class="card"><span class="sub">暂无审计记录</span></div>'
    trs = []
    for r in rows:
        ts = r.get("timestamp") or r.get("at") or ""
        direction = r.get("direction") or ""
        result = r.get("result") or ""
        text = str(r.get("text") or r.get("preview") or "")[:60]
        trs.append(f"<tr><td>{ts}</td><td>{direction}</td><td>{result}</td><td>{text}</td></tr>")
    return f"""<h2>收发记录（send_audit.jsonl）</h2>
<div class="card"><table><thead><tr><th>时间</th><th>方向</th><th>结果</th><th>内容</th></tr></thead>
<tbody>{''.join(trs)}</tbody></table></div>"""


def render_history():
    hist = load_history()
    if not hist:
        return '<h2>对话历史</h2><div class="card"><span class="sub">暂无历史记录</span></div>'
    blocks = []
    for user, msgs in hist.items():
        if isinstance(msgs, list):
            preview = " | ".join(str(m)[:40] for m in msgs[-2:])
        else:
            preview = str(msgs)[:80]
        blocks.append(f'<div class="kv"><b>{user}</b><br><span>{preview}</span></div>')
    return f'<h2>对话历史（llm_history.json）</h2><div class="card"><div class="row">{"".join(blocks)}</div></div>'


def render_log():
    return f'<h2>运行日志（daemon.log）</h2><div class="card"><pre>{load_log()}</pre></div>'


class Handler(BaseHTTPRequestHandler):
    def _send_html(self, html, status=200):
        body = html.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        self._send_html(PAGE_HEAD + render_status() + render_form() +
                         render_audit() + render_history() + render_log() + "</div>")

    def do_POST(self):
        path = urlparse(self.path).path
        length = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(length).decode("utf-8") if length else ""
        form = {k: v[0] for k, v in parse_qs(raw).items()}

        if path == "/save":
            env = load_env()
            env.update({
                "LLM_API_KEY": form.get("LLM_API_KEY", "").strip(),
                "LLM_BASE_URL": form.get("LLM_BASE_URL", "").strip(),
                "LLM_MODEL": form.get("LLM_MODEL", "").strip(),
                "MERGE_WINDOW": form.get("MERGE_WINDOW", "").strip(),
                "LLM_SYSTEM_PROMPT": form.get("LLM_SYSTEM_PROMPT", "").strip(),
            })
            save_env(env)
            restart_daemon()
            self._send_html(PAGE_HEAD + render_status() + render_form("配置已保存，桥已重启。") +
                             render_audit() + render_history() + render_log() + "</div>")
            return
        if path == "/restart":
            restart_daemon()
            self._send_html(PAGE_HEAD + render_status() + render_form("桥已重启。") +
                             render_audit() + render_history() + render_log() + "</div>")
            return
        if path == "/clear-history":
            clear_history()
            self._send_html(PAGE_HEAD + render_status() + render_form("对话历史已清空。") +
                             render_audit() + render_history() + render_log() + "</div>")
            return
        self._send_html(PAGE_HEAD + render_status() + render_form() +
                         render_audit() + render_history() + render_log() + "</div>", 404)

    def log_message(self, fmt, *args):
        pass


if __name__ == "__main__":
    os.makedirs(DATA_DIR, exist_ok=True)
    server = HTTPServer((HOST, PORT), Handler)
    print(f"admin_panel listening on http://{HOST}:{PORT}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        server.server_close()
