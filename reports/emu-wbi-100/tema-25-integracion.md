# EMU-WBI-100 tema 25 — Integración de la pila de parches del emulador

Fecha: 01-12-2026 · Estado: **CERRADO CON LÍMITE** (la pila aplica entera y los ficheros que toca compilan; no se ha enlazado QEMU, §6)
Ámbito: `scripts/emu/maquina/*.patch`, `scripts/emu/maquina/orden.txt`, `scripts/emu/montar.sh`,
`tests/test_emu_wbi_25_integracion.py`, y el parche `112` que no era de este árbol.
Base: `references/external/a6k-emulator` en **28455f9** (VERIFICADO con `git rev-parse --short HEAD`).
Referencias del programa: `reports/emu-wbi-100/BRIEF.md`, `correcciones.md`, informes 19 y 20.

## 1. Estado de partida (MEDIDO)

`montar.sh` recorría `maquina/*.patch` con el **globo del shell** (orden alfabético) y aplicaba con
`patch -p1 -N` (fuzz 2 por omisión). Con los 16 parches de la oleada 1:

| defecto | medida |
|---|---|
| `112-bloque-anadido-autorrelativo.patch` no es un parche del árbol de QEMU | `+++ b/scripts/wbi/audita_wbi.py`: `patch` pedía interactivamente el fichero y `git apply --check` fallaba |
| `11-submicro-vivo.patch` sin el prefijo `qemu/` en sus rutas | `--- a/hw/arm/sony_a6000.c`: 6 de 6 hunks «ignored» (`File to patch:`) |
| contextos compartidos en los dos puntos calientes de `qemu/hw/arm/sony_a6000.c` (struct `A6KMachineState` y cola de `a6k_instance_init`/`a6k_class_init`) | con `git apply --check` acumulado fallaban `13`, `116`, `118` y `119` (el 20 ya lo había visto en `119`: 1 de 15 + 1 de 2 hunks) |

Después de la oleada 2 entraron `121-anillo-boottime-etapa.patch`, `126-bloque-f2a.patch` y
`127-nand-huecos.patch`. El 126 se engancha a la traza del 119 (`#define A6K_TRAMPA_PRIO`,
`a6k_estrictez_init`) y el 127 a los campos del 114 en `cxd90014_nand.c`, así que solo aplican **detrás**
de ellos (MEDIDO: sobre 28455f9 desnudo ninguno de los dos aplica).

## 2. Orden final (una sola fuente: `scripts/emu/maquina/orden.txt`)

| # | parche | por qué ahí |
|---|---|---|
| 1 | `01-loader3-escalera-wbi.patch` | máquina base del arnés; todo lo demás parte de ella |
| 2 | `12-bateria-ib.patch` | inserta campo en el struct y valor en `a6k_init`; antes que quien los rodea |
| 3 | `17-loader3-fiel.patch` | idem (Loader3 fiel: campos y arranque) |
| 4 | `15-upm-boot-factor.patch` | idem (sondeo del anillo de boottime) |
| 5 | `116-pmic.patch` | funciones y propiedades PMIC en zonas propias, aún sin tocar |
| 6 | `121-anillo-boottime-etapa.patch` | conserva los anillos de log entre resets; encaja tras el 116 |
| 7 | `119-estrictez.patch` | traza y trampa de MMIO; atraviesa todo el fichero |
| 8 | `126-bloque-f2a.patch` | **depende del 119** (`a6k_traza`, `a6k_estrictez_init`, `A6K_TRAMPA_*`) |
| 9 | `118-darwin-sio-real.patch` | CRC/Upd de Darwin: el otro parche grande del fichero |
| 10 | `117-cec-standby.patch` | CEC y standby |
| 11 | `13-termicos.patch` | struct del micro y override de térmicos en `a6k_submicro_slot_a` |
| 12 | `11-submicro-vivo.patch` | acuse diferido del micro (RTC y slot B) |
| 13-17 | `111`, `113`, `114`, `127`, `115` | NAND, L2X0 y escalera/compresor: ficheros propios; `127` depende de los campos de `114` |
| 18 | `16-backup-modelo.patch` | `provision/a6kcopy.c` y `provision/loader.sh` |

