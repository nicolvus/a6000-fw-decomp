# G22-PBMODEL — qué es `@M010` y quién debe llenarlo (medido 26-11-2026)

**Estado: el eslabón está identificado con bytes; la rejilla sigue sin pintar y la medida en el invitado que
lo cierra está pendiente (§7).** La duda que dejó abierta
[G22-PLAYVIEW §8](g22-playview-tecla-abre-reproduccion.md) era «`@M010` se puede precrear pero
`getModelInfo("@M010", 1)` sigue devolviendo 0: el problema no es crearlo sino llenarlo». Este informe cierra
**qué** es `@M010` y **quién** debería llenarlo:

| # | Resultado | Etiqueta | Dónde |
|---|---|---|---|
| 1 | `@Mxxx` **no es un nombre**: es el id en hex. `IdGenerator::Get` (libObj+0x12d670) compara 5 B con `@MFFE` (el «sin id») y si no coincide compone `(d2<<8 | d3<<4) + d4` con `name[2..4]`: `@M010` = 0x10, `@M00A` = 0x0A | **V** | §2 |
| 2 | La tabla **id → clase** está en `libObj.so`, en una sola función Thumb (`libObj+0x401f78`) que por cada entrada llama `IdGenerator::Get("@Mxxx")` (PLT 0xdffb8) + `IdSoTable::add(id, "<clase>.so", "<Clase>ToInstance")` (PLT 0xdf58c): **259 entradas** volcadas | **V** | §3 |
| 3 | **`@M010` = clase `ModelBrowser`** (`modelBrowser.so` / `ModelBrowserToInstance`); la clase vive dentro de `libObj.so` (RTTI `12ModelBrowser`, cola `[M_Browser]`), el módulo de la tabla es el nombre de antes de la fusión | **V** | §3.1 |
| 4 | `model/INDEX_PB` = 0x15 = **`ModelIndexPb`** y `model/CONT_SHOTS_PB` = 0x2f = **`ModelContShotsPb`**: la tabla coincide con los tres ids medidos en el invitado (0x0A, 0x15, 0x2F) | **V** | §3.2 |
| 5 | `ModelBrowser` es un modelo **de petición/respuesta asíncrona**: guarda `StsContentInfoReady` (+0x110), `StsContentInfoResult` (+0x114), `RefCntContentInfo` (+0x118), `IsNeedOpeGetContentExist` (+0x124) y `ContentsExist` (+0x130), y habla por `MWF::ObjIf::IssueCommandSync/Async` + `BackupManager::Bkup_Read/Write` | **V** | §4 |
| 6 | El dato que le falta a ese modelo es la **lista de contenidos del índice AV** (`…ContentInfo…`): la produce `MprIf::GetAVIndexContentInfoList` (libmpr+0x7203c0) y **la empuja** a la capa Infra con `InfraScalarMprCore::MprCb_GetAVIndexContentInfoList`; ni `libObj` ni los modelos la llaman (0 importaciones) | **V** | §5 |
| 7 | Con el medio aceptado (`SD_MEDIA_CAB=0`) la rejilla **sigue sin pintar** y `getModelInfo("@M010", 1) = 0`: el eslabón que falta está en la cadena del índice, no en la vista | **M** | §6 |
| 8 | La medida de cierre (`opacos ≥ 0,05` y `listas > 0` al pulsar Reproducción) **no se ha conseguido** en esta sesión: los arranques se quedaron en la firma de G22-CUELGUE con dos invitados en la máquina | **M** | §7 |

Direcciones = VA del ELF de `libObj.so` 3.21 (en el 1.er `PT_LOAD` VA == desplazamiento). Etiquetas: **V** =
verificado en bytes/instrucciones · **M** = medido en el invitado · **D** = deducido · **NV** = no verificado.
Evidencia: [`reports/evidence/g22-pbmodel-20261128/`](../../reports/evidence/g22-pbmodel-20261128/).

---

## 1. Lo que ya estaba medido (no se repite)

