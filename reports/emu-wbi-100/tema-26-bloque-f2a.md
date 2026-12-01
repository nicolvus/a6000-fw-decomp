# Tema 26 — El bloque MMIO de `0xF2A01000` que el emulador «no decodificaba» (EMU-19-B)

**Estado: CERRADO.** El bloque **sí estaba identificado y modelado**: es el **generador de reloj `CLKCRG0(0)`**
(«`CRG11_00`» en el *framework* de Sony) y la máquina ya lo emula con el dispositivo `clkgen` a prioridad −500.
Los 42 977 accesos «sin decodificar» del tema 19 eran un **artefacto de la trampa de estrictez**: iba a
prioridad **−1**, por encima de los modelos mapeados con `sysbus_mmio_map_overlap` (−500) y del
registro-basura `io-f0` (−1000), así que **tapaba el generador de reloj y devolvía 0 en vez del bit de lock**,
dejando al firmware en un bucle (medido aquí: **129 658 880** lecturas en 45 s). Parche `126-bloque-f2a.patch`:
la trampa baja a `INT32_MIN`, el aborto solo puede dispararse sobre lo que la cámara tampoco decodifica, y las
ventanas de registro-basura se vigilan **sin cambiar lo que ve el invitado**.

Todo lo medido en este informe se ejecutó en mi árbol `$HOME/.cache/a6000-emu/ag26` (copia COW con
`cp -a --reflink=always`), un QEMU a la vez y matado por PID. Cámara real: **no se ha tocado**.

---

## 1. Identificación del bloque (VERIFICADO EN BYTES)

Fuente: el kernel de Sony liberado del propio SoC, en el repo:
`analysis/session18/main/sony-oss-extracted/linux/arch/arm/mach-cxd90014/`.

| Dato | Fichero:línea | Contenido |
|---|---|---|
| `CLK0 = 0xf2a00000`, `CLKCRG(base,x) = base + 0x1000*((x)+1)` | `include/mach/platform.h:107,109` | cada generador ocupa **0x1000 B**; `CLKCRG0(0) = 0xf2a01000` |
| `CLKRST4 = 0xf2a30000`, `CLKRST4(x) = base + (x<<4)` | `include/mach/platform.h:133,134` | bloque **hermano** de reset/clock-gate, no el mismo |
| `DECLARE_DIVCLK(CRG11_00, VA_CLKCRG0(0))` | `udif/clock.c:117` | el nombre de Sony para `0xF2A01000`: **CRG11_00** (gen. de reloj del dominio 0, unidad 0) |
| `CLKRST_DATA 0x00 / SET 0x04 / CLR 0x08`; `IPCLKEN0 = 2`, `IPCLKEN4 = 6` | `include/mach/regs-clk.h:32-41` | semántica del bloque CLKRST (escritura-1-en-SET/CLR, DATA = estado) |
| `AVBCKG_ACLK_PS 0` / `AVBCKG_PCLK_PS 4` | `include/mach/regs-avbckg.h:31,33` | registros de `0xF2800000` (APB1) |
| `CXD90014_APB0_BASE 0xf2000000` / `APB1 0xf2800000` | `include/mach/platform.h:52,53` | ventanas donde caen todos estos bloques |

**Registros que usa el firmware** (VERIFICADO EN BYTES, `av-cam.bin`, base de carga `0x43541000`): el pool de
literales de `av-cam` en `0x439327A8..0x439327B8` contiene `0xF2A01010`, `0xF2A01000`, `0xF2A01160`,
`0xF2A01004`, `0xF2A01030`, y el código de `0x43932770` los usa así:

