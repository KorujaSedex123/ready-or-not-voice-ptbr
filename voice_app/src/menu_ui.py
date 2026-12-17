"""Tactical dark-mode Command Menu UI (tkinter) and pure headless helpers."""

from __future__ import annotations

import queue
import threading
import unicodedata
from dataclasses import dataclass
from typing import Any, Callable, Optional

CATEGORIES: tuple[str, ...] = (
    "Todos",
    "Equipes",
    "Fila",
    "Movimento",
    "Portas & Espelho",
    "Invasões",
    "Granadas & Tático",
)

_ACTION_CATEGORY_MAP: dict[str, str] = {
    # Fila
    "execute_queued": "Fila",
    "clear_queued": "Fila",
    # Movimento
    "fall_in": "Movimento",
    "fall_in_diamond": "Movimento",
    "fall_in_wedge": "Movimento",
    "hold": "Movimento",
    "move_to": "Movimento",
    "cover": "Movimento",
    "turn_around": "Movimento",
    # Portas & Espelho
    "stack_up": "Portas & Espelho",
    "stack_up_left": "Portas & Espelho",
    "stack_up_right": "Portas & Espelho",
    "stack_up_split": "Portas & Espelho",
    "open_door": "Portas & Espelho",
    "close_door": "Portas & Espelho",
    "mirror_door": "Portas & Espelho",
    "check_traps": "Portas & Espelho",
    "disarm_trap": "Portas & Espelho",
    "disarm_standalone_trap": "Portas & Espelho",
    "pick_lock": "Portas & Espelho",
    "wedge_door": "Portas & Espelho",
    "remove_wedge": "Portas & Espelho",
    "check_contacts": "Portas & Espelho",
    "scan_slice": "Portas & Espelho",
    "scan_snap": "Portas & Espelho",
    # Invasoes
    "breach_clear": "Invasões",
    "breach_flash": "Invasões",
    "breach_stinger": "Invasões",
    "breach_gas": "Invasões",
    "breach_kick": "Invasões",
    "breach_kick_flash": "Invasões",
    "breach_kick_stinger": "Invasões",
    "breach_kick_gas": "Invasões",
    "breach_c2": "Invasões",
    "breach_c2_flash": "Invasões",
    "breach_c2_stinger": "Invasões",
    "breach_c2_gas": "Invasões",
    "breach_shotgun": "Invasões",
    "breach_shotgun_flash": "Invasões",
    "breach_shotgun_stinger": "Invasões",
    "breach_shotgun_gas": "Invasões",
    "breach_ram": "Invasões",
    "breach_ram_flash": "Invasões",
    "breach_ram_stinger": "Invasões",
    "breach_ram_gas": "Invasões",
    "breach_leader": "Invasões",
    "breach_open_flash": "Invasões",
    "breach_open_stinger": "Invasões",
    "breach_open_gas": "Invasões",
    # Granadas & Tatico
    "deploy_flash": "Granadas & Tático",
    "deploy_gas": "Granadas & Tático",
    "deploy_stinger": "Granadas & Tático",
    "deploy_shield": "Granadas & Tático",
    "holster_shield": "Granadas & Tático",
    "deploy_taser": "Granadas & Tático",
    "deploy_pepperspray": "Granadas & Tático",
    "deploy_pepperball": "Granadas & Tático",
    "deploy_beanbag": "Granadas & Tático",
    "melee_target": "Granadas & Tático",
    "yell_compliance": "Granadas & Tático",
    "restrain": "Granadas & Tático",
    "search_secure": "Granadas & Tático",
    "search_secure_room": "Granadas & Tático",
    "collect_evidence": "Granadas & Tático",
    "report_target": "Granadas & Tático",
    "drop_chemlight": "Granadas & Tático",
    "move_to_exit": "Granadas & Tático",
}

