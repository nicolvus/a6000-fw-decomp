# Tema 23 — Las cuatro palabras de estado de `upm`: `g_bf`, `g_ps` y `dfs+0x14`

EMU-WBI-100 · tema `t23-gbf-estado` · árbol `$HOME/.cache/a6000-emu/ag23` · sin cámara, sin flasheo.
Sin commits (los integra el orquestador). Ficheros propios: este informe, `tests/test_emu_wbi_23_gbf_estado.py`.
**No hay parche de máquina `123-*` porque la ingeniería inversa refuta la premisa del tema** (§7): las cuatro
palabras no vienen del sub-micro, de la batería ni de los térmicos, y ninguna interviene en el camino del
`add_off_factor 0x13`. Lo que sí falta en el emulador para producirlas está en §8, con su criterio de cierre.

Etiquetas: **MEDIDO** (ejecutado en el emulador o leído en captura, con ruta/línea), **VERIFICADO EN BYTES**
(offset/fichero/relocación), **INFERENCIA** (deducido del código, se dice de dónde), **HIPÓTESIS** (a probar, cómo).

---

## 0. Respuestas cortas

1. Los tres bloques están en `upm.ko:.data` con símbolo y tamaño en `.symtab` (**VERIFICADO EN BYTES**):
   `g_bf` = `+0x5e8`, 32 B; `g_ps` = `+0x660`, 24 B; y detrás, **sin símbolo**, el bloque `dfs2010` en `+0x678`
   (solo aparece como reubicación `R_ARM_ABS32` con sumando `0x678`). `g_off_factor` vale `+0x608` = `g_bf+0x20`.
   Por tanto las cuatro palabras del diff del tema 9 son **`g_bf+0x8`, `g_bf+0x14`, `g_ps+0x8` y `dfs+0x14`**.
2. **`g_bf+0x8` es el `bfkey`** (código del *factor de arranque*: qué tecla/gesto encendió la cámara).
   `bfkey2str` (`0xbcdc`) lo traduce: **`3` = `BF_KEY_POWER_SLIDE`**, `0` = `BF_KEY_DEFAULT`, `2` = `BF_KEY_POWER`…
   La cámara tiene `3` (deslizar el interruptor: lo normal en un arranque en frío); el PC tiene `0`
   (**NINGÚN factor reconocido**). **VERIFICADO EN BYTES** (tabla de literales de `bfkey2str`).
3. **Quién lo escribe**: solo `k_upm_setup_boot_factor` (`0xc1d0`, 6 tiendas) y su hermano
   `k_upm_setup_boot_factor_default` (`0xd314`, pone `2`). Se llama desde `k_upm_init_boot_factor` **y desde
   `k_upm_resume+0x1c`**: al reanudar **se recalcula**, no se hereda.
4. **Con qué fórmula**: no hay ADC ni térmico. Lee **registros de Backup** (`0xFA0029`, `0xFA0018`,
   `0x510013`, `0x510014`, `0x51000F`, `0x920025`, `0x920028`, `0x920036`–`0x92003A`) y despacha con la palabra
   que hay en el búfer no cacheado apuntado por `0xFA0029`: `r5 ∈ {1,4,5,6,7}`. Con `r5 == 4` toma una **clave de
   5 bits** del búfer de `0xFA0018` (`(b[3]&7) | ((b[3]>>4)<<3)`) y la pasa por una tabla (§3.3) en la que
   `{0x28, 0x1b} → 3`. **VERIFICADO EN BYTES**; **INFERENCIA** el significado de cada rama.
5. **`g_bf+0x14` es una máscara de causas de arranque** (bits OR-eados uno a uno en la rama `r5==4` según los
   bytes del búfer de `0xFA0018`; también `0x10000`/`0x20000` en las ramas 1/6). Cámara `0x04170001`, PC
   `0x043f0001`: al PC le sobran los bits **19 y 21**, que son `(b[5]&4)==0` y `(b[5]&8)==0` — o sea, el mismo
   camino con **otro contenido de Backup**. No es una temperatura (`1087/16`/`1047/16` del tema 9 es casualidad).
