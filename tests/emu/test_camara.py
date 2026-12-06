"""SA-0 — regresión del arnés de máquina completa, sin QEMU.

Comprueba las piezas nuevas de `scripts/emu/camara.py` y `build/emu425/harness.py` que no necesitan
la cámara emulada:

* el lector del Backup (`Backup`, `lector_backup`, `backup`) con una imagen BK4 sintética y un
  `Sesion` de mentira que responde a `memoria()`, incluido el caso de cabecera ausente;
* el contador de capturas (`fotos`, `cuenta_fotos`), que distingue 1 de N y no cuenta vídeos ni
  ficheros de fuera de `DCIM/`;
* el analizador de tramas del bus de lente (`tramas_lente`), con los dos formatos de log: la trama
  entera en hexa que escribe la sonda (`A6K_LENS_LOG=1`) y el evento de traza `a6k_lens_frame` que
  hay sin el parche. Incluye el paso **con signo** del comando `0x1D` (G57 §1);
* `bloqueo()`: exclusión real entre dos descriptores, tope de espera y anotación del pid;
* `Camara` sin arrancar: no toca el emulador y no inventa capturas.

La prueba lenta contra QEMU de verdad no va aquí: se lanza aparte (`A6000_EMU=1 pytest
tests/emu/test_vivo.py`) porque cada arranque son ~150 s y un QEMU de 1 GiB.
"""
from __future__ import annotations

import json
import os
import struct
import time
from pathlib import Path

import camara as C
import harness
import pytest

RAIZ = Path(__file__).resolve().parents[2]


# --------------------------------------------------------------------------- Backup

def _bk4(props: dict[int, bytes], *, cookie: int = 0xAAAAAAAA) -> bytes:
    """Imagen BK4 sintética con la misma forma que la de la cámara: `props = {id: bytes}`.

    El id es `(subsistema << 16) | índice`, igual que en `backup.ko`; los huecos del subsistema se
    rellenan con una entrada de 1 B para que la tabla quede contigua, como en el Backup real.
    """
    ns = max(p >> 16 for p in props) + 1
    filas: list[tuple[int, bytes | None]] = []
    primera = [0] * ns
    cuenta = [0] * ns
    for sub in range(ns):
        idxs = [pid & 0xFFFF for pid in props if pid >> 16 == sub]
        cuenta[sub] = (max(idxs) + 1) if idxs else 0
        primera[sub] = len(filas)
        filas += [((sub << 16) | i, props.get((sub << 16) | i)) for i in range(cuenta[sub])]
    np = len(filas)
    doff = 0x100 + 6 * ns + 6 * np
    cuerpo = bytearray(b"\xee")                     # relleno de los huecos (1 B, tamaño fijo)
    entradas = bytearray()
    for _, datos in filas:
        if datos is None:
            entradas += struct.pack("<HI", 0, (1 << 24) | doff)
        else:
            entradas += struct.pack("<HI", 0, (len(datos) << 24) | (doff + len(cuerpo)))
            cuerpo += datos
    cab = bytearray(0x100)
    struct.pack_into("<3I", cab, 0, 0x82EC0000, cookie, 1)
    cab[0xC:0x10] = b"BK4\x00"
    struct.pack_into("<5I", cab, 0x10, ns, np, doff, len(cuerpo), 0)
    subs = b"".join(struct.pack("<HI", cuenta[i], primera[i]) for i in range(ns))
    img = bytearray(cab + subs + entradas + bytes(cuerpo))
    struct.pack_into("<I", img, 0x20, sum(b for i, b in enumerate(img)
                                          if not 0x20 <= i < 0x24) & 0xFFFFFFFF)
    return bytes(img)


class SesionFalsa:
    """Lo mínimo de `completa.Sesion` que usa el lector: `memoria(pa, n)` (pmemsave)."""

    def __init__(self, imagen: bytes, base: int = 0x82EC0000) -> None:
        self.base, self.imagen, self.lecturas = base, imagen, []

    def memoria(self, pa: int, n: int) -> bytes:
        self.lecturas.append((pa, n))
        off = pa - self.base
        assert 0 <= off < len(self.imagen), f"lectura fuera de la imagen: 0x{pa:x}+{n}"
        return self.imagen[off:off + n]


def test_backup_lee_ids_por_subsistema() -> None:
    img = _bk4({0x1070107: b"\x02", 0x107021A: b"\x00"})
    b = C.Backup(img)
    assert (b.ns, b.np) == (0x108, 539)             # 0x108 subsistemas y los huecos contados como entradas
    assert b.get(0x1070107) == b"\x02"
    assert b.get(0x107021A) == b"\x00"
    assert b.saca(0x107021B) is None            # índice fuera del subsistema
    assert b.saca(0x2000000) is None            # subsistema inexistente
    with pytest.raises(KeyError):
        b.get(0x107021B)
    with pytest.raises(ValueError):
        C.Backup(b"no es un backup")


def test_lector_backup_por_pmemsave_y_su_fallo_claro() -> None:
    img = _bk4({0x1070107: b"\x01", 0x107021A: b"\x0c"})
    s = SesionFalsa(img + bytes(0xD1000 - len(img)))     # la RAM sigue con ceros detrás
    assert C.backup(s, 0x107021A) == b"\x0c"
    assert C.backup(s, 0x1070107) == b"\x01"
    lect = C.lector_backup(s)
    assert lect.get(0x1070107) == b"\x01"
    # la cabecera se lee una vez (0x100) y después solo `total` redondeado a página
    assert s.lecturas[0] == (0x82EC0000, 0x100)
    total = struct.unpack_from("<I", img, 0x18)[0] + struct.unpack_from("<I", img, 0x1C)[0]
    assert s.lecturas[1] == (0x82EC0100, ((total + 0xFFF) & ~0xFFF) - 0x100)   # redondeo a página
    with pytest.raises(ValueError, match="BK4"):
        C.lector_backup(SesionFalsa(bytes(0xD1000)))          # RAM a cero: sin userland
    with pytest.raises(ValueError, match="cookie"):
        C.lector_backup(SesionFalsa(_bk4({0x100000: b"x"}, cookie=0x12345678) + bytes(0x1000)))


