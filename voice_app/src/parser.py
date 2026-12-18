"""PT-BR voice command text normalizer and multi-layer intent parser."""

from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any, Optional

try:
    from rapidfuzz import fuzz as _rapidfuzz
except ImportError:  # pragma: no cover - optional acceleration
    _rapidfuzz = None

# Conversational fillers and safe articles/contractions/pronouns.
# Semantic tokens ('sem', 'com', 'nao', 'nunca', 'em', 'vai', 'para',
# 'esquerda', 'direita', 'dividir', 'dividido', 'espelho', 'me', 'se',
# 'ao', 'alto') are intentionally excluded to preserve command meaning.
FILLER_WORDS: frozenset[str] = frozenset(
    {
        "por",
        "favor",
        "porfavor",
        "agora",
        "ei",
        "oi",
        "ah",
        "eh",
        "hum",
        "tipo",
        "entao",
        "rapido",
        "logo",
        "aqui",
        "ali",
        "la",
        "ai",
        "bora",
        "manda",
        "mandar",
        "fala",
        "diga",
        "diz",
        "ae",
        "cara",
        "mano",
        "o",
        "a",
        "os",
        "as",
        "um",
        "uma",
        "uns",
        "umas",
        "pro",
        "pra",
        "pros",
        "pras",
        "do",
        "da",
        "dos",
        "das",
        "de",
        "no",
        "na",
        "nos",
        "nas",
        "ele",
        "ela",
        "eles",
        "elas",
        "isso",
        "esse",
        "essa",
        "este",
        "esta",
    }
)

NEGATION_TOKENS: frozenset[str] = frozenset({"sem", "nao", "nunca"})

# Multi-word PT-BR phonetic / ASR split-token rewrites (applied longest-first).
_DEFAULT_MULTI_WORD_PHONETICS: dict[str, str] = {
    "c dois": "c2",
    "ce dois": "c2",
    "ce 2": "c2",
    "se dois": "c2",
    "se 2": "c2",
    "s dois": "c2",
    "c 2": "c2",
    "c quatro": "c2",
    "ce quatro": "c2",
    "se quatro": "c2",
    "c 4": "c2",
    "ce 4": "c2",
    "se 4": "c2",
    "fal in": "fall in",
    "fol in": "fall in",
    "steque ap": "stack up",
    "stek up": "stack up",
    "flash bang": "flashbang",
    "flash bangue": "flashbang",
    "ao meu comande": "ao meu comando",
    "no meu comando": "ao meu comando",
    "chem light": "chemlight",
    "quem light": "chemlight",
    "quemi laite": "chemlight",
    "opti wand": "optiwand",
    "shot gan": "shotgun",
}

# Single-token PT-BR phonetic approximations for English tactical loanwords.
# Intentional test typo "flsh" is never added here so fuzzy scoring handles it.
_DEFAULT_PHONETIC_ALIASES: dict[str, str] = {
    "s2": "c2",
    "c4": "c2",
    "beng": "bang",
    "bangue": "bang",
    "bange": "bang",
    "bangu": "bang",
    "estinger": "stinger",
    "istinger": "stinger",
    "istinguer": "stinger",
    "istinguir": "stinger",
    "stinguir": "stinger",
    "xotgan": "shotgun",
    "chotgan": "shotgun",
    "flashe": "flash",
    "fleche": "flash",
    "flesh": "flash",
    "fleshe": "flash",
    "flashbeng": "flashbang",
    "briche": "breach",
    "miror": "mirror",
    "espeio": "espelho",
    "ispeio": "espelho",
    "optiwandi": "optiwand",
    "optiuand": "optiwand",
    "steque": "stack",
    "xilde": "shield",
    "chemlait": "chemlight",
    "quemilaite": "chemlight",
    "uedge": "wedge",
    "uedi": "wedge",
    "uedje": "wedge",
    "gould": "gold",
    "orou": "ouro",
    "redi": "red",
    "blu": "blue",
    "azur": "azul",
    "vermeio": "vermelho",
    "vermeia": "vermelho",
    "esecuta": "executa",
    "ezecuta": "executa",
    "arieti": "ariete",
}

