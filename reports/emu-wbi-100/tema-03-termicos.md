# Tema 03 — Térmicos: de dónde sale el dato y quién decide el factor 19

EMU-WBI-100 · rama/tema `t03-termicos` · árbol `$HOME/.cache/a6000-emu/ag03`.
Sin cámara, sin SWD, sin flasheo: sólo ficheros del repo (capturas ya volcadas, firmware en
disco) y el emulador.

Etiquetas: **MEDIDO** (ejecutado aquí, con ruta/línea), **VERIFICADO EN BYTES** (offset/fichero),
**INFERENCIA** (deducido del código, se dice de dónde), **HIPÓTESIS** (a probar, se dice cómo).

---

## 0. Respuestas cortas

1. **El dato nace en el sub-micro**: la trama *slot A* de 128 B trae el código del termistor de
   la caja en **+0x3A (u16 LE)** y el código de temperatura de la batería InfoLithium en
   **+0x3E (u8)**: `63 02` y `6d` en la trama que rejuega el emulador (**VERIFICADO EN BYTES**,
   §1.1). No hay ADC ni I²C de temperatura en el SoC para esto.
2. **av-cam los publica** como servicio del subsistema 0x28 (`0x2802DF` síncrono de 4 B y
   `0x2802E0` asíncrono; `0x28022A`/`0x28022E` para el estado de batería de 26 B) y **upm los
   guarda** en `upm.ko:.data+0x346..0x349` (bloque `{01 00 <u16>}`), `+0x390` (caja), `+0x370`
   (batería) (**VERIFICADO EN BYTES** por desensamblado de `upm.ko`, §1.2).
3. **upm no mide: compara**. La batería contra 3 pares entrar/salir de 8 bits
   (`.data+0x238/0x239`, `0x23c/0x23d`, `0x240/0x241` + deltas), la caja contra **4 juegos de 5
   umbrales de 10 bits** elegidos por un índice/umbral de tipo (`.data+0x2b8..0x2bb`); el
   userland no elige nada. **El código de la caja decrece con la temperatura** (código bajo =
   caliente) y **el de la batería crece** (§2, §3).
4. **El factor 19 lo decide upm**, no el userland: `k_upm_apicb_heat_alert_self_get` (0x520)
   emite a su propia cola `0x920141` el factor **19** cuando el aviso es de tipo 1 (**caja**) y
   **15** cuando es de tipo 0 (**batería**) (0x6e8–0x734 y 0x670–0x6c4). El nombre lo pone
   `libObj.so`: la tabla de 12 B en `.data.rel.ro` da **id 19 = `OFF_BY_BOX_THERMAL`**
   (**VERIFICADO EN BYTES**, §2.4).
5. **El aviso «calentamiento» con la cámara fría**: **no** puede salir de un `0xffff` en el
   campo de la caja — el código lo filtra explícitamente como «sin dato» (`sxth`/`cmn #1` en
   `upm_calc_heat_alert_box`) y deja los estados en 1 (desconocido), que **no** es nivel de
   alarma. **Sí** puede salir de: (a) `0xff` (255) en el código de **batería**, que se compara
   sin filtrar (`255 ≥ 156` → estado 2 → nivel 3–5), y (b) `0x0000` en el campo de la **caja**,
   que es un valor *válido* y el más «caliente» de la escala (nivel 5). Un campo a cero —no un
   `0xffff`— es la firma de un sellado que provoca el aviso en frío (§5).

---

## 1. Origen exacto del dato

### 1.1 La trama del sub-micro (slot A) — VERIFICADO EN BYTES

`references/external/bionz-x-research/emulators/a6000/data/submicro_frames.bin`, primeros 128 B
(la trama que el emulador devuelve en el intercambio *slot A*):

