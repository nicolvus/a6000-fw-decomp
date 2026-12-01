# EMU-WBI-100 · Tema 02 — Batería inteligente (IB) del NP-FW50 y su efecto real en `upm`

**Fecha:** 30-11-2026 · **Estado:** CERRADO CON LÍMITE (análisis y modelo cerrados; el pack medido en
QEMU contra la captura; quedan `g_bf`, `.data+0x68C` y el id del pack) · **Caso:** CAM-418 / EMU-WBI-100

**Fuentes (todas del PC, cámara intacta):**

| Fuente | Qué es | Huella |
|---|---|---|
| `analysis/camera-dumps/20261128-411-wbi1/part00..07.bin` | WBI genuina sellada por la cámara con el 4.11 | 970 secciones, `0xa600000` B de RAM |
| `build/wbi_propio/cfw-419-sellada-pc-a5/package-4.19` | WBI sellada en el PC **sin** injerto | DAT `7edc515a…` |
| `build/wbi_propio/cfw-420-sellada-pc-a5/package-4.20` | WBI sellada en el PC **con** `injerta_bateria.py` | DAT `a2da0f0f…` |
| `analysis/camera-extract/usr/kmod/upm.ko` | módulo del núcleo que decide batería y factor de apagado | sha256 `6072d9e5…ceca6b` |
| `$A6000_COMPLETO/a6000-qemu/data/submicro_frames.bin` | marcos 0x20/0x30 del **actualizador** (imagen de fábrica) | 256 B, PA `0x8334417C` |

`.data` de `upm` está en la **misma VA en las tres WBI**: `0x3F33A940` (MEDIDO, traducido por las
tablas de páginas con `audita_wbi.Ram` + `ZonaModulos`). Todos los desplazamientos de este informe
son relativos a `.data` de `upm.ko`, con los nombres de su propio `.symtab`:

```
+0x000 g_upm          +0x050 g_upm_batt_level   +0x15c backup_battery_data  +0x2ec bkid_ldr_boot_mode
+0x2ed front_all_data_state  +0x2f4 g_upm_front  +0x354 frt_batt_data_box   +0x5e8 g_bf
+0x65c sec_timeout    +0x660 g_ps              +0x834 proc_upm_bootmode    +0x848 udif_upm
```

---

## 1. Resumen

1. **El injerto del 4.20 hace lo que dice**: las 13 palabras de batería de `upm.ko:.data` quedan
   **idénticas** a las de la cámara (`test_marco_bateria_del_420_es_el_de_la_camara`, VERIFICADO EN
   BYTES). Ya no hay "campos de batería que falten" **dentro de `upm`**.
2. **Quedan cuatro palabras distintas, y ninguna es del pack** (§2.2). Una de ellas sí es de
   alimentación: `g_ps+0x8`, el **tipo de fuente** — la cámara selló `2` (`PS_TYPE_BATTERY`) y el PC
   sella `1` (`PS_TYPE_ACV`). No está en el grupo que injerta `injerta_bateria.py`.
3. **El disparador del apagado no es la batería de `upm.data`** (MEDIDO en cámara con el 4.20, §5):
   con la batería idéntica a la de la cámara, el 4.20 sigue cayendo con `add_off_factor: 0x13` y luego
   `0x1d` + `SUS_ERROR`. Lo que queda por descartar es (a) el estado de alimentación (`g_ps`) y (b) el
   camino térmico, que **no** vive en las palabras de batería (lo lleva el tema 03).
4. **Modelo de pack entregado y MEDIDO en el emulador** (§6.4): `scripts/emu/maquina/12-bateria-ib.patch`
   reinyecta en el marco slot-A del sub-micro los 40 B que la **cámara real** entregó a su propio
   `av-cam` (no valores inventados). Con el bloque de fábrica, `upm` vivo en QEMU da
   `+0x348=0x10263`, `+0x370=0x6d`, `+0x668=1`; inyectando el de la cámara, a los 10 s:
   `+0x348=0x1027d`, `+0x370=+0x3bc=0x67`, `+0x668=2` (`PS_TYPE_BATTERY`), `+0x130=3`. O sea: la
   batería **y** el tipo de alimentación que el núcleo ve pasan a ser los de la cámara.
   Ojo: **el tema 01 ocupa el mismo sitio con los mismos bytes** (§6.3); el orquestador debe elegir uno.
