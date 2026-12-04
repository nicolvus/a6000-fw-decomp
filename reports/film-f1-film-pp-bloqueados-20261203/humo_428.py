"""¿Arranca la 4.28 corregida en el arnés? Espera larga (el primer arranque sella la WBI) y, si hay pantalla,
busca la entrada «Film» del menú por OCR. Uso: humo_428.py CARPETA --nand RUTA
"""
import json
import sys
import time
from pathlib import Path

sys.path[:0] = ["build/emu425", "scripts", "scripts/emu", "scripts/lut", "scripts/gui"]
from harness import Camara, bloqueo  # noqa: E402

DIALOGO = ("Ajustar area", "Configuraci", "Nueva York", "Bogot", "verano", "01-01-2014", "Seleccionar")


def snip(t, n=170):
    return " ".join(t.split())[:n]


def main(carpeta: Path, nand: Path) -> None:
    res = {"nand": str(nand), "pasos": []}
    with bloqueo():
        with Camara(carpeta, nand=nand, arranque=40) as c:
            def paso(nombre, *teclas, pausa=2.5):
                for t in teclas:
                    c.tecla(t)
                    time.sleep(pausa)
                txt = c.ocr(c.captura(nombre))
                print(f"{nombre:>22} [{' '.join(teclas) or '-':>10}] {snip(txt)}", flush=True)
                res["pasos"].append({"paso": nombre, "teclas": list(teclas), "texto": snip(txt, 500)})
                return txt

            # 1. primer arranque: sellado de la WBI; esperar hasta 20 min a que haya imagen
            t0 = time.monotonic()
            n0 = c.qemu_log().count("power-on")
            for k in range(60):
                txt = paso("00-espera.png")
                if txt.strip():
                    break
                print(f"   (sin imagen; {time.monotonic() - t0:.0f} s, power-on={c.qemu_log().count('power-on')})", flush=True)
                time.sleep(20)
            res["espera_imagen_s"] = round(time.monotonic() - t0, 1)
            res["power_on_arranque"] = c.qemu_log().count("power-on") - n0
            res["asserts_arranque"] = [ln for ln in c.dmesg() if "assert" in ln or "panic" in ln][:8]

            # 2. diálogos de primera vez
            for k in range(12):
                if txt.strip() and not any(s in txt for s in DIALOGO):
                    break
                txt = paso("01-dialogo.png", "down", "ret", pausa=1.5)
                time.sleep(5)
            res["dialogos"] = k
            paso("02-live.png")

            # 3. menú: pestañas y búsqueda de «Film»
            paso("10-menu.png", "m", pausa=8)
            paso("11-arriba.png", "up", pausa=2)
            for t in range(6):
                txt = paso(f"12-tab{t}.png", "right", pausa=3)
                if "Film" in txt or "cortin" in txt:
                    break
            paso("13-abajo.png", "down", pausa=2)
            for fila in range(8):
                txt = paso(f"20-fila{fila}.png", "down", pausa=2)
                if "Film" in txt:
                    break
            res["resumen"] = c.resumen()
    (carpeta / "humo.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))
    print(json.dumps({k: res.get(k) for k in ("espera_imagen_s", "power_on_arranque", "asserts_arranque",
                                              "dialogos", "resumen")}, indent=1, ensure_ascii=False)[:2500], flush=True)


if __name__ == "__main__":
    a = sys.argv[1:]
    main(Path(a[0]), Path(a[a.index("--nand") + 1]))
