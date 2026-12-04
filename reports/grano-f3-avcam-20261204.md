# F3 — el grano dentro de `av-cam`: el motor, medido; el enganche, cerrado por bytes (04-12-2026)

**Qué se entrega.** El motor de textura por píxel, dentro de la cámara, que da **el mismo byte** que `textura.c` (el que se midió
sobre fotos reales en `reports/grano-f3-cadena-20261203.md` §1.2), con la intensidad de la fila «Grano», en el sitio y sin ficheros:
`scripts/lut/grano_avcam_patch.py` (426 B de cueva en `ZONA_G18`, 1 KB de tablas de trabajo en el montón, **0 B para la imagen**) y
`tests/lut/test_grano_avcam.py` (19 regresiones). Y, con la misma evidencia, **lo que no se puede entregar todavía**: el enganche.
El plan de F3 daba dos sitios por buenos y **los dos están cerrados por bytes** (§2): `film_patch.SITIOS_T` no es un bucle por píxel
y en `0x438C6F68` el YC no llega por puntero. Sin resolución verificada del plano Y, `apply_bytes` **no instala ningún gancho**.

## 1. El motor (lo que sí está)

`grano_y`/`grano_foto` en Thumb-2, `ZONA_G18` (tabla 0x43FB8800, cueva 0x43FB8804, celda 0x43FB8EC0), llamable como una función más
de `av-cam`:

| Entrada | Registros |
|---|---|
| `grano_foto` | `r0` = puntero al plano Y · `r1` = ancho · `r2` = alto · `r3` = paso de línea · `[sp]` = paso entre muestras Y (1 planar, 2 en 4:2:2 entrelazado) · `[sp+4]` = semilla (1 = la de `textura.c`) |

Qué hace, exactamente lo de `textura.c`: por píxel, `n = lowbias32(x&511, y&511, semilla) & 0xFF`,
`amp = grano·26·l·(255−l)/1625600`, `r = n % (2·amp+1) − amp`, `Y = clamp(Y + r)` (misma Δ que el gemelo de la SD suma a R, G y B:
ruido sobre la luma, croma intacto). La **intensidad sale del id de Backup de la fila** (`film_userland.ID_GRANO`, 0x107021A: índice
0…3 → 0/20/50/100, la tabla del menú), no de `/tmp/film_grano` (que `av-cam` no puede leer) y **sin tocar el blob**: el byte libre
`blob[10]` del traspaso no hace falta, porque el id de la fila ya existe y `Backup_read` es el mismo camino que usan Film, ISO y NR.

Tres detalles que hacen que quepa y que sea el mismo byte:

- **sin división por píxel**: el `% (2a+1)` del C se sustituye por un recíproco exacto por amplitud (`M(a) = 2^23//(2a+1)+1`,
  `q = (n·M)>>23`), **comprobado exhaustivamente** para los 256 valores de `n` y las 27 amplitudes posibles; y la envolvente usa
  `N/1625600 = (N·0x2949)>>34`, exacto en los 508 valores de N que produce una foto (§`test_la_division_...`);
- **hash por fila**: los 512 hashes de la fila se calculan una vez en una tabla de 512 B (el patrón es periódico de 512×512, como el
  `grano_tile` del C); así el bucle por píxel no lleva las tres constantes del hash;
- **cero memoria para la imagen**: el bucle escribe `[r4]` in situ; lo único que reserva es 1 KB de tablas, una vez, con el
  `malloc` del núcleo (`0x43561164`), guardado en la celda.

**Coste medido** (Unicorn, código real, fila de 6000 de ancho, 4 filas):

| Grano | Instrucciones | Por píxel | 24 MP a 1 GHz |
|---|---|---|---|
| Off (0) | 34 | — (sale antes) | 0 |
| 20 | 563 455 | 23,5 | 0,56 s |
| 50 | 584 463 | 24,4 | 0,58 s |
| 100 | 593 471 | 24,7 | 0,59 s |

