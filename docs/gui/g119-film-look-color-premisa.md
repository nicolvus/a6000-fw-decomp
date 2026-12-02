# G119 — Film: el look es la LUT, no la receta; corrección estática del color de los 38 looks (02-12-2026)

Petición: revisar el último informe de las simulaciones de película y corregir de forma **estática** lo que impide que en cámara se vea lo que
la simulación debe verse. **Offline**: sin cámara, sin flasheo, sin instalar nada. Herramientas: el propio pipeline (`sosang_a6000`, `lut_opt`,
`film_userland`, `film_patch`) y Unicorn sobre `av-cam.bin`.

Revisado: [G110](g110-film-receta-wb-no-aplica.md) §4 bis y §5 (la premisa del ajuste y la recomendación de ajustar la LUT como residuo),
[G111](g111-film-receta-gui-iconos.md) (la receta pasa a la GUI) y la [auditoría del pipeline del 26-11](../../reports/lut-20261126/auditoria-pipeline.md)
§4.3 (defectos de código) y §5 fila 17 (el build «film sin pp» no compila).

## 1. Qué estaba mal (VERIFICADO en código y en las tablas)

Las tablas de los 38 looks se ajustaron sobre el **JPEG Estándar**: matriz y gamma de fábrica, sin Color Depth y sin Picture Profile (G98 §6,
G110 §4 bis). Es la premisa del ajuste, y el ajuste la cumple: sobre píxeles reales de la cámara la cadena curva + LUT reproduce la película a
**0,48–1,61 ΔE** (§4).

Lo que rompía esa premisa era la **receta nativa** que el CFW escribe al elegir un look (FILM-9): balance (AWB o kelvin, A-B, G-M), estilo
creativo, contraste, saturación y DRO. Todo eso se aplica **encima** de la LUT, y el hardware no lo absorbe:

| Etapa de la receta | Por qué no puede convivir con la LUT |
|---|---|
| Modo de balance + A-B/G-M (p. ej. Vision3 500T a **3200 K**; Portra 400 con A-B +3, G-M +1) | La LUT solo mueve **±0,1875** de croma (`UC = 0,75/256` × 64 unidades s7, `cube_a6000`), el 37,5 % del medio rango: un desplazamiento de balance de esa magnitud se sale del alcance de la tabla y no se puede recuperar |
| Estilo creativo, contraste, saturación | La LUT y la curva ya llevan el tono y el croma de la película; los nativos se **suman** (y la saturación nativa va en otro procesador, G99 §1: no se puede modelar) |
| DRO | Mueve el tono que la curva del look ya fija |

Consecuencia: la foto no era lo que la tabla reproduce — era «tabla + un ajuste nativo que nadie modeló». Eso no se puede verificar ni ajustar
estáticamente, así que la única corrección real es **quitar el sumando**: con un look activo el color y el tono van neutros y el look queda
entero en la LUT y la curva.

## 2. La corrección

1. **`scripts/lut/film_userland.py` — `receta_gui`**: color y tono neutros (AWB 5500 K, A-B = G-M = 0, estilo **Estándar**, contraste 0,
   saturación 0, DRO Off). Se conserva la **nitidez** de RecipeLab (no toca color) y la copia del usuario se sigue guardando y devolviendo al
   volver a Off (`OFF_REC`, G111). `RECIPELAB`/`RECETA_DE` se quedan como referencia de la app y de la nitidez.
2. **`scripts/gui/build_cfw_film.py`**: `pp = pp_dir` pisaba el booleano de la build; `pids_film()` recibía un `Path` (siempre verdadero) y hacía
   `pid["sel"]` → `KeyError: 'sel'` en la variante **film sin PP**, que es la de por defecto (auditoría §4.3-2 y §5-17). El directorio del menú
   pasa a `ppd`; `pp` sigue siendo el booleano.
3. **`scripts/lut/film_fidelidad.py`** (nuevo): comprobación estática de punta a punta. Por look, desempaqueta la tabla del blob «FILM» tal como
   la lee la cámara y mide el ΔE2000 de la cadena real (curva 1D sobre el código de gamma + LUT 5×9×9) frente al render de la película sobre la
   escena del adaptador, sobre **píxeles reales** de la cámara y sobre colores sintéticos.

## 3. Verificación (MEDIDO, estático)

`film_fidelidad.py` sobre los 38 looks y 8 000 píxeles reales (`analysis/camera-dumps/*/*.jpg`, el render de la propia A6000):

| Comprobación | Resultado |
|---|---|
| La tabla que la cámara desempaqueta del blob = la ajustada (ida y vuelta por el empaquetador del ISP, 21 bits + permutación) | **0 de 38** con diferencia |
| ΔE2000 de la cadena de la cámara frente a la película (píxeles reales) | **0,48–1,61** de media (peor: Fujifilm Provia, 1,61); p95 máximo **5,55** |
| Looks por encima de «se ve distinto» (media > 2 o p95 > 6) | **0 de 38** |
| Nodos al tope del rango s7 (la LUT no llega) | 40–526; los peores son los Fujifilm Sim (bleach bypass 526, Reala Ace 400), por el croma que piden, no por el tono |

Pruebas: `tests/test_g97_films.py` + `tests/test_g111_film_gui.py` → **18 pasan, 2 saltan** (faltan `viewUnified2.so`/CFW 3.90).
`tests/test_g105_builds_por_funcion.py` → **5 pasan** (antes 4 errores por el `KeyError: 'sel'`).

## 4. Límites

- **Sin cámara**: todo lo anterior es modelo + Unicorn. Que la foto en cámara coincida con la tabla sigue necesitando la prueba física (FILM-6 ya
  la dio como buena con la receta antigua; ahora hay que rehacerla sin receta).
- El ΔE de §3 incluye el error del **adaptador** (JPEG → escena, `error_log_medio` 0,072), no solo el de la LUT: medirlo por separado necesita
  los ARW, que no están en el árbol.
- Los 9 Fujifilm Sim piden más croma del que el rango s7 permite: en colores muy saturados la tabla satura y el error sube (p95 hasta 5,55) aunque
  en foto real quede en 1,0–1,6. Es límite del hardware, no del ajuste.
- La nitidez de RecipeLab se mantiene sin modelar; no afecta al color.
- Reversible en una línea: devolver a `receta_gui` los valores de `RECIPELAB` cuando el balance A-B/G-M esté calibrado contra el firmware (tablas de
  ranuras del wrapper) y se pueda ajustar la LUT como residuo (G110 §5).
