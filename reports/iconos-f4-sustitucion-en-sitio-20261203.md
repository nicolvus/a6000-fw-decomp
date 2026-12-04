# F4/ICON-1 — iconos de Film y PP sin cuelgue: sustituir imágenes de Sony **en su sitio** (03-12-2026)

**Fecha:** 03-12-2026 · **Estado:** método cambiado, verificado por bytes y **aprobado en el emulador de máquina completa** (1 arranque, menú, Fn ×3 y foto; 0 `assert` y 0 `osd_pin send failed`); regresión en `tests/test_iconos_f4.py` (falla con el método viejo, pasa con el nuevo). **Nada instalado en la cámara.**
**Cierra:** CAM-394 / ICON-1 (la parte de iconos; queda la prueba física).
**Fuentes:** `image_cmn_169.uxc` de la 3.21 (`firmware/extracted/fw321/…/nflasha15_unpacked_unpacked/share/app/`), `build/cfw428-SA3/` (build con iconos), `build/cfw428-SA3-emu/` (paquete de prueba para el emulador), NAND sellada de la escalera, `~/Documents/omicron-emulator` (lectura), [`g111`](../docs/gui/g111-film-receta-gui-iconos.md) §3/§7–§15, [`reports/film-iconos-423-emulador-20261203.md`](film-iconos-423-emulador-20261203.md).

## 1. Causa (CAM-394)

Los iconos propios se metían en `image_cmn_169.uxc` **añadiendo registros**: `uxc_imagenes.anade` buscaba ranuras vacías (de la última hacia atrás), escribía descriptores nuevos y **reconstruía el fichero entero** (registros en orden de id y todos los datos movidos). Medido con los mismos 53 iconos sobre el fichero de Sony:

| método | tamaño | Δ | ids | bytes de Sony que siguen en su sitio |
|---|---|---|---|---|
| Sony 3.21 | 25 204 848 | — | `0xc000…0xdc97` | — |
| `crece` (el que se usaba) | 25 251 144 | **+46 296** | `0xdb59, 0xdb58, 0xd9ea…` (ranuras vacías) | **1 023 709 de 25 204 848** |
| `reemplaza_iconos` (nuevo) | 25 204 848 | **0** | 53 ids de Sony (`0xd628, 0xd9d4, 0xd791…`) | 25 161 757 |

Evidencia del fallo en la cadena anterior: el paquete **4.24**, que se colgó en cámara al pulsar Fn, lleva `image_cmn_169.uxc` de **25 333 056 B** (`build/cfw_424/files/share/app/image_cmn_169.uxc`, +128 208 B sobre Sony, con los iconos de la A7S además); el 4.25, que funciona, lleva el de Sony byte a byte. En QEMU la 4.13 daba `E/stella: assert src/ResourceManager.cpp(954)` ×5 en la primera vista y la bisección `--iconos-nativos` (mismos nodos, `.uxc` de Sony) pintaba la interfaz: **el problema era el `.uxc` reescrito, no el enlace de los nodos** ([G111 §7–§12](../docs/gui/g111-film-receta-gui-iconos.md), [escalera emulada](film-pb-1-wbi-escalera-emulada-20261129.md)).

## 2. Qué hace `omicron-emulator` (auditoría de la referencia)

`cfw/a7rv-menu/replace/tools/uxd.py` (+ `REPLACE.md`, `REVIEW-a7rv6.md`) es el único sitio del clon que toca `image_cmn_169.uxc`, y lo hace así:

* **Formato**: `uxd\x07`, banco en `+0x0a`, cuenta en `u32 +0x0c & 0x1fff`, tabla `u16` de palabras desde `+0x10`; descriptor en `base + 4·palabra` (`base = align4(16 + 2·cuenta)`), con `key u32`, `flags u32` (`0xC0000000` plano, `0xC8000000` nine-patch), `w`, `h`, `longitud u32` y `desplazamiento u32` (en los nine-patch, longitud y desplazamiento en `+32` y `+36`); datos en `at + 4 + desplazamiento`; flujo = bloques `0xF0` LZ77 de 4096 B de salida, RGBA4444 LE, fila = ancho redondeado a 16. **Es el mismo formato que ya tenía `uxc_imagenes.py`**; la diferencia no es el formato.
* **Método**: `uxd.replace(img, rid, px, w, h)` **sobrescribe el flujo de un registro que ya existe**. El flujo nuevo tiene que ser **igual o más corto**; se actualizan longitud y w/h y **los bytes que sobran se quedan donde estaban** («never parsed, the length bounds the read»). `REPLACE.md` §5 lo cuantifica en el paso a7rv-3: 20 218 B cambiados, **solo bytes de flujo y el campo de longitud**, mismo tamaño de fichero. **No añaden registros ni ids nuevos**: los iconos son los de Sony, repintados.
* **Condiciones de su reseña** (`REVIEW-a7rv6.md` §3, «SAFE WITH CONDITIONS»): decodificador estricto propio (etiqueta por bloque, referencias dentro del bloque, cada bloque no final de exactamente 4096 B, salida = `stride16(w)·h·2`, bytes consumidos = longitud del descriptor), 6 009 registros byte a byte, 28 tocados que decodifican y **conservan w/h, flags y comienzo del flujo con longitud nueva ≤ vieja**, ningún byte después del flujo nuevo cambiado y **todo rasgo de los flujos nuevos presente en los de Sony** (longitudes, copias solapadas, distancia máxima, posición del terminador, relleno de bloque). Y una condición explícita: «Hardware LDEC: el emulador sustituye `/dev/ldec`; la conformidad es la evidencia, pero solo la cámara prueba el decodificador».
* **Un detalle que confirma el diagnóstico**: su decodificador también encuentra un descriptor raro (`0x1c97`) y lo deja **idéntico**; nunca reordenan ni reparten el fichero.

## 3. Qué se ha cambiado en el proyecto

`scripts/gui/uxc_imagenes.py`:

* **`reemplaza(d, pares)` / `reemplaza_iconos(d, imagenes, ocupadas)`**: el método de omicron. Elige registros `0xc0` **del mismo tamaño** (70×60), con flujo **igual o mayor**, y **cuyo id ninguna biblioteca referencia** (`ocupadas`, lo que ya calcula `iso_ui_recursos.refs_recurso`), con reparto por mejor ajuste. Después de escribir comprueba que lo leído es la imagen (±8 por canal, RGBA4444).
* **`anade`** (el nombre que llama `build_cfw_film.iconos_fn`) pasa a ser `reemplaza_iconos`. **`crece`** conserva el método viejo solo para reproducir el fallo.
* **`conformidad(d, ids)`**: el decodificador estricto de la reseña (bloques, terminador, bits de flags sobrantes, salida y consumo exactos).
* **`esqueleto(nuevo, sony)`**: lo que habilita el paquete — mismo tamaño, misma cabecera y tabla, mismos descriptores y posiciones, longitudes ≤ viejas, ningún byte cambiado fuera de los flujos y su campo de longitud, los 90 C8 intactos y los flujos tocados conformes.

`scripts/gui/reempaqueta_cfw.py`: el veto de CAM-394 deja de ser absoluto **solo** para `share/app/image_cmn_169.uxc` y **solo** si `esqueleto` da una lista vacía **y** el SHA-256 de ese fichero está en `analysis/gui/f4-iconos/emulador-aprobado.json` (se escribe únicamente con la prueba del emulador aprobada). `image_Fn_Menu_169.uxc` sigue vetado sin excepción.

Los nodos no cambian: cada opción sigue llevando la propiedad `1` con el id de imagen (`build_pp_menu.ICONOS`), pero ahora el id es **uno de Sony** que ya existía en la base de datos.

## 4. Verificación por bytes del artefacto de build

`build/cfw428-SA3` = `build_cfw_film.py --version 4.28 --funciones film,pp,exfine,nr,fb --pp --iconos` (base 4.25, 53 iconos: 42 de Film + 11 del selector PP). `analysis/gui/f4-iconos/verifica_uxc.py` sobre su `image_cmn_169.uxc`:

| comprobación | resultado |
|---|---|
| tamaño | 25 204 848 B = el de Sony (`mismo_tamano: true`) |
| SHA-256 | `169cafaa01ce14e7a8ad53f516a844cb574d8ce241ea6dd9e42ec0f3a950bcc1` (Sony `3eb42cd4…bed7c`) |
| registros tocados | 53 (`0xc345, 0xc346, 0xc462, 0xc463, 0xc464, 0xc465, 0xc721, 0xc92e…0xdc71`) |
| bytes cambiados | 43 091, **0 fuera de los flujos y de su campo de longitud** |
| conformidad de los 5 947 registros | `[]` (bloques de 4096 salvo el último, terminador con bits de flags a cero, consumo = longitud) |
| nine-patch C8 | **90 intactos** (descriptor de 40 B y flujo) |
| `image_Fn_Menu_169.uxc` | no va en `files/`: queda el de Sony (`d56c4e5f…`) |

`image_cmn_169.uxc` del paquete de prueba: `build/cfw428-SA3-emu/firmware.tar` = `89627f0894c23a97ec330e3765f00f13defe7758a25fdf6ab348677c611b7e9f` (base `build/cfw425/firmware.tar` = el 4.27 instalado); `.dat` de ese tar `c664610d3c996646d21a7f74dc7fbd18b560d3ef6a170f8e8297a28c4b567576` (empaquetado de prueba, ver §7).

## 5. Emulador de máquina completa

Todo dentro de `harness.bloqueo()` (cola con ticket de SA-0), un QEMU por sesión. Paquete probado: `build/cfw428-SA3-emu/firmware.tar`
(`89627f08…b9f`), **byte a byte** el que produce ahora `reempaqueta_cfw.py` con la aprobación puesta (`build/cfw428-SA3-oficial/firmware.tar`,
mismo SHA-256 y mismo `.dat` `c664610d…576`).

### 5.1 Escalera BIS: sella y reanuda (`analysis/gui/f4-iconos/prueba_escalera.py`)

`build/emu/SA3-iconos/escalera/escalera.json` → `"sellada": true`, tres pasos (`prof` `0x800523a4`, `prof` `0x800523ac`, `WBI0 MODE#11` `0x800523b4`) y
`nflasha5.bin` volcado (62 914 560 B). La captura del sellado (`build/emu/SA3-iconos/escalera/pantalla.png`) tiene la misma luz que la de la 4.25
(media 8,2 frente a 8,9; 5,2 % de píxeles claros frente a 5,6 %): **la interfaz se pinta**, no hay pantalla negra como en la 4.13 de CAM-394.

### 5.2 Menú y carpeta «Film Simulation» (`build/emu/SA3-fn/`)

Sesión con SD (`analysis/gui/f4-iconos/prueba_iconos.py`): 4 diálogos de primera vez, MENU abre en la página 0 de Shooting y `right` recorre las
páginas; la **10** muestra «Picture Profile | Film Simulation | CFW | e-Front Curtain Shut On» (`11-menu-pag-10.png`). `up`×20 + `down`×3 + `ret`
abre la carpeta: «Film Simulation / Fujifilm / Fujifilm Sim / B/N / Grano» (`14-menu-abre-carpeta.png`). Al entrar en una fila sale el modal
**«This function is currently disabled»** (`15-film-abre-fila.png`): es el fallo **F1 de SA-1** (pids de PP contiguos que se comen la carpeta «CFW»
y dejan Film en gris), corregido en su rama **después** de esta build; no es un problema de los iconos y por eso la lista con los 42 iconos no se pudo
abrir en esta sesión. Menú abierto y cerrado y **Fn tres veces** (abrir, bajar, cerrar) sin reinicio (`24-fn-1.png`…`28-fn-2-abajo.png`).

### 5.3 Foto, Fn ×3 y ausencia de cuelgue (`build/emu/SA3-foto/`)

La misma NAND sellada, con «Release w/o Lens» → **Enable** (página 9 del menú, `03-release-w-o-lens.png`) para que el disparador no pida objetivo:

| criterio | valor |
|---|---|
| arranques (`power-on (DDR…`/`after OFF_BY_BIS`) | **1** |
| diálogos de primera vez | 4 |
| Fn abierto/cerrado | **3 veces** (`10-fn-1.png`…`18-fn-3-cierra.png`) |
| foto | **`DCIM/100MSDCF/DSC00001.JPG`** (`20-tras-foto.png`) |
| `assert`/`BUG`/`wdt`/`ResourceManager` en el log del kernel | **0** (`dmesg.txt`) |
| `osd_pin send failed` | **0** |

Antes de esta sesión hubo otra igual (`build/emu/SA3-fn2/`) que dio los mismos ceros pero se quedó sin foto por el aviso de objetivo; allí el contador
de arranques marcaba 3 porque sumaba la subcadena «first power-on» de dos líneas del PMIC: el criterio correcto (y el que usa `aprueba_emulador.py`)
es `power-on (DDR…` + `power-on after OFF_BY_BIS`, que da **1**.

`analysis/gui/f4-iconos/aprueba_emulador.py` exige esos valores y escribió `analysis/gui/f4-iconos/emulador-aprobado.json` con el SHA-256
`169cafaa…bcc1` del `.uxc`: **solo ese fichero** habilita a `reempaqueta_cfw.py` a dejar pasar un `.uxc` de imágenes distinto del de Sony.

### 5.4 Ruta del menú (para el arnés de SA-0)

* MENU abre en la **página 0 de la pestaña Shooting**; `right` = página siguiente (10 páginas hasta la del CFW en esta build).
* Página **9**: `Zoom Setting`, `AF…`, `FINDER/MONITOR`, **`Release w/o Lens`** (4.ª fila), `AF w/ shutter`.
* Página **10**: `Picture Profile`, **`Film Simulation`** (3.ª fila), `CFW`, `e-Front Curtain Shut`.
* `up`×20 (tope) + `down`×n + `ret` abre el renglón n; en la carpeta, `ret` sobre una fila es lo que abre la lista de valores.

## 6. Regresión

`tests/test_iconos_f4.py` (11 pruebas):

* `test_anade_no_cambia_el_tamano_ni_el_esqueleto` — **la que falla con el método viejo**: exige mismo tamaño, cabecera y tabla iguales, mismos descriptores salvo la longitud y los 5 947 registros.
* `test_los_90_c8_y_lo_no_tocado_quedan_byte_a_byte`, `test_solo_cambian_flujos_y_longitudes`, `test_los_flujos_nuevos_conforman_como_los_de_sony`, `test_cada_icono_se_lee_igual_que_se_escribio`, `test_los_ids_son_de_sony_y_ninguna_biblioteca_los_referencia`.
* `test_la_aprobacion_del_emulador_es_lo_unico_que_relaja_reempaqueta` — el veto y su única excepción.
* Con un `.uxc` sintético (sin firmware): ida y vuelta, errores de capacidad/tamaño/formato y caracterización de `crece` frente a `anade`.

`pytest tests/test_iconos_f4.py` → **11 pasan** (45 s: codifica los 53 iconos). `ruff` sin avisos nuevos en `scripts/gui/uxc_imagenes.py`,
`scripts/gui/reempaqueta_cfw.py` y el de pruebas.

**Falla antes, pasa después** (`analysis/gui/f4-iconos/regresion_antes.py`, cargando el `uxc_imagenes.py` de `HEAD` como módulo):

```
módulo cargado: /tmp/f4/uxc_imagenes_viejo.py tiene `crece`: False
tamaño con el método viejo: 25251144 Sony: 25204848 delta: 46296
FALLA (lo esperado): el .uxc no puede cambiar de tamaño (CAM-394)
```

y con el módulo actual la misma prueba pasa (es la que exige tamaño idéntico, cabecera y tabla iguales y los 5 947 registros).

## 7. Límites

