# Tema 31 — Cerrar la cola corta de las oleadas 1-2 (una por una, con medida)

| | |
|---|---|
| Fecha | 1-12-2026 |
| Árbol | `$A6000_COMPLETO=$HOME/.cache/a6000-emu/ag31` (copia COW de `ag26` + `17` + `121`, compilado con `ninja -j2`) |
| Rama | ninguna: el orquestador integra (sin commits, sin push) |
| Parches de máquina nuevos | **ninguno** (los cinco puntos se cierran con medida o con descarte razonado; ver §7) |
| Tests | `tests/test_emu_wbi_31_cola.py` — **17 pasan** |
| Evidencia | `analysis/emu-wbi-100/tema-31/` (con `SHA256SUMS`): `bt.bin`, `bt.txt`, `hechos.json`, `klog-final.txt`, `regs-resumen.txt`, `esram-tras-la-palanca.bin`, `maquina.trazas` (r1), `maquina-r3.trazas` (palanca), `ring-*.bin`, `pool.txt`, `pool-r1.bin`/`pool-r2.bin` (0x40 B de la cabecera del pool en cada corrida) |
| Cámara real | **no se ha tocado** (nada de SWD, USB, flasheo ni NAND real) |

Etiquetas: **MEDIDO** (ejecutado en el emulador o leído en una captura, con ruta), **VERIFICADO EN BYTES**
(offset/fichero/hash), **INFERENCIA** (se deduce del código, se dice de dónde), **HIPÓTESIS** (a probar y cómo).

---

## 0. Resumen: una fila por punto

| Punto | Estado | Medida / evidencia | Conclusión |
|---|---|---|---|
| **(a) `ARNES-SUSP-KEY`** (tema 22) | **CERRADO — el pendiente estaba mal planteado** | Palanca a los 130 s: klog del invitado `PM: Syncing filesystems … done.` → `Freezing user space processes … done.` → `Freezing remaining freezable tasks … done.` → `Suspending console(s)`; CPU0 en `0xC00200DC` (work area de eSRAM, `mov r0,#0 ; mcr p15,0,r0,c7,c0,4 ; b .`), CPU1-3 en `platform_cpu_die+0x50`; y el modelo corta la luz con **`pc ~0xc00200d8`** (el `str` justo antes del `wfi`) | El apagado por palanca **sí completa todo el suspend**, hasta el último paso de Sony en eSRAM. `gic_save` y `PM: late suspend…` no eran testigos válidos (§1). `factor 0x07 = OFF_BY_KEY` (§1.1) |
| **(b) `ARNES-BOOTTIME-17`** (tema 21) | **CERRADO EN NEGATIVO** (el criterio no se cumple; causa medida) | Con `17`+`121`: anillo `WCUN 0x18 0xA8 0x12A 0x40 0x129`; **297 registros** de la etapa 1 + `L: normal load config`; `bt.txt` **no** empieza por `L: BOOT (VER 01.90)`; las 4 primeras ranuras son `EV PIN_NOTIFY`/`EV SET_PANEL_OUT` de la etapa 2 | `121` conserva el anillo y sus 297 entradas, pero **la etapa 2 escribe desde la ranura 0** (su cursor `A[0x20]` viene a 0) y pisa el principio; falta el *takeover* de `0x4018F328` (§2) |
| **(c) `EMU-26-A`** (tema 26) | **CERRADO — no es userland** | `pc 0x3f3a64d4/dc/e4/ec` = `mcmn_drv.ko` (base `0x3f3a4000`) `+0x24d4` = `mcmnd_core_setdrvpwr+0x174`; el patrón de las cuatro `str` es **único** en todo el extracto de la cámara; los registros son `OCTRL(0xD)` `DRV1+4/+8` y `DRV2+4/+8` | Módulo del kernel (la región de módulos de este SoC es `0x3f000000-0x40000000`), **solo escribe**: el latch `io-f0` es fiel, no hace falta modelo (§3.1) |
| **(c) `EMU-26-B`** (tema 26) | **CERRADO** | `estricto=trampa` armado **130 s**: 64 pares `(pa,pc)`, 110 accesos, **máximo `n` = 8** (criterio: ninguno > 1000) | Ningún acceso es un *poll*: el registro latcheado sirve para los 12 bloques del arranque (§3.2) |
| **(d) `NAND-IBB-MARCA-REAL`** | **CERRADO por decisión, no por medida** (la medida exige tocar la cámara: prohibido) | `nand.ko` y `lld.ko` **no tienen un solo inmediato `0xFF`** en `.text` (0 instrucciones en 0x18d00 y 0x8690 B); el modelo escribe `0x00` (`127`: `memset(pg_extra(s, blk, 0), 0x00, XSZ)`) | El valor no tiene semántica para el invitado; `0x00` es el que escribe el propio firmware y satisface las dos convenciones posibles (§4.1) |
| **(d) `NAND-PMBP-LECTOR`** | **PARCIAL** — el invitado enumera `nflasha23`, no se ha podido observar la lectura de `INFO/REGISTERURL` | klog: `nflasha0: p1 p2 … p23` (tabla de particiones del cargador); el shell del invitado se activa con `console=ttyAM1` y sólo aparece tras `init` (§4.2) | Falta la mitad "quién monta `PMHOME`": criterio y comandos exactos en §4.2; no hay parche que dar |
| **(e) `T24-1`** (tema 24) | **CERRADO** (reproducibilidad) + el hueco de 512 KiB queda explicado como **estado, no dispositivo** | Dos arranques independientes desde la misma NAND: base del pool `0x4D000000` **las dos veces** (barrido de la cabecera de `k_uipc_init` en la DDR); la WBI 4.20 sellada en el PC también `0x4D000000`; la cámara `0x40A80000` | La base es reproducible; el desplazamiento de la cámara es su propio historial de arranque: en la WBI, `0x40A00000` es una página del *page cache* de `libsdcom.so` (VERIFICADO EN BYTES) (§5) |

