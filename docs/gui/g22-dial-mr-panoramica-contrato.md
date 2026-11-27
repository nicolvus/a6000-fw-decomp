# G22-DIAL-MRPAN — MR y panorámica: códigos reales y por qué hoy dan la misma pantalla

**Estado: CONTRATO ESTÁTICO (26-11-2026).** Sin QEMU, sin firmware ejecutado, sin cámara. Lo que sigue sale de los
bytes de `viewUnified2.so` 3.21 (md5 `1adc83954cfad8b17ff2e7199090f923`, el mismo del arnés y de G22-DIAL-POS) y de
la medida ya publicada en [g22-dial-fn-rueda.md](g22-dial-fn-rueda.md) §3.1. **No hay corrección Python**: el defecto
demostrable no está en el anfitrión (ver §4). Contrato ejecutable: `scripts/gui/harness/dial_contract.py`;
comprobación: `tests/test_g22_dial_contract.py` (5 casos, sin QEMU, con el binario del firmware como única dependencia).

## 1. Códigos y condiciones reales

`WrapperSettingUtil::getExposureMode(ViewBaseProduct*)` — `viewUnified2+0x18e454` (direcciones = VA = desplazamiento):

| posición del dial | condiciones (bytes) | icono que devuelve |
|---|---|---|
| `0x1` MR | `+0x18e474: cmp r4,#1` → `+0x18e47e: bl 0x18e324` (hija **0x01070a5e**, literal en `+0x18e340`); `cmp r3,#0` → fallo; `+0x18e48c: cmp r3,#7` → `+0x18e7d6 movs r4,#0`; `+0x18e492: subs.w r4,r3,#8` + `movne r4,#1` | **0** si la hija da 7 u 8; **1** en cualquier otro caso; consulta fallida → **1** (el epílogo devuelve r4 = la posición) |
| `0x10` panorámica | `+0x18e566: cmp r4,#0x10` → `+0x18e570: bl 0x18e364` (hija **0x0107099a**, literal en `+0x18e380`); `+0x18e584: cmp r3,#0x30` → `movs r4,#0x12`; `+0x18e58a: cmp r3,#0x31` → `movs r4,#0x14` / `movne r4,#0x10`; `0x2b` salta al epílogo | **0x12** panorámica 2D (hija `0x30`), **0x14** 3D (hija `0x31`), **0x10** por defecto, con `0x2b` y con la consulta fallida |

Es decir: **no son el mismo código**. Comparten despachador, pero tienen rama, consulta hija y juego de iconos
disjuntos (`{0,1}` frente a `{0x10,0x12,0x14}`), y las tres condiciones de cada uno están en los bytes citados.

La posición no se transforma antes de llegar aquí: `getRecViewFromDial` (`+0x19f004`) devuelve el estado del dial tal
cual (medido, G22-DIAL-POS) y `CmnViewModelWrpCameraExposureMode::getExposureModeActVal` (`+0x1c0eb4`) lo lee de
`@M00B` clave `0x12c`; ese número es también el argumento de apertura de la vista (§9 de `g22-osd-refresco.md`).

## 2. La vista de disparo no es única (bytes)

`.rodata` de `viewUnified2.so` (VA del nombre, comprobado byte a byte en el test):

| VA | nombre | nota |
|---|---|---|
| `0x39738a` | `view/STLREC` | la única que abre el arnés |
| `0x39783a` | `view/STL_REC_AUTO` | por modo de escena |
| `0x397864` | `view/STL_REC_CLASSIC` | idem |
| `0x397894` | `view/STL_REC_SCN` | idem (medida: rótulo «SCN», G22-DIAL-POS) |
| `0x397c83` | `view/STL_REC_PNTL` | idem |
| `0x397610` | `view/PANORAMA_STL` | **vista propia de panorámica** |
| `0x3a1bbf` / `0x3a1c2e` | `view/PANORAMA_MODE` / `view/PANORAMAPB` | idem (`WrapperPanoramaMode`, `viewPanorama*.so`) |

Quien elige la vista es el interruptor de la vista raíz: `ViewRootPowerSw` tiene los rótulos
`[ViewRootPowerSw]PANORAMA Open` (`0x396706`) y `[ViewRootPowerSw]STL_REC_PANORAMA 3D_SWING_PANO Open` (`0x396725`).
El shim no pasa por ahí: abre por nombre (`SHIMENV OPENVIEW=view/ROOT,view/STLREC` en `live.py`).

