# Tema 42 — ¿Reinicia av-cam el módulo LC al reanudar? (la pieza que falta para el `0x13`)

| | |
|---|---|
| Caso | EMU-WBI-100 / CAM-418 · emulador G22 bajo QEMU |
| Fecha | 01-12-2026 |
| Estado | **cerrado en la cámara y en lo estático; el emulador queda sin medida nueva** (bloqueo en §5, con la traza del anillo que ya estaba en disco) |
| Parche | `scripts/emu/maquina/142-termica-instante.patch` (+ una línea al final de `orden.txt`) |
| Test | `tests/test_emu_wbi_42_avcam_lc.py` (5 casos, en verde, sin QEMU) |
| Fuentes | `analysis/camera-dumps/20261128-reanudacion-normal/bt-0.bin` (4.11), `analysis/camera-dumps/20261130-419-reflash/lectura/0001-203730/bt.bin` (4.19, 2 ciclos), `analysis/camera-dumps/20261130-420-instalacion/lectura/0001-211628/bt.bin` (4.20), `analysis/emu-wbi-100/tema-21/emulador-20261130-419-corregido/bt.bin` (emulador, 4.19 sellada en el emulador), `analysis/rea-independent/input/av-cam.bin` |
| Relacionados | `tema-29-lc-start.md`, `tema-33-lc-re.md`, `tema-36-quien-pide-19.md`, `tema-41-cronologia.md`, `correcciones.md` C-1 |

Etiquetas: **MEDIDO** (volcado o ejecución, con ruta/instante), **VERIFICADO EN BYTES** (fichero/offset/
instrucción), **INFERENCIA** (deducido del código), **HIPÓTESIS** (a probar y cómo). Sin cámara, sin SD,
sin flasheo. Un QEMU a la vez, matado por PID; todas las pruebas se hicieron en `~/.cache/a6000-emu/ag42`.

---

## 0. Respuesta corta

1. **`LC start.` no es un aviso de reanudación: es el arranque de av-cam.** La marca la imprime
   `0x437C1468` y la llama, una sola vez e incondicionalmente, `0x437881BE`, **dentro** de la función que
   entra en `0x43787F78` y que, nueve instrucciones antes de esa llamada, carga el literal
   `0x43CA1748` = **`"[CAMERA_MAIN]: Liro Start"`**. **VERIFICADO EN BYTES** hoy (barrido `ldr`+`add rD,pc`
   de la imagen entera: la cadena sólo la referencia `0x43787F78`/`0x43787F7E`). No hay PM, ni UIPC, ni
   temporizador, ni lista de suspendidos en el camino: es el hilo principal del proceso.
   ⇒ Reinicio de LC = **av-cam arrancó**. Ningún mensaje que modelar.
2. **La 4.11 no reinicia LC; la 4.19/4.20 sí, al final de `ACT_ALL`** (**MEDIDO**, cuatro ciclos de
   tres capturas): `LC start.` cae **+1,47…+1,67 s después** de `ACT_ALL`, a **+620/+1532/+630 ms** de
   `act_cmp: 155`, y **+35,9…+36,2 ms antes** del `add_off_factor: 0x13` (**36,112 / 36,017 / 36,127 ms**).
   En la 4.11 no hay ni una `LC start.` en todo el anillo (19,26 s de registro, tema 41).
3. **El emulador sí reinicia LC, pero en otra fase** (**MEDIDO** en la captura del tema 21): `LC start.`
   a **7139,880 ms**, `ACT_ALL` a 8283,321 ms ⇒ **1143,4 ms antes** de `ACT_ALL` (dentro del *resume* de
   PM, `PM: resume finished` −318,1 ms) y **0** `add_off_factor` en todo el anillo. El hueco
   `act_cmp: 155 → f8` del emulador es **612,2 ms**, del mismo orden que los 659,9 ms de la cámara: la fase
   de activación es la misma, lo que cambia es **cuándo** arranca av-cam dentro de ella.
4. **Valor publicado: no medible en la cámara** (ni av-cam ni upm dejan marca; el anillo sólo guarda la
   consecuencia) y **no medido hoy en el emulador** (§5). Lo único firme: para que salga el 19, upm tuvo
   que ver la compuerta `.data+0x38E = 1` y un código **≤ 0x1A0** (416); el candidato sigue siendo
   `{1, 00, 0x0000}` — **HIPÓTESIS** heredada del tema 29, **no** confirmada aquí.
