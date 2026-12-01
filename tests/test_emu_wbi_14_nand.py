"""Tema 14 de EMU-WBI-100: NAND, FTL y MuMin — condiciones de error y /setting.

Todo lo que se comprueba aquí sale de bytes que están en disco:

* `analysis/camera-extract/rootfs/kmod/nand.ko` (MuMin + muminblk, SHA 2169b84d…,
  el mismo módulo que la cámara tiene cargado: sus `muminblk_request` 0x3f01f1e0,
  `mumin_ext_read_scts` 0x3f036174 y `boss_init` 0x3f037c48 en
  `analysis/camera-dumps/senser-shell-20261020-180946/shell.txt` son base+0x1e0,
  base+0x17174 y base+0x18c48),
* `analysis/camera-extract/rootfs/kmod/lld.ko` (la tabla que traduce el código del
  ARM7 al error de lld),
* `analysis/camera-dumps/nand-20261020/dev_nflasha2.bin` (`/setting` de la cámara).

Nada de esto toca la cámara ni necesita QEMU salvo la última prueba, que solo
corre con `A6000_EMU_RUN=1`.
"""

from __future__ import annotations

import os
import struct
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
KMOD = ROOT / "analysis/camera-extract/rootfs/kmod"
SETTING = ROOT / "analysis/camera-dumps/nand-20261020/dev_nflasha2.bin"
SYS = str(ROOT / "scripts/emu/maquina")
if SYS not in sys.path:
    sys.path.insert(0, SYS)


# ---------------------------------------------------------------- ARM helpers

MVN = {"r0": 0, "r1": 1, "r2": 2, "r3": 3}


def imm12(word: int) -> int:
    """Value of an ARM data-processing immediate (`imm8 ror 2*rot`)."""
    imm8, rot = word & 0xFF, (word >> 8) & 0xF
    return ((imm8 >> (2 * rot)) | (imm8 << (32 - 2 * rot))) & 0xFFFFFFFF if rot else imm8


def mvn_imm(word: int) -> int:
    return ~imm12(word) & 0xFFFFFFFF


def mov_imm_rd(word: int) -> tuple[int, int]:
    return (word >> 12) & 0xF, imm12(word)


def relocs(elf) -> dict[tuple[str, int], str]:
    """{(sección destino, offset): nombre del símbolo} de un .ko."""
    from elftools.elf.relocation import RelocationSection

    symtab = elf.get_section_by_name(".symtab")
    out = {}
    for section in elf.iter_sections():
        if not isinstance(section, RelocationSection):
            continue
        target = elf.get_section(section["sh_info"]).name
        for rel in section.iter_relocations():
            out[(target, rel["r_offset"])] = symtab.get_symbol(rel["r_info_sym"]).name
    return out


def ko(path: Path):
    from elftools.elf.elffile import ELFFile

    if not path.is_file():
        pytest.skip(f"falta {path.relative_to(ROOT)}")
    return ELFFile(path.open("rb"))


def cstring(elf, section: str, offset: int) -> str:
    data = elf.get_section_by_name(section).data()
    return data[offset:data.index(b"\0", offset)].decode("latin-1")


def literal(elf, addr: int) -> int:
    return struct.unpack_from("<I", elf.get_section_by_name(".text").data(), addr)[0]


# --------------------------------------------------------- 1. BUG de nand.ko


def test_el_bug_de_muminblk_solo_salta_con_el_error_65537():
    """muminblk.c:185: `if (err == -65537) BUG();` con err = mumin_ext_read/write_scts."""
    elf = ko(KMOD / "nand.ko")
    text = elf.get_section_by_name(".text").data()
    rel = relocs(elf)

    assert struct.unpack_from("<I", text, 0x3F4)[0] == 0xE3E03801          # mvn r3, #0x10000
    assert mvn_imm(struct.unpack_from("<I", text, 0x3F4)[0]) == 0xFFFEFFFF == -65537 & 0xFFFFFFFF
    assert struct.unpack_from("<I", text, 0x3F8)[0] == 0xE1550003          # cmp r5, r3
    assert struct.unpack_from("<I", text, 0x3FC)[0] == 0x1A000002          # bne 0x40c
    assert struct.unpack_from("<I", text, 0x404)[0] == 0xE3A010B9          # mov r1, #0xb9 = 185
    assert rel[(".text", 0x408)] == "__bug"                                # bl __bug
    assert cstring(elf, ".rodata.str1.1", literal(elf, 0x480)).endswith(
        "Etools-NAND_131H/driver/muminblk/muminblk.c")
    # los dos errores que se imprimen justo antes vienen de los bytes de siempre
    assert cstring(elf, ".rodata.str1.1", literal(elf, 0x470)).endswith(
        "muminblk_transfer() failed : err = %d\n")


