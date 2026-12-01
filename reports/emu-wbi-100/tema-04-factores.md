# Tema 04 — Factores de apagado: tabla completa y quién los emite

| | |
|---|---|
| Caso | EMU-WBI-100 / CAM-418 (emulador G22 bajo QEMU) |
| Fecha | 2026-12-01 |
| Estado | Tabla y acciones **cerradas en bytes**; emisor del 29 acotado a «otro módulo»; texto de interfaz **sin cerrar** |
| Fuentes | `analysis/camera-extract/usr/lib/libObj.so` (17 436 172 B, sha256 `8e8a937a…d05b6a`), `analysis/camera-extract/usr/kmod/upm.ko` (125 096 B, sha256 `6072d9e5…ceca6b`), `analysis/camera-dumps/20261130-419-reflash/lectura/0001-203730/bt.txt`, `analysis/camera-dumps/mem-20261020-log/log.txt` |
| Tabla derivada | `analysis/emu-wbi-100/factores_apagado.json` (36 factores) |
| Verificador | `tests/test_emu_wbi_04_factores.py` (6 pruebas, sin QEMU) |

## 1. Lo que queda resuelto

1. **Tabla real, no por orden** (`VERIFICADO EN BYTES`): `libObj.so` lleva **dos copias** de una tabla de
   36 entradas de 12 B en `.data.rel.ro` (fichero `0xfcc1a0` y `0xfcc350`; VA `0xfd41a0` y `0xfd4350`),
   con el layout `[u32 id][u32 índice][u32 ptr a nombre]`. Los ids son **5..41 salvo el 14**.
2. **19 = `OFF_BY_BOX_THERMAL`** y **29 = `OFF_BY_MEDIA_THERMAL`** (`VERIFICADO EN BYTES`): la inferencia
   por orden del informe §6c queda cerrada, y el `0x1d` de CAM-418 **tiene nombre**.
3. **`upm.ko` no emite el 29** (`VERIFICADO EN BYTES`): sus 12 funciones emisoras internas piden 8, 15, 16, 17, 19,
   23 o 32 (los dos caminos de API pública reenvían el id del llamante). El `0x1d` entra desde fuera.
4. **Corrección a §6c/CAM-418**: el `0x1d` que `k_upm_off_factor_handler_res` escribe es un **argumento del
   mensaje `UPM_CMD_ON`** (`0x92015a`, campos 0x1d y 0x1f) hacia otro módulo, **no** un `add_off_factor`.
   La línea `EV OFF add_off_factor: 0x1d` la produce `add_off_factor()` al recibir un
   `UPM_CMD_OFF_FACTOR` con id 29, y sólo pudo venir del bloque aceptado en el handler de `inact_app`.
5. **Prioridad = id mayor** (`a_is_stronger_off_factor(a,b) = a > b`, `VERIFICADO EN BYTES`) y **frío si el
   tipo es 28** → `SUS_ERROR` y sello descartado; **templado si 27** → camino de suspensión.
6. **Ids vistos en capturas reales** (`MEDIDO`): 7 (×3), 8 (×2), 19 (×8), 29 (×4) y 39 (×1). Además el log
   del kernel del 20-10 trae `[M_ROOT] setCautionOffFactor() OffFactor : OFF_BY_APO1`, es decir la
   interfaz nombra el factor con esta misma tabla.

## 2. La tabla (id → nombre → offset)

`VERIFICADO EN BYTES`. El puntero apunta a la **cola** del literal (el nombre sin prefijo), p. ej.
`0xd40885` = `OFF_BY_UNKNOWN` dentro de `0xd4084e` = `"[M_ROOT] testSetCautionOffFactor() Not Set OffFactor : OFF_BY_UNKNOWN"`.

