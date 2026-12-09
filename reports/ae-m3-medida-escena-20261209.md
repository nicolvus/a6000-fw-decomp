# La AE mide la escena en la máquina completa: la medida, su modelo y Min.SS con ISO AUTO (09-12-2026, sesión G)

Rama `cfw/422-integrado` (`work/camara-integrado`). Motor `~/.cache/a6000-emu/emu-fidelidad/a6000-qemu`
(parches 1xx–**206**, hoy con el *poke* de las cotas quitado), enlazado como `~/.cache/a6000-emu/maq-pruebas`;
NAND sellada de la 4.34 (`build/emu434/usb/escalera.nand`, copiada por sesión); escenas
`build/emu434/ae-med/escenas/{clara,tenue}.png` (luma lineal media **0,5276** y **0,0140**, medidas hoy sobre el
PGM que ve el sensor: `build/emu434/ae-p1-clara-off/vm/sensor.pgm`, `build/emu434/ae-p4-tenue-off/vm/sensor.pgm`);
dial **A** (`mode-dial=5`). Sin cámara física, sin flasheo, sin SWD. **QEMU apagado al terminar** (0 procesos
`qemu-*` vivos). Continúa `reports/ae-medida-cotas-20261209.md` (sesión F) y cierra su §6.

## 0. Resumen medido

| Pregunta | Respuesta (evidencia) |
|---|---|
| ¿La AE mide ya la escena? | **Sí**: en A con la escena clara el par publicado por la decisión es `Tv = 0x15E1` (1/60) y `Sv = 0x0000` (ISO 100) ⇒ **Ev100 9,494** a F3,5 (`build/emu434/ae-m3/serie/clara.json`, paso `00-base`; OCR de la barra en `serie/ocr/00-base.txt`) |
| ¿Cuánto se aparta del ancla `1_60_r0.ARW` (Ev100 9,52)? | **0,026 EV** (margen escrito: **±1/3 EV**) |
| ¿Y la ventana de las cotas del 206, con el *poke* quitado? | Se instala y se lee: `[0x43EA5B4C+0x22] = 0x0B08`, `[+0x24] = 0x1BF7` en cada paso (`serie.json`), y **desaparece** el aviso del kernel: 0 líneas `Blocked re-entrant IO` en todo el log (`build/emu434/ae-m3/vm/qemu.log`; en `ae-m2` había 1, línea 12) |
| ¿Min.SS manda con ISO AUTO? | **Sí, medido en la máquina completa**: clara con `Vel. mín. A` Off / 1/125 / 1/1000 ⇒ `Tv` publicado `0x15E1` / **`0x16F7`** / **`0x19F7`** (`build/emu434/ae-p1/serie-arranques/resultados.json`) |
| ¿Y con ISO fijo 25 600? | **NO_VERIFICADO**: el intento por teclado (`right`, 25×`down`, `ret`) **no cambió** el `Sv` de la decisión (`0x0000` en `ae-p7-clara-iso25600`); no hay id de Backup del ISO localizado (§7) |
| ¿La captura aguanta una serie? | **No**: la **primera** foto de cada arranque sí (`6 de 8` arranques publicaron par), la **segunda** del mismo arranque ya no: 1 de 4 disparos en `build/emu434/ae-m3/atasco/atasco.json` (§6) |

## 1. La cadena de medida, hasta el primer valor que consume la AE

Está resuelta en bytes por las sesiones S89/S120 y la sesión C; lo que sigue está **verificado hoy contra los
bytes del binario** (`analysis/rea-independent/input/av-cam.bin`, base `0x43541000`) o marcado como heredado.

