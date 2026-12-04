"""F5 — pruebas del cliente RSP de la trampa de escritura (sin QEMU, con un gdbstub de mentira).

`scripts/gui/shutter_limit_watch.py` localiza el objeto de ajustes de la AE con un breakpoint en
`0x437aa45a` y descubre quién escribe `objeto+0x1448` con un *watchpoint* del gdbstub de QEMU. Estas
pruebas fijan tres cosas que, si se rompen, dejan la trampa inservible sin que se note hasta gastar una
sesión de emulador entera:

* el **protocolo**: trama `$…#cc`, acuse `+`, `Qqemu.PhyMemMode` antes de leer, `?` para sincronizar,
  `D` al soltar (si no se manda, QEMU deja la máquina parada: `gdb_chr_event` no reanuda al cerrar);
* la **decodificación** de la parada (`T05…;watch:…;`), de los registros y de la memoria física;
* el **flujo** de la trampa contra un `gdbstub` que responde como QEMU: breakpoint en el lector → `r5`
  = objeto → watchpoint → `pc` del escritor.

El `gdbstub` falso implementa el lado servidor de lo que usa el cliente (`?`, `Qqemu.PhyMemMode`,
`m`/`M`, `g`, `Z0`/`z0`, `Z2`/`z2`, `c`, `s`, `D`, `\\x03`), así que un error de trama o de orden se ve
como un fallo de prueba, no como un rato perdido del emulador.
"""
from __future__ import annotations

import struct
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts/gui"))

import shutter_limit_watch as W

AVCAM = ROOT / "analysis/rea-independent/input/av-cam.bin"
SALTAR = pytest.mark.skipif(not AVCAM.exists(), reason="requiere av-cam.bin (no versionado)")

OBJETO = 0x43C01000     # objeto de ajustes (VA): [AE+0x4ad0] apunta aquí
AE = 0x43C50000         # objeto de la AE (VA)
DESTINO = 0x43C02000    # bloque de exposición (`[AE]`), donde caen cmd+0x15c/+0x15e
ESCRITOR = 0x437B1234   # pc del escritor que la trampa debe encontrar (inventado a propósito)


