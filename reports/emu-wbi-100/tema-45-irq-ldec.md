# Tema 45 — La IRQ del LDEC pendiente al reanudar: modelarla y medir si reproduce el 0x13

| | |
|---|---|
| Caso | EMU-WBI-100 / CAM-418 · emulador G22 bajo QEMU (medido), sin cámara |
| Fecha | 01-12-2026 |
| Estado | **parcial**: criterio 1 (modelo derivado del sellado) **cerrado y medido**; criterio 2 medido con la 4.20 y sin la 4.11 (no hay forma de reanudar la WBI de la cámara en mi árbol, §5); **no reproduce el 0x13** |
| Parche | `scripts/emu/maquina/experimental/145-irq-ldec-pendiente.patch` (nuevo; **fuera de la pila** hasta que el orquestador añada su línea a `orden.txt` — ese fichero lo lleva el tema 46, y con el parche dentro y sin línea `tests/test_emu_wbi_25_integracion.py` se pone rojo) |
| Test | `tests/test_emu_wbi_45_irq_ldec.py` (8, en verde) |
| Árbol | `$HOME/.cache/a6000-emu/ag45` (copia COW de `completo`, pila de `orden.txt` + `145`, `ninja -j2`; un QEMU a la vez, muerto por PID) |
| Evidencia | `$HOME/.cache/a6000-emu/ag45/t45/{runb,runc}/medida45.json`, `.../qemu.log` |
| Cámara | **no se ha tocado** |

Etiquetas: **MEDIDO** (ejecutado en el emulador, con ruta) · **VERIFICADO EN BYTES** · **FUENTE** ·
**INFERENCIA** · **HIPÓTESIS**.

---

## 0. Respuesta corta

1. **El estado se puede derivar del sellado y ya está modelado** (§1): la foto del GIC es el único rastro
   del trabajo del LDEC que quedó a medias. Parche `145`.
2. **La IRQ se atiende** (**MEDIDO**): con la 4.20 sellada en el PC (`enable[5]=0xe0001c03`) el GIC
   entrega la 171 a **`Kernel Jump`+7,9 ms**; sin ella (mismo WBI, modelo apagado) **no hay ningún ack
   de 171 hasta los 11,05 s** (los del uso normal de `libObj`). 
3. **Cambia la fase de la reanudación, no el camino térmico**: `ACT_ALL` llega **1057,9 ms** después de
   `Kernel Jump` con la IRQ pendiente y **535,7 ms** sin ella (**MEDIDO**, mismo WBI y misma máquina).
   Pero upm sigue leyendo **637** (nivel 2) y **no hay `add_off_factor` ni `SUS_ERROR`** en ninguno de los
   dos casos: **la IRQ pendiente sola no reproduce el 0x13**.
4. **En el emulador no hay publicación de av-cam** (`0x2802DF/0x2802E0`) en 105 s: el bloque
   `{validez,código}` de `upm.data+0x346` se queda en `0x027d0001` (637, válido) de principio a fin.
   Y `LC start.` cae **antes** de `Kernel Jump` (3,4–3,7 s), no en `ACT_ALL`+1481 ms como en la cámara.

---

## 1. El modelo (parche 145) y por qué es fiel

**Fuente de la derivación** (§3.2 de `tema-22-gic.md`, re-verificado aquí en el log del arranque):
`boss_hw_ldec_set` (`ldec.ko` `0xd38`) **enciende** la 171 al soltar el motor (`+0x04=0`) y solo
`boss_hw_ldec_wait` (`0xf5c`) la vuelve a **enmascarar** cuando ve el fin. Es decir: **si la foto del GIC
trae la 171 habilitada, el único camino compatible es que el driver arrancara un trabajo y no llegara a
esperarlo**; el flujo retenido se decodificó y el resultado quedó sin acusar, que es exactamente el nivel
que deja la línea alta.

Los registros del LDEC **no viajan** en la imagen (son MMIO, no DDR): el estado no se puede leer de la
foto, se **deriva** del único rastro que sí viaja. Nada de opciones de máquina ni valores inventados: el
parche lee `save[5]` en PA `0x80393F80` y, **solo si el bit 171 está a 1**, proyecta el motor como
«terminado y sin acusar» (`R(0x34)=1`, `running=false`) y sube la línea con `ldec_update()`; el ack del
manejador (`+0x30`) es el que la baja. Se difiere a un `QEMUBH` porque los periféricos se reinician al
arrancar la máquina y el reset borraría el nivel.