El criterio es el que impone la pila, no la estética: los cuatro primeros son los que insertan en
los dos puntos calientes, y por eso van **antes** de los que los rodean; `126` va detrás de `119`
porque cita sus símbolos. La lista es explícita y `montar.sh` **aborta** si un `*.patch` del
directorio no está en ella (así un parche nuevo no se puede colar sin decidir su sitio).

## 3. Parches tocados (y por qué)

Payload verificado línea a línea contra `HEAD`: en los cuatro, las líneas `+`/`-` son **idénticas**
(script de comparación en §5.3); solo cambian contextos/cabeceras.

| fichero | cambio | motivo |
|---|---|---|
| `11-submicro-vivo.patch` | 3 cabeceras `a/hw/arm/…` → `a/qemu/hw/arm/…` (**ya dentro de `e3723a33`**, no aparece en el diff pendiente) | roto de origen: sin `qemu/` no aplica con `-p1` en `$A6000_COMPLETO/a6000-qemu`; mismo destino que los otros 17 |
| `119-estrictez.patch` | contextos reanclados (116 → 114 líneas de contexto; 21 hunks) | el 20 pedía rehacerlo sobre la pila; sus hunks de `a6k_instance_init` y del WDT chocaban con `116` |
| `118-darwin-sio-real.patch` | contextos reanclados (7 hunks) | campos tras `dw_img` y cola de `a6k_instance_init` ya tocadas por `01/12/13/15/17/116` |
| `13-termicos.patch` | contextos reanclados (5 hunks) | campos tras `submicro_frames` (12/17 insertan ahí) y defaults tras `mode_dial = 3` (118 inserta ahí) |
| `112-bloque-anadido-autorrelativo.patch` | **eliminado** | no es un parche del árbol de QEMU y su cambio ya está en el repositorio (§3.1) |
| `scripts/emu/montar.sh` | lee `orden.txt`, aplica con `--fuzz=0`, aborta si falta un parche en la lista, `chmod +x tools/traza.py` | orden determinista + EMU-19-D |
| `scripts/emu/maquina/orden.txt` | nuevo | fuente única del orden, con el criterio escrito al lado |
| `tests/test_emu_wbi_25_integracion.py` | nuevo | comprueba la pila sobre 28455f9 recién extraído (§5.1) |

### 3.1 `112-bloque-anadido-autorrelativo.patch` — obsoleto, no es de la pila

El parche tocaba `scripts/wbi/audita_wbi.py` de **este** repositorio, no el árbol de a6k-emulator, y su
pre-imagen era anterior a la reescritura del tema 20. Al integrarlo (`git apply`, 2 hunks, limpio) quedó
en el fichero, y está **versionado desde `e3723a33`**:

```
$ git show HEAD:scripts/wbi/audita_wbi.py | grep -n autorrel
439:    autorrel = 0
456:                autorrel += 1
465:        cuenta["autorrelativas"] = autorrel
```

Es decir: `fichero + bias` cuenta las palabras autorrelativas del bloque añadido y no las marca como
diferencia, que es exactamente lo que pedía el tema 12. No se pierde nada; el `.patch` sobraba y se ha
borrado para que el glob de `montar.sh` no lo intente aplicar al árbol de QEMU.

### 3.2 El bloque de 40 B del marco del sub-micro: no hay duplicado entre 11 y 12

MEDIDO (corrección de la premisa del encargo): `11-submicro-vivo.patch` **no escribe** ningún byte del
bloque de frente. Buscado en el parche actual: `grep -n "0x38\|0x3a\|0x3e\|pack_npfw50"` → 0 líneas; sus
hunks son el acuse diferido (RTC y slot B), el campo `rtc_ack_arm` y comentarios. Lo dice también el
informe del tema 1 (`reports/emu-wbi-100/tema-01-submicro.md`: «el valor del bloque de frente ya lo modela
el **tema 12**» y «No toca `a6k_submicro_slot_a` ni el bloque de frente»).

El único dueño de los 40 B es **`12-bateria-ib.patch`** (`a6k_pack_npfw50_blk[40]` + `a6k_submicro_pack_npfw50()`,
tabla copiada del marco real de la cámara, `pack-npfw50=on` por omisión y `=off` para bisecar).
La única intersección real es con **`13-termicos.patch`**, que escribe **4 de esos 40 bytes**
(`out[0x3a]`, `out[0x3b]`, `out[0x3e]`) y está **apagado por omisión** (`thermal-codes` vale `-1` =
replay): con la pila tal cual, manda el 12 y el 13 es un no-op documentado salvo que se pida
`-M sony-a6000,thermal-codes=…`. No se toca ninguno de los dos.

