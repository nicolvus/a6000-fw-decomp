"""De-squeeze en cámara: `desqueeze` (binario ARM real bajo qemu-arm) + validador + lote de SD.

Qué fija cada prueba, contra un MP4 1920×1080 de verdad (`x264` + `aac`, dos variantes):

1. `test_inserta_pasp_y_ffprobe_lo_ve`: con `moov` al final (caso Sony) el `pasp` entra en el
   `VisualSampleEntry` de vídeo, el fichero crece exactamente 16 B y `ffprobe` pasa de
   SAR 1:1 / DAR 16:9 a **27:32 / 3:2**.
2. `test_moov_antes_de_mdat_desplaza_los_chunks`: con `-movflags +faststart` el `mdat` se
   desplaza 16 B y **todos** los chunk offsets se corrigen: mismos valores +16.
3. `test_frames_y_samples_identicos`: md5 de los fotogramas decodificados, md5 del audio y el
   hash de datos de cada paquete no cambian (no hay recodificación ni reordenación), y los
   samples caen en los mismos bytes que en el original (`valida_pasp --antes`).
4. `test_idempotente`: la segunda pasada no escribe ni un byte y no duplica el `pasp`.
5. `test_restaurar_deja_el_fichero_como_estaba`: `-r` devuelve el fichero byte a byte.
6. `test_el_validador_no_es_un_sello_de_goma`: con `hSpacing` cambiado a mano, el validador falla.
7. `test_co64_y_moov_antes_de_mdat`: MP4 sintético con `co64` (sin ffmpeg): se desplazan los
   offsets de 64 bits y las muestras siguen siendo las mismas.
8. `test_lanzador_de_sd`: `LUT/desqueeze.sh` recorre `DCIM`, no toca lo que no es MP4, se puede
   repetir y `-r` lo deshace.

Sin zig, qemu-arm, ffmpeg o ffprobe, el módulo entero se omite con ese motivo.
"""
from __future__ import annotations

import hashlib
import os
import shutil
import struct
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts/video")]
import desqueeze as D
import valida_pasp as V

SCRIPT = ROOT / "scripts/video/userland/desqueeze.sh"
FALTAN = [n for n, hay in (("zig/qemu-arm", D.disponible()), ("ffmpeg", bool(shutil.which("ffmpeg"))),
                           ("ffprobe", bool(shutil.which("ffprobe")))) if not hay]
pytestmark = pytest.mark.skipif(bool(FALTAN), reason=f"falta {' y '.join(FALTAN)}")


# ------------------------------------------------------------------ utilidades

def _ff(argumentos: list, **kw) -> subprocess.CompletedProcess:
    return subprocess.run(["ffmpeg", "-v", "error", "-nostdin", *map(str, argumentos)],
                          capture_output=True, text=True, check=True, **kw)


def _probe(archivo: Path, campo: str) -> str:
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                        f"stream={campo}", "-of", "default=nw=1:nk=1", str(archivo)],
                       capture_output=True, text=True, check=True)
    return r.stdout.strip()


def _md5(archivo: Path, mapa: str) -> str:
    return _ff(["-i", archivo, "-map", mapa, "-f", "md5", "-"]).stdout.strip()


def _paquetes(archivo: Path) -> str:
    """Hash de los datos de cada paquete de vídeo, en orden: si cambia un byte, cambia esto."""
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v", "-show_entries", "packet=data_hash",
                        "-show_data_hash", "md5", "-of", "csv=p=0", str(archivo)],
                       capture_output=True, text=True, check=True)
    return r.stdout


def _nivel0(archivo: Path) -> list[bytes]:
    datos = archivo.read_bytes()
    return [c.tipo for c in V.cajas(datos, 0, len(datos))]


