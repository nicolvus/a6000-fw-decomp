# Quién pone `[+0x19c]` en 2: el constructor del objeto, y por qué el ajuste no llega hasta él

15-12-2026. Continúa [`autodisparador-backup-20261214.md`](autodisparador-backup-20261214.md) §5 y cierra
el objeto único de la sesión: **quién escribe `[+0x19c]` del objeto de `libObj`** cuando vale 2, para
poder decidir la fila 15 de [`fidelidad-emulador-cfw-20261212.md`](fidelidad-emulador-cfw-20261212.md) sin
pedirle nada a la cámara. Sin cámara física, sin push. Tres corridas de la máquina completa
(`build/emu435/autodisp/{m1-arma-tardia,m2,m3}`), una QEMU a la vez, `sh scripts/agent/pesado.sh -m 4G`,
QEMU apagada al acabar. El motor es `$A6000_COMPLETO=~/.cache/a6000-emu/emu-fidelidad` (el árbol con el
parche `211`; el otro, `~/.cache/a6000-emu/completo`, no lo tiene y contesta
`Property 'sony-a6000-machine.backup-carga' not found`, `build/emu435/autodisp/m1/vm/qemu.log:2`).

## 1. En diez líneas

1. **El 2 está en los bytes y lo escribe el constructor del objeto.** `pvt_Action*` de `libObj`
   `0x69CF4C` llama al relleno del estado del autotemporizador `0x68C62A` con
   `r0 = objeto + 0x19C` (`add.w r0, r5, #0x19c` en `0x69CFD2`, `bl` en `0x69CFD6`), y ese relleno
   hace `movs r2,#2` (`0x68C62C`) seguido de `str r2,[r0]` (`0x68C632`): **`[+0x19c] = 2`** = «sin
   autotemporizador». Es el valor por defecto de un bloque de **0x29 B** (modo, intervalo, REPEAT,
   modo de avance y 0x25 B constantes).
2. **La pulsación no escribe el campo: lo lee.** En `pvt_ActionExeCaptureStart` (`0x67DBF0`) los dos
   únicos accesos son lecturas: `ldr.w r3,[r4,#0x19c]` (`0x67DD32`, la que decide) y `0x67DE8C` (la que
   pasa el modo al pedido `0x3100,0x753E` en el camino del armado). El `cmp r3,#2` / `bne 0x67DDE8` de
   `0x67DD36` / `0x67DD38` manda al armado (`0x67DE2A`) cuando el campo **no** vale 2.
3. **El campo lo escriben doce instrucciones de ocho funciones, todas del invitado** (§2): el
   constructor y siete rellenos de «vuelta a los valores por defecto»; solo **dos** escriben un ajuste: `0x68870A` (camino del Backup,
   `pvt_ActionSetSelfTimerModefromBackup` `0x688684`) y `0x689AAC` (camino de la ParamList `0x149`,
   `pvt_ActionSetSelfTimerMode` `0x6899DC`).
4. **Los dos caminos son acciones del despachador `0x69C608`** (tabla `0x69C618`, 151 casos):
   **`0x31` → `0x69ABB4` → `0x68B4BC` → `0x688684`** y **`0x2a` → `0x69AA80` → `0x689F44` → `0x6899DC`**.
   La pulsación es la acción **`0x0f`** → `0x699F94` → `0x67DBF0` (§3).
5. **Medido en `m3`** (seis ventanas, las seis con el **prólogo comprobado contra el fichero**): la
   puerta se ejecuta en los dos pulsos (`pa=0x8B1BEBF0`, `pc=0x06084BF0`, `cpu=3` a los 21 419 ms y
   `cpu=2` a los 55 125 ms), y `0x67DE2A` (armado), `0x68B4BC` (acción `0x31`), `0x68870A` y `0x689AAC`
   hacen **0 búsquedas cada uno**: la rama del autodisparador no se toma y **ningún escritor del campo
   corrió** en la ventana medida (§4).
6. **El bloque de estado en la DDR es el del constructor, no el del Backup**: `modo 2`, `intervalo 0`,
   `REPEAT 0` en las **tres** lecturas (antes del pulso, tras el dial, después del pulso) y en **una**
   copia estable, `pa=0x843CD62C` (`build/emu435/autodisp/m3/serie.json` → `estado`). Si `0x688684`
   hubiera corrido con el Backup del chip (`107010E=00`, `10708FF=1000`) el intervalo sería `0x3E8`, y
   no lo es.
