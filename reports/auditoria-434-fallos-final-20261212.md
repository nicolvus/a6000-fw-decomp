# Auditoría de los cinco fallos de la 4.34 → build 4.35 — informe final (12-12-2026)

Cierra la fila `EMU-434-FALLOS`. Un subagente por tarea, con la evidencia revisada por el orquestador
contra ficheros, bytes y tests. **Nada instalado en la cámara física, sin SWD, sin push.** Todo en
commits locales.

Punto de partida: [`arnes-a-emulador-20261208.md`](arnes-a-emulador-20261208.md) (§1 estado medido,
§2 inventario del arnés, §5 prompts). Humo completo: [`humo-435-final-20261212.md`](humo-435-final-20261212.md).
Corte durante la instalación: [`emu435-e1-corte-instalacion-20261209.md`](emu435-e1-corte-instalacion-20261209.md).
Focus Bracket: [`focus-bracket-consumidor-750a-20261212.md`](focus-bracket-consumidor-750a-20261212.md).

## 1. Estado por fallo

| Fallo | En QEMU | Causa (bytes) | Arreglo | Evidencia | Sin verificar |
|---|---|---|---|---|---|
| **E1** escalera en cada arranque | **Reproducido**, incluido el corte **durante la instalación** de la 4.35 | Cualquier corte en la escalera deja `nflasha5` en la familia `prof` (20 s → `+0x800523a4` paso 0; 45 s → `+0x800523ac` paso 1) y Loader3 la reanuda en cada encendido; con `RMEM#0` el invitado aparca y la tecla no apaga | Receta `scripts/emu_pruebas/recupera_escalera_emu.py` (bloque `invl` por el invitado): sella en **111,3 s (corte 20 s)** y **111,6 s (corte 45 s)** | [`emu435-e1-corte-instalacion-20261209.md`](emu435-e1-corte-instalacion-20261209.md); `build/emu435/corte435d/{corte.json,cronologia.json,corte{20,45}-vm{1,2,3}/qemu.log}`; `build/emu435/rec{20,45}/recuperacion.json` | El peldaño real de la cámara (`nflasha5`, sector 0); si un corte a 0–15 s deja `invl` |
| **E2** Min.SS con ISO AUTO | **Reproducido y corregido** | El guardián del eje ISO de la cueva abandonaba el límite cuando `r2 − (Tv(L) − r6) − [AE+0x4c] − [AE+0x4e] < 0x801`: con ISO AUTO el eje llega al techo y saltaba; con ISO fijo no se mueve y no saltaba nunca | Fuera el guardián (el tope del eje ya lo pone el firmware en `0x437b07be`), con prueba que falla sin el arreglo | `build/emu435/humo-final/humo-arranques/resultados.json` (6/6: clara `0x15E1`→`0x16F7`→`0x19F7`; tenue `0x10A4`→`0x16F7`→`0x19F7`); `build/emu434/ae-m3/serie/clara.json` (Ev100 **9,494** frente a **9,52**, Δ 0,026 EV) | ISO fijo 25 600 (`AE-EMU-ISO`: no hay id de Backup del ISO); el `Sv` del modelo no se mueve, así que la tenue es el suelo `max(L,Tv)` explicado, no medido con ISO |
| **E3** salto A→P | **No se reproduce** con dial A | El CFW no toca la cadena del icono (0 bytes en 10 tramos); A (`274..439`) y P (`440..599`) son bandas contiguas del ADC del dial, y mover el dial reproduce el salto de 0,36 s | Ninguno: apunta al dial | `build/emu435/humo-final/modo/barrido-232826.log` (343 capturas / 120 s, 11 estados, **ningún `P`**); `build/emu434/e3a/modo/013-0084.4-9e967912.png` | ADC del dial (`0x0E`/`0x0F`) con la P en pantalla; la 4.27 no se puede extraer |
| **E4** Focus Bracket | **Reproducido** (un pulso = una toma) y **con dos arreglos en la 4.35**; **la serie de 3 no se puede demostrar en QEMU** | (a) la puerta `pvt_ActionExeCaptureStart` rechazaba por `0x109`; (b) la cueva direccionaba su celda con el desplazamiento de fichero y se cortaba en `0x264EE4`; (c) el rearme del tick lo hace el CMP de `libObj 0x66DE44` que espera la respuesta `0x9502`=`0xF000`, y **su remitente no está en los bytes** (la tabla de despacho `libScalarDaemon+0x163F04` no tiene `0x750a` ni `0x424`; `Audio 0x13A498` 0 búsquedas) | (a) `0x67DC7E`: `3a b1`→`07 e0`; (b) base real con `mov r6, pc` + `add r0, r6, r0` | `build/emu435/humo-final/fb/serie.json` (2 pulsos = 2 `S2REQ`/2 `EXP_READY`/2 JPEG, 0 tramas `0x1D`); `build/emu435/diag750b/watch-caliente.txt` | **La serie de 3 y las tramas `0x1D`**: ver §4, con la orden de cámara exacta |
| **E5** looks de Film | **Cerrado offline** | La foto = receta ⊕ cadena del núcleo en cuadratura (RMS 0,40; r 0,951) | La receta neutra de G119 **ya va en el paquete**: `viewUnified2.so+0x7D7FA0`, `i16[41][9]` = `receta_gui(orden())`, **0 diferencias**, y los 738 B están una sola vez en el `nflasha15` del paquete | `reports/evidence/humo-435-20261212/receta-paquete-435.json`; [`film-looks-vs-referencia-20261208.md`](film-looks-vs-referencia-20261208.md): **ΔE 8,09 → 5,54**, baja en 38/38, peor 15,9 → 7,1 | El residuo común (b\* −1,92) no se distingue del adaptador: no se toca `looks.npz` |

