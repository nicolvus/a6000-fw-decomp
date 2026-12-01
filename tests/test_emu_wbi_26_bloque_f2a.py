"""EMU-WBI-100 tema 26 — el bloque MMIO 0xF2A01000 que el emulador no decodificaba (EMU-19-B).

Comprueba, sin arrancar QEMU:

1. Identificación con el mapa de periféricos de Sony (OSS `mach-cxd90014`): `0xF2A01000` es `CLKCRG0(0)`
   (`CXD90014_CLKCRG(base, x) = base + 0x1000*((x)+1)`), el `CRG11_00` de `udif/clock.c`, es decir el
   generador de reloj 0 del dominio 0 (bloque de 4 KiB).
2. Quién lo toca y para qué, **en bytes** de `av-cam.bin` (base de carga `0x43541000`): el protocolo de
   `0x43932770` escribe 3 en `+0x160`, espera `+0x004` bit0, escribe 1 en `+0x030` y espera que `+0x030`
   se ponga a 0; el `pc` medido en la traza (`0x43b4a690`) es el `readl` genérico (`ldr r0,[r0]; bx lr`).
3. La máquina ya modelaba el bloque (`clkgen` a prioridad −500, `+0x004` devuelve bit0) por encima del
   registro-basura `io-f0` (−1000): el «acceso sin decodificar» del tema 19 era la trampa, que iba a −1.
4. El parche `126-bloque-f2a.patch` baja la trampa a `INT32_MIN`, deja de abortar sobre lo que la cámara sí
   decodifica y añade la vigilancia *transparente* de las ventanas de registro-basura.
5. Si están las trazas de la sesión de medición (no versionadas), la comparación antes/después: el bucle de
   129 658 880 lecturas a `0xF2A01004` desaparece y el invitado sigue avanzando.

Fuentes: `analysis/session18/main/sony-oss-extracted/linux/arch/arm/mach-cxd90014/{include/mach/platform.h,
udif/clock.c}`; `firmware/extracted/fw321/.../nflasha3_unpacked_unpacked/av-cam.bin` (ignorado por git, los
tests que lo necesitan se saltan si no está); informe `reports/emu-wbi-100/tema-26-bloque-f2a.md`.
"""
from __future__ import annotations

import re
import struct
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PARCHE = ROOT / "scripts/emu/maquina/126-bloque-f2a.patch"
OSS = ROOT / "analysis/session18/main/sony-oss-extracted/linux/arch/arm/mach-cxd90014"
AVCAM = (ROOT / "firmware/extracted/fw321/firmware.tar_unpacked/0700_part_image"
         / "dev/nflasha3_unpacked_unpacked/av-cam.bin")
MAQUINA = ROOT / "references/external/a6k-emulator/a6000-qemu/qemu-overlay/hw/arm/sony_a6000.c"
REGFILE = ROOT / "references/external/a6k-emulator/a6000-qemu/qemu-overlay/hw/misc/cxd90014_regfile.c"
MEDICION = Path.home() / ".cache/a6000-emu/ag26/t26"

AVCAM_BASE = 0x43541000
BLOQUE = 0xF2A01000          # CLKCRG0(0)
READL = 0x43B4A690           # av-cam: `ldr r0,[r0]; bx lr`
PROTOCOLO = 0x43932770       # av-cam: secuencia fija de configuración del generador


def _u32(a: int) -> int:
    return struct.unpack_from("<I", AVCAM.read_bytes(), a - AVCAM_BASE)[0]


@pytest.mark.parametrize("fichero", ["include/mach/platform.h", "udif/clock.c"])
def test_mapa_de_perifericos_oss(fichero: str) -> None:
    """`0xF2A01000` = CLKCRG0(0) = CRG11_00 según el código de Sony (no deducido aquí)."""
    texto = (OSS / fichero).read_text(errors="replace")
    if fichero.endswith("platform.h"):
        assert "#define CXD90014_CLK0\t\t0xf2a00000" in texto
        assert "#define CXD90014_CLKCRG(base,x)\t((base) + 0x1000 * ((x) + 1))" in texto
        assert "#define CXD90014_CLKCRG0(x)\tCXD90014_CLKCRG(CXD90014_CLK0, x)" in texto
    else:
        assert "DECLARE_DIVCLK(CRG11_00, VA_CLKCRG0(0))" in texto
    # la aritmética del propio header: CLKCRG0(0) = 0xf2a00000 + 0x1000*(0+1)
    assert 0xF2A00000 + 0x1000 * (0 + 1) == BLOQUE


