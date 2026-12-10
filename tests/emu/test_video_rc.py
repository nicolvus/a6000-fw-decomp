"""D-08 y D-09: la ruta del vídeo, el aplicador del ISP y el motor RC, con sus direcciones (T-F).

Lo que este test vigila, y por qué en bytes y no con una corrida:

* **D-08, quién llama al aplicador.** Hasta el 08-12 se decía «`0x4381D4AC`, sin llamadores
  resueltos, se llama por puntero».  Barriendo las ramas Thumb (`b.w` incluidos, que Ghidra no cuenta
  como llamada) y los punteros de 32 bits sale la cadena entera, y **no hay ningún puntero**: la
  única referencia es un `b.w` desde el *thunk* de `SetDAEParam()` (`0x43AEB564`), al que llama
  `FUN_4379F498` (`bl` en `0x4379F560`), que a su vez llama la etapa CamCore `FUN_438CB270`
  (`bl` en `0x438CB490`, con `[param_2+4] == 2` de por medio).
* **El camino del Picture Profile.** El cargador `0x43817494` **sí** tiene llamador: `bl` en
  `0x43819AB4`, dentro de `FUN_43819A3C`, que es el caso `estado == 2` del despachador
  `FUN_43794E0C` (`tbb`, tabla en `0x43794E2A`: `03 07 0b 0b 0b 0b`), y ese despachador lo llama
  `FUN_43A46EFA` (estado 0 de `[obj+0x66c]`) **solo si `[obj+0x62B] != 0`** (`FUN_43A46EEE`).
  O sea: la condición no es el selector del Backup ni el modo, es un byte del objeto de ajustes que
  se copia del bloque del imager/desarrollado (`0x43846FBC` desde `[r5+0x2c]+0xb0`, `0x43833EA8`
  desde `[settings+0x2a3]`).
* **El consumidor del mensaje `0x4066`.**  No estaba: la tabla de 220 gestores de `0x43FFF30C`
  (entrada `0x43FFF744` → gestor `0x43802A28`) y el despachador `0x438052D8` cierran la ruta del
  PP por el lado del mensaje; lo que falta no es el consumidor, es el byte `[obj+0x62B]` que abre
  el cargador (C-28).
* **D-09, quién decide que el motor RC terminó.** `rcct_DistCorrectionV` (`0x4394171C`) →
  `ResizeVSeqCt` (`0x43944AF0`) → `0x43B4FC02`, que devuelve NULL (y entonces el error es 7) si
  `[slot+0x164] != 0`.  La ranura la cierra el ISR (`0x43941D9C..0x43941FB2` → `0x43946E10` →
  `0x43B50C38`), que pregunta al método de sondeo de la petición (`vtable[2]` de `slot[0x150]`) y
  **solo acepta el valor 1**.  El sondeo lee y escribe tres registros del motor RC en `0xF3880000`
  (`+0x01C[17:16] == 3` = terminado, bit 24 de `+0x2008` y de `+0x6008`), que en el modelo son la
  ventana registro-basura `io-f0`.

El test **no** arranca QEMU por defecto; la corrida de 30 s en Movie vive en `A6K_VIDEO_RC=1`.
"""
from __future__ import annotations

import os
import re
import struct
import sys
import time
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
AVCAM = RAIZ / "analysis/rea-independent/input/av-cam.bin"
BASE = 0x43541000
MAQ = RAIZ / "scripts/emu/maquina"

sys.path[:0] = [str(RAIZ / "scripts"), str(RAIZ / "scripts/emu")]


def _d() -> bytes:
    return AVCAM.read_bytes()


def _hex(va: int, n: int, d: bytes | None = None) -> str:
    d = d if d is not None else _d()
    return d[va - BASE:va - BASE + n].hex()


