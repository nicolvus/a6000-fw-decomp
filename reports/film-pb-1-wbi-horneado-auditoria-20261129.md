# FILM-PB-1 — Cómo se instala y se hornea la WBI del CFW: auditoría paso a paso y mapa byte a byte

29-11-2026. Estático sobre los volcados y paquetes del repo, el kernel OSS de Sony y el Loader3 volcado
(`analysis/camera-dumps/updater-20261020-175427/bootloader.bin`, VA = offset − `0x22800` + `0xc01f0000`). Sin cámara.
Continúa [CFW 4.13](film-pb-1-cfw413-20261129.md), [escalera SSBI](film-pb-1-wbi-escalera-ssbi-20261128.md) y
[4.11 en cámara](film-pb-1-cfw411-camara-20261128.md). Etiquetas: **VERIFICADO** (bytes, instrucciones o fuente),
**MEDIDO** (registros de la cámara), **INFERENCIA**.

Evidencia nueva: `analysis/wbi-horneado-20261129/mapa_wbi.py` y su salida `mapa_wbi.out` (10 variantes de `nflasha5`).

## 0. Resultado

1. **La WBI no la fabrica el PC: la hornea la cámara en cuatro arranques encadenados**. El paquete solo escribe un
   bloque de `0x40000` B con la firma `invl`. Esa firma obliga a Loader3 a hacer un arranque en frío BIS. El
   kernel hace el resto: `prof` → perfilado → `WBI0` → sellado `WBI1`. **VERIFICADO** (§1, §2).
2. **Hallazgo nuevo: los campos de `L: check POWER[...]` de Loader3 están en hexadecimal.** Se ve en
   `KEY_L#a09` (`ram-servicio-20261020`). Por tanto, `RMEM#27` significa que la RAM se retuvo tras un apagado con
   factor **`0x27` (`OFF_BY_BIS`)**. `RMEM#7` corresponde al interruptor (factor 7, arranque hot `MODE#2`) y
   `RMEM#0`, a RAM no retenida (se quitó la batería o hubo un reset). **VERIFICADO** en registros (§2.7).
3. **El paso a paso entre peldaños necesita la RAM retenida.** Tras escribir la imagen, el kernel no apaga:
   `sleep.S` pone `cxd90014_mem_alive=1` y entra en autorrefresco (`goto_suspend`). El peldaño siguiente arranca
   desde ese reposo con `RMEM#27`.
   - Una cabecera `prof` reanudada con `RMEM#0` se cuelga reanudando drivers. Pasó en todas las lecturas de anoche
     tras un ciclo de batería (`dmac`, `hwtimer`, `unified drivers`, `fusb_o`, `ldec`). **MEDIDO**.
   - Con `RMEM#27` pasa los drivers. **MEDIDO**.
   - Loader3 trata igual los dos casos (§2.6), así que lo que falta tiene que estar en un estado que solo conserva el
     reposo retenido. **INFERENCIA**.
4. **Por qué no se horneó anoche (§3):** la escalera se rompió las tres veces por una pérdida de RAM a mitad de camino.
   - Intento 1: el `em_reboot(1)` del final del paso 2 acabó en apagado.
   - Intento 2: la batería se agotó tras el paso 0.
   - Intento 3: el paso 1 se paró con una lectura SWD encima y después se hicieron ciclos de batería sobre una `prof`.
   Ningún byte del paquete 4.13/4.14 está mal. Su bloque `invl` es idéntico byte a byte al del 4.11, que sí selló
   (SHA-256 `a692f8a6…`, CRC-32 `192f7dae`, MD5 `d8ab2402…`). **VERIFICADO**.
5. **Regla de recuperación:** una `invl` o una `WBI0`/`WBI1` aguantan un corte de batería. Una `prof` no: queda
   colgada para siempre hasta reescribir `invl` (`scripts/cam/reinicia_escalera.py`).

## 1. La cadena completa, de la construcción al CFW final

