#!/bin/zsh
# luz.sh ETIQUETA PUERTO LUZ → gdb suma LUZ al presupuesto de la decisión y se suelta solo tras ella; dispara y espera el JPEG
SP=${0:A:h}; P=/home/nicolas/Documents/a6000/sony-a6000-electronic-shutter/.venv/bin/python
E=$1; PT=$2
$P $SP/c.py "{\"cmd\":\"hmp\",\"orden\":\"gdbserver tcp::$PT\"}" >/dev/null
sed "s/PUERTO/$PT/;s/LUZ/$3/" $SP/luz.gdb.tpl > $SP/luz-$E.gdb
timeout 900 gdb -q -nx -batch -x $SP/luz-$E.gdb > $SP/luz-$E.log 2>&1 &
sleep 3
n0=$($P $SP/c.py '{"cmd":"sd"}' | grep -oE 'DSC[0-9]+' | wc -l)
$P $SP/c.py '{"cmd":"tecla","k":"spc","ms":1500}' >/dev/null
for i in $(seq 36); do sleep 5; n=$($P $SP/c.py '{"cmd":"sd"}' | grep -oE 'DSC[0-9]+' | wc -l); [ $n -gt $n0 ] && break; done
grep -E 'ENTRA|CUEVA|SUELO|SALE' $SP/luz-$E.log; pgrep -f "luz-$E.gdb" >/dev/null && echo "gdb sigue enganchado"
echo "fotos $n0 -> $n tras $((i*5)) s"
