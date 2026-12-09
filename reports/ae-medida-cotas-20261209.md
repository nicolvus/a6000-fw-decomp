# La AE en la máquina completa: quién escribe sus cotas de Tv, qué deja QEMU y el modelo 206 (09-12-2026, sesión F)

Rama `cfw/422-integrado` (`work/camara-integrado`). Motor: `~/.cache/a6000-emu/emu-fidelidad/a6000-qemu`
(parches 1xx–205 + **206** de esta sesión), enlazado como `~/.cache/a6000-emu/maq-pruebas`; NAND sellada de la
4.34 (`build/emu434/usb/escalera.nand`, copiada por sesión); escena `build/emu434/ae-med/escenas/clara.png`
(Y medio 188, luma lineal media **0,5276**); dial **A** (`mode-dial=5`). Sin cámara física, sin flasheo, sin SWD.
**QEMU apagado al terminar** (`{"cmd":"parar"}` → 0 procesos `qemu-*`).

Continúa `reports/ae-tope-y-palancas-20261209.md` y contesta su objeción: *el techo de ≈1 s lo escribe alguien
del firmware; ¿quién, y de qué ajuste o tabla sale?*

## 0. Resumen medido

| Pregunta | Respuesta (evidencia) |
|---|---|
| ¿Quién escribe `[sl+0x38]` y `[sl+0x3A]` (`sl = *(0x43EAE26C)`)? | **La función `0x438358F4`**, que **copia** los dos campos de otro tramo del mismo objeto: bytes `0x43835940–0x4383595E` → `ldrh.w lr,[r3,#0x14c]` / `ldrh.w r1,[r3,#0x14e]` / `strh.w lr,[r4,#0x38]` / `strh r1,[r4,#0x3a]`, con `r3 = r4 + idx` (§1) |
| ¿De qué ajuste o tabla salen? | **De ninguno de los dos**: no hay tabla estática (los 4 B `0A 00 15 10` no aparecen en `av-cam.bin`) y **no es un ajuste del Backup**. En el emulador el origen (`[obj+0x14c]`/`+0x14e`) vale **0x0000**, así que la copia no puede haber producido 0x0A00/0x1015 |
| Entonces, ¿de dónde salen los valores del emulador? | **De la DDR restaurada** del arranque en caliente: (a) la imagen del `av-cam` tiene **ceros** en `0x43F72502`; (b) a los ~12 s de una QEMU nueva (PC en el kernel `0x40049e9c`) los dos campos ya valen `0x0A00`/`0x1015`; (c) dos **watchpoints de hardware** sobre ellos, armados en ese momento, **no disparan** en todo el arranque hasta la pantalla de disparo (§1.2) |
| ¿Y `[arg3+0x1A]`/`[arg3+0x1C]` (el `min(r6,[sl+0x3a])` que también tope)? | `arg3 = 0x4383fb6c(...) + 8` = **`0x43EA5B54`** (o sea el objeto `0x43EA5B4C`, +0x22/+0x24). Se **recalcula en cada disparo**: con el modelo sirviéndolas por *poke*, la decisión siguió leyendo `0x0A00`/`0x1095` (§2) |
| ¿La medida llega ya a la decisión? | **Sí**: con el modelo y `k=113` la decisión entra con `r1 = 0x15E6` (`ENTRA … r1=15e6`, `build/emu434/ae-m1/re-arg3.log`) y el objeto tiene `+0x38=0x0B08`, `+0x3A=0x1BF7` (servidos) |
| ¿Sale ya el par de la escena clara con Ev100 9,52? | **Todavía no medido de punta a punta**: con las cotas por *poke* la decisión devolvió `out0=0x1095` (el tercer tope, `[arg3+0x1c]`). El 206 añade la **ventana** sobre `0x43EA5B4C+0x22/+0x24` (la única forma de que el valor del modelo gane, §2) y compila, pero la corrida que la mide no llegó a completarse (§5) → **NO_VERIFICADO** |
| Min.SS con ISO AUTO | **Causa en bytes y arreglo hecho en el CFW**: el guardián del eje ISO abandonaba `L`; con ISO AUTO el eje llega al techo y la fila quedaba en nada, con ISO 25 600 fijo el eje no se mueve y nunca saltaba. Arreglado y con prueba (§4) |

## 1. Quién escribe las cotas: la copia `0x438358F4`

### 1.1 Los bytes

```
0x43835940: b3f85021  ldrh.w r2, [r3, #0x150]
0x43835944: b3f84ce1  ldrh.w lr, [r3, #0x14c]      ; Tv mínimo (suelo) del registro elegido
0x43835948: b3f84e11  ldrh.w r1, [r3, #0x14e]      ; Tv máximo (techo)
0x4383594c: a287      strh   r2, [r4, #0x3c]
0x4383594e: d3f85421  ldr.w  r2, [r3, #0x154]
0x43835952: 93f85931  ldrb.w r3, [r3, #0x159]
0x43835956: a4f838e0  strh.w lr, [r4, #0x38]       ; ← el suelo que lee la decisión
0x4383595a: 6187      strh   r1, [r4, #0x3a]       ; ← el techo que lee la decisión
0x4383595c: 2264      str    r2, [r4, #0x40]
0x4383595e: 84f84430  strb.w r3, [r4, #0x44]
```

