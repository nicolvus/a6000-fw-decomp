# E26-R90 — Auditoría de siete repositorios externos (arnés, CFW, módulos y revelado)

**Fecha:** 28-11-2026. **Estado:** CERRADO (offline). **Cámara:** no usada; ninguna escritura en RAM, MMIO, NVRAM ni firmware.
**Fuentes:** clones de `RafalB82/sony-a6000-re`, `voxivoid/a6000-qemu`, `Oein/a5000-cfw`, `Kagander/a6k-emulator`,
`ivica00/bionz-x-research`, `NCWU2017/sony-a6000-film-studio` y `bonyback1/sony-pmca-ricoh-mod`, en los commits de la
tabla §1. Los clones viven en `references/external/` (ignorados por Git); se recrean con
`scripts/agent/pull_external_repos.sh`. Índice: [`references/external/README.md`](../../references/external/README.md).

## 1. Resumen ejecutivo

| Repo | Commit | Licencia | Qué aporta realmente | Veredicto |
|---|---|---|---|---|
| RafalB82/sony-a6000-re | `c5b3687` (25-11-2026) | MIT | 83 funciones DFE/REGULUS con mapa de bloques, manual de servicio sintetizado, validación externa de obturador/EFCS/TPZL/SWD | **Aprovechable**: el DFE es nuevo para nosotros (G32 lo dejó sin analizar); el resto es síntesis de nuestros informes |
| voxivoid/a6000-qemu | `62cf3bc` (27-11-2026) | GPL-2.0 | Emulador completo A6000, mapa ISP con gamma/matriz **verificados en hardware**, `gammamod`/`look.sh`, relabel de menú | **Alto valor para revelado**: confirma la SRAM `+0x15300` que G92 tenía como inferida; no copiar código al repo MIT |
| Kagander/a6k-emulator | `28455f9` (29-11-2026) | GPL-2.0 | Emulador A6000 con captura real (DFE/JPEG/PPU/PRE/ZMA/SA), reproducción, audio, dial y port web | **Alto valor para el arnés**: compila en Linux, provisiona con nuestro volcado y llega a stage 2 + UI + captura JPEG 6000×4000 |
| ivica00/bionz-x-research | `0e71269` (29-11-2026) | MIT | `emulators/a6000` con QEMU 11.1.3 y **NAND sintética sin cámara**, catálogo ISP, LUT converter, film sims, corpus `avcam-map` A6400 y 2947 tests | **Alto valor**: compila, arranca 3.21 sin volcado hasta pantalla de disparo + MENÚ; 2947 tests con un solo error (`tkinter` ausente) |
| Oein/a5000-cfw | `3154442` (22-11-2026) | sin licencia | Inyección ptrace de un `.so` en `im.elf`, RE de display/SDCom/WBI/recuperación, CFW A5000 | **Alto valor estratégico, solo ideas**: host y emulador QEMU 10.1 compilados; `__libc_dlopen_mode` coincide exactamente con nuestra libc; no se puede copiar |
| NCWU2017/sony-a6000-film-studio | `8f31965` (19-09-2026) | PolyForm NC | Pipeline de una app PMCA de 15 looks (10 Fuji + 5 Ricoh) con 4 intensidades | **Referencia, no código**: build local reproducible (FIT=0, BUILD=0, 684 firmadas), pero NC y sin fuente de la app |
| bonyback1/sony-pmca-ricoh-mod | `f3b6645` (28-11-2026) | Apache-2.0 | App PMCA que usa `CameraEx` (gamma 1024, matriz 3×3, WB LB/CC) con 5 looks Ricoh | **Aprovechable con cuidado**: la API existe en la 3.21; reemplaza la app de Sony y el APK es derivado |

**Conclusión de conjunto:** ningún repo cambia la vía del obturador ni la recuperación. Los cuatro hallazgos que sí
mueven algo son: (a) el gamma/matriz ISP del A6000 está verificado en hardware por voxivoid; (b) la API PMCA `CameraEx`
de la 3.21 permite gamma/matriz/WB desde una app, sin tocar firmware; (c) la inyección ptrace en `im.elf` es portable
al A6000 porque `__libc_dlopen_mode` está en el mismo offset; y (d) hay dos emuladores completos que pueden validar
CFW/WBI sin cámara. El DFE de RafalB82 es el único análisis nuevo de un bloque que teníamos pendiente.

**Estado tras la verificación propia (§8):** el DFE y el par gamma/matriz ISP quedan **cerrados en estático** en
nuestro firmware 3.21 (`tests/test_e26_r90_dfe.py`, `tests/test_e26_r90_isp_ext.py`). El arnés bionz ya arranca,
abre MENÚ y **reproduce una foto**; queda validar un CFW/WBI concreto y la coherencia de `/usr`. Siguen abiertos la
prueba física del ISP (requiere autorización), la app `CameraEx` y la inyección RAM en `im.elf`.

## 2. Método y evidencia

- Clonado superficial (`--depth 50`) y auditoría estática de código, docs, tests, licencias y binarios versionados.
- `python3 -m compileall` sobre todos los `.py` (sin errores en los siete repos).
- Tests ejecutados donde no requieren cámara: bionz (suite completa), ricoh (testbench), structural tests.
- Build real del motor de a6k en Linux: QEMU 10.1.0, `EXIT=0`.
- Provisión real de una NAND emulada con nuestro volcado `analysis/camera-dumps/nand-20261020/dev_nflasha.bin`:
  `EXIT=0`, `state/a6000.nand` de 514 MB.
