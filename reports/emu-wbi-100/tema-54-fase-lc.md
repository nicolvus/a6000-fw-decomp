# Tema 54 — Por qué el LC entra antes de `ACT_ALL` con el sellado de la cámara y 1,5 s después con el del PC

| | |
|---|---|
| Caso | EMU-WBI-100 / CAM-418 · emulador G22 bajo QEMU (medido) + estático sobre volcados, **sin cámara** |
| Fecha | 01-12-2026 |
| Estado | **PARCIAL**: la fase del LC queda explicada como **camino de despacho** (reanudación de PM vs activación de la app) y se han **descartado con medida** las dos causas candidatas del sellado (código del invitado y estado del GIC); el criterio 3 se cumple solo en su mitad de la 4.20 |
| Parche | **ninguno**: la corrección propuesta no es de sellado; el `154-*` que falta va como diff en §6 (no aplicado) |
| Test | `tests/test_emu_wbi_54_fase_lc.py` (4 casos, sin QEMU, ~35 s) |
| Árbol | `$HOME/.cache/a6000-emu/ag54` (COW de `completo`; pila de `orden.txt` + **151** + **145**; `ninja -j2`; un QEMU a la vez, muerto por PID desde `Sesion.para()`) |
| Evidencia | `~/.cache/a6000-emu/ag54/t54/{r420,r411,r420i,r411i}/{bt.bin,klog.bin,vm/qemu.log}`; herramientas en `analysis/emu-wbi-100/tema-54/` |
| Cámara | **no se ha tocado**. Sin commits, sin `docs/PENDIENTES.md`, sin `tablero.md` |

Etiquetas: **MEDIDO** · **VERIFICADO EN BYTES** · **INFERENCIA** · **HIPÓTESIS**.

---

## 0. Respuesta corta

1. **La fase del LC no es una palabra del sellado: es cuál de los dos caminos despacha la tarea ORIL 3**
   (la de la fila 0x41, la que imprime `LC start.`): **(a)** la reanudación de PM (`liro thread_resume` →
   `entry_resume` de av-cam, `0x43541078`), que es lo que hacen **la cámara con su propio sellado y el
   emulador con las dos WBI**; o **(b)** la **activación de la app** (`0x00920108` → `k_upm_liro_start`,
   tema 49 §1.2), que es lo que hace **la cámara con el sellado del PC**: `ACT_ALL`+1 474 ms.
   **MEDIDO** (§2, §3).
2. **El estado que decide no viaja en la WBI**: el carril ORIL (`0x43541000`…`0x43841000`) no está en
   ninguna de las dos (`Missing`), y las palabras del camino de recarga son idénticas
   (`[0x403946BC]=0`, `[0x4037947C]=4`) — coincide con tema 43 §0. **MEDIDO** §4.
3. **Los dos candidatos del sellado quedan descartados con medida**: (i) el invitado **no es el mismo**
   (§5: `av-cam.bin` difiere en 34 regiones, con tablas nuevas justo en la zona de las «16 celdas» del
   tema 52) y **aun así** el paquete derivado del 4.11 —con su `av-cam.bin`, distinta de la del 4.20—
   imprime `LC start.` igual de pronto que el 4.20; (ii) el único estado del camino de reanudación que sí difiere — GIC `enable[5]`, PA
   `0x80393F80` — **no mueve la fase** con el modelo `145`. **MEDIDO** §3, §6.
4. **Lo que queda es del arnés, no del sello**: `entry_resume` tarda **94,5 ms** en el emulador y **13,2 ms**
   en las dos cámaras (tema 52), y en esos ~80 ms de más la fila 0x41 pasa `2→1`. Por eso el criterio 3
   solo se cumple en la mitad de la 4.20. **INFERENCIA** sobre las medidas de §2-§4.
5. **No hay 4.21**: la corrección no está en el sellado, y fabricar uno tocando la WBI sería más permisivo
   que la cámara (brief §4). El diff de §6 es del **modelo** y va sin aplicar.

---

## 1. La marca, en las tres máquinas (contexto de la fase)

`LC start. ` la escribe **0x437C1468** desde **0x437881BE**, cuerpo de la tarea «Liro Start»
(fila `0x43FD361C`, entrada `0x43787F79`, tema 43 §0.2). Es la misma línea en las tres máquinas y con el
mismo formato `2:    3 B  LC start. ` — hilo 2, tarea ORIL 3. Lo que cambia es **qué hay justo antes**:

| instante (ms) | cámara 4.11 (su sello) `…411-bis/bt-encendio.bin` | emulador 4.20 (`t54/r420`) |
|---|---|---|
| `liroapp resume end` | 3 042,630 | 3 267,537 |
| `PM: device resumed` | 3 047,083 | 3 269,919 |
| `EV LOGOdisplay: Panel ON` | 3 051,418 | 3 300,438 |
| **`LC start.`** | **3 053,755** (+6,7 sobre el panel) | **3 317,240** (+16,8) |
| `EV OFF (sus) Unk: cmd:0x92016e` | 3 043,820 | 3 347,410 |

⇒ en las dos, `LC start.` cae **dentro de la reanudación de PM** (entre `PM: device resumed` y
`PM: resume finished`), no en el arranque de la app. **MEDIDO**
(`analysis/emu-wbi-100/tema-53/extrae_hitos.py`: `X.registros()` + `X.ciclos()` dan las líneas vecinas con su
`t`, que es lo que fecha la tabla).
En la cámara con el sello del PC la línea aparece **1 474 ms después de `ACT_ALL`** y sin ninguna marca de
resume cerca (§2): es el otro camino.

---

## 2. Tabla del criterio de cierre

Cámara: `analysis/camera-dumps/` (4.11 = `20261128-411-bis/bt-encendio.bin`; 4.19 y 4.20 =
`20261130-419-reflash/lectura/0001-203730/bt.bin` y `…-420-instalacion/lectura/0001-211628/bt.bin`,
ciclo 1). Emulador: mis cuatro corridas de `t54/` (§7), WBI y binario idénticos salvo lo indicado.

| # | sellado (WBI) | máquina | `LC start.` | LC − `ACT_ALL` | `0x13` | `0x1d` | `SUS_ERROR` |
|---|---|---|---|---|---|---|---|
| 1 | **4.11 real** (`…411-wbi1`, celdas 0) | **cámara** | 3 053,755 | **−926,1** | **no** | no | no |
| 2 | 4.19 (PC) | cámara | 4 933,488 | **+1 481,9** | sí (+36,0) | sí | sí |
| 3 | 4.20 (PC) | cámara | 4 926,595 | **+1 473,96** | sí (+36,13) | sí | sí |
| 4 | **4.11 real** (NAND `lista-412`) | emulador + 151 | 3 473,510 | **−1 475,3** | **sí (+140,9)** | sí | sí |
| 5 | 4.20 (PC) | emulador + 151 | 3 317,240 | **−1 015,0** | sí (+126,9) | sí | sí |
| 6 | 4.20 (PC) | emulador + 151 + 145 | 3 399,839 | **−892,8** | sí (+147,8) | sí | sí |
| 7 | 4.11 real (NAND `lista-412`) | emulador + 151 + 145 | 3 277,080 | **−1 348,3** | sí (+178,6) | sí | sí |
| 8 | **4.21** | — | **no generado**: la corrección no es de sellado (§6) | — | — | — | — |

Filas 4-7 con `0x13`→`by check`→`0x1d`→`SUS_ERROR` completas (CAM-418). Las filas 6-7 llevan además el
modelo `145` aplicado a mano en el árbol (no está en `orden.txt`). Reproducción:

```
export A6000_COMPLETO=$HOME/.cache/a6000-emu/ag54
nice -n 10 .venv/bin/python scripts/emu/completa.py nand build/wbi_propio/lista-412/firmware.tar $A6000_COMPLETO/t54/n412.nand
nice -n 10 .venv/bin/python scripts/emu/completa.py registro $A6000_COMPLETO/arnes/bt420/e.nand   $A6000_COMPLETO/t54/r420  --segundos 55
nice -n 10 .venv/bin/python scripts/emu/completa.py registro $A6000_COMPLETO/t54/n412.nand        $A6000_COMPLETO/t54/r411  --segundos 55
nice -n 10 .venv/bin/python analysis/emu-wbi-100/tema-53/extrae_hitos.py   # marcas de los anillos del repo
```

**Lo que la tabla dice del criterio 3**: la mitad de la 4.20 se cumple (fila 5, cadena completa); la de la
4.11 **no** (fila 4). Y no es por la fase — el emulador la reproduce igual de pronto con las dos WBI — sino
porque con las dos WBI el emulador **toma el camino (a)** de §0.1 y la cámara con el sello del PC toma el (b).

---

## 3. Qué se ha probado, en el emulador, y qué ha salido

| prueba | qué cambia | resultado medido |
|---|---|---|
| fila 4 vs fila 5 | la WBI entera (cámara vs PC) | **fase igual** (−1 475 vs −1 015 ms): el sello no decide |
| fila 6 vs 5 | modelo `145` (IRQ del LDEC derivada de `enable[5]`) | `ACT_ALL` **−39,6 ms** y LC −892,8 → **no mueve el LC** al arranque de la app |
| fila 7 vs 4 | `145` con la WBI de la cámara (sin LDEC en vuelo) | tampoco: **sigue reproduciendo** |