5. **Veredicto: el emulador NO reproduce el `0x13`**, y no porque falte el reinicio de LC (lo imprime),
   sino porque (a) lo hace en otra fase y (b) el código que upm tiene entonces es el de la trama
   rejugada (`611 = 0x263 > 416`) ⇒ nivel 2. La pieza que falta es **el valor de la ventana**, no la marca.

---

## 1. La prueba de que `LC start.` es el arranque de av-cam (bytes)

**VERIFICADO EN BYTES** en `analysis/rea-independent/input/av-cam.bin` (base `0x43541000`, la del repo):

| qué | valor |
|---|---|
| Cadena `"[CAMERA_MAIN]: Liro Start"` | `0x43CA1748` (fichero `0x766748`) |
| Referencia (par `ldr`+`add rD,pc`) | `0x43787F78` (`ldr r3,[pc,#0x32c]`, pool `0x437882A8`=`0x005197C6`) + `0x43787F7E` (`add r3,pc`) |
| Función que la impronta | `0x43787F78` — es la **entrada** (es la que está en la tabla estática de `.data` `0x43FD361C` como `0x43787F79`, con `{prio 7, pila 0x1000, …, 2}`) |
| Llamada a la que imprime `LC start.` | `0x437881BE` → `bl 0x437C1468` (única llamada en toda la imagen; control del barrido: sale 1 y sólo 1) |
| `LC start.` | `0x43CA7727` (tema 33; el tema 29 daba `0x43CA3727`, desplazada 0x3000) |

**INFERENCIA**: `0x43787F78` es el cuerpo del hilo principal de av-cam («Liro Start» = arranque de la
aplicación) y la marca del módulo LC (`Camera2::LC`, `lc_BracketAF.cpp`) se emite **al inicializarlo**,
~0x240 B después de entrar. Por eso:

* 4.11: av-cam **no** arrancó en la reanudación (siguió vivo desde la instantánea) ⇒ 0 marcas, 0 factor.
* 4.19/4.20: av-cam **arrancó** (LC incluido) durante la activación de la app ⇒ marca y, 36 ms después, el 19.
* emulador: av-cam **arranca** durante el *resume* de PM, 1,14 s antes de `ACT_ALL`.

Ninguna de las tres encaja con «aviso del PM», «módulo en la lista de suspendidos», «mensaje UIPC»,
«temporizador» ni «handover»: el emisor no tiene condición propia (tema 33) y la única condición es
**que el proceso arranque**.

---

## 2. La cámara, con las dos WBI (**MEDIDO**, ms del anillo `boottime`)

| instante | 4.11 (buena) | 4.19 ciclo 1 | 4.19 ciclo 2 | 4.20 |
|---|---|---|---|---|
| `IM_RES_CMP -> ACT_ALL` | 5627,214 | 3451,573 | 3334,254 | 3452,633 |
| `act_cmp: 155, act_count:1` | 5904,659 | 4314,460 | 3477,350 | 4297,052 |
| **`LC start.`** | **no existe** | **4933,488** | **5009,047** | **4926,595** |
| Δ `LC start.` − `ACT_ALL` | — | **+1481,9** | **+1674,8** | **+1474,0** |
| Δ `LC start.` − `act_cmp: 155` | — | +619,0 | +1531,7 | +629,5 |
| **`add_off_factor: 0x13`** | **no existe** | **4969,600** | **5045,064** | **4962,722** |
| Δ `0x13` − `LC start.` | — | **+36,112** | **+36,017** | **+36,127** |
| `act_cmp: f8` (cierra `ACT_ALL`) | 15043,517 | 4974,371 | 5047,402 | 4965,908 |
| Δ `f8` − `LC start.` | — | +40,9 | +38,4 | +39,3 |
| valor publicado `0x2802DF/E0` (validez, código) | **no medible** | **no medible** | **no medible** | **no medible** |
| instante de la publicación | **no medible** | **no medible** | **no medible** | **no medible** |
| 2.º `0x13` y `0x1d`/`SUS_ERROR` | **no** | sí (5795,2 / 5952,0) | sí (5901,0 / 6051,8) | sí (5790,3 / 5938,7) |

