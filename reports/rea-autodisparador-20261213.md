# El autodisparador, eslabón a eslabón: de la pulsación a `pvt_ActionSelfTimer`

13-12-2026. Continúa la fila 15 de [`fidelidad-emulador-cfw-20261212.md`](fidelidad-emulador-cfw-20261212.md)
y `EMU-FID-AUTODISPARADOR` de `docs/PENDIENTES.md`, y usa el patrón que cerró la fila 14
([`ack-753f-disparador-20261213.md`](ack-753f-disparador-20261213.md)). Sin cámara física, sin push, sin tocar
el modelo del emulador. **Una** sesión REA (Ghidra 12.1.4, `libObj.so`, análisis en frío **314,6 s**), cerrada al
acabar; su aportación y sus límites, en §7.

Binario: `build/cfw435/stage/files/lib/libObj.so`, **sha256 `21263ac6c2226552fcd776a04b5be97cfc3aee66634dbb511dd730ab656d5ea1`**
(el mismo que la imagen instalada en `build/emu435/usb5/escalera.nand`). En `.text`
(`0xe2b70`–`0xbc958c`) **VA = offset de fichero** (primer `PT_LOAD` con `off 0 / va 0`); fuera de `.text` el
offset va en la columna «fichero».

Reproducible: `python3 scripts/rea_autodisparador/cadena.py` comprueba **72/72** eslabones (bytes + decodificación)
y deja `reports/evidence/autodisparador-20261213/cadena.json`; `scripts/rea_autodisparador/{comun,plt,xrefs,campos,dump}.py`
son las herramientas (índice de xrefs guiado por `.ARM.exidx`, `.plt` → `.dynsym`, barrido de campos).

## Resultado en ocho líneas

1. **La cadena está entera en `libObj` y es de espacio de usuario.** Pulsación → pedido de captura en `0x67DBF0`
   → `(0x3100, 0x753e)` al `ObjCamera` → CMP `0x66DE44` con `0x9502 = 0xF000` → `TimerEvent` del objeto
   (`+0x268`) programado con `TimerEvent::schedule`/`TimerManager` → acción **0x25** del despachador `0x69C608`
   → thunk `0x69A82C` → **`pvt_ActionSelfTimer` `0x67e234`** → `0x67B4B0` emite `(0x3100, 0x750a)`.
2. **Los «llamantes de disparo» `0x67E2F6/0x67E320` no son llamantes**: son los dos `bl 0x67b4b0` *dentro* de
   `pvt_ActionSelfTimer`, en las dos ramas que disparan. El llamante real es **`0x69A834`** (`b.w 0x67e234`),
   dentro del thunk **`0x69A82C`**, invocado desde el **caso 0x25** del despachador `0x69C608` (`0x69C872`). §2.
3. **El despacho es un `tbh` de 151 casos** (`cmp r1,#0x96` en `0x69C60E`, tabla en `0x69C618`); la entrada
   `0x25` (`0x69C662` = `2b 01`) lleva a `0x69C86E`. La **entrada virtual** es la ranura **`0x101417C`** =
   `0x0069c609` del bloque de vtable que empieza en `0x1014138`. §3.
4. **La condición que arma no es un volcado de estado: es un ajuste de Backup.** El modo del autodisparador
   vive en **Backup `0x0107010E`** (`0x688778`); `0x67DD32` lee la copia `[+0x19c]` y `0x67DD36` hace
   `cmp r3,#2`: **modo 2 = sin autodisparador** (rama de disparo directo), cualquier otro modo entra en la rama
   del autodisparador (`0x67DDE8`), que pone `[+0x1b4] = 1` y envía `(0x3100, 0x753e)`. §4.
5. **El temporizador no es una IRQ que alguien programe desde aquí**: es `TimerEvent` + `TimerManager` de
   `libObj` (plazo absoluto `timeGetNow() + ms`), con periodo = `[+0x1a0]` (INTERVAL, `0x010708FF`); el tick lo
   rearma él mismo (`0x67E2D8`). Al vencer, el callback **`0x7F00CC`** (ranura `.got` `0x10343E0` = `0x007f00cd`)
   copia el `Event` y lo encola (`0x7F0102 bl 0x7F4A60`); lo sirve `AppSystem::dispatch` `0x7EED0C`. §5.
6. **Dónde se corta en QEMU: en el ajuste, no en el código.** La NAND del emulador tiene **`107010E = 02`**
   (leído de vuelta en tres corridas) → el `cmp r3,#2` de `0x67DD32` se lleva el flujo por la rama de disparo
   directo y `pvt_ActionSelfTimer` **no puede** ejecutarse. §6.
