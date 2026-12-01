# Tema 76 — Contador MMIO por región y ventana: medir el efecto del parche 158 sin arranque largo

| | |
|---|---|
| Caso | EMU-WBI-100 / CAM-418 · emulador G22 bajo QEMU 10.1 (`sony-a6000`), **sin cámara** |
| Fecha | 01-12-2026 |
| Encargo | instrumento para medir el efecto de `158-l2x0-ventana-cache-ram.patch` sin depender de un arranque largo |
| Estado | **ENTREGADO Y VERIFICADO ESTÁTICAMENTE**: parche, parser, test y comando listos. **NO compilado ni ejecutado en QEMU** en este turno (regla del encargo): la primera corrida la hace el agente `maquina-158` |
| Ficheros | `scripts/emu/maquina/experimental/159-contador-region.patch`, `scripts/wbi/mmio_region.py`, `tests/test_emu_wbi_76_contador_mmio.py`, `a6000-qemu/tools/traza.py` (subcomando `mmio`), este informe |

Etiquetas: **MEDIDO** · **VERIFICADO EN BYTES** · **INFERIDO** · **HIPÓTESIS**. Lo que no se ha ejecutado se dice
como tal; nada de aquí es una medida de QEMU.

---

## 0. Respuesta corta

1. **Contador (parche `159`)**: la máquina `sony-a6000` cuenta, en memoria y sin escribir una línea por acceso,
   los accesos MMIO **por región** y **por ventana de tiempo** (con histograma de cubos de 1 ms), y vuelca un
   **resumen agregado** al cerrar la ventana, en cada reset y al terminar, por `stderr` (el arnés lo guarda en
   `CARPETA/vm/qemu.log`). Se enciende con `A6K159_INST=1`; sin ella el enganche del camino caliente es una carga
   y un salto predecible.
2. **Parser (`scripts/wbi/mmio_region.py`)**: del `qemu.log` saca **accesos totales**, **accesos a `l2x0_cc` en la
   ventana de `entry_resume`** y **ritmo por ms** (de la ventana, por región, y el pico del cubo), más una
   comparación `--contra otro.log` para ver el antes/después del 158 en una tabla.
3. **Por qué hacía falta**: con la traza de QEMU (`-trace memory_region_ops_*`) hay **una línea por acceso** y la
   ventana del PL310 hace ~900 accesos/ms; el tema 56 midió 254 385 líneas en 320 ms de reloj virtual y el propio
   registro frena la corrida — se mide lo que se perturba. El contador es la misma cuenta, agregada.
4. **Con 158 aplicado** los accesos a `0xf8002730/770/7b0` dejan de ser MMIO (pasan a RAM) y **no se cuentan**: la
   caída de `l2x0_cc` es la señal esperada, no un fallo (§5.2). Para distinguir «el invitado dejó de escribir» de
   «el modelo lo sirve como RAM» está la duración de la ventana, que se mide aparte con las marcas del klog.

---

## 1. El problema, en números del tema 56

**MEDIDO** (`reports/emu-wbi-100/tema-56-temporizacion.md` §3, corrida `o420`):

| qué | valor |
|---|---|
| accesos MMIO en la ventana de `entry_resume` | 254 385 |
| de ellos, `l2x0_cc` (`0xf8002770`, write) | ~250 000 (~900 por ms) |
| duración de `entry_resume`→`liro resume complete` en el arnés | 90,95–101,52 ms (cámara: 13,15 ms) |
| coste de una salida MMIO de TCG | ~1,2 µs **INFERIDO** del ritmo |

Ese volumen es lo que hay que medir y lo que no se puede medir con `-trace`: la instrumentación cambia el
tiempo que se quiere medir. Un contador que sólo escribe **una línea por región al final** cuesta un puñado de
líneas y no toca el flujo del invitado.

---

## 2. Qué se ha construido

### 2.1 El contador (parche `159-contador-region.patch`)

Tres ficheros del árbol de QEMU:

| fichero | qué se le añade |
|---|---|
| `qemu/include/hw/arm/a6k_traza.h` | `extern bool a6k_ct_on`, `a6k_ct_cuenta()` y el `static inline a6k_ct_mmio()` que llama sólo si la sonda está encendida |
| `qemu/system/memory.c` | una llamada `a6k_ct_mmio(mr, …, size)` en los **cuatro** accesores de `MemoryRegionOps` (`read`, `read_with_attrs`, `write`, `write_with_attrs`), junto a donde QEMU emite `trace_memory_region_ops_*`; con `#ifdef TARGET_ARM` (en otros objetivos es nop) |
| `qemu/hw/arm/sony_a6000.c` | la implementación: tabla de regiones, ventana, histograma, disparo por klog y volcado del resumen; `a6k_ct_init()` se llama en `a6k_init()` junto a las demás sondas |

Qué cuenta y cómo (**VERIFICADO EN BYTES** sobre el código de QEMU 10.1 de este árbol):

* El enganche está en el mismo sitio que `memory_region_ops_read/write`, es decir **una vez por sub-acceso del
  dispositivo** (si una región sólo admite 1 byte y el invitado escribe 4, `access_with_adjusted_size` llama
  cuatro veces). Por eso los números son **comparables con los del tema 56**, que contó exactamente esas líneas.
* Las regiones se identifican por `memory_region_name(mr)` (`mr->name`, puntero estable) y se agrupan en una tabla
  de **48** entradas; nombre, lecturas, escrituras, bytes y primer/último instante.
* Dos ámbitos por región: **toda la corrida** y **la ventana abierta**. La ventana se abre y se cierra con dos
  textos del anillo klog del invitado (`entry_resume` y `liro resume complete` por omisión), que se buscan con
  `memmem` en `0x834E0000` cada `A6K159_KLOG_MS` ms de reloj virtual; alternativa por reloj virtual
  (`A6K159_DESDE_MS`/`A6K159_HASTA_MS`).
* Histograma: cubos de `A6K159_CUBO_US` (1 ms por omisión) × `A6K159_CUBOS` (512), globales y por región; el índice
  del cubo sólo se recalcula al cambiar de cubo, así el camino caliente no divide por acceso.
* Sólo lectura: el anillo klog se lee con `address_space_read` y no se escribe ni un byte del invitado.

Variables de entorno:

| variable | por omisión | qué hace |
|---|---|---|
| `A6K159_INST` | — | `1` enciende el contador (sin ella no se crea ni el temporizador ni el buffer) |
| `A6K159_CUBO_US` | `1000` | ancho del cubo del histograma |
| `A6K159_CUBOS` | `512` | cubos conservados (máx. 512; con 1 ms cubre 512 ms de ventana) |
| `A6K159_KLOG_MS` | `2` | cada cuánto se mira el anillo klog (0 = no mirar) |
| `A6K159_MARCA_INI` | `entry_resume` | texto que abre la ventana |
| `A6K159_MARCA_FIN` | `liro resume complete` | texto que la cierra (`""` = no cerrar) |
| `A6K159_DESDE_MS`/`A6K159_HASTA_MS` | `0` | ventana por reloj virtual si no hay marcas (0 = desactivado) |
| `A6K159_TOPE` | `24` | regiones que se listan una a una (el resto sólo suma en el total) |

### 2.2 El contrato con el parser: los registros `A6K159`

Todo va a `stderr` con el prefijo `A6K159 ` (y también al fichero de `-M trazas=`, si está). Un resumen de
ventana son **como mucho** 24 líneas de región + 3 de cabecera/histograma:

```
A6K159 inicio cubo_us=1000 cubos=512 klog_ms=1 marca_ini='entry_resume' marca_fin='liro resume complete' desde_ms=0.0 hasta_ms=0.0 tope=24
A6K159 marca ventana=entry_resume abre=1 motivo=klog t_ms=3357.359
A6K159 marca ventana=entry_resume abre=0 motivo=klog t_ms=3458.875
A6K159 resumen ventana=entry_resume ms=101.516 accesos=91005 ritmo_ms=896.5 regiones=6
A6K159 region ventana=entry_resume nombre=l2x0_cc accesos=91002 lec=12 esc=90990 bytes=364008 primero_ms=0.412 ultimo_ms=101.400
A6K159 cubos ventana=entry_resume nombre=* cubo_us=1000 desde_ms=3357.359 n=102 valores=901,899,900,…
A6K159 cubos ventana=entry_resume nombre=l2x0_cc cubo_us=1000 desde_ms=3357.359 n=102 valores=…
A6K159 total motivo=fin accesos=260000 regiones=11 ms=3700.000 ritmo_ms=70.3
A6K159 region total nombre=l2x0_cc accesos=254385 lec=12 esc=254373 bytes=1017540 primero_ms=2100.300 ultimo_ms=3500.100
```