## 2. Build 4.35

| Dato | Valor |
|---|---|
| DAT instalable | `build/cfw435/final/package-4.35/firmware_packed.dat` — **sha256 `1aafcfbf5f0d19455db38bf1f5c44604be5c0a7f3a5ce72a42981e4455371709`** |
| Verificador en proceso aparte | `build/cfw435/verifica-435.json`: **`todo_ok: true`**, **40 comprobaciones y ninguna falsa**, `reconstruye.distintos: []`, `dat.igual_al_tar: true` |
| Instalación y sellado por USB en QEMU | `build/emu435/usb2/instala.json` y `build/emu435/ruta109c/instala.json` (`usb: true`, `sellado: true`, `100 %`, `Done`, `SSBI Create Completed!`); instalación cronometrada: **1361 s**, sobre la NAND sellada `build/emu435/usb2/escalera.nand` (sha256 `ae9e8bb9…`) |
| Recetas | `build/cfw435/build435.py` (verificador con `subprocess`), `scripts/g57/instala_435_sobre_434.py`, `scripts/emu_pruebas/corte_escalera.py` |

Contenido de la 4.35 sobre la 4.34: receta neutra de Film (ya estaba), gancho de Min.SS sin el guardián
del eje ISO, y los dos arreglos de Focus Bracket (puerta y base de la cueva).

## 3. Prueba de humo de la 4.35 (tabla punto por punto)

Detalle y rutas completas en [`humo-435-final-20261212.md`](humo-435-final-20261212.md).

