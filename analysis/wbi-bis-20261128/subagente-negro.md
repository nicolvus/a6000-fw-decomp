# Subagente negro — WBI 4.10: por qué queda en negro y qué transición falta

28-11-2026. **Trabajo 100 % estático**: solo se han leído los volcados y registros existentes.
Sin cámara, sin flasheo, sin firmware ejecutado. Etiquetas: **VERIFICADO** (byte/línea citada),
**INFERENCIA** (razonamiento explícito), **NO PROBADO** (requiere cámara o instrumentación).

Material usado:

- WBI 4.10: `analysis/camera-dumps/20261128-wbi1-sellada/part00..07`, unidos en
  `/tmp/opencode/wbi/wbi410.bin` (62 914 560 B; sha256 `491de85cd227f37fdcd213d461d69960d5f6d6407aa46fb691f3a744ded7493b`,
  el mismo que figura en `SHA256SUMS` como «nflasha5 (concatenado)»).
- WBI Sony 3.21: `firmware/extracted/fw321/firmware.tar_unpacked/0700_part_image/dev/nflasha5`
  (42 293 120 B).
- Anillo de cada WBI: `logs_ram.zona(r, 0x83400000, 0x80000)` (PA del `log_buf` del kernel).
- Traza de arranque Sony: `reports/evidence/film-pb-1-ssbi-20261126/boottime-mode12-reset.txt`.
- Trazas 4.10: `analysis/camera-dumps/20261128-410-arranque/boottime.txt`,
  `20261128-reanudacion-normal/boottime.txt`, `20261128-paso1-perfil/boottime.txt`,
  `20261128-paso1-captura/boottime-final.txt`.
- Arranque sano de referencia con menú: `analysis/camera-dumps/mem-20261020-log/log.txt`.
- Código: `libObj.so` del 3.21 y del paquete 4.10 (extraído a `/tmp/opencode/wbi410usr/libObj.so`,
  mismo tamaño 17 436 172 B), y `viewUnified2.so` de ambos.

## 0. Resumen

1. **La WBI del 4.10 es la foto de una sesión de disparo ya encendida, no de un arranque BIS.**
   El anillo guarda `POWER_ON` a 19,400869 s y `OFF_BY_BIS` a 38,125601 s; la de Sony no tiene
   ningún `POWER_ON` y su `OFF_BY_BIS` es a 31,023893 s. **VERIFICADO**.
2. **La foto 4.10 está tomada 74,87 s después de un arranque normal** (printk
   `Suspending console(s)`), con la sesión SD abierta (`libInfraMediaCommon.so+0x4463c = 3`);
   la de Sony está tomada en el peldaño OPTSSBI (`stat=2`) y con SD cerrada (`= 0`). **VERIFICADO**.
3. **El modelo de arranque se restaura, pero no la transición de disparo.** Las cuatro
   reanudaciones del 4.10 terminan en `Tc 100`; ninguna llega a `Tc 0E3` ni `Tc 0CE`, y no se crea
   ningún modelo `F00_*` (0 líneas en el 4.10; 76 en Sony). **VERIFICADO en los logs**.
4. **Falta la activación de la vista raíz de disparo:** en Sony, tras borrar la vista 040
   (`Vd 040_viewUnified6.so`) se abre `Vo 00000002` → `Vn 000_viewUnified8.so` +
   `Vn 088_viewUnified2.so` → `Vo 00000006`, y solo entonces arranca `Tc 0E3`. En el 4.10 esa
   secuencia no existe: se queda en la vista 040 (`Vo 00000025`). **VERIFICADO en los logs**.
5. **Consecuencia al apagar:** `ObjCamera::onSuspending` espera sin límite
   (`osal_rcv_msg_tmo(..., -1)`) una notificación de `CamManager`; la puerta de `CamManager`
   solo atiende con estado `0xb1`, y una secuencia abierta (`SeqBase::Begin` → `0xb0`) que nunca
   llega a `End` deja la puerta cerrada. **VERIFICADO en bytes; el 0xb0 del momento del cuelgue
   es INFERENCIA** (la foto tiene 0xb1).

## 1. Anillo de la WBI: eventos exactos

El anillo es el `log_buf` del kernel en PA `0x83400000`. Las líneas llevan el formato
`\x1b[31m[sssss.mmmmmm] <pid:: cpu> mensaje`. Se citan la PA del timestamp y la PA del mensaje
(la diferencia es el prefijo `[sssss.mmmmmm] <pid:: cpu> `).