- Arranque real del motor a6k: stage 1 y stage 2 alcanzados (detalle §3.3).
- Inspección de APK con `zipfile`/`pyaxmlparser`, firma V1 y SHA-256.
- Comparación de la libc del A6000 3.21 con la del A5000 1.10 y de las cadenas `CameraEx` del firmware.
- **Límite global:** nada se ha probado en la cámara física; las afirmaciones de terceros se marcan como externas y no
  se elevan a VERIFICADO propio. No se ha instalado ningún APK ni se ha escrito en la cámara.

## 3. Repositorio por repositorio

### 3.1 `RafalB82/sony-a6000-re` — notas A6000, DFE y manual

- **Identidad:** MIT, 61 archivos, 12 estrellas, último commit `c5b3687` (25-11-2026). Documentación bilingüe EN/PL.
- **Contenido:** docs 01–16 y 99; `data/dfe-names.txt`; `tools/backup.py`; `tools/apply-dfe-names.py`;
  `references/sources.yaml` con grado de credibilidad por fuente.
- **Auditoría:**
  - Docs 11–15 son una **síntesis de nuestros propios informes** (E26-R40/R46–R49, E25, R54–R57, R82–R87), con
    etiquetas y direcciones. No aportan datos primarios nuevos de obturador/EFCS/TPZL/SWD; sirven como validación
    externa y texto de introducción.
  - Docs 05 y 16 **sí añaden** algo que teníamos pendiente: el DFE `CXD90027GF` como MCU ARM real, 83 procedimientos,
    mapa de bloques (ZPD `0x01010000`, SSG `0x01080020`, DFECAM0–5, DFELINK `0x010F0000`), buffer de log en
    `0x0102D000` y el nombre interno `Regulus` (`Hello Regulus: apl_zpd_af_det`). Nuestro G32 decía expresamente que
    el front-end REGULUS «no se ha analizado»; esto abre esa vía.
  - `tools/backup.py` funciona con el paquete `pmca` de `references/pmca`: leer un `Backup.bin` de la 3.21 devuelve
    `BK4`, 403 subsistemas, 17 167 propiedades (16 102 presentes), `dataOffset=0x19ce0`, checksum verificado.
  - El `dfe.bin` citado tiene SHA-256 `fc4e314d…9fcd` y 65 536 B, idéntico al nuestro.
- **Valor:** importar los 83 nombres en Ghidra/REA y contrastar el mapa de bloques con nuestro `dfe.bin`; usar docs
  11–15 solo como fuente secundaria. El manual de servicio está bien ordenado (hoja ↔ página PDF, bolas SWD, CN4906).
- **Límites:** el autor declara que nada se validó en hardware; las direcciones son de 3.21/3.26. No hay vía de
  recuperación nueva: E26-R42 sigue vigente en ese punto.

### 3.2 `voxivoid/a6000-qemu` — emulador y look ISP RAM-only

- **Identidad:** GPL-2.0, 197 archivos, 3 estrellas, commit `62cf3bc` (27-11-2026).
- **Contenido:** máquina QEMU 10.1 `sony-a6000` (arranque en dos etapas desde NAND propia), USB virtual con
  `pmca-socket`, NFC, Wi-Fi AR6003, HDMI, SD, `camui.py`; docs `A6000_ISP_REGISTER_MAP.md`,
  `A6000_LOOK_MOD_ISP.md`, `A6000_MENU_INSERT.md`, `A6000_PICTURE_PROFILE_ISP_PLAN.md`; `mods/look/` con
  `gammamod`, `make_hwgamma.py`, `make_hwmatrix.py`, `look.sh`, `menu_relabel.py`.
- **Auditoría técnica (lo importante):**
  - **Gamma del ISP = SRAM `0xF3215300`, 96 × u32**, verificada en una A6000 real con 3.21: escribirla invierte la
    vista en vivo y el JPEG; el escritor de `av-cam` es `0x43b67414` (PA `0x83b67414`) y se puede congelar con
    `70 47` (`bx lr`). El proyecto la localizó por ingeniería inversa y la validó en hardware.
  - **Matriz 3×3 = `0xF321550C..0x1552C`**, s16 Q10, filas que suman 1024; escritor `0x43b675e0`. Verificada
    intercambiando R↔B en vivo.
  - Las tablas DDR (`0..1024` u16, curva de Creative Style de 97 palabras) son **copias inertes**: no cambian la
    imagen. Nuestro G92/G98 ya trataba la rejilla de 96 nodos como la curva que va al hardware, pero con estado
    «inferido»; este repo la confirma en hardware.
  - `look.sh apply` escribe la tabla y congela el escritor; `revert` lo restaura. `menu_relabel.py` reetiqueta la fila
    12 («Sepia») de Creative Style a «PP1» en `viewUnified2.so` (`0x4bc938`, hijo `0x4bc640`, label `0x4bc82c`).
  - `A6000_PICTURE_PROFILE_ISP_PLAN.md` mapea PP1–PP10 (gamma, matrix, 3D LUT, black/knee/detail) a los recursos del
    ISP; es el mejor resumen externo de qué se puede expresar y qué no.
- **Valor:** alto para el carril de revelado. Permite (1) contrastar G92/G98/G114 con una verificación real, (2) probar
  curvas gamma/matriz sin CFW si se autoriza una escritura RAM/ISP, y (3) reutilizar el mapa de registros y el plan PP.
- **Límites:** GPL-2.0 (no se copia al repo MIT); direcciones exclusivas de 3.21; escribir `0xF3215300`/`0xF321550C`
  exige autorización expresa y batería extraíble; el repo no trae firmware ni NAND y su build no se ha repetido aquí
  (la máquina de a6k, derivada, sí se compiló).

### 3.3 `Kagander/a6k-emulator` — emulador A6000 con captura real