Es el mismo orden que estimaba el traspaso (0,3-0,5 s) con algo más de instrucciones por píxel (24,7 frente a 10-15): aun así
0,59 s por foto de 24 MP **si el núcleo va a 1 GHz y sin contar memorias**; el número real hay que medirlo en la cámara (§8).

**Fidelidad**: `test_el_motor_da_el_mismo_byte_que_textura_py` compara el plano Y que deja el motor con `textura.aplica` sobre la
misma imagen en gris (R=G=B=Y, donde el gemelo de la SD suma la misma Δ a los tres canales) para grano 20/50/100 y para las dos
disposiciones de YC: **idéntico byte a byte**. `test_el_grano_no_aparece_en_negro_ni_en_blanco` fija los extremos (envolvente nula
en Y=0 y Y=255) y `test_grano_off_no_toca_un_byte_y_sale_por_la_puerta_de_atras` que con «Off» —o con un índice que la tabla no
conoce— el plano sale **igual** y la cueva gasta 34 instrucciones (no llega a recorrer la imagen).

## 2. Los dos sitios del plan, comprobados con bytes

### 2.1 `film_patch.SITIOS_T` no son un bucle por píxel

Los cuatro son `bl 0x43852f7c` dentro de la **construcción de la curva de tono de un fotograma**. Alrededor, lo que hay es la
escritura de los indicadores del objeto de tono y las llamadas que arman la tabla, no un recorrido de píxeles:

```
0x4385488c: ldrb.w r3, [sb, #0xe5]        ; indicador de la config
0x43854894: strb.w r3, [r4, #0xbe1]       ; be1
0x4385489c: strb.w r3, [r4, #0xbd5]       ; bd5
0x438548a0: add.w  r1, r4, #0xbe0
0x438548a4: ldrh.w r0, [r5, #0x166]
0x438548aa: bl     0x438536e0
0x438548ae: mov    r0, r4
0x438548b0: bl     0x43852f7c             ; <-- SITIOS_T[0]
```

y la imagen no pasa por ahí: la LUT 3D (0x654 B) y la rejilla de 96 nodos (`FUN_43853200`) se **entregan al hardware**
(`0x4381d2a0…0x4381d386`, los dos ganchos de `lut_patch`), y la aplicación del tono la hace el ISP. Un `bl` por píxel a una cueva
de 426 B con `push`/`pop` de 9 registros no es el sitio.

### 2.2 `0x438C6F68`: el YC va por handle, no por puntero

El mensaje de 0x54 B que se manda al motor JPEG lleva el **handle u16 en +0** y en **+4** el puntero del búfer de **salida**
(`ctx+0x4ecc`):

```
0x438c6ed0: ldr.w  r6, [r3, #0xc0]        ; r6 = handle del YC (u16) de ctx+0x4afa
0x438c6f0e: bl     0x437faf0c             ; construye el descriptor → r0 = handle
0x438c6f18: strh.w r0, [sp, #0x90]        ; mensaje +0 = handle
0x438c6f22: str    r3, [sp, #0x94]        ; mensaje +4 = ctx+0x4ecc (búfer del JPEG)
0x438c6f68: bl     0x438c6d30             ; <-- el gancho: envía el mensaje
0x438c6fae: bl     0x43ae827a             ; libera el handle
```

La dirección del plano vive dentro de un objeto de imagen que se construye y se destruye en
`FUN_437faf0c` → `FUN_437fae50` → `FUN_437fac18`, y sale de `FUN_43561604` (singleton → `[+0x14]` → **tabla virtual `+0x308`**,
elegida en ejecución). No hay ni un registro ni una celda del marco de `0x438c6f68` que la tenga: es la deuda **LUT-B** desde G71
(`docs/gui/g71-lut3d-formato-y-cube.md` §3) y no es un límite de tiempo ni de memoria.

