# EMU-WBI-100 · tema 11 — `.data`/`.bss` de todos los módulos del kernel en la WBI

- **Fecha:** 30-11-2026. **Estado:** cerrado en lo medido; un modelo propuesto (parche 111) pendiente de
  re-sellar en el emulador; injertos nuevos: ninguno justificado (lista y razones en §5).
- **Fuentes (solo lectura del PC):**
  - **PC**: miembro `0700_part_image/dev/nflasha5` del paquete `build/wbi_propio/cfw-420-sellada-pc-a5/package-4.20/firmware_packed.dat`
    (WBI1, 39 539 680 B, 1007 secciones, vector `0x800523bc`, SHA-256 `3e919dc7e120d367…`). Es la WBI que
    selló **el emulador** (`build_package_wbi_propio.py --sellada-pc`) y a la que se aplicó
    `scripts/wbi/injerta_bateria.py` (14 palabras de `upm.data`).
  - **Cámara**: `analysis/camera-dumps/20261128-411-wbi1` (concatenación de `part00..07.bin`, verificada
    contra su `SHA256SUMS`; WBI1 genuina del 4.11, 62 914 560 B, 970 secciones, vector `0x800523bc`,
    SHA-256 `5adc717e8f273b60…`).
  - Módulos: los 53 `.ko` de `analysis/camera-extract/usr/kmod` + los 5 del initrd
    (`analysis/camera-extract/main/initrd.img_unpacked/kmod`); **idénticos byte a byte** a los del paquete
    4.20 (VERIFICADO EN BYTES: 53/53 SHA-256 iguales).
- **Reproducir** (~19 s, sin QEMU): `.venv/bin/python tests/test_emu_wbi_11_modulos.py --pc <DAT|WBI|carpeta>
  --camara analysis/camera-dumps/20261128-411-wbi1 --tabla --json /tmp/modulos-11.json`.

## 1. Método y mapa del core de un módulo

MAPEO (MEDIDO en las dos WBI; las 37 direcciones y los 37 tamaños de `module_core` son **idénticos** en
las dos instantáneas, así que el diff es palabra a palabra sin reubicar nada):

| zona | offset en `module_core` | cómo se obtiene |
|---|---|---|
| `.text` y demás `EXEC|ALLOC` | `0` … `core_text_size` | `module_core` y el campo `+0xD4`; `audita_wbi` ya lo compara |
| rodata, `__ksymtab`, `.modinfo`… | tras `.text` | no difieren (0 palabras, §2) |
| **`.data`** | `struct_module − sizeof(.data)` (alineado) | `+0xC4` de la lista `modules` |
| **`.gnu.linkonce.this_module`** | el propio `struct module` | `lista_modulos()` de `audita_wbi` |
| **`.bss`** | `this_module + sizeof(.gnu.linkonce.this_module)` | `sh_addralign` del `.ko` |
| cola (`.symtab`/`.strtab`/`.shstrtab` copiados por el cargador) | resto hasta `core_size` | **no** se compara: es metadato del `.ko` |

El reparto cuadra palabra a palabra: de las 1612 palabras distintas, **1612 caen dentro de `.data`,
`this_module` o `.bss` y 0 fuera** (MEDIDO con el script: `por_seccion = {.data: 58, this_module: 443,
.bss: 1111}`, `fuera = []`). `.text` sale idéntico en los 37 módulos, lo que confirma el anclaje `core+0`.

## 2. Tabla por módulo (palabras distintas)

MEDIDO. `libro-cargador` = `struct module`/`kobject`; `puntero` = dirección de kernel/módulo/alias;
`dato` = escalar (posible hardware vivo). Detalle palabra a palabra en `--json`.

