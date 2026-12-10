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
# El orden de la pila está en maquina/orden.txt (una línea por parche): no es alfabético porque varios
# parches insertan en los mismos dos puntos de sony_a6000.c (struct y cola de a6k_instance_init). El orden
# y los contextos se comprueban con tests/test_emu_wbi_25_integracion.py sobre 28455f9.
LISTA="$REPO/scripts/emu/maquina/orden.txt"
[ -f "$LISTA" ] || { echo "montar: falta $LISTA" >&2; exit 1; }
for p in "$REPO"/scripts/emu/maquina/*.patch; do
  grep -qxF "$(basename "$p")" "$LISTA" || { echo "montar: $(basename "$p") no está en orden.txt" >&2; exit 1; }
done
cambio=0
while IFS= read -r nombre; do
  case "$nombre" in ''|'#'*) continue ;; esac
  p="$REPO/scripts/emu/maquina/$nombre"
  [ -f "$p" ] || { echo "montar: orden.txt nombra $nombre y no existe" >&2; exit 1; }
  marca="$E/.aplicado-$nombre.$(sha256sum "$p" | cut -c1-12)"
  [ -f "$marca" ] && continue
  echo "montar: parche $nombre"
  (cd "$E" && patch -p1 -N -s --fuzz=0 < "$p") || (cd "$E" && patch -p1 -R --dry-run -s < "$p" >/dev/null) ||
    { echo "montar: $nombre no aplica (orden y contextos: scripts/emu/maquina/orden.txt)" >&2; exit 1; }
  touch "$marca"; cambio=1
done < "$LISTA"
cp "$REPO/scripts/emu/maquina/mknand_synth.py" "$E/tools/mknand_synth.py"
chmod +x "$E/provision/build-a6kcopy.sh" "$E/escalera.sh" "$E/vuelca_wbi.sh" \
         "$E/tools/traza.py"   # patch no conserva el modo (traza.py lo crea 119-estrictez)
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
# `references/pmca` viene sin `pmca/firmware/` (y sin su `spk`), y sin ese paquete
# `pmca-console.py firmware` no puede importar y la instalación por USB no arranca
# (medido el 06-12: `ImportError: cannot import name 'firmware' from 'pmca'`).
# Se admite el árbol completo por A6000_PMCA_SRC; si no está, se avisa y `--usb` queda fuera.
if [ ! -f "$MAQ/pmca/pmca/firmware/__init__.py" ]; then
  if [ -n "${A6000_PMCA_SRC:-}" ] && [ -d "$A6000_PMCA_SRC/pmca/firmware" ]; then
    cp -a "$A6000_PMCA_SRC/pmca/firmware" "$MAQ/pmca/pmca/" &&
    cp -a "$A6000_PMCA_SRC/pmca/spk" "$MAQ/pmca/pmca/" 2>/dev/null || true
    echo "montar: pmca/firmware copiado de $A6000_PMCA_SRC"
  else
    echo "montar: AVISO: $MAQ/pmca/pmca/firmware no existe; 'escalera --usb' fallará." >&2
    echo "montar:        exporta A6000_PMCA_SRC=<árbol completo de Sony-PMCA-RE> y vuelve a montar." >&2
  fi
fi
echo "montar: listo en $E ($("$E/qemu/build/qemu-system-arm" -M help | grep -c sony-a6000) máquina sony-a6000)"