| # | Quién | Qué hace | Resultado en `nflasha5` |
|---|---|---|---|
| 1 | PC: `build_package_wbi_propio.py --bis` / `--bis-cfw` | Toma el tar BIS del 4.11. Pone el miembro `0700_part_image/dev/nflasha5` = `b"invl" + WBI1_4.10[4:44]` rellenado a cero hasta `0x40000` (`bis_member`, línea 57). Restaura `im.elf` de Sony en `nflasha15`, pone `kemco.txt` con `wbi_memclr=0x8029fdc8` y recalcula `part_image.sum` | — |
| 2 | Actualizador (`libupdaterbody.so` `0x12bfc`→`0x12ca4`) | Escribe en `/dev/nflasha5` exactamente los bloques del miembro (`0x40000` B desde el offset 0). No toca el resto de la partición | `0x0000-0x3FFFF` = bloque `invl`; desde `0x40000` sigue la imagen anterior (no importa) |
| 3 | Loader3, 1.er arranque | Lee el sector 0 (512 B) de la partición tipo 2 y copia 44 B (`0xc01fbf0e`). `invl` + Backup `0x510027`≠0 + PMIC bit 6 = 0 → **modo 12** (`0xc01f1e56`); con `invl` va por la ruta fría (`0xc01f0c9e`, `load:0x1000000`) | — |
| 4 | Kernel, peldaño 0 (`stat 0` `CREATE_MINSSBI`) | Arranque en frío BIS. `memclr` pone a cero las 11 regiones `wbimem=`. La app (`ViewSnapShotBoot`) manda `OFF_BY_BIS {0x920141,0x27,0x1c,0x20}` a los ~22 s. `im.elf` hace el ritual tipo 8 y `warm`; `do_make_image(_profile)` escribe la imagen y luego queda en reposo con la RAM retenida | `prof`, vector `0x800523a4` |
| 5 | Loader3, 2.º arranque (`RMEM#27`) | `prof` + modo 12 → «BIS 2nd» (`0xc01f0b8a`): `LD3:Load Image 2nd`, valida la cabecera y guarda el vector en `0xc00e0000` (`0xc01f2c06`); config `load:0x4000000` (`0xc01f0c9a`) | — |
| 6 | Kernel, peldaño 1 (`stat 1` `PROFILE`) | Reanuda y `ssboot_optimizer_start_profiling`; la app repite `OFF_BY_BIS` (INFERENCIA: no hay registro del peldaño 1 del 4.11); `upm.ko` (`0xeff0`): `msleep(2000)` y `stop_profiling` escribe `/log/ssbi_prof.bin`; `warm` → `cxd_rewrite_wbheader("prof", _optimize)`; reposo retenido | `prof`, vector `0x800523ac` (solo cambia el byte `0x0C`) |
| 7 | Loader3, 3.er arranque (`RMEM#27`) | Igual que el 5 | — |
| 8 | Kernel, peldaño 2 (`stat 2` `CREATE_OPTSSBI`) | Descongela solo hilos del kernel. `ssboot_optimizer_optimize()` (`optimizing image done`) e imagen nueva con vector `_ssboot_pre`. `em_reboot(1)` | `WBI0`, vector `0x800523b4` |
| 9 | Loader3, 4.º arranque (`R_REQ#1 RMEM#27`) | `WBI0` → `chk_ssboot` (`0xc01f20f2`) → **`MODE#11`**, `L: load image` | — |
| 10 | Kernel, peldaño 3 (`stat 3` `SSBOOT_PRE`) | `cxd90014_pm_finish` (`pm.c:273`): `cxd_rewrite_wbheader("WBI1", _ssboot)`, `SSBI Create Completed!` | **`WBI1`, vector `0x800523bc`**: bytes `0x03` (`0`→`1`) y `0x0C` (`b4`→`bc`) |
| 11 | PC: auditoría y CFW final | R48 + `ushell_pull_part.py` vuelca `nflasha5`; `audita_wbi.audita` (0 fallos); se registra como base y `--lista TAR|- SALIDA VERSION` adapta esa `WBI1` a un tar derivado del mismo tamaño de ficheros | `WBI1` completa en el paquete (4.12: `0x2853740` B) |

En el 4.11 (28-11) los pasos 3–10 ocurrieron sin intervención. El volcado es la WBI del paquete 4.12 byte a byte
(SHA-256 de la partición `5adc717e…`). **MEDIDO**.

## 2. Mapa byte a byte

### 2.1 El miembro que instala el paquete BIS (4.11 = 4.13 = 4.14)