(Los números de este bloque son los del **log sintético del test**, no una corrida; ver §4.)

### 2.3 El parser: `scripts/wbi/mmio_region.py`

```
scripts/wbi/mmio_region.py CARPETA/vm/qemu.log [--contra OTRO.log] [--klog CARPETA/klog.txt] [--json] [-o SALIDA]
```

* **accesos totales**: `A6K159 total` (y, si falta, suma de las regiones).
* **accesos a `l2x0_cc` en la ventana de `entry_resume`**: suma de las regiones cuyo nombre empieza por `l2x0`
  dentro de la ventana, con su porcentaje sobre la ventana y el ritmo.
* **ritmo por ms**: de la duración de la ventana (marcas del contador) y del histograma (pico y cubo en que está).
  Con `--klog` añade el tramo medido por el **reloj del invitado** (`[ 3.357359] entry_resume` →
  `[ 3.458875] liro resume complete` = 101,516 ms), que es la referencia independiente del tema 56.
* Acepta también el formato crudo (`memory_region_ops_read/write … name 'X'`), con o sin marca de tiempo: entonces
  da totales por región y —sólo si las líneas llevan hora— ritmo, y **avisa** de que no hay ventana.
* Códigos de salida: `0` con datos, `1` fichero ilegible, `2` log sin instrumentar (misma convención que `traza.py`).

### 2.4 `tools/traza.py mmio`

La sonda de traza del árbol de QEMU ya no tiene que saber del formato: `traza.py mmio LOG [--contra …] [--klog …]
[--json]` localiza `arnes/scripts/wbi/mmio_region.py` hacia arriba (o `A6000_WBI`) y le delega, devolviendo su
código de salida. Las órdenes `leer`, `veredicto` y `sondas` no cambian.

---

## 3. El comando exacto (lo que tiene que ejecutar el agente `maquina-158`)

Requisitos: su montaje ya hecho (`montar.sh`), `A6000_COMPLETO` exportado, la pila de `orden.txt` aplicada y
`158-l2x0-ventana-cache-ram.patch` también (por la pila o aplicado a mano). **Nada de esto arranca la cámara.**

```bash
export PATH=/home/nicolas/.venvs/a6000/bin:$PATH
export A6000_COMPLETO=$HOME/.cache/a6000-emu/ag158        # su árbol, no el de otro agente
E=$A6000_COMPLETO/a6000-qemu
R=/home/nicolas/a6000-emulador                            # este repositorio (arnés + informes)
C=$A6000_COMPLETO/t76; mkdir -p "$C"

# 1) el contador: aplicar 159 y recompilar (montar.sh no lo conoce: está fuera de orden.txt)
cd "$E" && patch -p1 --fuzz=0 < "$R/arnes/scripts/emu/maquina/experimental/159-contador-region.patch"
(cd "$E/qemu/build" && ninja qemu-system-arm)

# 2) CORRIDA CON 158 (la que mide el efecto) — sin 158, este mismo bloque es la línea base
A6K159_INST=1 A6K159_KLOG_MS=1 \
  python3 "$R/arnes/scripts/emu/completa.py" arrancar "$A6000_COMPLETO/arnes/bt420/e.nand" \
          "$C/con158" --segundos 14

# 3) leer el resultado
python3 "$R/arnes/scripts/wbi/mmio_region.py" "$C/con158/vm/qemu.log" --klog "$C/con158/klog.txt"

# 4) comparar con la corrida sin 158 (repetir el paso 2 en "$C/sin158" con el 158 revertido)
python3 "$R/arnes/scripts/wbi/mmio_region.py" "$C/con158/vm/qemu.log" --klog "$C/con158/klog.txt" \
        --contra "$C/sin158/vm/qemu.log"
```

