"""barrido_modo.py SEGUNDOS PLAN.json SALIDA [--cada 0.35] [--sesion NOMBRE]

Muestrea la pantalla de la cámara emulada muchas veces por segundo y ejecuta un plan de acciones
(teclas, órdenes HMP, peticiones de la API) con marca de tiempo.  Guarda **cada** fotograma en que
cambia el icono de modo (esquina superior izquierda) y anota su OCR.

Por qué existe: el salto A→P dura ~1 s y `vigila_modo.py` hacía una captura por vuelta pero se comía
el hueco de espera de `listo` (una sola conexión al servidor, que atiende de una en una): medido el
09-12-2026, las capturas salían a 10 s y el suceso era invisible.  Aquí cada captura es un
`screendump` suelto (medido: 20–60 ms) y el bucle no duerme más de `--cada` s.

Plan (JSON): [{"t": 8.0, "tipo": "tecla", "k": "f", "ms": 300},
               {"t": 52.0, "tipo": "hmp", "orden": "qom-set /machine mode-dial 3"},
               {"t": 65.0, "tipo": "api", "peticion": {"cmd": "ajuste", "id": "0x1070205", "valor": "03"}}]

Salida: SALIDA/modo/NNN-ttt.tt-hash.png + SALIDA/barrido.log (una línea por cambio y por acción).
"""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, "/home/nicolas/Documents/a6000/work/auditoria-427-codex/scripts/emu")
import api

CAJA = (10, 12, 64, 60)          # icono de modo medido sobre las capturas de build/emu434/p2/modo


def sesion(nombre: str | None = None) -> Path:
    """El `api.sock` de la sesión: la de `c.py` o la que se pida con `--sesion NOMBRE`.

    `c.py` lleva una ruta fija que reescribe `reinicia.sh`, y `reinicia.sh` arranca siempre desde
    la NAND de la 4.34.  Para vigilar el modo en otra build sellada (la 4.35 de la prueba de
    humo, que `arranca_ae.sh` deja en `build/emu434/<NOMBRE>`) hace falta poder nombrarla sin
    tocar `c.py`.
    """
    if nombre:
        return RAIZ / "build/emu434" / nombre / "api.sock"
    texto = (Path(__file__).parent / "c.py").read_text()
    return Path(re.search(r"Path\('([^']+)'\)", texto).group(1))


def ocr(im, tmp: Path) -> str:
    """Texto del icono (una letra o dos) para el registro; vacío si tesseract no ve nada."""
    try:
        im.crop(CAJA).resize(((CAJA[2] - CAJA[0]) * 6, (CAJA[3] - CAJA[1]) * 6)).save(tmp)
        r = subprocess.run(["tesseract", str(tmp), "stdout", "--psm", "10"],
                           capture_output=True, text=True, check=False)
        return " ".join(r.stdout.split())
    except FileNotFoundError:
        return ""


def main() -> int:
    dur = float(sys.argv[1])
    if sys.argv[2] == "-":                      # sin plan: sólo mirar
        plan = []
    else:
        with Path(sys.argv[2]).open() as f:
            plan = json.load(f)
    salida = Path(sys.argv[3])
    cada = float(sys.argv[sys.argv.index("--cada") + 1]) if "--cada" in sys.argv else 0.35
    nombre = sys.argv[sys.argv.index("--sesion") + 1] if "--sesion" in sys.argv else None
    (salida / "modo").mkdir(parents=True, exist_ok=True)
    # el nombre lleva la hora de arranque: dos barridos en la misma carpeta no se pisan (pasó el 09-12:
    # el registro del plan A lo sobrescribió el plan B)
    nombre_log = salida / f"barrido-{time.strftime('%H%M%S')}.log"
    S = sesion(nombre)
    def cli(peticion: dict) -> dict:
        return api.cliente(S, peticion, tope=300)
    ppm = (salida / "vivo.ppm").resolve()   # QEMU escribe la ruta tal cual, desde SU cwd: absoluta o nada
    acc = sorted(plan, key=lambda a: a["t"])
    t0 = time.time()
    previo, n, fotos = None, 0, 0

    def apunta(t: float, txt: str) -> None:
        with nombre_log.open("a") as f:          # se abre y se cierra: el registro queda en disco aunque el bucle muera
            f.write(f"{t:7.2f} {txt}\n")

    apunta(0, f"arranque: {dur:.1f} s, {len(acc)} acciones, cada {cada:.2f} s")
    while time.time() - t0 < dur:
        t = time.time() - t0
        while acc and acc[0]["t"] <= t:
            a = acc.pop(0)
            try:
                if a["tipo"] == "tecla":
                    cli({"cmd": "tecla", "k": a["k"], "ms": a.get("ms", 300)})
                    apunta(t, f"ACCION tecla {a['k']} {a.get('ms', 300)} ms")
                elif a["tipo"] == "hmp":
                    cli({"cmd": "hmp", "orden": a["orden"]})
                    apunta(t, f"ACCION hmp {a['orden']}")
                elif a["tipo"] == "api":
                    r = cli(a["peticion"])
                    apunta(t, f"ACCION api {json.dumps(a['peticion'], ensure_ascii=False)} -> "
                              f"{json.dumps(r, ensure_ascii=False)[:160]}")
                elif a["tipo"] == "marca":
                    apunta(t, f"MARCA {a.get('texto', '')}")
            except (OSError, ValueError, KeyError, TypeError, RuntimeError) as e:   # el barrido no muere por una acción mala
                apunta(t, f"ACCION {a['tipo']} FALLO {type(e).__name__}: {e}")
        try:
            if ppm.exists():
                ppm.unlink()
            r = cli({"cmd": "hmp", "orden": f'screendump {ppm}'})
            if "Could not open" in r.get("salida", ""):
                apunta(t, f"captura rechazada: {r['salida'][-120:]}")
        except (OSError, RuntimeError) as e:
            apunta(t, f"captura FALLO {type(e).__name__}: {e}")
            time.sleep(cada)
            continue
        if not ppm.exists():
            apunta(t, "captura vacía")
            time.sleep(cada)
            continue
        from PIL import Image

        try:
            im = Image.open(ppm)
            im.load()
        except (OSError, ValueError):
            continue
        icono = im.convert("L").crop(CAJA)
        h = hashlib.md5(icono.point(lambda v: 255 if v > 128 else 0).tobytes()).hexdigest()[:8]
        if h != previo:
            n += 1
            destino = salida / "modo" / f"{n:03d}-{time.time() - t0:06.1f}-{h}.png"
            im.save(destino)
            apunta(time.time() - t0, f"icono {h} -> {destino.name} OCR={ocr(im, salida / 'icono.png') or '(nada)'}")
            previo = h
        fotos += 1
        resto = cada - ((time.time() - t0) - t)
        if resto > 0:
            time.sleep(resto)
    apunta(time.time() - t0, f"fin: {fotos} capturas, {n} estados del icono")
    print(json.dumps({"capturas": fotos, "estados": n, "log": nombre_log.name}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
