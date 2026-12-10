# Matriz de fidelidad emulador ↔ cámara y CFW 4.35 (12-12-2026)

Una fila por comportamiento. Columnas: **dato real** (fuente), **medida del emulador**,
**veredicto** (`IDÉNTICO` / `EXPLICADO` / `NO_VERIFICADO` / `DIFIERE`) y **causa** (`emulador` / `CFW` / `—`).
Regla de cierre: no hay `DIFIERE` abierta; cada `NO_VERIFICADO` solo se admite si el dato **no está en
ningún binario** y se demuestra que se agotó la extracción (REA + bytes), y entonces lleva su orden de solo
lectura en [`pedido-datos-camara-20261212.md`](pedido-datos-camara-20261212.md).

Build auditada: `build/cfw435/final/package-4.35/firmware_packed.dat`, **sha256 `1aafcfbf5f0d19455db38bf1f5c44604be5c0a7f3a5ce72a42981e4455371709`**, verificador en proceso aparte
`build/cfw435/verifica-435.json` → `todo_ok: true`, 40 comprobaciones, ninguna falsa, `reconstruye.distintos: []`.

| # | Comportamiento | Dato real (fuente) | Medida del emulador | Veredicto | Causa |
|---|---|---|---|---|---|
| 1 | Arranque en frío (`rtc-lost=on`) y llegada a `init (1)` | Cadena de la cámara con la 4.20 (`analysis/camera-dumps/20261130-420-instalacion/lectura/0001-211628/bt.txt`) | Llega a `init (1)` sin `sub-micro power off` ni `add_off_factor: 0x1d`; `tests/emu/test_arranque_frio.py` | **IDÉNTICO** | — |
| 2 | Escalera BIS y sellado (`prof` ×2 → `WBI0 MODE#11`; luego `WBI1`) | NAND real (sectores de `nflasha5`) y `reports/emu434-e1-escalera-repite-20261208.md` | Escalera completa y sella; los fríos siguientes van directos a `WBI1 MODE#11` (3/3) | **IDÉNTICO** | — |
| 3 | Corte de batería a mitad de la escalera | Lo que vio el usuario (bucle en cada arranque) y el peldaño de la NAND real | Corte a 20 s → `prof`/`+0x800523a4`; a 45 s → `prof`/`+0x800523ac`; 3/3 fríos aparcados, ON/OFF no apaga; la receta `invl` sella en 111,3 / 111,6 s | **IDÉNTICO** (el bucle) | `CFW`: la recuperación no está en el paquete; se entrega como receta |
| 4 | Instalación USB y sellado de la 4.35 | Paquete sellado (`verifica-435.json`) y `build/emu435/usb2/instala.json` | 4.34→4.35 por USB, `100 %`, `Done`, `SSBI Create Completed!`, escalera sellada; 1361 s | **IDÉNTICO** | — |
| 5 | Menús: filas del CFW en el menú | `string_english.uxc` del paquete (etiquetas `Film Simulation`, `Picture Profile`, `CFW`, `Focus Bracket`, `Focus Br. paso`, `Vel. mín. A`) | Páginas de Film/PP/CFW y carpeta CFW capturadas (`build/emu435/humo-final/menu-fb/`, `menu-intento1/`); la etiqueta `Focus Bracket` resaltada no se pudo leer por OCR | **EXPLICADO** (límite del OCR del arnés, no del firmware) | `emulador` (medición) |
| 6 | Disparo: handshake y foto | `docs/capture-pipeline.md` y los volcados de la captura | `S2REQ` → `(3,0)` → `EXP_READY` → `(3,3)` → `READ_START` → `(3,5)`; JPEG en la SD | **IDÉNTICO** | — |
| 7 | AE: medida de luz de la escena | Rejilla OPD 9×11 en `ctx+0x1EC` y consumidor `0x43855C84` (`(sum/count)>>1`) — bytes de `av-cam` | Con la palanca 202/204/206 la decisión usa la escena: `Tv=0x15E1`, `Sv=0`, **Ev100 9,494** frente **9,52** del ancla `1_60_r0.ARW` (Δ 0,026 EV, margen escrito ±1/3 EV) | **EXPLICADO** (modelo con palanca, apagado por omisión) | `emulador` (faltaba modelar la medida) |
| 8 | AE: tope de Tv (`[sl+0x38]`/`[sl+0x3A]`) | `av-cam FUN_43544420` lo escribe con dos pares constantes según el byte de modo de `0x43763490`; con modo >3 **no** se escribe | El tope es una copia del invitado; con modo A el firmware no lo escribe y el par sigue a la escena | **IDÉNTICO** (no hay nada que modelar) | — |
| 9 | Min.SS con ISO AUTO | Gancho de la cueva; el guardián del eje ISO abandonaba justo con ISO AUTO | 4.34: `0xa00`/`0x0` en los tres valores. 4.35: `0x15E1`/`0x16F7`/`0x19F7` (Off/1-125/1-1000) | **IDÉNTICO** tras el arreglo | `CFW` (arreglado: fuera el guardián) |
| 10 | Min.SS en escena tenue | Suelo `max(L, Tv)` | `0x10A4` en Off → `0x16F7`/`0x19F7`; 1/125 pide +6,32 EV de ISO (cabe en 25 600) y 1/1000 +9,32 EV (topa y subexpone ≈1,3 EV); el modelo deja `Sv=0` | **EXPLICADO** (el suelo actúa; el ISO no lo mueve el modelo) | `emulador` (falta el eje ISO) |
| 11 | ISO fijo 25 600 | El ISO es un **código de índice**, no un Backup: tabla `av-cam 0x43BC48E0`, `0x23` = 25 600 (`reports/rea-datos-pendientes-20261212.md` §3) | No probado: no hay eje ISO en el modelo; **no existe** id de Backup del ISO (la premisa anterior era falsa) | **NO_VERIFICADO** | `emulador` (falta el eje ISO por índice) |
| 12 | Modo: sin salto A→P | Icono del modo pintado por `viewUnified2` desde el dial; el CFW no toca la cadena (0 bytes en 10 tramos) | 343 capturas / 120 s con dial A, 11 estados, **ningún `P`**; mover el dial reproduce el salto de 0,36 s | **EXPLICADO** (A y P son bandas contiguas del ADC del dial) | `emulador` (no modela la lectura analógica) |
| 13 | Focus Bracket: un pulso | `0x107020E`/`0x107020F` en Backup; puerta `pvt_ActionExeCaptureStart`; cueva con base real | Un pulso = una toma: `S2REQ` 1, `EXP_READY` 1, JPEG (`build/emu435/serie435q`) | **IDÉNTICO** con la 4.35 (con la 4.34 la cueva se cortaba en `0x264EE4`) | `CFW` (arreglado: puerta + base) |
| 14 | Focus Bracket: serie de 3 con tramas `0x1D` | El ack que rearma el tick lo emite el **volcado de estado de `libObj`** cuando el primer id ausente de la `ParamList` es `0x1200F017` (`0x69A22E` → `0x69A3A8` → `0x691A10` caso 22 → `0x6922A8` → `0x691ACC` → `0x6908CC` → `0x690868`: `ObjMsg(0x3100,id)` + `Param<int,7>(0xf000)` + `AddParam(0x9502)`), con el `tbh` de `0x691A26` y la tabla en `0x691A2A` | El código existe y corre en el invitado, pero **qué ids tiene la `ParamList` es estado de ejecución**: en QEMU las corridas no valen (D-43au la PA de la ventana cambia de dueño dentro de la corrida; D-43av el invitado queda en el menú de cuadrícula y `S2` no dispara; watchdog a 102 s). Un pulso sigue dando una toma: `build/emu435/ack753f-e/serie.json` | **NO_VERIFICADO** (el dato es el estado de la `ParamList`, no está en ningún binario) | `emulador`/`CFW`: depende de ese estado |
| 15 | Autodisparador | `pvt_ActionSelfTimer` `0x67E234`; disparo por `0x67E2F6/0x320` | La serie del autodisparador no dispara en QEMU (`EMU-FID-AUTODISPARADOR`); en la cámara no está medido | **NO_VERIFICADO** | `emulador` |
| 16 | Film/PP: receta neutra en el paquete | `viewUnified2.so+0x7D7FA0`, `i16[41][9]` = `receta_gui(orden())` (G119) | **0 diferencias** y los 738 B una sola vez en el `nflasha15` del paquete (`reports/evidence/humo-435-20261212/receta-paquete-435.json`) | **IDÉNTICO** | — |
| 17 | Film: ΔE predicho por look | Tomas reales del 01-12-2026 (38 looks) | ΔE 8,09 → **5,54** de media, baja en 38/38, peor 15,9 → 7,1 (`reports/film-looks-vs-referencia-20261208.md`) | **EXPLICADO** (el núcleo BIONZ no se emula; se cierra fuera de QEMU) | `emulador` (no emula el BIONZ) |
| 18 | Hora / reloj | `0x800210E4 = 1` en frío con la pila fuera (D-01) | `rtc-lost=on` reproduce el estado real; la hora se pierde al cambiar de CFW y no al sacar la batería | **IDÉNTICO** | — |
| 19 | Carga / USB | A6300 no carga encendida (`project-usb-carga-encendida`); no aplica a la captura por USB del actualizador | La instalación por USB en QEMU funciona; no se modela la carga | **NO_VERIFICADO** (fuera del alcance del emulador) | `emulador` |
| 20 | Vigilante y estabilidad | La cámara no reinicia sola | `humo.py` 3/3 sin fallos (`build/emu435/humo436/{r1d,r2d,r3d}/humo.json`), 0 reinicios por vigilante | **IDÉNTICO** tras el arreglo de la restauración de snapshot | `emulador` (arreglado: `restaura.py`) |

