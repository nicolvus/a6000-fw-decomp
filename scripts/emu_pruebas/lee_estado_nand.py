"""lee_estado_nand.py NAND [--nflasha5 SALIDA.bin] [--setting-carpeta DIR] — el estado que decide E1.

Saca de una NAND del modelo, **por el invitado** (el chip tiene su reparto: ver D-25), las dos cosas que
mira Loader3 y las que se ven en `/setting`:

* `nflasha5` completa (`vuelca_wbi.sh`) y su **sector 0**: firma (`invl`/`prof`/`WBI0`/`WBI1`) + vector
  `+0x0C`, traducidos con la tabla de `scripts/cam/reinicia_escalera.py`.
* `nflasha2` (`/setting`) como volumen FAT12: listado y tamaño de `first_ssboot`, `iniok`,
  `init_bk.bak` — el estado que dejó la escalera en la cámara (`setting.log` de la 4.34).

Cada cosa es un arranque del invitado (unos 2 min), así que se piden solo las que se necesiten:

  lee_estado_nand.py build/emu434/corte45/camara.nand --nflasha5 build/emu434/corte45/nflasha5.bin
  lee_estado_nand.py build/emu434/corte45/camara.nand --setting-carpeta build/emu434/corte45/setting
"""
import json
import sys
from pathlib import Path

R = Path('/home/nicolas/Documents/a6000/work/auditoria-427-codex')
sys.path[:0] = [str(R / 'scripts'), str(R / 'scripts/emu')]
import completa as K

PELDANOS = {
    (b'invl', 0x800523A4): 'invl (escalera sin empezar)',
    (b'prof', 0x800523A4): 'prof (paso 0)',
    (b'prof', 0x800523AC): 'prof (paso 1, perfil hecho)',
    (b'WBI0', 0x800523B4): 'WBI0 (imagen sin sellar)',
    (b'WBI1', 0x800523BC): 'WBI1 (sellada)',
}
INTERESA = ('first_ssboot', 'iniok', 'init_bk.bak')


def main() -> int:
    args = sys.argv[1:]
    nand = Path(args[0])
    salida5 = Path(args[args.index('--nflasha5') + 1]) if '--nflasha5' in args else None
    carpeta = Path(args[args.index('--setting-carpeta') + 1]) if '--setting-carpeta' in args else None
    res: dict = {'nand': str(nand)}
    if salida5:
        K.vuelca(nand, salida5)
        cab = salida5.read_bytes()[:44]
        firma = cab[:4]
        vector = int.from_bytes(cab[12:16], 'little')
        res['nflasha5'] = {'ruta': str(salida5), 'sector0': cab[:32].hex(' '),
                           'firma': firma.decode('latin1'),
                           'vector': hex(vector),
                           'peldano': PELDANOS.get((firma, vector), f'desconocido {firma!r} {vector:#x}'),
                           'secciones': int.from_bytes(cab[4:8], 'little'),
                           'r_data': hex(int.from_bytes(cab[0x18:0x1c], 'little')),
                           'o_data': hex(int.from_bytes(cab[0x28:0x2c], 'little'))}
    if carpeta:
        img = K.setting_volumen(nand, carpeta)
        listado = K._mtools(img, 'mdir', '::/')
        res['setting'] = {'volumen': str(img), 'listado': listado.strip().splitlines()[-12:],
                          'ficheros': {}}
        for nombre in INTERESA:
            try:
                K._mtools(img, 'mcopy', f'::{nombre}', str(carpeta / nombre))
                res['setting']['ficheros'][nombre] = (carpeta / nombre).stat().st_size
            except RuntimeError:
                res['setting']['ficheros'][nombre] = None      # no está
    print(json.dumps(res, indent=1, ensure_ascii=False))
    (Path('build/emu434/estado-nand.json')).parent.mkdir(parents=True, exist_ok=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
