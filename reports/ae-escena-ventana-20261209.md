# La AE ya recibe la escena: la ventana del presupuesto de luz (09-12-2026, sesión D)

Rama `cfw/422-integrado` (`work/camara-integrado`), motor `~/.cache/a6000-emu/emu-fidelidad/a6000-qemu`
(parches 1xx–203 + **204** de esta sesión), enlazado como `~/.cache/a6000-emu/maq-pruebas`. NAND sellada
de la 4.34 (`build/emu434/usb/escalera.nand`, copiada por sesión), escenas `build/emu434/ae-med/escenas/`,
dial **A** (`mode-dial=5`). Sin cámara física, sin flasheo, sin SWD. **QEMU apagado al terminar** (0 procesos).

Continúa `reports/ae-medida-escena-emulador-20261209-c.md`. Contesta su §4: el poke del 203 quedaba
pisado, y la salida de la medida **se puede servir sin que el invitado la pise**. Lo medido, lo
arreglado, y lo que sigue abierto — el criterio de cierre **no** se cumple todavía, y esta vez el
motivo está localizado y acotado.

## 0. Resumen medido

| Pregunta | Respuesta |
|---|---|
| ¿Por qué era inerte el modelo 203? | Escribía con `address_space_write` sobre PA `VA+0x40000000` en cada pase del OPD; el invitado reescribe esos 2 B. **No** era la traducción: la DDR está en `0x80000000` (`hw/arm/sony_a6000.c:70`) y el mapeo del invitado da PA = VA + `0x40000000` (medido con `gva2gpa` en caliente) |
| ¿Cómo se sirve ahora el valor? | **Ventana de memoria** (`memory_region_add_subregion_overlap`, prioridad 1) de 2 B por campo: cualquier lectura de `[AE+0x154]` / `[AE+0x164]` devuelve la medida; las escrituras del invitado se descartan y se cuentan |
| ¿Llega la escena a la AE? | **Sí**: con la escena clara y `k=300` el modelo calcula y sirve **`0x174E`** (Tv 1/157), y la decisión lo recibe: `DEC r1=174e` (ver §2). Antes: `[AE+0x154] = [AE+0x164] = 0x0A00` y `r1 = 0x0A00` |
| ¿Responde el par (Tv, ISO)? | **Sí, pero se satura**: `out0` pasa de `0x0A00` (64 s) a **`0x1015`** (≈1,06 s) y `out2` de `6` a **`0`**. Deja el extremo lento, pero **no** llega a la exposición de la escena |
| ¿Es el tope de ~1 s el campo `+0x1C`? | **No** (resultado negativo medido): con `+0x1C = 0x1C00` (el tope rápido del modelo, `medida-ae-tv-max`) la salida sigue en `0x1015`. El tope ~1 s **sigue sin explicar** |
| ¿Se puede ya medir Min.SS? | **Todavía no con sentido**: Min.SS es un suelo sobre Tv (`max(L, Tv)` en `0x437B0754`); con Tv saturado en ≈1 s y `1/125 = 0x16F8`, el suelo no muerde. La serie queda **NO_VERIFICADA** |

## 1. La cadena de medida: quién produce lo que lee la AE

Todo contra `analysis/rea-independent/input/av-cam.bin` 3.21 (`b60c845c…`), base `0x43541000`.
Volcados: `build/emu434/ae3/re/`.

### 1.1 El objeto de la AE y su único punto de escritura externo

- Refs estáticas a `0x43F79F94` (REA `xrefs` sobre la sesión caliente `av-cam.sock`): **13**, todas
  dentro del módulo de la AE — `0x437b03f2, 0x437b2344, 0x437b26c2, 0x437b26c4, 0x437b454e,
  0x437b45b6, 0x437b48a8, 0x437b48fe, 0x437b4928, 0x437b4948, 0x437b495e, 0x437b498c, 0x4383fbda`
  (`analysis/rea-independent/out/exp2-session-log.jsonl`). El objeto **no** lo escribe nadie de fuera
  del módulo: lo que llega de la medida entra por los campos que el propio módulo lee.
- Las tres lecturas que importan, con sus bytes:
  - `0x437b2348  ldrh.w r0,[r3,#0x15e]` — Tv actual;
  - `0x437b45e2  ldrh.w r0,[fp,#0x15e]` + `0x437b45e6  bl 0x4382fefc` — Tv → presupuesto;
  - `0x4383fe98/0x4383fea2  ldrh.w r2,[r8,#0x154]` — la instantánea que el control de exposición copia
    a `[ctx+0x4cc]`.
