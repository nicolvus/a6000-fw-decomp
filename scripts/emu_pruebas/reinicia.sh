#!/bin/sh
# reinicia.sh CARPETA → para la sesión actual y arranca otra desde la NAND 4.31 sellada en CARPETA
# El servidor va con `setsid`: si quien lo lanza muere (o su grupo de procesos recibe un HUP al
# terminar la llamada que lo arrancó), la sesión sigue viva. Medido el 09-12-2026: sin `setsid` el
# QEMU moría con `terminating on signal 1` en cuanto terminaba la herramienta que lanzaba el guion,
# y la cámara se quedaba a medias (build/emu434/e3a/vm/qemu.log).
SP=$(cd "$(dirname "$0")" && pwd)
P=/home/nicolas/Documents/a6000/sony-a6000-electronic-shutter/.venv/bin/python
E=/home/nicolas/Documents/a6000/work/camara-integrado/build/emu434
timeout 60 $P $SP/c.py '{"cmd":"parar"}' >/dev/null 2>&1
# Hasta que no quede QEMU (antes: 4 s fijos). Los nombres REALES son tres: `qemu-a6000-audi` no existe
# en `maq-ae`/`maq-pruebas` (el binario se llama `qemu-system-arm`), así que con aquel nombre la espera
# no esperaba nada y la sesión nueva arrancaba con la anterior soltando su ~1,5 GB (medido el 13-12-2026,
# reports/humo-436-20261213.md §2.4).
n=0; while { pgrep -x qemu-system-arm || pgrep -x qemu-a6000-audit || pgrep -x qemu-a6000-audi; } >/dev/null && [ $n -lt 200 ]; do sleep 0.3; n=$((n+1)); done
# SNAP=auto: la base «lista» se crea sola la primera vez (arranque en frío + `listo` + guardar) y se reutiliza después. La clave
# es NAND + binario de QEMU + MODE_DIAL/EXTRA/SENSOR; con otra NAND o motor sale otra base. Borrar: rm -rf $E/auto-*
if [ "$SNAP" = auto ]; then
  Q=${A6000_COMPLETO:-$HOME/.cache/a6000-emu/maq-pruebas}/a6000-qemu/qemu/build/qemu-a6000-audit
  KEY=auto-$(printf '%s' "$(sha256sum $E/usb/escalera.nand | cut -c1-16)$(stat -L -c %Y $Q)$MODE_DIAL$EXTRA$SENSOR" | sha256sum | cut -c1-10)
  if [ ! -f $E/$KEY/estado.mig ]; then
    echo "base $KEY: no existe, se crea (arranque en frío una sola vez)"
    SNAP= sh $0 $1-base && sh $SP/snapshot.sh $1-base $KEY >/dev/null
  fi
  SNAP=$KEY
fi
D=$E/$1; mkdir -p $D
# SNAP=CARPETA (hecha con snapshot.sh): arranca desde ese estado guardado en ~1 s en vez de ~16 s + `listo`.
if [ -n "$SNAP" ]; then
  cp --reflink=auto $E/$SNAP/camara.nand $D/camara.nand
  [ -f $E/$SNAP/sd.img ] && cp --reflink=auto $E/$SNAP/sd.img $D/sd.img
  export RESTAURA=$E/$SNAP/estado.mig
else
  cp --reflink=auto $E/usb/escalera.nand $D/camara.nand
fi
sed -i "s|build/emu434/[A-Za-z0-9_.-]*|build/emu434/$1|g" $SP/c.py $SP/k.py $SP/foto.py $SP/exif.py
cd /home/nicolas/Documents/a6000/work/auditoria-427-codex
A6000_COMPLETO=${A6000_COMPLETO:-$HOME/.cache/a6000-emu/maq-pruebas} A6000_ANALISIS=/home/nicolas/Documents/a6000/sony-a6000-electronic-shutter/analysis setsid nohup nice -n 5 $P $SP/srv.py $D/camara.nand $D/sd.img $D $D/api.sock > $D/srv.log 2>&1 &
until grep -q 'escuchando\|Traceback' $D/srv.log; do sleep 0.3; done
if [ -n "$SNAP" ]; then timeout 60 $P $SP/c.py '{"cmd":"hmp","orden":"system_wakeup"}' >/dev/null; timeout 60 $P $SP/c.py '{"cmd":"estado"}' | cut -c1-120
else timeout 600 $P $SP/c.py '{"cmd":"listo","tope":240}' | cut -c1-60; fi
