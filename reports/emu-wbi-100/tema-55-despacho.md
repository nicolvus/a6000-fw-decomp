# Tema 55 — De dónde salen los 94,5 ms de `entry_resume` y la oleada de despacho que sobra (T54-1/T54-2)

| | |
|---|---|
| Caso | EMU-WBI-100 / CAM-418 · emulador G22 bajo QEMU (medido) + estático sobre volcados, **sin cámara** |
| Fecha | 01-12-2026 |
| Estado | **PARCIAL**: los ~80 ms de más **no son trabajo de más ni espera del modelo**: son una **espera del propio invitado** (todo el sistema dormido, despertado por el tick) que la cámara no hace; el camino de despacho sigue igual con las dos WBI ⇒ **criterio 1 NO cumplido** |
| Parches | `155-sonda-entry-resume.patch` (sonda opt-in `A6K_RESUME_INST=1`, solo lectura) y `156-micro-cadencia.patch` (resultado nulo: `A6K_SUBMICRO_TICK_MS`, defecto 50 ms) |
| Test | `tests/test_emu_wbi_55_despacho.py` (10 casos, sin QEMU) |
| Árbol | `$HOME/.cache/a6000-emu/ag55` (COW de `completo`; pila de `orden.txt` + **151** + 155 + 156; `ninja -j2`; un QEMU a la vez, muerto por `Sesion.para()`) |
| Evidencia | `$HOME/.cache/a6000-emu/ag55/t55/{r420a,r420b,r420c,r420d,r420e,r411}/{bt.bin,klog.bin,vm/qemu.log}` |
| Cámara | **no se ha tocado**. Sin commits, sin `docs/PENDIENTES.md`, sin `tablero.md` |

Etiquetas: **MEDIDO** · **VERIFICADO EN BYTES** · **INFERENCIA** · **HIPÓTESIS**.

---

## 0. Respuesta corta

1. **`entry_resume` (`0x43541078`) no puede costar 94,5 ms: son 4 instrucciones.** **VERIFICADO EN BYTES**
   (`av-cam.bin`, VA = `0x43541000`+offset): `push {r4-r11,lr}` / `blx 0x43a3a98c` / `pop` / `bx lr`; el cuerpo
   (`0x43a3a98c`, Thumb) sólo registra los dos eventos de la reanudación (ids 4/`0x106` y `0x14`/`0x11a`) y llama
   al despachador de la lista de callbacks `0x4356082c`. El tiempo está en los callbacks, no en el stub.
2. **No es que el emulador sea lento**: el mismo invitado tarda **2,6 ms** en el `memcpy` de `cp_backup`
   (1 416 487 B) que en la cámara tarda **16,9 ms** (6× más rápido). El invitado emulado ejecuta *más rápido*;
   los 80 ms de más son por tanto **espera**, no cómputo. **MEDIDO**
3. **La espera está localizada y es del invitado**: con la sonda 155 (PC y `halted` de las 4 CPU cada 100 µs,
   más los flancos de las 224 líneas del GIC) el trozo `entry_resume`→`liro resume complete` (89,7 ms en
   `r420c`) se parte en **42 ms de trabajo real** y **~47 ms con las cuatro CPU dormidas**, despertadas cada
   4-6 ms por los canales del timer (`irq 153/157`) sin nada que hacer: es un **timeout/poll del propio
   invitado**, no un dispositivo que contesta tarde ni un `msleep` del modelo. **MEDIDO**
4. **Descartada la cadencia del micro** (que era la hipótesis natural, 50 ms = el tamaño de la espera): con
   `A6K_SUBMICRO_TICK_MS=2` la reanudación sigue en **97,5 ms** (frente a 89,7-100,3 con 50 ms). **MEDIDO**
5. **El criterio 1 no se cumple**: con la 4.11 real el emulador despacha en PM y saca la cadena completa, igual
   que con la 4.20; la cámara, con su sello, despacha en PM pero **no** saca `0x13`/`0x1d`/`SUS_ERROR`. Lo que
   falta exactamente: que el invitado **no haga esa espera** (o que la haga y no despierte al mundo ORIL), que
   es lo mismo que el pendiente `T54-1`, ahora con la medida que faltaba.

---

## 1. Montaje

