#!/usr/bin/env python3
"""Sigue la escalera BIS por SWD (solo lectura, estado_camara.sh cada PERIODO s) y avisa en una línea de cada cambio:
apagada, arranque nuevo (modo), paso de la escalera según el klog del arranque en curso (frío, optimizando, ESCRIBIENDO
LA WBI, sellada) y el fallo `wdt.c:182`. Guarda solo las lecturas que cambian. Uso: sigue_escalera.py DIR [PERIODO]"""
import re
import subprocess
import sys
import time
from pathlib import Path

R = Path(__file__).resolve().parents[2]


def paso(kl: str, bt: str) -> str:
    """Estado del arranque en curso: el klog empieza de nuevo en cada arranque (marca WARMBOOT o el banner de Linux)."""
    if "Kernel Jump" not in bt:
        return "arrancando (Loader)"
    modo = re.findall(r"Kernel Jump\[MODE#(\d+)", bt)[-1]
    cortes = [m.start() for m in re.finditer(r"WARMBOOT|Linux version", kl)]
    act = kl[cortes[-1]:] if cortes else kl
    if "SSBI Create Completed" in act:
        return f"MODE#{modo}: WBI SELLADA (SSBI Create Completed)"
    if "wdt.c:182" in act:
        return f"MODE#{modo}: FALLO kernel BUG wdt.c:182 (reinicio)"
    if re.search(r"count_sections|Suspending console", act):
        return f"MODE#{modo}: ESCRIBIENDO LA WBI (foto en curso)"
    if "optimizing image" in act:
        return f"MODE#{modo}: optimizando la imagen (paso 2)"
    if "liro resume (WBI)" in act:
        return f"MODE#{modo}: reanuda una foto"
    if "PM: resume" in bt.rsplit("Kernel Jump", 1)[-1]:
        return f"MODE#{modo}: reanuda la foto {'(paso 1, perfilado)' if modo == '12' else ''}".rstrip()
    return f"MODE#{modo}: {'arranque en frío (paso 0)' if modo == '12' else 'arrancando'}"


def main() -> None:
    """Sin sondeos de presencia: espera INICIO s (la cámara recién encendida no se toca), luego una lectura cada
    PERIODO s si está encendida y cada APAGADA s si no responde (que la siguiente no caiga al principio del arranque)."""
    d = Path(sys.argv[1])
    inicio, periodo, apagada = (float(x) for x in (sys.argv[2:5] + ["90", "20", "45"][len(sys.argv[2:5]):]))
    d.mkdir(parents=True, exist_ok=True)
    print(f"{time.strftime('%H:%M:%S')} espero {inicio:.0f} s sin SWD", flush=True)
    time.sleep(inicio)
    previo, n = None, 0
    while True:
        n += 1
        sub = d / f"{n:04d}-{time.strftime('%H%M%S')}"
        linea = subprocess.run([str(R / "scripts/cam/estado_camara.sh"), str(sub)], capture_output=True, text=True,
                               check=False).stdout
        off = linea.startswith("APAGADA")
        if off:
            estado = "APAGADA (sin respuesta por SWD)"
        else:
            bt, kl = ((sub / f).read_text("latin1") if (sub / f).exists() else "" for f in ("bt.txt", "kl.txt"))
            ultima = next((x.strip() for x in reversed(bt.splitlines()) if len(x.strip()) > 6), "")
            estado = f"{paso(kl, bt)} | último registro: {ultima[:60]}"
        if estado != previo:
            print(f"{time.strftime('%H:%M:%S')} {estado}", flush=True)
            previo = estado
        else:
            subprocess.run(["rm", "-rf", str(sub)], check=False)
        time.sleep(apagada if off else periodo)


if __name__ == "__main__":
    main()
