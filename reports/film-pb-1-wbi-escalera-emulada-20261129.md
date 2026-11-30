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
  - Salida: `build/wbi_propio/cfw-416-sellada-pc/package-4.16/firmware_packed.dat`, SHA-256 `081bb470…`.
  - Auditoría del paquete: 0 fallos (411 tareas, 37 módulos iguales, 1880 páginas de solo lectura iguales).
  - Sellado con `rtc-lost=on`, vigilancia armada (hilo `irq/254-rstreq`) y la regla estricta de `prof` (sección 5).
  - Se instala en una pasada, sin escalera en la cámara. **No instalado**: hace falta autorización.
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

### 6. `ARNES-HOT`: encendido en caliente tras reanudar una WBI (ABIERTA, MEDIDO)

- Palanca a OFF: el submicro hace un apagado templado (factor 7) con la DDR retenida. Palanca a ON:
  `power-on, HOT resume (DDR kept) -> 0x800523cc`.
- El kernel reanuda los controladores (`Restarting tasks ... done.`), pero la pantalla sigue negra y el tiempo del kernel
  no avanza (CPU en reposo). En una prueba con interacción, a los 60 s `mumin_ext_read/write_scts` devolvió −65537 y
  `muminblk_request` hizo `BUG()` (`nand.ko` +0x228).
- No depende del sellado: la acción no se ha podido contrastar con la WBI de la cámara (el despertar con la tecla no
  respondió en esa NAND). Sigue como carencia del emulador, no del WBI.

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
