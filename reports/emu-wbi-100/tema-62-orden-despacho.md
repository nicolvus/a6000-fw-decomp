# Tema 62 — El despacho de «Liro» y su orden: por qué en el emulador `LC start.` entra siempre antes de `ACT_ALL` y en la cámara con sello del PC entra después

| | |
|---|---|
| Caso | EMU-WBI-100 / CAM-418 · T54-2 · cámara + emulador G22, **estático sobre datos ya en el repo** (sin QEMU, sin compilar, sin cámara) |
| Fecha | 01-12-2026 |
| Estado | **CERRADO en el diagnóstico del orden** (el primer punto de divergencia queda localizado y fechado, con su magnitud) y **ABIERTO en el mecanismo** (el retardo de ≈2 s está medido; cuál de los tres mecanismos compatibles es, no) |
| Escribe | sólo este fichero. No se toca `orden.txt`, `tablero.md`, `TRASPASO.md`, `docs/PENDIENTES.md`, tests ni parches |
| Cámara | **no se ha tocado** (ni SD, ni flasheo, ni SWD, ni RAM en vivo) |
| Datos | `analysis/emu-wbi-100/tema-08, tema-21, tema-31, tema-34` (klog/bt en texto), `tema-53/{hitos.csv,propias.md}`, `tema-54/`, y los informes 41/42/43/49/52/54/55/56 |

Etiquetas: **MEDIDO** (leído en una captura o en un volcado ya en el repo, con ruta/línea) · **VERIFICADO EN BYTES** (fichero/offset/instrucción) · **INFERIDO** (deducido de los datos, se dice de dónde) · **HIPÓTESIS**.

---

## 0. Respuesta corta

1. **El orden del emulador no está invertido respecto de la cámara: es el de la 4.11/4.12 reales.** En las **cinco** capturas con el sello de la cámara, `LC start.` sale a `Kernel Jump`+**58,8…127,7 ms**; en el emulador sale **~100-190 ms después de `liroapp resume end`**. En las dos, **antes** de `ACT_ALL` (cámara −920…−1057 ms; emulador −954…−1143 ms). **MEDIDO** §2, §4.
2. **La anomalía está en el sello del PC, y es un número:** en los **cuatro** ciclos de la 4.19/4.20 `LC start.` cae a `Kernel Jump`+**2 124,63 ms** con una amplitud de **0,063 ms** (4 ciclos, 2 sellos distintos). **MEDIDO** §4.
3. **El ancla es la reanudación, no la app.** `ACT_ALL` va de +448,0 a +650,7 ms de `Kernel Jump` (varía 203 ms) y `LC start.` está siempre en +2 124,6 ⇒ `LC−ACT_ALL` varía **exactamente lo que varía `ACT_ALL`, en contra** (+1 474,0…+1 676,6 ms): si la app despachara al LC, ese desfase sería constante. **MEDIDO + INFERIDO** §4.
4. **El escalón entre las dos familias es 1 997,9…2 019,3 ms ≈ 2 s** (4 ciclos del PC frente a las 3 capturas frías de la 4.11/4.12). Es la magnitud de un **retardo fijo de ~2 s antes de que av-cam imprima `LC start.`**, no de un cambio de camino de despacho. **MEDIDO** §4, §6.
5. **Ese retardo no viaja en el sello**: las 113 filas, `liro.ko` y todas las palabras del camino de recarga son idénticas en las dos WBI y el carril ORIL no está en ninguna (temas 43/52/54). El emulador, que rehace el carril, **no lo reproduce con ninguna de las dos** ⇒ «LC entra siempre antes de `ACT_ALL`». **INFERIDO** de tres medidas ajenas + la de este informe.
6. **Corrige la premisa de `T52-1`/`T54-1`/`T55-1`**: lo que «sobra» en el emulador no es una oleada de despacho del *resume* —la cámara con su sello hace exactamente eso— sino el retardo de ~2 s del sello del PC. Y **no basta** para el criterio 1: sin la ventana térmica (temas 38/45/50) la 4.11 seguiría sacando la cadena.

