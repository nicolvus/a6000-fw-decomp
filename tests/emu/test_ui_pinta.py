"""La máquina pinta: sin el apagado térmico, la NAND del CFW llega al diálogo de primera vez.

Cadena medida el 06-12 (D-17 → D-12): la trama del sub-micro llevaba `+0x3A = 0`, que es
«sin medida»; upm la lee como la única entrada que sube a nivel 5, el invitado escribe
`OFF_BY_BOX_THERMAL`, suspende y el sub-micro apaga en frío. Con
`170-termistor-caja-medido.patch` (`+0x3A = 0x027D` = 637, el código medido que nunca produce
`0x13`) ni la NAND de fábrica ni la del CFW se apagan, y las dos pintan el diálogo
**«Ajustar área/fecha/hora.»** (640×480, 134 colores). Los PNG de `tests/emu/data` son las
capturas de `runs/box-{fabrica,cfw}/pantalla.png`.

Opt-in (arranque completo, ~2,5 min):

```bash
A6000_UI=1 A6000_NAND=<nand> .venv/bin/python -m pytest tests/emu/test_ui_pinta.py -q -s
```
"""
from __future__ import annotations

import os
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
DATOS = Path(__file__).parent / "data"
PARCHE = "170-termistor-caja-medido.patch"


def test_el_termistor_de_caja_no_vale_cero_y_lleva_el_codigo_medido():
    """637 = 0x027D (parche 170) y 655 = 0x028F (186), los dos en la banda del juego D."""
    orden = (RAIZ / "scripts/emu/maquina/orden.txt").read_text()
    assert PARCHE in orden and "186-termistor-de-la-camara.patch" in orden
    texto = (RAIZ / "scripts/emu/maquina" / PARCHE).read_text()
    assert "out[0x3a] = 0x7d;" in texto and "out[0x3b] = 0x02;" in texto
    assert "OFF_BY_BOX_THERMAL" in texto, "el comentario dice qué cadena cierra"
    # 186 pone los dos códigos que la cámara tiene vivos en upm.data (D-31)
    ultimo = (RAIZ / "scripts/emu/maquina/186-termistor-de-la-camara.patch").read_text()
    assert "out[0x3a] = 0x8f;" in ultimo and "out[0x3e] = 0x67;" in ultimo
    pila = [ln for ln in orden.splitlines() if ln and not ln.startswith("#")]
    assert pila.index("186-termistor-de-la-camara.patch") < pila.index("187-submicro-memoria.patch"), "186 va antes de 187"
    # la geometría del chip va detrás de 114 y 127 (reescribe su reparto); 189 (SD) y 190 (ADC del
    # termistor del imager) van después, y 194 (snapshot: estado de los dispositivos) al final
    assert pila.index("189-sd-capacidad-de-la-camara.patch") > pila.index("184-nand-chip-de-la-camara.patch")
    # la palanca del vigilante (193) es de depuración y vive en experimental/, fuera de la pila
    # (tests/emu/test_vigilante_pausa.py)
    # 194 (snapshot: estado de los dispositivos) y, detrás, las palancas medidas del 08-12:
    # 195 (inventario de MMIO, D-06), 196 (térmica, D-05), 197 (objetivo, D-07), 198 (trabajo del
    # invitado, D-37), 199 (copia cálida de LIRO, EMU-FID-LIRO-WBI) y 200 (reloj de la reanudación);
    # detrás llegan las de la ficha T-D (201, el ADC del imager medido) y las de otras tandas.
    cola = ["195-mmio-inventario.patch", "196-palancas-termicas.patch",
            "197-palancas-lente.patch", "198-vigilante-trabajo-del-invitado.patch",
            "199-copia-calida-y-escritor.patch", "200-palanca-reloj-dilata.patch"]
    i = pila.index(cola[0])          # el bloque va seguido y en este orden; detrás puede haber más
    assert pila[i:i + 6] == cola, pila[i:i + 8]
    assert pila.index("194-snapshot-dispositivos.patch") < pila.index("195-mmio-inventario.patch")
    assert pila.index("184-nand-chip-de-la-camara.patch") < pila.index("189-sd-capacidad-de-la-camara.patch")
    assert pila.index("127-nand-huecos.patch") < pila.index("184-nand-chip-de-la-camara.patch")
    assert "188-rtc-hora-puesta.patch" in pila and pila.index("187-submicro-memoria.patch") < pila.index("188-rtc-hora-puesta.patch")


