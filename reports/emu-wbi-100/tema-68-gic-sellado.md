# Tema 68 — El parche 122 y los dos bits del GIC: qué cambia de verdad en el sello y en el despacho

| | |
|---|---|
| Caso | EMU-WBI-100 / CAM-418 · verificación estática en bytes, **sin arrancar QEMU y sin compilar** |
| Fecha | 01-12-2026 |
| Estado | **CERRADO en lo estático**; el A/B del sello en máquina queda **diseñado y no ejecutado** (§7) |
| Parche revisado | `arnes/scripts/emu/maquina/122-gic-ldec-en-vuelo.patch` (en `orden.txt`, commit `ed606cc` de `a6000-qemu/`) |
| Test revisado | `arnes/tests/test_emu_wbi_22_gic.py` (12 casos; aquí **6 pasan y 6 no pueden pasar**, §8) |
| Evidencia nueva | `firmware/extracted/wbi-sections/0006-8035c000.bin` (WBI **3.21 del paquete de Sony**): foto del GIC y klog del sello **en bytes**, en disco |
| Cámara | **no se ha tocado**. Sin commits, sin `tablero.md`, sin `orden.txt`, sin `docs/PENDIENTES.md` |

Etiquetas: **MEDIDO** (medido por otro tema, con su ruta; **no reproducido por mí**: los artefactos no están en
disco) · **VERIFICADO EN BYTES** (lo he leído yo en un fichero concreto) · **FUENTE** (código de Sony en
`linux-kernel.tar.gz`) · **INFERIDO** · **HIPÓTESIS**.

---

## 0. Respuesta corta

1. **El parche 122 no es un parche del GIC** (corrección de premisa, §1): es el modelo del decodificador LZ77
   (`cxd90014_ldec.c`). No escribe ni una línea del GIC. **VERIFICADO EN BYTES** en el propio parche y en
   `git show ed606cc`.
2. **La foto del GIC de la cámara queda confirmada por tercera vez, ahora en bytes y con un volcado que sí
   está en disco**: la WBI 3.21 del paquete de actualización trae `enable[5] = 0xe0000403` (171 y 172
   enmascaradas) y `primask = 0xf0`; de las 154 palabras solo **9** son distintas de cero. **VERIFICADO EN
   BYTES** (`0006-8035c000.bin`, PA `0x80393F80`).
3. **El delta entre las dos fotos son exactamente dos bits**: `0xe0000403 ^ 0xe0001c03 = 0x1800` = líneas
   **171 (`IRQ_LDEC`) y 172 (`IRQ_NANDC`)** de `GICD_ISENABLER5`. **VERIFICADO EN BYTES** (aritmética +
   `irqs.h`: `IRQ_LDEC 171`, `IRQ_NANDC 172`, `NR_IRQS 256`).
4. **Efecto sobre el despacho tras el resume: arma dos líneas, no dispara ninguna IRQ.** `gic_cxd90014_resume()`
   escribe la foto en `GICD_ISENABLER` (solo *set*) y `primask`, y **no** escribe `ISPENDR`/`ISACTIVER`
   —el `struct gic_info` no las guarda—, y el periférico se reinicia con el SoC. El efecto real es que el
   driver cree la línea enmascarada y el hardware la tiene habilitada. **FUENTE + VERIFICADO EN BYTES** (§5).
5. **Necesidad/suficiencia para la fase del LC: ni una ni otra** (§6). El emulador reproduce el apagado
   **también con el sello de la cámara** (`0xe0000403`, tema 54 filas 4 y 7, **MEDIDO** ajeno) y la fase la fija
   qué camino despacha la tarea ORIL 3, no el byte 5 de la foto (temas 54/55, **MEDIDO** ajeno).
6. **Nuevo y contradice al tema 22 §1**: `ldec.ko` **enmascara la 171 en su propio `.suspend`**
   (`ldec_suspend` → `boss_hw_ldec_wait` → `boss_hw_ldec_disable_irq` → `__udif_disable_irq`), así que un
   trabajo en vuelo **no** deja el bit 11 a 1 en una foto tomada por suspensión: o lo enmascara, o el suspend
   no termina (y entonces no hay sello). **VERIFICADO EN BYTES** en el `.ko` (§2.3). Predicción falsable: el
   «después» que el tema 22 §7 dejó pendiente dará `0xe0000403` **con y sin** el 122.

---

## 1. Corrección de premisa: el 122 es del LDEC, no del GIC

El encargo lo describe como «GIC: LDEC/NANDC enmascaradas al suspender». El parche toca **un solo fichero y
no menciona el GIC**:

```text
--- a/qemu/hw/misc/cxd90014_ldec.c
+++ b/qemu/hw/misc/cxd90014_ldec.c
2 hunks, 14 líneas añadidas, 2 quitadas   (git show ed606cc, a6000-qemu/)
```

