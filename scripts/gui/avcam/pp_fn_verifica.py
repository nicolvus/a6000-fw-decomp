#!/usr/bin/env python3
"""Modo de verificación FN-PP-1 (emulador): PP1→PP2→PP3→PP1→PP2 sobre el av-cam REAL de un CFW, en la LIRO VM.
Cada paso entrega el LIRO 0x4066 del perfil (desempaquetador + gancho de tono REALES) y ejecuta la rutina de LUT del núcleo (`0x43854718`, la que
llama a los ganchos de Film `0x438548B0` y a `pp_curve`) como una tarea de la VM, como hace la tarea de imagen. Veredicto por paso: completa o no,
y si el gancho de Film `0x43FB8064` sigue intacto. Uso: pp_fn_verifica.py AV-CAM.BIN   (sácalo con avcam_fuente.py TAR_O_DAT SALIDA); sale 1 si algún paso falla.
Límite: la imagen en vivo, el sensor y el ISP no están emulados; solo se ejercita la ruta de curva de tono."""
from __future__ import annotations

import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import liro_vm as L  # noqa: E402
import puente as P  # noqa: E402
from keystone import KS_ARCH_ARM, KS_MODE_THUMB, Ks  # noqa: E402
from unicorn import UC_HOOK_CODE  # noqa: E402

LUT, GANCHO_FILM, TOP = 0x43854718, 0x43FB8064, 0x43FB8EE0
SITIOS = {0x43853226: "sitio1", 0x4385392E: "sitio2", 0x43853C8E: "sitio3", 0x43FB75B8: "pp_curve"}
PERFILES = (("PP1 Movie", 4), ("PP2 Still", 5), ("PP3 ITU709", 3), ("PP1 Movie", 4), ("PP2 Still", 5), ("PP3 ITU709", 3))


class Verificador:
    def __init__(self, avcam: Path) -> None:
        self.vm, _ = P.arranca(avcam)
        self.ks, self.n, self.hits = Ks(KS_ARCH_ARM, KS_MODE_THUMB), 0x300, {}
        self.vm.uc.hook_add(UC_HOOK_CODE, lambda uc, a, s, _: a in SITIOS and self.hits.__setitem__(SITIOS[a], self.hits.get(SITIOS[a], 0) + 1))

    def liro_4066(self, sel: int) -> None:
        body = bytearray(0x36)
        body[0], body[0x1A] = 5, sel
        struct.pack_into("<HI", body, 2, 0x4066, 0x80000010)
        body[0x17 + 1], body[0x17 + 3], body[0x17 + 5], body[0x17 + 6] = 1, sel, 4, 1
        self.entrega(bytes(body))

    def entrega(self, body: bytes) -> None:
        """Entrega un LIRO 0x4066 (0x36 B con cabecera) a la cola de CamMgr del av-cam."""
        vm = self.vm
        m = vm.malloc(0x80) + 12
        vm.uc.mem_write(m - 12, bytes.fromhex("000000000100000002000200"))
        vm.uc.mem_write(m, bytes(body))
        vm.msz[m] = len(body)
        L.entrega(vm, 0x30001, m)
        L.planifica(vm, 30_000_000)

    def lut(self, modo: int = 1, gamma: int = 0x0A) -> tuple[bool, dict]:
        vm = self.vm
        cfg, ctx, ajustes, flag, code = (vm.malloc(n) for n in (0x400, 0x3000, 0x100, 16, 0x100))
        for a, n in ((cfg, 0x400), (ctx, 0x3000), (ajustes, 0x100), (flag, 16)):
            vm.uc.mem_write(a, bytes(n))
        vm.uc.mem_write(cfg + 0x51, bytes([modo, 0, gamma]))
        mov = lambda r, v: f"movw {r}, #{v & 0xFFFF}; movt {r}, #{v >> 16};"
        asm = f"push {{r4, lr}}; {mov('r0', cfg)} {mov('r1', ajustes)} {mov('r2', ctx)} movs r3, #0; {mov('r4', LUT | 1)} blx r4; {mov('r1', flag)} movs r2, #1; str r2, [r1]; pop {{r4, pc}}"
        vm.uc.mem_write(code, bytes(self.ks.asm(asm, code & ~1)[0]))
        self.hits.clear()
        self.n += 1
        L.crea_tarea(vm, self.n, f"lut{self.n}", code | 1, 0, 0).estado = "lista"
        L.planifica(vm, 60_000_000)
        return bool(struct.unpack("<I", bytes(vm.uc.mem_read(flag, 4)))[0]), dict(self.hits)

    def gancho(self) -> str:
        return bytes(self.vm.uc.mem_read(GANCHO_FILM, 4)).hex()


def main(avcam: Path) -> int:
    v = Verificador(avcam)
    gancho0, fallos = v.gancho(), 0
    print(f"av-cam {avcam.name}: gancho de Film inicial {gancho0}")
    for nombre, sel in PERFILES:
        v.liro_4066(sel)
        ok, hits = v.lut()
        intacto = v.gancho() == gancho0
        fallos += not (ok and intacto)
        print(f"  {nombre:11s} LUT {'completa' if ok else 'NO COMPLETA':11s} gancho {'intacto' if intacto else 'PISADO ' + v.gancho()} ganchos de tono {hits}")
    print("VEREDICTO:", "OK" if not fallos else f"FALLA ({fallos} pasos)")
    return 1 if fallos else 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1])))
