"""cadena_icono_modo.py [--json] — ¿toca el CFW la cadena que pinta la letra de modo (A/P/S/M) y lee el dial?

Compara, byte a byte, los ficheros de `/usr` que instala el CFW con los de fábrica de los que salen
(`firmware/extracted/fw321`), y comprueba que **ningún byte** cambia dentro de los tramos que la
ingeniería inversa tiene medidos para esa cadena.  Los desplazamientos son los del fichero de fábrica,
que es también el del CFW: los parches **añaden** segmentos al final (relocalizaciones, cuevas y
recursos), nunca desplazan el código.

Tramos protegidos (todos medidos; ver `docs/gui/g22-avcam-puente.md` §5.31, `docs/gui/g22-dial-fn-rueda.md`
§2 y `scripts/gui/rueda_film.py`):

  viewUnified2.so  0x18e454  `WrapperSettingUtil::getExposureMode`: modo (dial) → icono 0x15/0x17/0x16/0x18
                   0x19f004  `getRecViewFromDial`: devuelve `this+0x714`, la posición del dial
                   0x13889a, 0x13dc56  `str r3,[vista,#0x230]`: el modo que recibe la vista
                   0x14068c  llamada a `setInitForRec` (la que fija la letra al abrir la vista)
  libObj.so        0x805804  `InfraInput::GetEventStatus` (estado en crudo del dial, `[entrada+0x14]`)
                   0x112040  `InputService::callback_mode_dial` (publica `Event(0x15070050)`)
                   0x113280  `setModeDialKeyInh`
                   0x1133e0  `InputService::setPhysicalKeyInh`
                   0x114180… `getInputEventStatus`: compara con `0x113d60` y avisa

Lo que **sí** parchea el CFW en esa zona se declara aparte (`SITIOS_CFW`), para que quede claro que se
sabe: `viewUnified2+0x13f626` (`ViewStlrec`, selección del nodo de la rueda; G101/`rueda_film.py`), que
no escribe el modo de la vista.

Uso:
    python3 scripts/emu_pruebas/cadena_icono_modo.py            # tabla y código de salida 0/1
    python3 scripts/emu_pruebas/cadena_icono_modo.py --json
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
FABRICA = RAIZ / "firmware/extracted/fw321/firmware.tar_unpacked/0700_part_image/dev/nflasha15_unpacked_unpacked/lib"
CFW = RAIZ / "build/cfw434/stage/files/lib"

# (fichero, desde, hasta, qué es). `hasta` es inclusivo.
TRAMOS = (
    ("viewUnified2.so", 0x18E454, 0x18E870, "getExposureMode: modo → icono"),
    ("viewUnified2.so", 0x19F004, 0x19F0F0, "getRecViewFromDial: posición del dial (this+0x714)"),
    ("viewUnified2.so", 0x138890, 0x1388A8, "str r3,[vista,#0x230] (modo de la vista)"),
    ("viewUnified2.so", 0x13DC50, 0x13DC60, "str r3,[vista,#0x230] (segundo sitio)"),
    ("viewUnified2.so", 0x140680, 0x1406A0, "llamada a setInitForRec"),
    ("libObj.so", 0x805804, 0x8058C0, "InfraInput::GetEventStatus: estado en crudo del dial"),
    ("libObj.so", 0x112040, 0x112090, "InputService::callback_mode_dial"),
    ("libObj.so", 0x113280, 0x113360, "setModeDialKeyInh"),
    ("libObj.so", 0x1133E0, 0x113410, "InputService::setPhysicalKeyInh"),
    ("libObj.so", 0x114180, 0x114200, "getInputEventStatus: comparación y aviso"),
)

# Parches del CFW que sí caen en las vistas que pintan el modo (declarados, no un hallazgo).
SITIOS_CFW = (
    ("viewUnified2.so", 0x13F626, "ViewStlrec: nodo de la rueda (G101, rueda_film.py) — no escribe el modo"),
    ("viewUnified2.so", 0x3621BE, "ViewMovieRecPatch: nodo de la rueda (G101)"),
    ("viewUnified7.so", 0x21024, "ViewTriDial: nodo de la rueda (G101)"),
)


def tramos_distintos(a: bytes, b: bytes) -> list[tuple[int, int]]:
    """Tramos contiguos (inicio, fin inclusivo) en los que dos buffers difieren.

    El CFW **añade** segmentos al final del ELF (relocalizaciones reubicadas, cuevas y recursos), así
    que su fichero es más largo: solo se comparan los primeros `min(len)` bytes, que son el código de
    fábrica.  Todo lo que va más allá es añadido y no puede mover el código (los parches no reescriben
    la tabla de segmentos de código, la amplían al final).
    """
    n = min(len(a), len(b))
    a, b = a[:n], b[:n]
    fuera, ini, previo = [], None, None
    for i in range(n):
        if a[i] != b[i]:
            if ini is None:
                ini = i
            elif i - previo > 16:      # 16 B de holgura: un parche son unos pocos bytes seguidos
                fuera.append((ini, previo))
                ini = i
            previo = i
    if ini is not None:
        fuera.append((ini, previo))
    return fuera


def compara(fabrica: Path = FABRICA, cfw: Path = CFW) -> dict:
    """Devuelve {'tramos': [...], 'protegidos': [...], 'ok': bool}. Lanza FileNotFoundError si falta un fichero."""
    salida = {"fabrica": str(fabrica), "cfw": str(cfw), "ficheros": {}, "protegidos": [], "ok": True}
    for fichero in sorted({t[0] for t in TRAMOS}):
        a = (fabrica / fichero).read_bytes()
        b = (cfw / fichero).read_bytes()
        distintos = tramos_distintos(a, b)
        salida["ficheros"][fichero] = {
            "bytes_distintos": sum(1 for x, y in zip(a, b) if x != y),
            "tramos": [[x, y] for x, y in distintos],
        }
        for _, desde, hasta, que in (t for t in TRAMOS if t[0] == fichero):
            dentro = [(x, y) for x, y in distintos if x <= hasta and y >= desde]
            salida["protegidos"].append({
                "fichero": fichero, "desde": f"0x{desde:x}", "hasta": f"0x{hasta:x}", "que": que,
                "toca": [[f"0x{x:x}", f"0x{y:x}"] for x, y in dentro],
            })
            if dentro:
                salida["ok"] = False
    return salida


def main() -> int:
    try:
        r = compara()
    except FileNotFoundError as e:
        print(f"falta un fichero: {e}", file=sys.stderr)
        return 2
    if "--json" in sys.argv:
        print(json.dumps(r, indent=1, ensure_ascii=False))
        return 0 if r["ok"] else 1
    for fichero, d in r["ficheros"].items():
        print(f"{fichero}: {d['bytes_distintos']} bytes distintos en {len(d['tramos'])} tramos")
    print("\ntramos protegidos de la cadena del icono de modo:")
    for p in r["protegidos"]:
        estado = "TOCADO " + str(p["toca"]) if p["toca"] else "intacto"
        print(f"  {p['fichero']:16s} {p['desde']}–{p['hasta']}  {estado:24s} {p['que']}")
    print("\nparches del CFW dentro de esas vistas (declarados):")
    for fichero, off, que in SITIOS_CFW:
        print(f"  {fichero:16s} 0x{off:x}  {que}")
    print(f"\n{'OK: el CFW no toca la cadena del icono de modo' if r['ok'] else 'FALLO: el CFW toca la cadena del icono de modo'}")
    return 0 if r["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
