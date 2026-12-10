"""La ruta del Picture Profile, medida: se vigila el ISP y no solo los píxeles (D-08).

Medido el 08-12-2026 (`runs/d08-isp2`, `runs/d09-video`, perfil «cámara en uso» con dos QEMU):

* el invitado **sí** escribe el ISP: al arrancar deja una curva de tono real de 96 palabras en
  `0xF3215300` (0x0000000F, 0x0000001E, 0x00000033…) y **otra** en `0xF3015300`; al girar el dial a
  Movie reescribe la segunda (96 palabras distintas) y 6 más de `0xF3015600`;
* el selector del PP (`Backup 0x107031C`) **no** mueve nada: cuatro volcados idénticos palabra a
  palabra con PP1, con PP10 y con Off;
* y los dos JPEG salen con los **mismos píxeles** (`sha256` de los píxeles `58e5c175d6a72168`, media
  `[104.5, 105.2, 104.7]`), que es el fotograma que el modelo del codificador pinta desde su propia
  fuente (`-global cxd90014-sa.still-source=…`), no del YC del invitado.

Este test vigila las tres piezas que sostienen la ficha: el analizador del volcado (`xp` del monitor),
el id del selector en `av-cam` y el mensaje `0x4066` con el que el cargador del PP lo publica.
"""
from __future__ import annotations

import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
AVCAM = RAIZ / "analysis/rea-independent/input/av-cam.bin"
BASE_AVCAM = 0x43541000
sys.path[:0] = [str(RAIZ / "scripts"), str(RAIZ / "scripts/emu")]

import camara as C


def test_lee_xp_entiende_la_salida_del_monitor():
    """`xp /Nxw` del monitor de QEMU: dos palabras por línea, dirección a la izquierda."""
    texto = ("00000000f3215300: 0x0000000f 0x0000001e 0x00000033 0x00000043\n"
             "00000000f3215310: 0x00000054 0x00000065\n")
    assert C.lee_xp(texto) == [0x0F, 0x1E, 0x33, 0x43, 0x54, 0x65]


def test_lee_xp_no_inventa_palabras_si_el_monitor_no_contesta():
    """Sin líneas con dirección no hay palabras: se dice vacío, no se rellena con ceros."""
    assert C.lee_xp("") == []
    assert C.lee_xp("error: no such device\n") == []
    assert len(C.lee_xp("00000000f3215300: 0x0000000f 0x0000001e\n", 96)) == 2


def test_el_selector_del_pp_se_lee_una_sola_vez_en_av_cam():
    """`0x107031C` es una constante única y es el primer id de la tabla del cargador del PP."""
    datos = AVCAM.read_bytes()
    patron = (0x0107031C).to_bytes(4, "little")
    sitios = [BASE_AVCAM + i for i in range(len(datos)) if datos.startswith(patron, i)]
    assert sitios == [0x43817724], [hex(s) for s in sitios]


def test_el_cargador_del_pp_publica_el_mensaje_0x4066():
    """El cargador `0x43817494` no escribe el ISP: arma un mensaje de 0x36 B con el id 0x4066.

    Medido el 08-12-2026 con REA sobre el `av-cam` de fábrica (`FUN_43817494`: 32 lecturas de
    `0x435613b0`, `local_7e = 0x4066`, `local_80[0] = 5`, `FUN_4381a138(dir, msg, 0x36)`).  Es el
    eslabón que el punteado de la aceptación no dispara: escribir el byte del Backup no genera este
    mensaje, y por eso el invitado no reprograma el ISP.
    """
    datos = AVCAM.read_bytes()
    # `movw r1,#0x4066` + `movs r2,#0x36` en 0x43817B72/0x43817B76, justo antes del `bl 0x4381A138`
    firma = bytes.fromhex("44f266013622")
    sitio = datos.find(firma)
    assert sitio >= 0, "no está el armado del mensaje 0x4066"
    va = BASE_AVCAM + sitio
    assert 0x43817494 <= va < 0x43817ba8, hex(va)
