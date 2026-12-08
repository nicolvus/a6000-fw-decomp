> **Cierre del 08-12-2026 (9): T-G, segunda tanda — el criterio «tres veces seguidas» NO se cumple, D-38 queda acotada
> a «con un QEMU no pasa» y aparece D-39 (el arranque que no llega a la pantalla).** Repetidas las medidas con el
> anfitrión vigilado antes de cada corrida (`ps -eo comm` filtrado por `qemu` = 0 y la memoria anotada): en **nueve**
> corridas de `A6K_TIEMPOS=1` repartidas en tres tandas, **3 verdes**, **3 sin pantalla y sin disparo**, **1 con pantalla
> y sin JPEG** (D-38) y **2 muertas por el OOM del anfitrión** (swap al 99,6 %, `código -9`; `journalctl -k` nombra el
> PID). La foto, cuando sale, sigue en **3,2-4,0 s**: lo que falla no es el tiempo del disparo. **D-39 (ABIERTA):** las
> tres que no llegan a la pantalla tienen `S2REQ` = **0** y `CAIF` = **0** en su `qemu.log` — la conversación con el
> sub-micro no empieza — frente a `S2REQ` = 2 y pantalla a 18,1 s en un arranque bueno; tres variantes de corte (sin
> reinicio, con 1 reinicio a 8 638 ms, y bucle cargador→reinicio cada ~40 s). **D-38 pasa a ACOTADA:** con **dos QEMU
> 2 de 16** y **con uno 0 de 6** (`runs/d38-1qemu-20261208/medida.json`: seis fotos en 3,2-4,0 s y el mismo `zma0` = 127),
> y de paso queda medido que **una captura negra no prueba un invitado parado**: el sexto arranque no confirmó pantalla
> en 60 s, disparó en 4,0 s y su PC de CPU0 avanzó hasta el reposo del núcleo (`0x40049e9c`). El mecanismo de D-38 y de
> D-39 sigue sin medir. Informe §17.38(i); D-36 con las tres tandas en su evidencia.
>

> **Cierre del 08-12-2026 (8): T-G, el cierre global — 13 de 16 arranques llegan a la pantalla, 8 reinician, 6 toman
> la trampa, la aceptación sigue sin rojos y la primera de las tres corridas de tiempos se cae.** Medida con
> `completa.arranques_perfil(16, runs/cierre-20261208, hilos=2)` sobre copias de `runs/esc184/perfil-camara` y la SD
> de la cámara, pila hasta `202`: **13 de 16 con pantalla de disparo** (mediana 28,8 s; 24,6-50,1), **13 de 16 con
> foto** (mediana 4,0 s; 3,2-4,4), **8 de 16 con reinicio del vigilante** (13 avisos), **7 de 16 con oops** y **6 de 16
> con la trampa `0x43a3aa5a`**; sin pantalla `b9`, `b11` y `b14` (los tres con reinicio). **D-37 sigue abierta** con la
> causa ya medida (la carrera del invitado entre el lector de LIRO y el relleno de av-cam): la cifra de hoy es la misma
> de §17.18 y no se ha maquillado. **Dos modos nuevos, contados:** (1) **2 de 16 pierden el disparo sin caerse**
> (`b10`, `b13`: pantalla puesta con brillo 10,0, tres pulsaciones sin JPEG, `qemu.log` parado en `zma0` y sin
> `JPEG 125 strips`; ni oops ni `watchdog expired`) → **D-38** y fila `EMU-FID-DISPARO-PERDIDO`; (2) la **primera de
> las tres corridas de tiempos se cae** (sin pantalla en 120 s, 17 líneas de `qemu.log`, sin vigilante) y las otras dos
> salen verdes con **20,1/3,6 s** y **18,1/3,2 s**. La **aceptación completa** sobre el perfil «cámara en uso» y el
> paquete 4.28 (`runs/acept-cierre-20261208`) da **15 PASS, 0 FAIL, 2 BLOQ** (`arranque_frio` opt-in y `funcion_pp` por
> D-08), con `ulog` 254, captura de disparo de 18 971 B y brillo 10,0, dos JPEG de 708 710 B con `ffd9` y **0 reinicios**
> en ese arranque. Suite: **361 passed, 20 skipped, 2 failed** antes de regenerar el triaje y **362 passed, 20 skipped, 1 failed**
> después (`extend_triage.py` pone en verde la cita `EMU-428`); el que queda es el `sha256` de `docs/capture/`, que es
> preexistente. `ruff`: **8 avisos preexistentes** (dos de `b7dd10ae`, uno de `9a018391`, uno de `55f557cc` y cuatro
> del `f83aad1f` de ayer). Caché 21,40 → 23,47 GiB y `pgrep qemu-system-arm` = 0.
> Informe §17.38.
>

> **Cierre del 08-12-2026 (7): D-29 / EMU-FID-SEGUNDO-DISPARO — la pantalla negra de después de la foto es el
> autoapagado de la cámara.** Con la pila actual, sobre una copia de `runs/esc184/perfil-camara` y la SD de la
> cámara (`runs/d29-tras-foto-20261208`, capturas cada 5 s), la foto sale en **3,6 s** y la pantalla de disparo
> (45 colores) aguanta de **+5 a +56 s**; a **+61 s** pasa a 973 B / **1 color** / brillo 0 con
> `sub-micro power off (factor 8, warm)` en el `qemu.log` y `Suspending console(s)` en el `klog`: es el
> **autoapagado del invitado** (`OFF_BY_APO1`), no una espera. Las cuatro CPU están `halted` en el reposo del
> núcleo en la pila de gdb —ni MMIO ni IRQ— y el valor es el de la cámara (**APO1 59,7 s**,
> `knowledge/PROGRESS.md:1515`; opción de 1 min en `reports/elf-atlas.json:34584`): **no hay parche** que poner.
> `system_wakeup` la reenciende en ~5 s (`power-on, HOT resume (DDR kept)`).  **Segundo disparo de cierre:** a
> los 5 s de la primera foto, **2,0 s** y `DSC03047.JPG` con sha distinto, cero muestras negras y un solo
> `power-on` (`runs/d29-cierre-20261208`). Instrumento `scripts/emu/mide_segundo_disparo.py`, guardia
> `tests/emu/test_segundo_disparo.py` (`A6K_SEGUNDO_DISPARO=1`), informe §17.30.
>
> **Cierre del 08-12-2026 (6): D-37 / EMU-FID-LIRO-OOPS — el disparador no es el reparto de hilos de TCG.**
> `run.sh` no pasa `-accel`, así que QEMU usa `thread=multi` y `sony-a6000` declara `default_cpus = 4` (cuatro
> hilos del anfitrión para cuatro vCPU).  Ablación medida: **16 arranques del perfil con
> `-accel tcg,thread=single` dan 8 oops y 7 trampas `0x43a3aa5a`, los mismos números que los 16 con `multi`**
> (8 y 7); con la palanca `199` el orden se invierte igual (conversión primero en 5 de 16 y 6 de 16, y **5 de 5**
> y **6 de 6** de esos toman la trampa), así que el orden —no el paralelismo— decide el oops y la carrera es del
> firmware (C-30).  `single` **cuesta**: foto 6,8-10,1 s contra 3,2-4,4 s (cota 4,0 s), 5 de 16 arranques sin
> pantalla en 60 s, y una corrida de `tiempos_arranque` **sin foto**; por eso `multi` sigue siendo el defecto y
> `single` queda como palanca (`completa.accel_tcg`, `tests/emu/test_accel_tcg.py`, sin `-accel` por omisión).
> El límite se documenta con las cifras: `multi` sin palancas, **8 oops y 7 trampas de 16**; el vigilante no se
> toca.  Aceptación completa con **15 PASS, 0 FAIL** y los dos bloqueos conocidos
> (`runs/tcg-aceptacion-20261208`); tiempos del defecto 28,2/46,3 s y 3,2/3,2 s.  Informe §17.29.
>
> **Cierre del 08-12-2026 (5): EMU-FID-LIRO-WBI cerrada — el cero es de la cámara; el oops es una carrera del
> invitado.** Los 16 arranques del perfil con `hilos=2` (palanca **`199`**, apagada por omisión) dejan el bloque
> `X = 0x43f7f5ee` **idéntico y a cero en los 16** en el origen del `memcpy` del `cp_backup` (`PA 0x82FFF000`,
> `+0x3c515`, `sha256 ad7facb2…`) y la página del destino idéntica en los 16; el único cambio del origen son **20 B**
> de sellos de tiempo del `log` del invitado, fuera del bloque → **carga determinista** (el paso (c) no aplica).  El
> cero **no** es del sellado emulado: el `nflasha5` de la cámara (repo principal,
> `analysis/camera-dumps/nand-20261020/dev_nflasha5.bin`, `sha256 fe080cda…`) es byte a byte el del actualizador 3.21
> (`WBI1`+1 164 secciones) y, decodificado con `fwtool`, tiene ese bloque y la página entera a cero, con 80 páginas de
> 4 KiB no cero contra 82 del emulador (51 508 B de diferencia, 0 en el bloque).  Y el oops es una **carrera del
> invitado**: el relleno de parámetros del imager (`FUN_438fb0cc`, `pc=0x438fb0e6`) llega 22-24 ms **después** que la
> primera conversión que divide (`FUN_43b28d88` dentro de `osal_snd_sync_msg`, hilo `liro-kliro_99`); ningún
> dispositivo escribe ese bloque (watchpoint físico).  Cierre sin palancas: **7 reinicios y 8 oops de 16**
> (`runs/liro-wbi-16-limpio-20261208-1305`).  **C-30 pasa a petición firme** (oops de la cámara con su `Code:` y
> tiempos del imager); lo que queda abierto es comparar sección por sección el `nflasha5` que sella el invitado
> (`WBI1`+999, `SSBI Create Completed!`) con el de la cámara.  Informe §17.28 y
> `docs/emu/informe-liro-wbi-20261208.md`.
>
> **Cierre del 08-12-2026 (4): D-37 cerrada con números — el vigilante es fiel y la sección del invitado no tiene
> final.** El parche **`198-vigilante-trabajo-del-invitado`** (último de `orden.txt`, apagado por omisión) cuenta las
> **instrucciones del invitado** (`include/hw/arm/a6k_instr.h` + `accel/tcg/cpu-exec.c`) y el vigilante las anota con
> los ms virtuales, los ms de anfitrión y las lecturas del reloj del SoC. Con `A6K_SIN_CADENA=1` el conteo es **exacto**:
> la sección dura **500,5-500,6 ms** y en ella el invitado ejecuta **21,7-28,7 M de instrucciones** a **43-52 MIPS**, el
> mismo ritmo que el resto del arranque (50,6-52,6 MIPS) → el anfitrión no se para. Con `A6K_WDT_SIN_RESET=1` el invitado
> **no sale de la sección** (ni una alimentación más, anillo parado en el oops, `[3.60 s]`, CPU0 en `0x40051730` con
> CPSR.I=1) y la cámara hace lo mismo con sus oops (`WDT:RSTREQ_STAT=0x0` → `BUG at …wdt.c:182` → `WARMBOOT`, volcados
> cortados a mitad). O sea: **el modelo del vigilante no se toca**; la hipótesis «lo alarga TCG» se rechaza en su premisa
> (el factor 8-12× frente al Cortex-A5 solo cambia cuánto trabajo cabe en los 500 ms) y los reinicios siguen a los oops,
> así que el 0 de 16 depende de **EMU-FID-LIRO-WBI** (dato pedido en **C-30**). `-icount` no arranca esta máquina (el
> monitor deja de responder). Informe §17.27; tests 230 verdes en `tests/emu`.
>
> **Cierre del 08-12-2026 (3): D-08 medida hasta el ISP y D-09 acotada al vídeo.** El Picture Profile **no** va del
> Backup al ISP: `av-cam` lo lee con `0x43817494` (54 propiedades, el selector `0x107031C` en `0x43817724`) y arma
> el mensaje interno `0x4066` de 0x36 B; el que escribe el ISP es `0x4381D4AC` y ninguno de los dos se dispara con
> el byte del Backup. En vivo, cuatro volcados del ISP idénticos con PP1/PP10/Off y la curva de tono sí escrita al
> arrancar; el dial a Movie cambia 102 palabras. El JPEG no puede cambiar además porque el codificador emulado
> pinta desde su propia fuente (barras: `sha256` de píxeles `58e5c175d6a72168` en todas las corridas). No se modela
> el look (una escena, ruido 7,27) y el paso `funcion_pp` informa ahora `isp` y nombra el eslabón. D-09: en Movie el
> invitado entra y reescribe `0xF3015300`, pero falla por trama en `rcct_DistCorrectionV` (142 en 100 s; 0 en P) y
> no graba fichero. Petición a la cámara: **C-28** y **C-29**. Informe §17.26; tests 224 verdes.
>
> **Cierre del 08-12-2026 (7): `-icount` no arranca por la reanudación con la MMU, y la palanca del reloj no
> mueve el oops.** `-icount shift=0`, `shift=3` y `auto` paran el invitado en el mismo sitio y el **monitor sí
> responde** (`info status` 0,3-0,5 ms; `screendump` 4-56 ms, PNG negro de 973 B): la nota vieja («el monitor deja
> de responder») era una inferencia del PNG congelado. CPU0 en modo ABT en el vector de *data abort* `0xffff0010`
> (`b 0xffff0280`) con `sp_abt=0`, `DFSR_S=0x817` (*translation fault* de escritura, `DFAR_S=0`) e `IFSR_S=0x2d`
> (*permission fault*, `IFAR_S=0x80052484`), justo después de que el código de reanudación (`0x400523bc`) vuelva a
> encender la MMU en `0x40052460`; las otras tres CPU se quedan en el reposo de la etapa 1 (`0x8004e738`), los 16
> canales del `cxd4115` leen 0 y no hay ningún `cxd4115_fire` nuevo tras el salto `LD3` → **no hay dispositivo en
> el camino: límite de `-icount` con esta máquina**, no se toca el modelo (`runs/icount-f1-{s0,s3,auto}`,
> `runs/icount-fase1-ref`). La palanca nueva **`200`** (`A6K_RELOJ_DILATA=<factor>`, apagada por omisión, factor 1
> = no se crea nada) escala la base de tiempo del bloque `cxd4115` —reloj, `udelay` y vigilante, con
> `cmp`/IRQ/reinicio sin tocar— solo de la línea `liro resume` a 1 s después de `liro resume complete`; la ventana
> la abre un **gancho de escritura** sobre el klog (el latido de 2 ms se retrasa 607-1 737 ms con dos QEMU y
> abriría tarde). 16 arranques por factor con `hilos=2`: defecto **8 oops / 7 trampas / 7 reinicios**, factor 1
> **6/6/4** (idéntico), 0,5 **6/6/8**, 2 **9/7/13** → con n=16 (horquilla 4-12 de 16) **ningún factor mueve la
> carrera y la hipótesis cae**: D-37 se queda como está (carrera del invitado, modelo sin tocar) y lo que se tacha
> es la vía «límite de TCG demostrado». La palanca no es gratis: los avisos `hwtimer_on: … has caught up expire(…)`
> pasan de mediana 11,5 a 55,5 por klog con factor 2. Informe §17.32 y
> `docs/emu/informe-reloj-reanudacion-20261208.md`; `tests/emu/test_palanca_reloj_dilata.py` (11 verdes).

