#!/usr/bin/env python3
"""`emu` — utilidades del emulador de máquina completa (fase 3: iterar sin construir un `.dat`).

Dos cosas, y solo dos, porque son las que hacen falta para probar un cambio en segundos:

* **`emu inject`**: escribe sobre una NAND (o sobre una copia) los miembros `0700_part_image/dev/nflashaN`
  de un paquete y los ficheros `0800_appli/setting/*` en la FAT de `nflasha2`, exactamente en las
  mismas ventanas que usa el actualizador de la cámara (`partinf.conf`). Es el mismo camino que
  `instala_paquete_nand.instala` (el que usa `completa.py nand`), expuesto con salida JSON y hashes
  por partición para poder comparar dos resultados. Acepta `firmware.tar` o `firmware_packed.dat`.
* **`emu hashes`**: SHA-256 de cada ventana `nflashaN` de una NAND, para comparar inyección y
  `.dat` instalado sin volcar 500 MiB.

Por qué esto es equivalente al `.dat`: el actualizador escribe cada miembro en el principio de su
partición y no toca el resto (ver `scripts/emu/instala_paquete_nand.py`), y el miembro del paquete
oficial 3.21 es byte a byte el prefijo de la partición de la cámara
(`analysis/camera-dumps/nand-20261020/dev_nflasha3.bin`, `dev_nflasha15.bin`) — lo comprueba
`tests/emu/test_inject.py`.

Uso (raíz del repo):

```
.venv/bin/python scripts/emu/emu.py inject NAND PAQUETE [SALIDA] [--setting F ...] [--json]
.venv/bin/python scripts/emu/emu.py hashes NAND [--json]
```
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(RAIZ / "scripts"), str(RAIZ / "scripts/emu")]

import instala_paquete_nand as I  # type: ignore[import-not-found]


def hashes(nand: Path, tabla: dict[str, tuple[int, int]] | None = None) -> dict[str, str]:
    """SHA-256 de la ventana de cada partición `nflashaN` (vacía = partición de tamaño 0)."""
    tabla = tabla or I.particiones(I.PARTINF_321.read_text(encoding="latin1"))
    out: dict[str, str] = {}
    with Path(nand).open("rb") as f:
        for nombre in sorted(tabla, key=lambda n: int(n[len("nflasha"):])):
            inicio, tam = tabla[nombre]
            if tam <= 0:
                out[nombre] = ""
                continue
            f.seek(inicio)
            h = hashlib.sha256()
            resto = tam
            while resto:
                trozo = f.read(min(resto, 1 << 22))
                if not trozo:
                    break
                h.update(trozo)
                resto -= len(trozo)
            out[nombre] = h.hexdigest()[:16]
    return out


def _tar(paquete: Path, tmp: Path) -> Path:
    """`firmware_packed.dat` → `firmware.tar`; un `.tar` se usa tal cual."""
    if paquete.suffix == ".dat":
        from e25_05 import build_packages as B  # type: ignore[import-not-found]

        B.unpack(paquete, tmp)
        return tmp / "firmware.tar"
    return paquete


def inject(nand: Path, paquete: Path, salida: Path | None = None, setting: list[Path] | None = None) -> dict:
    """Inyecta el paquete en `nand` (o en una copia en `salida`) y devuelve hashes antes/después."""
    import tempfile

    nand, salida = Path(nand), Path(salida or nand)
    antes = hashes(nand)
    with tempfile.TemporaryDirectory(dir=RAIZ) as t:
        hecho = I.instala(nand, _tar(Path(paquete), Path(t)), salida, list(setting or ()))
    despues = hashes(salida)
    return {
        "nand": str(salida),
        "paquete": str(paquete),
        "aplicado": hecho,
        "cambiadas": sorted(k for k in antes if antes[k] != despues[k]),
        "hashes": despues,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="orden", required=True)
    a = sub.add_parser("inject", help="escribe un paquete sobre una NAND sin construir el .dat")
    a.add_argument("nand", type=Path)
    a.add_argument("paquete", type=Path)
    a.add_argument("salida", type=Path, nargs="?")
    a.add_argument("--setting", nargs="*", type=Path, default=[])
    a.add_argument("--json", action="store_true")
    b = sub.add_parser("hashes", help="SHA-256 por partición de una NAND")
    b.add_argument("nand", type=Path)
    b.add_argument("--json", action="store_true")
    x = ap.parse_args()
    if x.orden == "hashes":
        h = hashes(x.nand)
        print(json.dumps(h, indent=1) if x.json else "\n".join(f"{k} {v}" for k, v in h.items()))
        return 0
    try:
        res = inject(x.nand, x.paquete, x.salida, x.setting)
    except (ValueError, FileNotFoundError) as e:
        print(f"emu inject: {e}", file=sys.stderr)
        return 2
    if x.json:
        print(json.dumps(res, indent=1, ensure_ascii=False))
    else:
        print(f"emu inject: {res['nand']} ({len(res['aplicado'])} escrituras)")
        for linea in res["aplicado"]:
            print("  ", linea)
        print("cambiadas:", ", ".join(res["cambiadas"]) or "(ninguna)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
