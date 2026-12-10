# Parches de máquina fuera de la pila

Aquí van los parches que **no** entran en `../orden.txt` porque su contexto no aplica sobre la
pila actual. Se conservan como evidencia y para recuperar la instrumentación; si se quieren
usar, hay que reanclarlos sobre el `sony_a6000.c` resultante de la pila y añadirlos a orden.txt.

- `113-nand-devinfo-defecto-escalera.patch` (tema 13, salió de la pila el 07-12-2026): devolvía
  el **defecto** del `devinfo` a las palabras viejas del emulador (`0x800 / 0x2e / 0xc350`) para
  que arrancara la NAND de 4096 B de página. Su hunk lo pisaba entero `182` (las palabras de la
  cámara) y lo que de verdad faltaba era la **geometría del chip**, que resolvió `184`. Medido el
  07-12: la pila sin él produce el **mismo** `sony_a6000.c` (solo cambia el comentario) y la
  escalera por USB sella igual (`runs/esc184`, y la corrida de control `runs/esc-sin113`). Sin él,
  `182` pasa a añadir solo su comentario (`devinfo` de la cámara por defecto).
- `138-seguimiento-upm.patch` (tema 38): seguimiento de upm (base, `.data`, chequeo térmico).
  Medido con él: el camino térmico corre y upm lee 637 sellado → nivel 2; no hay publicación de
  av-cam tras reanudar. Informe: `reports/emu-wbi-100/tema-38-termica-medida.md`.
- `145-irq-ldec-pendiente.patch` (tema 45): IRQ del LDEC pendiente al reanudar, derivada del
  `save[5]` del GIC sellado (PA `0x80393F80`), y gancho de ack de 171/172 en el GIC. Medido: la IRQ
  se atiende a `Kernel Jump`+7,9 ms y retrasa `ACT_ALL` 522 ms, pero upm sigue leyendo 637 y no hay
  `0x13`. Informe: `reports/emu-wbi-100/tema-45-irq-ldec.md`.