- **Identidad:** GPL-2.0, 11 937 archivos, 2 estrellas, commit `28455f9` (29-11-2026). Es un fork muy modificado de
  `voxivoid/a6000-qemu` (`3a039c5`) con QEMU 10.1.0 y subproyectos vendorizados; app SwiftUI para macOS y port web
  Python `WebOnly/`.
- **Contenido:** `sony_a6000.c` (3 415 líneas), modelos `cxd90014_dfe.c`, `cxd90014_jpeg.c`, `cxd90014_ppu.c`,
  `cxd90014_pre.c`, `cxd90014_zma.c`, `cxd90014_sa.c`; captura completa (handshake CAIF, JPEG con Exif, ARW,
  ráfaga, panorama, reproducción, audio, dial); `AGENTS.md` con direcciones y causas de los cuelgues; `WebOnly/`.
- **Auditoría real (Linux):**
  - Configuración y build del motor: `../configure --target-list=arm-softmmu --enable-sdl --enable-slirp
    --disable-gtk --disable-docs` + `ninja qemu-system-arm` → **`EXIT=0`**, binario enlazado.
  - Provisión con nuestro volcado: `A6K_FW=/tmp/opencode/a6k-fw ./provision.sh .../dev_nflasha.bin
    state/a6000.nand` → **`EXIT=0`**, `state/a6000.nand` de 514 MB.
  - Primer arranque: el `a6kcopy` que compilé con `clang` incluía `vmov.i8 q4, #0x5c` (NEON) y el Cortex-A5 emulado
    levantó **illegal instruction en `0x10978`**. No es un fallo del repo: su receta usa `arm-none-eabi-gcc`; con
    clang hay que añadir **`-mfpu=none`**. Recompilado así, el arranque pasó de stage 1 a **stage 2**
    (`kernel 3478912 B, initrd 4079616 B from NAND`, `wbimem`, `sub-micro`, RTC), y a la **UI de primer arranque**
    ([PNG](../../reports/evidence/e26-r90-repos-externos/a6k-ui.png)).
  - **Captura real (28-11-2026):** con `lens=ekit` y una SD de 4 GB, tras completar área/fecha/hora y crear la base
    de datos de imagen, un disparador (`s` + `spc`) produjo `DCIM/10061128/DSC03046.JPG`, **6000×4000, 819 200 B**,
    Exif `SONY`/`ILCE-6000`/`ILCE-6000 v3.21`; el log muestra el pipeline ZIMA/SA (`JPEG 1616x1080`, `160x120`,
    `125 strips`). La escena es la carta de barras del emulador (no hay sensor), pero el JPEG y el Exif los produce
    el firmware. Evidencia: [`a6k-capture.txt`](../../reports/evidence/e26-r90-repos-externos/a6k-capture.txt),
    [`a6k-capture.jpg`](../../reports/evidence/e26-r90-repos-externos/a6k-capture.jpg),
    [`a6k-shooting.png`](../../reports/evidence/e26-r90-repos-externos/a6k-shooting.png).
  - El motor es Linux-portable; la app SwiftUI no. `WebOnly/build_pyz.py` construye `a6k-web.pyz` (**BUILD=0**) y el
    ejecutable responde `--help`; el propio README avisa de que el port Linux no está probado en uso real.
- **Valor:** el emulador de A6000 con el pipeline de captura más completo que existe. Sus documentos
  `RE_STILL_CAPTURE.md`, `RE_SENSOR_ISP.md`, `RE_COLD_BOOT_MODE.md` y `AGENTS.md` explican el handshake CAIF, el
  mensaje mínimo, el pool de mensajes, el DFE, la captura y la reproducción con direcciones de 3.21. Es la mejor
  referencia para un arnés de sistema completo que valide CFW/WBI/particiones, no solo `im.elf`.
- **Límites:** GPL-2.0; app macOS; la captura necesita una NAND propia y `lens=ekit` o los ajustes de menú
  equivalentes; los modelos tienen pocos `SPDX` por archivo (licencia global GPL, pero conviene revisarlo antes de
  reutilizar código).

### 3.4 `ivica00/bionz-x-research` — emuladores, ISP y mods BIONZ X

- **Identidad:** MIT, 3 039 archivos, 137 estrellas, commit `0e71269` (29-11-2026). Proyecto grande y mantenido.
- **Contenido:** mods para A6400/A6100/ZV-E10 (MenuTouchFull, SilentShutterUnlock, Arrivederci, Open Gate, film sims);
  `emulators/qemu-a6400`, `qemu-a6700` y **`emulators/a6000`** (QEMU 11.1.3, `sony-a6000`); `apps/lut-converter` e
  `isp-studio`; `docs/ISP_TRANSFORM_CATALOG.md`; `docs/a6000/` (copia de voxivoid `62cf3bc`); tests y CI.
