# `Stage_EncodeJpeg_MainYC`: dónde vive, cuándo se carga y por qué D-43ae no era una página ausente (09-12-2026)

Pregunta de la sesión: en el emulador la firma de 64 B de `av-cam.bin+0x385F68`
(`Stage_EncodeJpeg_MainYC`, VA `0x438C6F68`) **no está en la DDR** (D-43ae) y por eso no salen ni el
JPEG procesado ni las tramas `0x1D`. ¿Es que el modelo no carga esa etapa, que la carga en otra
dirección, o que en la cámara esa etapa vive en un módulo bajo demanda?

**Respuesta, en una línea:** la etapa vive en `av-cam.bin` (desplazamiento `0x385E90`, VA
`0x438C6E90`), Loader3 copia el fichero **entero** a `0x83541000` en **todos** los arranques que
cargan la imagen, y el modelo hace lo mismo y lo demuestra su propio registro (`pa=0x8372a948`,
`pc=0x4372a94c`). Lo que no existía era **la firma**: `focus_bracket_patch` reescribe los primeros
4 B de esa ventana (`ff f7 e2 fe` → `f1 f2 5a f1`, `bl 0x438C6D30` → `bl 0x43FB8220`) y la ventana
se armaba con los bytes de fábrica. No falta ningún módulo ni ninguna región: falta que la firma se
tome de la imagen **instalada**.

Hecho sin cámara y sin arrancar QEMU (otra sesión tenía el emulador); todo lo de abajo es bytes,
decompilación y registros de corridas ya hechas.

---

## 1. Dónde vive

| Dato | Valor | Cómo se sabe |
|---|---|---|
| Módulo | `av-cam.bin` = `AV-CAM.BIN` de `nflasha3` (partición 3) | RAMCFG de la cámara, fila 2: `part=3`, `\av-cam.bin` |
| Tamaño | 11 427 236 B (`0xAE5DA4`) | el fichero extraído del paquete 4.34 y del 4.35 |
| Base en el invitado | VA `0x43541000` (PA `0x83541000`) | RAMCFG `dst`; y medido en la cámara (§3) |
| Etapa `Stage_EncodeJpeg_MainYC` | entrada VA `0x438C6E90`, fichero `0x385E90`; cuerpo hasta `0x438C6FC2` (`pop.w {r4-r8,pc}`) | desensamblado propio del fichero |
| Sitio que engancha el CFW | VA `0x438C6F68`, fichero `0x385F68`: `bl 0x438C6D30` de fábrica | bytes del fichero de fábrica y del paquete (§2) |

Los primeros 16 B de la etapa (idénticos en fábrica, `base-380`, paquete 4.34 y paquete 4.35):

```
2d e9 f0 41   push.w {r4, r5, r6, r7, r8, lr}
ae b0         sub    sp, #0xb8
20 f2 a1 fb   bl     0x43AE75DC
4f f4 95 71   mov.w  r1, #0x12a
```

Dentro de la etapa, el sitio del gancho es la llamada al codificador interno y su resultado se prueba
justo después (`0x438C6F68 bl 0x438C6D30`; `0x438C6F6C cbnz r0`): si devuelve 0 sigue con
`0x437F4EA4` y retorna 0; si no, carga el literal de la cadena `[IMAGING_CAP]: Err:
Stage_EncodeJpeg_MainYC` (VA `0x43CC8828`, nombre en `0x43CC883C`) y retorna 2. Ese mismo
codificador interno (`0x438C6D30`) tiene **cuatro** llamadas en toda la imagen —`0x438C6F68`,
`0x438C709A`, `0x438C71FA`, `0x438C736A`, las etapas hermanas— y por eso el gancho del CFW cuenta
**una** toma por captura y no cuatro.

**La etapa no se llama con `bl`.** Barrido de todos los `bl`/`blx` inmediatos del fichero
(226 724 secuencias con el patrón del `bl` inmediato, decodificadas una a una): **0** tienen por destino `0x438C6E90`; tampoco hay
literal absoluto ni `movw/movt` que la direccione. Se invoca **por puntero**, como el resto de etapas
del motor de secciones (`analysis/s106_imaging_cap/imaging_cap_architecture.json`: el selector de
codificación es `CaptureEncode_Selector.cpp`, manejador `0x437EA724`). Quién rellena esa tabla queda
`NO_VERIFICADO` (§7).

## 2. Cuándo se carga: nunca «al disparar»

