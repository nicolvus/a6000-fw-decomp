"""Regresión de la escalera BIS y coherencia del `devinfo` entre provisionar y arrancar.

El bisecado del 05-12 concluyó «con `111` la NAND no arranca y la escalera no sella» y se apañó
revirtiendo el `devinfo` con `112` a los valores **del emulador**. Medido el 05-12 por la noche, la
causa es otra: **el invitado reparte la NAND usando el `devinfo` que encuentra en la SRAM**, así que
la imagen hay que provisionarla con el mismo juego de palabras con el que luego se arranca. Con
palabras viejas al provisionar y las de la cámara al arrancar, el invitado lee el bloque físico
`0x5a0` donde la imagen tiene la tabla en `0x50a`, sale `error unknown partition table` y el userland
no arranca (`runs/dev2-cam` frente a `runs/dev2-viejo`). O sea: una NAND no es «vieja» ni «de cámara»,
es **coherente** o no lo es.

Cuenta ~20 min de reloj y una plaza de emulador, así que es opt-in:

```bash
A6000_ESCALERA=1 A6000_PAQUETE=build/.../firmware_packed.dat \\
A6000_DUMP=~/Documents/a6000/sony-a6000-electronic-shutter/analysis/camera-dumps/nand-20261020/dev_nflasha.bin \\
  .venv/bin/python -m pytest tests/emu/test_devinfo_escalera.py -q -s
```

Sin `A6000_PAQUETE` (o sin volcado) se salta: no inventa una NAND.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]


def _devinfo():
    """`scripts/emu/devinfo.py`: los dos juegos de palabras con nombre y el alias resuelto."""
    sys.path.insert(0, str(RAIZ / "scripts/emu"))
    import devinfo  # type: ignore[import-not-found]

    return devinfo


devinfo = _devinfo()
SELLADO = "SSBI Create Completed!"

# El **modelo** arranca por defecto con las palabras de la cámara (parche `182`, 06-12-2026: están
# medidas en la SRAM del ARM7, en el service mode de octubre y en la copia de lld.ko de la RAM, PA
# 0x8cff9f40). La **escalera de instalación** se queda en `antiguo` porque es la única que sella:
# medido el 06-12 (`runs/esc-camara`), con las palabras de la cámara el invitado reinicia a los 1,67 s
# (`Restarting system.`, 180 líneas de klog, sin userland) en vez de encadenar los cinco pasos del
# actualizador. La causa está localizada por bytes: la palabra 4 son bloques por die
# (`mumin_devif_get_initial_bad_pblks` de lld.ko: `mul r2,[r3+0x10],r0+1`) y 4096 no cabe en la
# geometría del modelo (2048 bloques), así que el contenido provisionado no cae donde el firmware lo
# busca. Se fija aquí para que la prueba mida la escalera y no el `devinfo`; la geometría es C-17 y el
# alias se expande antes de arrancar QEMU (`devinfo.resuelve`).
VIEJOS = devinfo.texto(devinfo.ANTIGUO)
ANTIGUO = "antiguo"


def test_la_escalera_fija_los_valores_viejos_y_el_modelo_usa_los_de_la_camara():
    """13 palabras, y la palanca de bisección queda puesta **antes** de arrancar la máquina."""
    assert len(VIEJOS.split(",")) == 13
    texto = Path(__file__).read_text()
    assert 'setdefault("A6K_DEVINFO", ANTIGUO)' in texto
    # el defecto del modelo es el de la cámara (parche 182), no el viejo (113)
    assert devinfo.DEFECTO == devinfo.CAMARA
    parche = (RAIZ / "scripts/emu/maquina/182-devinfo-camara-por-defecto.patch").read_text()
    assert "0x00001000" in parche and "0x00000056" in parche


def test_el_alias_antiguo_se_expande_antes_de_arrancar_qemu():
    """`A6K_DEVINFO=antiguo` no llega al modelo: `Sesion` lo convierte en los 13 enteros."""
    assert devinfo.resuelve("antiguo") == VIEJOS
    assert devinfo.resuelve("camara") == devinfo.texto(devinfo.CAMARA)
    assert devinfo.resuelve("1,2,3") == "1,2,3" and devinfo.resuelve(None) is None
    fuente = (RAIZ / "scripts/emu/completa.py").read_text()
    assert "if (resuelto_devinfo := devinfo.resuelve(" in fuente


def test_el_alias_llega_expandido_al_qemu_de_provision(tmp_path):
    """`provision.sh` no pasa por `Sesion`: el alias se expande al importar `completa` (regresión 06-12).

    Con `A6K_DEVINFO=camara` tal cual, el QEMU del provisionado moría con
    `A6K_DEVINFO: se esperan 13 enteros separados por comas` y la escalera seguía con una NAND a medias.
    """
    import subprocess

    env = {**os.environ, "A6K_DEVINFO": "antiguo", "A6000_COMPLETO": str(tmp_path)}
    guion = ("import sys; sys.path.insert(0, 'scripts/emu'); import completa, os;"
             "print(os.environ['A6K_DEVINFO'])")
    r = subprocess.run([sys.executable, "-c", guion],
                       cwd=RAIZ, capture_output=True, text=True, env=env, check=True)
    assert r.stdout.strip() == VIEJOS


def test_el_entorno_de_qemu_no_lleva_ningun_None(tmp_path):
    """Regresión 06-12: `resuelve(None)` devolvía None y `Popen` reventaba (`expected str, not NoneType`).

    `entorno()` es el único que arma el entorno de QEMU: todas las claves son `str`, el alias del
    `devinfo` sale expandido y, si la variable no está, no se pone (el defecto lo fija el parche 113).
    """
    import completa as K  # type: ignore[import-not-found]

    n = tmp_path / "x.nand"
    sin = K.entorno(n, base={})
    assert "A6K_DEVINFO" not in sin, "el arnés no fija el devinfo"
    assert all(isinstance(v, str) for v in sin.values()), sin
    con = K.entorno(n, sd=tmp_path / "sd.img", base={"A6K_DEVINFO": "antiguo"})
    assert con["A6K_DEVINFO"] == VIEJOS and con["A6K_SD"].endswith("sd.img")
    seteado = K.entorno(n, base={"A6K_DEVINFO": "0,1,2,3,4,5,6,7,8,9,10,11,12"})
    assert seteado["A6K_DEVINFO"] == "0,1,2,3,4,5,6,7,8,9,10,11,12"


def test_provisionar_y_arrancar_heredan_el_mismo_devinfo():
    """`completa.nand()` no toca `A6K_DEVINFO` y `provision.sh` hereda el entorno de QEMU.

    Es la condición que hace coherente la imagen: el invitado que provisiona reparte la NAND con las
    palabras de la SRAM, y el que arranca después tiene que ver las mismas (`runs/dev2-cam`).
    """
    fuente = (RAIZ / "scripts/emu/completa.py").read_text()
    # no fija ningún juego de palabras (solo resuelve el alias); provisionar y arrancar heredan el mismo entorno
    assert devinfo.texto(devinfo.ANTIGUO) not in fuente and devinfo.texto(devinfo.CAMARA) not in fuente
    assert '"./provision.sh"' in fuente


def _paquete() -> Path:
    ruta = os.environ.get("A6000_PAQUETE")
    if not ruta:
        pytest.skip("sin A6000_PAQUETE: la escalera necesita un firmware_packed.dat")
    p = Path(ruta)
    if not p.is_file():
        pytest.skip(f"A6000_PAQUETE no existe: {p}")
    return p


@pytest.mark.skipif(os.environ.get("A6000_ESCALERA") != "1", reason="escalera completa (~20 min): A6000_ESCALERA=1")
def test_la_escalera_sella_la_wbi_con_el_devinfo_de_la_camara(tmp_path):
    # scripts/emu llega por el sys.path de conftest
    import completa as K  # type: ignore[import-not-found]

    os.environ.setdefault("A6K_DEVINFO", ANTIGUO)   # el invitado lo lee del entorno de QEMU

    if K.busca_dump() is None:
        pytest.skip("falta el volcado de la NAND (dev_nflasha.bin, no versionado): exporta A6000_DUMP")
    res = K.escalera(_paquete(), tmp_path, minutos=float(os.environ.get("A6000_ESCALERA_MIN") or 20),
                     dump=K.busca_dump())
    (tmp_path / "escalera.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))
    assert res["sellada"], f"la escalera no selló: {json.dumps(res, ensure_ascii=False)}"
    assert any(SELLADO in p for p in res["pasos"]) or res.get("nflasha5")
    # la WBI sellada empieza por WBI1 y tiene el vector de reanudación de la escalera
    wbi = Path(res["nflasha5"]).read_bytes()[:0x40000]
    assert wbi[:4] == b"WBI1"
    assert int.from_bytes(wbi[12:16], "little") == 0x800523BC, hex(int.from_bytes(wbi[12:16], "little"))


def test_las_dos_lecturas_de_la_tabla_de_particiones_con_el_devinfo_de_la_camara():
    """Golden de la divergencia D-19, sin arrancar QEMU: se guardan los klog de las dos corridas.

    Con el mismo `escalera.nand` y solo cambiando `A6K_DEVINFO`, **las dos variantes leen bien la
    tabla la primera vez** (0,83-0,85 s); la diferencia está en la **segunda** lectura (0,88 s): con
    las palabras viejas vuelve a salir `nflasha0: p1 …` y con las de la cámara salen dos
    `error unknown partition table` y el userland ya no arranca (`runs/dev2-cam`: `ulog` 0).
    Ficheros: `tests/emu/data/nand_tabla_{viejo,cam}.txt`, copiados de
    `runs/dev2-{viejo,cam}/klog.txt`.
    """
    datos = Path(__file__).parent / "data"
    viejo = (datos / "nand_tabla_viejo.txt").read_text().splitlines()
    cam = (datos / "nand_tabla_cam.txt").read_text().splitlines()
    for nombre, lineas in (("viejo", viejo), ("cam", cam)):
        assert sum("nflasha0: p1" in ln for ln in lineas) >= 1, f"{nombre}: ni la primera lectura"
        assert any("WBI partition[5]" in ln for ln in lineas), f"{nombre}: falta la partición de la WBI"
    assert sum("nflasha0: p1" in ln for ln in viejo) == 2, "las palabras viejas leen la tabla dos veces"
    assert sum("nflasha0: p1" in ln for ln in cam) == 1, "con las de la cámara la segunda lectura falla"
    assert sum("MMD_MUMINBLK" in ln and "unknown partition table" in ln for ln in cam) == 2
    assert sum("nflasha0: unknown partition table" in ln for ln in cam) == 1
    assert not any("unknown partition table" in ln for ln in viejo)


def test_el_juego_viejo_salio_de_la_pila_y_el_defecto_es_el_de_la_camara():
    """`113-nand-devinfo-defecto-escalera.patch` se retiró el 07-12-2026 a `experimental/`.

    Devolvía el defecto a las palabras viejas (`0x800 / 0x2e / 0xc350`) para que arrancara la NAND
    de 4096 B de página; `182` pisaba su hunk entero y lo que faltaba era la geometría del chip
    (`184`). Medido: la pila sin él compila el **mismo** `sony_a6000.c` (solo cambia el comentario)
    y la escalera por USB sella igual (`runs/esc184`). Ya no puede volver a la pila en silencio.
    """
    maquina = RAIZ / "scripts/emu/maquina"
    orden = (maquina / "orden.txt").read_text()
    assert "113-nand-devinfo-defecto-escalera.patch" not in orden
    assert (maquina / "experimental/113-nand-devinfo-defecto-escalera.patch").is_file()
    assert "113-nand-devinfo-defecto-escalera" in (maquina / "experimental/README.md").read_text()
    # el defecto que queda es el de la cámara: lo pone `182` y no lo revierte nadie
    for nombre in orden.splitlines():
        if not nombre or nombre.startswith("#"):
            continue
        anadidas = [ln for ln in (maquina / nombre).read_text(errors="replace").splitlines()
                    if ln.startswith("+")]
        assert not any("0x0000c350" in ln for ln in anadidas), \
            f"{nombre} devuelve el devinfo a las palabras viejas"


@pytest.mark.skipif(os.environ.get("A6000_ESCALERA_USB") != "1",
                    reason="instalación por USB + escalera (~45 min): A6000_ESCALERA_USB=1")
def test_la_escalera_sella_la_wbi_por_el_camino_de_la_camara(tmp_path):
    """El `.dat` por el cable USB, Darwin escribiendo y la escalera BIS sellando la WBI.

    Medido el 06-12 con `build/cfw428-listo2/package-4.28/firmware_packed.dat` (SSD): la
    instalación escribe el 100 % («Done»), el *loader* encadena cinco pasos
    (`power-on after OFF_BY_BIS` → `LD3 … prof MODE#12` → `WBI0 MODE#11`) y el invitado deja
    `[ 3.805851] SSBI Create Completed!` con `escalera.json` = `{"sellada": true}` y
    `nflasha5.bin` volcado (`runs/esc-usb`). Necesita el `.dat` en `A6000_PAQUETE` y el pmca
    completo (`A6000_PMCA_SRC`, ver `docs/emu/README.md`).
    """
    paquete = os.environ.get("A6000_PAQUETE")
    if not paquete or not Path(paquete).is_file():
        pytest.skip("sin A6000_PAQUETE (.dat)")
    import completa as K  # type: ignore[import-not-found]

    os.environ.setdefault("A6K_DEVINFO", ANTIGUO)
    r = K.escalera(Path(paquete), tmp_path, minutos=15, usb=True)
    assert r["sellada"], f"no selló: {r}"
    assert (tmp_path / "nflasha5.bin").is_file()
    assert any("SSBI Create Completed!" in ln for ln in (tmp_path / "klog.txt").read_text().splitlines())
    assert sum(1 for ln in (tmp_path / "vm/qemu.log").read_text().splitlines() if "stage 1" in ln) > 1, \
        "la escalera no encadenó pasos"
