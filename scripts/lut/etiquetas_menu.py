#!/usr/bin/env python3
"""etiquetas_menu.py — ¿están en el `string_english.uxc` del paquete las filas del menú del CFW?

Es el cuarto punto del humo, por bytes y sin QEMU: la tabla de la receta de Film la lee
`receta_paquete.py`, y aquí se comprueba lo otro que tiene que llegar a la cámara — las **etiquetas**
de las filas.  Se cuentan los literales en el `.uxc` del paquete y en el de Sony 3.21 (contexto: las
filas nuevas del CFW no están en el de fábrica).

Las etiquetas no se escriben a mano: salen de los módulos que las generan (`film_userland.CARPETA`,
`cfw_ajustes.CARPETA`/`AJUSTES`, `min_ss_patch.ETIQUETA`), y «Picture Profile» es la carpeta de PP que
construye `scripts/gui/build_pp_menu.py` con ese literal.

Uso:

    python3 scripts/lut/etiquetas_menu.py --paquete build/cfw435/stage/files/share/app/string_english.uxc \\
        --sony firmware/extracted/fw321/firmware.tar_unpacked/0700_part_image/dev/nflasha15_unpacked_unpacked/share/app/string_english.uxc \\
        --salida reports/evidence/humo-436/filas-menu.json
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(RAIZ / "scripts"), str(RAIZ / "scripts/gui"), str(RAIZ / "scripts/lut")]
import cfw_ajustes as cfw
import film_userland as FU
import min_ss_patch
import uxc_strings

# «Picture Profile» no tiene constante: es el literal de la carpeta que crea `scripts/gui/build_pp_menu.py`
# (§5.1 del informe del 12-12) y ya existe en el `.uxc` de fábrica, así que su cuenta en Sony es 1.
PP = "Picture Profile"


def etiquetas() -> list[dict]:
    """Las filas del CFW que el humo exige, con la marca de si son nuevas respecto de Sony."""
    por_id = {a.id: a.label for a in cfw.AJUSTES}
    return [
        {"fila": "Film", "texto": FU.CARPETA, "nueva": True},
        {"fila": "Picture Profile", "texto": PP, "nueva": False},
        {"fila": "CFW", "texto": cfw.CARPETA, "nueva": True},
        {"fila": "Focus Bracket", "texto": por_id["fb_n"], "nueva": True},
        {"fila": "Focus Br. paso", "texto": por_id["fb_paso"], "nueva": True},
        {"fila": "Min.SS", "texto": min_ss_patch.ETIQUETA, "nueva": True},
    ]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--paquete", type=Path, required=True, help="string_english.uxc del paquete (stage)")
    ap.add_argument("--sony", type=Path, required=True, help="string_english.uxc de fábrica (3.21), para el contraste")
    ap.add_argument("--salida", type=Path, required=True)
    a = ap.parse_args()
    pkg = a.paquete.read_bytes()
    sony = a.sony.read_bytes()
    _, _, recs_pkg = uxc_strings.parse(pkg)
    _, _, recs_sony = uxc_strings.parse(sony)
    filas = []
    for e in etiquetas():
        en_pkg = sum(1 for t in recs_pkg.values() if t == e["texto"])
        en_sony = sum(1 for t in recs_sony.values() if t == e["texto"])
        ok = en_pkg >= 1 and (en_sony == 0 or not e["nueva"])
        filas.append({**e, "en_paquete": en_pkg, "en_sony": en_sony, "ok": ok})
    salida = {"que": "etiquetas de las filas del CFW en el string_english.uxc del paquete frente al de Sony 3.21",
              "uxc": {"paquete": str(a.paquete), "sony": str(a.sony),
                      "sha256_paquete": hashlib.sha256(pkg).hexdigest()[:16],
                      "sha256_sony": hashlib.sha256(sony).hexdigest()[:16],
                      "entradas_paquete": len(recs_pkg), "entradas_sony": len(recs_sony)},
              "filas": filas, "ok": all(f["ok"] for f in filas),
              "faltan": [f["fila"] for f in filas if not f["ok"]]}
    a.salida.parent.mkdir(parents=True, exist_ok=True)
    a.salida.write_text(json.dumps(salida, indent=1, ensure_ascii=False))
    print(json.dumps({"ok": salida["ok"], "faltan": salida["faltan"],
                      "filas": {f["fila"]: [f["en_paquete"], f["en_sony"]] for f in filas}},
                     ensure_ascii=False, indent=1))
    return 0 if salida["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
