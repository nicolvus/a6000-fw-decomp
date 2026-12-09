# G57 — Focus Shift Shooting / Focus Bracket: comando de paso de enfoque localizado, gancho de fin de captura pendiente (15-11-2026)

Sin cámara, sin CFW construido, sin tocar `scripts/gui/harness/`. Código: `scripts/g57/focus_bracket_patch.py`, ajustes en `scripts/cfw_ajustes.py` (`fb_n`, `fb_paso`), tests en `tests/test_cfw_ajustes.py`.

## 1. Hallazgo: existe «mover el enfoque un paso relativo» (VERIFICADO en bytes)
Cadena completa de la API de fábrica que Sony usa para el bracketing de AF (PMCA `CameraEx.shiftFocusPosition`, también existe `startOneShotFocusDrive`/`isFocusDriveSupported`):

| Capa | Pieza | Evidencia |
|---|---|---|
| Java | `CameraEx.shiftFocusPosition` → `native_shiftFocusPosition` | `sony.cameraex.odex`, `libcameraex_jni.so` |
| `libScalarDaemon.so` | `CommandProcessorCameraShiftFocusPosition::SyncProcessor::execute` (`0x1149f0`): lee el parámetro `0x3001` (el paso), espera el evento y llama a `SystemEventIssuerCamera::bracketAF(int jobId, int paso)` (`0xe2b2a`); éste arma un `SysParamList` `{0x101: jobId, 0x204: paso}` y emite el evento de sistema `(0x13, 4)` | `analysis/symbols/libScalarDaemon.so.demangled.txt`, desensamblado Capstone |
| `libObj.so` | `SequenceBracketAF` (ya citado en [s105](../capture/s105-panorama-bracket-interval.md)) | s105 |
| `av-cam` 3.21 | `lc_BracketAF.cpp` (`0x43ca79ba`): dos métodos de `Camera::LC`, **máquina de estados** `0x437c74b6` (campo `+0xa` = paso s16 con `sxth`, `+0xc` = activo, `[obj]` = estado 0/1/2) y `0x437c7554` | desensamblado |
| `av-cam` primitiva | `0x43adcc34` → `0x43adb5e6(r0 = paso u16, r1)` → `0x43adb17a` arma la trama de lente **`{1D, paso_lo, paso_hi, 00, byte4}`** con `byte4 = 2 \| 1<<2 \| 2<<4 \| r1<<6` y la encola con `0x43adb15c`; la máquina de estados espera el fin con `0x43adcc22` («¿cmd 0x1D en curso?», `movs r0,#0x1d; b.w 0x436f6358`) y un temporizador | desensamblado |

Es la ruta «orden de movimiento relativo al objetivo» que se buscaba: **comando de lente `0x1D`, argumento s16 con signo** (el paso), envío asíncrono por la cola de la montura ([s66](../capture/s66-lens-mount.md): trama `F0`, ID en `+5`). No se encontró el camino del anillo MF físico (no hace falta: la primitiva es la misma que usa el bracketing de AF). Cierra la duda de [g52](g52-post-focus.md) §2.

## 2. Diseño integrado (menú → Backup → av-cam)
- Menú (carpeta «CFW», circuito de [g56](g56-ajustes-propios-cfw.md)): «Focus Bracket» (Off/3/5/10/15/20/30 → valor N, id de Backup `0x1070212`, pid `0xEB`) y «Focus Br. paso» (Fino/Medio/Grueso → 4/16/64, id `0x1070213`, pid `0xEC`). La carpeta pasa a 4 ajustes.
- av-cam: cueva `fb_paso` (`0x43541500`, contador en `0x435417F0`): N = Off → nada; si no, cuenta tomas y emite `0x43adb5e6(paso, 0)` mientras `tomas < N`; en la N-ésima reinicia el contador sin mover. N tomas → N-1 movimientos.
- Punto de enganche: **fin de la captura**, una vez por toma (así sirve para disparo único, ráfaga, intervalo y autodisparador continuo, que no tienen que saber del enfoque). Cada toma debe esperar `0x43adcc22 = 0` antes de disparar la siguiente: pendiente.