def test_backup_de_un_volcado_real_si_esta() -> None:
    volcado = RAIZ / "analysis/camera-dumps/20261020-first/backup_mem.bin"
    if not volcado.is_file():
        pytest.skip("sin volcado de Backup de la cámara")
    b = C.Backup(volcado.read_bytes())
    assert (b.ns, b.np) == (403, 17167)
    assert b.total == 852_647
    assert b.ck == b.suma()
    assert isinstance(b.get(C.ID_NR), bytes)


# --------------------------------------------------------------------------- contador de capturas

def test_contador_de_capturas_distingue_1_de_n() -> None:
    una = ["DCIM/100MSDCF/DSC00001.JPG"]
    tres = una + ["DCIM/100MSDCF/DSC00002.JPG", "DCIM/100MSDCF/DSC00003.ARW"]
    assert C.cuenta_fotos([]) == 0
    assert C.cuenta_fotos(una) == 1
    assert C.cuenta_fotos(tres) == 3
    assert C.cuenta_fotos(tres + ["DCIM/100MSDCF/DSC00003.JPG"]) == 4


def test_contador_ignora_video_y_lo_que_no_es_dcim() -> None:
    lista = ["DCIM/100MSDCF/DSC00001.JPG", "MP_ROOT/100ANV01/MAH00001.MP4",
             "AVF_INFO/AVF1.BIN", "PRIVATE/M4ROOT/CLIP/C0001.MP4", "DSC00009.JPG"]
    assert C.fotos(lista) == ["DCIM/100MSDCF/DSC00001.JPG"]
    assert C.cuenta_fotos(lista) == 1


# --------------------------------------------------------------------------- tramas de lente

def _trama(paso: int, b4: int = 0x26, tipo: int = 2) -> str:
    """Trama `0x1D` como la construye av-cam (`{1D, paso_lo, paso_hi, 00, b4}`, G57 §1) en hexa."""
    bloque = bytes([0x1D]) + struct.pack("<h", paso) + bytes([0x00, b4])
    n = 5 + len(bloque) + 3
    marco = bytearray([0xF0, n & 0xFF, n >> 8, tipo, b4]) + bloque + bytes(3)
    marco[n - 1] = 0x55
    suma = sum(marco[1:n - 3]) & 0xFFFF
    marco[n - 3], marco[n - 2] = suma & 0xFF, suma >> 8
    return marco.hex()


def test_tramas_lente_con_datos_y_paso_con_signo() -> None:
    log = ("basura\n"
           f"qemu-system-arm: info: sony-a6000: lens frame 13 B t=123456us {_trama(-4)}\n"
           f"sony-a6000: lens frame 13 B t=223456us {_trama(16, b4=0x27)}\n")
    t = C.tramas_lente(log)
    assert [e["paso"] for e in t] == [-4, 16]          # s16 con signo, no u16
    assert all(e["id"] == C.LENTE_CMD_ENFOQUE and e["completo"] for e in t)
    assert [e["t"] for e in t] == [123456, 223456]
    assert [e["b4"] for e in t] == [0x26, 0x27]
    assert len(C.tramas_lente(log, cmd=0x1D)) == 2
    assert C.tramas_lente(log, cmd=0x09) == []         # otro comando: filtrado


def test_tramas_lente_sin_sonda_solo_cabecera() -> None:
    log = ("qemu-system-arm: a6k_lens_frame body frame len 13 type 2 b4 0x02 "
           "first block 0x1d t=777\n")
    t = C.tramas_lente(log)
    assert len(t) == 1
    assert t[0]["id"] == 0x1D and t[0]["t"] == 777
    assert t[0]["completo"] is False and t[0]["paso"] is None


def test_tramas_lente_descarta_lineas_rotas() -> None:
    assert C.tramas_lente("sony-a6000: lens frame 13 B t=1us f0") == []


# --------------------------------------------------------------------------- bloqueo

def test_bloqueo_es_exclusivo_y_anota_el_pid(tmp_path: Path, monkeypatch) -> None:
    ruta = tmp_path / "emu.lock"
    monkeypatch.setattr(harness, "COLA", tmp_path / "cola")
    with harness.bloqueo(espera=1, ruta=ruta, plazas=1) as plaza:
        assert f"pid {os.getpid()}" in harness.duenyo(plaza)
        with pytest.raises(TimeoutError, match="sin plaza"), \
                harness.bloqueo(espera=0.2, ruta=ruta, plazas=1, reentrante=False):
            raise AssertionError("no debe entrar: la plaza está tomada")
    with harness.bloqueo(espera=1, ruta=ruta, plazas=1) as plaza:      # liberada al salir
        assert f"pid {os.getpid()}" in harness.duenyo(plaza)


