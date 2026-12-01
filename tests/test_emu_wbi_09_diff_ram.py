"""Tema 9 (EMU-WBI-100): el diff global de RAM clasifica, ancla y carga bien.

No compara dos WBI de verdad (eso tarda ~2 min y necesita los volcados de 60 MB): comprueba las piezas de las
que depende el veredicto del informe `reports/emu-wbi-100/tema-09-diff-ram.md`:
  - `clase_valor`: la etiqueta de una palabra que cambia;
  - `ancla`: la base de una sección dentro del core de un módulo se mide por contenido y no se inventa;
  - `Mod`: el reparto de símbolos por sección del `.ko` real de `upm`;
  - `carga`: las cuatro formas de nombrar una imagen.
"""
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "scripts" / "wbi")]

import diff_ram as D


def test_clase_valor_etiqueta_cada_tipo_de_palabra():
    mod = 0x3F000000
    assert D.clase_valor(0x40AA8560, 0x4D028540) == "puntero-lineal"
    assert D.clase_valor(mod + 0x100, mod + 0x200) == "puntero-modulo"
    assert D.clase_valor(0, 3) == "bandera"
    assert D.clase_valor(7, 8) == "bandera"
    assert D.clase_valor(0x1000, 0x2000) == "contador"
    assert D.clase_valor(0x60000000, 0x60000010) == "reloj-epoch"
    assert D.clase_valor(0xFFFFFFFF, 0x1234) == "centinela"
    assert D.clase_valor(0x0F000000, 0x0E000000) == "puntero-usuario"
    assert D.clase_valor(0x1234, 0x1234) == "igual"
    # una PTE que sólo cambia de página (misma atribución): hoy no hay tablas en la WBI, pero se documenta
    assert D.clase_valor(0x80000C4E, 0x81200C4E, tabla=True) == "pte-misma-atribucion"


def _mod(secciones):
    """Mod de pega: `ancla` sólo necesita `.secs` con data/tipo/relocs/align/size."""
    return SimpleNamespace(secs=secciones)


def _cuerpo_unico(n=1024):
    """Contenido sin periodicidad (ventanas de 8 B únicas dentro de la propia sección)."""
    return bytes((i * i * 7 + i * 13 + 5) % 256 for i in range(n))


def test_ancla_mide_la_base_por_contenido():
    cuerpo = _cuerpo_unico()                             # 1 KiB con contenido único
    m = _mod({".data": {"data": cuerpo, "tipo": 1, "relocs": set(), "align": 4, "size": len(cuerpo)}})
    base = 0x1400
    blob = b"\x5a" * base + cuerpo + b"\xa5" * 512
    assert D.ancla(m, blob) == {".data": base}


def test_ancla_no_inventa_si_la_seccion_no_esta():
    # el contenido de la sección no aparece en el core: no hay base que dar
    m = _mod({".data": {"data": _cuerpo_unico(), "tipo": 1, "relocs": set(), "align": 4, "size": 1024}})
    assert D.ancla(m, b"\x00" * 4096) == {}


def test_ancla_ignora_las_palabras_reubicadas():
    # una de cada cuatro palabras está reubicada: las ventanas que la tocan no valen, el resto sí
    cuerpo = _cuerpo_unico()
    m = _mod({".data": {"data": cuerpo, "tipo": 1, "relocs": set(range(0, 1024, 16)),
                        "align": 4, "size": len(cuerpo)}})
    base = 0x40
    assert D.ancla(m, b"\x00" * base + cuerpo) == {".data": base}


def test_mod_de_upm_tiene_su_data_y_sus_dos_bloques_de_estado():
    m = D.ko("upm")
    assert m is not None
    assert m.secs[".data"]["size"] == 0x8C8
    syms = {n: (off, size) for off, n, size in m.syms[".data"]}
    assert syms["g_bf"] == (0x5E8, 0x20)      # bloque que lee k_upm_off_factor_handler_inactive
    assert syms["g_ps"] == (0x660, 0x18)      # bloque que lee k_mss_fire_all_expired_nr


def test_carga_las_cuatro_formas_de_imagen(tmp_path):
    crudo = b"WBI1" + b"\x00" * 60
    partes = tmp_path / "trozos"
    partes.mkdir()
    for i in range(2):
        (partes / f"part{i:02d}.bin").write_bytes(crudo[:32])
    assert D.carga(partes, tmp_path) == (crudo[:32] * 2, "trozos (2 trozos)")

    miembros = tmp_path / "miembros"
    (miembros / D.A.PD).mkdir(parents=True)
    (miembros / D.A.PD / "nflasha5").write_bytes(crudo)
    assert D.carga(miembros, tmp_path) == (crudo, "miembros")

    suelta = tmp_path / "cam.wbi"
    suelta.write_bytes(crudo)
    assert D.carga(suelta, tmp_path) == (crudo, "cam.wbi")


def test_carga_se_niega_con_un_fichero_que_no_es_wbi(tmp_path):
    malo = tmp_path / "malo.bin"
    malo.write_bytes(b"NOPE" + b"\x00" * 60)
    with pytest.raises(AssertionError):
        D.Imagen(malo.read_bytes(), "malo", tmp_path)
