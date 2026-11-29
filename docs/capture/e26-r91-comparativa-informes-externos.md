# E26-R91 — Segunda lectura de los informes externos: qué es nuevo y qué ya teníamos (29-11-2026)

**Estado:** CERRADO (revisión documental). **Cámara:** no usada. **Ejecución:** ninguna; no se
lanzaron tests, emuladores ni scripts. Solo se leyeron informes y se contrastaron con la
documentación propia.

**Fuentes externas:** clones de `references/external/` en los commits auditados en
[E26-R90](e26-r90-repos-externos.md) (bionz actualizado a `0e71269`). **Fuentes propias:**
E24/E25/E26 (Darwin, EFCS, recuperación), G17/G22/G23/G27/G32/G90/G92/G98/G114 (ISP, arnés,
revelado), E26-R90 (primera auditoría) y `STATE`/`PENDIENTES`.

**Para qué sirve este informe:** separar lo que aporta información nueva de lo que es una
síntesis de nuestros propios informes, y decidir qué merece pasar a análisis o a implementación.
No sustituye a E26-R90: lo complementa con una comparación tema por tema.

## 1. Resultado en una tabla

| Tema | Fuente externa | Lo que ya teníamos | Información nueva o valor | Veredicto |
|---|---|---|---|---|
| DFE/REGULUS | `sony-a6000-re/docs/en/05-dfe.md` | G32-B lo dejaba sin analizar; E26-R90-DFE ya lo cerró | 83 nombres, mapa ZPD/SSG/DFECAM/DFELINK, búfer `0x0102D000`, copia en `av-cam` `0xA67F00` | **Ya incorporado**: no hay trabajo nuevo; sirve como fuente y contraste |
| Gamma/matriz ISP | `a6000-qemu/docs/A6000_ISP_REGISTER_MAP.md` | G92/G98/G114; E26-R90-ISP-EXT verificado en nuestro binario | Destino, tamaño, escritores y llamadores; efectos [V] en hardware | **Confirmado**: no cambia el mapa; la verificación propia ya está hecha |
| Saturación/nitidez/3D LUT/PP | `A6000_ISP_REGISTER_MAP.md` §8 y `A6000_PICTURE_PROFILE_ISP_PLAN.md` | G23 modela color por tono y remite la saturación a otro procesador; G92 mapea la LUT 3D; G90 mide bancos | **Ganancias de croma `0x156ac/0x156b0/0x156bc/0x156c0`** (setter `0x43b69312`), **nitidez `0x15c14/18`** (setter `0x43b68c88`), banco #3 de la LUT, plan PP1–PP10 y valores en vivo | **Nuevo y accionable**; posible corrección/matiz de G23 |
| App PMCA `CameraEx` | `sony-pmca-ricoh-mod/PROJECT.md`, `CHANGELOG.md` | E26-R90: API presente en 3.21; G114/G98: LUT y looks | Gamma de 1024 puntos, matriz 3×3 Q10, WB LB/CC, `GammaTable.release()` y fallback defensivo; recetas Ricoh | **Nuevo en detalle**: convierte la vía app en un prototipo concreto |
| Arnés de sistema completo | `a6k-emulator/AGENTS.md` y `a6000-qemu/docs/reference/RE_*` | G22/G22-B: UI y av-cam en QEMU; E26-R90-EMU-FULL parcial | Handshake CAIF completo, longitudes de mensaje y corrupción del pool, DFE/PRE/PPU/ZMA/ZIMA, reproducción y thumbnails | **Nuevo y accionable** para el arnés; no copiar código (GPL) |
| Mapa `avcam-map` A6400 | `bionz-x-research/docs/AVCAM_RESEARCH_MAP.md` | Nuestro `av-cam` 3.21 y el arnés G22; no teníamos un mapa por dominios | 58 144 funciones, 285 comandos, 748 tags, 1 220 páginas MMIO, 137 tareas/94 IRQ/12 alarmas, traductor entre builds (88,4 %) | **Método nuevo, direcciones no aplicables**; útil para organizar el RE de A6000 |
| Manual de servicio | `sony-a6000-re/docs/en/16-service-manual.md` | E26-R42/R46/R47: SWD, CN4906, pinout, recuperación | Mapa hoja↔PDF, `MSS_SCK_DWN`/`MSS_SI_DWN` (SPI real), `CN-1027` y etapa de disparo | **Nuevo para prueba física**: nombres de red y placa; no cambia firmware |
| Sabin/scenario y DFE A6300 | `sony-a6000-re/docs/en/06-av-dsp-scenario.md`, `08-sibling-models.md` | S95: 27 ficheros de `/usr/sabin`; G77/G50: 4K descartado; DFE 2014 analizado | 44 programas DSP + 24 tablas; 35 `.so` de escenario y `scenario.elf`; A6300 con DFE 2015 del mismo chip y 5 bloques MMIO extra; 4K imposible por falta de Beaune | **Nuevo como idea/contraste**: catálogo de módulos y swap DFE no probado; 4K ya estaba descartado |
| CFW A5000 / route-b | `a5000-cfw/packages/custom-binary-app/STATUS.md`, `docs/RE/` | E26-R90: inyección ptrace y `__libc_dlopen_mode`; nuestro CFW/WBI | Confirmación de `c37cc`, `event0` muerto tras ptrace, LD_PRELOAD solo en frío, OSD/display y SDCom | **Ideas estratégicas**: no copiar; avisa de límites que nuestro CFW ya evita |
| Darwin/EFCS/exposición | `sony-a6000-re/docs/en/13–15` | E25, E26-R52–R87, R82–R85 | Relato ordenado y manual; los datos son nuestros | **Duplicado**: no hay mecanismo nuevo; sirve de validación externa |
| Recuperación/SWD | `sony-a6000-re/docs/en/11–12` | E26-R42/R46/R47/R49 | Mismo relato; añade mapa de hojas y detalles de cableado | **Duplicado con detalle físico** |
| Looks Film Studio/Ricoh | `sony-a6000-film-studio`, `sony-pmca-ricoh-mod` | G98/G114: recetas y LUT | 15 looks × 4 intensidades, matrices y curvas concretas | **Referencia**, no mecanismo nuevo |

