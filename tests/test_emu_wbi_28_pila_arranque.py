"""EMU-WBI-100 tema 28 — la pila completa arranca, sella y reanuda.

Dos bloques de comprobaciones, todas sobre ficheros del repositorio (y, el último, sobre
un QEMU ya montado):

1. **Invariantes de la pila** (sin QEMU): el orden de `scripts/emu/maquina/orden.txt`
   respeta las dependencias de contexto que atan los parches (12→13→11, 121→122,
   119→126, 114→127) y cada `*.patch` está nombrado exactamente una vez.
2. **Dueño único de cada escritura** (sin QEMU): los 40 B del marco del sub-micro
   (`submicro_frames+0x38`) los escribe **sólo** `12-bateria-ib`; `13-termicos` sólo
   sustituye tres bytes de la *copia* (`out[0x3a..0x3b]`, `out[0x3e]`) y `11-submicro-vivo`
   no toca el marco; el volcado de estado del micro no duplica el de la batería.
3. **Regresión del defecto medido** (sin QEMU): `16-backup-modelo` lee la cookie del Backup
   (`+0x4` = `0xaaaaaaaa`, verificado en las tres capturas de la cámara) por **dirección
   física** con `rd32(pa + 4)`. La versión rota hacía `ld32(h + 4)` *después* de
   `punmap(b, ml)` — `h` ya estaba desmapeado y `ld32` lee una VA: el `a6kcopy` del stage 1
   moría con «section translation fault» y el arranque no pasaba de `stage 1 (loader)`
   (informe `reports/emu-wbi-100/tema-28-pila-arranque.md`, MEDIDO).
4. **Arranque real** (opt-in, necesita QEMU): con `A6000_T28_QEMU=1` y
   `A6000_T28_NAND=<NAND con la WBI 4.20 sellada en el PC>` arranca la pila montada
   (`A6000_COMPLETO`, por omisión `~/.cache/a6000-emu/ag28`), vuelca los dos anillos y
   exige `LD3: Load Image WBI1` en el log del modelo y `liro resume complete` +
   `Restarting tasks` en el klog del invitado, sin ninguna falta de traducción.
"""
from __future__ import annotations

import os
import re
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
MAQUINA = ROOT / "scripts/emu/maquina"
ORDEN = MAQUINA / "orden.txt"


def orden() -> list[str]:
    """Pasos de la pila, en el orden en que los aplica `montar.sh`."""
    return [ln.strip() for ln in ORDEN.read_text().splitlines()
            if ln.strip() and not ln.lstrip().startswith("#")]


def payload(nombre: str) -> list[str]:
    """Líneas `+`/`-` del parche (lo que de verdad escribe), sin cabeceras ni contexto."""
    return [ln for ln in (MAQUINA / nombre).read_text(errors="replace").splitlines()
            if ln[:1] in "+-" and not ln.startswith(("+++", "---"))]


# --- 1. orden de la pila ----------------------------------------------------

def test_orden_nombra_cada_parche_una_vez() -> None:
    pasos = orden()
    assert pasos[0] == "01-loader3-escalera-wbi.patch", "la máquina base va primero"
    disco = sorted(p.name for p in MAQUINA.glob("*.patch"))
    assert sorted(pasos) == disco, "todo *.patch del directorio, y sólo esos, en orden.txt"
    assert len(pasos) == len(set(pasos)), "sin pasos repetidos"
    # 112 no es un parche del árbol de QEMU (informe del tema 25 §3.1)
    assert "112-bloque-anadido-autorrelativo.patch" not in pasos


@pytest.mark.parametrize("antes, despues", [
    ("12-bateria-ib.patch", "13-termicos.patch"),        # 13 ancla en los campos que inserta 12
    ("13-termicos.patch", "11-submicro-vivo.patch"),     # 11 ancla tras los campos de 13/12
    ("121-anillo-boottime-etapa.patch", "122-gic-ldec-en-vuelo.patch"),
    ("119-estrictez.patch", "126-bloque-f2a.patch"),     # 126 usa a6k_traza/A6K_TRAMPA_*
    ("114-nand-fiel.patch", "127-nand-huecos.patch"),    # 127 añade campos del 114
])
def test_orden_respeta_dependencias(antes: str, despues: str) -> None:
    pasos = orden()
    assert pasos.index(antes) < pasos.index(despues)


def test_provision_va_al_final() -> None:
    """`16` toca `provision/` (a6kcopy y loader.sh), no `qemu/`: se aplica al final."""
    pasos = orden()
    assert pasos[-1] == "16-backup-modelo.patch"


# --- 2. dueño único de cada escritura --------------------------------------

def test_solo_12_escribe_los_40_bytes_del_marco() -> None:
    doce = "12-bateria-ib.patch"
    assert any("a6k_pack_npfw50_blk[40]" in ln for ln in payload(doce))
    assert any("a6k_submicro_pack_npfw50(s->submicro_frames)" in ln for ln in payload(doce))
    for otro in ("11-submicro-vivo.patch", "13-termicos.patch"):
        escrito = "\n".join(payload(otro))
        assert "a6k_pack_npfw50" not in escrito, f"{otro} no es dueño del marco"
        assert "submicro_frames + 0x38" not in escrito, f"{otro} no escribe el marco"
        assert "submicro_frames[0x" not in escrito, f"{otro} no escribe el marco"


def test_13_solo_sustituye_tres_bytes_de_la_copia() -> None:
    escrito = "\n".join(payload("13-termicos.patch"))
    offsets = set(re.findall(r"out\[0x([0-9a-f]{2})\]", escrito))
    assert offsets == {"3a", "3b", "3e"}, "el override térmico son 4 B del slot A (+0x3a..+0x3e)"
    # se aplica sobre la copia de la plantilla (`out`), nunca sobre la plantilla compartida
    assert "submicro_frames[0x" not in escrito


