# Hardcore Mecha: Revelation (Mecha Revelation) — Respaldo

Paquete: `com.rocketpunchgames.hardcoremecha` · versión 1.0.3 (versionCode 34) · Unity IL2CPP, arm64-v8a
Origen: MuMu Player (Android 15), respaldado el 2026-11-13 con root (adb root).

## Qué hay en el dispositivo (todo respaldado)

| Ubicación en el dispositivo | Tamaño | Copia local |
|---|---|---|
| `/data/app/.../base.apk` | 252 MB | `backup/apk/base.apk` (MD5 igual al APK de la raíz `97be949f-...apk`) |
| `/data/app/.../lib/arm64` (libs extraídas) | 126 MB | `backup/apk/lib/` |
| `/sdcard/Android/data/<pkg>/` (assets descargados) | 1.9 GB | `backup/Android_data/<pkg>/` |
| `/sdcard/Android/obb/<pkg>/` | vacío | `backup/Android_obb/<pkg>/` |
| `/data/data/<pkg>` + `/data/user_de/0/<pkg>` + perfiles ART | 14 MB | `backup/internal/hm_internal.tgz` |
| Carpetas de SDKs chinos en `/sdcard` (`ucgamesdk`, `ShuoWanLibrary`, `shandagames`, `data/com/c3733`, ...) | <1 MB | dentro de `hm_internal.tgz` |
| `dumpsys package` | — | `backup/internal/hm_dumpsys.txt` |

El juego ocupa **~2.1 GB en total**, no 10 GB: se buscó en todo `/data` y `/sdcard`; no hay más archivos suyos.
`Android/data/.../files/`: `DownloadedAssetBundles` (970 MB, 357 bundles), `Resources` (952 MB: Audio, Videos, Static), `il2cpp` (18 MB).
Los 603 archivos de `Android/data` se verificaron por MD5 contra el dispositivo. `backup/MD5SUMS.txt` contiene todos los hashes.

## APK todo-en-uno

`release/HardcoreMecha_v1.0.3_FULL_allinone.apk` (2.14 GiB)

- Es el APK original más una actividad de arranque `com.hmbackup.RestoreActivity` (`build/decoded/smali_classes3/`).
- Lleva dentro `assets/hm_backup/e/...` (todo `Android/data`) e `i/...` (shared_prefs, databases).
- En el primer arranque copia los datos a `Android/data/<pkg>/` (las prefs internas solo si no existen), crea `files/.hm_restored_v1` y abre el launcher original (`com.u8.sdk.permission.U8PermissionActivity`). Los arranques siguientes van directo al juego.
- Firmado con la clave debug (v1+v2+v3). **No se puede instalar encima del juego original** (firma distinta): hay que desinstalar antes.
- Necesita ~4.5 GB libres (APK + datos extraídos). Es un ZIP clásico de más de 2 GB (límite de 4 GB); Android lo acepta, pero algunas herramientas de PC (zipalign, 7-Zip antiguo) pueden fallar con él.

## Para trabajar después

- `build/decoded/`: APK decodificado con apktool (`-s`, dex sin desensamblar).
- `build/AndroidManifest.orig.xml`: manifiesto original.
- Librerías clave: `libil2cpp.so` + `files/il2cpp` (metadata), `libluajit.so`/`libdlua.so` (lógica Lua), `libmsaoaidsec.so` (antitamper/antidebug; modificada en el dispositivo el 2026-11-07).

## Jugar offline (beta, instancia MuMu 1)

- Doble clic en `Jugar_offline.bat` (o `.\Jugar_offline.ps1` en PowerShell). Arranca el emulador si hace falta, conecta adb, redirige los puertos 17001/17002, hace una copia de la partida en `tools/server/players/backups/30499_antes_de_jugar_<fecha>.json`, abre el servidor local en otra ventana y lanza el juego.
- Idioma: `Jugar_offline.bat es` (o `en` / `zh`). Se guarda en la partida, así que basta con hacerlo una vez.
- Al terminar: cierra el juego y la ventana del servidor. La partida se guarda en `tools/server/players/30499.json` en cada acción.
- Si algo falla: el registro del servidor está en `tools/server/logs/` y los errores Lua del juego en `/sdcard/Android/data/com.rocketpunchgames.hardcoremecha/files/DseLog.log`.
- Pantalla negra al arrancar: casi siempre son los puertos redirigidos perdidos; vuelve a lanzar el script.

## APK offline para celular (servidor incluido, sin PC)

