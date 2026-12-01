"""EMU-WBI-100 tema 22 — GIC al suspender: quién enmascara LDEC (171) y NANDC (172).

Comprueba, sin arrancar QEMU, las cuatro patas del tema:

1. **La cámara enmascara 171/172 porque sus drivers las dejan así entre peticiones.** `ldec.ko` y `lld.ko`
   importan `__udif_disable_irq`/`__udif_enable_irq` y el marco UDIF las traduce a `disable_irq()`/`enable_irq()`
   (`drivers/udif/irq.c`), que enmascaran en `GICD_ICENABLER` (chip `gic` de `arch/arm/common/gic.c`).
2. **El suspend del kernel llama a esos ops antes de guardar el GIC**: `cxd90014_pm_prepare()` →
   `udif_driver_suspend()` (`arch/arm/mach-cxd90014/pm.c`) y `gic_cxd90014_suspend()` corre después, en
   `syscore_suspend`, así que la foto recoge el enmascarado. La klog de la cámara lo enseña en el sellado
   (`UDIF: suspend start: lld` / `ldec`).
3. **El modelo del LDEC podía quedarse con el trabajo en vuelo para siempre** (la IRQ alta y la línea
   habilitada en la WBI): `ldec_try()` solo se llamaba desde `win_write()`, y `win_write()` descartaba el flujo
   que el DMAC entrega mientras `ldec.ko` retiene el motor (`0x04 = 1`) antes del release. El parche
   `scripts/emu/maquina/122-gic-ldec-en-vuelo.patch` lo arregla; aquí se prueba la semántica y que aplica limpio.
4. **Una WBI sellada con 171/172 habilitadas es la que provoca que `gic_cxd90014_resume()` las habilite en la
   cámara** (la foto se escribe tal cual en `GICD_ISENABLER`).

Evidencia en disco (solo lectura):
  analysis/camera-extract/rootfs/kmod/{ldec.ko,lld.ko}          módulos de la cámara
  linux-kernel.tar.gz → arch/arm/mach-cxd90014/include/mach/irqs.h  IRQ_LDEC/IRQ_NANDC
  linux-kernel.tar.gz → drivers/udif/{irq.c,driver.c}, arch/arm/mach-cxd90014/pm.c
  reports/evidence/film-pb-1-ssbi-20261126/wbi-sony-klog.log     sellado de la cámara: suspend de lld y ldec
  scripts/emu/maquina/122-gic-ldec-en-vuelo.patch                modelo corregido
  reports/emu-wbi-100/tema-22-gic.md                             informe del tema
"""

from __future__ import annotations

import os
import re
import subprocess
import tarfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PARCHE = ROOT / "scripts/emu/maquina/122-gic-ldec-en-vuelo.patch"
KERNEL = ROOT / "linux-kernel.tar.gz"
KMOD = ROOT / "analysis/camera-extract/rootfs/kmod"
KLOG_SELLADO = ROOT / "reports/evidence/film-pb-1-ssbi-20261126/wbi-sony-klog.log"
IRQ_LDEC, IRQ_NANDC = 171, 172
# enable[5] con LDEC/NANDC enmascaradas (cámara) y habilitadas (sellado defectuoso)
ENABLE5_CAMARA = 0xE0000403
ENABLE5_DEFECTUOSA = 0xE0001C03


def _fuente(miembro: str) -> str:
    assert KERNEL.exists(), KERNEL
    with tarfile.open(KERNEL, "r:gz") as t:
        f = t.extractfile(f"linux/{miembro}")
        assert f is not None, miembro
        return f.read().decode("latin1")


def _simbolos(ko: Path) -> set[str]:
    """Nombres de la tabla de símbolos (basta el .strtab: incluye los UND)."""
    salida = subprocess.run(["llvm-readelf", "-sW", str(ko)], check=False, capture_output=True, text=True)
    assert salida.returncode == 0, salida.stderr
    return {ln.split()[-1] for ln in salida.stdout.splitlines() if ln.strip()}


# ------------------------------------------------------------------ 1. quién enmascara en la cámara
def test_irqs_de_la_camara():
    irqs = _fuente("arch/arm/mach-cxd90014/include/mach/irqs.h")
    assert re.search(rf"#define\s+IRQ_LDEC\s+{IRQ_LDEC}\b", irqs)
    assert re.search(rf"#define\s+IRQ_NANDC\s+{IRQ_NANDC}\b", irqs)


