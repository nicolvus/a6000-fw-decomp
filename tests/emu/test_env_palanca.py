"""`env_extra` en el arnés: encender una palanca del modelo en una corrida, sin tocar el entorno.

Las palancas del modelo se encienden por entorno (`A6K_COPIA_CALIDA`, `A6K_WATCH_CALIDA`,
`A6K_WDT_INSTR`…), así que medir con una puesta exigía exportarla en el proceso que lanza las
corridas y no se podía tener dos pruebas con palancas distintas a la vez.  `Sesion(env_extra=…)` la
mezcla **después** de `entorno()` (por eso puede pisar lo que haya) y `arranques_perfil(env_extra=…)`
la reparte por arranque sustituyendo `{i}`, para que cada uno deje su evidencia en su carpeta.

La primera prueba falla antes del cambio (`Sesion` no tenía `env_extra`).
"""
from __future__ import annotations

import inspect
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(RAIZ / "scripts"), str(RAIZ / "scripts/emu")]

import completa  # noqa: E402


def test_sesion_acepta_y_mezcla_entorno_por_corrida():
    firma = inspect.signature(completa.Sesion.__init__)
    assert "env_extra" in firma.parameters
    assert firma.parameters["env_extra"].default is None          # sin él, nada cambia
    fuente = inspect.getsource(completa.Sesion.__init__)
    i = fuente.index("env = entorno(nand, sd)")
    assert "env.update(env_extra)" in fuente[i:]                  # después de `entorno()`


def test_arranques_perfil_reparte_el_entorno_por_arranque():
    fuente = inspect.getsource(completa.arranques_perfil)
    assert "env_extra" in inspect.signature(completa.arranques_perfil).parameters
    assert 'v.replace("{i}", str(i))' in fuente
    assert "env_extra=entorno_palanca" in fuente


def test_cada_arranque_deja_su_anillo_klog():
    """Sin el anillo en disco no se puede fechar el oops; `arranques_perfil` lo escribe."""
    fuente = inspect.getsource(completa.arranques_perfil)
    assert '(c / "klog.txt").write_text(' in fuente


def test_entorno_sigue_siendo_el_del_modelo_cuando_no_hay_palanca():
    """`entorno()` no cambia: `A6K_NAND` y `A6K_AUDIO` siguen siendo suyos."""
    e = completa.entorno(Path("/tmp/x.nand"))
    assert e["A6K_NAND"].endswith("x.nand") and e["A6K_AUDIO"] == "none"
