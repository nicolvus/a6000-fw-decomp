> **El `[+0x19c] = 2` del autodisparador lo pone el constructor del objeto, y la fila 15 pasa a `EXPLICADO` (15-12-2026, medido).**
> `pvt_Action*` `0x69CF4C` llama al relleno `0x68C62A` con `r0 = objeto+0x19C` (`0x69CFD2`/`0x69CFD6`) y el relleno hace
> `movs r2,#2` (`0x68C62C`) + `str r2,[r0]` (`0x68C632`): el campo nace en 2 («sin autotemporizador»). La pulsación solo lo
> **lee** (`0x67DD32`, y `0x67DE8C` en el camino del armado) y el `cmp r3,#2`/`bne` de `0x67DD36`/`0x67DD38` decide. El bloque de
> 0x29 B tiene doce escrituras en ocho funciones del invitado; solo dos ponen un ajuste: `0x68870A` (acción **`0x31`** →
> `0x68B4BC` → `0x68B608` → `0x688684`, `…ModefromBackup`) y `0x689AAC` (acción **`0x2a`** → `0x689F44` → `0x68A114` → `0x6899DC`,
> ParamList `0x149`), resueltas en la tabla `0x69C618` del despachador `0x69C608` (la pulsación es la acción **`0x0f`**). Medido
> en `build/emu435/autodisp/m3` (seis ventanas **con el prólogo comprobado contra el fichero**, sin ninguna escritura del arnés,
> dos pulsos): la puerta hace 16 búsquedas en dos ráfagas (21 419 ms `cpu=3`, 55 125 ms `cpu=2`, `pa=0x8B1BEBF0`,
> `pc=0x06084BF0`) y `0x67DE2A`/`0x68B4BC`/`0x68870A`/`0x689AAC` hacen **0**; el bloque de estado conserva los valores del
> constructor (modo 2, intervalo 0) en tres lecturas y **una** copia estable (`0x843CD62C`). El Backup **real** del chip dice
> `107010E = 02`: con ese valor las dos ramas posibles dan 2, así que la rama directa medida (1 `S2REQ`, 1 `EXP_READY`, 1 JPEG a
> los 4,0 s) es la correcta, y el `00` de las corridas del 13-12 era una escritura del arnés que el invitado **reescribe** al
> guardar su estado (al pulsar la copia de RAM lee `02`/`00c8b2d3`; D-43bc — y con eso queda explicado el `02` de
> `EMU-BACKUP-ORIGEN`). D-43ax, premisa corregida: no hay «copias viejas» sino **una copia física por página** del módulo.
> Fila 15 de la matriz ⇒ **`EXPLICADO`** (`ejecución`); la 14 sigue `NO_VERIFICADO`, y de la 15 queda solo el dato de
> ejecución de la cámara (orden de solo lectura en el informe §6). Informe
> [autodisparador-campo-19c-20261215](../reports/autodisparador-campo-19c-20261215.md) · PENDIENTES `EMU-FID-AUTODISPARADOR`
> (cerrado) · DIVERGENCIAS D-43ax/ba/bc · `scripts/g57/autodisparador.py`.

> **El eje ISO de la AE está cerrado en bytes: el `Sv` del par es `[0x43EA5B4C+0xEC]`/`[+0xDE]`, no `[+0x76]` (13-12-2026, medido).**
> La decisión `0x437B061C` escribe `out[1] = 0` **siempre** (`0x437B07DC`/`0x437B07E4`); el par de verdad lo deja el llamador en
> `+0x74` (Tv), `+0xEC` (`0x1000 − Sv`, ganancia; 0 = ISO 100) y `+0xDE` (`Sv`), así que el «`Sv = 0`» del 09-12 era un campo
> constante del firmware. El ISO es un **código de índice** (tabla `0x43BC48E0`, `0x23` = 25 600) con un solo indexador (el EXIF,
> `0x437B4048`), el código vivo en `0x44000418` y `Sv = ((0x3B − c) << 8)/3` (`0x43B074E4`). Parche **210** (`iso-codigo`, apagado
> por omisión): 12 puntos en A (ISO AUTO / 25 600 × Off/1-125/1-1000 × clara/tenue) dan **12/12** el par que predicen los bytes
> (`tenue 1/125` = `0x16F7` con +6,33 EV de ISO; ISO fijo = `Sv 0x801` ⇒ 25 530) y 2 puntos en la 4.35 dan la subexposición de
> 1,33 EV al tocar el techo. Informe [ae-eje-iso-20261213](../reports/ae-eje-iso-20261213.md) · filas 10-11 de la matriz ·
> `AE-EMU-ISO` · DIVERGENCIAS D-43aw.

> **El disparador del ack de `(0x3100,0x753f)` está en los bytes: el volcado de estado despacha el PRIMER id ausente de la `ParamList` (13-12-2026, medido en bytes).**
> `libObj 0x69A204` recorre los ids `0x1200F001..0x1200F03E` (`0x69A22E` → `0x1200F001`; tope `0x69A448` = `0x1200F03F`) y al
> final despacha **el primero que no está** (`0x69A3A4` `mov r0,r5` · `0x69A3A6` `ldr r1,[r7,#0x14]` · `0x69A3A8` `bl 0x691a10`).
> `0x691A10` indexa con `id − 0x1200F001` (pool `0x691CCC` = `0xEDFF0FFF`, `cmp #0x3d`, `tbh` en `0x691A26`, 62 entradas en
> `0x691A2A`): su **caso 22 = `0x1200F017`** es el que emite `(0x3100,0x753f)` (`0x6922A8` → `0x691ACC` → `0x6908CC` → `0x690868`).
> Quién llama al volcado: `0x69C3B0`@`0x69C4A6` en el caso `r0 == 0xC` de su `switch` y el thunk virtual `0x69C81A`
> (`b.w 0x69a204`), hermano del `0x69C86A` (`b.w 0x69a7f0`) del filtro del CMP. **Corrige** el marco del 12-12 (no es la
> respuesta a un mensaje entrante) y fija la guarda que allí quedó abierta. En QEMU **no se pudo cerrar la ejecución**: 6
> corridas, ninguna con pulso válido (`ack753f-e`: 4 ventanas residentes, pulso de 1500 ms, `S2REQ` 0, 0 JPEG,
> `cxd4115-wdt` vencido a los 102 s) y **D-43au**: la PA de la ventana `207` cambia de dueño dentro de la corrida (los 0x40 B
> de `0x6922A8` reescritos dos veces), así que ni el cero ni el sí valen. Sigue **NO_VERIFICADO** el pulso real, y la serie de
> 3 sin tocar. Informe [ack-753f-disparador-20261213](../reports/ack-753f-disparador-20261213.md) · PENDIENTES
> `FOCUS-BRACKET-CMP-753F` · DIVERGENCIAS D-43au/av · `scripts/rea_753f/ack_753f.py`.

