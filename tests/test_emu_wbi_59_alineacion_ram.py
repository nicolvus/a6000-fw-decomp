"""Tema 59 (T56-2): la regla de alineación de RAM dentro de una región IO, sin QEMU.

Porta a Python, paso a paso, el trozo del modelo de memoria de QEMU que decide si un
acceso del invitado lo sirve TCG por el camino rápido de RAM o paga una salida MMIO:

  * ``render_memory_region``            ``system/memory.c:594-684``    (FlatRange, offset_in_region)
  * ``can_merge`` / ``flatview_simplify``  ``system/memory.c:321-356``
  * ``generate_memory_topology``         ``system/memory.c:746-770``
  * ``flatview_add_to_dispatch``         ``system/physmem.c:1129-1165`` (multipágina o subpágina)
  * ``register_subpage``                 ``system/physmem.c:1078-1106`` (aquí están los assert)
  * ``subpage_register``                 ``system/physmem.c:2663-2681`` (el -1 que nadie mira)
  * ``tlb_set_page_full``                ``accel/tcg/cputlb.c:1025-1185`` (RAM sólo si la
                                                                        página entera es RAM)

La regla que fija el test, y que hay que respetar en el parche 158:

  **Una RAM sólo va por el camino rápido de TCG si cubre la página de 4 KiB entera y
  alineada en su base.  Cualquier reparto dentro de la misma página (RAM dentro de IO,
  IO sobre RAM, alias) convierte la página en `subpage_t` y todo acceso a ella paga una
  salida MMIO — sea el trozo RAM o sea registro.**

Evidencia del árbol QEMU: ``$A6000_QEMU_TREE`` o ``../a6000-qemu/qemu``.  Los casos que
leen fuente se saltan si el árbol no está.
"""

from __future__ import annotations

import dataclasses
import os
import re
from pathlib import Path
from typing import Optional

import pytest

RAIZ = Path(__file__).resolve().parents[1]
QEMU = Path(os.environ.get("A6000_QEMU_TREE", RAIZ.parent / "a6000-qemu/qemu")).expanduser()
PARCHE158 = RAIZ / "scripts/emu/maquina/158-l2x0-ventana-cache-ram.patch"

PAGINA = 0x1000          # TARGET_PAGE_BITS = 12 para Cortex-A5 (target/arm/cpu.c:2273-2288)
MASCARA = PAGINA - 1
L2C = 0xF8002000         # A6K_L2C_BASE (hw/arm/sony_a6000.c:87): base de página
VENTANA = 0xF8002730     # 0x730 dentro de la página: mantenimiento de caché del PL310


# ---------------------------------------------------------------- modelo de regiones


@dataclasses.dataclass
class Region:
    """Un ``MemoryRegion`` con lo único que decide el seccionado."""

    nombre: str
    tam: int
    clase: str = "contenedor"          # "ram" | "io" | "contenedor"
    addr: int = 0                      # mr->addr: offset dentro del contenedor
    prio: int = 0
    alias_de: Optional["Region"] = None
    alias_off: int = 0
    subs: list = dataclasses.field(default_factory=list)

    @property
    def termina(self) -> bool:
        """mr->terminates: sólo RAM e IO se dibujan como FlatRange (memory.c:641-643)."""
        return self.clase in ("ram", "io")


def meter(padre: Region, offset: int, hijo: Region, prio: int = 0) -> None:
    """``memory_region_add_subregion_common`` (memory.c:2641-2671).

    Aquí no hay ninguna comprobación de alineación: ``subregion->addr = offset`` y a
    correr.  El orden de ``subs`` es el de dibujado (prioridad descendente,
    memory.c:2629-2635).
    """
    assert not any(s is hijo for s in padre.subs)
    hijo.addr = offset
    hijo.prio = prio
    for i, otro in enumerate(padre.subs):
        if hijo.prio >= otro.prio:
            padre.subs.insert(i, hijo)
            return
    padre.subs.append(hijo)