Y no hay un bucle por píxel en la ruta de captura donde caer: barrido lineal de los 11,4 MB de `av-cam.bin` (5 005 494
instrucciones decodificadas con Capstone y `skipdata`) → 53 sitios de copia byte a byte agrupados en 8 zonas, **todos** `memmove`/
`memset`/`strlen` (p. ej. `0x43a23380`) o la construcción de parámetros del codificador (`0x438d83xx`).

**Conclusión**: el grano por software dentro de `av-cam` necesita, antes que el motor, **la dirección del plano Y**. Mientras no
esté, el motor se queda instalable pero **sin gancho**, y así lo comprueba `test_no_pone_ningun_gancho` (los cuatro `SITIOS_T` y
`0x438C6F68` conservan sus bytes de fábrica) y el verificador (`grano.sin_ganchos`).

### 2.3 Convergencia con el contrato de G125 (`film_patch.grano_paso`, SA-1)

SA-1 entregó en el mismo día (`e8af1865`) el otro lado del mismo puente: `film_patch.grano_paso(regs, px)` como **modelo** de una
rutina Thumb `grano` que `codigo(grano=True)` añade al final de la cueva de Film (172 B, entrada `0x43FB8090`), con convenio
`r0` = puntero a los tres u8 `[R,G,B]` del píxel, `r1` = x, `r2` = y, `r3` = intensidad, y `blob[10]` como intensidad
(`reports/grano-gancho-film-20261204.md`). Su contrato y el mío **coinciden en lo que falta**: un llamador por píxel que traiga la
dirección y las coordenadas (§2.1 y §2.2). No hay ninguno en la ruta de captura.

Y no son la misma textura, que importa porque la que se midió en cámara es una sola (`reports/grano-f3-cadena-20261203.md` §1.2).
Medido sobre un gris Y = 128 con intensidad 100:

| motor | valores distintos de Δ | rango | σ |
|---|---|---|---|
| `textura.c` (hash lowbias32 + `% (2a+1)`) = **este motor** | **53** | −26…+26 | 15,3 |
| contrato G125 (`amp` con signo `(x·7 + y·13 + (x>>1)) & 1`) | **2** | −25…+25 | 25,0 |

El signo binario no es grano de emulsión: es ruido de sal y pimienta de amplitud fija, con el doble de desviación y sin la
distribución que se midió sobre las fotos de la cámara. Por eso el motor que se instala aquí es el gemelo exacto de `textura.c`
(§1) y no el del contrato; el de SA-1 sigue siendo válido como *envoltorio* (puntero a RGB en su sitio) el día que haya quien lo
llame.

Sobre el canal de la intensidad, `blob[10]` exige que `films.c` (SA-5) escriba ese byte en el blob; el id de la fila
(`0x107021A`) ya lo escribe la UI y `Backup_read` es el camino que ya usan Film, ISO y NR, así que este motor lee el id y no toca el
blob.

## 3. Bytes del paquete y regresiones

- Ventana del parche: **0x43FB8800…0x43FB8EC4** (tabla de 4 B + 426 B de cueva + 4 B de celda), dentro de `ZONA_G18`
  (0x43FB7E80…0x43FB8EE0). No solapa con Film (0x43FB7E80…0x43FB8150), fb (0x43FB8160…0x43FB8244), ISO (0x43FB8280…0x43FB835F),
  NR (0x43FB8380…0x43FB83AE), el hueco de OpenGate (0x43FB8400…0x43FB8624 — donde vive Min.SS), ni con PP (cueva hasta 0x43FB7981,
  `WCELL` 0x43FB7E70). `ZONA_L18` (0x43FB8800) es la zona que G116 reserva para el ajuste **LUT**, que **no puede convivir con
  Film** (`lut_patch.apply_bytes` lo rechaza): el grano solo tiene sentido con Film, y `apply_bytes` exige que su ventana esté a cero,
  así que si alguien construyera LUT + grano el parche **falla** en vez de pisar nada.
