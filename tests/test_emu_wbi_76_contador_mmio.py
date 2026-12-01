"""Tema 76: contador MMIO por región y ventana (sonda 159) y su parser.

Sin QEMU: comprueba (1) que el parser `scripts/wbi/mmio_region.py` saca del `qemu.log` los accesos
totales, los de `l2x0_cc` en la ventana de `entry_resume` y el ritmo por ms, con los dos formatos
que puede encontrarse (los registros `A6K159` del contador y las líneas crudas
`memory_region_ops_*` de `-trace`), (2) que el subcomando `tools/traza.py mmio` delega en él y
(3) que el parche `experimental/159-contador-region.patch` conserva las condiciones que lo hacen
barato: enganche en los cuatro accesores de `MemoryRegionOps`, guarda `a6k_ct_on`, sin una línea
por acceso, resumen al cerrar la ventana/en el reset/al salir, y —si el árbol del emulador está a
mano— aplica con `patch -p1 --fuzz=0` sobre la pila de `orden.txt`.

Los logs sintéticos no son medidas: las cifras del ejemplo son las del tema 56 (254 385 accesos a
`l2x0_cc`, 900/ms) para que el formato quede fijado con números conocidos.
"""
from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parents[1]
PARSER = ROOT / "scripts/wbi/mmio_region.py"
PARCHE = ROOT / "scripts/emu/maquina/experimental/159-contador-region.patch"
INFORME = ROOT / "reports/emu-wbi-100/tema-76-contador-mmio.md"
ARBOL = ROOT.parent / "a6000-qemu"

# --- log sintético con el formato del contador ------------------------------------------------

INICIO = ("A6K159 inicio cubo_us=1000 cubos=512 klog_ms=1 marca_ini='entry_resume' "
          "marca_fin='liro resume complete' desde_ms=0.0 hasta_ms=0.0 tope=24")


def _cubos(nombre: str, valores: list[int]) -> str:
    while valores and valores[-1] == 0:
        valores = valores[:-1]
    return (f"A6K159 cubos ventana=entry_resume nombre={nombre} cubo_us=1000 desde_ms=3357.359 "
            f"n={len(valores)} valores=" + ",".join(str(v) for v in valores))


CUBOS = [901, 899, 900, 902, 898, 900, 901, 899, 900, 897] + [900] * 92

LOG_SIN_158 = "\n".join([
    "qemu-system-arm: info: sony-a6000: stage 1 (loader)",
    INICIO,
    "A6K159 total motivo=reset accesos=0 regiones=0 ms=0.000 ritmo_ms=0.0",
    "qemu-system-arm: info: sony-a6000: LD3: Load Image WBI1 MODE#11 (RMEM lost)",
    "A6K159 marca ventana=entry_resume abre=1 motivo=klog t_ms=3357.359",
    "A6K159 marca ventana=entry_resume abre=0 motivo=klog t_ms=3458.875",
    "A6K159 resumen ventana=entry_resume ms=101.516 accesos=91005 ritmo_ms=896.5 regiones=6",
    "A6K159 region ventana=entry_resume nombre=l2x0_cc accesos=91002 lec=12 esc=90990 "
    "bytes=364008 primero_ms=0.412 ultimo_ms=101.400",
    "A6K159 region ventana=entry_resume nombre=cxd4115-timer accesos=676 lec=676 esc=0 "
    "bytes=2704 primero_ms=0.500 ultimo_ms=100.900",
    "A6K159 region ventana=entry_resume nombre=gic_dist accesos=300 lec=150 esc=150 "
    "bytes=1200 primero_ms=0.400 ultimo_ms=101.000",
    "A6K159 region ventana=entry_resume nombre=gic_cpu accesos=27 lec=27 esc=0 bytes=108 "
    "primero_ms=1.000 ultimo_ms=99.000",
    _cubos("*", CUBOS),
    _cubos("l2x0_cc", CUBOS),
    "A6K159 total motivo=fin accesos=260000 regiones=11 ms=3700.000 ritmo_ms=70.3",
    "A6K159 region total nombre=l2x0_cc accesos=254385 lec=12 esc=254373 bytes=1017540 "
    "primero_ms=2100.300 ultimo_ms=3500.100",
    "A6K159 region total nombre=cxd4115-timer accesos=2704 lec=2704 esc=0 bytes=10816 "
    "primero_ms=0.100 ultimo_ms=3700.000",
    "A6K159 region total nombre=a6k.iram accesos=1000 lec=500 esc=500 bytes=4000 "
    "primero_ms=1.000 ultimo_ms=10.000",
    "",
])