def test_11_no_duplica_el_volcado_de_estado() -> None:
    once = "\n".join(payload("11-submicro-vivo.patch"))
    # el acuse diferido (RTC y slot B) no lleva tabla de batería ni códigos térmicos
    for ajeno in ("pack_npfw50", "thermal", "0x3a", "0x3e"):
        assert ajeno not in once
    assert "rtc_ack_arm" in once and "a6k_ack_next" in once


# --- 3. regresión del defecto medido (a6kcopy) -----------------------------

def test_16_lee_la_cookie_por_direccion_fisica() -> None:
    escrito = "\n".join(payload("16-backup-modelo.patch"))
    assert "rd32(pa + 4) != 0xaaaaaaaau" in escrito, "la cookie se lee en dominio físico"
    assert "ld32(h + 4)" not in escrito, "h está desmapeado por punmap(b, ml): no se puede leer"
    # y la comprobación va después de punmap, así que `h` no puede usarse ahí
    lineas = (MAQUINA / "16-backup-modelo.patch").read_text().splitlines()
    i_punmap = next(i for i, ln in enumerate(lineas) if "punmap(b, ml)" in ln)
    for i, ln in enumerate(lineas[i_punmap:], i_punmap):
        assert not re.search(r"ld32\(h", ln), f"lectura de h tras punmap en la línea {i + 1}"


def test_cookie_documentada_en_las_capturas() -> None:
    """`+0x4` = 0xaaaaaaaa en las tres capturas de Backup de la cámara (VERIFICADO EN BYTES)."""
    capturas = [ROOT / "analysis/camera-dumps/20261020-first/backup_mem.bin",
                ROOT / "analysis/camera-dumps/20261020-174955/backup_flash.bin",
                ROOT / "analysis/camera-dumps/updater-20261020-175427/backup.bin"]
    for cap in capturas:
        if not cap.is_file():
            pytest.skip(f"falta la captura {cap}")
        cab = cap.read_bytes()[:0x30]
        assert cab[0xc:0xe] == b"BK", "magic del Backup"
        assert cab[4:8] == b"\xaa\xaa\xaa\xaa", "cookie que valida backupfile_init"


def test_a6kcopy_no_usa_punteros_desmapeados() -> None:
    """Regla general que rompió el arranque: `ld32` lee una VA y sólo vale con el mapa vivo."""
    ref = ROOT / "references/external/a6k-emulator/a6000-qemu"
    src = ref / "provision/a6kcopy.c"
    if not src.is_file():
        pytest.skip("falta references/external/a6k-emulator")
    texto = src.read_text(errors="replace")
    assert "static u32 ld32(const unsigned char *p)" in texto, "ld32 lee memoria, no /dev/mem"
    print("a6kcopy.c de la referencia presente; el parche se comprueba en test_16_*")


# --- 4. arranque real (opt-in: necesita QEMU y una NAND) -------------------

@pytest.mark.skipif(os.environ.get("A6000_T28_QEMU") != "1",
                    reason="opt-in: A6000_T28_QEMU=1 (necesita QEMU montado y una NAND)")
def test_arranque_reanuda(tmp_path: Path) -> None:
    maq = Path(os.environ.get("A6000_COMPLETO") or Path.home() / ".cache/a6000-emu/ag28")
    e = maq / "a6000-qemu"
    nand = Path(os.environ["A6000_T28_NAND"])
    sys.path[:0] = [str(ROOT / "scripts/wbi")]
    from diff_boottime import volcar  # type: ignore[import-not-found]

    copia = tmp_path / "t28.nand"
    subprocess.run(["cp", "--reflink=auto", str(nand), str(copia)], check=True)
    sock, qmp = tmp_path / "mon.sock", tmp_path / "qmp.sock"
    env = os.environ | {"A6K_NAND": str(copia.resolve()), "A6K_AUDIO": "none"}
    log = (tmp_path / "qemu.log").open("wb")
    p = subprocess.Popen(["./run.sh", "-display", "none", "-monitor", f"unix:{sock},server,nowait",
                          "-qmp", f"unix:{qmp},server,nowait"], cwd=e, env=env, stdout=log,
                         stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
    for _ in range(300):
        if sock.exists() or p.poll() is not None:
            break
        time.sleep(0.1)
    try:
        time.sleep(int(os.environ.get("A6000_T28_SEGUNDOS", "150")))
        assert p.poll() is None, "QEMU murió durante el arranque"
        volcar(tmp_path, sock)
    finally:
        s = socket.socket(socket.AF_UNIX)
        try:
            s.settimeout(10)
            s.connect(str(sock))
            s.sendall(b"quit\n")
        except OSError:
            pass
        finally:
            s.close()
        try:
            p.wait(20)
        except subprocess.TimeoutExpired:
            p.kill()
            p.wait()
        log.close()

    texto = (tmp_path / "qemu.log").read_text(errors="replace")
    assert "LD3: Load Image WBI1" in texto, "el Loader3 no cargó la WBI"
    assert "a6k-loader: FAILED" not in texto, "el loader se rindió"
    assert "section translation fault" not in texto and "[register dump]" not in texto, \
        "falta de traducción en el stage 1 (a6kcopy)"
    klog = "\n".join((tmp_path / "klog.txt").read_text(errors="replace").splitlines())
    assert "liro resume complete" in klog, "la reanudación de la WBI no terminó"
    assert "Restarting tasks" in klog, "el kernel no reanudó las tareas"
