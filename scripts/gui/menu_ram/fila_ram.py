#!/usr/bin/env python3
"""E26-R94-MENU-RAM: añade en RAM una fila «EFCS» (ProcId 0x46, props de serie) al final de Setup p. 6 (viewUnified2 3.21).

Sin código nuevo en el invitado: nodos `CmnViewSettingNode` (0x28 B) propios en la cola libre de la .bss de libObj
(+0x10e2c80; la sección acaba en +0x10e2bd0 y el mapeo en +0x10e3000) que apuntan a los objetos de props vivos de EFCS
en CautionConfig. El nodo de página recibe un array de hijos nuevo (las 4 entradas vivas + la fila) y count+1, en una
sola escritura. Todo se escribe y relee por /proc/PID/mem; `revert` devuelve cada byte. Método tomado de la lectura del
mod «Mods menu» de Kagander (GPL, no se copia código): docs/capture/e26-r94-repos-estrella-delta.md §5.

Uso (arnés live con telnet, MENÚ cerrado, /tmp/memhex subido con push.py):  fila_ram.py status|install|revert
"""
import sys

PAGE = 0x4C63B0                        # viewUnified2: árbol 29, Setup p. 6 (.bss)
VPTR = 0x18F2D8                        # CautionConfig: _ZTV18CmnViewSettingNode + 8
EFCS_PROPS, ON_PROPS, OFF_PROPS = 0x1BFF7C, 0x1AD560, 0x1AE320   # CautionConfig .bss: fila EFCS y sus opciones (vivos)
EFCS_LIST = 0x168F54                   # lista {id,type,val} de EFCS en CautionConfig (RX): 0=0x0204f04e … 0xE=0x46
TAIL, TAIL_END, MAGIC = 0x10E2C80, 0x10E3000, 0x4D41524D   # libObj, «MRAM»
ROW, ON, OFF, KIDS2, PAGE_KIDS, BLOCK = 0x10, 0x38, 0x60, 0x88, 0x90, 0xA4


def node(vptr: int, kids: int, cnt: int, props: int) -> list[int]:
    return [vptr, kids, cnt, props] + [0] * 6        # padre y resto a 0, como los nodos que funcionan en la cámara


def bloque(t: int, cc: int, kids: int, cnt: int, ents: list[int]) -> list[int]:
    """Palabras del bloque en `t`: cabecera (para revertir sin estado en el anfitrión), 3 nodos, hijos de la fila y de la página."""
    v = cc + VPTR
    b = [MAGIC, kids, cnt, 0] + node(v, t + KIDS2, 2, cc + EFCS_PROPS) + node(v, 0, 0, cc + ON_PROPS) + \
        node(v, 0, 0, cc + OFF_PROPS) + [t + ON, t + OFF] + list(ents) + [t + ROW]
    assert len(b) * 4 == BLOCK and TAIL + BLOCK <= TAIL_END and len(ents) == cnt == 4
    return b


def main(modo: str) -> None:
    from mem import base, pid, rd, wr
    P = pid()
    vu, cc, ob = (base(lib, P) for lib in ("viewUnified2.so", "CautionConfig.so", "libObj.so"))
    pg, t = vu + PAGE, ob + TAIL
    page, hdr = rd(P, pg, 0x28), rd(P, t, 16)
    print(f"P={P} vu={vu:#x} cc={cc:#x} obj={ob:#x} page.kids={page[1]:#x} count={page[2]} cola={[hex(x) for x in hdr]}")
    if modo == "install":
        assert page[0] == cc + VPTR and page[2] == 4, "página inesperada"
        assert rd(P, t, BLOCK) == [0] * (BLOCK // 4), "la cola de libObj no está a cero"
        assert rd(P, cc + EFCS_PROPS, 8) == [cc + EFCS_LIST, 5], "props de EFCS no encontrados"
        assert all(rd(P, cc + po, 8)[1] == 6 for po in (ON_PROPS, OFF_PROPS)), "props On/Off inesperados"
        wr(P, t, bloque(t, cc, page[1], page[2], rd(P, page[1], 16)))
        wr(P, pg + 4, [t + PAGE_KIDS, 5])
    elif modo == "revert":
        assert hdr[0] == MAGIC and page[1] == t + PAGE_KIDS, "no está instalado"
        wr(P, pg + 4, [hdr[1], hdr[2]])
        wr(P, t, [0] * (BLOCK // 4))
    elif modo != "status":
        sys.exit(__doc__)
    if modo != "status":
        page = rd(P, pg, 0x28)
        print(f"después: page.kids={page[1]:#x} count={page[2]}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "")
