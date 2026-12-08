"""Segundo disparo después de la primera foto, al tiempo de la cámara (D-29 / EMU-FID-SEGUNDO-DISPARO).

Lo que se vigila: con la pila actual, **después** de que la primera foto esté en la tarjeta la pantalla
sigue siendo la de disparo (no uniforme) y un **segundo disparo** deja un JPEG nuevo, distinto y en
segundos — no en los ~2 min que pedía el arnés en `runs/acept-pp{3,4}`.

Los números de referencia de la cámara, con su fuente:

* la revisión de la foto es de **2 s** por ajuste (`cmnViewSettingNodeCustomAutoReviewTwo_Seconds` y su
  nodo por defecto, `reports/elf-atlas.json:32411` y `:34949` del repo principal) y su ciclo de disparo
  medido es de **1,4-3,4 s** para RAW+JPEG (`docs/capture/e25-22-protocolo-transporte-fisico.md:35-38`,
  `analysis/camera-dumps/20261206-serie-color/serie.log:1`); dos fotos seguidas comparten segundo de
  EXIF (`analysis/camera-dumps/20261206-sd-usb/DCIM/DSC04305.JPG` y `DSC04306.JPG`), o sea que la
  cámara admite la siguiente toma en ~1 s;
* el **autoapagado** de la cámara es de fábrica a 1 min (`cmnViewSettingNodeSetupStartPowerSaveOne_Minutes`,
  `reports/elf-atlas.json:34584`; medido en la cámara 3.21: **APO1 59,7 s**, `knowledge/PROGRESS.md:1515`).
  Por eso este test mide en una ventana corta: pasados ~60 s sin teclas la cámara —también la emulada—
  se apaga sola, y eso es fiel, no un fallo del modelo (§17.30).

Opt-in por tiempo (una corrida son ~1,5 min, con QEMU):
`A6K_SEGUNDO_DISPARO=1 pytest tests/emu/test_segundo_disparo.py`.
Con `A6K_SEGUNDO_DISPARO_JSON=<fichero>` la medida de la corrida se escribe ahí, para citar los números
sin copiarlos a mano del mensaje de un fallo.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(RAIZ / "scripts"), str(RAIZ / "scripts/emu")]

import completa as K
import mide_segundo_disparo as M

# La cámara: revisión de 2 s y ciclo de 1,4-3,4 s (`e25-22:44`), y dos tomas en el mismo segundo de EXIF.
# La referencia del emulador (`runs/d29-segundo-disparo-20261208`) da 3,2 s la primera y 2,0 s la
# segunda, así que la cota es la de la cámara con margen: 10 s.
SEGUNDO_MAX_S = 10.0
FOTO_MAX_S = 6.0
# La ventana del test es corta a propósito: el autoapagado de la cámara es a ~60 s (APO1 59,7 s) y con
# una ventana mayor el test mediría el apagado, no la vuelta a la pantalla.
VENTANA_S = 30.0


def test_los_umbrales_son_los_de_la_camara():
    """Las cotas salen de la cámara (2 s de revisión, 1,4-3,4 s de ciclo) y del APO1 de 59,7 s."""
    assert (SEGUNDO_MAX_S, FOTO_MAX_S) == (10.0, 6.0)
    assert VENTANA_S < 59.7, "la ventana no puede pasar del autoapagado de la cámara"
    # el instrumento que se juzga está en scripts/emu y comparte los criterios con el arnés
    for pieza in ("def mide(", "def dispara(", "def resumen(", "def pila(", "PC_REPOSO"):
        assert pieza in (RAIZ / "scripts/emu/mide_segundo_disparo.py").read_text(), pieza
    assert "def sd_fotos(" in (RAIZ / "scripts/emu/completa.py").read_text()


def test_la_ficha_d29_esta_cerrada_con_el_limite_del_autoapagado():
    """Si alguien reabre D-29, este test lo dice: la causa medida es el APO de la cámara."""
    registro = (RAIZ / "docs/emu/DIVERGENCIAS.md").read_text()
    fila = next(ln for ln in registro.splitlines() if ln.startswith("| D-29 |"))
    assert "autoapagado" in fila.lower() or "APO" in fila, fila[:200]
    celdas = [c.strip() for c in fila.strip().strip("|").split("|")]
    assert celdas[-1] == "**CERRADA**", celdas[-1]


def test_el_resumen_detecta_la_pantalla_uniforme_y_la_vuelta():
    """`resumen()`: 1 color es pantalla uniforme; la vuelta es la primera muestra con más de uno."""
    serie = [{"t": 5.0, "colores": 1, "pcs": ["40049e9c"]},
             {"t": 10.0, "colores": 45, "pcs": ["40049e9c"]},
             {"t": 15.0, "colores": 45, "pcs": ["4003d9f8"]}]
    r = M.resumen(serie, t_foto=3.2)
    assert r["vuelta_s"] == 10.0 and r["colores_primera"] == 45
    assert r["primera_negra_s"] == 5.0 and r["muestras_negras"] == 1
    assert not r["sigue_negra_al_final"] and r["reposo"] == 2
    assert r["pcs"] == ["4003d9f8", "40049e9c"]


@pytest.mark.skipif(not os.environ.get("A6K_SEGUNDO_DISPARO"),
                    reason="una corrida con QEMU son ~1,5 min: opt-in con A6K_SEGUNDO_DISPARO=1")
def test_la_pantalla_sigue_viva_y_el_segundo_disparo_sale_en_segundos(tmp_path):
    # Una corrida con el anfitrión cargado (dos QEMU a la vez, 15 GB) puede caer en `[DMM] err:
    # Memory shortage` del invitado: ahí no se mide el segundo disparo, se mide la falta de memoria
    # del propio invitado (EMU-FID-DMM-SHORTAGE) y la ventana de V no llega.  Se repite **una** vez y
    # el reintento queda escrito en el JSON (`reintentos`); un rojo de verdad falla las dos.
    r = M.mide(tmp_path / "segundo", ventana=VENTANA_S, muestreo=5, segundo=5, gdb=False)
    if r.get("dmm"):
        r["reintentos"] = 1
        r = M.mide(tmp_path / "segundo2", ventana=VENTANA_S, muestreo=5, segundo=5, gdb=False)
        r["reintentos"] = 1
    if destino := os.environ.get("A6K_SEGUNDO_DISPARO_JSON"):
        Path(destino).write_text(json.dumps(r, indent=1, ensure_ascii=False))
    # la medida se guarda antes de juzgarla: un rojo también deja sus números
    assert r["foto_s"] is not None and r["foto_s"] <= FOTO_MAX_S, r
    assert r["resumen"]["vuelta_s"] is not None and r["resumen"]["vuelta_s"] <= 10.0, r["resumen"]
    assert r["resumen"]["muestras_negras"] == 0, r["serie"]
    segundo = r.get("segundo") or {}
    assert segundo.get("foto_s") is not None and segundo["foto_s"] <= SEGUNDO_MAX_S, segundo
    assert segundo["fotos_sha"] != r["fotos_sha"], "la segunda foto es el mismo fichero"
    # ni un reinicio del invitado en toda la sesión (D-29 medía el negro, no un arranque)
    log = (tmp_path / "segundo2/vm/qemu.log" if r.get("reintentos") else
           tmp_path / "segundo/vm/qemu.log").read_text()
    assert log.count("power-on (DDR and IRAM cleared)") == 1, log.count("power-on")


def test_el_arnes_sabe_volver_de_un_apagado_por_inactividad():
    """`aceptar.py:despierta()` es la red que ya había: `system_wakeup` por el monitor, no un `sleep`."""
    fuente = (RAIZ / "scripts/emu/aceptar.py").read_text()
    i = fuente.index("def despierta(")
    bloque = fuente[i:fuente.index('png = s.captura(carpeta / "pantalla.png")', i)]
    assert "system_wakeup" in bloque and "brillo" in bloque and "negra(" in bloque
    assert K.PALANCA_MS == (300, 600, 600)
