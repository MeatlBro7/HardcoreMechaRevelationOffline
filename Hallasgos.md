# Hardcore Mecha Revelation: hallazgos para la versión offline

Fecha: 2026-11-13. Juego `com.rocketpunchgames.hardcoremecha` 1.0.3 (versión de recursos 1.1.79).

## Estado del servidor (observado)

- Al pulsar en la pantalla de título aparece `UI.Login.ServerTip`: "服务器维护中，详情请查看游戏公告" (*servidor en mantenimiento, consulta los avisos*).
  El mismo texto existe como código de error `-1015` del SDK de ByteDance.
- La comprobación de versión todavía responde: el remoto devuelve `1.1.79` y el local también es `1.1.79`.
- Los avisos salen en blanco. En los logs aparece `Curl error 60: Certificate has expired` y un 404 en `www.maple-game.com/content_21.version`.
- Hosts que todavía resuelven en DNS, con las conexiones observadas desde el juego:

| Host | IP | Función |
|---|---|---|
| up-te.maple-game.com | 175.24.140.66 (conectado) | versión / configuración remota |
| sdk-authority-yhjj.tfy.fy-game.com | 101.34.191.23 (conectado) | SDK TFY (U8), login/autorización |
| sdk-channel-yhjj.tfy.fy-game.com | 212.129.230.96 | canal U8 |
| www.maple-game.com | 124.95.136.140 | textos legales |
| global-receiver-ta.thinkingdata.cn | 198.11.183.41 | analítica |

**Conclusión:** la versión online del juego no tiene servidor de juego activo. La pantalla de mantenimiento cierra el paso antes del login.

## Arquitectura (observada en el volcado IL2CPP y en el bytecode Lua)

- **Motor:** Unity 2022.3.21f1, IL2CPP arm64, metadata v29 sin cifrar. Hay un motor propio "Dse" encima (`Dse.*`, 2000+ clases `Hmm.*`).
- **Lógica del juego: casi toda en Lua.**
  - `DownloadedAssetBundles/ConfDseLuaFileCollection`: 729 scripts (`Hmm/levels/...`).
  - `ConfDseLuaRecyclableFileCollection`: 5,906 scripts (GUIs, gameplay, red, modelos).
  - Extraídos en `re/ConfDseLua*` (parser raw: `List<{string relativePath, byte[] bytes}>`).
  - Bytecode **Lua 5.3 modificado**: `lua_Number` es punto fijo Q32.32 (LUAC_NUM = `0x0000017280000000` = 370.5). Conserva la información de depuración (nombres de variables y líneas; rutas `D:\U8Sdk\Sources\HMMobile\LuaScripts\...`).
  - Intérpretes: `libdlua.so` / `libluajit.so`.
- **Red:** TCP propio (`DseTcpClient`, `DseNetworkClient`) con **protobuf proto3**. Los 53 `.proto` están **en texto plano y con comentarios** en `re/ConfDseProtoCollection/` (login, entergame, user, mecha, pilot, stage, shop, gacha/lottery, ...).
- **Flujo de login** (Lua `Hmm/net/loginActions/`):
  1. `loginU8SdkLocal` → login en el SDK U8/TFY (userId + token).
  2. `loginAccountByU8Sdk` → servidor de login.
  3. `fetchServerList` (`CLServerList`/`LCServerList` con `ServerState CLOSE/OPEN` y `addr ip:port`) / `fetchServerInfo` (HTTP `/GameServer/Address`).
  4. `connectToGameServer` → `loginGame` → `enterGame`.
  - Existe además un camino de desarrollo: `loginAccount.lua` hace HTTP POST a `/User/LoginDebug` con usuario y contraseña, y hay una plataforma `DsePlainPlatform` sin SDK.
- **Hotfix:** `Dse.Hotfix.DseNewHotfixManager` intenta primero un config local `http://192.168.1.42:8080/CES.SDK/android/ces.zid9.remote/remote_config.json` (resto de desarrollo) y luego el remoto.

## Archivos generados

- `re/il2cpp_dump/`: `dump.cs`, `script.json` (para Ghidra/IDA), `il2cpp.h`, `stringliteral.json`, DummyDll.
- `re/ConfDseLuaFileCollection/`, `re/ConfDseLuaRecyclableFileCollection/`: bytecode Lua por ruta original.
- `re/ConfDseProtoCollection/`: protocolo completo.

## Origen del "mantenimiento" (resuelto, 2026-11-13)

Cadena completa, con el Lua decompilado:

1. `Hmm/gameManager/states/bootstrapState.lua` carga el chunk `Chunks/Network/NetworkSettingsChunk` (dentro de `ConfDseDefBinaryCollection`) y llama a `net.initialize`.
2. `Hmm/net/core.lua`: build `DSE_SHIPPING`. Si `useLocalConfig` es falso, hace `httpGet(remoteConfigUrl)`:
   `https://hmm-cb2.oss-cn-shanghai.aliyuncs.com/cb3prod/environment/android/shipping.json`
3. Ese JSON (copia en `re/remote/shipping.json`) devuelve hoy:
   `serverUrl=https://yhjj-login-prod.tfy.fy-game.com`, **`serverStatus=0`** (0 = Maintenance, 1 = Running),
   `noticeConfigUrl=https://cdn.rocketpunch.cn/cb3prod/gm/notices/config.json`. Ese CDN está muerto, por eso los avisos salen en blanco.
4. `Hmm/guis/window/login/loginWindow.lua`: si `net.getServerStatus() == Maintenance`, muestra `maintenanceTip` y no hace login.

Config local embebida para shipping (no se usa): `serverUrl http://192.168.1.230:17001`, `networkCheckUrl :3080`, `payNotifyUrl :18001/PayNotifyDebug`.
Es una build de **beta cerrada (cb3prod)**; la pantalla dice "当前为测试版本" (*versión de prueba*).

### Flujo de login real (Lua `Hmm/net/loginManager.lua`)
`loginU8Sdk()` (el que usa esta build):
1. `LoginU8SdkLocal`: SDK U8/TFY nativo → `u8UserId`, `u8Token`.
2. `POST {serverUrl}/User/LoginU8` `{userId, token, BuildVersion}` → `{userId, userName, token, result(0=ok), isNew, channelId, timestamp}`.
3. `GET {serverUrl}/GameServer/Address` → `serverAddress` (`ip:port`).
4. `ConnectToGameServer` (TCP) → `LoginGame` → `EnterGame` (protobuf: `login2game.proto`, `entergame.proto`).

`login(username, password)` es el camino de desarrollo sin SDK: `POST /User/LoginDebug {Username, Password, BuildVersion}` y después los pasos 3 y 4.

### Herramientas añadidas
- `tools/unluac/unluac_2025_12_23.jar` (SourceForge, sha256 `98be0fa8…8fcc`).
- `tools/luafix/luafix.py`: convierte el bytecode con números Q32.32 a Lua 5.3 estándar (y al revés, `to_double=False`). Parsea los 6,635 scripts sin fallos.
- `re/lua_std/`: bytecode convertido. `re/lua_src/`: Lua decompilado (6,635 archivos, ~399k líneas, 0 fallos).
  1,392 salen vacíos porque el original ya era un chunk vacío de ~155 bytes (1,354 de ellos en `dse/gui`).
  Solo 2 tienen avisos de unluac: `shootingAbility.lua` y `homing_NightSlaveL_NightBride.lua`.
- Red TCP: `DseTcpPacket` = `uint messageId` + `byte[] data`, `Meta = 4`. El framing exacto está pendiente (`Write` en RVA `0x205B170`).

## Servidor local: estado (2026-11-13)

Funciona de punta a punta hasta la carga del juego (versión mostrada: Ver 0.16.0 / Res 0.16.1):
- `tools/patch/patch_bundles.py`: parches de la misma longitud en dos bundles (copias en `build/patched_bundles/`).
  - `ConfDseDefBinaryCollection`: la URL de entorno de shipping pasa a `http://127.0.0.1:17001/environment/xxx….json`.
  - `ConfDseBuildDefineCollection`: `DSE_U8SDK` pasa a `DSE_U8SDX`, así se muestra el login de usuario y contraseña y no hace falta el SDK chino.
  - Se copian a `Android/data/<pkg>/files/DownloadedAssetBundles/` con root. El juego los acepta: no hay verificación de hash.
- `tools/server/hmm_server.py` (+ `protocodec.py`, codec protobuf propio): HTTP en :17001 y TCP en :17002. En el emulador: `adb reverse tcp:17001 tcp:17001` y `adb reverse tcp:17002 tcp:17002`.
  - Respuestas implementadas: entorno (`serverStatus: 1`), avisos (`{"Tab":"system","List":[]}`), `/User/LoginDebug`, `/GameServer/Address`.
  - Por TCP: `CGLogin`→`GCLogin`, `CGNovice`→`GCNovice`, `CGEnterGame`→`GCEnterGame`, y respuestas vacías automáticas `CGxxx`→`GCxxx`.
  - Registro completo en `tools/server/logs/session.jsonl`.
- **ID de mensaje** = `dse_crc32("protos.Nombre")` (libdlua.so `0x5b9a04`): tabla CRC32 de zlib aplicada MSB-first, sin aumento. Ejemplo: `protos.CGLogin` = `0x1622409b`.
- **Framing TCP** = `[u32 BE longitud total incl. cabecera][u32 BE 4][u32 BE messageId][protobuf]`.
- **Siguiente bloqueo:** `Hmm/models/gameModule.lua:76`, `storyline` es nil dentro de `User:initialize`. El servidor debe enviar los mensajes de mundo (`GCStorylineWorldInfo`, `GCMaterialWorldInfo`, `GCRequestScienceInfo`, …) antes de `GCEnterGame`, y además `GCEnterGame.user_info` con mechas, pilotos y equipos iniciales.

## Hito: menú principal offline (2026-11-13, ~19:53)

Captura: `re/screens/2026-11-13_menu_principal_offline.png`. Corps "Offline", UID 30499, nivel 1, energía 120/120.

Lo que hizo falta para pasar de la pantalla de carga al menú:
- **Datos del juego:** `tools/defs/extract_defs.py` extrae `ConfDseDefBinaryCollection` (20,592 chunks) a `re/defs/content/` más `index.json` (guid → ruta).
  `tools/defs/defbin.py` decodifica el formato binario:
  - Cabecera: magic `0x20170809` + dependencias, luego un pool de cadenas y los datos.
  - Datos: `[clave u32][tag u8][payload]`.
  - Tags conocidos: `00` bool, `02` i32, `05` 4 bytes, `07` fix (Q32.32), `08`/`09`/`0b` 2/3/4 fix, `0c` str, `0e` array, `0f` map, `10` tabla (n hash + m array), `11` ref, `12`/`1e` enum (2 str + i32), `13`/`1c`/`1f` 2 str + valor, `15`/`1b` 3 str + valor, `19` ref corta, `1d` asset.
  - Decodifica 3,611 chunks completos (los de historia, capítulos, niveles, retratos y logros funcionan). Pendientes: `0d`, `16`, `17`, `18`, `20`, … y algunos desfases en chunks de mapas y arte.
- **`tools/server/handlers.py`:** handlers por mensaje y estado persistente por jugador (`tools/server/players/<uid>.json`).
  - Mundos de historia y difícil generados desde los chunks del juego (4+4 capítulos, 61+57 niveles), enviados **antes** de `GCEnterGame`.
  - Retratos, info de perfil, cartera y logros (`box_states` = nº de `starRewards` del chunk).
- **Reglas del cliente descubiertas:**
  - Los escalares ausentes toman su valor por defecto.
  - **Los submensajes ausentes llegan como `nil`.** El servidor rellena todos los submensajes singulares (`Schema.skeleton`).
  - Muchas respuestas deben devolver el id pedido (`theme_id`, `chunk_id`). La respuesta automática copia los campos de la petición con el mismo nombre.
- **Prueba automática:** `tools/server/run_test.sh logs/session.jsonl 40` relanza el juego, entra y muestra el flujo de mensajes y los errores de Lua.

Pendiente inmediato:
- Error no fatal en `seasonPassActivity.lua:421` (`progress` nil).
- Sin mechas ni pilotos: `user_info.mechas/pilots/teams` vacíos. Hay que generarlos desde los chunks (`Hmm/Chunks/Mechas`, `Pilots`) e implementar inicio y fin de nivel (`stage.proto`) para poder jugar misiones.

## Hito: nivel 1-1 jugado y superado offline (2026-11-13, ~20:16)

Capturas en `re/screens/`: `equipo`, `combate_1-1_offline`, `victoria_1-1`.

Flujo verificado de punta a punta:
1. Menú → 出击 → Capítulo 1 → 1-1 → 准备行动 → equipo → 出击.
2. `CGChangeCombatTeam` → `CGStorylineLevelStart` → escena de historia → combate 3D → victoria.
3. `CGStorylineLevelComplete {passed, task_complete {1,2,3}}`: el servidor guarda el progreso en `players/<uid>.json`, desbloquea 1-2 y reenvía `GCStorylineWorldInfo`.
4. Se reproduce la escena posterior de historia.

Añadido en esta fase:
- **`defbin.py` corregido:**
  - Una tabla es `[n u32][typeName u32]` (el segundo campo es el nombre de tipo, no un contador de array).
  - Los records instanciados empiezan con `u32 1` + array de páginas `(nombre, valor)`.
  - La cabecera incluye submapas `(u8, str, str)` y assets `(str guid, str nombre, u8 tipo)`; `header_size` cuenta desde el byte 8.
  - Decodifica unos 4,100 chunks; todos los records y settings que hacen falta funcionan.
- **Plantilla:**
  - 25 mechas y 21 pilotos jugables desde `[MechaListRecord]` y `[PilotListRecord]` (`player && include`).
  - Atributos de mecha por nivel desde `RoguelikeTempMechaLevelAttributeRecord` (columna `Coe`); de piloto desde `PilotLevelAttributeRecord` (`Cor`).
  - Poder de combate = ataque + defensa + 0.167·PV (`ServerSettingsChunk.combatNumFactorSettings`).
  - `User.mechas` y `pilots` son `map<int64,…>` por `instance_id`.
  - 8 equipos de 3 + 2 de apoyo: la interfaz espera más de 3 controles de equipo.
- **Ciencia:** una entrada por `scienceId` de los árboles de logística (1), militar (3) y mecha, con nivel 0 (bloqueada). Sin ellas, `MilitaryScienceTree:getBonusBuffs` falla al entrar en combate.
- **Actividades:** `CGActivityList` declara abierta la actividad 26 (pase de temporada; leída a mano de `SeasonPassSettings`) y `CGGamePassLookup` responde nivel 1. Esto elimina el error del menú principal.
- **Ampliaciones de `Schema.skeleton`:** ahora entra en valores de `map` y elementos `repeated`.

Pendiente:
- Recompensas al completar nivel (primera vez y botín). El cliente no las pide; normalmente el servidor las envía con mensajes de inventario y cartera.
- Consumo de energía, experiencia de mecha y piloto, y subida de nivel.
- Tienda, gacha, misiones, base…: hoy reciben respuestas vacías automáticas.
- Chunks de mecha y piloto (`Hmm/Chunks/Mechas/*`) todavía no decodifican (tags `2c`, `0d`, …). Solo harán falta para calcular estadísticas exactas por mecha.

## Fase: recompensas y progreso (2026-11-13, ~20:30)

Captura: `re/screens/2026-11-13_recompensas_1-2.png`. Nivel 1-2 superado con la pantalla de resultados completa.

`tools/server/rewards.py` usa solo datos del cliente:
- **Botín:** `[LevelDropRecord]` (GUID del nivel → bolsas `first` la primera vez + `droppedID` siempre) → `[DroppedBagRecord]` (`position_1..10`) → `[DroppedGoodsRecord]` (se elige uno por `weight`) → `[DroppableRecord]` (id → chunk). Ejemplo 1-1, primera vez: dinero 3045, material de mecha 3120, experiencia 200, 30 diamantes, experiencia de piloto 2760 y 1 material de construcción.
- **Tipo de objeto** (`ItemAbstractInfoType`) según la ruta del chunk: `Currency`→5, `Chips`→1, `Treasures`→2, `Blueprints`→6, `Portraits`→7, `PilotToken`→8, `PilotGiftItem`→11, resto→0.
- **Monedas de cartera** (ids de `DroppableRecord`): 1 dinero, 2 diamante, 3 diamante de pago, 4 material de mecha, 5 experiencia de jugador, 6 experiencia de piloto.
- **Nivel de jugador** según `Records/User/UserLevelRecord` (`upgradeExperience`, `maxStamina`, `awardStamina` por subida).
- **Mensajes al ganar**, enviados antes de `GCStorylineLevelComplete` porque el cliente registra sus handlers en `beforeEnd`: `GCItemTips` (pantalla de resultados), `GCItemInfo` (bolsa), `GCWalletInfo`, `GCUserBaseInfo` y `GCUserLevelUp`.
- **Pilotos del equipo de combate:** reciben `outputPilotExp` del nivel y suben de nivel según `PilotLevelAttributeRecord`; se envía `GCPilotInfo`.
- **Energía:** `staminaRequirement` del chunk del nivel se descuenta en `CGStorylineLevelStart` (error si no hay suficiente). Regenera 1 cada 6 minutos hasta el máximo del nivel. Al subir de nivel puede superar el máximo, como en el juego original.
- **`CGRequestBag`** devuelve la bolsa real. `CGChangeCombatTeam` se guarda.
- **`CGMechaLevelUp` / `CGPilotLevelUp`:** costes de `MechaLevelRecord` (material de mecha + dinero) y `PilotLevelAttributeRecord` (experiencia de piloto + dinero), con límite en el nivel del jugador. Se recalculan atributos y poder de combate. Probados de forma sintética.
  - En la interfaz se desbloquean al superar **1-6** (`MechaUpgrade` 10014) y **1-9** (`PilotUpgrade` 10025), según `GameModuleUnlockSettings`.
- **`defbin.decode(..., partial=True)`** devuelve lo decodificado hasta el primer tag no soportado. Basta para leer `staminaRequirement`, `outputPilotExp` y `droppedID` de los chunks de nivel.

Pendiente: obtener mechas, pilotos y skins como botín (hoy se ignoran), usar objetos y abrir cajas, tienda, gacha, misiones y base.

## Fase: gacha y tienda (2026-11-13, ~20:45)

Capturas: `re/screens/2026-11-13_tienda.png` y `2026-11-13_gacha_x10.png`.

