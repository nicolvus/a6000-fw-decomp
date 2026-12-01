# Tema 50 — Hacer que av-cam publique la temperatura de caja (la pieza que faltaba)

| | |
|---|---|
| Caso | EMU-WBI-100 / CAM-418 · emulador G22 bajo QEMU + estático, **sin cámara** |
| Fecha | 01-12-2026 |
| Estado | **CERRADO CON LÍMITE**: la cadena de publicación funciona y el emulador **reproduce el `add_off_factor: 0x13`** de la cámara 4.20. Falta fijar el código de caja que la cámara medía (necesita volcado en vivo) |
| Parches | ninguno nuevo: el modelo que faltaba **ya existía** (`13-termicos`, propiedad `thermal-codes`) |
| Árbol | `$HOME/.cache/a6000-emu/ag50` (copia COW de `completo`) |
| Evidencia | `~/.cache/a6000-emu/ag50/t50/{a1,c1,d1,e1,e2,e3,e4,e5}/` (anillos `bt.txt`, `klog.txt`, `plugin.log`) |
| Test | `tests/test_emu_wbi_50_publicacion_avcam.py` (5 casos, en verde) |
| Cámara | **no se ha tocado**; sin commits |

Etiquetas: **MEDIDO** (ejecutado o leído, con ruta) · **VERIFICADO EN BYTES** · **INFERENCIA** · **HIPÓTESIS**.

---

## 0. Respuesta corta

1. **Quién publica**: en `av-cam.bin` el bloque `{validez, 00, código u16}` de 4 B sale del objeto del
   módulo LC (`+0x70`/`+0x72`) y lo publica **`0x4398CA74`** con el id **`0x2802DF`** por el carril de
   servicio del ORIL (`0x435612EC` = `blx [[g]+0x14][+0x1F4]`). Lo rellena **`0x43B5CC3A`**, y el código
   de caja lo decodifica **`0x43989EC8`** de la trama del sub-micro: `code = trama[0x3B]<<8 | trama[0x3A]`.
   El consumidor es `upm.ko`, que tiene `0x2802DF → .data+0x346` en su tabla de clientes. **VERIFICADO EN BYTES**.
2. **Por qué no publicaba**: no faltaba la tarea ni la cola — **faltaba el valor**. El emulador
   reproduce la trama capturada, cuyo termistor de caja vale **637** (frío) ⇒ nivel 2 ⇒ ningún factor.
   Con un código caliente (≤ ~200 medido, ver §3) **sale el `0x13`** con el mismo código de av-cam y
   el mismo upm. La publicación sí ocurre: lo que fallaba era la **sonda** del 142, no la cadena.
3. **Modelo**: no hace falta ninguno nuevo. `13-termicos` ya escribe ese código (`thermal-codes`,
   `out[0x3a]`/`out[0x3b]`); lo que falta es **saber qué código daba el sub-micro de la cámara** en el
   reanudado que falla (no está en ninguna captura: la trama sellada es de una cámara apagándose).

## 1. La cadena, en bytes

| pieza | VA / offset | qué hace | etiqueta |
|---|---|---|---|
| decodificador | `av-cam.bin` `0x43989EC8` | `r3 = (src[0x2A]<<8) \| src[0x29]` → `obj[0x70]`, `obj[0x72]=1`. `src = trama+0x11` (tema 39) ⇒ **`trama+0x3A`/`0x3B`** = termistor de caja del *slot A* | VERIFICADO EN BYTES (`08b5 90f82a20 90f82930 43ea0223 a1f87030 0123 81f87230`) |
| formateador | `0x43B5CC3A` | `payload[0]=obj[0x72]`, `payload[2..3]=obj[0x70]` ⇒ `{validez, 00, código}` | VERIFICADO EN BYTES (`10b5 0446 … 90f87230 2370 b0f87000 6080 10bd`) |
| publicador | `0x4398CA74` | cerrojo, `0x43B5CC3A`, suelta y `b.w 0x435612EC` con `r0`=`0x2802DF`, `r1`=bloque | VERIFICADO EN BYTES (literal `df 02 28 00` en `0x4398CA98`) |
| carril ORIL | `0x435612EC` | `ldr r3,[r3,#0x14]; ldr.w r3,[r3,#0x1F4]; blx r3` (publicar) | VERIFICADO EN BYTES |
| cliente | `upm.ko` fichero `0x81A8`..`0x81B4` | tabla `{0x2802DF, 0x346}`, `{0x2803C5, 0x34A}` | VERIFICADO EN BYTES |
| hermano | `0x43989F08` + literal `0x43989FAC`=`0x2802E0` | busca el servicio `0x2802E0` (`[[g]+0x14][+0x1CC]`) y copia el bloque a un global | VERIFICADO EN BYTES |

