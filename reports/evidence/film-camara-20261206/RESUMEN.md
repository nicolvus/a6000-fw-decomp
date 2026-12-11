# Film propio contra la cámara — auditoría con el modelo offline

Serie `20261206-serie-color/serie` (06-12-2026, escena fija, M f/4 ISO 6400, receta neutra), los 41 looks propios del CFW, comparados a 400 px de lado con ΔE2000. Medido con `scripts/lut/audita_camara.py`.

- **Ruido de la serie** (`base` vs `base_final`): **8.72** de ΔE2000 medio, p95 12.96 (ΔE76 de `serie_color.py` para el mismo par: 7.27; su `lab()` no linealiza el sRGB, así que 7,27 no es un ΔE2000: el listón es `ruido.de2000`).
- **Modelo T→LUT contra cámara**: media **25.37**, p95 medio 39.26, 4.26–47.35. **10/41 looks «igual»**, 31 se desvían: el modelo **NO** está por debajo del ruido como media.
- **El corte no es el género, es la curva T**: los **10 looks sin T** dan **5.37** (10/10 ≤ ruido, dL* +1.3) y los **31 con T** dan **31.82** (0/31 ≤ ruido, cámara 29.3 de L* más oscura).
- Por grupo: cine 17.94 (6/15 igual) · retrato 34.06 (0/8) · B/N 36.81 (0/3). Por familia: Kodak 25.03 · Fujifilm 19.42 · Fujifilm Sim 31.37 · B/N 36.81.
- Peor **fuji_sim_astia** (47.35), mejor **fuji_sim_eterna** (4.26). Una ganancia global (0.47) sólo baja los 31 con T a 18.93: no es exposición, es la forma de la curva.
- Los looks con LUT pero sin curva T aciertan su propio look en 10/10 casos entre los 5 primeros de 41 (4 en primero): el emparejamiento toma↔look es correcto.
- Los B/N no se pueden cerrar: sus tres tomas no son monocromas (C* [31.1, 33.7, 32.0]), el estilo B/N nativo no estaba activo. Los OF y el mod Ricoh **no se miden**: no hay tomas reales suyas.

## La gamma del ISP como pieza del modelo (`scripts/emu_pruebas/foto_film.py::aplica_isp`)

| cadena | ΔE2000 medio | looks ≤ ruido |
|---|---:|---:|
| T → LUT (la del informe) | 25.37 | 10/41 |
| gamma → T → LUT sobre el JPEG (lectura literal) | 46.19 | 0/41 |
| gamma → T → LUT sobre luz lineal | 36.89 | 0/41 |

**la gamma del firmware no es la pieza que faltaba: sobre el código empeora 25.37→46.19 y sobre luz lineal deja 36.89 (ruido 8.72); la gamma sola ya mueve la imagen 29.22 de ΔE2000 y la aclara +28.9 de L*, cuando la cámara sale más oscura**. La gamma sola (sin T ni LUT) mueve 29.22 de ΔE2000 sobre el código (L* 66.3 → 95.2) y sólo 16.95 sobre luz lineal (L* 66.3 → 82.3, o sea que la curva *es* la transferencia sRGB): en ningún caso oscurece, y la cámara sale 29,3 de L* más oscura.

**Orden de las etapas.** el orden no explica la cámara: los dos órdenes dan casi lo mismo y ninguno se acerca al listón (32.11 y 32.79 frente a 8,72): T→LUT 32.11 frente a LUT→T 32.79 en los 31 looks con T (los 10 sin T no discriminan). El índice de T que haría falta para dar el código de la cámara tampoco es un reescalado constante (0,3 en sombras → 1,0 en el blanco): la cámara aplica una curva **más contrastada** que T, no la misma en otra escala.

**Tablas.** la tabla y la T que el firmware programa en el emulador son byte a byte las del npz (look propio 1 y OF 42, 0 B distintos; la T del look 1 va de 5 a 843 de 1023, monótona; el OF 42 no lleva T) — `reports/evidence/isp-film-20261211/{medida.json,look-01.json,look-42.json}`.

**Consecuencia.** Si la cámara sigue sin coincidir, no es la tabla: es el dominio o el orden de las etapas, y descartados con cifras el dominio de las 96 palabras, la curva del firmware delante de T y el orden de las etapas, cerrarlo pide **rampas conocidas por la cadena en cámara**. Recomprobado aquí: el sha256 de la T del look 1 en el npz y el que dejó el firmware son el mismo (b7e056208a36940b…), 0 B distintos.

## Dominio de la curva T (31 looks con T; sólo cambia la etapa T, la LUT va después)

| variante | ΔE2000 | p95 | dL\* | forma (RMSE, códigos) |
|---|---:|---:|---:|---:|
| a_srgb8_actual | 32.11 | 49.04 | -29.4 | 87.7 |
| b_isp10_firmware | 28.22 | 40.84 | -16.2 | 67.4 |
| c_luz_lineal | 33.47 | 53.14 | -33.7 | 97.2 |
| d1_T_dos_veces | 29.87 | 47.01 | -24.1 | 77.9 |
| d2_8bit_salida1023 | 22.09 | 70.51 | +19.4 | 40.4 |
| d3_8bit_salida255 | 27.37 | 43.93 | -24.0 | 77.0 |
| e_a_mas_ganancia | 19.61 | 46.71 | +2.8 | 32.0 |
Mejor por forma: **e_a_mas_ganancia**, y ni así (19.61 frente al ruido 8.72); ninguna variante deja un solo look por debajo del listón: el defecto es de la cámara (etapa T), no del dominio con que el modelo la lee.

