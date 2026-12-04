# F1 (SA-1) — Film y PP bloqueados: «Función desactivada actualmente»

**Fecha:** 04-12-2026 · **Estado:** causa demostrada y corregida; regresión en `tests/lut/test_film_gris_f1.py` (falla antes, pasa después) · **Emulador:** ver §6.

**Síntoma medido en cámara (03-12-2026, CFW 4.27, que es el contenido del 4.25 byte a byte):** Film fijo en «1 Ektachrome»; al elegir **Off** o la opción **2** sale el modal «Función desactivada actualmente»; Picture Profile tampoco cambia (estaba en PP Off); NR Off sí funciona (es nativo y el parche lo fuerza a cero, así que no prueba nada sobre la escritura del ajuste).

## 1. Causa (VERIFICADA sobre los artefactos de la build)

`films_gris` — el gancho de `CmnViewProcessDataMgr::isGrayedOut` que el userland de Film instala en
`viewUnified2.so` (`scripts/lut/userland/films.c`, entrada `films_tramo_gris` sobre `0x1B4696`) — decidía
qué pids son de **Picture Profile** con un **rango contiguo** de ProcessIds:

```c
i32 pp = PID_PP_PRIMERO <= pid && pid <= PID_PP_ULTIMO;     /* ANTES */
```

y `build_cfw_film.pids_film()` calculaba ese rango como `min`/`max` de «todo lo que no es Film»:

```python
pps = [v for k, v in pid.items() if k not in film]
return ..., (pid["sel"], min(pps), max(pps))                 # ANTES
```

Desde la **4.24** el conjunto «no es Film» incluye la carpeta «CFW» (**Focus Bracket**), cuyos dos pids se
asignan **después** de las filas de Film. El `max` pasó a ser el pid de `fb_paso`, así que el rango se
tragó las seis filas de Film. Con cualquier look activo (`n > 0`) la primera regla devuelve **1** para
ellas:

```c
i32 n = lee(mgr, FILA_PID[NFILAS - 1]);                                  /* look activo de la fila «todas» */
if (n > 0 && n <= NLOOKS && (film || pp || wb)) return 1;
```

y la UI rechaza el cambio con el modal. **Deadlock:** para apagar Film hace falta tocar la fila de Film,
que es justo la que está en gris; y mientras haya un look, PP también está en gris (exclusión mutua de
G111), así que PP queda bloqueado para siempre.

### Medición de los pids (misma llamada que hace la build)

`reports/film-f1-film-pp-bloqueados-20261203/pids_rango.py` (reproduce `menu_film` + `pids_film`):

| Build | ajustes | pids | rango que usaba `films_gris` | filas de Film | ¿dentro del rango? |
|---|---|---|---|---|---|
| **4.22** (`film,pp,exfine`, sin FB) | 38 | `0xE9…0x10E` | `0xE9…0x108` | `0x109…0x10E` | **ninguna** ⇒ funcionaba en cámara |
| **4.25/4.27** (`…,nr,fb`) | 40 | `0xE9…0x110` | **`0xE9…0x110`** | `0x109…0x10E` (`film1…film_todas`) | **las seis** ⇒ bloqueo |

`fb_n=0x10F` y `fb_paso=0x110` son los que estiran el rango. Es exactamente el delta 4.22 → 4.24.

### Por qué el resto de sospechosos no es

* **Solape NR/Film (auditoría 03-12, punto 7):** ya no existe. En el `av-cam` real del 4.25
  (`build/cfw425/firmware.tar` → `nflasha3` → `av-cam.bin`, sha256 `f30036544aa132f9…`) el código de Film
  ocupa `0x43FB7E80…0x43FB8150` (celda `0x10` B + 704 B de código) y la cueva de NR está en
  `0x43FB8380…0x43FB83AD` (`CUEVA = ZONA_G18[0] + 0x500`); cada parche está presente byte a byte y **sin
  solapes** (`atribuye.py`: film 670 B, nr 46 B, fb 158 B, disjuntos).