`r4` es un **argumento de pila** (`0x43835902: 94e81009 ldm.w r4,{r4,r8,fp}`), no se deduce de
`*(0x43EAE26C)`; por eso un barrido de escrituras a través de ese puntero no la encuentra. Barrido propio
(`build/emu434/ae-re/re/got_xrefs.py`, 298 escrituras resueltas por GOT, 11 a través de `0x43EAE26C`): ninguna
toca `+0x38`/`+0x3A`.

### 1.2 En el invitado: los valores son DDR restaurada

| Medición | Resultado |
|---|---|
| Imagen `av-cam.bin` en `0x43F72502` | **cero** (0x40 B a cero) |
| QEMU recién arrancada (t≈12 s, PC `0x40049e9c`, kernel), PA `0x83F7253A`/`0x83F7253C` | **`0x0A00` / `0x1015`** (`build/emu434/ae-re/re/wpboot.log`) |
| Dos watchpoints de hardware en esos PA, desde ese instante hasta la pantalla de disparo | **0 disparos** (ídem) |
| Origen de la copia en el invitado: `[obj+0x14c]`, `[obj+0x14e]` | **`0x0000`, `0x0000`** (lectura por API, `build/emu434/ae-re/`) |

Conclusión: en el emulador la copia **no corre** y los dos campos son lo que dejó la corrida que selló la NAND.
Es la misma clase de fallo que el `F--`: un valor que la cámara calcula y el emulador no publica.

## 2. El segundo tope: el tramo de la línea de programa

`0x4383ff80: add.w r2, r6, #8` pasa como `arg3` el objeto de la AE + 8; la decisión lee
`[arg3+0x1a]`/`[arg3+0x1c]` (`0x437b0634`/`0x437b0636`) y termina en
`r7 = max(r7, min(r6, [sl+0x3a]))` (`0x437b0754`–`0x437b076e`). Medido en marcha con un breakpoint en la
entrada de la decisión (`build/emu434/ae-m1/re-arg3.log`):

```
ENTRA r0=1 r1=15e6 r2=0x43ea5b54 r3=0x43ea976c
ARG3_1a=a00 ARG3_1c=1095
```

Es el objeto **`0x43EA5B4C`** (el que devuelve el getter `0x4383fb6c`; entrada `0x44022648` de la GOT
`0x4401eee4`, comprobada en marcha). El modelo lo sembró por *poke* (`build/emu434/ae-m1/vm/qemu.log`: traza
`ae-pl` con `0x44022648 → 0x43EA5B4C`) y **el invitado lo reescribió**: la decisión siguió leyendo
`0x0A00`/`0x1095`. Por eso el 206 los sirve como **ventana de memoria** (como el 204 con el presupuesto), que
gana en la lectura.

## 3. Qué modela el 206 (`scripts/emu_pruebas/parches/206-medida-ae-cotas.patch`)

Todo **apagado por omisión**; se enciende con `arranca_ae.sh`:

| Palanca | Qué hace |
|---|---|
| `medida-ae=on`, `medida`/`escena` | la salida de la medida desde la luma **del mismo PGM que ve el `lv-source`** (`$D/vm/sensor.pgm`), Tv = `0x1000 + 256·log2(k·L)` |
| `medida-ae-k=113` | calibración de la escala absoluta (**NO_VERIFICADO**, §4) |
| `medida-ae-suelo=0x0B08`, `medida-ae-techo=0x1BF7` | cotas de Tv del modelo: 30 s … 1/4000 (rango de la A6000). Poke del suelo/techo en `[sl+0x38]`/`[sl+0x3A]` **y** ventana de 2 B en `[0x43EA5B4C+0x22]`/`[+0x24]` |
| `medida-ae-pl=on` | instala esas dos ventanas (traza `ae-pl-ventana`) |
| `medida-ae-fijo`, `ae-fijo`, `ae-escena` | las del 205, sin cambios |

Medido: la ventana se instala (`cxd_opd_medida … ruta=ae-pl-ventana escala=1139432268 cuenta=2824 suma=7159`,
`build/emu434/ae-m2/vm/qemu.log`) y el kernel avisa `Blocked re-entrant IO on MemoryRegion: cxd90014-opd.ae-pl`
porque el poke de las cotas del mismo objeto se solapa con la ventana — hay que quitar el poke cuando la
ventana está puesta (**pendiente**, §6).

## 4. Min.SS con ISO AUTO (fallo E2): causa y arreglo del CFW

La cueva del gancho (`0x437b0754`) repetía las cuentas de fábrica y **abandonaba** `L` si el eje ISO con `L`
quedaba por debajo de `[sp,#0x10]` = `0x801` (ISO 25 600). Reproducido byte a byte en Unicorn con el estado de
QEMU (`build/emu434/minss/antes-despues.json`):

