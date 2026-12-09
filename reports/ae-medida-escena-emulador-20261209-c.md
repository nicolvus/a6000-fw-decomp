# La medida de la AE en la máquina completa: qué la produce, qué deja QEMU y por qué el modelo no muerde

9 de diciembre de 2026 (sesión C). Rama `cfw/422-integrado`, repo `camara-integrado`. Motor: el árbol
`~/.cache/a6000-emu/emu-fidelidad/a6000-qemu` (parches 1xx–202 + **203** de esta sesión), enlazado como
`~/.cache/a6000-emu/maq-pruebas` (`prepara_maq.sh` + re-apuntado de los dos binarios, ver §7). NAND
sellada de la 4.34 (`build/emu434/usb/escalera.nand`, copiada por sesión), escenas sintéticas por
`SENSOR=`, dial **A** (`mode-dial=5`). Sin cámara física, sin flasheo, sin SWD. QEMU apagado al terminar.

Continúa `reports/ae-medida-escena-emulador-20261209-b.md` y contesta su §5 con bytes y con una
perturbación controlada. **Corrige una conclusión suya** (la del `>>1` como salida de la rejilla hacia
la AE) y **cierra el diagnóstico**: la AE no es ciega por falta de apertura; su presupuesto de luz se
lee de un bloque que en el emulador está a cero y que **el invitado reescribe en cada cuadro**, así que
un modelo que escriba ese campo desde un dispositivo queda inerte (medido, §4).

## 0. Resumen medido

| Pregunta | Respuesta |
|---|---|
| ¿Quién produce lo que lee la AE? | El control de exposición **`0x4383FE10`** toma el presupuesto de Tv de **`[AE+0x154]`** y, con el pestillo `[AE+0x2BE] != 1`, de **`[AE+0x164]`**; le resta `0x4382FEFC([AE+0x15E])` y pasa el resultado a la decisión **`0x437B061C`** (§1) |
| ¿Dónde está ese objeto? | `0x43F79F94`, `.data` de la imagen (getter `0x4383FBC4`; `xrefs` de REA: 13 referencias, todas en `0x437Bxxxx`/`0x4383Fxxx`) |
| ¿Qué deja QEMU hoy? | `[AE+0x154] = [AE+0x164] = [AE+0x58] = 0x0A00` (Tv 64 s) y `[AE+0x15E] = 0x1000` (1 s) **con cualquier escena**; la decisión devuelve `out[0]=0x0A00`, `out[2]=6` |
| ¿Llega la escena a la AE? | **No.** El consumidor de la rejilla `0x43855C84` **no se ejecuta** (0 visitas en ~20 s de vista en vivo + disparo) y el bloque que la AE copia (`param_2+0x4BC`, `param_2 = 0x95084A70`) tiene la rejilla a **cero** (`build/emu434/ae2a/probe2.log`) |
| ¿Es el campo el presupuesto de luz? | **Sí, medido**: escribiéndolo en `0x4383FE10` la decisión pasa de `0x0A00/6` a `0x0DFB/1` (`0x0E00`) y a `0x1015/0` (`0x1200`, `0x1600`, `0x1A00`) — `build/emu434/ae2a/probe3.log` |
| ¿F-- y la ceguera de la AE son el mismo fallo? | **No.** Con F-- intacto, mover solo el presupuesto mueve el par: el suelo lento no depende de la apertura. F-- es la otra mitad del mismo **pipeline que no arranca** (§5) |
| ¿Sirve el modelo 203? | **No todavía, y está medido**: el invitado reescribe `[AE+0x154]` en cada cuadro (watchpoint: `pc=0x439C54BC`, dentro del `memcpy` `0x439C5320`) y el modelo, que escribe una vez por pase de OPD, queda pisado (§4) |
| ¿Se puede medir Min.SS? | **No.** El par está en el extremo lento (`Tv` 64 s) y Min.SS es un **suelo** (`max(L, Tv)`): un «no cambia» no distingue «no se aplica» de «no hace falta» (§6) |

## 1. La cadena de medida, contra bytes

Todo contra `analysis/rea-independent/input/av-cam.bin` (3.21, SHA-256 `b60c845c…`). Volcados propios en
`build/emu434/ae2/re/` (`disasm_thumb.py` de S120, capstone 5.0.7).

### 1.1 El control de exposición `0x4383FE10` — quién lee qué

`build/emu434/ae2/re/callexp_4383feec.txt`:

```
4383feac: ldrb.w ip, [r4, #0x2be]      ; pestillo del camino "medido"
4383feb0: cmp.w  ip, #1
4383feb4: bne    4383ff1c              ; sin pestillo -> reserva
4383feb6: ldr    r2, [sp, #0x18]       ; param_2 = bloque de desarrollo
4383feba: ldr    r3, [r4, #0x14]
4383febe: add.w  fp, r4, #0x30c
4383fed2: mov.w  r2, #0x6b0            ; 1712 B
4383fed8: add.w  r0, r4, #0x2bc        ; destino dentro del objeto de la AE
4383fee2: add.w  r1, r3, #0x4b0
4383fee6: adds   r1, #0xc              ; origen = param_2 + 0x4BC
4383fee8: blx    439c5320              ; memcpy
...
4383ff1c: ldr    r2, [sp, #0x1c]
4383ff1e: ldrb.w r3, [r4, #0x2be]
4383ff22: cmp    r3, #1
4383ff24: ldrb.w r3, [r2, #0x89]
4383ff28: ite    eq
4383ff2a: ldrheq.w r7, [r4, #0x4cc]    ; camino medido
4383ff2e: ldrhne.w r7, [r8, #0x164]    ; reserva  (r8 = 0x43F79F94)
...
4383ff6e: ldrh.w r0, [r8, #0x15e]      ; Tv actual del estado de la AE
4383ff72: bl     4382fefc              ; Tv -> presupuesto
4383ff88: subs   r1, r7, r0
4383ff8c: uxth   r1, r1
4383ff8e: bl     437b061c              ; la decisión
4383ff92: ldrh.w r2, [sp, #0x4a]
4383ff96: ldrh.w r3, [sp, #0x48]
4383ffb6: strh.w r3, [r6, #0x74]       ; AE+0x74 = Tv elegido
4383ffba: strh.w r0, [r6, #0xec]       ; AE+0xEC = Sv elegido
```

Y en la entrada de la misma función (0x4383FE98 / 0x4383FEA2) el invitado **copia su propio estado al
campo medido**: `ldrh r2,[r8,#0x154]` → `strh r2,[r4,#0x4cc]`. Es decir, `[AE+0x154]` es la fuente y
`[r4+0x4CC]` la instantánea que usa el camino con pestillo.

### 1.2 La escala de Tv

`Tv = 0x1000 + 256·log2(1/t)`: lo fija el propio parche de Min.SS
(`scripts/gui/min_ss_patch.py` usa `0x16F8` para 1/125) y lo confirma `0x4382FEFC`, que resta
`0x1100`/`0x1180` (su tabla) sobre `cmp r0,#0x1000`. En esa escala `0xA00` = **64 s**, `0x1015` ≈ 1 s,
`0x1A00` = 1/1000. Coincide con el `30"` que muestra el OSD (el visor acota la presentación).

### 1.3 El consumidor de la rejilla no corre

`0x43855C84` (publish del bloque de desarrollo) **no se ejecutó ni una vez** en ~20 s de vista en vivo
más un disparo (`build/emu434/ae2a/probe2.log`: se armó el breakpoint y no hay ninguna línea `TRANSF`).
Y el bloque que la AE recibe como `param_2` tiene sus tres zonas de interés a cero:

```
EXP p2=95084a70 ...   p2_1ec=00000000 p2_4cc=00000000 p2_6cc=00000000
```

O sea: la rejilla que el modelo 202 sí llena (en el contexto del KickFOPD, `R(0x17D4) = 0x96580F28`,
`build/emu434/ae2a` con `medida on`) **no es el bloque que la AE lee**. Los dos contextos son distintos:
`0x96580F28` (destino del OPD) y `0x95084A70` (el que la AE copia). El eslabón que los une es el
`publish` `0x43855C84`, que en el emulador no corre porque la cadena de imagen/desarrollo no está
modelada (D-08).

## 2. Qué deja QEMU en los sitios de la AE (medido)

Sesión `build/emu434/ae2a` (escena clara 190/240/130, dial A, palanca 202 encendida, `lens=ekit`):

| Sitio | Valor | Evidencia |
|---|---|---|
| `R(0x17D4)` (destino del OPD) | `0x96580F28` | `xp /8xw 0xF30317C0` de la sesión (`ae2a`) |
| Rejilla en ese contexto | `count` 1024, `sum/count` = luma×16 | `build/emu434/ae2a/vm/qemu.log` (traza `cxd_opd_medida`) |
| `[AE+0x154]`, `[AE+0x164]`, `[AE+0x58]` | `0x0A00`, `0x0A00`, `0x0A00` | `ae2a/probe1.log` |
| `[AE+0x15E]` | `0x1000` | ídem |
| `[AE+0x4CC]` (instantánea) y pestillo `[AE+0x2BE]` | `0x0000` / `0x00` | ídem |
| salida de `0x437B061C` | `out[0]=0x0A00`, `out[1]=0`, `out[2]=6`, `out[3]=0x0FFA` | ídem |

