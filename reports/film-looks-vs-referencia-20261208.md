# E5 / FILM-17 — Los looks de Film frente a su referencia: ΔE predicho por look y qué lo corta (08-12-2026)

Objetivo (E5): que los looks de Film se vean como su referencia. **Sin cámara, sin QEMU, sin instalar nada**: esta sesión es
offline, sobre la única medida en cámara que hay y el modelo del núcleo.
Evidencia: [`reports/evidence/film-looks-20261208/`](evidence/film-looks-20261208/) · dato de partida:
[`film-tomas-vs-referencia-20261202.md`](film-tomas-vs-referencia-20261202.md) (38 looks, fotos 4222…4260 del 01-12-2026) ·
código nuevo: [`scripts/lut/film_medida.py`](../scripts/lut/film_medida.py) y [`tests/lut/test_film_medida.py`](../tests/lut/test_film_medida.py).

## 0. Resumen

1. **Reproducido.** La foto real frente a la referencia se descompone **en cuadratura** con el modelo del núcleo:
   ΔE(foto, ref)² ≈ ΔE(foto, LUT)² + ΔE(LUT, ref)². Es decir: la foto = *cadena del núcleo* (curva T sobre el código de gamma +
   LUT 5×9×9) **más** la receta nativa que el CFW escribía encima. Residuo: **RMS 0,40 ΔE, máx 1,13, r = 0,951** (38 looks).
2. **El arreglo ya está hecho y va en el paquete 4.34.** La receta neutra de G119 está en los bytes del userland del paquete:
   `build/cfw434/stage/files/lib/viewUnified2.so`, offset **`0x7D7FA0`**, `i16[41][9]` = `film_userland.receta_gui(orden())`,
   **0 diferencias** fila por fila. Con eso el ΔE predicho baja de **8,09 a 5,54 de media**, baja **en los 38/38** looks y el
   peor caso pasa de **15,9 (Vision3 500T) a 7,1 (Velvia)**.
3. **Causas separadas** (lo que sí y lo que no): el **DRO** de la receta mueve el tono (+2,68 L\* en nivel 3, −1,19 en Auto);
   **A-B** mueve **+1,99 de b\*** por unidad (R² 0,48) pero **no se puede atribuir por look** (deja-uno-fuera 3,99 ≈ desviación
   típica 4,19); el **estilo creativo** no es identificable con 38 muestras; el **orden curva → LUT** sí carga el resultado
   (invertirlo costaría **2,77 ΔE** de media, 9,53 en el peor); la **rejilla 5×9×9** no es el límite (0,43–0,75 ΔE frente al
   `.cube` de 33³ y solo 9,2 % de nodos al tope).
4. **Lo que queda (4,3–7,3 de media 5,54) no es de la receta**: es un sesgo común de la cadena/referencia (b\* de intercepto
   −1,92, LOO ≈ sd) que con las fotos y el RAW de la medición **no se distingue** de un sesgo del adaptador. **NO_VERIFICADO**:
   por eso **no se toca `looks.npz`** (el intento de invertir la receta ya falló, [FILM-11 §3](film-tomas-vs-referencia-20261202.md)).
5. **Cierre en cámara**: 5 tomas (§6). La primera (carta de grises, un look) es la que decide si el sesgo común es de la
   cámara o de la referencia, y con ella si conviene una corrección global única de b\* en la LUT.

## 1. Qué se usa y con qué límites

| Pieza | Qué aporta | Límite |
|---|---|---|
| `analysis/lut/g97/medida-20261202.json` (nuevo) | las 38 filas medidas: ΔE(foto,ref), ΔE(foto,LUT), ΔE(LUT,ref), ΔL\*, ΔC\*, Δb\* y el DRO/A-B/G-M de la receta | son **ΔE medios** sobre la máscara común y **medias** de Lab, no por píxel |
| `sosang_a6000.aplica_hw` (`T` + LUT 5×9×9 trilineal) | la cadena del núcleo sobre píxeles reales | el `T` es el de `looks.npz`; no modela la receta |
| `film_userland.RECIPELAB` / `receta_gui` | la receta que había en cámara al medir (antes) y la que se escribe hoy (después) | el estilo creativo entra como categórica, no como término |
| `analysis/lut/g97/looks.npz` + 157 JPEG de `analysis/camera-dumps` | rejilla, nodos al tope, coste de invertir curva y LUT | los JPEG son el render de la cámara, no la escena |

