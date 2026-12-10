# Focus Bracket en QEMU: el CMP `0x66DE94`, el emisor de `(0x3100,0x753F)` y el eslabón que se pierde

10-12-2026, sin cámara física, sin push. Continúa la tanda de bytes del 12-12
([rea-datos-pendientes-20261212](rea-datos-pendientes-20261212.md) §1-§2 y
[focus-bracket-consumidor-750a-20261212](focus-bracket-consumidor-750a-20261212.md)) y responde, con la palanca
`207` del modelo, las tres preguntas que quedaban abiertas. Corrige **D-43ao** y abre **D-43ap**, **D-43aq** y
**D-43ar** en `../auditoria-427-codex/docs/emu/DIVERGENCIAS.md`.

Máquina completa (`work/auditoria-427-codex/scripts/emu/{completa,camara}.py`), motor `~/.cache/a6000-emu/completo`
(parches `207`/`208`/`209`), NAND **con el CFW 4.35 instalado** y su `libObj` con la cueva de `focus_bracket_serie`
(`build/cfw435/stage/files/lib/libObj.so`, sha256 `21263ac6…`) como fuente de las firmas de las ventanas.

## Resultado en siete líneas

1. **`0x750A` sí tiene consumidor y el consumidor corre** — con una toma hecha, `0x989A54` (libObj) hace
   `GetCategoryId()==0x3100 && GetMessageId()==0x750a` (`0x989A6C` `b4 f5 44 5f`, `0x989A74` `47 f2 0a 53`) y en el
   modelo **se ejecuta**: 385 búsquedas de instrucción en `build/emu435/fb753d` (PA `0x89156a54`, PC
   `0x06390a54`, `ms=40830`). Pero **solo en el arranque**: no una sola vez después del pulso.
2. **El mensaje que el pulso pide (`0x3100:0x750a`) no vuelve al consumidor**: `0x67B4B0` lo cierra con
   `bl 0x132374` → `0x131BCC` (empaqueta) → `0x13228C` → `0xb.w 0xde480` = `setBlogData` (trampolín
   `bx pc`+stub `PLT` en `0xde480`/`0xde484`, GOT `0x102db38`). Sale del proceso; nadie lo mete en la cadena
   `0x989DCC` → `0x989A54`.
3. **El emisor de `(0x3100,0x753F)` es el propio manejador del CMP**, `0x66DF90` (`47 f2 3f 53`), y **no se ejecuta
   nunca en el modelo**: 0 búsquedas en la ventana de `0x66DF90` con un pulso que sí hizo su toma (`S2REQ` 1,
   `EXP_READY` 1, `DSC03049.JPG`).
4. **Tampoco se ejecuta el manejador `0x66DE44` ni su llamador**: 0 búsquedas en `0x66DE74` (que cubre
   `movw r1,#0x9502`, el `bl 0x449EE8` y el `cmp.w r2,#0xf000` de `0x66DE94`), 0 en `0x66DF10` (la rama de éxito)
   y 0 en `0x69A7F0` (el que arma el filtro y llama al manejador en `0x69A810`). El CMP **no llega ni a
   evaluarse**.
5. **`0x753F` está solo 3 veces en todo el `/usr`, las tres en `libObj`** (`0x66DF90` `r3`, `0x6922A8` `r0`,
   `0x69A800` `r3`) y **ninguna construye una respuesta**: nadie hace `AddParam(0x9502, …)` sobre un mensaje con
   id `0x753F`. El que contesta (`0x9502 = 0xF000`) **no está en la imagen**.
6. **Por eso la serie no encadena**: el tick solo se rearma en `0x66DF4E` (`bl 0x131F28`), que vive en la rama de
   éxito del CMP; sin respuesta no hay tick, y sin tick no hay segunda toma (`1 pulso = 1 JPEG`, medido otra vez).
7. **Dos artefactos de instrumento, medidos y corregidos en el arnés**: (a) la ventana `207` sobre código **caliente**
   (`0x132374`, 961 llamadas) deja el pulso en `S2REQ` 0 (`build/emu435/fb753c`) — y sobre `0x131F28` igual;
   (b) la NAND por omisión de `serie_435.py` (`build/emu435/usb/escalera.nand`) **no trae el CFW**: 982 secciones
   frente a 1033 de la del CFW (`build/emu435/usb5`). Con (a) y (b) arreglados la corrida vuelve a disparar.

