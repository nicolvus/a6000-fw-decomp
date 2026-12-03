# G120 — FILM-3: textura de película sobre el JPEG (grano, halation, bloom, viñeta)

Estado: **hecho offline 02-12-2026** (medido en este equipo; falta el post-proceso en cámara y el tiempo por foto real). Origen: G98 §5.

## 1. Dónde va y por qué

El JPEG sale del ISP ya con la gamma y el color hechos: la textura no puede ir en `av-cam` (no hay etapa de grano y el ISP solo admite 5×9×9, G90 §C). Va **después del `.cube`**, en el mismo sitio que ya recorre los píxeles: `scripts/lut/userland/lutjpg.c` (LUT 3D completa por software, G91). Ahí el buffer está en RGB de 8 bits y en la cámara se dispone de libjpeg estática para musl.

`scripts/lut/userland/textura.c` (+ `textura.h`) es una unidad independiente de ~150 líneas, sin libjpeg ni malloc por píxel: recibe el búfer y cuatro enteros 0…100 (grano, halation, bloom, viñeta) más la semilla. La llamada en `lutjpg.c` va justo antes de `jpeg_write_scanlines`, cuando ya se tiene la imagen entera:

```c
textura_params tp = {30, 8, 6, 12, 1};
textura_aplica(rgb, di.output_width, di.output_height, 3, &tp);
```

No se ha enganchado todavía en `lutjpg.c` porque aquí **no hay toolchain ARM con libjpeg** (`zig`/`qemu-arm`/`arm-jpeg` no están, los tests de G91 se saltan): añadir la llamada sería un cambio que no puedo compilar ni ejecutar, y `lutjpg` es el binario que corre en la cámara. Queda como paso de integración de una línea.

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

## 4. Coste (MEDIDO en x86, ESTIMADO en la cámara)

| Implementación | 24 MP, todas las etapas | Por megapíxel |
|---|---|---|
| C nativo (`clang -O2`, x86) | **1,62 s** | 67 ms/MP |
| numpy (referencia, `textura.py --mide`) | 2,5 s | 105 ms/MP |

**Estimación ARM (no medida):** la Cortex-A5 de la cámara no tiene NEON y todo el código es entero escalar; frente a un x86 moderno en este tipo de bucles, 10–25× es el orden habitual ⇒ **≈ 0,7–1,7 s/MP**, es decir **17–40 s** para un JPEG de 24 MP (6000×4000). Un JPEG pequeño (2 MP) quedaría en 1,5–3,5 s. Es una estimación, no una medida: sin `qemu-arm` ni libjpeg para ARM no se puede cronometrar aquí.

## 5. Límites

- **No integrado aún en `lutjpg.c`** (ver §1): falta compilar y cronometrar en ARM.
- El grano es un modelo estadístico (ruido uniforme con envolvente `l·(255−l)`), no un barrido de un negativo real; el tamaño de grano es de 1 píxel (no hay parámetro de tamaño). `shortcut: grano de 1 px y halation/bloom con box blur, subir a grano con tamaño y desenfoque gaussiano si se compara con un escaneado real`.
- La halation y el bloom necesitan la imagen entera en memoria (blur): en la cámara eso es 3·w·h bytes ≈ 72 MB a 24 MP. Si no cabe, la ruta por filas sólo admite grano y viñeta (los dos son locales por píxel).
- Falta la comparación 1:1 con un JPEG de la cámara revelado a mano (FILM-11) y el tiempo por foto en cámara.
