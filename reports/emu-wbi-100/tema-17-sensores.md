# Tema 17 — Periféricos de entrada y sensores (acelerómetro, magnetómetro, HDMI/CEC, objetivo, tarjeta, Wi-Fi/NFC, teclas y palanca)

- **Fecha:** 30-11-2026
- **Estado:** PARCIAL — inventario cerrado y un hueco modelado (CEC); el resto queda
  documentado con criterio de cierre. El test de reanudación está escrito y **no se ha
  arrancado** en esta sesión (presión de RAM con 20 agentes: no se permite QEMU nuevo).
- **Ámbito:** qué periférico puede **generar un factor de apagado o una caution** al
  reanudar, y cómo lo ve el emulador `scripts/emu/` (a6k-emulator `28455f9` +
  `scripts/emu/maquina/*.patch`). No es mío: `upm` (tema 5), térmicos y batería (2, 3),
  tabla completa de factores (4), boottime (8), sub-micro (1, 16).
- **Fuentes (solo lectura, PC):**
  - `analysis/camera-extract/usr/lib/libObj.so` — sha256 `8e8a937aed23c278…`
  - `analysis/camera-extract/android/framework/com.sony.scalar.sysutil.didep.Caution.odex` — `215bb55ef3a45482…`
  - `analysis/camera-extract/usr/kmod/upm.ko` — `6072d9e516bfb4c9…`
  - `analysis/camera-extract/usr/kmod/cec.ko` — `80c8b43917417a75…`
  - `analysis/camera-dumps/20261130-419-reflash/lectura/0001-203730/bt.txt` (boottime del
    caso CAM-418) · `reports/evidence/film-pb1-sector31-camara-20261126/A-frio/modules.txt`
  - a6k-emulator `28455f9`: `qemu/hw/arm/sony_a6000.c`, `qemu/hw/misc/cxd90014_cec.c`,
    `docs/reference/RE_HDMI.md`, `RE_LENS_EMOUNT.md`, `RE_NFC.md`, `RE_SD_MEDIA_SERVICE.md`

## 1. Resumen (lo que se ha averiguado)

1. **VERIFICADO EN BYTES.** `libObj.so` lleva la tabla de nombres de los factores de
   apagado: **36 entradas** `{seq, nombre, code}`, dos copias idénticas (salvo el último
   `code`), en `.data.rel.ro` **0xfcc1a4** y **0xfcc354**. Nombres: `OFF_BY_UNKNOWN`,
   `NOTHING`, `BATT_THERMAL`, `BATT_INVALID`, `AC_INVALID`, `IM_THERMAL`, `BOX_THERMAL`,
   `SALVAGE`, `MECH_ERR`, `FACTORY`, `BATT_END`, `BATT_END_FAKE`, `LENS_ERR`,
   `SETTING_RESET`, `KEY`, `LANC`, `UPDATE`, `APO1`, `APO2`, `CEC_STB`, `MEDIA_THERMAL`,
   `SYSTEM_ERR`, `BATT_DEAD`, `BATT_OVERCURRENT`, `5060_CHANGE`, `CHARGE_MOTOR_THERMAL`,
   `USBJ_POWER_TACT`, `USBJ_POWER_SLIDE`, `USBJ_PLAY`, `USBJ`, `PCAPP_VIA_JET`,
   `PCAPP_VIA_WIFI`, `PCAPP_VIA_USB`, `BIS`, `UM`, `DVMODE_CHANGE`.
   **Ninguno** menciona acelerómetro, magnetómetro, brújula, NFC ni HDMI: sólo el
   **standby de CEC** (`OFF_BY_CEC_STB`).
2. **VERIFICADO EN BYTES.** El mismo `.so` lleva la tabla de **teclas** (24 entradas,
   **0xfcc084**, copia gemela) con `KEY_DEFAULT`, `KEY_PLAY`, `KEY_POWER`,
   **`KEY_POWER_SLIDE`** (la palanca), `KEY_COVER_OPEN`, `KEY_LANC`, `KEY_EVF`,
   `KEY_PANEL_OPEN`, `KEY_USB_CONNECT`, `KEY_KSSR_ON`, `KEY_*_APO`, `KEY_EXEC`,
   `KEY_POWER_UM`, …
