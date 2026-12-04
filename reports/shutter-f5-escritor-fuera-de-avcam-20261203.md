# F5 — el par `objeto+0x1448` tiene un solo lector y **ningún escritor en `av-cam`** (trampa con el gdbstub)

**Área**: SA-4 · **Rama/worktree**: `cfw/422-integrado` en `work/camara-integrado` · **Base**: `084e2eb3`.
**Sin cámara, sin flasheo, sin SWD.** Estático sobre los bytes de `av-cam.bin` 3.21 (`analysis/rea-independent/input/`)
y de `libObj.so` del 4.25 (`build/cmp/t425/lib/`), y emulación de máquina completa cuando hubo plaza.
Tercera sesión de F5; continúa
[shutter-f5-espejo-sin-lector-20261203.md](shutter-f5-espejo-sin-lector-20261203.md).

## 0. Resultado en una línea

El eslabón que dejaron pedido las dos sesiones anteriores —**quién escribe
`objeto+0x1448`/`+0x144a`**— se ha cerrado con una respuesta **negativa, medida**: ese par tiene en `av-cam`
**un único lector** (`FUN_437a9d30`, las dos `ldrh` de `0x437aa4b0`/`0x437aa4b2`) y **cero escritores** y
**cero llamadas** que reciban `&(objeto+0x1448)` (barrido con flujo por función, todo el `.text`: 7
aciertos dentro de ±8, todos lecturas). O sea: **el escritor no está en `av-cam`**, y por eso no salía con
ningún barrido de inmediatos — no había nada que encontrar. Se entregan las dos herramientas que hacían
falta para llegar aquí y la que cierra el eslabón en la siguiente sesión: la **trampa de escritura con el
gdbstub** (`shutter_limit_watch.py`), que arranca la cámara emulada con `-gdb`, localiza el objeto de
ajustes con un breakpoint en el lector, pone un *watchpoint* `Z2` sobre `objeto+0x1448` y guarda el `pc`,
los registros, la pila y el código del escritor.

La sesión de emulador de esta tarea **no llegó a completar la trampa** (dos plazas del arnés ocupadas por
otros agentes desde las 00:58; el trabajo quedó encolado). La sonda quedó lanzada y encolada; el estado se
cuenta en §5. **No se declara ninguna medida del emulador que no esté en este informe.**

## 1. Método: el barrido estaba mal planteado, no agotado

Los barridos de las dos sesiones anteriores buscaban **una forma concreta** del código:

| barrido previo | supone | resultado |
|---|---|---|
| `imm 0x1448` / `0x144a` | el desplazamiento aparece como inmediato | 0 (no codificable) |
| `add #0x1440` + almacén en `+8`/`+0xa` | el compilador suma 0x1440 | 40 sitios, 0 almacenes |
| `add #0x1400` + almacén en `+0x48`/`+0x4a` | suma 0x1400 | 76 sitios, 0 almacenes |
| `imm 0x448`/`0x44a` | suma 0x1000 | 135/13, todos de pila |

Ninguno cubre, por ejemplo, `(objeto+0x1000)+0x448`, un almacén de 32 bits que cubra el par desde
`+0x1448`, `strh [base, reg]` con el desplazamiento en un registro, o el destino de un `memcpy` que viaja
**ya sumado** como argumento. Y todos comparten un supuesto no comprobado: que el escritor está en
`av-cam`.

`scripts/gui/shutter_limit_writer.py` (nuevo) no supone nada: **interpreta cada función desde su
`push {…, lr}`** y propaga por registro la suma de desplazamientos que cuelga de cada *base desconocida*
(un argumento al entrar o un puntero leído de memoria, o sea un objeto de montón), con:

* `--lee` — informa también de las **lecturas** (consumidores del campo);
* `--llamadas` — informa de las llamadas con ese desplazamiento en `r0`–`r3` (el destino de un `memcpy`);
* `--ventana ±N`, `--desde/--hasta` (tramos: segundos, no minutos).

