#!/usr/bin/env python3
"""SA-0 — piezas nuevas del arnés de máquina completa (CFW 4.28), encima de `completa.py`.

`completa.py` ya arranca la cámara emulada (`Sesion`), saca capturas (`captura`), pulsa teclas
(`tecla`), crea y lista la SD (`sd_crea` / `sd_lista`) y apaga (`apaga`). Este módulo añade lo que
necesitan las pruebas del equipo y allí no estaba:

* **`Backup` / `lector_backup` / `backup`** — lectura de una propiedad del Backup por su id, tal cual la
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
* **`fotos` / `cuenta_fotos`** — el contador de capturas: nº de JPEG que deja la cámara en la SD
  emulada (`sd_lista`, y `sd_extrae` para copiarlos). Cuenta `.JPG/.JPEG/.ARW` de `DCIM/`, así que
  distingue 1 de N.
* **`tramas_lente`** — las tramas que el cuerpo manda al objetivo por el bus de la montura
  (cabecera `0xF0`, `[F0][len_lo][len_hi][commtype][b4][bloques…][sum_lo][sum_hi][55]`; formato y
  analizador en `analysis/s66/lens_fwupdate_dsp.md` §2). Se leen del log de QEMU:
  * con `A6K_LENS_LOG=1` el modelo de objetivo del emulador (`hw/misc/cxd90014_lens.c`, parche
    `scripts/emu/maquina/152-lente-trama-log.patch`) escribe la trama **completa en hexa**, y de ahí
    sale el argumento de la orden (p. ej. el paso s16 del comando `0x1D` de enfoque, G57 §1);
  * sin ese parche queda el evento de traza `a6k_lens_frame` (`-trace enable=a6k_lens_frame`), que
    da longitud, tipo, `b4` y el id del primer bloque, pero **no** los datos.
* **`listo`** — dejar la cámara en la pantalla de disparo. Es la versión corregida de
  `completa.listo`: **espera a que el diálogo esté en pantalla y solo entonces pulsa** (el «abajo» de
  `completa.instala_usb` para cancelar el aviso de área/fecha/hora), y si la misma pantalla se repite
  prueba otras teclas en vez de insistir.
* **`cambia`, `texto`, `palabras_ocr`, `filas_ocr`, `fila_resaltada`, `etiqueta_en`** — utilidades de
  pantalla: fracción de píxeles que cambian entre dos capturas (la misma medida que usa la autoprueba de
  `completa.py`), OCR con `tesseract` (el repo prohíbe adjuntar imágenes a la sesión del agente), las
  filas de texto de un menú con su posición y la fila resaltada. Con eso las pruebas navegan el menú
  leyendo los rótulos en vez de dar por hecha una posición fija.
* **`bl_thumb`** — destino de un `bl` Thumb-2: comprueba en RAM que el gancho de Focus Bracket de la
  build está donde debe (`0x438C6F68` → envoltorio de `ZONA_G18`).
"""
from __future__ import annotations

import hashlib
import re
import struct
import subprocess
import time
from pathlib import Path

BASE_BACKUP = 0x82EC0000      # PA de destino del Backup (palabra 0 del fichero; medido, tema 06 §1)
BACKUP_TOTAL = 852_647        # doff + dsz de los 31 volcados de cámara y del emulador
LENTE_CMD_ENFOQUE = 0x1D      # orden de paso de enfoque relativo (G57 §1)

