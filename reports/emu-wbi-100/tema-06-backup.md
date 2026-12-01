# Tema 6 — Backup: formato, propiedades y persistencia entre arranques

Estado: **cerrado en lo estático y en el formato; parcial en el arranque doble** (el 2.º arranque en QEMU quedó
bloqueado por RAM compartida, §8). Rama de trabajo `emu-wbi-100/t06-backup`; sin commits (los integra el orquestador).

Pregunta clave del tema: **¿un factor de apagado guardado persiste entre arranques y dispara el apagado
siguiente?** Respuesta: **no por la Backup**. No hay ningún camino de código que escriba el registro de factor de
apagado (`g_off_factor`, `upm.ko .data+0x608`) en la Backup, y además, en un arranque desde instantánea
(`0x51000F = 0x0B`) `backup.ko` **se niega a guardar** (`backup_suspend`, «Backup is not saved (SSBI)»). Evidencia y
matices en §6.

---

## 1. Mapa de la Backup (VERIFICADO EN BYTES + INFERENCIA de código)

La «RAM Backup» es una imagen de fichero copiada a RAM. `backup.ko` (`backupfile_init`, `0x53a4`) lee **la primera
palabra del fichero** y usa ese valor como **dirección física de destino**; por eso el fichero empieza por su propia
PA. El valor real es `0x82EC0000` en los 31 volcados de cámara y en el emulador. Ficheros:

- `analysis/camera-dumps/<captura>/backup_mem.bin` (copia de RAM) y `backup_flash.bin` (la del NAND): 31 parejas,
  todas de 852 647 B. La del NAND es `/setting/Backup.bin` (y `Backup.bak`, §4).
- Volcado de RAM del emulador (este tema): `pmemsave 0x82EC0000 0xD1000` con el paquete 4.20 arrancando su WBI.

### 1.1 Cabecera (`0x00`–`0xFF`) — MEDIDO en los 31 volcados y en el emulador

| offset | tamaño | valor medido | significado (fuente) |
|---|---|---|---|
| `+0x00` | u32 | `0x82EC0000` | PA de destino; `backupfile_init` la lee del fichero y hace `arch_phys_to_cache` |
| `+0x04` | u32 | `0xAAAAAAAA` | *cookie*; `backupfile_init`/`Data_GetCookie` la exigen (`Data_init`, `0x53a4`) |
| `+0x08` | u32 | `0x00000001` | marca; copiada tal cual, sin uso visible en `backup.ko` (INFERENCIA) |
| `+0x0C` | 4 B | `"BK4\0"` | revisión; `Data_init` rechaza lo que no sea `BK4` (y `Data_GetHeaderSize` admite `BK3`/`BK2`) |
| `+0x10` | u32 | `403` (`0x193`) | nº de subsistemas (`ns`) |
| `+0x14` | u32 | `17167` (`0x430F`) | nº de propiedades (`np`) |
| `+0x18` | u32 | `0x19CE0` | offset del área de datos |
| `+0x1C` | u32 | `746951` | tamaño del área de datos |
| `+0x20` | u32 | `0x0579CFD6` (cámara 20-10) | checksum de cabecera (§2) |
| `+0x24`–`+0xFF` | — | ceros | reservado |

`total = doff + dsz = 852 647` B, exactamente el tamaño del fichero.

### 1.2 Tabla de subsistemas y tabla de propiedades (INFERENCIA de `Data_init`/`Data_SearchId`)

- **Tabla de subsistemas**: `0x100 + 6*sub`, entrada `{u16 count; u32 first}` (`Data_SearchId` `0x3e60`: lee u16 en
  `+0`, u32 en `+2`). `403` entradas → ocupa `0x100`–`0xA6E`.