La 172 (NANDC) **no** se levanta: el nivel de `nandc_update_irq` depende de un bit de máscara que programa
el driver (`reg[0x420] & 8`), y proyectarlo sería inventar ese bit. Queda dicho como límite (§5).

Además engancha la medida: `a6k_gic_ack_hook(irq)` (débil en `arm_gic.c`, definido en la placa) deja en el
log cada ack de 171/172 con el instante del **reloj virtual en ns**, la misma base que el anillo de
`boottime` (tema 41).

## 2. Medida — tabla de las dos WBI

Los dos arranques son el **mismo** WBI y la misma NAND (`t45/n420.nand`, 4.20 sellada en el PC); la única
diferencia es el modelo (`runc` = parche con la derivación apagada por un interruptor **temporal que no va
al parche**, solo para el A/B). **El 4.11 no se ha podido reanudar en mi árbol** (§5), así que su columna
lleva lo medido por el tema 38 más lo que se deduce en bytes.

| # | instante / valor | 4.20 PC-sellada (`runb`, con el modelo) | 4.20 (`runc`, sin la IRQ pendiente) | 4.11 (cámara, tema 38) |
|---|---|---|---|---|
| 1 | `GIC sellado enable[5]` (PA `0x80393F80`) y estado derivado | **`0xe0001c03`**: 171 y 172 habilitadas ⇒ trabajo en vuelo ⇒ **IRQ pendiente** | idéntico (`0xe0001c03`), modelo apagado | **`0xe0000403`**: las dos enmascaradas ⇒ **no hay trabajo en vuelo ⇒ nada que levantar** |
| 2 | IRQ 171/172 atendidas y cuándo | **171 = 1 a `Kernel Jump`+7,9 ms** (`4152,6 ms`) + 4 a 11,8–12,0 s; 172 = 2 (824,9 ms del cargador, 7682,8 ms) | **171 = 0 hasta 11,05 s** (4 acks de trabajo normal); 172 = 2 | 171 = 0 / 172 = 0 en 100 ms y 1 s; 172 = 1 a 5 s |
| 3 | `LC start.` | `3747,2 ms` (**antes** de `Kernel Jump` 4144,7; primer run: +1,2 ms después) | `3361,6 ms` (antes de `Kernel Jump` 4058,8) | **no existe** |
| 4 | 1.ª publicación `0x2802DF/0x2802E0` (`upm.data+0x346`) | **ninguna**: `0x027d0001` en todo el arranque (6,15 s → 105 s) | ninguna: `0x027d0001` | ninguna en 116 s (tema 38) |
| 5 | valor que lee upm · nivel | **637** (`0x027d`), `validez=1` ⇒ **nivel 2** | 637 ⇒ nivel 2 | 611→637, nivel 2 |
| 6 | `add_off_factor: 0x13` / `by check` / `SUS_ERROR` | **no** | **no** | **no** |

**Deltas del orden** (misma NAND, mismo WBI; `MEDIDO`): `ACT_ALL`−`Kernel Jump` = **1057,9 ms** con la IRQ
pendiente y **535,7 ms** sin ella; `act_cmp: 155`−`ACT_ALL` = 1019,0 / 820,8 ms; `act_cmp: f8`−`ACT_ALL` =
994,2 / 1011,8 ms; `APP_ON`−`ACT_ALL` = 995,5 / 1014,0 ms. Es decir: **la IRQ retrasa medio segundo la
salida de `IM_RES_CMP -> ACT_ALL`** (es donde reanudan los drivers UDIF) y **no toca** la cola del apagado.

## 3. Veredicto

* **Criterio 1, cerrado**: el modelo está construido, derivado del único rastro sellado y sin interruptores;
  el log del arranque lo deja explícito
  (`GIC sellado enable[5]=0xe0001c03 (LDEC 171 habilitada, NANDC 172 habilitada)` → `trabajo LDEC en vuelo
  en el sellado: IRQ 171 pendiente al reanudar`). Con la foto de la cámara (`0xe0000403`) el modelo **no
  hace nada** por construcción (test `test_el_arranque_normal_de_la_placa_no_levanta_nada`).
* **Criterio 2, medido**: la IRQ se atiende y **sí altera el orden** de la reanudación (+522 ms en
  `ACT_ALL`), pero **no** el camino térmico: upm lee el 637 sellado igual y no hay 0x13.
* **Criterio 4 (4.20 reproduce / 4.11 no)**: **no conseguido con esta pieza sola.** Lo que falta no es la
  IRQ: es la **publicación de av-cam tras reanudar** (§4).

## 4. Qué falta exactamente (siguiente paso, con criterio de cierre)

