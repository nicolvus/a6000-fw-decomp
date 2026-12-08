"""Las maestras no se arrancan: `Sesion` lo impide con un mensaje claro (D-21).

Medido (D-21): el invitado **escribe** la NAND en cada arranque —sella la WBI y deja marcas de
arranque—, así que el maestro recién provisionado llega a `init` (364 líneas de `klog` en
`runs/acept-cfw4`) y el mismo fichero, después de haberlo arrancado una vez, se queda en 107
(`Restarting tasks … done.` y nada más, `runs/acept-cfw3`). Arrancar una maestra «para mirar»
invalida las corridas siguientes, y el fallo se lee como «el CFW no arranca».

La comprobación es una función aparte (`completa.revisa_maestra`) y la llama `Sesion.__init__`
antes de lanzar QEMU: así el error sale sin arrancar nada y se puede probar sin QEMU.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(RAIZ / "scripts/emu")]

import completa as K


def test_las_maestras_son_la_sellada_y_el_perfil():
    """La lista es la de verdad: `runs/esc184/escalera.nand` y `runs/esc184/perfil-camara/perfil.nand`."""
    assert K.SELLADA_NAND == K.MAQ / "runs/esc184/escalera.nand"
    assert K.PERFIL_CAMARA / "perfil.nand" in K.maestras()
    assert K.SELLADA_NAND in K.maestras()


def test_arrancar_la_maestra_falla_con_mensaje(tmp_path):
    """La maestra no arranca: `SystemExit` con el motivo y con lo que hay que hacer."""
    with pytest.raises(SystemExit) as e:
        K.revisa_maestra(K.SELLADA_NAND)
    texto = str(e.value)
    assert "maestra" in texto and "solo lectura" in texto
    assert "copia" in texto, "el mensaje tiene que decir que se arranca una copia"


def test_arrancar_el_perfil_maestro_falla_con_mensaje():
    with pytest.raises(SystemExit) as e:
        K.revisa_maestra(K.PERFIL_CAMARA / "perfil.nand")
    assert "perfil" in str(e.value)


def test_una_copia_si_arranca(tmp_path):
    """La copia con otro nombre (lo que hacen `aceptar.py` y `copia_perfil`) pasa el control."""
    copia = tmp_path / "escalera.nand"
    copia.write_bytes(b"\xff" * 16)
    K.revisa_maestra(copia)                       # no levanta
    K.revisa_maestra(K.SELLADA_NAND.with_name("escalera-copia.nand"))   # ni una ruta hermana


def test_sesion_llama_al_control_antes_de_arrancar():
    """`Sesion.__init__` pasa por el control: si no, la protección no sirve de nada."""
    fuente = (RAIZ / "scripts/emu/completa.py").read_text(encoding="utf-8")
    init = fuente[fuente.index("class Sesion:"):]
    init = init[:init.index("def vivo(")]
    assert "revisa_maestra(nand)" in init
    assert init.index("revisa_maestra(nand)") < init.index("subprocess.Popen")