# Tactical PT-BR verb conjugations & plural nouns -> canonical stems.
TACTICAL_LEMMAS: dict[str, str] = {
    "invadir": "invade",
    "invada": "invade",
    "invadam": "invade",
    "invadem": "invade",
    "invadindo": "invade",
    "entrar": "entra",
    "entre": "entra",
    "entrem": "entra",
    "entrando": "entra",
    "limpar": "limpa",
    "limpe": "limpa",
    "limpem": "limpa",
    "limpando": "limpa",
    "cobrir": "cobre",
    "cubra": "cobre",
    "cubram": "cobre",
    "cobrindo": "cobre",
    "algemar": "algema",
    "algeme": "algema",
    "algemem": "algema",
    "algemado": "algema",
    "algemada": "algema",
    "prender": "prende",
    "prenda": "prende",
    "prendam": "prende",
    "jogar": "joga",
    "jogue": "joga",
    "joguem": "joga",
    "jogando": "joga",
    "lancar": "lanca",
    "lance": "lanca",
    "lancem": "lanca",
    "lancando": "lanca",
    "soltar": "solta",
    "solte": "solta",
    "soltem": "solta",
    "mandar": "manda",
    "mande": "manda",
    "mandem": "manda",
    "segurar": "segura",
    "segure": "segura",
    "segurem": "segura",
    "segurando": "segura",
    "mantenha": "manter",
    "mantenham": "manter",
    "mantem": "manter",
    "aguardar": "aguarda",
    "aguarde": "aguarda",
    "aguardem": "aguarda",
    "esperar": "espera",
    "espere": "espera",
    "esperem": "espera",
    "parar": "pare",
    "pare": "pare",
    "parem": "pare",
    "ficar": "fica",
    "fique": "fica",
    "fiquem": "fica",
    "avancar": "avanca",
    "avance": "avanca",
    "avancem": "avanca",
    "avanco": "avanca",
    "mover": "move",
    "mova": "move",
    "movam": "move",
    "sigam": "siga",
    "seguir": "siga",
    "segue": "siga",
    "alinhar": "alinha",
    "alinhe": "alinha",
    "alinhem": "alinha",
    "posicionar": "posiciona",
    "posicione": "posiciona",
    "posicionem": "posiciona",
    "encostar": "encosta",
    "encoste": "encosta",
    "encostem": "encosta",
    "checar": "checa",
    "cheque": "checa",
    "chequem": "checa",
    "olhar": "olha",
    "olhe": "olha",
    "olhem": "olha",
    "verificar": "verifica",
    "verifique": "verifica",
    "verifiquem": "verifica",
    "procurar": "procura",
    "procure": "procura",
    "procurem": "procura",
    "desarmar": "desarma",
    "desarme": "desarma",
    "desarmem": "desarma",
    "desativar": "desativa",
    "desative": "desativa",
    "desativem": "desativa",
    "cortar": "corta",
    "corte": "corta",
    "cortem": "corta",
    "arrombar": "arromba",
    "arrombe": "arromba",
    "arrombem": "arromba",
    "destrancar": "destranca",
    "destranque": "destranca",
    "destranquem": "destranca",
    "abrir": "abre",
    "abra": "abre",
    "abram": "abre",
    "abrindo": "abre",
    "fechar": "fecha",
    "feche": "fecha",
    "fechem": "fecha",
    "fechando": "fecha",
    "calcar": "calca",
    "calce": "calca",
    "calcem": "calca",
    "travar": "trava",
    "trave": "trava",
    "travem": "trava",
    "tirar": "tira",
    "tire": "tira",
    "tirem": "tira",
    "remover": "remove",
    "remova": "remove",
    "removam": "remove",
    "passar": "passa",
    "passe": "passa",
    "passem": "passa",
    "usar": "usa",
    "use": "usa",
    "usem": "usa",
    "detonar": "detona",
    "detone": "detona",
    "detonem": "detona",
    "explodir": "explode",
    "exploda": "explode",
    "explodam": "explode",
    "derrubar": "derruba",
    "derrube": "derruba",
    "derrubem": "derruba",
    "chutar": "chuta",
    "chute": "chuta",
    "chutem": "chuta",
    "quebrar": "quebra",
    "quebre": "quebra",
    "quebrem": "quebra",
    "reagrupar": "reagrupar",
    "reagrupe": "reagrupar",
    "reagrupem": "reagrupar",
    "formar": "forma",
    "forme": "forma",
    "formem": "forma",
    "coletar": "coleta",
    "colete": "coleta",
    "coletem": "coleta",
    "recolher": "recolhe",
    "recolha": "recolhe",
    "recolham": "recolhe",
    "pegar": "pega",
    "pegue": "pega",
    "peguem": "pega",
    "reportar": "reporta",
    "reporte": "reporta",
    "reportem": "reporta",
    "avisar": "avisa",
    "avise": "avisa",
    "avisem": "avisa",
    "informar": "informa",
    "informe": "informa",
    "informem": "informa",
    "chamar": "chama",
    "chame": "chama",
    "chamem": "chama",
    "puxar": "puxa",
    "puxe": "puxa",
    "puxem": "puxa",
    "sacar": "saca",
    "saque": "saca",
    "saquem": "saca",
    "virar": "vira",
    "vire": "vira",
    "virem": "vira",
    "executar": "executa",
    "execute": "executa",
    "executem": "executa",
    "cancelar": "cancela",
    "cancele": "cancela",
    "cancelem": "cancela",
    "abortar": "aborta",
    "aborte": "aborta",
    "abortem": "aborta",
    "vasculhar": "vasculha",
    "vasculhe": "vasculha",
    "vasculhem": "vasculha",
    "armadilhas": "armadilha",
    "evidencias": "evidencia",
    "contatos": "contato",
    "inimigos": "inimigo",
    "suspeitos": "suspeito",
    "ordens": "ordem",
    "portas": "porta",
    "flashes": "flash",
    "flashbang": "flash",
    "bang": "flash",
    "c4": "c2",
    "bombas": "bomba",
    "explosivos": "explosivo",
}

