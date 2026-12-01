"""EMU-WBI-100 tema 13 — contexto de CPU y periféricos restaurados al reanudar.

Comprueba, sin arrancar QEMU, las tres cosas que este tema fija:

1. **El contexto de CP15 que viaja en la WBI son exactamente 13 palabras** (lo que apila
   `cxd90014_cpu_suspend`, `arch/arm/mach-cxd90014/sleep.S`): `sleep_save_sp` (`0x4005249C`, kallsyms) apunta al
   área y detrás de `ACTLR` solo queda el sp virtual con el marco `stmfd sp!, {r4-r12, lr}` de `cpu_suspend`. Se
   comprueba contra la WBI que selló la cámara, incluida la coherencia del marco.
2. **El GIC no se re-inicializa al reanudar: su estado viaja en la WBI** en `static struct gic_info gic_save`
   (`0x40393F80`, 154 palabras; `mach-cxd90014/gic.c`). Se compara con las **dos** WBI que selló la cámara (4.10 y
   4.11): son idénticas, incluida la máscara de habilitación, y en las dos quedan **enmascaradas LDEC (171) y
   NANDC (172)**.
3. **La L2: el PL310 del parche `113-contexto-cpu.patch` tiene la geometría de la cámara.** Con el AUX que fija el
   parche, la aritmética de `l2x0_init` (`arch/arm/mm/cache-l2x0.c`) y de `mach-cxd90014/pl310.S` reproduce la
   línea que la cámara imprime en su klog —16 vías, 32 KB por vía, 512 KB, máscara de vías 0xffff (antes 0xff)— y
   el filtro de direcciones que deja su cargador.

Evidencia en disco (solo lectura):
  analysis/camera-dumps/20261128-411-wbi1/part0*.bin      WBI1 sellada por la cámara (4.11)
  analysis/camera-dumps/20261128-wbi1-sellada/part0*.bin  WBI1 sellada por la cámara (4.10)
  analysis/camera-dumps/20261109-swd-360/klog.txt:29018   klog de la cámara (l2x0_init/l2x0_info)
  analysis/session18/codex-g/oss-linux/linux/arch/arm/mach-cxd90014/{sleep.S,resume.S,gic.c,pl310.S}
  reports/emu-wbi-100/tema-13-contexto-cpu.md             informe del tema
"""

from __future__ import annotations

import re
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]

PARCHE = ROOT / "scripts/emu/maquina/113-contexto-cpu.patch"
DUMP_411 = ROOT / "analysis/camera-dumps/20261128-411-wbi1"
DUMP_410 = ROOT / "analysis/camera-dumps/20261128-wbi1-sellada"
KLOG_CAMARA = ROOT / "analysis/camera-dumps/20261109-swd-360/klog.txt"

SLEEP_SAVE_SP = 0x4005249C  # sleep_save_sp (kallsyms): guarda la PA del área de cpu_suspend
CTX = ("DACR", "CPACR", "TTBCR", "TTBR0", "TTBR1", "CONTEXTIDR", "TPIDRURW", "TPIDRURO", "TPIDRPRW", "PRRR",
       "NMRR", "SCTLR", "ACTLR")
# WBI1 sellada por la cámara (4.11): las 13 palabras, en el orden en que las apila sleep.S
CAMARA_CTX = (0x00000015, 0xC0F00000, 0x00000000, 0x8CF9404A, 0x8003404A, 0x00000041, 0x00000000, 0x040916D0,
              0x00282116, 0x000A81A8, 0x40E040E0, 0x10C5387D, 0x00006041)
CTX_SP_OFF = 0x34   # la palabra 13 es el sp virtual...
CTX_MARCO = 0x38    # ...y en +0x38 empieza el marco `stmfd sp!, {r4-r12, lr}` de cpu_suspend
TEXTO_KERNEL = (0x40038000, 0x40333024)