7. **El Backup real del chip dice `107010E = 02`** (`build/emu435/autodisp/backup-origen.bin`, releído
   `igual: true`). Con ese valor, **las dos ramas posibles dan 2**: si la acción `0x31` corre, el objeto
   copia `02`; si no corre, se queda el 2 del constructor. O sea: **la rama directa que mide el emulador
   es la correcta para esta cámara**, y el `00` de las corridas anteriores era una escritura del arnés
   en RAM, que no es una operación de la cámara.
8. **Y esa escritura no sobrevive porque la pisa el invitado**: en la misma corrida, y sin ningún
   `qom-set /machine backup`, la copia de RAM lee `107010E=02` y `10708FF=00c8b2d3` en el momento de
   pulsar (`m3/serie.json` → `ajustes_antes_del_disparo`) aunque el fichero del chip tiene
   `00`/`000003e8`: el invitado **reescribe la copia de RAM** con su propio estado al arrancar (el mecanismo exacto —qué
   acción guarda— queda como inferencia: lo medido es que el valor no es el del fichero). Es el `02`
   que quedó `NO_VERIFICADO` en `EMU-BACKUP-ORIGEN`: no es DDR vieja ni el modelo, es el guardado del
   invitado con el objeto en su valor por defecto.
9. **El disparador es estado de ejecución**: quién pone el 2 está en bytes (constructor) y por qué no
   llega el 0 también (las acciones `0x31`/`0x2a` no se despachan en este invitado). No hay nada que
   corregir en el modelo; lo que falta es un dato de ejecución de la cámara (§6).
10. **Fila 15: `EXPLICADO`, causa `ejecución`** (§7). Queda `NO_VERIFICADO` solo la serie de 10 s en
    QEMU, con su orden de solo lectura exacta.

## 2. Quién escribe `[+0x19c]`, en bytes

El campo es la primera palabra del estado del autotemporizador del objeto. El bloque son **0x29 B** que
deja el relleno `0x68C62A` (`movs r2,#2` en `0x68C62C`, `str r2,[r0]` en `0x68C632`; después
`str r4,[r0,#0x10]`, `[r0,#0x14]` = 1, `str r2,[r0,#4]`, `[r0,#8]` = 0, `str r1,[r0,#0xc]` = 0xA,
`[r0,#0x18]` = 0, `str r4,[r0,#0x1c]` con `r4 = -1`, `[r0,#0x20]` = 0, `[r0,#0x24]` = 0xA y
`strb r2,[r0,#0x28]` = 0; bytes del fichero `02 22 01 24 0a 21 02 60 …`).

| Sitio (VA) | Función | Qué escribe | Cómo se alcanza |
|---|---|---|---|
| **`0x69CFD6`** | **constructor `0x69CF4C`** | bloque completo con **modo 2** | creación del objeto |
| `0x66DEC6` | `0x66DE44` | bloque completo (modo 2) | el «TIMER START» del ack `0x753F` |
| `0x67DB3E` | `0x67DA78` (pedido `0x3100,0x753E`) | bloque completo (modo 2) | vuelta del pedido de captura |
| `0x67DEBC` (copia en `0x67DEC2`) | `0x67DBF0` (puerta) | bloque completo (modo 2) | rama «ya armado» (`[+0x1b4]==1` o `[+0xae8]==1`) |
| `0x67E026`, `0x67E0C0`, `0x67E120` (copias en `0x67E0C6`/`0x67E126`) y el store `0x67E150` | `0x67DFF8` (`pvt_ActionExeSelfTimerCountDownCancel`) | bloque completo + el modo | cancelación de la cuenta |
| `0x67E34A` (copia en `0x67E350`) | `0x67E234` (`pvt_ActionSelfTimer`, tick) | bloque completo (modo 2) | fin de la cuenta con `REPEAT=0` |
| `0x6886A2` + **`0x68870A`** | `0x688684` (`…ModefromBackup`) | bloque + **modo/intervalo/REPEAT del Backup** | acción **`0x31`** → `0x68B4BC` → `0x68B608` |
| **`0x689AAC`** | `0x6899DC` (`pvt_ActionSetSelfTimerMode`) | **solo el modo**, de la ParamList `0x149` | acción **`0x2a`** → `0x689F44` → `0x68A114` |

Los dos stores «de ajuste» son un `str.w r3,[r4,#0x19c]` idéntico (`c4 f8 9c 31`):
`build/cfw435/stage/files/lib/libObj.so` en `0x68870A` y en `0x689AAC`. El del Backup escribe **2**
cuando la lectura del ajuste falla (`0x6886E0 movs r3,#2` tras `cbz r0`) y el valor leído cuando sale
bien; el de la ParamList escribe lo que traiga el mensaje.