La cámara declara en su **Backup** (`0xFA0080`, RAMCFG; 64 entradas de `0x90` B) qué se carga y
dónde. Leído del `Backup.bin` del paquete 4.34 (`build/cfw434/final/firmware.tar` →
`0110_backup/…/CX77500_ALLLANG.bin`, decodificado con `analysis/e26-recovery/r14_backup.ramcfg`):

| # | partición | destino | fin | flags | ruta |
|---|---|---|---|---|---|
| 0 | 3 | `0x83501000` | `0x83540FFF` | `0x05000000` | `\sabin\idt_cam.bin` |
| 1 | 3 | `0x96800000` | `0x9682FFFF` | `0x01000000` | `\sabin\sa_dfdet.bin` |
| **2** | **3** | **`0x83541000`** | **`0x84140FFF`** | **`0x05000000`** | **`\av-cam.bin`** |
| 3 | 2 | `0x80033000` | `0x80033FFF` | `0x01000000` | `\kemco.txt` |
| 4 | 3 | `0x80628000` | `0x80E27FFF` | `0x01000000` | `\initrd.img` |
| 5 | 3 | `0x80038000` | `0x80627FFF` | `0x81000000` | `\vmlinux.bin` |

Lo que fija la respuesta:

* la ventana de `\av-cam.bin` es de **12 MB** (`0xC00000`) para un fichero de **11,43 MB**: el
  fichero cabe entero y Loader3 solo avisa si lo excede («ventana = final − destino + 1; solo avisa
  si el archivo la excede», [R14](../docs/capture/e26-r14-ramcfg-bos-analysis.md) §3);
* la fila se selecciona con `flags & (modo & 0xf000000)`: `0x05000000` casa con el modo
  `0x1000000` (arranque normal) **y** con el `0x4000000` (el de la escalera BIS / «Normal load
  OFF»), o sea **todo arranque que carga la imagen la incluye**; con `0x2000000` no se carga nada y
  el invitado viene de la DDR retenida;
* el mismo RAMCFG es idéntico en **31 volcados de la cámara** y en las 22 plantillas de paquete
  (sha256 `01b799a4…`), según R14;
* no hay ninguna otra ruta que cargue `av-cam` (ni paginación: el cargador no es un *pager*, copia
  bloques con el LDEC y salta).

**Medido en la cámara** (`analysis/camera-dumps/mem-20261020-silent/`, tres páginas sueltas del
volcado del 20-10-2026, sha256 de `SHA256SUMS` verificado):

| PA de la cámara | desplazamiento en el fichero | resultado |
|---|---|---|
| `0x83541000` | `0x000000` | cabecera idéntica (`0a 00 00 ea 4f 52 49 4c …`); 764 B distintos, todos donde el fichero tiene ceros y la cámara ha escrito sus tablas de ejecución (`0xd8..0x3cf`, `0x900..0x995`) |
| `0x83803000` | `0x2C2000` | **idéntica, 0 B distintos** |
| `0x83EDF000` | `0x99E000` | datos de ejecución (punteros `0x43BF2Axx` dentro de `av-cam`), no el fichero: es `.data` del módulo en uso |

Es decir: en la cámara la imagen está mapeada **entera y de forma plana** (`desplazamiento =
PA − 0x83541000`, sin desplazamiento propio), y las zonas que el fichero trae a cero son BSS que el
invitado llena al arrancar. La misma regla la dice REA para el propio fichero: «file offset 0 is
mapped at that address» (`inspect_native_load_image`, entrada `0x43541000`, en
`analysis/rea-independent/out/av-cam-session-evidence-bundle.json.gz`).

**Y el modelo hace lo mismo.** Loader3 del arnés:

* `provision/loader.sh` (parche `01`): `a6kcopy -f2p /mnt/system/av-cam.bin 0x83541000` y, en la
  rama de reanudación, la fila `0x83541000 $AVL` del descriptor `A6KW`;
* `a6kcopy -f2p` copia **el fichero entero** (`provision/a6kcopy.c:118` `file_to_phys`: tamaño por
  `lseek(SEEK_END)` y un `read` completo a la ventana física).

La prueba de que en el modelo está residente **y se ejecuta** es del propio arnés, en una corrida ya
hecha (`build/emu435/palanca2/watch-caliente.txt:7-11`), con la ventana de `av-cam+0x1e9948`:

```
== armado en caliente firma=…/analysis/rea-independent/input/av-cam.bin+0x1e9948 pa=0x8372a948 …
 35041 ms lectura pa=0x8372a94c tam=2 valor=0xb510 cpu=2 pc=0x4372a94c
 35041 ms lectura pa=0x8372a950 tam=2 valor=0x480a cpu=2 pc=0x4372a950
 35041 ms lectura pa=0x8372a97c tam=4 valor=0xf90139 cpu=2 pc=0x4372a950
```

`0x8372A948 = 0x83541000 + 0x1E9948` y el PC **es la VA** (`0x4372A94C`, `b510` = `push {r4,lr}`,
y el literal `0xf90139` del lector del pin). O sea: mapa plano, base `0x83541000`, código de
`av-cam` ejecutándose en el modelo.

## 3. Por qué D-43ae decía «no está residente» (y qué era en realidad)

En la **misma corrida** (`build/emu435/ruta109b/serie.json` → `arma`) convivían estas dos respuestas
del modelo:

* `avcam_pin_0x1e9948` → `207 watch calida: 1 copia(s) residentes …+0x1e9948` en `pa=0x8372a948`;
* `codifica_0x438c6f68` → `warning: … la firma de "…/analysis/rea-independent/input/av-cam.bin"
  +0x385f68 (64 B) no esta en la DDR: no se arma nada`.

Las dos hablan del **mismo** módulo y de la **misma** copia; la diferencia es de qué fichero salen los
bytes:

| imagen | 4 B en `0x385F68` | decodifica | sha256 del `AV-CAM.BIN` |
|---|---|---|---|
| fábrica 3.21 (`analysis/rea-independent/input/av-cam.bin`) | `ff f7 e2 fe` | `bl 0x438C6D30` | `b60c845c…` |
| `base-380` (`analysis/gui/g22/base-380.tar`) | `ff f7 e2 fe` | `bl 0x438C6D30` | `b3f75c53…` |
| **paquete 4.34** (`build/cfw434/final/firmware.tar`) | **`f1 f2 5a f1`** | **`bl 0x43FB8220`** | `62a91ae8…` |
| **paquete 4.35** (`build/cfw435/final/firmware.tar`) | **`f1 f2 5a f1`** | **`bl 0x43FB8220`** | `cfcb0c75…` |

`focus_bracket_patch.GANCHO/ENVOLTORIO` escribe exactamente ahí (`out[GANCHO-BASE:+4] = bl(GANCHO,
ENVOLTORIO)`) y en el paquete el envoltorio se reubicó a `ZONA_G18` (`0x43FB8220`,
`build_cfw_film._reubica_fb`). Los otros 60 B de la ventana son iguales en las cuatro imágenes, pero
la búsqueda `memmem` del modelo (parche `207`) exige los 64: con los 4 primeros cambiados, no arma.

De paso: la ventana de `libObj` sí acertó porque su firma sale del **árbol del CFW**
(`build/cfw435/stage/files/lib/libObj.so`, `serie_435.py:599`), y la de `av-cam` salía del **fichero
de fábrica** (`AVCAM`, `serie_435.py:219`). La inconsistencia es de la herramienta, no del invitado:
entre fábrica y paquete 4.34 hay **35 096 B distintos en 757 regiones** de `av-cam` (todos los
parches: film, ISO, NR, PP, FB, Min.SS), así que cualquier ventana que caiga en una zona parcheada
falla igual. La de la codificación es la única de las diez que cayó dentro de una.

## 4. Qué firma usar (bytes, verificados)

1. **La etapa entera, para «¿se ejecutó la codificación?»** — `av-cam.bin+0x385E90`, 64 B,
   `2d e9 f0 41 ae b0 20 f2 a1 fb 4f f4 95 71 …`. Aparece **una sola vez** en las cuatro imágenes
   (fábrica, `base-380`, 4.34, 4.35) y **cero** veces en los seis módulos de `/usr` del paquete
   (`CautionConfig.so`, `libmprctrl.so`, `libObj.so`, `viewUnified2.so`, `viewUnified4.so`,
   `viewUnified7.so`).
2. **La ventana de la llamada, independiente del CFW** — `av-cam.bin+0x385F6C`, 64 B,
   `58 b9 18 4b 01 21 05 30 0a 46 7b 44 ff f7 ea fd 15 48 78 44 …`. Idéntica en las cuatro imágenes
   y única; empieza 4 B después del `bl` del gancho, así que ningún parche del CFW la toca.
   Es la que da `scripts/g57/firma_avcam.ventana_codifica()`.