# Un FlatRange es (ini, mr, offset_in_region, tam).
FlatRange = tuple


def render(vista: list, mr: Region, base: int, lo: int, hi: int) -> None:
    """``render_memory_region`` (memory.c:594-684), recortado a lo que nos hace falta."""
    base += mr.addr                                             # memory.c:614
    lo, hi = max(lo, base), min(hi, base + mr.tam)               # memory.c:619-625
    if lo >= hi:
        return
    if mr.alias_de is not None:                                  # memory.c:627-633
        render(vista, mr.alias_de, base - mr.alias_de.addr - mr.alias_off, lo, hi)
        return
    for sub in list(mr.subs):                                    # memory.c:636-639
        render(vista, sub, base, lo, hi)
    if not mr.termina:                                           # memory.c:641-643
        return
    off = lo - base                                              # memory.c:645-647
    base, resto = lo, hi - lo
    i = 0
    while i < len(vista) and resto:                              # memory.c:657-678
        r_ini = vista[i][0]
        r_fin = vista[i][0] + vista[i][3]
        if base >= r_fin:
            i += 1
            continue
        if base < r_ini:
            ahora = min(resto, r_ini - base)
            vista.insert(i, (base, mr, off, ahora))              # memory.c:664-666
            i += 1
            base += ahora
            off += ahora
            resto -= ahora
        ahora = min(base + resto, r_fin) - base
        base += ahora
        off += ahora
        resto -= ahora
        i += 1
    if resto:                                                    # memory.c:679-683
        vista.insert(i, (base, mr, off, resto))


def simplificar(vista: list) -> list:
    """``can_merge`` + ``flatview_simplify`` (memory.c:321-356)."""
    out: list = []
    for r in vista:
        if (out and out[-1][1] is r[1]
                and out[-1][0] + out[-1][3] == r[0]
                and out[-1][2] + out[-1][3] == r[2]):
            out[-1] = (out[-1][0], r[1], out[-1][2], out[-1][3] + r[3])
        else:
            out.append(r)
    return out


def topologia(raiz: Region) -> list:
    """``generate_memory_topology`` (memory.c:746-758): vista aplanada y simplificada."""
    vista: list = []
    render(vista, raiz, 0, 0, 1 << 40)
    return simplificar(vista)


# ------------------------------------------------------- despacho: multipágina o subpágina


class AssertQemu(RuntimeError):
    """Un ``assert()`` de QEMU: aborta el proceso, con mensaje por stderr."""


class Libre:
    """``PHYS_SECTION_UNASSIGNED`` (physmem.c:156): se lee 0 y se traga la escritura."""


@dataclasses.dataclass
class Pagina:
    """Entrada de página entera: ``register_multipage`` (physmem.c:1109-1120)."""

    ini: int
    mr: Region
    tam: int


@dataclasses.dataclass
class Subpagina:
    """``subpage_t`` (physmem.c:149-154 y 2683-2700)."""

    base: int
    tabla: list = dataclasses.field(default_factory=lambda: [None] * PAGINA)

    def registrar(self, start: int, end: int, mr: Region, off: int) -> int:
        """``subpage_register`` (physmem.c:2663-2681): -1 si se sale de la página."""
        if start >= PAGINA or end >= PAGINA:
            return -1
        for i in range(start, end + 1):
            self.tabla[i] = (mr, off + i - start)
        return 0