Ninguna de las doce es la pulsación: `0x67DBF0` solo **lee** el campo (`0x67DD32`). El 2 que se
mide al pulsar es, por tanto, **el del constructor** mientras ninguno de los otros siete corra.

## 3. Por qué el ajuste no llega al objeto: el despachador

`0x69C608` es el despacho de acciones del objeto (`tbh [pc, r1, lsl #1]` con `cmp r1,#0x96`; tabla de
151 medias palabras en `0x69C618`, cuerpos `pop.w {r4,r5,r7,lr} ; b.w destino`). Resuelto caso por caso
(`/tmp/ramas.py` sobre los bytes del módulo), los cuatro casos que importan aquí:

| Acción | Cubo de la tabla | Destino | Qué es |
|---|---|---|---|
| **`0x0f`** | `0x69C7BE` | `0x699F94` → **`0x67DBF0`** | la pulsación (`pvt_ActionExeCaptureStart`) |
| `0x25` | `0x69C86E` | `0x69A82C` → `0x67E234` | el tick del autotemporizador |
| **`0x2a`** | `0x69C896` | `0x69AA78` → **`0x689F44`** | ParamList `0x149` → `[+0x19c]` |
| **`0x31`** | `0x69C8CE` | `0x69ABB4` → **`0x68B4BC`** | restaura los ajustes del Backup → `0x688684` |

`0x68B4BC` es la restauración completa: monta la lista de ajustes, recorre 67 pares
(`[r8,#0x770]`/`[r6,#0x444]`), y **al final, sin condición, `bl 0x688684`** (`0x68B608`); después fija
`[+0x1c8] = 2` y avisa. O sea: **si la acción `0x31` se despacha, `0x688684` corre siempre.** Y al revés:
si `0x688684` no corre, la acción `0x31` no se despachó.

## 4. La medida: `build/emu435/autodisp/m3`

Corrida: NAND de `m1` (`camara.nand`, con `/setting/Backup.bin` en `107010E=00`, `10708FF=000003e8`,
`sha256 d0ac6c08…`, releído `igual: true`) y `backup-chip.bin` con esos mismos bytes; **sin ningún
`qom-set /machine backup`**, `--fb` (Focus Bracket ×3, paso Grueso), `--rtc-vivo`, seis ventanas
(`puerta_0x67dbf0`, `arma_0x67de2a`, `restaura_0x68b4bc`, `store688_0x68870a`, `store689_0x689aac`,
`ctor_0x69cfd6`), dos pulsos con un giro de dial en medio, y el barrido del bloque de estado antes del
primer pulso, tras el dial y después del último pulso.

### 4.1 Las ventanas, con el prólogo comprobado

`build/emu435/autodisp/m3/watch-caliente.txt` y `m3/serie.json` → `copia_viva` (cada ventana leída de la
DDR y comparada con los bytes del fichero):

| Ventana | PA armada | Prólogo | Búsquedas | Ejecutada |
|---|---|---|---|---|
| `0x67DBF0` puerta | `0x8B1BEBF0` | **sí** | **16** (2 pulsos) | **sí** |
| `0x67DE2A` armado | `0x8B1BEE2A` | sí | 0 | no |
| `0x68B4BC` acción `0x31` | `0x87B4C4BC` | sí | 0 | no |
| `0x68870A` store del Backup | `0x87B4970A` | sí | 0 | no |
| `0x689AAC` store de la ParamList | `0x87B4AAAC` | sí | 0 | no |
| `0x69CFD6` constructor | `0x8740FFD6` | sí | 0 | **no concluyente** (el objeto se construyó antes de armar) |

Los dos accesos de la puerta, con su CPU y su PC (`0x06084BF0` = base del módulo `0x05A07000` +
`0x67DBF0`, la misma base que la corrida del 13-12):

```
21419 ms lectura pa=0x8b1bebf0 tam=2 valor=0xb5f0 cpu=3 pc=0x06084bf0
21419 ms lectura pa=0x8b1bebf2 tam=2 valor=0xb097 cpu=3 pc=0x06084bf2
55125 ms lectura pa=0x8b1bebf0 tam=2 valor=0xb5f0 cpu=2 pc=0x06084bf0
55125 ms lectura pa=0x8b1bebf2 tam=2 valor=0xb097 cpu=2 pc=0x06084bf2
```

