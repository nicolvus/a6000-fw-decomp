# Tema 53 — ¿La captura de la 4.11 terminó antes de la fase LC?

| | |
|---|---|
| Caso | EMU-WBI-100 / CAM-418 · estático sobre volcados, **sin cámara, sin QEMU** |
| Fecha | 01-12-2026 |
| Estado | **CERRADO en la pregunta**: la captura **no** termina antes de la fase LC (margen ≥ 4 258,8 ms; 16 495,0 ms con el desfase nativo). **Abierto y con corrección**: la captura que se cita como «la 4.11» no es de la 4.11 (§5), y en la 4.11 la fase LC **sí** entra |
| Test | `tests/test_emu_wbi_53_ventana_411.py` (23 casos, sin firmware externo) |
| Evidencia | `analysis/emu-wbi-100/tema-53/` (`extrae_hitos.py`, `hitos.md/.csv`, `propias.md`, `prediccion-411.md`, `SHA256SUMS`) |
| Parche | ninguno de máquina; un diff propuesto para `scripts/wbi/diff_boottime.py` (§8) |
| Cámara | no se ha tocado. Sin commits, sin `docs/PENDIENTES.md`, sin `tablero.md` |

Etiquetas: **MEDIDO** (leído de un volcado real, con ruta y línea) · **VERIFICADO EN BYTES** · **INFERENCIA**
(se dice de dónde) · **HIPÓTESIS**.

---

## 0. Respuesta corta

1. **No, no terminó antes.** La captura de `analysis/camera-dumps/20261128-reanudacion-normal/bt-0.bin` cubre
   **366,644 → 19 263,993 ms** (704 registros, un solo ciclo, anillo sin dar la vuelta). Los 15 827,437 ms del
   `add_off_factor: 0x7` **no** son el final: después de ese registro hay **226** más, y el último `EV OFF` está
   en 15 948,626 ms. **MEDIDO** (§1).
2. `LC start.` habría caído **dentro** con los cuatro anclajes posibles: **2 768,0 ms** con el desfase de la
   propia cámara (`Kernel Jump` + 126,7…127,7 ms), **7 101-7 304 ms** como desfase desde `ACT_ALL`,
   **14 789-14 831 ms** como fracción de la fase y **15 003-15 005 ms** como desfase desde `APP_ON`.
   Margen mínimo: **4 258,8 ms**. **MEDIDO** (§3).
3. Como cae dentro y no está, **la diferencia es real**… pero no donde la busca el criterio 1: **la captura que
   el programa llama «4.11» es la reanudación de las 09:38 del paquete 4.09** (el 4.10 se instala a las 10:34 y
   el 4.11 a las 19:02, con su WBI volcada a las 19:41). Los anillos de la 4.11 de verdad
   (`20261128-411-bis`) **sí** traen `LC start.` — **+126,688 / +127,689 ms tras `Kernel Jump`, 926/920 ms *antes*
   de `ACT_ALL`** — y **ningún** `0x13` en 11,0-74,3 s de registro. **MEDIDO** (§5).
4. ⇒ El criterio 1 no puede apoyarse en «la 4.11 no entra en la fase LC»: entra, y lo que no sale es el `0x13`.
   Lo que hay que explicar es la **cadena térmica con la LC en marcha** (tema 51: trama del sub-micro y nivel de
   caja), no la entrada en LC. **INFERENCIA** con las medidas de §3 y §5.

---

## 1. Formato y por qué el `.txt` engaña (VERIFICADO EN BYTES)

Cada registro son `0x48` B `{u64 t, char txt[0x40]}` tras la cabecera de `0x18` B
`{u32 "WCUN", ini, wpos, fin, texto, cuenta}`; `t` son **ns desde el reset del SoC** (tema 41 §1.2). Cabecera de
la captura (`bt-0.bin`, 131 072 B): `WCUN 0x18 0xC618 0x1FFF8 0x40 0x2BF`. **MEDIDO**

* `wpos - ini = 0xC600 = 704 × 0x48` exactos ⇒ **704 ranuras escritas de 1 820** (38,7 %): el anillo **no ha
  dado la vuelta**, y su registro más antiguo sigue siendo el del cargador (`L: BOOT`, 366,644 ms).