def test_el_otro_bug_es_el_limite_del_sg_del_ldec():
    """mumin_lzp.c:346: el BUG del camino LDEC (longitud de la lista SG)."""
    elf = ko(KMOD / "nand.ko")
    text = elf.get_section_by_name(".text").data()

    assert struct.unpack_from("<I", text, 0x20A8)[0] == 0xE300115A          # movw r1, #0x15a = 346
    assert relocs(elf)[(".text", 0x20B0)] == "__bug"
    assert cstring(elf, ".rodata.str1.1", literal(elf, 0x24C0)).endswith(
        "Etools-NAND_131H/driver/muminblk/mumin_lzp.c")


# ------------------------------------------------------ 2. tabla de errores lld


def test_lld_traduce_el_codigo_del_arm7_igual_que_la_camara():
    """lld .rodata+0: 35 palabras, índice = resultado del ARM7 − 11."""
    elf = ko(KMOD / "lld.ko")
    tabla = struct.unpack_from("<35I", elf.get_section_by_name(".rodata").data(), 0)
    assert tabla == (
        0xFFFDFFFA, 0xFFFDFFFB, 0xFFFDFFF0, 0xFFFFD8EF, *([0] * 16),
        0xFFFDFFFF, 0xFFFDFFFF, 0xFFFDFFFF, 0xFFFDFFF8, 0xFFFDFFF9, 0xFFFFD8ED,
        0, 0, 0, 0xFFFFD8EC, 0xFFFFD8EC, 0xFFFFD8EC, 0xFFFFD8EC, 0xFFFFD8EC, 0xFFFFD8EC)
    # índice y cota: sub r0, r0, #0xb; cmp r0, #0x22; movhi r0, #0
    text = elf.get_section_by_name(".text").data()
    assert struct.unpack_from("<I", text, 0x2164)[0] == 0xE240000B
    assert struct.unpack_from("<I", text, 0x2168)[0] == 0xE3500022
    assert struct.unpack_from("<I", text, 0x216C)[0] == 0x83A00000


# ------------------------------------------------------------- 3. /setting


def test_la_geometria_del_setting_es_la_de_la_camara():
    import mknand_synth as M

    assert M.geometry(0xD00000) == (3, 830, 12)          # (sectores FAT, clusters, bits)
    for tamaño, esperado in ((0x500000, (1, 318)), (0x600000, (2, 382)),
                             (0x1400000, (4, 1278))):
        grasa, clusters, _ = M.geometry(tamaño)
        assert (grasa, clusters) == esperado
    imagen = bytes(M.blank_fat(0xD00000).image)
    bps, spc, reservados, fats, raiz, total16 = struct.unpack_from("<HBHBHH", imagen, 11)
    assert (bps, spc, reservados, fats, raiz, total16) == (512, 32, 1, 1, 512, 26624)
    assert imagen[21] == 0xF8 and imagen[510:512] == b"\x55\xaa"
    assert struct.unpack_from("<H", imagen, 22)[0] == 3


def test_el_setting_de_la_camara_llena_esta_lleno():
    """/setting de la cámara: 830 clusters de 16 KiB, 496 usados, 334 libres."""
    if not SETTING.is_file():
        pytest.skip("falta el volcado de /setting de la cámara")
    import mknand_synth as M

    volcado = SETTING.read_bytes()
    assert M.setting_usage(volcado) == (830, 496, 334)
    ficheros = M.vfat_files(SETTING)
    assert sum(len(datos) for datos in ficheros.values()) == 7_855_142
    for nombre in ("psd.bin", "facedmy.bin", "init_bk.bak", "kemco.txt", ".hasp", ".etools"):
        assert nombre in ficheros, nombre
    assert [n for n in ficheros if n.startswith("facerec")] == [f"facerec{i}.bin" for i in range(8)]


