# EMU-WBI-100 · tema 24 — Mapa de memoria del emulador frente a la cámara: el pool de `osal_uipc` y los buffers de MuMin

- **Fecha:** 30-11-2026. **Estado:** cerrado en lo medido (mapa y quién fija cada base); **el «arreglo» del
  reparto no es un parámetro de máquina** y se demuestra por qué (§7). Queda abierto T24-1 (reproducibilidad
  del sellado) con criterio de cierre.
- **Fuentes (solo lectura del PC):**
  - **Cámara:** `analysis/camera-dumps/20261128-411-wbi1` (WBI1 genuina 4.11, 970 secciones, `5adc717e…`).
  - **PC:** `build/wbi_propio/cfw-420-sellada-pc-a5/package-4.20/firmware_packed.dat` (miembro
    `0700_part_image/dev/nflasha5`, 1007 secciones, `3e919dc7…`).
  - **Módulos:** `analysis/camera-extract/usr/kmod/osal_uipc.ko` (`82a92bd4…`), `nand.ko`, `dmm.ko`.
  - **Logs de cámara:** `analysis/camera-dumps/20261109-swd-360/klog4.txt` (arranque en frío, reservas y
    `Memory:`), `analysis/camera-dumps/senser-shell-20261020-180946/shell.txt` (`/proc/meminfo`,
    `/proc/iomem`), `analysis/camera-dumps/senser-shell-20261020-proc/shell.txt` (`/proc/zoneinfo`).
  - **DMM:** `build/film-pb1-dmm/DmmConfig.original.bin` (97 544 B, el de la cámara).
  - **Emulador (MEDIDO hoy, 3 arranques fríos)**: `completa.py`/`run.sh` con `A6K_NAND=frio.nand`,
    `A6K_SHELL`, y lectura de `/proc/{meminfo,iomem,zoneinfo,buddyinfo,osal/uipc}` por el shell del invitado
    (`tools/a6kshell.py`). Artefactos de la corrida: `/tmp/ag24/seal/*.txt` y `/tmp/ag24/runC/*.txt`.
- **Reproducir la parte estática** (~20 s, sin QEMU):
  `.venv/bin/python -m pytest tests/test_emu_wbi_24_mapa_memoria.py -q`

## 1. Respuestas cortas

| cuestión | respuesta | evidencia |
|---|---|---|
| ¿Quién fija la base del pool `osal_uipc`? | **`k_uipc_init` de `osal_uipc.ko`: `__get_free_pages(GFP_KERNEL=0xD0, order 7)`** = 512 KiB contiguos; la base es el **primer hueco del buddy** en ese instante. No hay parámetro, ni DMM, ni tabla de reservas detrás. | §3, VERIFICADO EN BYTES |
| ¿La decide MuMin? | **No.** Los `Mumin_*` son punteros `.bss` de `nand.ko` al *scratch* de arranque (PA `0x8000_7xxx`), no al pool. | §5, VERIFICADO EN BYTES |
| ¿La decide DMM / `DmmConfig.bin`? | **No.** Las regiones físicas de DMM están en `0x8E680000…0xC0800000`; ninguna toca `0x80A80000`. | §4, VERIFICADO EN BYTES |
| ¿La decide la tabla de reservas del kernel? | **No**, pero sí el reparto: las 4 `memrsv` (160 KiB + 19,5 MiB + 25,5 MiB + 576 MiB) son **idénticas** en cámara y emulador. | §2 |
| ¿La decide el tamaño/geometría de DDR de QEMU? | **No**: `MemTotal` = **204 116 kB en las dos partes** y el `/proc/iomem` del emulador es igual al de la cámara. | §2, MEDIDO |
| ¿Explica el desplazamiento el `SUS_ERROR`? | **No por sí mismo.** La página del pool se sella y se restaura en las dos WBIs con la cabecera intacta y los punteros coherentes. El desplazamiento es **síntoma** de un estado de RAM distinto, no causa. | §8 |

## 2. El reparto medido en las dos partes

MEDIDO. Cámara = capturas citadas; emulador = corrida B (§7) de hoy.

