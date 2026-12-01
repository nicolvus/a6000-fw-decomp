"""Tema 17 (EMU-WBI-100) — periféricos de entrada y sensores.

Fija con bytes lo que el informe `reports/emu-wbi-100/tema-17-sensores.md` afirma,
para que no se pueda tocar sin que salte:

* las tablas de nombres de factor de `libObj.so` (`OFF_BY_*`, 36 entradas, dos copias),
  y que **ningún** factor menciona acelerómetro, magnetómetro, brújula, NFC ni HDMI;
* la contradicción abierta del espacio de ids: `upm.ko` compara `0x27` (BIS) y acepta
  `{8,9}` como APO, mientras la columna «code» de la tabla de `libObj` dice BIS `0x28`,
  UPDATE `0x08`, APO1 `0x09`;
* los ids de *caution* de los periféricos en `Caution.odex` (objetivo, tarjeta,
  temperaturas);
* que la cámara registra esos periféricos en su boottime y cuáles son sus módulos;
* que `cec.ko` tiene el camino de Standby («power off» de la TV);
* que el emulador modela SD/objetivo/HDMI/CEC/NFC y **no** tiene bus I2C (acelerómetro,
  magnetómetro y brújula no pueden existir), y que el modelo CEC sin parche nunca
  emite Standby: eso es lo que añade `scripts/emu/maquina/117-cec-standby.patch`;
* que ese parche aplica limpio sobre `28455f9` + los parches existentes.

Todo lo que depende de artefactos no versionados (firmware extraído, `references/external`)
se salta si falta; el arranque real es opt-in con `A6000_EMU_17=1`.
"""
from __future__ import annotations

import os
import re
import shutil
import struct
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PARCHE = ROOT / "scripts/emu/maquina/117-cec-standby.patch"
LIBOBJ = ROOT / "analysis/camera-extract/usr/lib/libObj.so"
VIEW = ROOT / "analysis/camera-extract/usr/lib/viewUnified2.so"
ODEX = ROOT / "analysis/camera-extract/android/framework/com.sony.scalar.sysutil.didep.Caution.odex"
UPM = ROOT / "analysis/camera-extract/usr/kmod/upm.ko"
CEC = ROOT / "analysis/camera-extract/usr/kmod/cec.ko"
MODULOS = ROOT / "reports/evidence/film-pb1-sector31-camara-20261126/A-frio/modules.txt"
BT419 = ROOT / "analysis/camera-dumps/20261130-419-reflash/lectura/0001-203730/bt.txt"
REF = ROOT / "references/external/a6k-emulator/a6000-qemu"

# Nombre -> código de la columna «code» de la tabla de libObj.so (.data.rel.ro).
# Lo comprueba `test_tabla_factores_libobj`; aquí solo se usan los que cita el informe.
CEC_STB_CODE = 0x1D
LENS_ERR_CODE = 0x0C
MECH_ERR_CODE = 0x16
KEY_CODE = 0x0B
MEDIA_THERMAL_CODE = 0x1E


# --- utilidades mínimas de ELF/DEX, sin dependencias --------------------------

def _secciones(d: bytes) -> dict[str, tuple[int, ...]]:
    shoff = struct.unpack_from("<I", d, 0x20)[0]
    ent, num, strx = struct.unpack_from("<HHH", d, 0x2E)
    secs = [struct.unpack_from("<10I", d, shoff + i * ent) for i in range(num)]
    base = secs[strx][4]

    def nm(s: tuple[int, ...]) -> str:
        fin = d.index(b"\0", base + s[0])
        return d[base + s[0]:fin].decode()

    return {nm(s): s for s in secs}


def _tabla_factores(d: bytes) -> list[tuple[int, list[tuple[int, str, int]]]]:
    """Las tablas {seq, puntero a nombre, code} de libObj.so (dos copias)."""
    salida: list[tuple[int, list[tuple[int, str, int]]]] = []
    for base in range(0, len(d) - 12 * 36, 4):
        if struct.unpack_from("<I", d, base)[0] != 0:
            continue
        p = struct.unpack_from("<I", d, base + 4)[0]
        if not 0 < p < len(d) or not d.startswith(b"OFF_BY_UNKNOWN\0", p):
            continue
        if struct.unpack_from("<I", d, base + 12)[0] != 1:
            continue
        filas: list[tuple[int, str, int]] = []
        for i in range(36):
            idx, namep, code = struct.unpack_from("<III", d, base + 12 * i)
            fin = d.index(b"\0", namep)
            filas.append((idx, d[namep:fin].decode(), code))
        if [f[0] for f in filas] == list(range(36)):
            salida.append((base, filas))
    return salida


