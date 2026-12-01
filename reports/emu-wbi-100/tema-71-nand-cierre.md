# Tema 71 — NAND/FTL: cerrar fábrica, PMHOME y −65537, y comprobar `nand_devinfo`

EMU-WBI-100 · agente del tema 71 · fichero propio, sin commit (integra el orquestador).
Base: `tema-14-nand.md`, `tema-27-nand-huecos.md`, `scripts/emu/maquina/mknand_synth.py`,
parches `111`, `114`, `127` y los `kmod/*.ko` del actualizador 3.21.

Etiquetas: **MEDIDO** (ejecutado aquí, con comando), **VERIFICADO EN BYTES** (offset/fichero),
**INFERIDO** (se deduce del código desensamblado), **HIPÓTESIS** (abierta, con criterio).

## 0. Veredicto en una tabla

| Hueco | Dice el tema 27 | Lo que se demuestra hoy | Veredicto |
|---|---|---|---|
| **NAND-IBB-FABRICA** (bloques malos de fábrica) | CERRADO: lista `{0,1,2,3,4,5}`, contador 6 | El parche `127` marca esos 6 bloques en el área extra (VERIFICADO EN BYTES en el código aplicado). Pero la **misma máquina escribe tres «verdades» distintas** sobre esa lista: 6 marcas en el chip, 7 entradas en `0xC0000C00` (con `0x10`) y contador 6 en el *devinfo* (§2) | **NO CERRADO**: inconsistencia interna demostrada; arbitraje bloqueado por falta de volcados |
| **NAND-PMBP** (contenedor `PMHOME`) | CERRADO: byte a byte salvo 883 B | Contenedor reproducido y geometría/vbr/etiqueta/FAT verificadas contra el *código* (MEDIDO aquí). Los 883 B y la cabecera no se pueden re-medir sin el volcado; el informe cita la entrada MBR en `0x1BC` y el código la escribe en `0x1C0` | **CERRADO en el generador**, con una errata de offset en el informe (§3) |
| **NAND-65537** (`0xFFFEFFFF`) | CERRADO: es fallo de dispositivo, MEDIDO en QEMU | Estático VERIFICADO EN BYTES (único `mvn r3,#0x10000`, línea 185, 2 `bl __bug` en todo el módulo). La cadena `31 → 0xFFFDFFFF → 0xFFFEFFFF` **no** está demostrada estáticamente, y la ejecución que la demostraba no es repetible | **CERRADO solo a medias**: el `BUG()` sí, la semántica no |
| **NAND-SETTING-DUMP** | CERRADO en `mknand_synth`, falta el diff en `completa.py` | Generador MEDIDO aquí: **830/206/624** sin volcado. `completa.py` **sigue sin pasar los volcados** (línea 53 y 60-62, VERIFICADO). La cifra «418 clusters (6,8 MB)» del tema 27 no cuadra: son **290-291 clusters (4,53 MiB)** | **ABIERTO por el flujo**, no por el generador |
| **`nand_devinfo`** (13 palabras en SRAM `0x3F00`) | — (lo daba por bueno el tema 11) | VERIFICADO: son **13 palabras en `0x3F00`**, copiadas por `boss_lld_direct_get_dev_info_save_sram` y consumidas palabra a palabra por lld. Dos lecturas de los informes son **falsas**: la del tema 14 §2 y la justificación del parche 111 (§6) | **VALORES correctos, dos justificaciones mal** |

## 1. Límite material: qué se puede verificar y qué no

**Falta todo lo que hace falta para re-medir**, y hay que decirlo antes de nada:

| Se cita en | Fichero | Estado |
|---|---|---|
| temas 14, 27 | `analysis/camera-dumps/nand-20261020/dev_nflasha*.bin` (15 ficheros, `dev_nflasha.bin` = 495 976 448 B) | **no están**: la carpeta solo tiene `README.md`, `SHA256SUMS` y `shell.txt` (el README dice que los `.bin` no se versionan) |
| tema 27 §1.1 | `20261103-swd-nflasha0-clave/sram_c0000000_64k.bin`, `20261108-swd-344a/esram-0xc0000000.bin` | **no existen** (las carpetas tampoco) |
| tema 27 §1.1 | `regiones-20261020/arm7sram_0x0_0x4000.bin` | carpeta presente, **solo** `README.md` y `SHA256SUMS` |
| tema 27 §4 | `nand-20261105-total/dev_nflasha.bin` | **no existe** |
| tema 11 §6, parche 111 | `20261128-411-wbi1` (WBI genuina 4.11, `lld core 0x3f00f000`) | **no existe** |
| temas 14, 27 | `analysis/camera-extract/rootfs/kmod/nand.ko` | **no existe**; los únicos `nand.ko`/`lld.ko` del disco son los del **actualizador 3.21** |
| tema 27 §3.2 | `~/.cache/a6000-emu/completo/.../klog-hot.txt` | `~/.cache/a6000-emu` solo tiene `lanzador.log` |

Consecuencia **MEDIDA**: `pytest arnes/tests/test_emu_wbi_14_nand.py test_emu_wbi_27_nand.py` da
**1 pasa y 16 se saltan** (hoy; los informes dicen «6+9 en verde»). Los saltos son exactamente
«faltan volcados», «falta nand.ko», «requiere firmware no versionado» y los dos opt-in de QEMU.
El único que pasa es el de geometría de `/setting`, que se calcula con `partinf.conf` y no necesita cámara.

Lo que **sí** se ha podido hacer: desensamblar `lld.ko` y `nand.ko` del 3.21
(`llvm-objdump --triple=armv7-none-eabi`), leer el árbol QEMU ya parcheado (`a6000-qemu/qemu/hw/…`) y
ejecutar el generador con el `firmware.tar_unpacked` del 3.21. No he lanzado QEMU ni compilado nada.

**Aviso de alcance**: los módulos del actualizador **no son** los de la cámara. Todo lo que sigue son
hechos sobre los binarios 3.21; su traslado a la 4.11 es INFERIDO (misma familia, mismo
`muminblk.c:185`).

## 2. NAND-IBB-FABRICA: la máquina dice tres cosas distintas

### 2.1 Las tres fuentes (VERIFICADO EN BYTES en el árbol aplicado)

| # | Dónde | Qué escribe | Autor |
|---|---|---|---|
| A | `a6000-qemu/qemu/hw/block/cxd90014_nand.c:100` (`bad_pblks_fabrica[]`) | marcas en el área extra de la página 0 de los bloques **`{0,1,2,3,4,5}`** (8 B a `0x00`, sin `pg_set_prog`) | parche `127` (tema 27) |
| B | `a6000-qemu/qemu/hw/arm/sony_a6000.c:4391-4395`, PA `0xC0000C00` | lista u16 **`{0x10, 0,1,2,3,4,5, 0xFFFF…}`** (7 entradas + terminador), con el comentario «`0x10` (factory bad block of this unit), 0..5 (boot area) … leído de `/dev/mem` y `re/device/hwdump/IRAM.BIN`» | máquina base (anterior al 127) |
| C | `sony_a6000.c:4371-4379`, SRAM `0x3F00` (`nand_devinfo[13]`) | `{0, 0xC0000C00, **6**, 1, 0x1000, 0x56, 5, 0x186a0, 1, 0,0,0, 1}` → **contador 6** sobre la lista de B | parche `111` (tema 11) |
| D | `sony_a6000.c:4396-4409`, PA `0xC0001500` | cabecera de 5 palabras `{0, 0xC0000C00, **7**, 4, 0xC0001514}` + 50 palabras `init_reg_param` | máquina base |

`{0x10, 0,1,2,3,4,5}` y `{0,1,2,3,4,5}` no pueden ser ciertos a la vez en la misma cámara: o el
bloque 16 está marcado de fábrica (B y D) o no lo está (A y el tema 27, que cita **dos lecturas SWD**).

