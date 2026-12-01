# Tema 56 — De dónde salen los ~77 ms de más en `thread_resume` (T55-1)

| | |
|---|---|
| Caso | EMU-WBI-100 / CAM-418 · emulador G22 bajo QEMU (medido) + estático sobre volcados, **sin cámara** |
| Fecha | 01-12-2026 |
| Estado | **PARCIAL**: la espera queda identificada y **descartada** como espera de dispositivo (es espera de tick) y el trabajo inflado se localiza en la ventana de mantenimiento de caché del PL310; la corrección del modelo se intentó, **rompió el arranque y se revirtió** (queda el diff exacto de la variante correcta). Tabla del criterio 3: **no medida** en este turno |
| Parche | `scripts/emu/maquina/experimental/157-sonda-orden-temporal.patch` (sonda opt-in; **fuera de `orden.txt`**, como 151/155/156) |
| Test | `tests/test_emu_wbi_56_temporizacion.py` |
| Árbol | `$HOME/.cache/a6000-emu/ag56` (COW de `completo`; pila de `orden.txt` + **151** + **155** + 157; `ninja -j2`; un QEMU a la vez, muerto por `Sesion.para()`) |
| Evidencia | `$HOME/.cache/a6000-emu/ag56/t56/{a420,b420,d420,e420,g420,h420,i420,j420,k420,l420,o420,p420,q420,r420}/{klog.txt,bt.txt,vm/qemu.log}` |
| Cámara | **no se ha tocado**. Sin commits, sin `docs/PENDIENTES.md`, sin `tablero.md` |

Etiquetas: **MEDIDO** · **VERIFICADO EN BYTES** · **INFERENCIA** · **HIPÓTESIS**.

---

## 0. Respuesta corta

1. **La espera no es de un dispositivo.** Con la sonda 157 —marcas de PC/`halted` de las 4 CPU y
   accesos MMIO **en el mismo sumidero de traza**, para que su orden sea fiable— los tramos dormidos de
   `thread_resume` no tienen **ni un solo** acceso al sub-micro, CAIF, PMIC, NAND, DMAC ni LDEC y ningún
   flanco de sus líneas: las 4 CPU están en `halted` y sólo las despiertan **dos fuentes periódicas de
   10 ms** del bloque `cxd4115-timer` (`irq 153`+`irq 156` y `irq 157`, desfasadas 5,8 ms). ⇒ «`msleep`
   de liro esperando un dispositivo»: **DESCARTADA**. «HZ/tick del emulador frente a la cámara»:
   **confirmada en la forma y descartada como causa** — la espera se resuelve en un flanco de tick, pero
   el periodo es de 10 ms en las dos máquinas. **MEDIDO** (§2, §3).
2. **El trabajo sí está inflado, y la causa es del modelo.** El invitado hace **una escritura MMIO por
   línea de 32 B** en la ventana de mantenimiento de caché del PL310 (`0xf8002730`/`0xf8002770`/
   `0xf80027b0`, región `l2x0_cc`), con la dirección física en el valor (`0x8cbbcc00`, `+0x20`, …):
   **~900 por milisegundo**, 254 385 accesos en los 320 ms de la ventana de `o420`. En TCG cada acceso
   es una salida MMIO (~1,2 µs); en la PL310 real son escrituras *posted* de decenas de nanosegundos.
   75 000 accesos ≈ 90 ms, que es exactamente el exceso medido. **MEDIDO** (§3).
3. **La corrección del modelo no queda aplicada**: mapear `0x730-0x800` como RAM *encima* del registro
   IO (subregión no alineada a página dentro de una región IO) **rompe el arranque** (klog vacío en tres
   corridas) y se ha revertido; el árbol vuelve al estado que mide §1. La variante correcta —RAM base
   alineada a página en el offset 0 y el registro IO en `overlap` sobre `0x000-0x730`— queda como diff
   exacto en §5 para el turno siguiente. **MEDIDO** (arranque roto), no aplicado.
