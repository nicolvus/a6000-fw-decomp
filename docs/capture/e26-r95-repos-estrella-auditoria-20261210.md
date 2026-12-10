# E26-R95 — Auditoría de los repos con estrella de `nicolvus` (10-12-2026)

**Estado:** CERRADO (lectura documental y de bytes; **no se ejecutó nada de terceros**, sin cámara, sin SWD).
**Fuente:** `gh api user/starred` (30 repos; 6 marcados hoy 10-12 y 2 el 03-12). Continúa
[R94](e26-r94-repos-estrella-delta.md). Clones superficiales en una carpeta temporal fuera del repo.
**Método de verificación:** lo que dice un repo ajeno se contrasta con los bytes de nuestro `av-cam.bin`
(sha256 `b60c845c…`, firmware 3.21); lo no contrastado queda NO_VERIFICADO.

## 1. Inventario

| Repo | Commit leído | Licencia | Estrella | Veredicto |
|---|---|---|---|---|
| vasilylun/SonyA6000-MinSS-mod | `57c5bfc` (04-12) | **sin licencia** | 10-12 | **Alto** (§2.1): Min.SS probado en una A6000 real, con otro punto de enganche |
| AlphaPrism-dev/prism-research | = `ivica00/bionz-x-research` renombrado (GitHub redirige), MIT | MIT | 11-11 | **Medio**: ya en R90/R91/R94; ahora `mods/iso_min_ss` (ZV-E10) y `focus_bracket_a6100/a7c` (§2.2) |
| Oein/a5000-cfw | `d7639e3` (10-12) | sin licencia | 28-11 | **Bajo para nosotros**: +511 commits desde R90 (`3154442`), casi todo `docs/RE` (241 ficheros) y EmuNAND de la A5000 |
| masterflai/pmca-re-reloaded | `743fd53` (08-12) | MIT | 28-10 | **Nulo** nuevo: +9 commits desde R94 (`cd0830e`), solo paquetes APT y CI |
| phaseneko/OpenFilm6K | `c79581f` (09-12) | **GPL-3.0** | 10-12 | **Medio** (§2.3): 34 películas (viñeta+LUT+grano) y 29 LUT 64³; no se copia (nuestro repo es MIT) |
| Kagander/a6000-Mods | `2335146` (01-12) | MIT | 10-12 | **Bajo**: es el instalador/app de la fila «Mods» de R94 (Look, PerfFix); aporta el patrón «comprueba el código original y se niega si no coincide» |
| JassK0/frame-lab-sony-pmca | `861cf55` (04-12) | GPL-3.0 | 10-12 | **Bajo**: app PMCA derivada de Recipe Lab (voxivoid): guías de encuadre, marca de fecha, recetas |
| boraeresici/Darkroom01-superapp | `69bc341` (09-12) | MIT | 10-12 | **Bajo**: su README dice que **nada se ha probado en cámara** |
| Holrigue/RevA6000mp | `25b34c8` (08-12) | GPL-3.0 | 10-12 | **Bajo**: app PMCA con menú, Fn rápido y mando web; validada en `a6000-qemu` |
| nathan-real/sony-a6000-open-gate, DavidPisces/Relay, sony-look-bridge, a6100-pp, omicron-emulator, voxivoid/a6000-qemu, Kagander/a6k-emulator, RafalB82/sony-a6000-re, CliffVale, NCWU2017, bonyback1, debugprobe-zero | = R90/R94 | — | — | ya cubiertos (R90/R93/R94) |
| nicolvus/{a6000-emulador, a6000-fw-decomp, a6000-handoff-context, pico-launcher-ndsbootsrap, urban_sensor} | — | — | — | propios |
| mamesj/fulldex, robzilla10001/SwitchPorts, ilyas-hallak/romm-ios-app, TR4UNEXUS/Nexus-USB-HATS | — | — | — | **ajenos a la A6000** (DS/Switch/iOS) |

## 2. Qué se puede extraer

### 2.1 Min.SS automático por focal: la función de fábrica `GetMinSS` (vasilylun; verificado en nuestros bytes)

