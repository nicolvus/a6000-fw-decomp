# Tema 08 — Registro de arranque: `boottime` (0x834C0000), `klog` (0x834E0000) y diff cámara vs cámara

| | |
|---|---|
| Fecha | 30-11-2026 |
| Estado | Extracción y diff **cerrados**; defecto del emulador **medido y acotado**, sin arreglar (pendiente propuesto) |
| Herramienta | `scripts/wbi/diff_boottime.py` (`volcar` y `comparar`) + `completa.py registro` |
| Prueba | `tests/test_wbi_diff_boottime.py` (25 casos) |
| Fuentes | `analysis/camera-dumps/20261128-reanudacion-normal` (4.11, no falla), `analysis/camera-dumps/20261130-419-reflash/lectura/0001-203730` (4.19, falla), `analysis/camera-dumps/20261130-420-instalacion/lectura/0001-211628` (4.20, falla), arranque propio del emulador con la NAND 4.19 |

Etiquetas: **MEDIDO** (leído del registro o de un volcado), **VERIFICADO EN BYTES** (comprobado en la imagen, el binario o el código del arnés), **INFERENCIA** (deducción a partir de lo medido), **HIPÓTESIS** (falta prueba).

## 1. Qué es cada registro

Los dos son anillos en DDR, fuera de la ventana que guarda la WBI (`0x834C0000-0x84141000`), y por eso **sobreviven** a una reanudación cálida en la cámara.

| Registro | PA | Tamaño | Quién escribe | Cómo se lee |
|---|---|---|---|---|
| `boottime` (tLog) | `0x834C0000` | `0x20000` | el cargador (`L: …`) y el kernel/userland (`<núcleo>: <id> <B/E/M> <texto>`) | cámara: SWD; emulador: `pmemsave` |
| `klog` | `0x834E0000` | `0x20000` | kernel (`[ <s>.<us>] texto`) | ídem |

Ambas direcciones vienen de la línea de órdenes del kernel (`boottime=0x20000@0x834C0000 klog.addr=0x834E0000 klog.size=0x20000`): **VERIFICADO EN BYTES** en el `cmdline` volcado de la cámara (`reports/evidence/film-pb1-sector31-camara-20261126/A-frio/cmdline.txt`) y en el `kemco.txt` de los paquetes 4.11 y 4.19, y en la placa emulada (`a6000-qemu/qemu-overlay/hw/arm/sony_a6000.c:126`).

**Estructura del `boottime` (VERIFICADO EN BYTES sobre `bt-0.bin` y `bt.bin` de la cámara y los volcados del emulador):**

| Offset | Campo | 4.11 | 4.19 | Emulador (antes del salto) |
|---|---|---|---|---|
| 0x00 | firma `WCUN` | `5743554e` | `5743554e` | `5743554e` |
| 0x04 | tamaño de cabecera | `0x18` | `0x18` | `0x18` |
| 0x08 | siguiente escritura (`wpos`) | `0xC618` | `0x019098` | `0x53A0` |
| 0x0C | fin del anillo (último offset escribible) | `0x1FFF8` | `0x1FFF8` | `0x1FFF8` |
| 0x10 | bytes de texto por entrada | `0x40` | `0x40` | `0x40` |
| 0x14 | entradas | `0x2BF` (703) | `0x590` (1424) | `0x129` (297) |

Las entradas empiezan en `0x18` y miden `0x48` B: 8 B de marca de tiempo y 64 B de texto con NUL. Comprobado en la 4.11: `0xC618 = 0x18 + 704 × 0x48` y el texto de la última entrada termina en `0xC5F2`. El mismo esquema sale, por REA de bytes, del código que lo inicializa en el cargador (`c01fc314`, `strd r3(=0x4E554357),r5,[r4]` y `fin = 0x18 + 0x48*((len-0x18)/0x48)`): es el §2 de [`tema-07-loader3.md`](tema-07-loader3.md), y coincide con lo medido aquí.

**`klog`:** cabecera `klog` + u32 con los bytes usados + u32 0; el texto arranca en `0x0C`. 4.11: `0x143E` (5 182 B, su `.txt` mide 5 188); 4.19: `0x2458`; emulador: `0x1DAD`. (Ojo: `strings` pega la firma con el u32 cuando éste cae en ASCII imprimible y sale `klogX$` en la 4.19 — es la misma cabecera, no otra versión.)

**Cómo se leen.** Cámara: `scripts/cam/estado_camara.sh` (SWD sólo lectura) deja `bt.bin`/`bt.txt` y `kl.bin`/`kl.txt`, con el `.txt` sacado por `strings -n 4`. Emulador: ahora igual, en una orden:

```
python3 scripts/emu/completa.py registro <NAND> <CARPETA> --segundos 20
```

escribe `CARPETA/bt.bin`, `bt.txt`, `klog.bin`, `klog.txt` por el monitor de QEMU (`pmemsave`), de modo que **las dos puntas tienen el mismo formato de fichero** y el `.txt` del emulador sale del mismo `strings -n 4` equivalente que el de la cámara (**VERIFICADO**: `cadenas()` reproduce byte a byte los cuatro `.txt` de la cámara, ver el test).

## 2. La herramienta de diff

`scripts/wbi/diff_boottime.py comparar A B` acepta ficheros (`.bin` o el `.txt`) o carpetas con los volcados, y compara los dos registros que encuentre.

* **Normaliza** lo que cambia en cada arranque y no significa nada distinto: marca de tiempo `[ 2.808932]`, duraciones (`after 0.268 msecs`, `system counter: 23903[ms]`, `sched clock`), `pid=`/`tid=`, direcciones de heap (`0x4…`, `0x5…`, `0xb…`, `0xc…`) y el prefijo de núcleo (`3:` / `0:`). No toca valores con significado (`0x92016e`, `0x13`, `0x7`).
* **Clasifica** cada línea: `EV OFF` (`:ACT_ALL`, `:APP_ON`, `:factor`, `:contador`, `:inact_app`, `:SUS_ERROR`, `:otro`), `PIN_NOTIFY`, `MEDIA_MOUNT`, `LOADER` (`L: …`), `DRIVER` (`0: 008E B gpio`), `INIT_ACCION` (`Ia …`), `LC` (`LC start.`), `MODULO` (`Md/Ms/Ma/Mr …`), `OBJETO` (`Os …`), `LAYOUT` (`Lc/Vo/Tc/Tr …`), `INIT_RESUME` (`Ir …`), `KERNEL`, `KERNEL:resume`, `KERNEL:fallo`, `SSBI`, `CABECERA`, `OTRO`.
* **Alinea los hitos** (no el ruido de `Os`/`Md`/`Lc`, que depende del orden en que el planificador arranca los hilos) y da: primera divergencia con su contexto, tabla alineada de los dos lados, y lista de divergencias. Código de salida 0 si coinciden, 1 si no.
* Opciones útiles: `--desde REGEX` (empieza en la primera línea que case), `--ciclo N` (arranque N del `boottime`: la 4.19 guarda dos), `--ventana N`, `--todas`, `--nucleo`, `--json`, `-o FICHERO`.

Ejemplo (tres hitos de contexto y la divergencia):

```
diff_boottime.py comparar <4.11> <4.19> --desde "act_cmp: 155"
  = A:1     1:   94 M  EV OFF: act_cmp: 155, act_count:1
  + B:2     2:    3 B  LC start.    [LC]
  + B:3     2:   92 M  EV OFF add_off_factor: 0x13   [EV OFF:factor]
```

## 3. Las dos secuencias alineadas y el punto exacto de divergencia

Comando: `diff_boottime.py comparar analysis/camera-dumps/20261128-reanudacion-normal analysis/camera-dumps/20261130-419-reflash/lectura/0001-203730 --desde "act_cmp: 155" --ventana 10`
(volcado completo en `analysis/emu-wbi-100/tema-08/diff-camara-411-vs-419-accion.txt`).

| #A | 4.11 (no falla) | #B | 4.19 (falla) | |
|---|---|---|---|---|
| 230 | `1:   94 M  EV OFF: act_cmp: 155, act_count:1` | 227 | `0:   94 M  EV OFF: act_cmp: 155, act_count:1` | = |
| | | 228 | `2:    3 B  LC start. ` | **+** |
| | | 229 | `2:   92 M  EV OFF add_off_factor: 0x13` | **+** |
| 231 | `1:   94 M  EV OFF: act_cmp: f8, act_count:0` | 230 | `0:   94 M  EV OFF: act_cmp: f8, act_count:0` | = |
| 232 | `0:   92 M  EV OFF UNSET_TIMEOUT` | 231 | `2:   92 M  EV OFF UNSET_TIMEOUT` | = |
| 233 | `0:   92 M  EV OFF ON_CMP -> APP_ON, go active(res)` | 232 | `2:   92 M  EV OFF ON_CMP -> APP_ON, go active(res)` | = |
| | | 233 | `2:   92 M  EV OFF SET_TIMEOUT: sec:0x0` | **+** |
| | | 234 | `2:   92 M  EV OFF go inact_app(active) by check: 0x1` | **+** |
| | | 303 | `1:   31 B  MediaMount /dev/nflasha23` | + |
| | | 334 | `3:   92 M  EV OFF add_off_factor: 0x1d` | + |
| | | 335 | `3:   92 M  EV OFF setting SUS_ERROR` | + |
| 481 | `0:   92 M  EV OFF add_off_factor: 0x7` | | | **-** |
| 482 | `0:   92 M  EV OFF SET_TIMEOUT: sec:0x0` | | | **-** |
| 483 | `0:   92 M  EV OFF go inact_app(active) by off: 0x7` | | | **-** |