_ACTION_TITLES_PT: dict[str, tuple[str, str]] = {
    "gold": ("Equipe Todos", "Seleciona todo o esquadrão (Azul + Vermelho)"),
    "blue": ("Equipe Azul", "Seleciona apenas a equipe Azul"),
    "red": ("Equipe Vermelha", "Seleciona apenas a equipe Vermelha"),
    "execute_queued": ("Executar Fila", "Dispara todas as ordens guardadas ('ao meu comando')"),
    "clear_queued": ("Cancelar Fila", "Limpa as ordens guardadas na fila"),
    "fall_in": ("Seguir / Reagrupar", "Equipe segue atrás de você"),
    "fall_in_diamond": ("Formação Diamante", "Reagrupa em formação diamante"),
    "fall_in_wedge": ("Formação em Cunha", "Reagrupa em formação em cunha"),
    "hold": ("Ficar / Aguardar", "Mantém a equipe parada na posição atual"),
    "move_to": ("Avançar / Mover", "Move a equipe para onde você está mirando"),
    "cover": ("Cobrir Área", "Vigiar e cobrir o ângulo ou área mirada"),
    "turn_around": ("Cobrir Retaguarda", "Vira de costas para proteger a retaguarda"),
    "stack_up": ("Alinhar na Porta", "Posiciona a equipe na porta (automático)"),
    "stack_up_left": ("Alinhar à Esquerda", "Posiciona a equipe do lado esquerdo da porta"),
    "stack_up_right": ("Alinhar à Direita", "Posiciona a equipe do lado direito da porta"),
    "stack_up_split": ("Alinhar Dividido", "Divide a equipe nos dois lados da porta"),
    "open_door": ("Abrir Porta", "Abre a porta devagar sem invadir"),
    "close_door": ("Fechar Porta", "Fecha a porta mirada"),
    "mirror_door": ("Passar Espelho", "Olha por baixo da porta com Optiwand"),
    "check_traps": ("Checar Armadilhas", "Verifica se a porta tem armadilha"),
    "disarm_trap": ("Desarmar na Porta", "Desarma o fio/armadilha da porta"),
    "disarm_standalone_trap": ("Desarmar Bomba no Chão", "Desarma armadilha/explosivo fora de porta"),
    "pick_lock": ("Destrancar (Gazua)", "Abre porta trancada com gazua"),
    "wedge_door": ("Calçar / Travar Porta", "Coloca calço para bloquear a porta"),
    "remove_wedge": ("Remover Calço", "Retira o calço da porta"),
    "check_contacts": ("Checar Contatos", "Verifica inimigos pela fresta (Slide)"),
    "scan_slice": ("Fatiar Porta (Slice)", "Fatia o ângulo da porta aberta"),
    "scan_snap": ("Olhada Rápida (Snap)", "Espia rapidamente pela porta"),
    "breach_clear": ("Invadir e Limpar", "Invasão padrão sem granada"),
    "breach_flash": ("Invadir + Flash/Bang", "Invade lançando Flashbang"),
    "breach_stinger": ("Invadir + Stinger", "Invade lançando Stinger (borracha)"),
    "breach_gas": ("Invadir + Gás CS", "Invade lançando Gás lacrimogêneo"),
    "breach_kick": ("Chutar Porta", "Chuta a porta e invade sem granada"),
    "breach_kick_flash": ("Chutar + Flash/Bang", "Chuta a porta e lança Flashbang"),
    "breach_kick_stinger": ("Chutar + Stinger", "Chuta a porta e lança Stinger"),
    "breach_kick_gas": ("Chutar + Gás CS", "Chuta a porta e lança Gás CS"),
    "breach_c2": ("Explodir C2 / C4", "Detona C2 na porta e invade"),
    "breach_c2_flash": ("C2 / C4 + Flash/Bang", "Detona C2 e lança Flashbang"),
    "breach_c2_stinger": ("C2 / C4 + Stinger", "Detona C2 e lança Stinger"),
    "breach_c2_gas": ("C2 / C4 + Gás CS", "Detona C2 e lança Gás CS"),
    "breach_shotgun": ("Escopeta (Sem Granada)", "Arromba fechadura com escopeta"),
    "breach_shotgun_flash": ("Escopeta + Flash/Bang", "Arromba com escopeta e lança Flashbang"),
    "breach_shotgun_stinger": ("Escopeta + Stinger", "Arromba com escopeta e lança Stinger"),
    "breach_shotgun_gas": ("Escopeta + Gás CS", "Arromba com escopeta e lança Gás CS"),
    "breach_ram": ("Aríete (Sem Granada)", "Derruba porta com aríete"),
    "breach_ram_flash": ("Aríete + Flash/Bang", "Derruba com aríete e lança Flashbang"),
    "breach_ram_stinger": ("Aríete + Stinger", "Derruba com aríete e lança Stinger"),
    "breach_ram_gas": ("Aríete + Gás CS", "Derruba com aríete e lança Gás CS"),
    "breach_leader": ("Eu Lidero", "Você abre a entrada e a equipe limpa atrás"),
    "breach_open_flash": ("Abrir + Flash/Bang", "Abre a porta e lança Flashbang"),
    "breach_open_stinger": ("Abrir + Stinger", "Abre a porta e lança Stinger"),
    "breach_open_gas": ("Abrir + Gás CS", "Abre a porta e lança Gás CS"),
    "deploy_flash": ("Jogar Flash / Bang", "Lança Flashbang onde você mira"),
    "deploy_gas": ("Jogar Gás CS", "Lança Gás lacrimogêneo onde você mira"),
    "deploy_stinger": ("Jogar Stinger", "Lança Stinger onde você mira"),
    "deploy_shield": ("Sacar Escudo", "Equipe equipa escudo balístico"),
    "holster_shield": ("Guardar Escudo", "Guarda o escudo e volta ao fuzil"),
    "deploy_taser": ("Usar Taser", "Dispara Taser no suspeito mirado"),
    "deploy_pepperspray": ("Spray de Pimenta", "Aplica spray de pimenta no alvo"),
    "deploy_pepperball": ("Usar Pepperball", "Dispara Pepperball no alvo"),
    "deploy_beanbag": ("Usar Beanbag", "Dispara elastômero (beanbag) no alvo"),
    "melee_target": ("Coronhada", "Golpe corpo a corpo no alvo"),
    "yell_compliance": ("Gritar (Polícia!)", "Grita ordem de rendição"),
    "restrain": ("Algemar / Prender", "Algema o suspeito ou civil mirado"),
    "search_secure": ("Vasculhar Área Toda", "Limpa e recolhe tudo pelo mapa"),
    "search_secure_room": ("Vasculhar Só Esta Sala", "Limpa e recolhe apenas na sala atual"),
    "collect_evidence": ("Coletar Evidência", "Recolhe arma ou evidência do chão"),
    "report_target": ("Reportar ao TOC", "Reporta suspeito, refém ou corpo à central"),
    "drop_chemlight": ("Bastão Luminoso", "Joga chemlight para marcar área"),
    "move_to_exit": ("Mandar para Saída", "Manda civil/suspeito rendido ir para a saída"),
}