```
43932770  ldr  r0,=0xF2A01160      ; (pool 0x439327B0)
43932772  movs r1,#3
43932774  bl   0x43932308          ; escribir 3            -> +0x160 (configuración del divisor/PLL)
43932778  ldr  r0,=0xF2A01004      ; (pool 0x439327B4)
4393277a  bl   0x43b4a690          ; readl
4393277e  tst.w r0,#1              ; bytes 10 f0 01 0f
43932782  beq  0x43932778          ; bytes f9 d0  -> ESPERA INFINITA a bit0 = 1  (lock)
43932784  ldr  r0,=0xF2A01030      ; (pool 0x439327B8)
43932786  movs r1,#1
43932788  bl   0x43932308          ; escribir 1            -> +0x030 (petición de actualización)
4393278c  ldr  r0,=0xF2A01030
4393278e  bl   0x43b4a690          ; readl
43932792  cmp  r0,#0              ; bytes 00 28
43932794  bne  0x4393278c          ; bytes fa d1  -> espera a que la petición se ponga a 0
```

y el `pc` que aparece en la traza, **`0x43b4a690`, es el `readl` genérico de 32 bits** (`00 68 70 47` =
`ldr r0,[r0]; bx lr`, VERIFICADO EN BYTES): no identifica el periférico, identifica **cómo** se lee.

| VA | Tamaño | Qué es | Registros usados y valor que debe devolver |
|---|---|---|---|
| `0xF2A01000` | 4 KiB | **`CLKCRG0(0)`**, generador de reloj (CRG11_00) | `+0x004` bit0 = **1** (lock); `+0x030` = **0** (la petición se autolimpia); `+0x000/+0x010/+0x130/+0x160` = config latcheada |
| `0xF2A30000` | 4 KiB | `CLKRST4` (reset/clock-gate; **no** es el bloque del tema) | `+0x064 SET` / `+0x068 CLR` = `IPCLKEN4` (baud del UART); `+0x0A4` = `CLKRST4(0xA)+SET` |
| `0xF2800000` | 4 KiB | `AVBCKG` (clock-gating del bus AV) | `+0x000/+0x004` = bits `XPS_A_BAM`/`XPS_P_BAM`, se leen-modifican-escriben |
| `0xF2804000/5000/6000` | 4 KiB | ventana AVB usada por `av-cam` (BAM/queues) | lectura/escritura de registro |
| `0xF2910000` | — | `MACRO`/GPIO-OCTRL (`0xF2912d24..38`) | registro |

**Quién accede** (MEDIDO en la traza propia y atribuido por rango de VA):

| Origen | VA del `pc` | Cómo se sabe |
|---|---|---|
| **`av-cam.bin`** | `0x4393230a`, `0x43932310`, `0x4393266e..0x43932688`, `0x43ad7254..0x43ad74xx`, `0x436d1c26..` | `av-cam.bin` se carga en **PA `0x83541000`** (tabla de carga del Backup que reproduce la máquina, `sony_a6000.c:99`) y el invitado lo ve en el mapa lineal `VA = PA − 0x40000000` ⇒ `0x43541000`; los `pc` caen dentro de `0x43541000..0x44026da4` y **coinciden byte a byte con `av-cam.bin`** (los `pc` anteriores, `0x43b4a690`, `0x4393230a`, verificados) |
| **kernel** (vmlinux) | `0x4004eabc`, `0x4004fb40`, `0x40053568..0x40053594`, `0x401d96d4..0x401d9b34` | `vmlinux.bin` en `0x40008000` + 3,4 MB; coinciden con `clock.c` (baud UART vía `CLKRST4(IPCLKEN4)+SET/CLR`) y `bam.c` (`bam_powersave`, RMW de `AVBCKG`) |
| userland | `0x3f3a64d4..0x3f3a64ec` | VA < `0x40000000`; **no** es `im.elf` (no cae en ninguno de sus 599 `maps` del volcado `20261128-411-wbi1`) ⇒ acceso a `0xF2912d24..` desde otro proceso (GPIO/OCTRL). Sin identificar (ver §8) |

Para qué: `av-cam` **habilita compuertas de reloj** por el camino `0xF2A00024` (=
`CLKRST0 + IPCLKEN0(2) + SET`) y `0xF2A00008`, y **programa el generador** `CLKCRG0(0)` (§ arriba); el kernel
usa `AVBCKG` para el *powersave* del BAM y `CLKRST4` para el reloj de baudios del UART.