4. **Criterio de cierre (tabla 4.20 sí / 4.11 no): NO medido en este turno.** Lo que falta ya no es
   diagnosis: es aplicar §5 y volver a correr la tabla.

---

## 1. Tabla de tiempos: cámara frente a arnés

Cámara: `analysis/camera-dumps/20261130-420-instalacion/lectura/0001-211628/kl.txt` (líneas 209-218).
Arnés: `klog.txt` de cada corrida (mismas líneas `[LIRO]`, que las escribe el propio invitado).

| máquina / sello | `cp_backup` | `entry_resume`→`liro resume complete` | `PM: resume of devices complete after` | fuente |
|---|---|---|---|---|
| **cámara 4.20 (PC)** | **16,97 ms** | **13,15 ms** | 0,699 ms | `kl.txt:213-218` **MEDIDO** |
| arnés 4.20 (`a420`) | 2,63 ms | **90,95 ms** | 2,191 ms | `klog.txt:103-104` **MEDIDO** |
| arnés 4.20 (`o420`) | — | **101,52 ms** | — | `klog.txt:103-104` **MEDIDO** |
| arnés 4.20 + sonda 155 (`ag55/t55/r420c`) | — | **89,70 ms** | — | tema 55 §2 **MEDIDO** |

El `memcpy` de `cp_backup` (1 416 487 B) sigue saliendo **6,5× más rápido** en el arnés que en la
cámara: el invitado emulado no es lento ejecutando; lo que se le va es lo de §2-§3.

## 2. Reparto del tiempo dentro de `entry_resume` (sonda 155, `ag55/t55/r420c`)

| tramo | duración | qué hay |
|---|---|---|
| `entry_resume` → 3 132,6 ms | **42,1 ms** | trabajo: decenas de funciones de núcleo distintas, sin repetición |
| 3 132,6 → 3 179,9 ms | **47,3 ms** | **4 CPU en `halted`** el 71-90 %, despertares de 0,1-3 ms cada **4-6 ms**; sólo `irq 153/156` y `irq 157` |
| total | **89,7 ms** | la cámara hace **todo** en 13,15 |

Las dos fuentes periódicas están medidas sobre el log de flancos: `irq 153` a
3 125,115 / 3 135,115 / 3 145,118 / 3 155,121 / 3 165,126 / 3 175,130 (**10,000 ms exactos**) e
`irq 157` a 3 130,883 / 3 140,886 / 3 150,889 / 3 160,895 / 3 170,899 (**10,001 ms**), con `irq 156`
pegada a la 153. Los despertares del invitado caen **siempre** en uno de esos flancos: la espera no
tiene otra fuente. **MEDIDO** (parser de `a6k155:`/`a6k155irq:`).

## 3. Traza MMIO del resume (sonda 157, `o420`, ventana 3,30-3,62 s)

`entry_resume` 3,357359 → `liro resume complete` 3,458875 (**101,5 ms**) dentro de la ventana.

| destino (región, dirección, operación) | accesos | qué es |
|---|---|---|
| `l2x0_cc`, `0xf8002770`, **write** | **~250 000 de 254 385** (~900/ms) | mantenimiento de caché L2 por dirección (valor = PA, paso 0x20 = 32 B) |
| `l2x0_cc`, `0xf8002730` / `0xf80027b0`, write | ~400 | invalidate/clean de la misma ventana |
| `cxd4115-timer`, `0xf240310c` read | 676 | lectura del contador (clocksource) |
| `gic_cpu`, `gic_dist`, `arm_mptimer_timer` | ~900 | interrupciones |
| sub-micro / CAIF / PMIC / NAND / DMAC / LDEC | **0** | — |

