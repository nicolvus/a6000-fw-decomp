# G22 — Barrera de captura (filas 6 y 7): primer contrato del eslabón CAM_INFO

**Fecha:** 26-11-2026 · **Estado:** contrato estático VERIFICADO en bytes + comprobador offline;
sin QEMU, sin firmware ejecutado, sin cámara. No demuestra captura ni equivalencia con la cámara.
**Fuentes:** `av-cam.bin` 3.21 (base `0x43541000`, sha256 `b60c845c…56bb9`; no versionado),
[s66 mount_functions](../../analysis/s66/mount_functions.md), [G85](g85-plan-trazas-camara-vm.md),
[G75 T35–T38](g75-arnes-e2e-objetivos.md), [G84](g84-informe-intermedio-e2e-12-barrera-guion.md),
`scripts/gui/avcam/objetivo.py`, `montura.py` y su `objetivo_16-50.json`.

## 1. Qué falta y por qué este es el primer contrato

Las filas 6 y 7 de [G22-FUNCIONES](g22-funciones-identicas.md) (foto y vídeo) son **EMULADAS**: el
anfitrión compone la imagen y el firmware no interviene. La cadena interna S1/S2 → `ModelStillRec`
→ av-cam sigue parada, y el tramo que la separa del arnés es el enlace con el objetivo (BL).

Ese enlace ya está emulado hasta la montura 5 y las tramas de régimen (G75 T35), pero **por
reproducción**: `objetivo_16-50.json` guarda 96 B para el ID 5 y 39 B para el ID 6 tomados de un
volcado, y `objetivo.py` los reenvía tal cual. Nada fijaba la estructura de esas tramas ni la
tabla de descriptores que las valida, así que un byte cambiado no hacía fallar ninguna prueba.

Ese es el primer contrato del tramo CAM_INFO2/BL/DMAC8 que el arnés no tenía: sin él no se
distingue «la montura contesta bien» de «casualidad de la reproducción», y la espera de
`CAM_INFO2` —la que la cámara real registra al montar y desmontar (G85 §S4)— no tiene
contrapartida verificable.

## 2. Contrato (VERIFICADO leyendo los bytes de av-cam 3.21)

| Elemento | Valor | Dónde |
|---|---|---|
| Trama BL | `F0` ‖ `len` u16 LE ‖ `tipo & 7` ‖ `param` ‖ `ID` ‖ datos ‖ `cksum` u16 LE ‖ `55`; `len = len(datos) + 9` | constructor `0x43B7B276`: `0xF0` @`0x43B7B29C`, pie `0x55` @`0x43B7B2CE` |
| Checksum | suma de 16 bits de `buf+1` durante `len-4` B (cubre longitud, tipo, parámetro, ID y datos) | `0x43B7B25E` |
| Tabla de descriptores | `0x4401CA4A`, 6 B/entrada `{id,size,extra}`, IDs `0x01–0x3F` y terminador `0x0100` (65 entradas, sha256 `2afda44a…2472`) | imagen estática; en ejecución se registra en `0x43FEA2A0` desde `0x440240A8` |
| Informations del cuerpo | ID 3 → `(size 21, extra 0)`; ID 4 → `(14, 0)`: el objetivo no contesta | entradas 3 y 4 de la tabla |
| Informations del objetivo | ID 5 e ID 6 → `(size 0, extra 255)`: longitud variable, respuesta con ID incluido | entradas 5 y 6 |
| Puertas del analizador | `buf[0]==0xF0`, `buf[len-1]==0x55`, checksum, tamaño recibido y `(buf[3] & 7) - 1 ≤ 2`; el ID debe existir con `extra ≠ 0` | `0x436E2678`; puerta @`0x436E27F2`; búsqueda `0x436E0134` |
| Informations 1 | el ID 5 se trata aparte (`0x436E287A`, `0x436E2884`), ejecuta `0x436E3648`, copia `(instantánea[1] & 3)` a `ctx+0x14` y lo compara con `ctx+0x10`; si difieren: `[MOUNT_ERROR]: [BL]VSYNC ERR Informations1 VD Rap Detect` y reinicio `0x436E5E3C(3, 0xFF)` | @`0x436E28C0`/`0x436E28E2`; cadena @`0x43C967B8` |
| Espera de `CAM_INFO2` | exige puerta de sincronización (`0x436E0934`) y `CommState == 5` (`0x436E074C`); temporizador `0x17`; error `-50` ⇒ `[MOUNT_ERROR]: [BL]CAM_INFO2_RCV_WAIT_TIMEOUT_ERR[Timer=%d(ms)][ErrCnt=%d]` | `0x436E2CF8`; temporizador @`0x436E2D1E`; comparación @`0x436E2D9A`; cadena @`0x43C97045` |
| Transporte | UART de la montura `0xF2001000` (PL011 canal 1) y PL080 `0xF0102000`; la recepción usa el **canal 0** (estado TC en `0xF0102104`) | literales del arranque de RX @`0x43A1C298`/`0x43A1C320` |

