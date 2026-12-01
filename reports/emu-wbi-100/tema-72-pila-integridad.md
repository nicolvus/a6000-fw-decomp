# Tema 72 — Integridad de la pila de parches (los 24 de `orden.txt`)

| | |
|---|---|
| Caso | EMU-WBI-100 · pila de `scripts/emu/maquina/` sobre **a6k-emulator 28455f9** |
| Fecha | 01-12-2026 |
| Estado | **CERRADO**: 24/24 aplican en orden, sin fuzz y sin `.rej`, y el árbol resultante es **byte a byte** el de `main` de `a6000-qemu`. Dos defectos reales encontrados (§4): un `*.orig` de 226 KB versionado en `main` y un test de integración **inerte** en este repo |
| Alcance | estático: `patch`/`git apply` en `/tmp`, sin compilar QEMU, sin arrancarlo, sin tocar la cámara |
| Base | `git archive 28455f9 a6000-qemu` del repo `/home/nicolas/a6000-emulador` (VERIFICADO) |
| Entregable | este informe. No se ha editado `orden.txt`, `tablero.md`, `TRASPASO.md`, `docs/PENDIENTES.md`, ni ningún parche |

Referencias: [`tema-25-integracion.md`](tema-25-integracion.md) (orden y criterio originales, 18 parches),
[`tema-56-temporizacion.md`](tema-56-temporizacion.md) §5 (el diff que será el **158**),
[`TRASPASO.md`](../../../TRASPASO.md).

## 0. Veredicto

**La pila es íntegra**: los 24 nombres de `orden.txt` existen, están todos, aplican **en ese orden** sobre
28455f9 con `--fuzz=0` (cero hunks con fuzz, cero `.rej`) y el árbol que dejan es **idéntico en bytes** al
de `a6000-qemu` en `main` (0 líneas de diferencia, 22 ficheros, 192 hunks). Además:

- la pila es **invertible**: deshacerla en orden inverso sobre `main` devuelve exactamente el árbol de
  28455f9 (0 diferencias de contenido);
- **cada parche, en su etapa, reproduce byte a byte el commit que lleva su nombre** (24/24): los `.patch`
  no han derivado respecto de lo que hay en `main`;
- `git apply` y `patch` dan el mismo resultado final (difieren solo en el `*.orig`, §4.1).

Y dos cosas que sí están mal y no son cosméticas: `a6000-qemu/qemu/hw/arm/sony_a6000.c.orig` (226 KB,
pre-imagen del parche **139**) está **versionado en `main`**, y
`arnes/tests/test_emu_wbi_25_integracion.py` **no comprueba nada en este repo** (se salta la prueba que
importa, §5). Ninguna de las dos rompe el montaje; las dos engañan a quien lea el árbol.

## 1. Árbol base: por qué no hace falta «deshacer» los commits

MEDIDO. En este repo `a6000-qemu/` no tiene `.git` propio: es un directorio del repo `a6000-emulador`, y
`28455f9` está en su historia. Por eso el árbol base sale directo del commit fijado, sin revertir nada:

```
$ git -C /home/nicolas/a6000-emulador archive 28455f9 a6000-qemu | tar -x -C /tmp/t25/base
$ du -sh /tmp/t25/base → 176M
$ sha256sum base/a6000-qemu/qemu/hw/arm/sony_a6000.c
3127bcd40b8c5c2b202b95120000cbd54556f1b226902eab7be4d5b955607553   (3415 líneas)
```

Y **la vía «git revert» da lo mismo**, así que la elección no cambia el resultado (comprobado, no supuesto):

```
$ cp -a <main/a6000-qemu> rev/  &&  patch -p1 -R -N --fuzz=0  (los 24, en orden inverso)
$ diff -r rev/a6000-qemu base/a6000-qemu
Sólo en rev/a6000-qemu/qemu/hw/arm: sony_a6000.c.orig      ← el único rastro, ver §4.1
```

