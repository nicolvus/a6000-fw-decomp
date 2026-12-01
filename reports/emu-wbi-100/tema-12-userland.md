# Tema 12 — Userland en la WBI: qué estado viaja y puede iniciar un apagado

Fotos comparadas (ninguna cámara real tocada; solo lectura del PC):

- **A = 4.20 sellada en el PC** (la que falla): `build/wbi_propio/cfw-420-sellada-pc-a5/package-4.20`
  (DAT `a2da0f0f…`) → extraído a `$HOME/.cache/a6000-emu/ag12/t12/w420` (`wbi.bin` + ficheros de `/usr`).
- **B = 4.11 genuina de cámara** (la que no falla): `analysis/camera-dumps/20261128-411-wbi1` +
  `build/wbi_propio/candidato-bis-411/package-4.11/firmware_packed.dat` → `…/t12/w411`.
- **C = 3.21 genuina de cámara**: `analysis/camera-extract/usr/lib/*` (referencia de código Sony).
- Cámara 4.19 y 4.20: `analysis/camera-dumps/20261130-419-reflash/lectura/0001-203730/bt.txt` y
  `20261130-420-instalacion/lectura/0001-211628/bt.txt` (ya medidos en el informe de la escalera).

Etiquetas: **MEDIDO** (comando/fichero reproducible) · **VERIFICADO EN BYTES** (hash o byte a byte) ·
**INFERENCIA** · **HIPÓTESIS**.

## 1. Resumen

1. **VERIFICADO EN BYTES**: el userland que viaja en A **no es el de B**. Cambian `libObj.so`
   (18 127 472 B `f5d90277…` vs 17 436 172 B `de94ffcd…`), `CautionConfig.so` (2 767 952 `8bac5bb3…` vs
   1 900 940 `4fbb210a…`), `viewUnified2.so` (8 216 112 `78669e63…` vs 7 226 968 `ffcd0360…`),
   `libmprctrl.so` (mismo tamaño, 4 regiones) y `av-cam.bin` (mismo tamaño, 34 401 B en 28 regiones).
   **Iguales**: `im.elf`, `ModelCautionConfig.so`, `CautionRsrcConfig.so`, `libScalarDaemon.so`,
   `libInfraMediaCommon.so`, `libmpr.so`, `libBizFw.so`, `libInfraFsys.so`, `libNetService.so`.
2. **VERIFICADO EN BYTES**: la diferencia no es solo de código: los tres `.so` de A llevan **segmentos
   `PT_LOAD` añadidos que no tienen sección** (bloque inyectado, marcador ASCII `ANADE-LZ`), 0,8 MB en
   `CautionConfig.so` y 0,6 MB en `libObj.so`, y **esos sí viajan en la WBI**. B no tiene ninguno.
3. **MEDIDO**: el estado global de `libObj.so` (`.data` 108 páginas, `.bss` 58) **no viaja**: en A hay
   10 páginas de `.data` residentes (3 iguales, 7 distintas del fichero) y **0 de `.bss`**; en B lo mismo
   (10: 3/7). Lo que viaja de verdad es `.data.rel.ro`/`.got` y, sobre todo, el bloque añadido.
4. **VERIFICADO EN BYTES**: las tablas de cautions de `CautionConfig.so` son **idénticas** en A y B
   (`m_cautionTbl_5WayME` 0x181ccc/54 544 B `83abce35…`, `m_cautionGrpTbl_5WayME`, `m_modeTbl_5WayME`,
   `m_cautionIdMax_5WayME`, `m_cautionGrpIdMax_5WayME`). El aviso «calentamiento» **no** viene de una
   tabla distinta.
5. **Veredicto**: ninguna página de userland que viaje en la WBI contiene por sí misma el factor de
   apagado; el 0x13 lo emite el camino `upm`/APO tras `IM_RES_CMP -> ACT_ALL` (MEDIDO en `bt.txt` de
   cámara, A y B tienen ya `injerta_bateria` y el fallo persiste). El único estado de userland que A
   lleva y B no es el bloque añadido: 917 palabras escritas en RAM que no se pueden reconstruir desde
   el fichero.