class Despacho:
    """``AddressSpaceDispatch``: una entrada por página y la tabla de cada subpágina."""

    def __init__(self) -> None:
        self.paginas: dict = {}
        self.silencios: list = []

    def add(self, seccion: dict) -> None:
        """``flatview_add_to_dispatch`` (physmem.c:1129-1165)."""
        remain = dict(seccion)
        if remain["ini"] & MASCARA:                              # physmem.c:1135
            left = PAGINA - (remain["ini"] & MASCARA)
            now = dict(remain, tam=min(left, remain["tam"]))
            self._subpagina(now)
            if remain["tam"] == now["tam"]:
                return
            self._avanza(remain, now["tam"])
        if remain["tam"] >= PAGINA:                              # physmem.c:1151
            now = dict(remain, tam=remain["tam"] & ~MASCARA)
            self._multipagina(now)
            if remain["tam"] == now["tam"]:
                return
            self._avanza(remain, now["tam"])
        self._subpagina(remain)                                  # physmem.c:1164

    @staticmethod
    def _avanza(remain: dict, cuanto: int) -> None:
        remain["tam"] -= cuanto
        remain["ini"] += cuanto
        remain["off"] += cuanto

    def _multipagina(self, seccion: dict) -> None:
        assert seccion["ini"] % PAGINA == 0                        # physmem.c:1113
        if seccion["mr"].clase == "ram" and seccion["off"] % PAGINA:
            # cputlb.c:1079-1080: iotlb = memory_region_get_ram_addr(mr) + xlat y
            # assert(!(iotlb & ~TARGET_PAGE_MASK)): una sección de página de RAM cuyo
            # offset dentro de la región no cae en base de página no tiene ram_addr de
            # página y QEMU aborta ahí (con mensaje).
            raise AssertQemu(
                f"cputlb.c:1080: sección de página de RAM en 0x{seccion['ini']:x} con "
                f"offset_in_region 0x{seccion['off']:x} (no alineado)")
        n = seccion["tam"] >> 12
        assert n                                                   # physmem.c:1118
        for k in range(n):
            ini = seccion["ini"] + (k << 12)
            self.paginas[ini >> 12] = Pagina(ini, seccion["mr"], PAGINA)

    def _subpagina(self, seccion: dict) -> None:
        base = seccion["ini"] & ~MASCARA
        existente = self.paginas.get(base >> 12)
        # physmem.c:1091  assert(existing->mr->subpage || existing->mr == &io_mem_unassigned)
        if existente is not None and not isinstance(existente, (Subpagina, Libre)):
            raise AssertQemu(f"physmem.c:1091: la página 0x{base:x} ya la ocupa "
                             f"'{existente.mr.nombre}' y no es una subpágina")
        if existente is None or isinstance(existente, Libre):
            sub = Subpagina(base)
            self.paginas[base >> 12] = sub
        else:
            sub = existente
        start = seccion["ini"] & MASCARA                          # physmem.c:1102
        end = start + seccion["tam"] - 1                           # physmem.c:1103
        if sub.registrar(start, end, seccion["mr"], seccion["off"]) < 0:
            # physmem.c:1104 ignora el -1 de physmem.c:2668: los bytes se quedan en
            # PHYS_SECTION_UNASSIGNED y nadie avisa.
            self.silencios.append((seccion["ini"], seccion["tam"]))


def despachar(vista: list) -> Despacho:
    d = Despacho()
    for ini, mr, off, tam in vista:
        d.add({"ini": ini, "mr": mr, "off": off, "tam": tam})
    return d


def quien_sirve(d: Despacho, pa: int) -> str:
    """Qué hace TCG con un acceso a ``pa`` (cputlb.c:1066-1104 y physmem.c:2604-2636)."""
    entrada = d.paginas.get(pa >> 12)
    if entrada is None or isinstance(entrada, Libre):
        return "sin_decodificar"
    if isinstance(entrada, Pagina):
        # is_ram se mira sobre la sección de página entera: si no es RAM, TLB_MMIO.
        return "ram_directa" if entrada.mr.clase == "ram" else "mmio"
    trozo = entrada.tabla[pa & MASCARA]
    if trozo is None:
        return "sin_decodificar"
    # Subpágina: TLB_MMIO siempre (un subpage_t es memoria de E/S); dentro, subpage_write
    # vuelve a traducir y ahí sí puede acabar en RAM.
    return "mmio+subpagina→ram" if trozo[0].clase == "ram" else "mmio+subpagina→io"


