"""EMU-WBI-100 tema 46 — prueba de humo de la pila completa (¿la reanudación llega a userland?).

Dos bloques, el segundo opt-in:

1. **La pila no pierde lo que ya funcionaba** (sin QEMU): `orden.txt` sigue nombrando los cuatro
   parches del tema 46 (`130`, `134`, `139`, `142`) y cada uno conserva su funcionalidad medida:
   `134` publica el cursor y el contador por separado (no en `fin`), barre las ventanas con RMEM#0
   y toma la copia del anillo después de las líneas del cargador; `139` sigue teniendo la sonda de
   trama y `142` la de la térmica, las dos apagadas por omisión.
2. **Prueba de humo** (`A6000_EMU_HUMO=1`, necesita QEMU montado y una NAND con la WBI 4.20):
   arranca 90 s, vuelca boottime y klog y exige, o falla:
   `LD3: Load Image` en el log del modelo; `liro resume complete` y `Restarting tasks` en el klog;
   `IM_RES_CMP -> ACT_ALL` y líneas `EV` en el anillo de boottime.

Uso:
    A6000_EMU_HUMO=1 A6000_COMPLETO=~/.cache/a6000-emu/ag46 \\
      .venv/bin/python -m pytest tests/test_emu_wbi_46_pila_humo.py -q

La NAND, por omisión `$A6000_COMPLETO/arnes/bt420/e.nand`; `A6000_HUMO_NAND` la sustituye y
`A6000_HUMO_SEGUNDOS` cambia la espera. Informe: `reports/emu-wbi-100/tema-46-pila-humo.md`.
"""
from __future__ import annotations

import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
MAQUINA = ROOT / "scripts/emu/maquina"

# Los cuatro parches que el tema 42 tenía en la pila cuando la reanudación dejó de llegar a userland.
PILA = ("130-termica-traza.patch", "134-anillo-boottime-cargador.patch",
        "139-trama-sonda.patch", "142-termica-instante.patch")


def orden() -> list[str]:
    return [ln.strip() for ln in (MAQUINA / "orden.txt").read_text().splitlines()
            if ln.strip() and not ln.lstrip().startswith("#")]


def texto(nombre: str) -> str:
    return (MAQUINA / nombre).read_text(errors="replace")


# --- 1. la pila conserva lo medido ------------------------------------------

def test_orden_nombra_los_cuatro() -> None:
    pasos = orden()
    for nombre in PILA:
        assert nombre in pasos, f"{nombre} no está en orden.txt"
    assert pasos.index("122-gic-ldec-en-vuelo.patch") < pasos.index("134-anillo-boottime-cargador.patch")


def test_134_conserva_el_anillo_del_cargador() -> None:
    """`fin` no se toca, la DDR perdida se barre y la copia se toma tras las líneas `L:`."""
    p = texto("134-anillo-boottime-cargador.patch")
    assert "base + 0x14" in p and "base + 8, MEMTXATTRS_UNSPECIFIED, &ncur_le, 4" in p, \
        "el cursor sigue yendo a +8 y el contador a +0x14 (no a fin, +0xC)"
    assert "a6k_log_windows_wipe" in p and "if (!s->ddr_keep)" in p
    assert "nlog = a6k_log_windows(s, logs, true);" in p, "la copia del anillo se toma tras el cargador"


def test_139_y_142_siguen_apagadas_por_omision() -> None:
    p139, p142 = texto("139-trama-sonda.patch"), texto("142-termica-instante.patch")
    assert "A6K_TRAMA_POKE" in p139 and "!s->sm_rd_pending && a6k_trama_poke(out)" in p139
    assert "A6K_TERMICA_INST" in p142


def test_142_no_borra_la_sonda_de_trama() -> None:
    """`142` se generó sobre un árbol sin `139` y traía dos hunks que borraban la sonda.

    Con el orden de `orden.txt` (139 antes que 142) la pila se quedaba sin `A6K_TRAMA_POKE`:
    la sonda de la trama funcionaba en el árbol del tema 39 y no en la pila. Esa pérdida de
    funcionalidad es la regresión que cierra el tema 46 (reports/emu-wbi-100/tema-46-pila-humo.md).
    """
    for nombre in orden():
        for linea in texto(nombre).splitlines():
            assert not (linea.startswith("-") and not linea.startswith("---") and "a6k_trama_poke" in linea), \
                f"{nombre} borra la sonda de trama del 139"


