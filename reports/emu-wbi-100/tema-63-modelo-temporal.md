# Tema 63 — Modelo temporal del resume de liro: los 47,3 ms dormidos, los 42,1 ms de trabajo y el tick de 10 ms

| | |
|---|---|
| Caso | EMU-WBI-100 / CAM-418 · **estático sobre fuentes y volcados ya en disco**, sin QEMU y sin cámara |
| Fecha | 01-12-2026 |
| Estado | **CERRADO en el modelo y en la predicción**; la predicción **no medida** (no se lanza QEMU en este turno) |
| Encargo | T56-3 / T54-3: cerrar el modelo de tiempo que explica 47,3 + 42,1 ms y predecir cuánto baja `entry_resume` sin el coste MMIO de `l2x0_cc`; comprobar si el tick de 10 ms basta por sí solo |
| Parches | **ninguno mío** (no he tocado el árbol de QEMU). La corrección que se predice aquí ya existe como `scripts/emu/maquina/158-l2x0-ventana-cache-ram.patch` (ventana `0x730-0x800` como RAM), **fuera de `orden.txt`** todavía, y el medidor como `experimental/159-contador-region.patch` + `scripts/wbi/mmio_region.py` (tema 76). Ni 158 ni 159 están compilados ni corridos |
| Test | `arnes/tests/test_emu_wbi_63_modelo_temporal.py` (6 casos, **en verde**; no necesita firmware) |
| Aritmética | `arnes/analysis/emu-wbi-100/tema-63/modelo.py` — reproduce **todos** los números de este informe |
| Fuentes | klogs de `arnes/analysis/emu-wbi-100/{tema-21,tema-31,tema-34}` · `liro.ko` de `firmware/extracted/fw321/…/kmod/` · `linux-3.0.27` (`arch/arm/mach-cxd4132/cache-pl310.c`, `arch/arm/mm/dma-mapping.c`) · `a6000-qemu/qemu/hw/{misc/arm_l2x0.c,timer/cxd4115_timer.c,arm/sony_a6000.c}` · `a6000-qemu/run.sh` |
| Citas | los números de la **cámara** son los que publica el tema 56 §1; su `kl.txt` **no está en disco hoy** y no se pueden reverificar (§10.1) |
| Contraste | `tema-59-alineacion-ram.md` (§0.3, §3): con el parche **158 tal como está escrito el acceso a `0x770` sigue siendo una salida MMIO** (la página se degrada a subpágina). Eso **no refuta** el modelo de este informe, pero sí cambia lo que se puede esperar de 158 — ver el recuadro de §7.3 |

Etiquetas: **MEDIDO** · **VERIFICADO EN BYTES** · **INFERIDO** · **HIPÓTESIS**.

---

## 0. Respuesta corta

1. **El tramo que se mide no es `entry_resume` de av-cam: es una espera.** `liro_resume` imprime
   `entry_resume:43541078(1)` y a continuación hace `wake_up_process` del hilo *liroapp* y **se bloquea en
   `wait_for_completion`**; el hilo liroapp llama al stub de 4 instrucciones de av-cam (`0x43541078`), que
   despacha la lista de callbacks de `0x4356082c`. Los 13/90 ms son **la latencia de esa espera**, no el
   coste del stub. **VERIFICADO EN BYTES** (§1).
2. **Los 89,7 ms se parten en cuatro tramos medidos** (`r420c`, marcas del anillo y del klog de la misma
   corrida): `t0` 0,241 · **`t1` 77,585** (los callbacks de av-cam) · **`t2` 11,878** (`complete()`→ el que
   espera vuelve) · `t3` 0,021. El «47,3 ms dormido» del tema 55 = **35,5 ms de cola de `t1` + los
   11,9 ms de `t2`**; el «42,1 ms de trabajo» cae entero dentro de `t1`. **MEDIDO** (§3).
3. **El exceso (76,6 ms) es ejecución inflada, no espera, y el tick no lo explica.** `t1` escala con la
   velocidad del invitado en las tres corridas en disco (ratio `entry_resume`/`cp_backup` = 34,0 / 38,5 /
   33,2 con el host 3× más lento), y un ajuste `entry_resume = B + A·cp_backup` da **B = 15,0 ± 22,5 ms**
   (IC95 ± 97) con R² = 0,983: **un término fijo de espera de 47,3 ms no cabe en los datos** (la suma de
   residuos² se multiplica por 3). **MEDIDO** (§3, §5).