| magnitud | cámara real | emulador | ¿igual? |
|---|---|---|---|
| `MemTotal` (`/proc/meminfo`) | **204 116 kB** | **204 116 kB** | **sí** |
| `zone Normal`: `spanned` / `present` | 65 536 / 53 351 páginas | 65 536 / 53 351 páginas | **sí** |
| `arm_add_memory` (klog) | `1 0x9c000000 0x24000000` + banco 0 | cmdline `mem=256M@0x80000000@0 mem=576M@0x9C000000@2` | **sí** |
| «reserve area» (klog) | `0: 28000@80000000`, `1: 13B1000@82D90000`, `2: 1980000@8E680000`, `3: 24000000@9C000000` | `memrsv=` de la cmdline de la máquina (`sony_a6000.c:129-130,154`) | **sí** |
| `/proc/iomem` «System RAM» | `80000000-8fffffff`, 24 grupos `90…-9bffffff`, `9c000000-bfffffff` | idéntico línea a línea (§anexo A) | **sí** |
| `vmap`/`modules`/`lowmem` (layout) | `lowmem 0x40000000-0x80000000`, `modules 0x3f000000-0x40000000` | `PAGE_OFFSET 0x40000000`, módulos en `0x3f0…` | **sí** |
| pool `osal_uipc` (`uipc_opt`) | **`0x40A80000`** | A **`0x40A00000`**; B y C **`0x4D000000`** | **no** (§7) |
| buffers `Mumin_G_Ebi/Vbi/Pbi` | `40007200` / `4000BA00` / `4000FA00` | `40008000` / `4000D000` / `40012000` | **no** (§5) |

Conclusión del mapa: **el modelo de memoria de la máquina ya es el de la cámara** (DDR 1 GiB a `0x80000000`,
`PAGE_OFFSET 0x40000000`, mismos bancos, mismas reservas, mismas secciones *offline*). Lo que difiere no es el
mapa sino **qué hueco del buddy recibe cada `alloc`** en el momento de cargar los módulos.

## 3. Quién fija la base del pool: `k_uipc_init` (VERIFICADO EN BYTES)

`osal_uipc.ko`, `.text` (VA = offset, `readelf -S`):

```
00001ec4 <k_uipc_init>:
    1ed0: ldr  r4, [pc, #0x1d0]     @ literal .text+0x20a8 = .bss + 0x28   (R_ARM_ABS32 .bss)
    1f00: mov  r0, #208             @ GFP_KERNEL = 0xD0 = __GFP_WAIT|__GFP_IO|__GFP_FS
    1f0c: mov  r1, #7               @ order 7 → 2^7 páginas = 512 KiB
    1f10: bl   __get_free_pages     @ R_ARM_CALL (única de .text)
    1f14: cmp  r0, #0
    1f18: str  r0, [r4]             @ .bss+0x28  ← base del pool
    1f20: str  r0, [r4, #0x24]      @ .bss+0x4C = uipc_opt ← la misma base (espejo)
    1f24: mov  r3, #524288          @ 0x80000 (tamaño del pool)
    1f28: str  r3, [r0]             @ pool[0x00] = 0x00080000
    1f2c: mov  r2, #57344           @ 0xE000
    1f30: ldr  r3, [r4, #0x24]      @ r3 = base
    1f3c: str  r2, [r3, #0x4]       @ pool[0x04] = 0x0000E000
    1f40: add  r2, r2, #73728       @ 0x20000
    1f44: str  r2, [r3, #0x8]       @ pool[0x08] = 0x00020000
    1f48: sub  r2, r2, #98304       @ 0x08000
    1f4c: str  r2, [r3, #0xc]       @ pool[0x0C] = 0x00008000
    1f50: mov  r2, #4
    1f54: str  r2, [r3, #0x10]      @ pool[0x10] = 4
```

y antes, en `.init.text`, `k_osal_init` hace **una segunda** reserva, de **order 5** (128 KiB) en `.bss+0x0`:

```
       4c: mov r0, #208        @ GFP_KERNEL
       50: bl  __get_free_pages   (r1 = 5, fijado en 0x30)
       58: str r0, [r4]        @ .bss+0x00, el «alloc arena» que luego usa
       64: bl  osal_alloc_init.clone.2
       68: bl  k_uipc_init
```