```
+0x00  20 00 00 00 c3 00 02 0e 01 03 04 0c 02 14 11 11
+0x10  11 14 1f 00 07 27 20 00 00 00 00 00 01 02 00 00
...
+0x38  60 00 | 63 02 | 40 64 | 6d | 00
                 ^+0x3A  u16 = 0x0263 (611)  código de caja
                                ^+0x3E     = 0x6d (109)  código de batería
+0x7E  5b a0  (CRC-16/CCITT-FALSE de 0..125, little-endian: cuadra, test)
```

`63 02` y `6d` son **exactamente** los dos valores que el emulador acaba dejando en
`upm.ko:.data` (§4), lo que ata la cadena sin ambigüedad: la trama es la fuente.

El resto de la trama no está decodificado (RE_SUBMICRO_LINK §4); estos dos campos sí, por
coincidencia exacta con el estado de `upm` y por el nombre del ítem 0x93
(`Box_Temperature_Snd`, tabla de nombres de av-cam en `0x43EA6274`).

### 1.2 av-cam → upm: las colas del subsistema 0x28 — VERIFICADO EN BYTES (desensamblado)

`analysis/camera-extract/usr/kmod/upm.ko` (símbolos sin strip; desensamblado ARM con capstone,
relocaciones aplicadas):

| función | VA | qué hace |
|---|---|---|
| `k_upm_init_battery` | 0x7ee0–0x7f50 | `osal_valloc_msg_wait(0x2802DF,&m,4,1)`, **siembra la petición** con `.data+0x346` (`memcpy(m,&.data+0x346,4)`), `osal_snd_sync_msg`, y guarda la respuesta en `.data+0x346`; luego llama a `upm_seq_box_temperature` |
| `k_upm_apicb_box_temperature` | 0x7808 | notificación asíncrona `0x2802E0`: `memcpy(.data+0x346,m,4)`; si el informe de 16 B en `.data+0x13c` cambia → `upm_copy_heat_alert_box()` + `k_upm_notify_heat_alert(0x920112)` + `k_upm_update_heat_check()` |
| `k_upm_apicb_battery_state` | 0x78b0 | `0x28022E`: `memcpy(.data+0x320,m,0x1a)` (26 B) → `upm_seq_battery_state()`; compara los informes de `.data+0x12c` y `.data+0x13c` y notifica batería/caja |
| `upm_seq_box_temperature` | 0x6ce4 | `.data+0x390 = (.data+0x154 ? .data+0x154 : u16@.data+0x348)`; copia `.data+0x346[0]` a `.data+0x38e`/`.data+0x452`; `.data+0x454 = .data+0x390`; si `.data+0x3f4==0 && .data+0x22a==1 && .data+0x38e==1` deja `.data+0x3f4=1` y compara `s16(.data+0x390) > u16(.data+0x228)` → `.data+0x3f5`; termina en `upm_calc_heat_alert` |
| `upm_seq_battery_state` | 0x6d84 | vuelca el bloque de 26 B en el registro de la batería activa (`base+0xc4*n`); `rec+0x320` (temp. batería) = byte del *senser* `.data+0x150` si es ≠0, si no `raw[8]` (`.data+0x328`); recalcula `upm_calc_heat_alert` |

`upm_seq_box_temperature` prioriza el valor del *senser* (`.data+0x154`, 10 bits) y, si es 0,
el u16 del mensaje (`.data+0x348`). En la cámara y en el emulador `.data+0x154 = 0`, así que
manda el mensaje. **INFERENCIA**: el ítem 0x93 del enlace (`Box_Temperature_Snd`) lleva la
petición con el valor que upm ya tenía y av-cam responde con el de la trama; de ahí que el
nombre del ítem sea «Snd» aunque el dato venga de fuera.

### 1.3 La vía paralela «senser» (no usada en la cámara) — VERIFICADO EN BYTES

`upm_senser_set_temperature` (0x8414) guarda `.data+0x150 = r0[0x1c]` y
`.data+0x154 = r0[0x1e] | ((r0[0x1f]<<8)&0x300)`. `upm_senser_ib_temperature` (0x917c) es un
*getter* por opcode: 1 → `.data+0x370`, 4 → `.data+0x36a`, 6 → `.data+0x384`, 8 → `.data+0x3f4`,
0xa → `g_upm[3]` (`no_ib_battery_flag`). Es la interfaz que el userland usa para leer, y la que
podría *inyectar* temperatura (sólo si alguien llama al setter). En la WBI de la cámara
`.data+0x150/0x154 = 0`.

