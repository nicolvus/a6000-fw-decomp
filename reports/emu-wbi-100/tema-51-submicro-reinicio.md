# Tema 51 — El sub-micro se reinicia con la reanudación: modelarlo y cerrar el criterio 1

| | |
|---|---|
| Caso | EMU-WBI-100 / CAM-418 · emulador G22 bajo QEMU + estático, **sin cámara** |
| Fecha | 01-12-2026 |
| Estado | **PARCIAL-CERRADO**: el modelo queda derivado del sellado y **la 4.20 reproduce la cadena completa** (`0x13` → `by check` → `0x1d` → `SUS_ERROR`) con la trama sellada (637). La 4.11 **también** la reproduce en el emulador, y la causa está medida: el emulador re-entra en el LC con las dos WBI y la cámara no (§5) |
| Parche | `scripts/emu/maquina/experimental/151-submicro-reinicio.patch` (nuevo; **fuera de `orden.txt`** hasta que el integrador añada su línea — con el parche dentro y sin línea, `montar.sh` aborta) |
| Test | `tests/test_emu_wbi_51_submicro_reinicio.py` (5 estáticos en verde; el opt-in con QEMU, `5 passed + 1 xfailed` = la 4.20 sí y la 4.11 también, que es `T51-1`) |
| Árbol | `$HOME/.cache/a6000-emu/ag51` (copia COW de `completo`; pila de `orden.txt` + 151, `ninja -j2`; un QEMU a la vez, muerto por PID desde `Sesion.para()`) |
| Evidencia | `$HOME/.cache/a6000-emu/ag51/t51/{r420b,r420c,r420e,r420f,r411}/{bt.bin,bt.txt,vm/qemu.log}` |
| Cámara | **no se ha tocado**; sin commits, sin `docs/PENDIENTES.md`, sin `tablero.md` |

Etiquetas: **MEDIDO** (ejecutado en el emulador o leído en una captura real, con ruta y línea) ·
**VERIFICADO EN BYTES** · **INFERENCIA** (se deduce del código, se dice de dónde) · **HIPÓTESIS**.

---

## 0. Respuesta corta

1. **Qué sobrevive a un `RMEM#0`** (§1): sobrevive el **contenido de la NAND** (la WBI) y por tanto
   todo lo que la imagen lleva en DDR —incluidas las dos tramas del sub-micro tal como las dejó la
   sesión anterior (caja `637`)—; **no** sobrevive la alimentación del propio sub-micro, que es el
   chip que quita la luz al SoC (`RE_REBOOT.md` §1.4) y al que un apagado frío (tipo 28, `+0x1B`
   bit 0 = 0) deja sin suministro — el modelo de la placa ya lo dice así
   (`sony_a6000.c`, `a6k_power_off`: «*type 28 … the micro forgets the off data*», tema 16).
2. **El estado que falta** es uno: al volver, el micro **aún no ha medido**, así que su primera
   trama lleva los dos campos del termistor a cero (caja `+0x3A/+0x3B`, batería `+0x3E`). Con caja 0
   `upm_calc_heat_alert_box` da nivel **5** y `k_upm_apicb_heat_alert_self_get` añade **19**
   (`0x13`); con la trama sellada (637) da nivel 2 y no añade nada. El emulador servía la trama
   rellena **desde el primer intercambio**, y eso es lo que el parche `151` corrige.
3. **MEDIDO, 4.20 sellada en el PC** (`arnes/bt420/e.nand`): con `151` sale la cadena completa de
   CAM-418 (`LC start.` → `add_off_factor: 0x13` → `ACT_ALL` → `by check: 0x1` → `0x1d` →
   `SUS_ERROR`). Sin `151` no sale (§3).
4. **MEDIDO, 4.11** (`arnes/rtc411/escalera.nand`): **también** sale. El motivo no es el modelo
   sino la fase del invitado: el emulador imprime `LC start.` **con las dos WBI** (4.20: 3 250,0 ms;
   4.11: 3 361,0 ms) y la cámara 4.11 **no lo imprime nunca** (§5, medido en su anillo). Es el
   pendiente `AV-CAM-START`, no una pieza del sub-micro.
5. **Valor real de caja en la cámara en ese instante** (§6): **no leído** (no hay volcado de RAM de
   ese arranque). Lo que se deduce, con fuente: `0 ≤ código ≤ 401` y el candidato único no
   arbitrario es **0** (campo sin medir), que es además el único que la trama de fábrica puede dar
   al arrancar sin termistor; 637 queda excluido por el propio `0x13`.

