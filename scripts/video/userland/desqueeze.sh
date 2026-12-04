#!/bin/sh
# De-squeeze de los clips OpenGate 1920×1080 de la SD, DENTRO de la cámara.
# Mismo disparo que LUT/lutdcim.sh: por telnet,
#     sh /android/mnt/sdcard/LUT/desqueeze.sh
# y para deshacerlo (quita el pasp y deja el clip como estaba):
#     sh /android/mnt/sdcard/LUT/desqueeze.sh -r
# Sin argumentos recorre DCIM/*/*.MP4 y DCIM/*/*.mp4; con argumentos, solo esos ficheros (el vigilante
# LUT/desqueeze_watch.sh le pasa uno). El binario es idempotente: si el clip ya
# declara 27:32 no lo toca (no cambia ni la fecha), así que se puede repetir.
# Los ficheros se abren en lectura/escritura: la cámara no debe estar grabando ni
# reproduciendo el clip cuando se lanza. Solo escribe el log en LUT/desqueeze.log.
SD=${DESQ_SD:-/android/mnt/sdcard}
BIN=${DESQ_BIN:-/tmp/desqueeze}
LOG=${DESQ_LOG:-$SD/LUT/desqueeze.log}
RESTAURAR=""
case $1 in
    -r) RESTAURAR=-r; shift ;;
    -*) echo "uso: sh desqueeze.sh [-r] [ARCHIVO...]" >&2; exit 2 ;;
esac
[ $# -gt 0 ] || set -- "$SD"/DCIM/*/*.MP4 "$SD"/DCIM/*/*.mp4
[ -x "$BIN" ] || { cp "$SD/LUT/desqueeze" "$BIN" && chmod 755 "$BIN"; } || exit 1
n=0 fallos=0
for f in "$@"; do
    [ -f "$f" ] || continue
    if "$BIN" $RESTAURAR "$f" 2>>"$LOG"; then
        n=$((n + 1))
    else
        fallos=$((fallos + 1))
        echo "fallo: $f" >>"$LOG"
    fi
done
echo "desqueeze $RESTAURAR: $n clips, $fallos fallos" >>"$LOG"
echo "desqueeze $RESTAURAR: $n clips, $fallos fallos"
[ "$fallos" -eq 0 ] || exit 3
