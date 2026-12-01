# Tema 52 — Por qué la cámara no despacha «Liro Start» con la WBI 4.11 y sí con la 4.20

| | |
|---|---|
| Caso | EMU-WBI-100 / CAM-418 · emulador G22 bajo QEMU + estático, **sin cámara** |
| Fecha | 01-12-2026 |
| Estado | **NO CERRADO (medido)**: la puerta del despacho está localizada en `liro.ko`, pero **ninguna palabra del sellado la habilita**. El emulador despacha «Liro Start» con **cualquier** WBI, incluida la genuina de la cámara (medido aquí), así que el criterio 1 no se cierra con un modelo fiel: falla el **camino de reanudación del arnés** (una oleada de despacho durante el *resume* de PM que ninguna de las dos cámaras tiene) |
| Parche | `scripts/emu/maquina/experimental/152-avcam-despacho-sonda.patch` (sonda **de solo lectura**, opt-in `A6K_AVCAM_INST=1`; fuera de `orden.txt`: lo numera el integrador) |
| Test | `tests/test_emu_wbi_52_despacho_liro.py` (5 casos, 36 s, sin QEMU) |
| Árbol | `$HOME/.cache/a6000-emu/ag52` (COW de `ag51`: `orden.txt` + `151`; `ninja -j2`, un QEMU, muerto por PID) |
| Evidencia | `$HOME/.cache/a6000-emu/ag52/t52/{n412lista.nand,ev/sonda411/{bt.txt,klog.txt,vm/qemu.log}}` |
| Cámara | **no se ha tocado**; sin commits, sin `docs/PENDIENTES.md`, sin `tablero.md` |

Etiquetas: **MEDIDO** · **VERIFICADO EN BYTES** · **INFERENCIA** · **HIPÓTESIS**.

---

## 0. Respuesta corta

1. **La decisión de despachar la fila 0x41 está en `liro.ko`**, no en una tabla de bits: `tsk_thread_helper`
   (0x23d0) llama a la entrada de la fila (`ldr r3,[r4,#0x4c]` / `ldr r0,[r4,#0x48]` / `blx r3`, 0x247c)
   cuando esa fila queda corriente para su id; los tres campos que mira son **`+0x00` estado, `+0x08` (pasa a
   `0x10` al dormir) y `+0x8C` activación pendiente**, y la activación la pide av-cam (`act_tsk`/`sta_tsk`/`wup_tsk`)
   por la tabla `udif_liro`. **VERIFICADO EN BYTES** (`llvm-objdump`, `.symtab` del `.ko`), §1.
2. **Esa puerta está igual en las dos WBI**: las 113 filas de `0x43FD144C` (respaldadas en `cp_backup`) valen
   `(estado 2, tst 0x10, act 0)` en **las 113**, y la fila 0x41 `0x43FD35D0` es idéntica salvo punteros del
   *allocator*. **MEDIDO** §2.
3. **Lo único que separa un sellado del PC de uno de la cámara** son **16 celdas de sesión**
   (`0x43FB0314 + 0x1020·i` y `0x4402E214 + 0x1020·i`): **0** en la 4.11 de la cámara, ids `0x14…0x1B` con
   cuenta 1 en 4.19 y 4.20 (sellados del PC). **MEDIDO** §2.3. Pero **no deciden**: el emulador despacha con la
   WBI genuina de la cámara (§3).
4. **La causa medida es otra y no es del sellado**: con la WBI genuina de la cámara el emulador imprime
   `LC start.` + `0x13` + `0x1d` + `SUS_ERROR` (cadena completa), y la sonda fecha el despacho de la fila 0x41
   **a 3 659 ms** (estado `2→1→2`), es decir **durante el *resume* de PM**, mientras que la cámara 4.20 lo hace
   en `ACT_ALL`+1 474 ms (por petición de la app) y la 4.11 **nunca**. **MEDIDO** §3.
5. **Criterio de cierre: la mitad de la 4.20 sí, la de la 4.11 no.** 4.20 reproduce (`0x13`/`0x1d`/`SUS_ERROR`);
   4.11 **no** se puede hacer no-reproducir con un modelo fiel porque el invitado se comporta igual con las dos
   WBI: lo que sobra es una **oleada de despacho del arnés** (pendiente `T52-1`, §5).

## 1. La puerta del despacho, en `liro.ko` (VERIFICADO EN BYTES)

`liro.ko` `7b108680…` (core `0x3F416000`) lleva **todo** el μITRON (342 símbolos: `act_tsk`, `sta_tsk`,
`wup_tsk`, `tsk_thread_helper`, `ltron_sched_hook`, `os_prepare_schedule`, …). Cada tarea es un kthread
`liro-kliro_<id>` y la fila de av-cam es su TCB:

| VA | qué |
|---|---|
| `0x23D0` | `tsk_thread_helper`: `os_set_thread_register(row)`, `os_set_tid(row+0x18)`, `os_prepare_schedule`, **`ldr r6,[r4,#0x8c]` (24ec) y si ≠0 `wake_up_process`** (activación pendiente), y **`ldr r3,[r4,#0x4c]` / `ldr r0,[r4,#0x48]` / `blx r3` (247c-2484): corre la entrada de la fila** |
| `0x24E0` | `mov r3,#16` / `str r3,[r4,#0x8]` (24e4): al dormir deja `+0x08 = 0x10` |
| `0x1F50` | `ltron_sched_hook+0x24`: el conmutador que llama `tsk_thread_helper` con la fila en `r1` |
| `0xB4C` | `dfl_tsk_entry`: `ldm r0,{r6,r7}` + `blx r6` (por eso las 113 filas pueden tener PC `tsk_thread_helper+0`) |
| `0x8F4` | `thread_resume`: `blx [[ctrl+0x2c]+0x1c]` = la entrada `entry_resume` de av-cam (`0x43541078`) |
| `0xE8` | `liro_resume`: escribe `[ctrl+0x28]=1` (**hubo recarga**) y hace `memcpy` de `ft_backup`/`cp_backup` cuando `pm_get_state()==4 && pm_is_mem_alive()==0` |

⇒ **no hay bitmap ni booleano «LC suspendido»**: la fila 0x41 corre cuando la despiertan y queda corriente;
la habilitación la pide av-cam desde su propia secuencia de arranque. **INFERENCIA** (del código).

## 2. Comparación 4.11 / 4.20 en bytes

### 2.1 Las 113 filas (de `cp_backup`, VA `0x43F430D9`…`0x4409CE00`)

| qué | 4.11 (cámara) | 4.20 (PC) | ¿difiere? |
|---|---|---|---|
| filas | 113 | 113 | no |
| `+0x00` estado | `2` en las 113 | `2` en las 113 | no |
| `+0x08` tst | `0x10` en las 113 | `0x10` en las 113 | no |
| `+0x8C` activación pendiente | `0` en las 113 | `0` en las 113 | no |
| fila 0x41 (`0x43FD35D0`) completa | `id 0x41, prio 7, entrada 0x43787F79, pila 0x1000, ctx 0x3F4183D0/0x3F4183F8` | **lo mismo** | no (sólo `+0x14/+0x64/+0x6c/+0x7c..+0x84`, punteros) |

### 2.2 El objeto de espera

`[fila+0x14]` = el `task_struct` del kthread; su contenido es idéntico en las dos (`state=2`, misma pila de
kernel desplazada por el *allocator*). **MEDIDO**.

### 2.3 Las 16 celdas de sesión — **lo único que separa los sellados**

| VA | 4.11 cámara | 4.20 PC | 4.19 PC |
|---|---|---|---|
| `0x43FB0314 + 0x1020·i`, `i=0…7` | **0** ×8 | ids `0x16 0x18 0x19 0x1A 0x1B 0x14 0x15 0x17` | ídem 4.20 |
| `0x4402E214 + 0x1020·i` (copia) | **0** ×8 | los mismos ids (cuenta 1 al lado) | ídem 4.20 |

`cp_backup` completo: **18 257 de 354 121** palabras alineadas distintas (5,2 %), y de ellas **sólo 49** con
los dos valores pequeños: éstas son las que separan. **MEDIDO** (`audita_wbi.liro` + `diff_ram.Imagen`).

## 3. La prueba que faltaba: la WBI **genuina** de la cámara en el emulador

El árbol no tenía ninguna NAND que reanudara con la 4.11 genuina, así que se construyó con el paquete que la
lleva (`build/wbi_propio/lista-412/package-4.12`: 4.11 + WBI de la cámara, celdas = 0, comprobado):

```
A6000_COMPLETO=~/.cache/a6000-emu/ag52 python3 scripts/emu/completa.py nand \
    build/wbi_propio/lista-412/firmware.tar $A6000_COMPLETO/t52/n412lista.nand
A6K_AVCAM_INST=1 … completa.py registro …/n412lista.nand …/t52/ev/sonda411 --segundos 40
```

