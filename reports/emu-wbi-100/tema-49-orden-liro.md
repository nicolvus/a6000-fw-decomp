# Tema 49 — El orden de `/proc/liro/start` (`LC start.`): quién lo escribe, quién lo espera y por qué el orden no se puede mover desde upm

| | |
|---|---|
| Caso | EMU-WBI-100 / CAM-418 · emulador G22 bajo QEMU + RE estática, **sin cámara** |
| Fecha | 01-12-2026 |
| Estado | **PARCIAL — el camino que pedía el encargo queda descartado con medidas**: `upm` escribe `/proc/liro/start`, pero ni la cámara ni el emulador usan esa entrada (`delay = 0` en las dos) ⇒ mover la escritura no mueve `LC start.`, y el `add_off_factor: 0x13` sigue sin reproducirse (falta la publicación térmica, tema 38/45) |
| Test | `tests/test_emu_wbi_49_orden_liro.py` (4 casos, en verde, sin QEMU) |
| Parche | `scripts/emu/maquina/experimental/149-sonda-orden-liro.patch` (sonda **de solo lectura**, opt-in `A6K_LIRO_INST=1`; **no** está en `orden.txt`: lo numera el integrador) |
| Árbol | `$HOME/.cache/a6000-emu/ag49` (copia COW de `completo`); un QEMU, matado por PID (`491775`) |
| Evidencia | `~/.cache/a6000-emu/ag49/t49/run1/{a8s,a42s}-{ring,klog,upm,liro,avcam}.bin`, `vm/qemu.log` |
| Cámara | **no se ha tocado** (ni SD, ni flasheo, ni SWD) |

Etiquetas: **MEDIDO** (ejecutado aquí o leído en una captura real, con ruta/línea) · **VERIFICADO EN BYTES**
(fichero/offset) · **INFERENCIA** · **HIPÓTESIS**. Sin commits, sin tocar `docs/PENDIENTES.md`, `tablero.md`,
`orden.txt` ni `montar.sh`.

---

## 0. Respuesta corta

1. **La escritura de `/proc/liro/start` existe y es de `upm.ko`, pero en estas dos máquinas no sirve para
   nada**: liro solo crea y espera esa entrada si su **parámetro de módulo `delay`** es distinto de cero
   (`tsk_entry_2nd`, 0xa24–0xa2c), y la cámara arranca con `delay=0` —lo dice su propio klog
   (`Param:adrs=83541000, debug=0, delay=0`, `20261109-swd-360/klog.txt:29187`)—. **MEDIDO** en el emulador
   que ocurre lo mismo: `.bss+0x68` (el `delay`) y `.bss+0x70` (`done` de la completion) valen **0** a los 8 s
   y a los 42 s de la reanudación.
2. **No hay `msleep`, ni temporizador, ni espera de `ACT_ALL` en `upm.ko`.** El único escritor es
   `k_upm_liro_start` (0xe080, 34 instrucciones) y lo llama **solo** `k_upm_req_c_hot` (llamada en 0xe2e4)
   cuando llega el mensaje **`0x00920108`**; escribe los 2 B `"1\0"` y sigue de largo. El «+1,5 s» no está en
   `upm`: está en **cuándo la app manda ese mensaje**.
3. **`LC start.` es la tarea «Liro Start» de av-cam (id 0x41) empezando a correr** (tema 42), no la escritura.
   Su cuerpo (0x43787F78) no tiene ninguna espera antes de imprimir: es una ristra de llamadas de
   inicialización y, 0x246 B después, `bl 0x437C1468` → `LC start.`. Luego lo que cambia entre las dos
   máquinas es **cuándo se despacha esa tarea**, no lo que hace upm.
4. **Orden medido (mi corrida, 4.20, 42 s)**: `liroapp resume end` 3 230,711 ms → **`LC start.` 3 331,941 ms
   (+101,2 ms)**; `ACT_ALL` 4 286,285 ms ⇒ **`LC start.` 954,3 ms ANTES** de `ACT_ALL` (la cámara: +1 474,0 ms
   después). `act_cmp: 102/155` 5 091,270/5 091,297; `f8` 5 331,494; `ON_CMP -> APP_ON` 5 332,613;
   **0** `add_off_factor`, **0** `by check`, **0** `SUS_ERROR`.