El repo implementa Min.SS en una A6000 real como módulo de kernel que engancha **`GetMinSS(ae_ctx)`** de `av-cam` y como
inyección `ptrace` en `viewUnified2.so` (etiqueta `Min.SS <vel>` en el HUD, parpadeo amarillo si el obturador real baja del
objetivo, pulsación larga de ISO para activarlo). **Nada de esto estaba en nuestros informes** (`GetMinSS` no aparece en
`docs/`, `reports/` ni `analysis/`). Contrastado con `av-cam.bin`:

| Dato del repo | En nuestros bytes |
|---|---|
| `GetMinSS` en `0x438df240`, 8 B `f7 b5 06 46 42 f2 f3 fb` | **idéntico**; 6 llamadores por `BL`: `0x438df8aa`, `0x438dfa0a`, `0x438dfb94`, `0x438dfd72`, `0x438dffd6`, `0x43b21f32` |
| lee la focal en `[ae_ctx+0x51c]` (u16, con tope inferior `0x1e`) y llama a la tabla en `0x43830180` | **idéntico** (`ldrh.w r0,[r6,#0x51c]; cmp r0,#0x1e; movlo r0,#0x1e; bl 0x43830180`) |
| tabla FL→Tv de 27 tramos, `0x1000…0x1a00`, «≈ 1/FL» | **medida**: pares (umbral, Tv) en `0x43bf4340`: 1→`0x1000`, 30→`0x1500`, 60→`0x1600`, 125→`0x1700`, 250→`0x1800`, 500→`0x1900`, 800→`0x19aa` |
| devuelve por omisión `0x1600` (1/60) o `0x1755` según modo | **idéntico** (`mov.w r0,#0x1600` / `movw r0,#0x1755` en `0x438df298/92`) |

Hallazgo propio al leer la función de la tabla (`0x43830180`): **tiene un atajo de anulación** —si el byte `[obj+0x87]` es
distinto de 0 devuelve el u16 de `[obj+0x88]` sin mirar la tabla—. Quién escribe esos dos campos: NO_VERIFICADO.

**Qué nos aporta**
1. Una vía distinta a la nuestra (decisión `0x437B061C` + Backup `0x1070205`) y **probada en cámara por un tercero**: confirma que
   Min.SS en A + ISO AUTO es viable en la A6000 3.21.
2. **Presets por focal** (`SLW-`, `SLOW`, `STD`, `FAST`, `FST+`), que nuestro CFW no tiene (solo Off / 1-125 / 1-1000): Sony ya trae la
   tabla; basta un desplazamiento en pasos del resultado de `GetMinSS`.
3. La etiqueta `Min.SS <vel>` en el HUD y el aviso cuando el ISO topa.
4. Tipos de campo del contexto de AE: `[+0x328]` = ISO (0 = AUTO), `[+0x51c]` = focal ya ×1,5 (medido por ellos en vivo).

**Cómo usarlo**: reimplementar desde **nuestros bytes** (no hay licencia: el código del repo no se copia). Pendiente
`CFW-MINSS-PRESETS-FOCAL`.

### 2.2 `prism-research` (BIONZ X): lo que cambia desde R94

- `mods/iso_min_ss` (ZV-E10): el Min.SS de ISO AUTO existe oculto con `CheckSetIsoAutoMinShutSpeed` (id `0x4104`): `modo 0` = fijo
  (numerador/denominador), `1…5` = automático; el consumidor de la AE escribe el límite de Tv en `[ae+0x50a]`. Coincide con los cinco
  presets de §2.1 y con que `GetMinSS` es el análogo A6000. No es un id de nuestro Backup (`0x1070205`): otro espacio de nombres.
