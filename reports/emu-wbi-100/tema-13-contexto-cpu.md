# Tema 13 — Contexto de CPU y periféricos restaurados al reanudar

`reports/emu-wbi-100` · tema 13 (contexto de CPU) · 30-11-2026 · rama de trabajo `ag13`

## 0. Veredicto en ocho líneas

1. El contexto de CP15 que viaja en la WBI son **exactamente 13 palabras** y son las que apila
   `cxd90014_cpu_suspend`; el emulador (4.20 sellado en el PC) las reproduce **igual que la cámara** salvo tres
   palabras dinámicas (TTBR0, CONTEXTIDR, TPIDRURO) y `TPIDRPRW`, que nadie lee. `ARNES-A5` queda confirmado con
   las dos WBI de la cámara. **MEDIDO + VERIFICADO EN BYTES**.
2. El camino de reanudación (`cxd90014_cpu_resume`) restaura esas 13 palabras y **re-inicializa** SCTLR, ACTLR,
   TLBs, cachés L1, SCU y PL310. QEMU implementa todo lo que el kernel toca: **no falta ningún registro CP15**
   (barrido exhaustivo de todas las instrucciones `mcr/mrc p15` del `vmlinux.bin`). **VERIFICADO EN BYTES**.
3. **El GIC no se re-inicializa: su estado viaja dentro de la WBI**, en `static struct gic_info gic_save`
   (`0x40393F80`, 154 palabras). Cámara y emulador coinciden en **153 de 154** palabras.
4. La palabra que difiere es la máscara de habilitación: la cámara deja **LDEC (171) y NANDC (172) enmascaradas**
   en sus **dos** sellados independientes (4.10 y 4.11, idénticos byte a byte); el 4.20 sellado en el PC las lleva
   **habilitadas**. Al reanudar en la cámara se escribiría esa máscara de más. **MEDIDO**.
5. La L2 del emulador **no tenía la geometría de la cámara**: el `l2x0` de QEMU arranca con AUX de 8 vías/16 KB y
   la cámara tiene **16 vías/32 KB/512 KB**. Con eso, `pl310_init` invalidaba `0xff` vías en vez de `0xffff` en
   cada reanudación y el klog emulado no podía imprimir la línea de la cámara. **Parche 113** lo corrige (AUX
   `19:16 = 0x5` y filtro de direcciones `0x80000000-0xd0000000`, los dos medidos en el klog de la cámara).
6. Timers (global/local/watchdog), PMU, `c9`/`c10` (lockdown), `c13 FCSE`, `VBAR` y VFP/NEON **no se guardan ni se
   restauran**; ninguno de ellos guarda estado del kernel en la imagen, y los que el kernel usa se re-inicializan
   desde constantes o desde la pila. Detalle y veredicto por registro en §5.
7. `VBAR` es el único registro “vivo” que no está en el contexto: el kernel **nunca** lo escribe (barrido
   exhaustivo) y las dos máquinas acaban con los vectores en `0xFFFF0000` (cámara: `SCTLR.V=1`/cargador; QEMU:
   `SCTLR.V=1` se aplica antes que `VBAR`, `target/arm/helper.c:8752`). **INFERENCIA Fuerte**.
8. **Nuevo pendiente propuesto** (sin fila, lo decide el orquestador): averiguar por qué el 4.20 sellado en el PC
   habilita LDEC/NANDC y añadir la comprobación de `gic_save` a `audita_wbi.py` (§7).

## 1. Material y método