def _pasp(archivo: Path) -> list[tuple[int, int, int]]:
    """(offset absoluto, hSpacing, vSpacing) de cada pasp del track de vídeo."""
    datos = archivo.read_bytes()
    raiz = list(V.cajas(datos, 0, len(datos)))
    for c in raiz:
        if c.tipo != b"moov":
            continue
        for t in V.hijos(datos, c):
            if t.tipo != b"trak":
                continue
            clase, stbl = V.pista(datos, t)
            if clase != "vide" or stbl is None:
                continue
            entrada = next(iter(V.hijos(datos, V.busca(datos, stbl, b"stsd"))))
            return [(p.off, V.entero(datos, p.off + 8), V.entero(datos, p.off + 12))
                    for p in V.hijos(datos, entrada) if p.tipo == b"pasp"]
    return []


def _chunks(archivo: Path) -> list[int]:
    """Chunk offsets del track de vídeo, en orden (stco o co64)."""
    datos = archivo.read_bytes()
    raiz = list(V.cajas(datos, 0, len(datos)))
    for c in raiz:
        if c.tipo != b"moov":
            continue
        for t in V.hijos(datos, c):
            if t.tipo != b"trak":
                continue
            clase, stbl = V.pista(datos, t)
            if clase != "vide" or stbl is None:
                continue
            tabla = V.busca(datos, stbl, b"co64") or V.busca(datos, stbl, b"stco")
            ancho = 8 if tabla.tipo == b"co64" else 4
            p = tabla.off + tabla.cab + 8
            return [V.entero(datos, p + ancho * i, ancho) for i in range(V.entero(datos, tabla.off + tabla.cab + 4))]
    return []


def _sha(archivo: Path) -> str:
    return hashlib.sha256(archivo.read_bytes()).hexdigest()


def _sin_pasp(origen: Path, destino: Path, binario: Path) -> Path:
    """Copia el clip y le quita el pasp que trae x264 (1:1), para probar la inserción."""
    shutil.copyfile(origen, destino)
    r = D.ejecuta(destino, restaurar=True, binario=binario)
    assert r.returncode == 0, r.stderr
    assert not _pasp(destino)
    return destino


# ------------------------------------------------------------------ fixtures

@pytest.fixture(scope="session")
def binario() -> Path:
    return D.compila()


@pytest.fixture(scope="session")
def piezas(tmp_path_factory) -> dict[str, Path]:
    """MP4 1920×1080 de 1 s con audio: `moov` al final y la misma cosa con `+faststart`."""
    d = tmp_path_factory.mktemp("desqueeze")
    base = d / "base.mp4"
    _ff(["-y", "-f", "lavfi", "-i", "testsrc2=size=1920x1080:rate=25",
         "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000", "-t", "1",
         "-c:v", "libx264", "-preset", "ultrafast", "-crf", "30", "-pix_fmt", "yuv420p",
         "-c:a", "aac", "-b:a", "64k", "-shortest", base])
    fs = d / "faststart.mp4"
    _ff(["-y", "-i", base, "-c", "copy", "-movflags", "+faststart", fs])
    return {"base": base, "faststart": fs}


# ------------------------------------------------------------------ 1-2. el box y los offsets

def test_inserta_pasp_y_ffprobe_lo_ve(piezas, tmp_path, binario):
    """`moov` al final: entra el `pasp`, el fichero crece 16 B y ffprobe declara 3:2."""
    f = tmp_path / "a.mp4"
    _sin_pasp(piezas["base"], f, binario)
    assert _nivel0(f).index(b"moov") > _nivel0(f).index(b"mdat")      # el orden de la cámara
    assert (_probe(f, "sample_aspect_ratio"), _probe(f, "display_aspect_ratio")) == ("1:1", "16:9")
    antes = f.stat().st_size
    r = D.ejecuta(f, binario=binario)
    assert r.returncode == 0, r.stderr
    assert f.stat().st_size == antes + 16
    assert (_probe(f, "sample_aspect_ratio"), _probe(f, "display_aspect_ratio")) == ("27:32", "3:2")
    problemas, resumen = V.valida(f, (27, 32), None)
    assert not problemas, (problemas, resumen)


