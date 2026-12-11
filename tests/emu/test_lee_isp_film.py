"""Tramo C — `lee_isp_film.py`: desempaquetado 21 bits, bancos del ISP, congelado del copiador y comparación.

Lo barato va sin QEMU: la partición de los 405 nodos en los 8 bancos por paridad de `(j, a, b)` (G90 §C), el
desempaquetado de las 405 palabras de 21 bits (ida y vuelta con `cube_a6000.empaqueta_hw` y cruce con
`avcam_dinamico.empaqueta_21`), la lectura del búfer en el punto de escritura con una sesión de mentira (congelar
`0x43b67a68`, sacar el puntero de `[R1+4]`, volcar los `0x654` B y descongelar) y **que la comparación falla cuando
debe**, con el diagnóstico de la diferencia.

La medida real contra el emulador arranca QEMU y va opt-in: `A6000_ISP_FILM=1`, con el motor en
`$A6000_COMPLETO`, el paquete del CFW (`A6000_ISP_FILM_PAQUETE`, por omisión el de Film+OF) y una NAND de partida
(`A6000_ISP_FILM_NAND`; por omisión la sellada del repo).  Se mide un look propio, el primero `of_*` y el Off.
"""
from __future__ import annotations

import hashlib
import os
import struct
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(RAIZ / "scripts"), str(RAIZ / "scripts/emu"), str(RAIZ / "scripts/emu_pruebas"),
                str(RAIZ / "scripts/lut"), str(RAIZ / "scripts/gui")]

import avcam_dinamico as D
import cube_a6000 as C
import film_userland as FU
import lee_isp_film as L
import numpy as np

NPZ = RAIZ / "analysis/lut/g97/looks.npz"
PERM = L.permutacion_de_la_imagen()
BANCOS = (75, 60, 60, 48, 50, 40, 40, 32)


def _tabla(look: str = "kodak_ektachrome_100", npz: Path = NPZ) -> tuple[bytes, np.ndarray]:
    """(los `0x654` B del modelo para ese look, la tabla q de 405×3)."""
    z = np.load(npz)
    q = z["q"][[str(i) for i in z["ids"]].index(look)]
    return C.empaqueta_hw(q, C.BIN.read_bytes()), q


# --------------------------------------------------------------------------- geometría de los bancos