4. **El tick de 10 ms solo no puede explicar el exceso: hace falta que el trabajo sea ~7,7 cuantos más
   lento.** E = 76,575 ms = 7,66 cuantos de 10,000 ms; la cámara entera (13,15 ms) son 1,31 cuantos. Con
   **el mismo binario, la misma HZ y el mismo tick** (§2), un número de esperas fijado por el código se
   vería igual en la cámara. El tick **amplifica** (≈10 ms por unidad) pero la unidad la fija el trabajo. (§5)
5. **Predicción sin QEMU, si `l2x0_cc` deja de costar salida MMIO: `entry_resume` cae de 89,7 ms a
   ≈ 11 ms** (envolvente **[0,3; 16,5]**, intervalo de predicción **[5; 13]**), es decir **Δ = −77,9 ms,
   −87 %** (Δ ∈ [−84,7; −76,7] con esa predicción). El criterio de cierre del tema 56 (≤ 20 ms) se cumple
   en **todas** las ramas vivas. **Ojo:** la premisa («el acceso deja de costar salida MMIO») **no la
   cumple** el parche 158 tal como está escrito (tema 59: la página sigue en subpágina ⇒ sigue habiendo
   salida); la predicción es del contrafactual ideal, no de 158. (§7.3)
6. **Lo que esta corrección NO arregla**: el desfase de fase `LC start.` − `ACT_ALL` (cámara +1 474,0 ms,
   arnés −1 092,2 ms). La caída de 77,9 ms cierra el **3,0 %** de esos 2 566 ms. Es condición necesaria, no
   suficiente, para T55-1. (§8)

---

## 1. Qué se mide exactamente (y por qué «entry_resume» engaña)

`liro.ko` de la 3.21 (`firmware/extracted/fw321/…/kmod/liro.ko`, ELF32 REL con `.symtab` completa) tiene
`liro_resume` en `0xE8` y `thread_resume` en `0x8F4`. Desensamblado y resuelto con la tabla de
relocalizaciones (`R_ARM_CALL` y literales de `.rodata.str1.1`) — **VERIFICADO EN BYTES**:

```
liro_resume (0xE8):                                        thread_resume (0x8F4), corre en el hilo liroapp
  printk  "[LIRO]: liro resume"                              boot_time_add "liro thread_resume start"
  boot_time_add "LIRO resume start"                          blx [[ctrl+0x2c]+0x1c]   <-- av-cam 0x43541078
  pm_get_state()!=4 -> salta el bloque WBI                   boot_time_add "liro thread_resume end"
  pm_is_mem_alive()!=0 -> no copia                           complete(&ctrl[0x3c])
  printk  "ft_backup …" / "cp_backup …"
  memcpy ft (836 B), memcpy cp (1 416 487 B)
  boot_time_add "cache maint start"
  ___dma_single_cpu_to_dev(cp, size, 1)      <-- mantenimiento de caché
  boot_time_add "cache maint end";  vfree ×2
  printk  "[LIRO]: entry_resume:%p(%d)"
  boot_time_add "liroapp resume start"
  kthread_bind / os_tsk_setprio / __init_waitqueue_head
  wake_up_process(ctrl[0x38])
  boot_time_add "wait for liroapp resume"
  wait_for_completion(&ctrl[0x3c])           <-- AQUÍ SE DUERME
  boot_time_add "liroapp resume end"
  printk  "[LIRO]: liro resume complete"
```

Consecuencias que cambian la lectura de los temas 52/54/55/56:

1. **La medida `entry_resume → liro resume complete` es la espera de `liro_resume`**, no el coste de
   `entry_resume` de av-cam: éste son 4 instrucciones (tema 55 §1) y **se ejecuta dentro de `t1`**.
   **VERIFICADO EN BYTES**.
2. **El que duerme es el hilo de PM** (CPU 0 en el anillo) y **el que trabaja es el hilo liroapp**
   (CPU 3), que es quien corre los callbacks de av-cam. **MEDIDO** (anillo `tema-34/bt.txt`: `0: wait for
   liroapp resume` → `3: liro thread_resume start` → `3: liro thread_resume end` → `0: task1_exit` →
   `0: liroapp resume end`).