def _ramas(d: bytes) -> list[tuple[int, int, str]]:
    """`(va del sitio, va del destino, tipo)` de cada `bl`/`b.w` del binario.

    Sin desensamblar el fichero entero: los dos encodings llevan la primera mitad
    `11110 S imm10` y la segunda distingue `bl` (`11`), `b.w` incondicional (`10`, bit 12 a 1) y
    `b<c>.w` (`10`, bit 12 a 0), así que basta recorrer las posiciones de 2 bytes.
    """
    def sx(v: int, bits: int) -> int:
        m = 1 << (bits - 1)
        return (v ^ m) - m

    def destino(hw1: int, hw2: int) -> int:
        s = (hw1 >> 10) & 1
        i1 = 1 ^ (((hw2 >> 13) & 1) ^ s)
        i2 = 1 ^ (((hw2 >> 11) & 1) ^ s)
        val = (s << 24) | (i1 << 23) | (i2 << 22) | ((hw1 & 0x3FF) << 12) | ((hw2 & 0x7FF) << 1)
        return sx(val, 25)

    out = []
    for off in range(0, len(d) - 4, 2):
        hw1, hw2 = struct.unpack_from("<HH", d, off)
        if (hw1 & 0xF800) != 0xF000:
            continue
        m = hw2 & 0xD000
        if m == 0xD000:
            tipo = "bl"
        elif m == 0x9000:
            tipo = "b.w"
        else:
            continue
        out.append((BASE + off, BASE + off + 4 + destino(hw1, hw2), tipo))
    return out


def _sitios(destino: int, tipo: str | None = None) -> list[int]:
    return sorted({a for a, dst, k in _ramas(_d()) if dst == destino and (tipo is None or k == tipo)})


# --- D-08: quién llama al aplicador del ISP ------------------------------------------------

def test_el_aplicador_del_isp_no_tiene_puntero_y_solo_lo_alcanza_un_b_w():
    """`0x4381D4AC` no está en ninguna vtable ni tabla de .data: la única referencia es `b.w`."""
    d = _d()
    for va in (0x4381D4AC, 0x4381D4AD):
        patron = struct.pack("<I", va)
        sitios, i = [], d.find(patron)
        while i >= 0:
            sitios.append(BASE + i)
            i = d.find(patron, i + 1)
        assert sitios == [], f"hay un puntero a {va:#x} en {[hex(s) for s in sitios]}"
    assert _sitios(0x4381D4AC) == [0x43AEB564], "el único salto al aplicador es el thunk de SetDAEParam()"


def test_el_thunk_de_setdaeparam_lo_llama_la_etapa_dae_y_esa_la_camcore():
    """`0x43AEB564` ← `bl` de `0x4379F560` (FUN_4379F498) ← `bl` de `0x438CB490` (FUN_438CB270)."""
    assert _sitios(0x43AEB564, "bl") == [0x4379F560]
    assert _sitios(0x4379F498, "bl") == [0x438CB490]
    # la etapa CamCore solo entra en la DAE con [param_2+4] == 2: `ldr r3,[r6,#4]; cmp r3,#2`
    assert _hex(0x438CB464, 4) == "7368022b"


def test_el_cargador_del_pp_si_tiene_llamador_y_es_el_caso_estado_2():
    """`0x43817494` ← `bl` en `0x43819AB4`, en `FUN_43819A3C` = caso `estado == 2` del `tbb`.

    Tabla `tbb` en `0x43794E2A`: `03 07 0b 0b 0b 0b`; caso 1 (estado 2) salta con `b.w` en
    `0x43794E3C` a `0x43819A3C`.  Antes de esto el cargador estaba dado por «sin llamadores».
    """
    assert _sitios(0x43817494, "bl") == [0x43819AB4]
    assert _hex(0x43794E2A, 6) == "03070b0b0b0b"
    assert _sitios(0x43819A3C, "b.w") == [0x43794E3C]


def test_el_despachador_del_pp_lo_abre_un_byte_del_objeto_de_ajustes():
    """`FUN_43A46EFA` (caso 0 de `[obj+0x66c]`) llama al despachador solo si `[obj+0x62B] != 0`.

    `FUN_43A46EEE` es una instrucción (`ldrb.w r0,[r0,#0x62b]`).  El byte no viene del Backup ni del
    modo: lo copian `0x43846FBC` (desde `[r5+0x2c]+0xb0`) y `0x43833EA8` (desde `[settings+0x2a3]`).
    """
    assert _sitios(0x43794E0C, "bl") == [0x43A46F1A]
    assert _hex(0x43A46EEE, 4) == "90f82b06"
    d = _d()
    assert d[0x43846FB8 - BASE:0x43846FC0 - BASE].hex() == "93f8b03084f82b36"  # ldrb r3,[r3,#0xb0]; strb r3,[r4,#0x62b]

