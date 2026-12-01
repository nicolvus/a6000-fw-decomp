# FILM-PB-1 — Escalera BIS emulada: la WBI se sella en el PC

29-11-2026. Reproducción: [`analysis/emu-escalera-20261129/`](../analysis/emu-escalera-20261129/README.md).
**MEDIDO** = ejecutado en el emulador; nada se ha ejecutado en la cámara.

## Resultado

- **Escalera completa en el PC**, con el kernel y el userland de Sony sin tocar, sobre la NAND de nuestra cámara
  (volcado 20-10) programada como en fábrica, con el paquete BIS «instalado». Tarda 4-6 minutos.
  - `MODE#12` en frío y `OFF_BY_BIS` (0x27).
  - `prof`, con ~1350-1420 secciones.
  - Reanudación con `RMEM#27`, `start profiling`/`stop profiling` y `_optimize`.
  - `optimizing image done`, `WBI0` y `em_reboot`.
  - `MODE#11` y `SSBI Create Completed!`.
- **Lo que se añadió al emulador `a6k-emulator`** (parche en `analysis/emu-escalera-20261129/`):
  - lo que Loader3 hace con la WBI: decide el modo, carga la imagen LZPT y salta al vector de la cabecera;
  - la retención de la DDR tras `OFF_BY_BIS` y tras `em_reboot(1)`;
  - `/setting/kemco.txt` como línea de comandos;
  - el compresor de `ssboot.bin` en los DSP SA, que faltaba. Sin él, `deflate_finish error -8` y `dropped wbi`: la
    escalera nunca escribía la imagen.
- **Validación (MEDIDO):**
  - **4.11 sellada en el PC frente a la sellada en la cámara:** `audita_wbi --base-411` da 0 fallos en ambas. Coinciden
    en 406 tareas, 17 procesos y 284 ficheros mapeados; los 37 módulos iguales; 1880 páginas de solo lectura iguales y
    0 distintas; `stat/imgmode/opmode/resmode/state = 2/3/0/2/2`; `memclr=1`; `upm` con `0x920141/0x27/0x1c/0x20`,
    modo 12 y `AppBootBis 2`. Solo cambian nombres de `ashmem`, cuatro hilos parados en otra instrucción, el hilo
    `irq/254-rstreq` (entonces no existía en el emulador; cerrado después, carencia 2) y el tiempo hasta `OFF_BY_BIS` (17 s frente a 21,8 s).
  - **Reanudación:** la WBI1 sellada en la cámara (4.11) y las selladas en el PC (4.11 y 4.15) reanudan desde DDR vacía
    (`RMEM#0`): `WARMBOOT`, `liro resume (WBI)` y la interfaz.
- **CFW 4.16** = BIS 4.15 (Film/PP sin iconos) con la WBI1 sellada en el PC, que lleva la tabla DMM corregida
  (`0xA00000` ×7 y `0xAF000` ×2, sellada con el `DmmConfig.bin` corregido en `/setting`).
  - Salida: `build/wbi_propio/cfw-416-sellada-pc-DEFECTUOSA-actlr0/package-4.16/firmware_packed.dat`, SHA-256 `081bb470…`.
  - Auditoría del paquete: 0 fallos (411 tareas, 37 módulos iguales, 1880 páginas de solo lectura iguales).
  - Sellado con `rtc-lost=on`, vigilancia armada (hilo `irq/254-rstreq`) y la regla estricta de `prof` (sección 5).
  - **DEFECTUOSO (30-11, instalado en cámara):** se cuelga tras `Kernel Jump[MODE#11]` porque la WBI guarda `ACTLR` = 0
    (§5b). Movido a `build/wbi_propio/cfw-416-sellada-pc-DEFECTUOSA-actlr0/`. Lo sustituye el **4.18**
    (`build/wbi_propio/cfw-418-sellada-pc-a5/package-4.18`, `56901a68…`).
- **H1 (CORREGIDA 30-11):** con `bis-retain=off` la escalera sellaba en el emulador, pero la cámara se cuelga ahí. Era una
  permisividad del modelo, no un hecho sobre la DRAM. El emulador ya se cuelga igual (sección 5). El 4.16 anterior
  (`32a3f287…`) se hizo con un sellado sin `rtc-lost` ni vigilancia armada y **queda obsoleto**.

