"""Tema 55 — de dónde salen los 94,5 ms de `entry_resume` y dónde se queda el cuadre con la cámara.

Comprueba, sobre ficheros del repo y **sin QEMU**:

  1. `entry_resume` (`0x43541078`) es un **stub** de 4 instrucciones que sólo registra y despacha la lista de
     callbacks de reanudación (`0x4356082c`): los ~80 ms de más del arnés no caben en su código;
  2. la cámara tarda **13,0-13,2 ms** entre `entry_resume` y `liro resume complete` con las tres WBIs
     (4.11 su sello, 4.19 y 4.20 del PC), y `liro thread_resume` 8,6 ms: el arnés tarda 77-79 ms y 90-112 ms;
  3. los dos parches nuevos (`155` sonda, `156` cadencia del micro) son **solo lectura / opt-in** y no cambian
     el defecto: sin variable de entorno no existe ni el temporizador ni el cambio de cadencia.

Los números del emulador que cita el informe salen de `$A6000_COMPLETO/t55/*` (fuera del repo); aquí sólo se
fija lo que se puede recalcular desde los volcados versionados. Informe: `reports/emu-wbi-100/tema-55-despacho.md`.
"""
from __future__ import annotations

import importlib.util
import struct
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
AV_CAM = ROOT / "analysis/rea-independent/input/av-cam.bin"
KL_411 = ROOT / "analysis/camera-dumps/20261128-411-bis/kl-encendio.txt"
BT_411 = ROOT / "analysis/camera-dumps/20261128-411-bis/bt-encendio.bin"
KL_419 = ROOT / "analysis/camera-dumps/20261130-419-reflash/lectura/0001-203730/kl.txt"
KL_420 = ROOT / "analysis/camera-dumps/20261130-420-instalacion/lectura/0001-211628/kl.txt"
PARCHE_155 = ROOT / "scripts/emu/maquina/experimental/155-sonda-entry-resume.patch"
PARCHE_156 = ROOT / "scripts/emu/maquina/experimental/156-micro-cadencia.patch"

BASE = 0x43541000            # base del carril de av-cam (liro .bss+0x2c), VA = PA − 0x40000000
ENTRY_RESUME = 0x43541078
CUERPO = 0x43A3A98C          # destino del `blx` de entry_resume (Thumb)
NOTIFICA = 0x4356082C        # corre la lista de callbacks de reanudación


def _faltan(*rutas: Path) -> None:
    if not all(r.exists() for r in rutas):
        pytest.skip("faltan volcados del tema 55 (árbol sin firmware/capturas)")


def _extrae_hitos():
    """Carga `analysis/emu-wbi-100/tema-53/extrae_hitos.py` por ruta: es la única implementación del anillo."""
    ruta = ROOT / "analysis/emu-wbi-100/tema-53/extrae_hitos.py"
    spec = importlib.util.spec_from_file_location("extrae_hitos55", ruta)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# ------------------------------------------------------------------ 1. entry_resume, en bytes
def test_entry_resume_es_un_stub_que_solo_despacha_la_lista_de_callbacks() -> None:
    """`0x43541078`: push / blx 0x43a3a98c / pop / bx lr — el código propio no puede costar 80 ms."""
    _faltan(AV_CAM)
    d = AV_CAM.read_bytes()
    assert d[:4] == b"\x0a\x00\x00\xea" and d[4:8] == b"ORIL"
    assert d[ENTRY_RESUME - BASE:ENTRY_RESUME - BASE + 16].hex() == (
        "f05f2de942e613faf05fbde81eff2fe1")
    (w,) = struct.unpack_from("<I", d, ENTRY_RESUME + 4 - BASE)      # `blx <inm>`
    assert (w >> 28) == 0xF and ((w >> 25) & 7) == 5                  # ARM BLX immediate
    destino = ((ENTRY_RESUME + 4 + 8) & ~3) + ((w & 0xFFFFFF) << 2) + (((w >> 24) & 1) << 1)
    assert destino == CUERPO
    # el cuerpo es Thumb y empieza registrando los dos eventos de la reanudación (ids 4/0x106 y 0x14/0x11a)
    assert d[CUERPO - BASE:CUERPO - BASE + 8].hex() == "04204ff4837110b5"


