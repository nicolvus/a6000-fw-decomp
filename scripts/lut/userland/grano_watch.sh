#!/bin/sh
# Vigilante del grano (FILM-16) DENTRO de la cámara, sin PC: lo lanza /usr/bin/s_start_android.sh en cada arranque con
#     ( trap '' HUP; exec /bin/sh /android/mnt/sdcard/LUT/grano_watch.sh ) >/tmp/grano_watch.log 2>&1 &
# Espera a que Android monte la SD (antes no hay /android/mnt/sdcard/LUT) y cada ~20 s mira **solo la foto más
# reciente** de DCIM/*/*.JPG: si lleva ≥10 s sin cambiar de fecha (no se está escribiendo) y no está ya en el
# estado, llama a `lutdcim.sh <cube> 98 ultima`, que deja la copia con grano en LUT_OUT/<lut>/g<grano>/…  El
# original no se toca y el estado vive en /tmp, no en la tarjeta. Una pasada por foto, sin repetir.
# Sin `/tmp/film_grano` (o con 0) no hace nada: intensidad 0 = sin grano, y el lote no tiene nada que aplicar.
# `trap '' HUP`: G29 midió que un hijo `( … ) &` del script de arranque muere; este busybox no trae setsid ni
# nohup (91 applets), así que la única forma de sobrevivir al shell padre es ignorar HUP.
SD=${GRANO_SD:-/android/mnt/sdcard}
EST=${GRANO_ESTADO:-/tmp/grano_watch.estado}
CADA=${GRANO_CADA:-20}
QUIETO=${GRANO_QUIETO:-10}
CUBE=${GRANO_CUBE:-LUT/LUT1.cube}
Q=${GRANO_CALIDAD:-98}
GRANO=${FILM_GRANO:-/tmp/film_grano}          # lo escribe el hilo de la GUI (menú Film → Grano)
trap '' HUP
echo "grano: inicio $(date) pid $$"
# El `grep` del busybox de la cámara (1.13.4) NO tiene `-x` (medido en el chroot con el busybox real: `grep
# -qxF` devolvía 2 y el vigilante reprocesaba todo en cada vuelta). La comparación exacta se hace leyendo el
# estado con el builtin `read`, igual que el vigilante del de-squeeze.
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
    g=$(cat "$GRANO" 2>/dev/null | sed 's/[^0-9]//g')   # sin `tr`: el busybox de la cámara no lo trae
    [ -n "$g" ] || g=0
    if [ "$g" -ge 1 ] 2>/dev/null && [ -f "$SD/LUT/lutdcim.sh" ] && [ -w /tmp ]; then
        f=$(ls -t "$SD"/DCIM/*/*.JPG 2>/dev/null | sed -n '1p')   # la más reciente, como `ultima` del lote
        if [ -n "$f" ] && [ -f "$f" ]; then
            t=$(date -r "$f" +%s 2>/dev/null) || t=""
            if [ -n "$t" ] && [ $(($(date +%s) - t)) -ge "$QUIETO" ]; then
                if ! visto "$t" "$f"; then
                    /bin/sh "$SD/LUT/lutdcim.sh" "$CUBE" "$Q" ultima >/dev/null 2>&1 || echo "grano: fallo $f"
                    # queda visto aunque falle (si no, reintentaría cada ronda y el log crecería sin freno);
                    # el lote a mano lo reintenta. La fecha es la de la foto, que no se toca: no se repite.
                    echo "$t $f" >>"$EST"
                fi
            fi
        fi
    fi
    [ "$n" = "${GRANO_VUELTAS:-}" ] && break
    sleep "$CADA"
done
