"""El modelo 203 (salida de la medida en el objeto de la AE) y su palanca.

Lo que se vigila, y por qué:
  * el parche `203-medida-ae-fuente.patch` tiene que existir en las dos copias (repo y
    `auditoria-427-codex/scripts/emu/maquina/`) y **apagado por omisión**: si alguien
    cambia el valor por defecto de `medida-ae`, el emulador deja de ser fiel sin avisar;
  * la escala del modelo es la del firmware (`0x1000 + 256*log2(1/t)`, la misma de
    `scripts/gui/min_ss_patch.py`) y la luma entra linealizada (sRGB): una réplica en
    Python de la fórmula del C tiene que ser monótona y quedar acotada;
  * `arranca_ae.sh` tiene que encender **las dos** palancas (rejilla 202 y medida 203) y
    el dial A, que es la receta de las mediciones.
"""

from __future__ import annotations

import math
import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
PARCHE = RAIZ / "scripts/emu_pruebas/parches/203-medida-ae-fuente.patch"
PARCHE_AUDIT = Path("/home/nicolas/Documents/a6000/work/auditoria-427-codex/scripts/emu/maquina/"
                    "203-medida-ae-fuente.patch")
ARRANCA = RAIZ / "scripts/emu_pruebas/arranca_ae.sh"
ORDEN = Path("/home/nicolas/Documents/a6000/work/auditoria-427-codex/scripts/emu/maquina/orden.txt")


def tv_medido(luma_0_255: float, k: int = 300) -> int:
    """Réplica de `opd_medida_ae_valor()` del parche 203 (una sola muestra)."""
    if luma_0_255 <= 0:
        return 0x0400
    v = luma_0_255 / 255.0
    lin = v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
    tv = 4096.0 + 256.0 * math.log2(k * lin)
    return max(0x0400, min(0x1C00, int(tv + 0.5)))


def test_el_parche_esta_en_las_dos_copias_y_apagado_por_omision() -> None:
    texto = PARCHE.read_text()
    assert 'DEFINE_PROP_BOOL("medida-ae", CxdOpdState, medida_ae, false)' in texto
    assert 'DEFINE_PROP_UINT32("medida-ae-va", CxdOpdState, medida_ae_va, 0x43F79F94)' in texto
    assert 'DEFINE_PROP_UINT32("medida-ae-off", CxdOpdState, medida_ae_off, 0x40000000)' in texto
    if PARCHE_AUDIT.parent.is_dir():          # fuera del árbol de la auditoría no se exige
        assert PARCHE_AUDIT.read_text() == texto


def test_la_escala_es_la_del_firmware_y_es_monotona() -> None:
    assert "4096.0 + 256.0 * log2" in PARCHE.read_text()
    valores = [tv_medido(x) for x in (1, 4, 16, 32, 64, 128, 190, 255)]
    assert valores == sorted(valores), valores
    assert tv_medido(0) == 0x0400               # negro -> extremo lento (4 s, el tope del modelo)
    assert 0x1000 < tv_medido(255) <= 0x1C00    # blanco -> extremo rápido (acotado)
    # la escala de Tv del firmware: 0x1000 = 1 s, +0x100 = un paso
    assert 0x1000 <= tv_medido(18) <= 0x1C00     # un gris medio da un Tv plausible


def test_la_sonda_del_objeto_de_la_ae_es_el_campo_que_lee_el_control_de_exposicion() -> None:
    """El parche documenta los dos campos que lee `0x4383FE10` (0x154 y 0x164)."""
    texto = PARCHE.read_text()
    assert "0x154" in texto and "0x164" in texto
    assert "0x4383FF2A" in texto or "0x4383FF2E" in texto
    assert re.search(r"0x1000 \+ 256\*log2", texto)


def test_cada_parche_del_repo_esta_en_la_lista_del_motor() -> None:
    """`montar.sh` solo aplica lo que está en `orden.txt` (y aborta si sobra un .patch).

    Sin esta línea el build del motor no aplica el parche y la palanca `medida-ae` que usa
    `arranca_ae.sh` no existe en el binario: el fallo es silencioso hasta que QEMU arranca.
    """
    if not ORDEN.is_file():                   # fuera del árbol de la auditoría no se exige
        return
    listados = {linea.strip() for linea in ORDEN.read_text().splitlines()
                if linea.strip() and not linea.strip().startswith("#")}
    faltan = sorted(p.name for p in PARCHE.parent.glob("*.patch") if p.name not in listados)
    assert not faltan, f"parches sin línea en orden.txt: {faltan}"
    assert "202-medida-ae-escena.patch" in listados
    assert "203-medida-ae-fuente.patch" in listados


def test_arranca_ae_enciende_las_dos_palancas_y_el_dial_a() -> None:
    texto = ARRANCA.read_text()
    assert "cxd90014-opd.medida=file:" in texto
    assert "cxd90014-opd.medida-ae=on" in texto
    assert "medida-ae-k=" in texto
    assert "mode-dial=5" in texto
    assert "A6000_COMPLETO" in texto