6. **`g_ps+0x8` es el tipo de alimentación**: `1` = `PS_TYPE_ACV`, `2` = `PS_TYPE_BATTERY`, `-1` = sin dato
   (cadenas en `.rodata.str1.1` del propio `upm.ko`). Lo escribe `k_upm_apicb_power_status` (`0x110a0`) con el
   mensaje vivo `0x920131`, y por defecto `k_upm_Backup_read_power_status` (`0x10e48`) con Backup
   `0x920012`/`0x92002A` y `k_upm_get_ldr_mode() == 0xC` → `1`.
7. **`.data+0x68c` no es un hueco sin dueño**: es `dfs2010+0x14` y lo escriben `k_dfs_tsk` (`0x119a4`,
   `0x11ac0`) y `k_dfs_apicb` (`0x11f08`, `0x11f4c`): el **grado/gear del DFS** (los 7/8 del diff). No lo lee
   nadie más que el propio `k_dfs_*`.
8. **Ninguna de las cuatro dispara el `0x13`**: el factor 19 lo decide `upm_calc_heat_alert_box` (`0x6968`) con
   **`.data+0x390`** (código del termistor de caja) contra las tablas `.data+0x250/0x251…`, y lo emite
   `k_upm_apicb_heat_alert_self_get` (`0x520`) cuando el aviso es de tipo 1 (caja). Esos tres trozos de código
   **no contienen ni un literal que apunte a `.data+0x5e8..0x608` ni a `.data+0x660..0x678`**
   (**VERIFICADO EN BYTES**, lo comprueba el test).
9. **MEDIDO en el emulador** (§6): al reanudar la NAND con el 4.20 sellado, `upm` **sí** reanuda
   (`UDIF: resume start: UPM` 7.776 → `resume end: UPM` 7.785) y `Restarting tasks ... done.` a los 8.06 s,
   pero a los 240 s el anillo de boottime tiene **una sola línea** (`EV PIN_NOTIFY`): **no hay `ACT_ALL`**, así
   que el encadenado `IM_RES_CMP → ACT_ALL → add_off_factor 0x13` no puede ni empezar. La razón del «no se
   dispara» es ésa, y es aguas arriba de este tema (temas 5 y 8/20), no un valor de `upm`.

---

## 1. Los tres bloques: existencia, tamaño y puertas de acceso

**VERIFICADO EN BYTES** (`analysis/camera-extract/usr/kmod/upm.ko`, sha256 `6072d9e5…`, el mismo que llevan
los paquetes del PC y `analysis/gui/g22/harness/stage/cam/usr/kmod/upm.ko`; el de a6300/a7s/fw321 es otro):

| símbolo | `.data` | tamaño | literales de `.text` que lo direccionan |
|---|---|---|---|
| `g_bf` | `+0x5e8` | `0x20` | `0xb9bc`, `0xbb84`, `0xd14c`, `0xd34c`, `0xd384`, `0xd40c`, `0xd5dc` (anónimos, sumando `0x5e8`) y `0xfd54` (símbolo `g_bf`) |
| `g_ps` | `+0x660` | `0x18` | `0x10db4`, `0x10e64`, `0x10f4c`, `0x11218` (anónimos) y `0xa928` (símbolo) |
| `dfs2010` | `+0x678` | ≥ `0x28` | 13 literales entre `0x11308` y `0x12068` (ningún símbolo: el bloque es un `static` sin nombre en `.symtab`) |
| `g_off_factor` | `+0x608` | — | `0xfd68` (anteriormente documentado en `scripts/wbi/upm_modulo.py`) |

Como el juego de literales es finito y **cerrado**, la lista de escritores de §2–§4 es completa: no hay otra
puerta al bloque.

---

## 2. `g_bf` (`upm.ko:.data+0x5e8`, 32 B) — campo a campo

Escritores obtenidos del desensamblado con las reubicaciones de `.rel.text` resueltas (**VERIFICADO EN BYTES**);
lectores, del mismo barrido. `[ko]` = valor inicial del fichero.

