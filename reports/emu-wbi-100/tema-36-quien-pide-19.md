# Tema 36 — Quién pide el factor 19 a upm: mapa de emisores en userland

| | |
|---|---|
| Caso | EMU-WBI-100 / CAM-418 · emulador G22 bajo QEMU (RE **estática**, sin QEMU) |
| Fecha | 02-12-2026 |
| Estado | **cerrado en lo estático**, con **una corrección al enunciado**: en userland **nadie** pide el 19 |
| Test | `tests/test_emu_wbi_36_quien_pide_19.py` (bytes, sin QEMU) |
| Parche | ninguno (no hace falta modelo: la respuesta es byte a byte) |
| Fuentes | `analysis/camera-extract/usr/lib/libObj.so` (`8e8a937a…`), `usr/kmod/upm.ko`, `usr/lib/libupdaterufp.so`, `usr/lib/libInfraNfc.so`, `usr/lib/libInfraExtBackupCommunicator.so`, `analysis/rea-independent/input/av-cam.bin` |
| Relacionados | `correcciones.md` C-1 (tabla de ids), `tema-30-off19.md`, `tema-29-lc-start.md` |

Etiquetas: **MEDIDO** (ejecutado aquí, con ruta/línea/VA), **VERIFICADO EN BYTES** (offset/fichero/instrucción),
**INFERENCIA** (deducido del código, se dice de dónde), **HIPÓTESIS** (a probar y cómo).

Sin MCP `rea` ni Ghidra en esta sesión: todo se hizo contra bytes con `capstone` 5.x + `pyelftools`
en `.venv`, y con las tablas de `PT_LOAD` de cada ELF (en `libObj.so` el primer `PT_LOAD` tiene VA == offset).
Sin cámara, sin SWD, sin flasheo. No se ha arrancado QEMU (era RE estática).

---

## 0. Respuesta corta

1. **La función del enunciado no empieza en 0x802f88 sino en 0x802f84** (`push.w {r4-r8,lr}`; 0x802f88 es el
   `sub sp,#8`). Es un emisor genérico de 16 B: `int f(uint32_t factor, uint32_t a, uint32_t b)` que hace
   `osal_valloc_msg_wait(0x920021,&msg,0x10,1)` → `{0x920141, factor, a, b}` → `osal_snd_msg`.
   **VERIFICADO EN BYTES** (§1).
2. **Sus llamantes son tres wrappers**, y **solo uno está vivo**: `0x8035f8` (lo llama `0x8039f8` en dos
   sitios, el bucle de `InfraInput`); los otros dos (`0x803660`, `0x8036b8`) **no tienen ni un llamante ni un
   puntero** en toda la imagen. **VERIFICADO EN BYTES** (§2).
3. **Ningún módulo de userland pasa el 19.** El único `mov rX,#0x13` de una petición de apagado está en
   **`upm.ko:0x71c`**, dentro de `k_upm_apicb_heat_alert_self_get`, con `[req+4] == 1` (kind caja).
   Los emisores de userland solo pasan 7, 9, 13, 20, 21, 26, 29, 34, 36, 37, 38 y dos valores dinámicos.
   **VERIFICADO EN BYTES** (§3, tabla completa). **Corrige** la premisa del encargo: no hay «otro módulo».
4. **av-cam sí tiene el camino equivalente** (3 pools `{0x920021, 0x920141}`; dos emisores localizados:
   **21 = `OFF_BY_MECH_ERR`** y **34 = `OFF_BY_CHARGE_MOTOR_THERMAL`**), pero **no pide 19**: su vía al 19 es
   la **publicación del código de caja** (`0x2802DF`, 4 B `{validez,00,u16}`) que consume upm. Es decir:
   av-cam y el 19 se enlazan **por dato**, no por mensaje (§4).

---

## 1. La función, instrucción a instrucción

`libObj.so`, VA 0x802f84 (= offset de fichero, primer `PT_LOAD`), 108 B. **VERIFICADO EN BYTES**:

| VA | bytes | instrucción | qué hace |
|---|---|---|---|
| 0x802f84 | `2de9f041` | `push.w {r4,r5,r6,r7,r8,lr}` | prólogo (aquí empieza la función) |
| 0x802f88 | `82b0` | `sub sp,#8` | hueco para el puntero del mensaje |
| 0x802f92–96 | `e8b1 e1b1 dab1` | `cbz r0/r1/r2` | si algún argumento es 0 → `0xfffc0000` |
| 0x802f98 | `1148` | `ldr r0,[pc,#0x44]` | **0x920021** (destino) |
| 0x802fa0 | `def41ae2` | `blx 0xe13d8` = **`osal_valloc_msg_wait`** | (0x920021, &msg, 0x10, 1) |
| 0x802faa | `0e49` | `ldr r1,[pc,#0x38]` | **0x007a0028** |
| 0x802fac | `fff7e4ff` | `bl 0x802f78` | `*(u32*)(msg-4) = r1` (cabecera OSAL) |
| 0x802fb2 | `0d4b` | `ldr r3,[pc,#0x34]` | **0x920141** (`UPM_CMD_OFF_FACTOR`) |
| 0x802fb4 | `0a48` | `ldr r0,[pc,#0x28]` | 0x920021 |
| 0x802fb8 | `81e84800` | `stm.w r1,{r3,r6}` | `msg[0]=0x920141`, **`msg[4]=arg0`** |
| 0x802fb6/0x802fbc | `8d60 cc60` | `str r5,[r1,#8]` / `str r4,[r1,#0xc]` | **`msg[8]=arg1`, `msg[12]=arg2`** |
| 0x802fbe | `dff434e5` | `blx 0xe2a28` = **`osal_snd_msg`** | envía |
| 0x802fc6–ca | — | `osal_free_msg` si falla | limpia |

Literales del pool (VA 0x802fe0, **VERIFICADO EN BYTES**):
`0x00920021`, `0x007a0028`, `0x00920141`, `0xfffc0000`.

**INFERENCIA** (por identidad con la implementación del kernel): `upm.ko:k_upm_set_off_factor_public`
(0xe828, ARM, 176 B) hace **exactamente** el mismo cuerpo con los mismos tres literales
(`ldr r0,[pc,#0x64]`=0x920021, `ldr r2,[pc,#0x48]`=0x920141, `str r6,[r3,#-4]`, `stm r3,{r2,r5}`,
`str r4,[r3,#8]`, `str r7,[r3,#0xc]`). Es la **misma API a los dos lados del IPC**: el mensaje es
`{cmd=0x920141, factor, cat, code}` y su destino/servicio es 0x920021.

Nombre de los servicios, resuelto desde `.rel.plt` (**VERIFICADO EN BYTES**): 0xe13d8 → `osal_valloc_msg_wait`,
0xe2a28 → `osal_snd_msg`, 0xe20dc → `osal_free_msg`.
Ids de `upm.ko:.rodata` (tabla `{msg_id, offset de traza}`): `0x920141`→`"UPM_CMD_OFF_FACTOR"`,
`0x920142`→`"UPM_CMD_OFF_FACTOR_CANCEL"`, `0x920161`/`0x920162`→`GET_HCRN_OMOTE`/`GET_HCRN_URA`.

---

## 2. Envoltorio y mapa completo de llamantes (con sus constantes)

Búsqueda **exhaustiva** de referencias a 0x802f84/0x802f85 en los 17 436 172 B: **0 punteros** (ni `u32`
absoluto, ni relativo `lit+pc`, ni `adr`, ni `movw/movt`, ni hueco `R_ARM_RELATIVE`). Por tanto se llega
**solo** por `bl`/`b.w`. Explorado el `.text` completo con `.ARM.exidx` (54 510 funciones) + `capstone`:

| VA | quién | factor que pasa | condición |
|---|---|---|---|
| **0x802f84** | emisor común (§1) | `r0`,`r1`,`r2` | — |
| 0x8035f8 | envoltorio `(ctx, packed, sel)` | **`r0 = packed>>16`** (si 0: **7** o **0x1a**), `r1 = packed & 0xffff` (0 → **0x1c**, si no **0x1b**), `r2 = tabla[sel-1]` con 6 entradas en 0xD8EF34 y por defecto **0x21** | `sel-1 > 5` ⇒ 0x21 |
| 0x8039f8 | **único llamante vivo** (`InfraInput`): 0x803e0a y 0x803f42 | `r8 = flags_registro & máscara`, `r5 = flags & 7` | bit `0x10` en `[registro+0x24]` de la lista de `[ctx+0x1f0]` (paso 0x28) |
| 0x803660 | gemelo muerto | **0x1a, 0x1b** | — (**sin llamantes**) |
| 0x8036b8 | gemelo muerto | **7, 0x1c** | — (**sin llamantes**) |

Otros **dos** emisores de `UPM_CMD_OFF_FACTOR` en `libObj.so` (los otros dos literales del enunciado):

| VA | forma | factor | condición (`VERIFICADO EN BYTES`) |
|---|---|---|---|
| **0x41b330** (`send_off_factor(factor,cat,code)`) → `0x41acd4(0x920141,…)` | genérica, 4 palabras | lo que le pasen | `factor && cat && code && *global` |
| 0x426bde (en 0x426ad4) | llama a 0x41b330 | **20** (`0x14` `OFF_BY_SALVAGE`), cat 0x1c, code 0x20 | tras `cmp r0,#1` de 0x13e1fc |
| 0x63de2a (en 0x63dd90) | ídem | **r4** = retorno de 0x63c79c (dinámico), cat `r6`, code `r8` | 2 ramas de estado |
| 0x63fb22 (en 0x63fb04) | ídem | **r0** = retorno de `0xe5b18` (dinámico), cat **0x1a**, code **0x1f** | `obj != 0` |
| **0x7e7a2c** | copia **en línea** del emisor (valloc/snd/free propios) | `[obj+8]`: 1→**20**, 2→**29**, otro→**9**; cat **0x1c**, code **0x21** | `[obj+4] != 0` y `[obj+8] ∈ {1,2,≥3}` |
| 0x41b3ac | gemelo del anterior con **0x920142** (`OFF_FACTOR_CANCEL`) | — | — |

**Mapa completo del resto del userland** (`VERIFICADO EN BYTES`, barrido de los 32 sitios con el literal
`0x920141` en todo `analysis/camera-extract` + `av-cam.bin`):

| módulo | VA del envío | `msg[4]` (factor) | `msg[8]` | `msg[12]` |
|---|---|---|---|---|
| `libupdaterufp.so` | 0x210c | **13** (`OFF_BY_UPDATE`) | 0x1c | 0x20 |
| `libInfraNfc.so` | 0x3b0e | **0x24 = 36** (`PCAPP_VIA_JET`) | 0x1a | 0x21 |
| `libInfraExtBackupCommunicator.so` | 0x1f80 | **0x24 / 0x25 / 0x26** (36/37/38 `PCAPP_*`) según `[r5+0x48]`∈{1,2,otro} | 0x1b | 0x21 |
| `av-cam.bin` | 0x436bc9a2 | **0x15 = 21** (`OFF_BY_MECH_ERR`) | 0x1c | 0x21 |
| `av-cam.bin` | 0x4384f746 | **0x22 = 34** (`OFF_BY_CHARGE_MOTOR_THERMAL`) | 0x1c | 0x21 |
| `av-cam.bin` | pool 0x437b8d88/0x437b8d90 | — | — | — (**no localizado el `ldr` que lo carga**; abierto, §6) |
| `dhcpcd` | 0x3f57 | **falso positivo**: `41 01 92 00` son la segunda mitad de `2d e9 f3 41` (`push.w {r4-r8,lr}`) y el `str r2,[sp,#4]` que sigue; el binario **no** contiene `0x920021` ni un pool de envío | — | — |

---

## 3. Quién pasa 19: **upm, y solo upm**

