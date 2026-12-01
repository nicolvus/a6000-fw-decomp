#!/usr/bin/env python3
"""Extrae las marcas `t` (u64, ns desde el reset del SoC) de los hitos del anillo `boottime`.

Evidencia del tema 53 de EMU-WBI-100 (`reports/emu-wbi-100/tema-53-ventana-411.md`). El registro
del anillo es `{u64 t, char txt[0x40]}` (0x48 B) tras una cabecera de 0x18 B
`{u32 "WCUN", ini, wpos, fin, texto, cuenta}`; el `.txt` que reparte el repo sale de `strings -n 4`
y **pierde la marca**, así que la ventana temporal sólo se puede medir sobre el `.bin`.
`scripts/wbi/diff_boottime.py` ya lee el `.bin`, pero también pasa por `strings` (y no ordena por
`t`); por eso aquí se recorre el anillo ranura a ranura. Sólo lectura de ficheros ya volcados: sin
cámara, sin SWD, sin QEMU.

Uso (raíz del repo):

    .venv/bin/python analysis/emu-wbi-100/tema-53/extrae_hitos.py             # hitos, tabla markdown
    .venv/bin/python analysis/emu-wbi-100/tema-53/extrae_hitos.py --propias   # los anillos de la propia cámara
    .venv/bin/python analysis/emu-wbi-100/tema-53/extrae_hitos.py --modelos   # predicción en la 4.11
    .venv/bin/python analysis/emu-wbi-100/tema-53/extrae_hitos.py --csv       # hitos en CSV
"""
from __future__ import annotations

import re
import struct
import sys
from pathlib import Path

TAM_REG = 0x48          # 8 B de marca + 0x40 de texto
TEXTO = 0x40
VIRGEN = 0xFFFFFFFFFFFFFFFF
# Forma de una línea del registro; las ranuras viejas de un anillo que ha dado la vuelta llevan basura
# (u64 que parecen marcas de siglos) y hay que descartarlas antes de partir por ciclos.
LINEA = re.compile(r"^(?:WCUN|L: |\d+: )")

# Hitos que pide el tema, con el patrón con el que los escribe el invitado (núcleo, id y B/E/M incluidos).
HITOS: tuple[tuple[str, str], ...] = (
    ("Kernel Jump", r"^L: Kernel Jump"),
    ("ACT_ALL", r"EV OFF IM_RES_CMP -> ACT_ALL"),
    ("LC start", r"LC start\."),
    ("APP_ON", r"EV OFF ON_CMP -> APP_ON"),
    ("by check", r"EV OFF go inact_app\(active\) by check"),
    ("add_off_factor", r"EV OFF add_off_factor: 0x[0-9a-f]+"),
    ("SUS_ERROR", r"EV OFF setting SUS_ERROR"),
)

# Las tres capturas, con el nombre de ciclo que usa el informe (el contador `t` se reinicia en cada reset).
CAPTURAS: tuple[tuple[str, str, int], ...] = (
    ("4.11", "analysis/camera-dumps/20261128-reanudacion-normal/bt-0.bin", 1),
    ("4.19 c1", "analysis/camera-dumps/20261130-419-reflash/lectura/0001-203730/bt.bin", 2),
    ("4.19 c2", "analysis/camera-dumps/20261130-419-reflash/lectura/0001-203730/bt.bin", 3),
    ("4.20 c1", "analysis/camera-dumps/20261130-420-instalacion/lectura/0001-211628/bt.bin", 2),
    ("4.20 c2", "analysis/camera-dumps/20261130-420-instalacion/lectura/0001-211628/bt.bin", 3),
)


# Los anillos de la propia cámara con el CFW (4.11 bis y 4.12): aquí `LC start.` sí está, y sirve de patrón
# nativo para predecir dónde caería en cualquier otra sesión del mismo invitado.
CAPTURAS_PROPIAS: tuple[tuple[str, str, int], ...] = (
    ("4.11 bis, frío MODE#11", "analysis/camera-dumps/20261128-411-bis/bt-encendio.bin", 1),
    ("4.11 bis, frío MODE#11 (2)", "analysis/camera-dumps/20261128-411-bis/bt-bateria.bin", 1),
    ("4.11 bis, caliente MODE#2", "analysis/camera-dumps/20261128-411-bis/bt-caliente1.bin", 2),
    ("4.11 bis, caliente MODE#2 (2)", "analysis/camera-dumps/20261128-411-bis/bt-video.bin", 2),
    ("4.12, frío MODE#11", "analysis/camera-dumps/20261128-412-lista/bt-enc1.bin", 1),
)


