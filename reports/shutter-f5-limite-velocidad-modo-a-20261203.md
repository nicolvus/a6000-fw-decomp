# F5 — «Velocidad mín./máx. de obturador en modo A»: **DESCARTE** con el eslabón que falta (03-12-2026)

**Área**: SA-4 · **Rama/worktree**: `cfw/422-integrado` en `work/camara-integrado` · **Base**: `19dceba1`.
**Sin cámara, sin flasheo, sin SWD.** Todo lo de aquí es estático (bytes de `av-cam.bin` 3.21) o emulación de máquina completa.

## 0. Resultado en una línea

La función **no se puede implementar hoy sin inventar**: en la A6000 **no existe el ajuste nativo** que se
quería desbloquear (§1) y **no se ha localizado el punto del firmware donde la AE elige la velocidad**
(§3). Los dos parches que sí son posibles hoy son incompletos por construcción —uno limita el OSD y no la
foto, el otro la foto y no el OSD—, y ninguno sabe si está en modo A. Se entrega el **mapa verificado de
la cadena** (§2, nuevo: supera lo que había en G38/G40), **dos herramientas** (§5), la **sonda dinámica**
que cierra el hueco (§4) y una **regresión** que fija los bytes para que la próxima sesión no vuelva a
empezar de cero.

## 1. Por qué se descarta la vía «desbloquear la fila nativa» (VERIFICADO)

1. **No hay implementación previa en ningún sitio.** `git grep` de `CustomIsoAutoMinShutterSpeed`,
   `ISO_AUTO_MIN_SS`, `MinShutter` y `min_shutter` en **todas** las ramas (`git for-each-ref
   refs/heads refs/remotes`) y en los 12 worktrees de `work/`: las únicas apariciones son los datos de
   la auditoría de la A6300 (`analysis/gui/g14/*`, `analysis/gui/a6300-only-audit.json`) y
   `docs/gui/g14-auditoria-cadena-a6300.md`. Ni un script, ni un parche, ni una prueba.
2. **El ajuste no está en el firmware de la A6000**, comprobado en los bytes del 4.25 (no en documentos):
   * `/usr` completo del 4.25 (`build/cmp/t425`, 4.22 = 4.25 salvo 5 `.so` y los 26 textos): `grep -rl
     "ISO_AUTO_MIN_SS\|IsoAutoMinShutterSpeed"` → **0 ficheros**;
   * `av-cam.bin`: `strings` de `ISO_AUTO_MIN_SS`, `IsoAutoMinShutterSpeed`, `AutoSS` y
     `MinShutterSpeed` → **0** coincidencias;
   * y G13 §3/G14 ya habían establecido que la clase (`CustomIsoAutoMinShutterSpeed`, 464 B) y la vista
     (`view/ISO_AUTO_MIN_SS`, `CmnViewisoAutoMinShutterSpeedDataMgr`) son **exclusivas de la A6300**.
3. **No hay un dato de respaldo que desbloquear**: G40 §6 barrió `backup_flash.bin` (16 102 propiedades)
   y no hay ningún id con valor de velocidad ni `BKID` con `SHUT/TV/SPEED/LIMIT` en `libmprctrl.so` ni
   en `av-cam`.

Conclusión del punto: la única salida es **código en `av-cam`** (el AE), no menú ni valor. Y ahí está el
problema de §3.

## 2. Lo que sí se ha localizado (VERIFICADO en bytes; nuevo respecto a G38/G40)

Direcciones de `av-cam` 3.21 (base de imagen `0x43541000`; en el emulador el userland va con
`+0x40000000`, así que VA `0x43edf684` se lee en PA `0x83edf684`).

