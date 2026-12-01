# Tema 41 — Cronología fina de la reanudación: quién publica y quién lee la temperatura

| | |
|---|---|
| Caso | EMU-WBI-100 / CAM-418 · emulador G22 bajo QEMU (RE **estática + volcados**, sin QEMU) |
| Fecha | 01-12-2026 |
| Estado | **cerrado en lo medible**; la marca de av-cam no existe en la captura (lo que hay que instrumentar queda en §6) |
| Test | `tests/test_emu_wbi_41_cronologia.py` (7, en verde; normalización + hitos + bytes) |
| Parche | ninguno (no hace falta modelo nuevo: es cronología y RE) |
| Fuentes | `analysis/camera-dumps/20261128-reanudacion-normal/{bt-0.bin,klog.txt}` (4.11), `analysis/camera-dumps/20261130-419-reflash/lectura/0001-203730/{bt.bin,kl.txt}` (4.19/4.20), `analysis/camera-extract/usr/kmod/upm.ko`, `usr/lib/libObj.so` |
| Relacionados | `tema-03-termicos.md`, `tema-29-lc-start.md`, `tema-30-off19.md`, `tema-36-quien-pide-19.md` |

Etiquetas: **MEDIDO** (leído en un volcado real, con fichero/línea), **VERIFICADO EN BYTES** (offset/fichero),
**INFERENCIA** (deducido del código, se dice de dónde), **HIPÓTESIS** (a probar y cómo).

Sin cámara, sin SWD, sin flasheo, sin QEMU. Nada commiteado.

---

## 0. Respuesta corta

1. **Unidad y época (MEDIDO + test):** las marcas del anillo `boottime` son un **`u64` en nanosegundos desde el
   reset del SoC**, no texto: cada registro es `{u64 t, char txt[0x40]}` (0x48 B). El `.txt` que reparte el
   repo (`strings`) **pierde la marca**; hay que leer el `.bin`. Contraste independiente: `L: Kernel Jump` del
   anillo y `WARMBOOT` del `klog` coinciden a **+0,110/+0,111 ms** en los tres arranques (tabla §1.2).
2. **Comparables sí, con dos condiciones:** dentro de un ciclo de encendido son monótonas y de resolución 1 µs;
   **cada reset reinicia el contador**, y el anillo de la 4.19 guarda **tres ciclos** (hay que partirlos por el
   retroceso de `t`). Entre capturas se comparan por delta contra un hito común (aquí, `ACT_ALL`).
3. **No existe ninguna marca de av-cam ni del chequeo de upm** en los anillos: av-cam escribe a una cola UIPC y
   upm recalcula en su hilo sin `printk`. La única huella es la consecuencia: `EV OFF add_off_factor: 0x13`.
4. **El ancla repetible es `LC start.` → `add_off_factor: 0x13` = +36,1 / +36,0 ms** en los dos ciclos que
   fallan (dos arranques distintos). En la 4.11 no hay `LC start.` ni `0x13` ni `SUS_ERROR` (§2).
5. **Lo que cambia es el orden**, no el valor: en la 4.19/4.20 el `0x13` cae **dentro** de `ACT_ALL`, 2,3–4,8 ms
   antes de cerrar el último componente (`act_cmp: f8`), y `APP_ON` llega **0,4–13,1 ms** antes de que la app se
   vaya (`by check: 0x1`); en la 4.11 no hay factor térmico y el único factor (`0x7`) sale **783,6 ms después** de
   `APP_ON` (§3).
6. **Corrección a `tema-29` §1.2/§3.3 (MEDIDO hoy):** decía «89 ms antes del factor»; el delta real es **+36,0 ms
   después de `LC start.`** (los 89 salen de restar índices de línea, no tiempos). Pendiente de que el
   orquestador lo anote en `correcciones.md`.

---

## 1. Formato de las marcas: unidad, resolución y comparabilidad

### 1.1 Estructura del anillo (VERIFICADO EN BYTES)

