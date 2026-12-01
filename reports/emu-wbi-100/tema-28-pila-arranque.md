# Tema 28 — Que la pila completa arranque y reanude

EMU-WBI-100 · tema `t28-pila-arranque` · árbol de trabajo `$HOME/.cache/a6000-emu/ag28` · sin cámara,
sin flasheo. Sin commits (los integra el orquestador). Ficheros propios: este informe y
`tests/test_emu_wbi_28_pila_arranque.py`; único cambio fuera de ellos: **una línea** de
`scripts/emu/maquina/16-backup-modelo.patch` (§5). No hay parche `128-*`.

Etiquetas: **MEDIDO** (ejecutado en el emulador, con ruta), **VERIFICADO EN BYTES**
(offset/fichero/hash), **INFERENCIA** (deducido del código, se dice de dónde), **HIPÓTESIS**.

---

## 0. Resumen

La pila completa de `scripts/emu/maquina/orden.txt` (19 pasos: `01` + `12 17 15 116 121 122 119 126 118
117 13 11 111 113 114 127 115 16`) **aplica entera con `--fuzz=0`, compila y enlaza** (MEDIDO, §2), y la
rotura del arranque tiene **una sola causa**: el hunk nuevo de `16-backup-modelo.patch` en
`provision/a6kcopy.c` lee la cookie del Backup con `ld32(h + 4)` **después** de `punmap(b, ml)`. `ld32` lee
una **dirección virtual** (no `/dev/mem`), así que el `a6kcopy` del stage 1 toca una página ya desmapeada y
muere: el invitado imprime el volcado del kernel (`[register dump]`, `pc 0x00023838`) con **section
translation fault** y el arranque se queda en `stage 1 (loader)` — exactamente el síntoma que dejó medido el
tema 23 (§2, §3). El arreglo mínimo es cambiar esa lectura a **dominio físico** (`rd32(pa + 4)`, §5): la
comprobación sigue siendo la misma (la cookie vale `0xaaaaaaaa` en las tres capturas reales de Backup,
§4.2), solo se hace donde la dirección significa algo.

Los solapes 11/12/13 que pedía el encargo **no son un defecto de la pila tal como está** (§6): el marco de
40 B del sub-micro lo escribe un único dueño (`12`) y `13` solo sustituye tres bytes de la *copia* del slot A
(`out[0x3a..0x3b]`, `out[0x3e]`), y el hunk de estado de `13` aplica limpio porque `orden.txt` pone
`12 → 17 → 15 → 116 → 121 → 122 → 119 → 126 → 118 → 117 → 13 → 11`. Lo que rompía el hunk era el orden
`11 → 12 → 13` con el que se probó el tema 23; no hace falta tocar esos tres parches.

Queda abierto (y medido, §7): con la pila completa el arranque y la reanudación terminan bien, pero el
anillo de boottime **se reinicializa** en la etapa 2 (`fin = 0x12a`, 3 entradas) y por eso no se ven las
líneas `EV OFF`; con `01 + 121` solo, el tema 21 sí lo conservaba (`fin = 0x1FFF8`). No bloquea el arranque
pero bloquea el objetivo del programa (`act_cmp: 155` / `add_off_factor`), y es el siguiente pendiente.

---

## 1. Cómo se reproduce (receta corta)

```bash
export A6000_COMPLETO=$HOME/.cache/a6000-emu/ag28
cp -a --reflink=always ~/.cache/a6000-emu/completo $A6000_COMPLETO        # instantáneo COW
PATH=/tmp/t28/bin:$PATH bash scripts/emu/montar.sh                        # /tmp/t28/bin/ninja = ninja -j2
# la NAND de referencia con la WBI 4.20 sellada en el PC (caso CAM-418):
.venv/bin/python scripts/emu/completa.py registro \
  $A6000_COMPLETO/arnes/bt420/e.nand /tmp/t28/reg --segundos 150
```

La receta larga (por qué el `ninja -j2` va por un envoltorio y por qué hay que rehacer el `a6kcopy` antes de
medir) está en §8, con el diff que propongo para `montar.sh`.

