# Focus Bracket en la máquina completa: qué hace la 0x109, dónde está `libObj` y por qué el pulso no llega a la serie

9 de diciembre de 2026. Sin cámara física. QEMU de máquina completa
(`/home/nicolas/Documents/a6000/work/auditoria-427-codex/scripts/emu/{completa,api}.py`), NAND sellada de la 4.34
copiada (`build/emu434/{fb432a,fb432b,fb432d,fb432e,fb432f}/camara.nand`), API de control y gdbstub. Continúa
[focus-bracket-puerta-0x109-20261209.md](focus-bracket-puerta-0x109-20261209.md) y
[cfw-432-emulador-20261208.md](cfw-432-emulador-20261208.md) § Focus Bracket.

Punto de partida del informe del 4.32 que este documento corrige: «un pulso llama al manejador `0x67DBF0`, lee la
propiedad `0x109` = **1** y sale por la rama de error de la línea `0x174`; la orden `0x3100:0x750a` viene de otra
biblioteca». Las tres afirmaciones caen: **`0x109` sólo se escribe con 0 en todo el `/usr`** (§1), **ninguna otra
biblioteca emite `0x750a`** (§1.3) y **la lectura «1» no se puede reproducir** porque el módulo no está en la base que
usaba aquel informe (§2). Lo nuevo: `libObj` **sí** es observable (§2), el ahorro de energía del modelo (no la captura)
es lo que cortaba las series (§3) y el pulso del emulador hace fotos **sin pasar por `pvt_ActionExeCaptureStart`** (§4).

## 1. La propiedad `0x109` (`PARAMID_STS_SPINAL`): quién la escribe y con qué valor

Barrido de bytes sobre el `/usr` de la 3.21 (base de la 4.34) con el patrón `movw rX,#0x109`
(`40 f2 09 1R`), atribuyendo cada aparición a la función del `.symtab`, y desensamblado de los nueve sitios de
`libScalarDaemon.so` con Capstone (`scripts/emu_pruebas/libobj_sonda.py` documenta las firmas; los guiones del barrido
quedaron en `build/emu434/fb432b/herramientas/`):

| Sitio (`libScalarDaemon.so`) | Qué hace con `0x109` | Valor |
|---|---|---|
| `0xE35F4` | `alloc(0x10)` + relleno con 0 → `add(lista, 0x109, buf)` (`blx 0xD1F68`) → `issueEvent(3,6)` | **0** |
| `0xE3636` | igual → `issueEvent(3,5)` | **0** |
| `0xE3676` | igual → lee `0x12ED` (`captureStop`) | **0** |
| `0xE36FE` | igual → lee `0x12ED`; si vale 1 publica además `0x265 = 0`; `issueEvent(3,7)` (**`captureStart`**) | **0** |
| `0xF2348` | `add(0x109, r2)` con `movs r2,#0` (`blx 0xD08FC`) | **0** |
| `0xF37A4`, `0x11FCF2` | lectores (`blx 0xCBE38`, `blx 0xD1590` con tamaño 6) | leen |
| `0xFFFCE`, `0x102B86` | `cmp` de despacho por id | comparan |

Los 375 `movw #0x109` del árbol (`libObj` 141, `libmpr` 85, `viewUnified2` 38, `libScalarDaemon` 9, resto ≤ 7) no
añaden ningún productor: en `libObj`/`libmpr` son constantes de otro tipo. **No hay en el `/usr` un escritor de
`0x109 = 1`.** Corolario de bytes: en la cámara, justo antes de la captura, `captureStart` deja `0x109 = 0` e inmediatamente
emite `(3,7)`; el portón `bl 0x42AC00(lista, 0x109, &v)` de `pvt_ActionExeCaptureStart` leería **0** y pasaría.

### 1.1 Volcados de la cámara: no hay dato

`analysis/camera-dumps/` no tiene ninguna lectura tomada con S2 pulsado ni de la `ParameterStorage` de `ScalarDaemon`
(las ventanas por `/dev/mem` de `20261020-log` y los volcados de NVRAM/WBI no la incluyen). **NO_VERIFICADO**: el valor
en la cámara al disparar. Lo que falta, exacto, en §6.

### 1.2 El emisor de `0x3100:0x750a`

`movw rX,#0x750a` sólo aparece en `libObj.so` (22 coincidencias, grupo `0x67B3xx–0x67B5xx`); el emisor es `0x67B4B0`
(`mov.w r1,#0x3100` en `0x67B4D0`, `movw r2,#0x750a` en `0x67B4D4`) y sus siete llamantes están todos en `libObj`
(disparo inmediato `0x67DD50/58`, autodisparador `0x67E2F6/0x320`, autorretrato, grabación temporizada, panorama).
**No existe la «ruta fuera de `libObj`»** que suponía el informe del 4.32.

## 2. `libObj` sí está mapeado: dos bases distintas (lo que D-43f daba por imposible)

`scripts/emu_pruebas/libobj_sonda.py` busca en la RAM del invitado (`pmemsave` por trozos de 64 MiB) dos firmas del
fichero y deduce la base del mapeo. Medido en `build/emu434/fb432b` (y reproducido tras un reinicio del invitado, mismos
PA):