- `0x437b45d4..0x437b45e0` (`ldrb.w r3,[sl,#0x2be]; cmp #1; ldrheq [sl,#0x4cc]`) y
  `0x4383ff1c..0x4383ff2e` (`ldrheq [r4,#0x4cc]` / `ldrhne [r8,#0x164]`) son **el mismo** selector:
  con el pestillo `+0x2be == 1` la AE usa la medida; si no, la reserva `+0x164`. En el emulador el
  pestillo está a 0 ⇒ **la AE lee la reserva `+0x164`**, y por eso la ventana cubre los dos campos.

### 1.2 El límite rápido de Tv

`0x437b0634  ldrh r6,[r2,#0x1c]` y `0x437b0640  cmp r6,#0; it eq; moveq r6,#0x1000`: **si `+0x1C` vale 0,
el límite rápido de la decisión es 1 s**. En el emulador vale 0. Se sirvió `0x1C00` (1/4000) y **la
salida no cambió** (§2.2): el tope de ≈1 s entra por otro sitio, **NO_VERIFICADO**.

### 1.3 Escala de Tv

`Tv = 0x1000 + 256·log2(1/t)` — la del parche de Min.SS (`0x16F8` = 1/125) y coherente con
`0x4382FEFC`. Con esa escala: `0x0A00` = 64 s, `0x1015` ≈ 1,06 s, `0x174E` = 1/157.

### 1.4 Calibración con un ARW real (la clave `k`)

Anclas leídas con `exiv2` en `analysis/camera-dumps/20261027-224101-T044-raw-iso100/`:

| ARW | Tv | F | ISO | Ev100 = log2(F²/t) − log2(ISO/100) |
|---|---|---|---|---|
| `1_60_r0.ARW` | 1/60 | 3.5 | 100 | **9,52** |
| `1_30_r0.ARW` | 1/30 | 3.5 | 100 | **8,52** |

De ahí la clave: un gris medio (18 % de luz lineal, sRGB ≈ 0,46) tiene que caer en `Tv(1/60) = 0x15E8`
⇒ `k = 2^((0x15E8−0x1000)/256)/0.18 =` **333** (el 203 traía 300; la diferencia son 0,15 EV).
`tests/emu/test_ae_medida_ventana.py` fija esa cuenta y comprueba 1 EV de luz → `0x100` de Tv.
**Margen escrito del criterio de cierre: |Ev100_emu − Ev100_ARW| ≤ 1/3 EV.**

## 2. Qué se midió en la máquina completa

### 2.1 Con la ventana puesta (escena clara, `k=300`) — sesión `build/emu434/ae4a`

Traza del modelo, 1645 pases (`build/emu434/ae4a/vm/qemu.log`):
`cxd_opd_medida … ruta=medida-ae … cuenta=5966` = **0x174E**, y **una** escritura del invitado
descartada (`ae-ventana-descarta`), que es la prueba de que el invitado sí toca esos 2 B.

gdb en la salida de la decisión (`build/emu434/ae4a/EVIDENCIA-out2-clara.log`):

```
DEC r1=174e
OUT out0=1015 out2=0000 | 154=174e 164=174e 2be=00 15e=1000
```

Antes de esta sesión (informe C §2): `out0=0x0A00`, `out2=6`, `154=164=0x0A00`. **El par se movió.**

### 2.2 El tope de ≈1 s no es `+0x1C` — sesión `build/emu434/ae4b`

Con `-global cxd90014-opd.medida-ae-tv-max=0x1C00` (`out3.log`):

```
DEC r1=174e r0=1
OUT out0=1015 out2=0000 | 154=174e 164=174e 1c=1c00 2be=00 15e=1000
```

El campo se sirve (se lee `1c=1c00`) y la salida no cambia ⇒ el tope entra por otro campo.
**NO_VERIFICADO** (candidatos: `[sl+0x38]`/`[sl+0x3a]`, que es el suelo de Tv de fábrica de
`0x437B0754`, y `[AE+0x1a]`, leído en `0x437b0636`; los dos a 0 en el emulador).

### 2.3 La toma sigue sin cerrar

Cuatro disparos en `ae4a` con la ventana puesta: **4 JPEG** en la SD (`DCIM/10040101/DSC03046..03049.JPG`)
y el EXIF dice `ExposureTime 30.0`, `ISO 65535`, `FNumber 0.0`: el EXIF **no** refleja el par de la
decisión (el `F--` de la 4.34, fila `AE-EMU-MEDIDA`). No sirve como lectura del par; la lectura buena es
la sonda de gdb de §2.1. `Ev100` del par emulado `(t≈1,06 s, ISO 100)` = **3,53** contra **9,52** del
ancla ⇒ **no cumple** el criterio (±1/3 EV).

## 3. Qué se arregló