def test_el_cuerpo_llama_a_la_lista_de_callbacks_y_no_a_un_bucle_propio() -> None:
    """Los dos `bl` de 0x43a3a98c son los mismos servicios que usa `entry_main`: no hay bucle ni espera."""
    _faltan(AV_CAM)
    d = AV_CAM.read_bytes()
    cuerpo = d[CUERPO - BASE: CUERPO - BASE + 32]

    def thumb_bl(off: int) -> int:
        hw1, hw2 = struct.unpack_from("<HH", cuerpo, off)
        assert (hw1 & 0xF800) == 0xF000 and (hw2 & 0xD000) == 0xD000
        s = (hw1 >> 10) & 1
        i1 = 0 if (((hw2 >> 13) & 1) ^ s) else 1        # I1 = NOT(J1 XOR S)
        i2 = 0 if (((hw2 >> 11) & 1) ^ s) else 1        # I2 = NOT(J2 XOR S)
        imm = ((s << 24) | (i1 << 23) | (i2 << 22) |
               ((hw1 & 0x3FF) << 12) | ((hw2 & 0x7FF) << 1))
        if s:
            imm -= 1 << 25
        return CUERPO + off + 4 + imm

    # 0x43a3a994 y 0x43a3a998: los dos servicios de av-cam (registro de evento y despacho de la lista)
    assert thumb_bl(8) == 0x435605A8
    assert thumb_bl(12) == NOTIFICA


# ------------------------------------------------------------------ 2. la cámara: 13 ms, no 95
def _ms_entre(klog: Path, antes: str, despues: str) -> float:
    """Delta en ms entre las dos líneas del klog (marca `[ s.ssssss]` del propio invitado)."""
    marcas: dict[str, float] = {}
    for linea in klog.read_text(errors="replace").splitlines():
        if antes in linea and "antes" not in marcas:
            marcas["antes"] = float(linea.split("]")[0].strip("[ "))
        if despues in linea and "despues" not in marcas:
            marcas["despues"] = float(linea.split("]")[0].strip("[ "))
    assert len(marcas) == 2, f"{klog}: faltan las marcas ({marcas})"
    return (marcas["despues"] - marcas["antes"]) * 1000.0


@pytest.mark.parametrize("klog", [KL_411, KL_419, KL_420], ids=["4.11-sello", "4.19", "4.20"])
def test_la_camara_vuelve_de_entry_resume_en_13_ms_con_las_tres_wbi(klog: Path) -> None:
    _faltan(klog)
    ms = _ms_entre(klog, "entry_resume:43541078(1)", "liro resume complete")
    assert 12.5 <= ms <= 13.8, f"{klog.parent.name}: {ms:.3f} ms"


def test_la_camara_4_11_reanuda_el_hilo_en_8_6_ms_y_saca_el_lc_antes_de_act_all() -> None:
    """`liro thread_resume start/end` del anillo de la 4.11: 8,6 ms, y `LC start.` 926 ms antes de ACT_ALL."""
    _faltan(BT_411)
    X = _extrae_hitos()
    _hdr, regs = X.registros(BT_411)
    for ciclo in X.ciclos(regs):
        textos = [t for _t, t in ciclo]
        if not any("liro thread_resume start" in t for t in textos):
            continue
        ini = next(t for t, x in ciclo if "liro thread_resume start" in x)
        fin = next(t for t, x in ciclo if "liro thread_resume end" in x)
        assert 8.0 <= X.ms(fin) - X.ms(ini) <= 9.0
        hs = X.hitos(ciclo)
        assert hs["LC start"][0][0] < hs["ACT_ALL"][0][0]          # el LC entra en la reanudación
        assert not hs.get("add_off_factor") and not hs.get("SUS_ERROR")
        return
    raise AssertionError("el anillo de la 4.11 no trae `liro thread_resume`")


# ------------------------------------------------------------------ 3. los parches del tema
@pytest.mark.parametrize("parche", [PARCHE_155, PARCHE_156], ids=["155", "156"])
def test_los_parches_del_tema_55_tocan_solo_la_maquina_y_estan_fuera_de_orden(parche: Path) -> None:
    _faltan(parche)
    texto = parche.read_text()
    assert "qemu/hw/arm/sony_a6000.c" in texto and texto.count("+++") == 1
    assert "orden.txt" not in texto
    # el orden de la pila lo numera el integrador: un .patch suelto en maquina/ rompería montar.sh
    assert parche.parent.name == "experimental"


def test_el_parche_155_es_solo_lectura_y_opt_in() -> None:
    _faltan(PARCHE_155)
    texto = PARCHE_155.read_text()
    assert 'getenv("A6K_RESUME_INST")' in texto
    assert "cc->get_pc" in texto and "halted" in texto            # PC y estado de cada CPU
    assert "address_space_write" not in texto and "stl_le_phys" not in texto
    assert "qemu_set_irq(a6k_r55_orig[line], level)" in texto      # el GIC recibe el mismo flanco


def test_el_parche_156_no_cambia_la_cadencia_sin_variable() -> None:
    _faltan(PARCHE_156)
    texto = PARCHE_156.read_text()
    assert 'getenv("A6K_SUBMICRO_TICK_MS")' in texto
    assert "v = e ? MAX(1, atoi(e)) : 50;" in texto                # defecto idéntico al modelo actual
