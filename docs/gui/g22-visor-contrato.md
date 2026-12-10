# G22 fila 14 — visor y sensor de ojo: contrato estático (26-11-2026)

**Estado: investigación estática/offline, sin VM, sin QEMU y sin cámara.** Este documento fija qué
cadena del firmware decide panel/visor, qué se ha verificado contra bytes y qué queda abierto. **No
afirma equivalencia física** ni que el arnés ya muestre el visor: la fila 14 sigue **NO**.

Fuente de bytes: `nflasha15` del fw 3.21 (solo lectura), `libObj.so` = `8e8a937a…05b6a`,
`libScalarDaemon.so` = `ca28cbf4…dc29` y `libMWF.so`. Comprobador reproducible:
`scripts/gui/harness/visor_contract.py` (24 comprobaciones, `tests/test_g22_visor_contract.py`).
**§8** añade la ABI de `MWF::ObjMsg` demostrada en bytes y el control de diagnóstico con ablación; **§9** mapea
la vía nativa del productor (`ModelDisplay` 0x521250 → 0x5235b4/0x52366c) y localiza los dos huecos que
impiden emitir: el mango del modelo vivo y la escritura del ajuste `0x1200600b` por API.

## 1. La ruta real, de la tecla al panel

| # | Eslabón | Dirección | Qué dice el binario | Estado |
|---|---|---|---|---|
| 1 | Teclas con nombre | `libObj` `0x109df4c` (tabla `{u32 id, u32 nombre}`, 129 entradas) | `KEY_TACT_FINDER` = **0x20**, `SLIKEY_EVF_OPEN` = **0x1d5**, `SLIKEY_EVF_CLOSE` = **0x1d6**, `SLIKEY_PANEL` = **0x1ff**, `KEY_TACT_PANEL_EO_SW` = **0x7063** | VERIFICADO (bytes) |
| 2 | Despacho de entrada | `libObj` `InputService`, 17 `callback_*` | hay `callback_panel`, `callback_dial`, `callback_mode_dial`, `callback_tp`, `callback_*_zoom`, `callback_lanc_*`; **ninguno** con `finder`/`evf` | VERIFICADO (cadenas del binario) |
| 3 | Ajuste visor/monitor | `libObj` literal `0x521328` = **`0x1200600b`**, leído en `0x521250` | 1 → rama `0x5212be`; 2 → `0x5212e4`; 3 (automático) → `0x5212a2`, que sólo registra y no conmuta | VERIFICADO (desensamblado) |
| 4 | Conmutación | `libObj` `0x5235b4` y `0x52366c` | envían comando `(r1 = 0x3400, r2 = 0x200b)` y `(0x3400, 0x201e)` por `0x5224cc`; `0x52366c` mapea valor 1→1, 2→2, resto→0 | VERIFICADO (desensamblado) |
| 5 | Servicio de la orden | `libObj` `0xb9e6c4` `SequenceAppSetPanelEvfSwitchCmd`, `0xba0074` `SequenceAppGetPanelEvfSwitchCmd`, `0xb6835c` `ExecCommandSetPanelSwitch`, `0xb7a1a8` `ExecCommandSetEvfSwitch`, `0xba0498` `ExecCommandSetPanelEvfSwitch` | prólogos y nombres RTTI presentes | VERIFICADO (bytes + RTTI); dirección↔clase de `0xb9e6c4`… viene del volcado de vtables de `analysis/session20`, no de RTTI resuelto |
| 6 | Salida al display | `libObj` `0xb47e54` (aviso de parámetro al canal VDF) y `0x59000e` (servicio VDF) | `0xb47e54` empaqueta `{id, valor}` en 4 mitades y llama a una virtual de la interfaz | VERIFICADO parcial: el empaquetado sí; **qué id exacto viaja al VDF, NO_VERIFICADO** |
| 7 | Evento de app | `libScalarDaemon` `SystemEventIssuerDisplay::setPanelEvfSwitch(int)` = `0xe7f50` | publica el evento **tipo `0x0c`, subtipo `0x2f`** (`0xe7f7c`: `0c 20 2f 21`) con el par `{0x1200600b, valor}` (literal `0xe7f94` = `0x1200600b`) | VERIFICADO (desensamblado) |

