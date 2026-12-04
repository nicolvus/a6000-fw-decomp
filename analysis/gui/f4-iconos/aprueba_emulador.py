"""F4/ICON-1 — escribir `emulador-aprobado.json` solo si la prueba del emulador pasó.

Uso: aprueba_emulador.py RESULTADO.json UXС_NUEVO [--salida analysis/gui/f4-iconos/emulador-aprobado.json]

Criterio (el del /goal de F4): arranque hasta la pantalla de disparo, menú, Fn abierto y cerrado varias veces y foto en la SD, **sin** `power-on` de
más (solo el del arranque), **sin** `assert`/`BUG`/`wdt` en el log del kernel y **sin** ningún `osd_pin send failed`.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[3]
SALIDA = RAIZ / "analysis/gui/f4-iconos/emulador-aprobado.json"
UXC = "share/app/image_cmn_169.uxc"


def main(resultado: Path, uxc: Path, salida: Path) -> dict:
    resultado, uxc, salida = resultado.resolve(), uxc.resolve(), salida.resolve()
    r = json.loads(resultado.read_text())
    problemas = []
    if not r.get("dialogos"):
        problemas.append("no llegó a la pantalla de disparo")
    if r.get("arranques", r.get("power_on", 9)) > 1:
        problemas.append(f"{r.get('arranques', r.get('power_on'))} arranques (se esperaba 1)")
    if r.get("osd_pin"):
        problemas.append(f"{r['osd_pin']} «osd_pin send failed»")
    if r.get("asserts"):
        problemas.append(f"{len(r['asserts'])} líneas de assert/BUG/wdt en el kernel")
    if not r.get("fotos"):
        problemas.append("no hay foto en la SD")
    if not r.get("film_hallado", True):
        problemas.append("no se abrió la lista de Film en el panel Fn")
    if problemas:
        raise SystemExit("la prueba del emulador NO aprueba: " + "; ".join(problemas))
    sello = json.loads(salida.read_text()) if salida.is_file() else {}
    sello[UXC] = {"sha256": hashlib.sha256(uxc.read_bytes()).hexdigest(), "emulador": str(resultado.relative_to(RAIZ)),
                  "fecha": r.get("fecha", ""), "arranques": r.get("arranques", r.get("power_on")),
                  "osd_pin": r.get("osd_pin"), "asserts": len(r.get("asserts", [])), "fotos": r.get("fotos"),
                  "capturas": [p["paso"] for p in r.get("pasos", [])][:99]}
    salida.write_text(json.dumps(sello, indent=1, ensure_ascii=False) + "\n")
    print(json.dumps(sello, indent=1, ensure_ascii=False))
    return sello


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("resultado", type=Path)
    ap.add_argument("uxc", type=Path)
    ap.add_argument("--salida", type=Path, default=SALIDA)
    a = ap.parse_args()
    main(a.resultado, a.uxc, a.salida)