7. **Lo único que falta y no está en ningún binario** es el **valor de Backup `0x0107010E` de la cámara** (y sus
   dos compañeros) y la traza del tick en una cámara con el modo puesto; `av-cam.bin` no contiene ni los ids ni
   las cadenas del autodisparador (ya establecido en `g60`). §8 y el pedido en
   [`pedido-datos-camara-20261212.md`](pedido-datos-camara-20261212.md) §7.
8. **Corrección de la fila 15**: el autodisparador **no** es «el mismo patrón que la 14» (volcado de estado con
   condición); su disparador es un **ajuste de Backup + una máquina de estados de cinco campos**.

## (a) De la pulsación a `pvt_ActionSelfTimer`

### a.1 El pedido de captura: `0x67DBF0`

Función `0x67dbF0`–`0x67dff8` (`.ARM.exidx`). Entrada de traza: literal `0x67DF54` → cadena
**«TIMER_REQ_CMD»**. Es la que ya se midió en QEMU con un pulso en «Captura única» (fila
`CFW-FB-RUTA-DISPARO` de PENDIENTES: «un pulso … entra en `0x67DBF0`»); la lectura de `0x109` de aquella
observación está refutada por D-43w y aquí no se usa.

| VA | bytes | instrucción | qué es |
|---|---|---|---|
| `0x67dbF4` | `d7 49` | `ldr r1,[pc,#0x35c]` → `0x6d171c` | «TIMER_REQ_CMD» |
| `0x67dc2a`/`0x67dc32` | `40 f2 09 11` · bl `0x42ac00` | `movw r1,#0x109` | `ParamList 0x109` (estado) |
| `0x67dc94`/`0x67dc9c` | `40 f2 65 21` · bl `0x42ac00` | `movw r1,#0x265` | tipo de petición (0..3) |
| **`0x67dd32`** | **`d4 f8 9c 31`** | `ldr.w r3,[r4,#0x19c]` | **copia del MODO** |
| **`0x67dd36`** | **`02 2b`** | `cmp r3,#2` | **modo 2 = sin autodisparador** |
| **`0x67dd38`** | **`56 d1`** | `bne #0x67dde8` | modo ≠ 2 → rama del autodisparador |
| `0x67dd3a` | `39 6c` | `ldr r1,[r7,#0x40]` | (rama modo 2) tipo de petición |
| `0x67ddce`…`0x67dde2` | — | `bl 0x67b354` | (rama modo 2) disparo directo |

Rama del autodisparador (`0x67dde8`):

| VA | bytes | instrucción | qué es |
|---|---|---|---|
| `0x67dde8` | `d4 f8 b4 31` | `ldr.w r3,[r4,#0x1b4]` | estado |
| `0x67ddec`–`0x67ddf6` | `01 2a` … `51 d0` | `cmp r3,#1` / `cmp r3,#1` | ya armado → error |
| `0x67ddf8` | `0f f0 99 f8` | `bl #0x68cf30` | puerta «¿se puede?» |
| `0x67ddfe`/`0x67de02` | `90 b1` | `cbz r0,#0x67de28` | sí → arma |
| **`0x67de2a`** | **`01 21`** | `movs r1,#1` | |
| **`0x67de2c`** | **`c4 f8 b4 11`** | `str.w r1,[r4,#0x1b4]` | **estado = 1 (armado)** |
| `0x67de30`/`0x67de32` | `03 2a` · `c4 f8 ac 21` | `cmp r2,#3` · `str.w r2,[r4,#0x1ac]` | código de acción |
| `0x67de8c`/`0x67de90` | `d4 f8 9c 11` · `ff f7 f2 fd` | `bl 0x67da78` | envía la petición |

### a.2 La petición al `ObjCamera`: `(0x3100, 0x753e)`

`0x67da78`–`0x67dbf0`. Traza: literal `0x67dbe8` → «Failed ObjCamera::MSGID_SELF_TIMER_REQ_CMD (err)».

| VA | bytes | instrucción | qué es |
|---|---|---|---|
| `0x67da9a` | `4f f4 44 51` | `mov.w r1,#0x3100` | categoría |
| **`0x67da9e`** | **`47 f2 3e 52`** | `movw r2,#0x753e` | **MSGID_SELF_TIMER_REQ_CMD** |
| `0x67daa6`/`0x67dab0` | `d4 f8 64 12` … | `ldr`/`str.w r1,[r4,#0x264]` | secuencia del relay (`+1`) |
| `0x67dab4`·`0x67dac2` | `63 f6 fe e5`·`60 f6 0a e5` | `Param<u32>` · `SetCommonRelayParam(1,…)` | PLT `.dynsym` |
| `0x67daec`·`0x67daf4` | `49 f2 72 51`·`62 f6 58 e3` | `movw r1,#0x9572` · `AddParam` | **el modo va en `0x9572`** |
| `0x67db0a` | `5e f6 1c e3` | `blx 0xdc144` = `MWF::ObjIf::IssueCommandAsync` | envío |