- **Tabla de propiedades**: `ptab = 0x100 + 6*ns`, entrada de **6 B** por propiedad (`es = 6` para BK4/BK3; **5 B**
  para BK2): `{u16 attr; u32 puntero}` con `puntero = (tamaño << 24) | offset`.
  - `attr` se devuelve como u16 (`Data_GetAttr` `0x4528`): los valores vistos son `0x0000, 0x0001, 0x0002, 0x0008,
    0x0040, 0x0050, 0x0060, 0x0068, 0x000A, 0x0070`. `bit0` = «protegida» (`Backup_write_core` `0x914`: `tst r0,#1`
    → rechaza la escritura si `Data_GetID1() != 1`).
  - `tamaño`: `0` y `0xFF` son **variables**; `Data_GetSize` (`0x4358`) devuelve la u16 que hay *en* el offset, y
    `Data_GetDataPt` (`0x40ac`) salta `+4` (caso `0`) o `+2` (caso `0xFF`). El resto es tamaño fijo.
  - `puntero == 0xFFFFFFFF` ⇒ propiedad borrada (`Data_SearchId` `0x3f0c: cmn r3,#1`).
  - Acceso: `sub = id >> 16`, `idx = id & 0xFFFF`; `entrada = ptab + 6*(first[sub] + idx)`.

Esto coincide **exactamente** con lo que replica `provision/a6kcopy.c` (`bk_map`/`bk_find`), que es de donde salió
el modelo del arnés; la diferencia es que `a6kcopy` no comprobaba la *cookie* ni aceptaba `BK3` (§7).

### 1.3 Tamaño y nombres

`/setting/Backup.bin` y `/setting/Backup.bak` son ambos de **852 647 B** en la cámara
(`analysis/camera-dumps/nand-20261020/dev_nflasha2.bin`, `mdir`), idénticos entre sí en ese volcado (mismo SHA-256).
`/setting/init_bk.bak` (1 346 048 B) es otra cosa: no tiene cabecera BK (empieza `data/`), es el juego inicial que
trae el paquete (§5).

---

## 2. Checksum (VERIFICADO EN BYTES + código)

`Data_CalChecksum(datos, len)` (`backup.ko 0x49c0`):

```
ck = *(u32*)(datos+0x20);  *(u32*)(datos+0x20) = 0
suma = Σ datos[i]  para i in [0, len)          ; con el campo ya a cero
*(u32*)(datos+0x20) = ck                        ; restaura
```

Es decir: **suma de bytes módulo 2^32 con los 4 B de `+0x20` excluidos** (`len` = `total`). `a6kcopy.bk_sum` hace
lo mismo saltándose `0x20..0x23`, y las 31 parejas de volcados de cámara cumplen `ck == suma` (test
`test_cabecera_y_checksum_de_los_volcados_de_camara`). `Data_SetChecksum`/`Data_GetChecksum` (`0x4964`/`0x4994`)
solo escriben/leen esos 4 B.

**Dónde se recalcula (INFERENCIA de las reubicaciones de `backup.ko`)**: únicamente en
`backupfile_save` (`0x57a4`, `0x5810`), `backupfile_save_file` (`0x5a50`, `0x5be0`) y en las rutas de servicio
`senser_cmd_save`/`senser_cmd_preset_data_write` (`0x9144`, `0x9508`) y de comprobación (`0xabb8`, `0xbbf8`).
**`Backup_write_core` no lo toca**: una escritura de propiedad deja el checksum de RAM **viejo** hasta el siguiente
guardado. Medido en el emulador (§6): tras el arranque de la WBI 4.20 la copia de RAM tiene `ck = 0x0579CFD6`
(el del fichero original) y la suma real `0x0579D188` (**stale**, +434). En cambio los 31 volcados de cámara están
siempre en fase — o el volcado se toma tras un `Backup_sync`, o la ruta del volcado recalcula (queda abierto, §9).

---

## 3. Quién escribe cada id

Ids y funciones salen de las tablas de reubicación de `upm.ko`/`udate.ko`/`backup.ko` (`analysis/camera-extract`),
es decir del código real; los valores, de los volcados.

