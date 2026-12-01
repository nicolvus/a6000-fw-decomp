# Tema 60 — El patrón de sellado del PC (T53-3): censo campo a campo y veredicto

| | |
|---|---|
| Caso | EMU-WBI-100 / CAM-418 · estático sobre volcados y firmware, **sin cámara, sin QEMU, sin compilar** |
| Fecha | 01-12-2026 |
| Encargo | T53-3: qué difiere en el sello entre cámara y PC más allá de GIC `save[5]`, y qué determina que `LC start.` caiga +1 474 ms después de `ACT_ALL` con sello del PC y −926 ms antes con sello de cámara |
| Estado | **CERRADO EN NEGATIVO**: ningún campo del sello, aparte de `enable[5]`, difiere y sea consumido al reanudar. La única diferencia de *estado* que queda (`cp_backup`) **no es del sellado**: viaja en la imagen `av-cam.bin` que instala el paquete |
| Fuentes propias (bytes) | `firmware/extracted/fw321/…/dev/nflasha5` (WBI1 real de fábrica, 42 293 120 B), `analysis/rea-independent/input/av-cam.bin` (11 427 236 B, sha256 `b60c845c…e56bb9`), `liro.ko` (sha256 `7b108680…7ab2d4`), `analysis/session18/codex-g/oss-linux/…/mach-cxd90014/` |
| Fuentes citadas | temas 13 (contexto de CPU), 22 (GIC), 43 (§1 secciones, §0.3 puerta), 52 (§2 celdas, §3), 54 (§2 tabla, §3, §4, §5), 48 (punto de sellado), 09 (RAM) |
| Entrega | este informe. **Ningún parche** (no hay corrección de sellado que aplicar), ningún test nuevo (los datos que faltan son binarios, no código), `docs/PENDIENTES.md`/`tablero.md`/`TRASPASO.md` intactos |
| Cámara | **no se ha tocado** |

Etiquetas: **MEDIDO** · **VERIFICADO EN BYTES** (fichero/offset/hash) · **INFERIDO** (de dónde) · **HIPÓTESIS** (cómo se probaría).

---

## 0. Respuesta corta

1. **No hay un patrón de sellado del PC que explique la fase del LC.** El censo campo a campo deja el sello
   **agotado**: los tres sellos que existen (fábrica 3.21, cámara 4.11, PC 4.20) llevan **la misma cobertura** de
   RAM, **el mismo contexto de CPU** salvo las 4 palabras dinámicas ya explicadas y **el mismo bloque de GIC**
   salvo `enable[5]`. **MEDIDO** (§2-§4).
2. **Nuevo, byte a byte**: el WBI1 de fábrica (`nflasha5` del actualizador) es el único sello que queda en disco
   y se ha diseccionado entero: cabecera de 11 campos, **1 164 secciones**, tabla en `0x284C600`, **42 236
   páginas (165,0 MiB)**, 1 123 rangos. Con él se cierran como candidatos el contexto de CPU, el bloque del GIC
   (154 palabras) y las palabras de control del kernel. **VERIFICADO EN BYTES** (§2, §4).
3. **El sello no contiene el estado que decide la fase**: el carril ORIL (`0x834C0000-0x84141000`), los anillos
   `boottime`/`klog` (`0x834C0000`/`0x834E0000`) y `Backup` (`0x82EC0000`) tienen **0 bytes sellados** en el
   WBI1 de fábrica. No es un hueco del volcado: es que el sellador **no los sella**. **VERIFICADO EN BYTES**
   (§2.4), coherente con lo citado de los temas 43/54 para los otros dos sellos.
4. **La única diferencia de estado que queda es `cp_backup`** (copia de av-cam que `liro.ko` guarda al suspender
   y restaura al reanudar, 1,4 MB). Dentro de ella, lo único identificado son **las 16 celdas** del tema 52
   (`0x43FB0314 + 0x1020·i` y su copia `0x4402E214 + 0x1020·i`). **Estas celdas caen dentro de la región
   `0x43FAE300-0x43FB643B` (33 084 B), que en la imagen de la cámara está a CERO** — los 33 084 bytes, cero no
   nulos (**VERIFICADO EN BYTES**, §4.4). Luego su contenido no lo pone el sello: lo pone la **imagen
   `av-cam.bin` del paquete** (en el 4.20 es una tabla de 8 estructuras de `0x1020` B más su tabla de punteros
   en `0x440014B0`, también a cero en la de la cámara según el tema 54 §5).
5. **El único patrón de sellado del PC demostrado sigue siendo el del tema 22**: la foto se tomó con un trabajo
   del LDEC **en vuelo** (`ldec.ko`/`lld.ko` no llegaron a `disable_irq(171/172)`), de donde `enable[5] =
   0xe0001c03`. Es un defecto **vivo del modelo**, lo corrige el parche `122` y su efecto sobre la fase está
   **medido nulo** (tema 54 §3, filas 6-7). **MEDIDO** por el tema 22, citado aquí.