- **Auditoría real:**
  - Suite completa: **2 947 tests en 85,2 s, 357 skipped, 1 error**. El único error es
    `ImportError: libtk8.6.so` al importar `tkinter` en `test_camera_gui_window`; no es un fallo del código.
  - Tests estructurales y nuevos del corpus av-cam: **81/81 OK** (`test_repository_layout`,
    `test_target_profiles`, `test_research_status_sync`, `test_avcam_xbuild`, `test_avcam_services`).
  - **Prueba de extremo a extremo (28-11-2026):** `emulators/a6000/setup-qemu.sh` preparó QEMU 11.1.3 y
    `ninja qemu-system-arm qemu-img` terminó con **`BUILD=0`**; `tools/mknand_synth.py` construyó una NAND
    **sin volcado** (`state/synth.bin`, 443 MB), `provision.sh` la escribió (`state/a6000.nand`, 514 MB) y `run.sh`
    llegó a **stage 2 + pantalla de disparo** (P, NO CARD, 24M FINE) y abrió el **MENÚ** con `sendkey m`.
    Evidencia: [`bionz-boot.txt`](../../reports/evidence/e26-r90-repos-externos/bionz-boot.txt),
    [`bionz-shot1.png`](../../reports/evidence/e26-r90-repos-externos/bionz-shot1.png),
    [`bionz-menu.png`](../../reports/evidence/e26-r90-repos-externos/bionz-menu.png).
  - `emulators/a6000` incluye `tools/mknand_synth.py`: construye una NAND lógica **sin volcado de cámara**, solo con
    el actualizador 3.21, y `still-capture=on` simula la foto. Es la vía más reproducible para arrancar 3.21 sin
    depender de una NAND personal.
  - **Reproducción de foto (28-11-2026, MEDIDO):** con `run-still.sh` (`still-capture=on,lens=ekit`), nuestro
    `a6000-real.nand` y una SD con `DSC00001.JPG` (6000×4000), `sendkey p 500` abrió la reproducción: el log registra
    `cxd90014-zima0: JPEG decode 6000x4000 1/2` y la pantalla correlaciona 0,923 con el JPEG (brillo medio 8,87→100,93;
    OCR de fecha `29-11-2026`). Evidencia: [`bionz-playback.txt`](../../reports/evidence/e26-r90-repos-externos/bionz-playback.txt),
    [`bionz-play.png`](../../reports/evidence/e26-r90-repos-externos/bionz-play.png). No se probó CFW/WBI ni coherencia
    de `/usr`; el cierre de `E26-R90-EMU-FULL` queda parcial.
  - `apps/lut-converter/tests`: **18/18 OK**; el conversor es el oráculo numérico del catálogo ISP y del fitting de LUT.
  - `docs/a6000/` es una copia de voxivoid (mismo contenido, cabecera de procedencia); el valor A6000 directo está en
    voxivoid. El valor propio de bionz es el catálogo ISP genérico, el conversor LUT y los mods de CXD90045.
  - **Corpus `avcam-map` (nuevo en HEAD, A6400):** `docs/AVCAM_RESEARCH_MAP.md` y `docs/avcam-map/` indexan
    `av-cam.bin` del ILCE-6400 (`90d515cf…`, 58 144 funciones, 285 comandos, 748 tags, 1 220 páginas MMIO) con 10
    dominios (ORIL/RTOS, UIPC/comandos, DMM/DMA, secuenciador, sensor, ISP, códecs, display, periféricos, residuo).
    `tools/research/avcam_xbuild.py` traduce direcciones entre la build indexada y la de la cámara física
    (`88,4 %` de funciones, 285/285 handlers validados) y `avcam_services.py` reconstruye 137 tareas, 94 IRQ y 12
    alarmas. **No son direcciones de A6000**; sirve el método (tabla de comandos, thunks de servicio, roots de
    tareas/IRQ, traducción entre builds) para contrastar nuestro `av-cam` 3.21 cuando se aborde el arnés completo.
- **Valor:** alto. `emulators/a6000` + `mknand_synth.py` permite un arnés completo sin volcado; `apps/lut-converter`
  y `docs/ISP_TRANSFORM_CATALOG.md` son la mejor referencia para ajustar matrices/gammas y entender el orden
  EC/FC gamma → matriz → LUT 5×9×9 → encoder. Los mods de CXD90045 no se trasladan a A6000, pero su metodología
  (Mod Loader v2, verificación Unicorn, receipts) sí.
- **Límites:** la parte A6000 es derivada de voxivoid; los archivos QEMU derivados son GPL-2.0 aunque el repo sea MIT.
  No se probó `still-capture=on`; el arranque y el menú sí.

### 3.5 `Oein/a5000-cfw` — CFW A5000, inyección en `im.elf` y RE de plataforma

- **Identidad:** **sin archivo de licencia** (API GitHub `null`), 1 125 archivos, 4 estrellas, commit `3154442`
  (22-11-2026). Monorepo: `packages/emulator`, `custom-binary-app`, `custom-firmware`, `mobile-remote`, `docs/RE`.
- **Contenido:** sustitución de la UI de la A5000 por una app nativa inyectada en `im.elf` (route-b); emulador
  `sony-a5000`; RE por categorías (display, imaging, camera, settings, input, menu, sdcom, backup, boot,
  persistence, memory, playback, network, shooting, focus, movie, connectivity, scene, flash, sensor, system).