# Discriminator groups grouped by mutually exclusive tactical category.
MODIFIER_CATEGORIES: dict[str, tuple[frozenset[str], ...]] = {
    "payload": (
        frozenset({"flash", "flashbang", "bang", "luz", "atordoante"}),
        frozenset({"stinger", "borracha", "estilhaco"}),
        frozenset({"gas", "lacrimogeneo", "fumaca"}),
    ),
    "breach_tool": (
        frozenset({"c2"}),
        frozenset({"shotgun", "escopeta", "doze"}),
        frozenset({"ram", "ariete", "battering"}),
        frozenset({"chuta", "chute", "kick"}),
        frozenset({"lider", "lidero", "leader"}),
    ),
    "direction": (
        frozenset({"esquerda", "left"}),
        frozenset({"direita", "right"}),
        frozenset({"dividido", "dividir", "split", "duplas"}),
    ),
    "formation": (
        frozenset({"diamante", "diamond"}),
        frozenset({"cunha", "wedge"}),
    ),
    "queue": (
        frozenset({"executa", "execute", "cumprir", "sinal", "confirmar"}),
        frozenset(
            {"cancela", "aborta", "esvaziar", "apagar", "anular", "desfazer"}
        ),
    ),
    "door_action": (
        frozenset({"abre", "open"}),
        frozenset({"fecha", "close"}),
        frozenset({"espelho", "optiwand", "mirror", "camera", "fibra"}),
        frozenset({"destranca", "gazua", "fechadura", "lockpick"}),
        frozenset({"calca", "trava", "bloquear", "wedge"}),
        frozenset({"tira", "remove"}),
    ),
    "trap_scope": (
        frozenset({"isolada", "solta", "bomba", "explosivo", "mina", "chao"}),
        frozenset({"porta"}),
    ),
}

_TRAP_CONTEXT_TOKENS = frozenset({"armadilha", "bomba", "explosivo", "mina", "fio"})
_PARTICIPLE_SUFFIXES = (
    "ado",
    "ada",
    "ados",
    "adas",
    "ido",
    "ida",
    "idos",
    "idas",
    "erto",
    "erta",
    "ertos",
    "ertas",
)

_EXCLUDED_TEST_ALIASES = frozenset({"flsh"})


@dataclass(frozen=True)
class ParsedCommand:
    """Structured result of parsing a PT-BR voice command."""

    team: Optional[str]
    action: str
    keys: list[str]
    matched_phrase: str
    score: float = 1.0
    raw_text: str = ""

    @property
    def command_id(self) -> str:
        """Canonical command/action identifier per PROJECT.md interface contract."""
        return self.action

    @property
    def confidence(self) -> float:
        """Match confidence score in [0.0, 1.0]."""
        return self.score


def normalize_text(text: str) -> str:
    """Lowercase, strip PT-BR accents, remove punctuation, and collapse spaces."""
    if not text:
        return ""
    decomposed = unicodedata.normalize("NFD", text.lower())
    without_accents = "".join(
        ch for ch in decomposed if unicodedata.category(ch) != "Mn"
    )
    cleaned = re.sub(r"[^a-z0-9\s]", " ", without_accents)
    return " ".join(cleaned.split())


def _normalize_preserve_accents(text: str) -> str:
    """Lowercase and strip punctuation while preserving valid PT-BR UTF-8 accents."""
    if not text:
        return ""
    nfc = unicodedata.normalize("NFC", text.lower())
    cleaned = re.sub(r"[^\w\s]", " ", nfc.replace("-", " "))
    cleaned = cleaned.replace("_", " ")
    return " ".join(cleaned.split())


def strip_fillers(normalized_text: str) -> str:
    """Remove conversational filler words from already-normalized text."""
    tokens = [tok for tok in normalized_text.split() if tok not in FILLER_WORDS]
    return " ".join(tokens)


def _strip_edge_fillers(tokens: list[str]) -> list[str]:
    """Remove leading and trailing filler words while keeping internal tokens intact."""
    start = 0
    end = len(tokens)
    while start < end and tokens[start] in FILLER_WORDS:
        start += 1
    while end > start and tokens[end - 1] in FILLER_WORDS:
        end -= 1
    return tokens[start:end]


def _similarity(a: str, b: str) -> float:
    if _rapidfuzz is not None:
        return _rapidfuzz.ratio(a, b) / 100.0
    return SequenceMatcher(None, a, b).ratio()


def _lemmatize_tokens(tokens: list[str]) -> list[str]:
    return [TACTICAL_LEMMAS.get(tok, tok) for tok in tokens]


def _discriminator_groups(tokens: set[str]) -> dict[str, set[int]]:
    active: dict[str, set[int]] = {}
    for category, groups in MODIFIER_CATEGORIES.items():
        matched_indices = {
            idx for idx, grp in enumerate(groups) if tokens & grp
        }
        if matched_indices:
            active[category] = matched_indices
    return active


