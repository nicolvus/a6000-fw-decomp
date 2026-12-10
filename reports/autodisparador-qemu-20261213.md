# El autodisparador en QEMU: el ajuste no basta, el campo del objeto no se refresca

13-12-2026. Cierra la medida que dejó pedida [`rea-autodisparador-20261213.md`](rea-autodisparador-20261213.md)
§(e) y la fila 15 de [`fidelidad-emulador-cfw-20261212.md`](fidelidad-emulador-cfw-20261212.md). Sin cámara
física, sin push, sin tocar el modelo del emulador ni el firmware. Ocho corridas de la máquina completa
(`build/emu435/autodisp/`), una QEMU a la vez, `sh scripts/agent/pesado.sh -m 4G`, QEMU apagada al acabar.

**La hipótesis no se sostiene, y la medida dice por qué.** Con el ajuste `0x107010E` a `00` en la copia
de RAM del Backup que el invitado lee, un pulso de `S2` **sigue entrando por la rama del disparo directo**:
la puerta `0x67DBF0` se ejecuta, la primera instrucción de la rama del modo 2 (`0x67DD3A`) se ejecuta, y el
armado `0x67DE2A` **no se ejecuta ni una vez** — en la misma copia del módulo y en el mismo milisegundo
(`build/emu435/autodisp/a7`).  El `cmp r3,#2` de `0x67DD36` compara el **campo del objeto**, `[+0x19c]`, no
el ajuste: quien lo escribe es `pvt_ActionSetSelfTimerModefromBackup` (`0x688684`, `0x68870A str.w r3,[r4,#0x19c]`),
y en el emulador ese campo sigue con el valor heredado.

## Resultado en diez líneas

1. **La palanca del ajuste funciona y se lee de vuelta**: `qom-set /machine backup 107010E=00` (parche
   `181`) deja la copia de RAM en `00` —comprobado antes y después del pulso con `camara.backup()`—, y a
   las dos horas del arranque (`t=2,3 s`) el invitado ya tiene su `BK4` en `0x82EC0000`. §2.
2. **El ajuste en el chip no sirve de nada**: `completa.setting_escribe` escribió `/setting/Backup.bin` con
   `107010E=00` y `10708FF=000003e8`, y **releyó `igual: true`** (`sha256 d0ac6c08…`); la corrida que usó
   esa NAND leyó en el invitado `107010E=02` y `10708FF=00000000`. La fuente de la copia de RAM no es ese
   fichero (divergencia nueva **D-43az**). §2.3.
3. **Un pulso dispara una toma, no una serie**: `S2REQ` 1, `EXP_READY` 1, **1 JPEG a los 2,0 s** del pulso,
   `tramas_1d` **0** — con `Focus Bracket ×3` y paso Grueso (`0x107020E=01`, `0x107020F=02`) y sin él
   (`a3`, `a5`, `a7`). §3.
4. **La cadena del autodisparador no arranca**: `0x67DE2A` (el `str.w r1,[r4,#0x1b4]` que arma) **0
   lecturas**; `0x66DE44` («TIMER START») **0**; `0x67E2F6` (los dos `bl 0x67b4b0` del tick) **0**. No hay
   estado armado, ni `TimerEvent`, ni tick, ni disparo del autodisparador. §4.
5. **Y no es que la ventana mirase otra copia**: en `a7` las tres ventanas caen en la **misma página**
   (`pa` `0x88EA1BF0`, `0x88EA1D3A`, `0x88EA1E2A`) y los `pc` dan una sola base de módulo (`0x05A07000`);
   `puerta` y `directo` se ejecutan a los **61 398 ms** y `arma` no se ejecuta nunca. §4.2.
6. **Lo que sí se ejecuta es el camino del modo 2**: la puerta hace **8 búsquedas** (una ejecución de la
   entrada, media palabra a media palabra) y la rama del disparo directo (`0x67DD3A`, destino del `bne` que
   no se toma) hace **5**. Con los bytes de `0x67DD36`/`0x67DD38` eso solo es posible con `[+0x19c] == 2`.
