# Focus Bracket: ¿quién consume `0x3100:0x750a`, y quién contesta el CMP de la serie?

12 de diciembre de 2026, sin cámara física. Continúa [cfw-432-emulador-20261208](cfw-432-emulador-20261208.md) § Focus Bracket
y [focus-bracket-serie-emu-20261209](focus-bracket-serie-emu-20261209.md). Máquina completa
(`work/auditoria-427-codex/scripts/emu/{completa,api}.py`), motor `~/.cache/a6000-emu/maq-pruebas`, NAND sellada de la
4.35 (`build/emu435/usb/escalera.nand`, sha256 `a4c84e40…`) y su `libObj` con la cueva de `focus_bracket_serie` y la
puerta `0x109` abierta.

## Resultado en seis líneas

1. **El pulso sí entra en `libObj`**: con las ventanas armadas y **sin** la aceleración de las ventanas, un pulso ejecuta
   `pvt_ActionExeCaptureStart` (`0x67DBF0`, 48 búsquedas de instrucción = 2 vueltas), el sitio del disparo inmediato
   `0x67DD58` (10 búsquedas) y **el emisor `0x67B4B0` (38 búsquedas)**. La premisa «el S2 del modelo no llega a `libObj`»
   era el efecto de `-accel tcg,thread=multi,tb-size=64` (D-43ak), que el arnés ponía por su cuenta.
2. **El consumidor de `0x3100:0x750a` no está en los bytes del invitado.** En `libScalarDaemon.so` el despacho
   `createProcessor(SDComMsg&)` saca el id con `SDComMsgUtil::getMessageId` (definido en `libsdcom.so`) y lo convierte en
   *clase* con una **tabla de rangos** (`0x163F04`); la clase `0x3100` construye
   `CommandProcessorFactoryAudio` → `createProcessor(0x3100)` → `CommandProcessorAudioSetParameters`. Ni `0x750a` ni el id
   `0x424` de la cabecera del paquete caen en ningún rango: si fueran el id despachado, el mensaje se tira como desconocido.
3. **Medido: la rama de Audio no se ejecuta** (0 búsquedas en `0x13A498` con el pulso) y la página del despacho
   (`0xF9E44`/`0xF9AE4`) **no llega a estar residente** ni 8 reintentos después del pulso (`build/emu435/diag750c`): el
   daemon no despacha ese mensaje.
4. **Por eso el CMP de la serie no se rearma**: `0x66DE44` espera un mensaje con el campo `0x9502 == 0xF000`; nadie lo
   manda, el tick (`0x131F28` → `0x67E2F6`) no vuelve a disparar y **un pulso da una toma** (2 pulsos = 2 JPEG, medido).
5. **La `0x109 = 1` no es divergencia del modelo**: el invitado no tiene ningún publicador de 1 (5 publicadores de
   `SysParamList::add(0x109, PrmNumber(0))` en `libScalarDaemon`, `captureStart` incluida) y el CFW abre la puerta
   (`0x67DC7E` `b 0x67DC90`). El valor en la cámara sigue `NO_VERIFICADO`: no hay volcado de `ParameterStorage` (146
   directorios de `analysis/camera-dumps/` sin `ParamList`/`ParameterStorage`/`PARAMID_STS_SPINAL`).
6. **No hay «otra ruta» que enganchar**: `0x750a` se emite solo desde `libObj 0x67B4B0` y es el pulso el que lo ejecuta.
   Lo que falta es **quién contesta** (`0x9502`); con eso, la serie de 3 y las tramas `0x1D` son el mismo problema que
   D-43ae/D-43g.

## 1. RE del consumidor, contra bytes

Herramientas: `capstone` 5.0.7 y `pyelftools` sobre los ficheros del `/usr` del invitado
(`firmware/extracted/fw321/.../lib/libScalarDaemon.so`, sha256 `ca28cbf4…`; `libsdcom.so`). El espacio de trabajo de REA
(`analysis/rea-independent/input/`) solo tiene `av-cam*.bin`, así que REA no puede responder por estas dos bibliotecas; lo
decisivo va contra bytes y símbolos dinámicos, y la ejecución se mide en QEMU.