def test_bloqueo_es_reentrante_en_el_mismo_proceso(tmp_path: Path, monkeypatch) -> None:
    """Un `bloqueo()` anidado devuelve la misma plaza: si no, el proceso se espera a sí mismo.

    Medido el 03-12-2026: un agente con la plaza 0 tomada tenía además un ticket esperando 12 min, y
    con él paradas las dos plazas y la cola entera.
    """
    ruta, cola = _rutas(tmp_path)
    monkeypatch.setattr(harness, "COLA", cola)
    with harness.bloqueo(espera=1, ruta=ruta, plazas=1) as fuera:
        with harness.bloqueo(espera=0.3, ruta=ruta, plazas=1) as dentro:
            assert dentro == fuera, "el anidado pidió otra plaza"
        assert not (cola / f"00000000000000000000-{os.getpid()}.ticket").exists()
    with harness.bloqueo(espera=1, ruta=ruta, plazas=1):    # y al salir del todo queda libre
        pass


def test_bloqueo_en_serie_no_bloquea(tmp_path: Path, monkeypatch) -> None:
    ruta = tmp_path / "emu.lock"
    monkeypatch.setattr(harness, "COLA", tmp_path / "cola")
    for _ in range(3):
        with harness.bloqueo(espera=0, ruta=ruta, plazas=1):
            pass


# --------------------------------------------------------------------------- Camara sin QEMU

def test_camara_sin_arrancar_no_inventa_nada(tmp_path: Path) -> None:
    c = harness.Camara(tmp_path)
    assert c.sd is None and not c.nand.exists()
    assert c.fotos() == [] and c.capturas() == 0
    assert c.resumen()["sd"] is None
    c.para()                                          # sin sesión: no hace nada y no falla


def test_camara_avisa_si_falta_la_nand(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match="NAND"):
        harness.Camara(tmp_path, nand=tmp_path / "no-existe.nand").arranca()


# --------------------------------------------------------------------------- `bl` Thumb-2

def _codifica_bl(pa: int, destino: int) -> bytes:
    """`bl` Thumb-2 (ARM ARM A5.3.5) hacia `destino` desde la instrucción en `pa`."""
    off = destino - (pa + 4)
    assert -(1 << 24) <= off < (1 << 24)
    u = off & 0x1FFFFFF
    s, i1, i2 = (u >> 24) & 1, (u >> 23) & 1, (u >> 22) & 1
    j1, j2 = (~(i1 ^ s)) & 1, (~(i2 ^ s)) & 1
    h1 = 0xF000 | (s << 10) | ((u >> 12) & 0x3FF)
    h2 = 0xD000 | (j1 << 13) | (j2 << 11) | ((u >> 1) & 0x7FF)
    return h1.to_bytes(2, "little") + h2.to_bytes(2, "little")


@pytest.mark.parametrize("destino", [0x43FB8220, 0x438C6D30, 0x43FB8160, 0x43541000])
def test_bl_thumb_ida_y_vuelta(destino: int) -> None:
    pa = 0x438C6F68                      # sitio del gancho de Focus Bracket (G57 §7)
    assert C.bl_thumb(_codifica_bl(pa, destino), pa) == destino


def test_bl_thumb_rechaza_lo_que_no_es_bl() -> None:
    assert C.bl_thumb(b"\x00\x00\x00\x00", 0x438C6F68) is None
    assert C.bl_thumb(b"\xff\xff", 0x438C6F68) is None


# --------------------------------------------------------------------------- diálogos de primera vez

def test_teclas_dialogo_empieza_por_intro_y_varia_si_se_repite() -> None:
    """«Intro» primero (es lo que funciona en la NAND sin pila) y, si la misma pantalla se repite,
    se prueban «abajo», «arriba» e «izquierda» antes de volver a empezar."""
    area = "Configuracion area Nueva.York/Bogota 01-01-2014 00:00 GMT -5.0 Intro Cancelar"
    assert C.teclas_dialogo(area, 0) == ("ret",)
    assert C.teclas_dialogo(area, 1) == ("down", "ret")
    assert C.teclas_dialogo(area, 2) == ("up", "ret")
    assert C.teclas_dialogo(area, 3) == ("left", "ret")
    assert C.teclas_dialogo(area, 4) == ("ret",)
    assert C.teclas_dialogo("aviso de PlayMemories", 0) == ("ret",)


# --------------------------------------------------------------------------- listo() y sus diálogos

class SesionGuionada:
    """`Sesion` de mentira: devuelve la lista de pantallas dada y apunta cada tecla pulsada.

    Cada pantalla es ``"negra"``, ``"viva"`` (vista normal, sin botón naranja) o uno de los textos de
    diálogo: se pinta como la pantalla de la cámara (640×480, botón naranja de miles de píxeles) para
    que `completa.dialogo` la reconozca igual que en el emulador.
    """

    def __init__(self, pantallas: list[str], textos: list[str] | None = None) -> None:
        self.pantallas = pantallas
        self.textos = textos or [""] * len(pantallas)
        self.teclas: list[str] = []
        self.despertares = 0
        self.i = 0

    def captura(self, png: Path) -> Path:
        from PIL import Image
        clase = self.pantallas[min(self.i, len(self.pantallas) - 1)]
        self.i += 1
        if clase == "negra":
            im = Image.new("RGB", (640, 480), (0, 0, 0))
        elif clase == "viva":
            im = Image.new("RGB", (640, 480), (60, 60, 60))
        elif clase == "aviso":                                   # sin botón naranja: dialogo() = False
            im = Image.new("RGB", (640, 480), (30, 30, 30))
        else:
            im = Image.new("RGB", (640, 480), (20, 20, 20))
            ancho = 200 + (sum(map(ord, clase)) % 90)             # cada diálogo, una pantalla distinta
            im.paste((200, 100, 60), (60, 380, 60 + ancho, 440))  # botón naranja (> 4 000 px)
        im.save(png)
        return png

    def tecla(self, k: str, ms: int = 300) -> None:
        self.teclas.append(k)

    def hmp(self, *ordenes: str) -> str:
        self.despertares += 1
        return ""


