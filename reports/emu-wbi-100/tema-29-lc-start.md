# Tema 29 (encargo «TEMA 32») — La cadena «LC start.» de av-cam

| | |
|---|---|
| Caso | EMU-WBI-100 / CAM-418 · emulador G22 bajo QEMU |
| Fecha | 01-12-2026 |
| Estado | **Cerrado en lo estático** (cadena, emisor y condición); **corregido el enunciado** (el emulador sí imprime `LC start.`); el factor 19 queda atado al **valor** publicado, no a un camino ausente |
| Parche | `scripts/emu/maquina/132-lc-start.patch` (ventana de código previo del sub-micro); línea añadida a `scripts/emu/maquina/orden.txt` |
| Test | `tests/test_emu_wbi_32_lc_start.py` (10 casos, sin QEMU) |
| Fuentes | `analysis/rea-independent/input/av-cam.bin` (11 427 236 B), `analysis/camera-dumps/20261130-419-reflash/lectura/0001-203730/bt.txt`, `analysis/emu-wbi-100/tema-21/emulador-20261130-419-corregido/bt.txt`, `analysis/camera-extract/usr/kmod/upm.ko` |
| Relacionados | `reports/emu-wbi-100/tema-03-termicos.md` (cadena térmica en `upm.ko`), `tema-04-factores.md` (id 19 = `OFF_BY_BOX_THERMAL`), `tema-21-anillo-boottime.md` (anillo legible), `tema-01-submicro.md` (enlace) |

Etiquetas: **MEDIDO** (leído en una captura o ejecutado, con ruta y línea), **VERIFICADO EN BYTES**
(fichero/offset/instrucción), **INFERENCIA** (deducido del código o los bytes), **HIPÓTESIS** (a probar y cómo).

Sin cámara: ni SWD, ni flasheo, ni USB real, ni escritura en la SD. Un solo QEMU autorizado y **no** se
lanzó: la máquina estuvo todo el turno entre 1,3 y 2,0 GB disponibles (por debajo del umbral de 2500 MB),
así que no hay medida nueva del emulador; se reutilizan las capturas de la oleada anterior.

---

## 0. Respuesta corta

1. **La cadena** `"LC start. "` (10 caracteres + NUL, con el espacio final) está **una sola vez** en
   `av-cam.bin`, fichero **0x766727** ⇒ **VA 0x43CA3727** con el convenio del repo (`VA = 0x43541000 +
   offset`). **VERIFICADO EN BYTES**.
2. **No tiene ninguna referencia absoluta en la imagen**: ni `u32` igual al VA, ni `movw/movt` con las dos
   mitades, ni desplazamiento de 16 bits, ni el `u32` de 0x763727 ni el de 0x766727. Es decir: la función
   que la imprime **llega por dirección calculada** y por eso no se puede citar por xref estática. Es la
   única afirmación negativa del informe y está acotada a «puntero de 32 bits en esta imagen».
3. **Qué hace av-cam justo después** (esto sí está en bytes): av-cam **no** pide el factor 19 a upm, **no**
   llama a `setCautionOffFactor` (eso es `libObj.so`) y **no** lee temperatura «directamente» del
   sub-micro: **publica** un bloque de 4 B `{validez, 00, código u16}` como servicio del subsistema 0x28
   —síncrono `0x2802DF`, asíncrono `0x2802E0`— y **upm** lo convierte en el factor **19
   (`OFF_BY_BOX_THERMAL`)**.
4. **El emulador sí llega al camino**: imprime `LC start.` (MEDIDO). Lo que no escribe es
   `add_off_factor: 0x13`, y no lo escribe porque el **código de caja** que publica av-cam en el emulador
   es el de la trama rejugada (**611 = 0x0263**, por encima de los umbrales 416/424 de `upm.ko`), mientras
   que en la cámara de ese arranque el código tuvo que ser **≤ 0x1A0** (con 0x0000 como valor más
   probable). **Veredicto: síntoma = «no se ejecuta el camino»; causa = el valor publicado en la ventana
   que abre `LC start.`, no un hilo, un timeout ni un mensaje que falte.**

---

## 1. La cadena, completa y etiquetada

**VERIFICADO EN BYTES** (`analysis/rea-independent/input/av-cam.bin`):