NAND 4.20 del PC: `$A6000_COMPLETO/arnes/bt420/e.nand` (la del tema 45). NAND 4.11 real: `t55/n412.nand`,
copia COW de `ag54/t54/n412.nand` (paquete `build/wbi_propio/lista-412`, celdas de sesión = 0, tema 52 §3).

```
export A6000_COMPLETO=$HOME/.cache/a6000-emu/ag55
nice -n 10 .venv/bin/python scripts/emu/completa.py registro $A6000_COMPLETO/arnes/bt420/e.nand $A6000_COMPLETO/t55/r420e --segundos 25
nice -n 10 .venv/bin/python scripts/emu/completa.py registro $A6000_COMPLETO/t55/n412.nand  $A6000_COMPLETO/t55/r411  --segundos 25
A6K_RESUME_INST=1 A6K_R55_IRQ=1 A6K_R55_PER_US=100 A6K_R55_DESDE=2500 A6K_R55_HASTA=3400 \
  nice -n 10 .venv/bin/python scripts/emu/completa.py registro … $A6000_COMPLETO/t55/r420c --segundos 10
A6K_SUBMICRO_TICK_MS=2 … registro … $A6000_COMPLETO/t55/r420d --segundos 8      # resultado nulo
```

Árbol: la copia de `completo` trae **sólo** `01-loader3-escalera-wbi` aplicado y un `build.ninja` con rutas
absolutas a `completo`; hubo que aplicar la pila de `orden.txt` con `montar.sh` (con un `ninja -j2` de
envoltorio), **reconfigurar** `qemu/build` (`../configure --target-list=arm-softmmu --enable-slirp
--disable-docs --disable-werror`) y aplicar 151 + 155 + 156 a mano. Sin el `configure`, el `ninja` de
`completo` compila contra `…/completo/…` y muere en `hw/arm/a6k_traza.h`.

---

## 2. Cuánto tarda de verdad: cámara frente a arnés

Cámara: `kl.txt`/`kl-encendio.txt` de cada volcado (marca del propio invitado) y anillo con `t`.
Arnés: ídem, con y sin sonda (la sonda no perturba: 89,4 ms sin sonda, 89,7-100,3 con ella).

| máquina / sello | `entry_resume`→`liro resume complete` (klog) | `liro thread_resume start`→`end` (anillo) |
|---|---|---|
| cámara 4.20 (PC) | **13,2 ms** | — |
| cámara 4.19 (PC) | **13,2 ms** | — |
| cámara 4.11 (su sello) | **13,0 ms** | **8,6 ms** |
| arnés 4.20 (PC) | **89,4 ms** | **78,1 ms** |
| arnés 4.11 (real) | **87,9 ms** | **75,9 ms** |
| arnés 4.20 + sonda 155 | 89,7 / 100,3 / 97,5 ms (3 corridas) | 77,6 ms |

⇒ el defecto es **el mismo con las dos WBI** (75,9-78,1 ms frente a 8,6 ms), luego **no lo decide el sellado**.

### 2.1 El `memcpy` de `cp_backup` prueba que el invitado emulado no es lento

| tramo | cámara 4.20 | arnés 4.20 |
|---|---|---|
| `cp_backup` → `entry_resume` (1 416 487 B) | **16,9 ms** | **2,6 ms** |
| `liro resume complete` → `PM: resume of devices complete` | 0,8 ms | 2,0 ms |

**MEDIDO**. El primer tramo es un `memcpy` del propio invitado: el arnés lo hace **6,5× más rápido**. Con esa
misma proporción, los 13,0 ms de la cámara deberían salir en ~2-3 ms en el arnés; los 87-100 ms no son cómputo.

---

## 3. Dónde se van los 89,7 ms (sonda 155, `r420c`)

Muestreo de PC + `halted` de las 4 CPU cada 100 µs entre 2 500 y 3 400 ms, y cada flanco de las 224 líneas del
GIC. Marcas del invitado en la misma corrida: `entry_resume` 3 090,241; `liro resume complete` 3 179,966
(**89,7 ms**); anillo: `thread_resume` 3 090,482→3 168,067 (77,6 ms), `liroapp resume end` 3 179,945.