def test_listo_no_pulsa_nada_antes_de_que_el_dialogo_exista(tmp_path: Path) -> None:
    """El fallo de SA-4: «abajo» pulsado con la pantalla en negro abría el ajuste de fecha."""
    s = SesionGuionada(["negra", "negra", "viva", "Configuracion area/fecha: Cancelar", "viva", "viva",
                        "viva", "viva"])
    vistos = C.listo(s, tmp_path, dialogos=1, espera=0, espera_dialogo=0, espera_tecla=0)
    assert len(vistos) == 1                    # el OCR de la pantalla pintada no da texto: lo que importa
    # mientras la pantalla estaba en negro no se pulsó ninguna tecla; al ver el diálogo, «abajo» y «Intro»
    assert s.despertares >= 2
    # sin «Cancelar» en el texto no se pulsa «abajo»: en un aviso de un solo botón movía el foco
    assert s.teclas == ["ret"], s.teclas


def test_listo_acepta_los_cuatro_dialogos_de_la_nand_sellada(tmp_path: Path) -> None:
    secuencia = ["negra", "viva",
                 "Configuracion area/fecha/hora Cancelar", "viva",
                 "Aviso de PlayMemories Home", "viva",
                 "Creando la base de datos de imagenes", "viva",
                 "Completado.", *["viva"] * 5]
    s = SesionGuionada(secuencia)
    vistos = C.listo(s, tmp_path, dialogos=4, espera=0, espera_dialogo=0, espera_tecla=0)
    assert len(vistos) == 4
    assert s.teclas == ["ret", "ret", "ret", "ret"], s.teclas


def test_aviso_fecha_se_reconoce_por_el_texto() -> None:
    """SA-5: el aviso de área/fecha/hora no tiene botón naranja, así que hay que verlo por el texto."""
    assert C.aviso_fecha("Configuracion area Nueva.York/Bogota") is True
    assert C.aviso_fecha("Ajustar área / Fecha-Hora") is True          # con tildes
    assert C.aviso_fecha("P 7 456 EE1 24w FINE N el O AWB m A261") is False   # vista en vivo
    assert C.pagina_fecha("Ajuste fecha/hora  Fecha 31-12-2037 0:00") is True
    assert C.pagina_fecha("Formato fecha  DD/MM/AAAA") is False        # otra fila del menú, no la página


def test_listo_cierra_el_aviso_de_fecha_sin_boton_naranja(tmp_path: Path, monkeypatch) -> None:
    """El aviso que `completa.dialogo()` no ve se cierra con «m» (MENU = Cancelar, medido por SA-1b).

    «abajo»+«Intro» **no** vale: entra en «Ajuste fecha/hora», una página sin Cancelar donde las teclas
    siguientes mueven la hora y la región. Por eso aquí se exige «m» y nada más.
    """
    s = SesionGuionada(["negra", "aviso", "viva", "viva", "viva", "viva"],
                       ["", "Configuracion area / Fecha-Hora  Cancelar", "", "", "", ""])
    monkeypatch.setattr(C, "texto", lambda png, **kw: s.textos[min(max(s.i - 1, 0), len(s.textos) - 1)])
    vistos = C.listo(s, tmp_path, dialogos=1, espera=0, espera_dialogo=0, espera_tecla=0)
    assert len(vistos) == 1, vistos
    assert s.teclas == ["m"], s.teclas


def test_listo_sale_del_ajuste_de_fecha_con_menu(tmp_path: Path, monkeypatch) -> None:
    """Si el aviso ya derivó en «Ajuste fecha/hora» (sin Cancelar), la salida también es «m»."""
    s = SesionGuionada(["negra", "aviso", "aviso", "viva", "viva", "viva"],
                       ["", "Configuracion area / Fecha-Hora  Cancelar",
                        "Ajuste fecha/hora  Fecha 31-12-2037 0:00", "", "", ""])
    monkeypatch.setattr(C, "texto", lambda png, **kw: s.textos[min(max(s.i - 1, 0), len(s.textos) - 1)])
    C.listo(s, tmp_path, dialogos=1, espera=0, espera_dialogo=0, espera_tecla=0)
    assert s.teclas == ["m", "m"], s.teclas
    assert C.pagina_fecha(s.textos[-1]) is False


def test_camara_listo_no_acaba_dentro_del_ajuste_de_fecha(tmp_path: Path, monkeypatch) -> None:
    """`Camara.listo()` del arnés: cierra el aviso con «m» y deja constancia de que no está en fecha."""
    s = SesionGuionada(["negra", "negra", "aviso", "viva", "viva", "viva", "viva", "viva"],
                       ["", "", "Configuracion area / Fecha-Hora  Cancelar", "", "", "", "", ""])
    monkeypatch.setattr(C, "texto", lambda png, **kw: s.textos[min(max(s.i - 1, 0), len(s.textos) - 1)])
    monkeypatch.setattr(harness.time, "sleep", lambda seg: None)
    cam = harness.Camara(tmp_path / "listo")
    cam.sesion = s
    cam.t0 = time.monotonic() - 10_000            # como si el arranque ya hubiera pasado
    cam.listo(dialogos=1)
    assert s.teclas == ["m"], s.teclas
    assert cam.pantalla_ok is True, cam.pantalla_final
    assert cam.avisos_fecha == 1, cam.avisos_fecha
    assert "fecha_tras_listo" not in cam.tiempos


