#!/usr/bin/env python3
"""Paquete CFW con WBI propio: base Sony 3.21 + `/usr`, `nflasha3` y Darwin del pkg405 + `nflasha5` volcado de la cámara
tras completar la escalera SSBI (WBI1 + vector `_ssboot`, recortado a cabecera+datos+tabla de secciones). NO instala nada.
Antes, comprobar el volcado: scripts/wbi/escalera.py y scripts/wbi/upm_modulo.py (reports/film-pb-1-wbi-escalera-ssbi-20261128.md).
Con `-` en lugar del volcado el paquete va sin `nflasha5` (arranque en frío). `--memclr` apunta `wbi_memclr=` de
`kemco.txt` a una palabra del kernel que vale 1: el frío pone a cero las regiones `wbimem=` como el de fábrica (informe §2b).
Con `--bis`, se restaura `im.elf` de Sony y se escribe solo el bloque de cabecera `invl`.
Con `--lista` (una sola pasada, sin cámara): la WBI1 que la cámara selló con el 4.11 se adapta al tar ORIGEN
(derivado del 4.11; `-` = el propio 4.11) con scripts/wbi/wbi_parche.py, se empaqueta y se audita contra la base 4.11.
Uso: build_package_wbi_propio.py [--memclr] NFLASHA5_VOLCADO|- SALIDA VERSION
     build_package_wbi_propio.py --bis BASE_410.tar SALIDA VERSION
     build_package_wbi_propio.py --lista TAR_DERIVADO_411|- SALIDA VERSION
     build_package_wbi_propio.py --bis-cfw TAR_CFW SALIDA VERSION   (cuando --lista se niega: paquete para la escalera)
     build_package_wbi_propio.py --sellada-pc TAR_BIS NFLASHA5 SALIDA VERSION   (WBI1 sellada en el emulador sobre el
         tar BIS que la fabricó: analysis/emu-escalera-20261129)"""
import argparse
import hashlib
import json
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "scripts/wbi"))
from e25_05 import build_packages as B
from e25_27 import build, sums, tarball, tpzl

FW = ROOT / "firmware/extracted/fw321"
P405 = ROOT / "build/wbi_silent/pkg405/firmware.tar"
N = {k: f"0700_part_image/dev/nflasha{k}" for k in (3, 5, 15)}

SSBOOT_VECTOR = 0x800523BC  # cxd90014_cpu_resume_ssboot (stat 4); verificado con scripts/wbi/escalera.py
KEMCO, APPLI_SUM = "0800_appli/setting/kemco.txt", "0801_appli_sum/appli.sum"
# Palabra del kernel (vmlinux.bin en crudo en 0x80038000) que vale 1 en el fichero y en la RAM de las dos instantáneas.
MEMCLR_UNO = 0x8029FDC8


def kemco_memclr(text: bytes) -> bytes:
    """`wbi_memclr=` (warm.c wbi_memclr: borra wbimem= si la palabra apuntada vale 1) -> MEMCLR_UNO, misma longitud."""
    old, new = b"wbi_memclr=0x800210e8", b"wbi_memclr=0x%08x" % MEMCLR_UNO
    if text.count(old) != 1:
        raise ValueError("kemco.txt sin una única línea wbi_memclr=0x800210e8")
    return text.replace(old, new)


def wbi_member(dump: bytes) -> bytes:
    # Sólo una WBI1 sellada por la propia cámara (pm_finish tras WBI0). Re-firmar un `prof` como WBI1 deja el
    # vector _profile y la reanudación arranca en perfilado: es lo que dejó negro el 4.07.
    firma, n_sec, vector = dump[:4], struct.unpack_from("<I", dump, 4)[0], struct.unpack_from("<I", dump, 12)[0]
    if firma != b"WBI1" or vector != SSBOOT_VECTOR:
        raise ValueError(f"nflasha5 no sellado: firma {firma!r}, vector {vector:#x} (se exige WBI1 y {SSBOOT_VECTOR:#x})")
    data_size = struct.unpack_from("<I", dump, 24)[0]
    end = 262144 + data_size + n_sec * 32  # el WBI de Sony mide exactamente esto (42 293 120 B)
    return dump[:end]

def bis_member(wbi: bytes) -> bytes:
    if len(wbi) < 44 or wbi[:4] != b"WBI1" or struct.unpack_from("<I", wbi, 12)[0] != SSBOOT_VECTOR:
        raise ValueError("la cabecera BIS requiere un WBI1 sellado como plantilla")
    return (b"invl" + wbi[4:44]).ljust(0x40000, b"\0")