> **Focus Bracket en QEMU: el consumidor del `0x750a` existe y corre; el que contesta el CMP no está en la imagen (10-12-2026, medido).** Con la palanca `207` sobre la NAND del CFW (`build/emu435/usb5/escalera.nand`, 1033 secciones) y un pulso que sí hace su toma (`build/emu435/fb753d`: `S2REQ` 1, `EXP_READY` 1, `DSC03049.JPG`), `libObj 0x989A54` —consumidor de `(0x3100,0x750a)`, `0x989A6C` `b4 f5 44 5f` + `0x989A74` `47 f2 0a 53`— da **385 búsquedas de instrucción** pero **todas en el arranque** (`ms=40830`): el mensaje del pulso sale por `bl 0x132374` → `0x131BCC` → `0x13228C` → `b.w 0xde480` (`setBlogData`) y no vuelve. El CMP `0x66DE94` (`cmp.w r2,#0xf000`) **no llega a evaluarse** (0 búsquedas en `0x66DE74`, `0x66DF10`, `0x66DF90` y `0x69A7F0`): al único emisor de `(0x3100,0x753f)` (`0x66DF90`) sólo se entra por el método virtual `0x69C86A` → `0x69A7F0`, que un pulso no invoca, y `0x753f` sólo existe 3 veces en el `/usr` (todas en `libObj`) sin que ninguna construya la respuesta. La serie de 3 sigue `NO_VERIFICADA` con ese dato de cámara como único cierre. D-43ao corregida · D-43ap/aq/ar nuevas · [Informe](reports/focus-bracket-cmp-753f-20261210.md) · PENDIENTES `FOCUS-BRACKET-CMP-753F`.

> **El humo de la 4.35 se corre en un comando y sale 3/3 en verde; el snapshot, por condición (13-12-2026, medido).**
> `scripts/emu_pruebas/humo.py` encadena los cinco puntos con veredicto y ruta de evidencia —Min.SS 6/6 con el `pl_74` de
> la referencia, modo A→P sin ninguna `P`, Focus Bracket un pulso = una toma con la serie de 3 `NO_VERIFICADA` por D-43ao,
> escalera 3/3 directos a `WBI1` con el interruptor apagando y Film/PP por bytes con 0 diferencias— y devuelve **código 0**
> solo si todos están en verde (`build/emu435/humo436/{r1d,r2d,r3d}/humo.json`). El `clara-off` sin medida del 12-12 era
> **infraestructura**: seis causas medidas y arregladas en `restaura.py` — base guardada dormida, «escuchando» con la DDR
> a medio cargar, vigilante que reinicia a los 500 ms del `load`, fotograma restaurado con el invitado parado, espera de
> QEMU por un nombre de proceso inexistente, `guardar` «completado» sin `.mig` y un `<defunct>` contando como máquina
> viva—. La espera es por condición: migración hecha + `BK4` en 0x82EC0000 + pantalla + `running` + el invitado
> **escribiendo** en su log, sostenido 1,5 s. **Corrige** el «`clara-off` sin medida por el snapshot» del bloque de abajo.
> [Informe](reports/humo-436-20261213.md) · PENDIENTES `EMU-436-HUMO`.

# Estado actual — léeme primero

> **El humo de la 4.35 está corrido sobre la NAND sellada (12-12-2026, medido).** `build/emu435/usb2/escalera.nand`
> (`ae9e8bb9…`), sin reinstalar: Min.SS 6/6 con el `pl_74` de la referencia (la tenue es el suelo `max(L, Tv)`; ISO fijo
> 25 600 `NO_VERIFICADO`, no hay id de Backup del ISO), A→P con 343 capturas/11 estados y ningún `P`, un pulso de Focus
> Bracket = una toma (serie de 3 `NO_VERIFICADA`, D-43ao), Film por bytes con 0 diferencias y tres fríos directos a `WBI1`
> con el interruptor apagando. `humo.py`: 5/6 exactos + `clara-off` sin medida por el snapshot (repetido en frío: 5601).
> [Informe](reports/humo-435-final-20261212.md) · PENDIENTES `EMU-434-FALLOS`.

> **Focus Bracket: el pulso ejecuta portón, sitio y emisor; el consumidor `0x3100:0x750a` no está en los bytes (12-12-2026).**
> Medido sin la aceleración de las ventanas (D-43ak cerrada: era `-accel tcg,thread=multi,tb-size=64`): un pulso ejecuta
> `libObj` `0x67DBF0` (48 búsquedas), el sitio `0x67DD58` (10) y el emisor `0x67B4B0` (38); 2 pulsos = 2 JPEG
> (`build/emu435/diag750b`). En `libScalarDaemon` el id se resuelve con `getMessageCategoryId` (tabla `0x163F04`): `0x750a`
> y el id de cabecera `0x424` no están en ningún rango y `0x3100` → `CommandProcessorFactoryAudio` →
> `CommandProcessorAudioSetParameters`; la rama de Audio hace 0 búsquedas y la página del despacho no se pagina ni tras el
> pulso (`build/emu435/diag750c`). Sin el que contesta (`0x9502 == 0xF000`) el CMP `0x66DE44` no rearma el tick: una toma
> por pulso. La `0x109` no es divergencia y en la cámara sigue `NO_VERIFICADO`. D-43ao · [Informe](reports/focus-bracket-consumidor-750a-20261212.md).

> **`Stage_EncodeJpeg_MainYC`: residente siempre, y la firma de D-43ae era la del fichero equivocado (09-12-2026, sesión R).**
> La etapa vive en `av-cam.bin` en `0x385E90` (VA `0x438C6E90`) y Loader3 copia el fichero **entero** (11 427 236 B) a
> `0x83541000` en todo arranque que carga la imagen (RAMCFG de la cámara, `\av-cam.bin`, 12 MB); nunca se pagina al disparar.
> Medido en la cámara: `mem_83803000_1000.bin` es idéntica al fichero en `0x2C2000`. La ventana `207` de la codificación
> no se armaba porque `focus_bracket_patch` reescribe 4 B justo en `0x385F68` (`bl 0x438C6D30` → `bl 0x43FB8220`) y la firma
> se tomaba del fichero de fábrica; en `build/emu435/palanca2` la ventana de `av-cam+0x1E9948` sí se armó (`pa=0x8372a948`)
> y el invitado ejecutó `pc=0x4372a94c`. **Corrige la premisa «la página de `Stage_EncodeJpeg` no está residente»** de las
> notas de abajo. Nuevo `scripts/g57/firma_avcam.py` (ventana en `0x385F6C`, fuera de los bytes del CFW) y
> `tests/g57/test_firma_avcam.py`; falta cablearlo en `serie_435.ventanas_arma`.
> [Informe](reports/cfw-43ae-stage-encodejpeg-20261209.md) · PENDIENTES EMU-AVCAM-FIRMA-207 · DIVERGENCIAS D-43ae.

> Bloques de sesión anteriores (Focus Bracket sesiones M–Q, AE, Film, E5, arnés, WBI, escalera, FILM-PB-1…): [historial 09-12-2026](history/CURRENT-historial-2026-12-09.md).

