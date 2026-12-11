# D-45 — la foto del look de Film en el anfitrión: gamma del ISP → curva T → LUT 5×9×9

**Fecha:** 11-12-2026 · **Rama:** `cfw/422-integrado` · **Código:** `scripts/emu_pruebas/foto_film.py`,
`tests/emu/test_foto_film.py` · **Evidencia cruda:** `foto-film.json` (tablas del ISP), `foto-film-solo-blob.json`
(la misma cuenta con las del blob), `foto-film-punta-a-punta.json` (la prueba opt-in), los dos intentos fallidos de
`arranca_paquete.py`, las dos fotos y `origen.jpg`.

## Qué hay

Una función pura e importable, `aplica_isp(origen, *, gamma=GAMMA_96, T=None, lut=None, bn=False, ancho=None)`,
que aplica **en este orden** y sin recompilar el motor lo que el emulador no ejecuta (D-38/D-43g: el modelo pinta el
JPEG de `-global cxd90014-sa.still-source=file:…` tal cual):

1. **gamma del ISP** = las 96 palabras de `0xF3015300`/`0xF3115300` → `tabla_hw.curva_2048` (2048 puntos);
2. **curva T** del look (1024 u16, como `sosang_a6000.aplica_hw`);
3. **LUT 5×9×9** con **la interpolación de `cube_a6000.aplica_lut3d`** (se llama a la original).

Sin look (Off: sin T y sin LUT) devuelve la entrada sin tocar —ni gamma—, así que el defecto del arnés no cambia.
`--origen IMAGEN` aplica la misma cuenta a cualquier fichero: eso es lo que el tramo E podrá usar sobre el JPEG
`base` real.

## Las dos fotos de la sesión (CFW con OF, en la NAND sellada)

Origen: la captura de la sesión, `sensor.ppm` (1080×1616 px,
sha256 `76678c8fba8ecec2…`, píxeles `e54cb34ed716e2f5…`).
Dos looks elegidos por la lista única (`film_todas`, orden `ajuste`): uno propio y el primero de OF.

| look | id | tabla | sha256 del JPEG | sha256 de los píxeles | ΔE contra la captura | nodos ≠ 0 | ¿= npz? |
|---|---|---|---|---|---|---|---|
| 1 | `kodak_ektachrome_100` | invitado (ISP del invitado, lee_isp_film; isp) | `887bac032c70f8d5…` | `bc2dda98647c93cb…` | 35.003 | 405 | sí |
| 42 | `of_cc_200` | invitado (ISP del invitado, lee_isp_film; isp) | `f96747224e4dce81…` | `294f070eb17b8fe9…` | 43.972 | 405 | sí |

**ΔE entre las dos fotos** (`cube_a6000.de2000`, CIEDE2000): medio **9.367**, p95 **11.97**,
máximo **18.934**, 100.0 % de los píxeles por encima de 1. `identicas: False`.
Esto es lo que se mide: la **salida cambia con el look** y con la tabla que entregó el invitado.

**Repetibilidad:** la misma cuenta en una segunda sesión (arrancada aparte, tablas tomadas del ISP del invitado)
da los **mismos sha256 de JPEG** (sí): `887bac032c70f8d5…` y
`f96747224e4dce81…`.

La sesión: **NAND sellada** `build/emu-of/usb2/escalera.nand` (539 000 832 B, sha256 `0881d945fcb07914…`,
el CFW con OF que se instaló por USB el 10-12-2026 con `build/cfw-of/full-of2/pkg-4.35`), copiada y arrancada con
`srv.py` (`build/d45/sesion_nand_of.py`), más la escena en `SENSOR=`.

**Por qué no se usó `arranca_paquete.py`** (que es lo que se pedía en el enunciado): con
`build/cfw-of/film-of/pkg-4.35` — y también con `--solo-nflasha15` — el arranque se quedó en `stage 1 (loader)`
(la WBI se reanuda con `LD3: Load Image WBI1 … 1006 sections` pero no llega a `stage 2`; un `watchdog expired …
resetting system` en `vm/qemu.log`) y el invitado **no publicó el blob `FILM`** en 240 s (dos corridas:
`BK4` a 1,08 s, `blob_cabecera 00000000`, `muestras 469`). Es el atasco del tipo D-35, ya medido en el proyecto
(1 de cada 4 arranques fríos tras instalar por USB). Los JSON de esos dos intentos van con este informe
(`arranca_paquete-intento1-film-foto.json`, `arranca_paquete-intento2-film-of-solo.json`); **NO_VERIFICADO** si
`film-of` es la causa o solo mala suerte: no se repitió más veces para no gastar el turno del cerrojo.

## Qué tabla se usó

**La del invitado**: `tablas_de_sesion` lee el blob `0x150005` de la RAM de la cámara por la API (`cmd: ajuste`
sobre la lista única + `cmd: backup`) y lo decodifica con `tablas_de_blob` (tabla 5×9×9 a 21 bits en `+16`, curva T
en `0x1000`; `[8]`/`[9]` dicen si hay LUT/T). La columna «¿= npz?» compara el sha256 de esos 405×3 nodos con los del
catálogo (`analysis/lut/of6k/looks-todos.npz`): **2/2**
coinciden, o sea que el userland del CFW y el catálogo dicen lo mismo. Lo demuestra este mismo fichero y
`tests/emu/test_foto_film.py::test_el_blob_del_invitado_lleva_las_tablas_del_catalogo`.

