# Tema 27 — Cerrar los huecos de NAND que dejó el tema 14

EMU-WBI-100 · agente del tema 27 · sin commit (integra el orquestador).

Etiquetas: **MEDIDO** (ejecutado en el emulador o leído en una captura real, con ruta y
offset), **VERIFICADO EN BYTES** (offset/fichero/hash), **INFERENCIA** (se deduce del
código o de los bytes), **HIPÓTESIS** (a probar, con criterio de cierre).

## 0. Resumen de los cuatro huecos

| Hueco (tema 14) | Estado | Evidencia |
|---|---|---|
| **NAND-IBB-FABRICA** (bloques malos de fábrica) | **CERRADO** | La lista real **es `{0,1,2,3,4,5}`**, la misma que MuMin se reserva: VERIFICADO EN BYTES en la eSRAM de la cámara (PA `0xC0000C00`, dos lecturas SWD de sesiones distintas) y el contador (6) en la SRAM del ARM7 (`0x3F08`). Ahora el modelo siembra esas marcas en el área extra de un chip nuevo (parche `127`). |
| **NAND-PMBP** (contenedor `PMHOME` de `nflasha23`) | **CERRADO** | Formato descodificado entero y reproducido: `mknand_synth` genera la partición **byte a byte** como la cámara salvo **883 B** de restos históricos dentro del último cluster de un fichero, y salvo `INFO/REGISTERURL`, que es por unidad y solo entra con `--pmbp-dump`. |
| **NAND-65537** (semántica de `0xFFFEFFFF`) | **CERRADO** | `-65537` = **fallo de dispositivo**: se reproduce en el emulador con el ARM7 devolviendo 31 en una escritura **posterior al montaje** → `muminblk_transfer() failed : err = -65537` y `kernel BUG at .../muminblk.c:185`, con el mismo retorno `muminblk_request+0x22c` que la cámara. |
| **NAND-SETTING-DUMP** (`--setting-dump` de punta a punta) | **CERRADO** en `mknand_synth` (falta que el orquestador pase el argumento desde `completa.py`: diff en §6) | Con el volcado de la cámara: 830 clusters, 497 usados, 333 libres, con `updater/dat4` (`21 03` = 3.21) incluido. La cámara da 830/496/334: la diferencia es **1 cluster exacto** y está explicada (`first_ssboot`, §5.3). |

Todo lo demás del tema 14 se mantiene: geometría de `/setting`, tabla de 35 palabras de
`lld`, los dos `BUG()` y la inyección de fallos del parche `114`.

## 1. Bloques malos de fábrica (NAND-IBB-FABRICA)

### 1.1 Dónde están los bytes

El tema 14 concluyó «el volcado lógico no trae la lista y no hay NAND cruda». Es cierto para
los volcados lógicos (`dev_nflasha*.bin`), pero la lista **sí** está en los volcados de RAM
en chip que ya había en `analysis/camera-dumps/`:

| Fichero | Offset | Bytes | Tag |
|---|---|---|---|
| `20261103-swd-nflasha0-clave/sram_c0000000_64k.bin` | `0xC00` | `00 00 01 00 02 00 03 00 04 00 05 00 ff ff ff ff` | VERIFICADO EN BYTES |
| `20261108-swd-344a/esram-0xc0000000.bin` | `0xC00` | idéntico (terminador `0xFFFF` tras seis `u16`: 0,1,2,3,4,5) | VERIFICADO EN BYTES |
| `regiones-20261020/arm7sram_0x0_0x4000.bin` | `0x3F04` | `00 0c 00 c0` = puntero `0xC0000C00` a la lista | VERIFICADO EN BYTES |
| ídem | `0x3F08` | `06 00 00 00` = **6 entradas** | VERIFICADO EN BYTES |

Dos sesiones distintas (03-11 y 08-11-2026) dan la misma lista, y el `dev_info` del ARM7 la
cuenta: no es una reconstrucción, es la tabla que el cargador de Sony deja a `nand.ko`
(`mumin_devif_get_initial_bad_pblks`). **No hay ninguna otra marca**: el censo de MuMin
(`read_extra_of_top_pages(blk 0x0c, n 2036)`) recorre el área de usuario y no encuentra nada,
así que la NAND de esta cámara no tiene bloques malos fuera de los seis primeros, que son
justo los que el módulo se reserva (`.rodata+0x10` = `u16 0,1,2,3,4,5`, tema 14 §2).

