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
| ΔE2000 de la cadena de la cámara frente a la película (píxeles reales) | **0,48–1,61** de media (peor: Fujifilm Provia, 1,61); p95 máximo **5,55** — *estado antes del reajuste de §5–§7; el vigente es **0,33–1,12** en los 38 y **0,33–0,55** en los 9 Fujifilm Sim (`fidelidad.json`)* |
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

## 5. Auditoría 1:1 de los 38 looks (02-12-2026, MEDIDO)

Objetivo: que cada look sea lo más idéntico posible a su `.cube` de origen (spektrafilm/sosang) tal como lo aplica la cadena real de la cámara.
Herramienta: `scripts/lut/film_reajuste.py`. Por look se prueban los repartos de etapa del pipeline (`sin_T`, `T_grises`, `T_intervalos`, y con
esfuerzo alto además `T_p50` y 10 iteraciones / 5 pasadas), y se mide en **tres conjuntos disjuntos** del de ajuste: 8 000 píxeles reales de la
cámara (156 JPEG del volcado), 6 000 colores plausibles (croma ±0,12 en YCbCr) y 6 000 uniformes (con extremos). Puerta: baja la media en foto
≥ 0,02 ΔE **y** no empeora plausibles ni uniformes más del 2 %; si no, se conserva la tabla. La fusión revierte cualquier look que empeore.

**Ejecución.** Un barrido completo (38 looks × 3 candidatos, 6 procesos) y después **6 tandas en paralelo, una por familia, con esfuerzo alto**
(los 9 Fujifilm Sim a 4 candidatos y 10 iteraciones). Las 6 tandas aportaron **1 mejora** (Classic Neg 0,838 → 0,817): con estos candidatos los
38 looks ya estaban en su óptimo. El paralelismo no aceleró nada — el cuello es la CPU (8 núcleos compartidos con un qemu) y cada tanda tardó
40–60 min.

**Resultado del conjunto (juez de 8 000 píxeles reales, ΔE2000 medio):**

| Métrica | Antes | Después |
|---|---|---|
| Foto real (media de los 38) | 0,795 | **0,764** |
| Foto real (p95) | 1,822 | **1,702** |
| Colores plausibles (croma ±0,12) | 1,145 | 1,135 |
| Colores uniformes (con extremos) | 1,504 | 1,529 (+1,7 %, dentro de la tolerancia) |
| Looks con ≤ 1,0 ΔE en foto | 30 de 38 | **32 de 38** |
| Looks que mejoran / empeoran | — | **10 / 0** |

Evidencia: `analysis/lut/g97/reajuste_compara.json` (antes/después por look), `analysis/lut/g97/fidelidad.json` (entrega y cadena del npz final:
**0 de 38** con la entrega rota, ninguno fuera de umbral).

**Lo que ya no se puede mejorar con esta cadena.** El residuo no está en el reparto de etapa sino en el hardware, y se ve en los valores de delta
clavados en el rail ±64 (de 1 215 por look):

| Look | ΔE foto | Valores en el rail | Lectura |
|---|---|---|---|
| `fuji_sim_reala_ace` | 1,05 | **1 150 (94,6 %)** | el look pide un croma que el paso s7 no alcanza |
| `fuji_sim_eterna_bleach_bypass` | 1,10 | 530 (43,6 %) | contraste + desaturación fuerte: media rejilla saturada |
| `fuji_sim_astia` | 1,24 | 327 (27 %) | gradación suave que se aplasta en los extremos |
| `fuji_sim_velvia` | 1,28 | 159 (13 %) | falla el croma intermedio: es la malla 9×9 de croma, no el rail |
| `fujifilm_c200` | 0,71 | 25 (2 %) | límite de expresividad de la rejilla, no de rango |

Por eso el siguiente escalón no era reajustar tablas: era **usar la matriz 3×3 M** para la parte global de croma, o subir la resolución de la
rejilla (que el ISP no permite: 5×9×9 fijo, verificado en bytes). **La matriz ya está medida y descartada en §6**: empeora el error. No queda etapa.

## 6. FILM-12: la matriz 3×3 medida y descartada (02-12-2026, MEDIDO)