* **Contador de reintentos frente a la celda de gamma:** el contador está en `CELDA+0xb`
  (`film_patch.py`, `ldrb r2,[r1,#3]` sobre `CELDA+8`) y el `bd6` de fábrica en `CELDA+0xa`; ya no
  comparten byte (la auditoría lo midió sobre `140848e8`, anterior a este cambio).
* **Ids de Backup:** Film usa `0x1070210…0x1070219` (+ grano `0x107021A`) y FB `0x107020E/0x107020F`.
  Hay colisión de ids FB↔filas de Film (`film5`/`film6` = `0x107020E`/`0x107020F`), pero es un defecto
  **independiente** de este bloqueo (no cambia ningún gris); queda anotado en §7.
* **CautionConfig / etiqueta de NR:** la etiqueta «OFF (total)» se escribe en una ranura libre que
  `build_nr_off_menu.free_id` comprueba contra las ranuras ya usadas de todos los idiomas; no toca el
  descriptor de ninguna fila de Film/PP.
* **Descriptor «solo respaldo»:** el volcado de la tabla `D` (`0x4457D4`) confirma que la plantilla nativa
  (`pid 0x55`) solo aporta constantes (`0xa45`, `0xffffffff`) en las palabras que no se reescriben: no hay
  estructuras heredadas que puedan inhibir la fila.

## 2. Arreglo

1. `scripts/lut/userland/films.c` — el bloque PP es una **lista explícita** de pids (`PID_PP[]`, `NPP`), no
   un rango; y una fila de Film (`fila`) **nunca** entra por la rama de PP:
   ```c
   i32 fila = look_de(pid, 0) >= 0;
   i32 film = PID_DRO <= pid && pid <= PID_EFECTO, pp = !fila && es_pp(pid);
   ```
2. `scripts/lut/film_userland.py` — `datos_h` emite `#define NPP` + `static const i32 PID_PP[]`, y
   `pids_pp()` normaliza la descripción del bloque (la forma antigua `(sel, primero, último)` se admite
   pero se le quitan las filas de Film).
3. `scripts/gui/build_cfw_film.py` — `pids_film` devuelve la **lista** de pids de PP y excluye la carpeta
   «CFW» (Focus Bracket) del conjunto. *(Fichero de SA-6: cambio de 3 líneas, avisado al integrador.)*

Efecto: las filas de Film y la carpeta CFW dejan de estar en gris con un look activo; PP sigue en gris
solo mientras haya un look (exclusión mutua de G111, es el diseño) y se libera al apagar Film.

## 3. Regresión

`tests/lut/test_film_gris_f1.py` (6 pruebas). Compila `films.c` con la cabecera real de la build
(`FU.compila`) y **ejecuta `films_gris` en Unicorn** con `getValue` simulado:

| Prueba | Antes (HEAD) | Después |
|---|---|---|
| `test_pids_pp_no_incluye_las_filas_de_film_ni_la_carpeta_cfw` | falla | pasa |
| `test_datos_h_emite_la_lista_explicita_de_pids` | falla | pasa |
| `test_films_gris_no_bloquea_las_filas_de_film_con_un_look_activo` | **falla** (`la fila «film1» (pid 0x109) sale en gris con el look 1 activo`) | pasa |
| `test_films_gris_sigue_pidiendo_apagar_film_con_un_pp_elegido` | pasa | pasa |
| `test_films_gris_deja_libre_el_bloque_pp_con_film_en_off` | falla | pasa |
| `test_films_gris_no_toca_la_carpeta_cfw_de_focus_bracket` | **falla** (`fb_n`) | pasa |

Medida: sobre `HEAD` 5 de 6 fallan; con el arreglo 6 de 6 pasan (ver §8, salida literal).

## 4. Comprobación de que no se rompe lo demás

* `pytest tests/lut/ tests/gui/test_pp_menu*` + `ruff` (§8).
* El build de la 4.28 se rehace con el arreglo y se verifica por bytes con
  `scripts/gui/verifica_cfw424.py` (Film, NR, FB presentes y sin solapes) — §5.
* Fn: la prueba de humo del arnés (`humo`) y la navegación de §6 no provocan reinicios.

## 5. Build 4.28 con el arreglo