---

## 2. La rotura, reproducida y localizada

| # | árbol | arranque | evidencia |
|---|---|---|---|
| M1 | pila completa, tal como la deja `montar.sh` si **el enlace falla** | **ROTO**: se queda en `stage 1 (loader)` | `ag28/t28/m1b-pila-ttyAM1/qemu.log` |
| M2 | pila completa, con el `a6kcopy` reconstruido del árbol | **ROTO**: falta de traducción en `a6kcopy` | `ag28/t28/m2-pila-ok/qemu.log` |
| M3 | pila **sin** `16-backup-modelo` | **OK**: `LD3: Load Image WBI1` + reanudación completa | `ag28/t28/m3-sin16/{qemu.log,klog.txt,bt.txt}` |
| M4/M5 | pila completa con el arreglo de §5 | (intentos **muertos por OOM del anfitrión**, `rc=-9`) | `ag28/t28/m4-pila-fix`, `m5-pila-fix-b` |
| M6 | pila completa con el arreglo de §5 | **OK**: `LD3: Load Image WBI1` + reanudación completa, sin watchdog | `ag28/t28/m6-pila-fix-c/{qemu.log,klog.txt,bt.txt}` |

### 2.1 M1 — «a6kcopy: usage: see source» (defecto de montaje, no de la pila)

**MEDIDO** (`t28/m1b-pila-ttyAM1/qemu.log`, consola de la etapa 1 con `A6K_DEBUG_CONSOLE=1`):

```
a6k-loader: nand.ko base 0x3f01f000 + g_dev offset 0x1bf38
a6kcopy: muminmem va 0x40ac0000 size 0x000130b4
a6kcopy: MUMIN hand-off written, rebased 0x00000009 pointers
a6kcopy: Backup 0x000d02a7 bytes at 0x82ec0000
usage: see source
a6k-loader: FAILED: Backup formato
```

Causa: `montar.sh` compila QEMU **antes** de `provision/build-a6kcopy.sh` (líneas 46–51). Si el enlace falla
(era el caso: `hw/arm/a6k_traza.h` no estaba en el árbol de `completo` que el `build.ninja` copiado apuntaba,
§8), el `a6kcopy` del árbol sigue siendo el viejo (sin `-bkchk`) mientras `loader.sh` ya trae la llamada; y
`run.sh` reconstruye `loader.cpio` porque ve `loader.sh` más nuevo. El resultado es el peor de los dos mundos:
**cpio nuevo con binario viejo**. Es un riesgo del arnés, no de la pila (§8 propone el diff).

### 2.2 M2 — la falta de traducción, en una instrucción concreta

**MEDIDO** (`t28/m2-pila-ok/qemu.log`), con `a6kcopy` ya reconstruido del árbol de la pila:

```
a6kcopy: Backup 0x000d02a7 bytes at 0x82ec0000
[register dump]
r0: 0xffffffff  r1: 0xaaaaaaaa  ...  r6: 0x0406e000 ...  pc: 0x00023838
  ... 0x3ead9e20: 0x82ec0000 0x0000006b 0x00000000 0x000105ed ...
program: a6kcopy(a6kcopy) (pid: 92, cpu:3, tid: -1, stackpage: 0x4099c420)
```

y el invariante que se ve en la pila (`0x82ec0000` = PA de la Backup, `0x0000430f`/`0x00019ce0`/`0x000b65c7`
= `np`/`doff`/`dsz` de la cabecera). **VERIFICADO EN BYTES** con el propio binario:

```
$ llvm-objdump -d --start-address=0x23828 --stop-address=0x23840 provision/a6kcopy
   2382c: e30a1aaa   movw r1, #0xaaaa
   23834: e34a1aaa   movt r1, #0xaaaa
   23838: e5960004   ldr  r0, [r6, #4]      ← la lectura que falla (h = r6)
   2383c: e1500001   cmp  r0, r1
```

