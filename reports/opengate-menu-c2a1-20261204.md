# OpenGate seleccionable en el menú del CFW: la vía medida C2 + A1 (04-12-2026)

**Estado: implementado en el paquete y verificado por bytes; con guarda por modo (sólo vídeo de la familia medida); el efecto
(modo de lectura del sensor) demostrado en el emulador escribiendo la RAM de la cámara emulada, y la guarda demostrada en el
emulador (en foto se queda como de fábrica); la grabación real, el desqueeze y el campo ganado no se han medido y no se pueden
medir sin cámara.** Todo vive dentro de la cámara (menú y ajuste en el `.dat`, byte en la NVRAM): no hay fichero en la SD, ni
PC, ni telnet (§2.2). Se entrega la vía que el proyecto externo `nathan-real/sony-a6000-open-gate` **probó en la cámara**
(C2 + A1); la vía «B» (ventana de 1996×1324 en 24p) **no se entrega**: allí congela el live view.

## 1. Qué hace el ajuste

Fila **«OpenGate»** con `Off` / `On` en la carpeta **«CFW»** de Ajustes personalizados. Guarda **1 B** en el Backup, en el id
`0x107021B`. Con `On`, `av-cam`:

| Cambio | Dirección | De fábrica | Con OpenGate | Qué consigue |
|---|---|---|---|---|
| **A1** — rama de aspecto | tabla del `tbb` de `0x4354ab06`, entrada 0 en `0x4354ab0a` | `0x21` (cuerpo `0x4354ab4c`, 16:9) | cuerpo `0x4354ab40` (el del 3:2) | que la salida 16:9 use el recorte 3:2 |
| **C2** — modo de sensor | lectura del byte de anulación de Sony `0x43e95a03` en `0x437937c2` | el byte (0) | **3** | que el sensor lea en el modo `0x03` (`2000×800`, altura 3:2 completa, binning 5) |

Medido **en la cámara** por el proyecto externo (mismo `av-cam.bin` 3.21, SHA-256 `b60c845c…e56bb9`, el de este repo):
A1 sola deja 1996×1122 en 1686×1124; C2 sola da 1727×675; **las dos dan 1727×800, 3:2**, y se grabó un clip de
**1920×1080 a 29,97p** (270/270 cuadros, ~48 Mb/s) que decodifica. La imagen sale **comprimida en horizontal**: en post se
descomprime a **~1620×1080**. El campo ganado (~18 %) y la nitidez **no** se midieron allí, y aquí tampoco.

**No se toca el codificador**: la salida sigue siendo 1920×1080. Eso es lo que hace esta vía barata: no hay raster nuevo, ni
perfil, ni búfer que ajustar (frente a la vía de G113, que pedía `1440×960` y movía el alto de camcore).

## 2. Cómo se hace seleccionable (y en Off queda como de fábrica)

Los dos bytes están en `rodata`/`.text`, así que no se pueden escribir «a veces». Se convierten en **dos ganchos a cuevas de
`ZONA_G18`** que leen el byte del ajuste con `Backup_read` (`0x435613b0`, el mismo que usa av-cam al arrancar para EFCS):

| Gancho | Bytes | Destino | Tamaño |
|---|---|---|---|
| `0x4354ab06` (`tbb [pc, r3]` del aspecto) | `df e8 03 f0` → `b.w 0x43fb8580` | cueva A1 | 164 B |
| `0x437937c2` (`ldrb.w r3,[r5,#0xb3]`) | `95 f8 b3 30` → `bl 0x43fb8640` | cueva C2 | 100 B |

- **Cueva A1** despacha los seis casos del `tbb` a sus cuerpos originales (`0x4354ab4c`, `5c`, `40`, `6a`, `7c`, `8e`) y sólo
  cambia el caso 0: con el ajuste en `On` va al cuerpo del 3:2, con `Off` al de 16:9. Los seis cuerpos fijan ellos mismos
  r0–r3 y lr, así que la cueva puede destruirlos (el `tbb` original tampoco conservaba nada). Los saltos son `movw/movt`+`bx`,
  sin ambigüedad de codificación.