`uipc_opt` (`osal_uipc.ko`, `.bss+0x4C`, 4 B) **replica** ese valor: en las dos WBIs vale exactamente lo mismo
que `.bss+0x28` (`0x4D000000` en el PC, `0x40A80000` en la cámara; VERIFICADO EN BYTES, son las dos únicas
palabras `.bss` con la base, separadas 0x24).

**Corolario:** no existe ningún parámetro, `memrsv`, `iomem` ni tabla que fije esa base. Es el primer hueco de
512 KiB alineado de 128 páginas contiguas que devuelve `__rmqueue` en el instante en que el cargador de módulos
ejecuta `k_uipc_init`. Cambiarla exige cambiar el **estado del buddy** en ese instante, no un parámetro.

### Cabecera del pool, verificada en las dos WBIs (VERIFICADO EN BYTES)

| WBI | base | `+0x00` | `+0x04` | `+0x08` | `+0x0C` | `+0x10` |
|---|---|---|---|---|---|---|
| cámara 4.11 | `0x40A80000` | `0x00080000` | `0x0000E000` | `0x00020000` | `0x00008000` | `4` |
| PC 4.20 | `0x4D000000` | `0x00080000` | `0x0000E000` | `0x00020000` | `0x00008000` | `4` |

Es decir: **las dos WBIs contienen un pool válido y del mismo tamaño**; solo cambia la dirección (`snapram.Ram`,
claves = VA; `read(0x40a80000,0x20)` y `read(0x4d000000,0x20)`).

## 4. La tabla DMM no interviene (y la premisa de partida no cuadra con el fichero)

VERIFICADO EN BYTES sobre `build/film-pb1-dmm/DmmConfig.original.bin` (97 544 B = 4877 registros de 20 B + 4):
las entradas con base física son

| base | tamaño | nota |
|---|---|---|
| `0x8E680000` | `0x80000` (512 KiB) | dentro de `memrsv` 2 |
| `0x8E700000` | `0x400000` (4 MiB) | idem |
| `0x8EB00000` | `0x7500000` (117 MiB) | «general» |
| `0x96000000` | `0x600000` (6 MiB) | |
| `0x96600000…0x96700000` | 128 KiB…1 MiB (8 bloques) | |
| `0x96800000` | `0x1000000` (16 MiB) | |
| `0x97800000` | `0x27000000` (**624 MiB**) | la región grande |
| `0xBE800000` | `0x1800000` (24 MiB) | |
| `0xC0000000` | `0x600000` (6 MiB) | memoria en chip |
| `0xC0800000` | `0x999A0` (614 KiB) | |

- **Ninguna** cubre `0x80A80000` (ni `0x80A0…`): el pool de `osal_uipc` no sale del gestor multimedia. `dmm.ko`
  no puede decidir esa base.
- La tabla que cita el encargo (**`0xA00000` ×7, `0xAF000` ×2**) **no está** en el fichero de la cámara:
  `0x00A00000` aparece **0 veces** y `0x000AF000` **0 veces** (búsqueda de las 24 386 palabras). Esas cifras
  serán del `DmmConfig.bin` sintetizado por `mknand_synth.py` o de los valores por defecto de `dmm.ko`;
  conviene corregir la premisa en el tablero. Lo que sí hay son **una** región de 624 MiB y **ocho** bloques
  pequeños en `0x96600000-0x96700000`.
- Contexto: `mknand_synth.py` reconstruye el fichero desde las tablas `.bss` de `dmm.ko` de la WBI del
  actualizador y da 94 912 B frente a 97 544 B de la cámara (diferencia ya anotada por el tema 14).

## 5. Los buffers de MuMin: los decide el *devinfo* de la NAND, no el mapa de memoria

MEDIDO (diff de las dos WBIs, familia `0x400…`: 67 palabras, todas `.bss` de `nand.ko`):

| símbolo | cámara | PC | Δ |
|---|---|---|---|
| `Mumin_G_Ebi` | `0x40007200` (PA `0x80007200`) | `0x40008000` (PA `0x80008000`) | +0xE00 |
| `Mumin_G_Vbi` | `0x4000BA00` | `0x4000D000` | +0x1600 |
| `Mumin_G_Pbi` | `0x4000FA00` | `0x40012000` | +0x2600 |

