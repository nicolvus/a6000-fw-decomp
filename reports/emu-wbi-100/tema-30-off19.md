# Tema 30 — La decisión del factor 19 dentro de upm

EMU-WBI-100 · árbol `$HOME/.cache/a6000-emu/ag30` · sin cámara, sin SWD, sin flasheo.
Etiquetas: **MEDIDO** (ejecutado aquí, con ruta/línea), **VERIFICADO EN BYTES**
(offset/fichero), **INFERENCIA** (deducido del código, se dice de dónde), **HIPÓTESIS**.

---

## 0. Respuestas cortas

1. **La condición exacta está desensamblada** (`upm_calc_heat_alert_box`,
   `upm.ko:.text+0x6968`): con la compuerta `.data+0x38e == 1` y `s16(.data+0x390) != -1`,
   elige **uno de cuatro juegos de 5 umbrales de 10 bits** (grupo A/B si las cuatro compuertas
   están limpias, C/D si no; dentro del grupo, juego «x» si casa la tabla de índices de
   `.data+0xd0`, si no el otro) y aplica **histéresis por nivel**: nivel 0 entra en aviso con
   `t <= T0` y sale con `t > T1`; nivel 1 con `T2`/`T3`; nivel 2 **sólo tiene entrada** con `T4`.
   Estados 2 = alerta, 3 = normal, 1 = sin dato. El nivel de aviso de caja sale de los estados
   (5/4/3/2/1) y `k_upm_apicb_heat_alert_self_get` (0x520) lo convierte en **factor 19** si
   `kind == 1` y `nivel ∈ {3,4,5}` (§2).
2. **Con los datos sellados, la decisión correcta es NO disparar** el 19, y lo digo medido:
   el modelo sombra, aplicado al `.data` sellado de la **cámara 4.11** y a los de la
   **4.19 y 4.20 del PC**, reproduce **exactamente** los estados que upm tiene guardados
   (3/3/3) y da **nivel 2** (§3, y test en verde). Código de caja 637 y umbrales
   **416 / 424 / 0 / 0 / 401**: `637 > 424` ⇒ normal.
3. **Por tanto el `0x13` de la cámara no sale de los datos sellados**: en el arranque que falló,
   upm tenía que estar viendo **otra entrada** (código de caja ≤ 424, o un estado ya en alerta)
   o **otra compuerta**. Las tres vías posibles quedan en §6 con su criterio de cierre; la única
   que no requiere cámara (repetir con el modelo de dos temperaturas) ya está cubierta por el test.
4. **No hay defecto del modelo térmico** en lo que respecta a la comparación: los umbrales, la
   histéresis y el filtro de `0xffff` están bien; el emulador entrega el código crudo de la trama
   (611/109 en la 4.19). Lo que **no** he podido medir es la reanudación instrumentada, porque
   en mi árbol la pila completa **no llega a cargar upm antes del WDT** (§5): quedó **parcial**.

---

## 1. Cómo se ha hecho la RE (sin REA ni Ghidra en esta sesión)

No había MCP `rea` ni Ghidra disponibles para este agente, así que la ingeniería inversa se hizo
**contra bytes** con `pyelftools` + `capstone` sobre el módulo real
(`analysis/camera-extract/usr/kmod/upm.ko`, 125 096 B), aplicando las relocaciones de `.rel.text`
para resolver los literales de `.data` (base del código: `&g_upm_batt_level = .data+0x50`).
Script de trabajo (fuera del repo): volcado 0x6968–0x6c6c, 0x6c6c–0x6ce4, 0x7400–0x7478,
0x520–0x7c8, 0x6ce4–0x6d84, 0x844c–0x851c. **MEDIDO**.

`k_upm_apicb_heat_alert_self_get` lee `.data+0x120` (kind) y `.data+0x124` (nivel); el resto de
la cadena está en §2. La tabla de nombres de `libObj.so` ya la fijó `correcciones.md` (19 =
`OFF_BY_BOX_THERMAL`, 29 = `OFF_BY_MEDIA_THERMAL`) y no la repito.

