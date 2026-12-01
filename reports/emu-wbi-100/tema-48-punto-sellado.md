# Tema 48 — ¿En qué punto del arranque de av-cam se selló cada WBI?

| | |
|---|---|
| Caso | EMU-WBI-100 / CAM-418 · emulador G22 bajo QEMU |
| Fecha | 01-12-2026 |
| Estado | **cerrado**: las dos WBI sellan **el mismo punto** de av-cam ⇒ la hipótesis del punto de sellado **cae** (§5) |
| Test | `tests/test_emu_wbi_48_punto_sellado.py` (5 casos, 23 s, sin QEMU) |
| Parche | ninguno de máquina; el criterio de sellado va como **diff** en §6 (no aplicado) |
| Fuentes | WBI 4.20 `build/wbi_propio/cfw-420-sellada-pc-a5/package-4.20/firmware_packed.dat`; WBI 4.11 `analysis/camera-dumps/20261128-411-wbi1/part00..07.bin`; `analysis/rea-independent/input/av-cam.bin`; `analysis/camera-extract/usr/kmod/liro.ko` |
| Relacionados | `tema-42-avcam-lc.md` (quién imprime `LC start.`), `tema-43-flag-lc.md` (la puerta de la recarga), `tema-41-cronologia.md` (36 ms), `correcciones.md` C-1 |

Etiquetas: **MEDIDO** (leído en una captura real, con ruta/dirección), **VERIFICADO EN BYTES** (fichero/instrucción),
**INFERENCIA** (deducido del código), **HIPÓTESIS** (a probar y cómo). Sin cámara, sin SWD, sin flasheo, **sin QEMU**.

---

## 0. Respuesta corta

1. **La tarea de av-cam no es un proceso: son 113 tareas μITRON y cada una es un kthread de Linux**
   `liro-kliro_<id>`. La tabla está en el `.data` de av-cam, **113 filas de 0x9C B** desde **0x43FD144C**,
   encadenadas por su propio puntero (+0x3C). **MEDIDO**: biyección exacta 113 ↔ 113 con los kthreads de las
   dos WBI (la pila de 8 KiB de cada kthread guarda el puntero a su fila, así que el mapa id↔comm es medido,
   no deducido).
2. **«Liro Start» es la tarea id 0x41, fila 55 = 0x43FD35D0** (entrada `0x43787F79`, prioridad 7, pila
   `0x1000`). **Corrección al tema 43**: su «fila de tarea `0x43FD361C`» es el **campo +0x4C de esa fila**
   (la dirección de la *entrada*), no una fila aparte; la fila empieza 0x4C antes y no la referencia nadie.
3. **Las dos WBI sellan el mismo punto** (**MEDIDO**, tabla §3): las 113 tareas están en estado `D`
   (`0x2`), PC del kernel **`__schedule+0x370`** (`0x40287CD8`), cadena
   `__schedule+0x370 ← schedule+0x98 ← tsk_thread_helper+0x90 (0x3F418460) ← dfl_tsk_entry+0x60 (0x3F416BAC)`,
   y el contexto guardado en su fila es **PC `tsk_thread_helper+0x0` (0x3F4183D0) / LR `tsk_thread_helper+0x28`
   (0x3F4183F8)**, idéntico en las dos. Sólo cambian direcciones que mueve el *allocator* del kernel.
4. **Ninguna palabra sellada apunta a «Liro Start», a la emisora de `LC start.` ni a su llamante**
   (**MEDIDO**: 0 apariciones de `0x43787F78`, `0x437C1468`, `0x437881BE` en las 113 pilas de 8 KiB y en el
   respaldo `cp_backup` de av-cam; 945 palabras de rango av-cam en las pilas, todas datos/argumentos o el
   puntero a la propia fila). El `ft_backup` (encabezado de av-cam, 836 B en `0x435410D8`) es **bit a bit
   igual** en las dos (`sha256 e0a3f638…`).
5. **Veredicto**: no hay punto de sellado distinto; la diferencia 4.11/4.20 está **después** de la
   restauración. Se pasa a la explicación siguiente (§5), que es la del tema 43 (la puerta de la recarga).

---

## 1. Dónde vive «Liro Start» (estático, av-cam.bin)

**VERIFICADO EN BYTES** en `av-cam.bin` (VA = `0x43541000` + offset):