# Ids del Backup que usan las pruebas del CFW 4.28 (1 B cada uno; `scripts/cfw_ajustes.py` y
# `scripts/lut/film_userland.py`). Las filas de Film cogen `ID_LIBRES[0..3]` y el ACK `ID_LIBRES[8]`;
# Focus Bracket usa `build_cfw_film.FB_IDS` para no chocar con ellas (G107); High ISO NR es de Sony.
ID_NR = 0x1070107             # High ISO NR de Sony: 0 = «OFF (total)», 1/2/3 niveles (G117)
ID_FILM_KODAK = 0x1070210     # fila «Kodak» de la carpeta Film: 0 = Off, 1…15 = sus looks
ID_FILM_FUJI = 0x1070211      # fila «Fujifilm»: 0 = Off, 1…14
ID_FILM_SIM = 0x107020C       # fila «Fujifilm Sim»: 0 = Off, 1…9
ID_FILM_BN = 0x107020D        # fila «B/N»: 0 = Off, 1…3
ID_FILM_TODAS = 0x1070219     # lista única del menú Fn (G100): 0 = Off, 1…N = look global
ID_FILM_ACK = 0x1070216       # ACK que vigila av-cam: nº de look activo (0 = Off)
ID_GRANO = 0x107021A          # «Grano»: 0/3/7/12 (G123)
ID_FB_N = 0x107020E           # «Focus Bracket» en las builds con Film (build_cfw_film.FB_IDS)
ID_FB_PASO = 0x107020F        # «Focus Br. paso» (G57 §2)
IDS_FILM = (ID_FILM_KODAK, ID_FILM_FUJI, ID_FILM_SIM, ID_FILM_BN, ID_FILM_TODAS, ID_FILM_ACK)

FOTO_SUFIJOS = (".JPG", ".JPEG", ".ARW")


# --------------------------------------------------------------------------- Backup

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


# --------------------------------------------------------------------------- contador de capturas

def pon_en_ram(sesion, pid: int, valor: bytes, *, base: int = BASE_BACKUP) -> dict:
    """Escribe un ajuste `pid` = `valor` en la **copia de RAM** del Backup, desde el propio modelo.

    Es la tabla que lee el userland (la misma que escribe la interfaz al cambiar un ajuste), así que
    sirve para medir el efecto de una función sin recorrer el menú. La escritura la hace la propiedad
    `backup` de la máquina (`181-backup-escritura.patch`): `qom-set /machine backup PID=VALOR`, con el
    checksum `Data_CalChecksum` recalculado dentro del modelo. Antes se probó con el gdbstub: el byte
    entraba igual, pero el invitado se quedaba atascado al desenganchar (D-26).

    Se admiten ajustes de **1, 2, 4 y 8 B** (el parche `211`, que generaliza la escritura de `181`:
    el periodo del tick del autodisparador `0x010708FF` mide 4 B y `0x0028000F`, 8 B).  El tamaño
    que se manda tiene que ser el que declara la tabla del Backup; se valida contra el Backup antes
    de mandar nada, y el resultado se comprueba leyendo la RAM (`pmemsave`), no se da por hecho.
    """
    import struct as _struct

    if len(valor) not in (1, 2, 4, 8):
        return {"ok": False, "error": f"tamaños admitidos: 1, 2, 4 u 8 B (llegaron {len(valor)} B)"}
    b = lector_backup(sesion, base)
    entrada = b.entrada(pid)
    if entrada is None:
        return {"ok": False, "error": f"el Backup no tiene 0x{pid:X}"}
    _, ptr = _struct.unpack_from("<HI", b.d, entrada)
    tam = ptr >> 24
    if tam != len(valor):
        return {"ok": False, "error": f"0x{pid:X} mide {tam if tam not in (0, 0xFF) else '?'} B, "
                                      f"no {len(valor)} B"}
    antes = b.get(pid)
    orden = f"qom-set /machine backup {pid:X}={valor.hex()}"
    salida = sesion.hmp(orden)
    despues = backup(sesion, pid, base=base)
    return {"ok": despues == valor, "antes": antes.hex(), "despues": despues.hex() if despues else None,
            "orden": orden, "salida": salida.strip()[-120:]}


def fotos(ficheros: list[str]) -> list[str]:
    """De una lista de rutas de la SD (`sd_lista`), las capturas: `DCIM/**/*.JPG|*.JPEG|*.ARW`."""
    return [f for f in ficheros
            if "/" in f and f.split("/")[0].upper() == "DCIM" and f.upper().endswith(FOTO_SUFIJOS)]


def cuenta_fotos(ficheros: list[str]) -> int:
    """Contador de capturas: nº de JPEG/ARW en `DCIM/` de la SD emulada (1 distinto de N)."""
    return len(fotos(ficheros))


