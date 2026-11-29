# Escalera BIS en el emulador: sellar la WBI en el PC

Informe: [`reports/film-pb-1-wbi-escalera-emulada-20261129.md`](../../reports/film-pb-1-wbi-escalera-emulada-20261129.md).

## Qué hay aquí

- `a6k-emulator-escalera-wbi.patch`: cambios sobre `references/external/a6k-emulator/a6000-qemu` (commit `28455f9`).
  Está en formato `diff -ruN a b`; se aplica con `patch -p1` dentro de una copia de ese árbol.
  - `qemu/hw/arm/sony_a6000.c`: hace lo que Loader3 con la WBI.
    - Lee la imagen que deja el cargador de primera etapa en el descriptor `A6KW`, carga sus secciones LZPT y salta
      al vector de la cabecera.
    - Tras `OFF_BY_BIS` (0x27) arranca con la DDR retenida (`RMEM#27`), y lo mismo con el `em_reboot(1)` del
      peldaño 2.
    - Toma la línea de comandos de `/setting/kemco.txt`.
    - Opciones: `bis-retain=on|off` (`off` = pérdida de RAM, como un corte de batería) y `ddr-dump=PREFIJO`
      (diagnóstico).
  - `qemu/hw/misc/cxd90014_sa.c`: el compresor de `ssboot.bin` en los núcleos SA 0-2, como los usa
    `arch/arm/mach-cxd90014/cmpr.c`. Escribe un contenedor `TPZL` con registros LZPT `0xF0`/`0x0F` por página de
    4 KiB.
  - `provision/loader.sh`, `provision/a6kcopy.c` (`-bkget`): la decisión de modo de Loader3.
    - `invl` + Backup `0x510027` ≠ 0 → `MODE#12` en frío.
    - `prof` → `MODE#12` cargando la imagen.
    - `WBI0`/`WBI1` → `MODE#11`.
    - Escribe Backup `0x51000F` con el modo, y prepara la imagen junto con av-cam, idt_cam, Backup y MUMIN.
  - `provision/build-a6kcopy.sh`: `a6kcopy` con clang/lld, sin NEON.
  - `provision/vuelca.sh`, `vuelca_wbi.sh`: sacan `nflasha5` de una NAND emulada.
  - `escalera.sh`: lanza la escalera y la vigila por el monitor de QEMU, sin tocar al invitado.
- `scripts/emu/instala_paquete_nand.py` (en el repo): aplica un `firmware.tar` sobre el volcado NAND completo como el
  actualizador, usando `partinf.conf` del paquete y la FAT de `/setting`.

## Reproducir (fuera del repo: el emulador y la NAND llevan firmware y datos de la cámara)

```sh
E=~/Documents/a6000/emu-a6000; mkdir -p $E && cd $E
cp -a <repo>/references/external/a6k-emulator/a6000-qemu . && cd a6000-qemu
patch -p1 < <repo>/analysis/emu-escalera-20261129/a6k-emulator-escalera-wbi.patch
mkdir -p qemu/build && (cd qemu/build && ../configure --target-list=arm-softmmu --enable-slirp --disable-docs --disable-werror && ninja qemu-system-arm)
provision/build-a6kcopy.sh
mkdir -p firmware && ln -s <repo>/firmware/extracted/fw321 firmware/unpacked
git clone https://github.com/ma1co/fwtool.py ../fwtool.py   # + venv con pycryptodomex, pyyaml
../fwtool.py/.venv/bin/python tools/mkdata.py --fwtool ../fwtool.py
# NAND con el paquete instalado y programada como en fábrica
<repo>/.venv/bin/python <repo>/scripts/emu/instala_paquete_nand.py <repo>/analysis/camera-dumps/nand-20261020/dev_nflasha.bin \
    <repo>/build/wbi_propio/candidato-bis-415/firmware.tar dumps/nand-bis415.bin
./provision.sh dumps/nand-bis415.bin state/bis415.nand
./escalera.sh state/bis415.nand runs/esc415 15        # SSBI Create Completed! en ~4-6 min
./vuelca_wbi.sh state/bis415.nand runs/esc415/nflasha5.bin
```