def registros(ruta: Path | str) -> tuple[dict[str, int], list[tuple[int, str]]]:
    """`(cabecera, [(t_ns, texto), …])` del anillo, en orden cronológico (rotado por `wpos`)."""
    ruta = Path(ruta)
    d = ruta.read_bytes()
    if d[:4] != b"WCUN":
        raise ValueError(f"{ruta}: no empieza por WCUN ({d[:4]!r})")
    ini, wpos, fin, texto, cuenta = struct.unpack_from("<5I", d, 4)
    hdr = {"ini": ini, "wpos": wpos, "fin": fin, "texto": texto, "cuenta": cuenta}
    ranuras: list[tuple[int, int, str]] = []
    for i in range((len(d) - ini) // TAM_REG):
        off = ini + i * TAM_REG
        (t,) = struct.unpack_from("<Q", d, off)
        if t == VIRGEN:                      # ranura virgen: el anillo no ha llegado
            continue
        txt = d[off + 8: off + 8 + TEXTO].split(b"\0")[0].decode("latin1")
        if not LINEA.match(txt):             # basura de una vuelta anterior
            continue
        ranuras.append((i, t, txt))
    viejo = max(0, (wpos - ini) // TAM_REG)  # la entrada más antigua es la que apunta `wpos`
    return hdr, [(t, txt) for i, t, txt in ranuras if i >= viejo] + \
                [(t, txt) for i, t, txt in ranuras if i < viejo]


def ciclos(regs: list[tuple[int, str]]) -> list[list[tuple[int, str]]]:
    """Parte el anillo por los reinicios del contador (`t` retrocede)."""
    salida: list[list[tuple[int, str]]] = []
    actual: list[tuple[int, str]] = []
    for reg in regs:
        if actual and reg[0] < actual[-1][0]:
            salida.append(actual)
            actual = []
        actual.append(reg)
    if actual:
        salida.append(actual)
    return salida


def hitos(ciclo: list[tuple[int, str]]) -> dict[str, list[tuple[int, str]]]:
    """`{nombre: [(t_ns, texto), …]}` de un ciclo, en el orden de `HITOS`."""
    return {nombre: [(t, txt) for t, txt in ciclo if re.search(pat, txt)] for nombre, pat in HITOS}


def ms(t_ns: int) -> float:
    return t_ns / 1e6


def tabla() -> str:
    """Tabla markdown por captura: `t` de cada hito y del último registro."""
    filas = []
    for nombre, ruta, n in CAPTURAS:
        _hdr, regs = registros(Path(ruta))
        cics = ciclos(regs)
        if n > len(cics):
            raise SystemExit(f"{nombre}: {ruta} sólo tiene {len(cics)} ciclos")
        ciclo = cics[n - 1]
        hs = hitos(ciclo)
        celdas = []
        for clave, _pat in HITOS:
            marcas = hs[clave]
            celdas.append("—" if not marcas else " / ".join(f"{ms(t):.3f}" for t, _x in marcas))
        celdas.append(f"{ms(ciclo[0][0]):.3f} → {ms(ciclo[-1][0]):.3f}")
        filas.append((nombre, len(ciclo), celdas))
    cab = "| captura | regs | " + " | ".join(n for n, _p in HITOS) + " | ventana del ciclo (ms) |"
    out = [cab, "|" + "---|" * (len(HITOS) + 3)]
    for nombre, n, celdas in filas:
        out.append(f"| {nombre} | {n} | " + " | ".join(celdas) + " |")
    return "\n".join(out)


def tabla_propia() -> str:
    """Tabla de los anillos de la propia cámara: `LC start.` va **antes** de `ACT_ALL`."""
    out = ["| anillo de la cámara | regs | Kernel Jump | LC start | LC − Kernel Jump | ACT_ALL | APP_ON | 0x13/0x1d | ventana (ms) |",
           "|---|---|---|---|---|---|---|---|---|"]
    for nombre, ruta, n in CAPTURAS_PROPIAS:
        _hdr, regs = registros(Path(ruta))
        ciclo = ciclos(regs)[n - 1]
        hs = hitos(ciclo)
        kj = ms(hs["Kernel Jump"][0][0])
        lc = ms(hs["LC start"][0][0])
        act = ms(hs["ACT_ALL"][0][0]) if hs["ACT_ALL"] else float("nan")
        app = ms(hs["APP_ON"][0][0]) if hs["APP_ON"] else float("nan")
        altos = sum(1 for _t, x in hs["add_off_factor"] if "0x13" in x or "0x1d" in x)
        out.append(f"| {nombre} | {len(ciclo)} | {kj:.3f} | {lc:.3f} | +{lc - kj:.3f} | {act:.3f} | "
                   f"{app:.3f} | {altos} | {ms(ciclo[0][0]):.1f} → {ms(ciclo[-1][0]):.1f} |")
    return "\n".join(out)


def modelo_nativo() -> tuple[float, float]:
    """`LC start.` previsto en la captura por el desfase nativo de la propia 4.11 en MODE#11."""
    desfases = []
    for nombre, ruta, n in CAPTURAS_PROPIAS:
        _hdr, regs = registros(Path(ruta))
        hs = hitos(ciclos(regs)[n - 1])
        if nombre.startswith("4.11 bis") and "MODE#11" in hs["Kernel Jump"][0][1]:
            desfases.append(ms(hs["LC start"][0][0]) - ms(hs["Kernel Jump"][0][0]))
    _hdr, regs = registros(Path(CAPTURAS[0][1]))
    kj = ms(hitos(ciclos(regs)[CAPTURAS[0][2] - 1])["Kernel Jump"][0][0])
    return kj + min(desfases), kj + max(desfases)


def fallos() -> list[tuple[str, list[tuple[int, str]]]]:
    """Ciclos que sí entran en la fase LC (4.19 y 4.20, los sellados en el PC)."""
    salida = []
    for nombre, ruta, n in CAPTURAS:
        if not nombre.startswith(("4.19", "4.20")):
            continue
        _hdr, regs = registros(Path(ruta))
        salida.append((nombre, ciclos(regs)[n - 1]))
    return salida


def _uno(hs: dict[str, list[tuple[int, str]]], clave: str) -> float:
    marcas = hs[clave]
    if len(marcas) != 1:
        raise SystemExit(f"{clave}: {len(marcas)} marcas (se esperaba 1)")
    return ms(marcas[0][0])


def modelos() -> list[tuple[str, float, float]]:
    """Dónde caería `LC start.` en la 4.11 con el desfase de la 4.19/4.20: (modelo, mínimo, máximo) en ms.

    Tres anclajes, porque la fase de activación de la 4.11 es 5,5-6,2 veces más larga: desfase
    absoluto desde `ACT_ALL`, desfase desde `APP_ON` (la LC entra 39-41 ms antes de cerrar) y
    posición relativa dentro de la fase `ACT_ALL -> APP_ON`.
    """
    ref = []
    for nombre, ciclo in fallos():
        hs = hitos(ciclo)
        act, app, lc = _uno(hs, "ACT_ALL"), _uno(hs, "APP_ON"), _uno(hs, "LC start")
        ref.append((nombre, act, app, lc))
    _hdr, regs = registros(Path(CAPTURAS[0][1]))
    hs411 = hitos(ciclos(regs)[CAPTURAS[0][2] - 1])
    act11, app11 = _uno(hs411, "ACT_ALL"), _uno(hs411, "APP_ON")
    desde_act = [lc - act for _n, act, _ap, lc in ref]
    desde_app = [lc - app for _n, _a, app, lc in ref]
    frac = [(lc - act) / (app - act) for _n, act, app, lc in ref]
    return [
        ("desfase desde ACT_ALL", act11 + min(desde_act), act11 + max(desde_act)),
        ("desfase desde APP_ON", app11 + min(desde_app), app11 + max(desde_app)),
        ("fracción de la fase", act11 + min(frac) * (app11 - act11), act11 + max(frac) * (app11 - act11)),
    ]


def ventana_411() -> tuple[float, float]:
    """`(primer, último)` registro del anillo de la 4.11, en ms: la ventana que de verdad cubre la captura."""
    _hdr, regs = registros(Path(CAPTURAS[0][1]))
    ciclo = ciclos(regs)[CAPTURAS[0][2] - 1]
    return ms(ciclo[0][0]), ms(ciclo[-1][0])


def tabla_modelos() -> str:
    """Predicción de `LC start.` en la captura con cada anclaje y margen hasta el último registro."""
    _ini, fin = ventana_411()
    nat = modelo_nativo()
    out = ["| anclaje | LC start. previsto (ms) | margen hasta el final (ms) | ¿dentro? |",
           "|---|---|---|---|",
           (f"| desfase nativo de la cámara (Kernel Jump) | {nat[0]:.3f} … {nat[1]:.3f} | "
            f"{fin - nat[1]:.3f} | {'sí' if nat[1] < fin else 'NO'} |")]
    for nombre, lo, hi in modelos():
        out.append(f"| {nombre} | {lo:.3f} … {hi:.3f} | {fin - hi:.3f} | "
                   f"{'sí' if hi < fin else 'NO'} |")
    return "\n".join(out)


def csv() -> str:
    out = ["captura,ciclo,hito,t_ms,texto"]
    for nombre, ruta, n in CAPTURAS:
        _hdr, regs = registros(Path(ruta))
        ciclo = ciclos(regs)[n - 1]
        for clave, marcas in hitos(ciclo).items():
            for t, txt in marcas:
                out.append(f"{nombre},{n},{clave},{ms(t):.3f},\"{txt.strip()}\"")
        out.append(f"{nombre},{n},ULTIMO,{ms(ciclo[-1][0]):.3f},\"{ciclo[-1][1].strip()}\"")
        out.append(f"{nombre},{n},PRIMERO,{ms(ciclo[0][0]):.3f},\"{ciclo[0][1].strip()}\"")
    return "\n".join(out)


if __name__ == "__main__":
    if "--modelos" in sys.argv[1:]:
        print(tabla_modelos())
    elif "--propias" in sys.argv[1:]:
        print(tabla_propia())
    else:
        print(csv() if "--csv" in sys.argv[1:] else tabla())
