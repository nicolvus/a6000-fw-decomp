# De-squeeze en cámara para el vídeo OpenGate: la respuesta es **no** (04-12-2026)

**Pregunta de esta vuelta:** ¿algún modo de fábrica usa lienzo mayor que el destino en `RcResize` (barras)?
**Respuesta: no.** Ningún modo de fábrica localizado usa un lienzo mayor que la imagen, y el módulo **prohíbe
por contrato** el único relleno que nos interesaría en vertical:

- `RcResize` exige que **el alto del lienzo sea igual al del destino** (`cmp sl, sb` en `0x43948656`, con
  `sl = [cfg+0x26]`, `sb = [cfg+0x36]`) y que el **desplazamiento vertical sea cero** (`[cfg+0x2a]`, `0x43948652`);
  su mensaje de error lo dice con todas las letras: `[RC][ERROR]     canvas y != target` (`0x43ce1fc0`).
  ⇒ **letterbox (barras arriba/abajo) es imposible en este módulo.**
- Lo único que el módulo sí permite es el **relleno horizontal** (lienzo más ancho que el destino, con
  `canvas x` alineado a 64: `[RC][ERROR]     canvas x %d (64 pixels alignment)`, `0x43ce200a`).
- El **codificador** acepta lienzo mayor que la imagen en los dos ejes (`canvas_w ≥ valid_offset_x + picture_w`,
  `0x4391cfca`; `canvas_h ≥ valid_offset_y + picture_h`, `0x4391cfde`), pero los dos inicializadores de fábrica
  de esa configuración ponen los desplazamientos a **cero** (`0x43920d86`/`0x43920db8` y `0x4391df18`/`0x4391df34`),
  y el packing de vídeo no usa offsets: es alineación de DMA, no barras.

Con eso, el pillarbox 1620×1080 **pasaría** la validación del módulo (1080 == 1080, desplazamiento vertical 0),
pero **nadie de fábrica rellena la zona fuera del destino**: el único paso de relleno que existe
(`FillResizeHV_RC`, mensaje en `0x43ca0059`, código del camino de foto en `0x43785xxx`) es del *still*, no del
vídeo. Un parche así podría dejar el fotograma anterior en las barras laterales, que se vería como una cámara
colgada.

**Y el relleno sí existe, pero no en vídeo** (§2.4): hay un módulo `RcFill` (`src/RcFill.cpp`, `rcct_Fill`/`rcrt_Fill`)
con color YUV en el parámetro (`+0x40/+0x41/+0x42`), y la foto lo usa en la etapa `FillResizeHV_RC` (`0x43785424` →
`0x439418c0` → `0x43945944`). Pero actúa sobre el **búfer YC registrado en la unidad RC**, no sobre un puntero que se
le pase, y la unidad del escalador de vídeo es otra familia (`0x43a06xxx`/`0x43b76xxx`) cuya configuración
(`0x43b6f040`) no tiene color: no hay forma de llamarlo para el lienzo del codificador. **No se entrega ninguna fila
de menú**; quedan el punto exacto y los valores para probarlo en cámara (§6) y **17 pruebas** que fijan los muros
por bytes.

**Corrección de la entrega anterior (importante).** El informe del 04-12 citaba `0x43948338` como «validador del
escalador (canvas ≥ target + valid)» y daba offsets de `canvas/valid/target` en `+0x24…+0x36`. Es **falso**:
`0x43948338` es `rcct_RcNormalizeDistParam` (así se llama en su propio mensaje de error, `0x43ce167f`), del camino
de corrección de distorsión, y la tabla de offsets salía de leerlo como si fuera el resize. El control real de
`RcResize` es `0x43948476` y es el que manda en este informe. La geometría de §1 no cambia (venía de medidas de
cámara, no de ese código).

## 1. La geometría: el contenido es 3:2 (y por qué 1920×889 estaría mal)

Datos medidos (proyecto externo, cámara real, `av-cam` 3.21):

| Ajuste | Ventana de vídeo | Aspecto | Lectura |
|---|---|---|---|
| De fábrica | 1996×1122 | 1,78 | 16:9 con píxel cuadrado (el modo de vídeo lee 1996×1124) |
| **A1 sola** | **1686×1124** | **1,50** | la rama 3:2 del aspecto recorta **el área 3:2** de la lectura de vídeo |
| C2 sola | 1727×675 | 2,56 | modo 3 (2000×800) con la lógica 16:9 |
| **C2 + A1** | **1727×800** | **2,16** | la **misma área 3:2** de A1, pero leída en modo 0x03 |

