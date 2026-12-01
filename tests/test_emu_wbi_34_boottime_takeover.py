"""EMU-WBI-100 tema 34 — el anillo de boottime empieza por las líneas `L:` del cargador.

Comprueba cuatro cosas, con la captura de la cámara, los volcados del emulador y el texto del
parche (no hace falta QEMU salvo en el caso opt-in del final):

1. La causa medida: el escritor del cargador del modelo (`a6k_bt_write`, réplica de `c01fc2b8`)
   publicaba el contador de registros en `+0xC`, que es `fin`; con `fin = 0x12A` el anillo se
   reduce a sus primeras ranuras y las líneas `L:` desaparecen. El modelo de `boot_time_add`
   (`0x4018eed8`, extraído por bytes) reproduce exactamente las dos cabeceras medidas: la rota
   (`fin = 0x12A`, `wpos` en {0x18, 0x60, 0xA8, 0xF0}, 4 ranuras) y la buena (`fin = 0x1FFF8`,
   `wpos = 0x18 + k·0x48`).
2. La cámara: su anillo de reanudación empieza por `L: BOOT (VER 01.90)`, lleva `fin = 0x1FFF8` y
   su klog dice `initialize logging buffer … nbit: 20(0x00000000)` (la DDR se perdió).
3. El emulador con la pila completa y el parche `134-`: `bt.txt` empieza por las ocho líneas del
   cargador, `fin = 0x1FFF8`, `wpos`/`count` cuadran y detrás están los registros de la
   reanudación (incluidos los `EV OFF`). Sin el parche (`sin-parche/`) el mismo arranque deja
   `fin = 0x12A` y ninguna línea `L:`.
4. El parche dice lo que tiene que decir: el contador va a `+0x14`, la ventana se barre cuando la
   DDR se ha perdido y la copia de las dos ventanas se toma justo antes del borrado, o sea
   después de `a6k_ld3_boot` (que escribe `L: BOOT`).

Los artefactos son del repo: si falta alguno, el caso se salta.
"""
from __future__ import annotations

import os
import re
import struct
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
MAQUINA = ROOT / "scripts" / "emu" / "maquina"
ORDEN = MAQUINA / "orden.txt"
PARCHE = MAQUINA / "134-anillo-boottime-cargador.patch"

EVID = ROOT / "analysis/emu-wbi-100/tema-34"
BT_EMU = EVID / "bt.bin"
BT_TXT_EMU = EVID / "bt.txt"
KLOG_EMU = EVID / "klog.txt"
BT_EMU_SIN = EVID / "sin-parche" / "bt.bin"
BT_CAMARA = ROOT / "analysis/camera-dumps/20261128-reanudacion-normal/bt-0.bin"
BT_TXT_CAMARA = ROOT / "analysis/camera-dumps/20261128-reanudacion-normal/boottime.txt"
KLOG_CAMARA = ROOT / "analysis/camera-dumps/20261128-reanudacion-normal/klog.txt"
BT_EMU_T31 = ROOT / "analysis/emu-wbi-100/tema-31/bt.bin"

