# Tema 78 — T56-1 por `-icount` y qué datos faltan de verdad para los criterios 1 y 2

| | |
|---|---|
| Caso | EMU-WBI-100 · T56-1/T55-1 (ventana `entry_resume`) y bloqueo de los criterios 1 y 2 |
| Fecha | 02-12-2026 |
| Estado | **MEDIDO el intento por `-icount` (no sirve tal cual)**; inventario de entradas que faltan, con rutas y contenido |
| Cámara | **no se ha tocado** |

## 1. Lo medido

Árbol `~/.cache/a6000-emu/t561/a6000-qemu`: se restauró `hw/misc/arm_l2x0.c` al de la pila de 24 parches (el 158
estaba aplicado y se revirtió; `ninja qemu-system-arm` en 1 min) y se arrancó la NAND sintética 3.21
(`state/synth.nand`, la única de disco).

| corrida | extra de QEMU | `entry_resume` | `liro resume complete` | ventana (reloj del invitado) |
|---|---|---|---|---|
| `t78/base` | — | 5 720,475 ms | 5 936,997 ms | 216,522 ms |
| `t78/base2` | — | 5 675,901 ms | 5 875,727 ms | **199,826 ms** |
| `t78/icount` | `-icount auto` | no llega | no llega | — (220 s de pared, parado tras `LD3`) |
| `t78/icount6` | `-icount shift=6` | no llega | no llega | — (265 s de pared, parado tras `LD3`) |

Dos hechos:

1. **La ventana es reproducible al microsegundo** en dos corridas independientes (199,826 ms), así que no es ruido
   del anfitrión: ya está cuantizada por el reloj del invitado. Eso debilita la hipótesis de que bajar la lentitud
   del anfitrión (icount) la reduzca por sí sola.
2. **`-icount` no es viable con este modelo**: en las dos variantes el invitado no pasa de `LD3: Load Image` y no
   llega ni a la consola en 220-265 s de pared. Con `auto` y con `shift=6` el arranque se queda en la carga de la
   WBI (una sola `stage 1`, sin klog). Hipótesis: los temporizadores del modelo (`hwtimer`, PMIC) se apoyan en el
   reloj de QEMU y con icount el invitado espera un flanco que no llega en el orden que espera. **INFERIDO**: no se
   ha diseccionado el motivo; para usarlo habría que revisar el modelo de temporizadores con `-icount`.

Conclusión de T56-1: **el 158 no sirve (tema 59) y `-icount` no arranca el invitado**. No hay, hoy, una vía medida
que lleve `entry_resume` a ≤ 20 ms. La ventana de 199,8 ms es de la 3.21; la de la 4.20 del informe (89,7 ms) no se
puede reproducir sin su NAND.

## 2. Inventario de lo que falta (verificado, no inferido)

Los criterios 1 y 2 exigen arrancar la 4.20 y la 4.11 real. En este disco **no están las entradas**:

| Lo que se necesita | Dónde se buscó | Qué hay |
|---|---|---|
| Paquete CFW 4.20 | `build/wbi_propio/cfw-420-sellada-pc-a5/package-4.20/` | **solo `SHA256SUMS`** (sin `firmware_packed.dat`) |
| Paquete CFW 4.19 | `build/wbi_propio/cfw-419-sellada-pc-a5/package-4.19/` | **solo `SHA256SUMS`** |
| Volcado WBI 4.11 (`nflasha5`) | `analysis/camera-dumps/2026112{7,8}-wbi-nflasha5*` | **solo `pull.log`/`SHA256SUMS`**, ningún `.bin` |
| NAND 4.20 (`bt420/e.nand`) | todo `/home` | **no existe**; `~/.cache/a6000-emu/` solo tiene `ag70`, `escena58`, `pkgs/stock-3.21`, `t561` |
| Árboles `ag*` | `~/.cache/a6000-emu/` | **solo `ag70`** (scripts sueltos, `live_data.bin` de 2 248 B; sin `a6000-qemu` ni NAND) |
| Clon QEMU en el repo principal | `references/external/a6k-emulator` | **no existe** en el worktree de `main`; los tests de máquina se omiten |
| Paquetes 4.20/4.11 en el disco | `find /` por `package-4.20`, `firmware_packed.dat`, `*nflasha5*.bin` | solo 3.21 de fábrica y CFW ajenos (3.39/3.40/3.41/3.63) |

`build_package_wbi_propio.py --sellada-pc` **sí existe** (`scripts/gui/`, 15 948 B), pero sus entradas
(`TAR_BIS`, `NFLASHA5`) no están. `--lista` necesita el tar derivado del 4.11, que tampoco está. Por eso **no se
puede fabricar** aquí ni la 4.20 ni la 4.11: no es que no se haya intentado, es que faltan los bytes de partida.

Comprobaciones extra del 02-12: `git fsck --unreachable` del repo principal (75 blobs inalcanzables; el mayor,
21,5 MB, es un log de REA) **no** contiene el paquete, y `git log --all -- build/wbi_propio` solo versiona los
`SHA256SUMS`. Barrido estático de `av-cam.bin` (Thumb, base `0x43541000`): 43 `mov` con `0x7d0`, pero en las 66
funciones que llama el cuerpo del LC (`0x43787F78`) el único candidato es `0x438fe5e4 mov r2,#0x7d000`
(512 000, no 2 000): **no hay un timeout de 2 s en las llamadas directas** (coincide con el tema 62 y deja H1 en
una llamada de segundo nivel, sin poder discriminarla sin la corrida de la 4.20).

## 3. Qué desbloquea

1. Copiar a este equipo **cualquiera** de estas parejas:
   - `build/wbi_propio/cfw-420-sellada-pc-a5/package-4.20/firmware_packed.dat` (o el `.tar`), o
   - `~/.cache/a6000-emu/bt420/e.nand` (o cualquier NAND con la 4.20 instalada), y
   - el volcado `nflasha5` de la **4.11 real** (o su tar derivado) para la contraparte.
2. Con eso: `completa.py nand PAQUETE 4.20.nand` → humo `A6000_EMU_HUMO=1` → tabla del criterio 1; y el 4.21 con
   `build_package_wbi_propio.py --sellada-pc`.
3. Para T56-1 sin 4.20: decidir si se toca el modelo de temporizadores para que `-icount` arranque, o se mide el
   tramo con otra instrumentación (sonda 155/159) sobre la 3.21.
