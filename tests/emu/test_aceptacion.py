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



def test_busca_dump_prefiere_el_primero_que_existe(tmp_path: Path, monkeypatch) -> None:
    """Los `.bin` del volcado no se versionan: al arrancar la escalera hay que encontrar el bueno.

    Pasó de verdad (04-12-2026): `aceptacion428.py build/cfw428/paquete-escalera.tar …` murió con
    `FileNotFoundError: analysis/camera-dumps/nand-20261020/dev_nflasha.bin` porque el volcado está en
    el repo principal, no en el worktree. `busca_dump()` mira `A6000_DUMP`, el del repo y el vecino, y
    si no hay ninguno devuelve None (NAND sintética) en vez de romper.
    """
    import completa as K

    bueno = tmp_path / "dev_nflasha.bin"
    bueno.write_bytes(b"")
    assert K.busca_dump([tmp_path / "no-existe.bin", None, bueno]) == bueno
    assert K.busca_dump([tmp_path / "no-existe.bin", None]) is None
    monkeypatch.setenv("A6000_DUMP", str(bueno))
    assert K.busca_dump() is not None                      # el entorno manda sobre los caminos fijos
    monkeypatch.setenv("A6000_DUMP", str(tmp_path / "tampoco.bin"))
    monkeypatch.setattr(K, "DUMP", tmp_path / "no-existe.bin")
    monkeypatch.setattr(K, "DUMP_VECINO", bueno)
    assert K.busca_dump() == bueno                         # y si el del repo no está, el vecino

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

    # --- API de navegación (la de verdad está probada en test_camara.py con su propio menú)
    def abre_ajuste(self, etiqueta, **_kw) -> dict:
        return self._abre_dict(etiqueta)

    def abre_carpeta(self, etiqueta, **_kw) -> dict:
        return self._abre_dict(etiqueta)

    def _abre_dict(self, etiqueta) -> dict:
        rot = (etiqueta,) if isinstance(etiqueta, str) else tuple(etiqueta)
        rot = tuple(C.normaliza(r) for r in rot)
        self.menu = True
        for tab, filas in enumerate(self.pestanas):
            for i, r in enumerate(filas):
                if any(x in C.normaliza(r) for x in rot):
                    self.tab, self.fila, self.barra = tab, i, False
                    self.abierta = r if r in self.listas else None
                    destino = " | ".join(self.listas[r]) if self.abierta else ""
                    png = self.captura(f"abre-{i}")
                    return {"ok": bool(destino), "etiqueta": "/".join(rot), "pestana": tab,
                            "pagina": 0, "renglon": i, "origen": r, "destino": destino,
                            "vacia": not destino, "pantalla": png.name, "ruta": png}
        return {"ok": False, "etiqueta": "/".join(rot), "pestana": None, "pagina": None,
                "renglon": None, "origen": "", "destino": "no está", "vacia": True,
                "pantalla": "", "ruta": None}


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


def test_entra_film_abre_y_registra_la_ruta(guionada):
    """`_entra_film` delega en `Camara.abre_ajuste` y deja la ruta (pestaña, página, renglón) en el JSON."""
    cam = guionada(pestanas=[["AEL con obturad.", "Film Simulation", "CFW"]],
                   listas={"Film Simulation": ["Kodak", "Fujifilm", "Fujifilm Sim"]})
    a = A.Aceptacion(cam, con_sd=True)
    assert a._entra_film() is True
    assert a.res["comprobaciones"]["film_carpeta"]["ok"] is True
    assert a.res["film_ruta"]["pestana"] == 0 and a.res["film_ruta"]["renglon"] == 1
    assert "Kodak" in a.res["comprobaciones"]["film_carpeta"]["detalle"]


def test_entra_film_con_la_pagina_en_negro_da_fallo(guionada):
    cam = guionada(pestanas=[["AEL con obturad."]], listas={})
    a = A.Aceptacion(cam, con_sd=True)
    assert a._entra_film() is False
    detalle = a.res["comprobaciones"]["film_carpeta"]["detalle"]
    assert a.res["comprobaciones"]["film_carpeta"]["ok"] is False
    assert "no está" in detalle or "vacía" in detalle, detalle


def test_carpeta_cfw_exige_renglones(guionada):
    cam = guionada(pestanas=[["CFW"]], listas={"CFW": ["Focus Bracket", "Focus Br. paso"]})
    a = A.Aceptacion(cam, con_sd=True)
    assert a._carpeta(("cfw",), "cfw") is True
    assert a.res["rutas"]["cfw"]["renglon"] == 0


def test_escoge_baja_hasta_la_opcion_y_la_confirma(guionada):
    cam = guionada()
    cam.menu, cam.abierta, cam.sel = True, "Film", 0
    a = A.Aceptacion(cam, con_sd=True)
    ok, texto = a._escoge("nivel 2")
    assert ok is True
    assert texto == "Nivel 2", f"no llegó a la opción: {texto!r}"
    assert cam.abierta is None, "no confirmó con «Intro»"
    assert cam.teclas_pulsadas.count("ret") == 1, cam.teclas_pulsadas


def test_escoge_dice_que_no_cuando_la_opcion_no_esta(guionada):
    cam = guionada()
    cam.menu, cam.abierta, cam.sel = True, "Film", 0
    a = A.Aceptacion(cam, con_sd=True)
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
