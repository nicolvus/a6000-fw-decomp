"""Tema 31 — la cola corta de las oleadas 1 y 2 (`reports/emu-wbi-100/tema-31-cola.md`).

Los cinco puntos se comprueban aquí sin arrancar QEMU: se leen las capturas que el tema dejó
versionadas en `analysis/emu-wbi-100/tema-31/` y se desensamblan los ficheros de la cámara
(`analysis/camera-extract/`) y del árbol de QEMU (`$A6000_COMPLETO`, si está).

  (a) `ARNES-SUSP-KEY`  — el apagado por palanca completa el suspend y acaba en el `wfi` de la
      work area de eSRAM; `gic_save`/la klog no eran testigos válidos.
  (b) `ARNES-BOOTTIME-17` — 121+17 conservan el anillo y sus 297 registros de la etapa 1, pero
      `bt.txt` NO empieza por `L: BOOT (VER 01.90)` (las 4 primeras ranuras las pisa la etapa 2).
  (c) `EMU-26-A` — el `pc` que escribe OCTRL(0xD) es `mcmn_drv.ko` (`mcmnd_core_setdrvpwr`),
      módulo y no userland, y solo escribe (el latch es fiel). `EMU-26-B` — sin polls.
  (e) `T24-1` — dos arranques desde la misma NAND dan la misma base de pool.
"""
from __future__ import annotations

import json
import re
import struct
import subprocess
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
EMU = RAIZ / "analysis" / "emu-wbi-100" / "tema-31"
CAMARA = RAIZ / "analysis" / "camera-extract"
OSS = RAIZ / "analysis" / "session18" / "main" / "sony-oss-extracted" / "linux"
QEMU = Path.home() / ".cache" / "a6000-emu" / "ag31" / "a6000-qemu"

MCMN = CAMARA / "usr" / "kmod" / "mcmn_drv.ko"
NAND_KO = CAMARA / "main" / "initrd.img_unpacked" / "kmod" / "nand.ko"
LLD_KO = CAMARA / "main" / "initrd.img_unpacked" / "kmod" / "lld.ko"
OCTRL_H = OSS / "arch" / "arm" / "mach-cxd90014" / "include" / "mach" / "regs-octrl.h"
PLATFORM_H = OSS / "arch" / "arm" / "mach-cxd90014" / "include" / "mach" / "platform.h"


def hechos() -> dict:
    return json.loads((EMU / "hechos.json").read_text(encoding="utf-8"))


def seccion(ko: Path, nombre: str) -> tuple[int, int]:
    """(offset, tamaño) de una sección del `.ko`, del `readelf`."""
    salida = subprocess.run(["readelf", "-SW", str(ko)], capture_output=True, text=True, check=True).stdout
    m = re.search(rf"\s{re.escape(nombre)}\s+PROGBITS\s+([0-9a-f]+)\s+([0-9a-f]+)\s+([0-9a-f]+)", salida)
    assert m, f"{ko.name}: no encuentro la sección {nombre}"
    return int(m.group(2), 16), int(m.group(3), 16)


def funciones(ko: Path) -> list[tuple[int, int, str]]:
    salida = subprocess.run(["readelf", "-sW", str(ko)], capture_output=True, text=True, check=True).stdout
    fuera = []
    for linea in salida.splitlines():
        p = linea.split()
        if len(p) >= 8 and p[3] == "FUNC" and int(p[2]) > 0:
            fuera.append((int(p[1], 16), int(p[2]), p[7]))
    return sorted(fuera)


def funcion_de(fns: list[tuple[int, int, str]], off: int) -> str:
    for a, t, n in fns:
        if a <= off < a + t:
            return f"{n}+0x{off - a:x}"
    return "?"


# --------------------------------------------------------------------------- (c) EMU-26-A

