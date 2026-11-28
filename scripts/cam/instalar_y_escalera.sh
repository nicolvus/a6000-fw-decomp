#!/bin/bash
# Instala un DAT con R48 (+ /setting verificada) y deja la escalera SSBI vigilada por SWD sin parar en el arranque:
# tras el Done espera a que la cámara salga del actualizador (USB fuera) y lanza escalera_captura.sh, que espera
# enlace SWD + 12 s, lee boottime/klog y solo entonces arma swd_upm_coldoff_0x27.cfg (sólo para en UPM_CMD_OFF_FACTOR).
# Uso: scripts/cam/instalar_y_escalera.sh PAQUETE.dat DIR_EVIDENCIA
set -u
R=$(cd "$(dirname "$0")/../.." && pwd)
E=$(mkdir -p "$2" && realpath "$2")
LIMPIA_SETTING=${LIMPIA_SETTING:-1} "$R/scripts/cam/r48_instalar.sh" "$1" "$E/install.log" || exit $?
echo "$(date +%T) instalado; espero a que la cámara salga del actualizador" | tee -a "$E/install.log"
while lsusb | grep -qiE '054c:(0994|03e2)'; do sleep 2; done
echo "$(date +%T) fuera del actualizador; vigilancia SWD" | tee -a "$E/install.log"
R=$R S=$E exec "$R/scripts/cam/escalera_captura.sh"