## 2. Lo nuevo que sí merece extraerse

### 2.1 ISP: la etapa de saturación y nitidez que G23 no tenía

El mapa de voxivoid (`A6000_ISP_REGISTER_MAP.md`) no se queda en gamma/matriz. Añade tres
bloques que nuestro G23/G92 no modelaban con direcciones propias:

- **Ganancias de croma:** `0x156ac / 0x156b0 / 0x156bc / 0x156c0`, cuatro bandas; escritor
  `0x43b69312`; valores vivos Standard `93/99/79/90`, B&W = 0, y `0` deja la imagen monocroma
  [V del informe externo] (`A6000_ISP_REGISTER_MAP.md:38,205,218,276,287-290`).
- **Nitidez:** `0x15c14` y `0x15c18`, 4 bits, escritor `0x43b68c88`; Standard 0 = 12, +3 = 14;
  escribir 0 suaviza visiblemente (`:44,257,288`).
- **LUT 3D:** banco #3 `0x17300..0x173ec` para saturación +3, además de los ocho bancos que ya
  mapeó G90 (`:50,247,251`). El plan PP1–PP10 traduce gamma, matriz, LUT, black/knee/detail a
  estos recursos (`A6000_PICTURE_PROFILE_ISP_PLAN.md:3,13,20,79`).

**Comparación con lo nuestro.** G23 §1 concluye que saturación, fase y Color Depth se reenvían a
otro procesador y que «ni escalas ni pesos por tono están en `av-cam`». Eso sigue siendo cierto
para el **Color Depth por tono** y el mensaje PP, pero el informe externo localiza una **etapa
global de ganancia de croma en el ISP** (`0x156ac…`) que G23 no incluye. No es una refutación
completa: puede ser la etapa de Creative Style, distinta del PP por tono. Pero es una hipótesis
concreta para explicar el error de croma que G23 §1 deja abierto (cociente 0,56–0,83 por tono,
rojos desviados 9°). **No revalidado aquí**: el informe externo lo marca [V] en hardware, pero
nosotros no lo hemos comprobado con REA/Unicorn.

**Qué extraer:** añadir al modelo de G23 una etapa de ganancia de croma de cuatro bandas y una
de nitidez; contrastar los valores vivos con nuestros ARW/JPEG; si cuadra, probar el ajuste por
PMCA o RAM-only. No tocar el PP por tono hasta separar ambas etapas.

### 2.2 `CameraEx`: la vía de app, ahora con detalles de implementación

El mod de Ricoh no solo confirma que `CameraEx` existe: describe cómo se usa
(`PROJECT.md:53-55`, `CHANGELOG.md:181,201`, `docs/SONY_A6300_RICOH_FILTER_MOD_GUIDE.md:17`):