**Gacha** (`tools/server/gacha.py`; mensajes `CGNeoLotteryGlobalInfo/Info/Start`):
- **Pools activos:** `LotteryChunk_Normal_Mecha`, `_Normal_Pilot` y `_UpMix`.
  - `lotteryInfos[0].lotteryRecord` → línea de `LotteryRecord`: ticket (`Consumable_10018/19/20`), 1 por tirada o 150 diamantes, y `cardGroups` con peso (por ejemplo, 15/95/890).
  - `CardGroupRecord[i].cards` → GUID del mecha o piloto con su peso.
- **Garantía** (`CardGroupFixRateRecord`): dura a 70 (`addRate -1`) y blanda desde la tirada 41 (+0 … +363 de peso al grupo SSR). El grupo SR tiene garantía dura a 10. Los contadores se guardan en `players/<uid>.json` (`gacha_pity`) y se envían como `show_count`, que la interfaz muestra como "N次后必获得SSR".
- **Resultado:**
  - Personaje nuevo: se crea el mecha o piloto (`GCMechaInfo`/`GCPilotInfo`) más `Consumable_10097` ×1.
  - Duplicado: su `MechaToken`/`PilotToken` (tipo 12/8) más el consumible por rareza de `CharacterAccompanyingOutputRecord`.
  - Se envían `GCItemTips` → `GCItemInfo` → `GCWalletInfo` → `GCNeoLotteryInfo` → `GCNeoLotteryStart`.
  - Primero se gastan tickets; lo que falte, a 150 diamantes. Se guarda el historial.
- **Verificado en el juego:** pantalla de pools, tirada ×10 con animación y pantalla de resultados con extras.

**Tienda** (`tools/server/shop.py`; mensajes `CGShopInfo` y `CGShopBuyItem`):
- 5 tiendas de `ShopRecord` (suministros por niveles, especial, skins, temática y arena) con artículos de `[ShopItemsRecord]*`. `shelf_id` es el `id` de la línea, porque así lo busca el cliente.
- Monedas: `id` 0 dinero, 1 diamante, 100 objeto de la bolsa. `num` es la escala de precios.
- En los pools con varias entradas por `groupId` se elige una por peso; se renueva a las 05:00, igual que el límite diario de compras.
- **Verificado en el juego:** compra de 10 tickets por 1,500 diamantes, con la ventana "获得物品".

**Equipo inicial** (2026-11-13, `tools/server/config.json`):
- `starter_roster: "story"` es el trío de la historia: Siren (月莺) con Vincenza Evangelista, Shepherd Type-S con Valeria García y Centurion con Hubert.
  - Se sacó de los equipos dummy de la historia (`DummyTeam_StoryLineLevelGuide3`); Shepherd Type-S y Valeria García también eran los regalos de los pools guía del tutorial (`CardGroupRecord` 30 y 32).
  - `"all"` vuelve a dar todos los mechas y pilotos jugables.
- `starter_wallet` y `starter_items` (10 contratos de reclutamiento normales) son configurables.
- La partida anterior, con todos los mechas, está en `tools/server/players/backups/30499_todos_los_mechas_*.json`. Para recuperarla, se copia como `players/30499.json` con el servidor parado.
- **Verificado:** la cuenta nueva tiene 3 mechas. El gacha ×10 con los tickets de regalo desbloquea personajes nuevos, con su animación de presentación (por ejemplo, 松本 勘探者型 / PC960-3[P] Matsumoto Pathfinder) y el resumen que distingue nuevos y duplicados.

## Fase: misiones, objetos, energía, correo y base (2026-11-13, ~21:05)

Capturas: `misiones_principales`, `misiones_diarias`, `mision_completada` y `correo_bienvenida` en `re/screens/`.

**Decodificador** (`tools/defs/defbin.py`): ahora lee unos 5,300 chunks.
- Correcciones: asset vacío = GUID cuya cadena es `""` (no offset 0); `0d` = asset completo de 12 bytes; `16` = 4 u32 (referencia de línea de record); `17` = 2 str + valor; `20` = 3 str + valor.
- Utilidades: `tools/defs/trace.py` (traza clave/tag/bytes), `peek.py` (contexto de un tag desconocido) y `survey.py` (barrido de todos los chunks).
- Pendientes, solo en arte, mapas y archetypes de combate: `18`, `04`, `06`, `0a`, `2c`, `56`, …

**Misiones** (`tools/server/quests.py`):
- Datos: `[QuestRecord]` (394 misiones) y `Chunks/Quest/{Main,Daily,Weekly,Condition}QuestCategory`.
- Tipos implementados: 1 nivel concreto, 2 unidades con nivel ≥ N, 3 contador de evento, 4 gasto, 5 nivel de jugador, 8 estrellas de capítulo, 9 nivel de una unidad concreta.
- Eventos: LOGIN, LEVEL/MAIN/HARD_MAIN, STAMINA (gastada), LOTTERY, UP_MECHA, PILOT_EXP y SHOPPING, contados por día (05:00), semana (lunes) y total.
- Principales por segmentos (`GCMainTaskSegment`, recompensa de segmento); diarias y semanales con actividad y cofres (`act_reward_infos`); "reclamar todo" (`CGTaskOneKeyGetReward`: 1 principal, 2 diaria, 3 semanal, 5 condición).
- `GCTaskFinish` muestra el aviso al completar. Al reclamar se envía `GCItemTips` antes de la respuesta, porque el cliente espera los dos.
- **Hallazgo:** la misión principal 40101 (superar 1-1) regala **Centurion + Hubert**. El jugador nuevo de la beta empezaba solo con Siren/Vincenza y Shepherd Type-S/Valeria (tutorial), así que el `config.json` "story" ahora tiene 2 unidades.
- Las recompensas de tipo mecha o piloto desbloquean la unidad (`GCMechaInfo`/`GCPilotInfo`) o, si ya la tienes, dan su token (`rewards.UNIT_HOOK`).

**Base:** `user_info.development_builds` incluye los edificios 1–11 a nivel 1 y desbloqueados. Sin ellos, la lista de diarias fallaba (`questItem.gotoAvaiable` → `getDevelopmentBuilding`). Subir de nivel los edificios está pendiente.

**Objetos y energía:**
- `CGUseItem`: cajas (`droppedBagId`) y cajas a elegir (`required_items`). Los objetos de energía son cajas cuyo botín es la moneda `Currency/Stamina`.
- `CGBuyStamina`: `StaminaSettings.buyInfos` (50/100/150… diamantes por +100, límite diario).
- `CGStaminaRecieveRequest`: franjas gratis de `timeSettings`, una vez por día cada una.
- Regeneración: 1 cada 300 s (`StaminaSettings.interval`).

**Correo:** `CGMailList`, `CGMailFetchAttachment`, `CGOneKeyMailFetch`, `CGSetMailRead` y `CGRemoveMail(s)`. Los correos sin `mail_data_id` muestran título y texto tal cual, así que el correo de bienvenida (configurable en `config.json → welcome_mail`) sale en español.

## Fase: modos de juego — material, torre, historia difícil (2026-11-13, ~21:40)

Pruebas hechas con un save de depuración: capítulos 1–3 superados, jugador nivel 25 y unidades nivel 30. Herramienta: `tools/server/debug_unlock.py <uid> backup|restore|<capítulos> [nivel]`. Al terminar se restauró el save real.

**Material (专项委托)** (`modes.py`):
- Datos: `Chunks/Levels/Material/MaterialChapters`, 9 capítulos (créditos, exp, chips ×4, equipo, exp de piloto, habilidad) de 5 niveles cada uno; cada nivel se abre con `unlockLevel` del jugador.
- `MaterialDoubleRewardRecord`: drop doble diario (p. ej. 双倍掉落 0/6) y límite diario por capítulo (`limitTimes`). Se envían en `double_reward_infos` y `limitTimeInfos`; si faltan, Lua falla al comparar con nil.
- Handlers: `CGMaterialWorldInfo`, `CGMaterialLevelStart` (energía + límite), `CGMaterialLevelComplete` (botín de `LevelDropRecord`, doble si toca) y `CGMaterialSweep`.
- Misiones: eventos `MATERIAL` y `MATERIAL:<GOLD|EXP|CHIP|…>`.

**Torre / "推进作战" (Advance Operations)** (en 特种任务):
- Datos: `Chunks/Levels/TowerStage/TowerStage`.
  - `mainTower` = 40 pisos (`TowerStageLevel_01..40`, botín `droppedID` 14000001..40).
  - Recompensas por hito (`chapterRewards`) en los pisos 5, 10 … 40 (bolsas 14010001..8).
- Torre periódica "特雷比亚会战": `towers[1]` = PeriodTower, 3 variantes `PeriodTowerChapter_Tactic0..2` (3 niveles cada una). Se desbloquea en el piso 40, rota cada semana (`resetDay` 1, 05:00) y tiene 9 rasgos elegibles (`selectFeatures`) y premio final `11999901`.
- Protocolo (`world.proto`):
  - `CGTowerChapterInfo` → `Chapter{levels, task_rewards}`.
  - `CGTowerWorldWindow`: ventana de "rush"; se envía start = end = 0 (sin subida automática).
  - `CGTowerLevelStart` → `CGTowerBattleStart` (sin campos: el servidor recuerda el nivel) → `CGTowerBattleEnd` → `CGTowerLevelComplete{passed, task_complete, time}`.
  - `CGTowerChapterTaskReward{point}`, `CGTowerPeriodInfo` (`last_period` = numberId 1..3 de la variante semanal; si no coincide, `periodChapter` queda nil), `CGTowerSelectFeatures`, `CGTowerSelectLevel` y `CGTowerFinalDropped`.
- Reglas del servidor:
  - El piso N se abre al superar el N-1; botín solo la primera vez.
  - El hito se reclama si el piso ≥ punto.
  - La torre periódica se reinicia cada semana (`tower_state`).
  - Misiones: tipo 1 `TOWER_LEVEL` = piso alcanzado; eventos `TOWER` y `TOWER_STAGE_STAR`.
- Verificado en juego:
  - Mapa hexagonal con piso actual y rasgo del piso.
  - Derrota con unidades nivel 1 (recomendado 15).
  - Victoria con "首次通过奖励" 75 diamantes / 770 exp / 10 objetos.
  - El mapa avanza al piso 2.

**Historia difícil (硬核战役 → 变奏):** la pestaña muestra los capítulos "· 变奏". El 1 se abre tras superar el normal; el 3 pide nivel 30. Se jugó 变奏 1-1: costó 10 de energía y dio 3 estrellas con recompensas de primera vez. `GCHardStorylineWorldInfo` se actualiza.

**Visto de paso:** en 特种任务 también están 敌首追猎 (caza de jefes; sale "结算中", en liquidación), 战情搜索 y 游击, sin implementar. En 战场传奇 hay otro modo. El popup de primera recarga (首单馈礼) sale en cada inicio.

## Fase: primera recarga gratis y 战情搜索 (2026-11-13, ~22:00)

**Mapa de tarjetas de 特种任务** (`guis/window/gameMode/challengeControl.lua`):
- 推进作战 = torre.
- 敌首追猎 = probablemente abismo (`abyss.proto`), con estado "结算中".
- 战情搜索 = Bounty.
- 游击战 = se abre tras 变奏 3-5 (roguelike o nave nodriza, por confirmar).
- 竞技场 = arena (`arena.proto`), se abre tras 4-1.

**Primera recarga (首单馈礼), gratis offline** (`handlers.py`):
- Messages: `CGFirstChargeBonusInfo|ShowPopup|ClaimReward`.
- `is_first_charge` is always true.
- `current_index` = días desde el primer contacto (1..3).
- Bolsas por día, de `FirstChargeBonusChunk.rewards`:
  - Día 1: piloto SR 鲁宁宁 (Luningning Macaraeg).
  - Día 2: 3 contratos.
  - Día 3: skin.
- Las marcas `show_on_first_main_screen_after_*` se guardan, así que el aviso deja de salir en cada inicio.
- Verificado en juego (día 1 reclamado y revelación de la piloto).

**战情搜索 / Bounty** (`bounty.py`):
- Datos:
  - `BountyMapChunk`: mapa 21×21, inicio (11,11), 9 objetivos al día, 5 escaneos, CD 30 s.
  - Registros de niveles, preguntas, recompensas y eventos.
  - Eventos encadenados `Chunks/Bounty/Events/*`: tipo 0 fin / 1 elección / 2 combate / 3 premio, con `selections[].next`.
- Mensajes:
  - `CGBountyInfo`.
  - `CGScanOrAnalysis` (1 escanear con la posición del ancla, 2 analizar).
  - `CGBountyLevelAttack`, `CGBountyAnswerQuest`, `CGBountyGetReward`, `CGBountyEventSelect` y `CGBountyEventAttack`.
  - El servidor envía `GCBountyInfo` antes de cada respuesta, porque el cliente reinicia el mapa con ese estado. Los `GCItemTips` llevan `origin_id` 20.
- Reglas del cliente:
  - Encuentra el objetivo si |dx|≤1 y |dy|≤1.
  - La flecha la calcula el cliente con las coordenadas del objetivo.
  - Al acabar el CD pide `CGBountyInfo` y el ancla vuelve a la posición guardada, así que hay que mover el ancla **después** del CD (comportamiento original).
- Decisiones offline: los escaneos se recargan al completar cada objetivo y en el reinicio diario; el último escaneo siempre lo encuentra.
- Verificado:
  - Simulación de un día completo (9 objetivos: combates y eventos).
  - En el juego: mapa, escaneo, flecha y movimiento del ancla.
- **Pendiente:** probar en el juego el análisis y la resolución (combate, preguntas, evento).

**Herramienta:** `tools/server/nav.py` (`main`, `challenge`, `tap`, `shot`). Detecta el menú principal por el color del botón 出击. Se ejecuta con `python` sin `-I`, porque Pillow está en el site de usuario.

## Plan propuesto para la versión offline
1. **Servidor local** (Python): HTTP `/User/LoginU8`, `/User/LoginDebug`, `/GameServer/Address`, `/HealthCheck` y config de entorno (`serverStatus: 1`). Más un servidor de juego TCP con los `.proto`.
2. **Parche mínimo del cliente:**
   - Cambiar `remoteConfigUrl` de shipping en `NetworkSettingsChunk` por una URL local de la misma longitud, o activar `useLocalConfig`.
   - Hacer que el SDK U8/TFY devuelva un login correcto sin red (smali `com.u8.sdk`).
3. **Fase final:** meter el servidor dentro del APK (o en Lua) para que funcione en móviles sin PC.

## Opciones para jugar offline

1. **Servidor privado local (recomendado).** Emular login + servidor de juego con los `.proto` (Python), redirigir hosts/direcciones con un parche mínimo del cliente o con DNS del emulador. El cliente no se toca casi nada. Es el camino más fiel; el trabajo está en implementar las respuestas que espera cada pantalla.
2. **Parchear el Lua del cliente.** Saltar mantenimiento, SDK y servidor, e inyectar datos de jugador falsos. Requiere decompilar y recompilar el bytecode Lua modificado (Q32.32) y reempaquetar los bundles.
3. **Híbrido.** Parche mínimo del cliente (forzar `DsePlainPlatform`/login debug, apuntar a `127.0.0.1` o a la IP del PC) más el servidor local de la opción 1.

## Pendiente

- Decompilar Lua: hace falta unluac (Java) y un conversor de constantes Q32.32 → double para el bytecode.
- Determinar quién decide "mantenimiento": la config remota de `up-te.maple-game.com`, el SDK TFY o el login server. Se puede hacer con Frida hookeando `UnityWebRequest` y el puente U8Sdk, o leyendo `loginManager` decompilado.
- Mensajes de error que aparecen también en el original: `Init.bnk AK_FileNotFound` y `DseLocalizeManager not initialized`.

## Fase: localización / traducción (2026-12-17)

- **Sistema de idiomas propio (Dse):** el bundle `DownloadedAssetBundles/Localization` (13.7 MB, sin typetree) contiene:
  - `DseLanguage` × 3: `zh-Hans`, `en`, `ja`.
  - `DseStringTable` × 3: `StringTable(zh-Hans)`, `StringTable(en)` y `StringTable(ja)`, con **13.312 claves cada una** (`UI.*` 5.513, `Encyclopedia.*` 3.284, `Item.*` 752, `Pilot*`, `Achievement*`, `Roguelike*`, `Quest*`, …).
    - `zh-Hans`: ~330k caracteres, ~279k de ellos CJK.
    - `en`: **no está en inglés**; es chino tradicional de relleno (p. ej. 維京 戰斧).
    - `ja`: casi vacía (6 valores).
  - `DseAssetTable(zh-Hans/en/ja)`: fuentes por idioma (`UI_Text_TextFont`, `UI_Text_TitleFont`, `Font_TMP_*`), con fuentes TMP inglesas propias (`Text_English SDF`, `Title_English SDF`, `Text_English_Original SDF`).
- **Formato raw de StringTable:** cabecera MonoBehaviour (m_Name en offset 28), después `languageId` = 2 strings (código, nombre), `int count` y `count × {string key, string localized}`. Las strings son `int32 len + utf8`, alineadas a 4. El parser está en el scratchpad (`strtable.py`); hay que moverlo a `tools/loc/`.
- **Lua:** casi no tiene literales chinos; usa claves. `dse/localization.lua`: `getLocalizedText(list)` elige `{languageCode, localizedString}` según `currentLanguage.code`.
- **Selector de idioma ya existente** en Ajustes (`basicPreferencesControl` → `Preferences:setTextLanguage`). La lista sale de `Hmm/Chunks/Preferences/UserPreferencesSettingsChunk`.`languageList`: zh-Hans / en / ja (claves `UI.BasicPreferencesControl.Language*`). Voces: Chinese / Japanese.
- **Texto dentro de los Defs** (`ConfDseDefBinaryCollection`): ~323k caracteres CJK en `Hmm/Records`, como LocalizedString inline (lista por idioma).
  - `Avg` (diálogos de historia): ~189k.
  - `Ability`: 46k.
  - `Dropped`: 28k.
  - `ServerSettings`: 18k.
  - `Skin`: 17k.
  - `Buff`: 9k.
  - `SkillEffectDescription`: 7k.
  - `Keyword`: 4k.
  - Resto: menos de 1.2k cada uno.
  - Parte puede ser texto de editor que no se muestra en el juego.
  - Las strings están en un pool con terminador nulo, referenciado por offset u32.
  - `defbin.py` todavía falla en algunos tags (p. ej. 0x18 en `Avg/...Hard_2_7_00`); hay que completarlo antes de extraer.
