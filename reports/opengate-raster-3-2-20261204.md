# De-squeeze por raster 3:2 nativo (1440×960): hasta dónde llega de verdad (04-12-2026)

**Respuesta en una línea.** La vía del raster **se sostiene hasta el codificador** —el validador del raster acepta
1440×960, el control de la config lo acepta con alineación de 16, el selector devuelve el perfil 1 y su ctor escribe
1440×**960** en el descriptor, todo medido con el `av-cam` 3.21 real— y el firmware **arranca y no se queja** (ni en `klog`
ni en `dmesg`) con los cinco ganchos y las cinco cuevas escritos en la RAM del invitado por el `gdbstub`; pero **no se
sostiene completa**: la tabla de registros de formato de vídeo (`0x43b96e30`) indexa **por ancho** y con (1440, 960)
devuelve el registro de **1440×1080** (medido), y los dos eslabones que quedan —el escalador de vídeo y la cabecera del
flujo/MP4— sólo se ejecutan **grabando**, donde el emulador no llega. **No se entrega parche ni fila de menú**: el hueco
de ids de Backup de G56 está agotado (`0x107021B` es el último) y no se puede enseñar un clip 1440×960 sin cámara. Se
entrega el módulo reproducible (`scripts/gui/og_raster_patch.py`), **18 pruebas** y el protocolo exacto de la primera
prueba física (§7).

## 1. Qué se ha intentado, de verdad y en RAM

La única vía que quedaba abierta ([informe del 04-12](opengate-desqueeze-20261204.md) §3) era pedir el raster **3:2
nativo**: con la vía medida C2 + A1 el sensor lee **1727×800** (3:2 anamórfico, píxel 1,44) y el codificador lo estira a
1920×1080. Si la cadena pidiera **1440×960**, el escalado 1727×800 → 1440×960 da 0,833 en horizontal y 1,2 en vertical:
la misma relación 1,44 al revés ⇒ **píxel cuadrado** y clip 3:2, sin post.

Se ha hecho lo que pedía el encargo: **primero en RAM**, con el `gdbstub` de QEMU (`Qqemu.PhyMemMode:1`, paquetes `m`/`M`,
el mismo mecanismo que el `/dev/mem` del proyecto externo en la cámara), NAND **ya sellada** (`build/emu425/escalera/
escalera.nand`) y **sin escribir nada persistente**. Cada dirección tocada, con sus bytes de fábrica y los puestos, está
en `build/emu/R127/ram/sesion-raster.json` (`sitios`) y en la tabla de §2.

Los bytes que se escribieron son **los cinco ganchos y las cinco cuevas** del paquete de referencia más el raster:

| # | Qué | Dirección | De fábrica → puesto |
|---|---|---|---|
| C2 | modo de sensor (vía medida, ya en el paquete) | gancho `0x437937c2`, cueva `0x43fb8640` | `95f8b330` → `bl 0x43fb8640` |
| A1 | rama de aspecto 3:2 (vía medida, ya en el paquete) | gancho `0x4354ab06`, cueva `0x43fb8580` | `dfe803f0` → `b.w 0x43fb8580` |
| R1 | **el pedido de formato** 1920×1080 → 1440×960 | gancho `0x43612364` (`bl 0x43a7c8fa`), cueva `0x43fb8780` | `6af0c9f2` → `bl 0x43fb8780` |
| R2 | **el selector de perfil** `FUN_436124b8` (alto 960) | gancho `0x4361255c` (`cmp.w r3,#0x438`), cueva `0x43fb8240` | `b3f5876f` → `bl 0x43fb8240` |
| R3 | **el ctor del perfil 1** (alto del descriptor) | gancho `0x43a7bfba` (`mov.w r3,#0x438`), cueva `0x43fb8260` | `4ff48763` → `bl 0x43fb8260` |

Son 13 tramos / 456 B. R1/R2/R3 son nuevos (módulo `scripts/gui/og_raster_patch.py`); C2/A1 son
`og_avcam_patch.apply_bytes`, que ya va en el paquete. **Con el ajuste «OpenGate» en Off, R1 no reescribe nada** (lo
prueba `test_pedido_1080p_intacto_con_el_ajuste_en_off`) y R2/R3 no se alcanzan nunca con 1440×960, así que el
comportamiento es el de fábrica byte a byte.

## 2. Lo medido con el `av-cam` real (Unicorn): el codificador **sí** acepta el 3:2