5. **Defecto en `scripts/wbi/injerta_bateria.py`**: una de sus 14 palabras (`+0x2EC`) no es de batería,
   es `bkid_ldr_boot_mode` (§7).

---

## 2. Lo medido: 4.20 frente a la cámara, palabra a palabra en `upm.ko:.data`

Comando (script de una vez, fuera del repo; misma técnica que `injerta_bateria.upm_data`):

```
python3 -    # audita_wbi.Ram + ZonaModulos -> .data de upm -> diff de las 562 palabras
```

### 2.1 Las 13 palabras de batería: idénticas (VERIFICADO EN BYTES)

| `.data` | símbolo | 4.19 (sin injerto) | 4.20 = cámara 4.11 |
|---|---|---|---|
| `+0x088` | `g_upm_batt_level+0x38` | `0xffff0064` | `0x00020064` |
| `+0x0cc` | `g_upm_batt_level+0x7c` | `0x0000ff02` | `0x00000713` |
| `+0x0e0` | `g_upm_batt_level+0x90` | `0x09010201` | `0x07010201` |
| `+0x0fc` | `g_upm_batt_level+0xac` | `0x0000ff02` | `0x00000713` |
| `+0x130` | `g_upm_batt_level+0xe0` | `1` | `3` |
| `+0x134` | `g_upm_batt_level+0xe4` | `1` | `3` |
| `+0x138` | `g_upm_batt_level+0xe8` | `1` | `3` |
| `+0x348` | `g_upm_front+0x54` | `0x00010263` | `0x0001027d` |
| `+0x350` | `g_upm_front+0x5c` | `4` | `5` |
| `+0x370` | `frt_batt_data_box+0x1c` | `0x6d` | `0x67` |
| `+0x390` | `frt_batt_data_box+0x3c` | `0x00010263` | `0x0001027d` |
| `+0x3bc` | `frt_batt_data_box+0x68` | `0x6d` | `0x67` |
| `+0x454` | `frt_batt_data_box+0x100` | `0x00010263` | `0x0001027d` |

**Interpretación (INFERENCIA, del código del §3):** `+0x0E0` byte bajo = **tipo de batería**
(`0x09` desconocido → `0x07` InfoLithium); `+0x0CC/+0x0FC` = **id del pack** (`0xFF02` = «sin dato» →
`0x0713`); `+0x130/+0x134/+0x138` = estado por celda/slot (`1` = «no evaluado», `3` = medido);
`+0x370/+0x3BC` = código de **temperatura del pack** (`0x6D`=109 → `0x67`=103) y
`+0x348/+0x390/+0x454` = **temperatura de la caja** en crudo (`0x0263`→`0x027D`, 1/16 °C: 38,2 °C →
39,8 °C) — el desglose térmico está en `reports/emu-wbi-100/tema-03-termicos.md` §3.

### 2.2 Las únicas cuatro palabras que siguen distintas (VERIFICADO EN BYTES)

| `.data` | símbolo | cámara 4.11 | 4.20 (PC) | qué es |
|---|---|---|---|---|
| `+0x5F0` | `g_bf+0x8` | `0` | `3` | factor de arranque (contador) — **abierto** |
| `+0x5FC` | `g_bf+0x14` | `0x043F0001` | `0x04170001` | factor de arranque (clave `0x43F`/`0x417`) — **abierto** |
| `+0x668` | `g_ps+0x8` | `2` = `PS_TYPE_BATTERY` | `1` = `PS_TYPE_ACV` | **tipo de alimentación** (§4) |
| `+0x68C` | `?.data+0x68c` | `7` | `8` | palabra sin símbolo entre `g_ps` y `proc_upm_bootmode` — **abierto** |