## 2. El bloque añadido (`PT_LOAD` sin sección)

**VERIFICADO EN BYTES** (`pyelftools`, `iter_segments`): segmentos que no cubre ninguna sección.

| fichero | offset fichero → VA | flags | `p_filesz` |
|---|---|---|---|
| `CautionConfig.so` (A) | 0x1d8000 → 0x1d8000 | 6 (RW) | 0x4cf78 |
| | 0x228000 → 0x228000 | 6 | 0x3f370 |
| | 0x268000 → 0x268000 | 6 | 0x3bc50 |
| `libObj.so` (A) | 0x10a8000 → 0x10e8000 | 6 | 0xa0b80 |
| | 0x1149000 → 0xfcb000 | 7 | 0xa70 |
| `viewUnified2.so` (A) | 0x6f0000 → 0x700000 | 6 | 0xb4df0 |
| | 0x7a8000 / 0x7b0000 / 0x7b8000 | 6/5/5 | 0x10 / 0x190 / 0x1de30 |

En B esos segmentos **no existen** (su último `PT_LOAD` acaba en el fin de secciones). Contenido: tablas
de pares `{u32 ptr, u32 id}`, sin ninguna cadena salvo `ANADE-LZ` al final del tercer segmento de
`CautionConfig.so` (MEDIDO). No hay nombres `OFF_BY_*`, ni textos de caution, ni recursos de icono
reconocibles: es dato numérico.

### Qué pasa con él al sellar (MEDIDO, 4.20)

- 204 páginas mapeadas; **26 residentes**, 178 ausentes (se releerán del flash al reanudar).
- En esas 26 páginas hay **4 700 palabras distintas del fichero**:
  - **3 783** cumplen `ram == fichero + 0x1611a000` exactamente (base del módulo, `pr.bias`), con **un
    solo delta** para todas: es un auto-relocado determinista, no estado.
  - **917** son **ceros en el fichero con valor en RAM**, en 6 páginas (`0x263000`–`0x267000`, `0x2a3000`):
    437 punteros a módulos y el resto enteros pequeños. Patrón de registro
    `{ptr, 0xffffffff, n, n, 1}` con `n` = 0x1a, 0x1b, … (24 repeticiones por valor).
- **No hay reubicaciones** en esos offsets (0 de 26 173 `.rel.dyn` + 360 `.rel.plt`): el enlazador no
  los toca; los escribe código del proceso. **INFERENCIA**: tabla inicializada por el constructor.

## 3. Qué estado viaja, fichero por fichero

Páginas residentes en la WBI comparadas con su propio fichero, aplicando reubicaciones con
`audita_wbi.compara_pagina` (MEDIDO; json completo en `…/t12/estado420-411.json`).

| sección | A (4.20) igual/dif | B (4.11) igual/dif |
|---|---|---|
| `libObj.so` `.data` | 3 / 7 (de 108) | 3 / 7 (de 107) |
| `libObj.so` `.bss` | **0 / 0 (58 ausentes)** | no mapeada |
| `libObj.so` `.data.rel.ro` | 13 / 77 | 13 / 77 |
| `libObj.so` `.got` | 6 / 2 | 6 / 2 |
| `libObj.so` `.rodata` | 0 / 16 | 0 / 16 |
| `libObj.so` `.text` | 68 / 0 | 68 / 0 |
| `CautionConfig.so` `.data` | 0 / 1 | 0 / 1 |
| `CautionConfig.so` `.data.rel.ro` | 8 / 12 | 14 / 6 |
| `CautionConfig.so` bloque añadido | 7 / **26** | — (no existe) |
| `viewUnified2.so` `.data` | 17 / 4 | 17 / 4 |
| `viewUnified2.so` `.data.rel.ro` | 5 / 82 | 5 / 82 |
| `im.elf` página rw 0x150c0 | 0 / 1 (51 palabras) | 0 / 1 (51 palabras) |