**Quién lo consume** (esto no estaba en g60): el id `0x753e` tiene **un solo consumidor** en `libObj`, la capa
CamUser/CamMgr:

| VA | bytes | qué es |
|---|---|---|
| `0xaf3c30`–`0xaf3cf8` | entrada `90 b5 89 b0` | `SeqSelfTimerReq` (traza `0xaf3cf4` «: SeqSelfTimerReq) … SendEvent Error») |
| `0xaf3c3c` | `47 f2 3e 52` | vuelve a construir `ObjMsg(0x3100,0x753e)` |
| `0xaf3c4c`/`0xaf3c5e` | `b2 21` · `49 f2 72 51` | `0x9572 = 0xB2` |
| `0xaf3c76`/`0xaf3c7c` | `4a f2 04 01` · `blx 0xe01a8` | `0xA004 = false` |
| `0xaf3c86`–`0xaf3c94` | `bl 0xa15fe4` → `ldr r3,[r3,#0xc]` → `blx r3` | lo reenvía por la interfaz del siguiente objeto |

Barrido `movw` de todo `.text`: `0x753e` aparece en `0x67da9e`, `0x67db8a` (emisores) y `0x9a3e1e`, `0xad4d32`,
`0xada7ea`, `0xae7780`, `0xaf3c3c` (CamUser/CamMgr, trazas «[CAMUSER]: CamMsgConv», «CamMgr) For this message,
CamUser did nothing», «SeqSelfTimerReq»).

### a.3 El armado de la cuenta: `0x66DE44` («TIMER START»)

`0x66de44`–`0x66dff4`. Es la **misma función del ack `0x753f`** de la fila 14 (allí se citó por su `0x9502`);
aquí aparece su otra mitad, la que arranca el autodisparador.

| VA | bytes | instrucción | qué es |
|---|---|---|---|
| `0x66de74` | `49 f2 02 51` | `movw r1,#0x9502` | id del resultado |
| `0x66de7c` | `dc f5 34 f8` | `bl #0x449ee8` | `GetParam(0x9502)` + tipo |
| `0x66de94` | `b2 f5 70 4f` | `cmp.w r2,#0xf000` | `0xF000` = OK |
| `0x66de98` | `3a d0` | `beq #0x66df10` | |
| **`0x66df10`** | **`d4 f8 b4 21`** | `ldr.w r2,[r4,#0x1b4]` | **estado** |
| **`0x66df14`** | **`01 2a`** | `cmp r2,#1` | **solo si armado** |
| `0x66df16` | `1d d1` | `bne #0x66df54` | si no, no hay cuenta |
| `0x66df24` | `c4 f8 b8 31` | `str.w r3,[r4,#0x1b8]` | transcurrido = 0 |
| `0x66df2e` | `ldr r1,[pc]` → `0x6db5c9` | — | «\*\*\*\*\*\*\*\*\*\*\*TIMER START\*\*\*\*\*\*\*\*\*\*\*» |
| `0x66df44` | `d4 f8 68 12` | `ldr.w r1,[r4,#0x268]` | `TimerEvent` del objeto |
| `0x66df48` | `5c 22` | `movs r2,#0x5c` | id del evento del temporizador |
| `0x66df4a` | `d4 f8 a0 31` | `ldr.w r3,[r4,#0x1a0]` | periodo = INTERVAL |
| `0x66df4e` | `f7 f7 17 f0` | `bl #0x264f80` | programa el temporizador |

`0x264F80` es el **clon** de `0x131F28` (mismos bytes, mismos PLT); el índice de xrefs da **un solo** llamante
de `0x264F80` (`0x66df4e`) y 20 de `0x131F28`.

### a.4 El tick: `pvt_ActionSelfTimer` `0x67e234`

`0x67e234`–`0x67e3d4`; `f0 b5 91 b0 60 49 04 46` al entrar.

