# Tema 73 — el arnés de pruebas antes de la corrida de cierre (criterio 4)

Estado del arnés de `arnes/tests/` (58 ficheros de test + `conftest.py` al empezar; **63 + `conftest.py` a las
13:00** porque otros agentes añadieron tests en paralelo, §2.1), de la prueba de humo
`test_emu_wbi_46_pila_humo.py` y de la resolución de rutas, medido sin arrancar QEMU y sin compilar nada.

- **Fecha de la medida:** 2026-12-01, 12:20–13:00 (UTC−3).
- **Árbol:** `/home/nicolas/a6000-emulador`, HEAD `264857d`, **sucio** por trabajo de otros agentes en paralelo
  (`arnes/scripts/wbi/audita_wbi.py` modificado; sin seguimiento: `maquina/158-l2x0-ventana-cache-ram.patch`,
  `scripts/wbi/guarda_sello.py`, `scripts/wbi/tabla_criterio1.py`, `analysis/emu-wbi-100/tema-63/`,
  `reports/emu-wbi-100/tema-69-submicro-151.md`, `reports/.../tema-72-pila-integridad.md`).
- **Intérprete:** `Python 3.14.8`, `pytest 9.2.0` (`/home/nicolas/.venvs/a6000/bin`).
- Todo lo que sigue es **MEDIDO** salvo lo que lleve otra etiqueta.

## 0. Lo que hay que hacer, en orden (resumen para el orquestador)

1. **`158-l2x0-ventana-cache-ram.patch` está en `maquina/` y no en `orden.txt`** → `montar.sh` **aborta**
   («no está en orden.txt») y `tests/test_emu_wbi_25_integracion.py::test_orden_cubre_la_pila` está **en rojo**.
   MEDIDO. Es el único bloqueante del arnés que no depende de disco ausente. Añadirlo al final de `orden.txt`
   deja el humo y la integración en verde (medido en copia: 8 pasan, 2 se omiten).
2. **La prueba de humo está lista:** sus 5 comprobaciones estáticas pasan y el bloque opt-in se omite limpio
   (con y sin `A6000_EMU_HUMO=1`, mientras no haya QEMU). No la toco.
3. **La resolución de ROOT no está rota**: la convención que usan tests (`parents[1]`) y scripts (`parents[2]`)
   apunta a `arnes/` en este repo y a la raíz del repo principal en el otro, que es lo correcto en los dos.
   Lo que falta es **lo que cuelga de esa raíz** (`analysis/`, `references/`, `build/`, `scripts/gui`,
   `firmware/`, `linux-kernel.tar.gz`), más cuatro dependencias de Python. Ver §4 y §5.
4. **Ojo con `CI`**: el `conftest.py` convierte en omisión los fallos de 29 de los 58 ficheros si `CI` está
   definida y falta el firmware. En este contenedor `CI=true` por omisión: la suite «verde» de 22 fallos es
   en realidad 160-169 fallos. Correr siempre con `env -u CI` (§6).

## 1. Cómo se mide esto

```sh
export PATH=/home/nicolas/.venvs/a6000/bin:$PATH
cd arnes

# lo que hace cualquiera sin querer, con CI=true heredada
CI=true   pytest tests -q --continue-on-collection-errors -p no:cacheprovider      # A
# la verdad
env -u CI pytest tests -q --continue-on-collection-errors -p no:cacheprovider      # B
# solo el humo
env -u CI                pytest tests/test_emu_wbi_46_pila_humo.py -q -rs           # D
env -u CI A6000_EMU_HUMO=1 pytest tests/test_emu_wbi_46_pila_humo.py -q -rs        # D2
```

`--continue-on-collection-errors` es necesario: sin él, un módulo que no importa (falta `capstone`,
`elftools`, `PIL`, `e25_27`) **interrumpe** la corrida entera (`Interrupted: 4 errors during collection`).

Para separar «falta el dato» de «el test está mal» usé dos copias congeladas del árbol (`cp -a` de
`tests/ scripts/ analysis/ reports/`), sin tocar el repo:

| Copia | Qué tiene | Para qué |
|---|---|---|
| `/tmp/arnes-real` | el arnés tal cual | medida R |
| `/tmp/arnes-max` | + enlaces a **todo** lo que existe en disco en `/home/nicolas/Documentos/a6000/sony-a6000-electronic-shutter` y `…/a6000-main` (`analysis/{camera-dumps,camera-extract,rea-independent,session18,gui}`, `references`, `firmware`, `linux-kernel.tar.gz`, `scripts/gui`, `reports/evidence`) | medida T (techo) |

## 2. Recuento (MEDIDO)

| # | Escenario | Pasan | Fallan | Omitidos | Errores | Colección |
|---|---|---|---|---|---|---|
| A | árbol vivo, **`CI=true`** (lo que sale por omisión) | 145 | **22** | 335 | 10 | 506 tests, 4 módulos sin coleccionar |
| B | árbol vivo, **sin `CI`** | 145 | **160** | 185 | 22 | ídem |
| R | copia congelada sin datos, sin `CI` | 152 | 169 | 186 | 22 | — |
| T | copia congelada con **todo** lo que hay en disco, sin `CI` | **204** | **139** | 166 | 20 | — |
| D | humo (`tests/test_emu_wbi_46_pila_humo.py`) | 5 | 0 | 1 | 0 | 6 |
| D2 | humo con `A6000_EMU_HUMO=1` y sin QEMU | 5 | 0 | 1 | 0 | 6 |

- A ≠ B en **138 tests**: eso es exactamente lo que `conftest.py` esconde con `CI` (§6).
- B no es estable al dígito: entre 12:30 y 12:52 dio 160/145 y 169/154 porque otros agentes editaron
  `audita_wbi.py` y porque un test lee `~/.cache/a6000-emu/*` de otros agentes (§3.3). R/T son copias
  congeladas y sí son reproducibles.
- **De los 186 omitidos**, 23 son opt-in de QEMU/NAND (`A6000_EMU_*`, `A6000_EMU_HUMO`, «no está el árbol de
  QEMU en $A6000_COMPLETO», «lanza QEMU»): esos son los que la corrida de cierre puede recuperar.
- **4 módulos no llegan a coleccionar** (los mismos en A, B, R y T):

| Fichero | Motivo (MEDIDO) |
|---|---|
| `test_emu_completa_sd.py` | `No module named 'PIL'` |
| `test_emu_wbi_09_diff_ram.py` | `No module named 'e25_27'` (no existe en ningún árbol) |
| `test_emu_wbi_41_cronologia.py` | `No module named 'elftools'` |
| `test_wbi_parche.py` | `No module named 'e25_27'` |

## 3. Los 160 fallos, por causa

### 3.1 Familias (MEDIDO sobre B, 139 de 160 con ruta/módulo identificable)

| Fallos | Qué falta |
|---|---|
| 42 | `analysis/camera-dumps/…` (4.11 bis, 4.19 reflash, 4.20 instalación, 4.12 lista, reanudación 4.09, updater, `nand-20261020/dev_nflasha2.bin`…) — **no están en ningún árbol de este equipo** |
| 18 | `scripts/gui/…` completo (el arnés solo copió `scripts/emu` y `scripts/wbi`) |
| 17 | módulo `live` (del arnés de UI, `scripts/gui/harness`) |
| 11 | `analysis/camera-extract/{usr/kmod,usr/lib,rootfs/kmod}` (`upm.ko`, `liro.ko`, `libObj.so`…) |
| 6 | `analysis/wbi-bis-20261128` — no existe en ningún árbol |
| 5 | `elftools` (dependencia) |
| 5 | `analysis/emu-wbi-100/…` generados por corridas de QEMU (`tema-21/…/bt.bin`, `tema-31/bt.bin`) |
| 5 | módulo `emu_config` (arnés de UI) |
| 4 | `analysis/rea-independent/input/av-cam.bin` (está en el repo principal) |
| 3 | `linux-kernel.tar.gz` (está en el repo principal) |
| 3 | `analysis/session18/…/mach-cxd90014` (está en el repo principal) |
| 2 | `capstone`, 1 `numpy`, 1 `e25_27`, 1 `scripts` (ver §4/§5) |
| 1 c/u | `references/external/a6k-emulator`, `references/external/bionz-x-research`, `reports/evidence/…`, `analysis/gui/g22`, `build/wbi_propio/…`, `docs/gui/img/g75` |

