#!/usr/bin/env python3
"""Diff del registro de arranque: boottime (`0x834C0000`) y klog (`0x834E0000`) de la cámara contra el emulador.

Los dos registros son anillos de `0x20000` B en DDR que la cámara conserva al reanudar la WBI (no van dentro de la
instantánea). La cámara se lee por SWD y se guarda como `.bin` + `strings -n 4` (`scripts/cam/estado_camara.sh`);
aquí se lee igual del emulador por el monitor de QEMU (`pmemsave`), así que las dos partes salen con el mismo
formato de línea y se pueden comparar una a una.

Uso (raíz del repo):
  diff_boottime.py volcar SALIDA [--socket MON.sock | --sesion CARPETA]   # bt.bin/bt.txt/klog.bin/klog.txt
  diff_boottime.py comparar A B [-o INFORME.md] [--json] [--todas] [--ventana N] [--nucleo]

A y B son un fichero (`.bin`, o el `.txt` que sale de `strings`) o una carpeta con los volcados; en ese caso se
comparan los dos registros que encuentre. La comparación normaliza lo que cambia entre arranques y no debe contar
(marca de tiempo, PID/TID, direcciones de heap y prefijo de núcleo) y clasifica cada línea (`EV OFF`, `PIN_NOTIFY`,
`MediaMount`, `ACT_ALL`, `APP_ON`, `SUS_ERROR`, `LOADER`, `MODULO`, `OBJETO`, `LAYOUT`, `KERNEL`…). El diff fino se
hace sobre los hitos (las líneas con significado), no sobre el ruido de objetos y módulos, que depende del orden en
que el planificador arranca los hilos. Salida: primera divergencia con su contexto, tabla alineada de los dos lados
y lista de divergencias. Código de salida: 0 si las secuencias de hitos coinciden, 1 si divergen.
"""
from __future__ import annotations

import argparse
import difflib
import json
import re
import socket
import sys
from dataclasses import dataclass, field
from pathlib import Path

BT_PA = 0x834C0000
KLOG_PA = 0x834E0000
TAM = 0x20000

# --- lectura de los volcados ------------------------------------------------

M_TEXTO = re.compile(rb"[\x20-\x7e\t]{4,}")


def cadenas(datos: bytes) -> list[str]:
    """Cadenas imprimibles de >= 4 B, igual que `strings -n 4` (lo que hacen los volcados de la cámara)."""
    return [m.group(0).decode("latin1") for m in M_TEXTO.finditer(datos)]


def lee(ruta: Path) -> list[str]:
    """Líneas de un volcado: `.bin` (anillo crudo) o `.txt` (ya pasado por `strings`)."""
    datos = ruta.read_bytes()
    if ruta.suffix == ".bin":
        return cadenas(datos)
    return datos.decode("latin1").splitlines()


# --- clasificación y normalización -----------------------------------------

# `<núcleo>: <id> <B|E|M> <texto>`; el texto puede empezar por espacio (`M  EV OFF`, `B unified drivers`).
M_LINEA = re.compile(r"^(?:(?P<nucleo>\d+):)?\s*(?:(?P<id>[0-9A-Fa-f]{1,4}) (?P<op>[BEM]) )?(?P<texto>.*)$")
M_TIEMPO = re.compile(r"\[\s*\d+\.\d+\]")
M_TIEMPO_PRE = re.compile(r"^\[\s*\d+\.\d+\]\s*")
M_PID = re.compile(r"\b(pid|tid|tgid)\s*[:=]\s*\d+", re.IGNORECASE)
# duraciones y contadores de tiempo dentro del texto: cambian en cada arranque y no significan nada distinto
REEMPLAZOS_TIEMPO = (
    (re.compile(r"(system counter: )\d+"), r"\1<t>"),
    (re.compile(r"(sched clock: )\d+"), r"\1<t>"),
    (re.compile(r"after \d+\.\d+ msecs"), "after <dur> msecs"),
    (re.compile(r"elapsed \d+\.\d+ seconds"), "elapsed <dur> seconds"),
)
M_HEAP = re.compile(r"\b0x(?:[45][0-9a-fA-F]{7}|[bc][0-9a-fA-F]{7})\b")