def test_listo_varia_la_tecla_si_el_mismo_dialogo_se_repite(tmp_path: Path) -> None:
    """Un diálogo testarudo no deja la sesión dando vueltas: se prueban «abajo», «arriba» e «izquierda»."""
    secuencia = ["Ajustar area/fecha", "Ajustar area/fecha", "Ajustar area/fecha", "Ajustar area/fecha",
                 *["viva"] * 5]
    s = SesionGuionada(secuencia)
    C.listo(s, tmp_path, dialogos=1, espera=0, espera_dialogo=0, espera_tecla=0)
    assert s.teclas[:7] == ["ret", "down", "ret", "up", "ret", "left", "ret"], s.teclas


# --------------------------------------------------------------------------- navegación por OCR

class CamaraDeMentira:
    """Menú de mentira con pestañas, páginas, renglones y una carpeta, para probar la navegación.

    Modela lo medido en la NAND 4.25: un «up» pone el foco en la barra; con el foco en la barra, «left»
    y «right» cambian de pestaña y devuelven el foco a los renglones; con el foco en los renglones,
    «right»/«left» pasan de página.
    """

    def __init__(self, tmp_path: Path) -> None:
        self.tmp = tmp_path
        self.pestanas: list[list[list[str]]] = [
            [["Ajustes de la aplicación"], ["Otra página de la misma pestaña"]],
            [["AEL con obturad.", "CFW", "e-Prim. cortin. obtur."]],
        ]
        self.dentro: dict[str, list[str]] = {"CFW": ["Focus Bracket", "Focus Br. paso"]}
        self.tab = self.pagina = self.fila = 0
        self.barra = True                     # al abrir el menú el foco está en los renglones; da igual
        self.abierta: str | None = None
        self.teclas: list[str] = []

    def filas(self) -> list[str]:
        if self.abierta:
            return self.dentro[self.abierta]
        return self.pestanas[self.tab][self.pagina]

    def tecla(self, k: str, ms: int = 300) -> None:
        self.teclas.append(k)
        if k == "m":
            self.tab = self.pagina = self.fila = 0
            self.barra = False
            self.abierta = None
        elif k in ("right", "left"):
            paso = 1 if k == "right" else -1
            if self.abierta:
                return
            if self.barra:                    # cambia de pestaña y el foco vuelve a los renglones
                self.tab = min(max(self.tab + paso, 0), len(self.pestanas) - 1)
                self.pagina = self.fila = 0
                self.barra = False
            else:                             # cambia de página
                self.pagina = min(max(self.pagina + paso, 0), len(self.pestanas[self.tab]) - 1)
                self.fila = 0
        elif k == "up":
            self.barra = True                 # un «up» pone el foco en la barra (medido en la 4.25)
            self.fila = max(self.fila - 1, 0)
        elif k == "down":
            if self.barra:
                self.barra = False            # de la barra se entra en el primer renglón
            else:
                self.fila = min(self.fila + 1, len(self.filas()) - 1)
        elif k == "ret":
            if self.abierta is None and not self.barra and self.filas()[self.fila] in self.dentro:
                self.abierta = self.filas()[self.fila]
                self.fila = 0
                self.barra = False

    def renglones(self, png: Path | None = None) -> list[str]:
        return list(self.filas())

    def resaltado(self, nombre: str = "fila") -> str:
        return "" if self.barra else self.filas()[self.fila]

    def pantalla(self, nombre: str = "pantalla") -> tuple[Path, str]:
        p = self.tmp / f"{nombre}.png"
        p.write_bytes(b"")
        return p, " | ".join(self.filas())

    def captura(self, nombre: Path | str) -> Path:
        p = self.tmp / f"{Path(str(nombre)).stem}.png"
        p.write_bytes(b"")
        return p


def _camara_navegable(tmp_path: Path, monkeypatch) -> tuple[harness.Camara, CamaraDeMentira]:
    cam = harness.Camara(tmp_path / "nav")
    f = CamaraDeMentira(tmp_path)
    monkeypatch.setattr(harness.time, "sleep", lambda s: None)   # sin esperas reales
    # la cámara de mentira empieza en la primera pestaña; el detector real necesita un PNG de verdad
    monkeypatch.setattr(C, "pestana_resaltada", lambda png, **kw: f.tab)
    for nombre in ("tecla", "renglones", "resaltado", "pantalla", "captura"):
        monkeypatch.setattr(cam, nombre, getattr(f, nombre), raising=False)
    monkeypatch.setattr(cam, "abre_menu", lambda *a, **kw: (tmp_path / "m.png", ""), raising=False)
    monkeypatch.setattr(cam, "marca", lambda *a, **kw: None, raising=False)
    return cam, f


def test_camara_abre_carpeta_dice_pestana_y_renglon(tmp_path: Path, monkeypatch) -> None:
    """La ruta que reutilizan los demás: pestaña y renglón de «CFW» (SA-5: 2.º renglón, antes de AEL)."""
    cam, f = _camara_navegable(tmp_path, monkeypatch)
    r = cam.abre_carpeta("CFW")
    assert r["ok"] is True and r["vacia"] is False, r
    # la ruta numérica se mide en la cámara (navegacion.json); aquí se comprueba el mecanismo: que se
    # informa de pestaña/página/renglón y que se entra en la carpeta, que es lo que usan los demás
    assert None not in (r["pestana"], r["pagina"], r["renglon"]), r
    assert r["renglon"] == 1, r                    # «CFW» es el segundo renglón de su página
    assert "Focus Bracket" in r["destino"], r["destino"]
    assert f.abierta == "CFW"


def test_camara_abre_ajuste_dentro_de_la_carpeta(tmp_path: Path, monkeypatch) -> None:
    cam, _f = _camara_navegable(tmp_path, monkeypatch)
    r = cam.abre_ajuste("Focus Bracket", dentro_de="CFW")
    assert r["ok"] is True, r
    assert r["dentro_de"]["ok"] is True, r["dentro_de"]
    assert "Focus Br. paso" in r["destino"], r["destino"]


