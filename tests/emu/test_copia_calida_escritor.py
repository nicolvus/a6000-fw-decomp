"""La copia cálida de LIRO y su escritor: el parche `199` (EMU-FID-LIRO-WBI, informe §17.28).

EMU-FID-LIRO-OOPS dejó la causa medida: el registro `0x43f7f5ee` que se divide por sí mismo
viene de la **copia cálida** que LIRO restaura al reanudar (`cp_backup c2fff000
size:1416487 (43f430d9-4409ce00)`), y un watchpoint de gdb solo vio **una** escritura en toda
la bota: el `memcpy` del núcleo.  Faltaba lo que un watchpoint de MMU no puede ver (DMA del
`dmac`/`ldec`) y, sobre todo, los **bytes** de la copia por arranque.

Estos tests son de fuente, no arrancan la máquina: comprueban que el parche está en la pila
con las dos mitades (volcado por la línea del propio LIRO y watchpoint **físico** de
escritura), que viene apagado por omisión —sin `A6K_COPIA_CALIDA` no hay latido y sin
`A6K_WATCH_CALIDA` no se solapa ninguna región, así que la DDR queda como estaba— y que el
reenvío del watchpoint deja al invitado viendo lo mismo.
"""
from __future__ import annotations

from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
PARCHE = RAIZ / "scripts/emu/maquina/199-copia-calida-y-escritor.patch"


def pila() -> list[str]:
    return [ln for ln in (RAIZ / "scripts/emu/maquina/orden.txt").read_text().splitlines()
            if ln and not ln.startswith("#")]


def texto() -> str:
    return PARCHE.read_text()


def fuente() -> str:
    """Las líneas que el parche **añade** al modelo, sin el `+` del diff."""
    return "\n".join(ln[1:] for ln in texto().splitlines()
                     if ln.startswith("+") and not ln.startswith("+++"))


def test_el_parche_va_despues_de_198_y_antes_de_200():
    p = pila()
    assert p.index(PARCHE.name) == p.index("198-vigilante-trabajo-del-invitado.patch") + 1
    assert p.index(PARCHE.name) < p.index("200-palanca-reloj-dilata.patch")
    assert p.index("198-vigilante-trabajo-del-invitado.patch") < p.index(PARCHE.name)
    assert texto().startswith("# 199 — La copia cálida de LIRO: sus bytes y quién escribe")
    # el sitio de la copia es el que midió `gva2gpa`, no una suposición
    for pieza in ("PA 0x82FFF000", "PA 0x83F430D9", "0x3c515", "0x8303B515", "0x83F7F5EE"):
        assert pieza in texto(), pieza


def test_el_volcado_lo_dispara_la_linea_del_propio_liro_no_un_temporizador_a_ciegas():
    """`cp_backup` la imprime LIRO antes de copiar: eso es «justo antes del memcpy»."""
    f = fuente()
    for pieza in ("#define A6K_C199_RING_PA      0x834E0000ULL   /* klog.addr=0x834E0000, 128 KiB */",
                  '"cp_backup"', '"liro resume complete"',
                  'a6k_c199_vuelca("copia calida", "origen", A6K_C199_ORIGEN_PA',
                  'a6k_c199_vuelca("bloque del registro en la copia", "origen-x", A6K_C199_X_PA',
                  'a6k_c199_vuelca("region restaurada", "destino", A6K_C199_DESTINO_PA',
                  'a6k_c199_vuelca("pagina del registro restaurada", "destino-x", A6K_C199_DESTINO_X_PA',
                  "#define A6K_C199_LARGO        1416487"):
        assert pieza in f, pieza
    # el volcado previo sale antes de que el invitado imprima `resume complete`
    assert f.index('"cp_backup"') < f.index('"liro resume complete"')


def test_el_watchpoint_es_fisico_y_atrapa_al_que_no_es_la_cpu():
    """Lo que gdb no ve: una escritura por DMA.  Por eso el watchpoint va en el mapa físico."""
    f = fuente()
    for pieza in ("memory_region_init_io(&w->io, NULL, &a6k_c199_wops, w, nombre, len);",
                  "memory_region_add_subregion_overlap(get_system_memory(), pa, &w->io, 1);",
                  'cpu ? "cpu" : "dispositivo"',
                  "static const MemoryRegionOps a6k_c199_wops",
                  ".unaligned = true,"):
        assert pieza in f, pieza
    # el PC y la CPU de quien escribe se anotan: sin eso no hay «quién»
    assert "CPU_GET_CLASS(cpu)->get_pc(cpu)" in f
    assert "cpu->cpu_index" in f
    assert 'A6K_WATCH_CALIDA=0x83f7f5ee:0x28,0x8303b515:0x4' in texto()


def test_el_watchpoint_reenvia_el_acceso_asi_que_el_invitado_ve_lo_mismo():
    f = fuente()
    i = f.index("static void a6k_c199_wwrite")
    j = f.index("static const MemoryRegionOps a6k_c199_wops")
    cuerpo = f[i:j]
    assert cuerpo.index("a6k_c199_wapunta") < cuerpo.index("memcpy(w->ram + off")
    i = f.index("static uint64_t a6k_c199_wread")
    assert "memcpy(&v, w->ram + off, tam);" in f[i:j]
    # la ventana se valida contra la DDR del modelo antes de solapar nada
    assert "pa < A6K_DDR_BASE || pa + len > A6K_DDR_BASE + A6K_DDR_SIZE" in f


def test_apagada_no_cambia_nada():
    """Sin las variables no se crea latido, no se solapa ninguna región y no se toca la DDR."""
    f = fuente()
    i = f.index("static void a6k_c199_watch_init")
    cuerpo = f[i:f.index("/* Una sola entrada para las dos mitades")]
    assert 'const char *lista = getenv("A6K_WATCH_CALIDA");' in cuerpo
    assert "if (!lista || !*lista) {" in cuerpo
    assert cuerpo.index("return;") < cuerpo.index("memory_region_add_subregion_overlap")
    i = f.index("static void a6k_c199_init(MemoryRegion *ddr_region)")
    cuerpo = f[i:i + 900]
    assert 'const char *pref = getenv("A6K_COPIA_CALIDA");' in cuerpo
    assert "if (!pref || !*pref) {" in cuerpo
    assert cuerpo.index("return;") < cuerpo.index("timer_new_ms")
    # y la llamada está donde la DDR ya existe
    assert "a6k_c199_init(ms->ram);" in f


def test_la_ventana_por_omision_es_el_bloque_del_registro():
    f = fuente()
    for pieza in ("#define A6K_C199_X_PA         0x8303B000ULL",
                  "#define A6K_C199_DESTINO_X_PA 0x83F7F000ULL",
                  "#define A6K_C199_BLOQUE       0x1000",
                  "*len > 0 && *len <= 0x10000"):
        assert pieza in f, pieza
