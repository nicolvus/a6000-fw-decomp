# Parches de máquina fuera de la pila

Aquí van los parches que **no** entran en `../orden.txt` porque su contexto no aplica sobre la
pila actual. Se conservan como evidencia y para recuperar la instrumentación; si se quieren
usar, hay que reanclarlos sobre el `sony_a6000.c` resultante de la pila y añadirlos a orden.txt.

- `138-seguimiento-upm.patch` (tema 38): seguimiento de upm (base, `.data`, chequeo térmico).
  Medido con él: el camino térmico corre y upm lee 637 sellado → nivel 2; no hay publicación de
  av-cam tras reanudar. Informe: `reports/emu-wbi-100/tema-38-termica-medida.md`.
- `145-irq-ldec-pendiente.patch` (tema 45): IRQ del LDEC pendiente al reanudar, derivada del
  `save[5]` del GIC sellado (PA `0x80393F80`), y gancho de ack de 171/172 en el GIC. Medido: la IRQ
  se atiende a `Kernel Jump`+7,9 ms y retrasa `ACT_ALL` 522 ms, pero upm sigue leyendo 637 y no hay
  `0x13`. Informe: `reports/emu-wbi-100/tema-45-irq-ldec.md`.
- `184-nand-chip-de-la-camara.patch` (ficha D-30/D-32): el modelo NAND pasa a servir el chip de la
  cámara —2048 B de página, 4096 bloques, dos planos, el `init_param` medido en el eSRAM— y reparte
  los grupos de dos planos como dice `nand.ko` (`2*par + plano`, página lineal con los planos
  turnándose, `read_extra_of_top_pages` de par en par). Medido con él: la provisión termina en
  `a6k-provision: OK` y el kernel lee la tabla de particiones entera; **falta** llegar a `init (1)`
  (`runs/diag184c`, `runs/diag184d`). Detalle: `docs/emu/NAND_PROTOCOL.md` §1.3.
