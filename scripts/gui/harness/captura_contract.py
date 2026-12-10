"""Contrato mínimo del eslabón CAM_INFO del enlace BL de la montura (G22/G85, filas 6 y 7).

Primer contrato que el arnés no tenía: la trama de *Informations* (tipo 1) y la espera de
`CAM_INFO2`. Solo fija lo leído en bytes de `av-cam.bin` 3.21 (base de carga `0x43541000`,
sha256 `b60c845c…56bb9`); no ejecuta firmware, no toca cámara y no demuestra captura.

Dónde está cada cosa en el binario (VERIFICADO con Capstone sobre esos mismos bytes):

- Constructor de trama `0x43B7B276`: `len = size + 8`, cabecera `0xF0` en `+0`, longitud LE en
  `+1/+2`, `tipo & 7` en `+3`, parámetro en `+4`, ID en `+5`, datos en `+6`, checksum LE en
  `len-3`, pie `0x55` en `len-1`.
- Checksum `0x43B7B25E`: suma de 16 bits de `buf+1` durante `len-4` bytes (cubre longitud, tipo,
  parámetro, ID y datos; excluye cabecera, checksum y pie).
- Analizador `0x436E2678`: `buf[0]==0xF0`, `buf[len-1]==0x55`, checksum, longitud recibida y
  `(buf[3] & 7) - 1 <= 2`. El tipo 1 es *Informations*; el ID se busca en la tabla de
  descriptores `0x4401CA4A` (`{id u16, size u16, extra u16}`, 6 B/entrada, terminador `0x0100`).
  Se descarta el ID si no está o si `extra == 0`.
- Informations del cuerpo: ID 3 (21 B) e ID 4 (14 B), `extra = 0` (el objetivo no contesta).
- Informations del objetivo: ID 5 e ID 6, `size = 0` y `extra = 255` (longitud variable). El
  analizador las trata aparte (`0x436E287A`: `id-5 <= 1`; `0x436E2884`: `id == 5`) y para el
  ID 5 ejecuta `0x436E3648`; después copia `(instantánea[1] & 3)` a `ctx+0x14` y lo compara con
  `ctx+0x10` (`0x436E28C0`/`0x436E28E2`): si no coincide registra
  `[MOUNT_ERROR]: [BL]VSYNC ERR Informations1 VD Rap Detect` (`0x43C967B8`) y reinicia la
  montura (`0x436E5E3C(3, 0xFF)`).
- Espera de `CAM_INFO2` `0x436E2CF8`: exige la puerta de sincronización (`0x436E0934`) y
  `CommState == 5` (`0x436E074C`); temporizador `0x17` (`0x436E2D1E`); con error `-50`
  (`0x436E2D9A`) registra `[MOUNT_ERROR]: [BL]CAM_INFO2_RCV_WAIT_TIMEOUT_ERR[Timer=%d(ms)][ErrCnt=%d]`
  (`0x43C97045`), es decir, ningún escritor de CPU pone el byte de la barrera: la información
  llega por este enlace.
- Transporte: UART de la montura `0xF2001000` (PL011 del canal 1) y PL080 `0xF0102000`; la
  recepción usa el canal 0 (`0xF0102000 + 0x100`; su estado TC se lee en `0xF0102104`) y la
  ráfaga de 8 B con FIFO de 16 B es INFERENCIA de `scripts/gui/avcam/montura.py` (medida en la
  VM, no en la cámara).

Ninguna de estas comprobaciones prueba que la captura funcione ni que la emulación equivalga a
la cámara: fija el contrato del primer eslabón para que un cambio de offset o de byte falle.
"""

from __future__ import annotations

import hashlib
import struct

BASE = 0x43541000
SHA256_321 = "b60c845ccb90c0ff86b7f62f1f3f2ecda714aa20c37805959ebee2b429e56bb9"

CABECERA = 0xF0
PIE = 0x55
SOBRECARGA = 9          # longitud total = len(datos) + 9 (5 de cabecera + ID + 2 checksum + pie)
TIPOS = (1, 2, 3)       # el analizador rechaza 0 y todo lo que no sea 1..3 tras `& 7`
TIPO_INFORMACION = 1
MAX_DATOS = 255         # `extra` de los ID 5/6 en la tabla de descriptores

TABLA_DESCRIPTORES = 0x4401CA4A
ENTRADA = 6
TERMINADOR = 0x0100
CLAVES_TABLA = 65       # 64 IDs (0x01–0x3F) + terminador
SHA256_TABLA = "2afda44a79ec5e58a7262810278c94ed7a0085c687b3170a5ad98b79321e2472"

IDS_CUERPO = (3, 4)     # Informations que manda el cuerpo (tamaños 21 y 14)
IDS_OBJETIVO = (5, 6)   # Informations que manda el objetivo (longitud variable <= 255)

