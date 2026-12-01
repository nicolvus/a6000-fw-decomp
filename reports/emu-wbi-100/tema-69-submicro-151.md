# Tema 69 — El sub-micro reiniciado (`experimental/151`) revisado: ¿entra en la pila?

| | |
|---|---|
| Caso | EMU-WBI-100 / CAM-418 · emulador G22 bajo QEMU + estático, **sin cámara y sin compilar QEMU** |
| Fecha | 01-12-2026 |
| Objeto | `scripts/emu/maquina/experimental/151-submicro-reinicio.patch` (sha256 `a1b8e6d9d807aa9ee8907a6f5fe706e3a657f73144039125f6ccd223dd3c2458`), `tests/test_emu_wbi_51_submicro_reinicio.py`, informes 01 y 51 |
| Estado | **VERIFICADO ESTÁTICO: aplica limpio y sin fuzz sobre la pila completa de `orden.txt`** (§2). **DECISIÓN: SÍ a la pila**, con cuatro cambios compañeros obligatorios (§6) |
| Test | `pytest arnes/tests/test_emu_wbi_51_submicro_reinicio.py -q` → **4 passed, 2 skipped** (los dos que leen volcados de cámara se omiten por el gancho de CI; el de la pila **no verifica nada** sin `A6000_COMPLETO`) |
| Árbol de prueba | `/tmp/v69/fresh` = copia de `a6000-qemu/` (que es 28455f9 + los 24 de `orden.txt`, §2.1); toda la verificación es en `/tmp`, el repo no se toca |
| Escribo | sólo este fichero. `orden.txt`, `tablero.md`, `TRASPASO.md`, `docs/PENDIENTES.md` y los tests quedan **intactos** |
| Cámara | **no se ha tocado**; sin QEMU, sin commits |

Etiquetas: **MEDIDO** (ejecutado aquí o en una captura real, con ruta) · **VERIFICADO EN BYTES**
(offset/fichero/hash) · **INFERIDO** (deducido del código, se dice de dónde) · **HIPÓTESIS**.

---

## 0. Decisión, en corto

**Sí: el 151 debe pasar a la pila, como última línea de `orden.txt`, y con su fichero movido a
`scripts/emu/maquina/`.** Razón en una frase: es la única forma honesta de que la 4.20 reproduzca la
cadena de CAM-418 —hoy sólo sale forzando `thermal-codes=0`, una palanca de A/B del arnés y no un
estado de la cámara— y no añade ni latencia, ni temporizadores, ni variables de entorno. Además, el
`152` ya está escrito **encima** de él (§2.9): dejarlo fuera obliga a rehacer esa sonda.

Pero **no vale integrarlo solo**: sin los cuatro cambios de §6 (mover el fichero, reapuntar su test,
endurecer el test de aplicación, y re-correr `audita_wbi --veredicto` con `--emulador`) el resultado es
una pila que revienta en `montar.sh` o un criterio 3 que se mueve sin que nadie lo mire.

---

## 1. Qué hace el parche (revisión, no resumen del informe 51)

**VERIFICADO EN BYTES** sobre el parche: **5 hunks, +75 / −0 líneas**, un solo fichero
(`qemu/hw/arm/sony_a6000.c`), ni `getenv`, ni `DEFINE_PROP`, ni `object_class_property`, y las únicas
escrituras sobre la trama son `out[0x3a]`, `out[0x3b]` y `out[0x3e]` (comprobado con expresión regular
sobre las líneas `+`). **Ojo:** el informe 51 §2 dice «3 hunks»; son **5** (detalle, pero el informe 51
también es documentación de referencia).