# (patrón sobre el texto sin prefijos, clase). El orden importa: la primera que casa manda.
CLASES: tuple[tuple[str, str], ...] = (
    (r"^L: ", "LOADER"),
    (r"EV OFF: act_cmp|EV OFF: inact_cmp", "EV OFF:contador"),
    (r"EV OFF.*-> ACT_ALL", "EV OFF:ACT_ALL"),
    (r"EV OFF.*-> APP_ON", "EV OFF:APP_ON"),
    (r"EV OFF add_off_factor: 0x[0-9a-f]+", "EV OFF:factor"),
    (r"EV OFF setting SUS_ERROR", "EV OFF:SUS_ERROR"),
    (r"EV OFF.*by (?:off|check): 0x[0-9a-f]+", "EV OFF:inact_app"),
    (r"EV OFF", "EV OFF:otro"),
    (r"EV PIN_NOTIFY", "PIN_NOTIFY"),
    (r"MediaMount", "MEDIA_MOUNT"),
    (r"BUG|panic|Oops|Call trace|WARNING|watchdog", "KERNEL:fallo"),
    (r"SSBI", "SSBI"),
    (r"^(?:PM: |WARMBOOT|calibrate_delay)|warm_boot_pm_finish", "KERNEL:resume"),
    (r"^Ia ", "INIT_ACCION"),
    (r"^(?:Md|Ms|Ma|Mr) ", "MODULO"),
    (r"^Os ", "OBJETO"),
    (r"^(?:Lc|Vo|Tc|Tr) ", "LAYOUT"),
    (r"^LC (?:start|end)", "LC"),
    (r"^Ir ", "INIT_RESUME"),
    (r"^(?:\[|\d+\.\d+)", "KERNEL"),
)
CLASES_RE = tuple((re.compile(p), c) for p, c in CLASES)
HITOS = frozenset({"LOADER", "DRIVER", "LC", "INIT_ACCION", "PIN_NOTIFY", "MEDIA_MOUNT", "KERNEL:resume", "KERNEL:fallo", "SSBI",
                   "EV OFF:ACT_ALL", "EV OFF:APP_ON", "EV OFF:SUS_ERROR", "EV OFF:factor", "EV OFF:inact_app",
                   "EV OFF:contador", "EV OFF:otro"})
M_FORMATO_BT = re.compile(r"^(?:WCUN|L: |\d+: )")
M_FORMATO_KLOG = re.compile(r"^(?:klog|\[\s*\d+\.\d+\])")


@dataclass(frozen=True)
class Linea:
    num: int                 # 1-based, como `grep -n`
    texto: str
    nucleo: str
    clase: str
    clave: str               # texto normalizado: lo que se compara


def parte(texto: str) -> tuple[str, str, str]:
    """(núcleo, `id op`, resto) de una línea del boottime; los prefijos ausentes quedan vacíos."""
    m = M_LINEA.match(texto)
    assert m is not None
    return m["nucleo"] or "", f"{m['id']} {m['op']}".strip(), m["texto"]


def clase(texto: str) -> str:
    idop, resto = parte(texto)[1:]
    resto = M_TIEMPO_PRE.sub("", resto.strip())
    for patron, nombre in CLASES_RE:
        if patron.search(resto):
            return nombre
    if texto.startswith(("WCUN", "klog")):
        return "CABECERA"
    if M_TIEMPO_PRE.match(texto):
        return "KERNEL"          # línea de klog sin patrón propio
    if idop:
        return "DRIVER"          # marca B/E de un driver del kernel (`0: 008E B gpio`)
    return "OTRO"


def normaliza(texto: str, *, tiempos: bool = True, pids: bool = True, heap: bool = True,
              nucleo: bool = True) -> str:
    """Clave de comparación: fuera lo que cambia entre arranques y no significa nada."""
    if nucleo:
        texto = re.sub(r"^\d+: ", "", texto)
    if tiempos:
        texto = M_TIEMPO.sub("[T]", texto)
        for patron, reemplazo in REEMPLAZOS_TIEMPO:
            texto = patron.sub(reemplazo, texto)
    if pids:
        texto = M_PID.sub(lambda m: f"{m.group(1)}=N", texto)
    if heap:
        texto = M_HEAP.sub("<heap>", texto)
    return re.sub(r"\s+", " ", texto).strip()


def lineas(textos: list[str], **kw: bool) -> list[Linea]:
    return [Linea(i + 1, t, parte(t)[0], clase(t), normaliza(t, **kw)) for i, t in enumerate(textos)]


def es_hito(ln: Linea) -> bool:
    return ln.clase in HITOS