El resto (18 `AssertionError`, 3 `CalledProcessError`) son **consecuencia** del mismo hueco: los tests
calculan sobre un conjunto vacío (`assert set()`, `assert 0 == 1`) porque no encuentran capturas.

### 3.2 Tres fallos que no son «falta el dato» y sí hay que arreglar

| Test | Qué pasa (MEDIDO) | Arreglo |
|---|---|---|
| `test_emu_wbi_25_integracion.py::test_orden_cubre_la_pila` | `faltan: ['158-l2x0-ventana-cache-ram.patch']` — el parche está en `maquina/` y no en `orden.txt` | añadir la línea al final de `orden.txt` (fichero del orquestador) |
| `test_emu_wbi_01_submicro_vivo.py::test_el_parche_es_solo_el_fichero_de_la_maquina_y_lleva_lo_decodificado` | espera `{'hw/arm/sony_a6000.c'}` y el parche `11-submicro-vivo.patch` trae `a/qemu/hw/arm/sony_a6000.c`: **el prefijo `qemu/` que exige `montar.sh`** (`patch -p1 -d $MAQ/a6000-qemu`) | cambiar el esperado a `{"qemu/hw/arm/sony_a6000.c"}` |
| `test_emu_wbi_32_lc_start.py::test_parche_en_orden_y_aplica` | `132-lc-start.patch` **no existe en ningún árbol** (`find /home/nicolas`) | decidir: recuperarlo del historial o retirar el test |

### 3.3 Un test no determinista (MEDIDO, 3 corridas)

`test_emu_wbi_01_submicro_vivo.py::test_bloque_de_frente_de_fabrica_es_el_que_habia` pasa de omitido a
pasado entre corridas porque `tramas_fabrica()` busca `~/.cache/a6000-emu/*/a6000-qemu/data/submicro_frames.bin`,
es decir **lee el directorio de trabajo de otros agentes**. Es el único test inestable en 3 corridas
seguidas (511 nodos junit comparados); el resto de la variación de B viene de las ediciones concurrentes
de §0.

## 4. La resolución de ROOT: no está rota; lo que falta está debajo

**La convención que hay en el repo es correcta y vale para los dos layouts** (VERIFICADO leyendo los 59
ficheros y probando las dos raíces):

| Quién | Cómo calcula la raíz | En `arnes/` da | En el repo principal da |
|---|---|---|---|
| `tests/*.py` | `Path(__file__).resolve().parents[1]` | `arnes/` | raíz del repo |
| `scripts/{emu,wbi}/*.py` | `Path(__file__).resolve().parents[2]` | `arnes/` | raíz del repo |

Por eso `montar.sh` (`REPO="$(dirname $0)/../.."`), `completa.py`, `audita_wbi.py`, `diff_ram.py`,
`wbi_parche.py`… **no hay que tocarlos**: en este repo resuelven a `arnes/`, que es donde están `scripts/`,
`analysis/` y `reports/`. El desajuste no está en el cálculo sino en el contenido de `arnes/`.

### 4.1 Único fallo de import por `sys.path` (1 test) y por qué NO lo «arreglo»

`tests/test_emu_wbi_21_anillo_boottime.py:190` hace `from scripts.wbi.verifica_captura import WBIMEM`.
Pytest inserta solo `arnes/tests` en `sys.path` (medido con una sonda: `sys.path[0] == .../arnes/tests`),
así que `import scripts` falla. La solución barata sería un `arnes/conftest.py` con
`sys.path.insert(0, str(Path(__file__).resolve().parent))`.