`tests/test_opengate_raster.py` (**18** pruebas, `pytest -q` → 18 passed) ejecuta el código del firmware, no una maqueta:

| Qué | Función / dirección | Resultado medido |
|---|---|---|
| Validador del raster | `FUN_4391c540` | **acepta** salida 1440×960 con entrada 1440×960 (y a 24/25/30); la rama «no 1920» exige salida == entrada (`0x4391c59c`/`0x4391c5b8`), que es exactamente lo que deja R1; con entrada 1920×1080 **rechaza** (y lo dice por el log) |
| Config del codificador | `0x4391cf80` | **acepta** lienzo 1440×960 con imagen 1440×960 y flag `[+0x84]`=0 (**alineación de 16**); también 1472×960 con imagen 1440. Con flag pidiendo 64 **rechaza** el 1440 → no hay que tocar nada: el perfil 1 es el mismo que usa AVCHD 1440×1080, que de fábrica ya graba con 16 |
| Selector de perfil | `FUN_436124b8` | con el parche devuelve **perfil 1** para 1440×960 y conserva 1440×1080 (→1), 1920×1080 (→7), 1280×720 (→5), 640×480 (→3), 1440×1080i (→4); 1440×720 y 1620×1080 siguen siendo error |
| Ctor del perfil 1 | `0x43a7bf56` | descriptor **1440×960** cuando la petición es de 960; **1440×1080** cuando la petición es de 1080 (AVCHD intacto) y también de fábrica |
| El pedido | cueva R1 | reescribe a 1440×960 **sólo** con (1920,1080) y el ajuste en On; con Off, o con 1280×720 / 640×480 / 1440×1080 / 1920×540, deja el bloque y devuelve r0–r3 intactos al callee (el `bl` de fábrica pasa un argumento en `[sp]`: la cueva devuelve la pila a su sitio) |

En corto: **el tramo que se puede ejecutar sin cámara, se ejecuta y pasa**, y además simplifica la obra que contaba el
informe anterior: el validador y el control de la config **no** hay que tocarlos (§3 de aquel informe, puntos 2 y 3).

## 3. Lo medido en el emulador de máquina completa

`analysis/opengate/sesion_raster.py` → `build/emu/R127/ram/sesion-raster.json` y capturas `00-antes.png` …
`04-devuelto.png`. NAND sellada, SD emulada, `-gdb` por los `extra` del arnés (sin tocar `run.sh`).

| Paso | Medida |
|---|---|
| Arranque | `primer_dialogo_s` 16,3 · `arranque_s` 75,5 (acepta los diálogos de primera vez y llega a la pantalla de disparo) |
| Antes | ajuste `0x107021B` = `00`; modo de lectura `0x01`; petición `0x01`; pantalla no negra |
| Bytes puestos en RAM | los 13 tramos releídos **iguales** (`puesto_todo: true`) |
| Ajuste en On | `0x107021B` = `01` en la imagen del Backup en RAM (`0x82f541a5`, offset del id) |
| En foto, con todo puesto | modo `0x01` y petición `0x01`: **la guarda por modo de G125 sigue haciendo su trabajo** (el ajuste en On no toca el Live View de foto) |
| Pantalla | no negra, **pero no sirve como prueba de vida**: el framebuffer de esta máquina **no se refresca** en este estado (las **ocho** capturas de la sesión —antes, menú, con el parche, en vídeo, parado, menú con el parche y devuelto— dan el **mismo sha256**, `0d3f1cb2e290…`; y el `dlg.png` del arranque, `18af9470c568…`, es la única otra imagen que aparece, también en la sesión G125 sin estos parches). Así que no se usa como evidencia de «no cuelga» |
| MOVIE (20 muestras, 8 s) | petición `0x01` en todas: **el emulador no arranca el pipeline de vídeo**; el monitor de QEMU y el `gdbstub` siguen contestando (`video.viva: true`), la cámara vuelve al mismo estado al parar y no aparece ninguna queja en los registros |
| Parar MOVIE | modo y petición otra vez `0x01`; SD sin clips (`sd_ficheros` sólo los ficheros de índice) |
| Registros | `klog` y `dmesg`: 40 líneas nuevas, **ninguna** con `assert`/`BUG`/`wdt`/`ResourceManager`/`ZIMA`/`RC][ERROR`/canvas/Mojito/encoder (`avisos: []`) |
| Devolver a fábrica | los 13 tramos y el byte del ajuste releídos con sus valores originales (`devuelto: true`, `devuelto.backup: 00`) |