| Elemento | Ruta / valor |
| --- | --- |
| Kernel | `firmware/extracted/fw321/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked_unpacked/vmlinux.bin`, 3 478 912 B, SHA-256 `1ad249a2…5053`; base VA `0x40038000` (`offset = VA - 0x40038000`) |
| Kallsyms de la cámara | `analysis/camera-dumps/senser-shell-20261020-180946/shell.txt` (`sleep_save_sp` `0x4005249c`, `cxd90014_cpu_resume` `0x400523cc`, `pl310_init` `0x4004fbf4`, `vfp_pm_suspend` `0x40038cd4`, `gic_cxd90014_suspend` `0x4004f1c0`) |
| OSS de Sony (código plataforma) | `analysis/session18/codex-g/oss-linux/linux/arch/arm/mach-cxd90014/{sleep.S,resume.S,gic.c,pl310.S,core.c,pm.c,timer.S}`, `arch/arm/mm/cache-l2x0.c`, `arch/arm/kernel/sleep.S` |
| WBI de la cámara 4.11 | `analysis/camera-dumps/20261128-411-wbi1/part00..07.bin` (60 MiB) → `wbi_member` → 42 284 864 B |
| WBI de la cámara 4.10 | `analysis/camera-dumps/20261128-wbi1-sellada/part00..07.bin` → 35 277 728 B |
| WBI sellada en el PC (4.20) | `build/wbi_propio/cfw-420-sellada-pc-a5/package-4.20/firmware_packed.dat` → miembro `nflasha5`, 39 539 680 B |
| Klog de la cámara (L2) | `analysis/camera-dumps/20261109-swd-360/klog.txt:29018-29027` (fw 3.21) |
| Modelo QEMU | `$A6000_COMPLETO/a6000-qemu/qemu`: `hw/arm/sony_a6000.c`, `hw/misc/arm_l2x0.c`, `target/arm/helper.c`, `target/arm/cpregs-pmu.c` |
| Manual Cortex-A5 TRM | **no está en el repo** (`references/manuals/` solo trae el manual de servicio y el FM3). Todo lo que dependa del TRM va marcado INFERENCIA y se apoya en el OSS + QEMU + el ARM ARM. |

Método: (a) leer del `vmlinux.bin` **todas** las instrucciones `mcr/mrc p15` (barrido de 4 B en 4 B de
`0x40038000-0x40333024`, decodificando `cond 1110, coproc 15`), (b) desensamblar `sleep.S`/`resume.S` y compararlo
con el OSS, (c) leer las tres WBI palabra a palabra en las direcciones que salen de (a) y de kallsyms, (d) leer el
modelo QEMU. Etiquetas: **MEDIDO** (leído en una captura real o en la WBI), **VERIFICADO EN BYTES** (offset/binario),
**INFERENCIA** (se deduce del código, se dice de dónde), **HIPÓTESIS** (a probar, con criterio).

## 2. Lo que guarda `cpu_suspend`: 13 palabras (y ni una más)

`cxd90014_cpu_suspend` (`sleep.S`) hace dos `stmfd` y publica el sp físico en `sleep_save_sp`:

```text
  mrc p15,0,r2,c1,c0,0 ; mrc p15,0,r3,c1,c0,1 ; mov r4,sp ; stmfd sp!,{r2-r4}   @ SCTLR, ACTLR, sp
  mrc p15,0,r2,c3,c0,0 ; mrc p15,0,r3,c1,c0,2 ; mrc p15,0,r4,c2,c0,2           @ DACR, CPACR, TTBCR
  mrc p15,0,r5,c2,c0,0 ; mrc p15,0,r6,c2,c0,1                                  @ TTBR0, TTBR1
  mrc p15,0,r7,c13,c0,1; ... r8 c13,c0,2 ; r9 c13,c0,3 ; r10 c13,c0,4          @ CONTEXTIDR, TPIDRURW/RO/PRW
  mrc p15,0,r11,c10,c2,0 ; mrc p15,0,r12,c10,c2,1 ; stmfd sp!,{r2-r12}         @ PRRR, NMRR
  mov r0,sp ; bl sleep_phys_sp ; ldr r1,=sleep_save_sp ; str r0,[r1]
```

Por el orden de los `stmfd` (el registro más bajo va a la dirección más baja) el área queda:

| `+` | registro | CP15 | cámara 4.11 (MEDIDO) | cámara 4.10 (MEDIDO) | emulador 4.20 (MEDIDO) | veredicto |
| ---: | --- | --- | --- | --- | --- | --- |
| 0x00 | DACR | `c3,c0,0` | `0x00000015` | `0x00000015` | `0x00000015` | igual |
| 0x04 | CPACR | `c1,c0,2` | `0xc0f00000` | `0xc0f00000` | `0xc0f00000` | igual |
| 0x08 | TTBCR | `c2,c0,2` | `0x00000000` | `0x00000000` | `0x00000000` | igual |
| 0x0c | TTBR0 | `c2,c0,0` | `0x8cf9404a` | `0x8dacc04a` | `0x8da9804a` | **dinámico** (base de la tabla de páginas del proceso; `…4a` = atributos NOS RAZ) |
| 0x10 | TTBR1 | `c2,c0,1` | `0x8003404a` | `0x8003404a` | `0x8003404a` | igual |
| 0x14 | CONTEXTIDR | `c13,c0,1` | `0x00000041` | `0x000000b1` | `0x000000b1` | **dinámico** (ASID del proceso que suspende) |
| 0x18 | TPIDRURW | `c13,c0,2` | `0` | `0` | `0` | igual |
| 0x1c | TPIDRURO | `c13,c0,3` | `0x040916d0` | `0x040716d0` | `0x040ca6d0` | **dinámico** (TLS del usuario) |
| 0x20 | TPIDRPRW | `c13,c0,4` | `0x00282116` | `0x00280116` | `0x00000000` | **valor de reinicio sin definir**: el kernel 3.0 solo lo *escribe* al restaurar (`mcr` en `0x40052434`), nunca lo lee. Inocuo (coincide con §5b del informe central) |
| 0x24 | PRRR | `c10,c2,0` | `0x000a81a8` | `0x000a81a8` | `0x000a81a8` | igual (NOSn RAZ en el A5) |
| 0x28 | NMRR | `c10,c2,1` | `0x40e040e0` | `0x40e040e0` | `0x40e040e0` | igual |
| 0x2c | SCTLR | `c1,c0,0` | `0x10c5387d` | `0x10c5387d` | `0x10c5387d` | igual (M, A, C, I, Z, V=1) |
| 0x30 | ACTLR | `c1,c0,1` | `0x00006041` | `0x00006041` | `0x00006041` | igual: `0x6000` (cargador) + bit 6 SMP + bit 0 FW, que pone `__v7_ca5mp_setup` (`proc-v7.S:325-344`) |
| 0x34 | *sp virtual* | — | `área+0x38` | `área+0x38` | `área+0x38` | invariante estructural (no es registro) |
| 0x38… | marco `{r4-r12,lr}` | — | 10 palabras, ≥4 dentro del texto del kernel | ídem | ídem | prueba de que **no hay un registro 14** |

Evidencia: `tests/test_emu_wbi_13_contexto_cpu.py` (13 palabras, invariante del sp y marco dentro de
`0x40038000-0x40333024`) en verde. La interpretación “13 palabras” también cuadra con `resume.S`, que hace
`ldmfd r0!, {r2-r12}` + `ldmfd r0!, {r2-r3, sp}`: 11 + 3, es decir **14 lecturas** pero la última es el sp, no un
registro CP15.

## 3. Lo que restaura `cxd90014_cpu_resume` (bytes del kernel de la cámara)

`0x400523cc` (`cxd90014_cpu_resume`), desensamblado del `vmlinux.bin` y coincidente instrucción a instrucción con
`mach-cxd90014/resume.S`:

| VA | instrucción | efecto | emulador |
| --- | --- | --- | --- |
| `0x400523cc` | `msr cpsr_c,#0xd3` | SVC, IRQ/FIQ enmascaradas | igual |
| `0x400523d0` | `bl v7_flush_kern_cache_all` | limpia+invalida L1 D, invalida L1 I, `outer_cache.flush_all` → PL310 | igual (QEMU) |
| `0x400523dc` | `mcr p15,0,r0,c8,c7,0` | `TLBIALL` | igual |
| `0x400523e4` | `mrc/mcr p15,0,r0,c1,c0,0` con `bic #7`, `bic #0x1100` | MMU/cachés/A y bit 8 `s`, bit 12 `I` a 0 | igual |
| `0x400523fc` | `bl pl310_init` | L2: disable, latencias 0, AUX, invalida vías, sync, limpia IRQ | **parche 113** (§6) |
| `0x40052400` | `bl cxd90014_smp_init` | SCU + arranque de los núcleos 1-3 | igual |
| `0x40052404-0x4005240c` | `ldr r0,=sleep_save_sp; ldm r0!,{r2-r12}` | 11 palabras | igual |
| `0x40052410` | `mcr p15,0,r2,c3,c0,0` | DACR | igual |
| `0x40052414` | `mcr p15,0,r3,c1,c0,2` | CPACR + `isb` | igual |
| `0x4005241c-0x40052424` | `mcr c2,c0,2 / c2,c0,0 / c2,c0,1` | TTBCR, TTBR0, TTBR1 | igual |
| `0x40052428-0x40052434` | `mcr c13,c0,1..4` | CONTEXTIDR, TPIDRURW/RO/PRW | igual |
| `0x40052438-0x4005243c` | `mcr c10,c2,0 / c10,c2,1` | PRRR, NMRR | igual |
| `0x40052440` | `ldm r0!,{r2,r3,sp}` | SCTLR, ACTLR, sp | igual |
| `0x40052444-0x40052458` | `str 0xf, [0xf800000c]; [0xf8000000] \|= 1` | SCU: invalida todo + habilita | igual (`a9mpcore_priv`) |
| `0x4005245c` | `orr r3,r3,#0x20` ; `mcr p15,0,r3,c1,c0,1` | ACTLR con **bit 5** | QEMU lo anula (`a5_actlr_write`: bit 5 RAZ/WI); en la cámara el SMP ya viene en el bit 6 del ACTLR guardado: **sin efecto observable en ninguna de las dos** |
| `0x40052480` | `mcr p15,0,r2,c1,c0,0` ; `mov pc,r1` | enciende MMU/cachés y salta a `resume_after_mmu` | igual |