3. `wait_for_completion` **(sin timeout)** no cuantiza por sí mismo: la cuantización tiene que estar en el
   **productor** o en el **despacho de las tareas de liro**. `liro.ko` implementa un μITRON sobre kthreads y
   **todas** sus esperas con plazo usan `hwtimer_schedule_timeout` (9 sitios: `twai_sem`, `tslp_tsk`,
   `dly_tsk`, `twai_flg`, `trcv_mbx`, `tsnd_mbf`, `trcv_mbf`, `tget_mpf`, `tget_mpl`) ⇒ granularidad de
   tick. **VERIFICADO EN BYTES** (relocalizaciones de `.rel.text`).

---

## 2. Los dos relojes del emulador

| # | Reloj | Qué es | Fuente |
|---|---|---|---|
| 1 | **reloj de pared** | `run.sh` **no** pasa `-icount` ⇒ `QEMU_CLOCK_VIRTUAL` **es** el reloj del host mientras la VM corre. Por eso el invitado mide 89,7 ms de verdad, y por eso **un `msleep` de 10 ms dura 10 ms de host con cualquier carga** | **VERIFICADO EN BYTES** (`a6000-qemu/run.sh` no contiene `icount`; `sony_a6000.c` no lo activa) |
| 2 | **tick de 10 ms** | lo **programa el invitado** (canal a 1 MHz con comparación a 10 000): `irq 153/156` y `irq 157`, **10,000-10,006 ms** medidos, desfasados **5,768 ms** | **MEDIDO** (tema 56 §2) + **VERIFICADO EN BYTES** (`hw/timer/cxd4115_timer.c`: la frecuencia sale de los registros del canal) |

De ahí la **estructura temporal obligatoria** de cualquier magnitud del tramo:

```
T = (término de ejecución) · velocidad_del_host  +  (término de espera)  +  ruido
```

y dos consecuencias operativas:

* el término de espera **no** escala con la velocidad del host (es una cota inferior de 4,232 ms por
  oportunidad de despertar, peor caso 10 ms);
* el término de ejecución **sí** escala, y el propio invitado da el patrón: el `memcpy` de `cp_backup`
  (1 416 487 B) tarda 2,57-16,97 ms según la corrida y la máquina ⇒ **factor de velocidad medido entre
  cámara y arnés = 2,11 … 6,60 (mediana 6,45)** a favor del arnés. **MEDIDO**.

> Con `-icount` todo esto sería distinto (el reloj avanzaría con las instrucciones y una CPU en `hlt` no
> lo movería). No es el caso y conviene dejarlo escrito: **el modelo temporal del arnés es de reloj real**.

---

## 3. Reparto medido: las cuatro piezas y las tres corridas

### 3.1 Anatomía de `r420c` (sonda 155; marcas del anillo y del klog de la misma corrida)

| tramo | duración | qué hay dentro | etiqueta |
|---|---|---|---|
| `t0` print→`liro thread_resume start` | **0,241 ms** | 1 `boot_time_add`, `wake_up_process`, arranque del hilo en otra CPU | **MEDIDO** |
| `t1` `thread_resume` | **77,585 ms** | el stub de av-cam + la cadena de callbacks `0x4356082c` (donde vive el mantenimiento de L2) | **MEDIDO** |
| `t2` `complete()`→`liroapp resume end` | **11,878 ms** | latencia de la vuelta del que espera | **MEDIDO** |
| `t3` → printk `liro resume complete` | **0,021 ms** | `boot_time_add` + `printk` | **MEDIDO** |
| **total** | **89,725 ms** | tema 55 publica 89,7 | **MEDIDO** |

El corte del tema 55 (3 132,6 ms) cae **dentro de `t1`**: «42,1 ms de trabajo» = primeros 42,118 ms de `t1`
y «47,3 ms dormido» = **35,467 ms de cola de `t1` + 11,878 ms de `t2`**. Es decir: **lo dormido no es un
bloque aparte al final, es la segunda mitad del callback más la vuelta de la espera**. **MEDIDO**.

### 3.2 Las tres corridas en disco y el ajuste

| corrida | `cp_backup`→`entry_resume` (ms) | `entry_resume`→`complete` (ms) | ratio | `PM: early resume` (ms) |
|---|---|---|---|---|
| `tema-31` | 2,570 | **87,293** | 34,0 | 0,498 |
| `tema-21` | 4,144 | **159,671** | 38,5 | 1,247 |
| `tema-34` | 8,027 | **266,189** | 33,2 | 1,030 |
| cámara 4.20 (cita, tema 56) | 16,970 | **13,150** | 0,77 | — |