## 3. La perturbación controlada: el campo es el presupuesto de luz

`build/emu434/ae2a/probe3.gdb` escribe `[AE+0x154] = [AE+0x164]` en la **entrada** de `0x4383FE10`
(una vez por disparo) y lee la salida en `0x4383FF92`:

| valor inyectado | `out[0]` | `out[2]` | lectura |
|---|---|---|---|
| `0x0A00` (de fábrica) | `0x0A00` | `6` | 64 s, ISO 6400 (extremo lento) |
| `0x0E00` | `0x0DFB` | `1` | 1,4 s, ISO 200 |
| `0x1200` | `0x1015` | `0` | tope ~1 s, ISO 100 |
| `0x1600` | `0x1015` | `0` | ídem (tope) |
| `0x1A00` | `0x1015` | `0` | ídem (tope) |

Conclusión: (a) el campo **es** la entrada de luz de la decisión, no un límite; (b) el programa de la
AE **sí responde**; (c) hay un **tope de ~1 s** en la propia decisión que hoy no sé de qué campo sale
(candidatos `[sl+0x38]/[sl+0x3a]`, §5) → **NO_VERIFICADO**.

## 4. El modelo 203 y por qué queda inerte

`scripts/emu_pruebas/parches/203-medida-ae-fuente.patch` (idéntico en
`auditoria-427-codex/scripts/emu/maquina/203-medida-ae-fuente.patch`), **apagado por omisión**:

- `-global cxd90014-opd.medida-ae=on` — deposita en `[AE+0x154]` y `[AE+0x164]` el Tv medido
  `0x1000 + 256·log2(k·L)`, con `L` = luma **linealizada** (sRGB) media de la misma escena que se le da
  al sensor por `lv-source`;
- `-global cxd90014-opd.medida-ae-k` — clave de calibración (por omisión 300);
- `-global cxd90014-opd.medida-ae-va` / `medida-ae-off` — VA del objeto (`0x43F79F94`) y el desfase
  VA→PA del mapeo lineal del invitado (`0x40000000`, medido con `gva2gpa`:
  VA `0x43F79F94` → PA `0x83F79F94`, VA `0x43F7A0E8` → PA `0x83F7A0E8`).

**Medido: no muerde.** Sesión `build/emu434/ae2c` con la palanca puesta y `k=300`: el modelo calculó
`0x174E` y lo escribió en los 3814 pases correctos (`vm/qemu.log`, `ruta=medida-ae`), y el disparo
volvió a dar `out0=0x0A00 out2=0x0006` (`ae2c/probe5.log`). La causa está medida: **el invitado
reescribe ese campo en cada cuadro**. Un watchpoint sobre `0x43F79F94+0x154` para en
`pc = 0x439C54BC`, dentro del `memcpy` `0x439C5320` (`ae2b/probe5.log`: `W pc=439c54bc`), es decir el
objeto de la AE es un **espejo** de otro bloque que el invitado copia encima.

Consecuencia de diseño: para que el modelo muerda hay que escribir en la **fuente** de esa copia (el
bloque que el invitado llama "de desarrollo/AE data"), no en el espejo. Localizarla es el pendiente
`AE-EMU-FUENTE` (`docs/PENDIENTES.md`) y la fila `D-43e` de `DIVERGENCIAS.md`.

## 5. F-- y la ceguera de la AE: el mismo pipeline, no la misma causa

Hecho 1 (medido en §3): mover **solo** el presupuesto mueve el par **con F-- intacto** → la falta de
apertura **no** es lo que fija el extremo lento.

Hecho 2 (ya documentado en `gh-emulador/a6000-qemu/docs/reference/RE_LIVEVIEW.md` §3, y coherente con lo
medido aquí): el `F--` viene de que av-cam **no pide nunca** las tramas periódicas tipo 1 (bloques 5/6)
al objetivo; esa petición la construye `436CFB70 → 43A4C60E → 436B5188` y solo se alcanza desde
`4380C5A8` (AE → diafragma), que corre solo por el trabajo de **control/aplicación** de la AE
`43853DA8`, despachado por `43A89734/824/8A6` **solo si `*(ctx+35) == 1`**. Ese trabajo no se ejecuta en
el emulador (0 visitas), así que `camInfo.fNumber.valid` nunca vale 1 y el OSD queda en `F--`.