# --------------------------------------------------------------------------- tramas de lente

_RE_TRAMA_DATOS = re.compile(r"lens frame (\d+) B t=(-?\d+)us ([0-9a-fA-F]+)")
_RE_TRAMA_TRAZA = re.compile(r"a6k_lens_frame body frame len (\d+) type (\d+) b4 0x([0-9a-fA-F]+) "
                             r"first block 0x([0-9a-fA-F]+) t=(-?\d+)")


def tramas_lente(texto_log: str, cmd: int | None = None) -> list[dict]:
    """Tramas del bus cuerpo→objetivo que aparecen en un log de QEMU, en orden.

    Cada entrada: `{t, n, tipo, b4, id, datos, paso, completo}`. `t` en µs de reloj virtual de QEMU;
    `id` es el byte del primer bloque pedido (0x1D = paso de enfoque, G57 §1); `paso` solo se rellena
    para `0x1D` y solo cuando el log trae los datos (`A6K_LENS_LOG=1` + parche de la sonda);
    `completo = False` cuando la fuente es el evento de traza y no hay bytes.
    Con `cmd` se filtra a ese id.
    """
    fuera: list[dict] = []
    for linea in texto_log.splitlines():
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


# --------------------------------------------------------------------------- pantalla

def cambia(a: Path, b: Path, umbral: int = 24) -> float:
    """Fracción de píxeles que cambian entre dos capturas (igual que `prueba()` de `completa.py`)."""
    from PIL import Image, ImageChops
    d = ImageChops.difference(Image.open(a).convert("L"), Image.open(b).convert("L"))
    return d.point(lambda v: 255 if v > umbral else 0).histogram()[255] / (d.width * d.height)


def texto(png: Path, idioma: str = "spa+eng", psm: int = 6) -> str:
    """OCR de una captura (el agente no abre imágenes: se comprueban los rótulos como texto)."""
    try:
        r = subprocess.run(["tesseract", str(png), "stdout", "-l", idioma, "--psm", str(psm)],
                           capture_output=True, text=True, check=False)
    except FileNotFoundError:
        return ""
    return " ".join(r.stdout.split())


def fila_resaltada(png: Path, banda: int = 6, arriba: int = 55, abajo: int = 415,
                   minimo: int = 120) -> tuple[int, int] | None:
    """Franja (y0, y1) de la fila del cursor: la que está pintada en **naranja**.

    Medido en la NAND 4.25: el cursor del menú se pinta con fondo naranja (el mismo naranja del botón de
    acción de los diálogos), igual que la pestaña activa. Antes se buscaba la franja más clara por
    luminancia y salía la barra de ayuda del pie («MENU», «Intro»), o el rótulo blanco de una fila que no
    era: `etiqueta_en` devolvía vacío y la navegación no veía ningún renglón
    (`build/emu/SA0-acept/camara/nav-ajuste-t3p2.png`, medido (422, 435) y luego (120, 133)).

    Se cuentan píxeles naranjas por fila (muestreando de 2 en 2), se elige la fila con más y se extiende
    el tramo mientras siga habiendo naranja. None si ninguna fila llega a `minimo` (vista en vivo, listas
    sin cursor, páginas en negro).
    """
    from PIL import Image

    im = Image.open(png).convert("RGB")
    px, ancho = im.load(), im.width
    tope = min(abajo, im.height)
    cuenta = dict.fromkeys(range(arriba, tope), 0)
    for y in range(arriba, tope):
        n = 0
        for x in range(0, ancho, 2):
            r, g, b = px[x, y]
            if r > 110 and 0.25 * r < g < 0.7 * r and b < 0.4 * r:
                n += 1
        cuenta[y] = n
    mejor = max(cuenta, key=lambda y: cuenta[y])
    if cuenta[mejor] < minimo:
        return None
    umbral = cuenta[mejor] / 4
    y0 = mejor
    while y0 > arriba and cuenta[y0 - 1] >= umbral:
        y0 -= 1
    y1 = mejor
    while y1 + 1 < tope and cuenta[y1 + 1] >= umbral:
        y1 += 1
    if y1 - y0 < banda:
        y0, y1 = max(arriba, mejor - banda), min(tope, mejor + banda + 1)
    return y0, y1