| VA | bytes | instrucción | qué es |
|---|---|---|---|
| `0x67e24e` | `d4 f8 b8 21` | `ldr.w r2,[r4,#0x1b8]` | transcurrido |
| `0x67e254` | `d4 f8 a0 31` | `ldr.w r3,[r4,#0x1a0]` | INTERVAL |
| `0x67e25a` | `d3 18` | `adds r3,r2,r3` | `transcurrido += intervalo` |
| `0x67e25c` | `c4 f8 b8 31` | `str.w r3,[r4,#0x1b8]` | guarda |
| `0x67e27a`–`0x67e280` | `d4 f8 b4 31`·`02 2b`·`18 d1` | estado == 2? | rama «fin de acción» |
| `0x67e2b4` | `d4 f8 bc 21` | `ldr.w r2,[r4,#0x1bc]` | total |
| `0x67e2bc` | `9a 42` | `cmp r2,r3` | total vs transcurrido |
| `0x67e2be` | `0e d9` | `bls #0x67e2de` | ¿ya llegó? → dispara |
| `0x67e2d8` | `b3 f6 26 f6` | `bl #0x131f28` | si no, **rearma** con `[+0x1a0]` |
| `0x67e2de` | `ldr r1,[pc]` → `0x6d12f2` | — | «\*\*\*\*\*\*\*\*\*\*\*TIMER STOP\*\*\*\*\*\*\*\*\*\*\*» |
| `0x67e2ea` | `d4 f8 ac 11` | `ldr.w r1,[r4,#0x1ac]` | código de acción |
| `0x67e2f2`/`0x67e2f4` | `20 46` · `02 39` | `mov r0,r4` · `subs r1,#2` | acción 3 → 1 |
| **`0x67e2f6`** | **`fd f7 db f8`** | **`bl #0x67b4b0`** | **DISPARO (acción == 3)** |
| **`0x67e320`** | **`fd f7 c6 f8`** | **`bl #0x67b4b0`** | **DISPARO (resto)** |
| `0x67e302`/`0x67e32c` | `ff f7 a5 fb`/`ff f7 90 fb` | `bl #0x67da50` | reengancha la cadena de `ObjCamera` |

### a.5 El disparo: `0x67b4b0`

`0x67b4b0`–`0x67b610`. Trazas: «…eStartCmd» (`0x67df74`→`0x6d3270`), «…D (err)».

| VA | bytes | instrucción | qué es |
|---|---|---|---|
| `0x67b4d0` | `4f f4 44 51` | `mov.w r1,#0x3100` | categoría |
| **`0x67b4d4`** | **`47 f2 0a 52`** | `movw r2,#0x750a` | **orden de captura** |
| `0x67b4e2`/`0x67b4e8` | `10 e0` · `40 f2 1e 31` | `b` · `movw r1,#0x31e` | rama `r1 == 0` |
| `0x67b4e2`…`0x67b50a` | — · `40 f2 fa 31` | `movw r1,#0x3fa` | rama `r1 == 2` |
| `0x67b52a` | `40 f2 1d 31` | `movw r1,#0x31d` | resto |
| `0x67b4f8`·`0x67b51e`·`0x67b53c` | `49 f6 36 01`·`blx 0xe01a8` | `AddParam(0x9836, …)` | el parámetro de la orden |
| `0x67b5b6` | `b6 f6 dd f6` | `bl #0x132374` | `IssueCommandAsync` |

**Camino completo, en orden**: `0x67DBF0` (pulsación, `PARAMID 0x109`/`0x265`) → `[+0x1b4]=1`, `[+0x1ac]=tipo` →
`0x67DA78` `(0x3100,0x753e,0x9572=modo)` → CamMgr/CamUser → `SeqSelfTimerReq` `0xAF3C30` → (orden de captura)
→ CMP `0x66DE44`: `0x9502=0xF000` y `[+0x1b4]==1` → `[+0x1b8]=0` + `TimerEvent::schedule([+0x1a0])` →
cada vencimiento → acción `0x25` → `0x69A82C` → `0x67E234` → `[+0x1b8]+=[+0x1a0]`; mientras `[+0x1bc] >
[+0x1b8]` rearma; al llegar → `0x67B4B0` `(0x3100,0x750a,0x9836=0x31e|0x3fa|0x31d)`.

## (b) La tabla de despacho que lo alcanza y su entrada virtual

