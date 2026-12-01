"""EMU-WBI-100 tema 21 — el anillo de boottime sobrevive al salto de etapa.

Comprueba tres cosas, con los ficheros que deja el arnés y las capturas de la cámara:

1. El defecto: con la cabecera del anillo a `fin = 0` (lo que dejaba el borrado de DDR del
   arranque del WBI con RMEM#0), `boot_time_add` envuelve en el primer registro y todas las
   entradas caen en la ranura 0x18, así que sólo se lee la última.
2. El modelo del escritor (extraído por bytes de `0x4018eed8`/`0x4018f34c`, ver el informe)
   explica las dos cabeceras medidas: la del emulador sin el parche (`fin = 0`, una entrada) y
   la del emulador con el parche (`fin = 0x1FFF8`, el anillo entero).
3. El parche `121-anillo-boottime-etapa.patch` conserva los tres bufers de log que declara la
   línea de órdenes de la cámara, que no están en ninguna de las doce regiones `wbimem=`.

Las capturas son artefactos del repo: si falta alguna, el caso se salta.
"""
from __future__ import annotations

import re
import struct
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
PARECHE = RAIZ / "scripts/emu/maquina/121-anillo-boottime-etapa.patch"
BT_EMULADOR = RAIZ / "analysis/emu-wbi-100/tema-21/emulador-20261130-419-corregido/bt.bin"
BT_TXT_EMULADOR = RAIZ / "analysis/emu-wbi-100/tema-21/emulador-20261130-419-corregido/bt.txt"
BT_EMULADOR_ANTES = RAIZ / "analysis/emu-wbi-100/tema-08/emulador-20261130-419/bt-despues-del-reset.bin"
BT_CAMARA_FRIO = RAIZ / "analysis/camera-dumps/20261128-411-bis/bt-encendio.bin"
BT_CAMARA_419 = RAIZ / "analysis/camera-dumps/20261130-419-reflash/lectura/0001-203730/bt.bin"

MAGIC = 0x4E554357           # "WCUN"
HDR = 0x18                   # primera entrada
REG = 0x48                   # 8 B de marca de tiempo + 0x40 de texto
TEXT = 0x40
FIN_20000 = 0x1FFF8          # 0x18 + 0x48 * ((0x20000 - 0x18) // 0x48)


def cabecera(datos: bytes) -> dict[str, int]:
    m, start, wpos, fin, text, count = struct.unpack_from("<6I", datos, 0)
    return {"magic": m, "start": start, "wpos": wpos, "fin": fin, "text": text, "count": count}


def entradas(datos: bytes) -> list[str]:
    """Textos legibles del anillo, en orden de ranura (como `strings -n 4` del arnés)."""
    h = cabecera(datos)
    out = []
    for off in range(h["start"], min(h["fin"] or len(datos), len(datos) - 8) + 1, REG):
        txt = datos[off + 8:off + 8 + TEXT].split(b"\0")[0]
        if txt:
            out.append(txt.decode("latin1"))
    return out


class Anillo:
    """`boot_time_add` (0x4018eed8) y `check_boot_time_region` (0x4018f34c), por bytes.

    `A[0x20]` es el cursor que lleva el kernel en RAM; `[hdr+4]` la ranura de reinicio
    (0x18), `[hdr+8]` el cursor que publica cada escritura y `[hdr+0xc]` el fin del anillo.
    Si el registro no cabe (`cursor + text + 8 > fin`) se envuelve a `[hdr+4]`; la entrada
    se escribe igualmente en el cursor viejo.
    """

    def __init__(self, size: int = 0x20000, fin: int | None = None, texto: int = TEXT) -> None:
        self.d = bytearray(size)
        self.texto = texto
        self.cursor = HDR
        struct.pack_into("<6I", self.d, 0, MAGIC, HDR, HDR, 0 if fin is None else fin, texto, 0)
        self.fin = 0 if fin is None else fin

    def repara(self) -> None:
        """Rama de `check_boot_time_region`: no toca `[hdr+0xc]`."""
        struct.pack_into("<6I", self.d, 0, MAGIC, HDR, HDR, self.fin, self.texto, 0)

    def add(self, texto: str) -> None:
        cursor = self.cursor
        if cursor + self.texto + 8 > self.fin:
            self.cursor = struct.unpack_from("<I", self.d, 4)[0]
        else:
            self.cursor += self.texto + 8
        # `rsb`/`udiv` de 32 bits sin signo: con fin < start el cociente es enorme
        ranuras = ((self.fin - struct.unpack_from("<I", self.d, 4)[0]) & 0xFFFFFFFF) \
            // (self.texto + 8)
        count = struct.unpack_from("<I", self.d, 0x14)[0]
        if count < ranuras:
            struct.pack_into("<I", self.d, 0x14, count + 1)
        # la ranura llega a cero de la región borrada; `snprintf` no limpia el resto
        self.d[cursor:cursor + 8 + self.texto] = b"\0" * (8 + self.texto)
        datos = texto.encode()[: self.texto - 1]
        self.d[cursor + 8:cursor + 8 + len(datos)] = datos
        struct.pack_into("<I", self.d, 8, self.cursor)