- **Plan de traducción:**
  1. Extraer tablas y textos de los defs a JSON.
  2. Traducir zh→en con glosario de nombres.
  3. Traducir a español.
  4. Inyectar: inglés en `StringTable(en)` y español en el hueco `ja`, renombrado a "Español", con `AssetTable(ja)` apuntando a fuentes latinas (comprobar glifos á é í ó ú ñ ¿ ¡).
  5. En los defs, añadir/apuntar las entradas `en`/`ja` a strings nuevas añadidas al final del pool.
  - Las imágenes con texto chino quedan fuera en una primera pasada.

## Modos restaurados (2026-12-17): 敌首追猎, 养成返还, 游击战

- **敌首追猎 (Abyss)** → `tools/server/abyss.py`. Reinicio semanal (grupos, recompensas, tramo por nivel) y diario (5 intentos, resistencia de los mechas).
  - Fórmula de puntuación: supervivencia + tiempo. Se comprobó en el juego: 3721 = 2220 + 1501.
  - El cliente necesita un equipo de abyss por cada equipo normal (8 ranuras).
- **养成返还** → `quests.investment_list`/`claim` (`CGRequestInvestmentRewardTask`, `CGInvestmentRewardTaskGetReward`). Si la respuesta va vacía, el cliente rompe en `InvestmentRewardQuest.lua:101`.
- **游击战** usa la versión "neo" (`CGRogue*`, `world.proto`). El set `CGRoguelike*` de `roguelikeWindowState.lua` es una implementación antigua que no se usa. Todo en `tools/server/roguelike.py`.
  - **Mapas:** 3 (`RoguelikeMapLibraryChunk`, longitudes 7/9/13 = 29 capas). Columnas de 1 nodo ("connect") o de 2. Los nodos fijos (`fixedNodes`) usan `levelList` (variantes del jefe).
  - **Pools de nodos:** min/max por entrada; 999 = relleno.
  - **Estados de nodo:** 0 normal / 1 active / 2 completed / 3 disable. `map.id` = índice del mapa (lo usa `getMobStrength`).
  - **Mechas:** las ids de los mechas de prueba son 1..N (índice de `RoguelikeTryMechaRecord`); las de los mechas propios son ≥1000. `CGRogueSelectMecha` inicia la partida.
  - **Mejoras:** tras cada combate el estado pasa a `ItemSelect` y se ofrecen 3 de `RoguelikeItemRecord`, con peso según calidad y origen. En combates normales la mejora sale con un 60 % de probabilidad. Mod y Fixed siempre ofrecen mejora.
  - **Nodos especiales:** Support añade 2 mechas. Repair: modo 0 cura +50 %; modo 1 revive 2 mechas.
  - **Puntuación por tipo** (20/170/340/1580): se acumula en la semana. Las recompensas se reclaman por puntuación, con las bolsas 27000001–27010003.
  - **Reroll:** 10 por partida; cada uno cuesta 1 Consumable_10121. Canje: 10 diamantes = 10 tickets.
  - **Resultado:** el cliente muestra `current_layer + 1`.
  - Probado en el juego: mapa, suministro, combate ganado, selección de mejora, canje, reroll, "结束并结算" y pantalla de resultado.
- **Tiempos de reinicio:** `next_daily_reset_time`/`next_weekly_reset_time` de `UserBaseInfo` van en **milisegundos** (`TimeDate.fromMs`). Antes se enviaban en segundos y todos los contadores semanales marcaban "0秒".
- **Decoder de defs:** etiquetas 0x13/0x1c = 1 string, 0x15/0x1b = 2 strings (guid, hoja). Las variantes "wrap" anteriores se tragaban la clave siguiente.

## 竞技场 (Arena) restaurado (2026-12-17)
- Servidor: `tools/server/arena.py` + handlers `CGArena*` en `handlers.py`. PvP asíncrono contra los 100 robots de
  `Records/Arena/ArenaRobotPlayerRecord` (nombre/retrato de `ArenaRobotPlayerInformationRecord`, equipos de
  `ArenaRobotMechaRecord`/`ArenaRobotPilotRecord`, índices 0-based = `id`).
- Settings: `Chunks/Arena/ArenaModeSettingsChunk` (necesitó tag 0x03 = i64 en defbin). Score inicial 1000, Elo con K por
  rango (`K_Settings`), 5 rivales según `fetchStrategies` (+50..+100 ×1, 0..+50 ×2, -50..0 ×2), refresco gratis cada
  6 min o 5000 créditos, entradas = `Consumable_10028` (1 por reto, +1 cada 5 h hasta 5; compra 6000 créditos→5 o 20 💎→5,
  una vez al día cada una). Victoria/derrota: bolsas `25000000`/`25000001` (30/15 `Currency_ArenaPoint`).
  Al cambiar de semana se otorga la recompensa por rango (`settleSettings`) y se muestra vía `GCArenaInfo.reward`.
- Cliente: `ArenaGameModeRequest` exige GCItemTips + GCArenaChallengeComplete para cerrar la batalla.
  `GCArenaRankList` se envía invertida (el cliente la invierte otra vez).
- **Bug corregido en rewards.item_type**: `Hmm/Chunks/Items/Currency/*` (ArenaPoint, AllianceCoin, …) son consumibles de
  la mochila (itemType 0), NO monedas del wallet; marcarlas como tipo 5 rompía la ventana de resultados
  (`stackedCurrency.lua:25 chunk nil`). Sólo `Hmm/Chunks/Currency/*` es tipo 5.
- `hmm_server.py`: stdout reconfigurado a UTF-8 (con `-I` el print de nombres chinos crasheaba en cp1252 → timeout).
- Verificado en juego: lista de rivales, reto, combate, pantalla de victoria (+15), sellos 挑战成功, historial,
  ranking 1-100 + jugador, refresco con cooldown y compra de entradas.
- 战场传奇 = sólo la tarjeta "非常委托" marcada 活动已结束 (evento).

## 战场传奇 / 非常委托 (Gaiden + evento Kestrel) restaurado (2026-12-17)
- La pestaña 战场传奇 = modo Gaiden (`Chunks/Levels/Gaiden/Gaiden`: capítulos TowerDefense 阵地战, Flopcard 翻牌, Chapter2 = 非常委托
  con 12 niveles incl. 2 sólo-historia). Su estado abierto/cerrado lo calcula el **cliente** con el reloj del dispositivo
  (`os.time()`) contra `closeTime` de los chunks del evento Kestrel (`ThemeActivityManager.new(1000001)` está fijo en
  `enterGame.lua`), por eso salía 活动已结束.
- Arreglo: `tools/patch/patch_bundles.py` ahora también cambia (misma longitud) las fechas de cierre del evento a **2037** (no 2099: `os.time()` del cliente es de 32 bits y 2099 da negativo, «-23095天»):
  `2024-09-15T05:00:00` (x4: Theme/Story/FlopCard/TowerDefense), `2023-10-31T05:00:00` (x2: tienda, misiones),
  `2024-10-31T05:00:00` (lotería), `2024-03-01T05:00:00` (capítulo TowerDefense). Bundle en `build/patched_bundles/`.
  Despliegue en la instancia beta: `adb push` directo a `/sdcard/Android/data/<pkg>/files/DownloadedAssetBundles/` (no hay su).
  Copia del bundle anterior en el emulador: `/data/local/tmp/cdb_orig_backup`.
- Servidor (`handlers.py`, sección Gaiden): `GCGaidenWorldInfo` real al entrar (cada capítulo encadena sus niveles),
  `CGGaidenLevelStart` (resta stamina), `CGGaidenLevelComplete` (recompensas `LevelDropRecord` + exp piloto + tareas),
  `CGGaidenChapterInfo`, `CGReceiveGaidenChapterTaskReward` (`chapterRewardSettings`), `CGGaidenStageSweep`.
  Estado en `p.d['gaiden']`.
- Verificado en juego: tarjeta 非常委托 abierta, mapa, nivel 01 jugado (战斗胜利, recompensas de primera vez, 3/3 tareas),
  nivel 02 desbloqueado, barra 3/30.

## Evento Kestrel 「多重链路」 completo (2026-12-17)
- Módulo `tools/server/event.py` + sección «Kestrel theme event» en `handlers.py`. Estado en `p.d['event']`.
- `CGBusinessActivityInfo` → `is_open: true`: aparece el banner 多重链路 en el menú principal, con 荣誉护卫 (阵地战),
  暴力破解 (翻牌), 非常委托 y 限定UP-弧光 (lotería).
- Misiones del evento (pestaña 4 de 任务): `CGRequestTaskTheme` / `CGTaskThemeComplete` / push `GCTaskThemeCompleteNotify`
  (desde gaiden complete). Record `[QuestThemeRecord]QuestTheme1`: tipo 1 = pasar nivel `arguments[0]`, tipo 2 = completar N
  misiones del tema. La misión 1 apunta a `b709891b…` (no existe en esta build) → alias al 1-1 real `38c2ba12…`.
- Extra drop (`ExtraDropChunk`): pasar un nivel de `activityLevels` da `dropCountOnce` × (dropRatioBase + additionRatio de los
  mechas que se tengan) de 卫兵的荣耀 (Consumable_10099), tope diario `maxDropCount`. `CGRequestExtraDropCount` = contador del día.
- 翻牌: `KestrelFlopCardRecord` (21 capas, coste 5/10/15/20 技术资料 = Consumable_10098). El mapa `cards` usa claves 1..N
  y el cliente manda `index = id-1`. Carta núcleo (rarity 999) = 密钥: revela todo el tablero (state 1), se recoge cada carta con
  `CGDropCard` (state 2); con todo en 2 aparece 进入下一层 → `CGNextCardStage`. Premios de capa 5/10/15/20 con `CGCompleteReward`.
- 阵地战: NO hace falta `GCGaidenStageMechaInfo`: el equipo fijo lo crea el cliente (`DummyManager`, `dummyTeamId`). Pero el cliente
  manda `CGChangeCombatTeam "A"` (nombre del equipo fijo): el servidor ahora sólo acepta equipos reales; antes `GCUserBaseInfo`
  llevaba `combat_team "A"` y el menú principal crasheaba (`user.lua isMechaInCombatTeam`, team nil).
- Lotería del evento: mensajes propios `CGNeoLotteryThemeInfo` / `CGNeoLotteryThemeStart` (theme_id 1000) envolviendo `gacha.py`
  (pools `LotteryChunk_ThemeUp_Mecha/Pilot` añadidos a `POOLS`). Sin respuesta, assert «LotteryId not found in LotteryTheme».
- Tienda del evento = tienda id 4 (`[ShopItemsRecord]ActivityRecord`, paga con 卫兵的荣耀): funciona con los handlers de tienda
  existentes (sólo probada en simulación; la página del evento de la beta no tiene botón de tienda).
- **Orden de mensajes de recompensa (global):** `GCItemInfo`/mechas/cartera ANTES de `GCItemTips`. Si llega la ventana de
  recompensa con un objeto nuevo que aún no está en la bolsa, `itemGetListControl` hace `dse.loadConfByGuid():wait()` y la
  ventana se queda congelada. Cambiado en `rewards.grant`, `gacha.start`, correo y `quests.claim_all`.
- Log de errores Lua del cliente: `/sdcard/Android/data/<pkg>/files/DseLog.log` (líneas `E [hh:mm:ss]`), no sale en logcat.
- Verificado en juego: banner y página del evento, misión 1 cobrada (+50 技术资料), 翻牌 capa 1 completa (密钥 + 8 cartas) y
  capa 2, 荣誉护卫01 jugado y ganado (战斗胜利 + primera vez), lotería 极夜气辉 tirada con diamantes.

## 战情搜索, prueba en el juego (2026-12-17)
- Arreglado: `scan_cooldown` devolvía 1 s al acabar el CD (truncado) y el botón 扫描 quedaba bloqueado; ahora <2 s = 0.
- Escaneo ×5 real en el juego: el 5º encuentra; 解析 abre el objetivo al momento (el fallo de "no se abre" era el CD atascado).
- **绝密报告 (preguntas):** el cliente puntúa; hay que acertar 5/5. Las respuestas salen en el orden de la tabla
  (1 arriba-izq, 2 arriba-der, 3 abajo-izq, 4 abajo-der); la correcta es `BountyQuestionRecord.correctId`. Probado 5/5 → `CGBountyAnswerQuest` → premio.
  El premio (bolsa 29000000) da **uno** de los 4 objetos por peso; la vista previa muestra los posibles. Correcto.
- **Eventos:** 高手建议 (solo texto, premio al final) y 坚守阵地 (texto → combate normal 开始战斗 → `CGBountyEventAttack is_win` → premio → nodo final). Todo bien, contador baja.
  Peculiaridad del cliente: al volver del combate el panel del evento no se abre solo; salir y entrar al mapa lo abre (el servidor manda lo mismo).
- **空天打击/战舰打击 (FPS):** entra bien; se apunta con el joystick de abajo-izq y se dispara en (1415,765). Perdí 2 veces (perder no envía nada). Ganar no verificado en el juego, pero usa la misma ruta de premio que el combate de evento.
- **Objetivo tipo premio (REWARD):** `pointWeights` le da peso 0, así que el juego original nunca lo genera. No se prueba.
- Tras reiniciar el daemon adb se pierden los `adb reverse tcp:17001/17002`: hay que volver a ponerlos o el juego se queda en negro.

## Traducción: herramientas y prueba en el juego (2026-12-17)
- `tools/loc/strtable.py`: `extract` (tablas → `build/loc/orig/<lang>.json`), `build` (sustituye valores de zh-Hans/en/ja, `--name ja=Español` cambia el nombre del idioma) y `roundtrip` (reconstrucción idéntica byte a byte: OK en las 3 tablas).
- **Cambio de idioma sin menú:** la beta oculta el selector en Ajustes (`showSimplePreferences`). El idioma viaja en `UserSettings.text_language` (1 = zh-Hans, 2 = en, 3 = ja), que el servidor envía en `GCSendUserSettings` al entrar (solo si `init = true`).
  - Nuevo handler `CGSaveUserSettings` (guarda los ajustes en la partida).
  - Nueva herramienta `tools/server/set_language.py <uid> zh|en|es` (con el servidor parado).
  - El cliente NO guarda el idioma en el dispositivo: arranca siempre en zh-Hans (idioma por defecto) y solo cambia si el servidor manda `init = true`.
- **Resultado en el juego:**
  - en: las claves traducidas salen en inglés (Missions, Trade Ship, Recruit, Base, Squad). Lo no traducido de la tabla `en` (chino tradicional) sale en cuadros vacíos, porque la fuente inglesa no tiene CJK.
  - es (hueco ja): las tildes funcionan («Escuadrón», fuente M+ 1p). Lo no traducido sale en blanco, porque la tabla ja está vacía.
  - Los botones están pensados para 2 caracteres chinos: las palabras largas se parten («Missi/ons»). Hacen falta textos cortos (Tasks, Shop…), o en algunos casos reducir el tamaño de fuente.
  - Los banners y las imágenes de ayuda llevan el texto dibujado (solo zh-Hans) y no se traducen con las tablas.
- **Pendiente:** texto inline de los Defs (Avg, objetos, habilidades…). El pool de strings tiene los códigos zh-Hans/en/ja; hay que completar `defbin` (tag 0x18 desconocido) para extraerlo y reescribirlo.
- El APK 1.0 no trae la tabla de textos (se descarga al instalar); hay que mirar la instancia 1.0 por si trae inglés oficial.

## Traducción: progreso y segunda prueba (2026-12-17)
- **Flujo de trabajo:** `tools/loc/tm.py` (memoria de traducción zh→en/es por texto, más `tm/key_<lang>.json` para cambios por clave) y `tools/loc/glossary.md` (términos fijos).
  - Hecho: nombres, objetos y la interfaz principal. Son 3173 de 12505 claves y un 14 % de los caracteres.
  - Sin tocar: Encyclopedia (el 40 % de los caracteres), RandomEvent, capítulos, Help/Guide…
- **Excepción al cambiar de idioma:** `DseLocalizationManager.ChangeLanguage` → `LoadTables(nuevo)` vacía `_loadedLocalizeTables` antes de que `ReleaseTables(anterior)` busque ahí las tablas viejas. Resultado: `KeyNotFoundException` con la clave `75b6ecfc…` (la GUID de la tabla zh-Hans), también con el paquete original. Es un fallo del cliente, no de nuestro paquete.
  - El idioma cambia igualmente: las ventanas que se abren después salen traducidas.
  - Las ventanas ya abiertas (el menú principal tras el login) no se refrescan. Basta con abrir cualquier ventana y volver.
  - Lo desensamblé con `re/il2dis.py <va> <va_fin>` (capstone, con nombres sacados de `script.json`).
- `ReplaceFullWidthCurlyBraces`: el cliente convierte `｛0｝` en `{0}` antes de formatear, así que en las traducciones se puede usar `{0}` normal.
- **Ancho de los botones grandes del menú:** caben unos 5-6 caracteres. Uso textos cortos por clave: Tasks/Shop/Event/Sortie, y en español Tareas/Tienda/Evento/Equipo/Atacar.
- Versión de los sistemas de mecha (西锲/佩狄/洛劳/欧利): uso el pinyin (Xiqie/Peidi/Luolao/Ouli) de forma provisional; hay que mirar si la 1.0 trae nombres oficiales.

### Progreso de traducción (2026-12-17, sesión 2)
- Toda la interfaz general (`UI.*` salvo Chapter y RandomEvent) está traducida, incluidas Help, Guide, LevitationWindow (tutorial de combate) y DevelopBuilding: 6389/12505 claves (~96k/325k caracteres).
- Probado en el juego en español: el menú principal, el perfil y la ficha del mecha se ven bien.
- Pendiente fuera de las tablas: «昵称：» y «[□制]» en el perfil, y «突破提升：» en la ficha del mecha. Son texto fijo del prefab o de defs.
- Para el botón 出击 se usa «Atacar» en todas partes (tutoriales incluidos).
- Override `UI.PlaceHolder.Grade` = «Nv.» / «Lv.» (antes «Nivel» se solapaba con el número).
- Claves con ｛0｝ de ancho completo: el validador de tm.py las rechaza; usar overrides por clave.

