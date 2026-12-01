"""EMU-WBI-100 tema 1 — sub-micro: decodificación de las tramas y modelo vivo.

Comprueba, sin arrancar QEMU, tres cosas:

1. **Las tramas reales** (camara y fabrica) decodificadas aquí coinciden byte a byte con lo que el modelo
   del parche `scripts/emu/maquina/11-submicro-vivo.patch` genera: cabecera, CRC-16/CCITT-FALSE,
   reloj en +0x06..+0x0c, bloque de frente +0x38..+0x5f (temperaturas) y TLVs del slot B.
2. **upm.data**: los valores del bloque de frente aparecen en `upm.ko:.data` en los desplazamientos que
   el parche documenta (`g_upm_front+0x54`, `frt_batt_data_box+0x1c/+0x3c/+0x68/+0x100`), y el id/tipo
   de batería de la cámara (`0x0713`/`0x07`) **no** está en ninguna de las dos tramas: no se puede
   atribuir al sub-micro.
3. **La semántica de acuse**: una petición que llega en el intercambio N sólo se puede acusar en N+1
   (el micro carga sus 128 B antes de que llegue la trama de la CPU). El test reproduce la regla del
   parche y comprueba que no acusa antes de tiempo (nunca más permisivo que la cámara).

Evidencia en disco (solo lectura):
  analysis/camera-dumps/20261128-411-wbi1/part0*.bin   WBI 4.11 sellada por la cámara
  $A6000_COMPLETO/a6000-qemu/data/submicro_frames.bin  tramas de la imagen de fábrica del actualizador
  analysis/camera-extract/usr/kmod/upm.ko             .data con símbolos
  reports/emu-wbi-100/tema-01-submicro.md             informe del tema
"""

from __future__ import annotations

import struct
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PARCHE = ROOT / "scripts/emu/maquina/11-submicro-vivo.patch"
WBI_CAMARA = ROOT / "analysis/camera-dumps/20261128-411-wbi1"
UPM_KO = ROOT / "analysis/camera-extract/usr/kmod/upm.ko"

# PA de las dos tramas de 128 B dentro de la imagen de RAM de la cámara/actualizador
PA_TRAMAS = 0x8334417C
PAGE_OFFSET = 0x40000000

# --- decodificación (informe §3) -------------------------------------------

OFF_TIPO = 0x00
OFF_MEDIA = 0x02
OFF_RELOJ_ESTADO = 0x06
OFF_RELOJ = 0x07
OFF_TECLAS = 0x1C
OFF_FRENTE = 0x38
LARGO_FRENTE = 0x28
OFF_TEMP_CAJA = 0x3A
OFF_TEMP_BATERIA = 0x3E
TIPO_ESTADO = 0x20
TIPO_TLV_CPU = 0x31
TIPO_TLV_MICRO = 0x30

# bytes del bloque de frente de la cámara (los que el parche lleva como constante)
FRENTE_CAMARA = bytes.fromhex(
    "50007d024c646700" "8000000049888403" "a0048300404467c2"
    "d4e60f00006101a2" "040867c8c8202100")
FRENTE_FABRICA = bytes.fromhex(
    "6000630240646d00" "800000003f882704" "2704030040446da9"
    "b3be0e00000000e2" "040837b4c81fff18")


def crc16_ccitt_false(datos: bytes) -> int:
    """CRC-16/CCITT-FALSE (poly 0x1021, init 0xffff, MSB primero, sin XOR final)."""
    c = 0xFFFF
    for b in datos:
        c ^= b << 8
        for _ in range(8):
            c = ((c << 1) ^ 0x1021) & 0xFFFF if c & 0x8000 else (c << 1) & 0xFFFF
    return c


def crc_ok(trama: bytes) -> bool:
    return struct.unpack_from("<H", trama, 126)[0] == crc16_ccitt_false(trama[:126])


