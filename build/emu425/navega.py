#!/usr/bin/env python3
"""SA-0 — abrir «Film Simulation» y «CFW» en la NAND sellada 4.25 y dejar la ruta por escrito.

Es la pieza que desbloquea a SA-1, SA-2 y SA-5: navega por OCR (no por coordenadas), comprueba que
`listo()` no dejó la cámara dentro del ajuste de fecha, y apunta **pestaña y renglón** de cada entrada
del menú junto con la captura y el texto de la pantalla destino.

```bash
P=/home/nicolas/Documents/a6000/sony-a6000-electronic-shutter/.venv/bin/python
$P build/emu425/navega.py build/emu/SA0-navega --sd --prepara
```

Salidas en `CARPETA/`: `navegacion.json` (ruta, textos, Backup y veredictos), capturas numeradas,
`ocr.txt` y los log de QEMU. Devuelve 0 si abrió las dos entradas y la pantalla destino tenía renglones.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(RAIZ / "build/emu425"), str(RAIZ / "scripts"), str(RAIZ / "scripts/emu")]

import camara as C
import harness

IDS = {"film_kodak": C.ID_FILM_KODAK, "film_ack": C.ID_FILM_ACK, "nr": C.ID_NR, "grano": C.ID_GRANO}


def navega(c: harness.Camara) -> dict:
    """Los tres hitos del menú con su evidencia: live view sano, Film Simulation y CFW."""
    res: dict = {"carpeta": str(c.carpeta), "pasos": {}}

    # 1. La pantalla tras `listo()` no puede ser el ajuste de fecha (fallo de SA-5 del 03-12).
    png, txt = c.pantalla("10-live")
    en_fecha = C.aviso_fecha(txt) or C.pagina_fecha(txt)
    res["pasos"]["live"] = {"ok": not en_fecha, "png": png.name, "ocr": txt[:300],
                            "aviso_fecha": c.avisos_fecha,
                            "detalle": "no es el ajuste de fecha" if not en_fecha
                            else f"sigue en el aviso/ajuste de fecha: {txt[:120]}"}

    # 2. Menú abierto y mapa de pestañas (lo que ven los demás agentes).
    png, txt = c.abre_menu()
    mapa = []
    for tab in range(7):                 # vuelta completa a las seis pestañas
        png = c.captura(f"2{tab}-pestana{tab}")
        filas = c.renglones(png)
        mapa.append({"pestana": tab, "activa": C.pestana_resaltada(png), "renglones": filas})
        if not filas:
            break
        c.tecla("right")
        time.sleep(1.5)
        c.tecla("up")                    # el «right» devuelve el foco a los renglones
        time.sleep(0.4)
    res["mapa"] = mapa
    res["pasos"]["menu"] = {"ok": bool(mapa and mapa[0]["renglones"]),
                            "detalle": f"{len(mapa)} pestañas, "
                                       f"{[len(m['renglones']) for m in mapa]} renglones"}
    c.tecla("m")                       # cerrar y volver a empezar limpio
    time.sleep(8)

    # 3. Film Simulation.
    r = c.abre_ajuste("Film Simulation")
    res["pasos"]["film_simulation"] = {k: v for k, v in r.items() if k != "ruta"} | {"ok": r["ok"]}
    if r["vacia"] and r["pantalla"]:
        # La página se abrió en negro: probar si el contenido aparece con una tecla o si era un aviso.
        c.tecla("down")
        time.sleep(3)
        _p2, t2 = c.pantalla("30-film-tras-down")
        c.tecla("ret")
        time.sleep(4)
        _p3, t3 = c.pantalla("31-film-tras-ret")
        res["pasos"]["film_simulation"].update(
            tras_down=t2[:200], tras_ret=t3[:200],
            diagnostico=("la lista aparece con «down»" if t2.strip()
                         else "«Intro» devuelve la página (parecía un aviso)" if t3.strip()
                         else "la página se queda en negro: ni lista ni aviso"))
    c.tecla("m")
    time.sleep(8)

    # 4. CFW y, dentro, Focus Bracket.
    r2 = c.abre_carpeta("CFW")
    res["pasos"]["cfw"] = {k: v for k, v in r2.items() if k != "ruta"} | {"ok": r2["ok"]}
    if r2["ok"]:
        r3 = c.abre_ajuste("Focus Bracket", dentro_de=None, menu_abierto=True)
        res["pasos"]["focus_bracket"] = {k: v for k, v in r3.items() if k != "ruta"}
        c.tecla("m")
        time.sleep(6)
    res["backup"] = {k: (c.backup(v) or b"").hex() for k, v in IDS.items()}
    res["PASS"] = all(p.get("ok") for p in res["pasos"].values())
    return res


def prueba_pestanas(c: harness.Camara) -> dict:
    """¿Con qué tecla se enfoca la barra de pestañas? Prueba «up» y «right» y apunta el resaltado.

    Medido el 03-12-2026: con el menú abierto en la pestaña de aplicaciones, `up` × 9 dejaba el cursor en
    el primer renglón (no en la barra) y `left` no hacía nada. Aquí se pulsa «up» hasta 14 veces y se
    mide, en cada paso, qué icono de la barra queda resaltado (`camara.pestana_resaltada`).
    """
    res: dict = {"up": [], "right": [], "iconos": 0}
    c.abre_menu()
    for i in range(14):
        c.tecla("up")
        time.sleep(0.6)
        png = c.captura(f"5{i:02d}-probe-up{i}")
        res["up"].append({"paso": i + 1, "pestana": C.pestana_resaltada(png),
                          "renglon": c.resaltado(f"5{i:02d}-probe-up{i}-fila")[:40]})
    for i in range(8):
        c.tecla("right")
        time.sleep(1.0)
        png = c.captura(f"6{i:02d}-probe-right{i}")
        res["right"].append({"paso": i + 1, "pestana": C.pestana_resaltada(png),
                             "filas": c.renglones(png)[:3]})
    res["iconos"] = len({e["pestana"] for e in res["up"] + res["right"] if e["pestana"] is not None})
    res["enfoca_con_up"] = next((e["paso"] for e in res["up"] if e["pestana"] is not None), None)
    return res


def main(carpeta: Path, nand: Path | None = None, sd: bool = True, prepara: bool = False,
         probar_pestanas: bool = False) -> dict:
    """Arranca una cámara, navega y deja `navegacion.json` en `carpeta`."""
    carpeta = Path(carpeta).resolve()
    carpeta.mkdir(parents=True, exist_ok=True)
    with harness.bloqueo():
        if prepara:
            import prepara_emu
            print(f"navega: emulador preparado {prepara_emu.aplica()}", flush=True)
        with harness.Camara(carpeta, sd=sd, nand=nand) as c:
            c.listo()
            res = ({"probe_pestanas": prueba_pestanas(c)} if probar_pestanas else navega(c))
            res["resumen"] = c.resumen()
            (carpeta / "navegacion.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))
    print(json.dumps({k: v for k, v in res.items() if k != "mapa"}, indent=1, ensure_ascii=False))
    return res


def main_cli(argv: list[str]) -> int:
    import argparse
    ap = argparse.ArgumentParser(description="Abre Film Simulation y CFW por OCR y documenta la ruta.")
    ap.add_argument("carpeta", type=Path)
    ap.add_argument("--nand", type=Path, help="NAND sellada (por defecto la 4.25 del equipo)")
    ap.add_argument("--sin-sd", action="store_true")
    ap.add_argument("--prepara", action="store_true", help="parches y reenlace dentro de la plaza")
    ap.add_argument("--probar-pestanas", action="store_true",
                    help="solo mide con qué tecla se enfoca la barra de pestañas")
    a = ap.parse_args(argv)
    res = main(a.carpeta, nand=a.nand, sd=not a.sin_sd, prepara=a.prepara,
               probar_pestanas=a.probar_pestanas)
    return 0 if res.get("PASS") or "probe_pestanas" in res else 1


if __name__ == "__main__":
    raise SystemExit(main_cli(sys.argv[1:]))
