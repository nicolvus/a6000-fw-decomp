#!/bin/sh
# reinicia.sh CARPETA → para la sesión actual y arranca otra desde la NAND 4.31 sellada en CARPETA
SP=$(cd "$(dirname "$0")" && pwd)
P=/home/nicolas/Documents/a6000/sony-a6000-electronic-shutter/.venv/bin/python
E=/home/nicolas/Documents/a6000/work/camara-integrado/build/emu434
timeout 60 $P $SP/c.py '{"cmd":"parar"}' >/dev/null 2>&1; sleep 4
D=$E/$1; mkdir -p $D; cp --reflink=auto $E/usb/escalera.nand $D/camara.nand
sed -i "s|build/emu434/[A-Za-z0-9_.-]*|build/emu434/$1|g" $SP/c.py $SP/k.py $SP/foto.py $SP/exif.py
cd /home/nicolas/Documents/a6000/work/auditoria-427-codex
A6000_COMPLETO=${A6000_COMPLETO:-$HOME/.cache/a6000-emu/maq-pruebas} A6000_ANALISIS=/home/nicolas/Documents/a6000/sony-a6000-electronic-shutter/analysis nohup nice -n 5 $P $SP/srv.py $D/camara.nand $D/sd.img $D $D/api.sock > $D/srv.log 2>&1 &
until grep -q 'escuchando\|Traceback' $D/srv.log; do sleep 3; done
timeout 600 $P $SP/c.py '{"cmd":"listo","tope":240}' | cut -c1-60