**Punto exacto de divergencia: justo después de `EV OFF: act_cmp: 155, act_count:1`.** La 4.19 mete ahí (a) el arranque de un `LC start.` y (b) `add_off_factor: 0x13`, **mientras los contadores de actividad todavía están bajando** (`act_count` 2 → 1 en ese punto y 0 sólo después). La 4.11 llega al mismo sitio sin factor alguno: sus contadores bajan limpios, `ON_CMP -> APP_ON` la deja activa y el primer factor que ve es `0x7`, mucho más tarde (`A:481`), y se resuelve con `by off: 0x7`.

**Secuencia exacta que precede al fallo en la 4.19** (MEDIDO, `bt.txt` líneas 226-234 y 329-335):

```
0:   94 M  EV OFF: act_cmp: 102, act_count:2
0:   94 M  EV OFF: act_cmp: 155, act_count:1
2:    3 B  LC start.
2:   92 M  EV OFF add_off_factor: 0x13      <- llega antes de que expire la cuenta
0:   94 M  EV OFF: act_cmp: f8, act_count:0
2:   92 M  EV OFF UNSET_TIMEOUT
2:   92 M  EV OFF ON_CMP -> APP_ON, go active(res)
2:   92 M  EV OFF SET_TIMEOUT: sec:0x0
2:   92 M  EV OFF go inact_app(active) by check: 0x1   <- se apaga por «check», no por «off»
...  MediaMount /dev/nflasha23, /nondev/simulate ...
3:   92 M  EV OFF add_off_factor: 0x1d
3:   92 M  EV OFF setting SUS_ERROR
```

**INFERENCIA:** el `0x13` acumulado durante `ACT_ALL` es lo que hace que el apagado se resuelva por `check: 0x1` en vez de por `off: 0x7`; el `0x1d` posterior es el que sella `SUS_ERROR`. Encaja con CAM-418 (`0x13` → `check 0x1` → `0x1d` → `SUS_ERROR`).

**Se repite, no es ruido** (MEDIDO): en el mismo volcado 4.19 el ciclo 2 repite la secuencia entera (líneas 1245-1264 y 1364-1365) y la 4.20 (`analysis/camera-dumps/20261130-420-instalacion/lectura/0001-211628/bt.txt`) da exactamente la misma divergencia en el mismo punto (`diff-camara-411-vs-420-accion.txt`). La inyección de batería del 4.20 no la cambia.

## 4. El emulador: qué sale hoy

Arranque propio con la NAND 4.19 sellada en el PC (`arnes/t08-bt/e419.nand`), volcando los dos anillos cada segundo (`emulador-20261130-419/progreso.log`):

| t (reloj del host) | cadenas `bt` | cadenas `klog` | cabecera de `bt` |
|---|---|---|---|
| 1-2 s | 0 → 28 | 0 | — |
| 3 s | 298 | 170 | `WCUN wpos 0x4F20 size 0x1FFF8 count 0x119` |
| 4-11 s | **314** | 175 | `WCUN wpos 0x53A0 size 0x1FFF8 count 0x129` |
| 12 s | **0** | 0 | región entera a cero (**VERIFICADO EN BYTES**: 0 de 131 072 B no nulos) |
| 13 s | 2 | 1 | `WCUN wpos 0x18 size 0x0 count 0x6` |
| 20-30 s | 2 | 149 | `wpos` sigue en `0x18`, `count` sube a `0x6A` y `0xD4` |

