#!/usr/bin/env python3
"""F5 — trampa de escritura sobre el objeto de ajustes de la AE, con el gdbstub de QEMU.

Por qué existe: el Tv de la foto entra en el control de exposición por un único sitio —`FUN_437a9d30`
lee el par `(objeto+0x1448, objeto+0x144a)` y lo copia a `cmd+0x15c`/`cmd+0x15e` (`0x437aa4b0…bc`)—
pero **quién escribe ese par** no ha salido con ningún barrido estático (ni `imm 0x1448`, ni
`add #0x1440`/`#0x1400`, ni `strh` por registro). La vía que cierra el eslabón es dinámica: parar la
máquina con un *watchpoint* de 16 bits sobre `objeto+0x1448`, dejar correr la AE y leer el `pc` que
escribe, con su pila. `HMP` de QEMU no tiene watchpoints; el **gdbstub** sí (`Z2`/`z2`, TCG), y este
script lo maneja con un cliente RSP mínimo (sin depender de `gdb` en el host).

Cómo encuentra el objeto sin símbolos:

1. `Camara(extra=("-gdb", "tcp:127.0.0.1:PUERTO"))` — el arnés de SA-0 pasa sus `extra` a `run.sh`, que
   los añade al final de la línea de QEMU: no hay que tocar `run.sh` ni su API.
2. Breakpoint en `0x437aa45a` (`add.w r2, r5, #0x1440` dentro de `FUN_437a9d30`): ahí `r5` es el objeto
   de ajustes y `r4` el objeto de la AE (cuyo `+0x4ad0` guarda el puntero al de ajustes).
3. `Z2` sobre `objeto+0x1448` (4 B: cubre `+0x1448` y `+0x144a`), fuera el breakpoint, `c`, y a esperar
   el `T05…;watch:…;` que trae el `pc` del escritor.

Todo se guarda bajo la carpeta que se pasa: `trampa.json` (datos), `trampa.txt` (resumen), y los
volcados de los objetos de cada modo (`P.*.bin`, `A.*.bin`). Los registros y la memoria se leen en
**modo físico** (`Qqemu.PhyMemMode`), con el desfase medido del emulador `sony-a6000`
(`PA = VA + 0x40000000`, informe de la 1.ª sesión de F5).

Uso (siempre dentro del `bloqueo()` del arnés, que va dentro del script):

    P=/home/nicolas/Documents/a6000/sony-a6000-electronic-shutter/.venv/bin/python
    $P scripts/gui/shutter_limit_watch.py build/emu/SA4/f5-trampa [--muestras 12] [--sin-ocr]

Sin cámara real, sin flasheo: solo QEMU con la NAND sellada 4.25.
"""
from __future__ import annotations

import argparse
import json
import socket
import struct
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "build/emu425"), str(ROOT / "scripts/emu"), str(ROOT / "scripts"),
                str(ROOT / "scripts/gui")]

from harness import Camara, bloqueo
from shutter_limit_probe import despeja

PHP = 0x40000000            # VA del userland → PA en el modelo `sony-a6000` (medido, informe F5 1.ª sesión)
PUNTO_LECTURA = 0x437AA45A  # `add.w r2, r5, #0x1440`: r5 = objeto de ajustes, r4 = objeto de la AE
PUNTO_LLAMANTE = 0x437F8868  # `add.w r3, r4, #0x4a00` + `[r3,#0xd0]`: el objeto sale de `[r4+0x4ad0]`
PUNTOS = (PUNTO_LECTURA, PUNTO_LLAMANTE)
OFF_PAR = 0x1448            # primer tercio del par que consume el EC (`cmd+0x15c`/`+0x15e`)
OFF_TV_DEST = 0x15C         # destino del numerador en el bloque de exposición
MODOS = (("P", 3), ("A", 5), ("S", 4), ("M", 6))   # posiciones del dial del modelo `sony-a6000`
DIAL_A = 5


