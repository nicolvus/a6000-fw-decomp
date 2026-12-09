# Focus Bracket en el emulador: la puerta de `pvt_ActionExeCaptureStart` (0x109) y qué falta para la serie

9 de diciembre de 2026. Sin cámara. QEMU de máquina completa (`scripts/emu/completa.py`, `/home/nicolas/Documents/a6000/work/auditoria-427-codex/scripts/emu`),
NAND sellada de la 4.34 copiada (`build/emu434/fb109{,-b}/camara.nand`), API de control (`api.py`). Continúa
[cfw-432-emulador-20261208.md](cfw-432-emulador-20261208.md) § Focus Bracket y [g57](gui/g57-focus-bracket.md) §8.

Pregunta de partida: «un pulso da 1 foto; el manejador 0x67DBF0 lee la propiedad 0x109 = 1 y sale por la rama de error de la línea 0x174».

Resultado en una línea: **0x67DBF0 es `pvt_ActionExeCaptureStart`** (no el manejador del autodisparador), **la propiedad 0x109 es
`PARAMID_STS_SPINAL` y solo se publica con valor 0 en todo `/usr/lib`**, y la lectura «0x109 = 1» **no es reproducible en el emulador
con las direcciones del informe** (la base `0x5A84000` no está mapeada). Lo que sí queda medido: con «Focus Bracket» = 3 y paso Grueso,
un pulso hace **1 JPEG** y **no sale ninguna trama `0x1D`**, porque en el emulador el JPEG no pasa por `Stage_EncodeJpeg`, que es donde
está enganchado `fb_paso` en `av-cam`.

## 1. Qué es 0x67DBF0 y qué es la propiedad 0x109 (bytes)

Todo contra `firmware/extracted/fw321/.../lib/libObj.so` (17 436 172 B; los tres sitios que engancha la serie son idénticos en
`build/cfw434/stage/stage/nflasha15_unpacked_unpacked/lib/libObj.so`, o sea que el `/usr` del 4.34 conserva los offsets).

**El nombre de la función sale del propio binario**: el literal PC-relativo que carga en `0x67DBF4` (`ldr r1,[pc,##]` + `add r1,pc`)
resuelve a la cadena `pvt_ActionExeCaptureStart`. Los demás literales de la función son `Invalid ParamList`, `CapStart`,
`Invalid PARAMID_STS_SPINAL (state)`, `Invalid PARAMID_DATA_CAPTURE_KEY_TYPE`, `Error PARAMID_DATA_CAPTURE_KEY_TYPE`,
`Skip Capture Start!!`, `Skip Capture Start Dev`. **No es `TIMER_REQ_CMD`** como decía [g60](gui/g60-autodisparador-continuo.md) §2: el
autodisparador es `pvt_ActionSelfTimer` (`0x67E234`, literal en `0x67E238`) y su petición es otra acción.

La puerta, en orden, con las líneas que el binario pasa a su logger `0x68D302(this, línea, formato, …)`:

| Sitio | Comprobación | Si falla |
|---|---|---|
| `0x67DC2A`/`0x67DC32` | `movw r1,#0x109` + `bl 0x42AC00(lista, 0x109, &v)` | `Invalid ParamList`, línea **0x16A**, retorno |
| `0x67DC5A` | `cmp v,#1` / `bls` → `v ≥ 2` | `Invalid PARAMID_STS_SPINAL (state)`, línea **0x16F**, retorno |
| `0x67DC7E` | `cbz v` → `v == 0` | `CapStart`, línea **0x174**, retorno ← la rama que citaba el informe del 4.32 |
| `0x67DC94`/`0x67DC9C` | `movw r1,#0x265` + `bl 0x42AC00(lista, 0x265, &v)` | si la lectura falla: deja `v = 1` y **se salta** el filtro (`0x67DCA2` → `0x67DCE8`) |
| `0x67DCB8` | `0x265 ∈ {0, 2, 3}` (leído) | `Error PARAMID_DATA_CAPTURE_KEY_TYPE`, línea **0x182**, retorno |
| `0x67DCE8` | `[this+0x318] ∉ {3,4}` | `Skip Capture Start!!`, línea **0x18B**, retorno |
| `0x67DD1E`/`0x67DD28` | bytes `[this+0xb2c]` y `[this+0xb2d]` ≠ 0 | `Skip Capture Start Dev` (`0x67DF00`), sin disparo |
| `0x67DD32` | `[this+0x19c] == 2` (autodisparador «sin») | cuenta atrás en `0x67DDE8` |
| `0x67DD3A` | `0x265 == 3` → `0x67DD5E`; `== 2` → `0x67DD50` si `[this+0xd0c]==0`; resto → `0x67DD58` | — |