**MEDIDO** (los tres klogs están en `arnes/analysis/emu-wbi-100/`). El host varía 3,1× entre la corrida
más rápida y la más lenta y **el ratio se mantiene en 33-38**: el tramo es **ejecución**, no espera.
Ajuste de mínimos cuadrados (3 puntos, `modelo.py` §2):

```
entry_resume  =  15,0 ± 22,5  (IC95 ±96,8)   +   31,77 ± 4,15 · cp_backup        R² = 0,983
```

El término independiente **B** es lo único que puede ser espera invariante. Contraste de modelos
(sumas de residuos²): `B=0` → 391,5 · `B=15,0` → 271,6 · **`B=47,3` → 833,3**. **Un término fijo de 47,3 ms
empeora el ajuste 3×**: los datos no lo soportan (con n=3 el intervalo de B es ancho, ±22,5 a 1σ, y por eso
§5 no se apoya sólo en esto).

---

## 4. El término de trabajo: una escritura MMIO por línea de 32 B

**Mecanismo, VERIFICADO EN BYTES en tres ficheros:**

* Kernel 3.0.27 de Sony, `arch/arm/mach-cxd4132/cache-pl310.c`:
  ```c
  static void pl310_inv_range(unsigned long start, unsigned long end) {
      for (addr = start; addr < end; addr += CACHE_LINE_SIZE)
          writel(addr, PL310_REG(L2X0_INV_LINE_PA));      /* 0x770 -> 0xF8002770 */
      cache_sync();                                        /* 0x730 -> 0xF8002730 */
  }
  ```
  Offsets de `arch/arm/include/asm/hardware/cache-l2x0.h`: `CACHE_SYNC 0x730`, `INV_LINE_PA 0x770`,
  `CLEAN_LINE_PA 0x7B0`, `CLEAN_INV_LINE_PA 0x7F0`; base `A6K_L2C_BASE = 0xF8002000` en
  `hw/arm/sony_a6000.c:87` ⇒ `0xF8002770` de la traza = `INV_LINE_PA`, y `0xF80027b0` = `CLEAN_LINE_PA`.
  **VERIFICADO EN BYTES** en los tres ficheros.
  Es el `outer_inv_range` con el que se invalida en L2 un búfer que escribió un dispositivo antes de
  leerlo en CPU. **Una salida MMIO por cada 32 B.**
* Modelo, `hw/misc/arm_l2x0.c` (líneas 71 y 119): `offset >= 0x730 && offset < 0x800` →
  *read* devuelve 0 y *write* se **ignora**. Los accesos no cambian ni un byte del estado: sólo cuestan.
  Es exactamente lo que corrige `scripts/emu/maquina/158-l2x0-ventana-cache-ram.patch` (RAM alineada en la
  base + alias del registro IO en `[0x000,0x730)` y `[0x800,0x1000)`, que deja vivos los registros que sí
  importan: `0xC00/0xC04`, `0x200-0x21C`, `0xF40/0xF60/0xF80`). **VERIFICADO EN BYTES** en el parche.

**Aritmética (todo con las constantes medidas del tema 56 §3 y de `modelo.py` §6):**

| magnitud | valor | de dónde |
|---|---|---|
| accesos a `l2x0_cc` en el tramo trazado | 254 385 en 320 ms | **MEDIDO** (sonda 157) |
| ritmo sostenido en el bucle | **900 accesos/ms** ⇒ **1,11 µs por acceso** | **MEDIDO** (ritmo) + **INFERIDO** (coste) |
| coste del mismo bucle en el invitado | 4 instrucciones ≈ 10 ns ⇒ **el 99,1 % del coste es la salida MMIO** | **INFERIDO** |
| accesos que caben en 89,7 ms | 80 752 | cálculo |
| accesos necesarios para explicar 76,6 ms | **68 917 = 2,10 MiB de líneas** | cálculo |
| fracción de los 254 385 que cae dentro del tramo | 27 % | cálculo |
| coste por línea en la cámara, si hiciera esos mismos accesos | ≤ 191 ns ⇒ **penalización ≥ 5,8×** (~28× con 40 ns/línea) | cálculo + **INFERIDO** |

Dos comprobaciones de consistencia que refuerzan el cuadro:

* El `cp_backup` (1,42 MB = 44 265 líneas) tarda **2,57-8,03 ms** en el arnés: si pasara por
  `pl310_inv_range` serían 49 ms ⇒ **ese camino no hace mantenimiento de L2 por línea** (usa L1/CP15, que
  en TCG cuesta ns). Es coherente con la traza: las escrituras a `0x7b0` (clean) son ~400 y las de `0x770`
  (invalidate) son 250 000. **INFERIDO** a partir de los recuentos del tema 56 §3.
