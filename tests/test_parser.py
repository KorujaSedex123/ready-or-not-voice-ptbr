"""Unit tests for PT-BR voice command normalization and multi-layer intent parsing."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT_DIR = Path(__file__).resolve().parent.parent
VOICE_APP_DIR = ROOT_DIR / "voice_app"
COMMANDS_JSON = VOICE_APP_DIR / "commands_ptbr.json"
CONFIG_JSON = VOICE_APP_DIR / "config.json"

if str(VOICE_APP_DIR) not in sys.path:
    sys.path.insert(0, str(VOICE_APP_DIR))

from src.parser import (
    FILLER_WORDS,
    CommandParser,
    ParsedCommand,
    normalize_text,
    strip_fillers,
)


@pytest.fixture(scope="module")
def parser() -> CommandParser:
    return CommandParser.from_file(COMMANDS_JSON, mode="ue4ss", fuzzy_threshold=0.78)


@pytest.fixture(scope="module")
def vanilla_parser() -> CommandParser:
    return CommandParser.from_file(COMMANDS_JSON, mode="vanilla", fuzzy_threshold=0.78)


class TestNormalization:
    def test_normalize_accents_and_punctuation(self) -> None:
        assert normalize_text("Mãos ao alto, polícia!") == "maos ao alto policia"
        assert normalize_text("Lançar gás lacrimogêneo.") == "lancar gas lacrimogeneo"
        assert normalize_text("Calçar porta; atenção!") == "calcar porta atencao"
        assert normalize_text("  Segurar   posição  ") == "segurar posicao"

    def test_normalize_empty(self) -> None:
        assert normalize_text("") == ""
        assert normalize_text("   ...   ") == ""

    def test_strip_fillers(self) -> None:
        norm = normalize_text("Por favor, equipe azul, invadir agora!")
        assert strip_fillers(norm) == "equipe azul invadir"


class TestTeamParsing:
    @pytest.mark.parametrize(
        ("phrase", "expected_team", "expected_key"),
        [
            ("todos", "gold", ["F13"]),
            ("todo mundo", "gold", ["F13"]),
            ("equipe toda", "gold", ["F13"]),
            ("geral", "gold", ["F13"]),
            ("pessoal", "gold", ["F13"]),
            ("esquadrão", "gold", ["F13"]),
            ("ouro", "gold", ["F13"]),
            ("dourado", "gold", ["F13"]),
            ("azul", "blue", ["F14"]),
            ("equipe azul", "blue", ["F14"]),
            ("vermelho", "red", ["F15"]),
            ("vermelha", "red", ["F15"]),
            ("equipe vermelha", "red", ["F15"]),
        ],
    )
    def test_standalone_team_selection(
        self,
        parser: CommandParser,
        phrase: str,
        expected_team: str,
        expected_key: list[str],
    ) -> None:
        result = parser.parse(phrase)
        assert result is not None
        assert isinstance(result, ParsedCommand)
        assert result.team == expected_team
        assert result.action == "select_team"
        assert result.command_id == "select_team"
        assert result.keys == expected_key
        assert result.confidence == result.score
        assert result.raw_text == phrase


class TestCommandParsingWithAccentsAndWithout:
    @pytest.mark.parametrize(
        ("with_accents", "without_accents", "expected_action", "expected_keys"),
        [
            ("avançar", "avancar", "move_to", ["F18"]),
            ("segurar posição", "segurar posicao", "hold", ["F17"]),
            ("mãos ao alto", "maos ao alto", "yell_compliance", ["Shift+F24"]),
            ("polícia", "policia", "yell_compliance", ["Shift+F24"]),
            ("no chão", "no chao", "yell_compliance", ["Shift+F24"]),
            ("calçar porta", "calcar porta", "wedge_door", ["F24"]),
            ("lançar gás", "lancar gas", "deploy_gas", ["Shift+F19"]),
            ("gás lacrimogêneo", "gas lacrimogeneo", "deploy_gas", ["Shift+F19"]),
            ("coletar evidências", "coletar evidencias", "collect_evidence", ["Alt+F20"]),
            ("cobrir área", "cobrir area", "cover", ["F19"]),
        ],
    )
    def test_accents_and_no_accents_equivalent(
        self,
        parser: CommandParser,
        with_accents: str,
        without_accents: str,
        expected_action: str,
        expected_keys: list[str],
    ) -> None:
        res_acc = parser.parse(with_accents)
        res_no_acc = parser.parse(without_accents)
        assert res_acc is not None
        assert res_no_acc is not None
        assert res_acc.action == expected_action
        assert res_no_acc.action == expected_action
        assert res_acc.keys == expected_keys
        assert res_no_acc.keys == expected_keys
        assert res_acc.team is None
        assert res_no_acc.team is None


class TestTeamPrefixedAndMidSentenceCommands:
    @pytest.mark.parametrize(
        ("phrase", "expected_team", "expected_action", "expected_keys"),
        [
            ("azul reagrupar", "blue", "fall_in", ["F14", "F16"]),
            ("equipe azul invadir com flash", "blue", "breach_flash", ["F14", "Shift+F14"]),
            ("vermelho segurar posição", "red", "hold", ["F15", "F17"]),
            ("equipe vermelha checar armadilhas", "red", "check_traps", ["F15", "F21"]),
            ("todos destrancar porta", "gold", "pick_lock", ["F13", "F23"]),
            ("todos algemar", "gold", "restrain", ["F13", "Shift+F21"]),
            ("reagrupar equipe azul", "blue", "fall_in", ["F14", "F16"]),
            ("por favor equipe toda limpar área agora", "gold", "search_secure", ["F13", "Shift+F22"]),
            ("pessoal vem comigo", "gold", "fall_in", ["F13", "F16"]),
            ("geral invade com flash", "gold", "breach_flash", ["F13", "Shift+F14"]),
            ("manda o azul invadir", "blue", "breach_clear", ["F14", "Shift+F13"]),
            ("equipe vermelha cobre aqui", "red", "cover", ["F15", "F19"]),
            ("invade azul com flash", "blue", "breach_flash", ["F14", "Shift+F14"]),
        ],
    )
    def test_team_plus_command(
        self,
        parser: CommandParser,
        phrase: str,
        expected_team: str,
        expected_action: str,
        expected_keys: list[str],
    ) -> None:
        result = parser.parse(phrase)
        assert result is not None
        assert result.team == expected_team
        assert result.action == expected_action
        assert result.keys == expected_keys


class TestAll50KeybindsContract:
    @pytest.mark.parametrize(
        ("phrase", "expected_action", "expected_keys"),
        [
            ("vem comigo", "fall_in", ["F16"]),
            ("fica aqui", "hold", ["F17"]),
            ("avançar", "move_to", ["F18"]),
            ("cobrir área", "cover", ["F19"]),
            ("alinha na porta", "stack_up", ["F20"]),
            ("olha armadilha", "check_traps", ["F21"]),
            ("desarmar armadilha", "disarm_trap", ["F22"]),
            ("destrancar porta", "pick_lock", ["F23"]),
            ("calçar porta", "wedge_door", ["F24"]),
            ("invadir e limpar", "breach_clear", ["Shift+F13"]),
            ("entrar com flash", "breach_flash", ["Shift+F14"]),
            ("entrar com gás", "breach_gas", ["Shift+F15"]),
            ("c2 e flash", "breach_c2_flash", ["Shift+F16"]),
            ("escopeta e flash", "breach_shotgun_flash", ["Shift+F17"]),
            ("joga flash", "deploy_flash", ["Shift+F18"]),
            ("joga gás", "deploy_gas", ["Shift+F19"]),
            ("joga stinger", "deploy_stinger", ["Shift+F20"]),
            ("algemar", "restrain", ["Shift+F21"]),
            ("limpar área", "search_secure", ["Shift+F22"]),
            ("invadir com stinger", "breach_stinger", ["Shift+F23"]),
            ("mãos na cabeça", "yell_compliance", ["Shift+F24"]),
            ("abre a porta", "open_door", ["Ctrl+F13"]),
            ("fecha a porta", "close_door", ["Ctrl+F14"]),
            ("passa o espelho", "mirror_door", ["Ctrl+F15"]),
            ("checar contatos", "check_contacts", ["Ctrl+F16"]),
            ("tira o calço", "remove_wedge", ["Ctrl+F17"]),
            ("desarmar bomba", "disarm_standalone_trap", ["Ctrl+F18"]),
            ("aríete na porta", "breach_ram", ["Ctrl+F19"]),
            ("aríete e flash", "breach_ram_flash", ["Ctrl+F20"]),
            ("invade com c2", "breach_c2", ["Ctrl+F21"]),
            ("c2 e stinger", "breach_c2_stinger", ["Ctrl+F22"]),
            ("c2 e gás", "breach_c2_gas", ["Ctrl+F23"]),
            ("invade com escopeta", "breach_shotgun", ["Ctrl+F24"]),
            ("escopeta e stinger", "breach_shotgun_stinger", ["Alt+F13"]),
            ("abre e joga flash", "breach_open_flash", ["Alt+F14"]),
            ("alinha na esquerda", "stack_up_left", ["Alt+F15"]),
            ("alinha na direita", "stack_up_right", ["Alt+F16"]),
            ("alinha dividido", "stack_up_split", ["Alt+F17"]),
            ("formação diamante", "fall_in_diamond", ["Alt+F18"]),
            ("formação em cunha", "fall_in_wedge", ["Alt+F19"]),
            ("coletar evidências", "collect_evidence", ["Alt+F20"]),
            ("reportar alvo", "report_target", ["Alt+F21"]),
            ("bastão luminoso", "drop_chemlight", ["Alt+F22"]),
            ("puxar escudo", "deploy_shield", ["Alt+F23"]),
            ("virar de costas", "turn_around", ["Alt+F24"]),
            ("executar fila", "execute_queued", ["Ctrl+Shift+F13"]),
            ("cancelar fila", "clear_queued", ["Ctrl+Shift+F14"]),
        ],
    )
    def test_all_47_tactical_commands(
        self,
        parser: CommandParser,
        phrase: str,
        expected_action: str,
        expected_keys: list[str],
    ) -> None:
        result = parser.parse(phrase)
        assert result is not None
        assert result.action == expected_action
        assert result.command_id == expected_action
        assert result.keys == expected_keys

    def test_100_percent_round_trip_for_all_phrases_and_asr_phrases(
        self, parser: CommandParser
    ) -> None:
        data = json.loads(COMMANDS_JSON.read_text(encoding="utf-8"))
        assert len(data["teams"]) == 3
        assert len(data["commands"]) == 67

        for team_id, entry in data["teams"].items():
            for field in ("phrases", "asr_phrases"):
                for phrase in entry.get(field, []):
                    res = parser.parse(phrase)
                    assert res is not None, f"Failed {team_id}.{field}: {phrase!r}"
                    assert res.team == team_id, f"Wrong team for {phrase!r}: {res}"
                    assert res.action == "select_team"

        for cmd_id, entry in data["commands"].items():
            for field in ("phrases", "asr_phrases"):
                for phrase in entry.get(field, []):
                    res = parser.parse(phrase)
                    assert res is not None, f"Failed {cmd_id}.{field}: {phrase!r}"
                    assert res.action == cmd_id, (
                        f"Wrong action for {cmd_id}.{field} {phrase!r}: got {res.action}"
                    )


class TestPhoneticsAndConjugations:
    @pytest.mark.parametrize(
        ("phrase", "expected_action"),
        [
            ("invade com xotgan", "breach_shotgun"),
            ("joga estinger", "deploy_stinger"),
            ("invade com istinger", "breach_stinger"),
            ("c dois e flash", "breach_c2_flash"),
            ("se dois e flash", "breach_c2_flash"),
            ("s2 e flash", "breach_c2_flash"),
            ("joga flashe", "deploy_flash"),
            ("joga fleche", "deploy_flash"),
            ("briche", "breach_clear"),
            ("miror", "mirror_door"),
            ("optiuand", "mirror_door"),
            ("steque ap", "stack_up"),
            ("fal in", "fall_in"),
            ("xilde", "deploy_shield"),
            ("quemilaite", "drop_chemlight"),
        ],
    )
    def test_phonetic_loanwords(
        self, parser: CommandParser, phrase: str, expected_action: str
    ) -> None:
        res = parser.parse(phrase)
        assert res is not None
        assert res.action == expected_action

    @pytest.mark.parametrize(
        ("phrase", "expected_action"),
        [
            ("invadam", "breach_clear"),
            ("invada", "breach_clear"),
            ("cubra", "cover"),
            ("algemem", "restrain"),
            ("limpem a sala", "breach_clear"),
            ("limpem a área", "search_secure"),
            ("abra a porta", "open_door"),
            ("feche a porta", "close_door"),
            ("jogue flash", "deploy_flash"),
            ("segure", "hold"),
            ("avance", "move_to"),
            ("arrombe", "pick_lock"),
            ("prenda", "restrain"),
            ("reporte", "report_target"),
            ("colete evidencia", "collect_evidence"),
            ("pegue evidencia", "collect_evidence"),
        ],
    )
    def test_verb_conjugations(
        self, parser: CommandParser, phrase: str, expected_action: str
    ) -> None:
        res = parser.parse(phrase)
        assert res is not None, f"Failed to parse conjugation {phrase!r}"
        assert res.action == expected_action


class TestDisambiguationFuzzyAndUnknown:
    def test_fuzzy_match(self, parser: CommandParser) -> None:
        result = parser.parse("invadir com flsh")
        assert result is not None
        assert result.action == "breach_flash"
        assert result.keys == ["Shift+F14"]
        assert 0.78 <= result.score < 1.0

    def test_disambiguation_and_protected_phrases(self, parser: CommandParser) -> None:
        assert parser.parse("invade com gas").action == "breach_gas"
        assert parser.parse("invade com gas").action != "breach_flash"
        assert parser.parse("alinha na esquerda").action == "stack_up_left"
        assert parser.parse("alinha na direita").action == "stack_up_right"
        assert parser.parse("em posicao").action == "stack_up"
        assert parser.parse("no chao").action == "yell_compliance"
        todo = parser.parse("todo mundo no chao")
        assert todo is not None
        assert todo.team is None
        assert todo.action == "yell_compliance"

    @pytest.mark.parametrize(
        "unknown",
        [
            "",
            "   ",
            "[unk]",
            "[unk] [unk]",
            "banana voadora",
            "abracadabra xyz",
            "quero pedir uma pizza",
            "oi tudo bem",
            "bom dia",
            "para de atirar",
            "recarregando",
            "sem flash",
        ],
    )
    def test_unknown_and_negative_chatter_return_none(
        self, parser: CommandParser, unknown: str
    ) -> None:
        assert parser.parse(unknown) is None

    def test_vanilla_mode_uses_vanilla_keys(self, vanilla_parser: CommandParser) -> None:
        res = vanilla_parser.parse("equipe azul reagrupar")
        assert res is not None
        assert res.team == "blue"
        assert res.action == "fall_in"
        assert res.keys == ["F6", "Z", "1"]

    def test_grammar_phrases_contains_unk_and_asr_hints(
        self, parser: CommandParser
    ) -> None:
        grammar = parser.get_grammar_phrases()
        assert grammar[-1] == "[unk]"
        assert "invadir com flash" in grammar
        assert "equipe azul" in grammar
        assert "todos" in grammar
        # Accented PT-BR preserved for Vosk lexicon
        assert "avança" in grammar
        assert "mãos na cabeça" in grammar

        combo_grammar = parser.get_asr_grammar_phrases(include_team_combos=True)
        assert combo_grammar[-1] == "[unk]"
        assert "equipe azul invadir com flash" in combo_grammar

        hints = parser.get_asr_hints()
        assert isinstance(hints, str)
        assert "Ready or Not" in hints
        assert "flashbang" in hints.lower()

    def test_config_confirm_beep_and_block_size(self) -> None:
        cfg = json.loads(CONFIG_JSON.read_text(encoding="utf-8"))
        assert cfg["confirm_beep"] is True
        assert cfg["block_size"] == 2000


class TestIteration2HardeningAndGaps:
    def test_all_filler_words_alone_return_none(self, parser: CommandParser) -> None:
        for filler in sorted(FILLER_WORDS):
            assert parser.parse(filler) is None, f"Filler {filler!r} triggered command"
        assert parser.parse("por favor agora entao") is None

    @pytest.mark.parametrize(
        "chatter",
        [
            "porta",
            "porta fechada",
            "porta aberta",
            "armado",
            "seguro",
            "escuro",
            "aberta",
            "fechada",
            "aberto",
            "fechado",
            "como",
            "calma",
            "calma ai",
            "arma",
            "fora",
            "pente",
            "para la",
            "para aqui",
            "vai",
            "outro",
            "todo",
            "pessoa",
            "outro dia",
            "todo dia",
            "pessoa entrando",
        ],
    )
    def test_common_ptbr_words_and_participles_return_none(
        self, parser: CommandParser, chatter: str
    ) -> None:
        assert parser.parse(chatter) is None

    def test_parar_pare_parem_still_resolve_hold(self, parser: CommandParser) -> None:
        for phrase in ("parar", "pare", "parem"):
            res = parser.parse(phrase)
            assert res is not None
            assert res.action == "hold"
            assert res.keys == ["F17"]

    @pytest.mark.parametrize(
        "phrase",
        [
            "todo mundo no chao",
            "todo mundo no chao por favor",
            "todo mundo no chao agora",
            "ei todo mundo no chao",
            "por favor todo mundo no chao agora",
        ],
    )
    def test_todo_mundo_no_chao_with_fillers_preserves_team_none(
        self, parser: CommandParser, phrase: str
    ) -> None:
        res = parser.parse(phrase)
        assert res is not None
        assert res.team is None
        assert res.action == "yell_compliance"
        assert res.keys == ["Shift+F24"]

    def test_disarm_standalone_trap_vs_disarm_trap(self, parser: CommandParser) -> None:
        for standalone in (
            "desarma armadilha isolada",
            "desarmar armadilha isolada",
            "desarma armadilha solta",
        ):
            res = parser.parse(standalone)
            assert res is not None
            assert res.action == "disarm_standalone_trap"
            assert res.keys == ["Ctrl+F18"]

        for door_trap in ("desarma armadilha", "desarma armadilha da porta"):
            res = parser.parse(door_trap)
            assert res is not None
            assert res.action == "disarm_trap"
            assert res.keys == ["F22"]

    @pytest.mark.parametrize(
        ("phrase", "expected_team", "expected_action"),
        [
            ("detona c2", None, "breach_c2"),
            ("arromba com c2", None, "breach_c2"),
            ("arromba com escopeta", None, "breach_shotgun"),
            ("arromba com ariete", None, "breach_ram"),
            ("ce 2 com gas", None, "breach_c2_gas"),
            ("se 2 com flash", None, "breach_c2_flash"),
            ("passa optiwandi", None, "mirror_door"),
            ("optiuand na porta", None, "mirror_door"),
            ("passa a camera", None, "mirror_door"),
            ("puxa o xilde", None, "deploy_shield"),
            ("xilde na frente", None, "deploy_shield"),
            ("flashe na sala", None, "deploy_flash"),
            ("fal in diamante", None, "fall_in_diamond"),
            ("bota o wedge", None, "wedge_door"),
            ("chuta a porta", None, "breach_kick"),
            ("usa o taser", None, "deploy_taser"),
            ("spray de pimenta", None, "deploy_pepperspray"),
            ("usa pepperball", None, "deploy_pepperball"),
            ("usa beanbag", None, "deploy_beanbag"),
            ("coronhada", None, "melee_target"),
            ("fatiar porta", None, "scan_slice"),
            ("olhada rapida", None, "scan_snap"),
            ("guarda o escudo", None, "holster_shield"),
            ("vasculha essa sala", None, "search_secure_room"),
            ("manda sair", None, "move_to_exit"),
            ("chuta com flash", None, "breach_kick_flash"),
            ("ariete e stinger", None, "breach_ram_stinger"),
            ("ariete e gas", None, "breach_ram_gas"),
            ("escopeta e gas", None, "breach_shotgun_gas"),
            ("eu lidero", None, "breach_leader"),
            ("abre e joga stinger", None, "breach_open_stinger"),
            ("abre e joga gas", None, "breach_open_gas"),
            ("coleta arma do chao", None, "collect_evidence"),
            ("equipe azul vai pra esquerda", "blue", "stack_up_left"),
            ("equipe azul vai para esquerda", "blue", "stack_up_left"),
            ("equipe vermelha vai pra direita", "red", "stack_up_right"),
            ("vai la", None, "move_to"),
            ("fala pro vermelho avancar", "red", "move_to"),
        ],
    )
    def test_natural_phrasing_and_phonetic_gaps_closed(
        self,
        parser: CommandParser,
        phrase: str,
        expected_team: str | None,
        expected_action: str,
    ) -> None:
        res = parser.parse(phrase)
        assert res is not None, f"Failed to parse {phrase!r}"
        assert res.team == expected_team
        assert res.action == expected_action
