# Tema 47 — Por qué av-cam arranca en la cámara con la WBI 4.20 y no con la 4.11 (y cómo hacer que el emulador lo haga igual)

| | |
|---|---|
| Caso | EMU-WBI-100 / CAM-418 · emulador G22 bajo QEMU (medido) + estático, sin cámara |
| Fecha | 01-12-2026 |
| Estado | **PARCIAL — paso 1 cerrado**: el emulador **sí** crea y ejecuta av-cam al reanudar, pero **en la fase equivocada** (1,27 s *antes* de `ACT_ALL`; la cámara, 1,47 s *después*). Falta el paso 2 (marca en el sellado) y el 3 (primera publicación de `0x2802DF/E0`) |
| Parche | ninguno propio todavía (`147-*` reservado, reservado para el paso 3) |
| Árbol | `$HOME/.cache/a6000-emu/ag47` (copia COW de `completo`) |
| Evidencia | `$HOME/.cache/a6000-emu/ag47/t47/paso1/{ram.bin,bt.bin,kl.bin,qemu.log}`; NAND `…/t47/n420.nand` (4.20 sellada en el PC, la del tema 45) |
| Cámara | **no se ha tocado** |

Etiquetas: **MEDIDO** (ejecutado/leído, con ruta y línea) · **VERIFICADO EN BYTES** · **INFERENCIA** · **HIPÓTESIS**.

---

## 0. Respuesta corta (paso 1)

1. **av-cam no es un proceso de Linux y nunca lo será**: no hay ningún `comm` «av-cam» en la cámara ni en
   el emulador. av-cam **son los kthreads de `liro.ko`**: `liro-kliro_N`, uno por tarea del ORIL, con el
   código y los datos del ORIL en el carril `0x434C0000–0x44141000`. **MEDIDO** aquí y en las dos WBI.
2. **El emulador sí arranca av-cam**: la imagen está cargada y es **byte a byte** la de `av-cam.bin`, y tres
   kthreads tienen el PC **dentro del carril** en el volcado. No falta ningún proceso: falta la **fase**.
3. **La diferencia medida es de orden, no de existencia**: el emulador imprime `LC start.` a los
   **+170 ms** de `liroapp resume end` (≈3,26 s) y **1,27 s ANTES** de `ACT_ALL` (4,53 s); la cámara, con
   la 4.20, lo imprime **+1,47 s DESPUÉS** de `ACT_ALL` (tema 42) y con la 4.11 no lo imprime nunca.

## 1. Montaje y límites (para que el paso 1 sea reproducible)

- NAND: `…/ag47/t47/n420.nand` = copia COW de `ag45/t45/n420.nand` (WBI 4.20 sellada en el PC). No se
  rehízo la escalera.
- QEMU: **el binario de `ag45`** (`…/ag45/a6000-qemu/qemu/build/qemu-system-arm`, 02:42), porque el de
  `completo` (30-11 02:56) **no tiene el parche 145** y **se queda parado** en
  `WBI partition[5]: id=2 …` (0,88 s de kernel, CPU al 5 %, sin `ACT_ALL`). **MEDIDO**, dos corridas.
  Límite declarado: mi árbol todavía no ha recompilado el árbol completo (ver §4).
- `provision/a6kcopy` recompilado aquí (`build-a6kcopy.sh`, ya con `-bkchk`) y `loader.cpio`
  **rehecho con `loader.sh`** (`mkinitramfs.py provision/loader.cpio loader.sh`, 3 980 800 B, idéntico en
  tamaño al de `ag45`). Con `init.sh` por error el invitado **no arranca** (se queda en el cargador).
- Un solo QEMU, `nice -n 10`, `free -m` ≥ 2 500 antes de arrancar, muerto por PID.
- `qemu.log` de esta corrida: **dos reinicios del WDT**
  (`watchdog expired at 9368 ms` … `at 40622 ms`), de ahí los **dos ciclos** del anillo. Es un defecto del
  arnés, ajeno a este tema; el volcado se tomó tras el 2.º `APP_ON`.

## 2. Medidas (MEDIDO, `t47/paso1`)

### 2.1 La tarea de av-cam existe: son los `liro-kliro_N`