## 4. ¿Cada parche es opcional por omisión?

Revisado parche a parche. **No todos**: los de fidelidad cambian el modelo por omisión a propósito
(es el objetivo del programa), y los que instrumentan o permiten bisecar sí son opcionales.

| parche | por omisión | palanca |
|---|---|---|
| 01, 11, 12, 17, 111, 113, 114, 116, 118, 121, 127, 15, 16 | **cambia el modelo** (más fiel a la cámara) | bisecar con `-M`/entorno; p. ej. 12 `pack-npfw50=off`, 11 `A6K_SUBMICRO_ACK=same` |
| 13-termicos | **no-op** | `-M thermal-codes=BOX[,BATT]` |
| 15-upm-boot-factor | **no-op** (solo el sondeo) | `A6K_BOOTTIME_LOG=1` |
| 117-cec-standby | **no-op** | `-M cec-standby=on` (necesita `hdmi=on`) |
| 119-estrictez | **no-op** (traza nop, ni `MemoryRegion` de trampa) | `-M trazas=FILE`, `estricto=no\|trampa\|aborto` |
| 126-bloque-f2a | **no-op** | se arma desde `a6k_estrictez_init` solo con `estricto=trampa\|aborto` |

`118` deja el CRC del FM3 activo por omisión (descarta tramas corruptas como la cámara) y
`darwin-upd=on` reproduce el stock; `darwin-upd=off` es el escenario E24-04.

## 5. Verificación

### 5.1 Test automático (el que queda en el repositorio)

```
$ .venv/bin/python -m pytest tests/test_emu_wbi_25_integracion.py -q
....                                                                     [100%]
4 passed in 1.58s
```

Extrae `git archive 28455f9 a6000-qemu` (árbol recién clonado), y **por cada parche, en el orden de
`orden.txt`**, exige `git apply -p1 --check`, `patch -p1 --dry-run --fuzz=0` y aplica de verdad con
`patch -p1 -N --fuzz=0`; luego comprueba 0 `.rej`, los ficheros nuevos (`tools/traza.py`,
`qemu/include/hw/arm/a6k_traza.h`), una marca por familia de parche, que `estricto`/`trazas` siguen
condicionados, y que `montar.sh` lee la lista y hace `chmod +x tools/traza.py`. Se omite si falta
`references/external/a6k-emulator` (clon limpio sin submódulo).

### 5.2 Reproducción a mano, parche a parche (MEDIDO, 01-12-2026)

```
$ M=$PWD/scripts/emu/maquina; d=$(mktemp -d)
$ git -C references/external/a6k-emulator archive 28455f9 a6000-qemu | tar -x -C $d
$ cd $d/a6000-qemu && grep -v '^#' $M/orden.txt | grep . | while read n; do
    git apply -p1 --check $M/$n && patch -p1 --dry-run -N -s --fuzz=0 -i $M/$n &&
    patch -p1 -N -s --fuzz=0 -i $M/$n && echo "OK  $n"; done
OK  01-loader3-escalera-wbi.patch
OK  12-bateria-ib.patch
OK  17-loader3-fiel.patch
OK  15-upm-boot-factor.patch
OK  116-pmic.patch
OK  121-anillo-boottime-etapa.patch
OK  119-estrictez.patch
OK  126-bloque-f2a.patch
OK  118-darwin-sio-real.patch
OK  117-cec-standby.patch
OK  13-termicos.patch
OK  11-submicro-vivo.patch
OK  111-nand-devinfo-camara.patch
OK  113-contexto-cpu.patch
OK  114-nand-fiel.patch
OK  127-nand-huecos.patch
OK  115-escalera-compresor.patch
OK  16-backup-modelo.patch
$ find . -name '*.rej' | wc -l
0
```

### 5.3 `montar.sh` sobre un árbol nuevo (`A6000_COMPLETO=…/ag25`)