### 2.2 Quién consume cada una (INFERIDO del desensamblado)

* **C se consume y B se trunca.** `mumin_devif_get_initial_bad_pblks` (lld.ko `+0x84`) hace:
  `r10 = [.bss+0x4]` (puntero = `0xC0000C00`), `r2 = [.bss+0x8]` (**contador = 6**), y el bucle es
  `for (r7 = 0; r7 < 6; r7++) { blk = *(u16*)r10++; … }` (`0xd8-0x144`). Con la lista de B eso lee
  **`{0x10, 0, 1, 2, 3, 4}`**: entra el bloque 16 y **se pierde el bloque 5**. La censura por die que
  hace después usa `[.bss+0x10]` (palabra 4) como cota: `die·w4 ≤ blk < (die+1)·w4`.
* **Ningún módulo del initrd lo llama.** No hay `R_ARM_CALL` a `mumin_devif_get_initial_bad_pblks`
  dentro de `lld.ko` y ningún `.ko` (`devno, dmac, ldec, lld, nand`) lo importa. Es una función
  exportada y **sin consumidor en el actualizador**: hoy la incoherencia es *latente* (puede morder en
  el rootfs de la cámara, que trae más módulos).
* **D lo machaca `nand.ko`.** `set_devif_init_param` (`nand.ko +0x18bdc`) copia 20 B de
  `PA 0xC0001500` y 200 B de `PA 0xC0001514` (literales `0xc0001500` en `+0x18c40`), y acto seguido
  **sobrescribe** `init_param[2] = ibb_num + 6` y `init_param[4] = &init_reg_param`. O sea: el `7` de D
  es **dato muerto**; el contador efectivo es `ibb_num + 6`, con el `6` de `nand.ko .rodata+0x10`
  (`u16 0,1,2,3,4,5`, VERIFICADO EN BYTES). `ibb_num` (`.bss+0x4`) solo tiene **una** referencia en todo
  el módulo, y es la lectura de arriba: **de dónde se llena `ibb_num` no está demostrado** (el censo de
  IBB que sí existe, `mumin_pbi_get_num_of_ibbs +0xcee8`, lee la tabla PBI de la NAND, no el *devinfo*).

### 2.3 Qué queda por cerrar

1. Decidir **una** fuente: o la cámara tiene marca de fábrica en el bloque `0x10` (entonces el parche
   `127` está incompleto: faltan `0x10` en `bad_pblks_fabrica` y sobra la lista SWD del tema 27) o no
   la tiene (entonces la máquina base miente en A **y** en D y hay que corregir `ibt[]`, no el 127).
2. Mientras no aparezcan los volcados, el contador y la lista deben ser **coherentes entre sí**: hoy
   `nand_devinfo[2] = 6` con una lista de 7 es una trampa para cualquiera que use esa función.
3. Nota de coordinación: el tema 27 declara esto CERRADO sin mencionar ni `ibt[]` ni `ip[]`.

## 3. NAND-PMBP: el contenedor está bien; el informe tiene un offset mal

MEDIDO aquí generando la partición con el árbol 3.21 (`mknand_synth.pmbp_partition(tree, 0x100000)`):

```
len 1048576 · cabecera 0x1C0..0x1CB = 02 00 01 20 20 00 01 00 00 00 FF 07 · 0x1FE = 55 AA
VBR @0x200: e9 00 00 · OEM 8 B a cero · bps/spc/res/fats/roots/tot16 = 512/2/1/2/512/2047
            media F8 · sectores/FAT 3 · hidden 1 · serial 0 · "NO NAME    " · "FAT12   "
raíz @0x1000: etiqueta attr 0x08 = 'PMHOME\0set ' · 5 entradas usadas (etiqueta + 4)
FAT1 == FAT2 · 22 ficheros en el volumen (sin INFO/REGISTERURL) · resto 0xFF
```