## Veredicto final por look (la mejor de las tres cadenas: 10/41 igual)

| # | look | sin gamma | con gamma | ΔE ruido | veredicto |
|---:|---|---:|---:|---:|---|
| 1 | Kodak Ektachrome 100 | 27.54 | 47.73 | 8.72 | se_desvia |
| 2 | Kodak Ektar 100 | 29.16 | 51.09 | 8.72 | se_desvia |
| 3 | Kodak Gold 200 | 33.87 | 55.65 | 8.72 | se_desvia |
| 4 | Kodak Kodachrome 64 | 28.04 | 46.50 | 8.72 | se_desvia |
| 5 | Kodak Portra 160 | 30.94 | 52.50 | 8.72 | se_desvia |
| 6 | Kodak Portra 400 | 30.26 | 51.83 | 8.72 | se_desvia |
| 7 | Kodak Portra 800 | 29.59 | 49.94 | 8.72 | se_desvia |
| 8 | Kodak Portra 800 (Push 1) | 31.34 | 52.77 | 8.72 | se_desvia |
| 9 | Kodak Portra 800 (Push 2) | 34.73 | 55.59 | 8.72 | se_desvia |
| 10 | Kodak Ultramax 400 | 38.24 | 58.92 | 8.72 | se_desvia |
| 11 | Kodak Verita 200D | 4.80 | 25.50 | 8.72 | igual |
| 12 | Kodak Vision3 200T | 23.67 | 45.41 | 8.72 | se_desvia |
| 13 | Kodak Vision3 250D | 5.32 | 21.91 | 8.72 | igual |
| 14 | Kodak Vision3 500T | 22.70 | 44.79 | 8.72 | se_desvia |
| 15 | Kodak Vision3 50D | 5.30 | 22.52 | 8.72 | igual |
| 16 | Fujifilm C200 | 28.92 | 51.21 | 8.72 | se_desvia |
| 17 | Fujifilm Pro 400H | 28.17 | 50.68 | 8.72 | se_desvia |
| 18 | Fujifilm Provia 100F | 5.97 | 17.63 | 8.72 | igual |
| 19 | Fujifilm Velvia 100 | 5.85 | 19.88 | 8.72 | igual |
| 20 | Fujifilm X-Tra 400 | 31.80 | 53.34 | 8.72 | se_desvia |
| 21 | Fujifilm Eterna 250 | 28.51 | 49.78 | 8.72 | se_desvia |
| 22 | Fujifilm Eterna 250D | 4.88 | 23.15 | 8.72 | igual |
| 23 | Fujifilm Eterna 400 | 22.76 | 42.61 | 8.72 | se_desvia |
| 24 | Fujifilm Eterna 500 | 23.85 | 45.21 | 8.72 | se_desvia |
| 25 | Fujifilm Eterna Vivid 160 | 24.00 | 46.10 | 8.72 | se_desvia |
| 26 | Fujifilm Eterna Vivid 250D | 5.39 | 22.62 | 8.72 | igual |
| 27 | Fujifilm Eterna Vivid 500 | 23.81 | 45.89 | 8.72 | se_desvia |
| 28 | Fujifilm F-64D | 5.89 | 28.00 | 8.72 | igual |
| 29 | Fujifilm Reala 500D | 32.07 | 51.89 | 8.72 | se_desvia |
| 30 | FUJIFILM ASTIA | 47.35 | 67.32 | 8.72 | se_desvia |
| 31 | FUJIFILM CLASSIC CHROME | 38.40 | 59.44 | 8.72 | se_desvia |
| 32 | FUJIFILM CLASSIC Neg | 36.44 | 60.39 | 8.72 | se_desvia |
| 33 | FUJIFILM ETERNA | 4.26 | 22.27 | 8.72 | igual |
| 34 | FUJIFILM ETERNA Bleach Bypass | 36.76 | 61.98 | 8.72 | se_desvia |
| 35 | FUJIFILM PRO Neg | 40.11 | 61.55 | 8.72 | se_desvia |
| 36 | FUJIFILM PROVIA | 38.70 | 60.19 | 8.72 | se_desvia |
| 37 | FUJIFILM REALA ACE | 6.00 | 27.12 | 8.72 | igual |
| 38 | FUJIFILM VELVIA | 34.34 | 54.98 | 8.72 | se_desvia |
| 39 | Tri-X 400 | 39.78 | 67.02 | 8.72 | se_desvia |
| 40 | HP5 Plus | 35.17 | 61.42 | 8.72 | se_desvia |
| 41 | Acros | 35.49 | 59.34 | 8.72 | se_desvia |

Todas las columnas por look (p95, con gamma sobre lineal, dL* de cada cadena, ΔE del look, control, dC*, recorte de la cámara, ganancia global, rango de confusión, curva efectiva) en `tabla.csv` y `auditoria.json`.
