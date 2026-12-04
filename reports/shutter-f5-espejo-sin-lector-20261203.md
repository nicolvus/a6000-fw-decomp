# F5 — el límite en el emisor de `libObj` no puede funcionar: el espejo de la AE no tiene lector (03-12-2026)

**Área**: SA-4 · **Rama/worktree**: `cfw/422-integrado` en `work/camara-integrado` · **Base**: `3402eff4`.
**Sin cámara, sin flasheo, sin SWD.** Todo lo de aquí es estático (bytes de `av-cam.bin` 3.21 y de
`libObj.so` del 4.25) o emulación de máquina completa. Continúa
[shutter-f5-limite-velocidad-modo-a-20261203.md](shutter-f5-limite-velocidad-modo-a-20261203.md).

## 0. Resultado en una línea

La idea que traía el traspaso —**limitar en el emisor `0x6fc210`/`0x6fc730` de `libObj.so` para que
OSD y foto coincidan**— **no se sostiene**: esos mensajes solo escriben el *espejo* de la AE de
`av-cam` (`G = 0x43edf684`), y ese espejo **no tiene ningún lector** en toda la imagen; el número que
pinta el OSD llega por el mensaje `0x2014` desde `av-cam` y el que expone la foto sale de
`[r8+0x15e]`, en otro objeto. Recortar el `float` de `0x6fc210` no cambia ni la pantalla ni la foto.
F5 queda **DESCARTADO** con el eslabón que falta nombrado en §7.

De paso se corrigen dos datos del traspaso: la tabla de ids iba **corrida una entrada** (§2) y el
`0x2014` lo emite **`av-cam`**, no `libObj` (§4).

## 1. Método

* Barrido de la tabla de despacho de `av-cam` (`0x43fff3d8`, 203 entradas de 12 B `{id, manejador, marca}`)
  y desensamblado de cada manejador con Capstone (bytes, no documentos).
* **Herramienta nueva**: `shutter_limit_scan.py campos <base> <offsets…>`, que sigue el registro que
  lleva la base del objeto (el binario es PIC: `ldr rX,[pc,#k]` + `add rX, pc`) y lista **quién lee y
  quién escribe** cada campo. Sin ella, «¿esto se lee?» no se puede contestar en este binario.
* Los dos binarios son de `/usr` del 4.25 (`build/cmp/t425`) y `av-cam.bin` 3.21; hashes en §10.
* Emulación: `scripts/gui/shutter_mirror_dump.py` (nuevo) dentro del `bloqueo()` del arnés, NAND
  sellada 4.25, dial por QOM.

## 2. La cadena de ids, corregida (el traspaso iba corrido una entrada)

Tabla `0x43fff3d8` de `av-cam` + manejador + campo del espejo `G` que escribe cada uno (byte
`payload[8]`, salvo donde se dice):

| id | manejador | escribe en `G` | nota |
|---|---|---|---|
| `0x405d` | `0x43802458` | `+0x1f2` | 1 B |
| `0x405e` | `0x4380246c` | `+0x1f3` | 1 B |
| `0x405f` | `0x43802480` | `+0x1f4` | 1 B (envoltorio `0x6fc1d0` de `libObj`) |
| **`0x4060`** | `0x4380299c` | **`+0x3e8`** | **envoltorio `0x6fc210`** (el del «float»): **no es la velocidad** |
| `0x4061` | `0x438029c4` | `+0x514` | envoltorio `0x6fc260` |
| `0x4062` | `0x438029d8` | `+0x51c` | envoltorio `0x6fc2a0` |
| **`0x4063`** | `0x438029b0` | **`+0x1f8`** | **numerador** (lo suponía el traspaso en `0x4060`) |
| `0x4064` | `0x43802494` | `+0x1f6…` | 4 bytes, montado con `orr` |
| `0x4065` | `0x4380253c` | `+0x2e4` | constante `3`, **sin payload** |
| `0x4066` | `0x43802a28` | — | lee `payload[9]` |
| `0x406e` | `0x43802934` | `+0x500` | |
| `0x406f` | `0x43802948` | `+0x504` | |
| `0x4070` | `0x438029ec` | `+0x518` | |
| **`0x4072`** | `0x43802b88` | **`+0x1fc`** | gemelo `0x6fc730`: **no es el denominador** |
| `0x4073` | `0x43802b74` | `+0x32c` | |
| `0x407b` | `0x43802bd8` | `+0x200` y `+0x201` | el segundo es un **contador** (`adds #1`) |
| **`0x407c`** | `0x43802bf4` | **`+0x29c`** | **denominador** |
| `0x407d` | `0x43802c08` | `+0x334` | |
| `0x4089` | `0x43802cd4` | `+0x2a0` | mínimo |