Los «distintas» de `.data.rel.ro` son siempre el mismo motivo declarado por la herramienta:
`_ZTVN10__cxxabiv117__class_type_infoE`, `_ZTVN10__cxxabiv120__si_class_type_infoE`, `__cxa_pure_virtual`,
`_Znwj` resueltos a `/lib/libstdc++.so.6.0.14` (interposición de RTTI entre `libObj` y `CautionConfig`);
la cuenta cambia (12 vs 6) porque A resuelve más símbolos desde `libstdc++`, **no** porque haya estado
distinto. **INFERENCIA**.

`im.elf`: su única página escribible (VA 0x150c0–0x151c4) difiere en 51 palabras en **las dos** fotos y
todas son punteros `0x04xxxxxx` a otros módulos → **VERIFICADO**: es contenido de heap/objetos, no un
estado propio de `im.elf`.

## 4. Cautions: tabla de factores `OFF_BY_*` (corrección del informe previo)

**VERIFICADO EN BYTES** en `libObj.so`, `.data.rel.ro` offset 0xfcc1a8 (VA 0xfd41a8), 36 filas de
12 B `{char* nombre, u32 col2, u32 col3}`, y copia gemela en 0xfcc358. Idéntica en A, B y C (3.21
`analysis/camera-extract/usr/lib/libObj.so`, `8e8a937a…`). `col3` es un ordinal 1…35 (no un id de upm).

| fila | nombre | `col2` |
|---|---|---|
| 0 | `OFF_BY_UNKNOWN` | 0x06 |
| 1 | `OFF_BY_NOTHING` | 0x0f |
| 5 | **`OFF_BY_IM_THERMAL`** | **0x13 (19)** |
| 6 | **`OFF_BY_BOX_THERMAL`** | **0x14 (20)** |
| 14 | `OFF_BY_KEY` | 0x0b |
| 19 | **`OFF_BY_CEC_STB`** | **0x1d (29)** |
| 32 | `OFF_BY_PCAPP_VIA_USB` | 0x27 |
| 33 | `OFF_BY_BIS` | 0x28 |
| 34 | `OFF_BY_UM` | 0x29 |

**Corrige** el informe previo («0x13 = OFF_BY_BOX_THERMAL, INFERENCIA por orden»): 19 = `IM_THERMAL`
(térmico del imager) y 20 = `BOX_THERMAL`. El 0x1d de la cámara es `OFF_BY_CEC_STB`.
**Avios**: esta `col2` **no** casa con el factor que se ve en `upm` (la palanca aparece como 7 y aquí
`OFF_BY_KEY`=0x0b), así que no se puede identificar sin más con el `add_off_factor` de los `bt.txt`;
queda como **HIPÓTESIS** para el tema 4/5.

## 5. ¿Puede el estado de userland iniciar el apagado?

- **MEDIDO** (cámara 4.19 y 4.20, `bt.txt`): `IM_RES_CMP -> ACT_ALL` → `LC start` →
  `add_off_factor: 0x13` → `UNSET_TIMEOUT` → `go inact_app(active) by check: 0x1` →
  `add_off_factor: 0x1d` → `setting SUS_ERROR`. Los dos factores llegan después de que el imager
  responda, no de una cautión de userland.
- **VERIFICADO EN BYTES**: las tablas de cautions y la de factores son iguales en A, B y C → ninguna de
  ellas puede originar un aviso distinto en A.
- **MEDIDO**: `libObj.so` (dueño del `CautionEngine`) **no tiene `.bss` residente** en ninguna de las dos
  fotos y solo 10 páginas de `.data`; el objeto `CautionConfig` vive en el heap (fuera de fichero), que la
  WBI guarda como páginas anónimas y este tema no puede atribuir a un símbolo.
- **VERIFICADO EN BYTES**: el bloque añadido es el **único** estado de userland que A lleva y B no
  (4 700 palabras, 917 de ellas irreproducibles desde el fichero). No contiene ningún nombre ni valor
  `OFF_BY_*`, así que **no** hay evidencia de que dispare el apagado: **HIPÓTESIS** abierta.