---

## 2. Qué compara upm y quién decide el factor 19

### 2.1 Caja — `upm_calc_heat_alert_box` @0x6968

1. Si `.data+0x38e != 1` → estados de caja (`.data+0x140/0x144/0x148`) = **1** y vuelve.
2. `t = s16(.data+0x390)`; **si `t == -1` (0xffff) → estados = 1** (sin dato) y vuelve
   (`sxth r1,r1; cmn r1,#1; bne …` en 0x6998–0x69a0).
3. Elige **uno de 4 juegos** de umbrales según `.data+0x2b8` (índice), `.data+0x2b9`,
   `.data+0x2ba`, `.data+0x2bb` y las compuertas `.data+0x3d4`, `.data+0x498`, `.data+0x356`,
   `.data+0x41a` (0x69b4–0x6b2c).
4. Cada juego son **5 umbrales de 10 bits**: byte bajo en `X..X+4`, 2 bits altos en
   `X+0x1c..X+0x20` (`(hi<<8)&0x300 | lo`). Con el juego **B** seleccionado en la cámara
   (medido, §3): entra en alarma si `t <= 0x1A0` (416) y sale si `t > 0x1A8` (424); el segundo
   par es `0x000/0x000`; el tercero `0x191` (401).
5. Estado de cada nivel: **2 = alerta**, **3 = normal** (`movle r6,#2 / movgt r6,#3`).
   Es decir: **el código bajo es el caliente**; `0x0000` cae por debajo de todos los umbrales y
   da nivel 5.

### 2.2 Batería — `upm_calc_heat_alert_battery` @0x6064 (y `_battery_dslr` @0x6418)

1. Compuerta: si `.data+0x36a != 1` **y** `.data+0x42e != 1` → estados de batería
   (`.data+0x130/0x134/0x138`) = **1** y vuelve (0x6084–0x609c).
2. Hay **un par entrar/salir por nivel** (histéresis):
   estado0 → entrar `.data+0x238`, salir `.data+0x239` (0x60c8 / 0x615c);
   estado1 → entrar `.data+0x23c`, salir `.data+0x23d` (0x6224 / 0x62b4);
   estado2 → entrar `.data+0x240`, salir `.data+0x241` (0x6368 y siguientes). Los deltas
   `.data+0x23a/0x23b`, `0x23e/0x23f`, `0x242/0x243` son un segundo criterio combinado:
   `t >= (0xff - delta)` (el `rsb r3,r3,r0` de 0x6278).
3. `t = ldrb .data+0x370`; alerta si **`t >= umbral`**, sin filtrar `0xff`: 255 dispara los
   tres niveles a la vez.
4. `_battery_dslr` es la misma máquina con otra tabla, elegida por el byte `g_upm+4 == 1`
   en `upm_calc_heat_alert` (0x6cb0–0x6cc8).
5. Igual que la caja: 2 = alerta, 3 = normal, 1 = sin dato.

### 2.3 Estados → nivel de aviso — `upm_copy_heat_alert_box` @0x7400 / `_battery` @0x7384

| estados | nivel (`kind`,`level`) |
|---|---|
| estado[2] == 2 | (`1`, **5**) |
| si no, estado[1] == 2 | (`1`, **4**) |
| si no, estado[0] == 2 | (`1`, **3**) |
| los tres == 3 | (`…`, **2**) normal |
| cualquier otro (1 = sin dato) | (`…`, **1**) desconocido |

`kind` = 0 batería (lo pone `_battery`), 1 caja (`_box`).

### 2.4 Nivel → factor — `k_upm_apicb_heat_alert_self_get` @0x520

- Con `level ∈ {3,4,5}` avisa al sub-micro por la cola `0x110027c` con los códigos
  `0x0104`/`0x0101`/`0x0102` respectivamente (0x540–0x660).
