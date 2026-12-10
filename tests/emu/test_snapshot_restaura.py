"""Guardar la cámara y volver a ella en menos de 2 s, con foto después de restaurar (D-23).

El ciclo es el de `completa.snapshot_prueba`: arranca una copia del perfil «cámara en uso», llega a la
pantalla de disparo, guarda la máquina entera con `migrate "exec:cat > f"` (la NAND es un `mmap` y la
tarjeta es `raw`, así que `savevm` no tiene dónde escribir), la restaura en **otro** proceso con
`-incoming` y dispara.

Lo que juzga la prueba, y por qué:
  * `restaurar_s < 2,0` — es el objetivo de la ficha (la fase 3 pide «un segundo»; el arranque de la
    misma cámara son 16-45 s, medido con `A6K_TIEMPOS=1` en `test_tiempos_camara.py`);
  * **ningún `watchdog expired`** en el log del QEMU restaurado — sin los `vmstate` de `194` el
    invitado volvía sordo y su propio vigilante lo reiniciaba a los 500 ms: lo que «volvía» era una
    cámara reiniciada y la foto salía del arranque, no de la instantánea (`runs/d23-antes`);
  * **IRQ > 0** en la ventana de 700 ms posterior al `load` — la medida que separa «vuelve viva» de
    «vuelve congelada» (antes de `194`: 0 IRQ y 112 000 abortos de prefetch en el vector 0xFFFF000C);
  * la **foto nueva** por contenido (`sd_fotos`, sha256) y con `foto_valida` (>1 s), que es la regla
    del arnés desde EMU-FID-ARNES-FOTO.

Opt-in por tiempo (una corrida son ~2 min): `A6K_SNAPSHOT=1 pytest tests/emu/test_snapshot_restaura.py`.
Con `A6K_SNAPSHOT_JSON=<fichero>` la medida se escribe en ese fichero antes de juzgarla, para poder
citarla en el informe sin copiarla a mano.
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

COTA_RESTAURAR_S = 2.0


def test_la_cota_de_restaurar_es_la_de_la_ficha():
    """La cota sale de D-23 (fase 3: volver en un segundo) y del arranque que sustituye (16-45 s)."""
    assert K.COTA_RESTAURAR_S == COTA_RESTAURAR_S
    fuente = (RAIZ / "scripts/emu/completa.py").read_text()
    for pieza in ("def snapshot_guardar(", "def snapshot_restaura(", "def snapshot_prueba(",
                  'info status', 'log int', "foto_valida(", "sd_nuevas(", "watchdog expired"):
        assert pieza in fuente, pieza
    assert 'migrate "exec:cat > ' in fuente, "el guardado es migración a fichero, no savevm"


def test_la_corrida_deja_sus_numeros():
    """La corrida del 08-12 (`runs/snapshot`) es la referencia y cumple las dos cotas."""
    ruta = Path.home() / ".cache/a6000-emu/emu-fidelidad/runs/snapshot/snapshot.json"
    if not ruta.exists():                       # la evidencia vive fuera del repo
        pytest.skip("no está la corrida de referencia")
    r = json.loads(ruta.read_text())
    assert r["load_restaurar_s"] < COTA_RESTAURAR_S, r
    assert r["load_vigilante"] == [], r
    assert r["load_irq"] > 0, r
    assert r["load_foto_s"] is not None and r["load_foto_s"] > K.FOTO_MINIMO_S, r


@pytest.mark.skipif(not os.environ.get("A6K_SNAPSHOT"),
                    reason="una corrida son ~2 min: opt-in con A6K_SNAPSHOT=1")
def test_guardar_restaurar_en_menos_de_dos_segundos_y_disparar(tmp_path):
    r = K.snapshot_prueba(tmp_path / "snapshot")
    if destino := os.environ.get("A6K_SNAPSHOT_JSON"):
        Path(destino).write_text(json.dumps(r, indent=1, ensure_ascii=False))
    assert r.get("guardar_completado"), r
    assert r["load_restaurar_s"] < COTA_RESTAURAR_S, r
    assert r["load_vigilante"] == [], r
    assert r["load_irq"] > 0, r
    assert r["load_foto_s"] is not None and r["load_foto_s"] > K.FOTO_MINIMO_S, r