Las demás diferencias (29 palabras en total) son **punteros**: `g_upm`, `g_upm_batt_level`,
`g_upm_front`, `g_bf`, `g_ps`… apuntan a la base del módulo (`0x40AA…` en la cámara, `0x4D02…` en el
PC) y `+0x5C4/+0x5CC/+0x67C` son dos listas del montón del núcleo (`0x4CD9…` frente a `0x4CEB…`).

`test_marco_bateria_del_420_es_el_de_la_camara` fija exactamente esto: batería igual y
`{0x5F0, 0x5FC, 0x668, 0x68C}` como resto, de modo que si alguien vuelve a tocar el injerto o el
modelo, salta.

---

## 3. De dónde salen esas palabras: el marco del sub-micro

### 3.1 El marco 0x20/0x30 de la cámara (VERIFICADO EN BYTES)

Barrido de las 970 secciones de la WBI del 4.11 buscando pares de 128 B con CRC-16/CCITT-FALSE
(`crc_hqx(…, 0xFFFF)`, el mismo que valida `scripts/emu/compara_bateria.py`): **un solo** par válido,
en PA `0x4334417C` (256 B, tipo `0x20` + tipo `0x30`), el mismo desplazamiento que ocupa en la imagen
del actualizador (`0x8334417C`, alias `0x4…`/`0x8…`). Sus bytes `0x38..0x5F` frente a los del
actualizador:

```
cámara  0x38: 50 00 7d 02 4c 64 67 00 80 00 00 00 49 88 84 03
fábrica 0x38: 60 00 63 02 40 64 6d 00 80 00 00 00 3f 88 27 04
cámara  0x48: a0 04 83 00 40 44 67 c2 d4 e6 0f 00 00 61 01 a2
fábrica 0x48: 27 04 03 00 40 44 6d a9 b3 be 0e 00 00 00 00 e2
cámara  0x58: 04 08 67 c8 c8 20 21 00
fábrica 0x58: 04 08 37 b4 c8 1f ff 18
```

### 3.2 Las dos palabras que se pueden seguir hasta el final (VERIFICADO EN BYTES)

| marco `0x20` | `upm.ko:.data` | cámara | fábrica → 4.19 |
|---|---|---|---|
| `+0x3A` u16 | `+0x348`, `+0x390`, `+0x454` | `0x027D` | `0x0263` |
| `+0x3E` u8 | `+0x370`, `+0x3BC` | `0x67` | `0x6D` |

Las seis palabras de `upm.data` que separan el 4.19 de la cámara son **exactamente** esos dos valores
repetidos; y son los mismos que separan el marco de fábrica del marco real. **El marco del sub-micro
es la fuente** de esas palabras, y el PC estaba entregando el de la imagen de fábrica (una batería de
banco de producción), no el de la cámara. `test_fuente_del_marco_del_submicro` lo comprueba en las dos
direcciones.

### 3.3 El camino hasta `upm` y el registro de la batería (INFERENCIA, del código)

- `k_upm_apicb_battery_state` (`upm.ko@0x78b0`): `memcpy(.data+0x320, msg, 26)` y llama a
  `upm_seq_battery_state`. Es el mensaje `0x28022E` de 26 B que `av-cam` fabrica a partir del marco
  (coincide con `scripts/emu/compara_bateria.py`, que ya describía «payloads UPM de 0x28022e» de 26 B).
- `upm_seq_battery_state` (`0x6d84`): `payload[0]` = **slot 1/2/3** → registro en
  `g_upm_batt_level + 0xc4·(slot−1)`; el resto de bytes del payload se reparten por los campos que
  leen los `upm_senser_ib_*`.
- Los `upm_senser_ib_*` **no hablan con el hardware**: copian bytes de `.data`. Mapa verificado
  leyendo la instrucción de cada uno (base `.data+0x50`, desplazamiento):