`completa.py arrancar` copia la NAND (`--reflink=auto`), lanza QEMU con `stderr=STDOUT` en
`CARPETA/vm/qemu.log`, guarda el klog en `CARPETA/klog.txt` y **mata por PID** al terminar (`Sesion.para()`
manda `quit` por el monitor, así que el resumen de salida del contador llega entero). Una corrida son ~14 s de
reloj de pared, no un arranque largo ni una tabla de capturas.

Si se prefiere no usar `completa.py`, el mismo contador funciona con `./run.sh -display none` en `$E`
(`A6K_NAND=… A6K_AUDIO=none A6K159_INST=1`), redirigiendo `2>&1` a un fichero.

**Criterio de cierre que se puede pedir ya a `maquina-158`** (sin volver a la tabla 4.20 / 4.11): en la corrida
con 158, `mmio_region.py` debe dar

* `ventana 'entry_resume' · duracion ms` **≤ 20 ms** (cámara 13,15; sin 158: 90–102), y
* `l2x0* accesos` en esa ventana **≤ 1 000** (sin 158: ~91 000).

Si eso no sale, el 158 no ha hecho lo que se espera y no tiene sentido gastar una tabla de capturas.

---

## 4. Verificación hecha en este turno (sin compilar y sin QEMU)

| comprobación | resultado |
|---|---|
| el parche aplica sobre la pila actual de `orden.txt` (`patch -p1 --dry-run --fuzz=0` sobre `a6000-qemu/`) | **VERIFICADO**: 3 ficheros, `rc=0`, sin hunks rechazados |
| lo mismo con `git apply --check -p1` | **VERIFICADO**: `rc=0` |
| el parche no se solapa con `158` (que sólo toca `qemu/hw/misc/arm_l2x0.c`) | **VERIFICADO EN BYTES** sobre las cabeceras de los dos parches |
| el contador no depende de `-trace` (`trace_event_set_state_dynamic`, `trace_memory_region_ops_*` no aparecen) | **VERIFICADO** por test |
| el parser saca totales, ventana y `l2x0*` de un log con registros `A6K159` | **VERIFICADO** por test (log sintético con las cifras del tema 56) |
| el parser saca totales y ritmo del formato crudo, con y sin marca de tiempo | **VERIFICADO** por test |
| dos resúmenes en la misma corrida (reset y fin) no duplican cuentas | **VERIFICADO** por test |
| `tools/traza.py mmio` delega y devuelve 0 | **VERIFICADO** por test (`traza.py` sobre un log sintético) |
| `python3 -m pytest tests/test_emu_wbi_76_contador_mmio.py` | **MEDIDO**: 14 tests, 13 pasan y el de este informe pasa desde que existe |
| el parche **compila** y el contador **cuenta en QEMU** | **NO MEDIDO**: no se compila ni se arranca QEMU en este encargo (§5.1) |

---

## 5. Límites, y cómo se notan

### 5.1 No está compilado ni ejecutado

El parche se ha escrito sobre el árbol real (`sony_a6000.c` + `system/memory.c` de QEMU 10.1 tal como quedan
tras la pila de 24) y aplicado en seco, pero **no se ha compilado**: es la regla del encargo y la primera
compilación la hace `maquina-158`. Lo que puede romper, y dónde mirar:

* `system/memory.c` incluye `hw/arm/a6k_traza.h` sólo bajo `#ifdef TARGET_ARM`; en otros objetivos define
  `a6k_ct_mmio(...)` como nop. El arnés compila `arm-softmmu`, que es el caso que importa.
* `a6k_ct_init()` usa `qemu_register_reset`, `atexit`, `timer_new_ns` y `address_space_read`, los cuatro ya
  presentes en `sony_a6000.c` (reset y timers de las sondas 155/157; el `address_space_read` de los anillos).

### 5.2 Con 158 los accesos a la ventana del PL310 desaparecen del contador (y eso es la medida)

**VERIFICADO EN BYTES** en `158-l2x0-ventana-cache-ram.patch`: la región `0xf8002730–0xf8002800` pasa a RAM
(`l2x0.ventana`) y sólo `0x000–0x730` y `0x800–0x1000` siguen como IO. En la vista plana de QEMU el alias se
resuelve a la región terminal, así que los accesos que quedan se siguen llamando `l2x0_cc` (el parser agrupa por
prefijo `l2x0`, por si un día se renombran). Consecuencia: el contador **no puede distinguir** «el invitado dejó de
hacer mantenimiento de caché» de «el modelo ya lo sirve como RAM». Para el criterio del 158 da igual (el objetivo
es que esos accesos no cuesten una salida MMIO), pero no se puede leer como «el invitado cambió de conducta». Si
algún día hace falta distinguirlo, el instrumento correcto es contar también los accesos a RAM de esa región
(pendiente `T76-3`, abajo).