- **Hallazgos transferibles:**
  - `a5kinject.c` hace `ptrace(ATTACH)` → `__libc_dlopen_mode(so, RTLD_NOW)` en `libc_base + offset` → ejecuta el
    constructor del `.so` dentro de `im.elf`. Para la A5000 1.10 el offset es `0xc37cc` (Thumb; símbolo `0xc37cd`).
  - **En nuestra A6000 3.21 el símbolo `__libc_dlopen_mode@@GLIBC_PRIVATE` está en `0xc37cd`**, exactamente el mismo;
    `im.elf` es dinámico, importa `dlopen@GLIBC_2.4` y enlaza `libdl.so.2`. La técnica es, por tanto, portable en
    principio; no se ha ejecutado en la cámara.
  - `dmode` + `/setting/env.txt` permite autostart por `LD_PRELOAD` en cold boot sin tocar `/usr`; el propio repo
    avisa de que en warm resume no se ejecuta `init` y de que el ptrace puede matar el `event0` de `im.elf`.
  - `/dev/stream` es la mapping **non-cached write-buffered** de Sony (frente a `/dev/mem` strongly-ordered); su
    receta `BMP_CreateFromPhys`/`GRM_bitmapWriteLockBits` es útil para presentar OSD rápido en la cámara real.
  - WBI: el snapshot de fábrica incluye páginas de `im.elf`/`/usr`; modificar `/usr` y reanudar mezcla memoria vieja
    con ficheros nuevos. Es la misma clase de problema que tenemos con WBI+Silent; su solución es route-b (RAM-only)
    o generar un WBI propio.
  - Mapa de recuperación: `nflasha1` (updater core) y `nflasha2` (`/setting`) son la lifeline; el flag
    `/setting/updater/mode` permite entrar al updater sin tocar el firmware principal. Coincide con E24/E26.
  - **Build y prueba real (28-11-2026):** `packages/custom-binary-app/build.sh host` compiló `libuicore`,
    `a5kui_host` y `a5kctl` (**`EXIT=0`**); el simulador headless `a5kui_host --seconds 3` renderizó 10 fotogramas
    y salió con código 0, mostrando la pantalla de disparo (P, 1/640, F1.8, ISO AUTO).
    Evidencia: [`a5000-host.txt`](../../reports/evidence/e26-r90-repos-externos/a5000-host.txt),
    [`a5000-host.png`](../../reports/evidence/e26-r90-repos-externos/a5000-host.png).
  - **Emulador completo (28-11-2026):** `packages/emulator/setup-qemu.sh` preparó QEMU 10.1 (`SETUP=0`) y
    `ninja qemu-system-arm` terminó con **`BUILD=0`**; `qemu-system-arm -M help` registra
    `sony-a5000 (CXD90014, Cortex-A5 MPCore)`. No se arrancó porque faltan `Update_ILCE5000V110.exe` y una NAND
    de A5000 propia. Evidencia: [`a5000-emulator.txt`](../../reports/evidence/e26-r90-repos-externos/a5000-emulator.txt).
- **Valor:** alto como **ideas** para evitar `/usr`/WBI y para inyectar módulos en `im.elf`; el offset de libc es una
  coincidencia muy fuerte. También aporta el mapa de display/SDCom/menú de una plataforma hermana.
- **Límites:** sin licencia → **no se puede copiar ni reutilizar código**; direcciones de A5000 1.10; su propio
  `STATUS.md` reporta que el ptrace rompe la entrada `event0` y que el menú de 7.º tab no es inyectable RAM-only;
  nada probado en A6000. El emulador completo A5000 **se compiló** (QEMU 10.1, `sony-a5000` registrada) pero no se
  arrancó: exige firmware/NAND de A5000 que no tenemos; la prueba disponible es el simulador de UI.

### 3.6 `bonyback1/sony-pmca-ricoh-mod` — app PMCA con `CameraEx`

- **Identidad:** Apache-2.0, 72 archivos, 4 estrellas, commit `f3b6645` (28-11-2026). APK v2.2.0 publicado.
- **Contenido:** parche de `PictureEffectPlus` de Sony con smali; 5 looks Ricoh (Positive, Negative, High Contrast
  B&W, Moriyama, Steve McCurry); `src/smali/RicohHook.smali` (2 639 líneas); `tools/color_bench` con simulador ISP y
  optimizador SLSQP; testbench por tiers; firmas V1.
- **Auditoría real:**
  - APK v2.2.0: paquete **`com.sony.imaging.app.pictureeffectplus`** (el de Sony), versión 1.31, `minSdk 10`, firma V1
    válida, 683 entradas, SHA-256 `2e5f1838c320f25831e0301eef6e527178da04211a7468d919938aee51ae45ec`.
  - Testbench: tiers 1–3 **PASS**; tier 4 (packaging/firma) **5/5 PASS**; **tier 5 (bytecode del APK parcheado)
    `9/9 PASS`** con `apktool 2.12.1` + JRE 21. Evidencia:
    [`ricoh-tier4.txt`](../../reports/evidence/e26-r90-repos-externos/ricoh-tier4.txt),
    [`ricoh-tier5.txt`](../../reports/evidence/e26-r90-repos-externos/ricoh-tier5.txt).
  - La API que usa está **presente en la 3.21 del A6000**: `sony.cameraex.odex` y `libcameraex_jni.so` contienen
    `createGammaTable`, `setExtendedGammaTable`, `setRGBMatrix`, `setPictureEffectGammaForceOff`,
    `setLightBalanceForWhiteBalance`, `setColorCompensationForWhiteBalance`.
- **Valor:** demuestra una vía **oficial de app** (no CFW) para gamma 1024, matriz 3×3 y WB LB/CC con vista en vivo;
  el optimizador de color es reutilizable como método. Es la alternativa más segura mientras WBI/Silent no convive.
- **Límites:** el APK **reemplaza la app de Sony** (mismo paquete), no convive con ella; no hay rollback salvo el APK
  base; el APK contiene material derivado de Sony y la licencia Apache cubre solo las aportaciones originales; no se
  ha instalado en nuestra cámara. `film-studio` usa un paquete distinto precisamente para evitar esto.

### 3.7 `NCWU2017/sony-a6000-film-studio` — pipeline de 15 looks PMCA

- **Identidad:** PolyForm Noncommercial 1.0.0, 30 archivos, 4 estrellas, commit `8f31965` (19-09-2026). Fork de
  `ukiki0718-netizen/sony-a5100-film-studio`, orientado a A6000.
- **Contenido:** `tools/build_apk.py`, `fit_luts.py`, `film_profiles.py`, `filter_strength.py`, `movie_menu.py`,
  `sign_apk.py`, `check_*`; 10 looks Fuji + 5 Ricoh, 4 intensidades (30/50/70/100), menús still/movie; APK 0.2.0-alpha.
