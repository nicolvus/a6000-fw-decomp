# De-squeeze del OpenGate **en la cámara**: `pasp` 27:32 dentro del MP4 (04-12-2026)

**Área:** vídeo / SD (carril abierto con el OpenGate C2+A1) · **Estado:** entregado y medido offline; cierre = verlo en la cámara.
**Qué es:** un binario ARM estático (`desqueeze`) que corre **dentro de la cámara**, lanzado desde la SD como se aceptó para el grano,
y que declara el píxel no cuadrado de los clips OpenGate 1920×1080: **SAR 27:32 = 0,84375 → DAR 3:2**, sin tocar un solo sample.
Se ve **1620×1080** en cualquier reproductor que lea `pasp` (ffmpeg/ffplay, VLC, mpv, Resolve…), sin re-codificar y sin PC.

| Pieza | Ruta |
|---|---|
| Binario (C, ARM estático) | `scripts/video/userland/desqueeze.c` → `build/desqueeze/desqueeze` (29 152 B) |
| Compilación / ejecución | `scripts/video/desqueeze.py` (zig, `arm-linux-musleabihf`, `-mcpu=cortex_a5-neon-d32`, `-static -s`) |
| Lote de la SD | `scripts/video/userland/desqueeze.sh` → copiar a `LUT/desqueeze.sh` de la tarjeta |
| Validador estructural | `scripts/video/valida_pasp.py` (Python, sin red, con `mmap`) |
| Pruebas | `tests/video/test_desqueeze.py` (**10**) |
| Binario en la SD | `LUT/desqueeze` (el mismo fichero); el lote lo copia a `/tmp` como `lutdcim.sh` con `lutjpg` |

---

## 1. Vías descartadas (no se repiten)

Las tres están cerradas **en negativo con bytes** y siguen cerradas; esta entrega no las toca:

| Vía | Por qué no | Dónde está la prueba |
|---|---|---|
| Pillarbox 1620×1080 en el escalador | `RcResize` exige `canvas == target` en alto y desplazamiento vertical 0 (`0x43948656`, `0x43948652`; mensaje `[RC][ERROR] canvas y != target` en `0x43ce1fc0`), y el relleno `FillResizeHV_RC`/`RcFill` no existe en el camino de vídeo | `reports/cfw-428-entrega-20261204.md` §7 · `reports/opengate-desqueeze-20261204.md` §2 |
| Raster 3:2 1440×960 | el descriptor se acepta en RAM pero la tabla de formatos `0x43b96e30`/`FUN_43694ef4` busca **solo por ancho**, y el SPS/MP4 solo se ejecuta grabando | `reports/cfw-428-entrega-20261204.md` §7-bis · `reports/opengate-raster-3-2-20261204.md` |
| Anamórfico declarado por el codificador | la VUI (`0x43cda1f3…0x43cda2cf`) no tiene `aspect_ratio`/`pixel_aspect` | `reports/cfw-428-entrega-20261204.md` §7-ter |

**Por qué esta sí puede funcionar:** no pide nada al escalador, ni al codificador, ni al firmware. El clip ya está grabado; lo único
que falta es **lo que el contenedor declara**. Eso se escribe en el `moov`, que es un fichero normal en la SD.

## 2. Geometría y el box, en bytes

El contenido es 3:2 metido en 1920×1080 (`reports/opengate-desqueeze-20261204.md` §1): a 1080 de alto, el ancho correcto es
**1920 × 0,84375 = 1620**. `pasp` (ISO/IEC 14496-12 §12.1.4) son dos enteros de 32 bits, `hSpacing:vSpacing = 27:32`:

```
00 00 00 10   'p' 'a' 's' 'p'   00 00 00 1B   00 00 00 20
 └ size=16 ┘   └─ tipo ─────┘    hSpacing=27   vSpacing=32
```

Va **dentro del `VisualSampleEntry`** del track de vídeo, detrás de los 78 B fijos de `SampleEntry`+`VisualSampleEntry`:
`moov → trak → mdia → minf → stbl → stsd → avc1/hvc1/mp4v → pasp`. DAR = `1920·27 / (1080·32)` = **1,5**.