6. **El desfase tampoco sigue a la app**, y esto lo mide el tema 62 (§3): en los **4 ciclos** de la 4.19/4.20
   `LC start.` cae a `Kernel Jump`+**2 124,63 ms** con amplitud **0,063 ms**, mientras `ACT_ALL` varía 203 ms
   (de +448,0 a +650,7) ⇒ el ancla es la **reanudación** y el escalón entre familias es un **retardo fijo de
   ≈2 s**, no un cambio de camino de despacho. Es un número, no una palabra: encaja con lo que se concluye aquí
   (no viaja en el sello) y refuerza el veredicto. **MEDIDO** (citado).
7. ⇒ **No hay corrección de sellado para el criterio 2.** Corregir el sello no mueve `LC start.`; lo que queda
   es (a) la imagen del CFW (T54-3), (b) el retardo de ≈2 s del *resume* (T62, T54-1) y (c) el modelo/aritmética
   (T56-1). La §6 describe la única corrección de sellado que sí tiene mecanismo detrás —y que ya está escrita:
   `122`— y un **criterio de fidelidad** para que un sello así no vuelva a pasar.

---

## 1. Qué hay en disco y qué no (límite duro, leer antes de creerse nada)

El repo de trabajo **no tiene** los volcados con los que se midieron los temas 43/52/54:

| falta | lo citaban | consecuencia |
|---|---|---|
| `analysis/camera-dumps/20261128-411-wbi1/part00..07.bin` | tema 13/43/52/54 | no puedo re-leer el sello de la cámara |
| `analysis/camera-dumps/20261128-411-bis/bt-encendio.bin`, `…-419-reflash`, `…-420-instalacion` | tema 53/54 | no puedo re-medir los anillos |
| `build/wbi_propio/cfw-4{19,20}-sellada-pc-a5/…/firmware_packed.dat`, `…/candidato-bis-411`, `…/lista-412` | temas 03/11/30/43/52/54 | no puedo re-leer el sello del PC |
| `scripts/gui/build_package_wbi_propio.py` (el sellador del PC) | BRIEF §"Dónde está todo" | no puedo leer **cómo** sella el PC |
| `dev_nflasha.bin` de la cámara | TRASPASO | — |

Lo que **sí** hay, y es lo que se usa aquí: el **WBI1 real de Sony** (`fw321/…/dev/nflasha5`, el sello de
fábrica del 3.21), la **imagen de av-cam de la cámara**, `liro.ko` con símbolos, los **fuentes OSS de Sony**
(`mach-cxd90014/`), el kernel `vmlinux.bin` y los números ya medidos en los informes citados. Los valores de
cámara y de PC de las tablas de §3 van **marcados como citados**: no los he vuelto a medir.

---

## 2. El esquema del sello, medido en el WBI1 de fábrica

### 2.1 Cabecera (44 B, `WbiHeader` de `references/fwtool/fwtool/sony/wbi.py`) — **VERIFICADO EN BYTES**

| `+` | campo | valor | lectura |
|---:|---|---|---|
| 0x00 | magic | `WBI1` | leído |
| 0x04 | numSections | `0x48C` = **1 164** | coincide con lo que cuenta `docs/boot-and-recovery.md` |
| 0x08 | flag | `0x9` | bit 0 = comprimido (lo único que usa fwtool); bit 3 sin documentar |
| 0x0C | resumeVector | `0x800523BC` | dentro de `cxd90014_cpu_resume` (tema 13: `0x400523cc` VA) |
| 0x10 | version | `0x20060224` | la que exige fwtool |
| 0x14 | sectorSize | `0x200` | cabecera útil = `0x40000` (se saltan 511 sectores vacíos) |
| 0x18 | dataSize | `0x0280C600` | 41 993 728 B de flujo lz77 |
| 0x1C | kernelStart | `0` | el kernel va como una sección más, no por este campo |
| 0x20 | kernelSize | `0` | ídem |
| 0x24 | kernelChecksum | `0x0F0F0F0F` | centinela de «no hay imagen de kernel aparte» |
| 0x28 | oDataSize | `0x0A4FC000` = 172 998 656 | **165,0 MiB**; cuadra con la suma de `osize` de las 1 164 secciones |

Tabla de secciones: `0x40000 + 0x0280C600 = 0x284C600`; 1 164 × 32 B = `0x9180`; fin de fichero `0x2855780`
= tamaño real **exacto**. Cada descriptor son 8 palabras `{addr, size, checksum, flag, osize, virt, pad,
metaChecksum}`; `addr` es **PA** (`0x80028000` en la primera) y `virt` la VA a la que el cargador la mapea
(`0x40028000` para DDR, `0xCCCE0000` para las zonas de DSP). **VERIFICADO EN BYTES**