Consecuencia: la placa HLE (`sony_a6000.c`, parche `111`) ya llevaba **la lista correcta** en
`PA 0xC0000C00`; el hueco real era el **chip**: un `state/*.nand` recién creado salía sin las
marcas de fábrica en el área extra y solo el `mark_bad_pblk` que hace MuMin al formatear
(`cmd 3`) dejaba rastro, que no es lo mismo que lo que ve un chip virgen.

### 1.2 Lo que hace ahora el modelo

`scripts/emu/maquina/127-nand-huecos.patch` (aplica con `patch -p1` sobre el árbol con los
parches `01…119` aplicados; `git apply --check` no aplica porque el árbol de QEMU no es un
repo git en `$E`):

* `nand_marcas_fabrica()` se llama al crear el fichero de respaldo (chip borrado de fábrica,
  con o sin fichero previo) y escribe `0x00` en los 8 B del **área extra de la página 0** de
  los bloques `{0,1,2,3,4,5}`.
* No marca la página como programada (`pg_set_prog`): una marca de fábrica no es una
  programación, y el bloque sigue leyéndose «vacío», como el bloque malo que el FTL nunca toca.
* Los bytes del marcador **no son observables** (no hay volcado del chip crudo, solo el
  dispositivo lógico): se escriben ceros porque es el único valor que el propio firmware
  escribe (`mark_bad_pblk`, `cmd 3`, con el búfer a cero de MuMin). Queda como pendiente
  `NAND-IBB-MARCA-REAL` (§8).
* Propiedad `bloques-malos` (`-global cxd90014-nand.bloques-malos=0,1,2,7`; `-` = ninguna)
  para que un test pueda ejercitar un bloque malo en el área de usuario; sin propiedad, la
  lista es la de la cámara.

MEDIDO (`qemu-system-arm -M sony-a6000,nand=state/t27-fresca.nand -S` sobre un fichero nuevo;
lectura directa del área extra, `DATA_SIZE = 2048·64·4096`):

```
bloques 0..8 página 0 extra: 0000000000000000 ×6, ffffffffffffffff ×3
bloque 12 (primer bloque de usuario): ffffffffffffffff
marcados: [0, 1, 2, 3, 4, 5]
```

que es exactamente lo que la cámara tiene en `0xC0000C00` más el censo vacío del área de
usuario.

## 2. El contenedor `PMHOME` de `nflasha23` (NAND-PMBP)

### 2.1 Formato, leído del volcado

`analysis/camera-dumps/nand-20261020/dev_nflasha23.bin` (1 048 576 B). No es una vfat
suelta: es **cabecera de 512 B + volumen FAT12 de 2047 sectores**, y los 1 MiB cuadran
exactos (`0x200 + 2047·512 = 0x100000`).

Cabecera (solo hay 14 bytes no nulos; el resto ceros y `0x55AA` al final):

| Offset | Bytes | Lectura |
|---|---|---|
| `0x1BC` | `02 00 01 20 20 00 01 00 00 00 ff 07` | entrada estilo MBR: estado `00`, CHS `02/00/01`, tipo `20`, CHS `20/00/01`, LBA 0, **2047 sectores** = 1 MiB − 1 |
| `0x1FE` | `55 aa` | firma |

El significado del tipo `0x20` y de los CHS no está descodificado (INFERENCIA: los pone el
escritor de Sony, no un disco estándar); se reproducen literales.

Volumen interior (base `0x200`): VBR con salto `E9 00 00`, **sin nombre OEM**, `bps=512`,
`spc=2` (clusters de 1 KiB), `reservados=1`, **2 FATs**, `entradas de raíz=512`,
`sectores=2047`, media `F8`, `sectores por FAT=3`, `hidden=1`, unidad `0x80`, **serial 0**,
etiqueta `NO NAME`, `FAT12`, `55AA`. FAT1 = FAT2. Directorio raíz en `0x1000`, datos en
`0x5000`, 1004 clusters.

Raíz: entrada de **etiqueta de volumen** (atributo `0x08`) con nombre
`PMHOME\0set ` (sí, con el NUL y `set ` dentro de los 11 B), y luego

| Entrada | cluster | tamaño | fecha `crtDate`/`wrtDate` |
|---|---|---|---|
| `FOR_MAC.URL` | 2 | 59 | `0x3E21` (2011-01-01) |
| `FOR_WIN.URL` | 3 | 59 | `0x3E21` |
| `INFO` (dir) | 4 | 0 | `0x0021` (1980-01-01), **también `LstAccDate`** |
| `LICENSE` (dir) | 5 | 0 | `0x0021` |

