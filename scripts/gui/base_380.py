#!/usr/bin/env python3
"""La referencia 3.80 (`analysis/gui/g22/base-380.tar`): dónde está, de dónde sale y cómo se rehace.

`build_cfw_completo`, `build_cfw_film`, `build_overlay_objetivos` y el paso `verifica` de `aceptar.py`
parten de este tar: el 3.38 con el BIONZ de tres estados (`g22.patch_tristate`), que es el **origen de
los parches de `av-cam`**. **No está versionado** (212 MB y deriva de firmware de Sony), así que en un
clon sin él todo eso sale BLOQUEADO. Este módulo dice si está, lo rehace cuando se puede y, si no, deja
la ruta exacta que falta.

De dónde sale, byte a byte (`scripts/g22/build_base_tar.py`, 9 s):

* `analysis/e25-27/artifacts-338/firmware.integrated.tar` — el 3.38 integrado
  (sha256 `fa56ecfb0095e7f7…`): aporta los 105 miembros y la `part_image.sum`;
* `analysis/e25-27/artifacts-338/av-cam.integrated.bin` — el `av-cam` del 3.38
  (sha256 `2e9a56a5cbcccbd2…`), al que `g22.patch_tristate` pone el copiador `cap+0x41c` =
  EFCS | silent (105 bytes);
* la partición de `nflasha3` del Sony 3.21 (`firmware/extracted/fw321/firmware.tar`), que
  `build.load_originals()` valida por sha256 y donde se sustituye el `av-cam`.

Sale un tar de 212 011 520 B, 105 miembros, `nflasha3` de 11 489 280 B y sha256 `ac842a74…`
(comprobado el 08-12-2026 con `av-cam == 3.38 + tres estados` y la `part_image.sum` verificada).

Los artefactos del 3.38 se buscan, por orden, en `$A6000_ARTEFECTOS`, en
`analysis/e25-27/artifacts-338` del repo, en `$A6000_ARCHIVO/analysis/e25-27/artifacts-338` y en
cualquier clon hermano (`<a6000>/sony-a6000-electronic-shutter/analysis/e25-27/artifacts-338` es donde
viven hoy). Solo se aceptan si sus dos sha256 son los del 3.38.

Uso (raíz del repo):
  python3 scripts/gui/base_380.py                 # estado: ruta, sha256 o lo que falta exactamente
  python3 scripts/gui/base_380.py --rehace        # la genera si falta (o si el sha256 no cuadra)
  python3 scripts/gui/base_380.py --rehace --forzar
"""
from __future__ import annotations

import hashlib
import os
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
RUTA = RAIZ / "analysis/gui/g22/base-380.tar"
GENERADOR = RAIZ / "scripts/g22/build_base_tar.py"

# La huella que tiene que salir (y la de sus dos entradas del 3.38): si no cuadra, es otro tar base.
SHA256_BASE = "ac842a74221984627da3834130b403b2269bb819d64e9741d4a56105e16c2ab6"
SHA256_338_TAR = "fa56ecfb0095e7f763fa070f19dc531e66b0fc3a2c8585b3d4a32f44e5b081b9"
SHA256_338_AVCAM = "2e9a56a5cbcccbd26a08a4c153b5c1378fd19d770b6d3c30b2dc03bbb70f782e"   # = patch_tristate.SHA256_3_38
NOMBRES = ("firmware.integrated.tar", "av-cam.integrated.bin")
BYTES = 212_011_520


