# FILM-11 — Tomas reales de la cámara frente a la referencia del look (38 looks, CFW Film)
Fecha: 02-12-2026 (tomas del 01-12-2026). **Sin cámara en esta sesión**: solo análisis offline de fotos ya hechas.
Fotos: `test images/01-12-2026/` (no versionadas): base `DSC04221.JPG` + `DSC04262.ARW` sin look; `DSC04222…04260.JPG` con los 38 looks en el orden del menú Film Simulation (falta el 4238: toma extra, el hueco de 13 s entre 4237 y 4239 lo confirma).
Evidencia y scripts: [`evidence/film-tomas-vs-referencia-20261202/`](evidence/film-tomas-vs-referencia-20261202/).

## 0. Resumen
- El orden de las 38 tomas coincide con `film_userland.FILAS` (Kodak 15, Fujifilm 14, Fujifilm Sim 9). Velvia es el último y el más saturado; Vision3 500T el más saturado de Kodak.
- Con las tomas alineadas (SIFT + homografía; 84 % de la imagen común) el ΔE2000 medio de la foto real contra la referencia (película aplicada a la escena del RAW) es **6–16**; la LUT simulada sobre el JPEG base ya se queda en **4,3–7,3** (margen de ajuste de la LUT).
- **DRO:** los 13 looks con DRO=3 salen **+2,7 L\*** más claros que la referencia; los 24 con DRO=6, −1,2 L\*. La regresión con los parámetros de receta explica el 88 % de ΔL.
- **Color:** −4,0 de b\* y −3,0 de croma de media. La familia Portra queda casi gris (C\* 0,5–1,5 frente a 7–9). A-B explica una parte (≈ +2 de b\* por unidad, R² 0,48); queda un sesgo de −2,7 con A-B = 0.
- La receta se modela bien como 3×3 lineal + curvas por canal sobre la salida de la LUT (ΔE 1,1–2,5; Velvia 4,0): la receta suma un desplazamiento de color/tono a la LUT, que ya traía el suyo (G110 §5).
- **Intento de corrección: fallido.** Reajustar la LUT con el objetivo precompensado (inverso de la receta) empeora casi todos los looks (ΔE LUT–ref 14–48): el inverso pide saturaciones fuera de gama que la LUT 5×9×9 no reproduce. No se cambia `looks.npz` (`analysis/lut/g97/`).
- **Pendiente real:** corregir `RECIPELAB` (DRO, A-B, G-M) y repetir las tomas. No se puede validar sin cámara.

## 1. Método
1. `cmp2.py`: base JPEG a 1500×1000; RAW (`rawpy`, XYZ lineal, `half_size`) registrado con `sosang_a6000.registra` y ganancia `_ganancia`; todo a 750×500. Tras el primer paso las tomas salían desplazadas hasta 70 px (a mano), por lo que sus ΔE eran inválidos.
2. `cmp3.py`: alineación de cada toma con la base (CLAHE + SIFT + homografía RANSAC; 417–1480 inliers) y máscara común.
3. `cmp4.py`: por look, en Lab: ΔE2000 de la foto real contra (a) la referencia `sosang_a6000.referencia`, (b) la LUT simulada `aplica_hw` sobre el JPEG base, y L\*, C\*, a\*, b\* medios. Orden de looks = `film_userland.orden()` (el del menú, no el del catálogo del sitio).
4. `corr.py`: regresión de ΔL, ΔC, Δb\*, Δa\* contra A-B, G-M, saturación, contraste, DRO y modo Kelvin (`RECIPELAB`).
5. `fitg.py`: modelo de la receta (3×3 lineal + curvas de 9 nodos por canal) de la LUT simulada a la foto real. `corrige.py`: intento de recomponer la LUT con ese modelo invertido (negativo, ver §3).