Ningún parche de la pila escribe la foto del GIC: la escribe **el invitado** (`gic_cxd90014_suspend()` copia
154 palabras a `gic_save` en su BSS) y la transporta el sello como páginas de RAM. Por tanto la relación
«122 ↔ foto» solo puede ser **indirecta, a través del driver**, y eso es lo que se verifica en §2 y §5.

---

## 2. Qué hace el 122, y por qué el driver le da sentido

### 2.1 El parche, en bytes (**VERIFICADO EN BYTES**)

1. `0x04 = 1` (*hold*) pasa a reiniciar el motor (`s->inlen = 0`) en vez del *release*.
2. El *release* (`0x04 = 0`) llama a `ldec_try(s)` —el flujo pudo llegar entero mientras el motor estaba
   retenido—.
3. Tras programar `0x0C`/`0x10` con el motor ya soltado, reintenta.
4. `win_write()` acepta bytes si `running || (R(0x04) & 1)` en vez de exigir `running`.

`patch -p1 --dry-run -R` sobre `a6000-qemu/` → **rc=0** (aplica invertido limpio: está aplicado); directo →
rc=1 «Reversed (or previously applied) patch detected». **VERIFICADO EN BYTES**.

### 2.2 La premisa del parche es cierta: el orden hold → 0x0C/0x10 → release (**VERIFICADO EN BYTES**)

`ldec.ko` de la cámara (`analysis/camera-extract/usr/kmod`; copia en `hv/harness/stage/cam/kmod`, vermagic
`3.0.27_nl-rt106 SMP preempt mod_unload ARMv7`), `boss_hw_ldec_set` en `0xd38`, modo **ARM** (en Thumb se
lee basura):

| instr | efecto |
|---|---|
| `0xd94  str r3(=1),[r4,#0x4]` | `+0x04 = 1` **hold** |
| `0xdb0  str r3(=0x7B),[r4,#0x30]` | `+0x30 = 0x7B` |
| `0xdd0  str r3(=4),[r4,#0x2c]` | `+0x2C = 4` |
| `0xdec  str r3(=0x7B),[r4,#0x28]` | `+0x28 = 0x7B` |
| `0xe0c  str r3(=0),[r4]` | `+0x00 = 0` |
| `0xe24  str r5,[r4,#0xc]` | `+0x0C = páginas` |
| `0xe40  str r6,[r4,#0x10]` | `+0x10 = destino` |
| `0xe48…0xe64` | programa el **DMAC** (otra base: `+0x24/+0x1c/+0x28/+0x2c/+0x20`) |
| `0xe84  str r5(=0),[r4,#0x4]` | `+0x04 = 0` **release, última escritura** |

Es decir: entre la programación del DMAC (`0xe48`) y el *release* (`0xe84`) hay una ventana real en la que el
DMAC puede entregar el flujo con el motor retenido. La carrera que el 122 modela **existe**; su frecuencia en
la cámara no se ha medido.

### 2.3 Quién enmascara la 171 (**VERIFICADO EN BYTES**)

| sitio | símbolo/tipo | efecto |
|---|---|---|
| `0xd24` (dentro de `boss_hw_ldec_enable_irq`, `0xd04`) | `R_ARM_CALL __udif_enable_irq` | `enable_irq(171)` |
| `0xebc` (dentro de `boss_hw_ldec_disable_irq`, `0xe9c`) | `R_ARM_CALL __udif_disable_irq` | `disable_irq(171)` |
| `0xe44` (dentro de `boss_hw_ldec_set`) | `R_ARM_CALL boss_hw_ldec_enable_irq` | **habilita justo antes del release** |
| `0x1030` (dentro de `boss_hw_ldec_wait`, `0xf5c`) | `R_ARM_CALL boss_hw_ldec_disable_irq` | **enmascara al salir de la espera, en las dos ramas** |
| `.data+0xd8/.data+0xdc` | `R_ARM_ABS32 ldec_suspend/ldec_resume` | el driver registra ambos ops |

Y el dato que **corrige al tema 22 §1**:

```
ldec_suspend (0x3c):
  0x48 mov r0,#1 ; 0x4c bl boss_hw_ldec_lock
  0x50            bl boss_hw_ldec_wait     ← y wait enmascara la 171 al salir
  0x54 mov r0,#0 ; 0x58 bl boss_hw_ldec_lock ; 0x5c mov r0,#0 ; ret 0
```

**Conclusión (INFERIDO, con bytes):** en el camino de suspensión de la cámara, la 171 queda **enmascarada
siempre que `ldec_suspend` llegue a ejecutarse y vuelva**, tenga o no trabajo en vuelo; y el valor de retorno
del `wait` se descarta (`ret 0`), así que un timeout no aborta el suspend ni deja la línea habilitada. El
único modo de que la foto salga con el bit 11 a 1 es que **no se pase por `ldec_suspend`**: o el suspend se
queda colgado antes (y entonces no hay sello), o la foto se toma **sin suspender** (captura de RAM en vivo).

