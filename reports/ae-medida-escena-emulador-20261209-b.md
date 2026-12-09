# La medida de la AE en la máquina completa: qué lee, cuándo decide y qué no responde

9 de diciembre de 2026. Rama `cfw/422-integrado`. Máquina completa con el motor de la auditoría
(`~/.cache/a6000-emu/maq-ae/a6000-qemu → ~/.cache/a6000-emu/emu-fidelidad/a6000-qemu`, binario con el
parche `202-medida-ae-escena.patch`), NAND sellada de la 4.34 (`build/emu434/usb/escalera.nand`,
copiada a cada sesión) y escenas sintéticas por `SENSOR=`. Sin cámara física, sin flasheo, sin SWD.

Este informe continúa [`reports/ae-medida-escena-emulador-20261209.md`](ae-medida-escena-emulador-20261209.md)
(misma fecha, sesión anterior) y contesta sus cuatro objeciones. Corrige dos de sus conclusiones.

## 0. Resumen

| Pregunta | Respuesta medida en esta sesión |
|---|---|
| ¿Quién produce la medida y con qué formato? | Rejilla de **9 filas × 11 zonas de 12 B** en `ctx+0x1EC` (fila a `0x84`, zona a `0xC`): `count` u16 en `+0`, **dos bytes sin identificar en `+2`**, `sum` u32 en `+4`, tercer u32 en `+8`. El consumidor `0x43855C84` calcula `(sum / count) >> 1` y `tercero >> 1` y lo deja en `param_3 + 0x4CC + fila*0x84 + col*0xC` (§1, bytes) |
| ¿Deja el modelo la escena en esa rejilla? | **Sí, exacto**: escena 190/240/130 → medias 3040/3840/2080 = `luma × 16` en las 99 zonas, `count` = 1024 (`build/emu434/aev1/rejilla.json`) |
| ¿Cuándo decide la AE (`0x437B061C`)? | **Una vez por foto, no en vista en vivo y no con medio disparo**: 0 visitas en 90 s de vista en vivo, 0 con dos medio disparos y **1 por cada disparo** (`build/emu434/aev1/{ae1,prueba,serie,serie2}.log`). La conclusión anterior («la AE no decide») era cierta solo para la vista en vivo |
| ¿Qué decide con la escena clara y la palanca puesta? | `out[0]=0x0A00` (Tv = **64 s**), `out[2]=6` (Sv ≈ ISO 100), `out[3]=0x0FFA`. Es decir: la AE **decide como si no hubiera luz**, aunque la rejilla tenga la escena |
| ¿Cambia Min.SS el par? | **No, medido**: con el byte de Backup `0x1070205` = `00` / `03` (1/125) / `06` (1/1000) —leído de vuelta tras escribirlo— los tres disparos dan el **mismo** `out[0]=0x0A00`, `out[2]=6`. El gancho del CFW **sí está instalado** en esa NAND (bytes del invitado en `0x437B0754` = `BL 0x43FB84C0`, §4) |
| ¿Se puede calibrar con un ARW? | **NO_VERIFICADO**: los 156 `.ARW` del repo son **Manual**; la comparación necesita un ARW en **A + ISO AUTO**. El margen con el que se compararía queda escrito (§6): **±1/3 EV** de `Ev100 = log2(F²/t) − log2(ISO/100)` |
| ¿Cierra la toma en A? | **No**: un disparo dispara la decisión de la AE y la captura no deja JPEG (sin `DSC*.JPG` en la tarjeta, OSD `30" F-- … ISO AUTO`) |

## 1. La cadena de medida, contra bytes

Todo contra `analysis/rea-independent/input/av-cam.bin` (3.21, SHA-256 `b60c845c…`). El `av-cam` de la
4.34 que corre en el emulador es idéntico en estos sitios (comparado byte a byte en la sesión anterior,
`reports/ae-medida-escena-emulador-20261209.md` §1).

### 1.1 El consumidor de la rejilla (`0x43855C84`), instrucción a instrucción

Volcado completo en `build/emu434/ae-med/re/consumidor_zona.txt`:

```
43855ec2: ldr.w  r0, [r2, #0x1f0]      ; sum  (u32) de la zona
43855ec6: ldrh.w r1, [r2, #0x1ec]      ; count (u16) de la zona
...
43855da2: ldr    r3, [sp, #0x10]       ; puntero a la zona de la fila
43855dac: ldrh   r1, [r3]              ; count
43855dae: ldr    r0, [r3, #4]          ; sum
43855db4: bl     0x4355faf0            ; sum / count  (sin comprobar el divisor)
43855dbe: lsrs   r0, r0, #1            ; >>> 1  <- la media que se publica
43855dc0: str    r0, [r6, #-0x74]
43855dc4: ldr    r0, [r1, #8]          ; tercer u32 de la zona
43855dc6: lsrs   r0, r0, #1            ; >>> 1
43855dc8: str    r0, [r6, #-0x70]
...
43856038: ...                          ; fila: ++, stride 0x84, hasta 9  (cmp r8,#9)
43856068: add.w  r2, r2, #0x1ec       ; base de la fila de entrada
43856062: adds   r3, r7, r3
43856064: add.w  r3, r3, #0x4c0
4385606c: adds   r3, #0xc              ; salida: param_3 + fila*0x84 + 0x4CC
```

Conclusión verificada en bytes: **entrada `ctx+0x1EC` (9×11×12 B), salida `param_3+0x4CC`**, y el valor
por zona es `(sum/count) >> 1` — el `>>1` no estaba escrito en el informe anterior y sí está en los
bytes. El `count` y el tercer u32 viajan a la salida sin dividir (el tercero, `>>1`).

### 1.2 Quién llama a quién (barrido de `BL` sobre toda la imagen)

`build/emu434/ae-med/re/xrefs_bl.txt` (decodificador de `BL` bit a bit, sin desalinearse; control: los
tres llamantes conocidos de `0x437B061C` salen exactamente):

| Sitio | Llamantes `BL` directos |
|---|---|
| `0x43855C84` (consumidor de la rejilla) | **1**: `0x43B0C076` |
| `0x437B061C` (decisión de la AE) | **3**: `0x4383FF8E` (control de exposición), `0x437B2702`, `0x437B473E` |
| `0x4385BDB8` (arranque de la unidad de control de la AE) | **0** (despacho por tabla) |
| `0x43853DA8` (trabajo de control/aplicación) | **0** |
| `0x4380C5A8` (AE → objetivo) | **0** |

### 1.3 El primer valor que consume la decisión

En el llamante del control de exposición (`0x4383FF8E`), la llamada y el destino de sus salidas
(`build/emu434/ae-med/re/call_site_4383ff8e.txt`):

```
4383ff6e: ldrh.w r0, [r8, #0x15e]      ; Tv del estado de la AE
4383ff72: bl     0x4382fefc            ; conversión Tv -> presupuesto
4383ff80: add.w  r2, r6, #8            ; r2 = objeto de la AE (0x43EA5B4C + 8)
4383ff88: subs   r1, r7, r0
4383ff8a: movs   r0, #1
4383ff8c: uxth   r1, r1
4383ff8e: bl     0x437b061c            ; <-- la decisión
4383ff92: ldrh.w r2, [sp, #0x4a]       ; out[1]
4383ff96: ldrh.w r3, [sp, #0x48]       ; out[0] = Tv
4383ff9e: strh.w r2, [r6, #0x76]
4383ffb6: strh.w r3, [r6, #0x74]       ; AE+0x74 = Tv elegido
4383ffae: ldrh.w r0, [sp, #0x4c]       ; out[2] = Sv
4383ffba: strh.w r0, [r6, #0xec]       ; AE+0xEC = ISO elegido
```

Es decir: **la decisión no recibe una imagen**, recibe el presupuesto en unidades de Tv/ISO
(`0x100` = 1 EV, `0x1000` = 1 s) que sale del estado de la AE, y devuelve el par por un bloque de
salida en la pila del llamante (`sp+0x48…+0x4E`), que el control de exposición copia a `AE+0x74` (Tv) y
`AE+0xEC` (Sv). Lo que hay **antes** de ese presupuesto es el estado de la AE (`AE+0x15E` Tv, `AE+0x154`
par, `AE+0x164` Sv), es decir el resultado de la **medida**, que este trabajo no ha podido cerrar en
bytes: los mapas del IDT (`histmap`/`summap`/`out_opd_cc`/`out_opd_ec`) se consumen **por puntero** y
ningún módulo de `av-cam.bin` los nombra (`analysis/s120_idt_opd/idt_opd.md` §6.5).