---

## 1. (a) `ARNES-SUSP-KEY` — el apagado por la palanca **sí** llega al final; los testigos estaban mal elegidos

El pendiente decía: «el apagado por interruptor en la UI emulada no completa `dpm_suspend`» y proponía
como criterio de cierre «klog con `PM: late suspend of devices complete` + `gic_save` escrito tras la
palanca». Las dos cosas son imposibles por construcción; lo medido:

### 1.1 El apagado, paso a paso (MEDIDO)

Orden y comando (una sola corrida de 200 s, QEMU matado por PID; `run31.py` es un lanzador privado del
árbol, no va al repo):

```
A6000_COMPLETO=$HOME/.cache/a6000-emu/ag31 .venv/bin/python $A6000_COMPLETO/t31/run31.py \
  ~/.cache/a6000-emu/ag21/arnes/bt419/e.nand $A6000_COMPLETO/t31/r2 \
  --serie 6,12,20,30,45,90,120 --palanca 130 --muestras 4 --cada 15 --pool
```

* **MEDIDO** (traza de la máquina, `analysis/emu-wbi-100/tema-31/maquina-r3.trazas`, corrida gemela r3):
  `t=59 ev=off_datos factor=0x07 next=0x21 off warm wake=018181` → `t=63 ev=decision_off accion=apagado
  next=0x21 sus_error=0` → `t=63 ev=poff factor=7 valid=1`. `0x07` = **`OFF_BY_KEY`**, según la tabla de
  `correcciones.md` C-1 (y no `0x13`/`0x1d`, que es el caso CAM-418 del 4.20).
* **MEDIDO** (klog del invitado, `klog-final.txt`): las últimas líneas son
  `[129.371750] PM: Syncing filesystems ... done.` → `[129.382543] Freezing user space processes ... done.`
  → `[129.414206] Freezing remaining freezable tasks ... done.` →
  `[129.434756] Suspending console(s) (use no_console_suspend to debug)`.
* **MEDIDO** (registros de las cuatro CPU, cuatro muestras a 145/160/175/190 s, `regs-resumen.txt`):
  CPU0 `R15=0xc00200dc`, `R13=0xc0020000`; CPU1-3 `R15=0x40283cf8`, `R14=0x40283cd0`. Estable.
  * `0x40283cf8` = `platform_cpu_die+0x50` y `0x40283cd0` = `platform_cpu_die+0x28`
    (**VERIFICADO EN BYTES** contra `docs/reference/kernel_syms.txt`: `platform_cpu_die` en `0x40283ca8`,
    siguiente símbolo `write_pen_release` en `0x40283d4c`): las secundarias quedan **apagadas** por
    `disable_nonboot_cpus()`, como en cualquier suspend.
  * `0xC0020000` es la **work area de suspend** del SoC: `CXD90014_ESRAM_BASE 0xc0000000` (16 MiB) y
    `CXD90014_SUSPEND_WORKAREA 0x00020000` (**VERIFICADO EN BYTES** en
    `…/mach-cxd90014/include/mach/{platform.h,bootram.h}`); el modelo la implementa como RAM normal
    (`sony_a6000.c`: `memory_region_init_ram(&s->iram, … 16 MiB)` en `0xC0000000`).