⇒ las dos variables que separan los sellados y que el emulador **sí** puede leer (imagen del invitado y
estado del GIC) están descartadas. **MEDIDO**.

---

## 4. El estado que decide no está en la WBI (verificado en bytes)

| qué | cámara 4.11 | PC 4.20 | cómo |
|---|---|---|---|
| carril ORIL (PA `0x834C0000`-`0x84141000`) | **ausente** (ninguna sección lo pisa) | **ausente** | `campo.py --va …` → `Missing`; el test lo comprueba sección a sección |
| `[0x403946BC]` (¿memoria viva? del trampolín `0x4037BF2C`) | `0` | `0` | idem |
| `[0x4037947C]` (`pm_get_state`) | `4` | `4` | idem |
| GIC `enable[5]`, PA `0x80393F80` | **`0xe0000403`** | **`0xe0001c03`** | idem (bits 11/12 = NANDC 172 y LDEC 171) |

Los tres primeros coinciden con tema 43 §0.4 (`liro.ko` solo difiere en 18 punteros de reubicación) y con
tema 52 §2.1 (las 113 filas, idénticas). El cuarto es el **único** estado del camino de reanudación que
separa los dos sellados — y su efecto está medido en §3: **no es la fase**. **VERIFICADO EN BYTES**.

---

## 5. T53-3 — los seis miembros del tar que difieren, byte a byte

`analysis/emu-wbi-100/tema-54/miembros.py` (TPZL → ext2 con `debugfs`) sobre
`build/wbi_propio/candidato-bis-411/firmware.tar` (4.11) y `…/cfw-420-sellada-pc-a5/firmware.tar` (4.20):

| miembro | 4.11 | 4.20 | qué es |
|---|---|---|---|
| `dev/nflasha5` | 262 144 B (`invl`) | 39 539 680 B | la WBI (cabecera de bloqueo vs WBI1) |
| `dev/nflasha3` | 11 489 280 B / 8 fich. | 11 504 640 B / 8 fich. | **solo difiere `av-cam.bin`** (mismo tamaño) |
| `dev/nflasha15` | 84 615 168 B / 715 fich. | 85 984 256 B / 715 fich. | **31 ficheros** distintos: `libObj.so`, `libmprctrl.so`, `viewUnified2/4/7.so`, `CautionConfig.so`, 24 `.uxc` |
| `darwin_core.bin`, `darwin.sum`, `part_image.sum` | — | — | del empaquetado (CRC/TOC) |

`analysis/emu-wbi-100/tema-54/avcam_bin.py`: **`av-cam.bin` no es el mismo en los tres sitios**
(sha256 `b8ad482f…` 4.11, `88fb9415…` 4.20, `b60c845c…` el original de la cámara; 11 427 236 B los tres),
34 regiones, 35 182 B distintos. Las dos que importan:

* `0x00a6e300..0x00a7643b` (33 084 B): **ceros** en la de la cámara y en la 4.11, tabla en la 4.20
  (`0800 1000 1800 1f00 2700 …`).
* `0x00ac04b0..0x00ac04cf`: **ceros** en la de la cámara y en la 4.11; en la 4.20, **8 punteros con paso
  `0x1020`** (`0x43FB43A0, 0x43FB53C0, 0x43FAF300, 0x43FB63E0, 0x43FB0320, 0x43FB1340, 0x43FB2360,
  0x43FB3380`) — la misma zona y el mismo paso que las «16 celdas de sesión» del tema 52 §2.3, que solo
  aparecen llenas en los sellados del PC.

⇒ **la diferencia de bytes que perseguía T53-3 es de código, no de sellado**, y está en la imagen del
programa que imprime `LC start.`. Pero **no decide la fase en el emulador** (§3, fila 4): el paquete
derivado del 4.11 la imprime igual de pronto que el 4.20. **MEDIDO + VERIFICADO EN BYTES**.

---

## 6. Corrección propuesta

### 6.1 En el sellado: ninguna, y se argumenta

* La WBI **no lleva** el carril ORIL (§4): no hay palabra del programa ni de sus tareas que corregir.
* Las palabras del camino de recarga son **idénticas** (§4, tema 43) y las 16 celdas del tema 52 están en
  el carril, luego tampoco viajan.
* El único estado que difiere (GIC `enable[5]`) es **legítimo** en su sellado: la foto se tomó con trabajo
  del LDEC en vuelo; ponerlo a cero a mano sería inventar estado (§4 del brief). Y su efecto medido sobre la
  fase es nulo (§3).
