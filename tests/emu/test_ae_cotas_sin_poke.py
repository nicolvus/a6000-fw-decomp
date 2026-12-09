"""El 206: las cotas de Tv de la línea de programa se sirven como VENTANA, nunca por poke.

Lo que se vigila, y por qué (todo medido el 09-12-2026):

  * la decisión de la AE (`0x437B061C`) lee dos cotas del objeto que devuelve el getter
    `0x4383fb6c` (`arg3 = ese objeto + 8` ⇒ `[arg3+0x1a]`/`[arg3+0x1c]`, o sea
    `[0x43EA5B4C+0x22]`/`[+0x24]`) y termina en `r7 = max(r7, min(r6, [sl+0x3a]))`, con
    `sl = *(0x43EAE26C)`.  Sin servir esas dos cotas la AE no pasa de 1/1,4 s por mucha
    luz que mida (Ev100 4,2 contra 9,52 del ancla): son DDR restaurada, no las calcula el
    firmware del arranque (D-43n/D-43o).
  * servir la salida de la medida **por poke** no funciona (el invitado reescribe el campo)
    y, cuando el poke cae dentro de la propia región de memoria del dispositivo, el guardián
    de reentrada de QEMU lo descarta: `system/memory.c` bloquea cualquier IO de un
    dispositivo sobre una MemoryRegion suya (`mr->dev->mem_reentrancy_guard`) y avisa
    `Blocked re-entrant IO on MemoryRegion: cxd90014-opd.ae-pl`
    (`build/emu434/ae-m2/vm/qemu.log:12`).  Por eso las dos cotas del tramo de la línea de
    programa van **sólo** como ventana de 2 B (`opd_ae_ventana_read`), y los pokes que
    quedan son únicamente al objeto de la AE en DRAM (`+0x38`, `+0x3a`), que no es región
    de dispositivo.
  * las palancas tienen que seguir apagadas por omisión: sin `-global` el emulador se
    comporta como el invitado.

Este test falla con el 206 tal como estaba antes del arreglo (el bloque `medida_ae_pl` de
`opd_medida_ae_actualiza` hacía `opd_poke_u16(s, obj + 0x22, …)`).
"""

from __future__ import annotations

import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
PARCHE = RAIZ / "scripts/emu_pruebas/parches/206-medida-ae-cotas.patch"
AUDIT = Path("/home/nicolas/Documents/a6000/work/auditoria-427-codex/scripts/emu/maquina")
PARCHE_AUDIT = AUDIT / "206-medida-ae-cotas.patch"
MOTOR = Path.home() / ".cache/a6000-emu/emu-fidelidad/a6000-qemu/qemu"


def _texto() -> str:
    return PARCHE.read_text()


def _anadidas(texto: str) -> str:
    """Sólo las líneas que el parche añade (`+`, sin la cabecera `+++`)."""
    return "\n".join(l for l in texto.splitlines()
                     if l.startswith("+") and not l.startswith("+++"))


def test_el_patch_esta_en_los_dos_repos() -> None:
    assert PARCHE.is_file()
    if PARCHE_AUDIT.parent.is_dir():
        assert PARCHE_AUDIT.read_text() == PARCHE.read_text(), \
            "la copia del motor y la del repo de pruebas tienen que ser la misma"


def test_las_cotas_de_la_linea_de_programa_van_como_ventana() -> None:
    nuevo = _anadidas(_texto())
    assert '"cxd90014-opd.ae-pl"' in nuevo, "falta la región de la ventana de las cotas"
    assert "memory_region_add_subregion_overlap" in nuevo
    assert "campo_pl[2] = { 0x22, 0x24 }" in nuevo, "las cotas son +0x22 y +0x24 del objeto"
    assert ("DEFINE_PROP_UINT32(\"medida-ae-pl-obj\", CxdOpdState, medida_ae_pl_obj, 0x43EA5B4C)"
            in nuevo), "el objeto por omisión es el del getter 0x4383fb6c"
    # el handler de lectura tiene que devolver el modelo para los dos campos
    assert "w->campo == 0x22 && s->medida_ae_suelo" in nuevo
    assert "w->campo == 0x24 && s->medida_ae_techo" in nuevo


def test_ningun_poke_del_opd_escribe_en_su_propia_region() -> None:
    nuevo = _anadidas(_texto())
    assert "opd_poke_u16(s, obj + 0x22" not in nuevo, \
        "el poke de +0x22 cae dentro de cxd90014-opd.ae-pl y QEMU lo bloquea"
    assert "opd_poke_u16(s, obj + 0x24" not in nuevo, \
        "el poke de +0x24 cae dentro de cxd90014-opd.ae-pl y QEMU lo bloquea"
    destinos = set(re.findall(r"opd_poke_u16\(s, obj \+ (0x[0-9a-fA-F]+)", nuevo))
    assert destinos == {"0x3a", "0x38"}, \
        f"los únicos pokes admitidos son al objeto de la AE en DRAM; hay {sorted(destinos)}"
    assert "mem_reentrancy_guard" in nuevo, "el motivo medido tiene que quedar escrito"


def test_las_palancas_del_206_siguen_apagadas_por_omision() -> None:
    nuevo = _anadidas(_texto())
    assert 'DEFINE_PROP_BOOL("medida-ae-pl", CxdOpdState, medida_ae_pl, false)' in nuevo
    assert 'DEFINE_PROP_UINT32("medida-ae-suelo", CxdOpdState, medida_ae_suelo, 0)' in nuevo


def test_el_motor_bloquea_la_io_reentrante_del_dispositivo() -> None:
    """El aviso que se midió no era del modelo: es el guardián de QEMU (queda escrito)."""
    memoria = MOTOR / "system/memory.c"
    if not memoria.is_file():
        import pytest

        pytest.skip("el árbol del motor no está en esta máquina")
    texto = memoria.read_text()
    assert "Blocked re-entrant IO on MemoryRegion" in texto
    assert "mem_reentrancy_guard.engaged_in_io" in texto