FILM-12 dejaba el cierre en «llevar la parte global de croma a la matriz 3×3 M y medir con el mismo juez». Hecho, con el propio código del
pipeline (`C.descompone(f, usa_M=…, usa_T=True, usa_L=True, foto=…)`, el mismo que usa `sosang_a6000.ajusta_look`) y el mismo juez de §5:

| Look | Tabla vigente (`looks.npz`) | `descompone` **sin** M | `descompone` **con** M |
|---|---|---|---|
| `fuji_sim_reala_ace` | **1,16** | 3,48 | 6,68 |
| `fuji_sim_eterna_bleach_bypass` | **1,14** | 4,21 | 8,03 |
| `fuji_sim_astia` | **1,24** | 2,12 | 4,25 |

(ΔE2000 medio en 8 000 píxeles reales; evidencia completa, con plausibles y uniformes, en `analysis/lut/g97/film12-matriz.json`.)

- **La matriz empeora**: casi duplica el error frente a la misma cadena sin ella (×1,7–2,0) y lo multiplica por 3,5–7 frente a la tabla vigente.
  También se probó normalizando las filas de M (blanco preservado) y con y sin curva: 5,75–9,03, igual de malo.
- **Por qué**: M son 9 coeficientes Q10 aplicados en lineal, antes de la gamma, y su salida se recorta; lo que piden estos looks es una
  transformación **no lineal** de tres canales, que es justo lo que ya reparten la curva (1 024 puntos, compartida) y la LUT (±0,1875 de croma).
  Una etapa lineal global no puede sustituir a ninguna de las dos.
- **No queda etapa**: la rejilla 5×9×9 es fija (verificado en bytes) y la curva es una sola tabla para los tres canales. El rail s7 no se puede
  estirar.

**FILM-12 cerrado como descartado con medición**, no como pendiente: las dos vías que enumeraba (matriz M, subir la rejilla) están medidas o
verificadas como inviables. Lo que queda para ganar el último ΔE es hardware distinto, no firmware.

## 7. Fuente Fujifilm de origen para los 9 Fujifilm Sim (02-12-2026, MEDIDO)

