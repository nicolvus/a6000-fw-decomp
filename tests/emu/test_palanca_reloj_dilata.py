"""La palanca del reloj de la reanudación: `A6K_RELOJ_DILATA` y su ventana (D-37, parche 200).

La carrera del oops de `liro-kliro_99` es software puro —el lector del bloque del imager y el
primer relleno de `av-cam`, las dos RAM→RAM, sin MMIO ni IRQ en las cadenas—, así que lo único
que decide el orden es cuándo arranca cada tarea tras el resume.  Sin `-icount` el reloj virtual
de QEMU **es** el del anfitrión: no se puede cambiar cuántas instrucciones caben por ms virtual,
pero sí cuánto avanza el reloj **del invitado** por ms virtual, que es la misma proporción vista
desde el otro lado.  Esta palanca la mueve solo en la ventana de la reanudación.

Estas pruebas fijan lo que no se puede cambiar a la ligera:

* la palanca nace **apagada**: sin `A6K_RELOJ_DILATA` no se crea el latido y la conversión de
  tiempo no se ejecuta (no es «da lo mismo»: es que no hay ni una multiplicación de más);
* el **factor 1 es el defecto**: se reconoce y se sale sin encender nada, así que una corrida
  con `A6K_RELOJ_DILATA=1` y otra sin la variable recorren el mismo código;
* la ventana va de la línea `liro resume` del klog a **1 s después** de `liro resume complete`
  y se ancla en el reloj virtual de QEMU (los sellos del klog saltan ~165 ms dentro del resume);
* el **vigilante no cambia de lógica**: es otra instancia del mismo bloque y va escalada con el
  resto para que su umbral siga midiendo ms del invitado; su `cmp`, su IRQ y su reinicio no se
  tocan ni una línea.

`test_el_parche_esta_en_la_pila_detras_de_199` falla antes del cambio: el parche 200 no existía
y `orden.txt` acababa en 199.
"""
from __future__ import annotations

from pathlib import Path

MAQ = Path(__file__).resolve().parents[2] / "scripts/emu/maquina"
PARCHE = MAQ / "200-palanca-reloj-dilata.patch"


def _orden() -> list[str]:
    return [x.strip() for x in (MAQ / "orden.txt").read_text().splitlines()
            if x.strip() and not x.startswith("#")]


def _texto() -> str:
    return PARCHE.read_text()


def _anadido(texto: str | None = None) -> str:
    """Las líneas que el parche **añade**, sin el `+` y sin las de cabecera: el código nuevo."""
    texto = _texto() if texto is None else texto
    return "\n".join(ln[1:] for ln in texto.splitlines()
                     if ln.startswith("+") and not ln.startswith("+++"))


def _cambiadas(texto: str | None = None) -> list[str]:
    """Todas las líneas que el parche añade o quita (las de contexto no cuentan)."""
    texto = _texto() if texto is None else texto
    return [ln for ln in texto.splitlines()
            if (ln.startswith(("+", "-")) and not ln.startswith(("+++", "---")))]


def test_el_parche_esta_en_la_pila_detras_de_199():
    assert PARCHE.is_file(), PARCHE
    orden = _orden()
    # va detrás de 199 y de las que ya estaban; otras tandas añaden parches después (no es la última)
    assert orden.index(PARCHE.name) > orden.index("199-copia-calida-y-escritor.patch"), orden[-4:]
    assert orden.index("199-copia-calida-y-escritor.patch") < orden.index(PARCHE.name)


def test_apagada_por_omision_no_se_crea_ni_el_latido():
    nuevo = _anadido()
    assert 'getenv("A6K_RELOJ_DILATA")' in nuevo
    # el `return` por no haber variable va **antes** de crear el temporizador
    assert nuevo.index("if (!e || !*e) {") < nuevo.index("timer_new_ms(QEMU_CLOCK_VIRTUAL")


def test_el_factor_1_es_el_defecto_y_no_ejecuta_aritmetica():
    nuevo = _anadido()
    assert "if (a6k_c200_num == a6k_c200_den) {" in nuevo
    # el reconocimiento del factor 1 sale antes de armar el latido
    assert nuevo.index("if (a6k_c200_num == a6k_c200_den) {") < \
        nuevo.index("timer_new_ms(QEMU_CLOCK_VIRTUAL, a6k_c200_tick")
    # los dos conversores devuelven su argumento sin multiplicar cuando la ventana está cerrada
    for f in ("a6k_reloj_a_invitado", "a6k_reloj_a_qemu"):
        trozo = nuevo[nuevo.index(f"static int64_t {f}"):]
        trozo = trozo[:trozo.index("\n}")]
        assert "if (!a6k_reloj_activo) {\n        return ns;\n    }" in trozo, f
        assert trozo.index("return ns;") < trozo.index("muldiv64"), f


