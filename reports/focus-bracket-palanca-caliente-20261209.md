# Focus Bracket: la palanca en caliente y la corrida decisiva — ¿se ejecuta `pvt_ActionExeCaptureStart` con un pulso?

9 de diciembre de 2026, sesión M. Sin cámara física. Máquina completa
(`/home/nicolas/Documents/a6000/work/auditoria-427-codex/scripts/emu/{completa,api}.py`) con la build 4.35
instalada y sellada (`build/emu435/usb2/escalera.nand`), copiada a `build/emu435/palanca2/camara.nand`.
Continúa [focus-bracket-s2-puente-20261209.md](focus-bracket-s2-puente-20261209.md) y
[cfw-435-focus-bracket-serie-20261209.md](cfw-435-focus-bracket-serie-20261209.md). Añade la palanca `207` del
modelo, la corrida que la estrena y una divergencia nueva (**D-43ac**) que corrige la conclusión de **D-43w**.

## 0. La respuesta, en tres líneas

1. **Sí**: con un pulso se ejecuta `pvt_ActionExeCaptureStart` (`libObj` VA `0x67DBF0`). Medido: 24 búsquedas de
   instrucción con CPU en la ventana de su prólogo y de su cuerpo (`0x5F12BF0`-`0x5F12C2E`, PA `0x8C11DBF0`), en
   el mismo arranque en que se pulsó.
2. **No**: la cueva de la serie (`0x264ED8`) no se ejecuta, ni los dos sitios del disparo (`0x67DD50/58`):
   **cero** búsquedas en las dos ventanas. El portón se ejecuta y **rechaza**.
3. Rechaza porque la lectura de **`0x109` devuelve 1**: la ventana de la rama enseña que se ejecutó
   `0x67DC58`-`0x67DC5C` (`ldr`/`cmp #1`/`bls`) y la de `0x67DC70` que se ejecutó **`0x67DC80`** (la línea
   `0x174`, el rechazo) y **no** `0x67DC90` (la rama que sigue con `0x265`). Con `bls` (`v ≤ 1`) y
   `v ≠ 0`, el valor leído es **1**. Y el JPEG sale igualmente: **el disparo del modelo no pasa por el portón**.

## 1. `0x109`: quién la pone a 1 y a 0 (bytes)

Barrido completo del `/usr` de la 3.21 (idéntico al del 4.34/4.35 en estos bytes),
`python3 scripts/g57/propiedad_109.py`: **376** `movw rX,#0x109`, **9** en `libScalarDaemon.so`, y cinco de
ellos son los publicadores:

| Sitio | Qué hace | Valor |
|---|---|---|
| `0xE35F4`, `0xE3636`, `0xE3676` | `SystemEventIssuerCamera::*` publican con el búfer a cero | **0** |
| `0xE36FE` | `captureStart`: `PrmNumber(0)` + `add(lista, 0x109, …)` + `issueEvent(3,7)` | **0** |
| `0xF2348` | alta del id con `movs r2,#0` | **0** |
| `0xF37A4`, `0xFFFCE`, `0x102B86`, `0x11FCF2` | leen o despachan por id (no escriben) | — |

**Ningún sitio del `/usr` escribe `0x109` con 1 por inmediato.** Tampoco aparece un publicador de 1 en los
**141** `movw #0x109` de `libObj.so`: de los nueve que tienen un `#1` cerca y una `bl`, todos son llamadas a
otras APIs (`movs r0,#0x35; movs r1,#0; movs r2,#1; bl …` en `0x1C09B4`/`0x1EDD8E`, lectores en
`0x48446A`, `0x4F16DE`, `0x5D53B2`, `0x6B0D3A`). **Lo que no descarta este método** (y sigue abierto): un
escritor que mande `{id = 0x109, valor = 1}` **por mensaje** —los dos sitios de despacho leen el id de un
mensaje, no de un inmediato— o un valor restaurado al arrancar desde la `ParameterStorage`.

### 1.1 El estado en la cámara al disparar: NO_VERIFICADO

`analysis/camera-dumps/` **no** tiene ningún volcado de la `ParameterStorage` de `ScalarDaemon`: sus `.bin`
de RAM (`silent-ram-20261020`, 4 MiB por instantánea; `20261128-412-dmm-ram`, una página) no la cubren y en el
repo solo están sus `SHA256SUMS`/`README.md`. El `Backup.bin` de `/setting` es la tabla de ajustes, no la
`ParamList` (es RAM). El dato exacto que falta es **una lectura**, no una campaña:

> con la cámara en marcha y el CFW cargado, leer **el valor de la `ParamList` `0x109`** (o volcar la
> `ParameterStorage` de `ScalarDaemon`) en el instante de pulsar S2, **con autodisparador y sin él**.

## 2. La palanca que faltaba: armar el watchpoint físico **en caliente** (modelo `207`)

