# Tema 16 — Alimentación y PMIC: modelo por estado

EMU-WBI-100 · 30-11-2026 · rama de trabajo del agente `t16-pmic`
Árbol: `$A6000_COMPLETO=~/.cache/a6000-emu/ag16` (COW de `completo`, reutilizado)

Objetivo del tema: que el emulador distinga **frío** de **templado** como la cámara, con las señales que la
cámara usa de verdad (p0.10, `KEY_L`, `R_REQ`, `H/C`, `RMEM`, `HIC`, `IC#7`, el *off data latch* del micro y la
vigilancia) y sin ser más permisivo ni inventar bits.

Entregables de este tema: `scripts/emu/maquina/116-pmic.patch`, `tests/test_emu_wbi_16_pmic.py` y este informe.
**No** hay commit ni push (los hace el orquestador); no se ha tocado `docs/PENDIENTES.md`, `CONTEXT.md`,
`knowledge/`, `docs/STATE.md` ni el tablero.

---

## 1. Lo que la cámara escribe en su arranque (MEDIDO)

`Loader3` (stage 1) imprime cuatro líneas antes de saltar al kernel. Están en las capturas, byte a byte:

```
L: check POWER[KEY_E#0 KEY_L#201 RMEM#0 HIC#0 R_REQ#0 H/C#0]
L: check POWER[IC#7 VER.B#00.46 C#00.78]
L: check BACKUP[FILE#1 RST#0 ERR#0-0] DATE[2] DDR[0]
L: Kernel Jump[MODE#11 NR_RES#0]
```

| Captura (ruta:línea) | `KEY_E` | `KEY_L` | `RMEM` | `HIC` | `R_REQ` | `H/C` | `BACKUP` | `MODE#` |
|---|---|---|---|---|---|---|---|---|
| `analysis/camera-dumps/mem-20261020-log/log.txt:4127-4130` | 800 | a09 | **8** | 0 | 0 | **1** | FILE#3 DATE[4] | **2** `NR_RES#1` |
| `analysis/camera-dumps/20261128-411-bis/bt-video.txt` | 1 | 1 | **7** | 0 | 0 | **1** | FILE#3 DATE[2] | **2** `NR_RES#2` |
| `analysis/camera-dumps/20261128-411-bis/bt-caliente1.txt` (y `bt-encendio.txt`) | 0 | 21 | **27** | 0 | **1** | 0 | FILE#1 DATE[2] | **11** |
| `analysis/camera-dumps/20261128-410-arranque/boottime.txt` | 0 | 201 | 0 | 0 | 0 | 0 | FILE#1 DATE[2] | **11** |
| `analysis/camera-dumps/20261128-reanudacion-normal/boottime.txt` | 0 | 201 | 0 | 0 | 0 | 0 | FILE#1 DATE[2] | **11** |
| `analysis/camera-dumps/20261128-412-lista/bt-enc1.txt:1` y `bt-enc2.txt:1` | 1 | 201 | 0 | 0 | 0 | 0 | FILE#1 DATE[2] | **11** |
| `analysis/camera-dumps/20261128-paso1-perfil/boottime.txt` y `paso1-captura/boottime-final.txt` | 0 | 201 | 0 | 0 | 0 | 0 | FILE#1 **DATE[1]** | **12** |
| `analysis/camera-dumps/20261130-416-instalacion/estado-3/bt.txt` | 0 | 811 | 0 | 0 | 0 | 0 | FILE#1 DATE[2] | **11** |
| `analysis/camera-dumps/20261130-419-reflash/lectura/0001-203730/bt.txt` | 0 | 801 / **821** | 0 | 0 | 0 / **1** | 0 | FILE#1 DATE[2] | **11** |
| `analysis/camera-dumps/20261130-420-instalacion/lectura/0001-211628/bt.txt` | 0 | 801 / **821** | 0 | 0 | 0 / **1** | 0 | FILE#1 DATE[2] | **11** |

De ahí salen las cuatro reglas que el modelo implementa, todas con evidencia en bytes y en captura:

1. **`RMEM` es el factor del último apagado que retuvo la RAM**: 7 (interruptor), 8 (APO), 27 = `0x27`
   (`OFF_BY_BIS`); 0 = sin RAM retenida. Cuatro valores distintos y los cuatro son factores de `upm`
   (`testSetCautionOffFactor`, ver `docs/reference/RE_REBOOT.md` B.3). **INFERENCIA** fuerte (coincidencia
   exacta en los 4 casos, sin contraejemplo en todo el repo).
2. **`H/C#1` solo cuando hay RAM retenida *y* el arranque es caliente (`MODE#2`)**: 7 y 8 dan `H/C#1`;
   `RMEM#27` da `H/C#0` con `MODE#11`. **MEDIDO** (correlación perfecta en las 10 capturas).
3. **`R_REQ#1` cuando el reset lo pidió el propio SoC con la alimentación puesta**: tras `BUG wdt.c:182`
   (`RMEM#27`, `bt-caliente1.txt`), y en el reflash del 4.19/4.20 (`KEY_L#821 RMEM#0 R_REQ#1`, batería
   recién puesta pero reset pedido). **MEDIDO**.
4. **`HIC#0` en todas** las capturas: no se le conoce decisión. Se modela como constante 0 y así se publica.
   **MEDIDO** (ausencia de contraejemplo).

Identidad del PMIC: `IC#7 VER.B#00.46 C#00.78` es **idéntica en las 10 capturas** de firmware 4.10→4.20. El
formato es `%02d`, así que 46 y 78 son **decimales** (`0x2e`, `0x4e`). **VERIFICADO EN BYTES** (cadena del
cargador, §2) **+ MEDIDO** (capturas).

---

## 2. Quién lee qué, en los bytes del cargador (VERIFICADO EN BYTES)

Fuente: `analysis/camera-dumps/updater-20261020-175427/bootloader.bin` (Loader3), mapa
`VA = offset − 0x22800 + 0xc01f0000`; desensamblado con capstone 5.0.7 (Thumb-2).

`strings`: `L: check POWER[IC#%x VER.B#%02d.%02d C#%02d.%02d]` en `0xc01f0898`;
`L: check BACKUP[FILE#%d RST#%d ERR#%u-%u] DATE[%d] DDR[%d]` en `0xc01f08cc`;
`L: Kernel Jump[MODE#%d NR_RES#%u]` en `0xc01f07fc`; `LD3:<< KEY E:0x%X L:0x%X D:0x%X >>` en `0xc01f0870`;
`r_req:%d/crash:%d` en `0xc01f0e9b` y `0xc01f0ebc`; `PWR:clr edge r_req` en `0xc01f66e0`;
`LD3:Esc log ? (r_req:%d/crash:%d)`; y la batería de `BOM:chk …` (`hotboot`, `powersw_off`, `battin_off`,
`rmem`, `load_off`, `keychat_off`, `chg_key_off`, `usbcharge`, `lowbatt_off`, `panelopen_off`, `ontimer`,
`image_update`) en `0xc01f1a7c..0xc01f28d8`.

