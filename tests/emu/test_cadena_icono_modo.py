"""La cadena que pinta la letra de modo (A/P/S/M) y lee el dial no la toca el CFW.

Lo que se vigila, y por qué (E3 del arnés, 09-12-2026: «en A la pantalla muestra P un segundo y
vuelve a A»):

  * `scripts/emu_pruebas/cadena_icono_modo.py` compara los `/usr` de fábrica (`firmware/extracted/fw321`,
    el árbol del que sale el CFW) con los que instala el paquete 4.34 y exige que **ningún byte** cambie
    dentro de los tramos medidos de la cadena del icono de modo: `getExposureMode` (modo → icono),
    `getRecViewFromDial` (posición del dial), los dos `str r3,[vista,#0x230]` y la llamada a
    `setInitForRec` en `viewUnified2`; y `GetEventStatus`, `callback_mode_dial`, `setModeDialKeyInh`,
    `setPhysicalKeyInh` y `getInputEventStatus` en `libObj`.
  * Los ganchos de `av-cam` de todos los ajustes del CFW **sólo leen** el Backup (`Backup_read`,
    `0x435613b0`): si alguno escribiera, el byte vigilado podría ser el del modo de grabación. La prueba
    es estática y no necesita QEMU.
  * El registro de plataforma (D-43a…D-43g) no acepta una conclusión sobre `libObj` sacada del gdbstub:
    por eso esta cadena se vigila por bytes, no por traza.

Se salta sola si faltan los artefactos de la build (no se versionan): el árbol de fábrica sí está
versionado, el paquete del CFW no.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
sys_path = RAIZ / "scripts/emu_pruebas"
CFW = RAIZ / "build/cfw434/stage/files/lib"
FABRICA = (RAIZ / "firmware/extracted/fw321/firmware.tar_unpacked/0700_part_image/dev"
                 / "nflasha15_unpacked_unpacked/lib")
PARCHES = tuple((RAIZ / "scripts/gui").glob("*_avcam_patch.py")) + (
    RAIZ / "scripts/gui/min_ss_patch.py",
    RAIZ / "scripts/gui/avcam_dinamico.py",
    RAIZ / "scripts/gui/cfw_ajustes.py",
)


@pytest.fixture(scope="module")
def cadena():
    import importlib.util

    spec = importlib.util.spec_from_file_location("cadena_icono_modo", sys_path / "cadena_icono_modo.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.mark.skipif(not CFW.is_dir(), reason="no está la build del CFW (build/cfw434/stage/files/lib)")
def test_el_cfw_no_toca_la_cadena_del_icono_de_modo(cadena):
    r = cadena.compara()
    tocados = [p for p in r["protegidos"] if p["toca"]]
    assert tocados == [], f"el CFW cambia bytes de la cadena del icono de modo: {tocados}"
    # control: la comparación mira algo de verdad (si los ficheros fuesen idénticos, el test no probaría nada)
    assert r["ficheros"]["viewUnified2.so"]["bytes_distintos"] > 0, "los ficheros comparados son idénticos: revisa las rutas"
    assert r["ficheros"]["libObj.so"]["bytes_distintos"] > 0


@pytest.mark.skipif(not CFW.is_dir(), reason="no está la build del CFW")
def test_los_tramos_vigilados_existen_en_los_dos_ficheros(cadena):
    """Un desplazamiento fuera del fichero haría pasar el test sin mirar nada."""
    for fichero in sorted({t[0] for t in cadena.TRAMOS}):
        n = min((FABRICA / fichero).stat().st_size, (CFW / fichero).stat().st_size)
        for _, desde, hasta, que in (t for t in cadena.TRAMOS if t[0] == fichero):
            assert hasta < n, f"{fichero}: tramo 0x{hasta:x} ({que}) fuera del fichero ({n} B)"


# Rutinas de `av-cam` con dirección conocida que los ganchos del CFW pueden usar. Si aparece otra
# `0x4356xxxx` hay que clasificarla: `Backup_write` caería en este rango y podría clavar el byte del
# modo de grabación, que es justo lo que este fichero vigila.
BACKUP_READ = "435613b0"
CLASIFICADAS = {BACKUP_READ: "Backup_read (sólo lectura)", "43561164": "malloc", "43561180": "free"}


def test_los_ganchos_de_avcam_solo_leen_el_backup():
    """Ningún gancho del CFW en `av-cam` usa una rutina de Backup distinta de `Backup_read`."""
    assert PARCHES, "no se encontraron los módulos de parche"
    vistas: dict[str, list[str]] = {}
    for ruta in PARCHES:
        if not ruta.is_file():
            continue
        for m in re.finditer(r"0x(4356[0-9a-fA-F]{4})", ruta.read_text(errors="replace")):
            vistas.setdefault(m.group(1).lower(), []).append(ruta.name)
    assert BACKUP_READ in vistas, "ningún módulo llama a Backup_read: ¿cambió el nombre de la rutina?"
    sin_clasificar = {k: v for k, v in vistas.items() if k not in CLASIFICADAS}
    assert sin_clasificar == {}, f"rutinas de av-cam sin clasificar (¿una escritura del Backup?): {sin_clasificar}"