* **MEDIDO — el `klog` del emulador es correcto y comparable.** Su volcado se alinea con el `kl.txt` de la cámara línea a línea en los hitos (`WARMBOOT`, `PM: early resume of devices complete`, `PM: resume of devices complete`, `UDIF: resume …`) y la única divergencia es el segundo ciclo de la cámara, que el emulador no tiene en esa ventana (`diff-camara419-vs-emulador-klog.txt`). El formato de línea es idéntico.
* **MEDIDO — el `boottime` del emulador existe, se lee y tiene el formato de la cámara, pero se pierde al saltar a la etapa 2.** Antes del salto el anillo está completo (314 cadenas, 297 entradas, cabecera buena) y contiene el arranque en frío del kernel del cargador (`0: setup_arch`, `0: vfs_caches_init_early()`…). Al saltar (`reboot -f` del cargador) la región **entera** queda a cero y la cabecera nueva se escribe con **`size = 0`**; desde ahí el escritor sólo usa la ranura `0x20` (el `wpos` no avanza) y el anillo conserva una única línea. Es exactamente el `WCUN` + `EV PIN_NOTIFY` que se veía al volcar tarde, sin que hubiera nada roto en el volcado.
* **VERIFICADO EN BYTES — la placa no borra DDR al resetear**: sólo lo hace en un encendido real (`A6K_RESET_POWER`, `sony_a6000.c:2001-2008`). Luego el cero del anillo lo escribe software invitado (el init del *boottime* de la etapa 2), no la emulación de la placa.
* **INFERENCIA:** en la cámara el anillo lo inicializa el cargador (la primera entrada es `L: BOOT (VER 01.90)`, con `size = 0x1FFF8`) y el kernel de la etapa 2 lo **adopta** y sólo añade; en el árbol que he medido no hay cargador que lo prepare (el `provision/loader.sh` no escribe ni una `L:`), el kernel de la etapa 2 lo reinicializa con `size = 0` y el anillo degenera. El tema 7 ha escrito entre tanto `scripts/emu/maquina/17-loader3-fiel.patch` (init `a6k_bt_init()` en la placa + las siete `L:`); **no** estaba aplicado en mi árbol y **no** he podido medir si basta para que el kernel de la etapa 2 no reinicialice — es lo primero que hay que comprobar (`ARNES-BOOTTIME`, §7).
* Comparación cámara vs emulador del `boottime` (`diff-camara419-vs-emulador-antes-del-reset.txt`): **no son comparables todavía** — el del emulador es el arranque del cargador, no la reanudación de la WBI. Aun así, 14 marcas `008E B/E …` (los `unified drivers`) coinciden literalmente con las de la cámara, lo que confirma que el formato y la codificación son los mismos.

**Experimento que no probó nada (se declara):** intenté dejar la cabecera escrita desde el cargador (`a6kcopy -w32 0x834C0000 0x4E554357 …`) y canarios en `0x834C1000` y `0x833FF000`; los tres se leen a cero a los 6 s (**MEDIDO**), así que `a6kcopy -w32` no dejó rastro en esas direcciones y el experimento no distingue entre «DDR borrada» y «cabecera rechazada». No se usa como prueba de nada.

## 5. Ruido conocido en el diff cámara vs cámara

Estas diferencias son reales pero no del objeto de estudio; conviene saberlas antes de leer el volcado completo (`diff-camara-411-vs-419.txt`):

* `L: check POWER[KEY_L#201 …]` vs `[KEY_L#801 …]`: estado de la pulsación física en el momento de la lectura.
* `b-252 partition …`: invalidación de particiones al arrancar (distinta entre las dos bases).
* `/setting` + `/sbin/dosfsck` (4.11) frente a `mount for check` + `bk1`/`bk2` (4.19).
* `dgd,uug: deleting packages.xml,list`, `/dev/nflasha23`, `/nondev/simulate`: flujo de instalación/`UUG` que sólo existe en la base del 4.19.

## 6. Límites

* La 4.11 (28-11) y la 4.19 (30-11) **no son la misma base ni la misma sesión**: entre medias hubo reflash y cambios en `/setting`. El tramo comparable es el arranque 1 de cada volcado; lo demás se marca como ruido en §5.
* El volcado de la 4.11 termina en `I_INV_CMP go inact_app2` (`A:652`): no llega a la fase `OFF_CMP`/suspensión, así que la comparación después de ese punto no cubre la cola del ciclo.
* Sólo se ha usado material ya versionado de la cámara (SWD anterior); en esta sesión **no** se ha tocado la cámara.
* El emulador se ha arrancado con la NAND 4.19 sellada en el PC que ya existía en el árbol compartido; no se ha reconstruido el paquete.
* **No** está identificada con bytes la función que reinicializa el `boottime` con `size = 0` (en esta sesión no había REA/Ghidra disponibles; el kernel tiene `check_boot_time_region`, `boot_time_resume`, `proc_boot_time_write` y `boot_time_add` en `docs/reference/kernel_syms.txt`, que es por donde hay que empezar). Por eso el arreglo queda como pendiente, no como cambio.
* `completa.py registro` usa el mismo `pmemsave` y la misma conversión que produjeron la evidencia de §4 (y su parte de volcado está cubierta por el test con monitor falso), pero en esta sesión **no** se ha podido ejecutar la orden entera: la única prueba de extremo a extremo murió en la copia de la NAND porque `/tmp` (tmpfs de 7,7 GB, compartido con los otros agentes) estaba lleno, y con 20 agentes corriendo no se vuelve a arrancar QEMU hasta que `free -m` dé ≥ 2 500 MB. Queda como primer paso de `EMU-REGISTRO-CI`. La orden ya avisa con un mensaje claro si no cabe la copia.