**No hay llamantes estáticos** del publicador: es una entrada de tabla (probada en `0x440217DC` como
`0x4398CA75`), así que sólo se puede medir en ejecución.

## 2. Qué se ejecuta de verdad en el emulador (MEDIDO, plugin `a6ktrace`)

Corridas `a1`/`c1`/`d1` sobre la NAND 4.20 (`n420.nand`, la del tema 45/47), `-plugin liba6ktrace.so`:

| sonda | golpes | tarea |
|---|---|---|
| `0x43989EC8` (decodificador de caja) | **1 120** | `liro-kliro_48` |
| `0x43989F08` (busca el servicio `0x2802E0`) | **15** | `liro-kliro_*` |
| `0x435611F0` (`[+0x1CC]`, buscar servidor) | **11 383** | idem |
| `0x4398CA9C` (hermano en la misma tabla) | **16 167** | idem |
| **`0x4398CA74` (publicador `0x2802DF`)** | **0** | — |
| **`0x43B5CC3A` (bloque publicado)** | **0** | — |

⇒ **av-cam corre, decodifica y habla el carril de servicios, pero el publicador no se ejecuta en las
~3,5 s de invitado que alcanzan esas corridas** (con plugin el reloj va ~50× más lento; `ACT_ALL` está
en 4,53 s). Límite declarado: no he podido fechar el publicador *después* de `ACT_ALL` con esta técnica.

## 3. El A/B que sí cierra el tema (MEDIDO, binario de `ag49`, sin plugin)

Misma NAND 4.20, `A6K_TERMICA_INST=1`, 50 s. El código de caja del *slot A* se fija por QMP
(`qom-set /machine thermal-codes`), que es el modelo térmico del parche 13:

| corrida | `thermal-codes` | `LC start.` | `add_off_factor: 0x13` | `ACT_ALL` | `0x1d` |
|---|---|---|---|---|---|
| `e2` | `-1` (**trama capturada ⇒ 637**) | 4.ª línea del ciclo 2 | **no** | sí | no |
| `e1` | `0` | sí | **SÍ** (`EV OFF add_off_factor: 0x13`) | sí | **sí** |
| `e4` | `200` | sí | **SÍ** | sí | sí |
| `e3` | `424` | sí | **no** | sí | no |
| `e5` | `0` sobre **4.11** (`n411wbi.nand`) | — no arranca: `LD3_E:Sync Ierr`, salida 1 — | — | — | — |

`e1` reproduce la firma completa de CAM-418 en el anillo `boottime`: `LC start.` → `add_off_factor:
0x13` → `IM_RES_CMP -> ACT_ALL` → `add_off_factor: 0x1d` (= 29, térmico de media) → suspensión.

**INFERENCIA (fuerte)**: el `0x13` sólo puede salir de `k_upm_apicb_heat_alert_self_get` (`upm.ko+0x71C`,
tema 36) con `kind==1` (caja) y nivel de alerta; `kind==1` lo pone `upm_copy_heat_alert_box`, y la caja
sólo entra por `.data+0x346`, que sólo escribe el mensaje `0x2802DF`. Como la **única** variable entre
`e2` y `e1` es el código de la trama, **la publicación de av-cam se está produciendo**: lo que no la veía
era la sonda del parche `142`, que se queda con una base de `upm` obsoleta y sigue leyendo el valor
sellado (`EV TEMP_PUB: code=637` en `e1`, `e3`, `e4` aunque el factor salga).

## 4. Correcciones a los informes previos

* **Tema 38** («no hay ninguna publicación de `0x2802DF`/`0x2802E0` tras reanudar») **no se sostiene**:
  el valor sellado que leyó su sonda es compatible con que la sonda apunte a la copia sellada de
  `upm.data`; el A/B de §3 prueba que la publicación ocurre y decide el nivel.
* Su cota «**≤424 → nivel 5**» **no se confirma**: con `424` **no** sale el factor y con `200` sí.
  La cota medida es `200 ≤ umbral < 424`; el umbral exacto depende de la referencia que `upm` resta
  (`upm.ko+0x6928: rsb r3, r3, r0`), no del código crudo. **No doy un número**: sería inventado.
* Tema 47 se confirma: `LC start.` sigue cayendo **antes** de `ACT_ALL` en el emulador y **después**
  (+1 474 ms) en la cámara; es un desfase de fase, no de existencia, y **no** impide la publicación.

## 5. Límites (lo que este informe no prueba)