* Los ~400 accesos a `0x730` son exactamente los `cache_sync()` de cada llamada a `inv_range`: ≈400
  llamadas de invalidación en la fase. **INFERIDO**, encaja con el bucle de §4.

---

## 5. ¿Puede el tick de 10 ms explicar el exceso por sí solo? (aritmética explícita)

**Exceso a explicar:** E = 89,725 − 13,15 = **76,575 ms** (ambos extremos **MEDIDO**; el segundo es cita
del tema 56).

| paso | cuenta | resultado |
|---|---|---|
| 1 | E / 10,000 ms | **7,66 cuantos** |
| 2 | E / 4,232 ms (hueco mínimo entre las dos fuentes) | 18,1 huecos |
| 3 | presupuesto de la cámara: 13,15 / 10,000 | **1,31 cuantos** |
| 4 | si el tick fuese la causa, el **mismo** código tendría que gastar | **6,35 cuantos más** en el arnés que en la cámara |
| 5 | cota dura de la parte dormida (medida en `r420c`) | **47,345 ms = 62 % de E**; los otros 29,2 ms son trabajo |

**Veredicto: NO.** Con estas piezas:

1. **El tick no es un parámetro del modelo, es del invitado** (§2, `cxd4115_timer.c`: frecuencia y
   comparación salen de registros que escribe el guest) y **HZ la fija el kernel, igual en las dos
   máquinas** — es el mismo driver y no hay ninguna diferencia de modelo en esa materia. Por tanto un
   número de `msleep`/`wait_event_timeout` **fijado por el código** se contaría igual a los dos lados; con
   la HZ de 10 ms que mide el arnés, la cámara **entera** (13,15 ms) son 1,31 cuantos y no caben 6,35 más.
   *(Si la cámara tuviera otra HZ habría que rehacer el paso 3; no hay forma de comprobarlo con lo que hay
   en disco hoy — ver §10.1 — pero el argumento 3 de abajo no depende de él.)*
2. Por tanto, para que el tick explique E, el **número de esperas tiene que depender del progreso del
   trabajo** (un `poll` cuya condición no se cumple). Es decir: el tick es un **amplificador de ganancia
   ≈10 ms por unidad**, no la causa. La causa tiene que estar en por qué el trabajo tarda 7 unidades más.
3. **Cota dura:** aunque *todo* lo dormido fuese atribuible al tick, sólo cubre **47,3 de 76,6 ms (62 %)**;
   los 29,2 ms restantes caen en tramos en los que el invitado **está ejecutando** (los PC del tema 55 §3
   son decenas de funciones distintas). Y el ajuste de §3.2 dice que ese «dormido» **escala con el host**,
   luego ni siquiera es invariante.
4. **Comprobación independiente (la que aporta este tema):** si la espera fuese un término fijo, al
   acelerar el host el término fijo pesaría **más** y el ratio `entry_resume`/`cp_backup` **subiría**.
   Medido en tres corridas con el host 3,1× más rápido entre extremos: **34,0 / 38,5 / 33,2** — plano. Con
   un término fijo de 47,3 ms y la misma pendiente que ajustan los datos, la corrida rápida habría salido
   en **115,0 ms (ratio 44,8)** en vez de los **87,3 (ratio 34,0)** medidos. **MEDIDO** + cálculo.

**Lo que el tick SÍ explica** (y hay que decirlo): el suelo y la granularidad. Cualquier espera del camino
cuesta entre 4,232 y 10 ms **en las dos máquinas**; por eso la cámara, que hace «lo mismo», no baja de
~10-13 ms, y por eso el arnés no podrá bajar de ahí aunque el MMIO desaparezca. Ese es el puente entre el
modelo y la predicción de §7.

---

## 6. El modelo

```
entry_resume(corrida) = t0 + t3  +  C  +  W
                        └──┬──┘    │     └── espera cuantizada por el tick: W = j · (4,232 … 10) ms
                   0,262 ms     └── cómputo de los callbacks de av-cam, escalado 1/s con la velocidad del
                (MEDIDO)            host (s = 2,11 … 6,60 medido con el memcpy de cp_backup)

C = C_cam / s         con  C_cam ∈ [0,15 ; 13,15] ms   (no observable: el kl.txt de la cámara falta;
                          0,15 = 13,15 − 10 de tick − 3 de L2 a 40 ns/línea, es la cota más baja)
N_MMIO = E / 1,11 µs   (accesos que tendrían que caer dentro del tramo para explicar E: 68 917)
```

