"""Contrato estático del visor/EVF (G22 fila 14): comportamiento de `visor_contract.py`.

Sin VM, sin cámara y sin ejecutar firmware. Se prueban los caminos reales del comprobador:
ausencia de ELF (SKIP), ELF ilegible o truncado (FALLO declarado, sin excepción), dato alterado
(FALLO) y el firmware de referencia completo. Los 8 B por función son identidad superficial
(arranque de la función), no validan semántica; eso lo dice el documento, no el test.
"""

from __future__ import annotations

import struct
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "scripts" / "gui" / "harness"))

import visor_contract as vc


@pytest.fixture(scope="module")
def referencia() -> tuple[Path, Path]:
    obj, sca = vc.REF / "libObj.so", vc.REF / "libScalarDaemon.so"
    if not (obj.is_file() and sca.is_file()):
        pytest.skip("ELF de referencia del firmware no disponible en este árbol")
    return obj, sca


def test_sin_elf_todo_es_skip_y_exit_2():
    salida = vc.verifica(
        Path("/no/existe/libObj.so"), Path("/no/existe/libScalarDaemon.so")
    )
    assert salida
    assert all(estado == "SKIP" for estado, _n, _d in salida)
    assert (
        vc.main(
            ["--libobj", "/no/existe/libObj.so", "--scalardaemon", "/no/existe/sca.so"]
        )
        == 2
    )


def test_lectura_imposible_es_fallo_declarado_sin_excepcion(monkeypatch, referencia):
    obj, sca = referencia

    def denegado(self: Path) -> bytes:
        raise PermissionError(13, "denegado")

    monkeypatch.setattr(Path, "read_bytes", denegado)
    salida = vc.verifica(obj, sca)
    fallos = [s for s in salida if s[0] == "FALLO"]
    assert len(fallos) == 2 and all("no se pudo leer" in s[2] for s in fallos), salida
    assert vc.main(["--libobj", str(obj), "--scalardaemon", str(sca)]) == 1


def test_elf_truncado_es_fallo_declarado_sin_excepcion(tmp_path, referencia):
    obj, sca = referencia
    roto = tmp_path / "libObj.so"
    roto.write_bytes(obj.read_bytes()[:4096])
    salida = vc.verifica(roto, sca)
    fallos = [s for s in salida if s[0] == "FALLO"]
    assert fallos and "truncado" in fallos[0][2]
    assert any(estado == "SKIP" for estado, _n, _d in salida), (
        "sin datos válidos de libObj, sus pasos son SKIP"
    )
    assert vc.main(["--libobj", str(roto), "--scalardaemon", str(sca)]) == 1


def test_literal_alterado_es_fallo_y_exit_1(tmp_path, referencia):
    obj, sca = referencia
    roto = tmp_path / "libScalarDaemon.so"
    crudo = bytearray(sca.read_bytes())
    va, esperado = vc.LITERALES["libScalarDaemon"][0]
    struct.pack_into("<I", crudo, va, esperado ^ 0xFF)
    roto.write_bytes(bytes(crudo))
    salida = vc.verifica(obj, roto)
    fallos = [s for s in salida if s[0] == "FALLO"]
    assert len(fallos) == 1 and f"literal@{va:#x}" in fallos[0][1], fallos
    assert vc.main(["--libobj", str(obj), "--scalardaemon", str(roto)]) == 1


def test_firmware_de_referencia_pasa_el_contrato(referencia):
    obj, sca = referencia
    salida = vc.verifica(obj, sca)
    assert not [s for s in salida if s[0] == "FALLO"], salida
    assert vc.main(["--libobj", str(obj), "--scalardaemon", str(sca)]) == 0