def _sha256(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for trozo in iter(lambda: f.read(1 << 20), b""):
            h.update(trozo)
    return h.hexdigest()


def candidatos() -> list[Path]:
    """Directorios donde pueden estar los artefactos del 3.38, en orden de preferencia."""
    out = []
    for clave in ("A6000_ARTEFECTOS", "A6000_ARCHIVO"):
        v = os.environ.get(clave)
        if v:
            out.append(Path(v) / "analysis/e25-27/artifacts-338" if clave == "A6000_ARCHIVO" else Path(v))
    out.append(RAIZ / "analysis/e25-27/artifacts-338")
    out += sorted(RAIZ.parent.glob("*/analysis/e25-27/artifacts-338"))
    out += sorted(RAIZ.parent.parent.glob("*/analysis/e25-27/artifacts-338"))
    return out


def artefactos() -> Path | None:
    """El primer directorio cuyos dos artefactos del 3.38 tienen el sha256 esperado."""
    for d in candidatos():
        try:
            if all((d / n).is_file() for n in NOMBRES) \
                    and _sha256(d / "av-cam.integrated.bin") == SHA256_338_AVCAM \
                    and _sha256(d / "firmware.integrated.tar") == SHA256_338_TAR:
                return d
        except OSError:
            continue
    return None


def esta_bien(ruta: Path | None = None) -> bool:
    """¿Hay un tar base 3.80 con la huella buena? (`is_file` a secas no vale: el symlink roto engaña)."""
    ruta = Path(ruta) if ruta is not None else RUTA
    try:
        return ruta.is_file() and ruta.stat().st_size == BYTES and _sha256(ruta) == SHA256_BASE
    except OSError:
        return False


def rehace(ruta: Path | None = None, desde: Path | None = None, forzar: bool = False) -> Path:
    """Genera la base 3.80 con el generador documentado y comprueba su sha256.

    Escribe a un temporal y lo renombra, para que un corte no deje medio tar en la ruta buena.
    """
    ruta = Path(ruta) if ruta is not None else RUTA
    if esta_bien(ruta) and not forzar:
        return ruta
    desde = desde or artefactos()
    if desde is None:
        raise SystemExit(causa())
    ruta.parent.mkdir(parents=True, exist_ok=True)
    tmp = ruta.with_name(ruta.name + ".parcial")
    r = subprocess.run([sys.executable, str(GENERADOR), str(tmp), "--desde", str(desde)],
                       check=False, cwd=RAIZ, capture_output=True, text=True, timeout=1800)
    if r.returncode != 0 or not tmp.is_file():
        tmp.unlink(missing_ok=True)
        raise SystemExit(f"el generador de la base 3.80 falló: {(r.stdout + r.stderr).strip()[-400:]}")
    if not esta_bien(tmp):
        tmp.unlink(missing_ok=True)
        raise SystemExit(f"la base 3.80 rehecha no tiene el sha256 esperado {SHA256_BASE} "
                         f"(¿los artefactos del 3.38 son otros?)")
    tmp.replace(ruta)
    return ruta


def asegura(crea: bool = True) -> Path | None:
    """Ruta lista para usar, o `None` (con `causa()`) si no hay base ni con qué rehacerla."""
    if esta_bien():
        return RUTA
    if not crea or artefactos() is None:
        return None
    try:
        return rehace()
    except SystemExit:
        return None


def causa() -> str:
    """Lo que falta, con la ruta exacta y cómo se rehace."""
    if (RUTA.exists() or RUTA.is_symlink()) and not esta_bien():
        return (f"la referencia 3.80 de `verifica` tiene otra huella: {RUTA} no es el tar base del 3.80 "
                f"(sha256 esperado {SHA256_BASE}, {BYTES} B); rehazlo con "
                f"`python3 scripts/gui/base_380.py --rehace --forzar`")
    d = artefactos()
    if d is not None:
        return (f"falta la referencia 3.80 de `verifica`: {RUTA} (no está versionada); sus entradas del 3.38 "
                f"sí están en {d}, así que se rehace en 9 s con `python3 scripts/gui/base_380.py --rehace` "
                f"y tiene que salir sha256 {SHA256_BASE}")
    d = RAIZ / "analysis/e25-27/artifacts-338"
    return (f"falta la referencia 3.80 de `verifica`: {RUTA} (no está versionada) y tampoco sus entradas "
            f"del 3.38 para rehacerla: {d / NOMBRES[0]} (sha256 {SHA256_338_TAR}) y "
            f"{d / NOMBRES[1]} (sha256 {SHA256_338_AVCAM}). Se rehace en 9 s con "
            f"`python3 scripts/gui/base_380.py --rehace` (o `python3 scripts/g22/build_base_tar.py "
            f"{RUTA} --desde DIR`) y tiene que salir sha256 {SHA256_BASE}: pide el directorio "
            f"`analysis/e25-27/artifacts-338` al PC que tenga el clon con el 3.38 integrado")


def main(argv: list[str]) -> int:
    import argparse
    import json
    ap = argparse.ArgumentParser(description="Estado y rehacer de la base 3.80 del CFW.")
    ap.add_argument("--rehace", action="store_true", help="la genera si falta")
    ap.add_argument("--forzar", action="store_true", help="la vuelve a generar aunque esté")
    a = ap.parse_args(argv)
    ruta = rehace(forzar=a.forzar) if (a.rehace or a.forzar) else RUTA
    d = artefactos()
    estado = {"ruta": str(ruta), "sha256_esperado": SHA256_BASE, "bytes": BYTES,
              "existe": ruta.is_file(), "ok": esta_bien(ruta),
              "artefactos_338": str(d) if d else None, "causa": None if esta_bien(ruta) else causa()}
    print(json.dumps(estado, indent=1, ensure_ascii=False))
    return 0 if estado["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