| off | tipo | escritor (VA) | semántica | valor `[ko]` | cámara 4.11 | PC 4.20 |
|---|---|---|---|---|---|---|
| `+0x00` | u32 | `k_upm_exit_boot_factor` `0xd378` (pone 0) | bandera de «servicio dado de alta» | 0 | — | — |
| `+0x04` | u32 | `k_upm_apicb_boot_factor` `0xd4d0` | puntero al mensaje en curso | 0 | igual | igual |
| `+0x08` | u32 | `k_upm_setup_boot_factor` `0xc500/0xc5ec/0xc684/0xc6d0/0xc6e8/0xc714`; `_default` `0xd340` | **`bfkey`**: factor de arranque (§3) | 2 | **3** `BF_KEY_POWER_SLIDE` | **0** `BF_KEY_DEFAULT` |
| `+0x0c` | u32 | `k_upm_setup_boot_factor` (`0xca70/0xca90/0xcad0/0xcae4/0xcaf8/0xcd60`), `k_upm_off_factor_handler_inactive` `0xfbb4` | estado del bloque (1…8); el manejador de factores escribe **4** | 1 | igual | igual |
| `+0x10` | u32 | `k_upm_setup_boot_factor` (20 tiendas, `1`/`2`) | banderas del informe de arranque | 1 | igual | igual |
| `+0x14` | u32 | `k_upm_setup_boot_factor`: cero en `0xc504` y **OR de bits** en `0xc7e0`–`0xc9e0` | **máscara de causas de arranque** (§3.4) | 0 | **`0x04170001`** | **`0x043f0001`** |
| `+0x18` | u32 | `k_upm_setup_boot_factor` `0xca78/0xca98/0xcaac/0xcb00` | banderas (1/2) | 1 | igual | igual |
| `+0x1c` | u32 | **nadie** (solo lectura en `0xd190`) | — | 0 | igual | igual |

Lectores: `k_upm_notify_boot_factor` (`0xd414`) copia **`0x18` B desde `.data+0x5ec`** (o sea `+0x4`…`+0x1b`) a
un mensaje de la cola **`0x924127`** y lo manda al userland; `k_upm_apicb_boot_factor` (`0xd4a4`) atiende los
servicios internos `0x920111/0x920112/0x920113/0x920123`–`0x920126` publicando cada campo. Es decir: `g_bf` es
el **estado del servicio «boot factor»** que `upm` publica; nadie dentro de `upm` lo compara con umbrales.

---

## 3. Quién produce el factor de arranque (`k_upm_setup_boot_factor`, `.text` 0xc1d0–0xd314, 0x1144 B)

### 3.1 Entradas — Backup, no hardware (**VERIFICADO EN BYTES**)

La función hace, en este orden, `Backup_read(id, &búfer)` para:
`0xFA0029` → `fp-0x24` (una **dirección física**; luego `arch_phys_to_noncache` y `r5 = *(buf)`),
`0x510013` → `fp-0x3c`, `0x510014` → `fp-0x40`, `0x51000F` → `.bss+0xa4`,
`0x920025` → `fp-0x34`, `0x920028` → `fp-0x38`, `0xFA0018` → `fp-0x4c` (la clave),
`0x920036` → `fp-0x1e`, `0x920039` → `fp-0x1f`, `0x920038` → `fp-0x1d`,
`0x920037` → `fp-0x1d`, `0x92003A` → `.data+0x604` (pegado a `g_bf`).
Al final escribe `Backup_write(0x92001B, …)` y `Backup_write(0x92001C, …)`, que es lo que el tema 6 ya vio.

### 3.2 Despacho por `r5` (la palabra del búfer de `0xFA0029`)

