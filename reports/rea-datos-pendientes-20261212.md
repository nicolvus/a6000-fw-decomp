# Tanda REA 12-12-2026: los datos que el emulador y el CFW necesitan y que **sí** están en los bytes

Sesión de extracción en lote con el demonio REA (`analysis/rea-independent/bin/session_daemon.py` + `q.py`) sobre
`analysis/rea-independent/input/av-cam.bin` (sha256 `b60c845c…`, VA base `0x43541000`, `raw-binary` ARM, análisis en frío
**483,1 s**) y, para las bibliotecas, bytes a pelo con **Capstone 5.0.7 + pyelftools** sobre el `/usr` del invitado
(`firmware/extracted/fw321/…/nflasha15_unpacked_unpacked/`, 731 ficheros, 123 MB). Sin cámara física, sin push.

Criterio de cada punto: la pregunta, dónde está (fichero, offset, VA), **los bytes** que lo prueban, y el veredicto
(`VERIFICADO` / `INFERENCIA` / `NO_VERIFICADO`). Cuando el dato es de ejecución real (valor de Backup en NAND, trazas,
térmicas) se dice `NO_VERIFICADO` con la orden exacta de solo lectura.

Artefactos: `scripts/rea_tanda20261212/` (todo el código de la tanda) · `reports/evidence/rea-datos-20261212/`
(guiones `q-*.json` del demonio, sus `*.jsonl`, tablas volcadas y el pseudo-C de Ghidra).

---

## 0. Tres correcciones de método que cambian conclusiones anteriores

| # | Qué se creía | Qué dicen los bytes | Consecuencia |
|---|---|---|---|
| M1 | «El valor `0xF000` no aparece como constante, luego nadie lo escribe» | `mov.w r1, #0xf000` es **`4f f4 70 41`** (MOV inmediato T2, alias de `ORR r1,pc,#imm`), **no** un `movw`. Un barrido de `movw` no lo ve. En el `/usr` el patrón da **513** `mov.w rX, #0xf000` y **128** `cmp rX, #0xf000` (decodificado por patrón de bytes; incluye algún acierto espurio en zonas de datos, por eso lo que decide son los 358 sitios del §1.2, contados uno a uno con Capstone). | El escritor de `0xF000` estaba a la vista todo el tiempo: son los constructores de respuesta de `libObj`. Ver §1. |
| M2 | «`0x750a` no tiene consumidor en los bytes» (D-43ao, informe del 750a §4.2) | **Sí lo tiene**: `libObj` `0x989A54` hace `GetCategoryId()==0x3100 && GetMessageId()==0x750a` (`0x989A6C` `b4 f5 44 5f`, `0x989A74` `47 f2 0a 53`, `0x989A78` `98 42`). | El mensaje del S2 tiene receptor. Lo que falta es que **llegue** (o el remitente del ack), no el consumidor. |
| M3 | «`libObj` `0x806B24` es `InfraInput`» | `0x806B24` **no es una entrada de función**: es el `blx 0xE2460` de un sitio; la función que lo contiene empieza en **`0x806AF0`** y acaba en `0x806EAC` (`.ARM.exidx`). | Las citas deben ser `libObj 0x806AF0` (función). Mismo error de etiqueta que D-43ae tuvo con la VA de la ventana. |

---

## 1. P1 — Quién contesta `0x9502 = 0xF000` al CMP de `libObj 0x66DE44`

### 1.1 El consumidor, byte a byte

`libObj.so` (sha256 `8e8a937a…`), función **`0x66DE44`..`0x66DFF4`** (`.ARM.exidx`); el `cmp` **no** está en la entrada:

| VA (fichero = VA) | Bytes | Instrucción | Qué es |
|---|---|---|---|
| `0x66DE72` | `28 46` | `mov r0, r5` | el objeto-filtro |
| **`0x66DE74`** | **`49 f2 02 51`** | `movw r1, #0x9502` | **id del parámetro** |
| `0x66DE78` | `07 f1 34 02` | `add.w r2, r7, #0x34` | &salida |
| **`0x66DE7C`** | **`dc f5 34 f8`** | `bl 0x449EE8` | `MWF::ObjMsg::GetParam` + comprobación de tipo |
| **`0x66DE94`** | **`b2 f5 70 4f`** | `cmp.w r2, #0xf000` | **el CMP** |
| `0x66DE98` | `3a d0` | `beq 0x66DF10` | rama «éxito» (`[+0x1c8]=0`, `str 0x1b8`, `bl 0x131F28` = el tick) |

El accesor local `0x449EE8` es `GetParam(id)` + tipo: `0x449EE8` `40 68` (`ldr r0,[r0,#4]`), `blx 0xE0C68`
(`MWF::ObjMsg::GetParam(unsigned) const`), `bl 0x13E1FC`, `07 28` (`cmp r0,#7` = `Param::Type` 7 = int/u32),
`blx 0xDE360` (`ParamStd_Template<int,7>::GetValue()`), `str r0,[r4]`.

### 1.2 Quién **escribe** el parámetro `0x9502`

`0x9502` es un parámetro de resultado de `MWF::ObjMsg`. En todo el `/usr` (731 ficheros) **solo `libObj.so` nombra
`0x9502`**: 471 sitios `movw` en `.text`, ninguno fuera (barrido `scan_ids.py`). Reparto por accesor:

| Accesor | Símbolo dinámico | Sitios |
|---|---|---|
| `0xE01A8` | `MWF::ObjMsg::AddParam(unsigned, Param const&)` | **357** (escritura) |
| `0xE1364` | `MWF::ObjMsg::AddParam(unsigned, Param const*)` | 1 |
| `0x449EE8` | local: `GetParam` + tipo 7 (u32) | 67 |
| `0xE0C68` | `MWF::ObjMsg::GetParam(unsigned) const` | 16 |
| `0xDE688` | `MWF::ObjMsg::GetParam(unsigned, Param::Type) const` | 16 |
| otros (en colas de log, `0x67A276`…) | — | 14 |

Y el **valor** lo pone el constructor de `ParamStd_Template<int,7>` con `mov.w #0xf000`:

| VA `libObj.so` | Bytes | Instrucción | Nota |
|---|---|---|---|
| `0x4D41A6` | `7d b9` | `cbnz r5, +` | rama de error |
| **`0x4D41A8`** | **`4f f4 70 41`** | **`mov.w r1, #0xf000`** | valor OK |
| `0x4D41AC` | `07 f1 08 00` | `add.w r0, r7, #8` | &param |
| `0x4D41B0` | `0a f4 2c ef` | `blx 0xDF00C` | `ParamStd_Template<int,7>::ParamStd_Template(int)` |
| **`0x4D41B6`** | **`49 f2 02 51`** | `movw r1, #0x9502` | id |
| `0x4D41BA` | `07 f1 08 02` | `add.w r2, r7, #8` | &param |
| **`0x4D41BE`** | **`0b f4 f4 ef`** | `blx 0xE01A8` | **`AddParam(0x9502, 0xf000)`** |
| `0x4D41C8` | `41 f2 01 01` | `movw r1, #0xf001` | variante NG (mismo `AddParam(0x9502)`) |

Recuento sobre los 358 sitios `AddParam(0x9502)` (`clasifica9502.py` + `lit9502.py`): **261** van precedidos de
`mov.w r1,#0xf000`, **57** de `#0xf001`, 40 con otro valor. Es decir: **`0x9502` es el código de resultado del ack
(0xF000 = OK, 0xF001 = NG)**, y lo escriben los respondedores de `libObj`.

### 1.3 Qué mensaje espera de verdad: **(0x3100, 0x753F)**, no `0x750A`

El llamador del handler está localizado con un barrido de `bl` sin desincronizar (`blscan.py`, decodifica los 4 bytes en
cada posición par y compara el destino):

| VA `libObj.so` | Bytes | Instrucción | Qué es |
|---|---|---|---|
| `0x69A7F8` | `97 f6 07 f4` | `bl 0x13200A` | lee `[this+0x14]` → `0xDBD1C` |
| **`0x69A800`** | **`47 f2 3f 53`** | **`movw r3, #0x753f`** | **id del mensaje que se busca** |
| `0x69A7FC` | `4f f4 44 52` | `mov.w r2, #0x3100` | categoría |
| `0x69A808` | `af f5 3c fd` | `bl 0x44A284` | construye el **filtro** (vtbl `0x00CD07A0`; cuerpo `0x44A240`: `GetCategoryId`/`GetMessageId` y guarda el mensaje en `[this+4]` si casa `0x3100`/`0x753F`) |
| **`0x69A810`** | **`d3 f7 18 fb`** | **`bl 0x66DE44`** | el handler del §1.1 |

`0x753F` aparece **solo 3 veces en todo el `/usr`, las tres en `libObj.so`**: `0x6922A8` (entrada de tabla de despacho),
`0x66DF90` (el propio handler **emite** `(0x3100,0x753F)` con `bl 0x68D49C`, parámetro `0x18F`) y `0x69A800` (el filtro).

El mensaje del S2 (`0x67B4B0`, VA `0x67B4D0` `4f f4 44 51` = `mov.w r1,#0x3100`, `0x67B4D4` `47 f2 0a 52` =
`movw r2,#0x750a`, y `AddParam(0x9836)` en `0x67B4F4`/`0x67B516`/`0x67B536`) **sí tiene consumidor**: `0x989A54`.

### 1.4 Veredicto P1