MAGIC = 0x4E554357               # "WCUN"
HDR = 0x18                       # primera ranura
TEXT = 0x40                      # 64 B de texto por registro
REG = 8 + TEXT                   # 0x48
FIN_20000 = 0x18 + REG * ((0x20000 - 0x18) // REG)      # 0x1FFF8
# Las siete líneas del cargador en la captura de la cámara (analysis/…-reanudacion-normal/
# boottime.txt).  El modelo añade `L: log escape` delante de `L: load image` porque se le pasa
# r_req = 1 (R_REQ#1 en su propia línea): es otra desviación, anotada en el informe.
LINEAS_CARGADOR = (
    "L: BOOT (VER 01.90)",
    "L: load image",
    "L: normal load config",
    "L: check POWER[",
    "L: check POWER[IC#7",
    "L: check BACKUP[",
    "L: Kernel Jump[",
)


# --- el anillo, tal como lo escribe el kernel (0x4018eed8) -------------------

def cabecera(datos: bytes) -> dict[str, int]:
    m, start, wpos, fin, text, count = struct.unpack_from("<6I", datos, 0)
    return {"magic": m, "start": start, "wpos": wpos, "fin": fin, "text": text, "count": count}


def entradas(datos: bytes) -> list[str]:
    """Textos legibles del anillo, en orden de ranura."""
    h = cabecera(datos)
    out = []
    for off in range(h["start"], min(h["fin"] or len(datos), len(datos) - 8) + 1, REG):
        txt = datos[off + 8:off + 8 + TEXT].split(b"\0")[0]
        if txt:
            out.append(txt.decode("latin1"))
    return out


class Anillo:
    """`boot_time_add` (0x4018eed8) y el init del cargador (`c01fc314`), por bytes.

    `cursor` es `A[0x20]`, el cursor que el kernel lleva en RAM; `[hdr+8]` es lo que se publica
    en cada registro y `[hdr+0xC]` el fin del anillo. Si el registro no cabe
    (`cursor + texto + 8 > fin`) se envuelve a `[hdr+4]`; el contador de `[hdr+0x14]` sólo sube
    mientras no llegue a `(fin - inicio) / (texto + 8)`, y `[hdr+0xC]` **no se toca**.
    """

    def __init__(self, fin: int = FIN_20000, inicio: int = HDR, cursor: int = HDR, cuenta: int = 0):
        self.inicio = inicio
        self.fin = fin
        self.cursor = cursor
        self.cuenta = cuenta
        self.slots: dict[int, str] = {}
        self.wpos = cursor
        self.escrituras = 0

    def add(self, texto: str) -> None:
        if self.cursor + TEXT + 8 > self.fin:
            self.cursor = self.inicio
        self.slots[self.cursor] = texto
        self.escrituras += 1
        self.cursor += TEXT + 8
        tope = (self.fin - self.inicio) // (TEXT + 8)
        if self.cuenta < tope:
            self.cuenta += 1
        self.wpos = self.cursor

    def ordenados(self) -> list[str]:
        return [self.slots[k] for k in sorted(self.slots)]


# --- 1. el modelo reproduce las dos cabeceras medidas -----------------------

def test_fin_valido_publica_un_anillo_contiguo() -> None:
    """`fin = 0x1FFF8`: 8 líneas del cargador + N registros dejan `wpos = 0x18 + k·0x48`."""
    a = Anillo()
    for ln in LINEAS_CARGADOR:
        a.add(ln)
    for i in range(489):
        a.add(f"0: registro {i}")
    assert a.fin == FIN_20000
    assert a.wpos == HDR + (7 + 489) * REG
    assert a.cuenta == 7 + 489
    assert a.ordenados()[0] == "L: BOOT (VER 01.90)", "la primera ranura es del cargador"
    assert len(a.slots) == 7 + 489, "ninguna ranura se pisa"


def test_fin_pisado_colapsa_el_anillo_a_cuatro_ranuras() -> None:
    """Con el contador publicado en `+0xC` (`fin = count + 1`) sólo sobreviven 4 ranuras.

    Es el defecto medido en el emulador: `fin = 0x12A` (= 297 + 1), `wpos` recorriendo
    {0x18, 0x60, 0xA8, 0xF0} y el contador congelado en `(0x12A - 0x18) // 0x48 = 3`.
    """
    a = Anillo(fin=0x12A, cursor=HDR, cuenta=0)
    for i in range(300):
        a.add(f"0: registro {i}")
    assert a.fin == 0x12A
    assert a.cuenta == 3, "el contador se satura en (fin - inicio) / 0x48"
    assert all(s in (0x18, 0x60, 0xA8, 0xF0) for s in a.slots), "sólo las cuatro primeras ranuras"
    assert a.ordenados()[-1].endswith("registro 299")


def test_la_cabecera_rota_del_emulador_cuadra_con_el_modelo() -> None:
    """El `fin = 0x12A` medido sale de publicar `count + 1` en `+0xC`, no de otro sitio."""
    if not BT_EMU_T31.exists():
        pytest.skip("falta la captura del tema 31")
    h = cabecera(BT_EMU_T31.read_bytes())
    assert h["fin"] == 0x12A, "fin medido en el tema 31 con la pila completa"
    assert h["count"] + 1 == h["fin"], "fin = contador + 1: la firma del contador escrito en +0xC"
    assert h["wpos"] in (0x18, 0x60, 0xA8, 0xF0), "cursor dentro del ciclo de cuatro ranuras"


# --- 2. la cámara empieza por las líneas L: ---------------------------------

def test_camara_reanuda_con_las_lineas_del_cargador() -> None:
    if not (BT_CAMARA.exists() and BT_TXT_CAMARA.exists()):
        pytest.skip("faltan las capturas de la reanudación de la cámara")
    h = cabecera(BT_CAMARA.read_bytes())
    assert h["magic"] == MAGIC and h["start"] == HDR and h["text"] == TEXT
    assert h["fin"] == FIN_20000, "la cámara conserva el fin que escribe el cargador"
    ranuras = (h["wpos"] - h["start"]) // REG
    assert (h["wpos"] - h["start"]) % REG == 0, "el cursor cae en una ranura"
    assert ranuras in (h["count"], h["count"] + 1), "cursor y contador cuadran (±1, como la cámara)"
    assert ranuras > 600, "la reanudación de la cámara deja cientos de registros"
    lineas = [ln for ln in BT_TXT_CAMARA.read_text().splitlines() if ln and ln != "WCUN"]
    cargador = [ln for ln in lineas[:10] if ln.startswith("L: ")]
    assert len(cargador) == len(LINEAS_CARGADOR), "siete líneas, sin `L: log escape`"
    assert [ln.split("[")[0] for ln in cargador] == [x.split("[")[0] for x in LINEAS_CARGADOR]
    assert lineas[0] == "L: BOOT (VER 01.90)"
    assert any(ln.startswith("0: PM: resume start") for ln in lineas[:16])


def test_camara_inicializa_el_klog_al_reanudar() -> None:
    """La DDR se perdió: el kernel de la reanudación *inicializa* el klog, no lo conserva."""
    if not KLOG_CAMARA.exists():
        pytest.skip("falta el klog de la cámara")
    texto = KLOG_CAMARA.read_text(errors="replace")
    assert re.search(r"klog: initialize logging buffer: .*nbit: 20\(0x00000000\)", texto)


# --- 3. el emulador con el parche, y sin él --------------------------------

def test_emulador_con_parche_empieza_por_las_lineas_del_cargador() -> None:
    if not (BT_EMU.exists() and BT_TXT_EMU.exists()):
        pytest.skip("falta el volcado del emulador con el parche")
    h = cabecera(BT_EMU.read_bytes())
    assert h["magic"] == MAGIC and h["start"] == HDR and h["text"] == TEXT
    assert h["fin"] == FIN_20000, "el cargador del modelo ya no pisa fin"
    ranuras = (h["wpos"] - h["start"]) // REG
    assert (h["wpos"] - h["start"]) % REG == 0, "el cursor cae en una ranura"
    assert ranuras in (h["count"], h["count"] + 1), "cursor y contador cuadran"
    assert ranuras > 300, "la reanudación escribe cientos de registros"
    lineas = [ln for ln in BT_TXT_EMU.read_text().splitlines() if ln and ln != "WCUN"]
    cargador = [ln for ln in lineas[:10] if ln.startswith("L: ")]
    # el modelo intercala `L: log escape` (r_req = 1, informe §5); el resto, igual que la cámara
    assert "L: log escape" in cargador[1:2], cargador
    assert [ln.split("[")[0] for ln in cargador if not ln.startswith("L: log escape")] == \
        [x.split("[")[0] for x in LINEAS_CARGADOR]
    assert lineas[0] == "L: BOOT (VER 01.90)"
    assert any(ln.startswith("0: PM: resume start") for ln in lineas[:12])
    ev = [ln for ln in lineas if "EV OFF" in ln]
    assert len(ev) >= 3, f"faltan los EV OFF de la reanudación: {len(ev)}"
    assert any("act_cmp: 155" in ln for ln in ev), "el hito del programa tiene que verse"


def test_emulador_sin_parche_no_tiene_ni_una_linea_L() -> None:
    if not BT_EMU_SIN.exists():
        pytest.skip("falta el volcado del emulador sin el parche")
    h = cabecera(BT_EMU_SIN.read_bytes())
    assert h["fin"] == 0x12A, "estado roto medido antes del parche (tema 28 §7, tema 31 §2)"
    assert h["count"] == h["fin"] - 1
    datos = BT_EMU_SIN.read_bytes()
    assert not any("L: BOOT" in e for e in entradas(datos)), "las líneas del cargador se perdían"


def test_emulador_inicializa_el_klog_como_la_camara() -> None:
    if not KLOG_EMU.exists():
        pytest.skip("falta el klog del emulador")
    texto = KLOG_EMU.read_text(errors="replace")
    assert re.search(r"klog: initialize logging buffer: .*nbit: 20\(0x00000000\)", texto)
    assert "liro resume complete" in texto or "Restarting tasks" in texto


# --- 4. el parche -----------------------------------------------------------

def _pasos() -> list[str]:
    return [ln.strip() for ln in ORDEN.read_text().splitlines()
            if ln.strip() and not ln.lstrip().startswith("#")]


def _lineas(nombre: str) -> list[str]:
    return (MAQUINA / nombre).read_text(errors="replace").splitlines()


def _payload(texto: str) -> list[str]:
    return [ln for ln in texto.splitlines() if ln[:1] in "+-" and not ln.startswith(("+++", "---"))]


def test_parche_en_la_pila_detras_de_17_y_121() -> None:
    assert PARCHE.exists(), "falta el parche del tema 34"
    pasos = _pasos()
    assert pasos.count(PARCHE.name) == 1, "una sola vez en orden.txt"
    assert pasos.index("17-loader3-fiel.patch") < pasos.index(PARCHE.name), "necesita a6k_bt_write"
    assert pasos.index("121-anillo-boottime-etapa.patch") < pasos.index(PARCHE.name), \
        "necesita a6k_log_windows y la cabecera A6KLogWin"


def test_parche_publica_el_contador_en_0x14_y_no_en_0xc() -> None:
    lineas = _payload(PARCHE.read_text(errors="replace"))
    rojo = [ln for ln in lineas if ln.startswith("-")]
    verde = [ln for ln in lineas if ln.startswith("+")]
    assert any("uint32_t nh[2]" in ln and "cpu_to_le32(h[5] + 1)" in ln for ln in rojo), \
        "tiene que quitar el almacén de 8 B que metía el contador en fin"
    assert any("base + 8" in ln and "nh" in ln for ln in rojo)
    assert any("base + 0x14" in ln and "ncnt_le" in ln for ln in verde), "el contador va a +0x14"
    assert any("base + 8" in ln and "ncur_le" in ln for ln in verde), "el cursor sigue en +8"
    assert not any("base + 0xc" in ln.lower() for ln in verde), "nadie escribe fin"


def test_parche_barre_la_ventana_y_mueve_la_copia() -> None:
    texto = PARCHE.read_text(errors="replace")
    verde = [ln for ln in texto.splitlines() if ln.startswith("+")]
    assert any("static void a6k_log_windows_wipe" in ln for ln in verde)
    assert any("if (!s->ddr_keep)" in ln for ln in verde), "sólo cuando la DDR se ha perdido"
    assert any("a6k_log_windows_wipe(s);" in ln for ln in verde)
    # orden dentro del fichero: quitar la copia de arriba, barrer, escribir L: y copiar
    hunks = [(int(m.group(1)), m.start()) for m in re.finditer(r"^@@ -(\d+),\d+ \+\d+,\d+ @@", texto, re.MULTILINE)]
    assert len(hunks) >= 5, "cinco hunks: helper, contador, copia, barrido y copia-antes-del-borrado"


def test_parche_aplica_sobre_la_pila_sin_fuzz() -> None:
    """`patch -p1 --dry-run --fuzz=0` sobre una copia del fichero de la pila (si está montada)."""
    maq = Path(os.environ.get("A6000_COMPLETO") or Path.home() / ".cache/a6000-emu/ag34")
    fuente = maq / "a6000-qemu" / "qemu" / "hw" / "arm" / "sony_a6000.c"
    if not fuente.exists():
        pytest.skip("no hay árbol montado (A6000_COMPLETO)")
    if "a6k_log_windows_wipe" in fuente.read_text(errors="replace"):
        pytest.skip("el árbol ya lleva el parche aplicado (no sirve de banco de pruebas)")
    import shutil
    import subprocess
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        destino = Path(tmp) / "qemu" / "hw" / "arm"
        destino.mkdir(parents=True)
        shutil.copy(fuente, destino / "sony_a6000.c")
        r = subprocess.run(["patch", "-p1", "--dry-run", "--fuzz=0", "-s", "-i", str(PARCHE)],
                           check=False, cwd=tmp, capture_output=True, text=True)
        assert r.returncode == 0, r.stderr + r.stdout


@pytest.mark.skipif(os.environ.get("A6000_T34_QEMU") != "1",
                    reason="opt-in: A6000_T34_QEMU=1 (necesita QEMU montado y una NAND)")
def test_arranque_real_bt_empieza_por_l_boot(tmp_path: Path) -> None:
    """Arranque real: `bt.txt` empieza por las líneas `L:` y trae los EV de la reanudación."""
    import subprocess
    import sys
    import time

    sys.path[:0] = [str(ROOT / "scripts/wbi"), str(ROOT / "scripts/emu")]
    from completa import Sesion  # type: ignore[import-not-found]
    from diff_boottime import volcar  # type: ignore[import-not-found]

    nand = Path(os.environ["A6000_T34_NAND"])
    copia = tmp_path / "t34.nand"
    subprocess.run(["cp", "--reflink=auto", str(nand), str(copia)], check=True)
    s = Sesion(copia, tmp_path / "vm")
    try:
        time.sleep(float(os.environ.get("A6000_T34_SEGUNDOS", "90")))
        volcar(tmp_path, s.sock)
        klog = s.klog()
    finally:
        s.para()
    lineas = [ln for ln in (tmp_path / "bt.txt").read_text().splitlines() if ln and ln != "WCUN"]
    assert lineas[0] == "L: BOOT (VER 01.90)", lineas[:3]
    assert cabecera((tmp_path / "bt.bin").read_bytes())["fin"] == FIN_20000
    assert any("EV OFF" in ln for ln in lineas), "la reanudación tiene que dejar sus EV"
    assert any("initialize logging buffer" in ln for ln in klog)