7. **El único escritor del campo es `0x688684`**, y su ventana no vio ejecución (0 lecturas) **pero se armó
   en otra copia** que la viva (`base 0x8796A000` frente a `0x87E3A000` en `a5`) → ese cero concreto queda
   `NO_VERIFICADO`; lo que no queda es el hecho: el campo vale 2 cuando el ajuste dice 00.
8. **El `ulog` no sirve de oráculo**: en `a3`, con la puerta ejecutándose con seguridad (hubo `S2REQ` y
   JPEG), no aparece **ninguna** de las trazas de la cadena (`TIMER_REQ_CMD`, `TIMER START`, `TIMER STOP`,
   `SelfTimer`, `mode, keep`). §5.
9. **El CMP del ack `(0x3100,0x753F)` no se alcanza**: `0x66DE44` está detrás del armado (es quien programa
   el `TimerEvent` cuando llega `(0x3100,0x753e)`), así que sin armado no hay ack que medir; la fila 14 no
   cambia (§6.3).
10. **Dos divergencias más, medidas**: la palanca `207` se arma sobre **copias viejas** de `libObj` cuando
    el arranque es en caliente (**D-43ax**) y `warm-resume=off` no se puede poner tal cual (**D-43ay**). §6.

## 1. Qué se midió y con qué

| Qué | Cómo |
|---|---|
| El ajuste del modo | `qom-set /machine backup 107010E=00` (parche `181`, 1 B con `Data_CalChecksum`), leído de vuelta con `serie_435.lee_ajustes` → `camara.backup()` sobre el `BK4` de `0x82EC0000` |
| La rama del `cmp r3,#2` | palanca `207` (`qom-set /machine watch-calida FICHERO:OFF:TAM:LECTURAS`) sobre `0x67DBF0` (puerta), `0x67DD3A` (rama del modo 2) y `0x67DE2A` (armado), en el mismo arranque del pulso |
| El pulso y las tomas | `spc` 1500 ms con latido; `S2REQ`/`EXP_READY` del `qemu.log`; los JPEG de la SD por **contenido** (`sd_fotos`, D-27) con su hora |
| Las tramas del objetivo | `-trace enable=a6k_lens_frame` → `qemu-trace.log`, filtradas a `id 0x1D` |
| El estado del Backup | `0x107010E`, `0x10708FF`, `0x1070900`, `0x107020E`, `0x107020F` antes y después del pulso |

Motor: `~/.cache/a6000-emu/completo/a6000-qemu/qemu/build/qemu-system-arm`, **sha256 `80bbf49e…`** (el de las
corridas del 12-13 de diciembre; no se ha reconstruido). `libObj` firmado por las ventanas:
`build/cfw435/stage/files/lib/libObj.so`, **sha256 `21263ac6…`**, el instalado en la NAND.

**Lo de `TRACEFN`**: la orden del informe del 13-12 (`TRACEFN=67dbf0,…`) es del **shim del arnés G22**
(`docs/gui/g22-arnes-ui-qemu.md` §2, variables `TRACEFN`/`TRACEPEEK` del `im.sh`), que en este árbol no está
montado (`vmlinuz`/`base.cpio.gz` ausentes). En la máquina completa el equivalente —y mejor, porque da PA,
PC y valor de cada acceso— es la palanca `207`. Medido: `strings qemu-system-arm | grep TRACEFN` → nada.

## 2. El ajuste

### 2.1 La palanca del arnés, con lectura de vuelta

```
{"fase": "ajuste_ram_temprano", "bk4": true, "t_s": 2.3, "ok": true,
 "antes": "02", "despues": "00", "orden": "qom-set /machine backup 107010E=00"}
{"fase": "ajuste_ram",          "ok": true, "antes": "02", "despues": "00",
 "orden": "qom-set /machine backup 107010E=00"}
{"fase": "ajustes", "0x107010E": "00", "0x10708FF": "00000000", "0x1070900": "00", ...}
```

