# Corrección de la matriz de fidelidad contra la auditoría independiente (10-12-2026)

**Qué es:** la respuesta fila a fila a [`auditoria-final-fidelidad-20261215.md`](auditoria-final-fidelidad-20261215.md)
—5 filas que no se sostenían (1, 6, 13, 14, 19) y las discrepancias D-1…D-15—. El encargo la fecha 15-12-2026;
el **reloj de la máquina al escribir esto es 2026-12-10 13:5x UTC**, así que este informe lleva la fecha del
reloj (D-10).

**Cómo se ha hecho:** abriendo **cada** ruta que cita la matriz y leyendo el valor que dice; repitiendo las
medidas que deciden (el verificador del CFW en las dos invocaciones, los JSON de las corridas, los logs de
QEMU, los `grep` sobre los documentos citados). **No se ha arrancado ningún QEMU** (no hacía falta para
ninguna fila), **no se ha tocado la cámara** y **no hay push**. Los `.bin` que no se versionan no se han
pedido: cuando una cifra depende de uno, se dice en la fila.

---

## 1. D-1 … D-15, una por una

| ID | Qué pedía la auditoría | Qué se ha hecho (con la ruta que lo prueba) |
|---|---|---|
| **D-1** | Fila 1: las dos rutas no existen; el `bt.txt` de la cámara **sí** trae `add_off_factor: 0x1d`; corregir con lo que prueba el frío en este repo y **no** afirmar que la cadena no tiene `0x1d` | Fila 1 reescrita: **dato real** = `analysis/camera-dumps/20261128-409-memclr/klog.txt:182` (`init (1)` en frío; `memclr` confirmado en `reports/film-pb-1-traspaso-escalera-camara-20261128.md:55`) y la cadena de la 4.19 `analysis/camera-dumps/20261130-419-reflash/lectura/0001-203730/bt.txt:334-335`, donde `add_off_factor: 0x1d` (= `OFF_BY_CEC_STB`, `reports/emu-wbi-100/tema-17-sensores.md` §2) va seguido de `setting SUS_ERROR`, en una captura de **reanudación**; el emulador no genera ese factor (`tema-17` §1.6). **No hay prueba de arranque frío**: `tests/emu/` no tiene `test_arranque_frio.py`; la única que usa `rtc-lost=on` es `tests/test_emu_wbi_10_relojes.py:284` y mide la palabra del reloj. Se quitó la afirmación falsa y el dump `20261130-420-instalacion` (no está en esta rama) |
| **D-2** | Fila 19 sin orden de solo lectura para la carga USB | Añadido **§8** a [`pedido-datos-camara-20261212.md`](pedido-datos-camara-20261212.md): qué se mide (corriente real con medidor USB, apagada vs encendida; los 3 B de `0x20002af9..0x20002afb` y los registros 4/5/6 del OZ8072 por sus sombras `0x20002b00..02`; `dmesg`/`ulog` del invitado), con qué (`A6K_WATCH_CALIDA`, sin gdbstub, D-43w) y qué cierra (si `0xc8c64` «`Off exit`» corta la carga al encender: fila 19 → `EXPLICADO`; si no, `DIFIERE`). La fila se queda en `NO_VERIFICADO` con la orden citada, que es lo que exige la regla de cierre |
| **D-3** | Fila 14: el artefacto citado da `s2req 0`/0 JPEG y §1 no pide la `ParamList` | Fila 14: se cita **`build/emu435/palanca2/serie.json`** (`s2req 1`, `n_jpegs 1`, `DCIM/10040101/DSC03047.JPG`) para «un pulso = una toma» y se marca **`build/emu435/ack753f-e/serie.json` como no válido** (`s2req 0`, `n_jpegs 0`, `fotos_antes 0`, `aviso.aviso_visto: true`, `vivo.negra: true`: se quedó en el aviso de fecha/hora). §1 del pedido reescrito: pide **los 62 ids** (`0x1200F001..0x1200F03E`), **cuál es el primero ausente** y el **contador de impactos** en `0x69A204`/`0x691A10`/`0x6922A8` |
| **D-4** | Fila 13: el artefacto citado contradice la fila | Fila 13: se cita **`build/emu435/palanca2/serie.json`** (`0x107020E=01`, puerta `0x67dbf0` armada, `s2req 1`, 1 JPEG, `apagado_limpio: true`) y el handshake `build/emu435/palanca2/vm/qemu.log:18-31`; se deja escrito **por qué** no vale `build/emu435/serie435q` (`n_jpegs 0`, `s2req 0`, `exp_ready 0`, `apagado_limpio: false`) y que el humo lo repite (`build/emu435/humo436/r1d/humo.json`, bloque `focus`) |
| **D-5** | Fila 6: `docs/capture-pipeline.md` no contiene el handshake | Fila 6: fuente real = `docs/capture/e26-r91-comparativa-informes-externos.md:86-89` (lado cámara) y medida = `build/emu435/serie-usb2/vm/qemu.log:81-94`, que reproduce la secuencia línea a línea (`S2REQ high` → `(3,0)` → `(3,2)` → `(3,10)` → `EXP_READY high` → `(3,11)` → `(3,3)` → `S2REQ low` → `READ_START high` → `(3,5)` → `(3,12)` → `READ_START low` → `EXP_READY low`) + `n_jpegs 1` en `build/emu435/serie-usb2/serie.json`. Se deja medido que `grep -c S2REQ docs/capture-pipeline.md` = **0** |
| **D-6** | La invocación del verificador que da 40/40 y por qué la corta da rojo | Está en la **cabecera de la matriz** y en §2 de este informe, con las dos invocaciones y los números medidos hoy |
| **D-7** | 8 filas sin ruta de la medida del emulador | Añadida a las ocho: fila 3 → `build/emu435/corte435d/corte.json` + `build/emu435/rec{20,45}/recuperacion.json`; 7 → `build/emu434/ae-m3/serie/clara.json`; 8 → `build/emu434/ae7/barrido/sonda.log:13`, `build/emu434/ae10/{barrido/sonda.log,vm/qemu.log}`, `build/emu434/ae2/re/decision_437b061c.txt`; 9 → `build/emu435/humo436/minss1/humo.json`; 12 → `build/emu435/humo-final/modo/barrido-232826.log:23` + `build/emu435/humo436/r1d/humo.json`; 18 → `scripts/emu/completa.py:463-465` + `tests/test_emu_wbi_10_relojes.py:200-205`; 19 → `build/emu435/usb2/instala.json` (y se declara que la carga no se modela); 20 → `build/emu435/humo436/{r1d,r2d,r3d}/humo.json` |
| **D-8** | El objetivo maestro sin fila en PENDIENTES | `AUD-FID-MATRIZ` ya existía (la añadió la auditoría) y **se actualiza a CORREGIDA** con lo que cambió, lo que queda abierto y su criterio de cierre; `docs/STATE.md` § «Auditoría final de la matriz de fidelidad» se actualiza con la corrección |
| **D-9** | `p5-scan.json` no existe | Corregido en `reports/rea-datos-pendientes-20261212.md` §5.4: se cita `scripts/rea_tanda20261212/p5_scan.py` (y se dice que no deja JSON versionado) |
| **D-10** | Fechas por delante del reloj | Nota de fechas en la cabecera de la matriz y de este informe (reloj `2026-12-10`; los nombres 12..15-12 se conservan) y en `knowledge/CURRENT.md`. No se renombra ningún fichero: los enlaces de otros informes apuntan a esos nombres |
| **D-11** | «11 estados» vs 2 | Fila 12 dice ahora que **la cifra depende de la corrida**: 11 en `build/emu435/humo-final/modo/barrido-232826.log:23`, 2 en `build/emu435/humo436/r1d/humo.json`; lo que se sostiene en las dos es «ningún `P`» |
| **D-12** | «1361 s» sin artefacto que lo respalde | Fila 4 cita la duración donde está (`reports/emu435-e1-corte-instalacion-20261209.md:53`, 1361,3 s; `Done` a 1421,3 s) y aclara que el `instala.jsonl` abarca **1657 s** porque incluye el sellado; `instala.json` no lleva duración y ya no se usa para eso |
| **D-13** | Fila 15: «un pulso = `S2REQ` 1» frente a dos pulsos en `m3` | Fila 15 dice ahora **dos pulsos**: `s2req 2`, `exp_ready 2`, **1 JPEG a los 4,0 s** (`jpegs DCIM/10040101/DSC03046.JPG: 4.0`), `tramas_1d: []`, medido en `build/emu435/autodisp/m3/serie.json` |
| **D-14** | `CURRENT.md` con 238 líneas | Reescrito a **127 líneas** sin perder el contexto operativo: los bloques por sesión pasan a una lista de cierres con su informe, la tabla E26 se comprime a 7 filas con sus enlaces y las dos rutas de historial que no están en la rama se marcan como tales |
| **D-15** | Regenerar los derivados reescribe ~488 líneas sin cambiar el contenido | Causa encontrada: las dos consultas ordenaban solo por `source_path, line_start` y hay varias relaciones con la misma línea de origen; SQLite las devuelve en orden no estable. Añadidos desempates deterministas en `scripts/knowledge/export_corrections.py` (`type, status, src_id, dst_id` y `type, status, dst_id`). Los derivados se regeneran en esta sesión y el diff deja de ser ruido |