def test_moov_antes_de_mdat_desplaza_los_chunks(piezas, tmp_path, binario):
    """`+faststart`: el `mdat` se mueve 16 B y los chunk offsets se corrigen (todos +16)."""
    f = tmp_path / "fs.mp4"
    _sin_pasp(piezas["faststart"], f, binario)
    assert _nivel0(f).index(b"moov") < _nivel0(f).index(b"mdat")
    antes = _chunks(f)
    mdat_antes = next((c.off, c.tam) for c in V.cajas(f.read_bytes(), 0, f.stat().st_size) if c.tipo == b"mdat")
    r = D.ejecuta(f, binario=binario)
    assert r.returncode == 0, r.stderr
    assert _chunks(f) == [o + 16 for o in antes]
    datos = f.read_bytes()
    mdat_despues = next((c.off, c.tam) for c in V.cajas(datos, 0, len(datos)) if c.tipo == b"mdat")
    assert mdat_despues == (mdat_antes[0] + 16, mdat_antes[1]) and mdat_despues[1] == mdat_antes[1]
    problemas, resumen = V.valida(f, (27, 32), piezas["faststart"])
    assert not problemas, (problemas, resumen)


# ------------------------------------------------------------------ 3. ni un byte de vídeo tocado

@pytest.mark.parametrize("cual", ["base", "faststart"])
def test_frames_y_samples_identicos(piezas, tmp_path, binario, cual):
    """Los fotogramas decodificados, el audio y los paquetes son los mismos; los samples, byte a byte."""
    f = tmp_path / f"{cual}.mp4"
    original = piezas[cual]
    _sin_pasp(original, f, binario)                   # deja el fichero sin pasp (y desplaza si toca)
    video, audio, paquetes = _md5(f, "0:v"), _md5(f, "0:a"), _paquetes(f)
    r = D.ejecuta(f, binario=binario)
    assert r.returncode == 0, r.stderr
    assert _md5(f, "0:v") == video
    assert _md5(f, "0:a") == audio
    assert _paquetes(f) == paquetes
    problemas, resumen = V.valida(f, (27, 32), original)
    assert not problemas, (problemas, resumen)
    assert any("byte a byte" in linea for linea in resumen), resumen


# ------------------------------------------------------------------ 4-5. idempotencia y restauración

def test_idempotente(piezas, tmp_path, binario):
    """La segunda pasada no escribe nada y no duplica el `pasp`."""
    f = tmp_path / "i.mp4"
    _sin_pasp(piezas["base"], f, binario)
    assert D.ejecuta(f, binario=binario).returncode == 0
    h = _sha(f)
    r = D.ejecuta(f, binario=binario)
    assert r.returncode == 0 and "ya" in r.stdout, r.stdout
    assert _sha(f) == h
    assert len(_pasp(f)) == 1


def test_restaurar_deja_el_fichero_como_estaba(piezas, tmp_path, binario):
    """`-r` quita el `pasp` y devuelve el MP4 byte a byte (también con el `mdat` desplazado)."""
    f = tmp_path / "r.mp4"
    _sin_pasp(piezas["faststart"], f, binario)
    h, tam = _sha(f), f.stat().st_size
    assert D.ejecuta(f, binario=binario).returncode == 0
    assert _sha(f) != h and f.stat().st_size == tam + 16
    r = D.ejecuta(f, restaurar=True, binario=binario)
    assert r.returncode == 0, r.stderr
    assert _sha(f) == h and f.stat().st_size == tam
    problemas, _ = V.valida(f, None, None)            # sin pasp y estructura sana
    assert not problemas, problemas


# ------------------------------------------------------------------ 6. el validador no es un sello

def test_el_validador_no_es_un_sello_de_goma(piezas, tmp_path, binario):
    """Con `hSpacing` cambiado a mano el validador falla: mira el valor, no solo que exista."""
    f = tmp_path / "m.mp4"
    shutil.copyfile(piezas["base"], f)
    assert D.ejecuta(f, binario=binario).returncode == 0
    off, _, _ = _pasp(f)[0]
    datos = bytearray(f.read_bytes())
    datos[off + 8:off + 12] = struct.pack(">I", 28)
    f.write_bytes(bytes(datos))
    problemas, _ = V.valida(f, (27, 32), None)
    assert any("28:32" in p for p in problemas), problemas


