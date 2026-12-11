#!/usr/bin/env python3
"""Tramo C — lo que el **firmware** deja en el ISP para un look de Film, y si coincide con el modelo.

Dos puntos de medida, porque el modelo puede no devolver la SRAM:

* **Las 8 SRAM del ISP** (`HW+0x17000…0x17800`, `HW = 0xF3000000`, el mismo `base` que el copiador del gamma
  `0x43B67414` escribe en `+0x15300`): el escritor de la tabla es `0x43b67a68` (`0x43b67918`, `tbb` de 8 casos) y
  reparte los `0x654` B en bancos de `0x12c, 0xf0, 0xf0, 0xc0, 0xc8, 0xa0, 0xa0, 0x80` B (75, 60, 60, 48, 50, 40,
  40, 32 palabras; G90 §C, `tests/test_g90_lut_opt.py`). Se leen con `xp`/`pmemsave` del monitor, que pasan por el
  espacio de direcciones del modelo (**no** por la DDR del invitado): si devuelve ceros con una tabla no nula, el
  modelo no implementa esa ventana (D-06: MMIO no decodificado = 0) y se dice tal cual.
* **El punto de escritura** (lo que el firmware *entrega* al hardware): se escribe `fee7` (`b .`) en la PA de una
  instrucción Thumb y se congela esa CPU ahí (parche `213`, `qom-set /machine poke PA=BYTES`, el método de
  `tests/emu/test_parche_213_poke.py`). En `0x43B67A68` (entrada del copiador) `R0` = base del ISP y `[R1+4]` = el
  búfer de `0x654` B en orden de hardware; en `0x4381D308` (llamada SA) el puntero va en `R3`. Se vuelca ese búfer
  desde la RAM del invitado, que es el material con el que el hardware formaría las 8 SRAM.

Las 405 palabras de 21 bits (`(c0<<14)|(c1<<7)|c2`, c = delta s7 de 7 bits) se obtienen del búfer de `0x654` B con
la permutación `0x43BEF2AC` (orden lógico `j*81+a*9+b`, G71/G90), y se comparan con `film_userland.blob_esperado()`
(lo que el userland publica) y con `cube_a6000.empaqueta_hw()` (el modelo del ISP que usa el anfitrión).

La curva T del look la escribe `film_patch` en la ranura `c68[8]` (`VA 0x440013EC`, un **puntero** a 1024 u16): se
lee el puntero del invitado y luego la curva, y se compara con los `0x1000…0x17FF` del blob («FILM»).

Uso (raíz del repo; `--sock` de una sesión viva, o `--paquete/--carpeta` para arrancarla):

    A6000_FILM_OF=analysis/lut/of6k/catalogo.json \\
    sh scripts/agent/pesado.sh -m 5G $P scripts/emu_pruebas/lee_isp_film.py \\
        --sock build/emu435/isp-film/of2/api.sock \\
        --looks analysis/lut/of6k/looks-todos.npz --look 1 --look 42 --look off \\
        --salida reports/evidence/isp-film-20261211

(`--look` = número de la lista única o `off`; `42` es el primero `of_*` del catálogo de 69 looks.  Con `--paquete`
y `--carpeta` el guion arranca la sesión él mismo, y `--nand-base` elige el chip de partida.)
"""
from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import re
import struct
import sys
import time
from collections import Counter
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(RAIZ / "scripts"), str(RAIZ / "scripts/emu"), str(RAIZ / "scripts/emu_pruebas"),
                str(RAIZ / "scripts/lut"), str(RAIZ / "scripts/gui")]

# --------------------------------------------------------------------------- direcciones medidas (bytes)
ISP = 0xF3000000                       # base del bloque de color; `0x43b67a68` la recibe en R0 (medido)
BANCOS = ((0x17000, 0x12C), (0x17200, 0x0F0), (0x17300, 0x0F0), (0x17400, 0x0C0),
          (0x17500, 0x0C8), (0x17600, 0x0A0), (0x17700, 0x0A0), (0x17800, 0x080))
TAM = 0x654                            # 405 palabras × 4 B = suma de los 8 bancos
COPIADOR = 0x43B67A68                  # copiador SA: R0 = base, [R1+4] = búfer de 0x654 B
SITIO_SA = 0x4381D308                  # `bl 0x43b67a68` de la ruta SA: R3 = tabla
SITIO_MEMCPY = 0x4381D372              # ruta MOV/MON/CAP (`memcpy`): R1 = tabla
PERM = 0x43BEF2AC                      # permutación de 405 nodos (u16 cada uno), G71/G90
C68_8 = 0x440013EC                     # c68[8]: puntero a la curva T de 1024 u16 (film_patch, G98)
IDENTIDAD = 0x43BFAF2A                 # la curva identidad de fábrica de esa ranura (Off)
OTRO = 0x43FA4200                      # no se usa: la tabla del look la pone la cueva (malloc), no una zona fija
GAMMA = 0xF3015300                     # control positivo: aquí el modelo sí devuelve lo que escribe el invitado
GAMMA_N = 96
T_N, T_BYTES = 1024, 2048
NY, NC = 5, 9
N_NODOS = NY * NC * NC                 # 405
DESPLAZAMIENTO_KERNEL = 0x40000000     # PA = VA + 0x40000000 (medido con `gva2gpa`, 199/203)
LOOKS = RAIZ / "analysis/lut/g97/looks.npz"

#: Puntos donde congelar la CPU para leer la tabla que el firmware entrega al hardware.
PUNTOS = ({"va": COPIADOR, "como": "copiador SA (0x43b67a68)", "tabla": ("[R1+4]", "R1")},
          {"va": SITIO_SA, "como": "llamada SA (0x4381d308)", "tabla": ("R3", "R3")},
          {"va": SITIO_MEMCPY, "como": "memcpy MOV/MON/CAP (0x4381d372)", "tabla": ("R1", "R1")})


