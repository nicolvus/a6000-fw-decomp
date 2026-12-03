# G122 — Auditoría de la cadena de color de los looks y qué mejora sí mueve la aguja (02-12-2026, MEDIDO)

Pregunta: cómo funciona lo que tenemos, qué se puede mejorar, cómo se haría, para qué, qué resultados caben esperar y **dónde está el techo que ya no
se puede pasar**. Todo lo que sigue está medido con el mismo juez (ΔE2000) sobre 3 000 píxeles reales de 156 fotos, salvo donde se indica.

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

## 3. La mejora que sí mueve la aguja

### P1 — Salida sin pérdida en `lutjpg` (para revelar en el PC). Recomendada.

**Qué:** añadir a `lutjpg` una salida sin pérdida (PPM/PAM de 16 bits, y PNG 16 bits después si se quiere comprimir) junto al JPEG de ahora.

**Cómo:**
1. En `lutjpg.c`, tras `textura_aplica`, escribir el búfer como PPM/PAM 16 bits (sin dependencias: 3 líneas de cabecera y escritura por filas) en vez
   de pasar por `jpeg_write_scanlines`. Los valores ya son 8 bits; para 16, aplicar el `.cube` sobre los 8 bits del JPEG de entrada y guardar en 16 no
   aporta nada nuevo salvo el grano fino: la ganancia real es **no recomprimir**.
2. Reutilizar la ruta de `-t` (ya bufferiza la imagen entera) y `lutjpg.py` para compilar y cronometrar.
3. Medir con `tests/test_g91_lutjpg.py`: ΔE del PPM frente a la referencia tetraédrica ≈ 0 (sin pérdida) y tiempo por foto en `qemu-arm`.

**Para qué:** que el look quede 1:1 con el film cuando el revelado es en el PC, sin el peaje del JPEG.

**Resultados posibles:** ΔE ≈ **0,10** (el del `.cube` 33³) + lo que imponga la profundidad elegida: **0,29** si se guarda a 8 bits, **~0,10** a 16 bits
frente al 0,61 que da la cámara hoy. Tiempo: la textura ya cuesta 27 s en `qemu-arm` a 24 MP; escribir PPM sin comprimir añade 72 MB de escritura.

**Riesgos:** el archivo no se ve en la cámara (ni miniatura ni reproducción), y 16 bits duplica el tamaño. No sirve para fotografía “desde la cámara”.

### P2 — Dos LUTs 5×9×9 en serie dentro del ISP (medido en el simulador: 0,63 → 0,42)

**Qué:** si la cadena de tono admite **un segundo punto de aplicación** de LUT, componer dos 5×9×9 da más resolución efectiva sin tocar el flujo ni el
archivo: la foto sigue saliendo de la cámara como siempre.

**Cómo:** (1) localizar/verificar en `av-cam` una segunda etapa con la misma geometría (hoy se usa una; las SRAM tienen 8 bancos y hay ranuras de curva
libres); (2) ajustar las dos LUTs por descenso alternado — es lo que hace `scripts/lut/doble_lut.py` —, empaquetar las dos en el blob y medir en
Unicorn.

**Resultados posibles (medidos en el simulador, 8 films):** **0,633 → 0,422** con las dos cuantizadas; **0,376** sin cuantizar. Por film, de 0,50–0,75
a 0,32–0,52. Es una mejora del **33 %** sin cambiar ni el flujo ni el archivo.

**Riesgo:** depende de que exista esa segunda etapa; si no existe, no hay nada que hacer por esta vía (y entonces el techo es el de §4).

### P3 — Lo que NO hay que hacer

Aplicar el `.cube` y guardar JPEG: 0,7–0,9, **peor** que el 0,61 actual. Solo tiene sentido con salida sin pérdida (P1).

## 4. El límite máximo: dónde ya no se puede avanzar

1. **La rejilla del ISP no crece.** 5×9×9 es el máximo del mapa de bancos: las SRAM van con paso 0x200/0x100 (≤128 y ≤64 palabras) y 5×9×9 usa
   75/60/60/48/50/40/40/32; **+1 en cualquier eje desborda** (G90 §C, VERIFICADO en bytes). Ni más nodos, ni más bits, ni otro espacio de color sin
   otro hardware. Con una LUT, el suelo en cámara es ≈ **0,61**.
2. **Con dos LUTs, ≈0,42** y ahí se acaba: el mismo simulador sin cuantizar da 0,376, así que el margen que queda por ajuste es de centésimas.
3. **Por software el suelo lo pone el archivo, no el color:** 16 bits sin pérdida ⇒ ~0,10; 8 bits ⇒ 0,26; JPEG ⇒ +0,60 (0,7–0,9 en total). No hay
   forma de bajar de 0,60 si el destino es un JPEG reescrito.
4. **Por debajo de todo eso está el adaptador** escena→objetivo (θ y M ajustados sobre pares ARW+JPEG): no está medido aquí porque no hay ningún ARW en
   el árbol, y es el candidato a dominar cualquier mejora futura. Con `sosang_a6000.par()` se puede medir en cuanto haya un ARW.
5. **El objetivo no es un negativo escaneado, es una LUT de 33³** de spektrafilm/Fujifilm. Perseguir «1:1 con el film original» más allá de 0,10 exige
   densitometría propia (escaneos con carta), no más ajuste: ese es el límite de lo que este proyecto puede afirmar.

## 5. Límites de este análisis

- Todo estático y en el simulador; la única prueba en cámara pendiente es FILM-11.
- `doble_lut.py` es una prueba de viabilidad con descenso alternado simple: sus 0,42 son una cota realista, no el óptimo.
- La sensibilidad `lut_paso` (1,481) es a un paso **global** en las tres componentes: no es el error de la cuantización (G90 lo mide en +0,02), sino
  cuánto se nota un paso, y sirve para explicar por qué el ajuste entero importa.
- Los `.cube` de 65³ no existen en el proyecto: el 0,033 es el techo de resolución de esa geometría, no un look.