* Corolario: **no se genera 4.21**. Un 4.21 hecho tocando la WBI no tendría mecanismo detrás.

### 6.2 En el modelo: `154-fase-lc.patch` (diff, **no aplicado**; lo numera el integrador)

Objetivo: medir y después quitar la oleada de despacho de la reanudación (tema 52 §4-§5). Primero la
medida, que es lo que falta para no inventar:

```diff
--- a/hw/arm/sony_a6000.c
+++ b/hw/arm/sony_a6000.c
@@ int a6k_wbi_boot(...)   /* tras el arranque WBI, con RMEM perdida */
+    /* 154: fase del LC. Instrumentación de solo lectura: fecha el arranque y deja en qemu.log el
+     * estado sellado del camino de reanudación que sí viaja en la WBI (GIC enable[5]) y el que no
+     * (carril ORIL: si la sección falta, es que no se sella). Sirve para comparar la duración de
+     * entry_resume con la cámara (13,2 ms) antes de tocar el despacho. */
+    info_report("a6k154: enable[5]=0x%08x lane=%s",
+                ldl_le_phys(&address_space_memory, 0x80393F80 + 0x14),
+                a6k_ram_presente(s, 0x834C0000) ? "sellado" : "ausente");
```

**Por qué va como diff**: `hw/arm/sony_a6000.c` de la pila no es mío en esta oleada (brief §3) y el parche
no se ha podido medir en esta sesión. **HIPÓTESIS** que habilita: si `entry_resume` baja a ~13 ms, la fila
0x41 no corre antes de `ACT_ALL` y la 4.11 real deja de reproducir. Cierre: fila 4 de §2 con LC **después**
de `ACT_ALL` y `0x13`/`0x1d`/`SUS_ERROR` ausentes, y la 4.20 igual que hoy.

---

## 7. Ficheros, comandos y límites

| fichero | qué |
|---|---|
| `reports/emu-wbi-100/tema-54-fase-lc.md` | este informe |
| `analysis/emu-wbi-100/tema-54/miembros.py` | T53-3: los seis miembros y el diff fichero a fichero |
| `analysis/emu-wbi-100/tema-54/avcam_bin.py` | `av-cam.bin` de los tres sitios y sus 34 regiones |
| `analysis/emu-wbi-100/tema-54/campo.py` | palabras de una VA en las dos WBI (carril, `0x403946BC`, GIC) |
| `tests/test_emu_wbi_54_fase_lc.py` | 4 casos: fase en los anillos, los seis miembros, `enable[5]`, carril ausente |

```
.venv/bin/python analysis/emu-wbi-100/tema-54/miembros.py --max 8
.venv/bin/python analysis/emu-wbi-100/tema-54/avcam_bin.py | head -14
.venv/bin/python analysis/emu-wbi-100/tema-54/campo.py --va 0x40393F80 --n 0x40
.venv/bin/python -m pytest tests/test_emu_wbi_54_fase_lc.py -q
```

Límites: (1) los relojes del anillo no comparten base entre cargador, núcleo y emulador (tema 41 §1.3),
así que las columnas se leen **dentro de cada columna**; (2) el ciclo 2 del anillo del emulador mezcla las
dos bases (de ahí que `Kernel Jump` salga *después* de `LC start.` aunque la secuencia real sea
`pm_finish → LC`); (3) **no hay 4.21** por lo dicho en §6.1; (4) el volcado en vivo que cerraría del todo
la pregunta (RAM de una reanudación que falle) es trabajo de cámara y sigue en `T50-1`.

### Pendientes nuevos (los abre el orquestador: no edito `docs/PENDIENTES.md`)

* **T54-1** (BLOQUEANTE del criterio 3, hereda `T52-1`/`T51-1`): quitar la oleada de despacho de la
  reanudación. Cierre: fila 4 de §2 sin `LC start.` antes de `ACT_ALL` ni `0x13`/`0x1d`/`SUS_ERROR`, y la
  fila 5 igual que hoy.
* **T54-2**: `entry_resume` de av-cam tarda 94,5 ms en el emulador y 13,2 ms en la cámara. Cierre: fecha
  de entrada y salida de `entry_resume` en las dos máquinas y la lista de lo que corre dentro (sonda 152
  ya fecha la fila 0x41).
* **T54-3**: la `av-cam.bin` del 4.20 trae dos tablas que la de la cámara no tiene (§5). Cierre: quién las
  escribió (¿`--bis-cfw`? ¿parche del CFW?) y si el invitado las usa al reanudar; hoy **medido** que no
  cambian la fase.