class Rsp:
    """Cliente mínimo del protocolo GDB remoto (RSP): memoria física, registros, breakpoints y watchpoints.

    No necesita `gdb` en el host. El transporte se puede inyectar (`sock=`) para probarlo sin QEMU: los
    tests le pasan un socket falso que devuelve paquetes ya escritos.
    """

    def __init__(self, host: str = "127.0.0.1", puerto: int = 0, espera: float = 60.0, sock=None):
        self.host, self.puerto, self.espera = host, puerto, espera
        self.sock = sock
        self.avisos: list[str] = []
        self.paquetes = 0
        self.parada = True          # QEMU para la máquina al aceptar la conexión (`CHR_EVENT_OPENED`)

    # ------------------------------------------------------------------ transporte

    def conectar(self) -> Rsp:
        if self.sock is None:
            self.sock = socket.create_connection((self.host, self.puerto), timeout=self.espera)
            self.sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            self.sock.settimeout(self.espera)
        # QEMU para la máquina al aceptar la conexión (`CHR_EVENT_OPENED` → `vm_stop`); `?` sincroniza
        # y confirma que estamos parados antes de tocar registros o memoria.
        self.phy_mem(True)
        parada = desglosa_parada(self.orden("?"))
        if "senal" not in parada:
            raise RuntimeError(f"el gdbstub no contestó al `?`: {parada.get('crudo')!r}")
        return self

    def cerrar(self) -> None:
        """Se suelta con `D` (detach): QEMU reanuda la máquina (`gdb_continue`). Cerrar sin `D` la deja
        parada, que fue el fallo a evitar."""
        if self.sock is None:
            return
        try:
            self.orden("D")
        except (OSError, TimeoutError):
            pass
        try:
            self.sock.close()
        finally:
            self.sock = None

    def _lee(self, n: int) -> bytes:
        out = b""
        while len(out) < n:
            trozo = self.sock.recv(n - len(out))
            if not trozo:
                raise ConnectionError("el gdbstub cerró la conexión")
            out += trozo
        return out

    def orden(self, cuerpo: str) -> str:
        """Envía un paquete `$cuerpo#cc` y devuelve el cuerpo de la respuesta (sin `$` ni suma)."""
        if self.sock is None:
            raise RuntimeError("Rsp.orden sin conectar")
        datos = cuerpo.encode()
        self.sock.sendall(b"$" + datos + b"#" + f"{sum(datos) & 0xFF:02x}".encode())
        self.paquetes += 1
        return self._recibe()

    def _recibe(self) -> str:
        while True:
            c = self._lee(1)
            if c == b"+":
                continue
            if c == b"-":
                raise OSError("el gdbstub pidió reenvío (`-`)")
            if c == b"$":
                break
        buf = bytearray()
        while True:
            c = self._lee(1)
            if c == b"#":
                break
            buf += c
        suma = self._lee(2)
        if suma.lower() != f"{sum(buf) & 0xFF:02x}".encode():
            self.avisos.append(f"suma de control mala en {bytes(buf)!r}")
        self.sock.sendall(b"+")
        return bytes(buf).decode("latin-1")

    def interrumpir(self) -> dict:
        """Para la máquina si está corriendo y devuelve la parada.

        Medido: si ya está parada, QEMU **no contesta** al `Ctrl-C` del protocolo (no hay parada nueva
        que anunciar) y esperar la respuesta costaba un `timeout`. Por eso se lleva el estado: cuando
        se sabe parada solo se confirma con `?`.
        """
        if self.parada:
            return desglosa_parada(self.orden("?"))
        self.sock.sendall(b"\x03")
        p = desglosa_parada(self._recibe())
        self.parada = True
        return p

    # ------------------------------------------------------------------ memoria y registros

    def phy_mem(self, activo: bool = True) -> str:
        return self.orden(f"Qqemu.PhyMemMode:{1 if activo else 0}")

    def memoria(self, pa: int, n: int, trozo: int = 1024) -> bytes:
        """Lee `n` bytes de la dirección **física** `pa` (troceado: el stub limita el paquete)."""
        out = bytearray()
        while len(out) < n:
            k = min(trozo, n - len(out))
            r = self.orden(f"m{pa + len(out):x},{k:x}")
            if not r or r[0] in "EW":
                raise OSError(f"lectura física fallida en {pa + len(out):#x} ({r!r})")
            out += bytes.fromhex(r)
        return bytes(out)

    def pon_memoria(self, pa: int, datos: bytes) -> str:
        return self.orden(f"M{pa:x},{len(datos):x}:{datos.hex()}")

    def registros(self) -> dict[str, int]:
        """`g` del ARM: r0…r15 y el CPSR (regnum 25, con el hueco de los FPA si el stub lo rellena)."""
        crudo = self.orden("g")
        datos = bytes.fromhex(crudo)
        palabras = len(datos) // 4
        nombres = [f"r{i}" for i in range(13)] + ["sp", "lr", "pc"]
        regs = {n: struct.unpack_from("<I", datos, i * 4)[0] for i, n in enumerate(nombres) if i < palabras}
        if palabras >= 26:
            regs["cpsr"] = struct.unpack_from("<I", datos, 25 * 4)[0]
        elif palabras >= 17:
            regs["cpsr"] = struct.unpack_from("<I", datos, 16 * 4)[0]
        regs["_palabras"] = palabras
        return regs

    # ------------------------------------------------------------------ breakpoints y watchpoints

    def break_pon(self, va: int, tipo: int = 2) -> str:
        return self.orden(f"Z0,{va:x},{tipo:x}")

    def break_quita(self, va: int, tipo: int = 2) -> str:
        return self.orden(f"z0,{va:x},{tipo:x}")

    def vigila_pon(self, va: int, n: int = 4) -> str:
        return self.orden(f"Z2,{va:x},{n:x}")

    def vigila_quita(self, va: int, n: int = 4) -> str:
        return self.orden(f"z2,{va:x},{n:x}")

    def continuar(self, espera: float | None = None) -> dict:
        """Sigue hasta la próxima parada. `espera` acota la espera de esta parada (socket)."""
        if espera is not None:
            self.sock.settimeout(espera)
        try:
            self.parada = False
            self.sock.sendall(b"$c#63")
            self.paquetes += 1
            p = desglosa_parada(self._recibe())
            self.parada = True
            return p
        except TimeoutError:
            self.parada = False                # no ha parado: sigue corriendo
            raise
        finally:
            if espera is not None:
                self.sock.settimeout(self.espera)

    def corre(self) -> None:
        """Deja la máquina corriendo sin esperar parada (y sin bloquear)."""
        self.sock.sendall(b"$c#63")
        self.paquetes += 1
        self.parada = False

    def paso(self) -> dict:
        self.sock.sendall(b"$s#73")
        self.paquetes += 1
        p = desglosa_parada(self._recibe())
        self.parada = True
        return p