**Los dos sitios que engancha `focus_bracket_serie` (0x67DD50/58) están por debajo de las tres primeras comprobaciones.** Un pulso solo
llega a ellos si la lectura de `0x109` da **0**.

### Quién pone 0x109 a 0 y quién a 1

`0x109` es `PARAMID_STS_SPINAL` (el nombre sale del literal del rechazo, `0x67DC5E`). En `libScalarDaemon.so` hay **nueve** `movw` con
`#0x109`; los cuatro que **publican** un `SysParamList` lo hacen con valor **0** y el resto son lectores o `cmp` de despacho:

| Función | Sitio | Qué publica |
|---|---|---|
| emisor `(3,5)` | `0xE3612` | `PrmNumber(0)` → `0x109 = 0`; `issueEvent(3,5)` |
| emisor `(3,6)` | `0xE35CC` | `PrmNumber(0)` → `0x109 = 0`; `issueEvent(3,6)` |
| **`captureStart` (`0xE36DE`)** | `0xE36FE` | `PrmNumber(0)` → `0x109 = 0` y, si `0x12ED == 1`, `0x265 = 0`; `issueEvent(3,7)` |
| `captureStop` (`0xE3656`) | `0xE3676` | `PrmNumber(0)` → `0x109 = 0` |
| `0xF2348` | `0xF2348` | `add(0x109, 0)` por la variante `(lista, id, valor)` |

`captureStart` está desensamblado en `analysis/functions/SystemEventIssuerCamera.captureStart.asm.txt` (símbolo
`SCALARDAEMON::SystemEventIssuerCamera::captureStart()`; direcciones Ghidra = VA + 0x10000), y los bytes del `movw` coinciden
(`f240 1109` en `0xE36FE`).

**En todo `/usr/lib` no hay ningún productor de `0x109 = 1`**: el barrido de `movw #0x109` (`40 f2 09 1R`) da 141 coincidencias en
`libObj.so` —constantes que no son ParamList—, 85 en `libmpr.so` y 9 en `libScalarDaemon.so`, y las de `libScalarDaemon` son las de la
tabla. Si en la cámara el valor fuese 1 en reposo, tendría que venir de un valor **persistido** o de un escritor que no use `movw`; **eso no
está medido (NO_VERIFICADO)**.

### Estado en la cámara al disparar: NO_VERIFICADO

No hay volcado que lo conteste. `analysis/camera-dumps/` tiene lecturas puntuales por `/dev/mem` (`mem_*_*.bin`, ventanas de 4 KiB y una
de 1,2 MiB en `mem-20261020-log/mem_83400000_130000.bin`) y volcados de NVRAM/WBI, **ninguno tomado con el disparador pulsado ni sobre la
`ParameterStorage` de `ScalarDaemon`**. El dato que falta es exactamente:

> En la cámara, con el firmware que sea, leer **una vez** el valor de la ParamList `0x109` (`PARAMID_STS_SPINAL`) de
> `ScalarDaemon::ParameterStorage` en el instante en que se pulsa S2 (o, si no se puede instrumentar, volcar la `ParameterStorage`
> completa con la cámara en reposo y justo después de un disparo), con y sin autodisparador.

Sin ese dato, lo único que se puede afirmar es lo que dice la lógica de bytes: **la cámara hace la foto por esta función** (§2), luego en
la cámara `0x109 = 0` en ese instante; si en el emulador valiera 1, sería divergencia del modelo.

## 2. ¿La orden `0x3100:0x750a` viene de otra biblioteca? No (bytes)

El informe del 4.32 decía que «ninguno de los 13 sitios de `libObj` que cargan `0x750a` es el que lo emite, así que la orden viene de otra
biblioteca». Contra bytes:

* `movw rX,#0x750a` (`47 f2 0a 0R`) aparece **solo en `libObj.so`** (22 coincidencias, todas en el grupo `0x67B3xx–0x67B5xx`). Las de
  `libmpr.so` y `libInfraMediaCommon.so` son **otras** constantes: `0x710a` (`0x1FB47C`), `0x7519` (`0x165328`), `0x760a` (`0x1250C`,
  `0x126DC`, `0x127D0`).