`0x834C0000`, cabecera de `0x18` B `{u32 "WCUN", u32 ini=0x18, u32 wpos, u32 fin, u32 texto=0x40, u32 cuenta}`
y detrás registros de `0x48` B: `{u64 t, char txt[0x40]}` (Loaders ya descritos en `tema-07` §2). El volcado
crudo de la 4.11 (`bt-0.bin`, 131 072 B) da cabecera `WCUN 0x18 0xC618 0x1FFF8 0x40 0x2BF` y **704 registros
válidos**; el de la 4.19 (`bt.bin`) da `WCUN 0x18 0x19098 0x1FFF8 0x40 0x590` y **1576 válidos**. Las ranuras
vacías son `0xFFFFFFFFFFFFFFFF`.

**Orden cronológico:** el registro más antiguo es el índice `(wpos-0x18)/0x48`; hay que rotar (`tema-07`/`tema-21`
ya describían la cabecera, y `scripts/wbi/diff_boottime.py` ya normaliza el `0x48`… pero **no ordena por `t`**).
Tras rotar, `t` es estrictamente creciente dentro de un ciclo (**MEDIDO**, test).

### 1.2 Unidad y época (MEDIDO) — contraste con `klog`

`klog` sí imprime `[ s.mmmuuu]` (segundos con microsegundos); el anillo da `t` en ns. Tres arranques, mismo
delta sistemático:

| arranque | `L: Kernel Jump` (anillo) | `WARMBOOT` (klog) | Δ |
|---|---|---|---|
| 4.11 `boottime.txt:8` / `klog.txt:2` | 2641,268 ms | `[    2.641378]` | **+0,110 ms** |
| 4.19 ciclo 1 `bt.txt:8` / `kl.txt:2` | 2808,822 ms | `[    2.808932]` | **+0,110 ms** |
| 4.19 ciclo 2 `bt.txt:1040` / `kl.txt:113` | 2884,442 ms | `[    2.884553]` | **+0,111 ms** |

⇒ `t` es **ns** (contador de 1 GHz) con la **misma época que el reloj monótono del kernel**; el desfase fijo
(+110 µs) es el tiempo entre la línea del cargador y el primer `printk`. Prueba de la resolución: líneas
consecutivas del mismo ciclo difieren 0,1–20 µs de forma estable.

### 1.3 Comparabilidad (MEDIDO)

* **Dentro de un ciclo:** sí, monótona y sin ambigüedad; deltas al µs.
* **Entre ciclos del mismo anillo:** el contador **se reinicia en cada reset**. El anillo de la 4.19 tiene
  **3 ciclos** (0,367→13,802 s; 0,356→6,096 s; y un resto de 0,356 s) y el salto se detecta por `t[i+1] < t[i]`.
  Sin esa separación se comparan fotogramas de arranques distintos (mi test lo comprueba).
* **Entre capturas distintas:** sí, pero **por delta contra un hito común**; los absolutos no se alinean al
  milisegundo porque el arranque tarda distinto (arranque del cargador 366,6 ms en la 4.11 vs 356,2 ms en la
  4.19 ciclo 2; `Kernel Jump` 2641,3 vs 2884,4 ms). `ACT_ALL` es el mejor hito: es el único común a las dos.

---

## 2. Cronología medida (ns → ms)

### 2.1 4.11, reanudación buena (`20261128-reanudacion-normal/bt-0.bin`, un solo ciclo, 704 registros)

