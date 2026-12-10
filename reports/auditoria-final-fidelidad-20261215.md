# Auditoría final de fidelidad — objetivo maestro (matriz de 20 filas, CFW 4.35, datos y humo)

**Qué es:** auditoría independiente del objetivo maestro del proyecto Sony A6000 en la rama
`cfw/422-integrado`: la matriz [`fidelidad-emulador-cfw-20261212.md`](fidelidad-emulador-cfw-20261212.md),
los datos que se pidieron a la cámara, el paquete CFW 4.35, el humo ampliado y el estado del árbol.

**Cómo se ha hecho:** no se da por bueno ningún informe. Cada fila se ha comprobado abriendo la ruta que
cita y, cuando la medida es decisiva, repitiéndola: bytes del firmware, verificador del CFW en proceso
aparte, la cadena del autodisparador, el ack del `0x753F`, el humo completo en QEMU y las tres pruebas de
regresión revertiendo su parche en una copia del árbol (`/tmp/a6000-revert`, el árbol no se toca).

**Claves del entorno de esta auditoría**

* Raíz: `/home/nicolas/Documents/a6000/work/camara-integrado` (rama `cfw/422-integrado`, 86 commits por
  delante de `origin`, sin push).
* Motor del emulador: `/home/nicolas/Documents/a6000/work/auditoria-427-codex/scripts/emu` (QEMU parcheado en
  `~/.cache/a6000-emu/emu-fidelidad/a6000-qemu`).
* No hay `.venv` en esta raíz: se usó el del repo principal
  (`/home/nicolas/Documents/a6000/sony-a6000-electronic-shutter/.venv/bin/python`, 3.14.10).
* Reloj de la máquina durante la auditoría: `2026-12-10T13:16-03:00`. Las actas del repo se fechan 12, 13,
  14 y 15-12-2026 ⇒ **las fechas de los informes van por delante del reloj** (discrepancia D-10). Este
  informe lleva la fecha que pidió el encargo (`20261215`) y, además, la del reloj.

**Veredicto global: el objetivo maestro NO se sostiene tal y como está escrito.** La sustancia del trabajo
(CFW reproducible, humo verde, datos extraídos) se confirma; la **matriz no** en su función de prueba:
**5 de 20 filas (1, 6, 13, 14 y 19) no se sostienen por la evidencia que citan**, y la regla de cierre de los
`NO_VERIFICADO` está incumplida en una de las dos filas que la necesitan. Detalle en §1 y §6.

---

## 1. REQUISITO 1 — la matriz, fila a fila

### 1.1 Comprobaciones de forma (medidas)

| Qué | Cómo se comprobó | Resultado |
|---|---|---|
| 20 filas | `python3` sobre el `.md` (filas que empiezan por «número + barra») | **20** filas, numeradas 1..20 sin huecos |
| Ningún `DIFIERE` | recuento de la columna «Veredicto» | **12 `IDÉNTICO` · 6 `EXPLICADO` · 2 `NO_VERIFICADO` · 0 `DIFIERE`** — **CONFIRMADO** |
| Las 3 apariciones de «DIFIERE» | `grep -c` | son prosa (la regla, «Sin `DIFIERE` abiertas…» y la leyenda de la cabecera), no filas |
| Rutas citadas que existen | comprobación de cada `código` con `/` de las columnas 3 y 4 | **fallan 2**: `tests/emu/test_arranque_frio.py` (no existe en ningún árbol) y `analysis/camera-dumps/20261130-420-instalacion/…` (no existe en esta rama; sí en el repo canónico `sony-a6000-electronic-shutter`) |
| Rutas con expansión `{a,b,c}` | `ls` de cada directorio | `build/emu434/aeiso/serie-arranques/`, `build/emu435/autodisp/a{3,5,7}/` y `build/emu435/humo436/{r1d,r2d,r3d}/` **existen** con sus ficheros |
| Filas `IDÉNTICO` con medida del emulador **y** dato real con fuente | lectura de las columnas 3 y 4 | **8 de 12** traen las dos cosas con ruta; 3, 8, 9 y 18 no citan ninguna ruta de la medida (la medida existe, pero en otros informes) |

### 1.2 Fila a fila (veredicto propio)