| Paso | Qué es | Dónde (bytes) | Evidencia |
|---|---|---|---|
| 1 | El imager dispara la captura de imagen y el `IDT` calcula los mapas | `IMAGING_CAP` → `KickFOPD` en **`0x43CAdd2D`/`60`/`8F`**; `SyncResMgr` reparte el recurso `RESOURCE_IDT_OPD` (`0x43C9C2FC`, `0x43CB0F3E`); el IDT corre en HS3@CPU0 (`0x43CA12F6`) | `docs/capture/s120-idt-opd.md` §Hallazgos (heredado, no reverificado hoy) |
| 2 | La instancia `[IDT_OPD]` publica los mapas en el bloque **MAP** | `bloque_MAP` `0x43CF2BB6`–`0x43CF2D56`; campos: `miniraw`+0x0C, `shade_map`+0x38, `4cmap`+0x3C, `histmap`+0x40, `summap`+0x44, **`out_opd_cc`+0x48**, **`out_opd_ec`+0x4C**, `input`+0x54 | `analysis/s120_idt_opd/idt_opd.md` §tablas (heredado) |
| 3 | El bloque OPD (`0xF3030000`) custodia la salida del FOPD y publica el destino de la rejilla | `+0x17C0` = dirección de salida del FOPD (`0x9EC00000`, la escribe `0x439739F0`); **`+0x17D4`** = puntero al contexto de resultados (medido en marcha: `0x96580F28`) | `build/emu434/ae-m3/serie/serie.json` (`grid_ctx`); cabecera de `hw/misc/cxd90014_opd.c` |
| 4 | Formato de la rejilla | **9 filas × 11 zonas de 12 B** en `ctx + 0x1EC + fila*0x84 + col*0xC`: `count` u16 @+0, `sum` u32 @+4, tercer u32 @+8 | `OPD_GRID_OFF/ROWS/COLS/STRIDE` en `cxd90014_opd.c:194-197`; disasm del consumidor en `build/emu434/ae-med/re/consumidor_zona.txt` |
| 5 | **Primer consumidor** de la rejilla | **`0x43855C84`**, con un único llamante (`bl` en **`0x43B0C076`**): calcula `(sum/count)>>1` y `tercero>>1` y los deja en `param_3 + 0x4CC + fila*0x84 + col*0xC` | `build/emu434/ae-med/re/xrefs_bl.txt` (1 llamante), `consumidor_zona.txt` (instrucciones) |
| 6 | Lo que la decisión lee | presupuesto **`r1`** (entra por `[estado_AE 0x43F79F94 + 0x154]`, ventana 204) y cotas **`[0x43EA5B4C+0x22]/[+0x24]`** + techo **`[*(0x43EAE26C)+0x38/+0x3A]`** (`sl = 0x43F72502`). Devuelve el par y el llamador lo publica en **`[0x43EA5B4C+0x74]`/`[+0x76]`** | bytes `0x4383FF8E` (`bl 0x437B061C`), `0x4383FF96/92` (`ldrh r3/r2 [sp,#0x48/#0x4a]`), `0x4383FFB6/9E` (`strh r3/r2 [r6,#0x74/#0x76]`), con `r6 = 0x43EA5B4C` |
| 7 | **Cuándo se lee** | la decisión corre **una vez por foto** (0 en vista en vivo, 1 por disparo); el consumidor `0x43855C84` **no corre nunca** en el emulador (0 visitas en ~20 s de vista en vivo + disparo) | `reports/ae-medida-escena-emulador-20261209-c.md` §5 (heredado); confirmado indirectamente: el bloque que la AE copia (`param_2+0x4BC`) sigue a cero |

**Consecuencia para el modelo (lo que se puede modelar y lo que no):** lo verificado es el **formato** de la
rejilla, el **aritmético** del consumidor y **que el consumidor no corre** en QEMU; no está verificado qué
hace la AE con la rejilla entre el paso 5 y el paso 6 (la cadena `param_3+0x4CC → [AE+0x154]` no está leída
instrucción a instrucción). Por eso **el modelo no toca la rejilla**: sirve directamente la salida de la
medida en los dos campos que la decisión lee (parche 204/205), y lo declara.

## 2. Qué deja QEMU hoy en esos sitios

| Sitio | En QEMU | Cómo se ve |
|---|---|---|
| Rejilla del OPD (`R(0x17D4)+0x1EC …`) | **ceros** (8 muestras en 4 s, `count=0 sum=0`), también con el modelo encendido: el depósito del 202 se hace y el invitado lo vuelve a limpiar | lectura por API de `0x96580F28+0x1EC`; traza `cxd_opd_medida … cuenta=1024 suma=3112960` (`build/emu434/ae-m3/vm/qemu.log`) |
| Consumidor `0x43855C84` | **no se ejecuta** | sesión C (§5) — aquí no se pudo repetir por gdb (§6) |
| `[0x43EA5B4C+0x22]/[+0x24]` | con el 206 y `medida-ae-pl=on`: **`0x0B08`/`0x1BF7`** (modelo). Sin la palanca: `0x0A00`/`0x1095` (DDR restaurada, D-43o) | `serie.json` de cada paso; `ae_palancas_205` §tope |
| `[*(0x43EAE26C)+0x38/+0x3A]` | `0x0B08`/`0x1BF7` servidos por *poke* a DRAM (no hay ventana: ese objeto no es región de dispositivo) | `serie.json` (`ae_38`/`ae_3a`) |
| Par publicado `[0x43EA5B4C+0x74]/[+0x76]` | `0` hasta la primera foto; luego `0x15E1`/`0x0000` con la escena clara | `serie.json` (`antes_74_76` y `pl_74`) |

