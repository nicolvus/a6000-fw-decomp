# G117 — Modo «NR OFF (total)»: reducción de ruido de fábrica a cero en JPEG y RAW (02-12-2026)

Objetivo del usuario: un modo en el menú de la cámara que deje la reducción de ruido interna **completamente
desactivada** (JPEG y RAW), probado en el emulador y, donde el emulador no lo tuviera, implementado allí.

Código: `scripts/gui/build_nr_off_menu.py` (menú), `scripts/gui/nr_avcam_patch.py` (BIONZ, 14 B),
`scripts/gui/isp/modelo.py` + `scripts/gui/harness/isp_web.py` (ISP emulado, CPU y shader),
`tests/test_nr_off_mode.py` (13 pruebas: menú, parche, Unicorn, LIRO VM, ISP y shader).

## 1. Qué hay en el firmware (VERIFICADO en bytes)

**El ajuste y su cadena hasta el BIONZ.** `High ISO NR` es el único control de NR del disparo que la A6000
muestra en el menú (`StillHighISONR`, ProcessId `0x1c`, modelo `@M00F`, escritura `0x1e`, lectura `0x20`,
claves `0x17c`/`0x17e`; hijos `High/Normal/Low/Off` con la tabla opción→valor `3,2,1,0`). En `libObj.so` el
valor se convierte en `VALUEID_HIGH_ISO_NR_{OFF,LOW,NORM,HIGH}` (`0xe41909…0xe41952`) y viaja como
`PARAMID_HIGH_ISO_NR_MODE` (`MSGID_SET_HIGH_ISO_NR_MODE_CMD`). El otro ajuste con «NR» en el nombre,
`Noise Reduction` (pid `0x2f`, 3 opciones «＋/Standard/−»), **no tiene modelo `@M00F`**: su descriptor
escribe la NVRAM `0x1070794` y no pasa por `CamMsgConv`.

**Funciones de NR en `av-cam`** (dirección = `0x43541000` + offset), todas leen el nivel en `[ctx+0x84]`:

| función | qué escribe | cómo elige |
|---|---|---|
| `FUN_4389f900(out, ctx)` | 10 B de parámetros de NR (bloques `+0xb80`, `+0xb88`, `+0xb90` de los ajustes) | 1 → `+0xb88`, 2 → `+0xb90`; **cualquier otro valor → ceros** (rama `else`, traza `NR::CalcOnOff: ApiIdx`) |
| `FUN_438a0058(out, ctx)` (`CalcSk`) | 0x24 B de parámetros | mismo patrón de tres niveles + rama de ceros |
| `FUN_4389f834(out, ctx)` | 10 B de offset/clamp del sensor (`+0x43e…`, `+0xb3e…`) | bits del ApiIdx `[ctx+0x48]`; **no mira el nivel** |

## 2. Cómo se gradúa el NR del núcleo (TRAZADO, 02-12-2026)

El nivel **no lo pone el menú**: lo calcula `FUN_438a1e04`, que es el único sitio que llama a las funciones de
NR (REA `procedure_references` de `FUN_4389f900` → una sola `UNCONDITIONAL_CALL` desde `0x438a2332`).
Con el contexto en `sp+0xb0` (`add r1, sp, #0xb0` antes de cada llamada), el tramo es:

| dirección | instrucción | qué hace |
|---|---|---|
| `0x438a1ef0` | `ldrh.w r3, [sp, #0x108]` | ISO efectivo (antes eligió `param+0x1b8`, `+0x2b14` o `+0x12c0+0x24`) |
| `0x438a1ef4` | `ldr r4, [r6, r2]` | objeto global de parámetros de imagen |
| `0x438a1ef6` | `ldrh r2, [r4, #0xc56]` | **umbral bajo** |
| `0x438a1efa` | `cmp r2, r3` / `bls` | ISO ≤ umbral bajo → nivel 0 |
| `0x438a1efe` | `ldrh r2, [r4, #0xc58]` | **umbral alto** |
| `0x438a1f06`/`0x438a1f08` | `movhi r3,#2` / `movls r3,#1` | por encima → 2; en medio → 1 |
| `0x438a1f0c` | `movs r3, #0` | rama «ISO bajo» |
| `0x438a1f0e` | `str r3, [sp, #0x134]` | **escribe el nivel**: `sp+0x134` = `ctx+0x84` |