(`build/emu435/autodisp/a7/serie.jsonl`.) Se escribe **dos veces**: en cuanto el invitado tiene su `BK4`
(`t=2,3 s`, sondeando la cabecera, no durmiendo un tiempo fijo) y otra vez antes de armar las ventanas. Las
dos veces la lectura de vuelta da `00`.

Un detalle que importa para no volver a creerse un «antes»: en `build/emu435/autodisp/a1` (arranque en frío)
el sondeo leyó `antes: 00` a los 2,0 s **antes** de que el invitado hubiera cargado nada (la zona tenía una
cabecera válida con otro contenido). La lectura que vale es la de después del arranque del userland.

### 2.2 El intervalo del tick: 4 B, y solo se pueden tocar en la NAND

`0x10708FF` (el periodo con el que `0x66DF4E` programa el `TimerEvent`, `[+0x1a0]`) es una propiedad de
**4 B** (`attr=0x0040`, `tam=4`, `off=0x95b8c`), y `qom-set /machine backup` solo escribe 1 B (parche `181`,
`sscanf(v, "%x=%x", &pid, &valor) || valor > 0xff`). En el Backup del chip vale `0x00c8f291` (13 172 369):
con el total del modo 0 (`0x2710` = 10 000 ms, `0x67E174`) el primer tick llegaría a las **3,65 h**, así que
sin tocarlo no se puede ver ni un tick en una corrida. Es el motivo de haber intentado el camino del chip
(§2.3); el valor del intervalo en la cámara sigue siendo dato de ejecución
([`pedido-datos-camara-20261212.md`](pedido-datos-camara-20261212.md) §7).

### 2.3 El ajuste en el chip no llega al invitado (D-43az)

Se leyó `/setting/Backup.bin` **por el invitado** (`completa.setting_lee`, D-25): 852 647 B, `BK4`,
`0x107010E = 02`, `0x10708FF = 00c8f291`, `0x1070900 = 00`. El mismo volumen tiene `Backup.bak`, **idéntico**
(mismo `Data_CalChecksum` `0x5755790`, mismos valores).

Se escribieron dos NAND con `ajustes_nand.pon_backup` (checksum recalculado) y `completa.setting_escribe`:

| NAND | Backup que se escribió | Lo que contestó `setting_escribe` | `107010E` / `10708FF` que leyó el invitado |
|---|---|---|---|
| `build/emu435/autodisp/nand-auto.nand` | `107010E=00`, `10708FF=000003e8` | `igual: true`, sha256 `d0ac6c08…` | **`02` / `00000000`** (`serie-n`) |
| `build/emu435/autodisp/nand-ram.nand` | solo `10708FF=000003e8` (modo `02`) | `igual: true`, sha256 `453eb5c1…` | `02` / `00000000` (`a3`, `a5`) y `02` / `00c8b2d3` (`a6`, `a7`) |

O sea: el fichero del chip cambia y se relee bien, pero **la copia de RAM del invitado no lo sigue** — y su
`0x10708FF` vale `0` en unas corridas y `0x00c8b2d3` en otras con la **misma** NAND. No se ha aislado la
causa (candidatos: el arranque en caliente que conserva la DDR, `Backup.bak`, o un saneado del propio
invitado). Queda como **D-43az** y como pendiente `EMU-BACKUP-ORIGEN`. La consecuencia práctica es que la
única palanca útil para este ajuste es la de RAM, y que el intervalo no es accesible desde el arnés.

## 3. Las ocho corridas