# ---------------------------------------------------------------- artefactos


def test_cabecera_de_la_camara_en_frio_sirve_de_referencia() -> None:
    """La cámara enciende en frío y su anillo arranca con las líneas del cargador."""
    if not BT_CAMARA_FRIO.exists():
        pytest.skip("falta la captura de cámara")
    h = cabecera(BT_CAMARA_FRIO.read_bytes())
    assert h["magic"] == MAGIC
    assert (h["start"], h["text"]) == (HDR, TEXT)
    assert h["fin"] == FIN_20000
    assert entradas(BT_CAMARA_FRIO.read_bytes())[0] == "L: BOOT (VER 01.90)"


def test_el_emulador_corregido_conserva_fin_y_hace_crecer_el_cursor() -> None:
    if not BT_EMULADOR.exists():
        pytest.skip("falta el volcado del emulador")
    h = cabecera(BT_EMULADOR.read_bytes())
    assert h["magic"] == MAGIC
    assert (h["start"], h["text"]) == (HDR, TEXT)
    assert h["fin"] == FIN_20000, "fin = 0 otra vez: el anillo vuelve a pisar la ranura 0x18"
    assert h["wpos"] > HDR + REG
    assert h["count"] > 300


def test_las_lineas_de_la_etapa_1_sobreviven_al_salto() -> None:
    """El anillo conserva el arranque en frío de la etapa 1 y detrás la reanudación."""
    if not BT_TXT_EMULADOR.exists():
        pytest.skip("falta el volcado del emulador")
    lineas = BT_TXT_EMULADOR.read_text(errors="replace").splitlines()
    cuerpo = [ln for ln in lineas if ln and ln != "WCUN"]
    assert cuerpo[0] == "0: setup_arch"
    assert "0: mem_init()" in cuerpo[:10]
    primera_reanudacion = next(i for i, ln in enumerate(cuerpo) if "PM: resume start" in ln)
    assert primera_reanudacion > 250, "la etapa 1 no dejó su arranque en el anillo"
    # y la reanudación siguió escribiendo detrás
    assert any("EV OFF IM_RES_CMP -> ACT_ALL" in ln for ln in cuerpo[primera_reanudacion:])
    assert any("ON_CMP -> APP_ON" in ln for ln in cuerpo[primera_reanudacion:])


def test_el_defecto_medido_era_fin_cero() -> None:
    """Volcado del emulador sin el parche: cabecera reparada con fin = 0 y una sola entrada."""
    if not BT_EMULADOR_ANTES.exists():
        pytest.skip("falta el volcado sin parche")
    datos = BT_EMULADOR_ANTES.read_bytes()
    h = cabecera(datos)
    assert (h["magic"], h["start"], h["wpos"], h["fin"]) == (MAGIC, HDR, HDR, 0)
    assert len(entradas(datos)) == 1


# ---------------------------------------------------------------- modelo del escritor


def test_modelo_fin_cero_pisa_siempre_la_ranura_0() -> None:
    r = Anillo()
    for t in ("EV PIN_NOTIFY", "EV OFF add_off_factor: 0x13", "EV PIN_NOTIFY"):
        r.add(t)
    assert struct.unpack_from("<I", r.d, 8)[0] == HDR       # el cursor publicado no avanza
    assert entradas(bytes(r.d)) == ["EV PIN_NOTIFY"]        # sólo sobrevive la última
    assert struct.unpack_from("<I", r.d, 0x14)[0] == 3      # el contador sí sube