Todo eso coincide con el tema 27 §2.1 **salvo el offset de la entrada MBR**: el informe la sitúa en
`0x1BC`; el código (`pmbp_header()`, `mknand_synth.py:474-492`) la escribe en **`0x1C0`**
(`sector[0x1C0]=0x02`, `0x1C2=0x01`, `0x1C3=0x20`, `0x1C4=0x20`, `0x1C6=0x01`, `0x1CA=0xFF`,
`0x1CB=0x07`). Los 12 bytes que cita el informe son exactos; el offset está desplazado 4.
Prueba indirecta de que el código es el bueno: los **883 B** del `--verifica` son exactamente
453+57+373 (§2.2 del tema 27); si la cabecera estuviera 4 B corrida, el diff sería ~24 B mayor.

Las otras cifras cuadran: `883 + 236 + 26 + 2·2 = 1149` B (lo que añade `--pmbp-dump`), y
`0x200 + 2047·512 = 0x100000` (1 MiB exacto).

## 4. NAND-65537: el `BUG()` está cerrado; la semántica no

VERIFICADO EN BYTES sobre `nand.ko` del 3.21:

* `muminblk_request` = `.text+0x1e0`; en `+0x214`: `e3e03801 mvn r3,#0x10000` → `0xFFFEFFFF`;
  `+0x218: cmp r5,r3`; `+0x21c: bne +0x22c`; `+0x224: mov r1,#185`; `+0x228: bl __bug`.
  El retorno `+0x22c` (`0x40c`) es el que la cámara deja en la pila (tema 14 §3.3).
* **Solo hay 2 `bl __bug`** en todo `nand.ko` (`readelf -r | grep -c __bug` → 2) y `__bug_table`
  aparece **0 veces**: los informes aciertan.
* El segundo: `muminlzp_request` (`+0x1d24`), `movw r1,#0x15a` (346) y `bl __bug` en `+0x20b0`.
* `0xFFFEFFFF` **no existe como literal** en el módulo (0 apariciones); sí están `0xFFFEFFFB` (44),
  `0xFFFEFFFD` (20), `0xFFFEFFFE` (14), `0xFFFEFFFC` (5), `0xFFFEFFF9` (3). Confirma el tema 27 §3.1.

Lo que **no** está demostrado: que `0xFFFEFFFF` sea la traducción de `0xFFFDFFFF`. La
correspondencia 31→`0xFFFDFFFF` está VERIFICADA (tabla de 35 palabras de `lld.ko .rodata+0`, abajo),
pero el paso `0xFFFDFFFF → 0xFFFEFFFF` dentro de MuMin no lo he podido leer (hay 20 sitios con
`0xFFFEFFFD` y 44 con `0xFFFEFFFB`; rastrear el retorno de `mumin_ext_write_scts` hasta el `cmp` es un
trabajo aparte). El tema 27 lo dio por MEDIDO en QEMU, y esa ejecución **no es repetible hoy**: sin
`dev_nflasha` no hay NAND, y sin NAND no hay montaje que fallar.

## 5. NAND-SETTING-DUMP: el generador cumple, el flujo no

MEDIDO aquí (`setting_partition(..., dump=None)`, con `dmm_config`/`ulogio_config` sustituidos por
blobs de relleno de 94 912 B y 4 096 B, porque **no hay `data/wbi` en disco**; el tamaño de `/setting`
no depende de esos bytes):

```
/setting sin volcado: clusters/usados/libres = (830, 206, 624)     ← igual que el tema 27 §5.2
cámara (temas 14/27): (830, 496, 334) / (830, 497, 333)
hueco de más: 290-291 clusters = 4 751 360 - 4 767 744 B (4,53 MiB), NO 418 cl / 6,8 MB
```

La cifra «418 clusters (6,8 MB)» del tema 27 §5.2 no sale de ningún par de números del propio
informe (624−206 = 418, que es una resta que no significa nada; el hueco real es 624−334). Errata.