**Medido: ese cambio no arregla ningún test.** Con la raíz del arnés en `sys.path`
(`PYTHONPATH=$PWD pytest …`) el mismo test sigue en rojo, ahora por el segundo hueco:
`scripts/wbi/snapram.py:9: ModuleNotFoundError: No module named 'fwtool'` (el arnés no trae
`references/fwtool`). Recuento idéntico: 158/125/181/25 antes y después. Por eso no toco `arnes/conftest.py`
(y porque el fichero sería compartido). Orden correcto si se quiere cerrar: primero `references/`, después el
`conftest.py`.

### 4.2 Un script con rutas relativas al CWD (bug de ROOT real)

`arnes/analysis/emu-wbi-100/tema-53/extrae_hitos.py` (líneas 46-59) abre
`"analysis/camera-dumps/20261128-reanudacion-normal/bt-0.bin"` **relativo al directorio de trabajo**, no a
`__file__`. Es el que hace fallar `test_emu_wbi_53_ventana_411.py::test_la_evidencia_se_regenera`
(`FileNotFoundError: 'analysis/camera-dumps/…'`, rc=1) y arrastra otros 22 fallos del mismo fichero.
Arreglo de dos líneas (no aplicado: el fichero no es mío):

```python
ROOT = Path(__file__).resolve().parents[3]        # arnes/
...
(ROOT / "analysis/camera-dumps/20261128-reanudacion-normal/bt-0.bin", ...)
```

### 4.3 Panel de datos para la corrida de cierre (no aplicado; enlaces, no copias)

Si se quiere correr la suite completa desde este repo, hay que hacer visible bajo `arnes/` lo que vive en
los otros dos árboles. Enlaces (barato, reversible, no ensucia git si se ignoran):

```sh
A=/home/nicolas/a6000-emulador/arnes
M=/home/nicolas/Documentos/a6000/sony-a6000-electronic-shutter   # fuentes de verdad RE
B=/home/nicolas/Documentos/a6000/a6000-main                       # otro checkout: arnés de UI
ln -sfn $M/firmware            $A/firmware
ln -sfn $M/linux-kernel.tar.gz $A/linux-kernel.tar.gz
ln -sfn $M/references          $A/references
for d in camera-dumps camera-extract rea-independent session18; do ln -sfn $M/analysis/$d $A/analysis/$d; done
ln -sfn $B/analysis/gui        $A/analysis/gui
ln -sfn $B/scripts/gui         $A/scripts/gui
ln -sfn $B/reports/evidence    $A/reports/evidence
```

Efecto medido (copia congelada, mismo árbol, mismo `PYTHONPATH` relativo): **152 → 204 pasan** y
**169 → 139 fallan** (tabla §2, R vs T). Lo que queda en rojo después de esto es lo que **no existe en
ningún árbol** (§5) más las aserciones que dependen de volcados concretos de la cámara.

## 5. Piezas que no existen en ningún árbol de este equipo (VERIFICADO con `find`)

| Pieza | La necesitan | Consecuencia |
|---|---|---|
| `scripts/gui/harness/` (`live`, `emu_config`, `sd_emu`, `run`, `gpu_jobs`, `estado_camara`, `camara_web`, `autoprueba`, `shim/sonyshim.c`) | 44 fallos de `test_gui_harness.py` y compañía | solo está en `/home/nicolas/Documentos/a6000/a6000-main/scripts/gui/harness` |
| `scripts/gui/build_package_wbi_propio.py` | criterio 2 del traspaso (`--sellada-pc`) y 6 fallos | **no está en ningún árbol**: si se va a generar el 4.21, hay que recuperarlo del historial primero |
| `scripts/e25_27/` (`fatimg`, `tpzl`) | `audita_wbi.py`, `test_wbi_parche.py`, `test_emu_wbi_09_diff_ram.py` | no está; `wbi_parche.py` no colecciona |
| `scripts/emu/maquina/132-lc-start.patch` | `test_emu_wbi_32_lc_start.py` | no está; el test está en rojo por diseño |
| `references/external/a6k-emulator` | `montar.sh` (fijado en `28455f9`) y 5 omisiones | sin esto `montar.sh` muere en la primera línea |
| `analysis/wbi-bis-20261128` | 12 fallos | no está |
| `build/wbi_propio/{candidato-bis-411,cfw-419-*,cfw-420-*}` | 15 omisiones/fallos, entre ellos 9 de `firmware_packed.dat` del 4.20 | no está: es lo que produce el criterio 2 |
| `reports/evidence/film-pb-1-ssbi-20261126/wbi-sony-klog.log` | `test_emu_wbi_22_gic.py` | no está en ninguno de los dos repos |
| `analysis/camera-dumps/{411-bis,419-reflash,420-instalacion,412-lista,411-wbi1,wbi1-sellada,reanudacion-normal}` | ~42 fallos | el repo principal tiene 108 volcados pero **no estos** |

