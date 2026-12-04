# F5 — «Min.SS» **dentro del firmware**: límite de velocidad en A con ISO AUTO, sin nada externo

**Área**: SA-4 · **Worktree**: `work/camara-integrado` · **Base**: `e48f951d`.
**Sin cámara, sin flasheo, sin SWD.** Bytes del `av-cam.bin` 3.21 (`b60c845c…`) + Unicorn sobre la función
real + paquete construido y verificado byte a byte. Continúa
[shutter-f5-iso-auto-max-20261204.md](shutter-f5-iso-auto-max-20261204.md), que cerró el máximo del rango ISO
AUTO en negativo.

## 0. Resultado en una línea

«Min.SS» está **implementado en el firmware** (`av-cam`), con su fila «Vel. mín. A» en la carpeta **CFW** del
menú: con la fila activa y un límite **L**, en **A** la AE no elige una velocidad más lenta que **L** mientras
el ISO no esté en el **techo de su rango**; cuando el ISO toca el techo, el suelo vuelve al de fábrica y la
velocidad queda libre. **No hace falta nada fuera de la cámara**: el límite sale del Backup de la propia
cámara (id `0x1070205`) y el techo es el que la decisión de la AE usa, leído en ejecución.

## 1. El gancho y su semántica (bytes)

La decisión del par (SS, ISO) es `0x437b061c` (la llama el control de exposición en `0x4383ff8e`). Su suelo de
velocidad de fábrica es **`[AE+0x38]`**:

```
0x437b0754  ba f8 38 30   ldrh.w r3, [sl, #0x38]   ; suelo de Tv
0x437b0758  bb 42         cmp    r3, r7
0x437b075a  28 bf         it     hs
0x437b075c  bb 46         movhs  r7, r3            ; Tv = max(Tv, suelo)
```

Se sustituye **sólo** `0x437b0754` (4 B) por `bl 0x43fb86c0` — la cueva deja en `r3` el suelo efectivo.

El segundo gancho cierra el eje ISO. La instrucción original:

```
0x437b07de  c8 f5 80 53   rsb.w r3, r8, #0x1000   ; r3 = 0x1000 − Sv  (Sv = lado ISO)
```

Se sustituye por `bl 0x43fb86d0`, que reproduce la instrucción y anota si `r8` llegó al **suelo de la ventana
del eje ISO**, que la propia función tiene en `[sp,#0x10]` (lo devuelve `0x4383c7c4`,
`movw r0,#0x801`; se lee en ejecución, no es una constante del parche).

**Por qué `r8` == ese suelo es «el ISO en el máximo del rango»**: al final de la función,
`out[2] = 0x1000 − r8` y `out[2]` es el lado ISO en Q8.8 (`0x100` = 1 EV, `0` = ISO 100), así que
`r8 = 0x801` ⇒ `out[2] = 0x7ff` ⇒ **ISO ≈ 25 500**, el techo del ISO AUTO de la A6000 (25 600). Medido en
Unicorn con los bytes reales (§6): ninguna combinación da `out[2] > 0x7ff`.

Semántica implementada, exactamente:

| situación | suelo de Tv | efecto |
|---|---|---|
| fila en `Off` | de fábrica | nada cambia (comparado con el binario sin parche, §6) |
| fila con L, ISO por debajo del techo | **L** | la AE sube el ISO en vez de bajar de L (`out[2]` sube 0x100 por cada 0x100 de suelo) |
| fila con L, cuadro anterior con el ISO **en el techo** | de fábrica | la velocidad queda libre: la cámara hace lo que ya hacía |
| byte del Backup fuera de la tabla (> 6) | de fábrica | seguro ante NVRAM corrupta |

La marca de saturación vive en la cueva y se refresca en cada llamada; el límite `L` se relee del Backup cada
`REFRESCO = 30` llamadas (≈1 vez por segundo a 30 Hz de AE) para no meter una lectura de servicio en cada
ciclo. No hay ninguna dependencia externa: ni SD, ni PC, ni telnet; el ajuste persiste en la NVRAM de la
cámara y el efecto lo ejecuta `av-cam` en cada cuadro.

## 2. El «máximo del rango»: qué es y qué no es

* **Lo que hay** (VERIFICADO por bytes + Unicorn): el techo del eje ISO de la decisión
  (`0x4383c7c4 → 0x801`), que es el único máximo de ISO que la AE usa, y el mínimo en `+0x58`/`+0x5a`.