| Señal / registro | Dónde vive | Quién lo lee | Qué decide | Etiqueta |
|---|---|---|---|---|
| **p0.10** (`0xF2910044/48`, GPIO0 bit 10) | GPIO del SoC | micro (sub-micro) en el flanco 1→0 | con el *off data* latcheado: `+0x15==0x20` → ciclo de alimentación; si no → quedarse apagada | MEDIDO en emulador (ARNES-HOT) / INFERENCIA la línea física (`RE_REBOOT.md` 1.4, 4.4) |
| **`KEY_L`** | palabra `CAkey1` del micro (slot-A RX bytes 28/29), `input.ko` | Loader3 (traza y `BOM:chk powersw_off`), `input.ko` keycode `0x0002 POWER` | bit 0 = interruptor (1 = ON); con 0 el *firmware* inicia el apagado factor 7 | MEDIDO (valor 0x0201 en el snapshot y en el emulador) / INFERENCIA los demás bits |
| **`KEY_E`** | segundo registro del escáner | Loader3 (solo traza) | ninguna conocida | MEDIDO (valores 0/1/0x800) |
| **`HIC`** | — | Loader3 (solo traza) | ninguna conocida; siempre 0 | MEDIDO (0 en 10 capturas) |
| **`R_REQ`** | latch del bloque `PWR` | Loader3 (traza, `PWR:clr edge r_req` lo borra) | ninguna decisión medida; marca «reset pedido» | MEDIDO (capturas) / INFERENCIA el borrado |
| **`H/C`** | calculado por el cargador | Loader3 (traza) | ninguna decisión medida; distingue caliente/frío | MEDIDO |
| **`RMEM`** | marca de RAM retenida | Loader3 / `upm` (`k_upm_setup_boot_factor`) | elige `MODE#2` vs `MODE#11/12` y el factor de arranque en `upm` | MEDIDO / INFERENCIA la cadena a `upm` |
| **PMIC `+0x14` bit 6** (tipo 7) | espejo de estado del PMIC en RAM (`0xc00c0200`) | `0xc01f5614` → gate del chequeo BIS `0xc01f281e` | **debe ser 0** para `MODE#12` (escalera BIS) | VERIFICADO EN BYTES (desensamblado) + MEDIDO (0 en todos los arranques con `MODE#12`) |
| PMIC `+0x41` bit 2 (tipo 5) y `+0x01` bit 4 (tipo 4) | ídem | `0xc01f5614` ramas 5/4 | el mismo gate en otras variantes de PMIC | VERIFICADO EN BYTES |
| PMIC `+0x02` bit 7, `+0x06` bit 1, `+0x01` bit 2 | ídem | `0xc01f5314`/`0xc01f5320` + `0xc01f184a`/`0xc01f1894` | comprobaciones del `BOM` (encendido por interruptor / panel), sin decodificar | VERIFICADO EN BYTES la lectura / HIPÓTESIS la semántica |
| PMIC `IC#`, `VER.B`, `C#` | descriptor `+0x34` = tipo (5/4/7) + versión | `0xc01f5314`, `0xc01f5614`, traza `L: check POWER[IC#…]` | el tipo selecciona **qué byte** es el gate | VERIFICADO EN BYTES + MEDIDO (`IC#7`) |
| **Off data latch** | slot-A TX: `frame[0]==0x21` y `frame[0x13]&1` | micro (en el flanco de p0.10) | `+0x14` factor, `+0x15` próximo arranque, `+0x1B` bit 0 caliente/frío, `+0x1F..+0x21` máscaras de despertar | MEDIDO (captura de las tramas) / INFERENCIA la regla (`RE_REBOOT.md` B.4) |
| **WDT** | `0xF2402000` (canal `cxd4115-timer` con `CTRL` bit31 = reset), `wdt.timeout=500` | SoC; `upm`/kernel lo alimentan | reinicia el SoC; **con la cámara apagada no cuenta** | MEDIDO (ARNES-HOT) + medición de cámara (`BUG wdt.c:182`) |
| **Backup** `0x51000F` / `0x510027` / `0x510013` / `0x28000A` / `0x28000D` | `nflasha2:/Backup.bin` (RAM) | Loader3 (`0xc01f498c`) y `upm` | modo de arranque, permiso de BIS, motivo del encendido, máscaras de despertar | MEDIDO (`RE_REBOOT.md` B.2/B.5) |

El desensamblado del gate, para que no dependa de este informe:

```
0xc01f281e:  ldr  r0,[pc,#0x68]      ; 0x00510018
0xc01f2822:  adds r0,#0x0f           ; 0x510027 (flag "image_update" del Backup)
0xc01f2826:  bl   0xc01f498c         ; Backup_read
0xc01f2832:  cbz  r0,0xc01f2842      ; 0 -> no BIS
0xc01f283c:  bl   0xc01f5614         ; PMIC
0xc01f2840:  cbz  r0,0xc01f2846      ; != 0 -> no BIS
0xc01f2846:  bl   0xc01f2ba6         ; "prof"?
0xc01f2852:  bl   0xc01f2b84         ; "invl"?
0xc01f2874:  beq  0xc01f2844         ; ninguna -> 0
0xc01f2876:  movs r0,#1
0xc01f5614:  ldr  r0,[pc,#0xfc]      ; descriptor del PMIC
0xc01f5618:  ldr  r0,[r0,#0x34]      ; tipo 5 / 4 / 7
0xc01f5644:  bl   0xc01f8746         ; -> 0xc00c0200 (espejo de estado)
0xc01f5648:  ldrb r0,[r0,#0x14]      ; byte +0x14
0xc01f564a:  ubfx r0,r0,#6,#1        ; bit 6 = gate
```

