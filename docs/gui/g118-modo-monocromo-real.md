# G118 — Modo monocromo real (matriz pancromática, croma exactamente 0) — 02-12-2026

Objetivo: un blanco y negro que **no sea un efecto**. En una cámara con matriz de Bayer hay tres niveles posibles y
conviene no confundirlos:

| Nivel | Qué es | Croma en el archivo | Estado |
|---|---|---|---|
| 1. Efecto | bajar la saturación / desaturar el JPEG ya revelado | ≠ 0 (queda tinte, el plano Cb/Cr existe) | es lo que hacía el «B&W con efecto» de G27 (`patch_bw`: Movie + saturación −8) |
| **2. Monocromo real en cámara** | **matriz de color pancromática de filas iguales antes de la gamma: el ISP produce R'=G'=B' y el croma sale exactamente 0** | **0 exacto en los 24 Mpx** | **este trabajo: `pp_color_patch` (id `0x1b`, matriz `0x12`)** |
| 3. Sensor monocromo | quitar la CFA del IMX210 (Leica M Monochrom) | — | imposible sin hardware: no hay nada que parchear |

El nivel 2 es el **más real alcanzable**: la imagen deja de tener información de color en el propio pipeline (no se
«apaga» al final), la luminancia se calcula con el 100 % de los píxeles, y el archivo que sale de la cámara no tiene
croma que recuperar. Lo único que no se consigue sin cambiar el sensor es el ≈1 paso de relación señal/ruido del
monocromo nativo (no hay pérdida por filtros de color) y la ausencia de interpolación de Bayer.

## 1. Qué se ha cambiado (`scripts/gui/pp_color_patch.py`)

| Pieza | Cambio |
|---|---|
| `MONO` = `(306, 601, 117)` ×3 | matriz 3×3 (Q10, la precisión de la propiedad `0x30001`) con **las tres filas iguales** y suma 1024. Son los coeficientes BT.601 exactos ×1024: la luminancia de la foto no cambia al pasar a B/N |
| tabla tipo→id | el **tipo 8 (B&W del menú PP)** deja de valer 0 (=Movie) y vale `0x1b` |
| `switch` de ids (`0x437a4cd4`) | caso `0x1b` → (matriz `0x12`, conjunto de deltas **`0x18`**, `0xff`) |
| función de matrices (`0x437a4b40`) | el índice `0x12` devuelve `MONO` (datos en la cueva); la puerta `cmp #0x0f` pasa a `cmp #0x12` |
| función de deltas (`0x437a44d0`) | **ya no se parchea**: el conjunto `0x18` es de fábrica 24 ceros en la A6000 (propiedad `0x30001`, `+0x390`), así que sirve al monocromo y también a S-Gamut3, que antes copiaba un conjunto `0x19` igualmente a cero |

Cueva `0x43FB7400…0x43FB7500` (los 0x100 B de `pp_color_patch`): tabla de tipos 12 B, matrices S-Gamut3/S-Gamut3.Cine/
pancromática 18 B cada una, y dos bloques de código de 84 + 66 B; **acaba en `0x43FB74E2`**, sin invadir la cueva de
G33 (`0x43FB7500`+). `patches()` sigue devolviendo la lista (dirección, bytes, descripción) que ya consumen
`pp_curves_patch.main(..., color=True)` y `build_pp_menu`/`build_cfw_film --pp`; no hay cambios en el empaquetado.

Requisito de integración ya cumplido en 3.81: `patch_libobj_pp.patch_bw` **no** debe aplicarse (convierte B&W en Movie +
saturación −8 y el tipo 8 no llegaría al núcleo). El indicador monocromo de G32-D (`pp_bw_mono_patch`) sigue valiendo
para lo que el núcleo quiera saber, pero la imagen ya no depende de él.

## 2. Por qué el croma es 0 y no «casi 0» (VERIFICADO en aritmética entera)

Con las tres filas de `M` iguales, la salida del ISP es `R' = G' = B' = v` para cualquier color. Toda conversión a
YCbCr de un triplete igual da `Cb = Cr = 128` **siempre que los coeficientes de croma sumen cero**, y suman cero en
BT.601, en la matriz de JPEG (−43, −85, 128 y 128, −107, −21) y en la que use el núcleo: es una identidad algebraica,
no una medida. Además ninguna etapa posterior puede reintroducir croma:
curva de tono → es una sola tabla compartida (G71 §1), así que `f(v)=f(v)=f(v)`; saturación y fase → actúan como
ganancia/giro **sobre** el croma, y `0 × k = 0`; 4:2:2 y DCT de JPEG → promedian y cuantifican 128 con 128.