Es la línea que añade `16-backup-modelo.patch`:

```c
if (ld32(h + 4) != 0xaaaaaaaau) die("bk: bad Backup cookie");   /* backup.ko: backupfile_init */
```

y está **dos líneas después** de `punmap(b, ml)` en `bk_map` (a6kcopy.c:236–245 del árbol parcheado): `h`
apunta a un mapa de `/dev/mem` que ya se deshizo. `ld32` no lee `/dev/mem`, lee memoria:

```c
/* provision/a6kcopy.c:215 */
static u32 ld32(const unsigned char *p) { return p[0] | p[1] << 8 | p[2] << 16 | (u32)p[3] << 24; }
```

Así que se le pasa una **VA** (`h + 4`) donde solo tiene sentido una **PA**, y encima desmapeada: doble error
en una línea. El tema 23 midió el mismo fallo con otra VA de `mmap` (`0x040e7004` en vez de `0x0406e004`);
la instrucción y la causa son las mismas.

---

## 3. Bisección

**MEDIDO**, misma NAND (`arnes/bt420/e.nand`, WBI 4.20 sellada en el PC) y mismo runner
(`/tmp/t28/medir28.py`, 140–150 s, monitor HMP + `pmemsave` de los dos anillos):

| árbol | `LD3: Load Image` | reanudación (`liro resume complete`) | veredicto |
|---|---|---|---|
| **base** (`01` solo) — tema 23, §6 | sí | sí | arranca |
| **pila completa** (`16` como estaba) | **no** | no | **rompe**: `a6kcopy` muere (§2.2) |
| **pila sin `16`** | **sí** (`WBI1 MODE#11 (RMEM lost): 1007 sections, 0xa5e3000 bytes, resume vector 0x800523bc`) | **sí** (`UDIF: resume end: UPM`, `[LIRO]: liro resume complete`, `PM: resume of devices complete after 1.813 msecs`, `Restarting tasks ... done.`, 290 líneas de klog) | arranca |

Con eso la rotura queda **atribuida a un solo parche**, `16-backup-modelo`, y no a una combinación: el
`15-upm-boot-factor` que el encargo ponía en el mismo saco es un no-op por omisión (solo arma su sondeo con
`A6K_BOOTTIME_LOG=1`, nunca exportado por `completa.py` ni por `run.sh`).

**Sobre 11/12/13** (el otro eje que pedía el encargo): no hace falta bisecarlos en QEMU porque el defecto que
veía el tema 23 era de **aplicación del parche**, no de comportamiento, y se resuelve con el orden (§6.1);
lo que sí es comprobable sin QEMU (dueño único de cada escritura) queda como test (§9).

Matriz completa, con lo que falta por medir marcado:

| configuración | compila | arranca | reanuda | fuente |
|---|---|---|---|---|
| `01` | sí | sí | sí | tema 23 |
| `01 + 121` | sí | sí | sí, anillo con `fin = 0x1FFF8` y 817 cadenas | tema 21 |
| pila **con `16` original** | sí | **no** | no | §2.2 (M2) |
| pila **sin `16`** | sí | **sí** | **sí** | §3 (M3) |
| pila **con `16` corregido** | sí | **sí** | **sí** (290 líneas de klog) | §7 (M6) |

---

## 4. Causa raíz

### 4.1 La lectura fuera de su dominio (VERIFICADO EN BYTES + MEDIDO)

`bk_map` mapea la cabecera, copia sus palabras a locales y **desmapea**:

```c
unsigned char *h = pmap(pa, 0x100, &ml, &b);
u32 w0 = ld32(h), ns = ld32(h + 0x10), np = ld32(h + 0x14);
u32 doff = ld32(h + 0x18), dsz = ld32(h + 0x1c), ck = ld32(h + 0x20);
unsigned char m0 = h[0xc], m1 = h[0xd], rev = h[0xe], m3 = h[0xf];
punmap(b, ml);                                     // ← h queda colgando
...
if (ld32(h + 4) != 0xaaaaaaaau) die(...);           // ← 16-backup-modelo (roto)
```