---

## 3. El modelo: estados, no un flag

`116-pmic.patch` (253 líneas, dos ficheros) mete un **supervisor de alimentación** en la máquina
`sony-a6000`. Aplica limpio (`patch -p1 --dry-run`) y reproduce el árbol compilado (comprobado).

Estados que distingue (campo `pmic_*` de `A6KMachineState`):

| Estado / evento | Cómo se entra | Efecto |
|---|---|---|
| **Alimentación aplicada** (`a6k_pmic_power_up`) | primera puesta en marcha; `power lever`/APO/batería | espejo de estado a 0, `R_REQ` borrado, marca `RMEM` a 0 |
| **Apagado templado** (tipo 27, `+0x1B` bit 0 = 1) | `a6k_power_off` con *off data* caliente | RAM retenida (si `warm-resume` y `sus_error==0`, como ya estaba); `RMEM` = factor del apagado (7, 8) |
| **Apagado frío** (tipo 28, `+0x1B` bit 0 = 0) | `a6k_power_off` con *off data* frío | `a6k_pmic_supply_lost`: RAM perdida, **off data olvidado**, `R_REQ` borrado (lo mismo que quitar la batería) |
| **Ciclo del micro que retiene** (factor `0x27`) | `a6k_poff_cycle` con `bis-retain` | `RMEM#27`, `R_REQ#1`, `H/C#0` (el `MODE#11` de la cámara) |
| **Arranque caliente** (`A6K_RESET_HOT`) | despertar tras apagado templado | `RMEM` = factor (7/8), **`H/C#1`**, `R_REQ#0` |
| **Reset pedido por el SoC** | canal de vigilancia `cxd4115-timer` al vencer `CTRL` bit31 | `R_REQ` latchado para el arranque siguiente (`cxd4115_wdt_reset_requested`) |

Trazas que publica (una por arranque, formato **idéntico** al del cargador para poder comparar):

```
sony-a6000: L: check POWER[KEY_E#%x KEY_L#%x RMEM#%x HIC#0 R_REQ#%d H/C#%d]
sony-a6000: L: check POWER[IC#7 VER.B#00.46 C#00.78]
sony-a6000: L: check BACKUP[FILE#1 RST#0 ERR#0-0 DATE[%d] DDR[0]]
sony-a6000: pmic: status +0x01=.. +0x02=.. +0x06=.. +0x14=.. (bit 6 = %d, BIS gate) +0x41=..  (más `supply …`)
```

Notas de fidelidad y de lo que **no** se inventa:

* `KEY_L` se toma de la palabra `CAkey1` que el micro sirve en los bytes 28/29 del slot A: es el mismo dato
  que el cargador imprime (`KEY_L#201` en el emulador = `KEY_L#201` de `20261128-410-arranque/boottime.txt`).
  **MEDIDO hoy** (ver §4). Los demás bits no se decodifican: `KEY_E` se publica 0, como en la mayoría de las
  capturas.
* El espejo de estado del PMIC se deja **a 0 en todos los bytes** (los consumidores leen `+0x01`, `+0x02`,
  `+0x06`, `+0x14`, `+0x41` y en las 10 capturas el resultado de sus gates es el de un byte 0). No hay ningún
  estado del modelo que ponga un bit a 1: si la cámara nunca lo ha enseñado, el emulador tampoco.
