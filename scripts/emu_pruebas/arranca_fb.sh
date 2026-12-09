#!/bin/sh
# arranca_fb.sh NOMBRE [SEGUNDOS_DE_LATIDO]
# Arranca una sesión de la máquina completa desde la NAND sellada de la 4.34, espera a la
# pantalla de disparo y deja un **latido** (medio disparo cada 20 s) para que el ahorro de
# energía del modelo no la suspenda (D-43t): sin latido suspende a los ~94 s y apaga a los ~118 s.
# El latido se para con `parar_latido.sh NOMBRE`.
set -e
N="$1"
P=/home/nicolas/Documents/a6000/sony-a6000-electronic-shutter/.venv/bin/python
R=/home/nicolas/Documents/a6000/work/camara-integrado
E=$R/build/emu434
D=$E/$N
mkdir -p "$D"
if [ -f "$D/api.sock" ]; then
    timeout 60 $P "$R/scripts/emu_pruebas/ae_api.py" "$N" '{"cmd":"parar"}' >/dev/null 2>&1 || true
    sleep 4
fi
cp --reflink=auto "$E/usb/escalera.nand" "$D/camara.nand"
rm -f "$D/sd.img"
cd /home/nicolas/Documents/a6000/work/auditoria-427-codex
A6000_COMPLETO="$HOME/.cache/a6000-emu/maq-pruebas" \
A6000_ANALISIS=/home/nicolas/Documents/a6000/sony-a6000-electronic-shutter/analysis \
setsid nohup nice -n 5 $P "$R/scripts/emu_pruebas/srv.py" "$D/camara.nand" "$D/sd.img" "$D" "$D/api.sock" > "$D/srv.log" 2>&1 &
i=0
until grep -q 'escuchando\|Traceback' "$D/srv.log"; do
    sleep 2
    i=$((i+1))
    [ "$i" -gt 60 ] && { echo "el servidor no escucha"; exit 1; }
done
echo "servidor listo en $D"