| t (ms) | marca |
|---|---|
| 366,644 | `L: BOOT (VER 01.90)` |
| 2641,268 | `L: Kernel Jump[MODE#11 NR_RES#0]` |
| 2716,374 / 2716,731 | `008E B UPM` / `008E E UPM` (reanudación del driver; **no** muestrea temperatura, §4.2) |
| 5396,024 | `155 M      mount for check done.` |
| **5627,214** | **`EV OFF IM_RES_CMP -> ACT_ALL`** |
| 5904,659 | `EV OFF: act_cmp: 155, act_count:1` |
| 15043,517 | `EV OFF: act_cmp: f8, act_count:0` (hueco mudo de **9138,9 ms** desde el anterior) |
| 15043,814 / **15043,849** | `EV OFF UNSET_TIMEOUT` / **`ON_CMP -> APP_ON`** |
| 15827,437 | `EV OFF add_off_factor: 0x7` = **APP_ON + 783,588 ms** |
| 15827,496 / 15827,534 | `SET_TIMEOUT: sec:0x0` (APP_ON + 783,647) / `go inact_app(active) by off: 0x7` (+783,685) |

Ausencias (MEDIDO, test): **0** `LC start.`, **0** `add_off_factor: 0x13`, **0** `by check`, **0** `SUS_ERROR`.

### 2.2 4.19/4.20 sellado en el PC (`…/0001-203730/bt.bin`): dos ciclos que fallan, idénticos en orden

| t (ms) ciclo 1 / ciclo 2 | marca |
|---|---|
| 2808,822 / 2884,442 | `L: Kernel Jump[MODE#11 NR_RES#0]` |
| 2888,337 / 2963,916 | `008E B UPM` (y `E` a +0,36 / +0,35 ms) |
| 3129,896 / 3208,580 | `155 M      mount for check done.` |
| **3451,573 / 3334,254** | **`EV OFF IM_RES_CMP -> ACT_ALL`** |
| 4314,460 / 3477,350 | `EV OFF: act_cmp: 155, act_count:1` |
| **4933,488 / 5009,047** | **`2:    3 B  LC start.`** (módulo 3; en la 4.11 no aparece) |
| **4969,600 / 5045,064** | **`EV OFF add_off_factor: 0x13` = LC start + 36,112 / + 36,017 ms** |
| 4974,371 / 5047,402 | `EV OFF: act_cmp: f8, act_count:0` (el `0x13` cae **2,77 / 2,34 ms antes**) |
| 4974,636 / 5047,824 | `EV OFF UNSET_TIMEOUT` (`0x13` + 5,04 / + 2,76 ms) |
| 4974,667 / 5047,858 | `EV OFF ON_CMP -> APP_ON` |
| 4975,054 / 5060,907 | `EV OFF SET_TIMEOUT: sec:0x0` |
| 4975,082 / 5060,947 | `EV OFF go inact_app(active) by check: 0x1` (**APP_ON + 0,415 / + 13,089 ms**) |
| 5795,221 / 5900,999 | `EV OFF add_off_factor: 0x1d` (**`by check` + 820,139 / + 840,052 ms**) |
| 5795,252 / 5901,032 | `EV OFF setting SUS_ERROR` (0x1d + 31 / + 33 µs) |
| 5952,033 / 6051,845 | `EV OFF add_off_factor: 0x13` otra vez (SUS_ERROR + 156,781 / + 150,813 ms) |

Todo esto está fijado con tolerancia de 0,15 ms en `tests/test_emu_wbi_41_cronologia.py`.

---

## 3. Qué cambia entre las dos capturas: orden y tiempo (cuantificado)

1. **Orden (lo importante).** En la 4.19/4.20 la secuencia es
   `ACT_ALL → LC start. (+1,48/+1,67 s) → 0x13 (+36 ms) → act_cmp f8 (+2,3–4,8 ms) → APP_ON (+0,03 ms) →
   by check (+0,4/+13,1 ms) → 0x1d (+0,82/0,84 s) → SUS_ERROR → 0x13 (+0,15 s)`: **el apagado térmico entra
   antes de que termine la activación de la app**. En la 4.11 no hay ni `LC start.` ni `0x13`; su único factor
   (`0x7`) sale **después** de `APP_ON` y la app se va por `by off: 0x7`, no por `by check`.
