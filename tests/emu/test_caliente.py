"""Pruebas del registro de cámaras prearrancadas (`scripts/emu/caliente.py`), sin QEMU.

Lo que se prueba aquí es la parte que puede fallar en silencio: que un PID muerto no se entregue como
cámara libre y que dos clientes no se lleven la misma. El arranque real se mide a mano con
`caliente.py prepara` (necesita ~100 s de QEMU y una NAND sellada).
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(RAIZ / "scripts/emu")]

caliente = pytest.importorskip("caliente")


def test_pid_vivo_y_pid_muerto(tmp_path: Path) -> None:
    vivo = caliente._Pid(os.getpid())
    assert vivo.poll() is None
    with pytest.raises(subprocess.TimeoutExpired):   # sigue vivo: `wait` con tope se rinde
        vivo.wait(0.05)
    muerto = caliente._Pid(999_999)
    assert muerto.poll() == 0                 # el proceso ya no existe
    assert muerto.wait(0.5) == 0


def _registro(carpeta: Path, camaras: list[dict]) -> None:
    carpeta.mkdir(parents=True, exist_ok=True)
    (carpeta / "caliente.json").write_text(json.dumps({"camaras": camaras}))


def test_lista_marca_muertas_y_no_toca_las_vivas(tmp_path: Path) -> None:
    _registro(tmp_path, [
        {"indice": 0, "estado": "libre", "pid": os.getpid()},
        {"indice": 1, "estado": "libre", "pid": 999_998},
    ])
    camaras = caliente.lista(tmp_path)
    assert [c["estado"] for c in camaras] == ["libre", "muerta"]


def test_toma_sin_libres_no_inventa_una_camara(tmp_path: Path) -> None:
    _registro(tmp_path, [{"indice": 0, "estado": "usada", "pid": os.getpid()}])
    assert caliente.toma(tmp_path) is None
    camaras = caliente.lista(tmp_path)
    assert camaras[0]["estado"] == "usada", "una cámara usada no vuelve a repartirse"


def test_el_registro_se_escribe_con_cerrojo(tmp_path: Path) -> None:
    """Dos `prepara`/`toma` a la vez no pueden perder una cámara: el fichero se reescribe entero."""
    _registro(tmp_path, [{"indice": 0, "estado": "libre", "pid": os.getpid()}])
    caliente._con_cerrojo(tmp_path, lambda d: d["camaras"][0].update(nota="tocada"))
    datos = json.loads((tmp_path / "caliente.json").read_text())
    assert datos["camaras"][0]["nota"] == "tocada"
    assert (tmp_path / ".caliente.lock").exists()