Bytes del manejador del numerador (`0x438029b0`), para que no haya duda:

```
438029b0: ldr r3, [pc, #0xc]      ; 0x44f2… = movw r0,#0x4063 en el emisor de libObj
438029b2: ldrb r2, [r0, #8]       ; payload[8]
438029b4: movs r0, #1
438029b6: add r3, pc              ; r3 = G
438029b8: str.w r2, [r3, #0x1f8]  ; G+0x1f8 = numerador
438029bc: bx lr
```

Consecuencia directa: **clavar el `float` de `0x6fc210` movería `G+0x3e8`**, un campo que no es la
velocidad, y el de `0x6fc730`, `G+0x1fc`. Los campos de la velocidad los emiten `0x4063`, `0x407c`,
`0x4089`, `0x4065`, `0x4061` y `0x4062` (envoltorios `0x6fc2f0`, `0x6fc9f0`, `0x6fcd70`, `0x6fc370`,
`0x6fc260`, `0x6fc2a0`).

## 3. El espejo `G` es de **solo escritura** (`campos`)

`shutter_limit_scan.py campos 0x43edf684 0x1f8 0x29c 0x2a0 0x2e4 0x514 0x51c 0x544`:

```
0x43802542 escribe  +0x2e4   0x438029b8 escribe  +0x1f8   0x438029cc escribe  +0x514
0x438029e0 escribe  +0x51c   0x43802bfc escribe  +0x29c   0x43802cdc escribe  +0x2a0
0x4380420c escribe  +0x2e4   0x43804568 escribe  +0x544   0x4380478e escribe  +0x1f8
0x438048e8 escribe  +0x514   0x438048ec escribe  +0x51c   0x43804900 escribe  +0x2e4
0x438049a0 escribe  +0x29c
0x43802fe6 lee      +0x544
```

* **Cero lectores** de los seis campos de la velocidad. Todos los sitios son manejadores de mensaje
  (§2) o el constructor/`init` del objeto (`0x43804610`, que los pone a cero con `r5`).
* El **único** campo que se lee es `+0x544`, en el manejador `0x43802fe0`: lo compara con un campo del
  solicitante y responde `0xc`/`0xf000`; no publica la velocidad.
* Se cerró también la vía indirecta: los 12 sitios que **pasan `G` como argumento** (`add.w r0, r4,
  #0x38/#0x40/#0x44`, `mov r0, r4` en `0x43803700…0x43804c60`) llaman a `0x437dfba0`, `0x437f6d80` y
  `0x43560d38`; ninguno de esos cuerpos lee los seis campos con base `r0`.

⇒ El espejo no alimenta el OSD ni la exposición: es una copia de ajustes que nadie consulta.

## 4. De dónde salen de verdad el número del OSD y el de la foto