* **Nada probado en la cámara.** El paquete de prueba (`build/cfw428-SA3-emu/`) no está aprobado para instalar: lo que se instala es el `.dat` de `reempaqueta_cfw` con autorización expresa.
* **El decodificador de hardware (LDEC) no está probado**: en el emulador lo sustituye un modelo. La conformidad de los flujos es la misma evidencia que acepta `omicron-emulator`, pero solo la cámara la confirma.
* Los ids elegidos son registros de Sony que **ningún fichero de `/usr` menciona como literal `0x0205xxxx`**; una referencia calculada en tiempo de ejecución (base + índice) no se puede descartar en estático.
* El reparto depende de la capacidad de los registros de Sony (máximo del flujo propio 1 034 B; 65 ranuras candidatas de 70×60 con ≥ 1 200 B). Un icono nuevo más grande puede no caber: en ese caso `reemplaza_iconos` falla en vez de crecer el fichero.
* **La lista de opciones con los 42 iconos no se pudo abrir en el emulador con esta build**: al entrar en una fila de Film sale el modal «This
  function is currently disabled» (fallo F1 de SA-1, arreglado en su rama después de construir este paquete). Lo que sí queda probado en el emulador es
  que el `.uxc` con iconos **no cuelga**: escalera sellada, interfaz pintada, menú, carpeta «Film Simulation», Fn ×3 y foto, con 0 asserts y 0
  `osd_pin`. El dibujo del icono en una casilla ya estaba medido en el arnés de G111 §15.2 (`docs/gui/img/g111-fn-icono-centrado.png`).
* `verifica_cfw424.py` con la 4.25 como base da `todo_ok: false` **solo** porque su `miembros_cambiados` exige que aparezca también `nflasha3`, y aquí es idéntico al de la base
  (mismas funciones): todas las comprobaciones `avcam.*` pasan. Es de SA-6 ajustarlo a subconjunto.
* `docs/CORRECTIONS.md`/`docs/OPEN-QUESTIONS.md` no se regeneraron en este commit: en el worktree compartido el grafo incluye documentación sin commitear de otros agentes y la
  regeneración produce 456 líneas de reordenación ajena (y `tests/knowledge` ya falla por evidencias de `docs/capture/*` de otros). Regenerar al integrar, con la revisión del
  registro de triaje.
* Falta la prueba de **cambio de icono al girar la rueda** (Off → look → otro look → Off) y de `PP1 → PP2` en la cámara y en el emulador con capturas por paso.

## 8. Evidencia

| ruta | qué es |
|---|---|
| `analysis/gui/f4-iconos/analiza_uxc.py` | anatomía del `.uxc` de Sony (cuenta, base, sellos, formatos, tamaños) |
| `analysis/gui/f4-iconos/tokens_uxc.py` | repertorio de tokens de Sony (39 295 bloques) y de un flujo propio |
| `analysis/gui/f4-iconos/refs_imagenes.py`, `alinea_uxc.py` | ids referenciados, alineación de flujos, capacidad de las ranuras libres |
| `analysis/gui/f4-iconos/compara_metodos.py`, `metodos.json` | `crece` frente a `reemplaza_iconos` (§1) |
| `analysis/gui/f4-iconos/verifica_uxc.py` | verificación por bytes de una build (§4) |
| `analysis/gui/f4-iconos/empaqueta_prueba.py` | paquete de prueba para el emulador (sin el veto, ver §7) |
| `analysis/gui/f4-iconos/prueba_escalera.py` | escalera BIS dentro del bloqueo del arnés |
| `analysis/gui/f4-iconos/prueba_iconos.py`, `prueba_foto.py` | sesiones de menú/Fn/foto (la segunda con la ruta medida y «Release w/o Lens») |
| `analysis/gui/f4-iconos/aprueba_emulador.py`, `emulador-aprobado.json` | criterio de aprobación y sello con el que `reempaqueta_cfw.py` acepta el `.uxc` |
| `analysis/gui/f4-iconos/busca_icono.py` | NCC de la máscara de cada icono contra una captura (para localizar el dibujo) |
| `analysis/gui/f4-iconos/regresion_antes.py`, `regresion_antes.log` | la regresión con el `uxc_imagenes.py` de `HEAD` (falla) |
| `build/emu/SA3-iconos/escalera/` | escalera sellada: `escalera.json`, `nflasha5.bin`, `pantalla.png` |
| `build/emu/SA3-foto/`, `build/emu/SA3-fn/` | capturas, `ocr.txt`, `dmesg.txt` y `resultado.json` de las sesiones |