- Con `kind == 0` envía a `0x920021` el mensaje `{0x920141, 15, 0x1c, 0x21}`
  (0x670–0x6d8): **factor 15 = `OFF_BY_BATT_THERMAL`**.
- Con `kind == 1` envía `{0x920141, 19, 0x1c, 0x21}` (0x6e8–0x734): **factor 19 =
  `OFF_BY_BOX_THERMAL`**. `0x1c` (28) = tipo de apagado «frío» que usan después
  `k_upm_off_factor_handler_*` y `k_upm_set_sus_error` (el 28 de §6c del informe central).
- `level == 1` (sin dato) **no** entra por ninguna de esas ramas: cae en la rama 0x754
  (`0x113/0x600/0x0c/0x2222`) y **no** añade factor.

Tabla de nombres (`.data.rel.ro` de `libObj.so`, entradas de 12 B `{u32 id, u32 code,
char *name}`, ancla 0xfcc1a0) — **VERIFICADO EN BYTES**:

| id | nombre | fichero:offset |
|---|---|---|
| 15 | `OFF_BY_BATT_THERMAL` | 0xfcc1b8 |
| 16 | `OFF_BY_BATT_INVALID` | 0xfcc1c4 |
| 18 | `OFF_BY_IM_THERMAL` | 0xfcc1dc |
| **19** | **`OFF_BY_BOX_THERMAL`** | **0xfcc1e8** |
| 20 | `OFF_BY_SALVAGE` | 0xfcc1f4 |
| 29 | `OFF_BY_MEDIA_THERMAL` | 0xfcc290 |

De paso: el `0x1d` (29) del boottime de la cámara del 30-11 es **`OFF_BY_MEDIA_THERMAL`**, no un
factor sin documentar (para el tema 4).

---

## 3. Tabla de umbrales por tipo de batería y desplazamientos

Todo dentro de `upm.ko:.data` (base del bloque = `.data`, no `g_upm`). Lectura con `ldrb`/`ldrh`
desde `&g_upm_batt_level = .data+0x50`, así que el desplazamiento del código es `off-0x50`.

| qué | desplazamiento `.data` | lectura | valor en `upm.ko` | valor en la cámara (4.11) |
|---|---|---|---|---|
| temp. caja (u16, 10 bits) | **0x390** | `ldrh [base+0x340]` | `0x03ff` | **637** (`0x027d`) |
| temp. caja, respaldo del mensaje | **0x348** | `ldrh [base+0x2f8]` | `0x03ff` | 637 |
| temp. caja, copia | **0x454** | `ldrh [base+0x404]` | `0x03ff` | 637 |
| temp. batería (u8) | **0x370** | `ldrb [base+0x320]` | `0x00` | **103** (`0x67`) |
| temp. batería, copia | **0x3bc** | `ldrb [base+0x36c]` | `0x00` | 103 |
| batería nivel 0: entra | **0x238** | `ldrb [base+0x1e8]` | `0xa0` (160) | **0x9c** (156) |
| batería nivel 0: sale | **0x239** | `ldrb [base+0x1e9]` | `0x96` (150) | **0x9a** (154) |
| batería nivel 0: delta | **0x23a/0x23b** | `ldrb [base+0x1ea/0x1eb]` | `0x00` | 0 |
| batería nivel 1: entra/sale | **0x23c/0x23d** | `ldrb [base+0x1ec/0x1ed]` | `0x1b/0x1f` | **0xff/0xff** (anulado) |
| batería nivel 1: delta | **0x23e/0x23f** | `ldrb [base+0x1ee/0x1ef]` | `0x14/0x14` | 0 |
| batería nivel 2: entra/sale | **0x240/0x241** | `ldrb [base+0x1f0/0x1f1]` | `0xc8/0xc8` | **0xa0 (160) / 0xc8 (200)** |
| batería nivel 2: delta | **0x242/0x243** | `ldrb [base+0x1f2/0x1f3]` | `0x24/0x2a` | 0 |
| umbral caja «entra» (juego B) | **0x250** + `hi 0x26c` | `ldrb` | `0x24`+0x100 = 292 | **0x1a0 = 416** |
| umbral caja «sale» | **0x251** + `hi 0x26d` | `ldrb` | `0x1b`+0x100 = 283 | **0x1a8 = 424** |
| umbral caja par 2 | **0x254/0x255** + `0x270/0x271` | `ldrb` | 0 | 0 |
| umbral caja par 3 (nivel 5) | **0x258** + `hi 0x274` | `ldrb` | `0x14` = 20 | **0x191 = 401** |
| juego A (alternativo) | 0x290..0x298 + 0x2ac..0x2b4 | `ldrb` | 292/283/20/… | 36/42/27/31/20 |
| juegos C/D | 0x284…, 0x244… | `ldrb` | ver volcado | 416/424/… |
| selector de juego | 0x2b8 / 0x2b9 / 0x2ba / 0x2bb | `ldrb` | 0 | `ff ff 00 00` |
| compuerta caja | **0x38e** | `ldrb` | 0 | 1 |
| compuerta batería rec0 / rec1 | 0x36a / 0x42e | `ldrb` | 0 | 0 |
| override «senser» | 0x150 / 0x154 | `ldrb` / `ldrh` | 0 | 0 |
| estados batería | 0x130/0x134/0x138 | `ldr` | 1 | **3** |
| estados caja | 0x140/0x144/0x148 | `ldr` | 1 | **3** |
| nivel/kind del informe | 0xd4 / 0xd0 | `ldr` | 0 | 0 / 0 |

