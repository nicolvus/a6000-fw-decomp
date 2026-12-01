# Tema 10 — Relojes y contadores: ¿explica el fallo una diferencia de tiempo?

**Respuesta corta: no.** El apagado de la 4.19/4.20 sellada en el PC no puede venir de una diferencia de tiempo:

1. `upm.ko`, el módulo que ejecuta la secuencia de apagado y calcula el calor, **no importa ninguna fuente de
   tiempo** (ni `jiffies`, ni `do_gettimeofday`, ni `hwtimer`, ni `osal_get_timetag`; solo `msleep`). Sus símbolos
   `*_timetag` no son relojes: son trazas, y `upm_off_timetag_num` es ni más ni menos que el impresor de las líneas
   `EV OFF <nombre>0x<valor>` del boottime.
2. La instantánea sellada en el PC y la sellada por la cámara tienen **el mismo estado de reloj**: la palabra de
   traspaso `0x800210E4` = 1 en las dos, la fecha base (`udate`) idéntica byte a byte y `sec_timeout` —la única
   espera del apagado— = 0 en las dos. Lo único que difiere en `udate` es la base de µs, y por ≈1 s.
3. La diferencia de tiempo que sí existe entre sellado y reanudación es la **duración del arranque**: el mismo
   tramo de klog tarda 15,17 s en la cámara y 5,44 s en el PC (factor 3,2→2,8). Es un artefacto conocido
   (`QEMU_CLOCK_VIRTUAL` = tiempo del anfitrión, `RE_HWTIMER.md` §3) y no toca ninguna decisión del apagado,
   porque no hay ninguna decisión basada en tiempo.
4. **Prueba diferencial ejecutada** (§6b): la misma NAND sellada, reanudada con el reloj del anfitrión, con
   2010-01-01 y con 2036-12-31, da tres arranques indistinguibles (mismo `liro resume complete` /
   `Restarting tasks`, mismas 107 líneas de klog, **la misma pantalla byte a byte** y ni un
   `add_off_factor: 0x13` ni `SUS_ERROR`).

Y lo que sí dispara el `0x13` es el **nivel térmico que trae el dato del sensor**: en las dos instantáneas la
entrada del chequeo de caja (`upm:.data+0x33e`, «temperatura disponible») está a 0, así que `upm_calc_heat_alert_box`
sale por la rama «no hay dato» y devuelve estado 1 (sin aviso) hagas lo que hagas con el reloj.

---

## 1. Método (todo en el PC; ni SWD, ni USB, ni cámara)

| Qué | Comando |
|---|---|
| Símbolos e importaciones de `upm.ko` | `readelf -sW analysis/camera-extract/usr/kmod/upm.ko` |
| Desensamblado con reubicaciones | `llvm-objdump -d -r --triple=armv7-none-eabi analysis/camera-extract/usr/kmod/upm.ko` |
| Cadenas y literales | `strings -a -t x`, y lectura del literal que acompaña a cada `R_ARM_ABS32` en `.rel.text` |
| Instantáneas | `analysis/camera-dumps/20261128-411-wbi1/part00..07.bin` (cámara 4.11) y `build/wbi_propio/cfw-420-sellada-pc-a5/package-4.20/firmware_packed.dat` → `nflasha5` |
| Lectura de la instantánea | `scripts/wbi/snapram.py` (`Ram`) + `scripts/wbi/audita_wbi.py` (`printk`, `ZonaModulos`, `lista_modulos`) |
| Boottime de la cámara | `analysis/camera-dumps/20261128-reanudacion-normal/boottime.txt`, `.../20261130-419-reflash/lectura/0001-203730/bt.txt` |
| Modelo de QEMU | `$A6000_COMPLETO/a6000-qemu/qemu/hw/arm/sony_a6000.c`, `hw/timer/cxd4115_timer.c` |
| Símbolos del kernel | `$A6000_COMPLETO/a6000-qemu/docs/reference/kernel_syms.txt` |

Nota de política: en esta sesión no había MCP `rea` disponible; el análisis es estático sobre los bytes publicados
(REA y REA/Ghidra comparten motor, y todo lo decisivo va verificado aquí contra bytes y reubicaciones).

---

## 2. Tabla de relojes