Lectura: el visor/monitor **no es una tecla**. El firmware decide con el ajuste `0x1200600b`, ordena
la conmutación al servicio `ObjDisplay` y éste habla con el VDF; el sensor de ojo alimenta el caso
«automático» dentro de esa misma cadena. La tecla sólo tiene nombre en la tabla.

## 2. Por qué `KEY_TACT_FINDER` / `SLIKEY_EVF_*` no bastan

1. **Tienen id pero no destino.** `0x20`, `0x1d5` y `0x1d6` existen en la tabla de nombres (§1.1),
   pero `InputService` no registra ningún `callback` de visor (§1.2): inyectarlos por la cola
   `0x7a0020` no llega a ninguna función de display. Es lo que se midió en §5.18z¹³ del
   [arnés](g22-arnes-ui-qemu.md) (0 cambios de `ObjDisplay`) y ahora se explica por estructura, no
   por falta de prueba.
2. **La conmutación exige estado, no un flanco.** `0x521250` compara el ajuste con el estado actual
   y sólo entonces ordena (§1.3–1.4). Sin respuesta del servicio de display/VDF el estado no cambia,
   y el shim contesta **todo** `0x59000e` con la misma respuesta en bloque de ceros
   (`scripts/gui/harness/shim/sonyshim.c`, `vdf_reply`): la orden se «completa» sin efecto.
3. **Lo único que sí es una tecla es el giro de pantalla.** `SLIKEY_PANEL` (`0x1ff`) llega a
   `callback_panel` (`PANEL_REVERSE_CLOSE`), que es el abatido del monitor, no el cambio panel↔visor.
   `KEY_TACT_PANEL_EO_SW` (`0x7063`) es el nombre del interruptor de panel; su evento y su índice
   físico siguen **NO_VERIFICADO** (misma laguna que el resto de la tabla de `g22-t7-mapa-teclas`).

## 3. Sensor de ojo: lo que hay y lo que falta

- Existen las clases `ExecCommandGetPanelEvfLightState` y `SequenceAppGetPanelEvfLightStateCmd`
  (RTTI en `libObj`, verificado) junto a `ExecCommandEvfIllumi` y `SequenceAppEvfIllumi`/`PanelIllumi`:
  el «estado de luz» del panel/visor se **consulta**, no se empuja como evento de entrada.
- **NO_VERIFICADO:** la dirección de esas funciones (el volcado de vtables no cuadra con los words
  del fichero, ver §5), el id de comando que usan y el layout de la respuesta. Por eso este documento
  no propone emular el sensor todavía.

## 4. Contrato que el arnés tendría que cumplir (aún no implementado)

1. El ajuste `model/DISPLAY` `0x1200600b` debe valer 2 (visor) o 3 (automático) **y** la orden
   `(0x3400, 0x200b)` tiene que llegar a `ObjDisplay` con la secuencia `SequenceAppSetPanelEvfSwitchCmd`.
2. El servicio `0x59000e` debe distinguir el subcomando del panel/visor y responder un estado real;
   hoy responde ceros a todos (límite citado).
3. El conmutador del anfitrión (botón «Ojo en el visor») seguiría siendo del anfitrión: no sustituye a
   nada de lo anterior y **no** debe contarse como emulación del firmware.

Cada punto es medible sin cámara; ninguno se ha medido aún en el arnés en esta tanda (prohibido QEMU).

## 5. Evidencia reproducible y límites

```
.venv/bin/python scripts/gui/harness/visor_contract.py -v    # 24 OK, 0 FALLO, 0 SKIP con el fw 3.21
.venv/bin/python scripts/gui/harness/visor_contract.py --libobj /nada --scalardaemon /nada
                                                             # 6 SKIP, rc=2 (nunca un OK falso)
.venv/bin/python -m pytest tests/test_g22_visor_contract.py -q   # 5 passed (truncado, ilegible, literal alterado, sin ELF, ELF real)
```

