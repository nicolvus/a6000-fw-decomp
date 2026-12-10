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
| tabla FL→Tv de ~26 tramos, `0x1000…0x1a00`, «≈ 1/FL» | **medida**: pares (umbral, Tv) en `0x43bf433c`: 1→`0x1000`, 30→`0x1500`, 60→`0x1600`, 125→`0x1700`, 250→`0x1800`, 500→`0x1900`, 800→`0x19aa` |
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
