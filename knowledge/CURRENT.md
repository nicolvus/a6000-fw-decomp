# Estado actual — léeme primero

Contexto operativo mínimo para agentes. Última revisión: **10-12-2026** (corrección de la matriz de fidelidad
contra la auditoría del 15-12). No es historial ni fuente de verdad de los pendientes: ver
[Responsabilidades](#responsabilidades-documentales). Historial de sesiones anteriores:
[CURRENT-historial-2026-12-09](history/CURRENT-historial-2026-12-09.md) (los historiales del 31-10 y del
26-10 que citaba la versión anterior **no están en esta rama**).

> **Fechas:** el reloj de la máquina está en **2026-12-10**; los informes del 12 al 15-12-2026 llevan la fecha
> del encargo y van por delante del reloj (D-10). Se conservan los nombres; ninguna fecha posterior al
> 10-12-2026 es una medida del reloj.

## Últimos cierres (el detalle, en su informe)

- **Probar el CFW con sus Film en 27 s, y la foto del look auditada (11-12-2026):** `arranca_paquete.py` va del
  `.dat` a la cámara emulada con ese CFW en **26,7 s** (antes >30 min de USB más escalera; con la pantalla de disparo,
  167,9 s) e `film_rapido.py` prueba un look propio y uno OF en **135,75 s**. El firmware **sí** programa el ISP en el
  emulador: la LUT 3D 5×9×9 en 8 bancos de `0xF3017000…` y la T en `c68[8]`, **byte a byte** la del modelo. La foto del
  look se aplica en el anfitrión, y contra la serie real de cámara da **10/41 iguales** (todos sin curva T) y 31
  desviados con la cámara 29,3 L\* más oscura: no es la tabla, es la curva. Humo **6/6 en 839 s**.
  [informe](../reports/emulador-film-cadena-20261211.md) · [arranque](../reports/arranque-paquete-20261211.md) ·
  D-44, D-45, `EMU-ARRANCA-PAQUETE`, `FILM-AUDIT-CAMARA`.
- **Matriz de fidelidad corregida (10-12-2026):** las 20 filas con fuente real y ruta que existe; 2
  `NO_VERIFICADO` con orden de solo lectura (14 → `pedido` §1, 19 → §8); declaraciones falsas retiradas.
  Informe [corrección](../reports/correccion-matriz-fidelidad-20261210.md) · matriz
  [fidelidad-emulador-cfw-20261212](../reports/fidelidad-emulador-cfw-20261212.md) · PENDIENTES `AUD-FID-MATRIZ`.
- **Fila 15 = `EXPLICADO` (`ejecución`), 15-12-2026:** el `[+0x19c] = 2` lo pone el constructor del objeto
  (`0x69CF4C` → `0x68C62C`/`0x68C632`); las acciones `0x31` (Backup) y `0x2a` (ParamList `0x149`) no se
  despachan, y el Backup real del chip dice `107010E = 02`. [Informe](../reports/autodisparador-campo-19c-20261215.md).
- **Eje ISO cerrado en bytes, 13-12-2026:** el `Sv` del par es `[0x43EA5B4C+0xEC]`/`[+0xDE]` (el `out[1]` de
  la decisión es siempre 0); tabla `0x43BC48E0`, `0x23` = 25 600; palanca 210 con 12/12 puntos. Filas 10-11.
  [Informe](../reports/ae-eje-iso-20261213.md) · `AE-EMU-ISO` · D-43aw.
- **Ack `(0x3100,0x753F)`:** lo dispara el volcado de estado `0x69A204` con el **primer id ausente** de la
  `ParamList`; caso 22 = `0x1200F017` (`0x6922A8`). En QEMU no se cierra la ejecución (D-43au/av).
  [Informe](../reports/ack-753f-disparador-20261213.md) · `FOCUS-BRACKET-CMP-753F`.
- **Focus Bracket en QEMU:** el consumidor de `0x750a` corre; el que contesta el CMP no está en la imagen; un
  pulso = una toma (`build/emu435/palanca2`, `build/emu435/fb753d`). [Informe](../reports/focus-bracket-consumidor-750a-20261212.md).
- **Humo de la 4.35 en un comando:** 5 bloques en verde 3/3 (`build/emu435/humo436/{r1d,r2d,r3d}/humo.json`);
  el snapshot se arregló midiendo seis causas (base dormida, DDR a medio cargar, vigilante, fotograma
  restaurado, espera por nombre de proceso, `guardar` sin `.mig`). [Informe](../reports/humo-436-20261213.md).
- **`Stage_EncodeJpeg_MainYC` residente siempre:** vive en `0x385E90` (VA `0x438C6E90`) y Loader3 copia el
  fichero entero; la firma de D-43ae era la del fichero de fábrica, no la del parcheado.
  [Informe](../reports/cfw-43ae-stage-encodejpeg-20261209.md) · `EMU-AVCAM-FIRMA-207`.

## Estado global

| Aspecto | Estado | Fuente |
|---|---|---|
| **Cámara** | Build `pp` 3.93 instalada (24-11-2026, SWD R48); G107 (validador `EnumValueCheck` de `libObj`) y G108 (bucle de `iso` = ISO 128000+) corregidos en `iso` `fee2bc4f…` y `film` `727fb352…`; build `todo` `fd4d853c…` auditada y **sin instalar**. Nada instalado hasta orden del usuario | [PENDIENTES](../docs/PENDIENTES.md) |
| **Prioridad** | Obturador electrónico funcionando desde el 3.30 (R54). Abierto: con **EFCS activado** pierde ≈1,27 ms y sale negro desde 1/1000, **también con el firmware de Sony**; R74/R75: causa física, función de `B − t0`; R83: parche Darwin v3 listo sin instalar. `0x30102` no es Darwin | [R66](../docs/capture/e26-r66-bloques-darwin-en-nvram-1850000.md), [R83](../docs/PENDIENTES.md) |
| Recuperación | Cerrada (R49); las vías alternativas se cerraron en el triaje del 07-11-2026 | [R49](../docs/capture/e26-r49-cierre-recuperacion-326.md) |
| Hito del obturador | Electrónico desde el **3.30** (envío en línea de `pkt[0x0e]` + compuerta de Darwin); 3.35 con la exposición calibrada por el parche de RAM (R56 §7); el 3.23 fue el primer hito (T040) | [R54](../docs/capture/e26-r54-paquete-330-envio-pkt0e.md) |
| Firmware 3.25 (histórico) | Selector + C3-B + Darwin condicionado; su `nflasha3` bloqueó la cámara (formato TPZL, R36) y se corrigió en el 3.25c | [R36](../docs/capture/e26-r36-causa-fallo-325.md), [R45](../docs/capture/e26-r45-firmware-325c-experimental.md) |
| **Arnés de la UI (G22-B)** | Arranca en la pantalla de disparo con botonera completa de la A6000 (`im.elf` 3.21 bajo QEMU + `sonyshim.so`, reproducible con `scripts/gui/harness/setup.sh`); F3/F4/F5 hechas (GPUDUMP + `gpu_raster.py`, teclas por `INJECT`, `/usr` de un CFW por `pkg_usr.py`); av-cam corre en la LIRO VM y contesta por `AVQ=`; foto y clip reales a la SD (26-11-2026) y auditoría de CFW desde la pestaña Firmware. **Abierto:** reproducción/recuento de la SD y `G22-ACCION4-FALLA`. Detalle en el historial | [G22](../docs/gui/g22-arnes-ui-qemu.md), [av-cam](../docs/gui/g22-avcam-puente.md) |
| **Monocromo real (G118, 02-12-2026)** | Color Mode B&W tipo 8 → id `0x1b` → matriz pancromática `0x12` (BT.601 ×1024) ⇒ `Cb=Cr=128` exactos; sobre `DSC03085.JPG` real `max abs(Cb−128)=0`, −45 % de tamaño | [G118](../docs/gui/g118-modo-monocromo-real.md) |
| Repos externos (E26-R90) | 7 repos auditados (ignorados): DFE/REGULUS, gamma ISP `0xF3215300` y matriz `0xF321550C` verificadas en hardware y en nuestro `av-cam` 3.21; a6k compila y captura 6000×4000; DFE 83/83 nombres en Ghidra. Nada probado en nuestra cámara | [informe](../docs/capture/e26-r90-repos-externos.md) |
| Revisión externa R91 (29-11-2026) | Solo documental: etapa ISP de croma `0x156ac…` y nitidez `0x15c14/18` (`E26-R91-ISP-SAT`), contrato `CameraEx`, modelo de captura a6k y método `avcam-map` A6400 | [informe](../docs/capture/e26-r91-comparativa-informes-externos.md) |
| Pregunta original (S51) | Exposición totalmente electrónica a resolución completa: A/B/C = NO en estático; superada por el parche de Darwin (límite de E25-10) | [S51](../docs/capture/s51-decision.md) |
| **Eye AF (carril H)** | Dentro del CFW por bytes: `av-cam 0x437b723c` `38d1`→`00bf` (`bne`→`nop`) aplicado por `scripts/cfw/eye_af_patch.py`; 7 pruebas del parche + 27 del constructor en verde. Sin instalar | [informe](../docs/capture/eye-af-cfw.md) |
| **Fidelidad emulador ↔ cámara (corregida 10-12-2026)** | **20 filas, 0 `DIFIERE`, cada una con fuente real y ruta de la medida que existe**; 2 `NO_VERIFICADO` con orden de solo lectura (14: estado de la `ParamList`, `pedido` §1; 19: carga USB, `pedido` §8). CFW 4.35 `1aafcfbf…` reproducible **40/40 sin falsas** solo con `--funciones film,exfine,fb,minss,nr,pp --reconstruye --dat`; la invocación corta da rojo porque el paquete lleva Min.SS | [corrección](../reports/correccion-matriz-fidelidad-20261210.md), [matriz](../reports/fidelidad-emulador-cfw-20261212.md) |
| Cifras | 4 427 pruebas colectadas; CI (sin firmware): 918 pasan, 2 310 omitidas. Censo de etiquetas 372/372. 295 sesiones S con informe y 84 informes de fase E. Planes físicos 12/24. Registro T001–T056 (53 filas) | [estado.json](audit/estado.json) |
| Binarios publicados | Release `fw-3.23-3.24` y *pre-release* `fw-3.25c-experimental`; no están en el árbol de git | [R45](../docs/capture/e26-r45-firmware-325c-experimental.md) |

## E26 — recuperación (todo offline)

| R | Resultado vigente |
|---|---|
| R1–R7B | Identidad del FDAT 3.25, comparación TPZL, Loader3 de 128 KiB, BLDR die0/plane0, INFO6 sin fuente; COLD fallido = bucle LED. [RECOVERY](../docs/capture/e26-recovery.md) |
| R8–R14 | Receptor serie del BootROM (tipo 0 = escritura RAM, `0xFFFF` = salto `0xc000500C`; eSRAM 1 MiB); USB Charger `054c:0994` = Darwin y HID sin canal de escritura; pinout CN4001/CN4906; LED 3+2 = −302 de Loader3. [R8](../docs/capture/e26-r8-bootrom-uart-boss.md), [R12](../docs/capture/e26-r12-bootrom-static-audit.md) |
| R15–R29 | Residuo TPZL aceptado y nunca leído; semántica de silicio indecidible sin hardware; BootROM completo (selector `MODEREG` bit 0, 57 rutinas, 25 códigos); Loader2/3 247/247 y 674/674; `\updater\mode` condición necesaria. [R20](../docs/capture/e26-r20-bootrom-selector.md), [R24](../docs/capture/e26-r24-loader2-completo.md) |
| R30–R45 | Fase A cerrada y C: con `Done` la cámara tiene el `nflasha3` del 3.25; bit 0 = `BOOT_MAIN` (`MODEREG[15:0]=0x0003`); `serial_entry` sin reintento; causa del −302 = formato TPZL (corregida en 3.25c, `nflasha3` con forma de Sony, 30/30); `BOOT_SERIAL_IN` al pin 10, no al 9. [R36](../docs/capture/e26-r36-causa-fallo-325.md), [R43](../docs/capture/e26-r43-cl1000-sin-acceso-externo.md) |
| R46–R49 | **Cierre:** SWD al BIONZ (R4911/R4912), plan de entrada al actualizador con `r0=0` en `chk updater`, instalación completa y firmware 3.26 confirmado. [R46](../docs/capture/e26-r46-procedimiento-fisico-swd.md), [R49](../docs/capture/e26-r49-cierre-recuperacion-326.md) |
| R50–R87 | Paquetes 3.27–3.77: obturador electrónico desde el 3.30; EFCS negro desde 1/1000 también en Sony; NVRAM/NAND/Darwin descartados como causa; R74/R75 causa física (`B − t0`), R77–R79 P4D y máquina S, R82 parche EFCS v3 en sitio, R85/R87 calibración (tabla R85b; Silent recalibrado en el 3.77) y RemoteShutter v9b. [R82](../docs/capture/e26-r82-parche-efcs-v3.md), [R87](../docs/capture/e26-r87-disparo-remoto-y-recalibracion.md) |

**Conclusión operativa:** la recuperación física se completó por SWD (R46–R49): se forzó la entrada al
actualizador de fábrica sin escribir NAND ni memoria y el actualizador oficial instaló el 3.26, que restauró
`nflasha3`. La cámara arranca en modo normal. Pendiente solo retirar la sonda.

## Obturador — hallazgos que siguen vigentes (VERIFICADO salvo nota)

- **Darwin gobierna el obturador y la energía** (`DD_ON1/2/3`, E24-01); bootloader propio en `0x0–0x41ff`; base ROM `0x4200`.
- **B1a**: `0x1fe6a: 28 46 → 0a e0` fuerza la compuerta `0x1fe66` a 0 (E24-05, E25-02).
- **Exposición sin cortina** (E25-10): fila `i` = T + ≈7 ms + 15,2 µs·i; con ShutMode 0 la integración es uniforme y vale (4219 − `r5`) × 15,2 µs.
- **Productor nativo** `0x4383fa40`: `r5`, ShutMode 0 y `svd` desde Tv/período/VTS; emulado ±1 línea (E25-15/16); VTS real de foto 4176 (T053).
- **Selector EFCS/Electronic + C3-B** (E25-24b/25/26): `cap+0x41c → pkt[0x0e] → S+0x3e`; enganche `0x438c82fe`, cueva `0x43541840`.
- **Captura BIONZ↔Darwin** (E24-05a…h-4): ID `0x0c` arranca la máquina de 49 estados; fin = Darwin→BIONZ `0x0e`; P29/ADC-A/ADC-B sin bloqueo demostrado.
- **Silent A7S**: LIRO `0x40e3` → `+0x250` bit `0x20`; la A6000 no tiene ese selector (S401/S402). Ausencia estática ≠ incapacidad de hardware.
- **RecordStill/RecordImage** A6000 ≡ A7S salvo logs; origen del local 4/2 de `ModelScalarPb` sin resolver (E1, `NO_VERIFICADO`).

## Correcciones fundamentales (no reutilizar las versiones previas)

Trazabilidad completa: [CORRECTIONS](../docs/CORRECTIONS.md) y [STATE § Conclusiones corregidas](../docs/STATE.md).

- E26: R41 corrige R13/R37 §4/R40 §6; R13 corrige R12 (el LED es de Loader3); R21 los baudios de R8/R9/R11; R29 el pinout de R11; R32 «bit 0 = 0 en uso normal»; R43 `BOOT_SERIAL_IN` al pin 10; R11 eSRAM 16 MiB → 1 MiB y R9 el CRC de R8.
- S401 negaba el manejador LIRO `0x40e3` en la A7S: sí existe (S402). `0x90b248` es RecordImage, no RecordStill.
- Destinos BL `0x7484dc`/`0x755af8` (S382) y MOVW/MOVT de `0x40193` (S384) eran falsos; sesgo `+0x58` de S303rev1/S304/S305 corregido.
- Cadenas ≠ funcionalidad (S168, S172); S605–S627: siete gemelas erróneas y 13 textos truncados. SetImageWrited = `0x6108/0x1007`.
- E23 «`0x1fe66`→0 no desactiva el rearme» superado por E24-05; el «límite de ~65 ms» es de la ruta manual `r5` (E25-17).

## Decisiones técnicas vigentes

- **REA primero**, Ghidra histórico (`silent-liro.gpr`, readOnly) como respaldo; una consulta vacía de REA no prueba ausencia. Una sola sesión `session_daemon.py` + `q.py`; verificar lo decisivo contra bytes ([STATE § Política](../docs/STATE.md)).
- Ningún acceso físico, flasheo ni escritura en la cámara sin autorización expresa para ese caso concreto. Backup NVRAM y fila T0NN antes de cualquier prueba.
- Commit convencional por fase con PENDIENTES en el mismo commit; push a `origin/main` tras cada fase; nunca firmware, binarios de Sony ni datos personales.

## Pendientes activos prioritarios (autoridad: PENDIENTES; triaje del 07-11-2026 y R69: quedan 13)

| ID | Estado | Qué falta |
|---|---|---|
| AUD-FID-MATRIZ | **CORREGIDA 10-12-2026** ([informe](../reports/correccion-matriz-fidelidad-20261210.md)) | Cierre: las dos órdenes de solo lectura (fila 14 → `pedido` §1; fila 19 → §8) ejecutadas en la cámara |
| E26-R74-FISICO | ABIERTO (R74: causa física; sonda, flex CN4900, batería, obturador) | Leer por SWD si llega el pulso de P4C al BIONZ; después continuidad o analizador lógico (referencia `B − t0`, E26-R75-T0) |
| E25-11 | ABIERTO (consolidado) | Llevar al firmware la corrección ShutMode 0 + `r5` que hoy aplica la app; velocidades > 1/300 y < 1/15; validación en cámara |
| E26-R49-SONDA | ABIERTO (físico) | Retirar los hilos de R4911/R4912 (antes, la lectura de E26-R66-RESET) |
| USB-CARGA-1/3 | ABIERTO (23-11-2026) | Con `USB_CHG_IC_SET` bien aplicada: 10 min 48 → 50 % (≈ +0,18 %/min; `normal` ≈ −0,5 %/min). Orden de solo lectura nueva en `pedido-datos` §8. [usb-carga-encendida](../docs/capture/usb-carga-encendida.md) |
| OG-1…OG-7 | EN CURSO | Open gate en vídeo 6000×4000 descartado (sensor 14,98 Hz); vía de firmware 1440×960 en estático (build `og` 3.96 `eb0c0481…` auditada 29/29); solo falta validación física (OG-8) |

## Bloqueos y límites de evidencia

- Sin sembrar funciones Thumb a mano, REA no cubre `0x437…`/`0x438…`: usar Ghidra histórico para verificar bytes.
- Valores en ejecución (rectángulos `[EXL]`, Backup `0x3000b`, `params[+9]`, activación de RecordImage) no salen del binario.
- `nflasha0`, INFO6 (die0/plane1/block2) y el arranque de Darwin no están en ningún respaldo.
- Los `.bin` de `analysis/camera-dumps/` no se versionan (`.gitignore:23`): la prueba que los necesita se omite, y una cifra sin su volcado es solo el registro del informe.
- Censo, número de pruebas y sesiones miden documentación y verificadores, no funcionamiento en cámara.

## Protocolo de sesión

**Al empezar:** `AGENTS.md`/`CLAUDE.md` → este archivo → pendientes relevantes en [PENDIENTES](../docs/PENDIENTES.md) → solo los informes necesarios (`scripts/knowledge/search.py`, [INDEX](../docs/INDEX.md)).
**Durante:** `knowledge-navigation`; `contradiction-audit` antes de reutilizar un hallazgo; marcar `VERIFICADO` / `INFERENCIA` / `NO_VERIFICADO`; toda ruta citada tiene que existir.
**Al terminar (en este orden):** informe (+ prueba/evidencia) → fila de PENDIENTES → [STATE](../docs/STATE.md) si cambió una conclusión → este archivo solo si cambió el contexto mínimo (≤ ~150 líneas; **sin bloques por sesión**) → una entrada en [PROGRESS](PROGRESS.md) → `python scripts/knowledge/build_subsystem_index.py` y `knowledge-maintenance` → commit y push.
El README solo cambia si cambia el estado global (tabla «Estado técnico actual» o «Último cierre»).

## Responsabilidades documentales

[README](../README.md) portada pública · **este archivo** contexto mínimo · [STATE](../docs/STATE.md) conclusiones y límites vigentes · [PENDIENTES](../docs/PENDIENTES.md) tareas (única fuente) · [PROGRESS](PROGRESS.md) historial cronológico · [INDEX](../docs/INDEX.md) informes por subsistema · `docs/capture/` informes · `analysis/` evidencia · `tests/` verificadores · [subproyecto](../projects/electronic-shutter/README.md)