Los umbrales **no** son constantes del módulo: la cámara los tiene reescritos en ejecución
(`0x9c/0x9a` frente a `0xa0/0x96` en el fichero; y las cajas `0x1a0/0x1a8/0x191` frente a
`292/283/20`). **INFERENCIA**: los carga algún `Backup_read` de calibración al arrancar (el
listado de escritores de mi barrido no incluye un `str` directo a esos bytes, y `upm_seq_*`
sólo los lee), así que son **por unidad/modelo**: no se pueden dar por buenos de un volcado
ajeno. Criterio: volcar `0x238..0x2b4` en dos cámaras distintas.

Los cuatro juegos de caja (A 0x290…, B 0x250…, C 0x284…, D 0x244…) son la «tabla por tipo»: el
selector toma `.data+0x2b8` como índice en una tabla de bytes con base `.data+0xd0` (`ldrsb [base+idx+0x80]`) y lo compara
con `.data+0x2b9`; si no casa, prueba `.data+0x2ba` contra `0x2bb`. En la cámara
`0x2b8..0x2bb = ff ff 00 00`, así que cae en el **juego B**. **INFERENCIA**: el índice es el
tipo/modelo de batería (`0xff` = desconocido).

**Escala (HIPÓTESIS, no probada):** los umbrales de batería (156/154) encajan con «código =
°C + 80» (t.ª de disparo ≈ 76 °C) y con el valor medido 103 → 23 °C. Para la caja no hay
referencia: 637 en reposo, alarma en ≤ 416; si el termistor es NTC con el código decreciente,
416 correspondería a bastante calor. Cómo se probaría sin cámara: dos temperaturas conocidas
(nevera/ambiente) y lectura del campo con el emulador ya parcheado; o `GetImagerTemperature`
del sensor como referencia cruzada. **No** se ha inventado ninguna conversión: el modelo del
emulador trabaja con el código crudo.

---

## 4. Qué entrega la cámara y qué entrega el emulador

MEDIDO con `analysis/camera-dumps/20261128-411-wbi1/part0*.bin` (cámara, 4.11),
`build/wbi_propio/cfw-419-sellada-pc-a5/package-4.19` (PC, **sin** injertos) y
`build/wbi_propio/cfw-420-sellada-pc-a5/package-4.20` (PC, con `injerta_bateria.py`), leyendo
`upm.ko:.data` por la ventana firma (mismo método que `scripts/wbi/audita_wbi.py`).