* La rotación por `wpos` no cambia nada aquí (no ha envuelto), pero sí es obligatoria en los anillos del
  30-11. **INFERENCIA** de la cabecera (tema 21 §2).
* `cuenta` dice **703**: una menos que las ranuras escritas. La cuenta la incrementa `boot_time_add`; el
  cargador escribe su `L: BOOT` sin tocarla. **INFERENCIA** con el desensamblado de `boot_time_add`
  (`0x4018EED8`, tema 21 §2); no cambia ninguna conclusión de este informe.
* Los seis volcados `bt-0.bin` … `bt-5.bin` (09:38-09:41) son **el mismo fichero** byte a byte
  (md5 `214ee7b6290d913d748be810537d2a4c`): la captura se leyó seis veces y el anillo **no recibió nada nuevo** en 3 min. **MEDIDO**
* `boottime.txt` es `strings -n 4` del anillo (707 líneas = los 704 textos + `WCUN` + 2 cadenas de relleno de la
  cabecera: `X4,-`, `XQjO`): **no tiene `t`**. Peor: sus últimas líneas **no** son las de `EV OFF`; el `0x7` está
  en las líneas 481-483 y la última de `EV OFF` en la 652 (`I_INV_CMP go inact_app2`), con **224** líneas detrás.
  Quien se queda con «el último `EV OFF`» lee 15,8 s y se deja 3,4 s de registro. **MEDIDO** (`tests/…::test_el_txt_pierde_la_marca_y_por_eso_la_premisa_falla`).

**Segundo sumidero, independiente**: el `klog` del mismo arranque tiene 126 líneas con marca, de
`[ 2.641378] WARMBOOT` a `[ 19.249873] mmc_hwip_system_off END`, es decir el invitado **seguía vivo a 19,25 s**,
14 ms antes del último registro del anillo. **MEDIDO** (`klog.txt:1` y `:127`).

---

## 2. Las marcas `t` de cada captura (MEDIDO)

`analysis/emu-wbi-100/tema-53/hitos.md` (regenerable con `extrae_hitos.py`). Valores en ms; `—` = no existe la
marca en ese ciclo.

| captura | regs | Kernel Jump | ACT_ALL | LC start | APP_ON | by check | add_off_factor | SUS_ERROR | ventana del ciclo |
|---|---|---|---|---|---|---|---|---|---|
| 09:38 (citada como 4.11) | 704 | 2641,268 | 5627,214 | — | 15043,849 | — | 15827,437 | — | 366,644 → **19263,993** |
| 4.19 ciclo 1 | 1002 | 2808,822 | 3451,573 | 4933,488 | 4974,667 | 4975,082 | 4969,600 / 5795,221 / 5952,033 | 5795,252 | 367,281 → 13802,260 |
| 4.19 ciclo 2 | 422 | 2884,442 | 3334,254 | 5009,047 | 5047,858 | 5060,947 | 5045,064 / 5900,999 / 6051,845 | 5901,032 | 356,233 → 6095,931 |
| 4.20 ciclo 1 | 1002 | 2801,958 | 3452,633 | 4926,595 | 4966,185 | 4966,640 | 4962,722 / 5790,302 / 5938,715 | 5790,333 | 359,983 → 13825,225 |
| 4.20 ciclo 2 | 243 | 2887,111 | 3335,151 | 5011,714 | 5050,400 | 5051,030 | 5047,867 | — | 358,310 → 5293,947 |

Ficheros: `20261128-reanudacion-normal/bt-0.bin`; `20261130-419-reflash/lectura/0001-203730/bt.bin`;
`20261130-420-instalacion/lectura/0001-211628/bt.bin`. Los dos ciclos que fallan de cada volcado son los que
tienen `Kernel Jump[MODE#11]`; el resto del anillo es la sesión anterior.

Detalles que fijan la cota: en el ciclo de las 09:38 hay **0** registros entre 5 904,659 y 15 043,517 ms (hueco
mudo de 9 138,858 ms, la activación bloqueada) y **226** registros después del `0x7`; el último es
`0:   87 E  Os 014_ObjMedia` a 19 263,993 ms. **MEDIDO**