## 2. Qué deja hoy QEMU en esos sitios

Sesión `build/emu434/aev1` (escena clara 190/240/130, dial **A**, palanca `cxd90014-opd.medida` puesta,
NAND sellada 4.34, `lens=ekit`):

| Sitio | Valor medido | Evidencia |
|---|---|---|
| `R(0x17D4)` (destino de la rejilla) | `0x96580F28` | `aev1/rejilla.json` |
| Rejilla `ctx+0x1EC`, 9×11 | medias `[3040, 3040, 3040, 3664, 3840, 3344, 2512, 2080, 2464, 3040, 3040]`, `count` 1024 | ídem: 190×16 = 3040, 240×16 = 3840, 130×16 = 2080; las columnas 3..8 son la mezcla de las franjas |
| **Fila 0 de la rejilla** | **correcta** en esta corrida (no aparece el `65537` del informe anterior) | ídem. El escritor del invitado que la pisaba **no se reprodujo**; D-43(b) queda como no reproducida |
| Pases del OPD con la palanca | 2116 `cxd_opd_medida` en la sesión | `aev1/vm/qemu.log` |
| Decisión `0x437B061C` en vista en vivo | **0 visitas** en 90 s (con dos medio disparos dentro de la ventana) | `aev1/ae1.log` |
| Decisión `0x437B061C` con disparo | **1 visita por disparo** (3 disparos → 3 visitas) | `aev1/serie.log` |
| Salidas de la decisión (escena clara) | `out[0]=0x0A00`, `out[1]=0`, `out[2]=6`, `out[3]=0x0FFA` | `aev1/serie.log`, `aev1/serie2.log` |
| `0x437737D4` (el sitio que el informe anterior llamaba «medida de la AE») | **0 visitas** | `aev1/ae1.log`. En el corpus externo este sitio es **YC state 2** del pipeline de imagen ([`references/external/a5000-cfw/docs/RE/imaging/0002…`](../references/external/a5000-cfw/docs/RE/imaging/0002.%20aif-isp-vdf-path.md) §4): no es la medida de la AE |
| `0x4380C5A8` / `0x43853DA8` / `0x4385BDB8` / `0x43A89734` | **0 visitas** | `aev1/ae1.log` |
| OSD en A | `30"` `F--` `ISO AUTO` | `aev1/pantalla-chk.png` (OCR) |
| Tarjeta tras disparar en A | sin `DSC*.JPG` | `aev1/sd.json` (sesión anterior: `s3`) |

## 3. Lo arreglado en el camino

- **`scripts/emu_pruebas/reinicia.sh`**: el `sed` que reescribe la ruta de la sesión en `c.py`, `k.py`,
  `foto.py` y `exif.py` usaba `build/emu434/[a-z0-9]*`, que **no cubre los nombres con guion** (los de
  esta sesión): la API se quedaba apuntando a la sesión anterior. Ahora es `[A-Za-z0-9_.-]*`
  (`tests/emu/test_ae_medida.py::test_reinicia_reescribe_nombres_con_guion`).
- **`scripts/emu_pruebas/ae_medida.py`** (nuevo): arranca la sesión con la palanca, engancha gdb a los
  ocho sitios de la cadena, mantiene la cámara despierta, lee la rejilla y **vuelca el objeto de la AE**
  (`0x400` B desde `*(0x43EAE26C)`) al llegar a un tope de visitas al trabajo de imagen.
- **`scripts/emu_pruebas/ae_vivo.py`** (nuevo): deja la máquina arrancada y despierta N segundos sin
  gdb, para poder enganchar y soltar gdb varias veces sobre la misma sesión (el ahorro de energía del
  modelo duerme la cámara a los ~40 s sin teclas y no vuelve con `o`).
- **Dato nuevo de operación**: el gdbstub de QEMU **no admite un segundo cliente** mientras el primero
  no se suelta; para volver a enganchar hay que `gdbserver none` por HMP y volver a armar. Y un gdb
  matado sin `detach` deja el `0xBE 0xBE` del breakpoint plantado en el invitado (`aev1/cfw.log`:
  `SIGTRAP` en `0x4383FF92` con el segundo cliente).

