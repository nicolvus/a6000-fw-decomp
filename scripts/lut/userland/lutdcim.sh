#!/bin/sh
# G91 — en la cámara (telnet): aplica un .cube completo a los JPEG de DCIM que aún no
# tengan copia en LUT_OUT. Los originales no se tocan.
# Uso: sh lutdcim.sh [LUT/LUT1.cube] [calidad] [ultima]      (rutas relativas a la SD; `ultima` = solo la foto más reciente)
# G123/F3: el grano lo elige el menú Film → Grano; el hilo de la GUI deja la intensidad (0…100) en
# /tmp/film_grano y aquí solo se pasa a `lutjpg -t` (0 = sin textura, como antes). El **tamaño** del grano (FILM-16:
# 1 = grano fino de ~2 px, 4 = grueso, 8 = sólo grumos) va por `-n`; se ajusta por lote con FILM_GRANO_TAM sin
# ficheros nuevos, y por defecto es 1 (el de la emulsión, modelo `pelicula` de `textura.c`).
# En la cámara las cinco rutas son fijas. Solo para la prueba del PC (`tests/lut/test_grano_cadena.py`) se
# pueden apuntar a otro sitio con LUT_SD, LUTJPG_BIN, FILM_GRANO, FILM_GRANO_TAM y MEMINFO.
SD=${LUT_SD:-/android/mnt/sdcard}
BIN=${LUTJPG_BIN:-/tmp/lutjpg}
GRANO_FICH=${FILM_GRANO:-/tmp/film_grano}
TAM=${FILM_GRANO_TAM:-1}
case $TAM in ''|*[!0-9]*) TAM=1 ;; esac
[ "$TAM" -ge 1 ] && [ "$TAM" -le 16 ] || TAM=1
MEMINFO=${MEMINFO:-/proc/meminfo}
CUBE=$SD/${1:-LUT/LUT1.cube}
Q=${2:-98}
# G123/F3: intensidad del grano vigente al arrancar el lote (0…100). Sin fichero o 0 → sin `-t`.
G=$(cat "$GRANO_FICH" 2>/dev/null | sed 's/[^0-9]//g')   # sin `tr`: el busybox de la cámara no lo trae
[ -n "$G" ] || G=0
[ "$G" -le 100 ] 2>/dev/null || G=100
case $G in
    0) T="" ;;
    *) T="-t $G,0,0,0" ;;
esac
# La salida lleva el grano aplicado en la ruta: al cambiarlo en el menú, la foto se rehace con el grano
# nuevo en vez de omitirse por existir ya la copia (auditoría del 03-12, punto 3). Sin grano, la ruta es
# la de G91 (LUT_OUT/<cube>/…).
OUT=$SD/LUT_OUT/$(basename "$CUBE" .cube)${T:+/g$G}
[ -x $BIN ] || { cp $SD/LUT/lutjpg $BIN && chmod 755 $BIN; } || exit 1
# Con textura la imagen entera va en memoria: 3·w·h (RGB) + 2·w·h (luminancia y máscara) ≈ 120 MB a 24 MP.
# Si no cabe, `textura.c` volvía sin avisar y el JPEG salía sin grano: mejor no procesar y decirlo (exit 2).
if [ -n "$T" ]; then
    LIBRE=$(sed -n 's/^MemAvailable: *//p' "$MEMINFO" 2>/dev/null | sed 's/[^0-9]//g')
    if [ -n "$LIBRE" ] && [ "$LIBRE" -lt 150000 ]; then
        echo "sin memoria para la textura: ${LIBRE} kB disponibles, hacen falta ~150000 kB" >&2
        exit 2
    fi
fi
mkdir -p "$OUT" || exit 1
if [ "$3" = ultima ]; then
    lista=$(ls -t $SD/DCIM/*/*.JPG 2>/dev/null | sed -n '1p')   # sin `head`: no está en la cámara
else
    lista=$(ls $SD/DCIM/*/*.JPG 2>/dev/null)
fi
n=0 fallos=0
for f in $lista; do
    [ -f "$f" ] || continue
    o=$OUT/$(basename "$(dirname "$f")")_$(basename "$f")   # 100MSDCF_DSC01234.JPG: sin choques entre carpetas
    [ -f "$o" ] && continue
    # -r: coste mínimo (mosaico de grano, viñeta separable, halo a 1/8): mismo byte, la mitad de tiempo
    if $BIN -r -n $TAM -q $Q $T "$CUBE" "$f" "$o"; then
        n=$((n + 1))
    else
        fallos=$((fallos + 1))
        echo "fallo: $f" >&2
    fi
done
echo "$n fotos -> $OUT${T:+ ($T)}"
[ "$fallos" -eq 0 ] || exit 3