## 3. Diseño (lo mínimo que resuelve el problema entero)

- **Se reescribe solo el `moov`**, en sitio, con `pread`/`pwrite`. Los samples no se leen ni se copian: `mdat` nunca se reescribe
  salvo cuando hay que **desplazarlo** porque el `moov` está delante (ver abajo), y entonces se mueve en bloques de 1 MiB con un
  búfer estático de 1 MiB (no hay copia temporal del clip: no hacen falta 2× el tamaño libre en la tarjeta).
- **Cuatro casos**, todos con el mismo código de cirugía:
  1. `pasp` ausente → se insertan 16 B al final de la entrada y se suman 16 B a los **siete** contenedores (`moov`, `trak`, `mdia`,
     `minf`, `stbl`, `stsd`, entrada). Fichero +16 B.
  2. `pasp` presente con otros valores (x264 escribe 1:1; una cámara puede no escribir ninguno) → se corrigen **8 bytes** y no
     cambia ningún tamaño: reescribir un clip ya hecho cuesta 16 B de I/O.
  3. `pasp` ya 27:32 → **no se escribe nada** (ni cambia la fecha): el lote se puede repetir.
  4. `-r` → se quitan los 16 B, se restan a los siete contenedores y el fichero vuelve **byte a byte** a como estaba (prueba 5).
- **Offsets.** Los chunk offsets (`stco`/`co64`) son absolutos. El punto de inserción se conoce en coordenadas del fichero
  original; **todo offset ≥ ese punto suma/resta 16**. Con `moov` al final (el caso de Sony) no hay ninguno detrás: no se toca la
  tabla. Con `moov` delante (`-movflags +faststart`, o cualquier MP4 «progresivo») se corrige la tabla entera y se desplaza el
  `mdat` (prueba 2: los 1000 offsets quedan exactamente +16).
- **Tolerancias:** `stco` y `co64`, cajas con `largesize` de 64 bits (se ajusta el campo de 64, no el de 32; prueba 7), `size == 0`
  (hasta el final del contenedor), varias pistas y pistas que no son de vídeo (se busca el `trak` cuyo `stsd` empieza por una
  entrada visual), clips de cientos de MB (todo el trabajo es O(moov) + I/O de bloques).
- **Se rechaza sin tocar nada** un MP4 fragmentado (`moof`): sus offsets viven en `tfhd`/`trun` y no es el formato de la cámara.
- **No se toca `tkhd`/`mvhd`.** `ffprobe` ya declara DAR 3:2 con solo el `pasp`, y `tkhd` (16.16) es la caja que algunos
  reproductores usan para el tamaño de presentación: cambiarla a 1620 puede añadir barras donde no toca. Se queda como está, a
  propósito.
- **CLI:** `desqueeze [-r] ARCHIVO...`. Nada más.

## 4. Evidencia (mismo fichero, 1920×1080, 40 s, 104 326 650 B)

Clip `h264` + `aac` generado con `x264`/`ffmpeg`; se le quita el `pasp` 1:1 que escribe `x264` (el caso que hay que corregir: el
clip no declara el píxel no cuadrado), se mide, se pasa el binario ARM bajo `qemu-arm`, y se vuelve a medir.

### 4.1 `ffprobe` antes / después

```
### ffprobe ANTES
codec_name=h264
width=1920
height=1080
sample_aspect_ratio=1:1
display_aspect_ratio=16:9
nb_frames=1000
### INSERTAR
demo.mp4: puesto pasp 27:32 (moov 23863 -> 23879 B)
### ffprobe DESPUÉS
codec_name=h264
width=1920
height=1080
sample_aspect_ratio=27:32
display_aspect_ratio=3:2
nb_frames=1000
```

### 4.2 Ni un byte de vídeo

```
### md5 fotogramas ANTES
MD5=7e6a8192302742444487b78c100ff6ea
### md5 fotogramas DESPUÉS
MD5=7e6a8192302742444487b78c100ff6ea
### hash de los paquetes (datos de cada paquete, en orden) ANTES
106865885251f273b3162c8a69577a0a  -
### hash de los paquetes DESPUÉS
106865885251f273b3162c8a69577a0a  -
```

