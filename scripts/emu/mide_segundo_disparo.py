#!/usr/bin/env python3
"""Qué pasa **después** de la foto: pantalla, PC de las cuatro CPU y logs (D-29 / EMU-FID-SEGUNDO-DISPARO).

Arranca una copia de la maestra «cámara en uso» (`completa.copia_perfil`) con la SD de la cámara
(`completa.sd_crea`), llega a la pantalla de disparo, **dispara** (foto nueva por `sd_fotos` y
`foto_valida`, > 1 s) y desde ahí muestrea cada `--muestreo` segundos durante `--ventana`:

* brillo medio y **número de colores** de la captura (1 color = imagen uniforme; la pantalla de
  disparo normal da decenas de colores) y el tamaño del PNG,
* el **PC de las cuatro CPU** por el monitor (`info registers`, bloque `CPU#N` → `R15`), que es lo
  que separa «el invitado está en reposo» (el PC de reposo del núcleo de la cámara, `0x40049e9c`)
  de «gira en un bucle» y de «está en el codificador»,
* las últimas líneas del `klog` y del `ulog` del invitado, cuántas líneas lleva cada uno y el
  **volcado entero** de los dos cuando cambian (`klog-<t>.txt`, `ulog-<t>.txt`),
* las líneas **nuevas** del log de QEMU (sub-micro, apagado, reanudación, reinicio).

Mientras la pantalla siga negra se toma además una **pila por el gdbstub** (`-gdb tcp::PUERTO` y
`gdb`): `info threads`, `$pc`, `$sp`, `$lr` y el volcado de pila de cada vCPU, que es lo que dice
**a quién espera** el invitado cuando el PC no es el de reposo.

`--segundo N` dispara **otra vez** N segundos después de que la primera foto esté en la tarjeta (es la
medida de cierre de la ficha: el segundo disparo al tiempo de la cámara). `--despierta` prueba, en
cada muestra negra, el `system_wakeup` del monitor y, si no vuelve, la palanca de encendido (`o`), que
es lo que hace un usuario: con eso se distingue «la cámara se apagó» de «el modelo se quedó ciego».

    python3 mide_segundo_disparo.py runs/d29-<fecha> [--ventana 150] [--muestreo 5] [--segundo 0]

Los `.nand` y el `sd.img` de la corrida se borran al terminar (regla de la sesión); las capturas, los
volcados y el `segundo-disparo.json` se quedan como evidencia.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[1])]

from completa import (
    Sesion,
    brillo,
    copia_perfil,
    dialogo,
    foto_valida,
    negra,
    puerto_libre,
    sd_crea,
    sd_fotos,
    sd_nuevas,
)

# El reposo del núcleo de la cámara: la rutina acaba en `mov pc, lr` (`0x40049e9c`), el mismo valor que
# dejó la cámara en `analysis/camera-dumps/20261107-swd-339-pantalla-negra/estado-cpu.txt`.
PC_REPOSO = 0x40049E9C
# Lo que se busca en el log de QEMU: apagados, reanudaciones y reinicios del invitado.
MARCAS_QEMU = ("power off", "power-off", "warm off", "wake", "suspend", "reset", "shutdown",
               "power-on", "stay off")


def colores(png: Path) -> int:
    """Cuántos colores distintos tiene la captura: 1 = imagen uniforme (pantalla en negro o apagada)."""
    from PIL import Image

    return len(Image.open(png).convert("RGB").getcolors(maxcolors=1 << 24) or [])


def pcs(s: Sesion) -> list[str]:
    """PC de las cuatro vCPU, en hex, `?` si el monitor no contesta.

    `info registers` imprime **solo la CPU seleccionada**, así que hay que pasar por `cpu N` antes de
    cada lectura; dentro del bloque el PC del ARM es `R15=` (`Sesion.pc(cpu)` espera los cuatro
    bloques `CPU#N` de golpe y devolvía `?` en las CPU 1-3 en la primera corrida de esta medida).
    """
    fuera = []
    for k in range(4):
        try:
            texto = s.hmp(f"cpu {k}", "info registers")
            m = re.search(r"R15=([0-9a-fA-F]{8})", texto)
        except Exception:                       # noqa: BLE001 - el invitado puede haberse ido
            m = None
        fuera.append(f"{int(m.group(1), 16):08x}" if m else "?")
    return fuera


def pila(puerto: int, carpeta: Path, etiqueta: str, *, tope: int = 60) -> dict:
    """Pila del invitado por el gdbstub: hilos, registros y volcado de pila de cada vCPU.

    Sin símbolos del núcleo (no se versiona su `vmlinux`), `bt` de gdb no desenrolla; lo que sirve es
    `$pc`/`$sp`/`$lr` por hilo y las primeras palabras de la pila, la traza de llamadas a mano.
    """
    guion = [
        "set confirm off", "set pagination off", "set architecture arm",
        f"target remote :{puerto}",
        "info threads",
        "thread apply all p $pc $sp $lr",
        "thread apply all bt 6",
        "thread apply all x/24wx $sp",
        "detach",
    ]
    orden = ["gdb", "-q", "-batch", *(x for g in guion for x in ("-ex", g))]
    try:
        r = subprocess.run(orden, check=False, capture_output=True, text=True, timeout=tope)
        texto = r.stdout + r.stderr
    except (OSError, subprocess.TimeoutExpired) as e:
        texto = f"gdb no contestó: {type(e).__name__}: {e}"
    (carpeta / f"pila-{etiqueta}.txt").write_text(texto)
    return {"t": etiqueta, "pc": _pcs_pila(texto)}


def _pcs_pila(texto: str) -> dict[int, str]:
    """`{nº de hilo: pc}` de la salida de `info threads` de gdb (una línea por vCPU)."""
    fuera = {}
    for linea in texto.splitlines():
        if "CPU#" not in linea or "0x" not in linea:
            continue
        try:
            n = int(linea.split()[0].strip("*") or "0")
            fuera[n - 1] = linea.rsplit("0x", 1)[1].strip()[:8]
        except ValueError:
            continue
    return fuera


def dispara(s: Sesion, sd: Path, antes: dict[str, str], *, tope: float = 25
            ) -> tuple[float | None, list[str], dict[str, str]]:
    """Pulsa el disparador y espera la foto nueva en la tarjeta: `(segundos, ficheros, sha256)`.

    El `sha` se toma del mismo inventario que detecta la foto nueva (`sd_fotos`), así que el cierre de
    la ficha puede decir que la segunda toma es **otra imagen** y no el mismo fichero.
    """
    t = time.time()
    s.tecla("spc", 1500)
    while time.time() - t < tope:
        time.sleep(0.4)
        ahora = sd_fotos(sd)
        nuevas = sd_nuevas(antes, ahora)
        if foto_valida(nuevas, time.time() - t):
            return round(time.time() - t, 1), nuevas, {n: ahora[n] for n in nuevas}
    return None, [], {}


def resumen(serie: list[dict], t_foto: float | None) -> dict:
    """Lo que se juzga: cuándo deja de ser uniforme la pantalla tras la foto y hasta dónde llega."""
    if not serie:
        return {}
    primera = next((m for m in serie if m.get("colores", 1) > 1), None)
    negras = [m["t"] for m in serie if m.get("colores", 1) <= 1]
    return {
        "vuelta_s": None if primera is None else primera["t"],
        "colores_primera": None if primera is None else primera["colores"],
        "muestras_negras": len(negras),
        "primera_negra_s": negras[0] if negras else None,
        "ultima_muestra_s": serie[-1]["t"],
        "sigue_negra_al_final": serie[-1].get("colores", 1) <= 1,
        "foto_s": t_foto,
        "pcs": sorted({pc for m in serie for pc in m.get("pcs", [])}),
        "reposo": sum(1 for m in serie for pc in m.get("pcs", []) if pc.lower() == f"{PC_REPOSO:08x}"),
        "pilas": [g["t"] for g in (m.get("pila") for m in serie) if g],
    }


def mide(destino: Path, *, ventana: float = 150, muestreo: float = 5, tope_pantalla: int = 120,
         gdb: bool = True, compacta: bool = True, segundo: float = 0.0, despierta: bool = False) -> dict:
    """Corre la medida completa y deja capturas, volcados y `segundo-disparo.json` en DESTINO."""
    destino.mkdir(parents=True, exist_ok=True)
    sd = destino / "sd.img"
    sd_crea(sd)
    perfil = copia_perfil(destino / "perfil")
    puerto = puerto_libre()
    extra = ["-M", perfil["props"]]
    if gdb:
        extra += ["-gdb", f"tcp::{puerto}"]
    s = Sesion(perfil["nand"], destino / "vm", sd=sd, rtc_lost=False, extra=tuple(extra))
    res: dict = {"destino": str(destino), "ventana_s": ventana, "muestreo_s": muestreo,
                 "sd": str(sd), "gdb": puerto if gdb else None, "serie": []}
    try:
        t0 = time.time()
        while time.time() - t0 < tope_pantalla:
            time.sleep(2)
            png = s.captura(destino / "pantalla.png")
            if not negra(png) and not dialogo(png):
                break
        res.update(pantalla_s=round(time.time() - t0, 1), pantalla_brillo=brillo(png),
                   pantalla_colores=colores(png))
        antes = sd_fotos(sd)
        for _ in range(3):                      # el primer disparo tras reposo se lo come el invitado
            res["foto_s"], res["fotos"], res["fotos_sha"] = dispara(s, sd, antes)
            if res["foto_s"] is not None:
                break
            s.hmp("system_wakeup")
        tp = time.time()                           # la ventana empieza **al terminar** la foto
        visto_log, vistos_klog, vistos_ulog = 0, 0, 0
        while time.time() - tp < ventana:
            time.sleep(muestreo)
            t = round(time.time() - tp, 1)
            png = s.captura(destino / f"t{t:05.1f}.png")
            klog, ulog = s.klog(), s.ulog()
            log = s.qemu_log()
            fila = {"t": t, "png": png.name, "bytes": png.stat().st_size, "brillo": brillo(png),
                    "colores": colores(png), "pcs": pcs(s),
                    "klog_n": len(klog), "klog_ult": (klog or [""])[-1][:110],
                    "ulog_n": len(ulog), "ulog_ult": (ulog or [""])[-1][:110]}
            if len(klog) != vistos_klog:
                vistos_klog = len(klog)
                (destino / f"klog-t{t:05.1f}.txt").write_text("\n".join(klog))
            if any("Memory shortage" in ln or "CAM_DMM" in ln for ln in ulog):
                res["dmm"] = True          # el DMM del invitado se quedó sin memoria: corrida inservible
            if len(ulog) != vistos_ulog:
                vistos_ulog = len(ulog)
                (destino / f"ulog-t{t:05.1f}.txt").write_text("\n".join(ulog))
            nuevas = [ln for ln in log[visto_log:].splitlines() if any(m in ln for m in MARCAS_QEMU)]
            visto_log = len(log)
            if nuevas:
                fila["qemu"] = [ln.split("sony-a6000: ", 1)[-1][:110] for ln in nuevas][-6:]
            if gdb and fila["colores"] <= 1:
                fila["pila"] = pila(puerto, destino, f"t{t:05.1f}")
            if despierta and fila["colores"] <= 1:
                r = res.setdefault("despertares", [])
                if len(r) < 2:                  # primero el monitor, después la palanca de un usuario
                    s.hmp("system_wakeup")
                    r.append({"t": t, "via": "system_wakeup"})
                elif len(r) < 4:
                    s.tecla("o", 600)
                    r.append({"t": t, "via": "palanca"})
            if segundo and "segundo" not in res and t >= segundo:
                antes2 = sd_fotos(sd)
                t2, f2, sha2 = dispara(s, sd, antes2)
                res["segundo"] = {"pedido_s": t, "foto_s": t2, "fotos": f2, "fotos_sha": sha2}
                tp = time.time()               # la ventana sigue desde el segundo disparo
            res["serie"].append(fila)
            (destino / "segundo-disparo.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))
        res["resumen"] = resumen(res["serie"], res.get("foto_s"))
        res["qemu_log_final"] = s.qemu_log().splitlines()[-8:]
    finally:
        s.para()
        if compacta:
            for f in list(destino.rglob("*.nand")) + [sd]:
                f.unlink(missing_ok=True)
            shutil.rmtree(destino / "perfil", ignore_errors=True)
    (destino / "segundo-disparo.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))
    return res


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("destino", type=Path)
    ap.add_argument("--ventana", type=float, default=150)
    ap.add_argument("--muestreo", type=float, default=5)
    ap.add_argument("--tope-pantalla", type=int, default=120)
    ap.add_argument("--segundo", type=float, default=0.0,
                    help="dispara otra vez N s después de la primera foto (0 = no)")
    ap.add_argument("--despierta", action="store_true",
                    help="en cada muestra negra prueba system_wakeup y, si no vuelve, la palanca")
    ap.add_argument("--sin-gdb", action="store_true")
    ap.add_argument("--conserva", action="store_true", help="no borra los .nand ni el sd.img (depuración)")
    x = ap.parse_args()
    r = mide(x.destino, ventana=x.ventana, muestreo=x.muestreo, tope_pantalla=x.tope_pantalla,
             gdb=not x.sin_gdb, compacta=not x.conserva, segundo=x.segundo, despierta=x.despierta)
    print(json.dumps({k: r.get(k) for k in ("pantalla_s", "foto_s", "fotos", "segundo", "resumen")},
                     indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    os.environ.setdefault("A6K_AUDIO", "none")
    raise SystemExit(main())