**Validación (no circular):** con `s` y `C_cam` fijados por medidas independientes, el modelo reproduce
las tres corridas con R² = 0,983 y los 89,7 ms de `r420c` con los cuatro tramos del anillo (§3.1).

**Lo que el modelo NO dice:** cuántas vueltas da el `poll` del productor. Es el único grado de libertad que
queda, y es justo el que decide si la rama buena o la mala de §7 es la que ocurre. Lo acota la cámara:
como su **total** es 13,15 ms, su poll no puede dar más de **1** vuelta (si diera 5, su suelo serían 50 ms).

---

## 7. Predicción sin QEMU: cuánto baja `entry_resume` deja de pagar MMIO

Supuesto del encargo: los accesos a `l2x0_cc` dejan de costar salida MMIO (RAM encima, variante §5 del
tema 56). Entonces **`N_MMIO` desaparece** y quedan sólo `C` y `W`.

| rama | qué supone | `entry_resume'` (ms) | caída Δ (ms) |
|---|---|---|---|
| **A** | la espera desaparece (el poll acierta a la primera) | **0,26 … 6,48** | 83,2 … 89,5 |
| **B** | queda **un hueco** entre las dos fuentes (4,232-5,768 ms) | **5,26 … 11,48** | 78,2 … 84,5 |
| **C** | queda **un tick entero** (10 ms): es lo que gasta la cámara | **10,26 … 16,48** | 73,2 … 79,5 |
| D | la espera **no** baja (poll de vueltas fijas) | 53,8 | 35,9 |
| — | **D queda DESCARTADA**: la cámara entera son 13,15 ms < los 47,3 ms de espera | | |

### Predicción

> **`entry_resume` baja de 89,7 ms a ≈ 11 ms** (estimación central: rama C con `C_cam` ≈ 10 ms →
> 0,26 + 10/6,45 + 10 = **11,8 ms**).
> **Intervalo de predicción: [5 ; 13] ms** (extremos de las ramas A y B con `C_cam` alto y suelo de la
> rama B = 5,26 ms).
> **Envolvente teórica: [0,3 ; 16,5] ms** (las tres ramas completas).
> **Δ = −77,9 ms (−86,8 %)**, con Δ ∈ **[−84,7 ; −76,7] ms** en el intervalo de predicción y
> [−89,5 ; −73,2] ms en la envolvente.
> El criterio del tema 56 (**≤ 20 ms**) se cumple en A, B y C; sólo lo incumpliría D, descartada.

Por qué la central es la C y no la A: **el único componente medido que no es ejecución es `t2` = 11,878 ms**
(§3.1) — el que espera tarda 11,9 ms en volver después de que el productor llame a `complete()`, y eso es
≈ 2 huecos / 1 tick + 1,9 ms. **HIPÓTESIS** (no medida): `t2` es latencia de despacho del μITRON de liro,
que sólo reparte en su tick; si es así, **sobrevive** a la corrección del MMIO y fija el suelo en ~10-12 ms.
Si `t2` fuese en realidad trabajo del modelo, la rama buena es la A y la caída sería de 89,5 ms.

### 7.3 Qué de esto se le puede pedir al parche 158 (y qué no)

El encargo pide el contrafactual «si los accesos dejan de costar salida MMIO». **Eso no es lo que hace el
parche 158**, y hay que decirlo antes de que alguien mida y concluya mal:

* el registro del PL310 (`0x000-0x72F`) y la ventana (`0x730-0x7FF`) están **en la misma página de 4 KiB**
  (`0xF8002000`) por mapa del SoC; QEMU despacha a granularidad de página y no hay camino rápido parcial,
  así que la página se degrada a **subpágina** y **cada acceso sigue pagando una salida MMIO**
  (tema 59 §0.3, §3 — **VERIFICADO EN CÓDIGO** + **MEDIDO EN EL MODELO** con el simulador del test);
* con la página entera como RAM el registro desaparece y el invitado lee 0 en `CACHE_ID`, `AUX_CTRL`,
  `0xC00/0xC04`, `0x200-0x21C` (tema 59 §3, caso 6) ⇒ no es una opción.