| # | Veredicto de la matriz | Veredicto de la auditoría | Prueba (ruta o comando) |
|---|---|---|---|
| 1 | IDÉNTICO | **NO CONFIRMADO** | Las dos rutas que cita no existen aquí: `tests/emu/test_arranque_frio.py` no está en `tests/emu/` (ni en el repo canónico, que no tiene `tests/`) y el volcado `20261130-420-instalacion` solo está en `/home/nicolas/Documents/a6000/sony-a6000-electronic-shutter/analysis/camera-dumps/`. Además, ese `bt.txt` **sí** trae `add_off_factor: 0x1d` (línea 330, seguido de `setting SUS_ERROR`), contra lo que la fila afirma del dato real. La sustancia («el emulador llega a `init (1)`») **sí** está medida en otro sitio: `reports/evidence/desqueeze-auto-20261204/frio-klog.txt:355` |
| 2 | IDÉNTICO | **CONFIRMADO con salvedad de cita** | El 3/3 directo a `WBI1` está en `build/emu435/humo436/r1d/humo.json` (bloque `escalera`: `arranque1..3` `directo_wbi1: true`, `escalera: false`, `re_sella: false`, `apaga: true`) y se reprodujo hoy (§4). La ruta que cita la fila (`reports/emu434-e1-escalera-repite-20261208.md`) documenta el **fallo** de la 4.34, no el 3/3 |
| 3 | IDÉNTICO (el bucle) | **CONFIRMADO con salvedad de cita** | No cita ninguna ruta. La medida está en `reports/emu435-e1-corte-instalacion-20261209.md` (§ cifras: 111,3 s con corte a 20 s y 111,6 s con corte a 45 s; `prof`/`+0x800523a4` y `+0x800523ac`) y los artefactos existen: `build/emu435/corte435d/`, `build/emu435/rec20/`, `build/emu435/rec45/` |
| 4 | IDÉNTICO | **CONFIRMADO** | `build/emu435/usb2/instala.json` (`usb: true`, `sellado: true`) + `build/emu435/ruta109c/instala.json` (ídem) + `build/emu435/usb2/usb-1.log` («Updating from version 4.34 to version 4.35», `5%`…`100%`, `Done`) + `build/emu435/usb2/klog.txt:1577` («SSBI Create Completed!»). Los 1361,3 s están en `reports/emu435-e1-corte-instalacion-20261209.md`; el `instala.jsonl` de esa corrida abarca 1657 s (incluye el sellado) |
| 5 | EXPLICADO (OCR) | **CONFIRMADO** | `build/emu435/humo-final/menu-fb/menu-fb.json`: `ajuste.ok = false`, `«la fila «" CDesactivar» no coincide»`, y `menu.ocr` es basura (`"a & >n b2 b & 1 presentacion o)"`). El límite es del arnés, no del firmware, como dice la fila |
| 6 | IDÉNTICO | **NO CONFIRMADO (fuente citada)** | `docs/capture-pipeline.md` existe pero **no** contiene el handshake que la fila le atribuye: es un informe de 15-10-2026 del nivel `0x1008`/SDComMsg con «el transporte vivo no se observó». Ni `S2REQ` ni `(3,0)`/`(3,3)`/`(3,5)` aparecen en él (`grep -i s2req docs/capture-pipeline.md` → vacío). La medida del emulador no cita ruta; la prueba real de hoy es el humo: 2 pulsos = 2 `S2REQ`/2 `EXP_READY`/2 JPEG (`build/emu435/humo436/…/humo.json`) |
| 7 | EXPLICADO | **CONFIRMADO con salvedad de cita** | No cita rutas. Los números están en `reports/ae-m3-medida-escena-20261209.md` (`Tv 0x15E1`, `Sv 0`, `Ev100 9,494`, ancla `1_60_r0.ARW` `9,52`, Δ 0,026 EV) con artefacto `build/emu434/ae-m3/serie/clara.json` (existe) |
| 8 | IDÉNTICO | **CONFIRMADO (bytes, medidos por mí)** | `av-cam.bin` (VA = fichero + `0x43541000`): `0x4354468A` `a4 f8 4c 21` (`strh.w r2,[r4,#0x14c]`), `0x4354468E` `a4 f8 4e 31` (`[r4,#0x14e]`), `0x4354469A` `03 28 1c d8` (`cmp r0,#3` / `bhi` → salta las dos escrituras). Y `reports/ae-tope-y-palancas-20261209.md` mide el tope en A (`[AE+0x3A]` = `0x1015`), que no es ninguno de los pares constantes ⇒ el firmware no lo escribió. Coincide con la fila, aunque la fila no cite ruta de la medida |
| 9 | IDÉNTICO tras el arreglo | **CONFIRMADO (reejecutado hoy)** | `build/emu435/humo436/minss1/humo.json` (`esperado`/`medido` 5601 `0x15E1`, 5879 `0x16F7`, 6647 `0x19F7`) y el humo de esta auditoría, bloque 1: «6/6 puntos con el `pl_74` de la referencia» (`build/emu435/humo436/20261210-125916/minss-resultados.json`). El dato real («el guardián abandonaba con ISO AUTO») está en `scripts/gui/min_ss_patch.py` y su prueba `tests/gui/test_min_ss_patch.py::test_iso_auto_con_el_iso_en_el_techo_el_limite_manda` |
| 10 | IDÉNTICO | **CONFIRMADO** | Bytes del `out[1] = 0` comprobados: `0x437B07DC` `00 22` (`movs r2,#0`) y `0x437B07E4` `42 80` (`strh r2,[r0,#2]`). La serie de 12 puntos está en `reports/ae-eje-iso-20261213.md` §5 y `build/emu434/aeiso/serie-arranques/{resultados.json,analisis.md}` (existen); el par `0x16F7` de tenue 1/125 se reprodujo hoy en el humo (6/6) |
| 11 | EXPLICADO | **CONFIRMADO** | Tabla de ISO decodificada por mí en `build/rea753f/v435/nflasha3_unpacked/av-cam.bin`: `0x6838E0 + 4·0x23 = 0x68396C` = `00 64 00 00` = 25 600 (`0x24` = `00 7d 00 00` = 32 000). La palanca 210 y su compensación de `Tv` están en `reports/ae-eje-iso-20261213.md` §4 (INFERENCIA declarada, D-43aw) |
| 12 | EXPLICADO | **CONFIRMADO (reejecutado hoy)** | `build/emu435/humo-final/modo/barrido-232826.log:23` («fin: 343 capturas, 11 estados del icono») — existe. El humo de hoy da «343 capturas, 2 estados, 0 con P, 2 con A» (`…/20261210-125916/humo.json`): la cifra de estados depende de la corrida, el «ningún P» se sostiene |
| 13 | IDÉNTICO | **CONFIRMADO en sustancia · NO CONFIRMADO en la cita** | La ruta citada (`build/emu435/serie435q`) dice lo contrario: `serie.json` → `n_jpegs: 0`, `disparos.s2req: 0`, `exp_ready: 0`, `cueva…ejecutada: true` con 9 búsquedas y `apagado_limpio: false`. La sustancia sí está probada: humo de hoy, bloque 3, «2 pulsos = 2 S2REQ / 2 EXP_READY / 2 JPEG (un pulso, una toma)», y en `build/emu435/{autodisp/a3,autodisp/r1,diag750c,palanca2,fb753d}/serie.json` (1/1/1) |
| 14 | NO_VERIFICADO | **NO CONFIRMADO (fila y orden)** | (i) El artefacto que cita para «un pulso sigue dando una toma» (`build/emu435/ack753f-e/serie.json`) da `s2req 0`, `n_jpegs 0`, `fotos_antes 0`. (ii) La orden de solo lectura (§1.3) **no** pide el estado de la `ParamList`, que es el dato que la fila declara que falta |
| 15 | EXPLICADO | **CONFIRMADO** | `build/emu435/autodisp/m3/serie.json`: seis ventanas con `armadas.* = true` (prólogo comprobado), solo `puerta_0x67dbf0` ejecutada (16 búsquedas, `pc` = `0x06084BF0`, `pa` = `0x8B1BEBF0`), `escrituras: 0` en las seis, `arma_0x67de2a`/`restaura_0x68b4bc`/`store688_0x68870a`/`store689_0x689aac` con 0 búsquedas, `disparos.s2req 2`, `n_jpegs 1`, `tomas_s [4.0]`. La cadena de bytes: `python3 scripts/rea_autodisparador/cadena.py` → **76/76** (reejecutado hoy; el JSON de salida quedó byte a byte igual, `git status` limpio). La orden de solo lectura existe: `reports/autodisparador-campo-19c-20261215.md` §6 |
| 16 | IDÉNTICO | **CONFIRMADO** | `reports/evidence/humo-435-20261212/receta-paquete-435.json`: `offset 8224672` (= `0x7D7FA0`), `filas 41`, `stride 18` (738 B), `diferencias 0`, `paquete.sha256 1aafcfbf…`. Y el humo de hoy, bloque 5: «tabla `i16[41][9]` con 0 diferencias frente a `film_userland.receta_gui(orden())`» |
| 17 | EXPLICADO | **CONFIRMADO** | `reports/film-looks-vs-referencia-20261208.md`: «de **8,09 a 5,54 de media**, baja **en los 38/38** looks» y el límite (el núcleo BIONZ no se emula) |
| 18 | IDÉNTICO | **CONFIRMADO con salvedad** | La palabra `0x800210E4 = 1` está en `reports/emu-wbi-100/tema-10-relojes.md` (VERIFICADO EN BYTES; con `rtc-lost=on` = 1, por omisión 0). La segunda mitad de la fila («la hora se pierde al cambiar de CFW y no al sacar la batería») no tiene artefacto citado en ese informe: queda como **NO_VERIFICADO** |
| 19 | NO_VERIFICADO | **NO CONFIRMADO (regla de cierre)** | `reports/pedido-datos-camara-20261212.md` **no tiene ninguna sección de carga por USB** (§1 Focus Bracket, §2 `0x109`, §3 Backup NAND, §4 escala AE, §5 dial, §6 eje ISO, §7 autodisparador). La matriz exige que cada `NO_VERIFICADO` lleve ahí su orden de solo lectura: esta no la lleva (`grep -i carga` → 0 coincidencias) |
| 20 | IDÉNTICO | **CONFIRMADO (reejecutado hoy)** | `build/emu435/humo436/{r1d,r2d,r3d}/humo.json`: los tres `ok: true` y `vigilante: []` en todos los puntos; hoy, dos corridas completas del humo con `ok: true` y `fallo_en: []` (§4) |