**Lección medida (y el fallo de la primera versión)**: un barrido **lineal** del fichero entero pierde el
registro del objeto al atravesar el final de una función encajada en el hueco de otra. Medido: en
`0x437aa45a` (`add.w r2, r5, #0x1440`) el `r5` del objeto de ajustes valía `None` y el lector desaparecía
del informe. Por eso el flujo se reinicia en cada `push {…, lr}` y se corta en `pop {…, pc}`/`bx lr`.

## 2. Resultado del barrido (VERIFICADO en bytes)

```
$P scripts/gui/shutter_limit_writer.py 0x1448 --ventana 0x8 --lee --llamadas
0x437aa49c  ldrh r0, [r2]              lee u437a9d30+0x1440  total=0x1440
0x437aa49e  ldrh r6, [r2, #2]          lee u437a9d30+0x1440  total=0x1442
0x437aa4a4  ldrh r0, [r2, #4]          lee u437a9d30+0x1440  total=0x1444
0x437aa4aa  ldrh r6, [r2, #6]          lee u437a9d30+0x1440  total=0x1446
0x437aa4b0  ldrh r0, [r2, #8]          lee u437a9d30+0x1440  total=0x1448
0x437aa4b2  ldrh r2, [r2, #0xa]        lee u437a9d30+0x1440  total=0x144a
0x438d01ec  ldrh r1, [r1, #0x10]       lee u438d0068+0x1440  total=0x1450
-- 7 almacenes + lecturas + llamadas con desplazamiento 0x1448 ± 0x8
```

* Los seis primeros son el **mismo** sitio de `FUN_437a9d30` que ya estaba localizado: los tres pares
  `(num,den)` de `objeto+0x1440…+0x144a` copiados a `cmd+0x154…+0x15e`. El séptimo es otro objeto
  (`+0x1450`), no el par.
* **Ni un almacén, ni una llamada** con ese desplazamiento en los 11 MB de `.text`.
* Caso de control del barrido (`[AE+0x4ad0]`, el puntero al objeto de ajustes que cita el traspaso): 3
  aciertos, `0x437dcdbe` (destructor: lo pone a 0 y llama a `[vtable+0xc]`), `0x43afa51c` (init: 0) y
  `0x43afaa62` (constructor de copia: `ldr r2,[r3,#0xd0]` → `str r2,[r4,#0xd0]`, o sea el objeto se
  **comparte** por copia del puntero entre instancias del objeto de la AE).
* `libObj.so` del 4.25 (offsets = VA, primer `PT_LOAD` con `vaddr=0`): tiene **su** estructura con campos
  en `+0x1440`, `+0x1448`, `+0x1450` — **espaciado de 8 B, no de 4** — y los mete en mensajes con las
  claves `0x1001`, `0x100f`, `0x1057` (`0x821740`: `add.w r4,r5,#0x1440` + `blx 0xe1364` con `r1`=clave y
  `r2`=&campo). Es **otra clase**, no el objeto de `av-cam`; queda anotado para no confundirlas.

⇒ El escritor del par es **de fuera de `av-cam`** (otra imagen del userland, o un copista que recibe el
puntero ya calculado) o escribe con un idioma que ni el flujo por registro ve (vectorial/`stm` sobre una
base distinta). Por eso el paso siguiente es dinámico, y para eso está la trampa.

## 3. La trampa de escritura (`scripts/gui/shutter_limit_watch.py`, nuevo)

`HMP` de QEMU no tiene *watchpoints*; el **gdbstub** sí (`Z2`/`z2` sobre TCG). La herramienta lleva un
cliente RSP mínimo —sin depender de `gdb` en el host— y hace esto dentro de `with bloqueo():` del arnés:

1. `Camara(extra=("-gdb", "tcp:127.0.0.1:PUERTO"))`: los `extra` del arnés van al final de la línea de
   QEMU (`run.sh … "$@"`), así que **no hay que tocar `run.sh` ni la API de SA-0**.
2. Al conectar, QEMU para la máquina (`CHR_EVENT_OPENED` → `vm_stop`); `Qqemu.PhyMemMode:1` y `?`
   sincronizan. La memoria se lee **física** (el userland va con `+0x40000000`, desfase medido en F5).
3. Breakpoint en `0x437aa45a` (`add.w r2, r5, #0x1440`, dentro de `FUN_437a9d30`): ahí **`r5` es el objeto
   de ajustes** y `r4` el objeto de la AE (`[r4+0x4ad0]` → el mismo objeto, comprobado en vivo).