- **Cueva C2** lee el byte de anulación como Sony y, con el ajuste en `On` **y la cámara en un modo de vídeo de la familia
  medida**, devuelve 3 en `r3`; la celda `0x43e95a03` del firmware **sigue valiendo 0** (no se escribe nada en ella). Antes
  de anular nada lee la petición de modo de Sony (`DAT_43e994d0`); la guarda se explica en §2.1.
- Las dos cuevas viven en `ZONA_G18` (`0x43fb8580` y `0x43fb8640`), por encima de Film (≤ `0x43fb8150`), ISO (`0x43fb8280`…),
  NR (`0x43fb8380`…`0x43fb8480`) y Focus Bracket (`0x43fb8160`…`0x43fb8240`), y por debajo de la LUT (`0x43fb8800`). Cero
  solapes, comprobado por el verificador (§4).
- **Off = fábrica**: el gancho de A1 despacha al cuerpo original y el de C2 devuelve el byte tal cual. Eso está medido en
  Unicorn sobre los bytes reales (§3), no en la cámara.

### 2.1 La guarda: sólo en vídeo, y sólo en la familia medida

El `str r3,[r7]` de después del gancho escribe en `DAT_43e994d0`, la **petición de modo** que `0x4380f440` acaba de copiar
de `DAT_43eea2e4` (0x44 B; `docs/capture/imx210-video-readout.md`, «Sesión 3», VERIFICADO). Su byte 0 es el modo pedido, y
es justo lo que Sony anula cuando el byte de `0x43e95a03` no es 0. La cueva lo lee **antes** y sólo fuerza `0x03` si es de
la familia del 30p medido:

| Petición de modo | Qué es (tabla IMX210) | Con el ajuste en On |
|---|---|---|
| `0x05`, `0x10`, `0x18`, `0x1a` | vídeo 1080 a 59,94/50 Hz — **el 30p medido es `0x1a`** | sensor → **`0x03`** (1727×800) |
| `0x01`, `0x03` | Live View de foto (2000×570 / 2000×800) | **de fábrica** (el byte de Sony, 0) |
| `0x07`, `0x19` | «vídeo» con periodo de 48 Hz (24p) | **de fábrica** |
| cualquier otro | selector de foto / desconocido | **de fábrica** |

Por qué importa: sin la guarda, el ajuste en **On** cambiaba también el modo de lectura del Live View de **foto**
(`0x01` → `0x03`; medido en la sesión anterior del emulador, `build/emu/OG125/ram2/`). Con la guarda, en foto el modo se
queda en `0x01` y la imagen no cambia (medido: `build/emu/OG125/guarda2/sesion-guarda.json`, §5.3). En 24p la guarda
deja el modo de Sony: el periodo de 48 Hz de `0x07/0x19` es otro y no se ha medido con OpenGate; se prefiere no tocarlo.
Si el usuario graba en un modo no soportado, **no pasa nada**: la cámara se comporta como de fábrica.

### 2.2 Todo dentro de la cámara: qué hay que instalar (sólo el paquete)

La regla nueva (04-12-2026) es que la función viva **dentro de la cámara**: ni fichero en la SD, ni PC, ni telnet, ni script que
lanzar. OpenGate la cumple sin nada especial:

| Pieza | Dónde vive | Qué hace |
|---|---|---|
| Nodo y página del menú | `lib/CautionConfig.so` + `lib/viewUnified2.so` (dentro del `.dat`) | la fila «OpenGate» en la carpeta «CFW» de Ajustes personalizados |
| Texto «OpenGate» (y «CFW») | `share/app/string_*.uxc`, 25 idiomas (dentro del `.dat`) | las etiquetas |
| Descriptor de la fila | `pid_space` clona el **nativo «solo respaldo» `0x55`** (hay 54 en el firmware): sin modelo y sin código propio | la UI escribe el índice de la opción (1 B) en el id de Backup |
| Persistencia | la **NVRAM** de Sony: el Backup se guarda con el resto de ajustes al apagar | el byte `0x107021B` |
| Efecto | `av-cam` (dentro del `.dat`), cuevas de `ZONA_G18` | lee el byte con `Backup_read` (`0x435613b0`) y anula el modo de lectura |

