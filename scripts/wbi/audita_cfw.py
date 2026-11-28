"""Audita un DAT local frente al volcado final de nflasha5 usado al construirlo.

Uso desde la raíz: .venv/bin/python scripts/wbi/audita_cfw.py PAQUETE.dat VOLCADO
El volcado puede ser un binario o un directorio con part00.bin ... part07.bin.
"""
import argparse
import contextlib
import hashlib
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
from e25_27.sums import verify
from e25_27.tpzl import TpzlImage
from escalera import entradas, valida_loader3
from gui.build_package_wbi_propio import N, wbi_member
from gui.harness.audita_cfw import etapa_contenedor
from snapram import Ram
from verifica_captura import comprueba


def audita(dat: Path, volcado: Path) -> dict:
    if volcado.is_dir():
        trozos = sorted(volcado.glob("part*.bin"))
        if [p.name for p in trozos] != [f"part{i:02d}.bin" for i in range(8)] or [
            p.stat().st_size for p in trozos
        ] != [8388608] * 7 + [4194304]:
            raise ValueError("se esperan los ocho trozos del volcado completo de 60 MiB")
        original = b"".join(p.read_bytes() for p in trozos)
    else:
        original = volcado.read_bytes()
    esperado = wbi_member(original)
    info, errores = valida_loader3(esperado)
    if errores or not info["secciones"] or len(esperado) != 0x40000 + info["r_data"] + 32 * info["secciones"]:
        raise ValueError(f"estructura WBI inválida: {errores}")
    with tempfile.TemporaryDirectory() as tmp:
        checks: list[dict] = []
        cont = etapa_contenedor(dat.resolve(), checks, Path(tmp))
        fallos = [c["id"] for c in checks if c["ok"] is False]
        if fallos or "miembros" not in cont:
            raise ValueError(f"falló el arnés al verificar el contenedor: {fallos}")
        imagen = cont["miembros"][N[5]]
        suma = cont["miembros"]["0701_part_image_sum/part_image.sum"].decode("ascii")
        local = Path(tmp) / "instantanea"
        local.write_bytes(imagen)
        ram = Ram(local)
        if entradas(ram).get(info["vector"]) != 4:
            raise ValueError("las instrucciones del vector no seleccionan stat 4")
        with contextlib.redirect_stdout(sys.stderr):  # el JSON va solo por stdout
            if not comprueba(local):
                raise ValueError("la instantánea no se tomó como la de fábrica (upm, memclr o wbimem)")
        tpzl = TpzlImage.parse(cont["n15"])
        toc = tpzl.data[tpzl.toc_offset:tpzl.toc_offset + 8 * len(tpzl.entries)]
        copias = list(ram.finds(toc)) if toc else []
    if imagen != esperado or not verify(suma, "dev/nflasha5", imagen):
        raise ValueError("nflasha5 difiere del volcado o de part_image.sum")
    with dat.open("rb") as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()
    return {"sha256_dat": digest, "sha256_volcado": hashlib.sha256(original).hexdigest(),
            "sha256_wbi": hashlib.sha256(imagen).hexdigest(), "bytes_wbi": len(imagen),
            "version": cont["version"], "checks_arnes": checks,
            "entradas_toc_n15": len(tpzl.entries), "copias_toc_completo_en_ram_lineal": [hex(a) for a in copias],
            "instantanea_como_fabrica": True,
            "funcionamiento_fisico": "no evaluado", "secciones": info["secciones"], "vector": hex(info["vector"])}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("dat", type=Path)
    p.add_argument("volcado", type=Path)
    args = p.parse_args()
    print(json.dumps(audita(args.dat, args.volcado), indent=2))
