"""Entry point for the Ready or Not PT-BR offline voice command companion."""

from __future__ import annotations

import argparse
import json
import sys
import threading
import time
from pathlib import Path
from typing import Any

from .audio_fx import play_radio_ack, play_radio_muted
from .ipc_client import is_queued_command, send_direct_command
from .parser import CommandParser, ParsedCommand, normalize_text
from .recognizer import VoiceRecognizer, resolve_input_device
from .win_input import is_key_pressed, is_target_focused, send_key_sequence

APP_DIR = Path(__file__).resolve().parent.parent

_MUTE_PHRASES: frozenset[str] = frozenset(
    {"silenciar", "silenciar microfone", "mutar", "mutar microfone"}
)
_UNMUTE_PHRASES: frozenset[str] = frozenset(
    {"voltar escuta", "ativar microfone", "ativar escuta", "desmutar"}
)


class MuteKeyWatcher:
    """Edge-triggered hotkey/mouse-button watcher (e.g. MOUSE4) to toggle microphone mute."""

    def __init__(self, key_name: str | None) -> None:
        self.key_name = (key_name or "").strip() or None
        self._was_pressed = False

    def poll(self) -> bool:
        """Return True on the rising edge when the mute toggle key/button is pressed."""
        if not self.key_name:
            return False
        try:
            pressed = is_key_pressed(self.key_name)
        except Exception:
            return False
        triggered = pressed and not self._was_pressed
        self._was_pressed = pressed
        return triggered


def _configure_stdio() -> None:
    """Ensure stdout/stderr use UTF-8 and line buffering so logs flush immediately."""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            try:
                reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
            except Exception:
                pass


def play_beep(freq: int, duration_ms: int) -> None:
    """Play a non-blocking Windows confirmation beep."""

    def _beep() -> None:
        try:
            import winsound

            winsound.Beep(freq, duration_ms)
        except Exception:
            pass

    threading.Thread(target=_beep, daemon=True).start()


def load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def resolve_app_path(raw_path: str) -> Path:
    candidate = Path(raw_path)
    if candidate.is_absolute():
        return candidate
    return APP_DIR / candidate


def list_audio_devices() -> None:
    import sounddevice as sd

    print("=== Dispositivos de Audio Disponiveis ===", flush=True)
    for idx, dev in enumerate(sd.query_devices()):
        if dev["max_input_channels"] > 0:
            print(
                f"  [{idx}] {dev['name']} (canais: {dev['max_input_channels']})",
                flush=True,
            )