---

## 2. El verificador del CFW (D-6): 40/40 con esta invocación

```
python3 scripts/gui/verifica_cfw428.py build/cfw435/final/firmware.tar build/cfw427/firmware.tar \
    --funciones film,exfine,fb,minss,nr,pp --reconstruye \
    --dat build/cfw435/final/package-4.35/firmware_packed.dat --json /tmp/v-full.json
```

**Resultado medido hoy (rc 0):** `todo_ok: true`, **40 comprobaciones booleanas de primer nivel, 0 falsas**,
`reconstruye.iguales: true` (33 ficheros de `/usr`), `reconstruye.distintos: []`, `dat.miembros: 106`,
`dat.igual_al_tar: true`, `dat.sha256 = 1aafcfbf5f0d19455db38bf1f5c44604be5c0a7f3a5ce72a42981e4455371709`,
`usr.ficheros: 685` y **0 claves distintas** frente a `build/cfw435/verifica-435.json` (74 claves) ⇒ el JSON
versionado se reproduce exacto.

**La corta da rojo (medido hoy, rc 1):**

```
python3 scripts/gui/verifica_cfw428.py build/cfw435/final/firmware.tar build/cfw427/firmware.tar \
    --json /tmp/v-corta.json
```

→ `todo_ok: false`, con `avcam.bytes_en_el_paquete: false` y `avcam.parches.fb = 158` (frente a 310); además
`avcam.cuevas_escritas.grano: false`. **Por qué:** el paquete lleva el gancho de Min.SS (`av-cam` VA
`0x437B0754` = `07 f0 b4 df`, cueva `0x43FB86C0…`) y la reconstrucción **por omisión no aplica**
`min_ss_patch` si `"minss"` no está en `FUNC` (ni escribe la cueva del grano si falta `"grano"`). Es decir:
**el paquete está bien y la verificación es fácil de ejecutar mal**. Los flags son los de
`build/cfw435/build435.py`; con ellos el verificador da 40/40 y sin ellos no.