LOG_CON_158 = "\n".join([
    INICIO,
    "A6K159 marca ventana=entry_resume abre=1 motivo=klog t_ms=3357.359",
    "A6K159 marca ventana=entry_resume abre=0 motivo=klog t_ms=3370.512",
    "A6K159 resumen ventana=entry_resume ms=13.153 accesos=812 ritmo_ms=61.7 regiones=4",
    "A6K159 region ventana=entry_resume nombre=cxd4115-timer accesos=676 lec=676 esc=0 "
    "bytes=2704 primero_ms=0.500 ultimo_ms=12.900",
    "A6K159 region ventana=entry_resume nombre=l2x0_cc accesos=36 lec=12 esc=24 bytes=144 "
    "primero_ms=0.412 ultimo_ms=13.100",
    "A6K159 cubos ventana=entry_resume nombre=* cubo_us=1000 desde_ms=3357.359 n=14 "
    "valores=61,62,60,63,61,60,62,61,60,63,61,60,62,60",
    "A6K159 total motivo=fin accesos=170000 regiones=9 ms=3700.000 ritmo_ms=45.9",
    "A6K159 region total nombre=l2x0_cc accesos=400 lec=12 esc=388 bytes=1600 "
    "primero_ms=2100.300 ultimo_ms=3500.100",
    "",
])

# `-trace memory_region_ops_*` con `-msg timestamp=on`: el otro formato que el parser acepta.
LOG_CRUDO = "\n".join([
    "2026-12-01 12:40:01.000100 memory_region_ops_write cpu 0 mr 0x55a0 addr 0xf8002770 "
    "value 0x8cbbcc00 size 4 name 'l2x0_cc'",
    "2026-12-01 12:40:01.001300 memory_region_ops_write cpu 0 mr 0x55a0 addr 0xf8002770 "
    "value 0x8cbbcc20 size 4 name 'l2x0_cc'",
    "2026-12-01 12:40:01.002500 memory_region_ops_read cpu 0 mr 0x55a0 addr 0xf240310c "
    "value 0x10 size 4 name 'cxd4115-timer'",
    "2026-12-01 12:40:02.002500 memory_region_ops_write cpu 0 mr 0x55a0 addr 0xf8002730 "
    "value 0x0 size 4 name 'l2x0_cc'",
    "",
])


@pytest.fixture(scope="module")
def mr() -> ModuleType:
    spec = importlib.util.spec_from_file_location("mmio_region", PARSER)
    assert spec and spec.loader
    modulo = importlib.util.module_from_spec(spec)
    sys.modules["mmio_region"] = modulo      # las dataclasses buscan el módulo por nombre
    spec.loader.exec_module(modulo)
    return modulo


def _escribe(tmp_path: Path, nombre: str, texto: str) -> Path:
    ruta = tmp_path / nombre
    ruta.write_text(texto, encoding="utf-8")
    return ruta


# --- el parser: totales, ventana y ritmo -------------------------------------------------------

def test_totales_por_region_del_contador(mr: ModuleType, tmp_path: Path) -> None:
    r = mr.lee(_escribe(tmp_path, "sin158.log", LOG_SIN_158))
    assert r.formato == "A6K159"
    assert r.accesos == 260_000 and r.n_regiones == 11
    assert r.regiones["l2x0_cc"].accesos == 254_385
    assert r.regiones["l2x0_cc"].esc == 254_373 and r.regiones["l2x0_cc"].lec == 12
    assert r.total_en_prefijo("l2x0") == 254_385
    assert r.ms == pytest.approx(3700.0) and r.ritmo_ms == pytest.approx(70.27, abs=0.01)


def test_ventana_de_entry_resume_y_l2x0(mr: ModuleType, tmp_path: Path) -> None:
    r = mr.lee(_escribe(tmp_path, "sin158.log", LOG_SIN_158))
    v = r.ventana_principal()
    assert v.nombre == "entry_resume"
    assert v.duracion_ms == pytest.approx(101.516)
    assert v.accesos == 91_005
    assert v.ritmo_ms == pytest.approx(896.4, abs=0.2)
    assert v.en_prefijo("l2x0") == (91_002, 1)
    assert v.regiones["l2x0_cc"].primero_ms == pytest.approx(0.412)
    # el histograma da el ritmo por ms sin una línea por acceso
    assert v.cubos_us == 1000
    assert v.pico("*") == (902, 3)