def handle_transcript(
    text: str,
    parser: CommandParser,
    config: dict[str, Any],
    dry_run: bool = False,
    dedup_state: dict[str, Any] | None = None,
    state: dict[str, Any] | None = None,
    latency_ms: float | None = None,
    on_status: Any = None,
) -> None:
    if not text or text == "[unk]":
        return

    confirm_beep = bool(config.get("confirm_beep", True))
    norm = normalize_text(text)

    if norm in _MUTE_PHRASES:
        if state is not None:
            state["muted"] = True
        print('[MUDO] Escuta pausada. Diga "voltar escuta" para reativar.', flush=True)
        if confirm_beep:
            play_radio_muted()
        if callable(on_status):
            on_status(muted=True, last_text=text, action="MUDO", latency_ms=latency_ms)
        return

    if norm in _UNMUTE_PHRASES:
        if state is not None:
            state["muted"] = False
        print("[ATIVO] Escuta reativada.", flush=True)
        if confirm_beep:
            play_radio_ack()
        if callable(on_status):
            on_status(muted=False, last_text=text, action="ATIVO", latency_ms=latency_ms)
        return

    if state is not None and state.get("muted"):
        return

    parsed: ParsedCommand | None = parser.parse(text)
    if parsed is None:
        print(f'[?] Nao reconhecido: "{text}"', flush=True)
        return

    dedup_now: float | None = None
    dedup_sig: tuple[str | None, str] | None = None
    if dedup_state is not None:
        dedup_now = time.monotonic()
        global_cd = float(config.get("global_cooldown_ms", 150))
        cmd_cd = float(config.get("cooldown_ms", 450))
        dedup_sig = (parsed.team, parsed.action)
        last_global = float(dedup_state.get("last_time", -1e9))
        last_sig = dedup_state.get("last_sig")
        last_sig_time = float(dedup_state.get("last_sig_time", -1e9))
        if (dedup_now - last_global) * 1000.0 < global_cd:
            return
        if dedup_sig == last_sig and (dedup_now - last_sig_time) * 1000.0 < cmd_cd:
            return

    if parsed.team == "gold":
        equipe_label = "TODOS"
    elif parsed.team:
        equipe_label = parsed.team.upper()
    else:
        equipe_label = "atual"
    keys_label = " -> ".join(parsed.keys)
    lat_label = f" ({latency_ms:.0f}ms)" if latency_ms is not None else ""
    print(
        f'[VOZ] "{text}"{lat_label} => equipe={equipe_label} | acao={parsed.action} '
        f"| teclas=[{keys_label}] ({parsed.score:.2f})",
        flush=True,
    )

    if callable(on_status):
        on_status(last_text=text, action=parsed.action, latency_ms=latency_ms)

    if dry_run:
        if dedup_state is not None and dedup_now is not None:
            dedup_state["last_time"] = dedup_now
            dedup_state["last_sig"] = dedup_sig
            dedup_state["last_sig_time"] = dedup_now
        print("      [DRY-RUN] Teclas nao enviadas.", flush=True)
        if confirm_beep:
            play_radio_ack()
        return

    require_focus = bool(config.get("require_focus", True))
    target_process = config.get("target_process", "ReadyOrNot")
    if require_focus and not is_target_focused(target_process):
        print(
            f"      [IGNORADO] Janela '{target_process}' nao esta em foco.",
            flush=True,
        )
        if confirm_beep:
            play_radio_muted()
        return

    if dedup_state is not None and dedup_now is not None:
        dedup_state["last_time"] = dedup_now
        dedup_state["last_sig"] = dedup_sig
        dedup_state["last_sig_time"] = dedup_now

    use_direct = (
        str(config.get("mode", "ue4ss")).lower() == "ue4ss"
        and str(config.get("ipc_mode", "keybind")).lower() == "direct"
    )
    if use_direct:
        queued_flag = is_queued_command(parsed)
        send_direct_command(
            team=parsed.team,
            action=parsed.action,
            queued=queued_flag,
        )
        print(
            f"      [IPC] Direto -> {parsed.team or 'atual'}|{int(queued_flag)}|{parsed.action}",
            flush=True,
        )
    else:
        hold_ms = int(config.get("key_hold_ms", 50))
        delay_ms = int(config.get("team_command_delay_ms", 60))
        send_key_sequence(parsed.keys, hold_ms=hold_ms, inter_key_delay_ms=delay_ms)
    if confirm_beep:
        play_radio_ack()


def build_arg_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        description="Comandos de voz em PT-BR (offline) para Ready or Not."
    )
    ap.add_argument(
        "--config",
        type=Path,
        default=APP_DIR / "config.json",
        help="Caminho para config.json",
    )
    ap.add_argument(
        "--commands",
        type=Path,
        default=APP_DIR / "commands_ptbr.json",
        help="Caminho para commands_ptbr.json",
    )
    ap.add_argument(
        "--dry-run",
        action="store_true",
        help="Reconhece e interpreta comandos sem enviar teclas para o Windows.",
    )
    ap.add_argument(
        "--list-devices",
        action="store_true",
        help="Lista os microfones disponiveis e sai.",
    )
    ap.add_argument(
        "--menu",
        action="store_true",
        help="Abre a janela grafica do Menu Tatico junto com o reconhecimento.",
    )
    return ap


