"""Exploración del menú del 4.25 en el arnés de SA-0: dónde están las filas «Film» y «Picture Profile».

Uso: explora_menu.py CARPETA_ABSOLUTA [--sd] [--arranque S]
Un solo QEMU, siempre dentro de `with bloqueo()`.
"""
import json
import os
import sys
import time
from pathlib import Path

sys.path[:0] = ["build/emu425", "scripts", "scripts/emu", "scripts/lut", "scripts/gui"]
from harness import Camara, bloqueo  # noqa: E402
import camara as C  # noqa: E402


def snip(t: str, n: int = 110) -> str:
    return " ".join(t.split())[:n]


def main(carpeta: Path, sd: bool, arranque: float) -> None:
    log, salida = [], {}
    with bloqueo():
        with Camara(carpeta, sd=sd, arranque=arranque) as c:
            t0 = time.monotonic()

            def paso(nombre, *teclas, pausa=2.0, espera_ocr=True):
                for t in teclas:
                    c.tecla(t)
                    time.sleep(pausa)
                png = c.captura(nombre)
                txt = c.ocr(png) if espera_ocr else ""
                log.append(f"{nombre:>22} [{' '.join(teclas) or '-':>14}] {snip(txt)}")
                print(log[-1], flush=True)
                return txt

            # 1. arranque: reloj/área de una NAND sin pila — «Cancelar» o «Intro» hasta que desaparezca
            espera = arranque - (time.monotonic() - t0)
            if espera > 0:
                time.sleep(espera)
            for k in range(24):
                png = c.captura("00-arranque.png")
                txt = c.ocr(png)
                if not any(s in txt for s in ("Configuraci", "Nueva York", "Bogot", "verano", "01-01-2014")):
                    log.append(f"{'00-arranque':>22} tras {k} ciclos: {snip(txt)}")
                    print(log[-1], flush=True)
                    break
                c.tecla("down")
                time.sleep(1.0)
                c.tecla("ret")
                time.sleep(6)
            salida["arranque_s"] = round(time.monotonic() - t0, 1)
            salida["dialogos_texto"] = snip(txt, 400)

            # 2. la cámara en pantalla de disparo
            paso("02-live.png")
            # 3. menú y barra de pestañas
            paso("03-menu.png", "m", pausa=6)
            paso("04-tabs.png", "up", pausa=2)
            for k in range(1, 7):
                paso(f"05-tab{k}.png", "right", pausa=2.5)
            # 4. filas de la pestaña actual
            paso("06-rows.png", "down", "down", pausa=1.5)
            paso("07-open.png", "ret", pausa=4)
            paso("08-open2.png", "ret", pausa=4)
            salida["log"] = log
            salida["resumen"] = c.resumen()
    (carpeta / "explora.json").write_text(json.dumps(salida, indent=1, ensure_ascii=False))
    (carpeta / "traza.txt").write_text("\n".join(log))
    print(json.dumps(salida["resumen"], indent=1, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main(Path(sys.argv[1]), "--sd" in sys.argv, float(os.environ.get("A6000_ARRANQUE", "240")))
