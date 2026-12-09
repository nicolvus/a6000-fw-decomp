# Auditoría de los cinco fallos de la 4.34 — informe final (12-12-2026)

Cierra la fila `EMU-434-FALLOS`. Un subagente por fallo, con la evidencia revisada por el
orquestador contra los ficheros, los bytes y los tests. **Nada instalado en la cámara física, sin
SWD, sin push.** Todo en commits locales.

Punto de partida: [`arnes-a-emulador-20261208.md`](arnes-a-emulador-20261208.md) (§1 estado medido,
§2 inventario del arnés, §5 prompts).

## 1. Estado por fallo

| Fallo | En QEMU | Causa (bytes) | Arreglo | Evidencia | Sin verificar |
|---|---|---|---|---|---|
| **E1** escalera en cada arranque | **Reproducido** | El corte de batería a 45 s del `Done` deja `nflasha5` en `prof`+`0x800523a4`; Loader3 (`chk_ssboot`, prop. `0x00510027`) acepta `invl` **o** `prof` y reanuda esa foto en cada encendido; con `RMEM#0` no pasa de los drivers y la tecla ON/OFF no apaga | Receta `scripts/emu_pruebas/recupera_escalera_emu.py`: escribe el bloque `invl` (262 144 B, md5 `d8ab2402…`) por el invitado → sella en 110,4 s | [`emu434-e1-escalera-repite-20261208.md`](emu434-e1-escalera-repite-20261208.md); `build/emu434/corte45/{corte.json,vm1..3/qemu.log,nflasha5.bin}`; `build/emu434/recupera-a/recuperacion.json` | El peldaño real de la cámara; hasta dónde llega un arranque aparcado (D-40) |
| **E2** Min.SS con ISO AUTO | **Reproducido y corregido** | El guardián del eje ISO de la cueva abandonaba el límite cuando `r2 − (Tv(L) − r6) − [AE+0x4c] − [AE+0x4e] < 0x801`: con ISO AUTO el eje llega al techo y saltaba; con ISO fijo no se mueve y no saltaba nunca — el síntoma exacto del usuario | Fuera el guardián (el tope del eje ya lo pone el firmware en `0x437b07be`), con prueba que falla sin el arreglo | [`ae-medida-cotas-20261209.md`](ae-medida-cotas-20261209.md), [`ae-m3-medida-escena-20261209.md`](ae-m3-medida-escena-20261209.md); `build/emu434/minss/antes-despues.json`; `build/emu434/ae-m3/serie/clara.json` (Ev100 **9,494** frente a **9,52** del ancla `1_60_r0.ARW`, Δ 0,026 EV) | ISO fijo 25 600 (no hay id de Backup del ISO, `AE-EMU-ISO`); escena tenue con el ISO compensando (`AE-EMU-TENUE`) |
| **E3** salto A→P | **No se reproduce** (la corrida del 08-12 estaba en **P**: `build/emu434/p2/vm/qemu.log:3`) | Con dial A y 386 capturas a 2,9 Hz el icono no salta; el CFW no toca la cadena del icono (**0 bytes** en 10 tramos: `viewUnified2 0x18e454/0x19f004/0x13889a/0x13dc56/0x14068c`, `libObj 0x805804/0x112040/0x113280/0x1133e0/0x114180`). A (`274..439`) y P (`440..599`) son bandas contiguas del ADC del dial; mover el dial reproduce el salto exacto (P en ≤0,36 s y vuelta) | Ninguno: apunta al dial, no al CFW | [`emu434-e3-salto-a-p-20261209.md`](emu434-e3-salto-a-p-20261209.md); `build/emu434/e3a/modo/013-0084.4-9e967912.png` (control con la P) | Lectura del ADC del dial (`0x0E`/`0x0F`) con la P en pantalla; la 4.27 no se pudo extraer (`nflasha15` pide `root`) |
| **E4** Focus Bracket | **Reproducido** (un pulso = 1 JPEG con FB=3 y paso Grueso) | La puerta `pvt_ActionExeCaptureStart` rechaza por `0x109` (`PARAMID_STS_SPINAL`) y, además, la cueva del CFW direccionaba su celda con el desplazamiento de fichero: se cortaba en `0x264EE4` | (a) `0x67DC7E`: `3a b1`→`07 e0`, la puerta deja de mirar `0x109` (el `≥2` sigue rechazando por `0x16F`); (b) la cueva calcula la celda con base real (`mov r6, pc` + `add r0, r6, r0`). Con las dos, un pulso **completa** la captura (`EXP_READY` 1, 1 JPEG) | [`focus-bracket-0x109-puerta-y-ruta-20261209.md`](focus-bracket-0x109-puerta-y-ruta-20261209.md), [`focus-bracket-serie-435-cueva-20261209.md`](focus-bracket-serie-435-cueva-20261209.md); `build/emu435/serie435q/serie.json` | **La serie de 3 tomas en QEMU no está demostrada**: el modelo no consume `0x3100:0x750a` (D-43ai), la firma de `Stage_EncodeJpeg_MainYC` no está residente (D-43ae) y con la instrumentación armada la captura base no dispara (D-43ak). `0x109` en la cámara al pulsar S2, sin volcado |
| **E5** looks de Film | **Cerrado offline** | La foto real = receta ⊕ cadena del núcleo en cuadratura (RMS 0,40; r 0,951). DRO de la receta +2,68 L\*; A-B +1,99 de b\* por unidad (no atribuible por look); orden curva→LUT load-bearing (2,77 ΔE si se invierte); rejilla 5×9×9 no es el límite | La receta neutra de G119 **ya va en el paquete**: `viewUnified2.so+0x7D7FA0`, `i16[41][9]` = `receta_gui(orden())`, **0 diferencias** (sha256 del stage comprobado) | [`film-looks-vs-referencia-20261208.md`](film-looks-vs-referencia-20261208.md); `reports/evidence/film-looks-20261208/{tabla,rojo,verde}.txt` **ΔE 8,09 → 5,54 de media, baja en 38/38, peor 15,9 → 7,1** | El residuo (4,3–7,3) es un sesgo común (b\* −1,92) que no se distingue del adaptador: **no se toca `looks.npz`** |

