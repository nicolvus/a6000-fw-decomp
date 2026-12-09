#!/usr/bin/env python3
"""¿El pulso de S2 entra en `pvt_ActionExeCaptureStart` (0x67DBF0)? Medido con watchpoint físico.

Por qué así y no con el `gdbstub`: D-43u —los puntos de ruptura del `gdbstub` de este QEMU solo se
insertan en la CPU seleccionada y sus lecturas van por el mapeo plano VA = PA − 0x40000000—, así que
«cero impactos» no prueba que una función no se ejecute. La palanca del modelo `A6K_WATCH_CALIDA`
(`hw/arm/sony_a6000.c`, «watchpoint físico de escritura» con lectura opcional
`A6K_WATCH_CALIDA_LECTURAS`) sí ve **todo** acceso a la DDR, de cualquier CPU y también de la unidad
de instrucciones: es la única forma de responder «¿se ejecuta esta función?» sin tocar el invitado.

Uso:
    python3 scripts/g57/sonda_s2_libobj.py base    [CARPETA]   # mide las PA de las copias residentes
    python3 scripts/g57/sonda_s2_libobj.py pulsa   [CARPETA] --pa-gate 0x… --pa-celda 0x…
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
EMU = Path("/home/nicolas/Documents/a6000/work/auditoria-427-codex/scripts/emu")
sys.path[:0] = [str(EMU), str(EMU.parent), str(RAIZ / "scripts" / "emu_pruebas"), str(RAIZ / "scripts")]

import camara as C
import completa as K
import libobj_sonda as S

NAND_435 = RAIZ / "build/emu435/usb/escalera.nand"
NAND_LISTA = RAIZ / "build/emu435/serie-usb2/camara.nand"   # la del asistente ya pasado
LIBOBJ_PARCHEADO = RAIZ / "build/cfw435/stage/files/lib/libObj.so"
TROZO = 0x4000000


def sesion(carpeta: Path, *, watch: str = "", lecturas: int = 0) -> K.Sesion:
    """`watch`: lista `PA:tam` de la palanca `A6K_WATCH_CALIDA` (se pasa por `env_extra`, D-43w).

    Con `watch`, se arranca con `-accel tcg,thread=multi,tb-size=64`: el solape de E/S fuerza salida
    del TB en cada acceso y con la caché por defecto QEMU pasó de 1,2 a 2,05 GB y el OOM del anfitrión
    lo mató a los 8 s (`build/emu435/s2-pulsa{1,2}/vm/qemu.log`, D-43ab).
    """
    env = {}
    if watch:
        env["A6K_WATCH_CALIDA"] = watch
        env["A6K_WATCH_CALIDA_LECTURAS"] = str(lecturas or 200)
        env["A6K_WATCH_CALIDA_FICHERO"] = str(carpeta / "watch")
    nand, sd = carpeta / "camara.nand", carpeta / "sd.img"
    if not nand.exists():
        origen = NAND_LISTA if NAND_LISTA.exists() else NAND_435
        shutil.copyfile(origen, nand)
        (carpeta / "origen.txt").write_text(str(origen) + "\n")
    if not sd.exists():
        K.sd_crea(sd)
    extra = ("-M", (f"sony-a6000,rtc-persist={carpeta/'reloj.bin'},"
                    f"submicro-mem={carpeta/'micro.bin'},lens=ekit"),
             "-trace", "enable=a6k_lens_frame", "-D", str(carpeta / "qemu-trace.log"))
    if watch:
        # El solape de E/S sobre la DDR fuerza salida del TB en cada acceso: con la caché de TB por
        # defecto (1 GiB) QEMU llegó a 2,05 GB y el OOM lo mató dos veces. Se acota aquí.
        extra = (*extra, "-accel", "tcg,thread=multi,tb-size=64")
    return K.Sesion(nand, carpeta / "vm", sd=sd, extra=extra, rtc_lost=True,
                    env_extra=env or None)


LIBOBJ = (RAIZ / "firmware/extracted/fw321/firmware.tar_unpacked/0700_part_image"
          "/dev/nflasha15_unpacked_unpacked/lib/libObj.so")
#: `libObj` `InfraInput` recibe la cola OSAL 0x7A0020 (`0x806B24`, S21 K2); es el primer consumidor
#: de la tecla 0x1F1/0xA7 que `av-cam` publica. Su prólogo, para encontrarlo en la DDR.
INFRA = 0x806B24


def firma_en(ruta: Path, desplazamiento: int, tam: int = 32) -> bytes:
    with ruta.open("rb") as f:
        f.seek(desplazamiento)
        return f.read(tam)


def busca_firmas(s: K.Sesion, desde: int = 0x80000000, hasta: int = 0xC0000000) -> dict:
    gate = S.firma_gate(RAIZ / "firmware/extracted/fw321/firmware.tar_unpacked/0700_part_image"
                              "/dev/nflasha15_unpacked_unpacked/lib/libObj.so")
    cueva = S.firma_cueva(LIBOBJ_PARCHEADO) if LIBOBJ_PARCHEADO.is_file() else b""
    infra = firma_en(LIBOBJ, INFRA)
    salida = {"gate": [], "cueva": [], "infra": []}
    for pa in range(desde, hasta, TROZO):
        d = s.memoria(pa, TROZO)
        for i in S.busca(d, gate):
            salida["gate"].append({"pa": pa + i, "va": pa + i + S.DELTA,
                                   "base": pa + i - 0x67DBF0})
        for i in S.busca(d, infra):
            salida["infra"].append({"pa": pa + i, "va": pa + i + S.DELTA})
        if cueva:
            for i in S.busca(d, cueva):
                salida["cueva"].append({"pa": pa + i, "va": pa + i + S.DELTA,
                                        "base": pa + i - 0x264ED8})
    return salida


def fotos(s: K.Sesion) -> dict:
    return K.sd_fotos(s.sd) if getattr(s, "sd", None) else {}


def espera_pantalla(s: K.Sesion, carpeta: Path, tope: float = 150.0) -> dict:
    """Espera una pantalla con interfaz, latiendo con medio disparo; no navega el asistente."""
    t0, vistos = time.monotonic(), []
    png = None
    while time.monotonic() - t0 < tope:
        time.sleep(5)
        png = s.captura(carpeta / "vivo.png")
        negra = K.negra(png)
        vistos.append({"t_s": round(time.monotonic() - t0, 1), "negra": negra})
        if not negra:
            break
        s.tecla("s", 200)              # latido: sin teclas el invitado se suspende (D-43t)
    return {"png": str(png) if png else None, "negra": (vistos[-1]["negra"] if vistos else None),
            "traza": vistos[-3:]}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("modo", choices=("base", "pulsa"))
    ap.add_argument("carpeta", nargs="?", type=Path)
    ap.add_argument("--pa-gate", type=lambda x: int(x, 0))
    ap.add_argument("--pa-celda", type=lambda x: int(x, 0))
    ap.add_argument("--spc-ms", type=int, default=1500)
    a = ap.parse_args(argv)
    carpeta = (a.carpeta or RAIZ / "build/emu435" / f"s2-{a.modo}").resolve()
    carpeta.mkdir(parents=True, exist_ok=True)
    res: dict = {"carpeta": str(carpeta), "modo": a.modo}

    if a.modo == "base":
        s = sesion(carpeta)
        try:
            time.sleep(45)
            res["pantalla"] = espera_pantalla(s, carpeta, 60)
            res["firmas"] = busca_firmas(s)
            res["klog"] = s.klog()[-4:]
        finally:
            (carpeta / "base.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))
            s.para()
        print(json.dumps(res.get("firmas", {}), indent=1)[:2000])
        return 0

    if not a.pa_gate:
        raise SystemExit("falta --pa-gate (sácalo de `base`)")
    watch = f"{a.pa_gate:#x}:0x40"
    if a.pa_celda:
        watch += f",{a.pa_celda:#x}:0x10"
    s = sesion(carpeta, watch=watch, lecturas=400)
    try:
        time.sleep(55)
        res["pantalla"] = espera_pantalla(s, carpeta, 200)
        res["fotos_antes"] = len(fotos(s))
        s.tecla("s", 300)
        time.sleep(2)
        s.tecla("spc", a.spc_ms)
        time.sleep(25)
        s.tecla("s", 200)
        time.sleep(3)
        res["fotos_despues"] = fotos(s)
        res["n_fotos"] = len(res["fotos_despues"])
        log = s.qemu_log()
        res["disparos"] = {"s2req": log.count("S2REQ high"), "exp_ready": log.count("EXP_READY high")}
        res["tramas_1d"] = [t for t in C.tramas_lente(log) if t.get("id") == 0x1D]
        w = carpeta / "watch.txt"
        res["watch_lineas"] = len(w.read_text().splitlines()) if w.exists() else 0
        res["watch_muestra"] = w.read_text().splitlines()[:12] if w.exists() else []
        png = s.captura(carpeta / "tras.png")
        res["pantalla_despues"] = {"png": str(png), "negra": K.negra(png)}
        res["klog"] = s.klog()[-4:]
    finally:
        (carpeta / "pulsa.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))
        s.para()
    print(json.dumps({k: res.get(k) for k in ("n_fotos", "disparos", "watch_lineas",
                                              "tramas_1d")}, indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
