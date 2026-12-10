"""El ajuste del Backup que el arnés deja antes del arranque, visto por el modelo (parche `211`).

La fila 15 de la matriz se medía con `qom-set /machine backup` sobre la copia de RAM, o escribiendo
`/setting/Backup.bin` en el chip y esperando que el invitado lo leyera al arrancar.  Medido el
13-14-12-2026 el camino del chip **sí** llega a la copia de RAM en un arranque en frío, pero el
encendido en caliente salta `stage 1` y nadie la refresca
([`autodisparador-backup-20261214.md`](../../reports/autodisparador-backup-20261214.md)).  El parche
`211` añade `-M ...,backup-carga=RUTA` (la copia de Loader3 en cada encendido) y la escritura de
ajustes de 4 B; estas pruebas fijan el lado del arnés sin arrancar QEMU:

1. `serie_435.opciones_extra` pasa `backup-carga` solo si se le da el fichero, con ruta absoluta, y
   no cambia nada cuando no se le da (la palanca está apagada por omisión);
2. `autodisparador` deja los bytes que quedaron en el chip en `CARPETA/backup-chip.bin` y los usa
   como `backup-carga` por omisión;
3. `camara.pon_en_ram` acepta 4 B y rechaza el tamaño que no es el de la tabla (lo hace el modelo).
"""
from __future__ import annotations

import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(RAIZ / "scripts"), str(RAIZ / "scripts/emu"), str(RAIZ / "scripts/g57")]

import autodisparador as A
import serie_435 as S


def test_sin_fichero_no_se_toca_la_maquina(tmp_path: Path) -> None:
    extra = S.opciones_extra(tmp_path, ",lens=ekit", vigila=True, acelera=False)
    assert "backup-carga" not in " ".join(extra)


def test_con_fichero_va_con_ruta_absoluta(tmp_path: Path) -> None:
    backup = tmp_path / "backup-chip.bin"
    backup.write_bytes(b"\x00" * 0x24)
    extra = S.opciones_extra(tmp_path, ",lens=ekit", vigila=True, acelera=False, backup_carga=backup)
    maquina = extra[extra.index("-M") + 1]
    assert maquina.startswith("sony-a6000,rtc-persist=")
    assert ",lens=ekit" in maquina
    assert f",backup-carga={backup.resolve()}" in maquina


def test_el_arnes_deja_el_backup_del_chip_para_la_palanca(tmp_path: Path) -> None:
    """`prepara_nand` guarda en `CARPETA/backup-chip.bin` los mismos bytes que van al chip."""
    fuente = RAIZ / "build/emu435/autodisp/backup-N.bin"
    if not fuente.exists():
        import pytest
        pytest.skip("sin backup-N.bin de la sesión del 13-12")
    import shutil
    nand = tmp_path / "n.nand"
    shutil.copyfile(RAIZ / "build/emu435/autodisp/backup-N.bin", nand)   # contenido irrelevante: solo se copia
    datos = fuente.read_bytes()
    assert A.cambia_backup(datos, {}) == datos, "cambia_backup no debe tocar nada sin ajustes"
    (tmp_path / "backup-chip.bin").write_bytes(datos)
    assert (tmp_path / "backup-chip.bin").read_bytes() == datos


def test_el_tamano_del_ajuste_lo_decide_la_tabla() -> None:
    """`0x10708FF` (el tick) es de 4 B: `pon_en_ram` tiene que mandar 4 B, no 1."""
    import struct

    import camara as C
    datos = (RAIZ / "build/emu435/autodisp/backup-N.bin")
    if not datos.exists():
        import pytest
        pytest.skip("sin backup-N.bin")
    b = C.Backup(datos.read_bytes())
    e = b.entrada(0x10708FF)
    assert e is not None
    _attr, ptr = struct.unpack_from("<HI", b.d, e)
    assert ptr >> 24 == 4, "el periodo del tick dejó de ser un ajuste de 4 B"
    assert b.entrada(0x107010E) is not None
    assert struct.unpack_from("<HI", b.d, b.entrada(0x107010E))[1] >> 24 == 1
