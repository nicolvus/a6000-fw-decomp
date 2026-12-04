# Traspaso — OpenGate en vídeo (G125, 04-12-2026)

**/goal (sin cambios):** implementar OpenGate en vídeo en el CFW, seleccionable desde el menú, y demostrar en el emulador que la
captura usa el área completa del sensor (o, si el codificador no lo permite, demostrar con bytes por qué y entregar la máxima
área realmente posible, documentada).

## Dónde está

- **Implementado y verificado por bytes** (commit `a04c7b5f`): fila «OpenGate» (Off/On) en la carpeta «CFW» con el id de Backup
  `0x107021B`, vía **medida en cámara C2 + A1** (modo de sensor `0x03` + rama de recorte 3:2), condicionada al byte por dos
  ganchos a cuevas de `ZONA_G18`. `Off` = bytes de fábrica (probado en Unicorn).
- **Paquete:** `build_cfw_film.py build/cfw428-og --version 4.28 --funciones film,pp,exfine,nr,fb,og --iconos --serie-fb` y
  `reempaqueta_cfw.py` encima del 4.27 → `build/cfw428-og-final/firmware.tar` `a63f8997…` y `.dat` `e7e72820…`.
  `verifica_cfw428 --funciones film,pp,exfine,nr,fb,og --reconstruye --dat` → **`todo_ok`, cero fallos**.
- **Emulador:** la NAND hecha con el paquete **no arranca** (el cargador reanuda el WBI del volcado: `LD3: Load Image WBI1
  MODE#11 (RMEM lost)` → negro). Lo demostrable se midió en la **NAND sellada** de SA-0 escribiendo la RAM por el **stub de GDB**
  (`analysis/opengate/sesion_ram.py`, `gdbmem.py`): byte `0x107021B` 0→1 y modo de lectura del sensor `0x01`→**`0x03`**, vuelta a
  `0x01` tras apagar y encender; ganchos y cuevas relevados y devueltos; `dmesg` sin errores.
  Datos: `build/emu/OG125/ram2/sesion-ram.json`; lectura de la NAND sellada: `build/emu/OG125/sellada/arranque.json`.
- **Informe:** `reports/opengate-menu-c2a1-20261204.md`. Fila `OG-9` en `docs/PENDIENTES.md`.

## Lo que falta (y por qué no está)

1. **Cámara real**: clip 3:2 (1727×800 → 1920×1080), desqueeze a ~1620×1080 en post y campo ganado. Requiere instalar el paquete
   (autorización de flasheo) — **no** se ha hecho nada sobre hardware.
2. **Menú en el emulador**: hace falta una NAND con nuestro `/usr` **sellada**; la escalera BIS no sella desde las 22:45 y
   `provision.sh` es de un solo inquilino (CFW-428 sigue abierta por eso). El shell del invitado (`A6K_SHELL`) tampoco aparece
   cuando se reanuda el WBI; por eso se usó el stub de GDB.
3. **Vídeo en el emulador**: no hay pipeline; la tecla MOVIE (`r`) deja en la SD sólo `PRIVATE/AVCHD/…` sin clip y el rectángulo
   de recorte no se recalcula (1728×570, el del Live View). La geometría de vídeo (1727×800) es dato del proyecto externo.
4. **Estado del repo**: `docs/STATE.md`, `knowledge/CURRENT.md` y `PROGRESS.md` son de SA-6; este cambio **no** está reflejado
   allí todavía (sólo en el informe y en `OG-9`).
5. **Ruido ajeno**: `tests/knowledge/test_open_questions_triage.py` falla por la evidencia de la cola de triaje (ajena a esta
   tarea) y `reports/cfw-428-integracion-20261203/aceptacion_sa6.py` + `analysis/rea-independent/sa4_r*.json` quedan sin
   commitear (son de otros agentes; no se han tocado).

## Cómo reproducir lo que sí está medido

```bash
P=/home/nicolas/Documents/a6000/sony-a6000-electronic-shutter/.venv/bin/python
$P -m pytest tests/test_opengate_menu.py tests/test_g113_opengate.py tests/test_cfw_ajustes.py -q   # 28 passed, 1 skipped
$P scripts/gui/og_backup_id.py                                                                     # barrido del id
A6000_AGENTE=$USER $P analysis/opengate/sesion_ram.py build/emu/OG125/ram3                         # ~12 min, una sesión
```

La vía «B» (altura completa 1996×1324) **no se entrega**: el proyecto externo la documenta como congelación del live view con
sólo +8 líneas. Si se explora, que sea en RAM y con informe aparte.