| id | attr | tamaño | quién lo escribe | valor medido |
|---|---|---|---|---|
| `0x0051000F` | `0x0002` | 1 | **Loader3** en cada arranque en frío/WBI (MODE); el board emulado, en el HOT | `01` COLD, `02` HOT, `0B` SS |
| `0x00510027` | `0x0000` | 1 | no lo escribe ningún módulo del extracto (lo pone la escalera BIS/CIPA) | `01` en los 31 volcados |
| `0x00510013/14/20/23/36` | `0x0002`/`0` | 1–4 | **escritor no identificado**: `upm.ko` solo los lee (`k_upm_setup_boot_factor`, `0xc268`–`0xc2bc`); ningún módulo del extracto llama a `Backup_write` con esos ids (Loader3/servicio, no cubierto) | `0x510014=0xFFFFF5F6`, … |
| `0x0092001A` | `0x000A` | 4 | `upm.ko` `Backup_write` en `0xcb d0`/`0xde34`/`0xdeb4` | `2211ffff` (constante) |
| `0x0092001B` | `0x000A` | 4 | `upm.ko` `Backup_write` en `0xcb34` (dentro de `k_upm_setup_boot_factor`) | `1`, `4`, `0x104` |
| `0x0092001C` | `0x000A` | 4 | `upm.ko` `Backup_write` en `0xd264` | `0`, `8`, `0xC` |
| `0x00920023`/`0x00920024` | `0x000A`/`0` | 1 | `upm.ko` `Backup_write` en `0xbfcc`/`0xbfbc` | `00` |
| `0x0092003A` | `0x000A` | 4 | `upm.ko` `Backup_write` en `0xb990`; se copia a `.data+0x604` (pegado a `g_off_factor`) | `00000000` |
| `0x00900001` | `0x0002` | 2 | `udate.ko` `0x374`/`0x3a4` (solo si `0x51000F != 0x0C`) | `10ff` / `d4fe` |
| `0x003E000A` | `0x0002` | 4 | Loader3 (MODEREG[15:0], informe R32) | `0300010c` (emulador) / `0003` (cámara) |
| `0x003E000C` | `0x0001` | 1 | — (lo **lee** `Backup_write_setting_attr` `0x1a04` como permiso) | `03` |
| `0x0028000A` | `0x0000` | 4 | nadie: bloque de parámetros, **constante** en 31 volcados | `00feff81` |
| `0x0028000D` | `0x0000` | 4 | ídem | `00818181` |
| `0x0028000F` | `0x0000` | 8 | ídem | `08090a0b28000000` |
| `0x00FA0029`, `0x00FA0018`, `0x00FA0080`, `0x00510015`, `0x0092000E…0x920049` | — | — | **solo lectura** por `upm.ko` (14 lecturas en el cargador de ajustes `0x7c8`) | — |

- **Subsistema `0x28`**: 18 propiedades (`0x280000`–`0x280011`); su contenido es **byte a byte igual** en el volcado
  de cámara `20261020-first` y en la RAM del emulador al arrancar el 4.20. No es estado de apagado: es un bloque de
  parámetros (0x280002 es una tabla de 248 B, 0x280008 parece una curva). **Ningún binario del extracto contiene
  los inmediatos `0x28000A/0D/0F`** (barrido de los 4 B en `usr/kmod`, `usr/lib`, `usr/bin`, `android`), así que
  ningún módulo de la cámara los escribe con id literal. **INFERENCIA**: son datos de calibración escritos en
  fábrica/servicio (`senser`/`preset`), no «caution».
- **Caution**: el interfaz de cámara está en `libObj.so` (`SvcCautionIF::{SetFactor,EnableCaution,GetHitCaution,
  IsAppFactorOn,IsCautionInvalid}`, `ViewBase::UserGetBootFailCautionId`) y la tabla de nombres/«se guarda o no» en
  `testSetCautionOffFactor` (`[M_ROOT] testSetCautionOffFactor() OffFactor : OFF_BY_IM_THERMAL` etc.; se guardan
  BATT_THERMAL, IM_THERMAL, BOX_THERMAL, SALVAGE, MECH_ERR, BATT_END, LENS_ERR, BATT_DEAD, BATT_OVERCURRENT,
  CHARGE_MOTOR_THERMAL…; no se guardan KEY, APO1/2, LANC, UPDATE, MEDIA_THERMAL, SYSTEM_ERR). Esa ruta es
  **userland → daemon** (uipc), no toca la Backup desde los módulos del extracto: ver §6.

---

## 4. Cómo viaja al NAND — `backup_suspend` → `backupfile_save` (INFERENCIA de código; MEDIDO lo que se pudo)