| Sitio (`libScalarDaemon.so`) | Qué es (símbolo dinámico) |
|---|---|
| `0xF9E44` | `CommandProcessorFactory::createProcessor(SDComMsg&)` — entrada del despacho |
| `0xF9AE4` | `CommandProcessorFactory::createProcessor(MESSAGE_ID)` — el escalón (`0xF9B6E` es su `cmp.w r0,#0x3100`) |
| `0xF9A94` | `CommandProcessorFactory::getMessageCategoryId(MESSAGE_ID)` — tabla de rangos |
| `0x163F04` | la tabla: 18 entradas de 12 B `{clase, id_min, id_max}` + centinela `0xFFFF` |
| `0xD22C0` (PLT) | `SDComMsgUtil::getMessageId(SDComMsg*, uint16_t*)` — vive en `libsdcom.so` |
| `0x13A498` | `CommandProcessorFactoryAudio::createProcessor` — la clase `0x3100` |
| `0xD3230` (símbolo) | `CommandProcessorAudioSetParameters::CommandProcessorAudioSetParameters()` |

La tabla, leída de bytes (`0x163F04`), da `clase 0x0000 → ids 0x0000..0x0011`, `0x1000 → 0x1000..0x1041`, `0x0060..`,
`0x0120..`, `0x0200..`, `0x0300..`, `0x0400 → 0x0400..0x0401`, `0x0500 → 0x0500..0x0506`, `0x0600..`, `0x0700..`, `0x0800..`,
`0x3000 → 0x3000..0x300D`, **`0x3100 → 0x3100..0x3104`** y `0xF000 → 0xF000..0xF003`. **`0x750a` no está en ningún rango**, y
`0x424` tampoco. El id que viaja en la cabecera que arma `libObj 0x131BCC` es `0x424` (`strb r2,[r4,#2]` = `0x24`;
`strh r3,[r4,#4]` = `0x0424`, con `uxth` del mismo argumento), y `0x3100`/`0x750a` van en el **payload** de 20 B que copia a
`r4+8`. Es decir: el paquete del objeto lleva un id que la tabla del daemon no conoce, y la clase `0x3100` que sí conoce
solo se alcanzaría si el id despachado fuera `0x3100`, que es el primer campo del payload.

Consecuencia, sin depender de cuál de los tres números sea «el id»: **el daemon no puede contestar `0x9502`** por esta vía.
Lo que construiría si el id fuera `0x3100` es un `CommandProcessorAudioSetParameters` (parámetros de audio), no una toma.

## 2. Medición en QEMU: ¿llega el mensaje? ¿lo despacha alguien?

Dos corridas con la palanca `207` (`watch-calida`, ventanas de 64 B armadas por firma del fichero) y **sin**
`-accel tcg,thread=multi,tb-size=64`:

* `build/emu435/diag750b` — 6 ventanas (`puerta_0x67dbf0`, `sitios_0x67dd50`, `emisor_0x67b4b0`,
  `daemon_sdcom_0xf9e44`, `daemon_despacho_0xf9ae4`, `daemon_audio_0x13a498`), 2 pulsos de 1500 ms, `lens=ekit`.
* `build/emu435/diag750c` — `emisor`, `cueva`, `tick` y las tres del daemon, 1 pulso + **pulso de control tras rearmar**
  (`--arma-tras-pulso`, 8 intentos por ventana).

| Ventana | `diag750b` búsquedas | Lectura |
|---|---|---|
| `puerta_0x67dbf0` | **48** (24 PCs × 2) | el portón corre **una vez por pulso** |
| `sitios_0x67dd40` | **10** (5 PCs × 2): `…D40, D42, D56, D58, D5C` | rama del disparo **inmediato** (`0x67DD56/58`), no la de `[+0xD0C]` (`0x67DD50`) |
| `emisor_0x67b4b0` | **38** (19 PCs × 2) | **el mensaje `0x3100:0x750a` se emite**, dos veces |
| `daemon_audio_0x13a498` | **0** | la clase `0x3100` **no se construye** |
| `daemon_sdcom_0xf9e44` | no armada: «la firma … no esta en la DDR» | la página del despacho no estaba residente |
| `daemon_despacho_0xf9ae4` | no armada (ídem) | ídem |