---

## 2. La comparación, instrucción a instrucción (VERIFICADO EN BYTES)

`upm_calc_heat_alert_box` @0x6968 (772 B), con `g = .data+0x50` como base de todos los `ldr`:

| paso | instrucción | qué hace |
|---|---|---|
| compuerta | `ldrb r2,[r3,#0x33e]` (0x697c) | `.data+0x38e != 1` ⇒ estados de caja 1 y salir |
| valor | `ldrh r1,[g+0x340]` + `sxth` + `cmn r1,#1` (0x6990–0x69a0) | `t = s16(.data+0x390)`; `0xffff` ⇒ estados 1 (sin dato) |
| grupo | `ldrh [g+0x384]`, `ldrh [g+0x448]`, `ldrb [g+0x306]`, `ldrb [g+0x3ca]` (0x69b4–0x69e8) | `.data+0x3d4`, `+0x498` deben ser 0 y `+0x356`, `+0x41a` distintos de 1 ⇒ **grupo A/B**; si no, **C/D** |
| selector | `ldrb [g+0x268]`, `ldrsb [g+idx+0x80]`, `ldrb [g+0x269]`, luego `+0x26a/+0x26b` (0x69ec–0x6a2c y 0x6a8c–0x6ad0) | `.data+0x2b8` como índice en la tabla de bytes con signo de `.data+0xd0`, comparado con `.data+0x2b9` ⇒ juego «x»; si no casa, `.data+0x2ba/+0x2bb` ⇒ juego «y»; sin coincidencia, el juego por defecto del grupo |
| umbrales | diez `ldrb` por juego (0x6a34–0x6a5c, …) | `T = byte_bajo \| ((byte_alto << 8) & 0x300)`, 10 bits |
| nivel 0 | 0x6b30–0x6b78 | estado 2 ⇒ `t <= T1 ? 2 : 3`; estado 3 ⇒ `t <= T0 ? 2 : 3` |
| nivel 1 | 0x6ba8–0x6c18 | estado 2 ⇒ `t <= T3 ? 2 : 3`; estado 3 ⇒ `t <= T2 ? 2 : 3` |
| nivel 2 | 0x6c1c–0x6c58 | compuerta 1 ⇒ `t <= T4 ? 2 : 3`; si no, 3 |

`upm_copy_heat_alert_box` @0x7400: `kind (.data+0x120) = 1`; nivel
(`.data+0x124`) = 5 si estado2==2, 4 si estado1==2, 3 si estado0==2, 2 si los tres ==3, 1 si no.
**MEDIDO**, coincide con el tema 03.

`k_upm_apicb_heat_alert_self_get` @0x520: con `nivel ∈ {3,4,5}` avisa al micro
(`0x0104/0x0101/0x0102`); con `kind == 1` encola en `0x920141` el mensaje `{0x920141, 19, 0x1c,
0x21}` (0x6e8–0x734); con `kind == 0` el `15`. `nivel == 1` no añade factor. **VERIFICADO EN
BYTES** y coherente con el `bt.txt` de la cámara.

Juegos (desplazamientos absolutos en `.data`; pares bajo/alto):

| juego | T0 | T1 | T2 | T3 | T4 |
|---|---|---|---|---|---|
| A | 0x290/0x2ac | 0x291/0x2ad | 0x294/0x2b0 | 0x295/0x2b1 | 0x298/0x2b4 |
| B | 0x250/0x26c | 0x251/0x26d | 0x254/0x270 | 0x255/0x271 | 0x258/0x274 |
| C | 0x284/0x2a0 | 0x285/0x2a1 | 0x288/0x2a4 | 0x289/0x2a5 | 0x28c/0x2a8 |
| D | 0x244/0x260 | 0x245/0x261 | 0x248/0x264 | 0x249/0x265 | 0x24c/0x268 |

---

## 3. Tabla pedida: entrada, umbrales, nivel, condición y veredicto

