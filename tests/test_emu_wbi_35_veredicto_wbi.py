"""Criterio 3 del tema 35: el veredicto de `audita_wbi.py` no deja diferencias sueltas ni casillas sin calcular.

Solo lectura de ficheros del PC: no arranca QEMU ni toca la cámara. Las pruebas de lógica usan una auditoría
simulada; la última contrasta la foto del GIC con los bytes del volcado real y se omite si la captura no está.
"""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "scripts/wbi"))
import audita_wbi as A  # type: ignore[import-not-found]

# Esta batería prueba el diff §3 del informe `tema-35-veredicto-wbi.md` (foto del GIC y entradas del registro). Hasta
# que el orquestador lo integre en `audita_wbi.py`, se omite en vez de teñir de rojo la suite del repo.
INTEGRADO = hasattr(A, "gic")
pytestmark = pytest.mark.skipif(not INTEGRADO, reason="requiere el diff del tema 35 sobre audita_wbi.py")

CTX_416 = A._CAM | {"ACTLR": 0, "PRRR": 0xFF0A81A8, "TTBR0": 0x8DB3006A, "TTBR1": 0x8003406A}


def _registro(*lineas: bytes) -> bytes:
    return b"\n".join(lineas) + b"\n"


BT_ARRANCA = _registro(b"WCUN", b"L: Boot (VER 01.90)", b"L: Kernel Jump[MODE#11 NR_RES#0]",
                       b"1:   83 E  Lc Layer")


def _auditoria(ctx: dict | None = None, gic: dict | None = None) -> dict:
    """Informe mínimo con la forma que consumen `fallos()` y `compara_verificacion()`."""
    return {"firma": "WBI1", "stat_vector": 4, "loader3_errores": [], "estado_fabrica": True,
            "sesion_fotografiada": {"ok": True}, "toc_usr_en_ram": ["0x1"],
            "contexto_cpu": ctx or {n: hex(v) for n, v in A._CAM.items()},
            "gic": gic or {"enable[5]": "0xe0000403", "ldec_nandc": "LDEC/171=off NANDC/172=off"},
            "kernel": {"paginas": 1, "iguales": 1, "distintas": 0}, "modulos": {}, "ficheros": {},
            "tareas": 1, "procesos": [], "hilos": [], "ram": {0x80000000: "aaa"},
            "modulos_datos": {"upm": {"resultado": "leído"}},
            "liro": {k: {"sha256": k, "_datos": b"\0"} for k in ("ft_backup", "cp_backup")}}


def _capturas(tmp: Path, version: str) -> dict:
    (tmp / "bt").write_bytes(BT_ARRANCA)
    (tmp / "kl").write_bytes(_registro(b"[    0.000000] WARMBOOT"))
    return {"paquete": "paquete", "volcado": None, "boottime": str(tmp / "bt"), "klog": str(tmp / "kl"),
            "esperado": {"arranca": True, "cadena_418": False, "modo": "MODE#11"}, "nota": version}


def test_el_defecto_de_contexto_del_4_16_es_una_sola_entrada():
    """ACTLR=0, PRRR con NOSn y TTBRn con NOS son el mismo defecto de sellado: una entrada, cuatro diferencias."""
    fallos = A.fallos_cpu(CTX_416)
    assert len(fallos) == 4
    f = A.fila("4.16", "estático", fallos, A.ESPERADAS)
    assert f["estado"] == "ESPERADA" and f["no_explicadas"] == [] and len(f["explicadas"]) == 4


def test_el_gic_se_compara_por_la_palabra_de_habilitacion_y_se_explica():
    cam = _auditoria()
    emu = _auditoria(gic={"enable[5]": "0xe0001c03", "ldec_nandc": "LDEC/171=on NANDC/172=on"})
    difs = A.compara_verificacion(cam, emu)["gic"]
    assert len(difs) == 1 and "enable[5]: emulador 0xe0001c03" in difs[0] and "171=on" in difs[0]
    f = A.fila("4.20", "GIC (enable[5])", difs, A.ESPERADAS)
    assert f["estado"] == "ESPERADA" and "tema 22" in f["explicadas"][0]
    # Dos sellados con la misma máscara no generan casilla: la foto del GIC es de la cámara.
    assert A.compara_verificacion(cam, _auditoria())["gic"] == []