## 2. Build 4.35

| Dato | Valor |
|---|---|
| DAT instalable | `build/cfw435/final/package-4.35/firmware_packed.dat`, **sha256 `1aafcfbf5f0d19455db38bf1f5c44604be5c0a7f3a5ce72a42981e4455371709`** |
| Tar del paquete | `build/cfw435/final/firmware.tar`, sha256 `7cc3da3ed439f54b2b6aba04c2841a5a97cb96d489772d21b8e6234974d1ec15` |
| Verificador en proceso aparte | `build/cfw435/verifica-435.json`: **`todo_ok: true`**, 40 comprobaciones booleanas y **ninguna falsa**, `reconstruye.distintos: []`, `dat.igual_al_tar: true` |
| Instalación y sellado por USB en QEMU | `build/emu435/usb2/instala.json` (4.34→4.35, `usb: true`, `sellado: true`) y `build/emu435/ruta109c/instala.json` (con los arreglos de la `0x109`): `100 %`, `Done`, `SSBI Create Completed!` (`klog.txt:1570`) |
| Recetas | `build/cfw435/build435.py` (lanza el verificador con `subprocess`), `scripts/g57/instala_435_sobre_434.py` |

Contenido de la 4.35 sobre la 4.34: receta neutra de Film (ya estaba), gancho de Min.SS sin el
guardián del eje ISO, y los dos arreglos de Focus Bracket (puerta y base de la cueva).

## 3. Prueba de humo de la 4.35 en QEMU

| Punto | Resultado | Evidencia |
|---|---|---|
| Min.SS sube la velocidad con escena clara (A + ISO AUTO, Off/1-125/1-1000) | **Pasa**: `0x15E1` / `0x16F7` / `0x19F7` | `build/emu434/humo435/serie-arranques/resultados.json` |
| Min.SS en escena tenue | **NO como está escrito**: el suelo también actúa (`0x10A4` en Off → `0x16F7`/`0x19F7`), que es lo que hace un suelo `max(L, Tv)`; que el ISO lo absorba no se puede medir aquí porque el modelo no mueve `Sv` (`AE-EMU-ISO`) | ídem |
| Sin salto A→P en la vigilancia del modo | **Pasa**: 343 capturas en 120 s, 11 estados, ningún `P` | `build/emu435/humo435/{barrido2.log,modo2/}` |
| La escalera no se repite tras apagados y cortes | **Pasa con los tres fríos**: desde la 4.35 sellada, tres arranques van directos a `WBI1 MODE#11` y la tecla ON/OFF apaga en los tres. El corte *durante la instalación* no se ejecutó (30 min de USB por corrida): receta en `focus-bracket-serie-435-cueva-20261209.md` §9 | `build/emu435/frias435/frias.json` |
| Focus Bracket N=3 → 3 JPEG y tramas `0x1D` entre tomas | **No conseguido**: 1 JPEG por pulso; con la palanca 208 armada la captura base ni dispara (D-43ak) | `build/emu435/serie435q/serie.json`, `build/emu435/serie435s/`, `build/emu435/serie435t/` |

## 4. Lo añadido al emulador

Palancas **apagadas por omisión** (todas en
`auditoria-427-codex/scripts/emu/maquina/orden.txt`, cada una con su fila en
`auditoria-427-codex/docs/emu/DIVERGENCIAS.md` y su forma de detección):

