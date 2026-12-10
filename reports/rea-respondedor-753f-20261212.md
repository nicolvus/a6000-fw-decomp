# El respondedor de `(0x3100, 0x753F)`: barrido de la imagen completa

12-12-2026. Sin cámara física, sin push, sin tocar el modelo del emulador. Continúa
[focus-bracket-cmp-753f-20261210](focus-bracket-cmp-753f-20261210.md) y la tanda
[rea-datos-pendientes-20261212](rea-datos-pendientes-20261212.md) §1-§2, y responde con bytes la pregunta que
quedaba abierta: **¿quién puede contestar `0x9502 = 0xF000` al mensaje `(0x3100, 0x753F)`?** Corrige el recuento
«`0x753F` está sólo 3 veces en el `/usr`» (era cierto **sólo** para la forma `movw`) y abre **D-43as**.

> **Segunda pasada (misma fecha, mismo informe).** Este documento tenía un veredicto negativo («el respondedor no
> está en ningún binario»). Al verificarlo con un barrido independiente y con dos fuentes que **no** se habían
> barrido —la instantánea de RAM `nflasha5`/WBI1 (§11) y los binarios fuera de los 15 grupos (§12.3)— el veredicto
> **se corrige**: el constructor de la respuesta **sí está** en `libObj`, en el bloque `0x6922A8` → `0x691ACC` →
> `0x6908CC` (§6.4 y §12). Lo que queda abierto no es la existencia sino **quién dispara** ese bloque (§12.2).
> Las secciones de censo (§2-§5, §7) se conservan porque se re-verificaron byte a byte; las de veredicto (§6, §8)
> están reescritas.

## Resultado en siete líneas

1. **Se barrieron las 15 imágenes que hay en disco**: 4 882 ficheros, **2 767 binarios únicos**, **733 307 558 B**
   (733,3 MB). Tabla por grupo en §1.1; fila por binario en
   [evidence/rea-753f-20261212/barrido-por-binario.csv](evidence/rea-753f-20261212/barrido-por-binario.csv).
2. **`0x753F` sólo se materializa como constante en 3 sitios de `libObj`** (`0x66DF90` `47 f2 3f 53`, `0x6922A8`
   `47 f2 3f 50`, `0x69A800` `47 f2 3f 53`), **idénticos en las cuatro copias del A6000** (3.21, 4.34, 4.35 y la
   `pp`) y con la misma forma en los otros dos modelos del disco (3 sitios en el `libObj` del a7s y del a6300).
   **Ningún otro binario de ninguna imagen lo tiene.** §2.
3. **`0x753F` no es codificable como inmediata modificada** (`thumb_expand_imm` no produce ese valor en ninguna de
   las 4 096 combinaciones): por eso en el `/usr` sólo puede venir de `movw`/`movt`, de un literal o de una tabla,
   y las tres vías están barridas. §2.1.
4. **La otra mitad, la respuesta, sí está en la imagen pero con otra forma**: `AddParam(0x9502, Param<int,7>(0xf000))`
   aparece **262 veces en 236 funciones de `libObj`** (51 más con `0xf001`), y **en ningún otro binario del A6000**
   con la clave `0x9502`. El bloque canónico es el que ya se citaba (`0x4D4168`: `4f f4 70 41`, `49 f2 02 51`,
   `blx AddParam`). §4.
5. **CORREGIDO: el respondedor sí está.** El bloque `0x6922A8` de `libObj` (`47 f2 3f 50` = `movw r0,#0x753f`,
   `d2 49` = `ldr r1,[pc,#0x348]` → pool `0x6925F8` que contiene `0x3100753F`, `0d e4` = `b 0x691ACC`) cae en
   `0x691ACC mov r2,r4` + `bl 0x6908CC`, y `0x6908CC` es el constructor de ack —gemelo de `0x4D4168`— (`mov.w r1,#0x3100` →
   `ObjMsg::ObjMsg(0x3100,id)`, `mov.w r1,#0xf000` → `Param<int,7>`, `movw r1,#0x9502` → `AddParam`, `bl 0x690868`
   que envía). Es **idéntico en las cuatro copias del A6000**. Lo que la sesión anterior no vio es que el tercer
   `movw #0x753f` (`0x6922A8`) **no es una suscripción: es la emisión del ack**. §6.4 y §12.
6. **Aparecen dos estructuras que no se habían mirado** (§7): (a) en `libObj`, la tabla de **84 ids empaquetados
   `0x3100_XXXX`** en `0x6948DC..0x694A2C` —la entrada 22 es `0x3100753F` en `0x694934`— consumida por **85**
   llamadas a `EventFilter::attachEventId` desde la función `0x6945E0`; (b) la confirmación de que las **9**
   coincidencias de `3f 75` en `av-cam.bin` están dentro de una **rampa monótona** de 16 bits (paso ≈ `0x41`,
   espejo en `0x7FFF`), no de una tabla de ids. Fuera del `/usr` **no hay ninguna tabla de despacho con `0x753F`**.
7. **Veredicto corregido**: el respondedor **está en `libObj`** (bloque §6.4, único llamador del despachador
   `0x691A10`: `0x69A204`, que le pasa `r1 = 0` → `0xF000`). **No hay que modelarlo**: hay que averiguar por qué no
   se ejecuta en QEMU (§12.2) y capturarlo en la cámara con la orden de solo lectura de §8, que **no** escribe RAM,
   MMIO ni NVRAM. Además, en el barrido nuevo aparecen la instantánea de RAM `nflasha5`/WBI1 (173 MB, §11), los 11
   `CX77500/CX77501_*.bin` del paquete (§12.3) y `nflasha5` de las tres imágenes (§11.1).

## 1. Cobertura: qué se barrió y qué no

### 1.1 Las imágenes, una por una

`buscado` = se recorrió byte a byte; `0x753f` = binarios únicos del grupo con la constante en **código**
(`movw`/`movt`); `0x3100` = binarios con la categoría como inmediata (`mov.w`/`cmp.w`).

| Grupo | Raíz en disco | Ficheros | Bytes | ELF | con `0x753f` | con `0x3100` |
|---|---|---|---|---|---|---|
| `usr-321` | `fw321/…/nflasha15_unpacked_unpacked` | 672 | 124,9 MB | 319 | 1 (`libObj`) | 415 |
| `part-321` | `fw321/…/nflasha3_unpacked_unpacked` | 24 | 22,8 MB | 15 | 0 | 22 |
| `root-321` | `fw321/…/nflasha7_unpacked_unpacked` | 131 | 5,1 MB | 124 | 0 | 103 |
| `android-321` | `fw321/…/nflasha16_unpacked_unpacked` | 331 | 61,9 MB | 199 | 0 | 224 |
| `appli-321` | `fw321/…/0800_appli` | 25 | 2,8 MB | 0 | 0 | 10 |
| `updater` | `fw321/updater.img_unpacked` | 39 | 0,3 MB | 20 | 0 | 20 |
| `usr-434` | `build/rea753f/v434/nflasha15_unpacked` | 628 | 129,8 MB | 299 | 1 (`libObj`) | 394 |
| `cam-434` | `build/rea753f/v434/nflasha3_unpacked` | 8 | 19,5 MB | 0 | 0 | 8 |
| `usr-435` | `build/rea753f/v435/nflasha15_unpacked` | 628 | 129,8 MB | 299 | 1 (`libObj`) | 394 |
| `cam-435` | `build/rea753f/v435/nflasha3_unpacked` | 8 | 19,5 MB | 0 | 0 | 8 |
| `cfw-435` | `build/cfw435/stage/files` | 35 | 62,9 MB | 6 | 1 (`libObj`) | 32 |
| `cfw-435pp` | `build/cfw435/stage/pp` | 32 | 37,3 MB | 5 | 1 (`libObj`) | 30 |
| `ref-a7s` | `a7s-fw320/…/nflasha15_unpacked_unpacked` | 681 | 130,2 MB | 321 | 1 (`libObj`) | 416 |
| `ref-a6300` | `a6300-fw201/…/dev` | 1 394 | 273,5 MB | 675 | 3 (`libObj`, `libmpr`) | 786 |
| **`nflasha5`** (2.ª pasada) | `fw321/…/dev/nflasha5` (`WBI1`, 42 293 120 B) | 1 | 42,3 MB | 0 (contenedor) | 0 en código; **1 falso positivo** en datos comprimidos (`c7 f2 3f 59` en off `0x3E7480`, §11.2) | 0 |
| **`ram-wbi`** (2.ª pasada) | `firmware/extracted/wbi321` = 1 164 secciones descomprimidas de la anterior | 1 164 | **172 998 656** | — | **1** (§11.2) | 249 (inm12) |