Las lecturas que ya existían van **antes** del `punmap` y usan `ld32`, que es correcto ahí (memoria viva).
El añadido rompe las dos reglas a la vez: dominio (VA en una función de PA) y vida del mapa.

### 4.2 La comprobación en sí es legítima (VERIFICADO EN BYTES)

Las tres capturas de Backup de la cámara tienen la cookie en `+0x4`:

```
$ xxd -l 48 analysis/camera-dumps/20261020-first/backup_mem.bin
00000000: 0000 ec82 aaaa aaaa 0100 0000 424b 3400   ....BK4.
$ xxd -l 48 analysis/camera-dumps/20261020-174955/backup_flash.bin
00000000: 0000 ec82 aaaa aaaa 0100 0000 424b 3400
$ xxd -l 48 analysis/camera-dumps/updater-20261020-175427/backup.bin
00000000: 0000 ec82 aaaa aaaa 0100 0000 424b 3400
```

(palabra 0 = PA de la copia `0x82EC0000`, `0xaaaaaaaa`, `1`, y el magic `BK`/`rev '4'` en `+0xc..+0xf`).
Por tanto **no se quita la comprobación**: se hace bien.

---

## 5. El arreglo (mínimo cambio, un solo parche)

`scripts/emu/maquina/16-backup-modelo.patch`, una línea del hunk `@@ -235,14 +241,18 @@`:

```diff
-+    if (ld32(h + 4) != 0xaaaaaaaau) die("bk: bad Backup cookie");   /* backup.ko: backupfile_init */
++    if (rd32(pa + 4) != 0xaaaaaaaau) die("bk: bad Backup cookie");   /* backup.ko: backupfile_init */
```

`rd32(pa)` es el ayudante que ya existe para leer una palabra **física** (`pmap` + lectura + `punmap`,
a6kcopy.c:102): mapea, lee y desmapea por su cuenta, así que ni depende de `h` ni deja mapas colgando. Coste
real: un `mmap`/`munmap` de 4 KiB más por lectura de Backup, en un binario que corre una vez por arranque.
No cambia la comprobación, no cambia el valor esperado y **no es más permisivo que la cámara**: `backup.ko`
valida esa misma palabra (`backupfile_init`, citado en el parche).

Con el arreglo, `16` aplica con `--fuzz=0` y `git apply --check` como los demás (MEDIDO: `variant.sh` aplica
los 19 pasos sin un solo `.rej`) y `a6kcopy` vuelve a `-bkchk` sin tocar el mapa de la cabecera:

```
$ strings provision/a6kcopy | grep -c 'bkchk\|backup BK'   →  2
```

No se toca `orden.txt` (el orden actual ya es el correcto, §6.1) ni ningún otro parche.

---

## 6. Los solapes semánticos 11/12/13: no hay duplicado (dos comprobaciones distintas)

### 6.1 El hunk de estado de `13` aplica con el orden de `orden.txt` (MEDIDO)

El tema 23 aplicó a mano `11 → 12 → 13` y por eso su hunk de `struct` no encajaba. Con el orden de la pila
—`12 → 17 → 15 → 116 → 121 → 122 → 119 → 126 → 118 → 117 → 13 → 11`— `13` ancla en los campos que insertan
`12` (`pack_npfw50`) y `17`, y `11` ancla detrás de los de `13`. Los 19 pasos aplican con `--fuzz=0` y **0
ficheros `.rej`** en un árbol recién restaurado a la base (`variant.sh`, §2). Es el mismo criterio que fijó
el tema 25 en `orden.txt`; no hay que cambiar ni el orden ni los tres parches.

### 6.2 Un solo dueño por escritura (MEDIDO en el código acumulado)

