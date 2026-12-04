# F5 — traspaso al cerrar la 3.ª sesión (SA-4, 03-12-2026)

## /goal (sin cambios)

> Arreglar o desarrollar en el CFW la velocidad mínima y máxima de obturador en modo A, sin reutilizar el
> núcleo ISO que causó el bucle (G105-B) sin aislarlo antes. Hecho cuando el emulador muestra que el límite
> se aplica en modo A, con regresión.

**Estado: NO cumplido.** Queda cerrado el diagnóstico (el escritor del par no está en `av-cam`) y
entregadas las dos herramientas que faltaban; la trampa de emulador no llegó a ejecutarse por falta de
plaza. Detalle y evidencia: [shutter-f5-escritor-fuera-de-avcam-20261203.md](shutter-f5-escritor-fuera-de-avcam-20261203.md).

## Lo que ya está hecho y no hay que repetir

1. `shutter_limit_writer.py` (barrido con flujo por función): el par `objeto+0x1448/+0x144a` tiene **un solo
   lector** (`0x437aa4b0`/`b2`) y **cero escritores** en `av-cam`; caso de control OK (`[AE+0x4ad0]`).
2. `shutter_limit_watch.py` (trampa con el gdbstub): breakpoint en `0x437aa45a` → `r5`=objeto de ajustes →
   `Z2` sobre `+0x1448` → `pc` del escritor; 6 tomas por modo P/A/S/M (tres pares, Tv del bloque de
   exposición, volcados del objeto de la AE `+0x4ad0` y del de ajustes, OCR de pantalla).
3. Regresión: `tests/gui/test_shutter_limit*.py` = **32 verdes**; `ruff` limpio.
4. Fila `F5-SHUTTER-A` de `docs/PENDIENTES.md` actualizada (ABIERTO, con lo que falta).
5. Nada de cámara real, flasheo ni SWD; sin paquete construido.

## Dato nuevo del mod (persona que ya lo hizo en la A6000)

«Min.SS» **no es un recorte del espejo de la AE**: es el **límite inferior de la velocidad cuando la AE
resuelve el par (SS, ISO) en A con ISO AUTO**, más el aviso amarillo parpadeante cuando el ISO está en el
máximo del rango (la cámara quiere subir ISO y compensa bajando SS). Se activa en A **manteniendo el botón
ISO (d-pad derecha) 0,5 s**, y en A el **d-pad pasa a mover SS** y la rueda la apertura, respetando
«Dial/Wheel Setup». Encaja con lo medido: el Tv del EC entra por `objeto+0x1448/+0x144a` y **no tiene
escritor en `av-cam`** → buscar el escritor y la decisión SS↔ISO en los otros binarios (`im.elf`,
`mcmn_drv.ko`, `libObj`, `cmn_view_processDataMgr`, `viewUnified*`), y la UI del gesto/aviso en el modelo.

## Primero que hay que hacer (en este orden)

1. **Lanzar la trampa CON OBJETIVO EMULADO y leer el escritor** (~6 min, dentro de `bloqueo()`).
   Medido el 04-12 en `build/emu/SA4/f5-trampa3`: con `sd=False` y sin objetivo, el breakpoint del lector
   (`0x437aa45a`) **no dispara en 90 s** —la AE no corre sin diafragma: el OSD pinta el `30"` de arranque y
   el espejo de la AE sigue a cero—. Con objetivo hay programa de exposición y hay par que observar:
   `Camara(..., lente="ekit")` (añade `-M sony-a6000,lens=ekit`). Si aun así no dispara, poner **varios
   breakpoints a la vez** (`Z0` admite varios): `0x437aa45a` y `0x437f8868` (el llamante `0x437f8872`).

2. Con el `pc` del escritor:
   * si cae en `0x4354xxxx…0x44xxxxxx` es `av-cam` (el barrido no lo veía: idioma raro — vectorial, `stm`,
     base parcialmente conocida): desensamblar con `shutter_limit_scan.py funcion` y poner ahí el recorte;
   * si cae fuera (`0x4…`, `0x6…`), es `libObj` u otra librería: parche allí (patrón de
     `iso_libobj_patch.py`, reserva declarada + `comprobar_zonas` + prueba de ceros).

3. Con las tomas por modo del mismo `trampa.json`: **unidad del par** (los tres pares + el OCR de la
   pantalla lo calibran) y **byte de modo** (comparar `P.ae.bin`/`A.ae.bin`/`S.ae.bin`/`M.ae.bin` y
   `P.objeto.bin…`: byte con 4 valores estables distintos; candidatos globales del volcado de 5 MiB de la
   1.ª sesión: `0x43e1970d` P=9 A=11 S=12 M=14; familia `0x43e7e93b…` P=11 A=12 S=13 M=14).

4. Recorte en el punto único + cueva en `ZONA_G18+0x2d0…+0x400` (304 B libres: Film ≤ +0x2d0, ISO +0x400,
   NR +0x500). Límites: **no hay id de Backup libre** (`cfw_ajustes.ID_LIBRES` agotado); hasta repetir
   G56 §2 sobre el `backup_flash` del 4.28, los límites van como constantes de la build.

5. Prueba en el emulador **sin instalar paquete**: escribir el parche en RAM con el `M` del gdbstub
   (`PA = VA + 0x40000000`); QEMU invalida las TB de la página (`invalidate_and_set_dirty` →
   `tb_invalidate_phys_range`), así que la cámara ejecuta el parche de verdad. Comparar antes/después:
   OSD (OCR) y `ExposureTime` del JPEG con SD.

6. Cierre: `pytest` del área, `ruff`, fila `F5-SHUTTER-A`, informe en `reports/shutter-f5-*`, commit
   Conventional con `-- <rutas>`.

## Trampas del arnés ya pagadas (no volver a tropezar)

* `Camara.listo()` pulsa «abajo» a ciegas y abre el ajuste de fecha: usar `despeja()` de
  `shutter_limit_probe.py` (espera a que el diálogo esté en pantalla).
* QEMU **no contesta** al `\x03` del gdbstub si la máquina ya está parada (timeout de 120 s): el cliente
  lleva el estado `parada` y solo confirma con `?`.
* Al soltar hay que mandar **`D`**; cerrar la conexión deja la cámara congelada.
* `libObj.so`: `VA == offset de fichero` (primer `PT_LOAD` con `vaddr=0`). En `av-cam.bin`,
  `VA = 0x43541000 + offset` y en el emulador `PA = VA + 0x40000000`.
* Emulador: dos plazas y cola por tickets; hoy las tenían otros agentes desde las 00:58 (espera > 1 h).
  Lanzar la trampa **cuanto antes** y seguir con lo estático mientras corre.