`backup_suspend` (`backup.ko 0x204`), en el apagado/suspensión:

```
1. pregunta el "boot factor" a upm:  osal_valloc_msg_wait(0x924127) → msg 0x920111 → r5 = respuesta[+0x14]
2. if (Backup_bin_start == 0)            → nada
3. if (Backup_save == 0)                 → printk "Backup is not saved (Backup_save == 0)"
4. if (boot_factor == 2)                 → printk "Backup is not saved (SSBI)" + logrec "bk SSBI", factor
5. else                                  → backupfile_save()
```

`backupfile_save` (`0x570c`):

```
wbi_drop()  (si falla → BUG file_io.c:0x229)
escribe CUERPO  en la ruta A (osal_call 0x101041, base+size)
Data_CalChecksum(base, Backup_bin_size); Data_SetChecksum(base, ck)
escribe CABECERA (0x100 B) en la ruta A  → mismo fichero, dos pasos
```

`backupfile_save_file`/`create_back_filename`/`backupfile_create_preserve_fileneme`/`backupfile_select_path`
(`0x58b4`, `0x4cac`, `0x4d64`, `0x4f3c`) manejan el par **`Backup.bin` / `Backup.bak`**: el `.bak` es la copia
anterior (sufijo `.bak`, `[%s][%s]:backupfile not found[%s][%s]`, `/Backup.bak`). Los dos parámetros del módulo
`Backup_pri_file`/`Backup_sec_file` son esas dos rutas. Resultado: **852 647 B reescritos en dos pasos**, primero el
cuerpo y luego la cabecera, de modo que un corte a mitad deja el checksum apuntando a la copia vieja y
`Backup.bak` sirve de respaldo.

Al arrancar, el camino es el simétrico: **Loader3** copia `/setting/Backup.bin` a la PA de su cabecera
(`0x82EC0000`, `a6kcopy -backup` en el emulador) y después fija `0x51000F`; `backup.ko backupfile_init` valida
cookie + revisión y `Data_init` monta los punteros. La línea de boottime que ve el arnés,
`L: check BACKUP[FILE#1 RST#0 ERR#0-0] DATE[2] DDR[0]`, es de Loader3 y resume ese paso: `FILE#` es el fichero
elegido (1 = primario; `FILE#3` aparece en los arranques en frío de los volcados
`reports/evidence/film-pb-1-ssbi-20261126/boottime-mode12-reset.txt:6`), `RST#`/`ERR#` los contadores de
reset/error del almacén.

---

## 5. Comparación 4.11 genuina vs 4.20 sellada en el PC

**Hallazgo estructural (VERIFICADO)**: la Backup **no viaja dentro de la WBI**. Leídas las secciones de las dos
instantáneas con `scripts/wbi/snapram.py` (`Ram.read(0x82EC0000, 0x100)` → `Missing`): 970 secciones en la WBI de
la cámara (`analysis/camera-dumps/20261128-411-wbi1`, `part00..07.bin`) y 1007 en la del 4.20
(`build/wbi_propio/cfw-420-sellada-pc-a5/package-4.20` → `nflasha5`), y en las dos el rango `0x82EC0000` cae fuera
de toda sección. Por diseño: `0x82EC0000` no es región `wbimem=`; la recarga Loader3 desde el NAND en **cada**
arranque (frío o reanudación). Consecuencia directa: **4.11 y 4.20 arrancan con la misma Backup byte a byte**, la
del volcado NAND `analysis/camera-dumps/nand-20261020/dev_nflasha.bin` con el que se construyen las dos NAND del
arnés (`scripts/emu/completa.py: DUMP`); y los ficheros `/setting` que mete el paquete son idénticos en los dos
paquetes (SHA-256 iguales de `init_bk.bak` `635571b5…`, `first_ssboot` `81c189bb…`, `kemco.txt` `8c01582d…`,
`facedmy.bin` `e1db981a…`).

⇒ **La diferencia que hace fallar al 4.20 en la cámara no está en la Backup.** (Coincide con el descarte de
`upm.data`/batería en CAM-418 y deja el foco en el *contenido de la RAM* de la WBI, que es lo que difiere.)