- `probeCapabilities` con `isExtendedGammaTableSupported()` / `isRGBMatrixSupported()` y WB.
- `createGammaTable()` → tabla de **1024 puntos / 10 bits**; `setExtendedGammaTable()`;
  `setRGBMatrix()` con matriz 3×3 Q10; WB `setLightBalanceForWhiteBalance` (LB, −14…+14) y
  `setColorCompensationForWhiteBalance` (CC, −14…+14).
- **`GammaTable.release()` obligatorio**: la tabla reserva DMA del kernel y no liberarla agota
  el pool; el mod lo hace en `finally` y ofrece fallback a matriz sola si la gamma no está
  soportada (`CHANGELOG.md:201`, `PROJECT.md:53-55`).
- `resetHook()` restaura gamma null, matriz identidad/bypass, WB original, Creative Style,
  contraste, saturación, nitidez, DRO y HDR.

**Comparación.** Nuestro E26-R90 §3.6 ya decía que la API está en la 3.21 y que Ricoh la usa;
lo nuevo es el **contrato de uso** (tamaño 1024, DMA, fallback, restauración). Es lo que
necesita `E26-R90-PMCA-API` para no repetir el fallo de DMA que el propio mod documenta.

### 2.3 Arnés: el modelo de captura completo de a6k

`a6k-emulator/AGENTS.md:42-54,61,70,73-75` contiene la información más útil para nuestro
arnés, y no está en G22 con ese nivel de detalle:

- **Handshake CAIF** con el sub-micro (categoría 3): S2REQ p10.3, `CaptureStartRes (3,0)`,
  `CaptureSetting (3,1)`, `FocalLength (3,2)`, `PupilPosition (3,10)`, `Defocus (3,11)`,
  `EXP_READY p7.15→p0.16`, `ExposureEnd (3,3)`, `READ_START p7.13`, `CaptureDataComm (3,5)`,
  `EBC (3,12)`.
- **Longitudes de mensaje:** el allocador `0x436B8BC4`, tabla de filas `0x43C90100`, tabla de
  handlers `0x43FE87F4`; el payload real es `MIN−8` (7, 75, 2, 2, 1536, 6 B). Enviar `MIN` o
  más corrompe el pool (`0xFFFFFC01`) y cuelga la cámara; es la causa de los cuelgues
  «intermitentes» que el emulador sufrió.
- **Máquina de enlace** `436BA0E0`/`436BC140`, estados `4/1…3/2`, strobe/SIO/tick, y el
  detalle de que el driver encadena segmentos de ≤128 B.
- **Unidades del pipeline:** DFE `0xFC088000/0xFC089000` + GIC 136 y `0xFC01FF00`; PRE
  `0xF3040000` (GIC 73); PPU `0xF3850000/0xF3950000` (GIC 74/75); VFX AIF
  `0xF3800000/0xF3900000`; ZMA `0xF3810000` (GIC 81); ZIMA en SA core 0 con comandos
  `0x13/0x16/0x18/0x19/0x1A`.
- **Reproducción:** comando ZIMA `0x11`, resize m2m, YUV 4:2:2 y textura formato 24; la vista
  individual funciona con fotos del propio emulador; las de una cámara real no se probaron.

**Comparación.** G22-B ya arranca `im.elf` y av-cam, y llega a menú; la reproducción sigue
abierta (G22-PBMEDIA), y E26-R90-EMU-FULL ya probó la reproducción en bionz. Lo nuevo es el
**modelo de la captura completa** (handshake, pool, unidades) que G22 no tiene y que explica
por qué el arnés se cuelga. Es la mejor guía para cerrar `E26-R90-EMU-FULL`, pero es GPL-2.0:
se reimplementa el modelo, no se copia código.

### 2.4 `avcam-map` de bionz: método, no direcciones

El nuevo corpus de bionz (`docs/AVCAM_RESEARCH_MAP.md:15,25-26,57,98,105,108,125-128,362-366,371`)
es un mapa de **otra build** (`av-cam` del ILCE-6400, `90d515cf…`, 16,6 MB):

- 58 144 funciones, 285 comandos (`av_command_table` en `0x645773c8`), 748 tags, 1 220 páginas
  MMIO; 137 tareas, 94 IRQ y 12 alarmas; 107 thunks de servicio.
- Traductor entre la build indexada y la de la cámara física: 51 387 pares (88,4 %), 285/285
  handlers validados; `avcam_xbuild.py` traduce direcciones y `avcam_services.py` reconstruye
  los roots de tareas/IRQ.