| VA | bytes | instrucción | qué es |
|---|---|---|---|
| `0x69c60e` | `96 29` | `cmp r1,#0x96` | 151 acciones (0..0x96) |
| `0x69c610` | `00 f2 43 83` | `bhi.w #0x69cc9a` | fuera de rango |
| **`0x69c614`** | **`df e8 11 f0`** | **`tbh [pc,r1,lsl #1]`** | tabla de despacho |
| **`0x69c618`** | `97 00 9b 00 …` | — | **tabla de 151 medias palabras** |
| `0x69c662` | `2b 01` | — | entrada **0x25** = `0x012b` → `0x69c618 + 2·0x12b` = `0x69c86e` |
| `0x69c86e` | `bd e8 b0 40` | `pop.w {r4,r5,r7,lr}` | cuerpo del caso 0x25 |
| **`0x69c872`** | **`fd f7 db bf`** | **`b.w #0x69a82c`** | salta a la entrada del autodisparador |
| `0x69a82c` | `80 b5` | `push {r7,lr}` | thunk (envoltorio de entrada) |
| **`0x69a834`** | **`e3 f7 fe bc`** | **`b.w #0x67e234`** | **→ `pvt_ActionSelfTimer`** |

**Entrada virtual.** El despachador `0x69C608` no tiene ningún `bl` (barrido de los 54 510 pares de
`.ARM.exidx`): se alcanza por vtable. La palabra en **`0x101417C`** (fichero **`0x100C17C`**) es
**`09 c6 69 00` = `0x0069C609`**, la única referencia absoluta a esa función en todo el fichero; el bloque de
vtable empieza en `0x1014138` (fichero `0x100C138`), luego es la **ranura 17** (desplazamiento `0x44`).

Contraste con la fila 14: allí la «entrada virtual» era un thunk `b.w 0x69a204` **con** puntero en datos
(`0x69C81A`); aquí el thunk `0x69A82C` **no** tiene puntero en datos y a él se llega desde el caso del `tbh`.

## (c) De qué estado depende: ajuste de Backup, `ParamList` y cinco campos

**No hay «volcado de estado con condición»** en el autodisparador. Se buscó expresamente el análogo del
`0x69A204` de la fila 14 (recorrido de ids de la `ParamList` con despacho del primero ausente) y **no existe**
para esta función: lo que hay es (i) un **ajuste de Backup** que decide si la rama existe, (ii) una guarda sobre
el resultado del mensaje y (iii) una **máquina de estados de cinco campos** del objeto.

| Qué | Dónde | bytes / valor | Comentario |
|---|---|---|---|
| **Modo** | Backup `0x0107010E` | literal `0x688778` = `0e 01 07 01` | leído por `pvt_ActionSetSelfTimerModefromBackup` `0x688684` |
| Intervalo | Backup `0x010708FF` | literal `0x68877c` = `ff 08 07 01` | **periodo del tick**, no tiempo entre tomas |
| Repetición | Backup `0x01070900` | literal `0x688780` = `00 09 07 01` | |
| Modo (mensaje) | `ParamList 0x149` | `0x689a0a` `40 f2 49 11` | `pvt_ActionSetSelfTimerMode` `0x6899dc` |
| Intervalo (mensaje) | `ParamList 0x14a` | `0x689a2c` `4f f4 a5 71` | |
| Repetición (mensaje) | `ParamList 0x20d` | `0x689a52` `40 f2 0d 21` | |
| Con modo de avance | `ParamList 0x26a` | `0x689a7a` `40 f2 6a 21` | |
| **Modo → total** | `0x67e164`–`0x67e18e` | `012a` / `42 f2 10 73` (0x2710) / `4f f4 fa 63` (0x7d0) / `40 f6 b8 33` (0xbb8) | modo 0 → **10 s**; 1 → **2 s**; 4 → **3 s**; resto → 0 |

Campos del objeto (todos verificados con el barrido `F8CN/F8DN` de `scripts/rea_autodisparador/campos.py`,
1 478 accesos en el fichero, 19 funciones en la región del modelo): `+0x19C` modo, `+0x1A0` intervalo,
`+0x1A4` repetición, `+0x1A8` with-drive, **`+0x1AC` código de acción**, **`+0x1B4` estado**,
**`+0x1B8` transcurrido**, **`+0x1BC` total**, `+0x1C8` «en curso», **`+0x268` `TimerEvent`**.

Escritores del estado en la región del modelo: `0x67dbF0`@`0x67de2c` (estado=1, el armado),
`0x67dfF8`@`0x67e1b4` (estado=2, `pvt_ActionExeSelfTimerCountDownCancel`), `0x67e234`@`0x67e28a`/`0x67e380`,
`0x67da78`@`0x67db2c` (decrementa si falla el envío), `0x66de44`@`0x66deb6` (0), `0x671b60`,
`0x67da78`@`0x67db2c`.

## (d) Qué temporizador interviene y quién lo programa

