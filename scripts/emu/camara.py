#!/usr/bin/env python3
"""SA-0 — piezas nuevas del arnés de máquina completa (CFW 4.28), encima de `completa.py`.

`completa.py` ya arranca la cámara emulada (`Sesion`), acepta los diálogos de primera vez (`listo`),
saca capturas (`captura`), pulsa teclas (`tecla`), crea y lista la SD (`sd_crea` / `sd_lista`) y apaga
(`apaga`). Este módulo añade lo que necesitan las pruebas del equipo y allí no estaba:

* **`Backup` / `backup(sesion, pid)`** — lectura de una propiedad del Backup por su id, tal cual la
  tiene el userland en RAM.
  *Dónde está la tabla*: `backup.ko` (`backupfile_init`) lee **la primera palabra del fichero
  `/setting/Backup.bin` como dirección física de destino** y copia allí la imagen. En los 31 volcados
  de la cámara esa palabra vale `0x82EC0000`, y está medido que en el emulador también
  (`reports/emu-wbi-100/tema-06-backup.md` §1 y §5.1: `pmemsave 0x82EC0000 0xD1000` da un BK4 válido
  con `ns=403 np=17167 total=852647`). O sea: la tabla **no** se busca a ciegas; se comprueba la
  cabecera (`0xAAAAAAAA` + `"BK4"`) en `0x82EC0000` y, si no cuadra, se falla con lo que se ve —
  nunca se adivina. La imagen completa son 852 647 B (`doff=0x19CE0`, `dsz=746951`).
  El formato está descrito en `tests/test_emu_wbi_06_backup.py` (`Backup`, espejo de `provision/
  a6kcopy.c`): cabecera de 0x100 B, 6 B por subsistema, 6 B por propiedad `{u16 attr, u32 puntero}`
  con `puntero = tamaño<<24 | offset` (tamaño `0` y `0xFF` = variable, longitud u16 en el offset).
* **`cuenta_fotos` / `fotos`** — el contador de capturas: nº de JPEG que deja la cámara en la SD
  emulada (`sd_lista`, y `sd_extrae` para copiarlos). Cuenta como captura cada `.JPG`/`.JPEG` de
  `DCIM/`; distingue 1 de N porque la lista crece de uno en uno (está probado en
  `tests/emu/test_camara.py` con listas reales de `mdir` y sintéticas).
* **`tramas_lente`** — las tramas que el cuerpo manda al objetivo por el bus de la montura
  (cabecera `0xF0`, `[F0][len_lo][len_hi][commtype][b4][bloques…][sum_lo][sum_hi][55]`; formato y
  analizador en `analysis/s66/lens_fwupdate_dsp.md` §2). Se leen del log de QEMU:
  * con `A6K_LENS_LOG=1` el modelo de objetivo del emulador (`hw/misc/cxd90014_lens.c`, parche
    `scripts/emu/maquina/152-lente-trama-log.patch`) escribe la trama **completa en hexa**, y de ahí
    sale el argumento de la orden (p. ej. el paso s16 del comando `0x1D` de enfoque, G57 §1);
  * sin ese parche queda el evento de traza `a6k_lens_frame` (`-trace enable=a6k_lens_frame`), que
    da longitud, tipo, `b4` y el id del primer bloque, pero **no** los datos.
* **`cambia`, `texto`** — utilidades de pantalla: fracción de píxeles que cambian entre dos capturas
  (la misma medida que usa la autoprueba de `completa.py`) y OCR con `tesseract` para comprobar
  rótulos sin abrir las imágenes (el repo prohíbe adjuntarlas a la sesión del agente).
"""
from __future__ import annotations

import re
import struct
import subprocess
from pathlib import Path

BASE_BACKUP = 0x82EC0000      # PA de destino del Backup (palabra 0 del fichero; medido, tema 06 §1)
BACKUP_TOTAL = 852_647        # doff + dsz de los 31 volcados de cámara y del emulador
ID_FILM = 0x1070107           # «Film Simulation»: 0 = Off, 1… = look (G97/G123)
ID_GRANO = 0x107021A          # «Grano»: 0/3/7/12 (G123)
ID_FB_N = 0x1070212           # «Focus Bracket»: índice de N (G57 §2)
ID_FB_PASO = 0x1070213        # «Focus Br. paso» (G57 §2)
LENTE_CMD_ENFOQUE = 0x1D      # orden de paso de enfoque relativo (G57 §1)

