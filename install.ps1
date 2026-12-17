<#
.SYNOPSIS
    Instalador do mod de comandos de voz em PT-BR para Ready or Not (RoNVoicePTBR).
.DESCRIPTION
    Cria o ambiente virtual Python em voice_app/.venv, instala as dependencias,
    baixa o modelo Faster-Whisper (faster-whisper-small, motor principal) e o modelo
    offline Vosk PT-BR (vosk-model-small-pt-0.3, fallback) e, quando o
    caminho do jogo e informado, instala/configura o UE4SS v3.0.1 para UE 5.3.2
    e copia o mod (ue4ss/Mods/RoNVoicePTBR) para a pasta Mods do UE4SS.
.PARAMETER GamePath
    Caminho opcional para a pasta de instalacao do Ready or Not
    (ex: "C:\Program Files (x86)\Steam\steamapps\common\Ready Or Not").
.PARAMETER SkipModel
    Se informado, pula o download dos modelos (Faster-Whisper e Vosk).
.PARAMETER SkipUE4SS
    Se informado, pula o download e instalacao automatica do UE4SS v3.0.1.
#>
[CmdletBinding()]
param(
    [string]$GamePath = "",
    [switch]$SkipModel,
    [switch]$SkipUE4SS
)

$ErrorActionPreference = "Stop"

$RootDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$VoiceAppDir = Join-Path $RootDir "voice_app"
$VenvDir = Join-Path $VoiceAppDir ".venv"
$RequirementsPath = Join-Path $VoiceAppDir "requirements.txt"
$ModelsDir = Join-Path $VoiceAppDir "models"
$FwModelName = "faster-whisper-small"
$FwModelDir = Join-Path $ModelsDir $FwModelName
$FwRepoId = "Systran/faster-whisper-small"
$ModelName = "vosk-model-small-pt-0.3"
$ModelDir = Join-Path $ModelsDir $ModelName
$ModelUrl = "https://alphacephei.com/vosk/models/vosk-model-small-pt-0.3.zip"
$Ue4ssUrl = "https://github.com/UE4SS-RE/RE-UE4SS/releases/download/v3.0.1/UE4SS_v3.0.1.zip"
$Ue4ssModSource = Join-Path $RootDir "ue4ss\Mods\RoNVoicePTBR"

Write-Host "============================================================" -ForegroundColor Cyan
Write-Host "  Instalador - Ready or Not Voice Mod (PT-BR / Offline)" -ForegroundColor Cyan
Write-Host "============================================================" -ForegroundColor Cyan
Write-Host ""

# 1. Localizar Python 3
function Find-Python {
    $candidates = @("python", "py")
    foreach ($cmd in $candidates) {
        if (Get-Command $cmd -ErrorAction SilentlyContinue) {
            try {
                if ($cmd -eq "py") {
                    $ver = & py -3 --version 2>&1
                    if ($LASTEXITCODE -eq 0 -and $ver -match "Python 3\.") {
                        return @("py", "-3")
                    }
                } else {
                    $ver = & python --version 2>&1
                    if ($LASTEXITCODE -eq 0 -and $ver -match "Python 3\.") {
                        return @("python")
                    }
                }
            } catch {
                continue
            }
        }
    }
    return $null
}

function Set-IniSetting {
    param(
        [string]$FilePath,
        [string]$Key,
        [string]$Value
    )
    $content = Get-Content -Path $FilePath -Raw -Encoding UTF8
    $pattern = "(?im)^\s*$([regex]::Escape($Key))\s*=.*$"
    $replacement = "$Key = $Value"
    if ($content -match $pattern) {
        $content = [regex]::Replace($content, $pattern, $replacement)
    } else {
        if (-not $content.EndsWith("`n")) {
            $content += "`r`n"
        }
        $content += "$replacement`r`n"
    }
    Set-Content -Path $FilePath -Value $content -Encoding UTF8 -NoNewline
}

$PythonCmd = Find-Python
if (-not $PythonCmd) {
    Write-Host "[ERRO] Python 3 nao encontrado no PATH." -ForegroundColor Red
    Write-Host "Instale o Python 3.10+ em https://www.python.org/downloads/ (marque 'Add Python to PATH')." -ForegroundColor Yellow
    exit 1
}

Write-Host "[1/4] Python encontrado: $($PythonCmd -join ' ')" -ForegroundColor Green