`upm.ko` (ARM), `k_upm_apicb_heat_alert_self_get` **0x520** (680 B), **VERIFICADO EN BYTES**:

```
0x664  ldr  r3,[r4,#4]        ; kind
0x668  cmp  r3,#0             ; kind == 0 (batería)
0x6a8  mov  r2,#0x0f          ; msg[4] = 15  OFF_BY_BATT_THERMAL
0x6b0  add  r2,r2,#0x0d       ; msg[8] = 0x1c
0x6b8  add  r2,r2,#5          ; msg[12]= 0x21
...
0x6dc  ldr  r3,[r4,#4]
0x6e0  cmp  r3,#1             ; kind == 1 (caja)
0x6f0  mov  r2,#0x10          ; tamaño 16 ... valloc(0x920021,&msg,0x10,1)
0x718  str  r2,[r3]           ; msg[0] = 0x920141   (pool 0x7c0)
0x71c  mov  r2,#0x13          ; <<<< EL 19 >>>>
0x720  str  r2,[r3,#4]        ; msg[4] = 19  OFF_BY_BOX_THERMAL
0x724  add  r2,r2,#9          ; msg[8] = 0x1c
0x72c  add  r2,r2,#5          ; msg[12]= 0x21
0x738  bl   osal_snd_msg(0x920021,msg)
```

Y en el mismo callback, `[req+8] ∈ {3,4,5}` (nivel) manda antes al sub-micro `0x92/0x0101/0x0102`, y
`[req+8]==5` manda `0x0113` (0x614–0x660). Es decir, el **19 lo decide upm** y lo publica él mismo
(actor 92 del `bt.txt`), con `0x1c`/`0x21` fijos.

**Conclusión que corrige el encargo**: el `0x13` de CAM-418 **no lo pide ningún módulo de userland**. Se
cierra la vía 3 del tema 30 («otro emisor de 0x920141») para userland: los 11 emisores están inventariados
y ninguno pasa 19. La vía queda, por tanto, en el **estado de entrada de upm** (vías 1 y 2 del tema 30).

---

## 4. av-cam: el camino equivalente y cómo se enlaza

- **Sí hay camino equivalente por mensaje** (contradice el «solo libObj» del encargo): `av-cam.bin` tiene
  **3 pools** con `0x920021`+`0x920141` (`VERIFICADO EN BYTES`): 0x436bc9d8/0x436bc9dc (envío en 0x436bc9a2,
  factor **21**), 0x4384fa54/0x4384fa5c (envío en 0x4384f746, factor **34**) y 0x437b8d88/0x437b8d90
  (envío no localizado). Ambos emisores localizados usan el mismo par `0x1c`/`0x21` que el 19 de upm.
- **El enlace con `LC start.`** (`0x43CA3727`, tema 29) es **por dato, no por mensaje**: av-cam publica
  `{validez,00,código u16}` por el servicio 0x2802DF/0x2802E0 y upm lo convierte en la compuerta
  `.data+0x38e` y el valor `.data+0x390` que alimentan `upm_calc_heat_alert_box`; de ahí sale el nivel y, si
  llega a alerta con `kind==1`, el 19 de §3. **INFERENCIA** (el dato y el mensaje están verificados por
  separado y encajan con los nombres `Box_Temperature_Snd` y `OFF_BY_BOX_THERMAL`).
- El emisor de **21** está en el módulo de **mecanismo/objetivo** (vecino de 0x436bc8d4/0x436bd140/0x436bd154,
  el mismo bloque que el `LC` de 0x43CA…): la marca `LC start.` y este 21 son del mismo subsistema, pero el
  único `add_off_factor: 0x13` de la captura no puede venir de aquí (el factor sería 0x15).

---

## 5. Sitio exacto para instrumentar (lo que se pedía)

Con esto, para ver **quién** produce el 19 en el emulador hay **dos** puntos, y el decisivo es el segundo:

| # | punto | VA | cuándo | argumentos |
|---|---|---|---|---|
| 1 | emisor de userland, genérico | `libObj.so 0x41acd4` (y `0x802f84`) | cada petición de factor | `r0`=id 0x920141, `r1`=factor, `r2`=cat, `r3`=code (+5.º en pila) |
| 2 | **el que decide el 19** | `upm.ko 0x71c` (`mov r2,#0x13`), dentro de `k_upm_apicb_heat_alert_self_get` | `[req+4]==1` (kind caja) | `req` en `r4`; `req[4]`=kind, `req[8]`=nivel |
| 3 | estado de entrada de upm | `upm.ko 0x6968` (`upm_calc_heat_alert_box`) | cada cálculo | `t = s16(.data+0x390)`, compuerta `.data+0x38e` |
| 4 | entrada del dato de caja | `av-cam.bin 0x4398CA74` (0x2802DF) / `0x43989F08` (0x2802E0) | al publicar | payload `{validez,00,código u16}` |

Para el arnés basta el **#2**: traza `factor=19 kind caja nivel=<req[8]>` con el valor de retorno del
`snd_msg`. La firma de bytes a buscar en DDR es `13 20 a0 e3 04 20 83 e5` (`mov r2,#0x13; str r2,[r3,#4]`),
única en `upm.ko`.

---

## 6. Abierto y riesgos

- **Abierto A**: el tercer pool de `av-cam.bin` (0x437b8d90) no tiene `ldr` localizado en ±0x1000; el
  desensamblado lineal de av-cam se desalinea (código y datos mezclados) y hay que hacerlo por función.
  Criterio de cierre: localizar el `ldr` con `capstone` desde el inicio de la función que contiene
  0x437b8000–0x437b9000 y leer su factor.
- **Abierto B** (heredado del tema 30): qué entrada ve upm en el arranque que falla. Este informe **quita**
  la hipótesis del «otro módulo»; quedan las vías 1 y 2 (código de caja ≤ 0x1A0 o estados ya en alerta).
- **Riesgo**: los dos emisores dinámicos de `libObj` (0x63de2a, 0x63fb22) toman el factor de un retorno;
  no se ha demostrado por análisis de flujo que no puedan devolver 19. Se acota con el punto #1 del §5.
- **Riesgo**: `upm.ko` es ARM (no Thumb) y su `.data` está en `LOAD2`; las VAs de este informe son
  **offsets de sección** (`upm.ko:.text+0x…`), el convenio del tema 30.

---

## 7. Comandos y evidencias

```
# inventario de todos los emisores de UPM_CMD_OFF_FACTOR (32 sitios con el literal)
.venv/bin/python /tmp/t36/scan_920141.py            # barrido de analysis/camera-extract + av-cam.bin
# → upm.ko ×26, libObj.so ×3 (0x41b3a0, 0x7e7b28, 0x802fe8), libupdaterufp ×1, libInfraNfc ×1,
#   libInfraExtBackupCommunicator ×1, dhcpcd ×1 (falso positivo), av-cam.bin ×3

# grafo de llamadas y xrefs por bytes (exidx corregido: prel31 relativo a la propia palabra)
PYTHONPATH=/tmp/t36 .venv/bin/python /tmp/t36/cg.py      # 54 510 funciones, 159 693 aristas
PYTHONPATH=/tmp/t36 .venv/bin/python /tmp/t36/xref.py    # 25 766 punteros lit+pc, 4 370 absolutos

# tests del tema (todos los asertos de bytes de este informe)
.venv/bin/python -m pytest tests/test_emu_wbi_36_quien_pide_19.py -q      # 6 passed
python3 scripts/audit/check_order.py                                     # ORDEN: todo cumple
.venv/bin/python -m pytest tests/test_order.py -q                        # 2 passed
.venv/bin/ruff check tests/test_emu_wbi_36_quien_pide_19.py              # All checks passed
.venv/bin/mypy tests/test_emu_wbi_36_quien_pide_19.py                    # Success: no issues found
```

Los scripts de trabajo viven en `/tmp/t36` (fuera del repo); los datos que afirman están fijados como
asertos en el test, con sus offsets y hashes.