def test_emu_26_a_el_patron_de_las_cuatro_tiendas_es_solo_de_mcmn_drv() -> None:
    """Los cuatro `str` seguidos de la traza (0x3f3a64d4..ec) existen en un solo binario de la cámara."""
    off, _ = seccion(MCMN, ".text")
    patron = MCMN.read_bytes()[off + 0x24D4: off + 0x24F0]
    assert patron.hex() == "243085e52c301be5283085e528301be5343085e524301be5383085e5"
    golpes = []
    for f in CAMARA.rglob("*"):
        try:
            if f.is_file() and f.stat().st_size > 512 and patron in f.read_bytes():
                golpes.append(str(f.relative_to(CAMARA)))
        except OSError:      # permisos de algún fichero del extracto
            continue
    assert golpes == ["usr/kmod/mcmn_drv.ko"], golpes


def test_emu_26_a_el_pc_cae_en_mcmnd_core_setdrvpwr() -> None:
    """`0x3f3a64d4 − base 0x3f3a4000 = +0x24d4`, dentro de `mcmnd_core_setdrvpwr` (0x2360, 0x1e0 B)."""
    fns = funciones(MCMN)
    assert (0x2360, 0x1E0, "mcmnd_core_setdrvpwr") in fns
    assert funcion_de(fns, 0x24D4) == "mcmnd_core_setdrvpwr+0x174"


def test_emu_26_a_la_funcion_solo_escribe_en_el_bloque() -> None:
    """`mcmnd_core_setdrvpwr` no lee el bloque mapeado: no hay `ldr` con base `r5` ⇒ el latch basta."""
    from capstone import CS_ARCH_ARM, CS_MODE_ARM, Cs

    off, _ = seccion(MCMN, ".text")
    datos = MCMN.read_bytes()[off + 0x2360: off + 0x2540]
    lee, escribe = 0, []
    # hasta 0x3F3A6490 `r5` es la tabla de .rodata; a partir de `subs r5, r0, #0` (0x3F3A6494)
    # es la base que devuelve el ioremap del bloque, y ahí ya no se lee nada.
    base_mapeada = 0x3F3A6494
    for i in Cs(CS_ARCH_ARM, CS_MODE_ARM).disasm(datos, 0x3F3A4000 + 0x2360):
        if (i.address >= base_mapeada and i.mnemonic in ("ldr", "ldrb", "ldrh")
                and i.op_str.endswith("]") and "[r5" in i.op_str):
            lee += 1
        if i.mnemonic == "str" and "[r5" in i.op_str:
            escribe.append(i.op_str)
    assert lee == 0, "la función lee del bloque: haría falta modelo, no latch"
    assert escribe == ["r3, [r5, #0x24]", "r3, [r5, #0x28]", "r3, [r5, #0x34]", "r3, [r5, #0x38]"]


def test_emu_26_a_los_registros_son_octrl_de_la_0xd() -> None:
    """`0xF2912D24 = OCTRL(0xD)+0x24` = `OCTRL_DRV1+4`, etc. (headers de Sony)."""
    plataforma = PLATFORM_H.read_text(encoding="latin-1")
    assert "#define CXD90014_MACRO_BASE\t0xf2910000" in plataforma
    assert "#define CXD90014_OCTRL_BASE\t(CXD90014_MACRO_BASE + 0x2000)" in plataforma
    assert "#define CXD90014_OCTRL(x)\t(CXD90014_OCTRL_BASE + ((x) << 8))" in plataforma
    assert 0xF2910000 + 0x2000 + (0xD << 8) == 0xF2912D00        # base del ioremap (0x100 B)
    octrl = OCTRL_H.read_text(encoding="latin-1")
    for nombre, valor in (("OCTRL_DRV1", 0x20), ("OCTRL_DRV2", 0x30)):
        assert f"#define {nombre}\t\t{valor:#04x}" in octrl
    assert (0xF2912D24 - 0xF2912D00, 0xF2912D28 - 0xF2912D00) == (0x24, 0x28)   # DRV1+4/+8
    assert (0xF2912D34 - 0xF2912D00, 0xF2912D38 - 0xF2912D00) == (0x34, 0x38)   # DRV2+4/+8