- `mode-activity.tsv` da la actividad por modo (MSC, live view, grabación) de cada tarea e IRQ.

**Comparación.** Nuestro `av-cam` 3.21 no tiene ese índice por dominios; G22 tiene el arnés de
UI y `silent-caif-transport`, pero no una tabla de 285 comandos/137 tareas. **No se pueden usar
las direcciones**: son A6400 y el propio autor avisa de que hay que traducir y leer solo con
método `function-exact`/`data-anchor`. Lo aprovechable es el **método** (tabla de comandos,
thunks, roots, actividad por modo) para ordenar el RE de A6000 y para el arnés. Sería un
proyecto distinto, no una importación.

### 2.5 Manual de servicio: el enlace físico del obturador

`16-service-manual.md:112,121,136-137` añade nombres de red que nuestros informes no tenían:

- `MSS_SCK_DWN` / `MSS_SI_DWN` / `MSS_SO_DWN` = **SPI** BIONZ→Darwin, transporte real del
  paquete de 22 B que lleva `pkt[0x0e]`; el `pkt` no va por UART.
- `CA_1ST_CURTAIN_START`, `CA_RELEASE_LOCK_MSS` en la hoja 6-11; `CN-1027` (hoja 6-33)
  “SHUTTER DRIVE” con Q6830/Q6831/Q6832 y CN302.
- Mapa hoja↔página PDF (p. ej. hoja 6-11 = página 23; 6-33 = 45) y advertencia de que
  `pdftotext -layout` pierde bloques; usar `-bbox`.

**Comparación.** E26-R42/R46/R47 ya tenía CN4906, SWD, pines y la recuperación; lo nuevo es el
**nombre de la red SPI** y la placa de disparo, útil para una captura con analizador lógico
(pendiente físico, no firmware). No cambia ninguna conclusión de recuperación.

### 2.6 A5000 route-b: los límites que nuestro CFW evita

`a5000-cfw/packages/custom-binary-app/STATUS.md:8,20` confirma la inyección en `im.elf` con
offset `c37cc`, estable y sin crash, teardown `/android/a5k/stop`.
`docs/RE/persistence/0001. cold-boot-patch-feasibility.md:7,107-108` y
`docs/RE/input/0001. evdev-keymap-and-abt-key-ownership.md:7` añaden dos avisos:

- El ptrace **mata `event0`**; por eso la app usa `createEvent`/hook de InfraDial y el
  `LD_PRELOAD` de `/setting` solo vale en frío, no en el warm habitual (la cámara restaura la
  WBI y no reejecuta `init`).
- La UI usa VDF detour-and-swap y OSD por ch53; el `present` uncached es lento y el cached
  (`GRM_bitmapWriteLockBits`) está en estudio.

**Comparación.** Nuestro E26-R90 ya decía que el offset coincide; lo nuevo es la **evidencia de
que el ptrace rompe event0** y que el warm resume invalida LD_PRELOAD. Eso refuerza que un
módulo RAM-only en A6000 debe resolver la entrada por otra vía (o quedarse en el arnés), y que
el CFW/WBI no debe depender de `init`. No se copia código (sin licencia).

### 2.7 Sabin/scenario y el DFE de la A6300: dos ideas nuevas, ninguna adoptada

`06-av-dsp-scenario.md` y `08-sibling-models.md` contienen material que no está en E26-R90:

- **`/usr/sabin/`**: 68 ficheros, 44 programas DSP en contenedor `aa 0a 13 91` + 24 tablas;
  clases AVC, audio/JPEG, `SA_FRC2`, LFNR, SPICA y `SABT`; el A6000 referencia 27 ficheros y
  existen 25 (faltan `dcv_psf_table_movie_4k.bin` y `dcv_psf_table_dualrec.bin`). Nuestro S95
  contó 27 ficheros **referenciados/procesados**, no el catálogo completo de 68; no es una
  contradicción, es otro alcance.
- **`/usr/scenario/`**: 35 `.so` que exportan `scenario_run` y hablan por `osal_*`/Dataflow;
  `scenario.elf` es un harness ya presente en la cámara para lanzar uno; hay funciones de
  fábrica (`EXEC_FACTORY_MODE`, `EXEC_WIFI_TEST`, `FLASH_BACKUP_INIT`) en retail. Nuestro G75
  T64 ya identificó `AVBB_SCN_START_VIDEO` y `testcmd_run_scenario`; el catálogo completo y la
  tabla de 27 nombres de `libsencore.so` son el detalle nuevo.