No hay `references/external/a6k-emulator` en esta máquina (`arnes/references/` no existe), así que la
reconstrucción desde `.orig` que planteaba el encargo no aplica: el commit fijado **es** la fuente.

## 2. Tabla parche → aplica → offset (MEDIDO, 01-12-2026)

Método, por parche y en el orden de `orden.txt`, sobre el árbol **acumulado**:
`git apply -p1 --check` + `patch -p1 --dry-run -N --fuzz=0` (leyendo el offset de cada hunk) +
`patch -p1 -N -s --fuzz=0` (la invocación exacta de `montar.sh`). «offsets» = hunks que **no** cayeron en
la línea que declara el `@@`, con el rango de desplazamiento; `n/m` = hunks con offset / hunks del fichero.

| # | parche | fich. | hunks | offsets por fichero | `git apply --check` | `--dry-run` | real | solo sobre 28455f9 |
|---|---|---|---|---|---|---|---|---|
| 1 | `01-loader3-escalera-wbi.patch` | 14 | 47 | 0 en los 14 ficheros | ok | 0 | 0 | sí |
| 2 | `12-bateria-ib.patch` | 2 | 12 | 0 en los 2 | ok | 0 | 0 | sí |
| 3 | `17-loader3-fiel.patch` | 1 | 8 | sony_a6000.c 8/8, 1..31 | ok | 0 | 0 | **no** |
| 4 | `15-upm-boot-factor.patch` | 1 | 2 | sony_a6000.c 2/2, 385..388 | ok | 0 | 0 | sí |
| 5 | `116-pmic.patch` | 2 | 11 | sony_a6000.c 8/9, 1..450; cxd4115_timer.c 0/2 | ok | 0 | 0 | **no** |
| 6 | `121-anillo-boottime-etapa.patch` | 1 | 3 | sony_a6000.c 3/3, 501..508 | ok | 0 | 0 | **no** |
| 7 | `122-gic-ldec-en-vuelo.patch` | 1 | 2 | cxd90014_ldec.c 0/2 | ok | 0 | 0 | sí |
| 8 | `119-estrictez.patch` | 5 | 21 | sony_a6000.c 5/15, 92..92; resto 0 | ok | 0 | 0 | **no** |
| 9 | `126-bloque-f2a.patch` | 2 | 10 | sony_a6000.c 5/5, 3..671; regfile 0/5 | ok | 0 | 0 | **no** |
| 10 | `130-termica-traza.patch` | 1 | 6 | sony_a6000.c 5/6, **−199..−7** | ok | 0 | 0 | **no** |
| 11 | `118-darwin-sio-real.patch` | 1 | 7 | sony_a6000.c 7/7, 72..538 | ok | 0 | 0 | **no** |
| 12 | `117-cec-standby.patch` | 2 | 11 | sony_a6000.c 4/4, 107..**1419**; cec.c 0/7 | ok | 0 | 0 | sí |
| 13 | `13-termicos.patch` | 1 | 5 | sony_a6000.c 5/5, 58..538 | ok | 0 | 0 | **no** |
| 14 | `11-submicro-vivo.patch` | 1 | 6 | sony_a6000.c 6/6, 80..311 | ok | 0 | 0 | sí |
| 15 | `111-nand-devinfo-camara.patch` | 1 | 1 | sony_a6000.c 1/1, 1412 | ok | 0 | 0 | sí |
| 16 | `113-contexto-cpu.patch` | 1 | 1 | arm_l2x0.c 0/1 | ok | 0 | 0 | sí |
| 17 | `114-nand-fiel.patch` | 1 | 10 | cxd90014_nand.c 0/10 | ok | 0 | 0 | sí |
| 18 | `127-nand-huecos.patch` | 1 | 6 | cxd90014_nand.c 0/6 | ok | 0 | 0 | **no** |
| 19 | `115-escalera-compresor.patch` | 1 | 3 | cxd90014_sa.c 0/3 | ok | 0 | 0 | **no** |
| 20 | `134-anillo-boottime-cargador.patch` | 1 | 5 | sony_a6000.c 5/5, 61..61 | ok | 0 | 0 | **no** |
| 21 | `139-trama-sonda.patch` | 1 | 2 | sony_a6000.c 2/2, 61..61 | ok | 0 | 0 | **no** |
| 22 | `142-termica-instante.patch` | 1 | 2 | sony_a6000.c 0/2 | ok | 0 | 0 | **no** |
| 23 | `146-a6kcopy-fresco.patch` | 1 | 2 | mkinitramfs.py 0/2 | ok | 0 | 0 | sí |
| 24 | `16-backup-modelo.patch` | 2 | 9 | a6kcopy.c 0/7; loader.sh 0/2 | ok | 0 | 0 | **no** |