De [G22-PLAYVIEW](g22-playview-tecla-abre-reproduccion.md): la tecla abre `view/INDEX_PLAYBACK` (acción 4 →
`openView` → `dlopen(viewUnified3.so)`), con `SD_MEDIA=1 SD_MEDIA_CAB=0` el medio se acepta
(`getModelInfo(model/MEDIA, 0) = 1`) y la vista pide `getModelInfo("@M010", 1)` (=0) y se queda sin listas. De
[G22-PBMEDIA](g22-pbmedia-indice-avf.md): el índice `AVF_INFO/AVIN0001.INP` va **sin** cabecera (vector puro de
registros de 0x80 B) y en los arranques medidos el invitado **no lee ni un sector de datos** de `AVF_INFO` y
`Fsys_FindFirst` (libmpr+0x13e474) no se dispara.

Lo que añade esta sesión es la mitad que faltaba: **quién es `@M010`** y **qué dato** le falta.

## 2. `@Mxxx` es el id escrito en hexadecimal (V)

`IdGenerator::Get(const char*)` = **`libObj+0x12d670`**. Si `name[0] == '@'` no consulta ninguna tabla: compara
5 B contra el literal de `libObj+0xbcf1e1` (`@MFFE`, el «sin id») y, si no coincide, toma `name[2]`, `name[3]` y
`name[4]` como dígitos hex y compone el número.

```
0012d674  0546      mov   r5, r0
0012d678  0378      ldrb  r3, [r0]           ; name[0]
0012d67a  402b      cmp   r3, #0x40          ; '@'
0012d67c  47d0      beq   0x12d70e
...
0012d70e  1b49      ldr   r1, [pc, #0x6c]    ; slot 0x12d77c -> 0xaa1acb ; +pc = 0xbcf1e1 "@MFFE"
0012d710  0522      movs  r2, #5
0012d712  7944      add   r1, pc
0012d714  b2f750ea  blx   0xdfbb8            ; compara 5 B con "@MFFE"
0012d718  b0b1      cbz   r0, 0x12d748       ; igual que @MFFE -> id = -1
0012d71a  ac78      ldrb  r4, [r5, #2]
0012d71c  402c      cmp   r4, #0x40
0012d71e  01d9      bls   0x12d724
0012d720  373c      subs  r4, #0x37          ; 'A'..'F' = c - 0x37
0012d724  303c      subs  r4, #0x30          ; '0'..'9' = c - 0x30
0012d728  2402      lsls  r4, r4, #8
...
0012d742  1419      adds  r4, r2, r4         ; id = (d2<<8) + (d3<<4) + d4
0012d744  e418      adds  r4, r4, r3
```

Consecuencia práctica: **`@M010` = 0x10 por construcción** (no hay tabla de nombres cortos que consultar) y
`@MFFE` = -1 es el centinela. Encaja con lo medido por la orden `M <nombre>` del shim
([G22-PLAYVIEW §8](g22-playview-tecla-abre-reproduccion.md)): `M @M010` → id 0x10, `M model/INDEX_PB` → 0x15.

## 3. La tabla id → clase de los modelos vive en `libObj` (V)

La función que registra los modelos es **`libObj+0x401f78`** (`push.w {r4-r11,lr}` + `sub sp,#0x54`). Por cada
modelo hace lo mismo que el registro de vistas de
[G22-PBVISTA §2](g22-pbvista-carga-bajo-demanda.md) pero con la tabla de modelos:

```
0040210c  8048      ldr   r0, [pc, #0x200]   ; slot 0x402310 -> 0x8ba920 ; +pc = 0xcbca32 "@M010"
0040210e  7844      add   r0, pc
00402110  ddf452ef  blx   0xdffb8            ; IdGenerator::Get("@M010") -> 0x10
00402114  7f4b      ldr   r3, [pc, #0x1fc]   ; -> 0xcbca38 "modelBrowser.so"
0040211a  1a46      mov   r2, r3
0040211c  7e4b      ldr   r3, [pc, #0x1f8]   ; -> 0xcbca48 "ModelBrowserToInstance"
00402122  0146      mov   r1, r0             ; id
00402124  2046      mov   r0, r4             ; ModelIdSoTable::getInstance()
00402126  ddf432ea  blx   0xdf58c            ; IdSoTable::add(id, "modelBrowser.so", "ModelBrowserToInstance")
```