| # | instante | **cámara 4.11** `…reanudacion-normal` | **cámara 4.20** `…0001-211628` | **emulador 4.20** (tema 51) | **emulador 4.11 genuina** (aquí) |
|---|---|---|---|---|---|
| 1 | estado sellado de la fila 0x41 | `(2, 0x10, 0)`, celdas **0** | `(2, 0x10, 0)`, celdas ids `0x14…0x1B` | igual que 4.20 | igual que 4.11 |
| 2 | `[LIRO] liro resume (WBI)` + `cp_backup` memcpy | sí (`kl`) | sí (`kl.txt:100-102`) | sí (`klog.txt:100-102`) | **sí** (`klog.txt:100-102`) |
| 3 | `entry_resume:43541078(1)` | 13,2 ms | **13,2 ms** | **94,5 ms** | **94,5 ms** |
| 4 | **despacho de la fila 0x41** | **no** (0 marcas) | sí, `ACT_ALL`+1 474 ms (app) | sí, **durante el resume** (+100 ms de `liroapp`) | **sí, 3 659 ms** (sonda: `estado 2→1`, y vuelve a `2` a 6 888 ms) |
| 5 | `LC start.` | **no** (0 en `boottime.txt`) | 4 926,595 | 3 250,003 | **sí** (bt.txt:115) |
| 6 | `add_off_factor: 0x13` | **no** | 4 962,722 (+36,13) | 3 408,990 (+158,99) | **sí** (bt.txt:119) |
| 7 | `0x1d` / `SUS_ERROR` | **no** | 5 790,3 | 6 211,1 | **sí** (bt.txt:338-339) |

**Veredicto de §3**: con el estado de la 4.11 en bytes (celdas = 0, filas = 2/0x10/0) el emulador **también**
despacha y **también** falla. Luego **la palabra del sellado no decide** y el modelo del sub-micro (`151`) no es
la pieza que falta: sobra una oleada de despacho que ninguna cámara tiene (§4).

## 4. Dónde está de verdad la diferencia

* Las dos cámaras llaman a `entry_resume` **y vuelven en 13 ms**; el emulador tarda **94 ms** y en ese tiempo la
  fila 0x41 pasa `2→1` (corre) — el invitado hace trabajo de más en el *resume*. **MEDIDO** (§3 fila 3-4).
* La cámara 4.20 sólo despacha **cuando la app activa** (`ACT_ALL`+1,47 s); la 4.11 no despacha en 15,8 s (su
  captura, 707 líneas, acaba con el `0x7` de la palanca). En el emulador hay **dos** oleadas: la del *resume*
  (3,6 s) y la de la app (17,2 s, sonda con `act=0x4db07da0`). La primera es la que no existe en la cámara.
* Consecuencia: mientras el arnés despierte el mundo de av-cam durante el *resume*, **cualquier** WBI fiel hará
  fallar a la 4.11 en el emulador y no en la cámara (es el mismo `AV-CAM-START` de los temas 47/48/49).

## 5. Qué queda

* **`T52-1`** (BLOQUEANTE del criterio 1): quitar la oleada de despacho del *resume*. Cierre: una corrida con la
  WBI 4.11 (`n412lista.nand`) en la que `entry_resume` dure ~13 ms, la sonda **no** vea la fila 0x41 en `1`
  antes de `ACT_ALL`, el anillo no traiga `LC start.` y no haya `0x13`/`SUS_ERROR`; y su pareja con 4.20 que sí
  los traiga. Punto de partida medido: el `memcpy` de `cp_backup` y la entrada `entry_resume` son idénticos en
  las tres máquinas, así que la diferencia está en lo que la cámara **no** reanuda (kthreads/carril) y el arnés sí.
* **`T52-2`**: identificar la estructura de las 16 celdas (`0x1020` = pila de 0x1000 + 0x20 de cabecera). Hoy
  sólo se sabe lo medido: existen, son 8+8, llevan id de tarea y cuenta, y **sólo** aparecen en sellados del PC.
* El parche `152` es una **sonda**: no cambia ni un byte del invitado y sin `A6K_AVCAM_INST=1` no crea timer.

## 6. Ficheros y comprobaciones

| Fichero | Qué |
|---|---|
| `reports/emu-wbi-100/tema-52-despacho-liro.md` | este informe |
| `scripts/emu/maquina/experimental/152-avcam-despacho-sonda.patch` | sonda de solo lectura del despacho de la fila 0x41 (nueva) |
| `tests/test_emu_wbi_52_despacho_liro.py` | 5 casos: bytes del despacho en `liro.ko`, filas iguales en las dos WBI, 16 celdas, capturas de la cámara, parche opt-in |

```
.venv/bin/python -m pytest tests/test_emu_wbi_52_despacho_liro.py -q           # 5 passed in 35,79s
cc ~/.cache/a6000-emu/ag52/a6000-qemu/qemu/build && NINJAFLAGS=-j2 ninja qemu-system-arm   # 3/3, sin avisos
grep 'av-cam t=' ~/.cache/a6000-emu/ag52/t52/ev/sonda411/vm/qemu.log          # 7 líneas, la 1.ª a 3 659 ms
```
