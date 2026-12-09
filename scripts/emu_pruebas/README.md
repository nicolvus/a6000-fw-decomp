# Herramientas de prueba sobre la máquina completa (QEMU)

Ayudantes de las sesiones del 08-12-2026 (CFW 4.30–4.34). Usan `completa.py`/`api.py` de `work/auditoria-427-codex/scripts/emu`.

1. `sh prepara_maq.sh` — motor con los dos nombres del binario (`qemu-system-arm` y `qemu-a6000-audit`) en `~/.cache/a6000-emu/maq-pruebas`.
2. `SENSOR=escena.png sh reinicia.sh NOMBRE` — sesión nueva desde `build/emu434/usb/escalera.nand` (NAND sellada) en `build/emu434/NOMBRE`;
   reescribe la ruta de la sesión en `c.py`, `k.py`, `foto.py` y `exif.py`. `SENSOR` es opcional (imagen o ARW que ve el sensor).
3. `c.py '{"cmd":…}'` (API: `estado`, `tecla`, `captura`, `memoria`, `ajuste`, `sd`, `apaga`, `parar`, `hmp`, `listo`, `log`);
   `k.py NOMBRE tecla[:ms]…` (pulsa y guarda la pantalla); `foto.py`/`exif.py` (dispara y lee el EXIF); `ex.py` (EXIF de toda la SD).
4. `luz.sh ETIQUETA PUERTO LUZ` — gdb mide la decisión (SS, ISO) de Min.SS y le suma `LUZ` al presupuesto; se suelta solo antes de la
   exposición. **La luz falsa en una sola función no es una escena fiel**: con salida distinta de la oscura la captura se cuelga también en fábrica.
5. `vigila_modo.py SEGUNDOS tecla@t…` — capturas seguidas y cada cambio del icono de modo (salto A→P).
6. `corte_bateria.py DAT CARPETA CORTE_S N` — instala por USB, corta la batería a `CORTE_S` s del `Done` y enciende en frío `N` veces.
7. `diag_escalera.py RAIZ` — en la **cámara real**, por la shell del actualizador y solo lectura: peldaño de `nflasha5`, `/setting` y `/android/data`.

Teclas de HMP: `bracket_left/right` (rueda), `s` (medio disparo), `spc` (disparo), `m` (MENU, tarda ~12 s en abrir), `o` (interruptor).
Esperas: nunca `pgrep -f` con un patrón que aparezca en el propio comando; esperar por PID. Una sola QEMU a la vez (~1,5 GB cada una).