El área que recorta A1 (1686 de 1996 = 84,5 %) es la misma que recorta C2+A1 (1727 de 2000 = 86,4 %, mismo
redondeo). Si esa área es 3:2 —y A1 sola lo demuestra: 1686×1124 = 1,50 con píxel cuadrado—, en modo 0x03 la
misma área se guarda en **1727×800 con píxel no cuadrado** (factor 1727/800 ÷ 1,5 = **1,44**). Por eso el
codificador, al estirar 1727×800 a 1920×1080, **aplasta**: la imagen correcta a 1080 de alto es **1620×1080**,
que es el desqueeze que midió el proyecto externo.

Consecuencia: un **letterbox 1920×889** mantendría el 2,16:1 (gente un 40 % más ancha). Lo correcto es
**pillarbox 1620×1080** (barras de 150 px) o un **raster 1440×960**; las dos dan 3:2 exacto. Y como se ve en §2,
el letterbox además está prohibido por el módulo.

## 2. La pregunta decisiva: configuraciones de fábrica con lienzo > destino

### 2.1 Lo que comprueba el control de `RcResize` (`0x43948476`)

```
0x439484f0  ldrh.w sb, [r1, #0x36]      ; alto del destino
0x43948556  ldrh.w sl, [r4, #0x26]      ; alto del lienzo
...
0x43948652  ldrh r7, [r4, #0x2a]        ; desplazamiento vertical
0x43948654  cbnz r7, error
0x43948656  cmp  sl, sb
0x43948658  beq  ok                     ; sólo pasa si lienzo y destino tienen el mismo alto
```

y sus mensajes (`0x43ce1ec1`, `0x43ce1fc0`, `0x43ce200a`):

```
[RC][ERROR]     canvas(%d,%d) , valid(%d,%d), target(%d,%d)
[RC][ERROR]     canvas y != target
[RC][ERROR]     canvas x %d (64 pixels alignment)
```

Es decir: **el alto no se puede rellenar** y el ancho del lienzo va alineado a 64. La colocación del destino en el
lienzo la hace `0x43b76ef0` (lienzo en `[obj+4]/[obj+6]`, destino en `[obj+0x86]/[obj+0x88]`, ventana fuente en
`[obj+0x1a8…0x1ae]`, y escribe `[obj+0x1a0/+0x1a2]` y `[obj+0x1a4/+0x1a6]`), y el serializador por unidad es
`0x43b6f040` (paso `0x34`, destino en `[cfg+0x30…0x36]`).

### 2.2 Lo que admite el codificador (`0x4391cf80`)

```
0x4391cf8c  ands r5, r5, #0x3f        ; lienzo múltiplo de 64 (o de 16 si el flag [+0x84] es 0, 0x4391cfa6)
0x4391cfca  canvas_w [0x74] ≥ offset_x [0x6c] + picture_w [0x7c]
0x4391cfde  canvas_h [0x78] ≥ offset_y [0x70] + picture_h [0x80]
```

con los mensajes `CANVAS WIDTH MUST BE LARGER THAN VALID_HORIZONTAL_OFFSET + INPUT_PICTURE_WIDTH` (`0x43cda5ee`)
y `CANVAS HEIGHT MUST BE LARGER THAN VALID_VERTICAL_OFFSET + INPUT_PICTURE_HEIGHT` (`0x43cda63d`). El *modelo*
admite relleno; otra cosa es que se use.

### 2.3 El barrido: ningún caso de fábrica