* **Lo que no hay**: un rango ISO AUTO configurable por el usuario. Las filas del rango **existen** en
  `viewUnified4.so` — subtabla «AUTO» en `0x1b16b4` (14 filas, ids `0x27…0x34`; texto/iconos en las palabras
  3/6/9, sin id de Backup: `campos 3..5 y 8 nulos`) — pero `0xf0ae0` las oculta con
  `CmnMenuTableUtil::setValid(id,false)` (G104 §8.5: oculta `0x2f–0x32`, `0x34`, `0x3c`, `0x3e`, entre otras),
  así que en la A6000 el rango no se elige. El barrido por «forma» de los ids de Backup (371 con 1–2 B y valor
  ≠ 0; 456 cumplen «valor con forma de ISO + literal») **no discrimina**, porque el espacio de código del ISO
  solapa cientos de enumeraciones de `libObj` (informe anterior §5).
* **Consecuencia**: el «máximo del rango» que el mod necesita es el techo de la AE, y es lo que usa el gancho.
  Si alguna vez se expusiera un rango menor, este gancho seguiría midiendo el techo real de la decisión: habría
  que cambiar el gancho al campo del rango, y el sitio ya está escrito (§7).

## 3. La fila del menú y el id de Backup

`scripts/cfw_ajustes.py`:

```python
Ajuste("vel_min_a", "Vel. mín. A", ID_MIN_SS, min_ss_patch.OPCIONES, PID_PRIMERO + 13)   # pid 0xF6
ID_MIN_SS = 0x1070205
```

* **Opciones** (el byte guardado es el **índice**, como todos los ajustes del CFW): `Off`, `1/30`, `1/60`,
  `1/125`, `1/250`, `1/500`, `1/1000`. El valor que entiende el parche es el **código de Tv** de la cámara,
  `0x1000 + 256·log2(n)` (`0x100` = 1 EV): `1/30 = 0x14E8`, `1/60 = 0x15E8`, `1/125 = 0x16F7`,
  `1/250 = 0x17F7`, `1/500 = 0x18F7`, `1/1000 = 0x19F7`. `Off = 0`.
* **Id de Backup**: barrido G56 §2 con **una pasada** de literales (`shutter_limit_iso_max.indice_literales`)
  sobre el volcado `build/g57-f2/ajuste/Backup.bin` (16 102 propiedades) + `/usr` 3.21/4.25 + `av-cam.bin`,
  excluyendo los 341 ids de PP (`analysis/gui/isp/pp_ids.json`, `0x10701d6…0x107063b`): en la página
  `0x1070200…0x10702ff` quedan **47 libres** de 256 que existen; en el hueco ya usado por el CFW
  (`0x1070200…0x107021f`) están libres `0x1070203`, `0x1070204`, `0x1070205` y `0x1070207` (`0x1070206` y
  `0x1070208/09` son de S&Q y Zebra). Se toma **`0x1070205`**: 1 B, valor 0, sin literal de 32 bits.
  Criterio negativo (G56 §2): no excluye un acceso `base + índice`; se revalida en cámara (§8).
* **Carpeta**: la fila entra en «CFW» por `cfw_ajustes.configurar_menu` (carpeta `TREE`), sin tocar nada más
  del menú.

## 4. La cueva

| zona | intervalo | uso |
|---|---|---|
| Film | `0x43fb7e80…0x43fb8150` | 0x2d0 B |
| Focus Bracket (reubicado) | `0x43fb8160…0x43fb8260` | 3 tramos |
| ISO | `0x43fb8280…0x43fb8360` | cueva + tabla de 48 entradas |
| NR | `0x43fb8380…0x43fb8480` | 0x100 B reservados |
| OpenGate | `0x43fb8580…0x43fb86a4` | 2 cuevas |
| **Min.SS (esta función)** | **`0x43fb86c0…0x43fb87c8`** | 0x120 B reservados (264 usados) |
| libre hasta el final de `ZONA_G18` | `0x43fb87c8…0x43fb8ee0` | 0x718 B |

Medido aplicando de verdad `film + iso + og + nr + fb` y viendo qué bytes quedan escritos
(`build/f5-iso/mapa_zonas.py`): el hueco de `+0x2d0…+0x400` que proponía el `/goal` **está ocupado por Focus
Bracket**, así que la cueva va al tramo libre detrás de OpenGate. `apply_bytes` comprueba
`comprobar_zonas` + que el tramo esté a cero antes de escribir, y la regresión comprueba que no solapa con
film/iso/nr/og/fb.