def test_emu_26_a_la_traza_casa_pc_con_desplazamiento() -> None:
    """La traza da los cuatro `pc` de la etapa 1 → base del módulo = pc − desplazamiento."""
    h = hechos()["trazas"]
    assert [0x3F3A64D4 - 0x24D4] * 4 == [0x3F3A4000] * 4
    assert h["r1_octrl_pcs"] == ["0x3f3a64d4", "0x3f3a64dc", "0x3f3a64e4", "0x3f3a64ec"]
    assert h["r1_octrl"] == ["0xf2912d24", "0xf2912d28", "0xf2912d34", "0xf2912d38"]


def test_emu_26_b_ningun_par_pa_pc_es_un_poll() -> None:
    """`estricto=trampa` armado 130 s: ningún `(pa,pc)` pasa de 1000 accesos (criterio del tema 26)."""
    lineas = (EMU / "maquina.trazas").read_text(errors="replace").splitlines()
    pares: dict[tuple[int, int], int] = {}
    for ln in lineas:
        m = re.search(r"pa=0x([0-9a-f]+).*?pc=0x([0-9a-f]+).*?n=(\d+)", ln)
        if m:
            k = (int(m.group(1), 16), int(m.group(2), 16))
            pares[k] = max(pares.get(k, 0), int(m.group(3)))
    assert len(pares) == 64
    assert max(pares.values()) <= 1000, {hex(k[0]): v for k, v in pares.items() if v > 1000}
    assert pares[(0xF2912D24, 0x3F3A64D4)] == 1                 # OCTRL: un acceso, sin bucle


# --------------------------------------------------------------------------- (a) ARNES-SUSP-KEY

def test_arnes_susp_key_la_klog_llega_al_suspend_y_no_pasa_de_la_consola() -> None:
    lineas = (EMU / "klog-final.txt").read_text(encoding="latin-1").splitlines()
    assert any("PM: Syncing filesystems ... done." in ln for ln in lineas)
    assert any("Freezing user space processes" in ln for ln in lineas)
    assert lineas[-1].endswith("Suspending console(s) (use no_console_suspend to debug)")
    # `suspend_console()` apaga la consola justo ahí: después no puede haber más líneas impresas,
    # así que esperar `PM: late suspend of devices complete` era un criterio imposible.
    assert not any("late suspend" in ln for ln in lineas)


def test_arnes_susp_key_las_cpu_quedan_donde_toca() -> None:
    """CPU0 en la work area de eSRAM y las secundarias en `platform_cpu_die`."""
    h = hechos()["cpu_tras_palanca"]
    assert h["pc"][0] == "0xc00200dc" and h["lr"][0] == "0x4037bf6c"
    assert set(h["pc"][1:]) == {"0x40283cf8"} and set(h["lr"][1:]) == {"0x40283cd0"}


def test_arnes_susp_key_la_esram_acaba_en_wfi() -> None:
    """`0xC00200DC: mov r0,#0 ; mcr p15,0,r0,c7,c0,4 (wfi) ; b .` — el último paso de Sony."""
    h = hechos()["esram"]
    assert h["bytes_wfi"] == "0000a0e3900f07eefdffffea"
    esram = (EMU / "esram-tras-la-palanca.bin").read_bytes()
    # MMU fuera y escrituras al bloque del PMIC antes del wfi (sleep.S copiado a la work area)
    assert esram[0x20000:0x2000C].hex() == "100f11ee0100c0e3100f01ee"