| bytes del slot A (`submicro_frames`) | dueño | cómo |
|---|---|---|
| `+0x38..+0x5f`, los 40 B del marco del pack NP-FW50 | **`12-bateria-ib`** | `a6k_pack_npfw50_blk[40]` + `a6k_submicro_pack_npfw50(s->submicro_frames)` una sola vez, en `a6k_init` (`sony_a6000.c:3961`), con `pack-npfw50=on` por omisión y `=off` para bisecar |
| `+0x3a`, `+0x3b`, `+0x3e` (códigos térmicos) | **`13-termicos`** | escribe sobre la **copia** `out` que `a6k_submicro_slot_a` hace de la plantilla (`out[0x3a]…`), y solo si `thermal-codes` las fija (`-1` = replay, por omisión) |
| nada del marco | **`11-submicro-vivo`** | su payload no menciona `submicro_frames` ni `a6k_pack_npfw50`: es el acuse diferido (RTC y slot B, `rtc_ack_arm`/`a6k_ack_next`) |

Es decir: `12` es dueño de la plantilla, `13` de tres bytes de la copia por transferencia, y `11` de otra
cosa. La comprobación automatizada de esa tabla está en el test (§9), de modo que si alguien añade un
escritor al marco, el test falla.

---

## 7. Arranque con la pila completa y el arreglo (M6, MEDIDO)

Receta de §1 con el `16` corregido, NAND `arnes/bt420/e.nand`, 140 s, ventana de 4 019 MB disponibles.
Evidencia en `ag28/t28/m6-pila-fix-c/`.

**Log del modelo** (`qemu.log`, 13 líneas, el camino completo):

```
sony-a6000: stage 1 (loader)
sony-a6000: LD3: Load Image WBI1 MODE#11 (RMEM lost): 1007 sections, 0xa5e3000 bytes, resume vector 0x800523bc
sony-a6000: L: check POWER[KEY_E#0 KEY_L#201 RMEM#0 HIC#0 R_REQ#0 H/C#0]
...
sony-a6000: sub-micro off data: factor 0, next 0x1f (off), cold, wake 00 00 00
```

— sin `a6k-loader: FAILED`, sin `usage: see source`, sin `[register dump]`, sin `section translation fault`
y **sin reset de watchdog** (comparar con los intentos M4/M5, que sí lo tuvieron por el estrangulamiento del
anfitrión).

**klog del invitado** (290 líneas, las mismas que en M3):

```
[    3.408705] UDIF: resume end: UPM
[    3.527187] [LIRO]: liro resume complete
[    3.534812] Restarting tasks ... done.
```

**Conclusión**: con `16` corregido la pila completa **compila, arranca en frío, carga la WBI y reanuda**
igual que sin él; el arreglo no cambia nada más. Los dos hooks nuevos de `16` en el loader hacen su trabajo
(`a6kcopy -bkchk` informa la cabecera sin morir).

**Lo que sigue igual (y no es de `16`)**: el anillo de boottime queda reinicializado en la etapa 2 —
cabecera `WCUN start=0x18 wpos=0xa8 fin=0x12a text=0x40 count=0x129`, 3 ranuras, **0 líneas `EV OFF`** — y
`bt.txt` tiene 306 cadenas, todas de la etapa 1. Idéntico en M3 (sin `16`) y en M6 (con `16`), así que no lo
causa este tema: es el punto 1 de §10.

---

## 8. `montar.sh`: el diff que evita el árbol a medias (es del tema 25)

Motivo (MEDIDO, §2.1): `montar.sh` compila QEMU **antes** de rehacer `a6kcopy` y de tirar `loader.cpio`. Si
el enlace falla (o si se interrumpe), el árbol se queda con `loader.sh` nuevo y `a6kcopy` viejo, y `run.sh`
fabrica un cpio incoherente que falla en el stage 1 con `usage: see source`. Mover esos tres pasos antes del
`ninja` lo hace imposible:

```diff
--- a/scripts/emu/montar.sh
+++ b/scripts/emu/montar.sh
@@ -44,14 +44,16 @@
 mkdir -p "$E/firmware" "$E/qemu/build" "$E/state"   # provision.sh escribe su log en state/
 ln -sfn "$FW" "$E/firmware/unpacked"
+# a6kcopy y los cpio ANTES de compilar: si el enlace falla, el árbol se queda con el a6kcopy
+# de la pila (16-backup-modelo, con -bkchk) y no con el viejo, que no lo conoce (tema 28 §2.1)
+"$E/provision/build-a6kcopy.sh"
+rm -f "$E/provision/loader.cpio" "$E/provision/vuelca.cpio"
 if [ ! -x "$E/qemu/build/qemu-system-arm" ] || [ $cambio = 1 ]; then
   echo "montar: compilando QEMU (arm-softmmu)"
   (cd "$E/qemu/build" && { [ -f build.ninja ] || ../configure --target-list=arm-softmmu --enable-slirp \
      --disable-docs --disable-werror > "$MAQ/configure.log"; } && ninja qemu-system-arm > "$MAQ/build.log")
 fi
-"$E/provision/build-a6kcopy.sh"
-rm -f "$E/provision/loader.cpio"
 python3 -I "$E/provision/mkinitramfs.py" "$E/provision/vuelca.cpio" vuelca.sh > /dev/null
```

Nota de recursos (para quien repita esto): **el `build.ninja` de un árbol copiado con `--reflink` apunta al
árbol de origen** (`-iquote /…/completo/a6000-qemu/qemu`, `-isystem …/linux-headers`). Compilar ahí mezcla
los dos árboles y falla con `fatal error: hw/arm/a6k_traza.h: No such file or directory` (MEDIDO), que no
es un defecto de la pila. Hay que **configurar de cero** en el árbol propio
(`rm -rf qemu/build && mkdir qemu/build && ../configure --target-list=arm-softmmu --enable-slirp
--disable-docs --disable-werror`): 2092 pasos, ~5 min con `-j2` a `nice -n 10` en este anfitrión. Después,
cada cambio de pila son 11 objetos + enlace ≈ **9 s**.

---

## 9. Tests

`tests/test_emu_wbi_28_pila_arranque.py` (13 pasan + 1 se salta):

```
$ .venv/bin/python -m pytest tests/test_emu_wbi_28_pila_arranque.py -q
.............s                                                            [100%]
13 passed, 1 skipped in 0.07s
$ .venv/bin/ruff check tests/test_emu_wbi_28_pila_arranque.py     → All checks passed!
$ .venv/bin/python -m mypy  tests/test_emu_wbi_28_pila_arranque.py → Success
```

1. **orden de la pila**: `orden.txt` nombra cada `*.patch` exactamente una vez, `01` primero y `16` al
   final (toca `provision/`, no `qemu/`); sin `112` (no es parche del árbol de QEMU, tema 25 §3.1).
2. **dependencias de contexto** que atan el orden: `12<13<11`, `121<122`, `119<126`, `114<127`.
3. **dueño único del marco**: solo `12` define `a6k_pack_npfw50_blk[40]` y llama a `a6k_pack_npfw50`;
   `13` solo escribe `out[0x3a]`, `out[0x3b]`, `out[0x3e]`; `11` no menciona el marco ni los térmicos.
4. **regresión del defecto**: `16` lee la cookie con `rd32(pa + 4)`, no con `ld32(h + 4)`, y ninguna línea
   posterior al `punmap` de `bk_map` vuelve a usar `h`.
5. **la cookie documentada**: `+0x4 == 0xaaaaaaaa` y magic `BK` en las tres capturas de Backup de la cámara
   (se salta si falta la captura).
6. **arranque real (opt-in, necesita QEMU)**: `A6000_T28_QEMU=1`, `A6000_T28_NAND=<NAND con la 4.20>` y
   `A6000_COMPLETO` apuntando a un árbol montado. Arranca `run.sh` 150 s, vuelca `bt`/`klog` con
   `diff_boottime.volcar` y exige `LD3: Load Image WBI1` en el log del modelo, `liro resume complete` y
   `Restarting tasks` en el klog, y ausencia de `section translation fault` / `[register dump]` y
   `a6k-loader: FAILED`. Mata QEMU por PID.