| hunk | ancla en el árbol con la pila | qué añade |
|---|---|---|
| 1 | `struct A6KMachineState` (~247) | `int64_t smc_medida`, `bool smc_medida_visto` |
| 2 | antes de `a6k_submicro_slot_a` (~1124) | prototipos `a6k_smc_sonda` / `a6k_smc_arranque` |
| 3 | dentro de `a6k_submicro_slot_a`, **tras** el bloque del reloj y **antes** de `a6k_submicro_crc` | la llamada `a6k_smc_arranque(s, out)` |
| 4 | entre funciones, antes del comentario de `a6k_ld3_boot` (~2702) | `A6K_SMC_MEDIDA_MS 500` + las dos funciones |
| 5 | en `a6k_wbi_boot`, dentro de `if (!s->ddr_keep)`, junto al barrido de anillos | arma/desarma el ciclo |

Cuatro cosas que la revisión confirma, en bytes:

1. **El armado comparte el criterio que ya modela el corte de suministro**: `!s->ddr_keep` es el mismo
   `if` en el que el 134 barre los anillos por `RMEM#0` (línea 3415 del árbol con la pila). Con
   `RMEM#27` (DDR retenida) no hace nada. **VERIFICADO EN BYTES** (hunk 5 y su contexto).
2. **Escribe después del modelo térmico**: los `if (s->submicro_box_temp >= 0)` / `batt_temp` del 13
   quedan *antes* de la llamada, así que durante la ventana el 151 manda. Consecuencia real: en esos
   500 ms la propiedad `thermal-codes` (`13-termicos`, en la pila) queda **inerte**, y también su
   valor centinela `-1` («replay de la trama sellada»). **VERIFICADO EN BYTES** (orden de sentencias en
   `a6k_submicro_slot_a`).
3. **La única puerta de escape que queda es del 139, no del 151**: `a6k_trama_poke` (`A6K_TRAMA_POKE`)
   corre **después**, sobre la misma trama y con CRC recalculado, así que
   `A6K_TRAMA_POKE='0x3a=0x7d,0x3b=0x02,0x3e=0x67'` devuelve la trama sellada (caja 637) incluso dentro
   de la ventana. Sirve como A/B sin tocar el parche. **VERIFICADO EN BYTES** (en el árbol con el parche:
   `a6k_smc_arranque` en 1156 dentro del `else`, `a6k_submicro_crc` en 1157, y el poke en 1160, después
   del bloque y con su propio CRC).
4. **Sin coste de tiempo**: la función sólo lee `qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL)` y escribe tres
   bytes; no crea `QEMUTimer`, no duerme, no espera E/S. **INFERIDO** del cuerpo del hunk 4.

### 1.1 Las variables `A6K_SUBMICRO_*` que existen (y por qué el 151 no depende de ninguna)

| variable | dónde | qué hace | relación con el 151 |
|---|---|---|---|
| `A6K_SUBMICRO_ACK` | `11-submicro-vivo` (**en la pila**) | acuse del reloj/modo en el intercambio siguiente en vez de en el mismo (`=same` restaura lo viejo) | ninguna en el código: cambia *cuándo* se acusa, no *qué* bytes lleva la trama. La ventana se ancla en el primer slot A, no en el acuse |
| `A6K_SUBMICRO_TICK_MS` | `experimental/156-micro-cadencia` (**fuera de la pila**) | cadencia del pulso del micro (defecto 50 ms) | cambia cuántas tramas caen dentro de los 500 ms (~15 con 33 ms medidos), no la duración de la ventana. El 156 **aplica encima del 151 sin conflicto** (hunks 1786/1806, offset −1, §2.9) |

**No hay ninguna otra**: `grep -rn A6K_SUBMICRO` sobre `a6000-qemu/` devuelve sólo `A6K_SUBMICRO_ACK`
(4 sitios, todos del 11); `A6K_SUBMICRO_TICK_MS` vive únicamente en el parche experimental del 156, no en
el árbol. El 151 no introduce variable, ni propiedad de máquina, ni opción: su estado se deriva
del arranque. Es lo que su propio test exige (`"getenv" not in texto`), y se cumple.

---

## 2. Verificación estática sobre la pila completa (lo que pedía el encargo)

Método, todo en `/tmp` y **sin compilar** (prohibido en este encargo):