**Widgets propios** (no el indicador de exposición): `ACT_IconPanorama` (`WIDGET_CLASS_ID_ACT_ICONPANORAMA`,
`.rodata 0x3b1550`; `WidgetUpdateSync` `+0x2b40c0` → `0x2b3f14` con info de modelo **0xd21**), `ACT_IconPanoramaSize`,
`ACT_Icon3DPanorama` y los `PAS_Panorama*Guide` (flechas de barrido). Para MR, el dato vive en otra parte:
`WrapperSettingUtil::isMR` (`+0x18e2f2`), `getMRNumber` (`+0x18e9d0`), `ViewBaseForMR::getModelInfo` (`+0x1c6195`) y,
en `cmnviewMRUtil.so`, `CmnMRUtil::isMR` (`0x5d4`), `isPanoramaMode` (`0xa68c`), `getModeDialPosition` (`0x5c0`).

**Observación parcial** (sin consumidor identificado, NO_VERIFICADO qué decide): hay una **segunda** tabla modo → id de
OSD en `+0x17038e..+0x170402`, que escribe `[this+0x11c]`: `ldrb r0,[r7,#0xf]; cmp r0,#1` y `ldrb r3,[r7,#0xe]`;
`0x30` → `subs r3,#0x21` = **0x0f**, `0x31` → **0x10**. Sus vecinas usan `0x15`, `0x16`, `0x12`, `0x0f`, `0x0d`,
`0x11`, `3`, `9`; no se ha decodificado a qué entrada corresponde cada una.

## 3. Por qué hoy las dos posiciones dan la MISMA pantalla

1. **No es que el firmware las confunda.** Los iconos son distintos (§1) y cada posición tiene sus condiciones.
2. **El arnés las mete en la misma vista.** Cualquier posición se abre como `view/STLREC` con su número
   (`OPENVIEW` fijo en `live.py`; comprobado en el test: ningún nombre de vista por modo aparece en el anfitrión).
   Esa vista no pinta indicador con los iconos `1` ni `0x10` en el invitado → misma imagen (`cb0bd7f2…`, 12 061 B,
   0 px de diferencia), medida en G22-DIAL-POS.
3. **Los nombres de panorámica no identifican una posición física.** La inferencia anterior que asociaba `0x10`
   con `view/PANORAMA_STL` queda retirada: el callback ejecutado en §8 elige esa vista para el valor devuelto
   por `getRecViewFromDial` 8/9, y `STLREC` para 16. Falta medir el productor en el invitado real.
4. **MR sí se queda en la vista normal**, pero su indicador depende de datos de MR (hija `0x01070a5e`, `getMRNumber`,
   `ViewBaseForMR`) que el anfitrión no alimenta; sin esa hija la función devuelve `1` y la vista no pinta nada
   (**NO_VERIFICADO** que en la cámara ese icono salga de aquí).

## 4. Primera tanda: contrato sin cambio funcional

Estado histórico de la primera tanda; la ampliación funcional controlada está en §8.

- **No hay cambio en `live.py`, `estado_camara.py`, `captura.py`, el shim ni el frontend**: el único defecto
  demostrable es que el anfitrión fija `view/STLREC`, y corregirlo es elegir vista por modo **dentro del invitado**
  (shim/`ViewRootPowerSw`), no lógica Python. Tocar `POSICIONES_MODO` sin medida sería inventar.
- **Se añade** `dial_contract.py` (tablas y réplica de las dos ramas) y `tests/test_g22_dial_contract.py`: 5 casos que
  verifican los bytes del despachador y de los iconos, los literales de las hijas, las vistas en `.rodata`, que el
  arnés no elige vista por modo, y que MR (1) y panorámica (0x10) **siguen fuera** de `POSICIONES_MODO`.

## 5. Siguiente acción concreta (medida, no estática)

QEMU, perfil nuevo, un arranque: `O view/PANORAMA_STL` con argumento `0x10` (control `O view/STL_REC_SCN` con `0xb`) y
captura. Si la pantalla de panorámica aparece, queda confirmado que la identidad actual es **de vista** y el cierre es
hacer que el invitado elija vista (shim), no Python. Para MR: alimentar la hija `0x01070a5e` con 7/8 y comprobar el
cambio de icono (`0` frente a `1`). Sin esa medida no se añaden las dos posiciones a `POSICIONES_MODO`.

## 6. Límites

- **Sin DB de conocimiento en este worktree** (`.knowledge-cache/knowledge.sqlite` no existe): búsqueda guiada por
  `rg` sobre rutas concretas (`docs/gui/g22-*.md`, `docs/PENDIENTES.md`, `docs/gui/g75-arnes-e2e-objetivos.md`).
- No se ejecutó QEMU ni firmware: todo lo de §2–§3 sobre qué vista abre la cámara es lectura de `.rodata`/símbolos.
- No se afirma equivalencia física con la cámara en MR ni en panorámica, ni que las dos posiciones sean «iguales»:
  la igualdad es **de captura en el arnés**, no del firmware.

