# Tema 01 — Sub-micro: protocolo completo y modelo vivo

Estado: **parcial-cerrado**. Decodificadas y verificadas en bytes las dos tramas del enlace (slot A de 128 B y
slot B TLV), el mapa de mensajes de la tarea 48 y el cruce del bloque de frente con `upm.ko:.data`. El parche
`scripts/emu/maquina/11-submicro-vivo.patch` completa el protocolo que faltaba (acuse en el intercambio
siguiente, orden de parseo del slot B y estrictez), sin duplicar el modelo del pack ni los térmicos, que ya
tienen sus temas (12 y 13). Queda **sin medir en el emulador** el diff de `upm.data` y el arranque con el
acuse diferido: la máquina estuvo a ~1,5–2,5 GB disponibles con 20 agentes, `provision.sh` murió dos veces a
los ~2 min y el orquestador prohibió QEMU por debajo de 2500 MB (§7). Nada se ha probado en cámara.

Etiquetas: **MEDIDO** (ejecutado o leído en una captura real, con ruta), **VERIFICADO EN BYTES** (offset/fichero/hash),
**INFERENCIA** (deducido del código), **HIPÓTESIS** (a probar, con criterio de cierre).

---

## 1. Estado y reparto con otros temas

Decodificadas y verificadas en bytes las dos tramas (slot A de 128 B y slot B TLV) y la tabla de mensajes de
la tarea 48; el valor del bloque de frente ya lo modela el **tema 12** (`12-bateria-ib.patch`: copia los 40 B
de esta cámara en el template al arrancar) y los códigos térmicos el **tema 13** (`13-termicos.patch`:
`thermal-codes=`). Este tema **no los duplica**: aporta la decodificación, el cruce trama↔`upm.data` y un
parche mínimo que sólo añade lo que faltaba del protocolo:

| | Antes | Ahora (parche 11) |
|---|---|---|
| acuse del reloj (`rx[6]` bit1) y del modo de enlace (TLV 0x03) | en el **mismo** intercambio | **en el siguiente** (el micro carga sus 128 B antes de ver la trama de la CPU); `A6K_SUBMICRO_ACK=same` restaura lo anterior |
| slot B | parseaba `TX` **antes** de construir la respuesta | construye la respuesta con el estado anterior y **después** parsea `TX[0]==0x31`; TLV 0x0A con `len ≥ 2`; un TLV que no cabe en los 122 B declarados se ignora |
| log de apagado | una sola vez por arranque | una línea por petición |

`11-submicro-vivo.patch`: +65/−11 líneas en `hw/arm/sony_a6000.c`, aplica limpio sobre 28455f9+`01-loader3…`
**y también después de** `12-bateria-ib` y `13-termicos` (comprobado en el test), y compila
(`ninja libsystem_arm.a.p.hw_arm_sony_a6000.c.o`, sin avisos). No toca `a6k_submicro_slot_a` ni el bloque de
frente: los bytes de temperatura y batería siguen viniendo de los temas 12/13, nunca de este parche.

## 2. Transporte (recordatorio verificado)

**VERIFICADO EN BYTES** en `docs/reference/RE_SUBMICRO_LINK.md` §1.1–§3 y comprobado aquí en las dos tramas:

- Dos intercambios full-duplex de 128 B: **slot A** (mapa de registros de la tarea 48) y **slot B** (TLV del
  módulo de enlace); también uno de 256 B (cat 5 / cmd 4) que lleva los dos.
- Cabecera común: byte 0 = tipo (`0x20` slot A de estado, `0x40` respuesta de lectura de memoria, `0x30` slot B
  del micro, `0x31` slot B de la CPU), CRC-16/CCITT-FALSE sobre 0..125 en **126/127 en little-endian**.
- La CPU manda un slot A por *tick* de motor y el micro contesta; el micro da un pulso p0.12 cada ~50 ms
  (`a6k_submicro_tick`) para que la CPU haga el slot B. **No hay timeouts**: el micro da exactamente un pulso
  por paso, y el acuse no puede ir en el mismo transfer (el micro ya tiene sus 128 B cargados cuando llega la
  trama de la CPU). **INFERENCIA** directa de §1.2 paso 1 + la naturaleza full-duplex del SIO.