```sh
cp -a a6000-qemu /tmp/v69/arbol                       # 174 MB, copia de trabajo
cp -a /tmp/v69/arbol /tmp/v69/base                    # (1) reconstruir 28455f9 deshaciendo la pila al revés
cd /tmp/v69/base && for n in $(grep -v '^#' maquina/orden.txt | grep -v '^$' | tac); do
    patch -p1 -R --fuzz=0 -s -N -i maquina/$n; done
# (2) reaplicar la pila EN ORDEN DE orden.txt sobre esa base
cd /tmp/v69/fresh && for n in $(grep -v '^#' maquina/orden.txt | grep -v '^$'); do
    patch -p1 --fuzz=0 -s -N -i maquina/$n; done
# (3) el parche, en seco y de verdad
patch -p1 --dry-run --fuzz=0 -i maquina/experimental/151-submicro-reinicio.patch
```

| # | paso | resultado | etiqueta |
|---|---|---|---|
| 2.1 | deshacer los 24 en orden inverso | 24/24 sin fallo; `tools/traza.py` desaparece; queda un árbol base de 5 714 líneas en `sony_a6000.c` (sha256 `3127bcd4…607553`) | **MEDIDO** |
| 2.2 | reaplicar los 24 **en el orden de `orden.txt`**, `--fuzz=0`, `-N` | 24/24 sin fallo, sin `.rej`, y el fichero sale **byte a byte igual** al de partida: `6c45081c…f1cf8c` | **VERIFICADO EN BYTES** |
| 2.3 | ¿la copia del repo es realmente 28455f9+pila? | no hay `references/external/a6k-emulator` en este repo para comparar contra el commit fijado, pero el árbol de otro agente, `$HOME/.cache/a6000-emu/t561/a6000-qemu`, da **el mismo sha256** `6c45081c…` en ese fichero | **MEDIDO** (corroboración cruzada) |
| 2.4 | `patch -p1 --dry-run --fuzz=0` del 151 sobre la pila | **rc 0**, `checking file qemu/hw/arm/sony_a6000.c`, **sin offset ni fuzz**; `git apply -p1 --check` también **rc 0** | **MEDIDO** |
| 2.5 | aplicación real | rc 0, sin `.rej`, fichero 5 714 → 5 789 líneas (+75), sha256 `337d304f…7cd0f0`; reverso en seco rc 0; segunda pasada con `-N`: rc 1 `Reversed (or previously applied) … 5 out of 5 hunks ignored` — que es exactamente el camino que `montar.sh` trata como «ya aplicado» | **MEDIDO** |
| 2.6 | posición en la pila | «151 tras 142» y «151 al final» producen el **mismo** sha256 `337d304f…`: a partir del 142 la posición es indiferente, porque 146 y 16 no tocan `qemu/` | **VERIFICADO EN BYTES** |
| 2.7 | ¿aplica suelto sobre 28455f9? | **no**: hunk 1 sí (offset −73) y **4 de 5 fallan**. El 151 depende de la pila (contextos de 11/12/13/134 y `ddr_keep`) | **MEDIDO** |
| 2.8 | compilabilidad (estático, sin compilar) | `qemu/timer.h`, `qemu/error-report.h` y `qemu/osdep.h` ya están incluidos; `qemu_clock_get_ns`, `QEMU_CLOCK_VIRTUAL` e `info_report` se usan 20+ veces en ese fichero; prototipo antes del uso; `a6k_smc_sonda` se usa (nada de `-Wunused-function`); balance de llaves y paréntesis 0 antes y después | **VERIFICADO EN BYTES** / **INFERIDO** en lo que sólo compila |
| 2.9 | convivencia con el resto de `experimental/` | ver §2.9, y ojo: **el 151 es requisito del 152**, no al revés | **MEDIDO** |

**Límites de esta verificación, dichos claro**: no se ha compilado (prohibido), así que el paso 2.8 es
análisis de dependencias, no una compilación; y no se ha podido comparar la base reconstruida con el
`28455f9` de referencia porque `references/external/a6k-emulator` **no existe en este repo** — lo que sí
está demostrado es que la copia de `a6000-qemu/` es *algo* que se deshace y se rehace con los 24 en orden
sin un solo fallo, y que coincide con el árbol de otro agente.