def test_los_ocho_bancos_son_los_del_escritor():
    """`0x43b67918` escribe `0x12c, 0xf0, 0xf0, 0xc0, 0xc8, 0xa0, 0xa0, 0x80` B: 1620 B = 0x654 = 405 palabras."""
    assert [n for _, n in L.BANCOS] == [0x12C, 0xF0, 0xF0, 0xC0, 0xC8, 0xA0, 0xA0, 0x80]
    assert sum(n for _, n in L.BANCOS) == L.TAM == 0x654 == 4 * L.N_NODOS
    assert [o for o, _ in L.BANCOS] == [0x17000, 0x17200, 0x17300, 0x17400, 0x17500, 0x17600, 0x17700, 0x17800]
    assert [n // 4 for _, n in L.BANCOS] == list(BANCOS)


def test_la_permutacion_reparte_los_nodos_por_paridad_en_orden_000_111():
    """Cada banco se lleva los nodos con una paridad de `(j%2, a%2, b%2)` y los ocho en el orden 000…111 (G90)."""
    por_banco = L.nodos_por_banco(PERM)
    assert [len(b) for b in por_banco] == list(BANCOS)
    orden = [(j, a, b) for j in (0, 1) for a in (0, 1) for b in (0, 1)]
    for banco, par in zip(por_banco, orden):
        assert {L.paridad(i) for i in banco} == {par}
    assert sum(len(b) for b in por_banco) == L.N_NODOS
    assert sorted(i for b in por_banco for i in b) == list(range(L.N_NODOS))


def test_ida_y_vuelta_entre_los_654_bytes_y_las_405_palabras():
    """`palabras_21` es la inversa de `empaqueta_palabras`, y las dos respetan la permutación de `0x43BEF2AC`."""
    hw, q = _tabla()
    palabras = L.palabras_21(hw, PERM)
    assert len(palabras) == 405
    assert [tuple(int(c) & 0x7F for c in q[i]) for i in range(405)] == palabras      # mismas componentes, 7 bits
    assert L.empaqueta_palabras(palabras, PERM) == hw
    assert [len(b) for b in L.bancos_de(hw)] == [n for _, n in L.BANCOS]
    assert L.de_bancos(L.bancos_de(hw)) == hw


def test_el_desempaquetado_a_21_bits_coincide_con_el_modelo_del_cfw():
    """`_b21(palabras)` = `avcam_dinamico.empaqueta_21(empaqueta_hw(q))` (lo que lleva la ranura 0 del blob)."""
    hw, _ = _tabla()
    mio = L._b21(L.palabras_21(hw, PERM))
    ajeno = D.empaqueta_21(hw, PERM)
    assert len(mio) == len(ajeno) == 1064 == FU.TAM_TABLA
    assert mio == ajeno
    assert mio == FU.blob_esperado(1, NPZ)[16:16 + 1064]          # y es la tabla del blob del look 1
    # ida y vuelta por el desempaquetador del modelo
    assert L.palabras_21(D.desempaqueta_21(ajeno, PERM), PERM) == L.palabras_21(hw, PERM)


def test_el_signo_de_los_deltas_es_complemento_a_dos_de_7_bits():
    assert L.signo(0) == 0 and L.signo(63) == 63 and L.signo(0x40) == -64 and L.signo(0x7F) == -1
    hw, q = _tabla()
    palabras = L.palabras_21(hw, PERM)
    assert [list(map(L.signo, w)) for w in palabras] == [list(map(int, q[i])) for i in range(405)]


# --------------------------------------------------------------------------- la comparación (y sus fallos)

def test_la_comparacion_acierta_cuando_son_iguales_y_falla_cuando_debe():
    hw, _ = _tabla()
    assert L.compara(hw, hw)["igual"] and L.compara(hw, hw)["diagnostico"] == []
    roto = bytearray(hw)
    roto[0x10] ^= 0x01
    r = L.compara(bytes(roto), hw)
    assert not r["igual"] and r["n_bytes_distintos"] == 1 and r["primeros_distintos"] == ["0x010"]


def test_el_diagnostico_nombra_el_orden_de_bancos():
    """Si el invitado diera los 8 bancos en otro orden, se dice cuál: «el banco k de la fuente es el … del modelo»."""
    hw, _ = _tabla()
    b = L.bancos_de(hw)
    trocados = L.de_bancos([b[0]] + [b[2], b[1]] + list(b[3:]))        # dos bancos del mismo tamaño (0xf0)
    d = {x["diferencia"]: x for x in L.diagnostico(trocados, hw)}
    assert d["orden de bancos"]["aplica"] and d["orden de bancos"]["detalle"].startswith("el banco k")
    assert "[0, 2, 1, 3, 4, 5, 6, 7]" in d["orden de bancos"]["detalle"]
    assert not L.compara(trocados, hw)["igual"]
    otro_reparto = b[1] + b[0] + b"".join(b[2:])                       # cambia hasta el tamaño de los bancos
    d = {x["diferencia"]: x for x in L.diagnostico(otro_reparto, hw)}
    assert d["orden de bancos"]["aplica"] and d["orden de bancos"]["detalle"].startswith("las 405 palabras")


def test_el_diagnostico_nombra_el_signo_la_escala_el_endianness_y_los_bits():
    """Las cuatro diferencias que de verdad podrían aparecer entre el invitado y el modelo del anfitrión."""
    hw, _ = _tabla()

    def campos(f):
        return [f(w) for w in L._campos(hw)]

    mag_signo = campos(lambda w: tuple(0x40 | ((128 - c) & 0x3F) if c & 0x40 else c for c in w))
    d = {x["diferencia"]: x for x in L.diagnostico(L._de_campos(mag_signo), hw)}
    assert d["signo (magnitud y signo)"]["aplica"]

    doble = campos(lambda w: tuple((c * 2) & 0x7F for c in w))
    d = {x["diferencia"]: x for x in L.diagnostico(L._de_campos(doble), hw)}
    assert d["escala"]["aplica"]

    comp = campos(lambda w: (w[2], w[1], w[0]))
    d = {x["diferencia"]: x for x in L.diagnostico(L._de_campos(comp), hw)}
    assert d["orden de componentes en la palabra"]["aplica"]

    endian = b"".join(hw[4 * i:4 * i + 4][::-1] for i in range(L.TAM // 4))
    d = {x["diferencia"]: x for x in L.diagnostico(endian, hw)}
    assert d["extremo de la palabra (endianness)"]["aplica"]

    ocho = bytearray(hw)
    for i in range(0, L.TAM, 4):
        ocho[i + 3] = 0x5A                                    # byte alto «de más» (una tabla de 8 bits por canal)
    d = {x["diferencia"]: x for x in L.diagnostico(bytes(ocho), hw)}
    assert d["7 bits frente a 8"]["aplica"] and d["7 bits frente a 8"]["detalle"].endswith("distinto de 0")


def test_el_diagnostico_ve_un_bufer_de_otro_tamano():
    d = L.diagnostico(b"\x00" * 4, b"\x00" * L.TAM)
    assert d[0]["diferencia"] == "tamaño" and d[0]["aplica"]


# --------------------------------------------------------------------------- congelar el copiador (sesión falsa)

class Falsa:
    """Sesión de mentira: memoria física por regiones y un `info registers` con una CPU clavada en el copiador."""

    def __init__(self, regiones: dict[int, bytes], regs: dict[int, dict[str, int]]) -> None:
        self.regiones = dict(regiones)
        self.regs = dict(regs)                     # cpu → {registro: valor}
        self.ordenes: list[str] = []

    def memoria(self, pa: int, n: int) -> bytes:
        out = bytearray(n)
        for base, datos in self.regiones.items():
            for i in range(max(pa, base), min(pa + n, base + len(datos))):
                out[i - pa] = datos[i - base]
        return bytes(out)

    def tecla(self, k: str, ms: int = 300) -> None:
        self.ordenes.append(f"tecla {k} {ms}")

    def hmp(self, orden: str) -> str:
        self.ordenes.append(orden)
        if orden.startswith("qom-set"):
            pa, hexa = orden.split()[-1].split("=")
            self.regiones[int(pa, 16)] = bytes.fromhex(hexa)
            return ""
        if orden == "info registers":
            return "".join(f"CPU#{n}\n" + " ".join(f"{r}={v:08x}" for r, v in sorted(regs.items()))
                           + " PSR=400001d3\n" for n, regs in self.regs.items())
        if orden.startswith("gva2gpa"):
            return ""
        if orden.startswith("xp"):
            return ""
        return ""


def test_el_punto_de_escritura_da_el_bufer_de_0x654_y_lo_descongela():
    """Con la CPU clavada en `0x43b67a68`: `R0` = base del ISP y `[R1+4]` = búfer de 0x654 B del invitado."""
    hw, _ = _tabla()
    pa_pila = L.COPIADOR + 0x100000                       # cualquier VA del invitado (PA = VA + 0x40000000)
    pa_tabla = L.COPIADOR + 0x200000
    pila = struct.pack("<II", 0, pa_tabla)
    original = b"\x70\xb5"                                 # `push {r4,r5,r6,lr}` de 0x43b67a68
    ses = Falsa({0x43B67A68: original, pa_pila + L.DESPLAZAMIENTO_KERNEL: pila,
                 pa_tabla + L.DESPLAZAMIENTO_KERNEL: hw},
                {0: {"R0": L.ISP, "R1": pa_pila, "R15": L.COPIADOR}, 1: {"R15": 0x40049E9C}})
    r = L.lee_en_punto_escritura(L.Sesion(ses), tope=1.0)
    assert r["punto"] == L.PUNTOS[0]["como"] and r["cpu"] == 0
    assert r["base_isp"] == "0xF3000000" and r["base_es_isp"]
    assert r["tabla_va"] == f"0x{pa_tabla:08X}" and r["bytes"] == L.TAM
    assert r["datos"] == hw and r["sha256"] == hashlib.sha256(hw).hexdigest()
    assert [b["n"] for b in r["bancos"]] == [n for _, n in L.BANCOS]
    assert ses.memoria(0x43B67A68, 2) == original          # descongelado: los 2 B de fábrica, otra vez
    assert sum(1 for o in ses.ordenes if o.startswith("qom-set")) == 2      # congelar y descongelar


def test_si_no_se_caza_ninguna_cpu_se_dice_y_no_se_devuelve_basura():
    ses = Falsa({0x43B67A68: b"\x70\xb5"}, {0: {"R15": 0x40049E9C}})
    r = L.lee_en_punto_escritura(L.Sesion(ses), tope=0.05)
    assert r["punto"] is None and r["datos"] == b"" and "no se cazó" in r["motivo"]
    assert ses.memoria(0x43B67A68, 2) == b"\x70\xb5"       # los tres puntos dejaron los bytes como estaban


def test_los_bancos_del_isp_y_la_sonda_del_gamma_se_leen_del_modelo():
    """`lee_bancos_isp` no inventa: cero en los 8 bancos y `implementada` False, con la sonda del gamma aparte."""
    ses = Falsa({L.GAMMA: struct.pack("<96I", *range(96))}, {0: {"R15": 0}})
    r = L.lee_bancos_isp(L.Sesion(ses))
    assert r["bytes_no_cero"] == 0 and len(r["bancos"]) == 8 and not r["implementada"]
    assert [b["n"] for b in r["bancos"]] == [n for _, n in L.BANCOS]
    assert r["sonda_gamma"]["palabras_no_cero"] == 95      # 0…95: todas menos la primera
    assert all(b["pa"].startswith("0xF3017") for b in r["bancos"])


def test_el_registro_de_las_cpus_se_lee_con_R00_o_R0_y_no_confunde_la_cpu():
    texto = "CPU#0\nR00=00000001 R01=43f00000 R15=43b67a68 PSR=400001d3\nCPU#1\nR00=00000002 R15=40049e9c\n"
    cpus = L.registros(texto)
    assert cpus[0]["R0"] == 1 and cpus[0]["R1"] == 0x43F00000 and cpus[0]["R15"] == L.COPIADOR
    assert cpus[1]["R0"] == 2 and len(cpus) == 2


# --------------------------------------------------------------------------- de punta a punta (opt-in)

PAQUETE = Path(os.environ.get("A6000_ISP_FILM_PAQUETE") or RAIZ / "build/cfw-of/film-of/pkg-4.35")
NAND = Path(os.environ.get("A6000_ISP_FILM_NAND") or RAIZ / "build/emu435/usb2/escalera.nand")


@pytest.mark.skipif(not os.environ.get("A6000_ISP_FILM"),
                    reason="arranca QEMU (27-60 s): A6000_ISP_FILM=1")
@pytest.mark.skipif(not L.__dict__, reason="sin módulo")
def test_la_medida_real_del_isp_para_un_look_propio_uno_of_y_el_off(tmp_path):
    """Un look propio y uno OF por la lista única, y el Off: qué queda en el ISP y si coincide con el modelo."""
    import arranca_paquete as A

    if not (A.E / "provision.sh").is_file():
        pytest.skip("falta el motor ($A6000_COMPLETO)")
    if not (PAQUETE.is_dir() and NAND.is_file()):
        pytest.skip(f"faltan el paquete {PAQUETE} o la NAND {NAND}")
    r = A.arranca(PAQUETE, tmp_path / "run", nand_base=NAND, sd=tmp_path / "sd.img", parar=False,
                  espera=float(os.environ.get("A6000_ISP_FILM_ESPERA") or 240))
    if not r.get("ok"):
        pytest.skip(f"la sesión no llegó a estar viva: {r.get('motivo')}")   # el ISP se mide, no se exige arranque
    ses = L.Sesion(tmp_path / "run" / "api.sock")
    try:
        orden = FU.orden()
        primero_of = next((k for k, i in enumerate(orden, 1) if i.startswith("of_")), None)
        looks = [1] + ([primero_of] if primero_of else []) + [0]
        medidas = {}
        for n in looks:
            m = L.lee_isp_film(ses, n, guardar=tmp_path / "evidencia")
            medidas[n] = m
            assert m["bancos_fuente"]["bytes"] in (0, L.TAM)
            assert m["palabras"]["n"] == 405
            assert (m["curva_t"]["n"] in (0, 1024))
            if n:
                assert m["comparacion"]["blob_vs_esperado"]["tabla_igual"]           # el blob es el del look
                assert m["comparacion"]["empaqueta_hw"]["igual"], m["comparacion"]["empaqueta_hw"]   # y = al modelo
            else:
                assert m["comparacion"]["coincide_modelo"] is None
    finally:
        try:
            ses.pide({"cmd": "parar"})
        except (OSError, ValueError, TypeError):
            pass
        ses.cierra()
