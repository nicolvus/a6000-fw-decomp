#!/bin/sh
# G91 — en la cámara (telnet): aplica un .cube completo a todos los JPEG de DCIM que aún no
# tengan copia en LUT_OUT. Los originales no se tocan.
# Uso: sh lutdcim.sh [LUT/LUT1.cube] [calidad]      (rutas relativas a la SD)
# G123: el grano lo elige el menú Film → Grano; el hilo de la GUI deja la intensidad (0…12) en
# /tmp/film_grano y aquí solo se pasa a `lutjpg -t` (0 = sin textura, como antes).
SD=/android/mnt/sdcard
CUBE=$SD/${1:-LUT/LUT1.cube}
Q=${2:-98}
OUT=$SD/LUT_OUT/$(basename "$CUBE" .cube)
BIN=/tmp/lutjpg
[ -x $BIN ] || { cp $SD/LUT/lutjpg $BIN && chmod 755 $BIN; } || exit 1
G=$(cat /tmp/film_grano 2>/dev/null | tr -dc 0-9)
case $G in
    ''|0) T="" ;;
    *) T="-t $G,0,0,0" ;;
esac
mkdir -p "$OUT" || exit 1
n=0
for f in $SD/DCIM/*/*.JPG; do
    [ -f "$f" ] || continue
    o=$OUT/$(basename "$(dirname "$f")")_$(basename "$f")   # 100MSDCF_DSC01234.JPG: sin choques entre carpetas
    [ -f "$o" ] && continue
    $BIN -q $Q $T "$CUBE" "$f" "$o" && n=$((n + 1)) || echo "fallo: $f"
done
echo "$n fotos -> $OUT${T:+ ($T)}"