## 3. Pruebas
- **Unicorn con bytes reales** (`python3 scripts/g57/focus_bracket_patch.py`; test `test_focus_bracket_unicorn_bytes_reales`): comprueba los bytes originales de la primitiva (`0x43adb5e6`, `0x43adb17a`, `0x43adcc22`) y que la cueva cae en hueco cero; ejecuta la cadena **real** `0x43adb5e6 → 0x43adb17a` y captura lo que llega a `0x43adb15c`: Off y byte fuera de tabla → 0 tramas; N = 5 con cada paso (4/16/64) → **4 tramas** `1D pp pp 00 26`; dos series de 5 tomas → 8 (contador reiniciado).
- Corrección de raíz en `cfw_ajustes.leer_asm`: un byte fuera de tabla dejaba en r0 el índice en vez de 0 (el docstring decía 0); ahora devuelve 0. Bulb Timer sigue en verde (`scripts/g55/bulb_timer_patch.py`).
- Arnés: ver §5.

## 4. Límites (NO medido)
- **Unidades y sentido del paso**: el s16 va al objetivo tal cual; no se sabe cuántos µm/pasos del motor son 1, ni qué signo es «hacia infinito». Los valores 4/16/64 son **provisionales**. Medirlos exige cámara + objetivo (o el modelo de lente de `/lens/VX91xx_lensfile.bin`).
- **Gancho de fin de captura sin localizar** (`FOCUSSHIFT-HOOK`): sin dirección verificada no se parchea ningún byte original; `apply_bytes` solo instala la cueva. Candidatos: tras `CaptureUtilityPreReview`, fin de `SequenceSelfTimerReq` (g54), o cola de la rutina de captura de `libObj`; ninguno verificado.
- No se comprobó que el objetivo acepte `0x1D` en cualquier modo (¿AF/MF?, ¿objetivo con motor?); la máquina de estados de fábrica solo lo usa tras armar el bracketing.
- El flag `r1` (bits 6-7 del byte 4) se pasa a 0; en fábrica sale de `0x43af1988` (sin descifrar).

## 5. Arnés (perfil `g57a`, puerto 8760)
Overlay propio (`cfw_ajustes.construir`), qemu y perfil propios parados/borrados. Menú → carpeta «CFW» muestra cuatro filas (`img/g57-carpeta-cfw-cuatro-ajustes.png`); lista de «Focus Bracket» con Off/3/5/10/15/20 (`img/g57-focus-bracket-lista.png`); tras elegir 5 y Grueso (`img/g57-focus-bracket-5-grueso.png`) el `nvram.json` queda con `"1070212": "02"` (índice 2 = N 5) y `"1070213": "02"` (Grueso). Sin SIGSEGV. Tope G36 de 7 opciones respetado (Focus Bracket tiene 7). El consumo en av-cam no es emulable en el arnés (sin gancho): solo Unicorn (§3).