## Lo que falta para cerrar la matriz

1. **Fila 14**: la cadena del ack está cerrada en bytes
   ([`ack-753f-disparador-20261213.md`](ack-753f-disparador-20261213.md) y
   [`rea-respondedor-753f-20261212.md`](rea-respondedor-753f-20261212.md)); lo que falta es **qué ids
   tiene la `ParamList` de la cámara** (estado de ejecución). Orden en
   [`pedido-datos-camara-20261212.md`](pedido-datos-camara-20261212.md) §1: los 62 ids del volcado y
   cuál es el primero que falta, más contador de impactos en `0x69A204`/`0x691A10`/`0x6922A8`.
2. **Fila 11**: eje ISO por índice (`av-cam 0x43BC48E0`, `0x23` = 25 600) en el modelo. **No es dato de
   cámara**: el índice y la tabla están en bytes, así que esta fila se cierra modelando el eje (trabajo de
   emulador pendiente, no bloqueado por nadie). Con ella se cierra también la fila 10.
3. **Fila 15**: autodisparador; es el mismo patrón que la 14 (el disparador es estado de la `ParamList` o
   de la cola), más `pvt_ActionSelfTimer` en `0x67E234` con sus llamantes `0x67E2F6/0x67E320`.
4. **Fila 19**: la carga por USB no está en el alcance del emulador; se queda como límite declarado.