def test_la_ventana_se_reinicia_en_cada_marca_de_apertura(mr: ModuleType, tmp_path: Path) -> None:
    """Dos reanudaciones en la misma corrida: vale la última ventana, no la suma."""
    log = "\n".join([
        INICIO,
        "A6K159 marca ventana=entry_resume abre=1 motivo=klog t_ms=1000.000",
        "A6K159 marca ventana=entry_resume abre=0 motivo=klog t_ms=1100.000",
        "A6K159 resumen ventana=entry_resume ms=100.000 accesos=9000 ritmo_ms=90.0 regiones=1",
        "A6K159 region ventana=entry_resume nombre=l2x0_cc accesos=9000 lec=0 esc=9000 "
        "bytes=36000 primero_ms=1.000 ultimo_ms=99.000",
        "A6K159 marca ventana=entry_resume abre=1 motivo=klog t_ms=3000.000",
        "A6K159 marca ventana=entry_resume abre=0 motivo=klog t_ms=3013.000",
        "A6K159 resumen ventana=entry_resume ms=13.000 accesos=30 ritmo_ms=2.3 regiones=1",
        "A6K159 region ventana=entry_resume nombre=l2x0_cc accesos=30 lec=0 esc=30 bytes=120 "
        "primero_ms=0.500 ultimo_ms=12.000",
        "",
    ])
    v = mr.lee(_escribe(tmp_path, "dos.log", log)).ventana_principal()
    assert v.duracion_ms == pytest.approx(13.0)
    assert v.en_prefijo("l2x0") == (30, 1)


def test_resumen_repetido_no_duplica_cuentas(mr: ModuleType, tmp_path: Path) -> None:
    """El modelo resume en el reset y al salir: vale el último juego, no la suma de los dos."""
    log = "\n".join([
        INICIO,
        "A6K159 total motivo=reset accesos=100 regiones=1 ms=100.000 ritmo_ms=1.0",
        "A6K159 region total nombre=a6k.iram accesos=100 lec=50 esc=50 bytes=400 primero_ms=1.0 "
        "ultimo_ms=90.0",
        "A6K159 total motivo=fin accesos=100 regiones=1 ms=100.000 ritmo_ms=1.0",
        "A6K159 region total nombre=a6k.iram accesos=100 lec=50 esc=50 bytes=400 primero_ms=1.0 "
        "ultimo_ms=90.0",
        "",
    ])
    r = mr.lee(_escribe(tmp_path, "dos-totales.log", log))
    assert r.regiones["a6k.iram"].accesos == 100
    assert r.regiones["a6k.iram"].lec == 50


def test_comparacion_antes_despues_del_158(mr: ModuleType, tmp_path: Path) -> None:
    con = mr.lee(_escribe(tmp_path, "con158.log", LOG_CON_158))
    sin = mr.lee(_escribe(tmp_path, "sin158.log", LOG_SIN_158))
    salida = mr.texto(con, contra=sin)
    assert "l2x0* en la ventana" in salida
    assert "36" in salida and "91 002" in salida          # el contador ve caer los accesos
    assert con.ventana_principal().en_prefijo()[0] < 0.01 * sin.ventana_principal().en_prefijo()[0]


def test_formato_crudo_sin_ventana_pero_con_totales(mr: ModuleType, tmp_path: Path) -> None:
    r = mr.lee(_escribe(tmp_path, "crudo.log", LOG_CRUDO))
    assert r.formato == "memory_region_ops"
    assert r.accesos == 4 and r.regiones["l2x0_cc"].accesos == 3
    assert r.ventanas == {}                              # sin marcas no hay ventana
    assert r.ritmo_ms is not None and r.ritmo_ms < 0.01  # 4 accesos en 1 002,4 ms
    assert any("ventana de entry_resume" in n for n in r.notas)


def test_lineas_crudas_sin_marca_de_tiempo_no_inventan_ritmo(mr: ModuleType, tmp_path: Path) -> None:
    log = LOG_CRUDO.replace("2026-12-01 12:40:0", "")
    r = mr.lee(_escribe(tmp_path, "crudo-sin-ts.log", log))
    assert r.accesos == 4
    assert r.ms is None and r.ritmo_ms is None