## 6. `SequenceBracketAF` de fábrica: NO dispara, solo mueve un paso (15-11-2026, VERIFICADO en bytes de `libObj` 3.21)
Se investigó arrancar el bracketing «nativo» desde el menú. Resultado: no existe un bracketing disparo→paso→disparo de fábrica; lo que hay es **un único paso de enfoque**, y el ciclo de tomas lo hace quien llama (la app PMCA, entre capturas).
- **Cadena completa**: `libScalarDaemon` `bracketAF(jobId, paso)` → evento → `ModelScalarCameraPatch` (vtable `0x10130c8`, slot 72, función `0x652940`): lee `0x101` (jobId) y `0x204` (paso, **guardado como s8**: `strb`, `ldrsb` en `0x65440a`) y lo reenvía con `0x6543e4` como mensaje `0x3100/0x765a` → dispatcher de `CamUser` (`0xad4ce4`, caso `0x765a` en `0xad57b8`) → `new` (0x34 B) + ctor `CamUser::SequenceBracketAF` (`0xaf45b4`, sin parámetros propios: reenvía r1–r3 a la base `0xa1641c`; vtable `0x1023290`, dtor `0xaf42e8`) → estado de arranque `0xaf4510`: empaqueta el parámetro con `0x9bbb5c` (`0x3027` → empaquetador `0x9b1c80`: byte2=`0x27`, byte3=`0x30`, u32 en +4, byte en +8) y lo envía a `av-cam` → `lc_BracketAF` (`0x437c74b6`); la respuesta (`0x3027xx`, manejador `0xaf43dc`) se devuelve como `0x9502` con `0xf000` (ok) / `0xf001` (error).
- **No hay disparo**: la máquina `0x437c74b6` solo hace `0x43adcc34(paso sxth, flag 0x43af1988)` (la misma primitiva `0x43adb5e6` de la cueva) y espera el fin con `0x43adcc22`/temporizador. Ni `SequenceBracketAF` ni `lc_BracketAF` llaman a ninguna captura.
- **Sin switch por modo de avance**: `0xad4ce4` despacha por id de comando (`0x7506` StillCaptureStart, `0x7518` SetDriveMode, `0x7522` SetBracketMode, `0x753e` SelfTimerReq, `0x765a` BracketAF…); son órdenes de la API externa, no el flujo de S2. No hay punto donde «sustituir la secuencia normal por `SequenceBracketAF`».
- **Consecuencia**: arrancarla desde el menú solo añadiría un rodeo (mensaje `0x765a` → libObj → av-cam) a lo que la cueva `fb_paso` ya hace llamando directamente a la primitiva; seguiría haciendo falta el gancho de fin de captura. Por eso no se parchea `libObj` y la cueva `fb_paso` se **mantiene**. Ventaja menor: la ruta nativa devuelve evento de fin (`0x9502`), pero `0x43adcc22` ya lo da.
- **Unidades (acota `FOCUSSHIFT-UNIDADES`)**: el paso de la API es **s8 (−128…127)** y av-cam lo extiende a s16; 4/16/64 caben. La escala física (µm/pasos de motor) sigue sin medir.


> Actualización 15-11-2026 ([g74](g74-auditoria-cuevas-campana.md)): cueva acotada a `0x43541500…0x435415C0` (celda `0x435417F0` sin cambio); verificada cero fichero/vivo.

## 7. Gancho de fin de captura: candidato implementado (03-12-2026, VERIFICADO en Unicorn con bytes reales; NO en cámara)
- Sitio: `0x438C6F68` (`bl 0x438c6d30` en `Stage_EncodeJpeg_MainYC`, el mismo de [G65](../capture/) `jpeg_hook_patch`): una llamada por captura, con el YC ya leído del sensor. `focus_bracket_patch.apply_bytes` lo sustituye por `bl ENVOLTORIO` (`0x435415C0…0x43541600`), que conserva r0-r3/r12/lr, llama a `fb_paso` y sigue con `b.w 0x438c6d30`.
- Prueba (`python3 scripts/g57/focus_bracket_patch.py`): N = 5 → 4 tramas `0x1D` con el paso del ajuste en 5 capturas, registros intactos y 5 llegadas al destino.
- Excluyente con `jpeg_hook_patch` (G65, contador sin efecto) por el mismo sitio: `apply_bytes` falla si el gancho ya no es el original. En las builds «objetivos» (`build_overlay_objetivos.AVCAM`, `build_cfw_objetivos`) Focus Bracket **sustituye** a G65; en el CFW sus cuevas se reubican en G18 (`0x43FB7F80…0x43FB8084`, fuera del bloque 0). Prueba sobre el av-cam final del overlay: `test_focus_bracket_funciona_en_el_avcam_final_del_overlay`.
- Sin medir: que el sitio se ejecute una vez por captura en cuerpo real (también en ráfaga), y que el siguiente disparo espere `0x43adcc22`; el movimiento se emite durante la codificación JPEG, así que disparo único e intervalo son los casos a probar primero.

## 8. Serie desde la cámara: un pulso = N tomas (03-12-2026, VERIFICADO en bytes y en Unicorn; emulador en el informe F2)
Hasta el 4.27 el parche solo vivía en `av-cam` (§7): movía el enfoque tras cada captura, pero **nadie pedía la segunda toma**, así que un pulso daba una foto (medido en cámara con «3» + «Grueso»). El motor que falta va en `libObj` (`scripts/g57/focus_bracket_serie.py`, pruebas en `tests/g57/test_focus_bracket_serie.py`) y **reutiliza el autodisparador de fábrica**, sin código nuevo de temporización:

| Pieza | Dirección | Bytes originales | Qué hace |
|---|---|---|---|
| Disparo inmediato (sin autodisparador) | `0x67DD50`, `0x67DD58` | `fdf7aefb`, `fdf7aafb` (`bl 0x67b4b0`) | `0x67DBF0` es el manejador de la petición de captura del disparador: con `[+0x19c]==2` dispara ya. Las dos variantes del parámetro `[r7+0x40]` pasan por la cueva |
| Fin de toma | `0x66DF4E` | `c3f6ebf7` (`bl 0x131f28`) | CMP del `0x3100:0x750a` (`+0x34`=`0x9502`, éxito `0xf000`): con `[+0x1b4]==1` rearma el tick del modelo con `0x131f28(this, [+0x268], 0x5c, [+0x1a0])` |
| Tick (evento `0x5c`) | `0x67E234` | — | `[+0x1b8] += [+0x1a0]`; si `[+0x1bc] > [+0x1b8]` se rearma; al alcanzarlo **vuelve a disparar** (`0x67E2F6`/`0x67E320` → `bl 0x67b4b0`) y, con `[+0x1a4]` (REPEAT) ≠ 0, espera el CMP |

- `0x67B4B0` emite `0x3100:0x750a` con `0x132374(this, …)`, es decir **registra al propio objeto para el CMP**: el bucle se cierra solo, sin objetos `Sequence*` de por medio (el campo `[+0xa98]` que usa el CMP es del mismo objeto del modelo que el tick, `[+0x19c]`/`[+0x1a4]`/`[+0x1b4]`/`[+0x268]`).
- **Cuevas** (cuerpo de la función muerta `0x2648D8`, `0x264ED8…0x2650D8`; g61 usa `0x2648D8…+0x500`, no se solapan): `cueva_serie` arma la serie una sola vez por pulsación (REPEAT 1, estado 1, acumulado 0, retardo `ESPERA_MS` = 600 ms, tick 100 ms, `N` en la celda) y **deja pasar el disparo original**; `cueva_toma` cuenta, encadena el rearme de fábrica mientras queden tomas y en la N-ésima **no rearma** y restaura el objeto. Celda en la cola de página del `.bss` (`0x10E2C20`: `+0` tomas, `+4` N de la serie).
- **Espera del movimiento**: la orden `0x1D` sale de `av-cam` durante la codificación JPEG de la toma k (antes de su CMP) y la toma k+1 se pide `ESPERA_MS` después del CMP, así que el objetivo tiene esa ventana para terminar el paso. Medir el valor real es `FOCUSSHIFT-UNIDADES`.
- **Excluyente** con el intervalómetro de [g61](g61-intervalometro-libobj.md) (mismo sitio `0x66DF4E` y mismo motor): `apply_bytes` falla si el sitio ya está parcheado. No se solapa con `C.eco` (`0x686DE6/FA`), `pp` (71 B) ni con la cueva de g61; la región no tiene ninguna rama entrante ni palabra con su dirección.
- Ajuste en la emulada: el CFW construido con `film,pp,exfine,nr,fb` pone «Focus Bracket» en `0x107020E` y su paso en `0x107020F` (`build_cfw_film.FB_IDS`; los `0x107020C/D` de `cfw_ajustes` los ocupa Film en la build combinada). El menú escribiría el **índice** de la opción (`3` → `01`, `Grueso` → `02`) y rehace la suma `0x20` del Backup al cerrar; la prueba de emulador escribe esos mismos bytes en el `/setting/Backup.bin` **del volcado**, antes de `provision.sh`, porque los desplazamientos de `partinf.conf` solo valen para el volcado crudo (en la NAND ya provisionada, `nflasha2` sigue la tabla MUMIN de fábrica y `0x640000` está a cero; medido el 03-12).
- Receta de la NAND de prueba (`scripts/g57/prepara_nand_fb.py`): paquete de la escalera = `firmware.tar` del 4.25 con `nflasha15`, `nflasha3` y `part_image.sum` del 4.28 (el `.dat` del CFW se construye sin WBI y sin esos tres no recorre los cuatro arranques: se queda en `LD3 Load Image WBI1 MODE#11 (RMEM lost)`); volcado con el Backup ajustado; escalera BIS hasta `SSBI Create Completed!`; después `scripts/g57/prueba_emulador_fb.py` con **un solo arranque** y un pulso del disparador. Cierra antes el aviso de área/fecha con «abajo» + «Intro» (`cierra_aviso`), porque `completa.dialogo()` no lo reconoce.
- **Aviso de área/fecha**: `listo()` deja la cámara dentro del aviso «Ajustar area/fecha/hora» porque no tiene el botón naranja que usa `completa.dialogo()`; hay que cerrarlo con «abajo» + «Intro» y **comprobar por OCR** que se ve la pantalla de disparo (`FINE`/`AWB`) antes de disparar, o el pulso se va en editar la fecha y salen 0 capturas (medido el 03-12, `build/g57-f8/disparo-1.png`). Con objetivo emulado (`-M sony-a6000,lens=ekit`, ya en `Camara(lente="ekit")`) sí salen tramas de montura; sin objetivo no sale **ninguna** y el disparador pide «Release w/o Lens: Enable» (página 9, fila 4).
- Pruebas: `tests/g57/test_focus_bracket_serie.py` (16) con Unicorn sobre bytes reales — **antes** (imagen original: el disparo no arma nada y el CMP de fábrica no rearma ⇒ una sola toma) y **después** (N = 3/5/10/15/20/30 ⇒ N−1 rearmes y `fin`, objeto restaurado y celda a cero), Off y byte fuera de tabla intactos, y las dos mitades cuadrando (`av-cam` mueve N−1 veces).

