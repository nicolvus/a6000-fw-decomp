"""SA-0 — la prueba de aceptación del CFW 4.28, sin QEMU.

Lo que se comprueba aquí es el **driver** de `build/emu425/aceptacion428.py`, que es donde puede haber
fallos silenciosos que arruinen la corrida de verdad (una de 20–40 minutos):

* la navegación por OCR encuentra la fila buscada en la pestaña correcta y **solo entonces** pulsa
  «Intro» (pulsar «Intro» sobre un renglón no identificado abrió una app y cerró el menú: informe §5.3);
* si el rótulo no está, deja la comprobación en `false` y no pulsa «Intro» ninguna vez;
* `_escoge` baja leyendo la fila resaltada hasta la opción pedida y la confirma;
* `main()` no arranca la cámara si la escalera no sella, deja `aceptacion.json` y devuelve `PASS` falso;
* `main()` con un paso fallido devuelve `PASS` falso y sale con 1 en la línea de órdenes.

Se usa una cámara de mentira (`CamaraGuionada`) que responde con pantallas escritas a mano; nada de
QEMU, así que corre en milisegundos en cualquier `pytest tests/emu`.
"""
from __future__ import annotations

import json
from pathlib import Path

import aceptacion428 as A
import camara as C
import pytest

# --------------------------------------------------------------------------- cámara de mentira


class CamaraGuionada:
    """Cámara de mentira: pestañas y listas escritas a mano, teclas apuntadas, sin QEMU."""

    def __init__(self, carpeta: Path, pestanas: list[list[str]], listas: dict[str, list[str]]):
        self.carpeta = Path(carpeta)
        self.carpeta.mkdir(parents=True, exist_ok=True)
        self.pestanas = pestanas
        self.listas = listas
        self.teclas_pulsadas: list[str] = []
        self.menu = False
        self.barra = False                      # el cursor está en la barra de pestañas, no en la lista
        self.tab = self.fila = self.sel = 0
        self.abierta: str | None = None
        self.n = 0

    # --- teclas y pantalla

    def tecla(self, k: str, ms: int = 300) -> None:
        self.teclas_pulsadas.append(k)
        if k == "m":
            self.menu = not self.menu
            self.tab = self.fila = self.sel = 0
            self.barra = False
            self.abierta = None
            return
        if not self.menu:
            return
        if self.abierta is None:
            if k == "right":
                self.tab = min(self.tab + 1, len(self.pestanas) - 1)
            elif k == "left":
                self.tab = max(self.tab - 1, 0)
            elif k == "up":
                if self.fila == 0:
                    self.barra = True
                self.fila = max(self.fila - 1, 0)
            elif k == "down":
                if self.barra:                  # de la barra se entra en la primera fila
                    self.barra = False
                else:
                    self.fila = min(self.fila + 1, len(self.filas()) - 1)
            elif k == "ret" and self.filas()[self.fila] in self.listas:
                self.abierta = self.filas()[self.fila]
                self.sel = 0
        else:
            if k == "up":
                self.sel = max(self.sel - 1, 0)
            elif k == "down":
                self.sel = min(self.sel + 1, len(self.listas[self.abierta]) - 1)
            elif k == "ret":
                self.abierta = None

    def filas(self) -> list[str]:
        return self.pestanas[self.tab]

    def pantalla(self) -> str:
        if not self.menu:
            return "vivo"
        if self.abierta:
            return " | ".join(self.listas[self.abierta])
        return " | ".join(self.filas())

    def resaltado(self) -> str:
        if not self.menu:
            return ""
        if self.abierta:
            return self.listas[self.abierta][self.sel]
        return self.filas()[self.fila]

    def captura(self, nombre: Path | str) -> Path:
        self.n += 1
        p = self.carpeta / f"{nombre}.png"
        p.write_bytes(b"")
        return p

    def ocr(self, nombre: Path | str) -> str:
        return self.pantalla()


@pytest.fixture
def guionada(tmp_path, monkeypatch):
    """Cámara de mentira con dos pestañas y una lista, con el OCR y el resaltado enganchados."""

    def _hace(pestanas=None, listas=None) -> CamaraGuionada:
        cam = CamaraGuionada(
            tmp_path / "cam",
            pestanas or [["Archivo"], ["Film", "Zoom"]],
            listas or {"Film": ["Off", "Nivel 1", "Nivel 2"], "Zoom": ["Optico", "Digital"]},
        )
        monkeypatch.setattr(C, "texto", lambda png, **kw: cam.pantalla())
        monkeypatch.setattr(C, "etiqueta_en", lambda png, franja=None: cam.resaltado())
        monkeypatch.setattr(A.time, "sleep", lambda s: None)   # sin esperas: la prueba dura milisegundos
        monkeypatch.setattr(C, "filas_ocr", lambda png, **kw: [
            {"y0": 100 + 40 * i, "y1": 130 + 40 * i, "texto": t} for i, t in enumerate(cam.filas())])
        return cam

    return _hace


# --------------------------------------------------------------------------- navegación


