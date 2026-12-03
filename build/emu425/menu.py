#!/usr/bin/env python3
"""SA-0 — cámara emulada por línea de órdenes (y como librería) para explorar y depurar la UI.

Arranca la máquina completa con el arnés (`harness.bloqueo` + `harness.Camara`), espera la pantalla
de disparo y ejecuta las líneas que van apareciendo en `CARPETA/cmd.txt` (append). Cada orden deja su
resultado en `CARPETA/salida.txt` y el estado en `CARPETA/estado.json`; cuando está listo escribe
`CARPETA/LISTO`. Sirve para mirar la pantalla paso a paso sin reiniciar los ~150 s de arranque.

Órdenes (una por línea):

| orden | qué hace |
|---|---|
| `k TECLA[,TECLA…]` | teclas: `m` menú, `f` Fn, `spc` disparador, `up/down/left/right`, `ret`, `o` palanca |
| `kk TECLA N` | la misma tecla N veces |
| `w SEGUNDOS` | espera |
| `s NOMBRE` | captura `NOMBRE.png` |
| `o NOMBRE` | captura `NOMBRE.png` y su OCR en `ocr.txt` |
| `b ID` | valor de la propiedad `ID` del Backup (hexa) |
| `n` | nº de capturas y lista de la SD |
| `t [CMD]` | tramas de lente (`t 0x1D` filtra el paso de enfoque) |
| `p` | apaga con la palanca |
| `e` | enciende otra vez y espera live view |
| `q` | sale (cierra QEMU) |

```bash
P=/home/nicolas/Documents/a6000/sony-a6000-electronic-shutter/.venv/bin/python
$P build/emu425/menu.py build/emu/explora --sd      # deja LISTO cuando hay live view
echo "s live" >> build/emu/explora/cmd.txt          # y desde otra terminal…
```

Como librería, `ejecuta(camara, linea)` devuelve `(sigue, texto)` y no imprime nada.
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(RAIZ / "build/emu425"), str(RAIZ / "scripts"), str(RAIZ / "scripts/emu")]

import harness

TECLAS = ("m", "f", "spc", "up", "down", "left", "right", "ret", "o")


def ejecuta(c: harness.Camara, linea: str) -> tuple[bool, str]:
    """Ejecuta una orden del fichero. Devuelve `(sigue, texto)`; `sigue=False` solo con `q`."""
    p = linea.split()
    if not p or p[0].startswith("#"):
        return True, ""
    o, args = p[0], p[1:]
    if o == "k":
        teclas = [t for a in args for t in a.split(",") if t]
        desconocidas = [t for t in teclas if t not in TECLAS]
        if desconocidas:
            return True, f"k: teclas desconocidas {desconocidas}"
        c.teclas(*teclas, pausa=0.5)
        return True, f"k {' '.join(teclas)}"
    if o == "kk":
        tecla, n = args[0], int(args[1] if len(args) > 1 else 1)
        c.teclas(*[tecla] * n, pausa=0.5)
        return True, f"kk {tecla} {n}"
    if o == "w":
        time.sleep(float(args[0]))
        return True, f"w {args[0]}"
    if o in {"s", "o"}:
        nombre = args[0] if args else f"cap-{time.strftime('%H%M%S')}"
        png = c.captura(nombre)
        if o == "s":
            return True, f"s {png.name}"
        texto = c.ocr(png)
        with (c.carpeta / "ocr.txt").open("a") as f:
            f.write(f"== {png.name}\n{texto}\n")
        return True, f"o {png.name}: {texto[:200]}"
    if o == "b":
        v = c.backup(int(args[0], 0))
        return True, f"b {args[0]} = {v.hex() if v is not None else 'None'}"
    if o == "n":
        return True, f"n capturas={c.capturas()} fotos={c.fotos()}"
    if o == "t":
        cmd = int(args[0], 0) if args else None
        t = c.tramas_lente(cmd)
        return True, f"t {len(t)} tramas: " + json.dumps(t[-6:], ensure_ascii=False)
    if o == "p":
        return True, f"p apagada={c.apaga()}"
    if o == "e":
        c.enciende()
        return True, "e encendida"
    if o == "q":
        return False, "q"
    return True, f"orden desconocida: {linea!r}"


def main(carpeta: Path, sd: bool = False, nand: Path | None = None, arranque: float | None = None) -> int:
    carpeta.mkdir(parents=True, exist_ok=True)
    cmd = carpeta / "cmd.txt"
    cmd.touch()
    cmd.write_text("")
    (carpeta / "LISTO").unlink(missing_ok=True)
    hecho = 0
    with harness.bloqueo(), harness.Camara(carpeta, sd=sd, nand=nand, arranque=arranque) as c:
        try:
            dialogos = c.listo()
            png = c.captura("00-listo.png")
            estado = {"dialogos": dialogos, "arranque_s": c.tiempos.get("arranque_s"),
                      "listo_s": c.tiempos.get("listo_s"), "ocr": c.ocr(png)[:400]}
            (carpeta / "estado.json").write_text(json.dumps(estado, indent=1, ensure_ascii=False))
            (carpeta / "LISTO").write_text(json.dumps(estado, ensure_ascii=False))
            print(f"menu: LISTO ({estado['arranque_s']} s, {dialogos} diálogos)", flush=True)
            while True:
                lineas = cmd.read_text(errors="replace").splitlines()
                for linea in lineas[hecho:]:
                    sigue, texto = ejecuta(c, linea)
                    with (carpeta / "salida.txt").open("a") as f:
                        f.write(f"{time.strftime('%H:%M:%S')} {texto}\n")
                    print(f"menu: {texto}", flush=True)
                    if not sigue:
                        return 0
                hecho = len(lineas)
                time.sleep(0.5)
        finally:
            (carpeta / "LISTO").unlink(missing_ok=True)
    return 0


def main_cli(argv: list[str]) -> int:
    import argparse
    ap = argparse.ArgumentParser(description="Cámara emulada por fichero de órdenes (arnés SA-0).")
    ap.add_argument("carpeta", type=Path)
    ap.add_argument("--sd", action="store_true", help="con tarjeta SD (hace falta para guardar fotos)")
    ap.add_argument("--nand", type=Path, help="NAND de partida (por defecto la sellada 4.25)")
    ap.add_argument("--arranque", type=float, help="segundos hasta live view (por defecto A6000_ARRANQUE=150)")
    a = ap.parse_args(argv)
    return main(a.carpeta, sd=a.sd, nand=a.nand, arranque=a.arranque)


if __name__ == "__main__":
    os.environ.setdefault("PYTHONUNBUFFERED", "1")
    raise SystemExit(main_cli(sys.argv[1:]))
