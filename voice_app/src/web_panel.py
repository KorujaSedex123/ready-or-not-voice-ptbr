"""Lightweight local HTTP server for controlling & viewing Ready or Not voice commands from a phone."""

from __future__ import annotations

import json
import socket
import threading
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Callable, Optional

from .menu_ui import CATEGORIES, categorize_commands


def get_lan_ip() -> str:
    """Return the PC's local LAN IP address (best-effort, no packets sent)."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect(("8.8.8.8", 80))
        ip = sock.getsockname()[0]
        if ip:
            return str(ip)
    except OSError:
        pass
    finally:
        sock.close()
    return "127.0.0.1"


_MOBILE_HTML = r"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1, maximum-scale=1, user-scalable=no" />
<meta name="mobile-web-app-capable" content="yes" />
<meta name="apple-mobile-web-app-capable" content="yes" />
<meta name="theme-color" content="#0f110e" />
<link rel="manifest" href="/manifest.json" />
<title>LSPD Tablet — RoN Voice PT-BR</title>
<style>
  :root {
    --bezel: #1b1d18; --bg: #0f110e; --card: #151813; --card2: #1a1e17;
    --border: #2e3429; --border-hi: #4a5342;
    --text: #e2e4dc; --muted: #8b9182; --amber: #c9a449;
    --green: #4e8c45; --blue: #3b7dd8; --red: #b8423e;
  }
  * { box-sizing: border-box; -webkit-tap-highlight-color: transparent; }
  body {
    margin: 0;
    font-family: 'Segoe UI', system-ui, -apple-system, sans-serif;
    background: var(--bezel);
    color: var(--text);
    padding: 6px;
  }
  .tablet-shell {
    background: var(--bg);
    border: 2px solid #2b2f26;
    border-radius: 14px;
    min-height: calc(100vh - 12px);
    overflow: hidden;
    box-shadow: inset 0 0 32px rgba(0,0,0,0.65);
  }
  header {
    position: sticky; top: 0; z-index: 20;
    background: #131611;
    border-bottom: 1px solid var(--border);
    padding: 10px 12px;
  }
  .top-row { display: flex; justify-content: space-between; align-items: center; gap: 8px; }
  .title {
    font-weight: 800; font-size: 13px; letter-spacing: 1.4px;
    text-transform: uppercase; color: var(--amber);
    display: flex; align-items: center; gap: 6px;
  }
  .badge {
    padding: 3px 9px; border-radius: 3px; font-size: 11px;
    font-weight: 800; letter-spacing: .8px; text-transform: uppercase;
  }
  .badge.on { background: var(--green); color: #fff; }
  .badge.off { background: var(--red); color: #fff; }
  .status-line {
    margin-top: 5px; font-size: 11px; color: var(--muted);
    font-family: ui-monospace, Consolas, monospace;
    white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
  }
  .controls { display: flex; gap: 6px; margin-top: 8px; }
  button.mute-btn {
    flex: 1; padding: 8px; border: 1px solid var(--border-hi); border-radius: 4px;
    font-weight: 700; font-size: 12px; letter-spacing: .5px; text-transform: uppercase;
    color: var(--text); background: #22261e; cursor: pointer;
  }
  button.mute-btn.muted { background: var(--green); border-color: #69b55e; color: #fff; }
  button.mode-btn {
    padding: 8px 10px; border: 1px solid var(--border); border-radius: 4px;
    font-weight: 600; font-size: 11px; color: var(--muted); background: #161914; cursor: pointer;
  }
  input.search {
    flex: 1.3; padding: 8px 10px; border-radius: 4px; border: 1px solid var(--border);
    background: #0b0d0a; color: var(--text); font-size: 12px;
  }
  .quickbar {
    display: grid; grid-template-columns: repeat(5, 1fr); gap: 5px;
    padding: 8px 12px; background: #10130f; border-bottom: 1px solid var(--border);
  }
  .qbtn {
    border: 1px solid rgba(255,255,255,0.12); border-radius: 4px; padding: 9px 2px;
    font-size: 11px; font-weight: 800; letter-spacing: .6px; color: #fff; cursor: pointer;
  }
  .qbtn:active { transform: scale(0.96); }
  .q-gold { background: #8a6d28; }
  .q-blue { background: #27589c; }
  .q-red { background: #8f302d; }
  .q-exec { background: #366b30; }
  .q-cancel { background: #353930; }
  .focus-dot { display: inline-block; width: 8px; height: 8px; border-radius: 50%; background: #484f42; }
  .focus-dot.ok { background: #65c458; box-shadow: 0 0 6px #65c458; }
  .tabs {
    display: flex; gap: 6px; overflow-x: auto; padding: 8px 12px;
    background: #121510; border-bottom: 1px solid var(--border);
  }
  .tab {
    flex: 0 0 auto; padding: 5px 11px; border-radius: 3px; border: 1px solid var(--border);
    background: #191d16; color: var(--muted); font-size: 11px; font-weight: 700;
    letter-spacing: .4px; text-transform: uppercase; cursor: pointer;
  }
  .tab.active { background: var(--amber); border-color: var(--amber); color: #11130f; }
  main { padding: 10px 12px 24px; display: grid; grid-template-columns: repeat(auto-fill, minmax(165px, 1fr)); gap: 8px; }
  .cmd-card {
    background: var(--card); border: 1px solid var(--border); border-radius: 4px;
    padding: 10px; display: flex; flex-direction: column; justify-content: space-between;
    gap: 6px; cursor: pointer; text-align: left; color: var(--text);
  }
  .cmd-card:active { transform: scale(0.97); border-color: var(--amber); }
  .cmd-card.team-gold { border-left: 3px solid var(--amber); }
  .cmd-card.team-blue { border-left: 3px solid var(--blue); }
  .cmd-card.team-red { border-left: 3px solid var(--red); }
  .cmd-name { font-weight: 800; font-size: 13px; color: #f2f3ee; text-transform: uppercase; letter-spacing: .3px; }
  .cmd-say {
    background: #0b0d0a; border: 1px solid #262b21; border-radius: 3px;
    padding: 5px 7px; font-size: 12px; font-weight: 600; color: var(--amber); line-height: 1.35;
  }
  .cmd-desc { font-size: 11px; color: var(--muted); line-height: 1.3; }

  /* Ready or Not Team Roster Tablet Cards */
  .roster-header {
    grid-column: 1 / -1; display: flex; justify-content: space-between; align-items: center;
    border-bottom: 1px solid var(--border); padding-bottom: 6px; margin-bottom: 2px;
    font-size: 11px; font-weight: 800; letter-spacing: 1.5px; color: var(--muted); text-transform: uppercase;
  }
  .officer-card {
    background: var(--card); border: 1px solid var(--border); border-radius: 4px;
    overflow: hidden; display: flex; flex-direction: column;
  }
  .officer-card.blue { border-top: 3px solid var(--blue); }
  .officer-card.red { border-top: 3px solid var(--red); }
  .off-top { display: flex; gap: 8px; padding: 8px; border-bottom: 1px solid var(--border); background: var(--card2); }
  .off-avatar {
    width: 44px; height: 52px; border: 1px solid var(--border-hi); background: #0c0e0b;
    display: flex; align-items: center; justify-content: center; flex-shrink: 0;
  }
  .off-meta { flex: 1; min-width: 0; }
  .off-name { font-size: 13px; font-weight: 800; letter-spacing: .8px; color: #f4f5f0; text-transform: uppercase; }
  .off-team { font-size: 10px; font-weight: 700; letter-spacing: .8px; margin-top: 2px; }
  .off-team.blue { color: #68a4f1; }
  .off-team.red { color: #e26d69; }
  .off-state {
    display: inline-block; margin-top: 4px; padding: 2px 6px; border-radius: 2px;
    font-size: 9px; font-weight: 800; letter-spacing: .7px; text-transform: uppercase;
  }
  .off-state.ok { background: rgba(78,140,69,0.22); border: 1px solid var(--green); color: #8ad67e; }
  .off-state.down { background: rgba(184,66,62,0.22); border: 1px solid var(--red); color: #f08a86; }
  .off-slot { padding: 6px 8px; border-bottom: 1px solid var(--border); }
  .off-slot-lbl { font-size: 9px; color: var(--muted); text-transform: uppercase; letter-spacing: .8px; }
  .off-slot-val { font-size: 11px; font-weight: 700; color: var(--amber); text-transform: uppercase; margin-top: 1px; }
  .off-gear { display: flex; flex-wrap: wrap; gap: 4px; padding: 7px 8px; background: #10130f; }
  .gear-box {
    background: #171b14; border: 1px solid var(--border); border-radius: 3px;
    padding: 4px 6px; font-size: 10px; color: var(--text); display: flex; align-items: center; gap: 4px;
  }
  .gear-qty { color: var(--amber); font-weight: 800; }
  .queue-banner {
    display: none; padding: 6px 12px; background: rgba(201,164,73,0.16);
    border-bottom: 1px solid var(--amber); font-size: 11px; font-weight: 700; color: var(--amber);
  }
  .obj-box {
    grid-column: 1 / -1; background: var(--card); border: 1px solid var(--border);
    border-radius: 4px; padding: 8px 10px;
  }
  .obj-item { font-size: 11px; padding: 3px 0; display: flex; gap: 6px; align-items: center; }
  .obj-item.done { color: #8ad67e; text-decoration: line-through; opacity: .75; }
  @media (min-width: 720px) {
    main.roster-mode { grid-template-columns: repeat(4, 1fr); }
  }

  .toast {
    position: fixed; bottom: 16px; left: 50%; transform: translateX(-50%);
    background: var(--amber); color: #11130f; padding: 8px 16px; border-radius: 4px;
    font-size: 12px; font-weight: 800; display: none; z-index: 50; box-shadow: 0 4px 16px rgba(0,0,0,.6);
  }
</style>
</head>
<body>
<div class="tablet-shell">
<header>
  <div class="top-row">
    <div class="title"><span id="fdot" class="focus-dot"></span>LSPD TABLET // VOICE</div>
    <span id="badge" class="badge on">OUVINDO</span>
  </div>
  <div id="status" class="status-line">Aguardando comando...</div>
  <div class="controls">
    <button id="muteBtn" class="mute-btn" onclick="toggleMute()">Mutar Mic</button>
    <button id="modeBtn" class="mode-btn" onclick="toggleTapMode()">Toque: Enviar</button>
    <button class="mode-btn" onclick="toggleFullscreen()">Tela Cheia</button>
    <input id="search" class="search" type="search" placeholder="Buscar..." oninput="render()" />
  </div>
</header>
<div id="queueBanner" class="queue-banner"></div>
<div class="quickbar">
  <button class="qbtn q-gold" onclick="trigger('gold')">TODOS</button>
  <button class="qbtn q-blue" onclick="trigger('blue')">AZUL</button>
  <button class="qbtn q-red" onclick="trigger('red')">VERMELHO</button>
  <button class="qbtn q-exec" onclick="trigger('execute_queued')">EXECUTA</button>
  <button class="qbtn q-cancel" onclick="trigger('clear_queued')">CANCELA</button>
</div>
<div id="tabs" class="tabs"></div>
<main id="grid"></main>
</div>
<div id="toast" class="toast"></div>
<script>
let ITEMS = [];
let ACTIVE_CAT = "Todos";
let SEND_ON_TAP = true;
let SQUAD_STATE = { available: false, officers: [], message: "Aguardando missão..." };
const CATS = __CATEGORIES_JSON__.concat(["Esquadrão (Tab)"]);

const SILHOUETTE_SVG = `<svg width="26" height="32" viewBox="0 0 24 24" fill="#5e6656"><path d="M12 12c2.7 0 4.5-2.1 4.5-4.8S14.7 2.5 12 2.5 7.5 4.6 7.5 7.2 9.3 12 12 12zm0 2c-3.9 0-7.5 2-7.5 4.5V21h15v-2.5c0-2.5-3.6-4.5-7.5-4.5z"/></svg>`;

function toggleTapMode() {
  SEND_ON_TAP = !SEND_ON_TAP;
  document.getElementById("modeBtn").textContent = SEND_ON_TAP ? "Toque: Enviar" : "Toque: Só Cola";
}

function toggleFullscreen() {
  const el = document.documentElement;
  if (!document.fullscreenElement && el.requestFullscreen) {
    el.requestFullscreen().catch(() => {});
  } else if (document.fullscreenElement && document.exitFullscreen) {
    document.exitFullscreen().catch(() => {});
  }
}

function showToast(msg, isErr) {
  const t = document.getElementById("toast");
  t.textContent = msg;
  t.style.background = isErr ? "#b8423e" : "#c9a449";
  t.style.color = isErr ? "#fff" : "#11130f";
  t.style.display = "block";
  clearTimeout(window._tt);
  window._tt = setTimeout(() => t.style.display = "none", 1800);
}

function renderTabs() {
  const el = document.getElementById("tabs");
  el.innerHTML = CATS.map(c =>
    `<button class="tab ${c===ACTIVE_CAT?'active':''}" onclick="selectCat('${c}')">${c}</button>`
  ).join("");
}

function selectCat(c) { ACTIVE_CAT = c; renderTabs(); render(); }

function renderRoster(grid) {
  if (!SQUAD_STATE.available || !SQUAD_STATE.officers || SQUAD_STATE.officers.length === 0) {
    grid.innerHTML = `<div class="roster-header"><span>TEAM ROSTER // ESQUADRÃO</span><span>OFFLINE</span></div>
      <div class="cmd-card" style="grid-column:1/-1"><div class="cmd-name">Aguardando Missão</div><div class="cmd-desc">${SQUAD_STATE.message || "Entre em uma missão Single Player para carregar os oficiais."}</div></div>`;
    return;
  }
  const activeCount = SQUAD_STATE.officers.filter(o => !o.dead).length;
  const header = `<div class="roster-header"><span>TEAM ROSTER // ESQUADRÃO</span><span>${activeCount}/${SQUAD_STATE.officers.length} ATIVOS</span></div>`;
  const cards = SQUAD_STATE.officers.map(off => {
    const isBlue = off.team === "Blue";
    const tCls = isBlue ? "blue" : "red";
    const teamPt = isBlue ? "EQUIPE AZUL" : "EQUIPE VERMELHA";
    const stCls = off.dead ? "down" : "ok";
    const stTxt = off.dead ? "INCAPACITADO" : "OPERACIONAL";
    const longTac = off.long_tactical || "NENHUM";
    const offName = off.name ? `${off.callsign} • ${off.name}` : off.callsign;
    const traitHtml = off.trait ? `<div class="off-slot"><div class="off-slot-lbl">Especialidade</div><div class="off-slot-val" style="color:#e2e4dc">${off.trait}</div></div>` : "";
    const primHtml = off.primary_weapon ? `<div class="off-slot"><div class="off-slot-lbl">Arma Primária</div><div class="off-slot-val" style="color:#c9d1d9">${off.primary_weapon}</div></div>` : "";
    const gearHtml = (off.items && off.items.length)
      ? off.items.map(x => `<span class="gear-box">${x.label} <span class="gear-qty">x${x.qty}</span></span>`).join("")
      : `<span class="cmd-desc">Sem equipamentos táticos</span>`;
    return `<div class="officer-card ${tCls}">
      <div class="off-top">
        <div class="off-avatar">${SILHOUETTE_SVG}</div>
        <div class="off-meta">
          <div class="off-name">${offName}</div>
          <div class="off-team ${tCls}">${teamPt}</div>
          <span class="off-state ${stCls}">${stTxt}</span>
        </div>
      </div>
      ${traitHtml}
      ${primHtml}
      <div class="off-slot">
        <div class="off-slot-lbl">Equipamento Tático Longo</div>
        <div class="off-slot-val">${longTac}</div>
      </div>
      <div class="off-gear">${gearHtml}</div>
    </div>`;
  }).join("");
  const objs = SQUAD_STATE.objectives || [];
  const objHtml = objs.length ? `<div class="obj-box"><div class="off-slot-lbl" style="margin-bottom:4px">Objetivos da Missão</div>${objs.map(o => `<div class="obj-item ${o.completed?'done':''}"><span>${o.completed?'[OK]':'[ ]'}</span><span>${o.name}</span></div>`).join("")}</div>` : "";
  grid.innerHTML = header + cards + objHtml;
}

function render() {
  const grid = document.getElementById("grid");
  if (ACTIVE_CAT === "Esquadrão (Tab)") {
    grid.className = "roster-mode";
    renderRoster(grid);
    return;
  }
  grid.className = "";
  const q = (document.getElementById("search").value || "").trim().toLowerCase();
  const list = ITEMS.filter(it => {
    if (ACTIVE_CAT !== "Todos" && it.category !== ACTIVE_CAT) return false;
    if (!q) return true;
    return it.id.toLowerCase().includes(q)
      || (it.title || "").toLowerCase().includes(q)
      || it.phrases.toLowerCase().includes(q)
      || it.description.toLowerCase().includes(q);
  });
  grid.innerHTML = list.map(it => {
    const cls = it.id === "gold" ? "team-gold" : it.id === "blue" ? "team-blue" : it.id === "red" ? "team-red" : "";
    return `<button class="cmd-card ${cls}" onclick="onCardTap('${it.id}', '${it.title.replace(/'/g, '')}')">
      <div class="cmd-name">${it.title}</div>
      <div class="cmd-say">Fale: ${it.phrases}</div>
      <div class="cmd-desc">${it.description}</div>
    </button>`;
  }).join("");
}

function onCardTap(id, title) {
  if (!SEND_ON_TAP) { showToast(`Fale: "${title}"`, false); return; }
  trigger(id);
}

async function trigger(id) {
  if (navigator.vibrate) navigator.vibrate(25);
  try {
    const r = await fetch("/api/trigger", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({id})
    });
    const j = await r.json();
    showToast(j.message || id, !j.ok);
  } catch (e) {
    showToast("Sem conexão com o PC", true);
  }
}

async function toggleMute() {
  try {
    const r = await fetch("/api/mute", { method: "POST" });
    const j = await r.json();
    applyStatus(j);
  } catch (e) {
    showToast("Erro ao alternar mute", true);
  }
}

function applyStatus(s) {
  const badge = document.getElementById("badge");
  const btn = document.getElementById("muteBtn");
  if (s.muted) {
    badge.textContent = "MUTADO";
    badge.className = "badge off";
    btn.textContent = "Ativar Escuta";
    btn.className = "mute-btn muted";
  } else {
    badge.textContent = "OUVINDO";
    badge.className = "badge on";
    btn.textContent = "Mutar Mic";
    btn.className = "mute-btn";
  }
  const lat = s.latency_ms != null ? ` (${Math.round(s.latency_ms)}ms)` : "";
  document.getElementById("status").textContent = (s.last_command || "Aguardando comando...") + lat;
  const fdot = document.getElementById("fdot");
  if (fdot) fdot.className = s.game_focused ? "focus-dot ok" : "focus-dot";
  if (s.squad) {
    SQUAD_STATE = s.squad;
    const qb = document.getElementById("queueBanner");
    const qlist = (s.squad.queued || []);
    if (qb) {
      if (qlist.length > 0) {
        qb.style.display = "block";
        qb.textContent = "FILA (" + qlist.map(q => `${q.team.toUpperCase()}: ${q.label}`).join(" | ") + ") — Fale 'Executa'";
      } else {
        qb.style.display = "none";
      }
    }
    if (ACTIVE_CAT === "Esquadrão (Tab)") render();
  }
}

async function poll() {
  try {
    const r = await fetch("/api/status");
    const j = await r.json();
    applyStatus(j);
  } catch (e) {}
}

async function init() {
  renderTabs();
  const r = await fetch("/api/commands");
  const j = await r.json();
  ITEMS = j.items || [];
  render();
  poll();
  setInterval(poll, 700);
}
init();
</script>
</body>
</html>
"""


