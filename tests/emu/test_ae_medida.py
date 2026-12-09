"""AE-EMU-MEDIDA — la herramienta que mide la AE en la máquina completa.

Lo que se fija aquí es el contrato de la medida, no la corrida (esa necesita QEMU y una
NAND sellada, y va en `build/emu434/<nombre>`):

1. La rejilla de fotometría se lee con la forma verificada en bytes: `R(0x17D4) + 0x1EC`,
   9 filas de 11 zonas de 12 B, con la media de cada zona = `suma // cuenta`.
2. Si el destino todavía no es DRAM (arranque temprano) la lectura se declara no hecha en
   vez de devolver ceros como si fueran una medida.
3. Los ocho sitios de la cadena de la AE siguen en el guion de gdb: si alguien renombra o
   mueve uno, la prueba falla antes de que la corrida mienta.
4. `reinicia.sh` reescribe la ruta de la sesión en los ayudantes: los nombres con guion
   (los de esta sesión) también tienen que quedar reescritos — el `[a-z0-9]*` de antes los
   dejaba apuntando a la sesión anterior.
"""
from __future__ import annotations

import importlib.util
import re
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
RUTA = RAIZ / "scripts/emu_pruebas/ae_medida.py"


def _modulo():
    spec = importlib.util.spec_from_file_location("ae_medida", RUTA)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


@pytest.fixture(scope="module")
def AE():
    return _modulo()


def _hex(datos: bytes) -> dict:
    return {"ok": True, "hex": datos.hex()}


def test_rejilla_lee_9x11_zonas_de_12_bytes(AE, tmp_path, monkeypatch):
    """Cada zona: count u16 en +0, sum u32 en +4, tercero u32 en +8; media = sum // count."""
    ctx = 0x96580F28
    filas = {}
    for fila in range(9):
        d = bytearray()
        for col in range(11):
            cuenta, suma = 0x400, 0x400 * (190 + 10 * col)
            # 12 B por zona: count u16 en +0, dos bytes sin identificar en +2,
            # sum u32 en +4 y el tercer u32 en +8
            d += cuenta.to_bytes(2, "little") + b"\x00\x00" + suma.to_bytes(4, "little")
            d += (suma // 2).to_bytes(4, "little")
        filas[ctx + 0x1EC + fila * 0x84] = bytes(d)

    def falso(peticion, carpeta, tope=60):
        if peticion["pa"] == 0xF3030000 + 0x17D4:
            return _hex(ctx.to_bytes(4, "little"))
        return _hex(filas[peticion["pa"]])

    monkeypatch.setattr(AE, "api", falso)
    r = AE.rejilla(tmp_path)
    assert r["ok"] and r["ctx"] == "0x96580f28"
    assert len(r["filas"]) == 9 and len(r["filas"][0]) == 11
    assert r["filas"][0][0]["cuenta"] == 0x400
    assert r["filas"][0][0]["media"] == 190 + 0
    assert r["filas"][8][10]["media"] == 190 + 100
    assert r["filas"][3][4]["tercero"] == (0x400 * 230) // 2


def test_rejilla_no_inventa_medida_sin_dram(AE, tmp_path, monkeypatch):
    """Con el destino fuera de DRAM (arranque temprano) se dice que no se midió."""
    monkeypatch.setattr(AE, "api", lambda *a, **k: _hex((0x1).to_bytes(4, "little")))
    r = AE.rejilla(tmp_path)
    assert r["ok"] is False and r["ctx"] == "0x1" and "DRAM" in r["nota"]


def test_rejilla_con_cuenta_cero_no_divide(AE, tmp_path, monkeypatch):
    """El firmware divide sin comprobar el divisor; la herramienta no puede reventar."""
    ctx = 0x96580F28
    zona = (0).to_bytes(2, "little") + b"\x00\x00" + (0).to_bytes(4, "little") + (0).to_bytes(4, "little")

    def falso(peticion, carpeta, tope=60):
        if peticion["pa"] == 0xF3030000 + 0x17D4:
            return _hex(ctx.to_bytes(4, "little"))
        return _hex(zona * 11)

    monkeypatch.setattr(AE, "api", falso)
    r = AE.rejilla(tmp_path)
    assert r["ok"] and r["filas"][0][0]["media"] is None


def test_el_guion_de_gdb_lleva_los_ocho_sitios(AE):
    """Si desaparece un sitio de la cadena, la corrida mediría la mitad y callaría."""
    texto = AE.GDB_PLANTILLA.format(puerto=1234, decision=AE.DECISION, metering=AE.METERING,
                                    ae_float=AE.AE_FLOAT, coupler=AE.COUPLER, apply=AE.APPLY,
                                    starter=AE.STARTER, handlers=AE.HANDLERS, p_ae=AE.P_AE,
                                    limite=60, volcado="/tmp/x.bin")
    for sitio in (AE.DECISION, AE.METERING, AE.AE_FLOAT, AE.COUPLER, AE.APPLY, AE.STARTER,
                  *AE.HANDLERS):
        assert f"break *0x{sitio:x}" in texto
    # el objeto de la AE se lee por el puntero del .bss, no por una dirección fija
    assert "*(unsigned int*)0x43eae26c" in texto


def test_reinicia_reescribe_nombres_con_guion():
    """El patrón de `reinicia.sh` tiene que cubrir los nombres de sesión con guion."""
    script = (RAIZ / "scripts/emu_pruebas/reinicia.sh").read_text()
    m = re.search(r's\|build/emu434/\[([^\]]+)\]\*\|', script)
    assert m, "no se encontró la expresión de reescritura de la ruta de la sesión"
    patron = m.group(1)
    for nombre in ("s5", "ae-a-clara", "ae_med_2", "A1"):
        assert re.fullmatch(f"[{patron}]+", nombre), f"{nombre} no lo cubre [{patron}]"
    assert not re.fullmatch(f"[{patron}]+", "build/emu434")