@pytest.mark.skipif(not AVCAM.exists(), reason="falta av-cam.bin (firmware ignorado por git)")
def test_av_cam_usa_el_bloque() -> None:
    """Literales del bloque en el pool de av-cam y helper de lectura de 32 bits."""
    assert _u32(0x439327A8) == 0xF2A01010
    assert _u32(0x439327AC) == 0xF2A01000
    assert _u32(0x439327B0) == 0xF2A01160
    assert _u32(0x439327B4) == 0xF2A01004
    assert _u32(0x439327B8) == 0xF2A01030
    crudo = AVCAM.read_bytes()
    # el pc medido (0x43b4a690) es el readl genérico: `ldr r0,[r0]; bx lr`
    assert crudo[READL - AVCAM_BASE:READL - AVCAM_BASE + 4] == bytes.fromhex("00687047")
    # protocolo: `ldr r0,=0xF2A01160` + `movs r1,#3` … `tst.w r0,#1` + `beq` (sin tiempo límite)
    assert crudo[PROTOCOLO - AVCAM_BASE:PROTOCOLO - AVCAM_BASE + 4] == bytes.fromhex("0f480321")
    assert crudo[0x4393277E - AVCAM_BASE:0x43932782 - AVCAM_BASE] == bytes.fromhex("10f0010f")
    assert crudo[0x43932782 - AVCAM_BASE:0x43932784 - AVCAM_BASE] == bytes.fromhex("f9d0")


@pytest.mark.skipif(not (MAQUINA.exists() and REGFILE.exists()),
                    reason="falta el árbol de a6k-emulator (references/external)")
def test_la_maquina_ya_modelaba_el_bloque() -> None:
    """`clkgen` cubre 0xF2A01000 con prioridad −500 y `+0x004` devuelve el bit 0 (lock)."""
    maquina = MAQUINA.read_text(errors="replace")
    assert "0xF2A01000, 0xF2A02000, 0xF2A11000, 0xF2A12000, 0xF2A21000," in maquina
    assert "sysbus_mmio_map_overlap(SYS_BUS_DEVICE(d), 0, clkgen[i], -500);" in maquina
    assert 'a6k_regfile("io-f0", 0xF0000000, 0x08000000);' in maquina
    assert "a6k_regfile_ex(name, base, size, NULL, NULL, -1000" in maquina
    regfile = REGFILE.read_text(errors="replace")
    assert "if (s->clkgen && w == 0x004) {" in regfile and "v |= 1;" in regfile
    assert "} else if (s->clkgen && w == 0x030) {" in regfile and "v = 0;" in regfile


def test_parche_baja_la_trampa_por_debajo_de_todo() -> None:
    """La trampa del tema 19 iba a −1 y se comía los modelos a −500 y −1000."""
    parche = PARCHE.read_text(errors="replace")
    assert "#define A6K_TRAMPA_PRIO     INT32_MIN" in parche
    assert "&s->trampa, A6K_TRAMPA_PRIO);" in parche
    anadidas = [ln for ln in parche.splitlines()
                if ln.startswith("+") and not ln.startswith("+++")]
    assert not [ln for ln in anadidas if "&s->trampa, -1)" in ln]
    # INT32_MIN queda por debajo de io-f0 (−1000) y de clkgen (−500)
    assert -(2 ** 31) < -1000 and -(2 ** 31) < -500


def test_parche_vigila_las_ventanas_de_registro_basura() -> None:
    """`vigila` anota (sin abortar) los accesos que caen en las ventanas catch-all."""
    parche = PARCHE.read_text(errors="replace")
    assert 'DEFINE_PROP_BOOL("vigila", CXDRegfileState, vigila, false),' in parche
    assert 'qdev_prop_set_bit(d, "vigila", true);' in parche
    assert "static bool a6k_regfile_vigila;" in parche
    assert "a6k_regfile_ex(name, base, size, NULL, NULL, -1000, a6k_regfile_vigila)" in parche
    assert "a6k_regfile_vigila = true;" in parche
    # la línea de traza es la misma que cuenta tools/traza.py (`ev=mmio_sin_mapear`)
    assert 'a6k_traza("mmio_sin_mapear"' in parche
    # y NO aborta: la cámara sí decodifica esas ventanas
    assert "MEMTX_DECODE_ERROR" not in parche.split("cxd90014_regfile.c", 1)[-1]


@pytest.mark.skipif(not (MEDICION / "antes/maquina.trazas").exists(),
                    reason="falta la sesión de medición (no versionada)")
def test_medicion_antes_despues() -> None:
    """45 s de reanudación del 4.20: antes el bucle de lock; después, cero accesos al bloque."""
    def cuenta(ruta: Path) -> dict[tuple[int, int], int]:
        salida: dict[tuple[int, int], int] = {}
        for linea in ruta.read_text(errors="replace").splitlines():
            m = re.search(r"pa=0x([0-9a-f]+) pc=0x([0-9a-f]+) n=(\d+)", linea)
            if m:
                clave = (int(m.group(1), 16), int(m.group(2), 16))
                salida[clave] = max(salida.get(clave, 0), int(m.group(3)))
        return salida

    antes = cuenta(MEDICION / "antes/maquina.trazas")
    despues = cuenta(MEDICION / "despues/maquina.trazas")
    assert antes[(0xF2A01004, READL)] > 1_000_000      # MEDIDO: 129 658 880
    assert (0xF2A01004, READL) not in despues          # el generador de reloj ya no se tapa
    assert not [pa for pa, _ in despues if pa >> 12 == 0xF2A01]
    assert sum(despues.values()) < 10_000              # ya solo quedan decenas de accesos
