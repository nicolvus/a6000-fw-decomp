"""Reproduce `menu_film`/`pids_film` de la build 4.28 y muestra el rango PP que usa `films_gris` (isGrayedOut)."""
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
for d in ("scripts/gui", "scripts", "scripts/lut", "scripts/g57", "scripts/g22"):
    sys.path.insert(0, str(ROOT / d))
import build_cfw_film as F
import build_pp_menu as B
import film_userland as FU
import pp_menu_spec as M


def informe(pp: bool, film: bool, fb: bool) -> None:
    B.EXTRA_TREES.clear(), B.FN_TREES.clear(), B.RUEDA.clear(), B.FN_AYUDA.clear()
    F.menu_film(pp, 99, film, fb)
    p = dict(zip(M.SETTINGS, M.PIDS))
    filas, (sel, pr, ul) = F.pids_film(pp)
    film_ids = {a.id for a in (*FU.ajustes(), FU.ajuste_todas())}
    print(f"--- pp={pp} film={film} fb={fb}: {len(M.SETTINGS)} ajustes, pids {M.PIDS[0]:#x}..{M.PIDS[-1]:#x}")
    print(f"    rango PP usado por films_gris: {pr:#x}..{ul:#x}   (sel={sel:#x})")
    dentro = {k: v for k, v in p.items() if pr <= v <= ul}
    fuera = {k: v for k, v in p.items() if not (pr <= v <= ul)}
    print(f"    pids DENTRO del rango: {len(dentro)}  FUERA: {len(fuera)}: {[f'{k}:{v:#x}' for k, v in fuera.items()]}")
    mal = {k: v for k, v in dentro.items() if k in film_ids}
    print(f"    filas de Film DENTRO del rango PP (gris con un look activo): {mal}")
    print("    pids FB:", {k: hex(v) for k, v in p.items() if k.startswith('fb')})
    print("    pids Film:", {k: hex(v) for k, v in p.items() if k in film_ids})


if __name__ == "__main__":
    informe(True, True, True)      # 4.24/4.25/4.28 (con Focus Bracket)
    informe(True, True, False)     # 4.22 (sin Focus Bracket)