- **DFE A6300:** mismo chip `CXD90027GF`, 65 536 B, base `0x01000000`, 94/97 cadenas comunes;
  la build 2015 añade MMU y cinco bloques MMIO (`0x01013100`, `0x01014000`, `0x01014B00`,
  `0x01016000`, `0x01016D00`). El doc propone un swap en `/usr` (riesgo bajo) y, antes, un A/B
  para saber si la A6000 arranca el `dfe.bin` suelto o la copia embebida en `av-cam` `0xA67F00`.
  **No se ha probado**; nuestro DFE 2014 ya está verificado, pero no comparado con el 2015.
- **4K:** confirma G77/G50: la ruta 4K existe en `av-cam`, pero falta la PSF 4K y, sobre todo,
  el códec Beaune `CXD4236` no está montado en la A6000. No es una vía nueva; es una
  confirmación de por qué se descartó.

**Comparación.** El catálogo `sabin/scenario` es útil para diseñar módulos/CFW (qué se puede
sustituir en `/usr` y qué harness trae la cámara); el swap DFE A6300 es una idea de
investigación, no una recomendación: exige autorización, comparación estática previa y un A/B
del arranque. El 4K no cambia.

## 3. Lo que no aporta nada nuevo

- **Darwin/EFCS/exposición (docs 13–15).** Es una síntesis de E25/E26-R52–R87: el parche de 2 B,
  B1a, L0, los 12 consumidores, el selector EFCS, la ley `r5` y la tabla NVRAM. Los datos
  primarios son nuestros; el valor es la redacción y la validación externa. No hay mecanismo
  nuevo que importar.
- **DFE (doc 05).** Ya lo incorporamos en E26-R90-DFE: 83 nombres, mapa, búfer y copia en
  `av-cam`. El informe externo sigue siendo la fuente, pero no queda trabajo pendiente.
- **Gamma/matriz (voxivoid).** Nuestro E26-R90-ISP-EXT ya verificó destino, tamaño, escritores y
  llamadores en `av-cam` 3.21. El externo confirma en hardware; no cambia el mapa.
- **`bionz/docs/a6000/`.** Es una copia de voxivoid (`ISP_REGISTER_MAP`, `LOOK_MOD_ISP`,
  `MENU_INSERT`, `PICTURE_PROFILE_ISP_PLAN`); no añade una segunda fuente independiente.
- **Recuperación/SWD (docs 11–12).** Duplica E26-R42/R46/R47/R49; solo añade el mapa de hojas
  del manual.
- **Film Studio/Ricoh.** Los 15 looks y las recetas son referencia de color; el mecanismo
  (`CameraEx`/LUT/matriz) ya está en E26-R90. No hay un pipeline nuevo.

## 4. Contradicciones, matices y límites

1. **G23 vs saturación del ISP.** G23 §1 dice que la saturación se reenvía y no está en
   `av-cam`; el externo localiza `0x156ac…` como ganancias de croma [V]. No es una refutación
   completa (probable etapa global de Creative Style, no el Color Depth por tono), pero **hay
   que separar ambas** antes de cambiar G23. Es el hallazgo que más puede mover el modelo de
   color.
2. **Tabla NVRAM de 3.43 vs R85.** El doc 14 dice que con `c=2000` el EFCS deja de salir negro
   hasta 1/4000; nuestro R85/R87 midió que la tabla nivela la exposición pero **no elimina el
   gradiente vertical** y que el EFCS uniforme llega solo hasta ~1/500. No adoptar la frase
   externa como conclusión: nuestros datos son los medidos en nuestra cámara/CFW y el externo no
   los revalidó. El propio doc externo reconoce el límite del gradiente en §5a.
3. **Operación 5 «brake» vs apagado.** El doc 13 llama «brake» a la operación 5 y luego avisa de
   que es una interpretación; E25-02 la clasifica como apagado, no freno demostrado. No hay
   contradicción de bytes, solo de nombre.
4. **1/15 y larga exposición.** El doc 15 dice que desde 1/15 la cámara vuelve a la ruta normal;
   E25-17 describe la ruta nativa con `svd`/VTS para >1/15. Son **dos rutas distintas** (r5
   manual vs productor nativo); no se contradicen si se explicita cuál se usa.
5. **A6400 no es A6000.** `avcam-map` y su traductor son de otra build; no se pueden leer
   direcciones de A6400 en nuestra cámara. El método sí; las direcciones no.
