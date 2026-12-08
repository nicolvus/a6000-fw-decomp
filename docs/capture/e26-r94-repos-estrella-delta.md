# E26-R94 — Repos con estrella de `nicolvus`: qué se puede extraer para la A6000 (07-12-2026)

**Estado:** CERRADO (lectura documental y de código; sin ejecutar nada de terceros, sin cámara).
**Fuente:** `gh api user/starred` (24 repos, 19 de terceros). 15 tocan la A6000 o su cadena de
herramientas. Continúa [R90](e26-r90-repos-externos.md), [R91](e26-r91-comparativa-informes-externos.md)
y [R93](e26-r93-omicron-emulator-andrew.md): aquí solo va **lo nuevo desde el 28/29-11** y los repos
que R90 no cubrió. Clones en `references/external/` (ignorados por Git; `scripts/agent/pull_external_repos.sh`).

## 1. Inventario

| Repo | Commit leído | Licencia | Antes | Cambio desde la auditoría | Valor para nosotros |
|---|---|---|---|---|---|
| ivica00/bionz-x-research | `273fbc86` (07-12) | MIT | R90/R91 (`0e71269`) | +3323 commits; `mods/a6000/` (look, mods_menu, photon_bin_6mp), método Silent Shooting A6400 | **Alto** (método menú/exclusiones, mods RAM-only probados en A6000 real) |
| Kagander/a6k-emulator | `7082b40` (01-12) | GPL-2.0 | R90 (`28455f9`) | +7: menú «Mods» en Setup, Look, PhotonBin 6MP, instaladores probados en cámara | **Alto** (mismo trabajo que `bionz/mods/a6000`; autor Kagander) |
| RafalB82/sony-a6000-re | `f6df727` (04-12) | MIT | R90 (`c5b3687`) | +16: puerta AF en `av-cam`, protocolo de lente (A5000 1.10), DFE lado SoC, docs 17/18 | **Medio** (AF/lente nuevo; 17/18 resumen nuestro trabajo) |
| masterflai/pmca-re-reloaded | `cd0830e` (07-12) | MIT | — | nuevo | **Alto en herramientas**: `Backup.bin`, nombres `BKID_`, método menú→propiedad, WBI, KikiLog, sonda senser |
| hyxieshi/a6100-pp | `fe13f08` (20-11) | MIT | — | nuevo | **Medio, solo método**: redirigir raíz de nodo de menú + `poke` por `/proc/PID/mem`; lección de un ladrillo |
| CliffVale/sony-a6000-firmware-research | `d400f91` (16-09) | MIT | — | nuevo | **Bajo**: volcado `nflasha` por updatershell, ya lo tenemos |
| andrewjfiore/omicron-emulator | `b4ce3e5` | privado/lectura | R93 | sin cambios | ya cubierto |
| nathan-real/sony-a6000-open-gate | `c50b4f2` | — | `work/opengate/` | sin cambios | ya cubierto |
| voxivoid/a6000-qemu, Oein/a5000-cfw, NCWU2017/film-studio, bonyback1/ricoh-mod | = R90 | — | R90 | sin cambios | ya cubierto |
| DavidPisces/Relay | — | GPL-3.0 | — | — | **Nulo** para firmware: app móvil DLNA/PTP-IP para copiar fotos |
| ciaizmai1024-sudo/sony-look-bridge | — | — | — | — | **Nulo** para firmware: perfiles de escritorio (Capture One/ACR); 398 MB, no clonado |
| inindev/debugprobe-zero | — | — | R46 | — | **Hardware**: firmware de la sonda RP2040-Zero; ya citado en R46/R49/R51 |

## 2. Lo nuevo que sí merece extraerse

### 2.1 Menú «Mods» RAM-only en una A6000 3.21 real (Kagander → bionz `mods/a6000/mods_menu`)

Hashes de entrada **idénticos a los nuestros** (`viewUnified2.so` `7fbfa853…`, `av-cam.bin` `b60c845c…`,
`libObj.so` `8e8a937a…`, `libmpr.so` `9a74a3bb…`), así que las direcciones aplican sin traducir:

- El MENÚ vivo llama a `CmnViewProcessDataMgr` por vtable (punto de dirección `viewUnified2+0x452e80`):
  getValue `+0x1b475b`, isGrayedOut `+0x1b4697`, isValueGrayedOut `+0x1b467f`,
  isCurrentValueInvalid `+0x1b463f`, setValue `+0x1b460f`.