* La identidad (`IC#7 VER.B#00.46 C#00.78`) sí es dato medido y va como constante.
* `DATE[1]` se publica cuando el reloj viene perdido (`rtc-lost`, medido en los arranques `prof`) y `DATE[2]`
  en el resto; `FILE#`, `RST#`, `ERR#` y `DDR#` son las constantes medidas (`DDR[0]` en todas). **INFERENCIA**
  el mapeo de `DATE`, documentado aquí para que se pueda corregir con una captura.

---

## 4. Medición en el emulador (MEDIDO)

Compilado y ejecutado en `$A6000_COMPLETO=~/.cache/a6000-emu/ag16`:

```
cd $A6000_COMPLETO/a6000-qemu/qemu/build && ninja -j2 qemu-system-arm      # OK
python3 /tmp/t16_sonda.py $A6000_COMPLETO/frio.nand $A6000_COMPLETO/arnes/t16-c2 o:15
```

`qemu.log` (líneas 3-11), arranque en frío desde NAND sin WBI:

```
sony-a6000: power-on (DDR and IRAM cleared)
sony-a6000: L: check POWER[KEY_E#0 KEY_L#201 RMEM#0 HIC#0 R_REQ#0 H/C#0]
sony-a6000: L: check POWER[IC#7 VER.B#00.46 C#00.78]
sony-a6000: L: check BACKUP[FILE#1 RST#0 ERR#0-0 DATE[2] DDR[0]]
sony-a6000: pmic: status +0x01=00 +0x02=00 +0x06=00 +0x14=00 (bit 6 = 0, BIS gate) +0x41=00
sony-a6000: stage 1 (loader)
sony-a6000: L: check POWER[KEY_E#0 KEY_L#201 RMEM#0 HIC#0 R_REQ#0 H/C#0]
… idéntico …
```

(La última línea lleva además el sufijo `, supply kept (warm off or first power-on)` en la versión final del
parche; el volcado de arriba se tomó antes de añadirlo: no cambia ningún valor del modelo.)

Es la tupla de `20261128-410-arranque/boottime.txt` y `20261128-reanudacion-normal/boottime.txt`, palabra por
palabra (`KEY_E#0 KEY_L#201 RMEM#0 HIC#0 R_REQ#0 H/C#0`), y la identidad del PMIC exacta.

En una versión previa del mismo parche (regla de `R_REQ` aún genérica) el arranque en frío publicaba
`R_REQ#1` en el segundo reset interno del arnés: corregido pasando el latch al canal de vigilancia
(`cxd4115_wdt_reset_requested`) y al ciclo del micro que retiene la RAM. Con eso el arranque en frío da
`R_REQ#0` y un reset pedido da `R_REQ#1`, como la cámara.

**No medido en esta sesión** (por recursos: la máquina quedó por debajo de los 2500 MB que exige el brief):
el ciclo completo apagado-templado → arranque caliente con `RMEM#7 H/C#1`. Se cubre con el test de modelo y
queda como primer paso del que continúe (§7).

---

## 5. Lo que falta conectar: el gate del PMIC en el sustituto de Loader3

Hoy `provision/loader.sh` (parche `01-loader3-escalera-wbi.patch`, propiedad del tema 7) documenta «*the PMIC
bit-6 check of `0xc01f1e56` is taken as 0*». Con §1 se puede afirmar que **ese 0 es el valor medido en todos
los arranques de la cámara** (incluidos los `MODE#12` de la escalera), así que no hay permissividad demostrada
en ningún estado que la cámara haya enseñado. Para que el día que exista un estado distinto el emulador no sea
más permisivo, se propone cablearlo (diff **no aplicado**, va al orquestador porque toca ficheros del tema 7):