### 5.1 La comparación que sí discrimina: cámara vs emulador, propiedad a propiedad

Cabecera (salvo el checksum) y las dos tablas son **idénticas** (`cam.d[:0x20] == emu.d[:0x20]`,
`cam.d[0x100:doff] == emu.d[0x100:doff]`). Sólo **22 de 17 167** propiedades difieren entre el volcado de cámara del
20-10 y la RAM del emulador tras arrancar el 4.20 desde su WBI (MEDIDO):

```
0x030081 00…bd130016… → 00…bd138016…        (contador)
0x3c032d e20b → e50b ; 0x3c0339 e20b → e50b (contadores)
0x51000f 02 → 0b                            (Loader3: HOT → SS)
0x510020 01000000 → 00000000
0x510036 01 → 00
0x590013 47b80000… → 96040000… ; 0x930003 / 0x930006 (cuentas de uso)
0x900001 10ff → d4fe                        (udate.ko)
0x92001b 04000000 → 04010000                (upm k_upm_setup_boot_factor)
0x92001c 0c000000 → 08000000                (upm k_upm_setup_boot_factor)
0xbc0010, 0x1070140, 0x107046f, 0x1070774, 0x10708ff, 0x1070939, 0x1070a60, 0x1070af9, 0x1070b74, 0x1070b75
                                            (ajustes/contadores de sesión)
```

Los tres ids que cambian por efecto del software y **coinciden con los `Backup_write` localizados en el código**
(`0x92001B`, `0x92001C`, `0x900001`) validan el mapa de §3. Ninguno de los 22 es un factor de apagado.

---

## 6. Persistencia: la pregunta clave

### 6.1 ¿Se guarda un factor de apagado en la Backup? **No** (VERIFICADO por barrido de reubicaciones)

- `upm.ko` importa `Backup_read` y `Backup_write` y nada más de `backup.ko`. Hay **9 llamadas a `Backup_write`**:
  `0xb990` (0x92003A), `0xbfbc` (0x920024), `0xbfcc` (0x920023), `0xcb34` (0x92001B), `0xcbd0` (0x92001A),
  `0xd264` (0x92001C), `0xde34` (0x92001A), `0xdeb4` (0x92001A), `0xdee0` (0x92001A). Todas caen en dos funciones:
  la que precede a `k_upm_setup_boot_factor` y `k_upm_setup_boot_factor` (`0xc1d0`, 4420 B).
- La familia del factor de apagado (`k_upm_set_off_factor_public` `0xe884`, `add_off_factor` `0xe930`,
  `get_max_off_factor` `0xe7a0`, `k_upm_off_factor_handler_active` `0xf024`, `clear_hcrn` `0xeac4`) está en
  `0xe700–0xf0xx` y **no contiene ninguna llamada a `Backup_write`**. Sus únicas lecturas de Backup en esa zona son
  `0x920014/0x920017` (`0xe5d8`) y `0x920020/0xFA007F/0x510023` (`0xe608`–`0xe688`), ajenas al registro.
- El registro del factor vive en RAM: `g_off_factor` = `.data+0x608` (informe
  `reports/film-pb-1-wbi-escalera-ssbi-20261128.md` §2), y de ahí lo lee `libObj::GetInactiveFactor` al apagar.
  **Nada lo copia a la Backup.**

### 6.2 Aunque se escribiera, en un arranque desde instantánea no se guarda (INFERENCIA de código + MEDIDO parcial)

`backup_suspend` salta el guardado si el *boot factor* es 2. El modo de arranque está en `0x51000F` y su enum está
en `upm.ko` (`0xbc40`: `1 LDR_BOOT_MODE_COLD`, `2 HOT`, `3 UPDATER`, `4 CIPA`, `5 ADJUST`, `6 USB_CHARGE`,
`0xA WARM`, `0xB SS`, `0xC BIS`). Un arranque que reanuda una WBI escribe `0x51000F = 0x0B` (§5.1, medido; también
en volcados de cámara) ⇒ **«Backup is not saved (SSBI)»** y la copia de RAM de ese arranque **no llega al NAND**.