| Qué se barrió | Dónde | Resultado |
|---|---|---|
| Contrato de `RcResize` | `0x43948476` | alto lienzo == alto destino y offset y == 0: **vertical prohibido**; horizontal permitido |
| Inicializador A del codificador | `0x43920d70` | pone a 0 `+0x6c`, `+0x70`, `+0x74`… (`0x43920db8`–`0x43920dc0`) |
| Inicializador B del codificador | `0x4391df10` | `+0x6c` a 0 (`0x4391df34`), `+0x78`/`+0x7c`/`+0x80` a 0 |
| Tabla de formatos de vídeo | `0x43b96e30` | 1920×1080, 1600×1080, 1440×1080, 1472×1080, 1280×720, 768×480/720×480, 768×576/720×576, 640×480: **un solo tamaño por entrada, sin offsets**; ningún 3:2 de HD |
| Selector de raster | `0x436124b8` | cinco rasters exactos, todos lienzo == imagen |
| La vía 3:2 del sensor (A1) | `0x4354ab06` | es un **recorte de sensor** antes del escalador (1686×1124), y luego el destino es el lienzo completo 1920×1080 |
| Relleno de barras | `FillResizeHV_RC` (`0x43ca0059`, código en `0x43785xxx`) | existe en el **camino de foto**; no se ha encontrado en el de vídeo |

**No hay ningún caso de fábrica con lienzo > destino en el camino de vídeo.** No es que no lo hayamos encontrado
por poco: el módulo rechaza el vertical por código, y los dos inicializadores que conocemos del codificador dejan
los offsets a cero. Por eso el parche de pillarbox sería *legal pero no ejercitado*, y el relleno de las barras
laterales no está probado.

### 2.4 El relleno: existe (`RcFill`), pero no llega al camino de vídeo

Buscado a fondo el `FillResizeHV_RC` que quedó apuntado:

| Pieza | Dónde | Qué es |
|---|---|---|
| Módulo de relleno | `src/RcFill.cpp` (`0x43ce1d1f`), `rcct_Fill`/`rcrt_Fill` (`0x43ce178a`/`0x43ce1775`), colas `FillSeqCt`/`FillReqRt` (`0x43ce1ab1`/`0x43ce1abb`) | el comando de relleno del circuito RC, hermano de `RcResize` |
| Color | `SetFillColorYUV` (`0x43c7dafc`), `ModuleFillBlackBand` (`0x43c7ae8c`) | color YUV y modo «banda negra» |
| Llamada de foto | `0x43785424`, etapa `FillResizeHV_RC` (mensaje `0x43ca0059`) → `0x439418c0` → `0x43945944` → `0x43b50184` | construye el parámetro y ejecuta |
| Otros dos llamantes | `0x4369ada6` y `0x436b6c72` | el mismo parámetro con color |
| VDF | `[VDF]rcct_Fill NG(0x%x)` (`0x43c8a653`) | el motor de visualización también rellena |
| JPEG | `ModuleJpegFill`, `WrapJpegFill`, `[dda_jpg_fill]` | el camino JPEG |

**El parámetro** (en `sp+0xdc` de `0x43785424`; llamada en `0x43785622`) lleva:
`+0x24/+0x26` canvas w/h, `+0x28/+0x2a` valid w/h, `+0x2c/+0x2e` valid x/y, `+0x30…+0x36` target x/y/w/h y
**`+0x40/+0x41/+0x42` = Y, Cb, Cr** (en `0x437854bc`…`0x437854d4` se copian desde el objeto de imagen,
`+0xb0…+0xb2`). Es exactamente la geometría del pillarbox, con color.

**Sobre qué búfer actúa**: no recibe un puntero. La llamada es `rcct_Fill(unit_u8, param, flag)`; dentro,
`0x439422b8(unit)` resuelve la **unidad RC** y `0x43b514c4`/`0x43b4fa4e` su **búfer YC registrado**. Es decir:
el relleno pinta el búfer que la unidad tiene abierto, no un puntero que le pasemos.

**Por qué no vale para el vídeo**: el escalador de vídeo es otra familia de objetos (`0x43a06xxx` de módulo y
`0x43b76xxx` de unidad). Su configuración por unidad (`0x43b6f040`, recorrido `0x43b6ef74`…`0x43b6f0cc`) lleva
canvas, valid, target (`+0x30…+0x36`) y flags (`+0x38/+0x39/+0x3a`), y **ningún campo de color**; y su commit es
una **interfaz virtual** en `[obj+0xb4]` (llamada indirecta en `0x43a06b1a`), con el búfer del lienzo gestionado
por el pipeline de vídeo (VDF/VIDENC). `rcct_Fill` no aparece ni en el serializador ni en el commit del vídeo:
sólo en foto, VDF y JPEG.