Para la 172 (`IRQ_NANDC`, de `lld.ko`) la pareja no está cerrada: `boss_hw_nandc_disable_irq` (`0x71bc`) se
llama en `0x7264` (dentro de `boss_hw_nandc_request_irq`) y en `0x7368` (en una función **sin símbolo** de la
misma zona), y se habilita en `0x7510` (`boss_hw_nandc_execute_reset`) y `0x7744`
(`boss_hw_nandc_read_data`). Además `lld_suspend` (`0x49f4`) **no enmascara la 172**: hace
`while (boss_lld_ldec_read_int_state() != 2) msleep(1);` (bucle `0x4a2c`↔`0x4a3c`, **sin plazo**) y solo
deshabilita la IRQ de la comunicaciones ARM7. Queda **ABIERTO** (T68-1) y es un límite del 122 (§6.2, P6).

---

## 3. La foto del GIC, en bytes, con un volcado que sí está en disco

### 3.1 Dónde está y cómo se lee (**FUENTE**)

```c
/* arch/arm/mach-cxd90014/gic.c (linux-kernel.tar.gz) */
struct gic_info { u32 enable[NR_IRQS/32]; u32 prio[NR_IRQS/4];
                  u32 target[NR_IRQS/4]; u32 config[NR_IRQS/16];
                  u32 primask; u32 binary; };            /* NR_IRQS 256 → 8+64+64+16+2 = 154 palabras */
static struct gic_info gic_save;
void gic_cxd90014_suspend(void) { … *p++ = readl_relaxed(VA_GIC_DIST + GIC_DIST_ENABLE_SET + i); … }
void gic_cxd90014_resume(void)  { … writel_relaxed(*p, VA_GIC_DIST + GIC_DIST_ENABLE_SET + i); … GIC_DIST_CTRL=1;
                                  … writel_relaxed(gic_save.primask, VA_GIC_CPU+GIC_CPU_PRIMASK); … }
```

`IRQ_LDEC 171` / `IRQ_NANDC 172` / `IRQ_BOSS 170` en `include/mach/irqs.h:66-68`, `NR_IRQS 256` en `:132`.

### 3.2 El sello 3.21 del paquete de Sony, leído entero (**VERIFICADO EN BYTES**)

`firmware/extracted/wbi-sections/0006-8035c000.bin` (376 832 B, sha256 `235e8658…c4429`, sección WBI con
`physicalAddr 0x8035c000`, extraída de `fw321/firmware.tar_unpacked/0700_part_image/dev/nflasha5`). En
`0x80393F80` (offset `0x37F80`) hay **154 palabras y solo 8 no nulas**:

| palabra | valor | significado |
|---|---|---|
| 0 | `0000ffff` | `ISENABLER0` (0-31) |
| 1 | `00000000` | `ISENABLER1` (32-63) |
| 2 | `00001000` | `ISENABLER2` (64-95): línea 76 |
| 3 | `20000000` | `ISENABLER3` (96-127): línea 125 |
| 4 | `fa3c0002` | `ISENABLER4` (128-159): 129, 146-149, 153, 155-159 |
| **5** | **`e0000403`** | `ISENABLER5` (160-191): **160, 161, 170**, 189, 190, 191 — **171 y 172 fuera** |
| 6 | `000000ff` | `ISENABLER6` (192-199) |
| 7 | `c0000300` | `ISENABLER7` (224-255): 232, 233, 254, 255 |
| 152 | `000000f0` | `primask` (`GICC_PMR`) |
| 153 | `00000000` | `binary` |
| 8-151 | `0` | `prio[]/target[]/config[]` sin escribir (el kernel del sello no define `CONFIG_MPCORE_GIC_INIT`) |

Total: **47 líneas habilitadas**. Que solo haya 8+1 palabras no nulas y que la 152 sea `0xf0` valida a la vez
el offset `0x80393F80`, el tamaño de 154 palabras, `NR_IRQS = 256` y la disposición del `struct`.

### 3.3 Las dos fotos, y el delta exacto

| foto | `enable[5]` | 171 | 172 | origen |
|---|---|---|---|---|
| **3.21** (paquete de actualización) | **`0xe0000403`** | 0 | 0 | **VERIFICADO EN BYTES** aquí (fichero en disco) |
| 4.10 y 4.11 (cámara) | `0xe0000403` | 0 | 0 | reportado (tema 13/22/35/54); volcados **no están en disco** |
| 4.19 y 4.20 «sellada en el PC» | `0xe0001c03` | **1** | **1** | reportado (tema 13/22/35/45); paquetes **no están en disco** |