> **T-B, la otra mitad (medido intercalado, 08-12-2026 noche).** Con la palanca puesta, la ventana del invitado
> `cp_backup`→`liro resume complete` sale **150,2 ms sin palanca · 138,7 con factor 1 · 149,6 con 0,5 · 144,1 con
> 2** (4,5-4,9× los 30,469 ms de la cámara; `runs/tb-inter`, 4 arranques por brazo, 1 QEMU) y `tiempos_arranque`
> pantalla/foto **20,1/4,4 · 18,1/3,2 · 38,7/3,2 · 18,2/4,0 s**. Con **0,5** los tiempos de pared se acercan a
> los 45 s de la cámara sin empeorar el oops (20 arranques por brazo: **10/20 · 10/20 · 7/19 · 10/20**) pero la
> ventana del invitado **no se mueve** y el reloj del invitado se hace más ruidoso → **«el límite de TCG» no queda
> demostrado**: lo que mueve el tramo es la **carga del anfitrión** (el mismo brazo dio mediana 117 y 224 ms en dos
> ventanas del mismo día) y casi todo él es salto del reloj del invitado (mismo ms virtual). La palanca se queda en
> `orden.txt`, **apagada por omisión**. §17.32(c).
>
# Estado actual — léeme primero

> **Cierre del 08-12-2026 (2): D-06/D-10 acotadas y medidas, D-05 con palancas que reproducen el apagado
> térmico, D-07 con palancas y sin observable, D-11 acotada a la vía de inyección y D-04 reverificada.**
> Tres parches nuevos al final de la pila: `195-mmio-inventario` (trampa de 512 parejas, regfile de 4096 y
> `A6K_REGFILE_VENENO=1`), `196-palancas-termicas` (`-M adc-idle=U.C=V`; 1.11 = PA `0xF2407040` = termistor
> del imager) y `197-palancas-lente` (`lens-firmware-error`, `lens-silent`, `lens-power-ack`). Medido: los
> MMIO sin modelar son **807 324 accesos / 21 336 direcciones** en el arranque, **357 registros se leen como 0
> sin escribirse nunca** y con veneno (`0xFFFFFFFF`) el invitado arranca igual pero **no dispara** → nada se
> modela sin el dato de la cámara (**C-27**: 256 B de `0xF3015700`). La térmica: 300 cuentas dejan
> `add_off_factor: 0x13` y el apagado a 21 s, las líneas de `bt.txt:229`/`:334`; 655 (el código medido) no
> dispara nada. La lente: el cuerpo pide el bloque 7 y el modelo contesta, pero no hay observable (0 líneas
> `[BL]`) → **C-09**. OpenGate: el paquete lleva A1+C2 y el control sin `og` da el `av-cam` del 4.28
> entregado; la inyección con `instala()` no da una NAND arrancable (og y sin-og se cuelgan igual en
> `stage 1`) mientras el perfil sin tocar arranca en 20,4 s → hace falta la escalera. D-04: pantalla 18,1 s y
> foto nueva 6000×4000 en 3,0 s (`runs/d04-197`). Informe §17.21-§17.25.
>
> **Cierre del 08-12-2026 (§17.19): cinco fichas del emulador, dos de ellas «no divergencia».** (1) **D-21
> cerrada:** el invitado escribe la NAND en cada arranque (364 líneas de `klog` la primera vez, 107 la
> segunda: `runs/acept-cfw4` frente a `runs/acept-cfw3`), así que `completa.revisa_maestra()` —llamada desde
> `Sesion.__init__`— se niega a arrancar la sellada (`runs/esc184/escalera.nand`) o el perfil maestro y dice
> qué copiar (`tests/emu/test_maestra_solo_lectura.py`). (2) **D-18 a NO_DIVERGENCIA:** `escalera --updater`
> sin PC no instala porque el actualizador está en `Darwin: state 4 (update mode)` esperando al PC (443
> líneas en 8 min, `runs/dev-viejo`); con PC (`--usb`) instala y sella. El arnés ahora lo nombra
> (`esperando_pc`, `nota_updater`) y la ayuda del flag ya no promete una escalera. (3) **D-25 cerrada:** el
> `/setting` de la cámara está en `0x640000` del dispositivo **lógico**, y la NAND del modelo es el **chip**
> del `184`, así que el reparto lo hace el invitado: medido, la FAT de `nflasha2` está en `0x14440000`
> (bloque 2594) y repartida (10 007 de 26 624 sectores en su sitio), y con el chip de 4096 B estaba en
> `0x12D00000`. Nuevo `completa.py setting lee|escribe|lista` (`completa.setting_lee/escribe`): saca
> `/dev/nflasha2` con `a6kcopy` y lo lee/escribe con mtools sobre una copia; ida y vuelta idéntica
> (`tests/emu/test_setting_fichero.py`). (4) **D-24 cerrada:** la palanca **no** necesita 600 ms —300 ms
> apagan 3 de 3 veces medidas, en la pantalla de disparo y justo al aceptar PlayMemories
> (`runs/d24`, `runs/d24b`, 3,5-4,0 s; la única pérdida fue un arranque con el reinicio del vigilante)—;
> `completa.PALANCA_MS = (300, 600, 600)`. (5) **D-35:** el arnés ya apunta `atasco.json` (PC de las cuatro
> CPU, avance y cola del cargador) cuando un encendido no avanza, y las escaleras en paralelo ya no comparten
> el puerto del cable USB (`completa.puerto_libre()`, que mataba una de cada dos corridas). Ocho encendidos en
> frío tras instalar en `runs/d35` (`d35.json`): **0 atascos en `stage 1`** (4 desde el PC con `--updater` y 4
> por USB) — el 1 de 4 de `runs/esc-sin113` no se reproduce — y, en cambio, las cuatro USB **no sellan**: el
> anillo del núcleo se queda en 344-345 líneas con `[ 4.4] Restarting system.` tras el último `LD3`. La
> diferencia medida con las tres que sellan (`esc184`, `esc-h1`, `esc-h2`, en 60-75 s y `klog` 1 574-1 710) es
> que estas ocho llevaban `A6K_DEBUG_CONSOLE=1`: **la consola de depuración impide sellar**. Ya separado de
> la carga en paralelo: 4 escaleras USB **sin** consola y **dos QEMU a la vez** sellan las **4**, a los 90 s
> de instalar y con `klog` 1 586-1 639 (`runs/d35c/d35c.json`) → `EMU-FID-ESCALERA-CONSOLA`, donde solo queda
> el porqué. Y el **tope del arnés**: de los 53,8 min de una escalera USB, **28,6 eran espera muerta** del
> tope (instalación de Darwin 23,3, `runs/d35/usb1`: NAND sin escribir desde las 04:39:46 y corrida hasta las
> 05:08:21); `completa.corta_por_atasco()` la cierra 90 s después del atasco, NO sellada con
> `corte: "atasco"`, y la corrida completa queda en **25,6 min**. **D-35 cerrada: 0 atascos en `stage 1` en 12
> encendidos en frío tras instalar.**

> **Cierre del 07-12-2026 (§17.10).** (1) **La parada de `184` era una página**: `pg_de_grupo` repartía la tirada como
> `page + i/planos`, y la tirada del descompresor **arranca en el plano 1** (`soff 2`: el `TPZL` ocupa 1 024 B). Con
> `plane0 = 1` se quedaba una página atrás y el bloque de 64 KiB de `dnflasha3` descomprimía 1 251 B en vez de 65 536
> (`runs/ldec184b`), así que el `mount` salía, `av-cam.bin` no, y la etapa 1 moría con `FAILED: image stage`. La fórmula
> buena —`PAGEGROUP+8` es la página del plano, `+4` el plano, página del grupo `page·planos + plano + i`— está en la REA
> de `mumin_map_tulist`/`mumin_ebm_convert_into_pblkgroup` y la confirman los bytes (65 536 B idénticos al
> `dev/nflasha3` oficial). Con eso: etapa 1 completa, `LD3: Load Image WBI1 MODE#11`, **userland** (`runs/arr184`), la
> escalera por USB **sella con el devinfo de la cámara** hasta `SSBI Create Completed!` (`runs/esc184`) y la aceptación
> da 12 pasos en verde y 0 rojos (`build-acept184c`, `build-acept184d`). **`184` entra en `orden.txt` (la última) y es
> el defecto**: las NAND de antes (4096 B de página) hay que reprovisionarlas. D-30 y D-32 **cerradas**; EMU-FID-NAND184-LDEC
> y EMU-FID-DEVINFO-182 también. Regresión: `tests/emu/test_nand_grupo_dos_planos.py`. (2) **D-33 en frío: no era
> divergencia, era el autoapagado de la cámara.** A los ~90 s sin teclas el invitado pide apagarse
> (`OFF_BY_APO1`, `factor 8`, `runs/d33g1`) y la captura a 140 s sale negra; medido a los 45 s, el frío con `rtc-persist`
> y `188` da **pantalla de disparo, sin aviso y foto de 6000×4000 en 3,1 s** con la hora puesta (`runs/d33-frio`). La
> cámara real lo confirma (C-22 **respondida por el usuario**: con la pila interna buena, sacar la batería conserva la
> hora; el que la pierde es el CFW). D-33 **cerrada**. (3) Dos averías del arnés arregladas de paso: el paso `verifica`
> de `aceptar.py` le daba el `.dat` al verificador (que come un `firmware.tar`) y el primer disparo tras una pausa se lo
> comía el invitado.
> (4) **D-33 con la cadena entera y la pila final (07-12).** `prueba_d33_intro.py` sin `--solo-dos` sobre la NAND
> sellada con `184` (`runs/d33-final`): arranque 1 con aviso, asistente, apagado limpio (`OFF_BY_KEY`), caliente con
> `DATE[2]` y segundo apagado; arranque 2 en frío a **45,1 s** con `dialogo False`, `negra False`, `ulog` 350, `apo []`
> y foto 6000×4000 con la fecha del arranque 1. Control de CFW nuevo (`runs/d33-control`): la NAND que selló la escalera
> con `184`, sin `rtc-persist`, **vuelve a pedir la fecha** a los 20,1 s. La NAND de referencia de las pruebas es una
> sola y vive en `completa.SELLADA_NAND` (`runs/esc184/escalera.nand`), con `tests/emu/test_nand_sellada_unica.py`
> vigilando que no vuelva escrita a mano; `Sesion.apaga` mantiene la palanca 600 ms y reintenta (en suspensión la
> pulsación de 300 ms se perdía, `runs/d33-final-1`) y la espera del frío es adaptativa hasta 80 s.
> (5) **Registro, SD y temperatura del imager (07-12, §17.11).** Cerradas D-15, D-16, D-17, D-19 y D-28 con lo ya
> medido (termistor de caja `170`/`186`, `runs/esc184` con `R_REQ#1` y cinco pasos, `runs/d33-final`), D-18 acotada a que
> `escalera --updater` sin USB no instala (es el actualizador, no la escalera) y **`113-nand-devinfo-defecto-escalera` fuera
> de la pila** (su hunk lo pisaba `182`; la pila sin él compila el mismo `sony_a6000.c`). **La SD emulada es la de la cámara**
> (D-04 cerrada): 31 374 336 KiB, `mmca10p1` de 31 370 240, FAT32 y clase 0x8401 por capacidad, con imagen dispersa de 73 MiB;
> QEMU exigía potencia de 2 y lo arregla `189-sd-capacidad-de-la-camara.patch`. Aceptación con esa tarjeta: 12 verdes, 0 rojos
> (`build-acept-sd`). (6) **La temperatura del imager, medida en vivo y arreglada (D-34, parche `190`).** El error
> `Error : GetImagerTemperature` no era un dispositivo ausente: la implementación `0x435434A8` (slot `0x6C` de la vtable
> `0x43FCC090`) lee el **ADC de la unidad 1, canal 11** (u16 de PA `0xF2407040`) y con el canal a fondo de escala el divisor de
> su NTC (`3.1 - x*3.1/1023`) se anula y devuelve el código 5. Medido con gdb sobre la máquina en marcha
> (`runs/temp-gdb3/gdb.txt`: `x = 1023`, `a = 1`, `b = 11`, `0xF2407040 = 0x03FF`), sin REA y sin dispositivo nuevo. `190` pone
> 655 cuentas (0x028F, el código vivo del termistor en `upm.data` del 06-12) = 29.8 °C: **0 errores en 120 s** en la pantalla de
> disparo y foto en 0.51 s (`runs/temp-verifica`); regresión en `tests/emu/test_temperatura_imager.py`. Solo queda el número
> exacto del imager, que únicamente puede dar la cámara (C-23).
> (7) **La escalera por USB, dos veces desde cero con el binario de HEAD (07-12).** `runs/esc-h1` y `runs/esc-h2`
> instalan al 100 % y sellan con el devinfo de la cámara (`sellada: true`, cinco pasos, `SSBI Create Completed!`), así
> que la ausencia de `113-nand-devinfo-defecto-escalera` no cambia nada y `runs/esc-sin113` (instaló y no encadenó) fue
> un caso aislado: su encendido en frío después de instalar se quedó en `stage 1 (loader)` durante 5 min y el arnés lo
> terminó — 1 de 4 encendidos, sin causa medida → **D-35 (ABIERTA)**. De paso, **D-12 cerrada**: una NAND del CFW 4.28
> provisionada desde el PC arranca con la pila de hoy (`ulog` 321, `[CAMERA_MAIN_SYNC]`, `runs/d12-cfw428`).
> (8) **Los cuatro cierres del 07-12 (§17.12).** D-34 queda **causa cerrada y valor provisional** (655 es el código del
> termistor de caja; lo sustituirá `EMU-FID-TEMP-IMAGER-VALOR`). Mapa del ADC medido en bytes: solo `av-cam.bin` lo toca
> (`input.ko` no); unidad 1 canal 11 = temperatura del imager, unidad 0 canales 6-7 = postura, teclas en unidad 1 canales
> 0-4 y unidad 0 canal 0, dial en 1.2/1.3, y **655 no cae en ninguna banda de tecla**. La aceptación con `190` sigue en
> `NO LISTO`, pero por **D-36**: el disparador no escribe JPEG ni con ni sin `190` (invitado en reposo `WFI`, `ulog`
> 250-324) — antes se arreglaron dos averías del arnés (foto por nombre+tamaño y `despierta()` con evidencia). Y D-35:
> **8 arranques en frío, 0 atascos** (`arranques_frios`, opt-in `A6K_LOOP_FRIO`), con el detector corregido (una NAND
> sellada reanuda por `LD3`, no por `stage 2`).
> (9) **D-36 acotada y dos falsos positivos de la foto, corregidos.** La foto de `runs/temp-verifica`
> (0,51 s) y la de `runs/sd-camara` (4,68 s) eran el `DSC04308.JPG` de la plantilla de la tarjeta: el JPEG del
> invitado tiene el mismo nombre y el mismo tamaño relleno. El detector es ahora por **contenido** (sha256) y
> exige **>1 s** (`foto_valida`). Con él, el disparo **no escribe** con la tarjeta de la cámara (CSD v2/SDHC: la
> traza `sdcard_*` no tiene ni un CMD24/25) y **sí** con una de 4 GiB (SDSC): `runs/bis-d-actual-4gb`,
> `runs/bis-c-sin190-4gb`. Descartados `190`, la NAND y el FAT. Queda ver qué campo del CSD/OCR/SCR consulta el
> driver para no escribir; las verificaciones de D-04 y D-34 y la aceptación quedan pendientes de repetir
> (`EMU-FID-RE-VERIF`).
> (10) **D-36 cerrada y la aceptación sin rojos (`runs/acept-190d`).** La causa era el **índice de la tarjeta**:
> con la de la cámara el invitado tarda más de 180 s en construirlo y hasta la pantalla de disparo `spc` no hace
> nada; con **300 s** de espera (defecto nuevo de `aceptar.py` y `completa.prueba`) la foto sale a los 16 s
> (`runs/bis-e-camara-largo`). Con el detector por contenido: **14 pasos medidos en verde y 0 rojos**
> (`foto`, `cola`, `fn`, `menu`, `apagado` incluidos); solo 3 bloqueados ajenos al modelo (arranque en frío
> opt-in, `verifica` sin la referencia 3.80 — **desde el 08-12-2026 ya mide: §17.15 / `EMU-FID-BASE-380`** — y `funcion_pp` por D-08).
> (11) **Corrección: D-36 NO estaba cerrada, es una regresión de velocidad.** Los 300 s de `runs/acept-190d`
> escondían el rojo: la foto tarda **64 s** (con la tarjeta de la cámara, con 4 GiB y con la tarjeta sin las
> fotos del volcado) frente a los **3,2 s** de `runs/d33-final` y los 45 s a la pantalla de disparo, y hoy la
> pantalla no se estabiliza en 420 s. Descartados el tamaño de la tarjeta, la foto de la plantilla y `190`; la
> traza `sdcard_*` (33 CMD18, ningún CMD24/25) dice que no es lectura de tarjeta sino CPU del invitado con
> `zma0: job #N`. Las esperas vuelven a 180 s/150 s, `sd_crea` ya no copia las fotos del volcado, y
> `tests/emu/test_tiempos_camara.py` vigila ≤60 s a pantalla y ≤3 s de foto (hoy en rojo). §17.13.
> **Corregido esa misma noche:** esos 64 s **no se midieron sobre una pantalla confirmada** — se midieron con
> `completa.listo`, que pulsa «Intro» y deja la cámara en el ajuste de fecha (`t_pantalla_s=None`; `runs/causa64c`:
> `dlg.png` idéntico 10 min, QEMU al 53 %). El JPEG de `runs/d33-final` está **completo** (EOI en 708 710 B). Con el
> camino de la aceptación (`runs/t-ok-camara`): userland 7,4 s, pantalla 86,2 s **con los cuatro diálogos de primera
> vez**, y el primer disparo tras reposo se pierde. La aceptación con la espera original (`runs/acept-190e`) deja
> `foto`, `cola`, `menu` y `apagado` en verde; rojos solo los conocidos (`verifica` sin `base-380.tar` — **resuelto
> el 08-12: la base se rehace con `scripts/gui/base_380.py`, §17.15** —, `funcion_pp`
> por D-08, `arranque_frio` opt-in).
> (12) **D-36 acotada a la tecla perdida.** Correcciones del usuario: `runs/d33-final` **sí** usó la misma NAND
> (`esc184`, 45 s y 3,2 s) y el aviso de fecha en cada arranque es **fiel** (los arneses arrancan sin reloj, como una
> cámara recién instalada) — con el aviso el disparador no hace nada (D-28). Nueva maestra «cámara en uso»
> `runs/esc184/perfil-camara/` (`completa.perfil_camara()`, `copia_perfil()`, `tiempos_arranque("perfil", …)` con
> `rtc-persist` + `submicro-mem`). Medido: pantalla **18-49 s** y foto **3,5-4,5 s** con `86231875`, `189` y HEAD, con
> 4 GiB y con la tarjeta de la cámara; `189`/`190` no cambian el tiempo. Queda **2 de 7** corridas sin JPEG (tecla
> perdida). §17.13(d).
> (13) **D-36 cerrada (08-12).** Sobre el perfil «cámara en uso», 8/8 arranques dan pantalla de disparo (22-41 s) y
> foto al primer intento (3,6-4,4 s con dos QEMU, 2,8-3,2 s con uno); los «sin JPEG» eran reinicios del vigilante en la
> ventana del disparo → **D-37 / EMU-FID-WDT** (abierta). Aceptación `runs/acept-perfil`: 14 verdes, 0 rojos.
> `EMU-FID-RE-VERIF` cerrado: D-34 0 errores en 2 min y D-04 foto real con la SD de la cámara (`runs/reverif-perfil`).
> (14) **D-37 cerrada (08-12): el vigilante no miente.** Se reproduce con la pila que termina en `190` (**8 de 16**
> arranques del perfil con dos QEMU, `runs/d37-repro.out`). La palanca `A6K_WDT_PAUSA=1` (parche `193`) pausa la VM al
> vencer y deja el estado: disparos del temporizador a su hora (9 µs; peor 2 454 µs), IRQ 153 habilitada/destino
> CPU0/nivel alto/sin nada activo (`pmr=0xf0 rpr=0x100`), canal 0 `pendiente=1` y CPU0 con **CPSR.I=1** dentro de `die`
> → `em_exception_monitor` → `errind_work` → `errind_delay`/`set_led`. El refresco es `watchdog_tick+0x3c` desde el
> *timer wheel* (898 en 10,4 s): sin él, 500,5 ms y reinicio. Lo dispara un **oops de `liro-kliro_99`** (klog: `PC
> 0x43a3aa5a`, `strb r3,[r3]` con `r3=0` en av-cam por `osal_snd_sync_msg`) que ya estaba el 07-12 en `runs/d33g1`, en
> 5 de 16 arranques → nueva ficha **EMU-FID-LIRO-OOPS**. La cámara también reinicia con un oops (`WDT:RSTREQ_STAT` +
> `BUG at wdt.c:182` + `WARMBOOT` en su volcado), así que el vigilante se queda fiel y el límite escrito es la velocidad
> de TCG (la sección de `errind` cae alrededor de los 500 ms). §17.16; `tests/emu/test_vigilante_pausa.py`.
> (15) **Aceptación completa sobre el perfil «cámara en uso», sin rojos (08-12, §17.18).** `runs/acept-perfil-20261208`:
> **15 PASS, 0 FAIL** y sólo los bloqueos conocidos (`arranque_frio` opt-in, `funcion_pp` por D-08); `verifica`
> mide en esta ruta (36 comprobaciones, `todo_ok`) y `foto` deja `DSC03046.JPG` 6000×4000 con la cola a ceros.
> Tres corridas **seguidas** de `A6K_TIEMPOS=1 pytest tests/emu/test_tiempos_camara.py`: pantalla **18,1 / 16,1 /
> 24,6 s** y foto **3,2 s** (cotas 60 s y 4,0 s, intactas). El reinicio de `EMU-FID-LIRO-OOPS` salió **2 de 5**
> arranques sin poner rojo ningún paso; el arreglo sigue en `EMU-FID-LIRO-WBI`.