| qué | valor |
|---|---|
| tabla de tareas μITRON | `0x43FD144C`, **113 filas de 0x9C B** (última `0x43FD588C`) |
| identidad de fila | `[fila+0x3C] == fila+0x3C` (puntero a sí misma; es lo que cierra la tabla) |
| id / prioridad | `+0x18` / `+0x1C` (ids **1…0x7F**, 113 valores, **no contiguos**) |
| entrada de la tarea | `+0x4C` (puntero Thumb al código de av-cam; las 113 caen en `0x43541000–0x43F430D9`) |
| pila de la tarea | `+0x54` = `0x1000` |
| «Liro Start» | **id 0x41, fila 55 = `0x43FD35D0`**: `+0x4C = 0x43787F79`, `+0x50 = 7`, `+0x54 = 0x1000`, `+0x5C = 2` |

El `0x43FD361C` del tema 43 = `0x43FD35D0 + 0x4C`: es **el campo entrada**, y el recuento de referencias a esa
dirección en toda la imagen es **0** (igual que midió el tema 43), por eso nunca fue una fila: la tabla se
recorre por sesgo. En el `.data` de av-cam hay además una **copia** de esa misma ficha en `0x44051518`
(`{0x43FD360C, 0x43FD360C, 0x43787F79, 7, 0x1000, 2}`), idéntica en las dos WBI.

## 2. Cada tarea μITRON es un kthread `liro-kliro_<id>` (MEDIDO)

En las dos WBI hay **113** kthreads `liro-kliro_<id>` + **1** `liro-RESUME` (114 tareas `liro*`). La pila de
kernel de cada kthread contiene un puntero a **su** fila (+0x3C de la fila), y el campo id de esa fila coincide
con el `<id>` del `comm` en los 113 casos de las dos instantáneas (**biyección exacta**, sin heurísticas).
`liro.ko` (`analysis/camera-extract/usr/kmod/liro.ko`, core `0x3F416000`) nombra el resto:

| VA | símbolo | papel |
|---|---|---|
| `0x3F416B4C` | `dfl_tsk_entry` | `threadfn` del kthread: `ldm r0,{r6,r7}` (entrada, arg) y `blx r6` (**0xB A8**) → corre el código de av-cam |
| `0x3F4183D0` | `tsk_thread_helper+0x0` | destino al que se reanuda cada tarea |
| `0x3F4183F8` | `tsk_thread_helper+0x28` | LR con que se reanuda |
| `0x3F418460` | `tsk_thread_helper+0x90` | donde se duerme (`bl schedule`) |

**INFERENCIA**: av-cam no corre en el espacio de usuario de un proceso sino **en los kthreads de `liro.ko`**;
por eso no hay «registros de usuario» que comparar (`mm = 0`; el hueco de `pt_regs` no es un marco real —
vale la dirección de la propia pila). El «contexto de usuario» de av-cam es su capa μITRON, y su PC/SP viven
en la fila (`+0x60…+0x8C`) y en `cp_backup`, no en `pt_regs`.

## 3. Las dos WBI, tarea por tarea (MEDIDO)

`cp_backup` de av-cam = respaldo que `liro_suspend` deja en el montón del kernel y que **sí viaja** en la WBI
(VA `0x43F430D9–0x4409CE00`, sólo `.data/.bss`; el código no se respalda). De ahí salen las 113 filas:

| qué | WBI 4.20 (PC) | WBI 4.11 (cámara) | ¿difiere? |
|---|---|---|---|
| nº de kthreads `liro-kliro_*` | 113 | 113 | no |
| kthreads ↔ filas (id del `comm` = id de la fila) | 113/113 | 113/113 | no |
| estado de las 113 tareas | `0x2` (D) | `0x2` (D) | no |
| PC del kernel | `__schedule+0x370` (`0x40287CD8`) en las 113 | idem | no |
| SP del kernel | p. ej. `0x4ccc1f68` (mueve el allocator) | `0x4ced0f68` | sí, mecánico |
| cadena de marcos | `schedule+0x98 ← tsk_thread_helper+0x90 ← dfl_tsk_entry+0x60` | idem | no |
| contexto guardado en la fila (`+0x68`/`+0x88`) | `0x3F4183D0` / `0x3F4183F8` en las 113 | idem | no |
| id / prioridad / entrada / pila de la fila | 113 valores | **los mismos 113** | no |
| `liro-RESUME` | existe, `D`, `__schedule+0x370` | igual | no |
| «Liro Start» (id 0x41) | fila `0x43FD35D0`, ctx `0x3F4183D0`/`0x3F4183F8` | idem | **no** |
| palabras de rango av-cam en las pilas de 8 KiB | 945 | 949 | sí, **datos/argumentos** (51 de 113 tareas con el mismo conjunto) |
| `cp_backup` palabra a palabra | — | — | 18 390 de 354 121 (5,2 %): punteros del kernel/vmalloc que el allocator coloca en otro sitio |
| `ft_backup` (`0x435410D8`, 836 B) | `sha256 e0a3f638…` | **el mismo** | no |