Después, ya en C (`pm.c:_cxd90014_pm_enter`): `cpu_init()`, `ssboot_setmode()`, `boot_time_takeover()`,
`cxd90014_timer_early_init()` (`0x4004efc0`: re-programa el timer de sched con `0x1031` solo si difiere), y
`cxd90014_syscore_ops.resume` → `cxd90014_board_init()` (`0x4004fbd8`: PCIe + `bam_powersave(1)`) +
`gic_cxd90014_resume()` (§4).

## 4. El GIC **sí** viaja en la WBI (`gic_save`) — hallazgo principal

`mach-cxd90014/gic.c` guarda el distribuidor y la interfaz de CPU en RAM, y `core.c` los llama desde los hooks
syscore (antes de crear la imagen / después de reanudar):

```c
struct gic_info { u32 enable[NR_IRQS/32]; u32 prio[NR_IRQS/4]; u32 target[NR_IRQS/4];
                  u32 config[NR_IRQS/16]; u32 primask; u32 binary; };   /* NR_IRQS = 256 */
static struct gic_info gic_save;                 /* VA 0x40393F80, verificado en bytes */
void gic_cxd90014_suspend(void) { … readl(ENABLE_SET/PRI/ITARGETSR/ICFGR + PRIMASK) … }
void gic_cxd90014_resume(void)  { … writel(lo mismo) ; GICD_CTRL=1 ; GICC_PRIMASK ; GICC_CTRL=1 ; }
```

Ojo: la variante de `arch/arm/common/gic.c` (`gic_ctx[]`, `CONFIG_SNSC_SSBOOT && !CONFIG_WARM_BOOT_IMAGE`) **no**
está compilada (no aparece `gic_ctx` ni `gic_suspend` en kallsyms): con imágenes warm-boot manda `gic_save`.

Comparación palabra a palabra (154 palabras, `0x40393F80..0x40394200`):

| bloque | palabras | cámara 4.11 | cámara 4.10 | emulador 4.20 | veredicto |
| --- | ---: | --- | --- | --- | --- |
| `enable[0..7]` | 8 | `0000ffff 00000000 00001000 20000000 fa3c0002 e0000403 000000ff c0000300` | **idéntico** | `… e0001c03 …` | **difiere `enable[5]`** |
| `prio[0..63]` | 64 | todo 0 | idéntico | idéntico | igual |
| `target[0..63]` | 64 | todo 0 | idéntico | idéntico | igual (los fija el cargador con `GICD_ITARGETSR`, y el stub del emulador usa los valores medidos en cámara) |
| `config[0..15]` | 16 | todo 0 | idéntico | idéntico | igual |
| `primask` | 1 | `0x000000f0` | idéntico | idéntico | igual |
| `binary` | 1 | 0 | idéntico | idéntico | igual (nadie lo escribe) |