def test_el_mensaje_0x4066_si_tiene_consumidor_una_tabla_de_220_gestores():
    """El mensaje que arma el cargador del PP **sí** tiene consumidor en `av-cam`.

    Tabla de gestores en **`0x43FFF30C`**: 220 entradas de 12 B (`id` u32, gestor u32 con el bit 0 a
    1, banderas u32).  La entrada del `0x4066` está en **`0x43FFF744`** y apunta a **`0x43802A29`**
    (`0x43802A28`).  El despachador es **`0x438052D8`**: recorre la tabla comparando el id de 16 bits
    (`ldrh r5,[r3,r1]` en `0x438052F4`), llama al gestor con `blx r3` (`0x43805302`) y para a las
    220 entradas (`cmp r2,#0xdc` en `0x43805312`).  El gestor vuelca los 54 B del mensaje en
    `[0x43EDF684 + 0x138] = 0x43EDF7BC`.
    """
    d = _d()
    assert struct.unpack_from("<I", d, 0x43FFF30C - BASE)[0] == 0x4000          # primera entrada
    ent = struct.unpack_from("<3I", d, 0x43FFF744 - BASE)                      # id 0x4066
    assert ent == (0x4066, 0x43802A29, 0), [hex(x) for x in ent]
    assert _hex(0x438052F4, 2) == "5d5a"        # ldrh r5,[r3,r1]
    assert _hex(0x43805302, 2) == "9847"        # blx r3
    assert _hex(0x43805312, 2) == "dc2a"        # cmp r2,#0xdc  (220 entradas)
    assert _sitios(0x438052D8, "bl") == [0x437FEEB4]
    # gestor: ldr r3,[pc,#0x144]; add r3,pc; str.w r2,[r3,#0x138]
    assert _hex(0x43802A28, 8) == "514b027a7b44c3f8"        # ldr r3,[pc,#0x144]; ldrb; add r3,pc
    assert _hex(0x43802A2E, 4) == "c3f83821"                # str.w r2,[r3,#0x138]
    ancla = struct.unpack_from("<I", d, 0x43802B70 - BASE)[0]
    assert ancla == 0x006DCC54 and (ancla + 0x43802A30 + 0x138) == 0x43EDF7BC




# --- D-09: quién decide que el motor RC terminó --------------------------------------------

def test_el_7_es_ranura_ocupada_y_no_un_error_del_motor():
    """`0x43B50BA2` devuelve `[slot+0x164]`, y `0x43B4FC02` convierte «distinto de 0» en NULL."""
    assert _hex(0x43B50BA2, 4) == "d0f86401"        # ldr.w r0,[r0,#0x164]
    # la reserva carga la ranura (`ldr r4,[r3,#0x44]`), pregunta su estado y devuelve NULL si no es 0
    assert _hex(0x43B4FC10, 2) == "5c6c"
    ramas = _ramas(_d())
    assert any(dst == 0x43B50BA2 for _a, dst, _k in ramas)


def test_el_veredicto_lo_da_el_sondeo_de_la_peticion_y_solo_vale_1():
    """`0x43B50C38` llama a `vtable[2]` de `slot[0x150]` y el ISR acepta `*out == 1`."""
    d = _d()
    # piVar2 = *(slot + 0x150); iVar1 = (**(*piVar2 + 8))(piVar2, ...)
    assert d[0x43B50C3E - BASE:0x43B50C42 - BASE].hex() == "d0f85041"   # ldr.w r4,[r0,#0x150]
    assert any(dst == 0x43B50C38 for _a, dst, _k in _ramas(d))


