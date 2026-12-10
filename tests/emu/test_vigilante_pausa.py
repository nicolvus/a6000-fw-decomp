"""El vigilante se pausa para poder mirarlo: la palanca `A6K_WDT_PAUSA` (D-37).

D-37 se cerró con una medida, no con una intuición: el `cxd4115-wdt` salta en ~8 de 16 arranques del
perfil «cámara en uso» con dos QEMU a la vez, y **no** es el modelo quien llega tarde.  Al vencer, la
CPU0 está dentro del camino de error de la cámara (`die` → `em_exception_monitor` → `errind_work` →
`errind_delay`/`set_led`) con las interrupciones cortadas, después de un oops que el invitado toma en
todos los arranques (`liro-kliro_99`, `PC 0x43a3aa5a`); con CPSR.I=1 no corre `watchdog_tick` —el que
refresca el vigilante, 898 refrescos en 10,4 s— y a los 500,5 ms vence.  El propio volcado lo dice:

    a6k-wdt: vence a 10401 ms … el último disparo llegó 9 us tarde (peor: 2454 us)
    a6k-wdt: cpu0 pc=0x4004ec8c cpsr=0x00000393 … irq-mascarada=1
    a6k-wdt: gic irq 153: enable=255 pendiente=0x00 activa=0x00 nivel=0xff … pmr=0xf0 rpr=0x100

Estos tests son de fuente (no arrancan la máquina, como `test_ui_pinta.py`): comprueban que el parche
está en la pila con la palanca, que **sin** la variable el vigilante sigue reiniciando como en la
cámara, y que `arranques_perfil` mira el klog, que es lo que explica los reinicios.
"""
from __future__ import annotations

from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
PARCHE = "experimental/193-vigilante-pausa-y-tic-sin-atender.patch"


def pila() -> list[str]:
    return [ln for ln in (RAIZ / "scripts/emu/maquina/orden.txt").read_text().splitlines()
            if ln and not ln.startswith("#")]


def texto() -> str:
    return (RAIZ / "scripts/emu/maquina" / PARCHE).read_text()


def test_la_palanca_esta_fuera_de_la_pila_y_la_pila_pasa_de_194():
    """193 es de depuración («sin subir»): vive en experimental/ y 191/192 tampoco están en la pila."""
    p = pila()
    assert p.index("194-snapshot-dispositivos.patch") < p.index("195-mmio-inventario.patch")
    assert not any("191" in x or "192" in x or "193" in x for x in p)
    assert (RAIZ / "scripts/emu/maquina" / PARCHE).exists()
    assert "PALANCA DE DEPURACION, FUERA DE LA PILA" in texto()
    t = texto()
    # la palanca es de entorno: el invitado no ve nada sin ella
    assert "A6K_WDT_PAUSA" in t and "getenv(" in t
    assert "vm_stop(RUN_STATE_PAUSED)" in t


def test_sin_la_palanca_el_vigilante_reinicia_como_en_la_camara():
    """El reinicio sigue ahí, fuera del `if (a6k_wdt_pausa_activa())`."""
    t = texto()
    assert "qemu_system_reset_request(SHUTDOWN_CAUSE_GUEST_RESET)" in t
    i = t.index("if (a6k_wdt_pausa_activa()) {")
    j = t.index("qemu_system_reset_request(SHUTDOWN_CAUSE_GUEST_RESET)", i)
    assert t[i:j].count("return;") == 1, "el camino de pausa sale antes del reinicio"
    assert "cxd4115_wdt_reset_requested = true;" in t[j - 400:j + 1], \
        "el R_REQ#1 del arranque siguiente se sigue poniendo"


def test_el_volcado_trae_lo_que_decide_la_causa():
    """Cuatro CPU con la CPSR completa, marcos y pila de la CPU0, GIC de la 153 y el klog."""
    t = texto()
    for pieza in ("a6k_wdt_volcado", "cpu_dump_state", "a6k_wdt_marcos", "a6k_wdt_pila",
                  "A6K_WDT_IRQ_TIC 153", "priority_mask", "running_priority",
                  "irq_state[irq].pending", "irq_state[irq].active", "irq_target",
                  "A6K_WDT_PAUSA_FICHERO", "\"klog\""):
        assert pieza in t, pieza
    # `uncached_cpsr` no lleva I/A/F: el volcado tiene que leer también `daif` (lo medido:
    # con solo `uncached_cpsr` decía «irq-mascarada=0» con la CPU en una sección cortada)
    assert "env.daif" in t and "A6K_WDT_CPSR_IAF" in t


def test_el_modelo_mide_el_hueco_sin_atender_y_el_refresco():
    """`tic cpu0 sin atender N ms` y el PC que refresca: las dos cifras del informe."""
    t = texto()
    for pieza in ("sin-atender=", "peor-espera=", "peor del arranque", "a6k_wdt_refresco_pc",
                  "a6k_tic_cpu0", "a6k_wdt_apunta_fuego"):
        assert pieza in t, pieza


def test_arranques_perfil_mira_el_klog_para_explicar_el_vigilante():
    """Sin el oops del klog, un `watchdog expired` parece del modelo y es del invitado."""
    fuente = (RAIZ / "scripts/emu/completa.py").read_text()
    i = fuente.index("def arranques_perfil(")
    bloque = fuente[i:fuente.index("\ndef ", i + 10)]
    for pieza in ("s.klog()", "Unable to handle kernel", "Internal error: Oops",
                  "peor del arranque"):
        assert pieza in bloque, pieza
    assert '"oops": sum(' in bloque