`valor=0xb5f0` son los dos primeros bytes de `0xf0 b5 …` = `push {r4,r5,r6,r7,lr}`: la ventana mira
la instrucción que dice mirar. **Cero escrituras** en las seis ventanas en toda la corrida
(`grep -c escritura m3/watch-caliente.txt` = 0).

### 4.2 El campo `[+0x19c]`, leído de la DDR

`bloque_estado()` barre `0x80000000`-`0x90000000` buscando las dos formas del bloque de 0x29 B (la del
constructor, `modo 2`; y la del Backup, `modo 0` con intervalo 1000) y devuelve el modo, el intervalo y
el REPEAT de cada aparición:

| Momento | Apariciones | `modo` | `intervalo` | `REPEAT` |
|---|---|---|---|---|
| antes del pulso | 2 (`0x843CD62C`, `0x8746294C`) | 2 y 2 | 0 y 0 | 0 y 0 |
| tras el dial (A→P) | 1 (`0x843CD62C`) | 2 | 0 | 0 |
| después del pulso | 1 (`0x843CD62C`) | 2 | 0 | 0 |

La copia estable (`0x843CD62C`; el objeto se derivaría como `0x843CD490` por `pa − 0x19C`, **inferencia
declarada**) tiene **exactamente** los valores del constructor. La segunda aparición (una copia muerta en
la pila, la misma que vio la corrida `r1` en `0x87581684`) desaparece en la segunda lectura. **El valor
`00` del Backup no ha llegado al campo en ningún momento**, y el intervalo `0x3E8` del fichero tampoco:
si `0x688684` hubiera corrido, el intervalo sería 1000 aunque el modo fallara.

### 4.3 Las dos pulsaciones

| Medida | Valor | Ruta |
|---|---|---|
| pulsos | 1 a `t=0,0 s`, 2 a `t=33,7 s` (con `mode-dial 5` y `3` en medio) | `m3/serie.json` → `pulsos` |
| `S2REQ` / `EXP_READY` | **2 / 2** | `m3/serie.json` → `disparos` |
| JPEG | **1**, a los 4,0 s del primer pulso | `m3/serie.json` → `jpegs` |
| armado / tick / emisor | 0 / 0 / 0 | `m3/serie.json` → `watch` |
| ajustes en la copia de RAM al pulsar | `107010E=02`, `10708FF=00c8b2d3` (¡no el fichero!) | `m3/serie.json` → `ajustes_antes_del_disparo` |
| `tramas_1d` | 0 | `m3/serie.json` → `tramas_1d` |

El segundo pulso pide captura (`S2REQ` 2) pero no deja JPEG: el giro de dial A→P deja al invitado en un
estado en el que `S2` no completa la toma. No afecta a la conclusión (el campo sigue en 2 y el armado no
corre en ninguno de los dos), y queda anotado como límite de la corrida.

## 5. Lo que esto corrige del modelo y del instrumento

1. **Nada que corregir en el modelo en esta fila.** El `2` es del invitado (constructor) y el `0` no
   llega porque no se despachan las acciones `0x31`/`0x2a`. La palanca `211` funciona (log
   `211 Loader3: Backup de … (BK4)` en `m3/vm/qemu.log:5`), pero el propio invitado **guarda** su estado
   encima a los pocos segundos: por eso el arnés lee `02`/`00c8b2d3` al pulsar aunque el chip diga
   `00`/`000003e8`. Consecuencia práctica: **`--modo ram` (escribir el Backup en caliente) no puede medir
   la rama del autodisparador**; el ajuste tiene que llegar por la acción `0x31` o por la ParamList.
2. **D-43ax, corregida la premisa.** «Tres copias de `libObj` en la misma corrida» no es lo que pasa: lo
   que hay es **una copia física por página** (las páginas del módulo vienen del caché de fichero y no
   son contiguas). En `m3`, las seis ventanas dieron seis PA con desplazamiento de página correcto
   (`0xBF0`, `0xE2A`, `0x4BC`, `0x70A`, `0xAAC`, `0xFD6`) y `pa − off` salió distinto en cada una
   (`0x8AF00000`, `0x874C0000`, …) sin que eso signifique «otra copia». Por eso el cero solo vale con
   dos comprobaciones, que ahora hace el arnés (`autodisparador.copia_viva`):
   **prólogo igual al fichero** y **una sola PA ejecutando la puerta**. Lo que sí sigue abierto es
   D-43au: una página puede cambiar de dueño dentro de la corrida, y entonces el prólogo deja de casar.