Totales: **24/24 con `git apply --check` ok, `--dry-run` rc=0, aplicación real rc=0, 0 hunks con fuzz,
0 `.rej`**; 22 ficheros distintos, 192 hunks, 3 564 líneas `+` y 75 `−`.

### 2.1 Los offsets grandes no son un defecto, pero son la parte frágil

`patch` informa `Hunk #N succeeded at L (offset M)`: el contexto encajó **exacto** (`--fuzz=0`) pero `M`
líneas más allá de la que dice el `@@`. Valores de 385, 671, 1419 o **negativos** (−199) significan que el
`.patch` se generó contra un `sony_a6000.c` de otra longitud (3 415 líneas en 28455f9 → 5 714 al final;
+2 299). El riesgo teórico de un offset grande es que el contexto encaje en un sitio *parecido* y el hunk
se ancle donde no toca. **Eso está descartado aquí** por la comprobación de §3.3: si un hunk se hubiera
anclado mal, la etapa no sería idéntica a su commit.

## 3. Comprobaciones cruzadas

### 3.1 Fin de pila == `main` (VERIFICADO EN BYTES)

```
$ diff -r /tmp/t25/pila/a6000-qemu /tmp/t25/esp/a6000-qemu      # esp = git archive main a6000-qemu
(0 líneas, rc=0)                                               # incluye el *.orig, que está en los dos
```

Ojo a la letra pequeña: la igualdad vale **incluido** `qemu/hw/arm/sony_a6000.c.orig`, porque `patch` lo
crea al aplicar el `17` en el árbol de trabajo y está versionado en `main` (§4.1). Con `git apply` en vez
de `patch` el resultado es el mismo salvo ese fichero (MEDIDO: 24/24 `git apply` sin error y `diff -r`
reporta solo el `.orig` que sobra en `main`). Es decir: **la pila y la historia de `main` cuentan la misma
historia**, y lo que se compila en `main` es lo que produce `orden.txt`.

### 3.2 Invertibilidad

Ver §1: `patch -R` de los 24 en orden inverso sobre `main` → árbol de 28455f9, 0 `.rej`, 1 `.orig` (el de
§4.1). Sin esta prueba, un `.patch` que aplicase «por casualidad» en el sitio equivocado seguiría pasando
§3.1 solo si el error fuese exactamente cancelado por otro; descartado.

### 3.3 Etapa por etapa == su commit (VERIFICADO EN BYTES, 24/24)

Para cada `i`: se aplica el parche `i` y se compara **cada fichero que toca** con
`git show <commit_i>:a6000-qemu/<fichero>`. Resultado: **24/24 etapas idénticas**, sin una sola excepción.

```
 1. 01-loader3-escalera-wbi.patch      7c80f7a  14 ficheros  idéntico=sí
 …
24. 16-backup-modelo.patch             9af4bcd   2 ficheros  idéntico=sí
RESUMEN: todas las etapas byte-idénticas a su commit
```