| Offset | Bytes | Campo (`struct wb_header`) | Valor | Quién lo lee |
|---|---|---|---|---|
| `0x00` | `69 6e 76 6c` | `fVersion` | `invl` | Loader3 (`0xc01f2b84`): único campo que decide |
| `0x04` | `fd 04 00 00` | `sections` | `0x4fd` (heredado del 4.10) | nadie: con `invl` Loader3 no valida y el kernel reescribe toda la cabecera |
| `0x08` | `09 00 00 00` | `flag` | `COMPRESS|LZ77` | ídem |
| `0x0C` | `bc 23 05 80` | `resume_vector` | `0x800523bc` | ídem (con `invl` no se reanuda) |
| `0x10` | `24 02 06 20` | `dVersion` | `0x20060224` (`CONFIG_WBI_DVERSION`) | ídem |
| `0x14` | `00 02 00 00` | `sector_size` | `0x200` | ídem |
| `0x18` | `00 ac 15 02` | `r_data_size` | `0x215ac00` | ídem |
| `0x1C`/`0x20` | `0`/`0` | `kern_start`/`kern_size` | 0 | ídem |
| `0x24` | `0f 0f 0f 0f` | `kern_cksum` | semilla `INIT_CKSUM` | ídem |
| `0x28` | `00 f0 ad 09` | `o_data_size` | `0x9adf000` | ídem |
| `0x2C`–`0x3FFFF` | `00`… | relleno | ceros | nadie |

Huellas del bloque: SHA-256 `a692f8a6b2700284…`, CRC-32 `192f7dae` (la que lleva `part_image.sum`), MD5
`d8ab240226a9cf86205d306f77d0e72c` (la misma que releyó `reinicia_escalera.py` a las 01:57). **VERIFICADO**.

### 2.2 La cabecera en cada eslabón (`mapa_wbi.out`)

| Fuente | `+0x00` | `+0x04` secciones | `+0x0C` vector (stat) | `+0x18` r_data | `+0x28` o_data | RAM: stat/imgmode/resmode/state, `memclr` |
|---|---|---|---|---|---|---|
| Sony 3.21 | `WBI1` | `0x48c` | `0x800523bc` (4) | `0x280c600` | `0xa4fc000` | 2/3/2/2, 1 |
| paso 0 del 28-11 | `prof` | `0x4fd` | `0x800523a4` (1) | `0x215ac00` | `0x9adf000` | 0/1/0/0, 0 |
| 4.10 (paso 0 re-firmado) | `WBI1` | `0x4fd` | `0x800523bc` | `0x215ac00` | `0x9adf000` | 0/1/0/0, 0 (negro) |
| 4.11/4.13/4.14 BIS | `invl` | — | — | — | — | — (solo cabecera) |
| 4.11 sellada en cámara | `WBI1` | `0x3ca` | `0x800523bc` (4) | `0x280be00` | `0xa600000` | **2/3/2/2, 1** (= Sony) |
| 4.12 `--lista` (tar y cámara) | `WBI1` | `0x3ca` | `0x800523bc` | `0x280be00` | `0xa600000` | 2/3/2/2, 1 |

Una WBI correcta tiene en la RAM fotografiada `stat=2` (la hizo el peldaño 2), `imgmode=3`, `resmode=2` y
`state=2`, y `memclr`=1. Eso es lo que deben cumplir la del 4.13 y la de cualquier CFW futuro. Las palabras están
en `0x400523a0` y `0x4037e3b8/bc/c0/c4` (PA − `0x40000000`) y en `0x400210e8`.

### 2.3 Qué bytes escribe el kernel en cada peldaño

- **Imagen nueva** (peldaños 0 y 2, `do_make_image`, `warm.c:1054-1180`):
  1. Primero manda la cabecera con `fVersion="invl"` (`warm.c:1128`).
  2. Después los datos desde `0x40000` y la tabla de secciones (`wbi_send_sections`).
  3. Al final reescribe la cabecera con `prof` (stat 0) o `WBI0` (stat 2) (`warm.c:1153-1168`).

  **Si se corta a mitad, queda `invl` y la escalera vuelve sola al peldaño 0.** Con `-ENOSPC` se descarta la imagen
  y devuelve 0 (`warm.c:1186-1191`). Capacidad: `num_sectors=121344` × 512 = `0x3B40000` B, frente a los
  `0x2853740` B de la del 4.11.
- **Solo la cabecera** (peldaños 1 y 3, `cxd_rewrite_wbheader`, `warm.c:1223`): relee los 44 B y cambia `fVersion` y
  `resume_vector`.
  - Peldaño 1: `prof`→`prof` y `0x0C`: `a4`→`ac`.
  - Peldaño 3: `WBI0`→`WBI1` (solo el byte `0x03`) y `0x0C`: `b4`→`bc`.