@pytest.mark.parametrize("modulo", ["ldec.ko", "lld.ko"])
def test_los_drivers_del_gic_de_la_camara_enmascaran_su_irq(modulo):
    syms = _simbolos(KMOD / modulo)
    assert "__udif_disable_irq" in syms, f"{modulo} debe poder enmascarar su IRQ"
    assert "__udif_enable_irq" in syms
    assert "__udif_request_irq" in syms


def test_udif_enmascara_en_el_gic_y_pm_prepare_lo_llama_antes_de_guardar():
    irq_c = _fuente("drivers/udif/irq.c")
    assert re.search(r"UDIF_ERR __udif_disable_irq\(UDIF_IRQ irq\)\s*\{\s*disable_irq\(", irq_c)
    assert re.search(r"UDIF_ERR __udif_enable_irq\(UDIF_IRQ irq\)\s*\{\s*enable_irq\(", irq_c)
    pm = _fuente("arch/arm/mach-cxd90014/pm.c")
    # el suspend de la cámara: pm_prepare → udif_driver_suspend(); pm_finish → udif_driver_resume()
    assert re.search(r"cxd90014_pm_prepare\(void\)\s*\{\s*if \(unlikely\(udif_driver_suspend\(\)\)\)", pm)
    assert re.search(r"cxd90014_pm_finish\(void\)\s*\{.*?udif_driver_resume\(\);", pm, re.DOTALL)


def test_el_sellado_de_la_camara_pasa_por_lld_y_ldec():
    """En el sellado real (SSBI) los ops .suspend de lld y ldec se ejecutan antes de guardar el GIC."""
    assert KLOG_SELLADO.exists(), KLOG_SELLADO
    klog = KLOG_SELLADO.read_text(errors="replace")
    orden = [m.group(1) for m in re.finditer(r"UDIF: suspend start: (\S+)", klog)]
    assert "lld" in orden and "ldec" in orden, orden
    # y van después del mindrv (nand, «b-252»), igual que el resto de la lista UDIF
    assert orden.index("lld") > orden.index("b-252")
    assert orden.index("ldec") > orden.index("b-252")


def test_la_foto_del_gic_de_la_camara_lleva_esas_dos_lineas_enmascaradas():
    assert not ENABLE5_CAMARA >> (IRQ_LDEC % 32) & 1
    assert not ENABLE5_CAMARA >> (IRQ_NANDC % 32) & 1
    # y la defectuosa justo por esas dos
    assert ENABLE5_DEFECTUOSA ^ ENABLE5_CAMARA == (1 << (IRQ_LDEC % 32)) | (1 << (IRQ_NANDC % 32))


# ------------------------------------------------------------------ 2. el modelo del LDEC
def _maquina() -> Path | None:
    base = os.environ.get("A6000_COMPLETO") or Path.home() / ".cache/a6000-emu/completo"
    f = Path(base) / "a6000-qemu/qemu/hw/misc/cxd90014_ldec.c"
    return f if f.exists() else None


def test_el_parche_solo_toca_el_modelo_del_ldec():
    texto = PARCHE.read_text()
    ficheros = {ln.split()[-1].removeprefix("a/").removeprefix("b/")
                for ln in texto.splitlines() if ln.startswith(("--- a/", "+++ b/"))}
    assert ficheros == {"qemu/hw/misc/cxd90014_ldec.c"}, ficheros


@pytest.mark.skipif(_maquina() is None, reason="no hay árbol de QEMU (A6000_COMPLETO) para comprobar el parche")
def _dry_run(arbol: Path, inverso: bool) -> subprocess.CompletedProcess[bytes]:
    orden = ["patch", "-p1", "--dry-run", "-d", str(arbol)]
    if inverso:
        orden.insert(2, "-R")
    with PARCHE.open("rb") as f:
        return subprocess.run(orden, stdin=f, check=False, capture_output=True)


def test_el_parche_aplica_limpio_sobre_el_arbol_de_qemu():
    """Aplica limpio sobre el árbol sin tocar, o ya está aplicado (entonces se revierte limpio)."""
    maquina = _maquina()
    assert maquina is not None
    arbol = maquina.parents[3]
    directo, inverso = _dry_run(arbol, False), _dry_run(arbol, True)
    assert directo.returncode == 0 or inverso.returncode == 0, directo.stdout + directo.stderr + inverso.stdout


