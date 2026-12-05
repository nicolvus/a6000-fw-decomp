#!/usr/bin/env python3
"""SA-0 — arnés de la máquina completa (CFW 4.28): **un QEMU a la vez** y una cámara emulada con API.

Todo el equipo lo usa así (contrato de `build/EQUIPO-CFW428.md`):

```python
from pathlib import Path
from harness import bloqueo, Camara          # sys.path: build/emu425 y scripts/emu

with bloqueo():                              # flock exclusivo del emulador (15 GB de RAM, 1 QEMU)
    with Camara(Path("build/emu/SA1"), sd=False) as c:   # NAND sellada 4.25 por defecto
        c.listo()                            # espera el arranque y acepta los diálogos de primera vez
        c.tecla("m"); c.tecla("down"); c.tecla("ret")
        c.captura("menu.png")                # -> build/emu/SA1/menu.png
        n = c.capturas()                     # nº de JPEG en la SD emulada (0 si sd=False)
        v = c.backup(0x107021A)              # bytes de la propiedad del Backup
        t = c.tramas_lente()                 # tramas del bus cuerpo→objetivo (0x1D = paso de enfoque)
        c.apaga(); c.enciende()              # apagado normal (palanca) y arranque nuevo
```

Decisiones que fija este arnés:

* **`bloqueo()`** da una **plaza** del emulador: hasta `A6000_EMU_SLOTS` (2 por defecto) QEMU a la vez,
  con un `flock` por plaza (`~/.cache/a6000-emu/completo/emu.lock.0`, `.1`) y turno por cola de tickets
  en `cola/` para que nadie se muera de hambre. La plaza 1 en adelante exige `MemAvailable ≥ 1500 MiB`.
  Tope de espera: `A6000_EMU_ESPERA` (3600 s) y, al agotarse, `TimeoutError` con el estado de las plazas.
  `estado()` (y `harness.py estado`) dice quién ocupa cada plaza y qué sesiones hay vivas.
* **`Camara`** copia la NAND a su carpeta (`cp --reflink=auto`: la sellada no se toca), crea la SD si
  se pide (`sd=True`, imagen dispersa de 4 GiB, `completa.sd_crea`), arranca `Sesion` y para el QEMU
  al salir del `with`. Los `qemu.log` de cada ciclo de alimentación se conservan (`qemu-1.log`, …) y
  `qemu_log()` los devuelve todos juntos, que es de donde leen `dmesg`/`tramas_lente`.
* **`listo()`** espera `A6000_ARRANQUE` segundos (piso: 150 medidos hasta live view) y deja que
  `camara.listo` acepte los diálogos de primera vez **cuando el diálogo ya está en pantalla** (el de
  área/fecha/hora de una NAND sin reloj se cierra con «abajo»+«Intro», que es cuando el foco puede ir a
  «Cancelar»; pulsar «abajo» antes de que exista abre el ajuste de fecha y deja la sesión dando vueltas).
  Devuelve cuántos aceptó y deja su OCR en `dialogos_ocr`.
* **Contador de capturas** (`capturas()`): nº de `.JPG/.JPEG/.ARW` de `DCIM/` en la SD emulada; sin
  SD no hay tarjeta donde escribir y devuelve 0 (la cámara real tampoco guarda sin tarjeta).
* **`backup(id)`**: bytes de la propiedad del Backup que el userland tiene en RAM. La tabla se
  localiza comprobando la cabecera BK4 en `0x82EC0000` (la PA que el propio fichero lleva en su
  primera palabra; medido en 31 volcados de cámara y en el emulador,
  `reports/emu-wbi-100/tema-06-backup.md` §1). Detalle del formato y del lector en
  `scripts/emu/camara.py`; comprobado contra el menú con `0x1070107` (Film) y `0x107021A` (Grano).
* **`tramas_lente()`**: tramas `F0` del bus de la montura. Con `A6K_LENS_LOG=1` el modelo de objetivo
  del emulador imprime la trama entera en hexa (parche `scripts/emu/maquina/152-lente-trama-log.patch`)
  y se ve el argumento (paso s16 si el comando es `0x1D`); sin el parche queda el evento de traza
  `a6k_lens_frame` (longitud, tipo, `b4` e id del primer bloque, sin datos).

Uso directo:

```bash
P=/home/nicolas/Documents/a6000/sony-a6000-electronic-shutter/.venv/bin/python
$P build/emu425/harness.py humo build/emu/SA0          # prueba de humo (~4 min)
$P build/emu425/harness.py humo build/emu/SA0 --sd
```
"""
from __future__ import annotations

import fcntl
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Self

RAIZ = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(RAIZ / "scripts"), str(RAIZ / "scripts/emu"), str(RAIZ / "build/emu425")]

import camara as C  # scripts/emu/camara.py: Backup, contador de capturas, tramas de lente
import completa as K  # scripts/emu/completa.py: Sesion, listo, sd_crea, sd_lista

CACHE = Path(os.environ.get("A6000_COMPLETO") or
             Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "a6000-emu/completo")
BLOQUEO = CACHE / "emu.lock"
NAND_SELLADA = RAIZ / "build/emu425/escalera/escalera.nand"   # 4.25 sellada por la escalera (live view OK)
ARRANQUE = float(os.environ.get("A6000_ARRANQUE") or 150)    # s hasta live view (medido, ver informe)
DIALOGOS = int(os.environ.get("A6000_DIALOGOS") or 4)        # diálogos de primera vez de una NAND sin pila


COLA = CACHE / "cola"          # tickets de espera (uno por proceso que quiere una plaza)
REGISTRO = CACHE / "sesiones"  # un ESTADO.json por sesión, esté donde esté su carpeta
PLAZAS = int(os.environ.get("A6000_EMU_SLOTS") or os.environ.get("A6000_EMU_PLAZAS") or 2)
MB_MINIMOS = 1500             # MiB disponibles para abrir la segunda plaza (medido, ver docstring)


def plaza(i: int, ruta: Path = BLOQUEO) -> Path:
    """Fichero de la plaza `i`: `emu.lock.0`, `emu.lock.1`…"""
    return ruta.with_name(f"{ruta.name}.{i}")


def duenyo(ruta: Path) -> str:
    """Quién tiene una plaza según el contenido de su fichero ('' si está libre)."""
    try:
        return ruta.read_text().strip() or "(vacío)"
    except OSError:
        return "(libre)"


