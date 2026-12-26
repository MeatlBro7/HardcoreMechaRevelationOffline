# Hardcore Mecha Revelation (TapTap 1.1.167) offline launcher, MuMu instance 0.
#   .\Jugar_TapTap.ps1               -> play (keeps the language already saved)
#   .\Jugar_TapTap.ps1 -Idioma es    -> also set the game language: es | en | zh
#   .\Jugar_TapTap.ps1 -Cuenta nuevo -> play another save (any name; a new name = a brand-new player in Spanish).
#                                       Default account: pilot01 (uid 30499). The server picks the save, not the in-game login.
# The beta (Jugar_offline) and TapTap servers use the same ports: run only one at a time.
# Opens the local server in its own window: closing that window stops the server.
param([ValidateSet('', 'es', 'en', 'zh')][string]$Idioma = '', [string]$Cuenta = 'pilot01')

$ErrorActionPreference = 'Continue'   # adb/monkey write normal output to stderr: not an error
$Root    = $PSScriptRoot
$Server  = Join-Path $Root 'tools\server'
$Python  = 'C:\Users\Usuario\AppData\Local\Programs\Python\Python314\python.exe'
$MuMu    = 'E:\install\MuMuPlayerGlobal\nx_main'
$Adb     = Join-Path $MuMu 'adb.exe'
$Manager = Join-Path $MuMu 'MuMuManager.exe'
$Device  = '127.0.0.1:16384'      # MuMu instance 0 = TapTap
$Pkg     = 'com.rocketpunchgames.hmm'
$env:HMM_GAME = 'tap'             # server + set_language use players_tap/ and logs_tap/
# uid = 10000 + crc32(name) % 89999, same rule as hmm_server.login_response (pilot01 -> 30499)
$Uid     = (& $Python -I -c "import sys,zlib; print(10000 + zlib.crc32(sys.argv[1].encode()) % 89999)" $Cuenta).Trim()
$env:HMM_FIXED_UID = $Uid          # whatever account the game logs in with, the server loads this save

function Paso($t) { Write-Host "==> $t" -ForegroundColor Cyan }

# 1. Emulator (instance 0) running?
$info = & $Manager info -v 0 | Out-String
if ($info -notmatch '"is_android_started":\s*true') {
    Paso 'Arrancando el emulador (instancia 0)...'
    & $Manager control -v 0 launch | Out-Null
    for ($i = 0; $i -lt 40; $i++) {
        Start-Sleep 5
        if ((& $Manager info -v 0 | Out-String) -match '"is_android_started":\s*true') { break }
    }
    Start-Sleep 15
}

# 2. adb + port redirection (lost whenever adb or the emulator restarts)
Paso 'Conectando adb y redirigiendo puertos 17001/17002...'
& $Adb connect $Device | Out-Null
& $Adb -s $Device reverse tcp:17001 tcp:17001 | Out-Null
& $Adb -s $Device reverse tcp:17002 tcp:17002 | Out-Null

# 3. Server already running?
$running = Get-NetTCPConnection -LocalPort 17001 -State Listen -ErrorAction SilentlyContinue
if (-not $running) {
    # 3a. Back up the save before playing (server stopped = safe moment)
    $save = Join-Path $Server "players_tap\$Uid.json"
    if (Test-Path $save) {
        $bk = Join-Path $Server ("players_tap\backups\{0}_antes_de_jugar_{1}.json" -f $Uid, (Get-Date -Format 'yyyyMMdd_HHmmss'))
        Copy-Item $save $bk
        Paso "Cuenta '$Cuenta' (UID $Uid). Copia de la partida: $bk"
    } else {
        Push-Location $Server
        & $Python -I -c "import sys,os; sys.path.insert(0,os.getcwd()); import handlers; handlers.Player(int(sys.argv[1]))" $Uid | Out-Null
        & $Python -I set_language.py $Uid es | Out-Null
        Pop-Location
        Paso "Cuenta nueva '$Cuenta' (UID $Uid) creada desde cero, en español."
    }

    # 3b. Language (optional)
    if ($Idioma) {
        Push-Location $Server
        & $Python -I set_language.py $Uid $Idioma | Out-Null
        Pop-Location
        Paso "Idioma: $Idioma"
    }

    # 3c. Server in its own window
    Paso 'Iniciando el servidor local (ventana aparte; ciérrala al terminar de jugar)...'
    Start-Process -FilePath $Python -ArgumentList '-I', '-u', 'hmm_server.py' -WorkingDirectory $Server
    for ($i = 0; $i -lt 30; $i++) {
        Start-Sleep 1
        if (Get-NetTCPConnection -LocalPort 17001 -State Listen -ErrorAction SilentlyContinue) { break }
    }
} else {
    Paso 'El servidor ya estaba en marcha (si es el de la beta o de otra cuenta, ciérralo y vuelve a lanzar este script).'
    if ($Idioma) { Write-Host '   (El idioma no se cambió: cierra la ventana del servidor y vuelve a lanzar este script.)' -ForegroundColor Yellow }
}

# 4. Game
Paso 'Abriendo el juego...'
& $Adb -s $Device shell am force-stop $Pkg | Out-Null
cmd /c "`"$Adb`" -s $Device shell monkey -p $Pkg -c android.intent.category.LAUNCHER 1 >nul 2>&1"
Write-Host ''
Write-Host 'Listo. La partida se guarda sola en el servidor. Al terminar, cierra el juego y la ventana del servidor.' -ForegroundColor Green