def test_arnes_susp_key_el_poff_del_modelo_llega_en_el_wfi() -> None:
    """La klog del modelo dice el `pc` que tenía la CPU al cortar: 0xC00200D8 (`str` previo al wfi)."""
    log = QEMU.parent / "t31" / "r3" / "vm" / "qemu.log"
    if not log.is_file():
        pytest.skip("sin el qemu.log de la corrida r3 (árbol COW borrado)")
    texto = log.read_text(errors="replace")
    assert "power-off line p0.10 low (pc ~0xc00200d8" in texto
    assert "sub-micro power off (factor 7, warm" in texto


# --------------------------------------------------------------------------- (b) ARNES-BOOTTIME-17

def test_arnes_boottime_17_nucleo_de_las_297_entradas() -> None:
    h = hechos()["anillo"]
    assert h["cabecera"]["magic"] == "WCUN"
    assert h["cabecera"]["count"] == 297
    assert h["primero"].endswith("EV PIN_NOTIFY")          # etapa 2, no el cargador
    assert h["ultimo"] == "L: normal load config"


def test_arnes_boottime_17_no_empieza_por_L_BOOT() -> None:
    """El criterio del tema 21 NO se cumple con 121+17 en un arranque MODE#11 (medido)."""
    h = hechos()["anillo"]
    assert h["tiene_L_BOOT"] is False
    assert h["L_lines"] == ["L: normal load config"]
    # las 297 de la etapa 1 siguen detrás (es lo que sí arregla el 121)
    assert h["registros_legibles"] >= 290


# --------------------------------------------------------------------------- (e) T24-1

def test_t24_1_dos_arranques_dan_la_misma_base_de_pool() -> None:
    pool = hechos()["pool_uipc"]
    assert pool["r1"] == pool["r2"] == "0x4d000000"
    assert pool["paquete_pc_420"] == "0x4d000000"          # la WBI 4.20 sellada en el PC
    assert pool["camara_411"] == "0x40a80000"              # y la cámara, otra historia


def test_t24_1_la_cabecera_del_pool_es_la_de_k_uipc_init() -> None:
    """Los 0x40 B en la base que dan las dos corridas (`pool-r1.bin`, `pool-r2.bin`)."""
    aguja = struct.pack("<5I", 0x80000, 0xE000, 0x20000, 0x8000, 4)
    for run in ("r1", "r2"):
        datos = (EMU / f"pool-{run}.bin").read_bytes()
        assert datos.startswith(aguja), run
        assert len(datos) == 0x40


# --------------------------------------------------------------------------- (d) NAND

def test_nand_ibb_marca_real_los_dos_modulos_no_comparan_con_0xff() -> None:
    """Ni `nand.ko` ni `lld.ko` tienen un solo inmediato 0xFF en `.text`."""
    from capstone import CS_ARCH_ARM, CS_MODE_ARM, Cs

    for ko in (NAND_KO, LLD_KO):
        off, tam = seccion(ko, ".text")
        n = sum(1 for i in Cs(CS_ARCH_ARM, CS_MODE_ARM).disasm(ko.read_bytes()[off:off + tam], 0)
                if "#0xff" in i.op_str or "#255" in i.op_str)
        assert n == 0, f"{ko.name}: {n} usos de 0xFF"


def test_nand_ibb_marca_real_el_modelo_escribe_ceros() -> None:
    parche = (RAIZ / "scripts" / "emu" / "maquina" / "127-nand-huecos.patch").read_text(encoding="utf-8")
    assert "static void nand_marca_mala(CXDNandState *s, uint32_t blk)" in parche
    assert "memset(pg_extra(s, blk, 0), 0x00, XSZ);" in parche


def test_nand_pmbp_lector_el_invitado_enumera_nflasha23() -> None:
    """El invitado ve la partición (tabla de particiones del cargador en su klog)."""
    klog = (EMU / "klog-final.txt").read_text(encoding="latin-1")
    m = re.search(r"nflasha0:((?: p\d+w?)+)", klog)
    assert m, "el klog no trae la tabla de particiones"
    assert "p23" in m.group(1)