- `mods/focus_bracket_a6100` (y `_a7c`): enfoque por mensaje `(0x3100, 0x6530)` con `PARAMID_STEP_FOCUS_DIR 0x9c40` = `0x68c`
  cerca / `0x68d` lejos sobre `ObjCamera`, disparo con `EventManager::push` de S2 (`0x15010032` / `0x15010031`) y sincronía con el
  guardado enganchando `WriteStillComp`. **Dicen no haberlo ejecutado ni en QEMU ni en cámara.** Es otra forma de hacer una serie
  (sintetizar S2 desde un bucle y esperar el guardado) frente a nuestra cueva y el ack `0x9502`. En nuestro `libObj.so` **no hay
  `movw #0x6530` ni `#0x9c40`** (sí `0x68c/0x68d`, genéricos): no se puede trasladar tal cual; búsqueda por literal de pool, sin hacer.
- `mods/silent_shutter_unlock`, `open_gate`, `film_sims`, `arri_isp`: ya cubiertos como método en R94/R90; sin cambios para la A6000.

### 2.3 OpenFilm6K (film): datos de comparación, no código

34 películas como cadena `viñeta → LUT → grano` y 29 LUT `.cube` de 64³ (`CC-200`, `CS-800T`, `CV-250/500`, `ET-100`…) con una
estructura equivalente a nuestras recetas Film/PP. Sirve como **referencia externa** para el ΔE predicho por look (FILM-17) y para
parámetros de viñeta y grano. **GPL-3.0**: nuestro repo es MIT, así que no se incorporan LUT ni código; se compara y se cita.

## 3. Qué extraer, por orden

1. `CFW-MINSS-PRESETS-FOCAL` — presets automáticos por focal sobre `GetMinSS` (alto; se prueba en el arnés con la sonda de AE).
2. Anular `GetMinSS` con `[obj+0x87/+0x88]` como vía alternativa de Min.SS fijo (medio; falta saber quién los escribe).
3. FB: valorar la serie por S2 sintetizado + sincronía de guardado (bajo; la A6100 no es la A6000).
4. Film: usar los 29 LUT de OpenFilm6K solo como medida externa.

## 4. Límites

No se ejecutó ni compiló nada de terceros. `vasilylun` y `Oein` no tienen licencia: solo lectura. GPL-3.0 (OpenFilm6K, Frame Lab,
RevA6000mp) no es compatible con copiar a este repo MIT. Todo lo de la cámara real de otros es dicho por ellos, no medido aquí.

## 5. Segunda pasada, profunda (10-12-2026): qué sirve de verdad al CFW y al emulador

Todo se contrastó con **nuestros** ficheros (`av-cam.bin` `b60c845c…`, `libmpr.so` extraído del paquete, `libObj.so`) y con el
inventario de MMIO del emulador. «Verificado» = bytes idénticos a los que cita el repo; «dicho por ellos» = prueba en cámara que
no podemos repetir.

### 5.1 Contrastes con nuestros bytes

| Afirmación de un repo | Resultado |
|---|---|
| `GetMinSS` en `0x438df240` (MinSS-mod) | **Verificado** (8 B idénticos, 6 llamadores). Los llamadores arman un arreglo de Tv `{0x1800, …}` y llaman a `0x43aebe32`: alimentan la **línea de programa** de la AE, la misma que modelan `pl_22/pl_24` (D-43o) |
| Tabla FL→Tv en `0x43830180` y atajo `[obj+0x87]/[obj+0x88]` | **Verificado** y **ampliado**: la tabla está en `0x43bf4340` (1/FL por tercios) y la función tiene un atajo de anulación que ellos no citan |
| Hook de PhotonBin 6MP: `libmpr.so+0x381a18`, `2de9f04f 93b006af` (prism-research `mods/a6000/photon_bin_6mp`) | **Verificado** en el `libmpr.so` de nuestro paquete (sha256 `9a74a3bb…`) |
| Escritor de la curva gamma del ISP `0x43b67414` (`00 f5 a8 30`) y de la matriz `0x43b675e0` (`70 b5 0c 46`) (Frame Lab y prism `look`) | **Verificados**. El gamma es `add r0,#0x15000; add r0,#0x300; r2=0x180; b.w memcpy`: copia 96 palabras a `base+0x15300` (SRAM del ISP, PA `0xF3215300`) |
| La matriz de color está en `0xF321550C` (9 × s16 Q10) | **Coincide** con la estructura que escribe `0x43b675e0` (campos de 1, 1, 1, 2, 2… B); sin medir en cámara |
| Focus bracket de la A6100: mensaje `(0x3100,0x6530)` / `0x9c40` | **No trasladable**: ni `0x6530` ni `0x9c40` salen como `movw` en nuestro `libObj.so` |
| Escrituras del ISP en nuestro emulador | **Sin cobertura**: el inventario de MMIO (`analysis/emu-mmio-d06`) no tiene ningún acceso a `0xF3215xxx`; el emulador no llega al ISP ni lo modela |