| tramo | duración | qué se ve en el PC |
|---|---|---|
| 3 090,5 → 3 132,6 | **42,1 ms** | trabajo real: decenas de funciones de núcleo distintas, sin repetición (`0x4017e454`, `0x40185a94`, `0x40060eec`, `0x400a6cc8`, …, y un tramo con las 4 CPU en `0x4009e540`) |
| 3 132,6 → 3 179,9 | **47,3 ms** | **las 4 CPU en `halted`** el 71-90 % del tiempo, con despertares de 0,2-3 ms cada 4-6 ms; los que despiertan son `irq 153` y `irq 157` (bloque `cxd4115-timer`, 153-168) y `irq 101/102`; **ningún** flanco del micro ni de CAIF |
| total | **89,7 ms** | 42,1 de trabajo + 47,3 de espera; la cámara hace **todo** en 13,0 |

**MEDIDO**. Y en esos 47 ms el invitado no está esperando a un dispositivo del modelo: se despierta con **su
propio tick** y vuelve a dormirse, que es la firma de `msleep`/`wait_event_timeout` con la condición ya cierta.
El primer tramo (42 ms) sí es trabajo, y es **3× lo que la cámara tarda en total** con el mismo código: el
invitado ha tomado **otro camino** en la lista de callbacks de `0x4356082c`, no el rápido de la cámara.

### 3.1 Hipótesis descartadas con medida

| hipótesis | prueba | resultado |
|---|---|---|
| el pulso de estado del micro (modelo: 50 ms) es lo que se espera | `A6K_SUBMICRO_TICK_MS=2` (`r420d`) | **no**: 97,5 ms, igual que con 50 |
| el emulador es lento y el reloj virtual (tiempo de host) infla la medida | `cp_backup` (2,6 vs 16,9 ms) | **no**: el invitado emulado va 6,5× más rápido |
| hay una espera de dispositivo (CAIF/micro/PMIC) dentro del resume | los 47 ms no tienen ni un flanco de esos modelos; sólo el tick | **no**: es espera del invitado |
| el sellado decide la duración | 4.20 vs 4.11 real: 89,4 vs 87,9 ms | **no** (tema 54) |

**Pendiente exacto (`T55-1`)**: con 151 aplicado, la lista de callbacks de `0x4356082c` recorre el camino
largo. Cierre: identificar el callback que duerme (lista estática de punteros en `av-cam.bin`, arrancando en
los literales de `0x43560838`/`0x4356084c`) y la condición que en la cámara lo hace corto.

---

## 4. Tabla final: camino de despacho y cadena (criterio 1)

Cámara: `analysis/camera-dumps/` (4.11 = `20261128-411-bis/bt-encendio.bin`; 4.20 =
`20261130-420-instalacion/lectura/0001-211628/bt.bin`, ciclo 1). Arnés: `r420e` y `r411` (sonda **apagada**).
Instantes del anillo en ms; `LC − ACT_ALL` en ms.

| # | sellado | máquina | camino del despacho de la fila 0x41 | `LC start.` | LC − ACT_ALL | `0x13` | `0x1d` | `SUS_ERROR` |
|---|---|---|---|---|---|---|---|---|
| 1 | **4.20 (PC)** | cámara | **activación de la app** (`0x00920108`) | 4 926,595 | **+1 473,96** | sí (+36,13) | sí | sí |
| 2 | 4.19 (PC) | cámara | activación de la app | 4 933,488 | +1 481,92 | sí (+36,0) | sí | sí |
| 3 | **4.11 real** | cámara | **reanudación de PM** | 3 053,755 | **−926,1** | **no** | no | no |
| 4 | **4.20 (PC)** | arnés | **reanudación de PM** | 3 300,506 | **−1 092,2** | sí (+146,4) | sí | sí |
| 5 | **4.11 real** | arnés | **reanudación de PM** | 3 195,563 | **−1 369,9** | sí (+182,9) | sí | sí |
| 6 | — | — | — | — | — | — | — | — |

Filas 4-5 con la cadena completa de CAM-418 (`0x13`→`by check: 0x1`→`0x1d`→`SUS_ERROR`); en las dos el `LC
start.` cae **entre** `PM: device resumed` y `PM: resume finished`, es decir por PM, como la fila 3. **MEDIDO**.