### 2.9 Con los otros parches de `experimental/` (dry-run, mismo árbol, con y sin 151)

**MEDIDO**: `patch -p1 --dry-run --fuzz=0 -N` de cada parche experimental, sobre el árbol con la pila y
sobre el mismo árbol con el 151 aplicado encima.

| parche de `experimental/` | sobre la pila | sobre la pila + 151 | lectura |
|---|---|---|---|
| `138-seguimiento-upm` | rc 1, **5 hunks fallan** | rc 1, 5 | ya estaba roto por otra cosa: el 151 no lo empeora |
| `145-irq-ldec-pendiente` | rc 0 (offsets 112/121) | rc 0 | independiente |
| `149-sonda-orden-liro` | rc 0 (offset 75) | rc 0 | independiente |
| **`152-avcam-despacho-sonda`** | **rc 1, 3 de 3 fallan** | **rc 0, limpio** | **depende del 151**: sus líneas de contexto son `smc_medida` / `smc_medida_visto`, que sólo existen con el 151 puesto |
| `155-sonda-entry-resume` | rc 0 | rc 0 | independiente |
| `156-micro-cadencia` | rc 0 | rc 0 (offset −1) | independiente |
| `157-sonda-orden-temporal` | rc 1, 4 fallan | rc 1, 4 (idéntico) | ya estaba roto por su contexto de GIC: no lo causa el 151 |

Consecuencia que no esperaba y que pesa en la decisión: **el 151 no es una pieza neutra que se pueda
dejar fuera**; es la base sobre la que ya se escribió la sonda del tema 52. Si el 151 no entra, el 152
tiene que rehacerse.

---

## 3. Qué gana (medido en el tema 51, no re-medido aquí)

1. **La cadena de CAM-418 con la trama sellada**: 4.20 → `LC start.` → `add_off_factor: 0x13` (+159,0 ms)
   → `ACT_ALL` → `APP_ON` → `by check: 0x1` → `0x1d` → `SUS_ERROR`. **MEDIDO** (§3 del tema 51, `t51/r420f`).
   Sin el 151, la 4.20 sólo la reproduce con `thermal-codes=0` (`r420e`), que es forzar la premisa.
2. **Quita una infidelidad concreta**: hoy el emulador sirve la trama de la WBI —con la caja a `637`— **desde
   el primer intercambio**, cuando la WBI la selló una cámara que se estaba apagando. Eso envenena
   cualquier medida de los primeros 500 ms (térmicos, `upm`), no sólo CAM-418.
3. **Coste de integración nulo en el modelo**: 3 bytes, sin `getenv`/propiedad/temporizador, determinista
   (mismo arranque ⇒ misma trama). No añade ni una rama al camino caliente más allá de una comparación de
   `int64` y tres stores.
4. **Es la base sobre la que ya se escribió la sonda del tema 52** (§2.9): el `152-avcam-despacho-sonda`
   **sólo aplica con el 151 puesto**; dejarlo fuera obliga a rehacer el 152. Es un argumento de orden, no
   de fidelidad, pero es real.

---

## 4. Qué cuesta en un arranque normal