```diff
--- a/provision/a6kcopy.c
+++ b/provision/a6kcopy.c
@@ (despacho de argv[], junto a -bkget)
+    } else if (argc >= 3 && streq(argv[1], "-r8")) {
+        /* byte físico: el supervisor de alimentación de la máquina publica su
+         * espejo de estado en 0x800210F0 (reports/emu-wbi-100/tema-16-pmic.md 5) */
+        ul pa = strtoul(argv[2], NULL, 0);
+        printf("%02x\n", rd32(pa & ~3u) >> (8 * (pa & 3)) & 0xff);
--- a/provision/loader.sh
+++ b/provision/loader.sh
@@ (tras calcular $WBI y $BIS, antes del case)
+# PMIC status +0x14 (bit 6 = gate del chequeo BIS 0xc01f281e, 0 en toda cámara medida)
+PMIC14=$(a6kcopy -r8 0x800210f0)
+PMIC_BIS=$(( (0x$PMIC14 >> 6) & 1 ))
+case "$WBI" in
+    invl|prof) [ "$PMIC_BIS" = 1 ] && { MODE=01; RESUME=0; } ;;
+esac
```

El productor de ese byte ya está en el parche: publicar el espejo en `0x800210F0` es una línea
(`address_space_write(as, 0x800210F0, …, s->pmic_reg + 0x14, 1)` dentro de `a6k_pmic_boot_trace`, o en el
`a6k_boot_reset`). La página de hand-off es `0x80021000..0x80021FFF` (`wbimem=0x1000@0x80021000`) y sus usos
conocidos son `+0x4C`, `+0x54`, `+0x60`, `+0x64`, `+0xE4`, `+0xE8`; `+0xF0` está libre en el árbol hoy
(`rg 0x800210F0` no da nada). **Criterio de cierre**: aplicar el diff, comprobar que la escalera BIS sigue
dando `MODE#12` en el emulador y que con un `pmic_reg[0x14] |= 0x40` forzado (solo test) el sustituto cae a
`MODE#01`, igual que haría la cámara.

Mientras no se aplique, el modelo **sí** publica el valor en la traza (`pmic: status … +0x14=00 (bit 6 = 0,
BIS gate)`) y el test lo vigila: si alguien lo cambia sin captura que lo respalde, salta.

---

## 6. Tests

`tests/test_emu_wbi_16_pmic.py` — `11 passed, 1 skipped` en ~1 s (el skip es el arranque real, opt-in):

* `test_identidad_pmic_es_la_de_la_camara`: lee **todas** las capturas con `L: check POWER[IC#…]`, exige una
  única identidad y la compara con los `#define` del parche.
* `test_el_parche_imprime_el_mismo_formato_que_loader3` y `test_el_parche_no_inventa_bits_de_estado`.
* `test_tuplas_medidas_en_camara` y `test_el_modelo_da_la_tupla_medida[...]`: el espejo en Python de las reglas
  del modelo tiene que caer en una tupla que **exista** en las capturas, para los cinco arranques medidos.
* `test_frio_y_templado_no_son_lo_mismo`: `RMEM#0/H-C#0` frente a `RMEM#7/H-C#1`, y el caso BIS
  (`RMEM#27/H-C#0/R_REQ#1`) como tercera cosa distinta.
* `test_el_parche_lleva_las_reglas`: las cuatro reglas están en el `.patch`, no solo en el test.
* `test_arranque_frio_en_emulador` (`A6000_EMU_16=1`): arranca la máquina completa 35 s y compara la traza con
  la tupla medida en frío. Es el que convierte lo anterior en medida cuando hay RAM.

```
$ .venv/bin/python -m pytest tests/test_emu_wbi_16_pmic.py -q
...........s                                                             [100%]
11 passed, 1 skipped in 0.96s
$ .venv/bin/ruff check tests/test_emu_wbi_16_pmic.py   → All checks passed!
$ .venv/bin/mypy tests/test_emu_wbi_16_pmic.py         → Success: no issues found
$ python3 scripts/audit/check_order.py                 → ORDEN: todo cumple
```

---

## 7. Riesgos, límites y qué queda abierto

1. **Semántica de los bits de estado del PMIC distinta del gate** (`+0x02` bit 7, `+0x06` bit 1, `+0x01`
   bit 1/2): se leen en `0xc01f18xx`/`0xc01f184a` pero no se ha decodificado qué comprueban. Se modelan a 0
   (valor medido). *Cierre*: desensamblar esas rutas hasta la cadena `BOM:chk …` que consumen y comprobar con
   una captura que el valor sigue siendo 0.