Lo que **no** se puede hacer aquí: recalcular los ΔE por píxel (las tomas y `DSC04262.ARW` no están versionadas) ni medir el
adaptador por separado (necesita los ARW, [G119 §4](../docs/gui/g119-film-look-color-premisa.md)).

## 2. Reproducción de la diferencia medida

El modelo del núcleo dice que la receta **se suma** a la LUT (la LUT solo mueve ±0,1875 de croma, ±37,5 % del medio rango:
[G119 §1](../docs/gui/g119-film-look-color-premisa.md)). Si eso es cierto, las tres columnas medidas tienen que cerrar en
cuadratura. Cierran:

| Comprobación | Resultado |
|---|---|
| ΔE(foto,ref) frente a √(ΔE(foto,LUT)² + ΔE(LUT,ref)²) | **RMS 0,40 · máx 1,13 · r 0,951** (38 looks) |
| Con la receta de RecipeLab, el modelo predice la foto | media **8,30** frente a **8,09** medido; RMS del error por look **1,77** |
| Sin receta (lo que escribe 4.34) | media **5,54** = ΔE(LUT,ref); la descomposición independiente da 5,55 |

El residuo de la cuadratura **no es aleatorio**: es positivo en los 24 looks con DRO Auto (+0,2…+0,5) y negativo en los 13 con
DRO 3 (−0,2…−0,7). Es lo que se espera si la desviación de la receta y la de la cadena no son exactamente ortogonales: con
DRO 3 la receta empuja el tono **a favor** del error de la cadena y con DRO Auto **en contra**. Se ve en la tabla de §5.

`tabla.txt` del directorio de evidencia trae la tabla completa por look; `informe.json`, lo mismo en JSON.

## 3. Separación de causas

| Causa | Medida | Veredicto |
|---|---|---|
| **DRO de la receta** | ΔL\* medio por nivel: Off **+1,8** (1 look) · nivel 3 **+2,68** (13) · Auto **−1,19** (24) | **Sí, real y grande**: reproduce las cifras de FILM-11 (+2,7 / −1,2). Quitarlo solo: 8,09 → 6,89 (**1,21** de mejora) |
| **A-B / G-M** | b\*: **+1,99 por unidad de A-B** (R² 0,48); G-M +0,26 (no significativo); módulo medio del bloque **1,97** | **Sí en la media, no por look**: el deja-uno-fuera (3,99) es igual que la desviación típica (4,19) ⇒ **NO_VERIFICADO** como atribución por look. Quitarlo solo *empeora* (−0,21): con el sesgo común presente, A-B estaba compensando parte de él |
| **Estilo + saturación + contraste** | módulo medio **2,09**, casi todo ΔC (−0,58); sin correlación con A-B/G-M (cos −0,08) | **No identificable**: saturación y contraste están confundidos con la familia de look (Portra/ Eterna/ Fuji Sim) y el estilo es una categórica de 14 niveles para 38 muestras ⇒ **NO_VERIFICADO** |
| **Kelvin (modo K)** | 1 solo look (Vision3 500T a 3200 K): b\* **−17,9** medido | **Sí, y es el caso extremo**: 15,9 → **4,7** al quitarlo. Es el 100 % de la mejora máxima |
| **Orden LUT / curva / gamma** | invertir curva y LUT cambia la salida **2,77 ΔE de media** (9,53 en el peor, Eterna Vivid 250D), sobre 8 000 px reales | **Load-bearing, y está verificado al derecho**: la tabla de la gamma extendida se indexa por la **salida de la gamma** (`T[gamma[x]]`, Unicorn sobre el código real, [G92 §1](../docs/gui/g92-auditoria-cadena-color-lut-general.md)) y la LUT del ISP va después. El modelo `aplica_hw` hace exactamente eso |
| **Rango de la LUT 5×9×9** | 9,2 % de nodos al tope (11–295 por look); 1 Δb\* en gris medio pide **0,0075 de Cb = 4 %** de los ±0,1875; cadena frente al `.cube` 33³: **0,43–0,75 ΔE** | **No es el límite**: sobra recorrido para el sesgo común y la cuantización cuesta medio ΔE |
| **Sesgo común (b\*, C\*)** | intercepto de b\* **−1,92**; el modelo de la receta no lo explica (LOO ≈ sd); C\* medio **−3,0** sin término que lo cubra | **NO_VERIFICADO**: o es de la cadena/adaptador o es de la referencia. Es la mayor parte del 5,54 que queda y **no se corrige a ciegas** |