El pozo de `.rodata` en `0xcbca32` es literal: `"@M010\0modelBrowser.so\0ModelBrowserToInstance\0@M011\0…"`.

**Volcado completo** (259 entradas, resueltas emulando los registros del idioma `ldr rX,[pc]` + `add rX,pc`):
[`tabla-modelos-libobj.txt`](../../reports/evidence/g22-pbmodel-20261128/tabla-modelos-libobj.txt).

### 3.1 `@M010` es la clase `ModelBrowser`, no un `modelBrowser.so` (V)

* RTTI `12ModelBrowser` en `libObj+0xcdf62c`; cola de log `[M_Browser] %s() ModelBrowser Info` en `libObj+0xcdf695`.
* No hay `modelBrowser.so` en `/usr/lib` (solo `viewUnified2..8.so`, `ModelCautionConfig.so`, `cmnviewViewModel.so`…):
  el build fusionó los modelos dentro de `libObj.so`, igual que fusionó las vistas. El nombre del módulo de la
  tabla es el de antes de la fusión y el cargador resuelve la fábrica por símbolo **exportado** del propio
  `libObj.so` (`ModelBrowserToInstance` = `libObj+0x47fa79`, bit Thumb).
* Fábrica: `new(0x134)` + constructor `libObj+0x47fa48`; el objeto mide **0x134 B**:
  [`modelbrowser-clase-y-fabrica.txt`](../../reports/evidence/g22-pbmodel-20261128/modelbrowser-clase-y-fabrica.txt).

```
0047fa78  b0b5      push  {r4,r5,r7,lr}
0047fa7a  4ff49a70  mov.w r0, #0x134      ; sizeof(ModelBrowser)
0047fa82  5cf43eeb  blx   0xdc100          ; operator new
0047fa88  fff7deff  bl    0x47fa48         ; ModelBrowser::ModelBrowser()
0047fa8c  2562      str   r5, [r4, #0x20]  ; [objeto+0x20] = argumento de la fábrica
```

### 3.2 Tres coincidencias que cierran el significado de la tabla (V+M)

| nombre | id en la tabla | clase | id medido en el invitado |
|---|---|---|---|
| `model/MEDIA` | 0x0A (`@M00A`) | `ModelMedia` | 0x0a ([G22-PBMEDIA](g22-pbmedia-indice-avf.md)) |
| `model/INDEX_PB` | 0x15 (`@M015`) | `ModelIndexPb` | 0x15 (§8 de G22-PLAYVIEW) |
| `model/CONT_SHOTS_PB` | 0x2F (`@M02F`) | `ModelContShotsPb` | 0x2f (§8 de G22-PLAYVIEW) |
| `@M00F` | 0x0F | `ModelStillRec` | 0x0f (comentario del shim, `PRECREATE`) |

Es decir: **`@M010` no es `model/INDEX_PB`** (ese es `ModelIndexPb`, 0x15) ni `model/CONT_SHOTS_PB`
(`ModelContShotsPb`, 0x2F). Es el **modelo navegador** (`ModelBrowser`), el que calcula las *condiciones* de la
rejilla (grupo, orden, agrupación de ráfagas, filtros…) y pide la **lista de contenidos** al que la tenga.

## 4. `ModelBrowser` es un modelo asíncrono con un `ContentInfo` que alguien debe servir (V)

`ModelBrowser::ActionTestCmdDebugPrint` (`libObj+0x4802b8`) imprime su estado completo; los campos y sus
desplazamientos en el objeto salen de las cargas que acompañan a cada línea:

| campo | offset | qué es |
|---|---|---|
| `CurrentState`, `CmdEnable`, `StatusView`, `SetViewResult` | — | estado de la petición en curso |
| `MedType`, `CntType`, `GrpCond`, `SortType`, `LumpContShots`, `HighlightEdited`, `FlatRequest`, `3DContents` | — | **condiciones** que pide la vista |
| `StsContentInfoReady` | **+0x110** | 1 = la lista de contenidos está lista |
| `StsContentInfoResult` | **+0x114** | resultado de la petición |
| `RefCntContentInfo` | **+0x118** | cuántos la tienen pedida |
| `IsNeedOpeGetContentExist` | **+0x124** | 1 = hay que preguntar «¿hay contenidos?» |
| `ContentsExist` | **+0x130** | 1 = la tarjeta tiene contenidos |
| `CreateCond : *`, `FilterCond : StartTime/EndTime`, `ContShotsCond` | — | condiciones de creación y filtros |

Y sus dependencias (símbolos de la PLT que llaman las funciones de `libObj+0x47f600..0x482600`, resueltas
función a función: [`modelbrowser-dependencias.txt`](../../reports/evidence/g22-pbmodel-20261128/modelbrowser-dependencias.txt))
son las de un modelo de petición/respuesta — **y ninguna es de `MprIf`**:

```
MWF::ObjIf::IssueCommandSync(void*, MWF::ObjMsg*, MWF::ObjMsg*)
MWF::ObjIf::IssueCommandAsync(void*, MWF::ObjMsg*)
MWF::ObjMsg::SetCateIdMsgId(unsigned, unsigned) · GetCategoryId() · GetMessageId()
MWF::ParamStd_Template<unsigned, (MWF::Param::Type)8>::~ / ::ParamStd_Template
BackupManager::Bkup_Read(int, void*) · BackupManager::Bkup_Write(int, void const*)
ParamList::add · ParamList::~ParamList
```

Es decir: **`ModelBrowser` no lee el índice AV, ni el sistema de ficheros, ni llama a `MprIf`**: manda un
`ObjMsg` (`SetCateIdMsgId` + `AddParam`) a un objeto del framework, guarda el resultado en su `ContentInfo` y
responde a la vista cuando `StsContentInfoReady = 1`. El setter de ese campo es `libObj+0x482248`
(`str.w r1,[r0,#0x110]`), que no tiene
**ningún** `bl` en `.text` (267 567 `bl` T1 contadas): se llega a él por la tabla de métodos del modelo
(`.data.rel.ro` `0x1000a18..0x1000a50`, 11 punteros a `0x47f6xx..0x47fcfd`), no por llamada directa.

## 5. Quién produce la lista de contenidos del índice AV (V)

El API de «content info» del índice AV está en `libmpr` y lo envuelve `libInfraScalarMpr`:

| símbolo | dónde | qué hace |
|---|---|---|
| `MprIf::GetAVIndexContentInfoList(u32,u32,u32,u32,void*,u32)` | `libmpr+0x7203c0` | **petición** de la lista de contenidos del índice |
| `InfraScalarMprCore::MprCb_GetAVIndexContentInfoList(MWF::ObjMsg*, InfraScalarMprCore::CallerInfo*)` | `libInfraScalarMpr` (exportada) | **callback**: MPR *empuja* la lista a la capa Infra |
| `InfraScalarMprUtil::CnvAviFileInfo_MprToInfra(MPR::AVIndexFileInfo*, DefInfraScalarMpr::AviFileInfo*)` | `libInfraScalarMpr` | convierte cada registro `AVIndexFileInfo` (los 0x80 B de `AVIN0001.INP`) |
| `InfraScalarMprCore::Api_GetContentInfo(MWF::ObjMsg*, u32)` | `libInfraScalarMpr` | **entrada Infra** del «content info»: es la que sirve un `ObjMsg` como el que manda `ModelBrowser` |

El **servidor** de ese `ObjMsg` está dentro de `libObj` y sí llama a MPR: la PLT de `libObj` importa casi todo
`MprIf`, y los stubs que interesan para la traza son
[`modelbrowser-dependencias.txt`](../../reports/evidence/g22-pbmodel-20261128/modelbrowser-dependencias.txt):

| stub en libObj | símbolo |
|---|---|
| `0x0dc504` | `MprIf::GetContentInfo(u32, MPR::EntryCondition, MPR::EntryId, u32)` |
| `0x0dfa68` / `0x0de518` | `MprIf::GetClusterContentsCountList` / `GetMovieContentExtentCount` |
| `0x0dc7e8` / `0x0e1b68` | `MprIf::GetMediaInfo` / `MprIf::GetGroupInfo` |
| `0x0dc144` / `0x0dec0c` | `MWF::ObjIf::IssueCommandAsync` / `IssueCommandSync` (el emisor del `ObjMsg`) |