**Resumen §1: 11 CONFIRMADO · 4 CONFIRMADO con salvedad · 5 NO CONFIRMADO** (filas 1, 6, 13-cita, 14, 19).

### 1.3 REQUISITO 1(c) — los dos `NO_VERIFICADO`

| Fila | ¿Orden de solo lectura en `pedido-datos-camara-20261212.md`? | ¿El dato está fuera de todo binario? | Veredicto |
|---|---|---|---|
| **14** (serie de Focus Bracket, estado de la `ParamList`) | **A medias.** §1 sí es una orden de solo lectura, pero pide la **traza del mensaje `0x3100`/`0x753F`** y los `sha256` de `/usr`. La matriz dice que §1 pide «los 62 ids del volcado y cuál es el primero que falta, más contador de impactos en `0x69A204`/`0x691A10`/`0x6922A8`»: **eso no está en el fichero** | **Sí**: es estado de ejecución (qué ids tiene la `ParamList`); el código que lo consume está en bytes y lo verifiqué (`scripts/rea_753f/ack_753f.py` → caso 22, id `0x1200f017`) | **NO CONFIRMADO** |
| **15** (autodisparador, ahora `EXPLICADO`) | **Sí**: `reports/autodisparador-campo-19c-20261215.md` §6 (traza de `0x688684`/`0x6899DC` y el bloque de 0x29 B) | Sí (ejecución) | **CONFIRMADO** |
| **19** (carga USB) | **No**: no hay sección de carga en ese fichero | Sí (comportamiento de hardware, fuera del alcance del emulador) | **NO CONFIRMADO**: la matriz incumple su propia regla de cierre |