def test_pagina_abre_la_fila_de_la_pestana_correcta(guionada):
    cam = guionada()
    a = A.Aceptacion(cam, con_sd=True)
    a._menu()
    e = a._abre(("film",), "film")
    assert e is not None
    assert cam.abierta == "Film", "no abrió la fila «Film»"
    assert "Nivel 1" in e["ocr"], f"no leyó la lista: {e['ocr']!r}"
    assert a.res["comprobaciones"] == {}, "abrir una fila no es un veredicto, no debe apuntar nada"


def test_pagina_sin_el_rotulo_no_pulsa_intro(guionada):
    cam = guionada()
    a = A.Aceptacion(cam, con_sd=True)
    a._menu()
    assert a._abre(("focus bracket",), "fb") is None
    assert cam.teclas_pulsadas.count("ret") == 0, "pulsó «Intro» a ciegas"
    assert a.res["comprobaciones"]["fila_fb"]["ok"] is False


def test_escoge_baja_hasta_la_opcion_y_la_confirma(guionada):
    cam = guionada()
    a = A.Aceptacion(cam, con_sd=True)
    a._menu()
    a._abre(("film",), "film")
    ok, texto = a._escoge("nivel 2")
    assert ok is True
    assert texto == "Nivel 2", f"no llegó a la opción: {texto!r}"
    assert cam.abierta is None, "no confirmó con «Intro»"
    assert cam.teclas_pulsadas.count("ret") == 2, cam.teclas_pulsadas


def test_escoge_dice_que_no_cuando_la_opcion_no_esta(guionada):
    cam = guionada()
    a = A.Aceptacion(cam, con_sd=True)
    a._menu()
    a._abre(("film",), "film")
    ok, _ = a._escoge("nivel 9", tope=3)
    assert ok is False
    assert cam.abierta == "Film", "confirmó una opción que no era"


# --------------------------------------------------------------------------- la orden completa


class _Bloqueo:
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class _Cam:
    """Lo que `Aceptacion`/`cierre` necesitan de la cámara cuando el guion es de mentira."""

    carpeta = Path("/tmp/a6k-camara-de-mentira")

    def lector_backup(self):
        return None

    def backup(self, pid: int, lector=None) -> bytes:
        return b""

    def resumen(self) -> dict:
        return {}


class _Camara:
    """Context manager de mentira: apunta si se usó y devuelve `_Cam`."""

    usada = 0

    def __init__(self, *a, **kw):
        _Camara.usada += 1

    def __enter__(self):
        return _Cam()

    def __exit__(self, *exc):
        return False


def test_main_sin_sello_no_arranca_la_camara(tmp_path, monkeypatch):
    monkeypatch.setattr(A.harness, "bloqueo", lambda *a, **kw: _Bloqueo())
    monkeypatch.setattr(A.harness, "Camara", _Camara)
    monkeypatch.setattr(A.K, "escalera", lambda *a, **kw: {"sellada": False, "pasos": ["OFF_BY_BIS"]})
    _Camara.usada = 0
    res = A.main(tmp_path / "paquete.dat", tmp_path / "salida")
    assert res["PASS"] is False
    assert res["escalera"]["sellada"] is False
    assert _Camara.usada == 0, "arrancó QEMU con la NAND sin sellar"
    assert json.loads((tmp_path / "salida" / "aceptacion.json").read_text())["PASS"] is False


def test_main_propaga_el_fallo_de_un_paso(tmp_path, monkeypatch):
    monkeypatch.setattr(A.harness, "bloqueo", lambda *a, **kw: _Bloqueo())
    monkeypatch.setattr(A.harness, "Camara", _Camara)
    monkeypatch.setattr(A.K, "escalera", lambda *a, **kw: {"sellada": True, "nand": str(tmp_path / "n.nand")})

    def guion(self, n_fb: int = 3) -> dict:
        self.comprueba("film_look2_backup", True, "0x1070210 = 02")
        self.comprueba("fb_tramas_1D", False, "0 tramas 0x1D")
        return self.cierre()

    monkeypatch.setattr(A.Aceptacion, "guion", guion)
    res = A.main(None, tmp_path / "salida", nand=tmp_path / "n.nand")
    assert res["PASS"] is False, "dio por buena una corrida con un paso fallido"
    assert "fb_tramas_1D" in json.loads((tmp_path / "salida" / "aceptacion.json").read_text())[
        "comprobaciones"]


def test_main_pasa_cuando_todo_pasa(tmp_path, monkeypatch):
    monkeypatch.setattr(A.harness, "bloqueo", lambda *a, **kw: _Bloqueo())
    monkeypatch.setattr(A.harness, "Camara", _Camara)
    monkeypatch.setattr(A.Aceptacion, "guion", lambda self, n_fb=3: (
        self.comprueba("fn_sin_reinicio", True, "0 power-on"), self.cierre())[1])
    assert A.main_cli(["--nand", str(tmp_path / "n.nand"), str(tmp_path / "ok")]) == 0
    assert json.loads((tmp_path / "ok" / "aceptacion.json").read_text())["PASS"] is True