Modelo sombra = la cuenta de §2 en Python (`tests/test_emu_wbi_30_termica.py`), aplicado al
`.data` de upm **tal como está en cada volcado** (método de ventana única del tema 03).

| origen (MEDIDO) | entrada caja | juego | umbrales | estados | nivel | condición final | veredicto |
|---|---|---|---|---|---|---|---|
| cámara 4.11 (`20261128-411-wbi1`) | 637 | B | 416,424,0,0,401 | 3/3/3→3/3/3 | 2 | normal | **no dispara** (y la 4.11 no falló) |
| PC 4.20 sellada (`cfw-420-sellada-pc-a5`) | 637 | B | 416,424,0,0,401 | 3/3/3→3/3/3 | 2 | normal | **no dispara** |
| PC 4.19 sellada | 611 | B | 416,424,0,0,401 | 3/3/3→3/3/3 | 2 | normal | **no dispara** |
| cámara **en el arranque que falló** | ? (637 sellado) | B | 416,424,0,0,401 | — | — | **disparó 19** | la entrada no era la sellada (§6) |
| emulador, `thermal-codes=0x0000,0xff` (modelo de §7 del tema 03) | 0 | B | 416,424,0,0,401 | 3/3/3→2/2/2 | 5 | aviso | **dispararía 19** (test, dos temperaturas) |
| emulador, `thermal-codes=0xffff` | 0xffff | — | — | 1/1/1 | 1 | sin dato | **no dispara** (filtro del 0x699c) |

En los tres volcados el modelo sombra **acierta los estados guardados** y el nivel coincide con
`.data+0x124` (2) y `kind` con `.data+0x120` (1): es una validación cruzada, no una suposición.
Test: `.venv/bin/python -m pytest tests/test_emu_wbi_30_termica.py -q` → **6 passed, 2 skipped**
(los ~84 s son de descomprimir y leer las WBI).

---

## 4. La instrumentación entregada: `scripts/emu/maquina/130-termica-traza.patch`

Propiedad de máquina **`termica=no|si[,pa:0x…]`** (por omisión `no`; no crea ni el temporizador).
Con `termica=si` y `trazas=FILE` (la de 119) escribe en ese mismo fichero, **sin escribir un solo
byte del invitado**:

- `ev=termica_base` cuando localiza el `.data` de upm (por firma doble, ver abajo, o por `pa:`).
- `ev=termica` (o `ev=termica_latido` cada 5 s) con la comparación completa: `caja=…(0x…) msg=…
  gate=… juego=B grupo=A/B T=416,424,0,0,401 est=3/3/3 sombra=3/3/3 nivel=2 sombra_nivel=2
  kind=1 factor19=no motivo=normal sel=ffff0000 g3d4=… uno=… est_bat=…`.
- `ev=termica_sin_base` mientras no la localiza (con el cursor del barrido).
- Se imprime una línea por **cambio** de cualquier campo y un latido completo cada 25 ticks;
  si `kind==1 && nivel>=3` sale en todas las líneas `factor19=si`.

Localizador: dos firmas **VERIFICADAS EN BYTES** en `upm.ko:.data` y en los tres volcados —
la tabla descendente de `.data+0x174` (24 B) y la plantilla `{0x920141,0x27,0x1c,0x20}` de
`.data+0x60c` (16 B, la rellena upm en ejecución) — más dominios (`gate≤1`, `kind≤1`, `1≤nivel≤5`,
estados 1..3). Barrido de DDR a 32 MiB por latido de 200 ms; si termina sin premio vuelve a
empezar (upm puede cargarse tarde) y un fallo de lectura **salta el bloque**, no abandona.

Aplica limpio sobre la pila actual: `patch -p1 -N --fuzz=0` en el árbol de QEMU (probado en
`ag30`, ida y vuelta). Compila sin avisos. **Falta añadirlo a `orden.txt`** (lo integra el
orquestador; mi test lo salta con un mensaje explícito mientras no esté).

### Corrección al tema 03 (MEDIDO)