---

## 1. Relojes: qué se puede normalizar y qué no (esto decide la lectura)

| reloj | cámara | emulador | etiqueta |
|---|---|---|---|
| `t` del anillo (`boottime`, `{u64 t, char txt[0x40]}`) | ns desde el reset del SoC; continúa desde el cargador | misma forma; el desfase aparece también frente a las líneas `L:` del cargador (tema 45 §4: `LC start.` 3 747,2 antes de `Kernel Jump` 4 144,7) | MEDIDO / INFERIDO |
| `[ s.mmmuuu]` del klog | **mismo reloj que el anillo**: `L: Kernel Jump` ↔ `WARMBOOT` a **+0,110 ms** en tres arranques | **otro reloj**: `WARMBOOT` sale a `[0.000000]` y el resto de la reanudación a 3,2 / 6,7 / 7,5 s | MEDIDO |
| comparación cruzada anillo↔klog | válida al µs | **no válida** | MEDIDO |

**Prueba de que en el emulador no casan (aritmética, no opinión)**: en la corrida del tema 21, el klog dice
`PM: resume of devices complete` a **7 015,865 ms** y el anillo pone `PM: resume finished` **después** de
`LC start.`; el anillo fecha `LC start.` a **7 139,880 ms** (tema 42 §0.3). 7 139,880 > 7 015,865 con el LC
*antes* de esa línea: las dos series no comparten base. Es la misma mezcla que dejó anotada el tema 54 §7
(«el ciclo 2 del anillo del emulador mezcla las dos bases»), aquí con el desfase medido. En la cámara, en
cambio, todo cuadra con +0,110 ms. **MEDIDO**

⇒ En lo que sigue, **cada columna se lee dentro de su reloj** y las comparaciones se hacen por *delta contra
un hito del mismo sumidero*. Los números que importan (posición del `LC start.` respecto de `ACT_ALL`) están
**todos en el anillo**, así que no dependen de esta limitación.

---

## 2. Línea temporal normalizada — **cámara con sello del PC** (4.19 c1 / 4.20 c1)

Anillo: `analysis/camera-dumps/20261130-419-reflash/lectura/0001-203730/bt.bin` y `…-420-instalacion/…/bt.bin`
(instantes de `analysis/emu-wbi-100/tema-53/hitos.csv` y tema 41 §2.2; ranura = índice en el anillo).
klog: `…/0001-203730/kl.txt` (vía `tema-08/diff-camara-411-vs-419-klog.txt`) y `kl.txt` de la 4.20 (tema 56 §1).

| ranura | `boottime` 4.19 c1 (ms) | `boottime` 4.20 c1 (ms) | klog (s) | marca | etiqueta |
|---|---|---|---|---|---|
| — | — | — | 2,808932 / ≈2 802,1 | `WARMBOOT` (≈ `Kernel Jump` +0,110) | MEDIDO |
| L: 7 | 2 808,822 | 2 801,958 | 2,823034 / — | `L: Kernel Jump[MODE#11 NR_RES#0]` · `PM: early resume…` | MEDIDO |
| — | — | 2 902,749 | (klog) | `[LIRO]: entry_resume:43541078(1)` | MEDIDO |
| — | — | +13,15 ms | (klog) | `[LIRO]: liro resume complete` | MEDIDO |
| — | 2 923,612 | ≈2 916,6 | (klog) | `PM: resume of devices complete` | MEDIDO |
| 111 | ≈2 92x | ≈2 92x | — | `EV LOGOdisplay:Panel ON` (hilo 1) | MEDIDO |
| 112 | ≈2 92x | ≈2 92x | — | `EV OFF (sus) Unk: cmd:0x92016e` (hilo 3) | MEDIDO |
| 113 | ≈2 92x | ≈2 92x | — | `PM: resume finished` | MEDIDO |
| 213 | **3 451,573** | **3 452,633** | — | `EV OFF IM_RES_CMP -> ACT_ALL` | MEDIDO |
| 225 | — | — | — | `EV OFF: act_cmp: 102, act_count:2` | MEDIDO |
| 226 | 4 314,460 | 4 297,052 | — | `EV OFF: act_cmp: 155, act_count:1` | MEDIDO |
| **227** | **4 933,488** | **4 926,595** | — | **`2:    3 B  LC start.`** | MEDIDO |
| 228 | 4 969,600 | 4 962,722 | — | `EV OFF add_off_factor: 0x13` (+36,11 / +36,13) | MEDIDO |
| 229 | 4 974,371 | 4 965,908 | — | `EV OFF: act_cmp: f8, act_count:0` (cierra `ACT_ALL`) | MEDIDO |
| 230 | 4 974,636 | — | — | `EV OFF UNSET_TIMEOUT` | MEDIDO |
| 231 | 4 974,667 | 4 966,185 | — | `EV OFF ON_CMP -> APP_ON` | MEDIDO |
| 232 | 4 975,054 | — | — | `EV OFF SET_TIMEOUT: sec:0x0` | MEDIDO |
| 233 | 4 975,082 | 4 966,640 | — | `EV OFF go inact_app(active) by check: 0x1` | MEDIDO |
| — | 5 795,221 | 5 790,302 | — | `EV OFF add_off_factor: 0x1d` | MEDIDO |
| — | 5 795,252 | 5 790,333 | — | `EV OFF setting SUS_ERROR` | MEDIDO |