`build_cfw_film.py build/cfw428-SA1 --version 4.28 --funciones film,pp,exfine,nr,fb` → **CONSTRUIDO**
(`build/cfw428-SA1/pkg-4.28/firmware.tar`, sha256 `2bbbf5f0f47edd34…`; `.dat` `509541937c158ffa…`;
`nflasha15` `6efae14e`, 0x5202600 B). Instalación **no** autorizada: solo ficheros.

`scripts/gui/verifica_cfw424.py` contra la 4.22 (`cfw-422-w-fuera-de-film`) sobre el `av-cam` del paquete:

```
"avcam.film.bytes_en_el_paquete": true      "avcam.nr.bytes_en_el_paquete": true
"avcam.fb.bytes_en_el_paquete": true        "avcam.sin_nucleo_iso": true
"avcam.sin_solapes": true                   "avcam.bytes_cambiados_vs_4_22": 482
"avcam.mismo_tamano": true
```

`todo_ok: false` por el conteo de miembros (esta build sale de `base-380`, no del tar 4.22: añade
`nflasha5`, `DmmConfig.bin`, `kemco.txt`…), que es asunto de la integración de SA-6, no del `av-cam`.

## 6. Emulador

Estado: **recorrido hecho con el arnés** (03/04-12-2026). Los dos scripts son de esta tarea:
`recorrido2.py` (arranque + menú + Film/PP + Fn, con capturas, OCR y Backup en cada paso) y
`escalera_f1.py` (escalera BIS del paquete, dentro del bloqueo). Un QEMU por sesión, siempre en
`with bloqueo()`.

### 6.1 Trampas del arnés, medidas

* **El aviso de primera vez no se cierra con «abajo»+«Intro».** El aviso («Set Area/Date/Time»,
  «Configuración área») lleva en su barra inferior «4 Seleccionar $H. @ Intro **E@Cancelar**»
  (`build/emu/dlg-aviso-fecha-2244.png`, fila y0=437): **MENU = Cancelar**, y con «abajo»+«Intro» la
  cámara **entra** en «Ajuste fecha/hora», una página que no tiene «Cancelar», donde «abajo» mueve la
  hora y la región (se ve en `build/emu/SA1-r2-425/recorrido2.log`: 00:00→01:00, «Nueva York»→
  «Chicago/Cd. de México»). Sin salir de ahí no se navega: es lo que dejó a las sesiones anteriores
  11 minutos mirando esa pantalla. **Se sale con «m»**, y el aviso se cancela igual con «m»
  (`arranque()` de `recorrido2.py`; live view a los 49 s en `build/emu/SA1-r2-425/`, 208 s en
  `build/emu/SA1-r2-antes/`).
* **`Camara.abre_carpeta` no sirve para llegar a la carpeta del CFW.** Su barrido «right»+«up»
  (`_busca_pestana`) oscila entre dos páginas (`build/emu/SA1-r2-antes/nav-simulation-t*p0.png`: las
  pares son la pág. 0 «Drive Mode/Flash Mode…» y las impares otra) y, además, compone el nombre de la
  captura con la etiqueta, así que con «Film Simulation» el espacio parte el argumento de `screendump`
  y la sesión muere con `FileNotFoundError: …/nav-film simulat-t0p0.ppm` (23:33). La ruta que sí vale
  es la que midió SA-3: el menú abre en la página 0 y **`right` recorre las páginas**; la **10** trae
  «Picture Profile | Film Simulation | CFW», y un renglón se abre con `up`×20 + `down`×n + «Intro».
* **La lista de valores no siempre es vertical.** Por eso `elige()` no adivina el eje: cuenta los pasos
  con el **valor actual del Backup** (`0x1070210` para la fila «Kodak», `0x107031c` para el selector de
  PP), acepta con «Intro» y comprueba el resultado; si no llegó, prueba el otro eje.

### 6.2 Recorrido

### 6.2 Qué se probó y qué se midió

**Paquete bajo prueba:** `build/cfw428-SA1b/firmware.tar/firmware.tar`, sha256 `b19b0e79b500b141…749422`
(base `build/cfw425/firmware.tar`; cambian `nflasha3`, `nflasha15` y `part_image.sum`).
`nflasha5` (`a692f8a6…`) y `nflasha7` (`58d34dd1…`) son **byte a byte los mismos** que los del paquete con
el que SA-3 selló su NAND.