**MEDIDO en el emulador**: tras 70 s de arranque del 4.20 desde su WBI, la imagen NAND quedó **byte a byte igual**
que antes (`cmp` de las 537 935 872 B contra la copia previa) ⇒ el huésped no escribió nada en la NAND en todo el
arranque, coherente con `backup_suspend`.

### 6.3 Conclusión y qué se puede afirmar del caso CAM-418

- Un factor guardado **no** persiste por la vía Backup: no hay escritor y, en el arranque SS del 4.20, tampoco hay
  guardado. Si el 4.20 se apaga al arrancar, **el disparador está en la RAM de su WBI** (estado de `upm`/`libObj`
  dentro de la instantánea) o en otro almacén, no en una «Backup con el factor 0x13/0x1d».
- Lo que **sí** persiste entre arranques por esta vía (cámara y emulador): `0x51000F` (modo de arranque),
  `0x92001A/B/C` (estado de arranque de `upm`), `0x900001` (`udate`), ajustes y contadores. Un fallo que dependiera
  de «factor guardado» tendría que verse en esos ids: en los 31 volcados de cámara, `0x92001A = 2211ffff` siempre,
  `0x92001B ∈ {1,4,0x104}`, `0x92001C ∈ {0,8,0xC}`, `0x900001 ∈ {10ff, d4fe}` — **ninguno contiene 0x13, 0x1D, 0x07
  ni 0x27**.

---

## 7. Parche `scripts/emu/maquina/16-backup-modelo.patch`

Aplica limpio sobre 28455f9 + `01-loader3-escalera-wbi.patch` (`patch -p1 --dry-run` OK; test
`test_parche_aplica_sobre_28455f9_mas_01`). Toca sólo `provision/a6kcopy.c` y `provision/loader.sh` (ficheros que
ya modela el 01, por eso el parche va detrás). Qué cambia y por qué es fiel:

1. **Cookie `0xAAAAAAAA` obligatoria** en `bk_map`: `backup.ko backupfile_init` la exige antes de aceptar la imagen
   (`Data_GetCookie`, `0x53e4`). El modelo no la comprobaba: era **más permisivo** que la cámara.
2. **Revisión `BK3` aceptada** con entradas de 6 B: `Data_init` acepta `BK4` y `Data_GetHeaderSize` distingue
   `BK4/BK3/BK2`; `Data_SearchId` usa 6 B salvo `BK2` (5 B). Antes el C se comía cualquier cosa que no fuera
   `BK4`/`BK2`.
3. **Nuevo `a6kcopy -bkchk`** que imprime, en una línea estable para el arnés:
   `a6kcopy: backup BK4 PA 0x82ec0000 ns 0x193 np 0x430f total 0xd02a7 ck 0x579cfd6 ram 0x579d188 stale`
   (o `ok`). No muere por el *stale*: es el estado normal de la RAM entre escrituras (§2), y así el arnés puede
   distinguir «fichero recién cargado» de «copia de RAM ya modificada» sin abortar el arranque.
4. **`loader.sh`** llama a `-bkchk` tras cargar la imagen (falla sólo si el formato es inválido) y **eco del modo**
   tras escribir `0x51000F`:
   `a6k-loader: Backup 0x51000F = 0b (MODE#0b)`. Eso da al arnés una aserción de persistencia del modo de arranque
   entre arranques consecutivos, que hoy no existe en el log.

`16-backup-modelo.patch` es además el gancho para la comprobación de dos arranques: en el 2.º arranque la línea
`-bkchk` debe seguir diciendo `ok` si el huésped no guardó (caso SS) y `ok` con otro `ck` si guardó (caso frío).

---

## 8. Prueba de dos arranques consecutivos

Montaje (una sola NAND, `mknand` a partir de `DUMP` + paquete 4.20 ya instalado; `A6000_COMPLETO` propio):

| paso | comando | resultado |
|---|---|---|
| 1 | `python3 - <<…` `Sesion(nand)` + `time.sleep(70)` + `memoria(0x82EC0000, 0xD1000)` | **MEDIDO**: BK4 válido, `ns=403 np=17167 total=852647`, `0x51000F=0b`, 22 propiedades distintas de la cámara (§5.1), NAND **sin cambios** |
| 2 | mismo arranque, segundo ciclo | **BLOQUEADO**: `free -m` bajó a ~1,3 GB disponibles y QEMU no abrió el monitor (`ConnectionRefusedError`); según la nota de recursos del orquestador no se reintenta hasta ≥ 2500 MB |