Consecuencia: con el nivel en 0 las tres funciones toman su rama de ceros, y el nivel 0 se alcanza **solo por
ISO**. El menú `High ISO NR` no alimenta este cálculo (su efecto conocido es la NVRAM `0x1070107`), así que un
modo «Off» que dependiera del menú sería inerte en ISO alto. El modo, por tanto, se implementa anulando el
nivel en su origen.

## 3. Cambio en el BIONZ (`nr_avcam_patch.py`) — 14 B

* `0x438A1F0E` (4 B: `4d934ea8` = `str r3,[sp,#0x134]` + `add r0,sp,#0x138`) → `b.w 0x43FB7F80`.
* Cueva en el hueco G18 (`0x43FB7F80`, a cero en la base 3.21, 10 B): `movs r3,#0` · `str r3,[sp,#0x134]` ·
  `add r0,sp,#0x138` · `b.w 0x438A1F12`.

Las tres ramas del cálculo convergen en ese `str`, de modo que el nivel de NR del núcleo queda en **0 para
cualquier ISO**: JPEG y RAW, en foto y vídeo. `apply_bytes` es idempotente, valida los bytes originales y
`restore_bytes` los devuelve; `allowed_addresses` declara los 14 B tocados.

## 4. Cambio en el menú (offline, sin cámara)

`build_nr_off_menu.py` **renombra la opción «Off» del ajuste a «OFF (total)»** para que el modo sea explícito
en pantalla, sin tocar la estructura del ajuste (6 tripletas, mismas claves y valores):

* `lib/CautionConfig.so` — etiqueta de `cmnViewSettingPropertyListStillHighISONROff`: `0x0204E109` →
  `0x0204F3DF` (**2 B**; la ayuda `0xF00F` y los valores `0xf/0x10` no cambian).
* `share/app/string_<idioma>.uxc` — «OFF (total)» en una ranura libre (fuera de las tres de
  `build_silent_menu_test`, G09), en los 25 idiomas reescribibles.

Se descartó añadir una **quinta** opción al ajuste (contadores `desc+0x15`/modelo `+0x21` a 5 y tabla
`3,2,1,0,3` en la palabra de relleno): el nodo y el descriptor quedaban correctos por bytes y el arnés
arrancaba con ellos, pero **la vista se quedaba en blanco** al bajar de la cuarta opción. La vista necesita
algo más que esos dos contadores (probablemente el array de avisos `desc+0x04`, de 4 entradas).

## 5. Etapa de NR del ISP emulado

El modelo no tenía NR (fila 7 de la tabla de etapas: NO_VERIFICADO). Ahora tiene `nr_aplica(rgb, nivel)` con el
valor de la NVRAM como nivel: **0 OFF (peso 0)**, 1 Bajo 0,15, 2 Normal 0,35, 3 Alto 0,65 — mezcla con un
gaussiano separable 1-4-6-4-1 (APROX hasta medir la fuerza real con ARW a ISO alto), aplicada **antes** del
realce. `ajustes_desde_nvram` lee el id `0x1070107` y devuelve `nr`; sin ese id no hay etapa (compatibilidad).

El shader de la vista en vivo aplica la misma etapa: `nrw` = `NRP[nr]` (0/0,15/0,35/0,65) mezcla el mismo
gaussiano con borde repetido antes de Detail, y solo cuesta 25 muestras cuando `nr > 0`. Validado sin
navegador con `glslangValidator`; el caso `ruido` de `prueba_shader.py` compara shader con CPU en cuanto haya
Chromium.

## 6. Medido en el arnés (02-12-2026)

Cadena completa, con capturas en `reports/evidence/g117-nr-off/`:

1. `MENU` abre; la pestaña de disparo, página **5**, muestra «RR ISO Alta» = «Normal» (`menu-rr-iso-alta.png`).
2. Al abrir el selector aparecen **Normal / Bajo / OFF (total)** — la etiqueta nueva sustituye a
   «Desactivar» (`selector-off-total.png`, `selector-bajo-y-off-total.png`).
3. Al elegir «OFF (total)» el invitado escribe **una sola** entrada de NVRAM: **`0x1070107`: `02` → `00`**
   (`nvram-antes.json` / `nvram-despues.json`). Es decir: **«Off» = 0**, «Bajo» = 1, «Normal» = 2, «Alto» = 3.
4. El ISP emulado lee ese id: `GET /isp/estado?perfil=0` → `nr = 0`, y `modelo.aplica` con `nr = 0` **no
   aplica ninguna etapa de ruido**.

## 7. Pruebas

`tests/test_nr_off_mode.py` — **13 passed** (36 con `tests/test_gui_isp.py`, 5 saltadas):

* menú: la etiqueta cambia y **solo 2 B** del `CautionConfig.so` de Sony; la ayuda y los valores siguen; la
  ranura de texto está libre y fuera de las de G09;
* `av-cam`: valida los bytes originales (`4d934ea8`), es idempotente y revierte; la cueva cabe en el hueco G18
  y `allowed_addresses` declara solo los 14 B;
* **Unicorn**: la cueva escribe 0 en `[sp+0x134]`, deja `r0 = sp+0x138` y devuelve el flujo a `0x438a1f12`
  (partiendo de `r3 = 2`, la rama «Alto»); con nivel 0 en el binario **original** `FUN_4389f900` no usa los
  bloques `+0xb88`/`+0xb90` y escribe ceros; `FUN_4389f834` escribe lo mismo con nivel 0 y 2;
* **LIRO VM** (el av-cam real ejecutado en Unicorn con liro.ko emulado): el binario parcheado arranca **igual**
  que el de fábrica — 113 `CRE_TSK`, 80 colas, «Liro Start», CamMgr esperando en `0x30001`, cero errores;
* ISP: `OFF (total)` no toca la imagen, `−` sí, la nitidez decrece de `＋` a `OFF` de forma monótona; el shader
  compila y usa el mismo núcleo y el mismo orden (antes de Detail).

## 8. Límites

* El parche **no consulta el menú**: no hay canal desde `High ISO NR` hasta el cálculo del nivel (ver §2). El
  menú sigue escribiendo su NVRAM y el ISP emulado lo refleja, pero el NR del núcleo está a cero con cualquier
  ajuste. Si se quisiera un modo «con NR» y otro «sin NR» haría falta identificar el campo del ajuste dentro de
  `av-cam` (los candidatos del objeto de ajustes no están confirmados).
* Umbrales `+0xc56`/`+0xc58` sin leer en ejecución: no se conoce su valor, solo que existen y que el nivel sale
  de comparar el ISO con ellos.
* El shader aplica un NR **aproximado** (gaussiano 1-4-6-4-1 con pesos sin calibrar contra ARW reales).
* Sin cámara: nada instalado ni flasheado; el `.dat` del CFW no se ha construido. Falta la prueba en cámara
  (JPEG+RAW a ISO alto comparando con el firmware de fábrica).

## Corrección 03-12-2026 (auditoría previa a cámara)
- La cueva ya **no fuerza nivel 0 siempre**: lee `High ISO NR` del Backup (`0x1070107`) y solo con «OFF (total)» (0) escribe nivel 0; con High/Normal/Low, o si la lectura falla (0xFF), conserva el nivel por ISO de fábrica.
- La cueva pasó de `ZONA_G18+0x100` a `+0x500` (46 B): la anterior caía dentro del código de Film (`+0x10…+0x2d0`). Prueba `test_film_y_nr_se_aplican_juntos_en_cualquier_orden_sin_pisarse`.
- Sin medir en cámara: que el Backup `0x1070107` valga 0 con «OFF (total)» en el cuerpo real (medido solo en el arnés).