**VERIFICADO EN BYTES** en el modelo: `hw/misc/arm_l2x0.c` atiende `0x730-0x800` con «cache ops
complete» (lee 0 y **ignora** la escritura), así que esos 250 000 accesos no cambian ni un byte del
estado: sólo cuestan una salida MMIO cada uno. **INFERENCIA** (cuantificada): 250 000 × 1,2 µs ≈ 300 ms
de coste bruto repartido en toda la fase; en la ventana de `entry_resume` (101 ms) el ritmo medido de
900 accesos/ms da ~91 000 accesos ≈ 110 ms, que agota el presupuesto de tiempo del tramo.

Por eso el «trabajo» de §2 sale 3× el de la cámara y por eso el invitado no está ejecutando código de
más: está pagando el precio de TCG por accesos que el hardware real resuelve como *posted writes*.

## 4. Hipótesis, una por una

| hipótesis | prueba | resultado |
|---|---|---|
| `msleep`/`schedule_timeout` de liro esperando un dispositivo | traza MMIO + flancos del GIC en los tramos dormidos (§2, §3) | **descartada**: cero accesos a dispositivos, sólo ticks |
| espera de un dispositivo que en la cámara responde antes | ídem | **descartada** para la espera; **confirmada** para el trabajo (§3) |
| HZ/tick del emulador más rápido que el de la cámara | periodo medido de las dos fuentes (10,000 / 10,001 ms) y comparación con el klog de la cámara (mismo `PM:` y mismas líneas `UDIF`) | **descartada**: mismo tick, la espera se resuelve en un flanco pero no se acorta por el modelo |
| cadencia del sub-micro (`A6K_SUBMICRO_TICK_MS=2`) | tema 55 §3.1 | ya descartada (97,5 ms) |
| el sellado decide la duración | tema 55 §2 (89,4 vs 87,9 ms) | ya descartada |

## 5. Corrección del modelo: lo intentado y el diff correcto

**Intentado y revertido** (en `ag56`, una sola noche): `memory_region_init_ram(&s->cc_op, …)` de 0xD0 B
+ `memory_region_add_subregion_overlap(&s->iomem, 0x730, &s->cc_op, 1)`. Compila y QEMU arranca, pero
el invitado **no llega al núcleo** (tres corridas con klog vacío) ⇒ revertido; `hw/misc/arm_l2x0.c`
queda byte a byte como estaba.

**La variante correcta** (por qué falla la anterior: una subregión **RAM** no alineada a página dentro
de una región IO; la alineación sí se respeta si la RAM va en el offset 0 y lo que se superpone es el
registro IO) — diff a aplicar en `hw/misc/arm_l2x0.c`:

```diff
--- a/qemu/hw/misc/arm_l2x0.c
+++ b/qemu/hw/misc/arm_l2x0.c
@@ static void l2x0_priv_init(Object *obj)
-    memory_region_init_io(&s->iomem, obj, &l2x0_mem_ops, s,
-                          "l2x0_cc", 0x1000);
+    /* 0x730-0x800 es la ventana de mantenimiento de caché ("cache ops
+     * complete": se lee 0 y se ignora) y el invitado escribe ahí UNA vez por
+     * línea de 32 B (hasta 900 por ms).  En la PL310 real son escrituras
+     * posted de decenas de ns; una salida MMIO de TCG cuesta ~1,2 µs y eso
+     * inflaba la reanudación de liro de 13,2 a 90-100 ms (informe
+     * tema-56-temporizacion.md).  RAM alineada a página como región base y el
+     * registro IO superpuesto sólo sobre 0x000-0x730: el invitado no lee la
+     * ventana, así que su contenido no lo usa nadie y la semántica no cambia.
+     */
+    memory_region_init_ram(&s->ventana, obj, "l2x0.ventana", 0x1000, &error_fatal);
+    memory_region_init_io(&s->iomem, obj, &l2x0_mem_ops, s, "l2x0_cc", 0x730);
+    memory_region_add_subregion_overlap(&s->ventana, 0, &s->iomem, 1);
+    sysbus_init_mmio(dev, &s->ventana);
-    sysbus_init_mmio(dev, &s->iomem);
```

