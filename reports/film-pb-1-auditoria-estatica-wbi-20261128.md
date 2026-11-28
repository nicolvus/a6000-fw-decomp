# FILM-PB-1 — Auditoría estática completa de la WBI del 4.10 y dónde se queda apagada

28-11-2026. Solo lectura de ficheros del PC: el `.dat` 4.10, el volcado `20261128-wbi1-sellada` y el 3.21 de
Sony extraído. Sin cámara, sin SWD y sin grabaciones. Los registros de cámara citados en §4 ya estaban en disco.
Resumen versionado: `analysis/camera-dumps/20261128-wbi1-sellada/auditoria-estatica.json`.

## 1. La herramienta

```bash
.venv/bin/python scripts/wbi/verifica_410.py build/wbi_propio/candidato-sellada-410/package-4.10/firmware_packed.dat \
    --volcado analysis/camera-dumps/20261128-wbi1-sellada --json SALIDA.json          # rc 0 = sin fallos de bytes
.venv/bin/python scripts/wbi/audita_wbi.py PAQUETE --desensamblar im.elf:0x7629000:0x40:thumb   # listado byte a byte
```

`verifica_410.py` ya no tiene grabación, actas ni anillo. Ejecuta `audita_cfw.py` sobre el contenedor y el volcado, y
después `audita_wbi.py` sobre la foto entera, contra el propio paquete y contra Sony. Piezas nuevas:

| Fichero | Qué reconstruye de los bytes de la WBI |
|---|---|
| `scripts/wbi/audita_wbi.py` | kernel (`vmlinux.bin` de `nflasha3` frente a la RAM en `0x40038000`, separado por `_etext`); los 37 módulos de la lista `modules` del kernel (`struct module`: `module_core` +0xc4, `core_text_size` +0xd4) frente a su `.ko`, verificando cada `bl`/`b`/`ABS32` reubicado contra kallsyms; todas las tareas (`tasks` +0xb0 y `thread_group` +0x15c); cada página de cada mapeo de fichero frente al fichero de `/`, `/usr`, `/android/system` o `/system`; el printk de la sesión en que se tomó la foto (`log_buf`); el respaldo de BIONZ que restaura LIRO (`ft_backup`/`cp_backup`, leídos por `swapper_pg_dir`) |
| `scripts/wbi/elf_wbi.py` | reubicaciones dinámicas ELF (`R_ARM_RELATIVE` = original + desplazamiento; `GLOB_DAT`/`JUMP_SLOT`/`ABS32` aceptadas solo si el valor real es la dirección del símbolo en un objeto cargado, su PLT canónica o 0 si es débil), PT_GNU_RELRO, símbolos y un intérprete EHABI (`.ARM.exidx`, IHI 0038 §9.3) |
| `scripts/wbi/hilos_wbi.py` | por hilo: `state`/`saved_state` (kernel -rt: `include/linux/sched.h:1240`), pila del kernel por punteros de marco (`CONFIG_FRAME_POINTER=y`) simbolizada con kallsyms, registros de usuario (`pt_regs` en `stack+8192-80`) y pila de usuario desenrollada con EHABI |

Cada desplazamiento se mide o se valida en la imagen (`thread_info.task == task` en los 402 hilos). La única
corrección a código existente: `montajes.dpath` leía `d_parent` en +0x18 y está en +0x2c (medido: `im.elf → bin → /`).
Tests: `tests/test_verifica_410.py`, que incluye uno de integración con la WBI de Sony entera.

## 2. Resultado byte a byte

| | 4.10 (WBI sellada por la cámara) | Sony 3.21 |
|---|---|---|
| Páginas de solo lectura (texto, rodata) de 283/282 ficheros | **1 877 iguales, 0 distintas** | 1 877 / 0 |
| Texto del kernel (763 páginas) | 761 iguales; 2 con variables escritas en `.text` (`cxd90014_ssboot_stat`, `sleep_save_sp_local`, `__v7_setup_stack`) | igual |
| Módulos | **37/37 iguales**, todas las reubicaciones verificadas | 37/37 |
| Estado de fábrica (upm, memclr, wbimem) | cumple | cumple |
| Hilos | 402; ninguno sin desenrollar | 401 |

**No hay ningún byte de código en la WBI que difiera de lo que instala el paquete.** La pantalla negra no viene
de código viejo o corrupto en la foto.

## 3. Lo que la distingue de la WBI de fábrica (todo medido)