### 2.2 Cobertura y troceado

* 1 164 secciones → **1 123 rangos** tras fusionar contiguas; **42 236 páginas de 4 KiB (165,0 MiB)**.
  Cita de los otros dos: 4.11 = **970 secciones / 42 496 páginas**; 4.20 = **1 007 / 42 467** (tema 43 §1).
  ⇒ los tres sellos cubren **lo mismo** (±260 páginas, 1 %); el número de secciones sólo cambia por el
  **troceado** (36-44 páginas por sección). **INFERIDO** de las tres cifras.
* `osize` entre `0x1000` y `0xE0000`; **no** hay cuantización fija (hay 0x1000, 0x15000, 0x1D000…), así que el
  troceado es del sellador, no del formato. `flag` = 0 en las 1 164; `checksum` y `metaChecksum` **no nulos en
  las 1 164** ⇒ la integridad es por sección y cualquier sellador la recalcula: **no es un campo de estado**.

### 2.3 Qué áreas son «ventana de sello»

Las direcciones cuadran con la lista `wbimem=` de la cmdline del arranque en caliente
(`sony_a6000.c:189-198`, `probe/loader.sh`): `0x80021000` (hand-off, 4 KiB), `0x80028000+`, `0x82D90000`,
`0x82EAE000`, `0x82FC0000`, `0x8E680000`, `0x8F708000`, `0x9334F000`, `0x93383000`, `0x933AD000`, `0x96083000`,
`0x96600000`, `0x96800000`. Comprobado ventana a ventana: `0x82FC0000..0x834C0000` = **0x500000 B sellados
exactos**, que es `wbimem=0x500000@0x82FC0000`. **VERIFICADO EN BYTES**

### 2.4 Qué queda FUERA del sello (esto es lo que cierra T53-3)

| zona | PA | bytes sellados | por qué importa |
|---|---|---:|---|
| carril ORIL de av-cam | `0x834C0000-0x84141000` | **0** | aquí viven `av-cam.bin` (`0x83541000`), su `.data` y las 16 celdas |
| anillo `boottime` | `0x834C0000` | **0** | se rehace en cada arranque; no viaja |
| anillo `klog` | `0x834E0000` | **0** | ídem |
| `Backup` (RAM) | `0x82EC0000` | **0** | el tema 06 ya vio que no persiste |
| `warm.mem_work` | `0x9C000000` | **0** | área de trabajo del propio sellador |
| buffer de compresión | `0x5D000000` | **0** | ídem |

⇒ **el sello no puede llevar el estado de av-cam más que por la copia `cp_backup` que hace `liro.ko`**, que sí
está en RAM del kernel (sellada). Coincide con lo citado para el 4.11 y el 4.20 (temas 43 §0.1 y 54 §4:
«ninguna sección lo pisa»), y ahora está medido también en el sello de fábrica.

---

## 3. Tabla campo / valor / efecto

Columnas: **F** = WBI1 de fábrica 3.21 (medido por mí, salvo donde diga «citado»); **C** = cámara 4.11
(citado, tema que se indica); **P** = PC 4.19/4.20 (citado). «Efecto» = qué cambia al reanudar **en la fase del
LC**, que es la pregunta de T53-3.

### 3.1 Cabecera del WBI1

| campo | F | C | P | efecto |
|---|---|---|---|---|
| magic / version / sectorSize | `WBI1` / `0x20060224` / `0x200` | igual | igual | ninguno: si no cuadra, no arranca |
| `flag` | `0x9` | — | — | ninguno (bit 0 = comprimido) |
| `resumeVector` | `0x800523BC` | igual (tema 13) | igual | fija la entrada del `cpu_resume`; igual en los tres |
| `numSections` | 1 164 | 970 | 1 007 | **ninguno**: es troceado (§2.2), la cobertura es la misma |
| `oDataSize` | 165,0 MiB | 166,0 MiB | 165,9 MiB | ninguno (1 % de diferencia = páginas nulas elididas) |
| `kernelStart/Size` | 0 / 0 | 0 / 0 | 0 / 0 | ninguno |
| `kernelChecksum` | `0x0F0F0F0F` | igual | igual | ninguno (centinela) |

### 3.2 Descriptores de sección

| campo | F | C | P | efecto |
|---|---|---|---|---|
| `addr`/`virt` de las ventanas | 13 ventanas (§2.3) | mismas | mismas | **ninguno**: misma cobertura, y el carril ORIL a 0 en los tres |
| `size`/`osize` | lz77, 0x1000-0xE0000 | ídem | ídem | ninguno (troceado distinto) |
| `checksum`/`metaChecksum` | ≠0 en las 1 164 | ≠0 | ≠0 | ninguno (se recalculan al sellar) |
| `flag` | 0 | 0 | 0 | ninguno |