### 5.2 Repo por repo: CFW y emulador

| Repo | Sirve al CFW | Sirve al emulador | Licencia / uso |
|---|---|---|---|
| vasilylun/SonyA6000-MinSS-mod | **Sí, alto**: presets por focal sobre `GetMinSS`; etiqueta en el HUD; probado en cámara (dicho por ellos) | Parcial: la medida de AE ya pasa por la línea de programa; con focal de la lente emulada se puede probar un preset | sin licencia: reimplementar |
| prism-research `mods/a6000/photon_bin_6mp` | **Sí, nuevo**: RAW de 6 MP 2×2 en `WriteRawFile`; verificado en cámara 3.21 (dicho por ellos, 01-12) | No (el emulador no hace RAW ni ISP) | MIT (© ivica00): reutilizable con atribución |
| prism-research `mods/a6000/look`, Frame Lab `docs/PICTURE-PROFILES.md` | **Sí, medio**: gamma y matriz del ISP **con persistencia** y sin parpadeo; el doc lista qué intentos fallaron (el EC rellena la tabla en ~20 ms) | Limitado a un modelo de SRAM plana en `0xF3215300..0xF321547F` | prism MIT; Frame Lab GPL-3.0 (solo leer) |
| prism-research `iso_min_ss`, `focus_bracket_*`, `silent_*` | Solo método (otros cuerpos) | No | MIT |
| RevA6000mp (Holrigue) | **No directamente**; pero su `fw-build.md` y `firmware-policy.md` **consumen nuestro arnés** (`completa.py`, `escalera --usb`, `audit_package`) y dicen haber validado el procedimiento con un volcado real de A6000 en WSL2 | **Sí, como contraste externo**: un tercero reproduce nuestra cadena; sus límites coinciden con los nuestros (codificador de vídeo no emulado) | GPL-3.0: solo leer |
| Kagander/a6000-Mods | No (RAM-only, otra vía); aporta el patrón «comprueba el código original y se niega» | Probado contra `a6k-emulator`; sin novedades | MIT |
| Frame Lab, Darkroom01 | No | No | GPL-3.0 / MIT; Darkroom01 sin una sola prueba en cámara |
| OpenFilm6K | Solo como medida externa del Film (29 LUT 64³, 34 cadenas) | No | GPL-3.0: no copiar |
| a5000-cfw | No (otro cuerpo) | Idea: `emunand` con reescritura a la SD y modelo de contadores (GAP A–E) para un NAND más fiel; no urgente | sin licencia: solo leer |

### 5.3 Qué hacer con ello

1. **`CFW-MINSS-PRESETS-FOCAL`** (ya abierto): primera prioridad; el repo está probado en cámara y el enganche está contrastado.
2. **`CFW-PHOTONBIN-6MP`** (nuevo): función nueva y verificada en el enganche; MIT. Riesgo: 6 MP 14 bit no comprimido y dos llamadas por foto.
3. **`FILM-ISP-GAMMA-ESTATICO`** (nuevo): en el CFW se puede hacer **persistente** lo que ellos hacen en RAM: la tabla de 96 palabras
   en el paquete y `0x43b67414` copiando de ahí. Es una vía distinta de nuestra receta por `viewUnified2.so`; su aplicación a PP sigue
   abierta en D-08. Nada de esto se puede medir en el emulador: no ejecuta el ISP.
