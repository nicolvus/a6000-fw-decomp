#!/bin/sh
# arranca_ae2.sh NOMBRE ESCENA [K] [EXTRA_ADICIONAL]
# Arranca una sesión de la máquina completa desde la NAND sellada, con el sensor en
# ESCENA, la palanca 202 (rejilla) y la 203 (salida de la medida en el objeto de la AE)
# puestas, y el dial en A.
set -e
N="$1"
ESCENA="$2"
K="${3:-300}"
EXTRA_MAS="${4:-}"
P=/home/nicolas/Documents/a6000/sony-a6000-electronic-shutter/.venv/bin/python
R=/home/nicolas/Documents/a6000/work/camara-integrado
E=$R/build/emu434
D=$E/$N
mkdir -p "$D"
cp --reflink=auto "$E/usb/escalera.nand" "$D/camara.nand"
cd /home/nicolas/Documents/a6000/work/auditoria-427-codex
SENSOR="$R/$ESCENA" \
EXTRA="-global cxd90014-opd.medida=file:$D/vm/sensor.pgm -global cxd90014-opd.medida-escala=16 -global cxd90014-opd.medida-ae=on -global cxd90014-opd.medida-ae-k=$K -trace enable=cxd_opd_medida $EXTRA_MAS" \
MODE_DIAL=",mode-dial=5" \
A6000_COMPLETO="$HOME/.cache/a6000-emu/maq-pruebas" \
A6000_ANALISIS=/home/nicolas/Documents/a6000/sony-a6000-electronic-shutter/analysis \
nohup nice -n 5 $P $R/scripts/emu_pruebas/srv.py "$D/camara.nand" "$D/sd.img" "$D" "$D/api.sock" > "$D/srv.log" 2>&1 &
echo "srv lanzado en $D"