2. **La fase de activación se acorta 5,5–6,2×**: `ACT_ALL → APP_ON` = **9416,6 ms** (4.11) vs **1523,1 /
   1713,6 ms** (4.19 c1/c2). El hueco mudo entre `act_cmp: 155` y `act_cmp: f8` es **9138,9 ms** vs
   **659,9 / 1570,1 ms** (5,8–13,9× menos; el ciclo 1 es el más corto de todos).
3. **El arranque se adelanta ~0,25 s** (`Kernel Jump` 2641,3 → 2808,8/2884,4 ms) y el `mount for check done`
   **2,19–2,27 s** (5396,0 → 3129,9/3208,6 ms).
4. **No cambia ni un hito previo**: `IM_RES_CMP → ACT_ALL`, `Ia 094_act_all`, `102`, `155` (`SAS:res_android`)
   y `0f8` aparecen en el mismo orden y con las mismas líneas; tampoco cambian los valores de `act_cmp`
   (`102/155/f8`) ni sus cuentas (`2/1/0`).
5. **Sí cambia el desenlace temporal del apagado**: 0,82–0,84 s entre `by check: 0x1` y el `0x1d`, y 0,15 s
   entre `SUS_ERROR` y el segundo `0x13` (en la 4.11 no hay ninguno de los tres).
6. **Riesgo de lectura:** el `0x7` de la 4.11 es del pulsador (sale con `APP_ON + 783,6 ms` y por
   `by off`), no térmico; no sirve de control negativo del 19. El control válido es que la 4.11 **no tiene**
   `0x13` en 19,26 s de registro.

---

## 4. Quién publica y quién lee: cadena exacta (bytes)

### 4.1 El dato

* **Publica av-cam**: `0x43989F08` (asíncrono, cola `0x002802E0`) y `0x4398CA74` (síncrono, cola `0x002802DF`),
  payload `{validez, 00, código u16 LE}` leído de `registro[0x72]`/`registro[0x70]`; el decodificador de la
  trama es `0x43989EC8` (`registro[0x70] = (src[0x29]<<8) | src[0x2A]`, `registro[0x72] = 1`) — `tema-29` §2,
  `tema-33` §tabla, `tema-36` §4. **VERIFICADO EN BYTES** en su día; hoy sólo reuso la conclusión.
* **Lee upm**: `k_upm_apicb_box_temperature` (`upm.ko` `0x7808`, registrado para `0x002802E0`) → `memcpy` a
  `.data+0x346` → si cambia el informe, `upm_copy_heat_alert_box` (`0x7400`) + `k_upm_notify_heat_alert`
  (`0xcbc`, que **se manda a su propia cola `0x924223`**, no a userland) + `k_upm_update_heat_check`
  (`0xd6f0`, petición síncrona a su propia cola `0x924224`, sin temporizador).
* **Muestreo síncrono**: **el único sitio de `upm.ko` que nombra `0x2802DF`** es el pool de
  `k_upm_init_battery` (`0x7b4c`, literal en `0x8174`; **VERIFICADO EN BYTES** y en test). Es el **primer
  chequeo térmico del arranque** y ocurre en el *insmod* (`init_module` lo llama en `.init.text+0x4c`).
  El bracket `008E B UPM` / `008E E UPM` que sí está en el anillo es `k_upm_resume` (`0x126b8`, 68 B: Backup,
  DFS y batería) y **no pide temperatura** (test) — **no vale como marca térmica**.

### 4.2 Quién lee el nivel (la mitad que faltaba)

* `upm.ko` registra en `k_upm_init_battery` una tabla de pares (pool `0x80f8…0x81ac`) que asocia cada
  manejador con el id de su cola: `0x8140`/`0x8144` = `k_upm_apicb_box_temperature` ↔ `0x002802E0`, y
  `0x8150`/`0x8158` = **`k_upm_apicb_heat_alert_self_get (0x520)` ↔ `0x924126`** (en medio, una palabra 0).