`release/HardcoreMecha_v1.0.3_offline_celular.apk` (~2,2 GiB, solo arm64; el firmador lo deja en `build/android/signed/`).
Lleva dentro el juego traducido (todos los parches), Python 3.14 oficial para Android y el servidor offline.

Compilación del 2026-12-19 (marcador `.hm_restored_v4`):
- Salir del juego (Home) y volver ya no lo desconecta: el servidor responde a la comprobación de red (HEAD `/HealthCheck`).
- La tienda de paquetes muestra su catálogo. Los paquetes gratis y los de diamantes se compran normalmente; los de pago real se regalan sin abrir la ventana de pago.
- Se instala encima de la versión anterior (misma clave): vuelve a copiar los datos una vez y la partida del teléfono no se toca.

- Instalar: desinstala antes cualquier otra versión del juego firmada con otra clave y luego instala el APK
  (copiándolo al teléfono o con `adb install`). Primer arranque: copia ~2 GB de datos (unos minutos),
  después muestra «Iniciando servidor offline...» y abre el juego.
- El servidor corre dentro del propio proceso del juego (`libhmmsrv.so` → CPython) y escucha solo en
  `127.0.0.1:17001/17002` del teléfono. Si ya hay otro servidor en esos puertos (por ejemplo el del PC
  mediante `adb reverse`), el interno se aparta y se usa el otro.
- La partida del teléfono vive en `/data/data/com.rocketpunchgames.hardcoremecha/files/hmmsrv/app/tools/server/players/`
  (empieza como copia de `tools/server/players/30499.json` al momento de compilar; reinstalar no la pisa).
  Registro: `files/hmmsrv/server.log` y `.../tools/server/logs/session.jsonl`.
- Inicio de sesión: cualquier cuenta y contraseña sirven (la contraseña debe tener 6+ caracteres, p. ej. `pilot01` / `offline`); en el teléfono
  todas van a la misma partida (UID 30499, variable `HMM_FIXED_UID` que pone `android_main.py`).
- Al actualizar desde una compilación anterior se vuelve a copiar todo (marcador `.hm_restored_vN` en
  `Srv.smali`: súbelo en cada compilación nueva); la partida del teléfono no se toca.

