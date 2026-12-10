# G22-WBI — escritura, carga y comienzo de la reanudación en Sony 3.21

**Estado: PARCIAL (27-11-2026).** El banco guarda un marco de suspensión
nativo, escribe una imagen WBI nueva, la carga con Loader3 y vuelve al
llamador del kernel con la MMU activa. Este recorrido usa un llamador de
prueba. El WBI de fábrica también llega al llamador de su contexto guardado
con un puente experimental de la MMU en Unicorn. Pasa por `syscore_resume` y
activa CPU1. CPU1 atiende dos interrupciones de replanificación y programa
su temporizador. CPU0 alcanza la espera de interrupción. Quedan recuperar
una sesión Sony completa y comparar los casos con la cámara.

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
del kernel. El banco suministra páginas de prueba, modela el planificador WBI y
usa marcos LZ77 literales. Los callbacks de sector escriben en el mismo
`nflasha5` virtual que se entrega a Loader3. Un segundo llamado aislado a
`pm_finish` ejecuta la actualización nativa a WBI1 con la fase 3 preparada
por el banco. Esta llamada sigue aislada del recorrido de reanudación.

`scripts.gui.harness.wbi_suspend` parte de una MMU y pila de prueba para
ejecutar `cxd90014_cpu_suspend` (`0x4037bea0`) hasta su llamada al escritor
(`0x4037bf10`). La pila y la tabla de páginas que usa el WBI salen de ese
banco. El escritor sectorial corre en una VM separada sobre el estado capturado.
El lector conserva su RAM cuando continúa al código de reanudación. El modelo
del SoC cubre los registros usados por ese tramo y por la reanudación
temprana de placa. Los temporizadores tienen estado de control, comparación
y conteo lógico. El GIC conserva las máscaras devueltas por el kernel de su
propio estado guardado. En modo SMP, entrega la SGI de arranque a un segundo
Cortex-A9. Un acceso fuera del modelo detiene la traza.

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

- **Primera prueba de escritura y carga.** El kernel escribió 512 sectores desde el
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
- **Control con PL310 todavía desactivado.** La imagen nueva y la de fábrica
  recorren **3001 instrucciones observadas**, incluida la última que falla.
  En `0x8004fbfc` el kernel intenta escribir **0** a `0xf8002100`
  (`CXD90014_PL310_BASE + L2X0_CTRL`) para deshabilitar la caché L2 antes de
  configurarla. El banco se detiene en ese registro sin emular.
  [Traza Sony](../../reports/evidence/g22-wbi-writer-20261127/stock-resume.json).

- **Marco nativo y retorno, con una imagen recién escrita.** La suspensión
  guarda la pila en `0x807edfa0`. El escritor sella `WBI0` y Loader3
  restaura **15 páginas (60 KiB)** con el mismo SHA-256 que el estado
  capturado. El código de reanudación configura PL310 y SCU, activa la MMU y
  alcanza `resume_after_mmu` en `0x400524a0`. El `pop` nativo llega al
  llamador de prueba `0x407d0000` con `r0=0`, sin el puente opcional.
  [Ciclo de CPU](../../reports/evidence/g22-wbi-suspend-20261127/native-cycle.json).
- **WBI de fábrica y transición a VA.** Tras configurar PL310 y SCU, Unicorn
  detiene la captura al intentar ejecutar `0x80052484` con la MMU activa.
  El descriptor identidad restaurado `0x80011452` tiene XN. El puente
  experimental, activado por separado, verifica la secuencia `nop; mov pc,r1`
  y reproduce el salto a `0x400524a0` sin tocar la tabla de páginas. Eso
  explora la hipótesis de instrucciones precargadas en la CPU de la cámara.
  El kernel de fábrica vuelve nativamente a `0x40052234` con `r0=0` y
  alcanza la lectura del contador del temporizador 1 en `0xf240310c`. Esa
  medición corresponde al control previo al modelo de temporización.
  [Control sin puente](../../reports/evidence/g22-wbi-suspend-20261127/stock-mmu-exception.json) ·
  [Traza con puente](../../reports/evidence/g22-wbi-suspend-20261127/stock-mmu-bridge.json).