No hay ninguna dependencia externa: ni el userland que lee `.cube` de la SD (`build_pp_menu.SD_USERLAND` está en `False` por
construcción), ni una app, ni un fichero que copiar. Lo único que se hace una vez es **instalar el paquete**; después todo se
enciende y se apaga con la cámara. En el emulador, el stub de GDB de QEMU es la herramienta de **desarrollo** que hace de
`/dev/mem` (no hay shell en la NAND sellada); no es algo que la cámara necesite ni que vaya en el `.dat`.

Comprobado además sobre el `/usr` construido (`build/cfw428-og/files`): la etiqueta **«OpenGate» aparece en los 25
`share/app/string_*.uxc`** (p. ej. `string_english.uxc`) y «CFW» en los mismos; los `.so` la referencian por id, sin literal
(el texto va en los `.uxc`, como todos los del menú).

Tres pruebas lo fijan: `test_la_fila_es_un_descriptor_nativo_solo_respaldo`,
`test_el_parche_solo_lee_el_backup` (un único `bl`, a `Backup_read`) y
`test_el_modulo_del_parche_no_toca_ficheros_ni_procesos` (§6).

## 3. Id de Backup: `0x107021B` (barrido G56 §2)

El hueco de g56 está agotado: `ID_LIBRES` (10), `ID_LIBRES_2` (2) y `0x107021A` (Grano, G123) están tomados. Barrido nuevo con
`scripts/gui/og_backup_id.py` sobre el `Backup.bin` de la cámara (`build/g57-f2/ajuste/Backup.bin`, 852 647 B, 16 102
propiedades) y sobre los dos `/usr` completos (3.21 y 4.25) más `av-cam.bin`:

| id | 1 B = 0 en el volcado | literales de 32 bits | id de PP | ¿sirve? |
|---|---|---|---|---|
| **`0x107021B`** | **sí** | **0** | **no** | **sí** |
| `0x107021C`…`0x107021F` | — | 0 | **sí** | no: son ids de Picture Profile |
| `0x1070220` | — | 4 (tres `.uxc` y `av-cam` `0x2d68a4`) | no | no |
| `0x1070221`…`0x1070225` | — | 1–2 (`av-cam`, iconos) | no | no |
| `0x1070226`+ | — | 0–1 | **sí** | no |

Hallazgo de paso: **el espacio de ids de PP llega hasta `0x107021C`–`0x107021F`**, cosa que no se sabía (G107 sólo había
comprobado los 341 de `analysis/gui/isp/pp_ids.json`, y estos están fuera de esa lista pero siguen siendo de PP).
Segunda comprobación, independiente: en el `Backup` de la **cámara emulada** (NAND sellada, `build/emu/OG125/sellada/`)
`0x107021B` y `0x107021A` devuelven **1 B = `00`**.

### 3.1 Persistencia: lo que dice el id y lo que no se pudo demostrar

El id es un **registro real del Backup**: está en el volcado de la cámara (`build/g57-f2/ajuste/Backup.bin`, 16 102
propiedades) con 1 B y valor 0, y con el mismo tamaño en los cuatro volcados de fechas distintas. Persistir, lo que se dice
persistir, lo hace el **servicio de Backup de Sony**: la fila es el descriptor nativo «solo respaldo» (`0x55`), así que la UI
escribe el índice por el mismo camino que los demás ajustes `g56` (Bulb Timer, LUT, Focus Bracket…) y el apagado normal
guarda la NVRAM. Ese camino **no se ha podido probar en el emulador** con este id, porque la NAND con nuestro `/usr` no
arranca (§5.1).

Lo que sí se probó —y salió **negativo**, que es informativo—: escribir el byte a mano en la imagen del Backup de la RAM
(`0x82f541a5`), como hace el stub del emulador, **no** persiste. Sesión `analysis/opengate/sesion_persistencia.py`
(`build/emu/OG125/persistencia/sesion-persistencia.json`): de fábrica `00`, tras la escritura `01` en RAM, apagado normal
con la palanca (`apagado: true`, 51 s, `dmesg` sin errores) y, tras arrancar, otra vez **`00`**. Es decir, el apagado **no**
vuelca la imagen de RAM tal cual: guarda sólo lo que el servicio ha marcado. Por eso el negativo **no** desmiente el camino
de la UI (que sí marca), pero tampoco lo confirma: la persistencia de `0x107021B` queda como **primera comprobación física**
obligatoria, igual que se hizo en su día con los otros ids de `g56`.