| módulo | core | tamaño | palabras | libro-cargador | puntero | dato |
|---|---|---|---|---|---|---|
| `upm` | `0x3f326000` | `0x17b94` | 47 | 11 | 32 | 4 |
| `nfc` | `0x3f344000` | `0x022d6` | 12 | 11 | 1 | 0 |
| `grm_ma` | `0x3f34a000` | `0x05659` | 15 | 11 | 3 | 1 |
| `grm_gles` | `0x3f353000` | `0x01fd8` | 16 | 13 | 3 | 0 |
| `hdmi` | `0x3f358000` | `0x1cdef` | 35 | 13 | 17 | 5 |
| `cec` | `0x3f37f000` | `0x0cfd6` | 32 | 11 | 13 | 8 |
| `accel` | `0x3f394000` | `0x02bc8` | 13 | 11 | 2 | 0 |
| `mag` | `0x3f39a000` | `0x02031` | 13 | 11 | 2 | 0 |
| `compass` | `0x3f3a0000` | `0x00a9e` | 13 | 11 | 2 | 0 |
| `mcmn_drv` | `0x3f3a4000` | `0x12635` | 91 | 13 | 78 | 0 |
| `ms_drv` | `0x3f3bb000` | `0x2b602` | 21 | 13 | 8 | 0 |
| `mmc_drv` | `0x3f3f1000` | `0x1709a` | 33 | 11 | 22 | 0 |
| `sprop` | `0x3f410000` | `0x02e63` | 12 | 11 | 1 | 0 |
| `liro` | `0x3f416000` | `0x0c4a7` | 18 | 13 | 5 | 0 |
| `wlanMemoryAllocator` | `0x3f429000` | `0x009ac` | 14 | 11 | 3 | 0 |
| `devno` | `0x3f000000` | `0x00779` | 12 | 12 | 0 | 0 |
| `dmac` | `0x3f004000` | `0x02b18` | 14 | 14 | 0 | 0 |
| `ldec` | `0x3f00a000` | `0x01c3d` | 14 | 13 | 0 | 1 |
| `lld` | `0x3f00f000` | `0x0b7f3` | 30 | 13 | 5 | 12 |
| `nand` | `0x3f01f000` | `0x1f5f1` | 136 | 12 | 90 | 34 |
| `osal_utm` | `0x3f045000` | `0x0084b` | 12 | 11 | 1 | 0 |
| `osal_uipc` | `0x3f049000` | `0x083a4` | 258 | 13 | 227 | 18 |
| `utimer` | `0x3f056000` | `0x052ea` | 186 | 11 | 170 | 5 |
| `backup` | `0x3f05f000` | `0x1335d` | 17 | 14 | 3 | 0 |
| `osal_ulogio` | `0x3f078000` | `0x0732b` | 25 | 12 | 9 | 4 |
| `input` | `0x3f084000` | `0x04c92` | 21 | 12 | 8 | 1 |
| `udate` | `0x3f08d000` | `0x023b4` | 16 | 12 | 2 | 2 |
| `indctr` | `0x3f093000` | `0x01ed7` | 16 | 11 | 5 | 0 |
| `i2c` | `0x3f098000` | `0x0340c` | 26 | 11 | 3 | 12 |
| `sircs` | `0x3f09f000` | `0x02308` | 15 | 11 | 4 | 0 |
| `stream` | `0x3f0a5000` | `0x00425` | 14 | 11 | 3 | 0 |
| `stream2` | `0x3f0a9000` | `0x0064d` | 13 | 11 | 2 | 0 |
| `usb_portMonitor` | `0x3f0ad000` | `0x02cc0` | 13 | 11 | 2 | 0 |
| `usbg_sen` | `0x3f0b3000` | `0x075f9` | 19 | 13 | 6 | 0 |
| `usb_extcmd` | `0x3f0bf000` | `0x02517` | 14 | 13 | 1 | 0 |
| `kikilog` | `0x3f0c5000` | `0x08661` | 18 | 13 | 3 | 2 |
| `dmm` | `0x3f0d2000` | `0x24eb9a` | 338 | 14 | 24 | 300 |
| **total (37)** | | | **1612** | **443** | **760** | **409** |