class GdbstubFalso:
    """Lado servidor del RSP, lo justo para ejercitar el cliente (no es QEMU, es su contrato)."""

    def __init__(self, lecturas: int = 3, escrituras: int = 2, parle: bool = True):
        self.mem: dict[int, int] = {}          # memoria física dispersa (0 por defecto)
        self.regs = [0] * 16
        self.bp: set[int] = set()
        self.wp: set[int] = set()
        self.salida = bytearray()
        self.ordenes: list[str] = []
        self.lecturas = lecturas
        self.escrituras = escrituras
        self.parle = parle                     # si False, `?` no contesta señal (prueba de error)
        self.destacado = False
        self.cerrado = False
        self.par = (0x1101, 0x1180)            # lo que hay en `objeto+0x1448/+0x144a`
        self.par_nuevo = (0x1101, 0x1180)      # lo que escribe el `strh` simulado
        self._escribe(W.va_a_pa(OBJETO + W.OFF_PAR), struct.pack("<HH", *self.par))

    # ---------------------------------------------------------------- socket de mentira

    def settimeout(self, _t: float) -> None:  # el cliente lo llama solo si crea él el socket
        return None

    def setsockopt(self, *_a) -> None:
        return None

    def close(self) -> None:
        self.cerrado = True

    def recv(self, n: int) -> bytes:
        if not self.salida:
            raise TimeoutError("el gdbstub falso no tiene nada que contestar")
        trozo = bytes(self.salida[:n])
        del self.salida[:n]
        return trozo

    def sendall(self, datos: bytes) -> None:
        if datos == b"\x03":
            self._paquete("S02")
            return
        if datos in (b"+", b"-"):               # acuse del cliente; QEMU lo ignora aquí
            return
        assert datos[:1] == b"$" and datos[-3:-2] == b"#", datos
        if int(datos[-2:], 16) != sum(datos[1:-3]) & 0xFF:
            self._paquete("")                   # suma mala: QEMU pide reenvío con `-`
            self.salida[:0] = b"-"
            return
        self._orden(datos[1:-3].decode("latin-1"))

    # ---------------------------------------------------------------- implementación

    def _paquete(self, cuerpo: str) -> None:
        datos = cuerpo.encode("latin-1")
        self.salida += b"$" + datos + b"#" + f"{sum(datos) & 0xFF:02x}".encode()

    def _lee(self, pa: int, n: int) -> bytes:
        return bytes(self.mem.get(pa + i, 0) for i in range(n))

    def _escribe(self, pa: int, datos: bytes) -> None:
        for i, b in enumerate(datos):
            self.mem[pa + i] = b

    def _orden(self, cuerpo: str) -> None:
        self.ordenes.append(cuerpo)
        if cuerpo == "?":
            self._paquete("T05thread:01;" if self.parle else "")
        elif cuerpo.startswith("Qqemu.PhyMemMode:"):
            self._paquete("OK")
        elif cuerpo.startswith("m"):
            desde, largo = (int(x, 16) for x in cuerpo[1:].split(","))
            self._paquete(self._lee(desde, largo).hex())
        elif cuerpo.startswith("M"):
            cab, datos = cuerpo[1:].split(":")
            desde, largo = (int(x, 16) for x in cab.split(","))
            self._escribe(desde, bytes.fromhex(datos)[:largo])
            self._paquete("OK")
        elif cuerpo == "g":
            palabras = self.regs + [0] * 9 + [0x600001D3]   # r0…r15, hueco FPA (16…24), CPSR=25
            self._paquete(b"".join(struct.pack("<I", v) for v in palabras).hex())
        elif cuerpo.startswith("Z0"):
            self.bp.add(int(cuerpo.split(",")[1], 16))
            self._paquete("OK")
        elif cuerpo.startswith("z0"):
            self.bp.discard(int(cuerpo.split(",")[1], 16))
            self._paquete("OK")
        elif cuerpo.startswith("Z2"):
            self.wp.add(int(cuerpo.split(",")[1], 16))
            self._paquete("OK")
        elif cuerpo.startswith("z2"):
            self.wp.discard(int(cuerpo.split(",")[1], 16))
            self._paquete("OK")
        elif cuerpo == "c":
            self._continuar()
        elif cuerpo == "s":
            self._paso()
        elif cuerpo == "D":
            self.destacado = True
            self._paquete("OK")
        else:
            self._paquete("")

    def _continuar(self) -> None:
        if self.bp and W.PUNTO_LECTURA in self.bp and self.lecturas > 0:
            self.lecturas -= 1
            self.regs[15] = W.PUNTO_LECTURA
            self.regs[4] = AE
            self.regs[5] = OBJETO
            self.regs[13] = 0x43FFE000            # sp para el volcado de pila
            self._paquete("T05thread:01;")
            return
        if self.wp and self.escrituras > 0:
            self.escrituras -= 1
            self.regs[15] = ESCRITOR
            self.regs[14] = 0x437AA000
            self.regs[13] = 0x43FFE000
            self._paquete(f"T05thread:01;watch:{min(self.wp):x};")
            return
        # nada que pare: el cliente no debe quedarse esperando (QEMU no contesta)

    def _paso(self) -> None:
        """`s` ejecuta el `strh` que el watchpoint ha interceptado antes de escribir."""
        self._escribe(W.va_a_pa(OBJETO + W.OFF_PAR),
                      struct.pack("<HH", *self.par_nuevo))
        self.regs[15] += 2
        self._paquete("T05thread:01;")


class CamaraFalsa:
    """Lo único que la sonda pide a la cámara: captura y OCR (sin QEMU)."""

    def captura(self, ruta: Path) -> Path:
        ruta.parent.mkdir(parents=True, exist_ok=True)
        ruta.write_bytes(b"\x89PNG falso")
        return ruta

    def ocr(self, _ruta: Path) -> str:
        return "A EF1 24u FINE AUTO 30\" F-- 150"


