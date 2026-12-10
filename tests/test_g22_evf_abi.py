"""G22 fila 14 — ABI de `MWF::ObjMsg` (fw 3.21) demostrada ejecutando los bytes, sin QEMU.

Ejecuta con unicorn el código real de `libMWF.so`: construye `ObjMsg(0x3400, 0x200b)` con el
constructor del firmware, lee categoría e id con los accesores exportados y comprueba en memoria:

1. el envoltorio mide 8 B y su palabra 0 es el puntero al cuerpo (no la categoría), así que
   `((unsigned *)msg)[0]`/`[1]` no son categoría/id;
2. la categoría y el id viven en el cuerpo del montón (+4 y +8) y el cuerpo se pide con
   `operator new(0x38)`: el contenido no está en el envoltorio y copiar sus bytes solo copia punteros;
3. un `ObjMsg` sin cuerpo devuelve categoría 0 sin asignar;
4. `operator=` comparte el cuerpo y hace `hold()` (contador), no copia el contenido.

Límite declarado: las llamadas internas de libMWF pasan por su PLT y aquí se resuelven con dobles
(no se emula el cargador dinámico ni las tablas de `MWF::Param`, cuyo GOT no está reubicado en el
fichero); lo ejecutado es el código de `ObjMsg`/`ObjMsgBody` que decide la ABI.
"""

from __future__ import annotations

from pathlib import Path

import pytest

pytest.importorskip("unicorn")
from unicorn import UC_ARCH_ARM, UC_HOOK_CODE, UC_MODE_THUMB, Uc
from unicorn.arm_const import (
    UC_ARM_REG_LR,
    UC_ARM_REG_PC,
    UC_ARM_REG_R0,
    UC_ARM_REG_R1,
    UC_ARM_REG_R2,
    UC_ARM_REG_SP,
)

RAIZ = Path(__file__).resolve().parents[1]
LIB = (
    RAIZ
    / "firmware/extracted/fw321/firmware.tar_unpacked/0700_part_image/dev"
    / "nflasha15_unpacked_unpacked/lib/libMWF.so"
)
necesita_fw = pytest.mark.skipif(not LIB.is_file(), reason="libMWF.so de Sony ausente")

# Direcciones del fichero (VA == desplazamiento en el primer LOAD), citadas sin el bit Thumb.
OBJMSG_CTOR = 0x20854
OBJMSG_CTOR_CATID = 0x2096C
OBJMSG_ASSIGN = 0x20886
OBJMSG_GET_CAT = 0x209AC
OBJMSG_GET_ID = 0x209D0
OBJMSG_GET_BODY = 0x2090E
SET_CATE_ID = 0x2093C
BODY_GET_CAT = 0x1F7D2
BODY_GET_ID = 0x1F7DA
BODY_SET_CAT = 0x1F7C2
BODY_SET_ID = 0x1F7CA
BODY_HOLD = 0x20808

# Stubs PLT de libMWF que usan esas funciones (resueltos por la reubicación .rel.plt).
PLT = {
    0x1B8BC: "new",  # _Znwj                          → memoria del cuerpo
    0x1A714: "body_ctor",  # ObjMsgBody::ObjMsgBody()       → no-op
    0x1C040: "param_ctor",  # Param::Param()                 → no-op
    0x1B718: "param_clear",  # Param::Clear()                 → no-op
    0x1B418: "hold",  # ObjMsgBody::hold()             → código real
    0x1C1D4: "lock",  # ObjMsgBody::lock()             → no-op
    0x1B54C: "unlock",  # ObjMsgBody::unlock()           → no-op
    0x1C7F4: "body_get_cat",  # ObjMsgBody::GetCategoryId()    → código real
    0x1B880: "body_get_id",  # ObjMsgBody::GetMessageId()     → código real
    0x1AD4C: "get_body",  # ObjMsg::GetObjMsgBody()        → código real
    0x1BC58: "set_cate_id",  # ObjMsg::SetCateIdMsgId()       → código real
    0x1A344: "body_set_cat",  # ObjMsgBody::SetCategoryId()    → código real
    0x1B6B8: "body_set_id",  # ObjMsgBody::SetMessageId()     → código real
}
SALTO = {
    "hold": BODY_HOLD,
    "body_get_cat": BODY_GET_CAT,
    "body_get_id": BODY_GET_ID,
    "get_body": OBJMSG_GET_BODY,
    "set_cate_id": SET_CATE_ID,
    "body_set_cat": BODY_SET_CAT,
    "body_set_id": BODY_SET_ID,
}

MSG = 0x20001000
MONTA = 0x20002000
PARADA = 0x30000000


