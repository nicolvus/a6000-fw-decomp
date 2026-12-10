# G22 — rueda y Fn: conservar los eventos de entrada en orden

26-11-2026. VERIFICADO en el C real del shim compilado para el anfitrión y en
compilación ARM; no medido todavía con QEMU. G22-DIAL-FN sigue PARCIAL.

## Defecto reproducido

Los buzones del shim tenían 16 ranuras. Al consumir la ranura 0 quedaba libre y
el siguiente evento se publicaba ahí; el receptor volvía a recorrer desde 0.
Así, publicar 1 y 2, consumir 1 y publicar 3 entregaba **1, 3, 2**, no 1, 2, 3.
Una ráfaga de 64 eventos con el consumidor retrasado entregaba solo **16**.
El camino afectado es LIVE K → buzón 0x7a0020 → InfraInput/InputService: incluye
rueda, dial, Fn y las restantes teclas, sin cambiar sus códigos ni asignaciones.

Esto no demuestra la causa de los avances dobles ni del modal descritos en
[g22-dial-fn-rueda.md](g22-dial-fn-rueda.md) §3.2; necesitan contraste en invitado.

## Cambio mínimo

- Los seis publicadores del buzón asignan un número de orden bajo `mbx_m`.
  `mbx_take` extrae el más antiguo de la cola solicitada, independientemente
  de qué ranura física quedó libre. Cuerpos, cabeceras y límites se conservan.
- Solo el hilo independiente `live_keys` espera espacio al publicar K. La espera
  de condición libera el mutex; retirar un mensaje despierta al productor.
- Los envíos internos conservan su vía no bloqueante y su diagnóstico de cola
  llena: no se hace esperar a un callback que puede necesitar consumir esa cola.
  Tampoco se introduce espera en manejadores de señal ni en la ruta AVQ.

[G22-COLA](g22-cola-eventos.md) §4 trata el aviso al consumidor de la cola de
EventManager (`EVQNOTIFY`), no estos buzones del kernel emulado. El patrón de
reentrada del proxy descrito en [G22-CUELGUE](g22-cuelgue-navegacion.md) §2.2
se respeta: el backpressure se restringe al lector de comandos independiente.

## Evidencia

`tests/test_g22_input_fifo.py` compila y ejecuta las funciones C originales del
shim y la función de publicación que realmente usa live_keys. No replica una
segunda implementación de la cola.

- Antes: **3 fallos, 1 correcto**; salida 1,3,2; solo 16 de 64 eventos.
- Después: **5 correctos**: FIFO, 64 eventos, productores internos no bloqueantes,
  mezcla de colas y saturación por otra cola sin interbloqueo.
- Con dial, cola y lógica del shim: **33 correctos, 1 omitido**.
- Ruff y mypy del test nuevo: sin avisos.
- ARM: compilación correcta, mismos **5 avisos previos**, ninguno nuevo.

Registros del coordinador: `harness-coordination/codex-phase2/ruedas-fifo-before.txt`,
`ruedas-fifo-after.txt`, `ruedas-tests.txt`, `ruedas-build-baseline.txt` y
`ruedas-build-current.txt` en el equipo cachyos. Los binarios de prueba están
fuera del repositorio, en `/tmp/h-codex-ruedas-native/`.

## Medida pendiente en QEMU

Integrar el commit, compilar en un runtime propio, arrancar con perfil y puerto
propios y esperar una OSD válida. Abrir Fn y producir una ráfaga de rueda/dial
con KEYWAIT=0 mediante e2e_drv.py; registrar los eventos recibidos y despachados,
no solo el PNG final. Contrastar el número, signo y orden con los comandos K.
Repetir con Fn y flechas intercaladas y durante actividad de otras colas.
Criterio: ni mensajes de entrada perdidos ni adelantamientos, UI receptiva y
misma asignación/acción nativa. El contraste de todas las asignaciones y el
comportamiento del modal continúan abiertos; no se declara equivalencia física.