* **OSD**: `av-cam` emite el mensaje tipo 6 `0x2014` (`MSGID_NOTIFY_SHUT_SPEED_EVT 0x8531`, medido en
  G22 §5.18) con las claves `0x951c` (num), `0x951d` (den), `0x95ba/b` (máx), `0x95b8/9` (mín),
  `0x95bc` (válido) y `0x9871` (grados). En `libObj`, `pvt_ActionObjectShutSpeedEvt` (**`0x4d1984`**)
  arma el info **`0x35`** y las copia tal cual:

  | clave del `0x2014` | destino en el objeto | instrucción |
  |---|---|---|
  | `0x951c` num | `+0x200` | `0x4d19d2: str.w r3,[r4,#0x200]` |
  | `0x951d` den | `+0x204` | `0x4d19f0` |
  | `0x95ba` máx num | `+0x208` | `0x4d1a0e` |
  | `0x95bb` máx den | `+0x20c` | `0x4d1a2c` |
  | `0x95b8` mín num | `+0x210` | `0x4d1a4a` |
  | `0x95b9` mín den | `+0x214` | `0x4d1a68` |
  | `0x9871` grados | `+0x218` | `0x4d1a86` |
  | `0x95bc` válido | `+0x1fc` | `0x4d1aa2: strb.w r2,[r4,#0x1fc]` |

  **Corrección al traspaso**: el `0x2014` lo **emite `av-cam`**; `libObj` solo lo copia. La frase
  «el OSD lee el modelo `@M00B` id `0x35` que sirve `libObj` desde los mismos valores que él mismo
  emite (`0x2014`)» daba la vuelta a la dirección del mensaje.
* **Foto**: el control de exposición `0x4383fe10` usa `[r8+0x15e]` (Tv) y `[r8+0x164]` (Sv) de **otro**
  objeto, que se rellena desde el bloque del driver (`FUN_438d2544` ← `0x43a1d97c`) o por la ingesta
  `FUN_437a9d30` (`dest+0x150…+0x166`). Nada de eso pasa por `G`.


## 4-bis. Dónde está **de verdad** el Tv de la foto: `[objeto+0x1448]` y `[objeto+0x144a]` (nuevo)

El traspaso decía que el Tv de la foto «entra por la ingesta `FUN_437a9d30` desde un bloque de
mensaje». **No es un mensaje**: `FUN_437a9d30` lee el par directamente del objeto de ajustes (`r5`),
en el constructor del bloque de exposición:

```
437aa45a: add.w r2, r5, #0x1440        ; r2 = objeto_de_ajustes + 0x1440
437aa49c: ldrh r0, [r2]                ; +0x1440   437aa49e: ldrh r6, [r2, #2]            ; +0x1442    >  tres pares (num, den)
437aa4a4: ldrh r0, [r2, #4]            ; +0x1444   /
...
437aa4b0: ldrh r0, [r2, #8]            ; +0x1448  = numerador
437aa4b2: ldrh r2, [r2, #0xa]          ; +0x144a  = denominador
437aa4b8: strh.w r0, [r3, #0x15c]      ; cmd+0x15c = numerador
437aa4bc: strh.w r2, [r3, #0x15e]      ; cmd+0x15e = denominador  ⇒ lo que lee el EC
```

Es decir: **el valor que consume el control de exposición en `[r8+0x15e]` sale de `objeto+0x144a`**
(copiado a `cmd+0x15e`), y su pareja de `objeto+0x1448` va a `cmd+0x15c`. La **unidad no se afirma**:
el traspaso midió que el conversor `0x4382fefc` acota `[r8+0x15e]` a `0x1101…0x117F`, y eso no cuadra
con un denominador de la escalera (máx. 4000 = `0xfa0`), así que queda como *código* de 16 bits cuyo
significado hay que medir — pero su **origen** ya no es una incógnita de mensajes: es ese par.
El par viaja además como puntero: el llamador (`0x437f8872`) pasa `[r4+0x4ad0]+0x1448`, que es
`&(objeto+0x1448)`.

**Quién escribe ese par: no localizado.** Barridos hechos (todos con `shutter_limit_scan.py`, bytes de
`av-cam.bin` 3.21):

