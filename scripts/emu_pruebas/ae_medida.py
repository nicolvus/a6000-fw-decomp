#!/usr/bin/env python3
"""ae_medida.py — mide en la máquina completa si la AE de av-cam consume la escena.

Qué hace, en una sesión (una sola QEMU):

1. Arranca la NAND sellada con `SENSOR=` (la escena que ve el sensor) y, si se pide,
   la palanca del modelo `cxd90014-opd.medida=file:<carpeta>/vm/sensor.pgm`.
2. Engancha gdb por el gdbstub (`hmp gdbserver`) y **cuenta** las visitas a los sitios
   de la cadena de la AE, sin parar la CPU más que lo que dura el breakpoint.
3. Mantiene la cámara despierta con medio disparo (el ahorro de energía del modelo la
   duerme a los ~40 s sin teclas y no vuelve).
4. Lee por la API del emulador:
   * la rejilla de fotometría del OPD: `R(0x17D4) + 0x1EC`, 9 filas × 11 zonas de 12 B;
   * el objeto de la AE (`*(0x43eae26c)`) y sus campos +0x58/+0x5a (suelo de Tv e ISO
     mínimo) y +0x154/+0x15e/+0x164 (par de Tv y Sv que lee la decisión).
5. Guarda la pantalla y, si se pide, dispara y mira la tarjeta.

No escribe en la cámara física: todo ocurre en la QEMU local sobre una copia de la NAND.

Uso:
    python3 scripts/emu_pruebas/ae_medida.py --nombre a1 --sensor build/emu434/ae-med/escenas/clara.png \
        --medida off --segundos 45

Evidencia: `build/emu434/<nombre>/{medida.json,pantalla*.png,ae.gdb,ae.log,vm/qemu.log}`.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
EMU = RAIZ / "build/emu434"
API = RAIZ / "scripts/emu_pruebas/c.py"
PY = "/home/nicolas/Documents/a6000/sony-a6000-electronic-shutter/.venv/bin/python"

# Direcciones (av-cam.bin 3.21 = el de la 4.34 en estos sitios; ver el informe)
DECISION = 0x437B061C     # el par (Tv, Sv) de la AE
METERING = 0x437737D4     # trabajo de medida de la AE (corre en vista en vivo)
AE_FLOAT = 0x4372A38C     # flotante de la AE
COUPLER = 0x4380C5A8      # AE → objetivo (diafragma)
APPLY = 0x43853DA8        # trabajo de control/aplicación de la AE
STARTER = 0x4385BDB8      # arranque de la unidad de control de la AE
HANDLERS = (0x43A89734, 0x43A89824, 0x43A898A6)

# Objeto de la AE: singleton del .bss de av-cam; el puntero vive en 0x43EAE26C
P_AE = 0x43EAE26C
AE_CAMPOS = {"suelo_tv+0x58": 0x58, "iso_min+0x5a": 0x5A, "par_tv+0x154": 0x154,
             "tv+0x15e": 0x15E, "sv+0x164": 0x164}

GDB_PLANTILLA = """set pagination off
set confirm off
set architecture arm
target remote 127.0.0.1:{puerto}
set $dec = 0
set $met = 0
set $flo = 0
set $cpl = 0
set $app = 0
set $sta = 0
set $han = 0
break *{decision:#x}
commands
silent
set $dec = $dec + 1
printf "DECIDE n=%d r0=%x r1=%x\\n", $dec, $r0, $r1
continue
end
break *{metering:#x}
commands
silent
set $met = $met + 1
if $met <= 3
  set $ae = *(unsigned int*){p_ae:#x}
  printf "MET n=%d ae=%x 58=%x 5a=%x 154=%x 15e=%x 164=%x\\n", $met, $ae, *(unsigned short*)($ae+0x58), *(unsigned short*)($ae+0x5a), *(unsigned short*)($ae+0x154), *(unsigned short*)($ae+0x15e), *(unsigned short*)($ae+0x164)
end
if $met >= {limite}
  printf "TOTAL decide=%d met=%d flotante=%d coupler=%d apply=%d starter=%d handlers=%d\\n", $dec, $met, $flo, $cpl, $app, $sta, $han
  set $ae = *(unsigned int*){p_ae:#x}
  printf "AE base=%x\\n", $ae
  dump binary memory {volcado} $ae $ae+0x400
  detach
  quit
end
continue
end
break *{ae_float:#x}
commands
silent
set $flo = $flo + 1
continue
end
break *{coupler:#x}
commands
silent
set $cpl = $cpl + 1
continue
end
break *{apply:#x}
commands
silent
set $app = $app + 1
continue
end
break *{starter:#x}
commands
silent
set $sta = $sta + 1
continue
end
break *{handlers[0]:#x}
commands
silent
set $han = $han + 1
continue
end
break *{handlers[1]:#x}
commands
silent
set $han = $han + 1
continue
end
break *{handlers[2]:#x}
commands
silent
set $han = $han + 1
continue
end
"""


def api(peticion: dict, carpeta: Path, tope: float = 60) -> dict:
    r = subprocess.run([PY, str(API), json.dumps(peticion)], capture_output=True, text=True,
                       timeout=tope + 30, check=False)
    salida = r.stdout.strip().splitlines()
    if not salida:
        return {"ok": False, "error": r.stderr[-400:]}
    try:
        return json.loads(salida[-1])
    except json.JSONDecodeError:
        return {"ok": False, "error": salida[-1][:400]}


def lee_u16(datos: bytes, off: int) -> int:
    return int.from_bytes(datos[off:off + 2], "little")


def lee_u32(datos: bytes, off: int) -> int:
    return int.from_bytes(datos[off:off + 4], "little")


def rejilla(carpeta: Path) -> dict:
    """R(0x17D4) y la rejilla de 9×11 zonas que deja el OPD en ctx+0x1EC."""
    r = api({"cmd": "memoria", "pa": 0xF3030000 + 0x17D4, "n": 4}, carpeta)
    if not r.get("ok"):
        return {"ok": False, "error": r}
    ctx = int.from_bytes(bytes.fromhex(r["hex"]), "little")
    filas = []
    if not (0x80000000 <= ctx <= 0xC0000000):
        return {"ok": False, "ctx": f"0x{ctx:x}", "nota": "el destino todavía no es DRAM"}
    for fila in range(9):
        base = ctx + 0x1EC + fila * 0x84
        r = api({"cmd": "memoria", "pa": base, "n": 11 * 12}, carpeta)
        if not r.get("ok"):
            return {"ok": False, "error": r}
        d = bytes.fromhex(r["hex"])
        zonas = []
        for col in range(11):
            z = d[col * 12: col * 12 + 12]
            cuenta, suma, tercero = lee_u16(z, 0), lee_u32(z, 4), lee_u32(z, 8)
            zonas.append({"cuenta": cuenta, "suma": suma,
                          "media": (suma // cuenta) if cuenta else None,
                          "tercero": tercero})
        filas.append(zonas)
    return {"ok": True, "ctx": f"0x{ctx:x}", "filas": filas}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--nombre", required=True)
    ap.add_argument("--sensor", required=True)
    ap.add_argument("--medida", choices=("on", "off"), default="off")
    ap.add_argument("--escala", type=int, default=16)
    ap.add_argument("--segundos", type=int, default=45)
    ap.add_argument("--medio-disparo", action="store_true", help="prueba S1 durante la ventana")
    ap.add_argument("--disparo", action="store_true", help="dispara al final y mira la tarjeta")
    ap.add_argument("--puerto", type=int, default=1235)
    ap.add_argument("--limite", type=int, default=90,
                    help="visitas al trabajo de imagen tras las que gdb vuelca y se suelta")
    ap.add_argument("--espera-gdb", type=int, default=180)
    ap.add_argument("--dial", type=int, default=None,
                    help="modo del dial al arrancar (3=P, 5=A, 4=S, 6=M): MODE_DIAL del modelo")
    ap.add_argument("--sin-arranque", action="store_true", help="usa la sesión ya arrancada")
    a = ap.parse_args()

    carpeta = EMU / a.nombre
    carpeta.mkdir(parents=True, exist_ok=True)
    sensor = Path(a.sensor).resolve()
    if not sensor.is_absolute():
        sensor = (RAIZ / a.sensor).resolve()

    if not a.sin_arranque:
        extra = []
        if a.medida == "on":
            extra = ["-global", f"cxd90014-opd.medida=file:{carpeta}/vm/sensor.pgm",
                     "-global", f"cxd90014-opd.medida-escala={a.escala}",
                     "-trace", "enable=cxd_opd_medida"]
        entorno = dict(os.environ, SENSOR=str(sensor), EXTRA=" ".join(extra),
                       MODE_DIAL=f",mode-dial={a.dial}" if a.dial else "",
                       A6000_COMPLETO=os.environ.get(
                           "A6000_COMPLETO", str(Path.home() / ".cache/a6000-emu/maq-ae")))
        print(f"arrancando {a.nombre} (medida={a.medida})…", flush=True)
        r = subprocess.run(["sh", str(RAIZ / "scripts/emu_pruebas/reinicia.sh"), a.nombre],
                           capture_output=True, text=True, env=entorno, timeout=900, check=False)
        print(r.stdout.strip()[-400:], r.stderr.strip()[-300:], flush=True)

    # gdb enganchado a los sitios de la cadena
    api({"cmd": "hmp", "orden": f"gdbserver tcp::{a.puerto}"}, carpeta)
    volcado = carpeta / "ae.bin"
    gdb = carpeta / "ae.gdb"
    texto = GDB_PLANTILLA.format(puerto=a.puerto, decision=DECISION, metering=METERING,
                                 ae_float=AE_FLOAT, coupler=COUPLER, apply=APPLY,
                                 starter=STARTER, handlers=HANDLERS, p_ae=P_AE,
                                 limite=a.limite, volcado=carpeta / "ae.bin")
    texto += "continue\n"
    gdb.write_text(texto)
    log = carpeta / "ae.log"
    with open(log, "w") as salida:
        proc = subprocess.Popen(["gdb", "-q", "-nx", "-batch", "-x", str(gdb)],
                                stdout=salida, stderr=subprocess.STDOUT)
    time.sleep(4)

    mitad = a.segundos // 2
    for i in range(a.segundos):
        time.sleep(1)
        if i % 8 == 7:
            api({"cmd": "tecla", "k": "s", "ms": 150}, carpeta)
        if a.medio_disparo and i == mitad:
            api({"cmd": "tecla", "k": "s", "ms": 1500}, carpeta)
            print("medio disparo", flush=True)

    pantalla = api({"cmd": "captura", "nombre": f"{a.nombre}-ae"}, carpeta, tope=120)
    rej = rejilla(carpeta)
    (carpeta / "rejilla.json").write_text(json.dumps(rej, indent=1))

    if a.disparo:
        antes = api({"cmd": "sd"}, carpeta)
        api({"cmd": "tecla", "k": "spc", "ms": 1500}, carpeta)
        for _ in range(24):
            time.sleep(5)
            ahora = api({"cmd": "sd"}, carpeta)
            if len(ahora.get("ficheros", [])) > len(antes.get("ficheros", [])):
                break
        (carpeta / "sd.json").write_text(json.dumps(ahora, indent=1))
        api({"cmd": "captura", "nombre": f"{a.nombre}-tras-disparo"}, carpeta, tope=120)

    # cierre de gdb: SIGINT → el guion imprime los contadores y vuelca el objeto de la AE
        # gdb se cierra solo al llegar al tope de visitas al trabajo de imagen; si no llega,
        # se mata por PID (nunca pkill) y el volcado se da por no hecho.
        try:
            proc.wait(timeout=a.espera_gdb)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=30)

    resumen = {"nombre": a.nombre, "sensor": str(sensor), "medida": a.medida,
               "escala": a.escala, "rejilla": rej, "gdb": str(log),
               "volcado": str(volcado), "pantalla": pantalla.get("png")}
    (carpeta / "medida.json").write_text(json.dumps(resumen, indent=1))
    print(json.dumps({k: v for k, v in resumen.items() if k != "rejilla"}, indent=1)[:800])
    return 0


if __name__ == "__main__":
    sys.exit(main())