## 4. Build y verificación por bytes

```
$P scripts/gui/build_cfw_film.py build/cfw428-og --version 4.28 --funciones film,pp,exfine,nr,fb,og --iconos --serie-fb
$P scripts/gui/reempaqueta_cfw.py build/cfw425/firmware.tar build/cfw428-og/pkg-4.28/firmware.tar build/cfw428-og-final 4.28
$P scripts/gui/verifica_cfw428.py build/cfw428-og-final/firmware.tar --funciones film,pp,exfine,nr,fb,og \
     --reconstruye --dat build/cfw428-og-final/package-4.28/firmware_packed.dat
```

| Pieza | SHA-256 |
|---|---|
| `build/cfw428-og/pkg-4.28/firmware.tar` (base 3.80) | `5fa2e045eff731c9d6ed8cf1937a9c2f14165dccb8ee60b6267ae89f3ebe4ad6` (con la guarda; `.dat` intermedio `725eb331…`) |
| `build/cfw428-og-final/firmware.tar` (reempaquetado sobre el 4.27) | `7afeb7567da54feff3b09722b1eae17640476282eef3cad0bc821a0c4a6daf46` |
| `build/cfw428-og-final/package-4.28/firmware_packed.dat` | `69c980a2734b8c12f5d1c143f44e6cb87da99a2c49247ad7ef045a012b2fef15` |

`verifica_cfw428` con `--funciones …,og` y `--reconstruye`: **`todo_ok`, cero fallos**. Lo que comprueba de este cambio:

- `avcam.opengate_sitios` = los dos ganchos `parcheado`; `avcam.opengate_cuevas` = las dos cuevas `escrita`;
  `avcam.opengate_coherente`, `…cuevas_en_zona_g18` y `…sin_solape` (con Film, NR y las dos de Focus Bracket) **true**;
- `avcam.pipeline_igual_al_comando` y `avcam.bytes_en_el_paquete`: el `av-cam` del paquete es exactamente el del comando;
- `avcam.sin_solapes` ahora incluye el conjunto de bytes del OpenGate en la comprobación de solapes (antes no lo miraba);
- `miembros_previstos` = `nflasha3`, `nflasha15` y `part_image.sum`; `sumas_ok`; `libObj.serie`; `uxc.ok`;
  `usr.solo_lo_previsto`; `reconstruye.iguales`; `dat.igual_al_tar`.

La fila del menú sólo entra con `--funciones og` (sin `og`, `menu_film` no la escribe y una prueba lo fija). La **entrega
integrada del 4.28** ya la lleva: `build/cfw428-final/firmware.tar` (`6a51f43c…`, `.dat` `b49045a6…`, 04-12 10:19) verifica
con `--funciones film,pp,exfine,nr,fb,og` en **`todo_ok`** y `avcam.opengate_esperado: sí`, ganchos `parcheado` y cuevas
`escrita` (`build/cfw428-final/verifica.json`); es el paquete que se instala con OpenGate dentro.

### 4.1 ¿Se puede evitar el desqueeze dentro de la cámara?

**No con este firmware.** El clip sale 1920×1080 con la imagen comprimida en horizontal, y las tres vías que lo evitarían
están cerradas por bytes:

- **Sacar un raster 3:2** (p. ej. 1620×1080): el validador del codificador `FUN_4391c540` sólo admite anchos de entrada
  `{640, 800, 1280, 1440, 1920}` (`0x4391c562`…`0x4391c57e`: `cmp #0x280`, `#0x320`, `#0x500`, `#0x5a0`, `#0x780`) y, si el
  ancho es 1920, el alto **tiene** que ser 1080 o 540 (`0x4391c596` → `0x4391c5ce`: `cmp #0x21c` / `#0x438`). La
  configuración se elige además por coincidencia exacta de (ancho, alto) contra cinco rasters (G112 §2.3). 1620 no está en
  la lista.