| Evento | 4.10 (PA timestamp → mensaje) | Sony (PA timestamp → mensaje) |
|---|---|---|
| Tecla de encendido | **19,400869 s**: `0x83439257 → 0x8343927f` `[INPUTSERVICE] toActive:3515 insert key_code=0x00000002 event_code=0x15010010` | **ausente** |
| `POWER_ON` | **19,418224 s**: `0x83439333 → 0x8343935e` `[ViewRootPowerSw] getCurrentLayout_POWER_ON...` (repetido 19,418653 y 19,418995) | **ausente** |
| Vista de disparo | **19,430425 s**: `0x83439849 → 0x83439863` `[ViewStlRec] Entering Function - updateExpModeIcon, Line - 1791` | **ausente** |
| Inhibición de la tecla | **36,045454 s**: `0x8343a978 → 0x8343a9c9` `[INPUTSERVICE] callback_convert_not_user_operation:1532 INH event_code=0x15010010 status=1 prev_status=0` | **ausente** |
| Apagado BIS | **38,125601 s**: `0x8343ac5f → 0x8343aca3` `[M_ROOT] setCautionOffFactor() OffFactor : OFF_BY_BIS` | **31,023893 s**: `0x83439e8a → 0x83439ece` ídem |
| Parada de vista | **38,129244 s**: `0x8343acb8 → 0x8343ad0c` `[ViewRoot] GuardExistNoExclusionCautionAndHasModeltreeCtrl ScalarView::Halt is Called` (y 38,130348) | **ausente** |
| STM | `0x8343b64f → 0x8343b668` `[00038.594175] <159:: 0> Stm received 63!!!` | `0x8343a3a5 → 0x8343a3be` `[00031.439660] ... Stm received 63!!!` |

Cobertura del anillo: 4.10, 191 entradas de 3,147394 s a 66,399493 s; Sony, 128 entradas de
2,914816 s a 38,995050 s. **VERIFICADO** con `logs_ram.zona`.

Bytes crudos de las cabeceras (inicio del mensaje, sin el prefijo ANSI):

```
4.10 toActive   : 5b494e505554534552564943455d20746f4163746976653a3335313520...
4.10 POWER_ON   : 5b56696577526f6f74506f77657253775d2067657443757272656e744c61796f75745f504f5745525f4f4e2e2e2e
4.10 OFF_BY_BIS : 5b4d5f524f4f545d2073657443617574696f6e4f6666466163746f722829204f6666466163746f72203a204f46465f42595f424953
Sony OFF_BY_BIS : 5b4d5f524f4f545d2073657443617574696f6e4f6666466163746f722829204f6666466163746f72203a204f46465f42595f424953
```

`audita_wbi.sesion_bis()` sobre estos dos anillos (misma función que usa el auditor) devuelve:

```text
4.10 {'ok': False, 'off_by_bis_s': 38.125601,
      'inicio_app_visible': True,
      'encendidos_antes_de_bis_s': [19.400869, 19.418224, 19.418653, 19.418995],
      'paginas_ausentes': 0, 'estado_sd': 3}
Sony {'ok': True, 'off_by_bis_s': 31.023893,
      'inicio_app_visible': True, 'encendidos_antes_de_bis_s': [],
      'paginas_ausentes': 0, 'estado_sd': 0}
```

**Matiz importante:** el anillo es `printk`; las líneas `Tc`, `Vn`, `Vo`, `Mi`… van por la cola
de traza de la app (`0x8f013a`), no por este anillo. Por eso la ausencia de `Tc` en el anillo no
prueba nada por sí sola; la prueba de `Tc` está en las trazas `boottime*.txt` (§5).

## 2. Cabecera y estado de la instantánea

Cabecera de 44 B (`<4s10I`): `WBI1`, 1277 secciones, vector `0x800523bc` en las dos; cambia el
contenido. Lectura directa de la RAM de la foto:

| Variable | 4.10 | Sony | Bytes 4.10 / Sony |
|---|---|---|---|
| `cxd90014_ssboot_stat` @ `0x400523a0` | `0` (`CREATE_MINSSBI`) | `2` (`CREATE_OPTSSBI`) | `00000000` / `02000000` |
| `resmode` @ `0x4037e3c0` | `0` | `2` | `00000000` / `02000000` |
| `state` @ `0x4037e3c4` | `0` | `2` | `00000000` / `02000000` |

