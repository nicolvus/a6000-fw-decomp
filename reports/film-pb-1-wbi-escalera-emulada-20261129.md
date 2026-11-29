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
