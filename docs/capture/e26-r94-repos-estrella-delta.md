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

## 5. Resultado E26-R94-MENU-RAM (07-12-2026): fila EFCS añadida en RAM, visible, funcional y reversible en el arnés

**Estado:** CERRADO en arnés (G22 live, `viewUnified2.so` 3.21 `7fbfa853…`). Sin cámara, sin CFW, sin tocar ficheros.

Verificado por bytes en nuestro binario (llvm-objdump + pyelftools; REA no hacía falta para leer una vtable):

- Constructor `CmnViewProcessDataMgr::CmnViewProcessDataMgr` `0x1b4538`: GOT `0x4a0b18` (`R_ARM_RELATIVE`) = `0x452e78`, +8 →
  punto de dirección `0x452e80`. Ranuras +0xC `0x1b475b`, +0x20 `0x1b4697`, +0x24 `0x1b467f`, +0x30 `0x1b463f`,
  +0x38 `0x1b460f`: coinciden con Kagander y con nuestro G30 (`pid_space.py`: isGrayedOut `0x1b4696`, getValue `0x1b475a`).
- `_ZTV18CmnViewSettingNode` = `CautionConfig+0x18f2d0` (vptr +8 = `0x18f2d8`). Los nodos y los objetos de props se
  construyen en `.bss` al arrancar; las listas `{id,type,val}` son estáticas. EFCS: lista `CautionConfig+0x168f54`
  (`0`=`0x0204f04e` «e-Front Curtain Shut.», `6`=guía, `0xB`=2, `0xC`=0, `0xE`=**0x46**).

Leído en vivo (`/proc/332/mem`, telnet del arnés):

| Objeto | Dirección | Contenido |
|---|---|---|
| Página Setup p. 6 | `viewUnified2+0x4c63b0` | vptr `cc+0x18f2d8`, 4 entradas (ProcId 0x99, 0x9a, 0xc9, 0x9b), 3 visibles |
| Fila EFCS de serie | `cc+0x1ca490` | props `cc+0x1bff7c` → lista `cc+0x168f54`; hijos On `cc+0x1ad560` / Off `cc+0x1ae320` |
| Hueco libre | `libObj+0x10e2c80` | `.bss` acaba en `+0x10e2bd0`; mapeo anónimo a cero hasta `+0x10e3000` |

Escritura (`scripts/gui/menu_ram/fila_ram.py`): 0xA4 B en el hueco (cabecera para revertir, fila + 2 opciones con los
props vivos de EFCS, array de hijos de la página = 4 entradas + la fila) y después `kids`+`count` de la página en una
sola escritura. Comprobado:

- Setup p. 6 muestra «e-Prim. cortin. obtur. — Desactivar» como cuarta fila
  ([antes](../../reports/evidence/e26-r94-menu-ram/p6_antes.png), [después](../../reports/evidence/e26-r94-menu-ram/p6_despues.png)).
- La fila abre el desplegable de serie y «Activar» se aplica
  ([popup](../../reports/evidence/e26-r94-menu-ram/popup.png), [activado](../../reports/evidence/e26-r94-menu-ram/activado.png)):
  el arnés registra la escritura de respaldo `0x107086e = 01` y, al volver a «Desactivar», `02` — la ruta de serie de EFCS.
- `revert` devuelve `kids`/`count` originales y deja la cola a cero; Setup p. 6 vuelve a 3 filas
  ([revertido](../../reports/evidence/e26-r94-menu-ram/p6_revert.png)). Instalar y revertir se repitió dos veces.

Herramientas: el busybox de la cámara no tiene `od`/`hexdump`, así que `memhex.c` (ARM estático, 2 KB, sin libc) lee y
escribe `/proc/PID/mem` en hexadecimal; `push.py` lo sube por telnet con `echo -ne` y compara md5.

**Límites.** Solo arnés: el invitado no ejecuta av-cam, así que no se comprueba el efecto de EFCS en el disparo, solo la
ruta de menú → respaldo. En la cámara haría falta telnet (OpenMemories Tweak) y repetir las comprobaciones de bytes de
`install`; no se ha hecho. La fila es un duplicado de EFCS; una fila con ProcId propio (Silent) necesitaría el gancho de
vtable de Kagander o el espacio de pids de G28. Al reiniciar desaparece (nada persiste).