class MobileWebPanelServer:
    """Embedded HTTP server exposing live voice status and clickable commands to phones on LAN."""

    def __init__(
        self,
        commands_data: dict[str, Any],
        get_status: Callable[[], dict[str, Any]],
        on_toggle_mute: Callable[[], bool],
        on_trigger_command: Callable[[str], tuple[bool, str]],
        host: str = "0.0.0.0",
        port: int = 8765,
    ) -> None:
        self.items = [
            {
                "id": it.id,
                "title": it.title,
                "category": it.category,
                "keys": ", ".join(it.keys),
                "phrases": " • ".join(f'"{p}"' for p in it.phrases[:3]),
                "description": it.description,
            }
            for it in categorize_commands(commands_data)
        ]
        self.get_status = get_status
        self.on_toggle_mute = on_toggle_mute
        self.on_trigger_command = on_trigger_command
        self.host = host
        self.port = int(port)
        self._html_bytes = _MOBILE_HTML.replace(
            "__CATEGORIES_JSON__", json.dumps(list(CATEGORIES), ensure_ascii=False)
        ).encode("utf-8")
        self._httpd: Optional[ThreadingHTTPServer] = None
        self._thread: Optional[threading.Thread] = None

    @property
    def url(self) -> str:
        return f"http://{get_lan_ip()}:{self.actual_port}"

    @property
    def actual_port(self) -> int:
        if self._httpd is not None:
            return int(self._httpd.server_address[1])
        return self.port

    def start(self) -> str:
        parent = self

        class _Handler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
                return

            def _send_json(self, code: int, payload: dict[str, Any]) -> None:
                raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(raw)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(raw)

            def do_GET(self) -> None:  # noqa: N802
                if self.path == "/" or self.path.startswith("/?"):
                    self.send_response(HTTPStatus.OK)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.send_header("Content-Length", str(len(parent._html_bytes)))
                    self.end_headers()
                    self.wfile.write(parent._html_bytes)
                elif self.path == "/manifest.json":
                    self._send_json(
                        HTTPStatus.OK,
                        {
                            "name": "LSPD Tablet - RoN Voice PT-BR",
                            "short_name": "LSPD Tablet",
                            "start_url": "/",
                            "display": "fullscreen",
                            "orientation": "landscape",
                            "background_color": "#1b1d18",
                            "theme_color": "#0f110e",
                        },
                    )
                elif self.path == "/api/commands":
                    self._send_json(HTTPStatus.OK, {"items": parent.items})
                elif self.path == "/api/status":
                    self._send_json(HTTPStatus.OK, parent.get_status())
                else:
                    self._send_json(HTTPStatus.NOT_FOUND, {"error": "not_found"})

            def do_POST(self) -> None:  # noqa: N802
                length = int(self.headers.get("Content-Length") or 0)
                body = self.rfile.read(length) if length > 0 else b"{}"
                if self.path == "/api/mute":
                    parent.on_toggle_mute()
                    self._send_json(HTTPStatus.OK, parent.get_status())
                elif self.path == "/api/trigger":
                    try:
                        data = json.loads(body.decode("utf-8"))
                    except json.JSONDecodeError:
                        self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "message": "JSON inválido"})
                        return
                    entry_id = str(data.get("id", "")).strip()
                    ok, msg = parent.on_trigger_command(entry_id)
                    self._send_json(HTTPStatus.OK if ok else HTTPStatus.BAD_REQUEST, {"ok": ok, "message": msg})
                else:
                    self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "message": "not_found"})

        self._httpd = ThreadingHTTPServer((self.host, self.port), _Handler)
        self._thread = threading.Thread(target=self._httpd.serve_forever, daemon=True)
        self._thread.start()
        return self.url

    def stop(self) -> None:
        if self._httpd is not None:
            self._httpd.shutdown()
            self._httpd.server_close()
            self._httpd = None