| Firma | Desplazamiento en el fichero | PA | VA leída | Base |
|---|---|---|---|---|
| prólogo de `pvt_ActionExeCaptureStart` (32 B) | `0x67DBF0` | `0x88448BF0` | `0x48448BF0` | `0x47DCB000` |
| cueva de la serie (16 B, `2de90f50…`) | `0x264ED8` | `0x8962FED8` | `0x4962FED8` | `0x493CB000` |

Las dos VAs se comprobaron leyéndolas con el gdbstub y comparándolas con los bytes del fichero
(`herramientas/{fb1,fb6,fb7}.gdb` y `fb5.log`): la del portón devuelve `0xb097b5f0 0x250049d7 …`, la de la cueva
`0x500fe92d 0x2000b082 …`. **Las dos lecturas se hicieron en el mismo attach** (`fb6.gdb`: en una sola parada del gdbstub, `0x48448BF0` devuelve el
prólogo del portón y `0x4962FED8` la cueva), así que no son dos procesos: **la imagen que corre no es lineal**. Con
`0x47DCB000` el desplazamiento `0x264ED8` caería en `0x4802FED8`, y ahí hay texto (`"_CMD\0MSGID_SET…”`, leído en `fb6`),
no la cueva. Consecuencias:

* La base `0x5A84000` del informe del 4.32 (y de D-43f) no es ninguna de las dos: por eso sus lecturas daban
  «Cannot access memory» y sus puntos de ruptura no impactaban.
* Para medir el portón sirve la base del texto que lo contiene (`0x47DCB000`), y para la cueva hay que **buscar su
  firma** (sale en `0x493CB000`), no sumarle el desplazamiento del fichero. Un punto de ruptura en una sola base no ve
  la otra región.
* **La rama relativa del parche no alcanza la cueva en esta imagen**: `bl 0x67DD50/58` del fichero parcheado apunta a
  `0x264ED8` con el criterio del fichero, y en el invitado eso cae en `0x4802FED8` (rodata). Aunque el portón dejara
  pasar, la cueva no se ejecutaría: el gancho tendría que saltar a la VA real de la cueva o la cueva tendría que estar
  en la misma región que los sitios de disparo. Es la razón por la que la serie no puede funcionar hoy en el emulador **ni con la
  puerta abierta** (D-43v).

## 3. Lo que cortaba las series no era la captura: era el ahorro de energía (corrige D-43q)

D-43q decía «una sola toma por arranque» con el kernel en reposo (`R15=0x40049E9C`) y `ulog` parado. Medido ahora:

* `build/emu434/fb432a`, **sin teclas** tras el arranque: `klog` `[95.13] Suspending console(s)` y `qemu.log`
  `sub-micro power off (factor 8, warm, wake 81 ff fe)` a los ~118 s. `{"cmd":"pc"}` = `0xC00200D8` (apagado).
* `build/emu434/fb432b`, **con un latido de medio disparo cada 22 s**: **cuatro pulsos → cuatro JPEG**
  (`DSC03047..DSC03050`, y el primero de la sesión `DSC03046`), todos en **el mismo arranque**; la SD se creó vacía al
  arrancar la sesión (`srv.py`), así que ninguna de las cinco viene de la NAND.
* La meseta de `pc` = `0x40049E9C` que citaba D-43q es **la tarea de reposo del invitado**, y llega igual con la cámara
  despierta y sin disparar; el estado que sigue es la suspensión (`0xC00200D8` es el apagado). El modelo **no vuelve**
  de ese ahorro de energía (`fb432d`: pulsar `s`/`o` tras la suspensión no la despierta).

Por tanto: **la captura no se atasca; el modelo se duerme a los ~40-45 s sin teclas**. Un guion de serie tiene que
llevar latido (el `--latido` de `ae_serie.py`) o medir un punto por arranque. Nueva fila D-43t en
`docs/emu/DIVERGENCIAS.md`; D-43q pasa a `ACOTADA` con la causa corregida.

## 4. El pulso hace la foto **sin** ejecutar `pvt_ActionExeCaptureStart`

Con «Focus Bracket» = 3 (`0x107020E = 01`) y paso Grueso (`0x107020F = 02`) escritos en la copia de RAM del Backup y
leídos de vuelta, en `build/emu434/fb432b` se pusieron puntos de ruptura (gdbstub, `herramientas/fb{4,8,9}.gdb`) en:

| Sitio | VA base A | VA base B |
|---|---|---|
| entrada `0x67DBF0` | `0x48448BF0` | `0x49A48BF0` |
| tras leer `0x109` (`0x67DC36`) | `0x48448C36` | `0x49A48C36` |
| disparo `0x67DD50/58` | `0x48448D50/58` | `0x49A48D50/58` |
| emisor `0x67B4B0` | `0x484464B0` | `0x49A464B0` |
| CMP de captura `0x67E77C` | `0x4844937C` | — |