| Pregunta | Respuesta | Fichero+offset+bytes | Veredicto | Qué desbloquea |
|---|---|---|---|---|
| ¿Quién escribe `0x9502 = 0xF000`? | Los constructores de respuesta de `libObj`: `mov.w r1,#0xf000` + `ParamStd_Template<int,7>` + `AddParam(0x9502,…)`; 261 sitios con 0xF000 y 57 con 0xF001 | `libObj.so` `0x4D41A8` `4ff47041`, `0x4D41B0` `0af42cef`, `0x4D41B6` `49f20251`, `0x4D41BE` `0bf4f4ef` | **VERIFICADO** | El ack no es un valor «mágico»: es el código de resultado estándar. Un HLE del ack **solo** es legítimo como `0x9502=0xF000`, y ahora se sabe que es el idioma del firmware, no una invención |
| ¿Quién contesta al pedido del S2? | Dentro del `/usr` **nadie**: el emisor pide `(0x3100,0x750a)` y espera `(0x3100,0x753F)` con `0x9502=0xF000`; `0x753F` solo existe en `libObj` (emisor, filtro y tabla) → el respondedor es un par **fuera de esta imagen** | `0x69A800` `47f23f53`; `0x753F` × 3 (solo `libObj`) | **NO_VERIFICADO** (par externo) | Explica D-43ao sin inventar: el daemon `libScalarDaemon` **tampoco** puede (0x753F no cae en ningún rango de su tabla, §2) |
| ¿Y el `0x750A`? | Tiene consumidor en bytes: `libObj 0x989A54` (`0x3100` + `0x750a`) | `0x989A6C` `b4f5445f`, `0x989A74` `47f20a53`, `0x989A78` `9842` | **VERIFICADO** (corrige «no hay consumidor») | Si el emulador entrega el mensaje a la cola correcta, hay a quién entregárselo |
| ¿La cola `0x7A0020` lleva esto? | No consta: los tres emisores de `0x7A0020` localizados en `av-cam` (`0x43592230`, `0x435ACC54`, `0x435656CC`) son de teclas; ni `0x9502` ni `0x753F` aparecen en `av-cam.bin` (0 sitios) | `av-cam.bin`: 0 `movw #0x9502`, 0 `#0x753f` | **VERIFICADO** (negativo) | La traza que falta es la de `libObj`→par, no la de la tecla |

**Orden exacta de solo lectura para cerrar el resto** (no se puede sacar de los bytes que hay):

```
# 1) identificar el par SDCom: en la cámara, con el disparador, volcar la cola del objeto
#    (misma técnica de la sonda A6K_WATCH_CALIDA, no gdbstub):
cat /proc/kmsg | grep -i sdcom          # o el anillo de log con WLALL
# 2) confirmar que el par vive fuera del /usr: comparar los módulos que faltan
sha256sum /usr/lib/libObj.so /usr/lib/libsdcom.so /usr/lib/libScalarDaemon.so   # copiar los tres a la SD
# 3) valor real del ack en una toma con Focus Bracket = 3 (paso Grueso):
#    lectura de 4 B en el parámetro 0x9502 del ObjMsg que llega a 0x66DE74
```
Bloqueo declarado: nflasha0 no está en ningún respaldo (`knowledge/CURRENT.md`, «Bloqueos y límites de evidencia»); si
el par vive ahí, no se puede leer sin un volcado nuevo.

---

## 2. P2 — Tabla de despacho de `libScalarDaemon` y si alguna ruta usa el id como dato

`libScalarDaemon.so` (sha256 `ca28cbf4…`), 7342 símbolos dinámicos; `.plt` ARM (mapeada con `plt.py`: 3246 stubs
`{add ip,pc,#imm; add ip,ip,#imm; ldr pc,[ip,#imm]!}` → `r_offset` de `.rel.plt` → nombre).

### 2.1 La tabla de categorías (`getMessageCategoryId`, `0xF9A94`; tabla **`0x163F04`**)

Entrada de **12 B**: `{u32 clase, u16 min, u16 pad, u16 max, u16 pad}`. Lectura del bucle (`0xF9AA2`–`0xF9AB6`):
`ldr r2,[r3]` (max, `r3`=entrada+8), `cmp r1,r2; bgt`, `ldr r2,[r3,#-4]` (min), `cmp r1,r2; bge` → devuelve
`ldr r4,[r3,#-8]` (clase); centinela `0xFFFF` (`0x163FDC`).

| idx | VA | clase | min | max |
|---|---|---|---|---|
| 0 | `0x163F04` | `0x0000` | `0x0000` | `0x0011` |
| 1 | `0x163F10` | `0x1000` | `0x1000` | `0x1041` |
| 2 | `0x163F1C` | `0x2000` | `0x2000` | `0x2032` |
| 3 | `0x163F28` | `0x0060` | `0x0060` | `0x0064` |
| 4 | `0x163F34` | `0x0070` | `0x0070` | `0x0074` |
| 5 | `0x163F40` | `0x0120` | `0x0120` | `0x012D` |
| 6 | `0x163F4C` | `0x0140` | `0x0140` | `0x0146` |
| 7 | `0x163F58` | `0x0160` | `0x0160` | `0x0161` |
| 8 | `0x163F64` | `0x0200` | `0x0200` | `0x0203` |
| 9 | `0x163F70` | `0x0300` | `0x0300` | `0x0301` |
| 10 | `0x163F7C` | `0x0400` | `0x0400` | `0x0401` |
| 11 | `0x163F88` | `0x0500` | `0x0500` | `0x0506` |
| 12 | `0x163F94` | **`0xF000`** | `0xF000` | `0xF003` |
| 13 | `0x163FA0` | `0x0600` | `0x0600` | `0x0610` |
| 14 | `0x163FAC` | `0x0700` | `0x0700` | `0x0707` |
| 15 | `0x163FB8` | `0x0800` | `0x0800` | `0x0811` |
| 16 | `0x163FC4` | `0x3000` | `0x3000` | `0x300D` |
| 17 | `0x163FD0` | `0x3100` | `0x3100` | `0x3104` |
| — | `0x163FDC` | `0xFFFF` centinela | | |