| getter (VA) | `.data` (slot 1 / slot 2) | campo |
|---|---|---|
| `upm_senser_ib_connect` `0x8e0c` | `+0x305` / `+0x3C9` | conectada |
| `upm_senser_ib_code` `0x8dac` | `+0x307` / `+0x3CB` | código |
| `upm_senser_ib_info` `0x8d5c` | `+0x308` | info (1 B) |
| `upm_senser_ib_safe` `0x8b7c` | `+0x30E/+0x30F` / `+0x3D2/+0x3D3` | límites «safe» |
| `upm_senser_ib_type` `0x8b1c` | `+0x310` / `+0x3D4` | **tipo** |
| `upm_senser_ib_amc` `0x8abc` | `+0x311` / `+0x3D5` | amperaje/pico |
| `upm_senser_ib_limit` `0x8a5c` | `+0x312` / `+0x3D6` | **límite** |
| `upm_senser_ib_t5_t6` `0x89ec` | `+0x313/+0x314` / `+0x3D7/+0x3D8` | **ib_t5_t6** |
| `upm_senser_ib_percent` `0x8590` | `+0x31A` / `+0x3DE` (`+0x44/+0x45`) | **nivel** |
| `upm_senser_ib_temperature` `0x917c` | `+0x320` / `+0x3E4` (`+0x334`, `+0x3A4`) | temperatura |
| `upm_senser_ib_cell_down` `0x891c` | `+0x328` / `+0x3EC` | **celdas caídas** |
| `upm_senser_ib_auth` `0x88bc` | `+0x335` / `+0x3F9` | **autenticación** |
| `upm_senser_ib_option` `0x8774` | `.data+0xD0+idx`, `idx = [r0+0x1C]` ≤ 39 | tabla de opciones (40 B) |

`AdjustCodeRes` (`0x12a3c`, VERIFICADO EN BYTES): despacha con `ldrb r3,[r0,#0x1a]` sobre 30 casos
(`sub r3,#1; cmp #29; ldrls pc,[pc,r3,lsl #2]`) y **no referencia `.data` en absoluto** — su tabla de
salto son 30 `R_ARM_ABS32` a `.text`. Lo llama `upm_cb_senser+0x40` (`AdjustCodeRes` resuelve el campo
`code` del senser, `upm_senser_ib_code` `0x8dac`), así que no es estado guardado del pack y no puede
explicar ninguna diferencia entre WBI.

`k_upm_setup_boot_factor` (`0xc1d0`, llamado desde `k_upm_init_boot_factor+0x6c` y **desde
`k_upm_resume+0x1c`**) recalcula `g_bf` en cada reanudación: es buena señal de que `g_bf+0x8/+0x14` se
refrescan al reanudar (INFERENCIA; cierra el §8 cuando se mida).

---

## 4. `g_ps`: la fuente de alimentación, la diferencia que el injerto no cubre

`k_upm_apicb_power_status` (`0x10ff4`) vuelca `g_ps` en su log de depuración; las cadenas salen de
las reubicaciones (VERIFICADO EN BYTES):

```
text+0x11144 -> '    g_ps @ %p'           text+0x11250 -> '   type: %d(%s)'
text+0x11244 -> 'PS_TYPE_ACV'             text+0x11248 -> 'PS_TYPE_BATTERY'   text+0x1124c -> 'UNKNOWN'
text+0x11254 -> 'PS_AC_CONNECT_OK'        text+0x11258 -> 'PS_AC_CONNECT_NG'  text+0x1125c -> '   jack: %d(%s)'
text+0x11260 -> 'PS_USB_POWER_SUPPLY_HIGH' … '_LOW' … '_NONE'                 text+0x1126c -> '    usb: %d(%s)'
```

y el código que elige la cadena es literal:

```
11154: ldr r1, [r6, #0x8]      ; r6 = g_ps
11158: cmp r1, #1  → 'PS_TYPE_ACV'      (0x11244)
11168: cmp r1, #2  → 'PS_TYPE_BATTERY'  (0x11248)    si no, 'UNKNOWN' (0x1124c)
11180: ldr r1, [r4, #0xc]  → jack      111a8: ldr r1, [r4, #0x14] → usb
```

Estado medido en las dos WBI:

| | tipo (`g_ps+0x8`) | jack (`+0xc`) | usb (`+0x14`) |
|---|---|---|---|
| cámara 4.11 | **2 = PS_TYPE_BATTERY** | 1 = OK | 0 = NONE |
| 4.19 y 4.20 (PC) | **1 = PS_TYPE_ACV** | 1 = OK | 0 = NONE |

MEDIDO en el emulador (§6.4): `g_ps+0x8` **no es estado congelado en la WBI**, lo decide el pack que
llega por el marco del sub-micro. Con el bloque de fábrica vale `1` (`PS_TYPE_ACV`) y con el de la
cámara, en 10 s, pasa a `2` (`PS_TYPE_BATTERY`). Es decir: el PC sella «adaptador AC» porque su `upm`
no reconoce el pack del actualizador, no porque hubiera USB delante. Sigue estando **fuera** del grupo
del injerto: si se quiere un 4.21 «batería idéntica», hay que añadir `+0x668` a `CAMPOS` (y quitar
`+0x2EC`, §7); pero la vía buena es modelar el marco (§6), que además arregla la temperatura.

---

## 5. Veredicto: ¿faltan campos de batería o el disparador no es la batería?

**MEDIDO (cámara, `reports/film-pb-1-wbi-escalera-emulada-20261129.md` §6d y
`analysis/camera-dumps/20261130-419-reflash/vigila.out`):** el 4.20 —que lleva injertado el grupo de
batería— sigue apagándose igual que el 4.19: `EV OFF add_off_factor: 0x13`, `go inact_app(active) by
check: 0x1`, `add_off_factor: 0x1d`, `setting SUS_ERROR` y apagado frío a los ~20 s.

**VERIFICADO EN BYTES (este informe):** tras el injerto, en `upm.ko:.data` no queda **ninguna**
diferencia de batería con la cámara; las cuatro palabras que siguen distintas son factor de arranque
(`g_bf`), tipo de alimentación (`g_ps`) y una palabra sin símbolo.

**MEDIDO en el emulador (§6.4):** con el bloque del pack de la cámara, `upm` vivo pasa a dar en 10 s
las mismas medidas y el mismo tipo de alimentación que la cámara (`+0x348`, `+0x370/+0x3BC`, `+0x668`,
`+0x130`). Es decir: **el emulador ya puede entregar exactamente lo mismo que la cámara**; lo que
faltaba no era un campo de `upm` sino la entrada (el marco del sub-micro).

**Veredicto:** **no faltan campos de batería en `upm`; el disparador no es la batería de `upm.data`.**
El injerto del 4.20 es correcto y completo en su ámbito (§2) y, aun así, la cámara sigue apagándose:
el 4.21 no lo arregla por esa vía. Lo que queda del lado de la energía es `g_ps+0x8`, que **no** es
estado congelado sino consecuencia del pack (§4: con el bloque de la cámara pasa a `2` solo), así que
tampoco es un campo «que falte». El apagado (factor 19, aviso de calentamiento) es el camino térmico:
`upm_calc_heat_alert_battery/_box` + `k_upm_apicb_heat_alert_self_get`, analizado en
`reports/emu-wbi-100/tema-03-termicos.md` (allí se ve que el 19 lo decide `upm` con la temperatura de
**caja**, no con la del pack).

Corolario práctico: el candidato correcto para el 4.21 es **llevar el bloque de frente del sub-micro**
(temperaturas incluidas) —lo que hace el parche del tema 01 y, en su parte de pack, el 12— porque
cierra de golpe batería, alimentación y temperatura de caja; inyectar solo palabras de `upm` no mueve
la aguja.

---