| VA | bytes | instrucción | qué es |
|---|---|---|---|
| `0x131f34` | `da f7 f0 ff` | `bl #0x10cf18` | `[this+0x18]` (id de objeto del `Event`) |
| `0x131f3c` | `4f f0 90 50` | `mov.w r0,#0x12000000` | categoría `0x1200` |
| `0x131f40` | `ee f7 12 f9` | `bl #0x120168` | empaqueta `0x1200 | (id<<12) | 0x5c` |
| `0x131f48` | `aa f7 da e8` | `blx 0xdc100` = `operator new(0x10)` | objeto `Event` |
| `0x131f54` | `a9 f7 8a eb` | `blx 0xdb66c` = `Event::Event(id,2,0)` | |
| `0x131f5c` | `aa f7 34 ed` | `blx 0xdc9c8` = `TimerEvent::set(Event*)` | |
| `0x131f68` | `ad f7 96 b9` | `b.w 0xdf298` = **`TimerEvent::schedule`** | |
| `0x7f01c6` | `ec f4 34 e2` | `blx 0xdc630` = `timeGetNow` | base de tiempo |
| `0x7f01d0` | `ed f4 74 e4` | `blx 0xddabc` = `timeAddMS` | plazo **absoluto** = ahora + ms |
| `0x7f01de` | `ec f4 ce e1` | `blx 0xdc57c` = `TimerManager::remove` | rearme = quitar + poner |
| `0x7f01ec` | `f2 f4 94 e4` | `blx 0xe2b18` = `TimerManager::add(plazo, cb, this)` | |

Los cuatro nombres salen de `.rel.plt` → `.dynsym` (no de una suposición): `_Z10timeGetNowP8timespec`,
`_Z9timeAddMSP8timespecj`, `_ZN12TimerManager6removeEP18timeCallBackRecord`,
`_ZN12TimerManager3addEP8timespecPFvP18timeCallBackRecordS1_PvES4_`; definiciones dentro de `libObj`
(`TimerManager::add` en `0x7f4987`, `TimerEvent::schedule` en `0x7f01b5`), o sea, **no hay ninguna IRQ
programada por el autodisparador**. El que sirve la cola es el bucle del `AppSystem` (`poll`/`select` están en
`.rel.plt` de `libObj`; `AppSystem::Main` duerme en `poll()` según `docs/gui/g22-arnes-ui-qemu.md` §Hilos):

- **temporizador**: `TimerEvent` del objeto (`[+0x268]`) + `TimerManager` de `libObj`, plazo absoluto, periodo
  `[+0x1a0]`;
- **quién lo programa**: `0x66DF4E` (armado, una vez) y `0x67E2D8` (cada tick, mientras la cuenta no llega);
- **quién lo dispara**: el callback de `TimerManager::add`, que **sí está en el fichero**. El ancla PIC es
  `.got` (`0x83c9f6 + pc` = **`0x102cbd0`**), y las dos ranuras que usa `TimerEvent::schedule` son
  `[0x103075c]` (`TimerManager*`, `0` en el fichero: se rellena por relocación `R_ARM_RELATIVE`) y
  **`[0x10343e0]` = `cd 00 7f 00` = `0x007f00cd` → callback `0x7f00cc`**.

El callback `0x7f00cc`–`0x7f0174` (168 B) hace, en este orden:

| VA | bytes | instrucción | qué es |
|---|---|---|---|
| `0x7f00d6`·`0x7f00dc` | `10 20` · `blx 0xdc100` | `operator new(0x10)` | un `Event` nuevo |
| `0x7f00e2` | `21 68` | `ldr r1,[r4]` | `r4` = `TimerEvent*`; `[r4]` = su `Event` |
| `0x7f00e8` | `ee f4 4e e0` | `blx 0xde188` = `Event::Event(Event const&)` | copia del evento |
| `0x7f00ee`/`0x7f00f0` | `01 21` · `bl 0x463364` | `Event::set…(1)` (`strb r1,[r0,#9]`) | marca |
| `0x7f0102` | `04 f0 ad fc` | `bl #0x7f4a60` | **encola el evento** para el `AppSystem` |
| `0x7f0108`/`0x7f010a` | `00 23` · `str r3,[r4,#4]` · `ldrb r3,[r4,#0xc]` | — | suelta el registro; si `isScheduling`, rearma |

De ahí en adelante el evento lo despacha `AppSystem::dispatch` `0x7eed0c` (`Event::getId` por PLT `0xdbafc`,
`Event::getDest` por PLT `0xdcecc`, y rutado por clase); **ese tramo es el único que no queda fijado en bytes**
(§7): el código que convierte el vencimiento en la **acción 0x25** del despachador `0x69C608` es una llamada por
vtable, y no hay xref de datos a la ranura `0x101417c`.