---

## 2. REQUISITO 2 — datos que se pidieron a la cámara: extraídos o demostrados ausentes

Todo reejecutado o releído por mí; nada copiado de un informe.

| Dato | Comando / fichero | Resultado medido | Veredicto |
|---|---|---|---|
| Ack `(0x3100,0x753F)` | `python3 scripts/rea_753f/ack_753f.py --json /tmp/a.json` (rc 0) | `ok: true`; `id_min 0x1200f001`, tope `0x1200f03f`; `indice_caso_753f 22`, `id_del_caso_753f 0x1200f017`, `pool_753f 0x3100753f`, `emisor_por_id["0x1200f017"] = 0x753f`; tabla de 62 destinos | **CONFIRMADO** |
| Id de ISO por índice | bytes de `build/rea753f/v435/nflasha3_unpacked/av-cam.bin` (`VA = fichero + 0x43541000`) | tabla en `0x6838E0` (VA `0x43BC48E0`); `0x68396C` (VA `0x43BC496C`) = `00 64 00 00` = **25 600**; `0x683970` = `00 7d 00 00` = 32 000 | **CONFIRMADO** |
| Tope de Tv (`FUN_43544420`) | bytes del mismo `av-cam.bin` + `reports/evidence/rea-datos-20261212/fun_43544420-pseudoc.txt` | `0x4354468A` `a4 f8 4c 21` y `0x4354468E` `a4 f8 4e 31` (par `0x10`/`0x40`); `0x4354469A` `03 28` / `1c d8` ⇒ con modo > 3 **no se escribe**; `0x435446CC/D0` par `8`/`0x20` (modo 0) | **CONFIRMADO** |
| §5 de `rea-datos-pendientes-20261212.md` (id de pack / factor 29 / LED `0x63`) | `build/rea753f/v435/nflasha15_unpacked/kmod/upm.ko` (`.text` = fichero − `0x34`), decodificando los `ldr rX,[pc,#imm]` | `.text 0x0F5E0` = `84 22 9f e5` → pool `0x0F86C` = `5a 01 92 00` = **`0x92015A`** (id de pack); `.text 0x0F6A4/0x0F6CC/0x0F700` → pool `0x0F888` = `68 01 92 00` = **`0x920168`** (cola del factor 29); consumidor `.text 0x0F8B8` → pool `0x0F9EC` = **`0x920150`**; lector del Backup `.text 0x0E6C0` → `20 00 92 00` = `0x920020` | **CONFIRMADO** (§5.2/§5.3 en bytes) |
| LED `0x63` (§5.5) | barrido de `upm.ko`/`im.elf` por `movw`/`movt`/`u32` | `0x63` no aparece como constante de 32 bits (`u32 0x63` = 0) y `0x0913`/`0x0713` no aparecen como `movw`/`movt` (0 de 32 y 0 de 0 instrucciones); el barrido crudo de media palabra da 1 coincidencia en `upm.ko` que no es instrucción | **NO REFUTADO** (no es dato de binario; el informe ya lo deja `NO_VERIFICADO` con orden de lectura) |
| Cadena del autodisparador | `python3 scripts/rea_autodisparador/cadena.py` (rc 0) | **76/76 eslabones verificados**, `json` en `reports/evidence/autodisparador-20261213/cadena.json`; `git status` quedó **limpio** ⇒ el JSON regenerado es byte a byte el versionado | **CONFIRMADO** |

