# G22 — consumidor AVQ y cierre seguro del puente

26-11-2026. VERIFICADO con pruebas Python y objetos falsos; sin QEMU ni cámara.
Origen: G22-ARR3, fila 15 del inventario de funciones y revisión de las sesiones Vibe.

## Cambios y evidencia

- `Puente.desde_invitado` acepta las órdenes AVQ de tamaño cero aunque el log tenga solo
  tres campos. Se entrega el mensaje a su cola con tamaño cero; no se descarta como si
  fuera malformado. Los tamaños hexadecimales `0` y `0000` fallaban antes con `ValueError`
  y pasan tras el cambio. Un mensaje de tamaño no nulo sin cuerpo sigue rechazándose.
- `Vm.avq_hilo` registra y aísla excepciones de un mensaje para que el siguiente pueda
  entregarse. Una orden realmente malformada no mata el consumidor. Esto no sustituye
  la validación del parser ni autoriza a descartar órdenes válidas.
- El cierre manda un centinela y espera al consumidor, incluso si aún estaba arrancando,
  antes de cerrar el puente. No usa un plazo que permita cerrar Unicorn con una orden
  en ejecución.
- Los `finally` garantizan el intento de guardado y la limpieza de los procesos propios
  aunque fallen `video_para()` o `guardar()`. Se conserva el error; no se declara un
  guardado correcto cuando falló.

Regresiones del puente: **2 failed, 1 passed antes → 3 passed después**, sin ejecutar
firmware. `tests/test_g22_cierre_seguro.py` cubre consumidor, orden de cierre, espera
al hilo y limpieza cuando falla el guardado. La integración de las cinco sesiones pasa
**35 pruebas nuevas**, más las **3 regresiones del parser AVQ**, con `CI` desactivado;
los binarios de referencia solo se leen como datos en los contratos estáticos.

Lint/tipos: Ruff conserva los mismos 5 avisos en las rutas existentes; mypy conserva
los mismos 35 diagnósticos al comprobar esas rutas y sus dependencias. Los archivos
nuevos solo arrastran 22 diagnósticos previos de live.py; no se añaden avisos.

Código: `scripts/gui/harness/live.py`, `scripts/gui/avcam/puente.py`.
Pruebas: `tests/test_g22_cierre_seguro.py`, casos `desde_invitado_` de
`tests/test_avcam_puente.py`.

## Límites y criterio de cierre

Que el consumidor sea la causa del SIGSEGV intermitente es **INFERENCIA**. No se ha
medido un cierre de QEMU en esta tanda y G22-ARR3 permanece abierto. El cierre puede
esperar si una orden no termina; salir con un hilo dentro de Unicorn no es seguro.

Criterio pendiente: cinco cierres consecutivos tras guardar, en un perfil QEMU propio,
con código 0, sin consumidor vivo, sin QEMU huérfano y sin pérdida de órdenes válidas.
Solo entonces puede dejar de tolerarse `-11`/`245` en la autoprueba. Reproducción y los
iconos batería/USB siguen en los worktrees del coordinador previo; no se han modificado.

Validación documental: orden correcto y grafo estable (3.638 relaciones). La suite de
conocimiento registra 77 pruebas correctas y 3 fallos, los mismos tres reproducidos
en la base; E26-R16-KNOW-TRIAGE se reabre sin modificar la evidencia histórica.
Los callers del puente pasan 4 pruebas (1 omisión existente) y el supervisor de
reintentos pasa 5.

## Medida QEMU del cierre (26-11-2026) — 5 ciclos

Perfiles propios `c1…c5` y puerto 8631 en un runtime propio, con **un** `qemu-system-arm` ajeno vivo
(dos en total). `c1` restauró el estado del cierre en frío anterior y cada ciclo restauró lo guardado por
el anterior (misma huella `b9bef7`, restauración real).

| Ciclo | rc | Cierre | `guardar` | QEMU | AVQ (pend.→entreg.) | puente | `estado.zst` | `zstd -t` |
|---|---|---|---|---|---|---|---|---|
| c1 | 0 | 8,0 s | 7,4 s | 0,1 s (rc 0) | 0 → 0 | 0,0 s | 122 894 249 B | OK |
| c2 | 0 | 8,0 s | 7,4 s | 0,0 s (rc 0) | 0 → 0 | 0,0 s | 122 874 708 B | OK |
| c3 | 0 | 8,0 s | 7,4 s | 0,0 s (rc 0) | 0 → 0 | 0,0 s | 122 917 011 B | OK |
| c4 | 0 | 8,0 s | 7,4 s | 0,0 s (rc 0) | 0 → 0 | 0,0 s | 122 983 512 B | OK |
| c5 | 0 | 8,0 s | 7,4 s | 0,0 s (rc 0) | 0 → 0 | 0,0 s | 122 946 841 B | OK |
| c6 (lanzador) | 0 | 8,0 s | 7,4 s | 0,0 s (rc 0) | 0 → 0 | 0,0 s | 122 809 180 B | OK |

- **5 de 5** con `rc=0`, cierre de **8,0 s** y **7,4 s en `guardar`** (92 %); parar QEMU 0,0–0,1 s con
  rc 0 y sin SIGKILL; sin `estado.tmp`, sin QEMU del perfil vivo y sin `core`.
- Ciclo extra por el lanzador (perfil `c6`): `parar()` devolvió `detenida: salir (rc 0, 8.0 s)`, sin
  excepción ni escalada a SIGTERM/SIGKILL.
- Antes de `b5dbe1b8` la línea «cierre total» contaba la sesión (267,9 s con 7,4 s de fases); ahora coincide
  con la suma de las fases.

### Límites de la medida

- **No** se midió el drenado con backlog AVQ en QEMU: `qsize=0` en los seis cierres porque el invitado
  restaurado no llega al camino de imagen. Los 0,602 s/mensaje y el caso de 233,7 s con 220 pendientes son
  de proceso con el av-cam real, no de QEMU.
- Los cinco ciclos son restauraciones; el único cierre en frío con OSD de esta tanda es el de las 11:33.
- El arranque en frío se quedó en «2 listas» a los 261 s con dos QEMU vivos: es G22-CUELGUE-CONTENCION, no el
  cierre, y el supervisor **borra `estado.zst` al reintentar** (por eso un intento no dejó estado).
- Tras restaurar, `/estado` da `listas=0` y alfa 1,0: el criterio de pantalla es el alfa, no el recuento.
- No demuestra el `-11`/`245` intermitente de G22-ARR3: seis cierres sin `core` no lo descartan.

Código: `scripts/gui/harness/live.py`, `scripts/gui/harness/lanzador.py`, `scripts/gui/avcam/puente.py`.
Pruebas: `tests/test_g22_cierre_180s.py` (8), `tests/test_g22_cierre_seguro.py` (9) y
`tests/test_avcam_puente.py` (11); la suite del arnés da **83 pasan, 16 saltan** en la integración.
