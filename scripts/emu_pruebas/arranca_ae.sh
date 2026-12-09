#!/bin/sh
# arranca_ae.sh NOMBRE ESCENA [K] [EXTRA_ADICIONAL]
# Arranca una sesión de la máquina completa desde la NAND sellada, con el sensor en
# ESCENA, la palanca 202 (rejilla) y la 204 (ventana del presupuesto de luz de la AE)
# puestas, y el dial en A.
#
# `setsid` no es adorno: sin él QEMU muere con SIGHUP en cuanto termina la herramienta
# que lanzó este guion (medido el 09-12-2026, igual que en `reinicia.sh`) y la sesión se
# queda a medias.  Y las variables van pegadas a la orden: una línea de comentario en
# medio de una continuación con `\` corta la cadena y el invitado arranca sin palancas
# ni dial (pasó el 09-12-2026: el motor salió en P y sin `-global`).
# `NAND=ruta` elige la NAND que se copia (la 4.35 sellada en la prueba de humo);
# por omisión, la sellada de la 4.34, que es la referencia de las medidas de la AE.
# `A6000_COMPLETO` elige el motor (por omisión `maq-pruebas`; las palancas 202-206 están en `maq-ae`).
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
NAND="${NAND:-$E/usb/escalera.nand}"
# SNAP=CARPETA (de snapshot.sh o ae_serie_arranques.py): NAND/SD y estado de la cámara guardados; arranca con -incoming,
# sin `listo`. Mismas escena, K y EXTRA_ADICIONAL que al guardar.
if [ -n "$SNAP" ]; then
  cp --reflink=auto "$E/$SNAP/camara.nand" "$D/camara.nand"
  [ -f "$E/$SNAP/sd.img" ] && cp --reflink=auto "$E/$SNAP/sd.img" "$D/sd.img"
  export RESTAURA="$E/$SNAP/estado.mig"
else
  cp --reflink=auto "$NAND" "$D/camara.nand"
fi
cd /home/nicolas/Documents/a6000/work/auditoria-427-codex
SENSOR="$R/$ESCENA" \
EXTRA="-global cxd90014-opd.medida=file:$D/vm/sensor.pgm -global cxd90014-opd.medida-escala=16 -global cxd90014-opd.medida-ae=on -global cxd90014-opd.medida-ae-k=$K -trace enable=cxd_opd_medida $EXTRA_MAS" \
MODE_DIAL=",mode-dial=5" \
A6000_COMPLETO="${A6000_COMPLETO:-$HOME/.cache/a6000-emu/maq-pruebas}" \
A6000_ANALISIS=/home/nicolas/Documents/a6000/sony-a6000-electronic-shutter/analysis \
setsid nohup nice -n 5 $P "$R/scripts/emu_pruebas/srv.py" "$D/camara.nand" "$D/sd.img" "$D" "$D/api.sock" > "$D/srv.log" 2>&1 &
echo "srv lanzado en $D"