- `test_la_ventana_cae_en_zona_g18_y_no_solapa_...` mide además que el parche **no cambia ni un byte fuera de su ventana**.
- `test_es_idempotente_y_rechaza_una_zona_ocupada`: aplicarlo dos veces da el mismo byte y una ventana con algo dentro se rechaza.
- `pytest tests/lut/test_grano_avcam.py` → **19 passed**; `tests/lut/test_grano_avcam.py tests/lut/test_grano_cadena.py
  tests/lut/test_grano_paso.py` → **38 passed**; y la regresión ancha del área
  (`tests/gui/test_verifica_cfw428.py tests/test_g105_builds_por_funcion.py tests/test_g120_textura.py tests/lut/
  tests/g57/test_parche_huellas.py tests/test_cfw_ajustes.py`) → **87 passed, 1 skipped**. `ruff` sin avisos nuevos (el único
  `I001` de `build_cfw_film.py` ya estaba en `HEAD`).

## 4. Integración en la construcción y en el verificador

- `build_cfw_film.py`: `grano` en `FUNCIONES` y, al final de `bionz_de()`,
  `d = grano_avcam_patch.apply_bytes(d)` — sólo con `--funciones …,grano`, y **falla** si no va `film` (la fila «Grano» y su id de
  Backup los pone el userland de Film). Sin `grano` en la lista, el `av-cam` de cualquier build es **byte a byte el de antes**.
- `verifica_cfw428.py`: un eslabón más en la cadena (`d7 = grano(d6)`), `grano` en `nombres`/`avcam.cuevas`, y `grano_checks`
  nuevo: `grano.en_zona_g18`, `grano.ventana_escrita` (escrita con `grano`, a cero sin él), `grano.sin_ganchos` (los cinco ganchos
  de fábrica) y `grano.funciones_conocidas` (`og` y `grano` están en `build_cfw_film.FUNCIONES` y lo pedido está en el constructor).

**Verificado con** `verifica_cfw428.py build/grano-avcam/build/pkg-4.28/firmware.tar --funciones film,pp,exfine,nr,fb,og,grano --rapido`
(paquete construido con `build_cfw_film.py … --funciones film,pp,exfine,nr,fb,og,grano`; sha256 del tar
`0b0f8ab6…`, 171 689 472 B):

| comprobación | resultado |
|---|---|
| `avcam.mismo_tamano` | ✅ |
| `avcam.pipeline_igual_al_comando` | ✅ (el `av-cam` del paquete es byte a byte el de la cadena con grano) |
| `avcam.bytes_en_el_paquete` | ✅ |
| `avcam.parches` | pp 33 939 B · film 670 · og 243 · nr 46 · fb 158 · **grano 392** |
| `avcam.sin_solapes` | ✅ |
| `avcam.cuevas_en_zona_g18` | ✅ |
| `avcam.sin_nucleo_iso` / `avcam.sin_opengate` | ✅ / ✅ (con `og` declarado: los dos ganchos de OpenGate están puestos) |
| `avcam.opengate_*` | ✅ |
| `grano.en_zona_g18` | ✅ |
| `grano.ventana_escrita` | ✅ (y a cero cuando la build no pide `grano`) |
| `grano.sin_ganchos` | ✅ (comparado con la cadena justo antes del grano) |
| `grano.funciones_conocidas` | ✅ (`og` y `grano` están en `build_cfw_film.FUNCIONES`; lo pedido, en el constructor) |

El paquete **no** es una entrega: le faltan `--iconos --serie-fb`, así que el verificador deja en rojo lo que depende de esas dos
opciones (`libObj` sin el motor de serie, `image_cmn_169.uxc` distinto del aprobado, `nflasha5`/`setting/*` en los miembros
cambiados) — no tiene nada que ver con el grano y es lo esperado para ese comando. La reconstrucción con el comando de entrega
(`--iconos --serie-fb`) **falló al empaquetar** (`fwtool unpack` del `.dat` recién creado, exit 1): queda como lo primero a mirar
cuando se retome, no se ha depurado aquí.