# Propiedades del Backup que resumen el estado que las pruebas miran (ids verificados en cámara y en
# el menú del emulador: `reports/emu-wbi-100/tema-06-backup.md` y `build/emu425/aceptacion428.py`).
IDS_ESTADO = (0x1070107, 0x107020C, 0x107020D, 0x107020E, 0x107020F, 0x1070210, 0x1070211,
              0x1070216, 0x107021A, 0x107031C)


def estado(sesion, png: Path, *, lector: Backup | None = None,
           ids: tuple[int, ...] = IDS_ESTADO) -> dict:
    """Estado de la cámara **leído**, no interpretado: píxeles del búfer + Backup + contadores.

    Es la sustitución del OCR como fuente de decisión (fase 1.4): la pantalla se describe con su
    firma SHA-1 y con la fila/pestaña resaltadas medidas por color; los ajustes se leen del Backup
    que el userland tiene en RAM (`backup()`); el resto son contadores. El OCR queda para comprobar
    rótulos, nunca para decidir. Devuelve un dict serializable (JSON) para que la aceptación lo
    guarde tal cual.
    """
    import hashlib

    datos = Path(png).read_bytes()
    fuera: dict = {"pantalla": str(png), "firma": hashlib.sha1(datos).hexdigest()[:16]}
    try:
        fuera["fila"] = list(fila_resaltada(png) or ())
        fuera["pestana"] = pestana_resaltada(png)
    except (OSError, ValueError) as e:                     # PNG ilegible: se anota, no se inventa
        fuera["error_pixeles"] = f"{type(e).__name__}: {e}"
    lector = lector or lector_backup(sesion)
    fuera["backup"] = {f"0x{i:07X}": (b.hex() if (b := backup(sesion, i, lector=lector)) else None)
                       for i in ids}
    try:
        fuera["capturas"] = cuenta_fotos(fotos(sesion.sd_lista())) if getattr(sesion, "sd", None) else 0
    except (OSError, AttributeError):
        fuera["capturas"] = None
    klog = sesion.klog()
    fuera["klog"] = klog[-1][:160] if klog else ""
    return fuera


def pestana_resaltada(png: Path, iconos: int = 6, alto: int = 112, umbral: int = 150,
                      filas: int = 50) -> int | None:
    """Índice del icono **activo** de la barra de pestañas del menú (0 = el de más a la izquierda).

    Medido en el menú del CFW 4.28 (`runs/func-menu/01-menu.png` y `02-menu-derecha.png`, 640×480): la
    celda activa lleva un **marco claro** de 1-2 px en sus dos bordes verticales —x=319 y 419 para la
    4ª celda (la de aplicaciones), x=419 y 519 para la 5ª (reproducción)— con ≥80 filas por encima de
    150 de luminancia; las demás columnas no pasan de 30. Se buscan esas dos verticales y el índice sale
    del centro. La **barra naranja** de debajo del número es el subrayado de la *página*, no la pestaña:
    por eso la versión anterior (contar naranja en la franja) devolvía otra cosa. Devuelve None si no
    hay marco (vista en vivo, una lista sin barra de pestañas).
    """
    from PIL import Image
    im = Image.open(png).convert("L")
    if im.height < alto + 8:
        return None
    px = im.load()
    bordes = [x for x in range(im.width)
              if sum(1 for y in range(5, alto) if px[x, y] > umbral) >= filas]
    if len(bordes) < 2:
        return None
    ancho = im.width / iconos
    centro = (bordes[0] + bordes[-1]) / 2
    return min(int(centro / ancho), iconos - 1)