* El código de caja que el sub-micro de la cámara daba en el reanudado que falla **no está en ninguna
  captura**: la trama sellada viene de una cámara apagándose (637, frío). Los valores `0`/`200` salen
  de la cota del tema 38, no de una lectura.
* **No he podido correr la 4.11**: `n411wbi.nand` ni pasa de Loader3 en mi árbol (mismo bloqueo que el
  tema 45 §5). El «con la 4.11 no debe aparecer» queda apoyado en el tema 42/43 (la 4.11 no imprime
  `LC start.` ni re-entra en el init del LC) y **no** en una corrida mía.
* Las corridas con plugin no llegan a `ACT_ALL`: el publicador está medido «no ejecutado» sólo hasta
  ~3,5 s de invitado.
* El umbral térmico exacto y la forma de la comparación (`upm_calc_heat_alert_box`) no están decompilados.

## 6. Pendientes nuevos (no edito `docs/PENDIENTES.md`: los abre el orquestador)

* **T50-1** — *fijar en la cámara el código de caja del slot A durante el reanudado que falla*
  (volcado en vivo del sub-micro o de `upm.data+0x346` en `ACT_ALL+1,5 s`). Cierre: un número, no una
  cota, y `thermal-codes=<ese número>` reproduce el `0x13` en el emulador.
* **T50-2** — *sonda 142: localizador de `upm.data` obsoleto*. Cierre: en una corrida con el `0x13`,
  `EV TEMP_PUB` debe mostrar el código publicado (hoy muestra el sellado 637) y `EV TEMP_LVL` el nivel
  que decide el factor. Reproducción: `e1` vs `e2` de §3.
* **T50-3** — *fase*: `LC start.` en el emulador va 1,7 s **antes** de `ACT_ALL`; en la cámara 1,47 s
  **después**. Es el resto del tema 47/48 y no bloquea la publicación.

## 7. Cómo se reproduce

```sh
export A6000_COMPLETO=$HOME/.cache/a6000-emu/ag50
# binario con la pila 121..142 (el de completo es del 30-11 y no trae 139/142)
A6K_QEMU=$HOME/.cache/a6000-emu/ag49/a6000-qemu/qemu/build/qemu-system-arm \
A6K_TERMICA_INST=1 nice -n 10 .venv/bin/python /tmp/t50/run50c.py \
  ~/.cache/a6000-emu/ag50/t50/n420.nand <salida> 50 0,-1     # → add_off_factor: 0x13
#   con "-1,-1" (trama capturada, 637) → ningún add_off_factor
grep -n 'LC start\|add_off_factor\|ACT_ALL' <salida>/bt.txt
.venv/bin/python -m pytest tests/test_emu_wbi_50_publicacion_avcam.py -q      # 5 passed
```

`run50c.py` (efímero, fuera del repo; el orquestador decide si lo integra): `Sesion` de
`scripts/emu/completa.py` + `qom-set /machine thermal-codes` por el socket QMP.

```python
# run50c.py NAND CARPETA SEGUNDOS "BOX,BATT"
import json, os, subprocess, sys, time, socket
from pathlib import Path
R = Path("/home/nicolas/Documents/a6000/sony-a6000-electronic-shutter")
sys.path[:0] = [str(R/"scripts"), str(R/"scripts/emu"), str(R/"scripts/wbi")]
os.environ["A6000_COMPLETO"] = str(Path.home()/".cache/a6000-emu/ag50")
os.environ["A6K_QEMU"] = str(Path.home()/".cache/a6000-emu/ag49/a6000-qemu/qemu/build/qemu-system-arm")
from completa import Sesion
nand, out, seg, codes = Path(sys.argv[1]), Path(sys.argv[2]), int(sys.argv[3]), sys.argv[4]
out.mkdir(parents=True, exist_ok=True)
copia = out/"run.nand"
if not copia.exists():
    subprocess.run(["cp", "--reflink=auto", str(nand), str(copia)], check=True)
s = Sesion(copia, out/"vm")
c = socket.socket(socket.AF_UNIX); c.connect(str(s.qmp)); f = c.makefile("rwb"); f.readline()
for cmd in ({"execute": "qmp_capabilities"},
            {"execute": "qom-set", "arguments": {"path": "/machine",
             "property": "thermal-codes", "value": codes}}):
    f.write((json.dumps(cmd) + "\n").encode()); f.flush(); f.readline()
try:
    t0 = time.time()
    while time.time() - t0 < seg and s.vivo():
        time.sleep(2)
    from diff_boottime import volcar
    volcar(out, s.sock)
finally:
    s.para()                      # cierra por el monitor: sin QEMU huérfano
```

Un solo QEMU, `nice -n 10`, `free -m` ≥ 2 500 antes de arrancar y muerte por PID al acabar.