**Qué se saltó y por qué** (171 ficheros, todos declarados): `.apk`, `.jar`, `.zip`, `.gz`, `.xz`, `.bz2`, `.lz4`,
`.jpg`, `.png`, `.mp4`, `.dmg`, `.exe`, `.uxc.gz`; **las particiones TPZL crudas** (`nflasha3/7/15/16`) y sus
imágenes `*_unpacked` ext2/FAT, porque su contenido se barre **descomprimido** (árbol de ficheros), que es lo que
de verdad se ejecuta; y `initrd.img`/`ramdisk.img`/`udtrbody.bin` (comprimidos: se barrían ya extraídos en
`fw321`). No se barrió ningún binario ejecutable comprimido: los 2 767 únicos incluyen todo ELF de las 15 imágenes.

> **Hueco de la primera pasada, cerrado en la segunda**: `nflasha5` **no estaba en ningún grupo** y no es una
> partición de ficheros, es la **instantánea de RAM** que Loader3 reanuda (§11). Se barró en crudo y en sus 1 164
> secciones descomprimidas; también aparecieron fuera de los grupos los 11 `CX77500/CX77501_*.bin` del paquete
> (§12.3). Las dos cosas están medidas y con recuento propio.

### 1.2 El paquete 4.34/4.35 no trae un `/usr` de Sony 4.35 (medido aquí)

`build/cfw434|435/stage/pkg-4.3X/firmware.tar` son paquetes **construidos offline** (`container.json`:
`estado: CONSTRUIDO OFFLINE — INSTALACIÓN NO AUTORIZADA`; `base_tar: build/cfw43X/stage/base-film.tar`), no el
paquete de Sony. Medido en esta sesión:

| miembro | sha256 (16) | frente a `fw321` |
|---|---|---|
| `nflasha16` 4.34 y 4.35 | `ac344399db69b8c2` | **idéntico** al `nflasha16` de la 3.21 |
| `nflasha7` 4.34 y 4.35 | `58d34dd16ad5d90e` | **idéntico** al `nflasha7` de la 3.21 |
| `nflasha15` 4.34 | `7a8ee4804cb53e13` | 3.21 + 71 ficheros del CFW (715 ficheros frente a 731) |
| `nflasha15` 4.35 | `8bf526dc451170ae` | 3.21 + 71 ficheros del CFW (715) |
| `nflasha3` 4.34 / 4.35 | `81a3d43185b9ad60` / `b011d2448ff99f0e` | 3.21 con `av-cam.bin` parcheado por el CFW |

Consecuencia para el barrido: **las particiones de recursos (`nflasha16`, `nflasha7`) de las tres imágenes son el
mismo binario byte a byte** y `nflasha15` de 4.34/4.35 es el de 3.21 con 71 sustituciones; el barrido las recorre
igual (árboles completos, §1.1). El `/usr` de un Sony 4.34/4.35 **no está en disco** — es un límite, no un olvido.

## 2. (a) La constante `0x753F`

### 2.1 Cómo se buscó (y por qué no se puede escapar ninguna forma)

| Forma | Patrón | Resultado global |
|---|---|---|
| `movw rX,#0x753f` | `47 f2 3f 5X` (T3, `imm4=7 i=0 imm3=3 imm8=0x3f`) | **20** apariciones (§2.2) |
| `movt rX,#0x753f` | `c7 f2 3f 5X` | **0** |
| inmediata modificada (`mov.w`/`orr.w`/`movs`/…) | `imm12` de 12 bits | **0** — `0x753F` **no** es expandible: de las 4 096 `imm12`, ninguna da `0x753F` |
| literal de 16 bits | `3f 75` a cualquier alineación | 11 980 (ruido de datos, ver §5) |
| literal de 32 bits | `3f 75 00 00` | 23 |

Los patrones se generan por la codificación del ARM ARM y **se contrastan con Capstone al arrancar** (si el patrón
no desensambla como `movw rX,#0x753f`, el script aborta): ver `scripts/rea_753f/barrido.py` `patron_movw/patron_movt`
e `IMM12`. El barrido recorre **todas** las secciones de cada fichero (ejecutables y de datos), no sólo `.text`.

### 2.2 Los 20 `movw #0x753f` del disco, uno a uno

| # | Fichero | VA | bytes | Función (FDE) | Qué hace |
|---|---|---|---|---|---|
| 1 | `fw321/…/libObj.so` `8e8a937a…` | `0x66DF90` | `47 f2 3f 53` | `0x66DE44` | **emite** `(0x3100,0x753f)` (`mov.w r2,#0x3100` en `0x66DF8A`) |
| 2 | ídem | `0x6922A8` | `47 f2 3f 50` | `0x691A10` | **suscribe** el id (`ldr r1,=0x3100753f`; `b 0x691ACC`) |
| 3 | ídem | `0x69A800` | `47 f2 3f 53` | `0x69A7F0` | **registra el manejador** (`mov.w r2,#0x3100`; `bl 0x44A284`) |
| 4-6 | `build/rea753f/v434/…/libObj.so` `b8d4ca15…` | `0x66DF90`, `0x6922A8`, `0x69A800` | los mismos | | idénticos byte a byte |
| 7-9 | `build/rea753f/v435/…/libObj.so` `21263ac6…` | `0x66DF90`, `0x6922A8`, `0x69A800` | los mismos | | idénticos byte a byte |
| 10-12 | `build/cfw435/stage/pp/lib/libObj.so` `c1f266ee…` | `0x66DF90`, `0x6922A8`, `0x69A800` | los mismos | | idénticos byte a byte |
| 13 | `a7s-fw320/…/libObj.so` `084d4c3a…` | `0x5C4E24` | `47 f2 3f 53` | — | otro modelo, misma forma |
| 14 | ídem | `0x5CFA6C` | `47 f2 3f 50` | — | otro modelo, misma forma |
| 15 | ídem | `0x5E7A00` | `47 f2 3f 53` | — | otro modelo, misma forma |
| 16 | `a6300-fw201/…/libObj.so` `c70b635b…` | `0x661728` | `47 f2 3f 53` | — | otro modelo |
| 17 | ídem | `0x67378C` | `47 f2 3f 53` | — | otro modelo |
| 18 | ídem | `0x678DBC` | `47 f2 3f 50` | — | otro modelo |
| 19 | `a6300-fw201/…/libmpr.so` `b6c15781…` | `0x16EA24` | `47 f2 3f 53` | — | otro modelo (único fuera de `libObj`) |
| 20 | `android-321/…/fonts/MYingHeiC-Big5HKSCS-SJ.ttf` | — | — | — | **falso positivo**: bytes de un glifo |