---

## 2. Por qué el emulador «no los decodificaba» (MEDIDO)

La máquina **ya modelaba** las dos cosas (referencia `28455f9`, sin cambios por mi parte):

* `clkgen` (dispositivo `cxd90014-regfile` con `clkgen=true`) sobre **9** generadores, entre ellos
  `0xF2A01000`, mapeados con `sysbus_mmio_map_overlap(..., -500)` (`qemu-overlay/hw/arm/sony_a6000.c:2860-2869`),
  y su lectura: `if (s->clkgen && w == 0x004) { v |= 1; } else if (s->clkgen && w == 0x030) { v = 0; }`
  (`qemu-overlay/hw/misc/cxd90014_regfile.c:73-77`) — **exactamente** el protocolo de `av-cam`.
* registro-basura `io-f0` = `0xF0000000` + 128 MiB a prioridad **−1000** (`sony_a6000.c:2801`), que devuelve lo
  último escrito: por eso los demás bloques «funcionan» sin modelo propio.

El tema 19 añadió con `-M estricto=trampa` una `MemoryRegion` de 256 MiB en `0xF0000000` con **prioridad −1**.
En QEMU gana la prioridad **mayor**: −1 > −500 > −1000 ⇒ la trampa se comió `clkgen`, `zma`, `ppu`, `pre`,
`dfe`, `p2s` y las cuatro ventanas `io-*`. Dos consecuencias, las dos medidas:

1. **Falso positivo**: cualquier acceso a un bloque ya modelado se anotaba como «sin decodificar».
2. **Cambio de comportamiento del invitado** (lo que el tema 19 quería evitar): la lectura de `0xF2A01004`
   devolvía **0** en vez de **1** ⇒ el `beq` de `0x43932782` no sale nunca.

---

## 3. El parche `126-bloque-f2a.patch`

Aplica **después** de `119-estrictez.patch` (`patch -p1`, rutas `a/qemu/...`); verificado con
`patch -p1 --dry-run` sobre el árbol con `01,11,12,13,15,16,17,111..119` aplicados: *checking file … / patching
file …*, sin fuzz ni rechazos. Dos ficheros, 82 líneas añadidas y 5 sustituidas:

`qemu/hw/arm/sony_a6000.c`
* `#define A6K_TRAMPA_PRIO INT32_MIN` y la trampa se mapea con **esa** prioridad: queda por debajo de **todo**
  (modelos −500, `io-*` −1000) ⇒ solo ve direcciones que no decodifica ninguna región. Comentario con la
  medición que lo justifica.
* `a6k_regfile_ex(..., bool vigila)` y `a6k_regfile_vigila` (lo arma `a6k_estrictez_init`): las cuatro ventanas
  `io-f0/io-f8/io-fa/io-38` pasan a **vigilar** sus accesos.

`qemu/hw/misc/cxd90014_regfile.c`
* propiedad nueva `vigila` (por omisión falsa ⇒ sin `estricto=` el modelo es idéntico, binario a binario en
  comportamiento) y `rf_vigila()`: anota `ev=mmio_sin_mapear pa=… pc=… n=… total=… aborto=0 reg=<ventana>`
  con el mismo tope que la trampa (8 por `(pa,pc)` y luego 1 de cada 4096) ⇒ lo cuenta `tools/traza.py` sin
  tocarlo.
* **nunca** devuelve `MEMTX_DECODE_ERROR` en estas ventanas: en la cámara están decodificadas; abortar ahí
  sería *menos* fiel.

Sin cambios en `scripts/emu/completa.py`, `montar.sh` ni `tools/traza.py` (el parche entra por el bucle
`scripts/emu/maquina/*.patch` que ya existe).

---

## 4. Comparación de accesos antes/después (MEDIDO)

Sesión idéntica en los tres casos: NAND `arnes/bt420/e.nand` (paquete 4.20 `a2da0f0f…`) copiada con
`cp --reflink=always`, `-M sony-a6000,…,trazas=…,estricto=…`, **45 s** de reloj de pared, matado por PID.