**Corrección a G85 §S4:** el texto cita `[DMAC1]`/`[DMAC8] pbl_dmac_open/close`. En av-cam 3.21 esas
cadenas son `CCC: pbl_dmac_open fail` (`0x43CB5064`) y `pbl_dmac_open() is open.` (`0x43CE532F`): el
número «DMAC8» no se puede leer de ellas. Lo que sí está en bytes es el **canal 0 del PL080** con la
UART de la montura como origen. La ráfaga de 8 B y la FIFO de 16 B son **INFERIDO** (medido en la
VM, no en la cámara) y viven en `scripts/gui/avcam/montura.py`.

## 3. Comprobador y prueba

- `scripts/gui/harness/captura_contract.py`: construye y valida la trama (`construye`, `lee_trama`),
  lee la tabla de descriptores (`entradas`) y compara el binario con el contrato (`verifica`),
  que falla si cambia cualquier byte de `PINES`, la tabla o las cadenas.
- `tests/test_g22_captura_contract.py`: 10 casos (contrato, tabla, ida y vuelta, cinco rechazos del
  analizador, mutación de un byte y conformidad de las tramas de régimen que hoy reproduce el
  objetivo emulado).

```bash
env -u CI AVCAM_BIN=/home/nicolas/a6000-arnes/analysis/rea-independent/input/av-cam.bin \
  .venv/bin/python -m pytest tests/test_g22_captura_contract.py -q   # 10 passed
.venv/bin/python -m ruff check scripts/gui/harness/captura_contract.py tests/test_g22_captura_contract.py
.venv/bin/python -m mypy scripts/gui/harness/captura_contract.py
```

Sin `av-cam.bin` el test se omite (no versionado). Con `CI=true` el repositorio convierte en
omisión los fallos de ficheros que leen firmware: para medir de verdad hay que usar `env -u CI`.

## 4. Siguiente cambio preciso que desbloquea el eslabón

En `scripts/gui/avcam/objetivo.py` (fuera del alcance de este cambio):

1. Sustituir la construcción local de tramas por `captura_contract.construye(ident, datos, tipo=1)`
   al contestar los ID 5/6, de modo que el objetivo emulado use el mismo contrato que el test.
2. En `tests/test_avcam_montura.py`, añadir tres comprobaciones: (a) cada trama de Informations
   enviada pasa `lee_trama` y mide `≤ extra + 8`; (b) tras la montura, el registro de la VM no
   contiene `Informations1 VD Rap Detect` ni `CAM_INFO2_RCV_WAIT_TIMEOUT_ERR`; (c) el byte
   `0x43EAEECD` (barrera del guion) no cambia por estas tramas — T38 ya midió que la ruta no es
   CAM_INFO2 → flag.
3. Criterio observable del eslabón: en `avcam.jsonl`, el intercambio de Informations aparece **en
   cada VD antes** de la primera orden de disparo (`0x4044`/S2). Eso valida el enlace, no la captura.

Después de este contrato, los desconocidos que quedan son el esquema de registros dentro del
payload de Informations (el mapa de tipos se inicializa en ejecución, `0x43F9286C`) y el arranque
del pipeline (límites de G75 T48/T51), no la trama.

## 5. Límites

- Solo análisis estático de bytes: no se ha arrancado QEMU ni ejecutado firmware, y las medidas
  de tiempo o de log que se citan son de G75/G85, no repetidas aquí.
- `av-cam.bin` no está versionado; el comprobador exige `AVCAM_BIN` o la copia del repositorio.
- La tabla de descriptores verificada es la copia estática del binario; que la cámara real registre
  esos mismos valores al montar es **NO_VERIFICADO** (registro en ejecución).
- El esquema interno del payload de Informations (tipos y longitudes de cada registro) no está
  fijado: solo las reglas de trama y el despacho por ID.
- Ráfaga de 8 B / FIFO de 16 B: **INFERIDO**; sin captura del enlace real no se puede confirmar.
- Nada de esto demuestra que la foto o el vídeo salgan del firmware, ni equivale a la cámara.
- En este worktree no hay índice de conocimiento (`search.py claim/graph` fallan sin base de
  datos): la búsqueda fue literal. No se han editado índices ni documentos compartidos.