- **Un raster 3:2 de la tabla de formatos**: la tabla de descriptores de `0x43b96e30` tiene 1920×1080, 1600×1080,
  1472×1080, 1440×1080, 1280×720, 768×480, 720×480…, **ninguno 3:2**.
- **Bandera anamórfica en el flujo**: `libObj` tiene el vocabulario (`MOVIE_ASPECT_3_2`, `MOVREC … ASPECT(2:3_2)`), pero la
  orden de formato de vídeo `0x750e` sólo lleva 16:9/4:3/15:9 y `libmpr` no tiene parámetro de *squeeze*
  (`PARAMID_SQUEEZE_ASPECT_*` no existe; G112 §2.2). No hay dónde decirle al reproductor «esto es 1,21:1».

Así que el desqueeze **queda en post** (a ~1620×1080, el 3:2 que se buscaba) y así hay que decirlo en la fila de
pendientes. En la cámara el clip se ve **comprimido en horizontal** (la gente sale más estrecha) en el live view, en la
reproducción y por HDMI; la cámara no avisa ni etiqueta nada. Lo que sí se nota al grabar es el **más campo por arriba y
por abajo**: el encuadre es el 3:2, no el 16:9.

## 5. Emulador: lo que se ha demostrado y lo que no

### 5.1 Lo que no se pudo: montar el paquete

`completa.py nand` con nuestro `.dat` produce una NAND que **no llega a live view**: el cargador reanuda el WBI del volcado
(`LD3: Load Image WBI1 MODE#11 (RMEM lost): 1164 sections, 0xa4fc000 bytes`) y la pantalla se queda negra; una NAND sellada
para *otro* `/usr` no sirve. Volver a sellar es justo lo que está bloqueado desde las 22:45 (escalera BIS: `"sellada": false`)
y no se ha gastado emulador en ello. Consecuencia: **la fila del menú no se ha visto en el emulador**; se sostiene con los
bytes del paquete (§4), el descriptor «solo respaldo» de g56 (ya medido en el emulador para otros ajustes), el id demostrado
(§3) y la prueba Unicorn del ajuste (§6). El shell del invitado tampoco aparece en esta NAND (al reanudar el WBI la consola
del snapshot no es `ttyAM1`).

### 5.2 Lo que sí: el efecto, en RAM, sobre la cámara que corre

Con la NAND **sellada** (`build/emu425/escalera/escalera.nand`) se leen y escriben direcciones físicas por el **stub de GDB**
de QEMU (`-gdb`, `Qqemu.PhyMemMode:1`, paquetes `m`/`M`), que es el mismo mecanismo (escritura por `/dev/mem`) que el proyecto
externo usó en la cámara real. Guion: `analysis/opengate/sesion_ram.py`; datos: `build/emu/OG125/ram2/sesion-ram.json`.

| Medida | Antes | `On` | `Off` | Tras reinicio |
|---|---|---|---|---|
| imagen de `av-cam` en `0x83541000` | `0a0000ea 4f52494c` (es la del paquete) | — | — | — |
| ganchos `0x4354ab06` / `0x437937c2` | `dfe803f0` / `95f8b330` | `6df23b9d` / `24f01ddf` (los del paquete) | — | `dfe803f0` / `95f8b330` |
| cuevas `0x43fb8580` / `0x43fb8640` | ceros | escritas, releídas iguales | — | ceros |
| byte del ajuste (`0x107021B`, en RAM `0x82f541a5`) | `00` | **`01`** | `00` | `00` |
| **modo de lectura del sensor** (`[0x43e99210]` → `0x43e9baec`, valor en `0x43e9bb30`) | **`0x01`** | **`0x03`** | `0x03` | **`0x01`** |
| rectángulo (`0x43f7bed0`/`0x43f7bce0`) | 1728×570, recorte 1727×570 | igual | igual | igual |