4. Con el objeto localizado: `Z2` de 4 B sobre `objeto+0x1448` (cubre el par), fuera el breakpoint, `c`, y
   se espera el `T05…;watch:…;`. El `pc` que trae la parada **es la instrucción que escribe** (TCG para
   antes del almacén); después un `s` deja ver el valor escrito.
5. De paso, en la misma sesión y sin gastar más máquina: la captura y el OCR de cada modo (P, A, S, M) y
   **6 tomas por modo** de los tres pares, del Tv del bloque de exposición (`cmd+0x15c/+0x15e`), del bloque
   entero de exposición y volcados del objeto de la AE (0x5000 B, incluye `+0x4ad0`) y del de ajustes
   (0x1800 B). Es lo que hace falta para (a) la **unidad** del par y (b) el **byte de modo**, que siguen
   abiertos (ver §5).

Dos cosas que la sesión de emulador enseñó y ya están en el código (y en la regresión):

* Si la máquina **ya está parada**, QEMU **no contesta** al `Ctrl-C` del protocolo: esperar la respuesta
  costaba un `timeout` de 120 s y mató la primera sesión (con las capturas y los diálogos ya hechos). Ahora
  el cliente lleva el estado (`parada`) y solo confirma con `?`.
* Al soltar hay que mandar **`D`** (detach), que reanuda la máquina (`gdb_continue`); cerrar la conexión a
  secas la dejaba congelada (`gdb_chr_event` no reanuda al cerrar).

## 4. Herramientas y regresión

| Fichero | Qué aporta |
|---|---|
| `scripts/gui/shutter_limit_writer.py` | barrido **con flujo por función** de un desplazamiento de objeto de montón: `--lee`, `--llamadas`, `--ventana`, `--desde/--hasta`. Es el que demuestra que el escritor no está en `av-cam` |
| `scripts/gui/shutter_limit_watch.py` | cliente RSP + trampa (`Z2` sobre `objeto+0x1448`) + tomas por modo (P/A/S/M) con OCR; `trampa.json` y `trampa.txt` |
| `tests/gui/test_shutter_limit_writer.py` | 5 pruebas: sigue el objeto hasta el par, cero almacenes en el lector, los tres escritores de `[AE+0x4ad0]`, la ventana ±8 y que el barrido por tramos conserva las direcciones del fichero |
| `tests/gui/test_shutter_limit_watch.py` | 17 pruebas **sin QEMU** contra un gdbstub de mentira: trama `$…#cc` con suma, acuses, `Qqemu.PhyMemMode`, `?`, troceo de memoria, registros (16 + CPSR), `desglosa_parada`, que `D` reanuda, que un `Ctrl-C` sobre máquina parada no se espera, y el flujo completo de la trampa (breakpoint → `r5` → watchpoint → `pc` del escritor → `s` con el valor nuevo) |

Total del área: **32 passed** (`tests/gui/test_shutter_limit*.py`: 10 de las sesiones anteriores + 5 + 17), `ruff` limpio.

## 5. Emulador: la trampa se ejecutó y el breakpoint del lector **no se alcanza en live view**

Sesión `build/emu/SA4/f5-trampa3` (04-12, 05:24:34 → 05:31:21, NAND sellada 4.25, `sd=False`), plaza libre
y máquina arrancada hasta la pantalla de disparo (`P.png`, OCR: `P EF1 24u FINE … 30" F-- 150 AUTO`).
Resultado, tal cual:

```
== modo P
   error: el breakpoint del lector no se alcanzó a tiempo
== trampa: objeto=None par_inicial=None
```

`Z0` en `0x437aa45a` (dentro de `FUN_437a9d30`, la ingesta del bloque de exposición) **no disparó en 90 s**
(dos esperas de 45 s), con el gdbstub aceptando el breakpoint (`OK`) y la máquina corriendo. Dos lecturas
posibles, y la segunda es la que encaja con lo ya medido:

1. el gdbstub no invalidara las TB de la página — **descartado en la fuente**: `cpu_breakpoint_insert`
   invalida por vaddr (y el *watchpoint* de escritura sí usa el mismo camino de parada);