**El flujo sigue sin usarlo**: `arnes/scripts/emu/completa.py:53` es
`def nand(paquete, salida, *, dump=DUMP, setting=())` y las líneas 61-62 invocan `mknand_synth.py`
**sin** `--setting-dump` ni `--pmbp-dump`. Los diffs de §6 de los temas 14 y 27 no se integraron. Por
tanto `completa.py nand --sintetica` sigue produciendo:
* `/setting` con **4,53 MiB de más** (donde el `mcopy` cabe y la cámara da `0x1043`), y
* `nflasha23` como PMHOME del actualizador **sin** `INFO/REGISTERURL` (1149 B distintos).

## 6. `nand_devinfo`: comprobación palabra a palabra

### 6.1 La forma del dato (VERIFICADO EN BYTES en `lld.ko`)

```
00000808 <boss_lld_direct_get_dev_info_save_sram>:
   814: bl   boss_lld_get_base_addr_arm7_sram
   818: adds r3, r0, #16128        ; 16128 = 0x3F00  → SRAM + 0x3F00
   820/824/82c: (printk "…" línea 741 si es NULL)
   840: ldr r5, [pc]  @0x874       ; literal con R_ARM_ABS32 .bss, addend 0 → destino .bss+0
   844..868: 3 × (ldm 4 palabras + stm) + 1 ldr/str  → 13 palabras
```

→ **13 palabras u32 en little-endian en `PA 0x3F00`**, copiadas tal cual al `.bss` de lld. La máquina
hace bien las dos cosas (`rom_add_blob_fixed(..., le, 52, 0x3F00)` con `cpu_to_le32`).
`boss_lld_direct_get_dev` devuelve ese `.bss` sin tocarlo.

### 6.2 Quién lee cada palabra (INFERIDO del desensamblado)

| palabra | offset | consumidor y uso (offsets absolutos en `.bss` de lld) | valor máquina (111) |
|---|---|---|---|
| 0 | `+0x00` | `mumin_devif_get_device_info`: se copia a `.bss+0xa8` | 0 |
| 1 | `+0x04` | `mumin_devif_get_initial_bad_pblks`: **puntero a la lista de bloques malos** | `0xC0000C00` |
| 2 | `+0x08` | ídem: **nº de entradas** de esa lista (bucle `blo`) | 6 |
| 3 | `+0x0c` | `get_device_info`: se copia a `.bss+0xac` (campo del struct que empieza en `.bss+0xa4`); sin otro lector identificado | 1 |
| 4 | `+0x10` | ídem `.bss+0xcc = uidiv(w4, plane_num)`; y **cota por die** en `get_initial_bad_pblks` (`die·w4 ≤ blk < (die+1)·w4`) | `0x1000` |
| 5 | `+0x14` | `.bss+0xd0` | `0x56` |
| 6 | `+0x18` | `.bss+0xd4` | 5 |
| 7 | `+0x1c` | `.bss+0xd8` | `0x186a0` |
| 8-11 | `+0x20..0x2c` | **sin lector identificado** en `lld.ko` | 1, 0, 0, 0 |
| 12 | `+0x30` | `boss_lld_direct_get_ecc_thresh`: `ldr r0,[r3,#0x30]` → **umbral de ECC** | 1 |

El mínimo LTU que calcula MuMin (`mumin_get_minimum_ltu_size`, `nand.ko +0x32ac`) **no** usa ninguna
de estas palabras: multiplica `plane_num × 1 × page_size` del struct de `.bss+0xa4`, todo ello sacado
de los registros del NANDC; con 1 plano da 4096, que es el `p[0x28] = 4096` que fija `init_mumin`.

