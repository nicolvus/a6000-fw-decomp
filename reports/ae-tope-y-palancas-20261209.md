# El tope de la AE está en `[AE+0x3A]`: 0x1015 (1/1,06 s) — medido, y no es la escala `k` (09-12-2026, sesión E)

Rama `cfw/422-integrado` (`work/camara-integrado`), motor `~/.cache/a6000-emu/emu-fidelidad/a6000-qemu`
(parches 1xx–204 + **205** de esta sesión), enlazado como `~/.cache/a6000-emu/maq-pruebas`. NAND sellada de
la 4.34 (`build/emu434/usb/escalera.nand`, copiada por sesión), escena `build/emu434/ae-med/escenas/clara.png`,
dial **A** (`mode-dial=5`). Sin cámara física, sin flasheo, sin SWD. **QEMU apagado al terminar** (0 procesos).

Continúa `reports/ae-escena-ventana-20261209.md` §4.1. Contesta el experimento decisivo que pedía: **¿los 6 EV
son un desplazamiento constante de la escala `k` o un tope?** — es un **tope**, está en bytes y son **dos**
campos del objeto de la AE, no `[AE+0x1C]`.

## 0. Resumen medido

| Pregunta | Respuesta (evidencia) |
|---|---|
| ¿`out0` se mueve con la luz o está clavado? | **Se mueve, 1:1, hasta el tope**: presupuesto `0x0A00` → `out0=0x0A00`; presupuesto `0x0E00` → `out0=0x0DFB` (sesión C). 4 EV de entrada, 4 EV de salida (±5/256 EV) |
| ¿Dónde satura? | Presupuesto `0x1775` → `out0=0x1015`; presupuesto `0x1400` y `0x1500` → `out0=0x1095` en **los dos**. **Es un tope, no una escala** |
| ¿Es el tope `[AE+0x1C]`? | **No.** El 204 servía `+0x1C=0x1C00` y la salida no se movía. El campo que manda es **`[AE+0x3A]`** |
| ¿Qué vale `[AE+0x3A]` en el emulador? | **0x1015** (≈1/1,06 s) — leído en `*(0x43EAE26C)`+0x3A |
| ¿Y el otro límite? | `[AE+0x38]` = **0x0A00** (suelo) y el "Tv elegido" sale de **`[arg3+0x1C]` = 0x1095** (≈1/1,4 s) |
| ¿Es un problema de `k`? | **No**: `k` fija la *entrada* (Tv del presupuesto) y la entrada se propaga con pendiente 1. Calibrar `k` no quita el tope |
| ¿Se puede medir Min.SS ya? | **Todavía no con sentido**: con el tope en 0x1095 y el suelo de fábrica en 0x0A00, el `max(L, Tv)` de Min.SS con `L=1/125 (0x16F8)` *debería* dar 0x16F8 y dio **0x1095** (§4) — queda **NO_VERIFICADO**, con la causa acotada a dos candidatos |

## 1. RE de la decisión, hasta el último byte

Todo contra `analysis/rea-independent/input/av-cam.bin` 3.21 (`b60c845c…`, base `0x43541000`); desensamblado
propio con capstone (`build/emu434/ae2/re/decision_437b061c.txt`, `rea1_2.txt` de la sesión anterior) y
**verificado contra los registros en ejecución** con gdb (§2).

`0x437B061C(mode, presupuesto, arg3, arg4, out, s6, s7)`:

```
r6 = [arg3+0x1C]   (0 ⇒ 0x1000)        "Tv máximo permitido"
r7 = [arg3+0x1A]                        "Tv candidato / suelo"
r8 = 0x4383C7A8(s6,s7)                  ISO actual (Sv, 0x1000 = ISO100)
[sP+0x10] = 0x4383C7C4(s6,s7)           Tv actual
if ([AE+0x1C8] && mode==1 && presupuesto>0x0FFF) presupuesto = 0x1000    ← NO se dispara (0x1C8 = 0)
luz  = max(presupuesto − [arg4+0x112], 0) + [AE+0x4C]                    ← arg4+0x112 = Av (medido 5)
... tres tramos de la línea de programa que eligen (Tv=r6, Sv=r2) ...
if ([s7+0x30]) r6 = [s7+0x0A]           "Tv fijo"    ← en el emulador 0 ⇒ no entra
if ([s7+0x31]) r2 = [s7+0x0C]           "ISO fijo"   ← en el emulador 0 ⇒ no entra
r7 = max(r7, [AE+0x38])                 ← SUELO  (0x0A00 medido)
r7 = max(r7, min(r6, [AE+0x3A]))        ← TECHO  (0x1015 medido)  ← EL TOPE
r2 = r2 − (r7 − r6) − [AE+0x4C] − [AE+0x4E]
if ([AE+0x5A]) r2 = min(r2, [AE+0x5A])                 (0x1000 medido)
out[0] = r7 ; out[1] = 0 ; out[2] = 0x1000 − r8′ ; out[3] = r8′
```