| idx | id | hex | nombre | offset del nombre |
|---:|---:|---|---|---|
| 0 | 5 | 0x05 | OFF_BY_UNKNOWN | 0xd40885 |
| 1 | 6 | 0x06 | OFF_BY_NOTHING | 0xd408cb |
| 2 | 15 | 0x0f | OFF_BY_BATT_THERMAL | 0xd40aeb |
| 3 | 16 | 0x10 | OFF_BY_BATT_INVALID | 0xd40b2e |
| 4 | 17 | 0x11 | OFF_BY_AC_INVALID | 0xd40b71 |
| 5 | 18 | 0x12 | OFF_BY_IM_THERMAL | 0xd40bb2 |
| **6** | **19** | **0x13** | **OFF_BY_BOX_THERMAL** | 0xd40bf3 |
| 7 | 20 | 0x14 | OFF_BY_SALVAGE | 0xd40c35 |
| 8 | 21 | 0x15 | OFF_BY_MECH_ERR | 0xd40c73 |
| 9 | 22 | 0x16 | OFF_BY_FACTORY | 0xd3edc9 |
| 10 | 23 | 0x17 | OFF_BY_BATT_END | 0xd40cb2 |
| 11 | 24 | 0x18 | OFF_BY_BATT_END_FAKE | 0xd40cf1 |
| 12 | 25 | 0x19 | OFF_BY_LENS_ERR | 0xd40d35 |
| 13 | 12 | 0x0c | OFF_BY_SETTING_RESET | 0xd40a62 |
| 14 | 7 | 0x07 | OFF_BY_KEY | 0xd40911 |
| 15 | 11 | 0x0b | OFF_BY_LANC | 0xd40a1f |
| 16 | 13 | 0x0d | OFF_BY_UPDATE | 0xd40aae |
| 17 | 8 | 0x08 | OFF_BY_APO1 | 0xd40953 |
| 18 | 9 | 0x09 | OFF_BY_APO2 | 0xd40996 |
| 19 | 10 | 0x0a | OFF_BY_CEC_STB | 0xd409d9 |
| **20** | **29** | **0x1d** | **OFF_BY_MEDIA_THERMAL** | 0xd40d7c |
| 21 | 30 | 0x1e | OFF_BY_SYSTEM_ERR | 0xd40dc8 |
| 22 | 31 | 0x1f | OFF_BY_BATT_DEAD | 0xd40e09 |
| 23 | 32 | 0x20 | OFF_BY_BATT_OVERCURRENT | 0xd40e49 |
| 24 | 33 | 0x21 | OFF_BY_5060_CHANGE | 0xd40e98 |
| 25 | 34 | 0x22 | OFF_BY_CHARGE_MOTOR_THERMAL | 0xd40eda |
| 26 | 26 | 0x1a | OFF_BY_USBJ_POWER_TACT | 0xd3edd8 |
| 27 | 27 | 0x1b | OFF_BY_USBJ_POWER_SLIDE | 0xd3edef |
| 28 | 28 | 0x1c | OFF_BY_USBJ_PLAY | 0xd3ee07 |
| 29 | 35 | 0x23 | OFF_BY_USBJ | 0xd3ee18 |
| 30 | 36 | 0x24 | OFF_BY_PCAPP_VIA_JET | 0xd3ee24 |
| 31 | 37 | 0x25 | OFF_BY_PCAPP_VIA_WIFI | 0xd3ee39 |
| 32 | 38 | 0x26 | OFF_BY_PCAPP_VIA_USB | 0xd3ee4f |
| 33 | 39 | 0x27 | OFF_BY_BIS | 0xd3ee64 |
| 34 | 40 | 0x28 | OFF_BY_UM | 0xd3ee6f |
| 35 | 41 | 0x29 | OFF_BY_DVMODE_CHANGE | 0xd3ee79 |

Notas de lectura:

- El **orden del enumerado no es el de los literales**: los 11 últimos nombres (26..41 y 22) están en un
  bloque aparte (`0xd3edc9..0xd3ee79`) porque su forma de log es `[M_ROOT] setCautionOffFactor() OffFactor : %s`
  (`0xd3ee8e`) y se imprimen con la tabla, no con un literal por caso.
- **Hueco 14**: no hay entrada; `0..4` tampoco existen. `VERIFICADO EN BYTES`.
- Los 25 ids con literal propio (`0xd4084e..0xd40ecb`) son los que el binario tiene como plantilla de
  `testSetCautionOffFactor()`; 11 ids (22, 26-28, 35-41) no la tienen.

## 3. Mensaje → factor → acción

### 3.1 El mensaje