| campo `.data` | cámara 4.11 | emulador 4.19 | emulador 4.20 |
|---|---|---|---|
| 0x390 / 0x348 / 0x454 (caja) | 637 | **611** (0x0263) | 637 |
| 0x370 / 0x3bc (batería) | 103 (0x67) | **109** (0x6d) | 103 |
| 0x130/0x134/0x138 (estados bat.) | 3,3,3 | **1,1,1** | 3,3,3 |
| 0x140/0x144/0x148 (estados caja) | 3,3,3 | 3,3,3 | 3,3,3 |
| 0x238 / 0x239 (umbrales bat.) | 0x9c / 0x9a | 0x9c / 0x9a | 0x9c / 0x9a |
| 0x350 (tipo/opción) | 5 | 4 | 5 |
| 0x088 / 0x2ec | `…02 00` | `…ff ff` | `…02 00` |

Lectura:

- **El emulador sí tiene un valor, y es el de la trama**: 611 = `u16@0x3A` y 109 = `u8@0x3E`
  de `submicro_frames.bin` (VERIFICADO EN BYTES). No está «ciego»: está **congelado** en la
  sesión de la que salió la trama.
- La cámara trae los de *su* sesión (637/103): misma escala, otro momento.
- **`injerta_bateria.py` copia los térmicos**: su lista `CAMPOS = (0x088, 0x0CC, 0x0E0, 0x0FC,
  0x130, 0x134, 0x138, 0x2EC, 0x348, 0x350, 0x370, 0x390, 0x3BC, 0x454)` incluye **ocho**
  campos térmicos (estados de batería, las dos temperaturas y sus copias). Por eso el 4.20
  «coincide» con la cámara en la tabla: **no** porque el emulador lo calcule, sino porque el
  sellado lo copia. Eso es exactamente la trampa del enunciado: copiar el valor sellado
  **oculta** que el emulador no modela nada (y, al reanudar, el anfitrión vuelve a preguntar).

---

## 5. La trampa: `0xffff`, `0x0000` y el sellado

Tres finales distintos para el mismo campo, leídos en el código (VERIFICADO EN BYTES):

| valor en el campo | qué hace upm | ¿aviso/factor? |
|---|---|---|
| caja `0xffff` | `sxth == -1` → estados de caja = 1 | **no** (nivel 1, sin factor) |
| caja `0x0000` (o ≤ 401) | `t <= umbral` → estados = 2 → nivel 5 | **sí: factor 19** |
| caja 637 (reposo) | `t > 424` → estados = 3 (normal) | no |
| batería `0xff` (255) | `255 >= 156 / 255 / 160` → los tres estados a 2 → nivel 5 | **sí: factor 15** |
| batería 103 | `103 < 156` → normal | no |
| sin respuesta del sub-micro | valores del módulo: caja `0x3ff`, batería `0x00`, estados 1 | no |

Por tanto, la pregunta del enunciado se responde en dos partes:

1. **Por un `0xffff` en la caja, no.** El `0xffff` está filtrado y deja «sin dato» (nivel 1),
   que `k_upm_apicb_heat_alert_self_get` **no** convierte en factor. Un sellado con `0xffff` en
   `0x348/0x390/0x454` daría una cámara *muda*, no una cámara que se queja de calor.
2. **Por un valor sellado, sí, pero por otro camino**: `0x0000` en la caja (campo «a cero») o
   `0xff` en la temperatura de batería (255). Cualquiera de los dos dispara el estado 2 con la
   cámara fría, y el de la caja emite justamente el **factor 19**. Un `memset`/relleno a cero
   del bloque de batería o una lectura no inicializada produce exactamente eso.