def test_modelo_fin_valido_avanza_de_ranura() -> None:
    r = Anillo(fin=FIN_20000)
    for t in ("L: BOOT (VER 01.90)", "0: setup_arch", "EV OFF: act_cmp: 155, act_count:1"):
        r.add(t)
    assert struct.unpack_from("<I", r.d, 8)[0] == HDR + 3 * REG
    assert entradas(bytes(r.d)) == ["L: BOOT (VER 01.90)", "0: setup_arch",
                                    "EV OFF: act_cmp: 155, act_count:1"]


def test_modelo_la_reparacion_no_devuelve_el_fin() -> None:
    """`check_boot_time_region` reescribe el mágico y los cursores, nunca `[hdr+0xc]`."""
    r = Anillo()
    r.d[0x00:0x18] = b"\0" * 0x18
    r.fin = struct.unpack_from("<I", r.d, 0xC)[0]
    r.repara()
    assert cabecera(bytes(r.d))["fin"] == 0


# ---------------------------------------------------------------- parche de máquina


def test_el_parche_conserva_los_dos_anillos_alrededor_del_borrado() -> None:
    texto = PARECHE.read_text()
    assert "a6k_log_windows" in texto
    for clave in ('"boottime="', '"klog.addr="', '"klog.size="'):
        assert clave in texto, f"el parche no lee {clave} de la línea de órdenes"
    guarda = texto.index("int nlog = a6k_log_windows(s, logs, true);")
    borra = texto.index("address_space_set(as, A6K_DDR_BASE, 0, A6K_DDR_SIZE")
    repone = texto.index("address_space_write(as, logs[i].pa")
    assert guarda < borra < repone, "los anillos se guardan después de borrar o no se reponen"


def test_los_dos_anillos_estan_fuera_de_la_lista_wbimem_y_el_alog_dentro() -> None:
    """Por qué se conservan sólo dos: el alog cae dentro de una región que sí se borra."""
    from scripts.wbi.verifica_captura import WBIMEM

    def pisada(lpa: int, llen: int) -> list[tuple[int, int]]:
        return [(n, pa) for n, pa in WBIMEM if not (lpa + llen <= pa or pa + n <= lpa)]

    assert pisada(0x834C0000, 0x20000) == [], "algún wbimem= cubre el anillo de boottime"
    assert pisada(0x834E0000, 0x20000) == [], "algún wbimem= cubre el klog"
    assert pisada(0x8345FFC0, 0x60040) == [(0x500000, 0x82FC0000)], \
        "el alog debe seguir dentro de wbimem=0x500000@0x82FC0000 (se borra como la cámara)"
    # la última región acaba justo donde empieza el anillo: el cargador escribió antes
    assert max(pa + n for n, pa in WBIMEM if pa < 0x834C0000) == 0x834C0000
    # y la ventana de la etapa 2 del arnés (memrsv=0x13B1000@0x82D90000) contiene el anillo:
    # el kernel no puede repartir esa página como memoria libre
    memrsv_inicio, memrsv_largo = 0x82D90000, 0x13B1000
    assert 0x834C0000 in range(memrsv_inicio, memrsv_inicio + memrsv_largo)


def test_el_parche_declara_su_base_y_su_independencia() -> None:
    texto = PARECHE.read_text()
    assert re.search(r"Aplica despues de\s+01-loader3-escalera-wbi\.patch", texto)
    assert "17-loader3-fiel.patch" in texto, "el parche debe declararse independiente del tema 7"

def test_el_klog_tambien_se_conserva_y_lo_dice() -> None:
    """El mismo borrado reinicializaba el klog; ahora el kernel lo adopta y lo escribe."""
    klog = RAIZ / "analysis/emu-wbi-100/tema-21/emulador-20261130-419-corregido/klog.bin"
    antes = RAIZ / "analysis/emu-wbi-100/tema-08/emulador-20261130-419/klog-despues-del-reset.bin"
    if not klog.exists() or not antes.exists():
        pytest.skip("faltan los volcados de klog")
    for ruta, que in ((klog, "keep"), (antes, "initialize")):
        texto = ruta.read_bytes().decode("latin1")
        assert f"klog: {que} logging buffer: 0x00020000@0x834e0000" in texto, ruta.name
    assert klog.read_bytes()[:4] == b"klog"
