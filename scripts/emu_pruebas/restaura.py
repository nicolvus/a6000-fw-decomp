#!/usr/bin/env python3
"""restaura.py — esperar a que una restauración de snapshot esté **de verdad** lista, por condición.

Origen (medido el 13-12-2026, `reports/humo-436-20261213.md`): el arnés daba la sesión por arrancada
cuando el servidor imprimía «escuchando» y resultaba que

* el servidor escucha **antes** de que la migración `-incoming` haya cargado la DDR
  (`VM status: paused (inmigrate)`): la primera orden puede leer RAM a medio cargar —de ahí el
  `no hay cabecera BK4 en 0x82EC0000` con 16 B a cero—;
* la cámara restaurada puede **quedarse dormida** (ahorro de energía del modelo, que no vuelve) si la
  base se guardó dormida: pantalla negra para siempre y cualquier punto del humo sin medida;
* y el vigilante del SoC puede vencer ~500 ms después del `load`
  (`cxd4115-wdt: watchdog expired … resetting system`), con lo que el invitado reinicia y tarda ~90 s
  en volver a tener el Backup en RAM y pantalla.

Nada de eso se arregla con un `sleep` más largo: se arregla **mirando** (`info status`, la cabecera
`BK4` en 0x82EC0000 —lo mismo que exige `camara.lector_backup`— y el brillo de la pantalla) y
saliendo en cuanto las tres cosas están. Este módulo es esa espera, con dos sondas: la de una sesión
en proceso (`SondaSesion`, para `srv.py`) y la de una sesión por nombre (`SondaApi`, para
`ae_serie_arranques.py`), y se prueba sin QEMU con una sonda falsa (`tests/emu/test_restaura.py`).
"""
from __future__ import annotations

import json
import socket
import time
from pathlib import Path

BASE_BACKUP = 0x82EC0000
MARGEN_PANTALLA = 20.0          # brillo medio por encima del cual la pantalla está pintada
TOPE = 240.0                    # un reinicio por vigilante cuesta ~90 s de escalera + userland


class Cliente:
    """Conexión **persistente** al `api.sock` de una sesión: una orden por línea, ~2 ms por vuelta.

    `ae_api.api()` arranca un intérprete Python por orden (~100 ms): a 4 muestras por segundo eso es
    el 40 % del tiempo en lanzar procesos y, peor, la ventana que se quiere medir se pierde.
    """

    def __init__(self, sock: Path, tope: float = 120) -> None:
        self.con = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.con.settimeout(tope)
        # El `api.sock` **no existe mientras el servidor espera la restauración** (`srv.py` con
        # `RESTAURA=` enlaza después de que la cámara esté viva): conectar de una vez daba
        # `ConnectionRefused` y tumbaba el bloque entero del humo en vez de esperar.  Se espera por
        # condición (medido el 13-12-2026: `humo-snap1-verifica` mató la corrida `r2o` así y dejó su
        # QEMU huérfana, `build/emu434/humo-snap1-verifica/vm/qemu.log`).
        fin = time.monotonic() + tope
        while True:
            try:
                self.con.connect(str(sock))
                break
            except (FileNotFoundError, ConnectionRefusedError):
                if time.monotonic() >= fin:
                    self.con.close()
                    raise
                time.sleep(0.25)
        self.f = self.con.makefile("rwb")

    def pide(self, peticion: dict) -> dict:
        self.f.write((json.dumps(peticion, ensure_ascii=False) + "\n").encode())
        self.f.flush()
        return json.loads(self.f.readline() or b"{}")

    def cierra(self) -> None:
        self.f.close()
        self.con.close()


def brillo(png: Path) -> float:
    from PIL import Image, ImageStat

    return ImageStat.Stat(Image.open(png).convert("L")).mean[0]