@dataclass(frozen=True)
class CommandItem:
    """Display item for a team or tactical command in the Command Menu UI."""

    id: str
    category: str
    title: str
    keys: list[str]
    phrases: list[str]
    description: str


def _fold(text: str) -> str:
    decomposed = unicodedata.normalize("NFD", text.lower())
    return "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")


def build_qr_matrix(url: str) -> list[list[bool]]:
    """Build a boolean QR code matrix (including quiet zone) for a URL."""
    import qrcode

    qr = qrcode.QRCode(border=2, box_size=1)
    qr.add_data(url)
    qr.make(fit=True)
    return [[bool(cell) for cell in row] for row in qr.get_matrix()]


def _infer_category(action_id: str) -> str:
    if action_id in _ACTION_CATEGORY_MAP:
        return _ACTION_CATEGORY_MAP[action_id]
    if action_id.startswith("breach_"):
        return "Invasões"
    if action_id.startswith(("stack_", "open_", "close_", "mirror_", "check_", "disarm_", "pick_", "wedge_", "remove_")):
        return "Portas & Espelho"
    if action_id.startswith(("fall_", "hold", "move", "cover", "turn_")):
        return "Movimento"
    if "queued" in action_id:
        return "Fila"
    return "Granadas & Tático"


def categorize_commands(commands_data: dict[str, Any]) -> list[CommandItem]:
    """Convert commands_ptbr.json data into categorized CommandItem entries."""
    items: list[CommandItem] = []

    for team_id, entry in commands_data.get("teams", {}).items():
        title, desc = _ACTION_TITLES_PT.get(
            team_id, (f"Equipe {team_id.title()}", f"Seleciona equipe {team_id}")
        )
        items.append(
            CommandItem(
                id=team_id,
                category="Equipes",
                title=title,
                keys=list(entry.get("keys", [])),
                phrases=list(entry.get("phrases", [])),
                description=desc,
            )
        )

    for action_id, entry in commands_data.get("commands", {}).items():
        category = _infer_category(action_id)
        default_title = action_id.replace("_", " ").title()
        title, desc = _ACTION_TITLES_PT.get(
            action_id, (default_title, f"Comando tatico {action_id}")
        )
        items.append(
            CommandItem(
                id=action_id,
                category=category,
                title=title,
                keys=list(entry.get("keys", [])),
                phrases=list(entry.get("phrases", [])),
                description=desc,
            )
        )

    return items