def restaura_im(particion: bytes) -> bytes:
    """Restaura cuatro bytes en el bloque asignado a im.elf, conservando todo el metadato ext2."""
    original = FW / "firmware.tar_unpacked" / (N[15] + "_unpacked_unpacked/bin/im.elf")
    sony = original.read_bytes()
    tp = tpzl.TpzlImage.parse(particion)
    ext2 = tp.decompressed()
    parche = 0x1F44  # VA 0x9F44 en el ELF.
    with tempfile.TemporaryDirectory() as t:
        img = Path(t) / "usr.img"
        img.write_bytes(ext2)
        comando = ["debugfs", "-R"]
        actual = subprocess.check_output([*comando, "cat /bin/im.elf", str(img)], stderr=subprocess.PIPE)
        if (len(actual) != len(sony) or actual[:parche] != sony[:parche]
                or actual[parche + 4:] != sony[parche + 4:]
                or actual[parche:parche + 4] != bytes.fromhex("01 20 70 47")
                or sony[parche:parche + 4] != bytes.fromhex("06 4b 80 b5")):
            raise ValueError("im.elf no coincide con Sony salvo en el parche de cuatro bytes")
        bloque = 1024 << struct.unpack_from("<I", ext2, 1024 + 24)[0]
        num = int(subprocess.check_output([*comando, f"bmap /bin/im.elf {parche // bloque}", str(img)],
                                          stderr=subprocess.PIPE))
        off = num * bloque + parche % bloque
        if not num or ext2[off:off + 4] != actual[parche:parche + 4]:
            raise ValueError("bmap no ubica los cuatro bytes de im.elf")
        corregida = ext2[:off] + sony[parche:parche + 4] + ext2[off + 4:]
        img.write_bytes(corregida)
        if subprocess.check_output([*comando, "cat /bin/im.elf", str(img)], stderr=subprocess.PIPE) != sony:
            raise ValueError("im.elf no se restauró íntegramente")
    dato, _ = tpzl.patch_decompressed(tp, corregida)
    return dato


def main(dump_path: Path | None, out: Path, version: str, memclr: bool = False, bis: bool = False) -> None:
    out.mkdir(parents=True, exist_ok=True)
    base_path = dump_path if bis else FW / "firmware.tar"
    if base_path is None or (bis and memclr):
        raise ValueError("--bis exige el tar del 4.10 con memclr")
    base = base_path.read_bytes()

    def mem(d: bytes) -> dict[str, bytes]:
        return {e.name: e.data for e in tarball.parse(d)[0]}

    s = mem(base)
    repl: dict[str, bytes | None]
    wbi: bytes | None
    particiones: tuple[int, ...]
    if bis:
        if b"wbi_memclr=0x%08x" % MEMCLR_UNO not in s[KEMCO]:
            raise ValueError("la base BIS no tiene memclr")
        wbi = bis_member(s[N[5]])
        repl = {N[15]: restaura_im(s[N[15]])}
        particiones = (5, 15)
    else:
        c = mem(P405.read_bytes())
        wbi = wbi_member(dump_path.read_bytes()) if dump_path else None
        repl = {k: c[k] for k in c if c[k] != s.get(k) and k in s and k not in (N[5], build.PART_SUM)}
        particiones = (3, 15, 5) if wbi else (3, 15)
    repl[N[5]] = wbi
    psum = s[build.PART_SUM].decode("ascii")
    for dev in particiones:
        data = repl.get(N[dev]) or s[N[dev]]
        psum, _ = sums.update(psum, f"dev/nflasha{dev}", data)
        assert sums.verify(psum, f"dev/nflasha{dev}", data)
    if not wbi:  # sin nflasha5: ud_wbi_drop deja la cabecera a cero y Loader3 arranca en frío
        lineas = psum.splitlines(keepends=True)
        psum = "".join(ln for ln in lineas if not ln.rstrip().endswith(",dev/nflasha5,"))
        assert len(psum.splitlines()) == len(lineas) - 1, "falta la línea de dev/nflasha5"
    repl[build.PART_SUM] = psum.encode("ascii")
    if memclr:
        kemco = kemco_memclr(repl.get(KEMCO) or s[KEMCO])
        asum, _ = sums.update((repl.get(APPLI_SUM) or s[APPLI_SUM]).decode("ascii"), "setting/kemco.txt", kemco)
        repl |= {KEMCO: kemco, APPLI_SUM: asum.encode("ascii")}
    _empaqueta(base, repl, particiones, out, version, memclr)
    print("wbi", len(wbi) if wbi else "sin", "memclr", memclr or bis, "reemplazados", sorted(repl))


