#!/usr/bin/env python3
"""radar_libobj.py — dónde está mapeado `libObj.so` en el invitado y si el parche llega.

Barre la RAM física del invitado por trozos (volcado con `pmemsave`, que se borra al
terminar), busca **firmas largas** del fichero (32 B, no coincidencias de 4 B) y por
cada copia deduce la base (`dirección − offset`) y comprueba en la memoria viva:

* `+0x67DD50`/`+0x67DD58`: ¿el `bl` de fábrica (`fdf7aefb`/`fdf7aafb`) o el del parche?
* `+0x264ED8`/`+0x264F64`: ¿la cueva de la serie o los bytes de fábrica?
* destino real de la rama y bytes que hay allí.

Uso:
    radar_libobj.py SESION [--json FICHERO] [--desde 0x80000000] [--hasta 0x94000000]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
EMU = Path("/home/nicolas/Documents/a6000/work/auditoria-427-codex/scripts/emu")
sys.path[:0] = [str(EMU)]

ORIG = RAIZ / "firmware/extracted/fw321/firmware.tar_unpacked/0700_part_image/dev/nflasha15_unpacked_unpacked/lib/libObj.so"
PARCH = RAIZ / "build/cfw434/stage/files/lib/libObj.so"

# (nombre, offset en el fichero, fichero de referencia)
FIRMAS = (
    ("puerta", 0x67DC00),        # dentro de pvt_ActionExeCaptureStart, fuera de los dos `bl`
    ("zeta", 0x67E770),          # otra función del mismo módulo
    ("texto", 0x200000),
    ("cueva", 0x264ED8),         # prólogo de `fb_serie` en el fichero parcheado
    ("cueva_toma", 0x264F64),    # prólogo de la cueva de fin de toma
)
LARGO = 32
DELTA = 0x40000000   # el userland del invitado: VA = PA + 0x40000000 (medido, ver D-43f)


def firma(nombre: str, offset: int, largo: int = LARGO) -> tuple[bytes, int]:
    """Devuelve (patrón, offset) tomando el fichero que **contiene** ese sitio: la cueva solo
    existe en el parcheado; el resto es idéntico en los dos (mismo `/usr` de la 3.21)."""
    fuente = PARCH if nombre.startswith("cueva") else ORIG
    return fuente.read_bytes()[offset:offset + largo], offset


def barre(sesion: str, desde: int, hasta: int, trozo: int = 0x4000000) -> dict:
    """Devuelve {"copias": [base, …], "hallazgos": [...]}. Usa la API por nombre."""
    import api as A

    sock = RAIZ / "build" / "emu434" / sesion / "api.sock"

    def c(p):
        return A.cliente(sock, p, tope=600)

    patrones = {n: firma(n, o) for n, o in FIRMAS}
    copias: dict[int, dict] = {}
    for pa in range(desde, hasta, trozo):
        f = Path(f"/tmp/radar-{pa:x}.bin")
        c({"cmd": "hmp", "orden": f'pmemsave {pa:#x} {trozo:#x} "{f}"'})
        if not f.exists():
            continue
        d = f.read_bytes()
        for nombre, (pat, off) in patrones.items():
            i = d.find(pat)
            while i >= 0:
                va = pa + i + DELTA          # PA del volcado → VA del invitado
                base = va - off
                copias.setdefault(base, {"base": base, "firmas": {}})
                copias[base]["firmas"][nombre] = va
                i = d.find(pat, i + 1)
        f.unlink(missing_ok=True)
    # solo las bases confirmadas por dos firmas distintas (una coincidencia de 32 B ya es rara,
    # dos en la misma base no es casualidad)
    confirmadas = {b: v for b, v in copias.items() if len(v["firmas"]) >= 2}
    for b, v in sorted(confirmadas.items()):
        v["sitios"], v["cueva"], v["destino"] = detalle(c, b)
    return {"sesion": sesion, "copias": [confirmadas[b] for b in sorted(confirmadas)],
            "suelta": [{"base": b, "firmas": v["firmas"]} for b, v in sorted(copias.items())
                       if b not in confirmadas]}


def detalle(c, base: int) -> tuple[dict, dict, dict | None]:
    """Bytes vivos de los sitios del parche y de las cuevas, y destino real de la rama."""
    o = ORIG.read_bytes()
    p = PARCH.read_bytes()

    def lee(va: int, n: int) -> bytes:
        r = c({"cmd": "memoria", "pa": va - DELTA, "n": n})
        return bytes.fromhex(r["hex"]) if r.get("ok") else b""

    sitios = {}
    for off in (0x67DD50, 0x67DD58, 0x66DF4E):
        vivo = lee(base + off, 4)
        if vivo == o[off:off + 4]:
            estado = "fabrica"
        elif vivo == p[off:off + 4]:
            estado = "parche"
        else:
            estado = "otro:" + vivo.hex()
        sitios[f"{off:#x}"] = {"bytes": vivo.hex(), "estado": estado}
    cueva = {}
    for off in (0x264ED8, 0x264F64):
        vivo = lee(base + off, 16)
        cueva[f"{off:#x}"] = {"bytes": vivo.hex(),
                              "es_cueva": vivo == p[off:off + 16],
                              "es_fabrica": vivo == o[off:off + 16]}
    destino = None
    if sitios["0x67dd50"]["estado"] == "parche":
        import capstone

        md = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_THUMB)
        va = base + 0x67DD50
        (ins,) = list(md.disasm(lee(va, 4), va)) or [None]
        if ins is not None and ins.mnemonic == "bl":
            objetivo = int(ins.op_str.lstrip("#"), 16)
            destino = {"objetivo": objetivo, "bytes": lee(objetivo, 16).hex()}
    return sitios, cueva, destino


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("sesion")
    ap.add_argument("--desde", default="0x80000000")
    ap.add_argument("--hasta", default="0x94000000")
    ap.add_argument("--json", type=Path)
    a = ap.parse_args(argv)
    r = barre(a.sesion, int(a.desde, 0), int(a.hasta, 0))
    texto = json.dumps(r, indent=1)
    if a.json:
        a.json.write_text(texto)
    for copia in r["copias"]:
        base = copia["base"]
        print(f"copia en base {base:#x} (firmas {sorted(copia['firmas'])})")
        for k, v in copia["sitios"].items():
            print(f"  {k}: {v['bytes']}  {v['estado']}")
        for k, v in copia["cueva"].items():
            print(f"  cueva {k}: {v['bytes']}  cueva={v['es_cueva']} fabrica={v['es_fabrica']}")
        if copia["destino"]:
            print(f"  rama -> {copia['destino']['objetivo']:#x}  bytes {copia['destino']['bytes']}")
    if r["suelta"]:
        print("firmas sueltas (una sola):", [hex(x["base"]) for x in r["suelta"]])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