* **El lector del nivel es `libObj.so`**: contiene el literal `0x00924126` en `0x43dcf0`, `0x43dd88`,
  `0x43e044` (envoltorio de 6 instrucciones en `0x43dcf4`: `mov r1,r0; ldr r0,=0x924126; b.w 0xe2238`, que es
  el veneer al servicio de envío del IPC —`bx pc` → `0xe2750`, `ldr pc,[ip,#0x908]`—, no la PLT) y el
  `0x00920112` en `0x43e3a8` (**VERIFICADO EN BYTES**, barrido exhaustivo de `usr/`); que ese servicio sea el
  envío síncrono es **INFERENCIA** por su forma (destino + mensaje, sin cola de respuesta). Ese `self_get` es el que, con nivel 3/4/5 y `kind=1` (caja), manda `{0x920141, 19, 0x1c, 0x21}`
  a `0x920021` (`tema-03` §2.4, `tema-04` §3.2).

**Cadena, en orden exacto:**

```
trama sub-micro → av-cam 0x43989EC8 (registro[0x70]/[0x72])
   → publica 0x2802E0 (o responde 0x2802DF)
   → upm 0x7808 → upm_calc_heat_alert → upm_copy_heat_alert_box (nivel 1..5)
   → upm 0xcbc (a su cola 0x924223) y 0xd6f0 (heat-check spool, cola 0x924224)
   → libObj 0x43dcf4 pide 0x924126
   → upm 0x520 (self_get): responde nivel y, si toca, {0x920141,19,0x1c,0x21} a 0x920021
   → k_upm_off_factor_handler_* / add_off_factor (0xe930) → EV de la app
   → anillo boottime: `EV OFF add_off_factor: 0x13`
```

Ningún tramo tiene temporizador: todo son saltos de cola en hilo propio (µs). Por eso el **único número
medible de la cadena es su total**: **LC start. → 0x13 = 36,0 ms** (dos arranques, ±0,1 ms).

---

## 5. Qué temporización tendría que modelar el emulador (con los números medidos)

| # | Pieza | Modelo que exige la cámara | Número medido |
|---|---|---|---|
| 1 | Muestreo síncrono `0x2802DF` | sólo en el *insmod* de upm (`k_upm_init_battery`) y cuando un cliente lo pide; **no** en `k_upm_resume` | único literal de `upm.ko` (test) |
| 2 | Publicación asíncrona `0x2802E0` | por trama decodificada, **no periódica**; tras reiniciar LC el registro puede valer `0x0000` (validez 0/1) | 0 marcas en el anillo |
| 3 | Reacción de upm | inmediata, misma pasada de su hilo; sin `sleep` | µs (colas internas) |
| 4 | Total av-cam→factor→app | **>0 y ≤ 36,0 ms** desde `LC start.` | 36,112 / 36,017 ms |
| 5 | El `0x13` frente al cierre de `ACT_ALL` | llega **antes** de `act_cmp: f8` | 2,77 / 2,34 ms antes |
| 6 | `0x13` → `UNSET_TIMEOUT` → `APP_ON` | 2,8–5,0 ms, luego ≤0,04 ms | 5,04/2,76 y 0,03/0,04 ms |
| 7 | `APP_ON` → `by check: 0x1` | inmediato (no espera al usuario) | 0,415 / 13,089 ms |
| 8 | `by check` → `0x1d` → `SUS_ERROR` | ~0,83 s y luego µs | 820/840 ms y 31/33 µs |
| 9 | `SUS_ERROR` → 2.º `0x13` | ~0,15 s | 156,8 / 150,8 ms |
| 10 | Cadencia de la traza del arnés | hoy `A6K_TERMICA_PERIODO_MS 200` (`130-termica-traza.patch`): **no ve** una ventana de 36 ms | bajar a ≤5 ms o marcar por evento |

**Nunca más permisivo:** si el modelo no puede decidir el valor (registro desconocido), debe emitir el
`0x0000` con validez 0/1 como la cámara tras reiniciar LC — es el caso que dispara el 19 — y no el `611` de la
trama rejugada.

---

## 6. Falta la marca de av-cam: qué instrumentar y cómo compararlo