| Reloj | Quién lo lee | Valor en la cámara | Valor en el emulador | Tolerancia / qué pasa si difiere |
|---|---|---|---|---|
| **RTC del sub-micro** (slot A RX bytes 6..12 = `{status, yy, mon, día, h, m, s}`, UTC, año 2000+yy) | `av-cam` tarea 48 (`43AC65E0`, `43AC65FA`) → `udate.ko` | Reloj de respaldo del micro; **en la WBI capturada manda la palabra 1**: `udate` marca UNSET y usa `base_date` = **2014-01-01 05:00** (VERIFICADO EN BYTES, §3) | HLE `a6k_rtc_now`/`a6k_rtc_tx` (`sony_a6000.c:570-641`): `qemu_get_timedate()` + `rtc_offset`, año acotado a 2014..2037, `out[6]=2`, CRC recalculado; `rtc-lost=on` escribe la palabra 1 | ±1 s (el byte de segundos). Con `rtc-lost=on` el invitado ni lo usa: mismo `base_date` en las dos imágenes. Un desfase de **años** no cambia ninguna decisión (medido: sellos separados por meses dan el mismo estado) |
| **`udate` base de µs** (`.data+0x10`, 64 bits, `ldrd r8,r9`) | `udate_get_localtime` (`0x508`), `udate_set_date` | `0x0055602d` = 5 595 181 µs (5,595 s de uptime al fijar la base) | `0x0045da09` = 4 577 801 µs (4,578 s) | Diferencia **1,017 s** entre los dos sellos. Al reanudar, `now − base_us` sale negativo en los dos (−2,8 s cámara / −1,8 s PC) y solo afecta a la fecha mostrada |
| **Palabra de traspaso del reloj** `0x800210E4` | `udate_init_clock` vía Backup `0x00FA00A5` | **1** (VERIFICADO EN BYTES) | **1** con `rtc-lost=on` (`completa.py:439-441`); **0** por defecto (defecto histórico `ARNES-FECHA`) | Binaria. Con 0 el invitado toma la fecha del PC y la WBI deja de coincidir: es la diferencia que **sí** importaba y ya está cerrada |
| **`sched_clock` / `clocksource` del kernel** (`cxd90014_update_sched_clock`, `sched_clock` `0x4004ee38`) | kernel: printk, temporizadores, `msleep`, `jiffies` | Canal del bloque CXD4115; `CTRL 0x1031` = free-run 2 MHz para el clocksource y `ch5..8` = 1 MHz por CPU (`CTRL 0x1132`, prescaler `0b10` sobre 4 MHz) | `cxd4115-timer` en `0xF2403000` (`cxd4115_timer.c`), `CXD_BASE_HZ` = 4 MHz, `chan_hz = 4 MHz >> (ctrl&3)` → **mismos Hz**; cuenta derivada de `QEMU_CLOCK_VIRTUAL` (tiempo del anfitrión, sin icount) | Tasa exacta por construcción; **la jitter del anfitrión entra en las secciones críticas** (margen de 10 µs de `hwtimer_on`), de ahí los `caught up` (`RE_HWTIMER.md` §2-3). No altera ninguna comparación de estado, solo el instante |
| **Contadores `hwtimer` ch5..8** | `hwtimer_read_clock_cpu`, `hwtimer_mod_timer`, `hwtimer_intr` | libres desde el reset de la SoC; en un HOT resume siguen contando | igual, pero cada arranque de QEMU parte de 0 | Rango: 32 bits a 1 MHz = 71,6 min de vuelta. Un HOT resume no reinicia el dispositivo (fiel); el caso «sellar en el PC y reanudar en la cámara» es un arranque frío en los dos, con contadores desde 0. **No se guardan en la imagen**: si algún código comparara un contador sellado con el vivo, el resultado sería basura en la cámara *y* en el emulador por igual |
| **Contador de sistema ARM (CP15 CNTFRQ/CNTVCT)** | — | desconocido (no se ha medido en silicio) | `cntfrq` sin fijar → 1 GHz por defecto (`target/arm/internals.h:78`) | **Sin consumidor**: `kernel_syms.txt` no tiene ningún `arch_timer*`/`cntvct`; el kernel usa el bloque CXD4115. No hay nada que modelar aquí (INFERENCIA fuerte por el mapa de símbolos) |
| **`jiffies_64` y rueda de temporizadores** | kernel | van dentro de la imagen | idem | Consistente dentro de la imagen: un `msleep` en vuelo al sellar se reanuda con la misma base de jiffies. Única pega: `jiffies` arranca en `-5 min` y da la vuelta a los ~497 días sin reanudar (no alcanzable) |
| **`upm` timetags** (`upm_off_timetag_num`, `mss_timetag`, `mss_timetag_err`, `dfs_core_timetag`, `osal_timetag`) | `upm.ko` | no son relojes (§4) | idem | No aplica |