---

## 3. REQUISITO 3 — el CFW 4.35

### 3.1 El paquete y su huella

| Qué | Comando | Resultado |
|---|---|---|
| `firmware_packed.dat` | `sha256sum build/cfw435/final/package-4.35/firmware_packed.dat` | **`1aafcfbf5f0d19455db38bf1f5c44604be5c0a7f3a5ce72a42981e4455371709`** — igual que `SHA256SUMS` del paquete y que la cabecera de la matriz |
| `firmware_packed.fdat` | ídem | `180bdeefa53dd371462791fc4b336d579d3a2bf52fd95ec320a874a7ba456872` (= su línea de `SHA256SUMS`) |
| `firmware.tar` (base del verificador) | ídem | `7cc3da3ed439f54b2b6aba04c2841a5a97cb96d489772d21b8e6234974d1ec15` |
| `.dat` ↔ `.tar` | `--dat` del verificador | `dat.igual_al_tar: true`, 106 miembros, `dat.sha256` = el de arriba |

### 3.2 El verificador: **con la invocación del encargo NO da verde**

| Invocación | Resultado |
|---|---|
| `python3 scripts/gui/verifica_cfw428.py build/cfw435/final/firmware.tar build/cfw427/firmware.tar --json /tmp/v.json` | **rc 1**, `todo_ok: false`, **`avcam.bytes_en_el_paquete: false`**, 38 booleanas (no 40: sin `--reconstruye`/`--dat` no existen esas claves) y `avcam.parches.fb = 158` frente a 310 |
| `python3 scripts/gui/verifica_cfw428.py … --funciones film,exfine,fb,minss,nr,pp --reconstruye --dat build/cfw435/final/package-4.35/firmware_packed.dat --json /tmp/v-full.json` | **`todo_ok: true`, 40 booleanas y 0 falsas**, `reconstruye.distintos: []` (33/33 ficheros de `/usr` reconstruidos idénticos), `dat.igual_al_tar: true`, `avcam.parches = {pp 33939, film 670, og 243, nr 46, fb 310, grano 0}` |
| Comparación con el JSON versionado | `/tmp/v-full.json` y `build/cfw435/verifica-435.json` tienen **0 claves distintas** (74 claves) ⇒ el JSON del repo **se reproduce exacto**, pero solo con los flags de `build/cfw435/build435.py` |

**Causa medida del rojo de la invocación corta**: el paquete lleva el gancho de Min.SS
(`av-cam` VA `0x437B0754` = `07 f0 b4 df`) y su cueva (`0x43FB86C0…`), y `avcam.bytes_en_el_paquete`
compara contra una reconstrucción que **no aplica** `min_ss_patch` si `"minss"` no está en `FUNC`. Con
`--funciones …,minss` el parche se aplica y la comparación cuadra. Es decir: **el paquete está bien; la
verificación es fácil de ejecutar mal** y ni la matriz ni el informe dicen con qué flags se generó el JSON
(discrepancia D-6).

### 3.3 Instalación sellada por USB

| Fichero | Contenido comprobado |
|---|---|
| `build/emu435/usb2/instala.json` | `usb: true`, `sellado: true`, `dat` = el `firmware_packed.dat` auditado, escalera `prof MODE#12` ×2 (resume `0x800523a4` / `0x800523ac`) y `WBI0 MODE#11` |
| `build/emu435/ruta109c/instala.json` | ídem (`usb: true`, `sellado: true`), con la escalera por la ruta `0x109c` |

Complemento medido: `build/emu435/usb2/usb-1.log` (4.34 → 4.35, `100%`, `Done`) y
`build/emu435/usb2/klog.txt:1577` (`SSBI Create Completed!`). **CONFIRMADO.**

### 3.4 Los tres arreglos del CFW y su prueba de regresión (revertidos en una copia)

Copia hecha en `/tmp/a6000-revert` (`scripts/` + `tests/` reales; `analysis/`, `build/`, … enlazados en solo
lectura). El árbol auditado **no se tocó** (`git status` limpio antes y después). En la copia se reemplazó
cada fichero por su versión **anterior al arreglo** (`git show <commit>^:ruta`) y se corrió su prueba.