| barrido | aciertos | resultado |
|---|---|---|
| `imm 0x1448`, `imm 0x144a` | 0 y 0 | no se pueden codificar (`> 0xFFF`): el compilador siempre suma antes |
| `add #0x1440` (40 sitios) + almacenamiento en `+8`/`+0xa` | 0 | solo el lector de arriba |
| `add #0x1400` (76 sitios) + almacenamiento en `+0x48`/`+0x4a` | 0 | ninguno es este objeto |
| `imm 0x448` / `0x44a` (135 / 13) | 0 sobre objeto | todos son `[sp, …]` |
| `strh`/`str` en el grupo rastreado por registro (0x300 B alrededor de cada `add #0x1440`) | 0 escritores | el par no se escribe con esos idiomas |

**Sobre el barrido del `/usr` que pedía el plan**: no se ha hecho y no hace falta, porque la premisa
«el Tv entra por un mensaje» es falsa (§4-bis): no hay id de mensaje que buscar. Los barridos que sí
se han hecho son los de la tabla de arriba, todos sobre `av-cam.bin` 3.21 (5 439 744 B) y con recuento
de aciertos; el de `libObj.so` (`movw` de los 16 ids del espejo, 16 envoltorios, 0 llamantes) está en §5.

⇒ El par lo escribe un **copista de bloque** o un escritor que recibe el puntero (`&objeto+0x1448`) ya
calculado en otro sitio; por eso no aparece con barridos de inmediato. Ese es el eslabón que falta, y
es **más estrecho** que el que dejó el traspaso: no hay que buscar «el calculista de la AE» en general,
sino **quién escribe `objeto+0x1448` y `+0x144a`** (12 B antes: `+0x1440…+0x144a`, tres pares).

## 5. Los envoltorios de `libObj`: familia de 16, sin llamante

* `0x6fc0a0 … 0x6fcd70`: **16 envoltorios consecutivos**, uno por id, todos con el mismo patrón —
  `emisor(id, 0, args)` → actualizan su caché (`0x7092b0`, `0x708760`, `0x708690`, `0x708600`…) →
  `emisor(id, 2)`. El emisor genérico, `0x6f9820`, acepta ids `0x4001…0x4092`: **mismo espacio de
  ids que la tabla de `av-cam`**.
* **Ninguno tiene `bl`/`b.w` que los llame** en los 17 MB de `.text` (barrido Thumb-2 completo), **ni
  puntero** en `.rodata`/`.data.rel.ro`/`.data`/`.got` (ni con el bit Thumb), **ni relocación**
  (`81993` entradas de `.rel.dyn` revisadas), **ni `adr`** que los construya.
* `0x6fc210` recibe un **`float`** en `r0` y un segundo argumento (`r4`) que viaja como 5.º argumento
  del mensaje; el receptor (`0x4380299c`) solo usa `payload[8]`, o sea el **byte bajo de ese segundo
  argumento**, para escribir `G+0x3e8`.

## 6. Emulador: el espejo en P y en A

`scripts/gui/shutter_mirror_dump.py` (NAND sellada 4.25, dial por QOM, `sd=False`) volcó
`G` (`PA 0x83edf684`, 0x580 B) en P y en A con su OCR de pantalla.

| modo | OCR de la pantalla | `vel_num` | `vel_den` | `min_num` | `min_den` | `max_num` | `max_den` | `+0x544` | bytes que cambian en 4 s |
|---|---|---|---|---|---|---|---|---|---|
| P | *(seguía el diálogo de área/fecha)* | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 |
| **A** | `A EF1 24u FINE … AWB … AUTO … 30" F-- 150 AUTO` | **0** | **0** | **0** | **0** | **0** | **0** | 1 | **0** |

**Lo decisivo**: en modo A el OSD pinta `30"` con ISO `AUTO` y el espejo tiene **los seis campos a
cero** y no se mueve en 4 s (0 bytes distintos). O sea, la velocidad que se ve **no pasa por el
espejo**: los mensajes `0x4060…0x4089` no están alimentando nada en modo A. El espejo es un depósito
de ajustes que nadie lee (§3) y que en la pantalla de disparo está vacío.


## 7. Qué falta exactamente (para retomar esto con criterio)