`INFO/` (bloque de 1 KiB a cero) lleva `.`, `..` y **`REGISTERURL`** (atributo `0x01`
solo-lectura, `crtTime=0x698C`, `crtDecena=0x64`, fecha `0x44EA`, cluster 715, 236 B) con la
URL de registro y **el número de serie de la cámara**: dato del usuario, no entra al repo ni
a la imagen salvo con `--pmbp-dump`. `LICENSE/` lleva los 20 ficheros de licencias, y sus
datos van en el mismo orden **ASCII sensible a mayúsculas** del nombre original del paquete
(`ATH…`, `CFG…`, `CLibrary…`, …, `WPASUPP…`, y después `apache.txt`, `dhcp.txt`, …), que es
exactamente el orden de `0650_prfile/PMBP` ordenado por nombre.

Relleno: los clusters de datos **no** se ponen a cero (el resto del último cluster queda
`0xFF`, como la NAND borrada); los clusters de directorio y el directorio raíz **sí** van a
cero. Todo lo demás de la partición es `0xFF`.

### 2.2 Comparación con el sintético

`mknand_synth.pmbp_partition()` reproduce la partición entera. Comando y resultado
(MEDIDO; `state/t27-final.bin`):

```
mknand_synth: nflasha23: contenedor PMHOME de 22 ficheros del actualizador + INFO/REGISTER.URL
mknand_synth: nflasha23 (PMBP): 23 ficheros frente a 23; contenido idéntico;
              faltan ninguno; 883 B distintos de 1048576
```

Los **883 B** que quedan son tres regiones dentro del **último cluster** de tres ficheros,
donde la cámara conserva texto de una versión anterior, más larga, del mismo fichero (no se
pueden reproducir sin modelar la historia del contenedor; a un lector FAT le son indiferentes
porque el tamaño de la entrada manda):

| Región | Bytes | Qué es |
|---|---|---|
| `0x503B..0x51FF` | 453 | cola del cluster 2 (`FOR_MAC.URL`, 59 B) a cero |
| `0xB13C7..0xB13FF` | 57 | cola del cluster 690 (`DHCP.TXT`, 967 B): `anted in S…` |
| `0xB508B..0xB51FF` | 373 | cola del cluster 706 (`NCURSES.TXT`, 2187 B): `), to deal…` |

Sin `--pmbp-dump` la diferencia sube a **1149 B**: se añaden los 236 B de `REGISTERURL`, su
entrada de directorio (26 B) y su cadena en las dos FAT (2 B × 2) — todo ello **por unidad**,
nunca inventado.

## 3. `-65537`: semántica (NAND-65537)

### 3.1 Estático (VERIFICADO EN BYTES)

`analysis/camera-extract/rootfs/kmod/nand.ko`, símbolo `muminblk_request` (`+0x1E0`, 676 B):

```
+0x214: e3e03801  mvn  r3, #0x10000      ; r3 = 0xFFFEFFFF = -65537
+0x218: e1550003  cmp  r5, r3             ; r5 = retorno de mumin_ext_{read,write}_scts
+0x21c: 1a000002  bne  +0x22c
+0x224: e3a010b9  mov  r1, #0xb9          ; línea 185 de muminblk.c
+0x228: ebfffffe  bl   __bug
```

`mvn r3, #0x10000` es la **única** instrucción del módulo que construye ese valor (no existe
como literal en `.text` ni en `.rodata`), así que el `-65537` del `BUG()` es este. El retorno
`+0x22C` es el que aparece en la pila de la cámara
(`analysis/camera-dumps/senser-shell-20261020-180946/shell.txt`: `muminblk_request 0x3f01f1e0`).

### 3.2 MEDIDO en el emulador: es fallo de dispositivo

El tema 14 no podía llegar porque `fallos=read:*:*:31` tumba el montaje. La vía que sí llega
es un fallo **después** del montaje: `fallos=write:0x19:*:31` (bloque físico 25, dentro del
área de usuario; el formateo inicial no lo toca, así que MuMin monta y el fallo aparece al
programar los datos del aprovisionamiento).

```
qemu-system-arm -M sony-a6000,debug-console=on,audiodev=snd0,nand=FRESCA.nand,provision=IMAGEN \
  -global cxd90014-nand.fallos=write:0x19:*:31 -audiodev none,id=snd0 -m 1G \
  -kernel firmware/unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked_unpacked/vmlinux.bin \
  -initrd provision/prov.cpio -display none -serial null -serial null -serial file:uart.log -monitor none
```