### 3.3 Contexto de CPU: **13 palabras** que apila `cxd90014_cpu_suspend` (`sleep.S`), leídas en
`sleep_save_sp` (VA `0x4005249C`) — **VERIFICADO EN BYTES** (F) + citado (C, P de tema 13 §2)

| `+` | registro | F (PA `0x8DAE9E28`) | C 4.11 | P 4.20 | efecto |
|---:|---|---|---|---|---|
| 0x00 | DACR | `0x00000015` | `0x00000015` | `0x00000015` | ninguno |
| 0x04 | CPACR | `0xC0F00000` | `0xC0F00000` | `0xC0F00000` | ninguno |
| 0x08 | TTBCR | `0` | `0` | `0` | ninguno |
| 0x0C | TTBR0 | `0x8DB0004A` | `0x8CF9404A` | `0x8DA9804A` | ninguno: base de tabla de páginas del proceso (dinámica) |
| 0x10 | TTBR1 | `0x8003404A` | `0x8003404A` | `0x8003404A` | ninguno |
| 0x14 | CONTEXTIDR | `0x61` | `0x41` | `0xB1` | ninguno: ASID del que suspende |
| 0x18 | TPIDRURW | `0` | `0` | `0` | ninguno |
| 0x1C | TPIDRURO | `0x040B06D0` | `0x040916D0` | `0x040CA6D0` | ninguno: TLS de usuario |
| 0x20 | TPIDRPRW | `0x257980F1` | `0x00282116` | `0` | **ninguno: el kernel 3.0 no lo lee nunca** (tema 13) |
| 0x24 | PRRR | `0x000A81A8` | `0x000A81A8` | `0x000A81A8` | ninguno |
| 0x28 | NMRR | `0x40E040E0` | `0x40E040E0` | `0x40E040E0` | ninguno |
| 0x2C | SCTLR | `0x10C5387D` | `0x10C5387D` | `0x10C5387D` | ninguno |
| 0x30 | **ACTLR** | `0x00006041` | `0x00006041` | `0x00006041` | **ninguno: SMP|FW puestos en los tres** |

⇒ **9 de 13 idénticas en los tres sellos**; las 4 que difieren son exactamente las «dinámicas» del auditor
(`TTBR0/CONTEXTIDR/TPIDRURO/TPIDRPRW`) y TPIDRPRW ni se lee. **El defecto `ACTLR=0` es sólo del 4.16**, no de
la familia de sellados del PC (tema 13, `audita_wbi.fallos_cpu`). **Candidato cerrado.**

### 3.4 Bloque del GIC: **154 palabras** en `gic_save` (PA `0x80393F80`) — **VERIFICADO EN BYTES** (F) + tema 22 (P)

| `+` | F (fábrica) | P (4.20, tema 22) | efecto |
|---:|---|---|---|
| 0x00 | `0000ffff` | `0000ffff` | — |
| 0x04 | `00000000` | `00000000` | — |
| 0x08 | `00001000` | `00001000` | — |
| 0x0C | `20000000` | `20000000` | — |
| 0x10 | `fa3c0002` | `fa3c0002` | — |
| 0x14 | **`e0000403`** | **`e0001c03`** | LDEC(171)/NANDC(172) enmascaradas vs habilitadas; **neutro sobre la fase** (§3.7) |
| 0x18 | `000000ff` | `000000ff` | — |
| 0x1C | `c0000300` | `c0000300` | — |
| 0x20..0x25C | `0` ×152 | `0` ×152 | — |
| 0x260 | `000000f0` | `000000f0` (`primask 0xf0`) | — |

Y de la cámara (tema 13 §3): **cámara y PC coinciden en 153 de 154**; la única que difiere es `enable[5]`, y la
cámara vale `0xe0000403` — **lo mismo que el sello de fábrica**. Con las tres medidas juntas: **154/154 iguales
entre sellos de familia cámara, 153/154 contra el PC, y la palabra que difiere es la que ya corrige el parche
`122`.** **Candidato cerrado** (§5).

### 3.5 Palabras de control del kernel que el camino de reanudación consulta

| palabra | F | C | P | efecto |
|---|---|---|---|---|
| `[0x4037947C]` `pm_get_state` | `4` | `4` (tema 43) | `4` | ninguno: la puerta de `liro_resume` (`pm_get_state()==4 && pm_is_mem_alive()==0`) da **igual** en los tres |
| `[0x403946BC]` «memoria viva» | `0` | `0` | `0` | ninguno |
| `liro.ko` `.data` | — | 18 punteros de reubicación | ídem | ninguno: sólo cambian direcciones del *allocator* |
| térmicos de `upm` (`+0x346 = 0x027D0001`, spool `0x27/0x1c/0x20`) | — | idénticos | idénticos | ya descartado en TRASPASO §3 y tema 30 |