**Lo que esto significa**: en las dos instantáneas la LIRO VM está **ociosa** y las 113 tareas están *paradas
en el mismo sitio de `liro.ko`*, esperando a que las despierte un evento. La «diferencia de punto de sellado»
que pedía el encargo no existe: no es que la 4.20 se sellara dentro de `Liro Start` y la 4.11 después.

## 4. ¿Cae algún PC dentro de «Liro Start» o del emisor de `LC start.`? No (MEDIDO)

* `0x43787F78` (cuerpo de la tarea), `0x437C1468` (imprime `LC start.`) y `0x437881BE` (su única `bl`):
  **0 apariciones** en las 113 pilas de 8 KiB de las dos WBI y **0** en los dos `cp_backup`.
* Sólo aparece la **entrada** `0x43787F79` y en el sitio esperado: el campo `+0x4C` de la fila
  (`0x43FD361C`) y su copia en `0x44051518`. Un puntero de entrada no dice *por dónde iba* la tarea.
* El único PC/LR de la capa μITRON que viaja es `tsk_thread_helper+0x0/+0x28` (liro.ko) en las 113 filas:
  **idéntico** en las dos capturas.

## 5. Veredicto y explicación siguiente

**La hipótesis cae**: no hay «punto de sellado» distinto. Con la evidencia del tema 43 (las tres palabras de la
puerta valen lo mismo, `[0x403946BC]=0`, `[0x4037947C]=4`, `[0x400523A0]=2`), la diferencia 4.11/4.20 tiene que
estar **después** de restaurar, y la candidata que queda es la del tema 43: `liro_resume` recarga la imagen
(`pm_is_mem_alive()==0`) y eso hace que av-cam vuelva a correr su arranque — `Liro Start` → `LC start.` → 19.

Lo que **sí** añade este tema a esa explicación (**HIPÓTESIS**, con criterio de cierre abajo):

* **`H48-1`**: tras la recarga, ¿quién vuelve a *entrar* en `dfl_tsk_entry` (`blx r6`, `liro.ko 0xBA8`) y con
  qué `r0`? Si el arnés re-crea los kthreads (`kthread_create` desde `liro.ko`) en vez de reanudarlos, la tarea
  arranca **en su entrada** `0x43787F79` ⇒ `Liro Start` se ejecuta entero ⇒ `LC start.` (la cámara 4.11 no
  lo hace). Cierre sin cámara: `arrancar` + QMP y leer, tras `liro resume complete`, el `+0x68` de las 113
  filas: si vale `0x3F4183D0` y las tareas siguen `D`, se reanudaron; si aparecen PCs de av-cam o tareas `R`
  en `0x4378…`, se re-crearon/entraron de nuevo.
* **`H48-2`**: el modelo térmico del arnés no es la causa del *reenvío* de LC (tema 38: no hay publicación) y
  el `0x13` sólo se explica si LC se reinicia; los 36 ms de la cámara (tema 41/42) son la cota.

## 6. Criterio de corrección del sellado y diff propuesto (no aplicado)

**Criterio, con la evidencia de la cámara**: el sello **no debe esperar** a que av-cam termine nada (la cámara
sella con la VM ociosa y las 113 tareas paradas en `liro.ko`) y **no debe escribir ni inventar** estado de
av-cam. Lo que sí puede exigir `--sellada-pc` es **comprobar el punto**: si al sellar alguna tarea quedó dentro
de su entrada (PC o entrada en `0x43541000–0x43F430D9`, estado `R`), ese sello es de otro punto y hay que
rechazarlo, no «arreglarlo» esperando.

