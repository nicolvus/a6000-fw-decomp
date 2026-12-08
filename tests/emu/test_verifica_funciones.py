"""El `--funciones` con el que se construyó el paquete sale del paquete: el verde no depende de una bandera.

`verifica_cfw428` compara el `av-cam` del paquete con la pila aplicada sobre la base 3.80, y esa pila depende
de `--funciones` (G125). Con el juego del verificador (`film,pp,exfine,nr,fb`) el 4.28 entregado sale distinto
por los **149 bytes** de `minss` (medido el 08-12-2026). Por eso `aceptar.verifica` resuelve el juego:

1. del `container.json` que la build deja junto al paquete (`pkg-<versión>/container.json`), que ahora lo
   escribe `build_package_nflasha15.py` — y solo se usa si el `tar_sha256` que declara es el del paquete;
2. si no lo trae (los `.dat` que corren ya se construyeron antes), del juego del 4.28 entregado
   (`aceptar.FUNCIONES_428`).

En los dos casos queda escrito en el JSON del paso (`funciones` y `funciones_de`). Sin QEMU.
"""
from __future__ import annotations

import json
import os
import sys
import types
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(RAIZ / "scripts"), str(RAIZ / "scripts/emu"), str(RAIZ / "scripts/gui")]

import aceptar  # type: ignore[import-not-found]

BASE_425 = RAIZ / "build/cfw425/firmware.tar"


def _build(tmp_path: Path, **container) -> Path:
    """Un árbol como el que deja la build: `pkg-4.28/container.json` + `package-4.28/firmware_packed.dat`."""
    (tmp_path / "pkg-4.28").mkdir(parents=True, exist_ok=True)
    (tmp_path / "pkg-4.28/container.json").write_text(json.dumps(container))
    (tmp_path / "package-4.28").mkdir(parents=True, exist_ok=True)
    dat = tmp_path / "package-4.28/firmware_packed.dat"
    dat.write_bytes(b"no soy un .dat de verdad")
    return dat


def test_el_juego_sale_del_container_del_paquete(tmp_path):
    """Si la build lo declara (lo que hace ya `build_package_nflasha15.py`), manda el paquete."""
    dat = _build(tmp_path, version="4.28", funciones="film,pp,exfine,nr,fb,minss,grano")
    juego, de_donde = aceptar._juego_de(dat)
    assert juego == "film,pp,exfine,nr,fb,minss,grano"
    assert "container.json del paquete" in de_donde and "pkg-4.28" in de_donde


def test_sin_funciones_en_el_container_manda_el_juego_del_4_28(tmp_path):
    """Los `.dat` ya construidos no lo traen: se usa el del 4.28 entregado y se dice que se usó ése."""
    dat = _build(tmp_path, version="4.28", darwin_v3=True, sin_wbi=True)
    juego, de_donde = aceptar._juego_de(dat)
    assert juego == aceptar.FUNCIONES_428
    assert "minss" in juego
    assert "4.28 entregado" in de_donde


def test_un_container_de_otra_build_no_se_usa(tmp_path):
    """El `tar_sha256` del container tiene que ser el del paquete: si no, es metadata de otra build."""
    tar = tmp_path / "firmware.tar"
    tar.write_bytes(b"otro tar")
    (tmp_path / "container.json").write_text(json.dumps({"funciones": "film,pp", "tar_sha256": "00" * 32}))
    juego, de_donde = aceptar._juego_de(tar)
    assert juego == aceptar.FUNCIONES_428
    assert "4.28 entregado" in de_donde


def test_verifica_pasa_el_juego_resuelto_al_verificador(monkeypatch, tmp_path):
    """El paso llama al verificador **con** `--funciones` aunque nadie lo pase a mano, y lo deja escrito."""
    if not BASE_425.is_file():
        pytest.skip(f"falta {BASE_425} (paquete base del verificador, no versionado)")
    dat = _build(tmp_path, version="4.28")
    visto: list[list[str]] = []

    def falso_run(orden, **kw):
        visto.append(list(orden))
        (tmp_path / "verifica.json").write_text(json.dumps({"todo_ok": True, "sumas_ok": True}))
        return types.SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.setattr(aceptar.subprocess, "run", falso_run)
    monkeypatch.setattr(aceptar.base_380, "asegura", lambda: aceptar.base_380.RUTA)
    paso = aceptar.verifica(dat, tmp_path)
    assert paso["ok"] is True, paso
    assert paso["funciones"] == aceptar.FUNCIONES_428
    assert "4.28 entregado" in paso["funciones_de"]
    # el `.dat` se desempaqueta con `fwtool.py` (otro `subprocess.run`): la llamada del verificador es la otra
    orden = next(o for o in visto if any("verifica_cfw428.py" in x for x in o))
    assert orden[orden.index("--funciones") + 1] == aceptar.FUNCIONES_428
    assert paso["detalle"].endswith("comprobaciones, todo_ok")


def test_el_4_28_entregado_esta_en_verde_sin_banderas(monkeypatch):
    """De punta a punta con el paquete de verdad (90 s): `A6000_VERIFICA428=1 A6000_PAQUETE428=<.dat>`."""

    if os.environ.get("A6000_VERIFICA428") != "1":
        pytest.skip("lento (~90 s) y necesita el paquete: A6000_VERIFICA428=1 A6000_PAQUETE428=<.dat|.tar>")
    paquete = Path(os.environ.get("A6000_PAQUETE428", ""))
    if not paquete.is_file():
        pytest.skip(f"no está el paquete {paquete}")
    carpeta = paquete.parent.parent / "verifica-aceptar"
    carpeta.mkdir(exist_ok=True)
    paso = aceptar.verifica(paquete, carpeta)
    assert paso["ok"] is True, paso
    assert paso["funciones"] == aceptar.FUNCIONES_428