3. **Lo que no hay que usar**: el desplazamiento `0x385F68` con los bytes de fábrica (`ff f7 e2 fe`):
   hoy no aparece **0 veces** en el paquete 4.34 y **0** en el 4.35.

## 5. ¿Falta un módulo entero o solo una región? Ni una cosa ni la otra

El invitado tiene mapeado lo que dice el RAMCFG (§2) y el modelo lo cubre así:

| fila del RAMCFG | modelo (parche `01-loader3-escalera-wbi`) |
|---|---|
| `\av-cam.bin` → `0x83541000` | `a6kcopy -f2p /mnt/system/av-cam.bin 0x83541000` (fichero entero) y fila `0x83541000 $AVL` del `A6KW` |
| `\sabin\idt_cam.bin` → `0x83501000` | misma línea + `a6kcopy -loadtable` (copia toda fila `\sabin\`) |
| `\sabin\sa_dfdet.bin` → `0x96800000` | `-loadtable` (misma regla) |
| `\kemco.txt` → `0x80033000` | `a6kcopy -f2p … 0x90800000` + descriptor `A6KC` y el tablero lo usa como línea de órdenes |
| `\vmlinux.bin`, `\initrd.img` | `a6kcopy -stage2` → `0x90000000`/`0x90400000` + descriptor `A6KB` (sustituto documentado del *stage 2*) |

No falta ningún módulo de los que la cámara mapea en el arranque, y de `av-cam` no falta ninguna
región: la copia es del fichero entero y la medición de la cámara (§2) tiene página 0, `0x2C2000` y
`.data` en `0x99E000`. Lo único que faltaba era la **firma** (§3).

## 6. Arreglo y pruebas

* `scripts/g57/firma_avcam.py` (nuevo): base `0x43541000`, desplazamiento ↔ VA, `REESCRITO` (los
  cuatro rangos que toca `focus_bracket_patch`, con las cuevas del paquete), `pisa_bytes_del_cfw()`,
  `ventana_codifica()` (0x385F6C) y `ventana_etapa()` (0x385E90, la entrada).
* `tests/g57/test_firma_avcam.py` (nuevo, 7 pruebas): el desplazamiento plano (y que el lector del
  pin **no** es `0x1E9948`), que `0x385F68` cae sobre bytes del CFW y `0x385F6C` no, que los rangos
  son los de `focus_bracket_patch`/`build_cfw_film.FB_CUEVAS`, los primeros bytes de la etapa, la
  unicidad de las dos firmas, y la igualdad de la página de la cámara `0x83803000` con el fichero.
  Con la definición vieja fallan: `pisa_bytes_del_cfw(0x385F68)` es `True` y la firma vieja aparece
  **0 veces** en el paquete.

**Estado de las suites al cerrar** (para que nadie atribuya rojos a este cambio): `tests/g57` **98 pasan**,
`tests/test_order.py` 2 pasan, `scripts/audit/check_order.py` «ORDEN: todo cumple» y `ruff check scripts/g57
tests/g57` limpio. En `tests/knowledge` quedan **dos rojos que ya estaban en `HEAD`** y no son de este cambio:
(1) `test_review_evidence_is_exact_and_has_not_changed`, por un pin viejo de `docs/capture/s164-camera-is.md`
(fichero sin tocar desde `13bdebc3`); (2) `test_current_index_matches_full_citations_contexts_and_relation_types`,
que con el `docs/PENDIENTES.md` y el `docs/OPEN-QUESTIONS.md` de `HEAD` deja **56** filas sin triar (este cambio,
al regenerar el grafo, las deja en **6**: enlaces de la fila `FOCUSSHIFT-LENS` atribuidos por proximidad, el ruido
que ya describe la skill `contradiction-audit`).
* **Falta cablearlo** (una línea) en `serie_435.ventanas_arma`: sustituir la entrada
  `codifica_0x438c6f68` por `firma_avcam.ventana_codifica()` y, si se quiere la entrada de la etapa,
  añadir `firma_avcam.ventana_etapa()`. No se toca en esta sesión porque
  `scripts/g57/serie_435.py` tiene cambios sin confirmar de otra sesión en curso
  (`git status`: `M scripts/g57/serie_435.py`, `M tests/g57/test_serie_435.py`); la fila de
  `docs/PENDIENTES.md` lo deja abierto con el criterio de cierre.

**Segundo defecto de la misma familia (encontrado al verificar el mapa):** `serie_435.AVCAM_DELTA =
0x43540E10` (y con ella la etiqueta «VA 0x4372A758» de la ventana del pin) está **0x1F0 por debajo**
de la base real. La regla correcta (`desplazamiento = VA − 0x43541000`) la confirman tres cosas
independientes: el `bl` de `0x438C6F68` decodifica dentro del módulo, la página de la cámara
`0x83803000` es idéntica a `0x2C2000`, y la propia corrida vio `pc=0x4372a94c` al leer
`0x8372a94c`. Con la delta vieja, de cada 226 724 `bl` de la imagen solo el 1,7 % caería en un
prólogo `push` (con la base correcta, el 32,9 %; es el contraste que se usó para decidir). Los
**bytes** de esa ventana eran los buenos (el desplazamiento de fichero sí era `0x1E9948`), así que
sus lecturas valen; lo que estaba mal era la VA que se les atribuía.

## 7. Lo que queda NO_VERIFICADO

1. **¿Se ejecuta la etapa en el modelo?** No hay ninguna medición válida todavía: la ventana nunca se
   armó. Con la firma de §4.2 (o la de §4.1) ya se puede armar; no se hizo aquí por no arrancar QEMU.
   Lo que sí está medido es que **el módulo** está residente y se ejecuta (§2).
2. **Quién despacha la etapa** (tabla de punteros del motor de secciones): no hay `bl` ni literal que
   la direccione; el candidato documentado es la máquina de estados de `CaptureEncode_Selector`
   (`0x437EA724`, [g65](../docs/gui/g65-live-nd-acumulador-f1.md)), `NO_VERIFICADO` en bytes.
3. **Un volcado de 8 KiB de la cámara en `0x838C6000`** (la página de la etapa) cerraría el punto 1
   del todo para la cámara; hoy se apoya en la copia del fichero entero (§2) y en tres páginas
   medidas. Para el modelo bastaría `pmemsave 0x838C6000 0x2000` en una sesión viva (no se pidió:
   había otra QEMU en marcha).
4. El **`0x1D`/JPEG procesado** (D-43g) no se toca aquí: era consecuencia de una premisa falsa
   («la página no está»), no una medida.

## 8. Evidencia (rutas)

* Ficheros: `analysis/rea-independent/input/av-cam.bin` (fábrica, `b60c845c…`);
  `build/cfw434/final/firmware.tar` → `AV-CAM.BIN` (`62a91ae8…`); `build/cfw435/final/firmware.tar`
  → `AV-CAM.BIN` (`cfcb0c75…`); `analysis/gui/g22/base-380.tar` → `AV-CAM.BIN` (`b3f75c53…`).
  Extracción: `scripts/e25_27/{tarball,tpzl,fatimg}.py` (lectura, sin escribir nada).
* RAMCFG: `0110_backup/SYSMUSASHI-DSLR/DM_UUD3/CX77500_ALLLANG.bin` del paquete 4.34, decodificado
  con `analysis/e26-recovery/r14_backup.ramcfg`; formato en
  [R14](../docs/capture/e26-r14-ramcfg-bos-analysis.md) §3.
* Cámara: `analysis/camera-dumps/mem-20261020-silent/{mem_83541000,mem_83803000,mem_83edf000}_1000.bin`
  (sha256 en el `SHA256SUMS` de esa carpeta, verificado).
* Modelo: `~/Documents/a6000/work/auditoria-427-codex/scripts/emu/maquina/01-loader3-escalera-wbi.patch`
  (líneas 121-141: rama de reanudación con `a6kcopy -f2p` de `av-cam` y el descriptor `A6KW`; la 134
  es el `a6kcopy -f2p` del arranque normal) y el `provision/a6kcopy.c:118` del árbol del motor que
  monta `montar.sh` (`~/.cache/a6000-emu/<máquina>/a6000-qemu/provision/a6kcopy.c`, `file_to_phys`);
  `207-palanca-calida-en-caliente.patch` (búsqueda `memmem` sobre la DDR y el aviso).
* Corridas: `build/emu435/palanca2/watch-caliente.txt:7-11` (`pa=0x8372a948`, `pc=0x4372a94c`);
  `build/emu435/ruta109b/{serie.json,watch-caliente.txt:103}` (las dos respuestas del §3).
* REA: `analysis/rea-independent/out/av-cam-session-evidence-bundle.json.gz` → registro
  `inspect_native_load_image` («file offset 0 is mapped at that address»).
* Código y pruebas: `scripts/g57/firma_avcam.py`, `tests/g57/test_firma_avcam.py`.
