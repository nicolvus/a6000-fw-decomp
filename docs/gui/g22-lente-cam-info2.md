# G22-LENTE — qué espera av-cam para aceptar el disparo (`CAM_INFO2`) y veredicto medido (26-11-2026)

Origen: [G22-LENTE](../PENDIENTES.md) / [g85 §«Consecuencia para la VM»](g85-plan-trazas-camara-vm.md).
Todo lo de aquí es **estático sobre bytes** (`analysis/rea-independent/input/av-cam.bin`, fw 3.21,
sha256 `b60c845c…56bb9`, base de carga **`0x43541000`**, `file-offset = addr − 0x43541000`) o **medido en la
LIRO VM (Unicorn, sin QEMU)**. Ninguna cámara, ningún flasheo, ningún QEMU.

Etiquetas: `VERIFICADO` = leído en bytes/instrucciones y comprobado con test; `MEDIDO` = contador de la VM.

---

## 1. Resumen en cinco líneas

1. Lo que av-cam espera no es una trama: es el **objeto de evento 0x17, bit `0x1000`**, con un plazo de
   **6 ms** (`twai_flg` de 5 argumentos en `0x436e2d90`).
2. Quien enciende ese bit es **código de av-cam** (`set_flg(0x17, 0x1000)` en **`0x436e2c3c`**), no un DMA ni
   otro núcleo: es el único sitio del binario que toca el objeto (barrido completo de los 28 096 patrones
   `ldr rX,[pc]+add rX,pc`).
3. El disparo **ya se acepta con el arnés actual**: con `objetivo.py` instalado av-cam contesta
   `0x3003` (`00 f000 …`), `0x302a`, `0x401b`, `0x4036` y `0x4049`; **sin** `objetivo.py` no contesta `0x3003`.
4. Inyectar el evento desde el puente (`AVCAM_LENTE=1`, opt-in ya implementado) **no cambia ninguna
   respuesta**: 542 entradas a la espera y 181 plazos agotados, mismas respuestas y mismo paso (59).
   Forzar el «estado sin objetivo» va en dirección **contraria**: quita la única `0x3003` que hay.
5. El eslabón que sigue **no es la lente**: `0x3000` y `0x3024` no se contestan porque el secuenciador
   `[0x43ede338]` se queda en **59 (`0x3b`)** y esas peticiones solo se reconocen en los pasos 8 y
   0x52–0x54/0x5d de la tabla `0x43ffdd28` (§5).

---

## 2. La espera de `CAM_INFO2` (VERIFICADO)

Función **`0x436e2cf8`–`0x436e2e31`** (314 B; desensamblado completo en
`reports/evidence/g22-lente-20261127/estatico-espera-cam-info2.txt`). Entra por un único `b.w` desde
`0x436e83ca` y **solo si `[0x43fea32c] == 1`** (bandera «montura comunicada»; 32 lecturas en el binario):

```
436e8398  ldr r3,[pc,#0x20] ; add r3,pc → 0x43fea32c
436e839e  ldr r3,[r3] ; cmp r3,#1 ; bne salir
436e83ca  b.w 0x436e2cf8        ; tail call a la espera
```

Dentro, en orden:

| Dirección | Bytes | Qué hace |
|---|---|---|
| `0x436e2cfe` | `fdf719fe` | `bl 0x436e0934`: puerta de sincronización (`ctx+0x16`, la pone `0x436e1134`); si 0, sale |
| `0x436e2d06` | `fdf721fd` | `bl 0x436e074c`: **`PowMode` debe ser 5** |
| `0x436e2d12` | `2b78 012b` | `ldrb r3,[r5]` con `r5 = 0x43f92870`; si vale 1 → reinicia la supervisión: `+0x188(0x17)`, `clr_flg(0x17,0xFFFFEFFF)` (`0x436e2d20 mvn r1,#0x1000`), `[0x43f92870]=0`, `+0x190(0x17)` |
| `0x436e2d32/36/3c` | — | compara contadores (`0x43ad9d2a`, `0x43ad9d54`, `0x436e190c`): sin cambio, sale |
| `0x436e2d48–56` | — | `t = (0x43ad5fba() − [0x43e811dc]) >> 1 + 0x1F4`; `0x4355faf0(t)` → unidades del temporizador (en la traza: `0xBB5 → 3`) |
| `0x436e2d5e–74` | — | siembra el byte `[0x43f92847]` con `[[0x440210c4]+0xF]`, **9 si es 0** (lo es en 3.21), y lo deja como plazo restante |
| **`0x436e2d80`** | `4ff48051` | `mov.w r1,#0x1000` — **patrón esperado** |
| **`0x436e2d84`** | `1720` | `movs r0,#0x17` — **objeto de evento** |
| `0x436e2d86` | `0122` | `movs r2,#1` — modo `TWF_ORW` |
| `0x436e2d8c–8e` | `0093 03ab` | 4.º arg = `sp+0xC` (`&flgptn`), 5.º arg en pila = plazo restante |
| **`0x436e2d90`** | `7ef626f8` | `bl 0x43560de0` → veneer de la tabla de operaciones del driver: `[[0x44020048]+0x14]+0xA4` |
| `0x436e2d9a` | `10f1320f` | `cmn.w r0,#0x32` ⇒ **`E_TMOUT` (−50)** |
| `0x436e2da0–dc` | — | `[0x43f61870] = 1`, `u16 [0x43f61872]++`, informe AM `0x125` y log `[MOUNT_ERROR]: [BL]CAM_INFO2_RCV_WAIT_TIMEOUT_ERR[Timer=%d(ms)][ErrCnt=%d]` |
| `0x436e2dde–f8` | — | otro error: `[BL]CAM_INFO2_RCV_WAIT_TWAI_ERR ercd=%d` |

Cadenas (cuerpo en `0x43C97054` y `0x43C9709F`; el prefijo `[MOUNT_ERROR]: ` está 15 B antes, en
`0x43C97045`):

```
0x43C97045  "[MOUNT_ERROR]: [BL]CAM_INFO2_RCV_WAIT_TIMEOUT_ERR[Timer=%d(ms)][ErrCnt=%d]"
0x43C97090  "[MOUNT_ERROR]: [BL]CAM_INFO2_RCV_WAIT_TWAI_ERR ercd=%d"
```

**El «6 ms» del log real queda explicado (MEDIDO).** En la traza de la primera entrada
(`reports/evidence/g22-lente-20261127/traza-primera-espera.json`): `[0x43f92847]` nace en 9, la fórmula
da 3005, `0x4355faf0` lo convierte a **3**, el byte baja a **9 − 3 = 6** y ese 6 viaja como plazo y como
`Timer=%d`. Es el mismo `Timer=6(ms)` que registra la cámara real.

### 2.1 Quién enciende el bit (VERIFICADO)

Sitios que usan el **objeto de evento `0x17`** en todo el binario (barrido de todos los llamantes de los
veneers de la tabla de operaciones, con `r0 = 0x17`):

| Dirección | Llamada | Papel |
|---|---|---|
| **`0x436e2c3c`** | `17 20 4f f4 80 51 7e f6 b1 f8` → `set_flg(0x17, 0x1000)` | **«CAM_INFO2 recibido»** |
| `0x436e2b7c` | `clr_flg(0x17, 0xFFFFEFFF)` + `0x436e2380` | resetea el objeto y fija `0x43e812e4` |
| `0x436e2d24` | `clr_flg(0x17, 0xFFFFEFFF)` | reinicio de la supervisión (§2) |
| `0x436e2d90` | `twai_flg(0x17, 0x1000, 1, &flg, 6ms)` | la espera |

Las dos ramas viven en la máquina de estado que mira `0x436e2374()` dentro del analizador de recepción
`0x436e2678`:

```
436e2b48  bl 0x43ad9d54 / bl 0x436e190c ; cmp      ; ¿contador nuevo?
436e2b58  bl 0x436e2374 ; cmp r0,#0 ; beq 0x436e2c3c  → set_flg(0x17,0x1000)
436e2b60  bl 0x436e2374 ; cmp r0,#1 ; bne salir ; b 0x436e2b7c → clr_flg + fija 0x43e812e4
```

