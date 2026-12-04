# Focus Bracket F2 — un pulso del disparador saca N tomas con el enfoque movido entre ellas (03-12-2026)

**Caso:** `FOCUSBRACKET-SERIE` (SA-2). **Estado:** motor implementado y probado en bytes + Unicorn; paquete 4.28 construido y revisado; prueba de
emulador al final de este informe. **Sin cámara real, sin flasheo, sin SWD.**

## 1. Causa: el 4.27 movía el enfoque, pero nadie pedía la segunda toma
El parche de Focus Bracket del 4.27 solo existía en `av-cam` (`scripts/g57/focus_bracket_patch.py`): su cueva `fb_paso`, enganchada en
`0x438C6F68` (`bl 0x438c6d30` de `Stage_EncodeJpeg_MainYC`), emite el paso de enfoque (`0x1D`) **después** de cada captura. Con un pulso del
disparador la cámara hace **una** captura y nadie pide la siguiente, así que el contador de esa cueva no pasa nunca de la primera toma. De ahí lo
observado en cámara con el 4.27 («3» + «Grueso»): una foto, y mantenerlo pulsado en disparo único tampoco repite.

El motor que falta está en `libObj` (proceso distinto: `av-cam` corre en la LIRO y no puede pedir capturas). La cadena de fábrica que sí las
pide es la del autodisparador, y está **toda en un solo objeto** del modelo (mismos campos para el tick y para el CMP):

| Pieza | Dirección | Evidencia |
|---|---|---|
| Manos del disparador → captura inmediata | `0x67DBF0` (manejador), dispara en `0x67DD50` y `0x67DD58` (`bl 0x67B4B0`) | bytes `fdf7aefb` / `fdf7aafb` en los dos sitios; `[+0x318]` (ocupado), `[+0xb2c]`/`[+0xb2d]` (listo), `[+0x19c]==2` (sin autodisparador) |
| Emisor de la captura | `0x67B4B0` | arma `ObjMsg(0x3100, 0x750a)` y la emite con `0x132374(this, 2, 0x424, …)`: **registra al propio objeto para el CMP** |
| CMP de la captura | `0x66DE44` | `0x449ee8(r1, 0x9502, …)`; éxito `0xf000` → `0x66DF10`: si `[+0x1b4]==1`, `[+0x1b8]=0` y **rearma el tick** en `0x66DF4E` (`bl 0x131F28`, bytes `c3f6ebf7`) con `(this, [+0x268], 0x5c, [+0x1a0])` |
| Tick del autodisparador | `0x67E234` (evento `0x5c`) | `[+0x1b8] += [+0x1a0]`; mientras `[+0x1bc] > [+0x1b8]` se rearma; al alcanzarlo **dispara** (`0x67E2F6`/`0x67E320` → `bl 0x67B4B0` y, con `[+0x1a4]` ≠ 0, espera el CMP para volver a empezar) |

Campos del objeto (VERIFICADO en bytes, g60 §1 y este informe): `+0x19c` modo, `+0x1a0` periodo del tick, `+0x1a4` REPEAT, `+0x1a8` drive a
restaurar, `+0x1b4` estado de la cuenta, `+0x1b8` acumulado, `+0x1bc` retardo, `+0x1c8` fase, `+0x268` tabla del temporizador del modelo.

**Consecuencia:** la serie completa (N tomas, una cada `[+0x1bc]` ms, sin PC en el bucle) es una propiedad de **datos** de ese objeto. Basta
armarlo al disparar y desarmarlo al llegar a N, que es lo que hace `scripts/g57/focus_bracket_serie.py`.

## 2. Arreglo
`scripts/g57/focus_bracket_serie.py` (nuevo, `libObj`) instala dos cuevas y tres ganchos, y no toca nada más:

- **`cueva_serie`** en `0x67DD50` y `0x67DD58`: lee «Focus Bracket» del Backup (id `0x107020E` en esta build, `blx 0xdd5f4`, la lectura nativa que
  usa el propio `libObj`). Con Off no hace nada. Si hay serie en curso (`celda+4 ≠ 0`) no la reinicia. Si no, deja REPEAT `+0x1a4`=1, estado
  `+0x1b4`=1, acumulado `+0x1b8`=0, retardo `+0x1bc`=600 ms, tick `+0x1a0`=100 ms, guarda N en la celda y **deja pasar el disparo original**
  (`b.w 0x67B4B0`): la primera toma sale al instante, como debe.
- **`cueva_toma`** en `0x66DF4E`: cuenta la toma; mientras queden tomas encadena el rearme de fábrica (`b.w 0x131F28`) y en la N-ésima **no
  rearma** (`pop {r5, pc}` → `0x66DF52`, el epílogo de fábrica) y restaura el objeto (REPEAT, estado, acumulado, retardo a 0; `+0x1c8` a 0; tick a
  100 ms) y la celda.