def test_la_contraparte_defectuosa_del_4_11_queda_marcada_y_no_arrastra_casillas(tmp_path, monkeypatch):
    """La única contraparte del 4.11 del árbol es el sellado del 29-11 (ACTLR=0): se explica lo explicable y el ACTLR
    se queda en rojo, porque es la palabra que la hace inservible (y su recaptura es el pendiente)."""
    monkeypatch.setattr(A, "CAPTURAS", {"4.11": _capturas(tmp_path, "4.11")})
    monkeypatch.setattr(A, "ROOT", tmp_path)
    (tmp_path / "emu" / "4.11").mkdir(parents=True)
    (tmp_path / "emu" / "4.11" / "wbi.bin").write_bytes(b"WBI1")
    roto = _auditoria(ctx={n: hex(v) for n, v in CTX_416.items()})

    def otra(paquete: Path, volcado: Path | None):
        return _auditoria() if volcado is None else roto

    informe = A.verificacion(emulador=tmp_path / "emu", audita_=otra)
    estados = {f["comprobacion"]: f["estado"] for f in informe["filas"]}
    assert estados["estático (emulador)"] == "ESPERADA" and estados["contexto de CPU"] == "DIF"
    assert informe["no_explicadas"] == 1 and "ACTLR" in informe["pendientes"][0]
    # El mismo defecto en una contraparte del 4.20 tampoco se explica: la entrada es de la contraparte del 4.11.
    assert A.explica("4.20", "estático (emulador)",
                     "contexto de CPU: ACTLR 0x0 sin SMP|FW (cámara 0x6041)", A.ESPERADAS) is None


def test_un_paquete_bis_no_esconde_las_capturas_de_la_camara(tmp_path, monkeypatch):
    """El 4.13 no trae WBI1 (inicia BIS) y aun así su boottime y su klog de cámara se comprueban."""
    monkeypatch.setattr(A, "CAPTURAS", {"4.13": _capturas(tmp_path, "4.13")})
    monkeypatch.setattr(A, "ROOT", tmp_path)

    def bis(*_):
        raise ValueError("la cabecera invl inicia BIS, para auditar la captura usa --volcado con una WBI1 sellada")

    estados = {f["comprobacion"]: f["estado"] for f in A.verificacion(emulador=None, audita_=bis)["filas"]}
    assert estados["estático"] == "SIN-WBI1"
    assert estados["boottime (cámara)"] == "OK" and estados["klog (cámara)"] == "OK"
    assert estados["emulador"] == "SIN-CONTRAPARTE"


def test_el_respaldo_de_av_cam_que_restaura_liro_es_estado_de_la_sesion():
    f = A.fila("4.11", "respaldo LIRO", ["cp_backup: 2070 B distintos"], A.ESPERADAS)
    assert f["estado"] == "ESPERADA" and "sesión" in f["explicadas"][0]
    assert A.fila("4.11", "respaldo LIRO", ["ft_backup: 4 B distintos"], A.ESPERADAS)["estado"] == "DIF"


VOLCADO = ROOT / "analysis/camera-dumps/20261128-411-wbi1"


@pytest.mark.skipif(not (VOLCADO / "part00.bin").is_file(), reason="falta el volcado de la WBI 4.11 de la cámara")
def test_la_foto_del_gic_de_la_camara_lleva_ldec_y_nandc_enmascarados(tmp_path):
    from snapram import Ram  # type: ignore[import-not-found]

    (tmp_path / "wbi").write_bytes(b"".join(p.read_bytes() for p in sorted(VOLCADO.glob("part*.bin"))))
    foto = A.gic(Ram(tmp_path / "wbi"))
    assert foto == {"enable[5]": "0xe0000403", "ldec_nandc": "LDEC/171=off NANDC/172=off"}
