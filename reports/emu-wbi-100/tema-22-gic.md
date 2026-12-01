# Tema 22 — GIC al suspender: por qué el PC sella LDEC/NANDC habilitadas y la cámara no

Estado: **parcial**. Camera-side cerrado (quién enmascara, módulo, offset y condición). Emulador: causa
localizada y parche `122-gic-ldec-en-vuelo.patch` con test; **falta** la medida «después» en una WBI sellada
en el emulador (bloqueada por un cuelgue de suspensión *anterior* a `syscore`, §7) y el experimento de IRQ en
vuelo al reanudar (§8).

Etiquetas: **MEDIDO** (ejecutado en el emulador o leído en captura real, con ruta/línea), **VERIFICADO EN
BYTES** (offset/fichero), **FUENTE** (código del kernel de Sony, `linux-kernel.tar.gz`), **INFERENCIA**,
**HIPÓTESIS**.

---

## 1. Resumen

* La cámara deja **171 (`IRQ_LDEC`) y 172 (`IRQ_NANDC`)** enmascaradas en su foto del GIC porque **sus propios
  drivers las enmascaran entre peticiones**: `ldec.ko` y `lld.ko` piden la IRQ a través de UDIF, y el cierre de
  cada trabajo (`boss_hw_ldec_wait`, la espera de `lld`) llama a `__udif_disable_irq` → `disable_irq()` →
  `GICD_ICENABLER`. El suspend del kernel (`cxd90014_pm_prepare` → `udif_driver_suspend`) ejecuta esos ops
  **antes** de que `gic_cxd90014_suspend()` lea el distribuidor (syscore), así que la foto recoge el enmascarado.
* El emulador sella esas dos líneas **habilitadas** porque su modelo del LDEC deja un trabajo **en vuelo para
  siempre** cuando el DMAC entrega el flujo antes del `release` (`0x04`): `ldec_try()` solo se llamaba desde
  `win_write()` y `win_write()` **descartaba** lo que llega con el motor retenido. Sin terminación no hay
  `boss_hw_ldec_wait`, no hay `disable_irq(171)`, y la foto viaja con `enable[5] = 0xe0001c03` en vez de
  `0xe0000403`. El mismo trabajo en vuelo explica 172 (la lectura NAND de `lld` va por el LDEC).
* Corrección del **modelo** (`cxd90014_ldec.c`), no injerto de la WBI: aceptar el flujo con el motor retenido,
  reintentar al `release` y al programar páginas/destino. Parche `122-gic-ldec-en-vuelo.patch`.

## 2. La foto del GIC y sus dos bits (recordatorio de la oleada 1, re-verificado)

`gic_cxd90014_suspend()` copia 154 palabras a `static struct gic_info gic_save`; la foto viaja en la WBI y
`gic_cxd90014_resume()` la **escribe tal cual** en `GICD_ISENABLER`:

```c
/* arch/arm/mach-cxd90014/gic.c (FUENTE: linux-kernel.tar.gz) */
void gic_cxd90014_suspend(void) { … readl_relaxed(VA_GIC_DIST + GIC_DIST_ENABLE_SET + i) … }
void gic_cxd90014_resume(void)  { … writel_relaxed(*p, VA_GIC_DIST + GIC_DIST_ENABLE_SET + i); GICD_CTRL=1; … }
```
**VERIFICADO EN BYTES** (`arch/arm/mach-cxd90014/include/mach/irqs.h`): `IRQ_LDEC 171` (línea 67),
`IRQ_NANDC 172` (línea 68), `IRQ_BOSS 170` (66). `enable[5]` cubre 160-191:

| foto | `enable[5]` | 171 | 172 |
|---|---|---|---|
| cámara 4.11 y 4.10 (`analysis/camera-dumps/20261128-411-wbi1`) | `0xe0000403` | 0 | 0 |
| sellada en el PC (`build/wbi_propio/cfw-420-sellada-pc-a5/package-4.20`) | `0xe0001c03` | **1** | **1** |

**MEDIDO** en mi árbol (30-11, QEMU instrumentado): reanudando esa WBI en el emulador, `gic_save` en RAM
(PA `0x80393F80` = VA `0x40393F80`; el kernel mapea con +0x4000_0000) vale
`0000ffff 00000000 00001000 20000000 fa3c0002 e0001c03 000000ff c0000300` y `primask 0xf0`, y
`gic_cxd90014_resume()` escribe ese valor en el distribuidor con `pc=0x4004f238` (traza `T22GIC SET off=114
val=00001000 pc=4004f238`). Es decir: **una WBI sellada con esas líneas habilitadas las habilita en la cámara
al reanudar**, y la marcan como «IRQ en vuelo» para los drivers, que creen tenerlas enmascaradas.