6. **Reproducción real.** a6k solo probó fotos del propio emulador; bionz reprodujo un JPEG
   creado por el emulador. Fotos de una cámara real en la SD siguen sin probar (el propio a6k
   lo dice en `AGENTS.md:74`).
7. **Nada de esto es verificación nuestra.** Las marcas [V] son del informe externo. En este
   R91 no se ejecutó REA/Unicorn ni se tocó la cámara; las afirmaciones propias son las que ya
   están en E26-R90-ISP-EXT/DFE y en los informes citados.

## 5. Qué extraer, por orden

| Prioridad | Extraer | Destino | Criterio |
|---|---|---|---|
| P1 | Etapa de croma `0x156ac/0x156b0/0x156bc/0x156c0` y nitidez `0x15c14/18` | G23/G92: modelo de color y tabla de etapas | REA/bytes en nuestro `av-cam`; separar etapa global de Color Depth; si se puede, prueba PMCA o RAM-only |
| P1 | Contrato `CameraEx`: gamma 1024, matriz Q10, WB LB/CC, `release()` y fallback | `E26-R90-PMCA-API` | App mínima aplica un look, se ve en vivo y restaura; sin agotar DMA |
| P2 | Modelo de captura a6k: CAIF, longitudes, pool, DFE/PRE/PPU/ZMA/ZIMA | `E26-R90-EMU-FULL` | Arranque + captura + playback con CFW/WBI y `/usr` coherente; reimplementar, no copiar GPL |
| P2 | Método `avcam-map`: comandos, roots, actividad por modo, traducción entre builds | RE de A6000 / arnés | Aplicar el método a nuestro `av-cam` 3.21; no usar direcciones A6400 |
| P3 | Nombres SPI/CN-1027 del manual | E26-R42/R46 (físico) | Analizador en `MSS_SCK_DWN`/`MSS_SI_DWN` o continuidad; solo con autorización |
| P3 | Catálogo `sabin/scenario` (44+24, 35 `.so`, `scenario.elf`) | Diseño de módulos/CFW en `/usr` | Mapear nuestro `/usr` 3.21 contra el catálogo; sin escribir |
| P3 | DFE 2015 de A6300: diff estático y A/B de la copia que arranca | E26-R90-DFE (ampliación) | Comparar bytes/funciones; no hacer swap sin autorización y A/B previo |
| P3 | Avisos route-b: `event0` muerto, LD_PRELOAD solo en frío | Diseño de módulos RAM-only/CFW | No depender de `init`; resolver entrada o quedarse en arnés |

## 6. Evidencia (lectura, sin ejecución)

- Externo ISP: `references/external/a6000-qemu/docs/A6000_ISP_REGISTER_MAP.md:38,44,50,205,218,247,251,268,276,287-290,347`;
  `A6000_PICTURE_PROFILE_ISP_PLAN.md:3,13,20,79`.
- Externo PMCA: `references/external/sony-pmca-ricoh-mod/PROJECT.md:53-55`;
  `CHANGELOG.md:181,201`; `docs/SONY_A6300_RICOH_FILTER_MOD_GUIDE.md:17`.
- Externo arnés: `references/external/a6k-emulator/AGENTS.md:42-54,61,70,73-75`.
- Externo bionz: `references/external/bionz-x-research/docs/AVCAM_RESEARCH_MAP.md:15,25-26,57,98,105,108,125-128,362-366,371`;
  `docs/avcam-map/README.md:17,21`.
- Externo manual: `references/external/sony-a6000-re/docs/en/16-service-manual.md:40,112,121,136-137`;
  DFE: `05-dfe.md:25,42,60,63,72,95,99,105,114`.
- Externo sabin/scenario/DFE A6300: `references/external/sony-a6000-re/docs/en/06-av-dsp-scenario.md:5-60,78-132`;
  `08-sibling-models.md:24-96`.
- Externo a5000: `references/external/a5000-cfw/packages/custom-binary-app/STATUS.md:8,20`;
  `docs/RE/persistence/0001. cold-boot-patch-feasibility.md:7,107-108`;
  `docs/RE/input/0001. evdev-keymap-and-abt-key-ownership.md:7`.
- Propio: `docs/capture/e26-r90-repos-externos.md` §3–§8; `docs/gui/g23-isp-bionz-emulado.md` §1;
  `docs/gui/g92-auditoria-cadena-color-lut-general.md` §2; `docs/gui/g90-lut-interpolacion-optimizacion-geometria.md` §1;
  `docs/STATE.md` (Darwin/EFCS/recuperación); `docs/PENDIENTES.md` (E26-R90-*).