**Los tres sitios del A6000 son los mismos en las cuatro copias** (3.21, 4.34, 4.35 y `pp`) con la misma VA y los
mismos bytes: el CFW no los toca. En todo el resto de las 15 imágenes —`av-cam.bin`, `im.elf`, `vmlinux.bin`,
`initrd.img_unpacked`, `sabin/*.bin`, los 53 `.ko` de `nflasha15/kmod`, los 5 de `nflasha3`, `busybox` y el
`/bin`+`/sbin` de `nflasha7`, los 199 ELF de `nflasha16`, el cuerpo del actualizador y `0800_appli`— **no hay ni
un `movw`/`movt` de `0x753F`**. Detalle por binario: CSV de evidencia, columnas `753f_movw`/`753f_movt`.

## 3. (a') La constante `0x3100`

`0x3100` sí es codificable como inmediata modificada (`imm12 = 0xD44`) y **nunca** aparece como `movw`/`movt`
real: los 9 que marca el barrido son fuentes `.ttf`/`.ltt`, `.uxc` y `libicui18n.so` (ruido de bytes). Censo:

| forma | apariciones | binarios |
|---|---|---|
| inmediata modificada (`mov.w rX,#0x3100` y `cmp.w rX,#0x3100`) | 9 741 | 101 |
| `movw`/`movt` | 0 (9 falsos positivos en fuentes) | — |
| literal de 16/32 bits | 138 460 / 8 385 | ruido de datos |

Los que importan para este problema, por binario:

| Binario | `#0x3100` | nota |
|---|---|---|
| `libObj.so` 3.21 / 4.34 / 4.35 / `pp` | **1 400** | categoría de los mensajes de `ObjMsg`; `cmp.w` de filtros |
| `libObj.so` a6300 / a7s | 1 564 / 1 425 | otros modelos |
| `viewUnified2.so` 3.21 / a6300 / a7s | 99 / 140 / 95 | vista |
| `orb-server` (a6300), `cmnviewMRUtil.so`, `libmpr.so`, `libsqlite.so`, `libstagefright_*` | 49, 34, 23, … | sin relación (categoría numérica coincidente) |
| **`av-cam.bin` 3.21 / 4.34 / 4.35** | **10** | §7.2: son `mov.w`/`cmp.w` con la categoría, **sin** ningún `0x753f` cerca |

## 4. (b) El mensaje `0x9502 = 0xF000`: dónde se construye

### 4.1 Método (no ventanas de bytes: firma por símbolo)

Mirar «`movw #0x9502` con un `0xf000` cerca» mete ruido (en `libObj` hay **471** `movw #0x9502` y **371**
construcciones de `0xf000`, la mayoría de otros mensajes). Aquí se resuelve, **en cada binario**, el stub de `.plt`
de los dos símbolos que forman la firma —con el mismo resolvedor que `scripts/rea_tanda20261212/plt.py`, ahora
contrastado contra `.dynsym`— y se busca la secuencia real:

```
_ZN3MWF6ObjMsg8AddParamEjRKNS_5ParamE                       ← la clave (r1 = 0x9502)
_ZN3MWF17ParamStd_TemplateIiLNS_5Param4TypeE7EEC1Ei         ← el valor (r1 = 0xf000)
_ZN3MWF6ObjMsgC1Ejj                                         ← ObjMsg(categoría, id)
_ZN11EventFilter13attachEventIdEi                           ← suscripción por id
_ZN3MWF6ObjMsg19SetCommonRelayParamEjRKNS_5ParamE
```

`scripts/rea_753f/addparam.py`: 110 binarios con `.plt` + `.rel.plt` resolubles, **2 115** llamadas a esas seis API.
Las llamadas se recogen por FDE de `.ARM.exidx` (54510 funciones en `libObj`), no por barrido lineal, porque el
módulo va estriado y `.text` tiene pools intercalados.

### 4.2 Resultado del censo de acks

| Binario | bloques `Param<int,7>` + `AddParam` | claves |
|---|---|---|
| `libObj.so` 3.21 | **345** | `0x9502` ×313 (262 con `0xf000`, 51 con `0xf001`), `0x9500` ×2, otras ×30 |
| `libObj.so` 4.34 (×4 copias) | 345 | ídem |
| `libObj.so` 4.35 | 345 | ídem |
| `libObj.so` a7s / a6300 | 354 / 378 | ídem |
| `libBizFw2.so` (las tres imágenes) | **1** | clave `0x5001`, valor `0xf001` — no es `0x9502` |
| cualquier otro binario | 0 | 0 |

**`AddParam(0x9502, 0xF000)` está en 262 bloques repartidos en 236 funciones de `libObj`, y en ningún otro binario
del A6000.** El CSV `addparam-ack.csv` tiene los 345 bloques con su historial de instrucciones.

### 4.3 El bloque canónico y su único llamador

El bloque que citaba la tarea es `0x4D4168` (función FDE `0x4D4168`) — `reports/evidence/…/snippets.txt` §A1:

```
004d4172  movs r0,#8                 ; operator new(8)
004d4178  blx 0xdc100                ; _Znwj
004d417c  4ff44451  mov.w r1,#0x3100 ; CATEGORÍA
004d4180  mov r2,r8                  ; id (argumento 0)
004d4184  blx 0xde540                ; MWF::ObjMsg::ObjMsg(unsigned,unsigned)
004d41a8  4ff47041  mov.w r1,#0xf000 ; ← valor OK   (la rama de error: 0x4d41c8 4ff20101 movw r1,#0xf001)
004d41b0  blx 0xdf00c                ; ParamStd<int,7>(0xf000)
004d41b6  49f20251  movw r1,#0x9502  ; ← clave
004d41be  blx 0xe01a8                ; MWF::ObjMsg::AddParam
004d41e8  bl 0x4d4104                ; envía
```

Y su **único** llamador en todo el módulo (`grafo.py --quien 0x4d41a8`):

```
004d6af4  47f26550  movw r0,#0x7565   ; id de respuesta FIJO
004d6af8  mov r2,r5
004d6afa  fdf735fb  bl 0x4d4168       ; el constructor de ack
```

es decir: **no es un contestador genérico, es el constructor de la respuesta para los ids `0x7565` y `0x7559`**
(`0x4D6B02 47f25950 movw r0,#0x7559; b 0x4D6AF8`). El despachador que lo elige es `0x4D679C` (switch de `0x45`
entradas sobre el id) y su único llamador es `0x4AEA00`. Ninguno de los dos toca `0x753F`.

## 5. (c) Tablas de despacho y suscripción por id

### 5.1 Dentro del `/usr`: `libObj` tiene **nueve** apariciones en datos, no cero

Los sitios en `.text` son pools/tablas intercaladas y en `.data` una tabla de registros; **los ocho primeros están
en `libObj` y ninguno en otro binario**. Cada uno es una entrada de 32 bits `{u16 id; u16 atributo}` con el
atributo **constante por tabla**:

| VA | bytes | palabra | atributo | vecinos (ids de la misma tabla) |
|---|---|---|---|---|
| `0x18D941` | `3f 75 f0 31` | `0x31F0753F` | `0x31F0` | entrada suelta en un pool |
| `0x2907A4` | `3f 75 9a 00` | `0x009A753F` | `0x009A` | `0x75D1,0x75AC,0x75CA,…,0x751A,0x6540` |
| `0x6925F8` | `3f 75 00 31` | `0x3100753F` | `0x3100` | pool de `ldr r1,[pc,#0x348]` (`0x6922AC`) |
| **`0x694934`** | `3f 75 00 31` | **`0x3100753F`** | `0x3100` | **tabla de 84 ids** (abajo) |
| `0x697058` | `3f 75 00 31` | `0x3100753F` | `0x3100` | tabla de 14: `0x7571,0x750B,…,0x75D7` |
| `0x73F908` | `3f 75 62 00` | `0x0062753F` | `0x0062` | tabla de 35: `0x74A6,0x74AC,…,0x762E` |
| `0x80AFA8` | `3f 75 58 00` | `0x0058753F` | `0x0058` | `0x7551,0x753F,0x7550` |
| `0x816459` | `3f 75 d0 00` | `0x00D0753F` | `0x00D0` | `0x753F,0x732C` |
| `0x1044AE9` (`.data`) | `3f 75 00 fe` | `0xFE00753F` | `0xFE00` | registros `(id, 0xD6EC o 0x74xx)` |

**La tabla grande: `0x6948DC..0x694A2C`, 84 entradas de 32 bits `0x3100_XXXX`** (todas con la categoría `0x3100`):

```
006948dc  e7 75 00 31  93 85 00 31  01 75 00 31  05 75 00 31   hw 75e7 3100 8593 3100 7501 3100 7505 3100
00694930  02 85 00 31  3f 75 00 31  1d 85 00 31  41 75 00 31   02 85 00 31 | 3f 75 00 31 ← entrada 22 = 0x694934
```

ids: `75E7 8593 7501 7505 8596 850C 7509 7507 750B 850B 8509 7515 7511 7513 8515 7521 7523 8516 8503 8500 8501
8502` **`753F`** `851D 7541 8525 7519 8510 8511 8508 757B 8550 8552 8553 8599 852C 7577 854B 854C 754B 852A 754D
852B 755F 853A 7503 8514 8507 8551 758D 855C 8564 8562 7593 854F 8530 8531 7555 7557 8533 8534 8536 850A 753D
7575 8524 854A 7537 753B 755B 755D 8538 8539 7591 8561 8560 855F 856F 8526 759D 8569 856A 759B 8568`.

Quién la consume: la función **`0x6945E0`**, que hace `ldr r1,[pc,#imm]` (una entrada por vez) + `blx 0xE28D8`
(`_ZN11EventFilter13attachEventIdEi`) **85 veces** entre `0x69463C` y `0x694A3A`, con el filtro en `this+0x24`:

```
00694634  add.w r5,r4,#0x24
00694638  a849     ldr r1,[pc,#0x2a0]   ; → 0x6948DC (entrada 0)
0069463a  mov r0,r5
0069463c  4ef64ce1 blx #0xe28d8          ; EventFilter::attachEventId(int)
```

Es una **suscripción real a `0x753F` en la categoría `0x3100`** (entrada 22), distinta de la de `0x6922A8` y de la
de `0x44A284`. No la había visto ninguna sesión anterior porque está en datos, no en un `movw`.

### 5.2 Fuera del `/usr`: ninguna tabla

Barridos los **2 029** binarios únicos que no son `/usr` (492,5 MB) (particiones de cámara, raíz, Android, appli, actualizador, otros modelos):

* **`0x753F` en código**: 0 sitios (ni `movw`, ni `movt`, ni inmediata — imposible, §2.1).
* **`0x753F` en datos con pareja `0x3100` a ≤ 8 B**: 0 sitios. Los únicos "pares" del disco fuera de `libObj` son
  coincidencias en `.uxc` (imágenes de la GUI) y en `dexdump`, todas a offsets impares.
* **`av-cam.bin`** (las tres copias, `b60c845c…` 3.21, `62a91ae8…` 4.34, `cfcb0c75…` 4.35): 9 apariciones de
  `3f 75`, **ninguna** con `0x3100` cerca y **ninguna** en una tabla de ids. Están dentro de una **rampa monótona
  de 16 bits** —paso `0x41/0x42/0x43`, crece hasta `0x7FFF` en `0x6A6AF6` y se espeja—, y `0x753F` cae dentro
  porque 47 935 está en el rango:

```
006a6a90  33 73 74 73 b6 73 f7 73 39 74 7a 74 bc 74 fd 74   hw 7333 7374 73b6 73f7 7439 747a 74bc 74fd
006a6aa0  3f 75 81 75 c2 75 04 76 45 76 87 76 c8 76 0a 77   hw 753f 7581 75c2 7604 7645 7687 76c8 770a
006a6b00  76 7e 34 7e f3 7d b1 7d 70 7d 2e 7d ed 7c ab 7c   descenso (espejo): 7e76 7e34 7df3 7db1 …
```

  Las otras dos copias idénticas están en `0x6AA920`/`0x6AA9C8` (segunda rampa). **Es el contraejemplo que había que
  resolver**: un `grep` de `3f 75` en `av-cam.bin` parece una tabla de ids y no lo es.

## 6. Veredicto: lista cerrada de candidatos y cierre

### 6.1 Los seis candidatos estáticos, con bytes

| # | Fichero | Off = VA | bytes | Papel | ¿Puede contestar `0x9502=0xF000`? |
|---|---|---|---|---|---|
| **C1** | `libObj.so` | `0x66DE44` | `f0 b5 0d 46 91 b0` | emite `(0x3100,0x753F)` (`0x66DF8A 4f f4 44 52`, `0x66DF90 47 f2 3f 53`) y lee/cmp el `0x9502` de la respuesta (`0x66DE74`, `0x66DE94 b2 f5 70 4f` = `cmp.w r2,#0xf000`) | Es el que **pregunta** |
| **C2** | `libObj.so` | `0x69A7F0` | `90 b5 83 b0` | registra C1 para `0x3100:0x753F` (`0x69A808 bl 0x44A284`) | No |
| **C3** | `libObj.so` | `0x6922A8` (dentro del despachador `0x691A10`) | `47 f2 3f 50 d2 49 0d e4` = `movw r0,#0x753f; ldr r1,[pc,#0x348]; b 0x691ACC` | **construye el ack**: cae en `0x691ACC mov r2,r4` + `bl 0x6908CC`; el literal `[pc,#0x348]` apunta a `0x6925F8` = `3f 75 00 31` (`0x3100753F`) | **SÍ** — §6.4/§12 |
| **C4** | `libObj.so` | `0x6945E0` | `2d e9 f0 41` | `EventFilter::attachEventId` de 84 ids `0x3100` (entrada 22 = `0x753F`, `0x694934`) | No por sí mismo |
| **C5** | `libObj.so` | `0x4D4168` (+235 funciones) | `2d e9 f0 41` | construye `AddParam(0x9502,0xF000)`; id por argumento (`0x4D4180 mov r2,r8`) | Sí, con el id que le pasen; su único llamador le pasa `0x7565` (`0x4D6AF4`) |
| **C6** | `libObj.so` | `0x6908CC` | `2d e9 f0 41` | **gemelo de C5** (misma secuencia de 184 B; **60** bytes distintos, todos en codificaciones `bl`/`blx` y desplazamientos de literales) | **SÍ** — único llamador `0x691ACE` con `r0=0x753F` |