Escenarios con el modelo (el "todo" es lo que escribe 4.34):

| Receta aplicada | ΔE medio | Mejora | Peor look |
|---|---|---|---|
| La medida (RecipeLab) | 8,30 | — | 15,9 |
| Solo sin DRO | 6,89 | 1,21 | 9,9 |
| Solo sin A-B/G-M | 8,31 | −0,21 | 10,5 |
| Solo sin saturación+contraste+estilo | 8,41 | −0,32 | 11,1 |
| **Neutra (4.34)** | **5,54** | **2,56** | **7,1** |

## 4. El arreglo: qué cambia y por qué

**Qué**: con un look activo, el CFW no escribe color ni tono nativos — balance AWB sin desplazamiento, estilo Estándar,
contraste y saturación 0, DRO Off (`film_userland.receta_gui`, G119). El look queda entero en la curva T y en la LUT 5×9×9,
que se ajustaron **sobre el JPEG Estándar**.

**Por qué baja el ΔE**: la receta caía sobre una premisa que no estaba en la cámara al medir. Con ella, la foto no era lo que
la tabla reproduce, era «tabla + un ajuste que nadie modeló»: ΔE(foto, LUT) llega a **15,1** (Vision3 500T) y de media 5,79.
Al quitarla, la foto es la cadena, y la cadena frente a la película está medida en **0,33–1,12** (media 0,64) sobre 8 000 px
reales contra el objetivo del adaptador ([`fidelidad.json`](../analysis/lut/g97/fidelidad.json)).

**Dónde está en bytes**: `viewUnified2.so` del paquete 4.34, offset `0x7D7FA0`, 41 filas `i16[9]`; la cadena hasta el paquete
la da `build/cfw434/verifica-434.json` (`usr.cambiados` incluye `/lib/viewUnified2.so`, `reconstruye.distintos` = 0). El
detalle, en [`receta-paquete-434.json`](../analysis/lut/g97/receta-paquete-434.json).

**Prueba roja → verde** (10 pruebas nuevas en `tests/lut/test_film_medida.py`). Se revierte `receta_gui` a la forma anterior a
G119 y se corre la suite:

| Estado | Qué falla | ΔE predicho |
|---|---|---|
| ROJO (receta de RecipeLab) | `test_la_camara_escribe_receta_neutra`, `test_paquete_434_lleva_la_receta_neutra`, `test_sin_receta_baja_el_de_en_los_38` (**15/38**) | 8,09 → **8,30** (no baja) |
| VERDE (4.34) | 10 pasan | 8,09 → **5,54** (38/38) |

Salidas: [`rojo.txt`](evidence/film-looks-20261208/rojo.txt) y [`verde.txt`](evidence/film-looks-20261208/verde.txt).

## 5. ΔE predicho por look (antes → después)

ΔE2000 medio, foto real contra la referencia. «Antes» es la columna medida del 01-12; «después», el modelo con la receta que
escribe 4.34; «pitágoras» es la comprobación independiente de §2.

