#!/usr/bin/env python3
"""Tabla del **criterio 1** de EMU-WBI-100: qué sellado reproduce la cadena de CAM-418 y cuál no.

La cadena es `add_off_factor: 0x13` → `go inact_app(active) by check: 0x1` → `add_off_factor: 0x1d` →
`setting SUS_ERROR`. El criterio pide **4.20 (sello del PC) sí** y **4.11 genuina de la cámara no**, en el
emulador. Este módulo la compone desde los anillos/klogs y dice, celda a celda, si está **MEDIDA** o
**PENDIENTE**, y con qué fichero.

Fuentes, en este orden de preferencia para cada corrida (gana la primera que exista, y celda a celda se
completa lo que falte con la siguiente):

  1. el **anillo crudo** `.bin` (`{u64 t, char txt[0x40]}` tras cabecera `WCUN`, 0x48 B por ranura) — da las
     marcas con su `t` en ns desde el reset del SoC y la ventana que cubre el volcado;
  2. la **klog** del invitado (`[ t] texto`, `t` en segundos) — sirve para las marcas `LIRO` de la reanudación;
  3. los **artefactos versionados** que ya extrajeron marcas de anillos hoy fuera de disco
     (`analysis/emu-wbi-100/tema-53/hitos.csv` y `propias.md`, del tema 53);
  4. la **tabla del informe 55 §4** (`reports/emu-wbi-100/tema-55-despacho.md`), para las corridas del arnés
     cuyo anillo ya no está en disco.

Un `no` sólo cuenta como MEDIDA si la ventana del volcado llega a `ancla + 500 ms` (la ventana del ciclo de
medida del modelo `151`, tema 51 §2); si no, la celda queda PENDIENTE. Es la diferencia entre «no aparece» y
«no llegamos a mirar».

Uso (raíz del repo, con `arnes/` delante de las rutas):

    python3 scripts/wbi/tabla_criterio1.py               # las tres tablas en markdown
    python3 scripts/wbi/tabla_criterio1.py --fuentes     # qué fuente resolvió cada corrida y qué falta
    python3 scripts/wbi/tabla_criterio1.py --json        # celdas con valor, etiqueta y fuente
    python3 scripts/wbi/tabla_criterio1.py --verifica    # 0 criterio cumplido · 1 no cumplido · 3 indeterminado

Sin QEMU y sin tocar la cámara: sólo lee ficheros. Informe: `reports/emu-wbi-100/tema-64-tabla-criterio1.md`.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import re
import struct
import sys
from dataclasses import dataclass, field
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]                 # …/arnes
ANALISIS = "analysis/emu-wbi-100"
INFORME_55 = "reports/emu-wbi-100/tema-55-despacho.md"

MEDIDA, PENDIENTE = "MEDIDA", "PENDIENTE"
UMBRAL_VENTANA = 500.0            # ms tras el ancla: ventana del ciclo de medida del micro (tema 51 §2)
TOLERANCIA = 0.1                  # ms; el informe 55 imprime los deltas con 0,1 ms de resolución

TAM_REG, TEXTO, VIRGEN = 0x48, 0x40, 0xFFFFFFFFFFFFFFFF
M_REGISTRO = re.compile(r"^(?:WCUN|L: |\d+: )")
M_CADENA = re.compile(rb"[\x20-\x7e\t]{4,}")
M_KLOG = re.compile(r"^\[\s*(\d+\.\d+)\]\s?(.*)$")

# Marcas del criterio, con el texto exacto que imprime el invitado.
HITOS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("ACT_ALL", re.compile(r"EV OFF IM_RES_CMP -> ACT_ALL")),
    ("LC", re.compile(r"LC start\.")),
    ("F13", re.compile(r"EV OFF add_off_factor: 0x13\b")),
    ("BY_CHECK", re.compile(r"EV OFF go inact_app\(active\) by check: 0x1\b")),
    ("F1D", re.compile(r"EV OFF add_off_factor: 0x1d\b")),
    ("SUS_ERROR", re.compile(r"EV OFF setting SUS_ERROR")),
)
ORDEN = ("ACT_ALL", "LC", "LC_MINUS_ACT", "F13", "F13_MINUS_LC", "BY_CHECK", "F1D", "SUS_ERROR",
         "VENTANA", "CAMINO", "CADENA")
TIEMPOS = ("ACT_ALL", "LC", "LC_MINUS_ACT", "F13", "F13_MINUS_LC")
BANDERAS = ("BY_CHECK", "F1D", "SUS_ERROR", "CADENA")


# --- lectores -----------------------------------------------------------------

def ciclos_anillo(ruta: Path | str) -> list[list[tuple[int, str]]]:
    """Ciclos del anillo `WCUN` de un `.bin`, en orden cronológico y partidos por el reset del contador `t`."""
    d = Path(ruta).read_bytes()
    if d[:4] != b"WCUN":
        raise ValueError(f"{ruta}: no empieza por WCUN ({d[:4]!r})")
    ini, wpos = struct.unpack_from("<2I", d, 4)
    ranuras: list[tuple[int, int, str]] = []
    for i in range((len(d) - ini) // TAM_REG):
        off = ini + i * TAM_REG
        (t,) = struct.unpack_from("<Q", d, off)
        if t == VIRGEN:                                   # ranura virgen: el anillo no ha llegado
            continue
        txt = d[off + 8: off + 8 + TEXTO].split(b"\0")[0].decode("latin1")
        if not M_REGISTRO.match(txt):                     # basura de una vuelta anterior
            continue
        ranuras.append((i, t, txt))
    viejo = max(0, (wpos - ini) // TAM_REG)               # la más antigua es la que apunta `wpos`
    regs = [(t, txt) for i, t, txt in ranuras if i >= viejo] + \
           [(t, txt) for i, t, txt in ranuras if i < viejo]
    return _parte_ciclos(regs)


def _parte_ciclos(regs: list[tuple[int, str]]) -> list[list[tuple[int, str]]]:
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


def lineas_texto(ruta: Path | str) -> list[str]:
    """Líneas de un volcado de texto: `.txt` tal cual o `.bin` pasado por `strings -n 4` (sin marcas)."""
    ruta = Path(ruta)
    d = ruta.read_bytes()
    if ruta.suffix == ".bin":
        return [m.group(0).decode("latin1") for m in M_CADENA.finditer(d)]
    return d.decode("latin1").splitlines()


def lineas_klog(ruta: Path | str) -> list[tuple[float | None, str]]:
    """`[(t_ms, texto), …]` de una klog (anillo de líneas `[ t] texto`), con `t` en ms o None."""
    out: list[tuple[float | None, str]] = []
    for txt in lineas_texto(ruta):
        m = M_KLOG.match(txt.strip())
        if m:
            out.append((float(m[1]) * 1000.0, m[2]))
        elif M_REGISTRO.match(txt):
            out.append((None, txt))
    return out


def marcas(pares: list[tuple[float | None, str]]) -> dict[str, list[tuple[float | None, str]]]:
    """`{hito: [(t_ms, texto), …]}` de una lista de líneas con o sin marca."""
    return {clave: [(t, txt) for t, txt in pares if pat.search(txt)] for clave, pat in HITOS}


# --- celdas -------------------------------------------------------------------

@dataclass(frozen=True)
class Celda:
    valor: float | bool | str | None
    etiqueta: str                      # MEDIDA | PENDIENTE
    fuente: str                        # de dónde sale (ruta relativa, artefacto o informe)
    nota: str = ""


@dataclass
class Fila:
    id: str
    sello: str
    maquina: str
    celdas: dict[str, Celda] = field(default_factory=dict)
    avisos: list[str] = field(default_factory=list)

    def valor(self, clave: str):
        c = self.celdas.get(clave)
        return None if c is None or c.etiqueta == PENDIENTE else c.valor

    def etiqueta(self, clave: str) -> str:
        c = self.celdas.get(clave)
        return PENDIENTE if c is None else c.etiqueta

    def fuentes(self) -> list[str]:
        vistas: list[str] = []
        for clave in ORDEN:
            f = self.celdas.get(clave)
            if f is not None and f.etiqueta == MEDIDA and f.fuente not in vistas:
                vistas.append(f.fuente)
        return vistas


def _compatible(a, b) -> bool:
    """¿Dicen lo mismo dos fuentes MEDIDAS? `True` convive con una marca de tiempo (es la misma cosa con hora)."""
    if isinstance(a, bool) or isinstance(b, bool):
        if isinstance(a, bool) and isinstance(b, bool):
            return a == b
        return bool(a) and bool(b)                     # presencia + instante de esa presencia
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return abs(float(a) - float(b)) <= TOLERANCIA
    return a == b


def _pon(fila: Fila, clave: str, celda: Celda) -> None:
    """Primera fuente que mide manda; una discrepancia entre dos fuentes MEDIDAS queda como aviso."""
    prev = fila.celdas.get(clave)
    if prev is None or prev.etiqueta == PENDIENTE:
        fila.celdas[clave] = celda
    elif prev.etiqueta == MEDIDA and celda.etiqueta == MEDIDA and not _compatible(prev.valor, celda.valor):
        fila.avisos.append(f"{fila.id}/{clave}: {prev.valor!r} ({prev.fuente}) frente a "
                           f"{celda.valor!r} ({celda.fuente})")


def _prim(hs: dict[str, list[tuple[float | None, str]]], clave: str):
    marcas_ = hs.get(clave) or []
    return marcas_[0] if marcas_ else None


def celdas_de_marcas(pares: list[tuple[float | None, str]], fuente: str,
                     ventana: tuple[float, float] | None) -> dict[str, Celda]:
    """Celdas que se pueden afirmar con unas marcas: tiempos, presencia de la cadena y ventana cubierta."""
    hs = marcas(pares)
    c: dict[str, Celda] = {}

    def tiempo(clave: str, hito: str) -> None:
        m = _prim(hs, hito)
        if m is None or m[0] is None:
            return
        c[clave] = Celda(m[0], MEDIDA, fuente)

    tiempo("ACT_ALL", "ACT_ALL")
    tiempo("LC", "LC")
    tiempo("F13", "F13")
    if "LC" in c and "ACT_ALL" in c:
        c["LC_MINUS_ACT"] = Celda(c["LC"].valor - c["ACT_ALL"].valor, MEDIDA, fuente)
    if "F13" in c and "LC" in c:
        c["F13_MINUS_LC"] = Celda(c["F13"].valor - c["LC"].valor, MEDIDA, fuente)
    if ventana is not None:
        c["VENTANA"] = Celda(ventana, MEDIDA, fuente)

    # Camino de despacho por el orden de las marcas: sirve también cuando el volcado no trae marcas de tiempo.
    i_lc = next((i for i, (_t, txt) in enumerate(pares) if HITOS[1][1].search(txt)), None)
    i_act = next((i for i, (_t, txt) in enumerate(pares) if HITOS[0][1].search(txt)), None)
    if i_lc is not None and i_act is not None:
        c["CAMINO"] = Celda("PM" if i_lc < i_act else "app", MEDIDA, fuente, "por el orden de las marcas")

    # Presencia sin marca de tiempo (anillo volcado a texto): vale como MEDIDA de que ocurrió.
    for clave in ("F13", "BY_CHECK", "F1D", "SUS_ERROR"):
        if clave not in c and _prim(hs, clave) is not None:
            c[clave] = Celda(True, MEDIDA, fuente, "presente; el volcado no trae su marca de tiempo")

    # Un `no` es MEDIDA sólo si la ventana del volcado pasa del ancla + UMBRAL_VENTANA.
    ancla = c["LC"].valor if "LC" in c else c.get("ACT_ALL").valor if "ACT_ALL" in c else None
    faltan = [k for k in ("F13", "BY_CHECK", "F1D", "SUS_ERROR") if k not in c]
    if not faltan:
        return c
    if ancla is not None and ventana is not None and ventana[1] >= ancla + UMBRAL_VENTANA:
        limite = f"ausente en la ventana {ventana[0]:.1f}-{ventana[1]:.1f} ms (ancla {ancla:.1f}+{UMBRAL_VENTANA:.0f})"
        for clave in faltan:
            c[clave] = Celda(False, MEDIDA, fuente, limite)
    else:
        motivo = ("el volcado no trae la marca del final" if ventana is None else
                  f"la ventana acaba en {ventana[1]:.1f} ms y el ancla está en {ancla:.1f}")
        for clave in faltan:
            c[clave] = Celda(None, PENDIENTE, fuente, f"no se puede afirmar la ausencia: {motivo}")
    return c


def celdas_hitos_csv(ruta: Path, clave: str, fuente: str) -> dict[str, Celda]:
    """Celdas desde `hitos.csv` del tema 53 (`captura,ciclo,hito,t_ms,texto`).

    Se reconocen las marcas por el **texto** de la línea y no por la columna `hito` del artefacto (que usa
    nombres propios: `LC start`, `by check`, `add_off_factor`), para no tener dos vocabularios.
    """
    with ruta.open(newline="", encoding="utf-8") as f:
        filas = [fila for fila in csv.DictReader(f) if fila["captura"] == clave]
    if not filas:
        return {}
    pares = [(float(fila["t_ms"]), fila["texto"]) for fila in filas
             if any(pat.search(fila["texto"]) for _k, pat in HITOS)]
    pares.sort(key=lambda p: p[0])
    ventana = None
    prim = [float(f["t_ms"]) for f in filas if f["hito"] == "PRIMERO"]
    ult = [float(f["t_ms"]) for f in filas if f["hito"] == "ULTIMO"]
    if prim and ult:
        ventana = (prim[0], ult[0])
    return celdas_de_marcas(pares, fuente, ventana)


def celdas_propias_md(ruta: Path, clave: str, fuente: str) -> dict[str, Celda]:
    """Celdas desde `propias.md` del tema 53 (anillos de la 4.11 bis y 4.12, con `Kernel Jump`)."""
    for linea in ruta.read_text(encoding="utf-8").splitlines():
        celdas = [c.strip() for c in linea.strip().strip("|").split("|")]
        if len(celdas) < 9 or celdas[0] != clave:
            continue
        _, _regs, kj, lc, _d, act, _app, altos, ven = celdas[:9]
        c: dict[str, Celda] = {}
        t_act, t_lc = numero_es(act), numero_es(lc)
        ventana = None
        if "→" in ven:
            izq, der = ven.split("→")
            ventana = (numero_es(izq), numero_es(der))
        if t_act is not None:
            c["ACT_ALL"] = Celda(t_act, MEDIDA, fuente)
        if t_lc is not None:
            c["LC"] = Celda(t_lc, MEDIDA, fuente)
        if numero_es(kj) is not None:
            c["KERNEL_JUMP"] = Celda(numero_es(kj), MEDIDA, fuente)
        if ventana is not None and ventana[0] is not None:
            pares = [(t, "LC start.") for t in (t_lc,) if t is not None] + \
                    [(t, "EV OFF IM_RES_CMP -> ACT_ALL") for t in (t_act,) if t is not None]
            base = celdas_de_marcas(sorted(pares), fuente, ventana)
            n_altos = int(numero_es(altos) or 0)
            nota = (f"la columna del artefacto cuenta 0x13/0x1d juntos, en la ventana "
                    f"{ventana[0]:.1f}-{ventana[1]:.1f} ms")
            for k in ("F13", "F1D"):
                base[k] = (Celda(False, MEDIDA, fuente, f"{nota}: 0 en la fila") if n_altos == 0
                           else Celda(None, PENDIENTE, fuente, f"{nota}: {n_altos} marcas, sin separar"))
            c.update({k: v for k, v in base.items() if k not in c})
        return c
    return {}


def numero_es(txt: str | None) -> float | None:
    """`3 300,506` / `−1 092,2` / `+36,13` → número (admisión de espacio fino, duro y menos tipográfico)."""
    if txt is None:
        return None
    limpio = (txt.replace("\u2212", "-").replace("\u2013", "-").replace("\u00a0", "")
                 .replace("\u2009", "").replace("\u202f", "").replace(" ", ""))
    m = re.search(r"[-+]?\d+(?:[.,]\d+)?", limpio)
    if not m:
        return None
    return float(m.group(0).replace(",", "."))


def informe_55(ruta: Path = RAIZ / INFORME_55) -> dict[int, dict]:
    """Filas de la tabla del informe 55 §4: `{n: {sello, maquina, camino, lc, lc_act, f13, d13, f1d, sus}}`.

    El informe no da columna de `by check`, pero sí lo afirma en la prosa de la misma sección
    («*Filas 4-5 con la cadena completa de CAM-418 (`0x13`→`by check: 0x1`→`0x1d`→`SUS_ERROR`)*»):
    esas filas llevan `completa=True` y de ahí sale el `by check` como MEDIDA.
    """
    fuera: dict[int, dict] = {}
    dentro = False
    for linea in ruta.read_text(encoding="utf-8").splitlines():
        if linea.startswith("| # | sellado |"):
            dentro = True
            continue
        if not dentro:
            continue
        if not linea.startswith("|"):
            dentro = False
            continue
        celdas = [c.strip().strip("*").strip() for c in linea.strip().strip("|").split("|")]
        if len(celdas) < 9 or not celdas[0].isdigit():
            continue
        _, sello, maquina, camino, lc, lc_act, f13, f1d, sus = celdas[:9]
        if sello == "—":
            continue
        si13, d13 = _si_con_delta(f13)
        fuera[int(celdas[0])] = {
            "sello": sello.split()[0], "maquina": MAQUINAS.get(maquina, maquina),
            "camino": "app" if "app" in camino.lower() else "PM" if "PM" in camino else None,
            "lc": numero_es(lc), "lc_act": numero_es(lc_act),
            "f13": si13, "d13": d13, "f1d": _si(f1d), "sus": _si(sus), "completa": False,
        }
    texto = ruta.read_text(encoding="utf-8")
    for m in re.finditer(r"Filas?\s+(\d+)(?:\s*-\s*(\d+))?[^.]*cadena completa", texto):
        for n in range(int(m[1]), int(m[2] or m[1]) + 1):
            if n in fuera:
                fuera[n]["completa"] = True
    return fuera


MAQUINAS = {"cámara": "camara", "camara": "camara", "arnés": "arnes", "arnes": "arnes"}


def _si(txt: str) -> bool | None:
    t = txt.strip().lower()
    return True if t.startswith("sí") or t.startswith("si") else False if t.startswith("no") else None


def _si_con_delta(txt: str) -> tuple[bool | None, float | None]:
    m = re.search(r"\(([^)]*)\)", txt)
    return _si(txt), (numero_es(m[1]) if m else None)


def celdas_informe(row: dict, fuente: str) -> dict[str, Celda]:
    c: dict[str, Celda] = {}
    if row.get("lc") is not None:
        c["LC"] = Celda(row["lc"], MEDIDA, fuente)
    if row.get("lc") is not None and row.get("lc_act") is not None:
        act = row["lc"] - row["lc_act"]
        c["ACT_ALL"] = Celda(act, MEDIDA, fuente, "derivado de LC y LC−ACT_ALL")
        c["LC_MINUS_ACT"] = Celda(row["lc_act"], MEDIDA, fuente)
    if row.get("camino"):
        c["CAMINO"] = Celda(row["camino"], MEDIDA, fuente)
    if row.get("f13") is not None:
        c["F13"] = Celda(row["f13"], MEDIDA, fuente)
        if row.get("d13") is not None:
            c["F13_MINUS_LC"] = Celda(row["d13"], MEDIDA, fuente)
    for clave, k in (("F1D", "f1d"), ("SUS_ERROR", "sus")):
        if row.get(k) is not None:
            c[clave] = Celda(row[k], MEDIDA, fuente)
    if row.get("completa") and row.get("f13") is not None:
        c["BY_CHECK"] = Celda(True, MEDIDA, fuente, "la prosa de §4 da la cadena por completa")
    return c


# --- registro de corridas -----------------------------------------------------

@dataclass(frozen=True)
class Fuente:
    tipo: str                 # anillo | anillo_txt | klog | hitos_csv | propias_md
    ruta: str                 # relativa a alguna raíz de búsqueda
    clave: str = ""           # fila del artefacto
    ciclo: int = 1


@dataclass(frozen=True)
class Evidencia:
    etiqueta: str
    fuentes: tuple[Fuente, ...]


@dataclass(frozen=True)
class Corrida:
    id: str
    sello: str
    maquina: str
    evidencias: tuple[Evidencia, ...]
    fila_informe: int | None = None
    nota: str = ""


D420 = "analysis/camera-dumps/20261130-420-instalacion/lectura/0001-211628"
D419 = "analysis/camera-dumps/20261130-419-reflash/lectura/0001-203730"
D412 = "analysis/camera-dumps/20261128-412-lista"
D411 = "analysis/camera-dumps/20261128-411-bis"

CORRIDAS: tuple[Corrida, ...] = (
    Corrida("cam-420", "4.20", "camara", (
        Evidencia("anillo de la cámara, ciclo 2", (Fuente("anillo", f"{D420}/bt.bin", ciclo=2),)),
        Evidencia("tema 53, hitos.csv", (Fuente("hitos_csv", f"{ANALISIS}/tema-53/hitos.csv", "4.20 c1"),)),
    ), fila_informe=1, nota="ciclo 2 del anillo = «ciclo 1» de la nomenclatura del informe 55"),
    Corrida("cam-419", "4.19", "camara", (
        Evidencia("anillo de la cámara, ciclo 2", (Fuente("anillo", f"{D419}/bt.bin", ciclo=2),)),
        Evidencia("tema 53, hitos.csv", (Fuente("hitos_csv", f"{ANALISIS}/tema-53/hitos.csv", "4.19 c1"),)),
    ), fila_informe=2, nota="ciclo 2 del anillo = «ciclo 1» de la nomenclatura del informe 55"),
    Corrida("cam-411", "4.11", "camara", (
        Evidencia("anillo de la cámara (4.11 bis, frío MODE#11)",
                  (Fuente("anillo", f"{D411}/bt-encendio.bin"),)),
        Evidencia("tema 53, propias.md", (Fuente("propias_md", f"{ANALISIS}/tema-53/propias.md",
                                                  "4.11 bis, frío MODE#11"),)),
    ), fila_informe=3, nota="la captura del 4.11 es ésta (C-2), no «reanudacion-normal» (que es del 4.09)"),
    Corrida("emu-420", "4.20", "arnes", (
        Evidencia("anillo y klog del arnés ($A6000_COMPLETO/t55/r420e)",
                  (Fuente("anillo", "$A6000_COMPLETO/t55/r420e/bt.bin"),
                   Fuente("klog", "$A6000_COMPLETO/t55/r420e/klog.bin"))),
        Evidencia("anillo y klog del arnés (t54/r420)",
                  (Fuente("anillo", "$A6000_COMPLETO/t54/r420/bt.bin"),
                   Fuente("klog", "$A6000_COMPLETO/t54/r420/klog.bin"))),
        Evidencia("anillo y klog del arnés (t51/r420f)",
                  (Fuente("anillo", "$A6000_COMPLETO/t51/r420f/bt.bin"),
                   Fuente("klog", "$A6000_COMPLETO/t51/r420f/klog.bin"))),
    ), fila_informe=4, nota="corrida del tema 55 (sonda apagada); el árbol no está en este disco"),
    Corrida("emu-411", "4.11", "arnes", (
        Evidencia("anillo y klog del arnés ($A6000_COMPLETO/t55/r411)",
                  (Fuente("anillo", "$A6000_COMPLETO/t55/r411/bt.bin"),
                   Fuente("klog", "$A6000_COMPLETO/t55/r411/klog.bin"))),
        Evidencia("anillo y klog del arnés (t54/r411)",
                  (Fuente("anillo", "$A6000_COMPLETO/t54/r411/bt.bin"),
                   Fuente("klog", "$A6000_COMPLETO/t54/r411/klog.bin"))),
        Evidencia("anillo y klog del arnés (t51/r411)",
                  (Fuente("anillo", "$A6000_COMPLETO/t51/r411/bt.bin"),
                   Fuente("klog", "$A6000_COMPLETO/t51/r411/klog.bin"))),
    ), fila_informe=5, nota="corrida del tema 55 (sonda apagada); el árbol no está en este disco"),
)

# Controles: no son el criterio, pero enseñan que el arnés encadena con cualquier sello y que la cámara
# 4.12 (CFW de la propia cámara) tampoco encadena.
CONTROLES: tuple[Corrida, ...] = (
    Corrida("emu-419a", "4.19", "arnes", (
        Evidencia("anillo del arnés (texto, tema 34)",
                  (Fuente("anillo_txt", f"{ANALISIS}/tema-34/bt.txt"),
                   Fuente("klog", f"{ANALISIS}/tema-34/klog.txt"))),
    ), nota="NAND bt419 de la cámara; anillo en texto: da el orden, no los instantes"),
    Corrida("emu-419b", "4.19", "arnes", (
        Evidencia("anillo del arnés (texto, tema 21)",
                  (Fuente("anillo_txt", f"{ANALISIS}/tema-21/emulador-20261130-419-corregido/bt.txt"),
                   Fuente("klog", f"{ANALISIS}/tema-21/emulador-20261130-419-corregido/klog.txt"))),
    ), nota="NAND bt419 de la cámara; anillo en texto: da el orden, no los instantes"),
    Corrida("cam-412", "4.12", "camara", (
        Evidencia("anillo de la cámara (4.12, frío MODE#11)",
                  (Fuente("anillo", f"{D412}/bt-enc1.bin"),)),
        Evidencia("tema 53, propias.md", (Fuente("propias_md", f"{ANALISIS}/tema-53/propias.md",
                                                 "4.12, frío MODE#11"),)),
    ), nota="control: CFW de la propia cámara, no del PC"),
)

# Klogs del arnés que sí siguen en el repo, para la duración de la reanudación (`entry_resume`).
KLOGS_ARNES: tuple[tuple[str, str, str], ...] = (
    ("tema 21", "4.19", f"{ANALISIS}/tema-21/emulador-20261130-419-corregido/klog.txt"),
    ("tema 31", "4.19", f"{ANALISIS}/tema-31/klog-final.txt"),
    ("tema 34", "4.19", f"{ANALISIS}/tema-34/klog.txt"),
)

# Cámara: lo medido por los temas 52/55 §2 (kl.txt del 4.11 bis, 4.19 y 4.20), que no están en este repo.
CAMARA_RESUME = (("4.20 (PC)", 13.2), ("4.19 (PC)", 13.2), ("4.11 real", 13.0))


def raices() -> list[Path]:
    """Sitios donde buscar rutas relativas: el arnés, el repo y el árbol del emulador, si existe."""
    out = [RAIZ, RAIZ.parent]
    completo = os.environ.get("A6000_COMPLETO")
    if completo:
        out.append(Path(completo))
        out.append(Path(completo) / "arnes")
    return out


def resuelve(ruta: str) -> Path | None:
    """Primera ruta existente entre las raíces; `$VARS` del entorno se expanden."""
    ruta = os.path.expandvars(ruta)
    p = Path(ruta)
    if p.is_absolute():
        return p if p.exists() else None
    for raiz in raices():
        if (raiz / ruta).exists():
            return raiz / ruta
    return None


def etiqueta_fuente(ruta: Path) -> str:
    """Ruta corta y estable para los informes (relativa a `arnes/` o a `$A6000_COMPLETO`)."""
    for raiz, prefijo in ((RAIZ, ""), (RAIZ.parent, "repo:")):
        try:
            return prefijo + str(ruta.relative_to(raiz))
        except ValueError:
            pass
    completo = os.environ.get("A6000_COMPLETO")
    if completo:
        try:
            return "$A6000_COMPLETO/" + str(ruta.relative_to(Path(completo)))
        except ValueError:
            pass
    return str(ruta)


def _celdas_fuente(fuente: Fuente, ruta: Path, ciclo: int) -> tuple[dict[str, Celda], str]:
    et = etiqueta_fuente(ruta)
    if fuente.tipo == "anillo":
        cics = ciclos_anillo(ruta)
        if ciclo > len(cics):
            raise SystemExit(f"{et}: {len(cics)} ciclos y se pide el {ciclo}")
        ciclo_ = cics[ciclo - 1]
        ventana = (ciclo_[0][0] / 1e6, ciclo_[-1][0] / 1e6)
        return celdas_de_marcas([(t / 1e6, txt) for t, txt in ciclo_], et, ventana), et
    if fuente.tipo == "anillo_txt":
        return celdas_de_marcas([(None, ln) for ln in lineas_texto(ruta)], et, None), et
    if fuente.tipo == "klog":
        return celdas_de_marcas(lineas_klog(ruta), et, None), et
    if fuente.tipo == "hitos_csv":
        return celdas_hitos_csv(ruta, fuente.clave, et), et
    if fuente.tipo == "propias_md":
        return celdas_propias_md(ruta, fuente.clave, et), et
    raise ValueError(f"tipo de fuente desconocido: {fuente.tipo}")


def _deriva(fila: Fila) -> None:
    """Celdas derivadas: `LC−ACT_ALL`, `0x13−LC`, camino de despacho y la cadena completa."""
    if fila.etiqueta("LC_MINUS_ACT") == PENDIENTE:
        lc, act = fila.valor("LC"), fila.valor("ACT_ALL")
        if isinstance(lc, float) and isinstance(act, float):
            f = fila.celdas["LC"].fuente
            fila.celdas["LC_MINUS_ACT"] = Celda(lc - act, MEDIDA, f, "derivado")
    if fila.etiqueta("F13_MINUS_LC") == PENDIENTE:
        f13, lc = fila.valor("F13"), fila.valor("LC")
        if isinstance(f13, float) and isinstance(lc, float):
            fila.celdas["F13_MINUS_LC"] = Celda(f13 - lc, MEDIDA, fila.celdas["F13"].fuente, "derivado")
    if fila.etiqueta("CAMINO") == PENDIENTE:
        lc, act = fila.valor("LC"), fila.valor("ACT_ALL")
        if isinstance(lc, float) and isinstance(act, float):
            camino = "PM" if lc < act else "app"
            fila.celdas["CAMINO"] = Celda(camino, MEDIDA, fila.celdas["LC"].fuente,
                                          "derivado del orden de las dos marcas")
    f13 = fila.celdas.get("F13")
    if f13 is None or f13.etiqueta == PENDIENTE:
        fila.celdas["CADENA"] = Celda(None, PENDIENTE, "", "sin 0x13 decidido")
    elif f13.valor is False:
        fila.celdas["CADENA"] = Celda(False, MEDIDA, f13.fuente, "sin 0x13 no hay cadena")
    else:
        resto = [fila.celdas.get(k) for k in ("BY_CHECK", "F1D", "SUS_ERROR")]
        faltan = [k for k, c in zip(("BY_CHECK", "F1D", "SUS_ERROR"), resto)
                  if c is None or c.etiqueta == PENDIENTE]
        if faltan:
            fila.celdas["CADENA"] = Celda(None, PENDIENTE, "", f"pendiente: {', '.join(faltan)}")
        else:
            valor = all(bool(c.valor) for c in resto)
            fuentes = sorted({c.fuente for c in resto if c is not None} | {f13.fuente})
            fila.celdas["CADENA"] = Celda(valor, MEDIDA, ", ".join(fuentes), "las cuatro marcas")


def compone(corrida: Corrida, informe: dict[int, dict] | None = None) -> Fila:
    """Rellena una fila con la primera fuente que mida cada celda; completa lo que falte con el informe 55."""
    fila = Fila(corrida.id, corrida.sello, corrida.maquina)
    for ev in corrida.evidencias:
        disponibles = [(f, p) for f in ev.fuentes if (p := resuelve(f.ruta)) is not None]
        for fuente, ruta in disponibles:
            try:
                celdas, _et = _celdas_fuente(fuente, ruta, fuente.ciclo)
            except (ValueError, struct.error) as exc:      # volcado a medias: no tumba la tabla
                fila.avisos.append(f"{fila.id}/{etiqueta_fuente(ruta)}: {exc}")
                continue
            for clave, celda in celdas.items():
                if clave in ORDEN:
                    _pon(fila, clave, celda)
        if all(fila.etiqueta(k) == MEDIDA for k in ("LC", "ACT_ALL")):
            break                                          # la evidencia de más prioridad ya sirve
    if informe and corrida.fila_informe and corrida.fila_informe in informe:
        fuente = f"informe 55 §4 (fila {corrida.fila_informe})"
        for clave, celda in celdas_informe(informe[corrida.fila_informe], fuente).items():
            _pon(fila, clave, celda)
    _deriva(fila)
    return fila


def filas(corridas: tuple[Corrida, ...] = CORRIDAS) -> list[Fila]:
    inf = informe_55()
    return [compone(c, inf) for c in corridas]


# --- verificación -------------------------------------------------------------

# Lo que dicen las capturas de la cámara y lo que pide el criterio: (sello, máquina) → ¿cadena?
ESPERADO: dict[tuple[str, str], bool] = {
    ("4.20", "camara"): True,
    ("4.19", "camara"): True,
    ("4.11", "camara"): False,
    ("4.20", "arnes"): True,      # mitad ya cumplida
    ("4.11", "arnes"): False,     # la que falla hoy
}
PAREJAS_CRITERIO = (("4.20", "arnes"), ("4.11", "arnes"))


def verifica(lista: list[Fila]) -> tuple[int, list[str]]:
    """(código, líneas): 0 criterio cumplido, 1 no cumplido, 3 indeterminado por celdas PENDIENTES."""
    por_clave = {(f.sello, f.maquina): f for f in lista}
    lineas: list[str] = []
    pendientes = 0
    for (sello, maquina), esperado in ESPERADO.items():
        fila = por_clave.get((sello, maquina))
        if fila is None:
            lineas.append(f"  FALTA   {sello} en {maquina}: la corrida no está en el registro")
            pendientes += 1
            continue
        cadena = fila.valor("CADENA")
        if cadena is None:
            lineas.append(f"  PENDIENTE {sello} en {maquina}: {fila.celdas['CADENA'].nota}")
            pendientes += 1
        elif bool(cadena) == esperado:
            lineas.append(f"  CUMPLE  {sello} en {maquina}: cadena={'sí' if cadena else 'no'} "
                          f"(esperado {'sí' if esperado else 'no'}) — {fila.celdas['CADENA'].fuente}")
        else:
            lineas.append(f"  FALLA   {sello} en {maquina}: cadena={'sí' if cadena else 'no'} "
                          f"(esperado {'sí' if esperado else 'no'}) — {fila.celdas['CADENA'].fuente}")
    mitad = []
    for sello, maquina in PAREJAS_CRITERIO:
        fila = por_clave.get((sello, maquina))
        cadena = None if fila is None else fila.valor("CADENA")
        mitad.append((sello, maquina, cadena))
    ok = all(c is not None and bool(c) == ESPERADO[(s, m)] for s, m, c in mitad)
    if ok:
        veredicto, codigo = "CUMPLIDO", 0
    elif any(c is None for _s, _m, c in mitad):
        veredicto, codigo = "INDETERMINADO (faltan celdas MEDIDAS en el arnés)", 3
    else:
        veredicto, codigo = "NO CUMPLIDO", 1
    lineas.insert(0, f"CRITERIO 1 (4.20 reproduce, 4.11 real no): {veredicto}")
    if pendientes:
        lineas.append(f"  ({pendientes} casilla(s) sin medida: no se cuentan como fallo ni como cumplimiento)")
    return codigo, lineas


# --- render -------------------------------------------------------------------

def _num(v: float | bool | str | None, clave: str) -> str:
    if v is None:
        return "—"
    if isinstance(v, bool):
        return "sí" if v else "no"
    if isinstance(v, str):
        return {"PM": "PM", "app": "app"}.get(v, v)
    if clave == "VENTANA" and isinstance(v, tuple):
        return f"{_num(v[0], '')} → {_num(v[1], '')}"
    miles = f"{abs(v):,.3f}".replace(",", " ").replace(".", ",")
    return ("−" if v < 0 else "") + miles


def _celda_md(c: Celda | None, clave: str) -> str:
    if c is None or c.etiqueta == PENDIENTE:
        return "PENDIENTE"
    return f"{_num(c.valor, clave)} MEDIDA"


def tabla_tiempos(lista: list[Fila], titulo: str = "Tiempos del anillo (ms de invitado)") -> str:
    out = [f"**{titulo}**", "",
           "| # | sello | máquina | ACT_ALL | LC start. | LC − ACT_ALL | 0x13 | 0x13 − LC | ventana del volcado |",
           "|---|---|---|---|---|---|---|---|---|"]
    for i, f in enumerate(lista, 1):
        celdas = [_celda_md(f.celdas.get(k), k) for k in
                  ("ACT_ALL", "LC", "LC_MINUS_ACT", "F13", "F13_MINUS_LC", "VENTANA")]
        out.append(f"| {i} | {f.sello} | {f.maquina} | " + " | ".join(celdas) + " |")
    return "\n".join(out)


def tabla_cadena(lista: list[Fila], titulo: str = "Cadena de CAM-418 y camino de despacho") -> str:
    out = [f"**{titulo}**", "",
           "| # | sello | máquina | camino del despacho de la fila 0x41 | 0x13 | by check 0x1 | 0x1d | "
           "SUS_ERROR | cadena | ¿lo esperado? |",
           "|---|---|---|---|---|---|---|---|---|---|"]
    for i, f in enumerate(lista, 1):
        camino = f.celdas.get("CAMINO")
        cam = "PENDIENTE" if camino is None or camino.etiqueta == PENDIENTE else \
            ("reanudación de PM" if camino.valor == "PM" else "activación de la app") + " MEDIDA"
        celdas = [_celda_md(f.celdas.get(k), k) for k in ("F13", "BY_CHECK", "F1D", "SUS_ERROR")]
        cadena = f.celdas.get("CADENA")
        esperado = ESPERADO.get((f.sello, f.maquina))
        if cadena is None or cadena.etiqueta == PENDIENTE or esperado is None:
            juicio = "—"
        else:
            juicio = "sí" if bool(cadena.valor) == esperado else "**NO**"
        out.append(f"| {i} | {f.sello} | {f.maquina} | {cam} | " + " | ".join(celdas) +
                   f" | {_celda_md(cadena, 'CADENA')} | {juicio} |")
    return "\n".join(out)


def tabla_fuentes(lista: list[Fila], corridas: tuple[Corrida, ...]) -> str:
    out = ["**Fuente de cada corrida** (la primera que mide manda; lo que falte se completa con la siguiente)", "",
           "| corrida | sello | máquina | fuentes usadas | evidencias ausentes | avisos |",
           "|---|---|---|---|---|---|"]
    for f, c in zip(lista, corridas):
        ausentes = []
        for ev in c.evidencias:
            for fuente in ev.fuentes:
                if resuelve(fuente.ruta) is None:
                    ausentes.append(f"`{os.path.expandvars(fuente.ruta)}`")
        out.append(f"| {f.id} | {f.sello} | {f.maquina} | {', '.join(f'`{x}`' for x in f.fuentes()) or '—'} | "
                   f"{', '.join(ausentes) or '—'} | {'; '.join(f.avisos) or '—'} |")
    return "\n".join(out)


def reanudaciones() -> list[tuple[str, str, float, float, str]]:
    """`entry_resume` → `liro resume complete` de las klogs del arnés que siguen en el repo (ms)."""
    out = []
    for nombre, sello, ruta in KLOGS_ARNES:
        p = resuelve(ruta)
        if p is None:
            continue
        t_ini = t_fin = None
        for t, txt in lineas_klog(p):
            if t is None:
                continue
            if "entry_resume:43541078" in txt and t_ini is None:
                t_ini = t
            elif "liro resume complete" in txt and t_ini is not None and t_fin is None:
                t_fin = t
        if t_ini is not None and t_fin is not None:
            out.append((nombre, sello, t_ini, t_fin, etiqueta_fuente(p)))
    return out


def tabla_reanudaciones() -> str:
    filas_ = reanudaciones()
    out = ["**Duración de la reanudación** (`entry_resume` → `liro resume complete`)", "",
           "| de dónde | sello | entrada (ms) | fin (ms) | duración (ms) | fuente |",
           "|---|---|---|---|---|---|"]
    for nombre, sello, a, b, ruta in filas_:
        out.append(f"| {nombre} | {sello} | {_num(a, '')} | {_num(b, '')} | **{_num(b - a, '')}** | `{ruta}` |")
    for sello, ms in CAMARA_RESUME:
        out.append(f"| cámara | {sello} | — | — | **{f'{ms:.1f}'.replace('.', ',')}** (informe 55 §2) | "
                   "PENDIENTE: falta su `kl.txt` |")
    return "\n".join(out)


def diagnostico(lista: list[Fila]) -> str:
    """Las tres cifras que explican el veredicto, sacadas de las propias celdas."""
    por_clave = {(f.sello, f.maquina): f for f in lista}
    out = ["**Diagnóstico del veredicto**", ""]
    cam, emu420, emu411 = por_clave.get(("4.20", "camara")), por_clave.get(("4.20", "arnes")), \
        por_clave.get(("4.11", "arnes"))
    for etiqueta, fila in (("cámara 4.20", cam), ("arnés 4.20", emu420), ("arnés 4.11", emu411)):
        if fila is None:
            continue
        camino = fila.celdas.get("CAMINO")
        d13 = fila.celdas.get("F13_MINUS_LC")
        lc_act = fila.celdas.get("LC_MINUS_ACT")
        out.append(f"* {etiqueta}: despacho "
                   f"{('por ' + ('PM' if camino.valor == 'PM' else 'activación de app')) if camino else 'PENDIENTE'}"
                   f"; LC − ACT_ALL = {_num(lc_act.valor if lc_act else None, 'x') if lc_act and lc_act.etiqueta == MEDIDA else 'PENDIENTE'} ms"
                   f"; 0x13 − LC = {_num(d13.valor, 'x') if d13 and d13.etiqueta == MEDIDA else 'PENDIENTE'} ms")
    out += ["",
            "La cadena la decide la **fase del LC** y la **ventana** que abre la reanudación, no el sellado: la "
            "reanudación es `RMEM#0` en la cámara con 4.11 y con 4.19 (MEDIDO en "
            "`analysis/emu-wbi-100/tema-08/diff-camara-411-vs-419.txt`) y el tema 51 §1 lo mide igual en la 4.20, "
            "así que el sub-micro arranca sin medida en las tres y el estado sellado no aporta nada distinto "
            "(temas 51 §1-§2 y 52 §2.3). Mientras el arnés abra la ventana durante la reanudación, **cualquier** "
            "WBI fiel reproduce la cadena."]
    rean = reanudaciones()
    if rean:
        out += ["", "Reanudación medida en el arnés (klogs del repo): "
                    f"{', '.join(f'{_num(b - a, chr(39))} ms ({nombre})' for nombre, _s, a, b, _r in rean)}; "
                    "la cámara hace 13,0-13,2 ms con las tres WBIs (informe 55 §2)."]
    return "\n".join(out)


def markdown(lista: list[Fila] | None = None, control: list[Fila] | None = None) -> str:
    lista = filas() if lista is None else lista
    control = filas(CONTROLES) if control is None else control
    bloques = [tabla_tiempos(lista), tabla_cadena(lista), diagnostico(lista),
               tabla_reanudaciones(),
               tabla_cadena(control, "Controles (no son el criterio)"),
               tabla_fuentes(lista + control, CORRIDAS + CONTROLES)]
    return "\n\n".join(bloques)


def a_json(lista: list[Fila], control: list[Fila]) -> str:
    def fila(f: Fila) -> dict:
        return {"id": f.id, "sello": f.sello, "maquina": f.maquina, "avisos": f.avisos,
                "celdas": {k: {"valor": (list(c.valor) if isinstance(c.valor, tuple) else c.valor),
                               "etiqueta": c.etiqueta, "fuente": c.fuente, "nota": c.nota}
                           for k, c in sorted(f.celdas.items()) if k in ORDEN}}
    return json.dumps({"criterio1": [fila(f) for f in lista], "controles": [fila(f) for f in control]},
                      indent=1, ensure_ascii=False)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Tabla del criterio 1 de EMU-WBI-100 (sin QEMU)")
    ap.add_argument("--fuentes", action="store_true", help="qué fuente resolvió cada corrida y qué falta")
    ap.add_argument("--reanudaciones", action="store_true", help="duración de la reanudación en las klogs del repo")
    ap.add_argument("--json", action="store_true", help="celdas con valor, etiqueta y fuente")
    ap.add_argument("--verifica", action="store_true", help="veredicto del criterio; 0 sí, 1 no, 3 indeterminado")
    ap.add_argument("--escribe", metavar="RUTA", help="escribe el markdown completo en RUTA")
    x = ap.parse_args(argv)
    lista, control = filas(), filas(CONTROLES)
    if x.verifica:
        codigo, lineas = verifica(lista)
        print("\n".join(lineas + ["", diagnostico(lista)]))
        return codigo
    if x.fuentes:
        print(tabla_fuentes(lista + control, CORRIDAS + CONTROLES))
        return 0
    if x.reanudaciones:
        print(tabla_reanudaciones())
        return 0
    if x.json:
        print(a_json(lista, control))
        return 0
    texto = markdown(lista, control)
    if x.escribe:
        Path(x.escribe).write_text(texto + "\n", encoding="utf-8")
    print(texto)
    return 0


if __name__ == "__main__":
    sys.exit(main())