| Dirección | Qué es | Cómo se comprobó |
|---|---|---|
| `0x43edf684` | objeto-espejo de la AE (`G`); constructor `0x43804610` | 76 referencias **exactas** (`add rX, pc`) y 264 en ±0x40; el `add r4, pc` del constructor resuelve a `G−2` |
| `0x438029A2` | setter → `G+0x1f8` = **numerador** de la velocidad (1 B desde `payload[8]`) | `str.w r2,[r3,#0x1f8]`; `r2 = ldrb r2,[r0,#8]` |
| `0x43802BE6` | setter → `G+0x29c` = **denominador** de la velocidad | `str.w r2,[r3,#0x29c]` |
| `0x43802CC6` | setter → `G+0x2a0` = numerador del **mínimo** (id `0x4089`, G40 §7) | `str.w r2,[r3,#0x2a0]` |
| `0x4380252C` | setter → `G+0x2e4` = denominador del mínimo = **3** (id `0x4065`, G40 §7) | `movs r2,#3` + `str.w r2,[r3,#0x2e4]` |
| `0x43802FEA` | **único lector** de `G+0x29c` | compara con `G+0x544` y devuelve `0`/`1`: es un **validador**, no un consumidor |
| `0x4383FE10` | **consumidor real: control de exposición** (`thunk` `0x438d07f8`), módulo `CAMERA_MAIN_SYNC` | registra `EC::CapISO Error : ISO %x MinCap %x` (cadena en `0x43cb55dc`) |
| `[r8+0x15e]` | **Tv** que el EC usa para la exposición | `0x4383ff6e: ldrh.w r0,[r8,#0x15e]` (bytes `b8 f8 5e 01`) → `0x4383ff72: bl 0x4382fefc` |
| `[r8+0x164]` / `[r8+0x58]` | Sv (ISO) del EC / ISO mínimo | `0x4383ff2e` y `0x4383ff34` (`cmp r7,r3; bhs`) |
| `0x4382FEFC` | conversor Tv→Sv del EC | rango válido `0x1101…0x117F`; `0x1100` = valor por defecto; `0x1180` = origen; fuera de rango → 0 |
| `0x43BC5FA0` | escalera de **denominadores 1/3 EV**: 60, 80, 100, 130, 150, 200, 250, 300, 400, 500, 600, 800, 1000, 1250, 1600, 2000, 2500, 3200, 4000, 5000 (u32) | volcado directo |
| `0x43BC6068` | escalera **1/2 EV**: 64, 80, 100, 125, 160, 200, 250, 320, 400, 500, 640, 800, 1000, 1250, 1600, 2000, 2500, 3200, 4000, 5000 | volcado directo |
| `0x43BEFA06` | escalera de 1 EV en unidades Tv (6648 = `0x19F8` … 7416 = `0x1CF8` = 1/4000) | volcado directo; confirma `Tv = 4096 + 256·log2(N)` |

**Corrección a G40 §7.4/§7.5**: el espejo `G` **no alimenta la exposición**. Su único lector es el
validador `0x43802fea`; la exposición la construye `0x4383fe10` a partir de **otro** objeto (`r8`, que
sale de los getters `0x4383fc48`/`0x4383fbc4` sobre `[r5+0x1c0]`). Por tanto «parchear el espejo» cambia
lo que ve la UI y no la foto, y al contrario.

## 3. Quién escribe `[struct+0x15e]` (paso 1, cerrado en bytes)

Barrido exhaustivo de **todos** los `str`/`strh` con desplazamiento `0x15e` en `av-cam` (`shutter_limit_scan.py
imm 0x15e`, 169 inmediatos) y clasificación por el **origen del valor**:

| Sitio | Instrucción | Origen del valor | ¿Es la decisión de la AE? |
|---|---|---|---|
| `0x437AA4BC` | `strh.w r2,[r3,#0x15e]` | `[r2+0xa]` de un bloque que se copia entero a `dest+0x150…+0x166` (`FUN_437a9d30`) | **No**: es una **ingesta** (copia de un bloque recibido) |
| `0x438D259A` | `strh.w r3,[r4,#0x15e]` | `sp+0xc`, relleno de `0x43a1d97c`, que lee el **bloque de exposición del driver** (`+0x1e…+0x34`) (`FUN_438d2544`) | **No**: es la **exposición vigente**, no la decidida |
| `0x437B0DEC`, `0x437B0E0A`, `0x437B0F9C` | `strh.w rX,[r4,#0x15e]` | copia de `[r8+0x164]` / `[sl+0x210]` / `[r5+0x11e]` | No: **constructores de parámetros** desde el objeto de ajustes |
| `0x437AFDCA` | `strh.w r0,[r8,#0x15e]` | cociente de `0x4355faf0` (`udiv`) | No: conversión |
| `0x437E1396` / `0x437E15CC` | `strh.w r3,[rX,#0x15e]` | `−1` / `+1` sobre el propio campo | No: **contador** de reintentos |
| `0x437AAE24` | `strh.w r6,[r1,#0x15e]` | constante `0` | No: **puesta a cero** |
| `0x438716AC` | `strh.w r2,[r4,#0x15e]` | tabla de 0x11 entradas × 3 bytes | No: tabla de conversión |
| `0x437BB42C` | `strh.w r1,[r4,#0x15e]` | constante `9` | No: inicialización |
| `0x43656048`, `0x4365605E` | `strh.w rX,[r4,#0x15e]` | estructura del módulo de la montura/imagen | No |

**Resultado del paso 1**: en `av-cam` **ningún** escritor de `+0x15e` calcula la exposición a partir del
medidor; el Tv de esa estructura **entra copiado** por dos vías:

1. **Ingesta de un bloque** (`FUN_437a9d30`, `0x437a9d30`): el campo sale de `[r2+0xa]` de un bloque de
   12 B que se vuelca a `dest+0x150…+0x166`. Ese bloque lo produce **otro** emisor (mensaje): no hay
   ninguna instrucción en `av-cam` que lo calcule.
2. **Exposición vigente del driver** (`FUN_438d2544` ← `0x43a1d97c`, campos `+0x1e/+0x20/+0x22/+0x24/+0x26/+0x30`):
   el bloque es la **realimentación** del imager, no una decisión.

Llamantes (REA): `FUN_438d2544` tiene **uno solo**, `0x438d2dfc`; `FUN_437a9d30` lo llaman la familia de
`0x4379ed34…0x4379f814` (un despachador por casos, ~0xd0 B entre entradas), que es la que hay que leer
para sacar el id del mensaje y, con él, el emisor en el userland.

O sea: la decisión de la AE **no escribe** `+0x15e` dentro de `av-cam`; queda o en el emisor del mensaje
(fuera de esta imagen) o en el código que sí calcula la exposición y que no usa ese campo. Por eso el
parche razonable deja de ser «el clamp del Tv» y pasa a ser «el clamp del **bloque de exposición** en la
ingesta», que es un punto único y sí afecta a la vez al OSD y a la foto (§6).

Lo que **sí** queda descartado por bytes (lo que pedía el orquestador): los cuatro sitios «candidatos»
(`0x437afdca`, `0x437b0dec`, `0x437b0e0a`, `0x437b0f9c`) son copias/conversiones, y los tres que
parecían candidatos por su vecindad (`0x437e1396`, `0x437e15cc`, `0x437aae24`) son un contador y una
puesta a cero.

### 3.1 El emisor de esos valores: **`libObj.so`** (paso 1 cerrado del todo)

Tabla de despacho de `av-cam` (`0x43fff3d8…0x43fff834`, entradas `(id, handler, 0)`), volcada con un
barrido de 12 B: los *setters* del espejo de la AE reciben por **mensaje**, no calculan:

| id | handler | campo del espejo |
|---|---|---|
| `0x4060` | `0x4380299d` | `G+0x1f8` (numerador de la velocidad) |
| `0x4061` | `0x438029c5` | familia del numerador |
| `0x4062` | `0x438029d9` | familia del numerador |
| `0x4072` | `0x43802b89` | `G+0x29c` (denominador de la velocidad) |
| `0x4089` | `0x43802cd4` | `G+0x2a0` (mínimo), ya conocido por G40 |
| `0x4065` | `0x4380253c` | `G+0x2e4` (mínimo), ya conocido por G40 |

Y el **emisor**: buscando el `movw rX,#id` (codificación Thumb-2 exacta, 16 registros) en todo el
`/usr` del 4.25 (`build/cmp/t425`) esos ids aparecen así:

| id | ficheros con el inmediato |
|---|---|
| `0x4061`, `0x406f` | **`lib/libObj.so`** (y solo ahí) |
| `0x4060`, `0x4072`, `0x405a` | **`lib/libObj.so`** + `lib/libInfraMediaCommon.so` / `lib/libmpr.so` / `.uxc` |
| `0x4062`, `0x406e` | **`lib/libObj.so`** + `lib/libmpr.so` |

**Conclusión del paso 1 (definitiva)**: el Tv del espejo de la AE lo **emite `libObj.so`**; `av-cam` solo
lo copia. Por tanto:
* el punto de clamp **no está en `av-cam`**: está en el emisor de `libObj.so` (los ids `0x4060/0x4061/0x4062`
  y `0x4072` con sus `movw` en `build/cmp/t425/lib/libObj.so`), o
* en el **EC** (`0x4383fe10`) / su conversor (`0x4382fefc`) si se prefiere el lado de la exposición;
* y **el OSD no lee el campo `+0x15e` del EC**: el OSD lee el modelo `@M00B` id `0x35`, que lo sirve
  `libObj` desde los mismos valores que él mismo emite (`0x2014`). O sea: **clamp en `libObj` = OSD y foto
  coinciden**; clamp en el EC = solo la foto; clamp en el espejo de `av-cam` = solo el OSD.

## 3-bis. El eslabón que falta (matizado tras el paso 1)

1. **Quién produce el bloque de exposición.** Ya está barrido y descartado dentro de `av-cam` (§3): el
   Tv llega copiado. Falta identificar el **emisor** del bloque de 12 B que consume `FUN_437a9d30`
   (id de mensaje de su tabla de despacho) y, si el emisor está en otra imagen, su dirección: el
   candidato natural es `libObj.so` (el modelo), que ya es donde viven `ModelCamera` y el reparto de
   info `0x35` que consume la UI.
2. **La unidad de `[r8+0x15e]`.** Está fuera de las dos escalas conocidas: la de los mensajes
   (`0x14e8…0x1cf8`, `Tv = 4096 + 256·log2(N)`) y la de las escaleras de denominadores. El conversor
   acota su dominio a `0x1101…0x117F` (127 pasos) con `0x1180` como origen y un `udiv` detrás, lo que
   apunta a un cociente, no a un logaritmo; sin dos puntos medidos no se puede escribir «1/60».
3. **El modo.** No se ha localizado el byte de modo de exposición dentro de `av-cam` (el dial lo lee
   `input.ko` y llega por mensaje). Sin él, cualquier límite se aplicaría también en S y M, donde la
   velocidad la pone el usuario.

Con esto, las dos implementaciones posibles hoy son deliberadamente parciales:

* limitar el **espejo** `G` (`0x438029A2`/`0x43802BE6`): el OSD y el `0x2014` mostrarían el límite, la
  foto se tomaría con el Tv sin limitar → **miente la pantalla**;
* limitar el **EC** (`0x4383ff72`): la foto respetaría el límite, el OSD no → **miente la pantalla al
  revés**, y además en todos los modos.

Un «CFW» que miente en el OSD es peor que no tener la función: es exactamente el tipo de atajo que la
regla de emulación fiel del equipo prohíbe. **No se entrega parche**.