* **MEDIDO** (volcado de la eSRAM en el mismo estado, `esram-tras-la-palanca.bin`): en `+0x20000` hay código
  que empieza por `mrc p15,0,r0,c1,c0,0 ; bic r0,r0,#1 ; mcr p15,0,r0,c1,c0,0` = **MMU fuera** y sigue con
  escrituras a un bloque de registros y esperas de estado; en el `pc` de la CPU0:

  ```
  c00200d8: str  r1, [r0]            ← la última escritura (registro de la work area)
  c00200dc: mov  r0, #0
  c00200e0: mcr  p15, 0, r0, c7, c0, 4   ; wfi
  c00200e4: b    #0xc00200e0             ; bucle
  ```

  **INFERENCIA** (no medida byte a byte): ese código es la cola de `cxd90014_cpu_suspend()` de `sleep.S`
  (guarda CP15, apaga MMU, programa el apagado y acaba en `wfi`), copiada a la work area por el propio
  invitado. La primera instrucción del volcado **sí** coincide con el binario del kernel
  (`vmlinux.bin` VA `0x4034bfa0`, dentro de `.init.text`), pero los 512 B siguientes no son una copia
  literal (el invitado los parchea al instalarlos), así que no se afirma la identidad función a función.
* **MEDIDO** (log de la máquina, `r3/vm/qemu.log`): `power-off line p0.10 low (pc ~0xc00200d8, off request
  0x40)` y después `sub-micro power off (factor 7, warm, wake 01 81 81)`. Es decir: **el modelo corta la
  corriente teniendo la CPU exactamente en la instrucción anterior al `wfi`**, que es lo que hace la cámara
  (el sub-micro baja p0.10 y el SoC se queda dormido con la DDR en self-refresh).

**Conclusión.** `cxd90014_cpu_suspend()` (`sleep.S`) sólo se invoca desde `_cxd90014_pm_enter()` — esto es,
desde `suspend_ops->enter`, que en `suspend_enter()` va **después** de `syscore_suspend()` (FUENTE:
`…/mach-cxd90014/pm.c` líneas 163-200 y 255-258, y `register_syscore_ops` en `core.c:256`). Con la CPU en
la work area, el suspend **ha pasado de syscore**. No hay cuelgue: es el estado final correcto de una
cámara apagada. Lo que faltaba era un modelo de "despertar", no un modelo de suspend.

### 1.2 Por qué los dos testigos del tema 22 mentían

1. **`PM: late suspend of devices complete` no puede aparecer**: `suspend_console()` (que imprime
   justo la línea `Suspending console(s) (use no_console_suspend to debug)`) **apaga la consola**, y en
   `suspend_enter()` se llama antes que `syscore_suspend()`. A partir de ahí el kernel no imprime nada más
   hasta el `resume`. (Queda una duda menor, §8: en `klog-final.txt` tampoco están
   `PM: suspend of devices complete` ni `PM: late suspend…`, que deberían salir *antes*; **HIPÓTESIS**:
   filtro de nivel del `logger` de Sony. No cambia la conclusión: la CPU está en `.enter`.)
2. **`gic_save` no sirve de testigo aqui**: da `0000ffff 00000000 00001000 20000000 fa3c0002 **e0001c03**
   000000ff c0000300` **antes y después** de la palanca (MEDIDO en el volcado de DDR de r2, PA `0x80393F80`),
   o sea exactamente lo que ya llevaba la WBI reanudada. Y es lo esperable: el diagnóstico del tema 22 es que
   el *modelo* del LDEC deja un trabajo en vuelo y por eso `ldec.ko`/`lld.ko` **no** llegan a su
   `disable_irq(171/172)`; la foto que toma `gic_cxd90014_suspend()` sale con los mismos bits que la de la
   WBI. Comparar el valor no distingue "syscore no corrió" de "syscore corrió con el modelo defectuoso".

### 1.3 Criterio de cierre nuevo (el del tema 22 queda sustituido)

El apagado por palanca se da por bueno con estas tres medidas a la vez (las tres ya se cumplen, y el test
`tests/test_emu_wbi_31_cola.py::test_arnes_susp_key_*` las fija):