**No hay un quinto sitio.** Ese objeto de evento no lo enciende ningún `set_flg` de fuera del módulo de
montura, ni hay escritura de CPU en `0x43f92847`/`0x43f6187x` desde otro punto.

---

## 3. `CAM_INFO2` **no** es la trama de mando `0x17` (VERIFICADO)

Dos números iguales con significados distintos; conviene no mezclarlos:

* **Objeto de evento `0x17`** (`μITRON`): lo de §2, interno.
* **ID de mando `0x17`** de la montura: una trama recibida con `buf[5] == 0x17` se desvía en
  `0x436e2c34` (`17 2b 7f f4`: `cmp r3,#0x17 ; bne.w`) a `0x436e2a50`, que registra
  `[MOUNT_DEBUG]: [BL ERR]LENS ERR` (`0x43C96F79`) y limpia el búfer.

La tabla de descriptores de la montura, `{u16 id, u16 size, u16 extra}` de 6 B, está **en la imagen** en
**`0x4401CA4A`** (entrada *k* = id *k*; la lee en runtime el puntero `[0x43fea2a0]` y es la que usa
`objetivo.py`):

| id | `size` (lo que el cuerpo envía) | `extra` (lo que recibe, ID incluido) | nombre |
|---|---|---|---|
| `0x08` | 9 | `0xCA` = 202 | `ATTACH_INFO2` (`0x436e5dd8` escribe el ID 8 y 9 B de carga) |
| `0x09` | 5 | 12 | `STARTUP_INFO` |
| `0x0A` | 17 | 17 | `CS_CREDIT` (el manejador copia 17 B: `0x436e505c`) |
| `0x0B` | 3 | 3 | `CS_POWER` |
| `0x0C` | 2 | 2 | `UART_HZ` |
| `0x0D` | 2 | 2 | `SYSTEM_HZ` |
| `0x10` | 2 | 2 | `CS_RESET` |
| **`0x17`** | **0** | **3** | no lo envía el cuerpo nunca; recibirlo = `LENS ERR` |

Tabla completa (1…0x21) en `reports/evidence/g22-lente-20261127/estatico-tabla-descriptores.txt`. Las
filas `0x08/0x0A` cuadran byte a byte con lo que `scripts/gui/avcam/objetivo.py` ya emula, lo que sirve de
ancla independiente de la tabla.

---

## 4. Qué canal lo entrega: corrección a g85

g85 §«Consecuencia para la VM» dice «la respuesta `CAM_INFO2` llega por DMA con plazo de 6 ms» y de ahí
salió la opción (a) «respuesta `CAM_INFO2` por DMAC8». Lo medido dice otra cosa:

* lo que tiene plazo de 6 ms y se agota en el log es **la espera de un evento interno** (§2), no una
  transferencia;
* el evento lo enciende **código de av-cam** (§2.1), no un periférico;
* lo que llega por el **PL011 de la montura** (`0xf2001000`, dos referencias en av-cam: `0x43a1c320` y
  `0x43a1c6b4`) son las tramas del objetivo, que valida el analizador `0x436e2678`
  (`0xF0`/`0x55`, checksum `0x43ada0a8`, `DATASIZE` por el descriptor del canal, `commtype` 1/2/3) y
  despacha por ID;
* las bases del **DMAC PL080** (`0xf0102000`/`0xf0103000`, tabla en `0x43947524`/`0x43947528`) son el
  mecanismo de RX del UART de la montura (es lo que modela `montura.py` y lo que documenta
  `objetivo.py` al recibir), **no** un camino propio de `CAM_INFO2`.

**Estado:** la frase de g85 queda **corregida**; lo que era `INFERENCIA` («la respuesta llega por DMA») no
se sostiene con los bytes. `[DMAC8] pbl_dmac_open()/close()` del log real sigue sin identificar con su
base (en la imagen hay dos bases de PL080 y una tabla de 2 entradas; no se ha podido atar el `8` del log a
una de ellas sin runtime).