def huella_jpeg(datos: bytes) -> dict:
    """Huella de los **píxeles** de un JPEG (no del fichero): sha de los píxeles y sus medias.

    Medido el 06-12-2026 (EMU-FID-EFECTO-PP-FALSO): dos fotos con distinto Picture Profile difieren en
    74 bytes, **todos dentro de APP1/EXIF**, y los píxeles decodificados son idénticos. Comparar el
    `sha256` del fichero daba por bueno un efecto que la imagen no tiene; esto lo dice como es.
    """
    import io

    from PIL import Image, ImageStat
    try:
        im = Image.open(io.BytesIO(datos)).convert("RGB")
    except (OSError, ValueError):        # JPEG truncado o que no es JPEG: se dice, no se adivina
        return {"pixeles": None, "motivo": "no decodifica"}
    return {"pixeles": hashlib.sha256(im.tobytes()).hexdigest()[:16], "tam": list(im.size),
            "media": [round(x, 1) for x in ImageStat.Stat(im).mean]}


def lee_xp(texto: str, palabras: int | None = None) -> list[int]:
    """Palabras de un volcado `xp /Nxw` del monitor de QEMU (`palabras` recorta o deja tal cual).

    Sirve para **vigilar un registro** sin gdb: el monitor lee la memoria física por el espacio de
    direcciones de la máquina, así que un bloque MMIO devuelve lo que el modelo tenga latchado. Es lo
    que se usó el 08-12-2026 para ver que el invitado escribe una curva de tono de 96 palabras en
    `0xF3215300` (D-08) y que **no** la reescribe al cambiar el selector del Picture Profile en el
    Backup: cuatro volcados idénticos palabra a palabra con PP1, PP10 y Off (`runs/d08-isp2`).

    No inventa: sin líneas con dirección devuelve la lista vacía, para que quien llame distinga «el
    monitor no contestó» de «el registro vale 0».
    """
    fuera: list[int] = []
    for linea in texto.splitlines():
        if ":" not in linea:
            continue
        for trozo in linea.split(":", 1)[1].split():
            try:
                fuera.append(int(trozo, 16))
            except ValueError:
                pass
    return fuera if palabras is None else fuera[:palabras]