`-global sony-a6000.thermal-codes=…` y `-global sony-a6000.termica=…` **no funcionan**: QEMU 10.1
responde `warning: global sony-a6000.termica has invalid class name` y la propiedad queda sin
poner (las propiedades de **máquina** no son de dispositivo). Hay que ir dentro del `-M`. Diff
propuesto para `scripts/emu/completa.py` (por qué: que el arnés pueda fijar temperatura y traza
sin editar `run.sh`):

```diff
--- a/scripts/emu/completa.py
+++ b/scripts/emu/completa.py
@@ sección Sesion.__init__
-        self.p = subprocess.Popen(["./run.sh", "-display", "none", "-monitor", ...], cwd=E, env=env, ...)
+        # `run.sh` arma un único `-M`; las propiedades de máquina (thermal-codes del tema 03,
+        # termica del 30) no se pueden pasar con `-global` (QEMU: "invalid class name").
+        self.p = subprocess.Popen(["./run.sh", "-display", "none", "-monitor", ..., *extra], cwd=E, env=env, ...)
```

(En la práctica: `completa.py` debe ganar `--propiedad CLAVE=VALOR` y meterla en el `-M` de
`run.sh`, p. ej. exportando `A6K_MACHINE_PROPS` y añadiéndola en `run.sh`; en esta sesión lo
resolví componiendo la línea de `run.sh` en un runner propio, `/tmp/t30/run2.py`.)

---

## 5. Medición en el emulador: qué salió y por qué quedó abierta

Escenario: NAND propia con la **4.20 sellada** instalada
(`completa.py nand build/wbi_propio/cfw-420-sellada-pc-a5/package-4.20/firmware_packed.dat`),
arranque con `termica=si,trazas=…`. **MEDIDO**:

- El binario instrumentado arranca y **la traza funciona**: 83 líneas, 81 de ellas
  `ev=termica_sin_base` con el cursor del barrido avanzando y envolviendo (0x80000000 →
  0xb4000000 → 0x80000000 otra vez) cada ~25 s.
- **upm SÍ está cargado** en esa sesión: el prólogo de `k_upm_off_factor_handler_active`
  (`.text+0xefb4`, 16 B) está en **PA 0x8da7da44** ⇒ `.text` = 0x8da6ea90, y `upm\0` (struct
  module) en PA 0x8d900a66. (Volcado puntual por `pmemsave`.)
- **Pero el `.data` con estado vivo no se localizó**: en la ventana volcada
  (0x8da6e000–0x8dc6e000) lo que hay en `texto+0x14940` (donde el layout del módulo pondría
  `.data`) es `1ca30000 842c0000 …`, y la única copia que casa con la imagen del `.ko` está
  **a cero** en los campos de estado (`gate=0, kind=0, level=0, estados=0/0/0`): es la copia
  del fichero, no el `.data` vivo. Conclusión **MEDIDA**: el `.data` de upm vive en **otra
  página** que la ventana muestreada y el localizador por firma no la vio en 7 min.
- Antes (otra pasada, mismo árbol) el invitado **expiró el WDT a los 141 s** y reseteó
  (`ev=wdt expira a 141114 ms … pc=0x40049e9c reset`): es el aviso del **tema 23** —esta pila de
  parches no arranca igual que la del orquestador—. Por eso **no** puedo afirmar que la
  reanudación llegue a la comparación en mi árbol, y no lo afirmo.

Estado: **parcial**. Lo medido del modelo (tabla §3) es firme; lo que falta es una pasada con la
pila buena. Siguiente paso concreto (una sola pasada de ~8 min): arrancar con la pila del
orquestador (la que llega a `EV OFF: act_cmp: 155`) y `termica=si`, y si el localizador sigue sin
ver el `.data`, fijarlo con `termica=si,pa:0x…` leyendo el `core` del `struct module` de upm
(PA 0x8d900a66 en esta sesión, campo `+0xC4`) traducido por las tablas del kernel con
`audita_wbi.ZonaModulos` — es un dato de 4 B por volcado.

---