- Árbol 29 (`Backup 0x1070316 == 29`), página 6 de Setup en el nodo `viewUnified2+0x4c63b0`.
  `CmnViewSettingNode` = 0x28 B (vptr, kids, count, props, parent); props `{id,type,value}` ordenadas.
- El instalador **añade** tres filas (no sustituye) y su `revert` restaura cada byte. Probado [P]:
  las tres filas aparecen en Setup p. 6 y conmutan.

Encaja con la regla vigente del CFW (menú nuevo: agregar entrada, nunca sustituir). Es la vía para un
**selector de modo de obturador RAM-only en el arnés**, sin construir CFW. Lo propio a contrastar:
nuestros informes sobre `CmnViewSettingNode`/`isInhOn` (43/117 menciones), no el código GPL.

### 2.2 Exclusiones de Silent Shooting: método A6400 aplicable a nuestro selector (bionz `docs/plans/silent-shutter-mod-ideas.md`)

En la A6400 la exclusión tiene dos capas: `libObj.so` `ExcMgr` (`CheckExclusion(src_param, src_val,
dst_param, dst_val, out)`, 0 = permitido) y la capa de gris de la UI (`libSysDef.so DefInh::sm_refTbl`,
leída por `WrapperSettingUtil::isInhOn` → `MWF::InhInfo::SubMakeInhFactorMsg`). `ObjMsgParamID =
0x9500 + índice PARAMID`. Saltar solo `ExcMgr` deja los ajustes funcionando pero el menú en gris.

**Matiz frente a su `MODS_SURVEY.md`:** dicen «silent_shutter_unlock imposible: la a6000 no tiene Silent
Shooting». Es cierto para el firmware de serie, pero nuestra `libObj.so` 3.21 ya trae
`PARAMID_SILENT_SHUTTER_MODE{,_ACT,_SET}` y `PARAMID_FRONT_ESHUTTER_MODE{,_ACT,_SET}` y el CFW 3.77 ya
dispara en Silent. Lo extraíble es el **mapa de dos capas** para que el modo Silent propio no quede
bloqueado por exclusiones (PP, efectos, DRO, flash) ni gris en el menú.

### 2.3 `pmca-re-reloaded`: herramientas MIT para la propiedad de ajustes

- `crates/pmca-platform/src/analysis.rs`: método medido para hallar la propiedad de `Backup.bin` de un
  ajuste: leer la imagen completa por cada valor del menú y una última vuelta al valor inicial; la que
  sigue al menú y vuelve es candidata, la que no vuelve es estado vivo (contadores). Aplicable a
  EFCS/Silent/selector propio sin tocar la cámara más que en lectura.
- `names.rs`: tablas `BKID_` por plataforma; **CXD4132 y CXD90014 comparten espacio de ids**, así que
  una tabla vale para toda la familia. `direct.rs`: lectura/escritura por propiedad cuando `PDT_READ` falla.
- `pmca-core/src/wbi.rs`: parser WBI1 de solo lectura (LZ77, `resume_vector` no es fecha) —
  comprobación independiente de las WBI que sellamos en el PC.
- `usagelog.rs` (KikiLog: cabecera fija + entradas con tiempo Unix; no nombra eventos) y `camset.rs`
  (`CAMSET*.DAT`: registro N = propiedad `0x02cf000N`, medido en ILCE-7CR, no en A6000).
- `pmca-usb/src/senser.rs`: petición vendor `bmRequestType 0x43`, `(1, 0x37ff, 0xd7aa)` para pedir modo
  servicio. Su sonda la manda al nodo «USB Charger» `054c:0994` de una cámara en bucle.
  **Matiz:** en la A6000 ese nodo es **Darwin (FM3)**, no la aplicación principal (R10), y R10 no halló
  despachador vendor en EP0. Probabilidad baja, pero es una prueba de solo control USB, sin escritura.

### 2.4 `a6100-pp`: método y lección, no direcciones

- Persistente: reescribir `st_value` de la tabla dinámica de `CautionConfig.so` para que una raíz de
  nodo (`cmnViewSettingNodeRootSoftSkin`) apunte a otra (`…RootPictureProfile`).