```
E=$HOME/.cache/a6000-emu/ag26/a6000-qemu
$E/qemu/build/qemu-system-arm \
  -M sony-a6000,submicro=on,submicro-frames=$E/data/submicro_frames.bin,nand=$OUT/sesion.nand,\
loader=$E/provision/loader.cpio,preload=$E/data/handoff_80021000.bin@0x80021000,\
trazas=$OUT/maquina.trazas,estricto=XXXX \
  -m 1G -kernel $E/firmware/unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked_unpacked/vmlinux.bin \
  -display none -monitor unix:$OUT/mon.sock,server,nowait -qmp unix:$OUT/qmp.sock,server,nowait
# 45 s, después kill -TERM por PID (nunca pkill): trazas en $OUT/maquina.trazas
```

| | antes (`estricto=trampa`, parche 119 tal cual) | después (`estricto=trampa`, con 126) | después (`estricto=aborto`, con 126) |
|---|---|---|---|
| pares `(pa,pc)` distintos | 32 | **64** | **64** |
| accesos anotados | **129 658 917** | **105** | **105** |
| de ellos, `0xF2A01xxx` | **129 658 887** | **0** | **0** |
| `0xF2A01004` @ `pc=0x43b4a690` | 129 658 880 | — | — |
| bloques 4 KiB tocados | 8 | 12 | 12 |
| abortos (`aborto=1`) | 0 | 0 | **0** |
| `off_datos` del modelo (el invitado escribió datos de apagado) | **no llega** | sí (`factor 0, next 0x1f`) | sí (ídem) |

Inventario «después» (12 bloques, 105 accesos, todos por las ventanas vigiladas): `0xF2A00000` (18, `av-cam`,
`CLKRST0+SET`), `0xF2A10004` (2, `av-cam`), `0xF2A30000` (11, kernel: baud UART + `CLKRST4(0xA)`),
`0xF2800000` (8, kernel `bam_powersave`), `0xF2804000/5000/6000` (6, `av-cam`), `0xF3400000` (24, `av-cam`),
`0xF2912000` (4, userland), `0xFC020000/0xFC021000/0xFC029000` (32, `av-cam`).

**Lectura**: con la trampa a −1 el invitado ni siquiera llegaba a escribir los datos de apagado; con 126 hace
lo mismo que sin diagnóstico (`estricto=no`) y el bucle del lock desaparece **sin haber tocado el modelo del
generador de reloj**. Y el aborto, aplicado ya solo a lo no decodificado, es **inerte** en una reanudación
completa (0 accesos fuera de las ventanas).

---

## 5. Decisión sobre `estricto=aborto` (medida)

| Zona | En la cámara | Decisión | Evidencia |
|---|---|---|---|
| `0xF2A01000` y los otros 8 generadores | decodificado (registro con bit de lock) | **devolver registro**; nunca abortar | VERIFICADO EN BYTES el protocolo de `av-cam` + MEDIDO que devolver 0 cuelga el firmware |
| ventanas `io-f0/io-f8/io-fa/io-38` (APB0/APB1/APB3, `0xFC…`, `0x38…`) | decodificado (registro latcheado) | **latch + vigilancia**; nunca abortar | MEDIDO: son los 105 accesos del arranque; el invitado progresa |
| fuera de toda región | **data abort externo** del CXD90014 | `estricto=aborto` ⇒ `MEMTX_DECODE_ERROR` ⇒ aborto del ARM | INFERENCIA (mapa de periféricos + `ignore_memory_transaction_failures = false`); MEDIDO que hoy no ocurre ninguno en 45 s |

Conclusión operativa: **`estricto=aborto` puede dejarse armado** (no cambia nada de lo que el invitado ve en
un arranque real, porque todo lo que toca está decodificado) y sigue siendo el modo fiel para lo que la cámara
tampoco decodifica. Lo que **no** se puede es abortar «en general»: con la trampa a −1 habría abortado en
`0xF2A01004`, donde la cámara responde 1.

---