- **Hueco:** cuerpo de la función muerta `0x2648D8` (9 524 B), en `0x264ED8…0x2650D8`; g61 usa `0x2648D8…+0x500` y **no se solapan**. Celda en la
  cola de página del `.bss` (`0x10E2C20`: `+0` tomas hechas, `+4` N). No toca `C.eco` (`0x686DE6`/`0x686DFA`, 4 B), ni el `pp` de `libObj`
  (71 B), ni el `av-cam` del §7.
- **Espera del movimiento:** la orden `0x1D` la emite `av-cam` durante la codificación JPEG de la toma k, es decir **antes** de su CMP; la toma
  k+1 se pide `ESPERA_MS` (600 ms) después de ese CMP. El objetivo tiene esa ventana para terminar el paso y el siguiente movimiento no puede
  adelantarse a la toma siguiente. `ESPERA_MS` es un parámetro de diseño: medir el tiempo real del paso es `FOCUSSHIFT-UNIDADES`.

## 3. Pruebas (16 en verde)
`tests/g57/test_focus_bracket_serie.py` (bytes reales de `libObj` 3.21/4.25 —los tres sitios son idénticos en los dos, comprobado byte a byte):

- Sitios originales, cueva dentro de la función muerta, idempotencia y **exclusión**: sobre una imagen ya parcheada `apply_bytes` falla (mismo
  sitio que el intervalo de g61).
- Cueva sin referencias: barrido completo del fichero descartando las ramas de 32 b que entran en la cueva y las palabras con su dirección (el
  cuerpo de `0x2648D8` recibe 5 falsos positivos de una tabla con la palabra `04f414f0`; ninguno cae en la cueva).
- Ramas a destino absoluto decodificadas con Capstone (`0x67B4B0`, `0x131F28`, `0xDD5F4`).
- **Antes** (imagen original): `emular_pulsacion` ejecuta los dos bytes de fábrica del sitio de disparo y comprueba que el autodisparador queda
  **sin armar** (`+0x1b4`=0 ⇒ el CMP de fábrica no rearma) y la celda a cero ⇒ **una sola toma**. Es el fallo del 4.27 reproducido sobre los
  bytes reales.
- **Después**: N = 3/5/10/15/20/30 ⇒ el disparo pide la primera toma y hay exactamente **N−1 rearmes** y un `fin` en la N-ésima; el objeto queda
  restaurado y la celda a cero. Off y byte fuera de tabla: objeto intacto y el rearme de fábrica sigue igual. Segunda pulsación con serie en
  curso: no se reinicia. Las dos mitades cuadran (`focus_bracket_patch.emular`: N=3 ⇒ 2 tramas `0x1D`).

`python3 scripts/g57/focus_bracket_serie.py` → `OK`; `ruff check scripts/g57/ tests/g57/` sin avisos nuevos (los dos `I001` de
`focus_bracket_patch.py` son previos).

## 4. Paquete y emulador
- Construido con `scripts/g57/construye_cfw428_fb.py build/cfw428-SA2 --version 4.28 --funciones film,pp,exfine,nr,fb` (llama a las piezas de
  `build_cfw_film`, **sin modificarlo**) sobre la base `build/cfw425/firmware.tar`.
- `scripts/g57/revisa_paquete_fb.py`: ganchos y cueva presentes en el `libObj.so` que viaja en `nflasha15`, gancho de `av-cam` y su cueva
  presentes, y hashes de los miembros.
- NAND emulada: `scripts/g57/prepara_nand_fb.py` (escalera BIS con el paquete + sellado, para que la WBI no reanude la `/usr` del 4.25) y
  `scripts/g57/prueba_emulador_fb.py` (menú por teclas + OCR para «Focus Bracket = 3» y «Focus Br. paso = Grueso», un pulso del disparador y
  cuenta de capturas de la SD emulada y de tramas `0x1D` de la montura).

## 5. Límites
- Sin cámara: no se ha medido que un objetivo real acepte el paso `0x1D` en el modo de disparo ni cuánto tarda; `ESPERA_MS` = 600 ms y los
  valores 4/16/64 del paso siguen sin escala física (`FOCUSSHIFT-UNIDADES`).
- La serie se arma solo desde el **disparo inmediato** (autodisparador en «sin autodisparador», `+0x19c`=2). Con Drive en autodisparador o en
  ráfaga no se arma (esas rutas ya repiten por su cuenta) y `apply_bytes` es excluyente con el intervalómetro de g61.
- No se ha probado cancelar la serie a mitad (segundo pulso, apagado, cambio de ajuste): el gancho no reinicia una serie en curso y el camino de
  error de fábrica (`0x9502 ≠ 0xf000`) restaura el objeto por su cuenta.
- El objeto queda con `+0x1a0` = 100 ms (valor de arranque) después de la serie; si el usuario tenía un «Intervalo» de autodisparador propio,
  ese dato no se conserva.
