# Quién dispara el ack del `(0x3100, 0x753f)`: el volcado de estado y su «primer id ausente»

13-12-2026. Sin cámara física, sin push, sin tocar el modelo del emulador. Continúa
[rea-respondedor-753f-20261212](rea-respondedor-753f-20261212.md) §6.4/§12 y
[focus-bracket-cmp-753f-20261210](focus-bracket-cmp-753f-20261210.md), y contesta con bytes la pregunta que
las dos dejaron abierta: **¿quién dispara el bloque `0x6922A8` → `0x691ACC` → `0x6908CC`?** La respuesta no es
un mensaje entrante: es el **volcado de estado** de `libObj` (`0x69A204`), que recorre la `ParamList` buscando el
**primer id ausente** de `0x1200F001..0x1200F03E` y despacha **ese** id por un `tbh` de 62 casos; el caso del id
`0x1200F017` es el que emite `(0x3100, 0x753f)` con `0x9502 = 0xF000`.

**Lo medido en QEMU no sirve para cerrar la ejecución**: de seis corridas ninguna llegó a un pulso válido con
las ventanas armadas, y en la última se midió **por qué** (§4, D-43au): la PA sobre la que se arma la ventana
`207` **cambia de dueño dentro de la corrida**. Los tres JPEG y las tramas `0x1D` siguen **NO_VERIFICADOS**.

## Resultado en siete líneas

1. **El disparador está en los bytes y no es un mensaje.** `0x69A204` (volcado de estado: cadenas
   `(FocusState, FocusType, FocusWindow)`, `(CapSS, CapF, CapISO)`, `PantiltInfo`) recorre los ids
   `0x1200F001..0x1200F03E` de la `ParamList` (`bl 0x42abdc`), se queda con el **primero que no está** y al final
   lo despacha: `0x69A3A4 mov r0,r5` · `0x69A3A6 ldr r1,[r7,#0x14]` · `0x69A3A8 bl 0x691a10`. §1.1.
2. **El despachador `0x691A10` es una tabla de 62 casos indexada por `id − 0x1200F001`**: `0x691A10 4b ae`
   (`ldr r3,[pc,#0x2b8]` → `0x691CCC = 0xEDFF0FFF`), `0x691A1A c3 18` (`adds r3,r0,r3`), `0x691A20 3d 2b`
   (`cmp r3,#0x3d`), `0x691A26 df e8 13 f0` (`tbh [pc,r3,lsl #1]`), tabla de 62 medias palabras en `0x691A2A`. §1.2.
3. **El caso 22 = id `0x1200F017` es el del `0x753f`**: la entrada 22 de la tabla es `0x43f` y
   `0x691A2A + 2·0x43f = 0x6922A8` (`47 f2 3f 50` `movw r0,#0x753f`, `d2 49` → pool `0x6925F8` = `0x3100753F`,
   `0d e4` `b 0x691acc`). Los otros ids del mismo despachador emiten otros avisos: `0x1200F002` → `0x7501`,
   `0x1200F004` → `0x7509`, `0x1200F005` → `0x7507`, `0x1200F006` → `0x750b`, `0x1200F00A` → `0x7511`,
   `0x1200F00B` → `0x7513`, `0x1200F036` → `0x75ef`. §1.3.
4. **Quién llama al volcado de estado también está en los bytes**: `0x69C3B0` (un `switch` sobre el id del
   mensaje: `0x31008504`, `0x3100750B`, `0x31007515`, `0x31008500`, `0x31008551`, `0x3100850C`, `0x37001002`,
   `0x310085BB`, `0x37001021`, `0x3A303107`, más dos códigos sueltos `0x45` y `0xC`) llama a `0x69A204` en
   `0x69C4A6` **cuando el valor vale `0xC`**; y `0x69C81A` (`fd f7 f3 bc` = `b.w 0x69a204`) es su entrada
   **virtual**, hermana del `0x69C86A` (`fd f7 c1 bf` = `b.w 0x69a7f0`) que llama al filtro del CMP, o sea que
   los dos extremos del par viven en el **mismo objeto**. §1.4.
