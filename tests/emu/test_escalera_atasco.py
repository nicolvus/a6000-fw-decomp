"""El atasco de `stage 1` se guarda con evidencia, no como «no selló» (D-35).

Medido: de cuatro encendidos en frío después de instalar por USB, uno se quedó en `stage 1 (loader)`
(`runs/esc-sin113`): `avance.json` con una sola fila (`klog: 0`, `ulog: 0`), el `vm/qemu.log` sin una
línea más en 5 min y el arnés terminándolo con un `SIGTERM`. Sin las cuatro CPU y la cola de la consola
del cargador, ese caso solo se puede leer como «la escalera no sella».

`escalera` apunta `atasco.json` cuando el encendido lleva `UMBRAL_ATASCO_S` sin mover `klog`/`ulog`, y
la decisión la toma una función pura (`completa.atasco`), que es lo que se prueba aquí.
"""
from __future__ import annotations

import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(RAIZ / "scripts/emu")]

import completa as K


def test_un_stage1_normal_no_es_atasco():
    """Un `stage 1` normal tarda ~1 s: con 15 s de quietud no hay nada que apuntar."""
    avance = [{"t": 60.0, "klog": 0, "ulog": 0, "ultima": ""}]
    assert K.atasco(avance, 15.0) is None


def test_cuatro_minutos_sin_mover_klog_es_atasco():
    """La forma medida en `runs/esc-sin113`: una fila con `klog: 0` y el `qemu.log` parado."""
    avance = [{"t": 60.0, "klog": 0, "ulog": 0, "ultima": ""}]
    ev = K.atasco(avance, K.UMBRAL_ATASCO_S + 5)
    assert ev is not None
    assert ev["filas"] == 1 and ev["avance_ultimo"]["klog"] == 0
    assert ev["quieto_s"] >= K.UMBRAL_ATASCO_S


def test_sin_avance_todavia_no_se_apunta_nada():
    """Antes de la primera fila no se puede hablar de atasco."""
    assert K.atasco([], 999.0) is None


def test_el_umbral_es_el_de_la_medida():
    """240 s: `stage 1` tarda ~1 s y el `stage 2` del actualizador ~1,8 s; 4 min es atasco seguro."""
    assert K.UMBRAL_ATASCO_S == 240.0


def test_las_marcas_del_cargador_salen_del_qemu_log():
    """La cola que se guarda es la de las etapas, no las 200 000 líneas de la traza."""
    log = """qemu-system-arm: info: sony-a6000: L: stage 1 (loader)
qemu-system-arm: info: sony-a6000: L: check POWER[IC#7 VER.B#00.46 C#00.78]
qemu-system-arm: info: sony-a6000: L: stage 2 — kernel 977820 B @0x81528000 from NAND
qemu-system-arm: info: sony-a6000: L: LD3: Load Image WBI1 MODE#11
qemu-system-arm: info: sony-a6000: power-on (DDR and IRAM cleared)
"""
    marcas = K.marcas_cargador(log)
    assert len(marcas) == 4
    assert marcas[0].endswith("stage 1 (loader)")
    assert any("LD3" in m for m in marcas)


def test_el_ulog_oscilando_no_es_avance():
    """Medido el 08-12 (`runs/d35/usb1`): `klog` 345 y la misma última línea 400 s con `ulog` 313-317."""
    quieta = {"t": 450.0, "klog": 345, "ulog": 317, "ultima": "[    4.863030] Restarting system."}
    otra = {"t": 465.0, "klog": 345, "ulog": 316, "ultima": "[    4.863030] Restarting system."}
    assert K.avanza(quieta, otra) is False
    assert K.atasco([quieta, otra], 400.0) is not None


def test_una_linea_nueva_si_es_avance():
    a = {"t": 0.0, "klog": 345, "ulog": 317, "ultima": "[    4.8] Restarting system."}
    b = {"t": 15.0, "klog": 346, "ulog": 317, "ultima": "[    5.0] ssboot: ok"}
    assert K.avanza(a, b) is True
    # o la misma cuenta con otra última línea (el anillo se reescribe)
    c = {"t": 30.0, "klog": 345, "ulog": 317, "ultima": "[    5.0] ssboot: ok"}
    assert K.avanza(a, c) is True
    assert K.avanza(None, a) is True


def test_escalera_usa_avanza_para_el_reloj_del_atasco():
    """El bucle no puede mirar `ulog`: tiene que preguntar a `avanza`."""
    fuente = (RAIZ / "scripts/emu/completa.py").read_text(encoding="utf-8")
    trozo = fuente[fuente.index("def escalera("):fuente.index("class Servicio:")]
    assert "if avanza(anterior, fila):" in trozo


def test_escalera_apunta_el_atasco():
    """`escalera` escribe `atasco.json` y lo deja en su JSON: el caso no se lee como un no-sellado."""
    fuente = (RAIZ / "scripts/emu/completa.py").read_text(encoding="utf-8")
    trozo = fuente[fuente.index("def escalera("):fuente.index("class Servicio:")]
    assert "atasco.json" in trozo
    assert '"atasco"' in trozo
    assert trozo.index("atasco.json") < trozo.index("escalera.json")


def test_la_gracia_del_atasco_cierra_la_corrida():
    """El atasco no se queda esperando el tope de la escalera: 90 s de gracia y se corta."""
    assert K.corta_por_atasco(None, 1e9) is False                  # sin atasco no se corta nada
    t = 1000.0
    assert K.corta_por_atasco(t, t + K.GRACIA_ATASCO_S - 1) is False   # la gracia se respeta
    assert K.corta_por_atasco(t, t + K.GRACIA_ATASCO_S) is True


def test_el_tope_de_un_encendido_atascado_se_mide_en_minutos():
    """Medido en `runs/d35/usb1`: 28,6 de 53,8 min eran la espera muerta del tope de la escalera.

    El tope del arnés para un encendido que no avanza son `UMBRAL_ATASCO_S` + `GRACIA_ATASCO_S`; si
    sube de 10 min, un encendido atascado vuelve a costar la hora que se midió.
    """
    assert K.UMBRAL_ATASCO_S + K.GRACIA_ATASCO_S <= 600.0


def test_escalera_corta_por_atasco_y_lo_dice_en_su_json():
    """`escalera` cierra la corrida con `corte: "atasco"`: tope del arnés, no un sello."""
    fuente = (RAIZ / "scripts/emu/completa.py").read_text(encoding="utf-8")
    trozo = fuente[fuente.index("def escalera("):fuente.index("class Servicio:")]
    assert "if corta_por_atasco(t_atasco, time.time()):" in trozo
    assert 'corte = "atasco"' in trozo
    assert '"corte": corte' in trozo
    assert trozo.index('corte = "atasco"') < trozo.index("escalera.json")


def test_la_consola_de_depuracion_se_avisa_en_el_json():
    """Con `A6K_DEBUG_CONSOLE=1` la escalera por USB no sella (4 de 4): la corrida lo dice sola.

    Medido el 08-12: las cuatro corridas de `runs/d35` con consola terminan sus 5 pasos y se quedan en
    `Restarting system` (344-345 líneas de `klog`, sin `SSBI`), y las que sellan —`runs/esc184`,
    `esc-h1`, `esc-h2`— no llevaban consola. Un `sellada: false` así no es del modelo.
    """
    fuente = (RAIZ / "scripts/emu/completa.py").read_text(encoding="utf-8")
    trozo = fuente[fuente.index("def escalera("):fuente.index("class Servicio:")]
    assert 'os.environ.get("A6K_DEBUG_CONSOLE")' in trozo
    assert "aviso_consola" in trozo
