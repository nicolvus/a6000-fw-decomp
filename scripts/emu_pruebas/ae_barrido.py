#!/usr/bin/env python3
"""ae_barrido.py — barrido de la ENTRADA de la decisión de la AE en una sola sesión.

Qué mide, y por qué así:

  * la decisión de la AE (`0x437B061C`) corre **una vez por foto** (medido el 09-12:
    0 visitas en 90 s de vista en vivo, 1 por disparo), y su entrada es el presupuesto
    de luz que la medida deja en `[AE+0x154]`.  Con la palanca 205
    (`qom-set /machine ae-fijo N`) ese presupuesto se sirve a mano **sin reiniciar**,
    así que la pregunta «¿la AE responde a la luz o está clavada?» se contesta con dos
    valores separados 1 EV en la misma corrida (`0x1400` y `0x1500`), que es lo que no
    se podía hacer con `-global` (un arranque por punto).
  * en cada punto se guardan dos cosas independientes: lo que decide la AE
    (breakpoints de gdb en `0x437B061C`, `0x437B06BE`, `0x437B07E2` → `OUT`) y lo que
    **enseña** la pantalla (OCR de la barra inferior), porque el par que se ve puede
    venir de otro campo que el de la decisión y esa diferencia hay que verla, no
    suponerla.

Uso:
    python3 scripts/emu_pruebas/ae_barrido.py ae6 \
        --valores 0x0A00,0x0E00,0x0F00,0x1015,0x1200,0x174E,0x1C00 --puerto 1235

Evidencia en `build/emu434/<sesión>/barrido/{plan.json,ocr/NNN.txt,sonda.log}`.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ae_api

RAIZ = Path(__file__).resolve().parents[2]
PUESTO = 0x43F79F94            # objeto de estado de la AE (getter 0x4383FBC4)

SONDA = """set pagination off
set confirm off
set architecture arm
target remote 127.0.0.1:{puerto}
set $ae = {ae:#x}
break *0x437b061c
commands
silent
printf "ENTRY r0=%x r1=%x r2=%x r3=%x out=%x a6=%x a7=%x\\n", $r0, $r1, $r2, $r3, *(unsigned int*)($sp), *(unsigned int*)($sp+4), *(unsigned int*)($sp+8)
printf "  p3 1a=%x 1c=%x  sb112=%x\\n", *(unsigned short*)($r2+0x1a), *(unsigned short*)($r2+0x1c), *(unsigned short*)($r3+0x112)
printf "  AE 38=%x 3a=%x 4c=%x 4e=%x 50=%x 58=%x 5a=%x 154=%x 15e=%x 164=%x 1c8=%x\\n", *(unsigned short*)($ae+0x38), *(unsigned short*)($ae+0x3a), *(unsigned short*)($ae+0x4c), *(unsigned short*)($ae+0x4e), *(unsigned short*)($ae+0x50), *(unsigned short*)($ae+0x58), *(unsigned short*)($ae+0x5a), *(unsigned short*)($ae+0x154), *(unsigned short*)($ae+0x15e), *(unsigned short*)($ae+0x164), *(unsigned char*)($ae+0x1c8)
continue
end
break *0x437b06be
commands
silent
printf "MID r5=%x r6=%x r7=%x r8=%x p10=%x\\n", $r5, $r6, $r7, $r8, *(unsigned int*)($sp+0x10)
continue
end
break *0x437b0792
commands
silent
printf "PRE r2=%x r6=%x r7=%x r8=%x\\n", $r2, $r6, $r7, $r8
continue
end
break *0x437b07e2
commands
silent
printf "OUT out=%x r7=%x r8=%x r3=%x pub=%x %x %x %x\\n", *(unsigned int*)($sp+0x40), $r7, $r8, $r3, *(unsigned short*)($sp+0x48), *(unsigned short*)($sp+0x4a), *(unsigned short*)($sp+0x4c), *(unsigned short*)($sp+0x4e)
continue
end
continue
"""


def ocr(png: Path) -> str:
    r = subprocess.run(["tesseract", str(png), "stdout", "--psm", "11"],
                       capture_output=True, text=True, check=False)
    return " ".join(r.stdout.split())


def dispara(nombre: str, medio: int = 400, disparo: int = 1500) -> None:
    ae_api.api(nombre, {"cmd": "tecla", "k": "s", "ms": medio})
    time.sleep(0.6)
    ae_api.api(nombre, {"cmd": "tecla", "k": "spc", "ms": disparo})


def espera_out(log: Path, desde: int, tope: float = 60) -> tuple[str, int]:
    """Espera líneas nuevas del log de gdb; devuelve (texto nuevo, nuevo tamaño)."""
    fin = time.time() + tope
    texto = ""
    while time.time() < fin:
        nuevo = log.read_text() if log.exists() else ""
        if len(nuevo) > desde:
            texto = nuevo[desde:]
            desde = len(nuevo)
            if "OUT" in texto:
                return texto, desde
        time.sleep(1.0)
    return texto, desde


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("sesion")
    ap.add_argument("--valores", required=True, help="lista hex separada por comas")
    ap.add_argument("--puerto", type=int, default=1235)
    ap.add_argument("--fotos", type=int, default=1, help="disparos por punto")
    ap.add_argument("--espera", type=float, default=60)
    ap.add_argument("--escena", default=None, help="si se pasa, qom-set /machine ae-escena")
    a = ap.parse_args()

    carpeta = RAIZ / "build" / "emu434" / a.sesion / "barrido"
    (carpeta / "ocr").mkdir(parents=True, exist_ok=True)
    valores = [int(x, 0) for x in a.valores.split(",") if x.strip()]

    if a.escena:
        ae_api.api(a.sesion, {"cmd": "hmp", "orden": f"qom-set /machine ae-escena {a.escena}"})

    gdb = carpeta / "sonda.gdb"
    gdb.write_text(SONDA.format(puerto=a.puerto, ae=PUESTO))
    log = carpeta / "sonda.log"
    ae_api.api(a.sesion, {"cmd": "hmp", "orden": f"gdbserver tcp::{a.puerto}"})
    with open(log, "w") as salida:
        proc = subprocess.Popen(["gdb", "-q", "-nx", "-batch", "-x", str(gdb)],
                                stdout=salida, stderr=subprocess.STDOUT)
    time.sleep(6)

    medidas = []
    pos = log.stat().st_size if log.exists() else 0
    for i, v in enumerate(valores):
        ae_api.api(a.sesion, {"cmd": "hmp", "orden": f"qom-set /machine ae-fijo {v:#x}"})
        time.sleep(1.5)
        r = ae_api.api(a.sesion, {"cmd": "captura", "nombre": f"barrido-{i:02d}-{v:06x}"})
        texto = ocr(Path(r["png"])) if r.get("ok") else ""
        (carpeta / f"ocr/{i:02d}-{v:06x}.txt").write_text(texto + "\n")
        gdb_txt = ""
        for _ in range(a.fotos):
            dispara(a.sesion)
            gdb_txt += espera_out(log, pos, a.espera)[0]
            pos = log.stat().st_size
            if gdb_txt:
                break
        medidas.append({"valor": f"{v:#06x}", "ocr": texto, "gdb": gdb_txt.strip()})
        ae_api.api(a.sesion, {"cmd": "tecla", "k": "s", "ms": 300})
        print(json.dumps(medidas[-1], ensure_ascii=False), flush=True)

    (carpeta / "plan.json").write_text(json.dumps({"valores": [f"{v:#06x}" for v in valores],
                                                   "medidas": medidas}, indent=1))
    # gdb se suelta antes de terminar: la sesión queda viva y sin CPU detenida
    proc.terminate()
    try:
        proc.wait(timeout=20)
    except subprocess.TimeoutExpired:
        proc.kill()
    print(json.dumps({"sesion": a.sesion, "puntos": len(medidas),
                      "plan": str(carpeta / "plan.json")}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