| Fila | 4.34 (con guardián) `out0`/`out2` | 4.35 (sin guardián) `out0`/`out2` |
|---|---|---|
| Off | `0xa00` / `0x0` | `0xa00` / `0x0` |
| 1/125 | **`0xa00` / `0x0`** (de fábrica) | **`0x16f7` / `0x7ff`** |
| 1/1000 | **`0xa00` / `0x0`** | **`0x19f7` / `0x7ff`** |
| fábrica (sin parche) | `0xa00` / `0x0` | `0xa00` / `0x0` |

Con ISO fijo el eje no se mueve y el guardián nunca saltaba: por eso el usuario veía «con 25 600 sí, con AUTO
no». El tope del eje ISO **ya lo pone el firmware** en `0x437b07be` (`max(r2,[sp,#0x10])`), así que con `L` el
`Sv` sale `0x7ff` (ISO al techo) y la toma se subexpone, que es lo que hace «ISO AUTO Min. SS» de fábrica.
Arreglo: se quitan las tres instrucciones del guardián (`scripts/gui/min_ss_patch.py`, cueva `0x43FB86C0`) y se
reescriben las dos pruebas que fijaban la conducta vieja; **prueba que falla sin el arreglo**:
`tests/gui/test_min_ss_patch.py::test_iso_auto_con_el_iso_en_el_techo_el_limite_manda` (con el guardián:
`AssertionError: ('1/30', 5352)` contra `fabrica`; sin él: 10 pasan, 1 saltado).

## 5. Calibración de `k` y el margen de Ev100

`Ev100 = log2(F²/t) − log2(ISO/100)`, con el par de la decisión: `t = 2^((0x1000−out0)/256)`,
`ISO = 100·2^(out2/256)`.

- Escena clara (`clara.png`, luma lineal media **L = 0,5276**): para que el par caiga en el ancla
  `1_60_r0.ARW` (F3.5, 1/60, ISO 100 ⇒ **Ev100 9,52**) hace falta `out0 − out2 = 0x15E7`, o sea
  **`k = 2^(1511/256)/L = 113`**. Con `k=113` el modelo produce **0x15E6** (medido en `ae-m1`/`ae-m2`).
- La `k=333` de la sesión anterior venía de suponer que el ancla exponía un gris del 18 %; con la escena clara
  del emulador (52 %) eso da `0x1775`. Las dos son la misma incógnita (la escala absoluta) con dos hipótesis
  distintas de escena: **NO_VERIFICADO**.

## 6. Lo que queda NO_VERIFICADO (y qué lo cierra)

| Dato | Por qué no se cierra aquí | Qué lo cierra |
|---|---|---|
| `[sl+0x38]`/`[sl+0x3A]` **en la cámara** | son estado del invitado; el emulador los trae de la DDR sellada | lectura en la cámara en A con objetivo: `*(0x43EAE26C)` → `+0x38`, `+0x3A` (4 B, solo lectura) |
| `[0x43EA5B4C+0x22]/[+0x24]` **en la cámara** (tramo de la línea de programa) | se recalculan por disparo; el valor del modelo es el rango documentado de la A6000 | lectura en A con objetivo e ISO AUTO: `0x4383fb6c(...)` → `+0x22`, `+0x24` (4 B) |
| El par final con la ventana del 206 puesto | la corrida se atascó antes del disparo (la cámara se duerme y el gdbstub quedó tomado) | **quitado el poke** cuando la ventana está puesta (el `Blocked re-entrant IO`), arrancar `ae-m3` y leer `out0`/`out2` en `0x437b07e2`, o el par publicado en `0x43EA5B4C+0x74`/`+0xEC` |
| Escala absoluta `luma → Tv` (`k`) | depende de qué escena se tome como ancla | RAW del ancla (nivel medio del sensor) |
| La serie de Min.SS en QEMU (A+ISO AUTO, Off/1‑125/1‑1000, clara y tenue, ISO 25600, vuelta a AUTO) | no se pudo medir con el par de la escena (§6, tercera fila) | repetirla con el 206 sin el poke |

## 7. Reproducción

```bash
sh scripts/emu_pruebas/prepara_maq.sh
# enlazar los dos nombres al árbol con 206:
B=~/.cache/a6000-emu/emu-fidelidad/a6000-qemu/qemu/build; M=~/.cache/a6000-emu/maq-pruebas/a6000-qemu/qemu/build
ln -sfn $B/qemu-system-arm $M/qemu-system-arm; ln -sfn $B/qemu-system-arm $M/qemu-a6000-audit
sh scripts/emu_pruebas/arranca_ae.sh ae-m3 build/emu434/ae-med/escenas/clara.png 113 \
  "-global cxd90014-opd.medida-ae-techo=0x1BF7 -global cxd90014-opd.medida-ae-suelo=0x0B08 -global cxd90014-opd.medida-ae-pl=on"
```

## 8. Validación

| Qué | Resultado |
|---|---|
| `pytest tests/gui/test_min_ss_patch.py -q` | **10 pasan, 1 saltado** (el del paquete 4.28, sin construir) |
| `ruff check scripts/gui/min_ss_patch.py tests/gui/test_min_ss_patch.py` | limpio |
| `ninja qemu-system-arm` con el 206 | compila y enlaza |
| QEMU al terminar | **0 procesos** |