## 6. Tests

`tests/test_emu_wbi_26_bloque_f2a.py` — **7 passed** (`.venv/bin/python -m pytest … -q`), sin arrancar QEMU:

1. `test_mapa_de_perifericos_oss` (2 casos): el header de Sony da `CLKCRG0(0) = 0xF2A00000 + 0x1000*(0+1)` y
   `udif/clock.c` llama a ese VA `CRG11_00`.
2. `test_av_cam_usa_el_bloque`: literales del pool (`+0x010/+0x000/+0x160/+0x004/+0x030`) y bytes del
   protocolo (`0f480321`, `tst.w r0,#1`, `beq` hacia atrás) y del `readl` (`00687047`).
3. `test_la_maquina_ya_modelaba_el_bloque`: `clkgen` cubre `0xF2A01000` a −500, `io-f0` a −1000 y `+0x004`
   devuelve bit0.
4. `test_parche_baja_la_trampa_por_debajo_de_todo`: `INT32_MIN`, uso en el mapeo y que **no** queda ningún
   `&s->trampa, -1)` añadido.
5. `test_parche_vigila_las_ventanas_de_registro_basura`: propiedad `vigila`, cableado de `a6k_regfile()`, línea
   `ev=mmio_sin_mapear` compatible con `tools/traza.py` y ausencia de `MEMTX_DECODE_ERROR` en la sección del
   regfile.
6. `test_medicion_antes_despues`: si están las trazas de la sesión (§4), el bucle de >1 M lecturas existe
   «antes» y es **0** «después»; si no están, se salta (no se versionan).

`ruff` y `mypy`: sin avisos en el fichero nuevo. `tests/test_emu_wbi_19_estrictez.py` sigue en verde
(10 passed) tras el parche, y el modelo recompila sin avisos con `-Wall` (`ninja qemu-system-arm`, 2 ficheros).

---

## 7. Abierto, con criterio de cierre

| Id | Qué | Cómo se cierra |
|---|---|---|
| `EMU-26-A` | El `pc` de userland `0x3f3a64d4..0x3f3a64ec` escribe `0xF2912d24/28/34/38` (GPIO/OCTRL) y **no** es `im.elf` ni `av-cam`: proceso sin identificar | volcar los `maps` del resto de tareas del WBI (o `-d unassigned`+traza con `vigila`) y casar el `pc` con el `.so`; criterio: bloque + módulo + offset, y si es un *poll*, modelo |
| `EMU-26-B` | Los 105 accesos «de registro» del arranque (12 bloques, §4) se sirven con el latch genérico; si alguno fuera un *poll* de un bit derivado (SET→DATA, PLL ajeno), el latch no lo resolvería | dejar `estricto=trampa` armado: un `n` grande en `reg=io-*` delata el bucle; criterio: ningún `(pa,pc)` con `n` > 1000 en una reanudación de 120 s |

Riesgos:
* `126` modifica dos líneas que **introduce** `119` (`&s->trampa, -1);` y el comentario de `a6k_trampa_pc()`):
  si `119` se reescribe, hay que re-anclar la prioridad. Verificado con la copia de `119` del árbol al cerrar
  el tema (la línea `&s->trampa, -1);` sigue en su sitio).
* **`119-estrictez.patch` no aplica sobre «28455f9 + 01»** (fallan el hunk 1 de `sony_a6000.c` y el 2 de
  `cxd4115_timer.c`; los otros 13 entran con desplazamientos de −3 a −604 líneas): necesita el juego completo
  de parches de máquina. Lo aviso porque afecta al orden de integración del orquestador, no a este tema.
* `vigila` solo se arma con `estricto=trampa|aborto`; **no** he cambiado el defecto (`estricto=no`).
* El valor 1 del bit de lock **no** se ha podido leer en la cámara (no se lee MMIO desde el PC): es
  INFERENCIA forzada por el código de `av-cam` (espera infinita → la cámara arranca ⇒ devuelve 1) y corroborada
  al reproducir el cuelgue cuando el emulador devuelve 0.