def desglosa_parada(crudo: str) -> dict:
    """`T05thread:p1.2;watch:43edf684;` → `{'senal': 5, 'hilo': 'p1.2', 'watch': '43edf684', …}`.

    `direccion` es la del watchpoint que ha disparado (si lo hay) y `tipo_parada` su clase
    (`watch`=escritura, `rwatch`=lectura, `awatch`=acceso).
    """
    d: dict = {"crudo": crudo}
    if not crudo:
        return d
    clase, resto = crudo[0], crudo[1:]
    if clase in "TS":
        try:
            d["senal"] = int(resto[:2], 16)
        except ValueError:
            return d
        for campo in resto[2:].split(";"):
            if ":" in campo:
                k, v = campo.split(":", 1)
                d[k] = v
        for k in ("watch", "rwatch", "awatch"):
            if k in d:
                try:
                    d["direccion"] = int(d[k], 16)
                except ValueError:
                    pass
                d["tipo_parada"] = k
    elif clase in "WX":
        try:
            d["senal"] = int(resto[:2], 16)
        except ValueError:
            pass
    return d


def va_a_pa(va: int) -> int:
    """VA del userland → PA del modelo `sony-a6000` (desfase medido en los volcados de F5)."""
    return va + PHP


def par_de(datos: bytes, off: int = OFF_PAR) -> tuple[int, int]:
    """Los dos enteros de 16 bits del par `(off, off+2)` de un volcado del objeto de ajustes."""
    if len(datos) < off + 4:
        return (0, 0)
    return struct.unpack_from("<HH", datos, off)


