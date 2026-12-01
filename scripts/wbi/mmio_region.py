#!/usr/bin/env python3
"""Contador de accesos MMIO por region y ventana, leido del `qemu.log` de una corrida del arnes.

Es la mitad de lectura de la sonda 159 (`scripts/emu/maquina/experimental/159-contador-region.patch`):
el modelo cuenta los accesos en memoria y deja un resumen agregado por `stderr` —que `completa.py`
guarda en `CARPETA/vm/qemu.log`— y esto lo convierte en numeros. Existe porque la alternativa,
`-trace memory_region_ops_*`, escribe una linea por acceso y con ~900 accesos/ms cambia lo que
mide (informe `reports/emu-wbi-100/tema-56-temporizacion.md` §3).

Registros que entiende (formato `A6K159 <registro> clave=valor ...`):

  inicio    parametros con los que se encendio el contador
  marca     abre=1/0 de una ventana, con su instante de reloj virtual
  resumen   duracion, accesos y ritmo de la ventana
  region    accesos por region, en la ventana (`ventana=`) y en toda la corrida (`total`)
  cubos     histograma por cubo de tiempo de la ventana (`nombre=*` = todas las regiones)
  total     accesos de toda la corrida

Y, si la corrida fue con la traza de QEMU en vez de con la sonda, tambien las lineas crudas
`memory_region_ops_read/write ... name 'REGION'`: en ese caso da accesos totales por region y,
solo si las lineas llevan marca de tiempo, el ritmo por ms; la ventana de `entry_resume` no se
puede reconstruir de ahi y se avisa.

Ordenes:
  (por omision)  resumen legible de un `qemu.log`
  --json         lo mismo en JSON, para encadenar
  --contra OTRO  comparacion con otra corrida (antes/despues del parche 158)

Ejemplos:
  scripts/wbi/mmio_region.py $A6000_COMPLETO/t76/sin158/vm/qemu.log
  scripts/wbi/mmio_region.py .../con158/vm/qemu.log --contra .../sin158/vm/qemu.log --json

Codigos de salida: 0 con datos, 1 si el fichero no se puede leer, 2 si no hay ni un registro del
contador ni una linea de `memory_region_ops_*` (log de una corrida sin instrumentar).
"""
from __future__ import annotations

import argparse
import json
import re
import shlex
import sys
from dataclasses import dataclass, field
from pathlib import Path

# `A6K159 region ventana=entry_resume nombre=l2x0_cc accesos=91002 ...`
M_159 = re.compile(r"^A6K159\s+(?P<registro>\w+)\s*(?P<resto>.*)$")
# `... memory_region_ops_write cpu 0 mr 0x... addr 0xf8002770 value 0x... size 4 name 'l2x0_cc'`
M_OPS = re.compile(r"memory_region_ops_(?P<op>read|write)\b.*?\baddr\s+(?P<addr>0x[0-9a-fA-F]+)"
                   r".*?\bname\s+'(?P<nombre>[^']*)'")
# `-msg timestamp=on` -> `2026-12-01 12:34:56.123456 ...`; tambien `12:34:56.123456` y `[ 1234.567]`
M_TS_ISO = re.compile(r"^(?:\d{4}-\d\d-\d\d[ T])?(?P<h>\d\d):(?P<m>\d\d):(?P<s>\d\d)(?:\.(?P<f>\d{1,9}))?\s")
M_TS_CORCHETE = re.compile(r"^\[\s*(?P<s>\d+)\.(?P<f>\d{1,9})\]\s")
# lineas del klog del invitado: `[ 3357.359] entry_resume:43541078`
M_KLOG = re.compile(r"^\[\s*(?P<s>\d+\.\d+)\]\s*(?P<texto>.*)$")

# Regiones que interesan al parche 158 (ventana de mantenimiento de cache del PL310). El alias
# `l2x0.bajos`/`l2x0.altos` del parche se resuelve en la vista plana y sale como `l2x0_cc`, pero se
# acepta cualquier nombre que empiece por el prefijo.
PREFIJO_L2X0 = "l2x0"
# Porcentaje a partir del cual una region "se lleva" la ventana.
DOMINANTE = 0.5