## 4. Qué falta exactamente y cómo se cierra (plan cerrado, con criterio de cierre)

1. **Localizar el byte de modo y el campo de la velocidad**: ejecutar la sonda entregada
   (`scripts/gui/shutter_limit_probe.py`), que en **una sola sesión** de emulador gira el dial a
   P/A/S/M por QOM, guarda **dos** volcados de los 5 MiB de `.data/.bss` de `av-cam` separados 4 s
   (el segundo mide el ruido del live view), la captura + OCR de cada modo y la imagen del Backup.
   Los bytes que cambian con el dial y no con el tiempo son el modo; los que cambian de valor con una
   pinta de (numerador, denominador) o de Tv son la velocidad.
2. **Localizar la decisión**: con la dirección del campo, `shutter_limit_scan.py ref <dir>` da todos
   los sitios que construyen esa dirección (barrido con seguimiento de registro, que es la única forma:
   el código es PIC y no guarda direcciones absolutas). Criterio de cierre: un `strh`/`str` cuyo valor
   **no** venga del `payload` de un mensaje entrante.
3. **Calibrar la unidad**: dos puntos medidos (escena oscura = 30 s; con `sensor=` y una escena clara,
   un valor intermedio) o el `ExposureTime` del EXIF de una foto con `sd=True`.
4. **Puerta por modo**: el byte del punto 1 o, si no está en `av-cam`, el id del Backup que la sonda
   saca al girar el dial (se lee con `Backup_read` `0x435613B0`, el mismo que usa `cfw_ajustes`).
5. **Cueva**: hay sitio en `ZONA_G18`: `+0x2d0…+0x400` (304 B libres; el gancho del ISO acaba en
   `+0x4e0` y NR empieza en `+0x500`). Un clamp con dos comparaciones y un `bx lr` cabe en ~40 B.
6. **Menú**: no hay ids de Backup libres en el hueco de G56 (`ID_LIBRES` está agotado por bulb_timer,
   LUT, fb, intervalo, seguim_ae, flicker, dr_prior, color_chrome, sq, timecode, zebra). Antes de
   montar la fila hay que encontrar un hueco nuevo (mismo método de G56 §2) o reutilizar uno de Sony
   con consumidor inexistente.

## 5. Núcleo ISO de G105-B: no se toca (y está demostrado)

El bucle del 4.24 al pulsar Fn se atribuye al `image_cmn_169.uxc` reescrito y al núcleo/UI de ISO
(G105-B/G108 §1: gancho `WrapperIso::isInhOn` con el id de proceso equivocado). La cadena que estudia F5
es **disjunta**: la prueba `tests/gui/test_shutter_limit.py::test_la_cadena_de_la_ae_no_toca_el_nucleo_iso`
verifica que ni el control de exposición (`0x4383fe10…0x43840000`), ni su conversor
(`0x4382fefc…0x4382ff40`), ni los setters del espejo (`0x438029a2…`, `0x43802cc6…`) se solapan con el
gancho `0x43b074f2`, la cueva del ISO (`ZONA_G18+0x400`), su tabla EXIF (`+0x420`) ni la franja
`ZONA_G18[0]…+0x400`. Cualquier implementación futura por esta vía **no arrastra** aquel código.

## 6. Emulador: estado real de esta sesión

* Arnés de SA-0 disponible desde las 20:54 (`build/emu425/harness.py`, contrato `bloqueo()`/`Camara`).
* **La AE corre en el emulador**: el OSD de la NAND sellada 4.25 muestra `30"` + `ISO AUTO`
  (OCR de `build/emu425/fn425/0-liveview.png`), así que hay una velocidad que limitar y un antes/después
  observable.
* **El modo A se puede poner en caliente**: el modelo `sony-a6000` documenta la palanca
  `qom-set /machine mode-dial N` (P=3, A=5, S=4, M=6, sin reiniciar) — es lo que usa la sonda.