| qué | valor |
|---|---|
| Fichero / offset de inicio | `av-cam.bin` **0x766727** |
| VA (convenio del repo) | **0x43CA3727** |
| Bytes | `4c 43 20 73 74 61 72 74 2e 20 00` = `"LC start. "` + NUL (NUL en 0x766731) |
| Apariciones | **1** en toda la imagen (barrido exhaustivo, `find` desde 0) |
| Precedido por | `"UNKNOWN\0"` (0x76671F) y una tabla de bytes ascendentes que acaba en `0xff` |
| Seguido por | `"[CAMERA_MAIN_LC]: full_count:0x%04x"` (0x43CA3732), `buffer_user_id=%04x`, `area[60].zpd_flags=`, `iris_cur=%d`, `LC_GetZpdResultInfo:Error`, y los nombres RTTI `N6Camera2LC10SearchSpecE` (0x43CA7961) |
| Familia | el resto de esa ventana de `.rodata` es el módulo **LC** de `Camera2` (nombres de clase `Camera2::LC::*`, `lc_BracketAF.cpp`) |

**INFERENCIA**: el literal vive en el bloque de `.rodata` del módulo **LC** (bucle de control de
objetivo/enfoque, `Camera2::LC::`), cuyas cadenas de traza son todas `[CAMERA_MAIN_LC]: …`; es una etiqueta
de arranque de ese módulo, no un mensaje de error.

### 1.1 Por qué no hay función que citar por xref

**VERIFICADO EN BYTES**, cuatro barridos sobre los 11 427 236 B:

| búsqueda | resultado |
|---|---|
| `u32 == 0x43CA3727` | 0 |
| `u16 == 0x3727` / `u16 == 0x7727` (mitad baja / desplazamiento de página) | 16 / 24 apariciones, ninguna en una tabla de cadenas |
| `movw #0x3727` / `movt #0x43CA` (16 registros) | 0 |
| `u32 == 0x763727` (VA − base, forma relativa) y `0x766727` (offset de fichero) | 0 |

Contraste que descarta que el convenio esté mal: en la **misma** página hay punteros absolutos que
resuelven a cadenas coherentes (`0x43CA7961` → `"N6Camera2LC10SearchSpecE"`, `0x43CAF240` →
`"pe_id:0x%02x from_lsi…"`). Luego el mapa lineal es correcto y **la cadena no está referenciada por
puntero**: quien la imprime la alcanza con una base registrada en ejecución (o con una tabla que este
volcado no trae). **Consecuencia honesta: no se puede nombrar la función por xref; sí se puede nombrar
todo lo que ocurre alrededor, que es lo que decide el factor.**

### 1.2 Lo que sí queda claro de la posición temporal (**MEDIDO**)

`analysis/camera-dumps/20261130-419-reflash/lectura/0001-203730/bt.txt`:

```
227  0:   94 M  EV OFF: act_cmp: 155, act_count:1
228  2:    3 B  LC start.
229  2:   92 M  EV OFF add_off_factor: 0x13
```

y se repite en el segundo ciclo (1258–1259). En la cámara la marca cae **entre** el último `act_cmp` y el
factor 19, 89 ms antes de él (0x92 − 0x03). En el arranque **bueno** (4.11,
`analysis/camera-dumps/20261128-reanudacion-normal/boottime.txt`) **no hay** `LC start.` en toda la
reanudación y el primer `add_off_factor` es el `0x7` del pulsador (línea 481): la marca es de la
reanudación *con reinicio del módulo LC*, justo la que se tuerce en el 4.19/4.20.

---

## 2. Qué hace av-cam con la temperatura (bytes)

Todo **VERIFICADO EN BYTES** en `av-cam.bin` (Thumb-2, capstone 5.0.7; desensamblado reproducible con el
comando del §7):

| función | VA | qué hace |
|---|---|---|
| *getter* de la respuesta síncrona | **0x43B5CC3A** | `push; mov r4,r0; bl 0x4398C950` (registro del sensor) `; ldrb.w r3,[r0,#0x72]; strb r3,[r4]` → **byte 0 = validez**; `ldrh.w r0,[r0,#0x70]; strh r0,[r4,#2]` → **bytes 2..3 = código de caja (u16 LE)**; `pop` |
| manejador síncrono `0x2802DF` | **0x4398CA74** | toma el testigo, llama al *getter* sobre el búfer del mensaje y responde con el id del pool de **0x4398CA98 = 0x000280DF** |
| emisor asíncrono | **0x43989F08** | mismos dos campos (`strh r3,[r5,#2]` desde `u16 [r6,#0x70]`, `strb r3,[r5]` desde `byte [r6,#0x72]`), `memcmp` de 4 B con lo enviado y `memcpy` al búfer; id en el pool **0x43989FAC = 0x000280E0** |
| decodificador de la trama | **0x43989EC8** | `registro[0x70] = (src[0x29] << 8) | src[0x2A]` y `registro[0x72] = 1` (validez) |
| emisor del estado de batería | **0x4398A288** | 26 B por `0x28022E` (pool 0x4398A2DC); coincide con lo ya descrito en `docs/PENDIENTES.md` (ARNES-BATERIA) |