| Corrida | NAND / ajuste | Ventanas | Qué pasó | Evidencia |
|---|---|---|---|---|
| `serie-n` | `nand-auto` (chip 00/1000), `--modo nand` | 5 de `0x40` | leyó `02`/`0` (D-43az); asistente de fecha y aviso de PlayMemories; **vigilante vencido a 23,3 s** y `S2REQ` 0; las ventanas cayeron en copias viejas (`cmp` a `0x821DE000`, con `clear_page` del núcleo encima) | `build/emu435/autodisp/serie-n/{serie.json,watch-caliente.txt,vm/qemu.log}` |
| `a1` | `nand-ram`, `-global …warm-resume=off` | — | el modelo contesta `invalid class name` y hace un arranque en frío que **no llega a la UI en 240 s** (`stage 1 (loader)` y pantalla a 0); muerta a mano | `build/emu435/autodisp/a1/{serie.jsonl,vm/qemu.log}` |
| `a2` | `nand-ram`, sin reloj | — | aviso de área/fecha: el bucle rebota entre el aviso y la página de área (MENU = Cancelar); muerta a mano | `build/emu435/autodisp/a2/serie.jsonl` |
| `a3` | `nand-ram`, reloj sembrado, **sin ventanas**, `--fb` | 0 | pantalla a 19,4 s; `107010E=00`; **`S2REQ` 1, 1 JPEG a 2,0 s**, `tramas_1d` 0; `ulog` sin trazas de la cadena | `build/emu435/autodisp/a3/serie.json` |
| `a4` | ídem | arma, cmp, disparo | 0 lecturas en las tres; bases distintas (dos copias); 1 JPEG a 2,0 s | `build/emu435/autodisp/a4/serie.json` |
| `a5` | ídem | puerta, modo, arma, disparo | **puerta 8 búsquedas** (pc `0x06084BF0`, base `0x05A07000`); arma 0 en la **misma** base; modo 0 y disparo 0 en otras; 1 JPEG a 2,0 s | `build/emu435/autodisp/a5/{serie.json,watch-caliente.txt}` |
| `a6` | ídem | puerta, directo(`0x67DD50`), arma, disparo | las cuatro en una base pero **0 búsquedas y escrituras encima** (páginas reutilizadas); `S2REQ` 0 → **no vale** | `build/emu435/autodisp/a6/serie.json` |
| **`a7`** | ídem | puerta, **directo(`0x67DD3A`)**, arma | **la corrida decisiva**: puerta 8 búsquedas, directo 5, arma 0, las tres en la misma página; `S2REQ` 1 y 1 JPEG a 2,0 s | `build/emu435/autodisp/a7/{serie.json,watch-caliente.txt,serie.jsonl}` |

Las ocho con `--rtc-vivo`, `reloj.bin` sembrado de una corrida anterior (D-33: sin él sale el aviso de
área/fecha) y el pulso **sólo** cuando `viva()` y el OCR dicen pantalla de disparo (D-43x/D-43av: se cierran
los diálogos con Intro, y el menú de cuadrícula con MENU, y si no hay pantalla no se pulsa).

## 4. La corrida decisiva: `a7`

### 4.1 El registro de la palanca, tal cual

```
== armado en caliente firma=…/libObj.so+0x67dbf0 pa=0x88ea1bf0 tam=0x10 lecturas=4000 ==
== armado en caliente firma=…/libObj.so+0x67dd3a pa=0x88ea1d3a tam=0x10 lecturas=4000 ==
== armado en caliente firma=…/libObj.so+0x67de2a pa=0x88ea1e2a tam=0x10 lecturas=4000 ==
61398 ms lectura   pa=0x88ea1bf0 tam=2 valor=0xb5f0 cpu=3 pc=0x06084bf0
61398 ms lectura   pa=0x88ea1bf2 tam=2 valor=0x97b0 cpu=3 pc=0x06084bf2      (… hasta 0x06084bf8)
61398 ms lectura   pa=0x88ea1d3a tam=2 valor=0x6c39 cpu=3 pc=0x06084d3a
61398 ms lectura   pa=0x88ea1d3c tam=2 valor=0x0329 cpu=3 pc=0x06084d3c      (… hasta 0x06084d42)
```