class Maquina:
    """libMWF.so mapeada tal cual + montón falso, con los stubs PLT resueltos a dobles."""

    def __init__(self) -> None:
        self.uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
        crudo = LIB.read_bytes()
        self.uc.mem_map(
            0, 0x1000000
        )  # primer y segundo LOAD (VA == desplazamiento en el primero)
        self.uc.mem_write(0, crudo[:0x39088])
        self.uc.mem_write(0x41088, crudo[0x39088 : 0x39088 + 0x18E8])
        self.uc.mem_map(0x20000000, 0x10000)
        self.uc.mem_map(0x10000000, 0x10000)
        self.uc.reg_write(UC_ARM_REG_SP, 0x10008000)
        self.alturas: list[int] = []
        self.siguiente = MONTA
        self.holds = 0
        self.uc.hook_add(UC_HOOK_CODE, self._hook)

    def _hook(self, uc, addr, _tam, _datos):
        nombre = PLT.get(addr)
        if nombre is None:
            return
        if nombre == "new":  # operator new: tamaño pedido y bloque del montón falso
            tam = uc.reg_read(UC_ARM_REG_R0)
            self.alturas.append(tam)
            uc.mem_write(self.siguiente, bytes(tam))
            uc.reg_write(UC_ARM_REG_R0, self.siguiente)
            self.siguiente += (tam + 0xF) & ~0xF
        elif nombre == "hold":
            self.holds += 1
        salto = SALTO.get(nombre)
        uc.reg_write(
            UC_ARM_REG_PC, (salto | 1) if salto else uc.reg_read(UC_ARM_REG_LR)
        )

    def llama(self, addr: int, r0: int, r1: int = 0, r2: int = 0) -> int:
        self.uc.reg_write(UC_ARM_REG_R0, r0)
        self.uc.reg_write(UC_ARM_REG_R1, r1)
        self.uc.reg_write(UC_ARM_REG_R2, r2)
        self.uc.reg_write(UC_ARM_REG_LR, PARADA)
        self.uc.emu_start(addr | 1, PARADA, count=4096)
        return self.uc.reg_read(UC_ARM_REG_R0)

    def palabra(self, donde: int) -> int:
        return int.from_bytes(self.uc.mem_read(donde, 4), "little")


@necesita_fw
def test_categoria_e_id_se_leen_del_cuerpo_y_las_palabras_0_y_1_no_son_eso():
    m = Maquina()
    m.llama(OBJMSG_CTOR, MSG)  # ObjMsg()
    m.llama(OBJMSG_CTOR_CATID, MSG, 0x3400, 0x200B)  # ObjMsg(0x3400, 0x200b)
    cuerpo = m.palabra(MSG)
    assert cuerpo == MONTA, "el cuerpo se asigna con operator new"
    assert m.palabra(MSG + 4) != 0x3400, "msg[1] no es la categoría"
    assert m.palabra(cuerpo + 4) == 0x3400
    assert m.palabra(cuerpo + 8) == 0x200B
    assert m.llama(OBJMSG_GET_CAT, MSG) == 0x3400
    assert m.llama(OBJMSG_GET_ID, MSG) == 0x200B


@necesita_fw
def test_el_mensaje_pide_un_cuerpo_de_0x38_y_el_envoltorio_no_lo_contiene():
    m = Maquina()
    m.llama(OBJMSG_CTOR_CATID, MSG, 0x3400, 0x200B)
    assert m.alturas == [0x38], (
        "el cuerpo del ObjMsg mide 0x38 B (GetObjMsgBody 0x2090e)"
    )
    assert m.palabra(MSG) == MONTA
    assert m.palabra(m.palabra(MSG) + 4) == 0x3400


@necesita_fw
def test_sin_cuerpo_la_categoria_es_0_y_no_asigna():
    m = Maquina()
    m.llama(OBJMSG_CTOR, MSG)
    assert m.llama(OBJMSG_GET_CAT, MSG) == 0
    assert m.alturas == [], "sin cuerpo no se asigna nada"


@necesita_fw
def test_asignar_comparte_cuerpo_y_suma_hold_sin_copiar_contenido():
    m = Maquina()
    m.llama(OBJMSG_CTOR_CATID, MSG, 0x3400, 0x200B)
    otra = MSG + 0x100
    m.llama(OBJMSG_CTOR, otra)
    antes = m.holds  # 1: la creación del cuerpo ya hizo hold (GetObjMsgBody)
    m.llama(OBJMSG_ASSIGN, otra, MSG)
    assert m.palabra(otra) == m.palabra(MSG), "operator= comparte el cuerpo"
    assert m.holds == antes + 1, (
        "compartir el cuerpo suma exactamente una referencia (hold)"
    )