# --------------------------------------------------------------------------- sesión: objeto, cliente o socket
class Sesion:
    """La cámara emulada vista como lo único que hace falta aquí: `memoria(pa, n)` y `hmp(orden)`.

    Acepta un `completa.Sesion` (tiene los dos), un cliente de la API (`restaura.Cliente`, con `pide()`) o la ruta
    del `api.sock`/de la carpeta de la sesión (se abre un cliente).  Así la misma función vale para una sesión que
    arrancó otro guion (`arranca_paquete.py`, `srv.py`) y para una que se arranca aquí.
    """

    def __init__(self, sesion) -> None:
        self.propio = None
        if isinstance(sesion, (str, Path)):
            import restaura

            ruta = Path(sesion)
            if ruta.is_dir():
                ruta = ruta / "api.sock"
            self.propio = restaura.Cliente(ruta)
            self.cli = self.propio
            self.obj = None
        else:
            self.obj = sesion
            self.cli = sesion if hasattr(sesion, "pide") else None

    def hmp(self, orden: str) -> str:
        if self.obj is not None and hasattr(self.obj, "hmp"):
            return self.obj.hmp(orden)
        return self.cli.pide({"cmd": "hmp", "orden": orden}).get("salida") or ""

    def memoria(self, pa: int, n: int) -> bytes:
        if self.obj is not None and hasattr(self.obj, "memoria"):
            return self.obj.memoria(pa, n)
        return bytes.fromhex(self.cli.pide({"cmd": "memoria", "pa": pa, "n": n}).get("hex") or "")

    def pide(self, peticion: dict) -> dict:
        """`ajuste`, `backup`, `tecla` y `parar`: por la API si la hay, o con `camara` sobre el objeto del arnés."""
        if self.cli is not None:
            return self.cli.pide(peticion)
        import camara as C

        cmd = peticion.get("cmd")
        if cmd == "ajuste":
            return C.pon_en_ram(self.obj, int(peticion["id"]), bytes.fromhex(str(peticion["valor"])))
        if cmd == "backup":
            v = C.backup(self.obj, int(peticion["id"]))
            return {"ok": v is not None, "hex": v.hex() if v else None}
        if cmd == "tecla":
            self.obj.tecla(str(peticion["k"]), int(peticion.get("ms", 300)))
            return {"ok": True}
        if cmd == "parar":
            self.obj.para()
            return {"ok": True, "parada": True}
        raise TypeError(f"esta sesión no habla la orden {cmd!r}")

    def cierra(self) -> None:
        if self.propio is not None:
            self.propio.cierra()


# --------------------------------------------------------------------------- 0x654 B ↔ 8 bancos ↔ 405 × 21 bits
def bancos_de(b654: bytes) -> list[bytes]:
    """El búfer de `0x654` B partido como lo escribe el hardware: `0x12c, 0xf0, 0xf0, 0xc0, 0xc8, 0xa0, 0xa0, 0x80`."""
    if len(b654) != TAM:
        raise ValueError(f"el búfer del ISP mide {TAM:#x} B, no {len(b654):#x}")
    fuera, i = [], 0
    for _, n in BANCOS:
        fuera.append(b654[i:i + n])
        i += n
    return fuera


def de_bancos(bancos: list[bytes]) -> bytes:
    """Inversa de `bancos_de` (concatena en el orden del hardware)."""
    if len(bancos) != len(BANCOS):
        raise ValueError(f"son {len(BANCOS)} bancos, no {len(bancos)}")
    if [len(b) for b in bancos] != [n for _, n in BANCOS]:
        raise ValueError(f"tamaños de banco {[len(b) for b in bancos]} distintos de {[n for _, n in BANCOS]}")
    return b"".join(bancos)


def palabras_21(b654: bytes, perm: list[int]) -> list[tuple[int, int, int]]:
    """Las 405 palabras de 21 bits en orden lógico `j*81+a*9+b`, con los 3 deltas de 7 bits **sin signo**.

    Palabra del búfer `perm[i]` = `(c0&0x7f)<<16 | (c1&0x7f)<<8 | (c2&0x7f)` (empaquetador `0x437a198c`, G71);
    el signo es de complemento a dos de 7 bits (cada campo ≥ 0x40 es negativo; ver `signo`).
    """
    if len(b654) != TAM:
        raise ValueError(f"el búfer del ISP mide {TAM:#x} B, no {len(b654):#x}")
    if len(perm) != N_NODOS:
        raise ValueError(f"la permutación tiene {len(perm)} entradas, no {N_NODOS}")
    fuera = []
    for i in range(N_NODOS):
        w = struct.unpack_from("<I", b654, 4 * perm[i])[0]
        fuera.append((w >> 16 & 0x7F, w >> 8 & 0x7F, w & 0x7F))
    return fuera


def signo(c: int) -> int:
    """Delta de 7 bits (complemento a dos) → entero con signo (−64…63)."""
    return c - 128 if c & 0x40 else c


def empaqueta_palabras(vals: list[tuple[int, int, int]], perm: list[int]) -> bytes:
    """Inversa de `palabras_21`: 405 deltas (se enmascaran a 7 bits) → los `0x654` B del hardware."""
    if len(vals) != N_NODOS:
        raise ValueError(f"son {N_NODOS} nodos, no {len(vals)}")
    out = bytearray(TAM)
    for i, (c0, c1, c2) in enumerate(vals):
        struct.pack_into("<I", out, 4 * perm[i], (c0 & 0x7F) << 16 | (c1 & 0x7F) << 8 | (c2 & 0x7F))
    return bytes(out)


def nodos_por_banco(perm: list[int]) -> list[list[int]]:
    """Qué nodos lógicos (`j*81+a*9+b`) caen en cada banco: lo que espera la partición por paridad de G90 §C."""
    fuera: list[list[int]] = [[] for _ in BANCOS]
    for i in range(N_NODOS):
        pos = 4 * perm[i]
        ini = 0
        for k, (_, n) in enumerate(BANCOS):
            if ini <= pos < ini + n:
                fuera[k].append(i)
                break
            ini += n
        else:                                    # la permutación no es de 0…404
            raise ValueError(f"la permutación lleva el nodo {i} fuera de los bancos ({pos:#x})")
    return fuera


def paridad(i: int) -> tuple[int, int, int]:
    """(j%2, a%2, b%2) del nodo lógico `i`."""
    j, a, b = i // 81, i // 9 % 9, i % 9
    return (j % 2, a % 2, b % 2)


def permutacion_de_la_imagen(img: bytes | None = None) -> list[int]:
    """Los 405 u16 de `0x43BEF2AC` leídos de `av-cam.bin` (la misma tabla que usa la cueva del núcleo)."""
    import cube_a6000 as C

    img = img if img is not None else C.BIN.read_bytes()
    return list(struct.unpack_from("<405H", img, PERM - C.BASE))