def _empaqueta(base: bytes, repl: dict[str, bytes | None], particiones: tuple[int, ...], out: Path, version: str,
               memclr: bool = False) -> Path:
    def mem(d: bytes) -> dict[str, bytes]:
        return {e.name: e.data for e in tarball.parse(d)[0]}

    tar, _ = tarball.rebuild(base, repl)
    (out / "firmware.tar").write_bytes(tar)
    cfg = out / f"config-{version.replace('.', '')}.yaml"
    cfg.write_text(build._config_text((FW / "config.yaml").read_text(), version), encoding="utf-8")
    pkg = out / f"package-{version}"; pkg.mkdir(exist_ok=True)
    B.pack(cfg, out / "firmware.tar", FW / "updater.img", pkg)
    with tempfile.TemporaryDirectory() as t:
        B.unpack(pkg / "firmware_packed.dat", Path(t))
        got = mem((Path(t) / "firmware.tar").read_bytes())
        assert all(got.get(k) == v for k, v in repl.items())
        for dev in particiones:
            assert sums.verify(got[build.PART_SUM].decode("ascii"), f"dev/nflasha{dev}", got[N[dev]])
        if memclr:
            assert sums.verify(got[APPLI_SUM].decode("ascii"), "setting/kemco.txt", got[KEMCO])
    B.package_checksums(pkg)
    dat = pkg / "firmware_packed.dat"
    print("OK", dat, hashlib.sha256(dat.read_bytes()).hexdigest())
    return dat


DARWIN, DARWIN_SUM = "0640_darwin/darwin_core.bin", "0641_darwin_sum/darwin.sum"


def im_elf(particion: bytes) -> bytes:
    with tempfile.TemporaryDirectory() as t:
        img = Path(t) / "usr.img"
        img.write_bytes(tpzl.TpzlImage.parse(particion).decompressed())
        return subprocess.check_output(["debugfs", "-R", "cat /bin/im.elf", str(img)], stderr=subprocess.PIPE)


def bis_cfw(cfw: Path, out: Path, version: str, darwin: bool = True) -> Path:
    """Paquete BIS para un CFW cuyo /usr no admite `--lista` (ficheros que cambian de tamaño): el tar BIS del 4.11
    (cabecera `invl`, `memclr`, `im.elf` de Sony) con `nflasha3`, `nflasha15` y Darwin del CFW. La escalera de la
    cámara sella la WBI con ese /usr y con el DmmConfig.bin que haya en /setting."""
    import wbi_parche as W

    out.mkdir(parents=True, exist_ok=True)
    base = W.BASE_TAR.read_bytes()
    if W.sha256(base) != W.BASE_TAR_SHA:
        raise ValueError(f"{W.BASE_TAR} no es el tar BIS del 4.11")
    s, c = ({e.name: e.data for e in tarball.parse(d)[0]} for d in (base, cfw.read_bytes()))
    if s[N[5]][:4] != b"invl" or b"wbi_memclr=0x%08x" % MEMCLR_UNO not in s[KEMCO]:
        raise ValueError("la base no es BIS (sin invl o sin memclr)")
    sony = (FW / "firmware.tar_unpacked" / (N[15] + "_unpacked_unpacked/bin/im.elf")).read_bytes()
    if im_elf(c[N[15]]) != sony:
        raise ValueError("el CFW debe llevar /bin/im.elf de Sony: con el parche 0x9F44 el interruptor reabre la escalera")
    if not sums.verify(c[DARWIN_SUM].decode("ascii"), "darwin_core.bin", c[DARWIN]):
        raise ValueError("darwin.sum del CFW no cuadra con su darwin_core.bin")
    miembros = (N[3], N[15], DARWIN, DARWIN_SUM) if darwin else (N[3], N[15])  # sin Darwin: bisección con el del 4.11
    repl: dict[str, bytes | None] = {k: c[k] for k in miembros if c[k] != s[k]}
    psum = s[build.PART_SUM].decode("ascii")
    for dev in (3, 15):
        psum, _ = sums.update(psum, f"dev/nflasha{dev}", c[N[dev]])
    repl[build.PART_SUM] = psum.encode("ascii")
    return _empaqueta(base, repl, (3, 5, 15), out, version, memclr=True)