1. klog del invitado: las tres líneas de `PM:`/freeze y `Suspending console(s)` como **última** línea.
2. registros: CPU1-3 en `platform_cpu_die`, CPU0 en `0xC00200D8..DC` (work area de eSRAM).
3. log de la máquina: `power-off line p0.10 low (pc ~0xc00200d8|dc …)` y `sub-micro power off (factor N …)`.

---

## 2. (b) `ARNES-BOOTTIME-17` — 121 y 17 conviven, pero el anillo **no** empieza por `L: BOOT`

Criterio que dejó el tema 21: «`bt.txt` empieza por `L: BOOT (VER 01.90)` y las 297 entradas de la etapa 1
siguen detrás». Medido con el árbol `ag31` = pila completa (`01,12,17,15,116,121,119,126,118,117,13,11,111,
113,114,127,115,16`) + `17` + `121`:

```
A6000_COMPLETO=$HOME/.cache/a6000-emu/ag31 .venv/bin/python scripts/emu/completa.py registro \
  ~/.cache/a6000-emu/ag21/arnes/bt419/e.nand $A6000_COMPLETO/t31/r1 --segundos 130
# equivalente (lo que se usó): run31.py … --pool --extra "estricto=trampa,trazas=…"
```

| Medida (MEDIDO, `analysis/emu-wbi-100/tema-31/`) | Valor |
|---|---|
| cabecera del anillo (`bt.bin[0:0x18]`) | `WCUN 0x18 wpos=0xA8 fin=0x12A texto=0x40 count=0x129` |
| registros legibles | **297** = 4 de la etapa 2 + 292 de la etapa 1 + `L: normal load config` |
| primer registro (ranura 0) | `1:   29 B  EV PIN_NOTIFY` (etapa 2) |
| ranuras 0-3 | `EV PIN_NOTIFY B/E`, `EV SET_PANEL_OUT B` ×2 |
| ranura 4 en adelante | `0: profile_init()`, `0: console_init()`, `0: calibrate_delay`, … (etapa 1) |
| líneas `L:` presentes | **sólo** `L: normal load config` (ranura 297) |
| ¿`L: BOOT (VER 01.90)`? | **no** (`grep -c "L: BOOT" bt.txt` → 0) |
| ¿`EV OFF`/`act_cmp`? | no en este arranque (el `121` sí los conservó en el del tema 21) |

**Qué pasa (MEDIDO con la serie de volcados `ring-006 … ring-120`)**: a los 6 s la ranura 0 ya es de la
etapa 2 (`3: calibrate_delay`, `0: PM: device resumed(noirq)`, `0: B warm_boot_pm_finish`) y a los 12 s es
`EV PIN_NOTIFY`; de ahí al final ya no cambia (los siete volcados de 12 a 120 s son idénticos, mismo
`sha256`). O sea: **la etapa 2 escribe desde la ranura 0** —su cursor `A[0x20]` viene a cero en la imagen
sellada— y **pisa las primeras ranuras del cargador**. Como el cargador del `17` escribe su `L: BOOT`
(además de `L: load image`, `L: check POWER…`, `L: Kernel Jump`) *antes* de `L: normal load config`, lo que
cae en 0..3 se pierde.

Las otras dos rarezas cuadran con lo mismo y son la pista de la corrección:

* `wpos=0xA8` = `0x18 + 2·0x48` (el cursor publicado apunta a la ranura 2 aunque hay 298 escritas) y
  `fin=0x12A` (= 298, que **no** es de la forma `0x18 + k·0x48` que calculan los dos escritores conocidos:
  `17` → `A6K_BT_HDR + 0x48·((len-0x18)/0x48)` y el init del kernel → `0x1FFF8`). Es decir: el par
  `(wpos, fin)` que hay en RAM **no lo escribió ninguno de los dos**; viene del estado restaurado de la
  imagen (HIPÓTESIS razonable: la propia ventana del anillo dentro del `wbimem`/`memrsv` sellado).
* El tema 21 ya midió el otro lado: sin `17`, el anillo quedaba contiguo (`0xDD28 = 0x18 + 786·0x48`, 297 de
  la etapa 1 + 489 de la reanudación) porque **no había líneas del cargador que pisar**.