3. **VERIFICADO EN BYTES.** `Caution.odex` (`com.sony.scalar.sysutil.didep.Caution`)
   tiene los ids de **caution** de los periféricos: `FACTOR_ID_OFF_BY_LENS_ERR` 0x65,
   `MECH_ERR` 0x64, `MED_TEMP_HIGH` 0x62, y los avisos de tarjeta
   `NOT_INSERT_MEMCARD1/2` 0x1a/0x1b, `MEDIA_ERR_MEMCARD1/2` 0x21/0x22,
   `FORMAT_ERR_MEMCARD1` 0x27, `READ_ONLY_…` 0x3f, `LOCKED_…` 0x45, `AVCHD_FULL_…` 0x50.
   **No hay** ninguna caution de acelerómetro, magnetómetro, brújula ni NFC.
4. **VERIFICADO EN BYTES.** `cec.ko` tiene el camino completo de *standby* de la TV:
   `cec_core_rx_Standby`, `cec_core_analyze_Standby`, `cec_core_cmd_Standby`,
   `cec_core_tx_Standby`, `cec_core_status_entry_power_off`,
   `cec_core_vector_table_to_power_off`, `cec_core_is_connected`. Y en `viewUnified2.so`
   está la acción `[ViewRootPowerSw] ActionRequestCECPowerOff Entered`.
5. **MEDIDO (captura de la cámara).** La reanudación del 4.19 que se apaga
   (`bt.txt`) registra los periféricos en el boottime (`008E B/E accel`, `mag`,
   `compass_rsrc1.0`, `nfc_rsrc`, `hdmi`, `ms_drv`, `mmc_drv`) y **suspendiéndolos**
   (`Is 0a2_compass_sus`, `Is 181_infra_nfc_sus`, `Is 07a_infra_input_sus`), y saca los
   dos factores del caso: `add_off_factor: 0x13` (línea 229) justo tras
   `IM_RES_CMP -> ACT_ALL` y `add_off_factor: 0x1d` (línea 334) con
   `setting SUS_ERROR` (línea 335).
6. **El emulador NO puede generar hoy ninguno de esos dos factores** por vía de
   periférico: no hay bus I2C (acelerómetro/magnetómetro/brújula no existen), el modelo
   CEC no pide standby y la tarjeta/objetivo sólo dan presencia. Ver §4.

## 2. Nombres y números: lo que está claro y lo que no

**Tabla byte-verificada (columna `code` de `libObj.so`)** — `test_tabla_factores_libobj`
la vuelve a leer de los bytes en cada `pytest`:

| nombre | seq | code | nombre | seq | code |
|---|---|---|---|---|---|
| `OFF_BY_UNKNOWN` | 0 | 0x06 | `OFF_BY_KEY` | 14 | **0x0b** |
| `OFF_BY_NOTHING` | 1 | 0x0f | `OFF_BY_LANC` | 15 | 0x0d |
| `OFF_BY_BATT_THERMAL` | 2 | 0x10 | `OFF_BY_UPDATE` | 16 | **0x08** |
| `OFF_BY_BATT_INVALID` | 3 | 0x11 | `OFF_BY_APO1` | 17 | **0x09** |
| `OFF_BY_AC_INVALID` | 4 | 0x12 | `OFF_BY_APO2` | 18 | 0x0a |
| `OFF_BY_IM_THERMAL` | 5 | 0x13 | `OFF_BY_CEC_STB` | 19 | **0x1d** |
| `OFF_BY_BOX_THERMAL` | 6 | 0x14 | `OFF_BY_MEDIA_THERMAL` | 20 | 0x1e |
| `OFF_BY_SALVAGE` | 7 | 0x15 | `OFF_BY_SYSTEM_ERR` | 21 | 0x1f |
| `OFF_BY_MECH_ERR` | 8 | **0x16** | `OFF_BY_BATT_DEAD` | 22 | 0x20 |
| `OFF_BY_FACTORY` | 9 | 0x17 | `OFF_BY_BATT_OVERCURRENT` | 23 | 0x21 |
| `OFF_BY_BATT_END` | 10 | 0x18 | `OFF_BY_5060_CHANGE` | 24 | 0x22 |
| `OFF_BY_BATT_END_FAKE` | 11 | 0x19 | `OFF_BY_CHARGE_MOTOR_THERMAL` | 25 | 0x1a |
| `OFF_BY_LENS_ERR` | 12 | **0x0c** | `OFF_BY_USBJ_POWER_TACT/SLIDE` | 26/27 | 0x1b/0x1c |
| `OFF_BY_SETTING_RESET` | 13 | 0x07 | `OFF_BY_USBJ_PLAY`…`PCAPP_VIA_USB` | 28-32 | 0x23-0x27 |
| | | | `OFF_BY_BIS` | 33 | **0x28** |
| | | | `OFF_BY_UM` | 34 | 0x29 |
| | | | `OFF_BY_DVMODE_CHANGE` | 35 | 0x05 (0 en la 2.ª copia) |

