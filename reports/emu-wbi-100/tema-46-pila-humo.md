# Tema 46 — La pila completa vuelve a llegar a userland (y prueba de humo)

| | |
|---|---|
| Caso | EMU-WBI-100 · emulador G22 bajo QEMU · cierra el pendiente `T42-2` |
| Fecha | 01-12-2026 |
| Estado | **Cerrado**: causa raíz medida, arreglo mínimo verificado y prueba de humo opt-in en verde |
| Parches | `scripts/emu/maquina/146-a6kcopy-fresco.patch` (**nuevo**) · `142-termica-instante.patch` (fuera los dos hunks que borraban la sonda del 139) · una línea en `orden.txt` |
| Test | `tests/test_emu_wbi_46_pila_humo.py` — 5 comprobaciones sin QEMU + 1 de humo (`A6000_EMU_HUMO=1`); 6 en verde |
| Árbol | `$HOME/.cache/a6000-emu/ag46` (copia COW de `completo`, pila de `orden.txt`, `ninja -j2` a `nice -n 10`) |
| Cámara | **no se ha tocado** (ni SD, ni flasheo, ni SWD); todo sale de capturas ya versionadas y del árbol del emulador |

Etiquetas: **MEDIDO** (ejecutado aquí, con ruta), **VERIFICADO EN BYTES** (fichero/offset/tamaño),
**INFERENCIA** (deducido del código, se dice de dónde), **HIPÓTESIS**. Un QEMU a la vez, matado por PID.

---

## 0. Respuesta corta

1. **La pila no tenía la regresión.** **MEDIDO**: con `orden.txt` entero (`130 134 139 142`) sobre un
   árbol recién montado, la reanudación de la 4.20 llega a userland entera (`LD3: Load Image`,
   `liro resume complete`, `Restarting tasks`, `IM_RES_CMP -> ACT_ALL` y 35 líneas `EV`; §1).
2. **El síntoma del tema 42 se reproduce exacto y no lo causan los parches**: con el `a6kcopy` de antes
   de `16-backup-modelo` en `provision/` —lo que deja un montaje a medias—, `qemu.log` se queda en
   `stage 1 (loader)`, el klog acaba en `WBI partition[5]` y el anillo no tiene ni una `EV` (§2). Es
   independiente de la NAND **y del binario de QEMU**, que es justo lo que midió el tema 42 en cuatro
   NAND y dos binarios.
3. **Causa raíz**: `16-backup-modelo` añade `a6kcopy -bkchk` a `provision/loader.sh` y código nuevo a
   `provision/a6kcopy.c`, pero `montar.sh` compila QEMU **antes** de rehacer `a6kcopy` (tema 28 §8).
   Si el montaje falla —o el `build.ninja` copiado apunta al árbol de origen y no compila— el árbol
   queda con el `loader.sh` de la pila y el binario viejo; `run.sh` rehace el cpio y el stage 1 muere
   en el invitado, antes de pedir la WBI (§3).
4. **Arreglo mínimo (`146`)**: `provision/mkinitramfs.py` empaqueta `a6kcopy` desde su fuente cuando el
   `.c` es más nuevo (o falta el binario). Y como el parche toca `mkinitramfs.py`, `run.sh` ve ese
   fichero más nuevo que el `loader.cpio` y un árbol **ya envenenado se cura solo** en el siguiente
   arranque. **MEDIDO**: envenenado → 0/0/0/0/0; el mismo árbol + `146` → 1/1/1/1/35 (§2, §4).
5. **Segunda regresión, de funcionalidad:** `142` se generó sobre un árbol **sin** `139` y su diff traía
   dos hunks que **borraban** `a6k_trama_poke` y su llamada. Con el orden de `orden.txt` (139 antes que
   142) la pila se quedaba sin sonda de trama. Quitados esos dos hunks (la sonda térmica del 42 queda
   igual): **VERIFICADO EN BYTES** aplicando `orden.txt` entero sobre 28455f9 y contando
   `a6k_trama_poke` = 2 (§5).