# --------------------------------------------------------------------------- comparación con el modelo
def _difs(a: bytes, b: bytes) -> list[int]:
    return [i for i in range(min(len(a), len(b))) if a[i] != b[i]]


def _campos(b654: bytes) -> list[tuple[int, int, int]]:
    """Los 3 campos de 7 bits de cada palabra, en el orden **físico** del búfer (sin permutación)."""
    return [(b654[4 * i + 2] & 0x7F, b654[4 * i + 1] & 0x7F, b654[4 * i] & 0x7F) for i in range(TAM // 4)]


def _palabras_fisicas(b654: bytes) -> list[bytes]:
    """Las 405 palabras de 4 B **en el orden del búfer** (sin permutación): para comparar contenidos."""
    return [b654[4 * i:4 * i + 4] for i in range(TAM // 4)]


def _de_campos(campos: list[tuple[int, int, int]]) -> bytes:
    out = bytearray(TAM)
    for i, (c0, c1, c2) in enumerate(campos):
        out[4 * i:4 * i + 3] = bytes((c2 & 0xFF, c1 & 0xFF, c0 & 0xFF))
    return bytes(out)


def diagnostico(fuente: bytes, esperado: bytes) -> list[dict]:
    """Por qué no coinciden dos búferes de `0x654` B: tamaño, orden de bancos, signo, escala, endianness, 7/8 bits.

    No adivina: cada hipótesis se prueba transformando un lado y se queda con las que hacen iguales los dos.
    """
    fuera: list[dict] = []
    if len(fuente) != len(esperado):
        fuera.append({"diferencia": "tamaño", "aplica": True,
                      "detalle": f"{len(fuente):#x} B frente a {len(esperado):#x} B"})
        return fuera
    fb, eb = bancos_de(fuente), bancos_de(esperado)
    palabras_a, palabras_b = _palabras_fisicas(fuente), _palabras_fisicas(esperado)
    if Counter(fb) == Counter(eb):                     # los mismos 8 bancos (con sus tamaños)
        if fb == eb:
            fuera.append({"diferencia": "orden de bancos", "aplica": False,
                          "detalle": "mismos 8 bancos, en el mismo orden"})
        else:
            orden = [eb.index(b) for b in fb]
            fuera.append({"diferencia": "orden de bancos", "aplica": True,
                          "detalle": f"el banco k de la fuente es el {orden} del modelo"})
    elif Counter(palabras_a) == Counter(palabras_b):
        fuera.append({"diferencia": "orden de bancos", "aplica": True,
                      "detalle": "las 405 palabras son las mismas, repartidas en otro orden (bancos o nodos)"})
    else:
        fuera.append({"diferencia": "orden de bancos", "aplica": False,
                      "detalle": "el contenido no es el mismo conjunto de palabras"})
    cf, ce = _campos(fuente), _campos(esperado)
    # signo: los campos del modelo con complemento a dos de 7 bits frente a magnitud y signo (y al revés)
    sm = lambda c: (0x40 | (128 - c & 0x3F) if c & 0x40 else c) & 0x7F        # dos bits → mag+signo
    fuera.append({"diferencia": "signo (magnitud y signo)", "aplica": _de_campos([tuple(sm(c) for c in w) for w in ce]) == fuente})
    # escala: los deltas del modelo ×2 / ÷2 (28 bits no caben: se mira solo donde no desborda)
    fuera.append({"diferencia": "escala", "aplica": any(
        all((f == (e * 2 & 0x7F) or (f == 0 and e * 2 > 0x7F)) for f, e in zip(wf, we)) and wf != we
        for wf, we in [(cf[i], ce[i]) for i in range(len(cf))])})
    # extremo de la palabra: (c0<<16|c1<<8|c2) frente a (c2<<16|c1<<8|c0)
    fuera.append({"diferencia": "orden de componentes en la palabra", "aplica":
                  _de_campos([(w[2], w[1], w[0]) for w in ce]) == fuente})
    # 8 bits por componente (16 bits no caben en 0x654; el ISP usa 7) → el byte alto de cada palabra no es 0
    altos = sum(1 for i in range(TAM // 4) if fuente[4 * i + 3])
    fuera.append({"diferencia": "7 bits frente a 8", "aplica": altos > 0,
                  "detalle": f"{altos} palabras con el byte +3 distinto de 0"})
    # endianness de la palabra
    fuera.append({"diferencia": "extremo de la palabra (endianness)", "aplica":
                  b"".join(fuente[4 * i:4 * i + 4][::-1] for i in range(TAM // 4)) == esperado})
    return fuera


def compara(fuente: bytes, esperado: bytes) -> dict:
    """Byte a byte: ¿lo que el firmware entrega es lo que dice el modelo?  Si no, `diagnostico` dice en qué."""
    difs = _difs(fuente, esperado)
    igual = not difs and len(fuente) == len(esperado)
    return {"igual": igual, "bytes": len(esperado), "n_bytes_distintos": len(difs),
            "primeros_distintos": [f"0x{i:03x}" for i in difs[:12]],
            "sha256_fuente": hashlib.sha256(fuente).hexdigest(),
            "sha256_esperado": hashlib.sha256(esperado).hexdigest(),
            "diagnostico": [] if igual else diagnostico(fuente, esperado)}


# --------------------------------------------------------------------------- lectura del invitado
def registros(texto: str) -> list[dict[str, int]]:
    """Un dict por CPU con R0…R15 y CPSR, del `info registers` del monitor (`CPU#N` separa)."""
    fuera = []
    for trozo in texto.split("CPU#")[1:]:
        d = {f"R{int(m.group(1))}": int(m.group(2), 16)
             for m in re.finditer(r"\bR(\d+)=([0-9a-fA-F]{8})", trozo)}
        if d:
            fuera.append(d)
    return fuera


def va_a_pa(ses: Sesion, va: int) -> tuple[int, str]:
    """VA → PA con `gva2gpa` del monitor; si no contesta, `PA = VA + 0x40000000` (medido, 199/203)."""
    salida = ses.hmp(f"gva2gpa {va:x}")
    vistos = [int(x, 16) for x in re.findall(r"0x([0-9a-fA-F]{4,})", salida)]
    salida_de_otros = [x for x in vistos if x != va]
    if salida_de_otros and "unmapped" not in salida.lower():
        return salida_de_otros[-1], f"gva2gpa: {salida.strip().splitlines()[-1][:90] if salida.strip() else ''}"
    return va + DESPLAZAMIENTO_KERNEL, "PA = VA + 0x40000000 (199/203)"


def congela(ses: Sesion, va: int, *, tope: float = 25.0, disparos: bool = True, acciones=None) -> dict:
    """Congela la CPU en `va` con `fee7` (`b .`) y devuelve sus registros; deja los bytes **sin** restaurar.

    `disparos`: además de `system_wakeup`, pulsa medio disparo y (a los 6 s) disparo completo, que es lo que hace
    pasar a `av-cam` por la ruta de la LUT en foto fija.  `acciones` = lista de callables que se van turnando en cada
    vuelta (sirve para disparar además un cambio de look: la escritura de la tabla ocurre cuando cambia el ACK).
    """
    pa, como = va_a_pa(ses, va)
    original = ses.memoria(pa, 2)
    ses.hmp(f"qom-set /machine poke {pa:x}=fee7")
    puesto = ses.memoria(pa, 2)
    t0 = time.monotonic()
    fuera = {"va": va, "pa": pa, "traduccion": como, "bytes": original.hex(), "puesto": puesto.hex(),
             "cpu": None, "regs": None, "segundos": None}
    vuelta = 0
    while time.monotonic() - t0 < tope:
        ses.hmp("system_wakeup")
        if disparos:
            ses.pide({"cmd": "tecla", "k": "s", "ms": 400 if time.monotonic() - t0 > 6 else 120})
        if acciones:
            try:
                acciones[vuelta % len(acciones)]()
            except (OSError, TypeError, ValueError):
                pass
        vuelta += 1
        time.sleep(0.6)
        for n, regs in enumerate(registros(ses.hmp("info registers"))):
            if regs.get("R15") == va:
                fuera.update({"cpu": n, "regs": {k: f"0x{v:08X}" for k, v in regs.items()},
                              "segundos": round(time.monotonic() - t0, 2)})
                return fuera
    ses.hmp(f"qom-set /machine poke {pa:x}={original.hex()}")     # no se cazó: se devuelve todo
    fuera["segundos"] = round(time.monotonic() - t0, 2)
    return fuera


def descongela(ses: Sesion, congelado: dict) -> dict:
    """Restaura los 2 B originales en la PA congelada y comprueba en RAM que volvieron."""
    ses.hmp(f"qom-set /machine poke {congelado['pa']:x}={congelado['bytes']}")
    ahora = ses.memoria(congelado["pa"], 2)
    return {"pa": congelado["pa"], "bytes": ahora.hex(), "restaurado": ahora.hex() == congelado["bytes"]}


def lee_en_punto_escritura(ses: Sesion, *, tope: float = 20.0, acciones=None) -> dict:
    """Congela el copiador (o su llamada) y vuelca el búfer de `0x654` B que el firmware entrega al hardware.

    `acciones` (ver `congela`): si el copiador solo corre al cambiar el look, se le da también ese disparador.
    """
    intentos = []
    for punto in PUNTOS:
        c = congela(ses, punto["va"], tope=tope, acciones=acciones)
        intentos.append({k: c[k] for k in ("va", "pa", "cpu", "segundos", "bytes", "puesto")})
        if c["cpu"] is None:
            continue
        try:
            regs = {k: int(v, 16) for k, v in c["regs"].items()}
            if punto["tabla"][0].startswith("[R1+"):
                va_est = regs["R1"]
                pa_est, _ = va_a_pa(ses, va_est)
                va_tabla = struct.unpack("<I", ses.memoria(pa_est + 4, 4))[0]
                base = regs["R0"]
            else:
                va_tabla = regs[punto["tabla"][1]]
                base = regs.get("R0")
            pa_tabla, como = va_a_pa(ses, va_tabla)
            tabla = ses.memoria(pa_tabla, TAM)
            fuera = {"punto": punto["como"], "va": punto["va"], "pa": c["pa"], "cpu": c["cpu"],
                     "registros": c["regs"], "base_isp": f"0x{base:08X}" if base else None,
                     "base_es_isp": base == ISP, "tabla_va": f"0x{va_tabla:08X}", "tabla_pa": f"0x{pa_tabla:08X}",
                     "traduccion": como, "bytes": len(tabla), "sha256": hashlib.sha256(tabla).hexdigest(),
                     "bancos": [{"desplazamiento": f"0x{o:05X}", "pa": f"0x{ISP + o:08X}", "n": n,
                                 "sha256": hashlib.sha256(b).hexdigest()} for (o, n), b in zip(BANCOS, bancos_de(tabla))],
                     "datos": tabla, "intentos": intentos}
            return fuera
        finally:
            descongela(ses, c)
    return {"punto": None, "datos": b"", "intentos": intentos,
            "motivo": "no se cazó ninguna CPU en los puntos de congelación (¿no ha corrido la ruta de la LUT?)"}


def otro_look(look: int) -> int:
    """Un look distinto del que se mide (para disparar la escritura cambiando el ACK)."""
    import film_userland as FU

    return 1 if look != 1 else min(2, len(FU.orden()))


def _pon_look(ses: Sesion, n: int):
    import film_userland as FU

    todas = FU.ajuste_todas()

    def _h():
        ses.pide({"cmd": "ajuste", "id": todas.backup, "valor": bytes([n & 0xFF]).hex()})
    return _h


def _acciones_foto(ses: Sesion):
    """Fase 1 del congelado: medio disparo (`s`, arma) y disparo completo (`spc`, foto fija; ver `foto.py`)."""
    return [lambda: ses.pide({"cmd": "tecla", "k": "s", "ms": 120}),
            lambda: ses.pide({"cmd": "tecla", "k": "spc", "ms": 200})]


def _acciones_look(ses: Sesion, look: int):
    """Fase 2: cambiar el ACK y volver al look que se mide, dejando dos vueltas para que corra el copiador."""
    return [_pon_look(ses, otro_look(look)), _pon_look(ses, look), lambda: None, lambda: None]


def lee_bancos_isp_esperando(ses: Sesion, *, tope: float = 20.0, latido: float = 1.0,
                            look: int | None = None, esperado: bytes | None = None) -> dict:
    """La SRAM del ISP, esperando a que el firmware la haya escrito (no basta leer nada más cambiar el look).

    Se insiste con disparos y, pasada la mitad del tope, cambiando el ACK y volviendo al look que se mide: es lo que
    fuerza el copiado (`0x437a2502`, FN-LUT-2 de `film_patch`); la marca «implementada» es «tiene bytes distintos de
    cero», no «el modelo la decodifica» — eso lo dice la comparación con `empaqueta_hw`.
    """
    listo = lambda f: (f["datos"] == esperado) if esperado is not None else f["implementada"]
    t0 = time.monotonic()
    fuera = lee_bancos_isp(ses)
    while not listo(fuera) and time.monotonic() - t0 < tope:
        t = time.monotonic() - t0
        ses.hmp("system_wakeup")
        ses.pide({"cmd": "tecla", "k": "spc" if t > 4 else "s", "ms": 200 if t > 4 else 120})
        if look and t > 3:             # el copiado lo fuerza el cambio de ACK: se cambia y se vuelve
            _pon_look(ses, otro_look(look))()
            time.sleep(0.8)
            _pon_look(ses, look)()
        time.sleep(latido)
        fuera = lee_bancos_isp(ses)
    fuera["segundos"] = round(time.monotonic() - t0, 2)
    fuera["igual_al_esperado"] = None if esperado is None else fuera["datos"] == esperado
    return fuera


def lee_bancos_isp(ses: Sesion) -> dict:
    """Los 8 bancos **tal como los devuelve el modelo**: `pmemsave` del monitor y `xp` (los dos, para contrastar)."""
    import camara as C

    fuera, nz_total = [], 0
    for (desp, n) in BANCOS:
        pa = ISP + desp
        d = ses.memoria(pa, n)
        xp = C.lee_xp(ses.hmp(f"xp /{n // 4}xw {pa:#x}"), n // 4)
        de_xp = b"".join(struct.pack("<I", w) for w in xp) if len(xp) == n // 4 else b""
        nz = sum(1 for b in d if b)
        nz_total += nz
        fuera.append({"pa": f"0x{pa:08X}", "desplazamiento": f"0x{desp:05X}", "n": n, "palabras": n // 4,
                      "bytes_no_cero": nz, "sha256": hashlib.sha256(d).hexdigest(),
                      "hex": d.hex(), "xp_igual": bool(de_xp) and de_xp == d, "xp_palabras": len(xp)})
    gamma = ses.memoria(GAMMA, GAMMA_N * 4)
    g = [w[0] for w in struct.iter_unpack("<I", gamma)]
    return {"bancos": fuera, "bytes_no_cero": nz_total, "implementada": bool(nz_total),
            "sonda_gamma": {"pa": f"0x{GAMMA:08X}", "n": GAMMA_N, "palabras_no_cero": sum(1 for w in g if w),
                            "primeras": g[:8], "ultimas": g[-4:]},
            "datos": b"".join(bytes.fromhex(b["hex"]) for b in fuera)}


def lee_curva_t(ses: Sesion) -> dict:
    """La curva T del look, leída del invitado: puntero en `c68[8]` (`0x440013EC`) y 1024 u16 detrás."""
    pa_ranura, como1 = va_a_pa(ses, C68_8)
    ranura = ses.memoria(pa_ranura, 4)
    va = struct.unpack("<I", ranura)[0]
    pa, como2 = va_a_pa(ses, va)
    datos = ses.memoria(pa, T_BYTES)
    vals = list(struct.unpack("<1024H", datos)) if len(datos) == T_BYTES else []
    return {"ranura": f"0x{C68_8:08X}", "ranura_pa": f"0x{pa_ranura:08X}", "puntero": f"0x{va:08X}",
            "traduccion": [como1, como2], "pa": f"0x{pa:08X}", "bytes": len(datos),
            "sha256": hashlib.sha256(datos).hexdigest(), "n": len(vals),
            "primeros": vals[:8], "ultimos": vals[-4:], "min": min(vals) if vals else None,
            "max": max(vals) if vals else None, "datos": datos,
            "monotona": all(b >= a for a, b in itertools.pairwise(vals)) if vals else None}


# --------------------------------------------------------------------------- la medida completa de un look
def elige(ses: Sesion, look: int, npz: Path, *, intentos: int = 3, tope: float = 20.0) -> dict:
    """Escribe el look en la lista única (id `0x1070219`) y espera a que el userland publique su blob.

    El hilo de `films.c` puede tardar o perder una escritura (medido el 11-12-2026: una vez no publicó el look 1 en
    40 s y sí dos pasadas después), así que se reescribe el ajuste hasta `intentos` veces.  `blob_ok` dice si el blob
    que se leyó es de verdad el del look pedido (tabla de 21 bits igual a `blob_esperado`).
    """
    import film_userland as FU

    todas = FU.ajuste_todas()
    esperado = FU.blob_esperado(look, npz)
    ign = slice(FU.OFF_REC, FU.OFF_REC + FU.COPIA_TAM)
    t0 = time.monotonic()
    blob, r, escrituras = b"", {}, 0
    for k in range(max(1, intentos)):
        if k and look:      # el hilo solo reacciona a un cambio de valor: se pone otro look y se vuelve al que se mide
            ses.pide({"cmd": "ajuste", "id": todas.backup, "valor": bytes([otro_look(look)]).hex()})
            time.sleep(1.5)
        r = ses.pide({"cmd": "ajuste", "id": todas.backup, "valor": bytes([look & 0xFF]).hex()})
        escrituras += 1
        t = time.monotonic()
        while time.monotonic() - t < tope:
            blob = bytes.fromhex(ses.pide({"cmd": "backup", "id": FU.BK_ID}).get("hex") or "")
            # byte 6 = nº de looks del catálogo **con el que se construyó el CFW**, que puede no ser el del npz de
            # esta medida (aquí: 70 en el blob frente a 69 en `looks-todos.npz`); la tabla y el look sí tienen que cuadrar
            if len(blob) == FU.BK_TAM and blob[:4] == b"FILM" and blob[4] == 1 and blob[5] == (look & 0xFF) \
                    and blob[16:16 + FU.TAM_TABLA] == esperado[16:16 + FU.TAM_TABLA]:
                break
            ses.hmp("system_wakeup")
            ses.pide({"cmd": "tecla", "k": "s", "ms": 120})
            time.sleep(1.0)
        if len(blob) == FU.BK_TAM and blob[:4] == b"FILM" and blob[5] == (look & 0xFF) \
                and blob[16:16 + FU.TAM_TABLA] == esperado[16:16 + FU.TAM_TABLA]:
            break
    return {"id": f"0x{todas.backup:07X}", "orden": r.get("orden"), "ok": r.get("ok"), "antes": r.get("antes"),
            "despues": r.get("despues"), "escrituras": escrituras, "segundos": round(time.monotonic() - t0, 2),
            "cabecera": blob[:8].hex(), "bytes": len(blob), "sha256": hashlib.sha256(blob).hexdigest() if blob else None,
            "esperado_sha256": hashlib.sha256(esperado).hexdigest(),
            "igual_al_esperado": bool(blob) and blob[:ign.start] == esperado[:ign.start] and blob[ign.stop:] == esperado[ign.stop:],
            "n_looks_blob": blob[6] if len(blob) > 6 else None, "n_looks_catalogo": len(FU.orden()),
            "cabecera_igual": bool(blob) and blob[:8] == esperado[:8],
            "blob_ok": bool(blob) and len(blob) == FU.BK_TAM and blob[5] == (look & 0xFF)
            and blob[16:16 + FU.TAM_TABLA] == esperado[16:16 + FU.TAM_TABLA],
            "blob": blob, "esperado": esperado}


def lee_isp_film(sesion, look: int, *, npz: Path = LOOKS, perm: list[int] | None = None,
                 foto: bool = True, guardar: Path | None = None) -> dict:
    """Lo que el firmware programa en el ISP para `look` (0 = Off) y su comparación con el modelo.

    Devuelve un dict con:
    (a) `bancos_isp` — los 8 bancos como los devuelve el modelo (dirección, bytes, sha256) y `bancos_fuente` — el
        búfer de `0x654` B del punto de escritura; los dos desempaquetados a las 405 palabras de 21 bits (`palabras`);
    (b) `curva_t` — la curva del look leída del invitado (`c68[8]`) y su comparación con los `0x1000…` del blob;
    (c) `comparacion` — byte a byte contra `film_userland.blob_esperado` y `cube_a6000.empaqueta_hw`, con el
        diagnóstico de la diferencia (orden de bancos, signo, escala, 7 frente a 8 bits, endianness).
    `foto=True` dispara para que `av-cam` recorra la ruta de la LUT (si no, el copiador puede no ejecutarse).
    """
    import cube_a6000 as C
    import film_userland as FU

    ses = sesion if isinstance(sesion, Sesion) else Sesion(sesion)
    perm = perm if perm is not None else permutacion_de_la_imagen()
    npz = Path(npz)
    import numpy as np

    t0 = time.monotonic()
    tiempos = {}
    nombres = FU.orden()
    nombre = nombres[look - 1] if 0 < look <= len(nombres) else None
    salida: dict = {"que": "lo que el firmware programa en el ISP (LUT 5×9×9 + curva T) y su comparación con el modelo",
                    "look": look, "nombre": nombre, "npz": str(npz), "ahora": time.strftime("%FT%T"),
                    "isp": f"0x{ISP:08X}", "tam": f"0x{TAM:X}",
                    "bancos_declarados": [{"desplazamiento": f"0x{o:05X}", "pa": f"0x{ISP + o:08X}", "n": n,
                                           "palabras": n // 4} for o, n in BANCOS], "tiempos": tiempos}
    # (0) el look, por la lista única
    sel = elige(ses, look, npz)
    salida["ajuste"] = {k: sel[k] for k in ("id", "orden", "ok", "antes", "despues", "escrituras", "segundos",
                                            "cabecera", "bytes", "sha256", "esperado_sha256", "igual_al_esperado",
                                            "blob_ok", "n_looks_blob", "n_looks_catalogo", "cabecera_igual")}
    blob, esperado_blob = sel["blob"], sel["esperado"]
    tiempos["ajuste_s"] = sel["segundos"]
    # la tabla que dice el modelo para este look: sirve para esperar a que el ISP la tenga y para comparar
    esperado_hw, q = None, None
    if look and nombre:
        z = np.load(npz)
        ids = [str(i) for i in z["ids"]]
        if nombre in ids:
            q = z["q"][ids.index(nombre)]
            esperado_hw = C.empaqueta_hw(q, C.BIN.read_bytes())
    # (1) la foto: es lo que hace correr la ruta SA de `av-cam` (`spc` = disparo; `s` solo arma)
    if foto:
        ses.hmp("system_wakeup")
        ses.pide({"cmd": "tecla", "k": "spc", "ms": 200})
        time.sleep(4.0)
    # (2) la curva T del invitado, antes de tocar nada más (el congelado cambia el look para disparar la ruta)
    t = time.monotonic()
    curva = lee_curva_t(ses)
    tiempos["leer_curva_s"] = round(time.monotonic() - t, 2)
    datos_t = curva.pop("datos")
    curva["es_la_identidad_de_fabrica"] = curva["puntero"].upper() == f"0x{IDENTIDAD:08X}"
    salida["curva_t"] = curva
    # (3) el punto de escritura: el búfer que el firmware entrega al hardware (disparando también el cambio de look)
    t = time.monotonic()
    punto, intentos = {"datos": b""}, []
    if look:                       # fase 1: los disparos; fase 2: cambiar el ACK y volver (solo con look)
        fases = ((_acciones_foto(ses), 8.0), (_acciones_look(ses, look), 9.0))
    else:
        fases = ((_acciones_foto(ses), 8.0),)
    for acciones, tope in fases:
        punto = lee_en_punto_escritura(ses, tope=tope, acciones=acciones)
        intentos += punto.pop("intentos", [])
        if len(punto["datos"]) == TAM:
            break
    punto["intentos"] = intentos
    tiempos["punto_escritura_s"] = round(time.monotonic() - t, 2)
    fuente = punto.pop("datos")
    salida["bancos_fuente"] = {**punto, "bytes": len(fuente),
                               "sha256": hashlib.sha256(fuente).hexdigest() if fuente else None,
                               "bytes_no_cero": sum(1 for b in fuente if b)}
    # el ISP, ya con el look puesto y la foto hecha: se espera a que tenga la tabla del look (medido: tras el
    # disparo la ventana devuelve ceros unos segundos y la tabla aparece después, cuando `av-cam` la reprograma)
    t = time.monotonic()
    isp = lee_bancos_isp_esperando(ses, look=look or None, esperado=esperado_hw, tope=30.0)
    tiempos["leer_isp_s"] = round(time.monotonic() - t, 2)
    salida["bancos_isp"] = {k: v for k, v in isp.items() if k != "datos"}
    # el congelado puede dejar puesto el look de prueba (`_acciones` cambia de look para disparar la ruta): se
    # devuelve el look que se mide y se vuelve a leer la SRAM — si es la misma, la programación es reproducible
    if look:
        ses.pide({"cmd": "ajuste", "id": FU.ajuste_todas().backup, "valor": bytes([look & 0xFF]).hex()})
        time.sleep(2.0)
        isp2 = lee_bancos_isp(ses)
        salida["bancos_isp_repetida"] = {
            "implementada": isp2["implementada"], "bytes_no_cero": isp2["bytes_no_cero"],
            "sha256": hashlib.sha256(isp2["datos"]).hexdigest(),
            "bancos": [b["sha256"] for b in isp2["bancos"]],
            "igual_a_la_primera": isp2["datos"] == isp["datos"]}
    # (4) las 405 palabras de 21 bits, de los bancos del ISP (lo que el modelo devuelve) o del punto de escritura
    origen, b654 = ("isp", isp["datos"]) if isp["implementada"] else ("fuente", fuente)
    if len(b654) != TAM:                       # ni la SRAM del modelo ni el punto de escritura: NO_VERIFICADO
        salida["palabras"] = None
        salida["comparacion"] = {"medido": False, "coincide_modelo": None,
                                 "motivo": f"no hay 0x654 B que desempaquetar: ISP {len(isp['datos']):#x} B, "
                                           f"punto de escritura {len(fuente):#x} B"}
        salida["veredicto"] = "NO MEDIDO: ni la SRAM del ISP ni el punto de escritura dieron la tabla"
        tiempos["total_s"] = round(time.monotonic() - t0, 2)
        if guardar is not None:
            salida["evidencia"] = _guarda(Path(guardar), look, isp["datos"], fuente, b"", [], datos_t, salida)
        return salida
    palabras = palabras_21(b654, perm)
    b21 = _b21(palabras)
    salida["palabras"] = {"origen": origen, "n": len(palabras), "sha256_654": hashlib.sha256(b654).hexdigest(),
                          "sha256_21": hashlib.sha256(b21).hexdigest(),
                          "primeros": [list(w) for w in palabras[:6]],
                          "signo_primeros": [list(map(signo, w)) for w in palabras[:6]],
                          "no_cero": sum(1 for w in palabras if any(w)),
                          "bancos_de_nodo": [len(x) for x in nodos_por_banco(perm)], "datos": b21}
    # (5) comparación con el modelo
    comp: dict = {}
    if look:
        z = np.load(npz)
        ids = [str(i) for i in z["ids"]]
        if esperado_hw is None:
            comp["modelo"] = {"error": f"el look {nombre!r} no está en {npz}"}
        else:
            comp["bancos_isp_vs_modelo"] = compara(isp["datos"], esperado_hw)
            comp["bancos_fuente_vs_modelo"] = compara(fuente, esperado_hw) if len(fuente) == TAM else None
            if len(fuente) == TAM:      # el congelado puede cazar la escritura del look de prueba: se dice cuál es
                otro = otro_look(look)
                de_otro = {otro: C.empaqueta_hw(z["q"][ids.index(FU.orden()[otro - 1])], C.BIN.read_bytes())}
                comp["fuente_corresponde_a"] = ("el look que se mide" if fuente == esperado_hw
                                                else f"el look de prueba {otro} ({FU.orden()[otro - 1]})"
                                                if fuente == de_otro[otro] else "ninguno de los dos")
            comp["empaqueta_hw"] = dict(comp["bancos_isp_vs_modelo"], de="bancos del ISP (el modelo los devuelve)")
            if not isp["implementada"]:            # el modelo no devuelve la SRAM: manda el punto de escritura
                comp["empaqueta_hw"] = dict(comp["bancos_fuente_vs_modelo"] or comp["bancos_isp_vs_modelo"],
                                            de="punto de escritura (el modelo no devuelve la SRAM)")
            comp["empaqueta_hw"]["sha256_21"] = hashlib.sha256(_b21(palabras_21(esperado_hw, perm))).hexdigest()
            comp["blob_vs_esperado"] = {"igual": sel["igual_al_esperado"],
                                        "tabla_igual": blob[16:16 + FU.TAM_TABLA] == esperado_blob[16:16 + FU.TAM_TABLA],
                                        "t_igual": blob[FU.OFF_T:FU.OFF_T + T_BYTES] == esperado_blob[FU.OFF_T:FU.OFF_T + T_BYTES],
                                        "n_looks_blob": sel.get("n_looks_blob"), "n_looks_catalogo": sel.get("n_looks_catalogo"),
                                        "cabecera_igual": sel.get("cabecera_igual")}
            comp["tabla_del_blob_vs_21bits_del_isp"] = {
                "igual": blob[16:16 + FU.TAM_TABLA] == b21, "bytes_blob": FU.TAM_TABLA, "bytes_21": len(b21)}
            usa_t = bool(blob[9:10] == b"\x01")
            comp["curva_t_vs_blob"] = {"usa_T_en_el_blob": usa_t,
                                       "igual": (datos_t == blob[FU.OFF_T:FU.OFF_T + T_BYTES]) if usa_t else None,
                                       "nota": None if usa_t else "el look no lleva T: el invitado deja la identidad de fábrica",
                                       "identidad_de_fabrica": curva["es_la_identidad_de_fabrica"]}
            comp["coincide_modelo"] = bool(sel["blob_ok"] and comp["empaqueta_hw"]["igual"]
                                           and comp["tabla_del_blob_vs_21bits_del_isp"]["igual"]
                                           and comp["curva_t_vs_blob"]["igual"] is not False)
            if not sel["blob_ok"]:
                comp["veredicto"] = ("NO CONCLUYENTE: el userland no publicó el look pedido en el blob (ver "
                                     "`ajuste`) — lo medido es el estado anterior de la cámara")
            else:
                comp["veredicto"] = ("SÍ: lo que el firmware deja en el ISP es, byte a byte, el búfer del modelo "
                                     "(`cube_a6000.empaqueta_hw`), y el blob del Backup es su empaquetado a 21 bits"
                                     if comp["coincide_modelo"] else "NO: ver `diagnostico` de cada comparación")
    else:
        comp["modelo"] = {"nota": "look Off: el gancho entrega el puntero de fábrica, no hay tabla del look que comparar"}
        comp["coincide_modelo"] = None
    salida["comparacion"] = comp
    salida["veredicto"] = comp.get("veredicto") or "Off: no aplica (tabla de fábrica)"
    # (6) evidencia
    if guardar is not None:
        salida["evidencia"] = _guarda(Path(guardar), look, isp["datos"], fuente, b654, palabras, datos_t, salida)
    tiempos["total_s"] = round(time.monotonic() - t0, 2)
    return salida


def _b21(palabras: list[tuple[int, int, int]]) -> bytes:
    """405 × 21 bits en el orden lógico (el mismo formato que la ranura 0 del blob «FILM»)."""
    bits = 0
    for i, (c0, c1, c2) in enumerate(palabras):
        bits |= (((c0 & 0x7F) << 14) | ((c1 & 0x7F) << 7) | (c2 & 0x7F)) << (21 * i)
    return bits.to_bytes((21 * N_NODOS + 7) // 8, "little")


def _guarda(destino: Path, look: int, isp: bytes, fuente: bytes, b654: bytes, palabras, datos_t: bytes,
            salida: dict) -> dict:
    """Deja en `destino` los bytes medidos, para que cualquiera pueda recomprobar sin QEMU."""
    destino.mkdir(parents=True, exist_ok=True)
    sub = destino / f"look-{look:02d}"
    sub.mkdir(exist_ok=True)
    hecho = {}
    b21 = _b21(palabras) if palabras else b""
    for nombre, datos in (("654_isp.bin", isp), ("654_fuente.bin", fuente), ("654_usado.bin", b654),
                          ("21bits.bin", b21), ("curva_T.bin", datos_t)):
        (sub / nombre).write_bytes(datos or b"")
        hecho[nombre] = {"bytes": len(datos or b""), "sha256": hashlib.sha256(datos or b"").hexdigest()}
    for (o, n), b in zip(BANCOS, bancos_de(isp) if len(isp) == TAM else [b""] * len(BANCOS)):
        (sub / f"banco_{ISP + o:08X}.bin").write_bytes(b)
    (destino / f"look-{look:02d}.json").write_text(json.dumps(salida, indent=1, ensure_ascii=False, default=str))
    return {"carpeta": str(sub), "ficheros": hecho}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--sock", type=Path, help="api.sock (o carpeta) de una sesión ya viva")
    ap.add_argument("--paquete", type=Path, help="paquete del CFW: se arranca una sesión con arranca_paquete")
    ap.add_argument("--carpeta", type=Path, help="carpeta de la sesión que se arranca con --paquete")
    ap.add_argument("--nand-base", type=Path, help="chip de partida para --paquete")
    ap.add_argument("--sd", type=Path, help="imagen de la tarjeta para --paquete")
    ap.add_argument("--espera", type=float, default=240.0, help="tope de la espera a la cámara viva (s)")
    ap.add_argument("--look", action="append", default=[],
                    help="look a medir: número (1…N, elegido por la lista única) u `off`; repetible")
    ap.add_argument("--looks", type=Path, default=LOOKS, help="npz del catálogo con el que se construyó el CFW")
    ap.add_argument("--salida", type=Path, help="carpeta de evidencia (por omisión reports/evidence/isp-film-<fecha>)")
    ap.add_argument("--parar", action="store_true", help="para la sesión al terminar")
    a = ap.parse_args(argv)

    if a.sock is None and not (a.paquete and a.carpeta):
        ap.error("hace falta --sock, o --paquete con --carpeta")
    salida = a.salida or RAIZ / "reports/evidence" / f"isp-film-{time.strftime('%Y%m%d-%H%M')}"
    medidas, tiempos = [], {}
    t0 = time.monotonic()
    if a.sock is None:
        import arranca_paquete as A

        r = A.arranca(a.paquete, a.carpeta, **({"nand_base": a.nand_base} if a.nand_base else {}),
                      sd=a.sd, espera=a.espera, parar=False)
        tiempos["arranque_s"] = r["tiempos"].get("total_s")
        viva = bool(((r.get("pasos") or {}).get("espera") or {}).get("ok"))
        (salida).mkdir(parents=True, exist_ok=True)
        (salida / "arranque.json").write_text(json.dumps(r, indent=1, ensure_ascii=False))
        if not viva:      # la cámara no llegó a estar viva: sin sesión no hay nada que medir
            print(json.dumps({"ok": False, "motivo": r.get("motivo"), "tiempos": tiempos}, ensure_ascii=False))
            return 1
        if not r.get("ok"):   # viva, pero alguna comprobación de identidad del CFW no pasó: se mide y se anota
            tiempos["aviso_cfw"] = r.get("motivo")
        a.sock = Path(a.carpeta) / "api.sock"
    import film_userland as FU

    orden = FU.orden()
    primero_of = next((k for k, i in enumerate(orden, 1) if i.startswith("of_")), None)
    looks = a.look or (["1"] + ([str(primero_of)] if primero_of else []) + ["off"])
    ses = Sesion(a.sock)
    try:
        for cual in looks:
            n = 0 if str(cual).lower() in ("off", "0") else int(cual)
            m = lee_isp_film(ses, n, npz=a.looks, guardar=salida)
            medidas.append(m)
            print(json.dumps({"look": n, "nombre": m["nombre"], "veredicto": m["veredicto"],
                              "isp_implementada": m["bancos_isp"]["implementada"],
                              "bancos_isp_no_cero": m["bancos_isp"]["bytes_no_cero"],
                              "fuente_sha256": m["bancos_fuente"]["sha256"],
                              "coincide_modelo": (m["comparacion"] or {}).get("coincide_modelo")}, ensure_ascii=False))
    finally:
        if a.parar:
            try:
                ses.pide({"cmd": "parar"})
            except (OSError, TypeError, ValueError):
                pass
        ses.cierra()
    tiempos["total_s"] = round(time.monotonic() - t0, 2)
    salida.mkdir(parents=True, exist_ok=True)
    informe = {"que": "tramo C: lo que el firmware programa en el ISP y su comparación con el modelo",
               "ahora": time.strftime("%FT%T"), "sesion": str(a.sock), "npz": str(a.looks),
               "looks": [{"look": m["look"], "nombre": m["nombre"], "veredicto": m["veredicto"]} for m in medidas],
               "tiempos": tiempos}
    (salida / "medida.json").write_text(json.dumps({"informe": informe, "medidas": medidas}, indent=1,
                                                   ensure_ascii=False, default=str))
    print(json.dumps(informe, ensure_ascii=False)[:1500])
    return 0


if __name__ == "__main__":
    sys.exit(main())