- **Conclusión operativa**: el apagado por 0x13 no se explica por el userland de la WBI; la diferencia
  real entre A y B en userland es estructural (bloque inyectado que A sella y B no tiene) y debe
  declararse en el sellado en vez de darse por buena.

## 6. Cambio propuesto (no aplicado por este tema)

**(a) Auditoría** — incluido como parche en `scripts/emu/maquina/112-bloque-anadido-autorrelativo.patch`
(modifica `scripts/wbi/audita_wbi.py`, propiedad del tema 20; `git apply --check` limpio sobre el árbol de
trabajo actual, que ya trae los cambios de ese tema): explica como «autorrelativa» la palabra que
cumple `ram == fichero + bias`. Efecto **MEDIDO** con el módulo parcheado contra las dos fotos:

| fichero | A antes → después | B antes → después |
|---|---|---|
| `CautionConfig.so` | 41 → **21** páginas distintas (3 790 palabras) | 8 → 8 |
| `viewUnified2.so` | 99 → 94 (526) | 95 → 93 (250) |
| `libObj.so` | 102 → 102 (7) | 102 → 102 (7) |

Caveat: aplicado en global también «explica» 250 palabras de la 4.11 genuina, así que la versión buena
debe restringirse a páginas fuera de toda sección; queda como pendiente T12-2.

**(b) Sellado** — diff propuesto para `build_package_wbi_propio.py` (tema 2/20, **no** editado):

```diff
+def bloques_anadidos(datos: bytes) -> list[tuple[int, int]]:
+    """PT_LOAD sin sección: bloque inyectado en el .so (reports/emu-wbi-100/tema-12)."""
+    with io.BytesIO(datos) as f:
+        e = ELFFile(f)
+        cubierto = [(s["sh_offset"], s["sh_offset"] + s["sh_size"]) for s in e.iter_sections() if s["sh_type"] != "SHT_NOBITS"]
+        return [(p["p_offset"], p["p_filesz"]) for p in e.iter_segments()
+                if p["p_type"] == "PT_LOAD" and p["p_filesz"]
+                and not any(a <= p["p_offset"] and p["p_offset"] + p["p_filesz"] <= b for a, b in cubierto)]
 …
+    for ruta, datos in userland.items():
+        if extra := bloques_anadidos(datos):
+            avisos.append(f"{ruta}: {len(extra)} PT_LOAD sin sección {extra} — estado de usuario que la WBI sella tal cual")
```

Regla propuesta: el sellado **no falla** por ello, pero lo **declara** y no lo valida como fichero
(evita el falso «0 fallos» actual), y en el emulador se marca el bloque como «se rellena en el arranque
del proceso» para que, si el reanudado no lo rehace, se vea en el log en lugar de aparecer como ceros.

## 7. Reproducción

```bash
export A6000_COMPLETO=$HOME/.cache/a6000-emu/ag12
cd <repo> && .venv/bin/python -m pytest tests/test_emu_wbi_12_userland.py -q
.venv/bin/python scripts/wbi/audita_wbi.py <volcado>/wbi.bin --base-411 \
    --json $HOME/.cache/a6000-emu/ag12/t12/aud420-vs-411.json
# extracción de /usr y WBI de un DAT: $HOME/.cache/a6000-emu/ag12/t12/saca.py
# comparación de páginas residentes:  …/t12/estado420-411.json (generado con audita_wbi.compara_pagina)
```

## 8. Pendientes propuestos (IDs nuevos; no se toca `docs/PENDIENTES.md`)

- **T12-1** — ¿Quién escribe las 917 palabras del bloque añadido: constructor `im.elf`, `libObj` o
  `CautionConfig`? Traza en QEMU con `--perfil-dir ag12` y `gdb` sobre `0x263000` (VA de A).
- **T12-2** — Restringir el parche 112 a páginas sin sección (hoy «explica» 250 palabras de la 4.11
  genuina).
- **T12-3** — Cerrar el mapa `col2` de `libObj` ↔ `add_off_factor` de `upm` (hoy `OFF_BY_KEY`=0x0b vs 7
  medido): tema 4/5.