## 1. Qué se midió y con qué ventana

Palanca `207` (`qom-set /machine watch-calida FICHERO:OFF:TAM:LECTURAS`): busca la firma de 64 B **en la DDR**, la
solapa con la ventana de `199` sobre cada copia residente y anota cada acceso con CPU y PC. Una **búsqueda de
instrucción** es una lectura de ≤4 B por una CPU con el mismo desplazamiento de página que la PA leída
(`(pa − pc) % 0x1000 == 0`), que es el criterio ya fijado en `scripts/g57/serie_435.py` (D-43w: la base del módulo no
se deduce).

Las firmas son las de la **imagen instalada** (`build/cfw435/stage/files/lib/libObj.so`); para `av-cam` la ventana
de la codificación pasa a `0x385F6C` por `firma_avcam.ventana_codifica()`, porque el CFW reescribe los 4 B de
`0x385F68` (D-43ae / EMU-AVCAM-FIRMA-207).

| Ventana | VA | Qué cubre | Bytes de control |
|---|---|---|---|
| `handler_0x66de74` | `0x66DE74` | `movw r1,#0x9502`, `bl 0x449EE8`, **`cmp.w r2,#0xf000`** (`0x66DE94`) | `49 f2 02 51` · `b2 f5 70 4f` |
| `respuesta_0x66df10` | `0x66DF10` | la rama «éxito» del CMP (y `0x66DF4E`, el sitio que parchea la cueva) | `d4 f8 b4 21` |
| `emite753f_0x66df90` | `0x66DF90` | **el único emisor de `(0x3100,0x753F)`** | `47 f2 3f 53` + `1f f0 82 fa` (`bl 0x68d49c`) |
| `filtro_0x69a7f0` | `0x69A7F0` | arma el filtro `(0x3100,0x753f)` y llama al manejador (`bl 0x66DE44` en `0x69A810`) | `90 b5 83 b0` · `47 f2 3f 53` |
| `consumidor_0x989a54` | `0x989A54` | el consumidor de `0x3100:0x750a` (D-43ao) | `b4 f5 44 5f` · `47 f2 0a 53` |
| `despacho_0x989dcc` | `0x989DCC` | la cadena que llama a `0x989A54` (`bl 0x989a54` en `0x989DDE`) | `ff f7 39 fe` |
| `envia_0x132374` | `0x132374` | empaqueta (`bl 0x131BCC`) y manda (`bl 0x13228C`) | `b0 b5 8e b0` |
| `rearme_0x131f28` | `0x131F28` | el rearme del tick que parchea la cueva (`bl` desde `0x66DF4E`) | `2d e9 f0 41` |
| `cueva_0x264ed8` | `0x264ED8` | la cueva de `focus_bracket_serie` (solo corre en la rama de éxito) | `7e 46 04 3e` |

Cada firma es **única en su fichero** y todas se arman con **una** copia residente; en la misma corrida la única
ventana que se pudo contrastar contra su ejecución (la del consumidor) cayó justo en la copia que corre
(`pc = 0x06390a54` para `pa = 0x89156a54`), así que las demás ventanas miran el mapeo y no una copia de fichero.

## 2. La corrida buena: `build/emu435/fb753d`

`python3 scripts/g57/serie_435.py build/emu435/fb753d --rtc-vivo --arma --ventanas
handler_0x66de74,respuesta_0x66df10,emite753f_0x66df90,filtro_0x69a7f0,consumidor_0x989a54 --pulsos 1 --spc-ms 1500`.

| Medida | Valor | Dónde |
|---|---|---|
| tomas | **1** `S2REQ high`, 1 `EXP_READY high`, `DCIM/10140102/DSC03049.JPG` a los 3,0 s | `serie.json → disparos`, `jpegs` |
| ajustes leídos de vuelta | `0x107020E=01`, `0x107020F=02`, `0x107010E=02`, `0x10708FF=00c8b2c4`, `0x1070900=00` | `serie.json → ajustes_antes_del_disparo/despues` |
| `handler_0x66de74` | **0 búsquedas** (16 lecturas, todas de `pmemsave`) | `serie.json → watch` |
| `respuesta_0x66df10` | **0 búsquedas** | ídem |
| `emite753f_0x66df90` | **0 búsquedas** | ídem |
| `filtro_0x69a7f0` | **0 búsquedas** | ídem |
| `consumidor_0x989a54` | **385 búsquedas**, todas a `ms=40830`, PA `0x89156a54`, PC `0x06390a54`, `cpu=1` | ídem + `watch-caliente.txt` |
| celda de la cueva | 1 copia residente (base `0x8F5E…`), `tomas 0 / n 0 / impactos 0 / fines 0` | `serie.json → celda` |

