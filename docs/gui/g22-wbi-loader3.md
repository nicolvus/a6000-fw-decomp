# G22-WBI — escritura, carga y comienzo de la reanudación en Sony 3.21

**Estado: PARCIAL (27-11-2026).** Se ejecutó en Unicorn el lector WBI de
Loader3 sobre el WBI de fábrica y sobre una imagen nueva escrita por el
kernel Sony en una partición virtual. Ambas alcanzan la misma primera
escritura MMIO durante la reanudación. Quedan la suspensión desde una sesión
viva, el resto de la reanudación y la comparación por caso con la cámara.

## Qué ejecuta la prueba

`scripts/gui/harness/wbi_loader3.py` carga el prefijo Thumb del Loader3 de
`bootloader.bin` en `0xc01f0000`. El volcado debe coincidir con la huella del
respaldo 3.21 del 20-10-2026. Se ejecutan la comprobación de magic, la carga de
cabecera y tabla, los checksums, la suma de tamaños y el salto al vector.
Las lecturas de sectores usan el fichero de partición local. El LDEC se
sustituye por el decodificador LZ77 de fwtool, que escribe los bytes en la RAM
del invitado. La prueba también sustituye los auxiliares de consola, memoria y
preparación del salto. Por omisión se detiene antes de ejecutar la primera
instrucción del kernel. Con `--resume-steps` continúa en la misma RAM bajo
Cortex-A9 hasta el límite de instrucciones o el primer acceso no emulado.

`scripts.gui.harness.wbi_writer` ejecuta el despachador del SoC
`cxd90014_create_warmbootimage` (`0x400522ec`), el escritor
`cxd_create_warmbootimage` (`0x4004be04`) y el vaciado y reescritura de cabecera
del kernel. El banco suministra ocho páginas, modela el planificador WBI y
usa marcos LZ77 literales. Los callbacks de sector escriben en el mismo
`nflasha5` virtual que se entrega a Loader3. Un segundo llamado aislado a
`pm_finish` ejecuta la actualización nativa a WBI1 con la fase 3 preparada
por el banco. La reanudación medida se detiene antes de alcanzar esa fase.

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

- **Imagen creada y cargada.** El kernel escribió 512 sectores desde el
  sector 0 con `invl`, 512 desde el sector 512 con los datos y la tabla,
  y finalmente un sector en 0 con `WBI0`. Loader3 restauró los **32 KiB**
  con el mismo SHA-256 que las ocho páginas de entrada. La llamada aislada a
  `pm_finish` cambió un solo sector (`WBI1`) y Loader3 restauró el mismo
  contenido. Los vectores fueron `0x800523b4` y `0x800523bc`, respectivamente.
  [Escrituras y lecturas](../../reports/evidence/g22-wbi-writer-20261127/cycle.jsonl).
- **Interrupción y regeneración.** Cortar tras la cabecera provisional o
  tras los datos deja `invl` y Loader3 descarta la vía cálida. Cortar antes
  de la primera escritura conserva la imagen anterior. El escritor puede
  regenerarla desde una cabecera a cero y deja intacta la cola de la partición.
  En fase 0 produce `prof` y en fase 4 deja `invl`.
  [Corte antes del sello](../../reports/evidence/g22-wbi-writer-20261127/interrupted.jsonl).
- **Primera dependencia de la reanudación.** La imagen nueva y la de fábrica
  recorren **3001 instrucciones observadas**, incluida la última que falla.
  En `0x8004fbfc` el kernel intenta escribir **0** a `0xf8002100`
  (`CXD90014_PL310_BASE + L2X0_CTRL`) para deshabilitar la caché L2 antes de
  configurarla. El banco se detiene en ese registro sin emular.
  [Traza Sony](../../reports/evidence/g22-wbi-writer-20261127/stock-resume.json).

## Reproducción y pendiente

```bash
.venv/bin/python scripts/gui/harness/wbi_loader3.py /ruta/bootloader.bin /ruta/nflasha5
.venv/bin/python -m scripts.gui.harness.wbi_writer /ruta/bootloader.bin /ruta/vmlinux.bin --resume-steps 5000
A6000_WBI_BOOTLOADER=/ruta/bootloader.bin A6000_WBI_KERNEL=/ruta/vmlinux.bin \
  .venv/bin/python -m pytest tests/test_g22_wbi_loader3.py tests/test_g22_wbi_writer.py -q
```

El G22 interactivo carga el kernel Debian directamente en QEMU. Falta iniciar
la escritura desde la suspensión del invitado Sony con sus páginas reales,
completar la reanudación desde el PL310 hasta una sesión utilizable y
contrastar cada caso con la cámara. El siguiente punto de prueba es modelar el
PL310 con los registros y el protocolo de invalidación de `pl310.S`, repetir
la comparación con ambas imágenes y registrar la siguiente transición del kernel.