## 3. Quién enmascara en la cámara

### 3.1 La cadena, en el kernel de Sony (FUENTE)

| pieza | fichero:línea | qué hace |
|---|---|---|
| `__udif_disable_irq(irq)` | `drivers/udif/irq.c:108` | `disable_irq((unsigned int)irq);` |
| `__udif_enable_irq(irq)` | `drivers/udif/irq.c:102` | `enable_irq((unsigned int)irq);` |
| `__udif_request_irq` | `drivers/udif/irq.c:63` | `request_irq(intr->irq, udif_handler, IRQF_DISABLED, …)` |
| `udif_driver_suspend()` | `drivers/udif/driver.c:408` | recorre los drivers **en orden inverso** llamando a `ops->suspend` |
| `cxd90014_pm_prepare()` | `arch/arm/mach-cxd90014/pm.c:249` | `if (unlikely(udif_driver_suspend())) pm_suspend_error(0);` |
| `cxd90014_pm_finish()` | `arch/arm/mach-cxd90014/pm.c:270` | `udif_driver_resume();` … `SSBI Create Completed!` |
| `gic_cxd90014_suspend()` | `arch/arm/mach-cxd90014/gic.c` | corre en **syscore**, después de `pm_prepare` |

`disable_irq()` sobre el chip `gic` de `arch/arm/common/gic.c` escribe `GICD_ICENABLER` (mascara en hardware),
no solo un contador: por eso el estado se ve en la foto.

`udif_driver_suspend()` tiene una lista de excepción (`ssboot_is_rewriting() && drivers.mindrv_tail`, líneas
417-428): durante el sellado se **saltan** los drivers registrados *después* del `mindrv`. En la cámara ese
`mindrv` es el driver NAND (`b-252`), y `lld`/`ldec` se registran **antes**, así que **sí** corren
(**MEDIDO**, klog del sellado real: `reports/evidence/film-pb-1-ssbi-20261126/wbi-sony-klog.log:25-75` →
`… suspend skipped: utm` → `suspend start: b-252` ×5 → `mumindrv` → **`lld`** → **`ldec`** → `dmac` … →
`UDIF: suspend end: unified drivers` → `checking opened files` → `PM: late suspend of devices complete`).

### 3.2 El enmascarado, por módulo y offset (**VERIFICADO EN BYTES** sobre los `.ko` de la cámara)

`analysis/camera-extract/rootfs/kmod/ldec.ko` (ELF, símbolos locales completos):

| offset | función | condición del enmascarado |
|---|---|---|
| `0xd04` | `boss_hw_ldec_enable_irq` | `if (bss[0x30] != 0) return;` → `__udif_enable_irq(bss[0x34]); bss[0x30]=1` |
| `0xe9c` | `boss_hw_ldec_disable_irq` | `if (bss[0x30] != 1) return;` → `__udif_disable_irq(bss[0x34]); bss[0x30]=0` |
| `0xa4`→`0xed0` | `boss_hw_ldec_request_irq` | `__udif_request_irq(...)`, `bss[0x34]=irq`, `bss[0x30]=1`, **`boss_hw_ldec_disable_irq()`** (`0xf44`) → tras el probe queda **enmascarada** |
| `0xd38` | `boss_hw_ldec_set` | escribe `+0x04=1` (hold), `+0x30=0x7b`, `+0x2c=4`, `+0x28=0x7b`, `+0x00=0`, `+0x0c=páginas`, `+0x10=destino`, **`boss_hw_ldec_enable_irq()` (`0xe44`)**, `+0x04=0` (release) |
| `0xf5c` | `boss_hw_ldec_wait` | espera el fin (`+0x1c`, `+0x20`) y **siempre** acaba en `boss_hw_ldec_disable_irq()` (`0x1030`) |
| `0x1048` | `boss_hw_ldec_stop` | `+0x24=1` (abort) → `disable_irq` (`0x1080`) |
| `0x3c` | `ldec_suspend` | `lock(1) → boss_hw_ldec_wait() → lock(0)` ⇒ **deja 171 enmascarada al suspender** |

`analysis/camera-extract/rootfs/kmod/lld.ko`:

| offset | función | condición |
|---|---|---|
| `0x7188/0x71bc` | `boss_hw_nandc_enable_irq` / `_disable_irq` | mismo patrón de bandera (`bss+0x30`/`+0x34`) |
| `0x71f0` | `boss_hw_nandc_request_irq` | `__udif_request_irq` → `disable_irq` (`0x7264`): tras el probe, **enmascarada** |
| `0x7490` | `boss_hw_nandc_execute_reset` | `enable_irq` (`0x7510`) |
| `0x759c` | `boss_hw_nandc_read_data` | `enable_irq` (`0x77d4`) |
| `0x727c` | espera de la operación (sin símbolo) | `disable_irq` (`0x7368`) al terminar **o** al agotar `schedule_timeout(0x1770)` |
| `0x49f4` | `lld_suspend` | espera a que `boss_lld_ldec_read_int_state() == 2` (`msleep(1)`) y solo enmascara la IRQ de la ARM7 si `ch == 2`; **`172` no la enmascara aquí**, la enmascara el cierre de cada operación |

**INFERENCIA (directa del código anterior + §3.1):** en la cámara, al llegar `gic_cxd90014_suspend()` la línea
171 está enmascarada **siempre** (`ldec_suspend` → `ldec_wait` → `disable_irq`, sin condiciones), y la 172 lo
está **si no hay ninguna operación NAND en vuelo** (el `wait` de la operación la enmascara al terminar). La
foto de las dos WBI de la cámara lo cumple.

## 4. Por qué el emulador no lo hace — **MEDIDO**

Instrumenté mi árbol (`ag22`, solo local) con trazas en `hw/intc/arm_gic.c` (escrituras a
`GICD_ISENABLER/ICENABLER` con PC), `hw/misc/cxd90014_ldec.c` y `hw/block/cxd90014_nand.c` (cada acceso con
PC y transición de la línea de IRQ). Traza de un ciclo de decodificación (módulo en `0x3f00xxxx`, kernel en
`0x4004a86c`=`gic_unmask_irq`, `0x4004a7c8`=`gic_mask_irq`):

```
T22LDEC wr off=030 val=0000007b … off=02c val=00000004 … off=028 val=0000007b … off=000 val=00000000
T22LDEC wr off=00c val=00000002 pc=3f00ae24        ← páginas
T22LDEC wr off=010 val=91b7a980 pc=3f00ae40        ← destino
T22GIC  SET   off=114 val=00000800 pc=4004a86c     ← enable_irq(171)  (ldec.ko 0xe44)
T22LDEC wr off=004 val=00000000 pc=3f00ae84        ← release
T22LDEC irq=1 sr=00000001 run=0                    ← el modelo termina y sube la IRQ
T22GIC  CLEAR off=194 val=00000800 pc=4004a7c8     ← disable_irq(171) (ldec.ko 0x1030)
T22LDEC rd off=034 val=00000001 ; wr off=030 val=00000001 (ack) ; wr off=004 val=00000001 (hold)
```

Ciclo equilibrado… salvo el **último**: la traza acaba en `T22GIC SET off=114 val=00000800` **sin** `CLEAR`,
y para ese trabajo no aparece nunca `T22LDEC irq=1`: el DMAC había entregado el flujo **antes** del `release`
y el modelo lo tiró (`win_write()` exige `s->running`, y `0x04` seguía en 1). Consecuencias medidas:

* la IRQ 171 queda habilitada y la 172 también (la lectura NAND de `lld` espera a ese mismo motor:
  `boss_lld_ldec_read_process`; en la traza hay programación de registros NAND hasta el final con
  `T22NAND irq=0` y su `SET 0x1000` sin `CLEAR`). Contadores de la traza del arranque reanudado
  (`$A6000_COMPLETO/t22/m3-susp-antes/qemu.log`, 18 157 escrituras de banco 5): **171 → 9 `SET` / 4 `CLEAR`**,
  **172 → 5 `SET` / 2 `CLEAR`**, 170 → 1 517 / 1 512 (equilibrado; es el que late con el DFE).
* el suspend que sigue **no llega a `syscore`**: `gic_save` sigue con el valor viejo y la klog del invitado se
  queda en `Suspending console(s)` (medido dos veces, §7).

## 5. El defecto del modelo y el parche `122-gic-ldec-en-vuelo.patch`

`hw/misc/cxd90014_ldec.c` (antes):