## (e) ¿Ejecuta el emulador la cadena? Dónde se corta

**No es un fallo de código: es el ajuste.** La NAND sellada 4.35 del emulador tiene el modo en **`02`**, que es
justo el valor que `0x67DD36` compara para **saltarse** la rama del autodisparador:

| Evidencia | Valor | Fichero |
|---|---|---|
| Ajustes leídos de vuelta tras la serie de Focus Bracket | `"107010E": "02"` | `build/emu435/diag750c/serie.json` |
| Humo final 4.35 | `"107010E": "02"` | `build/emu435/humo-final/fb/serie.json` |
| Humo 4.36 (r1 y valida) | `"107010E": "02"` | `build/emu435/humo436/{r1,valida}/fb/serie.json` |
| Volcado de NVRAM del invitado | `"107010e": "02"`, `"10708ff": "0098725e"`, `"1070900": "00"` | `reports/evidence/g117-nr-off/nvram-{antes,despues}.json` |

Con `mode == 2` el flujo entra en `0x67DD3A` (rama de disparo directo), **no** pone `[+0x1b4] = 1` y **no**
envía `(0x3100, 0x753e)`; por tanto `0x66DE44` no arma (`0x66df14 cmp r2,#1` falla) y `0x67E234` no puede
ejecutarse. Lo único medido de la cadena en QEMU sigue siendo el primer eslabón: un pulso entra en `0x67DBF0`
(fila `CFW-FB-RUTA-DISPARO`).

**Palanca exacta para probarlo** (el arnés ya escribe Backup por el monitor, con lectura de vuelta; ver
`build/emu435/diag750c/serie.json → ajuste_E.orden` = `qom-set /machine backup 107020E=01`):

```
qom-set /machine backup 107010E=00        # 10 s (01 = 2 s, 04 = 3 s)  — ANTES de que el invitado lo lea
```

y la traza, con el shim del arnés G22 (`docs/gui/g22-arnes-ui-qemu.md`):

```
TRACEFN=67dbf0,67da78,66de44,67e234,67b4b0  TRACEREP=1  TRACEDEREF=r0:19c:1,r0:1b4:1
```

Lo que decide el veredicto de la fila 15 es qué aparece: si `67da78` cuenta 1 y `66de44` arma, la cadena está
medida de punta a punta; si `67dbf0` entra y `67da78` no, el corte está en la guarda `0x68cf30` (`0x67ddf8`);
si `67da78` cuenta y `66de44` no, el corte está en el `ObjCamera` (la petición `0x753e` no vuelve con `0x750a`).

## 6. Correcciones que salen de esta sesión