Lo que la cámara **no** da: ni el valor que av-cam publicó, ni su instante, ni el nivel que calculó upm.
Sólo se sabe lo que el código exige para emitir 19: compuerta a 1 y código ≤ 0x1A0 (tema 03 §2), y que en
ese arranque la cámara estaba fría (aviso de calentamiento en pantalla, BRIEF).

---

## 3. El emulador, con la captura que ya estaba en disco (**MEDIDO**)

`analysis/emu-wbi-100/tema-21/emulador-20261130-419-corregido/bt.bin` (WBI 4.19 **sellada por el propio
arnés**, 786 registros con texto):

| instante | valor (ms) |
|---|---|
| `PM: resume start` | 5,455 |
| `LIRO resume start` / `liroapp resume end` | 6844,705 / 7008,596 |
| `LOGOdisplay:Panel ON` | 7085,994 |
| **`LC start.`** | **7139,880** |
| `PM: resume finished` | 7458,030 |
| **`IM_RES_CMP -> ACT_ALL`** | **8283,321** |
| `act_cmp: 102` / `155` / `f8` | 10675,556 / 10675,671 / 11287,872 |
| `ON_CMP -> APP_ON` | 11292,780 |
| `add_off_factor` (cualquiera) | **0 apariciones** |

Δ `LC start.` − `ACT_ALL` = **−1143,4 ms**; Δ `LC start.` − `PM: resume finished` = **−318,1 ms**;
Δ `f8` − `155` = **612,2 ms**. Las cinco columnas del cierre, en el emulador: (1) LC start **antes** de
ACT_ALL, (2) valor publicado: **sin medir**, (3) instante: **sin medir**, (4) nivel de upm: sin medir
*en esta captura* (la medida del sello del tema 03 da código **611** ⇒ nivel **2**), (5) `0x13`: **no**.

---

## 4. Tabla de cierre (dos WBI × dos máquinas)

| | **Cámara 4.11** | **Cámara 4.19/4.20** | **Emulador, WBI 4.19** |
|---|---|---|---|
| 1. `LC start.` vs `ACT_ALL` | **no hay marca** | **+1474…+1675 ms (después)** | **−1143 ms (antes)** |
| 2. valor publicado (validez, código) en `0x2802DF/E0` | no medible | no medible (cota: ≤0x1A0 con compuerta 1) | **sin medir** (sonda 142 lista, §5); en el sello: `611` |
| 3. instante de la publicación | no medible | no medible | sin medir |
| 4. valor que lee upm → nivel | desconocido → **5** (emitió 19) | desconocido → **5** | `611` → **2** (tema 03/29) |
| 5. `add_off_factor: 0x13` | **no** | **sí, +36,0…+36,1 ms tras LC start** | **no** (0 apariciones) |
| ¿reproduce el 0x13? | — (es el control negativo) | — (es el caso guía) | **NO**: reinicia LC en otra fase y con el código rejugado |

---

## 5. Por qué no hay medida nueva del emulador (bloqueo, con su traza)

Hoy, en `ag42`, **no arranca userland ninguna reanudación**: la escalera del paquete 4.20 y las
reanudaciones de tres NAND del arnés se paran siempre en el mismo sitio, **con mi binario y con otro
ajeno**:

| prueba | comando | resultado |
|---|---|---|
| escalera 4.20 (NAND nueva) | `completa.py escalera build/wbi_propio/cfw-420-sellada-pc-a5/package-4.20/firmware_packed.dat … --minutos 15` | instala (`nflasha5 0x25b53e0 B @ 0x3b40000`) y el invitado se para en «WBI partition[5]» |
| reanudación 4.19 (`arnes/bt419/e.nand`) | `completa.py registro … --segundos 70` con `A6K_TERMICA_INST=1` | klog acaba en `[3.007] WBI partition[5]`; anillo en `mumindrv` (3,19 s) |
| reanudación 4.11 (`arnes/rtc411/escalera.nand`) | idem | igual |
| reanudación 4.15 (`arnes/usb415/escalera.nand`) | idem, con y sin sonda, y **con el binario de `ag31`** | igual: `[6.105] WBI partition[5]`, vCPU en `WFI` (8 % CPU) |