* El emisor es `0x67B4B0` (`mov.w r1,#0x3100` en `0x67B4D0`, `movw r2,#0x750a` en `0x67B4D4`, `blx 0xDE540` en `0x67B4D8`). Tiene
  **siete** llamantes (`bl 0x67b4b0`), y solo dos son el disparo:

| Sitio | Función | Cuándo |
|---|---|---|
| `0x67DD50`, `0x67DD58` | `pvt_ActionExeCaptureStart` | disparo inmediato (las dos variantes de `0x265`) |
| `0x67E2F6`, `0x67E320` | `pvt_ActionSelfTimer` (literal `0x67E238`) | fin de la cuenta atrás del autodisparador |
| `0x67B814` | `pvt_ActionSelfportraitTimer` (literal `0x67B794`) | autorretrato |
| `0x67B88A` | `pvt_ActionOrderStillRecTimer` (literal `0x67B842`) | grabación temporizada |
| `0x6708E8` | `pvt_ActionObjectAutoComposePanoramaSwingBackCmpEvt` (literal `0x6708B0`) | panorama |

Conclusión: **no hay una «ruta fuera de `libObj`»** que emita `0x750a`. La serie tiene que engancharse donde está (0x67DD50/58 para el
disparo inmediato, y 0x67E2F6/0x320 si se quiere el autodisparador), y el requisito es que la puerta deje pasar.

## 3. ¿0x109 = 1 es divergencia del emulador? La medición de la que salía no se sostiene

El informe del 4.32 se hizo con gdb sobre `libObj` con **base `0x5A84000` en `im.elf`**. En el emulador de la 4.34 esa base **no está
mapeada**:

* `x/8xw 0x6101bf0` en el invitado en marcha → `Cannot access memory at address 0x6101bf0`
  (`build/emu434/fb109b/herramientas/chk.gdb`, `p5.gdb`).
* `pmemsave` de la dirección física homónima `0x06101BF0` → 32 B a cero.
* Puntos de ruptura en `0x6101bf0` (entrada), `0x5ceac0c/0x5ceac10` (lectura de `0x109`), los siete sitios de `0x750a`, el emisor
  `0x60ff4b0` y el *thunk* de vtable `0x5c23f94`: **cero impactos en tres disparos** con la foto hecha
  (`build/emu434/fb109b/herramientas/p6.log`, `p7.log`, `p10.log`).
* El mismo gdb, en el mismo proceso, **sí** acierta en `av-cam` (`0x437b061c`, la decisión de la AE: `CTRL AE r0=0x1` en `p6.log`), y un
  punto de ruptura en la dirección donde estaba la CPU también acierta (`0x43990e7a`). El gdbstub funciona; lo que no está mapeado es `libObj`.
* El espacio de direcciones del *userland* que sí se observa es `0x40xxxxxx–0x4Dxxxxxx` (`R15=0x4004ee48`, `R14=0x40081058`,
  `R12=0x4da9fe48`, `R8=0x43fd6b08` en `info registers`); `VA 0x437B061C ↔ PA 0x837B061C` (delta `0x40000000`, comprobado por contenido).

Por tanto la lectura «0x109 = 1, línea 0x174» **no es reproducible**: la dirección usada no existe en el invitado. Se queda como
**NO_VERIFICADO**, y no sirve de base ni para corregir el modelo ni para mover el gancho. La prueba de bytes de §1 sí es definitiva en
cuanto a *qué* exige la función.

## 4. La otra mitad: el gancho de `av-cam` no se ejecuta en el emulador

Con «Focus Bracket» = `3` (`0x107020E = 01`) y paso `Grueso` (`0x107020F = 02`) escritos en la copia de RAM del Backup
(`qom-set /machine backup 107020E=01`, leído de vuelta con `estado`), en `build/emu434/fb109b`:

* Un pulso (`spc`) = **1 JPEG**. Repetido cinco veces, 1 por pulso (`DSC` de la SD: 0 → 1 → 2 → 3 → 4 → 5). Es el fallo de partida.
* Puntos de ruptura en `av-cam` `0x43adb5e6` (primitiva del paso), `0x43adb17a` (armado de la trama `1D`), `0x43adb15c` (encolado) y
  `0x438c6f68` (`Stage_EncodeJpeg_MainYC`, donde `focus_bracket_patch` engancha `fb_paso`): **cero impactos** en un disparo con foto
  (`build/emu434/fb109b/herramientas/p9b.log`).