---

## 1. Qué sobrevive a un `RMEM#0` (derivación, sin cámara)

**MEDIDO en las dos capturas que fallan y en la que no falla**: la línea del cargador dice
`L: check POWER[... RMEM#0 ...]` en las tres —
`analysis/camera-dumps/20261130-420-instalacion/lectura/0001-211628/bt.txt:5` (2 801,9 ms),
`…/20261128-reanudacion-normal/boottime.txt:5` (2 641,2 ms) y `…/20261130-419-reflash`. Es decir:
**la RAM se perdió en las dos WBI**, la reanudación es un arranque desde NAND en las dos, y la
diferencia 4.20/4.11 **no** es el estado de energía.

| pieza | ¿viaja en la DDR sellada? | consecuencia |
|---|---|---|
| imagen del kernel, `/usr`, montones, **buffers de av-cam** (`RXbuf` = las dos tramas) | **sí** (es la WBI) | al reanudar, el invitado encuentra la trama de la sesión anterior: caja 637 |
| registros MMIO de los periféricos del SoC (SIO incluido) | no | el SoC vuelve con todo reiniciado; el enlace se re-inicializa en el invitado |
| **RAM del sub-micro** (su trama viva) | no, y no es DDR | un apagado frío le quita el suministro (`a6k_power_off`, tema 16) ⇒ **vuelve sin medir** |

**INFERENCIA (firme)**: el sub-micro *es* quien quita la luz (`RE_REBOOT.md` §1.4, «*The sub-micro
removes power*»), así que la misma orden que apaga al SoC lo deja a él sin suministro en un frío;
el propio modelo de la placa ya lo explota para el *off data*. Su primera trama de la sesión no
puede traer una medida que aún no ha tomado.

**Lo que el emulador hacía**: `a6k_submicro_slot_a` copiaba `submicro_frames` (la trama de la WBI,
caja **637**) en **todos** los intercambios, desde el primero. De ahí que upm leyera siempre 637 →
nivel 2 → ningún factor, con las dos WBI. **MEDIDO**: `t51/r420b` (sin modelo útil) y el A/B del
tema 50 (`e2` = `thermal-codes=-1`).

---

## 2. El modelo — `151-submicro-reinicio.patch` (`hw/arm/sony_a6000.c`, 3 hunks)

* Se arma **solo** en el camino `!s->ddr_keep` de `a6k_wbi_boot`, es decir con `RMEM#0`; con
  `RMEM#27` (DDR retenida, `OFF_BY_BIS`) no hace nada. **No** hay propiedad, ni `getenv`, ni opción
  de máquina: el estado se deriva del arranque.
* Durante **un ciclo de medida** (500 ms desde el primer intercambio de la sesión) la respuesta
  *slot A* lleva `out[0x3A]=out[0x3B]=0` y `out[0x3E]=0`; el CRC lo recalcula el llamante como
  siempre. Después, la trama es la de siempre (replay de la WBI o `thermal-codes=`).
* **Solo** esos tres bytes: el reloj (`+0x07…`), las llaves (`+0x1C/+0x1D`) y los conmutadores de
  ranura (`+0x02`) son estado que el micro tiene desde el primer instante y no se tocan (si se
  pusieran a cero, `input.ko` vería la palanca pulsada). No se sintetiza ningún otro byte.
* Dos líneas `info_report` fechan el arranque y el fin del ciclo (van a `qemu.log`, donde no se
  pierden; las del anillo `boottime` de ese instante las pisa el invitado).

**De dónde sale la ventana**: la cámara la acota por los dos lados. Abierta: `add_off_factor: 0x13`
llega **36,13 ms** después de `LC start.` (4 926,595 → 4 962,722 ms). Cerrada: en las cuatro
reanudaciones de esa captura el `0x13` aparece **una vez por ciclo** y el nivel vuelve a 2 antes de
la siguiente decisión (después solo hay `0x1d`). 500 ms está dentro de la cota y cubre, con holgura
×3, la latencia medida del emulador (§3: `0x13` a **+159 ms** de `LC start.`, contra +36 ms en la
cámara — desfase de fase conocido, tema 47/49). **HIPÓTESIS**: el ciclo real de medida del micro
está entre esos 36 ms y ~1,5 s; `T51-2` (§8) lo fija con un volcado en vivo.

