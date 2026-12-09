# El puente del S2 al userland: quién produce la tecla, quién la recoge y si la acción de captura se ejecuta

9 de diciembre de 2026, sesión L. Sin cámara física. Máquina completa
(`/home/nicolas/Documents/a6000/work/auditoria-427-codex/scripts/emu/{completa,api}.py`), NAND sellada de la 4.35
(`build/emu435/usb/escalera.nand`, copiada), API de control y una palanca del modelo que **no** es el `gdbstub`
(`A6K_WATCH_CALIDA`). Continúa [focus-bracket-serie-emu-20261209.md](focus-bracket-serie-emu-20261209.md) y
[focus-bracket-puerta-0x109-20261209.md](focus-bracket-puerta-0x109-20261209.md).

Pregunta de la sesión: *¿qué evento o IRQ produce el sub-micro al pulsar S2 y qué tarea lo recoge hasta `libObj`?*
Resultado en tres líneas:

1. **En la cámara el S2 físico no pasa por el sub-micro**: `input.ko` no tiene filas de disparador y **`av-cam` lee
   los pins** (`p0.1`/`p1.5` + `p0.11`/`p0.13`), rebota y **publica la tecla `0x1F1`/`0xA7` en la cola OSAL
   `0x7A0020`**, que es la que recibe `libObj` `InfraInput` (`0x806B24`). El modelo ya mueve esos cuatro pins y sus
   IRQ, así que «al modelo le falta el evento S2» **no es cierto en el pin**.
2. **La acción de captura del objeto no está medida con un pulso**: el instrumento que lo puede medir sin el `gdbstub`
   (watchpoint físico, D-43u) está validado, pero la PA de las páginas de `libObj` **cambia en cada arranque**
   (`0x8AC26BF0` → `0x8A345BF0` entre dos corridas), así que la corrida con la PA fija miró otra página y **no vale**
   (§3.1). Falta armar la palanca en caliente, en el mismo arranque de la pulsación.
3. **`0x109` no es divergencia**: los dos únicos publicadores de `libScalarDaemon.so` (`captureStart`/`captureStop`)
   escriben **0** y solo condicionan `0x265` (§1). El estado en la cámara al pulsar sigue **NO_VERIFICADO** (§5).

## 1. `0x109` (`PARAMID_STS_SPINAL`): quién la pone a 1 y a 0 (bytes, medidos hoy)

Desensamblado de `firmware/extracted/fw321/.../lib/libScalarDaemon.so` (`llvm-objdump -d --triple=thumbv7-none-eabi`,
símbolos del `.symtab`), con las direcciones que salen del propio binario:

| Función | Sitio | Qué hace | Valor |
|---|---|---|---|
| `SystemEventIssuerCamera::captureStart` (`0xE36DE`) | `0xE36FE` `movw r1,#0x109` + `0xE3704 bl SysParamList::add` | `PrmNumber(0)` en `0xE36F4` y `add(lista, 0x109, …)` | **0** |
| idem | `0xE3710`–`0xE374A` | lee `0x12ED`; **solo si vale 1** publica `0x265 = 0` | condicional |
| idem | `0xE374E`–`0xE3758` | `movs r0,#3` / `movs r1,#7` → `issueEvent(3,7)` | — |
| `SystemEventIssuerCamera::captureStop` (`0xE3656`) | `0xE3676`, `0xE36BC`, `0xE36C6`–`0xE36D0` | igual con `0x109 = 0` (y `0x265 = 0`) y `issueEvent(3,8)` | **0** |

* **No hay ningún `bl` a `captureStart` en todo el módulo** (`grep` sobre el desensamblado completo): se llama por la
  vía virtual de `SystemEventIssuerCamera`, es decir la ruta de la API (`SDCom 0x1008` → procesador asíncrono). No es
  una función que despierte el pin del disparador.
* Ni `0x109 = 1` ni `0x265 ∈ {2,3}` tienen productor en `libScalarDaemon.so`; los `movw #0x109` de `libObj`/`libmpr`
  son constantes de otro tipo (barrido de la sesión I, `reports/focus-bracket-puerta-0x109-20261209.md` §1).