## 7. Pendientes propuestos (el orquestador asigna ID)

1. **`EMU-REGISTRO-CI`** — ejecutar `completa.py registro` de verdad (15-20 s) y dejar su salida en la verificación del arnés, para que nadie rompa el registro sin enterarse; de paso valida la orden de extremo a extremo (ver Límites).
2. **`ARNES-BOOTTIME`** — que el anillo `0x834C0000` sobreviva al salto de la etapa 2 con un tamaño válido. Primer paso: montar el árbol con `17-loader3-fiel.patch` (tema 7) y volcar a los 15 s y a los 60 s; si la cabecera conserva `fin = 0x1FFF8` y el `wpos` avanza, cerrado; si el kernel de la etapa 2 lo vuelve a poner a `size = 0`, seguir por `check_boot_time_region`/`boot_time_resume` (símbolos en `a6000-qemu/docs/reference/kernel_syms.txt`). Criterio de cierre: a los 60 s `bt.txt` tiene ≥ 300 líneas de la reanudación (no del cargador), la cabecera lleva `fin ≥ 0x1FFF8` y el `wpos` crece; añadir el caso a `tests/`. Descartado: escribir la cabecera desde `loader.sh` con `a6kcopy -w32` (no deja rastro, §4).
3. **`ARNES-LOG-ESCAPE`** — el cargador sustituto no distingue «initialize» de «keep logging buffer»: la cámara escribe `L: log escape` en el segundo arranque y su `klog` lo refleja (`keep logging buffer …`). Criterio: dos arranques seguidos dejan el segundo ciclo dentro del anillo, como en `bt.txt` de la 4.19.

## 8. Evidencia

`analysis/emu-wbi-100/tema-08/` (con `SHA256SUMS`):

| Fichero | Qué es |
|---|---|
| `diff-camara-411-vs-419.txt` | diff completo de los dos volcados de la cámara (bt y klog) |
| `diff-camara-411-vs-419-accion.txt` | ventana desde `act_cmp: 155`: la secuencia del fallo alineada |
| `diff-camara-411-vs-419-ventana-actall.txt` | ventana desde `IM_RES_CMP -> ACT_ALL` |
| `diff-camara-411-vs-420-accion.txt` | la misma ventana contra la 4.20 (misma divergencia) |
| `diff-camara-411-vs-419-klog.txt` | klog 4.11 vs 4.19 (sólo falta `SSBI Create Completed!` en la 4.19) |
| `diff-camara419-vs-emulador-klog.txt` | klog de la cámara contra el del emulador: alineado salvo el 2.º ciclo |
| `diff-camara419-vs-emulador-antes-del-reset.txt` | cámara contra el `boottime` del emulador antes del salto (no comparable, §4) |
| `emulador-20261130-419/bt-antes-del-reset.bin` … | anillos crudos del emulador, cabeceras incluidas (131 072 B cada uno) |
| `emulador-20261130-419/progreso.log` | evolución segundo a segundo de los dos anillos |
| `emulador-20261130-419/qemu.log` | log de la placa (`LD3: Load Image WBI1 MODE#11 (RMEM lost)`) |

Comandos de reproducción (raíz del repo):

```
.venv/bin/python scripts/wbi/diff_boottime.py comparar \
  analysis/camera-dumps/20261128-reanudacion-normal \
  analysis/camera-dumps/20261130-419-reflash/lectura/0001-203730 -o /tmp/diff.txt
A6000_COMPLETO=<árbol> .venv/bin/python scripts/emu/completa.py registro <NAND> /tmp/reg --segundos 20
.venv/bin/python -m pytest tests/test_wbi_diff_boottime.py -q
```
