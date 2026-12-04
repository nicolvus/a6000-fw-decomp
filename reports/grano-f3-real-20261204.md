# FILM-16 — grano realista de Film por la vía de la SD (modelo `pelicula`)

**Fecha:** 04-12-2026 · **Área:** SA-5 (Film: grano) · **Estado:** entregado y medido offline; cierre = verlo en la cámara.
**Regla del usuario aplicada:** el **grano** puede volver a hacerse por la SD (lo pide él). El resto de funciones sigue
"todo dentro de la cámara". Nada de `.cube` obligatorio, nada de lanzar binarios a mano distintos de `lutdcim.sh`, y ni
una pieza nueva: `LUT/lutjpg` + `LUT/LUT1.cube` + `LUT/lutdcim.sh`, los tres de siempre.

Sustituye el grano del hito anterior (`plano`: ruido blanco por píxel con amplitud `l·(255−l)`) por un **modelo de
emulsión**: ruido de **banda limitada** en dos escalas, **σ(l) con meseta en medios tonos** y caída a casi cero en
sombras y luces, **monocromo** (la misma Δ en R, G y B: sin croma inventado).

---

## 1. Qué se ha cambiado

| Fichero | Cambio |
|---|---|
| `scripts/lut/textura.py` | modelo `pelicula` (por defecto): `curva_l()`, `isqrt()`, `_hash_malla()`, `campo_grano(semilla, tam)`; `aplica(..., modelo="pelicula", tam=None)`. Constantes `GRANO_SIGMA=15`, `GRANO_TAM=1`, `GRANO_LADO=512`, `GRANO_CURVA=(8,80,176,248)`, `GRANO_ESCALAS=((1,3,4),(8,3,5))`. El modelo `plano` se conserva (regresión y comparación). |
| `scripts/lut/userland/textura.c` / `.h` | gemelo exacto en enteros (sin coma flotante): `grano_prepara_pelicula()` + `grano_px()`; `textura_params` gana `grano_tam` y `grano_modelo`. `piso_div`/`piso4`/`isqrt_i` reproducen el redondeo del numpy (`//` y `>>` con suelo). Memoria: **2 × 512 KB** en BSS (los dos campos), 1 MB temporal sólo al arrancar. |
| `scripts/lut/userland/lutjpg.c` | `-n TAMAÑO` (difuminados del campo fino; por defecto 1) y `-m 0\|1` (0 = película, 1 = plano, para comparar). Inicializador designado (`{.semilla = 1}`) para que los campos nuevos entren solos. |
| `scripts/lut/userland/lutdcim.sh` | pasa `-n $TAM`; `TAM=${FILM_GRANO_TAM:-1}`, validado a 1…16. **Sin ficheros nuevos**: el tamaño va por entorno y la intensidad por `/tmp/film_grano`, como ya hacía `films.c`. |
| `scripts/lut/sd_textura.py` | docstring y `--lista` con el modelo nuevo y `FILM_GRANO_TAM`. |
| `tests/lut/test_grano_real.py` | **regresión nueva (8)**: σ(l) con meseta y extremos, espectro de banda limitada, tamaño como parámetro, croma 0, no-op con grano 0 y foto real. |
| `tests/test_g120_textura.py` | struct `P` con los dos campos nuevos y 4 casos de equivalencia C↔numpy más (película con escala gruesa, `tam=3`, plano, plano+rápido). |
| `tests/lut/test_grano_cadena.py` | `-n 1` en la invocación y prueba nueva del tamaño por entorno (8, 4, valores absurdos → 1). |
| `scripts/lut/grano_avcam_patch.py` | `referencia()` fija `modelo="plano"`: el motor Thumb-2 de `av-cam` implementa ese modelo y se queda como referencia (sin enganche, ver `grano-f3-yc-handle-20261205.md`). |

---

## 2. El modelo, en una línea

Un campo de 512×512 por escala: `hash(x, y, semilla+k) >> 24 − 128`, difuminado `tam` veces con `[1,2,1]²` en toro
(redondeo `+2 >> 2`, primero y luego x), normalizado a σ≈256 con raíz entera, guardado como `int16`. En cada píxel:

```
Δ = Σ_k ( campo[k][y&511][x&511] · tabla_k[l] ) >> 16      tabla_k[l] = (15·grano·curva(l)/100) · peso_k
```

`peso = 3/4` (escala fina, `tam=1` → grano de ~2 px) y `3/5` (escala gruesa, `tam=8` → grumos de ~4 px); las dos
semillas son independientes (`semilla`, `semilla+1`). La misma Δ va a R, G y B.

`curva(l)`: 0 hasta `l=8`, rampa lineal hasta `l=80`, **meseta 80…176**, rampa hasta `l=248`, 0 después. Es la
dependencia con la exposición de la emulsión: el grano vive en los medios tonos.

---

## 3. Medidas del grano sintético (perfil plano de luma)

`scripts/lut/textura.py`, grano 100, planos de 128² (σ(l)) y 512² (espectro), semilla 1.

### 3.1 σ(l) — LSB y relativo al pico

| l | 16 | 32 | 64 | 96 | 128 | 160 | 192 | 224 | 240 |
|---|---|---|---|---|---|---|---|---|---|
| **pelicula** (σ) | 1,68 | 4,98 | 11,65 | 15,02 | 15,02 | 15,02 | 11,65 | 4,98 | 1,68 |
| pelicula (rel.) | **0,11** | 0,33 | 0,78 | **1,00** | **1,00** | **1,00** | 0,78 | 0,33 | **0,11** |
| plano (rel.) | 0,25 | 0,45 | 0,75 | 0,96 | 1,00 | 0,96 | 0,75 | 0,45 | 0,21 |

Pico **15,02 LSB** (objetivo `GRANO_SIGMA=15`, +0,1 %), meseta plana 80…176 y **0,11** en los extremos (el plano se
queda en 0,25/0,21: el grano del negativo nunca desaparecía del todo).

### 3.2 Espectro y tamaño

| | pendiente 0,08–0,45 | pendiente 0,02–0,12 | ancho autocorr. (px a ½) | hp Y (paso alto 2×2) | hp Cb / Cr |
|---|---|---|---|---|---|
| blanco (referencia) | 0,00 | −0,00 | 1,0 | — | — |
| rosa 1/f (ley de Selwyn, referencia) | **−2,00** | −2,04 | 1,0 | — | — |
| **pelicula** | **−3,31** | **−0,95** | **2,0** | 6,30 | **0,0 / 0,0** |
| plano (antes) | +0,01 | −0,03 | 1,0 | 24,16 | 0,0 / 0,0 |

Lectura: el grano nuevo **no es ruido blanco** (pendiente negativa en las dos bandas) y tiene un tamaño de 2 px
(autocorrelación), no de 1. La banda baja (0,02–0,12 cyc/px = granos de 8–50 px) pierde 0,95 por década frente a los
−2 de la ley de Selwyn en su zona inercial: el modelo se queda a medio camino entre blanco y 1/f², que es lo que se ve
en un escaneo real (el tamaño finito del grano aplana el espectro por debajo de ~0,06 cyc/px).

### 3.3 Por qué dos escalas y no tres (medido, no a ojo)

| escalas | pico σ | pend. 0,08–0,45 | pend. 0,02–0,12 | memoria |
|---|---|---|---|---|
| (1, 3/4) + (8, 3/5) — **elegida** | 15,02 | −3,31 | **−0,95** | 1 MB |
| (1, 3/4) + (14, 1/4) | 15,47 | −3,33 | −1,05 | 1 MB |
| (1, 3/4) + (20, 1/3) | 15,67 | −3,33 | −1,13 | 1,5 MB |
| (1, 3/4) + (4, 2/3) | 15,68 | −3,54 | −0,53 | 1 MB |

Una tercera escala gana 0,18 de pendiente baja a cambio de +50 % de memoria y una lectura más por píxel: no compensa.
La escala gruesa en `tam=4` (2 px) se queda en −0,53: no hay grumos. `tam=8` es el punto.

### 3.4 Tamaño como parámetro