## 3. Slot A (128 B): mapa de campos

**MEDIDO / VERIFICADO EN BYTES**: dos tramas reales en la **misma** dirección física `0x8334417C` de la imagen
de RAM, extraídas con `scripts/wbi/snapram.py`:

- cámara: `analysis/camera-dumps/20261128-411-wbi1/part00..07.bin` (WBI 4.11 sellada por la propia cámara);
- fábrica: `data/submicro_frames.bin` del arnés (imagen warm-boot del actualizador 3.21; acuse de apagado y CRC
  regenerados por `tools/mkdata.py`).

```
        fábrica                                            cámara 4.11
+00: 20 00 00 00 c3 00 02 0e 01 03 04 0c 02 14 11 11   20 00 00 00 d5 00 01 00 00 00 00 00 00 14 11 11
+10: 11 14 1f 00 07 27 20 00 00 00 00 00 01 02 00 00   11 14 1f 00 07 27 20 00 00 00 00 00 01 02 00 00
+20: 00 …                                             00 …
+30: 00 00 00 00 00 00 00 00 60 00 63 02 40 64 6d 00   00 00 00 00 00 00 00 00 50 00 7d 02 4c 64 67 00
+40: 80 00 00 00 3f 88 27 04 27 04 03 00 40 44 6d a9   80 00 00 00 49 88 84 03 a0 04 83 00 40 44 67 c2
+50: b3 be 0e 00 00 00 00 e2 04 08 37 b4 c8 1f ff 18   d4 e6 0f 00 00 61 01 a2 04 08 67 c8 c8 20 21 00
+60: 00 … 7e: 0b f3 (CRC)                              00 … 7e: e9 8b (CRC)
```

| off | largo | campo | quién lo pone | evidencia |
|---|---|---|---|---|
| 0x00 | 1 | tipo `0x20` = estado del micro (`0x40` = respuesta de memoria) | micro | VERIFICADO EN BYTES (ambas tramas) |
| 0x02 | 1 | conmutadores de las ranuras: bit4 ranura 0, bit5 ranura 1, bit0/bit1 segundo flag | micro | INFERENCIA (av-cam 439161D4/439162A8, ya modelado) |
| 0x04 | 2 | palabra de estado del micro, **opaca** (0x00c3 fábrica / 0x00d5 cámara) | micro | VERIFICADO EN BYTES (difiere por arranque; no decodificada) |
| 0x06 | 1 | estado de reloj: **bit0 = reloj válido**, **bit1 = acuse de escritura** | micro | VERIFICADO EN BYTES (cámara 0x01 en reposo; fábrica 0x02 = acuse pendiente) |
| 0x07 | 6 | `yy mon dd hh mm ss` binario UTC, año = 2000+yy | micro | VERIFICADO EN BYTES (fábrica 0e 01 03 04 0c 02 = 2014-01-03 04:12:02); consumidor `udate` 0x90013D |
| 0x0d | 15 | opaco, idéntico en las dos tramas (`14 11 11 11 14 1f 00 07 27 20 00 00 00 00 00`) | micro | VERIFICADO EN BYTES |
| 0x1c | 2 | CAkey1: bit0 palanca de encendido, bit1 PLAY, bit2 MENU | micro | INFERENCIA (av-cam 43AC73AE → input.ko), ya modelado |
| 0x1e | 0x1a | ceros en las dos tramas | – | VERIFICADO EN BYTES |
| **0x38** | 2 | u16 opaco (0x0060 fábrica / 0x0050 cámara) | micro | VERIFICADO EN BYTES |
| **0x3a** | 2 | **temperatura de caja** cruda, 1/16 °C (0x027d = 39,8 °C; 0x0263 = 38,2 °C) | micro | **VERIFICADO EN BYTES**: el mismo valor aparece en `upm.ko:.data` (§5) |
| **0x3c** | 1 | opaco (0x40 fábrica / 0x4c cámara) | micro | VERIFICADO EN BYTES |
| 0x3d | 1 | 0x64 en las dos | micro | VERIFICADO EN BYTES |
| **0x3e** | 1 | **temperatura de batería** cruda (0x6d fábrica / 0x67 cámara) | micro | **VERIFICADO EN BYTES** (§5) |
| 0x3f | 1 | 0x00 | micro | VERIFICADO EN BYTES |
| 0x40 | 0x20 | resto del bloque de frente (estado/voltaje de batería, copias de temperatura en 0x4e y 0x58) — **opaco** | micro | VERIFICADO EN BYTES (bytes), semántica no decodificada |
| 0x60 | 0x1e | ceros en las dos | – | VERIFICADO EN BYTES |
| 0x7e | 2 | CRC-16/CCITT-FALSE LE | micro | VERIFICADO EN BYTES |