@dataclass
class Cuenta:
    """Accesos de una region MMIO en un ambito (`ventana` o `total`)."""

    nombre: str
    lec: int = 0
    esc: int = 0
    bytes: int = 0
    accesos: int = 0
    primero_ms: float | None = None
    ultimo_ms: float | None = None

    def __post_init__(self) -> None:
        if not self.accesos:
            self.accesos = self.lec + self.esc

    def suma(self, otra: "Cuenta") -> None:
        self.lec += otra.lec
        self.esc += otra.esc
        self.bytes += otra.bytes
        self.accesos += otra.accesos
        for campo in ("primero_ms", "ultimo_ms"):
            a, b = getattr(self, campo), getattr(otra, campo)
            if a is None or (b is not None and (b < a if campo == "primero_ms" else b > a)):
                setattr(self, campo, b)


@dataclass
class Ventana:
    """Una ventana temporal del contador (`entry_resume` -> `liro resume complete`)."""

    nombre: str
    ini_ms: float | None = None
    fin_ms: float | None = None
    ms: float | None = None
    accesos: int = 0
    regiones: dict[str, Cuenta] = field(default_factory=dict)
    cubos_us: int | None = None
    cubos: dict[str, list[int]] = field(default_factory=dict)

    @property
    def duracion_ms(self) -> float | None:
        if self.ini_ms is not None and self.fin_ms is not None:
            return self.fin_ms - self.ini_ms
        return self.ms

    @property
    def ritmo_ms(self) -> float | None:
        ms = self.duracion_ms
        return self.accesos / ms if ms else None

    def region(self, nombre: str) -> Cuenta:
        return self.regiones.setdefault(nombre, Cuenta(nombre=nombre))

    def en_prefijo(self, prefijo: str = PREFIJO_L2X0) -> tuple[int, int]:
        """(accesos de las regiones con ese prefijo, numero de regiones) dentro de la ventana."""
        total, n = 0, 0
        for nombre, cuenta in self.regiones.items():
            if nombre.startswith(prefijo):
                total += cuenta.accesos
                n += 1
        return total, n

    def pico(self, nombre: str = "*") -> tuple[int, int] | None:
        """(pico de accesos de un cubo, indice del cubo) del histograma pedido."""
        valores = self.cubos.get(nombre)
        if not valores:
            return None
        tope = max(valores)
        return tope, valores.index(tope)


@dataclass
class Resumen:
    """Todo lo que el `qemu.log` dice de los accesos MMIO de una corrida."""

    fuente: str = ""
    formato: str = ""
    accesos: int = 0
    ms: float | None = None
    regiones: dict[str, Cuenta] = field(default_factory=dict)
    ventanas: dict[str, Ventana] = field(default_factory=dict)
    inicio: dict[str, str] = field(default_factory=dict)
    n_regiones: int = 0        # las que contó el modelo (puede superar las listadas)
    notas: list[str] = field(default_factory=list)

    @property
    def ritmo_ms(self) -> float | None:
        return self.accesos / self.ms if self.ms else None

    def region(self, nombre: str) -> Cuenta:
        return self.regiones.setdefault(nombre, Cuenta(nombre=nombre))

    def ventana(self, nombre: str) -> Ventana:
        return self.ventanas.setdefault(nombre, Ventana(nombre=nombre))

    def ventana_principal(self) -> Ventana | None:
        """La ventana de `entry_resume` si esta; si no, la primera que haya."""
        if not self.ventanas:
            return None
        for nombre, v in self.ventanas.items():
            if "entry_resume" in nombre:
                return v
        return next(iter(self.ventanas.values()))

    def total_en_prefijo(self, prefijo: str = PREFIJO_L2X0) -> int:
        return sum(c.accesos for n, c in self.regiones.items() if n.startswith(prefijo))

    def como_json(self) -> dict:
        def cuenta(c: Cuenta) -> dict:
            return {"accesos": c.accesos, "lec": c.lec, "esc": c.esc, "bytes": c.bytes,
                    "primero_ms": c.primero_ms, "ultimo_ms": c.ultimo_ms}

        ventanas = {}
        for nombre, v in self.ventanas.items():
            ventanas[nombre] = {"ini_ms": v.ini_ms, "fin_ms": v.fin_ms, "ms": v.duracion_ms,
                                "accesos": v.accesos, "ritmo_ms": v.ritmo_ms,
                                "regiones": {n: cuenta(c) for n, c in v.regiones.items()},
                                "cubos_us": v.cubos_us,
                                "cubos": {n: v_ for n, v_ in v.cubos.items()},
                                "l2x0": dict(zip(("accesos", "regiones"), v.en_prefijo()))}
        return {"fuente": self.fuente, "formato": self.formato, "accesos": self.accesos,
                "ms": self.ms, "ritmo_ms": self.ritmo_ms,
                "regiones": {n: cuenta(c) for n, c in self.regiones.items()},
                "ventanas": ventanas, "inicio": self.inicio, "notas": self.notas}


