# Parches de máquina fuera de la pila

Aquí van los parches que **no** entran en `../orden.txt` porque su contexto no aplica sobre la
pila actual. Se conservan como evidencia y para recuperar la instrumentación; si se quieren
usar, hay que reanclarlos sobre el `sony_a6000.c` resultante de la pila y añadirlos a orden.txt.

- `138-seguimiento-upm.patch` (tema 38): seguimiento de upm (base, `.data`, chequeo térmico).
  Medido con él: el camino térmico corre y upm lee 637 sellado → nivel 2; no hay publicación de
  av-cam tras reanudar. Informe: `reports/emu-wbi-100/tema-38-termica-medida.md`.