Lo que la tabla dice y no se había dicho: **entre `Panel ON` (ranura 111) y `LC start.` (227) hay 116 ranuras,
todas del bloque de activación de la app** (`Ir …_res`, `Or …`, `EV onResuming`, `ACT_ALL`). El
invitado **no está dormido** en esos 2 s: está haciendo la activación de la app, y el LC no entra hasta el
final. **MEDIDO**

---

## 3. Línea temporal normalizada — **emulador** (dos corridas y tres klogs)

Anillo/klog del emulador: `tema-21/emulador-20261130-419-corregido/{bt.txt,klog.txt}`,
`tema-34/{bt.txt,klog.txt}`, `tema-31/klog-final.txt`; instantes del anillo de la corrida `ag49` en tema 49
§2.2 y de la corrida del tema 21 en tema 42 §0.3.

| ranura (t21 / t34) | `boottime` (ms, corrida ag49) | klog (s) | marca | etiqueta |
|---|---|---|---|---|
| — | — | 0,000000 | `WARMBOOT` | MEDIDO |
| 411 / 99 | 3 138,403 | 6,844694 (t21) | `008E B liro` / `[LIRO]: liro resume` | MEDIDO |
| 424 / 111 | — | — | `EV OFF (sus) Unk: cmd:0x92016e` | MEDIDO |
| 425 / 112 | — | — | `PM: device resumed` | MEDIDO |
| 426 / 113 | 3 349,407 | — | `EV LOGOdisplay:Panel ON` | MEDIDO |
| **427 / 114** | **3 331,941** | — | **`2:    3 B  LC start.`** | MEDIDO |
| 428 / 115 | — | — | `PM: resume finished` | MEDIDO |
| — | — | 7,015865 (t21) | `PM: resume of devices complete` (klog) | MEDIDO |
| 527 / 216 | **4 286,285** | — | `EV OFF IM_RES_CMP -> ACT_ALL` | MEDIDO |
| — | — | 6,848962 → 7,008633 (t21) | `entry_resume` → `liro resume complete` = **159,7 ms** | MEDIDO |
| — | 3 141,767 → 3 219,402 | — | `liro thread_resume start → end` = **77,6 ms** | MEDIDO |
| — | 3 230,711 | — | `liroapp resume end` (⇒ `LC start.` = **+101,2 ms**) | MEDIDO |

`entry_resume` en las tres corridas con klog: **87,3 / 159,7 / 266,2 ms** (`tema-31:3.298875→3.386168`,
`tema-21:6.848962→7.008633`, `tema-34:7.511014→7.777203`). Cámara, cinco medidas: **13,0 / 13,2 / 13,2 ms**
(tema 55 §2, tema 56 §1). **MEDIDO**

