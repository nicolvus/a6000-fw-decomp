# G121 — ¿Qué vía está más cerca del film original: nuestro CFW, RecipeLab o JPEGCAM? (02-12-2026, MEDIDO)

La pregunta es «cuál queda más 1:1 con la película», y eso se puede contestar de dos maneras: comparando **lo que hace cada app** o comparando
**hasta dónde puede llegar su mecanismo**. Aquí se hacen las dos, con el mismo juez (ΔE2000 sobre 4 000 píxeles reales de la cámara, 156 fotos) y el
mismo objetivo: la LUT del motor **spektrafilm** para los negativos y las **LUT oficiales de Fujifilm GFX** para las simulaciones.

## 1. Qué es cada uno

| | Nuestro CFW («LUTs convertidos a la A6000») | RecipeLab 1.13.1 | JPEGCAM 2.08 |
|---|---|---|---|
| Qué escribe | **LUT 3D 5×9×9 en el ISP** + curva 1D de 1 024 puntos en la ranura de la gamma extendida | 77 recetas = ajustes nativos (estilo, sat, contraste, nitidez, WB/K, A‑B, G‑M, EV, DRO) en el Backup | 24 *starters* = estilo + contraste + saturación + matriz «advMatrix» + color depth por 6 tonos + curva de 5 controles; por software, `.cube` + textura |
| Color por tono | **Sí** (LUT 3D) | No (saturación y desplazamiento global) | Matriz 3×3 + 6 tonos; `.cube` solo por software |
| Textura | Sí, por software sobre el JPEG (FILM‑3, `lutjpg -t`) | No | Sí (grano, halation, bloom, viñeta) por software |
| Ajustado contra un film medido | **Sí**: 41 looks ajustados en ΔE2000 contra spektrafilm / LUT oficiales Fujifilm | **No consta**: recetas de la comunidad, 0 medidas | **No**: sus propios *starters* «no son emulaciones de película medidas» (G98 §3) |

## 2. Medición: techo de cada mecanismo (MEDIDO)

Se ajusta **lo mejor posible** dentro de los grados de libertad de cada mecanismo al objetivo del film (mínimos cuadrados para la matriz, Nelder‑Mead
para la curva) y se mide el ΔE2000 que queda. No es la calidad del look que vende cada app: es la **cota inferior** de su error, es decir, lo más
cerca del film original que podría estar con su mecanismo. `scripts/lut/techo_mecanismos.py`, salida en `analysis/lut/g97/techo_mecanismos.json`.

| Mecanismo | Media 15 films | Media 9 Fujifilm Sim |
|---|---|---|
| **`cfw_real`** — nuestro look ya empaquetado y medido en la cadena (no es un techo: es lo que hay) | **0,545** | **0,416** |
| LUT 5×9×9 + curva (techo de nuestra vía en el ISP) | 0,590 | 0,525 |
| `.cube` 33³ por software (techo de la vía `lutjpg` / LutEngine de JPEGCAM) | **0,094** | 0,081 |
| Matriz 3×3 + curva (techo de JPEGCAM por la vía nativa) | 2,506 | 2,088 |
| WB + saturación + curva (techo de RecipeLab) | 3,112 | 2,443 |
| Solo curva 1D de contraste | 4,097 | 3,721 |

Por film (ΔE2000 medio, píxeles reales):