def main(argv: list[str] | None = None) -> int:
    _configure_stdio()
    args = build_arg_parser().parse_args(argv)

    if args.list_devices:
        list_audio_devices()
        return 0

    config = load_json(args.config)
    commands_data = load_json(args.commands)

    mode = str(config.get("mode", "ue4ss"))
    threshold = float(config.get("fuzzy_threshold", 0.78))
    parser = CommandParser(commands_data, mode=mode, fuzzy_threshold=threshold)

    engine = str(config.get("engine", "faster_whisper"))
    model_path = resolve_app_path(
        str(config.get("model_path", "models/faster-whisper-small"))
    )
    vosk_model_path = resolve_app_path(
        str(config.get("vosk_model_path", "models/vosk-model-small-pt-0.3"))
    )
    ptt_key = config.get("push_to_talk_key")
    sample_rate = int(config.get("sample_rate", 16000))
    block_size = int(config.get("block_size", 2000))
    mic_device = config.get("microphone_device")

    try:
        resolved_device = resolve_input_device(mic_device, sample_rate=sample_rate)
    except ValueError as exc:
        print(f"[AVISO] {exc}. Usando microfone padrao do sistema.", flush=True)
        resolved_device = None

    try:
        recognizer = VoiceRecognizer(
            model_path=model_path,
            sample_rate=sample_rate,
            block_size=block_size,
            device=resolved_device,
            grammar_phrases=parser.get_asr_grammar_phrases(),
            engine=engine,
            vosk_model_path=vosk_model_path,
            whisper_device=str(config.get("device", "cpu")),
            compute_type=str(config.get("compute_type", "int8")),
            cpu_threads=int(config.get("cpu_threads", 4)),
            language=str(config.get("language", "pt")),
            beam_size=int(config.get("beam_size", 1)),
            initial_prompt=parser.get_asr_hints(),
            vad_config=config.get("vad"),
            cooldown_ms=config.get("cooldown_ms"),
            input_gain=float(config.get("input_gain", 1.0)),
        )
    except FileNotFoundError as exc:
        print(f"[ERRO] {exc}", file=sys.stderr, flush=True)
        return 1

    teams_count = len(commands_data.get("teams", {}))
    cmds_count = len(commands_data.get("commands", {}))
    total_phrases = sum(
        len(entry.get("phrases", []))
        for section in ("teams", "commands")
        for entry in commands_data.get(section, {}).values()
    )

    ptt_desc = f"Push-to-Talk ({ptt_key})" if ptt_key else "Continuo (sempre ativo)"
    mute_key = config.get("mute_toggle_key")
    focus_desc = (
        config.get("target_process", "ReadyOrNot")
        if config.get("require_focus", True)
        else "Desativado"
    )

    backend = getattr(recognizer, "_backend", None)
    backend_dev = getattr(backend, "device", None)
    backend_compute = getattr(backend, "compute_type", None)
    if backend_dev and backend_compute:
        engine_label = f"{recognizer.engine_name} ({str(backend_dev).upper()} {backend_compute})"
    elif backend_dev:
        engine_label = f"{recognizer.engine_name} ({str(backend_dev).upper()})"
    else:
        engine_label = recognizer.engine_name

    print("==================================================", flush=True)
    print("  Ready or Not - Comandos de Voz PT-BR (Offline)  ", flush=True)
    print("==================================================", flush=True)
    print(f"  Motor:      {engine_label}", flush=True)
    print(f"  Modo:       {mode}", flush=True)
    print(f"  Captura:    {ptt_desc}", flush=True)
    if mute_key:
        print(f"  Atalho Mute:{mute_key}", flush=True)
    print(f"  Foco alvo:  {focus_desc}", flush=True)
    print(f"  Equipes:    {teams_count}", flush=True)
    print(f"  Comandos:   {cmds_count}", flush=True)
    print(f"  Frases:     {total_phrases}", flush=True)
    if args.dry_run:
        print("  [AVISO] Modo DRY-RUN ativo (sem envio de teclas)", flush=True)
    print("--------------------------------------------------", flush=True)
    print("Ouvindo... Pressione Ctrl+C para encerrar.", flush=True)

    dedup_state: dict[str, Any] = {}
    app_state: dict[str, Any] = {
        "muted": False,
        "last_command": "Aguardando comando...",
        "latency_ms": None,
    }
    import sounddevice as sd

    if args.menu:
        from .calibration import (
            CALIBRATION_PHRASES,
            apply_calibration_to_config,
            apply_calibration_to_recognizer,
            compute_calibration_profile,
            record_audio_window,
        )
        from .menu_ui import TacticalMenuWindow
        from .web_panel import MobileWebPanelServer

        stop_event = threading.Event()
        menu_win_ref: dict[str, Any] = {"win": None}

        def _on_toggle_mute(new_muted: bool) -> None:
            app_state["muted"] = new_muted
            if bool(config.get("confirm_beep", True)):
                (play_radio_muted if new_muted else play_radio_ack)()

        def _web_toggle_mute() -> bool:
            new_muted = not bool(app_state.get("muted", False))
            _on_toggle_mute(new_muted)
            if menu_win_ref["win"] is not None:
                menu_win_ref["win"].post_status(muted=new_muted)
            return new_muted

        def _trigger_by_id(entry_id: str) -> tuple[bool, str]:
            entry = commands_data.get("teams", {}).get(entry_id) or commands_data.get("commands", {}).get(entry_id)
            if not entry:
                return False, f"Comando '{entry_id}' não encontrado"
            keys = entry.get("vanilla_keys") if mode == "vanilla" and "vanilla_keys" in entry else entry.get("keys", [])
            if not keys:
                return False, f"Sem teclas para '{entry_id}'"
            if args.dry_run:
                app_state["last_command"] = f"[CELULAR DRY-RUN] {entry_id}"
                if menu_win_ref["win"] is not None:
                    menu_win_ref["win"].post_status(last_text=f"[Celular] {entry_id}", action=entry_id)
                return True, f"Dry-run: {entry_id}"
            require_focus = bool(config.get("require_focus", True))
            target_proc = config.get("target_process", "ReadyOrNot")
            if require_focus and not is_target_focused(target_proc):
                if bool(config.get("confirm_beep", True)):
                    play_radio_muted()
                return False, f"Abra o {target_proc} primeiro"
            if str(mode).lower() == "ue4ss" and str(config.get("ipc_mode", "keybind")).lower() == "direct":
                if entry_id in ("gold", "blue", "red"):
                    send_direct_command(team=entry_id, action="select_team", queued=False)
                    print(f"      [IPC] Celular -> {entry_id}|0|select_team", flush=True)
                else:
                    send_direct_command(team=None, action=entry_id, queued=False)
                    print(f"      [IPC] Celular -> atual|0|{entry_id}", flush=True)
            else:
                hold_ms = int(config.get("key_hold_ms", 50))
                delay_ms = int(config.get("team_command_delay_ms", 60))
                send_key_sequence(list(keys), hold_ms=hold_ms, inter_key_delay_ms=delay_ms)
            if bool(config.get("confirm_beep", True)):
                play_radio_ack()
            app_state["last_command"] = f"[Celular] {entry_id}"
            if menu_win_ref["win"] is not None:
                menu_win_ref["win"].post_status(last_text=f"[Celular] {entry_id}", action=entry_id)
            return True, f"Enviado: {entry_id}"

        web_url: str | None = None
        web_server: MobileWebPanelServer | None = None
        web_port = int(config.get("web_panel_port", 8765))
        if web_port > 0:
            try:
                web_server = MobileWebPanelServer(
                    commands_data=commands_data,
                    get_status=lambda: {
                        "muted": bool(app_state.get("muted", False)),
                        "last_command": app_state.get("last_command"),
                        "latency_ms": app_state.get("latency_ms"),
                        "engine": engine_label,
                        "game_focused": is_target_focused(config.get("target_process", "ReadyOrNot")),
                    },
                    on_toggle_mute=_web_toggle_mute,
                    on_trigger_command=_trigger_by_id,
                    port=web_port,
                )
                web_url = web_server.start()
                print(f"  Painel Celular: {web_url}", flush=True)
            except OSError as exc:
                print(f"[AVISO] Painel web indisponivel na porta {web_port}: {exc}", flush=True)

        def _run_calibration(set_prompt: Any, finish: Any, fail: Any) -> None:
            prev_muted = bool(app_state.get("muted", False))
            app_state["muted"] = True
            try:
                set_prompt("Passo 1/4: Fique em silêncio por 2 segundos...", "(Medindo ruído ambiente)")
                noise = record_audio_window(resolved_device, 2.0, sample_rate=sample_rate)
                speech_samples = []
                total = len(CALIBRATION_PHRASES)
                for idx, phrase in enumerate(CALIBRATION_PHRASES, start=1):
                    set_prompt(f"Passo {idx + 1}/4: Fale normalmente agora (3s):", f'"{phrase}"')
                    speech_samples.append(record_audio_window(resolved_device, 3.0, sample_rate=sample_rate))
                result = compute_calibration_profile(noise, speech_samples)
                apply_calibration_to_config(args.config, result)
                apply_calibration_to_recognizer(recognizer, result)
                finish(result.summary_ptbr())
            except Exception as exc:
                fail(str(exc))
            finally:
                app_state["muted"] = prev_muted

        menu_win = TacticalMenuWindow(
            commands_data=commands_data,
            engine_label=engine_label,
            initial_muted=False,
            on_toggle_mute=_on_toggle_mute,
            on_close=stop_event.set,
            web_url=web_url,
            on_calibrate=_run_calibration,
        )
        menu_win_ref["win"] = menu_win

        def _on_menu_status(
            *,
            muted: bool | None = None,
            last_text: str | None = None,
            action: str | None = None,
            latency_ms: float | None = None,
        ) -> None:
            if muted is not None:
                app_state["muted"] = muted
            if last_text is not None:
                app_state["last_command"] = f'"{last_text}"' + (f" -> {action}" if action else "")
            if latency_ms is not None:
                app_state["latency_ms"] = latency_ms
            menu_win.post_status(
                muted=muted,
                last_text=last_text,
                action=action,
                latency_ms=latency_ms,
            )

        last_level_emit = [0.0]
        mute_watcher = MuteKeyWatcher(mute_key)

        def _on_level(rms: float, is_speech: bool) -> None:
            if mute_watcher.poll():
                new_muted = _web_toggle_mute()
                print(
                    f"[MUTE] Microfone {'MUTADO' if new_muted else 'ATIVADO'} via {mute_key}",
                    flush=True,
                )
            now = time.monotonic()
            if now - last_level_emit[0] >= 0.08:
                last_level_emit[0] = now
                menu_win.post_level(rms, is_speech)
                menu_win.post_status(
                    game_focused=is_target_focused(config.get("target_process", "ReadyOrNot"))
                )

        def _run_loop() -> None:
            try:
                recognizer.run(
                    on_text=lambda text: handle_transcript(
                        text,
                        parser,
                        config,
                        dry_run=args.dry_run,
                        dedup_state=dedup_state,
                        state=app_state,
                        latency_ms=getattr(recognizer, "last_latency_ms", None),
                        on_status=_on_menu_status,
                    ),
                    push_to_talk_key=ptt_key,
                    stop_check=stop_event.is_set,
                    on_level=_on_level,
                )
            except sd.PortAudioError as exc:
                msg = f"Erro de audio: {exc}"
                print(f"[ERRO] Falha ao abrir dispositivo de audio: {exc}", file=sys.stderr, flush=True)
                menu_win.post_status(last_text=msg, latency_ms=None)
                stop_event.set()
            except Exception as exc:
                import traceback
                traceback.print_exc()
                menu_win.post_status(last_text=f"Erro inesperado: {exc}", latency_ms=None)
                stop_event.set()

        worker = threading.Thread(target=_run_loop, daemon=True)
        worker.start()
        try:
            menu_win.run()
        except KeyboardInterrupt:
            stop_event.set()
            print("\n[SAINDO] Encerrado pelo usuario.", flush=True)
        stop_event.set()
        if web_server is not None:
            web_server.stop()
        return 0

    try:
        recognizer.run(
            on_text=lambda text: handle_transcript(
                text,
                parser,
                config,
                dry_run=args.dry_run,
                dedup_state=dedup_state,
                state=app_state,
                latency_ms=getattr(recognizer, "last_latency_ms", None),
            ),
            push_to_talk_key=ptt_key,
        )
    except KeyboardInterrupt:
        print("\n[SAINDO] Encerrado pelo usuario.", flush=True)
    except sd.PortAudioError as exc:
        print(f"[ERRO] Falha ao abrir dispositivo de audio: {exc}", file=sys.stderr, flush=True)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
