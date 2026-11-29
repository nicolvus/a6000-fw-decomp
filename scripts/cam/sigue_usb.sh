#!/bin/bash
# Seguimiento pasivo (sin SWD) de la cámara por USB: una línea en cada cambio de estado (desconectada, carga
# 054c:0994, normal 054c:07c4, actualizador 054c:03e2). Para la escalera BIS, donde el SWD puede estorbar.
prev=""; t0=$(date +%s)
while true; do
  id=$(lsusb | grep -ioE '054c:[0-9a-f]{4}' | head -1)
  case "${id,,}" in
    054c:07c4) e="encendida (USB normal)";; 054c:0994) e="carga/arranque (054c:0994)";;
    054c:03e2) e="actualizador (054c:03e2)";; "") e="sin USB (apagada o reiniciando)";; *) e="USB $id";;
  esac
  [ "$e" != "$prev" ] && { echo "$(date +%T) (+$(( $(date +%s) - t0 )) s) $e"; prev=$e; }
  sleep 1
done