La única diferencia: `enable[5]` cubre las líneas 160-191 y la cámara tiene `0xe0000403` (160, 161, 170,
189, 190, 191) mientras el 4.20 sellado en el PC tiene `0xe0001c03`, es decir **+IRQ 171 (`IRQ_LDEC`) y
+IRQ 172 (`IRQ_NANDC`)** (`mach-cxd90014/include/mach/irqs.h`). Consecuencia si se instala un paquete sellado así:
`gic_cxd90014_resume()` escribe esa máscara en el distribuidor de la cámara y **habilita LDEC y NANDC**, que en la
cámara están enmascaradas en las dos fotos (las mismas líneas que el klog del arnés señala como problemáticas:
`cxd90014-ldec` descomprimiendo de más y `nandreg`). **MEDIDO** (4 valores, 3 imágenes, 2 sellados de cámara) y
**VERIFICADO EN BYTES** (la dirección `0x40393F80` sale del literal de `gic_cxd90014_suspend` en `0x4004f20c` y del
bucle `+0x8000000-0x1100` de `0x4004f1e0`).

**HIPÓTESIS sobre la causa** (no se puede cerrar sin arrancar QEMU, y hoy la máquina está por debajo del umbral de
RAM del brief): LDEC y NANDC enmascaran su línea entre peticiones, y en el emulador quedó una petición en vuelo en
el momento del sellado (el `ldec` emulado es mucho más lento que el real, informe central §6). *Criterio de cierre*:
arrancar el 4.20 en el emulador con ≥2500 MB libres, volcar `enable[5]` justo antes de `pm_suspend` y
`/proc/interrupts`, y repetir con la NAND en reposo; si sale `0xe0000403`, era la petición en vuelo; si sigue
saliendo `0xe0001c03` sin actividad, el modelo del `nand`/`ldec` está dejando la línea alta.

## 5. Lo que **no** se guarda ni se restaura

Barrido completo del `vmlinux.bin`: **todas** las instrucciones con `coproc 15` (ver §1). De ahí sale qué toca el
kernel y qué no:

| registro / estado | CP15 | ¿en la WBI? | ¿lo re-inicializa el kernel? | cámara | emulador | veredicto |
| --- | --- | --- | --- | --- | --- | --- |
| SCTLR | `c1,c0,0` | sí (13 palabras) | se restaura tal cual | `0x10c5387d` | igual | igual |
| ACTLR | `c1,c0,1` | sí | se restaura + `\|0x20` | `0x6041` | igual | igual (bit 5 sin efecto) |
| DACR/CPACR/TTBCR/TTBR0/1/CONTEXTIDR/PRRR/NMRR | `c3`,`c1,2`,`c2`,`c13,1`,`c10,2` | sí | se restauran | — | igual | igual |
| TPIDRURW/RO/PRW | `c13,c0,2..4` | sí | se restauran | — | igual salvo PRW | igual (PRW no se lee) |
| **VBAR** | `c12,c0,0` | **no** | **nunca lo escribe el kernel** (0 apariciones) | cargador; con `SCTLR.V=1` los vectores están en `0xFFFF0000` | QEMU aplica `SCTLR.V` antes que `VBAR` (`helper.c:8752`) → también `0xFFFF0000` | **igual en la práctica** (INFERENCIA) |
| PMU (PMCR/CNTEN/CCNT/EVCNT…) | `c9,c12/c13/c14` | no | no (el kernel 3.0 no tiene hooks; solo `perf_event_v7.c` al abrir un evento) | — | QEMU los implementa (`target/arm/cpregs-pmu.c`) | irrelevante al reanudar |
| Lockdown de caché L1/L2 | `c9,c2,x`, `c9,c1,x`, `c9,c0,0/1` | no | no | — | QEMU: almacenamiento RW (`cp15.c9_data/c9_insn`, `helper.c:499-505`) | sin uso |
| Lockdown de TLB | `c10,c0,x` | no | no | — | QEMU: almacenamiento RW | sin uso |
| FCSE PID | `c13,c0,0` | no | se re-escribe en cada cambio de mm (`0x40049f98`) | 0 | igual | igual |
| Timers: global/local/watchdog | **`c14,c0..`** (ninguna) | no | `cxd90014_timer_early_init()` + `timer_init` por MMIO `0xF2403000`/`0xF8000200`/`0xF8000600` | — | `cxd4115-timer` + `a9mpcore_priv` | igual: **no hay timer CP14 en juego** |
| VFP/NEON: FPEXC/FPSCR | VFP | sí, pero **por hilo** (`thread_info->vfpstate+0x68`; `vfp_pm_suspend` `0x40038cd4` guarda `fpexc` solo si `EN=1`) | `vfp_pm_resume` repone FPEXC; FPSCR y banco se salvan por contexto | depende de la tarea que suspende | igual | igual (valores escritos por el propio kernel) |
| Cachés L1 I/D | `c7,c5/c14` | no | `v7_flush_kern_cache_all` al reanudar | — | QEMU no modela contenido | igual |
| **L2 (PL310)** | MMIO `0xF8002000` | no | `pl310_init` (reinicio) + `l2x0_init` al arrancar | 16 vías / 32 KB / 512 KB / filtro `0x80000000-0xd0000000` | **8 vías / 16 KB / 131072 B / filtro 0** | **DISTINTO → parche 113** |
| SCU | MMIO `0xF8000000` | no | invalida todo + `CTRL\|=1` | — | `a9mpcore_priv` | igual |
| Watchdog SoC | MMIO `0xF2402000` | no | el arnés ya lo apaga/reinicia (`a6k_power_off`) | — | igual | igual (`ARNES-HOT`) |
| MIDR/CTR/CLIDR/CCSIDR | `c0,c0,0/1`, `c0,c0,2` | no | se leen **solo al arrancar**; quedan en globales | A5 `0x410fc051` | igual (parche A5) | igual |

