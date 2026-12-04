#!/usr/bin/env python3
"""G125 — comprobación de arranque: ¿esta NAND llega a live view? (una sesión, sin menús)."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "build/emu425"), str(ROOT / "scripts/emu")]
from harness import Camara, bloqueo

NAND = ROOT / "build/emu/OG125/firmware.nand"
SELLADA = ROOT / "build/emu425/escalera/escalera.nand"   # 4.25 sellada: arranca (SA-0)

if __name__ == "__main__":
    if len(sys.argv) > 2:
        globals()["NAND"] = Path(sys.argv[2])
    carpeta = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "build/emu/OG125/arranque"
    with bloqueo():
        with Camara(carpeta, nand=NAND, sd=True) as c:
            n = c.listo()
            c.captura("01-live-view.png")
            info = {"dialogos": n, "pantalla_ok": getattr(c, "pantalla_ok", None),
                    "pantalla": c.pantalla_final[:160], "resumen": c.resumen()}
            info["avcam"] = c.memoria(0x43541000 + 0x40000000, 8).hex()
            info["gancho_a1"] = c.memoria(0x4354AB06 + 0x40000000, 4).hex()
            info["gancho_c2"] = c.memoria(0x437937C2 + 0x40000000, 4).hex()
            info["backup_og"] = (c.backup(0x107021B) or b"").hex()
            info["backup_grano"] = (c.backup(0x107021A) or b"").hex()
            info["modo_ptr"] = c.memoria(0x43E99210 + 0x40000000, 4).hex()
            info["modo"] = c.memoria(0x43E9BB30 + 0x40000000, 4).hex()
        (carpeta / "arranque.json").write_text(json.dumps(info, indent=1, ensure_ascii=False))
        print(json.dumps(info, indent=1, ensure_ascii=False))