Dependencias de Python que faltan en el venv (`capstone`, `pyelftools`, `Pillow`, `numpy`) y **no hay `pip`
en `/home/nicolas/.venvs/a6000`** (`site-packages` = pytest, meson, ninja, pycryptodomex, pyyaml; `pip` no
está instalado). El sistema (`/usr/bin/python3`) sí tiene `capstone`, pero no `elftools`, `PIL` ni `yaml`.

## 6. La trampa de `CI=true` en `conftest.py` (MEDIDO)

`conftest.py` convierte en **omisión** cualquier fallo de un fichero de test que contenga alguna de sus
14 cadenas marcadoras (`"firmware"`, `"av-cam"`, `"extracted"`, `"verify_"`…), siempre que `CI` esté definida
y falte `analysis/rea-independent/input/av-cam.bin`. Es una búsqueda de subcadenas en el texto del fichero,
no un marcador de pytest: **29 de los 58 ficheros** quedan afectados (lista completa medida: 01, 02, 03, 10,
11, 14, 15, 17, 18, 24, 26, 27, 30, 31, 32, 33, 36, 37, 39, 42, 43, 44, 48, 50, 52, 54, 55, `test_gui_harness`,
`test_wbi_escalera`). Un fallo real en el tema 42 porque alguien cambió el modelo se reporta como
«Skipped: requiere firmware no versionado».

- En este contenedor `CI=true` viene heredada: **A (22 fallos) no es la verdad; B (160-169) sí**.
- La prueba de humo **no** lleva marcador: su fallo nunca se enmascara. Bien.
- Recomendación para la corrida de cierre: `env -u CI`.

## 7. La corrida de cierre: qué falta y cómo se lanza

### 7.1 Bloqueantes (todos fuera de mi alcance)

| # | Bloqueante | Estado |
|---|---|---|
| 1 | `158-l2x0-ventana-cache-ram.patch` fuera de `orden.txt` → `montar.sh` aborta y `test_25` en rojo | MEDIDO; arreglo de una línea (fichero del orquestador) |
| 2 | `references/external/a6k-emulator` ausente en `arnes/` → `montar.sh` muere antes (`git -C … rev-parse`) | MEDIDO |
| 3 | `arnes/firmware/extracted/fw321` ausente → `montar.sh` aborta | MEDIDO |
| 4 | QEMU sin compilar en `a6000-qemu/` (no hay `qemu/build/qemu-system-arm`) → el humo **se omite** | MEDIDO |
| 5 | NAND con la 4.20 (`arnes/bt420/e.nand`) y paquetes CFW 4.19/4.20/4.11: no están en disco | según el traspaso |

### 7.2 La prueba de humo, comprobada estáticamente (MEDIDO/VERIFICADO)

- **Bloque estático (sin QEMU): 5 pasan** — `orden.txt` nombra `130/134/139/142` y `122` antes de `134`;
  `134` conserva cursor `+8`/contador `+0x14`, `a6k_log_windows_wipe` y la copia tras las líneas `L:`;
  `139`/`142` siguen apagadas por omisión; ningún parche borra `a6k_trama_poke`; `146` empaqueta `a6kcopy`
  fresco. **No se rompen al registrar `158` en `orden.txt`** (medido en copia: humo + integración → 8 pasan,
  2 omitidos).