---

## 3. Dónde habría caído la LC (MEDIDO) y comparación con el final

Desfases medidos en los cuatro ciclos que entran en la fase LC:

| ciclo | LC − ACT_ALL | LC − APP_ON | LC como fracción de ACT_ALL→APP_ON |
|---|---|---|---|
| 4.19 c1 | +1481,915 | −41,179 | 0,97296 |
| 4.19 c2 | +1674,793 | −38,811 | 0,97735 |
| 4.20 c1 | +1473,962 | −39,591 | 0,97384 |
| 4.20 c2 | +1676,562 | −38,686 | 0,97745 |

Además, **el desfase propio de la cámara** en MODE#11 (misma modalidad que la captura): **+126,688 y +127,689 ms
tras `Kernel Jump`**, medidos en los dos anillos de la 4.11 (§5). Aplicado a `Kernel Jump` = 2 641,268 ms:

| anclaje | LC previsto | margen hasta 19 263,993 | ¿dentro? |
|---|---|---|---|
| desfase nativo (Kernel Jump + 126,7…127,7) | **2 767,956 … 2 768,957** | **16 495,035** | sí |
| desfase desde ACT_ALL | 7 101,176 … 7 303,776 | 11 960,216 | sí |
| desfase desde APP_ON | 15 002,669 … 15 005,162 | 4 258,831 | sí |
| fracción de la fase | 14 789,256 … 14 831,461 | 4 432,531 | sí |

Y el anillo **estaba escribiendo justo ahí**: entre 2 600 y 3 000 ms hay **113** registros; a **2 768,097 ms** hay
`3: liro thread_resume end` (dentro del intervalo nativo, 0,9 ms antes de su tope) y el siguiente registro está a
2 772,258 ms. Es decir: el hilo de liro reanudó y **no** se emitió `LC start.`. **MEDIDO**

---

## 4. Qué haría falta para demostrar la inmunidad (respuesta al punto 3)

Formulado en general, independiente de este caso: hay inmunidad **demostrada** cuando

```
t_último_registro  ≥  último instante en que la fase LC podría ocurrir
```
tomando el anclaje más tardío disponible (aquí el que ata la LC a `APP_ON`: `APP_ON − 38,686 ms`) y con un anillo
que **no haya dado la vuelta** (si envuelve, los registros de la ventana desaparecen y la ausencia no prueba nada).
Hacen falta además dos sumideros: el anillo **y** el `klog` (el `LC start.` sólo va al anillo — **MEDIDO**: 0 en
`kl.txt` de la 4.19, que sí lo tiene 2 veces en `bt.txt`).

En esta captura el criterio se cumple de sobra: 19 263,993 ms ≥ 15 005,162 ms (margen 4 258,831 ms), 38,7 % del
anillo usado y el `klog` vivo hasta 19,249873 ms. **No hace falta ningún volcado nuevo, ni en la cámara ni en el
emulador**, para cerrar la pregunta de la ventana. Para una captura futura, el margen que habría que exigir es
`t_final − (APP_ON + 0,10 s) ≥ 0` y comprobar `wpos < fin` en la cabecera.

---

## 5. La premisa del criterio 1, además, está mal etiquetada (MEDIDO)

**Cadena de fechas del 28-11-2026** (todas dentro de ficheros versionados o de sus horas internas):