**Por qué no es más permisivo que la cámara**: no inventa bytes (reusa la trama), no adelanta
ninguna marca del invitado y no crea estado que la cámara no tenga: la cámara *sí* publica un
código que solo puede ser ≤ 401 en ese instante (si no, no habría `0x13`), y eso es exactamente lo
que el modelo reproduce.

**Por qué el ancla es el primer intercambio y no el reset**: el enlace lo arranca el módulo LC de
av-cam, y `LC start.` es su marca de entrada, así que el primer *slot A* de la sesión es
necesariamente el de ese arranque (no hay otro: hasta que el LC no se inicia no hay quien mande el
paquete de tarea 48). En el emulador cae justo detrás: `LC start.` 3 339,1 ms de invitado en
`r420b` y primer intercambio a 7 699 ms de reloj de máquina, que con el desfase de relojes de ese
arranque (≈ 4 250 ms) da **≈ +110 ms**; la cadencia medida es de **~33 ms** por ciclo — **INFERENCIA**
(el desfase entre los dos relojes no es medible directamente, tema 41 §1.3). Un ancla en el reset daría la ventana
mucho antes de `LC start.` en la cámara (que lo hace a `ACT_ALL`+1 474 ms) y no explicaría su `0x13`.

---

## 3. Tabla — dos WBI × cinco instantes (MEDIDO)

Reloj de invitado en ms (anillo `boottime`); el del emulador y el de la cámara **no comparten
base** (tema 41 §1.3), así que los deltas se leen dentro de cada columna.

| # | instante | **cámara 4.20** `…420-instalacion/…/bt.bin` | **emulador 4.20 + 151** `t51/r420f` | **cámara 4.11** `…reanudacion-normal/bt-0.bin` | **emulador 4.11 + 151** `t51/r411` |
|---|---|---|---|---|---|
| 1 | estado de energía | `L: check POWER[… RMEM#0 …]` 2 801,9 | `LD3: Load Image WBI1 MODE#11 (RMEM lost)` + `RMEM#0` | `L: check POWER[… RMEM#0 …]` 2 641,2 | `LD3: Load Image WBI1 MODE#11 (RMEM lost)` + `RMEM#0` |
| 2 | primer *slot A* de la sesión | **no instrumentado** (INFERENCIA: al re-iniciar el LC) | sí: 1.er intercambio → trama **sin medida** (caja 0), ciclo de 500 ms | **no** (no hay LC) | sí: idem |
| 3 | `LC start.` | 4 926,595 | 3 250,003 | **no existe** | **3 360,980** |
| 4 | `add_off_factor: 0x13` | **4 962,722** (+36,13) | **3 408,990** (+158,99) | **no** | **3 509,637** (+148,66) |
| 5 | cola del apagado | `ACT_ALL` 3 452,6 · `APP_ON` 4 966,2 · `by check: 0x1` 4 966,6 · `0x1d` 5 790,3 · `SUS_ERROR` 5 790,3 | `ACT_ALL` 4 193,5 · `APP_ON` 5 291,6 · `by check: 0x1` 5 294,3 · `0x1d` 6 211,1 · `SUS_ERROR` 6 211,2 | `ACT_ALL` 5 627,2 · `APP_ON` 15 043,8 · `0x7` 15 827,4 · **sin** `0x13`/`0x1d`/`SUS_ERROR` | `ACT_ALL` 4 277,4 · `APP_ON` 4 694,2 · `by check: 0x1` 4 712,7 · `0x1d` 5 651,0 · `SUS_ERROR` 5 651,1 |

**A/B del propio modelo** (mismo WBI, misma NAND, mismo binario; la única variable es la ventana):

| corrida | qué cambia | `0x13` | `0x1d`/`SUS_ERROR` |
|---|---|---|---|
| `r420e` | `qom-set /machine thermal-codes=0` (referencia: código 0 **siempre**, como el `e1` del tema 50) | sí, +152,8 ms tras `LC start.` | sí (6 338,8) |
| `r420f` | **151**, trama sellada (637) salvo el primer ciclo de medida | **sí**, +159,0 ms | **sí** (6 211,1) |
| `r420b`,`r420c` | la misma idea con **1 solo** intercambio sin medir (versión previa del modelo) | **no** | no |
| — | sin modelo alguno: el control es el `e2` del tema 50 (`thermal-codes=-1` → 637 en todos los intercambios) | no | no |

