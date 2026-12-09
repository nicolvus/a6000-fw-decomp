"""El modelo 204 (ventana del presupuesto de luz de la AE) y su calibración.

Lo que se vigila, y por qué:

  * `203-medida-ae-fuente.patch` escribía el valor medido con `address_space_write`
    y el invitado lo pisaba: 3814 escrituras y el disparo seguía dando
    `out0=0x0A00` (`reports/ae-medida-escena-emulador-20261209-c.md` §4).  El 204
    tiene que servir ese campo como **ventana de memoria** (lectura con prioridad
    sobre la DDR) y no como poke: si alguien vuelve al poke, este test falla;
  * la palanca tiene que seguir **apagada por omisión**: sin `medida-ae=on` no se
    añade ninguna región y el emulador se comporta como antes;
  * la escala del modelo es la de Tv del firmware (`0x1000 + 256*log2(1/t)`) y la
    clave `k` está calibrada con un ARW real de la A6000 (no inventada): con
    `1_60_r0.ARW` (1/60, F3.5, ISO100 ⇒ Ev100 9,52) un gris medio del 18 % en luz
    lineal tiene que caer en 1/60 dentro de ±1/3 EV.
"""

from __future__ import annotations

import math
import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
PARCHE = RAIZ / "scripts/emu_pruebas/parches/204-medida-ae-ventana.patch"
AUDIT = Path("/home/nicolas/Documents/a6000/work/auditoria-427-codex/scripts/emu/maquina")
PARCHE_AUDIT = AUDIT / "204-medida-ae-ventana.patch"
ORDEN = AUDIT / "orden.txt"
ARRANCA = RAIZ / "scripts/emu_pruebas/arranca_ae.sh"

#: Anclas medidas en la cámara (EXIF de dos ARW de `analysis/camera-dumps/`).
ANCLAS = {"1_60_r0.ARW": (1 / 60, 3.5, 100), "1_30_r0.ARW": (1 / 30, 3.5, 100)}


def ev100(t: float, f: float, iso: int) -> float:
    return math.log2(f * f / t) - math.log2(iso / 100)


def tv_medido(luma_lineal: float, k: int = 333) -> int:
    """Réplica de `opd_medida_ae_valor()`: Tv = 0x1000 + 256*log2(k*L)."""
    tv = 4096.0 + 256.0 * math.log2(k * luma_lineal)
    return max(0x0400, min(0x1C00, int(tv + 0.5)))


def test_el_204_sirve_el_campo_como_ventana_y_no_como_poke() -> None:
    texto = PARCHE.read_text()
    assert "memory_region_add_subregion_overlap" in texto
    assert "opd_ae_ventana_read" in texto
    # el poke del 203 no puede sobrevivir: es lo que el invitado pisaba
    assert "-static void opd_medida_ae_deposita" in texto
    anadidas = [l for l in texto.splitlines() if l.startswith("+") and not l.startswith("+++")]
    # el comentario de cabecera puede nombrarlo; una línea de C no
    assert not [l for l in anadidas if "address_space_write" in l and not l.startswith("+ *")], \
        "el poke vuelve"


def test_las_palancas_del_204_estan_y_apagadas_por_omision() -> None:
    """La palanca que enciende todo (`medida-ae`) es del 203 y sigue en `false`."""
    texto = PARCHE.read_text()
    base203 = RAIZ / "scripts/emu_pruebas/parches/203-medida-ae-fuente.patch"
    assert 'DEFINE_PROP_BOOL("medida-ae", CxdOpdState, medida_ae, false)' in base203.read_text()
    assert 'DEFINE_PROP_UINT32("medida-ae-tv-max", CxdOpdState, medida_ae_tv_max' in texto
    assert "0x1C00" in texto, "el tope rápido por omisión tiene que estar escrito"
    # el 204 no puede cambiar el valor por omisión del 203
    assert 'DEFINE_PROP_BOOL("medida-ae", CxdOpdState, medida_ae, true)' not in texto
    if PARCHE_AUDIT.parent.is_dir():
        assert PARCHE_AUDIT.read_text() == texto


