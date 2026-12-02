# G117 — Modo «NR OFF (total)»: reducción de ruido de fábrica a cero en JPEG y RAW (02-12-2026)

Objetivo del usuario: un modo en el menú de la cámara que deje la reducción de ruido interna **completamente
desactivada** (JPEG y RAW), probado en el emulador y, donde el emulador no lo tuviera, implementado allí.

Código: `scripts/gui/build_nr_off_menu.py` (menú), `scripts/gui/nr_avcam_patch.py` (BIONZ),
`tests/test_nr_off_mode.py` (13 pruebas: estructura del menú y ejecución del parche en Unicorn).

## 1. Qué hay en el firmware (VERIFICADO en bytes)

**El ajuste y su cadena hasta el BIONZ.** `High ISO NR` es el único control de NR del disparo que la A6000
muestra en el menú (`StillHighISONR`, ProcessId `0x1c`, modelo `@M00F`, escritura `0x1e`, lectura `0x20`,
claves `0x17c`/`0x17e`; hijos `High/Normal/Low/Off` con valores 0/1/2/3 y tabla opción→valor `3,2,1,0`).
En `libObj.so` el valor se convierte en `VALUEID_HIGH_ISO_NR_{OFF,LOW,NORM,HIGH}` (`0xe41909…0xe41952`) y
viaja como `PARAMID_HIGH_ISO_NR_MODE` (`MSGID_SET_HIGH_ISO_NR_MODE_CMD`). El otro ajuste con «NR» en el
nombre, `Noise Reduction` (pid `0x2f`, 3 opciones «＋/Standard/−»), **no tiene modelo `@M00F`**: su
descriptor escribe la NVRAM `0x1070794` y no pasa por `CamMsgConv`.

**El productor de parámetros de NR en `av-cam`** (`[CAMERA_MAIN_YC]`, dirección = `0x43541000` + offset):

| función | qué escribe | cómo elige |
|---|---|---|
| `FUN_4389f900(out, ctx)` | 10 B de parámetros de NR (bloques `+0xb80`, `+0xb88`, `+0xb90` del bloque de ajustes) | `[ctx+0x84]` = 0/1/2; **cualquier otro valor → 10 ceros** (rama `else`, traza `NR::CalcOnOff: ApiIdx`) |
| `FUN_4389f834(out, ctx)` | otros 10 B (offset/clamp del sensor: `+0x43e…`, `+0xb3e…` por ApiIdx) | bits del ApiIdx `[ctx+0x48]`; **no mira `[+0x84]`** |
| `FUN_438a0058(out, ctx)` (`CalcSk`) | 0x24 B de parámetros | mismo patrón de tres niveles + rama de ceros |

Es decir: el núcleo **ya tiene** una posición «sin NR» (los ceros de la rama `else`), pero (a) solo para los
tres niveles y (b) `FUN_4389f834` sigue aplicando sus valores con el NR desactivado.

## 2. Cambio en el menú (offline, sin cámara)

`build_nr_off_menu.py` añade una **quinta opción** al ajuste: valor interno 3 (el de «Off») con etiqueta
propia, y deja los cuatro niveles originales intactos:

* `lib/CautionConfig.so` — nodo de datos `StillHighISONROffTotal` (vtable genérica `CmnViewSettingNode`),
  array de 5 hijos nuevo en un `PT_LOAD` añadido y `cmnViewSettingNodesNumOfStillHighISONRDefault` = 5.
* `lib/viewUnified2.so` — **4 B** en total: `D[0x1c]` nº de opciones (byte `0x15`) 4→5, nº de entradas de la
  tabla opción→valor (byte `0x21` del modelo) 4→5 y quinta entrada en su sitio (palabra `0x00000a45` de
  relleno detrás de `3,2,1,0`). Sin segmento nuevo: el fichero no crece.
* `share/app/string_<idioma>.uxc` — etiqueta «OFF (total)» en una ranura libre (fuera de las tres que usa
  `build_silent_menu_test`, G09).

## 3. Cambio en el BIONZ (`nr_avcam_patch.py`)

Tres enganches de 4 B (`b.w`) al prólogo de las funciones de arriba; su cueva (hueco G18, `0x43FB7F80`, a
cero en la base 3.21) hace: `ldr.w r3,[r1,#0x84]; cmp r3,#3` → **ceros** (10 B, 10 B y 0x24 B) y `bx lr`;
si el nivel es 0/1/2 reproduce el prólogo de fábrica y salta al cuerpo original, byte a byte.

## 4. Pruebas

`tests/test_nr_off_mode.py` — **13 passed**:

* estructura: 5 hijos con el nodo nuevo, vtable y propiedades (etiqueta, ayuda, valor 3), `viewUnified2` con
  5 opciones y tabla `3,2,1,0,3`, y **solo** esos 4 B distintos del original;
* `av-cam`: el parche valida los bytes originales, es idempotente y revierte;
* cuevas sin solape y dentro del hueco G18, que está a cero en la base;
* **Unicorn**: con `[ctx+0x84] = 3` las tres funciones dejan el bloque a cero y **no** entran en el cuerpo de
  fábrica; con 0/1/2 entran en él y no escriben (control negativo).

## 5. Arnés (MEDIDO)

Con el `/usr` parcheado (nodo de 5 hijos + los 4 B del descriptor + etiqueta nueva en los 25 idiomas) el
arnés arranca en frío (161 s, 76 fotogramas) y **el MENÚ abre**. Navegación medida: `MENU` abre el menú,
**el dial cambia de pestaña** (`dial_izq` desde la pestaña de configuración → pestaña de disparo) y
`izquierda/derecha` cambian de página; la pestaña de disparo, página 5, muestra «RR ISO Alta» y su selector.

**La quinta opción NO se pinta**: al bajar más allá de la cuarta el selector deja la vista en blanco (el
resto de la UI deja de dibujarse) con el invitado todavía vivo (1 056 fotogramas). El nodo y el descriptor son
correctos por bytes (lo comprueban las pruebas), así que el límite está en la vista: con 5 opciones necesita
algo más que el contador (`desc+0x15`) y el modelo (`+0x21`), probablemente el array de avisos por opción
(`desc+0x04`) o el propio recuento de la sección. Es el trabajo siguiente.

## 6. Límites

* `[ctx+0x84]` se ha identificado por su dominio (0/1/2 + rama de ceros) y por ser el parámetro que llevan las
  tres funciones; NO_VERIFICADO que sea exactamente el valor de `High ISO NR` que manda `libObj` (podría ser
  el de `Noise Reduction`, que no tiene modelo y va por NVRAM). Con 0/1/2 el parche es inerte, así que el
  fallo seguro es «el modo no hace nada», nunca «NR a medias».
* Sin cámara: nada instalado ni flasheado; el `.dat` no se ha construido.
* La etiqueta nueva ocupa una ranura de texto libre; el arranque con las ranuras escritas en todos los idiomas
  no se ha vuelto a medir tras el cambio de la tabla en su sitio.