**Conclusión y traspaso.** El criterio del tema 21 no se cumple y no se cumplirá añadiendo parches al
modelo del cargador: la pieza que falta es el *takeover* del kernel, `boot_time_takeover` (`0x4018F328`,
copia `[hdr+8] → A[0x20]`), que en la cámara se llama desde `cxd90014_pm_enter` (`0x40052298`) y que en el
emulador no llega a ejecutarse porque esta WBI se reanuda por `Load Image` y no por `pm_enter`. Para
cerrarlo haría falta modelar ese *takeover* en la placa (escribir `A[0x20]` con `[hdr+8]` justo después de
restaurar la DDR) — **no** se ha inventado nada de eso aquí: el punto queda **cerrado en negativo** con la
causa identificada y un pendiente nuevo con criterio (§8, `BOOTTIME-TAKEOVER`).

---

## 3. (c) `EMU-26-A` y `EMU-26-B`

### 3.1 `EMU-26-A`: el `pc` de `0xF2912d24` es `mcmn_drv.ko`, no userland (CERRADO)

El tema 26 clasificó `0x3f3a64d4..ec` como «userland» por el único criterio `VA < 0x40000000`. **Es una
región de módulos**, no de procesos: el mapa de este SoC pone los módulos en `0x3f000000-0x40000000`
(tema 11, tabla de los 37 módulos con sus bases; y la traza del tema 22 ya vio `ldec.ko` en `0x3f00ae24`).

**CADENA DE EVIDENCIA**

1. **VERIFICADO EN BYTES**: el patrón de las cuatro `str` que aparecen en la traza
   (`24 30 85 e5  2c 30 1b e5  28 30 85 e5  28 30 1b e5  34 30 85 e5  24 30 1b e5  38 30 85 e5`, 28 B)
   **sólo** existe en `analysis/camera-extract/usr/kmod/mcmn_drv.ko`, en el offset de fichero `0x2508` =
   `.text+0x24d4`. Barrido de los 5 000+ ficheros del extracto de la cámara: 1 coincidencia.
2. **VERIFICADO EN BYTES** (`readelf -sW`): `.text+0x24d4` cae en `mcmnd_core_setdrvpwr` (`0x2360`,
   `0x1e0` B, 22 funciones vecinas con símbolo) → `+0x174`.
3. **VERIFICADO EN BYTES** (desensamblado, Capstone): la función termina con
   `ldr r0,[r6,#4]` (PA del bloque) `bl ioremap(pa,0x100,0)` → `subs r5,r0,#0` → cuatro
   `str r3,[r5,#0x24/0x28/0x34/0x38]`. Las cuatro `pc` de la traza son **exactamente** esas cuatro
   instrucciones, en orden, con `Δ = 8 B` entre las dos primeras y las dos últimas (las `ldr` intermedias).
4. **MEDIDO** (`maquina.trazas`, r1): `pa=0xf2912d24 pc=0x3f3a64d4`, `…d28/…dc`, `…d34/…e4`, `…d38/…ec`,
   `n=1` cada uno, `reg=io-f0`, `aborto=0`. Base del módulo = `0x3f3a64d4 − 0x24d4 = 0x3f3a4000`, que es la
   base que el tema 11 tiene censada para `mcmn_drv`.
5. **VERIFICADO EN BYTES** (mapa de Sony, `…/mach-cxd90014/include/mach/{platform.h,regs-octrl.h}`):
   `MACRO_BASE 0xf2910000` + `OCTRL_BASE +0x2000` + `OCTRL(x) = +0x100·x` ⇒ `0xF2912D00 = OCTRL(0xD)`;
   `+0x24/+0x28 = OCTRL_DRV1+4/+8`, `+0x34/+0x38 = OCTRL_DRV2+4/+8` (fuerza de excitación de los pines
   del puerto 0xD). Es lo que hace un driver de tarjeta al dar/quitar alimentación al *slot*.

**¿Hace falta modelo?** No: `mcmnd_core_setdrvpwr` **no lee** el bloque (0 lecturas con base `r5` después
del `ioremap`; lo fija el test). Cuatro escrituras y a otra cosa ⇒ el registro latcheado `io-f0` es fiel y
la cámara tampoco devuelve nada especial.

### 3.2 `EMU-26-B`: ningún acceso del arranque es un *poll* (CERRADO)

Criterio del tema 26: «dejar `estricto=trampa` armado: ningún `(pa,pc)` con `n` > 1000 en una reanudación
de 120 s». Corrida r1 (130 s de reloj de pared, `estricto=trampa,trazas=…`):

| | valor |
|---|---|
| pares `(pa,pc)` distintos | **64** |
| accesos anotados | **110** (78 en `io-f0`, 32 en `io-fa`) |
| máximo `n` | **8** (`pa=0xf2a30064 pc=0x4004eabc`; `0xf2a00024` y `0xf3400010` también 8) |
| pares con `n > 1000` | **ninguno** |
| OCTRL (`0xf2912d24…`) | 4 accesos, `n=1` cada uno |

