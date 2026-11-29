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


def hay_procesador() -> bool:
    r = subprocess.run(["timeout", "15", "openocd", "-f", str(R / "scripts/cam/swd_dp.cfg")], capture_output=True,
                       text=True, check=False)
    return "DPIDR" in r.stdout + r.stderr


def main() -> None:
    """Cada 3 s solo el DP (sin memoria); la memoria, MARGEN s después de cada encendido o reinicio y luego cada
    PERIODO s. Imprime una línea por medición cada PERIODO s, cambie o no."""
    d = Path(sys.argv[1])
    margen, periodo = (float(x) for x in (sys.argv[2:4] + ["60", "20"][len(sys.argv[2:4]):]))
    d.mkdir(parents=True, exist_ok=True)
    encendida = saltos = None
    ultimo_print = ultima_lectura = 0.0
    n = 0
    while True:
        ahora = time.time()
        if not hay_procesador():
            estado, encendida, saltos = "APAGADA (sin respuesta por SWD)", None, None
        elif encendida is None or ahora - encendida < margen:
            if encendida is None:
                encendida = ahora
                print(f"{time.strftime('%H:%M:%S')} ARRANQUE detectado: {margen:.0f} s sin leer la memoria", flush=True)
                ultimo_print = ahora
            estado = f"encendida, sin leer la memoria (faltan {margen - (ahora - encendida):.0f} s)"
        elif ahora - ultima_lectura >= periodo:
            n += 1
            ultima_lectura = ahora
            sub = d / f"{n:04d}-{time.strftime('%H%M%S')}"
            subprocess.run([str(R / "scripts/cam/estado_camara.sh"), str(sub)], capture_output=True, text=True,
                           check=False)
            bt, kl = ((sub / f).read_text("latin1") if (sub / f).exists() else "" for f in ("bt.txt", "kl.txt"))
            ultima = next((x.strip() for x in reversed(bt.splitlines()) if len(x.strip()) > 6), "")
            estado = f"{paso(kl, bt)} | último registro: {ultima[:60]}"
            k = bt.count("Kernel Jump")
            if saltos is not None and k != saltos:  # reinicio sin que el DP llegara a caer: vuelve a esperar
                encendida, estado = time.time(), "REINICIO detectado: " + estado
            saltos = k
            print(f"{time.strftime('%H:%M:%S')} {estado}", flush=True)
            ultimo_print = time.time()
            time.sleep(periodo)
            continue
        else:
            time.sleep(periodo)
            continue
        if time.time() - ultimo_print >= periodo:
            print(f"{time.strftime('%H:%M:%S')} {estado}", flush=True)
            ultimo_print = time.time()
        time.sleep(periodo)


if __name__ == "__main__":
    main()