## 3. El modelo y su palanca (lo que cambió hoy)

Palancas (todas **apagadas por omisión**, se encienden en `arranca_ae.sh` / `-global`):
`medida-ae=on` (sirve la salida), `medida=file:…` (la escena), `medida-ae-k=113` (escala), `medida-ae-suelo=0x0B08`,
`medida-ae-techo=0x1BF7`, `medida-ae-pl=on` (ventana de las cotas de la línea de programa).

**Lo que se arregló (falla antes, pasa después).** El 206 sembraba las cotas del tramo de la línea de programa
**por poke** *y* las servía por ventana. El poke caía dentro de la propia región `cxd90014-opd.ae-pl`, que
pertenece al mismo dispositivo, así que el guardián de reentrada de QEMU (`system/memory.c:545`,
`mr->dev->mem_reentrancy_guard`) lo descartaba con `Blocked re-entrant IO on MemoryRegion: cxd90014-opd.ae-pl`
(`build/emu434/ae-m2/vm/qemu.log:12`) y **la decisión seguía leyendo `0x0A00`/`0x1095`**. Se quita el poke
(queda sólo la ventana, que gana la lectura) y con él los dos campos y las dos propiedades que sólo existían
para sembrarlo (`medida-ae-pl-va1/va2`, `ae_pl_trazado`). Prueba que falla sin el arreglo:
`tests/emu/test_ae_cotas_sin_poke.py` — **2 fallan** con el 206 anterior (`re/206-antes-del-arreglo.patch`),
**5 pasan** con el actual (`re/206-despues-del-arreglo.patch`). El motor se recompiló
(`~/.cache/a6000-emu/emu-fidelidad/a6000-qemu/qemu/build/qemu-system-arm`, 06:15).

## 4. La escala `k`: calibración con el ARW y su margen

`Ev100 = log2(F²/t) − log2(ISO/100)` con el par publicado: `t = 2^((0x1000−out0)/256)`, `ISO = 100·2^(out2/256)`.
El modelo mide `Tv = 0x1000 + 256·log2(k·L)`; `k` es la **única incógnita** y se calibra con el ancla:

| Dato | Valor | Evidencia |
|---|---|---|
| Ancla | `1_60_r0.ARW`: **F3,5 · 1/60 · ISO 100** ⇒ Ev100 **9,52** | EXIF leído con `exifread` en `analysis/camera-dumps/20261027-224101-T044-raw-iso100/1_60_r0.ARW` |
| Segundo ancla | `1_30_r0.ARW`: 1/30 ⇒ Ev100 **8,52** (mismo F e ISO) | idem |
| `L` de la escena clara | **0,5276** (1024×683, media 188/255 sRGB ⇒ lineal) | `build/emu434/ae-p1-clara-off/vm/sensor.pgm` |
| `k` que cierra el ancla | `k = 2^((0x15E7−0x1000)/256)/L = **113**` | §5 del informe de la sesión F, recalculado hoy |
| Medido con `k=113` | `Tv = 0x15E1` ⇒ **Ev100 9,494** (Δ 0,026 EV) | `build/emu434/ae-m3/serie/clara.json` |

**Margen escrito: ±1/3 EV.** Con la escena clara el par cae a 0,026 EV del ancla, holgado. Lo que **no** se
puede cerrar con dos anclas que distan 1 EV entre sí (9,52 y 8,52, mismo objetivo y mismo ISO) es la escala
absoluta: las dos no pueden ser la exposición medida de la misma escena, así que la incertidumbre de `k` es
**≥1 EV** y se marca `NO_VERIFICADO` (§7). Comprobación de consistencia del barrido T044 (misma luz, Tv
manual en pasos de 1/3 EV): el nivel lineal del RAW sigue a `1/t` en la zona no recortada — 0,0337 (1/8) →
0,0239 (1/13) → 0,0137 (1/30) → 0,0105 (1/60) con un suelo de ≈0,0078 —, o sea que el RAW **no** está
expuesto «a derechas» en las tomas largas y por eso el nivel del RAW no sirve como ancla de gris (se descartó
la hipótesis de 18 %, que daría `k≈5714` y +5,6 EV).