- **Auditoría real:**
  - `compileall` sin errores.
  - APK descargado del release upstream: SHA-256 `88632d18…ad2a`, **coincide** con `docs/VALIDATION.md`; 684
    entradas firmadas; paquete **`com.yuki.imaging.app.pictureeffectplus`**, versión `0.2a`, `minSdk 10`, firma V1.
  - **Build local completo (28-11-2026):** con el APK base Ricoh v1.1.4 (SHA-256 `80cb4a54…`, coincide), el paquete
    público de LUTs Fuji `gfx-eterna-55-3d-lut-v110` y `apktool 2.12.1` + JRE 21:
    `fit_luts.py` (**FIT=0**, 10 looks, MAE 0,063–0,125), `build_apk.py` (**BUILD=0**, 684 entradas firmadas) y
    `check_strength.py`/`check_build.py` (**0**). El APK local `com.yuki…`/`0.2a` tiene SHA-256 `bcbbbb8c…`;
    `apktool d` confirma **15 perfiles × 4 intensidades** y los 15 IDs (10 Fuji + 5 Ricoh).
    Evidencia: [`filmstudio-build.txt`](../../reports/evidence/e26-r90-repos-externos/filmstudio-build.txt),
    [`filmstudio-static.txt`](../../reports/evidence/e26-r90-repos-externos/filmstudio-static.txt).
- **Valor:** referencia de recetas, menús, intensidades y validación; demuestra que una app PMCA puede cambiar el look
  en un A6000 en tiempo real. Los 15 looks y las 4 intensidades son una base de comparación para nuestro carril Film.
- **Límites:** licencia **no comercial** y material Sony/Fuji con derechos separados: no se puede incorporar al repo
  ni distribuir; no incluye la app fuente; la validación detallada de medios es de A5100 1.10, no de A6000; el propio
  `VALIDATION.md` da errores medios 0,06–0,13 y p95 hasta 0,32 (no es una calibración Sony). El APK local no se
  instaló en la cámara.

## 4. Qué adoptar y en qué orden

| Prioridad | Acción | Por qué | Criterio de cierre |
|---|---|---|---|
| P0 | **Arnés de sistema completo** con `bionz/emulators/a6000` (NAND sintética) o el motor de `a6k` | Permite validar CFW, WBI, `/usr` y particiones sin cámara; a6k ya llegó a stage 2 y capturó con nuestro volcado | Arranca 3.21, llega a pantalla de disparo, abre MENU y reproduce una foto; con un CFW, arranca y deja `/usr` coherente |
| P1 | **Prototipo de app PMCA con `CameraEx`** (`createGammaTable` + `setExtendedGammaTable` + `setRGBMatrix` + WB) | Vía oficial, reversible y sin WBI; la API está en la 3.21 y ya hay dos apps que la usan | App mínima aplica un look, se ve en vivo y lo restaura al salir; o decisión de descartar |
| P1 | **Inyección RAM en `im.elf`** con `ptrace` + `dlopen` (`0xc37cc`) | Evita tocar `/usr` y el conflicto con WBI; el offset coincide con A5000 | Un `.so` inocuo carga en `im.elf`, la UI sigue viva y `event0` responde; o decisión de descartar |
| P1 | **DFE/REGULUS**: importar los 83 nombres y verificar el mapa de bloques — **CERRADO en estático (28-11-2026)** | G32-B llevaba tiempo bloqueado por no analizar el front-end; RafalB82 da el punto de partida | 83/83 nombres aplicados en Ghidra (`0e71269`), mapa ZPD/SSG/DFECAM/DFELINK y búfer `0x0102D000` contrastados con bytes; copia embebida idéntica; `test_e26_r90_dfe.py` |
| P2 | **Gamma/matriz ISP**: confirmar `0xF3215300`/`0xF321550C` con REA y, solo con autorización, una lectura o un look RAM — **CERRADO en estático (28-11-2026)** | Confirma G92/G98/G114 y da una vía directa de prueba de curvas | Destino `+0x15300` (0x180 B), matriz `+0x1550c…+0x1552c`, escritores y 7/2/4 llamadores verificados en `av-cam` 3.21; `test_e26_r90_isp_ext.py`. Prueba física solo con autorización |
| P2 | **LUT/fitting**: comparar `bionz/apps/lut-converter` y `ricoh/color_bench` con `scripts/lut` | Métodos de ajuste matriz+curva y métricas ΔE2000; pueden mejorar G114 | Un `.cube` de prueba ajustado con el método externo da ΔE igual o mejor que el actual |
| P3 | **Recetas Film Studio/Ricoh** | Base de comparación de 15 looks y 4 intensidades | Solo referencia; no se incorpora código ni APK |

## 4 bis. Pruebas ejecutadas (28-11-2026)

| Prueba | Resultado |
|---|---|
| `compileall` de los siete repos | Sin errores de sintaxis |
| bionz: suite completa | **2 947 tests, 85,2 s, 1 error** (`libtk8.6.so`), 357 skipped |
| bionz: contratos de estructura + avcam | **81/81 OK** (`test_repository_layout`, `test_target_profiles`, `test_research_status_sync`, `test_avcam_xbuild`, `test_avcam_services`) |
| bionz: `apps/lut-converter` | **18/18 tests OK** |
| bionz: QEMU 11.1.3 + `emulators/a6000` | `SETUP=0`, `BUILD=0`; NAND sintética 443 MB; provisión 514 MB; **pantalla de disparo + MENÚ** |
| bionz: reproducción | `run-still.sh` + `a6000-real.nand` + SD con `DSC00001.JPG`: `sendkey p` abre la foto; `JPEG decode 6000x4000`; correlación 0,923 |
| a6k: QEMU 10.1 + provisión | `EXIT=0`; NAND 514 MB |
| a6k: arranque y captura | stage 2 + UI + **DSC03046.JPG 6000×4000, 819 200 B, Exif ILCE-6000** |
| a6k: port web | `WebOnly/build_pyz.py` **BUILD=0**, `a6k-web.pyz --help` OK |
| a5000-cfw: host | `build.sh host` **EXIT=0**; `a5kui_host` 10 fotogramas y OSD de disparo |
| a5000-cfw: emulador | `setup-qemu.sh` **SETUP=0**; QEMU 10.1 `BUILD=0`; `-M help` registra `sony-a5000` |
| Film Studio | `fit_luts` **FIT=0** (10 looks); `build_apk` **BUILD=0** (684 firmadas); `check_*` **0**; 15 perfiles × 4 intensidades |
| Ricoh: testbench | tiers 1–3 PASS; tier 4 **5/5**; tier 5 **9/9** |
| APK | Ricoh `2e5f18…` (`com.sony…`), Film Studio `88632d…` (`com.yuki…`), ambos V1/minSdk 10 |
| `RafalB82/backup.py` | `BK4`, 403 subsistemas, 17 167 propiedades, checksum verificado |