`uart.log` (MEDIDO, 1,3 s de invitado):

```
[    1.332855] MMD_MUMINBLK( 180[muminblk_request]) : Error : muminblk_transfer() failed : err = -65541
[    1.333212] MMD_MUMINBLK( 184[muminblk_request]) : Error : request=write, sector = 10752, nr_sects = 512, processed_sectors = 0
[    1.338106] MMD_MUMINBLK( 180[muminblk_request]) : Error : muminblk_transfer() failed : err = -65537
[    1.338419] MMD_MUMINBLK( 184[muminblk_request]) : Error : request=write, sector = 11264, nr_sects = 512, processed_sectors = 0
[    1.338967] kernel BUG at /home/jp10239/git-work/build/141H/.../driver/muminblk/muminblk.c:185!
[    1.347871] [<40041000>] (__bug+0x0/0x30) from [<3f01f40c>] (muminblk_request+0x22c/0x2a4 [nand])
```

Es el **mismo texto, el mismo número, la misma línea y el mismo retorno** que la cámara
(`~/.cache/a6000-emu/completo/arnes/reloj2/klog-hot.txt`: `__bug ← 
muminblk_request+0x22c/0x2a4 [nand]`). Por tanto:

* **`0xFFFEFFFF` = fallo de dispositivo** (resultado 31/32/33 del ARM7 → `lld` `0xFFFDFFFF`
  → MuMin lo devuelve como `0xFFFEFFFF`), y **la cámara hace `BUG()` y se cae**, no lo trata.
* El mismo fallo puede salir antes como `-65541` (`0xFFFEFFFB`) por el camino de asignación
  (sector 10752): MuMin distingue «no pude preparar el bloque» de «el dispositivo falló».
* `processed_sectors = 0` dice que el fallo es de la primera página del rango, no de una
  lectura parcial.

## 4. Lo que el generador reproduce ahora (y cómo se demuestra)

Cambios en `scripts/emu/maquina/mknand_synth.py` (fichero propio):

1. `table_sector()`: escribe las cuatro palabras de la cabecera de la tabla
   (`0x0C` = `0x040CDA9C`, `0x10` = 0, `0x14` = `0x0404A4F0`, `0x18` = 1) que antes quedaban a
   cero. Medidas en `dev_nflasha.bin` (0x20-10) y **repetidas iguales** en
   `nand-20261105-total/dev_nflasha.bin`, o sea que son del formateo y no cambian con el uso.
   No son un CRC de las filas (`crc32(0x20..0x200) = 0x29b42216`) ni de la tabla entera
   (`0x3cfe8014`): su significado queda abierto (pendiente `NAND-TABLA-CABECERA`).
2. `pmbp_partition()` / `Pmhome`: contenedor `PMHOME` completo (§2), con `--pmbp-dump`.
3. `vfat_files(..., subdirs=True)`: recorre subdirectorios, así entra `updater/dat4`
   (`21 03` = 3.21, 2 B) que antes se quedaba fuera; `setting_partition()` los coloca en su
   directorio.
4. `BAD_BLOCKS` y su nota al construir; `pmbp_files()`, `fat_files()` (lector FAT reutilizable
   con base y metadatos), `pmhome_files()`.
5. `--verifica DEV_NFLASHA.bin`: compara la imagen recién escrita con el volcado de la cámara
   en lo medido y sale con 0 si todo lo que difiere está explicado.

Comando único que lo demuestra (MEDIDO, desde el árbol del emulador, `rc=0`):

```
cd $A6000_COMPLETO/a6000-qemu
python3 -I tools/mknand_synth.py state/t27-final.bin --fw firmware --wbi data/wbi \
  --setting-dump $REPO/analysis/camera-dumps/nand-20261020/dev_nflasha2.bin \
  --pmbp-dump    $REPO/analysis/camera-dumps/nand-20261020/dev_nflasha23.bin \
  --verifica     $REPO/analysis/camera-dumps/nand-20261020/dev_nflasha.bin
```