- **Bloque opt-in:** se omite limpio con el motivo correcto en los dos casos —`A6000_EMU_HUMO` sin poner
  (`opt-in: A6000_EMU_HUMO=1 (necesita QEMU montado y una NAND con la 4.20)`) y puesto sin QEMU
  (`no hay QEMU montado en /tmp/inexistente/a6000-qemu (scripts/emu/montar.sh)`). No falla por rutas.
- **Sus dependencias existen y encajan** (VERIFICADO leyendo el código, no ejecutando):
  `a6000-qemu/run.sh` existe y honra `A6K_NAND` y `A6K_AUDIO`; `scripts/wbi/diff_boottime.py:346`
  `volcar(salida, sock)` es exactamente lo que importa y llama el test, escribe `bt.bin/bt.txt/klog.bin/klog.txt`
  por `pmemsave` de `0x834C0000`/`0x834E0000` (0x20000 B); `E=QEMU/run.sh` con `cwd` en el árbol de QEMU.
- **La ruta de la NAND** (`$A6000_COMPLETO/arnes/bt420/e.nand`) es la misma convención que usan los temas
  02, 03, 10 y 19; `A6000_HUMO_NAND` la sustituye. `completa.py` **no** genera ese fichero: se crea a mano.

Comando exacto de la corrida (cuando 1–4 estén resueltos):

```sh
export PATH=/home/nicolas/.venvs/a6000/bin:$PATH
cd /home/nicolas/a6000-emulador/arnes
env -u CI A6000_EMU_HUMO=1 \
    A6000_COMPLETO=/home/nicolas/.cache/a6000-emu/completo \
    A6000_HUMO_NAND=/ruta/a/la/wbi-4.20.nand \
    A6000_HUMO_SEGUNDOS=90 \
    python -m pytest tests/test_emu_wbi_46_pila_humo.py -q -rs
```

Exige, o falla: `LD3: Load Image` en el log del modelo; `liro resume complete` y `Restarting tasks` en el
klog; `IM_RES_CMP -> ACT_ALL` y líneas `EV` en el anillo de boottime.

### 7.3 Qué **no** se puede demostrar aquí

Arrancar la WBI real y, por tanto, la corrida de cierre. Sin NAND 4.20, sin paquetes CFW y sin QEMU
compilado, el bloque opt-in solo puede verificarse hasta donde llega el código: rutas, env, sockets,
`pmemsave` y aserciones. El resultado funcional del humo es **HIPÓTESIS** mientras no se arranque.

## 8. Lo que no he tocado (y por qué)

Ningún fichero del repo salvo este informe. La regla de esta sesión es escribir solo el informe (y parches
numerados en `maquina/experimental/`, que no han hecho falta). En particular **no** he aplicado:

- `arnes/conftest.py` → medido: efecto 0 tests (§4.1), y sería un fichero compartido.
- el panel de enlaces → cambia el árbol de trabajo de todos; va en §4.3 listo para copiar.
- `orden.txt`, `test_emu_wbi_01…`, `test_emu_wbi_32…`, `extrae_hitos.py` → los tres arreglos están descritos
  con la línea exacta en §3.2 y §4.2; son de quien integre.

## 9. Límites de este informe

- Los recuentos B y A se movieron ±9 entre corridas por ediciones concurrentes de otros agentes; R y T
  (copias congeladas) son los reproducibles.
- No he ejecutado ningún test que arranque QEMU: `A6000_EMU_*=1` no se ha puesto en ningún momento.
- La atribución «este fallo es solo por falta de dato» está medida (un fallo desaparece al enlazar el dato
  en T), no inferida; pero T mezcla dos checkouts (`sony-a6000-electronic-shutter` y `a6000-main`) y por eso
  es un **techo**, no una configuración recomendada.
- La lista de «no existe en ningún árbol» es a `find` sobre `/home/nicolas` con profundidad 8: un árbol fuera
  de ahí (o un submódulo sin clonar) la invalidaría.