---

## 3. Rutas comprobadas (las que deciden la matriz)

Todas abiertas en esta sesión; entre paréntesis, lo que dice cada una.

| Ruta | Estado / valor |
|---|---|
| `analysis/camera-dumps/20261128-409-memclr/klog.txt` | existe; `:182` = `init (1)` (frío real de la cámara) |
| `analysis/camera-dumps/20261130-419-reflash/lectura/0001-203730/bt.txt` | existe, 1624 líneas; `:334` `add_off_factor: 0x1d`, `:335` `setting SUS_ERROR` |
| `analysis/camera-dumps/20261130-420-instalacion/…` | **no existe en esta rama** (la citaba la fila 1 antes; retirada) |
| `tests/emu/test_arranque_frio.py` | **no existe** (ni en el repo canónico): se cita solo para decir que no hay prueba |
| `reports/evidence/desqueeze-auto-20261204/frio-klog.txt` | existe, 355 líneas; `:355` = `init (1)` |
| `reports/evidence/desqueeze-auto-20261204/{sesion_frio.py,arranque.json}` | existen (arnés del frío) |
| `build/emu435/serie-usb2/vm/qemu.log` | existe; `:81-94` = handshake CAIF completo `(3,0)…(3,12)` |
| `build/emu435/serie-usb2/serie.json` | existe; `n_jpegs: 1`, `s2req: 1` |
| `build/emu435/palanca2/serie.json` | existe; `0x107020E=01`, `s2req 1`, `n_jpegs 1`, `tramas_1d []`, `apagado_limpio true` |
| `build/emu435/palanca2/vm/qemu.log` | existe; `:18-31` = `S2REQ`/`EXP_READY`/`READ_START` |
| `build/emu435/serie435q/serie.json` | existe; `n_jpegs 0`, `s2req 0`, `exp_ready 0` ⇒ **contradice** la fila 13 (retirado) |
| `build/emu435/ack753f-e/serie.json` | existe; `s2req 0`, `n_jpegs 0`, `fotos_antes 0`, `aviso_visto true`, `vivo.negra true` ⇒ **no vale** para la fila 14 |
| `build/emu435/autodisp/m3/serie.json` | existe; `s2req 2`, `exp_ready 2`, 1 JPEG a 4,0 s, `armadas.* true`, `tramas_1d []` |
| `build/emu435/autodisp/a{3,5,7}/serie.json` | existen; `tramas_1d []` en las tres |
| `build/emu435/autodisp/backup-origen.bin` | existe; `107010E = 02` |
| `build/emu435/usb2/{instala.json,instala.jsonl,usb-1.log,klog.txt}` | existen; `usb: true`, `sellado: true`; `usb-1.log:9/30/31` = 4.34→4.35, `100 %`, `Done`; `klog.txt:1577` = `SSBI Create Completed!`; `instala.jsonl` de `t=172725,5` a `174382,5` = **1657 s** |
| `build/emu435/ruta109c/instala.json` | existe; `usb: true`, `sellado: true` |
| `build/emu435/corte435d/corte.json` | existe; `prof`/`0x800523a4` a 20 s y `prof`/`0x800523ac` a 45 s, sector 0 sin moverse |
| `build/emu435/rec20/recuperacion.json`, `…/rec45/…` | existen; sellan en **111,3 s** y **111,6 s** |
| `build/emu435/humo436/{r1d,r2d,r3d}/humo.json` | existen; los tres `ok: true`, `fallo_en: []`, 5 bloques |
| `build/emu435/humo436/minss1/humo.json` | existe; 6/6 (5601/5879/6647/4260/5879/6647, esperado = medido) |
| `build/emu435/humo-final/modo/barrido-232826.log` | existe; `:23` = «343 capturas, 11 estados del icono» |
| `build/emu435/humo-final/menu-fb/menu-fb.json` | existe; `ajuste.ok: false`, `menu.ocr` basura |
| `build/emu434/ae-m3/serie/clara.json` | existe; `pl_74 5601`, `pl_22 2824`, `ev100 9.494` |
| `build/emu434/aeiso/serie-arranques/{resultados.json,analisis.md}` | existen (12 puntos del eje ISO) |
| `build/emu434/ae7/barrido/sonda.log` | existe; `:13` = `OUT … r7=1015` |
| `build/emu434/ae9/barrido/sonda.log` | existe; `:12` = `AE 38=a05 3a=f00 …` (sonda de la ventana; no se cita en la matriz para no mezclar objetos) |
| `build/emu434/ae10/{barrido/sonda.log,vm/qemu.log}` | existen (techo servido → `0x1095`) |
| `build/emu434/ae2/re/decision_437b061c.txt` | existe (desensamblado de la decisión) |
| `reports/evidence/humo-435-20261212/receta-paquete-435.json` | existe; `offset 8224672`, `filas 41`, `stride 18`, `diferencias 0` |
| `reports/emu-wbi-100/tema-17-sensores.md` | existe; §1.5-§1.6 y §2 (factor `0x1d` = `OFF_BY_CEC_STB`; el emulador no lo genera) |
| `reports/emu-wbi-100/tema-10-relojes.md` | existe; §3 `0x800210E4 = 1`, §5 el `SUS_ERROR` es del tipo de apagado 28 (frío) |
| `docs/capture/e26-r91-comparativa-informes-externos.md` | existe; `:86-89` = handshake CAIF de la cámara |
| `docs/capture-pipeline.md` | existe, pero `grep -c S2REQ` = **0** (por eso deja de ser la fuente de la fila 6) |
| `docs/capture/usb-carga-encendida.md` | existe; §0-§2 = `0xc8c64` «`Off exit`» corta la carga al encender; carga encendida = INFERENCIA |
| `scripts/emu/completa.py` | existe; `:463-465` = `rtc-lost=on` escribe la palabra 1 |
| `tests/test_emu_wbi_10_relojes.py` | existe; `:200-205` comprueba `0x400210E4 == 1` y `0x40021060 == 0`; `:284` es la única que usa `rtc-lost=on` |
| `build/cfw435/verifica-435.json` | existe; 40 booleanas, 0 falsas, reproducido exacto con los flags de §2 |
| `build/emu435/usb2/instala.json` + `usb-1.log` | existen (instalación por USB verde; la carga no se modela) |
| `scripts/rea_753f/ack_753f.py` | existe; regenera el JSON del ack (`ok: true`) |