**HIPÓTESIS principal del caso CAM-418** (cámara fría + «calentamiento» + `0x13`): al reanudar,
`k_upm_init_battery` vuelve a pedir `0x2802DF` y `0x28022A`; si el sub-micro/av-cam responde con
el campo a cero (o con `0xff` en la batería) —p. ej. porque el enlace aún no tiene la trama
buena— upm pasa a nivel 5 (caja) o 3 (batería) y añade 19/15 sin que haya calor. Lo que **no**
explica el aviso es el `0xffff`. Cómo se cierra sin especular: leer `upm.ko:.data+0x390`,
`+0x370` y `+0x130..0x148` en el arranque que falla (SWD lo tiene el orquestador, no este tema)
o repetir el arranque en el emulador con el modelo de §6 en los dos extremos (§7).

---

## 6. Modelo en el emulador — `scripts/emu/maquina/13-termicos.patch`

Qué añade (48 líneas, `qemu/hw/arm/sony_a6000.c`):

- Estado `submicro_box_temp` y `submicro_batt_temp` (por defecto `-1` = **replay** de la trama
  capturada, el comportamiento de hoy: no cambia nada si no se pide).
- En `a6k_submicro_slot_a`, tras copiar la trama, escribe el código de caja en **+0x3A/+0x3B**
  (u16 LE) y el de batería en **+0x3E**; el CRC se recalcula después, así que la trama sigue
  siendo válida para av-cam.
- Propiedad `thermal-codes=BOX[,BATT]`, estilo de las demás (`-global
  sony-a6000.thermal-codes=0x263,0x6d`), con rangos validados (`BOX -1..0xffff`, `BATT
  -1..0xff`).

Por qué es fiel: los dos bytes son los que la cámara mueve (misma posición, mismo tamaño, mismo
CRC) y no se inventa ninguna conversión a grados — se modela el **código crudo**, que es lo que
viaja. `0xffff`/`0xff` se pueden pedir tal cual para reproducir el caso «sin dato».

Aplicación y comprobación:

```
cd $A6000_COMPLETO/a6000-qemu && patch -p1 --dry-run < .../scripts/emu/maquina/13-termicos.patch   # OK
# compila: se compiló el fichero parcheado con las mismas banderas que el build (cc -c) sin avisos
```

Equivalente sin recompilar: `A6K_SMFRAMES=<trama parcheada>` (run.sh ya lo acepta) o
`-global sony-a6000.submicro-poke=0x3a=…` (un byte por propiedad, insuficiente para el u16).

---

## 7. Prueba diferencial (mismo paquete, dos temperaturas)

`tests/test_emu_wbi_03_termicos.py`:

- **6 comprobaciones estáticas en verde** (MEDIDO): trama+CRC, cadena trama→upm en las dos WBIs,
  valores iniciales del módulo, umbrales reescritos y tabla de factores de `libObj`.
  `.venv/bin/python -m pytest tests/test_emu_wbi_03_termicos.py -q` → `6 passed, 1 skipped`.
- `test_dos_temperaturas_mismo_paquete` (`A6000_EMU_TERMICOS=1`): arranca **la misma NAND**
  (`arnes/bt420/e.nand`, paquete 4.20) dos veces, con la trama a `0x0263/0x6d` (lo del snapshot)
  y a `0x0000/0xff` (campo a cero), y compara lo que upm tiene en `.data`: código de caja, de
  batería y estados térmicos. Exige ≥ 2500 MB libres y el binario con el parche (o
  `A6K_SMFRAMES`).
  **Estado: escrito y ejecutado, todavía NO en verde** (MEDIDO, 5m07s, 22:23–22:28): el arranque
  no llegó a cargar `upm` en la ventana de 300 s — el registro de QEMU sólo tiene
  `LD3: Load Image WBI1 MODE#11 (RMEM lost)` y `sub-micro off data: factor 0, next 0x1f (off)`,
  y el barrido de 512 MB de RAM física no encontró la ventana firma de `.data`. Siguiente paso
  concreto: subir la espera a 900 s y localizar `upm` por la lista de módulos del kernel
  (`audita_wbi.ZonaModulos` sobre un `ddr-dump` de la máquina en marcha) en vez de barrer RAM a
  ciegas; con eso el diferencial debe comparar `0x390/0x370/0x130..0x148` de los dos arranques.