## 6. Modelo entregado: `scripts/emu/maquina/12-bateria-ib.patch`

### 6.1 Qué hace

`qemu-overlay/hw/arm/sony_a6000.c` y `qemu/hw/arm/sony_a6000.c` (el que compila; el primero es la copia
canónica del emulador):

1. tabla `a6k_pack_npfw50_blk[40]` con los bytes `0x38..0x5F` del marco de la cámara (§3.1),
2. `a6k_submicro_pack_npfw50()` los escribe en la plantilla del marco slot-A y **recalcula el CRC**,
3. se llama al cargar `data/submicro_frames.bin`, antes de los parches de tarjeta y teclas (que siguen
   mandando en sus bytes),
4. propiedad de máquina `pack-npfw50` (por defecto **on**; `-machine pack-npfw50=off` deja el bloque
   de fábrica para A/B).

`patch -p1 --dry-run` limpio contra el árbol actual (verificado, y en el test
`test_el_parche_aplica_limpio`), y el fichero parcheado **compila** con el comando de
`compile_commands.json` (`cc … -c qemu/hw/arm/sony_a6000.c` → rc 0, sin avisos).

### 6.2 Por qué es fiel

- **Nada inventado**: los 40 B son los que la cámara real entregó a su propio `av-cam` (marco con CRC
  válido de su WBI). Es *replay*, la misma política que ya usa ese fichero para el resto de marcos
  («contents are replayed as-is, never synthesised»).
- **El consumidor es el código de la cámara**: el mismo `av-cam.bin` + `upm.ko` decodifican; con la
  misma entrada, la misma salida. Las dos palabras que se pueden seguir (§3.2) lo demuestran.
- **No es más permisivo**: no toca `upm` ni ningún otro estado; si el pack fuera otro, se cambia la
  tabla con la captura del pack nuevo.

### 6.3 Solapamiento con el tema 01 (importante)

En la versión que leí a las 21:5x, `scripts/emu/maquina/11-submicro-vivo.patch` (tema 01) modelaba **el
mismo bloque 0x38..0x5F** (propiedad `submicro-front=camara|fabrica`, tabla `a6k_sm_front_camara` con
**los mismos 40 bytes**; `test_los_dos_parches_dicen_lo_mismo_sobre_el_pack` lo comprobaba). Su parche
iba más allá (rehacía la respuesta del marco, arreglaba el RTC) y ocupaba el mismo sitio de inserción.
**Mientras cerraba este informe su autor lo estaba reescribiendo y ya no trae esa tabla**, así que el
test se salta si no la encuentra (no se puede fijar contra un fichero que otro agente mueve).

Para el orquestador: si el 01 final **no** lleva el bloque de frente, el 12 es la única pieza que
entrega el pack de la cámara y hay que aplicarlo; si el 01 lo lleva, los dos insertan en el mismo punto
del `if (s->submicro)` y hay que quedarse con **uno** (el 12 solo añade la tabla y la propiedad
`pack-npfw50`; el 01 cubre además RTC y respuesta del marco). El 12 está escrito para poder aplicarse
solo.

### 6.4 MEDIDO en el emulador: el pack llega al núcleo como en la cámara (30-11-2026)

Un arranque de `arnes/bt420/e.nand` (el 4.20 instalado por USB en el arnés) **reanudando la WBI1**
(`LD3: Load Image WBI1 MODE#11`, 1007 secciones), 60 s, y lectura de la RAM del invitado por el
monitor de QEMU:

- `upm.data` localizada en PA `0x8D125940` (la ventana de 18 B de `.data+0x16C` aparece 4 veces en la
  RAM; sólo una es `upm`, y se identifica por `+0x348 ∈ {0x00010263, 0x0001027D}`). **Ojo:** un primer
  tanteo se quedó con la primera aparición (PA `0x82F1DAD4`, un falso positivo de otro módulo); por eso
  la sonda ahora exige la comprobación por contenido.