def test_el_hueco_de_setting_lo_fija_el_volcado_no_la_sintesis_a_secas():
    """Sin `--setting-dump` el hueco libre es 288 clusters mayor: más permisivo."""
    import mknand_synth as M

    seco = bytes(M.blank_fat(0xD00000).image)
    assert M.setting_usage(seco)[2] == 830                          # 13,6 MB vacíos
    if not SETTING.is_file():
        pytest.skip("falta el volcado de /setting de la cámara")
    camara = M.setting_usage(SETTING.read_bytes())
    assert camara[2] == 334


# ------------------------------------------------ 4. el modelo no es permisivo


def _maquina() -> Path | None:
    raiz = Path(os.environ.get("A6000_COMPLETO") or Path.home() / ".cache/a6000-emu/completo")
    qemu = raiz / "a6000-qemu/qemu/build/qemu-system-arm"
    return raiz / "a6000-qemu" if qemu.is_file() else None


def _arranca(maquina: Path, nand: Path, log: Path, fallos: str | None, espera: bytes) -> str:
    """Arranca nand.ko (initrd de aprovisionamiento) y devuelve la UART hasta `espera`."""
    firmware = maquina / "firmware/unpacked/firmware.tar_unpacked/0700_part_image/dev"
    kernel = firmware / "nflasha3_unpacked_unpacked/vmlinux.bin"
    initrd = maquina / "provision/prov.cpio"
    for ruta in (kernel, initrd):
        if not ruta.is_file():
            pytest.skip(f"falta {ruta}")
    orden = [str(maquina / "qemu/build/qemu-system-arm"),
             "-M", f"sony-a6000,debug-console=on,audiodev=snd0,nand={nand}"]
    if fallos:
        orden += ["-global", f"cxd90014-nand.fallos={fallos}"]
    orden += ["-audiodev", "none,id=snd0", "-m", "1G",
              "-kernel", str(kernel), "-initrd", str(initrd),
              "-display", "none", "-serial", "null", "-serial", "null",
              "-serial", f"file:{log}", "-monitor", "none"]
    proceso = subprocess.Popen(orden, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(90):
            if log.is_file() and espera in log.read_bytes():
                break
            if proceso.poll() is not None:
                break
            subprocess.run(["sleep", "1"], check=True)
    finally:
        proceso.terminate()                 # matar por PID, nunca pkill
        proceso.wait(timeout=30)
    return log.read_text("latin-1") if log.is_file() else ""


@pytest.mark.skipif(os.environ.get("A6000_EMU_RUN") != "1",
                    reason="lanza QEMU (A6000_EMU_RUN=1 y >= 2500 MB libres)")
def test_un_fallo_de_lectura_llega_al_invitado_como_en_la_camara(tmp_path):
    """El mismo chip que devuelve 12 da en MuMin el mismo número que daría en la cámara.

    Sin `fallos` la NAND borrada se formatea y salen las particiones; con
    `fallos=read:*:*:12` el montaje falla con el código propio de MuMin que
    imprime el nand.ko de la cámara (`mumin_mount() failed...[-65539]`,
    medido en el informe §4). El texto y el número los pone el módulo de la
    cámara, no el emulador.
    """
    maquina = _maquina()
    if maquina is None:
        pytest.skip("falta el emulador montado (scripts/emu/montar.sh)")
    limpia = _arranca(maquina, tmp_path / "limpia.nand", tmp_path / "limpia.log", None, b"nflasha0")
    assert "nflasha0" in limpia, limpia[-1500:]
    rota = _arranca(maquina, tmp_path / "rota.nand", tmp_path / "rota.log",
                    "read:*:*:12", b"err = -")
    assert "mumin_mount() failed...[-65539]" in rota, rota[-1500:]
    assert "nflasha0" not in rota
