# G122 — Auditoría de la cadena de color de los looks y qué mejora sí mueve la aguja (02-12-2026, MEDIDO)

Pregunta: cómo funciona lo que tenemos, qué se puede mejorar, cómo se haría, para qué, qué resultados caben esperar y **dónde está el techo que ya no
se puede pasar**. Restricción del usuario (03-12-2026): **todo el proceso tiene que ser en la cámara, nada de procesamiento externo**. Eso descarta la
salida sin pérdida en el PC y deja solo lo que el ISP puede hacer con la foto dentro del cuerpo. Todo lo que sigue está medido con el mismo juez (ΔE2000) sobre 3 000 píxeles reales de 156 fotos, salvo donde se indica.

## 1. Cómo funciona hoy

```
escena de la cámara (adaptador θ/M, ajustado sobre pares ARW+JPEG)
  → XYZ → V-Gamut → V-Log                                    (fórmula exacta)
  → .cube del film 33³ (spektrafilm / Fujifilm oficial)      (objetivo, 33³)
  → sRGB de referencia
  ─────────────────────────────────────────────────────────────
  y en la cámara, desde esa misma referencia:
  → curva 1D de 2 048 códigos con 10 bits (gamma extendida, c68[8])
  → LUT 3D 5×9×9, 405 nodos, deltas en s7 ±64 (ISP)
  → blob → JPEG
```

Cuatro decisiones sostienen el diseño: el tono va en la **curva 1D** (barata, 2 048 puntos), el color por zona en la **LUT 3D** (405 nodos), el
monocromo va **solo** por la curva (FILM-5: con croma 0 la LUT no tiene nada que mover) y la textura (FILM-3) va **después**, por software.

## 2. Auditoría: cuánto error mete cada etapa

| Etapa | ΔE2000 medio | Lectura |
|---|---|---|
| **Look real en cámara** (curva + LUT 5×9×9) | **0,614** | lo que hay |
| Solo la curva 1D, sin LUT, en el eje gris | 2,936 | la curva sola no reproduce el tono del film: el color y parte del tono los pone la LUT |
| Sensibilidad de la LUT a **un** paso s7 (en las tres componentes) | 1,481 | un paso ya se ve; el ajuste tiene que acertar el entero |
| Cuantización s7 (medido en G90: enteros en ΔE) | **+0,02** | despreciable |
| Submuestreo de la LUT a 405 nodos (medido en G90) | **0,30–0,66** | **el grueso del error**, y coincide con el 0,614 de hoy |
| Mismo look como `.cube` 33³ por software | 0,097 | el color es casi exacto |
| `.cube` 65³ | 0,033 | resolución de sobra |
| Redondeo a **8 bits** (lo que se escribe a un JPEG) | **0,262** | suelo de precisión del archivo |
| `.cube` 33³ + 8 bits | 0,286 | el 8 bits se come la ventaja del cubo |
| **Recompresión JPEG** q=100 4:4:4 | **0,601** | peaje de reescribir un JPEG |
| Recompresión JPEG q=98 | 0,714 | |
| Recompresión JPEG q=95 4:2:0 | 1,019 | |

**Conclusión de la auditoría:** el error de hoy (0,61) **no** viene de la cuantización ni de la curva, viene de que 405 nodos no llegan a describir el
look (G90 ya lo atribuyó así: 0,30–0,66 el submuestreo, +0,02 la cuantización). Y el camino «obvio» —aplicar el `.cube` por software— **empeora el
resultado final**: el color baja a 0,10, pero el JPEG que hay que reescribir devuelve 0,60 y el 8 bits 0,26 ⇒ **0,7–0,9**, peor que el 0,61 actual.

## 3. Qué se puede mejorar dentro de la cámara (y qué está descartado por medición)

Con la restricción «todo en cámara» el espacio es el que da el ISP, y ya está casi agotado. Las tres vías que quedaban, una por una:

### V1 — Salida sin pérdida. **Descartada por el requisito.**
Daba 0,10–0,29 en lugar de 0,61, pero exige revelar fuera de la cámara. Fuera.

### V2 — Dos LUT 5×9×9 en serie. **Descartada por hardware.**
El simulador decía que bajaría de 0,633 a 0,422, pero en `av-cam` **no hay dónde ponerla**: la LUT se escribe en un solo sitio (405 palabras, `0x654`,
verificado en bytes) y el propio G90 cierra la puerta: «sin 1D posterior ni otra LUT en `av-cam`» (§43); G93 añade que «no hay otra LUT 3D grande en
`av-cam` de la A6000». Los 8 bancos son los 8 vértices del mismo retículo, no 8 etapas. Tampoco hay curvas por canal: el firmware compone **una sola**
curva de 512 puntos para R, G y B (G92 §8). Sin segunda etapa, 0,61 sigue siendo el suelo.

### V3 — Co-optimizar la curva 1D y la LUT. **Probada y empeora.**
Hoy el reparto es secuencial (la curva hace el tono del neutro y la LUT el residuo). Se probó a alternarlas (`scripts/lut/coopt_curva_lut.py`):
**0,505 → 0,855** en Astia. Reajustar los 405 nodos sin el modelo y los pesos de `lut_opt` sobreajusta; el reparto que hay es mejor. No hay margen
por ajuste.

### V4 — Hardcodear la textura: mesa de tablas en vez de cálculo (`-r`). **Hecho y medido: 30,3 s → 15,5 s.**
El único cálculo de verdad que quedaba en la cámara era la textura de FILM-3 (`lutjpg -t`), porque el look en sí ya está horneado en el blob (405
nodos + curva) y lo aplica el ISP sin coste de CPU. Se ha añadido un **modo de coste mínimo** que cambia cálculo por tablas:

| Etapa | Antes | Ahora (`-r`) |
|---|---|---|
| Grano | hash de coordenadas por píxel (6 ops + módulo) | **mosaico de 512×512** pregenerado una vez (256 KB), `& 511` y módulo |
| Viñeta | `d²` por píxel | **dos tablas separables** (`fx[x]`, `fy[y]`, una vez por foto) y una multiplicación |
| Halation/bloom | box de 2 pasadas a resolución completa | **máscara a 1/8** (64× menos píxeles) y bilineal al alza |
| Recorridos | tres pasadas (halo, viñeta, grano) | **una sola pasada** para viñeta + grano |

**Medido:** en el binario ARM real bajo `qemu-arm` sobre un JPEG de 24 MP, **30,3 s → 15,5 s** por foto (−49 %); en x86 nativo, 1,64 s → 0,80 s
(−51 %). Y la salida es **el mismo byte**: grano y viñeta idénticos por construcción (el mosaico usa el mismo patrón periódico que la versión normal,
y la viñeta separable es álgebra exacta); el halo a 1/8 da **0 LSB de diferencia** a 24 MP y ≤3 LSB en un recorte pequeño (0,002 ΔE).
`tests/test_g120_textura.py` fija las tres cosas.

**Para qué:** que la cámara gaste lo mínimo en la única etapa que aún calcula, y que el coste sea predecible.
**Resultado:** −49 % de tiempo con la misma imagen. **Límite:** el mosaico de 512 hace el grano periódico (invisible: grano de 1 px), y el halo a 1/8
solo es exacto cuando la máscara de luces es de baja frecuencia, que es el caso de una foto real; en una imagen sintética de alta frecuencia se desvía.

### V5 — Lo único que queda vivo: el look **no está corregido en vídeo ni en la vista en vivo**.
La LUT y la curva son **las mismas** para foto y vídeo (un búfer por modo, `+0x8c8 + n·0x654`, y la etapa es idéntica en vivo y en foto, G94 §8/§39),
pero la **gamma sí cambia por modo**: foto y vídeo difieren entre 134 y 437 niveles de 1 023 (G94 §47) y el look se ajustó asumiendo la gamma de foto
(modo 0). Es decir: en la foto el look es el que se midió (0,61) y en **vídeo y vista en vivo el mismo look va sobre otra gamma**, así que no es el
mismo color.

**Cómo se haría:** ajustar una **curva por modo** (la tabla de 1 024 códigos de la ranura `c68[8]` para el modo 1, y la de foto como está) y, si el
búfer por modo lo permite, una LUT por modo también; empaquetar las dos en el blob y comprobar en la vista en vivo que el aspecto coincide con la foto.
**Finalidad:** que un look elegido se vea igual en la pantalla, en la foto y en el vídeo. **Resultado esperable:** no cambia el 0,61 de la foto; corrige
la deriva de vídeo/LV, que hoy no está medida (falta la curva del modo 1 en el árbol). **Riesgo:** que el firmware recomponga el tono y devuelva el
índice de foto (G98 §7) — hay que verificarlo en la cámara.

## 4. El límite máximo: dónde ya no se puede avanzar

1. **La rejilla del ISP no crece.** 5×9×9 es el máximo del mapa de bancos: las SRAM van con paso 0x200/0x100 (≤128 y ≤64 palabras) y 5×9×9 usa
   75/60/60/48/50/40/40/32; **+1 en cualquier eje desborda** (G90 §C, VERIFICADO en bytes). Ni más nodos, ni más bits, ni otro espacio de color sin
   otro hardware.
2. **No hay una segunda etapa donde poner otra LUT** (G90 §43, G93 §13, VERIFICADO) ni **curvas por canal** (G92 §8, VERIFICADO). Se acaban ahí las
   dos ideas que podrían haber bajado de 0,6.
3. **Con una LUT, el suelo en foto es ≈0,61** y no se ha encontrado margen por ajuste: la cuantización aporta +0,02 (G90) y alternar curva y LUT
   empeora (§3, V3). Lo que queda del error es el submuestreo a 405 nodos, y eso es el formato.
4. **Por software dentro de la cámara no hay atajo:** `lutjpg` corre en la cámara, pero reescribe un JPEG y eso cuesta **0,60** (medido) más 0,26 de
   8 bits: 0,7–0,9, peor que el 0,61 del ISP. Como la cámara solo guarda JPEG, ese peaje no se puede evitar en el flujo normal.
5. **Por debajo de todo eso está el adaptador** escena→objetivo (θ y M, ajustados sobre pares ARW+JPEG): no está medido aquí porque no hay ARW en el
   árbol, y es el candidato a dominar cualquier mejora futura. Con `sosang_a6000.par()` se puede medir en cuanto haya uno.
6. **El objetivo no es un negativo escaneado, es una LUT de 33³.** Pedir más de 0,1 exige densitometría propia, y eso tampoco se hace en la cámara.

## 5. Límites de este análisis

- Todo estático y en el simulador; la única prueba en cámara pendiente es FILM-11.
- `doble_lut.py` es una prueba de viabilidad con descenso alternado simple: sus 0,42 son una cota realista, no el óptimo.
- La sensibilidad `lut_paso` (1,481) es a un paso **global** en las tres componentes: no es el error de la cuantización (G90 lo mide en +0,02), sino
  cuánto se nota un paso, y sirve para explicar por qué el ajuste entero importa.
- Los `.cube` de 65³ no existen en el proyecto: el 0,033 es el techo de resolución de esa geometría, no un look.