```c
static void win_write(...) { if (!s->running || s->inlen + size > LDEC_MAX_IN) return; … ldec_try(s); }
case 0x04: if (v & 1) { running = false; R(0x34) = 0; }
           else if (R(0x04) & 1) { s->inlen = 0; running = true; R(0x34) = 0; }   /* no llama a ldec_try */
```

`ldec_try()` era el **único** sitio que terminaba un trabajo, y solo se alcanzaba desde escrituras *nuevas* del
flujo. `boss_hw_ldec_set` escribe `+0x04 = 1` (hold) **antes** de programar el motor, así que el DMAC puede
entregar el flujo retenido: se descartaba y ya nadie reintentaba. El parche (aplica limpio sobre `28455f9` +
`maquina/*.patch`, comprobado con `patch -p1 --dry-run`):

1. `win_write()` acepta bytes con el motor **retenido** (`running || (R(0x04) & 1)`): la BRAM real no descarta
   lo que llega antes del `release`.
2. El `release` (`0x04`: 1→0) reinicia estado y **llama a `ldec_try()`**; el `inlen = 0` se mueve al `hold`
   (es el hold el que reinicia el motor, no el release).
3. Programar `+0x0C` (páginas) o `+0x10` (destino) con el motor en marcha también dispara `ldec_try()`.

Con eso la terminación deja de depender del orden de llegada del DMAC; el driver vuelve a su camino normal
(`ldec_wait` → `disable_irq(171)`; operación NAND → `disable_irq(172)`) y la foto debe salir como la de la
cámara. **HIPÓTESIS con criterio de cierre explícito** (es la pieza que falta, §7): sellar en el emulador con
el parche y leer `gic_save` → debe dar `enable[5] = 0xe0000403`.

## 6. Extensión propuesta para `audita_wbi.py` (fichero del tema 20; va como diff, **no** lo edito)

```diff
--- a/scripts/wbi/audita_wbi.py
+++ b/scripts/wbi/audita_wbi.py
@@ GIC (tema 22)
+# GIC: static struct gic_info gic_save (mach-cxd90014/gic.c), VA 0x40393F80, 154 palabras; viaja en la WBI y
+# gic_cxd90014_resume() la escribe tal cual en GICD_ISENABLER.  La cámara enmascara LDEC (171) y NANDC (172)
+# porque ldec.ko/lld.ko cierran cada trabajo con __udif_disable_irq; una foto con esas dos líneas habilitadas
+# las habilita en la cámara al reanudar (informe tema-22-gic.md).
+GIC_SAVE = 0x40393F80
+IRQ_LDEC, IRQ_NANDC = 171, 172
+GIC_CAMARA_ENABLE = (0x0000FFFF, 0x00000000, 0x00001000, 0x20000000, 0xFA3C0002, 0xE0000403, 0x000000FF, 0xC0000300)
+
+def gic_enable(r) -> tuple[int, ...]:
+    return tuple(r.u(GIC_SAVE + 4 * i) for i in range(8))
+
+def fallos_gic(r) -> list[str]:
+    out, en = [], gic_enable(r)
+    if en != GIC_CAMARA_ENABLE:
+        out.append("GIC enable %s (cámara %s)" % ([hex(w) for w in en], [hex(w) for w in GIC_CAMARA_ENABLE]))
+    for irq in (IRQ_LDEC, IRQ_NANDC):
+        if en[irq // 32] >> (irq % 32) & 1:
+            out.append(f"GIC: IRQ {irq} habilitada; la cámara la deja enmascarada al sellar")
+    return out
```

Test que lo fija hoy: `tests/test_emu_wbi_22_gic.py::test_la_foto_del_gic_de_la_camara_lleva_esas_dos_lineas_enmascaradas`.

## 7. Medidas hechas y lo que falta (criterio de cierre)

Hechas (**MEDIDO**, árbol `ag22`):

| # | qué | resultado |
|---|---|---|
| 1 | `gic_save` (PA `0x80393F80`) reanudando la WBI 4.20 del PC | `enable[5]=0xe0001c03` (171 y 172 habilitadas), `primask=0xf0` |
| 2 | traza de `GICD_ISENABLER/ICENABLER` banco 5 + modelo LDEC/NAND | cada trabajo hace `SET 0x800`/`0x1000` y su `CLEAR` al cerrar; el **último** queda con `SET` sin `CLEAR` |
| 3 | mismo caso con el parche 122 | igual: el cuelgue es **anterior** a `syscore` (§7b) |
| 4 | pulsar el interruptor en la interfaz (2 corridas, `$A6000_COMPLETO/t22/m3-susp-antes`, `m4-susp-despues`) | la klog del invitado se para en `Suspending console(s)`; `gic_save` no se escribe ⇒ el suspend no llega a `syscore_suspend` |
| 5 | `completa.py escalera` con el 4.20 (`arnes/t22-sellado-1`, 15 min) | **no sella**: el paquete trae `WBI1` y el arranque es `LD3: Load Image WBI1 MODE#11 (RMEM lost)`, sin escalera; `sellada: false` |

