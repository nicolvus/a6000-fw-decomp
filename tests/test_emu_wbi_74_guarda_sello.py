"""Guarda de sello (tema 74): el empaquetador no puede aceptar una WBI1 inconsistente.

Todo se hace con imágenes sintéticas construidas aquí (`_wbi`), con la misma cabecera, tabla y
registros LZ77 almacenados que las reales: ningún caso necesita binarios de Sony ni la cámara.
Las palabras de la escalera y del estado son las medidas en el 3.21 de fábrica y en las dos
instantáneas de la cámara (tema 43 §5, tema 48): VERIFICADO EN BYTES en el informe del tema.
"""
import json
import struct
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/wbi"))
import guarda_sello as G

STAT = 0x800523A0
# Palabras reales de la escalera SSBI (leídas del 3.21 de fábrica con fwtool; ver informe).
ESCALERA = bytes.fromhex("02000000" "01 10 a0 e3" "05 00 00 ea" "02 10 a0 e3" "03 00 00 ea"
                         "03 10 a0 e3" "01 00 00 ea" "04 10 a0 e3" "ff ff ff ea"
                         "2c 00 4f e2" "00 10 80 e5".replace(" ", ""))


def _registros(datos: bytes) -> bytes:
    """Registros almacenados 0x0f de 4096 B, la forma que usa Sony para páginas sin comprimir."""
    return b"".join(b"\x0f\x00" + struct.pack("<H", len(t)) + t
                    for t in (datos[i:i + 4096] for i in range(0, len(datos), 4096)))


