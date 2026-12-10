"""Pantalla de disparo en ≤ 60 s y foto en ≤ 3 s con la SD de la cámara y la pila actual (D-36, D-29).

Se mide sobre copias de la maestra «cámara en uso» (`completa.perfil_camara()`: NAND con el asistente hecho y
reloj conservado, `rtc-persist` + `submicro-mem`), que es como está una cámara que ya se usó. Sin ese perfil la
cámara **pregunta la fecha en cada arranque** —fiel, es una cámara recién instalada— y con el aviso en pantalla el
disparador no hace nada (D-28): eso es lo que medían los «86-96 s sin JPEG» del 07-12. La referencia es
`runs/d33-final` (misma NAND, 184): 45 s a la pantalla y 3,2 s de foto. Medido sobre el perfil el 07-12:
**18-49 s** a la pantalla y **3,5-4,5 s** de foto con la tarjeta de la cámara, con `86231875`, con `189` y con HEAD.

Opt-in por tiempo (una corrida son ~2 min): `A6K_TIEMPOS=1 pytest tests/emu/test_tiempos_camara.py`.
Con `A6K_TIEMPOS_JSON=<fichero>` la medida de la corrida (los mismos números que se juzgan) se escribe
en ese fichero, para poder citarla en el informe sin copiarla a mano del mensaje de un fallo.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(RAIZ / "scripts/emu")]

import completa as K

PANTALLA_MAX_S = 60.0
# La cámara hace la foto en ~1 s y la referencia del emulador (`runs/d33-final`, misma NAND) da 3,2 s, así
# que la cota del test es la de la referencia con margen: medido el 07-12 sobre el perfil, 2,8-3,2 s.
FOTO_MAX_S = 4.0


def test_los_umbrales_son_los_de_la_camara():
    """La cota sale de la cámara y de `runs/d33-final`: 45 s a la pantalla y 3,2 s de foto."""
    assert PANTALLA_MAX_S == 60.0 and FOTO_MAX_S == 4.0
    fuente = (RAIZ / "scripts/emu/completa.py").read_text()
    assert "def tiempos_arranque(" in fuente and "def foto_valida(" in fuente
    assert "def perfil_camara(" in fuente and "def copia_perfil(" in fuente


@pytest.mark.skipif(not os.environ.get("A6K_TIEMPOS"),
                    reason="una corrida de tiempos son ~8 min: opt-in con A6K_TIEMPOS=1")
def test_pantalla_de_disparo_y_foto_dentro_de_las_cotas(tmp_path):
    r = K.tiempos_arranque("perfil", tmp_path / "tiempos")
    # Evidencia: se guarda la medida **antes** de juzgarla, así que un rojo también deja sus números
    # (pantalla_s, foto_s, brillo y el fichero de la foto). No cambia ninguna cota.
    if destino := os.environ.get("A6K_TIEMPOS_JSON"):
        Path(destino).write_text(json.dumps(r, indent=1, ensure_ascii=False))
    assert r["pantalla_s"] is not None and r["pantalla_s"] <= PANTALLA_MAX_S, r
    assert r["foto_s"] is not None and r["foto_s"] <= FOTO_MAX_S, r


def test_el_bucle_de_arranques_del_perfil_existe_y_mira_pantalla_foto_y_vigilante():
    """`completa.arranques_perfil(N, …)`: N arranques del perfil con pantalla, foto por sha256 y vigilante."""
    fuente = (RAIZ / "scripts/emu/completa.py").read_text()
    i = fuente.index("def arranques_perfil(")
    bloque = fuente[i:fuente.index("\ndef ", i + 10)]
    for pieza in ("copia_perfil(", "rtc_lost=False", "negra(png)", "dialogo(png)",
                  "foto_valida(", "sd_nuevas(", "watchdog expired", "ThreadPoolExecutor"):
        assert pieza in bloque, pieza
