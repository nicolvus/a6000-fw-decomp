# De-squeeze en cámara para el vídeo OpenGate: las tres vías, con bytes (04-12-2026)

**Estado: explorado y acotado; no se entrega ninguna fila de menú.** Las tres vías del encargo se han llevado hasta
el byte y ninguna es un parche de firmware seguro sin cámara:

1. **Letterbox/pillarbox dentro de la cámara** — el modelo del escalador **sí** tiene lienzo («canvas»), zona válida
   («valid») y destino («target») con desplazamientos `x,y`, y **centra** la imagen; pero el rectángulo se fija en
   tiempo de ejecución y no hay forma de saber sin cámara si las barras salen negras o con el búfer anterior.
2. **Raster 3:2 nativo (1440×960)** — el validador lo acepta **sólo si entrada == salida**, y no existe ni la
   configuración del codificador para 1440×960 ni el descriptor de formato en el muxer: haría falta **código nuevo**
   (constructor + tabla), no un parche.
3. **Anamórfico declarado** — la VUI del codificador **no tiene** campo de aspecto (`aspect_ratio_info`); el SPS se
   escribe a bits y no hay byte que poner a 1 (G112 ya descartó el parámetro de *squeeze* en `libmpr`).

Y una corrección de la premisa, con las medidas del proyecto externo: **el contenido de OpenGate es 3:2, no 2,16:1**.
Un letterbox a 1920×889 conservaría un aspecto equivocado; lo correcto sería **pillarbox 1620×1080** o un raster
**1440×960**. La geometría se razona en §1.

Pruebas que fijan estos muros, por si alguien los mueve: `tests/test_opengate_desqueeze.py` (8).

## 1. La geometría: el contenido es 3:2 (y por qué 1920×889 estaría mal)

Datos medidos (proyecto externo, cámara real, `av-cam` 3.21):

| Ajuste | Ventana de vídeo | Aspecto | Lectura |
|---|---|---|---|
| De fábrica | 1996×1122 | 1,78 | 16:9 con píxel cuadrado (el modo de vídeo lee 1996×1124) |
| **A1 sola** | **1686×1124** | **1,50** | la rama 3:2 del aspecto recorta **el área 3:2** de la lectura de vídeo |
| C2 sola | 1727×675 | 2,56 | modo 3 (2000×800) con la lógica 16:9 |
| **C2 + A1** | **1727×800** | **2,16** | la **misma área 3:2** de A1, pero leída en modo 0x03 |

El área de sensor que recorta A1 (1686 de 1996 = 84,5 %) es la misma que recorta C2+A1 (1727 de 2000 = 86,4 %,
mismo redondeo). Si esa área es 3:2 —y A1 sola lo demuestra: 1686×1124 = 1,50 con píxel cuadrado—, entonces en modo
0x03 la misma área se guarda en **1727×800 con píxel no cuadrado** (factor 1727/800 ÷ 1,5 = **1,44**). Por eso el
codificador, al estirar 1727×800 a 1920×1080, **aplasta**: la imagen correcta a 1080 de alto es **1620×1080**, que
es exactamente el desqueeze que midió el proyecto externo («desqueeze to 1620x1080», `FINDINGS.md` §1).

Consecuencia práctica: un **letterbox 1920×889** (lo que pedía el encargo como idea) escalaría 1727×800 de forma
uniforme y **mantendría** el 2,16:1; se vería «sin aplastar» pero con la gente un 40 % más ancha de lo real. Lo
correcto es **pillarbox** (1620×1080 centrado, barras de 150 px a los lados) o un **raster 1440×960**. Las dos
cosas dan 3:2 exacto.

## 2. Vía 1 — letterbox/pillarbox dentro de la cámara

La etapa de escalado es **`RcResize`** (`src/RcResize.cpp`, `src/RcResizeCalc.cpp`, `src/RcResizeH/V.cpp`; mapa de
funciones en `analysis/s123_camera_main_cc/source_files.json`). Su configuración **sí** tiene colocación:

| Campo | Offset | Qué es | Comprobación en el código |
|---|---|---|---|
| canvas x,y | `+0x24`, `+0x26` | esquina del lienzo (búfer de salida) | `canvas x` debe ser múltiplo de **64** (`tst #0x3f`, `0x43949364`) |
| valid w,h | `+0x28`, `+0x2a` | zona válida | |
| valid x,y | `+0x2c`, `+0x2e` | origen de la zona válida | |
| target x,y,w,h | `+0x30`…`+0x36` | imagen escalada | `canvas ≥ target + valid` (`0x43948344`…`0x4394836c`) |

Quién lo rellena: `0x43b6f04c`…`0x43b6f082` copia a la config de cada unidad (`r5 += 0x34` por unidad) los campos
`[fuente+0x19e/0x1a0/0x1a4/0x1a6] × 2`; esos campos los escribe `0x43b76f28`…`0x43b76f6c`, que **centra y recorta**
la imagen en el lienzo (`lsrs r5,r4,#1` = mitad del lienzo, `rsb` = diferencia, `cmp` + `it gt` = recorte).

Es decir: **el modelo soporta pillarbox** (lienzo 1920×1080, imagen 1620×1080 en x=150) y hasta trae el centrado
hecho. Lo que no se puede demostrar sin cámara es el resultado: el lienzo se escribe sólo en la zona de la imagen,
así que las barras saldrían **negras** si el búfer se limpia y **con el fotograma anterior** si se recicla. Eso no
se puede medir en el emulador (no hay pipeline de vídeo, §5) y un parche a ciegas ahí es justo lo que congeló el
live view en la vía «B» del proyecto externo. **No se entrega.**

Punto exacto para el primer experimento en RAM (cuando haya cámara): hook en `0x43b76ef0` (o en el `strh` de
`0x43b76f4a`, target x) que, con el ajuste en On, deje `target w = 1620`, `target x = 150` y `canvas = 1920×1080`
sin tocar el raster del codificador; grabar un clip y mirar si las barras salen negras y si el encoder acepta el
fotograma con la zona no escrita.

## 3. Vía 2 — raster 3:2 nativo (1440×960)

Lo que acepta de verdad el validador `FUN_4391c540` (bytes en `0x4391c540`…`0x4391c690`):

- ancho de **entrada** `[cfg+0x6c]` ∈ **{640, 800, 1280, 1440, 1920}** (`0x4391c562`…`0x4391c57e`);
- si la **salida** es 1920 (`0x4391c596`: `cmp r0,#0x780`), el alto de salida `[cfg+0x68]` **tiene que ser 1080**
  (`0x4391c5fc`: `cmp r1,#0x438`) o **540** si es entrelazado (`0x4391c5d2`: `cmp r1,#0x21c`);
- con **cualquier otro ancho** exige **salida == entrada** en ancho (`0x4391c59c`: `cmp r0,r3`) y en alto
  (`0x4391c5b8`: `[cfg+0x68] == [cfg+0x70]`).

Por tanto **1440×960 sólo pasa si todo el pipeline está a 1440×960** (entrada y salida), no cambiando el raster a
la salida de un pipeline de 1727×800. Y el raster no se elige por fórmula: `FUN_436124b8` compara **(ancho, alto)
exactos** contra cinco configuraciones (`0x43612518`…`0x436125e8`: 1920×1080, 1440×1080, 1280×720, 800×480,
640×480) y si no coincide devuelve el índice por defecto con un log. **No existe la configuración 1440×960.**

La tabla de descriptores de formato de `0x43b96e30` tampoco la tiene: 1920×1080, 1440×1080, 1472×1080, 1600×1080,
1280×720, 768×480, 720×480, 768×576, 720×576… El único 3:2 es **720×480** (DV, SD). Y el contenedor no lleva un
«3:2» que reutilizar (G112 §2.2: la orden `0x750e` sólo lleva 16:9/4:3/15:9).