**INFERENCIA**: el *payload* es `{validez, 00, código u16}`; en `upm.ko` `memcpy` a `.data+0x346..0x349`
deja **`+0x38E = payload[0]`** (compuerta de caja) y **`+0x348 = payload[2..3]`** (código), que es
exactamente lo que midió el tema 03 (bloque `{01 00 <u16>}`). Los nombres del enlace (`Box_Temperature_Snd`,
ítem 0x93) confirman el papel del servicio.

**Y después, en upm** (bytes ya verificados en `tema-03-termicos.md` §2, no se repiten): compuerta
`.data+0x38E == 1` → `t = s16(.data+0x390)` → umbrales del juego B (entra en alarma con **`t ≤ 0x1A0`
= 416**, sale con `t > 0x1A8` = 424) → estados 2/3 → nivel 5 → `k_upm_apicb_heat_alert_self_get` manda a
`0x920021` el mensaje `{0x920141, 19, 0x1c, 0x21}` → `add_off_factor: 0x13` =
**`OFF_BY_BOX_THERMAL`** (id 19 de la tabla de `libObj.so`, tema 04).

---

## 3. Por qué el emulador no llega — corrección y causa

### 3.1 Corrección al enunciado (**MEDIDO**)

El emulador **sí imprime** `LC start.`:

```
analysis/emu-wbi-100/tema-21/emulador-20261130-419-corregido/bt.txt
428  2:    3 B  LC start.
540  0:   94 M  EV OFF: act_cmp: 102, act_count:2
541  0:   94 M  EV OFF: act_cmp: 155, act_count:1
542  0:   94 M  EV OFF: act_cmp: f8, act_count:0
```

Lo que no aparece en ninguno de los dos anillos del emulador es `add_off_factor`
(`grep -c add_off_factor` = **0** en `tema-21/…/bt.txt` y en `tema-31/bt.txt`; **6** en la captura de la
cámara del 4.19, líneas 229, 334, 432, 1259, 1364). El enunciado («no se escribe LC start ni el factor»)
venía del análisis del tema 21 **antes** del parche `121-anillo-boottime-etapa`, cuando el anillo se
borraba y solo se leía una línea; con el anillo sano la marca está.

Segundo matiz **MEDIDO**: en la cámara la marca cae **entre** `act_cmp 155` y el factor; en el emulador
cae **antes** de todo el bloque `EV OFF` (línea 428 frente a 540). O sea, la marca no *dispara* el factor:
solo señala el instante en que el módulo LC de av-cam (re)arranca.

### 3.2 La causa: el valor de la ventana, no el camino

**INFERENCIA** (encadenada y con las dos mitades medidas):

1. El factor 19 solo puede salir si `upm` ve la compuerta a 1 **y** un código de caja `≤ 0x1A0`.
2. El código que publica av-cam sale de `registro[0x70]`, que rellena el decodificador de la trama del
   sub-micro (`0x43989EC8`). En el emulador la trama se **rejuega** de una captura y su campo de caja vale
   **611 = 0x0263** (medido por el tema 03 en el sello: `.data+0x390/0x348/0x454 = 611`), es decir
   **por encima** de 416/424 → estado 3 (normal) → nivel 2 → **sin factor**. Con eso el emulador es
   coherente: no hay nada roto, hay un valor distinto.
3. En la cámara del 4.19/4.20 el factor 19 sale a los 89 ms de `LC start.`, con la cámara **fría** y el
   aviso de «calentamiento» en pantalla: el código que leyó upm tenía que ser `≤ 416`, y el candidato con
   fundamento es **0x0000** —el registro del sensor todavía sin refrescar en el instante de la consulta—
   que es justo el caso que el tema 03 dejó abierto («caja 0x0000 ⇒ nivel 5 ⇒ factor 19»).
4. **HIPÓTESIS principal** (no se puede cerrar sin volcar `upm.ko:.data+0x390` en el arranque que falla):
   la reanudación del 4.19/4.20 reinicia el módulo LC; av-cam responde a `0x2802DF` con `{1, 00, 0x0000}`
   antes de decodificar la primera trama buena, y upm lo toma por el valor más caliente. Cómo se cierra sin
   cámara: con el parche 132 (§4) y el anillo de `boottime` del emulador, comprobando que aparece
   `add_off_factor: 0x13`; y en cámara, leyendo los tres campos de `upm.ko:.data` en ese arranque.