| `r5` | qué hace | `g_bf+8` |
|---|---|---|
| 0 (o lectura fallida) | solo lo puesto a cero al entrar | **0** `BF_KEY_DEFAULT` |
| 1 | mira bits de `b[fp-0x3f]`: `0x10→6`, `0x04→2`, `0x02→5`, `0x01→7` | 6/2/5/7 |
| 4 | clave de 5 bits del búfer de `0xFA0018` → tabla de §3.3 | 3…0x18 |
| 5 | salta a `0xd2fc` (camino «sin cambio») | 0 |
| 6 | `bit3 de b[fp-0x3f]` → 1 | 0/1 |
| 7 | `k_upm_apicb_battery_check+0x324` | 0 |

**INFERENCIA**: `r5` es el motivo de PON que publica el cargador (Loader3) en ese búfer no cacheado; el id
`0xFA0029` solo guarda su dirección. Los escritores de `0xFA0018/0xFA0029` no están en el extracto (tema 6:
«escritor no identificado»), así que no se puede leer el valor de fábrica sin una captura de esa RAM.

### 3.3 Tabla clave → `bfkey` (rama `r5 == 4`) y nombres de `bfkey2str`

| clave (5 bits) | `g_bf+8` | nombre (`bfkey2str`) |
|---|---|---|
| `0x2e`, `0x2f` | `0x11` | `BF_KEY_RELEASE_APO` |
| `0x18` | `0x14` | `BF_KEY_PLAY_APO` |
| `0x19` | `0x18` | `BF_KEY_MOVREC_APO` |
| **`0x28`, `0x1b`** | **`3`** | **`BF_KEY_POWER_SLIDE`** ← el valor de la cámara |
| `0x1a` | `0x12` | `BF_KEY_MENU_APO` |
| `0x0c` | `0x17` | `BF_KEY_AFMFSW_APO` |
| `0x2b` | `0x13` | `BF_KEY_USB_APO` |
| `0x2a` | `0x15` | `BF_KEY_LENS_APO` |
| `0x30`, `0x31` | `0x10` | `BF_KEY_MEDIA_INOUT_APO` |
| otro | 0 | `BF_KEY_DEFAULT` |

Tabla completa de `bfkey2str` (`0xbcdc`, 21 casos, **VERIFICADO EN BYTES**): `0 BF_KEY_DEFAULT`, `1 BF_KEY_PLAY`,
`2 BF_KEY_POWER`, `3 BF_KEY_POWER_SLIDE`, `4 BF_KEY_COVER_OPEN`, `5 BF_KEY_LANC`, `6 BF_KEY_EVF`,
`7 BF_KEY_PANEL_OPEN`, `8 BF_KEY_USB_CONNECT`, `9 BF_KEY_KSSR_ON`, `0xa BF_KEY_EXEC`, `0xb BF_KEY_POWER_UM`,
`0x10 MEDIA_INOUT_APO`, `0x11 RELEASE_APO`, `0x12 MENU_APO`, `0x13 USB_APO`, `0x14 PLAY_APO`, `0x15 LENS_APO`,
`0x16 LENS_DISCONNECT_APO`, `0x17 AFMFSW_APO`, `0x18 MOVREC_APO`, `0x19 POWER_UM_APO`, `0x1a RELEASE_UM_APO`.
**No existe el 3 como «térmico» ni como «batería»: es el interruptor de encendido.**

### 3.4 `g_bf+0x14`: la máscara

Se pone a **0** en `0xc504` y luego cada condición **OR-ea un bit** (todo con `ldr/str [g_bf,#0x14]`):

| bit | valor | condición (rama `r5==4`, búfer de `0xFA0018`) |
|---|---|---|
| 3 | `0x8` | `(b[5]&1)==0` |
| 16 | `0x10000` | `(b[6]&2)==0` y, aparte, `(b[6]&1)==0` |
| 17 | `0x20000` | `(b[5]&0x40)==0` o `b[5]` con signo ≥ 0 |
| 18 | `0x40000` | `(b[3]&4)==0` |
| 19 | `0x80000` | `(b[5]&8)==0` |
| 20 | `0x100000` | `(b[3]&1)==0` |
| 21 | `0x200000` | `(b[5]&4)==0` |
| 23 | `0x800000` | `(b[1]&0x10)==0` |
| 24 | `0x1000000` | `(b[3]&2)==0` |