## 2. Resultado por look (real = foto de la cámara; LUT = `aplica_hw`; ref = película sobre la escena del RAW)
Δ = real − ref, medias sobre la máscara común. DRO/A-B/G-M son los de la receta.
| # | Toma | Look | DRO | A-B | G-M | ΔE real–ref | ΔE real–LUT | ΔE LUT–ref | ΔL* | ΔC* | Δb* |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 4222 | Ektachrome | 6 | -1 | 0 | 10.3 | 7.7 | 6.3 | -2.4 | -3.8 | -8.4 |
| 2 | 4223 | Ektar 100 | 6 | 0 | 0 | 8.7 | 5.9 | 6.2 | -0.6 | -1.9 | -6.2 |
| 3 | 4224 | Gold 200 | 6 | 3 | 1 | 6.7 | 2.4 | 6.2 | -0.4 | +0.3 | +1.7 |
| 4 | 4225 | Kodachrome | 6 | -1 | 0 | 9.9 | 7.3 | 6.2 | -1.6 | -3.3 | -8.0 |
| 5 | 4226 | Portra 160 | 6 | 1 | -1 | 8.3 | 5.3 | 6.0 | -0.3 | -6.5 | -4.8 |
| 6 | 4227 | Portra 400 | 6 | 3 | 1 | 8.7 | 5.7 | 6.2 | -0.6 | -7.7 | -5.1 |
| 7 | 4228 | Portra 800 | 6 | 1 | 1 | 8.8 | 5.7 | 6.2 | -0.6 | -7.9 | -5.7 |
| 8 | 4229 | Portra800 +1 | 6 | 1 | 1 | 9.4 | 6.4 | 6.4 | -0.8 | -9.1 | -7.4 |
| 9 | 4230 | Portra800 +2 | 6 | 1 | 1 | 9.9 | 7.0 | 6.6 | -0.9 | -10.5 | -8.5 |
| 10 | 4231 | Ultramax 400 | 6 | 0 | 1 | 8.6 | 5.8 | 6.2 | -1.1 | -5.6 | -5.6 |
| 11 | 4232 | Verita 200D | 3 | 2 | 0 | 6.3 | 4.1 | 5.0 | +2.8 | +1.6 | +2.8 |
| 12 | 4233 | Vision3 200T | 3 | 2 | 3 | 8.4 | 6.4 | 4.8 | +1.8 | +2.7 | +0.7 |
| 13 | 4234 | Vision3 250D | 3 | 2 | 0 | 6.1 | 4.0 | 4.9 | +3.0 | +1.4 | +2.3 |
| 14 | 4235 | Vision3 500T | 3 | 0 | 0 | 15.9 | 15.1 | 4.7 | +0.4 | +4.7 | -17.9 |
| 15 | 4236 | Vision3 50D | 6 | -1 | -1 | 8.3 | 6.6 | 5.0 | -1.6 | -4.6 | -7.2 |
| 16 | 4237 | C200 | 6 | -1 | 1 | 8.3 | 6.1 | 5.6 | -1.4 | -4.3 | -5.9 |
| 17 | 4239 | Pro 400H | 6 | -1 | 1 | 7.7 | 5.4 | 5.6 | -1.5 | -3.9 | -4.6 |
| 18 | 4240 | Provia 100F | 6 | 0 | 0 | 7.9 | 4.5 | 6.3 | -1.5 | -3.5 | -4.3 |
| 19 | 4241 | Velvia 100 | 6 | 0 | 0 | 9.5 | 6.5 | 6.8 | -2.4 | -2.8 | -5.7 |
| 20 | 4242 | X-Tra 400 | 6 | 1 | 1 | 6.8 | 4.0 | 5.7 | -0.1 | -3.3 | -1.7 |
| 21 | 4243 | Eterna 250 | 3 | 0 | 0 | 7.0 | 5.7 | 4.5 | +2.3 | -4.5 | -5.8 |
| 22 | 4244 | Eterna 250D | 3 | 0 | 0 | 7.1 | 6.0 | 4.5 | +2.4 | -4.0 | -5.5 |
| 23 | 4245 | Eterna 400 | 3 | 0 | 0 | 6.7 | 5.9 | 4.3 | +2.2 | -4.2 | -5.4 |
| 24 | 4246 | Eterna 500 | 3 | 0 | 0 | 7.3 | 5.9 | 4.5 | +2.5 | -4.6 | -6.3 |
| 25 | 4247 | Eterna V160 | 3 | 2 | 0 | 6.2 | 4.4 | 4.5 | +3.5 | +2.1 | +2.8 |
| 26 | 4248 | Eterna V250D | 3 | 2 | 0 | 6.1 | 4.6 | 4.5 | +3.1 | +1.6 | +2.2 |
| 27 | 4249 | Eterna V500 | 3 | 2 | 0 | 6.2 | 4.4 | 4.6 | +3.1 | +2.4 | +2.9 |
| 28 | 4250 | F-64D | 3 | 2 | 0 | 6.9 | 5.1 | 5.0 | +2.9 | +1.6 | +2.5 |
| 29 | 4251 | Reala 500D | 6 | 0 | 0 | 6.4 | 4.9 | 4.5 | -1.2 | -3.9 | -5.0 |
| 30 | 4252 | Astia | 6 | 1 | 0 | 8.0 | 5.5 | 5.9 | -0.6 | -6.7 | -5.4 |
| 31 | 4253 | Classic Chr. | 6 | 3 | 1 | 6.8 | 3.3 | 5.6 | -1.9 | -1.1 | +0.0 |
| 32 | 4254 | Classic Neg | 6 | -1 | 1 | 8.2 | 5.8 | 5.4 | -2.5 | -3.5 | -3.3 |
| 33 | 4255 | Eterna | 3 | 0 | 0 | 8.6 | 6.8 | 5.8 | +4.9 | -3.7 | -3.9 |
| 34 | 4256 | Eterna BB | 0 | 0 | 0 | 5.9 | 4.1 | 4.5 | +1.8 | -1.4 | -1.1 |
| 35 | 4257 | Pro Neg | 6 | 0 | 0 | 7.8 | 5.5 | 5.8 | -0.3 | -6.0 | -4.6 |
| 36 | 4258 | Provia | 6 | 0 | 0 | 8.0 | 5.9 | 5.8 | -0.3 | -3.3 | -5.7 |
| 37 | 4259 | Reala Ace | 6 | 0 | 0 | 8.7 | 6.0 | 6.7 | -2.3 | -4.5 | -5.1 |
| 38 | 4260 | Velvia | 6 | 0 | 0 | 11.2 | 8.4 | 7.1 | -1.6 | -1.2 | -7.5 |

