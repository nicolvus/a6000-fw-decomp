#!/bin/bash
# Sigue el arranque o la escalera con estado_camara.sh cada PERIODO s e imprime una línea solo cuando cambia algo:
# reinicio (el klog vuelve a empezar), apagado (SWD sin respuesta), modo nuevo, cámara lista o WBI sellada.
# Guarda cada lectura en DIR/NNN-hhmmss. Uso: scripts/cam/sigue_arranque.sh DIR [PERIODO]
set -u
R=$(cd "$(dirname "$0")/../.." && pwd)
D=$1; P=${2:-30}; mkdir -p "$D"
prev_t=0; prev_e=""; arranques=0; i=0
while true; do
  i=$((i + 1)); sub=$D/$(printf %03d $i)-$(date +%H%M%S)
  l=$("$R/scripts/cam/estado_camara.sh" "$sub")
  t=$(echo "$l" | grep -oE 'klog [0-9]+' | grep -oE '[0-9]+'); t=${t:-0}
  e=$(echo "$l" | sed -E 's/klog [0-9.?]+ s; //')  # el estado sin el reloj
  if echo "$l" | grep -q '^ENCENDIDA' && { [ "$t" -lt "$prev_t" ] || [ "$prev_t" = 0 ]; }; then
    arranques=$((arranques + 1)); echo "$(date +%T) ARRANQUE $arranques: $l"
  elif [ "$e" != "$prev_e" ]; then
    echo "$(date +%T) $l"
  else
    rm -rf "$sub"
  fi
  echo "$l" | grep -q '^APAGADA' && t=0
  prev_t=$t; prev_e=$e
  echo "$l" | grep -q 'lista=sí' && echo "$l" | grep -q 'SSBI sellada=sí' && { echo "$(date +%T) ESCALERA TERMINADA"; exit 0; }
  sleep "$P"
done