def test_camara_abre_carpeta_que_no_esta(tmp_path: Path, monkeypatch) -> None:
    cam, _ = _camara_navegable(tmp_path, monkeypatch)
    r = cam.abre_carpeta("Grano")
    assert r["ok"] is False and r["vacia"] is True
    assert "no está" in r["destino"]


# --------------------------------------------------------------------------- plazas del emulador

def _rutas(tmp_path: Path) -> tuple[Path, Path]:
    return tmp_path / "emu.lock", tmp_path / "cola"


def test_bloqueo_da_dos_plazas_a_la_vez(tmp_path: Path, monkeypatch) -> None:
    """Dos QEMU a la vez como mucho: la primera y la segunda plaza se pueden tomar, la tercera espera."""
    ruta, cola = _rutas(tmp_path)
    monkeypatch.setattr(harness, "COLA", cola)
    monkeypatch.setattr(harness, "memoria_disponible_mib", lambda: 8000)
    # reentrante=False en la segunda: hace de segundo agente dentro de este proceso
    with harness.bloqueo(espera=1, ruta=ruta, plazas=2) as p0, \
            harness.bloqueo(espera=1, ruta=ruta, plazas=2, reentrante=False) as p1:
        assert p0 != p1 and p0.name.endswith(".0") and p1.name.endswith(".1")
        with pytest.raises(TimeoutError, match="sin plaza"), \
                harness.bloqueo(espera=0.3, ruta=ruta, plazas=2, reentrante=False):
            raise AssertionError("no debe haber una tercera plaza")
    # las dos quedan libres y se pueden volver a tomar
    with harness.bloqueo(espera=1, ruta=ruta, plazas=2):
        pass


def test_bloqueo_no_abre_la_segunda_plaza_sin_ram(tmp_path: Path, monkeypatch) -> None:
    """Con menos de 1,5 GB disponibles la segunda plaza no se toca (medido: 1,4–1,6 GB por QEMU)."""
    ruta, cola = _rutas(tmp_path)
    monkeypatch.setattr(harness, "COLA", cola)
    monkeypatch.setattr(harness, "memoria_disponible_mib", lambda: 900)
    with harness.bloqueo(espera=1, ruta=ruta, plazas=2), \
            pytest.raises(TimeoutError, match="sin plaza"), \
            harness.bloqueo(espera=0.3, ruta=ruta, plazas=2, reentrante=False):
        raise AssertionError("sin RAM no debe abrirse la segunda cámara")


def test_bloqueo_limpia_tickets_de_procesos_muertos(tmp_path: Path, monkeypatch) -> None:
    ruta, cola = _rutas(tmp_path)
    cola.mkdir(parents=True)
    muerto = cola / "00000000000000000001-999999.ticket"
    muerto.touch()
    monkeypatch.setattr(harness, "COLA", cola)
    with harness.bloqueo(espera=1, ruta=ruta, plazas=1):
        assert not muerto.exists()
    assert list(cola.glob("*.ticket")) == []


def test_poda_borra_un_ticket_viejo_aunque_su_pid_viva(tmp_path: Path, monkeypatch) -> None:
    """El pid se recicla: dos tickets de procesos muertos con pid ya vivo bloquearon la cola 12 min.

    Medido el 03-12-2026 (`01796349039662236443-222323` y `…-222419`): `_ticket()` solo miraba el pid, así
    que sobrevivieron y `_por_delante` no bajaba nunca de las plazas. Ahora manda la edad.
    """
    _, cola = _rutas(tmp_path)
    cola.mkdir(parents=True)
    monkeypatch.setattr(harness, "COLA", cola)
    viejo = cola / f"{time.time_ns() - 10_000 * 10**9:020d}-{os.getpid()}.ticket"
    fresco = cola / f"{time.time_ns():020d}-{os.getpid()}.ticket"
    viejo.touch()
    fresco.touch()
    harness._poda()
    assert not viejo.exists(), "el ticket viejo con pid vivo tenía que podarse"
    assert fresco.exists(), "el ticket fresco no se toca"


def test_un_ticket_huerfano_no_impide_entrar(tmp_path: Path, monkeypatch) -> None:
    """Con un ticket huérfano por delante, la plaza tiene que poder tomarse (antes: TimeoutError)."""
    ruta, cola = _rutas(tmp_path)
    cola.mkdir(parents=True)
    monkeypatch.setattr(harness, "COLA", cola)
    huerfano = cola / f"{time.time_ns() - 20_000 * 10**9:020d}-{os.getpid()}.ticket"
    huerfano.touch()
    with harness.bloqueo(espera=2, ruta=ruta, plazas=1):
        assert not huerfano.exists(), "el huérfano se tenía que podar al esperar"
    assert not list(cola.glob("*.ticket"))               # y al salir no queda nada


def test_estado_poda_la_cola_antes_de_contarla(tmp_path: Path, monkeypatch) -> None:
    ruta, cola = _rutas(tmp_path)
    cola.mkdir(parents=True)
    monkeypatch.setattr(harness, "COLA", cola)
    (cola / f"{time.time_ns() - 20_000 * 10**9:020d}-{os.getpid()}.ticket").touch()
    e = harness.estado(ruta=ruta, plazas=1)
    assert e["en_cola"] == 0 and e["cola"] == []


def test_edad_duenyo_lee_la_fecha_del_fichero_de_plaza() -> None:
    assert harness._edad_duenyo(f"pid 1 desde {time.strftime('%Y-%m-%d %H:%M:%S')} agente X") < 5
    assert harness._edad_duenyo("") == 0.0 and harness._edad_duenyo("basura") == 0.0