> **Revisión del 07-12-2026 (§17.9).** (1) **D-33 cerrada en caliente (parche `188`)**: el aviso volvía porque las
> corridas lo **cancelaban** (la fecha quedaba «No ajustado») y porque el modelo seguía en `DATE[1]` tras poner la hora;
> con el asistente completo (`scripts/emu/prueba_d33_intro.py`) y `188`, palanca off/on sale `DATE[2]` y **sin aviso**
> (`runs/d33-fix`, `d33-fix2`). Retirado lo de la noche anterior: las corridas «sin diálogo» eran pantallas negras y
> las `SSBOOT` de la NAND cruda están dentro de las WBI comprimidas (no es D-25). En frío con `rtc-persist` el invitado
> pide apagarse (familia D-01): ficha de cámara **C-22**. (2) **`184`**: la parada tras `WBI partition[5]` es la etapa 1,
> que copia la WBI pero **no abre `av-cam.bin` del dispositivo comprimido `dnflasha3`** (1 `ldec` frente a 801-835;
> `runs/diag184o`); `do_ldec` ya usa el reparto de planos. Ficha **EMU-FID-NAND184-LDEC**; C-21 queda de respaldo.

> **Cierre de la noche del 06-12-2026: la foto, el termistor y el reloj, medidos.** (1) **EMU-FID-FOTO-RAPIDA
> cerrada**: con la cámara en la pantalla de disparo, contando el instante en que el JPEG queda **completo**
> (decodifica con `draft`+`load`; el tamaño no vale, la entrada está preasignada a 819 200 B), cinco tomas dan
> **mediana 2,081 s y máximo 2,814 s** (`runs/foto7`), sin pantalla negra, sin aviso y sin reinicio; lo que se
> veía antes era el **modal de fecha delante del obturador**. (2) **D-31 cerrada con los valores aplicados**: la
> `struct module` de `upm` (PA `0x8d0d4940`) da caja `0x028F` (655) y batería `0x67` (103), y el parche `186` los
> pone en el modelo; el arranque deja `sub-micro: caja 0x28f, bateria 0x67`, no sale el diálogo y no hay
> `stay off` (`runs/term655`). (3) **D-33**: `-M rtc-persist=FILE` guarda la hora del sub-micro por NAND (parche
> `185`). **Corrección de la misma noche:** el reloj es necesario y **no basta** — tres arranques con la hora
> plausible siguen pidiendo área/fecha/hora, y se descartaron la NAND, el apagado sucio y el Backup BK4 de la RAM
> (0 bytes distintos al aceptar el aviso); la memoria del sub-micro tampoco se escribe (parche `187`: el fichero no
> llega a crearse, `runs/d33-smem`) y la NAND sí cambia (10 485 760 B en 180 rangos), pero el `Backup.bin` de las
> **tres** copias de `/setting` sale con el mismo sha256, y `SSBOOT` sigue apareciendo 4 veces en la NAND después de
> un arranque que aceptó el aviso: **el invitado borra `/setting/first_ssboot` y el borrado no llega a la imagen** — es
> la escritura de `/setting` del modelo (D-25). El Backup queda descartado con la copia de la cámara como control
> (mismas 83 propiedades, 0 diferencias) (`runs/d33-{reboot,apagado,bk4,smem,ram}`). (4) **Aceptación**: 11 pasos en verde, `arranque_frio` por opt-in y
> `funcion_pp` bloqueado con causa (D-08); el tar base 4.25 ya no se da por rojo, se dice que es la base
> (`build/emu/acept-186`, `acept-186b`, `acept-186c`). `tests/emu` 139 verdes, `tests/knowledge` 79, `ruff` limpio
> en lo tocado.

> **Datos de la cámara 4.27 integrados (06-12-2026, tarde).** El **devinfo por defecto del modelo es el de la cámara**
> (`182-devinfo-camara-por-defecto.patch`): sus 13 palabras están medidas en la SRAM del ARM7, en el service mode de octubre
> y en la copia de `lld.ko` de la RAM (PA `0x8cff9f40`), y con ellas el frío y la NAND sellada llegan a userland
> (`runs/c17-camara`, `runs/sellada-camara`). La **escalera de instalación** sigue necesitando `A6K_DEVINFO=antiguo`: con las
> palabras reales el invitado reinicia a 1,67 s (`runs/esc-camara`) porque la palabra 4 son bloques por die (4096) y el modelo
> tiene 2048. **La geometría está resuelta en bytes y bloqueada en el modelo** (06-12, tarde): la cámara es 2048 B de página
> (`reg 0x170`), 64 de repuesto, 4096 bloques/die, **dos planos** e Hynix `0xAD`, y el modelo sirve 4096 B, 2048 bloques, un
> plano y Samsung `0xEC`. Alinearlo (`PSZ` 2048, `NBLK` 4096, `init_param` medido) da el `nflasha0` exacto de la cámara
> (484 352 KiB) pero `mumin_mount()` falla con `-65543` porque MUMIN pide grupos de 128 páginas que el modelo no parte; con
> eso D-30 queda **BLOQUEADA con bytes** (D-32: el juego de 50 words del modelo no era de esta cámara; el medido reproduce
> 43/45 registros). Todo en `docs/emu/NAND_PROTOCOL.md`, §17.6 del informe y ficha C-21 para el volcado crudo del chip.
> El **selector de Picture Profile** es PP1…PP9 = `00`…`08`, **Off = `09`**, PP10 = `0A` (`pp.py`) — antes se ponía `06`
> creyendo «Off». El **efecto de una función se mide por píxeles** (`camara.huella_jpeg`) y, como el ISP es sintético, sale
> `BLOQUEADO` con causa en vez de verde. La **tarjeta** emulada parte de lo que la cámara deja al formatear (C-08) y la cola
> del JPEG se sanea a ceros como en la cámara (C-19/D-27). De la serie de color queda el **listón medido**: ruido de luz 7,27
> de ΔE, los 41 looks de Film de 8,6 a 57,3, los PP de 7,1 a 16,2 y el grano **por debajo del ruido** (`runs/serie-color`).
> Cerradas por estos datos: C-03, C-06, C-08, C-19 y C-17 en sus valores; superadas C-01, C-15 y C-16; avanzadas C-05, C-07 y
> C-14; nueva C-20 (`/sys/module/*/sections/*`) para desbloquear C-18 y C-02. Detalle en el §17 del informe.

> **Sellado, menú y Fn medidos (06-12-2026).** La escalera BIS **sella** por el camino de la cámara
> (`escalera <…>.dat --usb`: Darwin escribe el 100 %, cinco pasos del loader y `SSBI Create Completed!`,
> `runs/esc-usb`), y sobre esa NAND la aceptación da `pila`, `devinfo`, `inject`, `arranque`, `ui`,
> `estado`, `menu`, `foto` y `apagado` en verde (`runs/acept-menu`, JPEG 6 000×4 000). El **menú** se
> abre y navega con `m`/`right`/`ret` y el **Fn** desde la vista en vivo con `f`; los dos se leen sin OCR
> (pestaña por el marco claro de su celda, celda de Fn por el naranja de la rejilla). El control del
> `devinfo` que faltaba está hecho: con `A6K_DEVINFO=antiguo` la escalera sella y con el de la cámara el
> invitado no entra en modo actualización; el bisectado dice que son la **palabra 4** (`n_pblks/die`) y
> la **5** (`max_bad`), no `udif_driver_suspend` (`scripts/emu/sonda_devinfo.py`). Falta la geometría real
> del chip (C-17). Snapshots: la migración guarda la RAM pero la cámara queda muerta y en negro (D-23).

> **Emulador byte a byte (05-12-2026).** Auditoría por subsistema en `docs/reports/emu-fidelidad.md`: de once subsistemas ninguno
> completo; solo predicen la cámara el arranque/sellado de la WBI, el Backup/NVRAM, la trama de lente y el formato de la NAND
> (foto, vídeo, Film y grano los fabrica el anfitrión). El `devinfo` NAND queda cerrado **por bytes**: los 13 u32 de la WBI 4.11
> (PA `0x4cff9f40`) son los del parche `111`; el `112` que los revertía se retira (`tests/emu/test_devinfo_camara.py`). El «frío se
> atasca antes de init» **no es divergencia**: la cadena `add_off_factor: 0x13`→`0x1d`→`SUS_ERROR`→apagado es la misma que la cámara
> hizo con la 4.20 (CAM-418), así que falla el estado de partida, no el modelo. Fase 3: `scripts/emu/emu.py inject` (paquete sobre
> NAND en <1 s, equivalencia probada contra el volcado real), `camara.estado()` sin OCR y `Sesion.espera()` por evento.
> [DIVERGENCIAS](../docs/emu/DIVERGENCIAS.md) · [PENDIENTES-CAMARA](../docs/emu/PENDIENTES-CAMARA.md).
> **Bloqueante número uno (D-12, medido 05-12-2026):** con una NAND provisionada del CFW el invitado llega a `init (1)` y se
> queda ahí (359 líneas de klog planas 200 s, CPU0 en reposo, traza sin MMIO, igual sin SD), mientras con la NAND de fábrica el
> mismo modelo pasa de init y entra en reposo a los 13,5 s, pero por la reanudación (`WARMBOOT`), no en frío: el modelo corre
> userland; un **frío** que llegue a userland no se ha visto nunca, ni con el CFW ni con la de fábrica. La
> medido con `-d int`: el invitado hace 67 236 IRQ y 2 898 SVC en 160 s pero entra en un bucle de fallos de traducción de página (repetidos, no resueltos; con `A6K_PTW_LOG` se comprueba que el *page walk* no falla ni una vez) y no vuelve a leer NAND tras cargar el kernel; una NAND de fábrica 3.21 sin el paquete hace lo mismo, así que **falla el frío del modelo, no el CFW**. La aceptación con una sola orden es `scripts/emu/aceptar.py NAND CARPETA --paquete …` (pasos con evidencia y veredicto
> `LISTO`/`NO LISTO`; sin UI las funciones salen `BLOQUEADO`, nunca verdes).

