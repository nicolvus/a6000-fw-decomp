# G22-WBI — carga nativa de la imagen Sony 3.21

**Estado: PARCIAL (27-11-2026).** Se ejecutó en Unicorn el lector WBI de
Loader3 sobre la imagen Sony 3.21 hasta alcanzar el vector del kernel en RAM
restaurada. Quedan el apagado, la escritura de la imagen y la sesión reanudada.

## Qué ejecuta la prueba

`scripts/gui/harness/wbi_loader3.py` carga el prefijo Thumb del Loader3 de
`bootloader.bin` en `0xc01f0000`. El volcado debe coincidir con la huella del
respaldo 3.21 del 20-10-2026. Se ejecutan la comprobación de magic, la carga de
cabecera y tabla, los checksums, la suma de tamaños y el salto al vector.
Las lecturas de sectores usan el fichero de partición local. El LDEC se
sustituye por el decodificador LZ77 de fwtool, que escribe los bytes en la RAM
del invitado. La prueba también sustituye los auxiliares de consola, memoria y
preparación del salto. Se detiene antes de la primera instrucción del kernel.

## Evidencia

- **WBI1 de Sony 3.21.** Loader3 leyó el sector 0 y 73 sectores de tabla desde
  el sector **82531** (`0x284c600`), restauró **1164 secciones y 172 998 656 B** y
  alcanzó `0x800523bc`. Los primeros cuatro bytes restaurados (`0410a0e3`,
  `mov r1, #4`) coinciden con `vmlinux.bin` de fábrica. La geometría observada
  usa el inicio de datos `0x40000` y la tabla en `0x40000 + r_data_size`.
  [Registro](../../reports/evidence/g22-wbi-loader3-20261127/sony-321.json).
- **Controles.** Una partición vacía o con cabecera a cero, `prof` o `invl` no
  activa el lector cálido. Las imágenes mínimas WBI0 y WBI1 cargan y alcanzan
  el vector. Un descriptor corrupto produce `-1005`, una suma de tamaños
  incoherente produce `-1006` y un flujo LZ77 inválido propaga el error del
  adaptador. Un vector nulo se rechaza. Un vector desalineado alcanza el
  intento de salto tras avisar, por lo que el banco lo detiene antes del salto.

## Reproducción y pendiente

```bash
.venv/bin/python scripts/gui/harness/wbi_loader3.py /ruta/bootloader.bin /ruta/nflasha5
A6000_WBI_BOOTLOADER=/ruta/bootloader.bin .venv/bin/python -m pytest tests/test_g22_wbi_loader3.py -q
```

El G22 interactivo sigue cargando el kernel Debian directamente en QEMU.
El próximo paso es conectar la ruta de apagado del kernel Sony a una partición
`nflasha5` virtual, registrar la transición de cabecera `invl` → commit y
entregar esa misma imagen al lector. Los puntos de entrada del kernel Sony
son `cxd_create_warmbootimage` (`0x4004be04`, contiene el escritor) y
`cxd_rewrite_wbheader` (`0x4004c120`). La entrada de reanudación ya coincide
byte a byte con el kernel Sony. La paridad exige observar en la misma configuración la sesión útil
tras reanudar y los resultados para cada caso en la cámara.