Ramas 1 y 6 añaden bits bajos (`0x2`, `0x4`, `0x8`, `0x20`, `0x40`, `0x80`).
**Leído contra las capturas**: al PC le sobran exactamente los bits **19 y 21** ⇒ en el sellado del PC
`(b[5]&8)!=0` era falso y `(b[5]&4)!=0` era falso, mientras que la cámara tenía esos dos bits del byte 5 del
búfer de `0xFA0018` a 1. Los bits 0 y 26 de las dos capturas no los escribe este código: o son heredados de un
arranque anterior (**HIPÓTESIS**: el cero de `0xc504` no se ejecutó en el sellado porque `k_upm_resume+0x1c`
solo llama a la función cuando el modo de arranque es el esperado), o los pone otro escritor no cubierto.
Criterio de cierre: `pmemsave` del búfer apuntado por `0xFA0029`/`0xFA0018` en el emulador y las mismas dos
palabras antes/después de `k_upm_resume`.

---

## 4. `g_ps` (`upm.ko:.data+0x660`, 24 B)

| off | tipo | escritor (VA) | semántica | `[ko]` | cámara 4.11 | PC 4.20 |
|---|---|---|---|---|---|---|
| `+0x00` | u32 | `k_upm_exit_power_status` `0x10da8` | bandera de alta | 0 | 0 | 0 |
| `+0x04` | u32 | `k_upm_apicb_power_status` `0x11030` | id del último mensaje | 0 | — | — |
| `+0x08` | u32 | `k_upm_Backup_read_power_status` `0x10e48`; `k_upm_apicb_power_status` `0x110a0` | **tipo**: `1 PS_TYPE_ACV`, `2 PS_TYPE_BATTERY`, `-1` sin dato | `-1` | **2** (batería) | **1** (ACV) |
| `+0x0c` | u32 | los mismos (`0x10e4c`, `0x11078`) | `jack`: `PS_AC_CONNECT_OK`=1 / `_NG` | `-1` | 1 | 1 |
| `+0x10` | u32 | — | reservado | 0 | 0 | 0 |
| `+0x14` | u32 | (solo lectura `0x1110c`, `0x111a8`) | `usb`: `PS_USB_POWER_SUPPLY_HIGH/LOW/NONE` | 0 | 0 (NONE) | 0 (NONE) |

`k_upm_Backup_read_power_status` (**VERIFICADO EN BYTES**): `Backup_read(0x920012,&w)`,
`Backup_read(0x92002A,&b)`; si `b==1` → `w=1`; si `k_upm_get_ldr_mode()==0xC` → `w=1`; y si `w!=0` y la lectura
salió bien → `g_ps+8 = g_ps+0xc = 1`, si no `-1`. **Nunca pone 2**: el `2` solo entra por el mensaje vivo
`0x920131` con `msg[4] == 2` (`0x11094`–`0x110a0`). El `0x920132` es el `jack`.
⇒ **En el emulador `g_ps+8` no llega a 2 si nadie manda `0x920131`**; el tema 2 **MEDIDO** que sí cambia a `2`
cuando el marco del sub-micro trae el bloque del pack de la cámara, así que el productor de `0x920131` es
aguas arriba de `upm` (av-cam/PMIC), no un campo del módulo.

---

## 5. `.data+0x68c`: `dfs2010+0x14` (no es estado del sub-micro)

- **VERIFICADO EN BYTES**: 13 literales `R_ARM_ABS32` con sumando `0x678` entre `.text+0x11308` y `+0x12068`;
  `k_upm_exit_dfs2010` (`0x1130c`) lo da de baja, `k_dfs_tsk` (`0x11924`) escribe `+0x14` en `0x119a4` y
  `0x11ac0`, `k_dfs_apicb` (`0x11eb0`) en `0x11f08` y `0x11f4c`, `k_dfs_*` lo leen para el log
  (`k_dfs_dump_ng` `0x11af8`, `k_dfs_dump_opener` `0x11d88`).
