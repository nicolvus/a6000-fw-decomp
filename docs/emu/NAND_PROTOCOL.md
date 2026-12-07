# NAND: protocolo del modelo y lo que dice la cámara

Este es el capítulo propio de este worktree. La referencia larga del protocolo (buzón del ARM7,
comandos, SGL, WBI) vive en `references/external/a6k-emulator/a6000-qemu/docs/reference/NAND_PROTOCOL.md`
y **no se toca** (es un repo de referencia). Lo que sigue corrige lo que allí estaba marcado como
reconstruido, fija con bytes lo que la cámara dice de su chip y **deja escrito, con la medida delante,
por qué el modelo todavía no sirve ese chip**.

Todo lo de aquí está medido en volcados de `analysis/camera-dumps/`; lo que no lo está se dice.

---

## 1. Geometría: lo que dice la cámara y lo que sirve el modelo

| Dato | Cámara (medido) | Modelo (hoy) | Evidencia de la cámara |
|---|---|---|---|
| Bytes de datos por página | **2048** | 4096 | `reg[0x170] = 0x800`, en el `init_param` que deja el cargador (`+0x1514`) y en el controlador vivo |
| Bytes de repuesto por página | **64** | 256 | `reg[0x180] = 0x40` |
| Sectores de 512 B por página | **4** | 8 | `reg[0x6D0] = 4 = 0x800 >> 9`, la regla que aplica el driver |
| Páginas por bloque | 64 | 64 | `reg[0x150] = 0x40` (`get_page_boundary`) |
| Bloques por die | **4096** | 2048 | `devinfo[4] = 0x1000` |
| Planos | **2** | 1 | `reg[0x140] = 1` (planos−1), `reg[0x270] = 1` (el plano 1 empieza en el bloque 1) |
| Fabricante del chip | **Hynix (`0xAD`)** | Samsung (`0xEC`) | `reg[0x300]` |
| Total | 512 MiB = 4096 × 64 × 2048 | 512 MiB = 2048 × 64 × 4096 | |

Fuentes: `analysis/camera-dumps/20261108-swd-3{44a,48,50,52}/esram-0xc0000000.bin` (`+0x1500`
`init_param`, `+0xC00` lista de bloques malos), `regiones-20261020/nandreg_0x20000_0x10000.bin`
(controlador vivo) y `20261206-serie-color/datos/{partitions.txt,ram_0x80000000.bin}`.

**El modelo sirve otro chip.** Eso no es una imprecisión de la documentación: se probó a cambiarlo y
estos son los resultados, todos reproducibles:

1. **Con el `init_param` de la cámara y sin tocar las constantes del modelo** (4096 B de página):
   los registros del controlador salen 43 de 45 idénticos a los vivos (los otros dos, `0x070` y
   `0x3C0`, los mueve el driver). Es decir, el juego de 50 words que llevaba el modelo **no era de esta
   cámara**: era de un chip Samsung de 4 KiB de página (`0x1f1f`, `0x1000`, `0x100`, `0xEC`). Ver §4.
2. **Con la geometría de la cámara** (`PSZ = 2048`, `NBLK = 4096`, `PPB = 64`, el `init_param` medido):
   el modelo **sí** expone el dispositivo del tamaño exacto de la cámara —`nflasha0 = 484 352 KiB`,
   igual que `20261206-serie-color/datos/partitions.txt`, donde el modelo viejo daba 494 592— pero
   `nand.ko` **no monta**: `MMD_MUMINBLK(147[init_mumin]) : Error : mumin_mount() failed...[-65543]`,
   `muminblk_init() failed`, y no hay `/dev/nflasha`. La causa está medida: MUMIN pide escribir
   **grupos de 128 páginas de 2048 B** (256 KiB, su «sector») con `write_pages_in_pblkgroup`, y esta
   implementación hace una operación por bloque de 64 páginas.
3. **Con esos grupos partidos en los dos bloques** (`do_read_n`/`do_write_n`, índice de página
   lineal en el grupo) y **el entretejido de planos** (`bloque = pblk × planos + plane × arranque`):
   el dispositivo ni siquiera aparece. El reparto exacto de un grupo de dos planos (qué bloque va con
   qué página, qué significa `GINFO.n` frente a `PAGEGROUP.plane`) no está averiguado, y adivinarlo
   no vale: hay que leerlo en `nand.ko` y probarlo.