`0xe0001c03 ^ 0xe0000403 = 0x00001800 = (1<<11)|(1<<12)` → líneas **171** y **172**, y **nada más**. Es decir:
la única diferencia de estado del GIC entre cámara y PC son dos bits de habilitación; ni prioridades, ni
targets, ni config, ni `primask` (las dos fotos dan `0xf0`) difieren.

---

## 4. La klog del sello, también en bytes (**VERIFICADO EN BYTES**)

En la misma sección, a partir de `0x803958E7`, está el `printk` del sellado real:

```text
<4>[ 10.883229] Suspending console(s) (use no_console_suspend to debug)
<6>[ 10.889836] PM: suspend of devices complete after 5.963 msecs
<6>[ 10.889860] UDIF: suspend start: unified drivers
<6>[ 10.889890] UDIF: suspend skipped: liro   … (28 líneas «skipped»)
<6>[ 10.890479] UDIF: suspend start: b-252     (x5; sync de las particiones 2/10/11/18)
<6>[ 10.891342] UDIF: suspend start: mumindrv
<6>[ 10.891396] UDIF: suspend start: lld      → end 10.891424   (+28 µs)
<6>[ 10.891444] UDIF: suspend start: ldec     → end 10.891471   (+27 µs)
<6>[ 10.891492] UDIF: suspend start: dmac … fusb_otg, hwtimer, gpio
<6>[ 10.891734] UDIF: suspend end:   unified drivers
<4>[ 10.891756] checking opened files
<6>[ 10.895273] PM: late suspend of devices complete after 0.437 msecs
<4>[ 10.895638] Disabling non-boot CPUs ...   CPU1/2/3: shutdown
```

Los 13 `UDIF: suspend start:` con su PA: `0x80395975, 0x80395ee5…0x8039604d, 0x8039614e, 0x803961ae (lld),
0x80396204 (ldec), 0x8039625c, 0x803962b4, 0x80396314, 0x80396372`. **Confirma en bytes** lo que el test
comprueba contra un fichero que no está en disco: `lld` y `ldec` se suspenden **después** de `b-252`, y el
suspend de dispositivos termina **antes** del `late suspend` y del apagado de CPUs, es decir antes de
`syscore_suspend` — y `gic_cxd90014_suspend` es un **syscore op** (`core.c:193/207/256`,
`cxd90014_syscore_ops.suspend` → `gic_cxd90014_suspend`). **FUENTE**.

Dos detalles que importan:

* `lld` tarda **28 µs** y `ldec` **27 µs** en suspenderse: no hubo espera en ninguno de los dos ops ⇒
  **INFERIDO** que no había trabajo en vuelo en ese sello (coherente con los dos bits a 0).
* En los 1164 chunks del 3.21 **no aparece ni una vez `LC start.`** (0 coincidencias en 173 MB): la cámara se
  selló a los 10,9 s de arrancar, sin LC. Este sello **no sirve** para la pregunta de la fase.

---

## 5. Despacho de IRQ tras el resume: qué cambian esos dos bits y qué no

**FUENTE** (`gic.c`): `gic_cxd90014_resume()` escribe la foto **solo** en `GIC_DIST_ENABLE_SET` (registro de
*set*, escritura 1 = habilitar, 0 = nada), después `GICD_CTRL = 1`, luego `primask` y `GICC_CTRL = 1`. No
escribe `ICENABLER` (no deshabilita nada) ni `ISPENDR`/`ISACTIVER`, y el `struct gic_info` no guarda esos
registros. Va en `cxd90014_resume()` → **antes** del resume de los drivers UDIF (`pm_finish`).

**VERIFICADO EN BYTES** en el GIC del emulador (`a6000-qemu/qemu/hw/intc/arm_gic.c`):

* `0x100..0x17C` = *Set Enable*: **solo pone** bits (`GIC_DIST_SET_ENABLED`), nunca los quita.
* `0x180..0x1FC` = *Clear Enable*: los quita. `gic.c` nunca lo toca en el resume.
* `gic_test_pending()` (`gic_internal.h:166`): para una línea de **nivel** el pendiente es
  `pendiente || (nivel && !flanco)`; el nivel lo pone el dispositivo con `gic_set_irq()`, y `gic_update()`
  solo la considera si además está **habilitada** — de ahí que el bit de la foto sea condición necesaria para
  cualquier despacho de esa línea.
* `A6K_NUM_IRQ = 256` (`sony_a6000.c:159`) y `GIC_ID(n) = n-32`; la 171 sale con `target = CPU0`
  (`a6k_gicd_itargetsr[34] = 0x01010104`, byte 3) y la 172 con `target = CPU1` (`[35] = 0x02040402`, byte 0).

Con eso, los cuatro escenarios posibles:

| escenario | 171/172 en la foto | nivel del LDEC tras el reset | ¿IRQ al resume? | efecto observable |
|---|---|---|---|---|
| cámara, sello propio (3.21/4.10/4.11) | 0/0 | 0 | **no** | nada; el driver y el hardware coinciden (enmascarada) |
| cámara, sello del PC (4.19/4.20) | 1/1 | 0 (el SoC se apaga) | **no** | línea armada + driver que cree tenerla enmascarada |
| cámara, sello del PC **con retención** de dominio | 1/1 | 1 | **sí** | se atiende y se acusa (`+0x30`), o tormenta si el handler no acusa |
| emulador, sello del PC (5/6) | 1/1 | 0 (máquina nueva) | **no** | `gic_save` en RAM dice `0xe0001c03` y el GIC queda con 171/172 habilitadas; con el sello de la cámara (4/7) los bits quedan a 0 y no se arma nada |

**INFERIDO:** los dos bits no transportan ninguna interrupción; transportan una **incoherencia de estado**
entre el hardware y el libro de `disable_irq`. La consecuencia verificable de esa incoherencia es de
*bookkeeping*: el siguiente `enable_irq(171)` del driver se ejecuta con `desc->depth == 0` y el kernel imprime
`Unbalanced enable for IRQ 171` (`kernel/irq/manage.c`), y hasta que el `wait` vuelve a enmascarar la línea
queda armada. Es una firma barata de buscar en las klog de la cámara con el sello del PC (§7, E5) y **no** la
tienen los volcados de este disco.

Conclusión de §5: la afirmación del tema 22 §1 («la IRQ se queda alta, el driver no llega a su
`boss_hw_ldec_wait` y la línea viaja habilitada») **no se sostiene tal cual**: en el camino de suspensión,
`boss_hw_ldec_wait` lo llama `ldec_suspend` (§2.3) y enmascara al salir. Se sostiene solo si la foto **no** se
toma por suspensión.

---

## 6. ¿El 122 es condición necesaria o suficiente?

### 6.1 La fase, en las medidas que existen

Definición operativa: **fase buena** = `LC start.` **antes** de `ACT_ALL` (cámara 4.11: −926,1 ms) y **sin**
`0x13`; **fase mala** = `LC start.` **después** de `ACT_ALL` (4.19: +1481,9; 4.20: +1473,96) y `0x13` +36 ms
después (tema 54 §2, **MEDIDO** ajeno).

| # | sello | máquina | LC − ACT_ALL | `0x13` | foto `enable[5]` |
|---|---|---|---|---|---|
| 1 | 4.11 real | cámara | **−926,1** | no | `0xe0000403` |
| 2 | 4.19 PC | cámara | **+1481,9** | sí | `0xe0001c03` |
| 3 | 4.20 PC | cámara | **+1473,96** | sí | `0xe0001c03` |
| 4 | 4.11 real | emulador | −1475,3 | **sí** | `0xe0000403` |
| 5 | 4.20 PC | emulador | −1015,0 | **sí** | `0xe0001c03` |
| 6 | 4.20 PC +145 | emulador | −892,8 | **sí** | `0xe0001c03` + nivel derivado |
| 7 | 4.11 real +145 | emulador | −1348,3 | **sí** | `0xe0000403` + nivel forzado |

### 6.2 Veredicto por proposición

| proposición | veredicto | por qué |
|---|---|---|
| P1 «el 122 cambia la foto del GIC» | **NO por el camino de suspensión** | `ldec_suspend` enmascara la 171 en las dos ramas (§2.3, bytes). Solo cambiaría la foto si el suspend **cuelga** antes (y entonces no hay sello) o si la foto se toma en vivo. **INFERIDO**; E1 lo decide |
| P2 «`0xe0000403` es invariante de la cámara» | **sí**, 3 sellos | 3.21 en bytes aquí + 4.10/4.11 reportados |
| P3 «los bits 171/172 cambian el despacho tras el resume» | **solo lo arman** | no hay `ISPENDR` en la foto y el periférico se resetea; el efecto es una IRQ que el driver no espera cuando algo afirme el nivel (§5) |
| P4 «el 122 es **necesario** para la fase buena» | **no** | filas 4 y 7: con la foto de la cámara el emulador **también** apaga con `0x13`; con la foto del PC (filas 5/6) tampoco hay correlación bit↔fase. La fase la fija cuál de los dos caminos despacha ORIL 3 (temas 54/55) |
| P5 «el 122 es **suficiente** para la fase buena» | **no** | la fase mala de la cámara es la **otra** ruta (activación de app, `0x00920108` → `k_upm_liro_start`); el emulador no la usa nunca. Y el efecto máximo medido de la foto sobre la línea de tiempo es **+522 ms en `ACT_ALL`** (tema 45, **MEDIDO** ajeno), un orden de magnitud por debajo de los ~1 474 ms de la cámara |
| P6 «el 122 es **necesario** para la fidelidad del sello» | **no demostrado, y probablemente tampoco** | por P1. La explicación que queda en pie para el `0xe0001c03` del PC es **captura de RAM en vivo** (sin suspend) o un `enable_irq` desbalanceado previo, no la carrera del DMAC. **HIPÓTESIS** |
| P7 «el 122 corrige el modelo del LDEC» | **sí, y ese es su valor** | la carrera hold/release existe (bytes del driver, §2.2) y el modelo anterior descartaba el flujo; con el flujo descartado el `wait` sí se queda sin fin → cuelgue del suspend (§2.3) |

