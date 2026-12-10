# Pedido de datos a la cámara (solo lectura) — 12-12-2026

Solo lo que **no existe en ningún binario**: valores de Backup en NAND real, trazas en ejecución y
lecturas de hardware. Todo lo demás se ha extraído de los bytes (ver
[`rea-datos-pendientes-20261212.md`](rea-datos-pendientes-20261212.md) y
[`rea-respondedor-753f-20261212.md`](rea-respondedor-753f-20261212.md)). **Nada de esto se ha hecho ni se
hará sin autorización expresa; no hay SWD ni instalación en la cámara.**

## 1. Focus Bracket — el estado de la `ParamList` y quién contesta `(0x3100, 0x753F)` (cierra la fila 14 de la matriz)

- **Qué falta**: el **estado de ejecución de la `ParamList` de `libObj`** —qué ids de
  `0x1200F001..0x1200F03E` (**62**) están y **cuál es el primero ausente**—, que es lo que decide si el
  volcado de estado `0x69A204` despacha el caso 22 (`0x6922A8`, el que emite `(0x3100,0x753F)` con
  `0x9502 = 0xF000`) o cualquier otro de la tabla de 62 entradas de `0x691A2A`. El código está en bytes y
  se reproduce (`python3 scripts/rea_753f/ack_753f.py --json …` → `ok: true`,
  [`ack-753f-disparador-20261213.md`](ack-753f-disparador-20261213.md) §1.1-§1.2); lo que no está en
  ningún binario es **qué ids tiene esa lista en la cámara**. `ack753f-e` no cierra nada: el invitado se
  quedó en el aviso de fecha/hora y dio `s2req 0`/`n_jpegs 0` (la pantalla, en `build/emu435/ack753f-e/vivo.png`).
- **Orden exacta (solo lectura)**, con la 4.35 instalada, `Focus Bracket = 3` y paso `Grueso`:
  1. **Volcado de la `ParamList`**: leer la lista del objeto (el `get` que usa el volcado en `0x69A23C`,
     `bl 0x42abdc`) para los **62 ids `0x1200F001..0x1200F03E`** y anotar, id a id, **presente/ausente**
     y **cuál es el primero ausente**; en reposo, con S2 pulsado y justo después del disparo. En QEMU es
     un `pmemsave` de la lista; en la cámara, la sonda de solo lectura del arnés (`A6K_WATCH_CALIDA`,
     nunca gdbstub: D-43w).
  2. **Contadores de impactos** de los tres sitios: `0x69A204` (volcado de estado), `0x691A10`
     (despachador de 62 casos) y `0x6922A8` (caso 22 = `0x1200F017`). En el emulador, con
     `qom-set /machine watch-calida …:0x69a204|0x691a10|0x6922a8:…` y el `watch-caliente.txt` de la
     corrida; en la cámara, `TRACEFN=69a204,691a10,6922a8` con `TRACEREP=1`.
  3. **Traza del mensaje** `0x3100` y de quién publica `0x753F` sobre la cola OSAL **`0x7A0020`** del
     objeto de `libObj` (dos o tres pulsaciones, para ver si cambia el orden), más `sha256sum` y copia de
     `/usr/lib/{libObj,libsdcom,libScalarDaemon}.so` para descartar que el `/usr` de la cámara difiera
     del paquete (si difiere, la respuesta puede estar en esos bytes y se vuelve a REA).
- **Qué se obtiene**: el dato que la fila 14 declara que falta. Si el primero ausente es `0x1200F017`, el
  `0x753F` toca en la cámara y la serie de 3 con tramas `0x1D` se puede modelar; si es otro id, la fila 14
  pasa a `EXPLICADO` (causa `ejecución`) sin tocar el CFW, y el síntoma del usuario (una foto por pulso)
  queda explicado por el firmware.

## 2. `0x109` (`PARAMID_STS_SPINAL`) al pulsar S2

- **Qué falta**: el valor en el instante del disparo, con y sin autodisparador. No hay ningún volcado de
  `ParameterStorage` en `analysis/camera-dumps/` y los cinco publicadores de `libScalarDaemon` escriben 0.
- **Orden exacta (solo lectura)**: leer una vez el getter `0x42AC00` para el id `0x109` de
  `ScalarDaemon::ParameterStorage` con S2 pulsado, con y sin autodisparador; o `pmemsave` de la
  `ParamList` en reposo y justo después de un disparo.
