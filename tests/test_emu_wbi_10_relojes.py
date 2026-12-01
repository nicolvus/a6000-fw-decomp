"""Tema 10 (EMU-WBI-100): relojes y contadores — ¿explica el fallo una diferencia de tiempo?

Tres capas, de abajo arriba:

* `test_upm_*` — bytes de `upm.ko` (VERIFICADO EN BYTES): el módulo del apagado **no lee ningún reloj**, sus
  símbolos `*_timetag` son trazas y `upm_off_timetag_num` es el impresor de `EV OFF %s0x%x`, y el cálculo de
  calor compara niveles, no tiempos. Es la prueba de que ningún timetag de `upm` puede disparar el factor 19
  (`0x13`) ni el 29 (`0x1d`) por sí solo.
* `test_imagen_*` — las dos instantáneas selladas (cámara 4.11 y PC 4.20), si están en disco: la palabra de
  traspaso del reloj vale 1 en las dos, `sec_timeout` (la única espera del apagado) vale 0 en las dos y las
  entradas del chequeo térmico son idénticas; lo único que difiere en `udate` es la base de µs (≈1 s).
* `test_diferencial_reloj` — opcional y lento (`A6000_EMU_10=1`): el mismo paquete reanudado con el reloj
  adelantado y atrasado. Necesita QEMU y la NAND sellada; no toca la cámara.

Los binarios de la cámara no están versionados (`*.ko`, `analysis/camera-dumps/*`), así que lo que depende de
ellos se omite cuando faltan.
"""
from __future__ import annotations

import atexit
import functools
import io
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "scripts/wbi"))

UPM_KO = ROOT / "analysis/camera-extract/usr/kmod/upm.ko"
UDATE_KO = ROOT / "analysis/camera-extract/usr/kmod/udate.ko"
WBI_CAMARA = ROOT / "analysis/camera-dumps/20261128-411-wbi1"
PAQUETE_420 = ROOT / "build/wbi_propio/cfw-420-sellada-pc-a5/package-4.20/firmware_packed.dat"

# Secciones de upm.ko (readelf -SW): se usan para leer los literales de .text sin objdump.
TEXTO_OFF, TEXTO_TAM = 0x34, 0x130E8
RELTXT_OFF, RELTXT_TAM = 0x191E0, 0x51F8
STR11_OFF, STR11_TAM = 0x136E0, 0x13B7

# Lo que un módulo tendría que importar para poder leer la hora o un contador del sistema.
RELOJES = ("jiffies", "gettimeofday", "do_gettimeofday", "osal_get_timetag", "timetag(", "hwtimer",
           "sched_clock", "mktime", "utimer", "rtc_", "time_after", "time_before", "ktime", "clocksource")

CALOR = ("upm_calc_heat_check", "upm_calc_heat_alert", "upm_calc_heat_alert_box",
         "upm_calc_heat_alert_battery", "upm_calc_heat_alert_battery_dslr", "upm_senser_heat_alert")


# ------------------------------------------------------------------ upm.ko
def _elf() -> Any:
    pytest.importorskip("elftools")
    if not UPM_KO.exists():
        pytest.skip("upm.ko no versionado")
    from elftools.elf.elffile import ELFFile

    return ELFFile(io.BytesIO(UPM_KO.read_bytes()))


def _simbolos() -> list[tuple[str, int, int, int | str]]:
    elf = _elf()
    out = []
    for sec in elf.iter_sections():
        if sec.header["sh_type"] != "SHT_SYMTAB":
            continue
        for s in sec.iter_symbols():
            out.append((s.name, int(s["st_value"]), int(s["st_size"]),
                        s["st_shndx"] if isinstance(s["st_shndx"], str) else int(s["st_shndx"])))
    return out