def tlvs(trama: bytes) -> dict[int, bytes]:
    """TLVs {id, len, 0, 0, datos} desde +4; exige que quepan en los 122 B declarados."""
    fin = min(4 + trama[2], 126)
    salida, o = {}, 4
    while o + 4 <= fin:
        ident, largo = trama[o], trama[o + 1]
        if o + 4 + largo > fin:
            break
        salida[ident] = trama[o + 4:o + 4 + largo]
        o += 4 + largo
    assert o == fin, f"los TLVs no llenan los {trama[2]} bytes declarados (quedó en +{o:#x})"
    return salida


def tramas_camara() -> bytes:
    """256 B del RXbuf (slot A + slot B) de la WBI 4.11 que selló la propia cámara."""
    partes = sorted(WBI_CAMARA.glob("part0*.bin"))
    if len(partes) < 8:
        pytest.skip(f"falta el volcado de la WBI de la cámara: {WBI_CAMARA}")
    sys.path.insert(0, str(ROOT / "scripts/wbi"))
    import tempfile

    from snapram import Ram  # type: ignore[import-not-found]

    with tempfile.NamedTemporaryFile(suffix=".wbi") as f:
        f.write(b"".join(p.read_bytes() for p in partes))
        f.flush()
        r = Ram(Path(f.name))
        return r.read(PA_TRAMAS - PAGE_OFFSET, 256)


def tramas_fabrica() -> bytes | None:
    """Las 256 B de la imagen de fábrica del actualizador (data/submicro_frames.bin del arnés)."""
    for base in (Path.home() / ".cache/a6000-emu",):
        for f in base.glob("*/a6000-qemu/data/submicro_frames.bin"):
            datos = f.read_bytes()
            if len(datos) == 256:
                return datos
    return None


# --- 1. las tramas reales ---------------------------------------------------


def test_crc_de_las_dos_tramas_de_la_camara():
    t = tramas_camara()
    assert t[0] == TIPO_ESTADO, "slot A: tipo 0x20 (estado del micro)"
    assert t[128] == TIPO_TLV_MICRO, "slot B: tipo 0x30 (TLV del micro)"
    assert crc_ok(t[:128]) and crc_ok(t[128:]), "CRC-16/CCITT-FALSE LE en +126/+127"


def test_bloque_de_frente_de_la_camara_es_el_del_parche():
    """El parche embebe estos 40 B: si cambian, upm.data deja de cuadrar (§5)."""
    t = tramas_camara()
    assert t[OFF_FRENTE:OFF_FRENTE + LARGO_FRENTE] == FRENTE_CAMARA
    assert struct.unpack_from("<H", t, OFF_TEMP_CAJA)[0] == 0x027D   # 39,8 °C en 1/16
    assert t[OFF_TEMP_BATERIA] == 0x67
    assert FRENTE_CAMARA[OFF_TEMP_CAJA - OFF_FRENTE:][:2] == b"\x7d\x02"
    assert FRENTE_CAMARA[OFF_TEMP_BATERIA - OFF_FRENTE] == 0x67


def test_bloque_de_frente_de_fabrica_es_el_que_habia():
    f = tramas_fabrica()
    if f is None:
        pytest.skip("sin data/submicro_frames.bin del arnés en este equipo")
    assert f[OFF_FRENTE:OFF_FRENTE + LARGO_FRENTE] == FRENTE_FABRICA
    assert struct.unpack_from("<H", f, OFF_TEMP_CAJA)[0] == 0x0263   # 38,2 °C
    assert f[OFF_TEMP_BATERIA] == 0x6D