5. **Corrige el marco del informe del 12-12**: allí el `0x6922A8` se leyó como «el respondedor del par
   `(0x3100,0x753F)`» y se buscaba «quién lo dispara» entre los emisores de ese par. Lo que hay es un **volcado
   de diagnóstico** que avisa de qué id de la `ParamList` falta, y el `0x753f` toca solo cuando el primero que
   falta es exactamente `0x1200F017`. §2.
6. **En QEMU, seis corridas y ninguna válida.** La cadena del arnés se rompe antes del pulso: la NAND sellada
   4.35 (sin `reloj.bin` en la carpeta) deja el invitado en el **menú de cuadrícula** tras el asistente
   (`ocr "Linea de cuadricula … Seleccionar @ Intro"`), `completa.negra()` llama negra a la pantalla de disparo
   y las pulsaciones de palanca que hacía `hasta_disparo` **apagan el monitor** (medido: `media 0,0 max 0`), y
   con las cuatro ventanas armadas el vigilante del SoC vence (`cxd4115-wdt: watchdog expired at 102332 ms …
   resetting system`). Tabla de las seis en §3; corregido el lazo de la palanca (`viva()` en vez de `negra()`). §3.2.
7. **D-43au: la ventana `207` deja de mirar lo que cree.** En la corrida `build/emu435/ack753f-e` los 0x40 B
   de la ventana de `0x6922A8` (PA `0x8CABF2A8`) los reescriben `pc=0x3F01497C` a los 112,070 s y
   `pc=0x3F005100` a los 142,584 s con código que no es `47 f2 3f 50 …`; y las 18 «búsquedas» de `0x691A10`
   llevan un `delta` (`0x86AB4000`) que **no puede ser el de `libObj`** (la base saldría negativa). Con eso, ni
   el cero ni el sí de esa corrida dicen nada: `ejecutada` ahora exige `delta_unico`. §4.

## 1. El eslabón, instrucción a instrucción

Todo en `build/cfw435/stage/files/lib/libObj.so` (sha256 `21263ac6…`, la imagen **instalada** en
`build/emu435/usb5/escalera.nand`), y todo reproducible con `python3 scripts/rea_753f/ack_753f.py
--json reports/evidence/ack753f-20261213/cadena.json` (`ok: true`).

### 1.1 El volcado de estado recorre la `ParamList` y despacha el primer id ausente

```
69a204  2de9f041   push.w {r4,r5,r6,r7,r8,lr}
69a20a  9049       ldr  r1,[pc,#0x240]      ; 0x0064D733 + pc → formato del log
69a220  2046       mov  r0,r4
69a222  97f6f2f6   bl   0x13200a            ; el mensaje → su ParamList
69a22a  90f5cffc   bl   0x42abcc            ; ctor de la vista de la lista
69a22e  854d       ldr  r5,[pc,#0x214]      ; [0x69A444] = 0x1200F001   ← primer id que se prueba
69a232  7b61       str  r3,[r7,#0x14]       ; valor = 0
69a234  381d       adds r0,r7,#4             ┐
69a236  2946       mov  r1,r5                │
69a238  07f11402   add.w r2,r7,#0x14         │ bucle: ¿está el id r5?
69a23c  90f5cefc   bl   0x42abdc            │ (get de la ParamList)
69a240  38b9       cbnz r0,#0x69a252         ┘ si está → siguiente id
69a242  8349       ldr  r1,[pc,#0x20c]       ; loguea el id que NO está (r2 = r5)
69a24c  dff7ffff   bl   0x67a24e
69a252  7d4b       ldr  r3,[pc,#0x1f4]      ; [0x69A448] = 0x1200F03F (tope + 1)
69a254  0135       adds r5,#1
69a256  9d42       cmp  r5,r3
69a258  ecd1       bne  0x69a234
...
69a270 ..          (volcado de estado: 0x67a2c4/0x67a290/0x67a2e4 con las cadenas de §Resultado)
69a3a4  2846       mov  r0,r5                ; ← el primer id AUSENTE
69a3a6  7969       ldr  r1,[r7,#0x14]        ; su valor (0 si no está)
69a3a8  f7f732fb   bl   0x691a10            ; ← el despachador
69a3ac  0546       mov  r5,r0
```

