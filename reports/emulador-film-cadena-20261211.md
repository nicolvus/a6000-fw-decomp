# Probar el CFW con sus Film en segundos, y auditar si sale como la cámara (11-12-2026)

**Rama:** `cfw/422-integrado` · sin cámara, sin USB, sin push · etiquetas: **MEDIDO** (con su ruta),
**INFERENCIA**, **NO_VERIFICADO**.

## 1. Qué se pedía y qué hay

| Pieza | Antes | Ahora | Evidencia |
|---|---|---|---|
| De un `.dat` a la cámara emulada con ese CFW | **>30 min** (USB ~25 min + escalera + frío ~4 min) | **26,7 s** (BK4 a 1,1 s, blob `FILM` a 9,7 s) | `scripts/emu_pruebas/arranca_paquete.py`, `reports/arranque-paquete-20261211.md` |
| Con la pantalla de disparo | ídem | 167,9 s (`--listo`) | `build/emu435/paq-arranque/r6-listo/` |
| Probar un look propio y uno OF | USB de nuevo | **135,75 s** | `scripts/emu_pruebas/film_rapido.py`, `build/emu436/film-rapido/r6/` |
| Saber qué programa el firmware para el look | no medido | **8 bancos + curva T, 0 B distintos del modelo** | `scripts/emu_pruebas/lee_isp_film.py`, `reports/evidence/isp-film-20261211/` |
| Ver el look en una foto | imposible (D-38) | foto por look en el anfitrión | `scripts/emu_pruebas/foto_film.py`, `reports/evidence/d45-foto-film-20261211/` |
| Saber si el look sale como en la cámara | no medido | **10/41 iguales, 31/41 desviados** | `scripts/lut/audita_camara.py`, `reports/evidence/film-camara-20261206/` |
| Humo | 5 bloques, ~15 min | **6 bloques, 839 s, 6/6 verdes** | `build/emu436/humo-r3/humo.json` |

## 2. Arranque rápido: por qué 26,7 s y no 30 min

El chip de la NAND no tiene un desplazamiento lógico (D-25: el reparto lo decide `mumin_map_tulist`
dentro de `nand.ko`), así que la **imagen lógica** (`/dev/nflasha`, 0x1D900000 B) la extrae el propio
invitado una vez (13,3 s, cacheada) y después se copia con `cp --reflink=auto` (0,0 s). Sobre esa
copia, `instala_paquete_nand.instala()` escribe los miembros del paquete (**0,35 s**, solo cambian
`nflasha15` y la cabecera `nflasha5`), `provision.sh` programa el chip (**15,1 s**) y QEMU espera **por
condición** —BK4 y después el blob `FILM`— en vez de por reloj (**9,95 s**). Tres corridas seguidas:
**26,76 / 26,81 / 26,72 s**.

Las otras dos vías, medidas y descartadas: reescribir ficheros dentro del `/usr` no se puede con
`mtools` (es ext2 dentro de un TPZL) y escribir la partición entera es una sola llamada de 0,15 s
(`--solo-nflasha15`, 25,45-25,55 s totales, misma evidencia); restaurar un snapshot son 2,12 s y un
`poke` de 4 B son 0,7 ms, o sea **1,9 s** para cambiar solo tablas, pero inservible para código de
`/usr` (`build/emu435/paq-arranque/vias.json`).

## 3. La escalera que no arrancaba: el paquete no llevaba `nflasha5` (MEDIDO)

El paquete con OpenFilm6K se construía con `sin_wbi=True`, que **quitaba el miembro `nflasha5`**
(104 miembros, `part_image.sum` de 5 líneas) mientras el 4.35 de control lo trae (106 miembros,
0x40000 B que empiezan `invl`). Sobre una NAND con la WBI viva (`WBI1`), Loader3 reanuda la
instantánea vieja contra el `/usr` nuevo y el invitado muere en bucle:
`LD3: Load Image WBI1 MODE#11 … 1006 sections, 0xa5c5000 bytes` + `cxd4115-wdt: watchdog expired`,
sin blob `FILM` en 240 s (tres corridas).

Con `wbi="invl"` (lo que escriben los paquetes de Sony) arranca en frío: blob a **9,12 / 11,04 s**,
`usr_igual` y fila Film correctos. Y una base **ya en `invl`** arranca incluso con el paquete OF
original sin `nflasha5` (11,5 s) ⇒ lo que manda es el estado de la WBI de la NAND, no el paquete.
`arranca_paquete.py` detecta la combinación y **aborta en 0,36 s** en vez de esperar 240 s.