def test_146_empaqueta_a6kcopy_fresco() -> None:
    """El cpio del loader no puede llevar un a6kcopy de antes de su fuente (el «stage 1» mudo)."""
    p = texto("146-a6kcopy-fresco.patch")
    assert "provision/mkinitramfs.py" in p
    assert "getmtime(_src) > os.path.getmtime(_bin)" in p and "build-a6kcopy.sh" in p
    assert "146-a6kcopy-fresco.patch" in orden()


# --- 2. prueba de humo (opt-in, QEMU) ---------------------------------------

@pytest.mark.skipif(os.environ.get("A6000_EMU_HUMO") != "1",
                    reason="opt-in: A6000_EMU_HUMO=1 (necesita QEMU montado y una NAND con la 4.20)")
def test_humo_reanudacion_llega_a_userland(tmp_path: Path) -> None:
    maq = Path(os.environ.get("A6000_COMPLETO") or Path.home() / ".cache/a6000-emu/completo")
    e = maq / "a6000-qemu"
    if not (e / "qemu/build/qemu-system-arm").exists():
        pytest.skip(f"no hay QEMU montado en {e} (scripts/emu/montar.sh)")
    nand = Path(os.environ.get("A6000_HUMO_NAND") or maq / "arnes/bt420/e.nand")
    if not nand.exists():
        pytest.skip(f"no hay NAND con la 4.20 en {nand} (A6000_HUMO_NAND)")

    sys.path[:0] = [str(ROOT / "scripts/wbi")]
    from diff_boottime import volcar  # type: ignore[import-not-found]

    copia = tmp_path / "humo.nand"
    subprocess.run(["cp", "--reflink=auto", str(nand), str(copia)], check=True)
    sock, qmp = tmp_path / "mon.sock", tmp_path / "qmp.sock"
    env = os.environ | {"A6K_NAND": str(copia.resolve()), "A6K_AUDIO": "none"}
    with (tmp_path / "qemu.log").open("wb") as buf:
        p = subprocess.Popen(["./run.sh", "-display", "none", "-monitor", f"unix:{sock},server,nowait",
                              "-qmp", f"unix:{qmp},server,nowait"],
                             cwd=e, env=env, stdout=buf, stderr=subprocess.STDOUT,
                             stdin=subprocess.DEVNULL)
        for _ in range(300):
            if sock.exists() or p.poll() is not None:
                break
            time.sleep(0.1)
        try:
            time.sleep(int(os.environ.get("A6000_HUMO_SEGUNDOS", "90")))
            assert p.poll() is None, "QEMU murió durante el arranque"
            volcar(tmp_path, sock)
        finally:
            if p.poll() is None:
                try:
                    s = socket.socket(socket.AF_UNIX)
                    s.settimeout(10)
                    s.connect(str(sock))
                    s.sendall(b"quit\n")
                    s.close()
                except OSError:
                    pass
                try:
                    p.wait(20)
                except subprocess.TimeoutExpired:
                    p.kill()
                    p.wait()

    def lee(nombre: str) -> str:
        ruta = tmp_path / nombre
        return ruta.read_text(errors="replace") if ruta.exists() else ""

    log = lee("qemu.log")
    klog = lee("klog.txt")
    bt = lee("bt.txt")
    faltas = [que for que, hay in (
        ("LD3: Load Image", "LD3: Load Image" in log),
        ("liro resume complete", "liro resume complete" in klog),
        ("Restarting tasks", "Restarting tasks" in klog),
        ("IM_RES_CMP -> ACT_ALL", "IM_RES_CMP -> ACT_ALL" in bt),
        ("líneas EV en el boottime", any(" EV " in ln or ln.strip().startswith("EV") for ln in bt.splitlines())),
    ) if not hay]
    assert not faltas, f"la reanudación no llegó a userland: falta {', '.join(faltas)} ({tmp_path})"