## 3. Las tres clases: qué es cada cosa

### 3a. Libro del cargador — 443 palabras, **nunca injertable**

MEDIDO: los **mismos** campos del `struct module` difieren en los 37 módulos (`+0x48:37, +0x54:37,
+0x58:37, +0x60:37, +0x74:8, +0x78:37, +0x7c:5, +0x80:5, +0x84:37, +0xfc:37, +0x100:37, +0x104:37,
+0x110:10, +0x114:10, +0x118:34, +0x11c:34, +0x120:2`). Son `mkobj`/`kobject`/`kset`, `holders_dir`,
`modinfo_attrs`, listas de dependencias y `refptr` (per-CPU): punteros a objetos que el kernel creó al
cargar el módulo. INFERENCIA (por la posición en `struct module` 3.0 y porque son punteros a
`0x4cf…`/`0x4d0…`, heap): no dependen de ningún periférico; **no se trasplantan** (en la cámara
apuntarían al heap del emulador).

### 3b. Punteros — 760 palabras, **nunca injertables** (pero delatan el reparto de memoria)

Familias por página de 1 MiB (PC → cámara, nº de palabras; MEDIDO):

| familia PC → cámara | nº | qué es |
|---|---|---|
| `0x4d0… → 0x40a…` | 273 | **pool `osal_uipc`**: en el emulador `uipc_opt = 0x4d000000`/`rtpool = 0x4d02…)`, en la cámara `0x40a80000`/`0x40aa…` |
| `0x4d0… → 0x4dd…` | 91 | listas/timers del kernel (heap) |
| `0x400… → 0x400…` | 67 | **buffers del cargador en la IRAM en chip**: `Mumin_G_Ebi/Pbi/Vbi`: `0x40008000`/`0x4000d000`/`0x40012000` (PC) frente a `0x40007200`/`0x4000ba00`/`0x4000fa00` (cámara) |
| `0x4e1/0x4e2 → 0x4d1` | 76 | `kmalloc` del propio arranque |
| `0x4da→0x4da`, `0x4cf→0x4cf`, `0x4d3→0x4cf`, `0x3f1→0x3f1` | 20/13/9/18 | same-region, distinto objeto (listas, `seq_file`, `proc_dir`) |
| resto | ~250 | otras parejas de heap |

INFERENCIA: todas son direcciones de **este** arranque. Consecuencia importante para CAM-418: el pool de
`osal_uipc` cae en el emulador en `0x4d000000` y en la cámara en `0x40a80000` — **0xC580000 (197 MiB) de
diferencia**; los ~273 punteros de módulos (más los del userland y del propio pool) apuntan en la cámara
a una zona que su kernel usa para otra cosa. Es la divergencia de reparto de memoria más grande de la
instantánea y encaja como causa candidata del `SUS_ERROR` del 4.19/4.20 en cámara. HIPÓTESIS, y así se
probaría sin cámara: forzar en el emulador la base del pool a la de la cámara (reservar la región antes
de que `osal_uipc` pida memoria, `-m`/`memmap` o un `rom_add_blob` que marque la zona), re-sellar y ver
si el resto de punteros de la familia `0x40a…` aparecen solos. Tema 9 (diff global de RAM) y tema 16
(PMIC/alimentación) son los destinatarios naturales; **no lo toco aquí**.

Corolario práctico: **cualquier* injerto de estas 760 palabras sería falso** (dejaría el árbol de objetos
del kernel apuntando a dos espacios a la vez).

### 3c. Datos (`dato`) — 409 palabras; aquí está el hardware vivo

MEDIDO. Desplazamiento relativo a su sección. Se agrupan por origen (última columna, INFERENCIA a partir
del símbolo y del código; ver §4 para la evidencia).

