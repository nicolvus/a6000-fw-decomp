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

## 4. Dónde se queda apagada: la cadena en el código de la WBI

El código está en `/usr/lib/libObj.so`, mapeado en `im.elf` con desplazamiento `0x597a000`; en Sony el
desplazamiento es `0x5929000`. Se desensambló byte a byte (`--desensamblar`). Las páginas no residentes en la
foto salen del fichero que el kernel cargará, idéntico al paquete (§2). Las direcciones están medidas en la WBI
del 4.10, y `audita_wbi.py` las saca en `camara` tras comprobar los bytes.

| Paso | libObj | VA en la WBI | Bytes / instrucción | Qué hace |
|---|---|---|---|---|
| 1 | `0x987a2c` | `0x6301a2c` | vtable `0x1021078` ranura 25 (RTTI `N7CamUser9ObjCameraE`; ranura de `MWF::ObjActiveBase::onSuspending` en `libMWF`) | `CamUser::ObjCamera::onSuspending` |
| 2 | `0x987a3c` | `0x6301a3c` | traza `B EV onSuspending` | aparece en `20261128-410-arranque/boottime.txt`; la `E` de `0x987ce6` **no** |
| 3 | `0x987aa0`–`0x987ad8` | `0x6301aa0` | `ObjMsg(0x3130, 0xa043)` + cola de respuesta `0xa02e`, enviado a `[this+0x50]` | destino `CamUser::CamManager` (instancia `0x1dd38e50` en la foto, RTTI leída de su vptr) |
| 4 | **`0x987ae6`** | **`0x6301ae6`** | `4ff0ff32` `mov.w r2,#-1` + `5af7bccc` `blx osal_rcv_msg_tmo` | **espera sin límite de tiempo** la respuesta `0xa045` |
| 5 | `0xae7e4a` | `0x6461e4a` | `bl 0xa19b3c` (`*(estado)`); `cmp r0,#0xb1`; `bne.w 0xae8352` | `CamManager` solo saca de su cola `[this+0x18]` el `0xa043` si el estado de cámara (`[this+0x60]`, objeto `0x1dd39288`) vale `0xb1` |
| 6 | `0xae7f80`–`0xae7fe6` | `0x6461f80` | `SetCateIdMsgId(0x3130, 0xa045)` + envío a la cola `0xa02e` | la única respuesta que libera el paso 4 |
| 7 | `0xa15ea4` / `0xa15f3c` | `0x638fea4` / `0x638ff3c` | `SeqBase::Begin`: `estado = 0xb0` (`movs r1,#0xb0; bl 0xa19b56`); `SeqBase::End`: `estado = 0xb1` y aviso `0x9876bc` | la usan las 270 secuencias `CamUser::Sequence*`. Otros escritores de `0xb1`: `0x98961e` (`onResuming`) y `0xae7dcc` |

En la foto el estado vale `0xb1` tanto en el 4.10 como en Sony: al congelarse estaba listo. Al apagar tras reanudar,
`onSuspending` entra (paso 2), pero nunca llega a `0x987ce6`. Por el código, eso solo puede ocurrir si no llega el `0xa045`:
- o `CamManager` tiene el estado distinto de `0xb1` (paso 5): una secuencia empezó con `SeqBase::Begin` y no
  terminó con `SeqBase::End`;
- o el hilo `CAMUSER_CAMMANA` no vuelve a su bucle.

En los dos casos, la cámara se queda colgada en **`0x6301ae6`** (`osal_rcv_msg_tmo(…, -1)`), con la orden de
suspensión sin atender en la cola de `CamManager`. Una secuencia sin terminar también deja sin arrancar la imagen
en directo tras reanudar. Que el estado sea `0xb0` en ese momento es una **inferencia**: la RAM viva no se ha
leído, y la WBI solo contiene el estado anterior.

Qué secuencia queda abierta lo determina lo que difiere en la foto (§3): una foto a media sesión, con 42 drivers
suspendidos y una sesión de SD abierta, frente a la de fábrica, temprana y optimizada. La prueba que lo separa es
tomar la foto del paso 0 sin tarjeta y con *optimize*, comprobarla aquí sin cámara y, ya en cámara, leer el estado
de `CamManager`.

## 5. Límites

- La suspensión colgada ocurre **después** de reanudar. La WBI solo guarda el estado congelado, así que la
  instrucción exacta en la que espera `ObjCamera` no se puede leer de la WBI. Habría que leer los hilos de la cámara colgada.
- Los símbolos de usuario salen de `.dynsym`, porque las bibliotecas no llevan `.symtab`. Los offsets grandes
  (`+0x2688`) indican la función exportada más cercana, no necesariamente la real.
- kallsyms procede de la cámara 3.21. Vale porque el texto del kernel del 4.10 es idéntico al de Sony (§2).