---

## 4. La tabla que decide: `LC start.` contra los dos anclas

`boottime` del anillo, ms. Cámara: `tema-53/propias.md` (4.11/4.12) y `hitos.csv` + tema 41 §2.2 (4.19/4.20).
Emulador: tema 49 §2.2 (`ag49`, WBI 4.20) y tema 42 §0.3 (tema 21, WBI 4.19).

| # | máquina / sello | `Kernel Jump` | `LC start.` | **LC − KJ** | `ACT_ALL` | **LC − ACT_ALL** |
|---|---|---|---|---|---|---|
| 1 | cámara 4.11 bis, frío, sello propio | 2 927,067 | 3 053,755 | **+126,688** | 3 979,902 | **−926,147** |
| 2 | cámara 4.11 bis, frío (2), sello propio | 2 872,613 | 3 000,302 | **+127,689** | 3 920,529 | **−920,227** |
| 3 | cámara 4.12, frío, sello propio | 2 878,742 | 2 984,030 | **+105,288** | 4 040,935 | **−1 056,905** |
| 4 | cámara 4.11 bis, caliente MODE#2 | 40,565 | 99,329 | **+58,764** | 233,144 | **−133,815** |
| 5 | cámara 4.19 c1, **sello del PC** | 2 808,822 | 4 933,488 | **+2 124,666** | 3 451,573 | **+1 481,915** |
| 6 | cámara 4.19 c2, **sello del PC** | 2 884,442 | 5 009,047 | **+2 124,605** | 3 334,254 | **+1 674,793** |
| 7 | cámara 4.20 c1, **sello del PC** | 2 801,958 | 4 926,595 | **+2 124,637** | 3 452,633 | **+1 473,962** |
| 8 | cámara 4.20 c2, **sello del PC** | 2 887,111 | 5 011,714 | **+2 124,603** | 3 335,151 | **+1 676,563** |
| 9 | emulador, WBI 4.20 (`ag49`) | — | 3 331,941 | — | 4 286,285 | **−954,344** |
| 10 | emulador, WBI 4.19 (tema 21) | — | 7 139,880 | — | 8 283,321 | **−1 143,441** |

Dos lecturas, las dos **MEDIDO**:

* **Las filas 5-8 son un reloj, no un evento**: 2 124,603 / 2 124,605 / 2 124,637 / 2 124,666 ms ⇒ amplitud
  **0,063 ms** en cuatro arranques de dos sellos distintos. Un despacho por activación de la app no puede dar
  eso: `ACT_ALL` (que sí es un evento) se mueve **203 ms** en esos mismos cuatro ciclos.
* **Las filas 9-10 caen dentro del rango de las filas 1-3** (−954 y −1 143 frente a −920…−1 057 ms). El
  emulador reproduce la fase de la **4.11/4.12**, no la del sello del PC. **MEDIDO**

Escalón entre familias (misma columna, filas 5-8 menos filas 1-3): **1 997,9 / 1 996,9 / 2 019,3 ms**
(2 124,63 − 126,688 / 127,689 / 105,288). **MEDIDO**

---

## 5. El primer punto de divergencia reproducible

Tres capas, en orden temporal. Las tres se reproducen en todas las capturas de su familia; sólo la tercera
cambia el orden que pregunta el encargo.

### 5.1 Reloj (arranque de la etapa 2) — *no* es causal, pero rompe la normalización

`WARMBOOT`: cámara `[2.808932]` con `Kernel Jump` 2 808,822 ms delante en el anillo (**+0,110 ms**); emulador
`[0.000000]` en **3/3** corridas. La cámara **restaura el reloj monótono** al reanudar; el emulador lo
reempieza. **MEDIDO** §1. Consecuencia práctica: en el emulador no se puede fechar un hito del anillo contra
una línea del klog; en la cámara sí.

### 5.2 Reanudación (`liro`/av-cam) — reproducible, pero **no** decide el orden