**Respuestas a las tres preguntas:** (1) el llamante de foto es `0x43785424` y el relleno es general, con color en
el parámetro, sobre el búfer YC de la unidad (no un puntero de CPU); (2) **no** se puede invocar para el lienzo del
codificador: la unidad de vídeo no registra búfer en esa API y su configuración no tiene color; (3) no aplica.
⇒ (4) **negativo**, con la obra del 1440×960 contada en §3.

## 3. Vía 2 — raster 3:2 nativo (1440×960): qué obra es

Lo que acepta el validador `FUN_4391c540` (bytes en `0x4391c540`…`0x4391c690`):

- ancho de **entrada** `[cfg+0x6c]` ∈ **{640, 800, 1280, 1440, 1920}** (`0x4391c562`…`0x4391c57e`);
- si la **salida** es 1920 (`0x4391c596`), el alto de salida tiene que ser **1080** (`0x4391c5fc`) o **540** si es
  entrelazado (`0x4391c5d2`);
- con **cualquier otro ancho** exige **salida == entrada** en ancho (`0x4391c59c`) y en alto (`0x4391c5b8`).

No existe la configuración 1440×960 en `FUN_436124b8` (compara contra cinco rasters exactos) ni el descriptor en la
tabla de formatos (el único 3:2 es 720×480, DV).

**La obra, punto por punto** (para que no se confunda con un parche):

| # | Punto | Qué hay que hacer | Tipo |
|---|---|---|---|
| 1 | Selector `FUN_436124b8` (`0x436124b8`), 3 llamantes: `0x43613280`, `0x43614420`, `0x436145f4` | añadir el caso 1440×960 y su id de formato (hoy 5 rasters: 1920×1080/1440×1080/1280×720/800×480/640×480) | código nuevo |
| 2 | Validador de raster `FUN_4391c540` (llamado desde `0x4391d4fc`) | la rama «no 1920» exige hoy salida == entrada (`0x4391c59c`/`0x4391c5b8`); admitir 1440×960 desde una entrada 1727×800 | código nuevo |
| 3 | Config del codificador `0x4391cf80` (llamado desde `0x4391d506`) | 1440 no es múltiplo de 64: forzar la rama de alineación a 16 (flag `[+0x84]` = 0, `0x4391cfa6`) | configuración |
| 4 | Tabla de descriptores `0x43b96e30` | añadir el descriptor 1440×960 (y su código de formato) | tabla |
| 5 | Muxer / registro de códec | la resolución y el perfil salen del descriptor; si el muxer tiene su propia tabla, añadir 1440×960. Ventaja: sin campo de aspecto, 1440×960 es 3:2 por tamaño y cualquier reproductor lo lee bien | código nuevo (riesgo alto) |
| 6 | Búferes | 1440 = 16·90: lienzo de 1440 (o el 1472×1080 que ya existe en la tabla, pero ese no es 3:2) y valid == canvas | configuración |

En corto: **dos funciones, una tabla de formatos, el camino del muxer y la validación en cámara**; los puntos 1, 2
y 5 son código (no bytes), y el 5 es el que más riesgo tiene porque toca el contenedor. No es una tarde: es una
función nueva de vídeo.

## 4. Vía 3 — anamórfico declarado

La VUI del codificador se configura con `vui_video_format`, `vui_num_units_in_tick`, `frame_cropping_*`
(`0x43cda1f3`…`0x43cda2cf`). **No hay** `aspect_ratio_info`, `pixel_aspect` ni `sar_` en todo el binario, y G112 ya
descartó `PARAMID_SQUEEZE_ASPECT_*` en `libmpr`. El SPS se emite a bits: no hay byte que poner a 1.

## 5. Qué se entrega

**Nada en el menú**: no se añade fila ni opción, porque el relleno de las barras no existe en el camino de vídeo
(§2.4) y el encargo prohíbe un ajuste que pueda reciclar el fotograma anterior. Se entrega la evidencia fijada en
`tests/test_opengate_desqueeze.py` (**17**): los dos controles (RcResize y codificador), los dos inicializadores a
cero, los cinco anchos del validador, la tabla de formatos sin 3:2, la VUI sin aspecto, la colocación del destino y
las cinco del relleno (color en el parámetro, geometría del parámetro, los otros dos llamantes, el serializador de
vídeo sin color y las cadenas de `RcFill`).