def _pares(texto: str) -> dict[str, str]:
    """`clave=valor clave2="valor con espacios"` -> dict (los valores sueltos van a `_`)."""
    pares: dict[str, str] = {}
    sueltos = []
    try:
        trozos = shlex.split(texto, posix=True)      # respeta 'liro resume complete'
    except ValueError:
        trozos = texto.split()
    for trozo in trozos:
        if "=" in trozo:
            clave, valor = trozo.split("=", 1)
            pares[clave] = valor.strip("'\"")
        else:
            sueltos.append(trozo)
    if sueltos:
        pares.setdefault("_", " ".join(sueltos))
    return pares


def _num(pares: dict[str, str], clave: str, tipo=float):
    valor = pares.get(clave)
    if valor is None or valor == "":
        return None
    try:
        return tipo(valor)
    except ValueError:
        return None


def _entero(pares: dict[str, str], clave: str) -> int:
    valor = _num(pares, clave, int)
    return 0 if valor is None else valor


def _segundos(linea: str) -> float | None:
    """Marca de tiempo de una linea de log, en segundos (para el ritmo por ms)."""
    m = M_TS_ISO.match(linea)
    if m:
        frac = (m["f"] or "0")[:6].ljust(6, "0")
        return int(m["h"]) * 3600 + int(m["m"]) * 60 + int(m["s"]) + int(frac) / 1e6
    m = M_TS_CORCHETE.match(linea)
    if m:
        return float(f"{m['s']}.{m['f'][:6]}")
    return None


def _anota_region(r: Resumen | Ventana, pares: dict[str, str]) -> None:
    nombre = pares.get("nombre")
    if not nombre:
        return
    cuenta = r.regiones.setdefault(nombre, Cuenta(nombre=nombre))
    cuenta.lec += _entero(pares, "lec")
    cuenta.esc += _entero(pares, "esc")
    cuenta.bytes += _entero(pares, "bytes")
    cuenta.accesos += _entero(pares, "accesos")
    for clave, campo, mejor in (("primero_ms", "primero_ms", min), ("ultimo_ms", "ultimo_ms", max)):
        valor = _num(pares, clave)
        if valor is None:
            continue
        actual = getattr(cuenta, campo)
        setattr(cuenta, campo, valor if actual is None else mejor(actual, valor))


def parsea(lineas, fuente: str = "") -> Resumen:
    """Resumen de accesos MMIO a partir de las lineas de un `qemu.log` (o de una lista)."""
    r = Resumen(fuente=fuente)
    crudos: dict[str, Cuenta] = {}
    t_crudo: list[float] = []
    hay_159 = False
    for linea in lineas:
        linea = linea.rstrip("\n")
        m = M_159.match(linea)
        if m:
            hay_159 = True
            registro, pares = m["registro"], _pares(m["resto"])
            if registro == "inicio":
                r.inicio = pares
            elif registro == "marca":
                v = r.ventana(pares.get("ventana", "?"))
                if pares.get("abre") == "1":
                    # ventana nueva: lo anterior es de otra reanudacion
                    v.ini_ms, v.fin_ms, v.ms, v.accesos = _num(pares, "t_ms"), None, None, 0
                    v.regiones.clear()
                    v.cubos.clear()
                elif pares.get("abre") == "0":
                    v.fin_ms = _num(pares, "t_ms")
            elif registro == "resumen":
                v = r.ventana(pares.get("ventana", "?"))
                v.ms = _num(pares, "ms")
                v.accesos = _entero(pares, "accesos")
                v.regiones.clear()      # el resumen precede a sus lineas de region
                v.cubos.clear()
            elif registro == "region":
                if "ventana" in pares:
                    _anota_region(r.ventana(pares["ventana"]), pares)
                else:
                    _anota_region(r, pares)
            elif registro == "cubos":
                v = r.ventana(pares.get("ventana", "?"))
                v.cubos_us = _num(pares, "cubo_us", int)
                valores = pares.get("valores", "")
                v.cubos[pares.get("nombre", "*")] = ([int(x) for x in valores.split(",") if x]
                                                    if valores else [])
            elif registro == "total":
                # puede haber varios (reset y fin): vale el ultimo juego completo
                r.accesos = _entero(pares, "accesos")
                r.ms = _num(pares, "ms")
                r.n_regiones = _entero(pares, "regiones")
                r.regiones.clear()
            continue
        m = M_OPS.search(linea)
        if m:
            nombre = m["nombre"]
            cuenta = crudos.setdefault(nombre, Cuenta(nombre=nombre))
            if m["op"] == "read":
                cuenta.lec += 1
            else:
                cuenta.esc += 1
            cuenta.accesos += 1
            t = _segundos(linea)
            if t is not None:
                t_crudo.append(t)
            continue
    if hay_159:
        r.formato = "A6K159"
        if not r.accesos:
            r.accesos = sum(c.accesos for c in r.regiones.values())
        for v in r.ventanas.values():
            if not v.accesos:
                v.accesos = sum(c.accesos for c in v.regiones.values())
            if v.ms is None:
                v.ms = v.duracion_ms
        return r
    if crudos:
        r.formato = "memory_region_ops"
        r.regiones = crudos
        r.accesos = sum(c.accesos for c in crudos.values())
        if len(t_crudo) > 1 and t_crudo[-1] > t_crudo[0]:
            r.ms = (t_crudo[-1] - t_crudo[0]) * 1000.0
        else:
            r.notas.append("lineas memory_region_ops_* sin marca de tiempo: no hay ritmo por ms")
        r.notas.append("ritmo entre el primer y el ultimo acceso con marca de tiempo")
        r.notas.append("traza cruda: la ventana de entry_resume solo la da la sonda 159 "
                       "(A6K159_MARCA_INI/A6K159_MARCA_FIN)")
        return r
    r.formato = ""
    r.notas.append("sin registros A6K159 ni lineas memory_region_ops_*: corrida sin instrumentar")
    return r