### 3.6 `cp_backup` — la copia de av-cam que sí viaja

| qué | C (cámara) | P (PC) | efecto |
|---|---|---|---|
| las 113 filas de tarea (`0x43FD144C`, `cp_backup` 1,4 MB) | `(estado 2, tst 0x10, act 0)` en las 113 | **idéntico** (18 257 palabras distintas, todas punteros) | ninguno (tema 52 §2.1) |
| `ft_backup` (836 B, `0x435410D8`) | sha256 `e0a3f638…` | idéntico | ninguno (tema 48 §0.4) |
| **16 celdas** `0x43FB0314+0x1020·i` y `0x4402E214+0x1020·i` | **0** ×16 | ids `0x14…0x1B` + cuenta 1 | **el único estado que separa los sellos** — pero **es de la imagen**, no del sello (§4.4, §6) |

### 3.7 El «patrón» que sí está demostrado (y su efecto, que no es la fase)

| campo | cámara | PC | efecto medido |
|---|---|---|---|
| `enable[5]` (LDEC/NANDC) | `0xe0000403` | `0xe0001c03` | al reanudar, la cámara **habilita** dos líneas que sus drivers creen enmascaradas; **no mueve `LC start.`** (tema 54 §3 filas 6-7: `−892,8` y `−1 348,3 ms`, o sea el mismo «antes de `ACT_ALL`»), **no emite el 0x13** (tema 22) |

---

## 4. Evidencia byte a byte

### 4.1 Cabecera y tabla del WBI1 de fábrica

```
$ python3 -c "…" firmware/extracted/fw321/firmware.tar_unpacked/0700_part_image/dev/nflasha5
0000: 57 42 49 31 8c 04 00 00 09 00 00 00 bc 23 05 80   WBI1, n=0x48c, flag=9, rvec=0x800523bc
0010: 24 02 06 20 00 02 00 00 00 c6 80 02 00 00 00 00   ver=0x20060224, sect=0x200, data=0x0280c600
0020: 00 00 00 00 0f 0f 0f 0f 00 c0 4f 0a 00 00 00 00   kstart=0, ksize=0, kcsum=0x0f0f0f0f, oData=0x0a4fc000
```
`tabla = 0x40000 + 0x0280C600 = 0x284C600`; `0x284C600 + 1164·0x20 = 0x2855780` = **tamaño del fichero**
(42 293 120 B). Primera sección: `{addr 0x80028000, size 0x98C00, osize 0xE0000, virt 0x40028000}`.

### 4.2 Las 154 palabras del GIC (PA `0x80393F80`, leídas del sello de fábrica)

```
+000: 0000ffff 00000000 00001000 20000000 fa3c0002 e0000403 000000ff c0000300
+020: 00000000 … (152 palabras a cero)
+260: 000000f0
```
PC 4.20 (tema 22, medido reanudando el paquete): `…fa3c0002 e0001c03…` y `primask 0xf0`. **Difiere 1 de 154.**

### 4.3 Las 13 palabras del contexto de CPU (PA `0x8005249C` → `0x8DAE9E28`)

```
[0x8005249C] = 0x8dae9e28
[0x8dae9e28] = 00000015  c0f00000  00000000  8db0004a  8003404a  00000061  00000000
               040b06d0  257980f1  000a81a8  40e040e0  10c5387d  00006041
```
(orden `sleep.S`: DACR, CPACR, TTBCR, TTBR0, TTBR1, CONTEXTIDR, TPIDRURW, TPIDRURO, TPIDRPRW, PRRR, NMRR,
SCTLR, ACTLR — tema 13 §2.)

### 4.4 Las 16 celdas están dentro de una región que en la cámara es CERO

```
av-cam.bin (cámara, sha256 b60c845c…e56bb9), VA = 0x43541000 + offset
región 0xA6E300..0xA7643B (33 084 B): bytes no nulos = 0
0x43FB0314 (off 0xA6F314) 8 palabras: 00000000 ×8      ← celdas 1 (tema 52: en el 4.20, ids 0x14..0x1B)
0x440014B0 (off 0xAC04B0) 8 palabras: 00000000 ×8      ← tabla de punteros del 4.20 (tema 54 §5), aquí cero
0x43FAE300 <= 0x43FB0314 < 0x43FB643B  → True          ← las celdas caen dentro de la región de ceros
```
Y **qué son esos ids**, en la tabla μITRON de av-cam (`0x43FD144C`, 113 filas de 0x9C):