`0x750A` y `0x424` no caen en ningún rango (`0x750A` > `0x3104` y < `0xF000`; `0x424` < `0x500` y > `0x401`).

### 2.2 Clase → procesador (`createProcessor(MESSAGE_ID)` `0xF9AE4`)

`blx 0xCF06C` = `getMessageCategoryId` (PLT) y luego una escalera de `cmp.w r0,#clase`; cada bloque construye el
*factory* en pila, llama a su `createProcessor(id)` y lo destruye:

| clase | bloque | factory | `createProcessor` |
|---|---|---|---|
| `0x0000` | `0xF9B80` | `CommandProcessorFactoryCommon` | `0xFA8F1` |
| `0x0060` | `0xF9BBC` | `...SystemSound` | `0x12641D` |
| `0x0070` | `0xF9BDA` | `...Player` | `0x120CC5` |
| `0x0120` | `0xF9BF8` | `...CameraSequence` | `0x11E199` |
| `0x0140` | `0xF9C16` | `CommandProcessorFactorySA` | `0x1222CD` |
| `0x0160` | `0xF9C34` | `...ImageFilter` | `0x124139` |
| `0x0200` | `0xF9C52` | `...Sensor` | `0x126541` |
| `0x0300` | `0xF9C70` | `...Media` | `0x127285` |
| `0x0400` | `0xF9C8E` | `...Indicator` | `0x128FE5` |
| `0x0500` | `0xF9CAC` | `...Cec` | `0x128C7D` |
| `0x0600` | `0xF9CE8` | `...Display` | `0x12AF55` |
| `0x0700` | `0xF9D06` | `...Caution` | `0x1309FD` |
| `0x0800` | `0xF9D24` | `...UI` | `0x130B59` |
| `0x1000` | `0xF9B9E` | `...Camera` | `0x108F11` |
| `0x3000` | `0xF9D42` | `...Movie` | `0x134995` |
| `0x3100` | `0xF9D60` | `...Audio` | **`0x13A498`** |
| `0xF000` | `0xF9CCA` | `...System` | `0x12942D` |
| ~~`0x2000`~~ | **no existe** | — | la tabla mapea `0x2000..0x2032` pero **no hay `cmp.w r0,#0x2000`** en `0xF9AE4..0xF9D95`: esa clase cae en el `0x0xF9D78` (log «no soportado», devuelve 0) |

### 2.3 ¿Alguna ruta usa el id como dato? — `CommandProcessorFactoryAudio` `0x13A498`

```
0x13A498  98 b5                  push {r3,r4,r7,lr}
0x13A49A  43 f2 01 13            movw r3, #0x3101
0x13A49E  99 42                  cmp  r1, r3
0x13A4A2  06 d0                  beq  0x13A4B2      -> new(0x34) + AudioGetParameters
0x13A4A4  01 33                  adds r3, #1        (0x3102)
0x13A4A6  99 42                  cmp  r1, r3
0x13A4A8  0a d0                  beq  0x13A4C0      -> new(0x34) + AudioGetSupportedParameters
0x13A4AA  b1 f5 44 5f            cmp.w r1, #0x3100
0x13A4AE  15 d1                  bne  0x13A4DC      -> return 0
0x13A4CE  4c 20                  movs r0, #0x4c
0x13A4D6  98 f7 ac ee            blx  0xD3230       CommandProcessorAudioSetParameters::ctor
```
El id se **compara**, nunca se indexa ni se guarda: los ids `0x3103`/`0x3104` están en el rango de la clase pero el
factory devuelve 0. Barrido de los 18 factories (`fabricas.py`): todos son escaleras de comparación (`cmp`/`sub.w`+`cmp`);
la única excepción a revisar es `CommandProcessorFactoryCamera` (`0x108F10`), que hace `mov r4, r1` — el id se conserva
en un registro, sin que se haya probado que se use como dato (los `.so` no traen `.symtab`, solo `.dynsym`).

### 2.4 Veredicto P2

| Pregunta | Respuesta | Evidencia | Veredicto | Qué desbloquea |
|---|---|---|---|---|
| ¿Qué clase va a qué procesador? | Tabla de 18 clases (§2.1) y switch de 17 factories (§2.2); `0x2000` está en la tabla y **no** en el switch | `0x163F04`; `0xF9AE4` | **VERIFICADO** | Se puede predecir a dónde va cualquier id sin ejecutar |
| ¿Se usa el id como dato? | No en Audio (solo `cmp`, y `0x3103/4` devuelven 0); pendiente `CommandProcessorFactoryCamera` | `0x13A498` | **VERIFICADO** para Audio · **INFERENCIA** para Camera | Un HLE del despacho puede ser una tabla (clase,id)→objeto sin miedo a perder semántica |
| ¿Puede el daemon contestar `(0x3100,0x753f)`? | No: `0x753F` no cae en ningún rango, y la clase `0x3100` solo llega a Audio | tabla §2.1 | **VERIFICADO** (negativo) | Cierra la vía «el ack lo da `libScalarDaemon`»: hay que buscar el par (§1.4) |

---

## 3. P3 — El id de Backup del ISO

### 3.1 Lo que sí está (y es lo que hay que fijar): el **código** de ISO, no un Backup

`av-cam.bin`: la tabla de ISO del módulo está en **VA `0x43BC48E0`** (fichero `0x6838E0`), 45 entradas `u32`, seguida
de otros datos:

| índice | valor | índice | valor | índice | valor |
|---|---|---|---|---|---|
| `0x1E` | 8000 | `0x21` | 16 000 | `0x24` | 32 000 |
| `0x1F` | 10 000 | `0x22` | 20 000 | `0x25` | 40 000 |
| `0x20` | 12 800 | **`0x23`** | **25 600** | `0x26` | 51 200 |

Bytes de la entrada: `0x43BC48E0 + 4*0x23 = 0x43BC496C` → `00 64 00 00` = 25 600; `0x43BC4970` → `00 7D 00 00` (32 000).
El mapeo código→Sv es `0x43B074F2` (`cmp #0x2c` / `it hs` / `movhs #0x2c`, ampliado a `0x2f` por `iso_avcam_patch`).

Según la documentación del repo (VERIFICADO allí, **no re-verificado aquí**): `PARAMID_ISO_SPEED_RATE = 0x951E`,
`_MIN/_MAX = 0x96FE/0x96FF`, `_SET = 0x9701/0x9702`, `_ACT = 0x9704/0x9705`, `MENU_STD_RANGE_MIN/MAX = 0x989E/0x98A1`
(`docs/gui/g41-iso-expandido-409600.md` §«Ids numéricos»). El ISO llega a `libObj` por el conversor `0x9AA134`
(mensaje tipo 4, id `0x1002`, `[+0x14]` = código ISO) y se guarda en `0x951E`; **`av-cam` no lo lee de Backup** (0 sitios
de `0x951E` en `av-cam.bin`).

### 3.2 Quién escribe el ISO en los ajustes

* La **GUI del CFW** no escribe ningún Backup de ISO: `scripts/gui/iso_avcam_patch.py` (tabla de `av-cam`),
  `iso_libobj_patch.py` (códigos de modelo `0x4B…0x50` en `libObj`), `iso_list_patch.py` (lista del menú en
  `CautionConfig`) y `iso_max_patch.py` (MAX) — ninguno publica un id de Backup.
* El emulador tiene una tabla de ids de ajuste (`0x1070xxx`) en `scripts/emu/camara.py:59-68` y
  `scripts/g57/serie_435.py:476`: `0x1070107` (High ISO NR), `0x107020C/0D/0E/0F/10/11/19/1A`, `0x107010E`,
  `0x10708FF`, `0x1070900` — **no hay ninguno de ISO**.
* Coherencia detectada (a revisar): la calibración citada en `g41` para la tabla de nombres `PARAMID_*`
  (`libObj 0xfdc144`, índice = id − `0x9500`) **no se reproduce**: `idx 0x1E` → puntero `0x00DE893A` →
  `"DefInfraStillPool::MSGID_GET_CONTENT_COUNT_IN_FO…"`, `idx 0x1FE` → `"MPR::ER_NOT_SUPPORT"`. Esa tabla es de
  **MSGID**, no de PARAMID.

### 3.3 Veredicto P3

| Pregunta | Respuesta | Fichero+offset+bytes | Veredicto | Qué desbloquea |
|---|---|---|---|---|
| ¿Qué campo lee `av-cam` para el ISO? | Un **código** de índice (0…0x2C/0x2F) que llega por mensaje/parámetro; la tabla código→ISO es `0x43BC48E0` | `av-cam.bin` `0x43BC496C` = `00 64 00 00` (0x23 → 25 600) | **VERIFICADO** | Para el ISO fijo de la escena tenue basta el código **`0x23`**; no hace falta NAND |
| ¿Cuál es el **id de Backup** del ISO? | **No existe tal id** en lo que hay: ni la GUI del CFW lo escribe, ni `av-cam` lo lee, ni el emulador lo conoce | barridos `scan_ids.py`, `scripts/emu/camara.py` | **NO_VERIFICADO / no consta** | Cambia el plan: Min.SS con ISO fijo debe inyectarse en el **parámetro** `0x951E`, no en Backup |
| ¿Se puede fijar 25 600 sin la cámara? | Sí, por el lado `libObj`/mensaje (`0x951E` = código `0x23`) o por la tabla de `av-cam` | `0x43BC496C` | **INFERENCIA** (falta cablearlo en el arnés) | Cierra el `ISO fijo 25 600 NO_VERIFICADO` del humo 4.35 |

**Orden exacta de solo lectura** para el dato de cámara que falta (valor real del Backup de ISO, si existiera):

```
# con la cámara en A y el ISO en 25 600, leer el Backup del ajuste (solo lectura):
cp /mnt/nflasha0/backup.bin /mnt/sd/     # si el nodo existe; NO escribir
sha256sum /mnt/sd/backup.bin
# y en la shell del actualizador, el parámetro vivo:
cat /proc/scalar/PARAMID_ISO_SPEED_RATE 2>/dev/null   # si el nodo existe; si no, no hay lectura posible sin SWD
```
Si ninguno de los dos nodos existe, el dato es de SWD y queda fuera de esta tanda (`NO_VERIFICADO`).

---

## 4. P4 — El tope de Tv de la AE (`0x437B061C`, `[sl+0x38]/[sl+0x3A]`)

### 4.1 Quién lee