**Contradicción abierta (la dejo escrita, no la resuelvo):** el número que imprime
`upm` no cuadra con esa columna. En `upm.ko` (bytes, comprobado en el test):

- `k_upm_off_factor_handler_active` @0xefb4 hace `cmp r3, #0x27` → el id **0x27** (39) es
  el que se trata aparte y el proyecto lo documenta como `OFF_BY_BIS`
  (`docs`/`docs/reference/RE_REBOOT.md` §B.4-B.7), mientras la tabla dice `BIS = 0x28`;
- `is_APO_off_factor` @0xf3e0 es `sub r0,r0,#8 ; cmp r0,#1` → APO = **{8, 9}**, pero la
  tabla dice `UPDATE = 0x08` y `APO1 = 0x09`;
- `RE_REBOOT.md` da `KEY = 7`, `SWITCH_MODE = 13` (`OFF_BY_UPDATE`) y `palan­ca = 7`; la
  tabla dice `KEY = 0x0b`, `UPDATE = 0x08`. El propio doc cita como origen el volcado de
  IDA `re/ida/libObj.so.c` (~1213060), **que no está en el repo**.

Consecuencia práctica: **el `0x13` y el `0x1d` del caso CAM-418 no se pueden poner por
nombre con la evidencia que hay en el repo**. Candidatos según el espacio que se elija:
`0x1d` = **`OFF_BY_CEC_STB`** (columna `code`) o `USBJ` (columna `seq`); `0x13` =
`IM_THERMAL` (columna `code`) o `CEC_STB` (columna `seq`). Cierre: leer el enum en
`re/ida/libObj.so.c` (30 s) **o** medir en cámara un apagado provocado por un periférico
conocido (p. ej. quitar el objetivo con la cámara encendida) y leer el `add_off_factor`.

## 3. Tabla: periférico → mensaje/registro → factor/caution → estado en el emulador

Leyenda de etiquetas: **V** = VERIFICADO EN BYTES (fichero/offset), **M** = MEDIDO
(captura real o emulador, con ruta), **I** = INFERENCIA, **H** = HIPÓTESIS.

