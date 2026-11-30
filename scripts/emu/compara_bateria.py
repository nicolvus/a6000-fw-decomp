"""Contrasta los estados de batería en el volcado físico de referencia A6000 3.21."""

import argparse
import binascii
import json
from pathlib import Path


def estados(bloque: bytes | bytearray) -> tuple[bytes, bytes]:
    """Dos payloads UPM de 0x28022e según el empaquetador Thumb 0x4398a41c."""
    if len(bloque) < 0x70:
        raise ValueError("el bloque de batería debe contener al menos 112 bytes")
    resultado = []
    for i in range(2):
        s = 0x13 * i
        flags = bloque[0x5C + i]
        estado = bytearray(26)
        estado[:3] = bytes((i + 1, bloque[0x6E + i], ((flags & 2) << 3) | ((flags & 8) >> 3)))
        estado[4:9] = bloque[s + 0x34:s + 0x39]
        estado[10:17] = bloque[s + 0x39:s + 0x40]
        estado[18:23] = bloque[s + 0x41:s + 0x46]
        estado[24] = bloque[s + 0x46]
        resultado.append(bytes(estado))
    return resultado[0], resultado[1]


def compara(ruta: Path) -> dict[str, list[int]]:
    with ruta.open("rb") as f:
        def lee(pa: int, n: int) -> bytes:
            f.seek(pa - 0x80000000)
            b = f.read(n)
            if len(b) != n:
                raise ValueError(f"volcado incompleto en {pa:#x}")
            return b

        sio = lee(0x8334417C, 256)
        for i, tipo in ((0, 0x20), (128, 0x30)):
            if sio[i] != tipo or binascii.crc_hqx(sio[i:i + 126], 0xFFFF) != int.from_bytes(sio[i + 126:i + 128], "little"):
                raise ValueError("el volcado no contiene el par SIO esperado con CRC válido")
        esperado = (lee(0x83F8495A, 26), lee(0x83F84974, 26))
        bloques = {"copia_a": lee(0x8401823C, 0x70), "copia_b": lee(0x8401833C, 0x70), "sio_a": sio[:128]}
    return {nombre: [sum(x == y for x, y in zip(a, b, strict=True))
                     for a, b in zip(estados(bloque), esperado, strict=True)] for nombre, bloque in bloques.items()}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ram", type=Path, help="volcado físico de referencia desde 0x80000000")
    print(json.dumps(compara(parser.parse_args().ram)))