def test_estado_lista_la_cola_con_su_turno(tmp_path: Path, monkeypatch) -> None:
    """`estado()` dice quién espera y en qué orden, para no adivinar con `ps` (queja de SA-4)."""
    ruta, cola = _rutas(tmp_path)
    cola.mkdir(parents=True)
    monkeypatch.setattr(harness, "COLA", cola)
    ahora = time.time_ns()
    (cola / f"{ahora:020d}-{os.getpid()}.ticket").touch()
    (cola / f"{ahora + 10**6:020d}-{os.getpid()}.ticket").touch()
    e = harness.estado(ruta=ruta, plazas=1)
    assert e["en_cola"] == 2
    assert [c["turno"] for c in e["cola"]] == [1, 2]
    assert all(c["pid"] == os.getpid() for c in e["cola"])
    assert all(isinstance(c["agente"], str) and c["espera_s"] >= 0 for c in e["cola"])


def test_estado_dice_quien_ocupa_cada_plaza(tmp_path: Path, monkeypatch) -> None:
    ruta, cola = _rutas(tmp_path)
    monkeypatch.setattr(harness, "COLA", cola)
    monkeypatch.setattr(harness, "memoria_disponible_mib", lambda: 8000)
    with harness.bloqueo(espera=1, ruta=ruta, plazas=2):
        e = harness.estado(ruta=ruta, plazas=2)
    assert e["plazas"]["emu.lock.0"]["ocupada"] is True
    assert f"pid {os.getpid()}" in e["plazas"]["emu.lock.0"]["quien"]
    assert e["plazas"]["emu.lock.1"]["ocupada"] is False
    assert e["memoria_mib"] == 8000


def test_camara_escribe_estado_json(tmp_path: Path) -> None:
    c = harness.Camara(tmp_path, agente="SA0")
    c.marca("live view")
    d = json.loads((tmp_path / "ESTADO.json").read_text())
    assert d["agente"] == "SA0" and d["paso"] == "live view" and d["pid"] == os.getpid()
    assert d["sd"] is None and d["inicio"]


def test_estado_ve_las_sesiones_y_olvida_las_muertas(tmp_path: Path, monkeypatch) -> None:
    ruta, cola, registro = tmp_path / "emu.lock", tmp_path / "cola", tmp_path / "sesiones"
    monkeypatch.setattr(harness, "COLA", cola)
    monkeypatch.setattr(harness, "REGISTRO", registro)
    monkeypatch.setattr(harness, "memoria_disponible_mib", lambda: 8000)
    c = harness.Camara(tmp_path / "sesion", agente="SA0")
    c.marca("live view")                      # escribe el registro con el pid de este proceso
    (registro / "muerta.json").write_text(json.dumps({"agente": "SA9", "pid": 999999,
                                                      "carpeta": "/nadie"}))
    e = harness.estado(ruta=ruta, plazas=1)
    assert [s["agente"] for s in e["sesiones"]] == ["SA0"]
    assert not (registro / "muerta.json").exists(), "una sesión de un pid muerto se borra del registro"


def test_ticket_no_borra_los_de_procesos_vivos(tmp_path: Path, monkeypatch) -> None:
    """El ticket se llama `<ns>-<pid>.ticket`: al limpiar no se puede confundir el pid con el sufijo."""
    cola = tmp_path / "cola"
    cola.mkdir(parents=True)
    vivo = cola / f"{time.time_ns():020d}-{os.getpid()}.ticket"   # reciente y de un pid vivo
    muerto = cola / f"{time.time_ns():020d}-999999.ticket"
    vivo.touch()
    muerto.touch()
    monkeypatch.setattr(harness, "COLA", cola)
    mio = harness._ticket()
    assert vivo.exists(), "el ticket de un proceso vivo no se toca"
    assert not muerto.exists(), "el de un pid muerto sí se limpia"
    assert mio.exists()
    mio.unlink()


def test_la_vista_en_vivo_no_cuenta_como_menu_abierto(tmp_path):
    """`asegura_menu` daba por abierto el menú con solo ver texto OCR; la vista en vivo también lo tiene. El menú siempre
    pinta una barra naranja de selección."""
    from PIL import Image, ImageDraw

    import harness as H

    vivo = Image.new("RGB", (640, 480))
    ImageDraw.Draw(vivo).text((20, 100), "P 30 F-- ISO AUTO", fill=(255, 255, 255))
    menu = Image.new("RGB", (640, 480))
    ImageDraw.Draw(menu).rectangle((10, 100, 630, 145), fill=(190, 70, 20))
    vivo.save(tmp_path / "vivo.png")
    menu.save(tmp_path / "menu.png")
    assert not H.hay_seleccion_naranja(tmp_path / "vivo.png")
    assert H.hay_seleccion_naranja(tmp_path / "menu.png")


# --------------------------------------------------------------------------- estado sin OCR