| Film | nuestro | 5×9×9 | cubo 33³ | matriz 3×3 | RecipeLab | solo curva |
|---|---|---|---|---|---|---|
| Fujifilm Astia | 0,39 | 0,50 | 0,09 | 1,99 | 2,83 | 3,55 |
| Classic Chrome | 0,33 | 0,43 | 0,07 | 1,90 | 2,14 | 3,51 |
| Classic Neg | 0,55 | 0,56 | 0,07 | 3,39 | 4,37 | 5,02 |
| Eterna | 0,39 | 0,44 | 0,08 | 2,17 | 2,10 | 3,48 |
| Eterna Bleach Bypass | 0,33 | 0,40 | 0,05 | 2,09 | 1,59 | 5,11 |
| Pro Neg | 0,37 | 0,50 | 0,07 | 1,53 | 1,72 | 2,96 |
| Provia | 0,40 | 0,52 | 0,09 | 1,56 | 2,04 | 3,05 |
| Reala Ace | 0,52 | 0,72 | 0,09 | 1,94 | 2,04 | 2,83 |
| Velvia | 0,46 | 0,67 | 0,11 | 2,23 | 3,17 | 3,97 |
| Kodak Portra 400 | 0,74 | 0,69 | 0,12 | 2,43 | 2,96 | 3,07 |
| Kodak Ektar 100 | 0,70 | 0,75 | 0,14 | 2,98 | 5,27 | 6,01 |
| Kodak Gold 200 | 0,61 | 0,64 | 0,13 | 3,92 | 4,08 | 4,77 |
| Kodak Vision3 500T | 0,77 | 0,64 | 0,07 | 2,50 | 4,32 | 4,78 |
| Fuji Pro 400H | 0,91 | 0,74 | 0,11 | 3,63 | 4,16 | 5,26 |
| Fujifilm Velvia 100 | 0,71 | 0,67 | 0,12 | 3,34 | 3,90 | 4,07 |

## 3. Veredicto

1. **Los nuestros son los más cercanos al film original, y con diferencia**: 0,42 ΔE medio en los 9 Fujifilm Sim y 0,55 en estos 15 films
   (0,64 en los 41 con los B/N fuera de esta tabla), frente a **2,1–2,5** del mejor caso posible de JPEGCAM por la vía nativa y **2,4–3,1** del de
   RecipeLab. La razón no es el ajuste fino: es que ni la receta global ni la matriz 3×3 tienen color por tono, y una película cambia el color de
   forma distinta en cada zona.
2. **Nuestro look está prácticamente en el techo de su mecanismo** (0,55 real frente a 0,59 teórico con la rejilla 5×9×9): lo que queda no es
   cuestión de ajuste, es resolución de LUT. Con un `.cube` de 33³ por software el techo baja a **0,09**, nueve veces menos.
3. **Ese techo de 0,09 es el mismo mecanismo que ya tiene JPEGCAM** (`LutEngine` aplica `.cube` al JPEG). Es decir: JPEGCAM *podría* ser el más
   fiel, pero no lo es porque sus 24 starters son estilizaciones declaradas, sin objetivo medido. En cuanto se le da un `.cube` ajustado, empata con
   nuestra vía por software (`lutjpg`, G91/G120) — que ya lo hace dentro de la cámara.
4. **RecipeLab es el más lejano por construcción**: sus 77 recetas escriben ocho ajustes globales en el Backup. El techo de ese espacio es 2,4–3,1
   ΔE, y ninguna de sus recetas publicadas está medida contra un negativo, así que su error real es ese techo o peor.
5. Conclusión práctica: si se quiere 1:1, el camino no es copiar recetas ni matrices, es **meter el `.cube` del film** (33³ o más) y, si el look va
   en vivo además de en foto, acercarse lo más posible con la rejilla del ISP (5×9×9 + curva), que es lo que ya llevamos.

## 4. Límites

- Los techos son cotas **del mecanismo**, no medidas del producto de RecipeLab/JPEGCAM: aquí no hay APKs ni capturas de esas apps, y el informe de
  G98 se hizo sobre el APK decompilado. Para RecipeLab, además, este repo **no puede simular el efecto** de una receta (no hay modelo de los estilos
  creativos, ni de los pasos de saturación/contraste del Estilo Creativo, ni de DRO por nivel): el techo se calcula en un espacio equivalente
  (ganancias de WB + saturación global + curva 1D), que es lo más que esos ajustes pueden dar.
- El techo de 33³ usa el propio objetivo como tabla, así que es el error de interpolación del cubo; serviría cualquier `.cube` de 33³ con el mismo
  objetivo (los `.cube` de spektrafilm son 33³).
- Los objetivos son LUTs (33³), no escaneos: el «film original» de este proyecto es la LUT del motor spektrafilm, no una densitometría propia.
- Todo esto es estático. Falta la comprobación en cámara (FILM‑11) y, si se quiere cerrar el 1:1, decidir si se lleva el look por `.cube` también en
  la vista en vivo.