def lista(origen: Path | None, out: Path, version: str) -> None:
    """CFW con la WBI1 sellada por la cámara (4.11) adaptada a `origen` (tar derivado del 4.11; None = el propio 4.11),
    empaquetado y auditado en una pasada: sin volver a la cámara para la escalera ni para volcar nflasha5."""
    import audita_wbi as A
    import wbi_parche as W

    out.mkdir(parents=True, exist_ok=True)
    base = W.BASE_TAR.read_bytes()
    if W.sha256(base) != W.BASE_TAR_SHA:
        raise ValueError(f"{W.BASE_TAR} no es el tar que fabricó la WBI sellada (SHA-256 distinto)")
    nuevo = origen.read_bytes() if origen else base
    sb, sn = ({e.name: e.data for e in tarball.parse(d)[0]} for d in (base, nuevo))
    wbi_base = W.wbi_base()
    wbi, resumen = W.wbi_lista(sb, sn, wbi_base)
    psum, _ = sums.update(sn[build.PART_SUM].decode("ascii"), "dev/nflasha5", wbi)
    for d in (3, 7, 15, 16):  # las demás sumas las puso el constructor del tar de origen
        if not sums.verify(psum, f"dev/nflasha{d}", sn[f"0700_part_image/dev/nflasha{d}"]):
            raise ValueError(f"part.sum del origen no cuadra con nflasha{d}")
    repl: dict[str, bytes | None] = {N[5]: wbi, build.PART_SUM: psum.encode("ascii")}
    dat = _empaqueta(nuevo, repl, (5,), out, version)
    with tempfile.TemporaryDirectory() as t:
        (Path(t) / "wbi").write_bytes(wbi_base)
        a, ref = A.audita(dat), A.audita(W.BASE_DAT, Path(t) / "wbi")
    informe = {"parche": resumen, "fallos": A.fallos(a, ref), "diferencias_con_base_411": A.comparar(a, ref)}
    (out / "auditoria-lista.json").write_text(json.dumps(informe, indent=1, ensure_ascii=False, default=str))
    print(A.resumen(a))
    print("parche:", {k: v for k, v in resumen.items() if k != "pa"})
    if informe["fallos"]:
        raise ValueError("auditoría de la WBI lista: " + "; ".join(informe["fallos"]))
    print("WBI lista auditada: 0 fallos", out / "auditoria-lista.json")


def sellada_pc(bis_tar: Path, volcado: Path, out: Path, version: str) -> Path:
    """El tar BIS con `nflasha5` = la WBI1 que selló la escalera del emulador con ese mismo tar (recortada como la de
    Sony) y `part_image.sum` al día. Es lo que dejaría la cámara tras su escalera; se audita el paquete resultante."""
    import audita_wbi as A

    out.mkdir(parents=True, exist_ok=True)
    base = bis_tar.read_bytes()
    s = {e.name: e.data for e in tarball.parse(base)[0]}
    if s[N[5]][:4] != b"invl":
        raise ValueError("el tar no es BIS (nflasha5 sin cabecera invl)")
    import injerta_bateria
    import wbi_parche

    # el PC no modela el sub-micro: la batería inventada en `upm` hace apagar a la cámara tras reanudar (CAM-418, 4.19);
    # se injerta el estado de batería de la WBI genuina de la cámara (scripts/wbi/injerta_bateria.py)
    wbi, _ = injerta_bateria.injerta(wbi_member(volcado.read_bytes()), wbi_parche.carga_volcado())
    psum, _ = sums.update(s[build.PART_SUM].decode("ascii"), "dev/nflasha5", wbi)
    dat = _empaqueta(base, {N[5]: wbi, build.PART_SUM: psum.encode("ascii")}, (5,), out, version)
    a = A.audita(dat)
    fallos = A.fallos(a, None)
    (out / "auditoria-sellada-pc.json").write_text(json.dumps({"fallos": fallos, "resumen": A.resumen(a)}, indent=1,
                                                              ensure_ascii=False))
    print(A.resumen(a))
    if fallos:
        raise ValueError("auditoría de la WBI sellada en el PC: " + "; ".join(fallos))
    print("WBI sellada en el PC auditada: 0 fallos", out / "auditoria-sellada-pc.json")
    return dat


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    modos = cli.add_mutually_exclusive_group()
    modos.add_argument("--memclr", action="store_true")
    modos.add_argument("--bis", action="store_true")
    modos.add_argument("--lista", action="store_true", help="WBI1 sellada del 4.11 adaptada al tar ORIGEN (- = el 4.11)")
    modos.add_argument("--bis-cfw", action="store_true", help="tar BIS del 4.11 con nflasha3/15 y Darwin del tar ORIGEN (escalera)")
    modos.add_argument("--sellada-pc", metavar="NFLASHA5", type=Path,
                       help="WBI1 sellada en el emulador; ORIGEN = el tar BIS que la fabricó")
    cli.add_argument("--darwin-411", action="store_true", help="con --bis-cfw: conserva el Darwin del 4.11")
    cli.add_argument("origen")
    cli.add_argument("salida", type=Path)
    cli.add_argument("version")
    args = cli.parse_args()
    origen = None if args.origen == "-" else Path(args.origen)
    if args.sellada_pc:
        sellada_pc(Path(args.origen), args.sellada_pc, args.salida, args.version)
    elif args.lista:
        lista(origen, args.salida, args.version)
    elif args.bis_cfw:
        bis_cfw(Path(args.origen), args.salida, args.version, darwin=not args.darwin_411)
    else:
        main(origen, args.salida, args.version, args.memclr, args.bis)