| `tam` (escala fina) | ancho autocorr. | pendiente 0,08–0,45 |
|---|---|---|
| 1 (entrega) | 2 px | −2,87 (una sola escala) |
| 2 | 2 px | −5,50 |
| 4 | 3 px | −7,59 |

Con `FILM_GRANO_TAM` se puede ablandar o endurecer el grano sin recompilar; 1 es el de la emulsión.

---

## 4. Sobre la foto real de la cámara

`analysis/camera-dumps/20261026-T024-darwin-tipo0/fotos/DSC03085.JPG` (24 MP, Y media 70,1; 53 % de píxeles por debajo
de l=64). Cadena real: `qemu-arm build/lutjpg/lutjpg -r -n 1 -m {0,1} -t 100,0,0,0 LUT1.cube(identidad 17³) foto salida`,
grano 100, modo rápido (el que usa `lutdcim.sh`).

| | original | **pelicula** (`-m 0`) | plano (`-m 1`) |
|---|---|---|---|
| hp Y medio (paso alto 2×2) | 1,17 | **3,76** | 13,46 |
| subida del paso alto | — | **+221 %** | +1 050 % |
| hp Y en sombras (l<64) | — | **1,44** | 5,40 |
| hp Y en medios (64…176) | — | **6,54** | 23,18 |
| hp Y en luces (l>176) | — | **5,09** | 17,72 |
| σ de Δ Y | — | 10,26 | 10,10 |
| σ Δ en sombras | — | **3,46** | 4,37 |
| σ Δ en luces | — | 11,72 | 11,05 |
| hp Cb / Cr (croma) | 0,48 / 0,47 | **0,48 / 0,47** | 0,49 / 0,47 |
| tamaño del JPEG de salida (q98, identidad) | 5,90 MB el original, no comparable | **11,57 MB** | 15,15 MB |
| tiempo en qemu-arm (24 MP) | — | **8,12 s** | 10,7 s |

Lo que dicen los números: el grano nuevo mueve el píxel la mitad en alta frecuencia (+221 % frente a +1 050 %), deja
**casi el triple de grano en medios que en sombras** (6,54 vs 1,44; el plano 23,18 vs 5,40), **no toca el croma** (el
paso alto de Cb/Cr es el del JPEG de origen, idéntico en las dos columnas) y **comprime un 24 % mejor** a igual
intensidad de menú: menos ruido de 1 px es menos entropía. Y sale **más rápido**: −24 % de tiempo en la cadena completa,
porque se cambian 24 hashes por píxel por dos lecturas de tabla.

Escenas oscura y clara: no hace falta sintetizarlas. La propia foto tiene 53 % de sombras y 5 % de luces, y la tabla de
σ(l) del §3.1 ya barre los 256 niveles; las dos medidas coinciden en la forma (pico en medios, caída en extremos).

---

## 5. Qué tiene que llevar la SD

`python3 scripts/lut/sd_textura.py SALIDA` deja la carpeta; `--lista` imprime esto:

```
LUT/lutjpg         binario ARM estático (~418 KB; lo compila lutjpg.py con zig + libjpeg-turbo estática)
LUT/LUT1.cube      LUT 3D (identidad 17³ si solo se quiere grano)
LUT/lutdcim.sh     el lote: DCIM/*/*.JPG → LUT_OUT/<lut>/g<grano>/<carpeta>_<foto>.JPG
(entorno)          FILM_GRANO_TAM=1…16 ajusta el tamaño del grano; por defecto 1, sin fichero
DCIM/…             las fotos (las escribe la cámara)
LUT_OUT/…          lo crea lutdcim.sh
/tmp/film_grano    NO va en la SD: lo escribe la GUI (films.c) con la fila Film → Grano
```

En la cámara: menú Film → Grano (Off/Suave/Medio/Fuerte = 0/3/7/12, tabla de `films.c`), después
`sh /android/mnt/sdcard/LUT/lutdcim.sh`. Con grano Off no se pasa `-t` y la salida queda byte a byte como antes del
hito (no-op comprobado en `test_grano_real.py::test_con_grano_cero_no_se_toca_ni_un_byte` y en el camino C).

---

## 6. Verificación

