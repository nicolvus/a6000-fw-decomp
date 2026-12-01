# Tema 14 — NAND, FTL y MuMin: layout, errores de lectura y `/setting`

EMU-WBI-100 · agente `t14-nand` · rama de trabajo propia, sin commit (integra el orquestador).

Etiquetas: **MEDIDO** (ejecutado o leído en una captura, con ruta), **VERIFICADO EN BYTES**
(offset/fichero/hash), **INFERENCIA** (se deduce del código), **HIPÓTESIS** (a probar, con
criterio de cierre).

## 0. Resumen

1. **Mapa de particiones y de bloques** (§1, §2): 30 ventanas `nflasha` en `partinf.conf`, NAND de
   2048 bloques × 64 páginas × (4096 + 8) y los 6 bloques que MuMin se reserva.
2. **Condiciones exactas de error** (§3): la tabla que traduce el resultado del ARM7 al error de
   `lld` está en `lld.ko .rodata+0` con 35 palabras; `nand.ko` tiene **dos** `BUG()` y solo dos:
   `muminblk.c:185` (`err == −65537`) y `mumin_lzp.c:346` (límite del SG del LDEC).
3. **El emulador ya falla como la cámara con los mismos datos** cuando se le inyecta el código del
   chip: con el resultado 12 del ARM7, MuMin imprime `mumin_mount() failed...[-65539]` (MEDIDO), que
   es el mismo texto y el mismo número que sacaría la cámara porque **el módulo es el mismo**.