def _simbolos(d: bytes) -> dict[int, str]:
    by = _secciones(d)
    s = by[".symtab"]
    strtab = by[".strtab"][4]
    out: dict[int, str] = {}
    for i in range(s[5] // 16):
        n, v, _sz, _info, _oth, _shndx = struct.unpack_from("<IIIBBH", d, s[4] + i * 16)
        fin = d.index(b"\0", strtab + n)
        nombre = d[strtab + n:fin].decode(errors="replace")
        if nombre:
            out.setdefault(v, nombre)
    return out


def _palabra(d: bytes, va: int) -> int:
    """Palabra de 32 bits del .text en la VA dada (el .ko no está reubicado aún)."""
    off = _secciones(d)[".text"][4]
    return struct.unpack_from("<I", d, off + va)[0]


class _Dex:
    """Solo lo necesario para leer los valores estáticos de una clase (enum de cautions)."""

    def __init__(self, path: Path) -> None:
        self.d = path.read_bytes()
        self.base = struct.unpack_from("<I", self.d, 8)[0] if self.d[:3] == b"dey" else 0
        b = self.base
        assert self.d[b:b + 4] == b"dex\n"
        self.strings = struct.unpack_from("<II", self.d, b + 56)
        self.types = struct.unpack_from("<II", self.d, b + 64)
        self.fields = struct.unpack_from("<II", self.d, b + 80)
        self.classes = struct.unpack_from("<II", self.d, b + 96)

    def uleb(self, off: int) -> tuple[int, int]:
        r = sh = 0
        while True:
            x = self.d[self.base + off]
            off += 1
            r |= (x & 0x7F) << sh
            sh += 7
            if not x & 0x80:
                return r, off

    def string(self, i: int) -> str:
        o = self.base + struct.unpack_from("<I", self.d, self.base + self.strings[1] + 4 * i)[0]
        _, o = self.uleb(o - self.base)
        o += self.base
        return self.d[o:self.d.index(b"\0", o)].decode("utf-8", "replace")

    def type_name(self, i: int) -> str:
        return self.string(struct.unpack_from("<I", self.d, self.base + self.types[1] + 4 * i)[0])

    def field(self, i: int) -> tuple[str, str, str]:
        c, t, n = struct.unpack_from("<HHI", self.d, self.base + self.fields[1] + 8 * i)
        return self.type_name(c), self.type_name(t), self.string(n)

    def clase(self, sufijo: str):
        for i in range(self.classes[0]):
            cd = struct.unpack_from("<8I", self.d, self.base + self.classes[1] + 32 * i)
            if self.type_name(cd[0]).endswith(sufijo):
                return cd
        return None

    def campos_estaticos(self, cd) -> list[tuple[str, object]]:
        o = cd[6]
        n_est, o = self.uleb(o)
        _, o = self.uleb(o)
        _, o = self.uleb(o)
        _, o = self.uleb(o)
        campos: list[tuple[str, object]] = []
        idx = 0
        for _ in range(n_est):
            dif, o = self.uleb(o)
            _, o = self.uleb(o)
            idx += dif
            campos.append((self.field(idx)[2], None))
        # valores estáticos, en el mismo orden
        o = cd[7]
        n_val, o = self.uleb(o)
        vals: list[object] = []
        for _ in range(n_val):
            b = self.d[self.base + o]
            tipo, arg = b & 0x1F, b >> 5
            if tipo in (2, 3, 4, 6):
                raw = self.d[self.base + o + 1:self.base + o + 2 + arg]
                vals.append(int.from_bytes(raw, "little", signed=tipo in (2, 4, 6)))
                o += 2 + arg
            else:                                   # cadena, tipo, campo, método, enum…
                vals.append(None)
                o += (0 if tipo == 0x1E else 1 + arg)
        return [(campos[i][0], vals[i]) for i in range(min(len(campos), len(vals)))]


# --- 1. tabla de factores de libObj.so (bytes) --------------------------------

@pytest.mark.skipif(not LIBOBJ.exists(), reason="falta el firmware extraído (analysis/camera-extract)")
def test_tabla_factores_libobj() -> None:
    d = LIBOBJ.read_bytes()
    tablas = _tabla_factores(d)
    assert [hex(b) for b, _ in tablas] == ["0xfcc1a4", "0xfcc354"]
    filas = tablas[0][1]
    assert len(filas) == 36
    assert filas[0] == (0, "OFF_BY_UNKNOWN", 0x06)
    codigos = {n: c for _, n, c in filas}
    assert codigos["OFF_BY_CEC_STB"] == CEC_STB_CODE
    assert codigos["OFF_BY_LENS_ERR"] == LENS_ERR_CODE
    assert codigos["OFF_BY_MECH_ERR"] == MECH_ERR_CODE
    assert codigos["OFF_BY_KEY"] == KEY_CODE
    assert codigos["OFF_BY_MEDIA_THERMAL"] == MEDIA_THERMAL_CODE
    # ningún factor de apagado nace en el acelerómetro, el magnetómetro, la brújula,
    # el NFC ni el HDMI como tal (solo el standby de CEC)
    assert not [n for n in codigos if re.search(r"ACC|MAG|COMPASS|GYRO|NFC|HDMI", n)]
    # las dos copias dicen lo mismo salvo el último code de la segunda, que el
    # enlazador dejó a 0 (DVMODE_CHANGE: 5 en la primera, 0 en la segunda)
    assert tablas[0][1][:-1] == tablas[1][1][:-1]
    assert tablas[0][1][-1][2] in (0x05, 0x00) and tablas[1][1][-1][2] == 0x00


@pytest.mark.skipif(not LIBOBJ.exists(), reason="falta el firmware extraído")
def test_factores_visibles_en_el_arnes() -> None:
    """La UI y el gestor de energía de medios también nombran LENS/MECH/CEC: existen de verdad."""
    v = VIEW.read_bytes()
    for nombre in (b"OFF_BY_KEY\0", b"OFF_BY_LANC\0", b"OFF_BY_APO1\0", b"OFF_BY_APO2\0",
                   b"OFF_BY_CEC_STB\0", b"OFF_BY_UM\0"):
        assert nombre in v
    assert b"[ViewRootPowerSw] ActionRequestCECPowerOff Entered\0" in v
    d = LIBOBJ.read_bytes()
    assert b"[CAMUSER]: m_LensErrInh:%d\0" in d
    assert b"m_coldOffFact" in d                    # InfraMediaPwrMgrPmIf: lo imprime por nombre


# --- 2. la contradicción del espacio de ids (bytes + doc) --------------------

@pytest.mark.skipif(not UPM.exists(), reason="falta el firmware extraído")
def test_contradiccion_espacio_de_ids() -> None:
    """`upm.ko` usa 0x27=BIS y APO={8,9}; la tabla de libObj dice BIS=0x28, UPDATE=0x08.

    El informe deja esto abierto: mientras no se lea el enum del volcado de IDA
    (`re/ida/libObj.so.c`, fuera del repo) o se mida en cámara, **no** se puede poner
    nombre al 0x13 ni al 0x1d del boottime de CAM-418.
    """
    d = UPM.read_bytes()
    assert _palabra(d, 0xF3EC) == 0xE2400008   # is_APO_off_factor: sub r0, r0, #8
    assert _palabra(d, 0xF3F0) == 0xE3500001   # cmp r0, #1     -> APO = {8, 9}
    assert _palabra(d, 0xEFF0) == 0xE3530027   # handler_active: cmp r3, #0x27 (BIS)
    assert "is_APO_off_factor" in _simbolos(d).values()
    filas = _tabla_factores(LIBOBJ.read_bytes())[0][1]
    codigos = {n: c for _, n, c in filas}
    # las tres discrepancias que el informe deja anotadas
    assert codigos["OFF_BY_BIS"] == 0x28                        # upm compara 0x27
    assert codigos["OFF_BY_UPDATE"] == 0x08                     # el doc dice «SWITCH_MODE = 13»
    assert codigos["OFF_BY_APO1"] == 0x09                       # upm acepta 8 y 9 como APO


# --- 3. cautions de los periféricos (Caution.odex) ---------------------------

@pytest.mark.skipif(not ODEX.exists(), reason="falta el firmware extraído")
def test_cautions_de_perifericos() -> None:
    dex = _Dex(ODEX)
    cd = dex.clase("didep/Caution;")
    assert cd is not None
    valores = dict(dex.campos_estaticos(cd))
    # objetivo y mecanismo (factores de apagado que la UI sabe convertir en caution)
    assert valores["FACTOR_ID_OFF_BY_LENS_ERR"] == 0x65
    assert valores["FACTOR_ID_OFF_BY_MECH_ERR"] == 0x64
    # tarjeta: temperatura de medio (apagado) y avisos de tarjeta
    assert valores["FACTOR_ID_OFF_BY_MED_TEMP_HIGH"] == 0x62
    assert valores["FACTOR_ID_NOT_INSERT_MEMCARD1"] == 0x1A
    assert valores["FACTOR_ID_MEDIA_ERR_MEMCARD1"] == 0x21
    assert valores["FACTOR_ID_FORMAT_ERR_MEMCARD1"] == 0x27
    # no hay caution de acelerómetro, magnetómetro, brújula ni NFC
    assert not [n for n in valores if re.search(r"FACTOR_ID_.*(ACCEL|MAGNET|COMPASS|NFC|GYRO)", n)]


# --- 4. la cámara: módulos y boottime ---------------------------------------

@pytest.mark.skipif(not MODULOS.exists(), reason="falta la evidencia de la cámara")
def test_modulos_de_perifericos_en_la_camara() -> None:
    texto = MODULOS.read_text(errors="replace")
    for mod in ("input", "indctr", "nfc", "hdmi", "cec", "accel", "mag", "compass",
                "ms_drv", "mmc_drv", "i2c"):
        assert re.search(rf"^{mod} \d+ \d+ ", texto, re.MULTILINE), mod


@pytest.mark.skipif(not BT419.exists(), reason="falta la captura de la cámara (20261130-419-reflash)")
def test_boottime_de_la_camara_registra_los_perifericos() -> None:
    texto = BT419.read_text(errors="replace")
    for linea in ("008E B accel", "008E E accel", "008E B mag", "008E E mag",
                  "008E B compass_rsrc1.0", "008E B nfc_rsrc", "008E B hdmi",
                  "008E B ms_drv", "008E B mmc_drv", "Is 0a2_compass_sus"):
        assert linea in texto, linea
    # el caso CAM-418: dos factores en la reanudación que se apaga
    assert "EV OFF add_off_factor: 0x13" in texto
    assert "EV OFF add_off_factor: 0x1d" in texto
    assert "EV OFF setting SUS_ERROR" in texto


# --- 5. cec.ko tiene el camino de Standby de la TV --------------------------

@pytest.mark.skipif(not CEC.exists(), reason="falta el firmware extraído")
def test_cec_ko_tiene_camino_de_standby() -> None:
    nombres = set(_simbolos(CEC.read_bytes()).values())
    for s in ("cec_core_rx_Standby", "cec_core_analyze_Standby", "cec_core_cmd_Standby",
              "cec_core_tx_Standby", "cec_core_status_entry_power_off",
              "cec_core_vector_table_to_power_off", "cec_core_is_connected"):
        assert s in nombres, s


# --- 6. el emulador: qué modela y qué no ------------------------------------

@pytest.mark.skipif(not (REF / "qemu/hw/arm/sony_a6000.c").exists(),
                    reason="falta references/external/a6k-emulator")
def test_emulador_modela_perifericos_y_no_tiene_i2c() -> None:
    maquina = (REF / "qemu/hw/arm/sony_a6000.c").read_text(errors="replace")
    cec = (REF / "qemu/hw/misc/cxd90014_cec.c").read_text(errors="replace")
    # lo que sí está modelado
    assert "a6k_submicro_card_inserted" in maquina          # tarjeta presente en el micro (slot A)
    assert "sd-present" in maquina                          # y en sysctl 0xF2915000
    assert '"lens-attached"' in maquina                     # P0.9 del objetivo
    assert 'qdev_new("cxd90014-hdmi")' in maquina
    assert 'qdev_new("cxd90014-cec")' in maquina
    assert "a6k_nfc_create(" in maquina                     # NFC
    assert 'qdev_new("ar6003-sdio")' in maquina             # Wi-Fi
    assert "A6K_LEVER_BIT" in maquina                       # palanca en el micro
    # lo que no: ni un controlador I2C (acelerómetro, magnetómetro, brújula)
    for patron in ("i2c_create_slave", "TYPE_I2C", "i2c-bus", "I2CBus"):
        assert patron not in maquina, patron
    # y el modelo CEC, sin el parche, nunca pide standby: no hay opcode 0x0F de salida
    assert "0x0F };       /* Standby */" not in cec
    assert "\"standby\"" not in cec


def test_parche_cec_standby_esta_completo() -> None:
    texto = PARCHE.read_text()
    # dos ficheros, rutas del árbol de a6k-emulator (patch -p1 en $A6000_COMPLETO/a6000-qemu)
    assert "--- a/qemu/hw/misc/cxd90014_cec.c" in texto
    assert "--- a/qemu/hw/arm/sony_a6000.c" in texto
    assert "+    case OWN_LA:" in texto
    assert '+    object_property_add_bool(obj, "standby", cec_get_standby,' in texto
    assert '+    bool cec_standby;' in texto
    assert '+    object_class_property_add_bool(oc, "cec-standby", a6k_get_cec_standby,' in texto
    assert '+    object_property_set_bool(OBJECT(dev), "standby", s->cec_standby,' in texto


@pytest.mark.skipif(not (REF / "qemu/hw/misc/cxd90014_cec.c").exists(),
                    reason="falta references/external/a6k-emulator")
def test_parche_cec_standby_aplica_limpio(tmp_path: Path) -> None:
    """Aplica sobre 28455f9 (la copia de referencia), que es lo que exige el brief."""
    for rel in ("qemu/hw/misc/cxd90014_cec.c", "qemu/hw/arm/sony_a6000.c"):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(REF / rel, tmp_path / rel)
    r = subprocess.run(["patch", "-p1", "--dry-run", "-i", str(PARCHE)], check=False,
                       cwd=tmp_path, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    assert r.stdout.count("checking file") == 2

    # y el sony_a6000.c de la referencia NO es el que ya lleva el parche 01: se
    # comprueba que el parche aplica igual sobre la copia con 01 aplicado
    # (montar.sh lo aplica en orden alfabético: 01-… primero, 117-… después).
    referencia_01 = ROOT / "scripts/emu/maquina/01-loader3-escalera-wbi.patch"
    if referencia_01.exists():
        dos = tmp_path / "con01"
        for rel in ("qemu/hw/misc/cxd90014_cec.c", "qemu/hw/arm/sony_a6000.c"):
            (dos / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(REF / rel, dos / rel)
        subprocess.run(["patch", "-p1", "-s", "-i", str(referencia_01)], cwd=dos, check=False,
                       capture_output=True)
        r = subprocess.run(["patch", "-p1", "--dry-run", "-i", str(PARCHE)], check=False,
                           cwd=dos, capture_output=True, text=True)
        assert r.returncode == 0, r.stdout + r.stderr


# --- 7. reanudación con y sin el periférico crítico (lento, opt-in) ---------

@pytest.mark.skipif(not os.environ.get("A6000_EMU_17"),
                    reason="lento: exporta A6000_EMU_17=1 para arrancar la máquina completa")
@pytest.mark.parametrize("hdmi,standby", [(False, False), (True, False), (True, True)])
def test_reanudacion_con_y_sin_cec_standby(tmp_path: Path, hdmi: bool, standby: bool) -> None:
    """Arranca con el cable puesto/quitado y con la TV pidiendo standby.

    Con `cec-standby=on` el modelo CEC entrega la trama 0x0F por el camino real de
    recepción (se ve en la traza `cxd90014_cec_rx`); sin cable, nada. En ningún caso
    debe aparecer un factor de apagado por CEC si el invitado no lo pide.
    """
    maq = Path(os.environ.get("A6000_COMPLETO") or Path.home() / ".cache/a6000-emu/completo")
    qemu = maq / "a6000-qemu/qemu/build/qemu-system-arm"
    nand = maq / "frio.nand"
    if not qemu.exists() or not nand.exists():
        pytest.skip(f"falta el motor montado en {maq}")
    ayuda = subprocess.run([str(qemu), "-M", "sony-a6000,help"], check=False,
                           capture_output=True, text=True)
    if "cec-standby" not in ayuda.stdout:
        pytest.skip("el motor montado no lleva el parche 117 (recompila con scripts/emu/montar.sh)")

    import sys
    import time

    sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "scripts/emu")]
    import completa  # type: ignore[import-not-found]

    copia = tmp_path / "reanuda.nand"
    subprocess.run(["cp", "--reflink=auto", str(nand), str(copia)], check=True)
    extra = ["-M", (f"sony-a6000,hdmi={'on' if hdmi else 'off'},"
                    f"cec-standby={'on' if standby else 'off'}"),
             "-trace", "enable=cxd90014_cec_*"]
    s = completa.Sesion(copia, tmp_path / "vm", extra=tuple(extra))
    try:
        time.sleep(90)
    finally:
        log = s.qemu_log()
        s.para()
    rx = re.findall(r"cxd90014_cec_rx\b.*", log)
    if standby and hdmi:
        assert any(re.search(r"0f|\b15\b", linea.lower()) for linea in rx), rx[-5:]
    else:
        assert not any("0f" in linea.lower() for linea in rx), rx[-5:]
    assert "add_off_factor" not in log or "sub-micro power off" in log