class _Motor:
    """Modelo de `LdecState` en Python: solo lo que decide si el trabajo termina (y su IRQ baja)."""

    def __init__(self, *, parcheado: bool) -> None:
        self.parcheado = parcheado
        self.r = [0] * 0x40
        self.flujo: list[int] = []
        self.running = False

    def escribe_reg(self, off: int, v: int) -> None:
        if off == 0x04:
            if v & 1:                       # hold / reset
                self.running = False
                if self.parcheado:
                    self.flujo = []         # el hold reinicia el motor
                self.r[0x34 // 4] = 0
            elif self.r[0x04 // 4] & 1:     # release: nuevo trabajo
                if not self.parcheado:
                    self.flujo = []         # (fallo) tira lo que llegó antes
                self.running = True
                self.r[0x34 // 4] = 0
                if self.parcheado:
                    self.intenta()
        self.r[off // 4] = v

    def escribe_ventana(self, byte: int) -> None:
        if not (self.running or (self.parcheado and self.r[0x04 // 4] & 1)):
            return                          # (fallo) descarta el flujo previo al release
        self.flujo.append(byte)
        self.intenta()

    def intenta(self) -> None:
        if not self.running or not self.r[0x0C // 4]:
            return
        if len(self.flujo) >= self.r[0x0C // 4]:
            self.running = False
            self.r[0x34 // 4] = 1           # hecho: IRQ alta hasta el ack

    @property
    def irq(self) -> bool:
        return not self.running and self.r[0x34 // 4] != 0


def _ciclo(parcheado: bool, *, flujo_antes: bool) -> bool:
    """Reproduce boss_hw_ldec_set: hold → 0x0C/0x10 → release, con el DMAC antes o después."""
    m = _Motor(parcheado=parcheado)
    m.escribe_reg(0x04, 1)                  # hold
    m.escribe_reg(0x30, 0x7B)
    m.escribe_reg(0x2C, 4)
    m.escribe_reg(0x28, 0x7B)
    m.escribe_reg(0x00, 0)
    m.escribe_reg(0x0C, 2)                  # 2 páginas
    m.escribe_reg(0x10, 0x91B7A980)
    if flujo_antes:
        for b in (0xF0, 0x00, 0x00):        # el DMAC entrega el flujo con el motor retenido
            m.escribe_ventana(b)
    m.escribe_reg(0x04, 0)                  # release
    if not flujo_antes:
        for b in (0xF0, 0x00, 0x00):
            m.escribe_ventana(b)
    return m.irq


def test_el_modelo_anterior_se_colgaba_si_el_flujo_llega_antes_del_release():
    assert not _ciclo(False, flujo_antes=True), "sin parche el trabajo queda en vuelo (IRQ alta)"


def test_el_modelo_parcheado_termina_en_los_dos_ordenes():
    assert _ciclo(True, flujo_antes=True), "con parche decodifica aunque el flujo llegue antes"
    assert _ciclo(True, flujo_antes=False), "y sigue funcionando con el orden normal"


def test_el_parche_dice_lo_que_hace():
    texto = PARCHE.read_text()
    anadido = "\n".join(ln[1:] for ln in texto.splitlines() if ln.startswith("+") and not ln.startswith("+++"))
    quitado = "\n".join(ln[1:] for ln in texto.splitlines() if ln.startswith("-") and not ln.startswith("---"))
    assert "ldec_try(s);" in anadido                      # el release intenta decodificar
    assert "s->inlen = 0;" in anadido                     # el hold es quien reinicia
    assert "off == 0x0c || off == 0x10" in anadido        # páginas/destino tardíos también
    assert "if (!(s->running || (R(0x04) & 1))" in anadido
    assert "if (!s->running || s->inlen + size > LDEC_MAX_IN)" in quitado


# ------------------------------------------------------------------ 3. la foto viaja y se restaura
def test_gic_resume_escribe_la_foto_en_el_distribuidor():
    gic_c = _fuente("arch/arm/mach-cxd90014/gic.c")
    resume = re.search(r"void gic_cxd90014_resume\(void\)\s*\{(.*?)\n\}", gic_c, re.DOTALL)
    assert resume is not None
    assert "GIC_DIST_ENABLE_SET" in resume.group(1)
    assert "GIC_DIST_CTRL" in resume.group(1)
