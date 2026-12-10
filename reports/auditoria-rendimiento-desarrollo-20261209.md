# Auditoría del flujo de desarrollo y del rendimiento de QEMU (09-12-2026)

Origen: pedido «audita las maneras de trabajar y el emulador + QEMU». Todo lo medido lleva su número; lo que no, va marcado **sin medir**.

## 1. Aplicado

| Cambio | Medido | Dónde |
|---|---|---|
| Caché en disco del barrido de `av-cam.bin` (clave: hash del binario + escáner) | 2 tests: 59 s → 0,25 s | `tests/gui/test_shutter_limit.py` |
| `pytest.ini` (`testpaths = tests`) y `pytest-xdist` en el venv | `gui`+`g57`+`lut`+`emu`: 122 s → 14 s con `-n 3` (~1 GB por worker) | `pytest.ini` |
| `scripts/agent/pesado.sh`: scope de systemd con `MemoryMax` (5G) y sin swap | con `-m 100M` un proceso de 400 MB muere (137) sin tocar la sesión | `scripts/agent/pesado.sh` |
| `git gc` con `pack.threads=2` y 3 GB de tope | objetos sueltos 30 723 → 0; 28 s | repo |
| `CURRENT.md` 393 → 163 líneas (bloques de sesión a `knowledge/history/CURRENT-historial-2026-12-09.md`, sin borrar) | — | `knowledge/` |
| `A6000_SKIP_FALTANTES=1`: `FileNotFoundError` en recolección o prueba = omisión (opt-in) | los 2 ficheros probados pasan de error a skip | `tests/conftest.py` |
| Snapshot de QEMU (`snapshot.sh`, `SNAP=…`, `SNAP=auto`) | sesión lista en 7–8 s frente a 94–104 s | `scripts/emu_pruebas/` |

Causa de los dos crasheos por RAM: la suite completa de `tests/` con `-n 3` más el entorno (~6,4 GB residentes: 5 procesos de Claude Code, 2 `rea mcp`, Vibe). `pesado.sh` lo acota.

## 2. Dónde se va el tiempo de una sesión en frío (medido)

Sesión con `maq-ae`, NAND 4.35, sin diálogos aceptados (`fases.py`, 3 s de muestreo):

| Fase | Tiempo |
|---|---|
| Servidor escuchando | 1 s |
| Primera pantalla no negra | ~14 s |
| `listo` (aceptar diálogos y esperar pantalla estable) + pausa fija de `reinicia.sh` | **~80 s de los ~94 s** (por diferencia) |

`listo` (`scripts/emu/camara.py:527`) espera `espera=8` s por vuelta, `espera_dialogo=12` s tras cada diálogo y exige **6 pantallas seguidas sin diálogo** (~48–60 s): es una ventana de seguridad (el diálogo de la base de datos de imágenes tarda 22 s y reaparece). No se acorta sin una medida de cuándo aparece el último diálogo. **Sin medir** aquí: recortarla.

Conclusión: el arranque es barato (14 s); lo caro es la espera de estabilidad. El snapshot la paga una vez.

## 3. Hallazgos sin aplicar (por qué)

- **54 `sleep` fijos** en `scripts/emu_pruebas` (literales que suman ~550 s, no de ejecuciones). Sustituirlos por esperas con condición (pantalla, `S2REQ`, fichero nuevo en la SD) es la mejora más grande restante para las series; hay que hacerlo serie a serie con su medida. Los 36 de `completa.py` y 7 de `camara.py` son de la herramienta y su semántica no se ha revisado.
- **TCG**: la máquina lanza 4 vCPU en TCG multihilo (`default_cpus = 4`) y `nice -n 5` en `reinicia.sh`/`arranca_ae.sh`. Cambiar `thread=single`, `tb-size` o la prioridad **sin medir**: `single` además cambia el orden de tareas del invitado (D-37).
- **Disco**: `/home` al 86 % (34 GB libres), `build/` 91 GB (`emu434` 38 GB en 76 carpetas, `emu435` 20 GB en 94). En btrfs las copias de NAND con `--reflink` son baratas (`du` las cuenta varias veces), pero conviene podar sesiones viejas. No se borró nada: son datos del usuario.
- **Tests de QEMU**: no hay marcadores (`pytest.mark`) que separen los que arrancan una QEMU de los puros; con ellos se podría correr `-m "not qemu"` en 14 s y la parte lenta aparte. No se añadió: depende de qué tests arrancan una QEMU (`tests/emu` no lo declara).
- **Suite completa de `tests/`**: no medida (tumbó la RAM). Muchos ficheros de primer nivel fallan por volcados que este worktree no tiene (`analysis/camera-dumps/…`, `av-cam-analysis-view.elf`): usar `A6000_SKIP_FALTANTES=1`.
- **Memoria residente**: 5 procesos `claude` (~300–570 MB) y 2 `rea mcp` (~210 MB) ocupan ~2,5 GB; cerrar sesiones sin uso libera RAM para una segunda QEMU (~1,5 GB).

## 4. Metodología de prueba automatizada (propuesta)

1. Una **base «lista»** por NAND y motor (`SNAP=auto`), reconstruida solo si cambian.
2. Un **humo en un solo script** que, desde la base, recorra la tabla de §3 del informe final de la 4.35 (Min.SS clara/tenue, modo sin salto, Focus Bracket, escalera) y escriba un JSON único; hoy son corridas sueltas.
3. **Marcadores** `qemu`/`lento` en pytest y `pesado.sh` como forma estándar de lanzarlas.
4. **Esperas por condición** en lugar de `sleep` (§3).

## 5. Segunda ronda (aplicado)

- **Esperas por condición** en `reinicia.sh` (QEMU ausente en vez de 4 s; servidor escuchando cada 0,3 s en vez de 3 s) y `ae_serie_arranques.py` (QEMU ausente en vez de 3 s por parada; par publicado estable en vez de 15 s fijos; despertar con `system_wakeup` hasta que la pantalla redibuje). Quedan los `sleep` de asentamiento de la interfaz (0,7/1,5/0,8 s): son tiempos de la cámara, no de la herramienta.
- **`humo.py`** con referencia `humo-referencia.json`: 6/6 en 248 s. Un primer intento falló en la escena `clara` (la base se guardó con la cámara ya suspendida y no volvía en 30 s); ahora la base se guarda despierta y cada vuelta reenvía `system_wakeup`.
- **`poda_sesiones.sh`**: dry-run por omisión; solo ficheros regenerables.
- **Marcadores `qemu`/`lento` en pytest: no hacen falta.** Ningún test de la suite rápida lanza una QEMU (los 331 pasan en 14 s); añadirlos sería código sin uso.