def lee(ruta: Path) -> Resumen:
    lineas = ruta.read_text(errors="replace").splitlines()
    return parsea(lineas, fuente=str(ruta))


def ventana_klog(klog: Path) -> tuple[float | None, float | None]:
    """Tramo `entry_resume` -> `liro resume complete` segun el reloj del invitado, en ms."""
    ini = fin = None
    for linea in klog.read_text(errors="replace").splitlines():
        m = M_KLOG.match(linea)
        if not m:
            continue
        t = float(m["s"])
        if "entry_resume" in m["texto"] and ini is None:
            ini = t
        elif "liro resume complete" in m["texto"] and ini is not None:
            fin = t
            break
    return (None if ini is None else ini * 1000.0, None if fin is None else fin * 1000.0)


def _f(valor: float | None, nd: int = 3) -> str:
    return "—" if valor is None else f"{valor:,.{nd}f}".replace(",", " ")


def _n(valor: int | None) -> str:
    return "—" if valor is None else f"{valor:,}".replace(",", " ")


def _ritmo(valor: float | None) -> str:
    """Ritmo por ms: 3 decimales cuando es menor que 1 (regiones frias)."""
    if valor is None:
        return "—"
    return _f(valor, 3 if abs(valor) < 1 else 1)


def texto(r: Resumen, contra: Resumen | None = None, klog_ms: float | None = None) -> str:
    out = [f"mmio_region: {r.fuente or '(memoria)'}"]
    origen = {"A6K159": "contador de la sonda 159", "memory_region_ops": "traza cruda de QEMU"}
    out.append(f"  formato          {r.formato or '—'} ({origen.get(r.formato, 'sin datos')})")
    if r.accesos:
        out.append(f"  total            accesos={_n(r.accesos)}"
                   f" regiones={r.n_regiones or len(r.regiones)}"
                   f" ms={_f(r.ms)} ritmo_ms={_ritmo(r.ritmo_ms)}")
    v = r.ventana_principal()
    if v is None:
        out.append("  ventana          — (sin ventana: el log no trae marcas del contador)")
    else:
        out.append(f"  ventana {v.nombre!r}")
        out.append(f"    duracion       ms={_f(v.duracion_ms)} accesos={_n(v.accesos)}"
                   f" ritmo_ms={_ritmo(v.ritmo_ms)}")
        l2x0, n_reg = v.en_prefijo()
        cuota = f"{100.0 * l2x0 / v.accesos:.1f} %" if v.accesos else "—"
        out.append(f"    {PREFIJO_L2X0}*  accesos={_n(l2x0)} de {_n(v.accesos)} ({cuota})"
                   f" ritmo_ms={_ritmo((l2x0 / v.duracion_ms) if v.duracion_ms else None)}"
                   f" regiones={n_reg}")
        for nombre, cuenta in sorted(v.regiones.items(), key=lambda kv: -kv[1].accesos):
            if not cuenta.accesos:
                continue
            out.append(f"    {nombre:<16} accesos={_n(cuenta.accesos)} lec={_n(cuenta.lec)}"
                       f" esc={_n(cuenta.esc)} primero_ms={_f(cuenta.primero_ms)}"
                       f" ultimo_ms={_f(cuenta.ultimo_ms)}")
        if v.cubos_us:
            pico = v.pico("*")
            if pico:
                out.append(f"    cubo           {_f(v.cubos_us / 1000.0)} ms, pico={pico[0]}"
                           f" acc/ms en el cubo {pico[1]} (t={_f(pico[1] * v.cubos_us / 1000.0)} ms)")
    if r.regiones:
        out.append("  regiones (toda la corrida, de mas a menos):")
        for nombre, cuenta in sorted(r.regiones.items(), key=lambda kv: -kv[1].accesos)[:12]:
            cuota = f"{100.0 * cuenta.accesos / r.accesos:.1f} %" if r.accesos else "—"
            out.append(f"    {nombre:<24} accesos={_n(cuenta.accesos):<9} {cuota:>7}"
                       f" lec={_n(cuenta.lec)} esc={_n(cuenta.esc)}")
    if klog_ms is not None:
        out.append(f"  klog             entry_resume->liro resume complete = {_f(klog_ms)} ms"
                   " (reloj del invitado)")
    for nota in r.notas:
        out.append(f"  nota             {nota}")
    if contra is not None:
        out.extend(texto_contra(r, contra))
    return "\n".join(out)