Y el validador, muestra a muestra contra el original (lee `stsz`/`stsc`/`stco`, calcula dónde cae cada muestra y **compara los
bytes**, además de comprobar los solapes):

```
demo.mp4: BIEN
  · 2876 muestras en total
  · mdat [48, 104302771)
  · pasp 27:32 (avc1, 1920×1080, SAR 0.84375, DAR 1.5000)
  · pista vide: 1000 muestras
  · pista soun: 1876 muestras
  · las 2876 muestras son byte a byte las mismas que en grande.mp4
  · mdat sha256 41604594b7a6ed90… (idéntico al original)
```

### 4.3 `moov` antes del `mdat` (`+faststart`)

Mismo clip con `-movflags +faststart` (99 MB): `moov` en 32, `mdat` detrás. Tras quitar y volver a poner el `pasp`:

```
fs_demo.mp4: quitado pasp 27:32 (moov 23879 -> 23863 B)   → SAR 1:1 / DAR 16:9
fs_demo.mp4: puesto pasp 27:32 (moov 23863 -> 23879 B)   → SAR 27:32 / DAR 3:2
MD5=7e6a8192302742444487b78c100ff6ea                    (los mismos 1000 fotogramas)
validador fs_demo.mp4 (99 MB): 0.21 s, 0 problemas       (2876 muestras byte a byte)
```

La prueba `test_moov_antes_de_mdat_desplaza_los_chunks` fija lo importante: `stco` pasa de `[…]` a `[x + 16 …]` y el `mdat`
empieza 16 B más tarde, con el mismo tamaño.

### 4.4 El binario

```
$ ls -l build/desqueeze/desqueeze
-rwxr-xr-x 1 nicolas nicolas 29152 dic  4 12:17 build/desqueeze/desqueeze
$ file build/desqueeze/desqueeze
build/desqueeze/desqueeze: ELF 32-bit LSB executable, ARM, EABI5 version 1 (SYSV), statically linked, stripped
$ readelf -d build/desqueeze/desqueeze
There is no dynamic section in this file.
$ readelf -l build/desqueeze/desqueeze | grep -i interp
(sin PT_INTERP: estático)
$ readelf -A build/desqueeze/desqueeze | head -9
  Tag_CPU_name: "cortex-a5"
  Tag_CPU_arch: v7
  Tag_THUMB_ISA_use: Thumb-2
  Tag_FP_arch: VFPv4-D16          (sin atributo Advanced SIMD: no hay NEON)
```

29 KB (frente a los 273–418 KB de `lutjpg`, que arrastra libjpeg): solo libc de musl y `pread`/`pwrite`.

## 5. Tiempo medido y estimación honesta para la cámara

`qemu-arm` sobre el clip de 104 MB, con la caché del host caliente (es un **suelo**, no una medida de la cámara):

| Operación | Tiempo (host, qemu-arm) |
|---|---|
| Poner el `pasp` con `moov` al final (caso Sony): escribe 16 B al final | **0,01 s** |
| Repetir sobre un clip ya hecho (no escribe nada) | **0,01 s** |
| Poner el `pasp` con `moov` delante: desplaza 104 MB | **0,08 s** |
| Quitar el `pasp` con `moov` delante: desplaza 104 MB | **0,11 s** |
| Validador sobre 99 MB (2876 muestras byte a byte) | 0,21 s (es Python del PC, no va a la cámara) |

Lo que de verdad costará en la cámara **no es la CPU**: el binario recorre 24 KB de `moov` (un `stco` del clip es la caja más
grande; un clip de 30 min ronda los 200 KB) y no hace ni una operación por píxel. El coste es el I/O de la SD:

- **`moov` al final (Sony):** leer ~24 KB (o hasta ~0,5 MB en un clip largo) y **añadir 16 B al final del fichero**. Es una
  escritura de un bloque: del orden de **0,1–1 s por clip**, mande lo que mande el `fsync` sobre exFAT/FUSE.
- **`moov` delante (no es el caso de Sony):** hay que mover `2 × tamaño` bytes. A los ~10–20 MB/s de escritura de la tarjeta,
  **un clip de 300 MB son 30–60 s**. Por eso el lote no lo hace así salvo que el fichero venga ya en ese orden.

