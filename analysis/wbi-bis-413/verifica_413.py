"""Verifica un tar BIS de Film/PP (4.13, 4.15…) sobre el BIS del 4.11 antes de la escalera: miembros, cabecera invl,
memclr, im.elf de Sony, `image_cmn_169.uxc` de fábrica (G111 §7: todo `.uxc` reescrito ha colgado la cámara; la WBI del
4.13 entra en bucle al pintar la primera vista) y la maquinaria BIS del userland (mismas comprobaciones que verifica_411).
Uso: .venv/bin/python analysis/wbi-bis-413/verifica_413.py [firmware.tar]"""

import importlib.util
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("v411", ROOT / "analysis/wbi-bis-20261128/verifica_411.py")
V = importlib.util.module_from_spec(spec)
spec.loader.exec_module(V)
from e25_27 import sums, tarball  # verifica_411 añade scripts/ a sys.path
from e25_27.tpzl import TpzlImage

PART, SUM = V.PART, V.SUM
CANDIDATO = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "build/wbi_propio/candidato-bis-413/firmware.tar"
SONY_USR = ROOT / "firmware/extracted/fw321/firmware.tar_unpacked" / (PART + "nflasha15_unpacked_unpacked")
SONY_IM = SONY_USR / "bin/im.elf"
UXC = "/share/app/image_cmn_169.uxc"


def main() -> None:
    base, bis = (tarball.parse(p.read_bytes())[0] for p in (V.CANDIDATO, CANDIDATO))
    assert [e.name for e in base] == [e.name for e in bis]
    cambios = {a.name for a, b in zip(base, bis, strict=True) if a.data != b.data}
    assert cambios == {PART + "nflasha3", PART + "nflasha15", SUM,
                       "0640_darwin/darwin_core.bin", "0641_darwin_sum/darwin.sum"}, cambios
    antes, despues = ({e.name: e.data for e in tar} for tar in (base, bis))
    assert despues[PART + "nflasha5"] == antes[PART + "nflasha5"] and despues[PART + "nflasha5"][:4] == b"invl"
    assert b"wbi_memclr=0x8029fdc8" in despues["0800_appli/setting/kemco.txt"]
    for dev in ("nflasha3", "nflasha5", "nflasha15"):
        assert sums.verify(despues[SUM].decode("ascii"), "dev/" + dev, despues[PART + dev])
    assert sums.verify(despues["0641_darwin_sum/darwin.sum"].decode("ascii"), "darwin_core.bin",
                       despues["0640_darwin/darwin_core.bin"])
    print("Miembros distintos del 4.11 BIS:", ", ".join(sorted(cambios)), "| nflasha5 invl y memclr intactos")
    with tempfile.TemporaryDirectory() as t:
        img = Path(t) / "usr.img"
        img.write_bytes(TpzlImage.parse(despues[PART + "nflasha15"]).decompressed())
        lee = lambda r: subprocess.check_output(["debugfs", "-R", f"cat {r}", str(img)], stderr=subprocess.PIPE)
        im, upm, obj, vista, arranque, uxc = (lee(r) for r in ("/bin/im.elf", "/kmod/upm.ko", "/lib/libObj.so",
                                                               "/lib/viewUnified2.so", "/lib/viewUnified8.so", UXC))
    assert uxc == (SONY_USR / UXC.lstrip("/")).read_bytes(), f"{UXC} modificado ({len(uxc)} B): iconos, CAM-394"
    print(f"{UXC} = Sony")
    assert im == SONY_IM.read_bytes()
    print("im.elf = Sony (sin el parche 0x9F44)")
    assert upm[0x34 + 0xCAA0:0x34 + 0xCAB0].hex() == "0c0052e31200001a0230a0e3183087e5"
    print("upm.ko: modo 12 publica AppBootBis=2")
    pat = bytes.fromhex("7b69022b21d1")
    assert obj.count(pat) == 1, obj.count(pat)
    print(f"libObj: guarda de teclas BIS presente (en {obj.find(pat):#x}; 4.11: 0x805966)")
    V.verifica_enganche_bis(vista)
    V.verifica_apagado_bis(obj, vista)
    V.verifica_scalarboot(arranque)
    print("OK: maquinaria BIS del userland intacta")


if __name__ == "__main__":
    main()
