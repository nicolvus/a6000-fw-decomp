#!/bin/bash
# Monta el motor «máquina completa» del arnés: la máquina QEMU `sony-a6000` de a6k-emulator (referencia fijada en
# references/external/a6k-emulator, commit 28455f9) + los parches de scripts/emu/maquina/*.patch, compilada.
# Idempotente: copia el árbol si falta, aplica los parches pendientes (patch -N), compila si hace falta, construye
# a6kcopy y data/ (WBI de fábrica del actualizador 3.21). Nada de esto va al repo: firmware y NAND son de Sony/cámara.
#   A6000_COMPLETO=<dir>  carpeta de trabajo (por defecto ~/.cache/a6000-emu/completo)
set -euo pipefail
REPO="$(cd "$(dirname "$0")/../.." && pwd)"
MAQ="${A6000_COMPLETO:-${XDG_CACHE_HOME:-$HOME/.cache}/a6000-emu/completo}"
REF="$REPO/references/external/a6k-emulator"
E="$MAQ/a6000-qemu"
FW="$REPO/firmware/extracted/fw321"
mkdir -p "$MAQ"
[ "$(git -C "$REF" rev-parse --short HEAD)" = 28455f9 ] || { echo "montar: $REF no está en 28455f9" >&2; exit 1; }
[ -f "$FW/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked_unpacked/vmlinux.bin" ] ||
  { echo "montar: falta el actualizador 3.21 descomprimido en $FW" >&2; exit 1; }
if [ ! -d "$E" ]; then
  echo "montar: copiando a6k-emulator → $E"
  cp -a "$REF/a6000-qemu" "$E"
fi
cambio=0
for p in "$REPO"/scripts/emu/maquina/*.patch; do
  marca="$E/.aplicado-$(basename "$p").$(sha256sum "$p" | cut -c1-12)"
  [ -f "$marca" ] && continue
  echo "montar: parche $(basename "$p")"
  (cd "$E" && patch -p1 -N -s < "$p") || (cd "$E" && patch -p1 -R --dry-run -s < "$p" >/dev/null) ||
    { echo "montar: $(basename "$p") no aplica" >&2; exit 1; }
  touch "$marca"; cambio=1
done
cp "$REPO/scripts/emu/maquina/mknand_synth.py" "$E/tools/mknand_synth.py"
chmod +x "$E/provision/build-a6kcopy.sh" "$E/escalera.sh" "$E/vuelca_wbi.sh"   # patch no conserva el modo
mkdir -p "$E/firmware" "$E/qemu/build" "$E/state"   # provision.sh escribe su log en state/
ln -sfn "$FW" "$E/firmware/unpacked"
if [ ! -x "$E/qemu/build/qemu-system-arm" ] || [ $cambio = 1 ]; then
  echo "montar: compilando QEMU (arm-softmmu)"
  (cd "$E/qemu/build" && { [ -f build.ninja ] || ../configure --target-list=arm-softmmu --enable-slirp \
     --disable-docs --disable-werror > "$MAQ/configure.log"; } && ninja qemu-system-arm > "$MAQ/build.log")
fi
"$E/provision/build-a6kcopy.sh"
rm -f "$E/provision/loader.cpio"
python3 -I "$E/provision/mkinitramfs.py" "$E/provision/vuelca.cpio" vuelca.sh > /dev/null
if [ ! -f "$E/data/handoff_80021000.bin" ]; then
  FT="$MAQ/fwtool.py"
  [ -d "$FT" ] || git clone -q --depth 1 https://github.com/ma1co/fwtool.py "$FT"
  [ -x "$FT/.venv/bin/python" ] || { python3 -m venv "$FT/.venv" && "$FT/.venv/bin/pip" install -q pycryptodomex pyyaml; }
  (cd "$E" && A6K_FW="$E/firmware" "$FT/.venv/bin/python" tools/mkdata.py --fwtool "$FT" > /dev/null)
fi
# Sony-PMCA-RE del proyecto con el backend `socket` (cable USB virtual, tools/pmca-socket de a6k-emulator)
if [ ! -f "$MAQ/pmca/pmca/usb/driver/generic/socket.py" ]; then
  rm -rf "$MAQ/pmca" && cp -a "$REPO/references/pmca" "$MAQ/pmca"
  cp "$E/tools/pmca-socket/socket.py" "$MAQ/pmca/pmca/usb/driver/generic/socket.py"
  (cd "$MAQ/pmca" && patch -p1 -s < "$E/tools/pmca-socket/sony-pmca-re-socket.patch")
fi
echo "montar: listo en $E ($("$E/qemu/build/qemu-system-arm" -M help | grep -c sony-a6000) máquina sony-a6000)"