5. **Térmico en esa corrida (MEDIDO)**: `upm.data` PA `0x8d125940`, `+0x346` = **`0x027d0001`** (validez 1,
   código **637**) **igual a los 8 s y a los 42 s** ⇒ la primera publicación de `0x2802DF/0x2802E0` **no
   existe**; `kind`(+0x120)=1, `nivel`(+0x124)=**2**. Punto exacto que falta: la publicación de av-cam
   (tema 38 §4, tema 45 §4), no el orden de `liro/start`.
6. **Criterio de cierre: no conseguido, y queda dicho por qué.** Con la 4.20 el emulador **no** escribe
   `add_off_factor: 0x13` porque upm lee el 637 sellado (nivel 2) en todo el arranque; el orden de
   `LC start.` es un síntoma anterior de la misma causa (av-cam reanudado no ejecuta su mundo como la cámara).

---

## 1. La cadena, en bytes

Hashes de las fuentes (**VERIFICADO EN BYTES**): `liro.ko` `7b108680…`, `upm.ko` `6072d9e5…`
(`analysis/camera-extract/usr/kmod/`). Desensamblado reproducible con
`llvm-objdump -d -r` (los `.ko` son **ARM**, no Thumb; las llamadas salen como `ebfffffe` + `R_ARM_CALL`).

### 1.1 `liro.ko`: la entrada solo existe con `delay ≠ 0`

`tsk_entry_2nd` (`.text` 0xa10–0xb14):

| VA | instrucción | qué hace |
|---|---|---|
| 0xa20 | `bl complete` | suelta el `wait_for_completion` de `liro_init` ⇒ el `insmod` vuelve |
| 0xa24 | `ldr r3, [r4, #0x68]` (`e5943068`) | `r4` = `.bss`; **`delay`** |
| 0xa28/0xa2c | `cmp r3,#0` / `beq 0xaa0` (`e3530000`, `0a00001b`) | con `delay = 0` salta **directo** a `entry_main` |
| 0xa44 | `bl liro_create_entry` (con `r0 = "start"`) | crea `/proc/liro/start` |
| 0xa4c–0xa58 | `subs`/`bne` + `printk` | si falla: `"Error creating /proc/liro/start!\n"` |
| 0xa7c–0xa84 | `printk("LIRO Waiting for writing /proc/liro/start\n")` | única marca del handshake |
| 0xa78/0xa80 | `str r5,[r6,#0x34]` / `str r3,[r6,#0x3c]` | entry+0x34 = completion (`.bss+0x70`), entry+0x3c = `proc_delay_write` |
| 0xa8c | `bl wait_for_completion` | duerme hasta que alguien escriba |
| 0xa9c | `bl liro_remove_entry` | borra la entrada |
| 0xac8 | `blx r3` (con `r3 = [.bss+0x2c] → +0x10`) | `[.bss+0x2c] = 0x43541000` ⇒ `+0x10` = `0x43541058` = **entry_main** |
| 0xae4 | `bl complete_and_exit` | fin del hilo de arranque |

Cadenas en `.rodata.str1.1`: `start` (+0x3b8), `Error creating /proc/liro/start!` (+0x3be),
`LIRO Waiting for writing /proc/liro/start` (+0x3e0), `LIRO start` (+0x40b), `start entry_main(%p)`
(+0x417), `entry_main start` (+0x42d), `entry_main end` (+0x43e), `end entry_main` (+0x44d). `.modinfo`
declara `parmtype=delay:int` (además de `adr:uint`, `load:int`, `fn:string`, `debug:int`, `alba:int`,
`resume_cpu:int`, `liro_resume_async:int`). `proc_delay_write` (0x944) está referenciado **una sola vez**
(pool 0xaf8) y `liro_create_entry` **una sola vez** (0xa44): no hay otro camino que cree o complete esa
entrada.

⇒ **INFERENCIA (firme, por bytes):** sin `delay=1` en el `insmod`, `/proc/liro/start` **no existe** y la
completion nunca se arma.

### 1.2 `upm.ko`: el escritor y su disparador

`k_upm_liro_start` (`.text` 0xe080, 0x40 B):

```
e080  push {r11,r12,lr,pc} ; sub r11,r12,#4
e08c  mvn r1,#0                      ; tiempo de espera -1
e090  ldr r0,[0xe0b4] = 0x009200bb   ; semáforo de la secuencia «hot»
e094  bl osal_wai_sem_tmo            ; (R_ARM_CALL)
e098  ldr r0,[0xe0b4] ; e09c bl osal_sig_sem
e0a0  ldr r1,[0xe0b8] -> .rodata.str1.1+0x7c7 = "1\0"
e0a4  mov r2,#2                      ; 2 bytes
e0a8  ldr r0,[0xe0bc] -> .rodata.str1.1+0x7c9 = "/proc/liro/start"
e0ac  bl k_upm_write_file            ; escribe "1\0" en la entrada
e0b0  pop {r11,sp,pc}
```