Nadie fuera de `lld.ko` usa estas palabras en el initrd: ni `nand.ko` ni `ldec.ko` importan
`boss_lld_direct_get_dev` ni `boss_lld_direct_get_ecc_thresh`. La **geometría real de la flash no
sale de aquí**: sale de los registros del NANDC, que lld lee en `boss_hw_nandc_get_devinfo_reg`
(`+0x6e2c`): `reg[0x140]+1` = nº de planos, `reg[0x170]` = bytes/página, `reg[0x180]` = bytes de
*spare*, `reg[0x150]` = páginas/bloque (`get_blocksize` = `0x150 · 0x170`; `get_sector_per_page` =
`0x170 >> 9`; `get_page_boundary` mapea `0x150` ∈ {32,64,128,256}).

### 6.3 Las dos frases que hay que corregir

1. **Tema 14 §2**: «`lld.ko` `dev_info` en SRAM+0x3F00: `n_pblks/die=0x800`, `max_bad=0x2E`, ECC thresh 4».
   Esos son los valores **del emulador anterior al parche 111** (`0x800, 0x2e, …, 4`), no los de la
   cámara: tras 111 la máquina tiene `0x1000, 0x56, …, 1`. El tema 14 leyó el array del emulador y lo
   presentó como «medido». El tema 27 hereda el error en su tabla («≤ 46/die»).
2. **Parche 111, comentario**: «word 4 contradicted this model's 4096 B page (PSZ)». **Falso**: la
   palabra 4 no es el tamaño de página, es la **cota de bloques por die** (usada como `(die+1)·w4`) y,
   dividida por el nº de planos, «bloques por plano». Con `0x1000` = 4096 la cota es el **doble** de
   los 2048 bloques del chip emulado: funciona (todo entra) pero no describe el chip. El valor
   `0x800` = 2048 tampoco era un tamaño de página, así que la razón aducida para cambiarlo no existe.

**HIPÓTESIS abierta (nueva)**: la palabra 4 dice que el die de la cámara tiene **4096** bloques, y la
evidencia del FTL dice **2048** (censura `read_extra_of_top_pages(0x0c, 2036)`, imagen lógica de
473 MiB, `2048·64·4096 = 512 MiB`). O la cota no es el número de bloques del chip (es un máximo de
familia, y entonces ambos informes exageran su lectura), o el chip de la cámara es de 1 GiB y MuMin
expone la mitad. Cierre: leer `nand.g_dev+0xc8` (capacidad útil) en la cámara **y** en el emulador con
el 111 aplicado; si la cámara da `0x1e300000` ≈ 483 MiB, el chip es de 2048 bloques y la cota es un
máximo, no un conteo.

### 6.4 Sospecha nueva, fuera del encargo pero medida

`cxd90014_nand.c` reconstruye los registros del NANDC desde `init_reg_param[50]` con una regla
**regular** (`reg[0x10+4p]` para `p ≤ 52`, `reg[0x20+4p]` para `56 ≤ p ≤ 164`, más `168→0x300`,
`172→0x3C0`, `176→0x780`). El `set_init_reg` real (`lld.ko +0x6810`) es **irregular**: `param[0x30] →
reg 0xD0`, `param[0x50] → reg 0x160`, `param[0x84] → 0x230`, `param[0x88] → 0x240`,
`param[0x98] → 0x280`, `param[0xa0] → 0x2a0`, `param[0xa4] → 0x2b0`, `param[0xb0] → 0x780`… y las
últimas 4 palabras (`0x800, 0x2e, 5, 0xc350`, índices 46-49) **no se aplican a ningún registro**.
No lo he auditado entero: queda como tema propio (**NAND-NANDC-REGS**), porque de ahí sale la
geometría que ve MuMin y hoy nadie lo ha comparado registro a registro.

## 7. Lo que sí cuadra byte a byte