`verifica_captura.py` (salida real):

```text
4.10: upm último apagado 0x920141, 0x27, 0x1c, 0x20; ... modo=1, AppBootBis=1
      OK registro upm = fábrica; OK memclr; OK wbimem sin 0xFF; NO modo 12 y AppBootBis 2
Sony: ... modo=12, AppBootBis=2
      OK registro upm = fábrica; OK memclr; OK wbimem sin 0xFF; OK modo 12 y AppBootBis 2
```

El registro de `upm` es el de fábrica en las dos (no es el de la sesión); lo que distingue es
`modo`/`AppBootBis` y `stat/resmode/state`.

**Estado SD** (`libInfraMediaCommon.so`, `.bss +0x4463c`, palabra de 32 bits):

| | VA del campo | Bytes | Valor |
|---|---|---|---|
| 4.10 | `0x766d63c` | `03 00 00 00` | 3 (sesión abierta) |
| Sony | `0x768163c` | `00 00 00 00` | 0 (cerrada) |

**Momento de la foto:** el `printk` guardado en la propia WBI da `Suspending console(s)` a
**74,869978 s** en el 4.10 y a **10,883229 s** en Sony (además, Sony tiene
`ssboot: optimizing image done` a 5,993620 s). El anillo del 4.10 llega hasta 66,399493 s; el de
Sony, hasta 38,995050 s. **VERIFICADO**.

## 3. Cadena de suspensión: bytes y espera

`libObj.so` es el mismo en 3.21 y 4.10 en las zonas citadas (33 B distintos en total, pero
`CAMARA_BYTES` del auditor pasa: los bytes de `0x987ae2` y `0xae7e4a` son idénticos). En el 4.10
la base de carga es `0x597a000`; en Sony, `0x5929000` (medida con las tablas de páginas de
`im.elf`).

| Elemento | VA fichero | 4.10 runtime | Sony runtime | Bytes (fichero) |
|---|---|---|---|---|
| `ObjCamera::onSuspending`, espera | `0x987ae2` | `0x6301ae2` (`mov`), llamada en `0x6301ae6` | `0x62b0ae2` / `0x62b0ae6` | `4f f0 ff 32 5a f7 bc cc` = `mov.w r2,#-1`; `blx osal_rcv_msg_tmo` |
| `CamManager`, puerta | `0xae7e4a` | `0x6461e4a` | `0x6410e4a` | `31 f7 77 fe b1 28 40 f0 7f 82` = `bl get_state`; `cmp r0,#0xb1`; `bne.w 0xae8352` |
| `SeqBase::Begin` | `0xa15ea4` | `0x638fea4` | `0x633eea4` | `03 6a … 18 6e b0 21 03 f0 50 fe` = `ldr r3,[r0,#0x20]`; `ldr r0,[r3,#0x60]`; `movs r1,#0xb0`; `bl 0xa19b56` |
| `SeqBase::End` | `0xa15f3c` | `0x638ff3c` | `0x633ef3c` | `b0 b5 … cb b9 03 6a 53 b1 18 6e b1 21 03 f0 03 fe` = si ya terminó sale; si no, `movs r1,#0xb1`; `bl 0xa19b56` |

`onSuspending` (inicio real `0x987a2e`) hace, en `0x987ace`:

```asm
ldr  r0, [r4, #0x50]        ; objeto CamManager
bl   0xad9e2a               ; devuelve [CamManager+0x64] (cola de notificación)
...
mov.w r2, #-1               ; 0x987ae2
blx  0xe2460                ; osal_rcv_msg_tmo(qid, buf, -1)
```

Espera **sin límite** a que `CamManager` le entregue una notificación. `CamManager` solo procesa
su cola cuando `[this+0x60]` vale `0xb1`; con `0xb0` (secuencia abierta por `SeqBase::Begin`)
salta a `0xae8352` y no contesta. **VERIFICADO en instrucciones**.

Estado en la foto (no en el cuelgue posterior):

| | ObjCamera | CamManager | `[CamManager+0x60]` → estado |
|---|---|---|---|
| 4.10 | `0x12f220` | `0x1dd38e50` | `0x1dd39288` → `0xb1` |
| Sony | `0x1a043858` | `0x1f9216a8` | `0x1f921ae0` → `0xb1` |