- Las tres caen **dentro del *scratch* de arranque** `memrsv=0x28000@0x80000000` (VA `0x4000_0000-0x4002_7FFF`),
  no en el pool ni en DDR baja libre. Las escribe `nand.ko` a partir del *hand-off* MuMin que deja el cargador
  en `PA 0x80000000` (`provision/loader.sh`: `a6kcopy -mumin $NBASE $GOFF`; `mkinitramfs.py:78`, «MUMIN
  hand-off: offset en la imagen del módulo»).
- El **desplazamiento interno** no es constante (Δ crece 0xE00 → 0x1600 → 0x2600 y dentro de `Vbi` pasa de
  +0x1600 a +0x1E00): es la **geometría** del *devinfo* la que cambia el tamaño de los bloques. Es el territorio
  del parche **111** (tema 11) y del tema 14, no del mapa de memoria. Criterio de cierre: con `111` aplicado y
  re-sellado, las 67 palabras de la familia `0x400…` deben coincidir con la cámara.

## 6. Qué NO es (descartado con medida)

| hipótesis | por qué se descarta |
|---|---|
| «la DDR del emulador es más grande» | `MemTotal` idéntico (204 116 kB) y `spanned`/`present` idénticos (§2) |
| «faltan/sobran reservas» | las 4 `reserve area` cámara = las 4 `memrsv` de la máquina (§2) |
| «las secciones *offline* se modelan mal» | los 24 grupos `90000000-9bffffff` aparecen como «System RAM» en `/proc/iomem` en las dos partes, y el `zone` no los cuenta en ninguna |
| «DMM reparte el pool» | §4: ninguna región de `DmmConfig.bin` cubre `0x80A…` |
| «MuMin reparte el pool» | §5: sus punteros viven en el *scratch* `0x4000_7xxx` |
| «`osal_uipc` tiene un parámetro de base» | no hay `module_param`, ni lectura de fichero, ni `simple_strtoul` en la ruta del pool; solo `__get_free_pages` (§3) |

## 7. Por qué la base cambia con el estado de arranque (MEDIDO hoy, 3 arranques fríos)

Misma máquina, mismo `run.sh`, misma NAND de partida (`frio.nand`); solo cambia lo que cada arranque escribe
en ella:

| corrida | NAND de partida | base del pool (`/proc/osal/uipc`) | `MemTotal` |
|---|---|---|---|
| A | `frio.nand` tal cual (mtime 29-11) | **`0x40A00000`** | 204 116 kB |
| B | copia reflink (23:00), hecha tras A | **`0x4D000000`** | 204 116 kB |
| C | copia reflink (23:06), hecha tras A | **`0x4D000000`** | 204 116 kB |

- **El mapa no cambia** entre corridas (`MemTotal`, `/proc/iomem` y `zoneinfo` idénticos); lo que cambia es el
  **estado del buddy** en el instante en que el cargador ejecuta `k_uipc_init`.
- **B y C coinciden** ⇒ para un mismo estado de NAND la base es reproducible, y su valor estable
  (`0x4D000000`) es justo el que lleva el paquete 4.20. A es el arranque de la NAND heredada, y la propia
  corrida A la modificó: las tres NAND difieren en **8 bloques de 1 MiB** del final (`0x13800000`, `0x13B00000`,
  `0x14000000`, `0x14200000`, `0x14300000`, `0x14900000`, `0x20000000`, `0x20100000`; MEDIDO con `cmp`).
  Es decir: la base del pool **depende del estado con el que arranca el invitado** (qué hay escrito en la NAND
  y, con ello, por qué rama del arranque y con qué perfil se llega al `insmod`), no del mapa ni de un parámetro.
- **El reparto interno del pool es idéntico**: de los 83 punteros que imprime `/proc/osal/uipc`, los 83 caen en
  `[base, base+0x7FEA0]` y **80 de los 135** desplazamientos relativos de la cámara coinciden exactamente
  (`0x20, 0x2020, 0xC020, 0xD020, 0xF020, 0xF220, 0xF620, 0xF820, 0xFA20, 0xFE20, 0x13E20, 0x14620, …`):
  **solo se mueve la base**.