En `diag750c`, tras el pulso y **8 reintentos** (con latido, ~25 s): `0xF9E44` y `0xF9AE4` siguen sin estar en la DDR
(`serie.json → rearma`), es decir **la página del despacho no se toca nunca**. El pulso de control de esa corrida hizo su
JPEG (`EXP_READY` 1) pero el emisor no se contó porque la ventana se armó sobre una copia que el invitado estaba
**escribiendo** (`pa=0x843684b0`, escrituras con `pc=0x4017C9B0`), no ejecutando: en `diag750b` la ventana cayó en la copia
que corre (`pa=0x8cb644b0`, PCs `0x060824b0…`). Es la limitación de D-43aa otra vez, y no contradice a `diag750b`.

Los ajustes se leyeron de vuelta antes y después del pulso en `diag750b` (`0x107020E=01`, `0x107020F=02`) y en `diag750c`
además `0x107010E=02` (modo de autodisparador «sin autodisparador», que es lo que exige `0x67DD40`: `cmp r1,#2`),
`0x10708FF=00c8b2d3` y `0x1070900=00` (los otros dos ids que `pvt_ActionSetSelfTimerModefromBackup` `0x688684` copia a
`[+0x1a0]`/`[+0x1a4]`; **qué significan esos bytes es `NO_VERIFICADO`**: `0x00c8b2d3` no parece un periodo en ms).

Capturas y otros contadores:

| Corrida | pulsos | `S2REQ`/`EXP_READY` | JPEG nuevos | celda de la cueva |
|---|---|---|---|---|
| `diag750b` | 2 | 2 / 2 | 2 (`DSC03047`, `DSC03048`) | no concluyente (`parece_celda: false`) |
| `diag750c` | 1 + control | 1 / 1 | 1 (`DSC03049`, t=43,2 s = el pulso de control) | — |

D-43an **no se reprodujo** en estas dos corridas: el handshake se completó y el JPEG se escribió
(`DCIM/10140102/DSC03047.JPG`, `DSC03048`, `DSC03049`).

Tramas `0x1D`: **0** en las dos (11 tramas de arranque en `diag750b`); la etapa de codificación de `av-cam`
(`codifica_0x438c6f68`) no estaba armada en estas corridas, así que no se puede decir si corrió.

## 3. Decisión sobre la `0x109`

* **No es divergencia del modelo.** Nadie en el invitado escribe 1: los cinco publicadores de `libScalarDaemon`
  (`0xE35F4`, `0xE3636`, `0xE3676`, `0xE36FE` = `captureStart`, `0xF2348`) son `PrmNumber(0)` + `SysParamList::add(0x109, …)`
  (`0xD1450` = `PrmNumber(int)`, `0xD1F68` = `SysParamList::add`), y el barrido de `movw r1,#0x109` (`40 f2 09 11`) en el
  `/usr` da 215 coincidencias en `lib/` (7 en `libScalarDaemon`, en esos sitios).
* **La puerta ya no decide nada en la 4.35**: `0x67DC7E` está parcheado `b 0x67DC90` (bytes del `libObj` instalado). Con
  un pulso, la puerta se ejecuta y **pasa**, así que la serie no depende de la `0x109`.
* **En la cámara sigue `NO_VERIFICADO`.** `analysis/camera-dumps/` (146 directorios) no tiene `ParameterStorage` ni
  `ParamList` ni `PARAMID_STS_SPINAL`; lo que falta es la lectura de la orden del §5.

## 4. Dónde se pierde el mensaje (respuesta a la pregunta exacta)

1. **¿Llega al despachador `0xF9B6E`?** No se puede ver directamente —la página no se arma ni después del pulso—, pero la
   rama que sí se puede vigilar (`0x13A498`, la clase `0x3100`) tiene **cero** ejecuciones después del pulso, y el despacho
   no llega a residir: el daemon no procesa ese paquete.
2. **¿Qué haría con `0x750a`?** Nada: el id se resuelve con la tabla de rangos y `0x750a` no está en ninguno; el id de la
   cabecera (`0x424`) tampoco. La única clase que encaja es `0x3100` (payload) y lleva a `CommandProcessorAudioSetParameters`.
   No hay `ldr` de literal ni segundo salto que busque `0x750a`: no existe ese consumidor.