6. **Prueba de humo** opt-in, una sola: `A6000_EMU_HUMO=1` → arranca la NAND de la 4.20 y exige los
   cinco hitos; en verde aquí (`6 passed in 90.46s`). Falla si falta cualquiera (§6).

---

## 1. La pila completa llega a userland (MEDIDO)

Árbol limpio de `ag46` montado con `scripts/emu/montar.sh` (pila de `orden.txt` entera, 24 pasos) y
`completa.py registro $A6000_COMPLETO/arnes/bt420/e.nand … --segundos 90` (NAND de la 4.20 sellada en
el PC, 537 935 872 B). Evidencia: `~/.cache/a6000-emu/ag46/t46/v0-pila-completa/`.

| criterio | valor |
|---|---|
| `qemu.log` | 13 líneas; `LD3: Load Image WBI1 MODE#11 (RMEM lost): 1007 sections, 0xa5e3000 bytes, resume vector 0x800523bc` |
| klog | 108 líneas; `[3.351498] [LIRO]: liro resume complete` (104), `[3.358113] Restarting tasks ... done.` (108) |
| boottime | `IM_RES_CMP -> ACT_ALL`, `EV OFF: act_cmp: 102/155/f8`, `ON_CMP -> APP_ON`; **35** líneas `EV ` |

La línea `power-on (DDR and IRAM cleared)` del tema 42 **no es un síntoma**: también está en este
arranque bueno (es el power-on desde la palanca, con `RMEM#0`, que es como la cámara reanuda una WBI
sellada). Lo que faltaba era lo de después.

## 2. El síntoma del tema 42, reproducido y bisecado (MEDIDO)

Mismo árbol, misma NAND, mismos 45–90 s. `v1` = `a6kcopy` de `completo` (16 084 B, `nov 29 18:14`,
sin `bkchk`) puesto en `provision/` y `loader.cpio` borrado: exactamente lo que deja un montaje que
falla entre el `ninja` y `build-a6kcopy.sh`.

| # | árbol | LD3 | liro | Restarting | ACT_ALL | `EV` | klog |
|---|---|---|---|---|---|---|---|
| v0 | pila completa, árbol bien montado | 1 | 1 | 1 | **1** | 35 | 108 líneas, acaba en `Restarting tasks … done.` |
| v1 | ídem con `a6kcopy` viejo (montaje a medias) | **0** | 0 | 0 | **0** | 0 | 175 líneas, acaba en `[0.865001] WBI partition[5]: id=2, start_secor=0, num_sectors=121344` |
| v2 | v1 + parche `146` | 1 | 1 | 1 | **1** | 35 | 108 líneas |
| v3 | pila sin `142` | 1 | 1 | 1 | 1 | 35 | 108 |
| v4 | pila sin `142 139` | 1 | 1 | 1 | 1 | 35 | 108 |
| v5 | pila sin `142 139 134` | 1 | 1 | 1 | **0** | 4 | 290 líneas |
| v6 | pila sin `142 139 134 130` (= la de antes del 42) | 1 | 1 | 1 | **0** | 4 | 290 |

`v1` clava el parte del tema 42 (§5 de su informe): «`qemu.log` en `stage 1 (loader)`», «klog en
`WBI partition[5]`», «anillo en `mumindrv`», con 4 NAND y 2 binarios. **INFERENCIA**: por eso les pasó
con cualquier NAND y cualquier QEMU; el fallo está en el initramfs del stage 1, no en la máquina.

`v5`/`v6` son la otra cara: **sin `134`** la reanudación llega (liro y `Restarting tasks`), pero el
anillo se queda con `fin = 0x12A` y sin `ACT_ALL` (3 ranuras, 4 `EV` del cargador) y el klog arrastra
las 290 líneas del arranque anterior en vez de las 108 de la cámara (`initialize logging buffer`).
Es decir: `134` no rompe nada; es lo que hace legible el boottime de la reanudación.

## 3. Causa raíz, paso a paso