Lectura: con el byte del ajuste a **1** —el que escribirá la fila del menú— el modo de lectura que publica `av-cam` pasa de
`0x01` (Live View de foto) a **`0x03`**, que es *el* modo del OpenGate (`2000×800`, 3:2 completo del sensor): el gancho C2
funciona sobre el código real. **Esta tabla es de la versión sin guarda**; con la guarda (§2.1) la foto se queda en `0x01`
(§5.3). Al devolver el byte a 0 la celda sigue en `0x03` **hasta el próximo cálculo del modo** (es
pegajosa: abrir y cerrar el menú no la recalcula) y vuelve a **`0x01`** tras apagar y encender, con los ganchos ya de fábrica.
`dmesg`: cero `assert`/`BUG`/`wdt`/`ResourceManager`. Todo el parche se devolvió a sus bytes originales al final (releído).

**Lo que el emulador no tiene es el camino de vídeo**: la tecla MOVIE (`r`) deja en la SD sólo el andamiaje
`PRIVATE/AVCHD/…` y `PRIVATE/M4ROOT/…`, sin clip; el rectángulo de recorte no se recalcula (1728×570 en los dos estados). Por
eso la geometría efectiva de vídeo (1727×800) es dato **del proyecto externo en la cámara**, no medido aquí.

### 5.3 La guarda, medida sobre la cámara que corre

Sesión: `analysis/opengate/sesion_guarda.py`; datos en `build/emu/OG125/guarda2/sesion-guarda.json` (capturas
`01-antes.png`…`04-on-video-parado.png`). Se parchea `av-cam` **en RAM** con los bytes del paquete y se pone el byte del
ajuste a 1 en la imagen del Backup (`0x82f541a5`), como hará la fila.

| Medida | De fábrica | Con el paquete + ajuste `On` |
|---|---|---|
| `DAT_43e994d0` (petición de modo, 0x44 B) | `01 00 00 00 bb b3 af 43 …` | `01 00 00 00 bb b3 af 43 …` (Sony no la toca) |
| modo de lectura publicado (`0x43e9bb30`) | **`0x01`** | **`0x01`** — la guarda lo deja como de fábrica (antes de la guarda, `0x03`) |
| ganchos / cuevas | fábrica / ceros | los cuatro trozos del paquete, releídos iguales (`puesto: true`) |
| byte del ajuste (`0x107021B`) | `00` | **`01`** |

La petición vale `0x01` (Live View de foto) y la guarda la reconoce como **no-vídeo**: el sensor sigue en modo `0x01`. Ese es
el cambio de comportamiento que se buscaba (antes, en foto, el ajuste en On cambiaba el modo de lectura). El intento de
grabación (tecla MOVIE) deja la petición en `0x01` y sólo el andamiaje en la SD: en el emulador no hay camino de vídeo, así
que la rama `0x1a → 0x03` se prueba en Unicorn (§6) y sobre el código real de `av-cam`, no en esta máquina.

## 6. Pruebas

`tests/test_opengate_menu.py` (15, Unicorn sobre los bytes reales de `av-cam.bin`):

- idempotencia y que el parche toca **sólo** los dos ganchos y las dos cuevas;
- **Off**: los seis índices del `tbb` van a sus seis cuerpos de fábrica y el byte de Sony se lee tal cual (0 y 7);
- **On**: el índice 0 (16:9) va al cuerpo del 3:2 (`0x4354ab40`), los otros cinco no cambian, y el modo de sensor pasa a **3**
  sin escribir la celda de Sony;
- **la guarda**: con la petición en `0x05/0x10/0x18/0x1a` → `3`; en foto (`0x01/0x03`), 24p (`0x07/0x19`) y valores raros →
  el byte de Sony, y un byte no nulo se respeta;
- **todo dentro de la cámara**: la fila es el descriptor nativo «solo respaldo» (`0x55`), sin el userland de la SD
  (`SD_USERLAND is False`), y la cueva sólo llama a `Backup_read` (un `bl`, a `0x435613b0`); el módulo del parche no abre
  ficheros ni lanza procesos;
- la imagen sin parchear no tiene cueva (regresión: si alguien revierte el gancho, la prueba cae);
- el id `0x107021B` pasa el barrido y los cinco siguientes **no**; las cuevas llevan `movw/movt` con ese id; la fila sólo
  aparece con `og`, y sus opciones son `Off`/`On` = 0/1.

