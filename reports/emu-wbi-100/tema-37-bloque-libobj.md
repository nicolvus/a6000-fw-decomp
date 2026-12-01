# Tema 37 — El bloque inyectado (`ANADE-LZ`) de `libObj`/`CautionConfig` y el factor 19

**Estado: CERRADO (veredicto: AJENO al camino del factor 19).** Árbol `$HOME/.cache/a6000-emu/ag37`, solo
lectura del PC: ningún QEMU, ninguna cámara, ningún commit. Etiquetas: **MEDIDO** (comando/fichero
reproducible), **VERIFICADO EN BYTES** (offset/hash), **INFERENCIA**, **HIPÓTESIS**.

## 0. Respuestas cortas

1. El bloque inyectado es **de menú**: una copia de la tabla de reubicaciones en un `PT_LOAD` nuevo, las
   tablas de opciones de los ajustes nuevos (Film/PP) y una cueva de código con `set`/`get` de ajustes.
   No contiene ni una tabla térmica ni una caution (§1, §2).
2. **No toca el camino del 19**: el emisor `libObj@0x802f84` (`bl` único desde `0x80362c`), la petición
   `0x41acd4`/`0x41b330` (pool `0x41b3a0` = `0x920141`), el segundo emisor `0x7e7a80` (pool `0x7e7b28`) y la
   tabla `OFF_BY_*` de `0xfd41a0`/`0xfd4350` son **idénticos byte a byte** en 4.11 y en 4.20 (§3).
   `libObj` **no gana ninguna reubicación** ni ningún símbolo: el bloque no puede llamar a nada nuevo.
3. Lo que el CFW **cambia** (no solo añade) son 434 B de `.text` de `libObj` en 11 ventanas de menú, 30 B de
   su `.data.rel.ro` (6 listas de opciones) y, en `CautionConfig`, 13 B de `.data`, 39 B de `.got`, 6 B de
   `.text` y `DT_REL`; **nada** en `.rodata` ni en `.data.rel.ro` de `CautionConfig` (§4).