### Progreso de traducción (2026-12-17, sesión 3)
- Historia de capítulos 1–6 (normal y variación, interludios, prólogos/epílogos, tutoriales y desafíos): `^(UI|Ui)\.Chapter` completo (b023–b026).
- Eventos aleatorios (10 eventos, `^(UI|Ui)\.RandomEvent`) completos (b028–b029).
- Totales: 7208/12505 claves, 145749/324597 caracteres.
- Nombres de capítulo: Control de daños, Operación Ballenera, Sonámbula, Convicción inconclusa, Camino de redención, Bis final.
- Nombres nuevos: Thorir, Sabbas, Dhampir, Luningning, Aliona, Alizee, Behemoth, Ulysses, Ofir, Faustina, Dekker, Arikay, Gustav, Azoulay (Ghislain), Minotauro, Swithun, Malkinis, Gisele, Hokulani; Puerta de Jano, Proyecto Marioneta, Sociedad de Socorro, piedra aullante negra, supresor gravitatorio.
- El juego concatena `ChapterN[_Hard].StoryLevel0.Name` + "3-10" sin espacio: overrides con espacio final y sin "(Variación)" (la pestaña ya lo indica).
- `UI.LevelTask_02/04` acortados por desbordamiento.
- Pendiente visto en juego: tarjeta 敌首追猎 / 挑战次数 sin traducir (glifos □, fuera de las tablas); la fuente estilizada de las tarjetas no tiene acentos (usa otra fuente de reserva).

### Progreso de traducción (2026-12-17, sesión 4: pilotos y mechas)
- Hecho: todo `Pilot.*`, `Passive.*`, `Skin.Pilot.*` (b030–b031), `Skin.Mecha.*` + `Encyclopedia.Mecha.*` (b033), fichas enciclopédicas de Alpha, Arash, Basalt Hallows, Breaker, Centurion, Crimson Flame, Dragoon/Rapier (b034–b035). 0 rechazos. Total 8244/12505 claves, 171k/325k caracteres.
- Nombres nuevos: Graystone (灰石), Destacamento Sonda / Probe Task Force (探针特遣队), Ares Group (战神集团), Hussar (轻骑兵), Hyperion (许珀里翁), Rakshasa, Sapphire/Origin, Extreme Energy Industries, Ejecutores/Enforcers (执行团), Rapier (轻剑), Wasp (胡蜂), Sky Mantis (飞螳), Geier (秃鹫).
- Títulos de sección «<mecha>研发背景（上）…» se generan con scratchpad enc.py.
- Pendiente: fichas de los ~27 mechas restantes (~65k caracteres), Encyclopedia de pilotos (~25k) y Mob (~529 claves).
- (2026-12-18) Fichas b036–b039: Moon Warbler/Nighthawk, Dhampir, Jinroga, Defender, Viking Axe, Typhoon pesado, Renegade/Blade Halberd, Thorn, Knell A5, Round Hammer Asedio/Partículas, Galahad. 8574/12505 claves.
- Glosario nuevo: Ruido Negro (黑噪声), Cazafantasmas, Destacamento Eco (回声特遣队), Justicia Azul, Standard Electromechanical Power, Cangchuan Heavy Industries, General Machinery Group, Nova Industries Group, «Solid Shot» (实心弹), BAE Ground Propulsion Group, Rolls-Howard, Hermandad de las Ruinas, Fevensa / Árbol del Mundo, Arsenal de Ulysses, Guarnición de Tharsis, esqueleto extendido superpesado (超重型扩展骨骼), Fuerza de Defensa de Argure, príncipe Iloan, Paso Marguerite.
- Truco: textos casi duplicados (historia de Graystone en Centurion/Thorn) se reaprovechan con difflib desde la TM.

## Progreso traducción 2026-12-18 (cont.)
- Fichas de mechas (Encyclopedia.<Mecha>.*) completas: lotes b040–b044 (Haze, Forest Keeper, Typhoon, Thunderbolt Experimental/Combate/Móvil, Golem Torbellino, Halberd, Overlord 1000, Gavel, Goliad, Geier EVOL, ArcLight, Matsumoto PC960, naves de la flota y fichas cortas).
- Stats: 9147/12505 claves, 247244/324597 caracteres. Bundle reconstruido y subido (14137022 bytes).
- Glosario nuevo: Hardcore Defense; Centro de I+D de la Isla Changxing; Oficina de Coordinación de Simulación de Combate; Emerald (翡翠石); Thunderbolt tipo S / Móvil / Combate / Experimental; Golem Torbellino; Eagle Owl (雕鸮); Brass Knight (黄铜骑士); Dreamverse (梦界宇宙) y el «Gran Colapso»; Tiamat 1; Aurora (极光); Cosmic Deep Space Mining (环宇深空矿业); Matsumoto Heavy Industries / Explorador; Oficina de Seguridad de Tharsis; Guarnición de Tharsis; Confederación Marciana; Dexa (德克萨); Gulesland (古勒斯兰); Orcus; Xiao Fei (萧菲); Ley de Defensa Armada de las Nuevas Naciones Unidas.
- Pendiente en Encyclopedia: fichas de pilotos (~715 claves restantes incluyendo *_Mob).
- Fichas de pilotos (Encyclopedia.<Piloto>.* y Encyclopedia.Pilots.*) completas: lotes b045–b048, 246 textos, 0 rechazos. Indicativos (infoText2) se dejan en inglés en ambos idiomas (Dancer, Body Bag, Centaur, Star Heron...). Glosario: Weasel Jack-of-All-Trades / Comadreja Todoterreno; Relief Society / Sociedad de Socorro; Fundación Interestelar de Socorro Humanitario; Red Spear / Lanza Roja; Equator Starwalkers / Caminantes Estelares del Ecuador; La Verdadera Destreza (至高之术); Malkinis; Ulysses; Alianza de la Resistencia; Hestia (base espacial); PLAN-B Logistics; Frick-4; Steel Hero (金刚英雄).
- Restante en Encyclopedia: entradas *_Mob (~370 claves) y unas pocas sueltas (Vindicator_*, Hussar_*, etc.).
- Enciclopedia COMPLETA (b049–b050 enemigos/_Mob, 452 textos). Glosario: Cornet (短号), Nuckelavee, Nagual, Antar, Anzu, Packbeast Garrote/Aguijón (驮兽 绞锯/螫刺), Hussar Triturador/Atacante/Fusión, Breaker Tirador, Knell Defensa, Maintainer Comandante, Guardianes de Jano (雅努斯守望者), Comadreja Espectral (灵鼬), Liga de Mechas de Hellas, Round Hammer Apoyo Táctico Pesado, Destacamento Hardcore. Sufijos: "X, especificación Tharsis/Hermandad/Justicia Azul", "(especificación desconocida)", (U)->(D), (F)->(V).
- Logros (b052, 250) y misiones (b054, 199) completos. Glosario: series de logros con sufijo numérico (Peacemaker/Pacificador 01…), chips: Elite-grade/Custom-grade/Experimental-grade/Dual-Color/Specialized (grado élite/personalizado/experimental/bicolor/especializados), Zone Supplies/suministros de zona, roaming enemy forces/fuerzas enemigas errantes, max tier/grado máximo, Mecha Breakthrough/Ruptura de mecha.
- Roguelike/Guerrilla (b056, 237) y Hangar/MechaBay (b057, 89) completos. Los textos con 【】 vacíos son así en el original (el código no los rellena; solo aparece en un DseDefHelp); el validador de tm.py ahora ignora '【】'. Glosario: Marca/Mark, Vulnerable, Carga/Charge, Escolta/Wingman, Explosión de aterrizaje/Landing Blast, Virus electrónico/E-Virus, Colapso/Crash; Nido/Nest, misión de I+D, Protocolo de bonificación, Aumento de valor, Amplificador de chips/módulos.
- Origin (b058, 81) y NeoChips (b059, 78) completos. Ranuras: Liberador de límites, Armazón estructural, Blindaje, Analizador, Base de datos de análisis, Interferidor. Chips: «Dominador», «Exceso de daño», «Sable», «Camaleón», «Danza relámpago», «Réplica», «Despedida», «Solsticio», «Rompespinas», «Mirilla», «Vengador», «Shaolfeist» (绍尔菲斯特, transliteración provisional), «Infiltración». Las líneas «【年前临时，不要翻译】» (marcador de desarrollo) se tradujeron sin la etiqueta.
- Bountry (b061, 69: preguntas de trivia de la Búsqueda de inteligencia) y PilotGift (b062, 58: regalos de afinidad) completos. Los nombres de las revistas 《葡萄弹》 etc. quedan en inglés («Grapeshot», «Shrapnel», «Solid Shot», «Chain Shot»).
- Expedition (b063, 56: misiones de despliegue) y AlliancePlay (b064, 51: zonas de alianza) completos. Glosario: Torre amplificadora, Generador de campo de energía, Reformador geológico, Torre de señales, Planta potabilizadora, mineral de torio/silicio, Ocupación, pilotos de ataque/defensa/apoyo.
- CombatText (b065) y SystemMail (b066) completos. Correos en «usted» (tono formal del original); Sombras sin fin = 无尽幽影; presidente/vicepresidente de alianza = 理事长/副理事长.
- MechaBackgroundStory (b067, 39) y MechaDescription (b068, 40) completos. Términos: Puño propulsado (喷射拳), Puño de impacto explosivo (爆破冲击铁拳), Módulo de Operaciones Tácticas Conjuntas (联合战术行动模组), Oficina de Diseño de Vehículos Tácticos de las Fuerzas Unidas, Shepherd Estándar (牧羊人 基本型), príncipe Iloan, Paso Marguerite, Rolls-Howard.

## Traducción de la tabla de cadenas: completa (b069–b072)
- b069_mt (99): MaterialType, RoguelikeCategory, Notifications, Chip, ActivityeventQuest, DialogueName, Test, VideoTalkRecord.
- b070_x (400): escenarios Background_* (topónimos acuñados: Fevensa, Hibbeston, Knobel, «Santuario»), resúmenes CharacterStories_*.Skip, objetos de Guerrilla RoguelikeItem_* (etiquetas <sprite>/<color> intactas), CombatMessage_00–99, consejos y hangar.
- b071_x (280): Instrument_* del hangar (los marcadores «背景04»… son de relleno del original), naves nodriza (clases White Lion, Lion, Mojave, Sonoran, Manzanillo, Valencia, Cheetah, Jaguar, Antwerp, Eindhoven, Taklamakan, Patagonia), licencias y fragmentos, PilotImpression_*, Green_Avg títulos.
- UI.MaterialLevelCombatTimes usa llaves de ancho completo «｛0｝» en el original. Se conservan tal cual (el validador de tm.py ahora las ignora). Puede ser la causa de «挑战次数4» que no cambia en el juego; queda por comprobar.
- Estado: 12505/12505 claves, 324597/324597 caracteres; 0 claves con CJK en en.json y ja.json. Bundle 14093455 bytes subido al emulador.

### Prueba en el juego con la tabla completa (2026-12-18)
- Vestíbulo, Ataque, Op. especiales, ficha de mecha, rasgos y pantallas de carga: en español.
- Textos fijos de prefab que siguen en chino (salen con cuadros por falta de glifos): tarjeta de Caza de líderes «敌首追猎» y «挑战次数N»; Guerrilla «开始行动», «积分奖励»; «点击空白区域关闭»; «突破提升：»; etiqueta «新». El título «游击战» y las páginas de reglas de Guerrilla son imágenes.
- Ficha de rasgos: la etiqueta «Actual» tapa el final de «[Carga de equipo]».
- **Base (CityDevelopment) se cuelga** en la pantalla de carga: `developmentBuildingUtil.lua:472 assertion failed` en `InitializeResourceBuilding`. Al servidor le faltan los datos de los edificios de recursos. No tiene que ver con la traducción.

## Base (城建) restaurada (2026-12-18)
- Causa del cuelgue: `developmentBuildingUtil.lua` `InitializeResourceBuilding` hace `assert` sobre `user.resourceBuildingManager:getBuilding(type, index)` y el servidor mandaba `GCRequestResourceBuildingInfo` vacío.
- Segundo fallo: `buildingControl.lua` `setup` busca `DevelopmentBuildingRecord(type, level)`; el Gremio (tipo 10) solo tiene nivel 0 y el servidor lo creaba a nivel 1. La migración ahora limita cada edificio al nivel máximo del registro (Gremio → nivel 0, bloqueado).
- Nuevo `tools/server/resbuild.py`:
  - Edificios de recursos según `ResourceDevelopmentBuildingUnlockRecord`: 4 de purificación (tipo 3), 4 de refinería (tipo 4) y 1 depósito de energía (tipo 5); el índice 1 de cada uno empieza construido.
  - Producción `outputPerInterval` cada `outputInterval` s, hasta `storageCapacity` (`ResourceDevelopmentBuildingRecord`). Recurso: 3 → exp. de mecha (17f1b34d…), 4 → créditos, 5 → b0a5c1c0….
  - `CGReceiveResource` entrega lo acumulado; `CGResourceBuildingLevelUp` y `CGResourceBuildingSpeedUpLevelUp` gestionan la mejora.
  - Edificios normales: `CGRequestDevBuildingInfo`, `CGDevBuildingLevelUp` y `CGSpeedUpDevBuildingLevelUp`. Coste: `levelupCurrency`, `levelupItem` y `levelupExtraItem`; requisitos `levelupRequirements`; tiempo `levelupTime`. La aceleración cobra `speedupCurrency` en diamantes gratis. Los params salen del registro.
  - Las marcas de tiempo de `levelup_progress` van en **ms**.
- Probado en el juego: la Base carga en español, la recogida de créditos y de exp. funciona, y el Cuartel general sube de Nv.1 a Nv.2 con cuenta atrás y aceleración gratis.
- Material de mejora: «Herramientas de reforma» (b0363bf0…) y la pieza extra e1df2b54…. A la partida de depuración se le dieron 30 y 10 para la prueba.
- `Capacidad máx.` sustituye a «Almacenamiento máximo» (no cabía).
- Pendiente: los textos «Lv.» de las etiquetas del mapa vienen del prefab (en el panel se lee «Nv.»).