def formato(textos: list[str], tipo: str) -> tuple[list[str], int]:
    """Se queda con las líneas que llevan el formato de la cámara y cuenta el resto (basura del anillo)."""
    patron = M_FORMATO_BT if tipo == "bt" else M_FORMATO_KLOG
    ok = [t for t in textos if patron.match(t)]
    return ok, len(textos) - len(ok)


def ciclo(textos: list[str], n: int) -> list[str]:
    """Recorte al arranque N (1 = el primero): el boottime guarda varios `L: BOOT` si se reinició."""
    cortes = [i for i, t in enumerate(textos) if t.startswith("L: BOOT")]
    if not cortes or n < 1 or n > len(cortes):
        return textos
    inicio = cortes[n - 1]
    fin = cortes[n] if n < len(cortes) else len(textos)
    return textos[inicio:fin]


# --- comparación ------------------------------------------------------------

@dataclass
class Registro:
    ruta: Path
    tipo: str
    lineas: list[Linea] = field(default_factory=list)
    hitos: list[Linea] = field(default_factory=list)
    descartes: int = 0               # cadenas del anillo que no son líneas de registro

    @classmethod
    def carga(cls, ruta: Path, tipo: str, ciclo_n: int = 1, desde: str | None = None,
              **kw: bool) -> Registro:
        textos = lee(ruta)
        if tipo == "bt":
            textos = ciclo(textos, ciclo_n)
        if desde:
            patron = re.compile(desde)
            for i, t in enumerate(textos):
                if patron.search(t):
                    textos = textos[i:]
                    break
        validas, descartes = formato(textos, tipo)
        ls = lineas(validas, **kw)
        return cls(ruta, tipo, ls, [ln for ln in ls if es_hito(ln)], descartes)


def busca(directorio: Path, tipo: str) -> Path | None:
    nombres = (("bt.txt", "boottime.txt", "bt.bin", "bt-0.bin") if tipo == "bt"
               else ("kl.txt", "klog.txt", "klog-0.bin"))
    sitios = [directorio, *sorted(p for p in directorio.iterdir() if p.is_dir())]
    for n in nombres:
        for sitio in sitios:
            if (sitio / n).is_file():
                return sitio / n
    return None


def tipo_de(ruta: Path) -> str:
    return "klog" if ruta.stem.lower().startswith(("kl", "klog")) else "bt"


def registros(espec: str, **kw) -> list[Registro]:
    """Un fichero, o una carpeta con los volcados de los dos registros."""
    ruta = Path(espec)
    if ruta.is_file():
        return [Registro.carga(ruta, tipo_de(ruta), **kw)]
    out = [r for t in ("bt", "klog") if (f := busca(ruta, t)) for r in (Registro.carga(f, t, **kw),)]
    if not out:
        raise SystemExit(f"diff_boottime: {espec} no tiene bt ni klog")
    return out


@dataclass
class Divergencia:
    indice: int                      # índice del opcode
    etiqueta: str                    # 'replace', 'insert', 'delete'
    antes: list[Linea]               # hitos iguales inmediatamente anteriores (contexto)
    solo_a: list[Linea]
    solo_b: list[Linea]


Opcode = tuple[str, int, int, int, int]


def compara(a: Registro, b: Registro) -> tuple[list[Opcode], list[Divergencia]]:
    ops: list[Opcode] = list(difflib.SequenceMatcher(None, [ln.clave for ln in a.hitos],
                                                     [ln.clave for ln in b.hitos], autojunk=False).get_opcodes())
    divs = []
    for i, (tag, i1, i2, j1, j2) in enumerate(ops):
        if tag == "equal":
            continue
        divs.append(Divergencia(i, tag, a.hitos[max(0, i1 - 3):i1], a.hitos[i1:i2], b.hitos[j1:j2]))
    return ops, divs


ETIQUETAS = {"replace": "cambia", "insert": "solo en B", "delete": "solo en A"}


def filas(ops, a: Registro, b: Registro) -> list[tuple[str, Linea | None, Linea | None]]:
    out: list[tuple[str, Linea | None, Linea | None]] = []
    for tag, i1, i2, j1, j2 in ops:
        if tag == "equal":
            out += [("=", a.hitos[i1 + k], b.hitos[j1 + k]) for k in range(i2 - i1)]
            continue
        out += [("-", la, None) for la in a.hitos[i1:i2]]
        out += [("+", None, lb) for lb in b.hitos[j1:j2]]
    return out