GIC_SAVE = 0x40393F80  # static struct gic_info gic_save; viaja en la WBI y se restaura al reanudar
CAMARA_GIC_ENABLE = (0x0000FFFF, 0x00000000, 0x00001000, 0x20000000, 0xFA3C0002, 0xE0000403, 0x000000FF, 0xC0000300)
CAMARA_GIC_PRIMASK = 0x00F0
IRQ_LDEC, IRQ_NANDC = 171, 172  # mach-cxd90014/include/mach/irqs.h

AUX_PARCHE = 0x02050000
AUX_VAL = 0x02400000    # mach-cxd90014/include/mach/pl310.h (sin CONFIG_EXCLUSIVE_CACHE)
AUX_MASK = 0x000F0000
CACHE_ID = 0x410000C8


def _modulos():
    """Utilidades de la WBI, importadas tras extender sys.path (mypy no ve esos paquetes)."""
    sys.path.insert(0, str(ROOT / "scripts"))
    sys.path.insert(0, str(ROOT / "scripts/wbi"))
    from gui.build_package_wbi_propio import wbi_member  # type: ignore[import-not-found]
    from snapram import Missing, Ram  # type: ignore[import-not-found]

    return wbi_member, Ram, Missing


def _trozos(dump: Path) -> bytes:
    trozos = sorted(dump.glob("part*.bin"))
    assert [p.name for p in trozos] == [f"part{i:02d}.bin" for i in range(8)], trozos
    return b"".join(p.read_bytes() for p in trozos)


def _ram(datos: bytes):
    _wbi_member, RAM, _missing = _modulos()
    tmp = Path(tempfile.mkdtemp()) / "wbi"
    tmp.write_bytes(datos)
    return RAM(tmp)


@pytest.fixture(scope="module")
def camara411():
    wbi_member, _ram_clase, _missing = _modulos()
    return _ram(wbi_member(_trozos(DUMP_411)))


@pytest.fixture(scope="module")
def ctx411(camara411):
    k = camara411.u(SLEEP_SAVE_SP) - 0x40000000
    return k, [camara411.u(k + 4 * i) for i in range(len(CTX))], camara411.u(k + CTX_SP_OFF)


@pytest.fixture(scope="module")
def gic411(camara411):
    return [camara411.u(GIC_SAVE + 4 * i) for i in range(154)]


# ------------------------------------------------------------------ 1. contexto de CP15
def test_contexto_cpu_es_de_trece_palabras(ctx411):
    k, palabras, sp = ctx411
    assert palabras == list(CAMARA_CTX), [hex(x) for x in palabras]
    # la palabra 13 es el sp virtual y apunta al marco que empieza en +0x38: no hay un registro 14 escondido
    assert sp == k + CTX_MARCO


def test_marco_de_cpu_suspend_son_direcciones_del_kernel(ctx411, camara411):
    """Detrás de las 13 palabras está el marco del llamante (r4-r12, lr): punteros al texto del kernel."""
    k, _, _ = ctx411
    marco = [camara411.u(k + CTX_MARCO + 4 * i) for i in range(10)]
    dentro = [v for v in marco if TEXTO_KERNEL[0] <= v < TEXTO_KERNEL[1]]
    assert len(dentro) >= 4, [hex(v) for v in marco]


def test_area_del_contexto_se_lee_entera(camara411):
    _wbi_member, _ram_clase, missing = _modulos()
    k = camara411.u(SLEEP_SAVE_SP) - 0x40000000
    for i in range(14):
        try:
            camara411.u(k + 4 * i)
        except missing:  # pragma: no cover
            pytest.fail(f"falta la palabra {i} del contexto de CPU")


# ------------------------------------------------------------------ 2. GIC salvado en RAM
def test_gic_save_de_la_camara(gic411):
    assert tuple(gic411[:8]) == CAMARA_GIC_ENABLE
    assert gic411[8:72] == [0] * 64            # prioridades: el kernel no programa ninguna
    assert gic411[72:136] == [0] * 64          # targets: los deja el cargador, no el kernel
    assert gic411[136:152] == [0] * 16         # configuración: la del reset (nivel) salvo el cargador
    assert gic411[152] == CAMARA_GIC_PRIMASK
    assert gic411[153] == 0                    # `binary` no lo escribe nadie


