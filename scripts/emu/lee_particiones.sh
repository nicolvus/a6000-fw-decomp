#!/bin/bash
# Qué particiones ve Sony en una NAND emulada, sin escribir nada en ella.
#
#   scripts/emu/lee_particiones.sh NAND [LOG]
#
# Arranca el initramfs de provisión del emulador con el kernel del paquete y su propia pila NAND
# (`nand.ko`), pero con un `init.sh` que **no** escribe: solo carga los módulos e imprime
# `/proc/partitions`. Es la comprobación de fidelidad de D-15: una NAND bien programada tiene que dar
# las mismas particiones que la cámara (`nflasha0: p1 p2 … p23`), y una recién formateada, ninguna.
#
# Sale 0 si hay particiones y 1 si no las hay (o si QEMU no arranca).
set -u
[ -z "${A6000_COMPLETO:-}" ] && { echo "falta A6000_COMPLETO" >&2; exit 2; }
E="$A6000_COMPLETO/a6000-qemu"
NAND="${1:?uso: lee_particiones.sh NAND [LOG]}"
LOG="${2:-$(mktemp)}"
F="$E/firmware/unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked_unpacked"

if [ ! -f "$E/provision/prov-ro.cpio" ] || [ "$E/provision/init-ro.sh" -nt "$E/provision/prov-ro.cpio" ]; then
    sed 's|^a6kcopy 0x40000000 auto /dev/nflasha .*|echo "a6k-provision: OK (solo lectura)"|' \
        "$E/provision/init.sh" > "$E/provision/init-ro.sh"
    python3 -I "$E/provision/mkinitramfs.py" "$E/provision/prov-ro.cpio" init-ro.sh >/dev/null
fi

: > "$LOG"
"$E/qemu/build/qemu-system-arm" -M "sony-a6000,debug-console=on,nand=$NAND,audiodev=snd0" \
  -audiodev none,id=snd0 -m 1G -kernel "$F/vmlinux.bin" -initrd "$E/provision/prov-ro.cpio" \
  -display none -serial null -serial null -serial file:"$LOG" -monitor none &
QP=$!
for _ in $(seq 1 20); do
    sleep 2
    grep -q "partitions:" "$LOG" && break
done
sleep 4
kill "$QP" 2>/dev/null
wait "$QP" 2>/dev/null
grep -E "nflasha0p|unknown partition" "$LOG" | head -40
grep -q "nflasha0p" "$LOG"