def test_los_registros_del_motor_que_el_invitado_espera_y_el_modelo_no_daba():
    """`0x43B5036A` = `(0xF388001C>>16)&3` (3 = terminado) y `0x43B50374` = bit 24 de `0xF3882008`."""
    assert _hex(0x43B5036A, 8) == "4368d869c0f30140"   # ldr r3,[r0,#4]; ldr r0,[r3,#0x1c]; ubfx
    assert _hex(0x43B50374, 8) == "83689868c0f30060"   # ldr r3,[r0,#8]; ldr r0,[r3,#8]; ubfx 24,1
    assert _hex(0x43B502F8, 4) == "59645b6c"           # str r1,[r3,#0x44]; ldr r3,[r3,#0x44]
    # tabla de bases del motor: once palabras, seis ventanas en 0xF3880000
    pals = struct.unpack_from("<32I", _d(), 0x43BD301C - BASE)
    tabla = [f"{w:#010x}" for w in pals[:11]]
    assert tabla.count("0xf3880000") == 6, tabla
    assert tabla[:2] == ["0xf30a0000", "0xf30b0000"], tabla


def test_el_modelo_del_motor_rc_esta_fuera_de_la_pila_y_medido_que_no_basta():
    """El parche `201` se midió: 100 → 84 `RC_ERR:0x07` en 30 s, dentro del ruido. No entra."""
    experimental = MAQ / "experimental/201-rc-estado-motor.patch"
    assert experimental.is_file(), experimental
    orden = [ln.strip() for ln in (MAQ / "orden.txt").read_text().splitlines()
             if ln.strip() and not ln.startswith("#")]
    assert experimental.name not in orden, "el motor RC no está verificado: no entra en la pila"
    texto = experimental.read_text()
    assert "+0x01C bits" in texto and "0x6008 bit 24" in texto and "C-29" in texto


def test_la_ficha_d09_dice_el_eslabon_que_falta():
    """D-09 sigue ACOTADA y la fila nombra el sondeo de la petición, no «falta el codificador»."""
    fila = next(ln for ln in (RAIZ / "docs/emu/DIVERGENCIAS.md").read_text().splitlines()
                if ln.startswith("| D-09 |"))
    celdas = [c.strip() for c in fila.strip().strip("|").split("|")]
    assert celdas[-1] in ("**ACOTADA**", "**CERRADA**"), celdas[-1]
    if celdas[-1] == "**ACOTADA**":
        assert "43B50C38" in fila, fila[:400]


# --- la corrida (opt-in) --------------------------------------------------------------------

@pytest.mark.skipif(not os.environ.get("A6K_VIDEO_RC"),
                    reason="una corrida en Movie son ~2 min: opt-in con A6K_VIDEO_RC=1")
def test_corrida_movie_30_s_cuenta_los_errores_rc(tmp_path):   # pragma: no cover - QEMU
    """Dial en Movie 30 s: el síntoma sigue (83-100 `RC_ERR:0x07` por 30 s, 0 en modo P).

    Deja el JSON si se pasa `A6K_VIDEO_RC_JSON`.  Los números de la ficha (§17.31).
    """
    import json

    import completa as K

    destino = tmp_path / "video"
    destino.mkdir(parents=True, exist_ok=True)
    sd = destino / "sd.img"
    K.sd_crea(sd)
    perfil = K.copia_perfil(destino / "perfil")
    s = K.Sesion(perfil["nand"], destino / "vm", sd=sd, rtc_lost=False,
                 extra=("-M", perfil["props"]))
    res: dict = {}
    try:
        t0 = time.time()
        while time.time() - t0 < 180:
            time.sleep(2)
            png = s.captura(destino / "pantalla.png")
            if not K.negra(png) and not K.dialogo(png):
                break
        s.hmp("qom-set /machine mode-dial 10")
        time.sleep(6)
        res["previos"] = len(re.findall(r"RC_ERR:0x07", "\n".join(s.ulog())))
        t1 = time.time()
        while time.time() - t1 < 30:
            time.sleep(5)
        lineas = "\n".join(s.ulog())
        res["errores"] = len(re.findall(r"RC_ERR:0x07", lineas))
        res["overflow"] = len(re.findall(r"RCV overflow", lineas))
        res["ventana_s"] = round(time.time() - t1, 1)
    finally:
        s.apaga()
    if destino_json := os.environ.get("A6K_VIDEO_RC_JSON"):
        Path(destino_json).write_text(json.dumps(res, indent=1, ensure_ascii=False))
    assert res["errores"] > res["previos"], res     # el síntoma sigue: la ficha no se cierra