`vm/qemu.log` se queda en **`stage 1 (loader)`**: falta el paso `LD3: Load Image WBI0 MODE#11` que sí
aparece en los registros buenos del arnés (`completo/arnes/usb415/vm/qemu.log`), y el *power-on* es
**`(DDR and IRAM cleared)`** en vez de `after OFF_BY_BIS (DDR kept, RMEM#27)`. **INFERENCIA**: el cargador
decide arranque en frío y el kernel se para tras el driver `wbi`; no es mi parche (con
`A6K_TERMICA_INST` sin definir el temporizador no existe) ni el binario (el de `ag31`, del 30-11, hace lo
mismo). Sin userland no hay `LC start.` ni `.data` de upm que medir. Queda como pendiente **`T42-2`** con
su criterio de cierre: volver a medir las cinco columnas en cuanto una reanudación llegue a `ACT_ALL`.

**Medida lateral MEDIDO que sí deja esta sesión**: una sonda que barra 4 MB cada 2 ms **hambrea al
invitado** (con ese barrido la escalera se quedó congelada en 1,015 s de reloj de invitado y `wpos` sin
moverse); el parche 142 barre **1 MB cada 50 ms** y no se nota.

---

## 6. El parche: `142-termica-instante.patch`

Qué añade (`qemu/hw/arm/sony_a6000.c`, 127 líneas útiles; aplica **en orden** sobre 28455f9 —el test
`tests/test_emu_wbi_25_integracion.py` lo comprueba— y la línea está al final de `orden.txt`):

1. Localiza el `.data` de upm por la firma de `+0x60c` (la misma del parche 130) y valida el candidato
   con los dominios de `+0x38e` (compuerta 0/1), `+0x120` (`kind` 0/1) y `+0x124` (nivel 0…5).
2. Cada **2 ms** lee el bloque publicado (`+0x346`, `{validez,00,código u16}`), la compuerta, el nivel,
   `kind` y `copia`; **cuando cambian**, apunta en el **anillo `boottime`** (mismo reloj `ns` del
   invitado, `a6k_bt_line`) `EV TEMP_PUB: val=… code=… gate=…` y `EV TEMP_LVL: … caja=… kind=… copia=…`.
   De ahí salen `t_pub`, el valor, el nivel y su instante **restables contra `LC start.`, `ACT_ALL` y
   `add_off_factor`** sin desfase de fuente (el tema 41 pedía ≤5 ms: son 2).
3. **Sólo lectura**: no escribe ni un byte del invitado y sin `A6K_TERMICA_INST` **no crea ni el
   temporizador** (no cambia nada por omisión). No duplica el modelo del 130 (`termica=`), que sigue
   mandando si se usan los dos.

Uso previsto: `A6K_TERMICA_INST=1 completa.py registro NAND CARPETA --segundos 70` (y la variante de
control con `A6K_TRAMA_POKE=0x3a=0,0x3b=0` del parche 139 para forzar `{1,00,0x0000}` en la trama).

---

## 7. Abierto, riesgos y pendientes nuevos

* **`T42-1`** (para el orquestador, no lo edito): en `docs/PENDIENTES.md` no hay fila del tema 42; el
  pendiente que abre esta sesión es **`T42-2`**.
* **`T42-2`** (ABIERTO): *la reanudación no llega a userland en el árbol del arnés* — `qemu.log` se queda
  en `stage 1 (loader)` (sin `LD3: Load Image WBI0 MODE#11`), klog en `WBI partition[5]`, anillo en
  `mumindrv`, con 4 NAND distintas y 2 binarios distintos (§5). Criterio de cierre: una reanudación que
  llegue a `ACT_ALL` en el emulador; entonces correr la sonda 142 y rellenar §§3–4.
* **`T42-3`** (ABIERTO): el emulador **nunca** ha reanudado una WBI 4.11 en las capturas compartidas, así
  que la columna «emulador 4.11» no tiene todavía medida; criterio: `registro` sobre una NAND 4.11 sellada
  por el arnés y `grep -c 'LC start'` = 0 (como la cámara) o ≠ 0 (arnés más permisivo).
* **Riesgo**: si el código 0 de la cámara **no** fuese `0x0000` sino un valor de la trama recién decodificada,
  el modelo de la sonda (forzar ceros en `+0x3A/+0x3B`) mediría otra cosa; hay que comprobarlo contra el
  `EV TEMP_PUB` real antes de dar por buena la reproducción.
* **Riesgo de lectura**: el `LC start.` de la 4.19 cae **dentro** de la ventana muda `act_cmp 155 → f8`
  (660 ms); cualquier instrumentación con período > 100 ms lo pierde (tema 41 §5.10).