5. **Descartado** aquí: que falte un hilo (la marca sale), un timeout (no hay: `RE_SUBMICRO_LINK.md` §2),
   el objetivo ni el sensor de imagen (la cadena térmica no los toca), ni un mensaje del sub-micro por
   `0x920141` desde av-cam (av-cam nunca manda factores: su único camino es el bloque de 4 B).

---

## 4. El parche: `132-lc-start.patch`

Qué añade (35 líneas útiles, `qemu/hw/arm/sony_a6000.c`, aplica limpio sobre el árbol del arnés —MEDIDO,
`patch -p1` rc=0— y **no** cambia nada por defecto):

1. Tres campos en `A6KMachineState`: `lc_precode`, `lc_pre_n`, `lc_pre_left`.
2. En `a6k_submicro_slot_a()`, antes del CRC: mientras queden intercambios, escribe `lc_precode` en
   **+0x3A/+0x3B** de la trama servida (el mismo par de bytes que usa el tema 13) y descuenta. El CRC se
   recalcula después, así que la trama sigue siendo válida para av-cam.
3. En `a6k_wbi_boot()`, al validar el descriptor `A6KW`: `lc_pre_left = lc_pre_n` — cada reanudación abre
   una ventana nueva.
4. En `a6k_init()`: `A6K_LC_PRECODE=CODE[,N]` (por defecto apagado, `-1` = rejuego puro).

Uso para reproducir el caso: `A6K_LC_PRECODE=0x0000,1`. Por qué es fiel y no más permisivo: el valor que
se sirve es un **código crudo** del mismo campo, en la misma posición y tamaño, y sólo durante los
intercambios que se pidan; sin la variable el emulador se comporta exactamente como hasta ahora. No
duplica el modelo de térmicos del tema 13 (`thermal-codes=`), que sigue mandando si se usa a la vez.

Línea añadida a `scripts/emu/maquina/orden.txt` (al final): el test de integración del tema 25 exige que
todo `.patch` del directorio esté allí exactamente una vez.

---

## 5. Medidas y comprobaciones

```
.venv/bin/python -m pytest tests/test_emu_wbi_32_lc_start.py -q      # 10 casos
python3 scripts/audit/check_order.py
.venv/bin/python -m pytest tests/test_order.py -q
.venv/bin/ruff check tests/test_emu_wbi_32_lc_start.py
.venv/bin/mypy tests/test_emu_wbi_32_lc_start.py
# desensamblado reproducible:
.venv/bin/python -c "…capstone sobre 0x43B5CC3A / 0x43989EC8 / 0x43989F08…"
```

(La compilación de QEMU no se repitió: no se lanzó la VM por falta de memoria; el parche es aditivo y sus
cuatro puntos se han comprobado con `patch -p1` sobre el árbol del arnés y con lectura del código.)

## 6. Límites

- **No** hay volcado de `upm.ko:.data+0x38E/0x390` del arranque que falla en cámara: el valor 0x0000 es
  **HIPÓTESIS**, no medida.
- **No** se ha podido nombrar la función que imprime `LC start.` (no hay xref estática; §1.1). REA se
  intentó dos veces en esta sesión (`session_daemon.py` sobre `av-cam.bin`): el arranque en frío se
  abortó y la máquina quedó con la swap llena (dos Ghidra de 0,9 GB a la vez, 1,3–2,0 GB disponibles), así
  que la ingeniería inversa se hizo sobre bytes con capstone, como en el tema 05.
- **No** se ha ejecutado el emulador: sin memoria no se autoriza QEMU. El factor 19 en el emulador con
  `A6K_LC_PRECODE=0x0000,1` está **sin medir** (criterio de cierre del §3.2).
- El informe no dice nada sobre si el aviso de «calentamiento» de la interfaz usa el mismo id: eso es del
  tema 04.

## 7. Enlaces

- Evidencia de bytes: `analysis/rea-independent/input/av-cam.bin`, `analysis/camera-extract/usr/kmod/upm.ko`.
- Capturas: `analysis/camera-dumps/20261130-419-reflash/lectura/0001-203730/bt.txt`,
  `analysis/camera-dumps/20261128-reanudacion-normal/boottime.txt`,
  `analysis/emu-wbi-100/tema-21/emulador-20261130-419-corregido/bt.txt`.
- Informes: [tema 01](tema-01-submicro.md), [tema 03](tema-03-termicos.md), [tema 04](tema-04-factores.md),
  [tema 21](tema-21-anillo-boottime.md).