* **Estado en la cámara al disparar: NO_VERIFICADO.** `analysis/camera-dumps/` no tiene ninguna lectura de la
  `ParameterStorage` de `ScalarDaemon` (ni con S2 pulsado ni en reposo); el `Backup.bin` de la cámara
  (`analysis/camera-dumps/updater-20261020-175427/backup.bin`, 852 647 B) **no** contiene la ParamList: es RAM.

## 2. Quién produce la tecla del disparador: `av-cam`, no `input.ko` ni el sub-micro

| Hecho | Evidencia |
|---|---|
| `input.ko` **no** tiene filas de S1/S2: su tabla (Backup `0x1120000`, 18 entradas) trae ADC, `P5.2`, `P10.10` y la palabra «front» (`CAkey1`), nada del disparador | `docs/reference/RE_ENGINE_TICK.md` §12.1 (`emu-a6000/a6000-qemu/docs/reference/`), volcado de `re/backup` |
| En el **A6000** `av-cam` sí lee el disparador: constantes de los parámetros de pin `0x00F90139`, `0x00F9010A`, `0x00F90140` | `analysis/rea-independent/input/av-cam.bin`, fichero `0x1E997C`, `0x1E9980`, `0x1E9984` (VA `0x4372A78C`…) |
| La función de tecla: lee el pin por `0x43B5E0CC`, rebota con `0x1F4` (=500) y **envía un mensaje de `0x28` B** por `0x43561054` | `av-cam.bin` VA `0x4372A758`–`0x4372A860` (desensamblado Capstone de esta sesión) |
| La cola destino es `0x7A0020` | `av-cam.bin` VA `0x43592230`, `0x435ACC54`, `0x435656CC` (constante `0x007A0020`) |
| Esa cola es la que recibe `libObj` `InfraInput` | `libObj` `0x806B24` (S21 K2, `docs/capture/s21-claude-button-to-shutter-order.md` §2; `RE_INPUT_I2C_POWER.md` §7 «Output … cola 0x7A0020») |
| La tecla `0xA7` se convierte en el evento `0x15010030` (`ISV_KEY_S2`) | `viewUnified2.so` fichero `0x46A2F4` (G22, `docs/gui/g22-t7-mapa-teclas.md` §1) |

**Conclusión de bytes:** el S2 físico llega al userland por **GPIO de `av-cam` → cola OSAL `0x7A0020` → `libObj` →
vista**. El sub-micro no interviene en esa tecla (sí en `MENU`/`PLAY`/`POWER`, bits de `CAkey1`, slot A bytes 28/29).
El modelo ya hace la mitad del hardware: `a6k_shutter` mueve los cuatro pins
(`build/…/qemu/hw/arm/sony_a6000.c:2055-2064`) y `hw/gpio/cxd90014_gpio.c` genera las IRQ de pin
(`p0.x → 121+x`, `p1.x → 137+x`; `122/132/134/142` son las que usa `av-cam`, `RE_AVCAM_IRQ_BOOT.md:97`) con los niveles
de reposo correctos (los cuatro en alto). **No hay que modelar ningún evento nuevo del sub-micro** para el S2.

## 3. ¿Se ejecuta `pvt_ActionExeCaptureStart` con un pulso? Medido con watchpoint físico

Por qué no con el `gdbstub`: D-43u —sus puntos de ruptura se insertan solo en la CPU seleccionada—. La palanca
`A6K_WATCH_CALIDA` del modelo (`sony_a6000.c`, «watchpoint físico de escritura» + `A6K_WATCH_CALIDA_LECTURAS`) solapa
una región de E/S sobre la DDR y anota **todo** acceso, con CPU y PC; también las búsquedas de instrucción.

Método (`scripts/g57/sonda_s2_libobj.py`):

1. `base` — arranca la NAND sellada de la 4.35 y busca en la DDR las firmas de los prólogos:
   * `pvt_ActionExeCaptureStart` (`libObj` fichero `0x67DBF0`) → **PA `0x8AC26BF0`**, una sola copia;
   * la cueva de la serie (`build/cfw435/stage/files/lib/libObj.so` desplazamiento `0x264ED8`) → **PA `0x8C16DF98`**;
   * `InfraInput` (`0x806B24`) → §3.2.