| fila | id | prio | entrada | pila |
|---:|---|---:|---|---|
| 14 | `0x14` | 59 | `0x43638309` | 0x1000 |
| 15 | `0x15` | 59 | `0x43638C85` | 0x1000 |
| 16 | `0x16` | 60 | `0x43638475` | 0x1000 |
| 17 | `0x17` | 60 | `0x436385CD` | 0x1000 |
| 18 | `0x18` | 60 | `0x43638725` | 0x1000 |
| 19 | `0x19` | 60 | `0x4363887D` | 0x1000 |
| 20 | `0x1A` | 60 | `0x436389D5` | 0x1000 |
| 21 | `0x1B` | 60 | `0x43638B2D` | 0x1000 |

Son **8 filas contiguas de una misma familia** (entradas a 0x158 de distancia, prioridad 59-60 = la más baja),
no la fila del LC (`id 0x41`, prio **7**, entrada `0x43787F79`). **VERIFICADO EN BYTES.** Que las 16 celdas sean
las celdas de activación de esas 8 filas es **INFERIDO** (los valores medidos = sus ids, con una cuenta al lado,
a paso de 0x1020 = 0x1000 de pila + 0x20 de cabecera).

### 4.5 Lo que no se sella (§2.4, medidas sobre las 1 164 secciones)

```
secciones que tocan 0x834C0000-0x84141000: []
bytes sellados en 0x834C0000..0x84141000 (carril ORIL): 0
bytes sellados en 0x834C0000..0x83500000 (anillo boottime): 0
bytes sellados en 0x82EC0000..0x82F00000 (Backup): 0
bytes sellados en 0x82FC0000..0x834C0000: 0x500000   (= wbimem=0x500000@0x82FC0000, exacto)
```

---

## 5. Candidatos descartados

| # | candidato | por qué se cae | etiqueta |
|---|---|---|---|
| 1 | GIC `enable[5]` (LDEC/NANDC) | 153/154 iguales cámara↔PC (tema 13); el bloque entero, 154 palabras, igual fábrica↔PC salvo esa (aquí); efecto sobre la fase **medido nulo** con el modelo `145` (tema 54 §3) | MEDIDO |
| 2 | Resto del bloque del GIC (pending/active/prioridad/CTRL/primask) | **152 palabras a cero idénticas** en fábrica y en PC; `primask 0xf0` igual | VERIFICADO EN BYTES |
| 3 | Contexto CP15 (`ACTLR` SMP|FW, PRRR, NMRR, SCTLR, DACR, CPACR, TTBCR) | idénticas en los tres sellos; el `ACTLR=0` es sólo del **4.16** (defecto de aquel sellado) | VERIFICADO EN BYTES |
| 4 | Palabras dinámicas de CP15 (`TTBR0/CONTEXTIDR/TPIDRURO/TPIDRPRW`) | dependen de la asignación; TPIDRPRW no se lee; las otras tres las reescribe el kernel | citado + INFERIDO |
| 5 | Cabecera / `numSections` / `oDataSize` | la cobertura de los tres sellos es la misma (±1 %); sólo cambia el troceado | INFERIDO |
| 6 | «El sello lleva el estado de av-cam» | el carril ORIL, los anillos y `Backup` tienen **0 bytes** sellados; sólo viaja `cp_backup` | VERIFICADO EN BYTES |
| 7 | Punto de sellado (hilo/PC de las 113 tareas) | las dos WBI sellan el mismo punto (`__schedule+0x370`, estado 2) — tema 48 | citado |
| 8 | `liro.ko`: flag de recarga / puerta `pm_get_state` | `[0x403946BC]=0`, `[0x4037947C]=4`, `[0x400523A0]=2` iguales en las dos; `liro.ko` sólo difiere en 18 punteros — tema 43 | citado |
| 9 | Térmicos, spool `g_off_factor`, batería, relojes, Backup | idénticos o ya descartados (temas 02/03/06/10/30, TRASPASO §3) | citado |
| 10 | **Las 16 celdas como «estado del sellado»** | su región (`0x43FAE300-0x43FB643B`, 33 084 B) es **cero en la imagen de la cámara** y tabla en la del 4.20: el contenido lo pone **la imagen del paquete**, no la foto de RAM | VERIFICADO EN BYTES |
| 11 | El *timing* del arnés (`entry_resume` 94,5 ms vs 13,2 ms) | **no es sellado**: es el modelo (§T54-1/T56-1); explica por qué el emulador no discrimina ninguna de las dos WBI | citado |
| 12 | «El sello del PC cambia el camino de despacho (reanudación vs activación de app)» | el tema 62 mide que `LC start.` está a `Kernel Jump`+2 124,63 ms (amplitud 0,063 ms) y que `LC−ACT_ALL` varía **exactamente lo que varía `ACT_ALL`**: si la app despachara, el desfase sería constante. Es un **retardo fijo ≈2 s**, no un camino | citado + INFERIDO |
| 13 | La imagen `av-cam.bin` del 4.20 (34 regiones, 35 182 B) | **no se descarta**: no es sellado, pero sigue vivo como causa del CFW (T54-3) y es lo único que queda | citado |