| Dato | Comprobación | Etiqueta |
|---|---|---|
| Tabla de 35 palabras de `lld.ko .rodata+0` | volcada y comparada con la tabla del tema 14 §3.1: 11→`0xFFFDFFFA`, 12→`0xFFFDFFFB`, 13→`0xFFFDFFF0`, 14→`0xFFFFD8EF`, 15-30→0, 31-33→`0xFFFDFFFF`, 34→`0xFFFDFFF8`, 35→`0xFFFDFFF9`, 36→`0xFFFFD8ED`, 37-39→0, 40-45→`0xFFFFD8EC` | VERIFICADO EN BYTES |
| Bloques reservados por MuMin | `nand.ko .rodata+0x10` = `u16 {0,1,2,3,4,5}` (y `.rodata+0` = `"mumindrv_resume"`) | VERIFICADO EN BYTES |
| Los dos `BUG()` y sus líneas (185, 346) | ver §4 | VERIFICADO EN BYTES |
| Tabla de particiones (30 filas) | `partinf.conf` → `table_sector()`: magia `82461.00`, 30 filas, `0x0C..0x18` = `0x040CDA9C, 0, 0x0404A4F0, 1`, filas desde `0x20` de 16 B, `flags = 0xFFFFFFFF` en las reales y `0` en las de tamaño 0, fin `0x1BAC0000` | MEDIDO |
| `crc32` citados por el tema 27 | `0x29b42216` (0x20..0x200) y `0x3cfe8014` (sector entero) se reproducen | MEDIDO |
| Geometría FAT de las 4 vfat | `geometry()`: nflasha2 `(3, 830)`, nflasha10 `(1, 318)`, nflasha11 `(2, 382)`, nflasha18 `(4, 1278)` — los mismos pares del tema 14 §5 | MEDIDO |
| `/setting` sin volcado | `(830, 206, 624)` | MEDIDO |
| Contenedor PMHOME | §3 | MEDIDO |

Discrepancia de tamaño que nadie ha señalado: la imagen que genera `mknand_synth` acaba en
**`0x1BAC0000` (464 257 024 B)**, mientras el volcado lógico de la cámara mide **`0x1D900000`
(495 976 448 B)**: 30,25 MiB de dispositivo lógico que la imagen sintética no representa (los 7
últimos bloques de usuario y su cola). El tema 14 §1 dice que «coincide con la NAND sintética»; no
coincide. Encaja con la diferencia de capacidad útil (`0x1e300000` vs `0x1d900000`) del tema 11.

## 8. Divergencias, por severidad

| # | Divergencia | Fuente | Etiqueta |
|---|---|---|---|
| D1 | Tres listas/contadores de bloques malos incoherentes entre sí (`{0..5}` en el chip, 7 entradas con `0x10` en `0xC0000C00`, contador 6 en `0x3F00`) | §2 | VERIFICADO EN BYTES |
| D2 | El tema 14 §2 da por medidas de la cámara las palabras del *devinfo* del **emulador anterior al 111** (`0x800/0x2e/4`) | §6.3 | VERIFICADO EN BYTES |
| D3 | El parche 111 justifica el cambio de la palabra 4 en que «contradecía PSZ 4096»: es una cota de bloques por die, no el tamaño de página | §6.3 | INFERIDO |
| D4 | `completa.py` nunca pasó `--setting-dump`/`--pmbp-dump`: el flujo sintético sigue 4,53 MiB más permisivo y sin `INFO/REGISTERURL` | §5 | VERIFICADO EN BYTES |
| D5 | «418 clusters (6,8 MB) más permisivo» del tema 27 §5.2 no sale de sus propios números (son 290-291 cl, 4,53 MiB) | §5 | MEDIDO |
| D6 | La entrada MBR del contenedor está en `0x1C0`, no en `0x1BC` | §3 | MEDIDO |
| D7 | El contador de bloques malos se cita en `0x3F0C` (parche `127-nand-huecos.patch:16` y `mknand_synth.py:62`) cuando la máquina lo escribe en `0x3F08` (`nand_devinfo[2]`); el tema 27 (§1.1, líneas 13 y 34) dice `0x3F08` | §2.1 | VERIFICADO EN BYTES |
| D8 | Todos los «MEDIDO» de los temas 14/27 dependen de volcados y logs que **no están**: 16 de 17 pruebas se saltan | §1 | MEDIDO |
| D9 | La imagen sintética (464 257 024 B) no cubre el dispositivo lógico de la cámara (495 976 448 B) | §7 | MEDIDO |
| D10 | `nand.ko`/`lld.ko` analizados son los del **actualizador 3.21**, no los de la cámara 4.11 (la ruta que citan los informes no existe) | §1 | VERIFICADO EN BYTES |

