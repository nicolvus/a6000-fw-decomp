> **El ack de `(0x3100, 0x753F)` sí está en el firmware: `libObj` `0x6922A8` → `0x691ACC` → `0x6908CC` (12-12-2026, medido).**
> Corrige el «no está en ningún binario» anterior. En `libObj` hay **dos** constructores de ack gemelos (`0x4D4168` y `0x6908CC`,
> 184 B de misma secuencia, 60 B distintos en `bl`/`blx` y literales), y el **único** llamador del segundo le pasa `r0 = 0x753F`
> (`0x6922A8 47 f2 3f 50` + `ldr r1,[pc,#0x348] → 0x6925F8 = 0x3100753F` + `b 0x691ACC`). Construye
> `ObjMsg(0x3100,id)` + `Param<int,7>(0xf000)` + `AddParam(0x9502,…)` y envía por `0x690868`: el par exacto del CMP `0x66DE94`.
> Idéntico en las cuatro copias del A6000. Lo que sigue **abierto** es el disparador: único llamador del despachador
> `0x691A10` es `0x69A204` (estado/telemetría), con `r1 = 0` ⇒ rama `0xF000`; la guarda que selecciona el bloque no está fijada.
> Cobertura nueva: `nflasha5` (WBI1, instantánea de RAM) y sus 1 164 secciones (173 MB) no estaban en ningún grupo —
> dan **1** sola materialización de `0x753F` (= `libObj` `0x66DF90`, 16 páginas idénticas, K `0x8D37B000`), **0** palabras
> `0x3100753F` y **0** objetos de ack. Informe [rea-respondedor-753f-20261212](../reports/rea-respondedor-753f-20261212.md) ·
> PENDIENTES `REA-1212-P1-9502` · DIVERGENCIAS D-43as/at.

> **El disparador del ack de `(0x3100,0x753f)` está en los bytes: el volcado de estado despacha el PRIMER id ausente de la `ParamList` (13-12-2026, medido en bytes).**
> `libObj 0x69A204` recorre los ids `0x1200F001..0x1200F03E` (`0x69A22E` → `0x1200F001`; tope `0x69A448` = `0x1200F03F`) y al
> final despacha **el primero que no está** (`0x69A3A4` `mov r0,r5` · `0x69A3A6` `ldr r1,[r7,#0x14]` · `0x69A3A8` `bl 0x691a10`).
> `0x691A10` indexa con `id − 0x1200F001` (pool `0x691CCC` = `0xEDFF0FFF`, `cmp #0x3d`, `tbh` en `0x691A26`, 62 entradas en
> `0x691A2A`): su **caso 22 = `0x1200F017`** es el que emite `(0x3100,0x753f)` (`0x6922A8` → `0x691ACC` → `0x6908CC` → `0x690868`).
> Quién llama al volcado: `0x69C3B0`@`0x69C4A6` en el caso `r0 == 0xC` de su `switch` y el thunk virtual `0x69C81A`
> (`b.w 0x69a204`), hermano del `0x69C86A` (`b.w 0x69a7f0`) del filtro del CMP. **Corrige** el marco del 12-12 (no es la
> respuesta a un mensaje entrante) y fija la guarda que allí quedó abierta. En QEMU **no se pudo cerrar la ejecución**: 6
> corridas, ninguna con pulso válido (`ack753f-e`: 4 ventanas residentes, pulso de 1500 ms, `S2REQ` 0, 0 JPEG,
> `cxd4115-wdt` vencido a los 102 s) y **D-43au**: la PA de la ventana `207` cambia de dueño dentro de la corrida (los 0x40 B
> de `0x6922A8` reescritos dos veces), así que ni el cero ni el sí valen. Sigue **NO_VERIFICADO** el pulso real, y la serie de
> 3 sin tocar. Informe [ack-753f-disparador-20261213](../reports/ack-753f-disparador-20261213.md) · PENDIENTES
> `FOCUS-BRACKET-CMP-753F` · DIVERGENCIAS D-43au/av · `scripts/rea_753f/ack_753f.py`.

> **La restauración de snapshot es por condición y el humo de la 4.35 sale 3/3 en verde (13-12-2026, medido).**
> El `clara-off` que el 12-12 quedó «sin medida» por el snapshot no era ruido: **seis** causas medidas. (M1) una base
> guardada con la cámara **dormida** restaura negro para siempre (`listo` se rendía por su tope, `dialogos_incompletos`,
> y `prepara_snap` guardaba igual; 3/3 reproducido, brillo 0,3 con `system_wakeup` y teclas); (M2) el servidor decía
> «escuchando» con la máquina en `paused (inmigrate)` y la DDR a medio cargar — de ahí los 16 B a cero en 0x82EC0000;
> (M3) el `cxd4115-wdt` vence **500,5 ms** después del `load` y reinicia, y el fotograma restaurado se pinta **antes** de
> que el invitado ejecute (brillo bueno con el invitado parado: 3 capturas idénticas, `ulog` sin avanzar); (M4) la espera
> de «una QEMU a la vez» miraba `qemu-a6000-audi`, que en `maq-ae` **no existe** (el binario es `qemu-system-arm`) y no
> esperaba a nadie; (M5) `guardar` decía «completado» **sin fichero** (`info migrate` conserva el `Status: completed`
> anterior) y `_base_valida` ignoraba el resultado de `_arranca`, se caía con `ConnectionRefusedError` y dejaba su QEMU
> viva; (M6) un QEMU `<defunct>` contaba como máquina viva y `_sin_qemu` no daba el sí nunca. Arreglo por condición en
> `scripts/emu_pruebas/restaura.py` (migración terminada + `BK4` en RAM + pantalla + **`running`** + **el invitado escribe
> en su log**, sostenido 1,5 s, con latido de `system_wakeup`), usado por `srv.py` antes de anunciar «escuchando» y por
> cada punto; `guardar` exige `running` y un `.mig` > 1 MB; los zombis no cuentan y el servidor colgado se mata por PID.
> `humo.py` en un comando: **Min.SS 6/6** (5601/5879/6647 y 4260/5879/6647, `tandas 1`, `disparo 1`, 0 reinicios),
> **modo A→P** sin ninguna `P` (343 capturas, 2 estados), **Focus Bracket** un pulso = una toma (2/2/2) con la serie de 3
> **NO_VERIFICADA** (D-43ai/D-43ao), **escalera** 3/3 directos a `WBI1` con el interruptor apagando y **Film/PP** con 0
> diferencias y las etiquetas en el `string_english.uxc`. `humo-referencia.json` **no se tocó**. Evidencia:
> `build/emu435/humo436/{r1d,r2d,r3d}/humo.json` (código 0 las tres; 622/834/620 s),
> [informe](reports/humo-436-20261213.md) · PENDIENTES `EMU-436-HUMO`.

> **El humo de la 4.35, cerrado sobre la NAND sellada que ya existía (12-12-2026, medido).** Seis puntos sobre
> `build/emu435/usb2/escalera.nand` (sha256 `ae9e8bb9…`), **sin reinstalar** (una instalación son ~23 min y ya estaba):
> Min.SS **6/6** con el `pl_74` de la referencia (clara `0x15E1`→`0x16F7`→`0x19F7`; tenue `0x10A4`→`0x16F7`→`0x19F7`) y la
> tenue explicada como el **suelo `max(L, Tv)`** que es —1/125 pide +6,32 EV de ISO (cabe en 25 600), 1/1000 +9,32 EV
> (topa y subexpone ≈1,3 EV)—, con el brazo «ISO fijo 25 600» **NO_VERIFICADO** porque no hay id de Backup del ISO
> (`AE-EMU-ISO`); el icono de modo en A **343 capturas, 11 estados y ningún `P`**; Focus Bracket **un pulso = una toma**
> (2 pulsos = 2 `S2REQ`/2 JPEG, 0 tramas `0x1D`) y la serie de 3 **NO_VERIFICADA** por D-43ao; Film por bytes **0
> diferencias** (`i16[41][9]` de `viewUnified2.so+0x7D7FA0` frente a `receta_gui(orden())`, y los 738 B están una vez en el
> `nflasha15` del paquete ya descomprimido) con las etiquetas de las filas del CFW en su `string_english.uxc`; menú y filas
> del CFW **en pantalla** salvo la etiqueta de `Focus Bracket` y sus opciones (el arnés se desfasa una fila con el repintado
> de ~1 s); y **tres fríos sobre la NAND final directos a `WBI1` con el interruptor apagando** en los tres. `humo.py`: 5/6
> exactos y `clara-off` **sin medida** por una restauración de snapshot que no llegó al userland (repetido en frío da 5601 =
> referencia; la referencia no se toca). Informe [humo-435-final-20261212](../reports/humo-435-final-20261212.md).

> **Focus Bracket: el pulso emite el pedido y nadie contesta (12-12-2026, medido).** Con la palanca `207` y **sin**
> `-accel tcg,thread=multi,tb-size=64` (D-43ak, hoy cerrada: era la opción, no el invitado), un pulso de 1500 ms ejecuta
> el portón `libObj` `0x67DBF0` (48 búsquedas de instrucción = 2 vueltas con 2 pulsos), el sitio inmediato `0x67DD58`
> (10) y **el emisor `0x67B4B0` (38)**; 2 pulsos = 2 `S2REQ`, 2 `EXP_READY` y 2 JPEG (`build/emu435/diag750b`). El
> consumidor del mensaje **no está en los bytes**: el despacho de `libScalarDaemon` (`createProcessor(SDComMsg&)`
> `0xF9E44` → `createProcessor(id)` `0xF9AE4`, id por `SDComMsgUtil::getMessageId` de `libsdcom.so`) usa la tabla de
> rangos `0x163F04`, donde `0x750a` y el id de cabecera `0x424` no están y `0x3100` lleva a
> `CommandProcessorFactoryAudio` → `CommandProcessorAudioSetParameters`; la rama de Audio (`0x13A498`) hace **0**
> búsquedas y la página del despacho no llega a residente ni con 8 reintentos tras el pulso (`build/emu435/diag750c`).
> Sin respuesta no corre el CMP `0x66DE44` (`0x9502 == 0xF000`) ni el tick: **una toma por pulso**. La `0x109` sigue sin
> productor de 1 (5 publicadores con `PrmNumber(0)`; la puerta está parcheada `0x67DC7E`) y su valor en la cámara sigue
> `NO_VERIFICADO`. Divergencia nueva **D-43ao** (dato de cámara: quién contesta). Informe
> [focus-bracket-consumidor-750a-20261212](../reports/focus-bracket-consumidor-750a-20261212.md).

> **Focus Bracket: el eslabón que falta no es la `0x109` sino el CMP que rearma el tick (09-12-2026, sesión Q).** El
> invitado **sí** ejecuta la captura del objeto con un pulso (con la palanca 208 armada y sin ella: `S2REQ` 1 y
> `EXP_READY` 1, `build/emu435/serie435{v,y}`) y entra **una vez** en el emisor `libObj` `0x67B4B0`; la **segunda**
> entrada la produce el CMP (`0x66DE44`: campo `0x9502` = `0xF000` → `0x131F28` en `0x66DF4E`), que en el modelo no manda
> nadie porque la capa que consume `0x3100:0x750a` no está modelada (D-43aj). La palanca 209 hace que la 208 solo
> encadene **después** de una toma terminada y la deja apagada por omisión. Las tramas `0x1D` siguen en 0 y el motivo
> está medido: la página de `Stage_EncodeJpeg_MainYC` (gancho `av-cam` `0x438C6F68`) **no está en la DDR** (D-43ae).
> Nuevas: D-43am (palanca) y D-43an (handshake completo sin JPEG, con y sin palanca). Informe
> [cfw-432-emulador-20261208](../reports/cfw-432-emulador-20261208.md) § sesión Q.

## Probar el CFW con sus Film: 27 s por paquete y la foto del look, auditada contra la cámara (11-12-2026, medido)

> **El camino caro ya no hace falta.** De un `.dat` a la cámara emulada con ese CFW: **26,7 s**
> (26,76/26,81/26,72 en tres corridas) inyectando los miembros del paquete en una copia de la **imagen
> lógica** de una NAND sellada —la extrae el invitado una vez, 13,3 s, cacheada—, `provision.sh` 15,1 s y
> QEMU esperando por condición (BK4 1,1 s, blob `FILM` 9,7 s); con la pantalla de disparo, 167,9 s. Antes:
> >30 min de USB más escalera. Herramienta `scripts/emu_pruebas/arranca_paquete.py`; informe
> [arranque-paquete-20261211](../reports/arranque-paquete-20261211.md).
> **La base tiene que estar en `invl`.** El paquete con OpenFilm6K se construía con `sin_wbi=True`, que
> quitaba `nflasha5`: sobre una NAND con la WBI viva, Loader3 reanuda la instantánea vieja contra el `/usr`
> nuevo y el invitado muere (`LD3: Load Image WBI1 … 1006 sections` + `watchdog expired`, 3 corridas, sin
> blob en 240 s). Con la cabecera `invl` de 0x40000 B arranca en frío (blob a 9,1-11,0 s), y una base ya en
> `invl` arranca incluso con el paquete sin `nflasha5` ⇒ manda el estado de la WBI de la NAND
> (`CFW-PKG-WBI-INVL`). Que la escalera de la cámara no arrancase el 10-12 es coherente pero es
> **INFERENCIA**, no medida.
> **Lo que el firmware programa se puede leer.** Con el parche 213, la LUT 3D 5×9×9 aparece en 8 bancos del
> ISP `0xF3017000…0xF3017800` (0x654 B = 405 palabras, partición por paridad) y la curva T en `c68[8]`
> (`0x440013EC`): **byte a byte igual a `cube_a6000.empaqueta_hw`** en un look propio y en uno OF
> (`lee_isp_film.py`, evidencia `reports/evidence/isp-film-20261211/`). D-44.
> **Y la foto se calcula en el anfitrión** (`foto_film.aplica_isp`: gamma → T → LUT; Off = identidad). Pero
> **no reproduce la cámara en 31 de 41 looks**: ruido de la serie 8,72 de ΔE2000, 10/41 iguales (todos sin
> curva T) y los 31 con T entre 22,7 y 47,4 (cámara 29,3 L\* más oscura). No es la tabla, ni el dominio de
> T (7 variantes, mejor 19,61), ni el orden de las etapas, ni la gamma del firmware (empeora): la cámara
> aplica una curva **más contrastada que T** y el índice implícito no es constante (0,31 → 1,03). Cierre:
> rampas en cámara. D-45, `FILM-AUDIT-CAMARA`.
> **Regresión**: `film_rapido` 135,75 s y humo **6/6 en 839 s**; `tests/emu` 448 pasan. Informe
> [emulador-film-cadena-20261211](../reports/emulador-film-cadena-20261211.md).

## El S2 no pasa por el sub-micro, y la acción de captura sigue sin medir (09-12-2026, sesión L)

> **La premisa «al modelo le falta el evento S2 hacia `libObj`» es falsa.** En la cámara el disparador no es una tecla
> del sub-micro: `input.ko` no tiene filas de S1/S2 y **`av-cam` lee los pins** (`p0.1`/`p1.5` + `p0.11`/`p0.13`), rebota
> y publica `0x1F1`/`0xA7` en la cola OSAL **`0x7A0020`**, que es la que recibe `libObj` `InfraInput` (`0x806B24`) y de
> donde la vista saca `0x15010030` (`ISV_KEY_S2`). El modelo ya mueve esos cuatro pins (`a6k_shutter`) y sus IRQ
> (122/132/134/142) con los niveles de reposo correctos, así que no hay que modelar ningún evento del sub-micro para
> el S2. `0x109`: los dos únicos publicadores de `libScalarDaemon.so` (`captureStart` `0xE36DE`, `captureStop` `0xE3656`)
> escriben **0** y solo condicionan `0x265`; no hay `bl` a `captureStart` (es virtual, ruta de la API), así que `0x109`
> no es divergencia. Lo que **no** está medido es si con un pulso se ejecuta `pvt_ActionExeCaptureStart`: el watchpoint
> físico `A6K_WATCH_CALIDA` (sin el `gdbstub`, D-43u) funciona, pero **la PA de las páginas de `libObj` cambia en cada
> arranque** (`0x8AC26BF0` → `0x8A345BF0`) y la palanca solo se arma al inicializar; hace falta armarla en caliente. Un
> pulso en la 4.35 = 1 JPEG, 1 `S2REQ`, 0 tramas `0x1D`. Divergencias D-43aa (premisa corregida), D-43ab (nueva, OOM),
> D-43v (corregida). Informe [focus-bracket-s2-puente-20261209](../reports/focus-bracket-s2-puente-20261209.md).

## 4.35 en QEMU: la pantalla de disparo y la ruta real del disparo (12-12-2026, medido)

> **El bloqueo de la 4.35 no era PlayMemories ni `/setting`.** La pantalla que `completa.negra()` llamaba negra es la
> pantalla de disparo (media 7,4, max 221, 4 % de píxeles >40); con `serie_435.viva()` la cámara dispara. La 4.35 se
> instala por USB **sobre la NAND de la 4.34** (`scripts/g57/instala_435_sobre_434.py`) y sella. El `--reconstruye` del
> verificador daba 29/33 por estado global de `build_files`; en un proceso aparte da `todo_ok: true`, 0 distintos. La
> captura del modelo sale por **sub-micro → CAIF → `av-cam`** y el S2 físico no llega a `libObj`, así que
> `pvt_ActionExeCaptureStart` (`0x67DD50/58`) no se ejecuta: la serie de Focus Bracket no encadena. Falta la traza en la
> cámara (¿el S2 físico llama a esa función?) o mover la serie a la tarea de captura de `av-cam`. Divergencias D-43x
> (cerrada), D-43y (no reproducida), D-43aa (nueva); informe
> [cfw-432-emulador-20261208](../reports/cfw-432-emulador-20261208.md) § 4.35 en QEMU.

# Estado vigente — Sony A6000 reverse engineering

## E1 reproducido en QEMU: la escalera se repite porque `nflasha5` se queda en `prof` (09-12-2026, medido)

> La cámara de la 4.34 no encendió tras el `Done` y desde entonces repite la escalera en cada arranque. **La
> condición es una sola y está en bytes**: `chk_ssboot` de Loader3 (`0xc01f281e`) devuelve 1 —y el selector
> `FUN_c01f1de6` pasa a **modo 12 (BIS)**— si y solo si `Backup[0x510027] != 0` **y** `nflasha5[0:4]` es `invl`
> o `prof`; se evalúa **en cada encendido** y no queda nada latcheado. Como la cabecera solo avanza al final de
> cada peldaño (`prof` en el 0 y el 1, `WBI0` en el 2, `WBI1` en el 3) y el siguiente peldaño necesita la RAM
> retenida, un corte con `prof` en la NAND deja un bucle: `prof` + `RMEM#0` no pasa de los drivers.
> **Medido en QEMU**: corte de batería a 45 s del `Done` → `nflasha5` = `prof` + `0x800523a4` y **3 de 3**
> fríos vuelven a entrar (`LD3: Load Image prof MODE#12 (RMEM lost)`, CPUs aparcadas, `sellada: false`,
> el interruptor **no** apaga). A 20 s el corte cae antes de la escalera y sella. **`/setting` lleno no es la
> causa** (relleno de 5,3 MB y sella en 95,3 s) y **im.elf no la causa** (con factor `0x27` escribe `warm`
> siempre: `0xa266` `cmp r3,#0x27` → modo 2, sin contador). **Receta validada en el emulador**:
> `invl` por el invitado sobre esa misma NAND → sella en 110,4 s. Condición para la cámara: batería llena y
> **no tocarla ≥ 5 min** desde el encendido. Informe:
> [emu434-e1-escalera-repite-20261208](../reports/emu434-e1-escalera-repite-20261208.md); fila
> `EMU-434-E1-ESCALERA` en [PENDIENTES](PENDIENTES.md); divergencias D-40…D-42.

## E3 (salto A→P): la medida anterior estaba en P y el CFW no toca la cadena del icono (09-12-2026, medido)

> En A la pantalla muestra P un segundo y vuelve a A. **La corrida del 08-12 estaba en P**, no en A
> (`build/emu434/p2/vm/qemu.log:3` → `mode dial P (position 3)`; el modelo arranca en P por omisión), así que
> su «no aparece en 90 s» no probaba nada. **Barrido nuevo con dial A** (`mode-dial=5`, 386 capturas en 135 s a
> 2,9 Hz + 212 en 74 s): Fn, MENU, rueda, DISP, medio disparo de 3 s, disparo, cambio de ajuste por Fn y Min.SS
> (`0x1070205` `03`/`00`, releído) **no** llevan el icono a P; el control (mover el dial a 3 con `qom-set`)
> pinta P en ≤0,4 s y vuelve a A en ≤0,4 s, así que el camino dial→glifo está vivo en el emulador.
> **Con `SENSOR=` la pantalla no se repinta** (329 capturas, 1 estado: D-43h) y esa comparación no vale.
> **Por bytes el CFW no puede ser la causa**: 0 bytes cambiados en los 10 tramos medidos del icono y del dial
> (`viewUnified2` `0x18e454` modo→icono, `0x19f004` posición del dial, `0x13889a`/`0x13dc56` `[vista+0x230]`,
> `0x14068c` `setInitForRec`; `libObj` `0x805804`, `0x112040`, `0x113280`, `0x1133e0`, `0x114180`), y todos los
> ganchos de `av-cam` sólo llaman a `Backup_read` (`0x435613b0`). Los niveles del dial son del modelo (A=356,
> P=520, frontera 439/440; D-43i): **A y P son bandas contiguas de la misma escalera**, así que la hipótesis
> viva —dial marginal leído en la banda de P— no se puede probar dentro del emulador. Falta una lectura de la
> cámara: el ADC de los canales del dial con la P en pantalla, o la tabla de bandas de `input.ko` del
> `Backup.bin`. Informe: [emu434-e3-salto-a-p-20261209](../reports/emu434-e3-salto-a-p-20261209.md); fila
> `EMU-434-E3-MODO` en [PENDIENTES](PENDIENTES.md); divergencias D-43h…D-43j.
## Emulador: la pantalla negra de después de la foto es el autoapagado de la cámara (08-12-2026, medido)

> `D-29` **cerrada** y `EMU-FID-SEGUNDO-DISPARO` **cerrado**: lo que se leía como «cuelgue de ~2 min después de
> cada foto» es el **autoapagado de la cámara** por inactividad. Con la pila actual, sobre una copia de
> `runs/esc184/perfil-camara` y la SD de la cámara (`runs/d29-tras-foto-20261208`, capturas cada 5 s): la foto
> llega a la tarjeta en **3,6 s** y la pantalla de disparo (45 colores, brillo 10,0) sigue intacta de **+5 a
> +56 s**; a **+61 s** el panel pasa a **1 color** (973 B, brillo 0) y el `qemu.log` trae
> `sub-micro off data: factor 8, next 0x21 (off), warm` → `sub-micro power off (factor 8, warm)` → `warm off,
> sus_error 0: DDR kept (self-refresh)`, con el `klog` cerrando en `PM: Syncing filesystems ... done` /
> `Freezing user space processes` / `Suspending console(s)`: **lo pide el invitado** con el factor 8 de su
> temporizador de inactividad (`OFF_BY_APO1`, `k_upm_mss_apo_cb` de `upm.ko`).  **No hay espera de dispositivo ni
> de registro MMIO**: la pila por el gdbstub da las cuatro CPU `halted` en el reposo del núcleo (`0x40049e9c`) y,
> ya en el apagado, CPU0 en `0xc00200dc` (la ruta del sub-micro) y CPU1-3 en `0x40283cf8`
> (`runs/d29-apagado-20261208/pila-t061.0.txt` y `pila-t066.2.txt`).  El valor **es el de la cámara**: su APO1
> llega a **59,7 s** en una 3.21 sana (`knowledge/PROGRESS.md:1515`) y el ajuste de 1 minuto existe en el
> firmware (`cmnViewSettingNodeSetupStartPowerSaveOne_Minutes`, `reports/elf-atlas.json:34584`), así que **no hay
> parche** que poner en `scripts/emu/maquina/` — inventar otra latencia sería la divergencia.  `system_wakeup`
> (lo que ya hace `aceptar.py:despierta()`) la reenciende por la vía cálida en **~5 s** (`power-on, HOT resume
> (DDR kept) -> 0x800523cc` + `LD3: Kernel Jump MODE#2`, +66,2 → +71,4 s).  **Cierre:** segundo disparo 5 s
> después de la primera foto, **2,0 s** y `DSC03047.JPG` con sha distinto de `DSC03046.JPG`, **cero** muestras
> negras y un solo `power-on` (`runs/d29-cierre-20261208`, `runs/d29-segundo-disparo-20261208`); la cámara hace
> **2 s** de revisión (`reports/elf-atlas.json:32411`), admite dos tomas en el mismo segundo de EXIF
> (`analysis/camera-dumps/20261206-sd-usb/DCIM/DSC04305.JPG` y `DSC04306.JPG`) y su ciclo es de **1,4-3,4 s**
> (`docs/capture/e25-22-protocolo-transporte-fisico.md:35-38`).  Instrumento:
> `scripts/emu/mide_segundo_disparo.py`; guardia: `tests/emu/test_segundo_disparo.py` (`A6K_SEGUNDO_DISPARO=1`).
> Informe: [emu-fidelidad](reports/emu-fidelidad.md) §17.30 · [divergencias](emu/DIVERGENCIAS.md) (D-29).