def salidas_mmio(d: Despacho, pa: int) -> int:
    """Cuántas veces sale la CPU del camino rápido para escribir en ``pa``."""
    return 0 if quien_sirve(d, pa) == "ram_directa" else 1


def mapa_de_pagina(d: Despacho, pa: int) -> dict:
    """byte de la página → clase del MR que lo sirve (para comparar topologías)."""
    entrada = d.paginas.get(pa >> 12)
    if entrada is None or isinstance(entrada, Libre):
        return {"*": "libre"}
    if isinstance(entrada, Pagina):
        return {"*": entrada.mr.clase}
    return {i: (e[0].clase if e else "libre") for i, e in enumerate(entrada.tabla)}


# ----------------------------------------------------------------- las topologías


def io_actual() -> Region:
    """Árbol de hoy: ``l2x0_cc`` = región IO de 0x1000 en la base (arm_l2x0.c:215-217)."""
    sistema = Region("system", 0x1_0000_0000)
    meter(sistema, L2C, Region("l2x0_cc", 0x1000, "io"))
    return sistema


def variante_intentada() -> Region:
    """Lo probado y revertido (tema 56 §5): RAM de 0xD0 en 0x730 dentro de la región IO."""
    sistema = Region("system", 0x1_0000_0000)
    l2x0 = Region("l2x0_cc", 0x1000, "io")
    meter(l2x0, 0x730, Region("cc_op", 0xD0, "ram"), prio=1)
    meter(sistema, L2C, l2x0)
    return sistema


def parche_158() -> Region:
    """158: RAM 0x1000 en la base + alias del IO en [0x000,0x730) y [0x800,0x1000)."""
    sistema = Region("system", 0x1_0000_0000)
    ram = Region("l2x0.ventana", 0x1000, "ram")
    iomem = Region("l2x0_cc", 0x1000, "io")
    meter(ram, 0x000, Region("l2x0.bajos", 0x730, alias_de=iomem, alias_off=0x000), prio=1)
    meter(ram, 0x800, Region("l2x0.altos", 0x800, alias_de=iomem, alias_off=0x800), prio=1)
    meter(sistema, L2C, ram)
    return sistema


def diff_s5_sin_alias() -> Region:
    """El diff de §5 tal cual (un solo IO de 0x730): deja 0x800-0x1000 en RAM."""
    sistema = Region("system", 0x1_0000_0000)
    ram = Region("l2x0.ventana", 0x1000, "ram")
    meter(ram, 0x000, Region("l2x0_cc", 0x730, "io"), prio=1)
    meter(sistema, L2C, ram)
    return sistema


def ram_entera() -> Region:
    """El único caso con camino rápido: la página entera es RAM y sin subregiones."""
    sistema = Region("system", 0x1_0000_0000)
    meter(sistema, L2C, Region("l2x0.ventana", 0x1000, "ram"))
    return sistema


# --------------------------------------------------------------------------- casos


def test_pagina_del_soc_es_de_4k():
    """TARGET_PAGE_BITS: ARMv7 sin MPU elige 12 (target/arm/cpu.c:2273-2288)."""
    cpu = QEMU / "target/arm/cpu.c"
    param = QEMU / "target/arm/cpu-param.h"
    if not cpu.exists() or not param.exists():
        pytest.skip("árbol de QEMU ausente")
    assert "TARGET_PAGE_BITS_VARY" in param.read_text()
    assert re.search(r"pagebits = 12;", cpu.read_text()), \
        "v7VMSA tiene que fijar páginas de 4 KiB"
    assert L2C % PAGINA == 0
    assert VENTANA % PAGINA == 0x730, "la ventana cae DENTRO de la página del registro"