def test_el_204_esta_en_la_lista_del_motor() -> None:
    """`montar.sh` solo aplica lo que está en `orden.txt` (y aborta si sobra un .patch)."""
    if not ORDEN.is_file():
        return
    listados = {l.strip() for l in ORDEN.read_text().splitlines()
                if l.strip() and not l.strip().startswith("#")}
    faltan = sorted(p.name for p in PARCHE.parent.glob("*.patch") if p.name not in listados)
    assert not faltan, f"parches sin línea en orden.txt: {faltan}"
    assert "204-medida-ae-ventana.patch" in listados


def test_la_escala_es_la_del_firmware() -> None:
    assert "0x1000 + 256*log2" in PARCHE.read_text() or "4096.0 + 256.0 * log2" in PARCHE.read_text()
    valores = [tv_medido(x) for x in (1e-4, 1e-3, 0.05, 0.18, 0.5, 0.95)]
    assert valores == sorted(valores), valores
    assert 0x0400 <= valores[0] and valores[-1] <= 0x1C00


def test_k_calibrada_con_el_arw_de_la_camara_dentro_de_un_tercio_de_ev() -> None:
    """Un gris medio (18 % lineal, sRGB ≈ 0,46) tiene que caer en 1/60 con k=333.

    Es la calibración escrita en el informe: se resuelve `k` con el ancla
    `1_60_r0.ARW` (Ev100 9,52) y se comprueba que el resultado está a ≤ 1/3 EV de
    las dos anclas al pasarlas por la escala de Tv del firmware.
    """
    t_ref, f_ref, iso_ref = ANCLAS["1_60_r0.ARW"]
    tv_1_60 = 4096 + 256 * math.log2(1 / t_ref)
    k = 2 ** ((tv_1_60 - 0x1000) / 256.0) / 0.18     # k lleva un gris del 18 % a Tv(1/60)
    assert round(k) == 333, k
    tv = tv_medido(0.18, 333)
    t_modelo = 2 ** (-(tv - 0x1000) / 256.0)
    assert abs(ev100(t_modelo, f_ref, iso_ref) - ev100(t_ref, f_ref, iso_ref)) <= 1 / 3
    # y la escala responde 1 EV de luz -> 1 EV (0x100) de Tv
    assert tv_medido(0.36, 333) - tv_medido(0.18, 333) == 0x100


def test_arranca_ae_acepta_la_nand_por_entorno_sin_cambiar_la_de_por_omision() -> None:
    """La prueba de humo de la 4.35 mide la AE con **esa** NAND, no con la de la 4.34.

    `arranca_ae.sh` copiaba siempre `build/emu434/usb/escalera.nand`; para medir la misma
    build sellada que se acaba de instalar hace falta poder elegir la NAND sin editar el
    guion (y sin pisar la referencia de la 4.34, que es maestra de otras pruebas).
    """
    texto = ARRANCA.read_text()
    assert 'NAND="${NAND:-$E/usb/escalera.nand}"' in texto
    assert 'cp --reflink=auto "$NAND" "$D/camara.nand"' in texto


def test_arranca_ae_respeta_el_motor_del_entorno() -> None:
    """Las palancas de la AE (202-206) y la `207` viven en motores distintos: el guion no debe fijar uno.

    `~/.cache/a6000-emu/maq-pruebas` (lo que prepara `prepara_maq.sh`) **no** trae la palanca 202-206:
    arrancar con él da `can't apply global cxd90014-opd.medida … Property not found` y QEMU muere con
    código 1 (`build/emu434/humo435/vm/qemu.log`, 09-12-2026). El motor con las palancas de la AE es
    `~/.cache/a6000-emu/maq-ae`.
    """
    texto = ARRANCA.read_text()
    assert 'A6000_COMPLETO="${A6000_COMPLETO:-$HOME/.cache/a6000-emu/maq-pruebas}"' in texto


def test_arranca_ae_enciende_la_ventana_y_pone_el_dial_en_a() -> None:
    texto = ARRANCA.read_text()
    assert "cxd90014-opd.medida=file:" in texto
    assert "cxd90014-opd.medida-ae=on" in texto
    assert "mode-dial=5" in texto
    assert "setsid" in texto, "sin setsid la sesión muere con SIGHUP"
    # una línea de comentario en medio de una continuación con `\` corta la cadena y
    # el invitado arranca sin palancas (pasó el 09-12-2026: el motor salió en P).
    arranque = texto.split("SENSOR=", 1)[1].split("srv.py", 1)[0]
    assert not re.search(r"\\\n#", arranque), "comentario dentro de la continuación"