| qué | magnitud | etiqueta |
|---|---|---|
| bytes afectados | `slot A +0x3a/+0x3b` (caja) y `+0x3e` (InfoLithium) a 0, **sólo** durante la ventana | VERIFICADO EN BYTES |
| duración | 500 ms de **reloj de invitado**, que no se para con la carga del anfitrión (no es tiempo real) | INFERIDO |
| tramas afectadas | ~15, con la cadencia medida de ~33 ms por ciclo | INFERIDO (cadencia del tema 51 §2) |
| log | 2 líneas `info_report` por arranque con `RMEM#0` y enlace vivo (`trama sin medida hasta +500 ms`, `primera medida disponible`) | VERIFICADO EN BYTES |
| tiempo de arranque | **0 ms**: no duerme ni espera | INFERIDO del cuerpo |
| efecto aguas abajo esperado | `upm` ve caja 0 ⇒ nivel 5 ⇒ añade `0x13` ⇒ el invitado se apaga **en frío** a los ~6,2 s de reloj de invitado (`SUS_ERROR` medido a 6 211 ms) | MEDIDO (tema 51, `r420f`) |
| qué pasa con la máquina | `a6k_power_off` hace `qemu_system_suspend_request()`: **QEMU sigue vivo**, el monitor/QMP también, `volcar`/`pmemsave` funcionan; lo que se para es la CPU del invitado | VERIFICADO EN BYTES (línea 2343) |
| arranque de escalera/instalador | **sin efecto**: no hay `av-cam`, no hay intercambio slot A (`a6k_submicro_slot_a` tiene un único llamante, el manejador del enlace que escribe el invitado) | INFERIDO (llamador único) |

Es decir: el «coste» no es tiempo ni memoria, es que **en un arranque de WBI con `av-cam` el invitado se
apaga donde la cámara se apaga**. Para el criterio 1 eso es la fidelidad buscada; para cualquier otra
medida que asumiera el invitado vivo más de 6,2 s, es un techo nuevo.

---

## 5. Qué riesgo rompe (con dueño y cómo se comprueba)

| # | riesgo | evidencia | qué hacer |
|---|---|---|---|
| R1 | **`montar.sh` revienta si la línea no es un nombre simple.** Con `experimental/151-…` la marca es `.aplicado-experimental/151-…` y el `touch` falla → `set -e` mata el montaje *después* de aplicar el parche | `montar.sh` líneas de `marca="…$nombre…"`; el bucle sólo recorre `maquina/*.patch` | **mover** el fichero a `maquina/` y poner el nombre pelado |
| R2 | **`test_orden_cubre_la_pila` (tema 25) y `test_orden_nombra_cada_parche_una_vez` (tema 28) exigen `sorted(orden.txt) == sorted(maquina/*.patch)`**; una ruta con `/` rompe la igualdad y `(MAQUINA/n).is_file()` falla | los dos tests, leídos | lo mismo: mover, no rutear |
| R3 | **El test del tema 51 se queda sin fichero** (`PARCHE = …/experimental/151-…`) y su test de aplicación no comprueba nada: acepta `rc in (0, 1)` y se sale si no hay `A6000_COMPLETO` (hoy: se sale) | §2 del propio test; ejecutado aquí → 4 passed, 2 skipped | reapuntar la ruta **y** endurecerlo (§6.3) |
| R4 | **`test_emu_wbi_10_relojes.py::test_diferencial_reloj` (opt-in) queda en falso negativo**: exige `"add_off_factor: 0x13" not in bt` y `"SUS_ERROR" not in bt` en dos corridas del emulador con NAND sellada y `RMEM#0`. Con el 151 la cadena *debe* salir | leído (líneas 294-295) | cambiar el criterio a «la cadena es la misma con los dos relojes», no «no hay cadena» |
| R5 | **`test_emu_wbi_19_estrictez.py::test_emulador_no_reproduce_la_traza`** afirma «hoy el emulador no escribe `add_off_factor`» sobre un volcado guardado del emulador: si se regenera el volcado, el aserto caduca | leído (línea 132) | decidir si el volcado guardado se regenera o se anota |
| R6 | **El criterio 3 (`audita_wbi --veredicto`, hoy `0 de 20` casillas sin explicar) puede moverse**: el anillo del emulador gana `0x13/0x1d/SUS_ERROR` y el `.data` de `upm` gana el spool `g_off_factor` — la casilla 4.20 debería acercarse y la 4.11 alejarse | INFERIDO del mecanismo del veredicto (compara registro, klog, firmas de DDR, `.data/.bss` de módulos) | **no verificable aquí** (faltan firmware y NAND): re-correr `audita_wbi --veredicto --emulador CARPETA` en el mismo cambio y comparar las 20 casillas; si alguna pasa a `DIF` sin explicación, retirar la línea y dejar el 151 en `experimental/` |
| R7 | **T51-1**: con el 151 la 4.11 del emulador también escribe la cadena (porque el emulador despierta el LC y la cámara no). No lo causa el 151, lo **destapa** | tema 51 §5 | anotarlo en la fila `T51-1`; el 151 no se retira por esto |
| R8 | **La condición de armado es la vista del cargador (`!ddr_keep`), no literalmente «el micro perdió el suministro» (`s->pmic_cold`, tipo 28)**. Coinciden en todos los casos de las capturas, pero difieren en la esquina «apagado tibio con `sus_error != 0`»: DDR caída, micro con suministro ⇒ el 151 borraría una medida buena | `a6k_power_off` (`dram_retained` por `sus_error`; `pmic_cold` por el bit tibio) | dejar como límite conocido; si se quiere fino, la condición sería el estado del apagado anterior, no `ddr_keep` |
| R9 | **La trama queda internamente incoherente en la ventana**: `+0x3e = 0` pero las copias del bloque de frente (`+0x4e`, `+0x5a = 0x67` en el volcado de la cámara) siguen con el valor viejo; el bloque `0x40..0x5f` es opaco (tema 01 §3) | bytes de `part00..07` de la 4.11 ya tabulados en el tema 01 §3 | comprobar con REA si algún consumidor lee `+0x4e/+0x5a`; si lo hay, hay que decidir si se limpian también (HIPÓTESIS: no los lee nadie, porque la cadena sale con el 151) |
| R10 | El *overlay* de la app (`qemu-overlay/hw/arm/sony_a6000.c`, 3 465 líneas) **no** recibe los parches del arnés; ya divergía con los 24 | `diff -q` da distintos | preexistente, no lo empeora el 151; sólo no sorprenderse con el `diff -r` de `AGENTS.md` |
| R11 | **Interacción con la corrección pendiente del L2X0** (`T56-1`, hoy `158-l2x0-ventana-cache-ram.patch`): baja `entry_resume` de 89,7 a ≤20 ms y con ello mueve la fase del LC respecto de `ACT_ALL`. La ventana del 151 se ancla en el primer slot A, así que **no** depende de esa latencia; lo que se mueve es el margen (el `0x13` salió a +159 ms con 500 ms de ventana) | INFERIDO del mecanismo; no medido con el 158 puesto | re-medir el `0x13` (posición y que sea una sola vez) en la primera corrida con el 158 dentro |