## Límites

- El compresor es una emulación de alto nivel: registros LZPT válidos (los descomprime exactamente el descompresor de
  referencia, 306 páginas) pero no los mismos bytes del DSP de Sony. Por eso `r_data` y el número de secciones
  difieren.
- Los periféricos son los modelos del emulador. Una WBI sellada en el PC solo queda demostrada en hardware cuando la
  cámara la reanuda (prueba pendiente con el 4.16). La comprobación más fuerte hecha sin cámara es la auditoría
  estructural igual a la de la cámara.
- La comprobación de `PMIC bit 6` de Loader3 se toma como 0.

## Arnés: motor «máquina completa» (29-11, tarde)

El arnés tiene ahora dos motores. El de UI (`scripts/gui/harness`: kernel ajeno, shim, `im.elf`) sigue como estaba. El
nuevo motor es la máquina completa (`scripts/emu`), con el kernel y Loader3 de Sony.

| Pieza | Origen |
|---|---|
| Máquina `sony-a6000` (SoC, NAND, SA/ZMA, USB A6KU, HDMI, NFC, Wi-Fi, audio, captura y reproducción simuladas) | a6k-emulator `28455f9` (la más completa de las clonadas) |
| Loader3 (modos 12/11/1, carga de WBI, `RMEM#27`), compresor de `ssboot.bin`, `/setting/kemco.txt`, `bis-retain`, `ddr-dump` | creado aquí: `scripts/emu/maquina/01-loader3-escalera-wbi.patch` |
| NAND sin cámara (`mknand_synth.py`, con `DmmConfig.bin` de fábrica sacado de la WBI de Sony) | bionz-x-research (GPL-2.0+), `scripts/emu/maquina/` |
| Cuerpo de cámara web (`camui.py`), enganchado por QMP a la sesión del arnés | a6k-emulator |
| Instalación por el cable USB virtual con nuestro PMCA (`pmca-socket`) | a6k-emulator (backend) + creado aquí (flujo `firmware`) |
| Montaje reproducible, CLI y servicio, pestaña «Máquina completa» del lanzador | creado aquí: `montar.sh`, `completa.py`, `lanzador.py` |

- `completa.py montar` monta y compila desde cero en `~/.cache/a6000-emu/completo` sin pasos manuales (MEDIDO).
- Los arnés de omicron y a6000-qemu no aportan nada que falte: omicron usa nuestro propio arnés de UI, y a6000-qemu es
  una versión anterior de a6k-emulator.

### La máquina completa reproduce el fallo del 4.13 (MEDIDO)

Mismo motor, mismo procedimiento, `WBI1` sellada por la escalera emulada y arranque sin RAM retenida (`RMEM#0`):

- **4.15** (sin iconos): `WARMBOOT` → `Restarting tasks ... done.` → interfaz desde los 15 s en las 9 capturas.
- **4.13** (con `--iconos`): la misma reanudación hasta `Restarting tasks ... done.` y **pantalla negra en las 9 capturas
  (3 min)**.
  - Entre los dos paquetes solo cambian los ficheros de los iconos: `image_cmn_169.uxc`, `CautionConfig.so` y
    `viewUnified2/4/7.so`.
  - En la cámara el mismo 4.13 entró en bucle tras `PIN_NOTIFY`. El síntoma es distinto (en el emulador no hay
    vigilancia ni `em_reboot`), pero coincide el hecho: el arranque de la interfaz no llega a pintarse.
  - CAM-394 se puede investigar ya en el PC, con la máquina completa, sin instalar nada en la cámara.

### Instalación por USB con el actualizador de Sony (MEDIDO; creada aquí)

Es el mismo camino que en la cámara: `pmca-console firmware -f firmware_packed.dat` por el cable USB virtual
(`completa.py escalera <dat> SALIDA --usb`).

1. La cámara reanuda la WBI1 de la NAND (la de la cámara: 1164 secciones). Se pulsan «Cancelar» en el diálogo de
   fecha y «Aceptar» en el aviso de PlayMemories. (Hasta el cierre de la carencia 1 se partía de un arranque en frío
   con `wbi_drop`.)