2. `pulsa --pa-gate 0x8AC26BF0` — arranca con `A6K_WATCH_CALIDA=0x8AC26BF0:0x40` y
   `A6K_WATCH_CALIDA_LECTURAS=400`, espera la pantalla de disparo, da medio disparo y **un pulso de 1500 ms**.

### 3.1 Resultado: la palanca mide, pero **la PA no se puede fijar entre arranques** (medida NO válida)

| Medida | Valor |
|---|---|
| JPEG nuevos | **1** (`DCIM/10040101/DSC03047.JPG`) |
| Handshake del modelo | `S2REQ high` **1**, `EXP_READY high` **1** (`pulsa.json`) |
| Tramas `0x1D` del objetivo | **0** (`tramas_1d: []`) |
| Lecturas del watchpoint | 48, con `cpu=1 pc=0x4017a8cc` (código del kernel) y `dispositivo=-1` |
| Lecturas con PC dentro del rango vigilado | **0** |

**Esa corrida no prueba nada sobre el portón.** El watchpoint se armó en la PA que había dado la corrida `base`
(`0x8AC26BF0`), y en la corrida siguiente esa página **no** es la del prólogo: los valores que se leen ahí
(`0x138900f2`, `0x107a12ff`…) no son las palabras del prólogo de `0x67DBF0` (`0xb097b5f0`, `0x250049d7`…). Y las PA
**cambian en cada arranque**:

| Corrida | PA del prólogo `0x67DBF0` | PA de la firma de la cueva | PA de `InfraInput` |
|---|---|---|---|
| `s2-base` | `0x8AC26BF0` | `0x8C16DF98` | — |
| `s2-base2` | **`0x8A345BF0`** | **`0x88BF7ED8`** | `0x8BB93B24` |

Los «bases» que salen de restar el desplazamiento a la PA tampoco son estables (`0x8A5A9000` y `0x8BF09000` en la
primera corrida; `0x89CC8000` y `0x88993000` en la segunda): es el asignador de páginas del invitado, no una base de
módulo. **Conclusión metodológica:** `A6K_WATCH_CALIDA` sirve (ve lecturas con CPU y PC), pero **hay que armarlo en el
mismo arranque en que se pulsa**, y hoy la palanca solo se lee al inicializar la máquina. Sin eso, ninguna corrida con
PA fija puede decir si el portón se ejecuta: hay que añadir al modelo un arma en caliente (una propiedad QOM que
reciba `fichero:desplazamiento:tamaño`, busque la firma en la DDR y solape el watchpoint ahí) y repetir §3.

### 3.2 Lo que la medida anterior corrigen de D-43v/D-43w

Las dos firmas residentes dan PA distintas: `0x8AC26BF0` (texto del portón) y `0x8C16DF98` (cueva), delta
`0x1960000`. Eso **no** prueba dos copias del módulo ni que la rama `bl` del parche falle: en el invitado **PA ≠ VA
por páginas** (carga bajo demanda), y la rama es relativa en VA, así que dos PA distintos son compatibles con un solo
mapeo —lo que no se puede es **deducir la base VA restando el desplazamiento a una PA**. Es la corrección que
D-43v/D-43w necesitaban: la sonda por firma sirve para *encontrar* la página, no para *calcular* la base.

## 4. Por qué las corridas anteriores de esta sesión no sirven (bloqueo de entorno, no del modelo)

Dos arranques murieron por OOM del anfitrión con el solape de E/S puesto (`journalctl`: `Out of memory: Killed
process … (qemu-a6000-audi) anon-rss:2056988kB`, 12:14:38 y 12:16:10; `completa: QEMU terminó con código -9` en
`build/emu435/s2-pulsa1/vm/qemu.log` y `s2-pulsa2/vm/qemu.log`). Con `-accel tcg,thread=multi,tb-size=64` la corrida
3 terminó entera. Queda como nota de herramienta (§6, D-43ab).