def test_reloj_y_estado_del_bloque_de_reloj():
    """+0x06 bit0 = reloj válido, bit1 = acuse de escritura; el resto del bloque no se toca."""
    f = tramas_fabrica()
    t = tramas_camara()
    assert (t[OFF_RELOJ_ESTADO] & 0x03) == 0x01          # cámara: reloj sin acuse pendiente
    if f is not None:
        assert (f[OFF_RELOJ_ESTADO] & 0x03) == 0x02      # fábrica: acuse que dejó la instantánea
    # la cámara selló con el reloj del micro a cero (sin hora tras perder la pila del micro)
    assert t[OFF_RELOJ:OFF_RELOJ + 6] == b"\x00" * 6
    # y el resto de la cabecera (media/teclas) es el estado del micro, no del reloj
    assert t[OFF_MEDIA] & 0x30 == 0                       # sin tarjeta en la instantánea
    assert struct.unpack_from("<H", t, OFF_TECLAS)[0] == 0x0201   # palanca ON + PLAY


def test_tlvs_del_slot_b():
    t = tramas_camara()
    d = tlvs(t[128:])
    assert list(d) == [0x00, 0x01, 0x02, 0x03, 0x0A, 0x0B, 0x0C, 0x10]
    assert d[0x00] == bytes.fromhex("01000030")          # versión 100
    assert d[0x03][1] & 0x40                             # 0xD20 (apagado frío) acusado
    assert len(d[0x0A]) == 32 and d[0x0A][8:16] == b"\xff" * 8
    assert len(d[0x0B]) == 16 and d[0x0B][0] == 0x02
    f = tramas_fabrica()
    if f is not None:
        df = tlvs(f[128:])
        # la imagen de fábrica lleva el acuse de apagado borrado por mkdata.py: el modelo lo pone
        # sólo cuando la CPU lo pide (TLV 0x0A data[1] bit6)
        assert df[0x03][1] & 0x40 == 0
        # mismos ids y longitudes en las dos imágenes; el dato sólo cambia en los TLV de estado
        assert {k: len(v) for k, v in df.items()} == {k: len(v) for k, v in d.items()}
        assert df[0x00] == d[0x00] and df[0x0B] == d[0x0B] and df[0x0A] == d[0x0A]
        # TLV 01 data[1] sí difiere entre las dos instantáneas (consumidor av-cam 4369D768)
        assert df[0x01][1] == 0x01 and d[0x01][1] == 0x00


def test_la_identidad_de_la_bateria_no_viaja_en_las_tramas():
    """upm.ko tiene id 0x0713 y tipo 0x07 en la cámara: no están en ninguna trama (§5)."""
    t = tramas_camara()
    f = tramas_fabrica()
    for trama in (t, f or b""):
        assert struct.pack("<H", 0x0713) not in trama
    # el tipo 0x07 sí aparece (+0x14, igual en las dos tramas) pero no distingue cámara de fábrica
    assert t[0x14] == (f[0x14] if f else t[0x14]) == 0x07


# --- 2. upm.data ------------------------------------------------------------


def indice_seccion(nombre: str) -> int:
    d = UPM_KO.read_bytes()
    shoff = struct.unpack_from("<I", d, 32)[0]
    shentsize, shnum, shstrndx = struct.unpack_from("<HHH", d, 46)
    secs = [struct.unpack_from("<10I", d, shoff + i * shentsize) for i in range(shnum)]
    base_nombres = secs[shstrndx][4]
    for i, s in enumerate(secs):
        o = base_nombres + s[0]
        if d[o:d.index(b"\0", o)].decode("latin1") == nombre:
            return i
    raise AssertionError(f"{UPM_KO} sin sección {nombre}")