1. **La publicación de av-cam.** Sin `0x2802DF`/`0x2802E0` después de reanudar, `upm.data+0x346` se queda
   en el 637 sellado y `upm_calc_heat_alert_box` decide **nivel 2 siempre**: el 0x13 es inalcanzable. Es el
   camino del tema 42 (LC/av-cam), no el del GIC. Criterio de cierre: una corrida con el WBI 4.20 en la que
   `upm.data+0x346` **cambie** tras `ACT_ALL` y `upm` escriba `nivel ≥ 3` (o el `add_off_factor` resultante).
2. **El sitio de `LC start.`** (**MEDIDO** aquí): en el emulador sale a 3,4–3,7 s, **antes** de `Kernel Jump`,
   cuando en la cámara es `ACT_ALL`+1474…1675 ms en las tres capturas que fallan y **no aparece nunca** en
   la 4.11. Es decir: av-cam arranca su LC demasiado pronto o el anillo mezcla ciclos; mientras no se mueva
   a su sitio, el orden que ve upm no puede ser el de la cámara. Ojo: en mi árbol el anillo trae los dos
   ciclos (cargador y kernel) y la comparación `LC start.` vs `ACT_ALL` hay que hacerla **dentro del mismo
   ciclo** (tema 41 §1.3).
3. **La 172 pendiente**: construirla exige proyectar el bit de máscara `0x420&8` del NANDC, que es estado del
   driver, no del sellado. Se deja fuera a propósito.

## 5. Límites (lo que este informe **no** prueba)

* **El atasco en «stage 1 (loader)» que vi al principio no era una regresión de la pila de parches**: era el
  `a6kcopy` de mi copia (sin `-bkchk`), que dejaba al cargador en `a6k-loader: FAILED: Backup formato` y en
  un `sh`. Recompilado `provision/build-a6kcopy.sh`, las dos pilas (con y sin `130/134/139/142`) llegan a
  `ACT_ALL` y a `APP_ON`. Lo arregla en la pila el `146` del tema 46; medido aquí a mano.

* **No he podido reanudar la WBI 4.11 de la cámara en mi árbol.** Las partes de
  `analysis/camera-dumps/20261128-411-wbi1` escritas en la partición 5 de la NAND emulada
  (offset `0x4380000`, `0x3B40000` B) **no llegan a `LD3: Load Image`**: el cargador sigue por
  `stage 2 — kernel … from NAND` (log en `t45/run411*/qemu.log`). El paquete `candidato-bis-411` **no trae
  WBI** (la sella la cámara), y sellarla en el emulador exige una escalera de ~20 min que no entraba en el
  presupuesto. Por eso la columna 4.11 de §2 es la del tema 38 + la derivación en bytes, **no** una corrida
  mía con mi parche. Criterio para cerrarlo: `escalera` del 4.11 en el emulador **o** un escritor de
  `nflasha5` que el cargador acepte, y repetir la tabla con las seis filas.
* **El A/B usa un interruptor temporal** (`A6K_T45_SIN_PENDIENTE`) que **no está** en el parche entregado
  (el test lo comprueba: `getenv` no aparece en `145-*.patch`).
* La 4.20 no lleva a `add_off_factor` **ni con la IRQ pendiente ni sin ella**; tampoco en la corrida
  original (`run420`, locutor de `upm` aún sin filtrar: `0x027d0001` a 6,07 s y sin cambios).
* El parche toca `arm_gic.c` (gancho débil) y `sony_a6000.c` (derivación + log). No toca `orden.txt`
  (tema 46) ni `docs/PENDIENTES.md` (orquestador). Sin commits.

## 6. Ficheros

* `scripts/emu/maquina/experimental/145-irq-ldec-pendiente.patch` — modelo + gancho de medida (8 hunks, 3 ficheros); su línea en `orden.txt` (justo después de `142`, aplica limpio sobre la pila actual) la pone el integrador.
* `scripts/emu/maquina/experimental/README.md` — una entrada más con el alcance del parche.
* `tests/test_emu_wbi_45_irq_ldec.py` — 8 comprobaciones (bits de las dos fotos, derivación, que no hay
  opción de máquina ni `getenv`, proyección del motor, gancho, que no se autoañade a `orden.txt`).
* Este informe.
* Medidas: `$HOME/.cache/a6000-emu/ag45/t45/{run420,runb,runc}/{medida45.json,qemu.log}`;
  `t45/{n420,n411,n411wbi}.nand` (copia COW de la NAND de la cámara + paquete).