⇒ el modelo con un solo intercambio **no basta**: la decisión térmica del emulador llega ~150 ms
después de `LC start.` y una ventana de 33 ms se pierde. Con el ciclo de 500 ms sí llega, y el
`0x13` sale **una sola vez** por ciclo, como en la cámara.

---

## 4. Veredicto del criterio 1

* **4.20 reproduce**: sí, con la trama sellada (637) y sin tocar `thermal-codes`. La cadena es la
  de CAM-418, completa, y el valor que la provoca es el que el modelo deriva (caja 0), **no** un
  número elegido para que salga.
* **4.11 no reproduce**: **no conseguido en el emulador, y la causa está medida** (§5). La
  inmunidad de la cámara no depende del sub-micro: depende de que su 4.11 **no re-inicia el LC**
  (`LC start.` = 0 apariciones en `boottime.txt`, con `ACT_ALL` y `APP_ON` presentes y un `0x7` de
  tecla a 15 827 ms). Sin LC no hay quien decodifique/publica al reanudar y el `637` sellado nunca
  llega a upm como valor nuevo.
* Es decir: el modelo del sub-micro queda **cerrado y es necesario** (sin él, la 4.20 no reproduce);
  lo que falta para el criterio 1 completo es la **fase del invitado**, que es de otro tema.

---

## 5. Por qué la 4.11 también reproduce en el emulador (la investigación que pide el encargo)

Descartadas, con medida:

| hipótesis | resultado |
|---|---|
| «la tarea Liro Start (id 0x41) no se despacha en la 4.11» | **no se puede afirmar**: en el emulador la 4.11 **sí** imprime `LC start.` (3 360,98) y su cadena sale igual. En la cámara la fila id 0x41 no corre (tema 49 §4), pero el emulador la despacha |
| «el frame ya es válido en la 4.11» | **no**: el modelo lo invalida en las dos (mismo `RMEM#0`, mismo camino `!ddr_keep`), y la 4.11 publica 0 igual que la 4.20 |
| «no hay `LC start.`» | **es lo que pasa en la cámara** (`boottime.txt` de la 4.11: 0 marcas) y **lo que no pasa en el emulador** (1 marca) |
| «la 4.11 no arranca en el emulador» (tema 50 §5, `n411wbi.nand`) | **superado**: `arnes/rtc411/escalera.nand` (4.11 sellada en el emulador por escalera) reanuda a `APP_ON` y es la que usa esta tabla |

**MEDIDO**: el emulador re-entra en el LC con las dos WBI; la cámara, solo con la 4.20. Es el mismo
desfase de despacho de av-cam que persiguen los temas 47/48/49 (`AV-CAM-START`, `H48-1`), y **no**
una pieza del sub-micro. Consecuencia práctica: mientras el emulador despierte el LC en la 4.11,
**cualquier** modelo fiel del sub-micro hará que la 4.11 falle en el emulador y no en la cámara.

---

## 6. El valor real de caja de la cámara en ese instante (lo que se deduce y de dónde sale)

* **No leído**: ninguna captura tiene un volcado de RAM del arranque que falla; la trama sellada es
  de una cámara apagándose (637) y el `0x13` es la única huella del valor vivo.
* **Rango, por el código de `upm`** (VERIFICADO EN BYTES, tema 03 §2.1/§2.3): con el juego de
  umbrales de la cámara (entra ≤ `0x1A0` = 416, sale > `0x1A8` = 424; tercer par `0x191` = 401) el
  nivel 5 exige **`t ≤ 401`**, y el 19 solo sale con nivel ≥ 3 y `kind == 1` (caja). El test del
  tema fija esa tabla (`test_el_valor_sellado_no_puede_dar_nivel_5`), y la cota medida en el
  emulador (`200` sí, `424` no) encaja.
* **Candidato único no arbitrario: 0.** Es lo que lee un campo que aún no tiene medida (y lo que el
  modelo escribe); `0xffff` quedaría filtrado por `sxth/cmn #-1` y daría nivel 1, sin factor
  (tema 03 §5), así que la cámara **no** publicó «sin dato». **INFERENCIA**, no medida.
* Para cerrarlo de verdad hace falta el volcado en vivo (SWD) de `upm.ko:.data+0x346/+0x390` en
  `ACT_ALL`+1,5 s de una reanudación **que falle** — es la fila `T50-1`, que sigue abierta y **no**
  se toca desde aquí.

