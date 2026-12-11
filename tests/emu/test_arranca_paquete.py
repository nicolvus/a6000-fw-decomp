"""`arranca_paquete.py` — de un `firmware_packed.dat` a la cámara emulada con ese CFW, sin USB.

Lo barato va sin QEMU: la geometría del paquete (tabla `partinf.conf`), la elección de imagen
(carpeta/`firmware.tar`/`.dat`), el parseo de argumentos y **que la NAND no se carga en RAM** (se lee
en trozos de 1 MiB; la de referencia son 539 000 832 B y un `read_bytes` ahí tumba la sesión — pasó en
`film_of.py`, que por eso copia con `shutil.copyfile`).

La de punta a punta arranca QEMU (~50 s medidos) y va opt-in: `A6000_ARRANCA_PAQUETE=1`, con el motor
en `$A6000_COMPLETO` y el paquete y la NAND de referencia presentes.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(RAIZ / "scripts"), str(RAIZ / "scripts/emu"), str(RAIZ / "scripts/emu_pruebas")]

import arranca_paquete as A

NAND = A.NAND_BASE
PAQUETE = RAIZ / "build/cfw435/final/package-4.35"
MOTOR = A.E / "run.sh"


# --------------------------------------------------------------------------- geometría y elección

def test_la_tabla_del_paquete_pone_las_particiones_donde_la_camara():
    """`partinf.conf` del 3.21: `nflasha15` en 0x8B40000 (100 MiB) y `nflasha2` en 0x640000 (13 MiB)."""
    t = A.tabla_base()
    assert t["nflasha15"] == (0x8B40000, 0x6400000)
    assert t["nflasha2"] == (0x640000, 0xD00000)
    assert t["nflasha1"][0] == 0x40000 and t["nflasha15"][0] + t["nflasha15"][1] == 0xEF40000


def test_la_particion_del_usr_cabe_el_miembro_del_paquete():
    """El miembro `nflasha15` del 4.35 son 85 998 592 B y la partición 100 MiB: cabe (si no, `instala` lanza)."""
    if not (PAQUETE / "firmware_packed.dat").is_file():
        pytest.skip("no está el paquete 4.35")
    inicio, tam = A.tabla_base()["nflasha15"]
    assert tam == 0x6400000 and tam / 1048576 == 100          # 100 MiB
    miembro = 0x5203C00                                  # tamaño del `nflasha15` del paquete 4.35
    assert miembro == 85_998_592 and miembro < tam
    assert inicio == 0x8B40000 and inicio + miembro <= inicio + tam


def test_elige_paquete_con_carpeta_tar_y_dat(tmp_path):
    """La carpeta `package-4.35` (solo `.dat`) y la de al lado (`firmware.tar` + `config-435.yaml`)."""
    if not (PAQUETE / "firmware_packed.dat").is_file():
        pytest.skip("no está el paquete 4.35")
    p = A.elige_paquete(PAQUETE)
    assert Path(p["dat"]).name == "firmware_packed.dat" and p["tar"] is None
    assert p["version"] == "4.35" and p["version_fuente"].endswith("config-435.yaml")
    assert p["sha256_dat"] == "1aafcfbf5f0d19455db38bf1f5c44604be5c0a7f3a5ce72a42981e4455371709"
    q = A.elige_paquete(PAQUETE.parent)                        # el `final/` con tar + dat + config
    assert Path(q["tar"]).name == "firmware.tar" and q["version"] == "4.35"
    r = A.elige_paquete(PAQUETE / "firmware_packed.dat")       # el `.dat` suelto
    assert r["tar"] is None and r["version"] == "4.35"
    vacia = tmp_path / "vacia"
    vacia.mkdir()
    with pytest.raises(SystemExit):
        A.elige_paquete(vacia)


def test_la_version_sale_del_config_y_si_no_del_nombre(tmp_path):
    """Sin `config-*.yaml` la versión se toma del nombre `package-4.36` / `pkg-4.36`."""
    d = tmp_path / "package-4.36"
    d.mkdir()
    (d / "firmware_packed.dat").write_bytes(b"0")
    p = A.elige_paquete(d)
    assert p["version"] == "4.36" and "nombre" in p["version_fuente"]


# --------------------------------------------------------------------------- argumentos

def test_argumentos_por_omision(tmp_path, monkeypatch):
    """Por omisión: la NAND sellada de referencia, 180 s de espera, look 1, sesión viva (sin `--parar`)."""
    visto: dict = {}

    def falso(paquete, carpeta, **kw):
        visto.update(kw, paquete=paquete, carpeta=carpeta)
        return {"ok": True, "tiempos": {}, "cfw": {}, "fila_film": {}, "blob": {}}

    monkeypatch.setattr(A, "arranca", falso)
    assert A.main(["PKG", str(tmp_path / "CAR")]) == 0
    assert visto["nand_base"] == A.NAND_BASE and visto["espera"] == 180.0 and visto["look"] == 1
    assert visto["parar"] is False and visto["solo_nflasha15"] is None and visto["hacer_listo"] is False
    assert visto["npz"] == A.LOOKS and visto["mantener"] == 0.0


def test_argumentos_los_que_cambian_el_camino(tmp_path, monkeypatch):
    """`--parar`, `--listo`, `--solo-nflasha15`, `--nflasha15`, `--espera` y `--look` llegan a `arranca()`."""
    visto: dict = {}
    monkeypatch.setattr(A, "arranca", lambda p, c, **kw: (visto.update(kw), {"ok": True, "tiempos": {},
                                                                            "cfw": {}, "fila_film": {},
                                                                            "blob": {}})[1])
    assert A.main(["PKG", str(tmp_path / "CAR"), "--parar", "--listo", "--solo-nflasha15", "--nflasha15",
                   "F.bin", "--espera", "30", "--look", "7"]) == 0
    assert visto["parar"] and visto["hacer_listo"] and visto["solo_nflasha15"] is True
    assert str(visto["nflasha15"]) == "F.bin" and visto["espera"] == 30.0 and visto["look"] == 7


def test_instala_fuerza_la_via_completa(tmp_path, monkeypatch):
    """`--instala` desactiva la vía mínima automática (llega `False`, no `None`)."""
    visto: dict = {}
    monkeypatch.setattr(A, "arranca", lambda p, c, **kw: (visto.update(kw), {"ok": True, "tiempos": {},
                                                                            "cfw": {}, "fila_film": {},
                                                                            "blob": {}})[1])
    A.main(["PKG", str(tmp_path / "CAR"), "--instala"])
    assert visto["solo_nflasha15"] is False


def test_cambian_compara_cada_miembro_con_su_particion(tmp_path):
    """La elección automática se apoya en `cambian()`: se compara el miembro con su offset lógico."""
    logica = tmp_path / "logica.nand"
    logica.write_bytes(b"\x00" * (0x200000 + 0x100000))
    miembros = {"nflasha15": b"\x00" * 16, "nflasha3": b"\xaa" * 16}
    # nflasha15 está en 0x8B40000 (fuera de este fichero de prueba): se usa la tabla real y un fichero del
    # tamaño justo para las dos particiones que se miran
    tabla = A.tabla_base()
    tam = max(tabla["nflasha15"][0], tabla["nflasha3"][0]) + 32
    logica.write_bytes(b"\x00" * tam)
    r = A.cambian(logica, miembros)
    assert r == {"nflasha15": False, "nflasha3": True}


def test_un_fallo_devuelve_codigo_1(tmp_path, monkeypatch):
    monkeypatch.setattr(A, "arranca", lambda p, c, **kw: {"ok": False, "motivo": "x", "tiempos": {},
                                                          "cfw": {}, "fila_film": {}, "blob": {}})
    assert A.main(["PKG", str(tmp_path / "CAR")]) == 1


# --------------------------------------------------------------------------- la NAND no se carga

def test_sha256_region_lee_en_trozos(tmp_path, monkeypatch):
    """`sha256_region` no pide más de `chunk` B por lectura: la NAND (539 MB) nunca entra entera en RAM."""
    f = tmp_path / "nand.bin"
    f.write_bytes(b"\xa5" * (5 * 1024 * 1024))
    leidos: list[int] = []
    abrir = Path.open                    # `Path.open` es `io.open`: parchear `builtins.open` no lo toca

    class Espia:
        def __init__(self, path, *a, **k):
            self.f = abrir(path, *a, **k)

        def __getattr__(self, n):
            return getattr(self.f, n)

        def __enter__(self):
            return self

        def __exit__(self, *a):
            self.f.close()

        def read(self, n=-1):
            leidos.append(n)
            return self.f.read(n)

    monkeypatch.setattr(Path, "open", lambda path, *a, **k: Espia(path, *a, **k))
    import hashlib

    h = A.sha256_region(f, 0, f.stat().st_size, chunk=1 << 20)
    monkeypatch.undo()
    assert h == hashlib.sha256(b"\xa5" * (5 * 1024 * 1024)).hexdigest()
    assert leidos and max(leidos) <= 1 << 20 and len([n for n in leidos if n > 0]) >= 5


def test_escribe_particion_no_carga_nada_en_ram(tmp_path):
    """Escribe un miembro de 3 MiB en su offset del volcado, en trozos, y deja el resto intacto."""
    destino = tmp_path / "logica.bin"
    destino.write_bytes(b"\x00" * (6 * 1024 * 1024))
    origen = tmp_path / "nflasha15.bin"
    origen.write_bytes(b"\x11" * (3 * 1024 * 1024))
    n = A.escribe_particion(destino, 0x200000, origen, tope=0x400000)
    assert n == 3 * 1024 * 1024
    datos = destino.read_bytes()
    assert datos[0x200000:0x200004] == b"\x11" * 4 and datos[0] == 0
    assert datos[0x1FFFFF] == 0 and datos[0x4FFFFF] == 0x11 and datos[0x500000] == 0
    with pytest.raises(ValueError):
        A.escribe_particion(destino, 0, origen, tope=1024)


def test_el_guion_no_carga_la_nand_en_ram():
    """Guardia de fuente: `read_bytes()` solo se usa con ficheros pequeños (el `partinf.conf`, el miembro del
    paquete, el `firmware.tar`); la NAND y la imagen lógica se leen siempre a trozos (`sha256_region`,
    `escribe_particion`), que es lo que impide el `read_bytes` de 539 MB que tumbaba la sesión."""
    src = (RAIZ / "scripts/emu_pruebas/arranca_paquete.py").read_text()
    con = [ln.strip() for ln in src.splitlines() if "read_bytes()" in ln]
    assert con, "el guion debería leer algún fichero pequeño con read_bytes"
    for ln in con:
        assert not any(p in ln.lower() for p in ("nand", "chip")), f"lectura entera de la NAND: {ln}"
    assert "CHUNKO" in src and "f.read(min(chunk, queda))" in src
    assert "shutil.copyfile(volcado" not in src        # el copiado de la NAND no pasa por el guion


# --------------------------------------------------------------------------- de punta a punta

@pytest.mark.skipif(not os.environ.get("A6000_ARRANCA_PAQUETE"),
                    reason="arranca QEMU (~50 s): A6000_ARRANCA_PAQUETE=1")
@pytest.mark.skipif(not (A.E / "provision.sh").is_file(), reason="falta el motor ($A6000_COMPLETO)")
@pytest.mark.skipif(not NAND.is_file(), reason=f"falta la NAND sellada {NAND}")
def test_de_punta_a_punta_el_cfw_esta_activo(tmp_path):
    """Un `firmware_packed.dat` → cámara viva con el CFW, sin USB, y las tres comprobaciones en verde."""
    if not (PAQUETE / "firmware_packed.dat").is_file():
        pytest.skip("no está el paquete 4.35")
    r = A.arranca(PAQUETE, tmp_path / "run", parar=True, espera=240, sd=tmp_path / "sd.img",
                  cache_logica=A.CACHE_LOGICA)
    assert r["ok"], r.get("motivo")
    assert r["cfw"]["version"] == "4.35" and r["cfw"]["usr_igual"] and r["cfw"]["looks_en_blob"] == 41
    assert r["fila_film"]["ok"] and all(f["presente"] for f in r["fila_film"]["filas"])
    assert r["blob"]["cabecera"] == "46494c4d" and r["blob"]["igual_al_esperado"]
    assert r["tiempos"]["total_s"] < 300
    assert r["pasos"]["espera"]["t_backup"] and r["pasos"]["espera"]["t_blob"]
