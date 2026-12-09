#!/usr/bin/env python3
"""La celda de la `ParamList` `0x109` (`PARAMID_STS_SPINAL`) en la RAM del invitado: dónde está y qué vale.

Por qué existe este módulo. El portón de la captura (`libObj` `0x67DBF0`,
`pvt_ActionExeCaptureStart`) lee la propiedad `0x109` con `bl 0x42AC00` → `ParamList::get(0x109, 1)`
y **rechaza la captura cuando vale 1** (línea `0x174`). En la máquina completa vale 1 (medido con la
palanca en caliente del modelo, D-43ac) y eso deja la serie de Focus Bracket sin sus dos sitios de
disparo (`0x67DD50`/`0x67DD58`). Para decir **quién la escribe** hay que saber **dónde está la celda**,
y eso no se deduce de la VA (el invitado reparte páginas por demanda, D-43w): se busca en la DDR.

Anatomía del nodo, por bytes de `libObj.so` (`build/cfw435/stage/files/lib/libObj.so`):

* `ParamBase::ParamBase(unsigned long)` = `0xE50B4` (Thumb): `str r1,[r0,#4]` guarda el **id** en
  `+4` y `str r3,[r0]` el puntero de tabla en `+0`.
* El getter (`0x42AC00`, tercera variante de la familia `0x42ABBC`): `ldr r0,[r0,#4]` toma la
  `ParamList`, `bl 0xE5B20` llama al `ParamList::get(id, tipo)` importado (GOT `0x102F0C8`,
  `_ZNK9ParamList3getEmm`) y `bl 0xE5B18` devuelve **`[nodo+0xC]`**, que es el valor que el portón
  compara con 1.
* `ParamList::add(id, ParamBase*)` = `0x7EE0E6` mete el nodo en la lista; los publicadores de
  `libScalarDaemon` (`0xE35F4`, `0xE3636`, `0xE3676`, `0xE36FE` = `captureStart`, `0xF2348`) lo hacen
  con **0** y ningún sitio de todo el firmware escribe el id con un inmediato 1
  (`scripts/g57/propiedad_109.py --todo`: 981 `movw #0x109`).

Uso:

    python3 scripts/g57/param_109.py FICHERO --base 0x82fff000 [--valor 1]
    python3 scripts/g57/param_109.py FICHERO --base 0x80000000 --firma salida.bin --valor 1

`FICHERO` es un volcado plano de RAM (`pmemsave` o la copia cálida del modelo) y `--base` su
dirección física. `--firma` deja los 16 B del nodo en un fichero, que es lo que necesita la palanca
`watch-calida` del modelo (`FICHERO:0xC:4:0`) para vigilar **la celda del valor** y no la página del
código.
"""
from __future__ import annotations

import argparse
import json
import struct
from pathlib import Path

ID_109 = 0x109
DESPLAZAMIENTO_ID = 4          # `ParamBase::ParamBase`: `str r1,[r0,#4]`
DESPLAZAMIENTO_VALOR = 0xC     # el getter devuelve `[nodo+0xC]`
LARGO_NODO = 0x1C


def _u32(datos: bytes, i: int) -> int:
    return struct.unpack_from("<I", datos, i)[0]


def nodos(datos: bytes, base: int, *, valor: int | None = None) -> list[dict]:
    """Candidatos a nodo de la `ParamList`: id `0x109` en `+4` y puntero de tabla en `+0`.

    El puntero de tabla (`+0`) es lo que separa un nodo de una constante suelta con el número
    `0x109` dentro: en el invitado apunta a la `.data.rel.ro` del módulo (VA de 32 bits, nunca 0 ni
    un valor pequeño). `valor` filtra por lo que devolvería el getter (`[+0xC]`).
    """
    fuera: list[dict] = []
    if len(datos) < LARGO_NODO:
        return fuera
    aguja = struct.pack("<I", ID_109)
    i = datos.find(aguja)
    while i >= 0:
        j = i - DESPLAZAMIENTO_ID
        if j >= 0 and j + LARGO_NODO <= len(datos):
            tabla = _u32(datos, j)
            if 0x1000 <= tabla < 0x80000000:
                v = _u32(datos, j + DESPLAZAMIENTO_VALOR)
                if valor is None or v == valor:
                    fuera.append({
                        "pa": base + j,
                        "valor": v,
                        "valor2": _u32(datos, j + 0x10),
                        "tabla": tabla,
                        "mas8": _u32(datos, j + 8),
                        "mas14": _u32(datos, j + 0x14),
                        "mas18": _u32(datos, j + 0x18),
                        "bytes": datos[j:j + LARGO_NODO].hex(),
                    })
        i = datos.find(aguja, i + 1)
    return fuera


def busca_fichero(ruta: Path, base: int, *, valor: int | None = None) -> list[dict]:
    return nodos(Path(ruta).read_bytes(), base, valor=valor)


def firma(nodo: dict) -> bytes:
    """Los 16 B del nodo: sirven de aguja para la palanca `watch-calida` (misma imagen, mismo arranque)."""
    return bytes.fromhex(nodo["bytes"])[:16]


def orden_vigila(ruta_firma: Path, *, valor: bool = True, lecturas: int = 0) -> str:
    """La orden del monitor que vigila **la celda del valor** (`+0xC`) del nodo de la firma."""
    off = DESPLAZAMIENTO_VALOR if valor else 0
    return f"qom-set /machine watch-calida {ruta_firma}:{off:#x}:0x4:{lecturas}"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("fichero", type=Path)
    ap.add_argument("--base", type=lambda x: int(x, 0), required=True, help="dirección física del byte 0")
    ap.add_argument("--valor", type=lambda x: int(x, 0), default=None, help="filtra por `[nodo+0xC]`")
    ap.add_argument("--firma", type=Path, help="deja los 16 B del primer nodo en este fichero")
    a = ap.parse_args(argv)
    cand = busca_fichero(a.fichero, a.base, valor=a.valor)
    print(json.dumps({"fichero": str(a.fichero), "base": hex(a.base), "candidatos": cand},
                     indent=1, ensure_ascii=False))
    if a.firma and cand:
        a.firma.write_bytes(firma(cand[0]))
        print(f"firma: {a.firma} ({len(firma(cand[0]))} B)")
    return 0 if cand else 1


if __name__ == "__main__":
    raise SystemExit(main())
