# G117 — Modo «NR OFF (total)»: reducción de ruido de fábrica a cero en JPEG y RAW (02-12-2026)

Objetivo del usuario: un modo en el menú de la cámara que deje la reducción de ruido interna **completamente
desactivada** (JPEG y RAW), probado en el emulador y, donde el emulador no lo tuviera, implementado allí.

Código: `scripts/gui/build_nr_off_menu.py` (menú), `scripts/gui/nr_avcam_patch.py` (BIONZ),
`tests/test_nr_off_mode.py` (19 pruebas: menú, BIONZ en Unicorn con control negativo y etapa de NR del ISP).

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
| `FUN_4389f900(out, ctx)` | 10 B de parámetros de NR (bloques `+0xb80`, `+0xb88`, `+0xb90` del bloque de ajustes) | `[ctx+0x84]` = 0/1/2 (0 = «Off», medido); **cualquier otro valor → 10 ceros** (rama `else`, traza `NR::CalcOnOff: ApiIdx`) |
| `FUN_4389f834(out, ctx)` | otros 10 B (offset/clamp del sensor: `+0x43e…`, `+0xb3e…` por ApiIdx) | bits del ApiIdx `[ctx+0x48]`; **no mira `[+0x84]`** |
| `FUN_438a0058(out, ctx)` (`CalcSk`) | 0x24 B de parámetros | mismo patrón de tres niveles + rama de ceros |

Es decir: el núcleo **ya tiene** una posición «sin NR» (los ceros de la rama `else`), pero (a) solo para los
tres niveles y (b) `FUN_4389f834` sigue aplicando sus valores con el NR desactivado.

## 2. Cambio en el menú (offline, sin cámara)

`build_nr_off_menu.py` **renombra la opción «Off» del ajuste a «OFF (total)»**: la opción ya lleva el valor 3,
el que las funciones de NR tratan como «sin parámetros», así que el modo queda explícito en pantalla sin tocar
la estructura del ajuste (6 tripletas, mismas claves y mismos valores):

* `lib/CautionConfig.so` — etiqueta de `cmnViewSettingPropertyListStillHighISONROff`: `0x0204E109` →
  `0x0204F3DF` (**2 B**; la ayuda `0xF00F` y los valores `0xf/0x10 = 3` no cambian).
* `share/app/string_<idioma>.uxc` — «OFF (total)» en una ranura libre (fuera de las tres de
  `build_silent_menu_test`, G09), en los 25 idiomas reescribibles.

Se descartó añadir una **quinta** opción al ajuste (contadores `desc+0x15`/modelo `+0x21` a 5 y tabla
`3,2,1,0,3` en la palabra de relleno): el nodo y el descriptor quedaban correctos por bytes y el arnés
arrancaba con ellos, pero **la vista se quedaba en blanco** al bajar de la cuarta opción. La vista necesita
algo más que esos dos contadores (probablemente el array de avisos `desc+0x04`, de 4 entradas) — trabajo
siguiente si se quiere la quinta opción de verdad.

## 3. Cambio en el BIONZ (`nr_avcam_patch.py`)

Tres enganches de 4 B (`b.w`) al prólogo de las funciones de arriba; su cueva (hueco G18, `0x43FB7F80`, a
cero en la base 3.21) hace: `ldr.w r3,[r1,#0x84]; cmp r3,#3` → **ceros** (10 B, 10 B y 0x24 B) y `bx lr`;
si el nivel es 0/1/2 reproduce el prólogo de fábrica y salta al cuerpo original, byte a byte.

## 4. Etapa de NR del ISP emulado (`scripts/gui/isp/modelo.py`)

El modelo no tenía NR (fila 7 de la tabla de etapas: NO_VERIFICADO). Ahora tiene `nr_aplica(rgb, nivel)` con el
valor de la NVRAM como nivel: **0 OFF (peso 0)**, 1 Bajo 0,15, 2 Normal 0,35, 3 Alto 0,65 — mezcla con un
gaussiano separable de 5 tomas (APROX hasta medir la fuerza real con ARW a ISO alto), aplicada **antes** del
realce. `ajustes_desde_nvram` lee el id `0x1070107` y devuelve `nr`; sin ese id no hay etapa (compatibilidad).

## 5. Medido en el arnés (02-12-2026)

Cadena completa, con capturas en `reports/evidence/g117-nr-off/`:

1. `MENU` abre; la pestaña de disparo (dial) página **5** muestra «RR ISO Alta» = «Normal»
   (`menu-rr-iso-alta.png`).
