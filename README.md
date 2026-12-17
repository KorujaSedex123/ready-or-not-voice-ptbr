# Ready or Not — Mod de Comandos de Voz em Português (PT-BR)

Controle seu esquadrão SWAT no **Ready or Not** (Unreal Engine 5.3.2, patch *Boiling Point* 2026) com comandos de voz em **português do Brasil**, de forma **offline** (nenhuma API em nuvem em tempo de execução).

O projeto tem dois módulos:

1. **`ue4ss/Mods/RoNVoicePTBR/`** — mod Lua para **UE4SS** que registra **50 atalhos virtuais** (`F13`–`F24` com modificadores Shift, Ctrl, Alt e Ctrl+Shift) e chama diretamente as UFunctions do `SWATManager`.
2. **`voice_app/`** — app Python: **Faster-Whisper** (motor principal, modelo `faster-whisper-small`) com **Vosk** (`vosk-model-small-pt-0.3`) como fallback, VAD, parser fuzzy (rapidfuzz) e envio de teclas via Windows `SendInput`.

---

## Como funciona

1. **Reconhecimento offline (`voice_app/src/recognizer.py`)**: captura o microfone, detecta fala (VAD) e transcreve com Faster-Whisper (`local_files_only`, sem internet). Se o modelo não existir, cai automaticamente para o Vosk.
2. **Interpretação (`src/parser.py`)**: normaliza a frase e separa **equipe opcional** (*todos*, *azul*, *vermelho*) + **comando** (*invade com flash*, *abre a porta*, *algema*…), usando `voice_app/commands_ptbr.json`.
3. **Teclas virtuais (`src/win_input.py`)**: com o jogo em foco, envia o atalho do comando (ex.: `Ctrl+F13`).
4. **Execução no jogo (UE4SS)**: `main.lua` recebe a tecla via `RegisterKeyBind`, resolve `SwatCommandWidget`/`LastContextActor`/`ContextualData(1)` (porta ou ponto sob a mira) e `commands.lua` chama o `SWATManager`.

> **Modo vanilla:** `"mode": "vanilla"` em `voice_app/config.json` envia as teclas padrão do jogo, mas só o mod UE4SS cobre todos os comandos.

---

## Pré-requisitos

- Windows 10/11 (64 bits), Ready or Not (Steam, UE 5.3.2)
- Python 3.10+ no `PATH`
- UE4SS v3.x (o `install.ps1` pode instalar)
- Microfone configurado no Windows

---

## Instalação