Nota sobre `c14`: en el `vmlinux.bin` **no hay ni una** instrucción `mrc/mcr p15` con `CRn = 14` y coprocesador 15
que no sea ruido de datos; los temporizadores del A6000 son todos MMIO. Eso cierra la parte “timers” del tema sin
modelo nuevo.

## 6. Parche `scripts/emu/maquina/113-contexto-cpu.patch`

Único cambio: `qemu/hw/misc/arm_l2x0.c`, en `l2x0_priv_reset()`:

```text
-    s->aux_ctrl = 0x02020000;      →  +    s->aux_ctrl = 0x02050000;
-    s->filter_start = 0;           →  +    s->filter_start = 0x80000001;   /* FILTER_ENABLE | 0x80000000 */
-    s->filter_end = 0;             →  +    s->filter_end = 0xd0000000;
```

Por qué es fiel y no inventado:

* `AUX[19:16]` es **lo único** del AUX que sobrevive a `l2x0_init` (`aux &= AUX_MASK 0x000f0000; aux |= AUX_VAL
  0x02400000;` y `l2x0_init` fuerza además el bit 22), y de ahí el kernel saca la geometría
  (`ways = 16 si AUX[16]`, `way_size = 1 << (((aux>>17)&7)+3)`) y la máscara de vías que **`pl310_init` invalida en
  cada reanudación** (`(1<<ways)-1`). El valor `0x5` sale de la línea que la propia cámara imprime en su klog
  (`AUX_CTRL 0x02450000` ⇒ `0x02450000 = (aux & 0xf0000) | 0x02400000`).
* El filtro de direcciones **no lo escribe el kernel** (no hay ningún acceso a `0xc00`/`0xc04` en `cache-l2x0.c`,
  solo lecturas en `l2x0_info`) ⇒ es lo que deja el cargador de Sony: `0x80000000-0xd0000000` con `FILTER_ENABLE`
  (bit 0, `cache-l2x0.h:95`). **MEDIDO** en el klog de la cámara.
* Efecto comprobable sin cámara: con el parche, el klog emulado debe imprimir exactamente
  `l2x0: 16 ways, CACHE_ID 0x410000c8, AUX_CTRL 0x02450000, Cache size: 524288 B` y
  `Address Filter: 0x80000000-0xd0000000`, y `pl310_init` escribir `0xffff` en `L2X0_INV_WAY`. Lo comprueba el
  test (`test_geometria_l2_igual_que_la_camara`, `test_filtro_de_direcciones_igual_que_la_camara`).
* Aplica limpio: `patch -p1 --dry-run` sobre el árbol `a6000-qemu` (probado en copia, §8) y ningún otro parche de
  `scripts/emu/maquina/` toca `arm_l2x0.c`.

Riesgo/alcance: no cambia el tamaño real de ninguna caché (el `l2x0` de QEMU es un stub: `INV_WAY`/`CLEAN_INV_WAY`
no hacen nada), así que el parche **no** puede romper nada del arranque; lo que arregla es el valor que el invitado
lee y escribe en esos registros.

## 7. Extensión propuesta de `scripts/wbi/audita_wbi.py` (no lo he tocado: es del tema 20)

