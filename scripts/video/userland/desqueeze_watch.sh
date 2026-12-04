#!/bin/sh
# Vigilante del de-squeeze (OpenGate 1920×1080 → DAR 3:2) DENTRO de la cámara, sin PC: lo lanza
# /usr/bin/s_start_android.sh en cada arranque con
#     ( trap '' HUP; exec /bin/sh /android/mnt/sdcard/LUT/desqueeze_watch.sh ) >/tmp/desqueeze_watch.log 2>&1 &
# Espera a que Android monte la SD (antes no hay /android/mnt/sdcard/LUT) y cada ~20 s pasa por
# LUT/desqueeze.sh solo los DCIM/*/*.MP4 que llevan ≥10 s sin cambiar de fecha (el que se está grabando
# cambia) y que no estaban ya puestos. El estado vive en /tmp, no en la tarjeta.
# `trap '' HUP`: G29 midió que un hijo `( … ) &` del script de arranque muere; este busybox no trae
# setsid ni nohup (91 applets), así que la única forma de sobrevivir al shell padre es ignorar HUP.
SD=${DESQ_SD:-/android/mnt/sdcard}
EST=${DESQ_ESTADO:-/tmp/desqueeze_watch.estado}
CADA=${DESQ_CADA:-20}
QUIETO=${DESQ_QUIETO:-10}
trap '' HUP
echo "watch: inicio $(date) pid $$"
# El `grep` del busybox de la cámara (1.13.4) NO tiene `-x` (`Usage: grep [-HhrilLnqvsoeFEABC]`), medido en
# el chroot con el busybox real: `grep -qxF` devolvía 2 y el vigilante reprocesaba todos los clips en cada
# vuelta. La comparación exacta se hace leyendo el estado (builtin `read`, sin depender de applets).
visto() {
    [ -f "$EST" ] || return 1
    while read -r t2 f2; do
        [ "$t2" = "$1" ] && [ "$f2" = "$2" ] && return 0
    done <"$EST"
    return 1
}
n=0
while :; do
    n=$((n + 1))
    if [ -f "$SD/LUT/desqueeze.sh" ] && [ -w /tmp ]; then        # /tmp de la cámara: vfat rw, sin noexec
        for f in "$SD"/DCIM/*/*.MP4; do
            [ -f "$f" ] || continue
            t=$(date -r "$f" +%s 2>/dev/null) || continue
            [ $(($(date +%s) - t)) -ge "$QUIETO" ] || continue
            visto "$t" "$f" && continue
            /bin/sh "$SD/LUT/desqueeze.sh" "$f" >/dev/null 2>&1 || echo "watch: fallo $f"
            # queda visto aunque falle (si no, reintentaría cada ronda y el log crecería sin freno);
            # la fecha es la de después, así que el clip puesto no se repite: el lote a mano lo reintenta
            echo "$(date -r "$f" +%s) $f" >>"$EST"
        done
    fi
    [ "$n" = "${DESQ_VUELTAS:-}" ] && break
    sleep "$CADA"
done