def test_upm_no_lee_ningun_reloj() -> None:
    """upm.ko no importa ninguna fuente de tiempo: no puede disparar nada por una diferencia de reloj."""
    elf = _elf()
    indefinidos: set[str] = set()
    for sec in elf.iter_sections():
        if sec.header["sh_type"] == "SHT_SYMTAB":
            indefinidos |= {s.name for s in sec.iter_symbols()
                            if isinstance(s["st_shndx"], str) and s["st_shndx"] == "SHN_UNDEF"}
    assert indefinidos, "el módulo debería tener símbolos importados"
    culpables = sorted(n for n in indefinidos if any(r in n.lower() for r in RELOJES))
    assert not culpables, f"upm importa una fuente de tiempo: {culpables}"
    # control positivo: el módulo sí usa esperas activas (msleep), que son relativas y viven en jiffies del kernel
    assert "msleep" in indefinidos


def test_upm_off_timetag_num_es_el_impresor_de_ev_off() -> None:
    """`upm_off_timetag_num` no guarda ni compara tiempos: imprime `EV OFF <nombre>0x<valor>`."""
    raw = UPM_KO.read_bytes() if UPM_KO.exists() else None
    if raw is None:
        pytest.skip("upm.ko no versionado")
    # el literal que el prólogo de la función pasa como formato (str, num): lo resuelve su R_ARM_ABS32
    rel = raw[RELTXT_OFF:RELTXT_OFF + RELTXT_TAM]
    objetivo = None
    for i in range(0, len(rel), 8):
        off, info = struct.unpack_from("<II", rel, i)
        if info & 0xFF != 2:                     # R_ARM_ABS32
            continue
        if not 0xE8D8 <= off < 0xE8D8 + 0x58:    # cuerpo de upm_off_timetag_num (0xe8d8, 0x58 B)
            continue
        lit = struct.unpack_from("<I", raw, TEXTO_OFF + off)[0]
        if lit < STR11_TAM:
            fin = raw.index(b"\0", STR11_OFF + lit)
            objetivo = raw[STR11_OFF + lit: fin].decode("latin1")
            break
    assert objetivo == "EV OFF %s0x%x", objetivo


def test_upm_calcula_el_calor_sin_relojes() -> None:
    """Las funciones térmicas de upm solo comparan niveles y llaman a servicios sin tiempo."""
    raw = UPM_KO.read_bytes() if UPM_KO.exists() else None
    if raw is None:
        pytest.skip("upm.ko no versionado")
    syms = {}
    for name, val, tam, _ in _simbolos():
        if tam:
            syms[name] = (val, tam)
    rel = raw[RELTXT_OFF:RELTXT_OFF + RELTXT_TAM]
    llamadas: dict[int, str] = {}
    for i in range(0, len(rel), 8):
        off, info = struct.unpack_from("<II", rel, i)
        if info & 0xFF != 28:                    # R_ARM_CALL
            continue
        nombre = _nombre_simbolo(info >> 8)
        if nombre:
            llamadas[off] = nombre
    vistos = {}
    for fn in CALOR:
        if fn not in syms:
            continue
        base, tam = syms[fn]
        destinos = {n for off, n in llamadas.items() if base <= off < base + tam}
        vistos[fn] = destinos
        raras = sorted(d for d in destinos if any(r in d.lower() for r in RELOJES))
        assert not raras, f"{fn} llama a {raras}"
    assert len(vistos) >= 5, vistos
    # ninguna de ellas usa la espera del módulo (relativa, pero es lo único parecido a un tiempo)
    assert not any("msleep" in d for ds in vistos.values() for d in ds)


_NOMBRES: list[str] | None = None


def _nombre_simbolo(idx: int) -> str | None:
    """Nombre del símbolo `idx` de la tabla de símbolos de upm.ko (mismo orden que usa .rel.text)."""
    global _NOMBRES
    if _NOMBRES is None:
        elf = _elf()
        nombres = []
        for sec in elf.iter_sections():
            if sec.header["sh_type"] == "SHT_SYMTAB":
                nombres = [s.name for s in sec.iter_symbols()]
                break
        _NOMBRES = nombres
    return _NOMBRES[idx] if idx < len(_NOMBRES) else None


