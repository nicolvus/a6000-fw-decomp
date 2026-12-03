"""Focus bracketing por la API remota: una toma por punto de AF, a lo largo de una línea.

La cámara no expone en su API remota el «mueve el enfoque N pasos» (el comando de lente
``0x1D`` solo se alcanza desde el firmware: ver ``docs/gui/g57-focus-bracket.md``). Lo que sí
expone es el punto de AF por toque: al moverlo, la cámara enfoca a la distancia del objeto que
hay en ese punto y el plano de enfoque cambia. Recorriendo el punto por una línea del encuadre
y disparando en cada paso se obtiene la serie de fotos que necesita el apilado.

Módulo::

    from eyeaf import bracket
    fotos = bracket.run_bracket(api, bracket.sweep(7, 30, 70), out="fotos/")

Programa::

    python -m eyeaf.bracket --host 192.168.1.29 --shots 7 --out fotos/
"""
from __future__ import annotations

import time
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from .api import CameraRemoteAPI, parse_af_result


def sweep(n: int, start: float = 30.0, end: float = 70.0) -> list[float]:
    """``n`` posiciones del eje, de ``start`` a ``end`` (porcentaje del encuadre, 0..100)."""
    if n < 1:
        raise ValueError("hacen falta al menos 1 toma")
    if not 0.0 <= start <= 100.0 or not 0.0 <= end <= 100.0:
        raise ValueError("las posiciones van en porcentaje 0..100")
    if n == 1:
        return [(start + end) / 2.0]
    step = (end - start) / (n - 1)
    return [start + step * i for i in range(n)]


@dataclass
class Shot:
    """Resultado de una toma: punto de AF usado, URL que devolvió la cámara y fichero."""

    index: int
    point: tuple[float, float]
    af_ok: bool | None
    url: str | None = None
    path: Path | None = None


def download(url: str, dest: Path, timeout: float = 30.0) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    with urllib.request.urlopen(url, timeout=timeout) as r, open(dest, "wb") as f:
        f.write(r.read())
    return dest


def photo_url(result: list) -> str | None:
    """``actTakePicture`` contesta ``[["http://…jpg"], …]``; saca la primera imagen."""
    if result and isinstance(result[0], list) and result[0]:
        return str(result[0][0])
    return None


def run_bracket(
    api: CameraRemoteAPI,
    points: list[float],
    out: str | Path | None = None,
    axis: str = "y",
    settle: float = 0.5,
    download_photos: bool = True,
) -> list[Shot]:
    """Mueve el punto de AF a cada ``points`` y dispara; con ``out`` guarda las fotos.

    ``axis`` elige qué coordenada se recorre (``"y"`` vertical, ``"x"`` horizontal); la otra
    se queda en el centro del encuadre. ``settle`` es la espera tras mover el AF antes de
    disparar: el motor de enfoque tarda en llegar.
    """
    if axis not in ("x", "y"):
        raise ValueError("eje desconocido: usa 'x' o 'y'")
    axis = str(axis)
    dest_dir = Path(out) if out is not None else None
    shots: list[Shot] = []
    for i, value in enumerate(points, 1):
        point = (float(value), 50.0) if axis == "x" else (50.0, float(value))
        af_ok = parse_af_result(api.set_touch_af(*point))
        if settle > 0:
            time.sleep(settle)
        url = photo_url(api.act_take_picture())
        path = None
        if download_photos and dest_dir is not None and url is not None:
            suffix = Path(url.split("?")[0]).suffix or ".jpg"
            path = download(url, dest_dir / f"fb-{i:03d}{suffix}")
        shots.append(Shot(index=i, point=point, af_ok=af_ok, url=url, path=path))
    return shots


def main(argv: list[str] | None = None) -> int:
    import argparse
    import sys

    p = argparse.ArgumentParser(prog="eyeaf.bracket", description="Focus bracketing con la API remota")
    p.add_argument("--host", required=True, help="IP de la cámara (app Smart Remote Control)")
    p.add_argument("--port", type=int, default=None, help="puerto (por defecto: autodetecta 8080/10000)")
    p.add_argument("--shots", type=int, default=5, help="número de tomas (por defecto 5)")
    p.add_argument("--from", dest="start", type=float, default=30.0, help="primer punto, %% del encuadre")
    p.add_argument("--to", dest="end", type=float, default=70.0, help="último punto, %% del encuadre")
    p.add_argument("--axis", default="y", choices=["x", "y"], help="eje del recorrido (por defecto y)")
    p.add_argument("--settle", type=float, default=0.5, help="segundos de espera del AF antes de disparar")
    p.add_argument("--out", help="carpeta donde descargar las fotos (si se omite, no se descargan)")
    args = p.parse_args(argv)

    api = CameraRemoteAPI(args.host, args.port)
    try:
        points = sweep(args.shots, args.start, args.end)
    except ValueError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 2
    try:
        shots = run_bracket(api, points, out=args.out, axis=args.axis, settle=args.settle)
    except Exception as e:  # noqa: BLE001 - un fallo de la cámara se informa, no se disfraza
        print(f"ERROR: {e}", file=sys.stderr)
        return 1
    for s in shots:
        af = "—" if s.af_ok is None else ("ok" if s.af_ok else "sin AF")
        print(f"{s.index:3d}  {args.axis}={s.point[0] if args.axis == 'x' else s.point[1]:5.1f}  "
              f"AF:{af:6s}  {s.path or s.url or ''}")
    if args.out:
        print(f"\n{len(shots)} tomas en {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
