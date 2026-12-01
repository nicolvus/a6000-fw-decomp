# Tema 33 — RE estático de «LC start.» en av-cam (sin QEMU)

| | |
|---|---|
| Caso | EMU-WBI-100 / CAM-418 · emulador G22 bajo QEMU |
| Fecha | 01-12-2026 |
| Estado | **Cerrado en estático**: sitio exacto, función, condición de entrada, qué hace después y veredicto (síntoma) |
| Parche | ninguno: no hay nada que modelar en la máquina (ver §4) |
| Test | `tests/test_emu_wbi_33_lc_start_re.py` (8 casos, solo bytes, 2,5 s) |
| Fuentes | `analysis/rea-independent/input/av-cam.bin` (11 427 236 B, sha256 `b60c845c…`), REA (`av-cam.sock`), `analysis/camera-dumps/20261130-419-reflash/lectura/0001-203730/bt.txt`, `analysis/emu-wbi-100/tema-21/emulador-20261130-419-corregido/bt.txt` |
| Relacionados | `tema-29-lc-start.md` (misma cadena, **VA errónea**, ver §1.1), `tema-03-termicos.md`, `tema-04-factores.md`, `correcciones.md` C-1 |

Etiquetas: **MEDIDO** (captura real o ejecución, con ruta/línea), **VERIFICADO EN BYTES**
(fichero/offset/instrucción), **INFERENCIA** (deducido del código), **HIPÓTESIS** (a probar y cómo).
Sin cámara y sin QEMU: esta entrega es estática. No se arrancó ninguna VM.

---

## 0. Respuesta corta

1. **Quién la imprime** — la función que entra en **0x437C1468** (`30 b5 85 b0` = `push {r4,r5,lr}; sub sp,#0x14`).
   La cadena se materializa en **0x437C1560/0x437C1562** (`32 4b` = `ldr r3,[pc,#0xc8]`; `7b 44` = `add r3,pc`)
   desde el pool **0x437C162C = `0x004E61C1`**: `0x004E61C1 + 0x437C1566 = 0x43CA7727`. **VERIFICADO EN BYTES**.
2. **Condición de entrada** — **ninguna propia**: el bloque del mensaje es recto (sin ramas). La función se llama
   **una sola vez**, incondicionalmente, desde **0x437881BE**, dentro de la secuencia de arranque «Liro Start»
   (entrada **0x43787F78**, que imprime `[CAMERA_MAIN]: Liro Start`). Que salga o no depende de que esa secuencia
   corra (reinicio del módulo LC), no de la temperatura. **VERIFICADO EN BYTES** + **INFERENCIA**.
3. **Qué hace justo después** — **no** pide ningún factor: rellena un **mensaje de texto**
   `vsnprintf(buf+2, 0x32, "%4X %s %s", 3, "B ", "LC start. ")` en **0x439C1C2C** (vsnprintf de newlib) y lo
   despacha por los thunks de tabla `0x435612D0` (reserva, vtable+0x1F0) / `0x43561228` (envía, +0x1D8) /
   `0x435612EC` (libera, +0x1F4) con id **0x008F013A**; luego manda un segundo mensaje **0x0110027C**. No llama a
   upm, no usa `setCautionOffFactor` (esa API vive en `libObj.so`, no en av-cam) y **no toca** el camino térmico de
   caja (`0x43989EC8` / `0x43989F08` / `0x4398CA74`): no hay ni una llamada a ellos en toda la función.
4. **Causa o síntoma** — **SÍNTOMA**: es la marca de arranque del módulo LC, escrita en el log de texto. El
   `add_off_factor: 0x13` (= id 19 `OFF_BY_BOX_THERMAL`, `correcciones.md` C-1) lo produce **upm** al leer el
   bloque de 4 B del servicio de caja, no esta función.

---

## 1. La cadena y su referencia (bytes)

**VERIFICADO EN BYTES** en `analysis/rea-independent/input/av-cam.bin`, base `0x43541000`:

| qué | valor |
|---|---|
| Fichero | **0x766727** (= 7759655, confirmado con REA `address_to_file_offset`) |
| VA | **0x43CA7727** |
| Bytes | `4c 43 20 73 74 61 72 74 2e 20 00` = `"LC start. "` + NUL |
| Apariciones | **1** (`d.count`) |
| REA `xrefs 0x43ca7727` | **vacío** — no hay referencia *absoluta* |
| `u32 == 0x43CA7727` / `u32 == 0x766727` | **0 / 0** (`search_bytes` `2767ca43`, `27676600`) |
| `movw #0x7727` / `movt #0x43ca` | **0** en los 16 registros (barrido de las 32 codificaciones) |

### 1.1 El mecanismo: los literales de av-cam son **desplazamientos PC-relativos**

En `av-cam.bin` las cadenas **no** se referencian por VA absoluta. El compilador emite:

```
ldr r3, [pc, #imm]     ; carga un DESPLAZAMIENTO (p. ej. 0x004E61C1)
add r3, pc             ; r3 = desplazamiento + (PC de la instrucción + 4)
bl  0x439C1C2C         ; usa r3 como puntero a la cadena
```

Es el motivo real de que no exista xref absoluta, y **corrige la explicación del tema 29** («llega por dirección
calculada»): sí hay referencia estática, pero es un `u32` **relativo** que REA/Ghidra resuelve cuando reconoce el
par `ldr`+`add`. Ejemplos verificados: `0x437C0DBC → 0x43CA771F "UNKNOWN"`, `0x437C1E6E → 0x43CA7732
"[CAMERA_MAIN_LC]: full_count:0x%04x"`, `0x437C1562 → 0x43CA7727 "LC start. "`.

**Corrección al tema 29**: su VA (`0x43CA3727`) está desplazada **0x3000**; `0x43541000 + 0x766727 = 0x43CA7727`.
El error está también dentro de `tests/test_emu_wbi_32_lc_start.py` (líneas 45, 73, 183). Su conclusión
cualitativa (sin puntero absoluto) sigue siendo válida; su motivo, no.

### 1.2 Barrido reproducible (para cualquier otra cadena)

1. Buscar los sitios `add rD, pc`: media palabra con `(hw & 0xFF78) == 0x4478` → **99 652** sitios.
2. Para cada sitio `S`, calcular `W = destino − (S+4)` y mirar si ese `u32` aparece a ≤ 0x800 B de `S`.
3. Para `0x43CA7727` salen **2** candidatos; el segundo (`0x43806D02`) es un falso positivo (su cadena resuelta es
   `"LR REQFSP End"`). Queda **1**: `0x437C1562`.

---

## 2. La función que imprime (0x437C1468)

**VERIFICADO EN BYTES** (desensamblado con capstone 5.0.7, Thumb-2). Ghidra **no modela** esta función
(`resolve_containing_procedure` → `not_in_procedure`; su vecina `FUN_437c1394` acaba en `0x437C1435`).

```
437C1538  ldr  r0,[pc,#0xa4]      ; 0x008F013A     (id de mensaje)
437C153A  str  r3,[r1,#-4]!
437C153E  movs r2,#0x34           ; tamaño del registro
437C1540  adds r3,#1
437C1542  bl   0x435612D0         ; vtable+0x1F0: reserva el mensaje  -> r0 = err
437C1546  mov  r5,r0
437C1548  cbnz r0,0x437C1580      ; única rama: si falla la reserva, salta el texto
437C154A  ldr  r4,[sp,#0xc]       ; puntero al registro
437C154C  movs r3,#9
437C154E  ldr  r2,[pc,#0xd4]      ; 0x43C382AE  "%4X %s %s"
437C1550  movs r1,#0x32           ; 50
437C1552  mov  r0,r4
437C1554  add  r2,pc
437C1556  strh r3,[r0],#2         ; cabecera u16 = 9;  r0 = buf+2
437C155A  ldr  r3,[pc,#0xcc]      ; pool 0x437C1628 = 0x00539AEA
437C155C  add  r3,pc              ; -> 0x43CFB04A  "B "
437C155E  str  r3,[sp]
437C1560  ldr  r3,[pc,#0xc8]      ; pool 0x437C162C = 0x004E61C1
437C1562  add  r3,pc              ; -> 0x43CA7727  "LC start. "      <-- LA CADENA
437C1564  str  r3,[sp,#4]
437C1566  movs r3,#3
437C1568  bl   0x439C1C2C         ; vsnprintf(buf+2, 50, "%4X %s %s", 3, "B ", "LC start. ")
437C156C  strb.w r5,[r4,#0x33]
437C1574  bl   0x43561228         ; vtable+0x1D8: envía el mensaje
437C157C  bl   0x435612EC         ; vtable+0x1F4: libera
437C159C  ldr  r0,[pc,#0x48]      ; 0x0110027C  (segundo mensaje, estructura {3,6,0x22,0})
437C15A4  bl   0x435612D0         ; reserva
437C15BE  bl   0x4356120C         ; envía
```