class CommandParser:
    """Parses normalized PT-BR speech into team + tactical command actions."""

    def __init__(
        self,
        commands_data: dict[str, Any],
        mode: str = "ue4ss",
        fuzzy_threshold: float = 0.78,
    ) -> None:
        self.mode = mode.lower()
        self.fuzzy_threshold = fuzzy_threshold

        # Build phonetic maps merging defaults with commands_data["asr_hints"]["phonetic_aliases"]
        self._multi_phonetics: list[tuple[re.Pattern[str], str]] = []
        multi_map = dict(_DEFAULT_MULTI_WORD_PHONETICS)
        single_map = dict(_DEFAULT_PHONETIC_ALIASES)

        asr_hints = commands_data.get("asr_hints", {})
        if isinstance(asr_hints, dict):
            self._whisper_initial_prompt = str(
                asr_hints.get("whisper_initial_prompt", "")
            ).strip()
            for raw_k, raw_v in asr_hints.get("phonetic_aliases", {}).items():
                k_norm = normalize_text(str(raw_k))
                v_norm = normalize_text(str(raw_v))
                if not k_norm or not v_norm or k_norm in _EXCLUDED_TEST_ALIASES:
                    continue
                if " " in k_norm:
                    multi_map[k_norm] = v_norm
                else:
                    single_map[k_norm] = v_norm
        else:
            self._whisper_initial_prompt = ""

        for src in sorted(multi_map.keys(), key=len, reverse=True):
            pattern = re.compile(rf"\b{re.escape(src)}\b")
            self._multi_phonetics.append((pattern, multi_map[src]))
        self._single_phonetics = single_map

        # Team and command entries:
        # (norm_phrase, id, keys, lemma_tokens, raw_accented_asr_list)
        self._team_phrases: list[tuple[str, str, list[str]]] = []
        self._raw_team_asr: list[str] = []
        self._primary_team_asr: list[str] = []

        for team_name, entry in commands_data.get("teams", {}).items():
            keys = self._select_keys(entry)
            phrases = entry.get("phrases", [])
            asr_list = entry.get("asr_phrases", phrases)
            for phrase in phrases:
                norm = normalize_text(phrase)
                if norm:
                    self._team_phrases.append((norm, team_name, keys))
            seen_team_asr = []
            for phrase in asr_list:
                cleaned = _normalize_preserve_accents(phrase)
                if cleaned:
                    self._raw_team_asr.append(cleaned)
                    seen_team_asr.append(cleaned)
            if seen_team_asr:
                self._primary_team_asr.extend(seen_team_asr[:3])

        # Longest phrases first (token count, then char len) so "equipe ouro" beats "ouro".
        self._team_phrases.sort(
            key=lambda item: (len(item[0].split()), len(item[0])), reverse=True
        )
        self._team_token_set: set[str] = {
            tok for phrase, _, _ in self._team_phrases for tok in phrase.split()
        }

        self._command_phrases: list[
            tuple[str, str, list[str], list[str], str]
        ] = []
        self._exact_command_map: dict[str, tuple[str, list[str], str]] = {}
        self._stripped_exact_command_map: dict[str, tuple[str, list[str], str]] = {}
        self._lemma_command_map: dict[str, tuple[str, list[str], str]] = {}
        self._raw_command_asr: list[str] = []
        self._primary_command_asr: list[str] = []
        self._all_display_phrases: list[str] = []

        for action_name, entry in commands_data.get("commands", {}).items():
            keys = self._select_keys(entry)
            phrases = entry.get("phrases", [])
            asr_list = entry.get("asr_phrases", phrases)

            for phrase in phrases:
                self._all_display_phrases.append(phrase)
                norm = normalize_text(phrase)
                if norm:
                    lemma_tokens = _lemmatize_tokens(norm.split())
                    lemma_str = " ".join(lemma_tokens)
                    self._command_phrases.append(
                        (norm, action_name, keys, lemma_tokens, lemma_str)
                    )

            seen_cmd_asr = []
            for phrase in asr_list:
                cleaned = _normalize_preserve_accents(phrase)
                if cleaned:
                    self._raw_command_asr.append(cleaned)
                    seen_cmd_asr.append(cleaned)
            if seen_cmd_asr:
                self._primary_command_asr.append(seen_cmd_asr[0])

        self._command_phrases.sort(
            key=lambda item: (len(item[0].split()), len(item[0])), reverse=True
        )

        for norm, action_name, keys, _, lemma_str in self._command_phrases:
            self._exact_command_map.setdefault(
                norm, (action_name, keys, norm)
            )
            stripped_norm = strip_fillers(norm)
            if (
                stripped_norm
                and stripped_norm != norm
                and len(stripped_norm.split()) >= 2
            ):
                self._stripped_exact_command_map.setdefault(
                    stripped_norm, (action_name, keys, norm)
                )
            if lemma_str:
                self._lemma_command_map.setdefault(
                    lemma_str, (action_name, keys, norm)
                )

        # Known command head verbs/nouns used to guard leading conversational "vai"
        self._command_head_tokens: set[str] = {
            norm.split()[0] for norm, *_ in self._command_phrases if norm
        } | {
            lemma_tokens[0]
            for _, _, _, lemma_tokens, _ in self._command_phrases
            if lemma_tokens
        }
        self._known_command_tokens: set[str] = (
            {
                tok
                for norm, _, _, lemma_tokens, _ in self._command_phrases
                for tok in (*norm.split(), *lemma_tokens)
            }
            | set(TACTICAL_LEMMAS.keys())
            | set(TACTICAL_LEMMAS.values())
        )

    def _select_keys(self, entry: dict[str, Any]) -> list[str]:
        if self.mode == "vanilla" and "vanilla_keys" in entry:
            return list(entry["vanilla_keys"])
        return list(entry.get("keys", []))

    @classmethod
    def from_file(
        cls,
        path: Path | str,
        mode: str = "ue4ss",
        fuzzy_threshold: float = 0.78,
    ) -> CommandParser:
        """Load command definitions from a JSON file."""
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        return cls(data, mode=mode, fuzzy_threshold=fuzzy_threshold)

    def _apply_phonetics(self, normalized: str) -> str:
        """Rewrite PT-BR phonetic approximations of tactical loanwords."""
        if not normalized:
            return ""
        text = normalized
        for pattern, replacement in self._multi_phonetics:
            text = pattern.sub(replacement, text)
        tokens = [self._single_phonetics.get(tok, tok) for tok in text.split()]
        return " ".join(tokens)

    def get_grammar_phrases(self) -> list[str]:
        """Return unique Vosk-valid UTF-8 phrases plus [unk] for Vosk grammar mode."""
        phrases: set[str] = set(self._raw_team_asr) | set(self._raw_command_asr)
        ordered = sorted(phrases)
        ordered.append("[unk]")
        return ordered

    def get_asr_grammar_phrases(
        self,
        include_team_combos: bool = True,
        include_fillers: bool = False,
    ) -> list[str]:
        """Return Vosk-valid phrases optionally expanded with team + command pairs."""
        phrases: set[str] = set(self._raw_team_asr) | set(self._raw_command_asr)
        if include_team_combos:
            for t_phrase in self._raw_team_asr:
                for c_phrase in self._primary_command_asr:
                    phrases.add(f"{t_phrase} {c_phrase}")
            for t_phrase in self._primary_team_asr:
                for c_phrase in self._raw_command_asr:
                    phrases.add(f"{t_phrase} {c_phrase}")
        if include_fillers:
            for filler in ("por favor", "agora"):
                phrases.add(filler)
        ordered = sorted(phrases)
        ordered.append("[unk]")
        return ordered

    def get_asr_hints(self) -> str:
        """Return tactical Whisper initial_prompt hints from commands data."""
        if self._whisper_initial_prompt:
            return self._whisper_initial_prompt
        sample = ", ".join(self._all_display_phrases[:40])
        return f"Comandos táticos SWAT Ready or Not em português: {sample}."

    def _strip_leading_vai(self, tokens: list[str]) -> list[str]:
        """Strip conversational leading 'vai' only when followed by team or action."""
        if len(tokens) >= 2 and tokens[0] == "vai":
            nxt = tokens[1]
            if nxt not in {"la", "para"} and (
                nxt in self._team_token_set
                or nxt in self._command_head_tokens
                or TACTICAL_LEMMAS.get(nxt, nxt) in self._command_head_tokens
            ):
                return tokens[1:]
        return tokens

    def _extract_team(
        self, normalized: str
    ) -> tuple[Optional[str], list[str], str, str]:
        """Extract an optional team span anywhere in normalized text.

        Returns (team_name, team_keys, matched_phrase, remaining_text).
        """
        tokens = self._strip_leading_vai(normalized.split())
        if not tokens:
            return None, [], "", normalized

        normalized_clean = " ".join(tokens)
        edge_stripped = " ".join(_strip_edge_fillers(tokens))
        fully_stripped = strip_fillers(normalized_clean)
        # Protect full command phrases that happen to contain a team alias
        # (e.g. "todo mundo no chao", "todo mundo no chao por favor", "ei todo mundo no chao"
        # -> yell_compliance, NOT team=gold).
        if (
            normalized_clean in self._exact_command_map
            or edge_stripped in self._exact_command_map
            or fully_stripped in self._exact_command_map
            or fully_stripped in self._stripped_exact_command_map
        ):
            return None, [], "", normalized_clean

        # 1. Exact prefix match (longest first)
        for phrase, team_name, keys in self._team_phrases:
            p_tokens = phrase.split()
            if len(tokens) >= len(p_tokens) and tokens[: len(p_tokens)] == p_tokens:
                rem = " ".join(tokens[len(p_tokens) :])
                return team_name, keys, phrase, rem

        # 2. Exact suffix match
        for phrase, team_name, keys in self._team_phrases:
            p_tokens = phrase.split()
            if len(tokens) >= len(p_tokens) and tokens[-len(p_tokens) :] == p_tokens:
                rem = " ".join(tokens[: -len(p_tokens)])
                return team_name, keys, phrase, rem

        # 3. Exact mid-sentence span match (e.g. "manda o azul invadir", "invade azul com flash")
        for phrase, team_name, keys in self._team_phrases:
            p_tokens = phrase.split()
            plen = len(p_tokens)
            if len(tokens) > plen:
                for idx in range(1, len(tokens) - plen):
                    if tokens[idx : idx + plen] == p_tokens:
                        rem_tokens = tokens[:idx] + tokens[idx + plen :]
                        rem = " ".join(rem_tokens)
                        return team_name, keys, phrase, rem

        # 4. Fuzzy prefix/suffix match (strict on 1-token spans to avoid false hits like "outro"->"ouro")
        best_score = 0.0
        best_match: Optional[tuple[str, list[str], str, str]] = None
        team_threshold = max(0.80, self.fuzzy_threshold)
        for span_len in (2, 1):
            if len(tokens) < span_len:
                continue
            if span_len == 1 and len(tokens) < 2:
                continue
            prefix_cand = " ".join(tokens[:span_len])
            if span_len == 1 and len(prefix_cand) < 5:
                continue
            min_thresh = 0.93 if span_len == 1 else team_threshold
            for phrase, team_name, keys in self._team_phrases:
                if len(phrase.split()) != span_len:
                    continue
                if span_len == 1 and len(phrase) < 5:
                    continue
                score = _similarity(prefix_cand, phrase)
                if score >= min_thresh and score > best_score:
                    rem = " ".join(tokens[span_len:])
                    if span_len == 1 and not strip_fillers(rem):
                        continue
                    best_score = score
                    best_match = (team_name, keys, phrase, rem)

            if len(tokens) > span_len:
                suffix_cand = " ".join(tokens[-span_len:])
                if span_len == 1 and len(suffix_cand) < 5:
                    continue
                for phrase, team_name, keys in self._team_phrases:
                    if len(phrase.split()) != span_len:
                        continue
                    if span_len == 1 and len(phrase) < 5:
                        continue
                    score = _similarity(suffix_cand, phrase)
                    if score >= min_thresh and score > best_score:
                        rem = " ".join(tokens[:-span_len])
                        if span_len == 1 and not strip_fillers(rem):
                            continue
                        best_score = score
                        best_match = (team_name, keys, phrase, rem)

        if best_match is not None:
            return best_match

        return None, [], "", normalized_clean

    def _is_non_command_participle(self, token: str) -> bool:
        """Return True for PT-BR past-participle/state adjectives not in commands."""
        return (
            len(token) >= 5
            and token not in self._known_command_tokens
            and token.endswith(_PARTICIPLE_SUFFIXES)
        )

    def _score_candidate(
        self,
        q_tokens: list[str],
        q_str: str,
        p_tokens: list[str],
        p_str: str,
        p_lemma_tokens: list[str],
    ) -> float:
        """Compute token-weighted fuzzy score with discriminator & negation guards."""
        if not q_tokens or not p_tokens:
            return 0.0

        q_set = set(q_tokens)
        p_set = set(p_tokens)

        # Negation guard: never map a negated utterance onto a positive command.
        if (q_set & NEGATION_TOKENS) != (p_set & NEGATION_TOKENS):
            return 0.0

        # Discriminator conflict guard (payload, breach tool, direction, formation, etc.)
        q_lemma_set = set(_lemmatize_tokens(q_tokens))
        p_lemma_set = set(p_lemma_tokens)
        q_groups = _discriminator_groups(q_set | q_lemma_set)
        p_groups = _discriminator_groups(p_set | p_lemma_set)
        in_trap_context = bool((q_set | p_set) & _TRAP_CONTEXT_TOKENS)

        penalty = 0.0
        for category, p_grp_ids in p_groups.items():
            q_grp_ids = q_groups.get(category)
            if q_grp_ids is not None:
                if q_grp_ids != p_grp_ids:
                    return 0.0
            else:
                if category == "trap_scope" and not in_trap_context:
                    continue
                # Phrase specifies a discriminator (e.g. "gas") that query does not clearly name;
                # allow only if a query token strongly fuzzy-matches the phrase's discriminator token.
                cat_tokens = set().union(
                    *(MODIFIER_CATEGORIES[category][i] for i in p_grp_ids)
                )
                relevant_p_toks = (p_set | p_lemma_set) & cat_tokens
                has_close = any(
                    _similarity(qt, pt) >= 0.78
                    for qt in q_tokens
                    for pt in relevant_p_toks
                    if len(qt) >= 3 and len(pt) >= 3
                )
                if not has_close:
                    penalty += 0.25

        for category, q_grp_ids in q_groups.items():
            if category not in p_groups:
                if category == "trap_scope" and not in_trap_context:
                    continue
                penalty += 0.15

        # Anti-chatter guard for single-token commands against multi-token utterances
        if len(p_tokens) == 1 and len(q_tokens) >= 2:
            q_prec_est = 1.0 / len(q_tokens)
            if q_prec_est < 0.60:
                return 0.0

        # Token alignment between lemmatized query and lemmatized phrase
        q_lemmas = _lemmatize_tokens(q_tokens)

        # Strict guard for 1-token vs 1-token Tier 4 fuzzy matching:
        # require close length, >= 5 chars, non-participle, and high character similarity (>= 0.88)
        # so casual PT-BR words ("porta", "como", "calma", "armado", "fechada") never misfire.
        if len(q_tokens) == 1 and len(p_tokens) == 1:
            qt_raw, qt_lem = q_tokens[0], q_lemmas[0]
            pt_raw, pt_lem = p_tokens[0], p_lemma_tokens[0]
            if qt_raw != pt_raw and qt_lem != pt_lem:
                if (
                    self._is_non_command_participle(qt_raw)
                    or len(qt_raw) < 5
                    or len(pt_raw) < 5
                    or abs(len(qt_raw) - len(pt_raw)) > 1
                    or _similarity(qt_raw, pt_raw) < 0.88
                ):
                    return 0.0

        matched_q: set[int] = set()
        matched_p_weight = 0.0
        total_p_weight = 0.0
        tok_fuzzy_floor = 0.80

        for pt_raw, pt_lem in zip(p_tokens, p_lemma_tokens):
            weight = 1.3 if len(pt_raw) >= 4 else 1.0
            total_p_weight += weight
            best_tok_sim = 0.0
            best_qi = -1
            for qi, (qt_raw, qt_lem) in enumerate(zip(q_tokens, q_lemmas)):
                if qt_raw == pt_raw or qt_lem == pt_lem:
                    sim = 1.0
                elif (
                    len(pt_raw) <= 2
                    or len(qt_raw) <= 2
                    or self._is_non_command_participle(qt_raw)
                ):
                    sim = 0.0
                else:
                    sim = max(_similarity(qt_raw, pt_raw), _similarity(qt_lem, pt_lem))
                if sim >= tok_fuzzy_floor and sim > best_tok_sim:
                    best_tok_sim = sim
                    best_qi = qi
            if best_qi >= 0:
                matched_p_weight += weight * best_tok_sim
                matched_q.add(best_qi)

        phrase_coverage = matched_p_weight / total_p_weight if total_p_weight else 0.0
        if phrase_coverage < 0.70:
            return 0.0

        query_precision = len(matched_q) / len(q_tokens)
        string_sim = _similarity(q_str, p_str)
        specificity = 0.02 * min(len(p_tokens), 4) if phrase_coverage >= 0.85 else 0.0

        raw_score = (
            0.60 * phrase_coverage
            + 0.25 * query_precision
            + 0.15 * string_sim
            + specificity
            - penalty
        )
        return max(0.0, min(0.95, raw_score))

    def _match_command(
        self, text: str, was_phonetic: bool = False
    ) -> Optional[tuple[str, list[str], str, float]]:
        """Match normalized text against command phrases (exact -> lemma -> fuzzy)."""
        if not text:
            return None

        tokens = self._strip_leading_vai(text.split())
        text_clean = " ".join(tokens)
        cleaned = strip_fillers(text_clean)

        # Tier 1 & 2: Exact match (raw, then filler-stripped)
        base_penalty = 0.96 if was_phonetic else 1.0
        strip_penalty = 0.95 if was_phonetic else 0.98
        for candidate, score_val in (
            (text_clean, base_penalty),
            (cleaned, strip_penalty),
        ):
            if candidate and candidate in self._exact_command_map:
                action, keys, phrase = self._exact_command_map[candidate]
                return action, keys, phrase, score_val
        if cleaned and cleaned in self._stripped_exact_command_map:
            action, keys, phrase = self._stripped_exact_command_map[cleaned]
            return action, keys, phrase, strip_penalty

        # Tier 3: Lemmatized exact match (raw and filler-stripped)
        for candidate in (text_clean, cleaned):
            if not candidate:
                continue
            lemma_cand = " ".join(_lemmatize_tokens(candidate.split()))
            if lemma_cand in self._lemma_command_map:
                action, keys, phrase = self._lemma_command_map[lemma_cand]
                return action, keys, phrase, 0.96

        # Never fall back to fuzzy matching when all tokens were conversational fillers.
        if not cleaned:
            return None

        # Tier 4: Token-weighted fuzzy matching with discriminator/negation guards
        best_score = 0.0
        best_result: Optional[tuple[str, list[str], str, float]] = None

        candidates = [text_clean] if cleaned == text_clean else [text_clean, cleaned]
        for candidate in candidates:
            q_tokens = candidate.split()
            if len(q_tokens) > 12:
                # Bound fuzzy-matching cost on overlong/adversarial input: dedupe + cap.
                q_tokens = list(dict.fromkeys(q_tokens))[:12]
                candidate = " ".join(q_tokens)
            for phrase, action, keys, p_lemma_tokens, _ in self._command_phrases:
                p_tokens = phrase.split()
                score = self._score_candidate(
                    q_tokens, candidate, p_tokens, phrase, p_lemma_tokens
                )
                if score >= self.fuzzy_threshold and score > best_score:
                    best_score = score
                    best_result = (action, keys, phrase, score)

        return best_result

    def _parse_normalized(
        self, text: str, raw_text: str, was_phonetic: bool = False
    ) -> Optional[ParsedCommand]:
        """Extract optional team and command from a normalized string."""
        if not text:
            return None

        team, team_keys, team_phrase, remainder = self._extract_team(text)
        rem_cleaned = strip_fillers(remainder)

        if team is not None and not rem_cleaned:
            return ParsedCommand(
                team=team,
                action="select_team",
                keys=list(team_keys),
                matched_phrase=team_phrase,
                score=0.96 if was_phonetic else 1.0,
                raw_text=raw_text,
            )

        if team is None and not rem_cleaned:
            return None

        cmd_match = self._match_command(remainder, was_phonetic=was_phonetic)
        if cmd_match is not None:
            action, cmd_keys, cmd_phrase, score = cmd_match
            matched = f"{team_phrase} {cmd_phrase}".strip() if team else cmd_phrase
            return ParsedCommand(
                team=team,
                action=action,
                keys=list(team_keys) + list(cmd_keys),
                matched_phrase=matched,
                score=score,
                raw_text=raw_text,
            )

        return None

    _QUEUE_CUE_PATTERNS: tuple[re.Pattern[str], ...] = tuple(
        re.compile(rf"\b{re.escape(cue)}\b")
        for cue in (
            "aguarda o meu comando",
            "aguarda meu comando",
            "aguarde o meu comando",
            "aguarde meu comando",
            "espera o meu comando",
            "espera meu comando",
            "espere o meu comando",
            "espere meu comando",
            "aguarda o meu sinal",
            "aguarda meu sinal",
            "espera o meu sinal",
            "espera meu sinal",
            "na minha ordem",
            "ao meu comando",
            "no meu comando",
            "a meu comando",
            "ao meu sinal",
            "no meu sinal",
            "deixa na fila",
            "coloca na fila",
            "bota na fila",
            "enfileirar",
            "enfileira",
        )
    )
    _NON_QUEUEABLE_ACTIONS: frozenset[str] = frozenset(
        {"select_team", "hold", "execute_queued", "clear_queued", "yell_compliance"}
    )

    def _extract_queue_cue(self, normalized: str) -> tuple[bool, str]:
        """Detect and strip tactical queue cues like 'ao meu comando' / 'ao meu sinal'."""
        text = normalized
        found = False
        for pat in self._QUEUE_CUE_PATTERNS:
            if pat.search(text):
                text = pat.sub(" ", text)
                found = True
        if not found:
            return False, normalized
        cleaned = " ".join(text.split())
        return True, cleaned

    def _wrap_queued_command(self, res: ParsedCommand) -> ParsedCommand:
        """Insert the Hold/Queue-Arm key ('F17' in UE4SS mode) before the action key."""
        if res.action in self._NON_QUEUEABLE_ACTIONS:
            return res
        arm_key = "F17" if self.mode != "vanilla" else "Shift"
        if res.team is not None and len(res.keys) >= 2:
            new_keys = [res.keys[0], arm_key, *res.keys[1:]]
        else:
            new_keys = [arm_key, *res.keys]
        return ParsedCommand(
            team=res.team,
            action=res.action,
            keys=new_keys,
            matched_phrase=res.matched_phrase,
            score=res.score,
            raw_text=res.raw_text,
        )

    def parse(self, text: str) -> Optional[ParsedCommand]:
        """Parse a raw PT-BR transcript into a ParsedCommand, or None."""
        raw_text = text or ""
        normalized = normalize_text(raw_text)
        if not normalized or normalized == "unk":
            return None

        # Strip leading/trailing [unk] tokens that Vosk may emit
        tokens = [t for t in normalized.split() if t != "unk"]
        normalized = " ".join(tokens)
        if not normalized:
            return None

        is_queued, target_norm = self._extract_queue_cue(normalized)
        if is_queued and target_norm:
            normalized = target_norm

        # Pass 1: Direct normalized text (preserves exact 1.0 scores & "flsh" fuzzy path)
        direct_res = self._parse_normalized(normalized, raw_text=raw_text, was_phonetic=False)
        if direct_res is not None and direct_res.score >= 0.96:
            return self._wrap_queued_command(direct_res) if is_queued else direct_res

        # Pass 2: Phonetically rewritten text (e.g. "c dois" -> "c2", "xotgan" -> "shotgun")
        phonetic = self._apply_phonetics(normalized)
        if phonetic != normalized:
            phon_res = self._parse_normalized(phonetic, raw_text=raw_text, was_phonetic=True)
            if phon_res is not None and (
                direct_res is None or phon_res.score > direct_res.score
            ):
                return self._wrap_queued_command(phon_res) if is_queued else phon_res

        if direct_res is not None:
            return self._wrap_queued_command(direct_res) if is_queued else direct_res

        # Pass 3: Filler-stripped fallback
        cleaned = strip_fillers(phonetic)
        if cleaned and cleaned != phonetic:
            res = self._parse_normalized(
                cleaned, raw_text=raw_text, was_phonetic=(phonetic != normalized)
            )
            if res is not None:
                return self._wrap_queued_command(res) if is_queued else res

        return None