- **Cuerpo** (`valida_loader3` en `scripts/wbi/escalera.py`):
  - datos comprimidos LZ77 en `0x40000 … 0x40000+r_data_size`;
  - después, `sections` entradas de 32 B `{addr, rlen, cksum, flag, olen, virt, pad, meta_cksum}` con
    `meta_cksum = 0x0F0F0F0F ^ XOR(7 palabras)`;
  - `Σrlen = r_data_size` y `Σolen = o_data_size`.
  - Lo que sigue a la tabla es basura de la imagen anterior (en Sony, `0xFF`).
- **RAM** (los cuatro vectores en `0x400523a4/ac/b4/bc`: `mov r1,#N; b común`; el bloque común hace `str r1,[r0]` en
  `0x400523a0`): el vector por el que salta Loader3 fija `stat`. `ssboot_setmode(stat)` (`ssboot/main.c:685`) deja
  1→PROFILE/OPTIMIZE, 2→REWRITE/OPTIMIZE y 3/4→NORMAL/OPTIMIZE.

### 2.4 Loader3: qué mira y qué decide (VERIFICADO, desensamblado)

| Dirección | Qué hace |
|---|---|
| `0xc01fbf0e` | Lee el sector 0 de la partición tipo 2 y copia 44 B (`movs r2,#0x2c`) |
| `0xc01f2b84` / `0xc01f2ba6` | Comparan 4 B con `invl` / `prof` (literales en `0xc01f2db4..`: `invl prof WBI1 WBI0`) |
| `0xc01f281e` / `0xc01f1e56` | Backup `0x510027`≠0 y PMIC bit 6 = 0 → modo 12 (`BOM:-chk BIS 1st/2nd`) |
| `0xc01f20f2` | `chk_ssboot`: `WBI1`/`WBI0` → modo 11 en esta cámara |
| `0xc01f0b32` | Modos 10/11: `0xc01f16e2`; si devuelve 0 → `L: load image` + `LD3:Load Image`. Modo 12: solo si `prof` → `LD3:Load Image 2nd` (sin línea `L:` en el boottime) |
| `0xc01f2c06` | `0xc01fbf9a` (suma) + cabecera; si están bien, guarda `resume_vector` (`[sp+0xc]`) en `0xc00e0000` |
| `0xc01f51f4(…,4,3)` | `LD3_E:Sync Ierr[%d] 2nd` si falla. Con error de carga → `LD3_E:Load Image[%d-%d] 2nd`, modo := 1 |
| `0xc01f0c7c-0xc01f0c9e` | Config de carga: modo 2 → `0x2000000`; 10/11 y 12+`prof` → `0x4000000` (reanudar); el resto, incluido 12+`invl` → `0x1000000` (frío) |

Consecuencia: el boottime **nunca** muestra `L: load image` en un arranque de la escalera (`MODE#12`) aunque se
reanude. No es un fallo. **VERIFICADO**. La ruta de modo 12 no consulta `RMEM` (no llama a `0xc01f16e2`), de modo
que con `RMEM#0` y con `RMEM#27` Loader3 hace lo mismo.

### 2.5 La línea `check POWER` (hexadecimal)

`L: check POWER[KEY_E#… KEY_L#… RMEM#… HIC#… R_REQ#… H/C#…]`. Prueba del formato: `KEY_L#a09`
(`ram-servicio-20261020`, `mem-20261020-log`). Valores medidos en todo el repo: `RMEM#0` (140 veces), `#27` (14),
`#7` (7), `#8` (5).

| RMEM | Significado | Dónde |
|---|---|---|
| `27` = `0x27` | RAM retenida tras `OFF_BY_BIS` | paso 1 automático del 4.14 (02:05), sellado del 4.11 |
| `7` | RAM retenida tras el interruptor (factor 7) | `MODE#2 NR_RES#1`, `H/C#1` (arranque hot) |
| `8` | RAM retenida, otro factor | `MODE#2`, `H/C#1` (logs de servicio del 20-10) |
| `0` | sin RAM retenida | todo arranque tras quitar la batería o tras un reset por `BUG` |

`R_REQ#1` aparece tras un reset pedido (`em_reboot(1)` del peldaño 2, o el reset del `BUG at wdt.c:182`).