def test_estado_lee_pixeles_y_backup_sin_ocr(tmp_path: Path) -> None:
    """`estado()` describe la pantalla por firma y fila/pestaña por color, y los ajustes por Backup."""
    from PIL import Image

    img = Image.new("RGB", (640, 480), (20, 20, 30))
    # fila resaltada naranja en y=200..212 y **marco claro** de la celda activa (la 2) en la franja
    for y in range(200, 213):
        for x in range(640):
            img.putpixel((x, y), (240, 140, 20))
    for x in (2 * (640 // 6), 3 * (640 // 6) - 1):
        for y in range(5, 112):
            img.putpixel((x, y), (245, 245, 245))
    png = tmp_path / "menu.png"
    img.save(png)

    bk4 = _bk4({0x1070107: b"\x02", 0x107031C: b"\x00"})
    clase = type("S", (SesionFalsa,), {"klog": lambda self: ["[    0.0] hola"],
                                       "sd_lista": lambda self: []})
    est = C.estado(clase(bk4), png)
    assert est["firma"] and len(est["firma"]) == 16
    assert est["fila"] == [200, 213] or est["fila"][0] <= 201 <= est["fila"][1]
    assert est["pestana"] == 2
    assert est["backup"]["0x1070107"] == "02"
    assert est["backup"]["0x107031C"] == "00"
    assert est["capturas"] == 0
    assert est["klog"] == "[    0.0] hola"


def test_la_pestana_activa_es_el_marco_claro_no_la_barra_naranja() -> None:
    """Golden del menú del CFW 4.28 (medido el 06-12 en `runs/func-menu`, capturas del búfer real).

    La pestaña activa se marca con un marco claro en los bordes de su celda; la barra naranja de debajo
    del número subraya la **página**, así que contar naranja daba otra cosa (la versión anterior
    devolvía 3 y 2 para estas dos pantallas). `ui-menú-*.png` son las capturas tal cual.
    """
    datos = Path(__file__).parent / "data"
    assert C.pestana_resaltada(datos / "ui-menu-pestana-3.png") == 3   # aplicaciones
    assert C.pestana_resaltada(datos / "ui-menu-pestana-4.png") == 4   # reproducción
    assert C.pestana_resaltada(datos / "ui-disparo-428.png") is None   # vista en vivo: sin barra
    assert C.fila_resaltada(datos / "ui-menu-pestana-3.png") == (120, 133)


def test_la_celda_de_fn_se_lee_del_naranja_de_la_rejilla() -> None:
    """Golden del Fn del CFW 4.28 desde la vista en vivo (`runs/fn-vivo`, captura del búfer real).

    Fn **sí** abre desde la pantalla de disparo (la firma cambia), la celda seleccionada se pinta con el
    naranja de siempre y el rótulo de arriba («Cebra») también es naranja: por eso se cuenta solo por
    debajo de `y0`. En el menú y en la vista en vivo no hay rejilla, así que devuelve None.
    """
    datos = Path(__file__).parent / "data"
    assert C.celda_resaltada(datos / "ui-fn-428.png") == 1        # primera celda (flash)
    assert C.celda_resaltada(datos / "ui-menu-pestana-3.png") is None
    assert C.celda_resaltada(datos / "ui-disparo-428.png") is None


def test_listo_corta_por_reloj_y_lo_dice(tmp_path, monkeypatch):
    """Regresión 06-12: con un diálogo que reaparece (`Archivo base datos imag.`), `listo()` se iba a 10-12 min.

    Cada vuelta cuesta captura + OCR + espera; ahora hay un tope de reloj que deja
    `sesion.dialogos_incompletos = True` y vuelve, para que la aceptación lo diga en vez de colgarse.
    """
    from PIL import Image, ImageDraw

    png = tmp_path / "dlg.png"
    img = Image.new("RGB", (640, 480), (10, 10, 10))
    ImageDraw.Draw(img).rectangle((200, 400, 440, 440), fill=(190, 70, 20))   # botón de acción
    img.save(png)

    class Falsa:
        dialogos_incompletos = False
        veces = 0

        def captura(self, _ruta):
            self.veces += 1
            return png

        def tecla(self, *_a, **_k):
            pass

        def hmp(self, *_a, **_k):
            pass

    f = Falsa()
    t0 = time.monotonic()
    C.listo(f, tmp_path, tope_s=0.4, espera=0.05, espera_dialogo=0.05, espera_tecla=0.01)
    assert f.dialogos_incompletos is True
    assert time.monotonic() - t0 < 20, "el tope de reloj no corta"


def test_espera_pantalla_para_cuando_la_pantalla_se_queda_quieta(tmp_path):
    """`listo()` vuelve antes de que el userland acabe de pintar: pulsar entonces pierde la tecla.

    Medido el 06-12 (`runs/probe-menu`): la vista en vivo salía a medias y `m` no abría el MENÚ. Se
    espera a tres capturas idénticas seguidas, sin OCR, para no depender de lo que diga el texto.
    """
    import camara as C

    class Falsa:
        def __init__(self, dibujos):
            self.dibujos = list(dibujos)
            self.n = 0

        def captura(self, ruta):
            ruta.write_bytes(self.dibujos[min(self.n, len(self.dibujos) - 1)])
            self.n += 1
            return ruta

    f = Falsa([b"a", b"b", b"c", b"c", b"c", b"d"])
    C.espera_pantalla(f, tmp_path, quietas=3, tope=5, cada=0.01)
    assert f.n == 5, f"paramos en la tercera «c» (capturas: {f.n})"


def test_listo_baja_a_cancelar_solo_si_el_dialogo_lo_tiene(tmp_path: Path, monkeypatch) -> None:
    """Un diálogo con «Cancelar» sí necesita el «abajo» previo; uno de un solo botón, no.

    Medido el 06-12: el aviso «PlayMemories Home / www.sony.net/pm» trae solo «Aceptar» y el «abajo»
    dejaba el botón sin foco, con lo que ningún «Intro» lo cerraba (`runs/barrido-pp2`).
    """
    s = SesionGuionada(["viva", "Aviso con Cancelar", "viva", "viva", "viva", "viva"])
    monkeypatch.setattr(C, "texto", lambda *a, **k: "Aviso con Cancelar")
    C.listo(s, tmp_path, dialogos=1, espera=0, espera_dialogo=0, espera_tecla=0)
    assert s.teclas[:2] == ["down", "ret"], s.teclas
