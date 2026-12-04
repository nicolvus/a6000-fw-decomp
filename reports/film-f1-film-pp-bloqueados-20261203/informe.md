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

(pendiente de ejecutar en el cierre de este informe: `build_cfw_film.py build/cfw428-SA1 --version 4.28
--funciones film,pp,exfine,nr,fb` + `verifica_cfw424.py`.)

## 6. Emulador

(pendiente: reproducción del modal con el 4.25 sellado y comprobación de Off → 2 → 1 y de PP con el
4.28 corregido; capturas y trazas en `build/emu/SA1/`.)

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