Que la escalera de la cámara no arrancase el 10-12 es **coherente** con esto (con la WBI en `invl` la
cámara arranca en frío y el `SSBI` no aparece nunca), pero en cámara es **INFERENCIA**: no se ha
medido. Cifras y paquete reconstruido: `build/emu435/paq-arranque/RESUMEN-tramo-b.md`.

## 4. Lo que el firmware programa para un look (MEDIDO, byte a byte)

Con el parche 213 y la sesión del arranque rápido, el firmware deja la LUT 3D 5×9×9 en **8 bancos del
ISP `0xF3000000`** y la curva T del look en la ranura `c68[8]` (`0x440013EC`):

| PA | bytes | nodos | ≠ 0 (look 1 / OF 42 / Off) |
|---|---:|---:|---|
| 0xF3017000 | 0x12C | 75 | 221 / 223 / 98 |
| 0xF3017200 | 0x0F0 | 60 | 178 / 179 / 76 |
| 0xF3017300 | 0x0F0 | 60 | 179 / 178 / 80 |
| 0xF3017400 | 0x0C0 | 48 | 142 / 141 / 61 |
| 0xF3017500 | 0x0C8 | 50 | 148 / 149 / 55 |
| 0xF3017600 | 0x0A0 | 40 | 120 / 120 / 45 |
| 0xF3017700 | 0x0A0 | 40 | 118 / 119 / 48 |
| 0xF3017800 | 0x080 | 32 | 96 / 96 / 44 |

Suma 0x654 B = 405 palabras, partición por paridad, leídas con `pmemsave` **y** con `xp` (idénticas).
Comparado con `cube_a6000.empaqueta_hw`: **0 B distintos** en el look propio 1 (`472e1ea5…`) y en el
OF 42 (`58448c4b…`). La T del look 1 va de 5 a 843 de 1023, monótona, y es la del blob; el OF 42 deja
la identidad de fábrica porque su blob declara «sin T». Off deja la tabla de fábrica (casi identidad,
224/405 palabras ≠ 0). Leer los 8 bancos cuesta **0,01-0,02 s**.

## 5. La foto del look, en el anfitrión (MEDIDO)

`foto_film.aplica_isp(origen, gamma=…, T=…, lut=…)` aplica **gamma (96 palabras de `0xF3015300`) →
curva T → LUT 5×9×9** con la interpolación de `cube_a6000.aplica_lut3d`; con Off devuelve la entrada
intacta. Sobre la captura del emulador (1080×1616, sha `76678c8f…`) y con las tablas **leídas del
invitado**: look 1 `887bac03…`, OF 42 `f9674722…`, ΔE entre las dos fotos **9,37** medio, y los
mismos sha256 en tres sesiones.

No modela la matriz 3×3, la codificación JPEG de `av-cam` (D-43g), viñeta, grano, DRO, NR ni el
dominio de la gamma: **es una cota, no la foto de la cámara**.

## 6. Auditoría «igual a cámara»: 10 de 41, y el corte es la curva T (MEDIDO)

Serie `20261206-serie-color` (41 looks propios disparados en cámara, escena fija), ΔE2000 a 400 px.

* **Ruido de la serie** (el listón): ΔE2000(`base`,`base_final`) = **8,72** (p95 12,96). El 7,27 que
  se citaba era ΔE76 sobre un Lab sin linealizar el sRGB (`serie_color.lab`).
* **Modelo contra cámara**: media **25,37**; **10/41 «igual»** (4,26-6,00) y son exactamente los looks
  **sin curva T**; los **31 con T** se desvían entre **22,7 y 47,4** (la cámara, 29,3 L\* más oscura;
  croma −2,2).
* **No es la tabla**: lo que el firmware programa es la del `npz`, byte a byte (§4).
* **No es el dominio de T**: probadas siete variantes (8 bits, 10 bits con la tabla del firmware, luz
  lineal, doble aplicación, escalas 255/1023, ganancia global) → la mejor baja a **19,61**, ninguna
  cruza el ruido.
* **No es el orden de las etapas**: T→LUT 32,11 frente a LUT→T 32,79.
* **No es la gamma del firmware**: ponerla delante empeora (46,19 sobre el JPEG, 36,89 sobre luz
  lineal, 0/41) porque el JPEG `base` ya la lleva dentro.