Comprobación automática de la matriz: **70 rutas distintas citadas, 68 existen tal cual**; las dos restantes
son `tests/emu/test_arranque_frio.py` (citada para decir que **no** existe) y
`../auditoria-427-codex/docs/emu/DIVERGENCIAS.md` (fuera del repo; existe en
`/home/nicolas/Documents/a6000/work/auditoria-427-codex/docs/emu/DIVERGENCIAS.md`).

---

## 4. El pedido: las dos órdenes que faltaban

- **§1.1-§1.2 (fila 14)**: volcado de la `ParamList` del objeto para los **62 ids `0x1200F001..0x1200F03E`**
  (presente/ausente, **cuál es el primero ausente**) en reposo, con S2 y tras el disparo, y los **contadores
  de impactos** en `0x69A204`/`0x691A10`/`0x6922A8`; se mantiene la traza del par `0x3100`/`0x753F` y los
  `sha256` de `/usr`. Con qué: `pmemsave` en QEMU o la sonda `A6K_WATCH_CALIDA` en la cámara (nunca gdbstub).
- **§8 (fila 19)**: corriente real con medidor USB (apagada vs encendida), los 3 B de `0x20002af9..0x20002afb`
  y los registros 4/5/6 del OZ8072 por sus sombras, y `dmesg`/`ulog` del invitado. Cierra si la carga se
  corta al encender (fila 19 → `EXPLICADO`) o si el dato real de la fila hay que reescribirlo.