Es decir, **la foto se tomó con la puerta abierta (0xb1)**. El cuelgue aparece después, al
apagar la sesión reanudada: las trazas `20261128-410-arranque` y `-reanudacion-normal` muestran
`B Os 008_ObjCamera` y `B EV onSuspending` sin su `E` (líneas 666-667 y 662-663). Que en ese
momento `CamManager` esté en `0xb0` es **INFERENCIA** coherente con la puerta y con la secuencia
que nunca termina; no hay volcado de ese instante.

## 4. Despachador `Tc`: dónde está y qué son los IDs

### 4.1 El tag y la función de log

- Tabla de tags en `libObj.so` VA **`0xfd5a20`** (fichero `0xfcda20`), 10 punteros:
  `+0x00` → `0xd88165` `"Tc"`, `+0x04` → `0xd88168` `"Ts"`, `+0x08` → `0xd32374` `"Tr"`,
  `+0x0c` → `0xd8816b` `"Ml"`, `+0x10` `"Mu"`, `+0x14` `"Mi"`, `+0x18` `"Mt"`, `+0x1c` `"Ma"`,
  `+0x20` `"Md"`, `+0x24` `"Ms"`. Bytes del primer puntero: `65 81 d8 00`.
- Función única de log: **`0x7efef0`**. `r1` = índice de tag (0 = `Tc`), `r2` = tipo de formato
  (3 = `%s %03X`), `r3` = valor. Formatos: `%s %03X` en `0xcce485`, `%s %03X_%s` en `0xcce4d6`,
  `%s %03X_%03X` en `0xd88148`.

### 4.2 Quién emite `Tc`

La máquina de estados de `ModelManager` está en **`0x7ec974`** (`[mm+0xa4]` = estado,
`[mm+0xa8]` = evento interno). En el estado `0x40000`, en **`0x7eca40`**, toma
`r3 = [mm+0x34]`, y en **`0x7eca6e`** llama al logger:

```asm
0x7eca6a  00 20        movs r0, #0
0x7eca6c  01 46        mov  r1, r0          ; tag index 0 = "Tc"
0x7eca6e  03 f0 3f fa  bl   0x7efef0        ; Tc %03X, r3 = [mm+0x34]
```

El valor `[mm+0x34]` lo fija el evento **`0x11004002`**:

- `ModelManager::onEvent` = **`0x7ed49c`**; el caso `0x11004002` está en **`0x7ed6ae`**:
  `28 46 18 21 fd f7 31 f9` = `mov r0,r5; movs r1,#0x18; bl 0x7ea918` (lee el parámetro
  clave `0x18`; si no está, prueba la clave `7`; si tampoco, `-1`).
- Ese valor se pasa a **`0x7ed446`**, que encola la petición, fija estado `0x40000` y llama a
  `0x7ec974`.
- El único literal de `0x11004002` en todo `libObj.so` está en **VA `0x7f2648`**:
  `02 40 00 11` (little-endian `0x11004002`). Lo usa **`View::requestModel(int)`**:
  - `0x7f1ae4`: `ldr r0,[r0,#0x24]` (ViewManager); `ldr r2,[r3,#0x18]` (id de la vista);
    salta a `0x7f25f0`.
  - `0x7f25f0`: `ldr r3,[r0,#0x5c]`; `cmp r3,r2`; `bne 0x7f2638` → **solo encola si la vista
    que pide es la vista actual**. Luego `Event::Event(0x11004002,2,0)` (`0x7f2600-0x7f260e`),
    `addParameter(0x18, modelo)` (`0x7f2626`) y `push` (`0x7f262e`).

Por tanto **`Tc <n>` no es una tabla de constantes**: imprime el valor de runtime `[mm+0x34]`,
que viene del parámetro `0x18` del evento `0x11004002`. En las dos fotos, `[mm+0x34]` vale
`0xffffffff` (`ff ff ff ff`) y `[mm+0xa4]` vale `0x50000` (`00 00 05 00`): el valor que se ve en
los logs se crea al ejecutar el evento, no está guardado en la imagen.

### 4.3 IDs numéricos

| Log | Valor | Decimal | Bytes si se almacenara (LE) | Dónde se ve |
|---|---|---|---|---|
| `Tc 100` | `0x100` | 256 | `00 01 00 00` | 4.10 y Sony; grupo de modelos de arranque |
| `Tc 0E3` | `0x0E3` | 227 | `e3 00 00 00` | Sony y arranques sanos; grupo de disparo `F00_*` |
| `Tc 0CE` | `0x0CE` | 206 | `ce 00 00 00` | arranque sano (`mem-20261020-log`); no en el log BIS de Sony |