2. **la AE no está corriendo en el emulador**: sin objetivo (`F--`) no hay diafragma ni programa de
   exposición, el OSD pinta el `30"` de arranque y el espejo de la AE sigue a cero — que es exactamente lo
   que midió la 2.ª sesión (`G` entero a 0 y sin un byte distinto en 4 s). Si la AE no corre, **no hay
   escritor que observar** y la trampa no puede dispararse, por bien puesta que esté.

⇒ Para la próxima sesión, la trampa hay que lanzarla **con objetivo emulado** —el arnés lo tiene:
`Camara(..., lente="ekit")`, que añade `-M sony-a6000,lens=ekit`— y, si aun así el lector no se alcanza,
poner **varios breakpoints a la vez** (`Z0` admite varios): `0x437aa45a` y `0x437f8868` (el llamante
`0x437f8872` que pasa `[r4+0x4ad0]+0x1448`), que es la otra puerta al mismo objeto. Con el objetivo
emulado el parpadeo del «Min.SS» también es observable, que es la prueba que pide el `/goal`.

* **Diagnóstico del arnés** (para SA-0, no se toca): `Camara.listo()` pulsa «abajo» a ciegas; en esta NAND
  el diálogo llega antes y el «Intro» siguiente abre el ajuste de fecha. `despeja()` de la sonda (esperar a
  que el diálogo esté en pantalla) lo resuelve y es lo que usa esta herramienta, importándolo de
  `shutter_limit_probe.py`.
* **Lo que falta**, ya con el escritor acotado a fuera de `av-cam`:
  1. el `pc` del escritor (trampa con objetivo emulado / varios breakpoints);
  2. la **unidad** del par y el **byte de modo** (las tomas por modo de la misma sesión los dan);
  3. el recorte en el punto único que salga del (1), con cueva en `ZONA_G18+0x2d0…+0x400` (304 B libres);
  4. el **id de Backup**: `cfw_ajustes.ID_LIBRES` está **agotado** (los 10 ids y los 2 de `ID_LIBRES_2` con
     dueño: Focus Bracket `0x107020E/F`, Grano `0x107021A`, …): sin repetir el barrido de G56 §2 sobre el
     `backup_flash` del 4.28, los límites van como constantes de la build.
* **Vía de prueba que no necesita instalar paquete**: escribir el parche **en la RAM del invitado** con el
  `M` del gdbstub (`PA = VA + 0x40000000`); QEMU invalida las TB de la página
  (`invalidate_and_set_dirty` → `tb_invalidate_phys_range`), así que la cámara ejecuta el parche de verdad.

## 6. Reproducción

```bash
P=/home/nicolas/Documents/a6000/sony-a6000-electronic-shutter/.venv/bin/python
cd /home/nicolas/Documents/a6000/work/camara-integrado

$P -m pytest tests/gui/test_shutter_limit.py tests/gui/test_shutter_limit_writer.py \
   tests/gui/test_shutter_limit_watch.py -q        # 32 verdes
$P -m ruff check scripts/gui/shutter_limit_*.py tests/gui/test_shutter_limit*.py
$P scripts/gui/shutter_limit_writer.py 0x1448 --ventana 0x8 --lee --llamadas   # ~3 min: 7 aciertos, 0 almacenes
$P scripts/gui/shutter_limit_writer.py 0x4ad0 --desde 0x437dcd90 --hasta 0x437dcdf0   # caso de control
$P scripts/gui/shutter_limit_watch.py build/emu/SA4/f5-trampa2 --muestras 6      # 1 QEMU, ~6 min, en cola
```

## 7. Hashes

* `analysis/rea-independent/input/av-cam.bin` (3.21): `b60c845ccb90c0ff86b7f62f1f3f2ecda714aa20c37805959ebee2b429e56bb9`.
* `build/cmp/t425/lib/libObj.so` (4.25): `f5d90277e04d1fa09b918cb7ea5d32f3dba807388f28487810de8e714aaa156b`.
* NAND de la sesión: `build/emu425/escalera/escalera.nand` (4.25 sellada).
* Sin paquete construido: este informe **no produce `.dat` ni `firmware.tar`** (no hay parche todavía).