- **Por qué el texto cuadra con la cámara**: `"%4X %s %s"` con `(3, "B ", "LC start. ")` da `"   3 B LC start. "`,
  que es justo lo que se lee en `bt.txt` **MEDIDO**: `2:    3 B  LC start. ` (línea 228; repetido en 1258).
  La columna `2:` la pone el anillo, no la cadena.
- `0x439C1C2C` es **vsnprintf** (marco de 0x1D8 B, llama a 0x439C6E54/0x439C6E6C/0x439C1ED0 y escribe el NUL).
  **VERIFICADO EN BYTES**.
- Los tres `0x435612xx` son **thunks de tabla**: cargan el global `0x4401EEE4+0x16DC`, toman `[+0x14]` y hacen
  `blx [.. +0x1D8/0x1EC/0x1F0/0x1F4]`. Es el bus de mensajes/registro de Camera2. **INFERENCIA** por la forma.
- **35 llamadas** en la función (`branches.py`), entre ellas `0x4375E2D0, 0x43777158, 0x437772A8, 0x437672D4,
  0x43A3A9B4, 0x43758944, 0x43763DEC, 0x43547C28, 0x43AF2852, 0x43758A8C, 0x43B718F4, 0x43ADAA0A, 0x4373D0E8,
  0x4378A3A8, 0x43AE6738, 0x436EEC64, 0x435612B4, 0x437CA7F0, 0x4376CCE0, 0x439D6D00, 0x43778734, 0x43AE6872,
  0x43ADA278, 0x43A0CA14, 0x436EECDC, 0x439C1C2C, 0x437C7704 …`. **Ninguna** es `0x43989EC8`, `0x43989F08`,
  `0x4398CA74` ni `0x43B5CC3A` (el camino térmico). **VERIFICADO EN BYTES**.

---

## 3. ¿Causa o síntoma? — **SÍNTOMA**

1. Lo que hace el bloque es **texto**: un `vsnprintf` a un registro que se envía por el bus de mensajes.
   No hay ni una escritura a un servicio de upm ni un id de factor en toda la función. **VERIFICADO EN BYTES**.
2. **El emulador ya la imprime y no hay factor**: `analysis/emu-wbi-100/tema-21/emulador-20261130-419-corregido/bt.txt:428`
   (`2:    3 B  LC start. `) y `grep -c add_off_factor` = **0** en ese mismo fichero. Si la marca fuera causa,
   el emulador tendría el factor. **MEDIDO**.
3. En la cámara el factor llega **89 ms después** (`0x92 − 0x03`, líneas 228-229) y lo emite **upm** en su monitor
   térmico, no av-cam (`tema-03` §2: `{0x920141, 19, 0x1c, 0x21}` → `0x920021`). **MEDIDO** en la captura.
4. La marca es **reinicio del módulo LC**: no aparece en la reanudación buena del 4.11
   (`20261128-reanudacion-normal/boottime.txt`) y sí en la del 4.19/4.20. Sirve de **testigo**, no de causa.

---

## 4. Qué necesita el camino y qué modela hoy el emulador