Los bytes del tramo que importa (`0x437B0754`–`0x437B076E`): `baf83830` (`ldrh.w r3,[sl,#0x38]`) /
`bb42 28bf 1f46` (`max`) / `baf83a30` (`ldrh.w r3,[sl,#0x3a]`) / `9e42 38bf 3346` (`min`) /
`9f42 38bf 1f46` (`max`). `sl` es el objeto de la AE: **`*(0x43EAE26C)`**, que en la corrida `ae9` valía
`0x43F72502` (el mismo puntero que `scripts/emu_pruebas/ae_medida.py` usaba como `P_AE`).

**Lo que NO es `sl`:** la ventana del 204 sirve `[0x43F79F94+0x154]` y el campo **sí** es el que la decisión
lee (medido: `ENTRY r1` = el valor servido), pero `0x43F79F94` **no** es el objeto de la AE: sus campos
`+0x38/+0x3A` valen 0xA05/0xF00 y no son los que el código lee. Servir `+0x1C` de *ese* objeto (lo que hacía
el 204) no podía mover nada.

## 2. Qué se midió en la máquina completa

Palanca nueva **205**: `qom-set /machine ae-fijo N` sirve el presupuesto a mano y `qom-set /machine ae-escena
RUTA` cambia la escena del modelo, las dos en marcha (sin reiniciar). Sondeo de gdb en `0x437B061C` (entrada),
`0x437B06BE` (tras los dos getters: `r5`=luz, `r6`=Tv máx, `r7`=Tv candidato, `r8`=ISO),
`0x437B0792` (tope ya aplicado) y `0x437B07E2` (`strh r7,[r0]`, la salida).

| Corrida | Presupuesto servido | `p3 1a / 1c` | `r5` (luz) | `r7` antes del tope | `out0` | `out2` |
|---|---|---|---|---|---|---|
| `ae9` | `0x0A00` | `0A00 / 1095` | `0x09FB` | `0x0A00` | **`0x0A00`** | 6 |
| `ae7` | `0x1775` (escena, k=333) | `0A00 / 1095` | `0x1770` | — | **`0x1015`** | 0 |
| `ae10` (techo servido `0x1C00`) | `0x1400` | `0A00 / 1095` | `0x13FB` | `0x1095` | **`0x1095`** | 0 |
| `ae10` (techo servido `0x1C00`) | `0x1500` | `0A00 / 1095` | `0x14FB` | `0x1095` | **`0x1095`** | 0 |

Lecturas directas del objeto de la AE (sin gdb, por `{"cmd":"memoria"}` sobre `*(0x43EAE26C)`):

```
ae9 : sl=0x43F72502  38=0A00 3a=1015 4c=0000 4e=0001 50=0055 58=1A00 5a=1000 1c8=0 1c9=0 1ca=0
ae10: sl=0x43F72502  38=0A00 3a=1C00(servido) 4c=0000 4e=0001 5a=1000
      s7=0x950806A8  +30=00 +31=00 +69=00 +0A=0000 +0C=0000     (los "Tv/ISO fijo" NO entran)
      bytes de override 0x43F9B4B3 / 0x43F9B41D = 00 / 00      (el bloque `out0=(gA<<8)|gB` no entra)
```

- **El tope, con las dos configuraciones**: con `+0x3A` en fábrica (`0x1015`) la salida se queda en `0x1015`;
  sirviendo `0x1C00` el tope **cambia** (la palanca muerde) y aparece el siguiente límite, `[arg3+0x1C] = 0x1095`
  (el que el tramo de la línea de programa elige como Tv). Los dos están ≈1 s.
- **Pendiente**: entre `0x0A00` (→`0x0A00`) y `0x0E00` (→`0x0DFB`, sesión C) la entrada se copia con −5/256 EV
  de error; 4 EV de entrada dan 4 EV de salida. La escala `k=333` no está en duda.

## 3. Qué se arregló

| Cambio | Fichero | Por qué |
|---|---|---|
| **205**: `medida-ae-fijo` (QOM de clase, no `DEFINE_PROP_*`) y `medida-ae-techo`/`medida-ae-obj-va`; `ae-fijo` y `ae-escena` en `/machine` | `scripts/emu_pruebas/parches/205-medida-ae-palancas.patch` = `auditoria-427-codex/scripts/emu/maquina/205-…patch` (+ línea en `orden.txt`) | medir la curva entrada→salida **en una sola sesión**; con `-global` cada punto costaba un arranque |
| El tope se sirve por **poke** en cada pase del OPD, no por ventana | ídem | el invitado **sí** escribe `+0x3A` al arrancar: una ventana de solo lectura le taparía esa escritura y el valor del modelo no se podría distinguir del suyo |
| `scripts/emu_pruebas/ae_api.py` | nuevo | `c.py` lleva la ruta de **una** sesión escrita a mano; con dos corridas se pisan |
| `scripts/emu_pruebas/ae_barrido.py` | nuevo | el barrido con sus anclas de gdb y su JSON de evidencia |
| Prueba `tests/emu/test_ae_palancas_205.py` | 5 casos | fija las palancas apagadas, el tope en `+0x3A` y —importante— que **los breakpoints del sondeo caen en inicio de instrucción** (el de `0x437B07E0` caía dentro del `rsb.w` de `0x437B07DE`: nunca disparaba y la corrida se quedaba sin `OUT`) |