Nada de esto se ha medido en la Cortex-A5; lo que sí está medido es que el trabajo de CPU es despreciable frente al I/O.

## 6. Pruebas (`tests/video/test_desqueeze.py`, 10 en verde)

Fixture: MP4 1920×1080 de 1 s con `x264`+`aac`, en dos variantes (`moov` al final y `+faststart`); el binario que corre es el
**ARM real bajo `qemu-arm`**, el mismo fichero que va a la SD.

| # | Prueba | Qué fija |
|---|---|---|
| 1 | `test_inserta_pasp_y_ffprobe_lo_ve` | `pasp` dentro de `avc1`, fichero +16 B y `ffprobe` de `1:1/16:9` a **`27:32/3:2`** con `moov` al final |
| 2 | `test_moov_antes_de_mdat_desplaza_los_chunks` | con `+faststart`, el `mdat` se mueve 16 B y **todos** los chunk offsets quedan +16 |
| 3 | `test_frames_y_samples_identicos[base,faststart]` | md5 de fotogramas **y** de audio, hash de datos de cada paquete, y las 145 muestras byte a byte |
| 4 | `test_idempotente` | segunda pasada: `ya 27:32`, sha256 igual, un solo `pasp` |
| 5 | `test_restaurar_deja_el_fichero_como_estaba` | `-r` devuelve el MP4 **byte a byte** (sha256 igual) y sin `pasp`, también con el `mdat` desplazado |
| 6 | `test_el_validador_no_es_un_sello_de_goma` | con `hSpacing` cambiado a mano el validador **falla** (`28:32`) |
| 7 | `test_co64_y_moov_antes_de_mdat[False,True]` | `co64` de 64 bits y cajas con `largesize`: valores +16 y las muestras donde estaban |
| 8 | `test_lanzador_de_sd` | `LUT/desqueeze.sh` procesa los 3 MP4 de `DCIM`, no toca un `.txt`, se puede repetir y `-r` lo deshace |

```
$ pytest tests/video -q
..........                                                               [100%]
10 passed in 2.53s
$ ruff check scripts/video tests/video
All checks passed!
```

Sin zig, qemu-arm, ffmpeg o ffprobe el módulo entero se **omite con el motivo escrito**; la comprobación estructural
(`valida_pasp.py`) sigue siendo la que manda en todas las pruebas.

## 7. Riesgos (lo que puede salir mal y qué se hace)

| Riesgo | Estado |
|---|---|
| **Reproductor que ignora `pasp`** | Los que lo leen (ffmpeg/ffplay, VLC, mpv, Resolve, Premiere) lo aplican; los que no (algunos TVs y reproductores de móvil, QuickTime) siguen mostrando 1920×1080 aplastado. No hay forma de arreglarlo dentro del fichero sin recodificar. |
| **HDMI / pantalla de la cámara** | El de-squeeze es del **fichero**, no de la señal: la cámara sigue mandando lo que compone su escalador. No mejora ni empeora nada en HDMI ni en la reproducción interna. |
| **La cámara reproduce el clip** | Su lector de MP4 recorre las cajas; el `pasp` es una caja estándar de la entrada de muestra y las cajas que el lector de Sony verifica (`MSNV`, `uuid`, `PROF`, `USMT`, `MTDT`) **no se tocan** (solo cambian tamaños de contenedores y los `stco`). Aun así, **no está probado en la cámara**: es el motivo de la primera prueba física. |
| **Fichero bloqueado / grabando** | El binario abre `O_RDWR`; si la cámara lo tiene abierto o la tarjeta está en solo lectura, falla con mensaje y **no toca nada**. Regla del lote: cámara en reposo. |
| **FUSE de Sony y escritura en `DCIM`** | `lutdcim.sh` escribe en `LUT_OUT`, no en `DCIM`. Aquí se escribe sobre el MP4 original. Si el FUSE no deja escribir ahí, se verá en el primer clip (error de apertura/escritura, fichero intacto) y la alternativa es hacer la copia en `LUT_OUT` antes de tocar (más lento, 2× espacio). |
| **Corte a mitad de la inserción** | Escribir en sitio no es atómico. Con `moov` al final (Sony) solo se añaden 16 B **al final**: un corte deja el clip original completo, con 16 B de basura detrás. Con `moov` delante el desplazamiento sí puede dejar el fichero a medias: no se debe cortar la luz en ese caso. |
| **`tkhd`/`mvhd`** | Se dejan como están a propósito (§3). |