def _paginas(addr: int, datos: bytes) -> tuple[int, bytes]:
    return addr, datos.ljust((len(datos) + 4095) // 4096 * 4096, b"\0")


def _base() -> list[tuple[int, bytes]]:
    """Tres tramos: datos normales, la escalera+estado y las dos palabras del tema 43."""
    normal = bytes(range(256)) * 32          # 8 KiB reconocibles
    est = bytearray(8 * 1024)                # cubre 0x80052000..0x80054000
    est[STAT - 0x80052000:STAT - 0x80052000 + len(ESCALERA)] = ESCALERA
    pm = bytearray(8 * 1024)                 # cubre 0x80394000..0x80396000
    pm[0x6BC:0x6C0] = struct.pack("<I", 0)   # 0x803946bc pm_is_mem_alive
    estado = bytearray(8 * 1024)             # cubre 0x80379000..0x8037b000
    estado[0x47C:0x480] = struct.pack("<I", 4)  # 0x8037947c pm state
    return [_paginas(0x80000000, normal), _paginas(0x80052000, bytes(est)),
            _paginas(0x80379000, bytes(estado)), _paginas(0x80394000, bytes(pm))]


def _wbi(tramos, firma=b"WBI1", vector=G.VECTOR_SSBOOT, **campos) -> bytes:
    datos, tabla, o_total = bytearray(), bytearray(), 0
    for addr, contenido in tramos:
        comp = _registros(contenido)
        e = [addr, len(comp), 0, 0, len(contenido), (addr - 0x40000000) & 0xFFFFFFFF, 0, 0]
        acc = 0x0F0F0F0F
        for x in e[:7]:
            acc ^= x
        e[7] = acc
        tabla += struct.pack("<8I", *e)
        datos += comp
        o_total += len(contenido)
    cab = {"firma": firma, "nsec": len(tramos), "flag": 9, "vector": vector, "version": G.VERSION,
           "sector": 0x200, "r_data": len(datos), "kstart": 0, "ksize": 0, "kc": 0x0F0F0F0F, "o_data": o_total}
    cab.update(campos)
    cabecera = struct.pack("<4s10I", cab["firma"], cab["nsec"], cab["flag"], cab["vector"],
                           cab["version"], cab["sector"], cab["r_data"], cab["kstart"],
                           cab["ksize"], cab["kc"], cab["o_data"])
    return cabecera.ljust(G.CABECERA, b"\0") + bytes(datos) + bytes(tabla)


def _escribe(tmp_path: Path, nombre: str, datos: bytes) -> Path:
    p = tmp_path / nombre
    p.write_bytes(datos)
    return p


def _corre(tmp_path: Path, *argv: str) -> int:
    sys.argv = ["guarda_sello.py", *map(str, argv)]
    return G.main()


def test_acepta_el_sello_de_referencia(tmp_path):
    assert _corre(tmp_path, _escribe(tmp_path, "wbi.bin", _wbi(_base())),
                  "--json", tmp_path / "i.json") == 0
    informe = json.loads((tmp_path / "i.json").read_text())
    assert informe["veredicto"] == "OK" and informe["escalera"] == {
        "0x800523a4": 1, "0x800523ac": 2, "0x800523b4": 3, "0x800523bc": 4}


def test_acepta_candidato_igual_a_la_base_y_delta_vacio(tmp_path):
    w = _escribe(tmp_path, "wbi.bin", _wbi(_base()))
    assert _corre(tmp_path, w, "--base", w, "--json", tmp_path / "i.json") == 0
    assert json.loads((tmp_path / "i.json").read_text())["diferencias"] == {
        "cabecera": [], "secciones": [], "paginas": []}


@pytest.mark.parametrize("cambio,texto", [
    ({"firma": b"prof"}, "firma"),
    ({"firma": b"WBI0"}, "firma"),
    ({"vector": 0x800523B4}, "resumeVector"),
    ({"version": 0x2006022}, "version"),
    ({"sector": 0x400}, "sectorSize"),
    ({"flag": 8}, "bit 1"),
    ({"kc": 0}, "kernelChecksum"),
])
def test_rechaza_cabecera_que_loader3_rechaza(tmp_path, cambio, texto):
    w = _escribe(tmp_path, "wbi.bin", _wbi(_base(), **cambio))
    assert _corre(tmp_path, w, "--json", tmp_path / "i.json") == 1
    informe = json.loads((tmp_path / "i.json").read_text())
    assert informe["veredicto"] == "RECHAZADO" and any(texto in x for x in informe["violaciones"])


def test_rechaza_meta_checksum_y_longitud(tmp_path):
    d = bytearray(_wbi(_base()))
    rd = struct.unpack_from("<I", d, 24)[0]
    tabla = G.CABECERA + rd
    struct.pack_into("<I", d, tabla + 28, 0xDEADBEEF)   # meta-checksum de la primera sección
    assert _corre(tmp_path, _escribe(tmp_path, "mal.bin", bytes(d))) == 1
    assert _corre(tmp_path, _escribe(tmp_path, "corta.bin", _wbi(_base())[:-4])) == 1


def test_rechaza_seccion_que_solapa(tmp_path):
    tramos = _base() + [_paginas(0x80001000, bytes(4096))]  # dentro del tramo 0x80000000
    assert _corre(tmp_path, _escribe(tmp_path, "solapa.bin", _wbi(tramos))) == 1


def test_acepta_volcado_de_ram_y_recorta_la_cola(tmp_path):
    w = _wbi(_base()) + bytes(range(256)) * 200          # cola de RAM que no es del miembro
    p = _escribe(tmp_path, "volcado.bin", w)
    assert _corre(tmp_path, p, "--json", tmp_path / "i.json") == 0
    informe = json.loads((tmp_path / "i.json").read_text())
    assert informe["recortado_bytes"] == 51200 and informe["bytes"] == len(_wbi(_base()))


def test_rechaza_pagina_sin_declarar_y_acepta_la_declarada(tmp_path):
    base = _escribe(tmp_path, "base.bin", _wbi(_base()))
    tramos = _base()
    addr, datos = tramos[0]
    datos = bytearray(datos)
    datos[0x1000] ^= 0xFF                                # una página distinta de la base
    tramos[0] = (addr, bytes(datos))
    cand = _escribe(tmp_path, "cand.bin", _wbi(tramos))
    assert _corre(tmp_path, cand, "--base", base, "--json", tmp_path / "i.json") == 1
    dif = json.loads((tmp_path / "i.json").read_text())["diferencias"]["paginas"]
    assert [x["va"] for x in dif] == ["0x80001000"] and dif[0]["antes"] != dif[0]["despues"]
    acta = {"esquema": G.ESQUEMA, "base_sha256": G.sha(_wbi(_base())),
            "paginas": [{**dif[0], "motivo": "prueba: una página de datos declarada"}], "cabecera": []}
    a = tmp_path / "acta.json"
    a.write_text(json.dumps(acta))
    assert _corre(tmp_path, cand, "--base", base, "--acta", a) == 0
    acta["paginas"][0]["motivo"] = "PENDIENTE: revisar"
    a.write_text(json.dumps(acta))
    assert _corre(tmp_path, cand, "--base", base, "--acta", a) == 1


def test_rechaza_acta_obsoleta_y_de_otra_base(tmp_path):
    base = _escribe(tmp_path, "base.bin", _wbi(_base()))
    cand = _escribe(tmp_path, "cand.bin", _wbi(_base()))
    a = tmp_path / "acta.json"
    a.write_text(json.dumps({"esquema": G.ESQUEMA, "paginas": [
        {"va": "0x80001000", "antes": "0" * 64, "despues": "1" * 64, "motivo": "x"}], "cabecera": []}))
    assert _corre(tmp_path, cand, "--base", base, "--acta", a) == 1
    a.write_text(json.dumps({"esquema": G.ESQUEMA, "base_sha256": "0" * 64,
                             "paginas": [], "cabecera": []}))
    assert _corre(tmp_path, cand, "--base", base, "--acta", a) == 1


def test_la_ventana_de_la_escalera_no_es_declarable():
    dif = {"paginas": [{"va": "0x80052000", "antes": "a" * 64, "despues": "b" * 64}],
           "cabecera": [], "secciones": []}
    acta = {"esquema": G.ESQUEMA, "paginas": [{**dif["paginas"][0], "motivo": "x"}], "cabecera": []}
    assert any("ventana de la escalera" in x for x in G.cuadra_acta(dif, acta))


def test_solo_se_declaran_los_campos_mutables_de_la_cabecera():
    dif = {"paginas": [], "secciones": [],
           "cabecera": [{"campo": "dataSize", "antes": 1, "despues": 2}]}
    acta = {"esquema": G.ESQUEMA, "paginas": [],
            "cabecera": [{"campo": "dataSize", "antes": 1, "despues": 2, "motivo": "recomprime"}]}
    assert G.cuadra_acta(dif, acta) == []
    dif["cabecera"][0]["campo"] = "numSections"
    acta["cabecera"][0]["campo"] = "numSections"
    assert any("no es declarable" in x for x in G.cuadra_acta(dif, acta))


def test_baja_un_campo_declarado_que_cambia(tmp_path):
    base = _escribe(tmp_path, "base.bin", _wbi(_base()))
    cand = _escribe(tmp_path, "cand.bin", _wbi(_base(), flag=11))
    assert _corre(tmp_path, cand, "--base", base) == 1
    a = tmp_path / "acta.json"
    a.write_text(json.dumps({"esquema": G.ESQUEMA, "base_sha256": G.sha(base.read_bytes()),
                             "paginas": [], "cabecera": [
                                 {"campo": "flag", "antes": 9, "despues": 11,
                                  "motivo": "prueba: bit 1 sin uso declarado"}]}))
    assert _corre(tmp_path, cand, "--base", base, "--acta", a) == 0


def test_borrador_de_acta_no_es_un_aprobado(tmp_path):
    base = _escribe(tmp_path, "base.bin", _wbi(_base()))
    tramos = _base()
    tramos[0] = (tramos[0][0], b"\xAA" * 8192)
    cand = _escribe(tmp_path, "cand.bin", _wbi(tramos))
    borrador = tmp_path / "borrador.json"
    assert _corre(tmp_path, cand, "--base", base, "--nueva-acta", borrador) == 1
    acta = json.loads(borrador.read_text())
    assert acta["base_sha256"] == G.sha(_wbi(_base())) and len(acta["paginas"]) == 2


def test_no_aprueba_lo_que_no_puede_descomprimir(tmp_path):
    d = bytearray(_wbi(_base()))
    d[G.CABECERA] = 0x33                                 # tipo de registro LZ77 desconocido
    assert _corre(tmp_path, _escribe(tmp_path, "roto.bin", bytes(d))) == 2


def test_paquete_cuadra_en_miembro_y_suma(tmp_path):
    wbi = _wbi(_base())
    paquete = tmp_path / "paquete"
    (paquete / "0700_part_image/dev").mkdir(parents=True)
    (paquete / "0701_part_image_sum").mkdir()
    (paquete / G.PD / "nflasha5").write_bytes(wbi)
    linea = f"0,{__import__('zlib').crc32(wbi) & 0xFFFFFFFF:08x},{len(wbi):08x},000001a4,0,0,root,root,-1,-1,dev/nflasha5,"
    (paquete / G.SUMA).write_text("0,ffffffff,00000000,000001ed,0,0,root,root,-1,-1,dev,\n" + linea + "\n")
    w = _escribe(tmp_path, "wbi.bin", wbi)
    assert _corre(tmp_path, w, "--paquete", paquete) == 0
    (paquete / G.SUMA).write_text(linea.replace(f"{len(wbi):08x}", "00000001") + "\n")
    assert _corre(tmp_path, w, "--paquete", paquete) == 1
    (paquete / G.SUMA).write_text(linea + "\n")
    (paquete / G.PD / "nflasha5").write_bytes(wbi[:-4])
    assert _corre(tmp_path, w, "--paquete", paquete) == 1


def test_paquete_base_solo_admite_el_sello(tmp_path):
    wbi = _wbi(_base())
    base, cand = tmp_path / "p0", tmp_path / "p1"
    for p in (base, cand):
        (p / "0700_part_image/dev").mkdir(parents=True)
    (base / G.PD / "nflasha5").write_bytes(wbi)
    (cand / G.PD / "nflasha5").write_bytes(wbi)
    (base / "0700_part_image/dev/nflasha3").write_bytes(b"uno")
    (cand / "0700_part_image/dev/nflasha3").write_bytes(b"uno")
    w = _escribe(tmp_path, "wbi.bin", wbi)
    assert _corre(tmp_path, w, "--paquete", cand, "--paquete-base", base) == 1  # sin part_image.sum
    (base / G.SUMA).write_text("x\n")
    (cand / G.SUMA).write_text("x\n")
    assert _corre(tmp_path, w, "--paquete", cand, "--paquete-base", base) == 1  # sin línea de nflasha5
    (cand / "0700_part_image/dev/nflasha3").write_bytes(b"dos")
    assert _corre(tmp_path, w, "--paquete", cand, "--paquete-base", base) == 1  # cambia otro miembro


def test_equivalencia_con_escalera_si_hay_capstone(tmp_path):
    pytest.importorskip("capstone")
    sys.path.insert(0, str(ROOT / "scripts/wbi"))
    try:
        import escalera
    except ImportError:
        pytest.skip("escalera necesita capstone y fwtool")
    for cambio in ({}, {"vector": 0x800523B4}):
        d = _wbi(_base(), **cambio)
        mio = G.analiza(d, cambio.get("vector", G.VECTOR_SSBOOT))
        ref = escalera.valida_loader3(d)
        assert bool(mio[1]) == bool(ref[1]), (mio[1], ref[1])
        assert mio[0]["resumeVector"] == ref[0]["vector"]