## 7. PARA PENDIENTES.md

```
| G22-DIAL-MRPAN | CONTRATO (26-11-2026) | **MR (1) y panorámica (0x10) sí se distinguen en el firmware**: `WrapperSettingUtil::getExposureMode` (`viewUnified2+0x18e454`) usa iconos disjuntos (`0/1` con hija `0x01070a5e`: 7/8 → 0, resto → 1, fallo → 1; frente a `0x10`/`0x12` 2D/`0x14` 3D con hija `0x0107099a`: `0x30`/`0x31`, `0x2b` y fallo → `0x10`). La igualdad medida es **de vista**: el arnés abre siempre `view/STLREC` (`OPENVIEW`), y la vista no pinta los iconos `1`/`0x10`; el firmware tiene vistas por modo en `.rodata` (`view/STLREC` `0x39738a`, `view/STL_REC_AUTO` `0x39783a`, `view/STL_REC_CLASSIC` `0x397864`, `view/STL_REC_SCN` `0x397894`, `view/STL_REC_PNTL` `0x397c83`, `view/PANORAMA_STL` `0x397610`, `view/PANORAMA_MODE` `0x3a1bbf`, `view/PANORAMAPB` `0x3a1c2e`) y `ViewRootPowerSw` con los rótulos `PANORAMA Open` (`0x396706`) / `STL_REC_PANORAMA 3D_SWING_PANO Open` (`0x396725`). Indicadores propios: `ACT_IconPanorama` (`+0x2b40c0`, info `0xd21`); MR por `isMR`/`getMRNumber`/`ViewBaseForMR`. Sin cambio Python: el arreglo es elegir vista en el invitado. Añadidos `scripts/gui/harness/dial_contract.py` y `tests/test_g22_dial_contract.py` (5 casos, sin QEMU). | Cerrar cuando se mida en QEMU `O view/PANORAMA_STL` con `0x10` (control `O view/STL_REC_SCN` con `0xb`) y la hija `0x01070a5e` con 7/8 en MR; sólo entonces se añaden 1 y 0x10 a `POSICIONES_MODO` (el test lo exige). | [informe](gui/g22-dial-mr-panoramica-contrato.md) · `dial_contract.py` · `tests/test_g22_dial_contract.py` |
```


## 8. Selector nativo conectado, pendiente de medida conjunta (26-11-2026)

**VERIFICADO por ejecución aislada de bytes ARM del firmware 3.21, sin QEMU.** El callback
`viewUnified2+0x1732ec` recibe un contexto y un par de salida `{const char *vista, int argumento}`.
Llama a `CmnViewBigModelUtil::getInstance` por PLT `0xe6acc` y a `getRecViewFromDial` por
`0xe5a6c`; su tabla `tbh` en `0x17334c` decide con **el valor devuelto por ese productor**.
Este valor no se presenta como posición física identificada por la prueba.

| Valor del productor | Datos Backup relevantes | Pareja de salida real |
|---|---|---|
| 1 | cualquiera de los datos usados por el callback | `view/STLREC`, 1 |
| 3 | — | `view/STLREC`, 3 |
| 4 / 5 | — | `view/STLREC`, 5 / 4 |
| 8 | `0x107010b` = 0 / 1 | `view/PANORAMA_STL`, `0x15` / `0x16` |
| 9 | — | `view/PANORAMA_STL`, `0x16` |
| 16 | `0x107096b` distinto de 1 | `view/STLREC`, `0x0f` |
| 16 | `0x107096b` = 1 y `0x107099a` = `0x2b` / `0x30` / `0x31` | `view/STLREC`, `0x0b` / `0x0f` / `0x10` |

El método también escribe Backup (`0x1070a5e`, `0x10703ac` según rama, y `0x10708bf`);
se conserva ese efecto nativo sobre el Backup emulado. No se escriben firmware ni cámara.
Su único uso del puntero de vista del contexto es cargar `[this+4]` en `0x173338` y pasarlo
al método `0x1c1018`, cuyo cuerpo es `push {r7,lr}; mov r7,sp; pop {r7,pc}`: no usa el dueño.
La prueba ejecuta el callback con contexto mínimo de dos palabras y stub de sus imports,
no una réplica de la tabla; no se construye una vista ni se parchean instrucciones del firmware.

**Cambio funcional del shim:** `OPENVIEWNATIVE=1` hace que `openhot` use ese callback al
recibir `O view/STLREC` sin argumento. Pasa a `openView` el nombre y el argumento que produjo
el firmware. MR/panorámica no tienen una tabla nueva en Python/C. El ABI 3.21 se comprueba
con bytes del prólogo, carga del dueño/llamada y no-op antes de invocarlo; si no coinciden,
se registra el motivo y se conserva la ruta anterior. Un argumento explícito o una vista
diferente no se altera. `OPENVIEWNATIVE=0` o ausente conserva el comportamiento por defecto.

