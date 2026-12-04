"""F4/ICON-1 — sesión de la máquina completa con iconos: foto, menú → «Film Simulation» → lista de looks (iconos) → Fn ×3 → foto.

Uso: prueba_iconos.py CARPETA [--nand RUTA] [--sin-sd] [--paginas N]

El menú de Sony abre en la última posición usada: el script avanza páginas con `right` hasta encontrar la carpeta del CFW, la abre, intenta poner
Picture Profile en Off (si está en Off el Filme no sale en gris) y abre la primera fila de Film para que se dibuje la lista de looks con sus iconos.
Después abre y cierra el panel Fn tres veces y dispara esperando el JPEG (el modelo tarda 20-150 s en dejarlo en la SD). Deja capturas `NN-*.png`,
`ocr.txt`, `dmesg.txt` y `resultado.json` (power-on, asserts, osd_pin, fotos).
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(RAIZ / "build/emu425"), str(RAIZ / "scripts/emu"), str(RAIZ / "scripts")]
import harness  # noqa: E402

NAND_ICONOS = RAIZ / "build/emu/SA3-iconos/escalera/escalera.nand"


def palabras(png: Path) -> list[dict]:
    """Palabras del OCR con su caja: [{'texto', 'x', 'y', 'w', 'h'}]."""
    out = subprocess.run(["tesseract", str(png), "stdout", "--psm", "11", "tsv"], capture_output=True, text=True).stdout
    res = []
    for linea in out.splitlines()[1:]:
        c = linea.split("\t")
        if len(c) >= 12 and c[11].strip() and float(c[10] or 0) > 40:
            res.append({"texto": c[11], "x": int(c[6]), "y": int(c[7]), "w": int(c[8]), "h": int(c[9])})
    return res


def main(carpeta: Path, nand: Path, sd: bool, paginas: int, filas_arriba: int | None) -> dict:
    carpeta.mkdir(parents=True, exist_ok=True)
    pasos: list[dict] = []
    n = 0

    with harness.bloqueo():
        with harness.Camara(carpeta, sd=sd, nand=nand) as c:
            dialogos = c.listo()

            def paso(nombre: str, teclas: tuple[str, ...] = (), espera: float = 2.5) -> tuple[Path, list[dict]]:
                nonlocal n
                if teclas:
                    c.teclas(*teclas)
                time.sleep(espera)
                png = c.captura(f"{n:02d}-{nombre}.png")
                n += 1
                ps = palabras(png)
                with (carpeta / "ocr.txt").open("a") as f:
                    f.write(f"== {png.name}\n" + " ".join(p["texto"] for p in ps) + "\n")
                pasos.append({"paso": png.name, "teclas": list(teclas), "ocr": " ".join(p["texto"] for p in ps)[:400],
                              "power_on": c.qemu_log().count("power-on")})
                print(f"paso {png.name}: {' '.join(p['texto'] for p in ps)[:140]!r}", flush=True)
                return png, ps

            paso("listo", espera=0.5)
            _, ps = paso("menu", ("m",), 4.0)
            pagina, filas = None, []
            for k in range(paginas):
                if "FILM" in " ".join(p["texto"] for p in ps).upper():
                    pagina, filas = k, ps
                    break
                _, ps = paso(f"menu-pag-{k + 1}", ("right",), 2.5)

            if pagina is not None:                          # Picture Profile en Off: si no, Film sale en gris y no abre la lista
                objetivo_pp = next((p for p in filas if "PROFILE" in p["texto"].upper()), None)
                objetivo_film = next((p for p in filas if "FILM" in p["texto"].upper()), None)
                ys = sorted({p["y"] for p in filas if len(p["texto"]) > 3})
                if objetivo_pp and objetivo_film:
                    atras = filas_arriba if filas_arriba is not None else sum(1 for y in ys if y < objetivo_pp["y"])
                    paso("menu-arriba", ("up",) * 20, 2.0)
                    if atras:
                        paso(f"menu-renglon-{atras}", ("down",) * atras, 1.5)
                    _, ps_pp = paso("pp-abre", ("ret",), 4.0)
                    if any("PROFILE" in p["texto"].upper() or "OFF" in p["texto"].upper() for p in ps_pp):
                        paso("pp-off", ("up",) * 15 + ("ret",), 3.0)
                        _, ps = paso("pp-fuera", ("m",), 3.0)
                        if "FILM" in " ".join(p["texto"] for p in ps).upper():
                            filas = ps
                if objetivo_film is None:
                    filas = ps
                ys = sorted({p["y"] for p in filas if len(p["texto"]) > 3})
                objetivo_film = next((p for p in filas if "FILM" in p["texto"].upper()), objetivo_film)
                renglon = sum(1 for y in ys if y < objetivo_film["y"]) if objetivo_film else 0
                paso("menu-arriba-film", ("up",) * 20, 2.0)
                if renglon:
                    paso(f"menu-renglon-film-{renglon}", ("down",) * renglon, 1.5)
                _, ps = paso("film-abre", ("ret",), 4.0)
                if "KODAK" in " ".join(p["texto"] for p in ps).upper():
                    _, ps = paso("film-fila", ("ret",), 4.5)     # lista de looks: aquí se dibujan los iconos
                    for j in range(8):
                        paso(f"film-opcion-{j + 1}", ("right",), 2.5)
                    paso("film-elige", ("ret",), 3.5)
                paso("menu-cierra", ("m",), 3.0)
            for k in range(3):                                # Fn abierto y cerrado, tres veces
                paso(f"fn-{k + 1}", ("f",), 4.0)
                paso(f"fn-{k + 1}-abajo", ("down",), 1.5)
                paso(f"fn-{k + 1}-cierra", ("f",), 2.5)
            paso("antes-foto", espera=0.5)
            nuevas = c.foto(espera=160, pausa=10)
            paso("tras-foto", espera=1.0)
            res = {"dialogos": dialogos, "pagina_film": pagina, "fotos": nuevas, "pasos": pasos}
            log = c.qemu_log()
            res["power_on"] = log.count("power-on")
            try:
                dm = c.dmesg()
            except Exception as e:                        # noqa: BLE001
                dm = [f"dmesg falló: {e}"]
            (carpeta / "dmesg.txt").write_text("\n".join(dm))
            res["asserts"] = [ln for ln in dm if re.search(r"assert|BUG|wdt|panic|Oops|Restarting|osd_pin|ResourceManager", ln)][:40]
            res["osd_pin"] = sum("osd_pin" in ln for ln in dm)
    (carpeta / "resultado.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))
    print(json.dumps({k: v for k, v in res.items() if k != "pasos"}, indent=1, ensure_ascii=False))
    return res


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("carpeta", type=Path)
    ap.add_argument("--nand", type=Path, default=NAND_ICONOS)
    ap.add_argument("--sin-sd", action="store_true")
    ap.add_argument("--paginas", type=int, default=30)
    ap.add_argument("--filas-arriba", type=int, help="renglones que bajar hasta «Picture Profile» (por defecto, los que diga el OCR)")
    a = ap.parse_args()
    main(a.carpeta.resolve(), a.nand.resolve(), not a.sin_sd, a.paginas, a.filas_arriba)