`FUN_438358F4` (VA `0x438358F4`, cuerpo `0x438358F4..0x43835C21` + cola `0x43B07F14..0x43B084D7`; **llamador único**
`0x43B2335E`). Pseudo-C de REA (`reports/evidence/rea-datos-20261212/fun_43544420-pseudoc.txt` para el que llena, y
`p4.jsonl` para el que lee):

```
iVar16 = 0; piVar11 = param_7;
do {
  if ((char)piVar11[0x56] == *(char *)(param_1 + 0x638)) {        // entrada i: byte +0x158 == byte de estado
     uVar6 = FUN_43b073de(param_7 + iVar15*6 + 0x51);
     iVar10 = param_7[iVar15*6 + 0x53];
     uVar7 = *(u16 *)((int)param_7 + iVar15*0x18 + 0x14e);        // ← el campo del tope
     ...
     *(u16 *)(param_7 + 0xe) = iVar10;  *(u16 *)((int)param_7+0x3a) = uVar7;
  }
  iVar15++; piVar11 += 6;                                          // paso 0x18
} while (iVar15 != 5);
```
Cinco entradas de `0x18` B en `obj+0x14C`: campos `+0x0` (u32), `+0x2` (u16, el tope), `+0xD` (u8), `+0x14`, y el byte
`+0x158` que casa con el estado.

### 4.2 Quién y cuándo lo llena: `FUN_43544420` (av-cam VA `0x43544420`)

| VA (fichero = VA − `0x43541000`) | Bytes | Instrucción |
|---|---|---|
| `0x4354467A` (fichero `0x367A`) | `4b 13` / `78 1b` | `ldr r3,[pc,#0x4c]; ldrb r3,[r3]` — bandera global |
| `0x43544684` | `33 b1` | `cbz r3, 0x43544694` |
| `0x43544686` | `10 22` / `40 23` | `movs r2,#0x10` / `movs r3,#0x40` (bandera ≠ 0) |
| **`0x4354468A`** | **`a4 f8 4c 21`** | `strh.w r2,[r4,#0x14c]` |
| **`0x4354468E`** | **`a4 f8 4e 31`** | `strh.w r3,[r4,#0x14e]` |
| `0x43544694` | `1e f2 fc fe` | `bl 0x43763490` (`return *(u8*)(*(int*)(DAT)+0x10)` = byte de modo) |
| `0x43544698` | `c0 b1` | `cbz r0, 0x435446CC` |
| `0x4354469A` | `03 28` / `1c d8` | `cmp r0,#3` / `bhi 0x435446D8` |
| `0x4354469E` | `10 21` / `40 22` | `movs r1,#0x10` / `movs r2,#0x40` (**1…3**) |
| `0x435446A2` | `a4 f8 4c 11` / `a4 f8 4e 21` | `[0x14c]=0x10`, `[0x14e]=0x40` |
| `0x435446CC` | `08 23` / `20 21` | `movs r3,#8` / `movs r1,#0x20` (**modo 0**) |
| **`0x435446D0`** | **`a4 f8 4c 31` / `a4 f8 4e 11`** | `[0x14c]=8`, `[0x14e]=0x20` |

Resto del mismo objeto (para el modelo): `+0x13C` = retorno de `FUN_43A3A9B4`; `+0x144/0x146` copiados de
`[param_1+0x18/0x1A]`; `+0x148/0x14A` = `[param_1+0x1C/0x1E] − 0x10`; `+0x150 = 7`; `+0x17E = 0x1F4` (500);
`+0x17C = 3`; `+0x164/0x166 = 0`; `+0x18C = 0x14`; `+0x18E = 9`; `+0x190/0x192/0x194` de `.rodata`
(`0x4354479C/A6/B0`); `+0x184 = +0x186 = min(delta·30/t, 0x100)`; `+0x140 = 0x20000`; `+0x138 = 100`.

### 4.3 Veredicto P4

| Pregunta | Respuesta | Evidencia | Veredicto | Qué desbloquea |
|---|---|---|---|---|
| ¿De qué ajuste o tabla sale el tope? | De **ninguna tabla**: dos pares constantes en `av-cam` (`8/0x20` y `0x10/0x40`) elegidos por el byte de modo de `0x43763490` y una bandera global | `0x4354468A`, `0x435446D0` | **VERIFICADO** | No hay que buscar un ajuste ni un Byte de Backup: el tope es de firmware |
| ¿Quién lo llena y cuándo? | `FUN_43544420`, al construir el contexto de AE (sin llamadores resueltos → por puntero) | `0x43544420`; `procedure_callers` = `[]` | **VERIFICADO** (función) · **NO_VERIFICADO** (instante) | Con la ventana `207` sobre `0x4354468A` se ve el caso que corre en cada modo |
| ¿El modelo debe publicarlo? | **No**: nada lo publica; lo que el modelo debe reproducir es el **byte de modo** (`[global+0x10]`) y la bandera, y ojo: con `ret>3` **no se escribe** y el campo queda como estuviera | `0x4354469C` `1c d8` | **VERIFICADO** | Descarta una línea entera de trabajo (publicar el tope) y añade un riesgo real: contexto sin inicializar en modos >3 |

---

## 5. P5 — `0x0913` vs `0x0713`, factor 29, escritor de `0x28000x`, LED `0x63`