Añade el estado del GIC que viaja en la WBI y una comprobación estructural del marco de `cpu_suspend`. Anclajes:
`contexto_cpu`, `fallos_cpu`, la clave `"contexto_cpu"` de `audita()` y la línea `contexto de CPU:` de `fallos()`.
Probado: sobre la WBI de la cámara da **0 fallos**; sobre el 4.20 sellado en el PC da exactamente
`contexto GIC: GIC enable[5] 0xe0001c03 habilita líneas que la cámara enmascara: [171, 172]`.

```diff
--- a/scripts/wbi/audita_wbi.py
+++ b/scripts/wbi/audita_wbi.py
@@ -655,9 +655,47 @@
        "SCTLR", "ACTLR")
 
 
+GIC_SAVE = 0x40393F80  # static struct gic_info gic_save (mach-cxd90014/gic.c): viaja en la WBI
+GIC_CAMPOS = (("enable", 8), ("prio", 64), ("target", 64), ("config", 16), ("primask", 1), ("binary", 1))
+# WBI1 selladas por la cámara (4.10 y 4.11, 20261128): enable[] idéntico palabra a palabra en las dos
+GIC_CAMARA_ENABLE = (0x0000FFFF, 0x00000000, 0x00001000, 0x20000000, 0xFA3C0002, 0xE0000403, 0x000000FF, 0xC0000300)
+GIC_CAMARA_PRIMASK = 0xF0
+CTX_SP = 0x38  # +0x34 guarda el sp virtual; el marco `stmfd sp!, {r4-r12, lr}` de cpu_suspend empieza en +0x38
+
+
 def contexto_cpu(r: Ram) -> dict[str, int]:
+    """Las 13 palabras que apila cxd90014_cpu_suspend (sleep.S), la única forma de CP15 que viaja en la WBI:
+    DACR, CPACR, TTBCR, TTBR0, TTBR1, CONTEXTIDR, TPIDRURW, TPIDRURO, TPIDRPRW, PRRR, NMRR, SCTLR, ACTLR, y
+    detrás el sp virtual con el marco de cpu_suspend (se audita la coherencia, no el valor)."""
     k = r.u(SLEEP_SAVE_SP) - 0x40000000
-    return {n: r.u(k + 4 * i) for i, n in enumerate(CTX)}
+    c = {n: r.u(k + 4 * i) for i, n in enumerate(CTX)}
+    c["_area"] = k
+    c["_sp"] = r.u(k + 0x34)
+    return c
+
+
+def gic_estado(r: Ram) -> dict:
+    """Lo que gic_cxd90014_suspend() copia del distribuidor e interfaz de CPU a gic_save; gic_cxd90014_resume() lo
+    devuelve al GIC al reanudar, así que un valor sellado en otra máquina se escribe tal cual en la cámara."""
+    out, i = {}, 0
+    for n, k in GIC_CAMPOS:
+        out[n] = r.u(GIC_SAVE + 4 * i) if k == 1 else tuple(r.u(GIC_SAVE + 4 * (i + j)) for j in range(k))
+        i += k
+    return out
+
+
+def fallos_gic(g: dict) -> list[str]:
+    """El GIC de la cámara deja LDEC (171) y NANDC (172) enmascaradas en los dos sellados; cualquier línea de más
+    que traiga la WBI se habilita en la cámara al reanudar."""
+    out = []
+    if g["primask"] != GIC_CAMARA_PRIMASK:
+        out.append(f"GIC primask {g['primask']:#x} (cámara {GIC_CAMARA_PRIMASK:#x})")
+    for n, (w, ref) in enumerate(zip(g["enable"], GIC_CAMARA_ENABLE)):
+        nuevas = w & ~ref
+        if nuevas:
+            irqs = [32 * n + b for b in range(32) if nuevas >> b & 1]
+            out.append(f"GIC enable[{n}] {w:#010x} habilita líneas que la cámara enmascara: {irqs}")
+    return out
 
 
 def fallos_cpu(c: dict[str, int]) -> list[str]:
@@ -669,6 +707,8 @@
     if c["PRRR"] >> 24:
         out.append(f"PRRR {c['PRRR']:#x} con NOSn (cámara 0x000a81a8)")
     out += [f"{t} {c[t]:#x} con NOS (bit 5)" for t in ("TTBR0", "TTBR1") if c[t] & 0x20]
+    if c.get("_sp") and c["_sp"] != c["_area"] + CTX_SP:
+        out.append(f"marco de cpu_suspend incoherente: sp {c['_sp']:#x}, área {c['_area']:#x}")
     return out
 
 
@@ -717,6 +757,7 @@
                 "kernel": kernel(r, vml, Kernel()) if vml else {"resultado": "vmlinux.bin no está en el paquete"},
                 "printk": printk(r), "liro": liro(r, ZonaModulos(r, pgd)),
                 "contexto_cpu": {n: hex(v) for n, v in contexto_cpu(r).items()},
+                "contexto_gic": gic_estado(r),
                 "modulos": modulos(r, pgd, fich, Kernel()), "procesos": lista, "hilos": hilos,
                 "ram": firma_ram(r), "modulos_datos": datos_modulos(r, pgd), **resumen}
 
@@ -733,6 +774,7 @@
     if not a["toc_usr_en_ram"]:
         out.append("la WBI no contiene el TOC TPZL completo de /usr del paquete")
     out += [f"contexto de CPU: {f}" for f in fallos_cpu({n: int(v, 16) for n, v in a["contexto_cpu"].items()})]
+    out += [f"contexto GIC: {f}" for f in fallos_gic(a["contexto_gic"])]
     k = a["kernel"]
     if "resultado" in k:
         out.append(k["resultado"])
```