---

## 3. El estado de reloj de las dos instantáneas, medido en bytes

`Ram.secs` de `snapram.py` da la RAM física; `PAGE_OFFSET` = 0x40000000.

| Dato | Cámara 4.11 (`20261128-411-wbi1`) | PC 4.20 (`cfw-420-sellada-pc-a5`) | Fuente |
|---|---|---|---|
| `0x800210E4` (palabra del reloj) | `1` | `1` | `r.u(0x400210E4)` |
| `0x80021060` (`sus_error`) | `0` | `0` | `r.u(0x40021060)` |
| `udate.data` (264 B): palabras distintas | — | **1 sola**, `.data+0x10` | anclaje de `.data` en `core+0x1e48` por contenido; 36/66 palabras coinciden con las estáticas del `.ko` |
| base de µs | `0x0055602d` (5 595 181) | `0x0045da09` (4 577 801) | `ldrd r8,r9,[r7,#16]` en `udate_get_localtime` |
| `upm.data+0x65c` (`sec_timeout`) | `0` | `0` | `k_upm_off_seq_set_timeout` imprime ese valor |
| `upm.data` entradas térmicas (`0x30e`, `0x314`, `0x31a`, `0x320`, `0x33e`, `0x340`, `0x3d2..0x3e4`) | `0000 0100 0000 0000 0001 0101 00ff ff00 ff00 0200 …` | **idénticas** | `upm_calc_heat_check` / `upm_calc_heat_alert_box` |
| klog de la sesión sellada | 136 líneas, `t` = 7,586789 → **15,168298 s** | 136 líneas, `t` = 2,395044 → **5,444289 s** | `audita_wbi.printk(Ram)` |

Las 136 líneas son el mismo tramo (135 coinciden textualmente; una se corta por el anillo). La relación
`t_cámara / t_PC` va de **3,17** al principio a **2,79** al final: el arranque del invitado, visto por su propio
reloj, es ~3× más largo en la cámara. Es la única «diferencia de tiempo» grande entre sellar en el PC y reanudar
en la cámara, y va en el otro sentido del que haría falta para adelantar un apagado.

---

## 4. Los «timetag» de `upm` no son relojes (VERIFICADO EN BYTES)

* **`upm_off_timetag_num`** (`upm.ko@0xe8d8`, 88 B): `memset(buf,0,64)` → `snprintf(buf,64,"EV OFF %s0x%x",nombre,valor)`
  → `0xe42c(buf)`. El literal está en `.rodata.str1.1+0x883` = fichero `0x13f63` = `"EV OFF %s0x%x"`. Es el emisor
  de todas las líneas `EV OFF` del boottime (`add_off_factor: `, `SET_TIMEOUT: sec:`, `SET_TIMEOUT: out`, …).
  Su nombre viene del oficio (`timetag` = marca de traza), no de que lleve hora: **no imprime ni compara tiempo**.
* **`mss_timetag`** (`0x9574`), **`mss_timetag_err`** (`0x9584`), **`dfs_core_timetag`** (`0x1220c`): 16 B cada una,
  solo prólogo y epílogo (`push {r11,r12,lr,pc}` / `ldm`). Son trazas compiladas fuera en esta build.
* **`osal_timetag.clone.0`** (`0x12718`): construye un mensaje OSAL con `osal_valloc_msg_wait` y una cadena; es
  correo interno, no un contador.
* **Chequeo térmico**: `upm_calc_heat_check` (`0x826c`) compara los valores vivos de `.data` contra los umbrales
  que trae el registro de Backup (`+0xc/+0x10/+0x14/+0x18`) y devuelve 1/2/3. `k_upm_get_heat_check_backup_data`
  (`0xd7a4`) lee un registro de 36 B y elige sub-registro por tipo (1→+1, 2→+9, 101→+17, 102→+25); cada uno son
  **4 `u16`**, con `0xFFFF` = «sin dato». Ni un campo de tiempo en todo el camino.