---

## 5. Qué se midió en la LIRO VM (sin QEMU) y qué significa

Camino del arnés: **EE_START (14 órdenes) + S1 (8) + S2 (`0x4044`)** de `tests/avcam_ee_start.json` y
`tests/avcam_s1_s2.json`, 24 443 ms virtuales. Tres variantes con el mismo camino:

| variante | entradas a la espera | `set_flg` de av-cam | esperas `E_OK` / `E_TMOUT` | `0x3003` | montura `[0x43e81240]` | paso `[0x43ede338]` |
|---|---|---|---|---|---|---|
| **por omisión** (`objetivo.py`) | 540 | 64 | 21 / 175 | **`15: 00f000000…`** | `0xf1` | 59 |
| `AVCAM_LENTE=1` (inyección) | 542 | 23 | 17 / 181 | `15: 00f000000…` | `0xf1` | 59 |
| **sin `objetivo.py`** | 581 | 0 | 0 / 0 | **ninguna** | `0xff` | 59 |

(`[RelMgr+0xbe8]` = `0xfbffffff` y ranuras 0–2 = `0, 0, 0` en las tres: ver §5.1.)

Lectura:

1. **El disparo se acepta hoy.** `0x3003` sale con resultado 0 (`00 f000 …`) y le acompañan `0x302a`,
   `0x401b`, `0x4036` y siete `0x4049`. No hace falta ni emular la trama ni cambiar el estado.
2. **La lente sí es necesaria, pero ya está puesta.** Sin `objetivo.py` la montura nunca pasa de `0xff` y
   av-cam **no contesta** `0x3003`: la premisa de partida («barrera = ausencia de objetivo») era cierta y
   está resuelta por el objetivo emulado (487 tramas) desde T33/T35.
3. **`CAM_INFO2` no es la puerta.** Con la espera agotándose 175 veces el disparo se acepta igual; e
   inyectar el evento deja todo igual (mismas respuestas, mismo paso, montura `0xf1`). La inyección,
   además, perturba: baja los `set_flg` propios de 64 a 23.
4. **Forzar el «estado sin objetivo» (opción b) rompería el arnés**: es la tercera fila.

### 5.1 El eslabón que sí queda (no es la lente)

Dos eslabones, los dos ajenos a la montura:

**(1) La petición de captura de S2 se deniega en RelMgr.** Medido al final del camino
(`reports/evidence/g22-lente-20261127/vm-con-objetivo.json`):

| Dato | Valor medido | Qué significa |
|---|---|---|
| `[RelMgr+0xbe8]` (`0x43ea03ec`) | `0xfbffffff` | factores de bloqueo 6 (`0x40`) y 26 (`0x4000000`) **liberados** (permitir exige `0xffffffff`) |
| ranuras 0–2 (`+0x48/+0x4c/+0x50`) | `0, 0, 0` | **bloquean**: `0x4381d088` (RelLock) niega la petición |
| `[0x43e95950+0xd1]` | `0` | idem (aviso «You may forget to hold down the LOCK key») |
| emisor de `0x3011` (`0x4379eba0`) | no ejecutado | la cadena de captura no arranca |

Es decir: **con `0x3003` ya contestada**, lo que impide que el firmware complete la captura es la puerta de
RelMgr (ranuras y `d1`), que en la cámara real rellena el camino de acceso a la imagen — no `CAM_INFO2`.

**(2) El secuenciador se queda en el paso 59.** Al final del camino `[0x43ede338]` = **59 (`0x3b`)** en las
tres variantes. La tabla de pasos
`0x43ffdd28` (271 entradas de 16 B, reconocida por `0x437fc310`) solo admite:

* `0x3000` con el paso en **8** (y el guion 2→8 sin completar),
* `0x3024` con el paso en **0x52/0x53/0x54/0x5d**.

Con el paso en 59 no hay respuesta posible a ninguna de las dos. Es el mismo bloqueo que midió T68 por
otra ruta; aquí se confirma con la espera de `CAM_INFO2` ya caracterizada: **lo que falta no es hardware de
lente, es que el guion llegue a esos pasos** (qué petición los pide sigue abierto, T68 §«Siguiente»).