def estado_maquina(salida: str) -> str:
    """La línea de `info status` de HMP (`VM status: running` …), o el texto tal cual si no está.

    HMP devuelve las líneas con el indicador del monitor delante (`(qemu) VM status: running`): se
    corta desde `VM status` para que la comparación sea con lo que se lee.
    """
    for linea in salida.splitlines():
        if "VM status" in linea:
            return linea[linea.index("VM status"):].strip()
    return salida.strip()[:120]


def inmigrando(status: str) -> bool:
    return "inmigrate" in status


def corriendo(status: str) -> bool:
    """`VM status: running`: el invitado ejecuta.  `paused (suspended)` es la cámara dormida y no dispara."""
    return status.startswith("VM status: running")


def mig_ok(mig: Path, minimo: int = 1_000_000) -> bool:
    """¿El `.mig` de una base está escrito y no es un cero?  `Status: completed` no lo garantiza.

    `snapshot_guardar` empieza con `unlink` y luego manda `migrate`; si el `migrate` no arranca (la
    máquina ya está en `postmigrate`, el invitado se apagó), `info migrate` sigue diciendo
    `Status: completed` de la migración anterior y el `completado` sale `True` con el fichero borrado
    (medido el 13-12-2026: `build/emu434/humo-snap1/` sin `estado.mig` tras un `guardar` «completado»).
    """
    try:
        return mig.is_file() and mig.stat().st_size > minimo
    except OSError:
        return False


def vigilante(log: str) -> list[str]:
    """Las líneas del vigilante del SoC: si venció, el invitado reinició y la pantalla no volverá sola."""
    return [ln.strip() for ln in log.splitlines() if "cxd4115-wdt" in ln or "watchdog expired" in ln]


class SondaSesion:
    """Sonda sobre una `completa.Sesion` en proceso (la del servidor `srv.py` y las series)."""

    def __init__(self, sesion, carpeta: Path) -> None:
        self.s = sesion
        self.carpeta = Path(carpeta)

    def status(self) -> str:
        return estado_maquina(self.s.hmp("info status"))

    def bk4(self) -> bool:
        return self.s.memoria(BASE_BACKUP, 0x10)[0xC:0x10] == b"BK4\x00"

    def brillo(self) -> float | None:
        try:
            return brillo(self.s.captura(self.carpeta / "restaura.png"))
        except (OSError, ValueError):
            return None

    def despierta(self) -> None:
        self.s.hmp("system_wakeup")

    def tecla(self, k: str, ms: int = 300) -> None:
        self.s.tecla(k, ms)

    def log(self) -> str:
        return self.s.qemu_log()


class SondaApi:
    """Sonda sobre una sesión por nombre (`build/emu434/<nombre>`), con conexión persistente."""

    def __init__(self, nombre: str, raiz: Path, carpeta: Path | None = None) -> None:
        self.carpeta = Path(carpeta or (Path(raiz) / "build/emu434" / nombre))
        self.c = Cliente(self.carpeta / "api.sock")

    def status(self) -> str:
        return estado_maquina(self.c.pide({"cmd": "hmp", "orden": "info status"}).get("salida", ""))

    def bk4(self) -> bool:
        r = self.c.pide({"cmd": "memoria", "pa": BASE_BACKUP, "n": 0x10})
        return bytes.fromhex(r.get("hex") or "")[0xC:0x10] == b"BK4\x00"

    def brillo(self) -> float | None:
        cap = self.c.pide({"cmd": "captura", "nombre": "restaura"})
        try:
            return brillo(Path(cap["png"])) if cap.get("ok") else None
        except (OSError, ValueError):
            return None

    def despierta(self) -> None:
        self.c.pide({"cmd": "hmp", "orden": "system_wakeup"})

    def tecla(self, k: str, ms: int = 300) -> None:
        self.c.pide({"cmd": "tecla", "k": k, "ms": ms})

    def log(self) -> str:
        q = self.carpeta / "vm" / "qemu.log"
        return q.read_text(errors="replace") if q.is_file() else ""

    def cierra(self) -> None:
        self.c.cierra()


