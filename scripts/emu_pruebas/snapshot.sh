#!/bin/sh
# snapshot.sh NOMBRE SNAP → con la sesión NOMBRE ya en la pantalla de disparo (tras reinicia.sh), guarda la cámara
# entera + NAND + SD en build/emu434/SNAP/ y PARA la sesión (queda en postmigrate). Se usa luego con:
#   SNAP=SNAP sh reinicia.sh OTRO      → arranca OTRO desde ese estado en ~1 s, sin `listo`.
# Mismos props/EXTRA/SENSOR/MODE_DIAL que al guardar, o el load falla.
SP=$(cd "$(dirname "$0")" && pwd)
P=/home/nicolas/Documents/a6000/sony-a6000-electronic-shutter/.venv/bin/python
E=/home/nicolas/Documents/a6000/work/camara-integrado/build/emu434
S=$E/$2; mkdir -p $S; rm -f $S/estado.mig
timeout 300 $P $SP/c.py "{\"cmd\":\"guardar\",\"mig\":\"$S/estado.mig\"}" | cut -c1-200
cp --reflink=auto $E/$1/camara.nand $S/camara.nand
[ -f $E/$1/sd.img ] && cp --reflink=auto $E/$1/sd.img $S/sd.img
timeout 60 $P $SP/c.py '{"cmd":"parar"}' >/dev/null 2>&1
ls -l $S | tail -4