* **Importaciones** (`readelf -sW … | awk '$7=="UND"'`): `Backup_read/write`, `memcpy/memset/memcmp`, `msleep`,
  `printk/snprintf/scnprintf`, la familia `osal_*`, `__udif_kmalloc/kfree`, `schedule`, `ssboot_is_profiling/…`,
  `wbi_drop`, `dmm_pre_suspend`, `__bug`. **Ningún reloj.**

---

## 5. ¿Puede un timetag de `upm` disparar el factor 19 (`0x13`) o el 29 (`0x1d`) por sí solo?

**No.** Y conviene decir qué sí los dispara, porque el informe del programa atribuía el 19 al calor y el 29 a
`k_upm_off_factor_handler_res`:

* El `0x13` **no se genera en `upm`**: `add_off_factor` (`0xe930`) normaliza el *tipo* de apagado en `[r4+8]`
  (27 templado / 28 frío: `0xe96c-0xe994`) y **anota el id de factor que le llega** en `[r4+4]` con
  `upm_off_timetag_num` → `EV OFF add_off_factor: 0x13`. No lo inventa ni lo calcula. Los emisores son
  `k_upm_off_factor_handler_*` (máquina de estados del apagado) y `upm_senser_set_off_factor` (`0x128a0`, entrada
  desde otro módulo). Quien decide el 19 es el *valor* que llega, y ese valor sale del estado térmico/batería que
  `upm` calcula con datos de sensores: `upm_calc_heat_alert_box` (`0x6968`) y `upm_calc_heat_alert_battery*`
  (`0x6064`, `0x6418`).
* Las funciones térmicas llaman **solo** a `memset`, `memcpy`, `printk` y la familia `osal_*` (verificado por las
  reubicaciones `R_ARM_CALL` de sus cuerpos): ninguna lee un contador y ninguna espera.
* La entrada del chequeo de caja está a **0** en las dos instantáneas (`upm.data+0x33e` = `0x00`): mientras siga a
  0, `upm_calc_heat_alert_box` sale por `str [r3,#0xf0]=1 / +0xf4=1 / +0xf8=1` (estado «sin dato») y **no hay
  aviso térmico posible**, ni con el reloj adelantado ni atrasado.
* La única espera del apagado es `sec_timeout` (`.data+0x65c`, la imprime `k_upm_off_seq_set_timeout`), y vale
  **0** en las dos imágenes y en las dos sesiones de la cámara:
  `20261130-419-reflash/.../bt.txt:233` `EV OFF SET_TIMEOUT: sec:0x0` y
  `20261128-reanudacion-normal/boottime.txt:482` `EV OFF SET_TIMEOUT: sec:0x0`. El hilo de espera
  (`k_upm_off_seq_timeout_thread`, `0xe4bc`) hace `msleep(sec*1000)`; con 0 s no hay cuenta que acortar.

Secuencia de la sesión que falla (`…/20261130-419-reflash/lectura/0001-203730/bt.txt`), con el TID en la 2.ª
columna (0x92 = tarea de `upm`):

```
229  2:   92 M  EV OFF add_off_factor: 0x13
231  2:   92 M  EV OFF UNSET_TIMEOUT
232  2:   92 M  EV OFF ON_CMP -> APP_ON, go active(res)
233  2:   92 M  EV OFF SET_TIMEOUT: sec:0x0
234  2:   92 M  EV OFF go inact_app(active) by check: 0x1
334  3:   92 M  EV OFF add_off_factor: 0x1d
335  3:   92 M  EV OFF setting SUS_ERROR
```

`by check: 0x1` y `by off: 0x7` los imprime la **misma** función (`k_upm_off_factor_handler_active`, literales
`0x927` y `0x945` de `.rodata.str1.1`): son dos mensajes distintos del bus OSAL que llegan a la misma rama. En la
reanudación genuina llega el del apagado (`by off: 0x7`, línea 483) y en la que falla llega antes el del chequeo
—con 0 s de gracia, la carrera se decide por quién responde, no por el reloj.