Contenido: dos cuerpos de código (suelo y saturación), la tabla de 7 valores y tres palabras de estado
(`L` cacheado, marca de saturación, contador de refresco).

## 5. Integración en la build

* `scripts/gui/build_cfw_film.py`: `import min_ss_patch`, `"minss"` en `FUNCIONES` y una línea en `bionz_de`
  (después de fb, para que la comprobación de ceros vea todas las demás cuevas).
* `--funciones film,pp,exfine,nr,fb,og,minss` produce el paquete; `verifica_cfw428` reconstruye con
  `F.bionz_de(FUNC)`, así que al pasarle la misma lista verifica el av-cam **byte a byte** con el parche.
* El ajuste **no** necesita iconos ni textos nuevos de Sony: la etiqueta la pone `cfw_ajustes` en los 25 idiomas
  como el resto de filas del CFW.

## 6. Verificación

### 6.1 Regresión Unicorn (bytes reales, `tests/gui/test_min_ss_patch.py` — 9 verdes)

Ejecuta `0x437b061c` entera con el parche y sin él, con `Backup_read` simulado (stub que deja el índice de la
opción y devuelve 0). Escena oscura: `a = 0x1400` (Tv propuesta), `b = 0x1000` (ancla ISO), `r1 = 0x1000`.

| caso | `out[0]` (Tv) | `out[2]` (lado ISO) |
|---|---|---|
| sin parche | `0x1400` | `0x400` |
| `Off` (opción 0) | `0x1400` | `0x400` |
| byte fuera de tabla (9) | `0x1400` | `0x400` |
| `1/125` (opción 3) | **`0x16f7`** | `0x6f7` |
| `1/125` con el ISO saturado | `0x1400` | `0x400` |
| `1/1000` (opción 6) | `0x19f7` | `0x7ff` (techo) y marca `sat = 1` |

`test_sin_parche_la_ae_puede_bajar_del_limite` **falla sin el parche** (es el caso de control: la AE baja de
L). Las demás pruebas cubren: Off = fábrica, byte fuera de tabla, liberación al saturar, escritura de la marca
de saturación, lectura/caché del Backup (con `cnt == REFRESCO`), tabla de códigos de Tv, bytes del parche
(hooks, id como `movw/movt`, idempotencia, ningún byte tocado fuera de los hooks y la cueva) y ausencia de
solape con las cuevas de film/iso/nr/og/fb.

### 6.2 Bytes del paquete

`build/cfw428-SA4/pkg-4.28/firmware.tar` con `--funciones film,pp,exfine,nr,fb,og,minss` (`sha256`
`81c26fe8…bccc`; `.dat` `7e7e48b9…0c4`). El `av-cam` que viaja dentro de `nflasha3` (11 427 236 B) lleva:

* `0x437b0754` = `bl 0x43fb86c0` y `0x437b07de` = `bl 0x43fb86d0` (los dos ganchos),
* la cueva `0x43fb86c0…0x43fb87c8` idéntica a la de `min_ss_patch.cueva()`,

y **ejecutado** (Unicorn sobre ese mismo binario): `Off` → `0x1400`; `1/125` → `0x16f7`; `1/125` con la marca
de saturación → `0x1400`. Es `test_el_avcam_del_paquete_lleva_el_parche_y_se_comporta`, que se salta si el
paquete no está construido.

Sobre la build completa, Min.SS cambia **149 B**: 8 en los dos ganchos y 141 en la cueva; ni un byte en las
zonas de Film, ISO, NR, OpenGate o Focus Bracket.

### 6.2-bis. `verifica_cfw428` (bytes del paquete frente al pipeline)

`verifica_cfw428.py build/cfw428-SA4/pkg-4.28/firmware.tar build/cfw425/firmware.tar
--funciones film,pp,exfine,nr,fb,og,minss` — lo que atañe a esta función, **todo en verde**:

| comprobación | resultado |
|---|---|
| `avcam.mismo_tamano` · `avcam.bytes_en_el_paquete` · `avcam.pipeline_igual_al_comando` | `true` |
| `avcam.sin_solapes` · `avcam.sin_nucleo_iso` · `avcam.sin_opengate` | `true` |
| `avcam.cuevas_sin_solape` · `avcam.cuevas_en_zona_g18` | `true` |
| `sumas.ok` (`nflasha3` y `nflasha15`) | `true` |