### 6.3 Conflictos con informes de la misma fecha (para el integrador)

* **Con `tema-22-gic.md` §1 y `tema-60-sellado-pc.md` §0.5** (mecanismo «la foto se tomó con un trabajo del LDEC
  en vuelo porque `ldec.ko`/`lld.ko` no llegaron a `disable_irq(171/172)`»): **no se sostiene tal cual**. En el
  camino de suspensión, `boss_hw_ldec_wait` **lo llama `ldec_suspend`** y enmascara al salir en las dos ramas
  (§2.3, bytes). Para que el mecanismo viva hace falta explicar **cómo se salta ese `disable_irq`**: o la foto
  no se toma por suspensión (captura en vivo), o el suspend se cuelga antes de `ldec_suspend` — y entonces no
  hay sello. El censo del tema 60 (154 palabras, cobertura de RAM idéntica) **no cambia** mi conclusión: dice
  *qué* difiere, no *cómo* llegó ahí.
* **Con `tema-54-fase-lc.md` §3(ii)** (el GIC no mueve la fase): **coincide**, y aquí queda explicado el porqué
  mecánico: la foto no transporta pendiente y el resume solo escribe *set* (§5).
* **Con el censo del `tema-60`** (1 164 secciones, 42 236 páginas en el WBI1 de fábrica): mi lectura del chunk
  `0x8035C000` y el número de secciones **coinciden** (1 164 ficheros extraídos); su bloque de 154 palabras es
  el mismo que mido aquí.

**Resumen de la respuesta:** el 122 **no es condición necesaria ni suficiente para la fase del LC**, y tampoco
está demostrado que sea necesario para el byte del sello. Lo que sí arregla es un fallo real del modelo (el
flujo que llega durante el *hold* se perdía), y el efecto colateral más probable de ese fallo **no** es la foto
sino el **cuelgue del suspend** que el tema 22 §7 no consiguió cerrar.

---

## 7. Experimento diseñado (no ejecutado): cómo se cierra cada pieza

Reglas para todas: mismo árbol COW (`cp -a --reflink=always`), un QEMU a la vez, muerto por PID;
**una sola variable por corrida**; no se toca el árbol compartido ni `orden.txt` (las variantes se aplican a
mano en la copia, después de la pila).

### E1 — ¿el 122 cambia el byte del sello? (necesidad, P1)
* Material: NAND sin WBI sellada (se sella con la escalera), `completa.py escalera NAND CARPETA --minutos 20`.
* A: copia con la pila de `orden.txt`. B: la misma copia con `patch -R -p1 < 122-…` antes de `ninja`.
* Leer: `nflasha5` → parsear el chunk de PA `0x80393F80` (`fwtool.sony.wbi.readWbi`) → 8 palabras.
* Criterio: A = `0xe0000403` y B = `0xe0001c03` ⇒ el 122 es **necesario** para el byte. Si A = B = `0xe0000403`
  ⇒ **no lo es** (y la hipótesis de la captura en vivo gana). Si B ≠ `0xe0001c03` pero tampoco `0xe0000403`,
  hay una tercera causa y T68-1 (172) pasa a primer plano.
* Bloqueo: hace falta compilar QEMU (solo `maquina-158`) y una NAND sin sello.

### E2 — ¿los dos bits cambian el despacho? (P3)
* Material: la WBI sellada **de A**, dos copias. `v1`: tal cual. `v2`: `word[5] |= 0x1800` **en la imagen**
  (8 bytes en el chunk, es edición de fichero, no de cámara).
* Medida: gancho débil `a6k_gic_ack_hook(irq)` (ya existe en el 145) para dejar en el log cada `ack` de 171/172
  con ns virtuales; más `entry_resume`, `LC start.`, `ACT_ALL`, `0x13`, `SUS_ERROR`.
* Criterio: en `v2` debe haber **ack de 171 en los primeros 10 ms** tras el resume y en `v1` **ninguno** hasta
  el uso normal; si no lo hay, el modelo del LDEC no afirma nivel y la afirmación de §5 queda confirmada (la foto
  sola no dispara nada). Si además `LC − ACT_ALL` no cambia de signo, la foto **no** es suficiente (P5).

### E3 — ¿bit o nivel? (tormenta vs no)
* Añadir al modelo (parche de sonda, fuera de la pila) la opción «afirmar el nivel de la 171 al reanudar» y
  correr con `v1` (bit a 0) y `v2` (bit a 1). Cuatro celdas.
