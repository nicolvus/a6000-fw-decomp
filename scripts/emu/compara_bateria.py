"""Contrasta los estados de batería en el volcado físico de referencia A6000 3.21."""

import argparse
import binascii
import json
import struct
from pathlib import Path


def valida_trama(trama: bytes, tipo: int) -> None:
    if len(trama) != 128 or trama[0] != tipo or binascii.crc_hqx(trama[:-2], 0xFFFF) != int.from_bytes(trama[-2:], "little"):
        raise ValueError(f"trama SIO de tipo {tipo:#x} sin formato o CRC válido")


def ranuras_sio(trama: bytes) -> tuple[tuple[bytes, int, int], tuple[bytes, int, int]]:
    """OEM 0x43b5cd0a: medidas y banderas de batería que SIO A escribe en el búfer temporal."""
    valida_trama(trama, 0x20)
    resultado = []
    for inicio in (0x3C, 0x40):
        control, segundo, primero = trama[inicio:inicio + 3]
        medidas = bytearray(0x13)
        medidas[4] = primero
        medidas[9] = medidas[15] = 0xFF
        medidas[17] = segundo
        medidas[18] = int((trama[0x38] & 3) == 3)
        flags = 5 | ((control & 8) >> 2) | ((control & 4) << 1)
        resultado.append((bytes(medidas), flags, (control >> 4) & 1))
    return resultado[0], resultado[1]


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
        valida_trama(sio[128:], 0x30)
        intermedio = lee(0x83F84A14, 0x7D)
        esperado = (lee(0x83F8495A, 26), lee(0x83F84974, 26))
        bloques = {"copia_a": lee(0x8401823C, 0x70), "copia_b": lee(0x8401833C, 0x70), "sio_a": sio[:128]}

        # Tabla ARM corta de la sesión física de referencia. Valida el mapeo con el .text reubicado de upm.ko.
        texto, tabla_l2 = 0x8D111000, 0x8D0BD400
        simbolo = int.from_bytes(lee(texto + 0x2034, 4), "little") - 0x21A8
        va_aviso, _, cola = struct.unpack("<III", lee(texto + 0xAF0, 12))

        def pagina(va: int) -> int:
            entrada = int.from_bytes(lee(tabla_l2 + ((va >> 12) & 0xFF) * 4, 4), "little")
            if not entrada & 2 or va >> 20 != simbolo >> 20:
                raise ValueError("la página UPM no pertenece a la tabla del volcado de referencia")
            return (entrada & 0xFFFFF000) | (va & 0xFFF)

        if cola != 0x9241C2 or pagina(simbolo) != texto:
            raise ValueError("el volcado no contiene el emisor UPM de referencia")
        nivel_estado = list(struct.unpack("<HH", lee(pagina(va_aviso + 0x10), 4)))
        va_potencia = int.from_bytes(lee(texto + 0x11218, 4), "little") + 4
        _, alimentacion, _, _, condicion = struct.unpack("<5I", lee(pagina(va_potencia), 20))
    resultado = {nombre: [sum(x == y for x, y in zip(a, b, strict=True))
                          for a, b in zip(estados(bloque), esperado, strict=True)] for nombre, bloque in bloques.items()}
    resultado["sio_a_a_intermedio"] = []
    for i, (medidas, flags, bit4) in enumerate(ranuras_sio(sio[:128])):
        inicio = 0x53 + i * 0x13
        iguales = sum(x == y for x, y in zip(medidas, intermedio[inicio:inicio + 0x13], strict=True))
        resultado["sio_a_a_intermedio"].append(iguales + (flags == (intermedio[0x7B + i] & 15)) + (bit4 == intermedio[0x79 + i]))
    resultado["upm_nivel_estado"] = nivel_estado
    resultado["upm_alimentacion"] = [alimentacion, condicion]
    return resultado


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ram", type=Path, help="volcado físico de referencia desde 0x80000000")
    print(json.dumps(compara(parser.parse_args().ram)))