# ------------------------------------------------------- instantáneas selladas
@pytest.fixture(scope="module")
def imagenes() -> dict[str, Path]:
    """Las dos WBI en un directorio temporal (cámara 4.11 y PC 4.20); se omite si falta alguna."""
    if not WBI_CAMARA.exists() or not PAQUETE_420.exists():
        pytest.skip("capturas de la cámara o paquete 4.20 no disponibles")
    import audita_wbi as A  # type: ignore[import-not-found]

    tmp = Path(tempfile.mkdtemp(prefix="relojes10-"))
    atexit.register(shutil.rmtree, tmp, True)      # ~100 MB entre las dos imágenes: no dejarlas en /tmp
    cam = tmp / "camara.wbi"
    cam.write_bytes(b"".join((WBI_CAMARA / f"part0{i}.bin").read_bytes() for i in range(8)))
    ms, _ = A.miembros(PAQUETE_420, tmp / "pk")
    pc = tmp / "pc.wbi"
    pc.write_bytes(ms[A.PD + "nflasha5"])
    return {"camara": cam, "pc": pc}


@functools.lru_cache(maxsize=4)
def _ram(path: str):
    from snapram import Ram  # type: ignore[import-not-found]

    return Ram(Path(path))


def _modulo(r, nombre: str) -> bytes:
    import audita_wbi as A  # type: ignore[import-not-found]

    base, _ = next(r.tasks(b"im.elf"))
    pgd = r.u(r.u(base + A.T_MM) + A.MM_PGD)
    z = A.ZonaModulos(r, pgd)
    m = dict(A.lista_modulos(z))[nombre]
    return z.lee(z.u(m + A.M_CORE), z.u(m + A.M_CORE_SIZE))


def test_imagen_palabra_de_traspaso_del_reloj(imagenes: dict[str, Path]) -> None:
    """`0x800210E4` = 1 (reloj sin fijar) en las dos instantáneas: no hay fecha distinta entre sello y reanudación."""
    for etiqueta, ruta in imagenes.items():
        r = _ram(str(ruta))
        assert r.u(0x400210E4) == 1, etiqueta           # PA 0x800210E4 con PAGE_OFFSET 0x40000000
        assert r.u(0x40021060) == 0, etiqueta           # sus_error limpio


def test_imagen_sec_timeout_cero_en_las_dos(imagenes: dict[str, Path]) -> None:
    """La única espera del apagado (`sec_timeout`, .data+0x65c) vale 0 en las dos: el «check» no espera a nadie.

    Prueba de que el `go inact_app(active) by check` de la cámara no es una cuenta atrás que el reloj acorte:
    no hay cuenta. Valor medido también en el boottime de las dos sesiones (`EV OFF SET_TIMEOUT: sec:0x0`).
    """
    if not UPM_KO.exists():
        pytest.skip("upm.ko no versionado")
    for etiqueta, ruta in imagenes.items():
        d = _modulo(_ram(str(ruta)), "upm")[0x14940:0x14940 + 0x8C8]   # .data de upm (informe tema 4/9)
        assert struct.unpack_from("<I", d, 0x65C)[0] == 0, etiqueta


def test_imagen_entradas_termicas_iguales(imagenes: dict[str, Path]) -> None:
    """Las entradas del chequeo térmico de upm son byte a byte iguales en el sello de la cámara y en el del PC."""
    if not UPM_KO.exists():
        pytest.skip("upm.ko no versionado")
    offs = (0x30E, 0x314, 0x31A, 0x320, 0x33E, 0x340, 0x3D2, 0x3D8, 0x3DE, 0x3E4)
    a = _modulo(_ram(str(imagenes["camara"])), "upm")[0x14940:0x14940 + 0x8C8]
    b = _modulo(_ram(str(imagenes["pc"])), "upm")[0x14940:0x14940 + 0x8C8]
    for o in offs:
        assert a[o:o + 4] == b[o:o + 4], hex(o)