(`build/emu435/autodisp/a7/watch-caliente.txt`.) Los bytes que se leen son los de la imagen instalada:
`0x67DBF0` = `f0 b5 97 b0 d7 49 …` (el prólogo de `pvt_ActionExeCaptureStart`), `0x67DD3A` = `39 6c 03 29 0e d0 …`
(el `ldr r1,[r7,#0x40]` de la rama del modo 2). La ventana del armado (`0x67DE2A` = `01 21 c4 f8 b4 11 …`),
en la **misma página** (`0x88EA1000`) y con la **misma base** de módulo, **no se lee nunca**.

- Base de módulo que sale de los `pc`: `0x06084BF0 − 0x67DBF0 = 0x06084D3A − 0x67DD3A = **0x05A07000**`.
  La misma en las tres ventanas, y la misma que en `a5` (`pc=0x06084BF0`).
- Una búsqueda = una lectura de instrucción de 2 B con el mismo desplazamiento de página (`(pa−pc) % 0x1000 == 0`):
  8 en la puerta = los 8 semitrozos de su primera instrucción larga y las siguientes; 5 en la rama del modo 2;
  **0** en el armado. `delta_unico` es `true` en las que se ejecutan (D-43au no aplica aquí).

### 4.2 Qué dicen esos bytes

`0x67DD32 ldr.w r3,[r4,#0x19c]` · `0x67DD36 cmp r3,#2` · `0x67DD38 bne #0x67dde8`
([`rea-autodisparador-20261213.md`](rea-autodisparador-20261213.md) §a.1). La rama del modo 2 empieza en
`0x67DD3A` y la del autodisparador en `0x67DDE8`, que pasa por `0x67DE2A` (`movs r1,#1` / `str.w r1,[r4,#0x1b4]`).
Medido: `0x67DD3A` sí, `0x67DE2A` no. **El `cmp` comparó 2.** Y el ajuste del Backup era `00` (§2.1).

Luego el valor que decide no es el del Backup: es el del campo `[+0x19c]`, y su único escritor en la región
del modelo es `pvt_ActionSetSelfTimerModefromBackup` `0x688684` (`0x68870A str.w r3,[r4,#0x19c]`, tras leer
`0x107010E` con `Bkup_Read` en `0x6886DA`). Ese campo se copia **una vez** (cuando esa acción corre) y a
partir de ahí el ajuste puede cambiar sin efecto. En `a5` su ventana dio 0 lecturas, pero se armó en
una base `0x8796A000` mientras la copia viva era `0x87E3A000` → **el cero no es concluyente** (D-43au de
la herramienta, no del invitado).

## 5. Lo que se descartó y por qué

1. **`ulog` como oráculo: no vale.** En `a3`, con `S2REQ` 1 y JPEG (o sea, la puerta ejecutándose con
   seguridad), el log del userland (0x10000 B de `0x83430000`, 300+ líneas) **no tiene ni una** de las cadenas
   de la cadena. `scripts/g57/autodisparador.py` las busca igualmente (`ulog_timer`) y salen vacías en las
   ocho corridas: se deja como control negativo, no como prueba.
2. **Arranque en frío: no llega.** `-global sony-a6000.warm-resume=off` → `warning: global
   sony-a6000.warm-resume has invalid class name` (y sigue con su valor). Metido en la cadena de `-M`
   (`a1`) el arranque se queda en `stage 1 (loader)` más de 240 s con la pantalla a 0. D-43ay.
3. **Ventanas de `0x40`: caras y tramposas.** Con cinco de `0x40` el vigilante del SoC venció a los 23,3 s
   (`serie-n`) y el pulso se perdió; además las páginas que se arman pueden ser **copias viejas** de `libObj`
   (tres bases distintas en `a5`, dos en `serie-n`, y el núcleo poniendo a cero una de ellas en
   `pc=0x4017C9A4`). Con `0x10` (y `0x30` para el tick) el coste baja a la cuarta parte y el pulso vuelve a
   funcionar: `a3`/`a5`/`a7` dan 1 JPEG. D-43ax.
4. **`a6`**: con las cuatro ventanas en una sola base, las páginas se reescribieron (0 búsquedas, 20-84
   escrituras) y `S2REQ` 0 → no se usa.