# 2. Criar venv em voice_app/.venv
if (-not (Test-Path $VenvDir)) {
    Write-Host "[2/4] Criando ambiente virtual em voice_app\.venv..." -ForegroundColor Cyan
    if ($PythonCmd.Count -gt 1) {
        & $PythonCmd[0] $PythonCmd[1] -m venv $VenvDir
    } else {
        & $PythonCmd[0] -m venv $VenvDir
    }
    if ($LASTEXITCODE -ne 0) {
        Write-Host "[ERRO] Falha ao criar o ambiente virtual." -ForegroundColor Red
        exit 1
    }
} else {
    Write-Host "[2/4] Ambiente virtual ja existe em voice_app\.venv." -ForegroundColor Green
}

$VenvPython = Join-Path $VenvDir "Scripts\python.exe"
if (-not (Test-Path $VenvPython)) {
    Write-Host "[ERRO] Executavel do venv nao encontrado em $VenvPython" -ForegroundColor Red
    exit 1
}

# 3. Instalar dependencias
if (Test-Path $RequirementsPath) {
    Write-Host "[3/4] Instalando dependencias de voice_app\requirements.txt..." -ForegroundColor Cyan
    & $VenvPython -m pip install --upgrade pip
    & $VenvPython -m pip install -r $RequirementsPath
    if ($LASTEXITCODE -ne 0) {
        Write-Host "[ERRO] Falha ao instalar dependencias Python." -ForegroundColor Red
        exit 1
    }
    Write-Host "      Dependencias instaladas com sucesso." -ForegroundColor Green
} else {
    Write-Host "[AVISO] voice_app\requirements.txt nao encontrado. Pulando instalacao de pacotes." -ForegroundColor Yellow
}

# 3b. Modelo Faster-Whisper (motor principal, config.json -> model_path = models/faster-whisper-small)
# O recognizer carrega o modelo com local_files_only=True (100% offline em tempo de execucao).
# Por isso o modelo e baixado UMA vez aqui, do Hugging Face (Systran/faster-whisper-small, ~480 MB).
if (-not $SkipModel) {
    if (-not (Test-Path $ModelsDir)) {
        New-Item -ItemType Directory -Path $ModelsDir -Force | Out-Null
    }
    if (Test-Path (Join-Path $FwModelDir "model.bin")) {
        Write-Host "[3b] Modelo Faster-Whisper ja presente em voice_app\models\$FwModelName." -ForegroundColor Green
    } else {
        Write-Host "[3b] Baixando modelo Faster-Whisper ($FwRepoId, ~480 MB)..." -ForegroundColor Cyan
        try {
            & $VenvPython -c "from huggingface_hub import snapshot_download; snapshot_download(repo_id='$FwRepoId', local_dir=r'$FwModelDir')"
            if ($LASTEXITCODE -ne 0) { throw "snapshot_download retornou codigo $LASTEXITCODE" }
            Write-Host "      Modelo Faster-Whisper instalado em voice_app\models\$FwModelName." -ForegroundColor Green
        } catch {
            Write-Host "[AVISO] Falha ao baixar o modelo Faster-Whisper: $_" -ForegroundColor Yellow
            Write-Host "        Sem rede/modelo, o app usa automaticamente o fallback Vosk ($ModelName)." -ForegroundColor Yellow
        }
    }
} else {
    Write-Host "[3b] Download do modelo Faster-Whisper ignorado (-SkipModel)." -ForegroundColor Yellow
}