**La corrección, en una frase**: el tercer `movw #0x753f` del módulo (`0x6922A8`) **no suscribe**: emite. La
primera pasada lo leyó como `ldr r1,=0x3100753f` + `b` a una cola de suscripción, pero el destino del `b`
(`0x691ACC`) es `mov r2,r4` + `bl 0x6908CC`, y `0x6908CC` es el constructor del ack (§6.4). También se corrige
«el único llamador de `0x4D4168` le pasa el id fijo `0x7565`»: hay **dos** constructores gemelos y el segundo
(`0x6908CC`) recibe el id **`0x753F`** de su único llamador.

### 6.2 Las tres comprobaciones que **sí** cierran (y la que estaba mal)

1. **Censo de la constante.** `0x753F` sólo se materializa en 3 sitios del A6000 (§2.2) y `0x753F` **no** es
   inmediata modificable (§2.1, re-verificado aquí con las 4 096 `imm12`: 4 093 valores distintos, ninguno
   `0x753F`), así que el respondedor tiene que estar en uno de esos 3 sitios, en una tabla que los contenga (§5) o
   ser **genérico** (recibir el id en un registro). Los 3 sitios están asignados en §6.1; el genérico se cierra en
   §6.2.bis.
2. **Alcanzabilidad desde el manejador.** `alcanza(0x66DE44 → {funciones con AddParam(0x9502,0xF000)}) = False`
   (54 funciones visitadas, `grafo.py`). Eso **no** demuestra que no exista respondedor: demuestra que el que
   pregunta no se contesta a sí mismo — es lo esperable si contesta **otro** camino del mismo módulo.
3. **Los constructores de ack están indexados.** Hay **26 constructores** (261 bloques en 236 funciones) repartidos;
   dos de ellos son gemelos (`0x4D4168` y `0x6908CC`) y **el segundo recibe `0x753F`** de su único llamador
   (`0x691ACE`). El error de la primera pasada fue evaluar `0x691A10` como «suscriptor» y no seguir su `bl`.

### 6.2.bis El respondedor genérico, cerrado con números

Un respondedor puede contestar **sin** materializar `0x753F`: basta que devuelva el id que recibió. Para cerrar
esa vía se cruzaron, por función FDE (**236** funciones de `libObj` que construyen `AddParam(0x9502, +0xf000)`),
las llamadas a `ObjMsg::ObjMsg(cat,id)` cuyo **id** (`r2`) no es inmediato (`scripts/rea_753f/genericos.py`,
`reports/evidence/rea-753f-20261212/genericos-ack.csv`):

| Función | acks `0xf000` | `ObjMsg(0x3100, id-de-registro)` | Quién le pasa el id |
|---|---|---|---|
| `0x4D4168` | 1 | 1 (`0x4D4184`, `mov r2,r8`) | único llamador `0x4D679C`@`0x4D6AFA`: fijo `0x7565` / `0x7559` |
| **`0x6908CC`** | 1 | 1 (`0x6908E8`, `mov r2,r8`) | **único llamador `0x691A10`@`0x691ACE`: `r0 = 0x753F`** |
| `0x98CA84` | 1 | 1 (`0x98CB36`) | 5 llamadas desde `0x98D84C`, `0x98E610`, `0xAD4784` |
| `0x995C58` | 2 | 1 (`0x9960EA`) | 13 llamadas desde `0x995C58`, `0x987A2C`, `0x9884C4`, `0x98A630` |

De las 236 funciones sólo **4** son genéricas y **una de ellas es la que recibe `0x753F`**. Para que las otras tres
recibieran `0x753F` haría falta que un llamador lo cargara en `r0` —y los únicos tres sitios del disco que lo
materializan son `0x66DF90`, `0x6922A8` y `0x69A800` (§2.2), ninguno en la vecindad de sus llamadas (invertidas en
`grafo.json`: 5 y 13 llamadas, todas listadas en el CSV)— o que viniera de una tabla, y ninguna de las 9 tablas de
§5.1 contiene punteros a código.

### 6.3 Lo que queda del lado del consumidor (sin cambios)

`0x66DE44` existe, está registrado para `0x3100:0x753F` y **no se ejecuta en el modelo** (0 búsquedas en la ventana
`207`, medido en `build/emu435/fb753d`, ya publicado). Sigue en pie que la respuesta, si llega de otro proceso,
cruzaría la vía de salida (`0x68D49C` → `0x132374` → `0x131BCC` → `0x13228C` → `setBlogData`, GOT `0x102db38`);
lo que cambia es que **también la puede producir `libObj`** (§6.4).

### 6.4 Veredicto (corregido)

> **El respondedor de `(0x3100, 0x753F)` SÍ está en la imagen: es `libObj.so`, bloque `0x6922A8` dentro del
> despachador `0x691A10`, que termina en el constructor de ack `0x6908CC` (gemelo de `0x4D4168`) y envía por
> `0x690868`.** Es el único sitio del disco que construye a la vez `ObjMsg(0x3100, 0x753F)` y
> `AddParam(0x9502, Param<int,7>(0xF000))`, y es **idéntico byte a byte en las cuatro copias del A6000**
> (3.21, 4.34, 4.35 y `pp`). La cadena completa, con bytes y llamadores, en §12.

Lo que **no** queda demostrado y hay que medir (no modelar a ciegas):

1. **quién dispara** el despachador `0x691A10`: su único llamador es `0x69A204` (constructor de estado/telemetría,
   con cadenas «SET STATUS FLAG», «(FocusState, FocusType, FocusWindow)», «(CapSS, CapF, CapISO)»), que en
   `0x69A3A6` le pasa **`r1 = 0`** (⇒ rama `0xF000`) y en `0x69A3A4` un id que viene de `r5`;
2. **qué valor de guarda** selecciona el bloque `0x6922A8` dentro del `tbh` de `0x691A26` (la base de la tabla no
   se pudo fijar sin ambigüedad: el barrido de bases da 6/62 destinos válidos, así que el índice de caso queda
   abierto — no afecta a la existencia del bloque, que está probado por su propio literal `[pc,#0x348]`).

## 7. (d) Módulos y estructuras que no se habían mirado