| Arreglo | Fichero / commit | En verde con el parche | Con el parche revertido |
|---|---|---|---|
| **Min.SS sin guardián del eje ISO** | `scripts/gui/min_ss_patch.py` · `736d887a` | `pytest tests/gui/test_min_ss_patch.py` **ok** | **2 fallos**: `test_iso_auto_con_el_iso_en_el_techo_el_limite_manda` (`1/30`, 2560 ≠ 5352) y `test_con_margen_sube_la_velocidad_sin_tocar_el_techo_del_iso` (5120 ≠ 6647) |
| **Puerta `0x67DC7E`** | `scripts/g57/focus_bracket_serie.py` · `1952422f` | `pytest tests/g57/test_focus_bracket_puerta.py` **ok** | **2 fallos**: `test_el_parche_solo_cambia_dos_bytes_de_la_puerta` (`[] != [6806654, 6806655]` = `0x67DC7E/0x67DC7F`) y `test_el_parche_de_la_puerta_hace_disparar_con_0x109_igual_a_1` (`AttributeError: PUERTA_109`) |
| **Base de la cueva** | `scripts/g57/focus_bracket_serie.py` · `32d2ed08` | `pytest tests/g57/test_focus_bracket_serie.py` **ok** | **1 fallo**: `test_la_celda_va_con_la_base_del_modulo_y_no_con_el_desplazamiento` (`TypeError: emular_pulsacion() got an unexpected keyword argument 'base'`) |

En el árbol, los tres ficheros juntos: `pytest tests/gui/test_min_ss_patch.py tests/g57/test_focus_bracket_puerta.py tests/g57/test_focus_bracket_serie.py -q`
→ **53 passed, 1 skipped**. **CONFIRMADO** (matiz: la prueba de la base falla por firma, no por aserción; sigue
siendo rojo, pero es una prueba escrita *con* el arreglo).

---

## 4. REQUISITO 4 — humo ampliado (6 puntos del bloque 1 + 4 bloques más)

Comando (el `.venv` del repo no existe en esta raíz, se usó el del repo principal, como indicó el encargo):

```
sh scripts/agent/pesado.sh -m 4G /home/nicolas/Documents/a6000/sony-a6000-electronic-shutter/.venv/bin/python \
    scripts/emu_pruebas/humo.py
```

| Corrida | JSON | Código de salida | Puntos |
|---|---|---|---|
| 1 (12:59:16 → 805 s) | `build/emu435/humo436/20261210-125916/humo.json` | lanzada con `setsid nohup`: **no capturado**; el JSON da `ok: true`, `fallo_en: []` y `humo.py` devuelve 0 solo si eso se cumple | `minss` 6/6 con el `pl_74` de la referencia · `modo` 343 capturas, 2 estados, **0 con P** · `focus` 2 pulsos = 2 S2REQ/2 EXP_READY/2 JPEG · `escalera` 3/3 fríos directos a WBI1 sin re-sellar · `film` 0 diferencias |
| 2 (13:16:03 → 777 s) | `build/emu435/humo436/20261210-131603/humo.json` | **RC=0** (`echo $? > /tmp/humo2.rc`) | los cinco bloques con el mismo veredicto que la corrida 1 (`minss` 415 s, `modo` 126 s, `focus` 245 s, resto hasta 777 s) |

### 4.1 Los cinco bloques, con el texto del JSON

| Bloque | `ok` | Veredicto (corrida 2) |
|---|---|---|
| 1. Min.SS (6 puntos) | `true` | «6/6 puntos con el `pl_74` de la referencia» |
| 2. Modo A→P | `true` | «343 capturas, 2 estados, 0 con P, 2 con A» |
| 3. Focus Bracket | `true` | «2 pulsos = 2 S2REQ / 2 EXP_READY / 2 JPEG (un pulso, una toma); ajustes leídos `0x107020E=01` `0x107020F=02`; serie de 3 NO_VERIFICADA» |
| 4. Escalera | `true` | «3/3 fríos directos a WBI1 sin escalera, sin re-sellar y con el interruptor apagando» |
| 5. Film/PP por bytes | `true` | «tabla `i16[41][9]` con 0 diferencias frente a `film_userland.receta_gui(orden())`; etiquetas…» |

Nota de lectura: el guion del humo tiene **5 bloques** y el primero son **6 puntos** (clara/tenue × Off/1-125/1-1000);
el encargo hablaba de «6 puntos» y eso es exactamente el bloque 1.

`scripts/emu_pruebas/humo-referencia.json` **no se tocó** (versionado; `git status` limpio al terminar; sha256
`dbec9a14ce9e650e9653485d318752493ed8d48f24a6e086d41b71fffcf95baa`).

---

## 5. REQUISITO 5 — suites, lint, documentación y limpieza

