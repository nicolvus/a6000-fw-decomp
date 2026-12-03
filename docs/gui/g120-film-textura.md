# G120 — FILM-3: textura de película sobre el JPEG (grano, halation, bloom, viñeta)

Estado: **hecho y compilado para ARM 02-12-2026** (integrado en `lutjpg` con `-t`, ejecutado bajo `qemu-arm` sobre un JPEG real de la cámara; falta
cronometrarlo en la cámara física). Origen: G98 §5.

## 1. Dónde va y por qué

El JPEG sale del ISP ya con la gamma y el color hechos: la textura no puede ir en `av-cam` (no hay etapa de grano y el ISP solo admite 5×9×9, G90 §C). Va **después del `.cube`**, en el mismo sitio que ya recorre los píxeles: `scripts/lut/userland/lutjpg.c` (LUT 3D completa por software, G91). Ahí el buffer está en RGB de 8 bits y en la cámara se dispone de libjpeg estática para musl.

`scripts/lut/userland/textura.c` (+ `textura.h`) es una unidad independiente de ~150 líneas, sin libjpeg ni malloc por píxel: recibe el búfer y cuatro
enteros 0…100 (grano, halation, bloom, viñeta) más la semilla. **Ya está enganchada** en `lutjpg.c` con la opción `-t grano,halation,bloom,vineta`
(se aplica después del `.cube`, antes de escribir el JPEG):

```
lutjpg [-q 1-100] [-t grano,halation,bloom,vineta] LUT.cube entrada.jpg salida.jpg
```

Sin `-t` el bucle sigue siendo por filas (memoria ≈ LUT + una fila). Con `-t`, la halation y el bloom necesitan vecinos y la viñeta la imagen
entera, así que el JPEG se procesa de una vez: **3·w·h bytes** de búfer (72 MB a 24 MP), liberado también en el camino de error (`longjmp`).

Se compiló con el toolchain ARM montado el 02-12-2026: `zig` (0.17.1) + `qemu-user` (11.1.3) del repo, y **libjpeg-9f estática** para
`arm-linux-musleabihf` compilada con `zig cc` en `~/.local/arm-jpeg` (`LUTJPG_JPEG`). Binario: 273 KB, ARM estático, sin NEON.

```sh
sudo pacman -S zig qemu-user
tar xzf jpegsrc.v9f.tar.gz && cd jpeg-9f
./configure --host=arm-linux-musleabihf CC="zig cc -target arm-linux-musleabihf" \
            --prefix=$HOME/.local/arm-jpeg --disable-shared --enable-static && make install
```

## 2. El algoritmo

Todo en **enteros** (nada de coma flotante: la Cortex-A5 de la cámara es VFPv4 escalar), y **determinista**: el grano sale de un hash de las coordenadas, no de un generador secuencial, así que el resultado no depende del orden de proceso.

| Etapa | Qué hace | Parámetros |
|---|---|---|
| **Grano** | Ruido uniforme `±amp` **igual en R, G y B** (no crea croma) con `amp = grano·26·l·(255−l)/1625600`: 0 en negro y en blanco, máximo en medios tonos | `grano` 0…100 → hasta ±26 LSB |
| **Halation** | Máscara de luces `l > 200`, dos box blur de radio `w/150`, suma con tinte cálido (255, 170, 110) | `halation` 0…100 |
| **Bloom** | Igual, umbral 225, radio `w/400`, tinte neutro | `bloom` 0…100 |
| **Viñeta** | Factor radial cuadrático `256 − vineta·256·d²/d²esquina/100` | `vineta` 0…100 |

Orden: halation → bloom → viñeta → grano (el grano es lo último que fija el revelado). Presets por familia en `textura.PRESETS`: `dia` (6, 8, 6, 10), `neg` (14, 4, 4, 16), `bn` (30, 0, 0, 12).

## 3. Verificación (MEDIDO)

`scripts/lut/textura.py` es la referencia numpy del mismo algoritmo y `tests/test_g120_textura.py` compila el C con clang a nativo y compara byte a byte:

- **Equivalencia exacta** C ↔ numpy en 5 configuraciones — `(37,53,3)` todo activo, sólo grano, sólo viñeta, **monocromo (21,19)** y todo a 100 con otra semilla —: `max|dif| = 0` en todas. Un solo LSB de diferencia sería un look distinto en cámara y en el PC.
- **Propiedades**: sin parámetros la imagen no se toca; el grano pesa >4× más en medios (σ 15,2) que en sombras/luces (σ < 1) y no altera el croma (`R == G == B`); halation y bloom sólo salen de las luces y la halation es cálida (`R > G > B`); la viñeta respeta el centro y cae al 60 % en la esquina con `vineta = 60`; los presets son plausibles y el B/N es el de grano más grueso.
- **JPEG real de la cámara**: sobre un `analysis/camera-dumps/*/*.jpg` (reducido ×4 en el test) el pipeline no rompe el rango, añade grano medible y el JPEG de salida se escribe.
- `clang -O2 -Wall -Wextra` sobre `textura.c`: sin avisos. `ruff` y `mypy` limpios en `textura.py`.

## 4. Coste (MEDIDO)

| Ejecución | 24 MP (6000×4000), LUT 17³ | Por megapíxel |
|---|---|---|
| `lutjpg` ARM bajo `qemu-arm`, sin `-t` | 6,8 s | 0,28 s/MP |
| `lutjpg` ARM bajo `qemu-arm`, con `-t 30,8,6,12` | **33,9 s** | 1,41 s/MP |
| lo mismo con `-r` (coste mínimo: mosaico de grano, viñeta separable, halo a 1/8) | **15,5 s** | 0,65 s/MP |
| C nativo x86 de `textura.c` solo (`clang -O2`) | 1,62 s | 67 ms/MP |
| numpy (referencia, `textura.py --mide`) | 2,5 s | 105 ms/MP |

El modo `-r` (G122 §V4) deja el mismo byte con la mitad de tiempo: **30,3 s → 15,5 s** por foto de 24 MP en el binario ARM. La textura añade **27,1 s** (13,7 s con `-r`) a la foto de 24 MP en el binario ARM real ejecutado con `qemu-arm` (1,13 s/MP de textura sola). `qemu-arm` ejecuta las
mismas instrucciones ARM que la cámara pero interpretadas, así que esta cifra es una **cota superior razonable del hardware**, no una medida del
hardware: en la Cortex-A5 a 1 GHz (sin NEON, VFPv4 escalar, que es lo que usa este código) el mismo código debería tardar menos, pero no hay cristal
para saber cuánto hasta probarlo en la cámara. Para comparar: 24 MP de LUT 17³ sin textura son 6,8 s en el mismo entorno.

## 5. Límites

- El tiempo está medido con `qemu-arm`, no en la cámara (ver §4); falta el cronómetro real.
- El grano es un modelo estadístico (ruido uniforme con envolvente `l·(255−l)`), no un barrido de un negativo real; el tamaño de grano es de 1 píxel (no hay parámetro de tamaño). `shortcut: grano de 1 px y halation/bloom con box blur, subir a grano con tamaño y desenfoque gaussiano si se compara con un escaneado real`.
- Con `-t` la imagen entera va en memoria: 3·w·h ≈ 72 MB a 24 MP, además del JPEG descodificado. Si en la cámara no cupiese, el grano y la viñeta
  podrían quedarse en la ruta por filas (son locales por píxel) y la halation/bloom exigirían un búfer de bandas.
- Falta la comparación 1:1 con un JPEG de la cámara revelado a mano (FILM-11) y el tiempo por foto en cámara.