- `klog` del invitado: 109 líneas; el anillo de boottime (PA `0x834C0000`) sólo trae
  `29 E EV PIN_NOTIFY` — **ni rastro de `EV OFF add_off_factor`**, como ya decía el informe del arnés.
- `g_ps+0x8 = 1`, `+0x348 = 0x00010263`, `+0x370/+0x3BC = 0x6D`, `+0x130 = 1`: la cadena del pack está
  **viva** (el id ya no es el `0xFF02` sellado, es `0x021F`, sacado del marco de fábrica).

Después, los 40 B de la cámara `0x38..0x5F` escritos en el marco slot-A del sub-micro con
`qom-set /machine submicro-poke IDX=VAL` — la **misma** escritura que hace `a6k_submicro_pack_npfw50`
(byte + CRC recalculado) y que hace el modelo del tema 01:

| `.data` | antes (bloque de fábrica) | +10 s (bloque de la cámara) | cámara 4.11 |
|---|---|---|---|
| `+0x348` caja | `0x00010263` | **`0x0001027D`** | `0x0001027D` |
| `+0x370` temp. pack | `0x6D` | **`0x67`** | `0x67` |
| `+0x3BC` temp. pack (copia) | `0x6D` | **`0x67`** | `0x67` |
| `+0x668` alimentación | `1` (`PS_TYPE_ACV`) | **`2`** (`PS_TYPE_BATTERY`) | `2` |
| `+0x130` estado | `1` | **`3`** | `3` |
| `+0x0CC` id | `0x021F` | `0x0913` | `0x0713` |

**Conclusión medida:** el emulador entrega al núcleo las mismas medidas de pack y el mismo tipo de
alimentación que la cámara en **10 s**, sin reiniciar y sin tocar `upm`. El `id` (`+0x0CC`) no coincide
todavía (`0x0913` frente a `0x0713`): es el único campo del pack que sigue abierto (§8), y no entra en
la decisión de apagado (no lo usan ni `upm_calc_heat_alert_*` ni `upm_calc_battery_level*`).

Límite de esta medida: **no** se reconstruyó QEMU con el parche (el `build.ninja` de mi árbol apunta al
árbol compartido y no se debe escribir allí); se ejerció el mismo camino (40 B en
`s->submicro_frames` + CRC) por el monitor. La compilación del fichero parcheado sí está comprobada
(§6.1).

### 6.5 Lo que el modelo **no** hace

- No modela la *autenticación* del pack (`upm_seq_battery_authentication`, `0x151c`): se limita a
  entregar las medidas; el resultado lo calcula el código real a partir de ellas.
- No modela el *consumo*: el pack no se descarga (el marco se repite). Es una foto instantánea, igual
  que el marco de fábrica que sustituye.
- No toca `g_ps` ni las palabras `g_bf`.

---

## 7. Defecto encontrado en `scripts/wbi/injerta_bateria.py`

Su lista `CAMPOS` incluye **`0x2EC`**, que **no** es estado del pack: `.symtab` de `upm.ko` dice
`bkid_ldr_boot_mode` (1 B) y `front_all_data_state` en `0x2ED`; la palabra que cambia entre el 4.19 y la
cámara es `0xFFFFFF0C` → `0x0002FF0C`, con la diferencia en el `u16` de `+0x2EE` (palabra sin símbolo).
Inyectarla copia el **modo de arranque** de la cámara en la WBI del PC: no es batería y no está
justificado (`test_el_injerto_mete_una_palabra_que_no_es_bateria`). Arreglo propuesto (diff para el
orquestador, fichero que no es mío):

```diff
--- a/scripts/wbi/injerta_bateria.py
+++ b/scripts/wbi/injerta_bateria.py
@@
-CAMPOS = (0x088, 0x0CC, 0x0E0, 0x0FC, 0x130, 0x134, 0x138, 0x2EC, 0x348, 0x350, 0x370, 0x390, 0x3BC, 0x454)
+# `0x2EC` no es batería (`bkid_ldr_boot_mode`); sí lo es `0x668` (`g_ps+0x8`, tipo de alimentación).
+CAMPOS = (0x088, 0x0CC, 0x0E0, 0x0FC, 0x130, 0x134, 0x138, 0x348, 0x350, 0x370, 0x390, 0x3BC, 0x454, 0x668)
```