## 4. Min.SS en la máquina completa: medido

Serie pedida: A con ISO AUTO, Min.SS **Off / 1/125 / 1/1000**, escena clara. El byte del ajuste es el
índice de la tabla del parche (`scripts/gui/min_ss_patch.py`: `Off`=0, `1/125`=3, `1/1000`=6) en el
Backup id `0x1070205`, y se escribe con `c.py '{"cmd":"ajuste","id":17235973,"valor":"03"}'`.

| Min.SS (Backup `0x1070205`) | Lectura de vuelta | `out[0]` (Tv) | `out[2]` (Sv) | `out[3]` |
|---|---|---|---|---|
| `00` Off | `00` | `0x0A00` | `6` | `0x0FFA` |
| `03` 1/125 | `03` | `0x0A00` | `6` | `0x0FFA` |
| `06` 1/1000 | `06` | `0x0A00` | `6` | `0x0FFA` |

Evidencia: `build/emu434/aev1/serie.log` (3 disparos), `serie2.log` (2 disparos con el byte cambiado y
leído de vuelta), `cfw.log` (el gancho está instalado: bytes del invitado en `0x437B0754` =
`0xDFB4F007` = `BL 0x43FB84C0`, frente a `BAF83830` = `ldrh.w r3,[sl,#0x38]` de fábrica).

**Lectura.** Min.SS no mueve el par porque **el par ya está en el extremo lento** (`0x0A00` = 64 s) y la
semántica del parche es un **suelo** de Tv: `max(L, Tv)`. Con el suelo `L` de 1/125 (`0x16F8` en el
código del parche, que usa `0x1000 + 256·log2(n)`) y un Tv pedido de `0x0A00`, el suelo **no muerde**:
`0x0A00 > 0x16F8` en la escala en que Tv crece al hacerse más rápida la obturación. Es coherente con lo
medido y con la suite de Unicorn (`tests/gui/test_min_ss_patch.py`), donde el suelo solo cambia el par
en escena oscura. Lo que **no** se puede concluir de aquí es que Min.SS funcione: este emulador no llega
a una escena con luz en la AE (§5), así que la serie no distingue «no muerde» de «no se aplica».

## 4bis. Escena tenue: no medida en esta sesión

La segunda escena (`build/emu434/ae-med/escenas/tenue.png`, 30/45/15) quedó **sin medir**: la sesión
`build/emu434/aev2` se cayó (la API dejó de contestar — `ConnectionRefusedError` al capturar — y el gdb
ya no pudo engancharse: `dim.log` = «could not connect»), y el arranque se había reiniciado una vez.
Queda **pendiente** repetirla; no se declara nada sobre ella.

## 5. Por qué la AE no responde a la escena

Hecho medido: **la AE decide como si no hubiera luz** (`Tv` = 64 s, `Sv` = 6) **con la rejilla llena de
la escena**. Tres candidatos, separados por lo medido:

1. **La rejilla no es la entrada de la AE.** El modelo la deposita exacto (§2) y el consumidor la lee
   (`0x43855C84`), pero nada demuestra que el resultado llegue al estado de la AE: los mapas del IDT se
   consumen por puntero. **NO_VERIFICADO**.
2. **La AE integra el cuadro de vista en vivo**, no la rejilla. En el corpus externo la medida es del
   motor sobre el YUV de vista en vivo
   ([`references/external/a5000-cfw/docs/RE/display/0008…`](../references/external/a5000-cfw/docs/RE/display/0008.%20metering-and-display-aids.md)
   §1.2: «el AE del motor integra la luminancia del YUV de liveview»). El modelo inyecta la escena en el
   **scan-out** (ch51) para que la pantalla la pinte; si la AE integra **otro** buffer (el del ISP), ve
   negro. `cxd90014_aif.c` documenta esa inyección como «lv_inject» y `RE_SENSOR_ISP.md` §4 avisa:
   «read-as-written/zero: **AE will see a black scene** and saturate gain». Es la explicación que mejor
   encaja con lo medido (`Tv` máximo, `Sv` mínimo).