## Textos fijos de prefabs (2026-12-18)
- TMP_Text tail: `i32 _localized | str _textKey | str _fontKey("UI_TMP_*")`. Fixed labels have _localized=1 and an empty key, so they show the Chinese m_text.
- `tools/prefab/scan.py` -> work/scan.json (2726 objects, 578 unique texts, many design placeholders).
- `tools/prefab/labels.tsv`: curated whitelist of 268 static labels. 111 reuse existing keys; 157 new keys UI.Prefab.NNN with en/es.
- `tools/prefab/patch.py <bundles> build/prefab` writes the key into 1342 objects across 41 bundles and generates work/add.json.
- `strtable.py build ... --add tools/prefab/work/add.json` appends the new keys to all 3 tables.
- Push build/prefab/* and Localization to DownloadedAssetBundles.
- Verified in game: Caza de líderes, Intentos:5, Recompensas por puntos, Toca una zona vacía para cerrar, Apodo:, [Copiar].
- Guerrilla «开始行动» and «游击战» are sprites, not text. The 4 TMP «开始行动» are the tower windows' buttons.
- Minor: «Normal» wraps in Settings > Gráficos (narrow box).

## Texturas con texto + arranque en negro (2026-12-18, tarde)
- **Pantalla negra al arrancar: eran dos causas a la vez.**
  1. Se perdieron los `adb reverse tcp:17001/17002` (daemon adb reiniciado / emulador reiniciado).
  2. Bug de la beta: `DseLocalizationSettings` (en el APK, `assets/bin/Data/f822995b…`) tiene zh-Hans por defecto, y al cambiar de idioma `ReleaseTables(zh-Hans)` lanza `KeyNotFound` (clave `75b6ecfc…` = `StringTable(zh-Hans)`).
     - Tras iniciar sesión no es fatal, pero si las preferencias locales guardan Español (se guardan al cerrar Ajustes), `Preferences:setGamePreferences` cambia de idioma en pleno arranque y la cola de comandos queda rota (errores `SetGlobalRTPC already deleted` en bucle).
     - **Arreglo:** `build/lua/ConfDseLuaRecyclableFileCollection` cambia la constante `setLanguage` → `getRealTime` (mismo largo) solo en el proto de `setGamePreferences` (offset 1207765 del MonoBehaviour). El idioma se aplica al iniciar sesión, como antes.
     - `tools/lua53.py` recorre bytecode Lua 5.3 (protos y constantes).
- **Texturas:**
  - `tools/img/list.py` → `work/textures.tsv` (9575 Texture2D).
  - `export.py` / `sheet.py` hacen hojas de contacto.
  - `refs.py <GameObject>` lista las texturas que usa un prefab.
  - `redraw.py <lang>` redibuja según `specs.json` (borrado suavizado, texto ajustado a caja, glow/stroke/hollow/skew).
  - `patch.py <lang>` reinyecta en el mismo formato (ASTC 6x6), partiendo de `build/prefab` si existe; salida en `build/img`.
- **Guerrilla verificado en el juego:** `Title_SRGB` «GUERRILLA», `Text_Action_SRGB` «INICIAR», `Text_Continue_SRGB` «CONTINUAR» (Reference_0204).
- **Catálogo pendiente (~90):**
  - 23 `*_SimpleChinese`.
  - Títulos, etiquetas y banners (`sw_index.txt`: 0, 6, 7, 29, 30, 33, 201-203, 227-231, 238, 239, 247, 248, 251, 278, 330, 331, 333, 334, 354, 355, 358, 359, 364-366, 373, 379, 393-395, 418, 421-424, 427, 438, 441-446, 452, 479, 544-554, 635, 652, 705, 738-740, 754).
  - ~35 páginas de ayuda / tutorial (`HelpWindow_*`, capturas de la Base).
- **Títulos `*_SimpleChinese` (19) redibujados y en el juego** (`tools/img/specs_titles.py` genera sus specs):
  - Encargos (créditos / datos de mejora / habilidad / Ruptura / módulos / certificados), GUARDIA DE HONOR, AVANCE, CAZA DE LÍDERES.
  - PAGA DIARIA, SUMINISTRO EXCLUSIVO, PREMIOS DE FIDELIDAD - BETA, VICTORIA / DERROTA.
  - VENTAJA / EQUILIBRIO / DESVENTAJA, contrato (CONTRATO / Firma del escuadrón / aviso de nombre), ¡A COMBATIR! / ¡BATALLA FINAL!.
  - Verificados en pantalla: AVANCE, CAZA DE LÍDERES, ENCARGO DE CRÉDITOS.
  - `redraw.py` admite ahora `inpaint` (relleno desde el entorno; umbral negativo = texto oscuro) y dibujar `rect`. Cuando hay franjas detrás del texto, el inpaint deja fantasmas por la sombra de los glifos: mejor borrar y repintar la franja con `rect`.
  - `grid.py` saca los originales con una cuadrícula de coordenadas.
- **Etiquetas, banners e iconos (68 texturas más; 87 en total en `specs.json`).** Generadores: `specs_labels.py`, `specs_banners.py` y `specs_buffs.json`.
  - Lobby/base (Reference_0142): LEGIÓN, CONFIRMAR, ATACAR / Pulsa para entrar, BASE / Ir a la Base, ESCUADRÓN, RECLUTAR, avisos de bloqueo (función/módulo no disponible, requiere Legión Nv. 3/6).
  - Combate:
    - SOBRECARGA / PARÁLISIS (también el prefijo de las tiras de números, en 2 líneas) y ¡BIEN!.
    - GUERRILLA · I/II/III y EXPLORACIÓN COMPLETADA.
    - VICTORIA / DERROTA de los minijuegos, PREGUNTAS / COMPLETADO, DESPLIEGUE.
  - Banners:
    - PRIMERA COMPRA (Hotfix_…Ref_0), POTENCIA DE FUEGO, pase de temporada (SUMINISTRO DE CAMPAÑA, premios), BONO DE LA BETA / HASTA UN 400%.
    - SUMINISTROS DE CAMPAÑA + SOLO PRUEBAS, PLAN MODELO, ENLACES MÚLTIPLES, «El Kestrel cae del cielo», OBJETIVOS SPRINT.
    - BNT (Guardia de honor, Fuerza bruta, UP limitado: ArcLight, Encargos especiales), FASE 1/2, PASE.
  - Iconos Roguelike (Reference_0209): se borra el carácter suelto de la esquina sin sustituirlo.
  - Verificado en el juego: lobby (PRIMERA COMPRA, ENLACES MÚLTIPLES), PAGA DIARIA, PLAN MODELO.
  - `redraw.py`: el umbral de `inpaint` > 255 selecciona píxeles blanquecinos (min(rgb) > thr-256), útil sobre fondos amarillos/naranjas. `T(...)` acepta `line_gap` negativo.
- **Pendiente de imágenes:**
  - Banner del lobby 并行线程 (Parallel Threads).
  - Ventana de reembolso de la beta: textura grande 公测返利/最高返利, botón con 前往商店 debajo del texto TMP, «公□当前 累计返还» (texto TMP con un glifo que falta).
  - Marca de agua vertical 通行证 en la tarjeta del pase.
  - Repair/Supply/Support (marca de agua muy tenue).
  - ~35 páginas de ayuda.
- **Rest of the banners (2026-12-18, night). 106 textures in total in `specs.json`.**
  - `specs_rebate.py`:
    - Lobby carousel banners (loaderRecord_01_MainWindow Banner_Up_Pilot «HILOS PARALELOS» and Banner_Up_Mecha «FULGOR POLAR»).
    - Large Activity_Entrance_SRGB art (Reference_0144) «ENLACES MÚLTIPLES».
    - Open-beta rebate window (Reference_0138 OpenBetaCashbackControl):
      - TxtBG2_SRGB «REEMBOLSO BETA» (plate repainted flat with `rect`) and «HASTA UN» (paper rebuilt by `copy`).
      - The glows BNT_TxtLight / TxtLight_01 / TxtLight_02 (前往商店 / 公测当前 / 累计返还) are erased because TMP text sits on top.
  - To find a window's sprites when the MonoBehaviours have no typetree: walk the prefab's RectTransform tree and look in each MonoBehaviour's raw bytes for `00000000 + <path_id of a Sprite in the bundle>` (Image.m_Sprite PPtr).
  - Prefab labels:
    - 累计返还 came with `_localized=0`, so scan.py skipped it.
    - New `tools/prefab/extra.json`, which `patch.py` merges into the scan. patch.py now accepts flag 0 and turns it to 1.
    - Labels «Beta abierta» / «Reembolsado».
  - `specs_recruit.py`, recruit screen (gacha):
    - Pool backgrounds Reference_0083 (ArcLightUp, CrimsonUp, FirstDraw, Mecha_Normal, Pilot MonifaAfolayanUp, Pilot_Normal) and Reference_0142 Lottery_Mecha_Normal «CONTRATO ESTÁNDAR».
    - Tab thumbnails loaderRecord_10_Lottery LotteryCard_*.
    - Names: 极夜气辉 = Fulgor polar / Polar Night Glow; 并行线程 = Hilos paralelos; 腥红烈焰 = Crimson Flame; 限定UP卡池 = Destacado limitado.
    - Titles must start where the Chinese did: the tab column covers the left side of the background.
  - New tools: `tools/img/cropgrid.py` (grid over a crop of the original) and `tools/img/sbs.py` (original | redrawn side by side).
  - Verified in game: lobby (BONO DE LA BETA, ENLACES MÚLTIPLES), rebate window, the 4 recruit tabs.
- **Help pages (2026-12-18, night). 129 textures in `specs.json`.**
  - `tools/img/specs_help.py` covers 23 HelpWindow pages (Reference_0078 + NeoRoguelike02 in Reference_0142):
    - Hangar 1-4, Arena 1-6, Intel Search 1-4, Guerrilla 1-6, Zones 1-3.
  - How it works: each item gives a *rough* box. The script measures the exact box of the light pixels on the original, inpaints it, and draws the translation from there.
    - `P()` = paragraph, wrapped, left aligned, Regular, light grey.
    - `L()` = Bold label.
  - `redraw.py` gained `"wrap": true` (word wrap to the box width) and `line_align`.
  - Arena texts reuse `UI.Help.Arena.ContentDescription1-6`. Card names and descriptions reuse the existing keys: RoguelikeItem_*, RoguelikeCategory, PeriodTowerChooseLevelTypeWindow, RoguelikeLevelTypeName.
  - **Warning:** a script crashed inside `json.dump` (numpy int64) and truncated `specs.json`.
    - Repaired by cutting at the last complete entry. Copy saved in `tools/img/specs_backup_106.json`.
    - `specs_help.py` now writes to `.tmp` and then `os.replace`.
  - Verified in game: the 4 Intel Search help pages.
  - Not done:
    - The 17 `TeachingParalyzeTip_*` images have no text.
    - Tower01/02, Roguelike01-03, MaterialLevelHelp, MotherShipLevelHelp and RoguelikeHelp are UI screenshots with small labels only.
    - Small labels inside screenshots: hangar card headers on a light gradient, arena table headers, the Zones modifier panel.
- **Loading screens (2026-12-18).**
  - The descriptions (`UI.LoadingN.Description`, 5 in Reference_0142 and 2 in loaderRecord_00_Login) had `m_lineSpacing = -50`, tuned for the Chinese font.
    - `tools/prefab/linespacing.py [-15]` changes it in place in `build/prefab` (run it after `patch.py` and before `img/patch.py`).
    - Field: from the float `fontSize` (followed by `fontSizeBase`, weight, autosize, 18, 72), `m_lineSpacing` sits at +48.
    - Checked in game: pages 2-5 are readable, with comfortable spacing.
  - All the texts are already translated. Even so, the **first loading screen** at boot (Loading1, «Ciudades cúpula») appears before the localization loads. It shows its Chinese `m_text`, the «加载中» label and the test-version notice.
  - Accents: the fonts of the `ja` slot (Japanese, from AssetTable(ja)) lack á/ó/ñ/ú in their atlas. TMP takes them from a fallback font (they look slightly different, both in titles and descriptions).
    - Possible fix: point the font GUIDs of AssetTable(ja) to the English ones (AssetTable(en)), if those have the accents.
- **Spanish accents (2026-12-18).**
  - **Cause:**
    - The `ja` slot uses `Text_Japanese_SDFAA` for text (a static atlas of **Nairi**, the English font) and `Title_SimpleChinese SDF` for titles.
    - None of them has á é í ó ú ü ñ ¿. The source fonts shipped with the game (M+ 1p subset, 851Gkktt, Nairi, Return of the Grid) don't have them either.
    - TMP was taking them from Chinese fonts, so the style didn't match.
  - **`tools/fonts/tmpfont.py`:** parser/writer for TMP_FontAsset without typetree, with a 1:1 round trip. Layout:
    - Name, then 20 bytes (hash + material PPtr + hash).
    - Version, GUID of the source font, PPtr to the source, populationMode.
    - FaceInfo: index, family, style, then 18 numbers.
    - Glyph table: 52 bytes per glyph (index, 5 metrics, 4 rect ints, scale, atlasIndex, class).
    - Character table: 80 bytes per character (type, unicode, PPtr to the font, embedded copy of the glyph, glyphIndex, scale).
    - Then the rest: atlases, used/free rects, fallback list (count + PPtrs).
  - **`tools/fonts/accents.py <Localization> <out>`** composes the letters inside the SDF atlas.
    - Each new letter is the base letter plus the font's own mark (´ ¨ ~), merged with a `max` of the distance fields. The dotless í is made from i with its dot removed. ¿ and ¡ come from ? and ! rotated 180°.
    - For Return of the Grid, the marks are drawn by the script as polygons turned into an SDF.
    - It then fills free space in the atlas and appends the glyph and character records.
    - Patched fonts: Text_Japanese/English/SimpleChinese_SDFAA and Title_Japanese/SimpleChinese_SDFAA.
    - Title_English SDF (pt 149) has a full atlas. Instead, `Title_Japanese_SDFAA` is inserted into the fallback list of `Title_SimpleChinese SDF`, right after Title_English SDF.
  - **Pipeline:** after `strtable.py build`, run `python tools/fonts/accents.py build/loc/Localization build/loc/Localization.acc && mv build/loc/Localization.acc build/loc/Localization`.
  - Checked in game: loading screen titles and texts («Administración», «Sometió», «construyó»), Op. especiales («Campaña», «caótico») and the help pages («Búsqueda»).
- **Startup screens in Spanish (2026-12-18, decision: Spanish).**
  - The client always starts in zh-Hans and only switches language once the server sends `text_language` at login. So the title, the notice window, «加载中», the test-version notice and the loading pages read **the zh-Hans table**.
  - Changing the language at startup breaks the command queue (see the `setGamePreferences` note), so instead `build/loc/test/zh-Hans.json` (the zh-Hans override in the pipeline) now carries Spanish for the startup keys:
    - `UI.TestWindow.*`, `UI.NoticeWindow.*` (shortened to «Sistema» / «Eventos»), `UI.LoadingWindow.*`, `UI.LoginWindow.*`, `UI.Login.*`, `UI.LoadingN.*` and `UI.Prefab.046` («帐号» → «Cuenta»).
    - `UI.LoginWindow.Copyright` and `UI.Loading1.Description` are shortened because they didn't fit.
  - Side effect: in zh-Hans mode those texts (including all the loading pages) also show in Spanish.
  - `strtable.py --add`: the value from the language's override now takes priority over the one in add.json.
  - `linespacing.py`: loaderRecord_00_Login (LoadingPage 1, only shown at startup with the zh fonts) uses -40; the rest use -15.
  - Still in Chinese: the logo (硬核机甲启示, it's the game's image) and the «适龄提示» badge (image).

## Ayudas con capturas (Tower01/02 y texturas antiguas)
- Tower01/02 (ayuda de Avance, Reference_0078): rotuladas «Zona actual: 10/5» y «Premios de méritos» (EN: Current zone / Merit Rewards). Verificado en juego (Atacar → Op. especiales → Avance → Campaña de Elysium → «!»).
- Roguelike01-03, RoguelikeHelp, MaterialLevelHelp, MotherShipLevelHelp: solo las usan prefabs antiguos sin entrada addressable (RoguelikeHelp_01..03, RegionalLevelHelp*Control), imposibles de abrir en la beta → no se traducen.
- specs.json: 131 entradas (copia de las 106 previas en tools/img/specs_backup_106.json).

## Logo y distintivo de edad (pantalla de inicio)
- Texturas en `loaderRecord_00_Login`: `HMMLogo_SimpleChinese_LoginWindow` (880x246, 硬核机甲启示) y `Warning_16+` (154x180, CADPA + 适龄提示). `Tips_test` no tiene texto.
- El juego trae su logo latino: `Title_LOGO_ch` (Reference_0142, «HARDCORE MECHA REVELATION» con katakana). `tools/img/logos.py` lo recorta, lo escala a la altura y lo centra en el hueco del logo chino; en el distintivo cambia 适龄提示 por «Edad sugerida» / «Age Rating» (Bahnschrift Bold SemiCondensed).
- Pipeline: `python tools/img/logos.py` después de redraw.py y antes de patch.py. `patch.py` admite ahora un 4.º argumento (regex de bundle) para reconstruir solo uno.
- Verificado en juego (pantalla «Toca para empezar»).

## Arreglos pendientes (2026-12-18, noche)
- **ñ:** `accents.py` usaba la `~` ASCII entera, mucho más alta que una tilde. Ahora `squash()` la reescala a 85 % de ancho y 60 % de alto (`TILDE_SCALE`) en las fuentes de texto; en Return of the Grid (títulos) se deja como estaba porque su `~` ya es una barra.
- **«Actual» en Rasgos:** `UI.MechaSubCategory.Charge` = «[Carga grupal]» (override en `tools/loc/tm/key_es.json`); ya no lo tapa.
- **«Lv.» → «Nv.»:**
  - Tabla: `UI.Placeholder.LevelEng` = «Nv.{0}» y `MechaBay.QuestLevelInfo1-6` = «Nv.N» (key_es).
  - Prefabs: 33 TMP con m_text «Lv.» sin clave (19 en loaderRecord_60_City, 10 en Reference_Scene_076, 2 en MainWindow, Reference_0142, Reference_0198) añadidos a `tools/prefab/extra.json`; `labels.tsv` «Lv.» → UI.Prefab.160 (EN «Lv.», ES «Nv.»).
  - Tras regenerar build/prefab hay que rehacer las texturas de los bundles que están en ambos: `python tools/img/patch.py es $B build/img '^(Reference_0142|loaderRecord_01_MainWindow|loaderRecord_00_Login)$'`.
- Verificado en el juego: mapa de la Base con «Nv.», Rasgos «[Carga grupal] Actual», «Daño» / «Dañar».
- Visto de paso: en el mapa de la Base el icono de mejora en curso tapa el final de los nombres largos («Bahía de investigación/fabricación/datos», «Estación de despliegue»).
- El primer arranque tras subir todos los bundles dio un ANR (el juego tardó en responder); el segundo arrancó normal.

## Nombres de la Base (2026-12-18, noche)
- En el mapa, el icono de producción en curso (reloj) va a unos 12 caracteres del inicio del nombre y tapa los nombres largos. No es una pieza fija del prefab (Building_* no lo tiene), así que se acortan los nombres.
- `tools/loc/rename_es.py` (idempotente) renombra en `tm/es.json` y `tm/key_es.json`, corrigiendo artículos para los masculinos (la→el, de la→del, a la→al, también antes de `<color>`):
  - Bahía de investigación → **Laboratorio**; Bahía de fabricación → **Fábrica**; Estación de despliegue → **Despacho**.
  - Después: `python tools/loc/tm.py tables` y el pipeline de Localization.
- 0 textos con los nombres viejos (logros, objetos, misiones, guías, ayuda). Ninguna imagen los usaba.
- Verificado en el juego: «Nv.1 Laboratorio», «Nv.1 Fábrica», «Nv.1 Despacho» con el reloj al lado.
- Vecinos que se pisaban (las etiquetas van centradas en el edificio): Bahía de datos → **Servidor** (no «Archivo»: choca con «Archivo 1-5» de la enciclopedia y «Archivos secretos»), Bahía de hidrógeno → **Hidrogenera**.
- Si hay que rehacer los renombres: restaurar `tm/es.json` y `tm/key_es.json` previos y ejecutar `rename_es.py` (la lista incluye el paso intermedio «Puesto de envío» → Despacho).
- Verificado en el juego: el mapa de la Base completo, sin solapes.

# Versión 1.0 (instancia MuMu 0, adb 127.0.0.1:16384) — comparación con la beta (2026-12-18)
- Instancia 0 («Android Device»): `com.rocketpunchgames.hardcoremecha` 1.0.3, **versionCode 20**, recursos **1.1.76** (julio 2024). La beta (instancia 1, 16416) es versionCode 34, recursos 1.1.79 (agosto 2024). Se arranca con `MuMuManager.exe control -v 0 launch`.
- El APK de `HCMR v1-0 y v1-0-3/14ee868e…apk` trae solo los recursos base 1.1.58; el resto se descargó en el dispositivo.
- Copia de los datos descargados: `backup10/Android_data/<pkg>/files` (434 archivos, 1.25 GB: 350 bundles, Resources, il2cpp). Falta la copia de `/data/data/<pkg>` (datos internos) antes de tocar nada.
- **Es una build más antigua que la «beta»**: 5,690 scripts Lua (beta 5,906), rutas `D:\UnityProjects\2024CB\…` (beta `D:\U8Sdk\…`). 326 de 349 bundles comunes difieren; 7 bundles solo en la beta (hotfixes de agosto, Reference_0209/0210, Scene_091).
- **Textos:** tablas zh-Hans/en/ja con 10,956 claves (beta 12,505). `en` también es chino (tradicional): **no hay inglés oficial**. 10,912 claves en común, 44 nuevas (evento `UI.Activity2.*`, condiciones de desbloqueo), 345 con texto chino distinto. La memoria de traducción cubre el 97 %: faltan 355 textos (~16.7k caracteres).
- **Protocolo:** casi un subconjunto del de la beta (`re10/ConfDseProtoCollection`, 52 .proto; falta neo_shop; menos mensajes: CGRogueFixed, CGMainTaskSegment*, CGWalletExchangeDiamond, GCUserLevelUp; campo nuevo `adv_arena_rank` en user). Los IDs son `dse_crc32(nombre)`, así que el servidor local es compatible.
- **Conexión:** URL de entorno `https://hmm-cb2.oss-cn-shanghai.aliyuncs.com/U8SDK/environment/Environment_U8SDK_Release.json` en ConfDseDefBinaryCollection (otra longitud que la de la beta). `ConfDseBuildDefineCollection` solo tiene DSE_SHIPPING/ANDROID/HOTFIX: **no hay DSE_U8SDK**, así que probablemente ya usa el login de usuario y contraseña.
- `loginManager.lua` tiene el mismo flujo que en la beta.
- Nueva herramienta: `tools/collection.py <bundle> <dir>` extrae colecciones Dse (Lua, proto). Extraídos en `re10/`.

## Servidor dentro del APK (celular físico)
- CPython oficial 3.14.11 aarch64-linux-android (python.org, embed-only) + lanzador JNI propio
  `tools/android/hmmsrv.c` → `libhmmsrv.so`: `Py_InitializeFromConfig` con `install_signal_handlers=0`
  en un hilo del proceso del juego (Unity conserva sus señales). targetSdk 33 impide exec() desde data,
  por eso no es un proceso aparte.
- Stdlib como `.pyc` hash-unchecked en `python314.zip` (compilado con py 3.14.2, mismo magic); lib-dynload
  sueltos (dlopen desde filesDir sí está permitido). Defs como `re/defs.zip` (gamedata lee zip si no hay carpeta).
- `zipfile` de Python usa ZIP64 desde 2 GiB (ZIP64_LIMIT=2^31-1) y apksig falla con
  «offset + size > source size»: build_apk.py sube el límite a 4 GiB.
- En Windows, `SO_REUSEADDR` deja a un segundo servidor robar los puertos; en Android/Linux no, por eso
  `main()` detecta puertos ocupados y el embebido cede ante `adb reverse`.

## Versión TapTap / 枫语游戏 (2026-12-19) — la más reciente encontrada
- Instalada desde TapTap en la instancia MuMu 0 (adb 16384). Paquete **com.rocketpunchgames.hmm** (otro distinto
  de la beta `...hardcoremecha`), versionName 1.0.3, **versionCode 60** (beta 34, «1.0» 20), targetSdk 30, firma propia
  (META-INF/FYGAME). Editor: 枫语游戏 / Fengyu Game (SDK `com.tfy.sdk`, login por SMS de móvil chino, v2.0.2).
- Recursos: APK trae 1.1.80 (asset_info 2024-10-28); el juego se actualizó en línea a **1.1.167**
  (asset_info 2024-11-25, Hotfix_20241121112704). El CDN seguía respondiendo el 2026-12-19.
- Red: entorno `ob` en `https://yhjj-login-prod.tfy.fy-game.com` (+ `obtest`), avisos en
  `yhjj-download-test.tfy.fy-game.com`. **`enableEncryption = true`** + `libEncryptorP.so` nuevo: el tráfico va cifrado.
- Respaldo: `backup_tap/apk/base.apk` (2,0 GB) y `backup_tap/Android_data/` (1,8 GB, 708 archivos).
  Sin root por adb (`su` no disponible) → sin datos internos. Extraído en `re_tap/` (protos, Lua) y `build/loc_tap/`.
- Protocolo: 1.635 mensajes vs 1.410 de la beta (+225, **0 eliminados**: superconjunto). Nuevos .proto: legion,
  legion_boss_battle, fleet_battle, attribute, stacked_item, store. Sistemas nuevos: Legión/alianza (+ jefe de legión,
  chat, tienda, tareas semanales), batalla de flotas (contratos, acorazados), Mecha Trial, Treasure Hunt, Redeem Points,
  eventos de regreso, pase semanal, tareas por nivel, marcos de retrato/tarjetas.
- Lua: 864 archivos (beta 729). Localization: 14.481 claves (beta 13.312, +1.177) e **inglés oficial** en 12.511 claves
  (la beta tenía 4). Misma historia: 6 capítulos (+ 变奏). PilotName 220→241, MechaName 190→198.
- Configs vivas (2026-12-19, copia en `re_tap/remote/`): `remote_config.json` → `remoteAssetUrl
  .../download/online/ob/android/asset/20241125-1.1.167` (la 1.1.167 es la última publicada); `env_config.json` =
  entornos `ob`/`obtest`, `enableEncryption: true`. La URL de remote_config está en dos archivos serializados del APK
  (`assets/bin/Data/c495d2a3...`, `eac9f4ee...`); la de entornos en `ConfDseNativeLoadContent` y `ConfDseDefBinaryCollection`
  (`environmentConfig.remoteConfigUrl`, con modo `useLocal`/`localEnvironments` como alternativa).
- Login nuevo: paso previo `HotfixCheckVersion` (solo falla con Terminate); `EnterGame` espera que el servidor envíe
  GCNovice, GCRequestBag, GCArenaInfo, GCLegionInfo y mensajes de ThemeActivityFactory. Lua decompilado en `re_tap/lua_src/` (7.197, 0 fallos).

### Port offline a la versión TapTap (2026-12-19) — llega al lobby
- Servidor: `HMM_GAME=tap` (tools/server/gamever.py) → protos/defs de `re_tap/`, partidas en `players_tap/`,
  logs en `logs_tap/`. Sin la variable todo sigue igual para la beta.
- Cliente: `python tools/patch/patch_bundles.py <DownloadedAssetBundles> build_tap/patched_bundles --game tap`
  (URL de entornos → 127.0.0.1 en ConfDseDefBinaryCollection y ConfDseNativeLoadContent; DSE_U8SDK→DSE_U8SDX = login
  de depuración usuario/contraseña). Empujados a `/sdcard/Android/data/com.rocketpunchgames.hmm/files/DownloadedAssetBundles/`
  de la instancia 0 (originales en backup_tap/). `adb reverse tcp:17001/17002` en 127.0.0.1:16384.
- El servidor sirve el JSON de entornos nuevo (`environments`, `defaultEnvironmentName: ob`, `enableEncryption: false`).
- Cambios de EnterGame (handlers.tap_enter_pushes + tapevent.py): antes de GCEnterGame hay que enviar
  GCRequestAchievementInfo(chunk principal de AchievementSettingsChunk), GCBusinessActivityInfo, GCRequestExtraDropCount,
  GCSignSubActivityInfo, GCMechaTrialInfo, GCRedeemPointsSubActivityInfo, GCTreasureHuntSubActivityInfo; después:
  GCNovice, GCRequestBag, GCArenaInfo, GCUserShowInfo, GCLegionInfo(has_legion=false). El orden importa.
- El evento Kestrel (actividad 1000001) trae 5 modos nuevos: Sign, MechaTrial, RedeemPoints(Part2), FleetBattle, TreasureHunt.
- Pendiente: probar modos uno a uno; APK propio (la URL de remote_config del APK sigue apuntando al CDN vivo, que podría
  descargar bundles originales encima de los parcheados); traducción (base: inglés oficial).

### TapTap: modos probados y bundles modificados (2026-12-19)
- **Funciona offline:** historia (mapa y combate 1-1 con 3 estrellas), reclutamiento (tirada x10), hangar, base (recolección e investigación), tareas (principal, diaria, semanal y «reclamar todo»), actividades (楷模计划 y estación de hidrógeno), evento «往日幻震» (abierto, capítulo y combate del 支线剧情).
- **Fechas de evento:** la confianza va hasta 2037 (no 2099: `os.time`/`os.date` son de 32 bits en este Lua).
  - Ojo: **`ConfDseNativeLoadContent` lleva su propia copia de los confs** (con el mismo `KestrelThemeActivityChunk`) y es la que gana. Hay que parchear las fechas en los dos bundles (`EVENT_DATES_TAP` en `PATCHES_TAP`); con solo `ConfDseDefBinaryCollection` el evento sigue «活动已结束».
- **Índice de integridad** `DownloadedAssetBundles/asset_info_<fecha>.badinfo` (también hay uno en el APK, `assets/AssetBundles/*.badinfo`):
  - Registro por bundle: `[i32 índice][i32 8][xxHash64 LE del archivo][i32 tamaño][i32 ubicación: 0 = APK, 1 = descargado]`.
  - Tras parchear bundles: `py -3.14 -I tools/patch/fix_asset_info.py <badinfo original> <bundles originales> build_tap/patched_bundles build_tap/<badinfo>` y subir el resultado junto a los bundles.
  - Si falta un bundle descargado, el juego no arranca (pantalla negra, «Failed to load bundle»); no vuelve a la copia del APK.
- **Reclutamiento TapTap:** solo existen los pools `Normal_Mecha`, `Normal_Pilot`, `UpMix`, `ThemeUp_MechaPart1`, `ThemeUp_PilotPart1`; el cliente lee las cartas de `result_list.item_id`.
- **Evitar:** en la base, tocar el 舰队联络站 congela la interfaz (error del cliente: `targetCenterComp` nil). **Corregido en t11** (`tools/patch/patch_base_tap.py`).
- **Más pushes al entrar (TapTap):** `GCAbyssCoverInfo` ya no lo pide el menú; sin él, 特种任务/战场传奇/纷乱战场 salen vacíos (`coverInfo` nil en `abyssModeButtonControl.lua`). Va en `tap_enter_pushes` (después de GCEnterGame).
- **Firma del evento (盟约馈礼, `Kestrel_SignActivityChunk`):** `CGSignSubActivity` → `tapevent.sign`: un día por jornada (reinicio 05:00), premio = bolsa `drops[n]` de la ronda actual (`signActivityRounds[1]`, la que cierra en 2037).
- **Probado además:** 变奏, 专项委托, 战场传奇 (往日幻震 / 非常委托), 敌首追猎 (abismo), 推进作战 (torre), 战情搜索 (mapa roguelike), 纷乱战场 (机甲试用): todos abren sin errores.
- **Abismo (TapTap):** el modelo ya no pide nada al construirse (en la beta `abyssModeManager.lua` llamaba `requestAbyssTeam()` y `requestAbyssCoverInfo()`). Sin `GCAbyssTeamInfo` empujado al entrar, la pantalla de equipo falla (`selectedTeam` nil). Ambos van en `tap_enter_pushes`.
  - Nuevo `CGAbyssCompleteStage{group, difficulty}` → `GCAbyssCompleteStage{is_first_pass}`; la primera vez se entrega la bolsa `randomGroups[bucket].drops[group][difficulty-1]` (`abyss.complete_stage`). `GCAbyssInfo.complete_infos` = ids `bucket*100 + group*10 + difficulty` (se reinician cada semana).
- **Otras peticiones que TapTap quitó del arranque** (`User:initialize`): cartera, mes, hangar, nave nodriza, lotería, primera compra, etc. Ahora las pide cada ventana al abrirse; no hace falta empujarlas. Solo quedan sin petición el ticker de noticias y UGC (cosméticos).
- **Perfil:** nuevos `CGShowPortraitFrames`/`CGShowBusinessCards` (marcos y fondos de tarjeta; se responden vacíos). `GCUserShowInfo.show_info` ahora lleva mechas/pilotos, progreso de historia y pisos de torre.
- **Campos solo TapTap** (`complete_infos`, `historical_highest_score`): el codificador lanza `KeyError` con campos desconocidos, así que van condicionados a `gamever.GAME == 'tap'` para no romper la beta.
- **Torre:** piso 1 superado offline (recompensas y progreso guardados).

### TapTap: arena, tienda, correo, reclutamiento y reanudar la app (2026-12-19, tarde)
- **Abismo:** el combate completo funciona (derrota → pantalla de resultado). El cuelgue `meleeWarningAction.lua:111` del jefe es intermitente (bug del cliente).
- **Búsqueda (战情搜索):** escaneo/cooldown/flecha al objetivo funcionan (CGBountyInfo / CGScanOrAnalysis).
- **Arena:** desafío → combate → `CGArenaChallengeComplete` → puntos (−14 al perder) + recompensa de participación. OK.
- **Tienda 商船:** el cliente abría la tienda temática de Kestrel (`openThemeShop`) y fallaba en `shopManager.lua:187` porque `KestrelLimitShopActivityChunk.shopIds=[4]` apunta a una tienda que no es `isTheme`. En el juego real esa sub-actividad ya había cerrado (2023-10-31). **No** se parchea esa fecha (quitada de `EVENT_DATES_TAP`); también cierra `KestrelQuestActivityChunk`.
- **Tienda de paquetes (bundle shop, nuevo en TapTap):** `tools/server/bundleshop.py` + handlers `CGAllBundleShops`, `CGBundleShopInfo`, `CGBundleShopBuyItem/FreeDiamond/PaidDiamond/CostItem`, `CGLookPushItem`, `CGMonthCardInfo`, `CGBundleShopCheckDelayedOrders`. Contenido = `BundleRecord.contentId` (DroppedBag). Límites por `purchaseTimes`/`refreshType` (1 diario, 2 semanal, 3 mensual) en `p.d['bundle_shop']`.
  - Paquetes de pago real (RMB): offline se **regalan**. Se entregan (GCItemTips + GCBundleShopInfo) y luego se responde `GCBundleShopBuyItemOrder{error:1, errmsg:''}`. Si la orden sale bien, el cliente abre el SDK de pago TapTap y, al cancelar, `onPayEvent→clear()` peta (`buyingItem` nil) y deja colgada la ventana de recompensa.
  - `off_discount_sec` debe ser 0. Con −1 el cliente pinta un falso "-0" de descuento.
- **Reanudar la app (Home → volver):** `DseNetworkManager.OnApplicationFocus` → `CheckNetworkAvailability` → `IsEndpointReachable(networkCheckUrl)` hace una petición **HEAD**. El servidor no tenía `do_HEAD` (501) → `ForceDisconnect` y la reconexión caducaba ("当前网络连接已超时"). Arreglado con `do_HEAD` → 200 en `hmm_server.py`. **Afecta también a la beta y al APK de celular** (mismo `networkCheckUrl`).
- **Correo:** leer + recoger adjuntos OK.
- **Reclutamiento:** el flujo normal funciona: "点击接收" → revelación → resumen. Si se pulsa "跳过" durante la animación de 10 cartas con SSR/carta nueva, la ventana de cartas queda colgada (flujo `SKIP_CLICKED_HAS_SSR_OR_NEWCARD` del cliente). Se recupera reiniciando y lo obtenido ya está guardado.
- `hmm_server.py`: una respuesta puede incluir `('_sleep', s)` para pausar entre mensajes.

### Traducción TapTap (2026-12-19)
- 100 % de las 14.481 claves en inglés y español (español en el hueco `ja`, nombre «Español»). El inglés oficial
  de TapTap es traducción automática mala; se usa nuestra memoria (tools/loc/tm) y el oficial solo como respaldo.
- Flujo: `HMM_LOC=tap tm.py batch/merge/tables` (lotes b101_tap…b117_tap; el lote escribe además
  `work/<lote>.ref.tsv` con el texto beta de la misma clave para reutilizarlo) → `strtable.py build` →
  `fonts/accents.py` → `patch/fix_asset_info.py` → subir `Localization` + `asset_info_*.badinfo`.
- Términos renombrados en TapTap: 驱逐系/歼击系/压制系 = destructor/interceptor/supresor, 信赖度 = Confianza
  (antes 好感度 = afinidad), 崩解 = Desintegración (glosario en tools/loc/glossary.md).
- ~~TapTap NO tiene el fallo de la beta al cambiar de idioma.~~ **Corrección (2026-12-20):** SÍ lo tiene. En cuanto las preferencias locales guardan un idioma (se guardan al cerrar Ajustes), el arranque se queda en negro: `KeyNotFound 75b6ecfc…` en `ReleaseTables` y luego `SetGlobalRTPC already deleted` en bucle. Arreglo igual que en la beta: `tools/patch/patch_setlang_tap.py <orig> build_tap/patched_bundles/ConfDseLuaRecyclableFileCollection` (constante `setLanguage` → `getRealTime` solo en el proto de `setGamePreferences`, línea 130). `build_avg.sh` ya sube ese bundle.
- Inglés de los diálogos (hueco `en`): `AVG_LANG=en avg.py batch/merge` (memoria `tm_en.json`; el lote lleva la referencia en español en la columna 5). `trjson` junta es+en. Verificado en el juego con la cuenta de prueba «entest» (uid 96245, idioma en).
- Pendiente: textos fijos en prefabs (p. ej. 昵称：) y banners dibujados (首单馈礼, 往日幻震).

### Etiquetas y banners TapTap (2026-12-20)
- Las etiquetas TMP de TapTap ya traen `_textKey`, pero 21 de esas claves faltan en la tabla (p. ej. `UI.Common.Get`, `UI.PilotImformation.*`, `UI.Challenge.Mode*.Name`): se añaden con `strtable.py build ... --add tools/prefab/work_tap/add_keys.json`. `tools/prefab/scankeys.py` las lista (`work_tap/keys.json`).
- Solo 2 etiquetas tenían flag 1 y clave vacía (Reference_0016 研发, Reference_0039 已获取): parcheadas en `build_tap/prefab/`.
- Texturas: `tools/img/maptap.py` mapea las 131 specs de la beta a TapTap por nombre+tamaño → `specs_tap.json` (+ `specs_tap_extra.json` para las que cambiaron: banners de reclutamiento Tarethur/Proyecto «Origen», 往日幻震 = «Sismo del pasado», pack de regalo, fondos de lotería; `null` = no tocar). Flujo: `HMM_LOC=tap redraw.py es` → `HMM_LOC=tap patch.py es <orig> build_tap/img` → copiar a `build_tap/patched_bundles` → `fix_asset_info.py` → push.
- `HelpWindow_PeriodTower02` queda en chino (diseño distinto al de la beta). Las etiquetas pequeñas de las cartas de lotería (限定/特惠/必出/新手/常驻) siguen en chino, como en la beta.
- **Corrección (2026-12-20):** en TapTap la cola de un TMP es `i32 _localized | i32 a | i32 b | str _textKey | str _fontKey` (2 campos extra respecto a la beta), por eso `scan.py` solo veía 2 etiquetas. `tools/prefab/scan_tap.py` → `work_tap/scan2.json` (2460 objetos, 593 textos; la mayoría son marcadores que Lua sobrescribe). `tools/prefab/patch_tap.py <orig> build_tap/prefab` asigna clave por texto: labels.tsv de la beta → `labels_tap.tsv` (textos solo de TapTap, claves nuevas `UI.PrefabTap.NNN`) → cualquier clave de la tabla TapTap con el mismo zh. Parte de `build_tap/patched_bundles` (conserva las texturas). Claves nuevas: `work_tap/add_prefab.json`; juntar con `add_keys.json` en `add_all.json` para `strtable.py --add`. Verificado: "设置称号" → "Elegir título".
- Las texturas mal comparadas en la primera pasada (glob recursivo) se corrigieron: 往日幻震 «Sismo del pasado» (banner del lobby, entrada del evento y botones BNT_* de Reference_0038), título «Regalo del pacto» y su texto de 7 días, «Rastreo de punto crítico», «Fuerza bruta», 4 cartas extra de lotería.
- El título grande de la pantalla de reclutamiento (UP特惠招募 / “起源”计划) está dentro de un vídeo CRI (`Resources/Videos/Lottery/LotteryVideo/*.usm`), no en una textura: queda en chino.
- Energía ilimitada: `handlers.unlimited_topup(p)` se llama en `hmm_server.handle()` antes de cada handler; valores en `config.json` → `unlimited` (stamina 999; free_diamond 0 = desactivado).
- Recompensas de primera vez repetibles: `rewards.repeat_first()` lee `config.json` → `repeat_first_rewards`; se aplica en `rewards.level_rewards` (historia, difícil, gaiden), `modes.level_drop_bags` (materiales), el `if first` de la torre en `handlers.py` y `abyss.complete_stage` (sigue informando `is_first_pass` real). 542 fases tienen bolsa `first`; en total ~33.000 cristales. Probado: 1-1 superada 3 veces → +100 cristales cada vez.

### Diálogos de historia (Avg) en blanco en español (2026-12-20)
- Las líneas de diálogo son LocalizedString inline (tag defs `0x18`: u32 n, n × (u32 código, u32 texto)) en `Hmm/Records/Avg/[AvgDialogueRecord]*`. Solo `zh-Hans` tiene texto; `en`/`ja` apuntan a "" → en español la línea sale vacía (el nombre del personaje sí sale: viene de la tabla).
- Volumen TapTap: Avg 11.368 líneas / ~192k caracteres CJK (sin inglés oficial: solo 96 con `en`). Otros inline: Ability 8.003 (en = relleno chino), Buff 3.653, Skin 2.209 (en oficial casi completo).
- Herramientas: `tools/defs/defbin.py` decodifica 0x18 (`$loc`); `tools/defs/inject_loc.py <content> <out> [tr.json]` añade textos al pool y apunta en/ja (sin traducción → copia el zh); `tools/defs/pack_defs.py` sustituye los registros en ConfDseDefBinaryCollection (blobs alineados a 4) y ConfDseNativeLoadContent (sin alinear; su campo tras el nombre, 0x034d3e88, no hubo que tocarlo). Después fix_asset_info + push.
- **ConfDseNativeLoadContent = un `byte[]`**: el u32 tras `m_Name` es su longitud (bytes que siguen) y Unity exige relleno a 4 tras el array. Si no se actualiza → cuelgue en «正在检查更新»; si no se rellena → crash nativo. `pack_defs.py` ya lo hace.
- **Traducción de diálogos:** `tools/loc/avg/avg.py` (batch/merge/stats/trjson; memoria `tools/loc/avg/tm_es.json`, clave = texto zh). Lotes por capítulo: `batch cNN '<regex de registros>'` → `work/cNN.tsv` (id, registro, hablante, zh) → traduzco en `done/cNN.tsv` (id \t es) → `merge cNN`. Orden: `0_*` prólogo, `1_*`…`6_*` campaña, luego `Hard_*`, `Event_*`, `CharacterStories_*`, `Active_01`.
- **Montar y subir:** `sh tools/defs/build_avg.sh` (trjson → inject_loc → pack_defs desde `build_tap/conf_base` → patched_bundles → fix_asset_info → push + relanzar). Líneas sin traducir llevan el zh.
- **Interlineado:** el cuadro de diálogo (`Typewriter_Dialogue`, AvgWindow en Reference_0016) tenía `lineSpacing -70` (fuente china) → las líneas se pisaban. `tools/prefab/linespacing_tap.py` lo deja en -22 (y -42→-15, -30→-10, -26→-8). Hecho sobre `build_tap/patched_bundles`.
- Hecho 2026-12-20: TODOS los diálogos Avg en español (11.368/11.368 líneas): prólogo, capítulos 1-6, Hard_1-6, ReturnEvent, Event_2/3/4 y CharacterStories R/SR/SSR. Build + push OK, arranque OK (título). En juego solo verificado 1-1. Pendiente: inglés (slot en).
- Hecho 2026-12-20 (noche): TODOS los diálogos Avg también en inglés (11.368/11.368, `AVG_LANG=en avg.py stats`), mismos grupos que el español (done/en_*.tsv). Build + push OK con el parche de setLanguage. Probado con "entest" (uid 96245): título y lobby en inglés sin bucle; al iniciar sesión queda en logcat UNA KeyNotFound 75b6ecfc (ReleaseTables) inofensiva (el juego sigue). Diálogos en juego verificados solo en 1-1.

## APK offline TapTap (2026-12-20)
- `tools/android/build_apk_tap.py` → `release/HardcoreMecha_TapTap_offline.apk` (3,72 GiB; límite zip clásico 4 GiB).
  Base: `build_tap/decoded` (apktool `-s --no-assets`; los assets se copian tal cual de `backup_tap/apk/base.apk`).
  Solo arm64 (se quitan x86/armeabi: con libs x86_64 el instalador podría elegir otra ABI).
- **Hotfix:** `BadUpdateManager` lee `remote_config.json` (primero la URL «local» 192.168.1.42, luego el CDN; ambas en
  `assets/bin/Data/eac9f4ee…` y `c495d2a3…`), después `<remoteAssetUrl>/version.json` y `<remoteAssetUrl>/<assetInfoFilePath>`.
  Si falla algo → `OnError` (bucle de reintentos). Las 3 URL se cambian (misma longitud) a `http://127.0.0.1:17001/xxx…/remote_config.json`
  y el servidor responde `remoteAssetUrl=http://127.0.0.1:17001/hotfix/asset`, `version.json` 1.1.167 y el `.badinfo` parcheado
  (de `re_tap/` en el teléfono, `build_tap/` en el PC) → nada que descargar.
- **Primer arranque:** sin la PlayerPref `recompressSteamingAssets=44e3d52779654313b9e6de39a653cf63` el juego «copia StreamingAssets»:
  pisa Android/data con los bundles 1.1.80 del APK, borra los 1.1.167 (version.json, download_list.bad, Reference_0194+…) y pide
  descargar 1,2 GB. El APK la trae en `hm_backup/i/shared_prefs/com.rocketpunchgames.hmm.v2.playerprefs.xml`.
- Servidor: `env.json` junto a `android_main.py` (HMM_GAME=tap, HMM_FIXED_UID=20000, HMM_DEFAULT_LANG=es). Partida nueva sin save
  incluido; `HMM_DEFAULT_LANG` fija `text_language` de los jugadores nuevos (handlers.default_user_settings).
- Probado en la instancia MuMu 2 (16448, sin adb reverse): título y lobby en español, UID 20000, energía 999.

### Bugs del primer juego en el celular (2026-12-21)
Arreglados en el servidor (`tools/server`); APK reconstruido con marcador `.hm_restored_t2`.
- **Ten pull en varios banners**: el servidor solo conocía 5 pools → `error 1 "unknown lottery"` y el cliente se quedaba en la animación. `gacha.py` POOLS lista ahora los 12 (ThemeUp Part1/Part2 mecha y piloto, Mecha_definitePart1/2, Guide_*, FirstDraw). Además: carta destacada garantizada (`cardFixRecord` con addRate -1 / numLimit; definite = 1.ª SSR siempre destacada, limitados 50/50), pity compartido por `shareDataId` (`_pity` migra contadores viejos).
- **Mensajes que caían en la auto-respuesta vacía** (el cliente creía que funcionaba pero nada se guardaba, o recibía nivel 0):
  - `CGChangePilot` (asignar/quitar piloto; pilot_sn 0 = quitar). Libera al piloto anterior y saca al nuevo de su mecha previo; envía GCMechaInfo/GCPilotInfo de todo lo tocado.
  - `CGMechaUpgrade` = pestaña «Núcleo» del mecha (rango 0..6). `[MechaRankRecord]MechaRankRecord` Main: fila (mecha, level=actual) con `itemCosts` ALTERNATIVOS (ficha del mecha ×1 o genérico ×120); `item` del request = el elegido. Responder `curr_mecha_upgrade` = nuevo nivel; guardado en `mecha.upgrade_level`.
  - `CGPilotBreak` = «Despertar» del espíritu del piloto (`potential`). `Pilot/PilotPotentialLevelCostItemRecord`: token/voucher + `tokenCostNums`/`voucherCostNums`[potential] (Lua usa [potential+1]); opt 1 = ficha, 2 = vale. Máximo = mayor `pilotPotentialLevel` del chunk `pilotPotentialLevels`. Error -4 = materiales insuficientes (el cliente muestra su texto).
  - `CGMechaBreak` / `CGPilotBreakNew` (avance de límite de nivel): `breakRequirement` del chunk apunta a hoja de `[MechaBreakRequirementRecord]` / `[PilotBreakRequirementRecord]` (p. ej. `SR_Assault`, `SR`; ¡ojo, hay hojas con espacio final «SSR_CQC »!), fila level = break_level actual; costes mezclan Cash (wallet) y consumibles (bolsa).
  - Helper `_spend()` en handlers.py: cobra de wallet (Chunks/Currency) o bolsa; deja las entradas a 0 (los instance_id de la bolsa son índices de las claves ordenadas).
- Probado en MuMu instancia 2 con «entest»: núcleo etapa 1, despertar Tier 2→3, quitar/asignar piloto; los 12 pools devuelven 10 resultados.
- Sin implementar aún (siguen en auto-respuesta): `CGMechaSkillLevelup`, `CGMechaEnergySystemLevelup`, `CGPilotPassiveSkillLevelUp`, red de rasgos (`CGActivateTraitGraph*`).

## Regalo de bienvenida (PRIMERA COMPRA) trabado en "Objetos obtenidos" (2026-12-21)
- Ocurrió una sola vez: al terminar el capítulo 1 se desbloquea el módulo Notify; al volver al lobby
  `MainWindowState:checkNeedNotify` activa `forceShowNotify` y la secuencia de avisos abre sola la
  ventana FirstChargeBonus durante la animación "Enter" del lobby (justo tras la batalla). Reclamar el Día 1
  ahí congeló el cliente (el CSPing dejó de llegar 1 s después del reclamo). El servidor sí guardó el premio.
- Desde el banner, con el servidor del PC o el del APK, funciona siempre (probado varias veces).
- Arreglo (handlers.py `_first_charge`): informar siempre `show_on_first_main_screen_after_unlock/purchase = True`
  → `shouldShowPopup()` da false y el cliente nunca abre la ventana solo; se abre desde el banner PRIMERA COMPRA.
- APK reconstruido con marcador t3.
- Nota: al hacer `adb push` a /data/data el archivo queda con dueño u0_a0 y el servidor no puede guardar
  (falla el login). Copiar desde /sdcard y `chown u0_a59:u0_a59` + `chmod 600`.
- Pendiente menor: "Regalo del pacto" muestra "Fin de temporada: 20809 d".

## Nivel de mechas/pilotos topado en 5 (2026-12-21)
- `CGMechaLevelUp`/`CGPilotLevelUp` (y la exp de piloto por batalla) topaban en el nivel del jugador. El cliente
  topa por despertar: `MechaBreakLevelRecord`/`PilotBreakLevelRecord.levelLimit` (break 0→10, 1→20 … 7→80).
  Arreglo: `_level_limit()` en handlers.py. Probado offline: mecha 1→10 con jugador Nv5. Falta APK.

## Misión 1-8 (FPS) y misiones FPS de 战情搜索
- Nivel `1fa92a7bca15b4e4c9eaa7488d445668`, script `levelScriptDesertM08FPS` (mapa `Level_Desert_M08_FPS`).
  Todas las FPS (1-8 y BountyFPS01..10) llaman `setStickDeadZone(0.67)`: la mirilla solo responde con el stick
  al 67 %. Es diseño original. Parche posible: constante Q32.32 `b01e85ab00000000` (única en el bytecode,
  offset 575 de levelScriptDesertM08FPS) en ConfDseLuaFileCollection, misma longitud, con patch_bundles.py.

## Tienda de pago
- BundleShopItemRecord: 58 de 79 artículos con `paymentPrice` (RMB); hoy el servidor los da gratis.
  PaidDiamond (液态恒质) solo sale de esos paquetes (6 元 = 60, 10 por yuan) y no se gasta en ninguna tienda aparte
  (bundleshop gasta free_diamond y luego paid). `CGMonthCardInfo` es un stub: la tarjeta mensual no da diarios.
- (cont.) Hecho: ConfDseLuaFileCollection parcheado (`setStickDeadZone` 0.67 → 0.2, 13 llamadas: todas las
  misiones FPS) en build_tap/patched_bundles + badinfo actualizado con fix_asset_info.py (copia `.bak_t3`).
  Tienda de pago: el usuario decidió dejar los paquetes RMB gratis. APK t4 = nivel de mechas + zona muerta.
  Sin probar en juego (la instancia 2 la estaba usando el usuario).

## Premios de capítulo por cruces (2026-12-21)
- `CGStorylineChapterTaskReward` / `CGHardStorylineChapterTaskReward {chapter_id, point}` caían en la respuesta
  automática vacía. Ahora: `_chapter_task_reward` en handlers.py. Cruces = tareas cumplidas de los niveles del
  capítulo (`task_complete`); umbrales y bolsas en `chapterRewardSettings.chapterRewards` del capítulo.
  Reclamados en `story_rewards` / `hard_story_rewards` y enviados en `Chapter.task_rewards` del mundo.
- Cap. 1: 6 → 50 diamantes; 15 → 50 diamantes + contrato; 30 → (no probado, cuenta con 27). APK t5.

## Banners de reclutamiento (2026-12-22, APK t6)

- **Toques muertos:** `LotteryWindow:showControl` bloquea la entrada (`GuiManager.startBlock`) hasta que se abre el vídeo del banner. `LotteryChunk_UpMix` pide `Lottery_Upmix_Mecha`, que no se incluyó en ninguna versión → `NullReferenceException` en `DseUnityVideoPlayer.OpenMedia`, la cola de comandos queda rota (`HideControl has already been deleted` en cada fotograma) y se congela toda la interfaz.
- **Banners repetidos:** los `ThemeUp` llegan por `GCNeoLotteryThemeInfo`; no hay que repetirlos en `GCNeoLotteryGlobalInfo`. `gacha.LISTED` deja solo Normal_Mecha y Normal_Pilot. Ocultos: UpMix, Guide_* (copias de tutorial) y FirstDraw (novato; su bolsa no tiene SSR). `start()` los sigue aceptando. En la beta solo se oculta UpMix (APK beta sin regenerar).
- **Animación congelada:** `Lottery_Mecha_Up(_Definite).usm` van a 60 fps; el decodificador de MuMu da ~42 fps a 1920x864 (`logcat | grep NemuAvcDiag`: wall_fps < pts_fps) y CRI descarta todos los fotogramas tardíos. `tools/patch/usm_30fps.py` los pasa a 30 fps (Media Foundation, sin ffmpeg) → `build_tap/patched_videos/`, que `build_apk_tap.py` superpone. Desde el t7 (2026-12-22) también LoginVideo, OP, Prologue_*, Countdown_* y Level1_1_Mars (quedan originales solo los Lottery_Mecha_BasaltHallows, sin uso). OJO: los vídeos que ningún hotfix cambió (OP, prólogo, Countdown, Level1_1_Mars, Lottery_Character_*) se abren desde `assets/Videos/` del APK, no desde `files/Resources/Videos`; `build_apk_tap.py` sustituye ambas copias. Verificado en juego: título (239/241 fotogramas con movimiento; antes 61/209), OP (puesto en el lugar del título) y Level1_1_Mars en la 1-1. Los del prólogo, OP y Countdown pasaron a 20 fps en el t8 (ver «Prólogo»).
- `remain_time_sec` (99 días) en `GCNeoLotteryThemeInfo`: antes salía «Cierre en 0 s».
- La parte 2 (Jinroga / Green) usa el vídeo y el texto de la parte 1 en los propios datos del juego.

## Prólogo jugable (2026-12-22, APK t8)

- **Repetirlo:** la tarjeta «Prólogo: Punto crítico», a la izquierda del capítulo 1, lo lanza en cualquier cuenta sin ayuda del servidor (`PrologueChapter.testStart()`): 5 misiones, BattleMovie, OP y vuelta al lobby. Jugado entero.
- **Cuenta nueva:** arranca sola si `GCNovice` lleva `is_novice=True, skip_all=False`. `novice_start()` en handlers.py lo pone en `new_state` (solo TapTap); `CGUpdateNovice` guarda el avance por misión y `is_novice=False` al terminar. Final: OP, Avg Level0_14, nombre del escuadrón (`CGChangeCorpsName`), Avg Level0_15, lobby. Las cuentas sin `novice` siguen con `skip_all=True`.
- **Guías del lobby:** el servidor las manda como hechas (`GUIDES_DONE`), pero `NoviceGuideUtil.initialize` lo ignoraba si `checkRealComplete()` fallaba, y salían justo tras el prólogo (piden mechas que regalaba el servidor real). `tools/patch/patch_guides_tap.py` anula ese salto (JMP +0) en ConfDseLuaRecyclableFileCollection.
- **Vídeos a 20 fps:** a 30 fps no hay margen (CRI decodifica como mucho un fotograma por fotograma de juego, ~30/s en MuMu, y menos con dos vídeos): un retraso al cargar no se recupera nunca y la imagen queda congelada. `usm_30fps.py in out bitrate 1 20` para OP, Countdown_1-3, Prologue_01/02/04/05_x y Prologue_Sky_BgCloud. OP verificado en su sitio: de 3 fotogramas con movimiento a fluido.
- **Renglones solapados:** el cuadro de combate (Reference_0042), el de los vídeos (Reference_0001, no estaba en patched_bundles) y las pantallas de carga usaban interlineado -70/-50. `tools/prefab/linespacing_combat_tap.py` -> -22/-27.
- Tras parchear un bundle hay que actualizar su registro en `build_tap/asset_info_*.badinfo` (si no, el juego usa en silencio la copia vieja del APK).

## Pilotos y AS del lobby (2026-12-22, APK t9)

- **Hueco del lobby:** es el puesto del AS (`cscMainAcePilot` + `imgMechaVirtual`, `neoMainWindow.lua`): el servidor no mandaba `pilot_pic_id` / `mecha_pic_id` ni atendía `CGChangeUserInfo`. `_ace(p)` en handlers.py: elección del jugador (clave `ace` de la partida) o, si no hay, el líder del equipo de combate y su piloto. Se cambia en retrato → Sala.
- **Stats de piloto:** cada piloto tiene exactamente 2 atributos (los de su categoría); se enviaban ~10 y la lista tapaba el resto. `gamedata.pilot_stats()` replica `PilotAttributeCalculator` (nivel, evaluación y afinidad); `migrate()` recalcula al cargar.
- **Maquetación:** `tools/prefab/pilot_upgrade_tap.py <Reference_0055|0011|0007|0017>`. 0011 = ventana de pilotos (lleva copias propias de los controles de 0055), 0007/0017 = resultado de la evaluación. Después, actualizar el .badinfo.
- **Textos que solo existían en chino** (hueco es vacío → recuadros en blanco): frases del lobby `tools/loc/voz` (292) y habilidades de piloto `tools/loc/hab` (217). Ambos en `build_avg.sh`.
- **Siguen en chino:** Records/Ability de mechas (508 descripciones, 365 nombres), Buff, Keyword, MechaSignLabel. Afinidad por regalos («+») sin servidor.

## Habilidades de los mechas en español (2026-12-22, APK t10)

- `tools/loc/hab_mecha/`: `zh.json` (1494 textos únicos de Ability/Buff/Keyword/MechaSignLabel/Mecha), `lib.py` (notación compacta), `names.txt`
  (índice de nombre → español), `es1.txt` + `es2.txt` (índice de plantilla → español) y `build.py` → `tr.json` (incluye también los textos de `hab/`).
  Una plantilla sirve para todos los niveles y para la versión «Fase Espíritu» (`=N` reutiliza la plantilla N; `§` marca dónde va el añadido naranja).
  `build.py` comprueba que cada valor, enlace y referencia del original esté en la traducción y que no quede chino; debe decir `problems 0`.
- Quedan 98 textos en chino a propósito (`sin_traducir.json`): notas internas de los Buff («通用buff», «测试标题1»…).
- Los títulos de habilidad se cortan a partir de ~28 caracteres: abreviaturas en `SHORT` de `build.py`.
- En la ventana «Rasgos» se usa «Carga grupal» y no «Carga de equipo» porque el rótulo «Actual» taparía el nombre.
- `pack_defs.py`: hay registros idénticos byte a byte (MotherShip_02/03/05 y sus `_Plus`); ahora se sustituyen todas las copias.
- `build_avg.sh` ya inyecta estos textos.
- La mochila se queda en negro si `items` contiene una moneda (p. ej. Cash `ec4a6e82…`): las monedas van en `wallet`. Pasó solo en la cuenta de prueba 96248, por una edición manual.

## Laboratorio, logros y Base congelada (2026-12-22, APK t11)
- **Base sin toques:** no era la tienda, sino tocar «Estación de enlace de flota» (su etiqueta está pegada a «Nave mercante»). El mapa tiene la cámara `MotherShip` pero no `MotherShip_Target`; `focusBuilding` fallaba con el foco ya puesto y se ignoraban los toques siguientes. `tools/patch/patch_base_tap.py` reescribe 20 instrucciones Lua (mismo tamaño). La cámara de esa estación queda mal encuadrada.
- **Mejorar módulos:** la opción es la segunda pestaña del edificio («Mejorar»). El Cuartel general va primero: los demás edificios piden Cuartel Nv.2 (la tienda, Nv.3).
- **Laboratorio:** `tools/server/science.py` (estado en `sciences` y `science_done`). Una investigación por rama; acelerar cuesta diamantes; cancelar devuelve 70 % (0 % en Nv.0, según los datos). Efectos de Logística en el servidor: botín, estamina máxima, tiempo de obra, producción y recogida automática. Los militares los aplica el cliente.
- **Logros:** `tools/server/achieve.py` (estado en `achievements`, `bounty_endings`, `medals`). El cliente falla si falta algún chunk, por eso se envían el principal y el de actividad al entrar. `handlers.after_message` cuenta los créditos gastados y avisa de los logros nuevos.
- Sin sistema offline (se quedan en 0): amigos y licencias de buques (fábrica, despliegues y módulos llegaron en t12).
- `tools/patch/patch_science_tap.py`: la ventana de investigación terminada mostraba nivel + 1.
- Textos acortados en `Localization` (pestañas, insignias, títulos y condiciones de logros).
- Copia del servidor anterior: `tools/server/bak_t10/`.

## Fábrica, Despliegue, Hangar y módulos (2026-12-22, APK t12)
Las tres secciones fallaban solo porque el servidor no respondía sus mensajes; no hizo falta tocar el Lua.
- **Fabricar** (`tools/server/manufacture.py`, estado `manufacture`): 4 cámaras (Fábrica Nv.1/2/3/5), 60 planos por módulo, acelerar gasta 1 Componente de sobrecarga, detener pierde los planos. Tiempos en segundos. `costTimes` trae 2/4/8 h sin decir a qué corresponden: **suposición**, van por rareza (R/SR/SSR). La rareza SR sale desde Fábrica Nv.4 y la SSR desde Nv.8 (datos del juego).
- **Módulos (NeoChips)** (`neochip.py`, estado `neo_chips`): cada módulo es un objeto propio (tipo 13), no un item de la bolsa. `GCEnterGame` tiene que llevar `neo_chips`, porque el cliente falla si un mecha usa un módulo que no está en la bolsa. En campaña el juego usa los atributos que manda el servidor: `refresh_stats` = tabla de nivel + módulos + bonus de 2 piezas. La pestaña «Módulos» se abre al superar 2-9 Difícil (`GameModuleUnlockSettings` 10015).
- **Desplegar** (`expedition.py`, estado `expedition`): huecos y envíos diarios según el Despacho; 3 renovaciones gratis y después con cristales; 6 misiones. `remaining_time` en milisegundos. Los enviados llevan el bit 4 en `bit_lock_flag`.
- **Hangar** (`mechabay.py`, estado `mecha_bay`; edificio 2): siempre 6 nidos × 10 grupos o el cliente falla. Misiones de I+D de 12 h, energía (720, 1 cada 80 s) para acelerar y energía de mechas y pilotos (2, 10 h por punto). Los bonus de habilidad piden que los talentos de los pilotos cubran los del mecha.
  - El Hangar llega a Nv.5, así que el nido 06 no se puede abrir con los datos del juego.
  - Esta versión del cliente no tiene botón para los fondos por hora ni las cajas diarias, y no lee los visitantes: no se envían.
- **Encargos bloqueados (fallo anterior):** `times` en `GCMaterialWorldInfo` son intentos **restantes**, no usados. Con 0 el botón «Preparar» no hacía nada en los Encargos con límite diario. Añadido también `CGMaterialChapterInfo`.
- Textos acortados en `build/loc_tap/tr/{ja,en}.json` (despliegues, hangar, lista del lobby). Ojo: `tm.py tables` regenera esos archivos y los pisaría.
- Copia del servidor anterior: `tools/server/bak_t11/`.

## Barrido de Encargos y habilidades de mechas (2026-12-23, APK t13)
- **Operación de barrido:** el servidor solo atendía `CGMaterialSweep` (mensaje viejo); este cliente manda `CGMaterialLevelSweep`, una vez por vuelta (`times` = 1). Ahora un mismo manejador atiende los dos. `GCMaterialWorldInfo` y la cartera van **antes** de la respuesta, porque la ventana redibuja los intentos al recibirla. También da experiencia a los pilotos del equipo. Repite los premios de primera vez si `repeat_first_rewards` está activo.
- **Habilidades** (`tools/server/mechaskill.py`, estado `mecha.skill_info`): `CGMechaSkillLevelup` no tenía manejador; la respuesta vacía hacía que el cliente pusiera la habilidad 0 a nivel 0. El servidor nunca llegó a cobrar. Costes: `MechaAbilityUpRecord` por rareza, tipo de combate y nivel **de destino**; tipos 0-4 y 8, máximo 10. `power_factor` sube el poder con la misma fórmula que `CombatNumCalculator` (m = 0,2), tomando todo a Nv.1 como base.
- La mejora se abre con la misión `59459083e902a904892f7544de464a15` (`GameModuleUnlockSettings` 10017) y pide Legión Nv.10.
- Copia del servidor anterior: `tools/server/bak_t12/`.

## Atuendos, retratos y Primera compra congelada (2026-12-23, APK t14)
- **Síntoma:** al reclamar el Día 3 de Primera compra (atuendo) la ventana dejaba de responder. `GCItemTips` traía un atuendo (tipo 9) que no estaba en la bolsa; `ItemLimitChecker:getItemName` llamaba `getName()` sobre el registro crudo, y el error cortaba la entrega de `GCFirstChargeBonusClaimReward`, que el juego seguía esperando.
- **Un atuendo es del jugador si está en la bolsa** (`User:isSkinUnlocked`). El servidor lo guardaba solo en `skins`. Ahora `rewards.grant` lo pone también en `items` y manda `GCItemInfo` antes de los tips. `rewards.sync_cosmetics` repara partidas anteriores al pedir la bolsa o los retratos.
- Los retratos ganados tampoco entraban en `portraits` (`GCShowPortraits`); corregido igual.
- Nuevos `CGSetPilotSkin` y `CGSetMechaSkin` (`skin_id` en el piloto/mecha). El aspecto por defecto no está en la bolsa y se acepta siempre.
- Copia del servidor anterior: `tools/server/bak_t13/`.

## Encargos sin límite de intentos (2026-12-23, APK t15)
- `config.json` → `unlimited.material_runs` (por defecto `true`): `modes.material_infos` manda `times` = -1 y `max_times` = -1 en `limitTimeInfos`. El juego ya lo entiende: oculta el contador y el selector solo mira la energía (999 / 20 = 49 vueltas por tanda; módulos 999 / 40 = 24). Vale para combates y barridos.
- **Fallo anterior:** los capítulos sin límite (créditos, datos de mejora; fila 13 `NoLimit`) recibían `times` = 0. `getSweepMax` solo trata -1 como infinito, así que el selector quedaba en «Veces 0».
- **Botín doble ilimitado (APK t16):** `unlimited.material_double` (por defecto `true`): todas las vueltas salen dobles y `double_reward_infos` va siempre lleno (20/20), así el juego no pregunta si seguir. Servidor anterior en `tools/server/bak_t15/`. Cada subida de nivel de Legión también pausa la tanda («Continuar»).
- Cosmético, sin tocar: al subir de nivel, la ventana de barrido muestra EXP negativa (el juego espera experiencia acumulada y el servidor manda la del nivel).
- Copia del servidor anterior: `tools/server/bak_t14/`.

## Capítulos finales de la campaña con candado (t17)
- Los niveles forman UNA sola cadena entre las dos dificultades (`unlockLevels` de cada nivel):
  Normal 1-2 → Variación 1-2 → Normal 3 → Variación 3 → Normal 4 → Variación 4 → Normal 5 → Normal 6.
- El servidor abría cada lista por separado, en línea recta: Variación 4 exigía Variación 3-10 y no Normal 4.
  Además `Chapter:getUnlock` (cliente) mantiene Normal 5 cerrado hasta pasar el último evento de Variación 4.
- Arreglo: `gamedata.level_unlockers()` + `storyline_world(..., other=)`: un nivel se abre también si está pasado
  alguno de los que lo desbloquean en los datos. Lo que ya se abría en línea recta sigue abierto (salvo 5-1, que el cliente cierra igual).
- `_complete` envía las DOS listas (GCStorylineWorldInfo y GCHardStorylineWorldInfo); si no, el capítulo de la otra dificultad no se abre hasta reiniciar.
- Servidor anterior: `tools/server/bak_t16/`. Prueba: `tools/server/bak_t16/prueba_t17.py` (ejecutar desde la raíz).

## Nivel 5-7 (combate de buques) cargaba sin fin (t18)
- 5-7 es el único nivel de campaña con `gameModeType` 12 (MotherShipMoba). `MotherShipGameStartInfo:createEnemyMotherShip`
  crea la nave enemiga con `manager:getCores()[1]`; sin núcleos → error Lua en `motherShip.lua:54` y pantalla de carga eterna.
- Arreglo: `CGMotherShipListInfo` devuelve los 3 núcleos (tipos 0-2: corbeta, fragata, destructor) a nivel 1, sin desbloquear, y ninguna nave propia.
  Los atributos de las dos naves los pone el nivel, no el núcleo.
- Servidor anterior: `tools/server/bak_t17/`.

## Torre semanal «Batalla de Flegra»: premios de estrellas (t19)
- `GCTowerChapterTaskReward` comparaba el punto pedido con los PISOS superados (máx. 3); son ESTRELLAS (máx. 9). Ahora `modes.period_stars`.
- Cada piso se puede jugar con uno de los 3 tipos de nivel (= el mismo piso de otro capítulo semanal). El cliente solo muestra y cuenta el
  capítulo de la semana, así que `modes.tower_level` junta los tres tipos por piso; antes esas estrellas se perdían.
- Prueba avanzada: `final_time` es el MEJOR tiempo del jugador, no el límite (180 s). Se guarda en `tower.period_time` al pasar el último piso con
  3 estrellas; sin tiempo se envía 5999 (o 180 si la partida ya tenía las 3 estrellas antes de este cambio). `CGTowerFinalDropped` lo comprueba.
- Rivales de la Arena: sus nombres chinos salían como □□□; `arena._robot_name` los romaniza.
- Servidor anterior: `tools/server/bak_t18/`.

## Etiquetas fijas con `_localized` = 0 (t19)
- `scan_tap.py` solo listaba etiquetas con flag 1. `tools/prefab/patch_tap2.py <labels_flag0.json> <dir entrada> <dir salida> <es|en>` cambia el
  `m_text` literal de otras 971 (33 bundles), sin tocar flag ni clave (Lua puede reescribirlas). Textos nuevos: `labels_tap2.tsv`.

## APK en inglés (t19)
- Bundles aparte: `build_tap/patched_bundles_en` (texturas `img/work_tap/out/en` + etiquetas en inglés), índice `build_tap/en/*.badinfo`,
  `Localization_en` (el hueco zh-Hans, que se usa hasta el login, sale de `build/loc/test/zh-Hans_en.json`). `patched_bundles` sigue siendo español.
- Los ConfDse* son los mismos en los dos APK: habilidades, buffs, frases y diálogos llevan en + es. Inglés de habilidades: `loc/hab/pilotos_en.tsv`,
  `loc/hab_mecha/{names_en,en1,en2}.txt` + `lang_en.py`; generar con `HAB_LANG=es` y luego `HAB_LANG=en` (hab/build.py antes que hab_mecha/build.py).
- Tras cambiar un bundle común, copiarlo a los DOS directorios y rehacer los DOS .badinfo. Tras cambiar `decoded`, ejecutar `make_decoded_en.py`.
- Texturas en inglés sobre un juego ya parcheado: `HMM_LOC=tap HMM_IMG_IN=<dir> img/patch.py en <orig> <salida> [regex]`.
Los dos APK llevan marca propia (.hm_restored_tNN / tNNen) y borran las demás al copiar los datos: se puede pasar de uno a otro instalando encima.

## Bloqueo de internet (2026-12-25)
- Sin bloqueo, el juego contactaba ~20 servidores en el primer minuto (ThinkingData, detailroi/Solar Engine, volceapplog/ByteDance,
  operadoras chinas de cmpassport/wosms/e.189, tfy.fy-game, maple-game, tim.qq): 157 paquetes. Con el bloqueo: 0 (iptables por uid + tcpdump).
- `tools/netblock/apply.sh` parchea `build_tap/decoded` desde el APK original. Java: `patch_smali.py` pasa cada URL/host/dirección por
  `com.hmbackup.Net` (lo que no es loopback va a 127.0.0.1:9). Nativo: `patch_elf.py` desvía connect/sendto/sendmsg/getaddrinfo/
  gethostbyname/bind de 7 .so a `libhmn.so` (hmnet.c), que ocupa el lugar de liblog.so en DT_NEEDED. bind solo escucha en loopback.
- Registro: `adb logcat -s HmmNet`. El permiso INTERNET sigue porque el servidor interno usa 127.0.0.1:17001/17002.
- Después de apply.sh: borrar classes*.dex viejos de decoded_en, `make_decoded_en.py`, y armar los dos APK.

## Congelamientos en Android 12 y con cuenta nueva (t20)
- **Tutorial de la 1-2** (sin controles tras la primera oleada): el guion StoryLineLevelGuide2 usa un mecha de apoyo que una cuenta nueva no tiene;
  el nodo devolvía Failure y el guion no terminaba. `tools/patch/patch_support_tap.py`: sin apoyo, Success.
- **Tutorial de la 1-3** (pantalla oscura «Swap in mechas…»): espera un toque en `SwitchMemberBButton` (tercer mecha), oculto con solo dos.
  `tools/patch/patch_waitclick_tap.py`: si el control o un padre está oculto, el paso se da por hecho.
- **Vídeo de habilidad en negro**: en Android 12 de MuMu (decodificador OMX) MediaCodec a veces no entrega ningún fotograma y CRI nunca avisa del
  final; el combate queda en pausa. Medido: 2 de 27 vídeos originales y 2 de 23 reconvertidos, o sea que reconvertir no ayuda (SpiritSkill y
  UltimateSkill van originales). `tools/patch/patch_videohang_tap.py`: la ventana cierra el vídeo si va 3 s por detrás del reloj; las
  cinemáticas (VideoPlayerWindow), si a los 5 s no hay primer fotograma. Un vídeo que se pare a mitad de cinemática se salta a mano.
- Los tres parches van en ConfDseLuaRecyclableFileCollection de `patched_bundles` y `patched_bundles_en`, en ese orden; luego los dos .badinfo.
  `tools/luadis.py` desmonta y vuelve a montar funciones Lua cambiando su longitud (el tamaño del script va en el int anterior a `\x1bLua`).
- BattleMovie, EndB1/B2 (24 fps) pasan a 20 fps como las demás cinemáticas.

## Sin pantalla de cuenta (t21)
- En una instalación nueva el título abría «Account Login» (usuario y contraseña de 6 a 64 caracteres; si no, solo un aviso breve). En el APK el nombre
  da igual (`HMM_FIXED_UID`: una partida por instalación). `tools/patch/patch_autologin_tap.py`: sin cuenta guardada se pone `Player1` y sale
  «Tap to start»; también tras pulsar el icono de salir. Va después de patch_waitclick_tap.
- Empezar de cero = borrar los datos de la aplicación o reinstalar.

## Gacha sin toques en Android 12 (t22)
- `LotteryWindow:showControl` bloquea los toques hasta el aviso «open» del vídeo del banner. En MuMu Android 12 el decodificador no entrega nada en ~10 % de las aperturas (4 de 38) → fondo negro y botones muertos para siempre.
- `tools/patch/patch_lotteryvideo_tap.py`: a los 2 s cierra y reabre el vídeo y libera los toques (luego cada 5 s). Va después de patch_autologin_tap.
  Los 4 cuelgues reales se recuperaron al reabrir (con el límite en 3 s). Es la única ventana que une `startBlock` y vídeo.
- La animación de tirada puede quedar en negro por lo mismo, pero «Skip» no depende del vídeo (visto en el código, sin probar).
- Al probar: lanzar la app justo tras `am force-stop` puede fallar («Activity client record must not be null», fallo de Android 12, no del juego).