| Periférico | Mensaje / registro que lo lleva | Factor / caution posible | Estado en el emulador |
|---|---|---|---|
| **Teclas frontales** (MENU 0x1AB, PLAY 0x1F7) | micro, ranura A bytes 28/29 = «CAkey1» (av-cam 43AC73AE) → `input.ko` | `OFF_BY_KEY` (V: code 0x0b / seq 14); `KEY_MENU_APO`/`KEY_PLAY_APO` en la tabla de teclas (V) | **Modelado**: `a6k_submicro_front_key()` (sony_a6000.c:544, 1539, 1562) y mapa de teclado de host (`a6k_key_event`, 1451; `-M …`/`sendkey`) |
| **Palanca ON/OFF** | micro ranura A bit0 (`A6K_LEVER_BIT`), `input.ko` keycode 0x0002 con la palanca en OFF | `OFF_BY_KEY` (doc: factor 7, apagado tibio con máscara de despertar 81 81 81) | **Modelado**: `a6k_power_lever()` (1415) alterna y arranca/apaga; el factor viaja en el «off data» del micro (tema 16) |
| **Dial de modo / rueda / dial superior** | ADC unidades 0/1 (escaleras de resistencias), `cxd90014-jog` | ninguno (sólo cambia de modo) | **Modelado**: `a6k_apply_mode_dial()` (1355), `cxd90014-jog` |
| **Objetivo (E-mount)** | UART1/slot B, detección P0.9 (activo-bajo), bloques del protocolo (RE_LENS_EMOUNT §2-3) | `OFF_BY_LENS_ERR` (V 0x0c / seq 12 → caution `FACTOR_ID_OFF_BY_LENS_ERR` 0x65) y `OFF_BY_MECH_ERR` (V 0x16 / seq 8 → caution 0x64); `libObj` tiene el inhibidor `[CAMUSER]: m_LensErrInh:%d` (V) | **Parcial**: `-M lens=none|ekit` (2401 `lens-attached`, dispositivo `a6k-lens`), pero **no** los estados de error de la tabla de `RE_LENS_EMOUNT` §2.2 (241 «LENS FIRMERR», 253 «timeout», 255 «gave up»): con `ekit` el objetivo siempre contesta → **LENS_ERR/MECH_ERR no son alcanzables**. H |
| **Tarjeta SD** | SDHCI (F_SDH30) 0xF0300000 GIC 218; presencia además en `sysctl` 0xF2915000 +0x10 (`0x0C010000` con tarjeta / `0x0D010000` sin ella) y en el micro ranura A byte 2 bit4 | Ningún factor de apagado; **cautions**: `NOT_INSERT_MEMCARD1` 0x1a, `MEDIA_ERR_…` 0x21, `FORMAT_ERR_…` 0x27 (V). Factor sólo por calor del medio: `OFF_BY_MEDIA_THERMAL` (V 0x1e / seq 20) y caution `OFF_BY_MED_TEMP_HIGH` 0x62 (V) | **Modelado**: `-drive if=sd` → `sd-card` + `a6k_submicro_card_inserted()` (527) + `sd-present` (2386). Sin `-drive` = sin tarjeta, como la cámara. **No** modela temperatura de tarjeta (nadie la mide) |
| **MS (Memory Stick)** | `ms_drv.ko` + `mcmn_drv.ko` (V: módulos vivos, `modules.txt`) | mismos avisos `MEMCARD2` de la tabla de cautions (V 0x1b/0x22/…) | **No modelado y no hace falta**: la A6000 no tiene ranura MS (la del emulador es SD sola; `ms_drv` es común a la familia). Cierre: si algún día se emula otra cámara con MS |
| **HDMI** | `hdmi.ko` sobre el núcleo TX 0xF2A24000 (sondeado, sin IRQ); HPD | Ninguno propio (el HDMI no apaga) | **Modelado**: `-M hdmi=on|off` (+ `hdmi-edid`), `cxd90014-hdmi` (2839) con `hpd`; por defecto **sin cable**, como la cámara |
| **HDMI-CEC** | `cec.ko` sobre 0xF3C10000, registros +0x000 TX, +0x054 RX, +0x094 cuenta RX, +0x0A0 LA propia, +0x180 estado (RE_HDMI §1.6) | **`OFF_BY_CEC_STB`** (V: code **0x1d**, seq 19) cuando la TV manda *Standby* (0x0F): `cec_core_rx_Standby`/`…to_power_off` (V) y `[ViewRootPowerSw] ActionRequestCECPowerOff` en la UI (V) | **Parcial → parche 117**: el modelo `cxd90014-cec` (2849) tiene TV virtual y contesta a `GivePhysicalAddress`/`GiveDevicePowerStatus`/…, pero **nunca envía Standby** → el camino de apagado por CEC no era reproducible. Con `117-cec-standby.patch`: `-M cec-standby=on` (y `qom-set /machine cec-standby on` en caliente) |
| **Wi-Fi** | `ath6kl_sdio.ko` sobre SDIO (`ar6003-sdio`, sony_a6000.c:2212) | `OFF_BY_PCAPP_VIA_WIFI` (V 0x26 / seq 31) = apagado pedido por la app del PC por Wi-Fi | **Modelado** en lo esencial (tarjeta SDIO; sin firmware real de la radio). No hay forma de que la app del PC pida el apagado en el emulador → factor no alcanzable, como en la cámara sin app |
| **NFC** | `nfc.ko` sobre la SIO; IRQ GIC 125; `a6k_nfc_create()` (2519) con «teléfono virtual» por chardev | ninguno (V: ni factor ni caution) | **Modelado** (con `-M nfc=ID`); su presencia se registra en el boottime (`008E B nfc_rsrc`, M) |
| **Acelerómetro** | `accel.ko` (V: vivo en la cámara, `modules.txt`); bus **I2C** | **ninguno** (V: no hay factor ni caution con ACCEL) | **No modelado y no hace falta**: la máquina no tiene controlador I2C (V: no aparece `TYPE_I2C`/`i2c_create_slave`/`i2c-bus` en sony_a6000.c) → el driver no puede sondear. Mismo razonamiento que la cámara sin el chip |
| **Magnetómetro / brújula** | `mag.ko`, `compass.ko`, `compass_rsrc1.0` (M: boottime líneas 86-89; `Is 0a2_compass_sus`) | **ninguno** (V) | **No modelado y no hace falta** (sin I2C) |
| **LANC / remoto, IR (`sircs`), indicadores (`indctr`)** | `indctr.ko` (LANC/AF-light/sublcd), `sircs.ko` | `OFF_BY_LANC` (V 0x0d / seq 15); `KEY_LANC` en la tabla de teclas (V) | **No modelado**; sin remoto conectado la cámara tampoco lo genera |
| **USB (jack)** | `usbcore`, `usb_portMonitor`, `usbg_*`, PMCA por socket | `OFF_BY_USBJ*` (V 0x1b/0x1c/0x23/0x24), `OFF_BY_PCAPP_VIA_USB` (V 0x27) | **Modelado** por el tema 18 (`usb-socket`) |