---

## 6. Lo que queda: un candidato, y no es del sellador

**Candidato único (de imagen, no de sello): la región `0x43FAE300-0x43FB643B` de `av-cam.bin`** — en la
cámara y en el paquete derivado del 4.11 son **33 084 B a cero**; en el `av-cam.bin` del 4.20 hay una **tabla de
8 estructuras de 0x1020 B** (cabecera de 0x20 + 0x1000) **más una tabla de 8 punteros** a paso `0x1020` en
`0x440014B0`. El contenido medido en el sello del PC (ids `0x14…0x1B`, cuenta 1) coincide con **los ids de las
filas 14-21 de la tabla μITRON de av-cam**, y es **idéntico en los dos sellos del PC (4.19 y 4.20)**, hechos en
días distintos: eso encaja con **datos inicializados de la imagen**, no con contadores de activación en tiempo
de ejecución. **INFERIDO FUERTE**; se confirma leyendo 4 palabras del `av-cam.bin` del 4.20 (una orden, cuando
vuelva el paquete: §7).

### 6.1 Corrección de sellado: **ninguna para la fase**

* La WBI no lleva el carril ORIL, ni los anillos, ni `Backup` (§2.4): no hay palabra del sello que corregir
  para mover `LC start.` respecto de `ACT_ALL`.
* Las palabras que la reanudación **sí** lee (`pm_get_state`, «memoria viva», `liro.ko`, CP15, GIC entero) son
  iguales en los tres sellos salvo `enable[5]`, y esa ya tiene corrección (`122`) y efecto medido nulo.
* **No se genera 4.21 por esta vía**: tocar el sello sería inventar estado (regla del brief §4).

### 6.2 Criterio de fidelidad del sellador (sí tiene mecanismo detrás; **no aplicar sin el resto**)

Los dos únicos defectos de sellado **demostrados** en toda la campaña son *fotos tomadas con el sistema a medio
quiescer*: (a) el trabajo del LDEC en vuelo (→ `enable[5]`, parche `122`); (b) el contexto CP15 del 4.16
(`ACTLR=0`). El criterio que los habría cazado, y que propongo añadir al sellador del PC y a `audita_wbi.py`:

1. **Antes de volcar**: `pm_get_state == 4`, «memoria viva» `== 0` y **las 16 celdas de `cp_backup` a cero**
   (el patrón de la cámara: así están en el 4.10 y en el 4.11, dos sellados independientes).
2. **Antes de volcar**: ningún trabajo del LDEC/DMAC en vuelo (`enable[5] & 0x1800 == 0`).
3. **Después de volcar** (casillas nuevas de `audita_wbi.py`, hoy sólo compara `enable[5]`):
   las **154** palabras de `gic_save`, las **13** del contexto de CPU y las **16** celdas. Cierre: las tres
   casillas en verde con el 4.11 de la cámara y en rojo con el 4.16/4.19 actuales.

Nota de coordinación: otro agente ya ha escrito `scripts/wbi/guarda_sello.py` (contrato del miembro —firma,
`resumeVector` `0x800523bc`, longitud—, reglas de Loader3 y delta de páginas frente a la base). Comprobado:
**no** mira ni el bloque del GIC ni las celdas, así que los puntos 1-3 de arriba son las reglas que le faltan;
no las he añadido (no es mi fichero).

Es un **criterio de rechazo** (no inventa bytes: descarta la foto y la repite), que es lo único que se puede
pedir a un sellador sin ser más permisivo que la cámara.

---

## 7. Cómo se cerraría del todo (cuando vuelvan los volcados; hoy imposible)

| # | comprobación | comando | criterio |
|---|---|---|---|
| 1 | ¿las celdas del 4.20 son estáticas? | `python3 -c "import struct;d=open('…/av-cam.bin','rb').read();print(' '.join('%08x'%w for w in struct.unpack_from('<8I',d,0xa6f314)))"` sobre el `av-cam.bin` extraído del paquete 4.20 | si salen ids `0x14…0x1B`/1 → es imagen (§6); si salen ceros → es estado y vuelve a candidato |
| 2 | ¿el sello del PC cambia la fase **sin** cambiar la imagen? | paquete 4.20' = `--sellada-pc` con el `av-cam.bin` del 4.11 (o al revés: `lista-412` con la del 4.20) | si la fase sigue al **sello**, T53-3 se reabre; si sigue a la **imagen**, es T54-3 |
| 3 | ¿cuántas de las 11 082 páginas escribibles del tema 09 caen en `cp_backup`? | `diff_ram.py` con el 4.11 y el 4.20 | 0 celdas no explicadas distintas de las 16 |