- Semántica: **grado (gear) del DFS2010**, el escalado de frecuencia; la palabra vale `7` en el sellado del PC
  y `8` en el de la cámara (tema 9). No la lee ni el camino de apagado ni el térmico.
- **INFERENCIA**: es el único de los cuatro que sí depende del «hardware» (carga y relojes de CPU), pero
  modelarlo en QEMU sería inventar: no hay captura que ligue carga de CPU emulada con el grado 7/8.
  Criterio de cierre: dos volcados de la cámara en estados de carga distintos (frío/reposo y foto) para ver la
  serie de valores, o el `kdfs` del userland.

---

## 6. MEDIDO en el emulador (NAND `arnes/bt420/e.nand`, paquete 4.20, árbol de partida + solo `01-loader3`)

Runner propio (`run23.py`, sin tocar el repo): arranca la NAND (copia `--reflink`), espera, y volca por el
monitor de QEMU el anillo de boottime (`0x834C0000`, 128 KiB), el klog (`0x834E0000`) y la Backup
(`0x82EC0000`, `0xD1000`).

1. **La reanudación llega hasta el final** (MEDIDO, klog): `LD3: Load Image WBI1 MODE#11 (RMEM lost): 1007
   sections` → `PM early resume` → `UDIF: resume start: gpio…backup…udate…kikilog…dmm` →
   **`UDIF: resume start: UPM` 7.776434 → `resume end: UPM` 7.785205** → `liro resume complete` →
   `PM: resume of devices complete after 5.829 msecs` → `Restarting tasks ... done.` (8.065049).
2. **El anillo de boottime tiene UNA sola línea** a los 240 s: `2: 29 E  EV PIN_NOTIFY`. Ni `IM_RES_CMP`, ni
   `ACT_ALL`, ni `EV OFF`, ni `add_off_factor`. (Igual a los 150 s y a los 240 s, dos corridas con la NAND y el árbol de partida; tema 8 lo vio igual.)
3. ⇒ **El encadenado no se dispara porque `ACT_ALL` no llega**: `add_off_factor 0x13` se escribe en el `EV OFF`
   que `upm` cierra tras `IM_RES_CMP→ACT_ALL`; sin ese hito no hay nada que decidir. `upm` sí reanuda y por
   tanto `k_upm_setup_boot_factor` sí recalcula `g_bf` en cada arranque (lo dice el klog, no una hipótesis).
4. **Nota de herramienta** (para el orquestador): `upm.ko:.data` **no** se puede leer con un `pmemsave` de la
   zona de módulos por aritmética de VA (probé `0x3f000000`, `0x7e000000` y `0xbf000000`: ceros; `0x82EC0000` y
   `0x834C0000` sí tienen datos). `module_alloc` reparte páginas dinámicas: hay que resolver el VA con las tablas
   de páginas del `im.elf` vivo (lo que ya hace `scripts/wbi/upm_modulo.py` sobre instantáneas) o volcar 1 GB y
   buscar la firma. Queda así anotado para no repetir el intento.
5. **Aviso de integración (MEDIDO, A/B con la misma NAND y el mismo runner)**: con
   `11+12+13+15+16` aplicados sobre el árbol de partida, la reanudación **no ocurre**: el arranque se queda en
   `stage 1 (loader)` y el usuario `a6kcopy` muere con `section translation fault (0x005) at 0x040e7004`
   (monitor de excepción del kernel). Con el árbol de partida reanuda (punto 1). No es de este tema, pero el
   sospechoso directo es `16-backup-modelo.patch`, que toca `provision/a6kcopy.c`. Además, el trozo de
   `13-termicos.patch` que añade dos campos al estado de la máquina **no aplica** después de 11/12 (contexto
   desplazado): lo tuve que insertar a mano. Conviene que el orquestador aplique en el orden 11→12→13 y
   reconstruya `a6kcopy` (`provision/build-a6kcopy.sh`) después del 16.

---

## 7. ¿Alguna de las cuatro palabras puede producir el `0x13`? No: el camino térmico es otro