Un único llamador (**VERIFICADO EN BYTES**, hay un solo `R_ARM_CALL k_upm_liro_start`, en 0xe2e4), dentro de
`k_upm_req_c_hot` (0xe238):

```
e244  r2 = [0xe314] = 0x00922108 ; r3 = [r0] (palabra 0 del mensaje) ; cmp ; bne 0xe2bc
      == 0x00922108 → crea el hilo upm_cipa_sus_polling_tsk (0xe294 osal_create_thread)
e2bc  r2 = [0xe324] = 0x00920108 ; cmp r3,r2 ; bne 0xe2f0
      == 0x00920108 → e2e0 bl k_upm_cpu2_online ; e2e4 bl k_upm_liro_start ;
                      e2e8 bl k_upm_snd_dmm_release_cipa_code
e2f0  otro → devuelve 0xfffffc00
```

`k_upm_req_c_hot` no tiene ni una llamada a `msleep`, `schedule_timeout` ni temporizador: encadena
`cpu2_online`, la escritura y el `release_cipa_code` en el mismo hilo de la cola. **INFERENCIA**: el «+1,5 s»
de la cámara es el tiempo que tarda la app (`SAS:res_android` / `Ia 155_SyncAndroid_act`) en mandar
`0x00920108`, no un retardo de upm.

### 1.3 Consecuencia para el encargo

`LC start.` **no** es la consecuencia de la escritura en ninguna de las dos máquinas: con `delay=0` upm
escribe en un fichero inexistente (`filp_open` falla y `k_upm_write_file` no lo cuenta) y liro ya llamó a
`entry_main` en el `insmod`. Por eso «adelantar/atrasar la escritura» no puede reproducir el orden que pide
el tema: la marca la pone **la tarea 0x41 de av-cam al ser despachada**, y eso vive dentro del invitado.

---

## 2. Medidas del orden (tabla de instantes)

### 2.1 Cámara

| hito | 4.20 (`20261130-420-instalacion/lectura/0001-211628/bt.bin`) | 4.11 (`20261128-reanudacion-normal/bt-0.bin`) |
|---|---|---|
| `entry_resume:43541078(1)` (klog) | 2,902749 s | 2,759430 s |
| `LC start.` | **4 926,595 ms** | **no existe** |
| `IM_RES_CMP -> ACT_ALL` (ciclo) | 3 452,633 ms | 5 627,214 ms |
| Δ `LC start.` − `ACT_ALL` | **+1 473,96 ms** | — |
| `add_off_factor: 0x13` | 4 962,722 ms (**+36,13 ms**) | no existe |
| `act_cmp: f8` | 4 965,908 ms | 15 043,517 ms |
| arranque en frío (`20261109-swd-360/klog.txt`) | `Param:adrs=83541000, debug=0, delay=0` (l. 29187) | ídem (mismo userland) |

`delay=0` es **MEDIDO** en la 3.60 (única captura con el `insmod` en el klog). Para la 4.20 es **INFERENCIA**
fuerte: el CFW cambia Backup/WBI, no el userland (`libIMDB.so` fija `/usr/kmod/liro.ko` + nombre `liro`), y el
emulador —que corre ese mismo userland— lo confirma por la vía de los datos (§2.2).

### 2.2 Emulador (mi corrida, ag49, NAND `arnes/bt420/e.nand`, 4.20 sellada en el PC, 42 s)

| instante | valor |
|---|---|
| `008E B liro` / `liroapp resume start` | 3 138,403 / 3 141,474 ms |
| `liro thread_resume start` / `end` | 3 141,767 / 3 219,402 ms |
| `liroapp resume end` | 3 230,711 ms |
| **`LC start.`** | **3 331,941 ms** (= `liroapp resume end` **+101,2 ms**) |
| `LOGOdisplay:Panel ON` | 3 349,407 ms |
| `IM_RES_CMP -> ACT_ALL` | 4 286,285 ms ⇒ `LC start.` **−954,3 ms** |
| `act_cmp: 102 / 155 / f8` | 5 091,270 / 5 091,297 / 5 331,494 ms |
| `UNSET_TIMEOUT` / `ON_CMP -> APP_ON` | 5 332,550 / 5 332,613 ms |
| `add_off_factor` (cualquiera), `by check`, `SUS_ERROR` | **0 apariciones** |
| `upm .data` PA `0x8d125940`: `+0x346` a 8 s / a 42 s | **`0x027d0001` / `0x027d0001`** (validez 1, código **637**) |
| `kind` (+0x120) / `nivel` (+0x124) | 1 / **2** |
| `liro .bss` PA `0x8dbea680`: `+0x68` (`delay`) / `+0x70` (`done`) a 8 s y 42 s | **0 / 0** en los dos instantes |
| `liro .bss+0x2c` | `0x43541000` (av-cam) ⇒ `+0x10` = `0x43541058` = entry_main |