Lectura: **con una toma hecha, el único de los cinco sitios que se ejecuta es el consumidor del `0x750a`, y lo hizo
en el arranque** (`ms=40830`, un solo instante, 385 lecturas seguidas = el barrido de mensajes de inicialización).
El manejador del CMP, su rama de éxito, el emisor de `0x753F` y el llamador del manejador **no se ejecutan ni una
vez**. La celda de la cueva sigue a cero porque `0x264F80` se llama desde `0x66DF4E`, dentro de la rama de éxito.

## 3. Por qué la primera pasada de ventanas no valía (y cómo se detectó)

| Corrida | Ventanas | `S2REQ` | JPEG | Qué pasó |
|---|---|---|---|---|
| `build/emu435/fb753a` | 4 | 0 | 0 | el asistente de primera vez dejó la pantalla negra (`ocr "P"`); **no vale** |
| `build/emu435/fb753c` | 6 (con `envia_0x132374` y `rearme_0x131f28`) | **0** | 0 | el pulso no disparó: esas dos ventanas caen en código **calentísimo** (`0x132374` tiene 961 `bl` en `libObj`, `0x131F28` 16) y cada acceso pasa por E/S del modelo |
| `build/emu435/fb753e` | 6 + `--rearma-todos` | **0** | 0 | doce solapes en el mismo arranque: el invitado pierde los plazos del enlace CAIF |
| **`build/emu435/fb753d`** | 5 frías | **1** | **1** | la corrida buena |

Regla que sale de aquí (**D-43ap**): una ventana `207` solo es lícita sobre código que corre **pocas veces por
pulso**. `0x132374` (que era la pieza que se quería para «¿sale el paquete?») queda **descartada como ventana**: su
efecto se lee en los bytes (`0x66DF90` es un `movw r3,#0x753f` seguido de `bl 0x68d49c` → `0x132374`).

## 4. Los tres eslabones, con PC y bytes

### 4.1 ¿Se ejecuta `0x989A54` al recibir el mensaje? — **no**

El consumidor corre (arriba), pero **nunca con el mensaje del pulso**. La razón está en el emisor: `0x67B4B0`
construye el mensaje con `AddParam(0x9836)` y lo cierra con `bl 0x132374`
(`0x131BCC` → `0x13228C` → `b.w 0xde480`), que es la **vía de salida** (paquete `{len, [2]=4, [3]=1, [4..5]=0x18f,
payload={0x3100,0x753f|0x750a,…}}` y `setBlogData`). El receptor de dentro (`0x989DCC` → `bl 0x989a54`) no se toca.
Es decir: **el eslabón que se pierde no es el consumidor, es el regreso**.

### 4.2 ¿Quién emite `(0x3100,0x753F)` y cuándo? — **el propio manejador, y en el modelo nunca**

`0x66DE44` (`.ARM.exidx` `0x66DE44..0x66DFF4`) sale por `0x66DF7E` en **todas** sus ramas y allí hace
`movw r1,#0x18f` (`40 f2 8f 11`), `mov.w r2,#0x3100` (`4f f4 44 52`), `movw r3,#0x753f` (`47 f2 3f 53`) y
`bl 0x68d49c` (op=4 → `0x132374` → paquete → `0x13228c` → `setBlogData`); después `bl 0x68d2cc` con `0x193` (el
reintento). Su **única** entrada es `0x69A810`, dentro de `0x69A7F0`, que arma un filtro
`0x44A284(&filtro, [this+0x14], 0x3100, 0x753f)` y se lo pasa. Y `0x69A7F0` no tiene ni un `bl` en contra: solo lo
alcanza un `b.w` desde el **thunk de tabla virtual** `0x69C86A` (`fdf7c1bf`), hermano de otros 20 thunks
`pop {r4,r5,r7,lr}; b.w …`. Es decir: **el manejador se invoca como método virtual de un objeto, disparado por la
recepción de un mensaje con id `0x753F`** (el objeto se suscribe a ese id en `0x6922A8`: `movw r0,#0x753f` `47 f2 3f 50`,
`ldr r1,[pc,#0x348]`, `b 0x691acc`). Con un pulso, ese método vale **0 búsquedas**.

