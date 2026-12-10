#!/bin/sh
# poda_sesiones.sh [DIAS] [--aplica] → lista (o borra con --aplica) SOLO `camara.nand`, `sd.img` y `*.mig` de las sesiones de
# build/emu434 y build/emu435 con más de DIAS días (30 por omisión) y sin QEMU en marcha. Los logs, JSON y capturas (la
# evidencia que citan los informes) y las bases `auto-*` NO se tocan. Por omisión solo informa: es dry-run.
DIAS=30; APLICA=0
for a in "$@"; do case "$a" in --aplica) APLICA=1 ;; *) DIAS=$a ;; esac; done
R=$(cd "$(dirname "$0")/../.." && pwd)
pgrep -x qemu-a6000-audi >/dev/null && { echo "hay una QEMU en marcha: no se poda" >&2; exit 1; }
find "$R/build/emu434" "$R/build/emu435" -mindepth 2 -maxdepth 2 -type f \( -name camara.nand -o -name sd.img -o -name '*.mig' \) \
  -mtime +"$DIAS" -not -path '*/auto-*' -printf '%s %p\n' 2>/dev/null | sort -rn | awk -v ap="$APLICA" '
  { t+=$1; n++; if (n<=10) printf "%.0f MB  %s\n", $1/1048576, $2 }
  END { printf "%d ficheros, %.1f GB aparentes (sd.img es dispersa y `camara.nand` va con reflink: lo liberado real es menor)\n", n, t/1073741824 }'
[ $APLICA = 1 ] && find "$R/build/emu434" "$R/build/emu435" -mindepth 2 -maxdepth 2 -type f \( -name camara.nand -o -name sd.img -o -name '*.mig' \) \
  -mtime +"$DIAS" -not -path '*/auto-*' -delete && echo "borrados"
exit 0