def _rsp(stub: GdbstubFalso) -> W.Rsp:
    return W.Rsp(sock=stub, espera=5).conectar()


# --------------------------------------------------------------------- protocolo


def test_conectar_sincroniza_y_lee_la_memoria_en_fisico():
    """Al conectar: modo físico y `?` (QEMU para la máquina en `CHR_EVENT_OPENED`)."""
    stub = GdbstubFalso()
    rsp = _rsp(stub)
    assert stub.ordenes[:2] == ["Qqemu.PhyMemMode:1", "?"]
    stub._escribe(0x80000010, b"ABCD")
    assert rsp.memoria(0x80000010, 4) == b"ABCD"


def test_soltar_manda_D_para_que_qemu_reanude():
    """`D` (detach) reanuda la máquina; cerrar sin él la dejaba parada (fallo que esto evita)."""
    stub = GdbstubFalso()
    rsp = _rsp(stub)
    rsp.cerrar()
    assert "D" in stub.ordenes
    assert stub.destacado and stub.cerrado


def test_interrumpir_con_la_maquina_parada_no_espera_un_ctrl_c():
    """Medido: si ya está parada, QEMU no contesta al `Ctrl-C` del protocolo (costaba un `timeout`)."""
    stub = GdbstubFalso()
    rsp = _rsp(stub)
    antes = len(stub.ordenes)
    rsp.interrumpir()
    assert stub.ordenes[antes] == "?"          # se confirma con `?`, no se manda `\x03`
    assert rsp.parada


def test_interrumpir_con_la_maquina_corriendo_manda_ctrl_c():
    stub = GdbstubFalso()
    rsp = _rsp(stub)
    rsp.corre()
    assert not rsp.parada
    rsp.interrumpir()
    assert rsp.parada


def test_la_memoria_se_trocea_por_el_tope_del_paquete():
    """El stub rechaza lecturas por encima de su tope: el cliente trocea (1024 B por paquete)."""
    stub = GdbstubFalso()
    rsp = _rsp(stub)
    datos = bytes(range(256)) * 12                       # 3072 B
    stub._escribe(0x80100000, datos)
    assert rsp.memoria(0x80100000, len(datos)) == datos
    assert [o for o in stub.ordenes if o.startswith("m")] == ["m80100000,400", "m80100400,400", "m80100800,400"]


def test_registros_r0_r15_y_cpsr():
    stub = GdbstubFalso()
    rsp = _rsp(stub)
    stub.regs = [0x10 + i for i in range(16)]
    regs = rsp.registros()
    assert regs["r0"] == 0x10 and regs["r4"] == 0x14 and regs["pc"] == 0x1F
    assert regs["_palabras"] == 26
    assert regs["cpsr"] == 0x600001D3


@pytest.mark.parametrize("crudo,senal,direccion", [
    ("T05thread:01;", 5, None),
    ("T05thread:p1.2;watch:43c01448;", 5, 0x43C01448),
    ("T02", 2, None),
    ("W00", 0, None),
])
def test_desglose_de_la_parada(crudo, senal, direccion):
    d = W.desglosa_parada(crudo)
    assert d["senal"] == senal
    assert d.get("direccion") == direccion


def test_sin_respuesta_al_interrogante_es_error():
    """Si el stub no contesta `?`, no se puede seguir: mejor fallar claro que leer basura."""
    with pytest.raises(RuntimeError, match="no contestó"):
        _rsp(GdbstubFalso(parle=False))


# --------------------------------------------------------------------- flujo de la trampa


def test_la_trampa_encuentra_al_escritor(tmp_path: Path):
    """Breakpoint en el lector → `r5` = objeto → watchpoint sobre `+0x1448` → `pc` del escritor."""
    stub = GdbstubFalso()
    rsp = _rsp(stub)
    res = W._trampa(rsp, tmp_path, espera=5)
    assert res["objeto"] == f"{OBJETO:#x}"
    assert res["par_inicial"] == list(stub.par)
    assert res["impactos"], res
    primero = res["impactos"][0]
    assert primero["pc"] == f"{ESCRITOR:#x}"            # el pc del `strh`, no el de después
    assert primero["va_par"] == f"{OBJETO + W.OFF_PAR:#x}"
    assert primero["par_despues"] == list(stub.par_nuevo)   # tras el `s` se ve el valor escrito
    assert len(primero["codigo"]) == 0x840 * 2          # volcado del código alrededor del pc
    assert primero["pila"] and primero["pila_va"] == "0x43ffe000"
    # el watchpoint se quita al terminar (si no, la AE se para en bucle)
    assert stub.wp == set()
    # y no se deja ningún breakpoint al salir
    assert stub.bp == set()


