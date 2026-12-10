"""El vigilante mide cuánto trabajó el invitado: el parche `198` (D-37, informe §17.27).

D-37 dejaba un hueco escrito así: la sección de error de la cámara (`die` →
`em_exception_monitor` → `errind_work` → `errind_delay`, con CPSR.I=1) dura **alrededor** de los 500 ms
del vigilante, de ahí que reinicie en ~8 de 16 arranques y no siempre.  Faltaba saber si esos 500 ms son
del invitado (espera fiel: la cámara también reinicia con un oops, `WDT:RSTREQ_STAT=0x0` → BUG
`wdt.c:182` → `WARMBOOT`) o del anfitrión (TCG ejecutando poco).  Sin `-icount` el reloj virtual **es** el
del anfitrión, así que la duración no lo dice: lo dice contar instrucciones del invitado.

Estos tests son de fuente, no arrancan la máquina: comprueban que el parche está en la pila con ese
contador, que la medida viene apagada por omisión (el invitado no ve nada y el vigilante sigue
reiniciando como la cámara) y que el aviso del hueco trae las cifras que el informe usa.
"""
from __future__ import annotations

from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
PARCHE = RAIZ / "scripts/emu/maquina/198-vigilante-trabajo-del-invitado.patch"


def pila() -> list[str]:
    return [ln for ln in (RAIZ / "scripts/emu/maquina/orden.txt").read_text().splitlines()
            if ln and not ln.startswith("#")]


def texto() -> str:
    return PARCHE.read_text()


def test_el_parche_va_detras_de_197_y_antes_de_199_y_trae_su_cabecera_cabeza():
    p = pila()
    assert p.index("197-palancas-lente.patch") < p.index(PARCHE.name)
    # 199 (la copia cálida de LIRO) va detrás: la pila no es alfabética, es de contexto
    assert p.index(PARCHE.name) < p.index("199-copia-calida-y-escritor.patch")
    t = texto()
    assert t.startswith("# 198 — El vigilante mide cuánto trabajó el invitado")
    # fuera de la pila sigue estando la palanca que pausa: esta mide, aquella pausa
    assert not any(x.startswith("193") for x in p)
    assert (RAIZ / "scripts/emu/maquina/experimental").joinpath(
        "193-vigilante-pausa-y-tic-sin-atender.patch").exists()


def test_el_contador_son_instrucciones_del_invitado_no_tiempo():
    """La serie que distingue trabajo del invitado de tiempo del anfitrión: `tb->icount`."""
    t = texto()
    for pieza in ("include/hw/arm/a6k_instr.h", "accel/tcg/cpu-exec.c",
                  "extern uint64_t a6k_instr_total;",
                  "a6k_instr_total += itb->icount;", "uint64_t a6k_instr_total;"):
        assert pieza in t, pieza
    # el contador es del invitado: se suma por bloque traducido, no por milisegundo de anfitrión
    assert "+#include \"hw/arm/a6k_instr.h\"" in t


def test_el_modo_de_conteo_apaga_el_encadenado_y_lo_dice():
    """`A6K_SIN_CADENA=1` es lo que hace exacto el contador: sin cadenas, se ve cada bloque."""
    t = texto()
    for pieza in ("accel/tcg/cpu-exec-common.c", "a6k_sin_cadena()",
                  "cflags |= CF_NO_GOTO_TB | CF_NO_GOTO_PTR;",
                  'getenv("A6K_SIN_CADENA")'):
        assert pieza in t, pieza
    # el modo de conteo no relaja nada del camino normal: va detrás del `else if` de `-d nochain`
    assert "} else if (qemu_loglevel_mask(CPU_LOG_TB_NOCHAIN)) {" in t


def test_la_palanca_deja_seguir_al_invitado_tras_vencer():
    """`A6K_WDT_SIN_RESET=1` no reinicia: es lo que permite medir la sección **entera**."""
    t = texto()
    assert 'getenv("A6K_WDT_SIN_RESET")' in t
    assert "vencimiento sin reinicio" in t
    assert "la seccion del invitado sigue" in t
    # sin la palanca, el reinicio sigue exactamente donde estaba
    i = t.index('if (getenv("A6K_WDT_SIN_RESET")) {')
    j = t.index("qemu_system_reset_request(SHUTDOWN_CAUSE_GUEST_RESET)", i)
    assert "} else {" in t[i:j], "el reinicio queda en la rama sin palanca"


def test_la_medida_viene_apagada_y_el_vigilante_sigue_reiniciando():
    t = texto()
    for pieza in ('getenv("A6K_WDT_INSTR")', 'getenv("A6K_WDT_INSTR_UMBRAL_MS")',
                  "s->instr = ", "if (!s->instr) {", "return;"):
        assert pieza in t, pieza
    # medir no cambia el camino del reinicio: el aviso sale igual y la palanca 198 no lo toca
    assert "watchdog expired at %" in t and "CPU0 pc 0x%08" in t


def test_el_aviso_trae_las_cifras_del_informe():
    """ms virtuales, ms de anfitrión, instrucciones del hueco, ritmo y lecturas del reloj."""
    t = texto()
    for pieza in ("ms de reloj virtual", "ms de anfitrión", "invitado %\" PRIu64 \" instrucciones",
                  "%.0f instr/ms en ", "el hueco, %.0f de media en ", "lecturas del ",
                  " refrescos",
                  "seccion sin refresco (vence el vigilante)", "hueco de refresco"):
        assert pieza in t, pieza
    # las lecturas del registro COUNT son las vueltas de un `udelay` sobre el reloj del SoC
    assert "cxd4115_read_cycles" in t and "a6k_lecturas_reloj++;" in t
    # el contador es global: el reloj se lee por el bloque de temporizadores y el
    # vigilante vive en otra instancia del mismo modelo
    assert "static uint64_t a6k_lecturas_reloj;" in t