Conclusión: 1440×960 no es un parche de bytes; exige un **constructor de configuración nuevo** (tabla de 5 → 6),
la entrada en la tabla de formatos y el camino del muxer. Es la vía limpia el día que se aborde, no hoy.

## 4. Vía 3 — anamórfico declarado

La VUI del codificador se configura con `vui_video_format`, `vui_num_units_in_tick`, `frame_cropping_*`
(`[CONFIG] …` en `0x43cda1f3`…`0x43cda2cf`). **No hay** `aspect_ratio_info`, `pixel_aspect` ni `sar_` en todo el
binario (búsqueda literal sobre los 10,9 MB), y G112 ya descartó `PARAMID_SQUEEZE_ASPECT_*` en `libmpr`. El SPS se
emite a bits; para declarar 1,21:1 habría que **reescribir el escritor del SPS**, no cambiar un byte.

## 5. Qué se entrega

**Nada en el menú**: no se añade fila ni opción, porque ninguna de las tres vías se ha podido medir y el encargo
prohíbe un ajuste que no haga lo que dice. Lo que sí se entrega es la **evidencia fijada en pruebas**
(`tests/test_opengate_desqueeze.py`, 8) para que estos muros no se re-descubran ni se muevan por accidente:

- los cinco anchos y la regla 1920→1080/540 y entrada==salida del validador;
- la tabla de formatos sin ningún 3:2 de HD;
- el modelo canvas/valid/target con desplazamientos y el centrado del escalador;
- la ausencia de campo de aspecto en la VUI;
- que la fila «OpenGate» sigue siendo Off/On.

### Cómo se ve el clip hoy (para el informe y para la fila)

El fichero sale **1920×1080** y el contenido 3:2 ocupa **todo el ancho** (1920 en vez de 1620): en la cámara, en el
ordenador y en cualquier reproductor la imagen se ve **estirada en horizontal un 18,5 %** (1920/1620 = 1,185). No hay
aviso en pantalla: el OSD no distingue el modo. El arreglo en post es un escalado **X × 0,84375** (o fijar la
secuencia a 1620×1080), que deja **150 px de barra a cada lado**; es lo que hizo el proyecto externo. El ajuste «de
aspecto de salida» de la cámara no sirve para evitarlo: la orden `0x750e` sólo transporta 16:9/4:3/15:9 (G112 §2.2)
y el muxer no escribe ningún `pixel_aspect_ratio` (§4).

## 6. Lo que hay que medir antes de tocar nada (cámara real)

1. **Aspecto real**: grabar con OpenGate un patrón de cuadrícula/círculo y medir el factor de desqueeze (¿1620 o
   1581?). De él depende el ancho del pillarbox y el raster alternativo.
2. **Barras**: si el búfer del lienzo se limpia (negro) o se recicla (basura) — decide si la vía 1 es viable tal cual
   o hay que añadir un borrado.
3. **Muxer**: si un clip 1440×960 se reproduce y se importa (vía 2).

## 7. Evidencia

- Bytes y desensamblado: `analysis/rea-independent/input/av-cam.bin` (3.21, sha256 `b60c845c…e56bb9`).
- Mapa de módulos: `analysis/s123_camera_main_cc/source_files.json` (`src/RcResize*.cpp` → funciones).
- Validador: `0x4391c540` (reglas en §3); configs: `0x436124b8`; tabla de formatos: `0x43b96e30`.
- Escalador: comprobaciones en `0x43948338` y `0x439492e8`; relleno `0x43b6f040`; colocación `0x43b76ef0`.
- VUI: cadenas `[CONFIG]` en `0x43cda1f3`…`0x43cda2cf`; sin `aspect_ratio`/`pixel_aspect`/`sar_`.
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
`tests/lut/test_grano_avcam.py`, `tests/emu/test_camara.py` → **105 pasan, 1 omitida**; `ruff check` limpio en los
tres ficheros de pruebas de OpenGate.