## 6. De dónde puede venir el `0x13` de la cámara (y cómo se cierra cada vía)

El `bt.txt` del 4.20 en cámara lo deja claro (**MEDIDO**,
`analysis/camera-dumps/20261130-420-instalacion/lectura/0001-211628/bt.txt:226-235`):

```
0:   94 M  EV OFF: act_cmp: 155, act_count:1
2:    3 B  LC start.
3:   92 M  EV OFF add_off_factor: 0x13      ← lo afirma upm (actor 92)
```

Con los datos sellados el modelo dice nivel 2 (§3), así que en ese instante upm tenía que ver
otra cosa. Tres vías, en orden de coste:

1. **Código de caja bajo en ese momento** (`t ≤ 424`; con `t ≤ 401` ya es nivel 5). La trama que
   rejuega el emulador trae 611 y la WBI sellada 637; bajar a ≤424 exige que av-cam publicara un
   valor distinto (o `.data+0x154` no nulo) **justo** al reanudar `k_upm_init_battery`
   (`0x2802DF`). Cierre sin cámara: `thermal-codes=0x0000` en el emulador y ver el `0x13` en el
   boottime (el test ya fija la decisión; falta la pasada del §5).
2. **Estados ya en alerta** (`.data+0x140..0x148 = 2`) al reanudar, con cualquier temperatura:
   solo puede venir de un sello con estados 2 — el `injerta_bateria.py` actual copia 3/3/3 (los
   de la cámara), así que **no** es el caso del 4.20 tal como está sellado. Cierre: `audita_wbi`
   ya compara esos tres campos.
3. **Otro emisor de `0x920141`**: descartado en lo revisado — `upm_senser_heat_alert` (0x844c) y
   `upm_senser_ib_temperature` (0x917c) son *getters* que contestan al userland con los estados,
   no inyectan avisos; el único emisor de factores térmicos de `upm.ko` es
   `k_upm_apicb_heat_alert_self_get`. `LC start.` (actor 3) es una marca previa, no el origen.
   **INFERENCIA** del desensamblado; para cerrarla del todo haría falta el `upm.data` vivo de la
   cámara en el arranque que falla (SWD, fuera de mi alcance).

Lo que **no** hay que hacer, y no se ha hecho: bajar el umbral. El modelo no cambia.

---

## 7. Riesgos y criterios de cierre

- **Riesgo 1**: el localizador por firma depende de bytes que upm rellena en ejecución; si la
  versión de `upm.ko` cambia, hay que rehacer las dos firmas (están documentadas y el test las
  compara con el `.ko` del repo).
- **Riesgo 2**: `termica=si` sin `trazas=` aborta con mensaje (no arranca a medias sin traza).
- **Riesgo 3**: el barrido toca DDR en el anfitrión; con `termica=no` no existe ni el temporizador.
- **Cierre del tema**: una pasada con la pila buena que muestre `ev=termica` con
  `nivel=2 factor19=no` (caso sellado) y `factor19=si` con `thermal-codes=0x0000`; y la fila de
  `0x13` de la cámara con la vía 1 o 2 confirmada por SWD o descartada.

## 8. Comandos y evidencias

```
# modelo sombra sobre los tres volcados (scripts de trabajo en /tmp/t30, no en el repo)
.venv/bin/python /tmp/t30/sombra.py /tmp/t30/data_411cam.bin /tmp/t30/data_420pc.bin /tmp/t30/data_419pc.bin
#   t=637 juego=B umbrales=416,424,0,0,401 estados 3/3/3->3/3/3 nivel=2

# el parche aplica limpio (ida y vuelta, sin fuzz) en el árbol de QEMU
cd $A6000_COMPLETO/a6000-qemu && patch -p1 -R --dry-run -s < …/130-termica-traza.patch   # OK

# tests del tema
.venv/bin/python -m pytest tests/test_emu_wbi_30_termica.py -q      # 6 passed, 2 skipped

# QEMU: propiedades de máquina, no -global
… -M sony-a6000,…,termica=si,trazas=/ruta/trazas.txt
```