# (dirección, longitud, bytes) — si cualquiera cambia, el contrato ya no vale.
PINES = (
    (0x436E0134, 8, "124b002270b57b44"),   # búsqueda en la tabla de descriptores
    (0x436E27F2, 8, "eb7803f00703013b"),   # puerta (buf[3] & 7) - 1 <= 2
    (0x436E287A, 10, "6b1f9bb2012b48d8052d"),  # ids 5/6: caso aparte y avance
    (0x436E2884, 4, "41d12046"),           # id == 5 -> 0x436E3648
    (0x436E28C0, 8, "5978c1f301018af8"),   # (instantánea[1] & 3) -> ctx+0x14
    (0x436E28E2, 8, "daf81030984514d0"),   # ctx+0x10 frente a ctx+0x14
    (0x436E2CF8, 8, "7fb5404c7c44fdf7"),   # entrada de la espera de CAM_INFO2
    (0x436E2D1E, 2, "1720"),               # temporizador 0x17
    (0x436E2D9A, 4, "10f1320f"),           # error -50 = plazo agotado
    (0x43B7B25E, 8, "0346002010b50246"),   # checksum de 16 bits
    (0x43B7B276, 8, "2de9f0470446b0f8"),   # constructor de trama
    (0x43B7B29C, 4, "f0232689"),           # cabecera 0xF0
    (0x43B7B2CE, 4, "5523ab70"),           # pie 0x55
    (0x43A1C298, 4, "042110f0"),           # 0xF0102104: canal 0 del PL080 (estado TC)
    (0x43A1C320, 4, "001000f2"),           # 0xF2001000: UART de la montura
)

CADENAS = (
    (0x43C967B8, "[MOUNT_ERROR]: [BL]VSYNC ERR Informations1 VD Rap Detect"),
    (0x43C97045, "[MOUNT_ERROR]: [BL]CAM_INFO2_RCV_WAIT_TIMEOUT_ERR[Timer=%d(ms)][ErrCnt=%d]"),
    (0x43C96EC7, "[MOUNT_ERROR]: [BL]MOUNT_ERR_DATASIZE OVER ANALYSE_NG:ID = %02Xh size [%d][%d]"),
)


class TramaInvalida(ValueError):
    """La trama no cumple el contrato del analizador."""


def construye(ident: int, datos: bytes = b"", tipo: int = 2, param: int = 0) -> bytes:
    """Trama BL tal como la serializa `0x43B7B276` (el objetivo usa `tipo=1`)."""
    if not 0 <= param <= 0xFF or not 1 <= ident <= 0xFF:
        raise ValueError("param/ID fuera de un byte")
    cuerpo = (len(datos) + SOBRECARGA).to_bytes(2, "little") + bytes([tipo & 7, param, ident]) + datos
    return bytes([CABECERA]) + cuerpo + (sum(cuerpo) & 0xFFFF).to_bytes(2, "little") + bytes([PIE])


def lee_trama(trama: bytes) -> dict[str, int | bytes]:
    """Deshace la trama y aplica las comprobaciones del analizador (`0x436E2678`)."""
    if len(trama) < SOBRECARGA or len(trama) > MAX_DATOS + SOBRECARGA:
        raise TramaInvalida(f"longitud {len(trama)} fuera de 9..{MAX_DATOS + SOBRECARGA}")
    if trama[0] != CABECERA:
        raise TramaInvalida("HEADER_NG")
    if trama[-1] != PIE:
        raise TramaInvalida("FOOTER_NG")
    largo = int.from_bytes(trama[1:3], "little")
    if largo != len(trama):
        raise TramaInvalida("DATASIZE_NG")
    if int.from_bytes(trama[-3:-1], "little") != sum(trama[1:-3]) & 0xFFFF:
        raise TramaInvalida("CHECKSUM_NG")
    tipo = trama[3] & 7
    if tipo not in TIPOS:
        raise TramaInvalida("COMMTYPE_NG")
    return {"tipo": tipo, "param": trama[4], "ident": trama[5], "datos": trama[6:-3]}


def entradas(tabla: bytes) -> dict[int, tuple[int, int]]:
    """Tabla de descriptores `0x4401CA4A` como {ID: (size, extra)} hasta el terminador."""
    fuera: dict[int, tuple[int, int]] = {}
    for k in range(0, len(tabla) - ENTRADA + 1, ENTRADA):
        ident, size, extra = struct.unpack_from("<HHH", tabla, k)
        if ident == TERMINADOR:
            return fuera
        fuera[ident] = (size, extra)
    raise TramaInvalida("tabla sin terminador 0x0100")


def verifica(firmware: bytes) -> list[str]:
    """Compara el binario con el contrato. Lista vacía = todo en su sitio (bytes y tabla)."""
    fallos: list[str] = []
    for addr, largo, esperado in PINES:
        obtenido = firmware[addr - BASE : addr - BASE + largo].hex()
        if obtenido != esperado:
            fallos.append(f"{addr:#010x}: {obtenido} != {esperado}")
    tabla = firmware[TABLA_DESCRIPTORES - BASE : TABLA_DESCRIPTORES - BASE + ENTRADA * CLAVES_TABLA]
    if hashlib.sha256(tabla).hexdigest() != SHA256_TABLA:
        fallos.append(f"tabla de descriptores {TABLA_DESCRIPTORES:#x}: sha256 distinto")
    for addr, texto in CADENAS:
        crudo = firmware[addr - BASE : addr - BASE + len(texto)]
        if crudo != texto.encode("latin-1"):
            fallos.append(f"cadena en {addr:#010x}: {crudo!r}")
    return fallos