Hasta el 06-12-2026 el modelo se quedaba con el otro chip (4096 B de página, 2048 bloques, un plano),
que era el único con el que el invitado montaba y sellaba. **Desde el 07-12-2026 no: el defecto es el
chip de la cámara** (parche `184`, última de `orden.txt`, §1.3), el invitado monta, arranca en frío hasta
el userland y la escalera **sella con el devinfo de la cámara** hasta `SSBI Create Completed!` — ya no
hace falta `A6K_DEVINFO=antiguo`, así que el defecto del parche `182` es fiel en su efecto. Las NAND
provisionadas con el chip viejo **no se abren** con este modelo: hay que reprovisionarlas con
`provision.sh`. Fichas: D-30 y D-32 en `docs/emu/DIVERGENCIAS.md`, cerradas.

**Retirado:** la nota del parche `183` decía que `dev_nflasha.bin` eran «1892 bloques de 64 × 4096» y
que el bloque `0x16` estaba a ceros. `dev_nflasha.bin` es el dispositivo **lógico** (`nflasha0`,
473 MiB, cabecera `82461.00` + tabla de particiones), no un volcado del chip: dividirlo en bloques de
4096 no significa nada. No hay ningún volcado crudo del chip (C-21 en `docs/emu/PENDIENTES-CAMARA.md`).

---

### 1.3 Reparto de un grupo de dos planos (REA en `nand.ko`, medido) — 06-12-2026

El modelo ya sirve el chip de la cámara: `PSZ 2048`, `NBLK 4096`, `PPB 64`, dos planos, el
`init_param` medido y el entretejido de planos a nivel de bloque. Lo que costó averiguar fue **cómo
se reparte una operación de 128 páginas entre los dos bloques de un `PBLKGROUP`**; está medido así:

| Dato | Valor medido | De dónde sale |
|---|---|---|
| El bloque lo elige el **plano**, no la entrada de la lista | con `A6K_NAND_LOG=1` el grupo sale `b0 0x7aa b1 0x7aa`: la lista de `GINFO` repite el mismo par | traza del modelo, `runs/dbg184/vm/qemu.log` |
| `pblk` de las estructuras es el índice de **par**, y el bloque físico es `2·pblk + plano` | `reg[0x270] = 1` («el plano 1 empieza en el bloque 1»); con eso la cuenta de `read_extra_of_top_pages` cuadra | `regiones-20261020/nandreg_0x20000_0x10000.bin` `+0x270` |
| `n` de `read_extra_of_top_pages` cuenta **pares** | la cámara pide `blk 0xc n 2042` = 2048 − 6 reservados | `runs/dbg184/vm/qemu.log` |
| Una tirada puede **cruzar de bloque** | `mumin_read_pages` (`nand.ko@0x3c18`) sólo exige `page + n <= dev->[0x14]`, el total de páginas del dispositivo | `llvm-objdump -d --triple=armv7 nand.ko` |
| El plano de arranque viaja en `PAGEGROUP+4` y se turna uno a uno | con `n = 1` el invitado pide `plane 1 page 3` (y el modelo sirve el bloque del plano 1 en la página 3); con `n = 128` caben justo 64 pasos × 2 planos | traza del modelo + `mumin_convert_into_pblkgroup` (`nand.ko@0x3d7c`, valida que los dos planos declaren el mismo número de bloques) |
| **La página del grupo es `page·planos + plano + i`** (07-12-2026) | `PAGEGROUP+8` es la página **dentro del plano** y `+4` el plano: `mumin_ebm_convert_into_pblkgroup` deja la página lineal del grupo en `+8` y `mumin_map_tulist` la parte con `+4 = página % planos`, `+8 = página / planos`. La tirada avanza una página del grupo por sector-página: con el plano 1 página 0 arrancando en el sector 2, lo que sigue es el plano 0 **página 1** | REA `nand.ko` (`mumin_map_tulist`, `mumin_ebm_convert_into_pblkgroup`) + bytes de `dnflasha3` en la NAND (`runs/ldec184b`) |