## 4. Qué he modelado (parche `117-cec-standby.patch`)

**Por qué el CEC y no otra cosa.** De los siete periféricos del tema es el único que
(a) tiene un factor de apagado propio en la tabla de nombres, (b) tiene camino completo
en el kernel (`cec_core_rx_Standby` → `…to_power_off`, V) y (c) en la UI
(`ActionRequestCECPowerOff`, V), y (d) el emulador **no podía reproducirlo**: la TV
virtual contestaba a las peticiones pero jamás pedía standby. Los demás o ya están
modelados (palanca, teclas, diales, SD, HDMI, NFC, Wi-Fi, USB) o no pueden existir sin
inventar hardware (I2C).

**Qué hace el parche** (dos ficheros, `patch -p1` en `$A6000_COMPLETO/a6000-qemu`):

1. `qemu/hw/misc/cxd90014_cec.c`: propiedad QOM `standby` en el controlador. Con ella
   activa, en cuanto el invitado escribe su **dirección lógica propia** (+0x0A0 ≠ 15) y
   hay cable + TV virtual, se encola **una** trama `Standby` (opcode **0x0F**) por el
   camino de recepción que ya existía (`cec_tv_send` → cola RX → `cec_rx_deliver`,
   con la compuerta `INT_EN` bit0 y el bit0 de estado). Sin cable, nada: igual que la
   cámara sin HDMI. Se borra el «enviado» en el reset del dispositivo.
2. `qemu/hw/arm/sony_a6000.c`: `-M cec-standby=on|off` (por defecto **off**, como la
   cámara de fábrica) y propiedad QOM en la máquina para poder activarlo en caliente
   (`qom-set /machine cec-standby on`), que es como se probará sin reiniciar.

**Fidelidad:** no inventa tiempos ni protocolo. Usa el mismo camino RX documentado
(`cec_core_read_rx_frame` @0x7d7c), el mismo opcode que analiza `cec.core`
(`cec_core_analyze_Standby`) y **no** cambia el comportamiento por defecto: con los
valores de fábrica del arnés el invitado ve exactamente lo mismo que antes (por eso
"nunca más permisivo" se mantiene: se añade una entrada, no se relaja ninguna salida).
No se ha inventado un `OFF_BY_CEC_STB` numérico ni se ha cableado nada en `upm`.

## 5. Pruebas

```
$ .venv/bin/python -m pytest tests/test_emu_wbi_17_sensores.py -q -rs
..........sss                                                [100%]
10 passed, 3 skipped in 2.29s
```

- `test_tabla_factores_libobj` / `test_factores_visibles_en_el_arnes`: releen la tabla de
  los bytes y comprueban que ningún factor nace en acelerómetro/magnetómetro/brújula/NFC.
- `test_contradiccion_espacio_de_ids`: fija las instrucciones de `upm.ko`
  (`0xE2400008`, `0xE3500001`, `0xE3530027`) y las tres discrepancias de §2.
- `test_cautions_de_perifericos`: decodifica los valores estáticos del DEX (0x65, 0x64,
  0x62, 0x1a, 0x21, 0x27).
- `test_modulos_de_perifericos_en_la_camara`, `test_boottime_de_la_camara_registra_los_perifericos`:
  `modules.txt` y `bt.txt` (incluye `add_off_factor: 0x13/0x1d` y `SUS_ERROR`).
- `test_cec_ko_tiene_camino_de_standby`: símbolos de `cec.ko`.
- `test_emulador_modela_perifericos_y_no_tiene_i2c`: el inventario de §3 contra el árbol
  de referencia (salta si no está `references/external/a6k-emulator`).