- Por arranque: bloque añadido a un script que espera `im.elf`, comprueba bases en `/proc/PID/maps` y
  escribe 4 B en `/proc/PID/mem` (sin ptrace ni `.so`).
- **Ladrillo documentado:** misma versión 1.00, otra compilación (datos desplazados `0x10`, fichero 60 B
  más corto); un escritor con offsets fijos dejó un bucle de arranque irrecuperable. La puerta por hash
  del fichero exacto antes de escribir es obligatoria, no la versión. Nuestras puertas por SHA-256 ya
  van en esa línea; refuerza no relajarlas.

### 2.5 RafalB82: puerta AF y lente (fuera del foco del obturador)

- Puerta del AF de contraste en `av-cam` 3.21: `0x435454b2` (`lc_AF_Scan.cpp`, «this lens is not
  permitted»), `0x43adaaac` (`is-lens-type-4`, 12 llamadas), getter `0x436e948c` (`lens_obj[0x4e]&0xf`).
  Parchearlos en QEMU **no** desbloquea Focus Mode: la UI lee otra copia del estado de lente. Negativo.
- Trama de lente (de A5000 1.10, sin re-verificar en 3.21): `F0 | u16 len | type | b4 | bloques | u16
  suma | 55`, suma simple (no CRC16), UART1 750 kbaud, tabla de longitudes `0x43ED86E0` (1.10).
- Lado SoC del DFE (GIC 136, `0xFC01FF00`, P2S `0xFC088000/9000`): ya estaba en R91 §2.3.
- Docs 17/18 resumen nuestro CFW 3.93–4.23 y R85–R87; no aportan dato nuevo.

### 2.6 Revelado (carril GUI/film, no obturador)

- Look en ISP probado [P] en A6000: LogC3 con matriz guardada `[1292,-180,-88,-44,1340,-272,-24,-108,1156]`
  (de serie) y escrita `[801,239,-16,9,1037,-22,-4,106,922]`; congela el escritor de gamma `0x83b67414`
  y el de matriz `0x83b675e0`.
- PhotonBin 6MP: gancho en `libmpr+0x381a18` (`dcf_Lib::WriteRawFile`); ARW de serie 6048×4024 12 bit,
  columnas 6024–6047 relleno, niveles negro/blanco solo en SR2 cifrado (512/15360 en 14 bit); salida
  3008×2008 14 bit. Probado en cámara (3 tomas).

## 3. Qué extraer, por orden

| Prioridad | Extraer | Pendiente | Criterio de cierre |
|---|---|---|---|
| P1 | Inserción de filas en Setup p. 6 (§2.1) como selector RAM-only | `E26-R94-MENU-RAM` | Re-derivar con REA en nuestro `viewUnified2` las 5 entradas de vtable y el nodo `+0x4c63b0`; fila propia visible y reversible en el arnés |
| P1 | Mapa de dos capas de exclusión Silent (§2.2) en la A6000 | `E26-R94-EXC-SILENT` | Localizar en `libObj`/`libSysDef` 3.21 `ExcMgr` y `DefInh` para `PARAMID_SILENT_SHUTTER_MODE`; tabla de qué bloquea y si deja gris |
| P2 | Método menú→propiedad de `Backup.bin` (§2.3) | `E26-R94-BKPROP` | Propiedad(es) de EFCS/Silent identificadas con lecturas por valor + vuelta; solo lectura USB |
| P3 | Parser WBI1 de `pmca-core` contra nuestras WBI selladas | `E26-R94-WBI-XCHECK` | Mismas secciones/direcciones que nuestro sellado, o diferencia explicada |
| P3 | Sonda senser en `054c:0994` (§2.3) | `E26-R94-SENSER` | Solo si hay otro bucle de arranque; resultado positivo o negativo anotado frente a R10 |

## 4. Límites

- Lectura de documentación y código; nada de terceros compilado ni ejecutado en esta ronda.
- Las direcciones de §2.1 y §2.6 son de terceros: coinciden los hashes, pero hay que verificarlas con
  REA/bytes antes de usarlas (política de RE).
- `a6k-emulator` y `a6000-qemu` son GPL-2.0: no copiar código a este repo MIT.
- De bionz solo se leyó lo que toca A6000/obturador (3323 commits, 6920 ficheros).
