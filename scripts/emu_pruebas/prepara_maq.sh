#!/bin/sh
# prepara_maq.sh → ~/.cache/a6000-emu/maq-pruebas: el motor de la auditoría con `qemu-system-arm` y `qemu-a6000-audit`
# (completa.py y run.sh piden nombres distintos; el caché de la auditoría solo trae el segundo). Solo enlaces, no copia nada.
C=/home/nicolas/Documents/a6000/work/auditoria-427-codex/build/auditoria-camara/cache
M=${A6000_COMPLETO:-$HOME/.cache/a6000-emu/maq-pruebas}
mkdir -p "$M/a6000-qemu/qemu/build"
for x in "$C"/*; do [ "$(basename "$x")" = a6000-qemu ] || ln -sfn "$x" "$M/"; done
for x in "$C"/a6000-qemu/*; do [ "$(basename "$x")" = qemu ] || ln -sfn "$x" "$M/a6000-qemu/"; done
B=$C/a6000-qemu/qemu/build
ln -sfn "$B/pc-bios" "$M/a6000-qemu/qemu/build/pc-bios"
ln -sfn "$B/qemu-a6000-audit" "$M/a6000-qemu/qemu/build/qemu-a6000-audit"
ln -sfn "$B/qemu-a6000-audit" "$M/a6000-qemu/qemu/build/qemu-system-arm"
echo "$M"