Eso encaja con lo ya medido el 08-12 (§E5 de [arnes-a-emulador-20261208.md](arnes-a-emulador-20261208.md)): **el JPEG del emulador es el
`still-source` tal cual y no pasa por ningún proceso de imagen**. El gancho de fin de captura de Focus Bracket vive justo en la etapa de
codificación JPEG, así que **mientras el modelo no ejecute esa etapa no puede salir ninguna trama `0x1D`**, ni con la serie bien enganchada.

Es decir: aunque la puerta de `0x109` deje pasar, la mitad `av-cam` del movimiento de enfoque no se puede demostrar en QEMU con el modelo
de hoy. Son dos bloqueos distintos y hay que separarlos.

## 5. Lo que se añade al código (con prueba)

`scripts/g57/focus_bracket_serie.py` gana la **puerta de fábrica medida**: `puerta()` replica el orden de rechazos y `emular_puerta()`
ejecuta los **bytes reales** de `0x67DBF0` en Unicorn sustituyendo solo las funciones externas (constructores, `0x42AC00`, loggers y el
emisor `0x67B4B0`); las comparaciones, ramas y saltos son los del binario. `tests/g57/test_focus_bracket_puerta.py` (10 casos + 3 de
bytes) comprueba que las dos mitades coinciden, incluida la regresión:

```
python3 -m pytest tests/g57 -q      # 48 passed
ruff check scripts/g57 tests/g57    # All checks passed
```

Caso central: con `0x109 = 0` la función llega a `bl 0x67B4B0` desde `0x67DD58` (o `0x67DD50` con `0x265 = 2` y `[+0xd0c] == 0`); con
`0x109 = 1` **no dispara** y registra la línea `0x174`; con `0x109 ≥ 2`, la `0x16F`; con la lista sin `0x109`, la `0x16A`.

## 6. Límites y siguiente paso exacto

1. **NO_VERIFICADO**: el valor de `ParamList 0x109` en la cámara al disparar (§1). Es el dato que cierra la duda de si `0x109` es
   divergencia. Sin él no se toca el modelo.
2. **NO_VERIFICADO**: qué comprobación de la puerta falla hoy en el emulador. No se puede medir desde fuera porque `libObj` no es
   observable con el gdbstub (D-43f); se resuelve con una build de diagnóstico (un `udf`/marca en el rechazo) o cuando el modelo pueda
   leer el VA del proceso.
3. **ABIERTO**: la etapa `Stage_EncodeJpeg` no se ejecuta en el emulador (D-43g), así que `fb_paso` no puede emitir la trama `0x1D`.
   La serie de N tomas con el enfoque movido **no se puede demostrar en QEMU** hasta modelar esa etapa.
4. Mientras 2 y 3 no se cierren, la fila `FOCUS-BRACKET-EMU` de [PENDIENTES](../docs/PENDIENTES.md) queda abierta con este informe como
   origen.

## Evidencia

| Qué | Ruta |
|---|---|
| gdb: `libObj` inaccesible y `av-cam` accesible | `build/emu434/fb109b/herramientas/{chk,p5,p6,p10}.gdb`, `{p6,p10}.log` |
| gdb: barrido de 16 bases candidatas de `libObj`, sin impactos | `build/emu434/fb109b/herramientas/{p7.gdb,p7.log}` |
| gdb: ganchos de `av-cam` del paso de enfoque, sin impactos | `build/emu434/fb109b/herramientas/{p9.gdb,p9b.log}` |
| 1 pulso = 1 JPEG con FB = 3 y Grueso | `build/emu434/fb109b/api.sock` (SD `DSC*`), `build/emu434/fb109b/srv.log` |
| bytes de la puerta y de los literales | `scripts/g57/focus_bracket_serie.py` §puerta, `tests/g57/test_focus_bracket_puerta.py` |
| `captureStart` publica `0x109 = 0` | `analysis/functions/SystemEventIssuerCamera.captureStart.asm.txt` |
| el `/usr` del 4.34 conserva offsets y trae los ganchos de la serie | `build/cfw434/stage/stage/nflasha15_unpacked_unpacked/lib/libObj.so` (original) y `build/cfw434/stage/files/lib/libObj.so` (con cueva en `0x264ED8`) |