2. PMCA la ve en modo almacenamiento masivo: `Updating from version 3.21 to version 4.15` → `SWITCH_MODE`. Se confirma
   el reinicio con OK y llega un ciclo de alimentación (factor 13).
3. El cargador ve `/setting/updater/mode` y arranca el núcleo del actualizador (`nflasha1`, zImage en `0x81528000`). PMCA
   reconecta y empieza `Writing firmware`.
4. **Darwin** (el microcontrolador FM3): `ud_darwin_firmup` escribe `darwin_core.bin` (157 276 B) con el protocolo de
   E24-02 (`0x11` estado 4 → `0x14` → `0x15`…). **Hubo que crearlo** en el modelo del submicro: sin él, el actualizador
   devuelve el NG `0x1063` al 10 %, de forma determinista y en los 3 reintentos. Es el mismo código que dio la cámara
   en R49.
5. 100 % y `Done`. `ud_darwin_reboot` (estado 3 + `XPWR_OFF`) produce el ciclo de alimentación.
6. El siguiente arranque ve `invl`, va a `MODE#12` y hace la escalera BIS sola hasta `SSBI Create Completed!`. La WBI1
   pasa `audita_wbi` contra el paquete con 0 fallos: 406 tareas, 37 módulos iguales, 1880 páginas de solo lectura
   iguales.

**De punta a punta con una sola orden (MEDIDO):**

```sh
completa.py escalera build/wbi_propio/candidato-bis-415/package-4.15/firmware_packed.dat SALIDA --usb \
    --setting build/film-pb1-dmm/DmmConfig.bin
```

Hace todo sin intervención: USB → Darwin → 100 % → reinicio → `prof` (1365 secciones) → `_optimize` → `WBI0` → `WBI1`
sellada. La WBI resultante lleva la tabla DMM corregida (`0xA00000` ×7 y `0xAF000` ×2) y pasa `audita_wbi` con 0
fallos (407 tareas).

Añadido además al sustituto del cargador: deja UART0 habilitada al entrar en el actualizador, como el cargador real.
Aun así, la consola del actualizador no sale por UART0 (carencia 3).

### Carencias medidas del motor completo (PENDIENTES `ARNES-COMPLETA`)

Estado tras el cierre del 29-11 (noche); detalle en la sección siguiente.

1. ~~Tras reanudar una WBI, el gadget USB no arranca~~ **CERRADA**.
2. ~~El hilo `irq/254-rstreq` no existe en el emulador~~ **CERRADA**.
3. ~~La consola del núcleo del actualizador no sale por UART0~~ **CERRADA** por otra vía (`completa.py dmesg`).
4. Diálogo de fecha y aviso de PlayMemories en cada arranque: **cerrada**. Era un defecto del sellado (palabra de
   traspaso del reloj); ahora la WBI del PC coincide con la de la cámara.
5. El compresor, el submicro (Darwin incluido) y los periféricos son modelos. `prof` con `RMEM#0` ya se cuelga como en
   la cámara (sección 5).
6. **Nueva, abierta (`ARNES-HOT`):** el encendido en caliente (apagado con DDR retenida → encendido) tras reanudar una
   WBI deja la pantalla negra.
7. ~~Después de ajustar la fecha, la reanudación en frío no llega a la interfaz~~ **CERRADA** (`ARNES-FECHA`: sellado con
   `rtc-lost=off`; véase la sección 4).

## Cierre de las carencias (29-11, noche)

### 1. USB tras reanudar una WBI (CERRADA, MEDIDO)

- **Causa:** el modelo USB (`cxd90014_usbhdc.c`) daba el cambio de VBUS como un pulso en la línea GIC 232. Esa línea
  es sensible a nivel. Tras la reanudación, el pulso llega antes de que `fusb_interrupt_usb_vbus` esté atendiendo y se
  pierde: el gadget no arranca.
- **Arreglo:** la línea queda en alto hasta que el controlador lee `OTG +0x10` (lo que hace el manejador real). Los
  eventos de la traza GIC (`gic_set_irq`/`gic_acknowledge_irq`) confirman la entrega.