| tramo | cámara | emulador | etiqueta |
|---|---|---|---|
| `cp_backup` (1 416 487 B) | **16,97 ms** | **2,63 ms** (6,5× más rápido) | MEDIDO (tema 56 §1) |
| `entry_resume` → `liro resume complete` | **13,0-13,2 ms** | **87,3-266,2 ms** (3 corridas) | MEDIDO §3 |
| `liro thread_resume` (anillo) | **8,6 ms** | **77,6 ms** | MEDIDO (tema 55 §2) |

Es la primera divergencia **de comportamiento** y es reproducible en dirección (nunca <6× en 3+4 medidas),
pero **no explica la fase**: la 4.11 real despacha el LC **dentro** de la reanudación con 8,6 ms de
`thread_resume` (fila 1 de §4). Si la fase dependiera de esta ventana, la 4.11 no podría hacerlo. **INFERIDO
de dos medidas**

### 5.3 El despacho de la fila 0x41 (av-cam) — **aquí está el punto**

Primera ejecución de la tarea «Liro Start» (fila `0x43FD35D0`, entrada `0x43787F79`, imprime `LC start.`):

| máquina / sello | instante de la primera ejecución | ancla | ranura del anillo frente a `Panel ON` |
|---|---|---|---|
| cámara 4.11/4.12 (sello propio, 3 capturas frías + 2 calientes) | **KJ +58,8…127,7 ms** | la reanudación, enseguida | dentro del *resume* de PM |
| **cámara 4.19/4.20 (sello del PC, 4 ciclos)** | **KJ +2 124,60…2 124,67 ms** | la reanudación **+ ≈2 s** | **116 ranuras después** (111 → 227) |
| emulador (4.20 y 4.19) | **`liroapp resume end` +101,2 ms** (`thread_resume` +190 ms) | la reanudación, enseguida | **1 ranura después** (113 → 114) |

Y la prueba de que la app **no** es el disparador: `LC−ACT_ALL` recorre +1 474,0…+1 676,6 ms moviéndose
**en contra** de `ACT_ALL` (§4). **MEDIDO + INFERIDO**

Matiz medido, que no cambia la conclusión: el orden fino **panel/LC no es estable en el emulador**. En las
corridas con `bt.txt` en el repo el panel va **antes** (`Panel ON` ranura 113 → `LC start.` 114 en el tema 34;
426 → 427 en el tema 21); en la corrida `ag49` del tema 49 los mismos dos hitos salen al revés
(`LC start.` 3 331,941 y `Panel ON` 3 349,407, **−17,5 ms**). En las dos familias de la cámara el panel va
siempre primero (4.11: +2,3 ms). Es un intercambio de hilo (1 vs 2) en la misma ventana, síntoma de la misma
diferencia de planificación; **la fase del LC respecto de `ACT_ALL` no depende de él** (en las tres variantes
el LC cae dentro del *resume* de PM). **MEDIDO**

> **Primer punto de divergencia reproducible**: la **primera ejecución de la fila 0x41**, fechada en
> `Kernel Jump`+2 124,6 ms ±0,03 en el sello del PC (KJ+59…128 ms con el sello de la cámara y ~+190 ms de
> `thread_resume` en el emulador). Todo lo anterior en el anillo (resume de UDIF, `liro`, panel, activación
> de la app) es **igual en las dos máquinas**, hasta el punto de que el bloque de activación de la app ocupa
> las mismas ~100 ranuras en las dos y `LC start.` cae en medio en un caso y al final en el otro.

---

## 6. La causa: un retardo fijo de ≈2 s antes de que av-cam imprima `LC start.`

**Lo medido, sin interpretar**: entre el sello de la cámara y el del PC, la primera ejecución del LC se
desplaza **+1 997,9 ms ±1 ms** (rango 1 996,9-2 019,3 según la captura de referencia), mientras el resto de
hitos del *resume* no se mueven (las 113 filas, `liro.ko`, `[0x403946BC]=0`, `[0x4037947C]=4`,
`[0x400523A0]=2`; tema 43 §5, tema 52 §2.1). **MEDIDO**