FOTO_SUFIJOS = (".JPG", ".JPEG", ".ARW")


class Backup:
    """Lector de una imagen Backup BK4 (espejo de `Data_GetAttr/Size/DataPt` de `backup.ko`)."""

    COOKIE = 0xAAAAAAAA

    def __init__(self, datos: bytes) -> None:
        self.d = datos
        if len(datos) < 0x100 or datos[0xC:0xE] != b"BK" or datos[0xF] != 0:
            raise ValueError(f"no es un Backup BK: {datos[:0x10]!r}")
        if chr(datos[0xE]) != "4":
            raise ValueError(f"Backup BK{chr(datos[0xE])}: este lector solo entiende BK4")
        self.pa, self.cookie, self.marca = struct.unpack_from("<3I", self.d, 0)
        self.ns, self.np, self.doff, self.dsz, self.ck = struct.unpack_from("<5I", self.d, 0x10)
        if self.cookie != self.COOKIE:
            raise ValueError(f"cookie 0x{self.cookie:08X} != 0x{self.COOKIE:08X} (no está inicializada)")
        self.ptab = 0x100 + 6 * self.ns
        self.total = self.doff + self.dsz
        if self.ptab + 6 * self.np > self.doff or self.total > len(self.d):
            raise ValueError(f"tablas fuera de la imagen (np={self.np}, doff=0x{self.doff:x}, total={self.total})")

    def entrada(self, pid: int) -> int | None:
        """Offset de la entrada de `pid = (subsistema << 16) | índice`, o None si no existe."""
        sub, idx = pid >> 16, pid & 0xFFFF
        if sub >= self.ns:
            return None
        cnt, first = struct.unpack_from("<HI", self.d, 0x100 + 6 * sub)
        return None if idx >= cnt else self.ptab + 6 * (first + idx)

    def saca(self, pid: int) -> tuple[int, bytes] | None:
        """`(attr, bytes)` de la propiedad `pid`, o None si el subsistema/índice no existe."""
        e = self.entrada(pid)
        if e is None:
            return None
        attr, ptr = struct.unpack_from("<HI", self.d, e)
        sz, off = ptr >> 24, ptr & 0xFFFFFF
        if sz in (0x00, 0xFF):                      # longitud variable: u16 delante de los datos
            if off + 4 > len(self.d):
                return None
            n = struct.unpack_from("<H", self.d, off)[0]
            return attr, self.d[off + (4 if sz == 0 else 2):][:n]
        if off + sz > len(self.d):
            return None
        return attr, self.d[off:off + sz]

    def get(self, pid: int) -> bytes:
        r = self.saca(pid)
        if r is None:
            raise KeyError(f"el Backup no tiene la propiedad 0x{pid:X}")
        return r[1]

    def suma(self) -> int:
        """Checksum de `Data_CalChecksum`: suma de bytes con el campo 0x20..0x23 a cero."""
        return sum(b for i, b in enumerate(self.d[:self.total]) if not 0x20 <= i < 0x24) & 0xFFFFFFFF


def lector_backup(sesion, base: int = BASE_BACKUP) -> Backup:
    """Trae de la RAM de la cámara la imagen Backup completa: cabecera, `total` y un `Backup` listo.

    Se lee la cabecera en `base` (= `0x82EC0000`, la PA que el propio fichero lleva en su palabra 0)
    y después solo los 852 647 B útiles, redondeados a página para el `pmemsave`.
    """
    cab = sesion.memoria(base, 0x100)
    if cab[0xC:0x10] != b"BK4\x00":
        raise ValueError(f"no hay cabecera BK4 en 0x{base:X}: {cab[:0x10].hex()} "
                         "(¿la cámara no ha llegado a arrancar el userland?)")
    if struct.unpack_from("<I", cab, 4)[0] != Backup.COOKIE:
        raise ValueError(f"cookie 0x{struct.unpack_from('<I', cab, 4)[0]:08X} en 0x{base:X}: Backup sin inicializar")
    doff, dsz = struct.unpack_from("<2I", cab, 0x18)
    total = doff + dsz
    if not 0x100 < doff <= total <= 0x800000:
        raise ValueError(f"tamaños imposibles en 0x{base:X}: doff=0x{doff:x}, dsz=0x{dsz:x}")
    n = (total + 0xFFF) & ~0xFFF
    return Backup(cab + sesion.memoria(base + 0x100, n - 0x100))