## 9. La puerta de `0x67DBF0` y por qué la serie no sale en QEMU (09-12-2026, VERIFICADO en bytes)
`0x67DBF0` **no es `TIMER_REQ_CMD`** (eso lo decía [g60](g60-autodisparador-continuo.md) §2): su literal PC-relativo en `0x67DBF4` es
`pvt_ActionExeCaptureStart`, y el autodisparador es `pvt_ActionSelfTimer` (`0x67E234`). El motor de la serie se engancha en `0x67DD50/58`,
que están **por debajo** de cinco rechazos con retorno temprano; el primero lee la ParamList `0x109` = `PARAMID_STS_SPINAL` y exige **0**
(con 1 → «CapStart», línea `0x174`; con ≥2 → «Invalid PARAMID_STS_SPINAL (state)», `0x16F`; sin el id → «Invalid ParamList», `0x16A`).
Después: `0x265` = `PARAMID_DATA_CAPTURE_KEY_TYPE` ∈ {0,2,3}, `[+0x318] ∉ {3,4}`, bytes `[+0xb2c]/[+0xb2d]` ≠ 0 y `[+0x19c] == 2`.

Productores de `0x109` en `/usr/lib` (todos con valor **0**): `libScalarDaemon` `captureStart` (`0xE36DE`, evento `(3,7)`), `captureStop`
(`0xE3656`), los emisores `(3,5)`/`(3,6)` y `0xF2348`. **Ninguno publica 1.** `0x3100:0x750a` solo lo emite `libObj` (`0x67B4B0`; las
«coincidencias» en `libmpr`/`libInfraMediaCommon` son `0x710a`/`0x7519`/`0x760a`), así que **no hay ruta fuera de `libObj`**.

Réplica medida y ejecutable de la puerta: `focus_bracket_serie.puerta()` / `emular_puerta()` (Unicorn sobre los bytes reales) y
`tests/g57/test_focus_bracket_puerta.py`. En QEMU, con «Focus Bracket» = 3 y Grueso, un pulso sigue dando **1 JPEG y ninguna trama `0x1D`**;
`libObj` no es observable con el gdbstub (base `0x5A84000` sin mapear) y el gancho de `Stage_EncodeJpeg` no se ejecuta porque el JPEG es el
`still-source` sin proceso de imagen. Detalle, evidencia y el dato de cámara que falta:
[focus-bracket-puerta-0x109-20261209](../../reports/focus-bracket-puerta-0x109-20261209.md); filas `D-43f`/`D-43g` de DIVERGENCIAS.