| Qué | Dónde | Bytes | Por qué importa |
|---|---|---|---|
| **Tabla `EventFilter` de 84 ids `0x3100`** | `libObj.so` `0x6948DC..0x694A2C`; entrada 22 `0x694934` = `3f 75 00 31` | `3f 75 00 31` | **Suscripción real a `0x753F`** por `EventFilter`, invisible a un barrido de `movw`; 85 `attachEventId` en `0x6945E0`. Es **otra** vía, distinta del emisor del ack |
| Pool `0x3100753F` del **envío del ack** | `libObj.so` `0x6925F8` | `3f 75 00 31` (+ `78 56 34 12`) | literal que carga `0x6922AC` (`ldr r1,[pc,#0x348]`) y que viaja como 2.º argumento a `0x6908CC`: **NO es una suscripción** (§12.1) |
| `av-cam.bin`: rampa de 16 bits | `0x6A6AA0`, `0x6A6B48`, `0x6AA920`, `0x6AA9C8` (VA `0x43BE7AA0`, `0x43BE7B48`, `0x43BEB920`, `0x43BEB9C8`) | `3f 75` dentro de `…74fd 753f 7581…` | **no** es tabla de ids: rampa monótona, paso ≈`0x41`, espejo en `0x7FFF` |
| `nflasha16` (Android) y `nflasha7` (raíz) de 4.34/4.35 | `0700_part_image/dev/` | sha `ac344399…`, `58d34dd1…` | **son los de la 3.21 byte a byte**: el barrido de esas particiones vale para las tres imágenes |
| `libBizFw2.so` | `nflasha15/lib` | `0x24BD6` (`clave 0x5001`, `0xf001`) | único binario fuera de `libObj` que construye un "ack" con la firma de `AddParam`; **no** es `0x9502` |
| Cuerpo del actualizador (`updater.img_unpacked`) y `0800_appli` | `fw321` | 39 + 25 ficheros | barridos: **0** `0x753F` en código |
| `libObj` del a7s y del a6300 | `ref-a7s`, `ref-a6300` | 3 sitios cada uno | confirman que la forma es del producto, no del A6000 |

## 8. La orden de solo lectura: medir el disparador, no buscar el respondedor

**No se modela.** Con el respondedor localizado (§12), lo que la cámara tiene que decir es **si ese bloque se
ejecuta** y **quién llama a `0x69A204`**. La orden, tal cual, sin escribir RAM, MMIO ni NVRAM (sólo se escribe en la
tarjeta SD, que es el medio de entrega):

```sh
# 0) Identidad del /usr de la cámara (lo que descarta que el /usr difiera del de estas imágenes)
telnet "$A6000_HOST"            # root por OpenMemories Tweak; ninguna orden con of= ni dd de escritura
sha256sum /usr/lib/libObj.so /usr/lib/libsdcom.so /usr/lib/libScalarDaemon.so
mount | grep ' /usr '           # confirma que /usr es nflasha15

# 1) Copia de solo lectura a la tarjeta (única escritura: la SD)
cp /usr/lib/libObj.so /usr/lib/libsdcom.so /usr/lib/libScalarDaemon.so /mnt/sd/rea753f/
sync

# 2) Traza del mensaje que recibe 0x66DE74, con Focus Bracket = 3 y paso Grueso, UNA pulsación
#    (lector ya probado del proyecto: dd if=/dev/mem SIN of=, vía chroot /android /system/bin/hd)
python3 scripts/e25_19_readonly.py --host "$A6000_HOST" --label rea753f \
        --repeats 2 --confirm-readonly --salida build/rea753f/traza-camara.json
```

Lo único que hay que añadir al lector es **el objeto del mensaje**: la cola OSAL está en `0x7A0020` (D-43am) y de
ella sale el puntero al `MWF::ObjMsg`; de ese objeto se leen 4 B en el parámetro `0x9502` y la pareja
categoría/id. Criterio de lectura: **dos pasadas con el mismo sha256 de los tres `.so`** y el valor `0x9502` leído
**antes** de la pulsación (debe ser distinto de `0xF000`) y **después**.

Qué decidiría cada resultado, con el respondedor ya localizado (§12):

| Lectura en la cámara | Qué significa |
|---|---|
| `sha256` de `/usr/lib/libObj.so` = `8e8a937aed23c278…` (§12.1) | la conclusión estática **aplica a la unidad**: el respondedor que corre es el de `0x6922A8` → `0x6908CC` |
| `0x9502 = 0xF000` tras la pulsación | **el ack se construyó**: el disparador de `0x691A10` se ejecutó; lo que falla en QEMU es alcanzabilidad, no código |
| `0x9502 ≠ 0xF000` o el par no aparece | el camino que falta es el que va de la pulsación a `0x691A10`/`0x69A204`; ahí sí hay que buscar en el emulador (ventana sobre `0x691A10`) |
| `sha256` distinto | el `/usr` de la unidad no es el de estas imágenes: hay que rehacer §2 con esa copia antes de concluir nada |

## 9. Correcciones y divergencias

* **CORRECCIÓN PRINCIPAL (segunda pasada)**: el veredicto anterior («el respondedor no está en ningún binario»)
  **es falso**. El bloque `0x6922A8` de `libObj` construye `ObjMsg(0x3100, 0x753F)` + `AddParam(0x9502, 0xF000)`
  por el constructor gemelo `0x6908CC` y lo envía por `0x690868` (§6.4, §12.1). El error de lectura fue tomar el
  `ldr r1,=0x3100753F` + `b 0x691ACC` por una suscripción, cuando el destino del `b` es la cola de ack. El id
  `0x753F` sigue siendo el único que aparece en código (`0x66DF90`, `0x6922A8`, `0x69A800`, §2.2 verificado de
  nuevo con un decodificador independiente: **20** materializaciones en 733 307 558 B, las mismas 20).
* **Corrige** «`0x753f` está sólo 3 veces en todo el `/usr`» ([focus-bracket-cmp-753f](focus-bracket-cmp-753f-20261210.md) §4.3
  y PENDIENTES): es cierto **sólo para `movw`**. Hay **9** apariciones más en datos de `libObj` (§5.1), una de
  ellas una suscripción real por `EventFilter::attachEventId`.
* **Nueva divergencia D-43as** (`../auditoria-427-codex/docs/emu/DIVERGENCIAS.md`): *el barrido de constantes de
  una sola forma (`movw`) no cierra una pregunta de despacho por id: los ids viven también en tablas
  `{u16 id; u16 attr}` y en pools.* Caso medido: `0x6948DC` (84 entradas) frente a los 3 `movw`.
* **Divergencia D-43at (nueva)**: *una constante localizada no es un papel demostrado*. `0x6922A8` contiene
  `movw r0,#0x753f` desde la primera pasada, pero se clasificó como «suscripción» sin seguir el `b` de la
  instrucción siguiente; el papel (emite el ack) sólo se ve siguiendo el salto hasta `0x6908CC`. Regla: para cada
  `movw #id` hay que anotar **qué hace la instrucción siguiente** con ese registro.
* **Confirma** el negativo de `av-cam.bin` de [rea-datos-pendientes-20261212](rea-datos-pendientes-20261212.md) §1
  («0 `movw #0x753f`») y lo explica: sus 9 `3f 75` son una rampa numérica (§5.2).
* **No cambia** ninguna conclusión del emulador: la serie de Focus Bracket sigue **NO_VERIFICADA** (D-43ao) y no se
  ha tocado el modelo, la NAND ni la configuración de Vibe. Lo que cambia es el **plan**: ya no hay que capturar un
  respondedor externo, sino medir por qué no se ejecuta el que ya está (§8, §12.2).

## 10. Reproducción

```sh
# 1) Descomprimir las particiones 4.34/4.35 (TPZL → ext2/FAT) y compararlas con la 3.21
python3 scripts/rea_753f/extrae.py 435      # y 434; escribe build/rea753f/v43X/
# 2) Barrido (a) por constantes en las 15 imágenes
python3 scripts/rea_753f/barrido.py --salida build/rea753f/barrido.json --resumen
# 3) Barrido (b): firma AddParam(0x9502, Param<int,7>(0xf000)) por PLT en cada binario
python3 scripts/rea_753f/addparam.py
# 4) Grafo de llamadas de libObj por FDE y alcanzabilidad
python3 scripts/rea_753f/grafo.py --json build/rea753f/grafo.json
python3 scripts/rea_753f/grafo.py --quien 0x4d41a8
```