* **Fallo del arnés encontrado y esquivado**: `Camara.listo()` pulsa «abajo» una sola vez y a ciegas;
  si el arranque tarda más que `A6000_ARRANQUE`, la pulsación llega **antes** del diálogo de fecha y el
  «Intro» siguiente abre el **ajuste** de fecha en vez de cancelarlo (medido: dos pantallas
  alternándose y la espera agotándose). La sonda lo resuelve esperando a que el diálogo esté en pantalla
  (`_despeja`). Queda como sugerencia para SA-0.
* **Sesiones**: `build/emu/SA4/f5/` (p0 = sesión QEMU; `dlg-*.png` = diálogos; `P/A/S/M.png|.txt|.bin` = las
  tomas de la sonda; `sonda.json` = el resumen). El emulador estuvo ocupado por otras sesiones la mayor
  parte de la ventana de trabajo y la sonda no llegó a completar los cuatro modos (ver §7).

## 7. Estado final de la evidencia dinámica

`shutter_limit_probe.py` se ejecutó **una vez entera hasta las tomas y falló por un `AttributeError`
propio** (`K.cambia` no existe: la utilidad vive en `scripts/emu/camara.py`, ya corregido en el fichero
entregado). Aquel intento sí sirvió: arrancó el QEMU sobre la NAND sellada, resolvió los seis diálogos
de primera vez (`build/emu/SA4/f5/dlg-00.png … dlg-05.png`) y llegó a la pantalla de disparo estable
(`dlg-estable.png`), o sea que **el despeje de diálogos funciona**. La segunda ejecución —ya corregida—
quedó **encolada** en el `flock` del emulador (ocupado por otras sesiones en serie) y no llegó a
correr las tomas P/A/S/M. **No se declara ninguna medida del emulador**: lo único dinámico de este
informe es el OCR del OSD de la NAND sellada (que ya existía), el hallazgo del fallo de `listo()` y el
despeje de diálogos. La próxima sesión debe lanzar:

```bash
P=/home/nicolas/Documents/a6000/sony-a6000-electronic-shutter/.venv/bin/python
$P scripts/gui/shutter_limit_probe.py build/emu/SA4/f5        # 1 QEMU, ~6 min
# y después: python3 -c "import json;d=json.load(open('build/emu/SA4/f5/sonda.json'));print(d['modos'], d['candidatos'])"
```

## 8. Herramientas y regresión entregadas

| Fichero | Qué hace |
|---|---|
| `scripts/gui/shutter_limit_scan.py` | referencias PC-relativas (`ref`), inmediatos (`imm`) y desensamblado (`funcion`) de `av-cam.bin`; resuelve `ldr [pc,#k]` + `add rX, pc` con seguimiento de registro y re-sincronización del barrido. Sin él, buscar «quién usa esta dirección» en este binario es imposible (no hay direcciones absolutas) |
| `scripts/gui/shutter_limit_probe.py` | sonda dinámica de §4.1 (dial por QOM, volcados de 5 MiB, Backup, OCR) dentro del `bloqueo()` del arnés |
| `tests/gui/test_shutter_limit.py` | 6 pruebas (~55 s): objeto-espejo y su constructor, los cuatro setters con sus offsets, el consumidor del Tv en el EC (`b8 f8 5e 01` + `bl 0x4382fefc`), las dos escaleras de denominadores, que la cadena está fuera de `ZONA_G18` y que no se solapa con el núcleo ISO |

`ruff check` y `pytest` del área, en el commit que acompaña a este informe.

## 9. Riesgos si alguien retoma esto sin leer §3

* Limitar solo el espejo `G` deja la foto sin limitar y el OSD limitado (mentira visible).
* Limitar solo el EC aplica el límite en S y M (rompe el control manual del usuario).
* Cambiar `0x4383ff6e` sin reejecutar el `ldrh` rompe `r8`/`r0` y el EC calcula la ganancia con basura
  (foto mal expuesta, no cuelgue).