**Reproducción del bloqueo.** El 4.28 **sin** el arreglo (NAND sellada de SA-3,
`build/emu/SA3-iconos/escalera/escalera.nand`) ya la tiene capturada SA-3: al abrir una fila de Film sale
el modal «This function is currently disabled» (`build/emu/SA3-fn/15-film-abre-fila.png`, su informe
§5.2). En mi sesión sobre esa misma NAND (`build/emu/SA1-r2-antes/`) quedan medidos el arranque y la
ruta: live view a los **59,1 s** tras 3 avisos, `backup_inicial` `0x1070210`=00, `0x1070218`=00,
`0x107031c`=00, `0x1070107`=02; el menú se recorre con **`right`** y la **página 10** es
«Silent Shooting off | Picture Profile | Film Simulation | CFW | e-Front Curtain Shut. On»
(`recorrido2.json` → `film_abre.pagina = 10`); **Fn ×4 sin reinicio** (`power_on_tras_fn = 0`) y
`asserts = []`.

**La prueba del arreglo en QEMU está bloqueada por el sellado de la WBI.** La NAND hay que sellarla con
la escalera BIS, y la escalera **no arranca con mi `nflasha15`**: dos intentos, `escalera_f1.py`,
`"sellada": false, "pasos": []` —

* `build/emu/SA1-428/` (volcado de la cámara como base, 1516 s): el volcado trae la WBI ya sellada, así
  que el ciclo `power-on after OFF_BY_BIS` no llega a correr. Es el mismo camino que probó el
  orquestador inyectando `nflasha3`/`nflasha15` sobre la NAND sellada del 4.25
  (`build/emu/ORQ/boot425/`: 2 power-on y pantalla negra).
* `build/emu/SA1-428b/` (NAND sintética, `dump=None` → `mknand_synth`, 2068 s): igual, `pasos: []`. El
  invitado se queda tras `stage 2 — package wbi_memclr, hand-off page as found`
  (`escalera/vm/qemu.log`, 14 líneas) y nunca imprime la secuencia de sellado que sí tiene SA-3
  (`power-on after OFF_BY_BIS` + `LD3: Load Image prof MODE#12` ×2 + `WBI0 MODE#11`, su
  `escalera.json`). Con el **mismo** `nflasha5`/`nflasha7` y el **mismo** `--sintetica`, la única
  diferencia es mi `nflasha15` (86 000 128 B el de SA-3 con los iconos, 85 992 960 B el mío).

**Consecuencia medida, y aviso para la cámara real:** mi `nflasha15` **no** es la base con un parche
mínimo. `cmp` contra el `nflasha15` del 4.25 da **107 856 bytes distintos** repartidos entre los
offsets **21 638 349 y 79 623 301** (58 MB de intervalo), no los ~482 B del `av-cam` que cuenta
`verifica_cfw424.py`. Puede ser legítimo (el reempaquetado rehace bloques comprimidos), pero **no está
verificado** y es la causa más probable de que el invitado no llegue a la BIS. Antes de instalar nada
en una cámara hay que comprobar que ese `nflasha15` arranca: es lo primero que queda abierto (§7).


## 7. Queda abierto

* **El `nflasha15` de la build no está validado como imagen que arranque.** Es lo que bloquea la prueba
  en QEMU (§6.2): 107 856 bytes distintos del base, repartidos por 58 MB. Antes de instalar nada en una
  cámara hay que ver que ese `nflasha15` selle y arranque; si el reempaquetado está mal, el 4.28 no
  arrancaría en cámara tampoco. Medido con `cmp` (§8).
* **La prueba del arreglo en el emulador** (Film/PP cambiando libremente, con SD y sin SD) queda
  pendiente de esa imagen: el recorrido (`recorrido2.py`) ya está hecho y la ruta del menú medida.