5. **La pantalla**: no se pulsa sin `viva()` (D-43x) ni sobre el menú de cuadrícula (D-43av). El aviso de
   fecha se cierra con la secuencia medida (`serie_435.ASISTENTE`); MENU = Cancelar rebota entre el aviso y
   la página de área (medido en `a2`) y no sirve.

## 6. Las tres preguntas

### 6.1 ¿Se arma y dispara el autodisparador? ¿Cuántas tomas y con qué intervalos?

**No se arma, y por tanto no hay serie.** Con `0x107010E = 00` en la copia de RAM (leído de vuelta), un pulso
de `S2` da **1 toma a los 2,0 s** con `S2REQ` 1 y `EXP_READY` 1 (`a3`, `a5`, `a7`), y las ventanas del armado
(`0x67DE2A`), del «TIMER START» (`0x66DE44`) y del tick (`0x67E2F6`) no ven **ninguna** ejecución. No hay
intervalos que medir porque no hay serie: el único JPEG es el del pulso.

La causa medida no es el ajuste sino su camino al objeto: `0x688684` copia `0x107010E` a `[+0x19c]` **cuando
esa acción corre**, y el valor que el `cmp` ve sigue siendo 2 (§4). Cambiar el Backup después no sirve; y en
el emulador no se ha medido que esa acción corra (0 lecturas, en una copia que no es la viva →
`NO_VERIFICADO`).

### 6.2 ¿El CMP `0x66DE44` ejecuta el camino del ack `(0x3100,0x753F)` y salen tres JPEG con `0x1D`?

**No, y el corte está antes.** `0x66DE44` es el que arma la cuenta *cuando llega* `(0x3100,0x753e)` y
`[+0x1b4] == 1`; sin armado no se le llama: 0 lecturas en `a4`/`serie-n` (y en `a4` su ventana, además, cayó
en una copia distinta de la viva). Con `Focus Bracket ×3` y paso Grueso (`a3`, ajustes leídos de vuelta
`0x107020E=01`/`0x107020F=02`): **1 JPEG**, `tramas_1d` **0**. Sin Focus Bracket (`a5`, `a7`): **1 JPEG**,
`tramas_1d` **0**. Es coherente con lo del 13-12 (una toma por pulso; el ack `0x753f` no llega) y añade que
en esta ruta el ack **ni se pide**.

### 6.3 ¿Hay que añadir el estado de la `ParamList` (`0x1200F017` como primer id ausente)?

**No se puede contestar con esta medida, y no hace falta para cerrar el corte**: el flujo no llega al volcado
de estado ni al despachador `0x691A10` porque no hay captura del objeto que los dispare (`0x66DE44` no corre).
La fila 14 se queda donde estaba (el dato que falta es el estado de la `ParamList`) y lo que añade esta
sesión es que **detrás de ese dato hay otro corte anterior**: el autodisparador.

## 7. Divergencias nuevas