**Por qué 0x40..0x5f queda opaco**: los ~20 parsers de campo de la tarea 48 leen el paquete por una
**interfaz con vtable** (p. ej. `FUN_439149b8` → getter `*(*param_2 + 0xc)`, `FUN_43ac5db2` → `*(*param_2+0x70)`),
así que la dirección de decompilación no muestra `[rx + 0xNN]`. Consultas REA hechas en la sesión viva
(`analysis/rea-independent/bin/q.py` sobre `out/av-cam.sock`): `resolve_containing_procedure` de
`0x439149f8/0x43ac5db0/0x43912258/0x439161d4/0x43911114` → `FUN_439149b8`, `FUN_43ac5db2`,
`FUN_439121dc`, `FUN_43916168`, `FUN_439110f4`; ninguna expone el offset. Por eso el modelo **no inventa**:
reproduce esos bytes del template y sólo sintetiza los campos con evidencia.

## 4. Slot B (TLV): mapa de mensajes

**VERIFICADO EN BYTES** (las dos tramas) + **MEDIDO** en `RE_SUBMICRO_LINK.md` §3.1:

| off | campo |
|---|---|
| 0 | tipo: `0x30` micro→CPU (comprobado por el enlace), `0x31` CPU→micro |
| 1 | 0 |
| 2 | u8: bytes de TLV que siguen (0x68 en las dos tramas) |
| 3 | 0 |
| 4.. | TLVs `{id, len, 0, 0, data[len]}`, el siguiente en `+len+4` |
| 0x7e | CRC-16/CCITT-FALSE LE |

TLVs observados (idénticos en ids y longitudes en fábrica y cámara):

| id | largo | fábrica | cámara | consumidor / significado |
|---|---|---|---|---|
| 0x00 | 4 | `01 00 00 30` | idéntico | versión del protocolo = 100 (log 0x110 "Last Vcom Ver") |
| 0x01 | 4 | `00 01 00 00` | `00 00 00 00` | `data[?]` va a av-cam `4369D768`; **difiere entre las dos instantáneas** |
| 0x02 | 4 | ceros | ceros | – |
| 0x03 | 4 | `00 00 00 02` | `00 40 00 02` | acuses: `data[1]` bit0 = modo 0x0D09, bit6 = modo 0x0D20 (apagado frío) y `SaveUsr`; `data[3]` bit0 = alimentación de lente (4369B88C) |
| 0x0A | 32 | ceros + `ff`×8 en `data[8..15]` | idéntico | peticiones de la CPU (lente/modo) |
| 0x0B | 16 | `02 40 02 00 c0 00 00 00 38 15 00 00 …` | idéntico | estado del enlace (no decodificado) |
| 0x0C | 4 | ceros | ceros | – |
| 0x10 | 4 | ceros | ceros | – |

Ids que la CPU puede mandar (`RE_SUBMICRO_LINK` §3.1 TX): 12, 0, 1, 3, 5, 6, 7, 8, A, C, E, 11, 13, 14. El modelo
sólo interpreta **0x0A** (bits 0/1/6) y sólo **acusa** en 0x03; un TLV desconocido o que se salga de los 122 B
declarados se ignora (nunca se responde "de más").

## 5. Mensajes de la tarea 48 y su llegada a `upm.ko:.data`

Tabla de mensajes (ids de **log** de la tarea 48, no del transporte; `RE_SUBMICRO_LINK` §3.2 y REA):