| hora | hecho | fuente |
|---|---|---|
| 08:30-08:36 | se instala el paquete **4.09** | `analysis/gui/install-memclr-409-{,b,c,d}-20261128.log`; `reports/film-pb-1-traspaso-escalera-camara-20261128.md:54` («4.09 instalado por R48») |
| 09:16 | pasos 0/1 de la escalera | `analysis/camera-dumps/20261128-paso0-prof`, `-paso1-perfil`, `-paso1-captura` |
| **09:38** | **reanudación normal = la captura del criterio 1** | `reports/film-pb-1-traspaso-escalera-camara-20261128.md:6` («Resultado final (09:38, reanudación normal)»); ficheros 09:38-09:41 |
| 10:34 | se instala el **4.10** (`DAT 3d5d6976…`) | `analysis/gui/install-r48-410-20261128.log:1` |
| 15:46 | se construye el **4.11** (`candidato-bis-411`) | `build/wbi_propio/candidato-bis-411/` |
| 19:02 / 19:14 | se instala el **4.11** (`DAT e71115c5…`, «Updating from version 4.10 to version 4.11») | `analysis/camera-dumps/20261128-411-bis/install.log:1` y `:147` |
| 19:37 | captura de los **anillos de la 4.11** | `analysis/camera-dumps/20261128-411-bis/` |
| 19:41-19:43 | volcado de la **WBI de la cámara** | `analysis/camera-dumps/20261128-411-wbi1/pull.log:1` |

⇒ El emparejamiento del brief («WBI 4.11 = `20261128-411-wbi1`, reanudación `20261128-reanudacion-normal`») es
**imposible**: la WBI se volcó a las 19:41 y esa captura es de las 09:38, con el 4.09 dentro. La reanudación de
esa WBI son los anillos del 19:37. **MEDIDO**

**La 4.11 sí entra en la fase LC** (`analysis/emu-wbi-100/tema-53/propias.md`): **MEDIDO**

| anillo | Kernel Jump | LC start | LC − KJ | ACT_ALL | APP_ON | 0x13/0x1d | ventana |
|---|---|---|---|---|---|---|---|
| 4.11 bis, frío MODE#11 | 2927,067 | 3053,755 | +126,688 | 3979,902 | 4205,795 | 0 | 371,5 → 13815,5 |
| 4.11 bis, frío MODE#11 (2) | 2872,613 | 3000,302 | +127,689 | 3920,529 | 4111,047 | 0 | 314,5 → 11594,1 |
| 4.11 bis, caliente MODE#2 | 40,565 | 99,329 | +58,764 | 233,144 | 257,732 | 0 | 26,1 → 10951,7 |
| 4.11 bis, caliente MODE#2 (2) | 40,536 | 99,632 | +59,096 | 235,571 | 257,530 | 0 | 26,1 → 74336,2 |
| 4.12, frío MODE#11 | 2878,742 | 2984,030 | +105,288 | 4040,935 | 4996,600 | 0 | 323,1 → 11970,4 |

Dos consecuencias medidas:

* **La LC entra antes de `ACT_ALL`** en los CFW sellados por la cámara (4.11, 4.12) y **después** en los sellados
  en el PC (4.19, 4.20: +1 474…+1 677 ms tras `ACT_ALL`). Es la única diferencia de *orden* que aparece en los
  anillos entre los dos tipos de sellado. **HIPÓTESIS** sobre su causa: no es la misma imagen de invitado
  (§7: los tar de 4.11 y 4.20 difieren en 6 miembros), así que la comparación fina exige byte a byte.
* **La inmunidad de la 4.11 convive con la LC**: cuatro anillos suyos con `LC start.` y **cero** `0x13`, cero
  `by check` y cero `SUS_ERROR`. El discriminante no es la entrada en LC, sino la cadena térmica.

**Correcciones que esto implica** (para `correcciones.md`, que no edito): el «caso guía» del brief y
`tema-52` §4 («la 4.11 no despacha en 15,8 s; su captura acaba con el `0x7`»), `tema-51` §0.4/§5 y `tema-41`
(que sí da 19,26 s en §0.6 pero etiqueta la captura como 4.11) usan como 4.11 una sesión del 4.09. Lo que
sobrevive: la 4.11 **no** falla, y la 4.19/4.20 **sí**; lo que cambia es el motivo aducido.

---

## 6. Qué queda (sin cámara, sin QEMU)

* **T53-1** — *Rebasar el criterio 1 en los anillos de la 4.11 de verdad*. Cierre: la tabla de §5 como base
  (`20261128-411-bis` + `20261128-412-lista`) y una corrida del emulador con la WBI de la cámara que reproduzca
  «`LC start.` sí, `0x13` no» (hoy el emulador imprime las dos cosas: tema 51 §3). Primer paso: comparar
  `bt-caliente1` (4.11, 76,5 s) con la corrida equivalente del arnés.