Esto responde a la pregunta que el encargo no hacía pero importa: **¿el `.patch` del directorio es el
mismo cambio que el commit de `a6000-qemu`?** Sí, fichero a fichero y byte a byte. (Una comparación
hunk-a-hunk de los textos da 22/24, y los 2 restantes —`12` y `118`— solo difieren en cómo se **segmentan**
los hunks, no en el contenido: por eso la prueba válida es la de ficheros, arriba.)

### 3.4 Dependencias de orden (MEDIDO)

Cada parche se probó **solo** sobre 28455f9 desnudo (`patch --dry-run --fuzz=0`):

- aplican solos (10): `01`, `12`, `15`, `122`, `117`, `11`, `111`, `113`, `114`, `146`;
- **necesitan la pila** (14): `17`, `116`, `121`, `119`, `126`, `130`, `118`, `13`, `127`, `115`, `134`,
  `139`, `142`, `16`.

Coincide con lo que ya decía el tema 25 para `119`/`126`/`127` y añade la lista completa. Consecuencia
práctica: el orden de `orden.txt` **no es estético**, y mover un parche de sitio se nota (rompe los
contextos de quien va detrás, no la aplicación de quien va delante).

### 3.5 Estáticas del árbol final (MEDIDO, sin compilar)

- `struct A6KMachineState`: **142 miembros, 142 nombres distintos, 0 duplicados** (91 en 28455f9). Dos
  parches que declarasen el mismo campo romperían la compilación; no ocurre.
- `qemu/hw/arm/sony_a6000.c` incluye `hw/arm/a6k_traza.h` y el fichero existe (890 B; lo crea `119`).
- `tools/traza.py` (16 701 B) existe, empieza por `#!/usr/bin/env python3`, **compila como Python** y queda
  en modo `644` en el árbol parcheado (`patch` no conserva el bit de ejecución: lo pone `montar.sh`, y
  `git ls-tree main` lo guarda como `100644`, coherente).
- `estricto`/`trazas` siguen condicionados (`if (s->estricto) {`, `if (s->trazas) {`) y existe
  `A6K_ESTRICTO_NO`: las dos instrumentaciones siguen siendo opt-in.

## 4. Defectos encontrados

### 4.1 `*.orig` sucio y versionado en `main` (defecto real)

MEDIDO. `17-loader3-fiel.patch` es el primero que aplica **con offset** (1..31) y `patch` —que por omisión
hace `--backup-if-mismatch`— deja `qemu/hw/arm/sony_a6000.c.orig`. Cada parche posterior que también aplica
con offset lo **sobrescribe**, así que al final queda la pre-imagen del **último** que lo hizo:

```
$ cmp <árbol tras el parche 20 (134)> main/a6000-qemu/qemu/hw/arm/sony_a6000.c.orig   → idéntico
   ⇒ main/a6000-qemu/qemu/hw/arm/sony_a6000.c.orig = pre-imagen del parche 139 (5 537 líneas, 226 KB)
$ git log --oneline --all -- a6000-qemu/qemu/hw/arm/sony_a6000.c.orig
   14 commits de parche (17 → 139) lo tocan: está versionado en main
```

No rompe nada (meson no compila `.orig`) pero es basura de 226 KB en el árbol, ensucia `git status` y
confunde: parece código vivo. **Solución comprobada** (MEDIDO, GNU patch 2.8): añadir
`--no-backup-if-mismatch` a las dos invocaciones de `patch` de `montar.sh` y del test, y borrar el fichero
de `a6000-qemu`. Con esa opción: `find . -name '*.orig' | wc -l → 0` y `diff -r` contra `main` solo reporta
el `.orig` que sobra en `main`. Añadir también `*.orig` al `.gitignore` de `a6000-qemu`.

### 4.2 `qemu-overlay/hw/arm/sony_a6000.c` va por libre (HIPÓTESIS con evidencia)