@pytest.mark.parametrize("png", ["ui-fabrica-134.png", "ui-cfw-134.png"])
def test_las_capturas_de_referencia_pintan(png):
    """Golden: las dos NAND (fábrica y CFW) pintan el diálogo, no una pantalla negra."""
    from PIL import Image

    im = Image.open(DATOS / png).convert("RGB")
    assert im.size == (640, 480)
    colores = len(im.getcolors(1 << 20) or [])
    assert colores >= 100, f"{png}: {colores} colores, se esperaba el diálogo (~134)"


@pytest.mark.skipif(os.environ.get("A6000_UI") != "1", reason="arranque completo (~2,5 min): A6000_UI=1")
def test_el_cfw_no_se_apaga_y_pinta(tmp_path):
    """Prueba de extremo a extremo: `stay off` no aparece y la pantalla no es negra."""
    nand = os.environ.get("A6000_NAND")
    if not nand:
        pytest.skip("sin A6000_NAND")
    import time

    import completa as K  # type: ignore[import-not-found]

    s = K.Sesion(Path(nand).expanduser(), tmp_path / "vm")
    try:
        fin = time.time() + 150
        while time.time() < fin and s.vivo():
            time.sleep(15)
        s.captura(tmp_path / "pantalla.png")
        (tmp_path / "ulog.txt").write_text("\n".join(s.ulog()))
        log = s.qemu_log()
    finally:
        s.para()
    from PIL import Image

    assert "stay off" not in log, "se apagó: la cadena térmica sigue viva"
    colores = len(Image.open(tmp_path / "pantalla.png").convert("RGB").getcolors(1 << 20) or [])
    assert colores >= 100, f"pantalla negra ({colores} colores)"


def test_la_foto_del_cfw_en_el_emulador_es_un_jpeg_de_24mp():
    """Golden de la cadena de foto completa: obturador → ISP → JPEG → SD (`runs/acept-sellada`).

    La escribió el CFW solo, con `aceptar.py` sobre una NAND **sellada** y tarjeta SD puesta:
    `DCIM/10040101/DSC03046.JPG`, 6 000×4 000 y 708 710 B hasta el EOI (`0xFFD9`). El fichero de
    la SD viene preasignado a 819 200 B, así que la prueba recorta en el EOI antes de abrirlo.
    """
    from PIL import Image

    d = (DATOS / "foto-cfw-428.jpg").read_bytes()
    assert d[:2] == b"\xff\xd8" and d[-2:] == b"\xff\xd9", "no es un JPEG completo"
    assert len(d) > 500_000, f"{len(d)} B: demasiado pequeño para 24 MP"
    im = Image.open(DATOS / "foto-cfw-428.jpg")
    assert im.size == (6000, 4000), im.size


def test_la_aceptacion_no_da_por_bueno_lo_que_no_puede_medir():
    """Lo que no se puede medir sale BLOQUEADO con causa; el arranque vale por `init` o por userland."""
    texto = (RAIZ / "scripts/emu/aceptar.py").read_text()
    assert 'bloqueado": True' in texto or "bloqueado\": True" in texto
    assert "falta el paquete base para verificar" in texto
    # el tar 4.25 es la base del verificador, no un CFW: no se puede dar por bueno ni por malo
    assert "es el paquete base 4.25" in texto
    assert 'any("init (1)" in ln for ln in klog) or bool(s.ulog())' in texto


def test_la_aceptacion_vuelve_a_montar_la_tarjeta():
    """El paso `foto` va sobre la maestra «cámara en uso» y el arranque sin reloj, aparte."""
    texto = (RAIZ / "scripts/emu/aceptar.py").read_text()
    assert 'K.Sesion(copia, carpeta / "vm", sd=sd, rtc_lost=False' in texto
    assert 'K.copia_perfil(carpeta / "perfil")' in texto
    assert 'pasos["primera_vez"]' in texto
    # la foto se detecta por nombre **y** tamaño: la tarjeta trae ya la del formateo (C-08, D-36)
    assert "sd_fotos" in texto and "sd_nuevas" in texto and 'pasos["foto"]' in texto
    assert "NAND ya\n    # sellada" in texto or "sellada" in texto