Rarezas visibles en la tabla:
- Fujifilm Sim: Eterna (+4,9 L\*, ΔC −3,7) y Classic Neg (−2,5 L\*) se desvían en brillo; Pro Neg y Astia casi sin croma (C\* 0,3 y 0,8).
- Cine (DRO 3): Verita/Vision3/Eterna +1,8…+3,5 L\*; Vision3 500T tiene ΔE 15,9 y b\* −11,6 frente a +6,3 de la referencia (hipótesis: la receta a 3200 K enfría la escena; no medido).
- Gold 200 es el único con ΔE real–LUT 2,4 (receta casi neutra: A-B +3, G-M +1).

## 3. Intento de corrección y por qué falla
`corrige.py`: ajusta por look la receta (modelo de §1.5; ΔE 1,0–4,0 dentro de la muestra y 1,2–5,3 en validación: ajuste con la mitad izquierda, prueba en la derecha) y pide a `ajusta_look` una LUT que, tras la receta, dé la referencia (`G⁻¹(objetivo)`). ΔE LUT–ref con esa LUT: 6,7–48,4; en 33 de 38 looks la predicción queda peor que la foto real original. Causa: invertir la receta empuja el objetivo fuera de gama (sobre todo en Portra, Eterna y Fuji Sim, donde la receta quita casi todo el croma) y la LUT no puede ni sumar croma que el modelo da por perdido. No se guarda salida: es un resultado negativo.

## 4. Límites
- Una sola escena, de bajo croma (base C\*≈5,4): el modelo de la receta no ve saturaciones altas (Velvia 4,0–5,3 de ΔE).
- El orden de las tomas se asigna por nombre de archivo y la lista del menú; no hay metadato con el nombre del look. El EXIF Contraste/Saturación/Nitidez varía por look (la receta corre), pero no lo identifica.
- No se miró el resultado a ojo (hoja de contactos); solo estadísticas y ΔE.
- `looks.npz` no se ha tocado; nada probado en cámara con otra receta.

## 5. Siguiente paso (FILM-11)
Editar `RECIPELAB`/`film_userland.RECETA_DE` (quitar DRO=3 y el A-B/G-M de los looks afectados; ver §2), construir y repetir esta misma tanda de 38 tomas sobre la misma escena; los scripts de la evidencia sirven tal cual.