Las cadenas que resuelve (`ldr r1,[pc]; add r1,pc`): `0x69A2E8` → `0xD53AEF «(FocusState, FocusType,
FocusWindow)»`, `0x69A2FA` → `0xD53B14 «(AviewTime, AviewType)»`, `0x69A350` → `0xD53B51 «(CapSS, CapF,
CapISO)»`, `0x69A362` → `0xD53B67 «(Size, Aspect)»`, `0x69A376` → `0xD53B76 «(AutoStrobeStatus,
AutoStrobeCaution)»`, `0x69A3CA` → `0xD53BC2 «PantiltInfo»`, y en el camino del id ausente
`0x69A262` → `0xCE7993 «Invalid ParamList»`.

### 1.2 El despachador: `tbh` de 62 casos sobre `id − 0x1200F001`

```
691a10  ae4b       ldr  r3,[pc,#0x2b8]      ; [0x691CCC] = 0xEDFF0FFF = −0x1200F001
691a12  2de9f043   push.w {r4,r5,r6,r7,r8,sb,lr}
691a1a  c318       adds r3,r0,r3             ; índice = id − 0x1200F001
691a1e  0c46       mov  r4,r1                ; el valor del id ausente
691a20  3d2b       cmp  r3,#0x3d              ; 62 casos (0..0x3D)
691a22  01f27e85   bhi.w 0x693522            ; fuera de rango: salida común
691a26  dfe813f0   tbh  [pc,r3,lsl #1]       ; tabla de 62 medias palabras en 0x691A2A
```

La tabla (medida, `[0x691A2A + 2·i]`) empieza `0x003e 0x0045 0x0049 0x004e 0x0056 …` y su entrada **22** es
`0x043f`, o sea destino `0x691A2A + 2·0x43F = 0x6922A8`. El id que produce el índice 22 es
`0x1200F001 + 22 = 0x1200F017`.

### 1.3 El caso 22 y la cola común de los ack

```
6922a8  47f23f50   movw r0,#0x753f          ; ← el id del aviso
6922ac  d249       ldr  r1,[pc,#0x348]      ; [0x6925F8] = 0x3100753F (categoría + id)
6922ae  0de4       b    0x691acc
691acc  2246       mov  r2,r4                ; 3.er argumento = el valor del id ausente
691ace  fef7fdfe   bl   0x6908cc
6908cc  2de9f041   push.w {r4,r5,r6,r7,r8,lr}
6908e0  4ff44451   mov.w r1,#0x3100          ; ObjMsg::ObjMsg(0x3100, id)
69090a  7db9       cbnz r5,0x69092c          ; r5 = el valor ⇒ 0xF000 si es 0, 0xF001 si no
69090c  4ff47041   mov.w r1,#0xf000
690914  4ef67ae3   blx  #0xdf00c            ; ParamStd_Template<int,7>(0xf000)
69091a  49f20251   movw r1,#0x9502
690922  4ff642e4   blx  #0xe01a8            ; ObjMsg::AddParam(0x9502, …)
69094c  fff78cff   bl   0x690868            ; envía
```

### 1.4 Quién llama al volcado de estado (y las dos entradas son del mismo objeto)