El comprobador deriva la ruta de referencia del propio worktree
(`Path(__file__).resolve().parents[3] / "firmware/extracted/fw321/…/lib"`), no de una ruta absoluta de
la máquina. Un ELF presente pero **truncado o ilegible** produce `FALLO` con `exit 1` y sin traza
(exigencia de tamaño antes de leer la tabla o los literales), no una excepción.

- Los bytes se citan por dirección = desplazamiento de fichero (primer LOAD identidad, igual que
  `scripts/gui/libobj_dis.py`), sin el bit Thumb.
- **Los 8 B por función son identidad superficial.** Varias clases del selector comparten el mismo
  prólogo (`98b50446054b00af`), así que esos bytes acreditan que en esa dirección arranca una función
  Thumb, **no** qué hace ni qué clase es. La semántica de §1 viene del desensamblado citado, no del
  comprobador.
- **Límite declarado:** `analysis/session20/evidence/libobj-rtti-vtables.json` da nombre de clase ↔
  dirección de código; sus direcciones de *vtable* (`u32(vtable + 4·slot)`) no coinciden con los words
  del fichero, así que aquí sólo se usa la dirección de código, y se acepta como tal porque en ella hay
  un prólogo Thumb real y la clase existe por RTTI. No se ha resuelto el RTTI para atar ambos extremos.
- No hay SHA del CFW en este contrato: un `libObj` parcheado cambia de sha y el comprobador lo anota
  como aviso, no como fallo.

## 6. Siguiente cambio concreto

1. Desensamblar `0xba058c` (`ExecCommandSetPanelEvfSwitch::execute`) hasta el `bl 0xb47e54` y anotar
   los ids que viajan al VDF; ídem `0xb7bf?` de `ExecCommandEvfIllumi` (`0xb7bcf4` + 8 = `0xb7bde8`).
2. Resolver RTTI→vtable con el método de `analysis/s403_pendientes/e10_vtable_refs.json` para fijar
   `ExecCommandGetPanelEvfLightState` (el nombre existe; falta su dirección).
3. Sólo después, en el shim (fuera del alcance de esta tanda): respuesta específica del subcomando de
   panel/visor en `0x59000e`, opt-in por variable de entorno, con ablación.
4. (§8) Demostrar la retención del mensaje por el `ObjDisplay` real antes de emitir; mientras tanto el
   control se queda en diagnóstico (`EVFNATIVE=1` solo lee) y `V` no conmuta.

## 7. Para PENDIENTES (lo integra el coordinador)

| ID | Origen | Criterio de cierre | Resultado de esta tanda |
|---|---|---|---|
| G22-VISOR-CONTRATO | G22 fila 14 / §5.18z¹³ | contrato estático con direcciones verificadas y comprobador offline en verde | hecho: §1–§3, 24 comprobaciones OK, 5 tests |
| G22-VISOR-VDF | §1.6 y §4.2 | subcomando VDF de panel/visor identificado con bytes y respondido por el shim, con ablación en el arnés | abierto: id de parámetro y layout NO_VERIFICADO |
| G22-VISOR-SENSOR | §3 | dirección de `ExecCommandGetPanelEvfLightState` y su orden documentadas | abierto |
| G22-VISOR-ABI | §8.1 | ABI de `MWF::ObjMsg` (categoría/id, tamaño, propiedad) demostrada en bytes y en unicorn | hecho: §8.1, 4 tests de ABI en verde |
| G22-VISOR-EMISION | §8.2 y §9 | invocar el productor nativo con el `ModelDisplay` vivo (o decisión de no emitir) | abierto: vía nativa mapeada en bytes (§9.1); falta el mango del modelo vivo y la escritura del ajuste por API (§9.2); sonda `dlsym` añadida |

## 8. ABI de `MWF::ObjMsg` demostrada en bytes (26-11-2026) y control de diagnóstico

Tanda nueva sobre la misma fila 14, tras el rechazo del intento `e751e8ae` (copiaba `((unsigned*)msg)[0..1]`
como categoría/id y reenviaba 128 B de un objeto de tamaño desconocido). Todo lo de esta sección se ha
leído en `libMWF.so` del fw 3.21 (`nflasha15`, solo lectura): VA = desplazamiento en el primer LOAD,
Thumb sin el bit 0. Lo ejecuta `tests/test_g22_evf_abi.py` con unicorn (sin QEMU, sin cámara).