| id log | nombre | dirección | campo del slot A / TLV | quién responde | cadencia |
|---|---|---|---|---|---|
| 0x82 | `BootClock_Snd` | micro→cámara | slot A +0x06..+0x0c (10 B de reloj → `udate` 0x90013D) | micro | en cada slot A (tick) |
| 0x83 | `ClockReq_Rcv` | cámara→micro | slot A TX +0x04..+0x0a (`{2,yy,mon,dd,hh,mm,ss}`) | CPU pide; micro acusa en `rx[6]` bit1 + eco | bajo petición, se reintenta por intercambio |
| 0x84 | `MediaState_Snd` | micro→cámara | slot A +0x02 | micro | por tick |
| 0x85 | `HDMIState_Snd` | micro→cámara | slot A (bloque opaco) | micro | por tick |
| 0x86/0x87/0x91 | `TCUBState_Snd1/2/3` | micro→cámara | slot A +0x3a.. (familia de temperaturas) | micro | por tick |
| 0x88 | `ACV_BATT_Snd` | micro→cámara | bloque de frente | micro | por tick |
| 0x89 | `BATT_AUTH_Snd` | micro→cámara | **no decodificado** (autenticación opaca) | micro | – |
| 0x8a–0x8c | `BATT_STATE1..3` | micro→cámara | bloque de frente | micro | por tick |
| 0x8d/0x8e | `BATT_TYPE1/2` | micro→cámara | **no aparece en las tramas** (§5.2) | micro | – |
| 0x8f/0x90 | `VID_CH1/CH6_SETTING` | micro→cámara | bloque opaco | micro | por tick |
| 0x93 | `Box_Temperature_Snd` | micro→cámara | **slot A +0x3a** (u16) | micro | por tick |
| 0x100/0x101/0x104/0x108 | `ExtEvf/Indicator/SubLcd/Wifi _Rcv` | cámara→micro | bloque opaco | CPU pide | bajo petición |
| 0x105/0x106/0x109 | `Vgrip/ExtEvf/Wifi _Snd` | micro→cámara | bloque opaco | micro | por tick |
| – | datos de apagado | cámara→micro | slot A TX +0x13 (bit0 válido), +0x14 factor, +0x15 siguiente arranque (0x20 reinicia / otro apaga), +0x1b bit0 caliente, +0x1c..+0x1d tipo de reinicio, +0x1e factor, +0x1f..+0x21 máscaras de despertar | micro actúa al bajar p0.10 | en el apagado |

### 5.1 Cruce trama ↔ `upm.ko:.data` (VERIFICADO EN BYTES)

`.data` de `upm.ko` (0x8c8 B, símbolos del propio módulo): `g_upm`@0x00(0x50), `g_upm_batt_level`@0x50(0x10c),
`backup_battery_data`@0x15c(0x190), `bkid_ldr_boot_mode`@0x2ec, `front_all_data_state`@0x2ed,
`g_upm_front`@0x2f4(0x60), `frt_batt_data_box`@0x354(0x24c), `g_bf`@0x5e8, `g_ps`@0x660, `proc_upm_bootmode`@0x834,
`udif_upm`@0x848.

| `.data` | símbolo | fábrica (PC) | cámara 4.11 | campo del slot A |
|---|---|---|---|---|
| +0x348 | `g_upm_front`+0x54 | `00010263` | `0001027d` | **+0x3a** (u16 = 0x0263 / 0x027d) |
| +0x390 | `frt_batt_data_box`+0x3c | `00010263` | `0001027d` | **+0x3a** (copia) |
| +0x454 | `frt_batt_data_box`+0x100 | `00010263` | `0001027d` | **+0x3a** (copia) |
| +0x370 | `frt_batt_data_box`+0x1c | `0000006d` | `00000067` | **+0x3e** (u8 = 0x6d / 0x67) |
| +0x3bc | `frt_batt_data_box`+0x68 | `0000006d` | `00000067` | **+0x3e** (copia) |
| +0x350 | `g_upm_front`+0x5c | `4` | `5` | bloque opaco (no atribuido) |

El "PC" es la WBI 4.19/4.20 sellada en el PC; el "cámara" la WBI 4.11 sellada por la cámara
(`analysis/camera-dumps/20261130-419-reflash/analisis/upm_data_pc_vs_camara.py`, 43 palabras distintas).
El valor viaja **tal cual**: `0x0001` (estado "válido") + la lectura cruda, sin conversión en la tarea 48.