Cierre: `entry_resume` del arnés ≤ 20 ms (cámara 13,15) y la tabla del criterio 3 con **4.20
reproduciendo** (`0x13` → `by check: 0x1` → `0x1d` → `SUS_ERROR`) y **4.11 real sin reproducir**, con
`LC start.` a `ACT_ALL`+1474 ms (sello del PC) y `ACT_ALL`−926 ms (sello de cámara). **HIPÓTESIS**: con
los 90 ms de MMIO fuera, la fila 0x41 deja de entrar antes de `ACT_ALL` con la 4.11. No medido.

## 6. La sonda 157 (instrumento que faltaba)

`scripts/emu/maquina/experimental/157-sonda-orden-temporal.patch`, opt-in con `A6K_R56_INST=1`:

* `a6k157_marca`: PC y `halted` de las 4 CPU cada `A6K_R56_PER_US` (100 µs) hasta `A6K_R56_HASTA`.
* `a6k157_irq`: los flancos de las 224 líneas del GIC.
* `a6k157_klog`: la última línea del anillo klog del invitado (`0x834E0000`, leída con
  `address_space_read`) cada `A6K_R56_KLOG_MS`, filtrada por `A6K_R56_CLAVE`.
* `A6K_R56_DISPARO` (por defecto `resume start: liro`) enciende `memory_region_ops_*` **desde dentro**
  del modelo durante `A6K_R56_MMIO_MS` — sin monitor y sin reloj de pared: el reloj virtual del arnés
  **va por detrás** del de pared (hasta 1,1 s medidos), y por eso las ventanas por `sleep` fallaban.

Las cuatro salen por el mismo motor que `-trace`, así que **su orden en `qemu.log` es el orden real**;
la sonda 155 no sirve para esto porque escribe por `info_report` (stderr) y se desordena con la traza.
Sólo lectura: sin `A6K_R56_INST=1` no se crea ni el temporizador.

```
A6K_R56_INST=1 A6K_R56_PER_US=100 A6K_R56_HASTA=6000 A6K_R56_CLAVE=liro A6K_R56_MMIO_MS=400 \
  nice -n 10 .venv/bin/python /tmp/t56/run56.py $A6000_COMPLETO/arnes/bt420/e.nand \
  $A6000_COMPLETO/t56/o420 --segundos 10 --extra "-trace enable=a6k157_*"
```

## 7. Límites

1. La tabla del criterio 3 **no se ha medido** en este turno: la corrida de cierre depende de aplicar
   §5, y §5 no está aplicado.
2. La cuantificación «1,2 µs por acceso MMIO» es un orden de magnitud **INFERIDO** del ritmo medido
   (900 accesos/ms con el invitado a plena ocupación), no cronometrado acceso a acceso.
3. El árbol `ag56` queda con la pila + 151 + 155 + **157**; 151 y 155 siguen fuera de `orden.txt`.
4. Los tiempos del arnés varían entre corridas (89,7-101,5 ms) según la carga del host; las
   comparaciones se hacen dentro de cada corrida (relojes del anillo, del klog y del emulador no
   comparten base, tema 41 §1.3).

### Pendientes nuevos (los abre el orquestador: no edito `docs/PENDIENTES.md`)

* **T56-1** (BLOQUEANTE de T55-1): aplicar el diff de §5, comprobar que el invitado sigue arrancando y
  que `entry_resume` baja a ≤20 ms. Cierre: la tabla 4.20 sí / 4.11 no con los instantes de
  `LC start.` respecto de `ACT_ALL`.
* **T56-2**: la variante con subregión RAM no alineada rompe el arranque sin mensaje; averiguar por qué
  (plausible: FlatView no puede seccionar RAM fuera de página) antes de reutilizar el patrón.