Comprobaciones de bytes:

* `GetAVIndexContentInfoList` **solo** aparece en `libmpr.so` (definición) y `libInfraScalarMpr.so` (importación).
  **`libObj.so`, `libScalarDaemon.so` y los `viewUnifiedN.so` no la importan**: ningún modelo la llama.
* `MprCb_GetAVIndexContentInfoList` **solo** aparece en `libInfraScalarMpr.so` (definición y registro): el que
  llama al callback es `libmpr`, es decir la lista **llega** desde MPR cuando MPR lee el índice.

Con esto la cadena queda: `AVIN0001.INP` → `libmpr` (lector `CS_AviFileIf`/`smf_avi_*`) →
`MprCb_GetAVIndexContentInfoList` → `DefInfraScalarMpr::AviFileInfo` → objeto del medio → `ObjMsg` de respuesta →
`ModelBrowser::StsContentInfoReady = 1` → `getModelInfo("@M010", 1) = 1` → rejilla con miniaturas.

## 6. Medido en el invitado: el medio se acepta y `@M010` sigue en 0 (M)

Con `SD_MEDIA=1 SD_MEDIA_CAB=0` (índice sin cabecera) y la receta de la tecla, el medio se acepta
(`getModelInfo(model/MEDIA, 0) = 1`, [G22-PLAYVIEW §6](g22-playview-tecla-abre-reproduccion.md)) pero al abrir
`view/INDEX_PLAYBACK` la petición del modelo navegador sigue vacía:

```
getModelInfo(@M010, 1) -> 0   (x5)
fotograma: 0 listas · opacos 0,0
```

La lectura de esta sesión: **el 0 no es de la vista ni del modelo** (ambos existen y la petición llega), sino
del `ContentInfo` que nadie ha servido, porque el lector del índice AV no se ejecuta en el arnés
([G22-PBMEDIA §4.2](g22-pbmedia-indice-avf.md): 0 lecturas de datos de la SD y 0 disparos de `Fsys_FindFirst`).

## 7. Lo que falta y cómo se cierra

1. **Medir `StsContentInfoReady`**: con el modelo creado, `G @M010 0x17` (orden nueva del shim, §8) devuelve el
   código que responde y cuántos parámetros trae; el código que en la cámara devuelve la lista debe dar 0 aquí.
   Es la medida que separa «no hay lista» de «la lista está vacía».
2. **Ver si el índice se lee con el medio aceptado**: con la OSD ya pintada (armar en caliente, **nunca en el
   arranque**: con `SDIO` + dos trampas en `libmpr` el invitado no pasó de «2 listas» en 201 s,
   [`arranques-con-dos-vm.txt`](../../reports/evidence/g22-pbmodel-20261128/arranques-con-dos-vm.txt)), y en este orden:
   `E TRACEFN=dc504` (la PLT de `MprIf::GetContentInfo` en `libObj`: ¿el servidor de contenidos pregunta a MPR?),
   `E TRACEFN=dc144` (`MWF::ObjIf::IssueCommandAsync`: ¿emite `ObjMsg` el navegador?),
   y con `TRACELIB=libmpr.so` en el `SHIMEXTRA`, `E TRACEFN2=7203c0,13e474` (la petición de la lista AV y
   `Fsys_FindFirst`). Si `13e474` sigue a 0 con el medio aceptado, el eslabón es el lector del índice y hay que
   atacarlo en `libmpr` (`CS_AviFileIf`, `smf_avi_*` en `libmpr 0x1d13xx`), no en la UI.
3. **Si el índice se lee y el modelo sigue a 0**: el eslabón es el `ObjMsg` de respuesta al navegador; el
   `IMCMDLOG=1` del shim ya registra categoría, id y llamante de cada `IssueCommandAsync`
   (`docs/gui/g22-respuesta-efcs-objcamera.md`), así que la medida es un arranque con `IMCMDLOG=1` y la tecla.