```
69c3b0  90b5       push {r4,r7,lr}
69c3b8  95f60bf6   bl   0x131fd2            ; el id del mensaje
69c3d2  4c4b       ldr  r3,[pc,#0x130]      ; 0x31008504 … y los demás del `switch`
69c3ec  0c28       cmp  r0,#0xc
69c3ee  7dd1       bne  0x69c4ec
69c3f0  58e0       b    0x69c4a4
69c4a4  2046       mov  r0,r4
69c4a6  fdf7adfe   bl   0x69a204            ; ← aquí se entra al volcado de estado
...
69c81a  fdf7f3bc   b.w  0x69a204            ; thunk virtual del volcado (tabla de métodos)
69c86a  fdf7c1bf   b.w  0x69a7f0            ; thunk virtual del filtro del CMP (el del 10-12)
```

La inversión de llamadas del `grafo.json` da **un** llamador directo del volcado (`0x69C3B0`@`0x69C4A6`) y
**cero** del filtro `0x69A7F0`; los dos thunks seguidos (`0x69C81A` y `0x69C86A`) explican el cero: son
métodos virtuales del mismo objeto, y por eso el «quién lo dispara» no se puede contestar por `bl`.

## 2. Qué corrige de los informes anteriores

| Afirmación anterior | Qué dicen los bytes |
|---|---|
| «el bloque `0x6922A8` es el respondedor del par `(0x3100,0x753F)` y falta saber quién lo dispara» (12-12 §6.4/§12.2) | El bloque **emite** el aviso con id `0x753F`; lo dispara el **volcado de estado** cuando el primer id ausente de la `ParamList` es `0x1200F017` (§1.1-§1.3) |
| «el emisor `0x66DF90` es el único productor de `(0x3100,0x753F)`» (10-12 §4.2) | Hay **dos** productores con el mismo par y distinto camino: `0x66DF90` (vía `bl 0x68d49c`, salida del proceso) y `0x6922A8` (vía `0x690868`, cola interna). El del 10-12 se buscaba por `movw #0x753f` y este no se veía como emisor (§12 del 12-12 ya lo corrigió) |
| «la guarda del bloque no se pudo fijar: el `tbh` da 6/62 destinos válidos al barrer bases» (12-12 §6.4 punto 2) | La base **no hay que barrerla**: el índice es `id − 0x1200F001` con la resta en el pool `0x691CCC` y el `tbh` en `0x691A26`; los 62 destinos son válidos (§1.2) |

## 3. Lo medido en QEMU

Motor con las palancas `207`/`208`/`209` (`qemu/build/qemu-system-arm`, sha256 `80bbf49e…`), una QEMU a la vez,
`sh scripts/agent/pesado.sh -m 4G`, ventanas de `0x40` B armadas por firma de la **imagen instalada** y pulso de
1500 ms. Todas las corridas con `--rtc-vivo` o con el asistente de primera vez, según se dice en la tabla.

| Corrida | NAND de partida | Ventanas | Qué pasó | Evidencia |
|---|---|---|---|---|
| `fb753f` | `build/emu435/fb753d/camara.nand` | 6 (5 armadas, `0x6908CC` no residente) | pantalla de disparo a los 42 s, **vigilante vencido** a 19,8 s y 83,2 s, `S2REQ` 0, 0 JPEG | `build/emu435/fb753f/{serie.json,vm/qemu.log}` |
| `ack753f-a` | `usb5` (sellada 4.35) | — | asistente completo, después `palanca` ×5 y pantalla a **máx 0**; `S2REQ` 0 | `build/emu435/ack753f-a/serie.jsonl` |
| `ack753f-b` | `diag750b/camara.nand` | 4 | pantalla a máx 0 todo el rato; `S2REQ` 0 | `build/emu435/ack753f-b/serie.json` |
| `ack753f-c` | `usb2` | 4 | pantalla de disparo a los 47 s, `S2REQ` 0, **vigilante vencido** | `build/emu435/ack753f-c/{serie.json,vm/qemu.log}` |
| `ack753f-d` | `usb2` | **0** (control) | asistente → `palanca` ×5 → pantalla a **máx 0** (medido con `screendump`), `S2REQ` 0 | `build/emu435/ack753f-d/serie.json` |
| `ack753f-e` | `usb5` (sellada 4.35) | 4 (las cuatro residentes) | asistente → `palanca` **sin pulsar** (`viva()` = sí) → 4 ventanas armadas → 1 pulso de 1500 ms → **`S2REQ` 0, `EXP_READY` 0, 0 JPEG**, `tramas_1d` 0, **vigilante vencido a 102,332 s** | `build/emu435/ack753f-e/{serie.json,serie.jsonl,watch-caliente.txt,ulog.txt,vm/qemu.log}` |