**Lo que el retardo no puede ser** (y por qué):

* **no es una palabra del sellado**: las filas son idénticas en las 113 (estado 2 / tst 0x10 / act 0) y las 16
  celdas de sesión no deciden — el emulador despacha con la WBI de la cámara (tema 52 §2-§3); **VERIFICADO EN
  BYTES + MEDIDO**;
* **no es el GIC**: `enable[5]` es el único estado del camino que difiere y el modelo `145` no mueve la fase
  (tema 54 §3); **MEDIDO**;
* **no es el estado del carril**: el carril ORIL (`0x434C0000-0x44141000`) no está en **ninguna** de las dos
  WBI (0 secciones lo solapan, 0 `ORIL`), luego el sello no puede llevarlo y el emulador lo rehace; **MEDIDO**
  (tema 43 §2, tema 54 §4; y en el WBI1 de fábrica del 3.21 **0 bytes** también, tema 60 §2.4);
* **lo único de av-cam que sí viaja es la copia `cp_backup` de `liro.ko`** (1,4 MB en el montón del kernel,
  sellada): es el único portador posible de un flag que decida el retardo, y el tema 52 §2.3 mide que las dos
  copias difieren en 18 257 de 354 121 palabras (5,2 %), con las **16 celdas de sesión** dentro de la región
  `0x43FAE300-0x43FB643B` que en la imagen de la cámara está a cero (tema 60 §4.4). ⇒ Si el retardo es H1, el
  flag está **aquí** y no en una palabra suelta del sello. **VERIFICADO EN BYTES + HIPÓTESIS**;
* **no es el alargamiento de `entry_resume`** del arnés: sirve para explicar *por qué el emulador despacha
  durante el PM*, pero la 4.11 lo hace con 8,6 ms (§5.2).

**Los tres mecanismos que sí encajan con «≈2 s constante»** (los tres son **HIPÓTESIS**; el informe no puede
elegir con los datos en texto):

| # | mecanismo | qué lo haría constante a ±0,03 ms | cómo se discrimina |
|---|---|---|---|
| H1 | **timeout** de ≈2 000 ms armado al entrar en la reanudación (espera de un par que no llega en el sello del PC y sí en el de la cámara) | un `msleep`/`wait_event_timeout` da un instante fijo desde que se arma | sonda en `entry_resume`+fila 0x41 (152) + estático: buscar la llamada de espera en los primeros `0x246` B del cuerpo `0x43787F78` |
| H2 | **lectura de `av-cam.bin` desde NAND** (11 427 236 B a 5,72 MB/s = 1 998 ms) al tener que recargar el carril | el modelo de NAND y la imagen son fijos | traza MMIO de NAND en la ventana de 2 s (sonda 157) |
| H3 | **verificación/CRC de los 11,4 MB** de la imagen al reanudar (5,72 MB/s de suma en el invitado) | idem | PC del invitado en la ventana (sonda 155/157) |

Dato que apoya H1 y descarta que el invitado esté parado: en esos 2 s el anillo trae **≈100 ranuras de trabajo
de la app** (§2); el LC no corre porque **no está despachado**, no porque la máquina duerma. **MEDIDO**

Dato en contra de H2/H3 tal cual (y a favor de que el emulador no puede verlo): en el emulador el carril
también se rehace y **no** hay 2 s; su NAND y su CPU son de RAM, así que ambos mecanismos saldrían ~0 ms.
**INFERIDO**

### 6.1 Cómo se cierra (una sola medida nueva, en el emulador)

Sustituir la `av-cam.bin` del paquete por la **de la cámara** (`sha256 b60c845c…`, la que está en
`firmware/extracted/fw321/…/nflasha3_unpacked_unpacked/av-cam.bin`, 11 427 236 B) y correr la 4.20:

* si `LC start.` se va a `Kernel Jump`+≈2 124 ms ⇒ el retardo es **código** y el culpable es el paquete (la
  `av-cam.bin` del 4.20 es `88fb9415…`, 34 regiones distintas de la de la cámara, tema 54 §5);