1. **Momento y forma de la foto** (printk guardado en cada imagen):

   | | Sony | 4.10 |
   |---|---|---|
   | Fase | *optimize* (`ssboot: optimizing image done`, 5,99 s) | `prof` crudo: nunca pasó por *optimize* (se reetiquetó a `WBI0`) |
   | Suspensión | 10,88 s, `count_sections_p1:1826` | **74,87 s, tras una sesión completa**, `count_sections_p1:2308` |
   | Drivers UDIF | 13 suspendidos, **28 saltados** (`liro`, `mmc_drv`, `hdmi`, `grm_ma`, `UPM`…) | **42 suspendidos, 0 saltados**; LIRO `entry_suspend:43541068(1)` + `cp_backup` |

   `cxd90014_ssboot_stat` vale 2 en Sony y 0 en el 4.10, pero no influye: `cxd90014_cpu_resume_common`
   (`0x400523c8 str r1,[r0]`) lo sobrescribe con 4 al reanudar.
2. **Sesión de tarjeta SD abierta, solo en el 4.10.** En `libInfraMediaCommon.so` (biblioteca idéntica a la de Sony),
   `.bss` vaddr `0x44620–0x446a8`:

   | | 4.10 | Sony |
   |---|---|---|
   | Estado (`0x4463c`) | 3 | 0 |
   | Búfer DMA de PA `0x82d91000` | mapeado por `/dev/stream` en `im.elf` VA `0x8396000` (104 páginas) | sin mapear |
   | Manejadores `0x44628`, `0x4465c`, `0x4467c`, `0x4469c` | 0 | `0xffffffff` |

   Además hay dos hilos que solo existen en el 4.10: `IMCMN-DRV-CYCLE`
   (`pthread_cond_timedwait` dentro de `libInfraMediaCommon`) y `bdev_mmca` (`udif_bdev_thread+0xc8`).
3. **Hilos.** Los 402 hilos están congelados en el mismo punto que en Sony, con la misma pila de kernel y de
   usuario, salvo los dos de la SD; también difieren `uipc_proxy_3` (mismo `ioctl` 0x8000000d, otro bucle), `ash` y `flush-252:0`.
4. **BIONZ.** `av-cam.bin` no está en ninguna WBI: Loader3 lo carga entero en cada arranque. El 4.10 lleva el mismo
   `av-cam` que corría al hacer la foto (4.09, `b8ad482f…`). Lo que LIRO restaura encima es igual que en Sony salvo en
   2 431 bytes: `ft_backup` coincide entero, y en `cp_backup` lo que cambia son punteros a búferes compartidos
   reasignados y RAM sin inicializar justo tras el fichero (desde `0x44026da4`, que es `__JCR_LIST__`).
5. **Android.** `scalaralauncher` tiene 1 superficie `/android/dev/stream` (`0x9224b000`) frente a 2 en Sony, y
   `im.elf` tiene mapeado `viewUnified6.so`, que en Sony no lo está.

Descartado con bytes: `CheckerUSBAndClockReady::execCheck` (`viewUnified2.so` `0x17094c`) devuelve 3 en el
CFW (`timeSettled=1`: reloj sin ajustar; `jack=1`) y 0 en el sano, pero su único llamador
(`getCurrentLayout_POWER_ON`, `0x170a44`) solo distingue `retVal == 2`. Los dos van por el mismo camino.

## 4. Dónde se queda apagada

La WBI no contiene ninguna instrucción distinta. Lo que la cámara reanuda es **otro estado**: una foto tomada a
media sesión (74,87 s, todos los drivers suspendidos, LIRO en modo WBI y una sesión de SD abierta) en lugar del
estado temprano y optimizado de fábrica. Los registros ya leídos de esa reanudación concuerdan:

- `20261128-410-arranque/boottime.txt`: `Or 008_ObjCamera` termina, pero al apagar `Os 008_ObjCamera` no termina nunca.
- `ring.txt`: `[IMCMN][DRV] /dev/mmca : err` y `[ObjMedia][ERR]` en el apagado.

**INFERENCIA** (encaja con los datos, sin prueba en cámara): el código que retiene la cámara es la reanudación del
objeto de medios y cámara sobre la sesión de SD guardada. Ese estado son los bytes de §3.2 y los dos hilos que lo
atienden. Es la única diferencia de estado que toca tarjeta, `ObjMedia` y `ObjCamera` a la vez, y Sony no la tiene.
La prueba que lo separa es tomar la foto del paso 0 **sin tarjeta SD** y pasarla por *optimize* (stat 2) como hace
fábrica. La herramienta comprueba entonces, sin cámara, que §3.1 y §3.2 coinciden con Sony antes de instalar nada.

## 5. Límites

- La suspensión colgada ocurre **después** de reanudar. La WBI solo guarda el estado congelado, así que la
  instrucción exacta en la que espera `ObjCamera` no se puede leer de la WBI. Habría que leer los hilos de la cámara colgada.
- Los símbolos de usuario salen de `.dynsym`, porque las bibliotecas no llevan `.symtab`. Los offsets grandes
  (`+0x2688`) indican la función exportada más cercana, no necesariamente la real.
- kallsyms procede de la cámara 3.21. Vale porque el texto del kernel del 4.10 es idéntico al de Sony (§2).