1. **Quién escribe `objeto+0x1448` y `+0x144a`** (§4-bis). Es el único sitio que hace falta: su valor
   es el que acaba en el bloque de exposición (`+0x15c`/`+0x15e`) y, con ello, en el `EC`. Cómo
   buscarlo sin barridos de inmediato: localizar la función que recibe `&(objeto+0x1448)` -el llamador
   `0x437f8872` la construye-, o poner una **trampa de escritura** en el emulador sobre el par (el
   `hmp` del monitor lo permite) y leer el `pc` que escribe.
2. **De dónde salen el num/den del `0x2014`** (§4). Si también son ese par, el parche es único; si no,
   son dos consumidores del mismo dato y habría que recortar en los dos. El emisor está localizado en
   su *transporte*: despachador de casos `0x435ebdf0` (caso `0x70` → `0x2014`), bomba genérica
   `0x43a4c2ac` → thunk `0x43a64f12` → `0x43a64d60`; lo que falta es el **relleno del par**.
3. **El byte de modo.** Sin él, cualquier límite se aplicaría también en S y M. `G` no lo guarda.
4. **Id de Backup**: `ID_LIBRES` de G56 está agotado y los ids del equipo (focus bracket
   `0x107020E/F`, «Grano» `0x107021A`) están tomados; antes de pintar la fila hay que repetir el
   barrido de G56 §2 sobre el `backup_flash` del 4.28 y demostrar el hueco con el volcado.
5. **Cueva**: `ZONA_G18+0x2d0…+0x400` (304 B) sigue libre en `av-cam`, y no solapa con nada de la
   cadena (§3 del traspaso y §5 del informe anterior).

## 8. Herramientas y regresión

| Fichero | Qué añade |
|---|---|
| `scripts/gui/shutter_limit_scan.py` | modo **`campos`**: quién lee y quién escribe cada campo de un objeto, siguiendo el registro de base en un binario PIC |
| `scripts/gui/shutter_mirror_dump.py` | volcado del espejo `G` en P/A por QOM con OCR, dos lecturas separadas 4 s, dentro del `bloqueo()` del arnés |
| `tests/gui/test_shutter_limit.py` | 4 pruebas nuevas (10 en total): tabla de ids↔campos, espejo sin lector, familia de envoltorios de `libObj` sin llamante, copia del `0x2014` en `libObj` |

La prueba `test_el_espejo_de_la_velocidad_es_de_solo_escritura` **falla antes** de este cambio
(`AttributeError: module 'shutter_limit_scan' has no attribute 'campos'`, comprobado contra
`git show HEAD:scripts/gui/shutter_limit_scan.py`) y pasa después; la de la tabla fija la corrección
de §2, que el traspaso daba por buena al revés.

## 9. Reproducción

```bash
P=/home/nicolas/Documents/a6000/sony-a6000-electronic-shutter/.venv/bin/python
cd /home/nicolas/Documents/a6000/work/camara-integrado

$P -m pytest tests/gui/test_shutter_limit.py -q                       # 10 verdes
$P scripts/gui/shutter_limit_scan.py campos 0x43edf684 0x1f8 0x29c 0x2a0 0x2e4 0x514 0x51c 0x544
$P scripts/gui/shutter_limit_scan.py funcion 0x438029b0 --largo 0x10 # numerador de la velocidad
$P scripts/gui/shutter_mirror_dump.py build/emu/SA4/f5-espejo --modos P,A
```

## 10. Hashes

* `analysis/rea-independent/input/av-cam.bin` (3.21): `b60c845ccb90c0ff86b7f62f1f3f2ecda714aa20c37805959ebee2b429e56bb9`.
* `build/cmp/t425/lib/libObj.so` (4.25): ``f5d90277e04d1fa09b918cb7ea5d32f3dba807388f28487810de8e714aaa156b``.
* NAND del volcado: `build/emu425/escalera/escalera.nand` (4.25 sellada).
* Sin paquete construido: este informe **no produce `.dat` ni `firmware.tar`** (no hay parche).