| qué | emulador (volcado en `APP_ON`) | cámara 4.11 (WBI) | cámara 4.20 (WBI) |
|---|---|---|---|
| tareas totales | **467** | 406 | 409 |
| `liro-kliro_N` | **112** (N = 2…127) | 113 (1…127) | 113 (1…127) |
| `comm` con «av-cam» | **0** | 0 | 0 |
| `comm` del userland de la app | `CAMUSER_CAMLIRO`×2, `CAMUSER_CAMMANA`, `CAMUSER_CAMPOST`, `CAMUSER_CAM_CAP`, `CAMUSER_OBJCAME`, `ObjCameraAgent`, `CAMERA On Deman`, `ScalarHapiCam`, `cam_agentmain_o` (mm `0x4d163600`) | las mismas | las mismas |

El único hueco es `liro-kliro_1` (no existe en el emulador; sí en las dos WBI). **Abierto**: si es la tarea
«Liro Start» o la de arbitraje, es candidato directo al `0x13`; se cierra mirando su `threadfn`
(`[st+0x1c]`… y el `bl` de `kthread_create` en `liro.ko`).

### 2.2 La imagen está cargada y es la de la cámara (VERIFICADO EN BYTES sobre la RAM viva)

| VA (=PA−0x40000000) | RAM del emulador | `av-cam.bin` |
|---|---|---|
| `0x43541000` | `0a0000ea 4f52494c 04000000 …` (`ORIL`) | idéntico |
| `0x43541058` | `f05f2de9 f27d00fa f05fbde8 1eff2fe1` | idéntico |
| `0x43CA7727` | `4c432073746172742e20` = `"LC start. "` | idéntico |
| `0x43CA1748` | `"[CAMERA_MAIN]: Liro Start"` | idéntico |

### 2.3 Quién ejecuta av-cam: kthreads con el PC dentro del carril

**MEDIDO** en el volcado: tres `liro-kliro_N` con `thread_info.cpu_context.pc` (st+0x1c+0x24) en el carril,

| comm | estado | PC | pila del kernel |
|---|---|---|---|
| `liro-kliro_56` | S | `0x43561273` | `__schedule ← schedule ← schedule_timeout ← (módulo 0x3f04c37c)` |
| `liro-kliro_54` | S | `0x43561273` | `__schedule ← schedule ← (mód. 0x3f04c368) ← (mód. 0x3f416a00)` |
| `liro-kliro_61` | **R** | `0x43F35194` | `__schedule` (página de ceros: PC soterrado, sin símbolo) |

`0x43561273` es el retorno del `blx r3` de `0x43561270` (llamada virtual `[obj+0x1e0]`): el kthread estaba
**dentro de una llamada de av-cam**, no en la cola. **INFERENCIA**: el ORIL no programa tareas en un
`task_struct` propio; usa un kthread de Linux por tarea y despacha por vtable, así que «¿quién arranca
av-cam?» es «¿quién despierta/crea ese kthread?», no «¿quién hace `fork`?».

Reparto de los 112 (mismo volcado): 49 en `S` esperando en un `wait` de módulo (`0x3f04c368`), 34 en `D`
en `liro+0x3fafc8`, 11 en `D` en `liro+0x2460` (la entrada de espera que también sale en las dos WBI:
`liro+0xbac ← liro+0x2460`), 5 en `D` en `liro+0x8f5c`, 3 `R`, 2 `?`.

Los hilos del userland (`CAMUSER_CAMLIRO` y compañía) están **todos** en `futex_wait ← do_futex` dentro
del `mm` de `im.elf`: esperan una **condición/mensaje**, no un fichero ni un dispositivo. Es coherente con
que el disparo sea una propiedad/estado de la app y no una `read()`.

### 2.4 La fase sí está mal (anillo `boottime`, MEDIDO)

| instante (ms) | ciclo 1 | ciclo 2 |
|---|---|---|
| `LIRO resume start` | 3 087,2 | 3 431,0 |
| `liroapp resume start` / `wait` | 3 090,2 / 3 090,4 | 3 434,2 / 3 434,3 |
| `liro thread_resume start/end` | 3 090,5 / 3 170,9 | 3 434,4 / 3 519,5 |
| `liroapp resume end` | 3 182,6 | 3 532,0 |
| **`LC start.`** | **3 257,7** | **3 621,5** |
| `EV OFF IM_RES_CMP -> ACT_ALL` | **4 531,5** | **4 626,8** |
| `act_cmp: 155` / `f8` / `APP_ON` | 5 474,5 / 5 660,0 / 5 660,8 | — |
| `add_off_factor` | **ninguno** | **ninguno** |