* Criterio: si el par (nivel sí, bit no) también produce IRQ, el bit es irrelevante; si (nivel sí, bit sí)
  produce tormenta o retraso > 300 ms en `APP_ON`, la cadena «bit habilitado ⇒ fase mala» vuelve a estar viva y
  habría que buscar por qué la cámara con el sello del PC tiene el nivel alto (retención de dominio).

### E4 — el emulador con el sello de la cámara (necesidad, P4)
* Repetir la fila 4 del tema 54 (NAND `lista-412` en el emulador) con esta pila. Criterio: si sale `0x13` con
  `0xe0000403`, el bit no es necesario para la fase, en la misma pila y con la misma medida.
* Bloqueo: la NAND `lista-412` y los paquetes no están en este disco (regla del encargo).

### E5 — la firma del `enable_irq` desbalanceado (§5)
* `grep -n "Unbalanced enable for IRQ 17[12]"` en la klog de las capturas de la cámara con el sello del PC
  (4.19/4.20) y en la klog del emulador con `v2`. Criterio: si aparece, la incoherencia que describe §5 es
  real y el bit 11 es su testigo; si no aparece en la cámara, el bit 11 del sello del PC **no** viene de un
  trabajo en vuelo y P1 se cierra en contra del tema 22.

### E6 — dónde se cuelga el suspend (tema 22 §7 → T68-2)
* `grep "UDIF: suspend start:"` en la klog del emulador con la palanca. Predicción (de los bytes de §2.3 y §3.2):
  el último `start:` sin su `end:` será **`lld`**, no `ldec` — porque `lld_suspend` espera en un bucle **sin
  plazo** a que el LDEC diga «idle» (`0x4a2c`↔`0x4a3c`). Criterio: si es `lld`, el cuelgue del tema 22 y la
  carrera del DMAC son **el mismo fallo** y el 122 sí lo arregla; si es un driver anterior, no.

---

## 8. Estado real del test `test_emu_wbi_22_gic.py`

Ejecutado en este repo (no toca QEMU), con `A6000_COMPLETO=/home/nicolas/a6000-emulador`:
**6 pasan, 6 fallan**.

* Pasan los 6 que no necesitan los volcados: «solo toca el LDEC» y «dice lo que hace» (texto del parche),
  «aplica/revierte limpio» (necesita el árbol de QEMU, no los datos), la aritmética de los dos bits, y los dos
  casos del `_Motor`.
* Fallan **por rutas, no por contenido**: el test resuelve `ROOT = arnes/` y busca `linux-kernel.tar.gz`,
  `analysis/camera-extract/rootfs/kmod/{ldec.ko,lld.ko}` y
  `reports/evidence/film-pb-1-ssbi-20261126/wbi-sony-klog.log`, que en este repo **no existen** (viven en el
  repo principal, y ese último **no está en ningún sitio del disco**: lo he buscado y no aparece).
  Reproducidas a mano contra los ficheros reales, esas seis comprobaciones **dan lo que el test espera**
  (§2.2, §2.3, §3.2, §4): la evidencia existe, lo que falta es que el test sepa dónde.

Defectos que propongo corregir (texto, **sin aplicar**):

1. **Rutas**: un `_dato(rel)` que pruebe `arnes/…` y, si no, `../sony-a6000-electronic-shutter/…`, y que haga
   `pytest.skip` cuando no esté. Hoy falla en vez de omitir, y eso en CI ya está cubierto con `CI=1` pero no en
   local.
2. **`_Motor` no es `ldec_try`**: su condición de fin es `len(flujo) >= páginas` (2), mientras el C exige
   `complete && n > cap - 4096` (más de 4 096 B de salida con 2 páginas). Con los 3 bytes del propio test, el
   modelo C **nunca** completaría. El test demuestra una idea, no el comportamiento; o se reescribe con la
   aritmética real, o se etiqueta «ilustrativo» en el docstring.
3. **Falta el test que hoy es el importante**: `ldec_suspend` (0x3c) → `boss_hw_ldec_wait` (`0x50`) →
   `boss_hw_ldec_disable_irq` (`0x1030`) → `__udif_disable_irq` (`0xebc`), con los `R_ARM_CALL` de `.rel.text`.
   Es lo que decide si el sello puede llevar el bit 11 y contradice el docstring actual. (Necesita `ldec.ko`,
   es decir, el repo principal.)
4. El docstring punto 4 es correcto pero incompleto: la foto se escribe tal cual en `GICD_ISENABLER`, **pero no
   viaja el pendiente**; conviene añadir la frase para que nadie lo lea como «IRQ en vuelo al reanudar».

---

## 9. Límites (lo que este informe NO demuestra)

