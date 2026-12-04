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
- **Hashes del paquete** (03-12, `sha256sum` sobre los miembros del `.dat`):

  | Pieza | Bytes | sha256 |
  |---|---|---|
  | `firmware_packed.dat` | 172 501 144 | `903baba7be304534b89e60a951090fbcaea6901c3c2bcd1c3026b365ccdcd47b` |
  | `firmware.tar` | 171 682 816 | `d892cc95dcf6e96bccd7486edf26f1edc9282368145307f09c7de364a4f97219` |
  | `nflasha15` (`/usr`) | 85 992 448 | `ec59ec533b610f95531ffa117e6fc09f107fca16cb1cdca1032c7a266fce36df` |
  | `nflasha3` (av-cam, TPZL) | 11 505 152 | `ead6f2ef42b7e9ae5f62126a6fc08f16af2288fa86ee7b593599944f12888bee` |
  | `part_image.sum` | 378 | `1493c992982598207d611fd8e1cf5fa207a85d8e0298eb53a1d70938e84baf90` |
  | `lib/libObj.so` | 18 127 472 | `712435517d02ed4899f1b6664ee5a44e8ed98cf69523dec1921b13753644d361` |
  | `av-cam.bin` | 11 427 236 | `f30036544aa132f9092bf375c904d587b7cb910f9fb09e123fb1679811c72faa` |

- **Comprobado byte a byte en el `libObj` del PAQUETE** (`scripts/g57/revisa_paquete_fb.py` → `todo_ok: true`, `revisa-fb.json`): los dos sitios
  del disparo son `bl #0x264ed8` (`0x67dd50`, `0x67dd58`) y el del rearme `bl #0x264f5c` (`0x66df4e`); la cueva `0x264ed8` son 132 B con sha256
  `e99ccb3c815fce11a24faf73235a8da2ebb94516aad44e46292172a55d3083f6` y la `0x264f5c` 72 B con
  `e67a650fecd03ce5b2ba719098be19534c33e5895c10a6dd3b9f3a2b38168995`, **idénticas a lo que genera `focus_bracket_serie.piezas()`** y ajenas al
  `libObj` original (717 B distintos del 3.21 en total: estos 216 más los parches de PP/eco de la base). El `libObj.so` que viaja en `nflasha15`
  es exactamente el que dejó el constructor (`packet_igual_al_staged: true`). La **otra mitad**, `av-cam`, también byte a byte: cueva `0x43fb8160`
  (170 B, sha256 `9c606f30b73726101a6d218baa260047f8deb00f1211b3f18b8e4718ee3e469f`) y envoltorio `0x43fb8220` (16 B,
  `ee65235d56dfac975151d5c84c8f33116cea439ca9ae3ee794fe0dc14ce599c1`); dentro de la cueva se leen los dos ids del CFW
  (`movw r0,#0x20e` · `movt r0,#0x107` para «Focus Bracket» y `#0x20f`/`#0x107` para el paso), está la llamada que mueve el enfoque
  (`bl 0x43adb5e6`) y las tablas de opciones (N = 0/3/5/10/15/20/30 y paso = 4/16/64).
- `scripts/g57/revisa_paquete_fb.py`: ganchos y cueva presentes en el `libObj.so` que viaja en `nflasha15`, gancho de `av-cam` y su cueva
  presentes, y hashes de los miembros.
- NAND emulada: `scripts/g57/prepara_nand_fb.py` (escalera BIS con el paquete + sellado, para que la WBI no reanude la `/usr` del 4.25) y
  `scripts/g57/prueba_emulador_fb.py`, que **deja el ajuste como lo dejaría el menú**: escribe el índice de la opción (`3` → `01`, `Grueso` → `02`)
  en el `/setting/Backup.bin` **del volcado**, antes de `provision.sh`, comprobando que los dos ids son propiedades de 1 B a cero y rehaciendo el
  checksum `0x20` contra `Backup.suma`. Un solo arranque, un solo pulso del disparador, y cuenta de capturas de la SD emulada y de tramas `0x1D`
  de la montura (`harness.tramas_lente`).