```
montar: copiando a6k-emulator → …/ag25/a6000-qemu
montar: parche 01-loader3-escalera-wbi.patch
… (los 18, en el orden de orden.txt) …
montar: parche 16-backup-modelo.patch
montar: compilando QEMU (arm-softmmu)
```

Y una segunda pasada del mismo `montar.sh` (idempotencia, con los marcadores `.aplicado-*` ya puestos)
solo aplicó el parche que faltaba:

```
montar: parche 127-nand-huecos.patch
montar: compilando QEMU (arm-softmmu)
```

Los objetos de los ocho ficheros de máquina/periféricos que tocan los parches se compilan (`ninja -j2`,
sin errores): `hw_arm_sony_a6000.c.o`, `hw_timer_cxd4115_timer.c.o`, `hw_misc_cxd90014_regfile.c.o`,
`hw_misc_cxd90014_sysctl.c.o`, `hw_block_cxd90014_nand.c.o`, `hw_misc_cxd90014_sa.c.o`,
`hw_misc_arm_l2x0.c.o` y `hw_misc_cxd90014_cec.c.o`.

El payload de los cuatro parches tocados se comparó con `HEAD` (líneas `+` y `-`):

```
11-submicro-vivo.patch: payload IDÉNTICO; hunks 6→6; líneas de contexto 46→46
13-termicos.patch:      payload IDÉNTICO; hunks 5→5; líneas de contexto 30→30
118-darwin-sio-real.patch: payload IDÉNTICO; hunks 7→7; líneas de contexto 42→42
119-estrictez.patch:    payload IDÉNTICO; hunks 21→21; líneas de contexto 116→114
```

Además, sobre el árbol final: 107 campos en `struct A6KMachineState`, 0 duplicados (dos parches que
declarasen el mismo campo romperían la compilación), y ninguna definición de función duplicada.

## 6. Límites

- **No se ha enlazado QEMU**: el host bajó a ~900 MB libres y el brief prohíbe quedarse con menos de
  2 500 MB; el `ninja -j2` completo se paró por PID. Lo que sí está medido es lo que rompería la
  integración: los ocho `.o` de los ficheros tocados compilan sin errores (§5.3). Criterio de cierre para
  el orquestador: `scripts/emu/montar.sh` entero (enlace + `-M sony-a6000,help`) en un host holgado.
- `121`, `126` y `127` son de otros temas y llegaron sin versionar durante esta integración: si cambian,
  `montar.sh` y el test fallan en voz alta (es lo que se busca). Su sitio en `orden.txt` lo fija la
  dependencia del `126` con el `119` y la del `127` con el `114`.
- Los contextos reanclados atan el orden: `13` solo aplica detrás de `12/17/118`, y `119`/`118` detrás
  de `01/12/15/17/116`. Cambiar el orden exige reanclar otra vez; el test lo detecta al instante.
- El test extrae ~180 MB. `/tmp` de esta máquina es una tmpfs de 7,7 GB compartida y estaba llena
  (100 %), así que el test elige `A6000_TEST_TMP` o `~/.cache/a6000-emu` y apunta `TMPDIR` allí.

## 7. Lo que NO he tocado

`scripts/emu/completa.py`, `scripts/emu/maquina/mknand_synth.py` y `scripts/wbi/audita_wbi.py` los
integran sus temas (aparecen modificados en el árbol de trabajo por ese motivo); aquí solo se ha
verificado que la pila de QEMU no los necesita dentro del árbol del emulador (§3.1).

## 8. Enlaces

- Orden: [`scripts/emu/maquina/orden.txt`](../../scripts/emu/maquina/orden.txt) ·
  montaje: [`scripts/emu/montar.sh`](../../scripts/emu/montar.sh) ·
  test: [`tests/test_emu_wbi_25_integracion.py`](../../tests/test_emu_wbi_25_integracion.py)
- Informes del caso: [`tema-19-estrictez.md`](tema-19-estrictez.md) (§5.1, EMU-19-D),
  [`tema-20-verificacion.md`](tema-20-verificacion.md) (§3, pila y `119`),
  [`tema-12-userland.md`](tema-12-userland.md) (bloque añadido autorrelativo),
  [`tema-01-submicro.md`](tema-01-submicro.md) y [`tema-02-bateria-ib.md`](tema-02-bateria-ib.md) (§3.2).