MEDIDO: de los 24, **solo `12-bateria-ib` toca `qemu-overlay/`**; esa copia tiene 3 465 líneas y 143 811 B
frente a las 5 714 / 235 806 B de `qemu/hw/arm/sony_a6000.c`. No tiene `a6k_wbi_boot`, `A6KLogWin`,
`a6k_traza`, `a6k_ld3_`, `pmic_r_req`, `darwin-upd` ni `A6K_BOOTTIME_LOG` (0 apariciones); solo `pack-npfw50`
(3), que es lo que insertó el `12`. Y `setup-qemu.sh` hace `cp -R qemu-overlay/. qemu/`: **si alguien lo
vuelve a ejecutar sobre un árbol parcheado, sustituye la máquina de 5 714 líneas por la de 3 465** y
deshace la pila en silencio (luego `git apply patches/qemu-v10.1.0-sony-a6000.patch` fallaría).
INFERIDO: el overlay solo se usa al crear `qemu/` desde cero; ningún paso de `montar.sh` lo vuelve a
copiar. Riesgo operativo, no de la pila. Recomendación: o se sincroniza el overlay en cada parche que toque
`sony_a6000.c`, o se documenta que el overlay queda congelado en 28455f9.

### 4.3 Riesgos menores

- `orden.txt` exige que **todo** `*.patch` del directorio esté listado; un parche nuevo en
  `experimental/` no se recoge (el glob es `maquina/*.patch`), pero uno olvidado en `maquina/` **aborta el
  montaje** (bien).
- Las marcas `.aplicado-<nombre>.<sha256-12>` son **por contenido**, no por posición: insertar una línea en
  medio de `orden.txt` no reaplica nada de lo ya hecho (§6).

## 5. ¿Sigue siendo válido `arnes/tests/test_emu_wbi_25_integracion.py`?

**Las aserciones sí; la prueba que importa no se ejecuta en este repo.** Medido, tal cual está:

```
$ python -m pytest arnes/tests/test_emu_wbi_25_integracion.py -q
..s.                                                                     [100%]
3 passed, 1 skipped in 0.03s
```

El `s` es justamente `test_la_pila_aplica_entera_sobre_28455f9`: se salta porque `REF =
arnes/references/external/a6k-emulator` **no existe** aquí (TRASPASO ya avisa de que en este repo no hay
copia de referencia). O sea: el repo del arnés **no está comprobando su propia pila**; el «24 parches
aplican» del traspaso (criterio 3) lo sostiene la verificación manual de §2/§3, no el test.

Con la referencia bien apuntada, el test **sí pasa entero**: adapté una copia en `/tmp` (solo `ROOT`, `REF`
y el chequeo de `HEAD`, que aquí está en `264857d` y no en `28455f9`) → **4 passed in 3.83s**. Es decir,
`MARCAS`, ficheros nuevos, modo de `traza.py`, condicionales de `estricto`/`trazas` y las dos pruebas de
`montar.sh` siguen siendo ciertas para los 24 parches de hoy.

### 5.1 Arreglo mínimo para que el test sirva aquí

```python
ROOT = Path(__file__).resolve().parents[1]        # arnes/
REPO = ROOT.parent                                # raíz del repo del arnés
REF = ROOT / "references/external/a6k-emulator"

def _ref() -> Path:
    """Repo git que tiene el 28455f9: el clon de referencia si está; si no, este mismo
    (aquí `a6000-qemu/` es la raíz del árbol de a6k-emulator, igual que en el clon)."""
    return REF if (REF / ".git").exists() else REPO
```

y cambiar el `pytest.skip` por `git rev-parse --verify --quiet 28455f9^{commit}` (el `archive 28455f9
a6000-qemu` ya funciona tal cual: MEDIDO, devuelve el árbol que usé en §1). Con eso el test pasa de
`3 passed, 1 skipped` a `4 passed` en este repo.