**Veredicto del criterio 1 (4.20 reproduce, 4.11 real no): NO CUMPLIDO.** Se cumple la mitad de la 4.20 (fila 4,
cadena completa, aunque con el `LC` 2 566 ms antes que la cámara porque el despacho es por PM y no por la app).
La mitad de la 4.11 **falla**: la cámara con su sello despacha por PM pero **no** enciende la cadena térmica
(`0x13`), y el arnés sí la enciende (fila 5). Lo que falta exactamente es **una sola cosa**: la espera de 47 ms
+ el camino largo de 42 ms del §3 hacen que el invitado despierte el mundo ORIL *dentro* de la reanudación;
mientras eso siga, **cualquier** WBI fiel reproduce la cadena (tema 52 §4-§5) y el sello no puede decidir nada.

Corolario para (2): la condición **no** puede salir de una opción de máquina. Lo que la cámara usa y el arnés
todavía no reproduce es **la temporización de su reanudación** (13,0 ms / 8,6 ms). Si `entry_resume` bajase a
~13 ms, la fila 5 dejaría de tener ventana para el `0x13` (que en la cámara llega **36 ms después** del `LC
start.` y aquí **146 ms** después) y la fila 3 quedaría como la cámara: `LC start.` sí, cadena no.

### 4.1 Pendientes nuevos (los abre el orquestador: no edito `docs/PENDIENTES.md`)

* **`T55-1`** (BLOQUEANTE del criterio 1, hereda `T54-1`/`T54-2`): quitar la espera del §3. Cierre: una corrida
  con la 4.11 real en la que `thread_resume` dure ~9 ms y `entry_resume` ~13 ms, `LC start.` **siga** entrando
  en PM (como la cámara) y **no** haya `0x13`/`0x1d`/`SUS_ERROR`; y su pareja con la 4.20 que sí los traiga.
* **`T55-2`**: la lista de callbacks de `0x4356082c` (arrancando en los literales de `0x43560838`/`0x4356084c`)
  y cuál duerme. Cierre: nombre/VA del callback y la condición que lo hace corto en la cámara.
* **`T55-3`**: el `LC start.` de la cámara con sello del PC llega **1 474 ms después** de `ACT_ALL`, y el del
  arnés **1 092 ms antes**: falta el camino de la app (`0x00920108` → `k_upm_liro_start`). Cierre: con la 4.20
  y `T55-1` cerrado, `LC start.` **después** de `ACT_ALL` en el arnés (hoy imposible: lo despacha PM).

---

## 5. Ficheros, comandos y límites

| fichero | qué |
|---|---|
| `reports/emu-wbi-100/tema-55-despacho.md` | este informe |
| `scripts/emu/maquina/experimental/155-sonda-entry-resume.patch` | sonda de solo lectura: PC y `halted` de las 4 CPU cada `A6K_R55_PER_US` µs y flancos de las 224 líneas del GIC; opt-in `A6K_RESUME_INST=1` |
| `scripts/emu/maquina/experimental/156-micro-cadencia.patch` | `A6K_SUBMICRO_TICK_MS` (defecto 50, idéntico al modelo): el experimento que descarta el pulso del micro |
| `tests/test_emu_wbi_55_despacho.py` | 10 casos: bytes de `entry_resume`, los 13,0/13,2 ms de las tres cámaras, los 8,6 ms del anillo de la 4.11, y los dos parches (solo lectura / defecto intacto) |

```
.venv/bin/python -m pytest tests/test_emu_wbi_55_despacho.py -q     # 10 passed
grep 'a6k155: t=31' $A6000_COMPLETO/t55/r420c/vm/qemu.log | head   # el reparto del §3
```

**Límites**: (1) la sonda muestrea a 100 µs, así que un `halted` de menos de 100 µs no se ve (los despertares
del tick sí, duran 0,2-3 ms); (2) no hay símbolos del núcleo del invitado, los PC se citan por VA y se
clasifican por rango (carril `0x43541000`-`0x44141000`, núcleo `0x40038000`-`0x41xxxxxx`), no por nombre; (3)
la comparación de instantes se hace **dentro de cada sumidero** (los relojes del anillo, del klog y del emulador
no comparten base, tema 41 §1.3); (4) el árbol de trabajo no es el de la pila limpia: lleva 151 + 155 + 156, y
la 4.20 necesita 151 para la cadena (tema 51); (5) los pendientes `T55-*` los abre el orquestador.