Implementado en el parche `184-nand-chip-de-la-camara.patch`: `blk_fis(par, plano) = 2·par + plano`,
página del grupo `page · planos + plano0 + i` → `plano = página % planos`, `page = página / planos`, y
`read_extra_of_top_pages` avanzando de par en par. **Resultado medido:** con eso `mumin_mount()`
**monta**, el kernel lee la tabla de particiones entera —`nflasha0: p1 p2 p3 p4 p5 p6 p7 p10 p11 p15
p16 p17 p18 p23`— y el arranque en frío **llega al userland** (`runs/diag184c` y `runs/arr184`, 338
trozos de `ulog`). Antes de este reparto el montaje fallaba con `-65541` y el dispositivo ni aparecía.

**La página de una tirada que arranca en el plano 1 (corregido el 07-12-2026).** Con
`page + i/planos` la tirada se quedaba una página atrás en cuanto `plane0 = 1`, y eso es justo lo que
pide el descompresor: el bloque 0 de `dnflasha3` empieza en el sector 2 (el `TPZL` ocupa 1 024 B), o
sea «plano 1 página 0». Medido con un volcado de `do_ldec` en los dos modelos (`runs/ldec184b` frente
a `runs/ldec-defb`): el modelo por defecto descomprime 65 536 B y el de `184` solo 1 251 B — la
cabecera FAT12 salía bien y el resto era basura, así que el `mount` de `dnflasha3` salía, `av-cam.bin`
no (`a6kcopy: cannot open input file`) y la etapa 1 moría con `FAILED: image stage`. La prueba de que
la fórmula nueva es la de la cámara está en los bytes: con `plano = página % 2`, `page = página / 2`,
los 51 sectores del bloque 0 se leen como `0xAD/0 · 0xAC/1 · 0xAD/1 · 0xAC/2 …` y descomprimen los
65 536 B **idénticos** a los del `dev/nflasha3` oficial. Lo vigila
`tests/emu/test_nand_grupo_dos_planos.py`.

Con eso el defecto del devinfo de la cámara deja de ser «no fiel en su efecto»: el frío con `184` y
las 13 palabras de la cámara llega al userland (arranque en frío a la pantalla de disparo).

## 2. `dev_info` (13 palabras, SRAM del ARM7 en `+0x3F00`)

Medido en tres fuentes que coinciden palabra por palabra: la SRAM del ARM7 que deja el cargador
(`regiones-20261020/arm7sram_0x0_0x4000.bin` + `0x3F00`), el service mode de octubre y la copia de
`lld.ko` en la RAM (PA `0x8cff9f40`, volcado de 1 GiB del 06-12).

| palabra | Cámara (111) | Antiguo (113) | Qué es |
|---|---|---|---|
| 0 | 0 | 0 | die de arranque |
| 1 | `0xC0000C00` | `0xC0000C00` | lista de bloques malos iniciales (PA) |
| 2 | **6** | 6 | entradas de esa lista |
| 3 | 1 | 1 | número de dies |
| 4 | **`0x1000`** | `0x800` | bloques por die (`mumin_devif_get_initial_bad_pblks`: `(die+1) × w4`) |
| 5 | **`0x56`** | `0x2E` | bloques malos tolerados |
| 6 | 5 | 5 | reservado |
| 7 | **`0x186A0`** | `0xC350` | tamaño del die en bytes |
| 8 | 1 | 0 | parámetro de `init_reg` (p24) |
| 9-11 | 0 | 0 | parámetros de `init_reg` (p28, p104, p108) |
| 12 | **1** | 4 | umbral de ECC (`boss_lld_direct_get_ecc_thresh`) |

Las palabras 4 y 5 se usan **tal cual**: la 4 como cota de bloque por die —de ahí que el chip tenga
4096 bloques y el modelo 2048— y la 5 como número de bloques malos tolerados. Cambiar el modelo para
que sirva 4096 bloques **exige** cambiar también el tamaño de página (si no, el dispositivo sería de
1 GiB), y con 2048 B de página el camino de montaje del `nand.ko` no funciona (§1.2).

---

## 3. Lista de bloques malos iniciales (ficha C-06, cerrada)

En `0xC0000C00`, los cuatro volcados del 08-11 (`20261108-swd-3{44a,48,50,52}/esram-0xc0000000.bin`
+`0xC00`) dan los mismos 16 B:

```
00 00 01 00 02 00 03 00 04 00 05 00 FF FF FF FF
```