### 1. `install.ps1`

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\install.ps1 -GamePath "C:\Program Files (x86)\Steam\steamapps\common\Ready Or Not"
```

Opções: `-SkipModel` (não baixa modelos), `-SkipUE4SS` (não baixa o UE4SS).

O script:
- cria `voice_app\.venv` e instala `voice_app\requirements.txt` (`vosk`, `sounddevice`, `numpy`, `faster-whisper`, `rapidfuzz`, `pytest`);
- baixa **uma vez** o modelo Faster-Whisper `Systran/faster-whisper-small` (~480 MB) para `voice_app\models\faster-whisper-small` (o app o carrega somente localmente, **offline**). Se o download falhar (sem rede), o app usa o fallback Vosk automaticamente;
- baixa o modelo Vosk `vosk-model-small-pt-0.3` (~31 MB) em `voice_app\models\` (fallback);
- (com `-GamePath`) instala o UE4SS v3.0.1, ajusta `UE4SS-settings.ini` (UE 5.3.2) e copia o mod para `...\ReadyOrNot\Binaries\Win64\Mods\RoNVoicePTBR`, habilitando em `mods.txt` (`RoNVoicePTBR : 1`) e `enabled.txt`.

### 2. Configurar o microfone

Em `voice_app/config.json`, `microphone_device` aceita índice (ex.: `2`) ou parte do nome do dispositivo. Principais opções: `engine` (`faster_whisper` ou `vosk`), `model_path`, `vosk_model_path`, `fuzzy_threshold`, `target_process`, `require_focus`, `mode`.

### 3. Executar

Dê dois cliques em `run_voice_mod.bat` para abrir o **Menu de Comandos Tático** (`python -m src.main --menu`) junto com o reconhecedor de voz. Para rodar apenas em modo terminal (CLI), execute `voice_app\.venv\Scripts\python.exe -m src.main` dentro de `voice_app/`. Teste sem enviar teclas: `python -m src.main --dry-run`.

- **Menu Tático (`--menu`)**: janela escura com barra de status ao vivo (motor/dispositivo, escutando/mutado, último comando e latência), botão **Mutar / Ativar Escuta**, opção **Sempre no Topo**, filtro por busca e abas de categorias.
- **Mute por voz**: diga **`"silenciar"`** (ou `"mutar microfone"`) para pausar o envio de comandos, e **`"voltar escuta"`** (ou `"ativar microfone"`) para retomar.
- **Feedback tático de rádio (`confirm_beep: true`)**: emite um curto sinal de rádio (`squelch`/duplo bipe em memória) ao confirmar comandos, e um tom grave quando o aplicativo está mutado ou o jogo não está em foco.

---

## Uso

Mire na porta/ponto/alvo e fale. Opcionalmente prefixe a equipe: *"equipe azul, invade com flash"*. Sem prefixo, vale a última equipe selecionada.

## Equipes

| Tecla | Descrição | Frases (exemplos) |
| :--- | :--- | :--- |
| `F13` | Seleciona toda a equipe SWAT (Gold / Alfa + Bravo). | `todos`, `todo mundo`, `equipe toda`, `time todo`, `esquadrão`, `geral` |
| `F14` | Seleciona a equipe Azul (Blue). | `azul`, `equipe azul`, `time azul`, `os azuis`, `blue`, `equipe blue` |
| `F15` | Seleciona a equipe Vermelha (Red). | `vermelho`, `vermelha`, `equipe vermelho`, `equipe vermelha`, `time vermelho`, `time vermelha` |

## Comandos (50 atalhos)

### Sem modificador (F13–F24)

| Tecla | Descrição | Frases (exemplos) |
| :--- | :--- | :--- |
| `F16` | Reagrupar e seguir o líder (Fall In). | `vem comigo`, `me segue`, `sigam-me`, `me sigam`, `reagrupar`, `reagrupem` |
| `F17` | Aguardar e manter posição atual (Hold). | `fica aqui`, `fiquem aqui`, `segura`, `segurar`, `espera`, `esperem` |
| `F18` | Avançar ou mover para o ponto mirado (Move To). | `avança`, `avançar`, `avancem`, `vai lá`, `mover`, `movam-se` |
| `F19` | Dar cobertura e vigiar área ou ângulo mirado (Cover). | `cobre aqui`, `cobrir área`, `cobrir`, `cobre`, `dar cobertura`, `cobre esse ângulo` |
| `F20` | Alinhar e posicionar na porta para entrada (Stack Up). | `alinha`, `alinhar`, `alinha na porta`, `alinhar na porta`, `posicionar`, `posicionar na porta` |
| `F21` | Verificar se há armadilhas na porta (Check for Traps). | `olha armadilha`, `checa armadilha`, `checar armadilhas`, `verificar armadilhas`, `procurar armadilha`, `tem armadilha` |
| `F22` | Desarmar armadilha instalada na porta (Disarm Trap). | `desarma`, `desarmar`, `desarma armadilha`, `desarmar armadilha`, `desativar armadilha`, `cortar fio` |
| `F23` | Destrancar fechadura com gazua (Pick Lock). | `arromba`, `arrombar`, `destranca`, `destrancar`, `destrancar porta`, `destrancar a porta` |
| `F24` | Calçar e bloquear a porta com calço (Wedge Door). | `calça porta`, `calçar porta`, `calça a porta`, `colocar calço`, `botar calço`, `trava a porta` |
### Shift + F13–F24

| Tecla | Descrição | Frases (exemplos) |
| :--- | :--- | :--- |
| `Shift+F13` | Invadir e limpar a sala sem granada (Breach & Clear). | `invade`, `invadir`, `invade e limpa`, `invadir e limpar`, `entra e limpa`, `entrar e limpar` |
| `Shift+F14` | Invadir e limpar usando Flashbang (Breach + Flash). | `invade com flash`, `invadir com flash`, `entra com flash`, `entrar com flash`, `flash e entra`, `flash e limpa` |
| `Shift+F15` | Invadir e limpar usando Gás CS (Breach + CS Gas). | `invade com gás`, `invadir com gás`, `entra com gás`, `entrar com gás`, `gás e entra`, `gás e limpa` |
| `Shift+F16` | Detonar porta com C2 e lançar Flashbang (Breach C2 + Flash). | `c2 e flash`, `c2 com flash`, `c2 flash`, `explode c2 com flash`, `detona c2 com flash`, `detonar c2 e flash` |
| `Shift+F17` | Arrombar porta com escopeta e lançar Flashbang (Shotgun + Flash). | `escopeta e flash`, `escopeta com flash`, `doze e flash`, `doze com flash`, `shotgun e flash`, `shotgun com flash` |
| `Shift+F18` | Lançar granada Flashbang no local mirado (Deploy Flashbang). | `joga flash`, `jogar flash`, `lança flash`, `lançar flash`, `solta flash`, `manda flash` |
| `Shift+F19` | Lançar granada de gás lacrimogêneo CS (Deploy CS Gas). | `joga gás`, `jogar gás`, `lança gás`, `lançar gás`, `solta gás`, `manda gás` |
| `Shift+F20` | Lançar granada Stinger no local mirado (Deploy Stinger). | `joga stinger`, `jogar stinger`, `lança stinger`, `lançar stinger`, `solta stinger`, `manda stinger` |
| `Shift+F21` | Algemar e conter suspeito ou civil (Restrain). | `algema`, `algemar`, `algema ele`, `algema ela`, `prende`, `prender` |
| `Shift+F22` | Vasculhar e proteger o cômodo/área (Search & Secure). | `limpa a área`, `limpar área`, `vasculhar`, `vasculha`, `vasculha a área`, `procurar e proteger` |
| `Shift+F23` | Invadir e limpar usando granada Stinger (Breach + Stinger). | `invade com stinger`, `invadir com stinger`, `entra com stinger`, `entrar com stinger`, `stinger e entra`, `stinger e limpa` |
| `Shift+F24` | Gritar ordem policial de rendição (Yell for Compliance). | `polícia`, `mãos na cabeça`, `rendam-se`, `rende-se`, `mãos ao alto`, `parado` |
### Ctrl + F13–F24

| Tecla | Descrição | Frases (exemplos) |
| :--- | :--- | :--- |
| `Ctrl+F13` | Abrir a porta manualmente sem invadir (Open Door). | `abre a porta`, `abrir porta`, `abrir a porta`, `abre devagar`, `empurra a porta`, `abrir` |
| `Ctrl+F14` | Fechar a porta mirado (Close Door). | `fecha a porta`, `fechar porta`, `fechar a porta`, `fecha`, `fechar`, `fecha isso` |
| `Ctrl+F15` | Passar câmera/espelho Optiwand por baixo da porta (Mirror Door). | `passa o espelho`, `passar espelho`, `espelho na porta`, `espelho embaixo da porta`, `olhar por baixo`, `olhar com espelho` |
| `Ctrl+F16` | Checar contatos/inimigos no ambiente (Check for Contacts). | `checar contatos`, `checa contatos`, `verificar contatos`, `ver contatos`, `procurar inimigos`, `checar inimigos` |
| `Ctrl+F17` | Remover o calço instalado na porta (Remove Wedge). | `tira o calço`, `tirar calço`, `remover calço`, `remove o calço`, `tira a trava`, `tirar trava` |
| `Ctrl+F18` | Desarmar armadilha ou explosivo avulso no chão (Disarm Standalone Trap). | `desarmar bomba`, `desarma a bomba`, `desativar bomba`, `desarmar explosivo`, `desarma explosivo`, `desarmar mina` |
| `Ctrl+F19` | Arrombar e invadir com aríete sem granada (Breach Ram). | `aríete na porta`, `usar aríete`, `usa o aríete`, `aríete e entra`, `derruba com aríete`, `invade com aríete` |
| `Ctrl+F20` | Arrombar com aríete e lançar Flashbang (Breach Ram + Flash). | `aríete e flash`, `aríete com flash`, `ram e flash`, `ram com flash`, `aríete e flashbang`, `derruba com aríete e flash` |
| `Ctrl+F21` | Detonar porta com explosivo C2 sem granada (Breach C2). | `invade com c2`, `arromba com c2`, `arrombar com c2`, `detona c2`, `detonar c2`, `c2 e entra` |
| `Ctrl+F22` | Detonar porta com C2 e lançar Stinger (Breach C2 + Stinger). | `c2 e stinger`, `c2 com stinger`, `c2 stinger`, `explode c2 com stinger`, `detona c2 com stinger`, `c2 com borracha` |
| `Ctrl+F23` | Detonar porta com C2 e lançar Gás CS (Breach C2 + CS Gas). | `c2 e gás`, `c2 com gás`, `c2 gás`, `explode c2 com gás`, `detona c2 com gás`, `c2 com lacrimogêneo` |
| `Ctrl+F24` | Arrombar porta com escopeta sem granada (Breach Shotgun). | `invade com escopeta`, `invadir com escopeta`, `arromba com escopeta`, `arrombar com escopeta`, `arromba com shotgun`, `arromba na shotgun` |
### Alt + F13–F24

| Tecla | Descrição | Frases (exemplos) |
| :--- | :--- | :--- |
| `Alt+F13` | Arrombar com escopeta e lançar Stinger (Shotgun + Stinger). | `escopeta e stinger`, `escopeta com stinger`, `doze e stinger`, `doze com stinger`, `shotgun e stinger`, `shotgun com stinger` |
| `Alt+F14` | Abrir porta e lançar Flashbang para limpar (Open + Flash). | `abre e joga flash`, `abrir e jogar flash`, `abre com flash`, `abrir com flash`, `abre e flash`, `abrir e flash` |
| `Alt+F15` | Alinhar na lateral esquerda da porta (Stack Up Left). | `alinha na esquerda`, `alinhar à esquerda`, `alinha esquerda`, `posicionar na esquerda`, `encostar na esquerda`, `na esquerda da porta` |
| `Alt+F16` | Alinhar na lateral direita da porta (Stack Up Right). | `alinha na direita`, `alinhar à direita`, `alinha direita`, `posicionar na direita`, `encostar na direita`, `na direita da porta` |
| `Alt+F17` | Dividir a equipe nos dois lados da porta (Stack Up Split). | `alinha dividido`, `alinhar dividido`, `dividir na porta`, `dois lados da porta`, `metade de cada lado`, `um de cada lado` |
| `Alt+F18` | Reagrupar em formação diamante (Fall In Diamond). | `formação diamante`, `formar diamante`, `em diamante`, `reagrupar em diamante`, `diamante`, `fall in diamante` |
| `Alt+F19` | Reagrupar em formação em cunha (Fall In Wedge). | `formação em cunha`, `formação cunha`, `formar cunha`, `em cunha`, `reagrupar em cunha`, `cunha` |
| `Alt+F20` | Recolher arma ou evidência do chão (Collect Evidence). | `coletar evidências`, `coletar evidência`, `coleta evidência`, `pegar evidência`, `pegar arma do chão`, `coleta arma do chão` |
| `Alt+F21` | Reportar suspeito, refém ou corpo para a central TOC (Report Target). | `reportar alvo`, `reporta alvo`, `reportar`, `reporta`, `avisar central`, `informar toc` |
| `Alt+F22` | Soltar bastão luminoso chemlight para marcar área (Drop Chemlight). | `joga bastão`, `bastão luminoso`, `bastão químico`, `jogar chemlight`, `solta chemlight`, `chemlight` |
| `Alt+F23` | Sacar e posicionar escudo balístico à frente (Deploy Shield). | `puxar escudo`, `puxa o escudo`, `sacar escudo`, `usar escudo`, `escudo na frente`, `escudo balístico` |
| `Alt+F24` | Ordenar virar de costas ou olhar a retaguarda (Turn Around). | `vira de costas`, `virar de costas`, `dá meia volta`, `meia volta`, `olha para trás`, `vira para trás` |
### Ctrl+Shift (fila de ordens)

| Tecla | Descrição | Frases (exemplos) |
| :--- | :--- | :--- |
| `Ctrl+Shift+F13` | Executar comandos enfileirados (Execute Queued Commands). | `executar`, `executa`, `executar fila`, `executa a fila`, `executar ordem`, `executar ordens` |
| `Ctrl+Shift+F14` | Cancelar e limpar fila de comandos (Clear Queued Commands). | `cancelar`, `cancela`, `cancelar fila`, `cancelar ordem`, `cancelar ordens`, `abortar` |

> O contrato completo de frases e teclas está em `voice_app/commands_ptbr.json`; `tests/test_keymap_sync.py` garante que JSON, `main.lua` e `win_input.py` estejam sincronizados.

### Detalhes das ações no jogo

- **Breach:** `GiveBreachAndClearCommand` (12 argumentos, último `true`; fallback de 11) — chute/padrão=1, flash=2, escopeta=4, **aríete (Ram)=5**, C2=6, líder abre=7.
- **Stack Up:** `GiveStackUpCommand` com estilo Auto=0 / Split=1 / Left=2 / Right=3.
- **Portas:** `GiveOpenDoorCommand`, `GiveCloseDoorCommand`, `GiveRemoveWedgeCommand`, `GiveCheckForContactsCommand` (espelho), `GiveScanDoorCommand` (Optiwand: Slide=0, Slice=1, Snap=2).
- **Outros:** `GiveDeployShield`, `RemoveHoldCommand` (executar fila), `GiveReportTargetCommand`, `GiveCollectEvidenceCommand`, `GiveDropChemlightAtLocation`, `GiveDeployNonLethalItemAtTargetCommand`.

---

## Solução de problemas

- **Reconhece mas nada acontece no jogo:** confirme o jogo em foco (`require_focus`), veja `UE4SS.log` por `[RoNVoicePTBR]` e, se o jogo roda como administrador, execute também o `run_voice_mod.bat` como administrador (UIPI).
- **Erro de microfone:** verifique as permissões do Windows e o `microphone_device`.
- **Comandos de porta não respondem:** mire a porta antes de falar (usa `LastContextActor` / `ContextualData1`).
- **Faster-Whisper não carrega:** rode `install.ps1` novamente (precisa de rede uma vez) ou use `"engine": "vosk"`.

---

## Estrutura

```text
mods-rdr/
├── install.ps1
├── run_voice_mod.bat
├── README.md
├── ue4ss/Mods/RoNVoicePTBR/ (enabled.txt, Scripts/main.lua, Scripts/commands.lua)
├── voice_app/ (config.json, commands_ptbr.json, requirements.txt, src/)
└── tests/ (pytest)
```