## 3. Lo que pasó anoche, leído con este mapa

| Intento | Qué se ve | Lectura |
|---|---|---|
| 1 (4.13, 00:14–00:25) | Pasos 0–2 bien (`optimizing image done`, `count_sections_p1: 42680`, `Suspending console`), luego apagada. Tras la batería: `MODE#11 R_REQ#1 RMEM#0`, `liro resume (WBI)` y `kernel BUG at wdt.c:182` a ~5,4 s, en bucle | Hubo `WBI0` o `WBI1` en la cabecera (`MODE#11` + `L: load image`). En ninguno de los arranques guardados en el klog aparece `SSBI Create Completed!`, así que en esos se reanudó con stat ≠ 3. **Dos lecturas posibles:** (a) el primer arranque tras la batería selló (`WBI0`→`WBI1`) y quedó fuera del anillo del klog (3 arranques en 443 líneas); (b) la cabecera no era la esperada. Sin los 44 B de entonces no se puede decidir. El `BUG` es la interrupción `rstreq` con `RSTREQ_STAT=0` (`wdt.c:171-182`), la misma firma del aborto de espacio de usuario + `em_reboot(0)` medida el 26-11 |
| 2 (4.14, 01:04–01:46) | Paso 0 solo, batería agotada (USB «Charger» cada 7 s); con otra batería, `MODE#12 RMEM#0` colgado en drivers | `prof` + `RMEM#0` = callejón sin salida |
| 3 (4.14, 01:57–02:23) | `invl` reescrita (MD5 `d8ab2402…`); paso 0 bien (`OFF_BY_BIS` 21,9 s); paso 1 con `RMEM#27` pasa `warm_boot_pm_finish` y se queda 9 min quieto; lectura SWD a las 02:05:22. Luego tres ciclos de batería: `RMEM#0`, colgado | El peldaño 1 tenía que volver a emitir `OFF_BY_BIS` para cerrar el perfil. Encima de su arranque cayó una lectura SWD, que ya se había visto colgar dos arranques (01:25, 01:32). Los ciclos posteriores no podían funcionar (`prof` + `RMEM#0`) |

Lo que **no** está mal (VERIFICADO): el bloque `invl` (idéntico al del 4.11), la selección BIS (`MODE#12` en el primer
arranque de los tres intentos) y el peldaño 0 (`OFF_BY_BIS` a los 21,9 s, igual que el 4.11).

## 4. Reglas para la próxima escalera

1. Batería al 100 % y sin tocar: ningún ciclo de batería, interruptor ni SWD hasta que el boottime muestre `MODE#11`
   (hasta 8–10 min; los LED y reinicios durante la escalera son normales).
2. Para saber en qué peldaño quedó, leer la cabecera después y no durante la escalera: R48 + `busybox dd
   if=/dev/nflasha5 bs=512 count=1` desde la shell del actualizador (bytes `0x00-0x03` y `0x0C`, §2.3).
3. Si se corta la corriente: con `invl` no pasa nada; con `WBI0` arrancar y ver si sale `SSBI Create Completed!`;
   con `prof`, reescribir `invl` (`reinicia_escalera.py`) y limpiar `/setting/init_bk.bak` antes de repetir.
4. Al acabar, comprobar en el volcado que la RAM fotografiada da `stat=2, imgmode=3, resmode=2, state=2, memclr=1`
   (`mapa_wbi.py`, añadiendo la fuente), y las 9 palabras DMM (`analysis/wbi-bis-413/dmm_en_wbi.py`).

## 5. Abierto → cerrado en [escalera determinista](film-pb-1-wbi-escalera-100-20261129.md)

- **Por qué una `prof` necesita la RAM retenida:** queda refutado que se pueda reanudar tras un corte. Lo comprueban
  tres fotos y dos generaciones de CFW. Loader3 y la ruta del kernel son idénticos con `RMEM#0` y con `RMEM#27`: lo que
  cambia es el estado que solo conserva el reposo BIS (§1.1).
- **Intento 1:** sí selló (`MODE#11` en el primer arranque con batería; `stat` 3 y 4 son el mismo arranque). El bucle
  viene del `image_cmn_169.uxc` de `--iconos`, no de la RAM. El apagado tras `em_reboot(1)` coincide con una lectura
  SWD (§1.2-1.3). El paquete nuevo es el BIS 4.15, sin iconos.