def test_la_trampa_informa_si_el_watchpoint_no_dispara(tmp_path: Path):
    stub = GdbstubFalso(escrituras=0)
    rsp = _rsp(stub)
    res = W._trampa(rsp, tmp_path, espera=0.2)
    assert res["objeto"] == f"{OBJETO:#x}" and res["impactos"] == []


def test_muestras_por_modo_leen_los_tres_pares_y_el_tv_de_la_exposicion(tmp_path: Path):
    """Cada toma da los tres pares de `+0x1440` y el Tv (`cmd+0x15c/+0x15e`) del bloque de exposición."""
    stub = GdbstubFalso(lecturas=2)
    rsp = _rsp(stub)
    stub._escribe(W.va_a_pa(AE), struct.pack("<I", DESTINO))
    for puerta in range(3):                     # +0x1440 y sus dos parejas
        stub._escribe(W.va_a_pa(OBJETO + 0x1440 + 4 * puerta),
                      struct.pack("<HH", 0x1101 + puerta, 0x1180))
    stub._escribe(W.va_a_pa(DESTINO + W.OFF_TV_DEST), struct.pack("<HH", 0xFE, 0x1E))
    res = W._muestras_modo(rsp, CamaraFalsa(), tmp_path, "A", 2, sin_ocr=True)
    assert res["tomas"], res
    t = res["tomas"][0]
    assert t["r5_objeto"] == f"{OBJETO:#x}" and t["r4_ae"] == f"{AE:#x}"
    assert t["pares_1440"] == [0x1101, 0x1180, 0x1102, 0x1180, 0x1103, 0x1180]
    assert t["expo_tv"] == [0xFE, 0x1E]
    assert (tmp_path / "A.objeto.bin").exists() and (tmp_path / "A.expo.bin").exists()


def test_desfase_de_direccion_del_modelo():
    """El userland de BIONZ va con `+0x40000000` (medido en los volcados de F5): VA → PA."""
    assert W.va_a_pa(0x43EDF684) == 0x83EDF684


# --------------------------------------------------------------------- los bytes que usa la trampa


@SALTAR
def test_el_punto_de_lectura_es_el_que_declara_el_script():
    """`0x437aa45a` es `add.w r2, r5, #0x1440`: ahí `r5` es el objeto de ajustes y `r4` la AE."""
    import shutter_limit_scan as S

    datos = AVCAM.read_bytes()
    assert datos[0x437AA45A - 0x43541000:0x437AA45A - 0x43541000 + 4] == bytes.fromhex("05f5a252")
    linea = S.desensambla(datos, W.PUNTO_LECTURA, 4)[0]
    assert linea.endswith("add.w r2, r5, #0x1440"), linea


@SALTAR
def test_el_par_de_la_trampa_es_el_que_acaba_en_el_control_de_exposicion():
    """`+0x1448`/`+0x144a` → `cmd+0x15c`/`cmd+0x15e` (el Tv que lee el `EC`)."""
    import shutter_limit_scan as S

    datos = AVCAM.read_bytes()
    texto = " ".join(S.desensambla(datos, 0x437AA4B0, 0x14))
    for esperado in ("ldrh r0, [r2, #8]", "ldrh r2, [r2, #0xa]",
                     "strh.w r0, [r3, #0x15c]", "strh.w r2, [r3, #0x15e]"):
        assert esperado in texto, f"falta {esperado!r} en {texto!r}"
    assert W.OFF_PAR == 0x1448 and W.OFF_TV_DEST == 0x15C
