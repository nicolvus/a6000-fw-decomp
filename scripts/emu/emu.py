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
* **`emu snap guardar|restaurar`**: foto del **estado de almacenamiento** (NAND + SD) con `reflink`,
  que es lo que hace lento el ciclo (provisionar e instalar). Restaurar cuesta 0 B y menos de un
  segundo. Límite honesto: **no** guarda la RAM del invitado, así que después hay que arrancar
  (~30-90 s hasta la UI); un `savevm` de verdad exige un dispositivo de bloque con qcow2 y hoy la
  NAND es una propiedad de máquina, no un `-drive` (ver `docs/emu/DIVERGENCIAS.md`).

Por qué esto es equivalente al `.dat`: el actualizador escribe cada miembro en el principio de su
partición y no toca el resto (ver `scripts/emu/instala_paquete_nand.py`), y el miembro del paquete
oficial 3.21 es byte a byte el prefijo de la partición de la cámara
(`analysis/camera-dumps/nand-20261020/dev_nflasha3.bin`, `dev_nflasha15.bin`) — lo comprueba
`tests/emu/test_inject.py`.

Uso (raíz del repo):

```
.venv/bin/python scripts/emu/emu.py inject NAND PAQUETE [SALIDA] [--setting F ...] [--json]
.venv/bin/python scripts/emu/emu.py hashes NAND [--json]
.venv/bin/python scripts/emu/emu.py snap guardar NAND CARPETA [--sd SD]
.venv/bin/python scripts/emu/emu.py snap restaurar CARPETA DESTINO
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


def snap_guardar(nand: Path, carpeta: Path, sd: Path | None = None) -> dict:
    """Foto del estado de almacenamiento: copia reflink de la NAND (y de la SD) + hashes."""
    import json
    import subprocess

    carpeta.mkdir(parents=True, exist_ok=True)
    meta: dict = {"nand": str(nand), "hashes": hashes(nand)}
    for nombre, origen in (("nand", nand), ("sd", sd)):
        if origen is None:
            continue
        destino = carpeta / f"{nombre}.img"
        destino.unlink(missing_ok=True)
        r = subprocess.run(["cp", "--reflink=auto", str(origen), str(destino)], check=False,
                           capture_output=True, text=True)
        if r.returncode:
            raise OSError(f"no puedo copiar {origen}: {r.stderr.strip()}")
        meta[nombre] = str(destino)
    (carpeta / "snap.json").write_text(json.dumps(meta, indent=1, ensure_ascii=False))
    return meta


def snap_restaurar(carpeta: Path, destino: Path) -> dict:
    """Devuelve a `destino` la NAND de la foto (y la SD a `destino.sd` si la había)."""
    import json
    import subprocess

    meta = json.loads((carpeta / "snap.json").read_text())
    hecho = {}
    for nombre, salida in (("nand", destino), ("sd", destino.with_suffix(".sd.img"))):
        origen = meta.get(nombre)
        if not origen:
            continue
        salida.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["cp", "--reflink=auto", origen, str(salida)], check=True)
        hecho[nombre] = str(salida)
    hecho["hashes_iguales"] = hashes(destino) == meta["hashes"]
    return hecho


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="orden", required=True)
    a = sub.add_parser("inject", help="escribe un paquete sobre una NAND sin construir el .dat")
    a.add_argument("nand", type=Path)
    a.add_argument("paquete", type=Path)
    a.add_argument("salida", type=Path, nargs="?")
    a.add_argument("--setting", nargs="*", type=Path, default=[])
    a.add_argument("--json", action="store_true")
    c = sub.add_parser("snap", help="foto del almacenamiento (NAND+SD) con reflink")
    c.add_argument("accion", choices=("guardar", "restaurar"))
    c.add_argument("a", type=Path, help="guardar: la NAND; restaurar: la carpeta de la foto")
    c.add_argument("b", type=Path, help="guardar: la carpeta; restaurar: la NAND de destino")
    c.add_argument("--sd", type=Path)
    c.add_argument("--json", action="store_true")
    b = sub.add_parser("hashes", help="SHA-256 por partición de una NAND")
    b.add_argument("nand", type=Path)
    b.add_argument("--json", action="store_true")
    x = ap.parse_args()
    if x.orden == "hashes":
        h = hashes(x.nand)
        print(json.dumps(h, indent=1) if x.json else "\n".join(f"{k} {v}" for k, v in h.items()))
        return 0
    if x.orden == "snap":
        try:
            res = (snap_guardar(x.a, x.b, x.sd) if x.accion == "guardar"
                   else snap_restaurar(x.a, x.b))
        except (OSError, KeyError, FileNotFoundError) as e:
            print(f"emu snap: {e}", file=sys.stderr)
            return 2
        print(json.dumps(res, indent=1, ensure_ascii=False) if x.json else
              "\n".join(f"{k} {v}" for k, v in res.items()))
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