## 5. Medición: la AE y Min.SS, en A con ISO AUTO

Un punto por **arranque** (la captura sólo da una toma, §6). `Vel. mín. A` = Backup `0x1070205` (Off=0,
1/125=3, 1/1000=6, leído de vuelta tras escribirlo).

| Punto | Escena (`L`) | Min.SS | `Tv` publicado | `Sv` | Ev100 | Lectura |
|---|---|---|---|---|---|---|
| `ae-p1-clara-off` | clara (0,5276) | Off | `0x15E1` = 1/60 | 0 | **9,494** | la escena manda; **Δ 0,026 EV del ancla** ✔ |
| `ae-p2-clara-125` | clara | 1/125 | **`0x16F7`** = 1/125 | 0 | 10,58 | **el suelo muerde**: +1,09 EV de Tv, sin ISO que compense (subexpone) |
| `ae-p3-clara-1000` | clara | 1/1000 | **`0x19F7`** = 1/1000 | 0 | 13,58 | muerde: +3 EV |
| `ae-p4-tenue-off` | tenue (0,0140) | Off | `0` | 0 | — | **no publicó par**: la toma no llegó a la decisión (NO_VERIFICADO) |
| `ae-p5-tenue-125` | tenue | 1/125 | `0x16F7` | 0 | 10,58 | muerde |
| `ae-p6-tenue-1000` | tenue | 1/1000 | `0x10A4` = 1/1,9 | 0 | 4,255 | **no muerde**: es el valor de la escena (`0x1000+256·log2(113·0,0140) = 0x10A9`), NO_VERIFICADO |
| `ae-p7-clara-iso25600` | clara | Off | `0x15E1` | **0** | 9,494 | el ISO **no** cambió: el `Sv` de la decisión sigue siendo ISO 100 |
| `ae-p8-clara-isoauto` | clara | Off | `0x15E1` | 0 | 9,494 | idem (no distingue «ya era AUTO» de «no cambia») |

Evidencia: `build/emu434/ae-p1/serie-arranques/resultados.json` (+ `puntos.json`), OCR por punto en
`build/emu434/ae-p*/serie-arranques/` y `pantalla-NN-*.png`. Escenas: `build/emu434/ae-med/escenas/`.

**Lo que esto dice y lo que no.** Dice que con ISO AUTO la fila «Vel. mín. A» **sí** manda en la máquina
completa (el fallo E2 no se reproduce con los bytes de la cueva que lleva esta NAND: comparados hoy con
`min_ss_patch.cueva()` son **idénticos**, 288 B, `build/emu434/ae-m3/re/`), y que el par sigue a la escena
cuando la fila está en Off. No dice nada todavía sobre el **ISO fijo 25 600** (§7) ni cierra la escena tenue
(1 de 3 arranques coherente).

## 6. El atasco de la captura (acotado)

| Medición | Resultado | Evidencia |
|---|---|---|
| ¿Cuántas tomas por arranque? | **1**. Serie de 6 disparos en la misma sesión: el 1.º publica par (`0x15E1`), del 2.º al 6.º **no cambia nada** | `build/emu434/ae-m3/atasco/atasco.json` |
| ¿Se congela la cámara? | Sí: dos capturas de pantalla separadas 3 s con el **mismo hash** desde el 2.º disparo, y el anillo `ulog` **deja de crecer** en `00115.9 s` | `atasco.json` (`pantalla`), `{"cmd":"ulog"}` |
| ¿Está colgado el kernel? | **No**: CPU0 en el reposo del kernel (`R15=0x40049E9C`, `{"cmd":"pc"}` = `1074044572`) ⇒ ningún hilo listo: alguien espera un evento que no llega | `{"cmd":"pc"}`, `info registers` |
| ¿Es del modelo? | **NO_VERIFICADO**: el brazo de control sin palancas se lanzó dos veces y las dos murió antes de medir — primero por el evento de traza (D-43r) y después por un `listo` que se comió el arranque (§7) | `build/emu434/ae-arm{A,B}/srv.log` |
| ¿Y en un arranque limpio? | La **primera** foto funciona: 6 de 8 arranques publicaron par | `resultados.json` (p1,p2,p3,p5,p6,p7,p8) |