* si sigue a `thread_resume`+≈100-190 ms ⇒ el retardo es **estado del carril** y el culpable es el arranque
  en frío del emulador (la pieza que el sello no lleva).

Con la sonda 152 puesta, la misma corrida fecha la fila 0x41 y dice si el hueco de 2 s está **dentro** de
`entry_resume` o **después**.

---

## 7. Qué queda descartado en este informe (para no repetirlo)

| hipótesis previa | veredicto | evidencia |
|---|---|---|
| «el emulador despacha por una oleada que la cámara no tiene» (`T52-1`, `T54-1`, `T55-1`) | **corregida**: la cámara con su sello despacha en el *resume* (5 capturas), como el emulador | §4 filas 1-4, 9-10 |
| «lo que falta es que `entry_resume` baje a ~13 ms» (`T56-1`/`158`) | **insuficiente por sí solo**: `LC start.` cae **después** de que `entry_resume` devuelva (101,2 ms tras `liroapp resume end`), y `ACT_ALL` está 954-1 143 ms más tarde; acortar la ventana lo adelanta, no lo pasa detrás de `ACT_ALL` | §3, §5.2 |
| «el sello lleva el estado que decide» | **no**: el carril no se sella y las palabras de recarga son idénticas | tema 43 §5, tema 54 §4 |
| «el GIC `enable[5]` mueve la fase» | **no** (modelo 145) | tema 54 §3 |
| «`/proc/liro/start` mueve el LC» | **no** (`delay=0`, la entrada no existe) | tema 49 §1 |
| «la app (`ACT_ALL`) dispara el LC en el sello del PC» | **no**: el desfase LC−ACT_ALL se mueve en contra de ACT_ALL | §4 |

---

## 8. Pendientes nuevos (los abre el orquestador: no edito `docs/PENDIENTES.md`)

* **`T62-1`** (bloqueante de `T54-1`, hereda `T52-1`/`T55-1`): identificar el retardo de ≈2 s (H1/H2/H3) con
  la corrida de §6.1 y la sonda 152. Cierre: la 4.20 con `LC start.` a `Kernel Jump`+2 124 ±5 ms **o** la
  prueba de que el retardo es del carril, con el mecanismo nombrado en bytes.
* **`T62-2`**: `audita_wbi`/`diff_boottime` deben **negarse** a comparar anillo y klog del emulador mientras
  el reloj monótono no se restaure al reanudar (§1). Cierre: el emulador imprime `WARMBOOT` a ≈`Kernel
  Jump`+0,1 ms como la cámara, o el comparador avisa.
* **`T62-3`**: la cadena completa del criterio 1 exige **las dos mitades**: fase (§5.3) **y** ventana térmica
  (temas 38/45/50). Con la fase arreglada y sin la ventana, la 4.11 seguiría sacando el `0x13` en el
  emulador (hoy lo saca: tema 54 §2 filas 4 y 7).

---

## 9. Ficheros y comprobaciones

Todo se recalcula de datos ya versionados (sin QEMU; no hay ninguna corrida nueva en este informe):

```bash
# 1) las 8 capturas de cámara con LC: columnas KJ / LC / ACT_ALL
cat arnes/analysis/emu-wbi-100/tema-53/propias.md          # 4.11 bis ×2, 4.12, caliente ×1
head -20 arnes/analysis/emu-wbi-100/tema-53/hitos.csv      # 4.19 c1/c2, 4.20 c1/c2
# 2) las dos corridas del emulador con instante de LC y de ACT_ALL
grep -n 'LC start' arnes/analysis/emu-wbi-100/tema-34/bt.txt \
     arnes/analysis/emu-wbi-100/tema-21/emulador-20261130-419-corregido/bt.txt
grep -n 'ACT_ALL'  arnes/analysis/emu-wbi-100/tema-34/bt.txt \
     arnes/analysis/emu-wbi-100/tema-21/emulador-20261130-419-corregido/bt.txt
# 3) entry_resume de las tres corridas del emulador con klog
grep -nE 'entry_resume|liro resume complete' arnes/analysis/emu-wbi-100/tema-{21/emulador-20261130-419-corregido,31,34}/klog*.txt
```

