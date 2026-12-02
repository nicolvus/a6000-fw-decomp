#!/usr/bin/env python3
"""Cadena FN-PP-1 completa en el emulador: selección de perfil (la acción que dispara el selector PP del menú Fn) → `libObj` REAL (Action + conversor
CamMsgConv `0x9BBB5C`, Unicorn) → LIRO 0x4066 de 0x36 B → av-cam REAL (LIRO VM) → rutina de LUT con los ganchos de Film y de tono.
Uso: pp_fn_cadena.py LIBOBJ.so AV-CAM.BIN   (la `libObj` y el av-cam de un mismo CFW; sale 1 si algún paso falla).
Límites: la franja Fn (`viewUnified*`) solo se simula en el arnés de la interfaz (que escribe el selector `0x107031c` y no entrega la orden); aquí se invoca la acción
que esa escritura provoca. NVRAM de fábrica (`pp_factory`); sin sensor/ISP."""
from __future__ import annotations

import json
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path[:0] = [str(HERE), str(HERE.parent), str(ROOT / "scripts")]
import pp_factory  # noqa: E402
from g22.sim.armlib import Lib, Machine  # noqa: E402
from pp_fn_verifica import PERFILES, Verificador  # noqa: E402

BASE = 0x20000000
IDS = json.loads((ROOT / "analysis/gui/isp/pp_ids.json").read_text())["ids"]
IDMAP = {x: (p, i) for p, r in enumerate(IDS) for i, x in enumerate(r)}
# índice de parámetro de la app (K(i), pp_menu_spec) → posición en la tabla PARAMID_PP_* 371–401 que lee el conversor (claves 0x9673+j; G17 §fase 1, INFERENCIA fuerte)
APP_A_PARAMID = (0, 1, 2, 3, 4, 5, 6, 18, 16, 17, 15, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 7, 8, 9, 10, 11, 12, 13, 14)
PERFIL_SEL = {4: 0, 5: 1, 3: 2}      # selector de gamma de cada paso → perfil PPn-1 (PP1 Movie, PP2 Still, PP3 ITU709 de fábrica)


class LibObjSim:
    def __init__(self, so: Path) -> None:
        self.m = m = Machine()
        m.automap = True
        Lib(m, so.read_bytes(), BASE)
        self.this = m.alloc(0x3000)
        m.call(BASE + 0x4A9A56, self.this)
        self.req, self.cur, self.params, self.msgs, self.sent = 0, 9, {}, {}, []
        ov, A = m.overrides, lambda x: (BASE + x) & ~1
        for f in (0x4DF3B4, 0x4DF2C2, 0x4DF2EA, 0x4DF26A, 0x4DF27C, 0x42ABCC, 0x42ABA8, 0x4A5914, 0x4A5836):
            ov[A(f)] = lambda mm: 0
        ov[A(0x42067C)] = lambda mm: 1
        ov[A(0x42AC00)] = self._getparam
        ov[A(0x4BCC54)] = lambda mm: self.sent.append(self.last) or 0
        h = m.handlers
        ov[A(0xDD5F4)] = self._bk_read          # PLT de BackupManager::Bkup_Read / Bkup_Write (no tienen stub por nombre en el cargador)
        ov[A(0xDD874)] = lambda mm: 0
        h["MWF::ObjMsg::ObjMsg(unsigned int, unsigned int)"] = self._new
        h["MWF::ObjMsg::AddParam(unsigned int, MWF::Param const&)"] = self._add
        h["MWF::ObjMsg::GetParam(unsigned int) const"] = self._getp
        h["MWF::ObjMsg::GetMessageId() const"] = lambda mm: self.msgs[mm.reg(0)]["id"]
        h["MWF::ObjMsg::GetCategoryId() const"] = lambda mm: self.msgs[mm.reg(0)]["cat"]
        h["osal_valloc_msg_wait"] = h["osal_valloc_msg"] = lambda mm: m.alloc(0x200) + 0x20
        for n in set(m.stubs.values()):
            if "ParamStd_Template" in n and "::ParamStd_Template(" in n:
                h[n] = lambda mm: self.params.__setitem__(mm.reg(0), mm.reg(1))
            elif "ParamStd_Template" in n and "GetValue" in n:
                h[n] = lambda mm: self.params.get(mm.reg(0), 0)

    def _bk_read(self, mm):
        eid = mm.reg(0)
        if eid in IDMAP:
            mm.uc.mem_write(mm.reg(1), bytes([pp_factory.perfil(IDMAP[eid][0])[IDMAP[eid][1]] & 0xFF]))
        else:
            mm.uc.mem_write(mm.reg(1), bytes([self.cur]))     # elemento del perfil actual [this+0xf8c]
        return 0

    def _getparam(self, mm):
        if mm.reg(1) == 0x274:
            mm.uc.mem_write(mm.reg(2), struct.pack("<I", self.req))
            return 0
        return 1

    def _new(self, mm):
        self.last = mm.reg(0)
        self.msgs[self.last] = {"cat": mm.reg(1), "id": mm.reg(2), "params": {}}

    def _add(self, mm):   # clave del orden PARAMID_PP_* (0x9673 + i): los ids de Backup de `this+0x370` no son las claves del mensaje
        p = self.msgs[mm.reg(0)]["params"]
        p[0x9673 + APP_A_PARAMID[len(p)]] = self.params.get(mm.reg(2), 0)

    def _getp(self, mm):
        v = self.msgs[mm.reg(0)]["params"].get(mm.reg(1))
        if v is None:
            return 0
        a = self.m.alloc(16)
        self.params[a] = v
        return a

    def liro_4066(self, perfil: int) -> bytes:
        """Selecciona `perfil` (Action real) y devuelve el LIRO 0x4066 que `SequenceSetPictureProfile` construiría (conversor real)."""
        m = self.m
        self.req, self.sent = perfil, []
        m.call(BASE + 0x4C0A78, self.this, 0x7E000000)
        assert self.sent, f"el Action no envía la orden (perfil {perfil})"
        self.cur = perfil
        buf = m.alloc(0x80)
        m.uc.mem_write(buf, bytes(0x80))
        m.call(BASE + 0x9BBB5C, 0x4066, self.sent[-1], buf, 0)
        out = bytearray(m.uc.mem_read(buf, 0x36))
        struct.pack_into("<I", out, 4, 0x80000010)
        return bytes(out)


def main(libobj: Path, avcam: Path) -> int:
    lib, v = LibObjSim(libobj), Verificador(avcam)
    gancho0, fallos = v.gancho(), 0
    print(f"libObj {libobj.parent.parent.name}/{libobj.name} + av-cam {avcam.name}: gancho de Film inicial {gancho0}")
    for nombre, sel in PERFILES:
        msg = lib.liro_4066(PERFIL_SEL[sel])
        assert msg[0x1A] in (3, 4, 5), f"selector de gamma inesperado {msg[0x1A]}"
        v.entrega(msg)
        ok, hits = v.lut()
        intacto = v.gancho() == gancho0
        fallos += not (ok and intacto)
        print(f"  {nombre:11s} selector gamma {msg[0x1A]} | LUT {'completa' if ok else 'NO COMPLETA':11s} gancho {'intacto' if intacto else 'PISADO ' + v.gancho()} {hits}")
    print("VEREDICTO:", "OK" if not fallos else f"FALLA ({fallos} pasos)")
    return 1 if fallos else 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1]), Path(sys.argv[2])))