> **Film: el look es la LUT, no la receta (02-12-2026).** Con un look activo la receta nativa sumaba balance (AWB/kelvin, A-B/G-M), estilo,
> contraste, saturación y DRO encima de una LUT ajustada sobre el JPEG Estándar, y el hardware no lo absorbe (la LUT solo mueve ±0,1875 de croma).
> `receta_gui` deja color y tono neutros (nitidez de RecipeLab; copia del usuario devuelta en Off) y `build_cfw_film` ya no pisa el booleano `pp`
> (el build «film sin PP» daba `KeyError: 'sel'`). Medido con `scripts/lut/film_fidelidad.py`: entrega 0 en los 38 looks y cadena de cámara
> 0,48–1,61 ΔE frente a la película sobre píxeles reales. **Auditoría 1:1 de los 38 looks** (mismo informe §5, `scripts/lut/film_reajuste.py`):
> foto 0,795→0,764 ΔE y p95 1,822→1,702, 10 looks mejoran y 0 empeoran; 32/38 quedan en ≤1,0 ΔE. El reparto curva/LUT está agotado (6 tandas con esfuerzo
> alto dieron 1 mejora): el residuo es del hardware, rail s7 y malla 5×9×9 de croma. **FILM-12 cerrado**: la matriz 3×3 M medida con el
> mismo juez empeora (1,16→6,68 en Reala Ace; 1,14→8,03 en Bleach Bypass) y la rejilla es fija: no queda etapa. **Los 9 Fujifilm Sim ya vienen de los LUT
> oficiales de Fujifilm GFX adaptados a V-Log** (`luts/vlog-alchemy/Fujifilm`, no versionado): 1,08→**0,45** ΔE y los 38 quedan en **0,616** con **37 de 38**
> en ≤1,0; el rail de astia cae 327→12. [G119](../docs/gui/g119-film-look-color-premisa.md).

> **Arnés con máquina completa (29-11-2026).** `scripts/emu/completa.py` (y la pestaña «Máquina completa» del lanzador)
> ejecuta el kernel, Loader3 (sustituto) y el userland de Sony en QEMU. Sobre a6k-emulator añade: escalera BIS, WBI,
> compresor `ssboot.bin`, instalación por USB con PMCA y Darwin FM3, `mknand_synth`.
> - **Hornea y sella la WBI en el PC.** La 4.11 sellada así es igual a la de la cámara en `audita_wbi` (0 fallos).
> - **Reproduce el negro del 4.13 con iconos.**
> - **Instala `.dat` por USB como la cámara** (100 % `Done`) y la escalera se sella sola.
> - `ARNES-COMPLETA` y `ARNES-FECHA` cerrados (30-11): la WBI sellada en el PC es igual a la de la cámara en
>   `audita_wbi` (4.11) con `rtc-lost=on` y vigilancia armada. `prof` con `RMEM#0` se cuelga como en la cámara.
> - **30-11: el 4.16 (`081bb470…`) es DEFECTUOSO**: instalado en cámara, se cuelga tras `Kernel Jump[MODE#11]`
>   porque QEMU sellaba `ACTLR` = 0 (sin SMP). Arreglado el A5 del arnés (`ACTLR`, NOS RAZ/WI; `ARNES-A5`).
>   **CFW 4.18** (`build/wbi_propio/cfw-418-sellada-pc-a5`, DAT `56901a68…`): mismo contexto de CPU que la cámara,
>   0 fallos; en el emulador instala por USB, reanuda la WBI1 y hace OFF→ON en caliente. `ARNES-HOT` cerrado
>   (WDT apagado, `MODE#2` en el Backup, LDEC sin coste cuadrático). La cámara real reanuda su WBI (4.19), pero se apagaba con `SUS_ERROR`: el PC sellaba una batería inventada en `upm.data`; corregido en el candidato **4.20** (`cfw-420-sellada-pc-a5`, `a2da0f0f…`, `injerta_bateria.py`), sin probar en cámara (`CAM-418`).
>   `audita_wbi` falla ya un contexto de CPU sin SMP/NOS.
> - CAM-394 en el PC: la 4.13 da `assert ResourceManager.cpp(954)` (firma de la 3.39 en cámara); la bisección
>   `--iconos-nativos` pinta la interfaz → la causa es el `image_cmn_169.uxc` reescrito, no los nodos.
>   Informe: `reports/film-pb-1-wbi-escalera-emulada-20261129.md`.

> **Escalera WBI cerrada en estático (29-11-2026).** El intento 1 del 4.13 **sí selló**. Su `WBI1` muere siempre en la
> primera vista (`PIN_NOTIFY`→`Vd 040`, `BUG wdt.c:182`) por el `image_cmn_169.uxc` de `--iconos` (CAM-394), así que el
> 4.13/4.14 entraría en bucle aunque la escalera saliera perfecta. Paquete vigente: **BIS 4.15** = 4.13 sin iconos
> (`build/wbi_propio/candidato-bis-415`, DAT `e578d9f4…`, verificado). Una `prof` nunca se reanuda tras un corte, y la
> causa no está en Loader3 ni en el kernel. Hornear en el PC solo es posible con `--lista` sobre una `WBI1` sellada.
> Procedimiento: sin SWD, USB ni manos hasta ver la imagen en vivo; si no aparece,
> `reinicia_escalera.py --solo-leer`. Informe: `reports/film-pb-1-wbi-escalera-100-20261129.md`.

> **Horneado de la WBI auditado (29-11-2026, estático).** El paquete BIS solo escribe `0x40000` B (`invl`, idéntico en 4.11/4.13/4.14); la cámara hace `prof`→perfil→`WBI0`→`WBI1` y entre peldaños queda en reposo con la RAM retenida. `RMEM#` va en hex: `RMEM#27` = retenida tras `OFF_BY_BIS`. Una `prof` con `RMEM#0` se cuelga siempre: ningún corte entre el paso 0 y el sellado; si ocurre, reescribir `invl`. [Informe](../reports/film-pb-1-wbi-horneado-auditoria-20261129.md).

> **Descenso de versión (29-11-2026, auditoría offline).** Un paquete USER con versión menor se rechaza:
> `libupdaterufp` (lee `dat4` en `udtr_ufp_init`) y `sauu` (`isVersionOK`) exigen versión mayor; medido
> 3.20/3.21 rechazadas y emulado 4.12→3.21 con el `sauu` real (0). **La vía directa:** `pmca-console
> firmware --reflash` (1.12.0) sube la declarada y restaura la genuina por modo servicio (medido 3.93↔3.94;
> claves FDAT/servicio presentes). **También** bajando antes
> `/setting/updater/dat4` (2 B, nflasha2 rw) con `up.sh modver 0320` (Sony; `ud_datcnv`: `0320`↔`20 03`),
> reiniciando, e instalando el paquete menor en USER; `CompleteUpdate` deja `dat4` en la versión menor.
> Sin root ni claves: FDAT `modeType='O'` (VERSKIP), que acepta cualquier versión pero reescribe particiones y
> formatea completo (no probado). Techo 9.99. [Informe](../docs/capture/e26-r92-bajar-version-cfw.md) ·
> [evidencia](../analysis/e26-r92/).

> **CFW con WBI lista en una pasada (28-11-2026, noche).** `build_package_wbi_propio.py --lista TAR|- SALIDA VERSION` adapta la `WBI1` sellada del 4.11 (base de los CFW) a un tar derivado (páginas por contenido, delta en páginas mapeadas, TOC TPZL), empaqueta y audita contra la base; sin volcar ni otra escalera. Se niega con kernel, módulos o cambios de tamaño. 4.12 = 4.11 + WBI, 0 fallos y **probado en cámara**: arranca en `MODE#11` sin escalera, con imagen, menú y Silent, y el volcado es byte a byte la WBI del paquete. [Informe](../reports/film-pb-1-wbi-lista-20261128.md).
> **[28-11-2026, estático]** CFW 4.11 construido y auditado en el PC. Cabecera `invl` + `im.elf` de Sony.
> El auditor exige modo 12 / AppBootBis 2 en la WBI y descarta el 4.10 (1 / 1). Último estado físico registrado: 4.10 en negro.
> El apagado BIS sale de ViewSnapShotBoot vía ModelRoot y está conservado en 4.11; su inicializador registra `@M001` en `EventFilter` y `@M0DC` como model prepare (`AttachModelPrepareAndTreeComp`). **Causa del negro:** la WBI del 4.10 guarda `0/1/0/0/0` (stat/img/op/res/state) y es la foto del paso 0 con 5 B promovidos; la de Sony `2/3/0/2/2`. El 4.11 instala `invl` y fuerza BIS 1st. [Traspaso](../reports/film-pb-1-traspaso-cfw411-bis-20261128.md).
> **WBI propia del CFW: diagnóstico y herramientas (28-11-2026, estático).** La WBI es una escalera de 4 arranques
> (`prof` → perfilado → optimiza y escribe `WBI0` → sella `WBI1`, vectores `0x800523a4/ac/b4/bc`). La captura del 27-11
> guarda en `upm.ko` el apagado `{7,0x1b,0x1f}` (`OFF_TYPE_SUSPEND` para `libObj` `GetInactiveFactor`) y la de Sony
> `{0x27,0x1c,0x20}` (`COLDOFF`): el SWD del 27-11 solo cambió `im.elf`. El 4.07 además reanudaba con el vector
> `_profile`. Nuevo `scripts/cam/swd_upm_coldoff_0x27.cfg` (reescribe el mensaje en `upm.ko` `.text+0xefec`) y pasos de
> cámara en [escalera SSBI §4](../reports/film-pb-1-wbi-escalera-ssbi-20261128.md). La captura del 27-11 no sirve.
> Segunda diferencia: el frío de fábrica borró las regiones `wbimem=` (`wbi_memclr`=1) y ningún frío nuestro lo hace (fondo
> `0xFF`, también en las del codec); paquete 4.09 sin WBI con `kemco.txt` corregido (`build/wbi_propio/memclr`), base de la
> escalera y prueba de vídeo en frío. El empaquetador `build_package_wbi_propio.py` solo acepta `WBI1`+`_ssboot`. Pendiente `FILM-PB-1-WBI-ESCALERA`.
> **CFW 4.11 en cámara (28-11-2026, noche): WBI sana.** Escalera BIS autónoma, `WBI1` sellada por la cámara, arranque desde la WBI con imagen, menú y Silent; apagado sin cuelgue. Vídeo: `DMM Memory shortage` → `PB_DATA_ERROR` (`FILM-PB-1-VIDEO-DMM`). [Informe](../reports/film-pb-1-cfw411-camara-20261128.md).
> **DMM (28-11-2026):** el mapa 2013 de la cámara deja `0x92045` en `0x70800` bytes por instancia. Zima exige `0xAF000`, tamaño de Sony en 2014. Corrección probada en PC sobre el mapa externo. Falta validar carga y reproducción física. [Informe](../reports/film-pb-1-video-dmm-20261128.md).
> **WBI + Silent: REABIERTO (27-11-2026, prueba física fallida).** Con `build/wbi_silent/pkg405` instalado (menú Silent visible) la receta
> «apagar con el interruptor → encender → reproducir» **no reproduce vídeo**: la cámara no regenera el WBI. Lo dicho abajo como «RESUELTO»,
> «garantizada» o «automática» queda **superado**; vale el análisis de `film-pb-1-warm-abort-20261126.md`: el interruptor da factor `0x7` → modo 0 →
> `"mem"`, el parche `0x9F44` es inerte y `echo warm` aborta (en `umount /android/data` EBUSY o en `sleep.S:99`). Parchear en el PC el WBI de Sony con el
> `/usr` del CFW **no es viable** (ext2 con otro tamaño; la instantánea guarda TOC, inodos y memoria de procesos de Sony). Queda: medir quién retiene
> `/android/data` y hacer que la cámara fabrique el WBI con el ritual tipo 8. No repetir `echo warm` (llena `/setting`, CAM-SETTING-1).
> Histórico (superado) a continuación:
> **WBI + Silent RESUELTO en estático (28-11-2026).** Silent son dos capas y solo una choca con el WBI: el
> comportamiento y la bandera `+0x238` van en `av-cam.bin` (`nflasha3`, 0 de 24 432 páginas del WBI; su
> constructor deja la bandera a 0 en cada encendido) y el menú/emisor del `0x40e3` en `/usr` (998 de 4 254
> páginas de `libObj.so` restauradas). El eslabón que faltaba: la cámara **ya no fabrica su WBI** porque
> `im.elf` (`0x9F44`) compara un contador persistente de Backup (`0x940004`) con un límite y escribe `"mem"`.
> Solución construida y auditada 23/23: paquete 4.05 = `/usr` del CFW Silent + `im.elf` con 4 B parcheados +
> `--sin-wbi`; instalar → frío → apagar con el interruptor → WBI nuevo → caliente con reproducción **y** Silent.
> La regeneración es **automática y está garantizada** (informe §8): el actualizador invalida la cabecera de
> `nflasha5` en toda instalación (`ud_wbi_drop.elf`), el kernel registra el dispositivo en cada arranque
> (62 MB > 42 MB), `warm` = `PM_SUSPEND_DISK` con `warm.mode=2`, nada aborta (`chk_opened=`/`warm.errmode`
> ausentes) y la compuerta `0x9F44` es pura con una sola llamada. No hace falta ningún ajuste de fábrica.
> **[26-11-2026, causa de la ruta `warm` localizada]** El tipo de apagado gobierna todo: `im.elf` reduce el
> factor de `0x920143` a tipo (8 si `0x27`, 4 si `msg[8]==0x1b`, si no 1) y lo pasa como `r0` a los 34 `Is *_sus`;
> **sólo `SyncAndroid_sus` ramifica con el tipo**. Ruta B (tipo 8): `unlink bk2.bak` → `make_init_bk.sh 8` (26 s)
> → **`umount("/android/data")` = EBUSY (errno 16) ×11 → `abort()` en `libSyncAndroid.so@0x209a`** ⇒ no hay
> imagen. Ruta A (tipo 1): la imagen se crea (SWD 3→4) pero al reanudar `mount_ad: skipping` y `mount_fs`
> (`/dev/ram8`→`data/data`, `/dev/ram9`→`data/system`, ext2) devuelve −1 → `abort@0x1dc8` → `em_reboot(0)` →
> `BUG at wdt.c:182`. Corregidos dos hechos previos: la marca `155 B make` **sí** sale (errata `$des_init_bk`) y
> `osal_wait_thread_exit` **volvió**. Prueba pendiente: quién retiene `/android/data` (`fuser`, `/proc/*/fd`).
> [Informe](../reports/film-pb-1-ssbi-wbi-20261126.md)
> **[CORREGIDO 26-11-2026] La regeneración del WBI en cámara NO funciona:** el interruptor entra con **modo 0**
> en `im.elf` (escribe `"mem"` sin pasar por `0x9F44`), `echo warm` sí llega pero la fabricación corre en
> `sleep.S:99` tras suspender dispositivos y `warm.errmode=0` **devuelve 0 aunque falle**, y un frío escribe
> **`prof`**, no `WBI1`. [Informe](../reports/film-pb-1-warm-abort-20261126.md).
> **Sin inferencias abiertas:** la bandera Silent vive en `av-cam.bin` (base `0x43541000`), no entra en la
> imagen (0 de 2 200 páginas) y `av-cam` se recarga en cada encendido ⇒ Silent se reactiva en cada sesión;
> el resto de dudas del hilo quedaron cerradas (informe §8.1 y §9).
> [Informe](../reports/film-pb-1-wbi-silent-20261128.md). **Falta la prueba física.**