* **T53-2** — *Retirar `20261128-reanudacion-normal` del expediente de la 4.11* o reetiquetarla como 4.09 donde
  se cita como 4.11 (brief y temas 05, 08, 10, 16, 19, 29, 33, 34, 41, 42, 49, 51 y 52). Cierre:
  `grep -rn reanudacion-normal reports/ docs/` sin atribuciones a la 4.11.
* **T53-3** — *Por qué la LC entra antes de `ACT_ALL` en el sellado de la cámara y después en el del PC*.
  Cierre: byte a byte de `nflasha3`/`nflasha15` entre los dos paquetes y, si son iguales, el mismo desfase en el
  emulador con las dos WBI.

---

## 7. Límites

* El anillo es mudo entre 5 904,659 y 15 043,517 ms: la captura prueba que **no se registró** nada, no que no
  ocurriera nada. Para `LC start.` es suficiente (es una línea del registro), pero no para el resto de la fase.
* `LC start.` sólo se escribe en el anillo: el `klog` no lo trae ni en la 4.19 que sí lo tiene. El `klog` sólo
  sirve aquí como testigo de vida (§1).
* La versión de cada sesión **no** se puede leer del anillo: la cadena de §5 sale de los registros de instalación
  (horas internas, en git) y de las horas de los volcados (metadatos del disco). Si alguien rehace el árbol, los
  metadatos cambian; las horas internas de los logs no.
* «Mismo invitado» entre 4.11 y 4.19/4.20 es **falso en 6 miembros del tar** (`dev/nflasha3` 11 489 280 vs
  11 504 640 B, `dev/nflasha15` 84 615 168 vs 85 984 256 B, `dev/nflasha5`, `darwin_core.bin` y los dos `.sum`).
  **MEDIDO** con `tarfile`; el diff de bytes de los miembros queda pendiente (T53-3).
* No he usado QEMU ni he tocado la cámara: todo sale de ficheros del repo.

---

## 8. Evidencia, comandos y diff propuesto

```
.venv/bin/python analysis/emu-wbi-100/tema-53/extrae_hitos.py              # tabla de §2
.venv/bin/python analysis/emu-wbi-100/tema-53/extrae_hitos.py --propias    # tabla de §5
.venv/bin/python analysis/emu-wbi-100/tema-53/extrae_hitos.py --modelos    # tabla de §3
.venv/bin/python -m pytest tests/test_emu_wbi_53_ventana_411.py -q
```

`extrae_hitos.py` es la única implementación de la extracción (el test la carga por ruta); lee el anillo ranura a
ranura, lo rota por `wpos`, descarta ranuras viejas sin forma de línea y parte por ciclos cuando `t` retrocede.
`scripts/wbi/diff_boottime.py` ya clasifica `LC start.` como hito (`CLASES`, `^LC (?:start|end)`) pero **pierde
el `t`** al pasar por `strings`: de ahí el diff de abajo (aplica limpio con `git apply --check`, `mypy` limpio, y
reproduce los valores de §2: `diff_boottime.py hitos …/bt.bin` da 4933,488 y 5009,047).