# ------------------------------------------------------------------ 7. co64

def _caja(tipo: bytes, carga: bytes, largo: bool = False) -> bytes:
    if largo:
        return struct.pack(">I4sQ", 1, tipo, 16 + len(carga)) + carga
    return struct.pack(">I4s", 8 + len(carga), tipo) + carga


def _mp4_sintetico(ruta: Path, largo: bool = False) -> int:
    """MP4 mínimo: `moov` (avc1 sin pasp + co64) antes de `mdat`. `largo`: moov y trak con largesize."""
    ftyp = _caja(b"ftyp", b"isom" + struct.pack(">I", 512) + b"isomiso2avc1mp41")

    def moov(chunk: int) -> bytes:
        hdlr = _caja(b"hdlr", b"\0\0\0\0" + b"\0\0\0\0" + b"vide" + b"\0" * 12 + b"Video\0")
        # VisualSampleEntry real (1920×1080 a +24/+26) para que el validador pueda dar el DAR
        visual = bytearray(78)
        visual[24:26], visual[26:28] = struct.pack(">H", 1920), struct.pack(">H", 1080)
        stsd = _caja(b"stsd", b"\0\0\0\0" + struct.pack(">I", 1) + _caja(b"avc1", bytes(visual)))
        stsz = _caja(b"stsz", b"\0\0\0\0" + struct.pack(">III", 0, 2, 40) + struct.pack(">I", 60))
        stsc = _caja(b"stsc", b"\0\0\0\0" + struct.pack(">I", 1) + struct.pack(">III", 1, 2, 1))
        co64 = _caja(b"co64", b"\0\0\0\0" + struct.pack(">I", 1) + struct.pack(">Q", chunk))
        cuerpo = _caja(b"mdia", hdlr + _caja(b"minf", _caja(b"stbl", stsd + stsz + stsc + co64)))
        return _caja(b"moov", _caja(b"trak", cuerpo, largo), largo)

    m = moov(0)
    chunk = len(ftyp) + len(m) + 8                     # payload del mdat
    m = moov(chunk)
    assert chunk == len(ftyp) + len(m) + 8
    ruta.write_bytes(ftyp + m + _caja(b"mdat", bytes(range(100))))
    return chunk


@pytest.mark.parametrize("largo", [False, True])
def test_co64_y_moov_antes_de_mdat(tmp_path, binario, largo):
    """`co64` de 64 bits (y cajas con `largesize`, tamaño 64-bit): se desplazan los valores y las muestras
    siguen donde estaban."""
    f = tmp_path / "co64.mp4"
    chunk = _mp4_sintetico(f, largo=largo)
    assert _chunks(f) == [chunk]
    datos = f.read_bytes()
    moov_antes = next(c for c in V.cajas(datos, 0, len(datos)) if c.tipo == b"moov")
    if largo:
        assert datos[moov_antes.off:moov_antes.off + 4] == b"\0\0\0\1" and moov_antes.cab == 16
    muestras = datos[chunk:chunk + 100]
    r = D.ejecuta(f, binario=binario)
    assert r.returncode == 0, r.stderr
    assert _chunks(f) == [chunk + 16]
    datos = f.read_bytes()
    moov_despues = next(c for c in V.cajas(datos, 0, len(datos)) if c.tipo == b"moov")
    assert moov_despues.tam == moov_antes.tam + 16 and moov_despues.cab == moov_antes.cab
    datos = f.read_bytes()
    assert datos[chunk + 16:chunk + 116] == muestras
    problemas, resumen = V.valida(f, (27, 32), None)
    assert not problemas, (problemas, resumen)


# ------------------------------------------------------------------ 8. el lote de la SD