---

## 5. Lo que sigue `NO_VERIFICADO` (y por qué es preferible a una fila falsa)

- **Fila 14**: el estado de la `ParamList` es de ejecución y no está en ningún binario; la orden es §1.
  En QEMU no se puede cerrar: `ack753f-e` ni siquiera llega a la pantalla de disparo y la ventana `207` cambia
  de dueño dentro de la corrida (D-43au).
- **Fila 19**: la carga por USB no está modelada; la orden es §8. La instalación por USB (que es lo que la
  fila compara con la captura del actualizador) sí está medida y verde.
- Filas 10, 11 y 15: cerradas en el emulador; lo que queda de ellas es data de cámara con orden propia (§6 y
  §7 del pedido), no una fila abierta.

---

## 6. Comprobaciones de esta sesión

| Qué | Comando | Resultado |
|---|---|---|
| Verificador, invocación larga | ver §2 | **rc 0**, 40/40, `reconstruye.distintos: []`, 0 claves distintas frente al JSON versionado |
| Verificador, invocación corta | ver §2 | **rc 1**, `todo_ok: false`, `avcam.bytes_en_el_paquete: false`, `fb 158` |
| `tests/knowledge` | `sh scripts/agent/pesado.sh -m 4G …/python -m pytest tests/knowledge -q` | **3 fallos, 76 pasan** — los mismos tres previos (`test_current_index_matches_full_citations_contexts_and_relation_types`, `test_manual_review_preserves_original_sources_and_decisions` por falta del commit `4e41b6ee…` en este clon, y `test_review_evidence_is_exact_and_has_not_changed`), sin empeorar |
| QEMU | `ps -eo cmd \| grep qemu-system` | **0** procesos (no se arrancó ninguno) |
| Cámara | — | no se ha tocado |
| Push | — | no se ha hecho |