| # | Look | DRO | A-B | G-M | Antes | Después | Pitágoras |
|---|---|---|---|---|---|---|---|
| 1 | Ektachrome | 6 | −1 | 0 | 10,3 | 6,3 | 6,8 |
| 2 | Ektar 100 | 6 | 0 | 0 | 8,7 | 6,2 | 6,4 |
| 3 | Gold 200 | 6 | 3 | 1 | 6,7 | 6,2 | 6,3 |
| 4 | Kodachrome | 6 | −1 | 0 | 9,9 | 6,2 | 6,7 |
| 5 | Portra 160 | 6 | 1 | −1 | 8,3 | 6,0 | 6,4 |
| 6 | Portra 400 | 6 | 3 | 1 | 8,7 | 6,2 | 6,6 |
| 7 | Portra 800 | 6 | 1 | 1 | 8,8 | 6,2 | 6,7 |
| 8 | Portra800 +1 | 6 | 1 | 1 | 9,4 | 6,4 | 6,9 |
| 9 | Portra800 +2 | 6 | 1 | 1 | 9,9 | 6,6 | 7,0 |
| 10 | Ultramax 400 | 6 | 0 | 1 | 8,6 | 6,2 | 6,3 |
| 11 | Verita 200D | 3 | 2 | 0 | 6,3 | 5,0 | 4,8 |
| 12 | Vision3 200T | 3 | 2 | 3 | 8,4 | 4,8 | 5,4 |
| 13 | Vision3 250D | 3 | 2 | 0 | 6,1 | 4,9 | 4,6 |
| 14 | **Vision3 500T** | 3 | 0 | 0 | **15,9** | **4,7** | 5,0 |
| 15 | Vision3 50D | 6 | −1 | −1 | 8,3 | 5,0 | 5,0 |
| 16 | C200 | 6 | −1 | 1 | 8,3 | 5,6 | 5,6 |
| 17 | Pro 400H | 6 | −1 | 1 | 7,7 | 5,6 | 5,5 |
| 18 | Provia 100F | 6 | 0 | 0 | 7,9 | 6,3 | 6,5 |
| 19 | Velvia 100 | 6 | 0 | 0 | 9,5 | 6,8 | 6,9 |
| 20 | X-Tra 400 | 6 | 1 | 1 | 6,8 | 5,7 | 5,5 |
| 21 | Eterna 250 | 3 | 0 | 0 | 7,0 | 4,5 | 4,1 |
| 22 | Eterna 250D | 3 | 0 | 0 | 7,1 | 4,5 | 3,8 |
| 23 | Eterna 400 | 3 | 0 | 0 | 6,7 | 4,3 | 3,2 |
| 24 | Eterna 500 | 3 | 0 | 0 | 7,3 | 4,5 | 4,3 |
| 25 | Eterna V160 | 3 | 2 | 0 | 6,2 | 4,5 | 4,4 |
| 26 | Eterna V250D | 3 | 2 | 0 | 6,1 | 4,5 | 4,0 |
| 27 | Eterna V500 | 3 | 2 | 0 | 6,2 | 4,6 | 4,4 |
| 28 | F-64D | 3 | 2 | 0 | 6,9 | 5,0 | 4,7 |
| 29 | Reala 500D | 6 | 0 | 0 | 6,4 | 4,5 | 4,1 |
| 30 | Astia | 6 | 1 | 0 | 8,0 | 5,9 | 5,8 |
| 31 | Classic Chr. | 6 | 3 | 1 | 6,8 | 5,6 | 6,0 |
| 32 | Classic Neg | 6 | −1 | 1 | 8,2 | 5,4 | 5,8 |
| 33 | Eterna | 3 | 0 | 0 | 8,6 | 5,8 | 5,3 |
| 34 | Eterna BB | 0 | 0 | 0 | 5,9 | 4,5 | 4,2 |
| 35 | Pro Neg | 6 | 0 | 0 | 7,8 | 5,8 | 5,5 |
| 36 | Provia | 6 | 0 | 0 | 8,0 | 5,8 | 5,4 |
| 37 | Reala Ace | 6 | 0 | 0 | 8,7 | 6,7 | 6,3 |
| 38 | Velvia | 6 | 0 | 0 | 11,2 | 7,1 | 7,4 |
| | **media** | | | | **8,09** | **5,54** | 5,55 |

## 6. Plan de confirmación en cámara (5 tomas, sin hacerlas)

Objetivo: cerrar el 5,54 que queda y decidir si el sesgo común es de la cámara o de la referencia. Misma escena, luz, ISO 100,
f/5.6, AWB, trípode, **cada toma con el CFW 4.34** (receta neutra ya incluida) y su RAW.