| artefacto | ruta | tamaño |
|---|---|---|
| barrido completo (JSON) | `build/rea753f/barrido.json` | 26 MB |
| censo de acks (JSON) | `build/rea753f/addparam.json` | 59 MB |
| grafo de llamadas | `build/rea753f/grafo.json` | 28 MB |
| tabla por binario | [evidence/rea-753f-20261212/barrido-por-binario.csv](evidence/rea-753f-20261212/barrido-por-binario.csv) | 2 767 filas |
| bloques de ack | [evidence/rea-753f-20261212/addparam-ack.csv](evidence/rea-753f-20261212/addparam-ack.csv) | 345 filas |
| desensamblados citados | [evidence/rea-753f-20261212/snippets.txt](evidence/rea-753f-20261212/snippets.txt) | 211 líneas |
| cifras del informe | [evidence/rea-753f-20261212/cifras.txt](evidence/rea-753f-20261212/cifras.txt) | recuentos |

sha256 de los binarios que se citan: `libObj.so` 3.21 `8e8a937aed23c278…`, 4.34 `b8d4ca15bc64…`, 4.35
`21263ac6c222…`, `pp` `c1f266ee3e71…`; `av-cam.bin` 3.21 `b60c845ccb90…`, 4.34 `62a91ae845f9…`, 4.35 `cfcb0c75f561…`;
`nflasha15` 4.34 `7a8ee4804cb53e13…`, 4.35 `8bf526dc451170ae…`.

## 11. La instantánea de RAM (`nflasha5` / WBI1): el hueco que faltaba

### 11.1 Qué es y por qué no estaba en el barrido

`0700_part_image/dev/nflasha5` (42 293 120 B, magia `WBI1`) **no es una partición de ficheros**: es la
**instantánea de RAM** que `Loader3` reanuda en el arranque caliente (`docs/boot-and-recovery.md`: «nflasha5 es
WBI1; 1164 secciones descomprimidas»). Sus 1 164 secciones son **memoria de la cámara con su dirección física en el
nombre** (`firmware/extracted/wbi321/0xADDR.dat`, 172 998 656 B en total). Ninguno de los 15 grupos de `barrido.py`
la incluía: era el único miembro del paquete que quedaba sin mirar, y es el sitio donde viviría un respondedor que
**no estuviera en ninguna partición**.

El paquete 4.34/4.35 **no trae `nflasha5`** (medido: `tar tf build/cfw43X/stage/pkg-4.3X/firmware.tar` lista en
`0700_part_image/dev/` sólo `nflasha15`, `nflasha16`, `nflasha3`, `nflasha7`), así que la única instantánea de
fábrica es la de la 3.21; las copias del emulador (`build/emu435/usb/nflasha5.bin`, 62 914 560 B, sha256 `f337eef2…`)
son **otra** imagen, sellada por el taller.

### 11.2 Resultado del barrido de la RAM (173 MB)

`scripts/rea_753f/barrido_wbi.py` (decodificación de campos de bits a mano, contrastada con Capstone en
`--autotest`, **las dos alineaciones** posibles):

| Constante | En las 1 164 secciones (172 998 656 B) | En el contenedor crudo (42 293 120 B) | Dónde |
|---|---|---|---|
| `0x753F` | **1** | 1 (ruido LZ, `movt r9,#0x753f`) | sección: PA `0x8D9E8F90`, `47 f2 3f 53` = `movw r3,#0x753f` (§11.3) |
| `0x3100` | 202 | 47 | código de los módulos cargados |
| `0x9502` | 81 (`movw`) | 6 | ídem |
| `0xF000` | 250 (247 `inm12` + `movw`/`movt`) | 79 | ídem |

(Clases en las secciones: 448 `inm12`, 85 `movw`, 1 `movt`.)
| literal `3f 75` | 133 | 3 con `00 31` a ≤16 B, **las tres son ASCII**: `"?utimer"` (`0x8D91E88B`), `"?udate"` (`0x8E1C7ED7`), `"?usbprtm"` (`0x8E3CE723`) |
| palabra `0x3100753F` | **0** | ni rastro de la tabla de 84 ids ni del pool en RAM |
| objeto de ack `{u32 0x9502, u32 0xF000}` | **0** | 3 coincidencias `u16` que caen dentro de código, no de estructuras |

En crudo (el contenedor `nflasha5` sin descomprimir) el barrido da además **un** `c7 f2 3f 59` en el offset
`0x3E7480` (`movt r9,#0x753f`) que **no** existe en ninguna de las 1 164 secciones descomprimidas: es ruido del
flujo LZ, no código (misma lección que las 9 de `av-cam.bin`, §5.2). Las cifras de la columna «crudo» son
proporcionales a su tamaño y no aportan sitios nuevos: el contenedor es comprimido, la verdad está en las secciones. `build/emu435/{usb,rec45}/nflasha5.bin` dan
**0** materializaciones de `0x753F`.

### 11.3 El único sitio real, con su VA de origen

```
8d9e8f86  40f28f11     movw r1, #0x18f
8d9e8f8a  4ff44452     mov.w r2, #0x3100      ; categoría
8d9e8f8e  0193         str r3, [sp, #4]
8d9e8f90  47f23f53     movw r3, #0x753f      ; id
8d9e8f94  1ff082fa     bl #0x8da0849c         ; = VA 0x68D49C (envío)
8d9e8f98  d4f89c31     ldr.w r3, [r4, #0x19c]
8d9e8fa4  d4f8a431     ldr.w r3, [r4, #0x1a4]  ; ← campo del autodisparador de la serie
8d9e8faa  d4f8b421     ldr.w r2, [r4, #0x1b4]  ; ← estado del autodisparador
8d9e8fae  d4f8bc31     ldr.w r3, [r4, #0x1bc]  ; ← retardo del autodisparador
```

**La instantánea es byte a byte la partición**: 16 páginas de 4 KiB de `libObj` están idénticas en RAM
(`VA 0x665000..0x674000`, K = PA − VA = `0x8D37B000`, comprobado con sha1 página a página; incluye el manejador
`0x66DE44` y el emisor `0x66DF90`), y los campos que el emisor lee en `[r4+0x1a4/0x1b4/0x1bc]` son **exactamente**
los del autodisparador que el motor del CFW manipula (`scripts/g57/focus_bracket_serie.py`). O sea: el emisor del
par es la propia `libObj` de la partición y la RAM no añade código nuevo.

**Lo que la instantánea no puede decir**: sus páginas no incluyen `.data`/`.rodata` de `libObj` (la tabla de 84 ids
`0x6948DC` y el pool `0x6925F8` **no están**; en su PA hay otra cosa: `"connect_req"` y `ef 08 00 00…`), así que no
sirve para ver qué suscripciones estaban vivas. Se barrió todo igual: 42 236 páginas, 17 804 vacías; **1 272**
idénticas por sha1 de página completa a 58 módulos distintos (`snapshot_modulos.py`) y **3 011** atribuibles con
firma de 16 B a páginas de los binarios barridos, más 5 864 a binarios crudos —kernel, busybox— (`snapshot_paginas.py`).
Lo que no se atribuye es dato (montón, pilas, buffers), no módulos nuevos: **ningún `0x753F` cae en página sin dueño**.

## 12. Corrección del veredicto: el respondedor está en `libObj`

### 12.1 La cadena, instrucción a instrucción