| Cambio | Fichero | Por qué |
|---|---|---|
| **204**: la salida de la medida pasa de poke a **ventana** de memoria sobre `[AE+0x154]`, `[AE+0x164]` y `[AE+0x1C]` | `scripts/emu_pruebas/parches/204-medida-ae-ventana.patch` = `auditoria-427-codex/scripts/emu/maquina/204-…patch` (+ línea en `orden.txt`) | el invitado reescribía el campo y el modelo no mordía |
| Palanca nueva `cxd90014-opd.medida-ae-tv-max` (def. `0x1C00`; 0 = no tocar) | ídem | separa el tope rápido del presupuesto; queda **NO_VERIFICADO** contra la cámara |
| `arranca_ae.sh`: `setsid` + variables pegadas a la orden | `scripts/emu_pruebas/arranca_ae.sh` | sin `setsid` QEMU moría con SIGHUP; y un comentario dentro de una continuación con `\` **cortaba la cadena**: el motor arrancó en **P** y sin `-global` (`build/emu434/ae4a/vm/qemu.log:3` de la primera corrida) |
| `despierta.py` | `scripts/emu_pruebas/despierta.py` | el invitado se apaga solo a ~1 min sin teclas y la sonda se queda sin la única llamada que importa |

Prueba: `tests/emu/test_ae_medida_ventana.py` (7 casos). Falla sin el 204 (busca la ventana, la
ausencia del poke en las líneas añadidas, la línea en `orden.txt`, la calibración de `k` contra el
ARW y el arreglo de `arranca_ae.sh`). `pytest tests/emu -q` → **79 pasan, 3 saltados**;
`ruff check` limpio en los ficheros tocados.

## 4. Lo que queda NO_VERIFICADO (y qué lo cierra)

| Dato | Por qué no se cierra aquí | Qué lo cierra |
|---|---|---|
| El **tope ≈1 s** de `out0` | con `+0x1C = 0x1C00` la salida no cambia; candidatos `[sl+0x38]`/`[sl+0x3a]` y `[AE+0x1a]`, los dos a 0 | una lectura del objeto de la AE (`0x43F7xxxx`) **en la cámara en A con luz**, con esos cinco campos |
| La **escala absoluta** `luma → Tv` | `k=333` sale de suponer que el ARW del ancla expuso un gris del 18 %; el original no lo declara | el RAW del ancla (nivel medio del sensor) o una toma en A+ISO AUTO con la escena medida |
| Que la AE lea la **medida** y no la reserva | el pestillo `[AE+0x2BE]` está a 0 en el emulador; la ventana cubre los dos caminos para no depender de eso | ídem: el valor de `+0x2be` y `+0x4cc` en la cámara |
| Que `[AE+0x1C]` sea el **tope rápido** (1/4000) | el valor no cambia la salida | ídem |
| La serie de **Min.SS** (A + ISO AUTO, Off / 1-125 / 1-1000, clara y tenue; ISO 25600; vuelta a AUTO) | con `Tv` saturado en ≈1 s el suelo de Min.SS no puede morder | que el par salga del tope (§4.1) |

### 4.1 Próximo paso exacto

1. `sh scripts/emu_pruebas/prepara_maq.sh` (el árbol de emu-fidelidad ya tiene 204 compilado; si se
   reconstruye, `montar.sh` lo aplica por `orden.txt`).
2. `A6000_COMPLETO=~/.cache/a6000-emu/maq-pruebas sh scripts/emu_pruebas/arranca_ae.sh ae5 <escena> 333`
   y `despierta.py ae5` en segundo plano.
3. Poner una **cuarta** ventana en `[AE+0x1A]` (mismo mecanismo, `medida-ae-tv-slow`) y repetir la
   sonda `0x4383ff92`: si `out0` sale de `0x1015`, el tope está ahí; si no, en `[sl+0x38]`/`[sl+0x3a]`,
   que se sirven igual y son el suelo de fábrica que toca `0x437B0754`.
4. Con `out0 ≈ 0x15E8` (1/60) en la escena clara, correr la serie de Min.SS y comparar
   `Ev100 = log2(F²/t) − log2(ISO/100)` con las anclas 9,52 / 8,52 al margen de 1/3 EV.

## 5. Evidencia

- `build/emu434/ae3/re/` — desensamblados propios (`decision_rest.txt`, `w154_437b0d98.txt`).
- `build/emu434/ae4a/vm/qemu.log`, `ae4a/out2.log` = `EVIDENCIA-out2-clara.log`, `ae4a/out.gdb`.
- `build/emu434/ae4b/out3.log`, `ae4b/vm/qemu.log`.
- `build/emu434/ae3a/` — la corrida que descubrió que `spc` no llega con un diálogo modal delante y
  que el invitado se apaga solo (`sub-micro off decision: stay off (poff=auto)`).
- `analysis/rea-independent/out/exp2-session-log.jsonl` — la consulta `xrefs 0x43F79F94`.
