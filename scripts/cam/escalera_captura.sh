#!/bin/bash
# Bucle de captura del paso 1: espera enlace, arma el cfg, y tras la conversión lee boottime+klog cada 4 s.
R=${R:-$(cd "$(dirname "$0")/../.." && pwd)}; S=${S:-/tmp/a6000-escalera}; C=$S/cap; mkdir -p $C $S/coldoff; n=0
rd() { OUT=$1 ADDR=$2 SIZE=0x20000 timeout 25 openocd -f $R/scripts/cam/swd_leer_klog.cfg > /dev/null 2>&1; }
up() { timeout 8 openocd -c "adapter driver cmsis-dap; transport select swd; adapter speed 1000; swd newdap a6000 tap -enable; dap create a6000.dap -chain-position a6000.tap; init; shutdown" > /dev/null 2>&1; }
while true; do
  echo "$(date +%T) esperando enlace"
  until up; do sleep 3; done
  n=$((n+1)); echo "$(date +%T) enlace arriba (ciclo $n); espero 12 s"
  sleep 12
  rd $C/c$n-klog-pre.bin 0x834E0000; rd $C/c$n-bt-pre.bin 0x834C0000
  echo "$(date +%T) armando cfg"
  rm -f $S/coldoff/fin-captura
  ( cd $R/scripts/cam && DIR=$S/coldoff openocd -f swd_upm_coldoff_0x27.cfg > $C/c$n-cfg.log 2>&1 )
  grep -E "ARMED|HIT|NATIVE|CONVERTED|FIN|INTERRUPTED|rror" $C/c$n-cfg.log | sed "s/^/  cfg: /"
  k=0
  while rd $C/c$n-bt-$k.bin 0x834C0000; do
    rd $C/c$n-klog-$k.bin 0x834E0000
    echo "$(date +%T) captura $k"; k=$((k+1)); sleep 4
  done
  echo "$(date +%T) enlace perdido tras $k capturas"
done
