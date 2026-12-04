"""F1 — escalera BIS del paquete del 4.28 de SA-1 (base `build/cfw425/firmware.tar` + el arreglo de
Film/PP), dentro del bloqueo del arnés, y volcado de `nflasha5`.

Por qué hace falta: la NAND sellada del 4.25 **no** acepta un `/usr` cambiado sin volver a sellar
(medido por el orquestador el 03-12-2026: `build/emu/ORQ/boot425/`, 2 power-on y pantalla negra, porque
se inyectaron `nflasha3`/`nflasha15` sobre la NAND ya sellada). La vía buena es la de SA-3
(`reports/iconos-f4-sustitucion-en-sitio-20261203.md` §5.1): instalar el paquete en una NAND nueva y
dejar correr la escalera hasta `SSBI Create Completed!`.

Ojo con el volcado: `completa.DUMP` apunta al worktree (`analysis/camera-dumps/nand-20261020/…`), donde
el `.bin` **no existe**; el bueno está en el repo principal. Se pasa explícito.

Uso: escalera_f1.py [PAQUETE.tar] [CARPETA] [--minutos N]
Deja `CARPETA/escalera/escalera.nand` (sellada), `escalera.json`, `escalera.log` y `nflasha5.bin`.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(RAIZ / "build/emu425"), str(RAIZ / "scripts/emu"), str(RAIZ / "scripts")]
import completa as K
import harness

PAQUETE = RAIZ / "build/cfw428-SA1b/firmware.tar/firmware.tar"
CARPETA = RAIZ / "build/emu/SA1-428"
#: Volcado de la cámara real (repo principal): el del worktree no existe.
DUMP = Path("/home/nicolas/Documents/a6000/sony-a6000-electronic-shutter/analysis/camera-dumps"
            "/nand-20261020/dev_nflasha.bin")


def main(paquete: Path, carpeta: Path, minutos: float, sintetica: bool = False) -> int:
    """`sintetica` (`dump=None` → `mknand_synth`) es la vía que **sella**: con el volcado de la cámara la
    WBI ya viene sellada, la escalera BIS no corre (`"pasos": []`, medido en `escalera.json` el
    04-12-2026, 1516 s) y el arranque con el `/usr` nuevo se queda en negro (lo mismo que le pasó al
    orquestador en `build/emu/ORQ/boot425/`). SA-3 selló así (`prueba_escalera.py --sintetica`)."""
    if not sintetica and not DUMP.is_file():
        raise SystemExit(f"falta el volcado {DUMP}")
    carpeta = carpeta.resolve()          # `Sesion` abre el monitor con ruta absoluta y QEMU corre en otro cwd
    carpeta.mkdir(parents=True, exist_ok=True)
    t = time.monotonic()
    with harness.bloqueo():
        res = K.escalera(paquete.resolve(), carpeta / "escalera", minutos=minutos,
                     dump=None if sintetica else DUMP,
                         setting=[K.Servicio.DMM] if K.Servicio.DMM.is_file() else [])
    res["paquete"] = str(paquete)
    res["sintetica"] = sintetica
    res["segundos"] = round(time.monotonic() - t, 1)
    (carpeta / "escalera.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))
    print(json.dumps(res, indent=1, ensure_ascii=False), flush=True)
    return 0


if __name__ == "__main__":
    a = [x for x in sys.argv[1:] if not x.startswith("--")]
    mins = float(sys.argv[sys.argv.index("--minutos") + 1]) if "--minutos" in sys.argv else 25.0
    raise SystemExit(main(Path(a[0]) if a else PAQUETE, Path(a[1]) if len(a) > 1 else CARPETA, mins,
                          "--sintetica" in sys.argv))