| módulo | sección | símbolo | desplazamiento | nº | PC | cámara |
|---|---|---|---|---|---|---|
| `upm` | `.data` | `g_bf` | `0x5f0`, `0x5fc` | 2 | `0x3`, `0x04170001` | `0x0`, `0x043f0001` |
| `upm` | `.data` | `g_ps` | `0x668` | 1 | `0x1` | `0x2` |
| `upm` | `.data` | — (hueco tras `g_ps`) | `0x68c` | 1 | `0x8` | `0x7` |
| `grm_ma` | `.bss` | — | `0x3c` | 1 | `0x19b42808` | `0x19b22808` |
| `hdmi` | `.data` | `hdmi_inter_shadow` | `0x308` | 1 | `0x0` | `0x80` |
| `hdmi` | `.bss` | `Ghdmi_data` | `0x9c`,`0xa0`,`0xa8`,`0xac` | 4 | `0x0cd492c2`,`0x07f37b5d`,`0x043c5f6c`,`0x0b009708` | `0x0cc792c2`,`0x0838ab5d`,`0x04372f6c`,`0x000437d8` |
| `cec` | `.data` | `cec_inter_shadow` | `0x2dc` | 1 | `0x120001ff` | `0x120000ff` |
| `cec` | `.bss` | — | `0x0`,`0x90`,`0x94`,`0x2b0` | 6 | `0x1`,`0x4`,`0x8`,`0x00100100` | `0x0`,`0xf`,`0x7`,`0x0` |
| `cec` | `.bss` | `g_cec_core_tx_control` | `0x3fc` | 1 | `0x34000000` | `0x0` |
| `ldec` | `.bss` | — | `0x0` | 1 | `0x18b80a44` | `0x18595a44` |
| `lld` | `.bss` | — (copia del *devinfo*) | `0x10`,`0x14`,`0x1c`,`0x20` | 12 | `0x800`,`0x2e`,`0xc350`,`0x0` | `0x1000`,`0x56`,`0x186a0`,`0x1` |
| `nand` | `.data` | — | `0xc0` | 1 | `0x000f1800` | `0x000ec800` |
| `nand` | `.bss` | `g_dev` | `0xc4`,`0xc8`,`0xe8`,`0x150` | 12 | `0x8`,`0x1e300000`,`0x78c`,`0x670` | `0x4`,`0x1d900000`,`0x764`,`0x656` |
| `nand` | `.bss` | — | `0xcac`,`0xcb0` | 2 | `0x1b8c`,`0x145d` | `0x1c7d`,`0x14f9` |
| `nand` | `.bss` | `init_param` | `0xedc` | 1 | `0x4` | `0x1` |
| `nand` | `.bss` | `init_reg_param` | `0xefc`…`0xf1c` | 18 | `0x0`,`0x1f1f`… | `0x1`,`0x1010`… |
| `osal_uipc` | `.bss` | `rtpool` | `0x80`,`0x84`,`0x164`,`0x1f0` | 7 | `0x9f60`,`0xb40`,`0x3f40`,`0xfc0` | `0x9f20`,`0x2a80`,`0x3f00`,`0xfa0` |
| `osal_uipc` | `.bss` | `uipc_stat` | `0xb1c`… | 3 | `0x2b3`,`0x14a`,`0x113` | `0x2b5`,`0x14b`,`0x115` |
| `osal_uipc` | `.bss` | — | `0xb30`,`0xb34`,`0x1144`,`0x1148` | 7 | `0xe07ffff8`,`0xffffff83`,`0xffffffff`,`0x80000013` | `0xe637fff8`,`0xffffc8ff`,`0xfffffffb`,`0x77` |
| `osal_uipc` | `.bss` | `vpool` | `0x156c` | 1 | `0xcca0` | `0xc400` |
| `utimer` | `.bss` | — | `0x2020`,`0x20f4`,`0x2110` | 5 | `0x016cbe66`,`0x0164a286`,`0x2006ca11` | `0x0384aafe`,`0x0367f6f3`,`0x200a6e21` |
| `osal_ulogio` | `.bss` | — | `0x254`,`0x258`,`0x25c`,`0x2bc` | 4 | `0x040cd010`×3,`0xfffffffe` | `0x04081010`×3,`0x0` |
| `input` | `.bss` | — | `0x24` | 1 | `0xffff940b` | `0xffffa14d` |
| `udate` | `.data` | — | `0x10` | 1 | `0x0045da09` | `0x0055602d` |
| `udate` | `.bss` | — | `0x14` | 1 | `0x13` | `0x35` |
| `i2c` | `.bss` | — | `0x14`,`0x48`,`0x50`,`0x58`… | 12 | `0x1`,`0x0`,`0x0`,`0x1` | `0xa`,`0x1`,`0x3`,`0x3` |
| `kikilog` | `.data` / `.bss` | — / `notify_thread_qid` | `0xe4` / `0x0` | 2 | `0x01106091` | `0x01106093` |
| `dmm` | `.bss` | — (bloque del mapa DMM) | `0x11c` … `0x80d54` | **300** | p. ej. `0x01395db7`,`0x001041fd` | `0x0301cf1c`,`0x0028dd50` |