- **De punta a punta (MEDIDO):** NAND de la cámara sin `wbi_drop` → reanuda su WBI1 (1164 secciones) → USB →
  actualizador → Darwin → 100 % → `prof` → `WBI0` → `WBI1` sellada. `audita_wbi` contra el DAT 4.15: 0 fallos,
  406 tareas, 37 módulos iguales, 1880 páginas de solo lectura iguales.
- `wbi_drop` se ha quitado de `completa.py`: ya no hace falta.

### 2. Hilo `irq/254-rstreq` y vigilancia (CERRADA, MEDIDO)

- **Causa:** `wdt_init` (`arch/arm/mach-cxd90014/wdt.c`) solo arma la vigilancia y pide la IRQ 254 (`rstreq`) si el
  pin de modo `MISC_DBGMODE` (`0xF2915030`) tiene el bit 0. El modelo `cxd90014-sysctl` devolvía 0. La WBI de la cámara
  tiene el hilo, así que en el cuerpo de serie ese bit vale 1.
- **Arreglo:** `cxd90014-sysctl` lee `+0x30` con el bit 0 a 1.
- **Medido:**
  - el arranque en frío y la escalera completa de 4.15 sellan sin reinicios espurios con la vigilancia armada;
  - la `WBI1` tiene `irq/254-rstreq`, como la de la cámara (408 tareas; la de la cámara, 406, también lo tiene);
  - `audita_wbi` contra el DAT 4.15 da 0 fallos y 1880 páginas de solo lectura iguales.

### 3. Consola del actualizador (CERRADA por otra vía, MEDIDO)

El controlador `ttyAM0` del actualizador saca los `printk` por interrupción y no llegan al `DR` de UART0 en el
modelo. `completa.py dmesg NAND CARPETA` arranca la NAND y extrae el `log_buf` del kernel de la DDR (líneas
`<n>[t] …`). Sirve para el actualizador y para cualquier kernel sin consola.

### 4. Diálogo de fecha y `ARNES-FECHA` (CERRADA, MEDIDO; era un defecto del sellado en el PC)

- **Causa:** el emulador sellaba con la palabra de traspaso del reloj `0x800210E4` = 0 (`rtc-lost=off`) y `udate` tomaba
  el reloj del submicro emulado (la fecha del PC). La WBI sellada en la cámara (4.11) tiene 1 y `base_date` =
  2014-01-01 05:00:00 UTC. Esa palabra forma parte de la imagen (la página `0x80021000`), así que la WBI del PC no era
  la misma que la de la cámara.
- **Prueba diferencial (misma secuencia de teclas, mismo paquete 4.11):**
  - WBI sellada en la cámara: tras ajustar la fecha y reanudar en frío vuelve el diálogo y todo funciona.
  - WBI sellada en el PC con `rtc-lost=off`: pantalla negra (aborto de av-cam por una división entre cero en
    `0x4379c1d8`, `__aeabi_uidiv` con divisor 0).
  - WBI sellada en el PC con `rtc-lost=on`: igual que la de la cámara. Palabra `0x800210E4` = 1, `base_date`
    idéntica byte a byte y el mismo comportamiento tras ajustar la fecha.
- **Arreglo:** `completa.py escalera` sella con `rtc-lost=on`.
- **Comparación completa con la cámara (4.11, `audita_wbi`):** 0 fallos en ambas; mismas 1880 páginas de solo lectura,
  mismas 763 páginas del kernel, los 37 módulos iguales, 528 páginas escribibles modificadas en las dos y 17 procesos.
  Solo cambian el número de tareas (407 frente a 406, un `Binder Thread`), nombres de `ashmem` y la posición de unos
  hilos parados.

### 5. Fidelidad del modelo: el emulador ya no es más permisivo que la cámara en el caso medido

- **El caso:** `prof` con `RMEM#0` sellaba en el emulador y en la cámara se cuelga en los drivers (hwtimer, fusb_o,
  dmac, ldec; al menos 7 arranques, 3 fotos y 2 generaciones de CFW). La WBI0/WBI1 sí reanuda con `RMEM#0`.