---

## 6. La propuesta: línea exacta y cambios compañeros

### 6.1 Mover el fichero (obligatorio, R1/R2)

```
arnes/scripts/emu/maquina/experimental/151-submicro-reinicio.patch
  → arnes/scripts/emu/maquina/151-submicro-reinicio.patch         (mismo contenido, mismo sha256)
```

### 6.2 Línea de `orden.txt`, exacta

Va **al final**, después de la última línea actual (`16-backup-modelo.patch`). No hace falta comentario
nuevo: el criterio de orden de la cabecera ya cubre «quien toca `qemu/` va detrás de su contexto».

```
151-submicro-reinicio.patch
```

(Alternativa equivalente, si el integrador prefiere agruparlo con la máquina: justo **después de
`142-termica-instante.patch`**. Las dos posiciones dan el mismo fichero, sha256 `337d304f…7cd0f0`,
**VERIFICADO EN BYTES**; elijo el final porque deja intacta la numeración histórica y no obliga a
revisar el comentario de orden.)

### 6.3 Test: reapuntar y endurecer (obligatorio, R3)

Cambio mínimo de ruta en `tests/test_emu_wbi_51_submicro_reinicio.py`:

```python
PARCHE = RAIZ / "scripts/emu/maquina/151-submicro-reinicio.patch"
```

Y el test de aplicación, que hoy no verifica nada, debería exigir que **aplique de verdad** (y admitir
sólo el estado «ya aplicado» por la vía del reverso, como hace `montar.sh`):