* El índice de T que haría falta para dar el código de la cámara **no es un reescalado constante**
  (0,31 en sombras → 1,03 en el blanco): la cámara aplica una curva **más contrastada que T**.

**Lo que falta para cerrarlo**: rampas conocidas por la cadena en cámara (`FILM-ISP-GAMMA-ESTATICO`).
Los looks OF y el mod Ricoh **no se afirman**: no hay tomas reales suyas, solo la cota que sale de los
propios. Los tres B/N no se cierran porque sus tomas no son monocromas (C\* 31,1 / 33,7 / 32,0).

## 7. Regresión

* **Humo completo**: 6/6 verdes en **839 s (13 min 59 s)**; el bloque nuevo `film_emu` cuesta 129 s.
  `humo-referencia.json` **sin tocar**: la referencia del punto 6 es el modelo, no una medida.
* **`film_rapido`**: **135,75 s** (arranque 26,85 + medidas 108,82), tope 300 s; verdes el look propio
  1 y el OF 42 (blob y lo que el firmware programa).
* **`tests/emu`**: 448 pasan, 27 omitidos, 0 fallan. `tests/lut`: 94 pasan (la prueba del catálogo OF
  pasa a 28 looks: `ce8834f6` quitó el duplicado exacto ET-64/PX-I D y nadie actualizó el número).

## 8. Límites y lo NO_VERIFICADO

* El emulador **no ejecuta el ISP** (D-38/D-43g): la foto del look se calcula en el anfitrión. El JPEG
  del invitado sigue siendo el `still-source`.
* No se ha medido que el ISP de la cámara aplique esas 8 SRAM igual (LUT-INT-1), ni cómo pasa la T del
  look a las 96 palabras del gamma.
* El `fee7` cazó el copiador `0x43b67a68` con `r0 = 0x43E9BF64` (copia en RAM del invitado, no
  `0xF3000000`) y entregando la tabla de fábrica: el disparador llegó antes de que el userland
  publicara. La lectura buena es la de la SRAM (§4).
* El byte 6 del blob: el paquete instalado declara **70** looks (se construyó con 29 OF) y el catálogo
  del árbol tiene **69** (28 OF desde `ce8834f6`). Se informa aparte y no tumba el veredicto.
* La abscisa de la rejilla de `tabla_hw` sigue siendo una estimación (25 % de la luz lineal a blanco):
  `shortcut` ya anotado en el módulo.

## 9. Cómo se reproduce

```bash
PY=/home/nicolas/Documents/a6000/sony-a6000-electronic-shutter/.venv/bin/python
sh scripts/agent/pesado.sh -m 5G $PY scripts/emu_pruebas/arranca_paquete.py \
    build/cfw435/final/package-4.35 build/emu435/paq-arranque/r7 --sd build/emu435/sd-compartida.img --parar
A6000_FILM_OF=analysis/lut/of6k/catalogo.json sh scripts/agent/pesado.sh -m 5G $PY \
    scripts/emu_pruebas/lee_isp_film.py --paquete build/cfw-of/film-of/pkg-4.35-wbi \
    --carpeta build/emu435/isp-film/of3 --nand-base build/emu435/isp-film/ctl/camara.nand \
    --sd build/emu435/sd-compartida.img --looks analysis/lut/of6k/looks-todos.npz \
    --look 1 --look 42 --look off --salida reports/evidence/isp-film-20261211 --parar
sh scripts/agent/pesado.sh -m 5G $PY -u scripts/emu_pruebas/film_rapido.py \
    build/cfw-of/film-of/pkg-4.35 build/emu436/film-rapido/r2 \
    --nand-base build/emu435/isp-film/ctl/camara.nand \
    --looks analysis/lut/of6k/looks-todos.npz --catalogo analysis/lut/of6k/catalogo.json
sh scripts/agent/pesado.sh -m 5G $PY scripts/lut/audita_camara.py          # 112 s
sh scripts/agent/pesado.sh -m 5G $PY scripts/emu_pruebas/humo.py --salida build/emu436/humo-r4   # ~14 min
```

Riesgo que queda: mientras D-45 no se cierre, **ningún look con curva T se puede presentar como
«igual que en la cámara»**; la herramienta ya lo dice con su ΔE en vez de dar un falso verde.