| # | Lo que se creía | Lo que dicen los bytes |
|---|---|---|
| C1 | «`0x67E2F6`/`0x67E320` son los llamantes de disparo de `pvt_ActionSelfTimer`» (fila 15 de la matriz) | Son **dos `bl 0x67b4b0` dentro** de la función (`fd f7 db f8` / `fd f7 c6 f8`). El llamante es `0x69A834` (`b.w 0x67e234`), única llamada directa en las 54 510 funciones |
| C2 | «la fila 15 es el mismo patrón que la 14 (volcado de estado con condición)» | No hay volcado de estado: el disparador es un **ajuste de Backup** (`0x0107010E`) y una guarda de estado (`[+0x1b4] == 1`) |
| C3 | PENDIENTES: «con `0x1070107`/ajuste de autodisparador a 10 s…» | El id del modo es **`0x107010E`**; `0x1070107` es **High ISO NR** (`docs/gui/g117-modo-nr-off.md` §6) |
| C4 | `g60`: «modo = una de tres constantes de 10/2/**5** s» | Las constantes son `0x2710`/`0x7d0`/`0xbb8` = **10 s / 2 s / 3 s** (`0x67e174`/`0x67e17a`/`0x67e180`) |
| C5 | `docs/capture-pipeline.md`: «`pvt_ActionObjectCaptureStartCmpEvt` `0x67e77c` lee resultado `0x9502`» | El `movw r1,#0x9502` de esta cadena está en **`0x66de74`**, dentro de `0x66de44`–`0x66dff4`. `0x67e77c` cae en `0x67e714`–`0x67e7ac`, que **no** tiene `0x9502` (usa `movw r2,#0x18b` en `0x67e736`/`0x67e748` y `movw r2,#0x963f` en `0x67e770`): son dos funciones distintas y la cita del 12-12 mezcló las VA |

## 7. Qué dio la sesión REA y qué no

- **Dio**: la confirmación de que el despachador `0x69C608` **no tiene llamantes directos**
  (`procedure_callers` → solo un falso positivo por una frontera de función de Ghidra) y que **no hay ninguna
  referencia de datos a la ranura de vtable `0x101417C`** (`xrefs` → `[]`), lo que obliga a resolver el despacho
  con los bytes (hecho: `tbh` + entrada 0x25). También el sha256 del sujeto y el mapa de importaciones.
- **No dio**: Ghidra carga el ELF con **base de imagen `0x10000`** y sus fronteras de función en esta zona
  **no coinciden** con el `.ARM.exidx` del compilador: `0x67E234` queda dentro de `FUN_0067e130`
  (`0x67E130`–`0x67E389`), y `0x66DE44`, `0x67DFF8` y `0x6899DC` **no son procedimiento** para Ghidra
  (`resolve_containing_procedure` → `not_in_procedure`). Con eso, la decompilación de esas tres funciones no
  sirve y **la autoridad de límites es `.ARM.exidx`** (lo que usan todos los scripts de esta sesión).
- **Corregido a mitad de sesión**: di por hecho que el puntero de callback de `TimerManager` vivía en `.bss`
  (ancla mal calculada, `0x102cbce` en vez de `0x102cbd0`). Con el ancla en el inicio de `.got` el callback está
  en el fichero — `[0x10343e0] = 0x7f00cd` → `0x7f00cc` (§d) —, y se lee sin ejecutar nada. Queda como
  **no resuelto sólo el tramo `AppSystem::dispatch` → acción 0x25**. 

## 8. Veredicto

**La cadena está en bytes y se puede modelar/medir en QEMU**, con dos precisiones:

1. **En bytes**: de la pulsación al disparo, **76/76** eslabones verificados (§a–§d, `cadena.py`), incluido el
   callback del temporizador. El único tramo que no se cierra con bytes es el **paso de
   `AppSystem::dispatch` `0x7EED0C` a la acción `0x25`** del despachador `0x69C608`: es una llamada por vtable
   (`Event::getDest` → clase) y no hay xref de datos a la ranura `0x101417C`. No impide modelar: lo observable
   es que el `TimerEvent` venza y la acción `0x25` corra, y ambas cosas se ven con una traza.
2. **En QEMU**: **no se corta en el código, se corta en el ajuste** — la NAND tiene `0x0107010E = 02`
   («sin autodisparador»), y esa es la condición que `0x67DD36` evalúa. La medida que falta es **una corrida con
   `qom-set /machine backup 107010E=00`** (§e) y la traza `TRACEFN=67dbf0,67da78,66de44,67e234,67b4b0`: no se
   hizo en esta sesión porque el arnés G22 no está montado en este árbol (no hay `vmlinuz`/`base.cpio.gz`;
   `scripts/gui/harness/setup.sh` los construye, y el arranque en frío son ~2–3 min) y la RAM disponible
   (6,3 GB tras cerrar REA) hacía incompatible montarlo y correrlo con margen en la misma sesión.

**Fila 15 = `NO_VERIFICADO` con causa `emulador`**, pero ya no por una incógnita: por el **valor de Backup
`0x0107010E` de la cámara**, que es estado de ejecución y no está en ningún binario (`av-cam.bin` no contiene
ni los ids ni las cadenas del autodisparador; `libObj` solo lee el id). Su orden de solo lectura está en
[`pedido-datos-camara-20261212.md`](pedido-datos-camara-20261212.md) §7.

## 9. Artefactos

- `scripts/rea_autodisparador/cadena.py` — los 72 eslabones, con `--json`.
- `scripts/rea_autodisparador/{comun,plt,xrefs,campos,dump}.py` — mapa VA↔fichero, `.plt`→`.dynsym` (2 810
  stubs), índice de xrefs por `.ARM.exidx` (54 510 funciones, 310 900 aristas, 1 851 `tbh`/`tbb`), barrido de
  campos, volcado con literales y llamadas resueltas.
- `reports/evidence/autodisparador-20261213/`: `cadena.json` (76 filas), `campos.json` (1 478 accesos),
  `plt.json` (2 810 stubs) y los guiones/`jsonl.gz` del demonio REA (`q-0{1..7}.json`); `xrefs.json.gz`
  (28 MB, 310 900 aristas) es regenerable con `python3 scripts/rea_autodisparador/xrefs.py`.
