"""F4/ICON-1 — sesión con la ruta ya descubierta: «Release w/o Lens» → Enable, carpeta «Film Simulation», Fn ×3 y foto.

Uso: prueba_foto.py CARPETA [--nand RUTA]

Ruta medida en el emulador (NAND sellada de la escalera 4.28 con iconos):
  * MENU abre en la **página 0 de la pestaña Shooting**; `right` avanza de página. La página **10** trae «Picture Profile», «Film Simulation» y «CFW».
  * En esa página la fila «Film Simulation» está 3 renglones por debajo de la primera: `up`×20 (tope) + `down`×3 + `ret` abre la carpeta
    («Kodak», «Fujifilm», «Fujifilm Sim», «B/N», «Grano»).
  * «Release w/o Lens» está en la página **9**, 4.ª fila (`up`×20 + `down`×3 + `ret`), y es lo que impide que el disparador deje foto sin objetivo.
Deja capturas `NN-*.png`, `ocr.txt`, `dmesg.txt` y `resultado.json` (arranques, asserts, osd_pin, fotos).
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
ARRANQUES = re.compile(r"power-on \((DDR and IRAM cleared)\)|power-on after OFF_BY_BIS")


def palabras(png: Path) -> str:
    out = subprocess.run(["tesseract", str(png), "stdout", "--psm", "11"], capture_output=True, text=True).stdout
    return " ".join(out.split())


def main(carpeta: Path, nand: Path) -> dict:
    carpeta.mkdir(parents=True, exist_ok=True)
    pasos: list[dict] = []
    n = 0

    with harness.bloqueo():
        with harness.Camara(carpeta, sd=True, nand=nand) as c:
            dialogos = c.listo()

            def paso(nombre: str, teclas: tuple[str, ...] = (), espera: float = 2.5) -> str:
                nonlocal n
                if teclas:
                    c.teclas(*teclas)
                time.sleep(espera)
                png = c.captura(f"{n:02d}-{nombre}.png")
                n += 1
                texto = palabras(png)
                with (carpeta / "ocr.txt").open("a") as f:
                    f.write(f"== {png.name}\n{texto}\n")
                pasos.append({"paso": png.name, "teclas": list(teclas), "ocr": texto[:400]})
                print(f"paso {png.name}: {texto[:140]!r}", flush=True)
                return texto

            paso("listo", espera=0.5)
            paso("menu", ("m",), 4.0)
            paso("menú-página-9", ("right",) * 9, 6.0)
            paso("release-w-o-lens", ("up",) * 20 + ("down",) * 3 + ("ret",), 4.0)
            paso("release-enable", ("down", "ret"), 4.0)
            paso("menú-fuera", ("m",), 3.0)
            paso("menu-otra-vez", ("m",), 4.0)
            paso("film-página", ("right",) * 10, 6.0)
            texto = paso("film-carpeta", ("up",) * 20 + ("down",) * 3 + ("ret",), 4.5)
            if "KODAK" in texto.upper():
                texto = paso("film-lista", ("ret",), 4.5)          # aquí se dibujan los iconos de los 42 looks
                for j in range(8):
                    paso(f"film-opcion-{j + 1}", ("right",), 2.5)
                paso("film-elige", ("ret",), 3.5)
            paso("menú-cierra", ("m",), 3.0)
            for k in range(3):
                paso(f"fn-{k + 1}", ("f",), 4.0)
                paso(f"fn-{k + 1}-abajo", ("down",), 1.5)
                paso(f"fn-{k + 1}-cierra", ("f",), 2.5)
            paso("antes-foto", espera=0.5)
            nuevas = c.foto(espera=170, pausa=10)
            paso("tras-foto", espera=1.0)
            log = c.qemu_log()
            res = {"dialogos": dialogos, "arranques": len(ARRANQUES.findall(log)), "fotos": nuevas,
                   "capturas": c.capturas(), "pasos": pasos}
            try:
                dm = c.dmesg()
            except Exception as e:                            # noqa: BLE001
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
    a = ap.parse_args()
    main(a.carpeta.resolve(), a.nand.resolve())
