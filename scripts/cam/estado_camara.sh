#!/bin/bash
# ¿Encendió la cámara? USB + una lectura SWD solo de lectura (AP de memoria: no detiene la CPU ni arma comparadores)
# del boottime (0x834C0000) y del klog (0x834E0000). Imprime el diagnóstico en una línea y guarda las lecturas.
# Uso: scripts/cam/estado_camara.sh [DIR_SALIDA]   (por defecto analysis/camera-dumps/estado-AAAAMMDD-HHMMSS)
set -u
R=$(cd "$(dirname "$0")/../.." && pwd)
D=${1:-$R/analysis/camera-dumps/estado-$(date +%Y%m%d-%H%M%S)}
mkdir -p "$D"
usb=$(lsusb | grep -ioE '054c:(07c4|0994|03e2)' | head -1)
case "${usb,,}" in
  054c:07c4) u="USB: modo normal (almacenamiento)";;
  054c:0994|054c:03e2) u="USB: actualizador";;
  *) u="USB: no aparece";;
esac
for x in bt:0x834C0000 kl:0x834E0000; do
  n=${x%%:*}
  OUT=$D/$n.bin ADDR=${x##*:} SIZE=0x20000 timeout 60 openocd -f "$R/scripts/cam/swd_leer_klog.cfg" > "$D/$n.openocd" 2>&1
  strings -n 4 "$D/$n.bin" > "$D/$n.txt" 2>/dev/null
done
if ! grep -q LEIDO "$D/bt.openocd"; then
  echo "APAGADA o en modo carga: el procesador no responde por SWD. $u. Saca y pon la batería y enciende."
  exit 1
fi
modo=$(grep -aoE 'Kernel Jump\[MODE#[0-9]+[^]]*\]' "$D/bt.txt" | tail -1)
t=$(grep -aoE '^\[ *[0-9]+\.[0-9]+\]' "$D/kl.txt" | tail -1 | tr -d '[] ')
listo=$(grep -acE 'EV CamReady|Tc 0E3' "$D/bt.txt")
sello=$(grep -acE 'SSBI Create Completed' "$D/kl.txt" "$D/bt.txt" | awk -F: '{s+=$2} END{print s}')
fallo=$(grep -aE 'BUG|Kernel panic|Oops' "$D/kl.txt" | head -1)
case "$modo" in
  *MODE#12*) m="escalera BIS (arranque en frío): no toques nada";;
  *MODE#11*) m="reanuda la WBI (batería)";;
  *MODE#2*) m="arranque hot (interruptor)";;
  *) m="modo ${modo:-desconocido}";;
esac
echo "ENCENDIDA: $m; ${modo:-sin Kernel Jump}; klog ${t:-?} s; lista=$([ "$listo" -gt 0 ] && echo sí || echo no); SSBI sellada=$([ "$sello" -gt 0 ] && echo sí || echo no); $u${fallo:+; FALLO: $fallo}"