| # | Toma | Ajustes | Qué decide |
|---|---|---|---|
| T1 | Carta de grises (o pared gris mate) **sin look** y **con un look** (Provia), RAW+JPEG | AWB y luego **WB fijo 5500 K**, DRO Off, estilo Estándar | el sesgo común de b\* y C\* (§3): si sale con el mismo signo y tamaño que en la referencia, es de la cadena y **entonces sí** se corrige el residuo en la LUT; si desaparece al fijar el WB, era el adaptador/referencia |
| T2 | La misma escena del 01-12 con **los 6 looks de los extremos** (Velvia, Ektachrome, Portra 160, Eterna 400, Vision3 500T, Gold 200) | como en 01-12 | comprobar que el ΔE real–ref baja a la banda predicha (4,3–7,3) y que **Vision3 500T** deja de ser 15,9 |
| T3 | Idem con **DRO 3 forzado a mano** en dos looks (Provia 100F y Eterna 250) | DRO nivel 3 en el menú de la cámara | confirma la causa del DRO: +2,7 L\* y ΔE +1,2…+1,5, ahora **sin** el CFW escribiéndolo |
| T4 | Idem con **A-B = +3 y G-M = +1** a mano en Provia 100F | desplazamiento de balance en cámara | confirma el +1,99 de b\* por unidad y su R² (el término peor atribuido) |
| T5 | Idem con **estilo Vivid** en Provia 100F (con el look activo el estilo se fuerza a Estándar) | menú de estilo antes de elegir el look | comprueba que el CFW neutraliza de verdad el estilo; si el look cambia, el gancho `setCreativeStyle` no está entrando |

Criterio de cierre de E5: en T2, ΔE real–ref **≤ ΔE(LUT,ref) + 1** en los 6 (o sea, la foto es la cadena) y, con T1, el sesgo
común atribuido. Los scripts de la evidencia del 02-12 sirven tal cual para medir.

## 7. Revelador APROX (modelo del CFW, **no** del BIONZ)

`film_medida.hoja()` aplica la cadena que el CFW escribe en `av-cam` (T sobre el código de gamma + LUT 5×9×9 trilineal) a un
JPEG real de la cámara y deja la hoja de contactos de los 41 looks:
[`hoja-looks.jpg`](evidence/film-looks-20261208/hoja-looks.jpg) (7×6, 240 px por look, base
`analysis/camera-dumps/20261026-235154-T025-barrido-velocidades/1_1000.jpg`).

Es **modelo del CFW**, no del BIONZ: no hay grano ni nitidez nativos, no hay el resto del ISP y no sustituye a la toma. Sirve
para dos cosas: mirar los looks (no se había hecho: FILM-11 §4) y comprobar que las diferencias que el modelo predice se ven
donde toca — Vision3 500T sale claramente frío y los tres B/N en gris.

## 8. NO_VERIFICADO y qué haría falta

1. **El sesgo común de b\* (−1,92) y de C\* (−3,0)**. O es de la cadena/adaptador o es de la referencia. Falta: los ARW de la
   tanda (`DSC04262.ARW` + los de T1) para separar el error del adaptador del de la LUT, o T1.
2. **La atribución por look de A-B/G-M, saturación y contraste**: la tabla tiene 38 muestras y las familias están confundidas
   (LOO ≈ sd). Falta un barrido de un mismo look con A-B, G-M, saturación y contraste movidos uno a uno: es T4/T5.
3. **Los tres B/N** (Tri-X, HP5, Acros) no fuerzan estilo (`receta_gui` devuelve estilo 0, FILM-5/G119 §8): el monocromo lo
   pone el ajuste nativo del usuario. Si el usuario tiene un estilo de color, la premisa «base Estándar» **no** se cumple para
   esos tres. No se ha tocado (es diseño, no defecto), pero queda anotado.
4. **El `T` del look se indexa por la salida de la gamma**: verificado con Unicorn sobre el código real ([G92](../docs/gui/g92-auditoria-cadena-color-lut-general.md)),
   **no** medido en la cámara. Si la cámara indexara por lineal, el modelo se apartaría 2,77 ΔE de media: lo dirime T1/T2.
5. **No hay nada medido con la receta neutra en la cámara**: todo el «después» es modelo. Es lo que cierran T1–T5.

## 9. Reproducir

```bash
python3 scripts/lut/film_medida.py                        # tabla por look + causas
python3 scripts/lut/film_medida.py --json /tmp/i.json     # lo mismo en JSON
python3 scripts/lut/film_medida.py --hoja /tmp/hoja.jpg   # hoja de contactos de los 41 looks
python3 -m pytest tests/lut/test_film_medida.py -q         # 10 pruebas (verde con la receta neutra)
```