## Emulador: el cero del oops de LIRO es de la cámara; el oops es una carrera del invitado (08-12-2026, medido)

> `EMU-FID-LIRO-WBI` **cerrada** y `EMU-FID-LIRO-OOPS` **abierta con la causa en bytes**. El oops de
> `liro-kliro_99` (trampa `0x43a3aa5a`, `strb r3,[r3]`) es la ruta de **divisor cero** de `__aeabi_idiv` con
> dividendo 0 (`r0=0 r1=0 r2=0xb0 r4=43f7f5ee`): el bloque de parámetros (`X = 0x43f7f5ee`) está a cero porque
> el `memcpy` del `cp_backup` de `liro resume` (PA `0x82FFF000`, `+0x3c515`) copia ceros de la copia cálida, y
> la tarea del imager de av-cam lo rellena **~430 ms después** (cada 66 ms).  Si la conversión
> (`FUN_43b28d88`, en `liro-kliro_99` dentro de un `osal_snd_sync_msg`) lee antes del primer relleno → `0/0` →
> oops → el vigilante reinicia (D-37).  **El cero no es nuestro**: el `nflasha5` de la cámara
> (`analysis/camera-dumps/nand-20261020/dev_nflasha5.bin`, repo principal, `sha256 fe080cda…`) es byte a byte
> el del actualizador 3.21 (`WBI1`+1 164 secciones) y, decodificado con `fwtool`, tiene el bloque y la página
> entera **a cero** (`runs/liro-wbi-wbi-camara-20261208/`).  El volcado del emulador coincide en el bloque y
> difiere en 51 508 B (punteros y los `log` del invitado; 82 páginas de 4 KiB no cero contra 80).  Medido y
> **descartado** el modelo: ningún dispositivo escribe ese bloque (watchpoint físico, palanca `199`), la carga
> es determinista (20 B de sellos de tiempo del `log`, fuera del bloque) y el orden de las dos tareas lo decide
> el planificador del invitado.  `completa.arranques_perfil(16, …, hilos=2)` sin palancas:
> **`{"total": 16, "vigilante": 7, "oops": 8, "oops_trampa": 7}`** — no se llega a 0 sin inventar conducta.
> Queda abierto comparar sección por sección el `nflasha5` que **sella el invitado** en la escalera
> (`WBI1`+999, `SSBI Create Completed!`) con el de la cámara, y **C-30** pasa a petición firme: oops de la
> cámara con su `Code:` y tiempos del imager.  **Y el disparador no es el reparto de hilos de TCG (08-12,
> noche):** con `-accel tcg,thread=single` (los cuatro vCPU de uno en uno) salen **las mismas 7 trampas de 16**
> que con `thread=multi`, y el orden de las dos tareas se invierte igual sin paralelismo (con la palanca `199`:
> la conversión primero en 5 de 16 y 6 de 16, y **5 de 5** y **6 de 6** de esos arranques toman la trampa).  El
> paralelismo no decide nada; `single` solo cuesta (foto 6,8-10,1 s contra 3,2-4,4 s, 5 de 16 sin pantalla en
> 60 s), así que `multi` sigue siendo el defecto y `single` es palanca (`completa.accel_tcg`).  Informe:
> [emu-fidelidad](reports/emu-fidelidad.md) §17.28 y §17.29 · [divergencias](emu/DIVERGENCIAS.md) (D-37).

## Emulador: el vigilante es fiel y la sección del invitado no tiene final (08-12-2026, medido)

> D-37 queda cerrada sin tocar el modelo del vigilante. Sin `-icount` el reloj virtual de QEMU **es** el del
> anfitrión, así que la duración de la sección de error no distingue «el invitado trabajó» de «el anfitrión no
> lo ejecutó»: el parche **`198`** (en la pila, apagado por omisión) cuenta las **instrucciones del invitado** y
> las deja en el `qemu.log` junto a los ms virtuales, los ms de anfitrión y las lecturas del reloj del SoC. Con
> `A6K_SIN_CADENA=1` (cada bloque vuelve al bucle de TCG) el conteo es exacto y da **21,7-28,7 M de
> instrucciones** en los **500,5-500,6 ms** que el vigilante espera, a **43-52 MIPS**: el mismo ritmo que el
> resto del arranque (50,6-52,6 MIPS), o sea que **el anfitrión no se para**. Y con `A6K_WDT_SIN_RESET=1` el
> invitado **no sale de la sección**: no vuelve a alimentar el vigilante ni escribe una línea más en el anillo
> (parado en el oops, `[3.60 s]`), porque la CPU0 lleva CPSR.I=1. La cámara hace lo mismo con sus propios oops
> (`WDT:RSTREQ_STAT=0x0` → `kernel BUG at …wdt.c:182` → `WARMBOOT`, y volcados cortados a mitad), así que **el
> vigilante del modelo es fiel y no se toca**. Consecuencia para el criterio de cierre: la hipótesis «lo alarga
> TCG» se rechaza en su premisa —el factor 8-12× de TCG frente al Cortex-A5 de la cámara solo cambia cuánto
> trabajo cabe en los 500 ms— y los reinicios (8 de 16) siguen a los oops (6 de 16 con la trampa `0x43a3aa5a`):
> para llegar a 0 hace falta quitar el oops (**EMU-FID-LIRO-WBI**, dato de cámara en **C-30**), no ajustar el
> vigilante. `-icount` no sirve en esta máquina (el monitor deja de responder). Informe:
> [emu-fidelidad](reports/emu-fidelidad.md) §17.27 · [divergencias](emu/DIVERGENCIAS.md) (D-37).

## Emulador: sirve el chip de la cámara y sella con su devinfo (07-12-2026, medido)

> El modelo NAND **es** el chip de la cámara (parche `184`, última de `orden.txt` y defecto): 2048 B de
> página, 4096 bloques, dos planos, `init_param` medido. La parada del frío era el reparto de una tirada
> que **arranca en el plano 1** (`page·planos + plano + i`; con `page + i/planos` el bloque de 64 KiB de
> `dnflasha3` descomprimía 1 251 B y la etapa 1 moría con `FAILED: image stage`). Con el arreglo el frío
> llega al userland (`runs/arr184`), la escalera por USB **sella con el devinfo de la cámara** hasta
> `SSBI Create Completed!` (`runs/esc184`) y la aceptación da 12 pasos en verde y 0 rojos
> (`build-acept184c`): ya no hace falta `A6K_DEVINFO=antiguo`. Las NAND de antes (4096 B de página) hay
> que reprovisionarlas. El aviso de fecha queda cerrado en frío y en caliente: lo que parecía «pide
> apagarse» es el autoapagado de la cámara por inactividad (`OFF_BY_APO1`, ~90 s sin teclas). Informe:
> [emu-fidelidad](reports/emu-fidelidad.md) §17.10 · [divergencias](emu/DIVERGENCIAS.md) (D-30, D-32 y D-33
> cerradas).

## Emulador: sella, dispara, menú y Fn (06-12-2026, medido)

> La escalera BIS sella por USB (`runs/esc-usb`, `[ 3.805851] SSBI Create Completed!`) y sobre esa NAND la
> aceptación de una orden da todo en verde salvo `arranque_frio` (opt-in) y `verifica` (falta la base 4.25):
> `runs/acept-menu`, con el menú abierto y navegado y un JPEG de 6 000×4 000. Fn se mide desde la vista en
> vivo (`runs/fn-vivo`). El `devinfo` está bisecado: la palabra 4 y la 5 son las que rompen el paso a modo
> actualización (`runs/sonda-devinfo/biseccion.json`); con `antiguo` sella, con el de la cámara no, y es
> lo que apunta a la geometría del chip (C-17) y no a la cadena de suspensión. Los snapshots por migración
> vuelven en **0,92 s** y la cámara restaurada dispara (D-23 cerrada el 08-12: faltaba el `DACR` del mundo
> seguro y el `vmstate` de los 20 dispositivos del modelo, parche `194`). Informe:
> [emu-fidelidad](reports/emu-fidelidad.md) §16 y §17.20.

**08-12-2026: el paso `verifica` vuelve a medir.** Ni el código ni la base 4.25 eran el problema: faltaba
`analysis/gui/g22/base-380.tar`, que no está en ningún disco (los dos worktrees tenían un symlink roto) ni se
versiona. Se rehace **byte a byte en 9 s** desde los artefactos del 3.38
(`sony-a6000-electronic-shutter/analysis/e25-27/artifacts-338`) con `scripts/gui/base_380.py --rehace`:
212 011 520 B, 105 miembros, sha256 `ac842a74…`. Medido sobre el 4.28 entregado: `verifica` **PASS**,
`todo_ok: true` **sin banderas**: el juego de funciones (el paquete lleva `minss`; sin él el `av-cam` sale
distinto por 149 B) lo saca del `container.json` de la build —que ahora lo escribe— o, si no lo trae, de la
tabla del 4.28 entregado, y lo deja escrito en el JSON del paso. Los artefactos del 3.38 siguen en otro clon:
sin ellos el paso vuelve a `BLOQUEADO` con las rutas exactas. Informe: [emu-fidelidad](reports/emu-fidelidad.md) §17.15 · ficha `EMU-FID-BASE-380`.

## El grano, sin PC: el arranque lanza el vigilante de las fotos (04-12-2026, medido)

> `s_start_android.sh` del paquete lleva **dos** ganchos (de-squeeze y grano), cada uno una línea
> `( trap '' HUP; exec /bin/sh …/LUT/*_watch.sh ) &`; el del grano espera a que la foto más reciente de
> `DCIM/*/*.JPG` lleve ≥10 s quieta y llama a `lutdcim.sh LUT/LUT1.cube 98 ultima` una vez por foto (estado en
> `/tmp`, sin `/tmp/film_grano` no hace nada). Probado en un `chroot` con el busybox real de la cámara y el
> `lutjpg` ARM: la copia `LUT_OUT/LUT1/g7/…` sale sola y es **byte a byte** la del mismo binario con
> `-t 7,0,0,0`. Paquete `7a63f697…b6118` (`nflasha15` + `part_image.sum`).
> **Medido y corregido de paso:** la cámara **no tiene `head` ni `tr`** (busybox de 91 applets; `/usr/bin` del
> paquete tampoco) — `lutdcim.sh` los usaba y se quedaba sin grano (`tr`) y sin `ultima` (`head`); ahora usa
> `sed`. Informe: [grano-auto-20261204](../reports/grano-auto-20261204.md).

## El gancho del de-squeeze, probado con el busybox real de la cámara (04-12-2026, medido)

> `scripts/video/prueba_gancho_arranque.py` ejecuta el `/usr/bin/s_start_android.sh` **sacado del `.dat`**
> (nflasha15 → TPZL → `debugfs`) con el `/bin/busybox` real (nflasha7, 91 applets) bajo `qemu-arm` dentro de un
> `chroot` sin root (`unshare -r -m` + `binfmt_misc` privado): el vigilante arranca solo, sobrevive a que el
> padre salga y a un `SIGHUP`, deja el clip del arranque y otro copiado después en **27:32 / 3:2** con los
> fotogramas idénticos, no toca el recién escrito y no repite. Evidencia:
> [gancho-chroot.txt](../reports/evidence/desqueeze-auto-20261204/gancho-chroot.txt).
> **Bug real que encontró:** el `grep` del busybox 1.13.4 no tiene `-x` (`Usage: grep [-HhrilLnqvsoeFEABC]`);
> con `grep -qxF` el vigilante reprocesaba todos los clips en cada vuelta. Ahora el estado se consulta con
> `read` (builtin). Es un arreglo de la **SD**: el `.dat` no cambia (`7730fc23…97735`).

## Arranque en frío de la cámara emulada: llega a `init` y muere en el `ldec` (04-12-2026, medido)

> El HOT resume **no** se evita con `-M warm-resume=off`: esa propiedad solo se usa al apagar
> (`sony_a6000.c:2320`) y al despertar (`:2836`). Se evita con **bytes**: `nflasha5[0:4] = "invl"` y la
> propiedad `0x510027` del `/setting/Backup.bin` a 0 → Loader3 elige MODE#01
> (`provision/loader.sh:56-68`). Con eso la NAND `build/emu/frio/frio.nand` arranca en frío de verdad
> (`power-on (DDR and IRAM cleared)`, `stage 2 — kernel 3478912 B, initrd 4079616 B from NAND`, sin
> `LD3: Load Image WBI1` ni `HOT resume`) y el klog llega a 355 líneas, la última de `init (1)`.
> **Límite del modelo:** a partir de ahí el invitado repite la misma lectura LZPT (`ldec` de 64 KiB:
> 259 veces en 100 s, `-trace enable=cxd_nand_op`), así que `/usr` no se monta y no hay
> `/usr/bin/s_start_android.sh`, Android, shell, `ps` ni clip. El cargador sí monta `dnflasha3`
> comprimido con `nand.ko boot_mode=1`; el invitado usa `boot_mode=0` y no inicializa el ARM7
> (`docs/reference/NAND_PROTOCOL.md` §1). Pantalla negra 240 s y QEMU al ~15 %: ni avanza ni se cuelga.
> Informe: [desqueeze-camara-auto-20261204](../reports/desqueeze-camara-auto-20261204.md) §4.

## CFW 4.28 integrado: solo cambia `/usr` (04-12-2026, estático + emulador)

> **El 4.28 va sobre `build/cfw425/firmware.tar` (el 4.27 instalado) y, en bytes, es el 4.27 con seis
> ficheros de `/usr` cambiados.** Las funciones de la base (`--funciones film,pp,exfine,nr,fb`) no tocan el
> núcleo: el `av-cam` del paquete es byte a byte el del 4.27 (`f30036544aa132f9…`), así que `nflasha3` no
> cambia y los cuatro arreglos del equipo viajan todos en `nflasha15` — F1 (pids de PP como lista), F2
> (serie de N tomas con un pulso, cueva `0x264ED8…0x2650D8` de `libObj`), F3 (tabla de grano 0/20/50/100) y
> F4 (iconos en `image_cmn_169.uxc` por sustitución en su sitio, SHA `169cafaa…bcc1`, el aprobado por el
> emulador). Cambian 6 de 685 ficheros: `lib/libObj.so`, `lib/viewUnified2.so`, `lib/CautionConfig.so`,
> `lib/viewUnified4.so`, `lib/viewUnified7.so` y `share/app/image_cmn_169.uxc`; `lib/libmprctrl.so` y los 25
> `string_*.uxc` salen idénticos al 4.27 (sus parches son idempotentes sobre la base). `.dat`
> `aa29f7e9…df3fe` con `fdat` `dbbeca57…ec3e`; verificador nuevo `scripts/gui/verifica_cfw428.py`
> (`todo_ok` con `--reconstruye`: cada parche byte a byte, cero solapes entre PP/Film/NR/fb y entre las
> cuevas de `libObj`, sin núcleo ISO ni opengate, `.uxc` con el SHA aprobado y en `/usr` solo los ficheros
> previstos). **F5 queda descartado**: el límite de velocidad en modo A no se puede hacer en el emisor de
> `libObj` porque el espejo de la AE de `av-cam` (`0x43edf684`) no tiene ningún lector.
> **Límite hoy:** la escalera BIS **no sella** con este paquete en el emulador (dos intentos propios y dos
> de SA-1 dan `"sellada": false`; el huésped se queda tras `init (1)` con el anillo klog parado en 1,7 s y
> QEMU al 10 %), aunque selló con el paquete de SA-3 a las 22:19 con la misma receta. **Causa medida:** `provision.sh` del emulador es de un solo inquilino (todas las provisiones escriben y truncan `$E/state/provision.log` y el bucle acepta el `OK` de otra sesión), así que con dos plazas del arnés la NAND sale a medias y el huésped se cuelga en `init`; el arreglo es de SA-0 (log/estado por sesión o cerrojo propio). Sin NAND sellada no
> hay aceptación, así que el 4.28 **no está probado** ni en emulador ni en cámara. Informe y comandos
> exactos: [cfw-428-integracion-20261203](../reports/cfw-428-integracion-20261203.md).
>
> **Segunda causa, medida el 05-12 (D-17, EMU-FID-D17):** aunque la NAND salga entera, cada paso de la
> escalera acaba en **apagado en frío** en vez de en el reinicio que encadena el siguiente: el núcleo
> suspende, el invitado deja `sus_error 1` y el sub-micro decide `stay off … (factor 29, cold)` →
> `pmic: supply lost` (`runs/esc3/vm/qemu.log`), así que `escalera.json` sale `{"sellada": false,
> "pasos": []}`. El núcleo del actualizador (`--updater`, D-16) sí arranca entero pero se para **antes**
> de escribir el reinicio del SoC (`0x11` en `0xF2915044`, que el modelo ya implementa): con
> `-d exec -dfilter 0x4004de00..0x4004df50` el invitado no llega a ese hook. Detalle y lista de lo que
> falta de la cámara: [`docs/emu/DIVERGENCIAS.md`](emu/DIVERGENCIAS.md) (D-16, D-17) y
> [`docs/emu/PENDIENTES-CAMARA.md`](emu/PENDIENTES-CAMARA.md) (C-15, C-16).
>
> **Y la foto, también:** la aceptación sobre la NAND **sellada** y con SD da `arranque`, `ui`,
> `estado`, `foto` y `apagado` en verde (`runs/acept-sellada`): el CFW escribe
> `DCIM/10040101/DSC03046.JPG`, un JPEG de 6 000×4 000 (708 710 B hasta el EOI, golden en
> `tests/emu/data/foto-cfw-428.jpg`). D-20 queda cerrada: la tarjeta solo estorbaba con la NAND sin sellar.
>
> **06-12, cierre de Fase 1:** con el termistor arreglado, `escalera <…>.dat --usb` instala el 4.28
> por el cable virtual (5 %→100 % «Done»), el *loader* encadena cinco pasos y el invitado deja
> `[ 3.805851] SSBI Create Completed!` → `{"sellada": true}` y `nflasha5.bin` volcado (`runs/esc-usb`).
> La aceptación del CFW corre entera sobre un maestro limpio sin un solo fallo (`runs/acept-cfw4`).
>
> **El 06-12 se cerró la causa de todo lo anterior: era térmica.** La trama del sub-micro llevaba
> `+0x3A = 0` («sin medida»), upm la lee como la única entrada que sube a nivel 5 y el invitado escribe
> `OFF_BY_BOX_THERMAL` → suspensión → `stay off, next 0x21` → apagado en frío. Con
> `170-termistor-caja-medido.patch` (`+0x3A = 0x027D`, el código medido que nunca produce `0x13`) la
> **NAND de fábrica y la del CFW dejan de apagarse y las dos pintan el diálogo «Ajustar área/fecha/hora.»**
> (640×480, 134 colores; `runs/box-{fabrica,cfw}`, golden en `tests/emu/test_ui_pinta.py`). Queda vivo
> solo el error del imager (`GetImagerTemperature`), que no impide pintar.
>
> **Control del 05-12 por la noche: el síndrome `sus_error 1` ya no sale y el bloqueo es otro.** Con
> `escalera` sin `--updater`, palabras viejas: ni suspensión ni apagado, `init` a 16 s y userland vivo
> (`klog` 403, `ulog` 331, `runs/dev2-viejo`); con las palabras de la cámara sobre la misma imagen: lee
> otro bloque físico (`0x5a0` en vez de `0x50a`), `error unknown partition table` y el userland no
> arranca (`runs/dev2-cam`, 358 líneas, `ulog` 0). Provisionar con esas mismas palabras **no cambia
> nada** (`runs/dev3-cam`, `diff` vacío): la imagen no se reparte con el `devinfo`, solo se lee con él
> → D-19, y el arreglo es la ficha del chip en el modelo. `--updater` no llega a la escalera: Darwin
> se queda en `state 4` esperando el PC (D-18; el camino es `escalera <…>.dat --usb`).

## Descenso de versión al instalar un CFW: no directo; `--reflash`, `dat4` o VERSKIP (29-11-2026, estático)

> **Un paquete USER con versión menor se rechaza antes de escribir** (guardas de `libupdaterufp` y `sauu`;
> medido 3.20/3.21 rechazadas con 3.21 y emulado 4.12→3.21 con el `sauu` real). **La vía directa ya existe:**
> `pmca-console firmware --reflash` (1.12.0) sube la versión declarada para pasar la guarda y restaura la
> genuina de la imagen en `dat4` por modo servicio; medido 3.93↔3.94 y con las claves FDAT/servicio presentes.
> **También `dat4`** (`/setting/updater/dat4`, 2 B, `nflasha2` montado rw) es escribible desde el sistema
> normal con root, y Sony trae `up.sh modver 0320` (`ud_datcnv.elf`: `0320`↔`20 03`). Bajando `dat4` por
> debajo del paquete, el USER normal lo acepta y `CompleteUpdate` deja la versión menor: es un descenso real,
> sin tocar la tabla de particiones. Alternativa sin root ni claves: FDAT con `modeType='O'` (VERSKIP) → la
> guarda no compara versión y `sauu -s` acepta cualquiera; pero reescribe la tabla (`edisx`), formatea
> completo (`uc_mkfs -m full`) y `nflasha24`, y no está probado. Techo BCD 9.99.
> [Informe](capture/e26-r92-bajar-version-cfw.md) · [evidencia](../analysis/e26-r92/) ·
> `tests/test_e26_r92_bajar_version.py` (11).

## CFW con la WBI lista en una pasada: `--lista` (28-11-2026, noche, estático)

La WBI1 que selló la cámara con el 4.11 es la **base de los CFW**: auditar y modificar parten de ella. El modo
`build_package_wbi_propio.py --lista TAR|- SALIDA VERSION` (`scripts/wbi/wbi_parche.py`) la adapta al tar derivado y empaqueta.
Sustituye por contenido las páginas que cambian en la RAM de la foto y aplica el delta por palabra en las páginas mapeadas
(incluido el texto reubicado). Sustituye también el TOC TPZL y recomprime solo las secciones tocadas. Después audita contra la
base. No hace falta volcar `nflasha5` ni recorrer otra escalera. Se niega con kernel, módulos o ficheros que cambian de tamaño.
4.12 = 4.11 + WBI: 0 fallos y sin diferencias con la base. Con un cambio real en `/usr`, el control negativo falla y `--lista`
da 0 fallos. **Probado en cámara:** el 4.12, instalado por USB, arranca directo en `MODE#11` desde la WBI distribuida, sin escalera, con imagen, menú y Silent, y se apaga bien. El `nflasha5` volcado después es byte a byte la del paquete. [Informe](../reports/film-pb-1-wbi-lista-20261128.md).

## CFW 4.11 en la cámara: WBI sana con imagen, menú y Silent (28-11-2026, noche)

> El 4.11 (cabecera `invl` + `im.elf` de Sony) hace sola la escalera BIS de fábrica y sella su `WBI1`; tras sacar la batería
> reanuda la WBI (`MODE#11`, `WARMBOOT`) con imagen en vivo, menú y Silent; el apagado no se cuelga. Queda el vídeo:
> `DMM Memory shortage` → `PB_DATA_ERROR` (`FILM-PB-1-VIDEO-DMM`). [Informe](../reports/film-pb-1-cfw411-camara-20261128.md).

## Reproducción de vídeo + Silent: por qué el WBI no convive con Silent y cómo se arregla (28-11-2026)