```
# 1) el bloque que la primera pasada leyó como «suscripción»
6922a8  47f23f50     movw r0, #0x753f        ; id de la RESPUESTA
6922ac  d249         ldr r1, [pc, #0x348]    ; → 0x6925F8 = 3f 75 00 31 (0x3100753F), 78 56 34 12
6922ae  0de4         b #0x691acc             ; cae en la cola común de ack
691acc  2246         mov r2, r4              ; 2.º argumento = el de la función (aquí 0)
691ace  fef7fdfe     bl #0x6908cc            ; constructor de ack

# 2) el constructor (gemelo de 0x4D4168: misma secuencia, 60 B distintos en llamadas/literales)
6908d2  8046         mov r8, r0              ; id
6908e0  4ff44451     mov.w r1, #0x3100       ; categoría
6908e4  4246         mov r2, r8              ; id
6908e8  4df62ae6     blx #0xde540            ; MWF::ObjMsg::ObjMsg(0x3100, id)
69090c  4ff47041     mov.w r1, #0xf000       ; valor OK  (rama de error: 69092c 4ff20101 movw r1,#0xf001)
690914  4ef67ae3     blx #0xdf00c            ; ParamStd_Template<int,7>(0xf000)
69091a  49f20251     movw r1, #0x9502        ; clave
690922  4ff642e4     blx #0xe01a8            ; MWF::ObjMsg::AddParam
69094c  fff78cff     bl #0x690868            ; envía (cola OSAL)
```

Los stubs están resueltos con `.dynsym`/`.rel.plt` (`addparam.py`): `0xde540` = `_ZN3MWF6ObjMsgC1Ejj`,
`0xdf00c` = `_ZN3MWF17ParamStd_TemplateIiLNS_5Param4TypeE7EEC1Ei`, `0xe01a8` = `_ZN3MWF6ObjMsg8AddParamEjRKNS_5ParamE`.
**Es el par exacto que espera el CMP de `0x66DE94`.**

### 12.2 Quién lo dispara (lo único que sigue abierto)

| Dato | Valor | Cómo se midió |
|---|---|---|
| Función contenedora | `0x691A10..0x69353C` (6 956 B) | `grafo.json` (FDE) |
| Llamadores de `0x691A10` | **1**: `0x69A204`@`0x69A3A8` | inversión de `grafo.json` |
| Argumentos en esa llamada | `r0 = r5` (id), `r1 = [r7,#0x14]` = **0** (`str r3,[r7,#0x14]` con `r3=0` en `0x69A232`) | desensamblado |
| Consecuencia | `cbnz r5` de `0x69090A` **no** se toma ⇒ `AddParam(0x9502, 0xF000)` | §12.1 |
| Naturaleza de `0x69A204` | constructor de estado/telemetría: cadenas `"SET STATUS FLAG"`, `"(CMD_ENB, RELAY)"`, `"(FocusState, FocusType, FocusWindow)"`, `"(CapDCF, CapDCFDir)"`, `"(CapSS, CapF, CapISO)"` | cadenas resueltas por `ldr r1,[pc,#…]; add r1,pc` |
| Llamadores de `0x6908CC` | **1**: `0x691A10`@`0x691ACE` | inversión de `grafo.json` |
| Guarda del bloque `0x6922A8` | no fijada: el `tbh` de `0x691A26` no da una base de tabla coherente con los 62 casos (6/62 destinos válidos al barrer bases) | `scripts/rea_753f/genericos.py`+§12.4 |

O sea: **la respuesta se puede construir dentro de `libObj`**; lo que falta por medir es qué hace que el
despachador reciba `0x753F` y quién llama a `0x69A204` en la cámara. Eso ya no es «buscar un binario»: es
alcanzabilidad en ejecución.

### 12.3 Los binarios que no estaban en los 15 grupos

| Qué | Dónde | Bytes | Resultado |
|---|---|---|---|
| `nflasha5` + 1 164 secciones (WBI1) | `fw321/…/dev/nflasha5`, `firmware/extracted/wbi321` | 42 293 120 + 172 998 656 | 1 sola materialización de `0x753F` (= `libObj` `0x66DF90`), §11 |
| `CX77500_*.bin`, `CX77501_*.bin` (11 ficheros, 11 sha256 distintos) | `build/cfw435/stage/pkg-4.35/firmware.tar` → `0110_backup/SYSMUSASHI-DSLR/DM_UUD3/` | 852 647 cada uno | **0** materializaciones de `0x753F`, `0x3100`, `0x9502`, `0xf000`; son respaldos de otro chip (`CX77500_E38`) |
| `nflasha5.bin` del emulador | `build/emu435/usb/`, `build/emu435/rec45/` | 62 914 560 | 0 `0x753F` |
| stage de los CFW 4.25…4.35, `pkg-*`, `final/`, árboles `build/grano-*`, `analysis/` | — | **2 002 binarios únicos, 19 707 946 096 B (19,7 GB)** | **276** materializaciones de `0x753F`, **todas** reducibles a lo ya sabido (§12.3.bis) |
| NAND qcow2 e imágenes del emulador (`build/emu43X/**`), 167 ficheros | — | — | **no** se leen: su contenido son las particiones ya barridas más los stage; 207 ficheros más > 512 MB y 2 `.journal` de HFS+ sin permiso (declarados) |

**§12.3.bis Qué son las 276 de fuera.** Ninguna añade respondedor: **116** son `c7 f2 3f 59`
(`movt r9,#0x753f`, el ruido LZ de `nflasha5`, §11.2), **68** son `47 f2 3f 50` (`movw r0,#0x753f`, el bloque de ack
`0x6922A8` dentro de los contenedores → `nflasha15` → `libObj`), **21** son `47 f2 3f 53` (el emisor `0x66DF90` en
las mismas copias), **50** son `47 f2 3f d8` (`movw r8,#0x753f`, dentro de imágenes ext2, un `.apk` y fuentes: dato,
no código), **7** `47 f2 3f 5a` (fuentes/odex), **9** `c7 f2 3f 50`, **4** `c7 f2 3f 5f`, **1** `c7 f2 3f 54`. Por
sitio: 211 en contenedores de paquete, 23 en particiones crudas/ext2, 9 en instantáneas `.mig` de QEMU (RAM del
emulador, que contiene `libObj`), 6 en los `nflasha5.bin` del emulador, 9 en `.bin`, 2 en recursos y 16 en el resto.
Las dos que más se repiten dentro de `libObj` (`0x66DF90`, `0x6922A8`) son las mismas del §2.2: el barrido fuera de
grupos **reproduce** el censo, no lo amplía.

### 12.4 Reproducción de esta segunda pasada

```sh
python3 scripts/rea_753f/barrido_wbi.py --autotest          # 0x753F no es imm12; decodificador vs Capstone
python3 scripts/rea_753f/barrido_wbi.py --json build/rea753f/wbi.json
python3 scripts/rea_753f/snapshot_modulos.py --json build/rea753f/snapshot.json   # páginas idénticas y K
python3 scripts/rea_753f/snapshot_paginas.py                                      # parejas y palabras empaquetadas
python3 scripts/rea_753f/genericos.py --csv reports/evidence/rea-753f-20261212/genericos-ack.csv
python3 scripts/rea_753f/verifica_constante.py                                    # censo independiente: 20
python3 scripts/rea_753f/barrido_fuera.py                                         # lo que quedó fuera de los 15 grupos
```