`upm.ko` despacha por id de mensaje osal (tabla `{id, handler}` en `.rodata`, VA `0x2c..0x2a4`, con
reubicaciones `R_ARM_ABS32` por entrada) y tiene una segunda tabla `{id, offset de nombre}` para el
`dump`. Los ids relevantes (`VERIFICADO EN BYTES`):

| id osal | nombre | quién lo manda | efecto en `upm` |
|---|---|---|---|
| `0x920141` | `UPM_CMD_OFF_FACTOR` | las 12 funciones emisoras internas y las 2 API públicas | `add_off_factor()`: encola, pone tipo, log `EV OFF add_off_factor: 0x%x` |
| `0x920142` | `UPM_CMD_OFF_FACTOR_CANCEL` | quien cancela | `del_off_factor()` |
| `0x920144` | `UPM_CMD_OFF_CMP` | app | fin del apagado ordenado |
| `0x920146` | `UPM_CMD_OFF_CANCEL_CMP` | app | cancelación completada |
| `0x92014a` | `UPM_CMD_INPUT_INVALID_CMP` | im | `k_upm_snd_hcrn_ura()`, estado `0x13` |
| `0x92015b` | `UPM_CMD_ON_CMP` | im | si el campo «check» vale `0x920169` → estado `0x51` y `UPM_CMD_ON` a `0x920168` con `(0x1d, 0x1f)` |
| `0x92016d` | `UPM_CMD_CHECK_OFF_FACTOR` | im/`libObj` | `get_max_off_factor()`, copia, log `go inact_app(active) by check: 0x%x`, `UPM_CMD_OFF` |
| `0x92015a` | `UPM_CMD_ON` | `upm` | notificación de encendido |

El cuerpo del `UPM_CMD_OFF_FACTOR` es `{0x920141, factor, tipo, razón}`: tipo **27** (templado),
**28** (frío) o **26** (sólo APO, `add_off_factor` lo degrada a 27); razón **0x21 (33)** en todos los casos
observados.

### 3.2 Los emisores (`VERIFICADO EN BYTES`, `upm.ko`)

| factor | función | sitio | bytes |
|---|---|---|---|
| 8 APO1 | `k_upm_mss_apo_cb` | `0xaaa8` (+0xc8) | `mov r2,#8` → `[msg+4]`; tipo 26, razón 33 |
| 15 BATT_THERMAL | `k_upm_apicb_heat_alert_self_get` | `0x6c8` (+0x1a8) | sólo si `dev[+8]==5` y `dev[+4]==0` |
| 19 BOX_THERMAL | `k_upm_apicb_heat_alert_self_get` | `0x73c` (+0x21c) | sólo si `dev[+8]==5` y `dev[+4]==1`; tipo 28 |
| 16 BATT_INVALID | `upm_seq_battery_type` | `0x143c`, `0x14d8` | `mov r2,#0x10`; tipo 28 |
| 16 BATT_INVALID | `upm_seq_battery_authentication` | `0x17a4`, `0x18d4`, `0x1a04` | idem |
| 17 AC_INVALID | `upm_calc_acv_alert` | `0x4c2c`, `0x4d3c` | `mov r2,#0x11`; tipo 28 |
| 23 BATT_END | `upm_calc_battery_unreg_end` | `0x45a8`, `0x45e4` | `mov r2,#0x17`; tipo 28 |
| 23 BATT_END | `upm_calc_battery_ib_end` | `0x4950`, `0x498c` | idem |
| 23 BATT_END | `upm_calc_battery_dslr_end` | `0x4abc` | idem |
| 23 BATT_END | `upm_calc_ul_safe_batt_end1/2/3` | `0x5714`/`0x57f4`, `0x5a10`/`0x5af0`, `0x5d0c`/`0x5dec` | idem |
| 32 BATT_OVERCURRENT | `upm_calc_over_current` | `0x54f8` | `stm r3,{r0,r2}` con `r2=#0x20` |
| cualquiera | `k_upm_set_off_factor_public` | `0xe8b4` (+0x8c) | reenvía el id del llamante |
| cualquiera | `upm_senser_set_off_factor` | `0x12994` (+0xf4) | reenvía el id del llamante |