Reconstruir (requiere `sdk/ndk/android-ndk-r30` y `sdk/python-android/x`):

    sh tools/android/build_native.sh                      # libhmmsrv.so + libpython en build/android/lib
    cp build/android/lib/arm64-v8a/*.so build/decoded/lib/arm64-v8a/
    java -jar C:/Windows/apktool/apktool.jar b build/decoded -o build/android/hm_stage2.apk
    py -3.14 -I tools/android/build_apk.py                # + parches, Python, servidor, datos
    java -jar uber-apk-signer.jar -a build/android/HardcoreMecha_v1.0.3_FULL_offline_unsigned.apk --skipZipAlign -o build/android/signed

Arranque: `com.hmbackup.RestoreActivity` (restaura y espera al servidor) y `com.hmbackup.SrvProvider`
(arranca el servidor en cada inicio del proceso, también al volver desde «recientes»).

## Versión TapTap en español (instancia MuMu 0)

- Traducida entera al español y al inglés (2026-12-19). Para regenerarla y subirla, ver «Traducción TapTap» en `re/HALLAZGOS.md`.
- Idioma: con el servidor parado, `cd tools/server` y `HMM_GAME=tap python -I set_language.py 30499 es` (o `en` / `zh`).
- Quedan en chino algunos textos dibujados en imágenes (banners de eventos) y unas pocas etiquetas fijas de las ventanas.
- Etiquetas fijas y banners de la versión TapTap traducidos (2026-12-20): ver `re/HALLAZGOS.md` → "Etiquetas y banners TapTap".

### Jugar la versión TapTap offline (PC, instancia MuMu 0)
- Doble clic en `Jugar_TapTap.bat` (o `.\Jugar_TapTap.ps1`; idioma opcional: `Jugar_TapTap.bat es` / `en` / `zh`). Arranca la instancia 0 si hace falta, conecta adb, redirige 17001/17002, copia la partida a `tools/server/players_tap/backups/30499_antes_de_jugar_<fecha>.json`, abre el servidor en modo TapTap (ventana aparte) y lanza el juego.
- Otra partida: `Jugar_TapTap.bat -Cuenta <nombre>` (o doble clic en `Jugar_TapTap_cuenta_nueva.bat` = cuenta «nuevo», UID 19425). Un nombre nuevo crea un jugador desde cero (nivel 1, en español). La cuenta la elige el servidor (`HMM_FIXED_UID`), no la pantalla de inicio del juego (el botón «Cuenta» de TapTap no funciona offline). Para cambiar de cuenta: cerrar la ventana del servidor y relanzar.
- Beta y TapTap usan los mismos puertos: no abrir los dos servidores a la vez.
- Para reportar un fallo: hora aproximada + captura. Registros: `tools/server/logs_tap/session.jsonl` (servidor) y `/sdcard/Android/data/com.rocketpunchgames.hmm/files/DseLog.log` (errores Lua del juego).
- Energía ilimitada (2026-12-20): `tools/server/config.json` → `"unlimited": {"stamina": 999}`. Antes de cada mensaje del juego el servidor rellena la energía hasta ese valor. `free_diamond` está en `0` (los cristales no se regalan: se ganan jugando).
- Recompensas de primera vez repetibles: `config.json` → `"repeat_first_rewards": true`. Las recompensas de primera superación de cada fase (cristales, materiales...) se vuelven a dar en cada repetición: historia, campaña difícil, materiales, torre, gaiden/eventos y abismo. Ej.: la fase 1-1 da 100 cristales cada vez. `false` = solo una vez, como el juego original.
- Ambos ajustes valen para beta, TapTap y la APK (que copia este config). Reiniciar el servidor tras cambiarlos.

## APK offline TapTap (versión más reciente, res 1.1.167, traducida es/en)

`release/HardcoreMecha_TapTap_offline.apk` (~3,7 GiB, solo arm64). Paquete `com.rocketpunchgames.hmm`
(distinto de la beta: se pueden tener las dos instaladas).

**En inglés:** `release/HardcoreMecha_TapTap_offline_EN.apk`. Mismo juego y misma firma, con imágenes, arranque y partidas nuevas
en inglés. Es el mismo paquete: instalar uno sobre otro (sin desinstalar) conserva la partida, y cada partida mantiene su idioma de
textos (se cambia en Ajustes); las imágenes con texto dibujado van en el idioma del APK.

- Lleva el juego TapTap con todo lo traducido (textos, etiquetas, carteles y los 11.368 diálogos de historia en
  español e inglés), el arreglo de la pantalla negra por idioma, Python 3.14 y el servidor offline dentro.
- Instalar: desinstala antes cualquier otra versión de `com.rocketpunchgames.hmm` (la oficial de TapTap tiene
  otra firma) e instala el APK. Necesita ~6 GB libres (APK + ~1,9 GB de datos que copia la primera vez).
- Primer arranque: copia los datos (unos minutos), arranca el servidor y abre el juego. Aparece el aviso de
  privacidad original del juego (traducido).
- Cuenta: cualquier nombre y contraseña de 6+ caracteres (p. ej. `pilot01` / `offline`). Siempre es la misma
  partida del teléfono (UID 20000). Empieza como partida nueva, en español; el idioma se cambia en Ajustes.
- Funciona sin internet: las URL del chequeo de actualizaciones (hotfix) apuntan al servidor interno, que
  responde «ya está actualizado» (`/…/remote_config.json`, `/hotfix/asset/version.json` y el `.badinfo` parcheado).
- La partida vive en `/data/data/com.rocketpunchgames.hmm/files/hmmsrv/app/tools/server/players_tap/20000.json`.

Reconstruir:

    java -jar C:/Windows/apktool/apktool.jar d -s --no-assets -o build_tap/decoded backup_tap/apk/base.apk
      (+ smali_classes3/com/hmbackup de build/decoded, libs arm64 de build/android/lib, borrar otras ABI,
       manifiesto: RestoreActivity como LAUNCHER y SrvProvider; ya hecho en build_tap/decoded)
    java -jar C:/Windows/apktool/apktool.jar b build_tap/decoded -o build_tap/android/hm_stage2.apk
    py -3.14 -I tools/android/build_apk_tap.py
    java -jar uber-apk-signer.jar -a build_tap/android/HardcoreMecha_TapTap_offline_unsigned.apk --skipZipAlign -o build_tap/android/signed

El bloqueo de internet ya está aplicado en `build_tap/decoded`; para rehacerlo: `sh tools/netblock/apply.sh` (HALLAZGOS «Bloqueo de internet»).

En inglés: `py -3.14 tools/android/make_decoded_en.py`, y luego lo mismo con `build_tap/decoded_en` → `hm_stage2_en.apk`,
`build_apk_tap.py --lang en` y `HardcoreMecha_TapTap_offline_EN_unsigned.apk` (detalles en HALLAZGOS «APK en inglés»).