def celda_resaltada(png: Path, y0: int = 280, celdas: int = 6, minimo: int = 200) -> int | None:
    """Celda seleccionada de la rejilla de Fn (0 = la de más a la izquierda), sin OCR.

    Medido en el Fn del CFW 4.28 desde la vista en vivo (`runs/fn-vivo/1-fn.png`, 640×480): la rejilla
    ocupa de `y≈280` al pie, con seis celdas de `w/6`, y la seleccionada se pinta con el naranja de
    siempre (la primera lleva 3 281 px naranjas en la banda de la rejilla). El rótulo de arriba («Cebra»)
    también es naranja, así que se cuenta solo por debajo de `y0`. Devuelve None si no hay rejilla.
    """
    from PIL import Image
    im = Image.open(png).convert("RGB")
    if im.height <= y0 + 10:
        return None
    px = im.load()
    ancho = im.width // celdas
    cuenta = [0] * celdas
    for y in range(y0, im.height - 60):
        for x in range(im.width):
            r, g, b = px[x, y]
            if r > 110 and 0.25 * r < g < 0.7 * r and b < 0.4 * r:
                cuenta[min(x // ancho, celdas - 1)] += 1
    mejor = max(range(celdas), key=lambda i: cuenta[i])
    return mejor if cuenta[mejor] > minimo else None


# --------------------------------------------------------------------------- código ARM

def bl_thumb(datos: bytes, pa: int) -> int | None:
    """Destino de un `bl` Thumb-2 de 4 B situado en `pa` (None si los bytes no son un `bl`).

    Se usa para comprobar en la RAM de la cámara que el parche de Focus Bracket está puesto: en
    `0x438C6F68` (`Stage_EncodeJpeg_MainYC`, G57 §7) el original es `bl 0x438C6D30` y el parcheado
    salta al envoltorio de `ZONA_G18` (`0x43FB8220` en las builds con Film).
    """
    if len(datos) < 4:
        return None
    h1 = int.from_bytes(datos[0:2], "little")
    h2 = int.from_bytes(datos[2:4], "little")
    if (h1 & 0xF800) != 0xF000 or (h2 & 0xD000) != 0xD000:
        return None
    s = (h1 >> 10) & 1
    j1, j2 = (h2 >> 13) & 1, (h2 >> 11) & 1
    i1, i2 = (~(j1 ^ s)) & 1, (~(j2 ^ s)) & 1
    off = (s << 24) | (i1 << 23) | (i2 << 22) | ((h1 & 0x3FF) << 12) | ((h2 & 0x7FF) << 1)
    if off & (1 << 24):
        off -= 1 << 25
    return (pa + 4 + off) & 0xFFFFFFFF


# --------------------------------------------------------------------------- primera vez

# Estrategias por orden para un diálogo de primera vez. La primera es «Intro» a secas; el «abajo» que
# lleva el foco del aviso de área/fecha/hora a «Cancelar» se pulsa ANTES, cuando el diálogo ya está en
# pantalla (ver `listo`). Si la MISMA pantalla vuelve a salir, se prueba otra variante en vez de insistir
# con la misma tecla.
ORDEN_DIALOGO = (("ret",), ("down", "ret"), ("up", "ret"), ("left", "ret"))


def normaliza(txt: str) -> str:
    """Texto en minúsculas y sin tildes, para comparar rótulos («Ajustar área» = «ajustar area»)."""
    import unicodedata

    sin = unicodedata.normalize("NFD", txt or "")
    return "".join(c for c in sin if not unicodedata.combining(c)).lower()


#: Frases del aviso de primera vez que **no** tiene botón naranja (SA-5, 03-12-2026): «Configuración
#: área / Fecha/Hora». `completa.dialogo()` no lo ve porque cuenta píxeles del botón de acción.
AVISO_FECHA = ("configuracion area", "configuracion de area", "ajustar area", "ajuste fecha",
               "ajuste de fecha", "fecha/hora", "area/fecha", "ajustar fecha")

#: Frases de la página de ajuste ya abierta (si el aviso se aceptó mal, la cámara acaba aquí y las
#: teclas del menú cambian la fecha en vez de navegar).
PAGINA_FECHA = ("ajuste fecha/hora", "fecha/hora", "fecha y hora", "zona horaria")


def aviso_fecha(txt: str) -> bool:
    """¿El OCR es el aviso de «Configuración área / Fecha/Hora»? (el que no tiene botón naranja)."""
    n = normaliza(txt)
    return any(x in n for x in AVISO_FECHA)


def pagina_fecha(txt: str) -> bool:
    """¿El OCR es la página de ajuste de fecha/hora? (la cámara quedó dentro y el menú no navega)."""
    n = normaliza(txt)
    return any(x in n for x in PAGINA_FECHA)


def teclas_dialogo(txt: str = "", repeticiones: int = 0) -> tuple[str, ...]:
    """Teclas para aceptar un diálogo de primera vez según cuántas veces se ha repetido esa pantalla.

    `txt` es su OCR (solo informativo, queda en la evidencia) y `repeticiones` cuenta las veces
    seguidas que ha salido el mismo texto: 0 → «Intro»; 1 → «abajo»+«Intro»; 2 → «arriba»+«Intro»;
    3 → «izquierda»+«Intro»; y vuelta a empezar.
    """
    return ORDEN_DIALOGO[repeticiones % len(ORDEN_DIALOGO)]


def espera_pantalla(sesion, carpeta: Path, *, quietas: int = 3, tope: float = 60.0,
                    cada: float = 2.0, nombre: str = "espera.png") -> Path:
    """Espera a que la pantalla deje de cambiar (`quietas` capturas iguales seguidas).

    `listo()` vuelve en cuanto el último diálogo desaparece, pero el userland sigue pintando la vista
    en vivo unos segundos: pulsar justo entonces pierde la tecla (medido el 06-12 con dos QEMU en
    marcha: la captura salía a medias y `m` no abría el MENÚ). Se mira el PNG byte a byte, sin OCR.
    """
    fin = time.monotonic() + tope
    previo, iguales = None, 0
    png = sesion.captura(carpeta / nombre)
    while time.monotonic() < fin:
        datos = png.read_bytes()
        iguales = iguales + 1 if datos == previo else 1
        if iguales >= quietas:
            return png
        previo = datos
        time.sleep(cada)
        png = sesion.captura(carpeta / nombre)
    return png


def listo(sesion, carpeta: Path, dialogos: int = 4, *, tope: int = 90, espera: float = 8,
          espera_dialogo: float = 12, espera_tecla: float = 1.5,
          tope_s: float = 300.0) -> list[str]:
    """Deja la cámara en la pantalla de disparo aceptando los diálogos de primera vez.

    Orden de las cosas (importante): **primero se espera a que el diálogo esté en pantalla y solo
    entonces se pulsa**. El aviso de «Configuración área/Fecha/Hora» se cierra con **«m»** (MENU hace de
    «Cancelar»; medido por SA-1b): «abajo»+«Intro» **entra** en el ajuste de fecha, que es una página sin
    Cancelar donde las teclas siguientes mueven la hora y la región. Pulsar «abajo» antes de que el diálogo exista (cuando el arranque tarda más
    de lo previsto: la NAND sellada hace su ciclo OFF_BY_BIS y `Kernel Jump MODE#2`) deja el foco donde
    estaba y el «Intro» siguiente **abre el ajuste de fecha**, con lo que la sesión se queda alternando
    dos pantallas hasta agotar la espera (fallo reportado por SA-4 el 03-12-2026).

    Si la misma pantalla se repite (misma firma SHA-1 de la captura, que no depende del OCR), se prueban
    variantes de teclas (`teclas_dialogo`). Devuelve el OCR de los diálogos aceptados.

    `tope_s` es un tope de reloj de pared: cada vuelta cuesta una captura, un OCR y una espera, así que
    con un diálogo que reaparece (la base de datos de imágenes tarda 22 s y se relanza) la espera podía
    irse a 10-12 min. Al agotarse se deja `sesion.dialogos_incompletos = True` y se vuelve con lo visto,
    para que quien llama lo diga en vez de colgarse (medido el 06-12: dos corridas se quedaron ahí).
    """
    import completa as K

    vistos: list[str] = []
    pulsadas = libres = 0
    anterior, repes = None, 0
    primero = True
    fin = time.monotonic() + tope_s
    for _ in range(tope):
        if time.monotonic() > fin:
            sesion.dialogos_incompletos = True
            return vistos
        png = sesion.captura(carpeta / "dlg.png")
        if K.dialogo(png):
            libres = 0
            pulsadas += 1
            txt = texto(png)
            vistos.append(txt)
            firma = hashlib.sha1(png.read_bytes()).hexdigest()   # la misma pantalla, mismo PNG
            repes = repes + 1 if firma == anterior else 0
            anterior = firma
            # «abajo» solo sirve para llegar a un botón de Cancelar; en un aviso de un solo botón
            # («PlayMemories Home / www.sony.net/pm», medido el 06-12) mueve el foco fuera del botón y
            # los «Intro» siguientes no hacen nada: el aviso no se cerraba nunca.
            if primero and "cancelar" in txt.lower():
                sesion.tecla("down")
                time.sleep(espera_tecla)
            primero = False
            for k in teclas_dialogo(txt, repes):
                sesion.tecla(k)
                time.sleep(espera_tecla)
            time.sleep(espera_dialogo)
            continue
        if not K.negra(png):
            # El aviso de «Configuración área / Fecha/Hora» no lleva botón naranja y trae «Intro /
            # Cancelar»: **MENU hace de Cancelar** (medido por SA-1b el 03-12-2026). Cerrarlo con
            # «abajo»+«Intro» *entra* en «Ajuste fecha/hora», una página sin Cancelar en la que «abajo»
            # mueve la hora y la región y de la que solo se sale con «m»: de ahí las sesiones raras.
            # Si ya estamos dentro de esa página, también se sale con «m».
            txt = texto(png)
            # La NAND sellada por el camino de la cámara arranca dentro de la aplicación de
            # PlayMemories (aviso «www.sony.net/pm» y luego «Introducción al servicio»): no es un
            # diálogo naranja sino dos pantallas con las que hay que salir para llegar a la vista en
            # vivo. Medido el 06-12: el aviso se cierra con «Intro» y la aplicación con MENU.
            if re.search(r"sony\.net/pm|playmemories|introducci", txt, re.IGNORECASE):
                libres = 0
                pulsadas += 1
                vistos.append(txt)
                sesion.tecla("ret" if "aceptar" in txt.lower() else "m")
                time.sleep(espera_dialogo)
                continue
            if aviso_fecha(txt) or pagina_fecha(txt):
                libres = 0
                pulsadas += 1
                vistos.append(txt)
                sesion.tecla("m")
                time.sleep(espera_dialogo)
                continue
        if K.negra(png):
            libres = 0
            sesion.hmp("system_wakeup")
        else:
            libres += 1
        # Criterio de salida: pantalla estable sin diálogo. Antes se exigía además haber pulsado
        # `dialogos` (4) avisos, y una corrida con solo tres se quedaba dando vueltas hasta el tope y
        # bloqueaba todo lo que venía detrás (medido el 06-12 en `runs/acept-pp2`: `ui` bloqueado con
        # la cámara ya en la pantalla de disparo). Seis pantallas seguidas sin diálogo son ~60 s de
        # cámara estable; `pulsadas` queda solo como dato.
        if libres >= 6:
            return vistos
        time.sleep(espera)
    return vistos


# --------------------------------------------------------------------------- OCR por filas

def palabras_ocr(png: Path, idioma: str = "spa+eng", psm: int = 6) -> list[dict]:
    """Palabras que ve `tesseract` con su posición: `{texto, x, y, alto, ancho}` (salida TSV)."""
    try:
        r = subprocess.run(["tesseract", str(png), "stdout", "-l", idioma, "--psm", str(psm), "tsv"],
                           capture_output=True, text=True, check=False)
    except FileNotFoundError:
        return []
    fuera = []
    for linea in r.stdout.splitlines()[1:]:
        c = linea.split("\t")
        if len(c) < 12 or not c[11].strip():
            continue
        fuera.append({"texto": c[11], "x": int(c[6]), "y": int(c[7]),
                      "ancho": int(c[8]), "alto": int(c[9])})
    return fuera


def filas_ocr(png: Path, idioma: str = "spa+eng", psm: int = 6, tolerancia: int = 6) -> list[dict]:
    """Filas de texto de la pantalla: `[{y0, y1, texto}]` en orden vertical.

    Agrupa las palabras de `palabras_ocr` por su borde superior (± `tolerancia` px) y las une de
    izquierda a derecha: es lo que permite saber en qué orden aparecen los rótulos de un menú y cuál
    está resaltado (`fila_resaltada`), sin abrir la imagen.
    """
    palabras = sorted(palabras_ocr(png, idioma, psm), key=lambda p: (p["y"], p["x"]))
    filas: list[dict] = []
    for p in palabras:
        if filas and abs(p["y"] - filas[-1]["y0"]) <= tolerancia:
            filas[-1]["palabras"].append(p)
            filas[-1]["y1"] = max(filas[-1]["y1"], p["y"] + p["alto"])
        else:
            filas.append({"y0": p["y"], "y1": p["y"] + p["alto"], "palabras": [p]})
    for f in filas:
        f["palabras"].sort(key=lambda p: p["x"])
        f["texto"] = " ".join(p["texto"] for p in f["palabras"])
        del f["palabras"]
    return filas


def etiqueta_en(png: Path, franja: tuple[int, int] | None = None) -> str:
    """Texto de la pantalla que cae dentro de una franja vertical (la fila resaltada, por defecto)."""
    f = franja or fila_resaltada(png)
    if f is None:
        return ""
    # la franja del cursor puede ser más corta que el renglón (medido (120, 133) sobre un texto de
    # 135..165): basta con que se solapen, no con que el renglón quepa entero dentro
    return " ".join(r["texto"] for r in filas_ocr(png)
                    if r["y1"] >= f[0] - 6 and r["y0"] <= f[1] + 6)