Los nueve handlers (`_active`, `_res`, `_sus`, `_inactive`, `_inacting_im`, `_inacting_app2`, `_init`,
`_acting_app`, `_inacting_app`) cargan `0x920141` pero **no construyen** peticiones: sólo comparan y reenvían.

**El 29 no sale de aquí** (`VERIFICADO EN BYTES` + `tests/…04_factores.py::test_upm_no_emite_el_factor_29`):
el barrido de los 33 sitios que cargan `0x920141` no encuentra ningún `mov`+`str [msg+4]` con `0x1d`. Encaja
con que exista la API pública para otros módulos (el `29` se llama `MEDIA_THERMAL`: tarjeta/medio). Falta
identificar el módulo llamante (`INFERENCIA`: `im`/`libObj` por la vía de temperatura de medio de `M_MEDIA`,
ver §5 y §9).

### 3.3 La secuencia de CAM-418, reconstruida

`MEDIDO` en `analysis/camera-dumps/20261130-419-reflash/lectura/0001-203730/bt.txt`:

```
:214  1: 92 M  EV OFF IM_RES_CMP -> ACT_ALL
:229  2: 92 M  EV OFF add_off_factor: 0x13        <- 19 BOX_THERMAL (k_upm_apicb_heat_alert_self_get)
:232  2: 92 M  EV OFF ON_CMP -> APP_ON, go active(res)
:233  2: 92 M  EV OFF SET_TIMEOUT: sec:0x0
:234  2: 92 M  EV OFF go inact_app(active) by check: 0x1   <- UPM_CMD_CHECK_OFF_FACTOR aceptado
:334  3: 92 M  EV OFF add_off_factor: 0x1d        <- 29 MEDIA_THERMAL (peticion externa, más fuerte: 29>19)
:335  3: 92 M  EV OFF setting SUS_ERROR           <- el tipo de la peticion aceptada es 28 (frío)
```

Es decir: la cámara arrancó el apagado con el factor **19** (térmico de caja, «check 0x1»), y **antes** de
que la máquina llegara a suspender le entró una petición con **29**, que por ser mayor tomó el relevo
(`a_is_stronger_off_factor`) y, al traer tipo 28, forzó el apagado **frío** con `SUS_ERROR`: el sello se
descarta. Esto explica por qué el aviso de la pantalla fue el de calor (19) y el apagado el de 29.

## 4. Qué hace `upm` con cada factor

`VERIFICADO EN BYTES` (base del bloque de estado: `.data` `+0x608`, justo tras `g_bf`; se carga con el
literal `0x608`):

- `add_off_factor(msg)` (`0xe930`): si `[base+0x44] != 0` → **tipo = 28**; si no, y el tipo no es 27 ni 28 →
  **27**. Encola un nodo de 24 B en la lista de `base+0x24` (dedup por id con `is_same_off_factor`) y
  registra `EV OFF add_off_factor: 0x<id>` (formato `0x13f63` + `add_off_factor: ` `0x13f71`).
- `a_is_stronger_off_factor(a,b)` (`0xe784`, 0x1c B): `a > b`, comparación numérica pura.
- `get_max_off_factor()` (`0xe7a0`): recorre la lista y devuelve el nodo de id mayor.
- `is_APO_off_factor(id)` (`0xf3e0`): `id ∈ {8,9}`. `is_same_off_factor(a,b)` (`0xf400`): iguales, o
  (`a ∈ {7,8,9}` y `b ∈ {8,9}`), o `b == 7`. `del_off_factor`/`del_all_off_factor` liberan nodos.
- Los cuatro handlers de inactividad (`_inactive` `0xfd7c`, `_inacting_im` `0xff74`, `_inacting_app2`
  `0x10174`, `_inacting_app` `0x109b4`): al aceptar una petición más fuerte copian sus 16 B a `base+0x14`
  y, si `[base+0x1c] == 0x1c` (tipo 28), llaman a `k_upm_set_sus_error()` (`0xf390`) → log
  `EV OFF setting SUS_ERROR` y **escritura de 1** en `[[base+0x4c] + 0xc0000000]` (registro mapeado).