def backup(sesion, pid: int, *, base: int = BASE_BACKUP, lector: Backup | None = None) -> bytes | None:
    """Bytes de la propiedad `pid` del Backup que el userland tiene en RAM (None si no existe el id)."""
    b = lector if lector is not None else lector_backup(sesion, base)
    r = b.saca(pid)
    return None if r is None else r[1]


def fotos(ficheros: list[str]) -> list[str]:
    """De una lista de rutas de la SD (`sd_lista`), las capturas: `DCIM/**/*.JPG|*.JPEG|*.ARW`."""
    return [f for f in ficheros
            if "/" in f and f.split("/")[0].upper() == "DCIM" and f.upper().endswith(FOTO_SUFIJOS)]


def cuenta_fotos(ficheros: list[str]) -> int:
    """Contador de capturas: nº de JPEG/ARW en `DCIM/` de la SD emulada (1 distinto de N)."""
    return len(fotos(ficheros))


_RE_TRAMA_DATOS = re.compile(r"lens frame (\d+) B t=(-?\d+)us ([0-9a-fA-F]+)")
_RE_TRAMA_TRAZA = re.compile(r"a6k_lens_frame body frame len (\d+) type (\d+) b4 0x([0-9a-fA-F]+) "
                             r"first block 0x([0-9a-fA-F]+) t=(-?\d+)")


def tramas_lente(texto: str, cmd: int | None = None) -> list[dict]:
    """Tramas del bus cuerpo→objetivo que aparecen en un log de QEMU, en orden.

    Cada entrada: `{t, n, tipo, b4, id, datos, paso, completo}`. `t` en µs de reloj virtual de QEMU;
    `id` es el byte del primer bloque pedido (0x1D = paso de enfoque, G57 §1); `paso` solo se rellena
    para `0x1D` y solo cuando el log trae los datos (`A6K_LENS_LOG=1` + parche de la sonda);
    `completo = False` cuando la fuente es el evento de traza y no hay bytes.
    Con `cmd` se filtra a ese id.
    """
    fuera: list[dict] = []
    for linea in texto.splitlines():
        if (m := _RE_TRAMA_DATOS.search(linea)):
            n, t, hexa = int(m.group(1)), int(m.group(2)), m.group(3)
            d = bytes.fromhex(hexa) if len(hexa) % 2 == 0 else b""
            if len(d) < n:
                continue
            e = {"t": t, "n": n, "completo": True, "datos": hexa.lower()}
            e["tipo"] = d[3] & 7 if len(d) > 3 else None
            e["b4"] = d[4] if len(d) > 4 else None
            e["id"] = d[5] if len(d) > 5 else None
            e["paso"] = struct.unpack_from("<h", d, 6)[0] if e["id"] == LENTE_CMD_ENFOQUE and len(d) >= 9 else None
            fuera.append(e)
        elif (m := _RE_TRAMA_TRAZA.search(linea)):
            # sin datos: solo la cabecera que imprime el evento de traza del modelo de objetivo
            fuera.append({"t": int(m.group(5)), "n": int(m.group(1)), "completo": False, "datos": None,
                          "tipo": int(m.group(2)), "b4": int(m.group(3), 16), "id": int(m.group(4), 16),
                          "paso": None})
    if cmd is not None:
        fuera = [e for e in fuera if e["id"] == cmd]
    return fuera


def cambia(a: Path, b: Path, umbral: int = 24) -> float:
    """Fracción de píxeles que cambian entre dos capturas (igual que `prueba()` de `completa.py`)."""
    from PIL import Image, ImageChops
    d = ImageChops.difference(Image.open(a).convert("L"), Image.open(b).convert("L"))
    return d.point(lambda v: 255 if v > umbral else 0).histogram()[255] / (d.width * d.height)


def texto(png: Path, idioma: str = "spa+eng") -> str:
    """OCR de una captura (el agente no abre imágenes: se comprueban los rótulos como texto)."""
    try:
        r = subprocess.run(["tesseract", str(png), "stdout", "-l", idioma, "--psm", "6"],
                           capture_output=True, text=True, check=False)
    except FileNotFoundError:
        return ""
    return " ".join(r.stdout.split())