Conclusión: los 12 bloques del inventario del tema 26 se sirven con el latch sin que nadie espere a un bit
derivado (si lo hiciera, `n` crecería sin freno, como los 129 658 880 del `CLKCRG` antes del `126`).

---

## 4. (d) NAND

### 4.1 `NAND-IBB-MARCA-REAL` — CERRADO por decisión (irrelevante), no por medida

El pendiente pedía un volcado del área de repuesto de los bloques 0-5 «(programador o `dbg_read_raw_page`
en la cámara)». Eso exige tocar la cámara: **prohibido** por el brief. Lo que sí se puede afirmar:

* **MEDIDO** (Capstone sobre los dos módulos, 0x18d00 B y 0x8690 B de `.text` desensamblados enteros):
  `nand.ko` y `lld.ko` contienen **0** instrucciones con el inmediato `0xFF` (ni `cmp`, ni `tst`, ni `and`).
  El mismo barrido sobre `mcmn_drv.ko` encuentra 8, o sea que el método discrimina. Es decir: **ninguno de
  los dos módulos interpreta un byte de repuesto comparándolo con 0xFF**; el FTL no lee la marca de fábrica.
* **VERIFICADO EN BYTES** (tema 27 §1, re-citado): la única entrada de bloques malos que usa el invitado es
  la tabla del cargador en `PA 0xC0000C00` (6 `u16`: 0,1,2,3,4,5 + terminador `0xFFFF`), leída por
  `mumin_devif_get_initial_bad_pblks` (`lld.ko+0x84`); dos capturas SWD distintas dan la misma lista.
* **VERIFICADO EN BYTES** (`scripts/emu/maquina/127-nand-huecos.patch`): el modelo escribe `0x00` en los 8 B
  del área extra de la página 0 (`nand_marca_mala()` → `memset(pg_extra(s, blk, 0), 0x00, XSZ)`), que es lo
  único que escribe el propio firmware al retirar un bloque (`mumin_devif_mark_bad_pblk`, `lld.ko+0x4d40`).

Con las tres cosas: el valor exacto **no es observable por el invitado** y `0x00` es el que el firmware
escribe y el único que satisface a la vez "≠ 0xFF (bloque malo)" y "== 0 (bloque retirado)". Se cierra con
esa decisión, y el test fija que los dos módulos no comparan con `0xFF`.

### 4.2 `NAND-PMBP-LECTOR` — PARCIAL: el invitado ve la partición, falta ver la lectura del contenido

* **MEDIDO** (klog del invitado, 3 arranques): el cargador enumera la tabla de particiones entera
  `nflasha0: p1 p2 p3 p4 p5 p6 p7 p10 p11 p15 p16 p17 p18 p23wb_default_device: sector_size=0x40000…` —
  `p23` está, o sea que la partición que el `127` rellena existe y se publica como `nflasha23`.
* **VERIFICADO EN BYTES** (tema 27, reproducido): el contenedor sintético es igual al de la cámara salvo
  883 B en la cola del último clúster de tres ficheros (texto de una versión anterior) y, sin
  `--pmbp-dump`, los 236 B de `INFO/REGISTERURL` por unidad.
* **Lo que falta y cómo se cierra** (esta vez sí con comando exacto): el shell del invitado sólo existe con
  el token `console=ttyAM1`, y **tarda en aparecer** (hay que esperar a `init`; sin `--wait` la primera
  orden se pierde —medido en la corrida r4—). Protocolo:
  ```
  run31.py NAND out --shell 8631 --segundos 90 --shell-cmd \
    "cat /proc/partitions ;; mount ;; busybox od -An -tx1 -N 32 /dev/nflasha23"
  A6K_COMPLETO=… python3 tools/a6kshell.py --port 8631 --wait run 'cat /proc/partitions'
  ```
  Criterio de cierre: `mount` muestra el montaje de `PMHOME` (o el log de la UI con `M_MEDIA_PMBP`) **y**
  una lectura de `FOR_MAC.URL` cuyo contenido sea el del paquete (comparado con `mknand_synth`).
  Hoy no hay parche de máquina que dar: el contenedor ya está y el modelo no interviene en la lectura.

---

## 5. (e) `T24-1` — dos arranques, la misma base de pool; y el hueco de 512 KiB es historial, no un periférico

### 5.1 Reproducibilidad (CERRADO)