- La cámara da `0x40A80000`, que es la corrida A **más 512 KiB**: en la cámara el bloque de 512 KiB
  `0x80A00000-0x80A80000` ya estaba ocupado (su WBI lo tiene dentro de la racha usada contigua
  `0x409D1000-0x40AB1000`), mientras que en la corrida A estaba entero libre. Es un desplazamiento de **una
  página de orden 7**, no de un parámetro.

**Conclusión:** el «197 MiB» del paquete (corridas B/C) y el «512 KiB» del arranque limpio (corrida A) son **dos
realizaciones de la misma variable**: el reparto del buddy antes de `k_uipc_init`, que depende del estado con el
que arranca el invitado. No se corrige con una reserva inventada (rompería la regla 4 del brief y haría la
máquina más permisiva que la cámara) sino **haciendo reproducible el arranque** (T15-2 de tema 15 y T24-1).

## 8. Veredicto sobre el `SUS_ERROR`

**El desplazamiento no explica el `SUS_ERROR`.** Razones medidas:

1. La página del pool **está sellada en las dos WBIs** y con la cabecera intacta (§3): al reanudar, el invitado
   encuentra un pool coherente en `0x4D000000` (PC) o en `0x40A80000` (cámara). No hay puntero a memoria
   inexistente ni solapamiento con otra región (la zona es RAM del banco 0 del *lowmem*, en las dos).
2. Los 273 punteros se mueven **como un bloque** (238 con el mismo Δ = `0xC580000`; MEDIDO en el JSON del tema
   11): no queda un árbol de objetos partido entre dos espacios, que es el fallo que sí rompería OSAL.
3. En cámara, el fallo llega **por los factores de apagado** (`add_off_factor` `0x13` = 19 =
   `OFF_BY_BOX_THERMAL`, luego `0x1d` = 29 = `OFF_BY_MEDIA_THERMAL`, según `correcciones.md` C-1): es una
   decisión de `upm`/`libObj` sobre térmicos, no una ruta que consulte el pool de OSAL.
4. La WBI 4.11 **que no falla** tiene el mismo reparto interno del pool; la 4.20 sellada en el PC también lo
   tiene, y solo cambia la base ⇒ no hay nada específico del CFW en la geometría del pool.

Riesgo real que sí queda: **si el sellado no es reproducible, la WBI del PC no es comparable con la de la
cámara** (`count_sections`, `saveable()`, `boottime`), y cualquier diferencia de RAM —incluida esta— se puede
confundir con una causa. Eso es T24-1.

## 9. Lo que queda abierto

- **T24-1 (ABIERTO)** — Cerrar la reproducibilidad y el hueco de 512 KiB. Protocolo: construir **dos veces** la
  misma NAND desde el mismo paquete (`completa.py nand`), arrancar en frío cada una y sellar con la palanca
  (`completa.py arrancar` + `apaga()` + `completa.py vuelca`), y comparar `uipc_opt` de las dos WBI **y** con la
  cámara. **Criterio de cierre:** las dos dan la misma base y esa base es `0x40A80000`; si la base estable no es
  la de la cámara, identificar qué ocupa en la cámara el bloque `0x80A00000-0x80A80000` (96-128 páginas, dentro
  de la racha usada `0x409D1000-0x40AB1000`) y modelarlo **en ese dispositivo**, jamás con una `memrsv`.
- **T24-2 (ABIERTO)** — Familia `0x400…` (67 palabras de `nand.ko`): cerrarla con el parche 111 + re-sellado
  (§5). Depende de tema 11/14.
- **T24-3 (ABIERTO, documental)** — Corregir en el tablero la premisa «`0xA00000` ×7, `0xAF000` ×2»: no está en
  el `DmmConfig.bin` de la cámara (§4).
- **Nota operativa para todos los agentes** — Las copias de NAND van en `$HOME/.cache/a6000-emu/agNN`
  (btrfs, `cp --reflink=always`); **nunca en `/tmp`**, que aquí es `tmpfs` y se copia de verdad: 537 MB por
  corrida. Hoy `/tmp` llegó al 100 % por esto.

## 10. Límites y riesgos

- Solo hay **una** WBI de cámara (4.11) y **una** del PC por paquete: no se puede distinguir «depende del estado
  de la NAND» de otra causa con dos muestras; por eso T24-1 pide dos sellados limpios desde la misma NAND.