### 8.1 Qué es un mensaje: un envoltorio de 8 B y un cuerpo con contador

| Pieza | Dirección | Bytes | Qué fija |
|---|---|---|---|
| `ObjMsg::GetObjMsgBody()` | `0x2090e` | `ldr r6,[r0]`; si 0: `movs r0,#0x38` + `bl _Znwj` + `ObjMsgBody::ObjMsgBody()` + `ObjMsgBody::hold()`; `str r4,[r5]` | el cuerpo es **del montón**, mide **0x38 B**, se crea a demanda y nace con `hold()` |
| `ObjMsg::GetCategoryId()` | `0x209ac` | `ldr r4,[r0]`; `cbz r4`→0; `lock`; `bl ObjMsgBody::GetCategoryId`; `unlock` | la categoría **no** está en el mensaje: está en el cuerpo |
| `ObjMsgBody::GetCategoryId()` | `0x1f7d2` | `ldr r0,[r0,#4]` | categoría = `cuerpo+4` |
| `ObjMsg::GetMessageId()` / `ObjMsgBody::GetMessageId()` | `0x209d0` / `0x1f7da` | `ldr r4,[r0]` … `ldr r0,[r0,#8]` | id = `cuerpo+8` |
| `ObjMsg::SetCateIdMsgId(cat,id)` | `0x2093c` | `GetObjMsgBody`; `lock`; `SetCategoryId` (`str r1,[r0,#4]` en `0x1f7c2`); `SetMessageId` (`str r1,[r0,#8]` en `0x1f7ca`); `unlock` | el emisor escribe el par en el cuerpo |
| `ObjMsg::operator=` / `ObjMsg::ObjMsg(const&)` | `0x20886` / `0x208b4` | comparten el puntero del cuerpo y llaman `ObjMsgBody::hold()` (`0x20808`: `ldr r0,[r0]; adds r0,#1; str`) | compartir un mensaje **suma una referencia**, no copia el contenido |
| `ObjIf::PostAppMsg(const ObjMsg*)` | `0x28f58` | `sub sp,#8`; `ObjMsg(0x3000,0x1007)`; `AddParam(0x1000,msg)`; entrega; `~ObjMsg()` | el envoltorio mide **8 B** (dos palabras) y `ObjMsg` se pasa **por valor** en dos registros (`RsrcMgr::LibGetMgrMsg` en `.rel.plt`) |

Consecuencia medida, y motivo del rechazo: en un `ObjMsg` real **`msg[0]` es el puntero al cuerpo y `msg[1]`
es la tabla de `MWF::Param`**; la condición `((unsigned*)msg)[0] == 0x3400` no podía acertar nunca
(comparaba un puntero) y copiar 128 B del envoltorio copiaba dos punteros y 120 B ajenos, con el cuerpo
del firmware detrás sin dueño. `tests/test_g22_evf_abi.py` lo comprueba ejecutando el código real:
`ObjMsg(0x3400,0x200b)` pide **una** asignación de `0x38`, deja `cuerpo+4 = 0x3400`, `cuerpo+8 = 0x200b`,
`msg[0] = cuerpo`, `msg[1] ≠ 0x3400`, y los accesores devuelven el par; un `ObjMsg()` sin cuerpo devuelve
categoría 0 **sin** asignar; `operator=` comparte cuerpo y suma exactamente un `hold`.

### 8.2 Qué NO queda demostrado: la vida del mensaje en el receptor