## 6. Para probarlo en cámara (cuando el usuario quiera)

1. **Punto y valores exactos** del experimento de pillarbox: hook en `0x43b76ef0` (o en el `strh` de
   `0x43b76f4a`, que escribe el destino x) que, con OpenGate en On, deje **destino w = 1620, destino x = 150**,
   lienzo **1920×1080** (alto del destino 1080, que es lo que el módulo exige). En RAM con el stub de GDB; **no**
   en paquete hasta ver el resultado.
2. **Qué mirar**: grabar un clip con ese parche y comprobar si las barras de 150 px salen **negras** o con el
   fotograma anterior; y si el codificador acepta el lienzo con la zona no escrita.
3. **Si salen sucias**: hace falta un paso de relleno previo (el `FillResizeHV_RC` del camino de foto es el modelo);
   eso ya no es un parche de bytes, y la alternativa limpia sigue siendo el raster 1440×960 (§3).
4. **Medida previa recomendada**: el factor real de desqueeze con una cuadrícula (¿1620 o 1581?), que fija el ancho
   exacto del pillarbox.

## 7. Evidencia

- Bytes y desensamblado: `analysis/rea-independent/input/av-cam.bin` (3.21, sha256 `b60c845c…e56bb9`).
- Control de `RcResize`: `0x43948476`; literales del mensaje en `0x43ce1ec1`, `0x43ce1fc0`, `0x43ce200a`.
- Control del codificador: `0x4391cf80` (canvas/picture/offsets), mensajes en `0x43cda548`, `0x43cda59b`,
  `0x43cda5ee`, `0x43cda63d`; inicializadores `0x43920d70` y `0x4391df10`.
- Escalador: colocación `0x43b76ef0`; serialización `0x43b6f040` (paso `0x34`).
- Corrección: `0x43948338` = `rcct_RcNormalizeDistParam` (mensaje en `0x43ce167f`).
- Validador de raster: `0x4391c540`; configs: `0x436124b8`; tabla de formatos: `0x43b96e30`.
- VUI: `0x43cda1f3`…`0x43cda2cf`; sin `aspect_ratio`/`pixel_aspect`/`sar_`.
- Medidas de cámara del proyecto externo: `/home/nicolas/Documents/sony-a6000-open-gate/FINDINGS.md` §1.
- G112 (geometría y codificador): `docs/gui/g112-opengate-video-3-2.md` §2.1–§2.3.

## 8. El paquete con OpenGate sigue verificado por bytes (04-12-2026, esta sesión)

```
python3 scripts/gui/verifica_cfw428.py build/cfw428-og-final/firmware.tar build/cfw425/firmware.tar \
        --funciones film,pp,exfine,nr,fb,og --reconstruye \
        --dat build/cfw428-og-final/package-4.28/firmware_packed.dat --json build/OG126/verifica-og.json
→ todo_ok: true  (EXIT=0), ningún campo en false
```

| Comprobación | Resultado |
|---|---|
| tar del paquete | `7afeb7567da54feff3b09722b1eae17640476282eef3cad0bc821a0c4a6daf46` |
| `.dat` del paquete | `69c980a2734b8c12f5d1c143f44e6cb87da99a2c49247ad7ef045a012b2fef15`, `igual_al_tar: true` |
| miembros previstos / sumas | `true` / `true` |
| `av-cam` cambiado vs 4.27 | 243 B, `sin_solapes`, `sin_nucleo_iso` |
| cuevas | `cuevas_en_zona_g18: true`, `opengate_cuevas_en_zona_g18: true`, `opengate_sin_solape: true`, `opengate_esperado: sí` |
| reconstrucción de `/usr` | 32 ficheros, `iguales: true` |
| `libObj` (serie) y `uxc` | `serie: true`, `sin_solapes: true`, `ok: true` |

Regresión del área: `pytest -q` sobre `tests/test_opengate_desqueeze.py`, `tests/test_opengate_menu.py`,
`tests/test_g113_opengate.py`, `tests/test_imagen_conjunta_avcam.py`, `tests/gui/test_min_ss_patch.py`,
`tests/lut/test_grano_avcam.py`, `tests/emu/test_camara.py` → **114 pasan, 1 omitida**; `ruff check` limpio.