1. **VERIFICADO EN BYTES**: `provision/a6kcopy` de `completo` = 16 084 B del 29-11 18:14, 0 apariciones
   de `bkchk`; el de la pila = 17 184 B, 2. `16-backup-modelo` cambia `a6kcopy.c` (cookie con `rd32`)
   y `loader.sh` (`a6kcopy -bkchk || fail "Backup formato"`).
2. **VERIFICADO EN BYTES** (`montar.sh`, líneas 47–56): `ninja qemu-system-arm` va **antes** de
   `provision/build-a6kcopy.sh` y de `rm -f provision/loader.cpio`. Un fallo del `ninja` (hoy, sin ir
   más lejos, un `meson setup failed` por un `ninja` de `PATH` que no contestaba `--version`) aborta
   `set -euo pipefail` y deja el árbol a medias.
3. `run.sh` (línea 64) rehace `loader.cpio` porque `loader.sh` es más nuevo, pero dentro mete el
   `a6kcopy` viejo. El stage 1 llama `-bkchk`, el binario contesta `usage: see source`, `fail` imprime
   `a6k-loader: FAILED: Backup formato` y se queda en `/bin/sh`: **el invitado no pide la WBI** y el
   modelo no imprime `LD3: Load Image`. **MEDIDO** en `v1` (§2).
4. El mismo estado se produce con el `build.ninja` heredado del árbol de origen (tema 28 §8:
   `fatal error: hw/arm/a6k_traza.h: No such file or directory`): no hace falta ningún fallo exótico.

## 4. El arreglo: `146-a6kcopy-fresco.patch`

Un solo punto, en `provision/mkinitramfs.py` (antes de empaquetar `bin/a6kcopy`):

```python
_src, _bin = HERE + '/a6kcopy.c', HERE + '/a6kcopy'
if os.path.exists(_src) and (not os.path.exists(_bin) or os.path.getmtime(_src) > os.path.getmtime(_bin)):
    subprocess.check_call(['sh', HERE + '/build-a6kcopy.sh'])
```

* **Qué garantiza**: el cpio nunca lleva un `a6kcopy` anterior a su fuente; y como el parche también
  hace que `mkinitramfs.py` sea más nuevo que el `loader.cpio` que ya exista, `run.sh` lo rehace y
  **cura un árbol envenenado** en el siguiente arranque (MEDIDO: `v1` → `v2`).
* **Qué no cambia**: ni la máquina, ni el invitado, ni el boottime, ni las sondas. Coste: un `clang`
  por initramfs (~1 s).
* Aplica en orden tras `139`/`142` y **antes** de `16` (el test del tema 28 exige que `16`, que toca
  `provision/`, sea el último).

## 5. `142` borraba la sonda de trama del `139` (y se ha dejado de borrar)

**VERIFICADO EN BYTES** en `142-termica-instante.patch` tal como estaba: sus hunks 1 y 2 eran
`@@ -1079,48 +1079,6 @@` y `@@ -1149,10 +1107,6 @@`, con las **48+4 líneas del `a6k_trama_poke` y su
llamada en `a6k_submicro_slot_a` en el lado `-`**; el diff se generó sobre un árbol sin `139`. Con
`orden.txt` (139 antes que 142) la pila se quedaba **sin `A6K_TRAMA_POKE`**: la sonda funcionaba en el
árbol del tema 39 y no en la pila (y el propio tema 42 la daba por disponible en su §6).

Arreglo: se quitan esos dos hunks (el resto del parche, la sonda térmica `A6K_TERMICA_INST`, queda
igual). **MEDIDO** aplicando `orden.txt` entero sobre 28455f9 en `t46/canon3`: `0 .rej`, `--fuzz=0`,
`a6k_trama_poke` = 2 (definición + llamada) y el resto del fichero idéntico al de antes
(`diff` contra `canon2` = sólo esas 52 líneas). `tests/test_emu_wbi_46_pila_humo.py::test_142_no_borra_la_sonda_de_trama`
lo vigila: ningún parche de la pila puede borrar `a6k_trama_poke`.