---

## 6. La vía implementada (opt-in, apagada por omisión)

`AVCAM_LENTE=1` en el puente (`scripts/gui/avcam/puente.py`), **nada** por omisión:

* `LENTE_SET = 0x436E2C3C`, `LENTE_BYTES = 17204ff48051 7ef6b1f8` (los 10 B del `set_flg` de av-cam):
  **se comprueban antes de tocar nada**; si no cuadran, la inyección no se activa y el registro de la
  sesión (`avcam.jsonl`) deja `{"lente": "bytes-inesperados", …}`.
* activa: `{"lente": "activa", "set_flg": "0x436e2c3c", "evento": "0x17", "patron": "0x1000"}` en
  `avcam.jsonl` y, en cada avance del reloj, `L.senal_flg(vm, 0x17, 0x1000)`.
* `senal_flg()` es la primitiva nueva de `liro_vm.py` (la misma que usa la trampa `set_flg`, extraída para
  no duplicar la lógica de despertar waiters y `TWF_CLR`).

Resultado medido de la vía: **inocua para el disparo** (§5) — se entrega como diagnóstico reproducible,
no como arreglo. Con ella se puede forzar el caso «CAM_INFO2 recibido» en cualquier momento y comprobar
que nada aguas abajo depende de él.

---

## 7. Reproducción

```sh
V=/home/nicolas/a6000-arnes/.venv/bin/python       # unicorn + capstone; sin QEMU
cd /home/nicolas/h-lente

# 1) estático + primitiva + opt-in (7 pruebas, 0,2 s)
$V -m pytest tests/test_avcam_lente.py -q

# 2) medida de las tres variantes (≈70 s cada una; deja JSON)
$V tools/g22l/lente_diag.py                --salida /tmp/sin.json
$V tools/g22l/lente_diag.py --lente        --salida /tmp/con.json
$V tools/g22l/lente_diag.py --sin-objetivo --salida /tmp/sinobj.json

# 3) traza de la primera entrada en la espera (registros + trampas)
$V tools/g22l/lente_traza.py

# 4) desensamblado con literales PIC usado en este documento (en el repo principal)
python3 analysis/s58/tdis.py A6000 0x436e2cf8 0x436e2e32
```

Las tres variantes del punto 2 son el mismo camino (EE_START + S1 + S2) con y sin `objetivo.py`; el
`--salida` deja el JSON con los contadores, las respuestas de av-cam y el estado del secuenciador.

Evidencia: `reports/evidence/g22-lente-20261127/` (`vm-con-objetivo.json`,
`vm-con-objetivo-y-lente.json`, `vm-sin-objetivo.json`, `traza-primera-espera.json`,
`estatico-espera-cam-info2.txt`, `estatico-cadena-productor.txt`, `estatico-tabla-descriptores.txt`,
`pruebas.txt`).

---

## 8. Lo que **no** se pudo medir (límite y motivo)

* **Corrida en QEMU con `/estado` + PNG antes/después: no ejecutada.** `pgrep -c qemu-system-arm` dio
  **2** durante toda la ventana de trabajo (invitados de otros agentes); la regla de la máquina es un
  invitado a la vez por G22-CUELGUE (firma «2 listas / 0,0046 opacos») y no se matan procesos ajenos.
  Presupuesto de la sesión: 2 QEMU como máximo, 0 usados.
* **El `8` de `[DMAC8]`**: el log real nombra DMAC8 y la imagen solo tiene dos bases de PL080
  (`0xf0102000`/`0xf0103000`) en una tabla de 2 entradas (`0x43947524`); atar el número del log a una base
  exige runtime (NO_VERIFICADO, y da igual para `CAM_INFO2`, que no viaja por ahí).
* **Contenido real de `extra` de los mandos 0x0A/0x10**: la tabla da tamaños, no bytes; `objetivo.py`
  rellena ceros y funciona (7/7 en su suite), pero no es dato de cámara.