- **Equivalencia C↔numpy byte a byte** (200×300, luces para halation): `maxdiff 0` en 7 configuraciones: película
  (`grano` 35/60/100), `tam=8`, `tam=1`, halation+bloom+viñeta+grano, plano, plano+rápido. El test lo fija en
  `tests/test_g120_textura.py` (19 casos, 9 de ellos con los campos nuevos).
- **Regresión nueva** `tests/lut/test_grano_real.py` (8): falla con el modelo plano por tres criterios independientes
  (extremos >0,15 del pico, pendiente espectral plana y ancho de 1 px) y pasa con `pelicula`.
- **Área completa:** `pytest tests/lut tests/test_g120_textura.py` → **72 pasan** (incluye la cadena de punta a punta
  con el binario ARM real bajo `qemu-arm` y la equivalencia del motor de `av-cam` en su modelo `plano`).
- **ruff:** limpio en los 8 ficheros tocados.

---

## 6-bis. `grano_foto` (el motor de `av-cam`) no se porta: no sale barato

El objetivo pedía el modelo nuevo en la SD "y, si es barato, también en `grano_foto` para no divergir". No lo es:

- el motor **no tiene enganche** (informe F4: el plano Y no tiene dirección en el espacio de `av-cam`), así que su
  modelo no llega a ninguna foto;
- portar el campo de dos escalas al Thumb-2 pide ~1 MB de `.data` nueva en el firmware y cambiar la cueva de 34
  instrucciones (que hoy cabe por no recorrer la imagen con «Off») por un bucle de dos tablas con `umull` por escala;
- la divergencia queda **fijada por test**: `tests/lut/test_grano_avcam.py` compara el motor con `modelo="plano"`
  explícitamente, así que nadie puede confundir cuál de los dos es la entrega.

Si algún día aparece el descriptor `{puntero, paso, formato}` del plano Y, el motor que hay que escribir es el de este
informe, no el que quedó de referencia.

---

## 7. Qué no se puede verificar sin cámara

1. **Coste real en la Cortex-A5.** Medido en qemu-arm (8,12 s por foto de 24 MP con `-r`), que no es la cámara; sí es
   fiable la comparación **relativa** (el modelo nuevo es un 24 % más rápido que el plano en el mismo emulador) y el
   coste por píxel del C nativo (12 ms/MP frente a 17 ms/MP).
2. **Aspecto en la pantalla de la cámara y en el JPEG final**: el grano es de 2 px a 24 MP; a tamaño de pantalla se ve
   como grano fino, y eso sólo se juzga mirando.
3. **Vídeo y vista en vivo**: esta vía procesa `DCIM/*/*.JPG`; el vídeo no pasa por `lutjpg`, así que el grano sigue
   sin estar en vídeo/LV. No es una regresión: nunca estuvo.
4. **Referencia real de película.** En el repo no hay escaneos de grano (`analysis/lut` sólo `g97`; `references/` sin
   grano), así que el objetivo son las dos referencias sintéticas del §3.2 (blanco = 0 y rosa 1/f² = −2, la ley de
   Selwyn) y no una emulsión medida. Si algún día entra un escaneo, `tests/lut/test_grano_real.py` es el sitio donde
   poner la curva objetivo.

---

## 8. Reproducir

```sh
P=/home/nicolas/Documents/a6000/sony-a6000-electronic-shutter/.venv/bin/python
cd /home/nicolas/Documents/a6000/work/camara-integrado
TMPDIR=$PWD/build/grano-real $P -m pytest tests/lut/test_grano_real.py -q          # 8
TMPDIR=$PWD/build/grano-real $P -m pytest tests/lut tests/test_g120_textura.py -q  # 72
# medidas del §3 (plano vs película) y del §4 (22 MB): build/grano-real/{medidas.py,foto.py,equiv.py}
qemu-arm build/lutjpg/lutjpg -r -n 1 -m 0 -t 100,0,0,0 build/grano-real/LUT1.cube \
    analysis/camera-dumps/20261026-T024-darwin-tipo0/fotos/DSC03085.JPG /tmp/g100.jpg
```

Cifras brutas: `build/grano-real/{foto.json,cadena.json}` (no versionados; se regeneran con los scripts de arriba).