def test_la_ventana_es_liro_resume_a_complete_mas_1_s():
    nuevo = _anadido()
    assert "#define A6K_C200_COLA_MS       1000" in nuevo
    assert '"liro resume"' in nuevo and '"liro resume complete"' in nuevo
    assert "#define A6K_C200_PERIODO_MS    2" in nuevo
    assert "timer_mod(a6k_c200_t, ahora + A6K_C200_PERIODO_MS);" in nuevo


def test_la_ventana_se_ancla_en_el_reloj_virtual_de_qemu():
    """Los sellos del klog saltan dentro del resume: la ventana no puede medirse con ellos."""
    texto = _texto()
    nuevo = _anadido()
    assert "qemu_clock_get_ms(QEMU_CLOCK_VIRTUAL)" in nuevo
    assert "165 ms" in texto          # la cabecera deja dicho por qué no se usa el klog


def test_el_vigilante_no_cambia_de_logica():
    """Ni el vencimiento ni el reinicio del vigilante aparecen como línea cambiada."""
    cambiadas = _cambiadas()
    for aguja in ("watchdog expired", "qemu_system_reset_request", "A6K_WDT_SIN_RESET",
                  "cxd4115_wdt_reset_requested", "trace_cxd4115_fire"):
        assert not [ln for ln in cambiadas if aguja in ln], aguja


def test_las_dos_instancias_del_bloque_se_escalan():
    """El vigilante es otra instancia: si solo se escalara una, su umbral dejaría de ser del invitado."""
    nuevo = _anadido()
    assert "a6k_reloj_inst[a6k_reloj_ninst++] = s;" in nuevo
    assert nuevo.count("cxd_rebasa(a6k_reloj_inst[i]);") == 2      # abrir y cerrar


def test_el_escalado_se_rebasa_sin_saltos_de_contador():
    nuevo = _anadido()
    trozo = nuevo[nuevo.index("static void cxd_rebasa"):]
    trozo = trozo[:trozo.index("\n}")]
    assert "c->base_count = cnt;" in trozo and "c->base_ns = now;" in trozo
    assert "chan_rearm(c);" in trozo


def test_el_arnes_enciende_la_palanca_por_corrida():
    """`arranques_perfil` mezcla `env_extra` después de `entorno()`: no hay que tocar el entorno."""
    import inspect
    import sys
    raiz = Path(__file__).resolve().parents[2]
    sys.path[:0] = [str(raiz / "scripts"), str(raiz / "scripts/emu"), str(raiz / "scripts/wbi")]
    import completa

    assert "env_extra" in inspect.signature(completa.arranques_perfil).parameters
    assert "env_extra=entorno_palanca" in inspect.getsource(completa.arranques_perfil)

def test_la_ventana_la_abre_una_escritura_del_invitado_no_el_latido():
    """El latido se retrasa hasta 816 ms medidos: abrir con él dejaría fuera la carrera."""
    nuevo = _anadido()
    # gancho de escritura solapado sobre el anillo del klog, con reenvío a la RAM
    assert "memory_region_init_io(&a6k_c200_io" in nuevo
    assert "memory_region_add_subregion_overlap(get_system_memory(), A6K_C200_RING_PA" in nuevo
    assert "a6k_c200_ring = memory_region_get_ram_ptr(ddr_region)" in nuevo
    # el que busca las dos líneas es el camino de escritura, en la misma llamada
    escribir = nuevo[nuevo.index("static void a6k_c200_write"):]
    assert "a6k_c200_mira(off, tam);" in escribir
    mira = nuevo[nuevo.index("static void a6k_c200_mira"):]
    mira = mira[:mira.index("\n}")]
    assert '"liro resume"' in mira and '"liro resume complete"' in mira
    # y el latido ya no busca nada en el anillo: solo cierra
    tick = nuevo[nuevo.index("static void a6k_c200_tick"):]
    tick = tick[:tick.index("\n}")]
    assert "memmem" not in tick and "address_space_read" not in tick
    assert "a6k_c200_apagar_ms && ahora >= a6k_c200_apagar_ms" in tick


def test_el_retraso_del_latido_se_mide_y_se_deja_dicho():
    """Con el anfitrión cargado el latido se retrasó 816 ms: es el dato que obliga a usar el gancho."""
    nuevo = _anadido()
    assert "a6k_c200_hueco_max" in nuevo
    assert "el latido se retrasó como mucho" in nuevo
    assert "816 ms" in _texto()          # la cabecera cita la medida