- **Qué falta en el modelo:** estado de periféricos y dominios de energía que solo conserva el reposo BIS. No se puede
  medir sin la cámara.
- **Qué se hizo:** el Loader3 del emulador reproduce el comportamiento observable. Una imagen `prof` cargada sin RAM
  retenida deja las CPU paradas (`LD3: prof image with RMEM#0 … CPUs parked`). Comprobado: la escalera con
  `bis-retain=off` ya no sella (se queda en el primer `prof`); con retención, sella. Esto invalida la conclusión previa
  de H1 («la DRAM fuera de la imagen no hace falta»): era una permisividad del modelo.
- **Compresor (la parte del sellado que no es la de Sony):** el HLE solo emite construcciones que aparecen en los
  registros reales. Comparado sobre 42 496 y 42 223 registros: mismas longitudes de coincidencia (3…16, 32, 64),
  distancia máxima 4090 y 4084 (< 4096), mismos registros almacenados (`0x0F`: 71 y 44), ráfagas de 8 literales,
  fin de registro en los 8 bits, registros de 4096 B de salida y tasa máxima 1,0.

### 5b. CPU Cortex-A5: `ACTLR` y bits NOS (CERRADA 30-11, MEDIDO en cámara)

- **Síntoma en cámara:** el 4.16 sellado en el PC se instaló (`Done`), Loader3 cargó la `WBI1` (`Kernel Jump[MODE#11
  NR_RES#0]`) y el kernel no llegó a escribir nada. Por SWD, los núcleos 1-3 estaban en el bucle de espera secundario
  (`0x8004e738`) y el 0 no se dejaba parar. Evidencia en `analysis/camera-dumps/20261130-416-instalacion/`.
- **Causa (contexto de CPU que guarda `cpu_suspend` en la WBI, puntero en `sleep_save_sp` `0x4005249C`):**

  | registro | WBI sellada en cámara (4.11) | sellada en el PC (4.16) | 4.18 (PC corregido) |
  |---|---|---|---|
  | `ACTLR` | `0x6041` (SMP, FW) | `0` | `0x6041` |
  | `PRRR` | `0x000a81a8` | `0xff0a81a8` | `0x000a81a8` |
  | `TTBR0/1` (bits bajos) | `…4a` | `…6a` | `…4a` |

  En QEMU el `ACTLR` del A5 era constante a 0, así que la imagen se sellaba sin SMP. La reanudación lo restaura tal cual
  y la cámara arranca sin coherencia y se bloquea. `TPIDRPRW` también difiere (`0x282116` frente a 0), pero el kernel
  solo lo escribe al restaurar (`vmlinux` +0x1a434), así que es el valor de reinicio sin definir y no importa.
- **Arreglo (parche del arnés, `qemu/target/arm`):** `ACTLR` propio del A5 en `cp15.a5_actlr` (reinicio `0x6000`,
  lectura/escritura, bit 5 RAZ/WI). También son RAZ/WI `TTBRn.NOS` (bit 5) y `PRRR.NOSn` (31:24): el A5 no distingue
  Outer Shareable. Solo para el MIDR `0x410fc051`. El campo nuevo evita el choque con el registro de diagnóstico del A9
  (`c15_diagnostic`), que daba `cp_reg_check_reset: Assertion` al arrancar.
- **Resultado:** la 4.15 resellada (`arnes/a5415`) guarda los tres registros igual que la cámara. Paquete
  `build/wbi_propio/cfw-418-sellada-pc-a5/package-4.18` (DAT `56901a68…`): auditoría 0 fallos; comparado con la `WBI1`
  sellada en cámara, mismos procesos, módulos (37 iguales), montajes, `ft_backup` y página de solo lectura (1880/0).
  Única diferencia de mapas: `/dev/uipc` en `0x8d000000` (PC) frente a `0x80a80000` (cámara), también con el 4.11. Es
  memoria de `__get_free_pages` en `k_uipc_init` que `__k_uipc_cdev_mmap` mapea con `remap_pfn_range`. Por tanto es
  dinámica y coherente dentro de la misma foto, no un contrato con el hardware.