## 4. Qué proviene de hardware vivo

| grupo | palabras | origen (evidencia) | clase |
|---|---|---|---|
| Geometría de la NAND (`lld` 12; `nand`: `g_dev` 12 + 2 contadores de bloques + `.data` 1 + `init_param/init_reg_param` 19) | 46 | la deja el cargador/ARM7 en la SRAM en chip a `PA 0x3F00` y `PA 0xC0000C00`/`0xC0001500`; `lld.ko` la copia a su `.bss` (`boss_lld_direct_get_dev_info_save_sram`) — VERIFICADO EN BYTES: las 13 palabras de la cámara están en `lld core+0x9f40` = `0x3f018f40` | **hardware vivo (flash)**; el modelo del emulador es el que manda → §6 |
| Reloj/contadores (`utimer` 3, `udate` 2, `kikilog` 2, `osal_ulogio` 4, `input` 1, marcas de `hdmi`/`cec`) | ~25 | timetags (`0x016cbe66`/`0x0384aafe`), segundos desde el arranque (`udate.data+0x10` = 0x45da09 s ≈ 52,9 días frente a 0x55602d ≈ 64,8 días), nº de arranques (`udate.bss+0x14` = 19 frente a 53) | **hardware vivo (reloj)** → tema 10 |
| Sub-micro/alimentación (`upm` `g_ps`, `g_bf`) | 4 | `k_upm_apicb_power_status` escribe `.data+0x660` (`g_ps`), `k_upm_notify_power_status` `.data+0x664`, `k_upm_setup_boot_factor`/`k_upm_apicb_battery_check` `.data+0x5e8` (`g_bf`), `add_off_factor`/`get_max_off_factor`/`k_upm_apicb_off_factor` `.data+0x608…0x61c` (MEDIDO en `.rel.text` de `upm.ko`, tipo `R_ARM_ABS32` a la sección `.data`) | **hardware vivo (sub-micro)**: `g_ps+8` es estado de alimentación, `g_bf` el bloque del *boot factor* |
| `i2c` | 12 | estado del adaptador/ámbito: nº de dispositivos, reintentos, flags de transferencia (`0x41720087` es además valor de registro empaquetado) | **hardware vivo (bus I²C)**: la cámara ve dispositivos (PMIC, sub-micro, sensores) que el emulador no modela |
| `hdmi`/`cec` | 13 | `hdmi_inter_shadow`, `cec_inter_shadow` y el bloque `Ghdmi_data` son **espejos de registros** de los bloques HDMI/CEC | **hardware vivo (registros)**: la máquina no tiene modelo de HDMI/CEC |
| `grm_ma`, `ldec`, `mmc_drv`, `liro`, `stream*`, `usbg_sen`, `dmm` punteros… | 30 | descriptores DMA: `0xc2a9e840`/`0xc2af7000` son alias no cacheado de `0x82a9e840`/`0x82af7000`; `0x18b80a44` lleva longitud + dirección | **DMA/heap del arranque** (justificado, no injertable) |
| `osal_uipc` `rtpool`/`vpool`/`uipc_stat` | 11 | contabilidad del pool (offsets libres, estadísticas de mensajes) | heap del arranque (justificado) |
| `dmm` `.bss` | 300 | mapa/estadísticas del gestor de memoria multimedia (un único objeto sin símbolo, `0x0…0xa0000`); cambia con el `DmmConfig` y con la carga | configuración + contadores: justificado, y **no** se injerta |