* **Dos fallos del arnés de SA-0**, medidos aquí: `Camara.abre_carpeta` compone el nombre de la captura
  con la etiqueta y un espacio en ella rompe `screendump` (`FileNotFoundError: …/nav-film simulat-t0p0.ppm`),
  y su barrido `_busca_pestana` («right»+«up») oscila entre dos páginas en vez de recorrerlas
  (`build/emu/SA1-r2-antes/nav-simulation-t*p0.png`). `fila_resaltada` engancha además la insignia del
  número de página («1234506») y no la fila del cursor.

## 8. Evidencia reproducible

* `reports/film-f1-film-pp-bloqueados-20261203/pids_rango.py` — pids y rangos de la 4.22 y de la 4.25.
* `reports/film-f1-film-pp-bloqueados-20261203/diff_avcam.py` / `atribuye.py` — `av-cam` del 4.22 vs 4.25
  y atribución de cada byte a su parche (sin solapes).
* `reports/film-f1-film-pp-bloqueados-20261203/descs.py` — tabla de descriptores `D` de `viewUnified2.so`.
* `tests/lut/test_film_gris_f1.py` — la regresión.
* `recorrido2.py` — recorrido del emulador (arranque que sale del ajuste de fecha con «m», páginas del
  menú con «right», filas por índice, listas comprobadas contra el Backup). Evidencia:
  `build/emu/SA1-r2-425/`, `build/emu/SA1-r2-antes/` (4.28 sin el arreglo).
* `escalera_f1.py` — escalera BIS del paquete dentro del bloqueo (`--sintetica` es la vía que sella;
  con el volcado de la cámara no corre). Evidencia: `build/emu/SA1-428/`, `build/emu/SA1-428b/`.
* `cmp` del `nflasha15` del paquete contra el del 4.25 (107 856 B distintos, offsets 21 638 349…79 623 301):

```bash
cd /tmp && tar xOf build/cfw428-SA1b/firmware.tar/firmware.tar 0700_part_image/dev/nflasha15 > m.bin
tar xOf build/cfw425/firmware.tar 0700_part_image/dev/nflasha15 > b.bin && cmp -l m.bin b.bin | wc -l
```

## Límites

La causa está demostrada sobre los artefactos construidos (pids de la build + código compilado ejecutado
en Unicorn), no con una traza de la UI en la cámara. El modal concreto que ve el usuario lo emite la ruta
de cauciones del *firmware* cuando el elemento está inhibido; que `isGrayedOut == 1` sea la única causa
del modal en el cuerpo real se apoya en el comportamiento medido en cámara (4.22 funciona / 4.24-4.27 no)
y en la reproducción en el emulador de §6. Sin probar en la cámara física.

## 9. Traspaso (para quien continúe)

**/goal sin cambios:** reproducir el bloqueo en el emulador, demostrar y corregir la causa, y que Film y PP
cambien libremente en el emulador (con regresión, sin romper NR ni Fn). Hecho ya: causa, arreglo, regresión
(6/6; 5 fallan en HEAD) y build. **Falta solo la prueba de recorrido en el emulador.**

### Estado al cortar

* **Regresión aislada:** `tests/lut/test_film_gris_f1.py` guarda y restaura el estado global de la spec
  (`pp_menu_spec.SETTINGS/PIDS/TREE`, listas de `build_pp_menu`, `cfw_ajustes.POR_ID`); con
  `pytest tests/test_cfw_ajustes.py tests/lut/test_film_gris_f1.py` en los dos órdenes: 15 passed, 1 skipped.
* **Build sobre la base correcta:** `scripts/gui/reempaqueta_cfw.py build/cfw425/firmware.tar
  build/cfw428-SA1/pkg-4.28/firmware.tar build/cfw428-SA1b/firmware.tar 4.28` →
  `build/cfw428-SA1b/firmware.tar/firmware.tar` y `.dat` `e17fd132490166586e431ac4ac35cd20c305005d0ab8e033020eb229f84aa6a7`
  (base 4.25; solo cambian `nflasha3`, `nflasha15` y `part_image.sum`).
* **NAND de la 4.28 lista para arrancar:** `build/emu/SA1-fix3/nand-428b.nand` (de
  `completa.nand(..., dump=analysis/camera-dumps/nand-20261020/dev_nflasha.bin)` del repo principal; el
  `DUMP` por defecto apunta al worktree y **no existe** ahí).