def lee_tolerante(rsp: Rsp, pa: int, n: int, trozo: int = 1024) -> bytes:
    """Como `Rsp.memoria`, pero se queda con lo que ha podido leer si el trozo siguiente falla.

    Los objetos son de montón y su tamaño no se conoce a priori: pedir de más puede caer en una página
    sin mapear. Lo importante es no perder el volcado entero por el último trozo.
    """
    out = bytearray()
    while len(out) < n:
        k = min(trozo, n - len(out))
        try:
            out += rsp.memoria(pa + len(out), k)
        except OSError:
            break
    return bytes(out)


def objeto_de(rsp: Rsp, regs: dict) -> tuple[int, int]:
    """(objeto de ajustes, objeto de la AE) desde los registros de un impacto en cualquier puerta.

    En `0x437aa45a` el objeto está en `r5`; en `0x437f8868` hay que leer el puntero `[r4+0x4ad0]` (es el
    camino que documenta el traspaso: `0x437f886c: ldr.w r2,[r3,#0xd0]` con `r3 = r4+0x4a00`).
    """
    ae = regs.get("r4", 0)
    if regs.get("pc", 0) == PUNTO_LLAMANTE and ae:
        try:
            return struct.unpack("<I", rsp.memoria(va_a_pa(ae + 0x4AD0), 4))[0], ae
        except OSError:
            return 0, ae
    return regs.get("r5", 0), ae


def campos_ajustes(rsp: Rsp, objeto: int, completo: bool = False) -> dict:
    """Los tres pares de `objeto+0x1440` (y el objeto entero si `completo`).

    Los pares son 16 bits: `+0x1440`→`cmd+0x154`, `+0x1444`→`+0x158`, `+0x1448`→`+0x15c` (y sus
    denominadores a `+0x156/+0x15a/+0x15e`), según `FUN_437a9d30` en `0x437aa49c…0x437aa4bc`.
    """
    bloque = rsp.memoria(va_a_pa(objeto + 0x1440), 0x60)
    out: dict = {"pares_1440": list(struct.unpack_from("<HHHHHH", bloque, 0)),
                 "par": list(struct.unpack_from("<HH", bloque, 8))}
    if completo:
        out["objeto"] = lee_tolerante(rsp, va_a_pa(objeto), 0x1800)
    return out


def resumen_toma(rsp: Rsp, regs: dict, completo: bool = False) -> tuple[dict, dict]:
    """Una toma en `0x437aa45a`: bases (AE, objeto de ajustes y bloque de exposición), pares y Tv.

    Devuelve `(resumen, volcados)`; los volcados solo traen datos la primera vez de cada modo.
    """
    objeto, ae = objeto_de(rsp, regs)             # según la puerta que haya disparado
    out_pc = regs.get("pc", 0)
    volcados: dict[str, bytes] = {}
    out = {"pc": f"{out_pc:#x}", "r4_ae": f"{ae:#x}", "r5_objeto": f"{objeto:#x}",
           "lr": f"{regs.get('lr', 0):#x}", "sp": f"{regs.get('sp', 0):#x}"}
    try:
        destino = struct.unpack("<I", rsp.memoria(va_a_pa(ae), 4))[0] if ae else 0
        out["destino"] = f"{destino:#x}"
        campos = campos_ajustes(rsp, objeto, completo)
        out.update({k: v for k, v in campos.items() if k != "objeto"})
        if completo:
            volcados["objeto"] = campos["objeto"]
            volcados["ae"] = lee_tolerante(rsp, va_a_pa(ae), 0x5000)   # objeto de la AE (lleva +0x4ad0)
            if len(volcados["ae"]) >= 0x4AD4:
                out["4ad0"] = f"{struct.unpack_from('<I', volcados['ae'], 0x4AD0)[0]:#x}"
        if destino:
            expo = lee_tolerante(rsp, va_a_pa(destino), 0x180)
            volcados["expo"] = expo
            if len(expo) >= OFF_TV_DEST + 4:
                out["expo_tv"] = list(struct.unpack_from("<HH", expo, OFF_TV_DEST))
    except (OSError, KeyError, struct.error) as e:
        out["lectura_error"] = repr(e)
    return out, volcados