Por qué así: `enable[]` de la cámara es **estable** entre dos sellados independientes (mismo hash), así que sirve
de referencia y solo se denuncian los bits **de más** (nunca más permisivo que la cámara). `prio`/`target`/`config`
también coinciden ya y quedan registrados en el JSON para comparaciones futuras.

## 8. Pruebas

```text
$ .venv/bin/python -m pytest tests/test_emu_wbi_13_contexto_cpu.py -q
...........                                                              [100%]
11 passed in 25.31s
```

Cubre: las 13 palabras contra la cámara 4.11 (`test_contexto_cpu_es_de_trece_palabras`), el marco del llamante
dentro del texto del kernel, `gic_save` contra la cámara (154 palabras), la igualdad de `gic_save` entre los
sellados 4.10 y 4.11, LDEC/NANDC enmascaradas, y la geometría y el filtro de la L2 derivados del parche comparados
con la línea literal del klog de la cámara.

Aplicación del parche, probada en una copia del árbol de QEMU con el fichero original:

```text
$ patch -p1 --dry-run < scripts/emu/maquina/113-contexto-cpu.patch
checking file qemu/hw/misc/arm_l2x0.c
```

Y compila, compilando **solo** ese objeto en mi árbol (`$A6000_COMPLETO/a6000-qemu/qemu/build`, sin `make -j`):

```text
$ ninja libsystem.a.p/hw_misc_arm_l2x0.c.o
[2/2] Compiling C object libsystem.a.p/hw_misc_arm_l2x0.c.o        (rc=0)
```

No he relinkado ni arrancado QEMU: el parche añade un comentario y cambia tres constantes de un `reset`.

## 9. Abierto, criterios de cierre y riesgos

* **LDEC/NANDC habilitadas en el sellado del PC** (§4). HIPÓTESIS con criterio de cierre escrito. Mientras no se
  cierre, cualquier paquete sellado en el PC lleva al GIC de la cámara dos líneas que su propia cámara enmascara.
* **`TPIDRPRW`** difiere (`0x282116` cámara vs 0 emulador). Nadie lo lee; se deja como está (documentado, no se
  “arregla” con un valor inventado).
* **L2 real vs stub**: el parche arregla el *valor* de los registros; QEMU sigue sin modelar contenido de L2 (y no
  hace falta: el kernel no depende del contenido de L2 para reanudar, lo invalida).
* **Manual del Cortex-A5**: no está en el repo. Si alguien lo consigue, los dos puntos a verificar son (a) si el A5
  ignora `SCTLR.V` cuando hay `VBAR` (afecta a §5 fila VBAR) y (b) el valor de reinicio de `ACTLR[14:13]`, hoy
  fijado a `0x6000` en el parche del arnés.
* **Riesgo de la integración**: los otros parches del tema 20/11-19 tocan `cxd90014_*.c`; el 113 solo
  `arm_l2x0.c`. El diff de §7 es contra la versión de `audita_wbi.py` **de hoy**; si el tema 20 la cambia, los
  cuatro anclajes están nombrados para rehacerlo.