- `test_parche_cec_standby_esta_completo` y `test_parche_cec_standby_aplica_limpio`:
  `patch -p1 --dry-run` sobre `28455f9` **y** sobre `28455f9 + 01-loader3-…patch`
  (el orden real de `montar.sh`). Salida medida:
  `checking file qemu/hw/arm/sony_a6000.c` / `checking file qemu/hw/misc/cxd90014_cec.c`.
- Comprobación de sintaxis con las banderas reales de `build/compile_commands.json`
  (`-fsyntax-only`, añadiendo `-I../hw/misc` para el `trace.h` generado): **rc 0** en los
  dos ficheros parcheados.
- **MEDIDO** — compilado de verdad en el árbol del tema (`$A6000_COMPLETO/a6000-qemu`):
  `patch -p1 < 117-cec-standby.patch` + `ninja -j2 qemu-system-arm` →
  `[1/6] … [4/4] Linking target qemu-system-arm`, sin avisos. Y la máquina lo anuncia:
  `qemu-system-arm -M sony-a6000,help` →
  `cec-standby=<bool>  - the virtual TV asks for standby (CEC 0x0F) once the camera has a
  logical address; needs hdmi=on (default off)`.
  Como `-M` no admite añadir opciones desde `run.sh`, el camino previsto para probarlo es
  la propiedad QOM en caliente (`qom-set /machine cec-standby on`), que el parche expone.
- **Reanudación con y sin el periférico crítico**
  (`test_reanudacion_con_y_sin_cec_standby`, opt-in `A6000_EMU_17=1`, 3 variantes
  `hdmi=off`, `hdmi=on`, `hdmi=on+cec-standby=on`): **escrito y no ejecutado** — con 20
  agentes no había ≥ 2500 MB libres para un QEMU nuevo (nota del orquestador). No he
  dejado ningún `qemu-system-arm` mío. Criterio: la traza `cxd90014_cec_rx` muestra la
  trama `0f` sólo con `hdmi=on,cec-standby=on`, y en ningún caso aparece
  `add_off_factor` sin `sub-micro power off`.

## 6. Lo que queda abierto

| # | Hueco | Criterio de cierre |
|---|---|---|
| 1 | Espacio de ids de los factores (§2): no se puede nombrar `0x13`/`0x1d` del caso CAM-418 | leer `re/ida/libObj.so.c` (~1213060) **o** un apagado provocado por periférico conocido en cámara y su `add_off_factor` |
| 2 | Estados de error del objetivo (241 FIRMERR, 253 timeout, 255 gave up) no modelados → `LENS_ERR`/`MECH_ERR` inalcanzables | añadir `-M lens=err` que deje el handshake en 241/253 con los tiempos de `RE_LENS_EMOUNT §2.2-§2.3`, y comparar el boottime del emulador con el de una cámara a la que se quita el objetivo (prohibido aquí: sólo lectura) |
| 3 | Temperatura del medio (tarjeta) y `OFF_BY_MEDIA_THERMAL` | hoy no la mide nadie: sólo tiene sentido cuando el tema térmico (3) modele el sensor del medio; entonces exponer `sd-temp` y el factor |
| 4 | Acelerómetro/magnetómetro/brújula | **descartado por ahora**: haría falta un controlador I2C y los chips reales; ninguna consecuencia de apagado/caution (V) |
| 5 | Modelo CEC: sólo se ha añadido el standby pedido por la TV; faltan las tramas que la cámara **envía** en *OneTouchPlay*/*ActiveSource* | comparar `-trace cxd90014_cec_tx` del emulador con el `cec` del boottime de una cámara con TV (necesita cámara + TV) |

## 7. Límites

- No se ha tocado la cámara (ni SWD, ni USB, ni flasheo): todo lo «MEDIDO» son capturas
  ya volcadas en el repo.
- El test de reanudación de §5 **no se ha ejecutado** en esta sesión: al ir a lanzarlo,
  `free -m` daba 1609 MB disponibles (< 2500 que exige la nota del orquestador), así que
  no se ha arrancado ningún QEMU. El parche sí está comprobado por `patch --dry-run`, por
  compilación real del binario y por `-M sony-a6000,help`; lo que falta es el arranque.
- El emulador no puede hoy generar ningún factor de periférico; este informe **no**
  afirma que `0x13` ni `0x1d` vengan de un periférico: deja la puerta abierta con el
  criterio del pendiente 1.
- `references/external/a6k-emulator` no está versionado: los tests que lo usan se saltan
  en un clon limpio.