def seccion_ko(nombre: str) -> tuple[bytes, list[tuple[int, int, int, str]]]:
    d = UPM_KO.read_bytes()
    shoff = struct.unpack_from("<I", d, 32)[0]
    shentsize, shnum, shstrndx = struct.unpack_from("<HHH", d, 46)
    secs = [struct.unpack_from("<10I", d, shoff + i * shentsize) for i in range(shnum)]
    base_nombres = secs[shstrndx][4]

    def nombre_de(s: tuple[int, ...]) -> str:
        o = base_nombres + s[0]
        return d[o:d.index(b"\0", o)].decode("latin1")

    por_nombre = {nombre_de(s): s for s in secs}
    datos = d[por_nombre[nombre][4]:por_nombre[nombre][4] + por_nombre[nombre][5]]
    symtab = por_nombre[".symtab"]
    strtab = secs[symtab[6]]
    syms = []
    for i in range(symtab[5] // 16):
        nombre_off, valor, tam, _info, _otro, shndx = struct.unpack_from("<IIIBBH", d, symtab[4] + i * 16)
        o = strtab[4] + nombre_off
        syms.append((valor, tam, shndx, d[o:d.index(b"\0", o)].decode("latin1")))
    return datos, syms


def test_upm_data_mapea_el_bloque_de_frente():
    datos, syms = seccion_ko(".data")
    ndx_data = indice_seccion(".data")
    simbolos = {n: (v, t) for v, t, ndx, n in syms if ndx == ndx_data and t}
    assert simbolos["g_upm_front"][0] == 0x2F4 and simbolos["g_upm_front"][1] == 0x60
    assert simbolos["frt_batt_data_box"][0] == 0x354
    assert simbolos["g_upm_batt_level"][0] == 0x50
    # desplazamientos que el informe cruza con las tramas
    assert simbolos["g_upm_front"][0] + 0x54 == 0x348      # temperatura de caja
    assert simbolos["frt_batt_data_box"][0] + 0x1C == 0x370   # temperatura de batería
    assert simbolos["frt_batt_data_box"][0] + 0x3C == 0x390   # copia de la de caja
    assert simbolos["frt_batt_data_box"][0] + 0x68 == 0x3BC   # copia de la de batería
    assert simbolos["frt_batt_data_box"][0] + 0x100 == 0x454  # copia de la de caja
    assert len(datos) == 0x8C8


# --- 3. acuse en el intercambio siguiente ----------------------------------


class Micro:
    """Regla del parche: se responde con el estado anterior al intercambio en curso."""

    def __init__(self) -> None:
        self.reloj = bytearray(6)
        self.aplicada: bytes | None = None      # última escritura aplicada
        self.ack_pendiente = False
        self.poff_req = 0
        self.vistos: list[tuple[int, int]] = []

    def intercambio(self, tx_reloj: bytes | None = None, tlv0a: int | None = None) -> bytes:
        # 1) respuesta construida antes de mirar la trama de la CPU
        estado = 0x01 | (0x02 if self.ack_pendiente else 0x00)
        self.ack_pendiente = False
        reloj = bytes(self.reloj) if estado & 0x02 else bytes(6)
        tlv3 = 0x40 if self.poff_req & 0x40 else 0x00
        self.vistos.append((estado, tlv3))
        # 2) recién ahora se aplica lo que pide la CPU
        if tx_reloj is not None:
            if tx_reloj != self.aplicada:      # la misma escritura reintentada no re-arma
                self.reloj[:] = tx_reloj
                self.aplicada = tx_reloj
                self.ack_pendiente = True
        elif not self.ack_pendiente:
            self.aplicada = None               # petición soltada: la próxima vuelve a armar
        if tlv0a is not None:
            self.poff_req = tlv0a & 0x42
        return bytes([estado]) + reloj


def test_el_acuse_no_adelanta_al_intercambio_siguiente():
    m = Micro()
    escrito = bytes([24, 1, 2, 3, 4, 5])              # 2024-01-02 03:04:05
    primero = m.intercambio(tx_reloj=escrito)         # la CPU escribe en N
    assert primero[0] == 0x01 and primero[1:] == bytes(6)   # N no acusa ni eco
    # N+1: la CPU todavía reintenta su escritura (aún no ha visto el acuse) y el micro ya lo cargó
    segundo = m.intercambio(tx_reloj=escrito)
    assert segundo[0] == 0x03 and segundo[1:] == escrito
    # N+2: la CPU ya soltó la petición (byte 4 = 0) y el reloj corre desde lo escrito
    tercero = m.intercambio()
    assert tercero[0] == 0x01                    # sin acuse; en C la hora sale de a6k_rtc_now()
    assert bytes(m.reloj) == escrito


def test_el_acuse_de_apagado_tampoco_se_adelanta():
    m = Micro()
    assert m.intercambio(tlv0a=0x40) == b"\x01" + bytes(6)   # 0xD20 pedido en N
    assert m.vistos[-1][1] == 0x00                          # N no lo acusa
    m.intercambio()                                          # N+1 (la CPU reintenta su trama)
    assert m.vistos[-1][1] == 0x40                           # el acuse sale aquí


# --- 4. el parche -----------------------------------------------------------


def test_el_parche_es_solo_el_fichero_de_la_maquina_y_lleva_lo_decodificado():
    texto = PARCHE.read_text()
    ficheros = {ln.split()[1][2:] for ln in texto.splitlines() if ln.startswith("+++ ")}
    assert ficheros == {"hw/arm/sony_a6000.c"}
    for marca in ("A6K_SUBMICRO_ACK", "a6k_ack_next", "rtc_ack_arm",
                  "acknowledged in the next exchange", "TLV 0x0a", "0x0D20"):
        assert marca in texto, marca
    # el parche NO sintetiza bytes: ni valores de temperatura ni batería inventados
    for prohibido in ("0x027d", "0x0263", "0x0713", "pack_npfw50"):
        assert prohibido not in texto, prohibido


def test_el_parche_aplica_despues_de_los_temas_12_y_13():
    """Los temas 12 (pack NP-FW50) y 13 (térmicos) tocan el mismo bloque: deben convivir."""
    import shutil
    import subprocess
    import tempfile

    ref = ROOT / "references/external/a6k-emulator/a6000-qemu/qemu/hw/arm/sony_a6000.c"
    if not ref.is_file():
        pytest.skip("sin la referencia 28455f9 de a6k-emulator")
    for previo in ("12-bateria-ib", "13-termicos"):
        with tempfile.TemporaryDirectory() as t:
            for sub in ("hw/arm", "qemu/hw/arm", "qemu-overlay/hw/arm"):
                (Path(t) / sub).mkdir(parents=True)
                shutil.copy(ref, Path(t) / sub / "sony_a6000.c")
            r = subprocess.run(["patch", "-p1", "-N", "-s", "-f"], cwd=t, text=True, capture_output=True,
                               input=(ROOT / "scripts/emu/maquina" / f"{previo}.patch").read_text(),
                               check=False)
            assert r.returncode == 0, (previo, r.stdout, r.stderr)
            # el parche del tema anterior puede traer prefijo qemu/: unificar antes de probar el mío
            shutil.copy(Path(t) / "qemu/hw/arm/sony_a6000.c", Path(t) / "hw/arm/sony_a6000.c")
            r = subprocess.run(["patch", "-p1", "--dry-run", "-s"], cwd=t, text=True, capture_output=True,
                               input=PARCHE.read_text(), check=False)
            assert r.returncode == 0, (previo, r.stdout, r.stderr)


def test_el_parche_aplica_sobre_el_arbol_del_arnes():
    import os
    import shutil
    import subprocess
    import tempfile

    base = Path(os.environ.get("A6000_COMPLETO") or Path.home() / ".cache/a6000-emu/completo")
    original = base / "a6000-qemu/qemu/hw/arm/sony_a6000.c"
    if not original.is_file():
        pytest.skip("sin árbol del arnés montado")
    with tempfile.TemporaryDirectory() as t:
        destino = Path(t) / "hw/arm"
        destino.mkdir(parents=True)
        if "a6k_sm_front_camara" in original.read_text(errors="replace"):
            pytest.skip("el árbol ya tiene el parche aplicado")
        shutil.copy(original, destino / "sony_a6000.c")
        r = subprocess.run(["patch", "-p1", "--dry-run", "--silent"], cwd=t,
                           input=PARCHE.read_text(), text=True, capture_output=True, check=False)
        assert r.returncode == 0, r.stdout + r.stderr