### 6. `ARNES-HOT`: encendido en caliente tras reanudar una WBI (CERRADA 30-11, MEDIDO)

Referencia de la cámara (4.11, `analysis/camera-dumps/20261128-411-bis/bt-caliente1.txt`): tras reanudar la `WBI1`,
palanca OFF→ON da `L: Kernel Jump[MODE#2 NR_RES#1]`, `PM: resume start`, `go active(res)` y `CamReady`. El Loader3
corre también en el encendido HOT.

Había tres defectos del emulador, y cada uno bastaba para impedirlo:

1. **La vigilancia del SoC seguía contando con la cámara apagada.** El reloj virtual sigue en marcha mientras está
   apagada (lo necesita el submicro), y el canal WDT (`0xF2402000`, 500 ms) vencía, reiniciaba el SoC y entraba en
   `stage 1` sin pasar por el HOT. En la cámara el SoC queda sin alimentación. Arreglo: `a6k_power_off` reinicia el WDT.
2. **El modo de arranque del Backup quedaba en `MODE#11`.** El Loader3 emulado escribe `0x51000F` en la copia del
   Backup en RAM (`0x82EC0000`) solo en arranques en frío y WBI. El HOT se salta la etapa 1, y upm/av-cam veían un
   arranque WBI: `mount_fs: ERROR: Mount data/data(-1)`, pantalla negra y, a los 60 s, `BUG()` en `muminblk_request`.
   Arreglo: en el HOT la placa escribe `0x51000F` := 2 (`MODE#2`, como la cámara), recalculando el checksum como
   `a6kcopy -bkset`.
3. **Reinicios espurios por la vigilancia con la cámara en marcha** (en torno a la mitad de los arranques, unos 10 s
   después de reanudar). Ocurría con el núcleo 0 en `boss_hw_dmac_process` (`dmac.ko` +0xed4). Medido:
   `cxd90014-ldec` volvía a descomprimir todo el flujo en cada escritura de 4 B que el DMAC empuja (1024 por página).
   Era cuadrático: hasta 488 ms por página con el BQL retenido, y el núcleo 0 no atendía su tick, que es quien
   alimenta la vigilancia (`watchdog_tick` ← `run_local_timers`, solo CPU0). Arreglo: un intento por ráfaga
   (bottom half). Resultado: 0 expiraciones en 3 arranques paralelos (antes 4 de 8 ejecuciones) y la interfaz igual.
   El WDT ahora avisa al vencer, con el tiempo, el último refresco y el PC del núcleo 0.

**Resultado (4.18 instalado por USB en el emulador):** `WBI1 MODE#11` → interfaz (diálogo de fecha) → palanca OFF
(`factor 7, warm`, `DDR kept`) → ON: `HOT resume (DDR kept) -> 0x800523cc`, `LD3: Kernel Jump MODE#2`,
`Restarting tasks ... done.` y la interfaz de nuevo en pantalla. Responde a las teclas (Cancelar → aviso PlayMemories,
como en el primer encendido). Dos ciclos OFF→ON seguidos en la misma sesión. Sin `BUG` de MUMIN a los 70 s.

**Cadena completa de arranque en caliente (`arnes/e2e418`, `e2e418b`; 4.18 instalado por USB).** En una sesión:
1. Frío: `WBI1 MODE#11 (RMEM lost)`. Cancelar la fecha, aceptar el aviso → pantalla de disparo → MENU (pestañas).
2. Tres ciclos de palanca OFF→ON: cada uno con `factor 7, warm`, `DDR kept`, `HOT resume`, `MODE#2` y la interfaz
   de vuelta. La fecha sigue sin ajustar, así que se vuelve a pedir en cada encendido, como en la cámara. Intro →
   «Configuración área» y MENU cancela.
3. Corte de batería (sesión nueva, DDR perdida): `WBI1 MODE#11 (RMEM lost)` → interfaz.