- `_active` (`0xefb4`): con `UPM_CMD_OFF_FACTOR` hace `add_off_factor` y pasa a estado `0x11`; si el id es
  **39 (BIS)** antes hace `msleep(2000)` y `ssboot_optimizer_stop_profiling()`. Con
  `UPM_CMD_CHECK_OFF_FACTOR`: `get_max_off_factor`, copia, estado `0x11`, log `by check: 0x<base[8]>`.
- **Frío frente a templado** (lo que decide si el sello sobrevive): sólo el tipo. 27 mantiene el camino de
  suspensión (el `BACKUP`/sello se retiene); 28 pone el pestillo de `SUS_ERROR` y el apagado es frío, así que
  la WBI no se escribe. `MEDIDO` en cámara (bt.txt): tras el 19 no hubo apagado inmediato —la sesión siguió
  hasta el 29 (`:334`)— y con el 29 (tipo 28) llegó `setting SUS_ERROR` y el apagado (`:335`). `INFERENCIA`
  para el mecanismo exacto por el que el sello se descarta (fuera de este tema).

## 5. La interfaz: qué texto y con qué condición

- **Quién recibe el factor**: `M_ROOT::setCautionOffFactor()` (`libObj.so`) nombra el factor con esta misma
  tabla (`%s` en `0xd3ee8e`). `MEDIDO`: `analysis/camera-dumps/mem-20261020-log/log.txt:400`
  → `[M_ROOT] setCautionOffFactor() OffFactor : OFF_BY_APO1`, en la misma captura en que `upm` registra
  `add_off_factor: 0x8` (`log.txt:5141`). Con eso, **8 = APO1 queda también medido en cámara**, no sólo en
  bytes.
- **Condición del aviso**: el literal de cada factor en `testSetCautionOffFactor()` dice si el aviso se
  puso o no: `Not Set OffFactor : OFF_BY_X` frente a `OffFactor : OFF_BY_X`.
  - **No ponen aviso** (12): 5, 6, 7, 8, 9, 10, 11, 12, 13, **29**, 30, 33 (`VERIFICADO EN BYTES` del literal).
  - **Sí ponen aviso** (13): 15, 16, 17, 18, **19**, 20, 21, 23, 24, 25, 31, 32, 34.
  - Sin literal de test (11): 22, 26-28, 35-41.
  `INFERENCIA` (fuerte, por la redacción y por el uso de la misma tabla): la marca «Not Set» es el resultado
  de `setCautionOffFactor` para ese factor. Encaja con lo visto: la cámara pintó el aviso de calor con 19 y
  el apagado por 29 no añadió ningún aviso nuevo.
- **Cadena hasta el texto**: `libObj` → `SvcCautionIF::SetFactor` (cuerpo `0x10a644`, PLT `0xe1004`) →
  motor de avisos (`[CAUTION_ENGINE] … factorId = 0x%04x: status = 0x%x`, `0xbcbabc`) →
  `CautionRsrcMgrIF::GetResource(cautionType, cautionId)` (símbolo exportado; su nombre está en `.dynstr`
  `0x1c0a7`) → tabla `cautionId → rsrcId` de
  `CautionRsrcConfig.so` (`m_caution2RsrcIdTbl_*`, por subtipo de UI) → **texto** en `string_<idioma>.uxc`.
  `ModelCautionConfig.so` del A6000 trae sus tablas **vacías** (`.data` de 4 B, `m_cautionTbl` a cero), así
  que el mapeo factor→aviso no está en la config del modelo.
- **El texto literal no está en el extract** (no hay ningún `.uxc` en `analysis/camera-extract`): lo que se
  vio en pantalla («calentamiento», `MEDIDO` en cámara por el orquestador, informe §6c) no se puede
  re-verificar aquí. Criterio de cierre en §9.

## 6. Tabla derivada

`analysis/emu-wbi-100/factores_apagado.json` (12,7 kB): sha256 de los dos binarios, layout y copias de la
tabla, acciones comunes (tipo 27/28, prioridad, `SUS_ERROR`), y por factor: `id`, `id_hex`, `nombre`,
`indice_tabla`, `offset_nombre`, `caution_ui` (`si`/`no`/`null`), `emisor[]` con función+sitio+evidencia y
`medido_en_capturas[]`.