| Qué | Comando | Resultado |
|---|---|---|
| Suites pedidas | `sh scripts/agent/pesado.sh -m 4G python3 -m pytest -n 3 tests/gui tests/g57 tests/lut tests/emu -q` | **427 passed, 17 skipped, 0 failed en 15,43 s** (rc 0, `/tmp/pytest.rc`). **No hubo fallos ajenos que nombrar**: esta vez las cuatro carpetas juntas pasan limpias (la nota de `knowledge/PROGRESS.md` sobre 3 fallos de `test_camara.py::test_listo_*` por contaminación de `sys.modules['camara']` no se reproduce con esta invocación) |
| `tests/knowledge` (extra, no pedido) | `python3 -m pytest tests/knowledge -q` | 3 fallos, 76 pasan. **Los tres son previos**: se reproducen igual con `docs/OPEN-QUESTIONS.md` y `docs/CORRECTIONS.md` restaurados a `HEAD` (comprobado). Son `test_current_index_matches_full_citations_contexts_and_relation_types`, `test_manual_review_preserves_original_sources_and_decisions` (falta el commit `4e41b6ee…` en este clon) y `test_review_evidence_is_exact_and_has_not_changed` (el `KNOWLEDGE-S164-HASH` ya anotado en PENDIENTES) |
| `ruff` en lo tocado | `ruff check scripts tests` | En lo tocado **no hay Python**: esta auditoría solo añade un `.md` y edita documentación ⇒ 0 avisos nuevos por construcción. La base del repo, medida, es **959 hallazgos previos** en `scripts`+`tests` (sin `ruff.toml`/`pyproject.toml`), así que una puerta global de ruff no existe hoy |
| `ORDEN.md` | `python3 scripts/audit/check_order.py` y `pytest tests/test_order.py tests/test_subsystem_index.py -q` | «ORDEN: todo cumple» y **4 passed** |
| Documentación al día | `index_docs.py` → `build_graph.py` → `export_corrections.py` → `index_docs.py` → `build_graph.py` | 1499 ficheros / 13 876 secciones; grafo estable **1461 entidades / 3758 relaciones** en las dos pasadas (sin autocontaminación). `docs/INDEX.md` **no cambia** (indexa `docs/capture/`, no `reports/`) |
| `docs/PENDIENTES.md` | editado | Filas nuevas `AUD-FID-MATRIZ` y `CFW-435-VERIFICA-FLAGS`; el objetivo maestro deja de estar fuera del índice maestro de tareas (era la discrepancia D-8) |
| `docs/STATE.md` | editado | Sección nueva «Auditoría final de la matriz de fidelidad» con lo que se sostiene y lo que no |
| `knowledge/CURRENT.md` | editado | Una fila en «Estado global» con el veredicto de la matriz. **El fichero tiene 238 líneas**, por encima de las ~150 que pide `AGENTS.md`: es previo, no de esta sesión |
| `knowledge/PROGRESS.md` | editado | Entrada de la sesión con hecho/probado/bloqueado y próximo paso exacto |
| `git status` | `git status --porcelain` | Solo lo anterior: 6 ficheros modificados y el informe nuevo. **Nada en `build/`** (todo lo que escribió el humo y el verificador está ignorado) y `scripts/emu_pruebas/humo-referencia.json` **sin tocar** |
| `git log` | revisión de los 60 últimos asuntos | **0 no convencionales** (todos `tipo(ámbito): …`) |
| Push | — | **No se ha hecho push** (§86 commits por delante de `origin/cfw/422-integrado`) |
| QEMU al terminar | `ps -eo cmd \| grep qemu-system` | **0** procesos |
| Sesión REA | `ps -eo cmd \| grep session_daemon` | **0**; los tres `rea mcp` que siguen vivos son el servidor MCP compartido del usuario (arrancados el 09-12 21:11 y el 10-12 03:54, horas antes de esta auditoría) |


---

## 6. Discrepancias, por gravedad