En los `klog` no hay `Oops`/`BUG`/`Unable to handle`, y la vigilancia no vence ninguna vez. Ahorro de energía (`arnes/apo418`): desde la pantalla de disparo,
a los 55 s de reposo, `factor 8, warm, wake 01 ff fe` y `DDR kept`. El disparador la despierta: `HOT resume`,
`MODE#2` y la interfaz (aviso de encendido). Con un diálogo abierto no entra en ahorro, como en la cámara.

**Lo que queda solo puede medirse en la cámara (`CAM-418`):** que el silicio real reanude la `WBI1` sellada en el PC
con el contexto de CPU corregido. El arnés ya no tiene más que medir: contexto de CPU, auditoría, instalación USB,
reanudación en frío, HOT por palanca y por ahorro de energía, y corte de batería coinciden con la cámara o pasan.

### 6b. Auditoría estática del contexto de CPU (30-11)

`audita_wbi.py` lee el contexto que guarda `cpu_suspend` (`sleep_save_sp`) y falla si `ACTLR` no tiene SMP|FW o si
`PRRR`/`TTBRn` llevan NOS. Lo comprueba un autotest con los valores de la cámara (4.11) y del 4.16. Así el defecto de
§5b se ve en el PC, antes de llevar un paquete a la cámara.

### 6c. El 4.19 (= 4.18 con otro número) en la cámara (30-11, MEDIDO por SWD)

El 4.18 se instaló (`Done`, 20:14) y la cámara quedó en «calentamiento» y después con el LED rojo 1 largo + 2 medios + 1 corto
(= `-201` de Loader2, «Load LDR3»). Reinstalar el mismo número lo rechaza el actualizador (`Invalid version`), así que se
construyó el **4.19** con la misma WBI sellada (DAT `7edc515a…`, auditoría 0 fallos) y se instaló con R48 (`Done` 20:37:09,
tras un `0x1063`). La lectura SWD posterior (`analysis/camera-dumps/20261130-419-reflash/`) da:

- `Kernel Jump[MODE#11]`, `liro resume (WBI)`, `liro resume complete`, `Restarting tasks ... done` a los 3,0 s: **la cámara
  real reanuda la WBI horneada en el PC** (ya no se cuelga como el 4.16; el contexto de CPU corregido funciona).
- El boottime llega a `ACT_ALL`, `APP_ON`, montaje de `/dev/nflasha23` y capas de la interfaz (`Vo`, `Lc Layer/Layout`).
- Después `EV OFF add_off_factor: 0x1d` y `setting SUS_ERROR`, y la cámara se apaga sola (≈20 s tras el arranque, 20:37:35 → apagada
  a las 20:37:56). Causa no determinada: el factor `0x1d` no está documentado en el repo.

**Análisis estático del apagado (30-11, `upm.ko`, `libObj.so`, WBI del PC frente a la genuina de la cámara).**

- `k_upm_set_sus_error` (`upm.ko@0xf390`) escribe «EV OFF setting SUS_ERROR» y solo la llaman los cuatro manejadores de apagado
  (`inactive`, `inacting_im`, `inacting_app2`, `inacting_app`) cuando el tipo de apagado guardado es **28 = frío**: la cámara no pudo
  suspender y cae a apagado frío (el sello se descarta).
- El número de «add_off_factor: N» es el id del factor (`[r4+4]`; en la cámara genuina sale `0x7` palanca y `0x8` ahorro). Los nombres de
  `libObj.so` (`UPDATE`=13, `BATT_THERMAL`=15, `BATT_INVALID`=16, `AC_INVALID`, `IM_THERMAL`, `BOX_THERMAL`, `SALVAGE`=20, …) siguen ese orden y
  dejan **`0x13` (19) = `OFF_BY_BOX_THERMAL`** (INFERENCIA por orden, no leída en una tabla). Encaja con el aviso «calentamiento de la cámara»
  del primer arranque. En la reanudación genuina de la cámara (`20261128-reanudacion-normal`) tras `APP_ON` solo sale `0x7`; nunca `0x13`/`0x1d`.