---

## 10. Lo que queda abierto (con criterio de cierre)

1. **El anillo de boottime se reinicializa en la etapa 2 con la pila completa** (MEDIDO, M3: `fin = 0x12a`,
   `wpos = 0xa8`, 3 entradas legibles; las 303 cadenas de `bt.txt` son de la etapa 1). Con `01 + 121` solo,
   el tema 21 midió `fin = 0x1FFF8` y 817 cadenas. No impide arrancar ni reanudar, pero deja sin ver
   `EV OFF: act_cmp: 155` y el `add_off_factor`, que es el objetivo del programa. **Criterio de cierre**:
   bisecar con esta misma receta (el candidato más barato es `17-loader3-fiel`, que toca el mismo camino de
   `Load Image`) hasta que `bt.txt` tenga las líneas `EV OFF` de la reanudación, como en el tema 21.
   **HIPÓTESIS**: la etapa 2 recalcula el tamaño del anillo y lo hace desde una `cmdline` distinta de la de
   la etapa 1; se probaría arrancando con `A6K_DEBUG_CONSOLE=1` y leyendo qué `boottime=` ve cada kernel.
2. **Sellado (escalera BIS) con la pila completa**: no medido en esta sesión (15–20 min de QEMU con el
   anfitrión por debajo de 2 500 MB disponibles y dos OOM en el camino, §7). **Criterio de cierre**:
   `.venv/bin/python scripts/emu/completa.py escalera build/wbi_propio/candidato-bis-415/package-4.15
   $A6000_COMPLETO/arnes/t28-sellado --minutos 20` → `escalera.json` con `"sellada": true` y `nflasha5.bin`
   volcado.
3. **`sub-micro` y térmicos**: el marco del pack lo pone `12` y los códigos térmicos los fija `13` por
   propiedad; ninguno de los dos dispara el `0x13` (informe del tema 23 §7). Fuera del alcance de este tema.

---

## 11. Límites

- Los dos primeros intentos de medir la pila completa con el arreglo (M4, M5) murieron por OOM del
  anfitrión (`rc = -9`; `journalctl -k`: `Out of memory: Killed process … qemu-system-arm`), con reset del
  watchdog del invitado a 7,6 s y 28,3 s como síntoma del mismo estrangulamiento (sin `icount`,
  `QEMU_CLOCK_VIRTUAL` sigue al reloj del anfitrión, así que una parada de >500 ms del anfitrión dispara el
  WDT del huésped). No eran defectos de la pila: el árbol era idéntico al de M6. Por eso cada arranque se
  lanzó solo con ≥ 3 500 MB disponibles y el que cuenta es **M6**.
- No he bisecado 11/12/13 en QEMU (§3 explica por qué no hace falta) ni el anillo del punto 1 de §10.
- Todo lo medido es sobre la NAND `arnes/bt420/e.nand` (WBI 4.20 sellada en el PC). La 4.11 genuina de la
  cámara no se ha vuelto a arrancar con esta pila.

## 12. Enlaces

- Pila y orden: [`orden.txt`](../../scripts/emu/maquina/orden.txt) ·
  [`montar.sh`](../../scripts/emu/montar.sh) · [`16-backup-modelo.patch`](../../scripts/emu/maquina/16-backup-modelo.patch)
- Informes del caso: [`tema-23-gbf-estado.md`](tema-23-gbf-estado.md) (§6.5, la rotura original),
  [`tema-25-integracion.md`](tema-25-integracion.md) (§2, el orden y los contextos),
  [`tema-21-anillo-boottime.md`](tema-21-anillo-boottime.md) (§5, el anillo que sí se conserva),
  [`tema-22-gic.md`](tema-22-gic.md) (parche 122 de la pila)
- Evidencia en disco (árbol de trabajo, no versionado):
  `~/.cache/a6000-emu/ag28/t28/{m1b-pila-ttyAM1,m2-pila-ok,m3-sin16,m4-pila-fix,m5-pila-fix-b,m6-pila-fix-c}`