3. **¿Dónde se pierde?** No en la cola: el paquete se emite (el emisor corre). Se pierde en el **receptor**: el
   `CommandProcessorFactory` del daemon no tiene clase para ese id. Y quien espera la respuesta (`0x66DE44`) no la recibe
   nunca, así que el tick no se rearma.

## 5. Lo que hay que pedir a la cámara (orden exacta, solo lectura)

El dato que falta es **quién contesta al pedido de captura del objeto**. Dos lecturas, en este orden:

1. **`/usr/lib/libsdcom.so` y `/usr/lib/libScalarDaemon.so` de la cámara** (para descartar que el `/usr` de la 4.34/4.35
   difiera del de la 3.21 en estos sitios). Es una copia de ficheros por la shell del actualizador, solo lectura:
   `sha256sum /usr/lib/libsdcom.so /usr/lib/libScalarDaemon.so` y `cp` de los dos a la SD. **Qué se obtiene:** confirmar la
   tabla de clases y el despacho (`0x163F04`, `0xF9E44`, `0xF9AE4`, `0x13A498`) con los bytes de la cámara.
2. **Una toma con Focus Bracket = 3 y paso Grueso en la cámara**, con la lectura de la cola OSAL del objeto
   (`0x7A0020`) o del mensaje que llega a `libObj` con el campo `0x9502`: es el mensaje que rearma el tick. Sin esa traza,
   modelar al que contesta es inventar.

Mientras no exista (1) y (2), lo que el emulador puede demostrar es lo que demuestra hoy: el pulso emite el pedido y
completa **una** toma por pulso; la serie de 3 no se puede cerrar sin el que contesta.

## 6. Divergencias y correcciones

* **D-43ak → CERRADA**: la causa de «con ventanas armadas la cámara no dispara» era la opción
  `-accel tcg,thread=multi,tb-size=64` que el arnés añadía sola. Sin ella, `diag750b` ejecuta portón, sitios y emisor y
  saca 2 JPEG con 2 pulsos. El arnés ya no la pone: `--acelera` la pide (`opciones_extra`, con prueba).
* **D-43ai / D-43aj, corregidas en su evidencia**: el emisor **sí** se ejecuta (38 búsquedas) con un pulso; lo que no hay
  es consumidor en los bytes (nueva fila **D-43ao**).
* **D-43ac**: el «1» de la `0x109` de la sesión M no bloquea nada (puerta parcheada); su parte metodológica sigue vigente.

## 7. Evidencia

| Qué | Ruta |
|---|---|
| Corrida con el pulso entrando en `libObj` (2 pulsos, 6 ventanas, sin aceleración) | `build/emu435/diag750b/{serie.json,serie.jsonl,watch-caliente.txt,qemu.log,qemu-trace.log}` |
| PCs del portón, sitios y emisor (×2) | `build/emu435/diag750b/watch-caliente.txt` |
| Corrida de rearme tras el pulso (la página del despacho no llega) | `build/emu435/diag750c/{serie.json,serie.jsonl,watch-caliente.txt}` |
| Ajustes leídos de vuelta (incluye `0x107010E`) | `build/emu435/diag750{c,b}/serie.json → ajustes_*` |
| Bytes del despacho y tabla de clases | `firmware/extracted/fw321/firmware.tar_unpacked/0700_part_image/dev/nflasha15_unpacked_unpacked/lib/libScalarDaemon.so` (`0xF9E44`, `0xF9AE4`, `0xF9A94`, `0x163F04`, `0x13A498`) |
| `getMessageId` (campo del id) | `…/lib/libsdcom.so` (`0xE3F2`, `0x11A1E`) |
| Publicadores de `0x109` | `…/lib/libScalarDaemon.so` (`0xE35F4`, `0xE3636`, `0xE3676`, `0xE36FE`, `0xF2348`) |
| Puerta abierta y sitios con la cueva | `build/cfw435/stage/files/lib/libObj.so` (`0x67DC7E`, `0x67DD50/58`, `0x66DF4E`) |
| Arneses | `scripts/g57/serie_435.py` (`opciones_extra`, `rearma_caliente`, ventanas del daemon), `tests/g57/test_serie_435.py` |