def test_gic_save_identico_en_los_dos_sellados_de_la_camara(gic411):
    wbi_member, _ram_clase, _missing = _modulos()
    otra = _ram(wbi_member(_trozos(DUMP_410)))
    assert [otra.u(GIC_SAVE + 4 * i) for i in range(154)] == gic411


def test_ldec_y_nandc_enmascaradas_en_la_camara(gic411):
    for irq in (IRQ_LDEC, IRQ_NANDC):
        assert not gic411[irq // 32] >> (irq % 32) & 1, f"la cámara deja IRQ {irq} enmascarada"


# ------------------------------------------------------------------ 3. L2: geometría del PL310
def _parche() -> str:
    return PARCHE.read_text()


def aux_del_parche() -> int:
    m = re.search(r"^\+\s*s->aux_ctrl = (0x[0-9A-Fa-f]+);", _parche(), re.MULTILINE)
    assert m, "el parche no fija s->aux_ctrl"
    return int(m.group(1), 16)


def filtro_del_parche() -> tuple[int, int]:
    ini = re.search(r"^\+\s*s->filter_start = (0x[0-9A-Fa-f]+);", _parche(), re.MULTILINE)
    fin = re.search(r"^\+\s*s->filter_end = (0x[0-9A-Fa-f]+);", _parche(), re.MULTILINE)
    assert ini and fin, "el parche no fija el filtro de direcciones"
    return int(ini.group(1), 16), int(fin.group(1), 16)


def test_el_parche_sustituye_el_aux_de_qemu():
    texto = _parche()
    assert "-    s->aux_ctrl = 0x02020000;" in texto
    assert f"+    s->aux_ctrl = {AUX_PARCHE:#010x};" in texto


def test_geometria_l2_igual_que_la_camara():
    """l2x0_init: 16 ways si AUX[16]; way_size = 1 << (((aux >> 17) & 7) + 3); AUX impreso = (aux & AUX_MASK) | AUX_VAL."""
    aux = aux_del_parche()
    ways = 16 if aux & (1 << 16) else 8
    way_kb = 1 << (((aux >> 17) & 0x7) + 3)
    tam = ways * way_kb * 1024
    impreso = (aux & AUX_MASK) | AUX_VAL | (1 << 22)   # l2x0_init fuerza AUX[22] para el PL310
    linea = f"l2x0: {ways} ways, CACHE_ID 0x{CACHE_ID:08x}, AUX_CTRL 0x{impreso:08x}, Cache size: {tam} B"
    referencia = next(ln for ln in KLOG_CAMARA.read_text(errors="replace").splitlines() if "l2x0: " in ln)
    assert linea == referencia.split("] ", 1)[1].strip()
    # mach-cxd90014/pl310.S invalida (1 << ways) - 1 vías en cada reanudación: 0xffff, no 0xff
    assert (1 << ways) - 1 == 0xFFFF


def test_filtro_de_direcciones_igual_que_la_camara():
    ini, fin = filtro_del_parche()
    assert ini & 1 == 1                          # FILTER_ENABLE (cache-l2x0.h:95)
    assert ini & ~1 == 0x80000000
    assert fin == 0xD0000000
    assert "Address Filter: 0x80000000-0xd0000000" in KLOG_CAMARA.read_text(errors="replace")


def test_el_resto_de_l2x0_info_ya_coincidia():
    """Latencias TAG/DATA a 0 (reset de QEMU) y CACHE_TYPE con lockdown: lo que imprime la cámara."""
    texto = KLOG_CAMARA.read_text(errors="replace")
    for trozo in ("Tag RAM latency = 000", "Data RAM latency = 000", "Lockdown by master", "Lockdown by line"):
        assert trozo in texto


def test_el_parche_no_toca_nada_mas():
    rutas = re.findall(r"^\+\+\+ b/(\S+)", _parche(), re.MULTILINE)
    assert rutas == ["qemu/hw/misc/arm_l2x0.c"]