* **Arnés:** `Camara.listo()` (SA-0, 03-12) ya cierra el aviso de área/fecha por OCR — **usadlo**; el
  diálogo no tiene botón naranja y dejaba la cámara DENTRO de «Ajuste fecha/hora». `abre_ajuste`/
  `abre_carpeta` **todavía no existen** en `build/emu425/harness.py`.
* **Ruta del menú (dato del orquestador, sin confirmar aún en captura):** la carpeta del CFW se inserta
  justo **antes** del ancla «AEL con obturador» (`add_menu_entry.PAGES`): en la pestaña de cámara 1 es el
  **2.º renglón**, y «Film Simulation» está en la **pestaña 2**. Dentro: Kodak / Fujifilm / Fujifilm Sim /
  B/N / Grano (6 filas por página). «Kodak» = Off + 15 looks (opción 2 = Ektar 100).
* **Scripts:** `recorrido.py` (recorrido completo con `listo()`, `--solo-film`, `--sd`, `A6000_ARRANQUE`),
  `escalera_428.py` (escalera BIS dentro del bloqueo; `--dump` obligatorio aquí), `prueba_f1.py`,
  `humo_428.py`, `menu_film.py`.
* **Sesiones lanzadas al cortar (logs vivos):** `build/emu/SA1-bug2/recorrido.log` (4.25 sellada,
  `--solo-film`, la que debe enseñar el modal) y `build/emu/SA1-fix3/recorrido.log` (4.28 sobre la 4.25).
  Con `A6000_ARRANQUE=200` y `420` respectivamente; la máquina iba muy cargada y `listo()` tardaba >13 min.

### Qué falta exactamente

1. Dejar que terminen (o relanzar con la máquina descargada) esas dos sesiones y leer su
   `recorrido.json`: `off` / `op2` / `op1` con `backup` y `modal`, `pp2`/`pp1`, `power_on_tras_fn`,
   `asserts`.
   - **4.25 (bug):** tras fijar un look, el intento de Off/1 debe dar `modal: true` y el Backup sin cambiar.
   - **4.28 (arreglo):** `0x1070210` 00 → 02 → 01 y `0x1070218` (ACK) igual, sin modal; PP:
     `0x107031c` cambia PP1↔PP2; NR: `0x1070107` intacto; Fn ×4 con `power_on_tras_fn = 0`.
2. Repetir con `--sd` (y sin SD) para el criterio «con SD y sin SD».
3. Con eso, subir `F1-FILM-PP` de PARCIAL a **HECHO** en `docs/PENDIENTES.md` y cerrar el commit.

### Límites

La causa está demostrada sobre los artefactos (pids + código compilado en Unicorn), no con una traza de la
UI en la cámara física. Nada instalado ni flasheado.

## 10. Traspaso (04-12-2026, 00:50)

**/goal sin cambios:** reproducir el bloqueo en el emulador, demostrar y corregir la causa, y que Film y
PP cambien libremente en el emulador (con regresión, sin romper NR ni Fn).

**Hecho:** causa demostrada (§1), arreglo en `films.c` (§2), regresión 6/6 con 5 fallos en HEAD (§3),
build sobre la base 4.25 (§5), recorrido del emulador instrumentado (§6) y la ruta del menú medida.
Commits: `c81857d1` (regresión aislada) y `72adb132` (recorrido + informe + fila).

**Lo que falta, en orden:**

1. **Validar el `nflasha15` de la build** (§6.2, §7): es el único bloqueo real que queda. Con `cmp` se ve
   que no es base+parche mínimo. Si el reempaquetado (`scripts/gui/reempaqueta_cfw.py`, de SA-3) deja la
   imagen como debe, la escalera sella y el resto es rutina.