Cómo lo usan el emulador y la auditoría:

- **Auditoría WBI** (`scripts/wbi/audita_wbi.py`): clasificar las líneas `EV OFF add_off_factor: 0x…` y
  `OffFactor : OFF_BY_…` del boottime y del log del kernel, y marcar si la sesión acabó en frío. Diff en §7.
- **Emulador**: la tabla sirve para *nombrar* lo que ya emite el `upm.ko` real (no se modela nada nuevo) y
  para que un futuro test compare la secuencia de factores de la cámara con la del arnés.

## 7. Diff propuesto para `scripts/wbi/audita_wbi.py`

Motivo: que la auditoría diga **qué factor** cerró la sesión y si fue frío, en vez de sólo buscar
`OFF_BY_BIS`; no cambia ninguna comprobación existente.

```diff
--- a/scripts/wbi/audita_wbi.py
+++ b/scripts/wbi/audita_wbi.py
@@ -689,6 +689,27 @@ def lee_volcado(p: Path) -> bytes:
     return p.read_bytes()
 
 
+FACTORES_APAGADO = Path(__file__).resolve().parents[1] / "analysis/emu-wbi-100/factores_apagado.json"
+
+
+def factores_apagado(log: bytes) -> dict:
+    """Factores de apagado vistos en la sesión, con su nombre (tema 4 de EMU-WBI-100).
+
+    Reconoce las dos trazas reales: la de `upm.ko` (`EV OFF add_off_factor: 0x..`) y la de `libObj.so`
+    (`[M_ROOT] setCautionOffFactor() OffFactor : OFF_BY_..`), y marca el apagado frío (`setting SUS_ERROR`).
+    """
+    tabla = {}
+    if FACTORES_APAGADO.exists():
+        doc = json.loads(FACTORES_APAGADO.read_text(encoding="utf-8"))
+        tabla = {f["id"]: f for f in doc["factores"]}
+    por_id, por_nombre, frio = [], [], False
+    for m in re.finditer(rb"EV OFF add_off_factor: 0x([0-9a-fA-F]+)", log):
+        i = int(m.group(1), 16)
+        por_id.append({"id": i, "nombre": tabla.get(i, {}).get("nombre")})
+    for m in re.finditer(rb"OffFactor : (OFF_BY_[A-Z_0-9]+)", log):
+        por_nombre.append(m.group(1).decode())
+    frio = b"EV OFF setting SUS_ERROR" in log
+    return {"por_id": por_id, "por_nombre": por_nombre, "frio": frio,
+            "aviso_ui": [x for x in por_id if (tabla.get(x["id"], {}) or {}).get("caution_ui") == "si"]}
+
+
 def audita(origen: Path, volcado: Path | None = None) -> dict:
@@ -717,6 +738,7 @@ def audita(origen: Path, volcado: Path | None = None) -> dict:
                 "printk": printk(r), "liro": liro(r, ZonaModulos(r, pgd)),
+                "factores_apagado": factores_apagado(log),
                 "contexto_cpu": {n: hex(v) for n, v in contexto_cpu(r).items()},
```

(`log` es la zona del boottime que ya lee `audita()` en `0x83400000`; `re` y `json` ya están importados en
el módulo. El orden de `por_id` es el del buffer, que es suficiente para comparar secuencias.)

## 8. Tests

`tests/test_emu_wbi_04_factores.py` (`6 passed` en `.venv/bin/python -m pytest`), sin QEMU y sin tocar la
cámara:

1. `test_tabla_libobj_coincide_con_json` — lee **las dos copias** de la tabla del binario, exige que digan lo
   mismo (36 entradas, ids `5..41` menos el 14, segundo campo `0..35`) y que coincidan con el JSON.
2. `test_19_y_29_leidos_de_bytes` — `0x13 → OFF_BY_BOX_THERMAL`, `0x1d → OFF_BY_MEDIA_THERMAL`, 14 ausente.
3. `test_aviso_de_interfaz_segun_el_literal` — la marca `Not Set`/`OffFactor` de los 25 literales, id a id,
   contra `caution_ui`; 19 aviso sí, 29 no.