| ID | Qué | Evidencia | Cómo se detecta |
|---|---|---|---|
| **D-43ax** | **La palanca `207` se arma sobre copias viejas de `libObj`** cuando el arranque es en caliente (`warm-resume`): en una misma corrida las ventanas del mismo módulo cayeron en bases `0x85358000` y `0x821DE000` (`serie-n`) y en tres bases distintas `0x87E3A000`, `0x8796A000` y `0x81DA2000` (`a5`), y la página de `0x66DE44` la puso a cero el núcleo (`escritura pa=0x8284be44 valor=0x0 cpu=0 pc=0x4017c9a4`) | `build/emu435/autodisp/serie-n/watch-caliente.txt`, `build/emu435/autodisp/a5/serie.json` → `bases` | `serie.json → bases._unica`: si `una_sola` es `false`, la corrida mezcla copias y hay que repetirla; las ventanas que comparten `pa`/`0x1000` y base son las que valen |
| **D-43ay** | **`warm-resume=off` no se puede pedir como propiedad global**: `-global sony-a6000.warm-resume=off` → `warning: global sony-a6000.warm-resume has invalid class name`; y en la cadena de `-M` el arranque en frío de esta NAND **no llega a la UI en 240 s** (`stage 1 (loader)`, pantalla a 0) | `build/emu435/autodisp/a1/vm/qemu.log` (9 líneas) | `grep "invalid class name" CARPETA/vm/qemu.log`; para el frío, `grep "stage 1 (loader)"` y ver si hay pantalla |
| **D-43az** | **La copia de RAM del Backup no sigue a `/setting/Backup.bin` del chip**: se escribió `107010E=00` y `10708FF=000003e8` (releído `igual: true`), y el invitado leyó `02` y `00000000`; con la misma NAND, `0x10708FF` sale `0` o `00c8b2d3` según la corrida | `build/emu435/autodisp/{serie-n,a3,a5,a7}/serie.json` → `ajustes_antes_del_disparo`; `build/emu435/autodisp/{escribeN,escribeR}.log` | comparar `setting_lee` de la NAND con `serie_435.lee_ajustes` de la corrida; si no coinciden, la palanca del chip no vale |
| **D-43ba** | **El autodisparador no se arma con el ajuste a `00`**: el `cmp r3,#2` de `0x67DD36` ve `[+0x19c] = 2` (rama del modo 2 ejecutada, armado no) y el único escritor de ese campo (`0x688684`) no se ha medido corriendo | `build/emu435/autodisp/a7/watch-caliente.txt` | ventanas de `0x67DD3A` (8/5 búsquedas) y `0x67DE2A` (0) en el mismo arranque del pulso, con la lectura de vuelta del ajuste |

## 8. Artefactos

| Qué | Ruta |
|---|---|
| Corrida decisiva (3 ventanas, puerta+rama2+armado) | `build/emu435/autodisp/a7/{serie.json,serie.jsonl,watch-caliente.txt,ulog.txt,vm/qemu.log}` |
| Control con `Focus Bracket ×3` y paso Grueso | `build/emu435/autodisp/a3/serie.json` |
| La que vio la puerta en la misma base que el armado (4 ventanas) | `build/emu435/autodisp/a5/{serie.json,watch-caliente.txt}` |
| Las que no valen (y por qué) | `build/emu435/autodisp/{serie-n,a1,a2,a4,a6}/` |
| Backup del chip, sus dos variantes y su relectura | `build/emu435/autodisp/{backup-origen.bin,backup-bak.bin,backup-N.bin,backup-R.bin,escribeN.log,escribeR.log}` |
| Resumen de las ventanas de las ocho corridas | [`reports/evidence/autodisparador-qemu-20261213/ventanas.json`](evidence/autodisparador-qemu-20261213/ventanas.json) |
| El guion y sus pruebas | `scripts/g57/autodisparador.py`, `tests/g57/test_autodisparador.py` (23 pruebas) |

## 9. Veredicto de la fila 15

**`DIFIERE`, causa `emulador`.** Ya no es un `NO_VERIFICADO`: se ha medido y el emulador **no** reproduce el
autodisparador ni con el ajuste puesto a `00` en la copia que el invitado lee. La causa está acotada: el
`cmp r3,#2` de `0x67DD36` lee el campo `[+0x19c]` del objeto, que solo escribe
`pvt_ActionSetSelfTimerModefromBackup` (`0x688684`); en el emulador el campo sigue en 2 (rama del disparo
directo ejecutada, armado no, misma copia y mismo milisegundo) y no se ha medido esa acción corriendo.

Lo que sigue faltando es **de cámara**: el valor de `0x0107010E` y del intervalo `0x010708FF` en el instante
de pulsar (estado de ejecución, no está en ningún binario;
[`pedido-datos-camara-20261212.md`](pedido-datos-camara-20261212.md) §7). Lo que sigue faltando es **de
emulador**: que `0x688684` corra cuando el ajuste cambia (o quién más escribe `[+0x19c]`), y de dónde sale la
copia de RAM del Backup (D-43az).