4. La medida de cierre de G22-REPRO sigue siendo la de siempre: `getModelInfo("@M010", 1) → 1` **y** `/estado`
   con `opacos ≥ 0,05` y `listas > 0` tras pulsar Reproducción, con PNG antes/después y su diff.

## 8. La orden de diagnóstico `G` del shim (nueva, inerte)

`«G modelo [max]»` por `/linea` (o `e2e_drv.py … linea=G\ @M010`) sondea
`viewManagerIf::getModelInfo(modelo, código)` para los códigos `0…max` (0x17 por omisión) con una lista propia y
registra, por código, el retorno y cuántos parámetros trae:

```
[shim] G @M010 codigos 0…0x17
[shim] G @M010 codigo 0x0 -> 1
[shim] G   @M010 0x0: 3 parametros [4/62/0] [4/63/0] [4/64/1]
...
```

* Solo lee: no escribe memoria del invitado, no lee variables de entorno y no se arma en el arranque
  (`tests/test_g22_pbmodel.py::test_la_orden_g_del_shim_solo_lee`).
* Sirve para separar «el modelo no existe» de «existe y ese código no tiene dato», que es justo lo que faltaba
  para no confundir el 0 de `@M010` con un fallo de creación.

```sh
# arranque medido (perfil y puerto propios; cerrar con POST /salir)
cd /home/nicolas/hv/harness && rm -rf live/pbmodel
SD_MEDIA=1 SD_MEDIA_CAB=0 SHIMEXTRA='PLAYVIEW=1 INSHORT=1 GMILOG=1 WAITLOG=3000 WLALL=1' \
  LIVE_ARRANQUE_MAX=200 LIVE_REINTENTOS=4 \
  /home/nicolas/a6000-arnes/.venv/bin/python <repo>/scripts/gui/harness/live.py /home/nicolas/hv/harness \
  --perfil-dir pbmodel --puerto 8697 --config /tmp/final/cfg.json
# con /estado en opacos ≥ 0,05 y listas ≥ 20:
.venv/bin/python scripts/gui/harness/e2e_drv.py 8697 'linea=G @M010' png=/tmp/a.png esp=1 reproduccion esp=16 png=/tmp/b.png
curl -s http://127.0.0.1:8697/estado
curl -s -X POST http://127.0.0.1:8697/salir
```

## 9. Evidencia

| fichero | qué es |
|---|---|
| [`tabla-modelos-libobj.txt`](../../reports/evidence/g22-pbmodel-20261128/tabla-modelos-libobj.txt) | las 259 entradas `@Mxxx → módulo → constructor` de `libObj+0x401f78`, con los ids ya resueltos |
| [`idgenerator-get.txt`](../../reports/evidence/g22-pbmodel-20261128/idgenerator-get.txt) | `IdGenerator::Get` (`+0x12d670`) desensamblado y el literal `@MFFE` de `0xbcf1e1` |
| [`modelbrowser-clase-y-fabrica.txt`](../../reports/evidence/g22-pbmodel-20261128/modelbrowser-clase-y-fabrica.txt) | RTTI y cola de log de `ModelBrowser`, fábrica `+0x47fa78` (`new(0x134)`), constructor, los campos del volcado y los símbolos de PLT que usa |
| [`arranques-con-dos-vm.txt`](../../reports/evidence/g22-pbmodel-20261128/arranques-con-dos-vm.txt) | los arranques de esta sesión que se quedaron en G22-CUELGUE por tener dos invitados en la máquina |

Tests sin QEMU: `tests/test_g22_pbmodel.py` (8 casos) — la regla `@Mxxx` = id, la entrada `@M010` de la tabla,
las tres coincidencias con ids medidos, la clase y la fábrica, y que la orden `G` es inerte.

## Medido en el invitado (perfil `pb9`, puerto 8689, 27-11-2026)

Con `PLAYVIEW=1`, `SD_MEDIA=1 SD_MEDIA_CAB=0`, `INSHORT=1`, `GMILOG=1`, `WLALL=1` y el índice AV ya válido
(`model/MEDIA -> 1`):