## 6. Prueba de humo (opt-in, una sola)

```bash
A6000_EMU_HUMO=1 A6000_COMPLETO=~/.cache/a6000-emu/ag46 \
  .venv/bin/python -m pytest tests/test_emu_wbi_46_pila_humo.py -q
# 6 passed in 90.46s
```

Arranca **una** NAND con la 4.20 (`$A6000_COMPLETO/arnes/bt420/e.nand` por omisión; `A6000_HUMO_NAND`
la cambia, `A6000_HUMO_SEGUNDOS` la espera, 90 s por omisión), vuelca boottime y klog con
`diff_boottime.volcar` y **falla** si falta cualquiera de los cinco hitos: `LD3: Load Image` en el log
del modelo; `liro resume complete` y `Restarting tasks` en el klog; `IM_RES_CMP -> ACT_ALL` y líneas
`EV` en el anillo. Mata QEMU por PID (monitor + `kill` de respaldo) y se salta si `A6000_EMU_HUMO` no
es `1`. Evidencia de la pasada: `~/.cache/a6000-emu/ag46/t46/humo-146/{qemu.log,klog.txt,bt.txt}`
(108 líneas de klog, 35 `EV`, `Restarting tasks` a 3,337 s). **MEDIDO que falla cuando falta algo**:
con `A6000_HUMO_SEGUNDOS=2` el volcado llega antes del *resume* y el test se pone rojo nombrando los
cinco hitos (`AssertionError: … falta LD3: Load Image, liro resume complete, Restarting tasks,
IM_RES_CMP -> ACT_ALL, líneas EV en el boottime`); con 15 s ya pasa (el *resume* termina a 3,34 s de
reloj de invitado), así que los 90 s por omisión son sólo margen. Pasado `montar.sh` otra vez
(idempotente, con `146` ya en `orden.txt`), el humo sigue en verde: `6 passed in 40.48s`.

## 7. Límites y lo que queda abierto

* **`T46-1`** (para el orquestador): `montar.sh` sigue compilando QEMU antes de rehacer `a6kcopy` y de
  tirar `loader.cpio` (tema 28 §8). Con `146` ya no es fatal, pero el diff de tres líneas del tema 28
  sigue siendo la otra mitad de la cura (mover `build-a6kcopy.sh` y el `rm -f loader.cpio` **antes**
  del `ninja`). No lo he tocado: `scripts/emu/*` no es mío.
* **`T46-2`**: el `build.ninja` de un árbol copiado con `--reflink` sigue apuntando al árbol de origen
  (tema 28 §8), así que `montar.sh` falla si no se configura de cero. Es el disparador más frecuente
  del estado envenenado; con `146` el arranque ya no depende de que el montaje llegue al final (el
  binario de QEMU sí, si se quiere la pila nueva).
* **Riesgo**: los árboles de otros agentes que ya estén envenenados (todo `montar.sh` que falló) siguen
  así hasta que vuelvan a montar con `146` en la pila o borren `provision/loader.cpio`. No he tocado
  ningún árbol ajeno.
* Medido sólo con la NAND de la 4.20 (`arnes/bt420`). Las de 4.19/4.11 no se han vuelto a arrancar.

## 8. Ficheros

| Fichero | Qué |
|---|---|
| `scripts/emu/maquina/146-a6kcopy-fresco.patch` | **nuevo**; `mkinitramfs.py` empaqueta `a6kcopy` fresco |
| `scripts/emu/maquina/142-termica-instante.patch` | **modificado**; se quitan los dos hunks que borraban la sonda del 139 |
| `scripts/emu/maquina/orden.txt` | **+1 línea** (`146`, justo antes de `16`) |
| `tests/test_emu_wbi_46_pila_humo.py` | **nuevo**; 5 comprobaciones + la prueba de humo |
| `~/.cache/a6000-emu/ag46/t46/` | evidencia: `v0…v6`, `humo-146`, `canon2`/`canon3` (aplicación de la pila sobre 28455f9) |