El volcado en vivo que cerraría la pregunta de raíz (RAM de una reanudación que falla) sigue siendo trabajo de
cámara y es `T50-1`.

---

## 8. Límites (lo que este informe **no** demuestra)

1. **No he medido** los sellos de la cámara ni del PC: no están en disco (§1). Sus valores son **citados** de los
   temas 13/22/43/52/54; los míos son del WBI1 de fábrica y de los binarios de la cámara.
2. El WBI1 de fábrica es el sello que **Sony** pone en el actualizador; no es la foto de una cámara concreta.
   Sirve como sello de la **misma familia** (y de hecho coincide con la cámara en `enable[5]`, CP15 y palabras de
   control), no como prueba de lo que hizo CAM-418.
3. **No sé qué provocó la fase mala**; lo que demuestro es **dónde no está**: no está en un campo del sello.
   El mecanismo íntimo (por qué con el sello del PC `LC start.` tarda ≈2 s más desde `Kernel Jump`, tema 62)
   sigue abierto (`T54-1`, `T54-3`, `T62`), y el emulador no puede discriminar mientras su `entry_resume` dure
   94 ms y su carril ORIL se rehaga (`T52-1`, `T56-1`).
4. Las 8 filas 0x14-0x1B son **una coincidencia de ids con las celdas**, no la prueba de que las celdas sean sus
   contadores de activación: faltan los bytes del vecindario en el sello del PC (tema 52 sólo dio los pares
   id/cuenta).
5. Quedan **17 palabras** «pequeñas» de `cp_backup` sin identificar (tema 52: 49 distintas con los dos valores
   pequeños, 32 = las 16 celdas) y **11 082 páginas escribibles** que el auditor admite como «montón y
   punteros». Ahí podría esconderse algo; hoy no hay con qué separarlo.

---

## 9. Reproducción

```bash
# 1. WBI1 de fábrica: cabecera, tabla de secciones, censo de ventanas y zonas ausentes (§2, §4.1, §4.5)
cd /home/nicolas/Documentos/a6000/sony-a6000-electronic-shutter
python3 - <<'EOF'
import struct
d=open('firmware/extracted/fw321/firmware.tar_unpacked/0700_part_image/dev/nflasha5','rb').read()
num=struct.unpack_from('<I',d,4)[0]; dsize=struct.unpack_from('<I',d,0x18)[0]
S=[struct.unpack_from('<8I',d,0x40000+dsize+i*32) for i in range(num)]
print(num, hex(sum(s[4] for s in S)), sorted((hex(s[0]),hex(s[4])) for s in S)[:3])
EOF
# 2. descomprimir a RAM y leer GIC / CP15 (§4.2, §4.3): mismo camino que tools/mkdata.py
sys.path.insert(0,'references/fwtool'); from fwtool.sony import wbi     # readWbi → chunks lz77
# 3. las 16 celdas y la tabla μITRON en la imagen de la cámara (§4.4)
python3 - <<'EOF'
import struct
d=open('analysis/rea-independent/input/av-cam.bin','rb').read(); B=0x43541000
print('región ceros:', sum(1 for b in d[0xa6e300:0xa7643b+1] if b))
print('celdas      :', ' '.join('%08x'%w for w in struct.unpack_from('<8I',d,0x43fb0314-B)))
T=0x43fd144c
for i in range(14,22): r=T+i*0x9c; print(i, hex(struct.unpack_from('<I',d,r+0x18-B)[0]), struct.unpack_from('<I',d,r+0x1c-B)[0], hex(struct.unpack_from('<I',d,r+0x4c-B)[0]))
EOF
# 4. la puerta del resume en liro.ko (§6)
llvm-objdump -d --triple=armv7 analysis/camera-extract/usr/kmod/liro.ko | sed -n '/<liro_resume>:/,/<liro_suspend>:/p'
```

Relacionados: `tema-13-contexto-cpu.md` (13 palabras), `tema-22-gic.md` (154 palabras y el LDEC en vuelo),
`tema-43-flag-lc.md` (la puerta de la recarga), `tema-48-punto-sellado.md` (las dos WBI sellan el mismo punto),
`tema-52-despacho-liro.md` (las 16 celdas y la oleada del arnés), `tema-54-fase-lc.md` (la fase y los seis
miembros del tar), `tema-56-temporizacion.md` (`entry_resume` y el PL310), `tema-62-orden-despacho.md` (el
retardo de ≈2 s medido desde `Kernel Jump`: el ancla es la reanudación, no la app).
