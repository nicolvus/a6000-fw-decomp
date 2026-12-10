"""recupera_escalera_emu.py NAND_QUE_BUCLEA PAQUETE.dat [--salida NAND] [--espera S]

La receta de `scripts/cam/reinicia_escalera.py` (la que se usa en la cámara desde la shell del
actualizador, sin reinstalar) **pasada por el emulador**: escribe el miembro `0700_part_image/dev/nflasha5`
del paquete —0x40000 B que empiezan por `invl`, lo mismo que escribe la instalación— en el **sector 0 de
`/dev/nflasha5`** de una NAND que está en bucle, y la enciende en frío.

El camino del invitado es el mismo que el de la cámara: `nand.ko` monta el chip y `a6kcopy` escribe los
0x40000 B en la partición; el anfitrión no toca bytes del chip a mano (el reparto lo conoce el invitado,
D-25).

Qué tiene que pasar (y es lo que se comprueba en el JSON): con `invl` y `Backup[0x510027] != 0`, Loader3
elige **modo 12 sin imagen** (`FUN_c01f09e4`, `invl` ⇒ no hay `Load Image`), arranca el kernel en frío
(`stage 2`) y la escalera se hace entera hasta `SSBI Create Completed!` — o sea, **sella**.

  recupera_escalera_emu.py build/emu434/corte45/camara.nand \\
      build/cfw434/final/package-4.34/firmware_packed.dat --salida build/emu434/corte45/recuperada.nand
"""
import hashlib
import json
import shutil
import sys
import tarfile
import tempfile
import time
from pathlib import Path

R = Path('/home/nicolas/Documents/a6000/work/auditoria-427-codex')
sys.path[:0] = [str(R / 'scripts'), str(R / 'scripts/emu')]
import completa as K
from e25_05 import build_packages as B

MIEMBRO = '0700_part_image/dev/nflasha5'


def invl_del_paquete(paquete: Path, tmp: Path) -> bytes:
    """Los 0x40000 B que el actualizador escribe en `nflasha5` (firma `invl`)."""
    B.unpack(paquete, tmp)
    with tarfile.open(tmp / 'firmware.tar') as tf:
        cab = tf.extractfile(MIEMBRO).read()
    assert len(cab) == 0x40000 and cab[:4] == b'invl', f'{MIEMBRO} no empieza por invl ({len(cab)} B)'
    return cab


def escribe_en_guest(nand: Path, cab: bytes) -> str:
    """Escribe `cab` al principio de `/dev/nflasha5` **desde el invitado** y devuelve su consola."""
    with tempfile.TemporaryDirectory(dir=K.MAQ) as t:
        tmp = Path(t)
        shutil.copyfile(nand, tmp / 'n.nand')
        carga = tmp / 'invl.bin'
        carga.write_bytes(cab)
        cpio = K._initramfs('pon-invl', """#!/bin/sh
export PATH=/bin
mount -t proc proc /proc
insmod /kmod/devno.ko
insmod /kmod/dmac.ko pri_mode_ch_0_3=1 pri_mode_ch_4_7=1
insmod /kmod/ldec.ko
insmod /kmod/lld.ko
insmod /kmod/nand.ko boot_mode=1
mknod /dev/nflasha5 b 252 5
a6kcopy 0x40000000 auto /dev/nflasha5
sync
echo "a6k-invl: escrito"
exec /bin/sh
""")
        consola = K._initramfs_corre(tmp, cpio, 'a6k-invl: escrito', provision=carga)
        shutil.copyfile(tmp / 'n.nand', nand)
    return consola


def main() -> int:
    args = sys.argv[1:]
    origen, paquete = Path(args[0]), Path(args[1])
    salida = Path(args[args.index('--salida') + 1]) if '--salida' in args else origen.with_name('recuperada.nand')
    espera = float(args[args.index('--espera') + 1]) if '--espera' in args else 480.0
    # El monitor de QEMU es un socket `AF_UNIX`: la ruta entera tiene que caber en 107 B o QEMU no
    # puede enlazarla y el guion muere con `OSError: AF_UNIX path too long` **después** de haber
    # escrito `invl` (medido el 12-12-2026 con `build/emu435/corte435d/recupera45`). Se mira antes.
    sock = salida.resolve().parent / 'recuperada-vm' / 'mon.sock'
    if len(str(sock)) > 100:
        raise SystemExit(f'la carpeta de --salida es demasiado larga para el socket del monitor '
                         f'({len(str(sock))} B > 100): {sock}\nusa una ruta más corta, p. ej. build/emu435/rec45')
    salida.parent.mkdir(parents=True, exist_ok=True)
    if salida.resolve() != origen.resolve():
        shutil.copyfile(origen, salida)
    res: dict = {'nand': str(salida), 'paquete': str(paquete)}
    with tempfile.TemporaryDirectory(dir=K.MAQ) as t:
        cab = invl_del_paquete(paquete, Path(t))
    res['invl'] = {'bytes': len(cab), 'md5': hashlib.md5(cab).hexdigest(),
                   'cabecera': cab[:44].hex(' ')}
    if '--llena-setting' in args:
        # el estado de la cámara: `/setting` sin un clúster libre. Se llena antes de escribir `invl`
        # para que el apagado tipo 8 (`make_init_bk.sh`) se encuentre la partición como en la cámara.
        relleno = int(args[args.index('--llena-setting') + 1])
        res['relleno'] = K.setting_escribe(salida, b'\0' * relleno, 'relleno.bin', salida=salida)
    res['escritura'] = escribe_en_guest(salida, cab)
    # ahora el encendido en frío: con `invl` no hay imagen que reanudar, así que Loader3 NO imprime
    # `LD3: Load Image` (imprime `stage 2 — kernel … from NAND`) y la escalera empieza en el paso 0
    s = K.Sesion(salida, salida.parent / 'recuperada-vm')
    t0 = time.time()
    sellada = False
    try:
        while time.time() - t0 < espera and s.vivo():
            if any(K.SELLADO.decode() in ln for ln in s.klog()):
                sellada = True
                time.sleep(20)
                break
            time.sleep(15)
        res['sellada'] = sellada
        res['segundos_hasta_sellar'] = round(time.time() - t0, 1)
        res['pantalla'] = str(s.captura(salida.parent / 'recuperada.png'))
    finally:
        log = s.qemu_log()
        res['eventos'] = [ln.split('info: ')[-1] for ln in log.splitlines()
                          if 'LD3' in ln or 'OFF_BY_BIS' in ln or 'stage' in ln or 'power-on' in ln]
        res['apaga'] = s.apaga(intentos=1)
        s.para()
    print(json.dumps(res, indent=1, ensure_ascii=False))
    (salida.parent / 'recuperacion.json').write_text(json.dumps(res, indent=1, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