**Corolario para el diagnóstico:** con `sec_timeout` = 0, el único modo de que la cámara no salte al `inact_app`
es que la app/servicio destinatario conteste *antes* de que el otro mensaje esté en la cola. Eso no es tiempo: es
orden de planificación y presencia de respuestas. El 29 (`0x1d`) es el siguiente eslabón (manejador `res`), y el
`SUS_ERROR` la consecuencia de que el tipo de apagado guardado sea 28 (frío).

---

## 6. Prueba diferencial: mismo paquete con el reloj adelantado y atrasado

### 6a. Cómo se mueve el reloj (sin parche de máquina)

El reloj del sub-micro del modelo sale de `qemu_get_timedate()` (`a6k_rtc_now`), así que se mueve con el
`-rtc base=` del núcleo de QEMU: no hace falta tocar `hw/arm/sony_a6000.c`. `completa.py` no lo pasa (el diff de
§7 lo añade para el uso normal); lo que se ha hecho aquí es lanzar la sesión a mano con el `extra` de `Sesion`,
que es lo mismo que hará `--rtc-base` cuando se integre.

### 6b. Resultado (MEDIDO, 30-11-2026 noche; 3 arranques de QEMU, 130 s cada uno)

Misma NAND (`arnes/bt420/e.nand` = 4.20 instalada con su `WBI1` sellada en el PC), tres relojes distintos:
anfitrión (base), `2010-01-01T00:00:00` (atrasado) y `2036-12-31T00:00:00` (adelantado). Artefactos en
`$A6000_COMPLETO/relojes/{basehost,atras2010,adelante2036}/` (`bt.bin`, `klog.bin`, `qemu.log`, `pantalla.png`;
las copias de NAND se borraron, 840 kB en total).

| Medida | base (anfitrión) | 2010 (atrás) | 2036 (adelante) |
|---|---|---|---|
| `LD3: Load Image WBI1 MODE#11` | sí | sí | sí |
| klog `[LIRO]: liro resume complete` → `Restarting tasks ... done.` | 3,93 → **4,04 s** | ídem | ídem |
| líneas del anillo klog | **107** | 107 | 107 |
| `diff_boottime.py comparar` atrás vs adelante | — | **0 divergencias** (mismos hitos; 2 líneas en el anillo bt) | |
| `EV OFF add_off_factor: 0x13` | 0 | **0** | **0** |
| `SUS_ERROR` | 0 | **0** | **0** |
| pantalla a los 130 s | diálogo de fecha (`dialogo=True`, `negra=False`) | ídem | ídem |
| `sha256(pantalla.png)` | `dd7bf3268147b085…` | **idéntico** | **idéntico** |
| `cxd4115-wdt: watchdog expired` | no | no (2.º intento) | no |

Los tres arranques son indistinguibles salvo el ruido de planificación del anfitrión (los sellos de klog del
mismo evento varían entre 1,9 y 4,8 ms de un arranque a otro). Es decir: **mover el reloj 26 años no añade ni
quita el apagado**. La prueba tiene poca resolución hacia el lado de la cámara porque el emulador **no reproduce
el fallo** (no escribe ni un solo `EV OFF` en la reanudación); lo que demuestra es que el reloj no es la variable
que falta.

**Aviso para quien repita esto (MEDIDO):** el primer intento con el reloj de 2010 se lanzó con solo ~2,5 GB
disponibles y el anfitrión cargado, y QEMU sacó
`cxd4115-wdt: watchdog expired at 13629 ms, 500 ms after the last restart (cmp 500500 at 1000000 Hz); CPU0 pc 0x40049e44, resetting system`
y el proceso murió sin escribir nada. Repetido con el mismo reloj y la máquina holgada, no pasó. Es la cara
visible del artefacto de §2 (el WDT compara ticks derivados del tiempo del anfitrión: con el anfitrión hambriento
vence aunque el invitado no se haya parado). **No interpretar un `watchdog expired` como efecto del reloj.**

### 6c. Cómo reproducirlo