`todo_ok` sale `false` **por la receta, no por el parche**: el verificador espera la entrega completa del 4.28
y este paquete no lleva las funciones que no se le pidieron —`uxc.*` (iconos), `grano.*` (G123),
`libObj.*serie*` (Focus Bracket serie) y el conjunto de miembros de esa receta—. Para que lo verifique, el
`av-cam` del pipeline del verificador aplica ahora también `min_ss_patch` cuando `minss` está en
`--funciones` (una línea en `avcam_checks`), y es lo que hace que `pipeline_igual_al_comando` case.

### 6.3 Emulador

**No hay medida de emulador de esta función, y no puede haberla hoy**: el emulador no ejecuta la AE (OSD
`F--`, medido tres veces: `f5-trampa3`, `f5-trampa4` y el volcado de RAM del informe anterior) y la escalera
BIS no sella paquetes nuevos desde las 22:45. Lo que sí está verificado es lo que decide: la función real
ejecutada con sus bytes (§6.1) y el paquete byte a byte (§6.2).

## 7. Límites (lo que este informe **no** prueba)

* **No está probado en cámara**: no se ha instalado el paquete ni se ha disparado con él. Falta ver que la fila
  aparece en la carpeta CFW, que el byte persiste y que en A el OSD cambia de velocidad como dice §6.1.
* **El techo es el de la AE, no un rango de usuario**: en la A6000 el rango ISO AUTO no se configura (las filas
  están ocultas por `0xf0ae0`). Si se expusiera, el gancho habría que moverlo al campo del rango; el sitio de la
  decisión y la cueva ya están.
* **Histéresis de un cuadro**: la liberación del suelo se decide con la marca del cuadro anterior. Con la AE a
  30 Hz el retardo es de ~33 ms; no se ha medido en cámara si eso se ve como un parpadeo del OSD.
* **Coste y contexto**: una lectura de Backup cada 30 llamadas de la decisión (≈1 Hz). No se ha medido la
  latencia de `Backup_read` (servicio `0x435613b0`) en la cámara ni si es seguro llamarlo desde el hilo de la
  AE a 30 Hz; el mismo servicio ya se llama desde la cueva del Bulb Timer, pero en otro contexto. Si diera
  problemas: subir `REFRESCO` o leer el byte en el gancho de `0x437b0810` (el desempaquetador del bloque, que
  corre al cambiar los ajustes, no en cada cuadro).
* **La marca de saturación es por proceso**: si la cámara conmutase de sensor/objeto de AE (`0x43ea5b4c` vs
  `0x43eee770`), la marca es la misma; no se ha medido el caso.
* **Ids de Backup**: el criterio es negativo (sin literal de 32 bits). `0x1070205` es 1 B = 0 en el volcado y no
  es id de PP, pero un acceso `base + índice` no se puede descartar por estático; se revalida con la cámara.
* **El byte fuera de tabla** se trata como `Off`; no se ha probado qué escribe la UI con la NVRAM corrupta.

## 8. Reproducción

```bash
P=/home/nicolas/Documents/a6000/sony-a6000-electronic-shutter/.venv/bin/python
cd /home/nicolas/Documents/a6000/work/camara-integrado

# regresión (falla sin parche el caso de control) y estilo
$P -m pytest tests/gui/test_min_ss_patch.py -q
$P -m ruff check scripts/gui/min_ss_patch.py tests/gui/test_min_ss_patch.py scripts/cfw_ajustes.py

# paquete con la función y verificación byte a byte
$P scripts/gui/build_cfw_film.py build/cfw428-SA4 --version 4.28 --funciones film,pp,exfine,nr,fb,og,minss
$P scripts/gui/verifica_cfw428.py build/cfw428-SA4/firmware.tar build/cfw425/firmware.tar \
   --funciones film,pp,exfine,nr,fb,og,minss

# el mapa de zonas y el parche suelto
$P build/f5-iso/mapa_zonas.py
$P scripts/gui/min_ss_patch.py analysis/rea-independent/input/av-cam.bin /tmp/av-cam-minss.bin
```

## 9. Hashes

* `analysis/rea-independent/input/av-cam.bin` (3.21):
  `b60c845ccb90c0ff86b7f62f1f3f2ecda714aa20c37805959ebee2b429e56bb9`.
* `av-cam` con Min.SS sobre la build completa (film+iso+og+nr+fb+minss, antes de empaquetar):
  `ac90bdad5b347ffdf26927b319579261180745a81f701542cfa21eaff0bc08a5`.
* Paquete: `build/cfw428-SA4/firmware.tar` (§8; su `sha256` lo imprime `verifica_cfw428`).