- `scripts/g57/emulador_fb_todo.py encadena los dos pasos (cada uno toma el `bloqueo()` del arnés por separado, nunca anidado).
- **Paquete de la escalera** (`prepara_nand_fb.paquete_escalera`): el `.dat` del CFW se construye **sin WBI**, así que no lleva
  `0700_part_image/dev/nflasha5` (los `0x40000` B de cabecera `invl` que arrancan la escalera en el peldaño 0) ni el `DmmConfig.bin`
  corregido. Con el `.dat` tal cual, la emulada reanuda la WBI del 4.27 (`LD3: Load Image WBI1 MODE#11 (RMEM lost)`, 1,7 GB de secciones) y no
  llega a sellar en 17 min de reloj; por eso la escalera corre sobre el `firmware.tar` del 4.25 —la receta que ya selló
  (`build/emu425/escalera/escalera.json`) — con **solo tres miembros** sustituidos por los del 4.28 (`nflasha15`, `nflasha3` y
  `part_image.sum`) con `e25_27.tarball.rebuild`. Comprobado: el tar resultante tiene `nflasha15 0x5202400` (4.28), `nflasha16 0x38477ef`,
  `nflasha3 0xaf8e00` (4.28), `nflasha5 0x40000`, `nflasha7 0x32ba4f` y `DmmConfig.bin 97544 B`, igual que la escalera del 4.25.
- **Ajuste comprobado sobre el `Backup.bin` real de la cámara** (`/setting` del volcado `nand-20261020`, sin QEMU): los dos ids existen como
  propiedades de 1 B **a cero** (`0x107020E` entrada `0x135a6` → off `0x94198` = 0; `0x107020F` entrada `0x135ac` → off `0x94199` = 0) y el
  checksum guardado (`0x0579cfd6`) es exactamente `Backup.suma`, así que `fija_backup` no inventa nada: con «3» + «Grueso» deja `01`/`02` y
  cambia **3 B** (los dos valores y un byte de la suma, `0x0579cfd9`).

- **La escalera del paquete 4.28 sella** (2 de 2 intentos): `build/g57-f2/escalera.json` → `"sellada": true` con los cuatro arranques
  (`prof` `0x800523a4` → `prof` `0x800523ac` → `WBI0` `0x800523b4` → `SSBI Create Completed!`) y `nflasha5.bin` volcado. Con el `.dat` tal cual
  (sin WBI) la emulada se queda en `LD3 Load Image WBI1 MODE#11 (RMEM lost)` sin sellar (17 min con la CPU al 128 %), por eso se fusiona el tar.
- **La emulada arranca con el ajuste puesto**: `backup_en_camara = {'0x107020e': '01', '0x107020f': '02'}` en tres sesiones
  (`build/g57-f2/prueba.json`, `build/g57-f4/prueba.json`, `build/g57-f6/prueba.json`), así que el `/setting/Backup.bin` del volcado llega a la
  RAM de la cámara. También se cierra el aviso de área/fecha con «abajo» + «Intro» (`cierra_aviso`), con la pantalla de disparo verificada por OCR.
- **El paquete está bien montado** (Capstone sobre `build/cfw428-SA2/files/lib/libObj.so`, 18 127 472 B): ganchos `0x67DD50` = `e7f7c2f0` y
  `0x67DD58` = `e7f7bef0`, `0x66DF4E` = `f7f705f0`, y la cueva lee el id correcto (`0x264EE4: movw r0,#0x20e`, `0x264EE8: movt r0,#0x107`,
  `0x264EEE: blx 0xdd5f4`, `0x264EF8: cmp r0,#7`, celda `0x10E2C20`). No es un fallo de construcción.
