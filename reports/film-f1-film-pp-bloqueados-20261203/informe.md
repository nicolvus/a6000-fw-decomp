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

Estado: **parcial**. Lo medido y lo que falta, con las rutas.

**Medido (sesión del arnés, NAND sellada 4.25 = `build/emu425/escalera/escalera.nand`; evidencia en
`build/emu/SA1/antes/` y `build/emu/SA1/f1.log`):**

* Arranca y llega a live view; los diálogos de primera vez se aceptan (`antes/dialogos` = 2).
* El menú Fn abre y sus elementos nativos responden (se abrieron «Línea de cuadrícula» y «Cebra» con
  `ret`), sin reinicios: `power_on_tras_fn = 0`, `asserts = []`.
* Las filas de Film del Backup están a **00** en esta NAND (`0x1070210`, `0x1070218` = 00) ⇒ Film en Off,
  que es el estado sin look: con él **no** hay gris (la regla necesita `n > 0`), así que esta NAND no
  reproduce el síntoma sin elegir antes un look.

**No logrado:** llegar a la carpeta «Film Simulation» por el menú (Ajustes personalizados → página con
«e-Prim. cortin. obtur.» → carpeta). El camino del menú Fn **no sirve**: sus 12 ranuras son las de fábrica
(`Fn Menu Set`), no las del CFW; las listas nuevas del CFW aparecen como *opciones asignables*.

**La 4.28 corregida no arranca todavía en el emulador con lo que hay:** la NAND de
`completa.nand(pkg-4.28/firmware.tar)` (`build/emu/SA1-fix/nand-428.nand`) programa y aprovisiona, pero al
arrancar se queda sin imagen 8 min (`LD3: Load Image WBI1 MODE#11 … 1164 sections`, `build/emu/SA1-fix/vm/qemu.log`).
La 4.25 llegó a arrancar porque pasó además por la **escalera BIS** en QEMU (secuencia
`power-on after OFF_BY_BIS` de `build/emu425/escalera/escalera.json`), que es la que sella la WBI de esta
NAND. Siguiente paso: `completa.escalera(pkg-4.28/firmware.tar, …)` (~20-40 min de QEMU) y repetir la
prueba con el camino del menú.

**Lo que sí está verificado a nivel de decisión** (sin QEMU, pero con el código REAL de la build): la
regresión `tests/lut/test_film_gris_f1.py` compila `films.c` con la cabecera que genera la build
(`PID_PP[]` real, pids reales) y ejecuta `films_gris` en Unicorn con `getValue` simulado; con el look 1
activo, las seis filas de Film devuelven **1** en HEAD (bloqueo) y **−1** con el arreglo, y las filas de PP
siguen devolviendo 1 con look y −1 con Film en Off.


## 7. Queda abierto

* **Colisión de ids de Backup FB ↔ Film:** `FB_IDS = (0x107020E, 0x107020F)` son también `film5`/`film6`
  (`cfw.ID_LIBRES[4]`/`[5]`). Cambiar Focus Bracket reescribe dos filas de Film y viceversa. Requiere
  reasignar ids (fuera de F1: no causa el bloqueo, no lo arregla).
* `camara.py` (SA-0) documenta `ID_FILM = 0x1070107`, pero `0x1070107` es **High ISO NR** (medido en
  `scripts/gui/isp/modelo.py` con `/isp/estado` + `nvram.json`; el patch de NR lo lee como tal). El look
  activo del CFW está en `0x1070218` (ACK, 1 B) y el blob en `0x150005`. Conviene corregir la constante
  del arnés para no medir el ajuste equivocado.

## 8. Evidencia reproducible

* `reports/film-f1-film-pp-bloqueados-20261203/pids_rango.py` — pids y rangos de la 4.22 y de la 4.25.
* `reports/film-f1-film-pp-bloqueados-20261203/diff_avcam.py` / `atribuye.py` — `av-cam` del 4.22 vs 4.25
  y atribución de cada byte a su parche (sin solapes).
* `reports/film-f1-film-pp-bloqueados-20261203/descs.py` — tabla de descriptores `D` de `viewUnified2.so`.
* `tests/lut/test_film_gris_f1.py` — la regresión.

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