### 5.2 Lo que **no** viene del sub-micro: id y tipo de batería

**VERIFICADO EN BYTES**: `0x0713` (id del pack, `g_upm_batt_level`+0x7c/+0xac) **no aparece** en ninguna de las
dos tramas de 256 B, y el tipo (`0x09` fábrica / `0x07` cámara, byte +0xe3 de esa estructura) no está en el
bloque de frente (el `0x07` de `+0x14` es igual en las dos tramas, así que no lo distingue).
**INFERENCIA**: llegan por el camino de autenticación de batería (`BATT_AUTH_Snd` 0x89, "opaque, not analysed"
en la RE) o por la EEPROM del pack, no por el slot A; por tanto un modelo vivo del micro **no puede**
fijarlos. Consecuencia práctica: `scripts/wbi/injerta_bateria.py` sigue siendo necesario para esas 14 palabras
y **no** debe retirarse. El parche 11 no las toca.

## 6. El modelo (parche `scripts/emu/maquina/11-submicro-vivo.patch`)

Tres piezas, todas en `hw/arm/sony_a6000.c` y ninguna en el bloque de frente ni en `a6k_submicro_slot_a`
(que son de los temas 12 y 13):

1. **`a6k_ack_next()`** (env `A6K_SUBMICRO_ACK=same|next`, por defecto `next`): el acuse de una petición sale
   en el intercambio **siguiente**. El micro carga sus 128 B antes de que llegue la trama de la CPU
   (`RE_SUBMICRO_LINK.md` 1.2 paso 1), así que un transfer full-duplex no puede contestarse a sí mismo; la
   CPU lo tolera por construcción: reintenta la escritura de reloj en cada intercambio y la suelta con el
   primer `rx[6]` con bit 1 (`43914E28`), y re-verifica el TLV 0x03 en cada trama (`4369B88C`).
2. **`a6k_rtc_tx()`**: arma el acuse (`rtc_ack_arm`) en vez de emitirlo; `rtc_ack` sigue siendo el que
   consume `a6k_submicro_slot_a`, así que la respuesta sale del estado anterior sin tocar esa función.
3. **`a6k_submicro_slot_b()`**: primero construye la respuesta (template + acuses de lente/modo), después
   parsea la petición; sólo `tx[0] == 0x31`, TLV 0x0A con `len ≥ 2`, y recuenta `poff_ack_logged` por
   petición.

Fidelidad y límites:
- **No sintetiza bytes**: todo lo que no está decodificado se reenvía del template. Este parche no escribe
  temperaturas ni identidad de batería (eso es de los temas 12/13, con bytes reales de la cámara).
- **No es más permisivo**: un `TX` de otro tipo no se parsea; un TLV que se sale de los 122 B declarados se
  ignora; una escritura de reloj con campos fuera de rango ya se rechazaba (`LOG_GUEST_ERROR`).
- Riesgo abierto: el retardo de acuse **no está medido** en el emulador (§7). Es un cambio de una línea de
  comportamiento con vuelta atrás por entorno.

## 7. `upm.data`: diff antes/después y qué falta medir

Cruce trama ↔ `.data` (VERIFICADO EN BYTES, §5.1). **El que cambia esos bytes es el tema 12**: copia el bloque
de frente de esta cámara en el template (`a6k_submicro_pack_npfw50`), así que con su parche el emulador
aprenderá del micro lo mismo que la cámara:

| `.data` | antes (imagen de fábrica ⇒ PC) | después (cámara) |
|---|---|---|
| +0x348 | `00010263` | `0001027d` |
| +0x390 | `00010263` | `0001027d` |
| +0x454 | `00010263` | `0001027d` |
| +0x370 | `0000006d` | `00000067` |
| +0x3bc | `0000006d` | `00000067` |
| +0x88 / +0x2ec / +0xcc / +0xe0 / +0xfc / +0x130..0x138 / +0x350 / +0x5f0 / +0x5fc / +0x668 / +0x68c | no cambian por estos parches | §5.2 (autenticación de pack) + punteros/heap |