Los cuatro puntos son filas de `EMU-WBI-100`. Los binarios están en disco: `kmod/upm.ko` (125 096 B, **`.text` en ARM
A32**, no Thumb — `0c 00 00 ea` al principio de `.text` lo delata; `upm.ko` es `ET_REL` con `.text` en `sh_addr 0` /
`sh_offset 0x34`, así que **dirección .text = offset de fichero − 0x34**) y `bin/im.elf`.

| # | Pregunta | Respuesta desde bytes | Fichero + offset + bytes | Veredicto |
|---|---|---|---|---|
| 5.1 | `0x0913` (emulador) vs `0x0713` (cámara) | **Ninguno de los dos es constante en la imagen**: 0 apariciones como `movw`, como `mov.w` o como `u32` en los 731 ficheros del `/usr`. Son **calculados** (autenticación/checksum del marco de la batería), no una tabla | barrido `scan_ids.py`/`p5_scan.py`: 0 sitios | **NO_VERIFICADO** (dato de ejecución) |
| 5.2 | Quién pide el factor 29 (`{0x92015a,…,0x1d,0x1e}` a `0x920168`) | El **emisor** del `APP_ON` es `upm.ko` **`k_upm_off_factor_handler_res`** (`0xF560..0xF8A8`): `ldr r2,[pc,#0x284]` en `.text 0x0F5E0` (`84 22 9f e5`) carga `0x92015A`, y `.text 0x0F6A4`/`0x0F6CC`/`0x0F700` (`dc 01 9f e5`, `b4 01 9f e5`, `80 01 9f e5`) cargan **`0x920168`**, la cola destino. El **consumidor** en el propio `upm.ko` es `k_upm_off_factor_handler_sus` (`0xF8A8`), que compara el primer `u32` del mensaje con **`0x920150`** (`ldr r3,[pc,#0x12c]` en `.text 0x0F8B8` → `.text 0xF9EC` = `0x00920150`; `cmp r1,r3; bne`) | `upm.ko` `.text 0x0F5E0`/`0x0F6A4` byte a byte; pool `.text 0x0F86C` = `5a 01 92 00` y `0x0F888` = `68 01 92 00` | **VERIFICADO** (emisor y consumidor) / **NO_VERIFICADO** (valor de Backup `0x920020`) |
| 5.3 | Valor de Backup `0x920020` en la NAND | El **lector** existe: `k_upm_Backup_read_off_factor` (`upm.ko` `0xE5FC`) tiene el id en su pool (dword `0x920020` en el fichero, offset `0xE6F4` → `.text` `0xE6C0`). El **valor** es dato de NAND | `upm.ko` offset `0xE6F4` = `20 00 92 00` | **NO_VERIFICADO** |
| 5.4 | Escritor del bloque `0x28000x` | No hay **ningún** `0x280005` en `upm.ko` ni en `im.elf` (0 dwords); el único `0x280000` de `upm.ko` está en la cabecera. En el `/usr` el id aparece como constante de otros módulos (`backup.ko` no lo nombra) → el escritor no está en estas dos piezas | `scripts/rea_tanda20261212/p5_scan.py` (barrido; no deja JSON versionado) | **NO_VERIFICADO** (sigue abierto) |
| 5.5 | Origen del LED `0x63` | El código `0x63` (99) no aparece como constante ligada a LED en `upm.ko`/`im.elf`; `LEDErrorConverter` ya descartado por la fila anterior. Sin un anclaje (nombre de constante o tabla de errores), buscarlo por valor es ruido | — | **NO_VERIFICADO** |

Órdenes exactas de solo lectura (las tres que faltan):

```
# 5.1 y 5.2 valor de Backup y marco de batería (una sola pasada, sin escribir):
cat /proc/upm/backup | head -c 0x20000 > /mnt/sd/upm_backup.bin   # si el nodo existe
# o, por SWD, leer Backup[0x920020] (4 B) en el arranque que falla
# 5.4 escritor de 0x28000x: watchpoint de escritura sobre el bloque durante el arranque
#     (misma palanca A6K_WATCH_CALIDA; nunca gdbstub, D-43w)
# 5.5 LED 0x63: con el LED encendido, leer el registro del driver indctr y el último código
#     entregado por LEDErrorConverter (traza del anillo de log con WLALL=1)
```

---

## 6. P6 — La acción del objeto que recibe el S2 (`0x15010030`)

| Hecho | Evidencia |
|---|---|
| El evento S2 **es una constante en los bytes de la vista**, no solo en ejecución: `viewUnified2.so` tiene **11** `u32 0x15010030` | `viewUnified2.so` VA `0x131054`, `0x131678`, `0x13BFBC`, `0x147978`, `0x147AC0`, `0x27E6E8`… |
| Tabla de eventos de la vista de disparo (u32 consecutivos) | VA `0x147968`: `0x150A0282 0x150A0A82 0x150A0A72 0x15010020 0x15010030 0x15050030 0x150A0F32 0x150A0202 0x150A06D2 0x150A0FA2` y justo después código en `0x147990` (`b0 b5` = `push {r4,r5,r7,lr}`) |
| Segunda lista (S2 primero) | VA `0x27E6E8`: `0x15010030 0x150102B0 0x15050060 0x15010020 0x15050030`, código a partir de `0x27E6FC` |
| `libObj` **no** conoce el evento | 0 apariciones de `0x15010030` (ni como `u32` ni como `movw #0x1501` salvo 1 unrelated) en `libObj.so` |
| El portón sí corre con un pulso (medido) | `build/emu435/diag750b`: `pvt_ActionExeCaptureStart` `0x67DBF0` = 48 búsquedas por pulso (informe `focus-bracket-consumidor-750a-20261212.md`) |