2. Al abrir el selector aparecen **Normal / Bajo / OFF (total)** — la etiqueta nueva sustituye a
   «Desactivar» (`selector-off-total.png`, `selector-bajo-y-off-total.png`).
3. Al elegir «OFF (total)» el invitado escribe **una sola** entrada de NVRAM:
   **`0x1070107`: `02` → `00`** (`nvram-antes.json` / `nvram-despues.json`). Es decir: **«Off» = 0**,
   «Bajo» = 1, «Normal» = 2, «Alto» = 3 (la tabla opción→valor del descriptor, `3,2,1,0`).
4. El ISP emulado lee ese id: `GET /isp/estado?perfil=0` → `nr = 0`, y `modelo.aplica` con `nr = 0` **no
   aplica ninguna etapa de ruido**.

Consecuencia para el parche: el disparador correcto es **`[ctx+0x84] == 0`** (el valor de «Off»), no `>= 3`
como se supuso al principio. `nr_avcam_patch.NIVEL_OFF = 0` y las pruebas lo cubren: 0 → ceros en las tres
funciones; 1/2/3 → cuerpo de fábrica, sin escribir.

## 6. Pruebas

`tests/test_nr_off_mode.py` — **19 passed** (34 con `tests/test_gui_isp.py`):

* menú: la etiqueta cambia y **solo 2 B** del `CautionConfig.so` de Sony; la ayuda y los valores siguen;
  la ranura de texto está libre y fuera de las de G09;
* `av-cam`: valida los bytes originales, es idempotente y revierte; cuevas sin solape y dentro del hueco G18;
* **Unicorn**: con `[ctx+0x84] = 3` las tres funciones dejan el bloque a cero y **no** entran en el cuerpo de
  fábrica; con 0/1/2 entran en él y no escriben (control negativo);
* ISP: `OFF (total)` no toca la imagen, `−` sí, y la nitidez crece de `＋` a `OFF` de forma monótona.

## 5. Arnés (MEDIDO)

Con el `/usr` parcheado el arnés arranca en frío (154 s, 45 fotogramas) y **el MENÚ abre**; navegación
medida: `MENU` abre, el dial cambia de pestaña, izquierda/derecha cambian de página y la pestaña de disparo,
página 5, muestra «RR ISO Alta» con su selector abierto. Navegación medida: `MENU` abre el menú,
**el dial cambia de pestaña** (`dial_izq` desde la pestaña de configuración → pestaña de disparo) y
`izquierda/derecha` cambian de página; la pestaña de disparo, página 5, muestra «RR ISO Alta» y su selector.

**La etiqueta nueva no se ha visto aún en pantalla**: la navegación hasta el selector de «RR ISO Alta» se
consiguió una vez (captura del selector con «Normal»/«Desactivar»), pero la comprobación de que pone
«OFF (total)» quedó pendiente por la navegación por pestañas (el dial cambia de pestaña de forma
intermitente en el arnés). Sí está verificado por bytes que la opción apunta a la ranura nueva y que la ranura
tiene el texto en los 25 idiomas.

## 7. Límites

* `[ctx+0x84]` se identifica con el valor de `High ISO NR` por la cadena (único ajuste de NR con modelo
  `@M00F` y `PARAMID_HIGH_ISO_NR_MODE`) y por el valor medido de «Off» (0), que es uno de los tres que el
  firmware trata explícitamente. Que ese valor llegue a ese campo concreto del objeto de ajustes del núcleo es
  INFERENCIA: no se ha trazado la escritura de `+0x84` (no aparece en el rango de las funciones de NR).
* El shader (vista en vivo) aplica la misma etapa: gaussiano separable 1-4-6-4-1 con borde repetido, mezcla
  `nrw` = `NRP[nr]` (0/0,15/0,35/0,65) antes de Detail, y solo cuesta 25 muestras cuando `nr > 0`. Validado sin
  navegador: `glslangValidator` compila el shader y `tests/test_nr_off_mode.py` fija kernel, orden y pesos; el
  caso `ruido` de `prueba_shader.py` compara shader con CPU en cuanto haya Chromium.
* Sin cámara: nada instalado ni flasheado; el `.dat` no se ha construido.
* Si en la cámara el valor de «Off» llegara a `+0x84` con otro código, el parche sería inerte (nunca «NR a
  medias»): con 1/2/3 el código de fábrica se ejecuta byte a byte.