`pytest tests/emu -q` → **84 pasan, 3 saltados**; `ruff check` limpio en los tres ficheros tocados
(el resto de `scripts/emu_pruebas/` trae 29 avisos anteriores a esta sesión).

## 4. Lo que queda NO_VERIFICADO (y qué lectura lo cierra)

| Dato | Por qué no se cierra aquí | Qué lo cierra |
|---|---|---|
| `[AE+0x38]` = `0x0A00`, `[AE+0x3A]` = `0x1015` y `[arg3+0x1A/0x1C]` = `0x0A00/0x1095` **en la cámara** | son estado del invitado; el emulador los calcula con el objetivo y el dial que tiene. Sin la lectura real no se puede decir si el tope es del emulador o de la cámara | **una lectura en la cámara física** en A con objetivo puesto: `*(0x43EAE26C)` → `+0x38`, `+0x3A`; y el objeto que devuelve `0x4383FB6C` → `+0x1A`, `+0x1C`. Son 8 B; no hace falta escribir nada |
| La serie de Min.SS (A + ISO AUTO, Off / 1‑125 / 1‑1000, clara y tenue; ISO 25600; vuelta a AUTO) | con el tope en `0x1095` y `L=1/125 (0x16F8)` el `max(L, Tv)` de `0x437B0754` **debería** dar `0x16F8` y dio `0x1095` en la única decisión que corrió con `0x1070205=03` releído. Dos causas posibles: (a) el gancho del CFW no aplica L cuando el eje ISO quedaría por debajo del suelo `[sp+0x10]=0x801`; (b) el `Backup_read` de la fila devuelve 0 aunque `{"cmd":"ajuste"}` la deje escrita. **NO_VERIFICADO** | repetir la serie **antes** de que la captura se atasque (la sesión `ae10` dejó de disparar tras 4 tomas: `Procesando…`), con el registro del gancho activado y `L=1/1000` (que fuerza el eje ISO al techo y separa (a) de (b)) |
| El par (Tv, ISO) que **enseña** la pantalla | la barra inferior siguió enseñando `30"`/`6400` en todas las corridas, también con `out0=0x0A00` — no sale del campo que la decisión devuelve; el OCR no sirve como lectura del par | sonda en el campo que lee la vista en vivo (`0x437B0234`/`0x437B0238`) con la máquina en A |
| Que `k=333` sea la escala de la cámara | sigue viniendo de suponer que el ARW del ancla expuso un gris del 18 %: el original no lo declara | el RAW del ancla (nivel medio del sensor) |

**Dato de cámara que hace falta (no se puede sacar de aquí):** con la cámara física, en **A**, objetivo
puesto, ISO AUTO y luz: `*(0x43EAE26C)`, y en ese objeto los `u16` de `+0x38` y `+0x3A`; y `0x4383FB6C(r=…,1)`
→ `+0x1A`, `+0x1C`. Solo lectura, 8 B, sin escribir nada.

## 5. Evidencia

- `build/emu434/ae5/{sonda.log,sonda2.log,pantalla-e5-estado.png}` — primera sonda (los campos del objeto de
  la AE y el `r1` de la decisión); en `sonda.log` está el error de lectura de argumentos de pila que esta
  sesión corrigió (`[sp+0x40]` en vez de `[sp+0]` en la entrada).
- `build/emu434/ae7/barrido/{plan.json,sonda.log}` — presupuesto `0x1775` → `OUT r7=1015`.
- `build/emu434/ae9/barrido/{plan.json,sonda.log}` — presupuesto `0x0A00` → `OUT r7=a00 r8=ffa r3=6`.
- `build/emu434/ae10/{barrido/plan.json,barrido/sonda.log,minss/sonda.log,vm/qemu.log}` — techo servido:
  `0x1400` y `0x1500` → `0x1095`; traza `cxd_opd_medida … ruta=ae-techo … cuenta=7168` (0x1C00 servido en
  `0x83F7253C`).
- `build/emu434/ae10/vm/qemu.log` — traza `ae-fijo` (una línea por valor servido a mano).
- `build/emu434/ae2/re/{decision_437b061c.txt,rea1_2.txt}` — desensamblado y descompilado de la decisión.
