# OpenFilm6K en paralelo a los looks propios (10-12-2026)

Rama `cfw/422-integrado`. Sin cámara, sin push. Etiquetas: **MEDIDO** (con su ruta), **NO_VERIFICADO**.

## Qué se añadió
- `scripts/lut/of6k_a6000.py`: convierte las **29 películas** de OpenFilm6K (phaseneko, GPL-3.0, commit `c79581f`; clon en `references/external/OpenFilm6K`, no versionado) a la
  cadena del hardware (curva T + LUT 5×9×9) con el mismo ajuste ΔE2000 de los looks propios. El `.cube` espera el JPEG de la cámara (sRGB), así que el objetivo es la LUT tal cual.
  Lector tolerante: 7 LUT traen basura de `adb`/`dd`. Solo se transfiere el nodo `lut`: viñeta y grano (todas) y nodos `grade` no neutros (21 de 29) **no** se modelan.
- `film_userland.py`: con `A6000_FILM_OF=<catalogo.json>` los looks **«OF …»** (ids `of_*`) entran **solo en la lista única «Film»** (menú Fn, `film_todas`) a continuación de los 41 propios, sin fila propia y **sin gastar ningún id de Backup** (decisión del usuario, 10-12-2026: la fila propia habría usado `0x107020E`, compartido con otra función). Las filas por marca no cambian; sin la variable, nada cambia.
- `scripts/lut/of6k_compara.py`, `scripts/emu_pruebas/film_of.py`, `tests/lut/test_of6k.py` (5 pruebas).
- Licencia: los datos derivados (`analysis/lut/of6k/`, el paquete) son GPL-3.0 y no se versionan aquí (MIT); van al repo GPL aparte.

## Cuál es mejor (lo medible sin cámara)
| | Propios (G97) | OpenFilm6K |
|---|---|---|
| looks | 38 | 29 |
| ΔE2000 medio hardware ↔ objetivo | 1.504 | 2.148 |
| p95 medio | 4.88 | 5.86 |
| ΔE medio sobre píxeles reales de la A6000 | 0.74 | 1.151 |
| peor | fuji_sim_eterna_bleach_bypass | of_pan_100 (B/N, 9,3) |

Esto mide **cuánto se deja representar** cada familia por el hardware, no cuál gusta más. Los propios se representan mejor (ΔE 1,5 frente a 2,1). Entre dos looks de la misma película, el ΔE2000 entre renders es de 5–8 (`{"kodak_gold_200 / of_gd_200": {"de_entre_looks": 5.49, "max_foto": 6.44}, "kodak_ultramax_400 / of_um_400": {"de_entre_looks": 5.25, "max_foto": 8.09}, "kodak_portra_400 / of_pt_400": {"de_entre_looks": 5.73, "max_foto": 11.18}, "fujifilm_c200 / of_cc_200": {"de_entre_looks": 7.96, "max_foto": 12.5}}`): son looks claramente distintos. Hojas de contacto (original | propio | OF) en `analysis/lut/of6k/comparacion/par_*.jpg`. **Cuál es mejor a ojo lo decide el usuario con esas hojas y, mejor, en cámara.**

## Emulador (MEDIDO, `reports/evidence/of6k/film_of-emulador.json`)
Paquete 4.35 con `--funciones film,pp,exfine,nr,fb,minss --serie-fb` + fila OF, instalado por USB sobre la NAND 4.34 (100 %, arranca; pantalla de fecha). Con `scripts/emu_pruebas/film_of.py`, para los looks 1, 20 y 41 (propios) y 42 y 70 (OF), el blob `0x150005` del Backup (cabecera, tabla a 21 bits, curva T) es **idéntico a `blob_esperado`** y el ACK vale el número del look. Límites: el emulador no ejecuta el ISP (D-38): prueba que el userland entrega la tabla, no la foto. La escalera BIS no llegó a sellar en esa instalación (el script esperaba `SSBI`; la cámara estaba viva en la pantalla de fecha): no es evidencia de nada sobre OF.

## Límites y riesgos
- **IDs de Backup**: resuelto sin ids nuevos (los OF viven en la lista única, byte 1…255). Los OF no tienen fila por marca en el menú principal.
- Sin iconos (`--iconos` no probado con 70 looks) y sin grano/viñeta de OpenFilm.
- Nada probado en cámara.