## 6. Resultado E26-R94-EXC-SILENT (07-12-2026): qué bloquea Silent en la A6000 3.21

**Estado:** CERRADO para `ExcMgr`; capa de gris PARCIAL (factor y características localizados, nombres sin verificar).
Estático y por emulación (Unicorn) sobre `libObj.so` y `libSysDef.so` 3.21; sin cámara ni arnés.
Script: `scripts/gui/exc_silent.py`; resultado: [`excmgr_silent.json`](../../reports/evidence/e26-r94-exc-silent/excmgr_silent.json).

**Ids.** Tabla PARAMID `libObj+0xfe4144` (1350 entradas): id de mensaje = `0x9500 + índice`, igual que en la A6400
(Silent `0x9983`, EFCS `0x9776`, NR larga `0x95a4`, exposición `0x95c8`…). Tabla VALUEID `+0xfe565c` (1288): el
valor es el índice (Silent OFF `0x450`, ON `0x451`; NR larga OFF `0xd6`, NORM `0xd7`).

**Capa 1: `ExcMgr` (exclusiones entre ajustes).** Dos evaluadoras con la firma `(self, src, src_val, dst, dst_val,
out)`: `libObj+0xa783cc` (≈320 KB, puntero a miembro `+0x34` del objeto de reglas que inicializa `0xa10300`) y
`libObj+0x9c0d40`. Barrido completo en las dos (Silent OFF/ON contra los 1350 destinos; los 1350 × 1288 orígenes contra
Silent), con control positivo (EZOOM OFF fuerza Zoom Drive OFF):

| Sentido | Reglas | Detalle |
|---|---|---|
| Silent → otro ajuste | **1** | Silent ON fuerza `PARAMID_LONG_EXP_NR_MODE` = OFF (`0xd6`; con NR en NORM devuelve `0x38`, excluido) |
| otro ajuste → Silent | **0** | Ningún modo, efecto ni formato fuerza Silent |

La tabla de dependencias de `0xa11b34` (puntero a miembro `+0x2c`) lo confirma: Silent solo tiene un ajuste
relacionado, `0x95a4`. **Matiz frente a la A6400:** allí Silent excluye PP, efectos, HDR/DRO, Multi Frame NR y los
modos automáticos; en la A6000 3.21 nada de eso está en `ExcMgr`.

**Capa 2: gris de la UI (`DefInh`).**
- `libObj+0xaf0f24` (miembro `+0x1c`) traduce VALUEID → FactorId con la tabla `0xe32c30`: **Silent ON = `0xa83`**,
  OFF = `0xa82` (el mismo número que da bionz para la A6400).
- `DefInh::sm_refTbl` (`libSysDef+0x1bb6c`) es una matriz de bits FeatureId × FactorId: `GetFeatureIdMax` = `0x50f` filas
  de 420 B (FactorIdMax `0xd02`), que ocupan exactamente toda la `.data`.
- El factor `0xa83` está activo en **3 características: `0x16`, `0x146`, `0x148`**; el `0xa82`, solo en `0x16`.
- `CmnRecUtil::isInhOn(producto, FeatureId, FactorId)` lee esa máscara por `getModelInfo`. Sus 23 llamadores, en
  `viewUnified2`/`viewUnified4`/`recUtil`/`cmn_view_processDataMgr`, consultan todos `(0x16, factor 3)`.

**Consecuencia para nuestro CFW.** La fila Silent del CFW (pid `0x12`) llega a `libObj` como el mensaje de serie `0x768e`
(miembro `+0x4`: `0x9983 → 0x768e`), así que con Silent ON la cámara pone la NR de larga exposición en OFF y no bloquea
nada más. El gris de EFCS con Silent ON no sale de la tabla de serie; por eso hace falta el gancho de `isGrayedOut` de G30.
Si el FeatureId de EFCS fuera su aviso `0x83f6` − `0x8000` (hipótesis), la característica `0x3f6` no lleva el factor `0xa83`.