def test_lanzador_de_sd(piezas, tmp_path, binario):
    """`desqueeze.sh`: todos los MP4 de DCIM, nada más, repetible y con `-r`."""
    sd = tmp_path / "sd"
    (sd / "LUT").mkdir(parents=True)
    (sd / "DCIM/100MSDCF").mkdir(parents=True)
    uno = sd / "DCIM/100MSDCF/C0001.MP4"
    otro = sd / "DCIM/100MSDCF/C0002.MP4"
    hecho = sd / "DCIM/100MSDCF/C0003.MP4"
    shutil.copyfile(piezas["base"], uno)
    shutil.copyfile(piezas["faststart"], otro)
    shutil.copyfile(piezas["base"], hecho)
    assert D.ejecuta(hecho, binario=binario).returncode == 0
    nota = sd / "DCIM/100MSDCF/nota.txt"
    nota.write_text("no soy un vídeo\n")
    envoltorio = tmp_path / "desqueeze"
    envoltorio.write_text(f'#!/bin/sh\nexec qemu-arm "{binario}" "$@"\n')
    envoltorio.chmod(0o755)
    env = os.environ | {"DESQ_SD": str(sd), "DESQ_BIN": str(envoltorio), "DESQ_LOG": str(tmp_path / "log")}

    def lanza(*args: str) -> subprocess.CompletedProcess:
        return subprocess.run(["sh", str(SCRIPT), *args], env=env, capture_output=True, text=True, check=False)

    r = lanza()
    assert r.returncode == 0, r.stderr
    assert "3 clips, 0 fallos" in r.stdout, r.stdout
    assert nota.read_text() == "no soy un vídeo\n"
    for archivo in (uno, otro, hecho):
        problemas, resumen = V.valida(archivo, (27, 32), None)
        assert not problemas, (archivo, problemas, resumen)
        assert (_probe(archivo, "sample_aspect_ratio"), _probe(archivo, "display_aspect_ratio")) == ("27:32", "3:2")
    huellas = [_sha(p) for p in (uno, otro, hecho)]
    assert lanza().returncode == 0
    assert [_sha(p) for p in (uno, otro, hecho)] == huellas          # segunda pasada: nada que hacer
    assert lanza("-r").returncode == 0
    for archivo in (uno, otro, hecho):
        assert not V.valida(archivo, None, None)[0]
        assert (_probe(archivo, "sample_aspect_ratio"), _probe(archivo, "display_aspect_ratio")) == ("1:1", "16:9")


def test_lanzador_con_ficheros_sueltos(piezas, tmp_path, binario):
    """`desqueeze.sh ARCHIVO…` (lo que usa el vigilante): solo esos, y `-r` con fichero lo deshace."""
    sd = tmp_path / "sd1"
    (sd / "LUT").mkdir(parents=True)
    (sd / "DCIM/100MSDCF").mkdir(parents=True)
    elegido = sd / "DCIM/100MSDCF/C0009.MP4"
    otro = sd / "DCIM/100MSDCF/C0010.MP4"
    shutil.copyfile(piezas["base"], elegido)
    shutil.copyfile(piezas["base"], otro)
    envoltorio = tmp_path / "desqueeze"
    envoltorio.write_text(f'#!/bin/sh\nexec qemu-arm "{binario}" "$@"\n')
    envoltorio.chmod(0o755)
    env = os.environ | {"DESQ_SD": str(sd), "DESQ_BIN": str(envoltorio), "DESQ_LOG": str(tmp_path / "log")}

    def lanza(*args: str) -> subprocess.CompletedProcess:
        return subprocess.run(["sh", str(SCRIPT), *args], env=env, capture_output=True, text=True, check=False)

    r = lanza(str(elegido))
    assert r.returncode == 0, r.stderr
    assert "1 clips, 0 fallos" in r.stdout, r.stdout
    assert (_probe(elegido, "sample_aspect_ratio"), _probe(elegido, "display_aspect_ratio")) == ("27:32", "3:2")
    assert (_probe(otro, "sample_aspect_ratio"), _probe(otro, "display_aspect_ratio")) == ("1:1", "16:9")
    assert lanza("-r", str(elegido)).returncode == 0
    assert (_probe(elegido, "sample_aspect_ratio"), _probe(elegido, "display_aspect_ratio")) == ("1:1", "16:9")