def render(a: Registro, b: Registro, ops, divs: list[Divergencia], *, ventana: int = 6, todas: bool = False,
           cabe: list[str]) -> str:
    out = [f"# Diff del registro de arranque ({a.tipo})", ""]
    for nombre, r in (("A", a), ("B", b)):
        out.append(f"{nombre}: `{r.ruta}` — {len(r.lineas)} líneas ({len(r.hitos)} hitos)"
                   + (f", {r.descartes} cadenas del anillo descartadas" if r.descartes else ""))
    out += ["", "Normalizado: " + ", ".join(cabe), ""]

    recuento: dict[str, list[int]] = {}
    for r, col in ((a, 0), (b, 1)):
        for ln in r.lineas:
            recuento.setdefault(ln.clase, [0, 0])[col] += 1
    out += ["## Clases", "", f"{'clase':<18} {'A':>5} {'B':>5}"]
    for nombre, (na, nb) in sorted(recuento.items(), key=lambda kv: (-(kv[1][0] + kv[1][1]), kv[0])):
        out.append(f"{nombre:<18} {na:>5} {nb:>5}")
    out.append("")

    if not divs:
        out += ["## Divergencias", "", "Ninguna: las dos secuencias de hitos son iguales tras normalizar."]
        return "\n".join(out) + "\n"

    iguales = [op for op in ops if op[0] == "equal"]
    if iguales:
        _t, i1, i2, _j1, _j2 = iguales[-1]
        ult = a.hitos[i2 - 1] if i2 > i1 else a.hitos[i1]
        out += ["## Alcance", "", f"Último hito común: A:{ult.num} `{ult.texto}`",
                f"Hitos solo en A: {sum(len(d.solo_a) for d in divs)}; solo en B: {sum(len(d.solo_b) for d in divs)}",
                ""]

    d0 = divs[0]
    out += ["## Primera divergencia", ""]
    out += [f"  = A:{ln.num:<5} {ln.texto}" for ln in d0.antes]
    out += [f"  - A:{ln.num:<5} {ln.texto}   [{ln.clase}]" for ln in d0.solo_a]
    out += [f"  + B:{ln.num:<5} {ln.texto}   [{ln.clase}]" for ln in d0.solo_b]
    if not d0.solo_b:
        out.append("  (B no tiene nada en ese punto)")
    out.append("")

    todas_filas = filas(ops, a, b)
    foco = next(i for i, (marca, _, _) in enumerate(todas_filas) if marca != "=")
    rango = todas_filas if todas else todas_filas[max(0, foco - ventana):foco + ventana + 1]
    out += [f"## Secuencias alineadas (hitos, ventana ±{ventana} alrededor de la primera divergencia)", "",
            f"{'#A':<6} {'A':<62} {'#B':<6} {'B':<62} marca"]
    for marca, la, lb in rango:
        out.append(f"{la.num if la else '':<6} {(la.texto if la else '')[:62]:<62} "
                   f"{lb.num if lb else '':<6} {(lb.texto if lb else '')[:62]:<62} {marca}")
    out.append("")

    out += ["## Divergencias (hitos)", ""]
    for d in divs:
        cab = " ← primera" if d is d0 else ""
        ultimo = d.antes[-1].num if d.antes else "-"
        out.append(f"- **{ETIQUETAS[d.etiqueta]}** tras A:{ultimo}{cab}")
        out += [f"    - A:{ln.num} {ln.texto}   [{ln.clase}]" for ln in d.solo_a]
        out += [f"    + B:{ln.num} {ln.texto}   [{ln.clase}]" for ln in d.solo_b]
    return "\n".join(out) + "\n"


# --- volcado del emulador por el monitor de QEMU ----------------------------

def hmp(sock: Path, *ordenes: str, timeout: float = 20.0) -> str:
    """Órdenes al monitor HMP de QEMU (mismo protocolo que `<a6000-qemu>/tools/mon.py`)."""
    s = socket.socket(socket.AF_UNIX)
    s.settimeout(timeout)
    s.connect(str(sock))
    salida = b""

    def lee() -> bytes:
        b = b""
        while not b.endswith(b"(qemu) "):
            c = s.recv(65536)
            if not c:
                raise OSError("el monitor de QEMU se cerró")
            b += c
        return b
    lee()
    for o in ordenes:
        s.sendall(o.encode() + b"\n")
        salida += lee()
    s.close()
    return salida.decode(errors="replace")