En la cámara **no hay** marca (av-cam no imprime y upm tampoco), así que hoy la captura sólo da la **cota
superior** de la cadena (36,0 ms) y su posición relativa (antes de `act_cmp: f8`). Para partirla en dos hacen
falta marcas del emulador, con el mismo reloj del anillo:

1. **`A6K_TEMP_SND`** — en el punto donde el arnés modela el servicio `0x2802E0`/`0x2802DF` (hoy
   `scripts/emu/maquina/13-termicos.patch` + `11-submicro-vivo.patch`): escribir en el anillo `boottime` una
   línea `2:   92 M  EV TEMP_SND: <validez> <código>` con el `u64` ns que usa `a6k_bt_*`. Da `t_pub`.
2. **`A6K_SELF_GET`** — al entrar en `k_upm_apicb_heat_alert_self_get` (`upm.ko 0x520`) y al emitir el
   `{0x920141,19,…}`: `EV SELF_GET` y `EV OFF_FACTOR: 0x13`. Da `t_ask` y `t_fac`.
3. **Comparación** (los tres deltas, no los absolutos):
   `LC start.→TEMP_SND` > 0; `TEMP_SND→OFF_FACTOR` > 0; y la suma **≤36,0 ms** con la misma
   descomposición relativa que la cámara; además `OFF_FACTOR` debe caer **2,3–4,8 ms antes** de
   `act_cmp: f8` y **antes** de `APP_ON`. Si el emulador da la suma correcta pero el `0x13` después de
   `APP_ON`, el modelo es más permisivo y no vale.
4. Alternativa sin tocar el árbol de QEMU: `A6K_TRACE` ya escribe líneas de traza a un fichero con reloj
   virtual; basta sellarlas con `qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL)` y restar contra el `EV OFF
   IM_RES_CMP -> ACT_ALL` del anillo (error <1 ms), que es lo que hace imposible hoy el desfase de 110 µs.

**Instrumentación propuesta** (va como diff al orquestador, no lo he aplicado): en
`scripts/emu/maquina/13-termicos.patch`, donde se sirve la trama, emitir una línea al anillo con el contador
`a6k_bt_put()` en vez de un `qemu_log`, para que salga en `bt.txt` con formato idéntico al de la cámara:

```diff
-    /* térmicos: código de caja servido en la trama */
-    a6k_bt_add(0x92, "EV THERMAL: %d", code);
+    /* térmicos: una marca por publicación, con el mismo reloj (ns) del anillo */
+    a6k_bt_add(0x92, "EV TEMP_SND: %02x %04x", validez, code);
+    a6k_bt_add(0x92, "EV SELF_GET");
```

*(Sólo es el formato; el sitio exacto lo decide quien integre, y `a6k_bt_add` es de `121`/`134`.)*

---

## 7. Abierto y riesgos

* **`T41-1`** (ABIERTO, para el orquestador): anotar en `correcciones.md` el delta real `LC start. → 0x13`
  = **+36,0 ms** (no 89 ms) y que `008E B UPM` **no** es un muestreo térmico.
* **`T41-2`** (ABIERTO): `diff_boottime.py` ordena por posición en el fichero, no por `t`; con anillos
  rotados o multi-ciclo (el de la 4.19) compara fotogramas de arranques distintos. Criterio de cierre: partir
  por retroceso de `t` y rotar por `wpos` (la lógica está en el test de este tema).
* **Riesgo:** los 36,0 ms son la **suma** de cuatro saltos de cola; si en el futuro se mide la parte de av-cam
  en cámara, habrá que rehacer la cota. Con lo que hay, exigir «suma ≤36 ms y orden exacto» es lo máximo
  defendible sin ser más permisivo que la cámara.
* **HIPÓTESIS** (de `tema-29`, sigue abierta y este tema no la toca): el código que ve upm es `0x0000` con la
  compuerta a 1 porque el registro del sensor aún no se ha refrescado tras reiniciar LC.