El bloque peor de §5 (0,82–1,37 ΔE) no fallaba por el ajuste: venía de un `.cube` **STD de una LUMIX S1II** convertido con una inversa 33³
interpolada (`S1IIS2V`), que inflaba la demanda de croma hasta el rail. Fuente nueva: los **LUT oficiales de Fujifilm GFX (F-Log2C)** que el
proyecto [V-Log Alchemy](https://github.com/shenmintao/V-Log-Alchemy) (Apache 2.0) publica ya convertidos a **V-Log/V-Gamut** — exactamente la
entrada que esta cadena sabe generar con su fórmula:

```
escena (adaptador) → V-Gamut → V-Log (vlog(), exacto) → FLog2C_to_<sim>_VLog.cube (33³) → sRGB
```

Comprobado en los ficheros: `#LUMIXPHOTOSTYLE VLOG` (entrada V-Log), `LUT_3D_SIZE 33`, sin `LUT_1D_SIZE`, salida display. La salida se lee como
sRGB; tratarla como Rec.709→sRGB da prácticamente lo mismo (la curva 1D absorbe la diferencia de gamma: 0,47 vs 0,46 ΔE medio), así que se usa
sRGB por simplicidad. Ficheros en `luts/vlog-alchemy/Fujifilm/` (**no versionados**, 47 MB: `git clone --depth 1` del repo; solo se versionan las
tablas derivadas).

| Look | ΔE foto antes | ΔE foto ahora | Uniforme antes | Uniforme ahora | Rail antes | Rail ahora |
|---|---|---|---|---|---|---|
| `fuji_sim_eterna` | 0,85 | **0,37** | 1,89 | 0,47 | 270 | 114 |
| `fuji_sim_pro_neg` | 0,98 | **0,38** | 1,63 | 0,49 | 255 | **11** |
| `fuji_sim_eterna_bleach_bypass` | 1,14 | **0,38** | 5,19 | 2,00 | 526 | 295 |
| `fuji_sim_classic_chrome` | 0,98 | **0,39** | 1,97 | 1,03 | 291 | 107 |
| `fuji_sim_astia` | 1,24 | **0,41** | 2,97 | 0,51 | 327 | **12** |
| `fuji_sim_provia` | 1,15 | **0,42** | 2,11 | 0,48 | 288 | **17** |
| `fuji_sim_reala_ace` | 1,16 | **0,52** | 4,10 | 0,89 | 400 | 165 |
| `fuji_sim_classic_neg` | 0,82 | **0,54** | 3,23 | 1,18 | 418 | 210 |
| `fuji_sim_velvia` | 1,37 | **0,65** | 1,92 | 1,01 | 159 | 84 |
| **Media de los 9** | **1,08** | **0,45** | 2,72 | **0,90** | — | — |

**Conjunto de los 38** (mismo juez): foto 0,764 → **0,616** ΔE, p95 1,702 → **1,343**, plausibles 1,135 → **0,890**, uniformes 1,529 → **1,083**;
looks en ≤ 1,0 ΔE: 32 → **37 de 38**. Entrega: 0 de 38 rota, ninguno fuera de umbral (`fidelidad.json`).

El rail se desploma en los looks de diapositiva (astia 327→12, provia 288→17, pro_neg 255→11): con la fuente correcta el look cabe casi entero en
±64. Los tres que siguen tocando el rail (bleach 295, classic_neg 210, reala_ace 165) conservan además la cola alta que ya traían del propio `.cube`
(clipping de rojos a 0,999466 en el borde). El candidato de etapa lo elige el ajuste: `T_grises` y `T_intervalos` se reparten los 9.

Queda `FLog2C_to_ACROS_VLog.cube` descargado y listo para FILM-5 (B/N), que hasta ahora no tenía origen fiable.

## 8. FILM-5: los tres B/N como curva 1D (02-12-2026, MEDIDO)

Los B/N no admiten LUT: con croma 0 el `.cube` no tiene ΔC que mover y toda la demanda cae en el rail de luminancia sin efecto útil. El look de
una película B/N es **tono puro**, así que se entrega donde la cadena ya tiene una tabla 1D **común a los tres canales** (G92: el firmware compone una sola curva para R, G y B): la curva de 1 024 u16 que va tras la gamma
(`c68[8]`; la misma que usan los looks `T_grises`/`T_intervalos`). La LUT de estos tres looks va **a ceros** (identidad, `q = 0`).

El monocromo no lo pone el look: lo pone el ajuste nativo (estilo B/N de Sony, o el PP B&W con la matriz pancromática de MONO-1). Por eso
`receta_gui` devuelve **estilo 0** para estos ids y `pon()` no llama a `setCreativeStyle`: el B/N que eligió el usuario se conserva y la curva solo
cambia el tono.

| Look | Origen del objetivo | ΔE medio | ΔE máx | L negro / medio / blanco |
|---|---|---|---|---|
| `bn_acros` | `luts/vlog-alchemy/Fujifilm/FLog2C_to_ACROS_VLog.cube` (medido: el LUT es monocromo exacto, croma 0, blanco 0,857) | 0,0157 | 0,046 | 0,0 / 52,6 / 87,2 |
| `bn_trix400` | modelo paramétrico (logística S: negro 0,020, blanco 0,920, k 8,0, pivote 0,44) | 0,0130 | 0,0397 | 1,4 / 60,9 / 92,9 |
| `bn_hp5` | modelo paramétrico (negro 0,035, blanco 0,890, k 5,5, pivote 0,47) | 0,0145 | 0,0394 | 2,4 / 53,0 / 90,2 |

ΔE2000 entre la curva **entregada** (interpolada sobre 1023, como la aplica la cadena) y su objetivo, en 256 grises; el residuo es la cuantización de
10 bits de la tabla. Las tres curvas son monótonas y su blanco supera 0,85·1023. `scripts/lut/bn.py` mide y escribe (`amplia()` es idempotente).

Menú: cuarta fila **«B/N»** con Off + los 3 (Backup propios en ids libres; el ACK no cambia), detrás de las filas de color para no mover ningún índice
de fila ya construido. La lista única pasa a Off + 41.

Límites: el Acros está medido del LUT oficial; Tri-X 400 y HP5 Plus son un **resumen** de sus curvas publicadas (mismo criterio que G96), no
densitometría — su ΔE mide la fidelidad de la entrega a ese modelo, no al negativo. Grano, halation y viñeta son FILM-3. Falta la comprobación en
cámara sobre un JPEG real (FILM-11).