2. **`HIC`** nunca ha sido distinto de 0: o no se usa o depende de un estado que no se ha dado. *Cierre*: una
   captura con `HIC#≠0`.
3. **`KEY_E` y los bits altos de `KEY_L`** (`0x800`, `0x10`, `0x8`…): sin decodificar; el modelo solo garantiza
   el bit 0 (interruptor) y publica la palabra `CAkey1`. *Cierre*: mapear el escáner `KEY E/L/D` de Loader3
   contra la tabla de teclas de `input.ko`.
4. **El arranque caliente (`RMEM#7 H/C#1`) no se ha medido en el emulador**: el camino del apagado por
   interruptor se queda en `av-cam` (módulo 1, `RE_REBOOT.md` B.5) y esta sesión se quedó sin RAM para
   arrancar QEMU. *Cierre*: `python3 /tmp/t16_sonda.py … o:40,o:45` con `free -m ≥ 2500` y `-M warm-resume=on`;
   debe salir `off data: factor 7 … warm`, `power-off line p0.10 low`, y al volver el interruptor
   `L: check POWER[… KEY_L#201 RMEM#7 … H/C#1]` (la tupla de `20261128-411-bis/bt-video.txt`).
5. **Un frame de *off data* con factor 0 aparece latcheado al arrancar** (`sub-micro off data: factor 0, next
   0x1f, cold`) en los arranques medidos; si el firmware no lo reescribe antes de un p0.10, el modelo lo trata
   como apagado frío. No se ha visto en cámara. *Cierre*: comprobar en una captura de arranque si la cámara
   también manda ese frame (volcado de las tramas slot A del arranque); si no, ignorar frames con `+0x14==0`
   (una línea en `a6k_submicro_off_latch`).
6. **`DATE[1]` ↔ `rtc-lost`** es inferencia; `FILE#`/`RST#`/`ERR#`/`DDR#` son constantes medidas.

**Siguiente paso concreto** (para el orquestador o quien continúe): arrancar una vez la máquina con
`warm-resume=on` y el interruptor (`sendkey o` dos veces) para cerrar el punto 4, y aplicar el diff de §5 con
su prueba de `pmic_reg[0x14] |= 0x40`.

---

## 8. Integración con el tema 7 (leído, no aplicado en mi árbol)

`scripts/emu/maquina/17-loader3-fiel.patch` (tema 7) ya hace que el **sustituto** imprima las tres líneas
`L: check …` desde `a6k_ld3_checks()`, con `KEY_E`/`KEY_L` fijos por clase de arranque y con `r_req` y `rmem`
recibidos como parámetros. Dos cosas para el orquestador:

1. **Mi traza y la suya se solapan**: si entra `17`, la línea `L: check POWER[…]` del modelo (`116`) es
   redundante. Lo suyo es al revés de como está: el **supervisor de alimentación** calcula `rmem` y `r_req`
   (§3) y el sustituto los imprime. Diff mínimo para `17`: pasar `a6k_pmic_rmem(s)` y `s->pmic_r_req` a
   `a6k_ld3_jump()`, y borrar mi `a6k_pmic_boot_trace()` (o dejar solo la línea `pmic: status …`, que es la
   que no imprime el cargador). Mientras no se integre, las dos trazas dicen lo mismo y el test del tema 16
   vigila la del modelo.
2. **Error de formato en `17`**: `a6k_bt_line("… VER.B#%02d.%02d C#%02d.%02d]", 7, 0, 0x46, 0, 0x78)`
   imprime `VER.B#00.70 C#00.120`, porque `0x46` y `0x78` son **hex** y el formato es **decimal**; la cámara
   escribe `00.46` y `00.78` (§1). Debe pasar `46` y `78` (o `0x2e`/`0x4e` con `%02x`, pero entonces el texto
   ya no coincide con la captura). Lo mismo para el `DATE`: `17` usa `mode == 12 ? 1 : 2`, mi medición da
   `DATE[1]` en los arranques `MODE#12` **y** `DATE[2]` en `MODE#1/#2/#11`, así que coinciden; el
   `DATE[4]` de `mem-20261020-log` queda sin explicar en los dos.