def test_region_io_actual_es_seccion_de_pagina():
    """Hoy el PL310 es una IO de 0x1000 alineada: página entera, sin subpágina."""
    d = despachar(topologia(io_actual()))
    assert isinstance(d.paginas[L2C >> 12], Pagina)
    assert quien_sirve(d, VENTANA) == "mmio"
    assert salidas_mmio(d, VENTANA) == 1


def test_ram_desalineada_dentro_de_io_no_dispara_ningun_assert():
    """La variante revirada es legal y se sirve bien; sólo cuesta una salida MMIO."""
    d = despachar(topologia(variante_intentada()))     # no puede lanzar AssertQemu
    sub = d.paginas[L2C >> 12]
    assert isinstance(sub, Subpagina), "la RAM no cubre la página: no puede ser Pagina"
    # 0x000-0x730 registro, 0x730-0x800 la RAM, 0x800-0x1000 registro otra vez
    assert sub.tabla[0x000][0].nombre == "l2x0_cc"
    assert sub.tabla[0x72F][0].nombre == "l2x0_cc"
    assert sub.tabla[0x730][0].nombre == "cc_op"
    assert sub.tabla[0x7FF][0].nombre == "cc_op"
    assert sub.tabla[0x800][0].nombre == "l2x0_cc"
    assert sub.tabla[0xFFF][0].nombre == "l2x0_cc"
    assert quien_sirve(d, VENTANA) == "mmio+subpagina→ram"
    assert salidas_mmio(d, VENTANA) == 1
    assert d.silencios == []


def test_158_tambien_es_subpagina_y_no_hay_pagina_de_ram():
    """La regla: con el registro en la misma página, la RAM NO llega al camino rápido."""
    d = despachar(topologia(parche_158()))
    assert isinstance(d.paginas[L2C >> 12], Subpagina)
    assert quien_sirve(d, VENTANA) == "mmio+subpagina→ram"
    assert salidas_mmio(d, VENTANA) == 1, "el 158 no puede quitar la salida MMIO"
    # fuera de la página del PL310 no se registra nada: la RAM sólo cubre 0x1000
    assert (L2C + 0x1000) >> 12 not in d.paginas


def test_158_y_la_variante_intentada_despachan_lo_mismo():
    """Mismo reparto de la página (registro / RAM / registro): la alineación no cambia nada."""
    a = mapa_de_pagina(despachar(topologia(variante_intentada())), VENTANA)
    b = mapa_de_pagina(despachar(topologia(parche_158())), VENTANA)
    assert a == b, "las dos variantes tienen que dar el mismo despacho"
    assert salidas_mmio(despachar(topologia(variante_intentada())), VENTANA) == \
        salidas_mmio(despachar(topologia(parche_158())), VENTANA) == 1


def test_el_diff_de_s5_sin_alias_pierde_el_filtro_de_direcciones():
    """Trampa del diff §5: con el IO sólo hasta 0x730, 0xC00/0xC04 se leen como RAM (0)."""
    d = despachar(topologia(diff_s5_sin_alias()))
    assert quien_sirve(d, L2C + 0xC00) == "mmio+subpagina→ram", \
        "el filtro de direcciones 0xC00/0xC04 tiene que seguir pasando por l2x0_mem_ops"
    assert quien_sirve(d, L2C + 0xF80) == "mmio+subpagina→ram"
    d158 = despachar(topologia(parche_158()))
    assert quien_sirve(d158, L2C + 0xC00) == "mmio+subpagina→io"
    assert quien_sirve(d158, L2C + 0xF80) == "mmio+subpagina→io"


def test_solo_la_pagina_entera_de_ram_se_ahorra_la_salida_mmio():
    for raiz, esperado in ((io_actual(), 1), (variante_intentada(), 1),
                           (parche_158(), 1), (diff_s5_sin_alias(), 1), (ram_entera(), 0)):
        assert salidas_mmio(despachar(topologia(raiz)), VENTANA) == esperado
    # y para que la página entera sea de RAM no puede quedar ni un registro dentro
    d = despachar(topologia(ram_entera()))
    assert quien_sirve(d, L2C) == "ram_directa"