**Veredicto P6:** `VERIFICADO` que el S2 se consume en la **vista** (`viewUnified2`, tablas de eventos con
`0x15010030`); `NO_VERIFICADO` que esa acción **sea** la que acaba en `pvt_ActionExeCaptureStart`: el puente estático
entre `viewUnified2` y `libObj` no está en los bytes de estos dos módulos (el id no viaja como `0x15010030`), y el único
puente probado es de ejecución (un pulso → el portón corre). Lo que hay que medir, en el mismo arranque:

```
# ventana 207 en caliente sobre la tabla y sobre el portón, un pulso:
qom-set /machine watch-calida "viewUnified2:0x147968:0xA0:96"
qom-set /machine watch-calida "libObj:0x67dbf0:0x40:96"
```

---

## 7. Estado del demonio y de la máquina

* Demonio REA: **una** sesión, sobre `av-cam.bin`, `open` en 0,1 s y autoanálisis **483,1 s**
  (`out/exp2-session-log.jsonl` → `analysis_ready`). Cerrada con `q.py SOCK --shutdown`; **no queda ninguna sesión viva**
  (§9, comprobación al final).
* RAM: `free -m` antes de arrancar → `available 7430 MB`; tope del scope `5G` (`scripts/agent/pesado.sh`). Había una
  QEMU viva (`humo436/r1o`) con **7,4 GB** disponibles (> 6 GB, condición de la casa).
* La tanda REA fueron **10 llamadas en 5 guiones** (`q-p4.json`, `q-14c.json`, `q-p4c.json`, `q-p4d.json`, `q-p4e.json`)
  más el análisis de bytes local; todo en `reports/evidence/rea-datos-20261212/`.
* No se tocó la cámara física, no hubo `push`, no se cambió el modelo del emulador. Los enlaces
  `tools/rea/node_modules` y `tools/providers` que la tanda necesitó se retiran al terminar (§9).

---

## 8. Qué desbloquea cada punto (resumen para PENDIENTES)

| Punto | Antes | Ahora | Qué se puede hacer ya |
|---|---|---|---|
| P1 | «nadie contesta» | el ack es `0x9502 = 0xF000` (código de resultado) y el pedido se espera como `(0x3100,0x753F)`; `0x750a` sí tiene consumidor | modelar el ack **como idioma del firmware** (no inventado) y vigilar `0x989A54` y `0x66DE44` |
| P2 | «el daemon no despacha» | tabla de 18 clases + 17 factories; Audio solo compara; `0x2000` muerta | predecir el destino de cualquier id sin ejecutar |
| P3 | «no hay id de Backup del ISO» | el ISO es un **código** (`0x23` = 25 600) y la tabla está en `av-cam` | Min.SS con ISO fijo por parámetro `0x951E`, no por NAND |
| P4 | «falta quién llena el objeto» | `FUN_43544420` con dos pares constantes por modo; sin ajuste ni tabla | descartar «publicar el tope»; vigilar el byte de modo |
| P5 | cuatro filas abiertas | emisor del `APP_ON` (`upm.ko 0xF8A8`) y lector del Backup `0x920020` (`0xE5FC`) localizados; `0x0913/0x0713` son calculados | acotar las tres medidas que faltan a SWD/NAND |
| P6 | «el objeto del S2 no está» | está en la vista (tablas con `0x15010030`), no en `libObj` | ventana en caliente sobre la tabla y el portón en el mismo arranque |

---

## 9. Comprobación de cierre del demonio (12-12-2026, tras el informe)

```
$ python3 analysis/rea-independent/bin/q.py analysis/rea-independent/out/av-cam.sock --shutdown
{"bye":true}
$ pgrep -af "java.*ghidra|AnalyzeHeadless|ghidra.app"        → ninguno
$ pgrep -af session_daemon.py                                 → ninguno
$ ls analysis/rea-independent/out/av-cam.sock*                → sin socket ni .ready
$ rm -f tools/rea/node_modules tools/providers                → enlaces temporales retirados (tools/rea vuelve a sus 2 ficheros)
$ free -m                                                     → available 9355 MB (antes de la tanda: 7430 MB)
```

**No queda ninguna sesión REA viva**: ni `session_daemon.py`, ni JVM de Ghidra (`AnalyzeHeadless`/`ghidra.app`), ni
socket. Los tres procesos `rea mcp` que siguen en la máquina son los **servidores MCP del CLI** (padres
`2006138`, `2006416`, `2024762` = `vibe-app-server`), sin target abierto y con 5–8 MB el primero y el segundo (el
tercero, 246 MB, es el que abrió la consulta de descubrimiento y tampoco tiene binario cargado: `list_segments`
contestó `target_unavailable`). No se usó `pkill -f` en ningún momento; la QEMU del `humo436/r1o` no se tocó.