| ID | Gravedad | Qué | Dónde |
|---|---|---|---|
| **D-1** | **Alta** | La fila 1 cita dos rutas y **ninguna de las dos existe**: `tests/emu/test_arranque_frio.py` (no está en ningún árbol) y `analysis/camera-dumps/20261130-420-instalacion/…` (solo en el repo canónico). Además el `bt.txt` que cita **sí** trae `add_off_factor: 0x1d`, justo el evento que la fila dice que no está | `reports/fidelidad-emulador-cfw-20261212.md` fila 1 |
| **D-2** | **Alta** | La fila 19 (`NO_VERIFICADO`, carga USB) **no tiene orden de solo lectura** en `reports/pedido-datos-camara-20261212.md`: no hay ninguna sección de carga. Incumple la regla de cierre que la propia matriz se pone | fila 19 + `pedido-datos…` |
| **D-3** | **Alta** | La fila 14 apoya «un pulso sigue dando una toma» en `build/emu435/ack753f-e/serie.json`, que da `s2req 0`, 0 JPEG y `fotos_antes 0`; y la orden de §1 no pide el estado de la `ParamList` que la matriz dice que pide | fila 14 + `pedido-datos…` §1 |
| **D-4** | **Media-alta** | La fila 13 cita `build/emu435/serie435q`, cuyo `serie.json` da `n_jpegs 0`/`s2req 0`/puerta no ejecutada: la cita contradice la fila (la sustancia está probada por otras corridas y por el humo de hoy) | fila 13 |
| **D-5** | **Media** | La fila 6 atribuye el handshake `S2REQ→(3,0)→EXP_READY→(3,3)→READ_START→(3,5)` a `docs/capture-pipeline.md`, que no lo contiene (ni nombra `S2REQ`) | fila 6 |
| **D-6** | **Media** | El verificador del CFW **falla con la invocación del encargo** (`avcam.bytes_en_el_paquete: false`, rc 1) porque el paquete lleva Min.SS y la reconstrucción por omisión no lo aplica. Verde solo con `--funciones film,exfine,fb,minss,nr,pp --reconstruye --dat`. Ni la matriz ni el informe dicen los flags | cabecera de la matriz, §3.2 de este informe |
| **D-7** | **Media** | 8 filas (3, 7, 8, 9, 12, 18, 19, 20) no citan **ninguna** ruta de la medida del emulador; la regla (b) de la matriz se cumple con artefactos que viven en otros informes | matriz, columnas 3-4 |
| **D-8** | **Media** | El objetivo maestro no tiene fila en `docs/PENDIENTES.md` (`grep "fidelidad-emulador\|matriz de fidelidad\|fila 14\|fila 19"` → 0) ni resumen en `docs/STATE.md`; solo aparece en `knowledge/CURRENT.md` | `docs/PENDIENTES.md`, `docs/STATE.md` |
| **D-9** | **Baja** | §5.4 cita `p5-scan.json`, que no existe (sí existe `scripts/rea_tanda20261212/p5_scan.py`) | `reports/rea-datos-pendientes-20261212.md` §5.4 |
| **D-10** | **Baja** | Fechas por delante del reloj: la máquina está en **2026-12-10**, el último commit es `2026-12-10 12:50` y `reports/autodisparador-campo-19c-20261215.md` se escribió el **2026-12-10 12:49** | informes 12..15-12-2026 |
| **D-11** | **Baja** | La fila 12 da «11 estados» del icono; el humo de hoy da «2 estados» (mismo «ningún P»). La cifra depende de la corrida y la fila la presenta como fija | fila 12 |
| **D-12** | **Baja** | La fila 4 da «1361 s» pero el artefacto que cita (`instala.json`) no lleva duración; el `instala.jsonl` de esa corrida abarca 1657 s y la cifra de 1361,3 s está en otro informe | fila 4 |
| **D-13** | **Baja** | La fila 15 dice «un pulso = `S2REQ` 1…» pero el JSON de `m3` registra **dos** pulsos (`s2req 2`, `exp_ready 2`, 1 JPEG, `tomas_s [4.0]`): coherente por pulso, literalmente distinto | fila 15 |
| **D-14** | **Baja** | `knowledge/CURRENT.md` tiene **238 líneas** y `AGENTS.md` le pide ~150; el fichero ya venía así (la auditoría solo añade una fila) | `knowledge/CURRENT.md` |
| **D-15** | **Baja** | Regenerar los derivados reescribe ~488 líneas de `docs/CORRECTIONS.md` y `docs/OPEN-QUESTIONS.md` **sin cambiar el contenido** (solo el orden de filas): el generador no ordena de forma estable, y eso ensucia el diff de cada sesión | `scripts/knowledge/export_corrections.py` |

## 7. Lo que sí se sostiene (para no confundir el veredicto)

* **0 `DIFIERE`** en 20 filas (medido).
* Los **cuatro datos** que el encargo pedía reejecutar: ack `0x753F` (`ok: true`), ISO `0x23` = 25 600 en bytes,
  tope de Tv con el `bhi` del modo > 3, y §5 en bytes (pack `0x92015A`, cola `0x920168`, consumidor `0x920150`).
* La **cadena del autodisparador 76/76**, regenerando su JSON sin cambiar un byte.
* El **CFW**: sha256 `1aafcfbf…` correcto, `.dat` = `.tar`, 40 comprobaciones verdes, `reconstruye.distintos: []`,
  instalación por USB sellada en las dos rutas (`usb2`, `ruta109c`).
* Los **tres arreglos del CFW** tienen prueba de regresión **y** la prueba se pone roja al revertirlos.
* El **humo** (5 bloques, 6 puntos de Min.SS) en verde **dos veces**, con `ok: true` y `fallo_en: []`.
