"""G57 / F2 — regresión del ajuste en el Backup con el que se prueba el Focus Bracket en el emulador.

El ajuste («Focus Bracket» = N y su paso) no lo escribe el menú en la prueba: se escribe en el `/setting/Backup.bin` del volcado de la cámara,
que es exactamente el mismo fichero y los mismos ids que tocaría el menú. Estas pruebas fijan las tres propiedades que hacen fiable ese atajo:

1. sobre el Backup **real** de la cámara los dos ids son propiedades de 1 B a cero y el checksum guardado es la suma simple (si dejara de serlo,
   `fija_backup` no puede inventarse el formato: falla);
2. tras el cambio, el checksum es coherente con el contenido y solo cambian los dos valores y la suma;
3. el volcado que se le da a la escalera acaba con los valores puestos en su `/setting` (es lo que verá la cámara al arrancar).
"""
import struct
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "scripts/emu"), str(ROOT / "build/emu425"),
                str(ROOT / "scripts/g57")]
import camara as C
import prepara_nand_fb as PRE
import prueba_emulador_fb as P

DUMP = PRE.DUMP
sin_volcado = pytest.mark.skipif(DUMP is None or not Path(DUMP).exists(), reason="sin volcado de la cámara")


@pytest.fixture(scope="module")
def backup_real() -> bytes:
    if DUMP is None or not Path(DUMP).exists():
        pytest.skip("sin volcado de la cámara")
    return PRE.backup_del_volcado(Path(DUMP))


@sin_volcado
def test_ids_reales_y_checksum(backup_real):
    b = C.Backup(backup_real)
    guardado = struct.unpack_from("<I", backup_real, 0x20)[0]
    assert guardado == b.suma(), "el checksum del Backup de la cámara no es la suma simple"
    for pid in (P.FB_N, P.FB_PASO):
        e = b.entrada(pid)
        assert e is not None, f"el Backup no tiene el id 0x{pid:X} (¿build sin la fila del CFW?)"
        _attr, ptr = struct.unpack_from("<HI", backup_real, e)
        assert ptr >> 24 == 1, f"0x{pid:X} no es de 1 B"
        assert backup_real[ptr & 0xFFFFFF] == 0, f"0x{pid:X} no está a cero en el volcado"


@sin_volcado
@pytest.mark.parametrize("n", sorted(P.IDX_N))
def test_fija_backup_deja_la_serie(backup_real, n):
    nuevo, diag = P.fija_backup(backup_real, {P.FB_N: P.IDX_N[n], P.FB_PASO: P.IDX_GRUESO})
    b = C.Backup(nuevo)
    assert b.get(P.FB_N) == bytes([P.IDX_N[n]])
    assert b.get(P.FB_PASO) == bytes([P.IDX_GRUESO])
    assert struct.unpack_from("<I", nuevo, 0x20)[0] == b.suma()
    assert len(nuevo) == len(backup_real)
    cambiados = [i for i, (a, x) in enumerate(zip(backup_real, nuevo)) if a != x]
    assert len(cambiados) == 3, [hex(i) for i in cambiados]       # los dos valores y un byte de la suma
    assert diag["checksum_guardado"] == diag["suma"]


@sin_volcado
def test_checksum_estricto(backup_real, tmp_path):
    roto = bytearray(backup_real)
    roto[0x4000] ^= 0xFF                                          # un byte del cuerpo: la suma ya no cuadra
    with pytest.raises(ValueError, match="checksum"):
        P.fija_backup(bytes(roto), {P.FB_N: 1, P.FB_PASO: P.IDX_GRUESO})
    nuevo, diag = P.fija_backup(bytes(roto), {P.FB_N: 1, P.FB_PASO: P.IDX_GRUESO}, estricto=False)
    assert "desfase" in diag                                     # se puede reparar, dejando constancia
    assert struct.unpack_from("<I", nuevo, 0x20)[0] == C.Backup(nuevo).suma()


@sin_volcado
def test_rechaza_id_que_no_es_hueco(backup_real):
    b = C.Backup(backup_real)
    ocupado = next(pid for pid in (0x1070107, 0x107021A, 0x1070210)     # Film, Grano, fila Kodak: ya tienen valor
                   if (v := b.get(pid)) is not None and v not in (b"", b"\0", b"\0\0"))
    with pytest.raises(ValueError, match="no es una propiedad de 1 B a cero|no es de 1 B"):
        P.fija_backup(backup_real, {ocupado: 1})


@sin_volcado
def test_el_volcado_acaba_con_el_ajuste(tmp_path):
    """El volcado pesa 495 MB: se escribe en `build/` (no en `/tmp`, que es un tmpfs de 7,7 GB compartido y se llena)."""
    import shutil

    destino = ROOT / "build/g57-test-volcado"
    shutil.rmtree(destino, ignore_errors=True)
    destino.mkdir(parents=True, exist_ok=True)
    try:
        volcado, diag = PRE.volcado_con_ajuste(destino)
    except OSError as e:                                     # sin sitio: no es un fallo del código
        pytest.skip(f"sin espacio para el volcado de prueba: {e}")
    finally:
        pass
    b = C.Backup(PRE.backup_del_volcado(volcado))
    assert b.get(P.FB_N) == bytes([P.IDX_N[3]]), "el /setting del volcado no lleva «Focus Bracket» = 3"
    assert b.get(P.FB_PASO) == bytes([P.IDX_GRUESO]), "el /setting del volcado no lleva el paso «Grueso»"
    assert diag["en_el_volcado"] == {hex(P.FB_N): "01", hex(P.FB_PASO): "02"}
    assert diag["instala"] == [f"/setting/Backup.bin {len(PRE.backup_del_volcado(volcado))} B"]
    shutil.rmtree(destino, ignore_errors=True)