- Emulador: `LC start.` = `liroapp resume end` **+75,1 / +89,5 ms**; y **−1 273,8 ms** respecto de `ACT_ALL`.
- Cámara 4.20 (tema 42): `LC start.` = `ACT_ALL` **+1 474,0 ms**, `+36,1 ms` antes del `0x13`.
- Cámara 4.11 (tema 42/43): **0** `LC start.` y **0** `add_off_factor`.

**Conclusión del paso 1**: no falta el proceso; falta el **estado que hace que el *resume* no reinicie
av-cam**. En el emulador el arranque de av-cam ocurre **dentro** de `liro_resume` (justo después de
`liroapp resume end`); en la cámara espera a la activación de la app. Es exactamente la puerta del tema 43
(`liro_resume` recarga la imagen si `pm_get_state()==4 && pm_is_mem_alive()==0`): **HIPÓTESIS** heredada,
ahora con una medida a favor — el emulador **recarga** (la imagen aparece intacta y con el PC en el carril
a los 170 ms) y la cámara 4.11 **no**.

## 3. Paso 2 (siguiente, sin cámara): dónde está la marca

Ya medido y descartado en esta sesión, con las dos WBI:

- **La tabla de tareas de Linux no lleva la marca**: 113 `liro-kliro_N` **con los mismos nombres** en 4.11 y
  4.20, y **todos** con la **misma** cadena de congelación (`__schedule+0x370 ← schedule+0x98 ← liro+0xbac
  ← liro+0x2460 ← kthread+…`). **MEDIDO** (`audita_wbi.tareas` + `hilos_wbi` sobre `part00..07.bin` y sobre
  `firmware_packed.dat`). Reproducción: cargar cada WBI con `diff_ram.carga`+`Imagen`, recorrer
  `audita_wbi.tareas(r)` y desenrollar `thread_info` (fp en `st+0x1c`+0x18, pc en `+0x24`) como hace
  `hilos_wbi.hilo`.
- **El carril de av-cam no se sella** (tema 43, `ORIL` = 0 hits) y sus páginas de código tampoco aparecen
  en ninguna de las dos WBI (búsqueda de 4 KiB exactos: `0x43541000`/`0x43542000`/`0x43A3A000`/`0x43CA7000`
  = **0 hits** en ambas). Luego la marca **no está en el sellado como imagen**; si está, está como **estado**
  de `liro.ko`/`upm.ko`/`im.elf` (`.data`, montón del kernel).
- Los cuatro candidatos ya conocidos son `upm.ko:.data` (tema 9 §6: `g_bf+0x8` = 0 vs 3, `g_bf+0x14` =
  `0x043f0001` vs `0x04170001`, `g_ps+0x8`, `.data+0x68c`) y `upm.ko` **es quien escribe `/proc/liro/start`**
  (la cadena aparece en `upm.ko` y en `liro.ko`; **VERIFICADO** con `grep -l`).

**Siguiente concreto**: desensamblar en `upm.ko` el escritor de `/proc/liro/start` (xref de la cadena) y ver
qué condición lo rodea; si compara contra `g_bf+0x8`/`g_bf+0x14`, el diff de sellado es reponer los valores
de la cámara (3 / `0x04170001`) en `injerta_bateria.py`, tal como pide el encargo.

## 4. Abierto

- **T47-1** (bloqueante del paso 3): mi árbol **no ha recompilado** QEMU. `ninja` falla porque el
  `build.ninja` heredado por la copia COW apunta a `…/completo/…` y a un `hw/arm/a6k_traza.h` que solo
  existe ya en `ag47` (`qemu/include/hw/arm/a6k_traza.h`). Cierre: `rm -rf qemu/build` + `../configure` +
  `ninja qemu-system-arm` **en ag47** (≈30 min a `-j2`) y repetir §2 con el binario propio.
- **T47-2**: el hueco `liro-kliro_1` del emulador (§2.1).
- **T47-3**: dos reinicios del WDT por corrida (§1), que duplican los ciclos del anillo y complican la
  comparación por `t` (tema 41 §1.3).
- Ningún cambio en `orden.txt`, `montar.sh`, `docs/PENDIENTES.md` ni `tablero.md`. Sin commits.