```
NAND: 6 bloques malos de fábrica [0, 1, 2, 3, 4, 5] (marcas en el área extra, como la cámara…)
/setting: 830 clusters de 16384 B, 497 usados, 333 libres
/setting: …, psd.bin, updater/comp, updater/dat4
nflasha23: contenedor PMHOME de 22 ficheros del actualizador + INFO/REGISTER.URL
sector 0 (tabla de particiones): idéntico (0 B distintos de 512)
/setting: clusters/usados/libres (830, 497, 333) frente a (830, 496, 334) de la cámara DIFIERE
/setting: ficheros 21 frente a 20; faltan ninguno; sobran ['first_ssboot'] (explicado: lo trae el actualizador); tamaño distinto ['DmmConfig.bin'] (DmmConfig reconstruido del WBI, tema 14)
nflasha23 (PMBP): 23 ficheros frente a 23; contenido idéntico; faltan ninguno; 883 B distintos de 1048576
```

## 5. `/setting` de punta a punta (NAND-SETTING-DUMP)

### 5.1 Lo que faltaba

`--setting-dump` ya existía (tema 14) pero solo copiaba la **raíz** del vfat: se quedaba
fuera `updater/dat4`, que es justo el fichero con la versión instalada que
`docs/STATE.md` usa para bajar de versión. Ahora `vfat_files(subdirs=True)` lo trae y
`setting_partition()` lo mete en el directorio `updater` que crea el actualizador.

### 5.2 Resultado

* Sin volcado: 830 clusters, **206** usados, **624** libres → 418 clusters (6,8 MB) **más
  permisivo** que la cámara: es donde antes cabía el `mcopy` que en la cámara da `0x1043`.
* Con `--setting-dump`: 830 clusters, **497** usados, **333** libres, 21 ficheros, con
  `.etools`, `.hasp`, `facerec0-7`, `psd.bin`, `updater/comp` (0 B) y `updater/dat4`.

### 5.3 Por qué 497/333 y no 496/334

El volcado de la cámara **no** tiene `first_ssboot` (4 B): lo trae el actualizador y el
sistema lo borra en el primer arranque. El sintético lo mantiene (estado «recién instalado»,
que es lo que hace el arnés) y gana `dat4` (2 B): +1 cluster y −1 cluster respecto al tema 14,
o sea **333 libres, una menos que la cámara**. Nunca más permisivo. Queda como pendiente
`NAND-SETTING-FIRSTSSBOOT` decidir si conviene borrarlo para clavar el hueco exacto de la
cámara ya arrancada.

## 6. Diff que tiene que integrar el orquestador (`scripts/emu/completa.py`)

`completa.py` no es mío. Con esto, `completa.py nand` pasa los dos volcados y no hay que
recordar los argumentos a mano:

```diff
--- a/scripts/emu/completa.py
+++ b/scripts/emu/completa.py
@@
-def nand(paquete: Path | None, salida: Path, *, dump: Path | None = DUMP, setting: list[Path] = ()) -> Path:
+def nand(paquete: Path | None, salida: Path, *, dump: Path | None = DUMP, setting: list[Path] = (),
+         setting_dump: Path | None = SETTING_DUMP, pmbp_dump: Path | None = PMBP_DUMP) -> Path:
@@
         if dump is None:
+            extra = ["--setting-dump", str(setting_dump)] if setting_dump else []
+            extra += ["--pmbp-dump", str(pmbp_dump)] if pmbp_dump else []
             subprocess.run([sys.executable, "-I", str(E / "tools/mknand_synth.py"), str(img),
-                            "--fw", str(E / "firmware"), "--wbi", str(E / "data/wbi")], check=True, cwd=E)
+                            "--fw", str(E / "firmware"), "--wbi", str(E / "data/wbi"), *extra],
+                           check=True, cwd=E)
@@
 DUMP = ROOT / "analysis/camera-dumps/nand-20261020/dev_nflasha.bin"
+SETTING_DUMP = ROOT / "analysis/camera-dumps/nand-20261020/dev_nflasha2.bin"
+PMBP_DUMP = ROOT / "analysis/camera-dumps/nand-20261020/dev_nflasha23.bin"
```

Motivo: `completa.py nand --sintetica` es el único sitio que construye la NAND sin cámara;
sin estos dos argumentos, `/setting` sigue saliendo 6,8 MB más permisiva y `nflasha23` sale
como una vfat vacía inventada (lo que hacía antes este tema). Con ellos, la NAND sintética
coincide con la cámara en tabla de particiones (idéntica), `/setting` (±1 cluster explicado) y
`nflasha23` (883 B de restos históricos). Los volcados existen en el repo; si el orquestador
prefiere no depender de ellos por omisión, que los pase solo cuando existan
(`if SETTING_DUMP.is_file()`).

## 7. Parche y pruebas