`ack753f-e` es la corrida más cercana y sus ajustes se leen de vuelta: `0x107020E = 01` (Focus Bracket ×3),
`0x107020F = 02` (paso Grueso), `0x107010E = 02` (sin autodisparador); `0x10708FF = 00000000` y `0x1070900 = 00`
(el periodo del tick y el REPEAT a cero, que es otro motivo para que no haya serie aunque haya ack). Las cuatro
ventanas contestaron «1 copia(s) residentes»; el pulso no produjo ni un `S2REQ high` en `vm/qemu.log`.

### 3.1 Por qué ninguna corrida vale para la pregunta de ejecución

* **Sin `S2REQ` no hay pulso**: el invitado no llegó a pedir la captura, así que no se puede afirmar nada de lo
  que se ejecuta «con el pulso» (ni a favor ni en contra).
* **Dos motivos medidos, no supuestos**: (a) el asistente de la NAND 4.35 deja al invitado en el **menú de
  cuadrícula** —`ocr "Linea de cuadricula Cuadric. cuadrada … Seleccionar @ Intro"` en el paso 10,
  `build/emu435/ack753f-e/serie.jsonl`—, donde `S2` no dispara; (b) con las ventanas armadas el **vigilante del
  SoC** vence (`cxd4115-wdt: watchdog expired at 102332 ms, 540 ms after the last restart … resetting system`,
  `ack753f-e/vm/qemu.log`) y el invitado reinicia justo cuando llega el pulso.
* **El control sin ventanas tampoco disparó** (`ack753f-d`): el camino del asistente deja el monitor apagado, o
  sea que el cero **no** es culpa de las ventanas.

### 3.2 D-43x otra vez: la pantalla «negra» y la palanca

`completa.negra()` mira la **media** (<8) y la pantalla de disparo tiene media 7,4 (max 221, 3,99 % de píxeles
> 40): la llama negra. El lazo de la palanca de `hasta_disparo` pulsaba `o` hasta cinco veces cuando la veía
negra, y `o` **apaga el monitor** (medido aquí: `screendump` con `media 0,0 max 0` en `ack753f-a`, `-b` y `-d`).
Corregido: el lazo mira `viva()` (max ≥ 100 y ≥ 1 % > 40) y **no pulsa** si ya hay imagen; en `ack753f-e` la
línea quedó `{"fase": "palanca", "intento": 1, "negra": false, "pulsada": false}`.

## 4. D-43au: la PA de la ventana cambia de dueño dentro de la corrida

En `ack753f-e`, con la ventana de `0x6922A8` armada en PA `0x8CABF2A8`:

```
112070 ms escritura pa=0x8cabf2a8 tam=4 valor=0xc412eb46 cpu=2 pc=0x3f01497c
112070 ms escritura pa=0x8cabf2ac tam=4 valor=0xbdf0c211 cpu=2 pc=0x3f01497c      (×16 palabras)
142584 ms escritura pa=0x8cabf2a8 tam=4 valor=0x46061e43 cpu=2 pc=0x3f005100
142584 ms escritura pa=0x8cabf2ac tam=4 valor=0xd90c2b01 cpu=2 pc=0x3f005100      (×16 palabras)
```

Ninguno de los dos bloques es el caso 22 (`47 f2 3f 50 d2 49 0d e4`): la página que al armar llevaba la firma
del módulo pasa a llevar código de otro dueño. Consecuencias, las dos medidas en la misma corrida:

* el **cero** de `0x6922A8`/`0x69A204`/`0x69A3A8` no prueba que no se ejecutaran: prueba que **esos bytes ya no
  eran la función**;
* el **sí** de `0x691A10` (18 «búsquedas» con `pc=0x60A0A38…0x60A0A42`, `delta=0x86AB4000`) **no** es el
  despachador: con `pa = 0x8CABEA10` y `va = 0x691A10`, una base de módulo sería `0x8CABEA10 − 0x86AB4000 −
  0x691A10 < 0`, imposible. Es un `pc` ajeno con el mismo desplazamiento de página.

El criterio `(pa − pc) % 0x1000 == 0` de la palanca `207` **solo** vale si el desplazamiento es el mismo en todas
las búsquedas de la ventana (como en la del consumidor de `build/emu435/fb753d`: 385 búsquedas, un solo `delta`).
`analiza_watch` guarda ahora `deltas` y `delta_unico`, y `ejecutada` no se declara sin esa condición.

## 5. Por qué no hay tres JPEG (ni un ack medido)

1. **El ack no está pedido por nadie y tampoco llega a pedirse**: para que `0x6922A8` emita hace falta que el
   volcado de estado corra **y** que el primer id ausente de la `ParamList` sea `0x1200F017` (§1). En el invitado
   los ids `0x1200F001..0x1200F016` tienen que **estar**; si falta uno anterior, el despachador emite `0x7501`
   (`0x1200F002`), `0x7509`, `0x7507`… y el `0x753f` no se emite nunca.
2. **Y de la serie, además, el periodo del tick**: `0x10708FF = 0x00000000` en la corrida (el del 10-12 era
   `0x00c8b2d3`), y el rearme (`bl 0x131F28` en `0x66DF4E`) vive dentro de la rama de éxito del CMP.
3. **Lo que no se puede hacer sin el dato** es HLEear la respuesta: el par `(0x3100,0x753F)` y su `0x9502` ya
   están en los bytes, pero **qué id falta** en la `ParamList` de la cámara es dato de ejecución y no está en
   ninguna imagen (§6).

## 6. Orden de solo lectura exacta

Con la cámara y sin escribir nada (ni RAM, ni MMIO, ni NVRAM, ni firma de la imagen):

```
# 1) ¿qué ids 0x1200F0xx tiene la ParamList en el instante de pulsar S2?
#    Con Focus Bracket = 3 (0x107020E = 01) y paso Grueso (0x107020F = 02), una pulsación de S2 y, en la misma
#    ventana de un segundo, la lista de params de la task de estado:
#    (a) los 62 ids del rango; (b) cuál es el PRIMERO que no está.  Se lee con la sonda del proyecto
#        (A6K_WATCH_CALIDA sobre el nodo, como la 0x109 de param_109.py) o con una lectura del objeto de
#        estado ya localizado; NO se escribe RAM.

# 2) ¿se entra al volcado de estado con esa pulsación?  Contador de impactos, no punto de ruptura:
#    VA de libObj 0x69A204 (volcado), 0x691A10 (despachador) y 0x6922A8 (caso 22).

# 3) si el primero que falta NO es 0x1200F017, anotar cuál es: su caso del tbh dice qué aviso emite
#    (0x1200F002 → 0x7501, 0x1200F004 → 0x7509, 0x1200F005 → 0x7507, 0x1200F006 → 0x750b, 0x1200F00A → 0x7511,
#    0x1200F00B → 0x7513, 0x1200F036 → 0x75ef, y el resto por la tabla de scripts/rea_753f/ack_753f.py).
```

Con (1) en la mano se puede decidir sin adivinar: o el modelo tiene que llevar los ids que la cámara tiene
(dato medido, palanca apagada por omisión y fila en `DIVERGENCIAS`), o el aviso del `0x753f` **no** es el que
rearma la serie y hay que buscar otro camino.