## 5. Emulador: qué se ha podido medir

Una sesión con la NAND sellada (`build/grano-avcam/emu`, `sesion_ram.py`), 623 s hasta la pantalla de disparo, 0 diálogos (la NAND
ya los tenía aceptados), captura `pantalla-ram.png`. Lo que da y lo que no:

- **Arranca y llega a disparo sin lanzar nada**: sí (el disparo se intentó en una sesión anterior y la máquina se colgó al capturar
  pantalla con el monitor, `TimeoutError` en `screendump`; no se ha podido leer el JPEG de esta build).
- **La ventana del grano no se puede comprobar por esta vía**: `Camara.memoria()` usa `pmemsave`, que lee **direcciones físicas**;
  `0x43FB8800` y `0x438C6F68` son **virtuales** de `av-cam`, así que la lectura devolvió 32 y 4 ceros
  (`ram.json`: `ventana_grano: 0000…`, `gancho_jpeg: 00000000`) y **no distingue** la build sellada de la nueva. La consecuencia es
  la misma que ya estaba documentada y no cambia el resultado: como la escalera BIS no sella desde el 03-12 22:45 y `nflasha15`
  inyectado no arranca, **el emulador no puede ejecutar el motor de este hito**; la comprobación del paquete se hace por bytes
  (§4) y la del efecto en la foto queda para la cámara.
- Corrige una premisa del arnés: la comprobación de «qué gancho hay en `0x438C6F68`» que hace `scripts/emu/camara.py` con
  `bl_thumb` necesita leer la RAM **virtual** (o traducir), no `pmemsave` a pelo.


## 6. Qué no se puede verificar sin la cámara

- **La dirección, el paso y el formato del plano Y** en el enganche del JPEG (LUT-B / FILM-16). Es el bloqueo real; no es tiempo ni
  memoria. Con el descriptor resuelto, el enganche es una llamada a `grano_foto` con cuatro registros.
- **El coste real**: 24,7 instrucciones/píxel medidas en Unicorn son instrucciones del núcleo ARM, no ciclos de la A5 (memorias,
  `malloc`, caché). Los 0,59 s/foto son una **extrapolación**, no una medida.
- **El grano en la vista en vivo y en vídeo**: el motor trabaja sobre un plano Y; si el mismo búfer alimenta la LV (no verificado),
  el grano saldría también ahí. No se ha tocado ninguna ruta de vídeo.
- **La persistencia del id 0x107021A** tras apagado: sigue sin probarse en cámara (G123 lo dejó como 1 B de valor 0 de fábrica).
- El **suelo** del hueco, si algún día Min.SS (0x43FB8400…0x43FB8624) y el grano coinciden en la misma build: hoy no se solapan
  (§3) y el test lo fija.

## 7. Reproducir

```bash
P=/home/nicolas/Documents/a6000/sony-a6000-electronic-shutter/.venv/bin/python
cd /home/nicolas/Documents/a6000/work/camara-integrado

$P scripts/lut/grano_avcam_patch.py                 # autocomprobación: equivalencia, coste y no-op
$P -m pytest tests/lut/test_grano_avcam.py -q
$P scripts/gui/build_cfw_film.py build/grano-avcam/build --version 4.28 --funciones film,pp,exfine,nr,fb,og,grano
$P scripts/gui/verifica_cfw428.py build/grano-avcam/build/firmware.tar --funciones film,pp,exfine,nr,fb,og,grano --json build/grano-avcam/verifica.json
$P build/grano-avcam/sesion_ram.py                  # una sesión de emulador (NAND ya sellada; herramientas de desarrollo, no versionadas)
```