### 4.3 ¿Qué falta para que el CMP vea la respuesta? — **quien contesta no está en la imagen**

| Pregunta | Respuesta | Evidencia |
|---|---|---|
| ¿Quién escribe `0x9502 = 0xF000`? | los constructores de respuesta de `libObj` (`mov.w r1,#0xf000` `4f f4 70 41` + `ParamStd_Template<int,7>` + `AddParam(0x9502,…)`) | `0x4D41A8`, `0x4D41B0`, `0x4D41B6`, `0x4D41BE` |
| ¿Alguno de ellos con id `0x753F`? | **no**: `0x753F` aparece 3 veces en todo el `/usr` (las tres en `libObj`) y ninguna en un constructor de respuesta | barrido `47 f2 3f 5X` sobre 731 ficheros |
| ¿Y el `0x750A`? | tiene consumidor (`0x989A54`) y **también se va por la vía de salida**, no a ese consumidor | §4.1 |
| ¿Quién arranca el ciclo? | el mismo manejador: en la cámara el objeto se suscribe a `0x753F` y el que lo publica es su par, no él | `0x6922A8` + `0x69A7F0` |

Conclusión: **la respuesta `0x9502=0xF000` la produce un par que no está en la imagen** (`/usr` de la 3.21, 731
ficheros) y, además, en el modelo **no se ejecuta ni el que la pide**: el método virtual `0x69A7F0` no se invoca con
un pulso. Las dos cosas son la misma: sin el par no hay mensaje `0x753F` que despachar, y sin despacho no hay
manejador, ni CMP, ni rearme del tick.

## 5. Estado de la serie de 3 (criterio de cierre de la tarea)

* **No se consiguen tres JPEG ni las tramas `0x1D`** en esta sesión, y **no por el modelo ni por el arnés**: la
  cadena de la serie depende de `0x66DF4E` (el `bl 0x131F28` que la cueva de `focus_bracket_serie` sustituye), que
  vive **dentro de la rama de éxito del CMP**, y esa rama no se alcanza sin el par. Cualquier HLE de la respuesta
  sería inventar el respondedor **y** el despacho de un mensaje que hoy no existe (nadie construye un `ObjMsg` con
  id `0x753F` y `0x9502`).
* Lo que **sí** queda medido y sirve: un pulso con `Focus Bracket = 3` y paso `Grueso` da **una** toma
  (`build/emu435/fb753d`: `S2REQ` 1, `EXP_READY` 1, `DSC03049.JPG`), los ajustes se leen de vuelta, y **0 tramas
  `0x1D`** — coherente con D-43g: la etapa de codificación de `av-cam` no llega a pedir el paso de enfoque porque
  solo hay una toma (la ventana de la codificación queda armada y lista con la firma correcta, `0x385F6C`).
* La celda de la cueva queda en `tomas 0 / N 0 / impactos 0 / fines 0` (1 copia residente, base `0x8F5E…`): la
  cueva **no** corre. Es la prueba externa de que la rama no llega.

### 5.1 Orden de solo lectura para cerrar el eslabón (no se puede sacar de los bytes)

Lo que falta es de **ejecución real**: quién publica `(0x3100,0x753F)` y con qué `0x9502`. Dos lecturas, en este
orden, con la cámara y sin escribir nada:

```
# 1) ¿existe el par dentro de la cámara? (descartar que el /usr de la 4.34/4.35 traiga otro libObj/libsdcom)
sha256sum /usr/lib/libObj.so /usr/lib/libsdcom.so /usr/lib/libScalarDaemon.so
cp /usr/lib/libsdcom.so /usr/lib/libScalarDaemon.so /mnt/sd/          # solo lectura de /usr

# 2) con Focus Bracket = 3 (0x107020E=01) y paso Grueso (0x107020F=02), una pulsación de S2 y la traza
#    del mensaje que llega a libObj 0x66DE74 con el parámetro 0x9502:
#    a) el `ObjMsg` que entra en la cadena del objeto (misma técnica de la sonda A6K_WATCH_CALIDA, sin
#       gdbstub): 4 B en el parámetro 0x9502 del mensaje que recibe 0x66DE74, y el id/categoría del mensaje;
#    b) quién lo publica: punto de ruptura en la VA de `0x69A7F0` (o contador de impactos) durante el pulso.
#    NO escribir RAM, MMIO, firmware ni NVRAM.
```

Sin (1) y (2), lo que el emulador puede demostrar es lo de arriba: **el pulso emite el pedido de captura, hace una
toma y la cadena de la serie no arranca porque nadie contesta `0x9502`**.

## 6. Cambios en el árbol (con su prueba)

| Cambio | Por qué | Prueba |
|---|---|---|
| `scripts/g57/serie_435.py`: 8 ventanas nuevas (`handler_0x66de74`, `respuesta_0x66df10`, `emite753f_0x66df90`, `filtro_0x69a7f0`, `consumidor_0x989a54`, `despacho_0x989dcc`, `envia_0x132374`, `rearme_0x131f28`) | son los sitios de la pregunta, con sus bytes | `test_las_ventanas_del_cmp_son_las_de_los_bytes_del_12_12`, `test_las_ventanas_son_las_de_la_pregunta_y_sus_desplazamientos` |
| la ventana de `av-cam` pasa a `firma_avcam.ventana_codifica()` (`0x385F6C`) | la firma de fábrica de `0x385F68` la reescribe el CFW (D-43ae) | `test_las_ventanas_cubren_emisor_tick_y_codificacion`, `test_firma_avcam.py` |
| `LECTURAS = 4000` (tope de lecturas por ventana) | el `pmemsave` de `busca_celda` gasta el tope: con 96 la ventana del consumidor se cortó en 64 (`fb753c`) | `test_el_tope_de_lecturas_de_la_ventana_no_se_lo_come_el_arnes` |
| `--rearma-todos` | D-43aa: la página de una función que no ha corrido no está residente al armar; rearma **todas** y da pulso de control | `test_el_rearme_completo_es_un_argumento_y_rearma_todas` |
| `NAND_435 = build/emu435/usb5/escalera.nand` | `usb` arranca de fábrica (982 secciones); solo `usb5` da 1033 y deja la cueva residente | `test_la_nand_por_omision_es_la_del_cfw_435` |

## 7. Evidencia

| Qué | Ruta |
|---|---|
| Corrida buena (1 toma, 5 ventanas frías, 0 búsquedas en CMP/emisor/llamador) | `build/emu435/fb753d/{serie.json,serie.jsonl,watch-caliente.txt,vm/qemu.log}` |
| Ventana del consumidor: PA/PC y `ms` de las 385 búsquedas | `build/emu435/fb753d/serie.json → watch.consumidor_0x989a54` · `watch-caliente.txt` |
| Corrida con las ventanas calientes (pulso muerto, `S2REQ` 0) | `build/emu435/fb753c/serie.json` |
| Rearme doble (12 solapes, `S2REQ` 0) | `build/emu435/fb753e/serie.json` |
| Corrida del asistente que dejó la pantalla negra | `build/emu435/fb753a/serie.jsonl` |
| Secciones de `LD3` por NAND (`usb` 982, `usb2` 1006, `usb3` 1006, `usb5` 1033) | `/tmp/secciones.out` · `build/emu435/{usb,usb2,usb3,usb5}/escalera.nand` |
| Cueva residente con la NAND del CFW (1 copia) | `build/emu435/fb753c/serie.json → celda.copias` |
| Bytes de los 3 sitios de `0x753F` y del CMP | `build/cfw435/stage/files/lib/libObj.so` (`0x66DE94`, `0x66DF90`, `0x6922A8`, `0x69A800`) |
| La vía de salida (`setBlogData`) | `libObj.so` `0x13228C`, `0xde480`/`0xde484` (GOT `0x102db38`) |
| Divergencias | `../auditoria-427-codex/docs/emu/DIVERGENCIAS.md` D-43ao (corregida), D-43ap, D-43aq, D-43ar |