3. **La cadena de control/aplicación de la AE no arranca** (`0x4385BDB8` / `0x43853DA8` / `0x4380C5A8`,
   0 visitas). Eso explica que **no haya petición periódica de diafragma** y el `F--` del OSD, pero **no**
   el par oscuro: la decisión se ejecuta y su resultado es oscuro.

Conclusión operativa: **el modelo no le entrega luz a la AE**; entrega la escena a la pantalla y a la
rejilla del OPD. Mientras eso siga así, Min.SS no se puede medir con luz real en el emulador, y la toma
en A no cierra (sin apertura publicada, `F--`).

## 6. Calibración: el margen, escrito

Criterio de comparación (el mismo de la fila `AE-EMU-MEDIDA`): con un ARW real tomado en **A + ISO AUTO**,

```
Ev100 = log2(F² / t) − log2(ISO / 100)      (F del EXIF, t en segundos, ISO del EXIF)
Ev100_emu = log2(F_ref² / t_emu) − log2(ISO_emu / 100)
|Ev100_emu − Ev100_ARW| ≤ 1/3 EV
```

`F_ref` es el diafragma publicado en el ARW: el emulador hoy **no publica apertura** (`F--`), así que la
comparación se hará con el `F` del ARW como referencia explícita y se dirá en el informe de la corrida.
Números de referencia ya calculados en la sesión anterior: `1_60_r0.ARW` (F3.5, 1/60, ISO 100) ⇒
`Ev100 = 9,51`; `1_30_r0.ARW` ⇒ `8,51`. Los 156 `.ARW` de `analysis/camera-dumps/**` son **Manual**
(`Exif.Photo.ExposureProgram = Manual`): sirven de referencia de `Ev100`, **no** de decisión de la AE.

## 7. NO_VERIFICADO

| Dato | Por qué no se cierra aquí | Cómo se cerraría |
|---|---|---|
| Que la AE lea la rejilla del OPD | el par no cambia con la escena | un watchpoint sobre `ctx+0x1EC` con el consumidor dentro del hilo de la AE, o el volcado del objeto de la AE antes/después de un disparo |
| El buffer de luminancia que integra la AE | no localizado en bytes | REA sobre el consumidor del YC pin / la entrada del objeto de la AE (`AE+0x15E`) |
| Escala absoluta `luma → píxel del OPD` y ventana (`count`) | no hay ARW en A con ISO AUTO | ese ARW, o el `sum/count` de un volcado de la cámara |
| Por qué `F--` (sin apertura) | la petición periódica de diafragma (`denominador` 5/6 del objetivo) no se dispara porque el trabajo de aplicación de la AE no arranca | arrancar `0x4385BDB8` con un evento del motor, no poteando estado |
| Min.SS con luz real | depende de lo anterior | la serie de §4 sobre una AE que vea la escena, y en la escena **tenue** (§4bis) |
| Fila 0 de la rejilla (D-43b) | no se reprodujo el `65537` en esta sesión | watchpoint sobre `ctx+0x1EC` mientras corre la vista en vivo |

## 8. Reproducción

```bash
cd /home/nicolas/Documents/a6000/work/camara-integrado
# 1) sesión viva con la palanca y la escena (deja la cámara despierta N s)
.venv/bin/python scripts/emu_pruebas/ae_vivo.py --nombre aev1 \
    --sensor build/emu434/ae-med/escenas/clara.png --medida on --dial 5 --segundos 900
# 2) en otra terminal: gdb a la decisión y a su salida, y disparos con Min.SS cambiado
#    (guiones y logs de esta sesión en build/emu434/aev1/*.gdb y *.log)
```
El motor con la palanca es `~/.cache/a6000-emu/maq-ae` (binario
`…/a6000-qemu/qemu/build/qemu-system-arm`, con `cxd90014-opd.medida`); **`maq-pruebas` no la tiene** y
falla al arrancar con `Property 'cxd90014-opd.medida' not found` (`build/emu434/aev1/srv.log` de la
primera tentativa).

## 9. Validación

| Qué | Resultado |
|---|---|
| `pytest tests/emu/test_ae_medida.py -q` | 5 pasan |
| `ruff check scripts/emu_pruebas/ae_medida.py scripts/emu_pruebas/ae_vivo.py tests/emu/test_ae_medida.py` | limpio |
| QEMU al terminar | 0 procesos; sesiones paradas |