No hay literales estáticos de `0x0E3`/`0x0CE` ligados a `0x11004002`; el binario solo contiene el
id del evento. **La correspondencia exacta `0x0E3` → grupo `F00_*` y `0x0CE` → estado
rec/pb neutral es INFERENCIA por adyacencia en los logs**, no una tabla leída en bytes.

`TriggerTable_TrgTbl_Cmn` (`viewUnified2.so` VA **`0x1e4b9d`**, código `0x1e4b9c`; bytes
`a3 4b 80 b5 98 42 00 af`) es un **filtro de eventos crudos**: devuelve `0x11012004` o
`0x11012005` (`05 20 01 11` en `0x1e5058`, `04 20 01 11` en `0x1e505c`), no un id `Tc`.
`ActionEventMapBase` (`DispatchEvent` `0xf59f1`, `execAction` `0xf6361`, `addAction` `0xf63c1`)
es el mapa de acciones de vista; tampoco emite `Tc`. El despachador real es
`ModelManager::onEvent` + `0x7ec974`.

## 5. Secuencia de vistas: el evento que falta

Trazas `boottime` (líneas exactas; en Sony con ms):

| Paso | Sony (`boottime-mode12-reset.txt`) | 4.10 (`20261128-410-arranque/boottime.txt`) |
|---|---|---|
| Abre vista 040 (live view) | L1168 `Vn 040_viewUnified6.so`, L1170 `Vo 00000025` (20 783 ms) | L388 `Vn 040_viewUnified6.so`, L390 `Vo 00000025` |
| `Tc 100` | L1396 `E Tc 100` (21 279 ms); L1408-1409 `B/E Tc 100` (24 580 ms) | L479-480 `B/E Tc 100`; L495-496 `B/E Tc 100` |
| Borra vista 040 | L1401 `B Vd 040_viewUnified6.so` (24 550 ms) | **no** |
| Abre vista raíz 000 | L1410 `Vo 00000002` (24 581 ms), L1411 `Vn 000_viewUnified8.so` | **no** |
| Abre vista 088 | L1418 `Vn 088_viewUnified2.so` (24 587 ms) | **no** |
| Abre `Vo 6` | L1420 `Vo 00000006` (24 588 ms) | **no** |
| **`Tc 0E3`** | **L1426 `B Tc 0E3` (24 748 ms), L1480 `E` (24 816 ms)** | **no** |
| Modelos `F00_*` | 76 líneas desde L1427 (`Mi F00_F00_libObj.so`…) | **0 líneas** |
| Apagado | — | L485 `EV OFF add_off_factor: 0x7`; L488 `Vo 00000001`; L656 `EV OFF I_INV_CMP go inact_app2`; L666-667 `Os 008_ObjCamera` + `EV onSuspending` (sin `E`) |

En el arranque sano `mem-20261020-log` la cadena es la misma: L4586-4587 `Tc 100`, L4588-4589
`Tc 0E3`, L4590 `B Tc 0CE` (hasta L4691), y más tarde L4713 `Tc 0E3` + L4715 `Tc 0E5`.

**Evento concreto que falta:** la activación de la vista raíz de disparo
(`Vo 00000002` → `000_viewUnified8.so` + `088_viewUnified2.so` → `Vo 00000006`) después de borrar
la vista 040. Esa activación es la que hace que una vista llame a `View::requestModel(0x0E3)`;
sin ella no se encola `0x11004002` con parámetro `0x0E3`, no se ejecuta `Tc 0E3`, no se crean los
modelos `F00_*` y la pantalla queda negra. La atribución exacta de la llamada a la vista abierta
en `Vo 00000006` es **INFERENCIA**: `requestModel` se invoca por puntero/vtable y no hay un `BL`
directo que se pueda resolver solo con los ELF.

Por qué el 4.10 no la ejecuta: su WBI restauró la app **ya en la vista 040** (la foto se tomó a
los 74,87 s de una sesión con `POWER_ON`), así que al reanudar no corre el tramo de arranque que
borra 040 y abre 000/088. La vista 040 se queda activa (`[pViewManager+0x5c] = 0x6a` en el 4.10;
`0x83` en Sony; dato crudo, sin traducir a id de vista) y el modelo se queda en `Tc 100`.

## 6. Por qué el 4.11 sí debería completarla