Son exactamente los **6 bloques reservados** `{0,1,2,3,4,5}` que `nand.ko` aparta (`.rodata+0x10`),
con `devinfo[2] = 6` como cuenta. **No hay ninguna marca de fábrica** en este ejemplar. Por eso
desaparece el `[?] reconstructed` de §4.2 de la referencia.

La placa del modelo escribe esos mismos bytes desde el parche `183-nand-lista-bloques-malos.patch`
(antes metía un `0x10` como «bloque malo de fábrica» y contaba 7, que no está en ningún volcado). Prueba:
`tests/emu/test_nand_geometria.py::test_la_placa_escribe_la_lista_medida`, y el arranque con el defecto
de la cámara sigue llegando a userland (`runs/verif-ibt`, 338 líneas de ulog).

---

## 4. Registros del controlador (ficha C-07)

Volcado vivo: `regiones-20261020/nandreg_0x20000_0x10000.bin` (cámara en marcha). El modelo deja
puestos 47 registros; comparados con ese volcado:

- Con el `init_reg_param` viejo: **32 iguales y 15 distintos**:

  | reg | viejo | cámara | qué es |
  |---|---|---|---|
  | `0x0A0` | 0 | 1 | estado de sondeo del chip |
  | `0x0B0` | 0 | 1 | idem |
  | `0x100` | `0x1F1F` | `0x1010` | tiempos |
  | `0x110` | `0xB4D` | `0xE1A` | tiempos |
  | `0x140` | 0 | 1 | planos − 1 |
  | `0x170` | `0x1000` | `0x800` | **bytes de datos por página** |
  | `0x180` | `0x100` | `0x40` | **bytes de repuesto** |
  | `0x1B0` | `0x420010` | `0xA0008` | ECC/estado |
  | `0x1F0` | 8 | 9 | umbral |
  | `0x200` | 3 | 5 | umbral |
  | `0x220` | `0x1A000` | `0x1A003` | tiempos |
  | `0x270` | 0 | 1 | bloque de arranque del plano |
  | `0x300` | `0xEC` | `0xAD` | **ID de fabricante: Samsung vs Hynix** |
  | `0x3C0` | 0 | `0x100` | ECC |
  | `0x6D0` | 8 | 4 | sectores por página |

  No eran «tiempos que el modelo no usa»: eran **otro chip**.

- Con el `init_reg_param` de la cámara (`esram-0xc0000000.bin` +`0x1514`): **43 de 45 iguales**; los
  dos que faltan (`0x070`, `0x3C0`) los cambia el driver al arrancar. Prueba:
  `tests/emu/test_nand_initparam.py`.

Los 50 words medidos, por si se retoma §1:

```
00000000 000001f4 000001f4 000001f4 000001f4 00000001 00000001 00000000 00000000 00000001
00000001 00000001 00000001 00000001 00001010 00000e1a 0000001a 0000000c 00000001 00000040
00000001 00000800 00000040 00000000 00000000 000a0008 00000000 00000000 00000000 00000009
00000005 00000001 0001a003 00000000 0000ffff 00000001 00000000 00000001 00000000 0000001a
001f013b 0000ffff 000000ad 00000101 00000010 00000001 00001000 00000056 00000005 000186a0
```

(cabecera en `0xC0001500`: `{0, 0xC0000C00, 6, 1, 0xC0001514}`)

---

## 5. Lo que sigue sin medir

- **El reparto de un grupo de dos planos**: qué bloque y qué página toca a cada mitad del grupo de
  128 páginas, y qué es `GINFO.n` frente a `PAGEGROUP.plane`. Hay que leerlo en `nand.ko` (REA) y
  probarlo con la provisión; sin eso el modelo no puede servir el chip de §1.
- **Volcado crudo del chip** (páginas de repuesto incluidas): es lo único que zanja tamaño de página y
  planos sin depender de los registros. Ficha C-21.
- **Marcas de fábrica de bloque malo:** no hay volcado crudo; el modelo escribe `0x00` en el repuesto
  de la primera página (el único valor que el firmware escribe). El ejemplar medido no tiene ninguna.
- **Los 64 B de repuesto completos:** el modelo solo mueve 8 (ABI del buzón).
- **`nandc` (`0x10000000`) por SWD:** no se puede leer (error de bus; una tanda que lo incluía reinició
  la cámara). Su uso se reconstruye de forma estática.