`ObjIf::IssueCommandAsync` (`0x24744`) **no copia**: reenvía el mismo puntero a la virtual `[vtable+0x24]`
del objeto destino. Quien decide si retiene el mensaje es el receptor, y su implementación concreta
(`ObjDisplay`) no está resuelta estáticamente. `ObjMsgList::insertAt` (`0x2d7c6`) **sí** copia con
`operator=` en nodos de `0x10` B (cuerpo compartido y `hold()`), pero eso demuestra el mecanismo, no que
la ruta del panel/visor pase por ahí. Sin eso, emitir una orden reconstruida podría dejar al firmware con
un cuerpo liberado: por eso **no se emite** (ver §8.3). Cerrar G22-VISOR-EMISION exige demostrar la
retención (vtable del `ObjDisplay` real o traza con el receptor ocupado) — o quedarse en diagnóstico.

### 8.3 Control nuevo: diagnóstico, fallo cerrado y ablación real

- `scripts/gui/harness/shim/evfdiag.h` (incluido en `sonyshim.c`, llamado al **entrar** en el envoltorio
  de `IssueCommandAsync`, cuando el llamante del firmware aún es dueño del mensaje): lee categoría/id
  **directamente de `cuerpo+4` y `cuerpo+8`** (dos cargas alineadas de 32 bits, tras validar que el
  mensaje y las páginas de `cuerpo` y `cuerpo+8` están mapeadas). **No** usa
  `_ZNK3MWF6ObjMsg13GetCategoryIdEv` / `...12GetMessageIdEv`: esos accesores toman el cerrojo del cuerpo
  (`lock`/`unlock` de `ObjMsgBody`) y esta lectura ocurre **antes** de la llamada real, así que podrían
  interbloquear al invitado si el emisor ya lo tiene. Sin cerrojo, un cambio del par entre las dos cargas
  daría un par mezclado: es diagnóstico, no una decisión de emisión. No escribe en el mensaje, no copia,
  no guarda punteros y **no llama al emisor**. **Alcance:** lo que no toma cerrojo es **esta ruta de
  captura EVF**; el shim sigue usando los accesores con cerrojo en rutas preexistentes ajenas a esta
  tanda: `IMCMDLOG` (`sonyshim.c:1635`), `ZOOM`/`NOZOOM` (`:1658`) y `SYNCLOG` sobre `osal_snd_sync_msg`
  (`:1766`). No se han tocado (la revisión las cita en el commit auditado como 1635/1659/1849).
- **Contadores:** `evf_lecturas` cuenta **cada cuerpo leído** (sea o no la orden) y `evf_ordenes` las
  veces que se vio la orden; con la ablación apagada los dos son 0.
- **Ablación por omisión:** solo se activa con `EVFNATIVE=1` **exacto**; sin la variable, vacía, `0`, `10`
  o cualquier otro valor no se lee ni se registra nada. `V` (o `V 0|1`, con separación) en `/linea`
  **informa y no conmuta**: imprime `diag=on|off`, el valor crudo de `EVFNATIVE` y lo contado, así que la
  ablación se distingue de «encendido sin órdenes».
- **Anfitrión:** el botón «Ojo en el visor» queda **deshabilitado**, ya no oscurece el lienzo ni manda `V`
  y el lienzo muerto `#evf` se sustituye por un rótulo «visor: no emulado» (se leía como «visor negro»).
  El oscurecido anterior «simulaba» el visor y tapaba el fotograma del invitado (defecto del intento
  rechazado). `tests/test_gui_harness.py::test_sensor_de_ojo_no_se_simula_en_el_anfitrion` lo fija.

```
.venv/bin/python -m pytest tests/test_g22_evf_abi.py tests/test_g22_evf_replay.py -q   # 14 passed
# antes del cambio (mismo árbol, ficheros de HEAD): 2 failed + 8 errors, y los 4 tests de ABI ya verdes
.venv/bin/python -m pytest tests/test_gui_harness.py tests/test_g22_visor_contract.py -q # 52 passed, 10 skipped
```