def volcar(salida: Path, sock: Path) -> list[Path]:
    """Guarda bt/klog del emulador como los deja la cámara: `.bin` crudo y `.txt` de `strings -n 4`."""
    salida.mkdir(parents=True, exist_ok=True)
    hechos = []
    for nombre, pa in (("bt", BT_PA), ("klog", KLOG_PA)):
        binario = (salida / f"{nombre}.bin").resolve()
        hmp(sock, f'pmemsave {pa:#x} {TAM:#x} "{binario}"')
        datos = binario.read_bytes()
        if len(datos) != TAM:
            raise SystemExit(f"diff_boottime: {binario} tiene {len(datos)} B, se esperaban {TAM}")
        texto = salida / f"{nombre}.txt"
        texto.write_text("\n".join(cadenas(datos)) + "\n", encoding="latin1")
        hechos += [binario, texto]
    return hechos


# --- CLI --------------------------------------------------------------------

def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="orden", required=True)
    v = sub.add_parser("volcar", help="guarda bt/klog de la cámara emulada por el monitor de QEMU")
    v.add_argument("salida", type=Path)
    v.add_argument("--socket", type=Path, help="socket del monitor (-monitor unix:SOCK)")
    v.add_argument("--sesion", type=Path, help="carpeta de una sesión de completa.py (usa SESION/vm/mon.sock)")
    c = sub.add_parser("comparar", help="diff de dos volcados (fichero o carpeta)")
    c.add_argument("a")
    c.add_argument("b")
    c.add_argument("-o", "--salida", type=Path)
    c.add_argument("--json", action="store_true")
    c.add_argument("--todas", action="store_true", help="tabla alineada completa, no solo la ventana")
    c.add_argument("--ventana", type=int, default=6, help="hitos de contexto a cada lado")
    c.add_argument("--nucleo", action="store_true", help="no normalizar el prefijo de núcleo")
    c.add_argument("--ciclo", type=int, default=1, help="arranque N del boottime (1 = el primero)")
    c.add_argument("--desde", metavar="REGEX", help="empieza el diff en la primera línea que case")
    x = ap.parse_args()

    if x.orden == "volcar":
        sock = x.socket
        if sock is None:
            if x.sesion is None:
                raise SystemExit("diff_boottime: hace falta --socket o --sesion")
            sock = x.sesion / "vm" / "mon.sock"
        for f in volcar(x.salida, sock):
            print(f)
        return 0

    cabe = ["marca de tiempo y duraciones", "PID/TID", "direcciones de heap"] + ([] if x.nucleo else ["prefijo de núcleo"])
    kw = {"nucleo": not x.nucleo, "ciclo_n": x.ciclo, "desde": x.desde}
    regs_a = {r.tipo: r for r in registros(x.a, **kw)}
    regs_b = {r.tipo: r for r in registros(x.b, **kw)}
    comunes = [t for t in ("bt", "klog") if t in regs_a and t in regs_b]
    if not comunes:
        raise SystemExit(f"diff_boottime: {x.a} y {x.b} no comparten registro "
                         f"(A {sorted(regs_a)}, B {sorted(regs_b)})")

    partes, fallo, datos = [], False, []
    for tipo in comunes:
        a, b = regs_a[tipo], regs_b[tipo]
        ops, divs = compara(a, b)
        fallo = fallo or bool(divs)
        if x.json:
            datos.append({"tipo": tipo, "a": str(a.ruta), "b": str(b.ruta),
                          "lineas_a": len(a.lineas), "lineas_b": len(b.lineas),
                          "hitos_a": len(a.hitos), "hitos_b": len(b.hitos),
                          "divergencias": [{"tipo": ETIQUETAS[d.etiqueta],
                                            "contexto": d.antes[-1].texto if d.antes else None,
                                            "solo_a": [ln.texto for ln in d.solo_a],
                                            "solo_b": [ln.texto for ln in d.solo_b]} for d in divs]})
        else:
            partes.append(render(a, b, ops, divs, ventana=x.ventana, todas=x.todas, cabe=cabe))
    texto = json.dumps(datos, ensure_ascii=False, indent=1) if x.json else "\n".join(partes)
    if x.salida:
        x.salida.write_text(texto, encoding="utf-8")
        print(f"diff_boottime: escrito {x.salida}")
    else:
        sys.stdout.write(texto)
    return 1 if fallo else 0


if __name__ == "__main__":
    sys.exit(main())