| requisito | ¿lo pide esta función? | emulador hoy |
|---|---|---|
| av-cam cargado y ejecutando | sí (es su código) | sí — **MEDIDO**, imprime la misma línea |
| bus de mensajes de Camera2 (`0x4401EEE4+0x16DC`) y `vsnprintf` | sí | sí: es código propio de av-cam, no emulado |
| objetivo montado (E-mount) | **no** (la función no toca LC/lens) | modelo `lens=` en `sony_a6000.c` |
| sensor de imagen | **no** | modelado |
| temporizador / timeout | **no** (no hay `cmp` de tiempo ni cola) | — |
| mensaje del sub-micro | **no** (ninguna llamada a submicro) | rejuego de la trama + parche `132-lc-start` |

**Conclusión (§4)**: el camino del «LC start.» ya funciona en el emulador y no depende de nada que falte modelar.
**No hace falta parche 133-*.** Lo que falta para el factor es el **valor** del código de caja en la ventana, que es
el objeto del tema 29 / parche 132.

---

## 5. Si se quiere trazar el factor (sitio exacto, no está en esta función)

El único camino av-cam → upm para el id 19 es el bloque de 4 B `{validez, 00, código u16}`:

| punto | VA | instrucción / registro |
|---|---|---|
| decodifica la trama del sub-micro | **0x43989ED6** | `strh.w r3,[r1,#0x70]` — escribe el **código de caja u16** (de `src[0x29]<<8 \| src[0x2A]`) en el registro del sensor; `0x43989EDC` `strb.w r3,[r1,#0x72]` = validez. **VERIFICADO EN BYTES** |
| getter de la respuesta síncrona | `0x43B5CC3A` | copia `byte[+0x72]` y `u16[+0x70]` al mensaje |
| handler `0x2802DF` / emisor `0x2802E0` | `0x4398CA74` / `0x43989F08` | ids en los pools `0x4398CA98` / `0x43989FAC` (comprobados en el test) |
| consumo en upm | `upm.ko` | compuerta `.data+0x38E`, código en `+0x348`/`+0x390`, umbrales 0x1A0/0x1A8 → factor 19 (`tema-03`) |

Para el emulador: `A6K_LC_PRECODE` inyecta en la trama en **+0x3A/+0x3B** (parche `132`), mientras que el
decodificador que he trazado lee `src[0x29]/src[0x2A]` del búfer que recibe. **HIPÓTESIS** a comprobar sin cámara:
si ese búfer es la trama completa, el par inyectado no llega a la compuerta y el parche 132 no podría producir
`0x13`; se comprueba con `A6K_LC_PRECODE=0x0000,1` y `add_off_factor` en el anillo, o trazando el `r1` de
`0x43989ED6` (registro del sensor) contra `out+0x11`.

---

## 6. Comprobaciones

```
.venv/bin/python -m pytest tests/test_emu_wbi_33_lc_start_re.py -q   # 8 passed in 2,51s
python3 scripts/audit/check_order.py                                 # ORDEN: todo cumple
.venv/bin/python -m pytest tests/test_order.py -q                    # 2 passed
.venv/bin/ruff check tests/test_emu_wbi_33_lc_start_re.py            # All checks passed!
.venv/bin/mypy tests/test_emu_wbi_33_lc_start_re.py                  # Success: no issues found
```

REA (sesión caliente `analysis/rea-independent/out/av-cam.sock`, `q.py`):
`read_bytes 0x43ca7727` → `4c432073746172742e2000…`; `address_to_file_offset` → `7759655`; `xrefs 0x43ca7727` → `[]`;
`search_bytes 2767ca43` → 0; `search_bytes 27676600` → 0; `xrefs 0x43ca7732` → `0x437c1e6e`; `xrefs 0x43ca771f` →
`0x437c0dbc` (el mecanismo del §1.1).

## 7. Abierto / riesgos

- **VA del tema 29**: corregir `0x43CA3727 → 0x43CA7727` en `reports/emu-wbi-100/tema-29-lc-start.md` y en
  `tests/test_emu_wbi_32_lc_start.py` (los 3 sitios). No los toco yo: son de otro dueño.
- **+0x29/+0x2A vs +0x3A/+0x3B** (§5): una comprobación de 1 arranque con `A6K_LC_PRECODE=0x0000,1`.
- «Liro Start» (0x43787F78) no tiene ningún `bl`/`blx` en la imagen: entra por tabla/puntero. No afecta al veredicto.