def _muestras_modo(rsp: Rsp, c: Camara, carpeta: Path, modo: str, muestras: int,
                   sin_ocr: bool) -> dict:
    """Gira el dial, hace captura/OCR y toma `muestras` impactos en el lector del par."""
    res: dict = {"modo": modo}
    rsp.interrumpir()
    png = c.captura(carpeta / f"{modo}.png")
    res["png"] = str(png)
    if not sin_ocr:
        try:
            res["ocr"] = c.ocr(png)
            (carpeta / f"{modo}.txt").write_text(res["ocr"])
        except (OSError, ValueError, KeyError) as e:   # el OCR no es imprescindible para la trampa
            res["ocr_error"] = repr(e)
    puestas = [pt for pt in PUNTOS if rsp.break_pon(pt) == "OK"]
    if not puestas:
        res["error"] = "el gdbstub no aceptó ningún breakpoint"
        return res
    res["puertas"] = [f"{pt:#x}" for pt in puestas]
    tomas: list[dict] = []
    for i in range(muestras):
        try:
            parada = rsp.continuar(espera=45 if i == 0 else None)
        except TimeoutError:
            if i == 0:                          # un reintento: la AE puede estar en otra fase
                try:
                    parada = rsp.continuar(espera=45)
                except TimeoutError:
                    res["error"] = "el breakpoint del lector no se alcanzó a tiempo"
                    break
            else:
                res["error"] = "el breakpoint del lector no se alcanzó a tiempo"
                break
        if "senal" not in parada:
            res["error"] = f"parada inesperada: {parada.get('crudo')!r}"
            break
        regs = rsp.registros()
        if regs.get("pc") not in PUNTOS and not res.get("aviso_pc"):
            res["aviso_pc"] = f"pc={regs.get('pc', 0):#x} (se esperaba alguna de {PUNTOS})"
        toma, volcados = resumen_toma(rsp, regs, completo=(i == 0))
        tomas.append(toma)
        for k, v in volcados.items():              # solo la primera toma trae volcados
            (carpeta / f"{modo}.{k}.bin").write_bytes(v)
    res["tomas"] = tomas
    for pt in puestas:
        rsp.break_quita(pt)
    return res


