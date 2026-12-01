"""Tema 45 (EMU-WBI-100) — la IRQ del LDEC pendiente al reanudar.

Fija lo que el informe `reports/emu-wbi-100/tema-45-irq-ldec.md` mide y construye:

1. La derivación del estado: la foto del GIC que viaja en la WBI es el único rastro del trabajo
   del LDEC que queda a medias.  La cámara (4.11 y 4.10) la deja con LDEC 171 y NANDC 172
   **enmascaradas** (`enable[5] = 0xe0000403`); la sellada en el PC (4.19/4.20) las deja
   habilitadas (`0xe0001c03`).  El modelo tiene que levantar la línea solo en el segundo caso.
2. El parche `145-irq-ldec-pendiente.patch`: qué ficheros toca, que deriva la decisión del GIC
   sellado (no de un valor inventado ni de una opción de máquina) y que el gancho de medida
   sólo informa de 171/172.
3. Que el parche no necesita línea en `orden.txt` (lo integra el orquestador con el tema 46).

Sólo lectura de ficheros del repo: sin cámara, sin SWD, sin QEMU.
"""
from __future__ import annotations

import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
PARCHE = RAIZ / "scripts/emu/maquina/experimental/145-irq-ldec-pendiente.patch"

GIC_CAMARA = 0xE0000403      # analysis/camera-dumps/20261128-411-wbi1 (LDEC 171 y NANDC 172 fuera)
GIC_PC = 0xE0001C03          # build/wbi_propio/cfw-420-sellada-pc-a5 (las dos dentro)
IRQ_LDEC, IRQ_NANDC = 171, 172


def enable5(bit: int) -> bool:
    return bool((GIC_CAMARA >> (bit % 32)) & 1)


def test_la_foto_de_la_camara_deja_las_dos_lineas_enmascaradas():
    for irq in (IRQ_LDEC, IRQ_NANDC):
        assert not (GIC_CAMARA >> (irq % 32)) & 1, irq


def test_la_foto_sellada_en_el_pc_las_deja_habilitadas():
    for irq in (IRQ_LDEC, IRQ_NANDC):
        assert (GIC_PC >> (irq % 32)) & 1, irq
    # el resto de la palabra es el mismo: la diferencia es solo esas dos líneas
    assert GIC_PC & ~((1 << (IRQ_LDEC % 32)) | (1 << (IRQ_NANDC % 32))) == \
        GIC_CAMARA & ~((1 << (IRQ_LDEC % 32)) | (1 << (IRQ_NANDC % 32)))


def test_el_parche_existe_y_toca_los_tres_ficheros():
    texto = PARCHE.read_text()
    for f in ("qemu/hw/misc/cxd90014_ldec.c", "qemu/hw/intc/arm_gic.c",
              "qemu/hw/arm/sony_a6000.c"):
        assert f"+++ b/{f}" in texto, f


def test_la_decision_sale_del_gic_sellado_y_no_de_una_opcion_de_maquina():
    texto = PARCHE.read_text()
    assert "A6K_GIC_SAVE_PA     0x80393F80ULL" in texto
    assert "ldl_le_phys(&address_space_memory, A6K_GIC_ENABLE5)" in texto
    assert "(1u << (A6K_IRQ_LDEC % 32))" in texto
    # nada de interruptores de máquina ni de variables de entorno en el parche entregado
    assert "getenv" not in texto
    assert re.search(r'object_property_add.*irq-pend|irq-pend', texto) is None


def test_el_estado_del_motor_se_proyecta_como_terminado_y_sin_acusar():
    texto = PARCHE.read_text()
    assert "void cxd90014_ldec_job_en_vuelo(void)" in texto
    assert "R(0x34) = 1" in texto          # terminado y sin acusar: es el nivel que sube la línea
    assert "ldec_update(s);" in texto       # la línea la sube el propio modelo, no el ack


def test_el_gancho_de_medida_solo_mira_las_dos_lineas_del_carril():
    texto = PARCHE.read_text()
    assert "a6k_gic_ack_hook" in texto
    assert "irq == A6K_IRQ_LDEC || irq == A6K_IRQ_NANDC" in texto
    assert "gic ack irq=%d" in texto


def test_el_arranque_normal_de_la_placa_no_levanta_nada():
    """Sin foto sellada que habilite 171 el modelo no hace nada: el gancho no cambia la cámara fría."""
    texto = "\n".join(ln.removeprefix("+") for ln in PARCHE.read_text().splitlines())
    m = re.search(r"static void a6k_wbi_irq_pendiente\(void\)\n\{(.*?)\n\}", texto, re.DOTALL)
    assert m, "no encuentro a6k_wbi_irq_pendiente() en el parche"
    cuerpo = m.group(1)
    assert "if (!ldec) {" in cuerpo and "return;" in cuerpo
    assert cuerpo.index("if (!ldec)") < cuerpo.index("qemu_bh_schedule")


def test_no_se_toca_orden_txt():
    """El parche no se autoañade a la pila: la línea de orden.txt la pone el orquestador (tema 46)."""
    orden = (RAIZ / "scripts/emu/maquina/orden.txt").read_text()
    assert "145-irq-ldec-pendiente.patch" not in orden