4. `test_upm_no_emite_el_factor_29` — barrido laxo de los 33 sitios de `0x920141` en `upm.ko`: aparecen
   {8,15,16,17,19,23,32} y **no** 0x1d.
5. `test_sus_error_solo_con_tipo_28` — las 4 llamadas a `k_upm_set_sus_error` van precedidas de
   `ldr r3,[r5,#0x1c]` + `cmp r3,#0x1c`.
6. `test_firmas_de_los_handlers` — las direcciones de los símbolos que sostiene el informe.

Los dos binarios se validan por sha256: si cambian, el test falla en vez de mentir.

## 9. Límites y lo que queda abierto

**Límites de este informe**

- Todo es estático; no se ha arrancado QEMU (la máquina estaba por debajo de 2 500 MB libres) ni se ha tocado
  la cámara.
- No se ha localizado el conmutador de `M_ROOT` que decide *qué aviso* pinta cada factor: en este
  `libObj.so` **ninguna** de esas cadenas `[M_ROOT] …` (ni siquiera `setCautionOffFactor() OffFactor : %s`,
  que sí se ve en el log de la cámara) tiene referencia absoluta en el fichero — ni pool en `.text` con
  `R_ARM_RELATIVE`, ni `movw/movt`, ni puntero en `.rodata`/`.data.rel.ro`. `HIPÓTESIS`: base + offset
  resuelto en ejecución. Por eso la columna «pone aviso» es `INFERENCIA` a partir de los literales.
- El texto del aviso depende de `string_<idioma>.uxc`, que no está en el extract.

**Abierto (con criterio de cierre)**

| # | Qué falta | Criterio de cierre |
|---|---|---|
| A | Quién pide `UPM_CMD_OFF_FACTOR` con **29** (y con 7, 13, 18, 30, 31, 33, 34, 41) | `break`/watchpoint en `add_off_factor` (`upm.ko+0xe930`) en el arnés, o traza del mensaje `0x920141` en `osal_snd_msg`: identificar el emisor y con qué condición; luego, si toca, modelarlo |
| B | Conmutador factor→aviso de `M_ROOT` y texto exacto del aviso de calor | watchpoint en la tabla `0xfd41a0` (VA) en el emulador para sacar el PC que la lee, y extraer el `rsrcId` con `CautionRsrcConfig` + `string_spanish.uxc` de `nflasha` |
| C | Qué marca `[base+0x44]` (fuerza tipo 28 = frío) | escribir 0/1 por SWD no es opción: localizar quién escribe `.data+0x64c` de `upm.ko` (o su origen en la WBI) y comprobar en el emulador que el valor cambia el tipo |
| D | Por qué el emulador no escribe las líneas `EV OFF` | `MEDIDO`-able en el emulador: `completa.py dmesg`/`vuelca` tras arrancar; si `upm` no llama a su logger `0xe42c`, ver quién consume el osal `0x8f013a` (tema 5/12) |

## 10. Evidencia y enlaces

- Tabla y nombres: `analysis/camera-extract/usr/lib/libObj.so` `0xfcc1a0`/`0xfcc350` (datos) y
  `0xd3edc9..0xd40eab` (nombres); `readelf -S` da `.data.rel.ro` VA `0xfd29d0` ↔ fichero `0xfca9d0`.
- Emisores y estados: `analysis/camera-extract/usr/kmod/upm.ko` con `.symtab` completo (`add_off_factor`,
  `a_is_stronger_off_factor`, `k_upm_set_sus_error`, `k_upm_apicb_heat_alert_self_get`, …).
- Capturas: `analysis/camera-dumps/20261130-419-reflash/lectura/0001-203730/bt.txt` (líneas 214, 229-234,
  334-335), `analysis/camera-dumps/mem-20261020-log/log.txt:400,5141`,
  `analysis/camera-dumps/20261128-paso1-captura/` (factor 0x27 = BIS).
- Informe central: [film-pb-1-wbi-escalera-emulada-20261129.md](../film-pb-1-wbi-escalera-emulada-20261129.md) §6c/§6d.
- Tabla derivada: [factores_apagado.json](../../analysis/emu-wbi-100/factores_apagado.json).
- Verificador: [test_emu_wbi_04_factores.py](../../tests/test_emu_wbi_04_factores.py).