Falta (bloqueantes del cierre):

1. **Medida después**: sellar una WBI en el emulador *con* el parche y leer `enable[5]`. Atajo ya preparado y
   sin cuelgue: cualquier suspend que sí complete (escalera `completa.py escalera PAQUETE CARPETA` desde una
   NAND sin WBI sellada, p. ej. `build/wbi_propio/candidato-bis-415/package-4.15`, que sí sella:
   `arnes/a5415/escalera.json`), volcar `nflasha5` y leer `gic_save`. Criterio: `enable[5] == 0xe0000403`.
2. **Cuelgue de suspensión por palanca** (`OFF_BY_KEY` desde la interfaz): no llega a `syscore_suspend` ni
   antes ni después del parche; con la traza se ve el LDEC con el flujo ya entregado y la IRQ alta. Pendiente
   **nuevo** propuesto: `ARNES-SUSP-KEY` — «el apagado por interruptor en la UI emulada no completa
   `dpm_suspend`; localizar el punto exacto con traza en `dpm_suspend_noirq` y en `udif_driver_suspend`».
   Criterio de cierre: klog con `PM: late suspend of devices complete` + `gic_save` escrito tras la palanca.

## 8. ¿Una IRQ de LDEC/NANDC pendiente al reanudar provoca apagado o `SUS_ERROR`?

**MEDIDO** (lo que sí se puede afirmar hoy): reanudar en el emulador la WBI con 171/172 habilitadas (la del
4.20 sellado en el PC) **no** dispara ni `add_off_factor` ni `SUS_ERROR` en los 70-170 s observados: el kernel
llega a `Restarting tasks ... done.`, los drivers UDIF reanudan y la cámara emulada se queda en la interfaz.
Es decir, en el emulador **la IRQ habilitada de más no basta por sí sola** para reproducir el apagado: no hay
nada pendiente que disparar porque el modelo del LDEC no dejó ningún trabajo a medias en ese arranque (el
`ack` de `+0x30` baja la línea).

**HIPÓTESIS pendiente** (el experimento que falta, y por qué): la cámara sí podría tener la línea alta al
reanudar (DMAC con un trabajo a medias cuando se selló). Cómo probarlo sin cámara: opción de máquina
`irq-pend=<n>` en `cxd90014_ldec`/`cxd90014_nand` que deje la línea alta al salir del suspend (estado real de
«IRQ en vuelo»), arrancar con la WBI defectuosa y mirar el boottime (`add_off_factor`) y el klog. Criterio:
si aparece `0x13`/`0x1d`/`SUS_ERROR`, la cadena del tema 22 queda cerrada; si la IRQ se atiende y se enmascara
sin más, el `SUS_ERROR` de CAM-418 **no** viene de aquí y hay que buscarlo en el resto de la foto (§2).

## 9. Riesgos

* La traza de mi árbol (`T22GIC`/`T22LDEC`/`T22NAND`) es **instrumentación local** de `ag22`, no va en el
  parche; cambia los tiempos y con ellos el orden DMAC/release (que es justo lo que se estudia).
* El parche toca solo el modelo del LDEC. Si el «después» no da `0xe0000403`, el siguiente sospechoso es el
  modelo NAND (`nandc_update_irq` de nivel y el cierre de operación) y, después, el orden de `udif_driver_suspend`.
* El invariante «la cámara deja 171/172 enmascaradas» es de las **dos** WBI selladas por la cámara que hay en
  disco; no se ha podido comprobar en una tercera.

## 10. Ficheros de este tema

* `scripts/emu/maquina/122-gic-ldec-en-vuelo.patch` — modelo corregido (aplica limpio: `patch -p1 --dry-run`).
* `tests/test_emu_wbi_22_gic.py` — 12 comprobaciones (IRQ de la cámara, imports UDIF de los módulos,
  `pm_prepare`, klog del sellado, semántica del modelo anterior/parcheado, encabezado del parche).
* Este informe.