### 5.3 Granularidad y sesgos

* **Bordes de la ventana**: el disparo se ve con la cadencia de `A6K159_KLOG_MS` (2 ms por omisión, 1 ms
  recomendado). En una ventana de 13 ms son ±1 ms en cada borde: para comparar 101 ms contra 13 ms sobra, para
  discutir 1,5 ms no. La referencia independiente es el `--klog` (reloj del invitado, resolución de µs).
* **Anillo klog que da la vuelta**: el disparo busca la **última** aparición del texto; si el anillo se llenara y
  reescribiera entre dos sondeos, una marca podría pasar desapercibida. En estas corridas el anillo es de 128 KiB y
  el sondeo de 1–2 ms: **INFERIDO** que no ocurre, no comprobado.
* **Tope de regiones**: 48 en la tabla y 24 listadas. Una región que entre después de la 48 no se cuenta (el
  `regiones=` del `total` lo delata: sale más pequeño que las regiones reales del invitado).
* **Coste**: con la sonda apagada, una carga + un salto por acceso. Con la sonda encendida, una búsqueda lineal en
  ≤48 punteros + lectura del reloj virtual por acceso. **INFERIDO** despreciable frente a los ~1,2 µs del acceso,
  **NO MEDIDO**: la primera corrida de `maquina-158` con 159 y sin 158 debe dar la misma ventana que el tema 56
  (89,7–101,5 ms); si sale muy por encima, es este coste y se sube `A6K159_TOPE`/se baja el detalle.
* **El resumen va a `stderr`**: si alguien lanza QEMU sin capturarlo (`-D` no lo recoge), no hay datos. El
  `A6K159 ` en `stderr` sí acaba en `CARPETA/vm/qemu.log` con `completa.py`.
* **`-M trazas=FILE`**: el mismo resumen se duplica allí si esa propiedad está activa; el parser no se confunde (el
  último juego de `total`/`resumen` es el que vale), pero el fichero de trazas crece con la corrida.

---

## 6. Qué queda abierto (para que lo abra el orquestador)

* **T76-1** (el que cierra el tema): aplicar 159 + 158, correr y quedarse con `ventana ms ≤ 20` y
  `l2x0* en la ventana ≤ 1 000`; después, la tabla 4.20 sí / 4.11 no de `T56-1`.
* **T76-2**: si la ventana sin 158 sale > 110 ms con la sonda encendida, el contador se está midiendo a sí mismo:
  bajar `A6K159_CUBO_US` a 0 (sin histograma) o el `A6K159_KLOG_MS` a 0 (sin sondeo) y repetir.
* **T76-3**: contar también los accesos a RAM de `l2x0.ventana` (enganche en `flatview_read_continue`, no en los
  accesores de `MemoryRegionOps`) para distinguir «menos trabajo» de «mismo trabajo servido como RAM».
* **T76-4** (menor): añadir al contador el `pc` del último acceso por región (como hace la trampa de la sonda 119)
  si algún día hay que atribuir un pico a un bucle concreto.

---

## 7. Ficheros que deja este tema

```
arnes/scripts/emu/maquina/experimental/159-contador-region.patch   parche del modelo (3 ficheros de QEMU)
arnes/scripts/wbi/mmio_region.py                                   parser + comparación antes/después
arnes/tests/test_emu_wbi_76_contador_mmio.py                       14 tests (parser, parche, traza.py)
arnes/reports/emu-wbi-100/tema-76-contador-mmio.md                 este informe
a6000-qemu/tools/traza.py                                          subcomando `mmio` (delega en el parser)
```

`159` **no** entra en `orden.txt`: es una sonda opt-in, como `151/155/156/157`. Se aplica a mano y se revierte con
`patch -p1 -R`; `montar.sh` no la verá (y por eso tampoco puede romper la pila de los demás).