Método sin depender del shell del invitado: buscar en la DDR baja la cabecera que escribe `k_uipc_init`
(`0x80000, 0xE000, 0x20000, 0x8000, 4`, VERIFICADO EN BYTES por el tema 24 en `osal_uipc.ko+0x1ec4`) y
traducir PA→VA con el mapa lineal (`VA = PA − 0x40000000`).

| corrida | NAND de partida | base del pool |
|---|---|---|
| r1 (130 s, `estricto=trampa`) | `ag21/arnes/bt419/e.nand` (copia `--reflink`) | **`0x4D000000`** |
| r2 (200 s, palanca a los 130 s) | la misma NAND, copia nueva | **`0x4D000000`** |
| WBI 4.20 sellada en el PC | — | `0x4D000000` (tema 24) |
| WBI 4.11 de la cámara | — | `0x40A80000` (tema 24) |

`$A6000_COMPLETO/t31/r1/ddr-baja.bin` y `r2/ddr-baja.bin`, cabecera en PA `0x8D000000`
(`analysis/emu-wbi-100/tema-31/pool.txt` y el test `test_t24_1_*`). **La base es reproducible y coincide con
la del paquete del PC**, así que la WBI del emulador es comparable consigo misma (que era el objetivo de
`T24-1`).

### 5.2 El bloque `0x80A00000-0x80A80000` de la cámara: **no** es un dispositivo

El tema 24 pedía, si la base estable no era la de la cámara, «identificar qué ocupa en la cámara el bloque
`0x80A00000-0x80A80000`». Leído en la WBI 4.11 (970 secciones, clave = VA):

* La sección que lo contiene empieza en VA `0x409D1000` y mide `0xE0000`.
* **VERIFICADO EN BYTES**: los primeros 4 KiB del bloque (`VA 0x40A00000`) son **la última página de
  `libsdcom.so`** (coincide con el fichero del extracto desde `+0x4000`); el resto hasta `0x40A40000` es
  otra cosa y `0x40A40000-0x40A80000` está a cero. Y en `VA 0x40A80000` está la **cabecera del pool**
  (`0x80000, 0xE000, 0x20000, 0x8000, 4`), o sea que el pool de la cámara cae **dentro** de la misma racha
  que el tema 24 citaba como "usada".

Lectura: lo que hay justo debajo del pool de la cámara son **páginas de *page cache* del userland** (una
página de `libsdcom.so` y ceros), es decir memoria que el buddy repartió **en un arranque anterior**; la
posición del pool refleja el historial del *buddy* en el instante del `k_uipc_init` de esa sesión, no un
periférico ni una reserva. Por eso no hay nada que modelar (y forzarlo con una `memrsv` sería más
permisivo que la cámara, que es lo que prohíbe la regla 4). `T24-1` se cierra: reproducible, y la
diferencia con la cámara es estado, no *hardware*.

---

## 6. Cómo se ha medido (comandos, y qué NO se ha hecho)

```
# árbol (una vez; ~9 s de copia COW y 12 s de ninja -j2)
cp -a --reflink=always ~/.cache/a6000-emu/ag26 ~/.cache/a6000-emu/ag31
cd ~/.cache/a6000-emu/ag31/a6000-qemu && patch -p1 -s --fuzz=0 < …/17-loader3-fiel.patch \
  && patch -p1 -s --fuzz=0 < …/121-anillo-boottime-etapa.patch && ninja -j2 qemu-system-arm

# r1: anillo + trazas de estrictez + base del pool (130 s)
run31.py NAND r1 --segundos 130 --extra "estricto=trampa,trazas=…" --pool
# r2: serie del anillo + palanca + registros + pool (200 s)
run31.py NAND r2 --serie 6,12,20,30,45,90,120 --palanca 130 --muestras 4 --cada 15 --pool --segundos 200
# r3: palanca + volcado de eSRAM + trazas (150 s)
run31.py NAND r3 --palanca 60 --muestras 3 --cada 20 --volcar 0xc0000000 0x40000 \
  --extra "estricto=trampa,trazas=…" --segundos 150
# r4: intento de shell del invitado (ttyAM1) — no llegó a tiempo (§4.2)
run31.py NAND r4 --shell 8631 --shell-cmd "…" --segundos 90
```

* Un QEMU a la vez, `nice -n 10`, siempre con `free -m` ≥ 2500 MB antes de arrancar; **todos matados por
  PID** (`kill -TERM` y `-KILL` sobre el pid del `Popen`, nunca `pkill -f`). No queda ningún
  `qemu-system-arm` mío.