Solo tres cosas pueden meter croma en el JPEG y ninguna está activa por defecto: Color Depth (los 6 deltas del mensaje),
la LUT 3D con deltas de croma ≠ 0 (G71: tabla a cero = identidad) y una corrección de sombreado de color del objetivo.
El primero y el segundo son ajustes del usuario; el tercero es el único que no se puede descartar sin cámara (§5).

Pruebas (`tests/test_g118_mono_real.py`, 5):
`test_matriz_pancromatica_y_suma_1024` · `test_croma_exactamente_cero_en_todo_el_espacio_rgb` (rejilla de 4096 + 6
primarios con la matriz Q10 y la conversión BT.601 enteras: `Cb=Cr=128` en todos) ·
`test_las_etapas_posteriores_no_reintroducen_croma` (curva de 10 bits, ganancia de saturación y giro de fase) ·
`test_solo_las_filas_iguales_dan_cero` (con la matriz de Movie un rojo puro sigue teniendo croma) ·
`test_jpeg_de_4_2_2_sigue_siendo_monocromo` (ida y vuelta por JPEG 4:2:2: `max|Cb−128| = max|Cr−128| = 0`).

Y en la cadena del núcleo (`tests/test_g27_color_core.py`, actualizado): tipo 8 → id `0x1b`; id `0x1b` → matriz `0x12` y
conjunto `0x18`; índice `0x12` → los 18 B de `MONO`; los índices y tipos de siempre, intactos.

## 3. Qué se ve: medida sobre una foto real de la cámara

`analysis/camera-dumps/20261026-T024-darwin-tipo0/fotos/DSC03085.JPG` (6000×4000, la misma escena que usan los demás
informes), aplicando la matriz en luz lineal y volviendo a codificar JPEG 4:2:2 con calidad 92:

| Camino | Bytes | `max abs(Cb−128)` | `max abs(Cr−128)` | media Cb/Cr |
|---|---|---|---|---|
| original de la cámara | 5 898 240 | 105 | 82 | 7,46 / 3,68 |
| **monocromo real (filas iguales)** | **3 231 833** | **0** | **0** | **0 / 0** |
| «efecto» (croma ×0,25, sin matriz) | 3 403 187 | 18 | 7 | 2,5 / 0,8 |

Luminancia: media 70,96 frente a 70,11 del original (diferencia media 0,85 códigos, p95 2,0) — el B/N no cambia la
exposición porque las filas son los coeficientes Y del núcleo. El archivo monocromo pesa un 45 % menos (el croma plano
se comprime a nada).

## 4. Cómo se usa en la cámara

Picture Profile → **Color Mode: B&W** (el tipo 8 de siempre, ya en el menú desde G24/G30-C). Con el núcleo parcheado:
JPEG y vista en vivo en B/N de 24 Mpx sin croma. **Saturación y Fase no hacen nada en este modo** (no hay croma que
tocar): es la señal de que el modo está activo, no un fallo. El RAW sigue siendo de color (el RAW lo escribe el
front-end antes de la matriz de visualización): pedir B/N en RAW exige revelarlo en monocromo.

## 5. Lo que falta y cómo se cierra (sin cámara no se puede)

1. **Prueba en cámara** (pendiente MONO-1): foto con un rojo y un verde saturados en el encuadre → el JPEG debe tener
   `|Cb−128| = |Cr−128| = 0` en **todos** los píxeles. Comando: `.venv/bin/python - <<'…'` con Pillow
   (`convert("YCbCr")`, máximo del valor absoluto menos 128); si sale > 2 códigos hay una corrección de color del
   front-end (sombreado de lente/croma) y hay que localizarla antes de llamarlo «real».
2. **Ajustes que podrían ensuciarlo**: Color Depth ≠ 0 y una LUT 3D con deltas de croma (G71). Prohibirlos en el modo
   o forzarlos a cero en la cueva.
3. **B/N de película (FILM-5)**: ahora es solo la curva 1D sobre esta base (Tri-X, HP5, Acros), sin tocar el croma.
4. **Opcional, fuera de la cámara**: reescribir el JPEG a **1 componente** (B/N de verdad en el contenedor, otro −10 %
   de tamaño). Es posproceso por software (G91), no cambia lo que ya captura el modo.

## 6. Límites de este informe

Sin cámara: nada medido en la BIONZ X real. La matriz se aplica en el camino del núcleo (`0x437a4b40` → ISP) por los
mismos ganchos que ya usan S-Gamut3/S-Gamut3.Cine; el efecto sobre la imagen **no está verificado en hardware**, igual
que el resto de Color Mode de G27. Los números de §2 son aritmética del modelo, no una medida del ISP; los de §3 son una
foto real procesada fuera de la cámara con la misma matriz.