* Escribir en `0x43541xxx` (bloque TPZL 0) sigue prohibido (R55).

## 10. Reproducción

```bash
P=/home/nicolas/Documents/a6000/sony-a6000-electronic-shutter/.venv/bin/python
cd /home/nicolas/Documents/a6000/work/camara-integrado

$P -m pytest tests/gui/test_shutter_limit.py -q                 # 6 verdes
$P scripts/gui/shutter_limit_scan.py ref 0x43edf684 --tol 0x40  # 264 referencias al espejo de la AE
$P scripts/gui/shutter_limit_scan.py ref 0x43cb55dc --tol 0x60  # sitio del «EC::CapISO Error»
$P scripts/gui/shutter_limit_scan.py funcion 0x4383ff60 --largo 0x80
```

## 11. Hashes

* `analysis/rea-independent/input/av-cam.bin` (3.21): ver `analysis/rea-independent/out/*.sha256`.
* Base del 4.28: `build/cfw425/firmware.tar` (`== 4.27` instalado).
* NAND de la sonda: `build/emu425/escalera/escalera.nand` (4.25 sellada; copia en `build/emu/SA4/f5/p0/camara.nand`).
* Sin paquete construido: **este informe no produce `.dat` ni `firmware.tar`** (no hay parche).

## 12. Paso 1-bis: emisor dentro de `libObj.so` (03-12-2026, VERIFICADO en bytes)

`build/cmp/t425/lib/libObj.so` (3,3 MB), búsqueda de la codificación Thumb-2 exacta de `movw rX,#imm16`
(16 registros): los ids del espejo de la AE están **juntos en un solo módulo de funciones**, offsets
`0x6fc226`/`0x6fc23e` (id `0x4060`), `0x6fc276`/`0x6fc28e` (`0x4061`), `0x6fc73c`/`0x6fc74e` (`0x4072`).

* **`0x6fc210`** — envoltorio que **envía** el mensaje `0x4060` con la velocidad: recibe un **float** en
  `r0` (`vmov s16,r0`), lo convierte con `vcvt.f64.f32 d7,s16`, arma `r2,r3` con el doble, `r1=0`, el 4.º
  argumento en la pila (`str r4,[sp]`) y llama al emisor genérico **`0x6f9820`**; después repite con
  `r1=2`. Bytes originales en el sitio del inmediato: `40 f2 60 00` (`movw r0,#0x4060`).
* **`0x6fc730`** — envoltorio gemelo para `0x4072` (dos argumentos, `r2=r0`, `r3=r1`), mismo emisor.
* **`0x6f9820`** — emisor genérico de mensajes de `libObj`: **252 llamantes** directos.
* **Los dos envoltorios no tienen ningún `bl` que los llame** (barrido completo con re-sincronización,
  0 sitios): se invocan **por puntero** (tabla/vtable o símbolo exportado del `.so`), así que su llamante
  está **fuera de `libObj.so`** (la UI o `av-cam`) o en una tabla de métodos del modelo. Ése es el
  siguiente eslabón exacto: leer la entrada de tabla que apunta a `0x6fc210` (y a `0x6fc730`) y su
  llamante, o el símbolo exportado homónimo en la `.dynsym`.

**Consecuencia para el clamp**: el punto donde el valor se **calcula** no está ni en `av-cam` (espejo) ni
en estos envoltorios (solo formatean y envían): está en el llamante del envoltorio `0x6fc210`. Por eso la
cueva **no va en `ZONA_G18`** (`av-cam`); va en el hueco libre de `libObj.so` con el criterio de
`patch_libobj_pp.py`/`patch_libobj_ppeco.py` (reserva declarada + `comprobar_zonas` + prueba de ceros),
que queda como paso siguiente junto con el id de Backup (barrido G56 §2) — **ninguno de los dos se ha
hecho todavía, y no se inventan**.