> **Silent son dos capas y solo una choca con el WBI.** El **comportamiento** (ShutMode 0, `r5`, tristate a
> Darwin) vive en `av-cam.bin` → `nflasha3` (`/system`) y **sí** convive: **0 de 24 432** páginas no nulas del
> WBI son suyas y Loader3 la recarga en los dos modos de RAMCFG. La **bandera** (`[0x43EDF684+0x238]`) está
> también en `av-cam.bin` (constructor `0x43804610`, base `0x43541000`) y su memoria no entra en la imagen ⇒
> vuelve a 0 en cada encendido. La **entrada de menú** y el emisor del comando `0x40e3` viven en `/usr`
> (`libObj.so` 998 de 4 254 páginas restauradas, `viewUnified2.so` 50, `CautionConfig.so` 8, `.uxc`), y el WBI
> devuelve el `/usr` de Sony congelado (TOC en `0x8D3B8000`): sin menú no hay quien encienda Silent. Con
> `/usr` recompuesto la instantánea queda incoherente: **0/6** arranques (G11 §11).
> **El eslabón que faltaba:** la cámara **ya no fabrica su WBI**. `im.elf` escribe `"warm"` en
> `/sys/power/state` solo si la compuerta `0x9F44` deja, y esa compuerta compara un **contador persistente**
> (Backup `0x940004`) con un límite; pasado el límite escribe `"mem"` (`0x9FB4`) y no hay instantánea nueva.
> Por eso todo CFW instalado en frío se queda en frío para siempre.
> **Solución construida (S1):** paquete 4.05 con el `/usr` del CFW Silent + `/usr/bin/im.elf` parcheado en
> 4 B (`0x9F44`: `06 4B 80 B5` → `01 20 70 47`) y `--sin-wbi`. Secuencia: instalar → primer arranque **frío**
> (menú Silent sí, vídeo no) → apagar con el interruptor (la cámara crea un WBI con el `/usr` del CFW) →
> arranques siguientes **calientes** con reproducción **y** Silent. **La regeneración la hace la cámara
> sola, sin tocar ningún ajuste de fábrica** (§8 del informe, seis eslabones VERIFICADOS): el actualizador
> invalida la cabecera de `nflasha5` en toda instalación (`config/config.xml:25` → `us_mkfs.sh:106` →
> `ud_wbi_drop.elf`, 512 B a cero en el sector 0), el kernel registra el dispositivo en cada arranque
> (`/log`: `WBI partition[5]: id=2, num_sectors=121344` = 62 MB > 42 MB), `warm` es `PM_SUSPEND_DISK` con
> `warm.mode=2`, la cmdline no trae `chk_opened=` ni `warm.errmode` (nada aborta) y la compuerta `0x9F44` es
> una función **pura** con una sola llamada (`0x9FF2`), así que los 4 B no pierden efectos laterales.
> **[CORREGIDO 26-11-2026] «Ninguna inferencia abierta» era falso:** `warm.errmode=0` hace que
> `do_make_image` **devuelva 0 aunque falle** (`warm.c:1195-1202`), así que «no hay mensaje de error» no
> significa «no hay fallo». La fabricación corre en `sleep.S:99`, **después** de `suspend_console()` y de
> `dpm_suspend*`, y su log no llega a la zona persistente (`klog` es una consola). Además el interruptor
> entra con **modo 0** (`im.elf` `0xA262-0xA280`) y escribe `"mem"` **sin** consultar la compuerta `0x9F44`
> ⇒ el parche de 4 B es inerte para el interruptor; y un arranque frío escribe **`prof`**, no `WBI1`
> (`ssboot_stat=0` ⇒ `warm.c:1154`). Informe:
> [warm abortado](../reports/film-pb-1-warm-abort-20261126.md).
> **[CORREGIDO 26-11-2026, ruta manual]** `echo warm > /sys/power/state` **no llega a `sleep.S`**: muere en `suspend_ops->prepare` (`cxd90014_pm_prepare` → `udif_driver_suspend` → `liro_suspend`), justo tras imprimir `[LIRO]: entry_suspend:43541068(1)` y antes del `blx` al callback `0x435608C0` de `av-cam.bin`. No hay `PM: suspend enter`, ni `008E E liro`, ni imagen escrita; el siguiente contenido es `L: BOOT (VER 01.90)` con `R_REQ#1` (los apagados por interruptor dan `R_REQ#0`). Vivas: cuelgue + `wdt.timeout=500` (500 ms) o excepción + `exception.reboot=1`; ambas acaban en `MISC_RSTREQ_SET`. Además el apagado normal **nunca** ejecuta ese callback (liro sale por `+0x364`), así que la ruta manual invoca código que el producto no usa. Informe: [warm-liro](../reports/film-pb-1-warm-liro-20261126.md).
> **Sin inferencias abiertas (28-11-2026, sólo sobre la bandera):** la bandera `+0x238` **no** viaja en la instantánea —
> `0x43EDF684`/`0x43804610` son de `av-cam.bin` (base `0x43541000`), su memoria queda fuera de la imagen
> (0 de 2 200 páginas, en `memrsv=0x13B1000@0x82D90000`, sin `wbimem=` que la cubra) y el RAMCFG `0x4000000`
> recarga `av-cam.bin` en caliente ⇒ el constructor corre en cada encendido y **Silent se reactiva en cada
> sesión**. Corregido también el sitio del literal `"mem"` (`0xA034`, no `0x9FB4`) y confirmado que
> `warm.mem_dst/mem_work`/`wbi_cmpr.*` son `module_param` del kernel, no de Loader3.
> **Plan B (S2)** si no se crea el WBI: llevar el disparo de Silent al
> ajuste de fábrica EFCS (`+0x210` en vez de `+0x238`, dos lecturas ya localizadas) para no tocar `/usr`.
> Verificado offline: 4 B en `im.elf`, `nflasha15` 84 615 168 B con `fsck` limpio y bloque TPZL 0 = Sony,
> `.dat` sha256 `584d2aac…`; **prueba física pendiente**.
> [Informe](../reports/film-pb-1-wbi-silent-20261128.md) ·
> [evidencia](../reports/evidence/film-pb-1-wbi-silent-20261128/)

## Reproducción de vídeo — la rotura es del arranque EN FRÍO del propio 3.21 (28-11-2026)

> **Cambio de conclusión, medido.** El par A/B de la bisecta no aísla un parche: A es el tar de fábrica
> 3.21 con **un solo miembro menos** (`0700_part_image/dev/nflasha5`) y los otros 71 son idénticos byte a
> byte; B es ese mismo tar íntegro. A no reproduce y B sí ⇒ **la causa no es ningún cambio del CFW, sino
> el camino de arranque en frío (Loader3 `BootMode 1`) del 3.21 de Sony**. En el campo ese camino casi no
> se recorre: `ud_wbi_drop.elf` invalida el WBI y el propio paquete oficial lo reescribe acto seguido.
> **Dónde falla (VERIFICADO contra bytes):** el core AV contesta al mensaje `0x2003` («movie decoder
> start») con estado ≠ 0; `libmpr` lo traduce en `0x2C0E88` a `0x1600F101` (`E_AVCON_MOVIE_CODEC_STOP`,
> nombre de la tabla `0x2D0B44`) y `MDecI/F` (`0x462E2C`) lo convierte en `0x16001001`
> = `ER_MOVIE_DECODE_FAILED` → `libObj` `ER_FAILED`. **Corrección:** el `00002003h` del anillo es el **id
> del mensaje**, no un código de error. **Qué cambia en frío:** Loader3 carga 6 ficheros RAMCFG en vez de
> 2 (`sa_dfdet.bin`, `kemco.txt`, `initrd.img`, `vmlinux.bin` de más) y **no se restaura la instantánea**
> (estado de MPR/`libmpr`/`libObj` + 12 regiones `wbimem=`); `im.elf` vuelve a pedir la carga de
> `av-cam.bin`. **Qué no cambia:** `av-cam.bin` tiene **0 de 2 200 páginas** dentro del WBI ⇒ la imagen
> del core AV es la misma en ambos modos; cmdline, módulos, montajes y `DmmConfig.bin`, iguales.
> **Causa última: NO DEMOSTRADA** (tres mecanismos vivos y un experimento de 4 bytes que los separa).
> [Informe](../reports/film-pb-1-busqueda-decodificador-frio-20261128.md) ·
> [evidencia](../reports/evidence/film-pb-1-busqueda-decodificador-frio-20261128/)

## Reproducción de vídeo — FILM-PB-1, estado de FBM (26-11-2026)

> **Arreglo identificado y verificado en el arnés (26-11-2026).** El sector que falta es **uno solo**:
> `0x31`, idx **10** de `0xA3699C`, compartido por `userID 0x04` y `0x21` (**OM 6 = M2PS**) con
> **mediaID 3 (MS1, la tarjeta)**. Tabla de pares `0x9D23FC` volcada del propio ELF
> (`reports/evidence/film-pb-1-causa-fbm-20261126/tabla_pares_om.txt`): los otros tres pares del media 3
> ya tienen handle (`0x10` OM 4 → `0x30`, `0x20` OM 7 → `0x62`, `0x23` OM 10 → `0xB2`), y `0x90/0x91/0x92`
> son de **media 7 (USB)**, no de la tarjeta. El cerrojo es `0x2B3000` (`0x2B301A cbz r2`): salta las 37
> filas de `0x9D23FC` con `fn == 0`, y las 37 lo están; el único escritor de `fn` es
> `BackupMgr::EntryWriteBaseDataFunction` (`0x2B1DEC`), expuesto en consola como `EWBDFD` y como test de
> fábrica **`LTC`**.
> **Vía de consola, sin flashear y persistente (1 300 B en `nflasha4`):** `FBM LTC 1` (o `FBM EWBDFD 4 3 0`)
> y después **`FBM InitB 6 3`** → idx 10 = `0x31 / h3 / +8=1 / om6` y `BkRead(0x04,3)` pasa de
> `0x10100001` a `0`; persiste tras reiniciar porque `FBM::Init` la reabre. El monitor se alimenta por un
> anillo en memoria (`X = u32 en libmpr+0xA4FD88`, cabecera `[X]`=lectura `[X+4]`=escritura, datos en
> `X+0x10`, 0x400 B, terminador CR), y desde la cámara se deposita con `tools/camera-ptrace/ptcall`
> (`sh tools/camera-ptrace/fbm_ring.sh "FBM InitB 6 3"`). La vía `EWBDFD`/`ChgSec`/`CRFB`/`WBI` por sí
> solas no crean nada. [Informe](film-pb-1-sub-consola-sector31-20261126.md) · [anillo](film-pb-1-sub-consola-fbm-anillo-20261127.md).
> **Vía CFW (alternativa, sin depender del telnet):** parche de 68 B en `libmpr.so` (gancho en `0x7126E6`
> → cueva en `0x93B000`: `FBM::Init` + `CreateSector32(0x31)` + alta manual de la entrada) medido en el
> arnés (`idx10 h2 válido1`, `BkRead` `0x10100003`, que el llamante tolera). Paquete **3.95**
> `build/cfw_fbm31_pkg395/pkg-3.95/package-3.95/firmware_packed.dat`
> (sha256 `61bfcb79…b442a`, auditoría `todo_ok` 22/22, solo cambia `/lib/libmpr.so` de 715 ficheros) y
> vuelta atrás **3.96** (`f5283bf9…6c47`). No persiste entre arranques con `libmpr` de fábrica y rota una
> página de control de 1 KiB por arranque. [Informe](film-pb-1-sub-fbm-sector31-20261126.md) ·
> [paquete](film-pb-1-sub-paquete-cfw395-fbm31-20261126.md).
> **Aviso:** crear el sector **no rellena** la base de datos; después hay que dejar que la cámara la
> reconstruya (grabar un clip nuevo o el menú de recuperación) y solo entonces probar la reproducción.
> **¿Basta el sector? Sí, con matiz (medido):** con idx 10 registrado, `BkRead(0x04,3)` = `0x10100003`
> (tolerado) → `RcsBackupTblData` = `0x00500003` → `0x3AFA94` lo toma como *Need Salvage*, deja
> `[msv+0x44]=1` y **devuelve 0** → `FlashLoadForMsv` (`0x698EC8`) devuelve **0**, sin el 1749. Antes daba
> `0x00100001` / `0xB0800001`. Queda una tabla **vacía marcada para salvage**: el firmware la reconstruye y
> un clip nuevo sí se registra; los viejos no.
> **Matiz medido el 26-11 sobre la ESCRITURA del clip (26-11):** el camino `m2psIfo_Backup` →
> `ChangeSector(4,3)` `0x2B41B4` / `WritePackBegin` `0x2B3D24` / `WritePackAdd` `0x2B3C64` /
> `WritePackEnd` `0x2B3B94` **no** funciona sólo con el sector: sobre la imagen con `0x31` persistido y
> `fn=0`, `ChangeSector` = `0x10800010` (`0x2B4232` ← `0x2B3000`/`0x2B301A`) y `WritePackEnd` =
> `0x10800020` = `FBS_UNCERTAIN_WRITE_POINT` (`0x11`; `GetSectorInfo` da `validDataSize=0xffffffff`) y
> **0 bytes** llegan a `nflasha4`. Con `fn` registrado en `0x9D23FC[13]` en el **mismo arranque**
> (`FBM EWBDFD 4 3 0`) + sector: `ChangeSector=0`, `WritePackBegin/Add/End=0` y **4 770 B** escritos.
> `0x9D23FC` es `.data` de `libmpr`: el `fn` **no persiste**, el sector sí. Por eso `EWBDFD`+`InitB` y la
> prueba de grabación tienen que ir en el **mismo** arranque. [Informe](clip-write-cs-wpb-20261126.md).
> **Auditoría independiente del 3.97:** `.dat` `69447a27…5cd9`, `libmpr` `831142ae…e378e`, relocaciones y
> cabeceras intactas, auditor `todo_ok` 22/22; la cueva está en `.rodata` pero se ejecuta por el primer
> `PT_LOAD` (`R E`) —medido en QEMU— y su alineación de pila no afecta a los tres destinos.
> **Camino de escritura (medido en el invitado):** con el sector `0x31` **y** el `fn` de `0x9D23FC[13]`,
> `ChangeSector(4,3)` = `0`, `WritePackBegin/Add/End` = `0` y un clip nuevo deja **4 770 B** en `nflasha4`;
> sin uno de los dos, `WritePackEnd` = `0x10800020` o `ChangeSector` = `0x10800010`/`0x10100006`. Es decir:
> el arreglo completo son las dos cosas, y eso es justo lo que hacen `EWBDFD 4 3 0` + `InitB 6 3` y el
> parche C.


> **La tabla de sectores del backup FBM está vacía y nada la recrea.** `0xA3699C` (30 entradas × 0x14,
> `+4` = handle de sector de `FlashLib`) solo tiene **4 entradas con handle** en el volcado de RAM del
> 20-10 (`0x30`, `0x62`, `0xA0`, `0xB2`); las de foto (`0x90/0x91/0x92`) y las de vídeo (idx 24…29) están
> a 0. `ReadFirstPackData` (`0x2B3948`) devuelve `0x10100001` en `0x2B3A28` cuando `[entrada+4]==0`; con
> eso `RcsBackupTblData` falla, `mp4Ifo` imprime `0xB0800001` por su fallback (`0x6F0D4C`), el IFO no queda
> cargado. La guarda A puede producir `0x1A` en `0x437C0A`; falta demostrar que produjo el de esa sesión.
> `FBM::Init` (`0x2B4820`) solo registra sectores que **ya existen**
> (`CheckExistSector == 0x45`) y **no crea ninguno**; el anillo de `nflasha4` nunca tuvo más de cinco
> `fileType` en ninguno de los tres volcados. **Correcciones a lo publicado el 26-11:**
> `FlashLib::Init` **sí** tiene llamante (`0x7126E2`, antes de `BackupMgr::Init`) y el log de arranque
> trae `[DFB] partition start sector = 100864`, así que el flash arranca bien; `ExecMprUtility(1)` no es
> la vía de arranque. **Arreglo:** `BackupMgr::InitBackupData(OM, mediaID)` (`0x2B43F0`) o su consola
> `InitB [OM] [MediaID]` (`0x2B5B5A`), y después reiniciar MPR (la tabla es un snapshot de
> `MprIf::Create`). **La consola sola no basta (medido 26-11-2026):** `0x2B3000` salta las filas de
> `0x9D23FC` con `fn==0` (las 37 están a 0) y el único escritor de `fn` es `BackupMgr::EntryWriteBaseDataFunction`
> (`0x2B1DEC`), que la consola expone como `EWBDFD`/`CWBDF` — y como el test de fábrica **`LTC 1`**.
> Secuencia que funciona en el arnés (`NFLASH4=1`): `FBM LTC 1` (o `FBM EWBDFD 4 3 0`) + `FBM InitB 6 3`
> ⇒ idx 10 de `0xA3699C` = `0x31`/handle válido/`+8=1`, `BkRead(0x04,3)` = `0` (`0x10100003` con el dummy)
> y **persiste** al reiniciar (1 300 B en `nflasha4`: páginas `0x9D400`, `0xBD400` y `0x380000`).
> No escribir `nflasha4` a mano sin rollback.
> **Parche C (26-11-2026, medido):** un `libmpr` que en cada arranque hace eso mismo — tras `FBM::Init`,
> si `0xA3699C[10].handle==0` llama a `0x2B1DEC` para `(4,3)` y `(0x21,3)` con un stub propio y a
> `InitBackupData(6,3)` — **crea y persiste**: la imagen que escribe es byte a byte la de la consola
> (`6d2ab43a…`) y un segundo arranque con el `libmpr` de fábrica ya registra idx 10 (`CheckExistSector=0x45`,
> `BkRead(0x04,3)=0x10100003`) **sin escribir un byte**; cuando el sector ya existe el parche tampoco escribe
> (0 B). Dato nuevo de código: `0x2B3F7C` **sí llama** al `fn` registrado (`blx r3`, `r0=arg`) ⇒ el dummy de
> fábrica `0x2B5185` aborta el arranque y hay que registrar un stub inocuo.
> [Informe causa](../reports/film-pb-1-causa-fbm-20261126.md) ·
> [informe consola/0x31](../reports/film-pb-1-sub-consola-sector31-20261126.md) ·
> [informe parche C](../reports/fbm-sector31-c-persistente-20261126.md).


## Reproducción de vídeo — revisión de la traza física (26-11-2026)

> La pasada con 6 puntos armados y 161 hilos observó la entrada al manejador `0x437BC0` y una
> traducción con `r0=0`, 124 ms antes y desde otro llamador. La captura carece de cierre y las
> seis relecturas devolvieron 0 B. Dos pasadas adicionales quedaron con cero puntos armados.
> El origen del `0x1A` de esa sesión sigue abierto. El error de AVI y el fallo del IFO proceden
> del log histórico del 20-10.
>
> Se obtuvo en RAM `idx 10 = 0x31 handle=6 valido=1 OM=6` (5/30 con handle) y `A=B=31`.
> Falló la reproducción de un clip nuevo y de uno antiguo. Falta comprobar el `fn` reubicado,
> el registro del clip nuevo y su persistencia. El paquete 3.97 conserva la guarda que omite
> el alta de `fn` si el sector ya existe.
> [Resultado auditado](../reports/film-pb-1-sector31-resultado-20261126.md).