**Límites.**
- No se ha medido en el arnés ni en la cámara que la NR larga cambie al activar Silent.
- Nombres de `0x16`/`0x146`/`0x148` y FeatureId de la fila EFCS: NO_VERIFICADO. Las 49 llamadas a `GetInhInfo` de
  `libObj` con constante no usan esos ids, y el aviso `0x8148` solo sale una vez en `CautionConfig`, sin contexto claro.
- Que `libObj` active `0xa83` al poner Silent ON se infiere de la ruta genérica `0x968dbc` → `0xa10572` →
  `ChangeInhFactorStatus`; no se ha trazado en vivo.

## 7. Resultado E26-R94-INH-FEAT (07-12-2026): las características que inhibe Silent son la NR larga, y medido en el arnés

**Estado:** CERRADO. Nombres sacados del código (no por correlación) y comportamiento medido en el arnés G22.

**Cómo se nombra una característica.** El descriptor `D[pid]` de `viewUnified2` (copia de
`CmnViewProcessDataElementNormal`) lleva `+0x14` = número de comprobaciones, `+0x8` = FeatureIds, `+0xc` = FactorIds
(`getDataInhIdNum`/`getDataInhFeatureId`/`getDataInhFactorId`, `cmn_view_processDataMgr+0x756e8…0x757cc`).
De los 233 pids, 64 tienen comprobaciones. La hipótesis «aviso − `0x8000`» del §6 queda **descartada**.

| FeatureId | Qué es | Evidencia |
|---|---|---|
| `0x146` | Fila **RR exp. larga** (Long Exposure NR) | `D[0x1b]` («Long Exposure NR») comprueba `(0x146, 0xd02 = cualquier factor)` |
| `0x148` | Opción **Activar** de RR exp. larga | `CustomLongExposureNR::isValueGrayedOut(0)` → `WrapperSettingUtil::isInhOn(…, 0x148)` (`+0x6949c`) |
| `0x16` | Característica genérica de grabación | La consultan `recUtil`, las vistas y `cmn_view_processDataMgr` con `(0x16, factor 3)`, y el pid interno `0xf` (sin fila de menú) |

EFCS (pid `0x46`) es un elemento `Normal` con **0** comprobaciones: la tabla de fábrica no puede ponerlo en gris; el
gancho de `isGrayedOut` de G30 es la única vía.

**Medido en el arnés** (perfil `silentnr`, firmware de fábrica; Silent enviado como el mensaje de serie con el comando
`Z 768e 9983=451` del shim, que sale con la siguiente orden de la UI):

| Paso | «RR Exp.Larga» | NVRAM `0x1070b2c` |
|---|---|---|
| Antes | Activar, normal ([1](../../reports/evidence/e26-r94-exc-silent/1_nr_activar.png)) | `01` |
| Silent ON (`0x451`) | **Desactivar y en gris** ([2](../../reports/evidence/e26-r94-exc-silent/2_silent_on_nr_gris_off.png)) | `01 → 02` |
| Silent OFF (`0x450`) | **Activar** otra vez, sin gris ([3](../../reports/evidence/e26-r94-exc-silent/3_silent_off_nr_restaurada.png)) | `02 → 01` |

`0x1070107` (RR ISO alta) también cambia, pero porque lo toqué a mano para disparar la orden
([`nvram_arnes.json`](../../reports/evidence/e26-r94-exc-silent/nvram_arnes.json)). La cámara guarda el valor anterior de la
NR larga y lo restaura al quitar Silent. Ninguna otra fila de la página cambió.

**Consecuencia para el CFW.** Con la fila Silent del CFW (mismo mensaje `0x768e`), el usuario verá la NR de larga
exposición en gris y desactivada mientras Silent esté activo, y recuperará su valor al desactivarlo. No hay que tocar
nada para ese comportamiento; sí sigue haciendo falta el gancho de G30 para el gris de EFCS.

**Límites.** Arnés sin av-cam: se mide la UI y el respaldo, no el disparo. No se ha medido con la fila Silent del CFW
instalada, sino con el mensaje equivalente; tampoco en la cámara.