### 5.2 Huecos de cobertura (MEDIDO, sobre el árbol base y el final)

Contrasté cada marca de `MARCAS` contra 28455f9 y contra el árbol final:

- **1 marca vacua**: `"0xc0000c00"` (la que el test atribuye a `111-nand-devinfo-camara`) **ya está en
  28455f9**. Si el `111` desapareciera, el test seguiría verde. Marca que sí distingue:
  `0x00001000` o `0x000186a0` (las palabras de geometría que cambia).
- **5 parches sin marca propia**: `122-gic-ldec-en-vuelo`, `130-termica-traza`, `139-trama-sonda`,
  `142-termica-instante` y, parcialmente, `146-a6kcopy-fresco` (comparte `bkchk` con `16`). Ninguna marca
  del test aparece en sus líneas `+`.
- **ficheros sin marca**: `qemu/hw/misc/cxd90014_ldec.c` (`01`, `122`), `qemu/hw/usb/cxd90014_usbhdc.c`,
  `qemu/target/arm/{cpu.h,helper.c}` (`01`), `qemu/hw/misc/cxd90014_cec.c` (`117`),
  `provision/mkinitramfs.py` (`146`), `qemu-overlay/hw/arm/sony_a6000.c` (`12`). Un `.patch` que dejase de
  tocar uno de ellos no se notaría.

### 5.3 Aserciones que le faltan (propuestas, no aplicadas)

1. `assert sorted(p.name for p in arbol.rglob("*.orig")) == []` — hoy fallaría a propósito hasta arreglar
   §4.1 (`--no-backup-if-mismatch`).
2. Que el resultado de la pila sea **igual a `main`**: `git archive main a6000-qemu` y `diff -r` (es la
   prueba que he usado en §3.1 y la única que ata la pila a lo que se compila; 3 líneas de código).
3. Marcas nuevas por parche (§5.2), p. ej. `122` → `A6K_LDEC_EN_VUELO`/el comentario del GIC, `142` →
   `termica-instante`, `139` → el nombre de su sonda, `130` → `a6k_traza("termica`.
4. `assert "no está en orden.txt" in montar` ya existe; añadir `--no-backup-if-mismatch` a la comprobación
   de `montar.sh` cuando se arregle §4.1.

## 6. Cómo insertar el parche **158** en `orden.txt` sin romper contextos

El 158 previsto (T56-1, [`tema-56-temporizacion.md`](tema-56-temporizacion.md) §5) es el arreglo de la
ventana de mantenimiento de caché del PL310: `qemu/hw/misc/arm_l2x0.c`, `l2x0_priv_init` + el campo
`MemoryRegion ventana` junto a `MemoryRegion iomem` (línea 38). Datos medidos que deciden su sitio:

- `arm_l2x0.c` lo toca **un solo parche** de la pila: `113-contexto-cpu` (su hunk cae en 157-205,
  `l2x0_priv_reset`/comentario del AUX_CTRL); el `158` cae en 210 (`l2x0_priv_init`) y en el struct (38).
  **No se solapan.**
- `119`, `15`, `16`… no tocan ese fichero; nada detrás depende de él.

**Receta (6 pasos):**

1. Parte de un árbol con la pila aplicada (`cp -a` de `completo` o `git archive main a6000-qemu`) y aplica
   el diff §5 **a mano**, incluida la declaración `MemoryRegion ventana;` (el diff del informe la omite).
2. Genera el `.patch` con el formato que usa la pila —`--- a/qemu/...` / `+++ b/qemu/...`— desde una copia
   **sin** el cambio, p. ej. `diff -ruN a/qemu/hw/misc/arm_l2x0.c b/qemu/hw/misc/arm_l2x0.c` con las
   etiquetas `a/` `b/` (los existentes mezclan `diff -ruN`, `diff --color -ruN` y cabecera sin `diff`;
   `patch` y `git apply` aceptan las tres, y hasta una línea de prosa antes del primer `---`, como en `17`).