# 4. Baixar e extrair modelo Vosk PT-BR (fallback)
if (-not $SkipModel) {
    if (-not (Test-Path $ModelsDir)) {
        New-Item -ItemType Directory -Path $ModelsDir -Force | Out-Null
    }

    if (Test-Path $ModelDir) {
        Write-Host "[4/4] Modelo Vosk ja presente em voice_app\models\$ModelName." -ForegroundColor Green
    } else {
        $ZipPath = Join-Path $ModelsDir "$ModelName.zip"
        Write-Host "[4/4] Baixando modelo Vosk PT-BR ($ModelName, ~31 MB)..." -ForegroundColor Cyan
        try {
            [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
            Invoke-WebRequest -Uri $ModelUrl -OutFile $ZipPath -UseBasicParsing
            Write-Host "      Extraindo modelo para voice_app\models\..." -ForegroundColor Cyan
            Expand-Archive -Path $ZipPath -DestinationPath $ModelsDir -Force
            Remove-Item -Path $ZipPath -Force -ErrorAction SilentlyContinue

            if (Test-Path $ModelDir) {
                Write-Host "      Modelo Vosk instalado em voice_app\models\$ModelName." -ForegroundColor Green
            } else {
                Write-Host "[AVISO] Arquivo extraido, mas a pasta $ModelDir nao foi encontrada." -ForegroundColor Yellow
            }
        } catch {
            Write-Host "[ERRO] Falha ao baixar/extrair modelo Vosk: $_" -ForegroundColor Red
            Write-Host "Voce pode baixar manualmente em: $ModelUrl" -ForegroundColor Yellow
            Write-Host "E extrair para: $ModelsDir" -ForegroundColor Yellow
        }
    }
} else {
    Write-Host "[4/4] Download do modelo Vosk ignorado (-SkipModel)." -ForegroundColor Yellow
}

# 5. Instalar UE4SS v3.0.1 e copiar mod RoNVoicePTBR para Ready or Not
Write-Host ""
Write-Host "------------------------------------------------------------" -ForegroundColor Cyan
Write-Host "  Instalacao do UE4SS v3.0.1 e Mod RoNVoicePTBR" -ForegroundColor Cyan
Write-Host "------------------------------------------------------------" -ForegroundColor Cyan

if (-not (Test-Path $Ue4ssModSource)) {
    Write-Host "[AVISO] Pasta do mod nao encontrada em $Ue4ssModSource." -ForegroundColor Yellow
} else {
    if ([string]::IsNullOrWhiteSpace($GamePath)) {
        $DefaultSteamPath = "C:\Program Files (x86)\Steam\steamapps\common\Ready Or Not"
        if (Test-Path $DefaultSteamPath) {
            Write-Host "Pasta padrao detectada: $DefaultSteamPath" -ForegroundColor Gray
        }
        $GamePath = Read-Host "Informe o caminho da pasta 'Ready Or Not' (ou deixe em branco para copiar manualmente depois)"
    }

    if (-not [string]::IsNullOrWhiteSpace($GamePath)) {
        $GamePath = $GamePath.Trim().Trim('"')

        $Win64Candidates = @(
            (Join-Path $GamePath "ReadyOrNot\Binaries\Win64"),
            (Join-Path $GamePath "Binaries\Win64"),
            $GamePath
        )

        $Win64Dir = $null
        foreach ($Candidate in $Win64Candidates) {
            if ((Test-Path $Candidate) -and ($Candidate -match "Binaries\\Win64$")) {
                $Win64Dir = $Candidate
                break
            }
        }

        if (-not $Win64Dir) {
            Write-Host "[ERRO] Nao foi possivel localizar 'ReadyOrNot\Binaries\Win64' em: $GamePath" -ForegroundColor Red
            Write-Host "       Copie manualmente 'ue4ss\Mods\RoNVoicePTBR' para '<Ready Or Not>\ReadyOrNot\Binaries\Win64\Mods\' (ou 'ue4ss\Mods\')." -ForegroundColor Yellow
        } else {
            # 5a. Baixar e extrair UE4SS v3.0.1 se dwmapi.dll nao existir
            $DwmapiPath = Join-Path $Win64Dir "dwmapi.dll"
            if (-not (Test-Path $DwmapiPath)) {
                if (-not $SkipUE4SS) {
                    $Ue4ssTempZip = Join-Path $env:TEMP "UE4SS_v3.0.1.zip"
                    Write-Host "[UE4SS] dwmapi.dll nao encontrado em $Win64Dir." -ForegroundColor Cyan
                    Write-Host "        Baixando UE4SS v3.0.1 de $Ue4ssUrl..." -ForegroundColor Cyan
                    try {
                        [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
                        Invoke-WebRequest -Uri $Ue4ssUrl -OutFile $Ue4ssTempZip -UseBasicParsing
                        Write-Host "        Extraindo UE4SS v3.0.1 para $Win64Dir..." -ForegroundColor Cyan
                        Expand-Archive -Path $Ue4ssTempZip -DestinationPath $Win64Dir -Force
                        Remove-Item -Path $Ue4ssTempZip -Force -ErrorAction SilentlyContinue
                        Write-Host "[OK] UE4SS v3.0.1 extraido em $Win64Dir." -ForegroundColor Green
                    } catch {
                        Write-Host "[ERRO] Falha ao baixar/extrair UE4SS v3.0.1: $_" -ForegroundColor Red
                        Write-Host "       Baixe manualmente em: $Ue4ssUrl" -ForegroundColor Yellow
                    }
                } else {
                    Write-Host "[AVISO] dwmapi.dll nao encontrado e -SkipUE4SS foi informado." -ForegroundColor Yellow
                }
            } else {
                Write-Host "[UE4SS] dwmapi.dll ja presente em $Win64Dir." -ForegroundColor Green
            }

            # 5b. Configurar UE4SS-settings.ini para Ready or Not (UE 5.3.2)
            $IniCandidates = @(
                (Join-Path $Win64Dir "UE4SS-settings.ini"),
                (Join-Path $Win64Dir "ue4ss\UE4SS-settings.ini")
            )
            $IniPath = $IniCandidates | Where-Object { Test-Path $_ } | Select-Object -First 1

            if ($IniPath) {
                Write-Host "[UE4SS] Aplicando configuracoes UE 5.3.2 em $IniPath..." -ForegroundColor Cyan
                Set-IniSetting -FilePath $IniPath -Key "bUseUObjectArrayCache" -Value "false"
                Set-IniSetting -FilePath $IniPath -Key "MajorVersion" -Value "5"
                Set-IniSetting -FilePath $IniPath -Key "MinorVersion" -Value "3"
                Set-IniSetting -FilePath $IniPath -Key "GraphicsAPI" -Value "dx11"
                Set-IniSetting -FilePath $IniPath -Key "ConsoleEnabled" -Value "0"
                Set-IniSetting -FilePath $IniPath -Key "GuiConsoleEnabled" -Value "0"
                Set-IniSetting -FilePath $IniPath -Key "GuiConsoleVisible" -Value "0"
                Set-IniSetting -FilePath $IniPath -Key "HookBeginPlay" -Value "0"
                Write-Host "[OK] UE4SS-settings.ini configurado." -ForegroundColor Green
            } else {
                Write-Host "[AVISO] UE4SS-settings.ini nao encontrado em $Win64Dir." -ForegroundColor Yellow
            }

            # 5c. Detectar pasta Mods real (Win64\Mods ou Win64\ue4ss\Mods)
            $TargetModsDir = $null
            if (Test-Path (Join-Path $Win64Dir "Mods")) {
                $TargetModsDir = Join-Path $Win64Dir "Mods"
            } elseif (Test-Path (Join-Path $Win64Dir "ue4ss\Mods")) {
                $TargetModsDir = Join-Path $Win64Dir "ue4ss\Mods"
            } else {
                $TargetModsDir = Join-Path $Win64Dir "Mods"
                New-Item -ItemType Directory -Path $TargetModsDir -Force | Out-Null
            }

            $DestModDir = Join-Path $TargetModsDir "RoNVoicePTBR"
            Copy-Item -Path $Ue4ssModSource -Destination $TargetModsDir -Recurse -Force
            $EnabledTxt = Join-Path $DestModDir "enabled.txt"
            if (-not (Test-Path $EnabledTxt)) {
                New-Item -ItemType File -Path $EnabledTxt -Force | Out-Null
            }

            $ModsTxtPath = Join-Path $TargetModsDir "mods.txt"
            if (Test-Path $ModsTxtPath) {
                $modsTxtContent = Get-Content -Path $ModsTxtPath -Raw -Encoding UTF8
                if ($modsTxtContent -notmatch "(?im)^\s*RoNVoicePTBR\s*:") {
                    Add-Content -Path $ModsTxtPath -Value "`r`nRoNVoicePTBR : 1" -Encoding UTF8
                }
            }

            Write-Host "[OK] Mod RoNVoicePTBR copiado para: $DestModDir" -ForegroundColor Green
        }
    } else {
        Write-Host "Instalacao do UE4SS / copia do mod ignorada. Copie manualmente quando desejar:" -ForegroundColor Gray
        Write-Host "  De:   $Ue4ssModSource" -ForegroundColor Gray
        Write-Host "  Para: <Ready Or Not>\ReadyOrNot\Binaries\Win64\Mods\RoNVoicePTBR (ou ue4ss\Mods\RoNVoicePTBR)" -ForegroundColor Gray
    }
}

Write-Host ""
Write-Host "============================================================" -ForegroundColor Green
Write-Host "  Instalacao concluida!" -ForegroundColor Green
Write-Host "  Execute run_voice_mod.bat para iniciar o reconhecimento." -ForegroundColor Green
Write-Host "============================================================" -ForegroundColor Green