| Palanca | Qué hace | Dato de la cámara que lo justifica |
|---|---|---|
| `202-medida-ae-escena.patch` | Deposita la rejilla OPD 9×11 (`ctx+0x1EC`, `count` u16 `+0`, `sum` u32 `+4`) desde la luma de la escena | Rejilla y consumidor `0x43855C84` (`(sum/count)>>1` a `param_3+0x4CC`) en bytes; `analysis/s89_idt`, `s120_idt_opd` |
| `203-medida-ae-fuente.patch` | Deposita el Tv medido en el objeto de la AE | Objeto de la AE `0x43F79F94`, getter `0x4383FBC4`, decisión `0x437B061C` |
| `204-medida-ae-ventana.patch` | Ventana de memoria por campo con prioridad sobre la DDR (el invitado reescribe el espejo) | Traza `ae-ventana-descarta`; `control de exposición 0x4383FE10` responde al campo |
| `205-medida-ae-palancas.patch` | `ae-fijo`/`ae-escena` en marcha y `medida-ae-techo`/`-obj-va` | Cotas `[sl+0x38]`/`[sl+0x3A]` con `sl = *(0x43EAE26C)` |
| `206-medida-ae-cotas.patch` | La medida sale del mismo PGM que ve el `lv-source`; cotas 30 s…1/4000 | `[obj+0x14c]`/`[obj+0x14e]` copiados a `+0x38`/`+0x3A` en `0x438358F4` (copia, no tabla: el patrón `0A 00 15 10` no está en `av-cam.bin`) |
| `207-palanca-calida-en-caliente.patch` | `watch-calida=FICHERO:DESPLAZAMIENTO:TAMAÑO[:LECTURAS]`: arma el watchpoint en caliente sobre la DDR | La PA de las páginas de `libObj` cambia en cada arranque |
| `208-palanca-captura-orden.patch` | Cada ejecución del emisor `0x67B4B0` arranca una captura CAIF más | Emisor `0x67B4B0`: `mov.w r1,#0x3100` / `movw r2,#0x750a` en `0x67B4D0`/`0x67B4D4`; despacho de la clase `0x3100` en `libScalarDaemon 0xF9B6E` |

Divergencias nuevas: **D-38** a **D-43al** en `auditoria-427-codex/docs/emu/DIVERGENCIAS.md`, cada
una con evidencia, riesgo, cómo se detecta y estado.

## 5. Pruebas en la cámara para cerrar cada fallo (en este orden)

1. **E1 — peldaño real de `nflasha5`** (solo lectura): `python3 -u scripts/cam/reinicia_escalera.py <repo> <firmware.tar|.dat> --solo-leer` → sector 0 de `nflasha5` (`invl`/`prof`/`WBI0`/`WBI1`) y `/setting`. Mete la cámara en el actualizador y se sale con un ciclo de batería. Da el estado a reproducir y confirma que la receta `invl` es la recuperación.
2. **E3 — ADC del dial**: con la `P` en pantalla, leer los canales `0x0E`/`0x0F` (o sacar la tabla de bandas de `input.ko` del `Backup.bin`). Si cae en `440..599`, la causa es el dial y el CFW queda descartado. Añadir una foto de ese segundo y decir si la `P` es la letra de la esquina y si aparece sin tocar nada.
3. **E4 — `0x109` al pulsar S2**: leer una vez la `ParamList 0x109` de `ScalarDaemon::ParameterStorage` con S2 pulsado, con y sin autodisparador (o volcar la `ParameterStorage` en reposo y tras un disparo). Y, para la serie, **traza de mensajes** del paquete `{clase 0x3100, id 0x750a}` y su salto siguiente, o traza del bus de montura durante un Focus Bracket (qué proceso manda la `0x1D` y cuándo).
4. **E2 — medida de luz**: una toma en A con ISO AUTO de una escena de brillo medido, más los 8 B de `*(0x43EAE26C)+0x38/+0x3A` y de `0x4383FB6C(...)+0x22/+0x24` (solo lectura) y el id de Backup del ISO. Con eso se cierra la escala `k` y el ISO fijo 25 600.
5. **E5 — tomas de Film**: las 5 de `film-looks-vs-referencia-20261208.md` §6 (carta de grises con/sin look, los 6 looks extremos sobre la escena del 01-12, DRO 3 a mano, A-B +3/G-M +1 a mano, estilo Vivid). ΔE esperado ≈ 5,5 (antes 8,1).

## 6. Límites reales de este informe

- **E4 no cierra en QEMU**: falta la serie de 3 tomas y las tramas `0x1D` (necesitan el consumo de
  `0x3100:0x750a` por el modelo y la etapa de codificación); y con la palanca de vigilancia armada la
  captura base no dispara (D-43ak).
- **E2 no cierra en la cámara**: la escala absoluta `luma → Tv` está calibrada con **dos** anclas que
  distan 1 EV (incertidumbre ≥1 EV, D-43s); el ISO fijo y la escena tenue quedan sin medir.
- **E3 no tiene causa demostrada**, solo la hipótesis del dial con la evidencia de que el CFW no toca
  la cadena y de que el salto se reproduce moviendo el dial.
- `tests/knowledge` mantiene **1 rojo previo**: el sha de `docs/capture/s164-camera-is.md` fijado en
  `analysis/s400_open_questions_triage/manual_review.json` (documentos intactos desde el 03-11-2026).