## 8. Cómo probarlo en la cámara real, paso a paso

1. **Preparar la tarjeta** (con el PC, en la SD montada): copiar `build/desqueeze/desqueeze` a `LUT/desqueeze` y
   `scripts/video/userland/desqueeze.sh` a `LUT/desqueeze.sh`. No hace falta nada más: ni `.cube`, ni ficheros de configuración.
2. Grabar con el CFW en **OpenGate C2+A1** (el modo que da 1920×1080 con el contenido 3:2 estirado) dos o tres clips de 5 s.
3. **Entrar por telnet** en la cámara (el mismo acceso con el que se lanza `lutdcim.sh`) y ejecutar:
   ```sh
   sh /android/mnt/sdcard/LUT/desqueeze.sh
   ```
   Debe imprimir `desqueeze : N clips, 0 fallos` y dejar `LUT/desqueeze.log` con la misma línea.
4. **Comprobar el primero**: sacar el clip al PC (o mirarlo desde la propia tarjeta) y
   ```sh
   ffprobe -v error -select_streams v:0 -show_entries stream=width,height,sample_aspect_ratio,display_aspect_ratio clip.MP4
   ```
   Esperado: `width=1920`, `height=1080`, `sample_aspect_ratio=27:32`, `display_aspect_ratio=3:2`. En VLC se ve 1620×1080 (3:2) con
   el círculo redondo.
5. **Comprobar que no ha grabado nada de nuevo**: `ffmpeg -v error -i clip.MP4 -map 0:v -f md5 -` sobre el clip antes y después del
   paso 3 tiene que dar el mismo `MD5=` (guardar el de antes). Y el tamaño del fichero: **+16 B exactos**.
6. **Repetir el lote** (paso 3 otra vez): la segunda pasada dice `ya 27:32` y no cambia ni un byte (ni la fecha).
7. **Deshacer** un clip concreto: `sh /android/mnt/sdcard/LUT/desqueeze.sh -r`, y volver a `1:1 / 16:9`.
8. **Reproducir en la cámara** el clip de-squeezed: si la reproducción interna sigue mostrándolo igual que antes, es lo esperado
   (la cámara no lee `pasp`); lo que importa es que **no se cuelgue** ni se queje del fichero.

## 9. Qué queda sin verificar en la cámara (lista corta)

1. Que el binario musl estático arranca en la A6000 (kernels 3.0.27, sin glibc) — igual que `lutjpg`, pero con este binario nuevo.
2. Que el FUSE de Sony deja **escribir en sitio** un `DCIM/*.MP4` (para `LUT_OUT` se sabe que sí).
3. Que el lector de MP4 de la cámara acepta la caja nueva y reproduce el clip (tamaños de contenedor y `stco` cambiados).
4. El tiempo real por clip en la tarjeta de la cámara (el I/O, no la CPU).
5. Que los reproductores que use el usuario lean `pasp` (fuera de ffmpeg/VLC).

## 10. Fotos: no se hace, y por qué (una línea)

La cámara **no graba fotos anamórficas**: un JPEG no tiene `pasp` ni SAR, y los 6000×4000 del sensor son de píxel cuadrado; el
estiramiento 1,44 es del codificador de vídeo. Reescalar fotos a 1620×1080 inventaría una geometría que la cámara nunca escribió.

## 11. Reproducir

```sh
P=/home/nicolas/Documents/a6000/sony-a6000-electronic-shutter/.venv/bin/python
cd /home/nicolas/Documents/a6000/work/camara-integrado
$P scripts/video/desqueeze.py                       # compila -> build/desqueeze/desqueeze (necesita zig)
$P -m pytest tests/video -q                         # 10 pruebas con qemu-arm, ffprobe y validador
$P scripts/video/valida_pasp.py --antes ORIGINAL CLIP.mp4
```