El `.bss` de liro se localiza sin ambigüedad por su firma: `+0x00 = 0` (puntero de `/proc/liro`),
`+0x04 = 0x43fa8f00` (dentro del carril de av-cam), `+0x08 = 0x75fe4` (tamaño de su `.bss`) y
`+0x2c = 0x43541000`; el `struct module` (`PA 0x8094514c`, `+0xC4` = `0x3f416000`, `+0xCC` = `0xc4a7`) cuadra
con el `core` conocido de `liro.ko`.

### 2.3 Dónde se cruzan las dos trazas (esto es lo que hay que reproducir)

| paso | cámara 4.20 | emulador |
|---|---|---|
| 113 tareas `liro-kliro_N` restauradas | sí (tema 48) | sí (tema 47) |
| `entry_resume(1)` de av-cam | sí (2,90 s) | sí (3,14 s) |
| `LOGOdisplay:Panel ON` | línea 113 del anillo (4.20) | línea 113 (`ag46/t46/humo-146/bt.txt`) |
| **`LC start.`** | **línea 228**, entre `act_cmp: 155` y `add_off_factor: 0x13` | **línea 114**, justo tras `Panel ON` |
| `EV OFF (sus) Unk: cmd:0x92016e` | línea 112 (antes de `Panel ON`) | línea 115 (después de `LC start.`) |
| `IM_RES_CMP -> ACT_ALL` | línea 214 | línea 215 |

Los números de línea del emulador son de `ag46/t46/humo-146/bt.txt` (mismo WBI 4.20 y mismo modelo); en mi
corrida el orden es el mismo (`LC start.` 3 331,941 < `ACT_ALL` 4 286,285 < `act_cmp: 155`), con el `Panel ON`
detrás de `LC start.` (3 349,407), que es justo la diferencia de fase que se describe.

**INFERENCIA**: el anillo de las dos máquinas tiene la misma estructura y casi el mismo número de líneas; lo
único que cambia de sitio es `LC start.`, que en la cámara cae **al cerrar la activación de la app** y en el
emulador **al principio**. Por tanto el desfase es de **despacho de tareas de av-cam**, no de `upm`, y no
depende de ningún modelo de periférico del arnés.

---

## 3. Qué he cambiado y por qué no es un cambio de modelo

Pedido: «corregir el MODELO o el orden». Con `delay=0` medido en las dos máquinas, **no hay modelo que
corregir**: forzar la escritura de `/proc/liro/start` en la fase de la cámara sería *más permisivo* que la
cámara (haría existir una entrada que la cámara no tiene) y no movería `LC start.`, que es lo que mide el
criterio. Lo que falta es **medir** si la escritura ocurre y cuándo, en las dos máquinas, para cerrar el
diagnóstico; eso es `149-sonda-orden-liro.patch`:

* localiza el `.bss` de liro por la firma de §2.2 y, cada 2 ms, apunta en el **anillo `boottime`** (mismo
  reloj `ns` que `LC start.`/`ACT_ALL`) una línea `EV LIRO_START: delay=… done=… proc=0x…` cuando cambian
  `delay` (+0x68) o el `done` de la completion (+0x70);
* **solo lectura**: no escribe ni un byte del invitado y sin `A6K_LIRO_INST=1` no crea ni el temporizador;
* va en `scripts/emu/maquina/experimental/` (como el 145) porque `montar.sh` aborta si un `*.patch` de
  `maquina/` no está en `orden.txt`, y yo no toco `orden.txt`. Aplica con `patch -p1 --fuzz=0` **después del
  142** (usos de `A6K_DDR_BASE` y `a6k_bt_line`): comprobado con `--dry-run` sobre la pila entera
  (`ag49/canon49b`, `checking file qemu/hw/arm/sony_a6000.c`, 0 rechazos).