Criterio de cierre del paso 2 (sin cámara): con ≥ 2500 MB libres,

```python
# $A6000_COMPLETO=$HOME/.cache/a6000-emu/agNN; reutiliza la NAND del 1.er arranque
import sys, time; from pathlib import Path
sys.path[:0] = ['scripts', 'scripts/emu']
from emu import completa as C
T = Path.home()/'.cache/a6000-emu/agNN/t6'
s = C.Sesion(T/'b2.nand', T/'run2')          # la MISMA NAND: aquí se ve la persistencia
try:
    time.sleep(70)
    (T/'backup_ram_boot2.bin').write_bytes(s.memoria(0x82EC0000, 0xD1000))
finally:
    s.para()                                  # mata QEMU por PID
```

Criterios: (a) `backup_ram_boot2.bin` idéntico a `backup_ram_boot.bin` si el arranque anterior no guardó;
(b) `cmp b2.nand b2-antes2.nand` idéntico ⇒ no hubo guardado (caso SS); (c) si se fuerza un arranque en frío
(`nflasha5` = `invl`/`prof`) y el huésped apaga por sí mismo, `Backup.bin`/`Backup.bak` deben cambiar y `-bkchk`
del 2.º arranque debe dar `ck` nuevo y `ok`.

Lo que ya se puede afirmar sin el 2.º arranque: en un arranque SS **no hay escritura** (§6.2, medido), así que el
2.º arranque parte de la misma imagen y no puede «arrastrar» un factor nuevo.

---

## 9. Abierto, con criterio de cierre

1. **`stale` en la cámara**: ¿la copia de RAM de la cámara tiene el checksum en fase porque el volcado lo recalcula
   o porque algo llama a `Backup_sync_all`? Cierre: volcar `0x82EC0000` por SWD (sólo lectura) tras escribir un
   ajuste y antes de apagar, y comparar `+0x20` con la suma. Coste: 1 lectura SWD.
2. **Quién escribe `0x28000A/0D/0F`**: cierre = RE de `av-cam.bin`/`ScalarDaemon`/servicio `senser` para el
   subsistema `0x28` (los inmediatos no aparecen en `usr/`), o un `preset_data_write` en banco con captura previa.
3. **`0x92003A`** se copia a `.data+0x604`, pegado a `g_off_factor`, y se escribe con `Backup_write`: ¿es el
   «último factor»? En los 31 volcados vale `0`. Cierre: forzar un apagado por térmico/batería en el emulador
   (`injerta_bateria.py` + factor) y ver si `0x92003A`/`0x92001B` cambian; si no cambian, cerrar como «no es el
   factor».
4. **`BACKUP[FILE#1 …]` vs `FILE#3`**: mapear qué condición de Loader3 elige el fichero 1 o el 3 (los volcados de
   `reports/evidence/film-pb-1-ssbi-20261126/` muestran ambos). Cierre: RE del bloque de Loader3 que imprime
   `L: check BACKUP[…]` y correlación con `Backup.bin`/`Backup.bak`.

## 10. Riesgos

- El modelo del arnés escribe `0x51000F` en la copia de RAM con su propio `a6k_backup_set_u8`
  (`01-loader3-escalera-wbi.patch`), duplicando la lógica de `a6kcopy -bkset`; si se cambia el checksum en un sitio
  y no en el otro, el arnés se vuelve más permisivo que la cámara. El parche 16 no toca esa función, pero el
  `-bkchk` del loader la delata (el checksum quedaría `stale` de forma anómala en un arranque en frío).
- Los volcados `backup_mem.bin`/`backup_flash.bin` son de la etapa 3.21–3.37: el formato BK4 es el mismo en 4.11 y
  4.20 (mismo `backup.ko` del `usr` de la cámara), pero ningún volcado de Backup se tomó con el 4.11/4.20 en la
  cámara. Cualquier afirmación sobre esos dos firmwares se apoya en el código, no en bytes de su Backup.