3. Guárdalo como `arnes/scripts/emu/maquina/158-l2x0-ventana-mantenimiento.patch` (nombre = número + tema).
4. **En `orden.txt`, inmediatamente detrás de `113-contexto-cpu.patch`** (posición 17). Dos motivos: es el
   único otro parche de ese fichero, y así el que lea el fichero ve juntos los dos cambios del PL310. Si se
   prefiere no tocar el medio de la lista, **añadirlo al final también funciona** (ningún parche posterior
   toca `arm_l2x0.c`); lo que **no** se puede es dejarlo sin listar: `montar.sh` aborta con «no está en
   orden.txt».
5. Comprueba la terna, sobre un árbol recién extraído de 28455f9 con los 16 parches anteriores aplicados:
   `git apply -p1 --check`, `patch -p1 --dry-run -N --fuzz=0`, `patch -p1 -N -s --fuzz=0`. Si el hunk de `113`
   (uno solo) cambia de offset, es señal de que el 158 se generó contra otro árbol: regenéralo.
6. Extiende `MARCAS` en `arnes/tests/test_emu_wbi_25_integracion.py` con una marca del 158 (p. ej.
   `"l2x0.ventana"` en `qemu/hw/misc/arm_l2x0.c`) y corre el test: tiene que seguir en verde y detectar la
   ausencia del parche si lo quitas de `orden.txt`.

**Reglas si algún día el parche nuevo toca `sony_a6000.c`** (el 158 no lo hace):

- Los puntos calientes son el `struct A6KMachineState` y la cola de `a6k_instance_init`/`a6k_class_init`.
  `12`, `17`, `15`, `116`, `121` insertan ahí al principio; `119`, `126`, `130`, `118`, `117`, `13`, `11`,
  `111`, `134`, `139`, `142` los rodean después. Un parche nuevo va **detrás del último que toque su misma
  ancla** o hay que reanclar los siguientes (lo que hizo el tema 25 con `13`, `118` y `119`).
- Si el parche nuevo aplica **con offset**, deja `*.orig` (§4.1): usa `--no-backup-if-mismatch` o borra el
  fichero antes de commitear.
- No lo pongas en `maquina/experimental/` «para probar» y luego lo muevas sin correr el test: el glob de
  `montar.sh` es `maquina/*.patch` y el test compara `orden.txt` con el directorio al completo.

## 7. Límites

- **No se ha compilado ni arrancado QEMU** (prohibido en este encargo): todo lo de arriba es estático. Que
  el árbol final sea idéntico a `main` implica que compila igual que `main`, no que compile.
- No hay copia de `references/external/a6k-emulator` en esta máquina: el test de integración se ejecutó con
  una copia adaptada en `/tmp` (§5) y el `28455f9` se tomó del repo del arnés.
- La afirmación «el overlay está congelado» (§4.2) es INFERIDA de que `montar.sh` no lo copia; no he
  ejecutado `setup-qemu.sh` (crea y modifica `qemu/`).
- Los offset de §2 son los de `patch` 2.8 sobre un árbol `-p1` en `/tmp`; `git apply` no los reporta (no
  los necesita) y por eso la columna se midió con `patch`.

## 8. Enlaces

- Pila y orden: [`orden.txt`](../../scripts/emu/maquina/orden.txt) ·
  montaje: [`montar.sh`](../../scripts/emu/montar.sh) ·
  test: [`test_emu_wbi_25_integracion.py`](../../tests/test_emu_wbi_25_integracion.py)
- Informes: [`tema-25-integracion.md`](tema-25-integracion.md) (orden original, 18 parches) ·
  [`tema-56-temporizacion.md`](tema-56-temporizacion.md) (§5, diff del 158) ·
  [`TRASPASO.md`](../../../TRASPASO.md) (criterio 3 y siguiente paso)