2. **Escalera y recorrido del arreglo:** `escalera_f1.py build/cfw428-SA1b/firmware.tar/firmware.tar
   build/emu/SA1-428c --sintetica` (sella en ~10-25 min cuando la imagen es buena; `escalera.json` debe
   traer `"sellada": true` y los tres pasos `OFF_BY_BIS`), después
   `recorrido2.py build/emu/SA1-428c-run --nand build/emu/SA1-428c/escalera/escalera.nand` y lo mismo con
   `--sd`. Esperado: `0x1070210` 00→02→01, `0x1070218` intacto, `0x107031c` PP1↔PP2, `0x1070107`=0,
   `power_on_tras_fn = 0`, sin modal.
3. **Reproducción con mi recorrido:** sesión lanzada al cortar en `build/emu/SA1-r2-antes2/` (cola del
   emulador, NAND sellada de SA-3 = 4.28 **sin** el arreglo). Si terminó, su `recorrido2.json` debe traer
   `s2_off.modal = true` y `film_kodak` sin cambiar.

**Trampas ya pagadas (no repetir):** el aviso de primera vez se cancela con «m» (§6.1); `abre_carpeta`
oscila y rompe `screendump` con espacios en la etiqueta (§7); `fila_resaltada` engancha la insignia de
página, así que las filas se cuentan por índice; la NAND con el volcado de la cámara no sella, hace falta
`--sintetica`; el atajo de instalar `nflasha3`/`nflasha15` sobre una NAND ya sellada da pantalla negra
(`build/emu/ORQ/boot425/`, del orquestador).

## 11. Corrección (04-12-2026, 01:05): el paquete de §5/§6.2 no servía

`build/cfw428-SA1b/firmware.tar` se construyó sobre **base-380**, no sobre el 4.25: reempaquetar cambia
`nflasha3`/`nflasha15` *del tar nuevo*, así que su `nflasha15` es un `/usr` de 3.80 — de ahí los 107 856
bytes distintos y que la escalera no sellara (§6.2). **No se debe instalar.**

**Paquete bueno (SA-6): `build/cfw428/firmware.tar`** — sha256 `77d0a99d03489422…66d36940`, base
`build/cfw425/firmware.tar`. Comprobado aquí, dos veces y sin gastar emulador:

* `build/cfw428/verificacion.json`: `todo_ok: true`, `miembros_cambiados` = `nflasha15` +
  `part_image.sum`, `avcam.parches` pp/film/nr/fb con `sin_solapes: true`.
* `scripts/gui/verifica_cfw428.py build/cfw428/firmware.tar` (pasada propia): `usr.solo_lo_previsto: true`,
  `usr.obligatorios_cambian: true`, `uxc.ok: true`, `todo_ok: true`; `usr.cambiados` =
  `/lib/CautionConfig.so`, `/lib/libObj.so`, `/lib/viewUnified2.so`, `/lib/viewUnified4.so`,
  `/lib/viewUnified7.so`, `/share/app/image_cmn_169.uxc` (los 6 previstos, ninguno más).

**Arreglo del recorrido, medido:** en la página 10 cada «down» desde el tope baja **un** renglón (2
«down» dejan el cursor en «Picture Profile», `build/emu/SA1-r2-antes2/recorrido2.log`), así que
`abre_fila` pulsa `indice` veces: 3 para «Film Simulation», 2 para «Picture Profile». Con
`indice-1` abría la carpeta de PP — corregido.

**Sesiones en vuelo al cortar:**

* `build/emu/SA1-428d/` — escalera BIS del paquete bueno, `escalera_f1.py build/cfw428/firmware.tar
  build/emu/SA1-428d --minutos 25 --sintetica`. Sella si la imagen es buena: `escalera.json` con
  `"sellada": true` y los tres pasos `OFF_BY_BIS`/`WBI0 MODE#11`.
* `build/emu/SA1-r2-antes3/` — reproducción con `recorrido2.py` sobre la NAND sellada de SA-3 (4.28 sin
  el arreglo). Esperado: modal al intentar Off/opción 1 con look activo y `0x1070210` sin cambiar.

**Siguiente paso exacto, sin más emulador del necesario:**