```bash
export A6000_COMPLETO=$HOME/.cache/a6000-emu/ag10
NAND=$A6000_COMPLETO/arnes/bt420/e.nand        # NAND con la 4.20 instalada y su WBI1 sellada
for base in 2010-01-01T00:00:00 2036-12-31T00:00:00; do
  d=$A6000_COMPLETO/relojes/$(echo $base | cut -c1-4); mkdir -p $d
  cp --reflink=always $NAND $d/run.nand
  python3 - "$d" "$base" <<'PY'
import sys, time
from pathlib import Path
sys.path[:0]=["scripts","scripts/emu"]
from completa import Sesion
d, base = Path(sys.argv[1]), sys.argv[2]
s = Sesion(d/"run.nand", d/"vm", ("-M","sony-a6000,rtc-lost=on","-rtc",f"base={base}"))
try:
    time.sleep(130)
    (d/"bt.bin").write_bytes(s.memoria(0x834C0000, 0x20000))
    (d/"klog.bin").write_bytes(s.memoria(0x834E0000, 0x20000))
    s.captura(d/"pantalla.png")
    (d/"qemu.log").write_text(s.qemu_log())
finally:
    s.para()
PY
done
sha256sum $A6000_COMPLETO/relojes/*/pantalla.png   # esperado: el mismo hash en los dos
```

Criterio de cierre: mismo hash de pantalla, mismos hitos de boottime y ningún `add_off_factor: 0x13` ni
`SUS_ERROR` en ninguno de los dos. `tests/test_emu_wbi_10_relojes.py::test_diferencial_reloj`
(`A6000_EMU_10=1 A6000_EMU_10_NAND=<nand>`) hace exactamente esa comprobación y falla si aparece el factor.

---

## 7. El modelo, ¿difiere? (decisión sobre `110-relojes.patch`)

Revisado el modelo y comparado con lo medido, **no hay parche de máquina que hacer**: no se ha encontrado ninguna
diferencia en los relojes que el invitado lea.

* `cxd4115-timer` da **la misma tasa** que la cámara (4 MHz base, prescaler `ctrl&3`; 1 MHz para `0x1132`,
  2 MHz para `0x1031`) y la misma semántica de `CMP`/`COUNT`/free-run. El desfase es de *instante* (tiempo del
  anfitrión), está documentado en `RE_HWTIMER.md` y no se arregla con registros.
* El RTC del sub-micro replica el camino de `RE_RTC.md` (bytes 6..12 binarios UTC, `status` bit 1 = ack de
  escritura, escritura aplicada una vez y eco, CRC recalculado), y `rtc-lost` da la palabra 1 de la cámara.
* **No se toca la inconsistencia latente** `out[6] = 2` («reloj válido») con `rtc-lost=on` («reloj perdido»):
  en la cámara las dos cosas vienen del mismo estado del micro y no sabemos qué `status` manda cuando ha perdido
  la hora. Inventar un valor rompería la regla de «nunca valores inventados»; queda como pregunta abierta (§9).
* El contador de sistema ARM (CNTFRQ) sigue en el 1 GHz por defecto y no importa mientras el kernel no lo use
  (`kernel_syms.txt` no tiene `arch_timer*`). Si algún día se usara, habría que fijar el valor real de la SoC
  (desconocido hoy).

Lo que sí falta es *arnés*, no modelo: poder fijar la fecha del invitado desde `completa.py`. Diff propuesto
(`scripts/emu/completa.py`, lo integra el orquestador):

```diff
--- a/scripts/emu/completa.py
+++ b/scripts/emu/completa.py
@@ -610,6 +610,9 @@ def main() -> int:
     a = sub.add_parser("arrancar")
     a.add_argument("nand", type=Path)
     a.add_argument("carpeta", type=Path)
     a.add_argument("--segundos", type=int, default=120)
+    a.add_argument("--rtc-base", help="fecha del submicro emulado (-rtc base=), p. ej. 2014-01-01T05:00:00; "
+                                      "por defecto, la del anfitrión (ARNES-FECHA: el sello de la cámara usa "
+                                      "2014-01-01 05:00 con rtc-lost=on)")
+    a.add_argument("--rtc-lost", action="store_true", default=True, help="palabra 0x800210E4 = 1 (como la cámara)")
@@ -673,7 +676,11 @@ def main() -> int:
     elif x.orden == "arrancar":
         copia = x.carpeta / "arranque.nand"
         x.carpeta.mkdir(parents=True, exist_ok=True)
         subprocess.run(["cp", "--reflink=auto", str(x.nand), str(copia)], check=True)
-        s = Sesion(copia, x.carpeta / "vm", sd=x.sd, sensor=x.sensor)
+        extra = (["-M", "sony-a6000,rtc-lost=on"] if x.rtc_lost else []) + \
+                (["-rtc", f"base={x.rtc_base}"] if x.rtc_base else [])
+        s = Sesion(copia, x.carpeta / "vm", tuple(extra), sd=x.sd, sensor=x.sensor)
```