**Cuatro capturas con JPEG guardado, cero impactos** en todos ellos (`fb_gate{,2,3,4}.log`). Con la puerta ya descartada
por bytes (§1) y el módulo mapeado y legible (§2), la conclusión provisional es que **el disparo del emulador no pasa por
esta función**: la foto sale por otra vía (la que ya describía el 4.32: el observador `0x989A54` ve el `0x750a`, pero el
emisor no es éste camino). Límite honesto: en estas corridas **no hubo control positivo** (ningún punto de ruptura que
debiera impactar lo hizo en la misma sesión), así que «no se ejecuta» queda **NO_VERIFICADO** hasta repetir con el
control de `0x437B061C` (la decisión de la AE, que impacta una vez por foto según D-43c). Lo que sí está cerrado es lo
que motivaba la duda: **no hay ninguna lectura «`0x109` = 1» que reproducir**, y con los bytes de §1 el portón no puede
ser el motivo de que un pulso dé una sola toma.

Nota de fidelidad del mando: en `fb432b`, un `spc` de 200–400 ms disparó **una vez** (`DSC03046`, la primera foto de la
sesión) y en otras dos ocasiones de la misma tanda no disparó; con 1500 ms disparó **4 de 4**. Para una serie conviene el pulso
largo que ya usaba `foto.py` y **comprobar el contador de la SD** después de cada uno (el emulador no devuelve un «disparo
aceptado»).

## 5. La mitad `av-cam`: la trama `0x1D` sigue sin poder salir

El gancho del CFW vive en `0x438C6F68` (`bl 0x438C6D30`, dentro de `FUN_43b1aca6`, máquina de estados `FUN_43afdf16`
caso 1) y se sustituye por `bl` a la cueva `0x435415C0`. En el emulador:

* `0x438C6F68` **no se ejecuta** en una captura con JPEG (D-43g, reconfirmado aquí: el mismo gdbstub que sí lee `av-cam`
  a `0x437B061C` no ve esa llamada).
* Los dos sitios del paso (`0x43ADB5E6`, `0x43ADB17A`) tampoco.

La cadena de bytes de esa etapa está documentada (G65): `FUN_437faf0c` construye el descriptor YC, `0x438C6D30` arma el
mensaje de 0x54 B y lo manda al motor JPEG (`FUN_43797b60`), y el modelo **sí** tiene ese motor (las unidades ZMA
`0xF3810000`/`0xF3910000` y las SA `0xF34A0000…`, con HLE que dibuja el `still-source` en el barrido,
`hw/misc/cxd90014_sa.c:474`). O sea: **el motor existe, pero el camino de `av-cam` que el CFW engancha no se recorre en
el emulador**. Modelar la etapa sin ese camino sería inventar el orden de llamadas; no se hace.

## 6. Lo que falta, exacto

1. **Cámara**: en el instante de pulsar S2, leer la `ParamList` `0x109` de la `ParameterStorage` de `ScalarDaemon`
   (o, si no se puede instrumentar, volcar la `ParameterStorage` completa en reposo y justo después de un disparo, con y
   sin autodisparador). Es el dato que cierra si el portón se ejecuta en la cámara.
2. **Cámara**: qué función recorre el disparo. Con la base de `libObj` de la cámara (la da su propio mapa de memoria),
   un punto de ruptura en `0x67DBF0` durante un disparo dice si `pvt_ActionExeCaptureStart` es la ruta. Sin eso, la
   serie seguirá enganchada a una ruta que sólo está demostrada en Unicorn.
3. **Emulador**: un control positivo reproducible del gdbstub en la misma corrida (§4) — desbloquea dar por medida la
   ausencia del portón.
4. **Emulador**: el camino de `Stage_EncodeJpeg` en `av-cam` (§5). Mientras no se recorra, ni el paso de enfoque ni la
   trama `0x1D` se pueden demostrar en QEMU.

## Evidencia

| Qué | Ruta |
|---|---|
| Cuatro pulsos → cuatro JPEG en un arranque, con latido | `build/emu434/fb432b/sd-lista.json`, `srv.log` |
| Sin teclas: suspensión y apagado (corrige D-43q) | `build/emu434/fb432a/vm/qemu.log`, `c.py` `klog`/`pc` |
| Firmas de `libObj` en RAM y bases A/B | `build/emu434/fb432b/herramientas/{scan_ram.json,scan2.json}` |
| Lecturas de VA con gdbstub | `build/emu434/fb432b/herramientas/{fb1,fb2,fb3,fb5,fb6,fb7}.gdb` y `.log` |
| Puntos de ruptura sin impacto con foto hecha | `build/emu434/fb432b/herramientas/{fb4,fb8,fb9}.gdb`, `fb_gate{,2,3,4}.log` |
| Sonda reutilizable y sus pruebas | `scripts/emu_pruebas/libobj_sonda.py`, `tests/emu/test_libobj_sonda.py` |
| Bytes de los nueve sitios de `0x109` | `libScalarDaemon.so` (`0xE35F4…0x11FCF2`), tabla §1 |
| Puerta de `pvt_ActionExeCaptureStart` en bytes | [focus-bracket-puerta-0x109-20261209.md](focus-bracket-puerta-0x109-20261209.md) §1 |