> **Prueba física con clip nuevo (26-11-2026, 16:33–16:39 CLST).** El PID 144 conservó
> el mismo tiempo de inicio. El sector `0x31` tuvo `handle=0` y `fn=0` antes y después
> de REC y PLAY. `MAH04204.MP4` se grabó, tiene miniatura y decodifica íntegro en FFmpeg.
> En la cámara muestra «No se puede visualizar». El anillo añade `EnterMoviePb`,
> `ff4PlayIf.cpp → 0xB051000B`, `ER_MOVIE_DECODE_FAILED (1600F101h)`, `PauseRelease
> NG: ER_OUTSIDE_RANGE` y `PlayMovie err = MPR::ER_FAILED`. El primer código es el retorno
> interno `0x200` de una consulta usada por audio, vídeo y metadatos. Puede venir del límite
> de tiempo o de una entrada de tiempos ausente. El error posterior de vídeo se localizó en
> `ChgPBAttribute` → `SetPlayStart` → `GetSyncSampleNoByTime`. La captura carece de `startOffsetVT` y del límite
> cargado. [Contraste con el MP4](../reports/film-pb-1-sector31-resultado-20261126.md#9-contraste-del-tiempo-solicitado-y-los-límites-del-mp4).
> [Resultado y evidencia](../reports/film-pb-1-sector31-resultado-20261126.md#8-relectura-física-del-arranque-posterior-26-11-2026-1633-clst).

> **Mismo arranque, contraste del entorno.** DMM activo, con unidades publicadas, y
> microcódigo H.264 de disco igual al de fábrica. El núcleo AV medido tiene 233
> bytes de cambios de captura de fotos. El 3.94 limpio lleva otro `libObj.so`, así que
> cambiaría también el código Linux del reproductor. `0x1600F101` traduce al menos dos
> estados originales del fin de arranque: `0xF1000001` y `0xFB050001`.
> [Huellas y condición de control](../reports/film-pb-1-sector31-resultado-20261126.md#10-respuesta-de-inicio-del-decodificador-y-estado-del-bloque-av).

> **Base verificada para el control AV.** La huella de `nflasha15` medida en la A6000
> coincide con 4.02 sin ISO. El `/system` lógico coincide con la variante de captura
> compartida con 3.93 base. En memoria se comprobó que el control con AV de fábrica
> conserva `/usr` y el resto del contenido, con 233 bytes distintos dentro de
> `AV-CAM.BIN`. Queda pendiente la comparación física.
> [Control aislado](../reports/film-pb-1-sector31-resultado-20261126.md#11-base-de-la-cámara-y-control-que-conserva-usr).

## Reproducción de vídeo — FILM-PB-1 (26-11-2026)

> **Descartado el 26-11-2026: el «modo con movie = 0».** `Type2Mode` (`0x5F699C`) decide solo con
> `(type, subType)` y `m_systemType` (constante 1, escrita solo en `0x5F755C`); no intervienen HDMI, tarjeta,
> batería ni ajustes. Los cinco modos con movie = 0 son trabajos de foto (`Still Rec`→0x03, `Still Pb`→0x06,
> `Still Dubbing`→0x12, `Still Pb RAW`→0x20; 0x13 no se alcanza) y la entrada en reproducción de vídeo
> (`0x437A40`–`0x437AC4`) pide `Movie Pb` y cambia a **0x0E con 20 MiB**. Medida en cámara pendiente: leer
> `0x9DECAC`, `0xA4F478` y `0xA4F4A8` al pulsar play. [Informe](../reports/film-pb-1-sub-modo-camara-20261126.md).

> **Reencuadre del 26-11-2026: la cadencia NO es la causa.** Dos pruebas del usuario con la cámara en mano lo
> cierran: un clip convertido a 25p (`scripts/filmpb1_convertir_clips.py`) da «No se puede visualizar.», y **un clip
> grabado por la propia cámara también**. Un clip propio cumple por construcción todo lo que exige la guarda de
> sistema de TV. Además «Recuperar BD imág.» no cambia el síntoma, la miniatura no aparece y el vídeo sí se lista.
> [Informe de reencuadre](../reports/film-pb-1-fallo-global-pb-20261126.md).
>
> **Árbol de salidas del manejador, verificado instrucción a instrucción** (`FUN_00437BC0`): `[core+0x1F0]!=5`
> → `0x0A`; `[core+0x1F0]==5` y `arg5==0` → `5`; **guarda A** `0x447A1E`=0 → `0x1A` («Pb Disable!! ref) dsm get»);
> **guarda B** `0x447F26`=0 → `0x1A` («Detect UnSupported Content»); `0x447DA8`≠0 y `PbStart`≠0 → código de
> `0x7111B0`. Solo las filas A y B producen el mensaje de la cámara.
>
> **Guarda A descartada con clip propio.** `0x447A1E` es una comprobación de *capacidades por bits* sobre la máscara
> `[core+0xDB8]`; con máscara 0 devuelve 1 (`0x447AC8`→`0x447AE0`). `GetInhInfo` (`0x67B6E0`) rellena 15 palabras y el
> único bit de desacuerdo `TvSystem` cae en `info[0]`, que la guarda de vídeo no lee (lee `info[1]`, máscara 6 ⇒ dos
> `AviMMgr::GetPlayMovieStatus`). No hay ruta que deje basura: `memset` + `0x018000FF`/`0x80000000` en los fallos, y
> `0x80000000` no activa ningún bit consultado. [Guarda A por bits](../reports/film-pb-1-sub-guardaa-bits-20261126.md).
>
> **Guarda B: el fallo está en el lector de metadatos del MP4, no en el contenido.** `isSupportContent` (`0x61A8F0`)
> llama **primero** a `Mp4IfoIf::GetPlayThumbnailInfo` (`0x6E8430`, `0x61A9E4`) y solo después compara `TvSystem`
> (`0x61A9EE`). Y `0x6E8430` **no decodifica ni abre el fichero**: en `0x6E845A` toma el mutex del `mp4Ifo_If`
> (`0x5BAD00`, `ifoFramework_Semaphore.cpp`); si falla, `0x6E846C` devuelve el literal **`0xB0100002`** sin tocar el
> MP4. Ese mutex es un **try-lock no recursivo** cuyo byte `[obj+4]` solo escriben 3 sitios (ctor/release/acquire);
> solo puede estar a 0 si **otro hilo lo retiene** o si el handle quedó **colgante** (el destructor `0x6E81BC`
> libera el semáforo y no limpia el puntero). Un único fallo ahí produce a la vez el `0x1A` de la guarda B, la
> ausencia de miniatura de vídeo y que la duración se tome del índice (`0:02`) en vez del `moov` (9,5095 s).
> [ifoFramework](../reports/film-pb-1-sub-ifoframework-20261126.md).
>
> **Prueba directa del propio firmware (26-11-2026).** El dump `analysis/camera-dumps/ram-servicio-20261020/ram_0x80000000.bin`
> (1 GiB, **anterior al CFW**) conserva el anillo de log del proceso MPR en VA `0x82DF9300`–`0x82DFC400`, 130 líneas.
> Dice tres cosas que zanjan la discusión: (1) `SetLoadInfo : TvSystem is NTSC, frameRate 3` ⇒ **la cámara es NTSC** y
> los clips son 29,97, así que el «diagnóstico cerrado» PAL era falso; (2) **ningún IFO se carga** —
> `MountCmd : Flash Mount Error`, `mp4Ifo faild … 0xB0800001`, `LoadSub : MP4 Load Error`, `CreateAndLoad Error`
> (`0x31000006`) y `LoadExec : Flash Load Error` en los tres formatos (AVCHD, XAVC, MP4); (3) falla también en foto:
> `[CACHE]BUFFER SIZE TOO SMALL : 00000000`, `Failed to dfs::seek offset=0x0049CE00 errcode=0x0E100001` y
> `Failed to read errcd=0xC3000101`. El intento de reproducción deja `[AVI][PLAY] AviSeqPlay.cpp Error=[ER_BADARG]`
> tras `CS_AviAcsr::Unknown Function[0x20]`. Y el `0:02` queda explicado por
> `[MprCnv] Warning ResumeInfo Structure Size is different! 64 vs 60`. **Causa material: el IFO no se carga del
> volumen.** La guarda A no se cae «por bits» sino por el mismo motivo que la B (`GetInhInfo` devuelve error con el
> `mp4Ifo_If` sin *loaded*), y el mutex del `mp4Ifo_If` es el eslabón que lo hace visible, no la causa.
> **Auditoría del mutex (26-11): no se fuga, pero su destructor tiene un bug real.** Censo completo: 106 acquire y 106
> release en la TU `mp4Ifo_If`, un par por método y **todos** los caminos de salida liberan (CFG por descenso recursivo,
> 106/106); reentrada por `bl` directo: 0 casos. En cambio el destructor `0x6E81BC` destruye aunque el acquire haya fallado
> (`0x6E81E0` cae en `0x6E81EC`), **libera un lock que no posee** (`0x6E81F6`), borra el semáforo tomado (`0x6E81FE`) y **no
> limpia `[handle+4]`**, dejando puntero colgante hasta el `_ZdlPv` del handle (`0x67C78A`, `0x6F1B2E`). Llamadores del
> destructor: `0x67C784` (`DestroySub`) y `0x6F1B28`. Parche mínimo si se confirma: `0x6E81E0: 20 B1 → 80 B9`
> (`cbnz r0,#0x6E8204`). Es decir: un fallo de montaje que haga destruir el acsr deja el `mp4Ifo_If` inservible para el
> resto de la sesión, y por eso el fallo se ve también con un clip recién grabado.
> [Auditoría del mutex](../reports/film-pb-1-sub-fuga-mutex-20261126.md).
> Pruebas sin riesgo antes de flashear nada: miniaturas de **foto**, **otra tarjeta formateada en la cámara**, **formatear la
> tarjeta actual** en la cámara (reconstruye `AVF_INFO`, que es lo que «Recuperar BD imág.» no hace) y encender **sin tarjeta**
> para ver si el aviso es correcto. La A6000 no tiene memoria interna: reproducir «sin tarjeta» no aplica.
> [Informe del log](../reports/film-pb-1-log-real-20261126.md).
>
> **Lo que no es la causa, verificado:** la cadencia (clip propio); el `TvSystem` (sin bits con clip propio); la
> BD/catálogo (la guarda es *fail-open* si falta el registro y recuperar la BD no cambia nada); el decodificador
> H.264 (está **fuera de Linux**, en `av-cam` con microcódigo `ZM_AVCD*` de `/usr/sabin`; su fallo sería posterior a
> `PbStart` y las miniaturas JPEG seguirían saliendo); el `av-cam` del paquete (**no es un binario 3.38**: es el de
> 3.21 + **233 B** de parches integrados (tres estados y Silent r5) + **33 780 B** de PP/S-Log3/B&N
> —32 437 B de curvas, 1 164 B de cuevas, 72 B de ganchos y 107 B de tablas—; `vmlinux.bin` e `initrd.img` son byte
> a byte los de 3.21 y ninguno de sus 25 parches de código cae en códec, muxer, decodificador ni IFO
> ([informe](../reports/film-pb-1-sub-avcam-parches-20261126.md)));
> la NVRAM (64 volcados, sistema de TV fijo); y los parches de código en la ruta de reproducción (auditoría del
> paquete 3.93 `pp`).
>
> **Artefactos listos para probar (nada instalado):** (1) `libmpr.so` con las dos guardas anuladas
> (`0x437BFA`/`0x437C2C` → `movs r0,#1 ; nop`), verificado byte a byte y sin relocaciones en los parches, en
> `build/cfw_bypass_guardas/libmpr.so` — [informe](../reports/film-pb-1-sub-bypass-guardas-20261126.md);
> (2) paquete **con WBI** (arranque caliente, un flag: `build_package_nflasha15.py` sin `--sin-wbi`) — comando y
> dry-run 20/20 en [arranque/WBI](../reports/film-pb-1-sub-arranque-wbi-20261128.md); (3) restauración del 3.21
> oficial verificado (`scripts/camera_reflash_fw321.sh`, SHA-256
> `29aef21ab9b5c2e98388974ac9749c2cbfb1815273b444e62f2e41398aa8892f`); (4) paquete **3.94 con el `av-cam` de
> fábrica 3.21** (núcleo de Sony + el `/usr` del 3.93; `.dat` sha256
> `2a6fd62ff4ed0e63af31a73a2dfb0b261700515147c421f8026b9463dd284c1c`) — [informe](../reports/film-pb-1-sub-paquete-avcam-limpio-20261126.md).
>
> **Prueba de campo decisiva (gratis, 30 s):** encender y pulsar reproducción **lo antes posible**, sin dar tiempo a
> que la galería genere miniaturas. Si así reproduce y luego deja de hacerlo, el mutex se filtra al generar
> miniaturas (dueño vivo); si falla igual, el handle está colgado o el `mp4Ifo_If` no se creó nunca.
> Breakpoint de un solo uso en `0x5BAD24` con `r4`=semáforo: leer `[r4]` (vtable esperada `base+0x8BBCF8`),
> `[r4+4]`, y el dueño `[r4+8]/[r4+0xC]/[r4+0x10]`. Kit: `scripts/camera_filmpb1_trace.py`.

Mecanismo de la finalización fallida **cerrado estáticamente**; causa raíz física, abierta. La traza enlaza
`PlayMovieCmp` (`MPR::ER_FAILED=0x1A`) → `DefObjPlayer::ER_FAILED=7` → bloqueo → caution `0x135` → «No se puede
visualizar». Cadena completa: `MprIf::PlayMovie` (`0x7229E0`, solo log) → `FeaIf::PlayMovie` (`0x44EE9C`, encola la
orden `0x4000001D` con 0x8C bytes) → despachador FeaCore `FUN_00429C38` (`0x429C38`) → manejador **`FUN_00437BC0`**
(`0x437BC0`) → `MoviePlayerIf::PbStart` (`0x307F54`) o finalización `vtable+0x1C(0x4000001D, status)`.
El 0x1A tiene **tres productores** en ese manejador: guarda de capacidades («Pb Disable!! ref) dsm get», `0x437C0A`),
guarda de contenido no soportado («Detect UnSupported Content », `0x437C3C`) y fallo del motor traducido por
`FUN_007211B0` (seis sitios devuelven 0x1A; p. ej. `0x1C00001A`). **No es timeout, RAM ni demux**: si falla una guarda
no se llama al motor. Estado del core obligado: `[core+0x1F0]==5` (si no, el código habría sido `0x0A`).
Falta discriminar el camino (log de MPR o breakpoints de un solo uso en `0x437C0A`/`0x437C3C`/`0x437CFC`).
`0:02` (**corregido el 27-11**): el bloque `PbTimeInfo` está en modelo+**0x534**; `m_durationOfContent` en
modelo+0x5AC/0x5B0/0x5B4, `m_pbTimeInContent` en modelo+0x594/0x598/0x59C y `m_framesOfContent` en 0x5CC (lo de
0x90…0x108 era `PbStatus`, estado y no tiempos). El catálogo queda **descartado** como fuente
(`GetMovieContentProperty` solo lo usa el volcado `0x7258F8` y `libObj` no importa `GetContentDuration`); la
hipótesis viva es que el `0:02` sea el **punto de reanudación** (`Get/SetContentResumePoint` `0x8CAE60`/`0x8CB4B2`).
El MP4 no contiene ningún campo de ~2 s (ffprobe y parser propio). No hay prueba de causa DMM; los mapas externos
históricos contienen los cinco tipos AVC (conservar [G111 §14.5](gui/g111-film-receta-gui-iconos.md#145-mapa-externo-recuperado-y-selector-de-tipo-avc)).
[Informe de cierre estático](../reports/film-pb-1-productor-mpr-20261126.md) · [traspaso físico](../reports/film-pb-1-traspaso-20261125.md).

**Auditoría del CFW instalado (27-11-2026): la causa no es un parche de código.** El paquete 3.93 `pp` no incluye
`libmpr.so` (el productor del `0x1A` es de fábrica) y sus 32 ficheros distintos de Sony 3.21 son 5 bibliotecas con
parches de Picture Profile/Silent y 22 tablas de textos. En `libObj` cambian 506 B en 41 rangos: 26 en `.text` en los
puntos de `patch_libobj_pp*.py`/`patch_libobj_eco.py`, y fuera de `.text` solo la cabecera ELF, seis entradas de la
tabla de descriptores PP en `.data.rel.ro` y `DT_REL`. **Ninguna** de las doce direcciones conocidas de la ruta de
reproducción cae en un rango modificado y el mapa de errores `0xFD9248` (97 × 16 B, con `0x1A → 7`) es idéntico.
Quedan dos hipótesis: estado de arranque (el paquete quita `nflasha5`/WBI ⇒ arranque en frío) y contenido/catálogo
(el firmware documenta que la base de datos de imágenes gobierna la reproducción de películas). Discriminación:
breakpoints en `0x437C0A`/`0x437C3C`/`0x437CFC`, «Recuperar BD imág.» y, si no, restaurar el 3.21 oficial.
[Informe de auditoría](../reports/film-pb-1-auditoria-cfw-20261127.md).

**Nueve investigaciones en paralelo (27-11-2026): el diagnóstico queda en tres hipótesis medidas.** Quedan dos
guardas reales (A: `GetPlayMovieStatus` `0x60945C`/`dsm`; B: `isSupportContent` `0x61A8F0` → `vtable+0x58` sobre el
objeto de medios) y el motor (`AviMMgr::MovieReadStart` `0x608698`); el traductor es ELF `0x7111B0`, no `0x7211B0`,
y solo 6 de 65 536 entradas dan `0x1A`. `PbStart` (`0x307F54`) devuelve 0 siempre según el análisis del motor, así
que la rama `0x437CFC` sería muerta y el `bl` vivo es `0x437C7E`. El índice de películas está en la **raíz del
volumen**: `AVF_INFO\AVIN0001.INP` (+ `.BNP`, `.INT`), con `nDuration` en ms y `Duration90kHz`; `M4ROOT\MEDIAPRO.XML`
es la BD XAVC. El MP4 es **conforme** al grabador (MSNV minor `0x015A0070`, uuid PROF/USMT/MTDT, `moov` al final,
1440×1080 anamórfico): reempaquetar no ayuda. El arranque en frío pierde fuerza (el WBI no cubre `av-cam` y el
manejador no consulta el modo). Los logs son 4 líneas incondicionales a stdout de `im.elf` (búfer `0x83400000`), con
regla de decisión por línea. Kit de medida listo y probado en seco: `scripts/camera_filmpb1_trace.py`.
[Camino final y plan P0–P3](../reports/film-pb-1-camino-final-20261127.md).

**Montaje y carga del IFO, cerrado estáticamente (26-11-2026).** Los cinco literales del anillo salen de `libmpr.so` y
tienen emisor único: `MountCmd : Flash Mount Error` (`0x8EA305`) lo imprime `AviMMgrCmd::MountCmd` (`0x626DB8`, gemela
con *driveLetter* en `0x627020`) en `0x626F18`, solo desde el bloque de error común `0x626F08`, al que se llega por
`FlashMount()`≠0 (y ≠`0x31001001`) o por «media fuera + salvage» con `0x31000002`; `GetDeviceInfo : ER_SEQUENCE  DEVICE
Unmounted` (`0x8E9EAA`) sale de `0x625C7A` cuando `[this+8]->vtbl[0x140]()` devuelve 0 (registra `0x31000007`);
`FlashLoadMp4 : CreateAndLoad Error` (`0x8EA6B8`) sale de `0x627C86` cuando `MMgrMp4IfoAcsr::CreateAndLoad` (`0x67CA6C`)
devuelve ≠0 (línea 13247, `0x31000006`); `Err RcsBackupTblData` (`0x823999`) sale de `0x3AFB2C` cuando
`RcsBackupTblData()` devuelve un código con cabecera `0x10` y **no** marca salvage; `CheckSalvageStatus` (`0x90A075`) es
el nombre que `MMgrAvcHdIfoAcsr::CheckSalvageStatus` (`0x671DAC`) registra en la línea 791 con el código de
`hdAvcIfo_If::CheckSalvageStatus` (`0x5AD53C`). **Los códigos están resueltos por tablas del propio binario:**
`0x31000001 ER_OK`, `0x31000002 ER_INVALID_PARAM`, `0x31000003 ER_FAILED`, `0x31000006` = **`MMgrGlobal::ER_CMD_CONFLICT`**
(rama **por defecto** del traductor `0x64E300` en `0x64ECEC`: «error de subsistema no clasificado»), `0x31000007` =
**`ER_INTERNAL`** (precondición interna), `0x31000008 ER_SEQUENCE`, `0x31001001 ER_DIFFERENT_DEVICE_TYPE`,
`0x3100200C ER_NOT_MOUNTED` (tabla `{nombre,código}` en `0x8F6CA8`); `0x32400001` = `ER_FAILED` de AVI (mapper
`0x1DA818`); `0xB0800001` = fallo **genérico** de `mp4Ifo` (traductor `0x6F0D4C`: `0x6F0E40` para `0xXX100000` y default
`0x6F0EBC`); `0xA0100003` = comando HD-AVC `0x4E` fallido en la capa de comando (`0x520BFC`, fuera de la lista de
códigos «esperados» de `0x5215AC`, de ahí el banner). **Orden obligado:** estado de dispositivo → `FlashMount`/DFS
(`0x3BB220`; éxito ⇒ `[this+0x140]=4` vía `0x64C5DC` en `0x626960`) → `CheckSalvageStatus` (estado AVI ∈ {2,3,4,6}) →
gate `0x64C298` con `state==4` → `CreateAndLoad` → `CreateSub` → `LoadSub` → `Load` → `mp4Ifo_General::Load` (FLASH) →
`FlashLoadForMsv` → `RcsBackupTblData`. **Corrección 26-11-2026 (bytes):** `RcsBackupTblData` (`0x35EA1C` → `0x35E04C`)
**no abre ningún fichero**: hace un `BkRead` de un pack de sectores por `(userId, backupId)` (`0x2B39B8` → `0x2B2F48`
→ `0x2B3948`) y devuelve `0x10xxxxxx` cuando esa entrada no tiene reader (`0x2B39EE` → `0x2B3A28`); **no** prueba
«volumen ilegible» ni ausencia de `AVF_INFO`. **Consecuencia:** `0xB0800001` y `0x31000006` son códigos por defecto y no
identifican causa; el desajuste lógico del journal es `" Need Salvage"` (`0x00500003`), y el `INP` ausente se ve por la
reconstrucción del índice, no por `Err RcsBackupTblData`; un IFO corrupto pero legible daría un código específico
(`0xB0400005`, `0xB0510001`, `0xB0F30001`…). Los ficheros del índice son `AVF_INFO\AVIN0001.INP` (primario), `.BNP`
(respaldo) y `.INT` (tabla interna); `PRV00001.BIN` es propiedades. [sub-rcsbackup](../reports/film-pb-1-sub-rcsbackup-20261126.md). **No verificado:** identidad de las virtuales `vtbl[0x140]`/`[0x60]`/`[0x168]`, cuál de las dos vías de
`MountCmd` disparó la línea del anillo (el anillo no es transcripción completa: falta `MountCmd : `) y semántica nominal
de la cabecera `0x10`. [Informe de montaje/IFO](../reports/film-pb-1-sub-mount-ifo-20261126.md).

## Estado global (actualizado 03-11-2026)

- **Cámara recuperada (03-11-2026):** con autorización física expresa, se accedió por SWD al BIONZ (R46/R47), se confirmó en la propia
  cámara la causa de R36 (P2 `CFG_E:Load file` devuelve −302 al cargar `\sabin\idt_cam.bin` de `nflasha3`, [R47 §15](capture/e26-r47-primer-contacto-swd-lectura-ram.md)),
  y se forzó por SWD (solo un registro de CPU durante el arranque, sin escribir NAND ni memoria) que Loader3 entrara al actualizador
  de fábrica intacto de `nflasha1` ([R48](capture/e26-r48-plan-recuperacion-actualizador-swd.md)). El actualizador oficial de Sony instaló
  el 3.26 (tras un primer intento cortado al 45 % por un NG de Darwin, `0x1063`/LED `0x63`, reintentado con éxito) y restauró `nflasha3`.
  **La cámara arranca en modo normal y reporta firmware 3.26.** Cierre completo en [R49](capture/e26-r49-cierre-recuperacion-326.md).
  Las entradas siguientes describen el estado previo al bloqueo, mantenidas como historial de diagnóstico.
- **Cámara bloqueada tras instalar el 3.25 integrado** (Done en el actualizador; LED 3 lentos + 2 rápidos = −302 de Loader3 por inferencia,
  [R13](capture/e26-r13-led-error-provenance.md)). Testimonio del usuario; sin captura UART ni lectura de NAND. Prioridad: recuperación offline
  ([E26-RECOVERY](capture/e26-recovery.md)); ningún acceso físico autorizado.
- **Objetivo de recuperación:** solo `nflasha3`; con Done su CRC releída coincide con la imagen 3.25 y existe copia válida del 20-10-2026
  ([R30](capture/e26-r30-updater-done-boundary.md)). Falta la vía de escritura.
- **Vía serie del BootROM:** se abre en cada arranque (`MODEREG[15:0]=0x0003`, [R32](capture/e26-r32-moderreg-valor-real.md)), pero exige la
  clave guardada en `nflasha0`, nunca volcada ([R33](capture/e26-r33-veracidad-clave-nflasha0.md)). Protocolo completo y emulado:
  [R9](capture/e26-r9-bootrom-ram-execution.md), [R21](capture/e26-r21-bootrom-rx-serie.md)–[R23](capture/e26-r23-bootrom-flujo-completo.md),
  [R34](capture/e26-r34-serial-entry-flags.md), [R35](capture/e26-r35-serial-receiver-multi-paquete.md).
- **Causa del bloqueo: identificada offline** ([R36](capture/e26-r36-causa-fallo-325.md)). El 3.23 y el 3.25 difieren solo en Darwin y
  en `nflasha3`/`part_image.sum`, y Loader3 solo lee `nflasha3`. El `nflasha3` del 3.25 incumple el formato que exige la ruta
  Loader3 → ARM7 → LDEC: tiene residuo 256 en 359/369 bloques (Loader3 lee sectores desde `off>>9` y el residuo no llega al LDEC) y los
  bloques 0, 48 y 57 son un único registro de 64 KiB, cuando el LDEC se programa con 16 de 4096 B (73 732 B, por encima de la cota de
  Sony de 65 800 B). Las 16 imágenes de Sony del repo (19 489 bloques) siempre tienen residuo 0 y 16 × 4096 B. La primera lectura de
  la partición (bloque 0) y la primera entrada del RAMCFG (bloque 240) caen en bloques defectuosos y dan −302. Corrige la decisión C de
  [R16](capture/e26-r16-ldec-hardware-audit.md)/[R17](capture/e26-r17-arm7-ldec-segment-analysis.md) en cuanto al residuo. La UART no puede confirmarlo
  (consola apagada por `Backup[0x510015]=0`, [R37](capture/e26-r37-cierre-estatico-recuperacion.md)).
- **Recuperación (R37):** solo el modo 3 de Loader3 evita `nflasha3`, y solo lo fija `\updater\mode` en `nflasha2` (corrige R26 §1.2). Con ese
  archivo, Loader3 arranca el actualizador de fábrica de `nflasha1` y acepta firmware por USB; el paquete 3.26 (contenido oficial) está preparado.
  Crear el archivo exige escribir la NAND: sigue siendo físico. **R38:** el guard de `sauu` compara con `\updater\dat4`, que `CompleteUpdate`
  pone a la versión del FDAT → con el 3.25 instalado acepta el 3.26. En el volcado del 20-10 basta recuperar una entrada `MODE` borrada
  (1 byte, sector 132 de `nflasha2`; [R38](capture/e26-r38-guard-y-entrada-updater.md)). **R39:** el fallo se reproduce en emulación
  (código real de Loader3/ARM7, LDEC modelado); `nflasha` es lógico de MuMin, así que ese byte se escribe desde el BIONZ, no con lector externo
  ([R39](capture/e26-r39-estatico-profundo.md)).
- **Hito previo:** con el 3.23 (Darwin tipo 0 + B1a) la cámara disparó en silencio y sin error según el usuario (T040, 27-10-2026).
- Resumen por informe E26 (R1–R35): tabla en [CURRENT § E26](../knowledge/CURRENT.md); versión anterior de este encabezado, con un bloque por
  informe, en [STATE-historial-2026-10-31](history/STATE-historial-2026-10-31.md).

Estado técnico **consolidado**: conclusiones vigentes, rectificaciones y límites. No es historial ni lista de tareas:
cada afirmación enlaza al informe canónico donde está comprobada. Tareas y sus estados: [PENDIENTES](PENDIENTES.md) (única fuente).
Informes por tema: [INDEX](INDEX.md). Cronología: [PROGRESS](../knowledge/PROGRESS.md). Contexto mínimo para agentes:
[CURRENT](../knowledge/CURRENT.md). Rectificaciones completas generadas del grafo: [CORRECTIONS](CORRECTIONS.md); preguntas abiertas: [OPEN-QUESTIONS](OPEN-QUESTIONS.md).
La versión anterior de este archivo (instantáneas S44–S348 y bloques por fecha, íntegra) está en
[history/STATE-historial-2026-10-26.md](history/STATE-historial-2026-10-26.md).

## Estado estático y decisiones (auditoría del 26-10-2026; anotado el 31-10-2026)

Estas decisiones describen la evidencia estática. Después se instalaron el 3.22 (T024), el 3.23 (T040, captura silenciosa confirmada
por el usuario, sin medida física archivada hasta el 31-10) y el 3.25 (bloqueo): «no es instalable» se refiere a la falta de recuperación
demostrada, no a que no se instalara. Sigue sin demostrarse estáticamente la capacidad o la imposibilidad de fotografía totalmente
electrónica a resolución completa.

- **S51: A=NO, B=NO, C=NO** ([decisión](capture/s51-decision.md)): sin ruta demostrada, sin base para un parche, sin prueba de imposibilidad.
- **E25-04: A=NO, B=NO, C=NO, D=NO, E=SÍ, F=NO, G=NO** ([informe](capture/e25-04-recuperabilidad-y-decision.md)): no hay recuperación
  independiente de Darwin demostrada (ni USB, ni bootloader sin la aplicación, ni hardware verificado); B1a **no es instalable**.
  R1 tiene procedimiento y manifiesto (62/62 archivos, `verify` OK contra el origen), pero **la copia externa no está hecha ni verificada**.
  **E25-05**: paquetes 3.23 (tipo 0 + B1a) y 3.24 (recuperación) preparados y verificados offline en directorios separados
  ([informe](capture/e25-05-preparacion-paquetes-323-324.md)); el rollback 3.24 solo sirve con acceso al actualizador.
  **E25-06** ([auditoría independiente](capture/e25-06-auditoria-independiente-paquetes.md)): ambos paquetes binariamente correctos
  (145 comprobaciones, 0 fallos; N=SÍ), pero la instalación no se puede declarar segura (O/P/Q/R=NO). Antes de instalar, comprobar el SHA-256 (E25-07).
- Estáticos cerrados con límite: E2–E5, E7, E8, E10 (a–c), E12, E14–E20, D1, D3, D4 y D6 ([evidencia](capture/s403-cierre-pendientes.md));
  E1 `NO_VERIFICADO` sin vías estáticas. Bloqueados por datos o hardware: E6, E9, E11, E13, D5; físicos F1–F6 (P1–P4, P6, P13–P16, P18–P21 ejecutadas el 26-10-2026 por USB (T001–T021, [registro](capture/registro-pruebas-camara.md)); P5/P11 caen con F4, P7/P17 descartadas; E22 cerrado con límite ([informe](capture/tipo2-analisis-estatico-2026-10-26.md)));
  respaldo R1 parcial (procedimiento y manifiesto; falta copia externa verificada), R2 cerrado, R3 y R6 cerrados (historial reescrito el 31-10-2026); R7 bloqueado (copias antiguas en `refs/pull/*` y en un fork ajeno).
- Datos de auditoría y memoria temporal: [estado.json](../knowledge/audit/estado.json), [memoria.json](../knowledge/audit/memoria.json)
  (`scripts/audit/repo_audit.py`). Viabilidad por escenarios (17-10-2026): [estado-y-viabilidad](estado-y-viabilidad-2026-10-17.md).
- Los 133/372 del censo miden **documentación de etiquetas**, no código recuperado ni funcionamiento ([matriz de cobertura](capture/s51-static-coverage-and-tool-limits.md)).

## Conclusiones técnicas vigentes

Etiquetas: **V** = VERIFICADO (bytes/instrucciones), **I** = INFERENCIA, **N** = NO_VERIFICADO.

**Selector EFCS / Electronic (E25-24):** **implementado offline** ([E25-24b](capture/e25-24b-implementacion-selector.md)).
El ajuste EFCS (`0x2b4`/`0x2b5` → `+0x210` 0/1) selecciona la modalidad; BIONZ copia
`cap+0x41c` a `pkt[0x0e]` y Darwin sustituye B1a/tipo 0 por una compuerta por captura
(`0x20c78`/`0x1fe6c` → cave `0x4318`): con 0 ejecuta `0x1b080` original (segunda cortina),
con ≠0 devuelve 0 (sin P4D/P4E ni motor). Parches con bytes, manifiesto, reversión y emulación
Unicorn. **E25-25** reubicó la cueva BIONZ (`0x43541a80` → `0x43541800`): la zona antigua es
un objeto de 512 B con entrada GOT (`0x44020f00 → 0x43541900`, también en A7S), no relleno.
**E25-26** integra C3-B (enganche `0x438c82fe`, cueva `0x43541840`): en Electronic normaliza
`shd −= VTS`, `svd = 0`, `ShutMode = 0`; EFCS queda idéntico al original en emulación. La
validación física es E25-27. El informe de integración EFCS tenía contradicciones de
`r5`/enganche/mecanismo: resueltas en E25-24b §6bis. **E25-29** construye el firmware
integrado 3.25 sobre los originales 3.21 (selector + C3-B + Darwin) y lo verifica
offline: contenedor FDAT/DAT, extracción inversa y emulación integrada; no se ha
instalado ni ejercitado el guard/arranque ([E25-27](capture/e25-27-construccion-firmware-integrado.md)).

| Tema | Conclusión vigente | Estado | Fuente |
|---|---|---|---|
| RecordStill / RecordImage | A6000 `0x90b248` = RecordImage (sus diagnósticos lo dicen); pareja A7S `0x84a568`. RecordStill A6000 `0x908afc` ↔ A7S `0x847e1c`; RecordImage llama a RecordStill en ambos. Equivalentes salvo líneas de log (199 pares) | V | [contrato](capture/recordstill-contract-audit-2026-10-23.md), [S402](capture/static-closure-2026-10-25.md) |
| Llamadores | BL `0x90de2e` y `0x91634e`; 25 punteros Thumb a `0x90d7e8` son `call_fn` de `StateMgr::_FuncEntry`; `StateMgr::CallFunc` los ejecuta con `blx r3` (`libmprctrl.so:0x1cef2`); `0x91631e` es tabla TBB | V | [S382](capture/s382-recordstill-callers.md) |
| Activación real de la captura | Qué dispara RecordImage en ejecución, equivalencia de todos los callees y ocho parejas locales de RecordStill (43 llamadas mapeadas: 20 importadas, 23 locales) | N | [seguimiento](capture/capture-static-followup-2026-10-25.md) |
| Cola `0x40193` | ID construido desde literales `.text` (LDR); 16 B hasta `osal_snd_msg`; receptor LIRO `0x4381d16c`, tabla `0x44000174` (35×12 B); instalador `0x4379e93c` → descriptor `0x43ea048c` (campo `+0x14` = `0x46`), fila 189 de 372 punteros Thumb, bucle `0x4356082c`; servicio `+0x3c` = `sta_tsk`; recepción bloqueante. Ejecución real de la cabecera LIRO no observada | V / N | [flujo](capture/queue-40193-flow-2026-10-23.md), [S384](capture/s384-queue-id-0x40193-search.md) |
| Mensaje `0x10000005` | Dos constructores (PlayData y secuencia `0x3026`); único `ObjMsg(0x3a49,0x3026)` = `0x659cb0` (acción 13 de `ModelScalarPb`); local `0x109` auto-publicado (`0x65a8a4`); quién publica `4`/`2` a Pb/PbCap: ningún código de `libObj` | V / N (E1) | [S402](capture/static-closure-2026-10-25.md), [E2](capture/s403-e2-productores.md) |
| Estado IMX210 (gates) | Objeto `0x43f72d02` (A7S `0x43f7bce6`): gates `+3/+6` idénticos y sin escritor; Backup `0x3000b` = 256 B, gates a 0; escritor `S[0]` y copia G→S resueltos (`0x44020c9c → 0x43eb35d0`); 7 de 14 lectores cuelgan de la captura | V / N valores | [S300](capture/s300-state-xref-sweep.md), [S301](capture/s301-a7s-state-xref-sweep.md), [S205](capture/s205-imager-s0-writer.md), [S403](capture/s403-cierre-pendientes.md) |
| Mecanismo por modo (carril B) | `modo → matriz 69/59 filas → T1/T2/T3 → pares (flag,bit) → máscara u16 → MMIO DFE/CISIF (0xfc02a00c)`; mismo código en A7S y A6000, la diferencia son datos (34 vs 13 modos; 7 vs 15 vectores de registro). Identidad de `0xf292b000..8` y significado de `w0` | V / N | [S341](capture/s341-synthesis-b2.md), [S332](capture/s332-a6000-tables.md), [S333](capture/s333-mode-vocabulary.md) |
| `0x43fef404` | Tabla de ids de `Camera::Lens::ODL` (69 entradas A7S/A6300, 47 A6000), `0x000d` = capacidad 13; callback = adaptador de `memcpy` (13 B, I alta). No es tabla de tiempos | V / I | [S342](capture/s342-fef404-consumers.md), [S347](capture/s347-odl-field.md), [S348](capture/s348-odl-callback.md) |
| Silent en A7S | UI → LIRO `0x40e3` (existe también en A7S) → `+0x250` → bit `0x20`; conmutación IMX210 modos 0–4 / IMX235 0,1,3,4; la A6000 no tiene el selector ni el bloque de tiempos de la A7S (código ausente) | V | [S401](capture/s401-a7s-silent-control-path.md), [S402](capture/static-closure-2026-10-25.md), [S309](capture/s309-chain-presence.md), [S312](capture/s312-cluster-consumers.md) |
| Exposición electrónica (E25-14) | Cadena Silent del IMX235 reconstruida: `cap+0x648` → `SetExposure` (`0x436f4168`, `param+0`=SHR/líneas, `param+9`=ShutMode) y `cap+0x6b0` → método de velocidad (`0x436f4a94`, `vtable+0x30`) → bloque de comandos. La A6000 tiene el mismo contrato (`0x436d6f6c`/`0x436d7e08`) y la misma tabla (30 filas idénticas), y **ya llama al método `+0x30` en la foto** (`0x438c831e`); lo que no usa es ShutMode 0. El armado de exposición larga del A7S (`0x436f43c0`, `obj+0x3dc=2`, `0x43b73044(0xe)`, tercer argumento `r3`) **no tiene equivalente en el método del IMX210**. El límite de ~65 ms es también del firmware (clamp a un cuadro); >1 cuadro no demostrado | V / I / N | [E25-14](capture/e25-14-imx235-imx210-exposicion-electronica.md), `tests/test_e25_14_exposicion.py` |
| Exposición (E25-15) | `SetExposure` (`0x436d6f6c`) escribe `blk+0x50..0x57` (r5 en `+0x52`, ShutMode en `+0x57`); el método `+0x30` (`0x436d7e08`, "SetRead") escribe `blk+0x66..0x6c` y 4 pares de cfg, no recibe r5/ShutMode y no puede sobrescribir la integración. La emulación A/B/C reproduce el mismo bloque `+0x30` y solo cambia r5/ShutMode; la medición T046 (misma r5, 1/250 vs 1/30, misma exposición) confirma que **ShutMode 0 + r5=1 sigue en cuadro completo** y que r5 es imprescindible. El bloque `+0x30` es un **código de posición 0..4095** (conversión `0x436d8a90`, compartida con `+0x34`/SetReadZ), no el Tv: **corrige E25-14 A**. >65 ms/bulb/30 s sin mecanismo demostrado | V/I/N | [E25-15](capture/e25-15-shutmode0-temporizacion-nativa.md), `tests/test_e25_15_shutmode.py` |
| Exposición (E25-16) | **Productor nativo de `r5`:** `0x4383fa40(record, imager)` lee Tv de `record+0xf6`, período de línea de `record+0xc`, VTS de `record+0x20`, suelo de `record+0x1c` y multiplicador de `imager+0x4b8`; escribe `r5` en `+0x64` y ShutMode 0 en `+0x6d`. Lo llaman el constructor normal (`0x437b46d0`, compuerta `cap+0x11b0`) y el EFCS (`0x438417c0`); la foto medida no lo usa (r5=1). `0x4383fd6c` copia `record+0x64..0x73` a `cap+0x64c` y `0x438c828c` llama a `0x437f8a50` y a `0x436d6320` (vtable +0x28). Emulación con VTS 4219: T047 ±1 línea; con 4266: 47 líneas (0,71 ms) de desviación. 1/15 y mayores saturan a 0 (negro); >1 cuadro/bulb/30 s sin mecanismo. No se hardcodea 4219: se usa el campo `record+0x20`; su valor real no se verificó | V/I/N | [E25-16](capture/e25-16-r5-autonomo-fotografia.md), `tests/test_e25_16_r5_autonomo.py` |
| Exposición (T052-B0) | **No ejecutada físicamente** (cámara inaccesible). **VTS:** `record+0x20 ← cap+0x5e0 ← [descriptor+6]`; `ctx=0x43eaadd8`, descriptor `0x43ea13dc`, `+6=0` en reposo; el escritor/selector de foto no se localizó y el VTS de foto sigue **N**. **Predicado:** `0x43deb360` es el bloque 5 (`0xbc0005`) de 10 bloques de 0x100 B copiados de Backup/NVRAM (`0x74218`, SHA `2a42df46…e370`, `+0x10=0` en 12 backups 3.21–3.22 (pre-B1a; B1a no toca BIONZ) y en RAM); no se encontró escritor directo de `+0x10` en `av-cam`; el cuadro extra está activo y el `r5` nativo es inválido (8422/8175/7341). `record+0x68` se copia a `param+4` = `svd` (ID3/ID4; corregido por E25-17: no es una «ventana»). **C3-A no autorizable; C3-B preferible:** `r5 = 4219 − record+0xf0` es independiente de VTS/predicado y reproduce T047 (4203/3956/3122). Recolector listo; falta B0 físico | V/I/N | [T052-B0](capture/t052-b0-vts-predicado-fotografia.md), [T052-A](capture/t052-a-parametros-reales.md), `tests/test_t052_b0.py` |
| Integración Silent de todo el rango (E25-18) | **Decisión C (offline, sin cámara):** una fórmula (productor `0x4383fa40` normalizado frente al predicado: `shd−VTS`, `svd−1`) con dos rutas: rápida 1/8000–1/30 (= C3-B, enganche `0x438c82fe` confirmado) y larga 1/15–30 s (cálculo reproducido; requiere VTS dinámico, `svd` multicuadro y un 2.º punto sobre `record`, no demostrados). Sumidero físico del VTS: no encontrado. BULB: `0x8000` = callbacks de temporizador. [E25-18](capture/e25-18-integracion-silent-todas-velocidades.md) |
| Fin de exposición y cronómetro (E25-19c) | **Mensaje de fin = Darwin→BIONZ `0x0e` (3,3)**; Darwin recibe Tv en `pkt[2..3]` del `0x0c` (3243=10,07 s leído) y cronometra con cortina; `cap+0x728` = cronómetro de 32 µs (2/4/8 s pedidos → ≈1,59/4,00/10,07 s reales); `cap+0x744` no son segundos; rama de host `74f=0` sin observar; fin electrónico/`SetExposure` no demostrados | V/F/I | [E25-19c](capture/e25-19c-fin-exposicion-mensaje-temporizador.md), `analysis/e25-19c/` |
| Origen de `cap+0x74f` y rama de host (E25-19d) | **Tres escritores directos**: copia del plan (`0x438acc9c`), `0` por arranque rechazado (`0x437df5e8`) y `0` por cancelación (`0x438c2562`). Con `74f=0` BIONZ omite 21 esperas CAIF y sub 9 espera el flag `0x13:0x100000` de un temporizador de 32 µs (1/8000–30 s emulado, sin overflow; mismo Tv que el `0x0c`). Es ruta de error/cancelación, sin efecto en el sensor y sin liberar a Darwin: **decisión B**. Procedencia del 1 sin resolver (E25-19e) | V/E/I | [E25-19d](capture/e25-19d-origen-74f-rama-host.md), `analysis/e25-19d/` |
| Selector 3/4 y origen del `74f=1` (E25-19e) | El `r6`=3/4 de `0x438c83ce` llega a `0x436c74c8`, método del controlador VD/imager (`0xf3120000`): 3 y 4 difieren en `+0x208` bit0, `+0x258` y una llamada virtual; no es un comando al IMX210 y su efecto en la integración no está demostrado. `W1` no puede copiar un 1 (`plan+0x142` par); 19d omitió stores `strh@74e` en `EndExps`/secuenciadores; `74f` puede ser el byte alto de un halfword de geometría. Lectura física: `74f=1` constante, `74d` 1→0 al terminar. `G+0x60/+0x7e/+0x7f` sin escritor. Decisión B; origen del 1 sin cerrar (E25-19f) | [E25-19e](capture/e25-19e-origen-74f-selector-sensor.md) |
| Verificación física de exposición larga (E25-19, T053) | **Decisión C (físico, solo lectura):** fotos normales 1/30–30 s con `shd=1, svd=0, r5=1, ShutMode=3, lineas=0, d8/da/dc=0`; VTS real **4176**, período **4096** Q8, predicado byte 0; 20 s y 30 s completas y estables; `cap` sin cadena demostrada (no leído), mecanismo de la exposición larga sin identificar; BULB no probado | O/I/N | [E25-19](capture/e25-19-verificacion-fisica-exposicion-larga.md), `analysis/e25-19/` |
| Exposición larga y BULB (E25-17) | **Decisión C (estática, sin cámara):** el productor `0x4383fa40` codifica exposiciones de 1/15 s a 30 s como `shd=1`, `svd=cuadros−1` (ID3/ID4) y VTS ampliado del cuadro con resto (`record+0xd8` → `record+0x60` por cuadro); emulación: 1 s → `svd 14`, 30 s → `svd 472`. El contador de pasos del host no es el mecanismo (`StartExposure` anula `cap+0x650` si `cap+0x740==0`). BULB/largas con obturador mecánico: tramos de un cuadro cronometrados por el host (`0x438c74b0`, `bulbFrameCount=cap+0x72c`, objetivo 0 = sin límite; flag `0x8000` = parada externa). LongObMode = parámetro OB/DFE (mensaje `0xf013`); SetReadZ = `SetRead_ZAF`. No hay medición física de `svd`, del sumidero del VTS ni del fin de integración; C3-B se engancha en `0x438c82fe` | V/I/N | [E25-17](capture/e25-17-bulb-exposicion-electronica-larga.md), `tests/test_e25_17_long_exposure.py` |
| `…ForLiro` | 216/221/240 nombres; soportados 0/0/6 (A6000/A7S/A6300); los cinco de obturador rechazados; `SetShutterTypeForLiro` solo en A6300 | V | [S174](capture/s174-forliro-api.md), [S383](capture/s383-forliro-silentlibobj.md) |
| `[EXL]` | Puede rechazar una captura (`hsiz_arcout > 2240`, `arcout > arcin`); entradas por modo de disparo solo en ejecución | V / N | [S403](capture/s403-cierre-pendientes.md) (E20) |
| Cortinas | P4D=1ST_CURTAIN_MG, P4E=2ND_CURTAIN_MG, P4C=CA_1ST_CURTAIN_START, P4B=CA_RELEASE_LOCK_MSS (no son serie); el enlace banco/bit `0xf2910048` → P4E no consta en el firmware | V / N (E11) | [fm3-gpio](capture/fm3-gpio-shutter-mapping.md), [S50](capture/s50-parallel-conclusions.md) |
| EFCS → sensor | Recorrido estático cerrado hasta IMX210; `CURTAINMODE 0xce` no gobierna el sensor (T1); SilentShutter `+0x238` sin lector de captura en `av-cam`; fin electrónico de integración sin identificar | V / N | [efcs-capture-selector](capture/efcs-capture-selector.md), [S51](capture/s51-decision.md), [S58](capture/s58-conclusions.md) |
| PMCA | `updatershell` inyecta un fdat propio (guard CRC + modelo/región/versión **sin firma**); `bk w 0x003e0005` escribe la propiedad `modelName` (`ILCE-6000` de fábrica); el efecto «shell mode» de `ILCE-6001` es no verificado | V / N | [S62](capture/s62-pmca-injection.md) |
| Patrón de logging | La fw3.21 reescribe etiquetas de trazas, no funcionalidad (9+ ejemplos); la presencia de una cadena **no** prueba una funcionalidad | V / I | [S128](capture/s128-label-map.md), [S130](capture/s130-new-modules.md), [S174](capture/s174-forliro-api.md) |
| Arranque y recuperación (E24-01) | Darwin (IC5700) es también el **control de energía**: `darwin_core` sube `DD_ON1/2/3` (núcleo y LPDDR2 del BIONZ). **No está demostrado** que el actualizador USB arranque sin `darwin_core`. El script del actualizador ignora el resultado de `ud_darwin_init`. La entrada por pmca exige el sistema normal (batería vía `upm`) | V / I | [E24-01](capture/e24-01-arranque-recuperacion.md) |
| Recuperabilidad y B1a (E25-04) | **No hay recuperación independiente de Darwin demostrada**: ni USB (depende de `DD_ON*`), ni acceso al bootloader sin la aplicación, ni hardware verificado; solo el puerto físico (`MD0_DWN`, `XDWN_RESET`, UART, SWD, `CN4906` no montado) está documentado. El plan de versiones se revisa en E25-05: prueba 3.23 / recuperación 3.24, ambas preparadas y verificadas offline; el 3.24 solo sirve si la cámara conserva acceso al actualizador y no recupera un MCU que no arranca. R1: procedimiento y manifiesto listos (62/62, `verify` OK contra el origen), copia externa sin verificar. L0 no tiene contradicción estática con BIONZ (estado 9 libera el bit 24, el 10 es terminal, mensajes de la máquina de captura, estado 31 sin cambio); P29, `pkt[2..3]` y el lector BIONZ del fin siguen abiertos. **B1a no es instalable** | V / I / N | [E25-04](capture/e25-04-recuperabilidad-y-decision.md) |
| Paquetes 3.23/3.24 (E25-05) | **3.23 (B1a) instalado en T040 (27-10-2026, cámara en 3.23; funcionamiento confirmado por el usuario: dispara en silencio y sin error, sin capturas archivadas); 3.24 preparado**: 3.23 = tar oficial + B1a (`55a366a5…`) + `darwin.sum` (`cf930ac9`); 3.24 = payload oficial extraído del 3.23 verificado, versión BCD `0x24`. Modelo `0x41030035`, región 0; 69 comprobaciones sin fallos (DEND, CRC de cabecera, sumas por bloque, hashes, `unpack`). B1a vs tipo 0 = exactamente 2 bytes (`0x1fe6a: 28 46 → 0a e0`); tar experimental solo cambia los dos ficheros Darwin; 3.24 vs 3.23 solo difiere en cabecera y CRC DEND. El antiguo `recuperacion-323` queda obsoleto | V | [E25-05](capture/e25-05-preparacion-paquetes-323-324.md) |
| Exposición por modo en el CFW 3.73 (E26-R85) | Mecánico = referencia. EFCS on con la tabla de prueba `c = 2000 µs`: +27…+34 % a 1/350, ×3,9 a 1/3000 (pérdida real 1,0–1,16 ms; tabla calibrada R85 sin escribir; degradado vertical no corregible con `c`). **Silent sin calibrar:** el `av-cam` del CFW no lleva ShutMode 0 + `r5` (R56 §7), integra 31–54 ms a cualquier velocidad (+3,5…+5,5 EV); solo el parche RAM por disparo lo nivela. El CFW 3.76 (R86, sin instalar) lleva la calibración en la imagen | M / V | [R85](capture/e26-r85-calibracion-fotos-3749-3779.md), [R86](capture/e26-r86-cfw-376-tres-modos-nivelados.md) |

## Conclusiones corregidas (no reusar versiones previas)

La conclusión vigente va primero; el antecedente conserva su informe y se señala allí.

| Tema | Conclusión vigente | Rectifica | Fuente |
|---|---|---|---|
| Cadena «evento de ENTRADA → acción de vista» (G22-ACCION4, 26-11-2026) | El traductor existe pero vive en `libScalarDaemon.so`: `convertViewEventToAB` (`+0x13a704`) enmascara `code & ~0xf` y mapea `0x150100f0..f2` a **acción 4**. La copia de la tabla en `viewUnified2+0x3a03d4` es idéntica byte a byte y su lector (`viewUnified2+0x1906a8`) es **código muerto**, igual que `ScalarView::TriggerTableEvent` (`libObj+0x1170e8`, único llamante del traductor) y `ViewBase::transformByTriggerTable` (`+0x1208ec`); `[View+0x20]` es una **función**, no una tabla. En 3.21 **nadie ejecuta la cadena** (0 disparos medidos en el invitado con la tecla pulsada); el interruptor `PLAYVIEW=1` del arnés la ejecuta con las funciones del firmware y obtiene `accion=4`, pero la vista de reproducción no se instancia en un invitado sin OSD (G22-ACCION4-FALLA) | §7.3/§7.4/§8 del informe («la traducción se pierde en la vista») | [g22-reproduccion-dispatch §10](gui/g22-reproduccion-dispatch.md) |
| BK4 `0x30100` y `0x30102` (E26-R69) | Ninguna de las dos es un bloque de Darwin: `0x30100` es una tabla del BIONZ (da `pkt[0xa..b]`) y la relectura de Darwin va a `0x1850004/05`; `0x30102+0x88` no gobierna la segunda cortina. `t` = 0 al arrancar; la segunda cortina se suelta con el pulso de P4E en B | R58 §3/§13, R61, R62 §3–4, R63 §6, R64 §2/§5 | [R69](capture/e26-r69-revision-informes-efcs.md) |
| Pulso de P4C (E26-R70) | P4C ← 1 en la preparación (`0x1811a` → `0x17cee`) antes de armar A, y rearme posterior (`0x28dc5`, acción 0x14): A siempre produce el flanco de bajada en Darwin | R67 §1 (INFERENCIA «sube al preparar») | [R70](capture/e26-r70-cierre-pendientes-r65-r69.md) |
| Causa del negro con EFCS a ≥ 1/1000 (E26-R74) | No es firmware ni datos: el plan del sensor en el EFCS oficial no depende de T (`0x30097+0x15 = 0` → `sl = record+0x1c`; clase 3) y Darwin da `B − A` continuo con datos sin cambios. La pérdida (≈ 1,25 ms) sigue a lo cerca que cae B de A: causa física (obturador o su circuito) | R62 §2 (umbral `0x4383fa40`), R58 §12, R73 §4 | [R74](capture/e26-r74-conclusion-final-efcs-negro.md) |
| Bloques de ajuste de Darwin (E26-R66) | B (`0x20000300`) = propiedad NVRAM `0x1850001` y G (`0x20000480`) = `0x1850000`, enviados por la tabla BIONZ `0x43fe8c38`; **BK4 `0x30102` no llega a Darwin**. G/B no han cambiado desde el 20-10. Con EFCS activado Darwin hace `S+0x48 = T − G+0x42 (3407 µs)` | R58 §13, R61, R62 §3–4, R63 §6, R64 §5–6, R65 §4–5 | [R66](capture/e26-r66-bloques-darwin-en-nvram-1850000.md) |
| Darwin — base ROM | La base es `0x4200`, NO `0`; no reusar punteros de proyectos Ghidra antiguos | proyectos a6000/a6300-darwin | [darwin-shutter-entrypoints](capture/darwin-shutter-entrypoints.md) |
| SetImageWrited | `0x6108/0x1007`, **no** `0x1009` | sesión 12 | [pool-write-completion](capture/pool-write-completion.md), [S29](capture/s29-writestill-end-to-end.md) |
| Recuperación por USB | Depende también de que `darwin_core` encienda el sistema, no solo de `nflasha1` y `ud_darwin_firmup`; la entrada al actualizador por USB pasa por el sistema normal (`up.sh user`), no por botón | custom-fw-recovery (punto 3), darwin-via-actualizacion (riesgo 4) | [E24-01](capture/e24-01-arranque-recuperacion.md) |
| Bootloader de Darwin (E24-02) | Existe código de arranque propio del MCU en `0x0–0x41ff` (el core, en `0x4200`, salta a su vector con el buzón `[0x20000706]=4` al recibir `0x11` estado 4; sin binario). `ud_darwin_init` provoca ese salto en cada actualizador. `darwin_core` no programa flash: `0x14/0x15` los atiende el arranque. **No está demostrado** que el arranque reprograme una aplicación rota ni que encienda `DD_ON*` solo. El MCU tiene cableado un puerto de descarga (MD0/INITX/UART P21-P22/SWD, `CN4906` no montado); sin vía de software | V / I / N | [E24-02](capture/e24-02-protocolo-actualizacion-darwin.md) |
| Material de recuperación (E24-03) | Respaldos íntegros (NVRAM, NAND lógica, BootROM, firmware 3.21) pero incompletos: faltan el arranque de Darwin, Loader2/3, vía de escritura de NAND, NVRAM post-3.22 y copia externa. El FDAT 3.23 lleva el `darwin_core` oficial y el tar oficial, y se reconstruye bit a bit; el guard solo acepta versiones mayores que la instalada, por lo que `camera_reflash_fw321.sh` ya no sirve. Solo la NVRAM tiene una restauración demostrada en hardware; reinstalar con Darwin defectuoso y restaurar sin `darwin_core` NO están demostrados (ausencia de evidencia, no imposibilidad) | E24-03 | V / I / N | [E24-03](capture/e24-03-auditoria-recuperacion-usb.md) |
| Dictamen de seguridad (E24-04) | **No hay evidencia suficiente para autorizar un nuevo flasheo persistente de Darwin** (límite de evidencia, no imposibilidad): ningún Darwin defectuoso se ha recuperado nunca ni existe vía independiente de la aplicación; el FDAT 3.23 es íntegro y reproducible pero su aceptación y su uso como recuperación no están demostrados. Matriz M1–M14 auditada (+M15–M17): FAIL M1 frente a 3.24, M9, M12, M14. De los diez escenarios, solo «mecánica rota con Darwin vivo» tiene ruta plausible; D–H (sin `Upd`, sin enlace, bucle de watchdog, sin `DD_ON*`, core incompleto) no. Una modificación persistente de LIRO tampoco es más segura; solo lo volátil (RAM) tiene recuperación demostrada. El watchdog de Darwin se arma con un byte de configuración (0 lo desarma) | E24-03 M14 («aceptar el riesgo»); «parche de Darwin tipo 0 = bajo riesgo» | V / I / N | [E24-04](capture/e24-04-dictamen-seguridad.md) |
| Ruta `Upd` y rearme (E24-05) | La cadena `InitCom → Upd → 0x45bc` está **trazada con bytes** (solo existe en `Seton`; evento 2 de `next` = 5; una orden desconocida o el estado 7 mandan a `On`); clausura conservadora C1 = 480 / C2 = 571 funciones (sin binario del arranque: no es garantía de recuperación). **`0x1fe66`→0 sí cambia la lista de la máquina exterior a `[0,7,8,9,10]`** y evita `0x1fe50/0x1fe86/0x1feb6` desde las APIs de cargar y los 49 estados; excepción: operación 5 (`0x1fcb8→0x1feb6`, freno sin compuerta). Hay cinco sitios de error 6. `pkt[+1]` llega a `0x20003a01` (copia); su valor EFCS no está medido. Control volátil NO demostrado (falta el emisor BIONZ del bloque 0 y solo existe en `Seton`); watchdog: estructura conocida, reloj y valores no | E23: «`0x1fe66`→0 no desactiva el rearme»; E24-04 X8/§5 | V / I / N | [E24-05](capture/e24-05-upd-y-rearme.md) |
| Captura BIONZ→Darwin y fin (E24-05a) | El mensaje que arranca la máquina de 49 estados es el **ID `0x0c`** (22 B): `On` → `0xce84` → tarea `0x1811a` → `0x17f8c` (admite si `pkt[0]=0` y `S+0x43=0`) → `0x1961c`, que elige entre **cinco listas** según `S+0x44.b0`, `S+0x32` y `S+0x3c`. Los estados 4 (primera toma), 5 (ráfaga) y 0x1f (todas) arrancan los rearmes; el 4 depende del predicado `0x196a2` (clase `pkt[+1]` × tipo de mecanismo fijado por orden BIONZ 1–4). `[0,7,8,9,10]` cumple las esperas internas de Darwin (`S+0x12c`, id terminal; el estado 9 baja el bit 24 de la máscara de ocupación, que además **bloquea** la admisión del siguiente paquete), pero no se ha localizado el lector BIONZ del fin (C = NO, D = NO, F = NO, G = NO). Dentro de la captura solo dos sitios llegan a la operación 5 (rechazo cat 2/`0x51`, tiempo de fase cat 2/`0x30`); `0x1989c` no está en la captura. Valor EFCS de `pkt[+1]` sin medir | E24-05 «B = NO» (resuelto) y «unión de 49 estados» (hay 5 listas) | V / I / N | [E24-05a](capture/e24-05a-captura-fin-bionz-darwin.md) |
| Consumidor BIONZ del fin (E24-05d) | BIONZ recibe de Darwin **ocho** mensajes mss (IDs `0x0b,0x0d,0x0e,0x10,0x11,0x14,0x15,0x17`; clase 3, subclases 0,2,3,5,6,9,10,12) por la tabla CAIF `0x43fe87f0`: receptor → buzón `[0x43e77284]` → `caif_recv` (`0x437db9f0`), que **bloquea sin plazo** (`-1`) y exige la subclase esperada; cada fase de captura (`0x438c24bc…0x438cc…`) espera su mensaje en orden. **Corrige E24-05a:** la máscara de ocupación y el anillo de eventos **no** viajan a BIONZ: el «bloque de estado» `0x6c78` es una instantánea del registro de fallos (única llamada `0x45b2`, entrada de excepción) y los lectores de la máscara son solo `0x6ca0/0x6ca8/0x17eba`. Falta el emisor Darwin de cada ID y si `[0,7,8,9,10]` los emite (F = NO) | E24-05a §4.4 (máscara + anillo en `0x0d/0x10/0x11`) | V / I / N | [E24-05d](capture/e24-05d-consumidor-estado-darwin-bionz.md) |
| Emisores mss de Darwin (E24-05f) | Los ocho mensajes salen de: admisión `0x17f8c` → op `0x16c64` (`0x0b`); estado de captura 9 (monodisparo) u 11 (ráfaga) → ops `0x16ca4/0x16cd8/0x16d2e` (`0x0d`, `0x15`); estado 31 → FSM `0x296f0` estado 5 → op `0x16e92` (`0x0e`, `0x10`); FSM de ajustes `0x294f8`→`0x29f64` (`0x11`, `0x14`, solo con modo 0–8); `0x125f6` (`0x17`, orden de cambio de modo). Las cinco listas de captura contienen 9 u 11 y el 31; el código emisor de `0x0b,0x0d,0x15,0x0e,0x10` **no** alcanza `0x1fe66`, el tipo de bobina ni primitivas de motor: orden idéntico en `[0,7,8,9,10]` y en las listas con rearme. **Corrige E24-05d (B):** la clase de ocupación (`S+0x43` ← máscara) sí viaja en el byte 0 del `0x0b`. Falta el disparo de `0x11/0x14/0x17` y el consumo del byte 0 en BIONZ | E24-05d §3 (la máscara no sale) | V / I / N | [E24-05f](capture/e24-05f-emisores-mss-darwin.md) |
| Ajustes, modo y ocupación (E24-05g) | `0x18a` son flags de las filas 22/23 de `0x29514` (no un evento). `0x11/0x14` los dispara el gancho `0x1c04c` (bloque 10 bit 3 de la trama `0x31` → `{2,0x18}` → fila 24 → `0x1aa28`) o el arrancador por disparo `0x17c26`→`0x1a3ec`; solo con modo 0–8. **Corrige E24-05f:** el `0x17` no es una orden de BIONZ: lo pide Darwin (estado 27 de la lista de `0x0e/0x10`, tras el `0x10`; modo 0, único que lo emite); los modos 1/2 salen de las esperas del estado 31 sin `0x17`. Byte 0 del `0x0b` en BIONZ (`0x438c2538`): clase 0 acepta, 1 reintenta ≤19, 2 error. Sin rearme se conservan los cinco mensajes y el `0x17` sin tocar compuerta/bobinas; la espera del estado 31 depende de P29 y puede escribir P4E (`0x2041e`→`0x20d00`) con `0x1fe66=0` | E24-05f §3/§7 (`0x17` «orden BIONZ») | V / I / N | [E24-05g](capture/e24-05g-ajustes-modo-ocupacion.md) |
| Dependencias finales (E24-05h) | La espera del estado 31 tiene **dos variantes** (corrige E24-05g): `S+0x32=0` (`0x18fa0`) sale solo con P29 bajo (`MSS_S2_REQ_CA`, IC6000→Darwin), sin plazo; `S+0x32≠0` (`0x18d6e`, observada en T022: `pkt[2..3]=0x1600`) sale por la FSM ADC-B (`0x29dc8`) temporizada. Con `0x20c74=0` no hay escritura estática a P4D/P4E en estado 31, modos 0/1/2 ni FSM ADC; P4C sí (=1 en cada toma). FAIL (bit 7 de `ctx+0x10`) = reintento sin avance, sin mensaje a BIONZ ni op 5; el estado 26 sondea hasta que llega un mensaje de BIONZ. El `0x0c` lo construye `0x438d0064` por envío (tipo 1–4 en `pkt[0xc]`, de `obj[0x1e0]`). No hay bloqueo real demostrado ni ausencia demostrada (A=NO,B=NO,C=SÍ,D=NO,E=NO,F=SÍ,G=NO,H=NO,I=SÍ) | E24-05g §2.3 (espera solo por P29), §5 FAIL pendiente | V / I / N | [E24-05h](capture/e24-05h-dependencias-finales-captura.md) |
| Terminación de ADC-B y P29 (E24-05h-3) | ADC-B (`0x29dc8`, terminal 7) **se inicia y termina con `0x20c74=0`**: la compuerta `0x19b9e` (`S+0x444` b4=0 ∧ `S+0x170` b0=0) no lee el tipo; lista `[1,4,6,7]`, sin FAIL/salto/lecturas de pin; única espera = evento 0 del canal 0 de `0x40023000` (plazo `S+0x14c` ticks, ≈ µs inferido); el estado 31 espera `0x203ae` **sin plazo** (3 bucles). Con tipo 0 solo desaparecen P4D/P4E, `0x16fe2` y `0x20c4a`. P29: tabla `0x2675c`→INT05; 7 grupos de pines (P29 salida GPIO en 0/1/5/6, entrada en 2/4, función INT05 en 3; sin pull); grupo activo en captura: ver E24-05h-4 | no hay bloqueo real demostrado | [E24-05h-3](capture/e24-05h-3-adcb-p29.md) |
| GPIO cortinillas | P4D/P4E no son serie (descartado estáticamente) | hipótesis serie | [fm3-gpio](capture/fm3-gpio-shutter-mapping.md) |
| ADC-A, grupo de P29 e IRQ de ADC-B (E24-05h-4) | ADC-A `[2,4,6,16,17]` (la ejecuta el estado 4 de ADC-B) **retorna sin bloquear**: con tipo 0 sin ciclos, pines ni esperas; cada estado de ADC-A necesita eventos de su temporizador base canal 11 (2 eventos hasta terminal). **Los estados 3 y 32 de la captura fallan (reintento sin plazo) si ADC-A y ADC-B no están ambos en terminal**; igual con tipo 0 y ≠ 0. Grupo de P29 en `On` = **3 (INT05, entrada sin pull)**; ningún FSM de captura cambia de grupo. Evento 0 de ADC-B: armado `0x94f6/0xf99a` → IRQ 32 → vector `0xf8d3` (tabla base `0x42fc`) → `0x1d04d` | no hay bloqueo de software demostrado; ausencia no demostrable sin medir (VTOR, prioridad NVIC, ISR canal 11) | [E24-05h-4](capture/e24-05h-4-adca-p29-irq.md) |
| Espacios legibles y protocolo EFCS (E24-05e / E24-05h-5) | T022/T023 leen **DRAM de BIONZ** (`0x83f91e20..0x83f91f30`), no la SRAM de Darwin: los valores de E24-05h-4 §6 (ADC, FSM de captura, temporizadores, P29) no tienen vía de lectura demostrada. `pkt[1]` y `pkt[2..3]` del `0x0c` los escribe `0x43841070` en `carga+0x40` (`pkt[2..3] = [sl+0x162]`, 0 si `<0xb00` con la condición del filtro `0x4382fe08`); `S+0x32` es un derivado. Protocolo preparado (6 disparos ABBAAB, criterios C1–C5), no ejecutado | una foto normal no prueba el funcionamiento sin rearme; escritor de `[sl+0x162]` no único; no autoriza E24-06 | [E24-05e/h-5](capture/e24-05e-05h5-protocolo-lectura.md) |
| Desactivación del rearme (E25 / E25-02) | Candidato **offline** sobre el tipo 0: `0x1fe6a: 28 46 → 0a e0` (2 bytes) fuerza `0x1fe66=0`; los tres arrancadores eligen L0 `[0,7,8,9,10]`, `0x1f5a6` retorna y no se alcanzan `0x1fe50/0x1fe86/0x1feb6` en captura/rearme. Tipo 0 intacto; P4D/P4E filtrados; **P4B/P4C siguen**. **E25-02 cierra la vía volátil: A=NO** (sin emisor BIONZ de `InitCom 0x16`; actualizador solo `0x11/0x14/0x15`; Micon `NoAction`; además `0x16` copia 129 B con `length=0x81`, no 1 B). Auditoría independiente de B1a: salto 0x1fe6a→0x1fe82, pila/registros/retorno conservados, sin `0x1b080`, L0 en tres arrancadores, tipo 0 intacto, 12 consumidores. Correcciones: la “cancelación” de E25 era `InitCom`, no captura; op5 (`0x1fcb8→0x1feb6`, P40/P41=3, XOR=0) es **apagado**, no freno demostrado. Candidato no instalable; E24-04 sigue abierto. 54 + 42 pruebas nuevas + 255 E24/GPIO/Darwin (0 fallos con `.venv` activado) | V / I / N | [E25](capture/e25-desactivacion-mecanica.md), [E25-02](capture/e25-02-validacion-candidato-y-via-volatil.md), `tests/test_e25_02_auditoria.py` |
| Manejador LIRO `0x40e3` | **Existe en la A7S** (fila `0x43ff79e4` → `0x437a9cb1`); S401 lo buscó en la VA de la A6000 | S401 | [S402](capture/static-closure-2026-10-25.md) |
| Etiqueta `RecordStill::Execute` | `0x90b248` es RecordImage; no demostrada la antigua etiqueta | etiqueta histórica | [contrato](capture/recordstill-contract-audit-2026-10-23.md) |
| Llamadores de RecordImage | Falsos `0x7484dc`/`0x755af8` retirados; válidos `0x90de2e`/`0x91634e` | S382 inicial | [S382](capture/s382-recordstill-callers.md), [auditoría](auditoria-2026-10-23.md) |
| ID `0x40193` | No aparece como palabra en `.rodata/.data` pero sí como literal en `.text`; el negativo MOVW/MOVT era inválido | S384 inicial | [S384](capture/s384-queue-id-0x40193-search.md) |
| Sesgo `+0x58` | La entrada de S305 era interior `+0x58`; corregidas S303rev1/S304/S305 | S303rev1, S304, S305 | [S303](capture/s303-ref-tree-43ff3200.md), [S305](capture/s305-fun43858390-literal-pool.md) |
| Mapa de columnas | `0x43c9c5b5` es posición→columna (34); `0x4e`→12, `0x4f`→13 | «columna 1», S302/S321 | [S325](capture/s325-position-map.md), [S324](capture/s324-columns-audit.md) |
| Tablas T1/T2/T3 | Bases 4 B más bajas (T2 `0x43bbf2e8`, T3 `0x43bbef30`); sin tabla de tiempos por modo; huella silent en T2 (`0x3ff` vs 0) | S317, S326 | [S329](capture/s329-mode-timing-tables.md), [S331](capture/s331-consumer-signature.md) |
| `obj+0x2b4` | Flag de log; la fila la elige la posición del modo | S327, S330 | [S331](capture/s331-consumer-signature.md) |
| Alcance de T | Cinco consumidores leen campos de la fila (no solo `+0x14/+0x18`) | S329 | [S336](capture/s336-table-consumers.md) |
| `0x43fef404` | No es `u16[69]` de tiempos: tabla de ids del ODL | S329 | [S337](capture/s337-fef404-table.md), [S342](capture/s342-fef404-consumers.md) |
| Rolling / ElecShutter A6300 | Cadena `rolling` muerta; los 128 B de `0x43dcfa9e` sin referencias | S164, S135 | [S168](capture/s168-a6300-rolling.md), [S172](capture/s172-elec-shutter-a6300.md) |
| Validación S605–S627 | Siete gemelas falsas, 13 textos truncados, cinco longitudes; S625 = `[CAM_UTIL_SENS]: ` (17 B) | las 263 pruebas originales | [auditoría](capture/S605-S627_tabla_hallazgos.md) |
| S207 | No demuestra ausencia de un fin de integración (JSON/generador `NO_VERIFICADO`) | lectura inicial | [S207](capture/s207-imx235-end-of-integration.md) |
| Triaje S400 | 141 clasificaciones automáticas reabiertas; 86 filas resueltas, 0 pendientes | triaje automático | [triaje](../analysis/s400_open_questions_triage/README.md) |
| EFCS mapa completo (REA) | 9 funciones reconstruidas (0x43844e80, 0x43842158, 0x43841070, 0x4383fa40, 0x4383fd6c, 0x437f8a50, 0x438c828c, 0x436d6320/0x436d6f6c, 0x437ea8cc), grafo de llamadas, campos de `cap`/`record`, tabla de clases 0–7. Direcciones 0x436d6f6c/0x437ea8cc/0x43844e80 son código Thumb válido pero no auto-detectadas por Ghidra (E25-EFCS-4). | VERIFICADO | [REA `analysis/efcs-reia/`](../analysis/efcs-reia/), [informe](capture/efcs-darwin-silent-integracion.md) |
| Productor nativo r5 | `0x4383fa40(record, settings)` calcula r5 = frame − líneas, ShutMode = 0, svd = frames−1 desde Tv (`record+0xf6`), período (`record+0xc`), VTS (`record+0x20`). Llamado por constructor normal (0x437b43b4, compuerta `cap+0x11b0`) y EFCS (0x43841070). Emulado vs T047: ±1 línea. | VERIFICADO | [REA](../analysis/efcs-reia/evidence/0x4383fa40_pseudo.txt), [E25-16](capture/e25-16-r5-autonomo-fotografia.md) |
| EFCS → Darwin | BIONZ envía ID `0x0c` (CaptureStart) y mensaje `0x107` (vía `0x43901a8c`) con timing; Darwin responde `0x0e` (ExposureReady). Con tipo 0/B1a, Darwin no mueve P4D/P4E. No hay diferencia en el lado Darwin con o sin EFCS. | VERIFICADO (BIONZ) / INFERENCIA (Darwin) | [REA `0x43901a8c`](../analysis/efcs-reia/evidence/0x43901a8c_pseudo.txt), [E24-05](capture/e24-05-upd-y-rearme.md) |
| C3-B integrado (E25-26) | **Implementado offline y verificado en emulación:** enganche `0x438c82fe`, cueva `0x43541840`, solo paso 0, `cap+0x41c==1`, `svd ≤ 1`, VTS≠0 y `shd>VTS`; consume el plan nativo de `cap+0x64c` (no reejecuta `0x4383fa40`), escribe `shd−=VTS`, `svd=0`, `ShutMode=0`. EFCS idéntico al original; Electronic 1/8000–1/30 (`shd` 4211…2025); largas inhibidas. Riesgo residual `cap+0x73b` (E25-28). | V/E (offline) / N (físico) | [E25-26](capture/e25-26-c3b-exposicion-electronica.md), `tests/test_e25_26_c3b.py` |
| Carga y cuevas (E25-25) | La cueva antigua de E25-24 no era segura; nueva zona `0x4354141c–0x435418d8` (cero en A6000/A7S, sin punteros, después del `memcpy` API del cargador). Canal `cap+0x41c → pkt[0x0e] → S+0x3e`, congelado por captura; 0 lectores estáticos de `S+0x3e`. `liro.ko` lee el archivo completo; CRC-32 externo, sin firma demostrada; recuperación de Darwin sigue sin demostrar. | V/I/B | [E25-25](capture/e25-25-validacion-carga-caves.md) |
| Firmware integrado (E25-29) | **Construido offline** sobre los originales 3.21: selector + C3-B + compuertas Darwin, `nflasha3` recompuesta (3 bloques TPZL), `part_image.sum`/`darwin.sum` y tar de 105 miembros; FDAT/DAT 3.25 con `fwtool`. **Verificado offline:** 208 078 bloques descifrados sin errores, DEND/CRC, extracción inversa exacta, reversión SHA-256 y emulación integrada (`all_ok`). El guard y el arranque **no** se han ejercitado; no es instalable. | V/E (offline) / N (físico) | [E25-27](capture/e25-27-construccion-firmware-integrado.md), `analysis/e25-27/evidence.json` |
| Formato TPZL que exige el arranque (E26-R36) | Loader3 lee cada bloque por sectores enteros desde `off>>9` y el residuo no llega al LDEC; el LDEC se programa con `bloque>>12` registros. Toda partición recompuesta debe tener residuo 0 y bloques de 16 registros de 4096 B (como los 19 489 bloques de Sony). El `nflasha3` del 3.25 no lo cumplía y es la causa identificada del −302; `tpzl.py` ahora produce ese formato y `hardware_violations` lo comprueba. Ni la verificación por software (`fwtool`, `decode_block`) ni «alinear a 512» bastaban | E25-27 §3 (256 B, literal único); R16/R17 decisión C sobre el residuo; README rec. 2 | V (binario + datos) / N (físico) | [R36](capture/e26-r36-causa-fallo-325.md), `analysis/e26-recovery/r36-ldec-records.json` |
| Bucle de error de Loader3 (E26-R41) | `c01f379a` es una consola serie (`beast`, `ldump`) de solo lectura; el bucle reinicializa la UART (`c01f5008`), pero con `Backup[0x510015]=0` no imprime nada. Existe una espera de ICE por GPIO (banco 14, bit 17) antes del −302 | R13 («sondeo UART», hipótesis), R37 §4 («`c01f5008` no se llama»), R40 §6 | [R41](capture/e26-r41-caminos-estaticos-restantes.md) |
| Bolas JTAG/eFuse/SWD y neto XRESET_CR (E26-R42) | Leídas directamente del esquema (el `.txt` OCR pierde esta hoja): `FUSE_EN`(T12) y TDI/TCK/TMS atados a VDD; `FUSE_CLK`(R12) sin red; `NTRST`(H26) = mismo neto que la entrada `XRESET` del chip (bola K6, vía R6000 XX) | — (precisión nueva, no corrige nada) | [R42](capture/e26-r42-busqueda-externa-y-esquema-jtag.md) |
| Darwin condicionado (E25-24b) | **Sí se modifica Darwin**, pero solo dos `bl` y un cave: B1a/tipo 0 se sustituyen por una compuerta que lee `pkt[0x0e]`. EFCS conserva `0x20c74`/`0x1fe66` originales; Electronic devuelve 0. No se tocan `InitCom`, `Upd`, reset, watchdog ni GPIO. Verificado por bytes y Unicorn; no físicamente. | V (offline) / N (físico) | [E25-24b](capture/e25-24b-implementacion-selector.md), `tests/test_e25_24_selector.py` |
| Vídeo por USB en cámara real (U1) | El modo del emulador (`-M usb-video=`, UVC sobre el cable A6KU) **no se despliega**: es código de QEMU. La cámara 3.21 sí tiene gadgetcore de Sony (`usb_gadgetcore_register_driver`, funciones como módulos `usbg_sen/stillimage/storage/buspower`), una función vendor de streaming (SENSER: `tty-ldisc-17`, `/dev/usb/sen`, VID:PID 054c:0336) y `/dev/stream2` con `mmap`; **no** tiene UVC, ni configfs/functionfs, ni módulo `uvc`/`g_webcam`. Camino a UVC real: módulo contra el gadgetcore (sin `CONFIG_MODVERSIONS`, vermagic `3.0.27_nl-rt106`, GCC 4.5.1 de Sony); alternativa sin kernel: userland sobre SENSER con fotogramas de `/dev/stream2`, con su protocolo cable sin documentar | V / N | [USB-V1](analysis/usb-video-camara-real.md) y [USB-V2](analysis/usb-video-abi-senser.md) (ABI de la función SENSER: ldisc 17 `usbgter`, canales `se`/`te` con `ioctl _IO(0xe0,n)`, bulk 512/256 B, FIFOs simétricas, `sizeof(struct module)` 0x12c), `tests/test_usb_video_camara_real.py`, sonda `scripts/usb_video_probe.py` con `tests/test_usb_video_probe.py` |

## Política de ingeniería inversa: REA primero (vigente desde 2026-10-19)

Canónica para Codex y Claude Code; `AGENTS.md`/`CLAUDE.md` solo la resumen. No sustituye las restricciones activas.

1. **REA primero** para explorar lo nuevo: descubrir funciones, xrefs, llamadas directas/indirectas, grafos
   (`get_call_graph`), dependencias de valores (`trace_native_values`), decompilar (`batch_decompile`,
   `analyze_function`), constantes/estructuras (`search_bytes`, `xrefs`, `resolve_containing_procedure`),
   comparar funciones y recuperar evidencia previa. Hay que *usarlo*, no solo comprobar que está instalado.
2. **Ghidra histórico (`analysis/ghidra/silent-liro.gpr`, readOnly/noanalysis) después**, cuando: REA no
   reconoce una función conocida (p. ej. entradas Thumb sembradas a mano: 0x43789cc0, 0x43789708, 0x437da100,
   0x43792f9c, 0x43794096, 0x43ae90ce; REA cubre 363/464 entradas históricas), su análisis es incompleto o
   ambiguo, hay que verificar bytes/instrucciones ya recuperados, o seguir una investigación conocida es
   más barato que repetir búsquedas fallidas. Una consulta vacía de REA **no** prueba ausencia.
3. **Coste:** `av-cam.bin` cuesta ~8 min en frío y la sesión REA no persiste (rea#1048). Primero buscar
   evidencia ya exportada (`knowledge/`, `analysis/rea-independent/out/`). Si hay que abrirlo: comprobar
   si ya hay demonio (`analysis/rea-independent/run/rea.sock` + `.ready`, proceso `session_daemon.py`);
   si no, abrirlo **una vez** con `bin/session_daemon.py` y consultar por lotes con `bin/q.py`
   (el demonio fija `REA_GHIDRA_STARTUP_TIMEOUT_MS=900000`, `GHIDRA_MAXMEM=2G`, límite 2,6 GB y 1 h de
   inactividad); cerrar con `q.py SOCK --shutdown` al terminar el hito y comprobar que no quedan
   procesos. Bibliotecas ELF pequeñas (`libmprctrl.so`): MCP `rea` directo (~25 s). Evitar `list_procedures`
   masivo sin paginar. Detalle y parámetros: [rea-independent-milestone.md](capture/rea-independent-milestone.md).
4. **Rigor:** REA y Ghidra comparten motor: su acuerdo prueba configuración coherente, no independencia
   (el decodificador independiente es LLVM `llvm-objdump` + búsqueda de bytes propia). Verificar los
   hallazgos decisivos contra instrucciones y bytes reales; separar hecho, inferencia y NO_VERIFICADO.
5. **Intactos siempre:** firmware original, `silent-liro.*`, `analysis/ghidra`, informes S1–S48; comprobar con
   SHA-256 (`analysis/rea-independent/manifests/*.final.sha256`). REA trabaja en proyecto temporal
   `-readOnly -deleteProject`. Sin ejecutar firmware, sin flasheo (salvo autorización expresa del usuario
   para un caso concreto), sin pruebas físicas.
6. **Foco:** obturador completamente electrónico, en hitos grandes y autónomos; no ampliar infraestructura.
7. **MCP:** `rea` en Codex (`~/.codex/config.toml`, `[mcp_servers.rea]`) y en Claude Code (`.mcp.json` del directorio padre `../`, único punto de configuración MCP/permisos; sesiones siempre desde el padre;
   usa `scripts/rea`, requiere aprobación del usuario al abrir `claude`), junto a `sony-a6000-knowledge`.

## Restricciones activas

- Flasheos realizados con autorización expresa: 3.22 (T024, 26-10-2026), 3.23 (T040, 27-10-2026), 3.25 (incidente E26) y **3.26
  (recuperación, 03-11-2026, por el actualizador oficial de Sony; R46–R49)**. Acceso físico por SWD autorizado para la recuperación
  (R46–R48), incluida la escritura transitoria de un registro de CPU durante el arranque (R48 P1) y la instalación del 3.26 (P3).
  Cualquier acceso físico o escritura posterior sigue necesitando autorización expresa para ese caso concreto.
- **Git (destino vigente, 26-11-2026)**: las mejoras del arnés se entregan en
  `nicolvus/a6000-handoff-context`, rama `harness/arnes-completo`, y se dejan además los commits y la evidencia en
  `/home/nicolas/harness-coordination/`. **No se publican** en `a6000-fw-decomp`, `main` ni `master`: la
  autorización del 21-10-2026 para subir a `origin/main` queda sustituida (ver
  `/home/nicolas/harness-coordination/DESTINO-HARNESS.md`). Sigue vigente la prohibición de subir firmware y de
  tocar la cámara; la de flashear solo se levanta con autorización expresa para un caso concreto (26-10-2026).
  Los hitos se commitean **por ruta** (nunca `git add -A`) y el repositorio se compacta con
  `git gc` (`gc.auto=512`).
- Ningún resultado estático se ha convertido en demostración física sin evidencia adicional explícita.
- EFCS/SilentShutter: hay opciones de software y transporte identificados; **no** hay control físico demostrado ni finalización electrónica de exposición confirmada.
- Todos estos hallazgos son **sobre el firmware**: la ausencia estática de un módulo, cadena o parámetro **no** demuestra incapacidad del hardware.

## Próximos pasos

Se mantienen en [PENDIENTES](PENDIENTES.md) (estáticos A, documentales B, entorno C, físicos D, respaldo E). Resumen operativo en
[CURRENT § Pendientes activos prioritarios](../knowledge/CURRENT.md#pendientes-activos-prioritarios-autoridad-pendientes). Plan de pruebas físicas (diferido): [P1–P8](capture/physical-test-plan.md),
[P9–P12](capture/s402-physical-test-mapping.md), [P13–P21](capture/physical-test-plan-2.md), [P22–P24](capture/physical-test-review-2026-10-26.md).

## Cómo consultar el sistema de conocimiento

```bash
source .venv/bin/activate
python3 scripts/knowledge/search.py exact "0x..."        # dirección/símbolo
python3 scripts/knowledge/search.py text "concepto"       # búsqueda BM25
python3 scripts/knowledge/search.py tree --subsystem docs/capture
python3 scripts/knowledge/search.py claim docs/capture/<doc>.md   # qué lo corrige
```

Estado de implementación del propio sistema de conocimiento: [knowledge/PROGRESS.md](../knowledge/PROGRESS.md).
Auditoría de la lista de pendientes: [sincronización del 24-10-2026](capture/pending-sync-audit-2026-10-24.md).

## Dónde quedó el historial que antes vivía aquí

Todo en [history/STATE-historial-2026-10-26.md](history/STATE-historial-2026-10-26.md) (íntegro): avances S44–S47 (cadena de registros IMX210,
payload `0x43ed4620`, callback `0x437dad78`), S58 (productores numéricos y emulación IMX235), S140–S163 (mapa de registros IMX210, filas G, gates),
S138–S174 (línea de RE general y controles positivos A6300), S300–S348 (carril B) y los bloques por fecha del 23 al 25-10-2026. Sus informes
originales siguen en [docs/capture/](capture/); acceso por tema en [INDEX](INDEX.md).


## E25-22 — observación física parcial de sombras (28-10-2026)

Dos fotos normales y RAW de una nueva escena: durante la toma larga `cap` mostró shd=1/svd=0 y los bytes de sombras ID3–ID6 fueron compatibles (`00 00 01 00`), en lecturas no simultáneas. No se midió el plan nativo de cada foto ni la transferencia eléctrica; no se demostró inicio o fin de integración electrónica. Detalles, datos y límites: [E25-22](capture/e25-22-protocolo-transporte-fisico.md).

- **Publicación (01-11-2026):** el autor no tiene licencia de Sony sobre el firmware; los `.dat` del release se rigen por el «Copyright y uso» del README y el código propio por MIT. La réplica de principio a fin está en `wiki/`. Sin cambio técnico.

## Cambio de conclusión esta sesión (18-11-2026)

- **E2E-10 CERRADO:** av-cam contesta `0x3003` (seq 15) en la LIRO VM. La VM llega sola al estado 2 del secuenciador (`[0x43ede338]=2`, guion 0→2, posición 42) sin forzar el paso ni cargar volcado real; `tests/test_avcam_ee_start.py` en verde (`test_av_cam_contesta_0x3003_ultimo_paso_de_ee_start`, `test_secuenciador_elige_la_transicion_0_a_2…`). El bloqueo del secuenciador que retenía E2E-12c/E2E-15 queda eliminado.
- **E2E-12c CERRADO:** mismo resultado, sin forzar nada (T51, MEDIDO).
- **E2E-15 desbloqueada (PARCIAL):** la UI prepara la grabación (av-cam acepta `0x4000` EE vídeo, `0xf000`) y llega a «REC». **`0x3000` responde en el arnés** cuando el secuenciador `[0x43ede338]=8` (verificado en LIRO VM: `{1, 0x3000, seq=0x80000100, 00f000000000000000748043}`). El estado 8 se alcanzó por forzado directo de registro (diagnóstico) porque el guion de `0x3000` (lista `0x43bf37b4`, 43 palabras) se atasca en pos=11/43: las palabras 0-35 escriben `slot=0` (estado del secuenciador) con valores sucesivos (1, 8, 1, 0x4d, ...), y la palabra 11 exige estado 16, que requiere el pipeline de vídeo no emulado en la LIRO VM. **`0x3024` no responde por diseño:** su manejador en `tsk0x61` (`0x43807958`) llama a `0x43b023cc` y va al epílogo `0x43807a30` con `r6=0` (no genera respuesta); `tsk0x45` traduce `0x3024 → tipo 0x8102`; `0x3024` no está en el grupo 0 de la tabla de 271 descritores (está en grupos `0x52/0x53/0x54/0x5d`). Clip generado en `PRIVATE/M4ROOT/CLIP/C0001.MP4` vía `sd_emu.py` (50 KB, estructura MP4/XAVC S `ftyp`+`mdat`, no es stream real del encoder). Desbloquea VFR-F3, DVR-F3, TCUB-F3, G70-HD120 y Loop Recording. Criterio de cierre: `0x3024` respondido de forma legítima y clip real de vídeo en `PRIVATE/M4ROOT/CLIP`.

## LUTs propios — decisión y especificación (26-11-2026)

Petición: continuar la integración, decidir la mejor vía, si el 5×9×9 se puede mejorar y qué debe cumplir un LUT para subirlo a la cámara.
Informe: [G114](gui/g114-lut-propios-especificacion.md); validador `scripts/lut/cube_spec.py`; medidas de los 75 `.cube` del usuario en
`lut-eval/informe.md` (fuera del repo).

- **Mejor vía:** paquete `.LUT` precalculado en el PC (tabla 5×9×9 ajustada en ΔE + curva T opcional) → SD → hilo `lutsd` → blob de
  Backup `0x150005` → ganchos de `av-cam`. Cero coste por fotograma y afecta a foto, vídeo y vista en vivo. El `.cube` en la SD queda
  como respaldo (la cámara remuestrea por nodo y peor); `lutjpg` (`.cube` completo, 2…129³) es la vía exacta solo para foto.
- **Rejilla:** no se puede ampliar. El generador recorre 9×9×5 fijos, la copia es de `0x654` B y ningún registro codifica la rejilla;
  el mismo bloque está en A7S/A6300. Matiz de auditoría: con el modelo de bancos, 8³ cabría exacto, pero no lo dirige ningún registro.
- **Mejoras reales del 5×9×9:** curva 1D T tras la gamma (0,79→0,19 ΔE en película sintética; elegir T sí/no por LUT), ajuste en ΔE2000
  (ya por defecto), modelo de interpolación real (LUT-INT-1, cámara) y paquete precalculado. M no aporta; Color Depth/LutMode no dan geometría.
- **Especificación `.cube`:** 3D, 33³ recomendado (2…129 aceptado; `.cube` en cámara ≤64³), dominio 0…1, valores dentro, sin 1D ni
  `LUT_3D_INPUT_RANGE`, entrada Rec.709/sRGB de pantalla (no V-Log), líneas ≤95 caracteres. En la SD: `LUT/LUT1.LUT`…`LUT6.LUT` (1080 B,
  v1) o `LUT1.cube`…`LUT6.cube`.
- **Medido:** de 75 `.cube`, solo las 6 de `luts/peliculas` son aptas para el hardware (0,22–0,67 ΔE medio; 0–28 nodos recortados). Las
  69 de `sosang/` son de una Panasonic S1II (TITLE `S1II Standard - NNNNVLOG`): salen planas y recortan 31–384/405 nodos; las 29 `vlog`
  esperan V-Log y no aplican. Pack: portra400, pro400h, gold200, ektachrome_e100, kodachrome64, velvia50.
- **Bloqueo grave (ZONA-1), resuelto offline en G116:** la cueva/tablas históricas estaban dentro de la tabla T1 de estabilización y de las
  BOKS del YC de captura (G107); el CFW 3.86 instalado las lleva ahí. `LUT-C` se cierra en estático: cueva, máquina de estados y curva viven
  ahora en la cola libre del hueco G18 (`ZONA_L18` `0x43FB8800…0x43FB8EE0`, `ZONA_T18` desde `0x43FB8360`) y **las tablas ya no van en el
  `.dat`**: salen del blob de la SD (`.cube` o `.LUT`). `scripts/lut/zonas.py` verifica que esas zonas no tienen referencias (y encuentra las
  de T1/BOKS como control positivo). Sin tarjeta el ajuste queda en fábrica. LUT-SD-2/LUT-T-2 quedan como pruebas de cámara con un build
  nuevo: **no usar LUT con el CFW 3.86 instalado**. Nada del pipeline se ha probado en cámara: todos los ΔE son del modelo del PC.

## App web y cierre estático de la LUT (G116, 26-11-2026)

Informe: [G116](gui/g116-lut-solo-sd-y-app-web.md).

- **App**: `site/lut/` (GitHub Pages). Importa `.cube` 2³…64³, replica el muestreo del firmware (`lutsd.c`), descarga `LUT1.LUT`…`LUT6.LUT`
  (paquete v1 `A6LT` + CRC32) y previsualiza la foto del usuario con la cadena del proyecto. El `.LUT` que genera es **byte a byte** el del
  ARM (comprobado con Node frente a `lut_sd_userland.referencia` en 2³, 5³ y 33³).
- **Qué no es**: demosaico, NR y gamma propia del JPEG no se modelan; la previsualización es el modelo del PC, no una medida en cámara.
- **Cierre**: `LUT-C` cerrado en estático; `LUT-T-1` ya no está bloqueado (curva por ranura desde el blob); `LUT-INT-2` cerrado con el modelo
  conservador «ambos»; siguen abiertos `LUT-A` (M), `LUT-OPT-1` (necesita fotos), `LUT-DE-1` (métrica de ΔE, no cambia bytes), `LUT-2C-1`
  (segunda curva de 512 puntos) y las pruebas de cámara `LUT-SD-2`/`LUT-T-2`.

## WBI del CFW 4.11 — arranque BIS (28-11-2026)

El 4.11 conserva el menú del 4.10, instala el bloque `invl` en `nflasha5` y restaura los cuatro bytes de `im.elf` de Sony.
El escritor del actualizador y su verificador de CRC usan el tamaño declarado del miembro. Loader3 toma la ruta fría en modo 12
si encuentra `invl`, Backup `0x510027` distinto de cero y la comprobación del PMIC a cero. El auditor pasa con la foto de Sony y
rechaza la del 4.10 por POWER_ON anterior a OFF_BY_BIS, SD activa y modo fotografiado 1 en lugar de 12. La WBI del 4.10 guarda `stat=0/imgmode=1/opmode=0/resmode=0/state=0`; la de Sony `2/3/0/2/2`. El volcado del 4.10 y `20261128-paso0-prof` solo difieren en 5 B (`prof`→`WBI1` y vector `0xa4`→`0xbc`): es la foto del paso 0 con la cabecera promovida, no del peldaño OPTSSBI. ViewSnapShotBoot solicita el apagado BIS vía ModelRoot; su inicializador registra `@M001` en `EventFilter` y llama a `AttachModelPrepareAndTreeComp("@M0DC", 2)` (no es un evento); `ProductAction` despacha al slot `+0xF0`. Queda aislar cuál de los dos eventos dispara la acción 4, el sellado y la aparición
del menú con el 4.11 en cámara. [Paquete, evidencia y criterio de cierre](../reports/film-pb-1-cfw411-bis-20261128.md).

## Reproducción AVC y mapa DMM (28-11-2026)

El mapa de 2013 de `/setting/DmmConfig.bin` asigna `0x70800` bytes a cada instancia
de `0x92045`. Zima comprueba un mínimo de `0xAF000`, que el mapa de Sony de 2014 sí
asigna. El parche recupera los dos tamaños y el de sus siete padres. El recorrido
nativo de apertura acepta el tamaño corregido en PC. Falta verificar Play y el estado
de las reservas activas en cámara. [Informe](../reports/film-pb-1-video-dmm-20261128.md).

## Repos externos auditados (28-11-2026)

Siete repos clonados y auditados; informe [E26-R90](capture/e26-r90-repos-externos.md), evidencia en
`reports/evidence/e26-r90-repos-externos/`. No se copia código: GPL, sin licencia o NC según el repo.

- **Gamma/matriz ISP confirmadas en hardware (externo) y en nuestros bytes:** voxivoid verificó en una A6000 3.21 la
  gamma `0xF3215300` (96 × u32), la matriz `0xF321550C` (3×3 s16 Q10) y sus escritores `0x43b67414`/`0x43b675e0`.
  G92 tenía la rejilla de 96 nodos como inferida; ahora hay una verificación externa independiente. En nuestro
  `av-cam.bin` (MD5 `ef2e3003…`) se confirmó el destino `+0x15300`/`+0x1550c`, el tamaño 0x180 B, las 9 hojas de la
  matriz y los 7 llamadores del envoltorio gamma (`tests/test_e26_r90_isp_ext.py`). La tabla gamma es SRAM de
  ejecución, no está en el binario; no se escribió nada.
- **API PMCA `CameraEx` presente en la 3.21:** `sony.cameraex.odex`/`libcameraex_jni.so` exponen
  `createGammaTable`, `setExtendedGammaTable`, `setRGBMatrix`, `setPictureEffectGammaForceOff` y WB LB/CC.
  Es una vía de app (JPEG/vista en vivo, no RAW) para probar looks sin CFW; no se ha ejecutado en nuestra cámara.
- **Inyección RAM en `im.elf` portable:** `__libc_dlopen_mode` está en `0xc37cd` (Thumb `0xc37cc`) en la libc
  2.11.2 del A6000 3.21, el mismo offset que usa `Oein/a5000-cfw`; `im.elf` importa `dlopen@GLIBC_2.4`. Es una
  vía para módulos RAM-only sin tocar `/usr`/WBI, pendiente de prototipo y de comprobar el `event0`.
- **DFE/REGULUS:** `RafalB82/sony-a6000-re` aporta 83 nombres y el mapa de bloques del `dfe.bin`
  (`fc4e314d…`), justo lo que G32-B dejaba sin analizar. Verificado en nuestro binario: carga en `0x01000000`,
  ZPD/SSG/DFECAM0–5/DFELINK y búfer `0x0102D000`; los 83 nombres se aplicaron en Ghidra (83/83, 0 ausentes) y la
  copia embebida en `av-cam.bin` `0xA67F00` es idéntica al `dfe.bin` suelto. Regresión `tests/test_e26_r90_dfe.py`.
- **Arnés completo:** `a6k-emulator` compila en Linux, provisiona con nuestro volcado y captura un JPEG 6000×4000
  con Exif (stage 2 + UI + captura). `bionz-x-research` compila QEMU 11.1.3, arranca con NAND sintética sin volcado
  hasta pantalla de disparo + MENÚ, **reproduce una foto de la SD** (log `JPEG decode 6000x4000`, correlación 0,923)
  y pasa 2947 tests (HEAD `0e71269`, con el corpus `avcam-map` A6400). No se copia su código (GPL); se usan como
  herramientas externas. Falta validar un CFW/WBI concreto y la coherencia de `/usr`.

**R91 (29-11-2026, revisión documental):** la segunda lectura separa lo nuevo de lo duplicado
([informe](capture/e26-r91-comparativa-informes-externos.md)). Lo accionable: (a) el ISP de
voxivoid localiza una etapa de croma `0x156ac/0x156b0/0x156bc/0x156c0` (setter `0x43b69312`) y nitidez
`0x15c14/18` (setter `0x43b68c88`) que G23/G92 no modelan; G23 remite la saturación al mensaje
de colorimetría, así que hay que separar la etapa global de Creative Style del Color Depth por
tono antes de cambiar el modelo (`E26-R91-ISP-SAT`); (b) el mod Ricoh detalla el contrato
`CameraEx` (gamma 1024, matriz Q10, WB LB/CC, `GammaTable.release()` y fallback), útil para
`E26-R90-PMCA-API`; (c) a6k documenta el handshake CAIF, las longitudes de mensaje que corrompen
el pool y las unidades DFE/PRE/PPU/ZMA/ZIMA, la mejor guía para `E26-R90-EMU-FULL`; (d) el
`avcam-map` de bionz es A6400 y solo aporta método (comandos, tareas/IRQ, traducción entre
builds), no direcciones. Darwin/EFCS/recuperación y DFE son duplicados o ya están incorporados.
El catálogo `sabin/scenario` (44 programas DSP, 35 `.so`, `scenario.elf`) y el DFE 2015 de la
A6300 (mismo chip, MMU y 5 bloques extra) quedan como ideas de módulo/experimento, no adoptadas:
el swap DFE exige autorización y un A/B previo de qué copia arranca.

## Composición de Film y NR (03-12-2026)

La rama de NR sobrescribe diez bytes de código de Film si se aplica después. [Medición y criterios de prueba](../reports/camara-auditoria-funciones-20261203.md).

## ΔE predicho de los looks de Film (08-12-2026)

La foto real frente a la referencia es **la receta nativa sumada en cuadratura a la cadena** del núcleo: sobre los 38 looks del
01-12-2026, ΔE(foto,ref)² ≈ ΔE(foto,LUT)² + ΔE(LUT,ref)² con RMS 0,40 y r 0,95. La receta neutra de G119 **ya va en el paquete
4.34** (bytes: `viewUnified2.so`, offset `0x7D7FA0`, 41 filas iguales a `film_userland.receta_gui(orden())`), y con ella el ΔE
predicho baja de **8,09 a 5,54** de media en los 38/38 looks (peor caso 15,9 → 7,1). El residuo (4,3–7,3) es un **sesgo común**
(b\* de intercepto −1,92; C\* −3,0) que ningún término de la receta explica (deja-uno-fuera ≈ desviación típica) y que no se
distingue de un sesgo del adaptador: **NO_VERIFICADO**, no se toca `looks.npz`. El orden curva → LUT es load-bearing (invertirlo
cuesta 2,77 ΔE) y la rejilla 5×9×9 no es el límite (0,43–0,75 ΔE; 9,2 % de nodos al tope).
[Informe](../reports/film-looks-vs-referencia-20261208.md) · `scripts/lut/film_medida.py` · `tests/lut/test_film_medida.py`.

## La AE en la máquina completa (09-12-2026)

`0x437B061C` (el par Tv/Sv de la AE) **corre una vez por foto**: 0 visitas en 90 s de vista en vivo, 0
con medio disparo y 1 por disparo, medido con gdb sobre la NAND sellada 4.34 y la palanca `202`
(`build/emu434/aev1/`). Que no corra en vista en vivo **no es un fallo del modelo**: es cómo la llama el
firmware. Con la rejilla del OPD llena de la escena (verificada) el par sale en el extremo lento
(`Tv 64 s`, `ISO ≈100`) y no cambia con Min.SS, así que **el modelo no le entrega luz a la AE**: la
escena llega a la pantalla y a la rejilla, no al estado de la AE (D-43d de `DIVERGENCIAS.md`).
Informe: `reports/ae-medida-escena-emulador-20261209-b.md`.

**El tope de ≈1 s está localizado (09-12-2026, sesión E):** la decisión termina en
`r7 = max(r7,[AE+0x38])` y `r7 = max(r7,min(r6,[AE+0x3A]))` con `sl = *(0x43EAE26C)`; en el invitado
`+0x38`=0x0A00, `+0x3A`=**0x1015** (≈1/1,06 s) y el Tv del tramo de la línea de programa
`[arg3+0x1C]`=0x1095. Con la palanca **205** (`qom-set /machine ae-fijo N`, `ae-escena RUTA`,
`medida-ae-techo`) el presupuesto `0x0A00` sale `0x0A00` (**pendiente 1: no es la escala `k`**) y
`0x1775` sale `0x1015`; sirviendo el techo `0x1C00`, `0x1400` y `0x1500` dan los dos `0x1095`. La
ventana del 204 servía `+0x1C` de `0x43F79F94`, que **no** es el objeto de la AE. Falta la lectura de
esos cuatro campos en la cámara (D-43m, `AE-EMU-TOPE`). Informe:
`reports/ae-tope-y-palancas-20261209.md`.

## El eje ISO de la AE, cerrado en bytes (13-12-2026)

**El `Sv` del par no está donde se creía.** `0x437B061C` escribe `out[0] = Tv`, **`out[1] = 0` siempre**
(`0x437B07DC  movs r2,#0` → `0x437B07E4  strh r2,[r0,#2]`), `out[2] = 0x1000 − Sv` y `out[3] = Sv`; el
llamador los deja en `[0x43EA5B4C+0x74]`, `[+0x76]`, `[+0xEC]` y `[+0xDE]` (`0x4383FF9E`/`B6`/`BA`/`C0`). El
«el modelo deja `Sv = 0`» del 09-12 era `+0x76`, un campo constante del firmware: **no era un fallo del
modelo**. El ISO del par es `100 · 2^(out[2]/256)`.

**El ISO de `av-cam` es un código de índice, no un Backup.** Tabla `0x43BC48E0` (45 `u32`; `0x0B` = 100,
**`0x23` = 25 600** en `0x43BC496C` = `00 64 00 00`), indexada **sólo** por el escritor de EXIF
(`0x437B4048  ldr.w r6,[r3,r0,lsl #2]`, base `0x437B404A + 0x410896`); el código vivo está en el global
`0x44000418` (`0x0B` en la imagen) y lo convierte `0x43B074E4` con `Sv = ((0x3B − código) << 8)/3`. La
decisión recibe un ISO fijo por `[0x43EA6AD4+0x31]`/`[+0x0C]`, y su ventana de ISO es `[0x801,0x1800]`
(⇒ ISO ≤ 25 530).

**Medido con el modelo (parche 210, `iso-codigo`, apagado por omisión):** 12 puntos en A — ISO AUTO y
25 600 × `Vel. mín. A` Off/1-125/1-1000 × clara/tenue — dan **12/12** el par que predicen los bytes
(`max(L,Tv)` con el ISO de relleno): `tenue 1/125` = `0x16F7` con +6,33 EV de ISO (8 034) y `Ev100` de la
escena; ISO fijo 25 600 = `Sv 0x801` (25 530). Con la cueva de la 4.34, `tenue 1/1000` suelta el suelo
(E2); con la 4.35 lo mantiene y subexpone 1,33 EV (2 puntos medidos). Informe:
`reports/ae-eje-iso-20261213.md` · DIVERGENCIAS D-43aw · filas 10 y 11 de la matriz · `AE-EMU-ISO`.

## El autodisparador en la máquina completa: el ajuste no basta (13-12-2026, medido)

**La cadena está en bytes, el emulador no la arma, y ya no es por el ajuste ni por la lectura del Backup
(14-12-2026).** Medido después: la copia de RAM de `0x82EC0000` es **byte a byte** `/setting/Backup.bin` a los
2,39-2,51 s del arranque en frío (0 diferencias en 852 647 B, `ck == suma` `0x0575562e`; la deja Loader3, o sea
`stage 1`/`a6kcopy -backup`) y no la pisa la WBI (fuera de sus 1 033 secciones, en la lista `keep` del descriptor
`A6KW`); el hueco de D-43az era la **reanudación caliente**, que salta `stage 1` — y el parche `211` lo cubre con
`-M ...,backup-carga=RUTA` (copia en cada encendido; medido: copia a los 0,8 s, `probe/q4`) además de permitir
escribir ajustes de 1/2/4/8 B (`0x010708FF` mide 4: D-43bb). Con el ajuste puesto en la copia y seis ventanas
(`build/emu435/autodisp/r1`, pantalla a los 57,6 s): puerta 8 búsquedas, `0x67DD3A` 5, `0x67DE2A` 0, `0x66DE44` 0,
tick 0, 1 JPEG a los 2,0 s, `tramas_1d` 0. **El corte es de ejecución**: las dos funciones que escriben
`[+0x19c]` tienen un único llamante directo (`0x688684` ← `0x68b608`; `0x6899dc` ← `0x68a114`) y **ninguna está
en el `tbh` de `0x69C608`**; en `r1` la ventana de `0x688684` se armó en otra copia que la que pulsa (tres bases),
así que su cero sigue `NO_VERIFICADO`. Falta la traza de la cámara de `0x688684`/`[+0x19c]` al pulsar. Antes de
esto, lo medido el 13-12: Con
`qom-set /machine backup 107010E=00` (copia de RAM del Backup que el invitado lee, parche `181`) y la lectura de
vuelta en `00` antes y después del pulso, un pulso de `S2` sigue dando `S2REQ` 1, `EXP_READY` 1 y **1 JPEG a los
2,0 s**. Palanca `207` en el mismo arranque: la puerta `0x67DBF0` hace **8 búsquedas** y la **rama del modo 2**
`0x67DD3A` **5**, las dos a los **61 398 ms**, en la misma página (`pa` `0x88EA1BF0`/`0x88EA1D3A`) y con una sola
base de módulo (`0x05A07000`); el **armado** `0x67DE2A` **0**; `0x66DE44` («TIMER START») y `0x67E2F6` (los dos
`bl 0x67b4b0` del tick) **0**; `tramas_1d` **0** también con Focus Bracket ×3 y paso Grueso. Con los bytes de
`0x67DD36` (`cmp r3,#2`) y `0x67DD38` (`bne`) eso solo cuadra con **`[+0x19c] == 2`**: el `cmp` no lee el Backup,
lee el campo del objeto, y su único escritor es `pvt_ActionSetSelfTimerModefromBackup` `0x688684`
(`0x68870A str.w r3,[r4,#0x19c]`), que no se ha medido corriendo (0 lecturas, pero en una copia distinta de la
viva → ese cero `NO_VERIFICADO`). **El ajuste en el chip no llega**: `setting_escribe` dejó `/setting/Backup.bin`
con `107010E=00` y `10708FF=000003e8` y releyó `igual: true`, y el invitado siguió leyendo `02` y `00000000`
(D-43az). Efectos laterales medidos: la ventana `207` se arma sobre **copias viejas** de `libObj` cuando el
arranque es en caliente (D-43ax) y `warm-resume=off` no se puede pedir con `-global` ni llega a la UI en 240 s
(D-43ay). Informes `reports/autodisparador-qemu-20261213.md` y `reports/autodisparador-backup-20261214.md`.

**Cerrado el 15-12-2026** ([`reports/autodisparador-campo-19c-20261215.md`](../reports/autodisparador-campo-19c-20261215.md)):
**el `[+0x19c] = 2` lo pone el constructor del objeto** — `0x69CF4C` llama al relleno `0x68C62A` con
`r0 = objeto+0x19C` (`0x69CFD2`/`0x69CFD6`) y el relleno hace `movs r2,#2` (`0x68C62C`) + `str r2,[r0]`
(`0x68C632`); la pulsación solo **lee** el campo (`0x67DD32`). Del bloque de 0x29 B hay doce escrituras en ocho funciones y solo
dos escriben un ajuste: `0x68870A` (acción **`0x31`** → `0x68B4BC` → `0x68B608` → `0x688684`) y `0x689AAC`
(acción **`0x2a`** → `0x689F44` → `0x68A114` → `0x6899DC`), resueltas en la tabla `0x69C618` del despachador
`0x69C608`. Medido en `build/emu435/autodisp/m3` (seis ventanas **con el prólogo comprobado**, sin escrituras
del arnés, dos pulsos): puerta 16 búsquedas, y armado/`0x68B4BC`/`0x68870A`/`0x689AAC` **0**; el bloque de
estado conserva los valores del constructor (modo 2, intervalo 0) en tres lecturas y una copia estable
(`0x843CD62C`). El Backup **real** del chip dice `107010E = 02`: con ese valor las dos ramas posibles dan 2, así
que la rama directa medida es la correcta, y el `00` del 13-12 era una escritura del arnés que el invitado pisa
al **guardar su estado** (al pulsar la copia de RAM lee `02`/`00c8b2d3`; D-43bc, y con eso queda explicado el `02`
de `EMU-BACKUP-ORIGEN`). D-43ax, premisa corregida: no hay «copias viejas» sino una copia física por página.
· fila 15 de la matriz ⇒ **`EXPLICADO`** (`ejecución`) · PENDIENTES `EMU-FID-AUTODISPARADOR` **cerrado**;
queda solo el dato de ejecución de la cámara (orden de solo lectura §6 del informe) y la serie de 10 s en QEMU
como `NO_VERIFICADO`.

## Focus Bracket y `libObj` en la máquina completa (09-12-2026, sesión H)

**La propiedad `0x109` (`PARAMID_STS_SPINAL`) no puede valer 1 en el disparo.** Los cinco sitios que la
escriben en `libScalarDaemon.so` (`0xE35F4`, `0xE3636`, `0xE3676`, `0xE36FE` = `captureStart`, `0xF2348`)
lo hacen con **0**, y `captureStart` emite `issueEvent(3,7)` inmediatamente después; los otros cuatro
sitios son lectores o `cmp` de despacho. El barrido de bytes del `/usr` (375 `movw #0x109`) **no tiene
ningún productor de 1**. La lectura «`0x109` = 1, línea `0x174`» del informe del 4.32 y su «la orden
`0x750a` viene de otra biblioteca» quedan **superadas**: `movw #0x750a` sólo existe en `libObj` y el
emisor es `0x67B4B0`.

**`libObj` sí es observable con el gdbstub, pero la imagen no es lineal.** En el mismo attach, el prólogo
de `pvt_ActionExeCaptureStart` (`0x67DBF0`) está en PA `0x88448BF0` → VA `0x48448BF0` (base
`0x47DCB000`) y la cueva de la serie (`0x264ED8`) en PA `0x8962FED8` → VA `0x4962FED8` (base
`0x493CB000`); con la base del texto, la cueva caería en `0x4802FED8`, que es rodata. La base
`0x5A84000` de los informes anteriores no existe, y **la rama relativa del parche no alcanza la cueva
en esta imagen** (D-43v). Sonda y pruebas: `scripts/emu_pruebas/libobj_sonda.py`, `tests/emu/test_libobj_sonda.py`
(D-43f, `ACOTADA`).

**El pulso hace la foto sin pasar por `pvt_ActionExeCaptureStart`:** cuatro capturas con JPEG y cero
impactos en la entrada, la lectura de `0x109`, los sitios `0x67DD50/58`, el emisor y el CMP de captura,
en las dos bases (D-43u, `ABIERTA`; falta el control positivo `0x437B061C` en la misma corrida).

**«Una toma por arranque» era el ahorro de energía, no la captura:** sin teclas el invitado suspende a
los ~94 s (`Suspending console(s)`) y apaga a los ~118 s (`sub-micro power off (factor 8, warm)`), y
**no vuelve** con `s` ni con `o`. Con un latido de medio disparo cada 22 s, **cuatro pulsos = cuatro
JPEG en un arranque** (`DSC03046…03050`). D-43q pasa a `ACOTADA` con la causa corregida y la
suspensión sin vuelta queda como D-43t (`ABIERTA`). Un `spc` de 200–400 ms disparó 1 de 3 veces y con 1500 ms 4 de 4: conviene el pulso largo y comprobar el contador de la SD.
Informe: `reports/focus-bracket-serie-emu-20261209.md`.

## Focus Bracket, 12-12-2026 (sesión J): la puerta ya no es el bloqueo; el primer arranque sí

**`0x109` cerrada y sin divergencia.** El barrido de `movw #0x109` en **todo** el firmware extraído da 981
coincidencias (`scripts/g57/propiedad_109.py --todo`, `tests/g57/test_focus_bracket_109.py`) y ninguna escribe 1:
los cinco publicadores siguen escribiendo 0 y `captureStart` pone `0x109 = 0` justo antes de `issueEvent(3,7)`.
La puerta `pvt_ActionExeCaptureStart` exige **0** para disparar (Unicorn sobre sus bytes), así que el modelo no
tiene nada que corregir: la lectura «1» era el mapeo plano del `gdbstub` (D-43w). Queda `NO_VERIFICADO` el valor
en la cámara: **no hay ningún volcado** de la `ParameterStorage` de ScalarDaemon en `analysis/camera-dumps/`.

**D-43x corregida midiendo.** El aviso de primera vez sale a los **16,8 s** y las teclas **sí** responden: el
asistente se recorre entero en 10 pulsaciones (`build/emu435/nav{,2}/nav.json`) y termina en el aviso de
PlayMemories; al cerrarlo, la pantalla queda **negra con el userland vivo** (`[HLMNG]getWidgetList() err:3`) y la
palanca `o` solo la enciende un instante. `Sesion.apaga()` no ve el `sub-micro power off` en ese estado.

**La vía de sellar encima de una NAND usada está bloqueada (D-43y):** `completa.py setting` no reconoce el volumen
`/setting` de las NAND selladas («init :: non DOS media», 4.34 y 4.35), así que `escalera --usb --dump` no puede
inyectar `/setting/updater/mode`. **Y el objetivo del modelo necesita `lens=ekit` (D-43z):** sin la propiedad no
hay bus cuerpo→objetivo ni trama `0x1D` posible; con ella la traza `a6k_lens_frame` sale (12 tramas de arranque).

Arnés listo para la medida pendiente: `scripts/g57/serie_435.py` (asistente → pantalla de disparo → ajustes
leídos de vuelta → `spc` de 1500 ms con latido → JPEG por contenido → celda de la cueva por firma y por patrón).
Informe: `reports/cfw-432-emulador-20261208.md` § Focus Bracket.

## Auditoría final de la matriz de fidelidad y su corrección (auditoría 15-12-2026; corrección 10-12-2026, reloj de la máquina)

**La matriz de 20 filas no se sostenía como prueba: 0 `DIFIERE` (medido), pero 5 filas fallaban por la evidencia que
citan. Corregida el 10-12-2026, ninguna fila afirma ya algo que su artefacto no diga.**
La auditoría independiente repitió las medidas: ack `(0x3100,0x753F)` `ok` (`id 0x1200F017`, caso 22), ISO por índice
(`0x43BC496C` = `00 64 00 00` = 25 600), tope de Tv (`0x4354468A`/`0x4354468E` y el `bhi` de `0x4354469A`), §5 en bytes
del `upm.ko` (`0x92015A`/`0x920168`/`0x920150`) y la cadena del autodisparador **76/76**.
**Fila por fila:** la 1 citaba dos rutas que no existen en esta rama (`tests/emu/test_arranque_frio.py` y el dump
`20261130-420-instalacion`) y afirmaba que la cadena de la cámara no trae `add_off_factor: 0x1d`, cuando **sí** lo trae
(`analysis/camera-dumps/20261130-419-reflash/lectura/0001-203730/bt.txt:334-335`, = `OFF_BY_CEC_STB` + `SUS_ERROR`, en una
reanudación y no modelado por el emulador); el frío se prueba con `analysis/camera-dumps/20261128-409-memclr/klog.txt:182`
(cámara) y `reports/evidence/desqueeze-auto-20261204/frio-klog.txt:355` (emulador), y **no hay prueba automática de frío**
(`tests/emu/` no la tiene). La 6 atribuía el handshake CAIF a `docs/capture-pipeline.md`, que no nombra `S2REQ`: la fuente
real es `docs/capture/e26-r91-comparativa-informes-externos.md:86-89` y la medida `build/emu435/serie-usb2/vm/qemu.log:81-94`.
Las filas 13 y 14 citaban `build/emu435/serie435q` y `build/emu435/ack753f-e`, que dan `n_jpegs 0`/`s2req 0`: valen
`build/emu435/palanca2/serie.json` (`s2req 1`, 1 JPEG, puerta armada, `0x107020E=01`) y el bloque `focus` del humo. La 19
(`NO_VERIFICADO` por la carga USB) no tenía orden de solo lectura: ahora está en `pedido-datos` §8. §1 del pedido pide el
dato que la 14 declara que falta: los **62 ids** de la `ParamList`, cuál es el primero ausente y el contador de impactos en
`0x69A204`/`0x691A10`/`0x6922A8`. Ocho filas (3, 7, 8, 9, 12, 18, 19, 20) no citaban ninguna ruta de la medida del
emulador: las citan. Las cifras que dependían de la corrida se dan como tales (fila 12: 11 estados en el barrido y 2 en el
humo; lo fijo es «ningún `P`»), la duración de la instalación se cita donde está (1361,3 s en
`reports/emu435-e1-corte-instalacion-20261209.md:53`; el `instala.jsonl` abarca 1657 s) y la fila 18 pierde la mitad «la
hora se pierde al cambiar de CFW», que no tenía artefacto.
**El CFW 4.35** (`1aafcfbf…`, `.dat` = `.tar`, instalación `usb: true`/`sellado: true` en `build/emu435/{usb2,ruta109c}/instala.json`)
verifica **40/40 sin falsas y `reconstruye.distintos: []`** solo con `--funciones film,exfine,fb,minss,nr,pp --reconstruye --dat`
(lo que usa `build/cfw435/build435.py`); con la invocación corta da `avcam.bytes_en_el_paquete: false` y `fb 158` porque el
paquete lleva Min.SS (`0x437B0754` = `07 f0 b4 df`) y la reconstrucción por omisión no lo aplica. Los tres arreglos (Min.SS
sin guardián del eje ISO, puerta `0x67DC7E`, base de la cueva) tienen regresión y **la prueba se pone roja al revertirlos**
(`/tmp/a6000-revert`). Humo: 5 bloques en verde **3/3**, `ok: true` y `fallo_en: []`. Las fechas de los informes 12..15-12-2026
van por delante del reloj (`2026-12-10`); se conservan los nombres y se marcan. Informes
[auditoría-final-fidelidad-20261215](../reports/auditoria-final-fidelidad-20261215.md) y
[corrección-matriz-fidelidad-20261210](../reports/correccion-matriz-fidelidad-20261210.md) · PENDIENTES `AUD-FID-MATRIZ`
(corregida) y `CFW-435-VERIFICA-FLAGS`.
## Fidelidad del emulador de máquina completa (05-12-2026)

Primera auditoría por subsistema del emulador (`docs/reports/emu-fidelidad.md`): de once subsistemas
ninguno está completo, ocho son parciales y dos (sensor/ISP y vídeo) siguen en manos del anfitrión, así
que hoy **solo** predicen la cámara el arranque y el sellado de la WBI, el Backup/NVRAM, la trama del
bus de objetivo y el formato/particionado de la NAND.

**El `devinfo` NAND queda cerrado en bytes.** Los 13 u32 que el bootloader deja en `SRAM+0x3F00` para
`lld.ko` son los de la cámara `0,0xc0000c00,6,1,0x1000,0x56,5,0x186a0,1,0,0,0,1`, leídos en la WBI
genuina 4.11 (`analysis/camera-dumps/20261128-411-wbi1`, PA `0x4cff9f40` = `lld.ko .bss+0x9f40`) y
ausentes en cualquier otra sección del volcado. El parche `112` (que los revertía a los valores del
emulador atribuyéndolos a esa misma WBI) se retira: su justificación era falsa. También era falsa la
del `111` («la palabra 4 contradecía la página de 4096 B»): la palabra 4 es la cota de bloques por die.
`tests/emu/test_devinfo_camara.py` lo vigila.

**El «frío se atasca antes de init» no es divergencia del modelo.** Con una NAND de fábrica, el
invitado reanuda el WBI, corre ~13 s y se suspende con `add_off_factor: 0x13` → `0x1d` →
`SUS_ERROR` → factor 29: la **misma** cadena que la cámara real hizo con el CFW 4.20
(`analysis/camera-dumps/20261130-420-instalacion/lectura/0001-211628/bt.txt`, CAM-418). Lo que falla
es el **estado de partida** (batería/térmico heredados), así que ninguna prueba que empiece en frío con
esa NAND vale como evidencia; hace falta una NAND sellada o un estado con la batería inyectada.
Sí son divergencias reales de ese arranque las líneas `L:` de Loader3 (`KEY_L#21 RMEM#FFFFFFFF
R_REQ#1` frente a `KEY_L#801 RMEM#0 R_REQ#0`, y la versión de PMIC `00.70/00.120` frente a
`00.46/00.78`), ya anotadas como EMU-FID-L3-LINEA. Registro completo:
[`docs/emu/DIVERGENCIAS.md`](emu/DIVERGENCIAS.md).

## Cambio de conclusión: el oops de `liro-kliro_99` es una división por cero (08-12-2026)

La ficha EMU-FID-LIRO-OOPS se abrió preguntando «qué registro del modelo deja a NULL el puntero del
`strb` de `0x43a3aa5a`». **La pregunta estaba mal planteada**: en ese `PC` el invitado ejecuta
`movs r3,#0` / `strb r3,[r3]`, así que el cero **lo pone él** — es la rutina de pánico de Sony (los
mismos 30 bytes en el `av-cam` de A6000, A7S y A6300) y sólo se alcanza por las rutas de **`0/0`** de
`__aeabi_uidiv`/`__aeabi_idiv` (con divisor 0 y dividendo ≠ 0 el helper devuelve −1 y no mata). El
registro que divide está a cero porque viene así del **bloque que LIRO restaura de su copia cálida**
(`cp_backup c2fff000 size:1416487 (43f430d9-4409ce00)`): un *watchpoint* de escritura sobre él salta una
sola vez en toda la bota, en ese `memcpy` del núcleo. No hay dispositivo del modelo implicado, así que
**el vigilante sigue siendo fiel** (D-37) y lo que queda abierto es el contenido del WBI →
`EMU-FID-LIRO-WBI`. Medido: 16 arranques, 8 reinicios, 6 oops y **los 6 son la trampa**; 14 con foto.
Detalle y direcciones en `docs/reports/emu-fidelidad.md` §17.17.

**Con la pila hasta `190`, la aceptación completa sobre el perfil «cámara en uso» no tiene rojos**
(08-12-2026, §17.18): 15 pasos en verde y **sólo** los dos bloqueos conocidos (`arranque_frio`, opt-in sin
`A6000_FRIO`/`A6000_NAND`; `funcion_pp`, el ISP emulado no aplica el Picture Profile, D-08). `verifica` mide
en esta ruta (**36 comprobaciones, `todo_ok`**, base 3.80 rehecha del 3.38, juego de funciones del
`container.json`) y `foto` deja `DSC03046.JPG` de 6000×4000 con la cola a ceros. Las tres corridas seguidas
de `tests/emu/test_tiempos_camara.py` dan **18,1 / 16,1 / 24,6 s** a la pantalla de disparo y **3,2 s** de
foto (cotas 60 s y 4,0 s: no se tocan). Lo que queda como límite es de antes: el oops de LIRO reinicia el
vigilante en **2 de 5** arranques de esta sesión (`EMU-FID-LIRO-OOPS`/D-37), y aun así **0 de 5** sin
pantalla y **5 de 5** con foto. Un `watchdog expired` en el `qemu.log` de una corrida no invalida el paso
—se lee con su log— pero mientras `EMU-FID-LIRO-WBI` siga abierto cualquier paso puede caer en un reinicio
y hay que repetir la corrida entera, no bajar esperas.
## Arnés G22 — cierre de la VM medido (26-11-2026)

Causa del cierre que no terminaba: el drenado de AVQ pagaba 20 M de instrucciones por mensaje
(0,602 s medidos con el av-cam real; 233,7 s con 220 pendientes) y había cuatro esperas sin plazo.
El cierre ahora instrumenta cada fase con segundos y `qsize`, pone tope a todas las esperas
(`guardar` 90 s, QEMU 30 s→SIGKILL, consumidor 8 s, `puente_listo` 8 s, `cierra` 8 s), para el reloj
antes de drenar y no avanza por mensaje; tope agotado ⇒ `cierre: FALLO` y rc 1. `lanzador.parar()`
deja de lanzar `TimeoutExpired`: escala SIGTERM→SIGKILL y devuelve tiempos y código real.
Medido en QEMU (perfiles c1..c5, puerto 8631, un QEMU ajeno vivo): **5/5 con rc=0, cierre 8,0 s
(7,4 s en `guardar`)**, `estado.zst` de 122,8–123,0 MB íntegro, sin QEMU del perfil ni `core`;
ciclo extra por el lanzador con `parar()` sin excepción. Límites: `qsize=0` en los seis cierres (el
drenado con backlog AVQ no se midió en QEMU) y el `-11`/245 no se reprodujo ni se descartó.
El paquete privado publica el código como `artefactos/codigo-harness.patch` (3c26da40..b5dbe1b8) con
su fila en `SHA256SUMS`, base fijada en `MANIFIESTO.md` e instalación limpia verificada (74 pasan,
7 saltan). [Detalle](../docs/gui/g22-cierre-seguro.md).