def _trampa(rsp: Rsp, carpeta: Path, espera: float, tope: int = 4) -> dict:
    """Watchpoint de 16 bits sobre `objeto+0x1448`: quién escribe el par y con qué pila."""
    res: dict = {"objeto": None, "impactos": []}
    rsp.interrumpir()
    puestas = [pt for pt in PUNTOS if rsp.break_pon(pt) == "OK"]
    if not puestas:
        res["error"] = "el gdbstub no aceptó ningún breakpoint"
        return res
    res["puertas"] = [f"{pt:#x}" for pt in puestas]
    parada: dict = {}
    for intento in range(2):
        try:
            parada = rsp.continuar(espera=45)
            break
        except TimeoutError:
            if intento:
                res["error"] = "el breakpoint del lector no se alcanzó a tiempo"
                return res
    if "senal" not in parada:
        res["error"] = f"sin impacto en el lector: {parada.get('crudo')!r}"
        return res
    regs = rsp.registros()
    objeto, ae = objeto_de(rsp, regs)
    res["puerta"] = f"{regs.get('pc', 0):#x}"
    res["objeto"] = f"{objeto:#x}"
    res["r4_ae"] = f"{ae:#x}"
    for pt in puestas:
        rsp.break_quita(pt)
    if not objeto:
        res["error"] = "objeto = 0 en la puerta"
        return res
    if rsp.vigila_pon(objeto + OFF_PAR, 4) != "OK":
        res["error"] = "el gdbstub no aceptó el watchpoint"
        return res
    try:
        res["par_inicial"] = campos_ajustes(rsp, objeto)["par"]
    except OSError:
        res["par_inicial"] = [0, 0]
    fin = time.monotonic() + espera
    while len(res["impactos"]) < tope and time.monotonic() < fin:
        try:
            parada = rsp.continuar()
        except TimeoutError:
            res["avisos"] = res.get("avisos", []) + ["el watchpoint no disparó en el tiempo de espera"]
            break
        if "senal" not in parada:
            res.setdefault("avisos", []).append(f"parada sin señal: {parada.get('crudo')!r}")
            break
        if parada.get("tipo_parada") != "watch":
            res["avisos"] = res.get("avisos", []) + [f"parada que no es del watchpoint: {parada.get('crudo')!r}"]
            continue
        regs = rsp.registros()
        pc = regs.get("pc", 0)
        impacto: dict = {"pc": f"{pc:#x}", "va_par": f"{objeto + OFF_PAR:#x}"}
        try:
            impacto["codigo"] = lee_tolerante(rsp, va_a_pa(pc - 0x800), 0x840).hex()
        except OSError as e:
            impacto["codigo_error"] = repr(e)
        try:
            impacto["pila"] = lee_tolerante(rsp, va_a_pa(regs["sp"]), 0x200).hex()
            impacto["pila_va"] = f"{regs['sp']:#x}"
        except OSError as e:
            impacto["pila_error"] = repr(e)
        impacto["regs"] = {k: f"{v:#x}" for k, v in regs.items() if k != "_palabras"}
        # `s` ejecuta la instrucción que escribe (el watchpoint salta antes) y deja ver el valor nuevo.
        parada2 = rsp.paso()
        impacto["paso"] = parada2.get("crudo", "")
        try:
            impacto["par_despues"] = campos_ajustes(rsp, objeto)["par"]
        except OSError:
            pass
        res["impactos"].append(impacto)
        if len(res["impactos"]) >= 2 and len({i["pc"] for i in res["impactos"]}) == 1:
            break                                   # siempre el mismo escritor: no hace falta más
    rsp.vigila_quita(objeto + OFF_PAR, 4)
    return res


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("carpeta", nargs="?", default=str(ROOT / "build/emu/SA4/f5-trampa"), type=Path)
    ap.add_argument("--muestras", type=int, default=6, help="impactos en el lector por modo")
    ap.add_argument("--espera-vigilancia", type=float, default=90.0, help="s de espera del watchpoint")
    ap.add_argument("--espera-modo", type=float, default=8.0, help="s tras girar el dial")
    ap.add_argument("--puerto", type=int, default=0, help="puerto del gdbstub (0 = uno libre)")
    ap.add_argument("--sin-ocr", action="store_true")
    ap.add_argument("--lente", default="ekit", help="objetivo emulado (-M sony-a6000,lens=…); '' ninguno")
    a = ap.parse_args(argv[1:])
    carpeta = a.carpeta.resolve()
    carpeta.mkdir(parents=True, exist_ok=True)
    puerto = a.puerto or _puerto_libre()
    res: dict = {"carpeta": str(carpeta), "puerto": puerto, "punto_lectura": f"{PUNTO_LECTURA:#x}",
                 "off_par": f"{OFF_PAR:#x}", "desfase_pa": f"{PHP:#x}", "modos": {}, "trampa": {},
                 "empezado": time.strftime("%Y-%m-%d %H:%M:%S")}
    with bloqueo(), Camara(carpeta / "p0", sd=False, lente=(a.lente or None),
                           extra=("-gdb", f"tcp:127.0.0.1:{puerto}")) as c:
        falta = c.arranque - (time.monotonic() - c.t0)
        if falta > 0:
            time.sleep(falta)                       # 150 s medidos hasta live view: no se acorta
        res["pantalla"] = despeja(c, carpeta)
        res["lente"] = a.lente
        try:
            res["tramas_lente"] = c.tramas_lente()
        except (OSError, KeyError, ValueError) as e:
            res["tramas_lente_error"] = repr(e)
        rsp = Rsp(puerto=puerto, espera=120).conectar()
        try:   # los fallos se anotan y se guardan igualmente las tomas ya hechas
            for modo, dial in MODOS:
                c.sesion.hmp(f"qom-set /machine mode-dial {dial}")
                time.sleep(a.espera_modo)
                res["modos"][modo] = _muestras_modo(rsp, c, carpeta, modo, a.muestras, a.sin_ocr)
                rsp.corre()                          # la cámara sigue viva para el siguiente modo
            c.sesion.hmp(f"qom-set /machine mode-dial {DIAL_A}")
            time.sleep(a.espera_modo)
            png = c.captura(carpeta / "A-vigilancia.png")
            if not a.sin_ocr:
                try:
                    res["trampa"]["ocr"] = c.ocr(png)
                except (OSError, ValueError, KeyError) as e:
                    res["trampa"]["ocr_error"] = repr(e)
            res["trampa"].update(_trampa(rsp, carpeta, a.espera_vigilancia))
        except (OSError, TimeoutError, RuntimeError, KeyError) as e:
            res["error"] = f"{type(e).__name__}: {e}"
        finally:
            res["avisos_rsp"] = rsp.avisos
            res["paquetes"] = rsp.paquetes
            rsp.cerrar()
        res["fin"] = time.strftime("%Y-%m-%d %H:%M:%S")
    (carpeta / "trampa.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))
    (carpeta / "trampa.txt").write_text(_texto(res))
    print(_texto(res))
    return 0


def _puerto_libre() -> int:
    """Un puerto TCP libre en 127.0.0.1 (el gdbstub lo abre QEMU al arrancar)."""
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _texto(res: dict) -> str:
    """Resumen legible de la sesión (lo que se lee al terminar, sin abrir el JSON)."""
    lineas = [f"F5 trampa — {res.get('empezado')} → {res.get('fin', '?')}",
              f"pantalla: {res.get('pantalla', '')[:100]}", ""]
    for modo, m in res.get("modos", {}).items():
        lineas.append(f"== modo {modo}  ({m.get('png', '?')})")
        if "ocr" in m:
            lineas.append(f"   OCR: {' / '.join(x for x in m['ocr'].splitlines() if x.strip())[:220]}")
        for k in ("error", "aviso_pc"):
            if k in m:
                lineas.append(f"   {k}: {m[k]}")
        for i, t in enumerate(m.get("tomas", [])[:4]):
            lineas.append(f"   [{i}] objeto={t['r5_objeto']} ae={t['r4_ae']} 4ad0={t.get('4ad0')} "
                          f"pares={t.get('pares_1440')} expo_tv={t.get('expo_tv')}")
    t = res.get("trampa", {})
    lineas += ["", f"== trampa: objeto={t.get('objeto')} par_inicial={t.get('par_inicial')}"]
    for k in ("error", "avisos"):
        if k in t:
            lineas.append(f"   {k}: {t[k]}")
    for i, h in enumerate(t.get("impactos", [])):
        lineas.append(f"   impacto {i}: pc={h['pc']} par_despues={h.get('par_despues')} "
                      f"lr={h.get('regs', {}).get('lr')}")
    return "\n".join(lineas) + "\n"


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