Este tema **no mide en QEMU**: la máquina estuvo a ~1,5–2,5 GB disponibles con 20 agentes, `provision.sh` murió
dos veces a los ~2 min y el orquestador prohibió arrancar QEMU por debajo de 2500 MB. Receta exacta para
cerrar, sin cámara y sin riesgo:

```bash
export A6000_COMPLETO=$HOME/.cache/a6000-emu/ag01
python3 scripts/emu/completa.py montar                  # aplica 11 (+12,13 si están) y compila
python3 scripts/emu/completa.py arrancar NAND CARPETA --segundos 180
# con la VM viva: pmemsave 0x80000000 0x10000000 ddr.bin (Sesion.memoria), luego
#   scripts/wbi/audita_wbi.py: tasks(b"im.elf") -> MM_PGD -> ZonaModulos -> lista_modulos -> "upm"
#   .data = core + 0x14940, 0x8c8 B  (igual que análisis upm_data_pc_vs_camara.py)
```

Criterios de cierre: (a) las cinco palabras de la tabla con el valor de la cámara; (b) `audita_wbi.py` del
4.20 sin diferencias nuevas en `upm`; (c) con `A6K_SUBMICRO_ACK=next` el arranque llega a `APP_ON` y sella la
WBI igual que con `same` (si no, la hipótesis del acuse diferido es falsa y se queda `same` por defecto).
Si (a) falla con el tema 12 aplicado, la atribución del §5.1 es incorrecta: localizarlo con
`-M submicro-poke` (ya existe) + volcado de `upm.ko:.data` en caliente.

## 8. Cambios fuera de mi ámbito (diff propuesto, no aplicado)

Ninguno. `scripts/emu/completa.py`, `scripts/wbi/*` y `montar.sh` no necesitan cambios: el parche nuevo se
aplica solo por el bucle `for p in scripts/emu/maquina/*.patch` de `montar.sh`. Sugerencia al orquestador
(no es diff): pasar `-M submicro-front=fabrica` en las pruebas de regresión del 4.19/4.20 antiguas si se
quiere reproducir su WBI exacta.

## 9. Evidencia ejecutada

```
.venv/bin/python -m pytest tests/test_emu_wbi_01_submicro_vivo.py -q   -> 12 passed in 47,19s
.venv/bin/python -m pytest tests/test_emu_wbi_07_loader3.py \
    tests/test_emu_wbi_19_estrictez.py tests/test_emu_wbi_14_nand.py -q -> 26 passed, 2 skipped
python3 scripts/audit/check_order.py                                   -> ORDEN: todo cumple
.venv/bin/python -m pytest tests/test_order.py -q                       -> 2 passed
.venv/bin/ruff check tests/test_emu_wbi_01_submicro_vivo.py             -> All checks passed
.venv/bin/mypy tests/test_emu_wbi_01_submicro_vivo.py                   -> Success: no issues found
ninja libsystem_arm.a.p.hw_arm_sony_a6000.c.o ($A6000_COMPLETO/…)      -> compila sin avisos
patch -p1 --dry-run < scripts/emu/maquina/11-submicro-vivo.patch        -> checking file hw/arm/sony_a6000.c
   (también tras aplicar 12-bateria-ib y tras 13-termicos)
```

Lo que el test fija, además del parche: las tramas reales de la cámara (tipo, CRC, reloj, teclas, bloque de
frente y TLVs), que `0x0713`/`0x07` **no** están en las tramas, y los desplazamientos de `upm.ko:.data`
(`g_upm_front`@0x2f4+0x54 = 0x348, `frt_batt_data_box`@0x354 + 0x1c/0x3c/0x68/0x100).

## 10. Pendiente nuevo (para el orquestador, no lo añado a PENDIENTES.md)

**EMU-WBI-100-T01-MEDIR** — medir en el emulador el diff de `upm.data` del §7 y el arranque con
`submicro-ack=next`. Origen: este informe. Criterio de cierre: la tabla del §7 con los valores de la cámara y
`audita_wbi.py` sin diferencias nuevas. Bloqueado hoy por RAM (< 2500 MB con 20 agentes).
