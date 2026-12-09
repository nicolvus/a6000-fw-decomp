"""REA/bytes de la propiedad `0x109` (`PARAMID_STS_SPINAL`) del `ParameterStorage` de ScalarDaemon.

Pregunta que cierra: **¿quién pone `0x109` a 1 y quién a 0?** El portón `pvt_ActionExeCaptureStart`
(`libObj` `0x67DBF0`) rechaza la captura cuando vale 1 (`cmp v,#1` / `cbz` → literal «CapStart»,
línea `0x174`), así que el valor decide si un pulso llega o no a los sitios que engancha la serie.

Método (todo contra bytes del `/usr` de la 3.21, que es la base del 4.34/4.35):

* se buscan los `movw rX,#0x109` (codificación `40 f2 09 1R`) en **todas** las librerías;
* los sitios de `libScalarDaemon.so` se desensamblan y se clasifican por la llamada que los sigue:
  las cuatro funciones `SystemEventIssuerCamera::*` publican `{0x109: 0}` y emiten su evento,
  `0xF2348` añade el id con valor 0, `0xF37A4`/`0x11FCF2` leen y `0xFFFCE`/`0x102B86` despachan por id;
* lo que **no** puede descartarse por bytes: un escritor que mande `id = 0x109` por mensaje (el id
  viajaría en el mensaje, no como inmediato). Eso queda NO_VERIFICADO y está anotado en el informe.

Uso:
    python3 scripts/g57/propiedad_109.py [--usr RUTA]
    python3 scripts/g57/propiedad_109.py --todo        # todo el firmware extraído, no solo /usr

`--todo` barre `firmware/extracted/fw321/firmware.tar_unpacked` entero (incluye `av-cam.bin`, el
`nflasha15` sin desempacar y los `.so`): 981 coincidencias el 12-12-2026, y en `libScalarDaemon.so`
solo las nueve de la tabla. Sirve para decir «no hay productor de 1 en **ningún** binario», no solo
en `/usr`.
"""
from __future__ import annotations

import argparse
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
TODO = RAIZ / "firmware/extracted/fw321/firmware.tar_unpacked"
USR = TODO / "0700_part_image/dev/nflasha15_unpacked_unpacked"
VALOR = 0x109

# Los nueve `movw #0x109` de `libScalarDaemon.so` y qué hace cada uno (desensamblado; informe
# `reports/focus-bracket-puerta-0x109-20261209.md` §1, reverificado el 09-12-2026).
SITIOS_SCALARDAEMON = {
    0xE35F4: "publica 0 y emite (3,6)",          # `mov r2, r5` (búfer a cero) + blx 0xD1F68 + (3,6)
    0xE3636: "publica 0 y emite (3,5)",
    0xE3676: "publica 0 (captureStop)",
    0xE36FE: "publica 0 y emite (3,7) (captureStart)",
    0xF2348: "añade el id con valor 0 (`movs r2,#0`)",
    0xF37A4: "lee (blx 0xCBE38)",
    0xFFFCE: "despacho: `cmp` por id (no escribe)",
    0x102B86: "despacho: `cmp` por id (no escribe)",
    0x11FCF2: "lee 6 B (blx 0xD1590)",
}
PUBLICADORES = (0xE35F4, 0xE3636, 0xE3676, 0xE36FE, 0xF2348)


PATRON = bytes((0x40, 0xF2, 0x09, 0x10))     # `movw rX,#0x109`: 40 f2 09 1R (R = registro)


def sitios(data: bytes) -> list[int]:
    """Offsets de `movw rX,#0x109` (`40 f2 09 1R`) en un binario."""
    fuera, i = [], data.find(PATRON[:3])
    while i >= 0:
        if i + 3 < len(data) and (data[i + 3] & 0xF0) == 0x10:
            fuera.append(i)
        i = data.find(PATRON[:3], i + 1)
    return fuera


def cuenta(usr: Path = USR) -> dict[str, int]:
    """{ruta relativa: nº de `movw #0x109`} de todo el `/usr`, sin ceros."""
    fuera = {}
    for p in sorted(usr.rglob("*")):
        if not p.is_file():
            continue
        try:
            n = len(sitios(p.read_bytes()))
        except OSError:
            continue
        if n:
            fuera[str(p.relative_to(usr))] = n
    return fuera


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--usr", type=Path, default=USR)
    ap.add_argument("--todo", action="store_true", help=f"barre todo {TODO.name} (incluye av-cam y el nflasha15 sin desempacar)")
    a = ap.parse_args(argv)
    if a.todo:
        a.usr = TODO
    total = 0
    for ruta, n in cuenta(a.usr).items():
        print(f"{n:4d}  {ruta}")
        total += n
    print("total", total)
    lib = a.usr / "lib/libScalarDaemon.so"
    if lib.exists():
        print("libScalarDaemon:", [hex(s) for s in sitios(lib.read_bytes())])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