* `scripts/emu/maquina/127-nand-huecos.patch` (100 líneas, un solo fichero
  `qemu/hw/block/cxd90014_nand.c`): `nand_marcas_fabrica()` + `nand_marca_mala()` + propiedad
  `bloques-malos`. Aplica limpio sobre el árbol con los parches `01…119` (MEDIDO:
  `patch -p1 --dry-run` + `patch -p1` + `ninja` OK; sin la propiedad el modelo se comporta
  igual que antes salvo el sembrado de un chip nuevo).
* `tests/test_emu_wbi_27_nand.py`: **9 pasan, 1 opt-in** (`A6000_EMU_RUN=1` arranca QEMU y
  exige `err = -65537`, `muminblk.c:185` y `muminblk_request+0x22c`; comprobado que pasa, 78 s).
  Cubre: la lista de bloques malos en las dos lecturas SWD y su contador en el ARM7, que el
  generador y el parche usan esa misma lista, cabecera/geometría/etiqueta del contenedor,
  reproducción de `nflasha23` (883 B acotados a tres regiones), que sin `--pmbp-dump` no se
  inventa `REGISTERURL`, la tabla de particiones idéntica, `/setting` con `--setting-dump`
  (830/497/333, `dat4` = `21 03`) y el `mvn r3,#0x10000` del `BUG()` de la línea 185.
* Comprobaciones del repo: `python3 scripts/audit/check_order.py` → «ORDEN: todo cumple»;
  `pytest tests/test_order.py -q` → 2 pasan; `tests/test_emu_wbi_14_nand.py` +
  `tests/test_emu_wbi_27_nand.py` → 15 pasan, 2 skips; `ruff check` limpio en lo tocado;
  `mypy` limpio en el test nuevo.

## 8. Pendientes nuevos (IDs propuestos; no edito `docs/PENDIENTES.md`)

| ID | Por qué | Criterio de cierre |
|---|---|---|
| **NAND-IBB-MARCA-REAL** | Los bytes del marcador de bloque malo son `0x00` por INFERENCIA (lo único que escribe el firmware); no hay volcado del chip crudo que lo confirme. | Volcado del área de repuesto de los bloques 0..5 (programador o `dbg_read_raw_page` en la cámara) que muestre el valor real; si no es 0, cambiar `nand_marca_mala`. |
| **NAND-TABLA-CABECERA** | Las cuatro palabras de `0x0C..0x1C` del sector 0 se reproducen literales; su significado (¿generación, puntero, contador de formateo?) no está descodificado. | Decompilar `mumin_setup_partition`/`mumin_pbm_mount` en `nand.ko` y ver qué campos lee y escribe; o formatear dos NAND sintéticas con contenido distinto y comparar. |
| **NAND-PMBP-LECTOR** | El contenedor se reproduce, pero no hay ninguna medida de que el **invitado** lo lea: quién monta `PMHOME` (`M_MEDIA_PMBP` en el log de la UI) y qué hace con `INFO/REGISTERURL`. | Arrancar el emulador con la NAND nueva y ver en el log del invitado el montaje de `nflasha23` y al menos una lectura de `FOR_MAC.URL`, igual que la cámara. |
| **NAND-SETTING-FIRSTSSBOOT** | El sintético mantiene `first_ssboot` (4 B) y por eso tiene 1 cluster menos libre que la cámara ya arrancada. | Decidir si el arnés debe imitar «recién instalado» (como ahora) o «ya arrancado»; si lo segundo, no copiarlo y dejar 334 libres. |

## 9. Riesgos

* Sembrar marcas de fábrica en un chip nuevo cambia el estado inicial de cualquier NAND
  sintética que se regenere: las NAND antiguas (sin marcas) siguen funcionando, pero un
  `--reflink` de una vieja no se parece a un chip virgen. Regenerar con
  `completa.py nand --sintetica`.
* `--pmbp-dump` mete datos de la cámara (`INFO/REGISTERURL` lleva el número de serie): la
  imagen no va al repo, igual que `--setting-dump`.
* El `BUG()` de `-65537` es un *panic* real de la cámara: si alguien deja
  `fallos=write:…:31` en un perfil, el arranque se cae como en la cámara (a propósito).
* El parche `127` no toca el camino de datos sin propiedad, pero **sí** cambia el contenido
  del fichero `.nand` al crearse: cualquier comparación de hashes de un `.nand` anterior con
  uno nuevo fallará en el área extra (16 B: 6 bloques × 8 B de la página 0).