**Predicción P2 (la del 158):** `entry_resume` **no baja**; puede subir un poco, porque el camino nuevo
(`io_writex` → `subpage_write` → `flatview_write` → `memcpy` + dirty) hace más trabajo por acceso que el
actual (`l2x0_priv_write` retorna en la primera línea). Estimación: **90-105 ms**, es decir igual.
**Si con 158 sale ≤ 20 ms, este informe se equivoca** y hay que buscar el mecanismo (tema 59 §3 deja la
prueba falsable: los `memory_region_ops_write` a `0xf8002770` caen a 0 y pasan a
`memory_region_subpage_write`, que no cambia el número de salidas).

**Predicción P1 (la del encargo, contrafactual puro):** si el acceso no costase salida —lo que exigiría
otro mapa o una optimización de TCG, **no** el 158—, `entry_resume` = **11 ms**, intervalo **[5 ; 13]**.
Las dos predicciones son compatibles: P1 habla del coste por acceso, P2 de si 158 lo quita (no lo quita).

**Robustez y un aviso sobre el criterio:** la predicción es para un host en el rango medido (2,1-6,6×
más rápido que la cámara en cómputo). La **caída** es robusta porque el 97 % de lo que desaparece es MMIO
(**≥ 73 ms de los 76,6 de exceso en todas las ramas**), pero el **valor absoluto** no: `C` escala con el host, y en un host 3×
más lento que el peor medido la rama C se iría a **≈ 29 ms** y el criterio «≤ 20 ms» del tema 56 **no** se
cumpliría aunque el diff fuese correcto. Por eso la comprobación de §9 usa el cociente
`entry_resume/cp_backup`, que es invariante a la carga del host.

---

## 8. Lo que esta corrección **no** arregla

| magnitud | cámara 4.20 | arnés | tras la corrección |
|---|---|---|---|
| `entry_resume` | 13,15 ms | 89,73 ms | **≈ 11 ms** ✅ |
| `LC start.` − `ACT_ALL` | **+1 473,96 ms** | **−1 092,2 ms** | hueco 2 566,2 ms → cierra **3,0 %** (quedan 2 488 ms) ❌ |

El desfase de fase del LC (tema 53/54/55) **no** se cierra con esto: la corrección devuelve 77,9 ms de los
2 566 ms que faltan. Quien integre T56-1 debe esperar que la tabla del criterio 3 siga saliendo «mal» en
la 4.11 después de aplicar el diff, y **no** concluir que el diff no sirvió: sirve para que `entry_resume`
deje de ser un artefacto de 90 ms, no para mover la fase. **INFERIDO** de los números de §7 y del tema 55 §4.

---

## 9. Cómo verificarlo (procedimiento exacto; **no** lo he ejecutado)

1. **Previo, y con 158 sólo:** dar de alta `scripts/emu/maquina/158-l2x0-ventana-cache-ram.patch` en
   `orden.txt` y montar con el contador `159` activo (`scripts/wbi/mmio_region.py`). Lo que hay que
   registrar de esa corrida **no es el tiempo** (P2 dice que no baja), sino **el reparto de eventos**: los
   `memory_region_ops_write` a `0xf8002770` deben caer a ~0 y aparecer como
   `memory_region_subpage_write`; y el contador da **cuántos accesos caen dentro de la ventana**, que es lo
   único que hoy es cálculo mío (27 % de los 254 385).
   **No usar esa corrida para validar el modelo**: 158 no quita la salida MMIO (§7.3).
2. Corrida limpia con la NAND 4.20 del PC, **sin sondas**:
   `nice -n 10 .venv/bin/python scripts/emu/completa.py registro $A6000_COMPLETO/arnes/bt420/e.nand <dir> --segundos 25`
3. Medir en `<dir>/klog.txt` los **tres** números que este informe usa (`cp_backup`, `entry_resume`,
   `liro resume complete`) y compararlos con la predicción **normalizados por `cp_backup`**:
   `entry_resume/cp_backup` debe pasar de **33-38** a **1,5-4,6** (rama C) o **0,1-2,5** (rama A), según
   la velocidad del host de ese día. Este cociente es la prueba limpia: no depende de la carga del host.
4. Criterio de éxito de T56-1: `entry_resume` ≤ 20 ms **y** `entry_resume/cp_backup` < 6. Si 158 deja el
   tiempo en ~90 ms (P2), **el criterio no se puede cumplir con 158** y hay que o bien cambiar el mapa
   (imposible sin tocar el guest) o bien atacar por otro lado (paso 5).