```diff
--- a/scripts/wbi/audita_wbi.py
+++ b/scripts/wbi/audita_wbi.py
@@ LIRO_FT, LIRO_CP = 0x3F41F6B0, 0x3F41F6B4                  # liro.ko .data: ft/cp_backup
+TABLA_AVCAM, FILA_AVCAM, N_AVCAM = 0x43FD144C, 0x9C, 113   # filas μITRON en el .data de av-cam
+CTX_AVCAM = (0x3F4183D0, 0x3F4183F8)                       # tsk_thread_helper+0x0 / +0x28 (liro.ko)
@@ def liro(r: Ram, z: ZonaModulos) -> dict:
         out[nombre] = {"va": hex(va), ...}
+    # tema 48: punto de sellado de cada tarea de av-cam, leído en el respaldo que sí viaja en la WBI.
+    # La cámara (4.11 y 4.20) lo deja en tsk_thread_helper: si no coincide, el sello es de otro punto.
+    cp, lo = out["cp_backup"]["_datos"], int(out["cp_backup"]["destino"].split("-")[0], 16)
+    out["punto_av_cam"] = {struct.unpack_from("<I", cp, TABLA_AVCAM + i * FILA_AVCAM - lo + 0x18)[0]:
+                           struct.unpack_from("<II", cp, TABLA_AVCAM + i * FILA_AVCAM - lo + 0x68)
+                           for i in range(N_AVCAM)}
     return out
--- a/scripts/gui/build_package_wbi_propio.py
+++ b/scripts/gui/build_package_wbi_propio.py
@@ def sellada_pc(bis_tar: Path, volcado: Path, out: Path, version: str) -> Path:
     a = A.audita(dat)
     fallos = A.fallos(a, None)
+    punto = a["liro"].get("punto_av_cam") or {}
+    fuera = [hex(k) for k, ctx in punto.items() if ctx != A.CTX_AVCAM]
+    if len(punto) != A.N_AVCAM or fuera:
+        fallos.append(f"av-cam sellado fuera del punto de la cámara ({len(punto)}/{A.N_AVCAM}): {fuera[:4]}")
```

*(El diff es la **forma** del criterio: `liro()` ya deja `cp_backup` en memoria y con su rango destino, así que
sólo hay que añadir el mapa `id → (pc, lr)` de las 113 filas —lo mismo que comprueba
`tests/test_emu_wbi_48_punto_sellado.py`— y una línea de rechazo en `sellada_pc`. Quien integre decide si el
rechazo va en `audita` o en el empaquetador; **no** lo he aplicado.)*

## 7. Abierto y riesgos

* **`T48-1`** (ABIERTO, `H48-1`): medir en el emulador el `+0x68`/`+0x88` de las 113 filas después de
  `liro resume complete`. Cierre: si valen `0x3F4183D0`/`0x3F4183F8` con las tareas en `D`, se reanudaron y la
  causa del `LC start.` hay que buscarla fuera de las tareas (eventos/`liro-RESUME`); si no, se re-crearon.
* **`T48-2`** (ABIERTO): `docs/PENDIENTES.md` no tiene fila del tema 48 (no la edito: la lleva el orquestador).
* **Riesgo**: el 5,2 % de palabras distintas en `cp_backup` es *estado que corre* (dos máquinas distintas), no
  un punto de sellado distinto; cualquier comparación byte a byte de av-cam entre cámaras saldrá en rojo por
  diseño. Comparar **sólo** la ficha de tarea (estado/id/prio/entrada/ctx) y el sitio de la pila del kernel.
* **Riesgo de lectura**: `liro()` necesita la zona de módulos por las tablas de `im.elf`; en una WBI sin
  `im.elf` sellado no hay `cp_backup` y este criterio no se puede aplicar (mejor rechazar que aprobar).

## 8. Comprobaciones

```
.venv/bin/python -m pytest tests/test_emu_wbi_48_punto_sellado.py -q     # 5 passed in 23,05s
python3 scripts/audit/check_order.py
.venv/bin/python -m pytest tests/test_order.py -q
.venv/bin/ruff check tests/test_emu_wbi_48_punto_sellado.py
.venv/bin/mypy tests/test_emu_wbi_48_punto_sellado.py
```