## 5. Injertos propuestos

Regla: solo se injerta lo que (a) es medición de hardware que el PC no puede producir y (b) no deja el
estado del kernel apuntando a dos espacios distintos.

1. **Ningún injerto nuevo de `.data`/`.bss` de módulos.** 443 + 760 palabras son libro del cargador o
   punteros de este arranque (no trasplantables por construcción). De las 409 `dato`, todas salvo las de
   `upm` son lecturas de periférico o contadores que deben **producirse** (modelo) y no copiarse; copiarlas
   haría al emulador más permisivo que la cámara (regla 4 del brief).
2. **Batería (`upm.data`)**: ya está (14 palabras, `scripts/wbi/injerta_bateria.py`). Este informe lo
   confirma: con el 4.20 las palabras de ese grupo **ya no difieren**; las 4 que quedan
   (`g_bf+0x8`, `g_bf+0x14`, `g_ps+0x8`, `.data+0x68c`) son estado del camino de apagado/encendido, **no**
   batería. Candidatas a injerto **solo si** el re-sellado (§6) demuestra que el 4.20′ sigue apagándose y
   se identifica que su origen es el sub-micro; hoy no hay evidencia para hacerlo.
3. **Geometría NAND**: no injertar; modelarla (§6). Injertarla haría que el `lld` del emulador hablara de
   una flash que su controlador no tiene.
4. **Nada de `i2c`, `hdmi`, `cec`**: son lecturas; el modelo es la máquina (temas 1/3/16 y un futuro
   modelo HDMI/CEC). Mientras no exista, quedan como diferencia explicada.

Para `audita_wbi` (propuesta, no lo toco): añadir `--datos-modulos` que compare `.data`/`.bss` con esta
clasificación como lista blanca, para que el objetivo «0 diferencias no explicadas» cubra también los
módulos. El script de este tema es *drop-in*: `tests/test_emu_wbi_11_modulos.py` funciona como CLI y como
`pytest`; si el orquestador prefiere `scripts/wbi/audita_modulos.py`, basta moverlo (no importa nada
propio del test).

## 6. Parche 111 — geometría de la NAND: la del emulador no era la de la cámara

VERIFICADO EN BYTES. Las 13 palabras que el cargador deja en `PA 0x3F00` y `lld.ko` copia a su `.bss`
(`lld core 0x3f00f000 + 0x9f40`) son:

| # | emulador (= `nand_devinfo[]` de la máquina) | cámara (WBI genuina) |
|---|---|---|
| 0-3 | `0`, `0xc0000c00`, `6`, `1` | iguales |
| 4 | `0x800` | **`0x1000`** |
| 5 | `0x2e` | **`0x56`** |
| 6 | `5` | igual |
| 7 | `0xc350` | **`0x186a0`** |
| 8 | `0` | **`1`** |
| 9-11 | `0`, `0`, `0` | iguales |
| 12 | `4` | **`1`** |

El comentario del código decía que eran «the real camera's copy, recovered from lld's .bss (VA
0x3f018b78)»; 0x3f018b78 es una zona de **cadenas** del módulo y, medida la copia buena
(`0x3f018f40`), **5 de las 13 palabras no son las de la cámara**: son las que producía el propio
emulador. Además la palabra 4 (`0x800`) contradecía el propio modelo de flash de la máquina
(`qemu/hw/block/cxd90014_nand.c`: `PSZ 4096`). El parche deja la geometría que ve `lld`/`nand` igual que
en la cámara:

`scripts/emu/maquina/111-nand-devinfo-camara.patch` (aplica limpio: MEDIDO `patch -p1 --dry-run` sobre
`28455f9`+`01-loader3-escalera-wbi.patch` en `$A6000_COMPLETO/a6000-qemu`; solo cambia el array y su
comentario en `qemu/hw/arm/sony_a6000.c`).

**Verificación pendiente (criterio de cierre):** `completa.py escalera` del 4.20 con el parche y volver a
correr este script; las 12 palabras de `lld.bss` y las de `nand.g_dev` que dependen del *devinfo* deben
quedar en los valores de la cámara. No se ha hecho aquí porque exige re-sellar (QEMU) y el presupuesto de
recursos es del orquestador. Riesgo: si el controlador emulado no fuera de 4096 B de página, el `lld`
calcularía direcciones con una geometría que su flash no tiene; el modelo dice que sí lo es.

Queda **fuera** de 111 la otra mitad del grupo NAND: `nand.g_dev+0xc` (`8` frente a `4`, tamaño de bus
del chip) y `g_dev+0xc8` (`0x1e300000` frente a `0x1d900000`, capacidad útil) — dependen del modelo del
chip y del mapa de bloques malos, no del *devinfo*; son de tema 14.

## 6b. Evidencia ejecutada

| comando | resultado |
|---|---|
| `.venv/bin/python tests/test_emu_wbi_11_modulos.py --pc /tmp/pc.wbi --camara analysis/camera-dumps/20261128-411-wbi1 --tabla` | 37 módulos, 1612 palabras (`puntero` 760, `dato` 409, `libro-cargador` 443), `fuera = []`; ~19 s |
| `.venv/bin/python -m pytest tests/test_emu_wbi_11_modulos.py -q` | `4 passed` (layout, símbolos, clases, contenido del parche 111) |
| `ruff check` / `mypy` del mismo fichero | `All checks passed!` / `Success: no issues found` |
| `patch -p1 --dry-run` del 111 en `$A6000_COMPLETO/a6000-qemu` (28455f9 + `01-loader3-escalera-wbi.patch`) | `checking file qemu/hw/arm/sony_a6000.c` (aplica limpio) |
| `python3 scripts/audit/check_order.py` · `pytest tests/test_order.py` | `ORDEN: todo cumple` · `2 passed` |

## 7. Límites

- Solo dos instantáneas (una del PC, una de la cámara). No prueba qué palabras cambian con el tiempo
  dentro de una misma máquina: las de reloj y contadores lo harán.
- La atribución símbolo→palabra usa la `.symtab` del `.ko`; los objetos sin símbolo (el bloque de `dmm`,
  el hueco `.data+0x68c` de `upm`, `lld.bss`, `i2c.bss`) se describen por origen, no por nombre.
- No he ejecutado QEMU: el parche 111 está verificado como *diff* y contra bytes, no re-sellando.
- No prueba que la divergencia del pool (`0x4d000000`/`0x40a80000`) sea la causa del `SUS_ERROR`; es
  HIPÓTESIS con su prueba descrita (§3b).
- `module_core` coincide en las 37 entradas, así que el diff no necesita reubicar; si un día no coincide,
  el script aborta con `ValueError`.

## 8. Enlaces

- `scripts/wbi/audita_wbi.py` (auditoría `.text`), `scripts/wbi/injerta_bateria.py` (injerto de batería),
  `reports/film-pb-1-wbi-escalera-emulada-20261129.md` §6d (las 4 palabras que quedaban).
- `scripts/emu/maquina/111-nand-devinfo-camara.patch`, `tests/test_emu_wbi_11_modulos.py`.
- Temas con los que limita: 1/3/16 (sub-micro, térmicos, PMIC), 4/5 (`upm` y factores), 9 (diff global de
  RAM), 10 (relojes), 14 (NAND/FTL/MuMin), 15 (escalera/cargador).