- Comparación de `.data` de `upm` (`analisis/upm_data_pc_vs_camara.py`): 43 palabras distintas entre la WBI sellada en el PC y la genuina
  de la cámara. Además de punteros (heap distinto), hay estado del micro: `+0x088` y `+0x2ec` valen `0xffff` en el PC y `0x0002` en la cámara
  (`0xffff` = «sin dato», lo que el código trata como −1 inválido), `+0x0cc`/`+0x0fc` `0xff02` frente a `0x0713`, `+0x130..138` 1 frente a 3,
  `+0x348/+0x390/+0x454` `0x10263` frente a `0x1027d`, `+0x350` 4 frente a 5, `+0x370/+0x3bc` `0x6d` frente a `0x67`. El PC no modela
  la temperatura (`Box_Temperature_Snd 0x93`) ni la batería del sub-micro, y esos valores viajan dentro de la WBI.
- Sin determinar: si el apagado es calor real (la cámara llevaba horas con USB y R48) o estado de `upm` sellado en el PC. Experimento sin
  riesgo: dejar enfriar la cámara y encenderla **sin SWD conectado** (el SWD temprano ya colgó el arranque dos veces).

### 6d. Corrección para el próximo CFW horneado: estado de batería de `upm` (30-11, estático + emulador; sin probar en cámara)

Con la cámara fría el 4.19 se apaga igual, así que no es calor: es el estado sellado en el PC. Los campos de `upm.ko:.data` que
difieren de la WBI genuina de la cámara son todos de **batería** (`upm_seq_battery_type`, `_authentication`, `_level_option`,
`upm_calc_battery_level_watt`, `k_upm_sus_battery`): el PC sella una batería inventada (tipo `0x09`, id `0xff02`, autenticación
`0xffff`) y la cámara tiene una real (tipo `0x07`, id `0x0713`). `upm_calc_heat_alert_battery*` elige umbrales por el tipo de
batería, y `k_upm_apicb_heat_alert_self_get` fija el factor 19 (aviso de calentamiento, apagado frío, `SUS_ERROR`).

`scripts/wbi/injerta_bateria.py` copia de la WBI genuina (4.11) las 14 palabras de ese grupo (sin tocar punteros ni otros módulos) y
sustituye las 2 páginas afectadas. `build_package_wbi_propio.py --sellada-pc` lo aplica siempre. Resultado: **4.20**
(`build/wbi_propio/cfw-420-sellada-pc-a5/package-4.20`, DAT `a2da0f0f…`): auditoría 0 fallos; `.data` de `upm` igual que la cámara salvo
punteros y 4 palabras fuera del grupo (`+0x5f0`, `+0x5fc`, `+0x668`, `+0x68c`); en el emulador reanuda la WBI1 (diálogo de fecha, sin
`watchdog expired`, sin Oops). **No verificado en la cámara**: si siguiera apagando, los candidatos son esas 4 palabras y el estado de
batería de otros módulos o de userland (`im.elf`, `libObj`).

### CAM-394 en la máquina completa (MEDIDO)

- Con la `WBI1` de la 4.13 (`--iconos`) sellada con la vigilancia armada, la reanudación llega a
  `Restarting tasks ... done.` y la pantalla queda negra. No hay `BUG wdt.c:182`: los núcleos están en reposo.
- El registro de RAM (`0x83400000`) da la causa visible: `E/stella(151): assert : src/ResourceManager.cpp(954)` ×5 a
  los 10,8 s y 47 `osd_pin send failed`.
  - La 4.15 sellada igual no tiene ese assert y pinta la interfaz.
  - Es la misma firma que dio la cámara con la 3.39 ([G09](../docs/gui/g09-silent-a6300-menu.md)). Allí la causa eran
    ids de recurso fuera del índice del `.uxc`.
- **Bisección (MEDIDO):** paquete de prueba 4.17 = la 4.13 con `--iconos-nativos`, es decir, los nodos llevan icono
  pero apuntan a imágenes de Sony y `image_cmn_169.uxc` queda intacto (DAT `1393bd0b…`, solo en `build/`, no para la
  cámara). Sellado y reanudado igual, pinta la interfaz (diálogo de fecha) sin assert ni `osd_pin send failed`.
  **La causa de CAM-394 está en el `image_cmn_169.uxc` reescrito por `--iconos`, no en los nodos**
  (`viewUnified*`/`CautionConfig.so`).