**VERIFICADO EN BYTES** (desensamblado de `upm.ko`):

- `k_upm_apicb_heat_alert_self_get` (`0x520`) emite a `0x920141` el factor **19** si `kind == 1` (caja) y **15**
  si `kind == 0` (batería) — informe del tema 3, reconfirmado aquí.
- `kind`/`level` salen de `upm_copy_heat_alert_box` (`0x7400`) a partir de **`.data+0x140/0x144/0x148`**, que
  los pone `upm_calc_heat_alert_box` (`0x6968`) comparando **`.data+0x390`** con las tablas
  **`.data+0x250/0x251/0x254/0x255/0x258`** (+ los 2 bits altos en `0x26c`–`0x274`).
- En esos tres rangos de `.text` (0x520–0x740, 0x6064–0x6418, 0x6968–0x6ce4) **no hay ni un literal que apunte
  a `g_bf`, `g_ps` ni `dfs`** (el test lo comprueba palabra por palabra). Y `g_bf+0x14` y `+0x8` no se leen
  fuera de `k_upm_setup_boot_factor`/`_default`/`notify`/`apicb`/`exit`.
- El único cruce real entre `g_bf` y el apagado es vecinal y de dirección contraria: el manejador
  `k_upm_off_factor_handler_inactive` **escribe** `g_bf+0xc = 4` (`0xfbb4`), no lo lee para decidir nada.

Por tanto, **inyectar estas cuatro palabras en una WBI no puede hacer que el emulador ejecute el `0x13`**
(era la hipótesis del tema 9 y del candidato «4.21»); sirve para que la WBI sea idéntica, no para reproducir el
fallo. Lo mismo vale para el injerto: `injerta_bateria.CAMPOS` hoy **no** las incluye y el test impide que se
añadan sin revisar este informe.

---

## 8. Qué tendría una cámara fría real, y qué le falta al emulador para producirlo

| palabra | cámara fría real | por qué | quién lo produce | estado en el emulador |
|---|---|---|---|---|
| `g_bf+0x8` | **3** = `BF_KEY_POWER_SLIDE` | se enciende deslizando el interruptor; es el `bfkey` del PON | Loader3 (motivo de PON en el búfer de `0xFA0029`) + `k_upm_setup_boot_factor` | `0` `BF_KEY_DEFAULT`: el sustituto no publica motivo ⇒ el despacho no casa |
| `g_bf+0x14` | `0x04170001` (bits 0,16,17,18,20,26) | máscara de causas de ese arranque | ídem, con los bytes del búfer de `0xFA0018` | `0x043f0001`: le sobran los bits 19 y 21 (byte 5 del búfer distinto) |
| `g_ps+0x8` | **2** = `PS_TYPE_BATTERY` | la cámara va con la NP-FW50 puesta | `k_upm_apicb_power_status` con el mensaje vivo `0x920131` (productor fuera de `upm`) | `1` = ACV, por el camino por defecto de Backup (`0x920012`/`0x92002A`) |
| `dfs+0x14` | 7 u 8 (gear del DFS) | carga y relojes | `k_dfs_tsk`/`k_dfs_apicb` | 7 (y sin modelo de DVFS: no hay nada que lo mueva) |

**No propongo parche de máquina** para las tres primeras por una razón de fidelidad: los tres valores son
consecuencia de **datos de Backup y de mensajes del cargador/PMIC**, no de un periférico que QEMU no modele.
Meter los números en QEMU (o en `injerta_bateria`) sería exactamente el injerto que el brief prohíbe y taparía
el hueco real. Lo que hay que arreglar es el **sustituto de Loader3**, y para eso falta un dato que hoy no
tenemos (el contenido de los búferes de `0xFA0029`/`0xFA0018`), así que queda como pendiente con criterio.

Diff **propuesto** (no aplicado; va aquí porque `provision/loader.sh` no es de este tema), para cuando exista
la captura de esos dos búferes:

```diff
--- a/provision/loader.sh
+++ b/provision/loader.sh
@@
-# TODO: motivo de PON.  upm lo lee del bufer no cacheado cuya PA esta en Backup 0xFA0029
-# (palabra r5 de k_upm_setup_boot_factor) y de los bytes del de 0xFA0018.
+# Motivo de PON (tema 23).  El bufer va a la PA que diga Backup 0xFA0029 y lo llena el cargador;
+# upm toma r5 = *(buf) (0xFA0029) y la clave de 5 bits de b[3] (0xFA0018).  Los valores EXACTOS
+# de la camara estan pendientes de captura (ver reports/emu-wbi-100/tema-23-gbf-estado.md §8);
+# mientras no haya captura NO se rellena: un 4/0x28 inventado daria g_bf+8 = 3 sin ser cierto.
```

(Cuando llegue la captura, la comprobación es directa: con `r5=4` y clave `0x28`, `g_bf+8` pasa a `3`
y `g_bf+0x14` a `0x0417xxxx`; el test de `bfkey2str` ya fija el nombre.)

---

## 9. Tests

`tests/test_emu_wbi_23_gbf_estado.py` (pytest, 9 pasan + 1 se salta sin volcado):

1. bloques, tamaños y `g_off_factor = g_bf+0x20` (con el literal `.text+0xfd68`);
2. **inventario cerrado** de literales a los tres bloques (7 `g_bf`, 4 `g_ps`, 13 `dfs`) — si alguien añade un
   escritor, el test falla y obliga a actualizar la tabla;
3. valores iniciales del `.ko` (`2`, `1`, `0`, `-1`…): cualquier `3`/`2` de una WBI viva es código;
4. los ids de Backup de `k_upm_setup_boot_factor` y de `apicb_power_status`, y las cadenas
   `PS_TYPE_ACV`/`PS_TYPE_BATTERY`;
5. `bfkey2str` decodificado a mano (`3 → BF_KEY_POWER_SLIDE`, `0 → BF_KEY_DEFAULT`…);
6. `dfs+0x14` dentro del bloque de 13 literales;
7. **nadie térmico toca los bloques** (barrido de literales en `0x520`, `0x6064`, `0x6968`);
8. `injerta_bateria.CAMPOS` **no** incluye las cuatro palabras;
9. opcional con `A6000_WBI23_DUMP=<mods.bin>`: mide y **no** impone los valores del volcado.

```
.venv/bin/python -m pytest tests/test_emu_wbi_23_gbf_estado.py -q   → 9 passed, 1 skipped
.venv/bin/ruff check tests/test_emu_wbi_23_gbf_estado.py            → All checks passed!
.venv/bin/python -m mypy tests/test_emu_wbi_23_gbf_estado.py        → Success
```

---

## 10. Límites

- **No** he leído `upm.ko:.data` de una WBI viva en el emulador (§6.4: sin resolver el VA por tablas de páginas
  sale ceros). Los valores «PC» de las tablas son los del sellado que midió el tema 9 y el valor inicial del
  `.ko` (VERIFICADO EN BYTES aquí).
- **No** he podido leer los búferes de `0xFA0029`/`0xFA0018` (ni en cámara ni en emulador): de ahí que la tabla
  clave→`bfkey` esté verificada en código pero el valor de fábrica de esos bytes quede como pendiente.
- Los bits 0 y 26 de `g_bf+0x14` no tienen escritor identificado (§3.4); la explicación «heredado» es HIPÓTESIS.
- El «A/B» de integración de §6.5 tiene un solo par de medidas; no he bisecado qué parche de la oleada rompe el
  arranque (sería el siguiente paso barato: aplicar 11, 12, 15 y 16 sin 13).
- `g_ps+0x8`: los informes 02 y 09 dan valores cruzados para cámara/PC (uno dice cámara 2 / PC 1 y el otro lo
  contrario). La lectura del código (§4) dice que **la cámara en batería es 2** y que el `1` es el camino por
  defecto de Backup; me quedo con eso y lo dejo anotado para que el orquestador no sume los dos como si fueran
  independientes.