`tests/test_g113_opengate.py` (8) sigue en verde contra `apply_fijo` —la vía `1440×960`—, que **no se construye**.

## 7. Lo que falta, y el riesgo

1. **En cámara**: que el clip salga 3:2 (1727×800 → 1920×1080), que el desqueeze a ~1620×1080 reconstruya el píxel cuadrado y
   cuánto campo se gana. Requiere instalar el paquete (autorización de flasheo) y un clip de prueba.
2. **Menú en emulador**: hace falta una NAND con nuestro `/usr` **sellada** (escalera BIS, hoy rota) o un arranque en frío que
   el cargador acepte.
3. **Foto y 24p**: con la guarda, el ajuste en `On` **no** toca el Live View de foto (la petición es `0x01`) ni el 24p
   (`0x07/0x19`); en el emulador la foto se queda en modo `0x01`. Lo que falta es ver que en vídeo la petición sea `0x1a` y
   el modo pase a `0x03`: eso sólo se puede ver grabando en la cámara (en el emulador no hay pipeline de vídeo).
4. **Riesgo de la fila**: es un id **no probado en cámara** (criterio negativo del barrido: sin literal) y la persistencia
   **no se ha podido demostrar en el emulador** (el apagado no vuelca la RAM tal cual; §3.1). El primer test físico debe
   comprobar que el byte **persiste** tras apagar y encender y que no pisa nada, como el resto de ajustes del CFW.

## 8. Límites

- No se ha instalado ni flasheado nada; la cámara no se ha tocado.
- La grabación real, el desqueeze y el campo ganado son datos **del proyecto externo** (una cámara, firmware 3.21, NTSC); este
  informe **no** los ha reproducido.
- El rectángulo 1728×570 del emulador es el del Live View, **no** el de vídeo (no hay pipeline de vídeo en el emulador).
- El barrido de ids es un criterio **negativo**: no descarta que un código alcance `0x107021B` como `base + índice`.
- La **persistencia** del byte no se ha demostrado en el emulador: un volcado directo en la imagen de RAM no persiste al
  apagar (§3.1). El camino de la UI (servicio de Backup) es el de los demás ajustes `g56`, pero con este id no se ha ejecutado.
- El **desqueeze** no se puede evitar dentro de la cámara (§4.1): el clip sale comprimido en horizontal.
- La vía «B» (altura completa 1996×1324 en 24p) **no se entrega**: el proyecto externo la documenta como congelación del live
  view con sólo +8 líneas.

## 9. Evidencia

- Bytes y cuevas: `scripts/gui/og_avcam_patch.py` (`sitios()`, `cuevas()`, `apply_bytes()`).
- Id: `scripts/gui/og_backup_id.py`, `scripts/cfw_ajustes.py` (`ID_OPEN_GATE`).
- Menú: `scripts/gui/build_cfw_film.py` (`menu_film(..., og=True)`), `tests/test_opengate_menu.py`.
- Verificación: `scripts/gui/verifica_cfw428.py` (`opengate_checks`, `--funciones`), `build/cfw428-og-final/verifica.json`.
- Emulador (efecto, sin guarda): `analysis/opengate/{arranque,sesion_ram,gdbmem,ram}.py`,
  `build/emu/OG125/ram2/sesion-ram.json` y capturas `build/emu/OG125/ram2/0*.png`.
- Emulador (guarda): `analysis/opengate/sesion_guarda.py`, `build/emu/OG125/guarda2/sesion-guarda.json` y capturas
  `01-antes.png`…`04-on-video-parado.png`.
- Emulador (persistencia): `analysis/opengate/sesion_persistencia.py`,
  `build/emu/OG125/persistencia/sesion-persistencia.json` y capturas `00-listo.png`…`02-tras-arranque.png`.
- Lectura de la NAND sellada: `build/emu/OG125/sellada/arranque.json`.
- Fuente de la vía: `nathan-real/sony-a6000-open-gate` (MIT), `FINDINGS.md` §1–§7 y `SAFETY.md`.