El watchpoint de `199` se arma al inicializar la máquina, y con eso no se puede medir: **la PA de las páginas
de `libObj` cambia en cada arranque** (prólogo en `0x8AC26BF0` y en `0x8A345BF0` en dos corridas,
`build/emu435/s2-base{1,2}/base.json`). El parche nuevo
`auditoria-427-codex/scripts/emu/maquina/207-palanca-calida-en-caliente.patch` añade la propiedad QOM
`watch-calida=FICHERO:DESPLAZAMIENTO:TAMAÑO[:LECTURAS]`: lee la firma del fichero, **la busca en la DDR**
(`memmem` sobre los 1 GiB del modelo), y solapa la ventana de `199` sobre **cada copia residente**, en el mismo
arranque en que se pulsa. No escribe nada en el invitado y sin la propiedad no hay ni solape ni registro.

Uso (una línea por ventana, desde el monitor):

```
(qemu) qom-set /machine watch-calida /…/build/cfw435/stage/files/lib/libObj.so:0x67dbf0:0x40:96
info: sony-a6000: 207 watch calida: ventana 0x8c11dbf0+0x40 (/…/palanca2/watch-caliente.txt)
info: sony-a6000: 207 watch calida: 1 copia(s) residentes de "…libObj.so"+0x67dbf0, lecturas=96
```

## 3. La corrida decisiva (`build/emu435/palanca2`)

```
A6000_COMPLETO=$HOME/.cache/a6000-emu/emu-fidelidad \
python3 scripts/g57/serie_435.py build/emu435/palanca2 \
    --nand build/emu435/serie-usb2/camara.nand --arma --espera-aviso 14 --espera-serie 140
```

* NAND copiada de `build/emu435/serie-usb2/camara.nand` (sha256 `11c0804865aa79f2…`, en `serie.jsonl`).
* Pantalla de disparo a los **35,2 s** con OCR «P 7 3466 … FINE … 100% … AWB … AUTO» (`vivo.png`).
* Ajustes **leídos de vuelta** antes del pulso: `0x107020E = 01` (Focus Bracket ×3), `0x107020F = 02` (paso Grueso).
* Siete ventanas armadas, **una copia residente cada una**; después, medio disparo y **un pulso** de 1500 ms.

| Ventana (fichero+desplazamiento) | PA residente | Búsquedas | Veredicto |
|---|---|---|---|
| `libObj.so+0x67DBF0` (portón) | `0x8C11DBF0` | **24** (`0x5F12BF0`…`0x5F12C2E`) | **se ejecuta** |
| `libObj.so+0x67DC30` (`movw r1,#0x109`, `bl` del getter, `cbz`) | `0x8C11DC30` | **5** (`0x67DC32` `0x67DC36` `0x67DC58` `0x67DC5A` `0x67DC5C`) | lee `0x109` y va al `cmp #1` |
| `libObj.so+0x67DC70` (rechazos `0x16F`/`0x174` y `0x265`) | `0x8C11DC70` | **8** (`0x67DC7E`…`0x67DC8E`), **ninguna** en `0x67DC90` | **rechaza por `0x174`** |
| `libObj.so+0x67DD40` (sitios `0x67DD50`/`58`) | `0x8C11DD40` | **0** | no se llega |
| `libObj.so+0x264ED8` (cueva de la serie) | `0x8E546ED8` | **0** | no se llega |
| `libObj.so+0x806B24` (`InfraInput`, cola OSAL `0x7A0020`) | `0x8BB93B24` | **72** | **sí**: la tecla entra en `libObj` |
| `av-cam.bin+0x1E9948` (lectura del pin del disparador) | `0x8372A948` | **68** (`0x4372A94C`…) | **sí**: `av-cam` lee el pin |

Desenlace del disparo: **1 JPEG** (`DCIM/10040101/DSC03047.JPG`, a los 3,0 s del pulso), `S2REQ high` 1,
`EXP_READY high` 1, `tramas_1d: []`, celda de la cueva ilegible (`parece_celda: false`; la cueva no corrió, así
que su `.bss` no está poblado).

### 3.1 Cómo se lee el registro (sin deducir bases, D-43w)

El modelo anota **cada acceso** a la ventana con CPU y PC (`watch-caliente.txt`). Una **búsqueda de
instrucción** llega como lectura de 2 B con `cpu=N` y el PC igual a la **VA** de la instrucción:

```
35041 ms lectura   pa=0x8372a94c tam=2 valor=0xb510 cpu=2 pc=0x4372a94c      <- push {r4,lr} de av-cam
```

El desplazamiento de página se conserva (`pa & 0xFFF == pc & 0xFFF`), así que la pareja (PA, PC) demuestra que
esa página se ejecutó, con el `PA − VA` que salga (medido: `0x8620B000` en las páginas del portón,
`0x85AF8000` en `InfraInput`, `0x40000000` en `av-cam`; **distinto por página**, como ya avisaba D-43w). Las 16
lecturas `dispositivo=-1 pc=0` de cada ventana son los `pmemsave` de la propia medida, no del invitado.

### 3.2 La rama del rechazo, en bytes

`libObj` `0x67DBF0` (`build/cfw435/stage/files/lib/libObj.so`):