**También se cruzó con `lee_isp_film.py`** (lo que el *firmware* deja en el ISP, tramo C): look 1 → tabla del ISP igual a la del blob: `True` (origen `isp`); look 42 → tabla del ISP igual a la del blob: `True` (origen `isp`).

El blob es la fuente por omisión porque lo que entrega la cámara no se toca; `lee_isp_film` **pulsa teclas y cambia
el look para disparar la ruta del firmware** (~30-60 s por look), así que va opt-in con `--fuente lee_isp_film`.

## La prueba

* **lo barato (sin QEMU)**: `pytest tests/emu/test_foto_film.py -q` → **9 pasan, 1 se omite** (la de punta a punta)
  en 0,3 s. Cubre: Off no toca nada (bytes idénticos), monotonía y rango, dos looks → fotos distintas (ΔE > 0), la
  gamma sola reproduce `tabla_hw.curva_2048`, las tres copias de las 96 palabras coinciden, el orden T↔LUT importa,
  el blob del invitado lleva las tablas del catálogo, el paquete de 21 bits va y vuelve, y el JSON dice lo que no
  modela.
* **punta a punta (opt-in)**: `A6000_FOTO_FILM_EMU=<sesión viva> pytest tests/emu/test_foto_film.py -q -k punta_a_punta`
  → **1 pasa en 7,64 s** contra una sesión recién arrancada igual que las de arriba (carpeta `build/d45/of-e2e`, ya
  borrada: queda su `foto-film-punta-a-punta.json`), con la sesión parada al terminar.

## Lo que NO modela (por eso el resultado es una cota, no la foto de la cámara)

* la **matriz de color 3×3 M** (G27) que va antes de gamma/T en la cadena de la cámara;
* la **etapa de codificación JPEG de av-cam** (D-43g: cuantización, submuestreo de croma, EXIF): el JPEG lo escribe
  Pillow, así que los bytes no son los de la cámara aunque el píxel se parezca;
* **viñeta, grano** (`film_userland.GRANO`), **DRO**, **NR** y nitidez; y el `grade`/`vig`/`grain` de OpenFilm6K;
* **el dominio de la gamma**: la curva del firmware espera luz lineal y la captura es un JPEG de pantalla (sRGB);
  cuál es el mapeo correcto no está verificado (las cinco variantes de `audita_camara.VARIANTES_T`);
* la **abscisa** de la rejilla de `tabla_hw` (no verificada con una tabla de cámara; el 25 % alto de la luz lineal
  se va a blanco);
* el balance de blancos, la exposición y el Picture Profile: se parte de la captura ya revelada por el modelo.

## NO_VERIFICADO

* **El mapeo código→lineal antes de la gamma** (arriba): sin una tabla de cámara que fije el dominio, la gamma del
  ISP sobre un JPEG de pantalla es una **cota**; el tramo E con el JPEG `base` real es el que puede decidirlo.
* **No se disparó**: la captura es la que la sesión deja en `vm/sensor.ppm` (la fuente del sensor con que el modelo
  pinta el `still-source`). Disparar con `SENSOR=` no es fiable (D-43h: la pantalla deja de repintarse), así que el
  JPEG de la SD no se usó como origen.
* **La abscisa de `tabla_hw`** y la **matriz M**: no medidas aquí (vienen de otro tramo y de otro informe).
* Este informe **no** compara contra una foto de la cámara real de la misma escena y look: no hay tal foto.

## Reproducir

```sh
cd /home/nicolas/Documents/a6000/work/camara-integrado
export A6000_FILM_OF=$PWD/analysis/lut/of6k/catalogo.json
export SENSOR=$PWD/analysis/camera-dumps/20261026-235154-T025-barrido-velocidades/1_250.jpg
PY=/home/nicolas/Documents/a6000/sony-a6000-electronic-shutter/.venv/bin/python
# 1) la sesión con el CFW que lleva OF (NAND sellada; dentro de flock /tmp/emu.lock y esperando a las ajenas
#    FUERA del cerrojo). Con --fuente lee_isp_film las tablas se piden al ISP del invitado; sin él, al blob.
sh scripts/agent/pesado.sh -m 5G $PY build/d45/sesion_nand_of.py --carpeta build/d45/of-nand-isp --looks 1,42 --fuente lee_isp_film
# 1b) la vía del enunciado, arranque desde el paquete (27 s): aquí se quedó en `stage 1 (loader)` las dos veces
sh scripts/agent/pesado.sh -m 5G $PY scripts/emu_pruebas/arranca_paquete.py build/cfw-of/film-of/pkg-4.35 build/d45/film-of-solo --solo-nflasha15 --looks analysis/lut/of6k/looks-todos.npz
# 2) o, con una sesión ya viva, solo las fotos:
$PY scripts/emu_pruebas/foto_film.py --sesion CARPETA --looks 1,42 --npz analysis/lut/of6k/looks-todos.npz
# 3) o la misma cuenta sobre cualquier imagen (es lo que usará el tramo E):
$PY scripts/emu_pruebas/foto_film.py --looks 1,42 --npz analysis/lut/of6k/looks-todos.npz \
    --origen /ruta/foto.jpg --salida /tmp/fotos
# 4) lo barato (sin QEMU) y lo de punta a punta, opt-in:
sh scripts/agent/pesado.sh -m 5G $PY -m pytest tests/emu/test_foto_film.py -q
A6000_FOTO_FILM_EMU=1 sh scripts/agent/pesado.sh -m 5G $PY -m pytest tests/emu/test_foto_film.py -q
```