**Lo que este paso NO demuestra**: nada del raster, y tampoco «no cuelga» en el sentido fuerte. En el emulador la
grabación no existe (la petición de modo se queda en `0x01` también en modo película), así que **el raster 1440×960 no se
ejercita**; y como el framebuffer no se refresca, la pantalla no vale para ver si el `av-cam` sigue vivo. Lo que sí se
demuestra: los bytes **no rompen el arranque** (75,5 s, diálogos aceptados), **no cambian el modo de lectura ni la
petición en foto** (la guarda de G125 aguanta con el ajuste en On), **no producen ninguna queja** del firmware en `klog`
ni en `dmesg` (40 líneas nuevas, cero coincidencias de `assert`/`BUG`/`wdt`/`ResourceManager`/`ZIMA`/`RC][ERROR`) y la
escritura en RAM y su vuelta a fábrica son **fieles** (13 tramos releídos iguales, ajuste `00` al final). La primera
prueba del raster en marcha es, por fuerza, en la cámara (§7).

## 4. Dónde se rompe (y por qué no se entrega)

### 4.1 La tabla de registros de formato indexa por **ancho** — medido

`FUN_43694ef4(destino, ancho, alto)` busca en la tabla `0x43b96e30` (**9** registros de 0x14 B + uno por defecto en
`+0xa0`) y copia el registro: `{lienzo_w, lienzo_h, imagen_w, imagen_h, br1, 6, br2, 6, flag, 0}`. La comparación es
**sólo por ancho** (`0x43694f18`: `ldrh r2,[r3,r5]` / `0x43694f1a`: `cmp r2,r7`); el alto entra únicamente para separar
los SD (768/720 → 480/576). Medido en Unicorn con el binario real:

| Petición | Registro que devuelve |
|---|---|
| (1920, 1080) | 1920×1080 / 1920×1080, `6463/6464` |
| (1440, 1080) | **1472×1080 / 1440×1080**, `6413/6414` |
| **(1440, 960)** | **1472×1080 / 1440×1080**, `6413/6414` ← el 3:2 cae en la fila del 1440×1080 |
| (1280, 720) | 1280×720 / 1280×720, `6415` |
| (768, 480) | 768×480 / 720×480, `2876` |
| (960, 1440) o (0,0) | por defecto: `0×0`, `6463/6464` |

Es decir: **con 1440×960 la tabla devuelve 1080 de alto**. Añadir una fila no arregla nada (la búsqueda es por ancho:
seguiría entrando la primera fila de 1440); habría que **cambiar la clave** de la búsqueda —código— o reordenar y
partir el ancho 1440 en dos filas con una clave que hoy no existe. Quien consume el registro es un **método** (llamante
`0x43696464` → `0x43695840`, sin llamantes directos: va por tabla de métodos) que devuelve el par (ancho, alto) al
llamante; **no he podido cerrar qué capa es** (stream/muxer) porque sólo se ejecuta grabando.

### 4.2 El escalador de vídeo: la otra incógnita, con la dirección exacta

El serializador por unidad del escalador de vídeo (`0x43b6ef74`…`0x43b6f0cc`, paso 0x34) copia del objeto de origen
`[src+0x19e]`→`+0x30`, `[src+0x1a0]`→`+0x32`, `[src+0x1a4]`→`+0x34` y `[src+0x1a6]`→`+0x36` (destino x/y/w/h, en
unidades de croma: van con `lsls #1`), `[src+0x140/+0x142]`→`+0x1e/+0x20`, `[src+0x18/+0x19]`→`+0x24/+0x28`,
`[src+0x19c]`→`+0x2c`, `[src+0x1e4]`→`+0x39` y `[src+0x1ba]`→`+0x3a`. **El lienzo no está en este serializador**, y
`RcResize` exige que el ancho del lienzo sea múltiplo de **64** (`[RC][ERROR] canvas x %d (64 pixels alignment)`,
`0x43ce200a`): 1440 **no** lo es (1472 sí), así que si el lienzo del camino de vídeo se derivara del ancho pedido, el
módulo lo rechazaría. Ese es el punto que hay que ver en cámara y no se puede ver aquí.

### 4.3 La cabecera del flujo (SPS/MP4)