```diff
--- a/scripts/wbi/diff_boottime.py
+++ b/scripts/wbi/diff_boottime.py
@@ -25,6 +25,7 @@
 import json
 import re
 import socket
+import struct
 import sys
 from dataclasses import dataclass, field
 from pathlib import Path
@@ -43,6 +44,51 @@
     return [m.group(0).decode("latin1") for m in M_TEXTO.finditer(datos)]
 
 
+TAM_REG = 0x48          # 8 B de marca (`u64 t`, ns desde el reset del SoC) + 0x40 de texto
+TEXTO = 0x40
+VIRGEN = 0xFFFFFFFFFFFFFFFF
+
+
+def anillo(ruta: Path) -> tuple[dict[str, int], list[tuple[int, str]]]:
+    """Registros del `boottime` **con su marca**: `(cabecera, [(t_ns, texto), …])` en orden cronológico.
+
+    `lee()`/`cadenas()` pasan por `strings` y pierden el `u64 t`; para medir *cuándo* cae un hito hay que
+    recorrer las ranuras `{u64 t, char txt[0x40]}`. El anillo se rota por `wpos` (la entrada más antigua es
+    la que apunta) y se descartan las ranuras viejas cuya basura no tiene la forma de una línea del registro.
+    """
+    d = ruta.read_bytes()
+    if d[:4] != b"WCUN":
+        raise SystemExit(f"diff_boottime: {ruta} no es un anillo boottime (falta WCUN)")
+    ini, wpos, fin, texto, cuenta = struct.unpack_from("<5I", d, 4)
+    hdr = {"ini": ini, "wpos": wpos, "fin": fin, "texto": texto, "cuenta": cuenta}
+    ranuras = []
+    for i in range((len(d) - ini) // TAM_REG):
+        off = ini + i * TAM_REG
+        (t,) = struct.unpack_from("<Q", d, off)
+        if t == VIRGEN:
+            continue
+        txt = d[off + 8: off + 8 + TEXTO].split(b"\0")[0].decode("latin1")
+        if not M_FORMATO_BT.match(txt):
+            continue
+        ranuras.append((i, t, txt))
+    viejo = max(0, (wpos - ini) // TAM_REG)
+    return hdr, [(t, txt) for i, t, txt in ranuras if i >= viejo] + \
+                [(t, txt) for i, t, txt in ranuras if i < viejo]
+
+
+def hitos_con_t(ruta: Path) -> list[tuple[int, int, float, str]]:
+    """`(ciclo, t_ns, t_ms, texto)` de los hitos del anillo, con el ciclo de encendido (`t` se reinicia)."""
+    _hdr, regs = anillo(ruta)
+    salida, ciclo, previo = [], 1, None
+    for t, txt in regs:
+        if previo is not None and t < previo:
+            ciclo += 1
+        previo = t
+        if clase(txt) in HITOS:
+            salida.append((ciclo, t, t / 1e6, txt))
+    return salida
+
+
 def lee(ruta: Path) -> list[str]:
     """Líneas de un volcado: `.bin` (anillo crudo) o `.txt` (ya pasado por `strings`)."""
     datos = ruta.read_bytes()
@@ -368,6 +414,8 @@
     v.add_argument("salida", type=Path)
     v.add_argument("--socket", type=Path, help="socket del monitor (-monitor unix:SOCK)")
     v.add_argument("--sesion", type=Path, help="carpeta de una sesión de completa.py (usa SESION/vm/mon.sock)")
+    h = sub.add_parser("hitos", help="hitos del anillo con su marca t (ms), separados por ciclo")
+    h.add_argument("fichero", type=Path)
     c = sub.add_parser("comparar", help="diff de dos volcados (fichero o carpeta)")
     c.add_argument("a")
     c.add_argument("b")
@@ -390,6 +438,11 @@
             print(f)
         return 0
 
+    if x.orden == "hitos":
+        for ciclo, _t, ms, txt in hitos_con_t(x.fichero):
+            print(f"{ciclo}\t{ms:.3f}\t{txt}")
+        return 0
+
     cabe = ["marca de tiempo y duraciones", "PID/TID", "direcciones de heap"] + ([] if x.nucleo else ["prefijo de núcleo"])
     kw = {"nucleo": not x.nucleo, "ciclo_n": x.ciclo, "desde": x.desde}
     regs_a = {r.tipo: r for r in registros(x.a, **kw)}
```

**Por qué va como diff y no aplicado**: `scripts/wbi/*.py` no es mío en esta oleada (brief §3); lo integra el
orquestador. Riesgo: `anillo()` duplica la lectura que hace `Registro.carga()`; cuando entre, `lee()`/`cadenas()`
pueden pasar a usarla y desaparecer la duplicación.

Relacionados: `tema-08-boottime.md` (formato del anillo), `tema-21-anillo-boottime.md` (rotación y `fin`),
`tema-41-cronologia.md` (ns y época), `tema-51-submicro-reinicio.md` (la cadena térmica),
`tema-52-despacho-liro.md` (la puerta del despacho).