## 9. Lo que NO está demostrado (no lo presentes como hecho)

* Que la lista de bloques malos de fábrica de la cámara sea `{0,1,2,3,4,5}` **o** `{0x10,0,…}`: las dos
  lecturas citadas no son verificables aquí y se contradicen.
* Los **bytes del marcador** en el área extra (`0x00`): sigue siendo INFERENCIA (pendiente
  `NAND-IBB-MARCA-REAL`, tema 27 §8).
* Que `0xFFFEFFFF` signifique «fallo de dispositivo»: estático no probado; la ejecución que lo probó
  no es repetible (§4).
* Los 883 B del contenedor PMHOME y el «sector 0 idéntico»: sin `dev_nflasha*.bin` no se re-miden.
* De dónde sale `ibb_num` en MuMin (§2.2).
* Las palabras 3, 5, 6, 7, 8-11 del *devinfo*: de las cuatro primeras se sabe a qué campo del struct de
  MuMin van (`.bss+0xac, 0xd0, 0xd4, 0xd8`) pero no qué representan; de 8-11 no hay ni lector
  identificado. HIPÓTESIS: 5 podría ser el umbral de refresco y 7 un tiempo (`0x186a0` = 100 000 ns).
* La auditoría registro a registro del NANDC (§6.4).

## 10. Correcciones propuestas (no edito ficheros compartidos)

1. **`tema-14-nand.md` §2 y §6**: sustituir `n_pblks/die=0x800, max_bad=0x2E, ECC thresh 4` por
   «valores del emulador anteriores al 111; tras 111: `0x1000, 0x56, …, 1`» y quitar «≤ 46/die» del
   tema 27. La palabra 4 es *cota de bloques por die*, no `n_pblks`.
2. **Parche 111**: reescribir el comentario (quitar «word 4 contradicted this model's 4096 B page» y
   poner «cota de bloques por die; la cámara tiene 0x1000, el modelo 2048 bloques»). El valor no hace
   falta cambiarlo.
3. **Parche 127 (línea 16) + `mknand_synth.py:62`**: `0x3F0C` → `0x3F08`.
4. **`tema-27` §2.1**: `0x1BC` → `0x1C0`; §5.2: «418 clusters (6,8 MB)» → «290-291 clusters
   (4,53 MiB)».
5. **`sony_a6000.c`**: decidir D1. Si se mantiene la lista con `0x10`, entonces
   `bad_pblks_fabrica[] = {0,1,2,3,4,5,0x10}` y `nand_devinfo[2] = 7`; si se mantiene `{0..5}`,
   `ibt[] = {0,1,2,3,4,5, 0xFFFF…}` y el `ip[2]` da igual (lo machaca `set_devif_init_param`) pero el
   comentario debe dejar de atribuirlo a `IRAM.BIN`.
6. **`completa.py`**: aplicar el diff de §6 del tema 27 (con `is_file()` por medio), que es lo único
   que separa al flujo sintético de la cámara en `/setting` y `nflasha23` sin dependencias nuevas.
7. **Pruebas**: que `test_emu_wbi_27_nand.py` no dependa de volcados para lo que es estático
   (las 2 listas, `0x1C0`, `nand_devinfo[2] = len(BAD_BLOCKS)`, el `mvn r3,#0x10000`) — hoy esas
   comprobaciones también se saltan y por eso D1 y D7 pasaron desapercibidos.