4. **`EMU-ISP-SRAM`** (nuevo, bajo): si se quiere ver el ISP escribir su gamma en las pruebas, modelar `0xF3215300..0xF321547F` como SRAM
   plana; hoy ningún acceso del arranque, el menú ni la foto llega ahí.

### 5.4 Límites de esta pasada

No ejecuté nada. No se leyó entero el código de Frame Lab, Darkroom01 ni RevA6000mp (se leyeron sus docs de firmware y
emulador). Las pruebas «en cámara» de terceros son su palabra. `GetMinSS` y el hook de `WriteRawFile` están verificados en los
bytes, **no** su comportamiento: eso se mide en el arnés o en una cámara con autorización.

## 6. Pruebas y comparación con nuestra vía (10-12-2026)

Todo con **los bytes reales** de `av-cam.bin` ejecutados en Unicorn (`scripts/gui/getminss.py`, `tests/gui/test_getminss.py`, 45 pruebas).

### 6.1 Lo medido

- **La A6000 ya aplica un mínimo por focal**: `GetMinSS` entera, con la focal en `[ctx+0x51c]`, devuelve en P, A, S y M
  `clamp(tabla(FL), 0x1600, 0x1900)` = entre **1/60 y 1/500** (la focal se sube a 30 mm antes de la tabla). Confirma lo que decía
  `vasilylun` ejecutando los bytes de Sony, no leyéndolos:

  | FL (mm) | 24 | 35 | 50 | 85 | 100 | 135 | 200 | 300 | 500 | 600 |
  |---|---|---|---|---|---|---|---|---|---|---|
  | tabla | `14aa` | `1555` | `15aa` | `16aa` | `16aa` | `1755` | `17aa` | `1855` | `1900` | `1955` |
  | `GetMinSS` | `1600` | `1600` | `1600` | `16aa` | `16aa` | `1755` | `17aa` | `1855` | `1900` | `1900` |

- La tabla de `0x43bf4340` tiene 27 tramos (umbral, Tv), de (1, `0x1000`) a (800, `0x19aa`), en tercios de paso.
- El **atajo de anulación** `[obj+0x87] != 0 → [obj+0x88]` de la función de la tabla funciona (se ejecuta y devuelve el valor puesto).
- El gamma y la matriz del ISP se escriben con un `memcpy` de 96 palabras a `base+0x15300` (SRAM del ISP); la matriz tiene su propio escritor.

### 6.2 Lo añadido: `scripts/gui/min_ss_focal_patch.py` (prototipo, **fuera de toda build**)

Presets `SLW- / SLOW / STD / FAST / FST+` = −2 … +2 pasos sobre el Tv por focal de fábrica, solo en **modo A**, con el **mismo byte de
Backup** `0x1070205`: los índices 0–6 (Off y las seis velocidades fijas) dejan `GetMinSS` intacta y 7–11 son los presets.
Gancho de 4 B en `0x438df2b0`, cueva de 84 B en `0x43fb87e0` (ZONA_G18, tras la de Min.SS, a cero en fábrica). Pruebas con la
función **real**: Off y fijas = fábrica; los cinco presets = base −0x200 … +0x200 para 24–600 mm; P/S/M sin cambio; y la cueva
de la decisión trata 7–11 como Off (convivencia). Nada de esto entra en `build_cfw` ni tiene fila de menú.

| FL | fábrica | SLW- | SLOW | STD | FAST | FST+ |
|---|---|---|---|---|---|---|
| 24 | `1600` | `1400` | `1500` | `1600` | `1700` | `1800` |
| 100 | `16aa` | `14aa` | `15aa` | `16aa` | `17aa` | `18aa` |
| 200 | `17aa` | `15aa` | `16aa` | `17aa` | `18aa` | `19aa` |
| 600 | `1900` | `1700` | `1800` | `1900` | `1a00` | `1b00` |

### 6.3 Cuál es mejor, y para qué