| Punto | Veredicto | Evidencia |
|---|---|---|
| Min.SS sube la velocidad con escena clara (A + ISO AUTO) | **Pasa**: 6/6 puntos iguales a la referencia | `build/emu435/humo-final/humo-arranques/resultados.json` |
| Min.SS en escena tenue | **Pasa en Tv y es lo correcto**: el suelo `max(L,Tv)` muerde (`0x10A4`→`0x16F7`/`0x19F7`); 1/125 pide +6,32 EV de ISO (cabe en 25 600) y 1/1000 +9,32 EV (topa y subexpone ≈1,3 EV). El `Sv` del modelo no se mueve (`AE-EMU-ISO`) | ídem |
| ISO fijo 25 600 | **NO_VERIFICADO**: no hay id de Backup del ISO (`docs/PENDIENTES.md`, fila `AE-EMU-ISO`) | — |
| Sin salto A→P | **Pasa**: 343 capturas / 120 s, 11 estados, ningún `P` | `build/emu435/humo-final/modo/barrido-232826.log` |
| Focus Bracket N=3 con 3 JPEG y tramas `0x1D` | **NO conseguido** (un pulso = una toma; 0 tramas `0x1D`) — causa y orden de cámara en §4 | `build/emu435/humo-final/fb/serie.json` |
| Film/PP por bytes | **Pasa**: receta neutra en el paquete (0 diferencias) y etiquetas `Film Simulation`/`Picture Profile`/`CFW`/`Focus Bracket`/`Focus Br. paso`/`Vel. mín. A` en el `string_english.uxc` del paquete y no en el de Sony | `reports/evidence/humo-435-20261212/{receta-paquete-435,filas-menu}.json` |
| Menú y filas del CFW visibles | **Pasa en las páginas de Film/PP/CFW y en la carpeta CFW**; la etiqueta `Focus Bracket` resaltada queda **NO_VERIFICADO en pantalla** (el OCR se desfasa una fila con el repintado de ~1 s) | `build/emu435/humo-final/menu-fb/nav-cfw-fila3.png`, `build/emu435/humo-final/menu-intento1/` |
| La escalera no se repite tras apagados y cortes | **Pasa**: los tres fríos desde la NAND final van directos a `WBI1 MODE#11`, sin re-sellar, y el interruptor apaga en los tres. Y el corte **durante la instalación** deja bucle `prof` que la receta sella en ~111 s | `build/emu435/humo-final/frias2/frias.json`; `build/emu435/corte435d/` |
| `humo.py` con veredicto | **5/6** con el `pl_74` exacto en la misma pasada; el punto `clara-off` salió sin medida por una restauración de snapshot temprana y **repetido en frío da 5601, la referencia**. La referencia no se editó | salida de `scripts/emu_pruebas/humo.py` |

## 4. Focus Bracket: por qué la serie no se demuestra y qué se pide a la cámara

Medido en QEMU con la 4.35 sellada (`lens=ekit`, palanca 207, ajustes `0x107020E=01`,
`0x107020F=02` leídos de vuelta): un pulso entra en `libObj` (`0x67DBF0`), pasa por el sitio
`0x67DD58`, ejecuta el emisor `0x67B4B0` y completa **una** captura (`S2REQ` 1 → `EXP_READY` 1 → JPEG).
El rearme del tick lo hace el CMP de `libObj 0x66DE44`, que espera la respuesta `0x9502 = 0xF000`.
El paquete de petición es `libObj 0x131BCC`, id de cabecera `0x424`, payload `{0x3100, 0x750a, …}`;
la clase `0x3100` la despacha `libScalarDaemon` (`createProcessor` `0xF9E44` → `0xF9AE4`, `cmp #0x3100`
en `0xF9B6E`) con la tabla de rangos en **`0x163F04`**, donde **no están ni `0x750a` ni `0x424`**, y su
rama de Audio (`0x13A498`) da 0 búsquedas. Las tramas `0x1D` necesitan además que corra la etapa
`Stage_EncodeJpeg_MainYC` (`av-cam.bin+0x385E90`, VA `0x438C6E90`; página residente, gancho del CFW en
los 4 primeros bytes), y en el modelo no hay codificador de JPEG.

**Descarte medido**: el remitente de `0x9502` no existe en los bytes del firmware extraído, así que
modelarlo sería inventar. Orden de cámara, **solo lectura**, en este orden:

1. `sha256sum /usr/lib/libsdcom.so /usr/lib/libScalarDaemon.so` y copia de los dos a la SD por la shell
   del actualizador (confirma tabla de despacho y rangos con los bytes de la cámara).
2. Una toma con **Focus Bracket = 3, paso Grueso**, con traza de la cola OSAL `0x7A0020` (o del mensaje
   que lleve el campo `0x9502`): es el que rearma el tick. Con eso el HLE se sustituye por lo medido.
3. Para el lado del valor: `ParamList 0x109` de `ScalarDaemon::ParameterStorage` al pulsar S2, con y sin
   autodisparador (no hay volcado de `ParameterStorage` en `analysis/camera-dumps/`). Con la 4.35 la
   puerta ya no depende de él, así que no bloquea.

## 5. Lo añadido al emulador

Palancas **apagadas por omisión**, todas en `auditoria-427-codex/scripts/emu/maquina/orden.txt`, cada
una con su fila en `auditoria-427-codex/docs/emu/DIVERGENCIAS.md` (D-38 … D-43ao) y su forma de detección:

| Palanca | Qué hace | Dato que la justifica |
|---|---|---|
| `202-medida-ae-escena` | Rejilla OPD 9×11 (`ctx+0x1EC`) desde la luma | Rejilla y consumidor `0x43855C84` (`(sum/count)>>1` a `param_3+0x4CC`) |
| `203-medida-ae-fuente` | Tv medido en el objeto de la AE | Objeto `0x43F79F94`, getter `0x4383FBC4`, decisión `0x437B061C` |
| `204-medida-ae-ventana` | Ventana de memoria por campo (el invitado reescribe el espejo) | Traza `ae-ventana-descarta`; `0x4383FE10` responde al campo |
| `205-medida-ae-palancas` | `ae-fijo`/`ae-escena` y cotas en marcha | `[sl+0x38]`/`[sl+0x3A]`, `sl = *(0x43EAE26C)` |
| `206-medida-ae-cotas` | Medida desde el PGM del `lv-source`; cotas 30 s…1/4000 | `[obj+0x14c]`/`[obj+0x14e]` → `+0x38`/`+0x3A` en `0x438358F4` (copia, no tabla) |
| `207-palanca-calida-en-caliente` | `watch-calida=FICHERO:DESPLAZAMIENTO:TAMAÑO[:LECTURAS]` | La PA de `libObj` cambia por arranque |
| `208/209-captura-orden` | Encadena una captura por ejecución del emisor, solo tras una toma terminada | Emisor `0x67B4B0` (`0x67B4D0`/`0x67B4D4`) |

## 6. Pruebas en la cámara para cerrar cada fallo (en este orden)

1. **E1 — peldaño real**: `python3 -u scripts/cam/reinicia_escalera.py <repo> <firmware.tar|.dat> --solo-leer` → sector 0 de `nflasha5` y `/setting`. Mete la cámara en el actualizador y se sale con un ciclo de batería. Si sale `prof`, la recuperación es `scripts/emu_pruebas/recupera_escalera_emu.py` (validada: sella en ~111 s); si sale `invl`/`WBI0`/`WBI1`, no hay bucle que recuperar.
2. **E3 — ADC del dial**: con la `P` en pantalla, leer los canales `0x0E`/`0x0F` (o la tabla de bandas de `input.ko` del `Backup.bin`). Si cae en `440..599`, la causa es el dial y el CFW queda descartado. Añadir foto de ese segundo y decir si la `P` es la letra de la esquina y si aparece sin tocar nada.
3. **E4 — Focus Bracket**: (a) `sha256sum` y copia de `/usr/lib/libsdcom.so` y `/usr/lib/libScalarDaemon.so`; (b) una toma con FB=3 y paso Grueso con traza de la cola `0x7A0020` o del mensaje con `0x9502`; (c) `ParamList 0x109` al pulsar S2, con y sin autodisparador.
4. **E2 — medida de luz e ISO**: una toma en A con ISO AUTO de una escena de brillo medido, los 8 B de `*(0x43EAE26C)+0x38/+0x3A` y de `0x4383FB6C(...)+0x22/+0x24` (solo lectura) y **el id de Backup del ISO** para cerrar 25 600 y la tenue.
5. **E5 — tomas de Film**: las 5 de `film-looks-vs-referencia-20261208.md` §6 (carta de grises con/sin look, los 6 looks extremos sobre la escena del 01-12, DRO 3 a mano, A-B +3/G-M +1 a mano, estilo Vivid). ΔE esperado ≈ 5,5 (antes 8,1).

## 7. Límites reales

- **E4 no cierra en QEMU**: la serie de 3 y las tramas `0x1D` necesitan el remitente de `0x9502` y el
  codificador JPEG, ninguno de los dos en los bytes extraídos (D-43ai/D-43ao/D-43ae). Queda la orden
  de solo lectura de §4.
- **E2**: la escala `luma → Tv` está calibrada con dos anclas que distan 1 EV (incertidumbre ≥1 EV,
  D-43s); el ISO fijo y la tenue con ISO quedan sin medir.
- **E3** no tiene causa demostrada, solo la hipótesis del dial con evidencia negativa del CFW.
- `tests/knowledge`: 76 pasan y **3 rojos previos** (evidencia de `docs/capture/*` desfasada en
  `analysis/s400_open_questions_triage/manual_review.json` y filas sin triar).
