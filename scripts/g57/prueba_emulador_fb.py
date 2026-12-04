#!/usr/bin/env python3
"""G57 / F2 — prueba de emulador de Focus Bracket: un pulso del disparador debe dar N tomas y N−1 órdenes de paso de enfoque `0x1D`.

Contrato del arnés de SA-0 (`build/emu425/harness.py`): `bloqueo()` + `Camara(nand=…)` sobre la NAND 4.28 sellada por `prepara_nand_fb.py`.
Se pone «Focus Bracket = 3» y «Focus Br. paso = Grueso» con el menú de la propia cámara (teclas + OCR, sin tocar RAM), se dispara una vez y se
cuentan las capturas de la SD emulada y las tramas `0x1D` del bus de la montura.

Uso: $P scripts/g57/prueba_emulador_fb.py build/g57-f2 [--nand build/g57-f2/escalera428/escalera.nand] [--n 3]
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "scripts/emu"), str(ROOT / "build/emu425")]
from harness import Camara, bloqueo

FB_N, FB_PASO = 0x107020E, 0x107020F           # ids de esta build (build_cfw_film.FB_IDS)
IDX_N = {3: 1, 5: 2, 10: 3, 15: 4, 20: 5, 30: 6}
IDX_PASO = {"Fino": 0, "Medio": 1, "Grueso": 2}


def _pantalla(c: Camara, nombre: str) -> str:
    """Captura + OCR: el agente no abre imágenes, comprueba rótulos como texto."""
    png = c.captura(nombre)
    return c.ocr(png)


def abre_carpeta_cfw(c: Camara, out: list[str]) -> str:
    """Abre el menú y navega hasta la carpeta «CFW» (Ajustes personalizados): devuelve el OCR de la página donde está.

    Sin realimentación fiable de la posición del cursor, se busca por OCR: se prueban las pestañas (`right`) y, en cada una, se baja hasta
    encontrar la fila «CFW»/«Focus Bracket». Todo lo que se ve queda en `out` (una traza por tecla).
    """
    c.tecla("m")
    time.sleep(12)
    txt = _pantalla(c, "10-menu.png")
    out.append(f"menu: {txt[:160]}")
    for pestaña in range(7):
        if "CFW" in txt or "Focus" in txt:
            break
        c.tecla("right")
        time.sleep(6)
        txt = _pantalla(c, f"11-pestana-{pestaña}.png")
        out.append(f"pestaña {pestaña}: {txt[:160]}")
    c.tecla("down")                               # del encabezado a la primera fila
    time.sleep(2)
    for fila in range(30):
        txt = _pantalla(c, f"12-fila-{fila:02d}.png")
        out.append(f"fila {fila}: {txt[:160]}")
        if "Focus Bracket" in txt:
            return txt
        if "CFW" in txt and fila < 27:            # la carpeta «CFW» está en la lista: se abre
            c.tecla("ret")
            time.sleep(6)
            txt = _pantalla(c, f"13-cfw-{fila}.png")
            out.append(f"cfw abierta: {txt[:200]}")
            if "Focus Bracket" in txt:
                return txt
        c.tecla("down")
        time.sleep(2)
    return txt


def elige(c: Camara, etiqueta: str, indice: int, out: list[str]) -> None:
    """Con el cursor en la fila del ajuste: abre la lista, baja `indice` veces y confirma."""
    c.tecla("ret")
    time.sleep(6)
    out.append(f"{etiqueta} lista: {_pantalla(c, f'14-{etiqueta}-lista.png')[:200]}")
    for _ in range(indice):
        c.tecla("down")
        time.sleep(2)
    c.tecla("ret")
    time.sleep(4)
    out.append(f"{etiqueta} elegido {indice}: {_pantalla(c, f'15-{etiqueta}-{indice}.png')[:200]}")


def main(carpeta: Path, nand: Path, n: int) -> dict:
    carpeta.mkdir(parents=True, exist_ok=True)
    traza: list[str] = []
    res: dict = {"nand": str(nand), "n": n}
    with bloqueo(), Camara(carpeta, sd=True, nand=nand, arranque=170) as c:
        res["listo"] = c.listo()
        res["backup_inicial"] = {"fb_n": (c.backup(FB_N) or b"").hex(), "fb_paso": (c.backup(FB_PASO) or b"").hex()}
        txt = abre_carpeta_cfw(c, traza)
        if "Focus Bracket" not in txt:
            res["error"] = "no se llegó a «Focus Bracket» por el menú"
            res["traza"] = traza
            c.captura("99-final.png")
            (carpeta / "prueba.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))
            return res
        elige(c, "fb_n", IDX_N[n], traza)
        # volver a la lista y elegir el paso
        c.tecla("down")
        time.sleep(2)
        elige(c, "fb_paso", IDX_PASO["Grueso"], traza)
        c.tecla("m")                                  # cerrar el menú
        time.sleep(8)
        res["backup_configurado"] = {"fb_n": (c.backup(FB_N) or b"").hex(), "fb_paso": (c.backup(FB_PASO) or b"").hex()}
        antes, t_antes = c.capturas(), len(c.tramas_lente(0x1D))
        c.dispara(ms=1200)
        fin = time.monotonic() + 150
        while time.monotonic() < fin:
            time.sleep(10)
            if c.capturas() > antes:
                time.sleep(20)                        # que termine la serie
                break
        res["capturas"] = c.capturas()
        res["capturas_nuevas"] = res["capturas"] - antes
        tramas = c.tramas_lente(0x1D)
        res["tramas_1d"] = len(tramas) - t_antes
        res["tramas_1d_datos"] = [t.get("datos") or t for t in tramas[-8:]]
        res["pasos"] = [t.get("paso") for t in tramas]
        res["fotos"] = c.fotos()
        res["asserts"] = [ln for ln in c.dmesg() if re.search(r"assert|panic|Oops|BUG", ln)][:10]
        c.captura("99-final.png")
        res["resumen"] = c.resumen()
    res["traza"] = traza
    res["PASS"] = (res.get("capturas_nuevas") == n and res.get("tramas_1d") == n - 1 and not res["asserts"])
    (carpeta / "prueba.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))
    return res


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("carpeta", type=Path)
    ap.add_argument("--nand", type=Path, default=ROOT / "build/g57-f2/escalera428/escalera.nand")
    ap.add_argument("--n", type=int, default=3)
    a = ap.parse_args()
    print(json.dumps(main(a.carpeta, a.nand, a.n), indent=1, ensure_ascii=False))
    raise SystemExit(0 if json.loads((a.carpeta / "prueba.json").read_text()).get("PASS") else 1)