4. **Cautions**: las tablas son idénticas (`m_cautionTbl_5WayME` 0x181ccc/0xd510 `83abce35…`, grupos
   0x180970/0x135c `dc83d0e2…`, modos 0x18f1dc/0x64 `2d4d3508…`; `IdMax` 3 409/1 239/*25*), el bloque no añade ni modifica ninguna
   entrada ni umbral, y `CautionConfig` **no mapea ninguna caution a un factor de apagado**
   (`getFactorTable`/`getFactorIdMax`/`getExtFactorIdMax` devuelven 0, §5).
5. El aviso «calentamiento» por caution de userland **no puede** explicar la diferencia 4.11↔4.20: las
   tablas y el motor (`libScalarDaemon.so`, idéntico según el tema 12) son los mismos en las dos.
   La hipótesis del orquestador queda **descartada como causa del CFW** (§5.4).
6. **av-cam**: el parche ISO **no está aplicado** en el 4.20 sellado (bytes originales en `0x5C64F2` y en el
   literal `0x273124`); las diferencias de `av-cam` son tablas del PP/gamma nuestras (§6).

## 1. Inventario del bloque (VERIFICADO EN BYTES, `pyelftools` + `capstone`)

Ficheros: **A** = `build/wbi_propio/cfw-420-sellada-pc-a5/package-4.20` (`libObj.so` 18 127 472 B
`f5d90277…`, `CautionConfig.so` 2 767 952 B `8bac5bb3…`, `viewUnified2.so` 8 216 112 B `78669e63…`,
`libmprctrl.so` 221 700 B `31cc9e0a…`); **B** = `build/wbi_propio/candidato-bis-411/package-4.11`
(17 436 172 `de94ffcd…`, 1 900 940 `4fbb210a…`, 7 226 968 `ffcd0360…`, 221 700 `514e1411…`);
**C** = base Sony `analysis/camera-extract/usr/lib/libObj.so` (17 436 172 `8e8a937a…`).

| fichero | `PT_LOAD` sin sección (off → VA, flags, `filesz`) | contenido |
|---|---|---|
| `libObj.so` A | `0x1149000`→`0xfcb000`, 7, `0xa70` | código `0x434` B + tabla de 341 `u32` (valores 0…11) + bandera `0` (VA `0xfcb988`) + tabla de 7 cabeceras (`0xe0`) |
| | `0x10a8000`→`0x10e8000`, 6, `0xa0b80` | copia de `.rel.dyn` (81 993 entradas, `0xa0248`, **idéntica** a la del fichero) + `0x800` de holgura + marca `ANADE-LZ` (VA `0x1188a48`) + 76 `u32` (ids `0x1ad`…`0x585`) |
| `CautionConfig.so` A | `0x1d0000`→`0x1d0000`, 4, `0x18c` | datos de ajuste (`0x0204f3e8`, `6`, …) |
| | `0x1d8000`→, 6, `0x4cf78` | tabla de reubicaciones de una **pasada anterior** (39 407 entradas de 8 B) |
| | `0x228000`→, 6, `0x3f370` | ídem, pasada intermedia (32 366) |
| | `0x268000`→, 6, `0x3bc50` | **la viva**: 30 273 entradas (`DT_RELSZ`) + `0x800` + marca `ANADE-LZ` (VA `0x2a3a08`) + 144 `u32` (nodos Film/PP con `0x0204eea3`, `6`, `0xb`, `1`, …) |
| `viewUnified2.so` A | `0x4d0000` `0xb35b4`, `0x588000` `0xb3660`, `0x640000` `0xb8d58` (7=RWX) | copias de la tabla de reubicaciones de pasadas anteriores |
| | `0x700000`, 6, `0xb4df0` | **la viva** + marca (VA `0x7b4c88`) + 88 `u32` (`8,0xb,0xd,0xe,0,9,0xa,0xa45…`) |
| | `0x7b8000` `0x10`; `0x7c0000` `0x190` (5); `0x7c8000` `0x1de30` (5) | cueva viva de 0x190 (`bl` desde `0x13f626` y `0x3621be`) y dos copias de un bloque de código no referenciado |
| `libmprctrl.so` A | — | 158 B de código nuevo en la cola del primer `PT_LOAD` (VA `0x31bd0`) y dos llamadas sustituidas (`0x16e46`, `0x17742`) |

**Reubicaciones nuevas** (tabla de A menos tabla de B, por desplazamiento):

| fichero | nuevas | tipos | destino |
|---|---|---|---|
| `libObj.so` | **0** (tabla muda de `0x365d0` a `0x10e8000`, `DT_REL` cambiado) | — | — |
| `CautionConfig.so` | **4 100** | 3 783 `R_ARM_RELATIVE` + 317 `R_ARM_ABS32` a `cmnViewSettingNode*` | todas dentro del bloque |
| `viewUnified2.so` | **551** | 519 + 32 `R_ARM_ABS32` a `cmnViewSettingNodeRoot*` | todas dentro del bloque |
| `libmprctrl.so` | 0 | — | — |

**Símbolos nuevos: ninguno** (`.dynsym`/`.dynstr`/`.gnu.hash`/`.gnu.version` idénticos en los cuatro). El
bloque no introduce ninguna importación: solo usa lo que el módulo ya tenía (GOT de `cmnViewSettingNode*`
en `CautionConfig`, `.got` de `viewUnified2`).

## 2. Qué código mete la cueva (MEDIDO, `capstone`)

`libObj@0xfcb000` (1 076 B, tres entradas, todas referenciadas desde `.text`):

- `0xfcb000`: guarda `{r0-r3,ip,lr}`, llama a `0xfcb300` (siembra de valores por omisión: comprueba un
  ajuste con `0xdd5f4`/`0xdd874` y, si procede, escribe 341 valores de la tabla `0xfcb434`, una sola vez
  por la bandera `0xfcb988`), restaura y sigue con `cmp r3,#0xa`/`str`.
- `0xfcb024` y `0xfcb06c`: los dos bloques de código que se sacaron de `0x4c0be2`/`0x4c0d6c` (set/get de
  los ajustes `0x49`/`0x4a` con `0x132754`/`0x13259c`).
- `0xfcb400`/`0xfcb418`: control de rango 0…10 y despacho por tabla.

Las cinco llamadas externas de la cueva son internas al módulo (`0xdd5f4`, `0xdd874`, `0x132754`,
`0x13259c`, `0x4a5836`): **ninguna** tiene que ver con `upm`, con el emisor de factores ni con cautions.
`viewUnified2@0x7c0000` solo devuelve un nodo (`cmnViewSettingNodeRootISOSensitivity` + distancia) y
ejecuta las dos instrucciones originales; no llama a nada.

## 3. Por qué NO puede iniciar el `0x13` (VERIFICADO EN BYTES)

| comprobación | resultado |
|---|---|
| `libObj` `.rodata` completo (`0x2c8a1a` B) | **idéntico** A/B y A/C |
| `libObj` `.data` (`0x73588`), `.got`, `.dynsym`, `.dynstr`, `.rel.dyn`, `.rel.plt` | **idénticos** |
| emisor `0x802f7c..0x802fe0` (pool `0x802fe0`=`0x920021`, `0x802fe8`=`0x920141`) | **idéntico** (`sha256 fc5c2d96…`) |
| petición `0x41ac00..0x41b420` (pool `0x41b3a0`) y `0x7e7a80..0x7e7bc0` (pool `0x7e7b28`) | **idénticos** |
| tabla `OFF_BY_*` `0xfd41a0` y `0xfd4350` (36×12 B) | **idénticas** (`529a343b…`, `f5f2a406…`) |
| llamantes del emisor (barrido exhaustivo de `bl` en todo `.text`) | **uno solo, `0x80362c`, en A y en B** |
| `.text` de `libObj` | 434 B distintos en 11 ventanas (`0x4a784c…0x9b3743`), todas de menú: filtro de valores (tabla de 12 ids `0x1ad…0x3a1`), rango `9→0xa` y los dos bloques movidos |
| `.data.rel.ro` de `libObj` | 6 registros (`0xfdf19e..0xfdf560`): cuenta `8→0xc/0xd` y puntero a las listas nuevas (`0x1188a50`) |

`libObj` **no gana reubicaciones** (0 de 81 993) luego el bloque no crea ninguna referencia a código del
módulo: las 76 palabras y las 6 listas solo contienen ids. **INFERENCIA** sólida: el bloque no puede
ejecutar ni leer el camino del 19; y no puede alterarlo indirectamente porque `.data`/`.rodata`/`.got` —de
donde salen todas las constantes de ese camino— son idénticas.

## 4. Qué cambió además de añadir

| fichero | zona | cambio | lectura |
|---|---|---|---|
| `libObj` | `.text` 434 B | 11 ventanas | menú Film/PP (filtro de valores, rango, bloques movidos) |
| `libObj` | `.data.rel.ro` 30 B | 6 registros: `8→0xc` (2), `8→0xd` (4) y puntero `0x00e3a510…→0x01188a50` | listas de opciones nuevas |
| `libObj` | `.dynamic` 4 B | `DT_REL` `0x365d0→0x10e8000` | tabla de reubicaciones mudada |
| `CautionConfig` | `.data` 13 B | 8 bytes `0x1a→0x24` (26→36 opciones) y `cmnViewSettingNodesNumOfRearWheelDefault` (`0x1a64f4`) `5→7` | rueda con Film+PP |
| `CautionConfig` | `.got` 39 B | 12 slots `0 → VA del bloque` (`R_ARM_ABS32` a `cmnViewSettingNodesCustomFunction*`/`RearWheelDefault`) | indirección por GOT, no tabla nueva |
| `CautionConfig` | `.text` 6 B | `0x108be0`/`0x108be4`: `{0x7e38,0x9e20}→{0x93f8,0x84ac}` (copia el par gemelo de `0x108c08`) | tabla de despacho relativa dentro de `.text`; **no** hay cautions ahí |
| `CautionConfig` | `.dynamic` 9 B | `DT_REL` `0xcd9b8→0x268000`, `DT_RELSZ` `0x331e8→0x3b208` | tabla mudada y ampliada |
| `viewUnified2` | `.text` 49 B / 30 sitios | los dos `bl` a la cueva (`0x13f626`, `0x3621be`), `add rX,pc` +2, literales de pool, `0x11→0x26` | Film/PP |
| `viewUnified2` | `.data` 127 B, `.data.rel.ro` 2 B | 6 listas de opciones (`17→38`) y una cuenta | Film/PP |
| `libmprctrl` | cola del 1er `PT_LOAD` | 158 B de código + 2 llamadas | contadores de MPR; ajeno al térmico |

## 5. Cautions: mapa, unidades y relación con el 19

### 5.1 Estructura (VERIFICADO EN BYTES, símbolos exportados de `.dynsym`)

| símbolo | VA | tamaño | entradas |
|---|---|---|---|
| `m_cautionTbl_5WayME` | `0x181ccc` | `0xd510` = 54 544 | **3 409** registros de 16 B (`m_cautionIdMax_5WayME` = 3 409) |
| `m_cautionGrpTbl_5WayME` | `0x180970` | `0x135c` = 4 956 | **1 239** punteros (`m_cautionGrpIdMax_5WayME` = 1 239) |
| `m_modeTbl_5WayME` | `0x18f1dc` | `0x64` = 100 | **25** punteros (`m_modeIdMax_5WayME` = 25) |

Cada registro de 16 B es `{u32 id/estado, u32 reservado, u32 ptr1, u32 ptr2}` con los dos punteros a
`0x13xxxx`/`0x102xxx` del propio módulo (callback y descriptor); p. ej. fila 7
`{0x00100014, 0, 0x0013d4d8, 0x102a79}`. Las filas «vacías» son `{0, 0x00010000, 0, 0}`.

### 5.2 Unidades: no deducibles por bytes en este tema

En los 54 544 B hay 55 valores `u16` en la banda 300…900 (410, 420, 440, 450, 500, 510, 580, 590, 620, 670…)
y 36 en la banda 30…110 (32, 33, 40, 50, 60, 70, 80, 85…): **hay mezcla de escalas** y sin la REA del
consumidor (`SCALARDAEMON::SystemCautionIf::setTriggerEttb`, `libScalarDaemon.so`) no se puede asignar
campo↔unidad. **Queda abierto** con criterio de cierre en §8. Lo que sí está medido: **ningún** registro
coincide con los códigos crudos conocidos de la cámara (611/637) como umbral identificable.

### 5.3 Cautions y factor 19

- `_ZN13CautionConfig14getFactorTableEv` (`0x102894`), `…getFactorIdMaxEv` (`0x10289c`) y
  `…getExtFactorIdMaxEv` (`0x1028a4`) son `movs r0,#0; add r7,sp,#0; pop {r7,pc}` → **devuelven 0**: en
  este producto `CautionConfig` **no** tiene tabla caution→factor de apagado. ⇒ **ninguna caution mapea a
  `OFF_BY_BOX_THERMAL` (19) desde las tablas de `CautionConfig`**.
- `.data.rel.ro` de `CautionConfig` (donde viven las tres tablas) y `.rodata` son **idénticos** A/B y A/C:
  el bloque no introduce ni cambia **ninguna** entrada ni umbral de caution.
- El motor de cautions (`libScalarDaemon.so`) es idéntico en A y B (tema 12), y `libObj` solo cambia en las
  11 ventanas de menú (§4).

### 5.4 Veredicto sobre la hipótesis del orquestador

La hipótesis «una caution de userland compara el código crudo (611/637) con un umbral en °C y `libObj` la
convierte en 19» **no se sostiene como causa del fallo del CFW**: si esa comparación existiera, sería la
misma en la 4.11 (tablas y motor idénticos, y `libObj` sin tocar el camino). Además `CautionConfig` no
publica ningún mapa caution→factor (§5.3), y la conversión a factor en `libObj` es el emisor genérico
`0x802f84`, cuyo **único** llamante (`0x80362c`) recibe el factor como argumento explícito (§3).
**INFERENCIA**: el 19 que ve `upm` entra por su API pública con un factor ya calculado fuera, y ni el bloque
ni las cautions del CFW son el origen (coherente con el tema 30: con el estado sellado el calculador de
`upm` da nivel 2 y no dispara).

## 6. `av-cam.bin` (¿parche ISO?)

- A vs B: 34 401 B en 28 tramos; **A vs Sony 3.21: 34 634 B en 34 tramos**; **B vs 3.21: 233 B en 7
  tramos**. Es decir, la `av-cam` del 4.20 sellado es **Sony + nuestros parches**, y la de la 4.11 es Sony.
- El tramo dominante es **una tabla rellena en A y a cero en 3.21 y en 4.11**: `0x0a6e300..0x0a76981`
  (34 433 B, pares `u16` monótonos = LUT de curvas/gamma) más punteros absolutos en
  `0x0ac04a8..0x0ac04e3` (VA `0x43fb43a0…`). **INFERENCIA**: datos de nuestro `pp_curves_patch`/gamma.
- El **parche ISO de `av-cam` no está aplicado**: los sitios documentados en `scripts/gui/iso_avcam_patch.py`
  siguen con los bytes originales en A — SV/topes `0x43B074F2` (desplazamiento `0x5C64F2`: `2c28bf2c`, sin
  el `bl` a cueva) y el literal de la tabla de EXIF `0x437B4124` (`0x273124`, sin repuntar).
- Los 27 tramos restantes (4 B cada uno: `0x261502`, `0x2634d2`, `0x2c1b64`, `0x312226`, `0x5c88cc`,
  `0x68768c`, …) son ediciones de código/constantes que tampoco están en la 3.21 → **nuestras**; ninguna
  cae en la zona térmica identificada (`0xF2Axxxxx`, tema 26) ni en la de reloj. Su atribución fina es del
  tema de `av-cam`, no de este.

## 7. Veredicto

**El bloque inyectado de `libObj`/`CautionConfig` es ajeno al camino del factor 19 y no puede iniciar el
`0x13`.** Evidencia: (i) `libObj` no gana reubicaciones ni símbolos y sus 76+144 palabras son ids;
(ii) el emisor `0x802f84`, sus llamantes, la petición `0x41acd4`/`0x41b330` y la tabla `OFF_BY_*` son
idénticos byte a byte, y `.rodata`/`.data`/`.got` de `libObj` también; (iii) las tablas de cautions y su
motor son idénticos y `CautionConfig` no tiene mapa caution→factor. **No propongo parche de sellado**
(`137-*`): no hay nada que corregir en el paquete por este tema.

## 8. Abierto y riesgos (con criterio de cierre)

1. **Unidad y semántica de `m_cautionTbl_5WayME`** (3 409 registros): falta la REA del consumidor
   (`libScalarDaemon.so`, `SystemCautionIf::setTriggerEttb`/`getHitCautionEt`). Cierre: disecar 3-4
   registros con xrefs a `ptr1`/`ptr2` y reproducir una caution con `trace_native_values`. No cambia el
   veredicto (tablas idénticas en 4.11 y 4.20).
2. **Orden de sellado y reubicaciones del bloque** (HIPÓTESIS, para el dueño del sellado): las 3 783
   palabras `R_ARM_RELATIVE` del bloque son exactamente las «3 783 palabras = fichero + base» del tema 12;
   si el sellado escribiera esas páginas **antes** de que `liro`/`ld.so` reubique el módulo, se reubicarían
   dos veces. Cierre: en una WBI sellada por el emulador, `audita_wbi` debe ver esas direcciones como
   `fichero + 0x1611a000` **una sola vez** (el volcado de la cámara ya lo cumple).
3. **Espacio**: las pasadas repetidas dejan copias muertas (`viewUnified2`: 3 × 0,7 MB de tabla de
   reubicaciones + 2 × 122 928 B). ~2,5 MB de `nflasha15`; no funcional.
4. **`av-cam`**: 27 tramos de código propios sin atribuir (tema de `av-cam`).

## 9. Reproducción

```bash
# inventario y contenido del bloque (fuera del repo: $HOME/.cache/a6000-emu/ag37/t37)
.venv/bin/python segs.py A-usr_lib_libObj.so B-usr_lib_libObj.so        # PT_LOAD sin sección
.venv/bin/python bloques2.py A-usr_lib_CautionConfig.so                # tabla de rel + marca + palabras
.venv/bin/python scan.py A-usr_lib_libObj.so 0x802f84 0x41b3a0 0x7e7b28 # llamantes del emisor
.venv/bin/python relnuevas.py                                          # reubicaciones nuevas
.venv/bin/python anota.py A-usr_lib_CautionConfig.so B-usr_lib_CautionConfig.so  # cambios con símbolos
# y la prueba automática del tema:
.venv/bin/python -m pytest tests/test_emu_wbi_37_bloque.py -q          # 7 passed (~45 s)
```

Los `.so` se sacan de los paquetes con `audita_wbi.miembros` + `Ficheros` (mismo camino que usa la prueba).