Contexto operativo mínimo para agentes. Última revisión: **07-11-2026** (E26 R65–R68: rama EFCS de Darwin y auditoría).
No es historial ni fuente de verdad de los pendientes: ver [Responsabilidades](#responsabilidades-documentales).
Versiones íntegras anteriores (nada se borró): [CURRENT-historial-2026-10-31](history/CURRENT-historial-2026-10-31.md)
(bloques E26 R5–R35 y E25 completos) y [CURRENT-historial-2026-10-26](history/CURRENT-historial-2026-10-26.md) (S59–S627).

## Estado global

| Aspecto | Estado | Fuente |
|---|---|---|
| **Cámara** | **Build `pp` 3.93 instalada (24-11-2026, por SWD R48). G107: causa de PP7–PP10/S-Gamut hallada (validador `EnumValueCheck` de `libObj` con listas nativas) y `pp` reconstruida `a5054e6f…`; ids libres que pisaban PP corregidos (`film`/`film_ui` reconstruidas); `ZONA_A`/`ZONA_B` son tablas vivas (ZONA-1). G108: bucle de `iso` = ISO 128000+ guardado + gancho `isInhOn` (pid `0x2f`), medido en el arnés y corregido; validador ISO ampliado; Film/ISO fuera de `ZONA_A`/`ZONA_B`; `iso` `fee2bc4f…`, `film` `727fb352…`. Film (botones pegados) sin causa. G109: mezcla pp+film+exfine+iso≤128000 = build `todo` `fd4d853c0527a41fd782010b281808f190464899b1dfed8bce8512297c52c14e` (auditada, sin instalar). Nada instalado hasta orden del usuario.** |
| **Prioridad** | Obturador electrónico funcionando desde el 3.30 (R54). Abierto: **EFCS activado pierde ≈1,27 ms y sale negro desde 1/1000, también con el firmware de Sony** (R57 §5/§8). R65: Darwin hace `S+0x48 = T − u16[G+0x42]` con EFCS activado; R66: G = NVRAM `0x1850000` (`G+0x42`=3407, sin cambios desde el 20-10); la pérdida viene del lado BIONZ/sensor o de la cortina (E26-R66-RESET); compensación descartada (R69). **`0x30102` no es Darwin** | [R66](../docs/capture/e26-r66-bloques-darwin-en-nvram-1850000.md), [PENDIENTES § E26](../docs/PENDIENTES.md) |
| Recuperación | Cerrada (R49); las vías alternativas se cerraron en el triaje del 07-11-2026 | [R49](../docs/capture/e26-r49-cierre-recuperacion-326.md) |
| Hito del obturador | Electrónico funcionando desde el **3.30** (envío en línea de `pkt[0x0e]` + compuerta de Darwin); 3.35 con la exposición calibrada por el parche de RAM de la app (R56 §7). El 3.23 (B1a) fue el primer hito (T040) | [R54](../docs/capture/e26-r54-paquete-330-envio-pkt0e.md), [R56](../docs/capture/e26-r56-paquete-333-envio-inline.md) |
| Firmware 3.25 (histórico) | Selector + C3-B + Darwin condicionado; su `nflasha3` bloqueó la cámara (R36) | [E25-27](../docs/capture/e25-27-construccion-firmware-integrado.md), [R36](../docs/capture/e26-r36-causa-fallo-325.md) |
| Causa del bloqueo del 3.25 | Formato TPZL de `nflasha3` (R36); corregido en el 3.25c | [R36](../docs/capture/e26-r36-causa-fallo-325.md) |
| Arnés de la UI (G22-B) | **Arranca en la pantalla de disparo** (`view/STLREC`) con botonera completa de la A6000 (tabla física de InfraInput, [T7 §5](../docs/gui/g22-t7-mapa-teclas.md); 13-11-2026). `im.elf` 3.21 corre bajo QEMU + `sonyshim.so` (reproducible: `scripts/gui/harness/setup.sh`); ciclo completo de modelos (`SALVAGE=0`, `ACKQ0=58003f`, `KEYINIT`; §5.18v–w) y `view/GLOBAL_MENU` abierto. **F3 hecha** (§5.18z, 11-11-2026): `+4/+0x10` de `/dev/dmpgles2` son la cola de ejecución (el antiguo aviso reencolaba el trabajo 0); el shim ejecuta relleno y transferencias PICA y `GPUDUMP` + `gpu_raster.py` dibujan el menú principal completo (texto, fotos e iconos; `/dev/ldec` emulado = LZPT, G22-C cerrado). **F4 hecha** (§5.18z′, 12-11-2026): teclas por `INJECT` a `0x7a0020` (DERECHA `0x1af`/0x14, INTRO CEC `0xe000000`/0x1bc) abren y dibujan el submenú «Ajustes personalizados». **F5 hecha** (§5.18z″): `pkg_usr.py` + `OVERLAY2` montan el `/usr` de un CFW; el 3.79 muestra y abre «Picture Profile» y el 3.78 reproduce su cuelgue (`libObj+0x5b6242`). **av-cam conectado** (13-11-2026): `av-cam.bin` corre en la LIRO VM (`scripts/gui/avcam`) y ObjCamera/CAMLIRO recibe sus respuestas reales por `AVQ=` ([puente](../docs/gui/g22-avcam-puente.md)). **E2E-10 CERRADO y E2E-12c CERRADO** (18-11-2026, T51, MEDIDO): la LIRO VM llega sola al estado 2 del secuenciador (`[0x43ede338]=2`, guion 0→2, posición 42) y av-cam contesta `0x3003` seq 15; `tests/test_avcam_ee_start.py` en verde. **E2E-15 desbloqueada (PARCIAL):** la UI prepara la grabación (av-cam acepta `0x4000` EE vídeo, `0xf000`) y llega a «REC», pero `0x3000`/`0x3024` no responden ni hay clip en `PRIVATE/M4ROOT/CLIP`: requieren el pipeline de codificación de vídeo (encoder/muxer/fs) no emulado en la LIRO VM y no se fabrican. Desbloquea VFR-F3, DVR-F3, TCUB-F3, G70-HD120 y Loop Recording. Plan F1–F5. **26-11-2026:** foto y clip reales a la SD desde el botón y desde las teclas de la cámara (disparador/MOVIE) con la numeración de la cámara, galería para ver/importar/borrar/formatear, configurador por pestañas con estado en vivo y auditoría de CFW (`audita_cfw.py`, también desde la pestaña Firmware: contenedor, `/usr` frente a Sony, coherencia y arranque real), modelo de batería/carga/USB con órdenes LIVE `B`/`U`, restauración 4,75→1,22 s y dial con el modo que da el firmware (`OPENVIEWDIAL`); la SD puede llevar `AVF_INFO` (`SD_ESTRUCTURA=1`) pero la reproducción y el recuento siguen abiertos. **G22-OYENTE (26-11-2026, medido):** el reparto del bit 8 de `AppSystem::dispatch` es un **`UtilityManager`** (vtable `libObj+0xfea630`, RTTI `14UtilityManager`) con **8 oyentes y ninguno es una vista**; la tecla llega (con `DESTKEYV=1`) y los ocho la ignoran. Lo que falta no es el destino sino la **traducción del id**: `ViewBase::GetEventId` devuelve `0x150100f2` sin traducir porque la vista solo acciona eventos `0x1306cNNN` (vista `0x6c`). G22-OYENTE cerrado. **G22-ACCION4 (26-11-2026, medido):** la cadena «código de entrada → acción» **existe pero vive en `libScalarDaemon.so`** — `convertViewEventToAB` (`libScalarDaemon+0x13a704`) hace `bic r5,r0,#0xf` y mapea `0x150100f2`/`0x150100f1` a la fila `{0x150100f0→4}` ⇒ **acción 4**; la copia de esa tabla en `viewUnified2+0x3a03d4` es idéntica byte a byte y su lector `viewUnified2+0x1906a8` es **código muerto** (0 ramas, 0 punteros), igual que `ViewBase::transformByTriggerTable` (`libObj+0x1208ec`) y `ScalarView::TriggerTableEvent` (`0x1170e8`, único llamante del traductor); `[View+0x20]` es una función, no una tabla. **Nadie ejecuta la cadena en 3.21**: 0 disparos en las 5 trampas con la tecla pulsada. El interruptor nuevo `PLAYVIEW=1` sí obtiene `accion=4` y `openView(view/INDEX_PLAYBACK,0)` del propio firmware, pero en un invitado restaurado sin OSD la vista no se instancia (diff PNG 0,000 %); abierto **G22-ACCION4-FALLA** (validar en arranque con OSD) y **G22-ACCION4-TRIG**. Plan F1–F5 | [G22](../docs/gui/g22-arnes-ui-qemu.md), [g75](../docs/gui/g75-arnes-e2e-objetivos.md), [captura](../docs/gui/g22-emulador-uso.md), [auditoría](../docs/gui/g22-auditoria-cfw.md) |
| **Monocromo real (G118, 02-12-2026)** | Construido offline, sin cámara (MONO-1). El Color Mode B&W deja de ser un efecto: tipo 8 → id `0x1b` → matriz pancromática `0x12` (filas iguales `306/601/117`, BT.601 ×1024) ⇒ R'=G'=B' en el ISP ⇒ `Cb=Cr=128` exactos; el JPEG no tiene croma. 5 pruebas nuevas + `test_g27_color_core` (4) en verde; sobre `DSC03085.JPG` real `max abs(Cb−128)=max abs(Cr−128)=0`, −45 % de tamaño, luminancia intacta. Cierra la base de FILM-5 | [G118](../docs/gui/g118-modo-monocromo-real.md) |
| Repos externos (E26-R90, 28-11-2026) | 7 repos auditados en `references/external/` (ignorados): DFE/REGULUS nuevo (RafalB82); gamma ISP `0xF3215300`/matriz `0xF321550C` verificadas en hardware (voxivoid) **y en nuestro `av-cam` 3.21** (destino/tamaño/7 llamadores, `test_e26_r90_isp_ext.py`); `CameraEx` presente en la 3.21; `__libc_dlopen_mode` `0xc37cc` portable; a6k compila/provisiona y captura JPEG 6000×4000; bionz compila/arranca sin volcado, reproduce una foto de la SD (`JPEG decode 6000x4000`) y pasa 2947 tests (corpus `avcam-map` A6400 añadido en HEAD). DFE: 83 nombres aplicados en Ghidra (83/83) y mapa verificado en `dfe.bin` (`test_e26_r90_dfe.py`). Nada probado en nuestra cámara | [informe](../docs/capture/e26-r90-repos-externos.md), [índice](../references/external/README.md) |
| Revisión externa R91 (29-11-2026) | Segunda lectura solo documental: nuevo y accionable es la etapa ISP de croma `0x156ac/0x156b0/0x156bc/0x156c0` y nitidez `0x15c14/18` (G23/G92 no la modelan; `E26-R91-ISP-SAT`), el contrato `CameraEx` (gamma 1024, matriz Q10, WB LB/CC, `release()`), el modelo de captura a6k (CAIF/pool/DFE/PRE/PPU/ZMA/ZIMA) y el método `avcam-map` A6400 (no sus direcciones). Darwin/EFCS/recuperación/DFE son duplicados o ya están incorporados | [informe](../docs/capture/e26-r91-comparativa-informes-externos.md) |
| Pregunta original (S51) | Exposición totalmente electrónica a resolución completa: A=NO, B=NO, C=NO en estático; superada en la práctica por el parche de Darwin (3.23), cuya exposición por filas tiene el límite medido de E25-10 | [S51](../docs/capture/s51-decision.md), [E25-10](../docs/capture/e25-10-exposicion-por-fila.md) |
| **Eye AF (carril H)** | **Dentro del CFW (28-11, vía elegida por el usuario: «nada de app»)**: 2 B en `av-cam` `0x437b723c` `38d1`→`00bf` (`bne`→`nop`) para que **cualquier modo de área** use ojo2→ojo1 del detector propio; lo aplica `scripts/e25_27/build.py::apply_patches` (`scripts/cfw/eye_af_patch.py`), así que el `nflasha3` del CFW ya sale con Eye AF, sin APK. 7 pruebas del parche + 27 del constructor en verde; contenedor cambia el bloque comprimido 39 además de 0/48/57. Nativo verificado (26-11): detector `Camera::FC::Drv::ProcessEdt`, ojo→área `0x437b7598`→`0x437b7200`, pero sólo al responder a una petición de AF (de ahí lo del disparador) y con caducidad por temporizador; la A6300 añade `CPafStateEyeFocus`, ausente aquí. `EYE_START_AF` es Eye-Start AF (visor), no Eye AF. Alternativas entregadas: bucle en el PC y app `ar.eyeaf` (descartada). Sin instalar: la prueba física exige autorización. [Informe](../docs/capture/eye-af-cfw.md) | | Cifras | 4 427 pruebas colectadas en local; CI (sin firmware): 918 pasan, 2 310 omitidas. Censo de etiquetas 372/372 (100 %, mide documentación). 295 sesiones S con informe (numeradas en paralelo hasta S630; no son 630 sesiones) y 84 informes de fase E. Planes físicos con prueba 12/24 (P1–P24). Registro T001–T056 (53 filas) | [estado.json](audit/estado.json), [tablero](https://nicolvus.github.io/a6000-fw-decomp/progress/) |
| Cifras | 4 427 pruebas colectadas en local; CI (sin firmware): 918 pasan, 2 310 omitidas. Censo de etiquetas 372/372 (100 %, mide documentación). 295 sesiones S con informe (numeradas en paralelo hasta S630; no son 630 sesiones) y 84 informes de fase E. Planes físicos con prueba 12/24 (P1–P24). Registro T001–T056 (53 filas) | [estado.json](audit/estado.json), [tablero](https://nicolvus.github.io/a6000-fw-decomp/progress/) |
| **Fidelidad emulador ↔ cámara (auditada 15-12-2026)** | **0 `DIFIERE` en las 20 filas, pero 5 no se sostienen por la evidencia que citan** (1: rutas inexistentes y el `0x1d` que sí trae el `bt.txt`; 6: el documento citado no tiene el handshake; 13 y 14: los artefactos citados dan 0 disparos; 19: `NO_VERIFICADO` sin orden de lectura). CFW 4.35 `1aafcfbf…` reproducible **40/40 sin falsas** solo con `--funciones film,exfine,fb,minss,nr,pp --reconstruye --dat`; humo de 5 bloques en verde **2/2**; los tres arreglos del CFW se ponen **rojos** al revertirlos | [auditoría](../reports/auditoria-final-fidelidad-20261215.md) |
| Binarios publicados | Release GitHub `fw-3.23-3.24` (01-11-2026, a petición del usuario): `.dat` del 3.23 (instalado, T040) y del 3.24 (recuperación, solo offline). Release **`fw-3.25c-experimental`** (*pre-release*, R45): 3.25 corregido `d64ad6e3…` (**nunca instalado**) + 3.26 de vuelta atrás (un paquete 3.26 de recuperación sí se instaló en la cámara del autor, R49). No están en el árbol de git | [R8](../docs/PENDIENTES.md), [R45](../docs/capture/e26-r45-firmware-325c-experimental.md) |

## E26 — recuperación (todo offline)

| R | Resultado vigente | Informe |
|---|---|---|
| R1–R4 | Identidad del FDAT 3.25, comparación TPZL (fases A/B/C), Loader3 candidato, placa SY-1028 | [E26-RECOVERY](../docs/capture/e26-recovery.md) |
| R5–R7B | Loader3 de 128 KiB (recorte no íntegro), BLDR die0/plane0, INFO6 sin fuente; COLD fallido = bucle LED; escrituras NAND solo desde Linux | [R5](../docs/capture/e26-r5-loader3-servicio.md), [R6](../docs/capture/e26-r6-recuperacion-bionz.md), [R7](../docs/capture/e26-r7-recuperacion-estatica.md), [R7B](../docs/capture/e26-r7b-recuperacion-prelinux.md) |
| R8–R9 | Receptor serie del BootROM: tipo 0 = escritura RAM arbitraria, `0xFFFF` = salto (`0xc000500C`); CRC-32 reflejado `0xEDB88320`; eSRAM 1 MiB ejecutable (emulado) | [R8](../docs/capture/e26-r8-bootrom-uart-boss.md), [R9](../docs/capture/e26-r9-bootrom-ram-execution.md) |
| R10, R19 | USB Charger `054c:0994` = Darwin; HID solo Input, sin canal de escritura → descartado como vía | [R10](../docs/capture/e26-r10-usb-charger-recovery.md), [R19](../docs/capture/e26-r19-darwin-usb-static.md) |
| R11, R29 | Pinout CN4001 (19 pines) y CN4906 (18; BIONZ+Darwin combinados); `BOOT_SERIAL_IN` → Multi pin 9 vía `CM4002/CM4003` (montados por convención) | [R11](../docs/capture/e26-r11-bootrom-uart-physical-access.md), [R29](../docs/capture/e26-r29-pinout-cn4001-cn4906-completo.md), [R19/R20](../docs/capture/e26-r19-r20-cierre-estatico.md) |
| R12–R14 | LED 3+2 = −302 de **Loader3** (BOS o CFG); tiempos con reloj de 4 MHz; RAMCFG y FAT cumplidos por 3.21 y 3.25 | [R12](../docs/capture/e26-r12-bootrom-static-audit.md), [R13](../docs/capture/e26-r13-led-error-provenance.md), [R14](../docs/capture/e26-r14-ramcfg-bos-analysis.md) |
| R15–R17, R27–R28 | Loader3 acepta el residuo TPZL (solo avisa); el ARM7 escribe el residuo en el LDEC y nadie lo lee; semántica de silicio indecidible sin hardware (decisión C); sin muestras públicas de TPZL | [R15](../docs/capture/e26-r15-tpzl-custom-fw325.md), [R16](../docs/capture/e26-r16-ldec-hardware-audit.md), [R17](../docs/capture/e26-r17-arm7-ldec-segment-analysis.md), [R27](../docs/capture/e26-r27-arm7-isr-geometria.md), [R28](../docs/capture/e26-r28-tpzl-busqueda-externa.md) |
| R20–R23 | BootROM completo: selector `MODEREG` (`0xf2915010`) bit 0, GPIO4.21/22; receptor 8O1 ~16 000/~47 600 baudios; 57 rutinas, 109 pasos de traza, 25 códigos | [R20](../docs/capture/e26-r20-bootrom-selector.md), [R21](../docs/capture/e26-r21-bootrom-rx-serie.md), [R22](../docs/capture/e26-r22-bootrom-mapa-completo.md), [R23](../docs/capture/e26-r23-bootrom-flujo-completo.md) |
| R24–R26 | Loader2 247/247 y Loader3 674/674 funciones con rol; `\updater\mode` en `nflasha2` es condición necesaria de la cadena especial; `LD3:<<KEY>>` = clave de batería, descartada | [R24](../docs/capture/e26-r24-loader2-completo.md), [R25](../docs/capture/e26-r25-loader3-completo.md), [R26](../docs/capture/e26-r26-updater-mode-y-clave-pwric.md) |
| R30 | Fase A cerrada, B acotada (byte 0x32 no observado), C: con Done la cámara tiene exactamente el `nflasha3` del 3.25 | [R30](../docs/capture/e26-r30-updater-done-boundary.md) |
| R31–R33 | Bit 0 = `BOOT_MAIN`/`CL1000`; **valor real `MODEREG[15:0]=0x0003`** (23 volcados): el arranque normal pasa por la ventana serie con clave; la clave está en `nflasha0` (sector `0xc00` no borrado; validez y valor desconocidos) | [R31](../docs/capture/e26-r31-bootmain-bit0-cierre.md), [R32](../docs/capture/e26-r32-moderreg-valor-real.md), [R33](../docs/capture/e26-r33-veracidad-clave-nflasha0.md), [KEYTABLE](../docs/capture/e26-r20-keytable.md) |
| R34–R35 | `serial_entry` sin bucle de reintento (corrige R23 §2); `serial_receiver` recibe varios paquetes por llamada | [R34](../docs/capture/e26-r34-serial-entry-flags.md), [R35](../docs/capture/e26-r35-serial-receiver-multi-paquete.md) |
| R36 | Causa del −302: formato TPZL del 3.25 (residuo descartado por Loader3; registros ≠ 16 × 4096); 3.23 vs 3.25 = solo Darwin + `nflasha3`; corrige R16/R17 (residuo) y la recomendación «alinear a 512» | [R36](../docs/capture/e26-r36-causa-fallo-325.md) |
| R37 | Cierre estático: solo `\updater\mode` (en `nflasha2`) lleva al actualizador de `nflasha1`, que no lee `nflasha3` (corrige R26 §1.2); paquete **3.26** listo (3.24 ya no sirve); UART de Loader2/3 apagada por `Backup[0x510015]=0`; Darwin 3.25 sin comportamiento nuevo al encender | [R37](../docs/capture/e26-r37-cierre-estatico-recuperacion.md) |
| R38 | Guard de `sauu`: compara con `\updater\dat4` (`comp` = firmware válido); `CompleteUpdate` escribe la versión del FDAT → tras el 3.25 hace falta ≥ 3.26. Loader3 solo pide la entrada corta `MODE` (0 B); en el volcado basta 1 byte (entrada borrada, sector 132 de `nflasha2`); sin LFN persiste tras sesiones fallidas (corrige R37 §2) | [R38](../docs/capture/e26-r38-guard-y-entrada-updater.md) |
| R39 | Fallo del 3.25 reproducido en emulación (Loader3 + ARM7 reales, LDEC modelado: 361/369, Sony/corregida 0); `nflasha` lógico de MuMin → el byte de `MODE` no se escribe con lector externo, hace falta escribir desde el BIONZ; `MODE` persistente por FUENTE; guard USB sin batería; clave quizá legible en SRAM `0xc0001200` | [R39](../docs/capture/e26-r39-estatico-profundo.md) |
| R40 | JTAG/SWD del BIONZ: ningún cargador previo a Linux toca el DAP CoreSight (0xf2710000); `defconfig` `ice_*` de Sony arrancan bajo depurador; tras −302 la CPU no se apaga (bucle de LED sin `wfi`, ventana indefinida). No añade vía nueva sobre R5/R6/R29: falta población de R4911/R4912 y el eFuse de seguridad, no legibles estáticamente | [R40](../docs/capture/e26-r40-jtag-swd-bionz.md) |
| R41 | Caminos estáticos restantes: `c01f379a` = consola serie de Loader3/Loader2 (`beast`, `ldump`), solo lectura y muda con `Backup[0x510015]=0` (corrige R13/R37 §4/R40 §6); espera `CFG:Wait ICE` por GPIO 14.17 antes del −302 (bola no determinable). La consola usa la UART0 a 115 200 8N1 y su RX no llega al Multi (`R4002` XX). Ninguna vía nueva sin acceso físico | [R41](../docs/capture/e26-r41-caminos-estaticos-restantes.md) |
| R42 | Búsqueda en GitHub (sin hallazgos nuevos aplicables al CXD90014) y lectura directa del esquema (no el `.txt` OCR, que pierde la hoja): bolas de JTAG/eFuse/SWD, `FUSE_EN` atado a VDD, `NTRST` = neto `XRESET_CR` = entrada `XRESET` del propio chip; cobertura de GPIO verificada sobre el manual completo | [R42](../docs/capture/e26-r42-busqueda-externa-y-esquema-jtag.md) |
| R43 | Cierre estático de `CL1000`/`BOOT_MAIN` (bit0): el GPL de Sony no define su polaridad (solo nombra el bit1); trazado vectorial (`pdftotext -bbox`+`pdftocairo -svg`, sin OCR) de la hoja CLK BOOT muestra que `CL1000` no tiene salida hacia el conector Multi — sin atajo externo, sigue siendo físico interno. Efecto lateral: `BOOT_SERIAL_IN` (bit1) llega al pin **10** de CN4001, no al 9 (corrige R11/R19/R20/R29) | [R43](../docs/capture/e26-r43-cl1000-sin-acceso-externo.md) |
| R44 | La comprobación de clave es una sola palabra de 32 bits comparada en una instrucción (`ldrd`+`cmp`), sin canal lateral; `error_blink` es un bucle infinito (exige apagar/encender por intento) → **fuerza bruta descartada**. Mejor vía ya conocida (R20/R23): `GPIO4.22!=0` evita la clave por completo. Reabierto el pin físico de ese bit con el método de R43: sin cierre, candidato débil `GPIO_SB_5`/bola N8. Sesión REA de `av-cam.bin` (§6): la asignación banco/bit de las 26 funciones que leen GPIO depende de la base de datos de propiedades de Sony (IDs opacos) — bloqueado por el mismo límite que `E1` | [R44](../docs/capture/e26-r44-gpio4-bit22-busqueda-pin.md) |
| R45 | 3.25c: mismo BIONZ/Darwin que el 3.25, `nflasha3` con forma de Sony; constructor endurecido (`_splice`, máx. 126 sectores como Sony; el de R36 daba 129). 30/30 sobre el `.dat` final, emulación 0/369 fallos; publicado como *pre-release* experimental y teórica | [R45](../docs/capture/e26-r45-firmware-325c-experimental.md) |
| R46 | Procedimiento físico planeado para SWD al BIONZ (sin osciloscopio): materiales, fases F1–F9, criterios de parada. R4911/R4912/CN4906 confirmados sin montar | [R46](../docs/capture/e26-r46-procedimiento-fisico-swd.md) |
| R47 | Primer contacto SWD real: DPIDR/APs leídos, RAM volcada, `halt`+registros confirman −302 en registros; cadena de puntos de parada hasta el arranque 2 confirma físicamente que P2 (`CFG_E:Load file`) falla al cargar `\sabin\idt_cam.bin` de `nflasha3` (§15) | [R47](../docs/capture/e26-r47-primer-contacto-swd-lectura-ram.md) |
| R48 | Plan de entrada al actualizador sin escribir NAND (forzar `r0=0` en `chk updater` por SWD); P0/P1 preparados; primer intento de instalación del 3.26 cortado al 45 % (`0x1063`, NG de Darwin) | [R48](../docs/capture/e26-r48-plan-recuperacion-actualizador-swd.md) |
| R49 | **Cierre:** script corregido para el arranque único real; P1 ejecutado con éxito, reintento de instalación completo (`CMD_COMPLETE`). **Cámara recuperada, firmware 3.26 confirmado** | [R49](../docs/capture/e26-r49-cierre-recuperacion-326.md) |
| R50–R64 | Paquetes 3.27–3.38; obturador electrónico funcionando desde el 3.30 (envío en línea de `pkt[0x0e]`); EFCS activado negro desde 1/1000 incluso en el 3.37 de Sony; NVRAM, NAND y Darwin descartados como causa; marca EFCS `pkt[1]` 0x02/0x40 | [R54](../docs/capture/e26-r54-paquete-330-envio-pkt0e.md), [R57](../docs/capture/e26-r57-paquete-336-darwin-eq1.md), [R58](../docs/capture/e26-r58-auditoria-nvram-nand-calibracion.md), [R63](../docs/capture/e26-r63-swd-efcs-on-off.md), [R64](../docs/capture/e26-r64-darwin-marca-efcs.md) |
| R65 | `t` = 0 al arrancar; tiempos de Darwin en µs; con EFCS activado `S+0x48 = T − u16[G+0x42]` y cierre con `B+0x8a`/`B+0x86` según la rama (R68: las ramas no explican la pérdida) | [R65](../docs/capture/e26-r65-darwin-efcs-on-resta-g42.md) |
| R66 | B/G de Darwin = NVRAM `0x1850001`/`0x1850000` (no `0x30102`, corrige R58 §13 y R61–R65); idénticas en 28 volcados; temporización de Darwin continua → la pérdida no es de Darwin | [R66](../docs/capture/e26-r66-bloques-darwin-en-nvram-1850000.md) |
| R67 | Con EFCS, Darwin baja P4C (`CA_1ST_CURTAIN_START`, flanco hacia BIONZ `SENS_B`/`GPIO_9`) y `T − 3,4 ms` después suelta P4E (`2ND_CURTAIN_MG`); la pérdida está en el retardo flanco→reinicio (BIONZ/sensor) o en la cortina; prueba pasiva E26-R67-GPIO9 | [R67](../docs/capture/e26-r67-eventos-a-b-p4c-p4e.md) |
| R68 | Auditoría de R65–R67: corregidos la explicación del negro (R65 §3), `0x30102` en R65, la saturación de B86 y esta tabla global; cuatro afirmaciones rebajadas a INFERENCIA | [R68](../docs/capture/e26-r68-auditoria-r65-r67.md) |
| R69 | Revisión de R56–R64: notas de corrección en R58/R61/R62/R63/R64 (`0x30102` y `0x30100` no son bloques de Darwin; `t` = 0); B (P4E ← 1) suelta la segunda cortina y la separación A–B no depende de `ip`; B86 descartado | [R69](../docs/capture/e26-r69-revision-informes-efcs.md) |
| R70 | P4C sube en la preparación (`0x1811a`) y se rearma después (`0x28dc5`, acción 0x14): A siempre genera el flanco en Darwin. `ip` (`0x237cc`) no toca líneas de cortina; `0x182d8` usa `G+0x42` solo en plazos largos. Sin pendientes estáticos del problema EFCS |
| R71 | Medida SWD de los GPIO del BIONZ (42 disparos): fin de exposición (`b0.8↓`) sigue a B; lectura `b7.21` ≈ 66 ms; a 1/1000 el BIONZ hace lo mismo con EFCS activado y desactivado. P4C sin identificar; siguiente: analizador lógico |
| R72 | NVRAM `0x30087+0xa0..` → `record+0x156` solo con EFCS (90 líneas ≈ 1,37 ms; posible palanca sin código); `[0x20000050]` de Darwin viene del cargador. Pendientes E26-R72-30087 y -DARWIN-CFG |
| R73 | Corrige R72: `0x30087` va a StillInfo+0x2b4 (procesado en Linux), no al sensor. Ganchos de `sl` = variables de depuración del grupo 2. Sin fuente estática por unidad en el BIONZ |
| R74 | **Conclusión final:** causa física. El BIONZ no depende de T en el EFCS oficial y la pérdida sigue a `B − A` de Darwin. Pruebas físicas en E26-R74-FISICO; compensación opcional `0x1850001+0x86` = 1256 (E26-R74-COMP) |
| R75 | **Verificación de R74 y Darwin:** R74 §2–§3 verificados (14 lecturas de `0x30097+0x15`; clase 3 fija por tres vías). Darwin sin mecanismo que dependa de `B − A` (P4E 5 ms fijo). **Corrige R74 §4:** la pérdida es función de `B − t0` (retardo de B desde el armado), no del flanco A. Pendiente E26-R75-T0 |
| R77 | **Preparación y P4D:** P4C ← 1 (`0x17cee`) primero; con EFCS y tipo 1/2 el único P4D ← 1 de la captura va tras el armado (`0x190fc → 0x199b8 → 0x1ffce`) con retardo de configuración fijo, sin T; preparación→0x1f solo medible. Corrige R75 §2.3. [R77](../docs/capture/e26-r77-preparacion-p4d-orden-temporal.md) | `test_e26_r77_preparacion.py` |
| R78 | **Límites de R77 cerrados:** `0x1e4aa/c2/f6` = seguir/retener/ceder; 09/0a/13/14 gobiernan la máquina S `0x28dd4` (sin P4C–P4E ni T; P4B solo por error de vigilancia); `0x1fee2` solo por `0x1984e` (4 raíces). [R78](../docs/capture/e26-r78-cierre-limites-r77.md) | `test_e26_r78_limites_r77.py` |
| R79 | **Restos de R78 cerrados:** `0x295c4` = evento `0x16` (cola 2, paquete `0x31` del host, fuera de la captura); `0x25b70` = lista de arranque; 04–06 de S avanzan (stubs), `0x2f` espera bandera externa; sin T ni P4C–P4E; reejecución de S fuera de la imagen. [R79](../docs/capture/e26-r79-cierre-restos-r78.md) | `test_e26_r79_restos_r78.py` |
| R81 | Parche Darwin con tabla EFCS (R76) BLOQUEADO (levantado en R82): el cave `0x13d5a` está en la función viva `0x13d58` (`bl` en `0x1516c`) y no hay ≥ 40 B libres en la imagen; la vía NVRAM (a) sigue disponible | [R81](../docs/capture/e26-r81-auditoria-opus-parche-efcs.md) |
| R82 | **Parche EFCS v3 en sitio:** el prefijo `0x18d6e..0x18e0f` (162 B) se reescribe con la tabla `c(T)` integrada (`G+0x48`, 14 × `{s16 T−G42, u16 c}`), mismo tamaño y sin hueco; equivalente al original (1 M estados + 786 k combinaciones, modelo a mano, oráculo con cave anexado). Volcados NVRAM `B86 = 1256` / `G42 = 2157` listos sin escribir (E26-R82-NVRAM). Anexar (C): el actualizador admite hasta 246 023 B, el cargador solo se decide en cámara. Sin hueco ≥ 40 B (B). Pendiente en cámara: E26-R82-CAMARA | [R82](../docs/capture/e26-r82-parche-efcs-v3.md) | `test_e26_r82_parche_efcs_v3.py` |
| R83 | **Informe final EFCS negro:** no es firmware ni datos (alta); causa física más probable (media); parche v3 de Darwin listo sin instalar, útil de 1/1000 hacia abajo. Siguiente: pruebas físicas y prueba NVRAM con autorización |
| R85 | Fotos DSC03749–03779: pérdida EFCS real ≈ 1,0–1,16 ms → tabla calibrada R85b `analysis/e26-r85/tabla-r85b.json` (11 tripletas 1/4000…1/60; media ±4 %; EFCS uniforme solo hasta 1/500); **Silent sin calibrar en el CFW** (`av-cam` 3.73/3.75 sin ShutMode 0 + `r5`): +3,5…+5,5 EV a cualquier velocidad; solo el parche RAM por disparo lo nivela | [R85](../docs/capture/e26-r85-calibracion-fotos-3749-3779.md) |
| R86 | **CFW 3.76** (3.75 + Silent calibrado en `av-cam`: ShutMode 0 + `r5` desde Tv, enganche `0x438c82fe`, cueva `0x43FB7E00`; emulado) y tabla EFCS R86 (solo 2.ª tanda); ambos sin instalar/escribir (E26-R86-INSTALAR) | [R86](../docs/capture/e26-r86-cfw-376-tres-modos-nivelados.md) |
| R87 | Silent del 3.76 inerte (condición `cap+0x41d` = 0); corregido y recalibrado (E = 17,135 µs·n + 564 µs, validado en RAM 0,93–1,10 de 1/1250 a 1/50) en el **CFW 3.77** (sin instalar); tabla EFCS R87; disparo remoto con RemoteShutter v9b (`/mode`, no usar solo RAW) | [R87](../docs/capture/e26-r87-disparo-remoto-y-recalibracion.md) |

**Conclusión operativa:** la recuperación física se completó por SWD (R46–R49): se forzó la entrada al actualizador de fábrica sin
escribir NAND ni memoria (solo un registro de CPU durante el arranque), y el actualizador oficial de Sony instaló el 3.26, que
restauró `nflasha3`. La cámara arranca en modo normal. Pendiente solo retirar la sonda y decidir si se retoma el obturador electrónico.

## Obturador — hallazgos que siguen vigentes (VERIFICADO salvo nota)

- **Darwin gobierna el obturador y la energía** (`DD_ON1/2/3`, E24-01); bootloader propio en `0x0–0x41ff` (E24-02). Ningún Darwin defectuoso
  tiene recuperación demostrada (E24-04, E25-04). Base ROM `0x4200`.
- **B1a**: `0x1fe6a: 28 46 → 0a e0` fuerza la compuerta `0x1fe66` a 0 → lista `[0,7,8,9,10]` sin motor en captura ni rearme (E24-05, E25-02).
- **Exposición sin cortina** (E25-10): fila `i` = T + ≈7 ms + 15,2 µs·i; con ShutMode 0 la integración es uniforme y vale (4219 − `r5`) × 15,2 µs (T046/T047).
- **Productor nativo** `0x4383fa40`: `r5`, ShutMode 0 y `svd` desde Tv/período/VTS; emulado ±1 línea frente a T047 (E25-15/16). VTS real de foto 4176 (T053).
- **Selector EFCS/Electronic + C3-B** (E25-24b/25/26): `cap+0x41c → pkt[0x0e] → S+0x3e`; enganche `0x438c82fe`, cueva `0x43541840`; verificado offline, nunca físicamente antes del 3.25.
- **Captura BIONZ↔Darwin** (E24-05a…h-4): ID `0x0c` arranca la máquina de 49 estados; fin = Darwin→BIONZ `0x0e`; P29/ADC-A/ADC-B sin bloqueo demostrado.
- **Silent A7S**: LIRO `0x40e3` → `+0x250` bit `0x20`; la A6000 no tiene ese selector (S401/S402). Ausencia estática ≠ incapacidad de hardware.
- **RecordStill/RecordImage** A6000 ≡ A7S salvo logs; cola `0x40193` trazada; origen del local 4/2 de `ModelScalarPb` sin resolver (E1, `NO_VERIFICADO`).

## Correcciones fundamentales (no reutilizar las versiones previas)

Trazabilidad completa: [CORRECTIONS](../docs/CORRECTIONS.md) y [STATE § Conclusiones corregidas](../docs/STATE.md).

- E26: R41 corrige R13/R37 §4/R40 §6 (consola serie en el bucle de error); R13 corrige R12 (el LED es de Loader3); R21 corrige los baudios de R8/R9/R11; R29 corrige el pinout de R11; R32 corrige «bit 0 = 0 en uso
  normal» (R20/R23); R33 corrige R23 §1; R34 corrige R23 §2; R11 corrige eSRAM 16 MiB → 1 MiB y R9 el CRC «0x07» de R8.
  R43 corrige R11/R19/R20/R29: `BOOT_SERIAL_IN` llega al pin 10 de CN4001, no al 9.
- S401 negaba el manejador LIRO `0x40e3` en la A7S: sí existe (S402). `0x90b248` es RecordImage, no RecordStill.
- Destinos BL `0x7484dc`/`0x755af8` (S382) y MOVW/MOVT de `0x40193` (S384) eran falsos. Sesgo `+0x58` de S303rev1/S304/S305 corregido.
- Carril B: S325 (posición→columna), S329 (bases T2/T3), S331 (`obj+0x2b4` = flag de log), `0x43fef404` = ids de `Camera::Lens::ODL`.
- Cadenas ≠ funcionalidad (S168, S172). S605–S627: siete gemelas erróneas y 13 textos truncados. SetImageWrited = `0x6108/0x1007`.
- E23 «`0x1fe66`→0 no desactiva el rearme» superado por E24-05. El «límite de ~65 ms» es de la ruta manual `r5`, no del firmware (E25-17).

## Decisiones técnicas vigentes

- **REA primero**, Ghidra histórico (`silent-liro.gpr`, readOnly) como respaldo; una consulta vacía de REA no prueba ausencia. Una sola
  sesión `session_daemon.py` + `q.py`; verificar lo decisivo contra bytes ([STATE § Política](../docs/STATE.md)).
- Ningún acceso físico, flasheo ni escritura en la cámara sin autorización expresa para ese caso concreto. Backup NVRAM y fila T0NN antes de cualquier prueba.
- Commit convencional por fase con PENDIENTES en el mismo commit; push a `origin/main` tras cada fase; nunca firmware, binarios de Sony ni datos personales.

## Pendientes activos prioritarios (autoridad: PENDIENTES; triaje del 07-11-2026 y R69: quedan 13)

| ID | Estado | Qué falta |
|---|---|---|
| E26-R74-FISICO | ABIERTO (R74: causa física; pruebas: sonda, flex CN4900, batería, obturador) | La pérdida (≈1,27 ms; negro desde 1/1000) no viene de Darwin. Procedimiento listo (R69 §4): leer por SWD si llega el pulso de P4C (`CA_1ST_CURTAIN_START`) al BIONZ; después, continuidad o analizador lógico | R75: referencia `B − t0`, ver E26-R75-T0.
| E25-11 | ABIERTO (consolidado) | Llevar al firmware la corrección ShutMode 0 + `r5` que hoy aplica la app; velocidades > 1/300 y < 1/15; validación en cámara |
| E26-R49-SONDA | ABIERTO (físico) | Retirar los hilos de R4911/R4912 (antes, ejecutar la lectura de E26-R66-RESET, que los usa) |
| R1 / R7 | PARCIAL / BLOQUEADO | Copia externa del respaldo; commits antiguos en `refs/pull/*` de GitHub (requiere al soporte de GitHub) |
| DOC-SITIO-EN | ABIERTO (decisión del usuario) | Sitio de Pages solo en español y con el hito 3.23; traducir/actualizar o dejarlo así |
| G2–G8 | ABIERTO | Carril de interfaz, independiente del obturador |
| OG-1…OG-7 | EN CURSO (25-11-2026, [G112](../docs/gui/g112-opengate-video-3-2.md), [G113](../docs/gui/g113-opengate-video-parche.md)) | Open gate en vídeo: 6000×4000 grabando **descartado** (sensor 14,98 Hz); única vía de firmware **1440×960** (el validador `FUN_4391c540` mata 1920×1280); el sensor ya lee 3:2 de altura completa en `0x03` (2000×800, solo Live View). Alternativa de riesgo cero hoy: timelapse 3:2 6000×4000. G113: open gate implementado en estático (alto 3:2 a 24p y 60p, raster 1440×960, pedido del formato forzado) y build `og` 3.96 `eb0c0481…` auditada 29/29; sólo queda la validación física (OG-8) |
| USB-CARGA-1/3 | ABIERTO (23-11-2026) | Ni la A6300 carga encendida. `USB_CHG_IC_SET` (0x0d20/0xa0) llega a Darwin; la prueba con cargador de pared **no aplicó la orden** (`adjstctl` repite la secuencia 1 y Darwin la descarta, `res 0x88`). Bien aplicada: 10 min 48 → 50 % (≈ +0,18 %/min; `normal` ≈ −0,5 %/min): primer indicio de carga real encendida. Una prueba anterior colgó el Linux a los ~13 min. Ver [usb-carga-encendida](../docs/capture/usb-carga-encendida.md) |

## Bloqueos y límites de evidencia

- Sin sembrar funciones Thumb a mano, REA no cubre `0x437…`/`0x438…`; usar Ghidra histórico para verificar bytes.
- Valores en ejecución (rectángulos `[EXL]`, Backup `0x3000b`, `params[+9]`, activación de RecordImage) no salen del binario.
- `nflasha0`, INFO6 (die0/plane1/block2) y el arranque de Darwin no están en ningún respaldo.
- Censo, número de pruebas y sesiones miden documentación y verificadores, no funcionamiento en cámara.

## Protocolo de sesión

**Al empezar:** `AGENTS.md`/`CLAUDE.md` → este archivo → pendientes relevantes en [PENDIENTES](../docs/PENDIENTES.md) → solo los informes
necesarios (`scripts/knowledge/search.py`, [INDEX](../docs/INDEX.md)).
**Durante:** `knowledge-navigation`; `contradiction-audit` antes de reutilizar un hallazgo; marcar `VERIFICADO` / `INFERENCIA` / `NO_VERIFICADO`.
**Al terminar (en este orden):** informe en `docs/capture/` (+ prueba/evidencia) → fila de PENDIENTES → [STATE](../docs/STATE.md) si cambió una
conclusión → este archivo solo si cambió el contexto mínimo (≤ ~150 líneas; **sin bloques por sesión**: una fila en las tablas de arriba) →
una entrada en [PROGRESS](PROGRESS.md) → `python scripts/knowledge/build_subsystem_index.py` y `knowledge-maintenance` → commit y push.
El README solo cambia si cambia el estado global (tabla «Estado técnico actual» o «Último cierre»).

## Responsabilidades documentales

[README](../README.md) portada pública · **este archivo** contexto mínimo · [STATE](../docs/STATE.md) conclusiones y límites vigentes ·
[PENDIENTES](../docs/PENDIENTES.md) tareas (única fuente) · [PROGRESS](PROGRESS.md) historial cronológico ·
[INDEX](../docs/INDEX.md) informes por subsistema · `docs/capture/` informes · `analysis/` evidencia · `tests/` verificadores ·
[subproyecto](../projects/electronic-shutter/README.md) 