**Aritmética de §4 (reproducible a mano)**

| operación | resultado |
|---|---|
| 4 933,488 − 2 808,822 · 5 009,047 − 2 884,442 | 2 124,666 · 2 124,605 |
| 4 926,595 − 2 801,958 · 5 011,714 − 2 887,111 | 2 124,637 · 2 124,603 |
| 3 053,755 − 2 927,067 · 3 000,302 − 2 872,613 · 2 984,030 − 2 878,742 | 126,688 · 127,689 · 105,288 |
| escalón (2 124,63 − las tres anteriores) | **1 997,9 · 1 996,9 · 2 019,3** |
| 4 933,488 − 3 451,573 · 4 926,595 − 3 452,633 | +1 481,915 · +1 473,962 |
| 3 331,941 − 4 286,285 (emulador, 4.20) | −954,344 |
| 7 139,880 − 8 283,321 (emulador, 4.19) | −1 143,441 |

**VERIFICADO EN BYTES** de este informe (lo único nuevo en bytes): la correspondencia VA↔fichero de
`av-cam.bin` es lineal con base `0x43541000` (dos testigos: `"LC start. "` en fichero `0x766727` = VA
`0x43CA7727`, `"[CAMERA_MAIN]: Liro Start"` en `0x760748` = VA `0x43CA1748`) y el pool `0x437882A8` = fichero
`0x2472A8` (literal `0x005197C6`) no lo lee **ningún otro** `ldr rX,[pc,…]` de la imagen (barrido de todas
las codificaciones `01001` en offset par), y el único es `ldr r3,[pc,#0x32c]` en VA
`0x43787F78` (fichero `0x246F78`): el cuerpo de «Liro Start» está donde decía el tema 42 y sus primeros
`0x246` B son **185 instrucciones con 79 `bl` de inicialización** y **ninguna** constante de 2 000 ms ni de
2 000 000 µs (`llvm-objdump -d --triple=thumbv7-none-eabi`; barrido de `#0x7d0`, `#0x1e8480`, `#0xfa0`). ⇒ si
el retardo es H1, **no está en el cuerpo sino en una de sus llamadas**; y el patrón «init una sola vez» con el
byte `[objeto+0xFA]` (p. ej. `0x43787F8A: ldrb.w r3,[r3,#0xfa]` / `cmp #1` / `b.w` al init) existe en la
imagen y es **estado del carril**, no del sello. **VERIFICADO EN BYTES + INFERIDO**

---

## 10. Límites

1. **No hay corrida nueva**: este informe es aritmética y lectura sobre capturas ya versionadas. La sonda que
   cerraría el mecanismo (§6.1) no se ha ejecutado: exige compilar QEMU y arrancar, y no es de este encargo.
2. Los instantes de la cámara salen del **anillo** (`bt.bin`) ya extraído; los de la 4.20 c2 y del `act_cmp`
   de la 4.20 c1 vienen de los informes 41/42/53, no de volver a leer el `.bin` (que no está en este repo).
3. **El reloj del emulador no se puede normalizar contra su klog** (§1): las columnas del emulador se leen
   dentro de cada sumidero. Todos los números de §4-§5 son del **anillo**; los del klog (§3) sólo se comparan
   entre sí.
4. La `av-cam.bin` de los paquetes 4.11/4.20 (`b8ad482f…`, `88fb9415…`) **no está en este repo**; la
   comparación de §6.1 exige que el orquestador las traiga de `build/wbi_propio/`.
5. `LC start.` es una marca de av-cam; que su primera ejecución sea "el" despacho de la fila 0x41 se apoya en
   tema 42/43 (**VERIFICADO EN BYTES** allí), no en una medida nueva de aquí.
6. El caso «cámara 4.09» (`20261128-reanudacion-normal`, sin `LC start.`) queda fuera a propósito: es otra
   versión y así lo fijó la corrección C-2.