- **Qué se obtiene**: confirma o refuta que el portón `pvt_ActionExeCaptureStart` se abre en la cámara.
  Con la 4.35 el CFW ya no depende de ese valor, así que **no bloquea** la matriz.

## 3. Backup en NAND real: `0x920020` y la familia `0x28000x`

- **Qué falta**: el valor que lee `k_upm_Backup_read_off_factor` (`upm.ko 0xE5FC`) y el escritor de
  `0x28000x`. El emisor del `APP_ON` sí está en bytes (`upm.ko .text 0x0F5E0` → `0x92015A`; `0x0F6A4/CC/00`
  → `0x920168`), pero el valor y el LED `0x63` son de ejecución.
- **Orden exacta (solo lectura)**: `nd C`/lectura de Backup de los ids `0x920020` y `0x920000x` en una NAND
  real, y la traza del driver `indctr` para el LED `0x63` en un arranque.
- **Qué se obtiene**: cierra las filas `EMU-WBI-05-A`, `-06-BK` y `-18-USB` de PENDIENTES y el
  comportamiento del LED en el arranque.

## 4. Escala absoluta `luma → Tv` del modelo de la AE

- **Qué falta**: una toma en A con ISO AUTO de una escena de brillo medido (los 156 `.ARW` del repo son
  `ExposureProgram = Manual`, así que sirven de referencia de `Ev100` pero no de decisión de AE), más los
  8 B de `*(0x43EAE26C)+0x38/+0x3A` y de `0x4383FB6C(...)+0x22/+0x24`.
- **Orden exacta (solo lectura)**: una foto en A con ISO AUTO a una carta gris, con el EXIF completo, y la
  lectura de esos 8 B durante la medida.
- **Qué se obtiene**: reduce la incertidumbre de la escala (hoy ≥1 EV por las dos anclas que distan 1 EV,
  D-43s) y permite fijar el margen del modelo con una sola escena medida.

## 5. E3 — lectura analógica del dial

- **Qué falta**: el ADC de los canales `0x0E`/`0x0F` con la `P` en pantalla, o la tabla de bandas de
  `input.ko` del `Backup.bin`, más una foto de ese segundo.
- **Qué se obtiene**: si cae en `440..599` la causa del salto A→P es el dial y el CFW queda descartado
  (hoy es la hipótesis con evidencia negativa del CFW, fila 12 de la matriz).

## 6. El eje ISO: el código vivo y los campos de la rama «ISO fijo» (cierra el resto de las filas 10 y 11)

- **Qué falta**: el byte del **código ISO** que la AE tiene en marcha y los tres campos con los que la
  decisión recibe un ISO fijo. El resto del eje ya está en bytes (`0x43BC48E0`, `0x43B074E4`,
  `0x437B074A`/`0x437B0750`, `0x4383FFB6`/`BA`/`C0`: [`ae-eje-iso-20261213.md`](ae-eje-iso-20261213.md) §1-§2).
- **Orden exacta (solo lectura, sin escribir nada)**:

  ```
  # 1) el código ISO vivo (u32 con el código en el byte bajo; en la imagen es 0x0B = ISO 100)
  #    con la cámara en A y el ISO en AUTO, y otra vez con el ISO fijo en 25 600:
  #    lectura de 1 B en la VA 0x44000418 (PA = VA + 0x40000000 si se mira por el mapa lineal)
  # 2) la rama «ISO fijo» de la decisión: 1 B en 0x43EA6AD4+0x31 y 2 B en +0x0C (Sv)
  #    en las mismas dos situaciones
  # 3) de propina, el Sv que la AE deja en el objeto del par: 2 B en 0x43EA5B4C+0xEC y +0xDE
  ```

  Con la palanca `A6K_WATCH_CALIDA` (nunca gdbstub, D-43w) o con la sonda de solo lectura del arnés.
- **Qué se obtiene**: los dos únicos datos de las filas 10 y 11 que no están en ningún binario; con ellos
  la palanca 210 se puede sustituir por el camino de fábrica y el `inferencia` de la compensación de `Tv`
  se convierte en medida.

## 7. El autodisparador: el modo que la cámara tiene guardado (cierra la fila 15 de la matriz)