---

## 7. Cómo se reproduce

```sh
export A6000_COMPLETO=$HOME/.cache/a6000-emu/ag51
python3 scripts/emu/completa.py montar            # pila de orden.txt (151 va aparte, ver abajo)
cd $A6000_COMPLETO/a6000-qemu && patch -p1 --fuzz=0 -s \
  -i <repo>/scripts/emu/maquina/experimental/151-submicro-reinicio.patch
cd qemu/build && NINJAFLAGS=-j2 ninja qemu-system-arm

# 4.20 (reproduce) y 4.11 (reproduce por la fase del LC, §5)
nice -n 10 .venv/bin/python /tmp/t51/run51.py \
  $A6000_COMPLETO/arnes/bt420/e.nand  $A6000_COMPLETO/t51/r420f 55
nice -n 10 .venv/bin/python /tmp/t51/run51.py \
  $A6000_COMPLETO/arnes/rtc411/escalera.nand $A6000_COMPLETO/t51/r411 55
# A/B: T51_THERMAL=0 en el entorno y el runner hace `qom-set /machine thermal-codes 0`
grep 'sub-micro\|LD3: Load' t51/r420f/vm/qemu.log      # el modelo y sus dos fechas
# anillo: LC start / add_off_factor / by check / SUS_ERROR  (parser de 0x48 B en el informe)
.venv/bin/python -m pytest tests/test_emu_wbi_51_submicro_reinicio.py -q          # 5 passed, 1 skip
A6000_EMU_T51=1 A6000_EMU_NAND_420=… A6000_EMU_NAND_411=… \
  .venv/bin/python -m pytest tests/test_emu_wbi_51_submicro_reinicio.py -q       # 5 passed, 1 xfail
```

`run51.py` es efímero (fuera del repo): `Sesion` de `completa.py` + `diff_boottime.volcar`, con
`qom-set /machine thermal-codes` opcional por QMP para el A/B. Un QEMU, `nice -n 10`, `free -m`
≥ 2 500 MB antes de arrancar y muerte por PID (la hace `Sesion.para()`).

---

## 8. Límites y pendientes nuevos (no edito `docs/PENDIENTES.md`: los abre el orquestador)

1. **No hay medida de la cámara en el instante 2**: la tabla de §3 lo deja como INFERENCIA.
2. **La ventana de 500 ms es una cota, no una lectura** (`T51-2`): fijarla con el volcado en vivo
   del ciclo de medida del micro. Cierre: un número medido y `thermal-codes` sin usar.
3. **`T51-1` — el emulador despierta el LC con la 4.11 y la cámara no.** Cierre: una corrida con la
   4.11 en la que el anillo **no** traiga `LC start.` (y la 4.20 sí, a `ACT_ALL`+1,4 s). Es la
   pieza que falta para el criterio 1 completo; hoy el modelo fiel hace fallar a las dos.
4. **`T51-3` — fechas del anillo perdidas al principio**: las líneas que el modelo escribe en
   `boottime` durante el primer intercambio no llegan al volcado (se pierden con la reescritura del
   anillo del invitado); por eso el modelo fecha por `qemu.log`. Cierre: las dos líneas del modelo
   en `bt.txt`, con el mismo reloj que `LC start.`.
5. El parche toca **un** fichero (`hw/arm/sony_a6000.c`) y aplica limpio con `patch -p1 --fuzz=0`
   sobre la pila de `orden.txt` (comprobado; reaplicado da el fichero probado byte a byte). Su
   línea en `orden.txt` la pone el integrador: va **después del 142** (usa `a6k_wbi_boot` tal como
   queda tras el 134).
6. Sin commits; `docs/PENDIENTES.md`, `tablero.md`, `orden.txt`, `knowledge/*` y `docs/STATE.md`
   intactos.

## 9. Ficheros

| Fichero | Qué |
|---|---|
| `reports/emu-wbi-100/tema-51-submicro-reinicio.md` | este informe |
| `scripts/emu/maquina/experimental/151-submicro-reinicio.patch` | modelo del sub-micro al reanudar (nuevo) |
| `tests/test_emu_wbi_51_submicro_reinicio.py` | 6 comprobaciones estáticas + 1 opt-in con QEMU |
| `$HOME/.cache/a6000-emu/ag51/t51/{r420b,r420c,r420e,r420f,r411}/` | anillos, `bt.txt`, `qemu.log` de las cinco corridas |