- **Reanudación de placa y arranque SMP.** Con el WBI Sony y el mismo
  puente, el kernel reconfigura el contador de perfil y ambos watchdogs,
  aplica las puertas de reloj PCIe/AVB, restaura las ocho palabras de
  habilitación del GIC y activa la interfaz CPU con prioridad `0xf0`.
  Rearma el temporizador 0 con comparación `10000` y limpia líneas PL310
  por dirección física. Tras **756 480 instrucciones observadas**, en
  `0x4004ac18` intenta escribir `0x00020001` en `GIC_DIST_SOFTINT`
  (`0xf8001f00`): SGI 1 con máscara para CPU1. El banco se detiene en
  ese intento cuando la opción SMP está desactivada.
  [Traza de syscore y SMP](../../reports/evidence/g22-wbi-syscore-20261127/stock-syscore.json).

- **Arranque efectivo de CPU1.** Con `--smp-resume` el segundo núcleo usa
  la misma RAM que CPU0. El banco proporciona afinidad MPIDR 1 y la SGI 1
  pendiente al salir de WFI. El código Sony lee INTACK y escribe EOI con
  valor 1. CPU1 cambia de tablas y efectúa el almacenamiento nativo
  `pen_release = -1` en la dirección física `0x803798f4`. CPU0 observa
  ese valor y `boot_secondary` retorna con `r0=0`. CPU1 ejecuta
  `set_cpu_online` y la máscara en RAM queda en `0x3`. La traza inicial
  terminaba al llegar a la primera SGI 3 (`IPI_RESCHEDULE`).
  [Traza con dos núcleos](../../reports/evidence/g22-wbi-smp-20261127/stock-cpu1-online.json).

- **Replanificación y temporizador.** Cada escritura de CPU0 de
  `0x00020003` a `0xf8001f00` desencadena una entrada IRQ modelada en CPU1.
  La CPU ejecuta el vector nativo `0xffff0018`, cuya página restaurada está
  en `0x80033000`. El manejador nativo confirma y finaliza ambas IRQ con
  ID 3 y recupera PC y CPSR en `0x40283a08` y `0x40283a10`. Entre ambas,
  el kernel programa el temporizador de CPU1 (canal 2 del banco
  compartido, control `0x1102` y comparación `10000`). CPU0 sigue hasta
  `wfi` en `0x40049e98`, tras 977 837 instrucciones observadas en el
  recorrido principal.
  [Traza de replanificación](../../reports/evidence/g22-wbi-reschedule-20261127/stock-reschedule.json).

## Reproducción y pendiente

```bash
.venv/bin/python scripts/gui/harness/wbi_loader3.py /ruta/bootloader.bin /ruta/nflasha5
.venv/bin/python -m scripts.gui.harness.wbi_writer /ruta/bootloader.bin /ruta/vmlinux.bin --resume-steps 5000
.venv/bin/python -m scripts.gui.harness.wbi_suspend /ruta/bootloader.bin /ruta/vmlinux.bin
.venv/bin/python -m scripts.gui.harness.wbi_loader3 /ruta/bootloader.bin /ruta/nflasha5 --resume-steps 1000000 --soc-mmio --mmu-bridge --smp-resume
A6000_WBI_BOOTLOADER=/ruta/bootloader.bin A6000_WBI_KERNEL=/ruta/vmlinux.bin A6000_WBI_STOCK=/ruta/nflasha5 \
  .venv/bin/python -m pytest tests/test_g22_wbi_loader3.py tests/test_g22_wbi_writer.py -q
```

El G22 interactivo carga el kernel Debian directamente en QEMU. El banco WBI
aún requiere un invitado Sony que suspenda con sus páginas reales y recupere
el espacio de usuario. El siguiente tramo del WBI de fábrica requiere
modelar el vencimiento del temporizador y la entrega de su IRQ al GIC
para avanzar desde la espera de CPU0. Falta la comparación
física de cada caso, incluida la regeneración, con la misma versión de
firmware y el mismo estado inicial.