- **Qué falta**: el valor de Backup **`0x0107010E`** (modo del autodisparador) y sus dos compañeros
  `0x010708FF` (intervalo, periodo del tick) y `0x01070900` (repetición). Es lo que decide si la rama del
  autodisparador existe: `0x67DD32` lee la copia `[+0x19c]` y `0x67DD36` hace `cmp r3,#2`
  (`02` = sin autodisparador; `00` = 10 s, `01` = 2 s, `04` = 3 s, por las constantes `0x67E174`/`0x67E17A`/
  `0x67E180` de `0x67DFF8`). En el emulador vale `02` (leído de vuelta en tres corridas), y **eso** es lo que
  impide que `pvt_ActionSelfTimer` `0x67E234` se ejecute. El resto de la cadena está en bytes
  ([`rea-autodisparador-20261213.md`](rea-autodisparador-20261213.md), 76/76 eslabones).
- **Orden exacta (solo lectura)**:
  1. `nd C`/lectura de Backup de los ids `0x0107010E`, `0x010708FF` y `0x01070900` en una NAND real (o el
     volcado de `ParameterStorage` que ya se pide en §2), con el autodisparador en **10 s** y en **Off**.
  2. Con la cámara en 10 s, una pulsación y la traza de la cola del `AppSystem` sobre las entradas
     `0x67DBF0`, `0x67DA78`, `0x66DE44` y `0x67E234` (en el arnés: `TRACEFN=67dbf0,67da78,66de44,67e234`
     con `TRACEREP=1` y `TRACEDEREF=r0:19c:1,r0:1b4:1`).
- **Qué se obtiene**: con el valor de `0x0107010E` en la cámara, la fila 15 pasa de `NO_VERIFICADO` a
  `IDÉNTICO`/`EXPLICADO` según lo que haga la traza; y en QEMU la palanca es la misma que ya usa el arnés para
  otros ajustes (`qom-set /machine backup 107010E=00` antes de que el invitado lo lea). Sin ese valor, cualquier
  conclusión sobre el autodisparador en la cámara es una analogía, y este proyecto no las admite.

## 8. Carga por USB con la cámara encendida (cierra la fila 19 de la matriz)

- **Qué falta**: si la batería **carga** con el cable USB puesto y la cámara **encendida**, o solo se
  alimenta, y en qué estado queda el cargador al arrancar. El camino está en bytes
  ([`docs/capture/usb-carga-encendida.md`](../docs/capture/usb-carga-encendida.md) §2): `0xc8c64`
  («`Off exit`») llama a `0xc4e8(2,0,?)` **al encender** —carga cortada—, y
  `usb_buspw_ic_set_charging_enable` (`usb_darwin.ko 0xe70`) solo escribe una traza, así que desde Linux no
  se activa. Que eso sea lo que pasa en la cámara es **INFERENCIA** declarada en ese informe; el único
  indicio medido es la prueba `USB-CARGA-1/3` (+0,18 %/min con la orden `USB_CHG_IC_SET` bien aplicada).
  El emulador **no modela** el OZ8072: la fila 19 no puede pasar a `IDÉNTICO` por QEMU
  (`build/emu435/usb2/instala.json` solo prueba que la instalación por USB funciona: `usb: true`,
  `sellado: true`).
- **Orden exacta (solo lectura, sin escribir NAND ni RAM)**:
  1. **Corriente real**: medidor USB en serie (V/A, registro cada 5 s) con la cámara **apagada** y luego
     **encendida** en modo disparo, 10 min cada uno, batería al 60-70 % y el mismo cable/puerto. Es la
     medida que separa «alimenta» de «carga».
  2. **Estado del cargador**: con el cable puesto, leer (solo lectura) los 3 B de la copia de ajustes de
     Darwin `0x20002af9..0x20002afb` y los registros 4/5/6 del OZ8072 por las sombras `0x20002b00..02`
     —antes y después de encender—, con la sonda del arnés (`A6K_WATCH_CALIDA`), sin gdbstub (D-43w).
  3. **Rastro del invitado**: `dmesg`/`ulog` de la sesión (líneas de `usb_darwin`/`usb_buspwr` y
     `USB Power Supply`) con el cable conectado en frío y en caliente.
- **Qué se obtiene**: si `0xc8c64` corta de verdad la carga al encender (la fila 19 pasa a `EXPLICADO`,
  causa `emulador`: el cargador no se modela) o si el cargador sigue cargando (la fila pasa a `DIFIERE` y
  el dato real de la fila hay que reescribirlo). Cierra también el matiz «USB Power Supply» de
  `USB-CARGA-1/3`, que hoy está a medias.