5. **Experimento decisivo del modelo (T63-5, no necesita el contrafactual):** con el modelo de hoy, añadir
   a la rama `0x730-0x800` de `l2x0_priv_write` un **retardo artificial calibrado** (una espera activa de
   ~1 µs por acceso, en un parche de sonda opt-in). Si el modelo es cierto, `entry_resume` debe crecer
   ≈ `N_accesos × 1 µs`: con 68 917 accesos, **+69 ms** (de 90 a ~160 ms). Si no crece, el coste no está
   donde este informe dice y hay que rehacer §4. El mismo parche, con el retardo puesto a 0, sirve de
   control.
6. Test asociado, ya escrito: `arnes/tests/test_emu_wbi_63_modelo_temporal.py` (aritmética y cotas, 6
   casos en verde y sin firmware) más los casos de `test_emu_wbi_56_temporizacion.py` para la tabla del
   criterio 3.

---

## 10. Límites

1. **Los números de la cámara son una cita.** El `kl.txt` de la 4.20 (`…/20261130-420-instalacion/…`) y el
   de la 4.11 **no están en este repo**; 13,15 / 16,97 / 0,699 ms se toman del tema 56 §1 y no se pueden
   reverificar hoy. Todo el informe está construido para que la conclusión **no** dependa de un valor
   exacto suyo: cambia el intervalo, no el signo.
2. **La evidencia cruda de las sondas 155/157 ya no existe** (`~/.cache/a6000-emu/{ag55,ag56}` no está en
   este host). Los repartos `t0..t3` se reconstruyen de las marcas del anillo y del klog que sí están en
   `arnes/analysis/emu-wbi-100/` y de las tablas publicadas por los temas 55/56.
3. **«1,11 µs por acceso MMIO» es INFERIDO** del ritmo sostenido (900 accesos/ms) más el hecho de que el
   bucle del invitado son 4 instrucciones. No está cronometrado acceso a acceso y no lo estará sin QEMU.
4. **El ajuste tiene n = 3** y las tres corridas son de configuraciones de parches distintas (aunque la
   estructura del tramo es la misma): el intervalo de `B` es ancho (±22,5 ms a 1σ). La prueba de que el
   término fijo no es de 47 ms se apoya además en la cota dura de §5 y en la comparación con la cámara.
5. **La rama buena depende de `t2`.** Si `t2` no es latencia de despacho sino trabajo del modelo, la
   predicción baja a la rama A (0,3-6,5 ms). Está etiquetado como **HIPÓTESIS** en §7 y es lo primero que
   hay que mirar cuando haya QEMU: `t2` en tres corridas con cargas distintas — si es constante, es tick.
6. **La cámara no se ha tocado y no se ha ejecutado QEMU.** Este informe no puede aportar medidas nuevas de
   máquina; sólo aritmética sobre las que ya estaban.
7. **La premisa del encargo no es alcanzable con el parche 158** (tema 59 §0.3): mientras el registro y la
   ventana compartan página de 4 KiB, cada acceso paga salida MMIO. La predicción P1 (11 ms) es, por
   tanto, la cota de lo que se ganaría si eso se resolviera (otro mapa o una optimización de TCG), no el
   resultado esperado de T56-1. Quien integre debe leer §7.3 antes de dar el parche por bueno o por malo.

### Pendientes (los abre el orquestador; no edito `docs/PENDIENTES.md`)

* **T63-1** (lo desbloquea T56-1): medir `t2` en tres corridas con carga distinta. Si `t2` = 10-12 ms
  constante ⇒ es tick y la predicción central es 11 ms; si escala con el host ⇒ rama A.
* **T63-2**: sustituir la cita de la cámara por la medida real cuando el volcado `20261130-420-instalacion`
  vuelva a estar en disco: hacen falta los tres números del `kl.txt:209-218` **y** el reparto
  `cache maint start/end` + `wait for liroapp resume` del anillo (`bt.bin`), que es lo que fijaría `C_cam`
  y cerraría el intervalo a la mitad.
* **T63-4**: con el contador `159` (tema 76) medir, **sin 158**, los accesos a `l2x0_cc` dentro de la
  ventana: si son ≈ 69 000 (mi cálculo) el modelo queda confirmado; si son ≤ 10 000, el MMIO no puede ser
  el 100 % del exceso y hay que repartirlo con la rama de espera.
* **T63-3**: si al aplicar el diff sale ≥ 20 ms, instrumentar el productor (no el MMIO): contar las vueltas
  del poll de av-cam con una marca `a6k_bt_add` por vuelta.