El miembro `0700_part_image/dev/nflasha5` del 4.11 empieza por **`invl`** (bytes
`69 6e 76 6c`; el resto de la cabecera de 44 B es la del 4.10: `fd 04 00 00`, vector
`0x800523bc`). Eso hace que Loader3 elija **BIS 1st** (carga en frío, sin app), y la escalera de
la propia cámara perfile/optimice y selle la imagen desde un estado **anterior a `POWER_ON`**,
como la de Sony (`2/2/2`), en lugar de fotografiar una sesión de disparo (`0/0/0`).

Al reanudar esa imagen, el espacio de usuario restaurado es el de arranque: el modelo recorre
`Tc 100` → apertura de vistas 000/088 → `Tc 0E3`, y las secuencias que abre la app llegan a
`SeqBase::End` (`0xb1`), con lo que la puerta de `CamManager` vuelve a atender y
`ObjCamera::onSuspending` recibe su notificación en vez de esperar para siempre.

Esto es el comportamiento **diseñado** y encaja con los bytes y con la WBI de Sony, pero **NO
ESTÁ PROBADO EN CÁMARA**: no hay ningún volcado de un 4.11 reanudado. En particular, no está
medido el `stat` final de la WBI sellada por el 4.11 ni que la vista 088 llame a
`requestModel(0x0E3)`.

## 7. Límites y hipótesis acotada

- **Probado con bytes/volcados:** eventos del anillo, `OFF_BY_BIS`, SD 3/0, `stat/resmode/state`
  0/0/0 vs 2/2/2, `[mm+0xa4] = 0x50000`, `[mm+0x34] = -1`, estado `0xb1` en la foto, bytes de
  `onSuspending`/`CamManager`/`SeqBase`, tabla de tags y camino `0x11004002` → `Tc`.
- **Inferido, no probado:** que el cuelgue ocurra con `CamManager` en `0xb0`; que `0x0E3` sea el
  id del grupo `F00_*` y `0x0CE` el de rec/pb neutral; que la vista abierta en `Vo 00000006` sea
  la que llama a `requestModel(0x0E3)`; que el 4.11 complete la cadena en cámara.
- **No se puede decidir solo con los volcados:** el valor de `CamManager+0x60` en el instante
  exacto del apagado (no hay foto de ese momento) y el emisor virtual de `requestModel`.

## 8. Comandos reproducibles

```bash
cd /home/nicolas/Documents/a6000/sony-a6000-electronic-shutter
cat analysis/camera-dumps/20261128-wbi1-sellada/part0*.bin > /tmp/opencode/wbi/wbi410.bin
sha256sum /tmp/opencode/wbi/wbi410.bin          # 491de85c…7493b

.venv/bin/python scripts/wbi/verifica_captura.py /tmp/opencode/wbi/wbi410.bin \
  firmware/extracted/fw321/firmware.tar_unpacked/0700_part_image/dev/nflasha5

.venv/bin/python scripts/wbi/escalera.py /tmp/opencode/wbi/wbi410.bin
.venv/bin/python scripts/wbi/escalera.py \
  firmware/extracted/fw321/firmware.tar_unpacked/0700_part_image/dev/nflasha5

.venv/bin/python scripts/wbi/logs_ram.py /tmp/opencode/wbi/wbi410.bin 0x83400000 0x80000 \
  | grep -aE 'POWER_ON|OFF_BY_BIS|toActive|ScalarView::Halt'
```

Lectura del estado (extracto reproducible con `snapram.Ram`, `tablas` y `MM_PGD` de
`scripts/wbi/audita_wbi.py`):

```python
# 4.10: mm = 0x17d03e20; Sony: mm = 0x08395618 (localizado por [ModelBoot+0x20])
r.u(mm + 0xa4)   # 0x50000
r.u(mm + 0x34)   # 0xffffffff
# SD: libInfraMediaCommon.so + 0x4463c → 0x766d63c (4.10)=3; 0x768163c (Sony)=0
# CamManager: [ObjCamera+0x50] → +0x60 → estado; 0xb1 en las dos fotos
```

Desensamblado verificado con `capstone` (Thumb) sobre `libObj.so` VA `0x987ae2`, `0xae7e4a`,
`0xa15ea4`, `0xa15f3c`, `0x7eca6e`, `0x7ed6ae`, `0x7f25f0` y `viewUnified2.so` VA `0x1e4b9d`.