Prueba de ablación y de la revisión independiente (dobles del shim, sin VM, `tests/test_g22_evf_replay.py`,
14 casos): con `EVFNATIVE` ausente/`0`/`""`/`10` el conductor da `lecturas=0, ordenes=0` y **cero**
comprobaciones de legibilidad; con `1` da `lecturas=1, ordenes=1` y **ninguna** llamada a `nextsym` (no se
resuelven accesores). D1: una orden distinta (`0x3100/0x75fa`) da `lecturas=1, ordenes=0`. D2:
`V` imprime `diag=off EVFNATIVE=(sin variable) … lecturas=0` apagado y `diag=on EVFNATIVE=1 … lecturas=1`
encendido. D3: la cabecera no contiene `GetCategoryId`/`GetMessageId`/`nextsym` fuera de los comentarios.
Un mensaje con `0x3400`/`0x200b` en las palabras 0/1 (el esquema rechazado) **no** se acepta; con la forma
real (cuerpo en 0) sí. Tras observar, el cuerpo se desmapea y `evf_informa()` sigue funcionando: no queda
ningún puntero guardado.

### 8.4 Guion de la comprobación en QEMU (la hace el medidor; aquí no se arranca QEMU)

1. Arrancar el arnés como siempre (`scripts/gui/harness/run.py …`), con `SHIMENV` **sin** `EVFNATIVE`.
2. Por `/linea` enviar `V` y `V 0|1`: la traza debe ser `VISOR: diag=off EVFNATIVE=(sin variable)
   lecturas=0 ordenes=0 …` en los dos casos (sin `EVFNATIVE=1` no se lee) y **no** debe aparecer ninguna
   orden nueva en el invitado. Con `EVFNATIVE=1` la misma línea debe decir `diag=on EVFNATIVE=1` y los
   contadores reales: así la ablación se distingue del encendido sin órdenes.
3. Reiniciar con `SHIMENV='… EVFNATIVE=1'`: `V 0|1` debe seguir **sin conmutar** (la traza lo dice) y solo
   debe aparecer `VISOR: orden nativa cat=0x3400 id=0x200b` si el **firmware** emite la orden por sí mismo
   (p. ej. cambiando el ajuste `model/DISPLAY` `0x1200600b` a 2/3 desde el menú).
4. Fotograma del invitado: debe seguir llegando (`/foto` o el lienzo) y **no** debe oscurecerse al pulsar
   «Ojo en el visor» (el botón está deshabilitado).

Qué **no** demuestra ese guion: que el visor muestre imagen (sigue sin emularse), ni que la orden llegue al
VDF, ni la semántica de `0x59000e`; solo que el control no inventa, que la ablación funciona y que la
traza `VISOR` sale únicamente cuando el firmware emite la orden.

## 9. Intento 2 (misma tanda): la vía nativa del productor y el mango que falta

Encargo: cerrar la fila 14 **sin sintetizar** el `ObjMsg`, llamando a la función con la que el firmware
conmuta. Se ha mapeado la vía completa en bytes (mismo convenio: VA = desplazamiento, Thumb sin bit 0) y
el resultado es **NO emulado**: falta el mango del `ModelDisplay` vivo. Lo que sigue es lo verificado.

### 9.1 La vía nativa, en bytes

| Pieza | Dir. | Bytes | Qué fija |
|---|---|---|---|
| acción `0x3d` de `ModelDisplay` | `0x521250` | `r4=r0`; `bl 0x13200a` (`ldr r0,[r0,#0x14]` + cola a `0xdbd1c`); `ldr r1,[pc]` = **`0x1200600b`** (literal en `0x521328`); `bl 0xe5b20` (`movs r2,#1` + cola a `0xe2890`, búsqueda del ajuste); `bl 0xe5b18` (`ldr r0,[r0,#0xc]`, valor) | firma **`void f(ModelDisplay *this)`** (solo r0): lee el ajuste y decide |
| decisiones | `0x521250` | 1 → `0x5212be`; 2 → `0x5212e4`; 3 → `0x5212a2`; otro → `0x521302` | 1 panel, 2 visor, 3 automático **no conmuta** (solo registra) |
| rama visor | `0x5212e4` | log; `0x5235b4(this,1)`; `0x52366c(this,2)` | el firmware emite el par |
| rama panel | `0x5212be` | log; `0x52366c(this,1)`; `0x5235b4(this,0)` | idem al revés |
| `0x5235b4(this,v)` | `0x5235b4` | `ParamList` con `0x2010 = (v==1)` y `0x5224cc(this, 0x3400, 0x200b, …)` | construye y envía el `ObjMsg` 0x200b |
| `0x52366c(this,v)` | `0x52366c` | `v` 1→1, 2→2, resto→0; `ParamList` con `0x2003` y `0x5224cc(this, 0x3400, 0x201e, …)` | `ObjMsg` 0x201e |
| `0x5224cc` (entrega) | `0x5224cc` | resuelve el destino por **categoría** (`0x42067c(3)` → `0x2001`); `this` solo entra en los `log` | el envío **no** depende de la instancia |
| fábrica | `ModelDisplayToInstance` `0x51d834` | `mov.w r0,#0x20c` + `operator new` + `bl 0x51d80c` (ctor) + `str r5,[r4,#0x20]` | **asigna uno nuevo de 0x20c**: no es un singleton |