- El `dmesg` del invitado no conserva el arranque (el anillo de `printk` ha rotado a los 60 s y la consola es
  `ttynull`): la comparación del mapa se hace con `/proc` en vivo y con el klog de la cámara, no con el `dmesg`
  del emulador.
- `vuelca_wbi.sh` no llegó a extraer la WBI de la corrida B (su cargador no levantó el socket en 240 s); el dato
  de la base se tomó de `/proc/osal/uipc` en vivo, que es el mismo valor que acaba en `.bss+0x28`/`uipc_opt`.
- No he tocado la máquina: **no hay parche 124**. Cualquier reserva añadida para forzar `0x80A80000` sería un
  valor inventado y haría al emulador más permisivo que la cámara.

## Anexo A — `/proc/iomem` del emulador (corrida B, MEDIDO)

```
80000000-8fffffff : System RAM
  80038000-80333023 : Kernel text
  8035e000-803b5227 : Kernel data
90000000-907fffff : System RAM      (×24 grupos de 8 MiB, hasta 9b800000-9bffffff)
9c000000-bfffffff : System RAM
f0200000-f0200fff : f_usb20ho_ehci.0
f0201000-f0201fff : f_usb20ho_ohci.0
f0210000-f022ffff : f_usb20hdc_udc.0
f2000000-f2000fff : uart0   (cxd90014-uart)
f2002000-f2002fff : uart2   (cxd90014-uart)
```

Idéntico al de la cámara en `analysis/camera-dumps/senser-shell-20261020-180946/shell.txt:128-162`.

## Anexo B — Corrida C (reproducibilidad)

MEDIDO hoy, `/tmp/ag24/runC/`:

```
MemTotal:         204116 kB
MemFree:           25964 kB
Node 0, zone   Normal      3     10      1      3      3      2      1      3      1      1      5
- realtime vblock
139(8128)   4d000020 8192
13A(21120)  4d002020 40896
E(256)      4d00c020 4096
F(64)       4d00d020 8192
```

Misma base (`0x4D000000`) y mismos desplazamientos internos que la corrida B y que el paquete 4.20.

## Anexo C — Diff propuesto para `scripts/emu/completa.py` (NO aplicado)

Motivo (una línea): sin este testigo no se puede saber en qué dirección dejó el pool un sellado sin abrir el
shell del invitado, y T24-1 necesita medirlo en cada corrida. Va aquí porque `scripts/emu/completa.py` no es mío
(regla 3 del brief).

```diff
--- a/scripts/emu/completa.py
+++ b/scripts/emu/completa.py
@@ -19,6 +19,7 @@
 import argparse
 import json
 import os
 import re
+import struct
 import shutil
 import socket
 import subprocess
@@ -149,6 +150,24 @@ class Sesion:
                     out.append(t)
         return sorted(out, key=lambda t: float(t[4:t.index("]")]))
 
+    def pool_uipc(self, base: int = 0x80000000, mib: int = 16) -> list[tuple[int, bytes]]:
+        """Cabeceras del pool de `osal_uipc` en la DDR baja (EMU-WBI-100, tema 24).
+
+        `k_uipc_init` reserva 512 KiB con `__get_free_pages(GFP_KERNEL, 7)` y escribe
+        `0x80000 / 0xE000 / 0x20000 / 0x8000 / 4` en la base (el valor queda en `.bss+0x28` y en
+        `uipc_opt`). Buscar esa cabecera en RAM mide el reparto del buddy de ese arranque sin
+        depender del shell del invitado, que es lo que necesita T24-1.
+        """
+        aguja = struct.pack("<5I", 0x80000, 0xE000, 0x20000, 0x8000, 4)
+        fuera = []
+        for pa in range(base, base + mib * 0x100000, 0x400000):
+            datos = self.memoria(pa, 0x400000)
+            i = datos.find(aguja)
+            while i >= 0:
+                if i % 0x1000 == 0:
+                    fuera.append((pa + i, datos[i:i + 0x20]))
+                i = datos.find(aguja, i + 1)
+        return fuera
+
     def qemu_log(self) -> str:
         return (self.dir / "qemu.log").read_text(errors="replace")
```