---

## 8. Abierto, riesgos y criterio de cierre

1. **Escala de los códigos** (§3): falta la conversión a °C y el signo real del termistor de la
   caja para más de un punto. Cierre: dos medidas con temperatura conocida (frío/ambiente) o el
   volcado del `upm.data` de un arranque en frío con el `0x13`.
2. **Origen de los umbrales** (§3): se reescriben en ejecución; no se ha localizado el lector de
   `Backup` que los carga. Cierre: xref de `.data+0x238`/`0x250` desde `k_upm_init_*` con
   `Backup_read` (barrido de llamadas con `r0` = los desplazamientos).
3. **Qué respondió el sub-micro en el arranque que falló**: sin ese dato, el «calentamiento» en
   frío queda como HIPÓTESIS principal (§5). Cierre: `upm.data+0x390/0x370/0x130` en ese
   arranque (SWD del orquestador) o el diferencial de §7 con el código real.
4. **`injerta_bateria.py` copia los térmicos** (§4): mientras siga así, el sellado esconde el
   defecto. Diff propuesto en §9: separar `CAMPOS` en «batería» y «térmicos» y copiar estos
   sólo con `--termicos` (por defecto, no), dejando que el sellado lleve lo que el emulador
   calculó.
5. Riesgo del parche: si la trama se parchea con un código que av-cam no espera (p. ej. > 1023
   con los 2 bits altos), el campo se recorta a 10 bits; está acotado a 0xffff en la propiedad.

---

## 9. Diffs propuestos para ficheros que no son de este tema

`scripts/wbi/injerta_bateria.py` (por qué: deja de copiar los térmicos por defecto; el sellado
debe llevar lo que el emulador calcula, no el valor de la cámara):

```diff
--- a/scripts/wbi/injerta_bateria.py
+++ b/scripts/wbi/injerta_bateria.py
@@
-CAMPOS = (0x088, 0x0CC, 0x0E0, 0x0FC, 0x130, 0x134, 0x138, 0x2EC, 0x348, 0x350, 0x370, 0x390, 0x3BC, 0x454)
+CAMPOS = (0x088, 0x0CC, 0x0E0, 0x0FC, 0x2EC, 0x350)
+# Térmicos (tema 03): estados y las dos temperaturas.  Copiarlos de la cámara hace que el
+# sellado «coincida» aunque el emulador no modele nada (y al reanudar se vuelve a preguntar al
+# sub-micro).  Sólo con --termicos.
+CAMPOS_TERMICOS = (0x130, 0x134, 0x138, 0x348, 0x370, 0x390, 0x3BC, 0x454)
@@ def injerta(wbi_pc: bytes, wbi_cam: bytes) -> tuple[bytes, dict]:
-        for o in CAMPOS:
+        for o in CAMPOS + (CAMPOS_TERMICOS if termicos else ()):
```

(más `def injerta(..., termicos: bool = False)` y el `--termicos` en el `main`).

`scripts/emu/completa.py` (por qué: que el arnés pueda fijar la temperatura sin `-global` a
mano): añadir `--thermal-codes` a `arrancar`/`escalera` y pasarlo a `extra` como
`("-global", f"sony-a6000.thermal-codes={v}")`.

---

## 10. Comandos y evidencias

```
# valores de las dos WBIs y del .ko (tabla de §4)
.venv/bin/python - <<'PY'   # (script de volcado por ventana firma; ver el informe del §4)
PY
# cadena trama->upm y tabla de factores
.venv/bin/python -m pytest tests/test_emu_wbi_03_termicos.py -q      # 6 passed, 1 skipped
# parche de máquina
cd $A6000_COMPLETO/a6000-qemu && patch -p1 --dry-run < .../13-termicos.patch      # OK
# compilación del fichero parcheado con las banderas del build
ninja -t commands libsystem_arm.a.p/hw_arm_sony_a6000.c.o | tail -1 | sed ... | bash   # sin avisos
```
