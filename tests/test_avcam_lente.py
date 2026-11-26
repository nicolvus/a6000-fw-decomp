"""G22-LENTE: la espera de `CAM_INFO2` de av-cam y la inyección opt-in del puente (`AVCAM_LENTE=1`).

Estático (bytes de `av-cam.bin`, sin ejecutar nada) + la primitiva `senal_flg` con una VM falsa. No necesita QEMU.
"""
from __future__ import annotations

import struct
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/gui/avcam"))

BASE = 0x43541000          # base de carga del blob (liro.ko)
ESPERA = 0x436E2CF8        # espera de CAM_INFO2
SET_FLG = 0x436E2C3C       # set_flg(0x17, 0x1000)
DESCRIPTORES = 0x4401CA4A  # tabla {u16 id, u16 size, u16 extra} de la montura (entrada k = id k)


def _blob() -> bytes:
    p = ROOT / "analysis/rea-independent/input/av-cam.bin"
    if not p.exists():
        pytest.skip("falta av-cam.bin (no versionado)")
    return p.read_bytes()


def _bytes(direccion: int, n: int) -> bytes:
    b = _blob()
    return b[direccion - BASE:direccion - BASE + n]


# --- estático: lo que av-cam espera -------------------------------------------------------------

def test_la_espera_de_cam_info2_pide_el_evento_0x17_con_el_patron_0x1000() -> None:
    """`0x436e2d84…`: `movs r0,#0x17` / `mov.w r1,#0x1000` / `movs r2,#1` antes del `bl <ops+0xa4>`
    (la llamada de 5 argumentos con `&flg` y tiempo límite, forma de `twai_flg`). VERIFICADO por bytes."""
    assert _bytes(0x436E2D80, 8) == bytes.fromhex("4ff4805117200122")   # r1=0x1000, r0=0x17, r2=1
    # el tiempo límite es el byte 0x43f92847 (sembrado con `[[0x440210c4]+0xf]`, 9 si es 0)
    assert _bytes(0x436E2D0E, 4) == bytes.fromhex("3c4d7d44")   # ldr r5,[pc]; add r5,pc → 0x43f92870
    assert _bytes(0x436E2D12, 4) == bytes.fromhex("2b78012b")   # ldrb r3,[r5]; cmp r3,#1


def test_quien_enciende_la_bandera_es_set_flg_en_0x436e2c3c() -> None:
    """`0x436e2c3c`: `movs r0,#0x17; mov.w r1,#0x1000; bl …` = `set_flg(0x17, 0x1000)`, medido en la VM
    (con `AVCAM_LENTE=1` la espera deja de agotar el plazo). Es el único sitio que enciende ese bit."""
    assert _bytes(SET_FLG, 10) == bytes.fromhex("17204ff480517ef6b1f8")


def test_el_id_de_mando_0x17_es_otra_cosa_lens_err() -> None:
    """No confundir el OBJETO DE EVENTO 0x17 con el ID DE MANDO 0x17: la tabla de descriptores de la montura da
    `{id 0x17, size 0, extra 3}` (av-cam no lo envía nunca) y una trama recibida con ID 0x17 entra por
    `0x436e2a50` y registra `[BL ERR]LENS ERR` (`0x436e2c34: cmp r3,#0x17`)."""
    b = _blob()
    assert struct.unpack_from("<HHH", b, DESCRIPTORES - BASE + 6 * 0x17) == (0x17, 0, 3)   # mando 0x17
    assert struct.unpack_from("<HHH", b, DESCRIPTORES - BASE + 6 * 0x08) == (0x08, 0x09, 0xCA)   # ATTACH_INFO2
    assert struct.unpack_from("<HHH", b, DESCRIPTORES - BASE + 6 * 0x0A) == (0x0A, 0x11, 0x11)   # CS_CREDIT
    assert _bytes(0x436E2C34, 4) == bytes.fromhex("172b7ff4")                                   # cmp r3,#0x17; bne.w


# --- la primitiva de inyección (sin QEMU) --------------------------------------------------------

def _vm_falsa():
    L = pytest.importorskip("liro_vm")
    mem: dict[int, int] = {}
    vm = SimpleNamespace(flgs={}, tasks={}, mem=mem,
                         wr=lambda a, v, n=4: mem.__setitem__(a, v & ((1 << 8 * n) - 1)),
                         rd=lambda a, n=4: mem.get(a, 0))
    t = L.Task(tid=7, name="tskprueba", entry=0, pri=1)
    t.estado, t.espera = "espera", ("flg", 0x17, 0x1000, 1, 0x80001000)
    vm.tasks[7] = t
    return L, vm, t


def test_senal_flg_despierta_la_espera_del_patron_y_escribe_el_valor() -> None:
    L, vm, t = _vm_falsa()
    L.senal_flg(vm, 0x17, 0x0010)          # patrón que no casa: la tarea sigue esperando
    assert t.estado == "espera" and vm.flgs[0x17] == 0x0010
    L.senal_flg(vm, 0x17, 0x1000)          # el patrón de CAM_INFO2: despierta y devuelve el valor del objeto
    assert t.estado == "lista" and t.ret == 0
    assert vm.rd(0x80001000) == 0x1010
    assert vm.flgs[0x17] == 0x1010         # modo 1 = TWF_ORW sin TWF_CLR: no se borra


def test_senal_flg_respeta_twf_clr() -> None:
    L, vm, t = _vm_falsa()
    t.espera = ("flg", 0x17, 0x1000, 1 | 4, 0x80001000)
    L.senal_flg(vm, 0x17, 0x1000)
    assert vm.flgs[0x17] == 0 and t.estado == "lista"


# --- la variable de entorno: apagada por omisión ------------------------------------------------

def test_la_inyeccion_esta_apagada_por_omision(monkeypatch: pytest.MonkeyPatch) -> None:
    P = pytest.importorskip("puente")
    notas: list[dict] = []

    class _Falso:
        vm = SimpleNamespace(uc=SimpleNamespace(mem_read=lambda a, n: P.LENTE_BYTES))
        _anota = lambda self, **kw: notas.append(kw)   # noqa: E731

    monkeypatch.delenv("AVCAM_LENTE", raising=False)
    assert P.Puente._lente_activa(_Falso()) is False and notas == []
    monkeypatch.setenv("AVCAM_LENTE", "1")
    assert P.Puente._lente_activa(_Falso()) is True and notas[-1]["lente"] == "activa"


def test_la_inyeccion_no_se_activa_si_los_bytes_no_cuadran(monkeypatch: pytest.MonkeyPatch) -> None:
    P = pytest.importorskip("puente")
    notas: list[dict] = []

    class _Falso:
        vm = SimpleNamespace(uc=SimpleNamespace(mem_read=lambda a, n: b"\x00" * n))
        _anota = lambda self, **kw: notas.append(kw)   # noqa: E731

    monkeypatch.setenv("AVCAM_LENTE", "1")
    assert P.Puente._lente_activa(_Falso()) is False
    assert notas and notas[0]["lente"] == "bytes-inesperados"