## 5. Contradicciones y correcciones

- **E26-R42** decía que `RafalB82/sony-a6000-re` no aportaba nada nuevo sobre arranque/recuperación. Sigue siendo
  cierto **para recuperación**, pero ya no para todo el repo: sus docs 05/16 y `dfe-names.txt` sí aportan el DFE.
- Nuestro **G92** marcaba la rejilla de 96 nodos (`+0x15300`) como «inferida». Voxivoid la verificó en hardware; se
  puede citar como evidencia externa, no como medida propia.
- **G98/G115** usan la curva 1D por la gamma extendida de Sony (`c68[8]` + `bd5/be1`). La app de Ricoh/Film Studio
  usa `CameraEx.setExtendedGammaTable` para el mismo espacio; son dos interfaces del mismo mecanismo, no dos motores
  distintos. La vía PMCA es más segura pero solo aplica a JPEG/vista en vivo, no a RAW.
- El `a6k` no arrancó a la primera por un detalle de **nuestro** toolchain (clang generó NEON), no por el repo. Queda
  documentado para que no se repita: usar `arm-none-eabi-gcc` o `clang -mfpu=none`.

## 6. Límites de esta auditoría

- No se ha usado la cámara física ni se ha escrito RAM/MMIO/NVRAM/firmware. Las pruebas de escritura del look ISP
  quedan pendientes de autorización expresa.
- El arranque de a6k llegó a **stage 2**, a la UI de primer arranque y a la **captura real** (JPEG 6000×4000 con
  Exif); el primer arranque exige área/fecha/hora y base de datos de imagen antes de la pantalla de disparo.
- `bionz/emulators/a6000` **sí** se compiló (QEMU 11.1.3) y arrancó con NAND sintética hasta la pantalla de disparo
  y el MENÚ; no se probó `still-capture=on`.
- `a5000-cfw` **sí** se compiló y ejecutó en su simulador de UI (`a5kui_host`); el emulador completo A5000 no se
  arrancó porque exige firmware/NAND de A5000 que no tenemos.
- Ricoh tier 5 **sí** se ejecutó (9/9 PASS con `apktool 2.12.1` + JRE 21); los APK no se instalaron.
- Los APK, firmware y NAND no se versionan; los clones externos están ignorados por Git.
- Las licencias impiden copiar código de a6k/voxivoid (GPL), a5000 (sin licencia) y film-studio (NC). Este repo sigue
  siendo MIT; las herramientas externas se usan como ejecutables o se reimplementan.

## 7. Evidencia reproducible (resumen)

```text
# a6k: build y provisión
qemu/build: [2088/2088] Linking target qemu-system-arm -> EXIT=0
provision.sh ... dev_nflasha.bin state/a6000.nand -> EXIT=0, 514M
run.sh ... -> "stage 2 — kernel 3478912 B, initrd 4079616 B from NAND"
# captura
DSC03046.JPG 819200 B; 6000x4000; Exif SONY/ILCE-6000/ILCE-6000 v3.21

# bionz
python3 -m unittest discover -s tests -q
Ran 2947 tests in 85.171s
FAILED (errors=1, skipped=357)   # único error: libtk8.6.so (tkinter)
python3 -m unittest tests.test_repository_layout tests.test_target_profiles tests.test_research_status_sync -q
Ran 63 tests ... OK

# bionz emulador: build + NAND sintética + arranque
emulators/a6000/setup-qemu.sh -> SETUP=0
ninja qemu-system-arm qemu-img -> BUILD=0
tools/mknand_synth.py state/synth.bin -> 443M
./provision.sh state/synth.bin state/a6000.nand -> PROV=0, 514M
./run.sh ... -> stage 2 + shooting screen (P, NO CARD, 24M FINE) + MENÚ

# a5000-cfw host
./build.sh host -> EXIT=0
./platform/host/build/a5kui_host --seconds 3 -> 10 frames, exit 0, shooting OSD

# ricoh tier 5
apktool 2.12.1 + JRE 21
python3 tools/testbench/run_testbench.py --apk ricoh.apk --tier 5
Tier 5 ... 9/9 PASS

# ricoh
python3 tools/testbench/run_testbench.py --apk ricoh.apk --tier 4
OVERALL RESULT: PASS (5/5 checks passed)

# APK
ricoh.apk       2e5f1838...  package com.sony.imaging.app.pictureeffectplus, minSdk 10, V1
filmstudio.apk  88632d18...  package com.yuki.imaging.app.pictureeffectplus, minSdk 10, V1

# libc A6000 3.21
readelf -sW .../libc-2.11.2.so | grep __libc_dlopen_mode
2058: 000c37cd 52 FUNC GLOBAL DEFAULT 11 __libc_dlopen_mode@@GLIBC_PRIVATE

# CameraEx en la 3.21
strings .../framework/sony.cameraex.odex | grep -E 'createGammaTable|setExtendedGammaTable|setRGBMatrix'
createGammaTable
setExtendedGammaTable
setRGBMatrix

# Backup.bin (RafalB82)
backup.py info CX77500_ALLLANG.bin
revision BK4; numSubsystems 403; numProperties 17167; checksum verificado
```