def texto_contra(a: Resumen, b: Resumen) -> list[str]:
    """Comparacion `a` frente a `b` (por ejemplo despues/antes del parche 158)."""
    out = ["  contra           " + (b.fuente or "(memoria)")]
    filas: list[tuple[str, float | None, float | None, int]] = [
        ("accesos totales", float(a.accesos), float(b.accesos), 0)]
    va, vb = a.ventana_principal(), b.ventana_principal()
    if va and vb:
        filas.append(("ventana ms", va.duracion_ms, vb.duracion_ms, 3))
        filas.append(("ventana accesos", float(va.accesos), float(vb.accesos), 0))
        filas.append((f"{PREFIJO_L2X0}* en la ventana", float(va.en_prefijo()[0]),
                      float(vb.en_prefijo()[0]), 0))
        filas.append(("ritmo ventana acc/ms", va.ritmo_ms, vb.ritmo_ms, 1))
    for nombre, x, y, nd in filas:
        if x is None or y is None:
            out.append(f"    {nombre:<24} —")
            continue
        factor = f" x{x / y:.3g}" if y else ""
        out.append(f"    {nombre:<24} {_f(x, nd)} vs {_f(y, nd)}"
                   f"  ({_f(x - y, nd) if x - y >= 0 else '-' + _f(-(x - y), nd)}{factor})")
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("log", type=Path, help="qemu.log de la corrida (CARPETA/vm/qemu.log)")
    ap.add_argument("--contra", type=Path, help="otro qemu.log con el que comparar (antes/despues)")
    ap.add_argument("--klog", type=Path, help="klog.txt de la misma corrida (tramo del reloj del invitado)")
    ap.add_argument("--json", action="store_true", help="salida JSON")
    ap.add_argument("-o", "--salida", type=Path)
    x = ap.parse_args(argv)

    try:
        r = lee(x.log)
    except OSError as e:
        print(f"mmio_region: {x.log}: {e}", file=sys.stderr)
        return 1
    if not r.formato:
        print(texto(r), file=sys.stderr)
        return 2
    contra = lee(x.contra) if x.contra else None
    if contra is not None and not contra.formato:
        print(f"mmio_region: {x.contra} no tiene datos", file=sys.stderr)
        return 2
    klog_ms = None
    if x.klog and x.klog.is_file():
        ini, fin = ventana_klog(x.klog)
        if ini is not None and fin is not None:
            klog_ms = fin - ini
    if x.json:
        datos = r.como_json()
        if contra is not None:
            datos["contra"] = contra.como_json()
        if klog_ms is not None:
            datos["klog_ms"] = klog_ms
        salida = json.dumps(datos, ensure_ascii=False, indent=1)
    else:
        salida = texto(r, contra=contra, klog_ms=klog_ms)
    if x.salida:
        x.salida.write_text(salida + "\n", encoding="utf-8")
    else:
        print(salida)
    return 0


if __name__ == "__main__":
    sys.exit(main())