Por qué: sin esto no se puede reproducir en el arnés una sesión de cámara con fecha concreta, y la prueba
diferencial de §6 no es ejecutable desde la herramienta común. No cambia el comportamiento por defecto salvo
`--rtc-lost` (que hoy ya usa `escalera`): el arranque normal sigue con el reloj del anfitrión.

---

## 8. Tests

`tests/test_emu_wbi_10_relojes.py` (8 verdes, 1 omitido; 46 s):

* `test_upm_no_lee_ningun_reloj` — ninguna de las importaciones de `upm.ko` es una fuente de tiempo; `msleep`
  presente como control.
* `test_upm_off_timetag_num_es_el_impresor_de_ev_off` — resuelve el literal del formato por la reubicación
  `R_ARM_ABS32` y exige `"EV OFF %s0x%x"`.
* `test_upm_calcula_el_calor_sin_relojes` — las seis funciones térmicas no llaman a nada que se parezca a un
  reloj, y ninguna usa `msleep`.
* `test_imagen_palabra_de_traspaso_del_reloj` — `0x800210E4` = 1 y `sus_error` = 0 en las dos instantáneas.
* `test_imagen_sec_timeout_cero_en_las_dos` — `upm.data+0x65c` = 0 en las dos.
* `test_imagen_entradas_termicas_iguales` — 10 palabras del chequeo térmico, idénticas.
* `test_imagen_udate_solo_difiere_la_base_de_microsegundos` — una sola palabra distinta en `udate.data`, la base
  de µs, con |Δ| < 5 s y valor plausible.
* `test_imagen_klog_mismo_arranque_distinta_duracion` — el sello de la cámara llega a más del doble de `t` que el
  del PC: guarda la relación ~3× medida.
* `test_diferencial_reloj` — se omite salvo `A6000_EMU_10=1` (QEMU, reloj atrasado/adelantado).

Verificación: `.venv/bin/python -m pytest tests/test_emu_wbi_10_relojes.py -q` → `8 passed, 1 skipped`; `ruff` y
`mypy --config-file mypy.ini` limpios; `python3 scripts/audit/check_order.py` → «ORDEN: todo cumple».

---

## 9. Abierto (con criterio de cierre) y riesgos

1. **Prueba diferencial en QEMU** — hecha (§6b), con una limitación: el emulador no reproduce el fallo, así que
   la prueba solo demuestra que el reloj no lo añade ni lo quita. Cierre definitivo: repetirla cuando otro tema
   haga que el emulador reproduzca el `0x13`; entonces hay que ver que el factor aparece igual con los dos
   relojes (si apareciera solo con uno, este informe queda superado y el reloj pasa a ser causa).
2. **`status` del sub-micro con reloj perdido** (`out[6]`): `RE_RTC.md` §8 lo deja abierto; hoy el modelo manda
   «válido» aunque la palabra diga «perdido». Cierre: un volcado de los bytes 6..12 del slot A en una cámara con
   la pila del reloj agotada (SWD, lectura, sin escribir).
3. **`CNTFRQ` real de la CXD90014**: desconocido; sin consumidor en el kernel actual. Cierre: `mrc p15,0,r0,c14,c0,0`
   en la cámara (lectura) o el manual; solo importa si un día el kernel usa el temporizador genérico.
4. **Valor absoluto del reloj del invitado al reanudar**: con la 4.20, `udate` sale UNSET y la hora mostrada es
   `base_date` (2014-01-01 05:00) en la cámara y en el PC; si en el futuro se sella con reloj fijado, la prueba
   de §6 hay que repetirla con `-rtc base` = la fecha del sello ± el tiempo entre sello y reanudación.
5. **Riesgo de lectura**: los `set_timeout`/`check` del apagado dependen del **orden de llegada de mensajes OSAL**,
   no del tiempo. Cualquier intento de arreglar el `SUS_ERROR` «esperando más» será infiel: la cámara no espera
   (`sec_timeout` = 0). La vía es la de los temas 2/3/4 (batería y térmicos sellados y su origen en el modelo de
   hardware), no tocar relojes.