```python
def test_el_parche_aplica_sobre_la_pila() -> None:
    arbol = os.environ.get("A6000_COMPLETO")
    if not arbol:
        pytest.skip("define A6000_COMPLETO con el árbol montado para comprobar la pila")
    fichero = Path(arbol) / "a6000-qemu/qemu/hw/arm/sony_a6000.c"
    if not fichero.is_file():
        pytest.skip(f"no hay árbol en {arbol}")
    cwd = Path(arbol) / "a6000-qemu"
    seco = subprocess.run(["patch", "-p1", "--dry-run", "--fuzz=0", "-i", str(PARCHE)],
                          cwd=cwd, capture_output=True, text=True)
    if seco.returncode != 0:            # ya aplicado: sólo vale si el reverso aplica limpio
        rev = subprocess.run(["patch", "-p1", "-R", "--dry-run", "--fuzz=0", "-i", str(PARCHE)],
                             cwd=cwd, capture_output=True, text=True)
        assert rev.returncode == 0, seco.stdout + seco.stderr
    else:
        assert "fuzz" not in seco.stdout.lower() and "offset" not in seco.stdout.lower()
```

### 6.4 Antes de dar el criterio 3 por bueno (obligatorio, R6)

En el repo principal, con firmware y NAND: `python3 arnes/scripts/wbi/audita_wbi.py --veredicto
--emulador <CARPETA>` (y `--captura-emulador <NAND> --json <CARPETA>` si hace falta regenerar la
contraparte). Comparar las 20 casillas contra las de hoy; sólo entonces cerrar la integración.

### 6.5 Para conservar el A/B viejo sin tocar el parche

`A6K_TRAMA_POKE='0x3a=0x7d,0x3b=0x02,0x3e=0x67'` (139, ya en la pila) devuelve la trama sellada
incluso dentro de la ventana (§1.3). Es el «151 apagado» sin recompilar y sin propiedades nuevas.

---

## 7. Qué queda sin demostrar (no lo presento como hecho)

1. **No compilado**: el paso 2.8 es análisis de dependencias y de balance, no una compilación (prohibido
   en este encargo). El 151 ya se compiló y midió en el tema 51 (`ninja -j2`, `r420f`), pero eso fue
   sobre `ag51`, no sobre la pila de hoy.
2. **No medido aquí**: nada que exija arrancar la WBI real — el efecto de 6,2 s, el `0x13` a +159 ms y la
   ventana de 500 ms vienen del tema 51 (MEDIDO allí). Aquí no se ha arrancado QEMU ni hay firmware/NAND.
3. **El valor 0 sigue siendo INFERENCIA** en un punto: la cámara no tiene volcado de RAM de ese instante;
   lo que está verificado en bytes es que el sellado (637) no puede dar nivel 5 y que el nivel 5 exige
   `t ≤ 401`. La fila `T50-1` (volcado en vivo de `upm.ko:.data+0x346/+0x390`) sigue abierta.
4. **La ventana de 500 ms es una cota, no una lectura** (`T51-2`): el ciclo real de medida del micro no
   está medido. Lo que sí es firme es el margen: el `0x13` del emulador llega a +159 ms y la cámara a
   +36 ms; la ventana cubre ×3 el peor de los dos.
5. **El criterio 3 con el 151 dentro no se ha podido re-correr** (R6): falta firmware y NAND en este
   entorno. Es la comprobación que debe cerrar el integrador.
6. **La coherencia interna de la trama durante la ventana** (`+0x4e/+0x5a`, R9) no está resuelta: no sé
   si algún consumidor lee esas copias; hoy la cadena sale, así que por lo menos el camino que importa no
   las usa.

## 8. Ficheros

| Fichero | Qué |
|---|---|
| `reports/emu-wbi-100/tema-69-submicro-151.md` | este informe |
| `/tmp/v69/fresh` | árbol con la pila + 151 aplicado, `sony_a6000.c` sha256 `337d304f…7cd0f0` (evidencia de §2; se puede borrar) |
| `/tmp/v69/pre151.c` | el mismo fichero antes del 151, sha256 `6c45081c…f1cf8c` (para repetir el dry-run) |