O sea: los dos síntomas son del **mismo hueco** (el pipeline de AE/imagen no arranca entero en el
emulador) pero **no son la misma causa**: el par lento sale del presupuesto a cero, no de la apertura.
Queda **NO_VERIFICADO** qué campo fija el tope ~1 s de `out[0]`.

## 6. Min.SS: por qué sigue sin poder medirse

Con el par en el extremo lento (`0x0A00` = 64 s) y Min.SS como **suelo** (`max(L, Tv)`, con
`L(1/125) = 0x16F8`), un suelo no muerde: el «no cambia» de la sesión anterior era inevitable. Para
medir la serie hace falta que el par salga del extremo lento, es decir, que el modelo de la medida
llegue a la fuente (§4). La serie pedida (A + ISO AUTO, Min.SS Off / 1-125 / 1-1000, escena clara y
tenue, ISO 25600 y vuelta a AUTO) queda **NO_VERIFICADA** con la receta preparada
(`scripts/emu_pruebas/arranca_ae.sh` + byte `0x1070205`).

Margen de comparación, escrito (el mismo de la fila `AE-EMU-MEDIDA`): con un ARW real en A + ISO AUTO,

```
Ev100 = log2(F²/t) − log2(ISO/100) ;   |Ev100_emu − Ev100_ARW| ≤ 1/3 EV
```

Los 156 `.ARW` de `analysis/camera-dumps/**` son **Manual**: sirven de referencia de `Ev100`, no de
decisión de la AE. **NO_VERIFICADO** (no se llegó a la calibración porque el modelo no muerde).

## 7. Reproducción

```bash
# 1) motor con la palanca 203 (el árbol de emu-fidelidad ya la tiene aplicada y compilada)
sh ~/Documents/a6000/work/camara-integrado/scripts/emu_pruebas/prepara_maq.sh
# y los dos binarios de maq-pruebas apuntando al árbol con 202+203:
#   ~/.cache/a6000-emu/maq-pruebas/a6000-qemu/qemu/build/{qemu-system-arm,qemu-a6000-audit}
#   -> ~/.cache/a6000-emu/emu-fidelidad/a6000-qemu/qemu/build/qemu-system-arm
# 2) sesión con las dos palancas (medida de rejilla + salida de la medida) y dial A
sh scripts/emu_pruebas/arranca_ae.sh ae2c build/emu434/ae-med/escenas/clara.png 300
# 3) gdb a la salida de la decisión (build/emu434/ae2c/probe5.gdb) y disparos con la API
```

## 8. Validación

| Qué | Resultado |
|---|---|
| `pytest tests/emu/test_ae_medida_fuente.py -q` | 4 pasan (§9) |
| `pytest tests/emu/test_ae_medida.py -q` | 5 pasan |
| `ruff check scripts/emu_pruebas/arranca_ae.sh` (shellcheck aparte) y `ruff check tests/emu/test_ae_medida_fuente.py` | limpio |
| QEMU al terminar | **0 procesos** (medido: `ps` sin `qemu-*`); sesiones `ae2a/ae2b/ae2c` paradas |

## 9. Lo que queda NO_VERIFICADO (y qué lectura de la cámara lo cerraría)

| Dato | Por qué no se cierra aquí | Qué lo cierra |
|---|---|---|
| Dirección de la **fuente** que el invitado copia sobre `[AE+0x154]` | el watchpoint da el `memcpy` (`0x439C54BC`) pero no su llamante con destino dentro de `0x43F79F94`; una captura de 35 s no lo repitió | una **toma con la cámara real en A con el objetivo puesto** y volcado del objeto de AE (`0x43F7xxxx`) + de los bloques de desarrollo: el valor de `[+0x154]` en la cámara dice si es 0x0A00 o un Tv de escena |
| El **tope ~1 s** de `out[0]` | no se identificó el campo que lo fija | ídem: en la cámara `out[0]` llega a 1/4000 con luz; el valor de los límites (`[sl+0x38]/[sl+0x3a]`) en la cámara los nombra |
| Escala absoluta `luma → Tv medido` y la clave `k` | el modelo no llegó a mover el par | el ARW en A + ISO AUTO (§6) |
| Que la AE lea la **rejilla del OPD** | el `publish` `0x43855C84` no corre en el emulador | un volcado de la cámara con la rejilla y el objeto de AE a la vez |

Nada de esto se toca en la cámara física desde aquí: es lectura.