def test_log_sin_instrumentar_sale_con_2(mr: ModuleType, tmp_path: Path) -> None:
    ruta = _escribe(tmp_path, "vacio.log", "qemu-system-arm: info: sony-a6000: stage 1 (loader)\n")
    assert mr.main([str(ruta)]) == 2


def test_klog_da_el_tramo_del_reloj_del_invitado(mr: ModuleType, tmp_path: Path) -> None:
    # el klog del invitado escribe segundos con seis decimales: 3,357359 s = 3 357,359 ms
    klog = _escribe(tmp_path, "klog.txt", "\n".join([
        "[ 3.350100] PM: resume of devices",
        "[ 3.357359] entry_resume:43541078",
        "[ 3.458875] liro resume complete",
        "",
    ]))
    ini, fin = mr.ventana_klog(klog)
    assert ini == pytest.approx(3_357.359) and fin == pytest.approx(3_458.875)
    assert fin - ini == pytest.approx(101.516)


# --- el parche: barato, agregado y en los cuatro accesores -------------------------------------

def test_parche_159_cuenta_en_los_cuatro_accesores() -> None:
    texto = PARCHE.read_text(encoding="utf-8")
    assert "qemu/system/memory.c" in texto and "qemu/hw/arm/sony_a6000.c" in texto
    # las cuatro llamadas caen junto a los cuatro accesores (lectura/escritura, con y sin attrs)
    assert texto.count("+    a6k_ct_mmio(mr, false, size);\n     tmp = mr->ops->read("
                       "mr->opaque, addr, size);") == 1
    assert texto.count("+    a6k_ct_mmio(mr, false, size);\n     r = mr->ops->read_with_attrs("
                       "mr->opaque, addr, &tmp, size, attrs);") == 1
    assert '+    a6k_ct_mmio(mr, true, size);' in texto
    assert texto.count("+    a6k_ct_mmio(mr, true, size);\n     if (mr->subpage) {") == 2
    # el enganche del camino caliente es una carga + salto cuando la sonda está apagada
    assert "extern bool a6k_ct_on;" in texto and "if (a6k_ct_on)" in texto
    assert "A6K159_INST" in texto and "return;" in texto


def test_parche_159_no_usa_la_traza_por_acceso() -> None:
    """La lección del tema 56: nada de una línea por acceso."""
    texto = PARCHE.read_text(encoding="utf-8")
    for prohibido in ("trace_memory_region_ops_read(", "trace_memory_region_ops_write(",
                      "trace_event_set_state_dynamic"):
        assert prohibido not in texto
    assert "A6K159 " in texto                        # resumen agregado por stderr
    assert "atexit(a6k_ct_atexit)" in texto          # se puede leer al final de la corrida
    assert "qemu_register_reset(a6k_ct_reset" in texto
    assert "a6k_ct_resumen_ventana" in texto
    assert "memmem" in texto                          # el disparo sale del anillo klog


def test_parche_159_aplica_sobre_la_pila() -> None:
    if not (ARBOL / "qemu/hw/arm/sony_a6000.c").is_file():
        pytest.skip(f"sin árbol del emulador en {ARBOL}")
    res = subprocess.run(["patch", "-p1", "--dry-run", "--fuzz=0", "-i", str(PARCHE)],
                         cwd=ARBOL, capture_output=True, text=True)
    assert res.returncode == 0, res.stdout + res.stderr
    assert "FAILED" not in res.stdout


def test_traza_mmio_delega_en_el_parser(tmp_path: Path) -> None:
    traza = ARBOL / "tools/traza.py"
    if not traza.is_file():
        pytest.skip(f"sin {traza}")
    log = _escribe(tmp_path, "sin158.log", LOG_SIN_158)
    res = subprocess.run([sys.executable, str(traza), "mmio", str(log)],
                         capture_output=True, text=True)
    assert res.returncode == 0, res.stderr
    assert "l2x0_cc" in res.stdout and "entry_resume" in res.stdout
    assert "91 002" in res.stdout


def test_informe_declara_el_comando_y_los_limites() -> None:
    texto = INFORME.read_text(encoding="utf-8")
    assert "A6K159_INST=1" in texto and "mmio_region.py" in texto
    assert "l2x0_cc" in texto and "entry_resume" in texto
    assert "no medido" in texto.lower() or "NO medido" in texto