## 5. Lo que falta, exacto

1. **Emulador (medible ya, una corrida)**: `pulsa --pa-gate <PA de InfraInput 0x806B24>` con el pulso. Si esa
   página **sí** se busca como instrucción y el portón no, el puente `av-cam → cola 0x7A0020 → libObj` funciona y el
   corte está entre `InfraInput` y la acción (vista/estado); si **no** se busca, el corte está antes, en la
   publicación de la tecla por `av-cam` dentro del invitado. El PA sale de `sonda_s2_libobj.py base`
   (clave `firmas.infra`).
2. **Cámara (el dato que cierra la serie)**, cualquiera de los dos:
   * `0x109` de la `ParameterStorage` de `ScalarDaemon` en el instante del S2, con y sin autodisparador; **o**
   * si `0x67DBF0` se ejecuta en un disparo físico: con la base **VA** del módulo sacada del mapa de la propia cámara
     (`/proc/<pid>/maps` de `im.elf` o equivalente), un punto de ruptura en `VA(0x67DBF0)`; o, sin instrumentar, una
     build de diagnóstico con una marca (`udf`/escritura a una celda conocida) en el rechazo `0x17A`(CapStart)/`0x16F`.
3. **Emulador (para la serie)**: con la acción ejecutándose, la cueva de `focus_bracket_serie` vuelve a estar en el
   camino; sin ella, la serie tiene que vivir en la tarea de captura de `av-cam` (criterio (a) de FOCUS-BRACKET-EMU).

## 6. Divergencias que toca este informe

* **D-43aa** — se corrige la premisa: el S2 **sí** llega al userland del modelo por el pin (los cuatro GPIO y sus IRQ
  están) y la cámara no lo lleva por el sub-micro (§2). Lo que **no** está medido —ni en el modelo (la palanca no se
  puede armar con la PA del arranque siguiente, §3.1) ni en la cámara— es si la acción del objeto se ejecuta con un
  pulso. El instrumento queda validado y el arma en caliente, descrita.
* **D-43ab (nueva)** — el solape de E/S de `A6K_WATCH_CALIDA` fuerza salida del TB en cada acceso y QEMU pasa de
  ~1,2 GB a ~2,05 GB; con la máquina cargada el OOM lo mata. Se detecta por `código -9` en `qemu.log` y por
  `journalctl | grep "Killed process"`; se evita con `-accel tcg,thread=multi,tb-size=64`.
* **D-43v/D-43w** — corregida la inferencia de bases por PA (§3.2).

## Evidencia

| Qué | Ruta |
|---|---|
| Publicadores de `0x109` y `issueEvent(3,7)` en bytes | `libScalarDaemon.so` `0xE36DE`–`0xE3758` (desensamblado de esta sesión) |
| `av-cam` lee los pins y publica la tecla | `analysis/rea-independent/input/av-cam.bin` VA `0x4372A758`–`0x4372A860`, `0x4372A78C`; cola `0x7A0020` en `0x43592230` |
| Firmas residentes (portón, cueva, `InfraInput`) | `build/emu435/s2-base2/base.json` (y `s2-base/base.json`) |
| Watchpoint: 48 lecturas de la PA vigilada, ninguna búsqueda de instrucción (PA que **no** era la del portón) | `build/emu435/s2-pulsa3/watch.txt`, `pulsa.json` |
| Un pulso = 1 JPEG, con el portón sin medir | `build/emu435/s2-pulsa3/pulsa.json`, `vm/qemu.log` |
| PA de las firmas en dos arranques distintos (no estables) | `build/emu435/s2-base/base.json`, `build/emu435/s2-base2/base.json` |
| OOM de las dos corridas con la palanca | `build/emu435/s2-pulsa{1,2}/vm/qemu.log`, `journalctl` 12:14:38 / 12:16:10 |
| Barrido de la tabla de `input.ko` en la DDR (sin resultado concluyente) | `scripts/g57/sonda_claves_s2.py`, `build/emu435/sonda-s2/sonda.json` |