La regresión del adaptador fallaba antes (**2 failed, 14 passed**) porque `openhot` imponía
`STLREC` incluso cuando el selector daba `PANORAMA_STL`; ahora pasa la pareja nativa y la
ruta de fallo conserva el modo anterior. `tests/test_g22_dial_native.py` incluye además
once ejecuciones del callback real, con los imports aislados, y no necesita VM QEMU.

**NO VERIFICADO:** el resultado visual real, la correspondencia física de cada posición y
que los modos Auto/P/A/S/M actuales mantengan su imagen al activar este camino. Por eso
no se añaden 1/16 a `POSICIONES_MODO` ni se activa el control por defecto. Esto retira la
inferencia inicial de que basta abrir `PANORAMA_STL` con argumento 16; también impide usar
la lectura aislada de un icono para afirmar el mapeo del dial físico.

### Medida de cierre conjunta

1. Compilar este shim en un runtime propio y arrancar un único perfil con el control
   desactivado; registrar cada `K 7025 <valor> 27`, respuesta del productor si se traza y
   pantalla para Auto/P/A/S/M, MR, las posiciones inyectadas 8/9/16 y SCN.
2. Repetir con `SHIMEXTRA='OPENVIEWNATIVE=1'`, **mismo Backup inicial**. Debe aparecer
   `OPENVIEWNATIVE selector ViewRootPowerSw -> <vista> <argumento>` seguido por `OPENHOT`
   con esa misma pareja y la traza de la vista realmente instanciada.
3. Comparar imágenes y estado del modelo, incluidas las escrituras de Backup. La identidad
   de los cinco modos actuales se valida antes de cambiar valores visibles o activar el
   selector por defecto. Para MR se mide además el efecto sobre `0x1070a5e` y su indicador.
4. Cerrar solo esa VM con `POST /salir`. Coordinar el turno: máximo dos QEMU totales y no
   ocupar el runtime `/home/nicolas/hv/harness` de los agentes previos.

La fila G22-DIAL-MRPAN permanece **PARCIAL** hasta esta medida; el contrato y la compilación
no prueban equivalencia con la cámara.

## Medida QEMU A/B del selector (26-11-2026)

Perfil propio, tecla `K 7025 <pos> 27`, conmutando el control en caliente (`E OPENVIEWNATIVE=<0|1>`)
en la **misma VM** y con el mismo estado inicial: 20 PNG y 10/10 trazas
`OPENVIEWNATIVE selector ViewRootPowerSw -> <vista> <arg>`, sin fallos de ABI.

| pos | `getRecViewFromDial` | OFF `openView` | ON pareja nativa | px distintos |
|---|---|---|---|---|
| 1 (MR) | 1 | STLREC 0x1 | STLREC 0x1 | 0 |
| 2, 3, 6 | = pos | STLREC 0xN | STLREC 0xN | 0 |
| 4 (A) | 4 | STLREC 0x4 | STLREC **0x5** | 0 |
| 5 (S) | 5 | STLREC 0x5 | STLREC **0x4** | 0 |
| 8 | 8 | STLREC 0x8 | **PANORAMA_STL 0x15** | 49 321 |
| 9 | 9 | STLREC 0x9 | **PANORAMA_STL 0x16** | 47 187 |
| 11 (SCN) | 11 | STLREC 0xb | STLREC **0x9** | 0 |
| 16 (pan.) | 16 | STLREC 0x10 | STLREC **0xf** | 0 |

**Decisión: el control sigue apagado por defecto.** Las posiciones 4 y 5 se **permutan** respecto de lo
que el arnés etiqueta como A y S; 11 y 16 cambian de argumento; 8 y 9 sí instancian `PANORAMA_STL`
(0x15 y 0x16 difieren en 3 774 px, no son la misma pantalla) pero `POSICIONES_MODO` llama «Película» a la
8 y el firmware la manda a panorámica: ambas no pueden ser ciertas y decidirlo exige cámara o una pantalla
que componga la OSD. Los cambios solo de argumento dan 0 px porque el invitado no compone la OSD en esa
pantalla (α 0,0023); sin icono de modo visible no hay comparación posible.

Queda demostrado que la ruta nativa funciona de punta a punta y que el control se conmuta sin reiniciar.
**No** se cambian `POSICIONES_MODO` ni las posiciones del dial con esta medida. G22-DIAL-MRPAN sigue
PARCIAL.