> **FILM-PB-1, entorno medido.** `0x1600F101` es un estado traducido del fin de arranque del decodificador. DMM activo y microcódigo H.264 de disco igual al de fábrica. El AV-CAM medido solo difiere en los 233 bytes catalogados de captura, y el 3.94 limpio cambia también `libObj.so` respecto a esta sesión. [Diagnóstico y control](../reports/film-pb-1-sector31-resultado-20261126.md#10-respuesta-de-inicio-del-decodificador-y-estado-del-bloque-av).
> La lectura de `nflasha15` identifica 4.02 sin ISO como base del control. Se verificó en memoria el cambio aislado al AV de fábrica, con `/usr` idéntico. [Control aislado](../reports/film-pb-1-sector31-resultado-20261126.md#11-base-de-la-cámara-y-control-que-conserva-usr).

> **FILM-PB-1, nueva prueba física del 26-11.** `MAH04204` tiene miniatura, se decodifica en el PC y falla en la cámara. En el mismo PID, `0x31` quedó con handle y `fn` a cero. El nuevo log de PLAY empieza con `0xB051000B` en `ff4PlayIf.cpp(1084)`, seguido del fallo de arranque del decodificador y `MPR::ER_FAILED`. El primer código no identifica la pista y admite tabla ausente o tiempo fuera de límite. El error posterior de vídeo pasa por `SetPlayStart`; faltan `startOffsetVT` y el límite cargado. [Resultado auditado](../reports/film-pb-1-sector31-resultado-20261126.md#8-relectura-física-del-arranque-posterior-26-11-2026-1633-clst).

**FILM-PB-1 (26-11), HIPÓTESIS FBM — la tabla de sectores del backup FBM está vacía y nada la recrea:** `0xA3699C` (30 entradas × 0x14, `+4` = handle de sector de `FlashLib`) tiene solo **4 entradas con handle** en el volcado de RAM del 20-10 (`0x30`, `0x62`, `0xA0`, `0xB2`); foto (`0x90/0x91/0x92`) y vídeo (idx 24…29) están a 0. `ReadFirstPackData` (`0x2B3948`) produce **`0x10100001` en `0x2B3A28`** cuando `[entrada+4]==0`; de ahí `Err RcsBackupTblData` → `0xB0800001` (mp4Ifo 1749, por el fallback de `0x6F0D4C`) → IFO sin cargar. La guarda A puede producir `0x1A` en `0x437C0A`; falta demostrar que produjo el de esa sesión. `FBM::Init` (`0x2B4820`) solo registra lo que ya existe (`CheckExistSector == 0x45`) y **no crea nada**, y el anillo de `nflasha4` nunca tuvo más de cinco `fileType` en ninguno de los tres volcados (20-10, 05-11, 05-11-total). **Correcciones:** `FlashLib::Init` **sí** tiene llamante (`0x7126E2`) y el `[DFB] partition start sector = 100864` del log demuestra que el flash se inicializa; `ExecMprUtility(1)` no interviene en el arranque. **Arreglo:** `BackupMgr::InitBackupData(OM, mediaID)` (`0x2B43F0`) o su consola `InitB [OM] [MediaID]` (`0x2B5B5A`) + reiniciar MPR. **Medido 26-11-2026 en el arnés (`NFLASH4=1`): la consola sola no basta** — `0x2B3000` salta las filas de `0x9D23FC` con `fn==0` (las 37 lo están) y `fn` sólo lo escribe `BackupMgr::EntryWriteBaseDataFunction` (`0x2B1DEC`), expuesto como `FBM EWBDFD`/`CWBDF` y como el test de fábrica **`LTC 1`**: `FBM EWBDFD 4 3 0` (escritor dummy, válido en producción; `LTC 1` es un test de fábrica que escribe un texto de prueba) + `FBM InitB 6 3` deja idx 10 = `0x31`/handle/`+8=1`, `BkRead(0x04,3)` = `0` (`0x10100003` con el dummy) y persiste al reiniciar (1 300 B en `nflasha4`). [Informe causal](../reports/film-pb-1-causa-fbm-20261126.md) · [consola/0x31](../reports/film-pb-1-sub-consola-sector31-20261126.md).

**Arreglo identificado y verificado en el arnés (26-11-2026).** El sector que falta es **uno solo**:
`0x31`, idx **10** de `0xA3699C`, compartido por `userID 0x04` y `0x21` (**OM 6 = M2PS**) con
**mediaID 3 (MS1, la tarjeta)**. Tabla de pares `0x9D23FC` volcada del propio ELF
(`reports/evidence/film-pb-1-causa-fbm-20261126/tabla_pares_om.txt`): los otros tres pares del media 3
ya tienen handle (`0x10` OM 4 → `0x30`, `0x20` OM 7 → `0x62`, `0x23` OM 10 → `0xB2`), y `0x90/0x91/0x92`
son de **media 7 (USB)**, no de la tarjeta. El cerrojo es `0x2B3000` (`0x2B301A cbz r2`): salta las 37
filas de `0x9D23FC` con `fn == 0`, y las 37 lo están; el único escritor de `fn` es
`BackupMgr::EntryWriteBaseDataFunction` (`0x2B1DEC`), expuesto en consola como `EWBDFD` y como test de
fábrica **`LTC`**.
**Parche C persistente (medido 26-11-2026):** `build/cfw_fbm_sector31_c/libmpr.so` (`831142ae…378e`) hace eso mismo en cada arranque tras `FBM::Init` (guarda por `0xA3699C[10].handle`): `0x2B1DEC` para `(4,3)`/`(0x21,3)` con stub propio + `InitBackupData(6,3)`; la imagen que escribe es idéntica a la de la consola (`6d2ab43a…`) y **persiste** con el `libmpr` de fábrica (`CheckExistSector=0x45`, `BkRead(0x04,3)=0x10100003`, 0 B escritos). Ojo: `0x2B3F7C` **sí llama** al `fn` registrado ⇒ el dummy `0x2B5185` aborta. [Informe del parche C](../reports/fbm-sector31-c-persistente-20261126.md).
**Vía de consola, sin flashear y persistente (1 300 B en `nflasha4`):** `FBM EWBDFD 4 3 0`
y después **`FBM InitB 6 3`** (no usar `LTC 1`: sus escritores son de fábrica y meten un texto de prueba) → idx 10 = `0x31 / h3 / +8=1 / om6` y `BkRead(0x04,3)` pasa de
`0x10100001` a `0`; persiste tras reiniciar porque `FBM::Init` la reabre. El monitor se alimenta por un
anillo en memoria (`X = u32 en libmpr+0xA4FD88`, cabecera `[X]`=lectura `[X+4]`=escritura, datos en
`X+0x10`, 0x400 B, terminador CR), y desde la cámara se deposita con `tools/camera-ptrace/ptcall`
(`sh tools/camera-ptrace/fbm_ring.sh "FBM InitB 6 3"`). La vía `EWBDFD`/`ChgSec`/`CRFB`/`WBI` por sí
solas no crean nada. [Informe](film-pb-1-sub-consola-sector31-20261126.md) · [anillo](film-pb-1-sub-consola-fbm-anillo-20261127.md).
**Vía CFW (alternativa, sin depender del telnet):** parche de 68 B en `libmpr.so` (gancho en `0x7126E6`
→ cueva en `0x93B000`: `FBM::Init` + `CreateSector32(0x31)` + alta manual de la entrada) medido en el
arnés (`idx10 h2 válido1`, `BkRead` `0x10100003`, que el llamante tolera). Paquete **3.95**
`build/cfw_fbm31_pkg395/pkg-3.95/package-3.95/firmware_packed.dat`
(sha256 `61bfcb79…b442a`, auditoría `todo_ok` 22/22, solo cambia `/lib/libmpr.so` de 715 ficheros) y
vuelta atrás **3.96** (`f5283bf9…6c47`). No persiste entre arranques con `libmpr` de fábrica y rota una
página de control de 1 KiB por arranque. [Informe](film-pb-1-sub-fbm-sector31-20261126.md) ·
[paquete](film-pb-1-sub-paquete-cfw395-fbm31-20261126.md).
**Aviso:** crear el sector **no rellena** la base de datos; después hay que dejar que la cámara la
reconstruya (grabar un clip nuevo o el menú de recuperación) y solo entonces probar la reproducción.



**FILM-PB-1 (26-11), «MODO CON MOVIE=0» DESCARTADO para vídeo:** `MemInfo::Type2Mode` (`0x5F699C`) decide el modo solo con `(type, subType)` y `m_systemType` (constante de compilación = 1, escrita una única vez en `0x5F755C`); **no** lee HDMI, tarjeta, batería ni ajustes. Los cinco modos con movie = 0 (0x03, 0x06, 0x12, 0x13, 0x20) son trabajos de **foto** (`Still Rec`, `Still Pb`, `Still Dubbing`, `Still Pb RAW`; 0x13 no se alcanza con `m_systemType=1`) y la entrada en reproducción de vídeo (`0x437A40`–`0x437AC4`, `EnterMoviePbStillRec`) pide `Movie Pb` (`type` de la tabla `0x85AA54`) con reparto nuevo y cambia a **0x0E con 20 MiB**; si el reparto falla aborta antes de montar el reproductor (`0x437AA8`), pero `areaTblMode` ya se escribe antes (`0x5F7C7C`). **No hay ajuste de cámara que fuerce movie = 0.** Corregidos los nombres de modo del informe de la tabla (base real `0x9DF094` `{id,ptr}`, `id 0 = Movie Pb`). Pendiente en cámara: leer `0x9DECAC` / `0xA4F478` / `0xA4F4A8` al pulsar play. [Informe](../reports/film-pb-1-sub-modo-camara-20261126.md).

**FILM-PB-1 (26-11), LOG REAL DE LA CÁMARA — prevalece sobre todo lo anterior:** el dump `analysis/camera-dumps/ram-servicio-20261020/ram_0x80000000.bin`, **anterior al CFW**, guarda el anillo de log del proceso MPR (VA `0x82DF9300`–`0x82DFC400`, 130 líneas). Prueba directa: `SetLoadInfo : TvSystem is NTSC, frameRate 3` ⇒ la cámara es **NTSC** y los clips son 29,97 (el diagnóstico PAL era falso); **ningún IFO se carga** (`MountCmd : Flash Mount Error`, `mp4Ifo faild … 0xB0800001` (=genérico de mp4Ifo), `LoadSub : MP4 Load Error`, `CreateAndLoad Error` `0x31000006` (=`ER_CMD_CONFLICT`, rama por defecto del traductor MMGR; `0x31000007`=`ER_INTERNAL`, `0xA0100003`=comando HD-AVC `0x4E` fallido, `0x32400001`=`ER_FAILED`; `Err RcsBackupTblData` es un fallo de la capa `BkRead`/pack (`0x10100001` = entrada sin reader), **no** de un fichero de `AVF_INFO`, [montaje/IFO](../reports/film-pb-1-sub-mount-ifo-20261126.md) y [sub-rcsbackup](../reports/film-pb-1-sub-rcsbackup-20261126.md)), `LoadExec : Flash Load Error` en AVCHD/XAVC/MP4); y falla también en foto (`[CACHE]BUFFER SIZE TOO SMALL : 00000000`, `Failed to dfs::seek offset=0x0049CE00 errcode=0x0E100001`, `Failed to read errcd=0xC3000101`). El intento de reproducción deja `[AVI][PLAY] AviSeqPlay.cpp Error=[ER_BADARG]`. El `0:02` lo explica `[MprCnv] Warning ResumeInfo Structure Size is different! 64 vs 60`. **Causa material: el IFO no se carga del volumen**; la guarda A falla por lo mismo que la B (`GetInhInfo` con el `mp4Ifo_If` sin *loaded*) y el mutex es el eslabón visible, no la causa. Antes de flashear: miniaturas de foto, otra tarjeta formateada y reproducir sin tarjeta. [Informe del log](../reports/film-pb-1-log-real-20261126.md).

**FILM-PB-1 (26-11), REENCUADRE — prevalece sobre todo lo anterior:** la cadencia no es la causa. Un clip grabado por la propia cámara tampoco se reproduce, «Recuperar BD imág.» no cambia el síntoma, la miniatura no aparece y el vídeo sí se lista. De las dos guardas que pueden producir el `0x1A`, la A (`0x437C0A`) queda descartada con clip propio (comprueba capacidades por bits sobre `[core+0xDB8]` y el desacuerdo `TvSystem` cae en `info[0]`, que no se lee), así que falla la B (`0x437C3C`) en `Mp4IfoIf::GetPlayThumbnailInfo` (`0x6E8430`): esa función no decodifica ni abre el fichero, toma el mutex del `mp4Ifo_If` (`0x5BAD00`, `ifoFramework_Semaphore.cpp`) y si falla devuelve `0xB0100002` sin tocar el MP4. El mutex es try-lock no recursivo y solo puede estar tomado o con handle colgante; un único fallo explica `0x1A` + sin miniatura + duración del índice (`0:02`). Descartados: decodificador H.264 (fuera de Linux, en `av-cam`, fallo posterior a `PbStart`), `av-cam` del paquete (es el de 3.21 + 40 B + tablas de curvas; `vmlinux`/`initrd` idénticos a 3.21), BD/catálogo, NVRAM y parches de la ruta de reproducción. Artefactos: `build/cfw_bypass_guardas/libmpr.so` (dos guardas anuladas), paquete con WBI (un flag) y el 3.21 oficial verificado. [Reencuadre](../reports/film-pb-1-fallo-global-pb-20261126.md) · [ifoFramework](../reports/film-pb-1-sub-ifoframework-20261126.md).
**LUTs propios (26-11) — G116 cierra el bloqueo offline:** el ajuste «LUT» es **solo desde la SD** (`LUT/LUT<n>.cube` o `.LUT`); cueva, máquina de estados y curva viven en la cola libre de G18 (`ZONA_L18` `0x43FB8800…0x43FB8EE0`, curva en `ZONA_T18`) y **ya no se escribe en `ZONA_A`/`ZONA_B`** (T1/BOKS vivas, G107). `LUT-C` cerrado en estático con `scripts/lut/zonas.py` (encuentra las referencias de T1/BOKS y ninguna de las zonas nuevas) y emulación Unicorn byte a byte. Sin tarjeta, fábrica. App web `site/lut/` (GitHub Pages): `.cube` → `LUT1.LUT`…`LUT6.LUT` idéntico al del firmware y previsualización de una foto con la cadena modelada. Siguen: `LUT-A` (M), `LUT-OPT-1` (fotos), `LUT-DE-1` (métrica), `LUT-2C-1` y las pruebas de cámara `LUT-SD-2`/`LUT-T-2` con un build nuevo (**no usar el CFW 3.86 instalado**, que lleva la cueva vieja en T1/BOKS). [G114](../docs/gui/g114-lut-propios-especificacion.md) · [G116](../docs/gui/g116-lut-solo-sd-y-app-web.md).

**FILM-PB-1 (26-11), mecanismo cerrado:** `PlayMovieCmp: MPR::ER_FAILED(0x1A)` sale del manejador de la orden `0x4000001D`, `FUN_00437BC0` (despachador `FUN_00429C38`), por tres caminos: guarda de capacidades (`0x437C0A`, «Pb Disable … dsm get»), contenido no soportado (`0x437C3C`) o traducción del error de `MoviePlayerIf::PbStart` (`FUN_007211B0`). No es timeout, RAM ni demux. Falta discriminar (log de MPR o breakpoints de un solo uso) y cerrar el `0:02` (**corregido 27-11**: `PbTimeInfo` en modelo+0x534; duración 0x5AC, posición 0x594; el catálogo queda descartado y gana la hipótesis del punto de reanudación). [Informe](../reports/film-pb-1-productor-mpr-20261126.md) · [traspaso](../reports/film-pb-1-traspaso-20261125.md).

**FILM-PB-1 (27-11), auditoría del CFW:** el paquete 3.93 `pp` no incluye `libmpr.so` y los 506 B distintos de `libObj` son Picture Profile/Silent (26 rangos en `.text` en los puntos de `patch_libobj_pp*.py`/`patch_libobj_eco.py`, cabecera ELF, seis entradas de descriptores PP en `.data.rel.ro` y `DT_REL`). Ninguna de las doce direcciones de la ruta de reproducción cambia y el mapa de errores `0xFD9248` (`0x1A→7`) es idéntico ⇒ **la causa no es un parche de código**. Quedan estado de arranque (sin `nflasha5`/WBI) y contenido/catálogo. [Informe](../reports/film-pb-1-auditoria-cfw-20261127.md).

**FILM-PB-1 (27-11), nueve investigaciones en paralelo:** quedan **dos guardas reales** (A `GetPlayMovieStatus` `0x60945C`/`dsm`; B `isSupportContent` `0x61A8F0` → `vtable+0x58`) y el motor `AviMMgr::MovieReadStart` `0x608698`; el traductor es ELF `0x7111B0` (6 de 65 536 entradas dan `0x1A`) y `PbStart` `0x307F54` devuelve 0 siempre (la rama `0x437CFC` sería muerta). Índice de películas en la raíz del volumen: `AVF_INFO\AVIN0001.INP` (`.BNP`, `.INT`), `nDuration` en ms; `M4ROOT\MEDIAPRO.XML` es la BD XAVC. El MP4 es conforme al grabador. WBI pierde fuerza (no cubre `av-cam`; el manejador no consulta el modo). Logs: 4 líneas a stdout de `im.elf` (búfer `0x83400000`). Kit probado en seco: `scripts/camera_filmpb1_trace.py`. [Camino final y plan P0–P3](../reports/film-pb-1-camino-final-20261127.md).

**FILM-PB-1 (27-11), causa probable:** el ajuste «Selector PAL/NTSC» no casa con la cadencia de los clips. `AviMMgr::isSupportContent` (`0x61A8F0`) compara `TvSystem()` (`0x1EEFDC`) con `frameRate` (`[msg+0x124]`): con `TvSystem==1` (**PAL**) acepta 24p y 25/50/100/200, con `!=1` (**NTSC**) acepta 24p y 29,97/59,94/119,88/239,76 (enum verificado: 0=24000/1001, 1=24, 2=25, 3=30000/1001…); el resto devuelve 0 → «Invalid TvSystem detect» → `0x437C3C` → `0x1A`. Los clips son 30p y la cámara muestra `1-1-2014` (ajustes reseteados). El ajuste no se expone en el menú de esta cámara (el firmware trae `viewNtscPalSEL_D.uxc` y `global.xdb`, pero el modelo no lo muestra) y el remux con `ffmpeg -r 25 -c copy` borra las cajas `uuid`/`MSNV`: pero `scripts/mp4_set_framerate.py` cambia solo el `mdhd.timescale` conservando las cajas; el clip de prueba `prueba-MAH04198-25p.mp4` (25p, 2 bytes distintos) copiado a la tarjeta distingue PAL de NTSC en un solo clip. [Informe](../reports/film-pb-1-causa-sistema-tv-20261127.md).

**FILM-PB-1 (27-11), NVRAM:** 16 102 propiedades en 64 volcados (20-10 a 22-11); los cuatro valores con forma N/P (`0x115002b`='N', `0x10706b1`='P\x01', `0x3c0412`='P', `0x69007c`='P') son **idénticos en todos**, y ninguna de las 176 propiedades que cambian entre el primer y el último volcado es un selector N/P; `CustomNTSCPALSelection` no tiene id de respaldo. No hay rastro de cambio de sistema de TV: es fijo por firmware/región. [Informe](../reports/film-pb-1-nvram-pal-ntsc-20261127.md).

**FILM-PB-1 (27-11), diagnóstico cerrado — SUPERADO por el reencuadre del 26-11 (la cadencia no es la causa):** cámara PAL con clips NTSC. Enum de cadencia verificado (0=24000/1001, 1=24, 2=25, 3=30000/1001, 4=50, 5=60000/1001, 6=100, 7=120000/1001, 8=200, 9=240000/1001; `0x686A34` y `tbb` de `0x77AF2C`); `TvSystem==1` es PAL. Los siete clips son enum 3 y ninguno se reproduce: solo una cámara PAL lo explica, y una PAL no puede grabarlos. Ambas guardas comparan TvSystem (A `0x437BFA`/`GetInhInfo` `0x67B6E0`; B `0x437C2C`/`isSupportContent` `0x61A8F0`). Cambio de sistema cerrado: `0x01070148`=00 en 62 volcados y el ítem de menú es un stub ⇒ V2 descartada. Arreglo: `scripts/mp4_set_framerate.py` (2 bytes, cajas intactas, fps 25,000000). [Diagnóstico cerrado](../reports/film-pb-1-diagnostico-cerrado-20261127.md).


Contexto operativo mínimo para agentes. Última revisión: **07-11-2026** (E26 R65–R68: rama EFCS de Darwin y auditoría).
No es historial ni fuente de verdad de los pendientes: ver [Responsabilidades](#responsabilidades-documentales).
Versiones íntegras anteriores (nada se borró): [CURRENT-historial-2026-10-31](history/CURRENT-historial-2026-10-31.md)
(bloques E26 R5–R35 y E25 completos) y [CURRENT-historial-2026-10-26](history/CURRENT-historial-2026-10-26.md) (S59–S627).

## Estado global

| Aspecto | Estado | Fuente |
|---|---|---|
| **Cámara** | **Build `pp` 3.93 instalada (24-11-2026, por SWD R48). G107: causa de PP7–PP10/S-Gamut hallada (validador `EnumValueCheck` de `libObj` con listas nativas) y `pp` reconstruida `a5054e6f…`; ids libres que pisaban PP corregidos (`film`/`film_ui` reconstruidas); `ZONA_A`/`ZONA_B` son tablas vivas (ZONA-1). G108: bucle de `iso` = ISO 128000+ guardado + gancho `isInhOn` (pid `0x2f`), medido en el arnés y corregido; validador ISO ampliado; Film/ISO fuera de `ZONA_A`/`ZONA_B`; `iso` `fee2bc4f…`, `film` `727fb352…`. Film (botones pegados) sin causa. G109: mezcla pp+film+exfine+iso≤128000 = build `todo` `fd4d853c0527a41fd782010b281808f190464899b1dfed8bce8512297c52c14e` (auditada, sin instalar). Nada instalado hasta orden del usuario.** |
| **Prioridad** | Obturador electrónico funcionando desde el 3.30 (R54). Abierto: **EFCS activado pierde ≈1,27 ms y sale negro desde 1/1000, también con el firmware de Sony** (R57 §5/§8). R65: Darwin hace `S+0x48 = T − u16[G+0x42]` con EFCS activado; R66: G = NVRAM `0x1850000` (`G+0x42`=3407, sin cambios desde el 20-10); la pérdida viene del lado BIONZ/sensor o de la cortina (E26-R66-RESET); compensación descartada (R69). **`0x30102` no es Darwin** | [R66](../docs/capture/e26-r66-bloques-darwin-en-nvram-1850000.md), [PENDIENTES § E26](../docs/PENDIENTES.md) |
| Recuperación | Cerrada (R49); las vías alternativas se cerraron en el triaje del 07-11-2026 | [R49](../docs/capture/e26-r49-cierre-recuperacion-326.md) |
| Hito del obturador | Electrónico funcionando desde el **3.30** (envío en línea de `pkt[0x0e]` + compuerta de Darwin); 3.35 con la exposición calibrada por el parche de RAM de la app (R56 §7). El 3.23 (B1a) fue el primer hito (T040) | [R54](../docs/capture/e26-r54-paquete-330-envio-pkt0e.md), [R56](../docs/capture/e26-r56-paquete-333-envio-inline.md) |
| Firmware 3.25 (histórico) | Selector + C3-B + Darwin condicionado; su `nflasha3` bloqueó la cámara (R36) | [E25-27](../docs/capture/e25-27-construccion-firmware-integrado.md), [R36](../docs/capture/e26-r36-causa-fallo-325.md) |
| Causa del bloqueo del 3.25 | Formato TPZL de `nflasha3` (R36); corregido en el 3.25c | [R36](../docs/capture/e26-r36-causa-fallo-325.md) |
| Arnés de la UI (G22-B) | **Arranca en la pantalla de disparo** (`view/STLREC`) con botonera completa de la A6000 (tabla física de InfraInput, [T7 §5](../docs/gui/g22-t7-mapa-teclas.md); 13-11-2026). `im.elf` 3.21 corre bajo QEMU + `sonyshim.so` (reproducible: `scripts/gui/harness/setup.sh`); ciclo completo de modelos (`SALVAGE=0`, `ACKQ0=58003f`, `KEYINIT`; §5.18v–w) y `view/GLOBAL_MENU` abierto. **F3 hecha** (§5.18z, 11-11-2026): `+4/+0x10` de `/dev/dmpgles2` son la cola de ejecución (el antiguo aviso reencolaba el trabajo 0); el shim ejecuta relleno y transferencias PICA y `GPUDUMP` + `gpu_raster.py` dibujan el menú principal completo (texto, fotos e iconos; `/dev/ldec` emulado = LZPT, G22-C cerrado). **F4 hecha** (§5.18z′, 12-11-2026): teclas por `INJECT` a `0x7a0020` (DERECHA `0x1af`/0x14, INTRO CEC `0xe000000`/0x1bc) abren y dibujan el submenú «Ajustes personalizados». **F5 hecha** (§5.18z″): `pkg_usr.py` + `OVERLAY2` montan el `/usr` de un CFW; el 3.79 muestra y abre «Picture Profile» y el 3.78 reproduce su cuelgue (`libObj+0x5b6242`). **av-cam conectado** (13-11-2026): `av-cam.bin` corre en la LIRO VM (`scripts/gui/avcam`) y ObjCamera/CAMLIRO recibe sus respuestas reales por `AVQ=` ([puente](../docs/gui/g22-avcam-puente.md)). **E2E-10 CERRADO y E2E-12c CERRADO** (18-11-2026, T51, MEDIDO): la LIRO VM llega sola al estado 2 del secuenciador (`[0x43ede338]=2`, guion 0→2, posición 42) y av-cam contesta `0x3003` seq 15; `tests/test_avcam_ee_start.py` en verde. **E2E-15 desbloqueada (PARCIAL):** la UI prepara la grabación (av-cam acepta `0x4000` EE vídeo, `0xf000`) y llega a «REC», pero `0x3000`/`0x3024` no responden ni hay clip en `PRIVATE/M4ROOT/CLIP`: requieren el pipeline de codificación de vídeo (encoder/muxer/fs) no emulado en la LIRO VM y no se fabrican. Desbloquea VFR-F3, DVR-F3, TCUB-F3, G70-HD120 y Loop Recording. Plan F1–F5. **26-11-2026:** foto y clip reales a la SD desde el botón y desde las teclas de la cámara (disparador/MOVIE) con la numeración de la cámara, galería para ver/importar/borrar/formatear, configurador por pestañas con estado en vivo y auditoría de CFW (`audita_cfw.py`, también desde la pestaña Firmware: contenedor, `/usr` frente a Sony, coherencia y arranque real), modelo de batería/carga/USB con órdenes LIVE `B`/`U`, restauración 4,75→1,22 s y dial con el modo que da el firmware (`OPENVIEWDIAL`); la SD puede llevar `AVF_INFO` (`SD_ESTRUCTURA=1`) pero la reproducción y el recuento siguen abiertos. **G22-OYENTE (26-11-2026, medido):** el reparto del bit 8 de `AppSystem::dispatch` es un **`UtilityManager`** (vtable `libObj+0xfea630`, RTTI `14UtilityManager`) con **8 oyentes y ninguno es una vista**; la tecla llega (con `DESTKEYV=1`) y los ocho la ignoran. Lo que falta no es el destino sino la **traducción del id**: `ViewBase::GetEventId` devuelve `0x150100f2` sin traducir porque la vista solo acciona eventos `0x1306cNNN` (vista `0x6c`). G22-OYENTE cerrado. **G22-ACCION4 (26-11-2026, medido):** la cadena «código de entrada → acción» **existe pero vive en `libScalarDaemon.so`** — `convertViewEventToAB` (`libScalarDaemon+0x13a704`) hace `bic r5,r0,#0xf` y mapea `0x150100f2`/`0x150100f1` a la fila `{0x150100f0→4}` ⇒ **acción 4**; la copia de esa tabla en `viewUnified2+0x3a03d4` es idéntica byte a byte y su lector `viewUnified2+0x1906a8` es **código muerto** (0 ramas, 0 punteros), igual que `ViewBase::transformByTriggerTable` (`libObj+0x1208ec`) y `ScalarView::TriggerTableEvent` (`0x1170e8`, único llamante del traductor); `[View+0x20]` es una función, no una tabla. **Nadie ejecuta la cadena en 3.21**: 0 disparos en las 5 trampas con la tecla pulsada. El interruptor nuevo `PLAYVIEW=1` sí obtiene `accion=4` y `openView(view/INDEX_PLAYBACK,0)` del propio firmware, pero en un invitado restaurado sin OSD la vista no se instancia (diff PNG 0,000 %); abierto **G22-ACCION4-FALLA** (validar en arranque con OSD) y **G22-ACCION4-TRIG**. Plan F1–F5 | [G22](../docs/gui/g22-arnes-ui-qemu.md), [g75](../docs/gui/g75-arnes-e2e-objetivos.md), [captura](../docs/gui/g22-emulador-uso.md), [auditoría](../docs/gui/g22-auditoria-cfw.md) |
| **Monocromo real (G118, 02-12-2026)** | Construido offline, sin cámara (MONO-1). El Color Mode B&W deja de ser un efecto: tipo 8 → id `0x1b` → matriz pancromática `0x12` (filas iguales `306/601/117`, BT.601 ×1024) ⇒ R'=G'=B' en el ISP ⇒ `Cb=Cr=128` exactos; el JPEG no tiene croma. 5 pruebas nuevas + `test_g27_color_core` (4) en verde; sobre `DSC03085.JPG` real `max abs(Cb−128)=max abs(Cr−128)=0`, −45 % de tamaño, luminancia intacta. Cierra la base de FILM-5 | [G118](../docs/gui/g118-modo-monocromo-real.md) |
| Repos externos (E26-R90, 28-11-2026) | 7 repos auditados en `references/external/` (ignorados): DFE/REGULUS nuevo (RafalB82); gamma ISP `0xF3215300`/matriz `0xF321550C` verificadas en hardware (voxivoid) **y en nuestro `av-cam` 3.21** (destino/tamaño/7 llamadores, `test_e26_r90_isp_ext.py`); `CameraEx` presente en la 3.21; `__libc_dlopen_mode` `0xc37cc` portable; a6k compila/provisiona y captura JPEG 6000×4000; bionz compila/arranca sin volcado, reproduce una foto de la SD (`JPEG decode 6000x4000`) y pasa 2947 tests (corpus `avcam-map` A6400 añadido en HEAD). DFE: 83 nombres aplicados en Ghidra (83/83) y mapa verificado en `dfe.bin` (`test_e26_r90_dfe.py`). Nada probado en nuestra cámara | [informe](../docs/capture/e26-r90-repos-externos.md), [índice](../references/external/README.md) |
| Revisión externa R91 (29-11-2026) | Segunda lectura solo documental: nuevo y accionable es la etapa ISP de croma `0x156ac/0x156b0/0x156bc/0x156c0` y nitidez `0x15c14/18` (G23/G92 no la modelan; `E26-R91-ISP-SAT`), el contrato `CameraEx` (gamma 1024, matriz Q10, WB LB/CC, `release()`), el modelo de captura a6k (CAIF/pool/DFE/PRE/PPU/ZMA/ZIMA) y el método `avcam-map` A6400 (no sus direcciones). Darwin/EFCS/recuperación/DFE son duplicados o ya están incorporados | [informe](../docs/capture/e26-r91-comparativa-informes-externos.md) |
| Pregunta original (S51) | Exposición totalmente electrónica a resolución completa: A=NO, B=NO, C=NO en estático; superada en la práctica por el parche de Darwin (3.23), cuya exposición por filas tiene el límite medido de E25-10 | [S51](../docs/capture/s51-decision.md), [E25-10](../docs/capture/e25-10-exposicion-por-fila.md) |
| **Eye AF (carril H)** | **Dentro del CFW (28-11, vía elegida por el usuario: «nada de app»)**: 2 B en `av-cam` `0x437b723c` `38d1`→`00bf` (`bne`→`nop`) para que **cualquier modo de área** use ojo2→ojo1 del detector propio; lo aplica `scripts/e25_27/build.py::apply_patches` (`scripts/cfw/eye_af_patch.py`), así que el `nflasha3` del CFW ya sale con Eye AF, sin APK. 7 pruebas del parche + 27 del constructor en verde; contenedor cambia el bloque comprimido 39 además de 0/48/57. Nativo verificado (26-11): detector `Camera::FC::Drv::ProcessEdt`, ojo→área `0x437b7598`→`0x437b7200`, pero sólo al responder a una petición de AF (de ahí lo del disparador) y con caducidad por temporizador; la A6300 añade `CPafStateEyeFocus`, ausente aquí. `EYE_START_AF` es Eye-Start AF (visor), no Eye AF. Alternativas entregadas: bucle en el PC y app `ar.eyeaf` (descartada). Sin instalar: la prueba física exige autorización. [Informe](../docs/capture/eye-af-cfw.md) | | Cifras | 4 427 pruebas colectadas en local; CI (sin firmware): 918 pasan, 2 310 omitidas. Censo de etiquetas 372/372 (100 %, mide documentación). 295 sesiones S con informe (numeradas en paralelo hasta S630; no son 630 sesiones) y 84 informes de fase E. Planes físicos con prueba 12/24 (P1–P24). Registro T001–T056 (53 filas) | [estado.json](audit/estado.json), [tablero](https://nicolvus.github.io/a6000-fw-decomp/progress/) |
| Cifras | 4 427 pruebas colectadas en local; CI (sin firmware): 918 pasan, 2 310 omitidas. Censo de etiquetas 372/372 (100 %, mide documentación). 295 sesiones S con informe (numeradas en paralelo hasta S630; no son 630 sesiones) y 84 informes de fase E. Planes físicos con prueba 12/24 (P1–P24). Registro T001–T056 (53 filas) | [estado.json](audit/estado.json), [tablero](https://nicolvus.github.io/a6000-fw-decomp/progress/) |
| Binarios publicados | Release GitHub `fw-3.23-3.24` (01-11-2026, a petición del usuario): `.dat` del 3.23 (instalado, T040) y del 3.24 (recuperación, solo offline). Release **`fw-3.25c-experimental`** (*pre-release*, R45): 3.25 corregido `d64ad6e3…` (**nunca instalado**) + 3.26 de vuelta atrás (un paquete 3.26 de recuperación sí se instaló en la cámara del autor, R49). No están en el árbol de git | [R8](../docs/PENDIENTES.md), [R45](../docs/capture/e26-r45-firmware-325c-experimental.md) |

## E26 — recuperación (todo offline)

| R | Resultado vigente | Informe |
|---|---|---|
| R1–R4 | Identidad del FDAT 3.25, comparación TPZL (fases A/B/C), Loader3 candidato, placa SY-1028 | [E26-RECOVERY](../docs/capture/e26-recovery.md) |
| R5–R7B | Loader3 de 128 KiB (recorte no íntegro), BLDR die0/plane0, INFO6 sin fuente; COLD fallido = bucle LED; escrituras NAND solo desde Linux | [R5](../docs/capture/e26-r5-loader3-servicio.md), [R6](../docs/capture/e26-r6-recuperacion-bionz.md), [R7](../docs/capture/e26-r7-recuperacion-estatica.md), [R7B](../docs/capture/e26-r7b-recuperacion-prelinux.md) |
| R8–R9 | Receptor serie del BootROM: tipo 0 = escritura RAM arbitraria, `0xFFFF` = salto (`0xc000500C`); CRC-32 reflejado `0xEDB88320`; eSRAM 1 MiB ejecutable (emulado) | [R8](../docs/capture/e26-r8-bootrom-uart-boss.md), [R9](../docs/capture/e26-r9-bootrom-ram-execution.md) |
| R10, R19 | USB Charger `054c:0994` = Darwin; HID solo Input, sin canal de escritura → descartado como vía | [R10](../docs/capture/e26-r10-usb-charger-recovery.md), [R19](../docs/capture/e26-r19-darwin-usb-static.md) |
| R11, R29 | Pinout CN4001 (19 pines) y CN4906 (18; BIONZ+Darwin combinados); `BOOT_SERIAL_IN` → Multi pin 9 vía `CM4002/CM4003` (montados por convención) | [R11](../docs/capture/e26-r11-bootrom-uart-physical-access.md), [R29](../docs/capture/e26-r29-pinout-cn4001-cn4906-completo.md), [R19/R20](../docs/capture/e26-r19-r20-cierre-estatico.md) |
| R12–R14 | LED 3+2 = −302 de **Loader3** (BOS o CFG); tiempos con reloj de 4 MHz; RAMCFG y FAT cumplidos por 3.21 y 3.25 | [R12](../docs/capture/e26-r12-bootrom-static-audit.md), [R13](../docs/capture/e26-r13-led-error-provenance.md), [R14](../docs/capture/e26-r14-ramcfg-bos-analysis.md) |
| R15–R17, R27–R28 | Loader3 acepta el residuo TPZL (solo avisa); el ARM7 escribe el residuo en el LDEC y nadie lo lee; semántica de silicio indecidible sin hardware (decisión C); sin muestras públicas de TPZL | [R15](../docs/capture/e26-r15-tpzl-custom-fw325.md), [R16](../docs/capture/e26-r16-ldec-hardware-audit.md), [R17](../docs/capture/e26-r17-arm7-ldec-segment-analysis.md), [R27](../docs/capture/e26-r27-arm7-isr-geometria.md), [R28](../docs/capture/e26-r28-tpzl-busqueda-externa.md) |
| R20–R23 | BootROM completo: selector `MODEREG` (`0xf2915010`) bit 0, GPIO4.21/22; receptor 8O1 ~16 000/~47 600 baudios; 57 rutinas, 109 pasos de traza, 25 códigos | [R20](../docs/capture/e26-r20-bootrom-selector.md), [R21](../docs/capture/e26-r21-bootrom-rx-serie.md), [R22](../docs/capture/e26-r22-bootrom-mapa-completo.md), [R23](../docs/capture/e26-r23-bootrom-flujo-completo.md) |
| R24–R26 | Loader2 247/247 y Loader3 674/674 funciones con rol; `\updater\mode` en `nflasha2` es condición necesaria de la cadena especial; `LD3:<<KEY>>` = clave de batería, descartada | [R24](../docs/capture/e26-r24-loader2-completo.md), [R25](../docs/capture/e26-r25-loader3-completo.md), [R26](../docs/capture/e26-r26-updater-mode-y-clave-pwric.md) |
| R30 | Fase A cerrada, B acotada (byte 0x32 no observado), C: con Done la cámara tiene exactamente el `nflasha3` del 3.25 | [R30](../docs/capture/e26-r30-updater-done-boundary.md) |
| R31–R33 | Bit 0 = `BOOT_MAIN`/`CL1000`; **valor real `MODEREG[15:0]=0x0003`** (23 volcados): el arranque normal pasa por la ventana serie con clave; la clave está en `nflasha0` (sector `0xc00` no borrado; validez y valor desconocidos) | [R31](../docs/capture/e26-r31-bootmain-bit0-cierre.md), [R32](../docs/capture/e26-r32-moderreg-valor-real.md), [R33](../docs/capture/e26-r33-veracidad-clave-nflasha0.md), [KEYTABLE](../docs/capture/e26-r20-keytable.md) |
| R34–R35 | `serial_entry` sin bucle de reintento (corrige R23 §2); `serial_receiver` recibe varios paquetes por llamada | [R34](../docs/capture/e26-r34-serial-entry-flags.md), [R35](../docs/capture/e26-r35-serial-receiver-multi-paquete.md) |
| R36 | Causa del −302: formato TPZL del 3.25 (residuo descartado por Loader3; registros ≠ 16 × 4096); 3.23 vs 3.25 = solo Darwin + `nflasha3`; corrige R16/R17 (residuo) y la recomendación «alinear a 512» | [R36](../docs/capture/e26-r36-causa-fallo-325.md) |
| R37 | Cierre estático: solo `\updater\mode` (en `nflasha2`) lleva al actualizador de `nflasha1`, que no lee `nflasha3` (corrige R26 §1.2); paquete **3.26** listo (3.24 ya no sirve); UART de Loader2/3 apagada por `Backup[0x510015]=0`; Darwin 3.25 sin comportamiento nuevo al encender | [R37](../docs/capture/e26-r37-cierre-estatico-recuperacion.md) |
| R38 | Guard de `sauu`: compara con `\updater\dat4` (`comp` = firmware válido); `CompleteUpdate` escribe la versión del FDAT → tras el 3.25 hace falta ≥ 3.26. Loader3 solo pide la entrada corta `MODE` (0 B); en el volcado basta 1 byte (entrada borrada, sector 132 de `nflasha2`); sin LFN persiste tras sesiones fallidas (corrige R37 §2) | [R38](../docs/capture/e26-r38-guard-y-entrada-updater.md) |
| R39 | Fallo del 3.25 reproducido en emulación (Loader3 + ARM7 reales, LDEC modelado: 361/369, Sony/corregida 0); `nflasha` lógico de MuMin → el byte de `MODE` no se escribe con lector externo, hace falta escribir desde el BIONZ; `MODE` persistente por FUENTE; guard USB sin batería; clave quizá legible en SRAM `0xc0001200` | [R39](../docs/capture/e26-r39-estatico-profundo.md) |
| R40 | JTAG/SWD del BIONZ: ningún cargador previo a Linux toca el DAP CoreSight (0xf2710000); `defconfig` `ice_*` de Sony arrancan bajo depurador; tras −302 la CPU no se apaga (bucle de LED sin `wfi`, ventana indefinida). No añade vía nueva sobre R5/R6/R29: falta población de R4911/R4912 y el eFuse de seguridad, no legibles estáticamente | [R40](../docs/capture/e26-r40-jtag-swd-bionz.md) |
| R41 | Caminos estáticos restantes: `c01f379a` = consola serie de Loader3/Loader2 (`beast`, `ldump`), solo lectura y muda con `Backup[0x510015]=0` (corrige R13/R37 §4/R40 §6); espera `CFG:Wait ICE` por GPIO 14.17 antes del −302 (bola no determinable). La consola usa la UART0 a 115 200 8N1 y su RX no llega al Multi (`R4002` XX). Ninguna vía nueva sin acceso físico | [R41](../docs/capture/e26-r41-caminos-estaticos-restantes.md) |
| R42 | Búsqueda en GitHub (sin hallazgos nuevos aplicables al CXD90014) y lectura directa del esquema (no el `.txt` OCR, que pierde la hoja): bolas de JTAG/eFuse/SWD, `FUSE_EN` atado a VDD, `NTRST` = neto `XRESET_CR` = entrada `XRESET` del propio chip; cobertura de GPIO verificada sobre el manual completo | [R42](../docs/capture/e26-r42-busqueda-externa-y-esquema-jtag.md) |
| R43 | Cierre estático de `CL1000`/`BOOT_MAIN` (bit0): el GPL de Sony no define su polaridad (solo nombra el bit1); trazado vectorial (`pdftotext -bbox`+`pdftocairo -svg`, sin OCR) de la hoja CLK BOOT muestra que `CL1000` no tiene salida hacia el conector Multi — sin atajo externo, sigue siendo físico interno. Efecto lateral: `BOOT_SERIAL_IN` (bit1) llega al pin **10** de CN4001, no al 9 (corrige R11/R19/R20/R29) | [R43](../docs/capture/e26-r43-cl1000-sin-acceso-externo.md) |
| R44 | La comprobación de clave es una sola palabra de 32 bits comparada en una instrucción (`ldrd`+`cmp`), sin canal lateral; `error_blink` es un bucle infinito (exige apagar/encender por intento) → **fuerza bruta descartada**. Mejor vía ya conocida (R20/R23): `GPIO4.22!=0` evita la clave por completo. Reabierto el pin físico de ese bit con el método de R43: sin cierre, candidato débil `GPIO_SB_5`/bola N8. Sesión REA de `av-cam.bin` (§6): la asignación banco/bit de las 26 funciones que leen GPIO depende de la base de datos de propiedades de Sony (IDs opacos) — bloqueado por el mismo límite que `E1` | [R44](../docs/capture/e26-r44-gpio4-bit22-busqueda-pin.md) |
| R45 | 3.25c: mismo BIONZ/Darwin que el 3.25, `nflasha3` con forma de Sony; constructor endurecido (`_splice`, máx. 126 sectores como Sony; el de R36 daba 129). 30/30 sobre el `.dat` final, emulación 0/369 fallos; publicado como *pre-release* experimental y teórica | [R45](../docs/capture/e26-r45-firmware-325c-experimental.md) |
| R46 | Procedimiento físico planeado para SWD al BIONZ (sin osciloscopio): materiales, fases F1–F9, criterios de parada. R4911/R4912/CN4906 confirmados sin montar | [R46](../docs/capture/e26-r46-procedimiento-fisico-swd.md) |
| R47 | Primer contacto SWD real: DPIDR/APs leídos, RAM volcada, `halt`+registros confirman −302 en registros; cadena de puntos de parada hasta el arranque 2 confirma físicamente que P2 (`CFG_E:Load file`) falla al cargar `\sabin\idt_cam.bin` de `nflasha3` (§15) | [R47](../docs/capture/e26-r47-primer-contacto-swd-lectura-ram.md) |
| R48 | Plan de entrada al actualizador sin escribir NAND (forzar `r0=0` en `chk updater` por SWD); P0/P1 preparados; primer intento de instalación del 3.26 cortado al 45 % (`0x1063`, NG de Darwin) | [R48](../docs/capture/e26-r48-plan-recuperacion-actualizador-swd.md) |
| R49 | **Cierre:** script corregido para el arranque único real; P1 ejecutado con éxito, reintento de instalación completo (`CMD_COMPLETE`). **Cámara recuperada, firmware 3.26 confirmado** | [R49](../docs/capture/e26-r49-cierre-recuperacion-326.md) |
| R50–R64 | Paquetes 3.27–3.38; obturador electrónico funcionando desde el 3.30 (envío en línea de `pkt[0x0e]`); EFCS activado negro desde 1/1000 incluso en el 3.37 de Sony; NVRAM, NAND y Darwin descartados como causa; marca EFCS `pkt[1]` 0x02/0x40 | [R54](../docs/capture/e26-r54-paquete-330-envio-pkt0e.md), [R57](../docs/capture/e26-r57-paquete-336-darwin-eq1.md), [R58](../docs/capture/e26-r58-auditoria-nvram-nand-calibracion.md), [R63](../docs/capture/e26-r63-swd-efcs-on-off.md), [R64](../docs/capture/e26-r64-darwin-marca-efcs.md) |
| R65 | `t` = 0 al arrancar; tiempos de Darwin en µs; con EFCS activado `S+0x48 = T − u16[G+0x42]` y cierre con `B+0x8a`/`B+0x86` según la rama (R68: las ramas no explican la pérdida) | [R65](../docs/capture/e26-r65-darwin-efcs-on-resta-g42.md) |
| R66 | B/G de Darwin = NVRAM `0x1850001`/`0x1850000` (no `0x30102`, corrige R58 §13 y R61–R65); idénticas en 28 volcados; temporización de Darwin continua → la pérdida no es de Darwin | [R66](../docs/capture/e26-r66-bloques-darwin-en-nvram-1850000.md) |
| R67 | Con EFCS, Darwin baja P4C (`CA_1ST_CURTAIN_START`, flanco hacia BIONZ `SENS_B`/`GPIO_9`) y `T − 3,4 ms` después suelta P4E (`2ND_CURTAIN_MG`); la pérdida está en el retardo flanco→reinicio (BIONZ/sensor) o en la cortina; prueba pasiva E26-R67-GPIO9 | [R67](../docs/capture/e26-r67-eventos-a-b-p4c-p4e.md) |
| R68 | Auditoría de R65–R67: corregidos la explicación del negro (R65 §3), `0x30102` en R65, la saturación de B86 y esta tabla global; cuatro afirmaciones rebajadas a INFERENCIA | [R68](../docs/capture/e26-r68-auditoria-r65-r67.md) |
| R69 | Revisión de R56–R64: notas de corrección en R58/R61/R62/R63/R64 (`0x30102` y `0x30100` no son bloques de Darwin; `t` = 0); B (P4E ← 1) suelta la segunda cortina y la separación A–B no depende de `ip`; B86 descartado | [R69](../docs/capture/e26-r69-revision-informes-efcs.md) |
| R70 | P4C sube en la preparación (`0x1811a`) y se rearma después (`0x28dc5`, acción 0x14): A siempre genera el flanco en Darwin. `ip` (`0x237cc`) no toca líneas de cortina; `0x182d8` usa `G+0x42` solo en plazos largos. Sin pendientes estáticos del problema EFCS |
| R71 | Medida SWD de los GPIO del BIONZ (42 disparos): fin de exposición (`b0.8↓`) sigue a B; lectura `b7.21` ≈ 66 ms; a 1/1000 el BIONZ hace lo mismo con EFCS activado y desactivado. P4C sin identificar; siguiente: analizador lógico |
| R72 | NVRAM `0x30087+0xa0..` → `record+0x156` solo con EFCS (90 líneas ≈ 1,37 ms; posible palanca sin código); `[0x20000050]` de Darwin viene del cargador. Pendientes E26-R72-30087 y -DARWIN-CFG |
| R73 | Corrige R72: `0x30087` va a StillInfo+0x2b4 (procesado en Linux), no al sensor. Ganchos de `sl` = variables de depuración del grupo 2. Sin fuente estática por unidad en el BIONZ |
| R74 | **Conclusión final:** causa física. El BIONZ no depende de T en el EFCS oficial y la pérdida sigue a `B − A` de Darwin. Pruebas físicas en E26-R74-FISICO; compensación opcional `0x1850001+0x86` = 1256 (E26-R74-COMP) |
| R75 | **Verificación de R74 y Darwin:** R74 §2–§3 verificados (14 lecturas de `0x30097+0x15`; clase 3 fija por tres vías). Darwin sin mecanismo que dependa de `B − A` (P4E 5 ms fijo). **Corrige R74 §4:** la pérdida es función de `B − t0` (retardo de B desde el armado), no del flanco A. Pendiente E26-R75-T0 |
| R77 | **Preparación y P4D:** P4C ← 1 (`0x17cee`) primero; con EFCS y tipo 1/2 el único P4D ← 1 de la captura va tras el armado (`0x190fc → 0x199b8 → 0x1ffce`) con retardo de configuración fijo, sin T; preparación→0x1f solo medible. Corrige R75 §2.3. [R77](../docs/capture/e26-r77-preparacion-p4d-orden-temporal.md) | `test_e26_r77_preparacion.py` |
| R78 | **Límites de R77 cerrados:** `0x1e4aa/c2/f6` = seguir/retener/ceder; 09/0a/13/14 gobiernan la máquina S `0x28dd4` (sin P4C–P4E ni T; P4B solo por error de vigilancia); `0x1fee2` solo por `0x1984e` (4 raíces). [R78](../docs/capture/e26-r78-cierre-limites-r77.md) | `test_e26_r78_limites_r77.py` |
| R79 | **Restos de R78 cerrados:** `0x295c4` = evento `0x16` (cola 2, paquete `0x31` del host, fuera de la captura); `0x25b70` = lista de arranque; 04–06 de S avanzan (stubs), `0x2f` espera bandera externa; sin T ni P4C–P4E; reejecución de S fuera de la imagen. [R79](../docs/capture/e26-r79-cierre-restos-r78.md) | `test_e26_r79_restos_r78.py` |
| R81 | Parche Darwin con tabla EFCS (R76) BLOQUEADO (levantado en R82): el cave `0x13d5a` está en la función viva `0x13d58` (`bl` en `0x1516c`) y no hay ≥ 40 B libres en la imagen; la vía NVRAM (a) sigue disponible | [R81](../docs/capture/e26-r81-auditoria-opus-parche-efcs.md) |
| R82 | **Parche EFCS v3 en sitio:** el prefijo `0x18d6e..0x18e0f` (162 B) se reescribe con la tabla `c(T)` integrada (`G+0x48`, 14 × `{s16 T−G42, u16 c}`), mismo tamaño y sin hueco; equivalente al original (1 M estados + 786 k combinaciones, modelo a mano, oráculo con cave anexado). Volcados NVRAM `B86 = 1256` / `G42 = 2157` listos sin escribir (E26-R82-NVRAM). Anexar (C): el actualizador admite hasta 246 023 B, el cargador solo se decide en cámara. Sin hueco ≥ 40 B (B). Pendiente en cámara: E26-R82-CAMARA | [R82](../docs/capture/e26-r82-parche-efcs-v3.md) | `test_e26_r82_parche_efcs_v3.py` |
| R83 | **Informe final EFCS negro:** no es firmware ni datos (alta); causa física más probable (media); parche v3 de Darwin listo sin instalar, útil de 1/1000 hacia abajo. Siguiente: pruebas físicas y prueba NVRAM con autorización |
| R85 | Fotos DSC03749–03779: pérdida EFCS real ≈ 1,0–1,16 ms → tabla calibrada R85b `analysis/e26-r85/tabla-r85b.json` (11 tripletas 1/4000…1/60; media ±4 %; EFCS uniforme solo hasta 1/500); **Silent sin calibrar en el CFW** (`av-cam` 3.73/3.75 sin ShutMode 0 + `r5`): +3,5…+5,5 EV a cualquier velocidad; solo el parche RAM por disparo lo nivela | [R85](../docs/capture/e26-r85-calibracion-fotos-3749-3779.md) |
| R86 | **CFW 3.76** (3.75 + Silent calibrado en `av-cam`: ShutMode 0 + `r5` desde Tv, enganche `0x438c82fe`, cueva `0x43FB7E00`; emulado) y tabla EFCS R86 (solo 2.ª tanda); ambos sin instalar/escribir (E26-R86-INSTALAR) | [R86](../docs/capture/e26-r86-cfw-376-tres-modos-nivelados.md) |
| R87 | Silent del 3.76 inerte (condición `cap+0x41d` = 0); corregido y recalibrado (E = 17,135 µs·n + 564 µs, validado en RAM 0,93–1,10 de 1/1250 a 1/50) en el **CFW 3.77** (sin instalar); tabla EFCS R87; disparo remoto con RemoteShutter v9b (`/mode`, no usar solo RAW) | [R87](../docs/capture/e26-r87-disparo-remoto-y-recalibracion.md) |

**Conclusión operativa:** la recuperación física se completó por SWD (R46–R49): se forzó la entrada al actualizador de fábrica sin
escribir NAND ni memoria (solo un registro de CPU durante el arranque), y el actualizador oficial de Sony instaló el 3.26, que
restauró `nflasha3`. La cámara arranca en modo normal. Pendiente solo retirar la sonda y decidir si se retoma el obturador electrónico.

## Obturador — hallazgos que siguen vigentes (VERIFICADO salvo nota)

- **Darwin gobierna el obturador y la energía** (`DD_ON1/2/3`, E24-01); bootloader propio en `0x0–0x41ff` (E24-02). Ningún Darwin defectuoso
  tiene recuperación demostrada (E24-04, E25-04). Base ROM `0x4200`.
- **B1a**: `0x1fe6a: 28 46 → 0a e0` fuerza la compuerta `0x1fe66` a 0 → lista `[0,7,8,9,10]` sin motor en captura ni rearme (E24-05, E25-02).
- **Exposición sin cortina** (E25-10): fila `i` = T + ≈7 ms + 15,2 µs·i; con ShutMode 0 la integración es uniforme y vale (4219 − `r5`) × 15,2 µs (T046/T047).
- **Productor nativo** `0x4383fa40`: `r5`, ShutMode 0 y `svd` desde Tv/período/VTS; emulado ±1 línea frente a T047 (E25-15/16). VTS real de foto 4176 (T053).
- **Selector EFCS/Electronic + C3-B** (E25-24b/25/26): `cap+0x41c → pkt[0x0e] → S+0x3e`; enganche `0x438c82fe`, cueva `0x43541840`; verificado offline, nunca físicamente antes del 3.25.
- **Captura BIONZ↔Darwin** (E24-05a…h-4): ID `0x0c` arranca la máquina de 49 estados; fin = Darwin→BIONZ `0x0e`; P29/ADC-A/ADC-B sin bloqueo demostrado.
- **Silent A7S**: LIRO `0x40e3` → `+0x250` bit `0x20`; la A6000 no tiene ese selector (S401/S402). Ausencia estática ≠ incapacidad de hardware.
- **RecordStill/RecordImage** A6000 ≡ A7S salvo logs; cola `0x40193` trazada; origen del local 4/2 de `ModelScalarPb` sin resolver (E1, `NO_VERIFICADO`).

## Correcciones fundamentales (no reutilizar las versiones previas)

Trazabilidad completa: [CORRECTIONS](../docs/CORRECTIONS.md) y [STATE § Conclusiones corregidas](../docs/STATE.md).

- E26: R41 corrige R13/R37 §4/R40 §6 (consola serie en el bucle de error); R13 corrige R12 (el LED es de Loader3); R21 corrige los baudios de R8/R9/R11; R29 corrige el pinout de R11; R32 corrige «bit 0 = 0 en uso
  normal» (R20/R23); R33 corrige R23 §1; R34 corrige R23 §2; R11 corrige eSRAM 16 MiB → 1 MiB y R9 el CRC «0x07» de R8.
  R43 corrige R11/R19/R20/R29: `BOOT_SERIAL_IN` llega al pin 10 de CN4001, no al 9.
- S401 negaba el manejador LIRO `0x40e3` en la A7S: sí existe (S402). `0x90b248` es RecordImage, no RecordStill.
- Destinos BL `0x7484dc`/`0x755af8` (S382) y MOVW/MOVT de `0x40193` (S384) eran falsos. Sesgo `+0x58` de S303rev1/S304/S305 corregido.
- Carril B: S325 (posición→columna), S329 (bases T2/T3), S331 (`obj+0x2b4` = flag de log), `0x43fef404` = ids de `Camera::Lens::ODL`.
- Cadenas ≠ funcionalidad (S168, S172). S605–S627: siete gemelas erróneas y 13 textos truncados. SetImageWrited = `0x6108/0x1007`.
- E23 «`0x1fe66`→0 no desactiva el rearme» superado por E24-05. El «límite de ~65 ms» es de la ruta manual `r5`, no del firmware (E25-17).

## Decisiones técnicas vigentes

- **REA primero**, Ghidra histórico (`silent-liro.gpr`, readOnly) como respaldo; una consulta vacía de REA no prueba ausencia. Una sola
  sesión `session_daemon.py` + `q.py`; verificar lo decisivo contra bytes ([STATE § Política](../docs/STATE.md)).
- Ningún acceso físico, flasheo ni escritura en la cámara sin autorización expresa para ese caso concreto. Backup NVRAM y fila T0NN antes de cualquier prueba.
- Commit convencional por fase con PENDIENTES en el mismo commit; push a `origin/main` tras cada fase; nunca firmware, binarios de Sony ni datos personales.

## Pendientes activos prioritarios (autoridad: PENDIENTES; triaje del 07-11-2026 y R69: quedan 13)

| ID | Estado | Qué falta |
|---|---|---|
| E26-R74-FISICO | ABIERTO (R74: causa física; pruebas: sonda, flex CN4900, batería, obturador) | La pérdida (≈1,27 ms; negro desde 1/1000) no viene de Darwin. Procedimiento listo (R69 §4): leer por SWD si llega el pulso de P4C (`CA_1ST_CURTAIN_START`) al BIONZ; después, continuidad o analizador lógico | R75: referencia `B − t0`, ver E26-R75-T0.
| E25-11 | ABIERTO (consolidado) | Llevar al firmware la corrección ShutMode 0 + `r5` que hoy aplica la app; velocidades > 1/300 y < 1/15; validación en cámara |
| E26-R49-SONDA | ABIERTO (físico) | Retirar los hilos de R4911/R4912 (antes, ejecutar la lectura de E26-R66-RESET, que los usa) |
| R1 / R7 | PARCIAL / BLOQUEADO | Copia externa del respaldo; commits antiguos en `refs/pull/*` de GitHub (requiere al soporte de GitHub) |
| DOC-SITIO-EN | ABIERTO (decisión del usuario) | Sitio de Pages solo en español y con el hito 3.23; traducir/actualizar o dejarlo así |
| G2–G8 | ABIERTO | Carril de interfaz, independiente del obturador |
| OG-1…OG-7 | EN CURSO (25-11-2026, [G112](../docs/gui/g112-opengate-video-3-2.md), [G113](../docs/gui/g113-opengate-video-parche.md)) | Open gate en vídeo: 6000×4000 grabando **descartado** (sensor 14,98 Hz); única vía de firmware **1440×960** (el validador `FUN_4391c540` mata 1920×1280); el sensor ya lee 3:2 de altura completa en `0x03` (2000×800, solo Live View). Alternativa de riesgo cero hoy: timelapse 3:2 6000×4000. G113: open gate implementado en estático (alto 3:2 a 24p y 60p, raster 1440×960, pedido del formato forzado) y build `og` 3.96 `eb0c0481…` auditada 29/29; sólo queda la validación física (OG-8) |
| USB-CARGA-1/3 | ABIERTO (23-11-2026) | Ni la A6300 carga encendida. `USB_CHG_IC_SET` (0x0d20/0xa0) llega a Darwin; la prueba con cargador de pared **no aplicó la orden** (`adjstctl` repite la secuencia 1 y Darwin la descarta, `res 0x88`). Bien aplicada: 10 min 48 → 50 % (≈ +0,18 %/min; `normal` ≈ −0,5 %/min): primer indicio de carga real encendida. Una prueba anterior colgó el Linux a los ~13 min. Ver [usb-carga-encendida](../docs/capture/usb-carga-encendida.md) |

## Bloqueos y límites de evidencia

- Sin sembrar funciones Thumb a mano, REA no cubre `0x437…`/`0x438…`; usar Ghidra histórico para verificar bytes.
- Valores en ejecución (rectángulos `[EXL]`, Backup `0x3000b`, `params[+9]`, activación de RecordImage) no salen del binario.
- `nflasha0`, INFO6 (die0/plane1/block2) y el arranque de Darwin no están en ningún respaldo.
- Censo, número de pruebas y sesiones miden documentación y verificadores, no funcionamiento en cámara.

## Protocolo de sesión

**Al empezar:** `AGENTS.md`/`CLAUDE.md` → este archivo → pendientes relevantes en [PENDIENTES](../docs/PENDIENTES.md) → solo los informes
necesarios (`scripts/knowledge/search.py`, [INDEX](../docs/INDEX.md)).
**Durante:** `knowledge-navigation`; `contradiction-audit` antes de reutilizar un hallazgo; marcar `VERIFICADO` / `INFERENCIA` / `NO_VERIFICADO`.
**Al terminar (en este orden):** informe en `docs/capture/` (+ prueba/evidencia) → fila de PENDIENTES → [STATE](../docs/STATE.md) si cambió una
conclusión → este archivo solo si cambió el contexto mínimo (≤ ~150 líneas; **sin bloques por sesión**: una fila en las tablas de arriba) →
una entrada en [PROGRESS](PROGRESS.md) → `python scripts/knowledge/build_subsystem_index.py` y `knowledge-maintenance` → commit y push.
El README solo cambia si cambia el estado global (tabla «Estado técnico actual» o «Último cierre»).

## Responsabilidades documentales

[README](../README.md) portada pública · **este archivo** contexto mínimo · [STATE](../docs/STATE.md) conclusiones y límites vigentes ·
[PENDIENTES](../docs/PENDIENTES.md) tareas (única fuente) · [PROGRESS](PROGRESS.md) historial cronológico ·
[INDEX](../docs/INDEX.md) informes por subsistema · `docs/capture/` informes · `analysis/` evidencia · `tests/` verificadores ·
[subproyecto](../projects/electronic-shutter/README.md) 