## 7. Cambios en el árbol, con su prueba

| Cambio | Por qué | Prueba |
|---|---|---|
| `scripts/rea_753f/ack_753f.py` (nuevo) | extrae y comprueba la cadena entera con bytes y `ok: true` | `test_la_cadena_del_ack_753f_esta_en_los_bytes_de_la_imagen_instalada` |
| `scripts/g57/serie_435.py`: 6 ventanas nuevas (`estado_0x69a204`, `llamada_0x69a3a8`, `notifica_0x691a10`, `ack753f_0x6922a8`, `cola_ack_0x691acc`, `ack_ctor_0x6908cc`) | son los sitios de la pregunta, con sus bytes | `test_las_ventanas_del_ack_753f_son_las_de_los_bytes_del_13_12`, `test_las_ventanas_son_las_de_la_pregunta_y_sus_desplazamientos` |
| `analiza_watch`: `deltas`/`delta_unico` (D-43au) | una página que cambia de dueño fabrica «búsquedas» | `test_una_busqueda_con_dos_desplazamientos_no_es_concluyente`, `test_una_busqueda_con_un_solo_desplazamiento_si_es_concluyente`, `test_una_lectura_del_arnes_no_cuenta_como_busqueda` |
| el lazo de la palanca de `hasta_disparo` usa `viva()` y no pulsa si hay imagen (D-43x) | `negra()` llamaba negra a la pantalla de disparo y `o` apagaba el monitor | cubierto por `test_la_espera_del_aviso_no_es_muda` y las seis líneas `palanca` de `ack753f-e` |
| `serie_435.py` guarda el `ulog` entero (`ulog.txt`) y las líneas con «param»/`1200` | el volcado loguea el id ausente en `0x69A24C`; con las seis últimas líneas se perdía | `ack753f-e/ulog.txt` (318 líneas) |

Verificación de esta sesión: `python3 -m pytest tests/g57 tests/emu -q` → **247 pasan, 3 omitidas**; `python3 -m
ruff check` sobre los ficheros tocados (`scripts/g57/serie_435.py`, `scripts/rea_753f/ack_753f.py`,
`tests/g57/test_serie_435.py`) → limpio, y el recuento global de `scripts tests` es **el mismo que en `HEAD`**
(1 023 errores previos, `git worktree` sobre `HEAD`: 1 023 antes y 1 023 después); `python3 scripts/audit/check_order.py`
→ «ORDEN: todo cumple» y `tests/test_order.py` 2/2.

## 8. Evidencia

| Qué | Ruta |
|---|---|
| La cadena entera en JSON (`ok: true`) | `reports/evidence/ack753f-20261213/cadena.json` |
| Corrida más cercana al pulso (4 ventanas, 1 pulso, `S2REQ` 0, vigilante vencido) | `build/emu435/ack753f-e/{serie.json,serie.jsonl,watch-caliente.txt,ulog.txt,vm/qemu.log}` |
| Reescrituras de la página de la ventana (D-43au) | `build/emu435/ack753f-e/watch-caliente.txt` (líneas de 112070 y 142584 ms) |
| Control sin ventanas (pantalla a máx 0 tras la palanca) | `build/emu435/ack753f-d/serie.json` |
| Las otras cuatro corridas | `build/emu435/{fb753f,ack753f-a,ack753f-b,ack753f-c}/` |
| Bytes de la imagen instalada | `build/cfw435/stage/files/lib/libObj.so` (`21263ac6…`): `0x69A22E`, `0x69A444`, `0x69A448`, `0x691A10`, `0x691A26`, `0x691A2A`, `0x691CCC`, `0x6922A8`, `0x691ACC`, `0x6908CC`, `0x690868`, `0x69C4A6`, `0x69C81A` |
| Divergencias | `../auditoria-427-codex/docs/emu/DIVERGENCIAS.md` D-43au (nueva), D-43x (corregida en el arnés) |