3. **D-43az / `EMU-BACKUP-ORIGEN`, cerrado el `02`**: el `02` y el `00c8b2d3` de las corridas del arnés
   los escribe el **invitado** al guardar su estado (medido en `m3`, sin ninguna escritura del arnés).
   No es DDR heredada ni el `Backup.bak`.
4. **El instrumento**: las ventanas de 0x10 B se pueden armar sobre una coincidencia espuria (en `m3` no
   pasó; en la primera corrida, `m1`, el arnés las dio por buenas sin comprobar el prólogo). El prólogo
   contra el fichero es lo que separa «la ventana mira la función» de «mira 16 bytes que se parecen».

## 6. Orden de solo lectura para la cámara (lo único que queda)

Nada de esto se puede sacar de un binario: es **estado de ejecución**. Con la cámara, un solo arranque y
un pulso, con `107010E = 00` puesto **desde el menú** (no editando el Backup):

1. **`0x69C608` con `r1 = 0x31`** (o, más barato, `0x68B4BC` en `0x68B4BC`): ¿se despacha la
   restauración de ajustes en el arranque? Es el único camino a `0x688684`.
2. **`0x68B4BC` → `0x68B608` → `0x688684`**: ¿corre, y con qué valor de vuelta de
   `Backup_read(0x0107010E)`?
3. **`0x6899DC`** al cambiar el autotemporizador en el menú (acción `0x2a`, ParamList `0x149`): ¿escribe
   el 0?
4. **`[+0x19c]` del objeto en el instante de pulsar** (y `[+0x1a0]`/`[+0x1a4]`), con el ajuste ya puesto
   en el menú; y **el mismo bloque** en la copia de RAM de `0x82EC0000` (`0x107010E`, `0x10708FF`) para
   ver el orden restauración ↔ guardado.
5. Si además se quiere cerrar la serie de 10 s (fila 14), los contadores del tick: `[+0x1b4]` (armado)
   en el pulso y `[+0x1b8]`/`[+0x1bc]` en cada tick.

Con (1)-(4) la fila 15 pasaría de `EXPLICADO` a `IDÉNTICO` si el invitado de la cámara despacha `0x31` y
el campo vale 0 en el pulso.

## 7. Veredicto de la fila 15

**`EXPLICADO`, causa `ejecución`.** El emulador no arma el autodisparador porque el objeto **nace con
`[+0x19c] = 2`** (constructor `0x69CF4C` → `0x68C62C`/`0x68C632`) y las dos únicas acciones que lo refrescan
con un ajuste (`0x31` desde el Backup, `0x2a` desde la ParamList `0x149`) no se despachan en este
invitado: medido, `0x68B4BC` y los dos stores `0x68870A`/`0x689AAC` hacen 0 búsquedas con el prólogo
comprobado, y el bloque de estado conserva los valores del constructor en tres lecturas. Además, el
Backup **real** del chip dice `107010E = 02`, así que con ese Backup el 2 también es el valor de la
cámara: la rama directa medida (un pulso = un `S2REQ`, un `EXP_READY` y un JPEG a los 4,0 s) es la
**correcta**, y el `00` de las corridas del 13-12 fue una escritura del arnés en la copia de RAM, que el
invitado pisa al guardar su estado. Queda `NO_VERIFICADO` **solo** la serie de 10 s dentro de QEMU
(exige que el ajuste llegue al objeto), con la orden de solo lectura de §6.

## 8. Artefactos

| Qué | Ruta |
|---|---|
| Corrida decisiva (6 ventanas, prólogo comprobado, 2 pulsos, 3 barridos del bloque) | `build/emu435/autodisp/m3/{serie.json,serie.jsonl,watch-caliente.txt,vm/qemu.log}` |
| NAND y Backup del chip usados (modo 00, intervalo 1000 ms) | `build/emu435/autodisp/m3/{camara.nand,backup-chip.bin}` |
| Corrida con armado temprano (línea de tiempo del paginado del módulo) | `build/emu435/autodisp/m1-arma-tardia/{serie.json,serie.jsonl,watch-caliente.txt}` |
| Corrida que no llegó a la pantalla de disparo en 240 s (con otra NAND recién preparada) | `build/emu435/autodisp/m2/{serie.json,serie.jsonl,vm/qemu.log}` |
| Arnés: atribución por copia, prólogo y sonda del campo | `scripts/g57/autodisparador.py` (`copia_viva`, `bloque_estado`, `patron_bloque`, `arma_con_reintento`), `scripts/g57/serie_435.py` (`analiza_watch` → `copias`) |
| Pruebas | `tests/g57/test_autodisparador.py`, `tests/g57/test_serie_435.py` |
