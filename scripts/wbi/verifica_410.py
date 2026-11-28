"""Verificación 100 % estática de un CFW con WBI final. Solo lee ficheros del PC.

Uso (raíz del repo): .venv/bin/python scripts/wbi/verifica_410.py PAQUETE.dat [--volcado VOLCADO]
                     [--referencia DIR_SONY] [--json SALIDA]
1. Con --volcado: audita_cfw (miembro nflasha5 = volcado, part_image.sum, Loader3, vector stat 4, estado de
   fábrica de la instantánea).
2. audita_wbi: la instantánea entera frente al propio paquete (kernel, 37 módulos, cada página de cada mapeo de
   fichero con sus reubicaciones, 400 hilos con su pila) y, si se da --referencia (por omisión el 3.21 de Sony
   extraído), lo que la distingue de la WBI de fábrica: momento de la foto, hilos, mapeos, LIRO.
Sale con 0 si no hay fallos de bytes y 1 si los hay. Que no haya fallos no acredita que la cámara muestre
imagen: las diferencias de estado con Sony se listan en "diferencias" y el informe las interpreta.
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
SONY = ROOT / "firmware/extracted/fw321/firmware.tar_unpacked"


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("paquete", type=Path)
    p.add_argument("--volcado", type=Path, help="volcado de nflasha5 con el que se construyó el paquete")
    p.add_argument("--referencia", type=Path, default=SONY, help="paquete de referencia (por omisión Sony 3.21)")
    p.add_argument("--json", type=Path, help="informe completo")
    args = p.parse_args()
    from audita_wbi import audita, comparar, fallos, resumen
    informe: dict = {}
    if args.volcado:
        from audita_cfw import audita as audita_volcado
        informe["contenedor"] = audita_volcado(args.paquete, args.volcado)
    a = audita(args.paquete)
    ref = audita(args.referencia) if args.referencia and args.referencia.exists() else None
    informe["fallos"] = fallos(a, ref)
    print(resumen(a))
    if ref:
        informe["diferencias"] = comparar(a, ref)
        print(resumen(ref))
    for x in (a, ref):
        if x:
            x.pop("rw_im_elf", None)
            for v in x["liro"].values():
                v.pop("_datos", None)
    informe["auditada"], informe["referencia"] = a, ref
    for f in informe["fallos"]:
        print("FALLO", f)
    if args.json:
        args.json.write_text(json.dumps(informe, indent=1, ensure_ascii=False,
                                        default=lambda o: sorted(o) if isinstance(o, set) else str(o)))
    return 1 if informe["fallos"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