def memoria_disponible_mib() -> float:
    """RAM disponible del sistema en MiB (`MemAvailable` de /proc/meminfo); inf si no existe."""
    try:
        for linea in Path("/proc/meminfo").read_text().splitlines():
            if linea.startswith("MemAvailable:"):
                return int(linea.split()[1]) / 1024
    except OSError:
        pass
    return float("inf")


def _pid_vivo(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


VIDA_AVISO = float(os.environ.get("A6000_PLAZA_AVISO") or 2700)   # s: se avisa de una plaza tan larga
VIDA_TICKET = float(os.environ.get("A6000_TICKET_VIDA") or 3900)   # s: por encima de A6000_EMU_ESPERA


def _poda() -> None:
    """Borra los tickets que ya no representan a nadie.

    El pid no basta: el sistema lo recicla y un ticket viejo de un proceso muerto cuyo pid se reutilizó
    quedaba vivo para siempre y **bloqueaba la cola entera** (`_por_delante` nunca bajaba de las plazas;
    medido el 03-12-2026: cuatro agentes esperando 12 min con las dos plazas libres). Por eso manda la
    edad: un ticket no vive más que el tope de espera.
    """
    COLA.mkdir(parents=True, exist_ok=True)
    ahora = time.time()
    for v in COLA.glob("*.ticket"):
        try:
            creado, pid = v.stem.split("-")[:2]        # "<ns>-<pid>.ticket": el sufijo no es del pid
            edad = ahora - int(creado) / 1e9
            pid = int(pid)
        except (IndexError, ValueError):
            v.unlink(missing_ok=True)
            continue
        if edad > VIDA_TICKET or not _pid_vivo(pid):
            v.unlink(missing_ok=True)


def _ticket() -> Path:
    """Ticket propio en la cola (nombre ordenable por tiempo: es el turno)."""
    _poda()
    t = COLA / f"{time.time_ns():020d}-{os.getpid()}.ticket"
    t.touch()
    return t


def _por_delante(t: Path) -> int:
    """Cuántos tickets esperan antes del mío (los más antiguos primero)."""
    return sum(1 for v in COLA.glob("*.ticket") if v.name < t.name)


def _suelta(f) -> None:
    try:
        fcntl.flock(f.fileno(), fcntl.LOCK_UN)
    finally:
        f.close()


_POSEIDAS: dict[str, tuple[Path, int]] = {}   # plaza que ya tiene este proceso: str(ruta) -> (plaza, hondura)


@contextmanager
def bloqueo(espera: float | None = None, ruta: Path = BLOQUEO, plazas: int | None = None,
            reentrante: bool = True):
    """Plaza del emulador: hasta `plazas` QEMU a la vez, con turno por cola de tickets.

    Medido el 03-12-2026 en esta máquina: un QEMU de la cámara ocupa **1,4–1,6 GB de RSS** (RAM 1 GiB
    del invitado + TCG) y satura un núcleo. Con 15 GB totales y el resto de agentes en marcha, **dos
    plazas son seguras** (≈3 GB de QEMU) y **tres no** (≈4,5 GB y tres núcleos, además de la copia de
    513 MiB de NAND y la SD de 4 GiB dispersa por sesión). Por eso, además del flock por plaza, la
    plaza 1 en adelante exige `MemAvailable ≥ 1500 MiB`: si el sistema está justo, la segunda espera.

    Reparto: cada proceso que quiere turno deja un ticket en `cola/` (nombre = nanosegundos + pid, así
    que ordena por llegada); solo se toma una plaza libre si no hay `plazas` tickets más antiguos
    esperando. Sin esto, el sondeo de `flock` dejaba a un agente sin turno mientras otros entraban y
    salían (medido: SA-4 esperó tres veces 10 min).

    `espera` es el tope de la cola en segundos (`A6000_EMU_ESPERA`, 3600 por defecto); al agotarse
    lanza `TimeoutError` con el estado de las plazas. Devuelve el fichero de la plaza tomada.

    **Es reentrante por proceso**: si el proceso ya tiene plaza, un `bloqueo()` anidado devuelve la
    misma y no pide turno. Sin esto, un guion que prepara el emulador (`prepara_emu.main`) dentro de su
    propia plaza se quedaba esperando a sí mismo hasta una hora **sin soltar el QEMU que ya tenía**:
    medido el 03-12-2026 en `estado()`, un proceso con la plaza 0 tomada desde las 22:24 tenía además un
    ticket esperando 12 min, y con él paradas las dos plazas y la cola entera.
    `reentrante=False` desactiva esa comodidad: solo lo usan las pruebas, para hacer de segundo
    pretendiente dentro del mismo proceso y comprobar que el flock y el turno funcionan.
    """
    clave = str(ruta)
    if reentrante and clave in _POSEIDAS:      # anidado: la plaza ya es mía
        mi_plaza, hondura = _POSEIDAS[clave]
        _POSEIDAS[clave] = (mi_plaza, hondura + 1)
        try:
            yield mi_plaza
        finally:
            p_actual, h = _POSEIDAS[clave]
            if h <= 1:
                del _POSEIDAS[clave]
            else:
                _POSEIDAS[clave] = (p_actual, h - 1)
        return
    n = PLAZAS if plazas is None else int(plazas)
    tope = float(os.environ.get("A6000_EMU_ESPERA") or 3600) if espera is None else float(espera)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    mi_ticket = _ticket()
    t0 = time.monotonic()
    f = None
    tomada = None
    try:
        while True:
            _poda()                                  # un ticket huérfano no puede bloquear la cola
            for i in range(n):
                p = plaza(i, ruta)
                if i and memoria_disponible_mib() < MB_MINIMOS:
                    continue                       # sin RAM para otra cámara: esta plaza no se toca
                fh = p.open("a+")
                try:
                    fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError:
                    fh.close()
                    continue
                if _por_delante(mi_ticket) < n:    # me toca: nadie con más derecho espera
                    f, tomada = fh, p
                    break
                _suelta(fh)                        # libre, pero hay cola por delante: no me cuelo
            if tomada is not None:
                if t0 and time.monotonic() - t0 > 3:
                    print(f"emu: plaza {tomada.name} tras {time.monotonic() - t0:.0f} s de cola", flush=True)
                break
            if time.monotonic() - t0 > tope:
                estado_txt = ", ".join(f"{plaza(i, ruta).name}={duenyo(plaza(i, ruta)) or 'libre'}"
                                       for i in range(n))
                raise TimeoutError(f"emu: sin plaza tras {tope:.0f} s ({estado_txt}); "
                                   f"{_por_delante(mi_ticket)} en cola; sube A6000_EMU_ESPERA")
            time.sleep(1.5)
        f.seek(0)
        f.truncate()
        f.write(f"pid {os.getpid()} desde {time.strftime('%Y-%m-%d %H:%M:%S')}"
                f" agente {os.environ.get('A6000_AGENTE', '?')}\n")
        f.flush()
        if reentrante:
            _POSEIDAS[clave] = (tomada, 1)
        yield tomada
    finally:
        if reentrante:
            _POSEIDAS.pop(clave, None)
        mi_ticket.unlink(missing_ok=True)
        if f is not None:
            try:
                f.seek(0)
                f.truncate()
                f.flush()
            finally:
                _suelta(f)


def _edad_duenyo(quien: str) -> float:
    """Segundos que lleva tomada una plaza según su fichero (`pid N desde <fecha> <hora> agente X`)."""
    m = re.search(r"desde (\d{4}-\d{2}-\d{2}) (\d{2}:\d{2}:\d{2})", quien or "")
    if not m:
        return 0.0
    try:
        cuando = time.mktime(time.strptime(f"{m.group(1)} {m.group(2)}", "%Y-%m-%d %H:%M:%S"))
    except ValueError:
        return 0.0
    return max(0.0, time.time() - cuando)


def _agente(pid: int) -> str:
    """Agente dueño de un pid, leído de `A6000_AGENTE` en su entorno ('' si no se puede)."""
    try:
        datos = Path(f"/proc/{pid}/environ").read_bytes()
    except OSError:
        return ""
    for trozo in datos.split(b"\0"):
        if trozo.startswith(b"A6000_AGENTE="):
            return trozo.split(b"=", 1)[1].decode("utf-8", "replace")
    return ""


def _cola() -> list[dict]:
    """Tickets en espera, en orden de turno, con pid, agente y segundos esperando.

    Sirve para contestar «¿quién está esperando y desde cuándo?» sin adivinar con `ps`: los tickets se
    llaman `<nanosegundos>-<pid>.ticket`, así que el orden del nombre es el turno.
    """
    fuera = []
    for i, v in enumerate(sorted(COLA.glob("*.ticket")), 1):
        try:
            ns, pid = v.stem.split("-")[:2]
            espera = time.time() - int(ns) / 1e9
        except (IndexError, ValueError):
            continue
        fuera.append({"turno": i, "pid": int(pid), "agente": _agente(int(pid)),
                      "espera_s": round(espera)})
    return fuera


def estado(ruta: Path = BLOQUEO, plazas: int | None = None) -> dict:
    """Quién ocupa cada plaza y qué sesiones hay en marcha (para no adivinar mirando `ps`).

    Poda los tickets huérfanos antes de contarlos (`_poda`), así que lo que se ve es la cola real: el
    03-12-2026 hubo que borrar dos a mano para desbloquear a cuatro agentes. También avisa
    (`plazas_largas`) de una plaza tomada desde hace más de `VIDA_AVISO` segundos, que es la otra forma
    de quedarse sin turno: un proceso que se cuelga con el flock en la mano.
    """
    _poda()
    n = PLAZAS if plazas is None else int(plazas)
    fuera = {"plazas": {}, "memoria_mib": round(memoria_disponible_mib(), 1), "en_cola": 0, "sesiones": []}
    for i in range(n):
        p = plaza(i, ruta)
        fh = p.open("a+") if p.exists() or i == 0 else None
        ocupada = False
        if fh is not None:
            try:
                fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
            except BlockingIOError:
                ocupada = True
            fh.close()
        fuera["plazas"][p.name] = {"ocupada": ocupada, "quien": duenyo(p) if ocupada else ""}
    fuera["en_cola"] = len(list(COLA.glob("*.ticket"))) if COLA.exists() else 0
    fuera["cola"] = _cola()
    fuera["plazas_largas"] = [n for n, v in fuera["plazas"].items()
                              if v["ocupada"] and _edad_duenyo(v["quien"]) > VIDA_AVISO]
    vistos = set()
    for e in sorted(REGISTRO.glob("*.json")) if REGISTRO.exists() else []:
        try:
            d = json.loads(e.read_text())
        except (OSError, ValueError):
            continue
        if d.get("carpeta") in vistos or not _pid_vivo(int(d.get("pid") or 0)):
            e.unlink(missing_ok=True)          # sesión terminada: fuera del registro
            continue
        vistos.add(d.get("carpeta"))
        d["fichero"] = str(e)
        fuera["sesiones"].append(d)
    return fuera


def _slug(texto: str) -> str:
    """Nombre de fichero seguro para las capturas (`screendump` del monitor corta por el espacio)."""
    limpio = "".join(c if c.isalnum() else "-" for c in texto.lower()).strip("-")
    return "-".join(p for p in limpio.split("-") if p)[:24] or "pantalla"


def _rotulos(etiqueta: str | tuple[str, ...]) -> tuple[str, ...]:
    """Etiquetas normalizadas (minúsculas y sin tildes) para comparar con el OCR del menú."""
    etiquetas = (etiqueta,) if isinstance(etiqueta, str) else tuple(etiqueta)
    return tuple(C.normaliza(e) for e in etiquetas if e)



def hay_seleccion_naranja(png: Path, minimo: int = 3000) -> bool:
    """El menú siempre pinta una barra de selección naranja (fila o pestaña); la vista en vivo no tiene ninguna."""
    from PIL import Image, UnidentifiedImageError
    try:
        d = Image.open(png).convert("RGB").tobytes()
    except UnidentifiedImageError:      # captura que no es un PNG (dobles de prueba): no se puede decidir, se confía en el OCR
        return True
    n = sum(1 for i in range(0, len(d), 3)
            if d[i] > 110 and 0.25 * d[i] < d[i + 1] < 0.7 * d[i] and d[i + 2] < 0.4 * d[i])
    return n >= minimo

class Camara:
    """Una cámara emulada con API de prueba: arranque, teclas, capturas, Backup, SD, lente y apagado."""

    def __init__(self, carpeta: Path | str, sd: bool = False, nand: Path | str | None = None,
                 sensor: Path | str | None = None, extra: tuple[str, ...] = (), arranque: float | None = None,
                 dialogos: int | None = None, copia: bool = True, traza: bool = True, sonda_lente: bool = True,
                 agente: str | None = None, lente: str | None = None):
        self.carpeta = Path(carpeta).resolve()   # abs: QEMU arranca con cwd del árbol del emulador
        self.carpeta.mkdir(parents=True, exist_ok=True)
        self.dir_vm = self.carpeta / "vm"        # donde `Sesion` deja mon.sock, qmp.sock y qemu.log
        self.nand_fuente = Path(nand).resolve() if nand else NAND_SELLADA
        self.nand = self.carpeta / "camara.nand"
        self.sd = self.carpeta / "sd.img" if sd else None
        self.sensor = Path(sensor) if sensor else None
        self.arranque = ARRANQUE if arranque is None else float(arranque)
        self.dialogos = DIALOGOS if dialogos is None else int(dialogos)
        self.extra = tuple(extra)
        self.copia = copia
        self.traza = traza
        self.sonda_lente = sonda_lente
        self.agente = agente or os.environ.get("A6000_AGENTE") or os.environ.get("USER") or "?"
        self.lente = lente                     # "ekit": objetivo emulado (handshake en el bus de lente)
        self.paso = "creada"
        self.inicio = time.strftime("%Y-%m-%d %H:%M:%S")
        self.sesion = None
        self.t0 = 0.0
        self.tiempos: dict[str, float] = {}
        self.dialogos_aceptados: int | None = None
        self.dialogos_ocr: list[str] = []
        self.avisos_fecha = 0                 # avisos de área/fecha cerrados por OCR (sin botón naranja)
        self.pantalla_final = ""              # OCR de la pantalla en la que quedó `listo()`
        self.pantalla_ok: bool | None = None  # False = sigue dentro del ajuste de fecha
        self._logs: list[Path] = []

    # ---------------------------------------------------------------- estado de la sesión

    def marca(self, paso: str) -> None:
        """Anota el paso actual en `CARPETA/ESTADO.json` (visible con `harness.py estado`)."""
        self.paso = paso
        self.estado_json()

    def estado_json(self) -> dict:
        """Escribe y devuelve el estado de esta sesión: quién, desde cuándo, en qué paso y los tiempos."""
        d = {"agente": self.agente, "pid": os.getpid(), "inicio": self.inicio, "paso": self.paso,
             "carpeta": str(self.carpeta), "nand": str(self.nand),
             "sd": str(self.sd) if self.sd else None, "lente": self.lente, "qemu_pid": getattr(self.sesion, "p", None) and self.sesion.p.pid,
             "tiempos_s": dict(self.tiempos), "dialogos_aceptados": self.dialogos_aceptados,
             "avisos_fecha": self.avisos_fecha,
             "hora": time.strftime("%Y-%m-%d %H:%M:%S")}
        texto = json.dumps(d, indent=1, ensure_ascii=False)
        try:
            (self.carpeta / "ESTADO.json").write_text(texto)
        except OSError:
            pass
        try:                                   # registro central: se ve desde cualquier carpeta
            REGISTRO.mkdir(parents=True, exist_ok=True)
            slug = str(self.carpeta).replace("/", "_").strip("_")
            (REGISTRO / f"{slug}.json").write_text(texto)
        except OSError:
            pass
        return d

    # ---------------------------------------------------------------- arranque y parada

    def arranca(self) -> None:
        """Copia la NAND a la carpeta, prepara la SD si toca y lanza QEMU (no espera live view)."""
        if not (K.E / "run.sh").exists():
            raise RuntimeError(f"falta el árbol del emulador en {K.E}: móntalo con "
                               f"`python3 scripts/emu/completa.py montar`")
        if not self.nand_fuente.exists():
            raise FileNotFoundError(f"no existe la NAND {self.nand_fuente} (¿escalera 4.25 sin sellar?)")
        if self.copia or not self.nand.exists():
            subprocess_cp(self.nand_fuente, self.nand)
        if self.sd is not None and not self.sd.exists():
            K.sd_crea(self.sd)
        if self.sonda_lente:
            os.environ["A6K_LENS_LOG"] = "1"       # el modelo de objetivo imprime la trama entera
        extra = list(self.extra)
        if self.lente:
            # `run.sh` pasa sus argumentos después de `-M sony-a6000`, así que esta -M manda y añade el
            # objetivo emulado (medido por SA-2: sin objetivo no hay ni una trama de lente; con
            # lens=ekit, 16-42 tramas de handshake con primer bloque 0x01/0x07).
            os.environ["A6K_LENS"] = self.lente
            extra += ["-M", f"sony-a6000,lens={self.lente}"]
        if self.traza:
            extra += ["-trace", "enable=a6k_lens_frame"]   # sin el parche: id y longitud de la trama
        self.sesion = K.Sesion(self.nand, self.dir_vm, tuple(extra), sd=self.sd, sensor=self.sensor)
        self.t0 = time.monotonic()
        self.marca("qemu arrancado")

    def listo(self, dialogos: int | None = None, arranque: float | None = None, espera: float = 5) -> int:
        """Deja la cámara en la pantalla de disparo: sondea desde el primer segundo y acepta los avisos.

        Antes se dormían `A6000_ARRANQUE` segundos a ciegas; ahora se mira la pantalla cada `espera`
        segundos y en cuanto aparece un diálogo se atiende, así el arranque se solapa con el sondeo y no
        se pierde tiempo cuando la cámara llega antes (ni se pulsa nada antes de que el diálogo exista,
        que es lo que abría el ajuste de fecha). Solo se manda el despertar pasados `arranque` segundos
        (`A6000_ARRANQUE`, 150): antes, la pantalla en negro es el propio arranque. Devuelve cuántos
        diálogos aceptó (su OCR queda en `dialogos_ocr`).
        """
        if self.sesion is None:
            raise RuntimeError("Camara.listo() sin arrancar: usa el context manager o arranca()")
        minimo = self.dialogos if dialogos is None else dialogos
        piso = self.arranque if arranque is None else float(arranque)
        t = time.monotonic()
        vistos: list[str] = []
        pulsadas = libres = 0
        anterior, repes = None, 0
        primero = True
        for _ in range(120):
            vencido = time.monotonic() - self.t0 > piso
            png = self.sesion.captura(self.carpeta / "dlg.png")
            if K.dialogo(png):
                libres = 0
                pulsadas += 1
                txt = C.texto(png)
                vistos.append(txt)
                if "primer_dialogo_s" not in self.tiempos:
                    self.tiempos["primer_dialogo_s"] = round(time.monotonic() - self.t0, 1)
                firma = hashlib.sha1(png.read_bytes()).hexdigest()
                repes = repes + 1 if firma == anterior else 0
                anterior = firma
                if primero:
                    self.sesion.tecla("down")        # el foco del aviso de área/fecha pasa a «Cancelar»
                    time.sleep(1.5)
                    primero = False
                for k in C.teclas_dialogo(txt, repes):
                    self.sesion.tecla(k)
                    time.sleep(1.5)
                time.sleep(10)
                continue
            if not K.negra(png):
                # El aviso de «Configuración área / Fecha/Hora» no tiene botón naranja, así que
                # `completa.dialogo()` no lo ve (SA-5, 03-12-2026): se reconoce por el texto y se cierra
                # con «abajo» (foco a «Cancelar») + «Intro». Si no, la cámara se queda dentro de «Ajuste
                # fecha/hora» y las teclas del menú cambian la fecha en vez de navegar.
                txt = C.texto(png)
                if C.aviso_fecha(txt) or C.pagina_fecha(txt):
                    libres = 0
                    pulsadas += 1
                    vistos.append(txt)
                    self.avisos_fecha += 1
                    self.tiempos.setdefault("aviso_fecha_s", round(time.monotonic() - self.t0, 1))
                    # MENU hace de «Cancelar» en el aviso (medido por SA-1b, 03-12-2026). «abajo»+«Intro»
                    # *entra* en «Ajuste fecha/hora», una página sin Cancelar en la que «abajo» mueve la
                    # hora y la región: de ahí las sesiones en las que el menú «no navegaba».
                    self.sesion.tecla("m")
                    time.sleep(6)
                    continue
            if K.negra(png):
                libres = 0
                if vencido:
                    self.sesion.hmp("system_wakeup")
            else:
                libres += 1
            if libres >= 3 and pulsadas >= minimo:
                break
            time.sleep(espera)
        self.tiempos["arranque_s"] = round(time.monotonic() - self.t0, 1)
        self.tiempos["listo_s"] = round(time.monotonic() - t, 1)
        self.dialogos_ocr = vistos
        self.dialogos_aceptados = len(vistos)
        png, txt = self.pantalla("00-listo.png")
        if C.aviso_fecha(txt) or C.pagina_fecha(txt):
            # Todavía dentro: se sale con «m» (hasta dos veces) y se comprueba por OCR, no a ciegas.
            self.tiempos["fecha_tras_listo"] = True
            for intento in range(2):
                self.sesion.tecla("m")
                time.sleep(6)
                png, txt = self.pantalla(f"00-listo-tras-fecha{intento + 1}.png")
                if not (C.aviso_fecha(txt) or C.pagina_fecha(txt)):
                    break
            self.tiempos["fecha_tras_listo_arreglado"] = not (
                C.aviso_fecha(txt) or C.pagina_fecha(txt))
        self.pantalla_final = txt
        self.pantalla_ok = not (C.aviso_fecha(txt) or C.pagina_fecha(txt))
        self.marca("live view")
        return self.dialogos_aceptados

    # ---------------------------------------------------------------- navegación por OCR

    def pantalla(self, nombre: str = "pantalla") -> tuple[Path, str]:
        """Captura y OCR de lo que hay ahora: `(png, texto)`. Es la base de todo lo que sigue."""
        png = self.captura(nombre)
        return png, C.texto(png)

    def renglones(self, png: Path | None = None) -> list[str]:
        """Renglones del área de items (deja fuera la barra de pestañas y la línea de ayuda)."""
        png = png or self.captura("renglones")
        return [r["texto"] for r in C.filas_ocr(png) if 55 <= r["y0"] and r["y1"] <= 415]

    def resaltado(self, nombre: str = "fila") -> str:
        """Texto de la fila resaltada (la del cursor). Cadena vacía si no hay ninguna."""
        return C.etiqueta_en(self.captura(nombre))

    def espera_pantalla(self, maximo: float = 240, cada: float = 10) -> str:
        """Espera a que la pantalla deje de estar en negro (o vuelva de un reinicio) y devuelve su OCR.

        Medido el 03-12-2026: una pulsación de Fn mientras el menú Fn aún se está pintando reinició la
        cámara (2 `power-on` en el log, sin `assert`); los pasos siguientes leían negro y fallaban todos
        por arrastre. Aquí se espera a que haya imagen y texto, y se anota cuánto tardó.
        """
        t0 = time.monotonic()
        txt = ""
        while time.monotonic() - t0 < maximo:
            _png, txt = self.pantalla("espera")
            if txt.strip():
                self.tiempos["espera_pantalla_s"] = round(time.monotonic() - t0, 1)
                return txt
            time.sleep(cada)
        self.tiempos["espera_pantalla_s"] = round(time.monotonic() - t0, 1)
        return txt

    def asegura_menu(self, intentos: int = 3, espera: float = 10) -> bool:
        """Deja el menú abierto **de verdad**: si la pantalla no tiene renglones, pulsa «m» y reintenta.

        Medido el 03-12-2026: pulsar «Intro» sobre una fila puede cerrar el menú (el `nr` de la
        aceptación terminó en la vista en vivo), y entonces el barrido siguiente buscaba en la pantalla
        de disparo y decía «no está en las pestañas» para todo. Devuelve si hay menú.
        """
        for _ in range(max(1, intentos)):
            png, _txt = self.pantalla("menu-asegura")
            if self.renglones(png) and hay_seleccion_naranja(png):   # la vista en vivo también trae texto OCR
                return True
            self.tecla("m")
            time.sleep(espera)
        return False

    def abre_menu(self, espera: float = 10, nombre: str = "menu") -> tuple[Path, str]:
        """Pulsa «m» (el menú tiene que estar cerrado) y devuelve la captura y el OCR del menú abierto."""
        self.tecla("m")
        time.sleep(espera)
        self.marca("menú abierto")
        return self.pantalla(nombre)

    def _barra(self, espera: float = 0.35) -> None:
        """Deja el cursor en la barra de pestañas, en la primera (la de la cámara).

        Medido en la NAND 4.25 el 03-12-2026 (`build/emu/SA0-probe/500-probe-up0.png`): con el menú
        abierto, **un** «up» pone el foco en la barra (la pestaña activa se pinta en naranja) y entonces
        cada «left»/«right» cambia de pestaña **y devuelve el foco a los renglones**
        (`600-probe-right0.png`: tras un «right» la fila «Borrar» está resaltada). Por eso el par es
        «left» y después «up»: siete pares dan la vuelta completa a las seis pestañas y dejan el cursor
        en la barra de la primera.
        """
        self.tecla("up")                     # foco en la barra
        time.sleep(espera)
        for _ in range(7):                   # medir la activa y girar a la izquierda hasta la primera
            if C.pestana_resaltada(self.captura("barra")) == 0:
                return
            self.tecla("left")
            time.sleep(espera)
            self.tecla("up")
            time.sleep(espera)

    def _arriba(self, espera: float = 0.25) -> None:
        """Sube al primer renglón de la página que está abierta (sin cambiar de pestaña)."""
        for _ in range(9):
            self.tecla("up")
            time.sleep(espera)

    def _busca_pestana(self, rotulos: tuple[str, ...], pestanas: int, nombre: str,
                       paginas: int = 12) -> dict | None:
        """Busca `rotulos` en todas las pestañas **y en todas sus páginas**; devuelve dónde está.

        Medido el 03-12-2026: una pestaña tiene varias páginas (el indicador `1 2 3 4 5 6` de debajo de
        la barra) y las filas de cámara («AEL con obturad.», «Film Simulation», «CFW»…) **no están en la
        primera**: barrer solo la primera página de cada pestaña no las encuentra nunca. Con el foco en
        los renglones, «right» pasa de página; con el foco en la barra, «right» pasa de pestaña; «up»
        devuelve el foco a la barra.
        """
        self.tecla("down")                   # el foco está en la barra: entrar en los renglones
        time.sleep(0.4)
        for tab in range(pestanas):
            for pagina in range(paginas):
                png = self.captura(f"nav-{nombre}-t{tab}p{pagina}")
                if any(any(x in C.normaliza(r) for x in rotulos) for r in self.renglones(png)):
                    return {"tab": tab, "pagina": pagina}
                self.tecla("right")          # foco en los renglones: página siguiente
                time.sleep(1.0)
            self.tecla("up")                 # a la barra…
            time.sleep(0.3)
            self.tecla("right")              # …y pestaña siguiente (el foco vuelve a los renglones)
            time.sleep(1.0)
        return None

    def _entra(self, rotulos: tuple[str, ...], *, nombre: str, menu_abierto: bool = False,
               pestanas: int = 7, renglones: int = 10, espera: float = 6) -> dict:
        """Busca `rotulos` por OCR en pestañas y renglones, pulsa «Intro» y devuelve lo que sale.

        Camina leyendo la fila resaltada (`resaltado`) en vez de contar renglones: así vale igual en una
        página del menú, dentro de una carpeta y en una lista.
        """
        salida: dict = {"ok": False, "etiqueta": "/".join(rotulos), "pestana": None, "pagina": None,
                        "renglon": None,
                        "origen": "", "destino": "", "vacia": True, "pantalla": "", "ruta": None}
        if not menu_abierto:
            if not self.asegura_menu():
                salida["destino"] = "no se pudo abrir el menú"
                return salida
            self._barra()                    # barra de pestañas, en la primera
            sitio = self._busca_pestana(rotulos, pestanas, nombre)
            if sitio is None:
                salida["destino"] = "no está en las pestañas"
                return salida
            salida.update(pestana=sitio["tab"], pagina=sitio["pagina"])
            self._arriba()                   # al primer renglón de la página encontrada
        else:
            self._arriba()                   # ya estamos dentro: subir al primer renglón
        for n in range(-1, renglones):           # -1: el renglón en el que ya está el cursor
            if n >= 0:
                self.tecla("down")
                time.sleep(1.8)           # la pantalla emulada se repinta con ~1 s de retraso: con 0.5 se leía la fila anterior
            txt = self.resaltado(f"nav-{nombre}-fila{max(n, 0)}")
            if any(x in C.normaliza(txt) for x in rotulos):
                salida["renglon"], salida["origen"] = max(n, 0), txt
                self.tecla("ret")
                time.sleep(espera)
                png, destino = self.pantalla(f"nav-{nombre}-destino")
                renglones = self.renglones(png)   # una lista vacía o la vista en vivo no es una página
                salida.update(destino=destino, pantalla=png.name, ruta=png,
                              vacia=not renglones, ok=bool(renglones),
                              renglones=renglones[:8])
                self.marca(f"abierto {nombre}")
                return salida
            salida["origen"] = txt
        salida["destino"] = f"la fila «{salida['origen']}» no coincide"
        return salida

    def abre_carpeta(self, etiqueta: str | tuple[str, ...], *, menu_abierto: bool = False,
                     pestanas: int = 7, renglones: int = 10, espera: float = 6) -> dict:
        """Abre la carpeta `etiqueta` del menú buscándola por OCR (pestaña y renglón, no coordenadas).

        Devuelve `{ok, etiqueta, pestana, renglon, origen, destino, vacia, pantalla, ruta}`: `pestana` y
        `renglon` son la ruta que hay que reutilizar, `destino` el texto de la pantalla abierta y `vacia`
        avisa de que la carpeta se abrió pero no tiene ni un renglón (el síntoma del 03-12-2026).
        """
        return self._entra(_rotulos(etiqueta), nombre=_slug(" ".join(_rotulos(etiqueta))),
                           menu_abierto=menu_abierto, pestanas=pestanas, renglones=renglones,
                           espera=espera)

    def abre_ajuste(self, etiqueta: str | tuple[str, ...], *, dentro_de: str | tuple[str, ...] | None = None,
                    menu_abierto: bool = False, pestanas: int = 7, renglones: int = 10,
                    espera: float = 6) -> dict:
        """Abre un ajuste del menú por OCR; con `dentro_de`, primero entra en esa carpeta.

        `abre_ajuste("Focus Bracket", dentro_de="CFW")` es el caso real: la fila vive dentro de la
        carpeta CFW. Si se da `dentro_de`, se entra en ella y después se busca la etiqueta **en la
        página abierta** (sin volver a recorrer pestañas).
        """
        if dentro_de is not None:
            carpeta = self.abre_carpeta(dentro_de, menu_abierto=menu_abierto, pestanas=pestanas,
                                        renglones=renglones, espera=espera)
            if not carpeta["ok"] and not carpeta["vacia"]:
                return {**carpeta, "etiqueta": "/".join(_rotulos(etiqueta))}
            salida = self._entra(_rotulos(etiqueta), nombre="ajuste", menu_abierto=True,
                                 pestanas=1, renglones=renglones, espera=espera)
            salida["dentro_de"] = carpeta
            return salida
        return self._entra(_rotulos(etiqueta), nombre="ajuste", menu_abierto=menu_abierto,
                           pestanas=pestanas, renglones=renglones, espera=espera)

    def para(self, espera: int = 15) -> None:
        """Mata el QEMU por la vía limpia (`quit` del monitor) y espera a que salga."""
        if self.sesion is not None:
            self.sesion.para()
            self.sesion = None
            self.marca("parada")

    def apaga(self, espera: int = 90) -> bool:
        """Apagado normal con la palanca ON/OFF (guarda ajustes e imagen de reposo en la NAND)."""
        if self.sesion is None:
            return False
        t = time.monotonic()
        ok = self.sesion.apaga(espera)
        self.tiempos["apagado_s"] = round(time.monotonic() - t, 1)
        self.marca("apagada" if ok else "apagado fallido")
        return ok

    def enciende(self, listo: bool = True) -> None:
        """Ciclo de alimentación: para el QEMU y arranca otro sobre la misma NAND (ya con los ajustes)."""
        self.marca("apagando para ciclo")
        self.para()
        self._rota_log()
        self.arranca()
        if listo:
            self.listo()

    def _rota_log(self) -> None:
        log = self.dir_vm / "qemu.log"
        if log.exists() and log.stat().st_size:
            destino = self.carpeta / f"qemu-{len(self._logs) + 1}.log"
            log.rename(destino)
            self._logs.append(destino)

    def __enter__(self) -> Self:
        self._rota_log()
        self.arranca()
        return self

    def __exit__(self, *exc) -> None:
        self.para()

    # ---------------------------------------------------------------- teclas y pantalla

    def tecla(self, k: str, ms: int = 300) -> None:
        """Una tecla: `m` menú, `f` Fn, `spc` disparador, `up/down/left/right`, `ret`, `o` palanca."""
        self.sesion.tecla(k, ms)

    def teclas(self, *ks: str, pausa: float = 1.0) -> None:
        for k in ks:
            self.tecla(k)
            time.sleep(pausa)

    def captura(self, nombre: Path | str) -> Path:
        """Captura de pantalla PNG en la carpeta de la sesión (`nombre` puede llevar subcarpeta)."""
        p = Path(nombre)
        png = p if p.is_absolute() else self.carpeta / p
        if png.suffix.lower() != ".png":
            png = png.with_suffix(".png")
        png.parent.mkdir(parents=True, exist_ok=True)
        return self.sesion.captura(png)

    def ocr(self, nombre: Path | str) -> str:
        """OCR de una captura ya hecha (texto comprobable sin abrir la imagen)."""
        p = Path(nombre)
        return C.texto(p if p.is_absolute() else self.carpeta / p)

    def menu(self, espera: float = 12, nombre: str = "10-menu.png") -> Path:
        """Abre (o cierra) el menú con `m` y deja la captura."""
        self.tecla("m")
        time.sleep(espera)
        return self.captura(nombre)

    def fn(self, espera: float = 15, nombre: str = "30-fn.png") -> Path:
        """Abre (o cierra) el menú Fn con `f` y deja la captura."""
        self.tecla("f")
        time.sleep(espera)
        return self.captura(nombre)

    def dispara(self, ms: int = 1500) -> None:
        """Disparador a fondo (mantener: av-cam muestrea cada ~43 ms, como en `completa.prueba`)."""
        self.tecla("spc", ms)

    # ---------------------------------------------------------------- SD y contador

    def sd_ficheros(self) -> list[str]:
        """Rutas de los ficheros de la SD emulada (lista vacía si `sd=False`)."""
        return K.sd_lista(self.sd) if self.sd is not None and self.sd.exists() else []

    def fotos(self) -> list[str]:
        """Capturas guardadas: `.JPG/.JPEG/.ARW` de `DCIM/` en la SD emulada."""
        return C.fotos(self.sd_ficheros())

    def capturas(self) -> int:
        """Contador de capturas: nº de JPEG/ARW en la SD (distingue 1 de N)."""
        return len(self.fotos())

    def dispara_fiable(self, espera: float = 60, intentos: int = 2) -> dict:
        """Dispara y espera el **JPEG de verdad**: devuelve cuántas capturas nuevas hubo y el motivo si 0.

        Medido por SA-2 el 03-12-2026: con la misma NAND, `capturas_nuevas` salió 1 en dos sesiones y 0 en
        otras dos, sin más diferencia que la sesión. Aquí no se supone nada: se mira el contador de la SD
        (`capturas`) tras cada intento, se reintenta con margen y, si sigue en 0, se lee la pantalla para
        distinguir «la cámara pide objetivo» (Release w/o Lens) de un disparo que no llegó.
        """
        antes = self.capturas()
        motivos: list[str] = []
        for i in range(max(1, intentos)):
            self.marca(f"disparo {i + 1}")
            self.dispara()
            fin = time.monotonic() + espera
            while time.monotonic() < fin:
                time.sleep(5)
                if self.capturas() > antes:
                    return {"nuevas": self.capturas() - antes, "intentos": i + 1, "motivo": ""}
            motivos.append(f"intento {i + 1}: 0 capturas en {espera:.0f} s")
            txt = C.normaliza(C.texto(self.captura(f"disparo-{i + 1}")))
            if "objetivo" in txt:
                motivos.append(f"la pantalla habla de objetivo: {txt[:80]}")
                self.tiempos["disparo_sin_objetivo"] = True
        return {"nuevas": self.capturas() - antes, "intentos": max(1, intentos),
                "motivo": "; ".join(motivos)}

    def habilita_disparo_sin_objetivo(self, menu_abierto: bool = False) -> dict:
        """Pone «Release w/o Lens» en Enable (fila de la tira de disparo) para que el disparador funcione.

        Ruta medida por SA-3: página 9 del menú, 4.º renglón. Se busca por OCR, así que también vale si
        cambia de página.
        """
        return self.abre_ajuste(("release w/o lens", "disparo sin objetivo", "obturador sin objetivo"),
                                menu_abierto=menu_abierto)

    def foto(self, espera: float = 180, pausa: float = 10) -> list[str]:
        """Dispara y espera a que aparezca una captura nueva en la SD; devuelve las nuevas (vacío si no)."""
        antes = set(self.fotos())
        self.marca("disparo")
        self.dispara()
        fin = time.monotonic() + espera
        while time.monotonic() < fin:
            time.sleep(pausa)
            nuevas = [f for f in self.fotos() if f not in antes]
            if nuevas:
                return nuevas
        return []

    def extrae_sd(self, destino: Path | str | None = None) -> Path:
        """Copia el contenido de la SD emulada a `destino` (por defecto `carpeta/sd/`)."""
        return K.sd_extrae(self.sd, Path(destino) if destino else self.carpeta / "sd")

    # ---------------------------------------------------------------- RAM: Backup y registros

    def lector_backup(self) -> C.Backup:
        """Imagen del Backup de la RAM (BK4) lista para consultar varios ids sin releerla."""
        return C.lector_backup(self.sesion)

    def backup(self, pid: int, lector: C.Backup | None = None) -> bytes | None:
        """Valor de la propiedad `pid` del Backup (`0x1070107` Film, `0x107021A` Grano…)."""
        return C.backup(self.sesion, pid, lector=lector)

    def memoria(self, pa: int, n: int) -> bytes:
        """Lectura de RAM por `pmemsave` del monitor. `pa` es una dirección física."""
        return self.sesion.memoria(pa, n)

    def tramas_lente(self, cmd: int | None = None) -> list[dict]:
        """Tramas del bus cuerpo→objetivo que hay en los logs (`cmd=0x1D` filtra el paso de enfoque)."""
        return C.tramas_lente(self.qemu_log(), cmd)

    def qemu_log(self) -> str:
        """Log de QEMU de todos los ciclos de alimentación de esta cámara (el actual incluido)."""
        trozos = [p.read_text(errors="replace") for p in self._logs]
        actual = self.dir_vm / "qemu.log"
        if actual.exists():
            trozos.append(actual.read_text(errors="replace"))
        return "".join(trozos)

    def dmesg(self, mib: int = 48) -> list[str]:
        """Log del kernel de la cámara leído de su `log_buf` en la DDR (sin consola)."""
        return self.sesion.dmesg(mib)

    def klog(self) -> list[str]:
        """Anillo klog de Sony (`0x834E0000`, 128 KiB)."""
        return self.sesion.klog()

    def resumen(self) -> dict:
        """Lo que se apunta la prueba: tiempos, diálogos, capturas y ficheros de la SD."""
        return {"carpeta": str(self.carpeta), "nand": str(self.nand),
                "sd": str(self.sd) if self.sd else None, "nand_fuente": str(self.nand_fuente),
                "tiempos_s": dict(self.tiempos), "dialogos_aceptados": self.dialogos_aceptados,
                "avisos_fecha": self.avisos_fecha, "pantalla_ok": getattr(self, "pantalla_ok", None),
                "pantalla_final": self.pantalla_final[:200],
                "capturas": self.capturas(), "fotos": self.fotos(),
                "tramas_lente": len(self.tramas_lente())}


def subprocess_cp(origen: Path, destino: Path) -> None:
    """Copia reflink si el sistema de ficheros lo permite (la NAND son 513 MiB por sesión)."""
    destino.parent.mkdir(parents=True, exist_ok=True)
    r = subprocess.run(["cp", "--reflink=auto", str(origen), str(destino)], check=False)
    if r.returncode:
        shutil.copyfile(origen, destino)


def humo(carpeta: Path | str, sd: bool = False) -> dict:
    """Prueba de humo del arnés: bloqueo, arranque, live view, menú, Fn, disparo y (con SD) la foto."""
    with bloqueo(), Camara(carpeta, sd=sd) as c:
        res = {"sd": sd}
        res["dialogos"] = c.listo()
        base = c.captura("01-live.png")
        menu = c.menu()
        res["menu_abre"] = C.cambia(base, menu) > 0.02
        res["menu_cierra"] = C.cambia(base, c.menu(nombre="12-menu-cerrado.png")) < 0.02
        antes_power = c.qemu_log().count("power-on")
        vista = c.captura("20-fn.png")
        fn = c.fn(nombre="21-fn-menu.png")
        res["fn_cambia"] = C.cambia(vista, fn) > 0.02
        time.sleep(20)
        res["fn_power_on"] = c.qemu_log().count("power-on") - antes_power
        res["fn_asserts"] = [ln for ln in c.dmesg() if "assert" in ln or "panic" in ln][:5]
        res["fotos"] = c.foto(espera=120) if sd else []
        res["capturas"] = c.capturas()
        res["backup_nr"] = (c.backup(C.ID_NR) or b"").hex()
        c.captura("99-final.png")
        res["resumen"] = c.resumen()
    ok = res["menu_abre"] and res["menu_cierra"] and res["fn_cambia"] and not res["fn_power_on"]
    res["PASS"] = bool(ok and (res["capturas"] >= 1 if sd else True))
    return res


def main(argv: list[str]) -> int:
    import argparse
    import json
    ap = argparse.ArgumentParser(description="Arnés de la máquina completa (SA-0): prueba de humo y estado.")
    ap.add_argument("orden", choices=["humo", "estado"])
    ap.add_argument("carpeta", type=Path, nargs="?")
    ap.add_argument("--sd", action="store_true")
    a = ap.parse_args(argv)
    if a.orden == "estado":
        print(json.dumps(estado(), indent=1, ensure_ascii=False))
        return 0
    res = humo(a.carpeta, sd=a.sd)
    (a.carpeta / "humo.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))
    print(json.dumps(res, indent=1, ensure_ascii=False))
    return 0 if res.get("PASS") else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