4. **`/setting` de la NAND sintética no era la de la cámara** (§5): 12 ficheros y 10 190 848 B libres
   frente a 22 ficheros y 5 472 256 B libres de la cámara — o sea, **4,7 MB más permisiva**, que es
   justo el hueco donde la cámara da `0x1043` (`docs/runbook-setting-llena.md`). Corregido en
   `mknand_synth.py`: geometría mkdosfs exacta (830 clusters, 3 sectores de FAT) y
   `--setting-dump` para traer los ficheros por unidad. Con el volcado de la cámara: 830/496/**334**
   libres, idéntico.
5. **Parche `114-nand-fiel.patch`**: inyección de fallos por propiedad en el modelo de NAND (lectura,
   programa, borrado, estado ECC) para poder reproducir cualquier camino de error sin inventar la
   imagen; apagado por defecto (sin propiedad el modelo se comporta igual que antes).

## 1. Mapa de particiones (VERIFICADO EN BYTES)

`firmware/extracted/fw321/firmware.tar_unpacked/0300_partconf/partinf.conf`; las 30 filas están
también en el sector 0 de la NAND (magia `82461.00`, `u32` con el número de filas y luego
`(inicio, tamaño, tipo, flags)`), que es lo que lee `mumin_setup_partition` (`nand.ko@0x13f4`,
mensajes `error read partition table: %d` / `error unknown partition table`).

| `nflasha` | inicio | tamaño | tipo | contenido / notas |
|---|---|---|---|---|
| 1 | 0x00040000 | 6 MB | 1 | núcleo del actualizador (zImage+initrd), TPZL 0x4C5A5054 |
| 2 | 0x00640000 | 13 MB | 1 | `/setting` vfat12 (ver §5) |
| 3 | 0x01340000 | 30 MB | **3** | sistema principal; TPZL (`LZPT`), el ldec lo descomprime |
| 4 | 0x03140000 | 10 MB | 0 | MPR Flash Backup (`backup.ko`); `endupdate.sh` lo borra |
| 5 | 0x03B40000 | 60 MB | 2 | WBI (warm boot image); el `nflasha5` del paquete solo escribe la cabecera `invl` |
| 6 | 0x07740000 | 5 MB | 1 | Jiritsu; vfat (la cámara lo tiene formateado, 318→1278 clusters según tamaño) |
| 7 | 0x07C40000 | 4 MB | **3** | rootfs cramfs, TPZL |
| 8, 9 | 0x08040000 | 0 | 0 | reservadas, tamaño 0: `mumin_setup_partition` no las registra |
| 10 | 0x08040000 | 5 MB | 1 | Work (`config.spec`) |
| 11 | 0x08540000 | 6 MB | 1 | Log |
| 12, 13, 14 | 0x08B40000 | 0 | 0 | reservadas |
| 15 | 0x08B40000 | 100 MB | **3** | user cramfs, TPZL |
| 16 | 0x0EF40000 | 82.75 MB | **3** | Android system, TPZL |
| 17 | 0x14200000 | 99.75 MB | 1 | Android data (ext3) |
| 18 | 0x1A5C0000 | 20 MB | 1 | LensData, vfat |
| 19–22 | 0x1B9C0000 | 0 | 0 | reservadas |
| 23 | 0x1B9C0000 | 1 MB | 1 | PMBP: contenedor `PMHOME`, **no** vfat (§6) |
| 24–30 | 0x1BAC0000 | 0 | 0 | reservadas (Customer Group) |

Imagen lógica total: 0x1BAC0000 = 464 257 024 B (coincide con la NAND sintética, MEDIDO).
Los volcados de la cámara están en `analysis/camera-dumps/nand-20261020/dev_nflasha*.bin`
(1, 2, 3, 4, 5, 6, 7, 10, 11, 15, 16, 17, 18, 23) y la imagen completa en `dev_nflasha.bin`
(495 976 448 B, MEDIDO).

## 2. Mapa de bloques (VERIFICADO EN BYTES + INFERENCIA)

* Chip: **1 die, 1 plano, 2048 bloques × 64 páginas × (4096 datos + 8 extra vistos por el ARM7)**
  (`lld.ko` `dev_info` en SRAM+0x3F00: `n_pblks/die=0x800`, `max_bad=0x2E`, ECC thresh 4;
  `hw/block/cxd90014_nand.c` del emulador, cabecera).
* **Bloques que MuMin se reserva: `{0,1,2,3,4,5}`.** VERIFICADO EN BYTES: `nand.ko .rodata+0x10` =
  `0x00010000 0x00030002 0x00050004` (u16 0,1,2,3,4,5) y es lo que `mumindrv_init` añade a la lista
  de bloques malos iniciales (`gets_initial_bad_pblks`), que en la placa HLE vive en PA 0xC0000C00
  (`00 00 01 00 02 00 03 00 04 00 05 00 FF FF`).
* Bloques de usuario: **0x0c … 0x7ff** (2036 bloques). MEDIDO en el protocolo: MuMin pide
  `read_extra_of_top_pages(blk 0x0c, n 2036)` para censar los bloques malos.
* Metadatos del FTL: PBI (por die), VBI + VBI-add, EBM/EBI y PBM/PAB, y la tabla de particiones
  (sector 0 del dispositivo lógico). Los nombres y el orden están en los símbolos de `nand.ko`
  (`mumin_pbi_*`, `mumin_vbi_*`, `mumin_ebm_*`, `mumin_pbm_*`, `mumin_vbm_*`) y el detalle en
  `docs/reference/NAND_PROTOCOL.md` §3–§4 del emulador.
* El **bloque Backup** (`nflasha4`, MPR) y el WBI (`nflasha5`) son particiones normales del FTL: no
  hay bloques reservados aparte para ellas.

## 3. Condiciones exactas de error

### 3.1 Traducción del resultado del ARM7 (VERIFICADO EN BYTES)

`lld.ko`: `boss_lld_local_change_lld_ans_from_firm` (`+0x2154`) hace `r0 = res − 11`,
`cmp r0, #0x22` (34 → 45) y `ldr r0, [.rodata+0 + 4*r0]`; fuera de rango devuelve 0.
Tabla de 35 palabras en `lld.ko .rodata+0` (la comprueba un test):

| resultado ARM7 | lld | significado |
|---|---|---|
| 0 | 0 | OK |
| 11 | 0xFFFDFFFA (−131078) | ECC corregido (dato válido) |
| 12 | 0xFFFDFFFB (−131077) | ECC incorregible |
| 13 | 0xFFFDFFF0 (−131088) | página borrada/vacía |
| 14 | 0xFFFFD8EF (−10001) | parámetro |
| 31, 32, 33 | 0xFFFDFFFF (−131073) | fallo de dispositivo → `recovery_check` |
| 34 | 0xFFFDFFF8 (−131080) | fallo de borrado |
| 35 | 0xFFFDFFF9 (−131079) | fallo de programa |
| 36 | 0xFFFFD8ED (−10003) | timeout (también `recovery_check`) |
| 40…45 | 0xFFFFD8EC (−10004) | — |
| resto | 0 | OK |

### 3.2 Códigos de MuMin (MEDIDO en el emulador + VERIFICADO EN BYTES)

`nand.ko` **no** propaga el código de `lld` tal cual: lo traduce a su propio espacio `0xFFFExxxx`.
MEDIDO hoy en el emulador (ver §4): con el ARM7 devolviendo 12, MuMin imprime
`mumin_mount() failed...[-65539]` = `0xFFFEFFFD`, y `0xFFFEFFFD` es, VERIFICADO EN BYTES, una de las
constantes que `nand.ko` tiene en sus literales (también `0xFFFEFFFB`, `0xFFFEFFFC`, `0xFFFEFFFE`,
`0xFFFEFFF9`, `0xFFF7FFFx` para el EBI y `0xFFFBFFFx` para el EBM). O sea: el mismo dato (una página
con ECC incorregible) produce el mismo número en cámara y en emulador, porque **es el mismo binario**.

### 3.3 Los dos `BUG()` de `nand.ko` (VERIFICADO EN BYTES)

El módulo no tiene `__bug_table`: cada `BUG()` es `bl __bug(__FILE__, __LINE__)`.

1. **`muminblk.c:185`** en `muminblk_request` (`+0x1e0`), tras imprimir
   `<3>muminblk_transfer() failed : err = %d` (línea 180) y
   `request=%s, sector = %u, nr_sects = %u, processed_sectors = %u` (línea 184):

   ```
   03f4: e3e03801   mvn  r3, #0x10000     ; r3 = 0xFFFEFFFF = −65537
   03f8: e1550003   cmp  r5, r3           ; r5 = ret de mumin_ext_read_scts/mumin_ext_write_scts
   03fc: 1a000002   bne  +0x40c
   0404: e3a010b9   mov  r1, #0xb9        ; 185
   0408: eb…        bl   __bug            ; r0 = "…/muminblk/muminblk.c"
   ```

   **MEDIDO que se alcanza de verdad**: en `~/.cache/a6000-emu/completo/arnes/reloj2/klog-hot.txt`
   (61,80 s) el invitado hace `__bug+0x0/0x30 ← muminblk_request+0x22c/0x2a4 [nand]` y la pila de la
   excepción lleva `fffeffff`; las direcciones de la cámara
   (`analysis/camera-dumps/senser-shell-20261020-180946/shell.txt`: `muminblk_request 0x3f01f1e0`,
   `nand` en `0x3f01f000`) sitúan ese retorno en `+0x22c`, que es exactamente el de esta llamada.
   **HIPÓTESIS**: `0xFFFEFFFF` es la traducción de `0xFFFDFFFF` (fallo de dispositivo). Cierre: con
   el parche 114 y `fallos=read:*:*:31` sobre una NAND ya montada (o leyendo el literal en un
   `nand.ko` 4.x), MuMin debe imprimir `−65537`. Hoy no se puede cerrar porque el 31 dispara
   `recovery_check` y el montaje se cae antes de llegar a `muminblk_request` (MEDIDO: con 31 el
   arranque se queda tras cargar `lld.ko`).
2. **`mumin_lzp.c:346`** en `muminlzp_request` (`+0x1d24`): `mvn r3,#0x20000` compara con
   `0xFFFDFFFF` (fallo de dispositivo → reintento) y en el bucle de la lista scatter/gather hay
   `movw r1,#0x15a` (346) + `bl __bug` cuando la longitud que trae la lista supera la pedida
   (`if (sb > r5)`). Es el BUG del camino LDEC (TOC `LZPT`).

### 3.4 TOC TPZL y LDEC (INFERENCIA desde los símbolos y el protocolo)

Las particiones de tipo 3 (`nflasha3/7/15/16`) llevan cabecera `LZPT` (`0x4C5A5054` = "TPZL" en
memoria). `muminlzp_register` lee la cabecera, construye el *tulist* (TOC) y crea el dispositivo de
bloques; si el TOC no cuadra, imprime `[LDEC ERR]ldec tulist initilization failed` y no hay
`/dev/nflashaN`. En lectura (`muminlzp_request`) los errores posibles son los del módulo:
`[LDEC WARN]ECC uncorrectable error happened`, `[LDEC WARN]ECC correctable error happened`,
`[LDEC WARN]ECC handle(mumin_refresh) failed, start_ltu = %d, num_refresh_ltu = %d, ret=%x`,
`[LDEC ERR]mumin_devif_wait_trans : %d`, `[LDEC ERR] DMA status = %d`,
`[LDEC WARN]Offset for lded_read should be 0, current = %d, please check img` y
`[ERR] LDEC request error : %d %s`. El modelo de `ldec` del emulador devuelve 12 si encuentra una
página sin programar en el rango pedido (documentado en `NAND_PROTOCOL.md` §5), que en la cámara es
un dato corrupto: **no es más permisivo**, y ahora se puede forzar con `fallos=read:*:*:12`.

## 4. El emulador ya falla igual (MEDIDO)

Comando (nand.ko arrancado con el initrd de aprovisionamiento, UART2 a fichero):

```
qemu-system-arm -M sony-a6000,debug-console=on,audiodev=snd0,nand=NAND \
  -global cxd90014-nand.fallos=read:*:*:12 -audiodev none,id=snd0 -m 1G \
  -kernel …/nflasha3_unpacked_unpacked/vmlinux.bin -initrd provision/prov.cpio \
  -display none -serial null -serial null -serial file:uart.log -monitor none
```

Salida (`uart.log`, 5,57 s):

```
[    5.569642] MMD_MUMINBLK( 147[init_mumin]) : Error : mumin_mount() failed...[-65539]
[    5.571234] MMD_MUMINBLK( 450[muminblk_init]) : Error : init_mumin() failed...[-65539]
[    5.572401] MMD_MODULE( 167[mumindrv_init]) : Error : failed to muminblk_init()
```

Sin la propiedad, la misma NAND borrada se formatea (`mumin_mount()failed, erase all blks except bad
blks...`) y `/proc/partitions` lista los `nflasha*`. Esto es lo que convierte «fallar igual» en algo
comprobable: el texto y el número los pone el `nand.ko` de la cámara.

## 5. `/setting` (nflasha2): qué difería y qué se ha corregido

Volcado de la cámara `analysis/camera-dumps/nand-20261020/dev_nflasha2.bin` (13 631 488 B) frente a
la NAND sintética de antes de este tema (MEDIDO con `mdir` y con el lector nuevo):

| | cámara (20-10) | sintética anterior | sintética con `--setting-dump` |
|---|---|---|---|
| sectores / clusters | 26 624 / **830** | 26 624 / **828** | 26 624 / **830** |
| sectores de FAT | **3** | **32** | **3** |
| ficheros en raíz | 22 | 12 | 23 |
| bytes usados | 7 855 142 | 3 203 210 | 7 852 514 + relleno |
| **libres** | **5 472 256 B (334 cl)** | **10 190 848 B (622 cl)** | **5 472 256 B (334 cl)** |

Ficheros que la cámara tiene y el actualizador **no** trae (por eso faltaban): `psd.bin` (4 182 016),
`facerec0-7.bin` (8 × 57 888), `.hasp` (88), `.etools` (4 096) y `updater/dat4` (2). Los que sí trae
(`init_bk.bak` 1 346 048, `facedmy.bin` 51 200, `kemco.txt` 2 516, `first_ssboot` 4) ya se copiaban.
`DmmConfig.bin` reconstruido: 94 912 B frente a 97 544 de la cámara (diferencia de la tabla de `dmm`,
no de espacio).

**Por qué importa**: el `0x1043` de `docs/runbook-setting-llena.md` es `make_init_bk.sh`
(`rm iniok; tar cvf /setting/init_bk.bak data/`) llenando `/setting` en un apagado tipo 8. Con 288
clusters de más, el `mcopy` del emulador (`scripts/emu/instala_paquete_nand.py`) **cabe donde la
cámara no cabe**: era el defecto de fidelidad más grande del tema.

Cambios en `scripts/emu/maquina/mknand_synth.py` (fichero propio):

* `geometry(size)`: tamaño de la FAT y número de clusters como el mkdosfs de Sony. Comprobado contra
  las cuatro particiones vfat de la cámara: `nflasha2` 830/3, `nflasha10` 318/1, `nflasha11` 382/2,
  `nflasha18` 1278/4 (todas 512 B/sector, 32 sectores/cluster, 1 reservado, 1 FAT, 512 entradas,
  media 0xF8).
* `blank_fat(size)`: formatea él mismo (sin `mkfs.vfat`, que en este host daba 32 sectores de FAT)
  con el BPB de la cámara; el serial queda `0000-00A6` (el de la cámara es por unidad: no se inventa).
* `vfat_files(dump)`: lector vfat (LFN incluidos) para traer de un `dev_nflasha2.bin` real los
  ficheros por unidad; `--setting-dump FICHERO` los añade.
* `setting_usage(image)`: contabilidad (clusters, usados, libres) desde la FAT, que es lo que ve el
  invitado; se imprime al construir y avisa cuando falta el volcado.
* Se elimina la dependencia de `mkfs.vfat` (antes `blank_fat` lo llamaba por `subprocess`).

Diff que tiene que integrar el orquestador para que el flujo lo use (no es mío el fichero):

```diff
--- a/scripts/emu/completa.py
+++ b/scripts/emu/completa.py
@@
-def nand(paquete: Path | None, salida: Path, *, dump: Path | None = DUMP, setting: list[Path] = ()) -> Path:
+def nand(paquete: Path | None, salida: Path, *, dump: Path | None = DUMP, setting: list[Path] = (),
+         setting_dump: Path | None = None) -> Path:
@@
         if dump is None:
+            extra = ["--setting-dump", str(setting_dump)] if setting_dump else []
             subprocess.run([sys.executable, "-I", str(E / "tools/mknand_synth.py"), str(img),
-                            "--fw", str(E / "firmware"), "--wbi", str(E / "data/wbi")], check=True, cwd=E)
+                            "--fw", str(E / "firmware"), "--wbi", str(E / "data/wbi"), *extra],
+                           check=True, cwd=E)
```

Motivo: `completa.py nand --sintetica` es el único sitio que construye la NAND sin cámara; sin pasar
`--setting-dump analysis/camera-dumps/nand-20261020/dev_nflasha2.bin` sigue siendo 4,7 MB más
permisiva. (Un `--setting-dump` por omisión con ese volcado, cuando exista, es lo razonable.)

## 6. Lo que sigue difiriendo (y por qué no se toca a la ligera)

| dato | cámara | emulador hoy | etiqueta |
|---|---|---|---|
| bloques malos iniciales | 6 reservados + los de fábrica (≤ 46/die) | solo los 6 reservados | MEDIDO/INFERENCIA: el volcado lógico no trae la lista y no hay NAND cruda |
| estado ECC por página | 0/1/2 según el chip | siempre 0 salvo `fallos=ecc:…` | VERIFICADO EN BYTES (el modelo escribía 0 fijo) |
| `nflasha23` (PMBP) | contenedor `PMHOME` (magia en +0x1000: `PMHOME\0set \x08`, tabla de `FOR_MAC URL`, `FOR_WIN URL`, `INFO`… = `0650_prfile/PMBP` del actualizador) | una vfat vacía (inventada) | MEDIDO: 740 417 B no-FF en la cámara |
| `nflasha4` (MPR) | registros de `backup.ko` | 0xFF (borrado) | MEDIDO; el propio `endupdate.sh` lo borra tras cada actualización |
| `/setting/updater/dat4` | 2 B (`20 03` = 0320) | no existe | MEDIDO; lo escribe el actualizador (`ud_datcnv`) |
| `DmmConfig.bin` | 97 544 B | 94 912 B (reconstruido del WBI) | MEDIDO |

Pendientes que propongo (IDs nuevos, fila nueva; **no edito `docs/PENDIENTES.md`**):

* **NAND-IBB-FABRICA**: falta la lista de bloques malos de fábrica de la cámara. Cierre: `nand_ioc_get_*-phys_blocks`
  desde la shell de la cámara (o `dev_info` por SWD) y pasarla a la placa HLE por propiedad.
* **NAND-PMBP**: modelar el contenedor `PMHOME` de `nflasha23`. Cierre: volcado de la cámara +
  `0650_prfile/PMBP` y `/dev/nflasha23` montando lo mismo en cámara y emulador.
* **NAND-65537**: cerrar el significado de `0xFFFEFFFF` (§3.3). Cierre: una ejecución con
  `fallos=read:*:*:31` en la que el montaje ya esté hecho.
* **NAND-SETTING-DUMP**: que `completa.py` pase `--setting-dump` (§5). Cierre: `mdir` del `/setting`
  emulado con 334 clusters libres y el `0x1043` reproducible llenando la partición.

## 7. Parche y pruebas

* `scripts/emu/maquina/114-nand-fiel.patch` (aplica con `patch -p1 --dry-run` y con
  `git apply --check` sobre 28455f9 + `01-loader3-escalera-wbi.patch`): propiedad `fallos` en
  `cxd90014-nand` con `read:blk:page:code`, `write:blk:page:code`, `erase:blk:code`,
  `ecc:blk:page:status` (`*` = cualquiera). Un fallo de programa deja la página sin escribir (no es
  más permisivo), un fallo de borrado sale también en la máscara MSB-first del cmd 11 y el estado ECC
  llega a MuMin por `read_extra_of_top_pages`/`read_extra_pagegroup`. Sin la propiedad, camino
  idéntico al de antes (los `out` siguen a 0 y no hay ninguna rama nueva tomada).
* `tests/test_emu_wbi_14_nand.py`: 6 pruebas en verde y 1 opt-in (`A6000_EMU_RUN=1`) que lanza QEMU.
  Comprueban: los dos `BUG()` y sus líneas (185, 346) más el `__FILE__` de cada uno, la tabla de 35
  palabras de `lld`, la geometría de `/setting` (830 clusters, FAT de 3 sectores), el llenado del
  `/setting` de la cámara (7 855 142 B, 334 clusters libres) y que la sintética a secas es más
  permisiva. La opt-in reproduce el §4 y exige el texto exacto de MuMin.

## 8. Riesgos

* La inyección de fallos es una herramienta de prueba: si alguien la deja puesta en un perfil, el
  arranque falla igual que con una NAND rota (a propósito, pero conviene saberlo).
* El cambio de geometría de la FAT invalida NAND sintéticas ya construidas (2 clusters de diferencia
  en `/setting`): hay que regenerarlas con `completa.py nand --sintetica`, no reutilizar las viejas.
* `--setting-dump` mete datos de la cámara (calibración) en la imagen: son de Sony y del usuario,
  nunca al repo (la carpeta ya está ignorada).