def espera(sonda, *, tope: float = TOPE, cada: float = 0.25, latido: float = 4.0,
           teclas: tuple[str, ...] = ("s",), dormir: bool = True, sosten: float = 1.5,
           lineas_min: int = 10, mudo_s: float = 30.0) -> dict:
    """Despierta y espera a que la restauración esté lista: migración hecha, Backup en RAM y pantalla.

    * `latido` — cada tantos segundos se manda `system_wakeup` **y** un medio disparo: el ahorro de
      energía del modelo duerme la cámara a los ~40 s sin teclas y no vuelve sola (D-43q).
    * `sosten` — las tres condiciones tienen que aguantar este tiempo.  **No vale el fotograma
      restaurado**: justo después del `load` la pantalla conserva los píxeles guardados aunque el
      invitado todavía no haya ejecutado nada, y el vigilante de la cámara puede vencer 500 ms después
      (medido el 13-12-2026: dos puntos del humo leyeron pantalla buena y dispararon sobre un invitado
      que estaba reiniciando).  Si aparece una línea nueva del `cxd4115-wdt` se borra lo conseguido y
      se empieza a contar otra vez: el reinicio tarda ~90 s y la cámara vuelve sola.
    * `lineas_min` — el invitado tiene que haber **escrito** al menos estas líneas nuevas en su
      `qemu.log` desde la primera muestra: es la única prueba de que el userland ejecuta.  `running` es
      un estado de QEMU y se cumple también con el invitado parado justo después del `load` —medido el
      13-12-2026 en `r3c`: sesión de `humo-clara-1000` con `VM status: running`, brillo 181 (el
      fotograma restaurado) y **17** líneas de log en total, ninguna de la AE, frente a las ~460 de una
      sesión sana—; sobre esa cámara las seis pulsaciones de S2 se perdieron (0 `S2REQ`).
    * `mudo_s` — si el invitado no ha escrito **ni una** línea nueva `mudo_s` segundos después del
      `load`, se sale con el motivo dicho: esperar los 240 s del tope no cambia nada y el punto tiene
      que reintentar con otra sesión (~20 s).
    * `dormir` — pausa entre muestras (0 en las pruebas, que no quieren reloj).
    * Devuelve el diario con los tiempos de cada condición y las líneas del vigilante: es la prueba
      que se guarda en el JSON del punto, no una impresión.
    """
    t0 = time.monotonic()
    fuera: dict = {"ok": False, "segundos": None, "t_migracion": None, "t_backup": None,
                   "t_pantalla": None, "t_corriendo": None, "t_log": None, "vigilante": [],
                   "reinicios": 0, "latidos": 0, "muestras": 0, "motivo": None, "status": None,
                   "brillo": None, "lineas_log": None, "lineas_nuevas": 0,
                   "fallos_sonda": 0, "error_sonda": None}
    ultimo_latido = None
    t_sostenido = None
    vistos_vigilante = 0
    lineas0 = None

    def mira(fn, defecto):
        """Una orden de la sonda que puede fallar (el servidor se muere, el `load` corta el socket).

        Un `ConnectionReset`/`BrokenPipe` en mitad de la espera **no** es motivo para tumbar el humo:
        se cuenta, se sigue mirando y, si no llega, el `motivo` lo dice (`fallos_sonda`).  Antes, el
        `OSError` subía y se llevaba por delante el bloque entero con su QEMU dentro.
        """
        try:
            return fn()
        except OSError as e:
            fuera["fallos_sonda"] += 1
            fuera["error_sonda"] = f"{type(e).__name__}: {e}"
            return defecto

    while True:
        t_latido = round(time.monotonic() - t0, 2)
        if ultimo_latido is None or t_latido - ultimo_latido >= latido:
            mira(sonda.despierta, None)
            for k in teclas:
                mira(lambda k=k: sonda.tecla(k), None)
            fuera["latidos"] += 1
            ultimo_latido = t_latido
        status = mira(sonda.status, None)
        fuera["status"] = status
        fuera["muestras"] += 1
        # Los sellos se ponen **después** de leer: una orden HMP puede tardar ~1 s mientras el
        # `-incoming` carga, y el sello tiene que ser el instante en que ya se sabe, no el de partida.
        t = round(time.monotonic() - t0, 2)
        if fuera["t_migracion"] is None and not inmigrando(status or ""):
            fuera["t_migracion"] = t
            # El despertar de la primera vuelta llega con la migración a medias y se pierde: en cuanto
            # termina se manda otro ya (y el latido sigue).  Sin esto la cámara dormida esperaba 8 s.
            ultimo_latido = None
        if fuera["t_backup"] is None and mira(sonda.bk4, False):
            fuera["t_backup"] = t
        b = mira(sonda.brillo, None)
        fuera["brillo"] = None if b is None else round(b, 1)
        if fuera["t_pantalla"] is None and b is not None and b > MARGEN_PANTALLA:
            fuera["t_pantalla"] = t
        # `running` es la única condición que dice que el invitado **ejecuta**: con la cámara dormida
        # (`paused (suspended)`) la pantalla sigue pintada con el fotograma restaurado, el Backup está en
        # RAM y ninguna tecla llega — medido el 13-12-2026: 4 puntos dispararon al aire así, con el
        # `qemu.log` sin un solo `S2REQ high` y el `ulog` del invitado sin avanzar.
        if fuera["t_corriendo"] is None and corriendo(status or ""):
            fuera["t_corriendo"] = t
        texto_log = mira(sonda.log, "")
        lineas = len(texto_log.splitlines())
        fuera["lineas_log"] = lineas
        if lineas0 is None:
            lineas0 = lineas
        fuera["lineas_nuevas"] = lineas - lineas0
        if fuera["t_log"] is None and lineas - lineas0 >= lineas_min:
            fuera["t_log"] = t
        vig = vigilante(texto_log)
        fuera["vigilante"] = vig
        if len(vig) > vistos_vigilante:
            # El vigilante del SoC reinició al invitado: la pantalla de antes era el fotograma guardado.
            fuera["reinicios"] += len(vig) - vistos_vigilante
            vistos_vigilante = len(vig)
            fuera["t_migracion"] = fuera["t_backup"] = fuera["t_pantalla"] = None
            fuera["t_corriendo"] = fuera["t_log"] = None
            t_sostenido = None
        if (fuera["t_migracion"] is not None and fuera["t_backup"] is not None
                and fuera["t_pantalla"] is not None and fuera["t_corriendo"] is not None
                and fuera["t_log"] is not None):
            if t_sostenido is None:
                t_sostenido = t
            elif t - t_sostenido >= sosten:
                fuera["ok"] = True
                break
        else:
            t_sostenido = None
        if (fuera["t_migracion"] is not None and fuera["lineas_nuevas"] == 0
                and t - fuera["t_migracion"] >= mudo_s):
            fuera["motivo"] = (f"el invitado no escribió ni una línea en su log en {t - fuera['t_migracion']:.0f} s "
                               f"tras el load ({fuera['lineas_log']} líneas en total): no ejecuta")
            break
        if time.monotonic() - t0 >= tope:
            falta = [n for n, v in (("migración", fuera["t_migracion"]), ("Backup en RAM", fuera["t_backup"]),
                                    ("pantalla", fuera["t_pantalla"]), ("invitado ejecutando", fuera["t_corriendo"]),
                                    ("invitado escribiendo en su log", fuera["t_log"]))
                     if v is None]
            fuera["motivo"] = "no llegó " + " ni ".join(falta) + f" en {tope:.0f} s"
            if fuera["fallos_sonda"]:
                fuera["motivo"] += f" (sonda caída {fuera['fallos_sonda']} veces: {fuera['error_sonda']})"
            break
        if dormir:
            time.sleep(cada)
    fuera["segundos"] = round(time.monotonic() - t0, 2)
    if fuera["ok"]:
        fuera["motivo"] = None
    return fuera