El SPS se emite a bits y no hay campo de aspecto (§4 del informe anterior); con 1440×960 no hace falta, porque el
tamaño ya es 3:2. Pero el SPS y la caja del MP4 los escribe el codificador/muxer **en marcha**, y el `av-cam` no tiene
watchdog documentado de ese lado: un raster que el encoder no acepte no se queda en «no graba», puede colgar la cámara.

### 4.4 Y no hay id para una fila nueva

`cfw_ajustes.ID_LIBRES` está agotado; `0x107021B` (OpenGate) es **el último** libre del hueco de G56, y `0x107021C…F` son
ids de Picture Profile. Una fila «Desqueeze» nueva exigiría repetir el barrido de G56 sobre el `backup_flash` del 4.28.
La alternativa sería meter el raster en la fila «OpenGate» como tercera opción (`Off/On/On 3:2`), pero eso cambia la
semántica de una fila **medida en cámara** y la somete a un raster sin verificar.

## 5. ¿Se entrega? No, y por qué

El criterio del encargo era objetivo: *se integra si la config se acepta, no hay cuelgue, el raster llega y el SPS es
coherente con 3:2*. Los tres primeros se han comprobado (§2 y §3); el cuarto **no se puede** sin cámara, y §4.1 dice que
además hay una pieza que devuelve 1080 de alto. Entregar un `On` que pueda colgar la grabación (y sin poder demostrar
que graba 3:2) es exactamente lo que el encargo prohíbe. Por eso:

- `scripts/gui/og_raster_patch.py` **no lo llama ninguna build** (`build_cfw_film.py` sigue construyendo sólo
  film,pp,exfine,nr,fb,og,minss): el paquete `--funciones og` de hoy no cambia ni un byte;
- no se añade fila de menú (§4.4);
- el módulo se queda con su `apply_bytes()` idempotente, sus huecos comprobados (`0x43fb8780`, `0x43fb8240`,
  `0x43fb8260`: ceros en el binario de fábrica y fuera de lo que reclaman Film/FB/ISO/NR/OG/Min.SS/LUT) y el aviso
  `solapes_con_g113()` por si alguien revive la vía «B» de G113, que usa el tramo `0x43fb8480…0x43fb8580`.

## 6. El tamaño real de la obra que falta

Ya no es «dos funciones nuevas»: con el raster **pedido y aceptado por el codificador**, lo que falta es más corto y
está localizado:

| # | Pieza | Tipo | Dónde | Coste |
|---|---|---|---|---|
| 1 | Cambiar la clave de la tabla de registros de formato (hoy por ancho) para que (1440,960) tenga fila propia | **código** + fila | `FUN_43694ef4` (`0x43694f14`…`0x43694f6a`), tabla `0x43b96e30` | cueva + fila; verificable por bytes, **no** verificable sin grabar |
| 2 | Confirmar que el escalador de vídeo produce 1440×960 (lienzo 1472 o 1920) y no lo rechaza | configuración del pipeline | `0x43b6f040`/`0x43b6ef74`, `RcResize` `0x43948476` (`canvas x` a 64) | **sólo cámara** (el emulador no tiene pipeline) |
| 3 | Confirmar SPS/MP4 a 1440×960 y que el encoder arranca | **cámara** | — | primera grabación; si falla, no hay diagnóstico del lado `ExCodecEncMp4` (G112 §6) |
| 4 | Fila de menú, si 1–3 salen bien | id de Backup | barrido G56 sobre el `backup_flash` 4.28 | una sesión de barrido (`scripts/gui/og_backup_id.py`) |
| 5 | Si 2 falla por el 1440/64: lienzo 1472×960 con imagen 1440 (ya aceptado por el control del codificador, prueba `test_el_codificador_acepta_lienzo_1472_con_imagen_1440`) | configuración | `[cfg+0x74]/[0x78]` vs `[0x7c]/[0x80]` | depende de 2 |

## 7. Protocolo exacto de la primera prueba física (cuando el usuario lo autorice)

1. **Sin paquete, si se puede**: lo más barato es escribir los 13 tramos (456 B) y el byte del ajuste en la **RAM** de la
   cámara con el stub de `/dev/mem` que ya usó el proyecto externo, con la cámara arrancada y el ajuste en On. Es el
   mismo guion que `sesion_raster.py`, cambiando `c.memoria`/`g.escribe` por `/dev/mem` y los `va + 0x40000000`.