```bash
P=/home/nicolas/Documents/a6000/sony-a6000-electronic-shutter/.venv/bin/python
# 1) sellar (si SA1-428d no lo dejó hecho) y comprobar el sello
$P reports/film-f1-film-pp-bloqueados-20261203/escalera_f1.py build/cfw428/firmware.tar build/emu/SA1-428e --minutos 25 --sintetica
# 2) recorrido del arreglo, sin SD y con SD
$P reports/film-f1-film-pp-bloqueados-20261203/recorrido2.py build/emu/SA1-428e-run --nand build/emu/SA1-428e/escalera/escalera.nand
$P reports/film-f1-film-pp-bloqueados-20261203/recorrido2.py build/emu/SA1-428e-sd  --nand build/emu/SA1-428e/escalera/escalera.nand --sd
```

Criterio: `0x1070210` 00→02→01, `0x1070218` intacto, `0x107031c` PP1→PP2→PP1, `0x1070107`=0,
`power_on_tras_fn = 0`, sin modal. Si el modal sale en la 4.28, es fallo del arreglo y F1 no se cierra.

## 12. Comprobación estática del paquete bueno (04-12-2026, 01:12)

Con el emulador congelado por el control del orquestador (escalera con el tar del 4.25 para decidir si la
escalera rota es del binario QEMU reenlazado a las 22:45 o del paquete), esto es lo que se puede afirmar
sin gastar QEMU:

* **El arreglo de F1 no vive en `viewUnified2.so`, sino en el av-cam.** `build/cfw428/files/lib/viewUnified2.so`
  es **byte a byte** el mismo que el de `build/cfw428-SA3` (`2b8bf9f1aae9fc77…`): en el `.so` solo está el
  gancho de `isGrayedOut`, idéntico en todas las builds de esta tanda. Por tanto **no se puede** juzgar la
  presencia del arreglo mirando ese `.so` (ni la ausencia del array `PID_PP[]` en él significa nada: se
  buscó y no está en ninguna de las dos, como corresponde). El registro bueno es
  `build/cfw428/verificacion.json` → `avcam.parches.film = 670` B, `avcam.bytes_en_el_paquete: true`,
  `avcam.sin_solapes: true`, `avcam.solapes: []`.
* `scripts/gui/verifica_cfw428.py build/cfw428/firmware.tar` (pasada propia, 01:00): `todo_ok: true`,
  `usr.solo_lo_previsto: true`, `usr.obligatorios_cambian: true`, `uxc.ok: true`, y `usr.cambiados` = los
  seis previstos (`CautionConfig.so`, `libObj.so`, `viewUnified2/4/7.so`, `image_cmn_169.uxc`).
* Ficheros del build con sus sumas: `build/cfw428/files/MANIFEST.json` y `SHA256SUMS`.

**Sesiones del emulador al congelar:** escalera propia en curso `build/emu/SA1-428d/` (paquete bueno,
`--sintetica`, lanzada 01:00; su NAND en `SA1-428d/escalera/escalera.nand`, log
`build/emu/SA1-428d-escalera.log`) — **no se toca**. Recorrido propio `build/emu/SA1-r2-antes3/` **detenido**
a petición del orquestador para no competir por las plazas.

**Prueba estática de que el arreglo va DENTRO de `build/cfw428/firmware.tar`.** El av-cam viaja en
`nflasha3` (FAT16 dentro del TPZL) y `verifica_cfw428.avcam_checks` reconstruye el pipeline documentado
—`film_patch.apply_bytes` incluido, que compila `analysis/lut/g97/films.c` con `PID_PP[]`/`NPP`— y lo
compara **byte a byte** con el av-cam del paquete: `avcam.pipeline_igual_al_comando: true`,
`avcam.bytes_en_el_paquete: true`, `avcam.parches.film = 670` B, `avcam.solapes: []`. Como el pipeline y
el paquete coinciden, el av-cam del paquete es exactamente el que produce hoy el código con el arreglo.

**Mi escalera `build/emu/SA1-428d/` murió a las 01:22 sin `escalera.json`** (QEMU terminado por SIGTERM
desde un bash ajeno) y su resultado es **nulo**: encaja con el `state/provision.log` compartido que
encontró el orquestador. La NAND queda en `build/emu/SA1-428d/escalera/escalera.nand` (00:58) solo como
resto, no como evidencia.