| Paso | Medida |
|---|---|
| Pulsar Reproducción | `PLAYVIEW convertViewEventToAB(0x150100f2) -> 1 accion=4` y `openView(view/INDEX_PLAYBACK,0) -> 2146079848`; la vista se abre (fotograma de 0 listas) |
| La vista pide el navegador | `getModelInfo(@M010, 1) -> 0` (doce veces en el mismo instante) |
| ¿Se crea el navegador? | **No**: nadie lo crea. Con la orden `M @M010` del shim → `PRECREATE id=0x10 -> 0` (se crea) |
| Con el navegador ya creado | `getModelInfo(@M010, 1) -> 0` **sigue devolviendo 0** |
| ¿Se pide el índice a libmpr? | `TRACEFN2=7203c0,13e474` armadas en `libmpr` (base `0xacbb0000`): **0 disparos**, ni `GetAVIndexContentInfoList` ni `Fsys_FindFirst` |

Es decir: el eslabón que falta **no** es que nadie cree el `ModelBrowser` (se crea y sigue devolviendo 0), sino
que el modelo asíncrono no recibe su petición de contenidos: sin `ObjMsg` al servidor, MPR no lee el índice.
La orden `G <modelo>` del shim (sondeo de `getModelInfo` por códigos 0…0x17) queda lista para medir **qué
código** devuelve 1 y con qué parámetros; en `pb9` no pudo usarse porque el invitado se había arrancado con
el `sonyshim.so` anterior al merge (la trampa de §4 del informe de reproducción: hay que reconstruir el
**directorio de trabajo** después de cada merge).

## Los códigos de `getModelInfo`, medidos (perfiles `pb11` y `pb12`, 27-11-2026)

La orden `G <modelo>` del shim sondea `viewManagerIf::getModelInfo(nombre, código, lista, filtro)` con todos
los códigos del 0 al 0x17 y cuenta los parámetros que devuelve. Con el medio aceptado y la OSD pintada:

| Modelo | Códigos que contestan 1 | Parámetros |
|---|---|---|
| `model/MEDIA` | **0, 1, 2 y 0x3…0xd** | 6 en el 0, 12 en el 1, 1 en el 2 (0 en 0xe…0x17) |
| `@M010` (`ModelBrowser`) | **solo 3, 4 y 5** | 1 en el 3 (`[1/402/…]`), 1 en el 4 (`[1/401/…]`), 2 en el 5 (`[1/12000001/…]`, `[1/100/…]`) |

**El navegador contesta estado (3/4/5) y no contenido (0/1/2)**, y la vista pide exactamente el **código 1**:
de ahí el `getModelInfo(@M010, 1) -> 0` y el fotograma vacío. El contenido del medio sí está
(`model/MEDIA` lleva 6/12/1 parámetros), así que lo que falta es el paso que lo empuja al navegador.

Se probó también el campo `+0x38` (códec) del registro del índice con un interruptor temporal: **no influye**
(mismos 6/12/1 parámetros con códec 0 y con códec 1), y el interruptor se retiró. Evidencia y la corrección
de la primera lectura, en `reports/evidence/g22-pbcodigos-20261127/medida.txt`.

## Servir la lista de `model/MEDIA` en `@M010` código 1 tumba la vista (perfil `pb13`, 27-11-2026)

La hipótesis «el contenido ya está en `model/MEDIA`, basta con servírselo al navegador» se probó y **se
descarta**: el consumidor de `@M010` no acepta el `ParamList` de `model/MEDIA`.

Interruptor `PBFILL=1` del shim (apagado por omisión): en el gancho de `ViewBase::getModelInfo`, si el nombre
es `@M010`, el código es 1 y la respuesta real es 0, se llama a
`viewManagerIf::getModelInfo("model/MEDIA", 1, lista, filtro)` y se devuelve su resultado. Medido en un
arranque en frío (309 s, 47 fotogramas, OSD poblada antes de la prueba):