def test_ram_desalineada_de_pagina_entera_salta_el_assert_del_iotlb():
    """RAM desalineada que SÍ llega a página entera: aborto en cputlb.c:1080.

    Es el único sitio del camino donde la desalineación de una RAM es un fallo duro (y
    ruidoso: assert con mensaje).  Con 0xD0 en 0x730 no se llega ahí: la cabeza la come
    la subpágina y no queda sección de página.

    MEDIDO EN EL MODELO (test), INFERIDO para QEMU: mismas líneas, misma condición.
    """
    sistema = Region("system", 0x1_0000_0000)
    meter(sistema, VENTANA, Region("ram", 0x3000, "ram"))
    vista = topologia(sistema)
    # la vista es un solo rango: el troceado en páginas es cosa del despacho
    assert [(hex(i), hex(o), hex(t)) for i, _m, o, t in vista] == \
        [("0xf8002730", "0x0", "0x3000")]
    with pytest.raises(AssertQemu, match="cputlb.c:1080"):
        despachar(vista)


def test_ram_desalineada_menor_que_pagina_nunca_llega_al_assert():
    """0xD0 en 0x730: la subpágina se lo come entero y no hay sección de página de RAM."""
    d = despachar(topologia(variante_intentada()))
    assert d.silencios == []
    assert all(not isinstance(e, Pagina) for e in d.paginas.values())
    # y el offset_in_region de toda sección de página que exista cae en base de página
    for ini, _mr, off, tam in topologia(parche_158()):
        if tam >= PAGINA:
            assert ini % PAGINA == 0 and off % PAGINA == 0


def test_assert_1091_cuando_la_pagina_ya_es_de_otra_region():
    """El guard de physmem.c:1091 sí existe: saltaría con secciones solapadas a mano."""
    d = Despacho()
    d.add({"ini": L2C, "mr": Region("otra", 0x1000, "io"), "off": 0, "tam": 0x1000})
    with pytest.raises(AssertQemu):
        d.add({"ini": VENTANA, "mr": Region("ram", 0xD0, "ram"), "off": 0, "tam": 0xD0})


def test_subpage_register_se_traga_el_desbordamiento():
    """physmem.c:1104 ignora el -1 de physmem.c:2668: bytes que se quedan sin decodificar."""
    d = Despacho()
    d.add({"ini": VENTANA, "mr": Region("ram", 0x1000, "ram"), "off": 0, "tam": 0x1000})
    assert d.silencios == [], "por la vía normal (render + add_to_dispatch) no se desborda"
    sub = Subpagina(VENTANA & ~MASCARA)
    assert sub.registrar(0x800, 0x1000, Region("x", 1, "io"), 0) == -1
    assert all(e is None for e in sub.tabla), "el tramo se queda sin dueño y nadie avisa"


def test_parche_158_tiene_la_forma_de_la_regla():
    """La forma exigida: RAM 0x1000 en el offset 0 y el IO superpuesto en los dos extremos."""
    if not PARCHE158.exists():
        pytest.skip("el parche 158 no está en el árbol")
    txt = PARCHE158.read_text()
    assert re.search(r'memory_region_init_ram\(&s->ventana, obj, "l2x0\.ventana", 0x1000', txt)
    assert re.search(r"add_subregion_overlap\(&s->ventana, 0x000, &s->bajos, 1\)", txt)
    assert re.search(r"add_subregion_overlap\(&s->ventana, 0x800, &s->altos, 1\)", txt)
    assert re.search(r"sysbus_init_mmio\(dev, &s->ventana\)", txt)
    # los dos trozos de IO (0x730 + 0x800) y la ventana (0xD0) llenan la página exacta
    assert 0x730 + 0xD0 + 0x800 == 0x1000