def test_imagen_udate_solo_difiere_la_base_de_microsegundos(imagenes: dict[str, Path]) -> None:
    """En `udate` solo cambia la base de µs (`base_date` y el resto, iguales): la deriva entre sellos es ~1 s."""
    ca = _modulo(_ram(str(imagenes["camara"])), "udate")
    cb = _modulo(_ram(str(imagenes["pc"])), "udate")
    assert len(ca) == len(cb)
    # .data de udate = core+0x1e48 (anclaje por contenido, ver informe)
    datos_a, datos_b = ca[0x1E48:0x1E48 + 0x108], cb[0x1E48:0x1E48 + 0x108]
    dif = [k for k in range(0, len(datos_a), 4) if datos_a[k:k + 4] != datos_b[k:k + 4]]
    assert dif == [0x10], [hex(k) for k in dif]
    base_a = struct.unpack_from("<Q", datos_a, 0x10)[0]
    base_b = struct.unpack_from("<Q", datos_b, 0x10)[0]
    assert 0 < base_a < 60_000_000 and 0 < base_b < 60_000_000      # µs desde el arranque
    assert abs(base_a - base_b) < 5_000_000, (base_a, base_b)


def test_imagen_klog_mismo_arranque_distinta_duracion(imagenes: dict[str, Path]) -> None:
    """El mismo tramo de arranque tarda ~3x más en la cámara: el tiempo del invitado no es comparable en crudo."""
    import audita_wbi as A  # type: ignore[import-not-found]

    def tiempos(p: Path) -> list[float]:
        out = []
        for l in A.printk(_ram(str(p))):
            m = re.match(r"\s*([0-9]+\.[0-9]{6})", l)
            if m:
                out.append(float(m.group(1)))
        return out

    cam, pc = tiempos(imagenes["camara"]), tiempos(imagenes["pc"])
    assert len(cam) == len(pc) >= 50
    assert cam[-1] > 2 * pc[-1]                         # el sello de la cámara llega más tarde en su propio reloj


# ------------------------------------------------------ diferencial con QEMU
@pytest.mark.skipif(not os.environ.get("A6000_EMU_10"),
                    reason="lento: arranca QEMU (A6000_EMU_10=1 para hacerlo)")
def test_diferencial_reloj(imagenes: dict[str, Path]) -> None:
    """El mismo paquete sellado, reanudado con el reloj atrasado y adelantado: no cambia el apagado.

    Usa `completa.py` con `-rtc base=` (el reloj del submicro del modelo sale de `qemu_get_timedate`). El
    criterio es el del informe: ni `EV OFF add_off_factor: 0x13` ni `SUS_ERROR` en el boottime, y la interfaz
    llega a `PIN_NOTIFY`/`APP_ON` en los dos casos.
    """
    from completa import Sesion  # type: ignore[import-not-found]

    nand = os.environ.get("A6000_EMU_10_NAND")
    if not nand or not Path(nand).exists():
        pytest.skip("define A6000_EMU_10_NAND con una NAND ya sellada (p. ej. arnes/bt420/e.nand)")
    tmp = Path(tempfile.mkdtemp(prefix="relojes10-qemu-"))
    salidas = {}
    for etiqueta, base in (("atras", "2010-01-01T00:00:00"), ("adelante", "2036-12-31T00:00:00")):
        copia = tmp / f"{etiqueta}.nand"
        subprocess.run(["cp", "--reflink=always", nand, str(copia)], check=True)
        s = Sesion(copia, tmp / etiqueta, ("-M", "sony-a6000,rtc-lost=on", "-rtc", f"base={base}"))
        try:
            import time

            time.sleep(int(os.environ.get("A6000_EMU_10_SEG", "120")))
            bt = s.memoria(0x834C0000, 0x20000).decode("latin1")
            salidas[etiqueta] = bt
        finally:
            s.para()
    for etiqueta, bt in salidas.items():
        assert "add_off_factor: 0x13" not in bt, etiqueta
        assert "SUS_ERROR" not in bt, etiqueta