No lo he compilado ni ejecutado: el árbol COW de `completo` que tengo trae el `sony_a6000.c` **anterior** al
121/134 (`a6k_bt_line` no existe, 0 ocurrencias), así que recompilar ahí perdería el modelo que hoy llega a
`APP_ON`. Con el binario bueno (el de `ag46`, copiado a mi árbol) sí he medido: la corrida de §2.2.

---

## 4. Criterio de cierre: estado y punto exacto que falta

* **4.20 en el emulador** → `add_off_factor: 0x13` tras `ACT_ALL`: **NO** (0 apariciones en 42 s).
  Causa medida: `upm.data+0x346` vale `0x027d0001` (637, nivel 2) a los 8 s y a los 42 s ⇒ **no hay ninguna
  publicación de `0x2802DF/0x2802E0`**; upm decide nivel 2 y nunca llega a 19.
* **4.11** → sigue **sin medida propia**: ninguna de las NAND 4.11 del árbol reanuda en el arnés (tema 45 §5).
* **Punto exacto que falta (uno solo, el mismo de los temas 38 y 45, ahora acotado al orden):** que av-cam
  reanudado **despache su mundo** como en la cámara, es decir que la tarea «Liro Start» (id 0x41, fila
  `0x43FD35D0`) corra por primera vez **al cerrar `ACT_ALL`** y no durante el *resume* de PM; y, con ella,
  que se haga la primera publicación térmica con el código bajo que la cámara publica ahí.
  Medida que falta para cerrarlo: el **estado y el contexto de esa fila** (`+0x18` estado, `+0x58`/`+0x60…+0x8C`
  contexto μITRON) en la cámara en el instante `ACT_ALL+1,4 s`, que exige volcado de RAM en vivo de la cámara
  (físico, **no autorizado aquí**); en el emulador ya se puede leer en la PA `0x83FD35D0` (el carril de av-cam
  no viaja en la WBI, así que la foto sellada no sirve — tema 48 §3).

Pendiente nuevo para el orquestador (no edito `docs/PENDIENTES.md`): **`T49-1`**, *medir en el emulador, con
`A6K_LIRO_INST=1` + `A6K_TERMICA_INST=1` (149 + 142), si la escritura de `/proc/liro/start` ocurre y en qué
instante, y comparar con la primera publicación térmica; criterio de cierre: una corrida con la 4.20 en la que
`EV LIRO_START`/`EV TEMP_PUB` queden fechados en el anillo y `upm` escriba `nivel ≥ 3`*. **`T49-2`**, *fijar
en la cámara (físico) el estado de la fila 0x43FD35D0 en `ACT_ALL+1,4 s`*.

---

## 5. Límites (lo que este informe **no** prueba)

* No he ejecutado el parche 149 (motivo en §3): es una sonda preparada, no una medida.
* El `delay=0` de la 4.20 es **INFERENCIA** desde la 3.60 + el userland compartido; el emulador lo confirma en
  su propio `.bss+0x68`, no en la cámara 4.20.
* La comparación cámara/emulador del anillo se hace por **posición relativa** de las líneas y por deltas
  contra `ACT_ALL`; los absolutos no se alinean (arranque distinto, tema 41 §1.3).
* Mi corrida tiene **un solo** ciclo útil y no llegó a `SUS_ERROR`: no dice nada sobre la cola del apagado.
* El `.bss+0x68` leído como byte y `+0x70` como palabra sigue la forma de `tsk_entry_2nd`; si una versión del
  módulo cambiara el orden de sus campos, la firma de §2.2 dejaría de casar (la sonda lo detecta y vuelve a
  barrer, no inventa).

---

## 6. Ficheros y comprobaciones

| Fichero | Qué |
|---|---|
| `reports/emu-wbi-100/tema-49-orden-liro.md` | este informe |
| `scripts/emu/maquina/experimental/149-sonda-orden-liro.patch` | sonda de solo lectura del handshake de liro (nueva) |
| `tests/test_emu_wbi_49_orden_liro.py` | 4 casos: bytes de liro/upm, `delay=0` de la cámara, orden invertido en el emulador y sonda aplicable/solo lectura |
| `~/.cache/a6000-emu/ag49/t49/run1/` | evidencia de la corrida (anillos, klog, ventanas de RAM) |

```
.venv/bin/python -m pytest tests/test_emu_wbi_49_orden_liro.py -q     # 4 passed
cd $HOME/.cache/a6000-emu/ag49/canon49b && patch -p1 --dry-run --fuzz=0 \
  < …/scripts/emu/maquina/experimental/149-sonda-orden-liro.patch      # checking file … (0 rechazos)
```