```
668.34 276.61 PBFILL: @M010 codigo 1 servido como model/MEDIA codigo 1 -> 1
668.34 276.61 getModelInfo(@M010, 1) -> 1
668.34 [shim] --- pila (sig 11 tid 312 Appframework) pc/lr:
668.34 [shim]   raw pc=401ab72c lr=401d36e1 addr=0000000c r0=00000000 r1=0000000b r2=403fffd8
```

El hilo `Appframework` muere con **SIGSEGV** en el mismo instante (`r0=0`, falta de dirección `0xc`, es decir
un nulo con desplazamiento) y la pantalla queda en negro: `opacos 0,0514` antes → `0,0000` después, con
**319 de 480 filas** distintas. La firma de la pila (`libObj+0x122867`, `+0x131677`, `+0x7efc53…`) es la del
desmontaje del paquete de vista, así que el fallo es del consumidor al leer el `ParamList` ajeno, no del
relleno.

Consecuencia para el arnés: **no hay atajo por el lado de la consulta**. El relleno correcto tiene que ser el
que produce el propio `ModelBrowser` (`StsContentInfoReady`, `+0x110`), y ese dato solo llega si algo llama a
`MprIf::GetAVIndexContentInfoList` (`libmpr+0x7203c0`) como en la cámara. El interruptor se retiró del shim
tras la medida; la evidencia queda en
[`reports/evidence/g22-pbfill-20261127/medida.txt`](../../reports/evidence/g22-pbfill-20261127/medida.txt).

Herramientas estáticas nuevas (sin QEMU) para seguir la cadena del widget y del proveedor:
`tools/g22i/xref_iconbateria.py` (quién llama por `bl` a una ventana de direcciones, desensamblando `.text`
en secuencia con capstone) y `tools/g22i/donde_esta.py` (dónde está un puntero a una función, con y sin bit
Thumb). Con ellas queda medido que el constructor de `ACT_IconBattery` (`viewUnified2+0x275508`) **no tiene
ningún `bl` ni puntero** fuera de su propia clase: se instancia por la fábrica `viewUnified2+0x2c9110`, a la
que tampoco llama nadie de forma directa — es el registro de conversores de `ux::wgtsys`. Por eso la fila 10
de [G22-FUNCIONES](g22-funciones-identicas.md) sigue `PARCIAL`: en este firmware el icono no lo crea una
lista de widgets del layout, y ninguna vista de las cargadas lo pide.

## Lo que dibuja la vista cuando la reproducción queda en blanco (perfil `pb14`, 27-11-2026)

Para descartar que el blanco fuese del rasterizador del arnés se midió **qué listas de GPU pide la vista** con
`GPUDRAWLOG=1` (cambio en caliente, sin reiniciar) y el arranque limpio (`PLAYVIEW=1`, sin `PBFILL`). Medido:

- `openView(view/INDEX_PLAYBACK,0) -> 28549352` (aceptado) y, justo después, **14 listas** de GPU y ninguna más:
  `202=0x90000004` (`n=4`), formato `0x58f=4` (RGBA4444, el que el shim dibuja), texturas de **32×24, 80×40,
  80×64 y 96×48** en el espacio de imágenes de la UI (`0x1001xxxx`), salvo la última (`0x178154c0`).
- En toda la sesión hay **32** listas con `gpu_draw` y la OSD previa funciona con el mismo formato: el
  rasterizador **no** es el problema.
- Después no hay ni una lista más (el hilo de UI sigue vivo: `snd_sync_msg qid=0x720018` cada ~100 ms) y el
  fotograma queda en `opacos 0,0000`. Es decir: la vista **no compone rejilla** — no hay un solo cuadro de
  miniatura, solo cromo pequeño. Eso confirma que la puerta es el contenido del modelo (`@M010` código 1) y no
  el dibujo.

Evidencia: [`reports/evidence/g22-pbgrid-20261127/gpu-formatos.txt`](../../reports/evidence/g22-pbgrid-20261127/gpu-formatos.txt)
(`GPUDRAWLOG` de las 32 listas + la línea de `PLAYVIEW`). Herramienta: `tools/g22i/gpu_formatos.py` resume un
volcado `GPUDUMP`/registro de listas por primitiva y formato, para volver a hacer esta cuenta en otra sesión.