def filter_command_items(
    items: list[CommandItem],
    category: str = "Todos",
    query: str = "",
) -> list[CommandItem]:
    """Filter CommandItem list by category tab and accent-insensitive search query."""
    norm_cat = category.strip() or "Todos"
    norm_query = _fold(query.strip())

    filtered: list[CommandItem] = []
    for item in items:
        if norm_cat != "Todos" and item.category != norm_cat:
            continue
        if norm_query:
            haystack = _fold(
                " ".join(
                    [
                        item.id,
                        item.title,
                        item.description,
                        item.category,
                        " ".join(item.keys),
                        " ".join(item.phrases),
                    ]
                )
            )
            if norm_query not in haystack:
                continue
        filtered.append(item)
    return filtered


class TacticalMenuWindow:
    """Dark-mode tkinter tactical command reference and live status window."""

    def __init__(
        self,
        commands_data: dict[str, Any],
        engine_label: str,
        initial_muted: bool = False,
        on_toggle_mute: Optional[Callable[[bool], None]] = None,
        on_close: Optional[Callable[[], None]] = None,
        web_url: Optional[str] = None,
        on_calibrate: Optional[Callable[..., Any]] = None,
    ) -> None:
        import tkinter as tk
        from tkinter import ttk

        self._tk = tk
        self._ttk = ttk
        self._items = categorize_commands(commands_data)
        self._on_toggle_mute = on_toggle_mute
        self._on_close = on_close
        self._web_url = web_url
        self._on_calibrate = on_calibrate
        self._events: queue.Queue[dict[str, Any]] = queue.Queue()
        self._muted = initial_muted
        self._active_category = "Todos"
        self._squad_state: dict[str, Any] = {"available": False, "officers": []}

        self.root = tk.Tk()
        self.root.title("RoN Voice PT-BR — Menu Tatico")
        self.root.geometry("920x600")
        self.root.minsize(720, 440)
        self.root.configure(bg="#11161c")

        self._topmost_var = tk.BooleanVar(value=False)
        self._search_var = tk.StringVar(value="")
        self._search_var.trace_add("write", lambda *_: self._refresh_table())

        self._build_styles()
        self._build_layout(engine_label)
        self._refresh_table()
        self._update_mute_ui()

        self.root.protocol("WM_DELETE_WINDOW", self._handle_close)
        self.root.after(100, self._poll_events)

    def _build_styles(self) -> None:
        style = self._ttk.Style(self.root)
        style.theme_use("clam")
        style.configure(
            "Tactical.Treeview",
            background="#161b22",
            foreground="#e6edf3",
            fieldbackground="#161b22",
            borderwidth=0,
            rowheight=26,
            font=("Segoe UI", 9),
        )
        style.configure(
            "Tactical.Treeview.Heading",
            background="#21262d",
            foreground="#8b949e",
            borderwidth=0,
            font=("Segoe UI", 9, "bold"),
        )
        style.map(
            "Tactical.Treeview",
            background=[("selected", "#1f6feb")],
            foreground=[("selected", "#ffffff")],
        )

    def _build_layout(self, engine_label: str) -> None:
        tk = self._tk
        ttk = self._ttk

        # Top status bar
        top = tk.Frame(self.root, bg="#161b22", padx=12, pady=8)
        top.pack(fill="x")

        self._status_badge = tk.Label(
            top,
            text="OUVINDO",
            bg="#238636",
            fg="#ffffff",
            font=("Segoe UI", 9, "bold"),
            padx=10,
            pady=3,
        )
        self._status_badge.pack(side="left")

        tk.Label(
            top,
            text=f"Motor: {engine_label}",
            bg="#161b22",
            fg="#8b949e",
            font=("Segoe UI", 9),
            padx=12,
        ).pack(side="left")

        self._last_cmd_label = tk.Label(
            top,
            text="Ultimo comando: —",
            bg="#161b22",
            fg="#e6edf3",
            font=("Segoe UI", 9),
        )
        self._last_cmd_label.pack(side="left", padx=8)

        self._focus_badge = tk.Label(
            top,
            text="Jogo: Aguardando",
            bg="#21262d",
            fg="#8b949e",
            font=("Segoe UI", 8, "bold"),
            padx=8,
            pady=3,
        )
        self._focus_badge.pack(side="right", padx=(6, 0))

        self._vu_canvas = tk.Canvas(
            top,
            width=96,
            height=12,
            bg="#0d1117",
            highlightthickness=1,
            highlightbackground="#30363d",
        )
        self._vu_canvas.pack(side="right", padx=(8, 0))
        self._vu_bar = self._vu_canvas.create_rectangle(0, 0, 0, 12, fill="#238636", width=0)

        # Controls bar
        ctrl = tk.Frame(self.root, bg="#11161c", padx=12, pady=8)
        ctrl.pack(fill="x")

        self._mute_btn = tk.Button(
            ctrl,
            text="Mutar Escuta",
            command=self._toggle_mute_clicked,
            bg="#21262d",
            fg="#e6edf3",
            activebackground="#30363d",
            activeforeground="#ffffff",
            relief="flat",
            padx=12,
            pady=4,
            font=("Segoe UI", 9, "bold"),
        )
        self._mute_btn.pack(side="left")

        if self._on_calibrate is not None:
            tk.Button(
                ctrl,
                text="Calibrar Voz",
                command=self._open_calibration_dialog,
                bg="#1f6feb",
                fg="#ffffff",
                activebackground="#388bfd",
                activeforeground="#ffffff",
                relief="flat",
                padx=10,
                pady=4,
                font=("Segoe UI", 9, "bold"),
            ).pack(side="left", padx=(8, 0))

        tk.Checkbutton(
            ctrl,
            text="Sempre no Topo",
            variable=self._topmost_var,
            command=self._toggle_topmost,
            bg="#11161c",
            fg="#e6edf3",
            selectcolor="#21262d",
            activebackground="#11161c",
            activeforeground="#ffffff",
            font=("Segoe UI", 9),
        ).pack(side="left", padx=12)

        tk.Label(
            ctrl,
            text="Buscar:",
            bg="#11161c",
            fg="#8b949e",
            font=("Segoe UI", 9),
        ).pack(side="left", padx=(12, 4))

        search_entry = tk.Entry(
            ctrl,
            textvariable=self._search_var,
            bg="#0d1117",
            fg="#e6edf3",
            insertbackground="#e6edf3",
            relief="flat",
            font=("Segoe UI", 10),
            width=28,
        )
        search_entry.pack(side="left", fill="x", expand=True)

        if self._web_url:
            web_bar = tk.Frame(self.root, bg="#0d1117", padx=12, pady=4)
            web_bar.pack(fill="x")
            tk.Label(
                web_bar,
                text=f"Painel no Celular (mesmo Wi-Fi):  {self._web_url}",
                bg="#0d1117",
                fg="#79c0ff",
                font=("Segoe UI", 9, "bold"),
            ).pack(side="left")
            tk.Button(
                web_bar,
                text="QR Code",
                command=self._open_qr_dialog,
                bg="#238636",
                fg="#ffffff",
                relief="flat",
                padx=10,
                pady=2,
                font=("Segoe UI", 8, "bold"),
            ).pack(side="right", padx=(6, 0))
            tk.Button(
                web_bar,
                text="Abrir no Navegador",
                command=self._open_web_url,
                bg="#1f6feb",
                fg="#ffffff",
                relief="flat",
                padx=8,
                pady=2,
                font=("Segoe UI", 8, "bold"),
            ).pack(side="right", padx=(6, 0))
            tk.Button(
                web_bar,
                text="Copiar URL",
                command=self._copy_web_url,
                bg="#21262d",
                fg="#e6edf3",
                relief="flat",
                padx=8,
                pady=2,
                font=("Segoe UI", 8),
            ).pack(side="right")

        # Category tabs
        tabs = tk.Frame(self.root, bg="#11161c", padx=12)
        tabs.pack(fill="x", pady=(0, 6))
        self._tab_buttons: dict[str, Any] = {}
        for cat in (*CATEGORIES, "Esquadrão (Tab)"):
            btn = tk.Button(
                tabs,
                text=cat,
                command=lambda c=cat: self._select_category(c),
                bg="#1f6feb" if cat == self._active_category else "#21262d",
                fg="#ffffff" if cat == self._active_category else "#c9d1d9",
                relief="flat",
                padx=8,
                pady=3,
                font=("Segoe UI", 8, "bold"),
            )
            btn.pack(side="left", padx=(0, 4))
            self._tab_buttons[cat] = btn

        # Command table
        table_frame = tk.Frame(self.root, bg="#11161c", padx=12)
        table_frame.pack(fill="both", expand=True, pady=(0, 6))

        cols = ("comando", "falar", "descricao")
        self._tree = ttk.Treeview(
            table_frame,
            columns=cols,
            show="headings",
            style="Tactical.Treeview",
        )
        self._tree.heading("comando", text="Comando")
        self._tree.heading("falar", text="O que falar (exemplos)")
        self._tree.heading("descricao", text="O que faz no jogo")

        self._tree.column("comando", width=200, anchor="w")
        self._tree.column("falar", width=390, anchor="w")
        self._tree.column("descricao", width=290, anchor="w")

        vsb = ttk.Scrollbar(table_frame, orient="vertical", command=self._tree.yview)
        self._tree.configure(yscrollcommand=vsb.set)
        self._tree.pack(side="left", fill="both", expand=True)
        vsb.pack(side="right", fill="y")
        self._tree.bind("<<TreeviewSelect>>", self._on_row_select)

        # Detail footer showing all phrases for selected command
        detail = tk.Frame(self.root, bg="#161b22", padx=12, pady=8)
        detail.pack(fill="x")
        self._detail_title = tk.Label(
            detail,
            text="Dica: prefixe com 'Azul,', 'Vermelho,' ou 'Todos,' (ou 'ao meu comando' para fila)",
            bg="#161b22",
            fg="#79c0ff",
            font=("Segoe UI", 9, "bold"),
            anchor="w",
        )
        self._detail_title.pack(fill="x")
        self._detail_phrases = tk.Label(
            detail,
            text="Clique em qualquer comando acima para ver todas as variações que você pode falar.",
            bg="#161b22",
            fg="#c9d1d9",
            font=("Segoe UI", 9),
            anchor="w",
            wraplength=880,
            justify="left",
        )
        self._detail_phrases.pack(fill="x", pady=(2, 0))
        self._row_item_map: dict[str, CommandItem] = {}

    def _select_category(self, category: str) -> None:
        self._active_category = category
        for cat, btn in self._tab_buttons.items():
            active = cat == category
            btn.configure(
                bg="#1f6feb" if active else "#21262d",
                fg="#ffffff" if active else "#c9d1d9",
            )
        self._refresh_table()

    def _refresh_table(self) -> None:
        for row_id in self._tree.get_children():
            self._tree.delete(row_id)
        self._row_item_map.clear()
        if self._active_category == "Esquadrão (Tab)":
            officers = self._squad_state.get("officers", [])
            if not self._squad_state.get("available") or not officers:
                msg = self._squad_state.get("message") or "Entre em uma missão Single Player para ver o equipamento dos bots."
                self._tree.insert("", "end", values=("Esquadrão (Tab)", msg, "Aguardando missão"))
                return
            for off in officers:
                team_pt = "Azul" if off.get("team") == "Blue" else "Vermelho"
                eq = ", ".join(f"{x['label']} x{x['qty']}" for x in off.get("items", [])) or "Sem itens táticos"
                status = "Incapacitado" if off.get("dead") else "Ativo"
                self._tree.insert("", "end", values=(f"{off.get('callsign')} ({team_pt})", eq, status))
            return
        items = filter_command_items(
            self._items,
            category=self._active_category,
            query=self._search_var.get(),
        )
        for item in items:
            phrases_str = "  •  ".join(f'"{p}"' for p in item.phrases[:3])
            if len(item.phrases) > 3:
                phrases_str += f"  (+{len(item.phrases) - 3})"
            iid = self._tree.insert(
                "",
                "end",
                values=(item.title, phrases_str, item.description),
            )
            self._row_item_map[iid] = item

    def _on_row_select(self, _event: Any = None) -> None:
        sel = self._tree.selection()
        if not sel:
            return
        item = self._row_item_map.get(sel[0])
        if item is None:
            return
        self._detail_title.configure(text=f"{item.title}  —  {item.description}")
        all_p = "  •  ".join(f'"{p}"' for p in item.phrases)
        self._detail_phrases.configure(text=f"Você pode falar: {all_p}")

    def _toggle_topmost(self) -> None:
        self.root.attributes("-topmost", bool(self._topmost_var.get()))

    def _copy_web_url(self) -> None:
        if not self._web_url:
            return
        self.root.clipboard_clear()
        self.root.clipboard_append(self._web_url)
        self.post_status(last_text=f"URL copiada: {self._web_url}")

    def _open_web_url(self) -> None:
        if not self._web_url:
            return
        import webbrowser

        webbrowser.open(self._web_url)

    def _open_qr_dialog(self) -> None:
        if not self._web_url:
            return
        tk = self._tk
        dlg = tk.Toplevel(self.root)
        dlg.title("QR Code — Tablet LSPD no Celular")
        dlg.configure(bg="#11161c")
        dlg.transient(self.root)
        dlg.resizable(False, False)

        tk.Label(
            dlg,
            text="Aponte a câmera do celular (mesmo Wi-Fi):",
            bg="#11161c",
            fg="#e6edf3",
            font=("Segoe UI", 10, "bold"),
        ).pack(pady=(14, 8), padx=16)

        try:
            matrix = build_qr_matrix(self._web_url)
            n = len(matrix)
            cell = max(4, min(8, 240 // max(n, 1)))
            size = n * cell
            canvas = tk.Canvas(
                dlg,
                width=size,
                height=size,
                bg="#ffffff",
                highlightthickness=0,
            )
            canvas.pack(padx=20, pady=6)
            for r_idx, row in enumerate(matrix):
                y0 = r_idx * cell
                for c_idx, dark in enumerate(row):
                    if dark:
                        x0 = c_idx * cell
                        canvas.create_rectangle(
                            x0, y0, x0 + cell, y0 + cell, fill="#000000", outline=""
                        )
        except Exception as exc:
            tk.Label(
                dlg,
                text=f"Erro ao gerar QR Code: {exc}",
                bg="#11161c",
                fg="#f85149",
                font=("Segoe UI", 9),
            ).pack(padx=16, pady=12)

        tk.Label(
            dlg,
            text=self._web_url,
            bg="#11161c",
            fg="#79c0ff",
            font=("Consolas", 10, "bold"),
        ).pack(pady=(4, 10), padx=16)

        tk.Button(
            dlg,
            text="Fechar",
            command=dlg.destroy,
            bg="#21262d",
            fg="#e6edf3",
            relief="flat",
            padx=14,
            pady=4,
        ).pack(pady=(0, 14))

    def _open_calibration_dialog(self) -> None:
        if self._on_calibrate is None:
            return
        import threading

        tk = self._tk
        dlg = tk.Toplevel(self.root)
        dlg.title("Calibração de Voz (Interna no App)")
        dlg.geometry("480x240")
        dlg.configure(bg="#11161c")
        dlg.transient(self.root)
        dlg.grab_set()

        step_lbl = tk.Label(
            dlg,
            text="Preparando calibração do microfone...",
            bg="#11161c",
            fg="#e6edf3",
            font=("Segoe UI", 10, "bold"),
            wraplength=440,
            justify="center",
        )
        step_lbl.pack(pady=(20, 10), padx=16)

        phrase_lbl = tk.Label(
            dlg,
            text="",
            bg="#161b22",
            fg="#79c0ff",
            font=("Segoe UI", 12, "bold"),
            padx=12,
            pady=10,
            wraplength=430,
        )
        phrase_lbl.pack(fill="x", padx=20, pady=6)

        info_lbl = tk.Label(
            dlg,
            text="Isso ajusta apenas o ganho e VAD internos do app (não altera o Windows).",
            bg="#11161c",
            fg="#8b949e",
            font=("Segoe UI", 8),
            wraplength=440,
        )
        info_lbl.pack(pady=(8, 12))

        close_btn = tk.Button(
            dlg,
            text="Fechar",
            command=dlg.destroy,
            state="disabled",
            bg="#21262d",
            fg="#e6edf3",
            relief="flat",
            padx=14,
            pady=4,
        )
        close_btn.pack(pady=(0, 12))

        def _set_prompt(step_text: str, phrase_text: str) -> None:
            self.root.after(
                0,
                lambda: (
                    step_lbl.configure(text=step_text),
                    phrase_lbl.configure(text=phrase_text),
                ),
            )

        def _finish(summary: str) -> None:
            self.root.after(
                0,
                lambda: (
                    step_lbl.configure(text="Calibração concluída e salva em config.json!"),
                    phrase_lbl.configure(text=summary),
                    close_btn.configure(state="normal", bg="#238636"),
                ),
            )

        def _fail(err_msg: str) -> None:
            self.root.after(
                0,
                lambda: (
                    step_lbl.configure(text="Falha na calibração:"),
                    phrase_lbl.configure(text=err_msg),
                    close_btn.configure(state="normal", bg="#da3633"),
                ),
            )

        threading.Thread(
            target=lambda: self._on_calibrate(_set_prompt, _finish, _fail),
            daemon=True,
        ).start()

    def _toggle_mute_clicked(self) -> None:
        self._muted = not self._muted
        self._update_mute_ui()
        if self._on_toggle_mute is not None:
            self._on_toggle_mute(self._muted)

    def _update_mute_ui(self) -> None:
        if self._muted:
            self._status_badge.configure(text="MUDO", bg="#da3633")
            self._mute_btn.configure(text="Ativar Escuta")
        else:
            self._status_badge.configure(text="OUVINDO", bg="#238636")
            self._mute_btn.configure(text="Mutar Escuta")

    def post_status(
        self,
        *,
        muted: Optional[bool] = None,
        last_text: Optional[str] = None,
        action: Optional[str] = None,
        latency_ms: Optional[float] = None,
        game_focused: Optional[bool] = None,
    ) -> None:
        """Thread-safe update pushed from the recognizer thread."""
        self._events.put(
            {
                "muted": muted,
                "last_text": last_text,
                "action": action,
                "latency_ms": latency_ms,
                "game_focused": game_focused,
            }
        )

    def post_level(self, rms: float, is_speech: bool) -> None:
        """Thread-safe live microphone level update for the VU meter."""
        self._events.put({"rms": rms, "is_speech": is_speech})

    def post_squad(self, squad_state: dict[str, Any]) -> None:
        """Thread-safe squad equipment update for the Esquadrao (Tab) view."""
        self._events.put({"squad": squad_state})

    def _poll_events(self) -> None:
        while not self._events.empty():
            try:
                ev = self._events.get_nowait()
            except queue.Empty:
                break
            if ev.get("squad") is not None:
                self._squad_state = ev["squad"]
                if self._active_category == "Esquadrão (Tab)":
                    self._refresh_table()
            if ev.get("muted") is not None:
                self._muted = bool(ev["muted"])
                self._update_mute_ui()
            if ev.get("game_focused") is not None:
                focused = bool(ev["game_focused"])
                self._focus_badge.configure(
                    text="Jogo: Em Foco" if focused else "Jogo: Fora de Foco",
                    bg="#1f6feb" if focused else "#21262d",
                    fg="#ffffff" if focused else "#8b949e",
                )
            if ev.get("rms") is not None:
                level = min(1.0, max(0.0, float(ev["rms"]) * 8.0))
                width = int(round(level * 96))
                color = "#3fb950" if ev.get("is_speech") else "#484f58"
                self._vu_canvas.coords(self._vu_bar, 0, 0, width, 12)
                self._vu_canvas.itemconfigure(self._vu_bar, fill=color)
            if ev.get("last_text") is not None:
                lat = ev.get("latency_ms")
                lat_str = f" ({lat:.0f}ms)" if lat is not None else ""
                act_str = f" -> {ev['action']}" if ev.get("action") else ""
                self._last_cmd_label.configure(
                    text=f'Ultimo: "{ev["last_text"]}"{act_str}{lat_str}'
                )
        self.root.after(80, self._poll_events)

    def _handle_close(self) -> None:
        if self._on_close is not None:
            self._on_close()
        self.root.destroy()

    def run(self) -> None:
        self.root.mainloop()