## 8. Verificación propia en el firmware 3.21 (28-11-2026)

Se contrastaron en nuestros binarios las dos aportaciones externas que podían cambiar algo. Todo es estático:
sin cámara, sin `/dev/mem`, sin MMIO, sin RAM y sin firmware.

### 8.1 ISP: gamma y matriz (E26-R90-ISP-EXT)

- `av-cam.bin` del 3.21: MD5 `ef2e3003ddad7185b5398cb76287c5aa`, SHA-256
  `b60c845ccb90c0ff86b7f62f1f3f2ecda714aa20c37805959ebee2b429e56bb9`; coincide con el MD5 que voxivoid
  cita como idéntico a la cámara real.
- **Gamma:** `0x43b67414` ejecuta `add.w r0,r0,#0x15000` + `mov.w r2,#0x180` + `add.w r0,r0,#0x300` y salta a
  la copia MMIO `0x43b7f878`; destino `+0x15300`, 96 × u32. El envoltorio `0x43b6747c` tiene **exactamente 7
  llamadores** (escaneo BL Thumb-2 validado con Capstone): `0x438535a4`, `0x43853634`, `0x438536b4`,
  `0x4385493e`, `0x43854cac`, `0x43854fa8`, `0x4386b1d0`. La hoja gamma solo la llama el envoltorio
  (`0x43b67488`).
- **Matriz:** `0x43b675e0` lee tres bytes de flags y nueve `s16` y los escribe con las hojas
  `0x43b67504…0x43b675d4` en `+0x1550c…+0x1552c` (s16 Q10, un valor por u32). Llamadores:
  `0x4381d864` y `0x43b05068`. El lector `0x43b6768a` tiene cuatro llamadores (`0x4382a8be`, `0x4382a934`,
  `0x4382a9aa`, `0x43b05510`).
- **Límite:** la tabla de 96 palabras es SRAM de ejecución; no está en `av-cam.bin` (la calcula la app de
  cámara/Creative Style). La verificación confirma destino, tamaño, escritores y llamadores, no los valores de
  una escena concreta. Prueba física (lectura o look RAM-only) no ejecutada: exige autorización expresa.
- Evidencia y regresión: `reports/evidence/e26-r90-isp/`, `tests/test_e26_r90_isp_ext.py` (5 pruebas).

### 8.2 DFE/REGULUS (E26-R90-DFE)

- `dfe.bin`: 65 536 B, SHA-256 `fc4e314db24a72d584bd8795bd8f1144b003c97c390cb143d09b840b38bf9fcd`, idéntico al
  citado por RafalB82. Carga en `0x01000000`: vector 0 `18 f0 9f e5`, literal `0x20` = `0x01005870`.
- Los **83 nombres** de `analysis/dfe/dfe-names.txt` se aplicaron en un proyecto Ghidra nuevo
  (`analysis/ghidra`, `a6000-dfe`) con `analysis/ghidra/ApplyDfeNames.java`: **83 aplicados, 1 función creada,
  0 ausentes**. Resultado en `reports/evidence/e26-r90-dfe/ghidra-names.json`.
- Mapa contrastado con literales del binario: ZPD `0x01010000`, SSG `0x01080020`, DFECAM0–5
  `0x010A0108`…`0x010CF000`, DFELINK `0x010F0000` y búfer de log `0x0102D000` (literal en `0x01005CE4`).
  Cadenas `Hello Regulus: apl_zpd_af_det`, `>>> ICache`, `>>> DCache`, `Simulation Finished`, `ZPD`,
  `DFECAM` y `DFELINK` presentes.
- La copia embebida en `av-cam.bin` en `0xA67F00` es **byte a byte idéntica** al `dfe.bin` suelto. Cuál de las
  dos carga el SoC sigue sin demostrarse (límite heredado del repo externo).
- Evidencia y regresión: `analysis/dfe/README.md`, `reports/evidence/e26-r90-dfe/`, `tests/test_e26_r90_dfe.py`
  (5 pruebas).

**Resultado:** las dos tareas E26-R90-ISP-EXT y E26-R90-DFE quedan cerradas en estático. No cambian el obturador,
la recuperación, el CFW ni la WBI; añaden una vía de revelado (ISP) y el mapa del front-end (DFE) para análisis
posteriores.

### 8.3 Arnés completo: reproducción de foto (E26-R90-EMU-FULL, parcial)

- `bionz/emulators/a6000` con QEMU 11.1.3, `run-still.sh` (`still-capture=on,lens=ekit`), `state/a6000-real.nand`
  y `state/sd.img` (con `DCIM/100MSDCF/DSC00001.JPG`, 6000×4000): tras el arranque, `sendkey p 500` abre la
  reproducción. El log registra `cxd90014-zima0: JPEG decode 6000x4000 1/2, pitch 3008`; la pantalla (640×480)
  correlaciona 0,923 con el JPEG y el OCR lee la fecha `29-11-2026`.
- Evidencia sin volcar la imagen al modelo: `reports/evidence/e26-r90-repos-externos/bionz-playback.txt` y
  `bionz-play.png`. El arranque a pantalla de disparo + MENÚ ya estaba medido; a6k añade stage 2 + UI + captura.
- **Límite:** no se ha validado un CFW/WBI concreto ni la coherencia de `/usr`; `E26-R90-EMU-FULL` queda **PARCIAL**.