- **Montura**: sin objetivo la emulada no emite **ninguna** trama (`run.sh` fija `-M sony-a6000` y el modelo arranca con la montura vacía,
  `lens=none`). Con `lens=ekit` (`maquina_con_objetivo`, que repite la cadena de `run.sh` porque no hay parámetro en el arnés) salen 16–42 tramas
  de handshake/keepalive (`first block 0x01`/`0x07`) y **ninguna `0x1D`**.
- **El aviso de área/fecha es el que tumbaba los pulsos** (medido en `build/g57-f8`): `disparo-1.png` OCR-ea «Ajustar area/fecha/hora · Cancelar <
  Seleccionar @ Intro», es decir `listo()` dejó la cámara **dentro** del aviso (no tiene botón naranja, así que `completa.dialogo()` no lo ve) y el
  disparador se fue en editar la fecha → 0 capturas. `cierra_aviso` ahora mira la pantalla en bucle (aviso → «abajo»+«Intro»; fin cuando ve `FINE`/`AWB`)
  y solo entonces se dispara. Con eso `dispara_fiable()` (arnés) ya tiene delante la pantalla de disparo.
- **La sonda de la DDR no concluye todavía**: se busca la firma de la cueva y un testigo del `libObj` original en los 1 GiB desde `0x80000000`
  (trozos de 4 MiB, como `dmesg`). La primera pasada miraba desde `0x0`, donde no está la DDR, y la segunda (en curso) quedó parada por el turno del
  QEMU. Es la medida que decide si la emulada corre el `/usr` del 4.28; queda pendiente de la sesión buena.
- **Lo que no se ha podido demostrar**: `capturas_nuevas` = 1 en dos sesiones y **0** en otras dos, y `tramas_1d` = 0 siempre. El disparador de
  la emulada no es fiable todavía (misma NAND, mismo ajuste, distinto resultado) y ninguna sesión ha pasado de una toma, así que la serie de N no
  se ha visto en el emulador. Pista independiente de SA-3 (03-12): una NAND **ya sellada** no arranca si se le inyectan `nflasha3`/`nflasha15`
  nuevos (`build/emu/ORQ/boot425`: 2 power-on, pantalla negra), así que mientras no se sepa qué código reanuda la WBI sellada no se puede afirmar
  que el emulador esté ejecutando el `libObj` del paquete. La carpeta «CFW» del menú tampoco se ha podido confirmar por OCR (`menu.png` sale
  ilegible y `abre_carpeta("CFW", pestanas=13)` no la encuentra).
- **Lo que sí queda listo para la cámara**: el `.dat` (hashes del §4) y la receta de la escalera; en cuanto el arnés permita montura y se
  confirme que la emulada corre el `/usr` del paquete, la misma prueba (`scripts/g57/prueba_emulador_fb.py`) da el PASS sin tocar nada más.

## 5. Límites
- Sin cámara: no se ha medido que un objetivo real acepte el paso `0x1D` en el modo de disparo ni cuánto tarda; `ESPERA_MS` = 600 ms y los
  valores 4/16/64 del paso siguen sin escala física (`FOCUSSHIFT-UNIDADES`).
- La serie se arma solo desde el **disparo inmediato** (autodisparador en «sin autodisparador», `+0x19c`=2). Con Drive en autodisparador o en
  ráfaga no se arma (esas rutas ya repiten por su cuenta) y `apply_bytes` es excluyente con el intervalómetro de g61.
- No se ha probado cancelar la serie a mitad (segundo pulso, apagado, cambio de ajuste): el gancho no reinicia una serie en curso y el camino de
  error de fábrica (`0x9502 ≠ 0xf000`) restaura el objeto por su cuenta.
- El objeto queda con `+0x1a0` = 100 ms (valor de arranque) después de la serie; si el usuario tenía un «Intervalo» de autodisparador propio,
  ese dato no se conserva.