| Criterio | Nuestra: suelo en la decisión (`min_ss_patch`, `0x437b0754`) | `GetMinSS` (prototipo / repo de referencia) |
|---|---|---|
| Qué cambia | El suelo `[AE+0x38]` que lee la decisión del par (SS, ISO), una vez por foto | El Tv mínimo que `GetMinSS` entrega a los 6 constructores de la línea de programa |
| Dependencia de la focal | **Ninguna**: solo velocidades fijas | **Sí**: lee la focal y la tabla de Sony |
| Presets estilo A6300 (`SLW-…FST+`) | No se pueden expresar | Sí (±1/±2 pasos) |
| Comportamiento al topar el ISO máximo | Medido en QEMU y visto por el usuario en cámara: con la 4.35 `L` manda siempre (el ISO sube al techo y la toma se subexpone) | **Sin medir**: depende de cómo la línea de programa use el mínimo |
| Modos que afecta | A y M (la decisión recibe el modo) | Solo A (la cueva lo comprueba), pero el gancho vive en una función con 6 llamadores |
| Prueba | Unicorn con la decisión real + QEMU con la serie de AE + cámara del usuario (E2) | Unicorn con `GetMinSS` real; el repo de referencia dice haberlo probado en cámara |
| Riesgo | Conocido (4.30–4.35 iteradas) | Nuevo: el Tv pasa por los 6 constructores y no sabemos cuáles consumen el mínimo |

**Veredicto.** Para **velocidades fijas**, la nuestra es mejor: está medida en QEMU y en cámara y controla qué pasa al topar el ISO.
Para **presets por focal**, solo sirve la de `GetMinSS`: nuestra decisión no ve la focal. Lo razonable es **mantener las dos**:
fijas en la decisión y presets en `GetMinSS`, como ya permiten los índices 0–6 y 7–11 del mismo byte. Falta antes (a) la fila de menú
con las cinco opciones, (b) comprobar en una cámara, con tu autorización, que el efecto es el de la tabla y qué hacen P y S,
y (c) decidir si al topar el ISO el mínimo debe ceder (comportamiento «blando» de Sony) o no; **NO_VERIFICADO**.

### 6.4 Lo que no se añadió, y por qué

- **PhotonBin 6MP**: el enganche (`libmpr.so+0x381a18`) es real, pero hace falta compilar C para ARM (aquí no hay `arm-*-gcc`; solo
  `clang`), una cueva en `libHapiLib.so` y otra en `libmprdummy.so`, y el emulador no escribe RAW por esa vía. Sin banco de pruebas no
  se integra. MIT (© ivica00): reutilizable cuando haya cómo medirlo.
- **Gamma y matriz del ISP**: nuestro Film aplica la receta por la ruta del PP (`SetDAEParam`, D-08) y la de ellos escribe la SRAM
  del ISP directamente. Ambas terminan en el ISP; cuál da mejor resultado solo lo dice una cámara. El emulador no ejecuta el ISP
  (el inventario de MMIO no tiene ningún acceso a `0xF3215xxx`).
- **OpenFilm6K, Frame Lab, RevA6000mp**: GPL-3.0, no se copian; sin utilidad directa para el CFW ni el emulador.

### 6.5 Repo aparte GPL-3.0: `nicolvus/a6000-extras-gpl` (privado)

Lo que no puede vivir aquí (MIT) por derivar de GPL-3.0, o que se quería probar aparte, está en <https://github.com/nicolvus/a6000-extras-gpl>
(commit `fde2989`, 93 pruebas): los **dos Min.SS** (el suelo fijo de la decisión y los presets por focal sobre `GetMinSS`, que comparten el
byte de Backup `0x1070205` con índices 0–6 y 7–11), las **34 películas de OpenFilm6K** con su lector de `.cube` (probado con las 29 LUT
reales) y **PhotonBin 6MP** (MIT, vendorizado; el payload ARM se compila con `clang` + `ld.lld` y mide 2078 B en una cueva de 2312 B).
Hallazgo: **siete LUT de OpenFilm6K llevan basura de `adb`/`dd`** pero tienen los datos completos. Sigue sin medirse nada en cámara.