```
0067dc2a  movw r1, #0x109         ; id
0067dc2e  str  r5, [r2, #-0x14]!  ; salida = 0  ([r7+0x3c])
0067dc32  bl   0x42ac00           ; ParamList::get(lista, 0x109, &salida)
0067dc36  cbz  r0, 0x67dc58       ; 0 = lectura correcta
0067dc4e  mov.w r1, #0x16a        ; (si falla) línea 0x16A y -1
0067dc58  ldr  r2, [r7, #0x3c]    ; valor leído
0067dc5a  cmp  r2, #1
0067dc5c  bls  0x67dc7e
0067dc7e  cbz  r2, 0x67dc90       ; 0 -> sigue a 0x265
0067dc80  mov.w r1, #0x174        ; 1 -> línea 0x174 y -3 (rechazo)
0067dc90  movw r1, #0x265         ; sólo con 0
```

Que se ejecute `0x67DC80` y **no** `0x67DC90` fija el valor en **1**. (La instrucción de la rama no tomada se
traduce en el mismo bloque, por eso aparece `0x67DC80` aunque no se tome; la que **sólo** se busca si se toma es
`0x67DC90`, y no aparece.)

## 4. Qué se corrige y qué queda

* **D-43w se corrige en su conclusión**: decía «el modelo no pone 1 en `0x109` (ningún productor en el
  `/usr`)». Medido hoy: **la lectura del portón devuelve 1**. Lo que sigue siendo cierto es su parte
  metodológica (el `gdbstub` lee plano; las bases no se deducen restando).
* **D-43ac (nueva)**: el valor 1 no tiene productor conocido y el disparo del modelo **no pasa por el portón**
  (sale un JPEG con la cueva a cero). Riesgo alto: mientras no se sepa de dónde sale el 1, la serie no puede
  colgar del portón. Se vigila con estas mismas ventanas (`0x67DC80` = rechazo, `0x67DC90` = pasa).
* El **puente del S2 está demostrado en el modelo**: `av-cam` lee el pin (68 búsquedas) y `libObj`
  `InfraInput` recibe la cola (72 búsquedas) en el mismo arranque del pulso. «Al modelo le falta el evento
  S2» queda descartado también por ejecución, no solo por pines.
* **Ruta de la cámara**: `NO_VERIFICADO`. Falta la lectura de `0x109` en el instante del S2 (§1.1); o, sin
  instrumentar, una build de diagnóstico con una marca en el rechazo `0x174`.
* `REA` **no estuvo disponible** en esta sesión: el proveedor Ghidra del MCP salió con código 143 al abrir
  `av-cam.bin` (435 s de análisis) y no se reintentó. Todo lo decisivo de este informe está medido **contra
  bytes** y contra la ejecución en QEMU.

## 5. La corrida que **no** vale (`build/emu435/palanca1`) y por qué

La primera corrida armó las siete ventanas y no disparó nada: la pantalla estuvo negra 220 s y el `qemu.log`
termina en `sub-micro off data: factor 7, next 0x21 (off), warm` — **la cámara se apagó por inactividad**
(D-43q/D-43t) porque la espera del aviso no pulsaba ninguna tecla. Se arregló con un latido en la espera
(`espera_aviso(..., latido=True)`, prueba `test_la_espera_del_aviso_no_es_muda`) y la corrida 2 llega a la
pantalla de disparo en 35 s. Sin arreglar eso, «la cueva no se ejecuta» habría sido un falso negativo: por eso
la corrida 1 se guarda y se marca como no válida.

## 6. Evidencia

| Qué | Ruta |
|---|---|
| Propiedad `watch-calida` (parche `207`) y su arranque en caliente | `auditoria-427-codex/scripts/emu/maquina/207-palanca-calida-en-caliente.patch`, `orden.txt` |
| Registro completo de las siete ventanas (328 líneas, con CPU y PC) | `build/emu435/palanca2/watch-caliente.txt` |
| Análisis por ventana (búsquedas, PA, `PA − VA`) | `build/emu435/palanca2/watch-analisis.json` |
| Resultado de la corrida (JPEG, ajustes, handshake, celda) | `build/emu435/palanca2/serie.json`, `serie.jsonl` |
| Un pulso = 1 JPEG, `S2REQ`/`EXP_READY` = 1, sin `0x1D` | `build/emu435/palanca2/serie.json` (`jpegs`, `disparos`, `tramas_1d`) |
| Apagado por inactividad de la corrida no válida | `build/emu435/palanca1/vm/qemu.log` (últimas líneas) |
| Publicadores de `0x109` por bytes | `scripts/g57/propiedad_109.py`, `tests/g57/test_focus_bracket_109.py` |
| Desensamblado del portón y de la rama `0x174` | `build/cfw435/stage/files/lib/libObj.so` `0x67DBF0`-`0x67DD10` (Capstone, este informe §3.2) |
| Ventanas, órdenes y análisis en código | `scripts/g57/serie_435.py` (`ventanas_arma`, `orden_arma`, `analiza_watch`), `tests/g57/test_serie_435.py` (10 casos) |