* NAND y copias siempre con `cp --reflink=always` dentro de `$HOME/.cache/a6000-emu/ag31` (nunca `/tmp`).
* Cámara: no se ha tocado. No se ha compilado ningún módulo del invitado ni se ha parcheado firmware.

---

## 7. Por qué no hay parche `131-*`

Soy dueño de los `131-*` y **no he creado ninguno** porque ninguno de los cinco puntos lo necesita:

| candidato | por qué no |
|---|---|
| `131-...` para (a) | El suspend **ya** se completa y el modelo **ya** corta la luz en el sitio correcto (`pc ~0xc00200d8`). Lo que falta es despertar (otra función, ya modelada por la línea p0.10). |
| `131-...` para (b) | Hay que modelar el *takeover* del kernel (`[hdr+8] → A[0x20]`): antes de escribir código haría falta fijar la dirección de `A` (variable estática del kernel) y medir con una WBI que ya traiga la ventana escrita. Queda como pendiente con criterio (§8). |
| `131-...` para (c) | `mcmn_drv` sólo escribe; el latch es fiel. Nada que modelar. |
| `131-...` para (d) | El valor de la marca no es observable; y el lector PMBP depende de userland, no de la placa. |
| `131-...` para (e) | Forzar la base sería una reserva inventada: prohibido por la regla 4. |

---

## 8. Pendientes nuevos (IDs propuestos; no edito `docs/PENDIENTES.md`)

| ID | Qué | Cómo se cierra |
|---|---|---|
| **`BOOTTIME-TAKEOVER`** | La etapa 2 escribe el anillo de `boottime` desde la ranura 0 y pisa las líneas `L:` del cargador; `fin`/`wpos` restaurados no son de ninguno de los dos escritores conocidos. Consecuencia: `bt.txt` no puede empezar por `L: BOOT (VER 01.90)`. | Modelar el *takeover* de `boot_time_takeover` (`0x4018F328`: `[hdr+8] → A[0x20]`) en la placa tras restaurar la DDR, o demostrar que la cámara tampoco lo hace en `MODE#11`. Criterio: `bt.txt` empieza por `L: BOOT (VER 01.90)` y detrás las 297 de la etapa 1 (el test `test_arnes_boottime_17_no_empieza_por_L_BOOT` se invierte). |
| **`LOGGER-NIVELES`** | En `klog-final.txt` no aparecen `PM: suspend of devices complete` ni `PM: late suspend of devices complete`, que en 3.0 se imprimen antes de `suspend_console()`. | Comparar el `logger` de Sony con `printk` y ver si filtra por nivel `KERN_INFO`; criterio: o aparecen, o se demuestra la línea que las descarta. Si aparecen, sirven de testigo adicional del suspend. |
| **`NAND-PMBP-LECTOR`** (sigue) | Falta la mitad "quién monta `PMHOME`": el contenedor es correcto y el invitado enumera `nflasha23`, pero no se ha observado el montaje ni la lectura de `INFO/REGISTERURL`. | Protocolo y comandos en §4.2 (shell en `ttyAM1` con `--wait`). |

---

## 9. Riesgos y límites

* Las corridas r1/r2/r3 son con la **misma** NAND (copia de `ag21/arnes/bt419/e.nand`, la 4.19 que selló la
  cámara) y el árbol `ag31` = pila completa + `17` + `121`. Con `122` (GIC) sin aplicar: la foto del GIC
  sale con 171/172 habilitadas, como en el tema 22 — irrelevante para lo medido aquí, salvo que invalida
  `gic_save` como testigo (§1.2).
* `estricto=trampa` cambia los tiempos: los `n` de la traza (§3.2) son cotas superiores del
  arranque real, no un perfil de rendimiento.
* La serie del anillo (`ring-*`) enseña que todo ocurre en los primeros 12 s: no se ha podido ver el
  instante exacto en que el cargador escribe sus `L:` (haría falta una serie de 1 s y `-S`, que no se ha
  hecho).
* La lectura de la WBI de la cámara se hizo con `references/fwtool` (970 secciones); el volcado son 8
  ficheros `part*.bin` que se concatenan — si alguien vuelve a trocearlo distinto, los offsets de §5.2
  cambian.
* El test de §(a) se salta si el árbol COW desaparece (comprueba `qemu.log` de r3); el resto usa sólo
  `analysis/emu-wbi-100/tema-31/`, que sí va versionado.
