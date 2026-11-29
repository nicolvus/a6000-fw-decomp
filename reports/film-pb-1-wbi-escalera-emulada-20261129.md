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
    `irq/254-rstreq` (no existe en el emulador) y el tiempo hasta `OFF_BY_BIS` (17 s frente a 21,8 s).
  - **Reanudación:** la WBI1 sellada en la cámara (4.11) y las selladas en el PC (4.11 y 4.15) reanudan desde DDR vacía
    (`RMEM#0`): `WARMBOOT`, `liro resume (WBI)` y la interfaz.
- **CFW 4.16** = BIS 4.15 (Film/PP sin iconos) con la WBI1 sellada en el PC, que lleva la tabla DMM corregida
  (`0xA00000` ×7 y `0xAF000` ×2, sellada con el `DmmConfig.bin` corregido en `/setting`).
  - Salida: `build/wbi_propio/cfw-416-sellada-pc/package-4.16/firmware_packed.dat`, SHA-256 `32a3f287…`.
  - Auditoría del paquete: 0 fallos.
  - Se instala en una pasada, sin escalera en la cámara. **No instalado**: hace falta autorización.
- **H1 (MEDIDO en el emulador):** con `bis-retain=off` (la DRAM se pierde en cada `OFF_BY_BIS`) la escalera sella igual.
  Así que la DRAM fuera de la imagen no hace falta. El cuelgue de la cámara con `prof` + `RMEM#0` viene de estado de
  hardware real que solo conserva el reposo BIS y que el emulador no modela.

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

1. La cámara arranca en frío (`wbi_drop`; véase la carencia 1). Se pulsan «Cancelar» en el diálogo de fecha y
   «Aceptar» en el aviso de PlayMemories.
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

1. Tras reanudar una WBI, el gadget USB no arranca: la pantalla se queda en negro al conectar. En frío funciona, así
   que la instalación por USB parte de `wbi_drop`.
2. El hilo `irq/254-rstreq` queda en otro estado que en la cámara.
3. La consola del núcleo del actualizador no sale por UART0.
4. La NAND del 20-10 no tiene el reloj puesto: en cada arranque aparecen el diálogo de fecha y el aviso de PlayMemories.
5. El compresor, el submicro (Darwin incluido) y los periféricos son modelos. Por ejemplo, `prof` con `RMEM#0` pasa en
   el emulador y no en la cámara.