Cómo se sigue: con el marcador `ae-fijo` (palanca 205) alternando `0x1400`/`0x1500` por disparo —el par tiene
que seguirlo— y el mismo guion sin palancas de modelo (brazo B); si el atasco también aparece sin el modelo,
es del emulador y no del 206.

## 7. Lo que queda NO_VERIFICADO (y qué lo cierra)

| Dato | Por qué no se cierra aquí | Qué lo cierra |
|---|---|---|
| Escala absoluta `k` | dos anclas que distan 1 EV (9,52 / 8,52) con el mismo F e ISO; el nivel del RAW de esas tomas no es de exposición correcta | una toma en **A con ISO AUTO** de una escena de brillo medido + el `Tv/ISO` que elige la cámara; o la lectura del objeto de la AE con la rejilla llena |
| `[*(0x43EAE26C)+0x38]/[+0x3A]` y `[0x43EA5B4C+0x22]/[+0x24]` **en la cámara** | son estado del invitado; el modelo usa 30 s…1/4000 (rango de la A6000) | lectura de 8 B en A con objetivo (sólo lectura) |
| ISO fijo 25 600 y vuelta a AUTO | el teclado no cambia el `Sv`: `right` + 25×`down` + `ret` deja `0x0000` | el id de Backup del ISO (barrido del hueco) o navegar el menú con OCR fiable |
| Escena tenue | 1 de 3 arranques coherente: en `p6` el par es el de la escena, como si la fila no se hubiera leído (¿el userland reescribe el Backup después de `pon_en_ram`?) | repetir los tres puntos con la escritura del Backup verificada justo antes del disparo |
| Atasco: ¿del modelo o del emulador? | falta el brazo de control | §6 |
| `cxd_sa_command` | **enabling ese evento mata QEMU**: el invitado se apaga en frío a los pocos segundos (`build/emu434/ae-armA/vm/qemu.log`) | no usarlo; si se necesita, mirar el formato del evento (`source %c`) |

## 8. Reproducción y validación

```bash
sh scripts/emu_pruebas/prepara_maq.sh
B=~/.cache/a6000-emu/emu-fidelidad/a6000-qemu/qemu/build; M=~/.cache/a6000-emu/maq-pruebas/a6000-qemu/qemu/build
ln -sfn $B/qemu-system-arm $M/qemu-system-arm; ln -sfn $B/qemu-system-arm $M/qemu-a6000-audit
# un punto:
sh scripts/emu_pruebas/arranca_ae.sh ae-m3 build/emu434/ae-med/escenas/clara.png 113 \
  "-global cxd90014-opd.medida-ae-techo=0x1BF7 -global cxd90014-opd.medida-ae-suelo=0x0B08 -global cxd90014-opd.medida-ae-pl=on"
python3 scripts/emu_pruebas/ae_serie.py ae-m3 --plan build/emu434/ae-m3/plan-prueba.json
# la serie (un arranque por punto):
python3 scripts/emu_pruebas/ae_serie_arranques.py --puntos build/emu434/ae-m3/puntos.json
# el atasco:
python3 scripts/emu_pruebas/ae_atasco.py ae-m3 --fotos 6 --espera 12
```

| Qué | Resultado |
|---|---|
| `pytest tests/emu/test_ae_cotas_sin_poke.py tests/emu/test_ae_palancas_205.py tests/gui/test_min_ss_patch.py -q` | **20 pasan, 1 saltado** |
| `test_ae_cotas_sin_poke.py` con el 206 anterior | **2 fallan** (los dos del poke) |
| `ruff check` de los guiones y la prueba nuevos | limpio |
| `ninja qemu-system-arm` con el 206 sin poke | compila y enlaza |
| QEMU al terminar | **0 procesos** `qemu-*` vivos |
| Commits locales (sin push) | `camara-integrado` **f7f9320a**; `auditoria-427-codex` **3c3cb5a3** (parches 204–206 + D-43q/r/s) |