No lo aplico: `scripts/wbi/*.py` no es mío (brief, regla 3).

---

## 8. Abierto

| Cuestión | Estado | Cómo se cierra (sin cámara) |
|---|---|---|
| `g_bf+0x8` (0/3) y `g_bf+0x14` (`0x043F0001`/`0x04170001`) | ABIERTO | `k_upm_setup_boot_factor` (`0xc1d0`) + `bfkey2str`: escribir quién fija esos dos campos y con qué entrada (tecla/palanca/modo de arranque). Criterio: reproducir el par de valores sellando en el emulador con la misma secuencia (OFF→ON por palanca) que la cámara. |
| `.data+0x68C` (7/8) | ABIERTO | sin símbolo; entre `g_ps` y `proc_upm_bootmode`. Criterio: xref de las escrituras `str` con base `g_ps+…` y confirmar con una sonda en QEMU. |
| ¿El emulador entrega ya el bloque de la cámara? | **MEDIDO 30-11-2026** (§6.4) | — |
| `+0x0CC` (id del pack): `0x0913` con el bloque de la cámara frente a `0x0713` en la cámara | ABIERTO | qué más entra en el id (`upm_seq_battery_type` `0x10d0`, y el `batt_id`/`bkid` del registro). Criterio: leer el mensaje `0x28022A` que recibe `k_upm_apicb_battery_type` en el emulador y comparar sus 20 B con los de la cámara. No afecta al apagado: ni `upm_calc_heat_alert_*` ni `upm_calc_battery_level*` leen `+0x0CC`. |
| ¿`g_ps+0x8` vuelve a 2 en la cámara tras reanudar? | NO VERIFICADO (en cámara; en el emulador sí, §6.4) | en cámara, `klog` de `upm` con el volcado de depuración (`g_ps @ %p` + `type: %d(%s)`); mismo criterio que el emulador: 10 s después de reanudar. |

---

## 9. Límites

- No se ha ejecutado nada en la cámara ni se ha tocado el firmware de la cámara: todo sale de capturas
  ya volcadas y de `upm.ko`/`av-cam.bin` en disco.
- La lectura de `.data` de `upm` depende de localizar el módulo por una ventana única de 24 B sin
  reubicar; si un cambio futuro hiciera ambiguo el `find`, el test falla en vez de mentir.
- **No está verificado en QEMU** que el modelo haga llegar el bloque al invitado (razón: RAM). El
  argumento de fidelidad es el de §3.2/§6.2, no una medida.
- Los nombres «temperatura de caja / del pack», «autenticación» y «estado por celda» son INFERENCIA por
  el uso que el propio código hace de los campos (temas 03 y este); no hay documentación de Sony.

---

## 10. Evidencia reproducible

```bash
# .data de upm en las tres WBI, con nombres del .symtab de upm.ko (script de una vez)
python3 - <<'PY'   # audita_wbi.Ram + ZonaModulos, ver §2
PY

# tests del tema: 6 verdes + 2 saltados en ~53 s (el despliegue de las WBI es lo que tarda;
# los saltados son el que fija el modelo del tema 01 y el lento A6000_EMU_02=1)
.venv/bin/python -m pytest tests/test_emu_wbi_02_bateria_ib.py -q

# el parche aplica limpio sobre los dos ficheros que toca
patch -p1 --dry-run -i scripts/emu/maquina/12-bateria-ib.patch   # en $A6000_COMPLETO/a6000-qemu
```

Ficheros tocados: `reports/emu-wbi-100/tema-02-bateria-ib.md`,
`scripts/emu/maquina/12-bateria-ib.patch`, `tests/test_emu_wbi_02_bateria_ib.py`.