* **No he ejecutado nada en QEMU** (no puedo compilar ni lanzar): todo lo de máquina es **MEDIDO ajeno**
  (temas 22, 45, 54, 55) y sus artefactos (`~/.cache/a6000-emu/ag45`, `ag54`) **no están en este disco**.
* **Los volcados de la cámara 4.10/4.11 y los paquetes 4.19/4.20 no están en disco** (regla del encargo): sus
  `enable[5]` son reportados, no verificados por mí. Lo verificado por mí es el **3.21** del paquete y la
  aritmética del delta.
* **La 172 no está cerrada** (T68-1): su pareja enable/disable en `lld.ko` no la he resuelto (una llamada cae
  en una función sin símbolo) y `lld_suspend` no la enmascara. El 122, que solo toca el LDEC, **no puede** por
  sí solo explicar el bit 12.
* **No sé si el bloque LDEC retiene su estado** a través del suspend de la cámara. Si lo retiene, un trabajo a
  medias deja el nivel alto y la IRQ sí se dispara al reanudar; si no, no hay IRQ. De esto depende el escenario
  3 de §5 y el experimento E3.
* El `3.21` es un sello **anterior** a la 4.x: prueba que `0xe0000403` es lo normal en un sello de fábrica,
  pero no que la 4.11 sea idéntica (eso lo dicen los temas 13/22/54).
* La klog del 3.21 no trae `LC start.`: **no** sirve para la fase (§4).
* Nada nuevo sobre la causa íntima de la fase (T54-1/2/3): sigue abierta y este informe no la toca.

---

## 10. Reproducción

```bash
# 1. la foto del GIC de la WBI 3.21 (154 palabras, activa y primask)
python3 - <<'EOF'
import struct, pathlib
b = pathlib.Path("firmware/extracted/wbi-sections/0006-8035c000.bin").read_bytes()
w = struct.unpack_from("<154I", b, 0x80393F80 - 0x8035C000)
print([f"{x:08x}" for x in w[:8]], f"primask={w[152]:08x}",
      "delta vs PC:", f"{w[5] ^ 0xE0001C03:08x}")
EOF
# 2. la klog del sello dentro de la misma sección
python3 -c "import pathlib;b=pathlib.Path('firmware/extracted/wbi-sections/0006-8035c000.bin').read_bytes();\
i=b.find(b'Suspending console(s)');print(b[i:i+3000].decode('latin1'))"
# 3. quién enmascara la 171 en el driver (ARM, no Thumb)
llvm-readelf -rW ldec.ko | grep -E "udif_(disable|enable)_irq|boss_hw_ldec_(wait|disable_irq)"
llvm-objdump -d --triple=armv7-linux-gnueabi --no-show-raw-insn \
    --start-address=0x3c --stop-address=0x64 ldec.ko      # ldec_suspend → boss_hw_ldec_wait
# 4. el parche: aplicado o revertible
cd a6000-qemu && patch -p1 --dry-run -R < ../arnes/scripts/emu/maquina/122-gic-ldec-en-vuelo.patch
# 5. el test, en este repo (6 pasan, 6 no pueden pasar: faltan datos del repo principal)
A6000_COMPLETO=/home/nicolas/a6000-emulador python -m pytest arnes/tests/test_emu_wbi_22_gic.py -q
```

## 11. Ficheros

* `arnes/reports/emu-wbi-100/tema-68-gic-sellado.md` — este informe.
* Revisados, **sin modificar**: `arnes/scripts/emu/maquina/122-gic-ldec-en-vuelo.patch`,
  `arnes/tests/test_emu_wbi_22_gic.py`, `a6000-qemu/qemu/hw/misc/cxd90014_ldec.c`,
  `a6000-qemu/qemu/hw/intc/arm_gic.c`, `a6000-qemu/qemu/hw/arm/sony_a6000.c`.
* Evidencia leída (repo principal, solo lectura): `firmware/extracted/wbi-sections/0006-8035c000.bin`,
  `reports/wbi-sections.json`, `linux-kernel.tar.gz` (`arch/arm/mach-cxd90014/{gic.c,core.c,pm.c,
  include/mach/irqs.h}`, `drivers/udif/{irq.c,driver.c}`), `analysis/camera-extract/usr/kmod/{ldec.ko,lld.ko}`
  (copia en `hv/harness/stage/cam/kmod`).
* Pendientes nuevos que propongo para `PENDIENTES.md` (los integra el orquestador):
  **T68-1** «172 (NANDC): pareja enable/disable en `lld.ko` y por qué el sello de fábrica la tiene a 0»;
  **T68-2** «¿el cuelgue de suspend del tema 22 es `lld_suspend` esperando idle sin plazo?» (E6);
  **T68-3** «¿el sello del PC es una captura de RAM en vivo? Comparar su klog: si no hay `UDIF: suspend start`
  ni `Disabling non-boot CPUs` antes del sello, la foto no viene de un suspend» (E5).