### 9.2 Qué falta, demostrado con bytes (por eso no se emite)

1. **Mango del modelo vivo.** `ModelManager` solo exporta `acquireStatus`/`releaseStatus`/`checkStatus`/
   `pushEvent` (sin *getter* de modelos); `ModelDisplayToInstance` **solo** la nombra `libObj` y la fábrica
   siempre construye un objeto nuevo; el `model_create` del shim (`libObj+0x7eb9e8`) solo *pide* la
   creación al manager y no devuelve el puntero. Llamar a la acción con una instancia de la fábrica usaría
   una copia con el ajuste por defecto (1 = panel), no el modelo vivo.
2. **Escritura del ajuste por API.** El lector es `[param+0xc]` (`0xe5b18`); el único `SetValue` exportado
   (`MWF::ParamStd_Template<unsigned, (MWF::Param::Type)8>::SetValue` en `libMWF` `0x23aba`:
   `push; str r1,[r0]; pop`) escribe **`[param+0]`** → no son la misma pareja; no hay `ParamBase::Set*`
   exportado en `libObj` ni en `libMWF`; el `zset` que ya usa el shim (`libObj+0x4a5836`) es de otra clase
   (`[this+4]`, `[this+8]`, virtual `vtable+0x14`). Sin el `Param*` del modelo vivo y su tipo real, escribir
   el ajuste queda **NO_VERIFICADO**.
3. Aunque el firmware emita la orden, **el visor no mostraría imagen**: el servicio `0x59000e` sigue
   respondiendo ceros (§4.2). Cerrar la fila exige las dos cosas, no solo la traza.

### 9.3 Sonda añadida (sin emisión) y guion para el medidor

`sonyshim.c` registra ahora, en el envoltorio de `dlsym`, la línea
`VISOR: el firmware pide ModelDisplayToInstance por dlsym -> %p`. No cambia ninguna resolución: solo dice si
el firmware obtiene la fábrica por esa vía (como hace con `<Vista>ToInstance`).

1. Arnés normal (sin `EVFNATIVE`, sin variables nuevas), perfil de siempre, arranque + «O view/ROOT» +
   abrir el menú. Buscar en el log `VISOR: el firmware pide ModelDisplayToInstance` (y, si hay `DLSYMLOG=1`,
   la línea `dlsym(ModelDisplayToInstance)`).
2. **Si no aparece**: el modelo no se resuelve por `dlsym`; el mango hay que sacarlo de la tabla interna del
   `ModelManager` (`[pViewManager+0x18]`) y eso es un cambio aparte, con su propia medida.
3. **Si aparece**: anotar el puntero; el siguiente cambio (fuera de esta tanda) captura ese valor y llama a
   `0x521250(inst)`. Entonces la comprobación es: `IMCMDLOG=1` debe registrar `IssueCommandAsync cat=0x3400
   id=0x200b` con `ra=libObj+0x…` del emisor nativo, y `V 0`/`V 1` solo deben informar. El fotograma del
   invitado **no** debe cambiar de monitor a visor (el VDF sigue en ceros): lo medible es la traza y el
   estado del modelo, no la imagen.

Qué **no** demuestra este intento: que la orden llegue al VDF, que el visor pinte, ni que el ajuste se
escriba por API. La fila 14 sigue **NO** con el límite localizado en §9.2.