2. **Grabar un clip** de 5 s en 1080p30 con OpenGate On.
3. **Mirar, en este orden**: (a) si graba y el fichero decodifica; (b) `ffprobe` del clip → **1440×960** o 1920×1080;
   (c) si sale 1920×1080, ¿la imagen es 3:2 con píxel cuadrado, 3:2 estirada, o 16:9? Eso separa los tres modos de fallo
   (tabla §4.1, escalador §4.2, codificador).
4. **Si la cámara se cuelga**: quitar batería; no queda nada escrito (todo era RAM).
5. **No** repetir con la fila en el menú hasta que (b) diga 1440×960.

## 8. Evidencia

- Bytes y cuevas: `scripts/gui/og_raster_patch.py` (`sitios()`, `cuevas()`, `tamano_cuevas()`, `apply_bytes()`).
- Pruebas: `tests/test_opengate_raster.py` (**18**: ids/bytes, validador ×4, config del codificador ×4, selector ×2,
  pedido ×3, ctor ×2, tabla de formatos ×1, solapes/cuevas) — `pytest -q` → 18 passed.
- Emulador (RAM, gdbstub): `analysis/opengate/sesion_raster.py`, `build/emu/R127/ram/sesion-raster.json`,
  capturas `00-antes.png`, `00b-menu.png`, `01-on-foto.png`, `01b-on-foto.png`, `02-video.png`,
  `03-video-parado.png`, `04-devuelto.png`, `05-menu-on.png` (las ocho con el mismo sha256 en la última sesión: el
  framebuffer no se refresca, ver §3); log `build/emu/R127/sesion.log`.
- Tabla de registros de formato: `FUN_43694ef4` (búsqueda por ancho en `0x43694f18`), tabla `0x43b96e30` (9 registros de
  0x14 B, por defecto en `+0xa0`), consumidor `0x43695840`/`0x43696464`.
- Escalador de vídeo: serializador `0x43b6ef74`…`0x43b6f0cc`; `RcResize` `0x43948476`, mensaje `0x43ce200a`.
- Validador del raster: `FUN_4391c540`; config del codificador `0x4391cf80`; ctor del perfil 1 `0x43a7bf56` (alto en
  `+0x10`, ancho en `+0x12`); tabla de perfiles (TBH) `0x43613290` con 53 entradas.
- Vía medida previa: [informe C2+A1](opengate-menu-c2a1-20261204.md) y [barrido de las tres vías](opengate-desqueeze-20261204.md).

## 9. El paquete de hoy no cambia (verificación por bytes)

`og_raster_patch` **no entra en la build**, así que el paquete `--funciones og` de referencia tiene que seguir siendo
byte a byte el que produce el comando documentado. Comprobado en esta sesión:

```
scripts/gui/verifica_cfw428.py build/cfw428-og-final/firmware.tar build/cfw425/firmware.tar \
        --funciones film,pp,exfine,nr,fb,og --reconstruye \
        --dat build/cfw428-og-final/package-4.28/firmware_packed.dat --json build/emu/R127/verifica-og.json
→ todo_ok: true   (ningún campo en false)
```

| Comprobación | Resultado |
|---|---|
| `av-cam` del paquete == pipeline del comando | `avcam.pipeline_igual_al_comando: true`, `avcam.bytes_en_el_paquete: true` |
| `av-cam` cambiado vs 4.27 | **243 B**, `avcam.sin_solapes: true`, `avcam.solapes: []` |
| cuevas en `ZONA_G18` | `avcam.cuevas_en_zona_g18: true`, `avcam.opengate_cuevas_en_zona_g18: true`, `avcam.opengate_sin_solape: true` |
| OpenGate en el paquete | `avcam.opengate_sitios: {0x4354ab06: parcheado, 0x437937c2: parcheado}`, las dos cuevas `0x43fb8580`/`0x43fb8640` escritas |
| reconstrucción de `/usr` | 32 ficheros, `reconstruye.distintos: []` |
| `.dat` del paquete | `69c980a2…2fef15`, `igual_al_tar: true`, 106 miembros |

Regresión del área: `pytest -q` sobre `tests/test_opengate_raster.py`, `tests/test_opengate_desqueeze.py`,
`tests/test_opengate_menu.py`, `tests/test_g113_opengate.py`, `tests/test_imagen_conjunta_avcam.py`,
`tests/gui/test_min_ss_patch.py`, `tests/lut/test_grano_avcam.py`, `tests/emu/test_camara.py` → **131 pasan, 1 omitida**;
`ruff check` limpio en los tres ficheros nuevos.

