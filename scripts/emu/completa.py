#!/usr/bin/env python3
"""Máquina completa del arnés: kernel, initrd y userland de Sony sin tocar en la máquina QEMU `sony-a6000`
(a6k-emulator + scripts/emu/maquina/*.patch, montada con scripts/emu/montar.sh), sobre una NAND con el paquete
instalado como lo hace el actualizador. Es la contraparte de sistema completo del arnés de UI (scripts/gui/harness):
aquí corren Loader3 (sustituto), la escalera BIS, la WBI y el kernel de la cámara.

Uso (raíz del repo):
  completa.py montar
  completa.py nand PAQUETE|- SALIDA.nand [--sintetica | --dump DEV_NFLASHA.bin] [--setting F ...]
  completa.py arrancar NAND CARPETA [--segundos N]            (copia la NAND; capturas y klog en CARPETA)
  completa.py escalera PAQUETE CARPETA [--setting F ...] [--minutos M] [--sintetica]
  completa.py vuelca NAND SALIDA.bin                           (nflasha5 de una NAND emulada)
  completa.py registro NAND CARPETA [--segundos N]              (boottime y klog como los deja la cámara)
PAQUETE es un firmware.tar o un firmware_packed.dat; `-` = la NAND tal cual (sin instalar nada).
La carpeta de trabajo es $A6000_COMPLETO (por defecto ~/.cache/a6000-emu/completo).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "scripts/emu"), str(ROOT / "scripts/wbi")]

import devinfo

MAQ = Path(os.environ.get("A6000_COMPLETO") or
           Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "a6000-emu/completo")
E = MAQ / "a6000-qemu"
# La palanca `A6K_DEVINFO` admite nombre (`antiguo`/`camara`) y el modelo solo entiende enteros: se
# expande aquí, una vez, para que lo hereden **todos** los QEMU (el de `provision.sh` incluido, que no
# pasa por `Sesion` y se quejaba con `se esperan 13 enteros separados por comas`).
if (resuelto_devinfo := devinfo.resuelve(os.environ.get("A6K_DEVINFO"))):
    os.environ["A6K_DEVINFO"] = resuelto_devinfo
DUMP = ROOT / "analysis/camera-dumps/nand-20261020/dev_nflasha.bin"
# Los `.bin` del volcado no se versionan (916 MB de binarios Sony): en un worktree nuevo `DUMP` no
# existe y la escalera moría con FileNotFoundError. El volcado puede estar en el repo principal.
DUMP_VECINO = (Path.home() / "Documents/a6000/sony-a6000-electronic-shutter"
               / "analysis/camera-dumps/nand-20261020/dev_nflasha.bin")
PMCA = MAQ / "pmca"         # Sony-PMCA-RE del proyecto + backend socket (montar.sh)
SELLADO = b"SSBI Create Completed!"
# La NAND de referencia de las pruebas: la sellada por la escalera por USB con el chip de la cámara
# (`184`, la última de `orden.txt`) y con el devinfo de la cámara. Las NAND de antes de `184` (4096 B
# de página) no se abren con este modelo, así que la referencia es una y vive aquí.
SELLADA_NAND = MAQ / "runs/esc184/escalera.nand"


def nand_sellada() -> Path:
    """`SELLADA_NAND`, o un `SystemExit` que dice cuál falta y cómo regenerarla."""
    if not SELLADA_NAND.exists():
        raise SystemExit(f"falta la NAND sellada de referencia: {SELLADA_NAND}\n"
                         "regenérala con: scripts/emu/completa.py escalera <firmware.tar|.dat> runs/esc184")
    return SELLADA_NAND


def busca_dump(candidatos: list[Path | None] | None = None) -> Path | None:
    """Volcado de la NAND de la cámara (`dev_nflasha.bin`): primer candidato que exista, o None.

    Orden por defecto: `A6000_DUMP` (entorno), el del repo (`DUMP`) y el del repo principal
    (`DUMP_VECINO`). Devuelve None si no hay ninguno, y entonces la NAND sale **sintética** (`dump=None`)
    en vez de reventar con un `FileNotFoundError` a mitad de la escalera.
    """
    lista = candidatos if candidatos is not None else [os.environ.get("A6000_DUMP"), DUMP, DUMP_VECINO]
    for c in lista:
        if c and Path(c).is_file():
            return Path(c)
    return None


def montar() -> None:
    subprocess.run(["bash", str(ROOT / "scripts/emu/montar.sh")], check=True)


def cadenas(datos: bytes, largo: int = 8) -> list[str]:
    """Trozos imprimibles (≥ `largo` caracteres) de un volcado: lo que un área de log tiene escrito."""
    return [m.group().decode("latin1") for m in re.finditer(rb"[\x20-\x7e]{%d,}" % largo, datos)]


def _tar(paquete: Path, tmp: Path) -> Path:
    if paquete.suffix == ".dat":
        from e25_05 import build_packages as B
        B.unpack(paquete, tmp)
        return tmp / "firmware.tar"
    return paquete


def nand(paquete: Path | None, salida: Path, *, dump: Path | None = DUMP, setting: list[Path] = (),
         modo_actualizador: bool = False) -> Path:
    """NAND emulada: volcado de la cámara (o sintética, dump=None) + el paquete instalado, programada como en fábrica.

    `modo_actualizador` deja `/setting/updater/mode`, que es lo que escribe el actualizador antes de reiniciar:
    con ese fichero Loader3 **no** arranca el kernel de la cámara, arranca el núcleo del actualizador
    (`nflasha1:/boot/vmlinux.bin`) y corre la escalera BIS — el camino real tras instalar un `.dat`.
    """
    from instala_paquete_nand import instala

    with tempfile.TemporaryDirectory(dir=MAQ) as t:
        tmp = Path(t)
        img = tmp / "nflasha.bin"
        if dump is not None and not Path(dump).is_file():      # volcado fuera del worktree
            dump = busca_dump()
            if dump is None:
                raise FileNotFoundError(
                    "falta el volcado de la NAND (dev_nflasha.bin): exporta A6000_DUMP o pasa dump=None")
        if dump is None:
            subprocess.run([sys.executable, "-I", str(E / "tools/mknand_synth.py"), str(img),
                            "--fw", str(E / "firmware"), "--wbi", str(E / "data/wbi")], check=True, cwd=E)
        else:
            shutil.copyfile(dump, img)
        if paquete or setting or modo_actualizador:
            base = tmp / "base.bin"
            img.rename(base)
            extra = list(setting)
            if modo_actualizador:
                modo = tmp / "updater" / "mode"
                modo.parent.mkdir(parents=True, exist_ok=True)
                modo.write_bytes(b"1\n")
                extra.append(("updater/mode", modo))
            for linea in instala(base, _tar(paquete, tmp) if paquete else None, img, extra):
                print("instala:", linea)
        salida.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["./provision.sh", str(img), str(salida.resolve())], check=True, cwd=E,
                       stdout=subprocess.DEVNULL)
    return salida


def cmdline_maquina() -> str:
    """La línea de órdenes por defecto del modelo (`a6k_default_cmdline`), leída de su fuente.

    Sirve para pasarla por `-append` con algún token de depuración añadido: el núcleo de la cámara
    imprime el estado de cada dispositivo al suspender solo si la línea de órdenes trae
    `no_console_suspend` (si no, el registro se corta en `Suspending console(s)`). Ver
    `docs/emu/README.md` §6.
    """
    src = (E / "qemu/hw/arm/sony_a6000.c").read_text()
    trozo = src[src.index("static const char a6k_default_cmdline[] ="):]
    return " ".join(" ".join(re.findall(r'"([^"]*)"', trozo[:trozo.index(";")])).split())


# D-24: duración de la pulsación de la palanca, en ms, por intento. 300 basta (medido 3 de 3 el
# 08-12, `runs/d24` y `runs/d24b`); 600 es el margen que ya había y cubre un invitado que esté
# entrando en suspensión.
PALANCA_MS = (300, 600, 600)


def maestras() -> list[Path]:
    """Las NAND de **solo lectura** del arnés: la sellada y el perfil «cámara en uso».

    El invitado escribe la NAND en cada arranque (sella la WBI y deja marcas), así que arrancar una
    maestra la invalida: medido en D-21, el maestro recién provisionado llega a `init` (364 líneas de
    `klog`, `runs/acept-cfw4`) y el mismo fichero después de un arranque se queda en 107
    (`runs/acept-cfw3`). Todo el arnés arranca copias (`cp --reflink=auto`, `copia_perfil`).
    """
    return [SELLADA_NAND, PERFIL_CAMARA / "perfil.nand"]


def revisa_maestra(nand: Path) -> None:
    """`SystemExit` si `nand` es una maestra, con el motivo y lo que hay que hacer en vez de eso."""
    ruta = Path(nand).resolve()
    for m in maestras():
        if ruta == m.resolve():
            que = "el perfil maestro «cámara en uso»" if "perfil" in m.name else "la NAND sellada"
            raise SystemExit(
                f"no se arranca {que}: es de solo lectura y el invitado la escribe en cada arranque "
                f"(D-21), así que la corrida siguiente sale distinta.\n"
                f"  maestra: {m}\n"
                f"  arranca una copia: cp --reflink=auto {m} <carpeta>/<nombre>.nand "
                f"(o `completa.copia_perfil(<carpeta>)`, que además lleva el reloj y el sub-micro)")


def entorno(nand: Path, sd: Path | None = None, base: dict | None = None) -> dict:
    """Entorno de QEMU: todo `str` (Popen no admite None) y el nombre del `devinfo` ya expandido.

    `A6K_DEVINFO` acepta `antiguo`/`camara`; el modelo solo entiende los 13 enteros. Si la variable no
    está, no se pone: el defecto lo fija el modelo (parche `182`: las palabras de la cámara), no el arnés.
    """
    env = dict(os.environ if base is None else base) | {
        "A6K_NAND": str(nand.resolve()), "A6K_AUDIO": "none"}
    if sd:
        env["A6K_SD"] = str(sd.resolve())
    if resuelto := devinfo.resuelve(env.get("A6K_DEVINFO")):
        env["A6K_DEVINFO"] = resuelto
    return env


def accel_tcg(reparto: str | None) -> tuple[str, ...]:
    """`-accel tcg,thread=REPARTO` para QEMU, o nada (`()` = el defecto de QEMU, `thread=multi`).

    `run.sh` no pasa `-accel`, así que QEMU usa su defecto: TCG **multihilo**, y la máquina
    `sony-a6000` declara `default_cpus = 4` (`qemu-overlay/hw/arm/sony_a6000.c`), o sea cuatro
    hilos del anfitrión ejecutando las cuatro vCPU a la vez.  Con `reparto="single"` los vCPU se
    ejecutan de uno en uno en un solo hilo: es la ablación que dice si el orden de dos tareas del
    invitado (D-37 / EMU-FID-LIRO-OOPS) lo decide el anfitrión o el modelo.
    """
    return ("-accel", f"tcg,thread={reparto}") if reparto else ()


class Sesion:
    """Una cámara emulada en marcha (sin pantalla): monitor HMP por socket, log de QEMU en CARPETA/qemu.log."""

    def __init__(self, nand: Path, carpeta: Path, extra: tuple[str, ...] = (), sd: Path | None = None,
                 sensor: Path | None = None, rtc_lost: bool = True, cmdline_extra: str = "",
                 nueva_sesion: bool = False, env_extra: dict[str, str] | None = None,
                 accel: str | None = None) -> None:
        """`rtc_lost`: el reloj del sub-micro se perdió (arranque en frío con la pila fuera).

        Es el valor con el que la cámara arranca tras sacar la batería, y es lo que su propio
        hand-off lleva en `0x800210E4 = 1` (medido en la WBI 4.11 sellada por la cámara). Con
        `rtc_lost=False` el invitado toma la hora del sub-micro emulado y el udate no cuadra con la
        cámara; además, con una NAND de fábrica, la cadena térmica acaba en `SUS_ERROR` y apagado
        (D-01 en `docs/emu/DIVERGENCIAS.md`).

        `env_extra` se mezcla **después** de `entorno()`: es lo que enciende una palanca del
        modelo (`A6K_COPIA_CALIDA`, `A6K_WATCH_CALIDA`, `A6K_WDT_INSTR`…) en una corrida
        concreta sin tocar el entorno del proceso que la lanza.  Sin él no cambia nada.

        `accel` es el reparto de hilos de TCG (`"single"`/`"multi"`, ver `accel_tcg`).  Sin él no
        se pasa `-accel` y QEMU hace lo de siempre: multihilo.
        """
        revisa_maestra(nand)          # D-21: la maestra no se arranca, se copia
        self.dir = carpeta
        self.sd = sd
        self.rtc_lost = rtc_lost
        if cmdline_extra:   # p. ej. "no_console_suspend" para ver la cadena de suspensión
            extra = (*extra, "-append", cmdline_maquina() + " " + cmdline_extra)
        if rtc_lost:
            extra = (*extra, "-M", "sony-a6000,rtc-lost=on")
        carpeta.mkdir(parents=True, exist_ok=True)
        if sensor:
            foto = (carpeta / "sensor.ppm").resolve()
            vista = sensor_pgm(sensor, (carpeta / "sensor.pgm").resolve(), foto=foto)
            extra = (*extra, "-global", f"cxd90014-aif.lv-source=file:{vista}",
                     "-global", f"cxd90014-sa.still-source=file:{foto}")
        self.sock = carpeta / "mon.sock"
        self.qmp = carpeta / "qmp.sock"     # para tools/camui.py (cuerpo de cámara de a6k-emulator)
        self.sock.unlink(missing_ok=True)
        self.qmp.unlink(missing_ok=True)
        env = entorno(nand, sd)
        if env_extra:
            env.update(env_extra)
        self.p = subprocess.Popen(["./run.sh", "-display", "none", "-monitor", f"unix:{self.sock},server,nowait",
                                   "-qmp", f"unix:{self.qmp},server,nowait", *accel_tcg(accel), *extra],
                                  cwd=E, env=env, stdout=(carpeta / "qemu.log").open("wb"),
                                  stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                                  # `nueva_sesion`: el QEMU sobrevive a quien lo lanzó (cámaras prearrancadas
                                  # de `caliente.py`, que se preparan en un proceso y se usan en otro).
                                  start_new_session=nueva_sesion)
        for _ in range(100):
            if self.sock.exists():
                break
            time.sleep(0.1)

    def vivo(self) -> bool:
        if self.p.poll() is None:
            return True
        with (self.dir / "qemu.log").open("a") as f:
            f.write(f"completa: QEMU terminó con código {self.p.returncode}\n")
        return False

    def hmp(self, *ordenes: str) -> str:
        s = socket.socket(socket.AF_UNIX)
        s.settimeout(10)
        s.connect(str(self.sock))
        out = b""

        def lee() -> bytes:
            b = b""
            while not b.endswith(b"(qemu) "):
                c = s.recv(65536)
                if not c:
                    raise OSError("el monitor de QEMU se cerró")
                b += c
            return b
        lee()
        for o in ordenes:
            s.sendall(o.encode() + b"\n")
            out += lee()
        s.close()
        return out.decode(errors="replace")

    def memoria(self, pa: int, n: int) -> bytes:
        with tempfile.NamedTemporaryFile(dir=self.dir) as f:
            self.hmp(f'pmemsave {pa:#x} {n:#x} "{f.name}"')   # entre comillas: "/" sería una división
            return Path(f.name).read_bytes()

    def klog(self) -> list[str]:
        """Anillo klog de Sony (klog.addr=0x834E0000, 128 KiB): líneas `[ t] texto`."""
        return [m.decode("latin1") for m in re.findall(rb"\[ *\d+\.\d+\] [^\x00\n]*", self.memoria(0x834E0000, 0x20000))]

    def ulog(self) -> list[str]:
        """Área de log del *userland* (0x83430000): `[00065.337446] <  3:: 9> [TAREA]: …`.

        No es el anillo del núcleo: el klog deja de escribirse a los ~3,4 s del arranque en frío y el
        userland sigue volcando aquí (CAMERA_MAIN_SYNC, CLK_CTRL, ViewRootPowerSw…), así que sin esto
        un invitado que avanza parece parado (`runs/frio-tex`).
        """
        return cadenas(self.memoria(0x83430000, 0x10000))

    def dmesg(self, mib: int = 48) -> list[str]:
        """Registro del kernel en marcha leído de su `log_buf` en la DDR (líneas `<n>[ t] …`), sin consola: sirve
        también para el núcleo del actualizador, cuya consola ttyAM0 no saca los printk por la UART emulada."""
        vistos, out = set(), []
        for base in range(0x80000000, 0x80000000 + mib * 0x100000, 0x400000):
            for m in re.finditer(rb"<\d>\[ *\d+\.\d+\] [^\x00\n<]*", self.memoria(base, 0x400000)):
                t = m.group(0).decode("latin1")
                if t not in vistos:
                    vistos.add(t)
                    out.append(t)
        return sorted(out, key=lambda t: float(t[4:t.index("]")]))

    def qemu_log(self) -> str:
        return (self.dir / "qemu.log").read_text(errors="replace")

    def captura(self, png: Path) -> Path:
        from PIL import Image
        ppm = png.with_suffix(".ppm")
        self.hmp(f"screendump {ppm}")
        Image.open(ppm).save(png)
        ppm.unlink()
        return png

    def tecla(self, k: str, ms: int = 300) -> None:
        self.hmp(f"sendkey {k} {ms}")

    def pc(self, cpu: int = 0) -> int | None:
        """PC del núcleo `cpu` (`info registers` del monitor). None si no se puede leer.

        Sirve para distinguir «colgado en un bucle» de «el kernel está vivo y en reposo»: la rutina
        de reposo del kernel de la cámara termina en `0x40049e9c` (`mov pc, lr`), el mismo valor que
        dejó la cámara en `analysis/camera-dumps/20261107-swd-339-pantalla-negra/estado-cpu.txt`.
        """
        texto = self.hmp("info registers")
        trozos = texto.split("CPU#")
        if cpu + 1 >= len(trozos):
            return None
        m = re.search(r"R15=([0-9a-fA-F]{8})", trozos[cpu + 1])
        return int(m.group(1), 16) if m else None

    def espera(self, patron: str, tope: float = 60, desde: int = 0, cada: float = 0.5) -> str | None:
        """Espera a que aparezca `patron` (regex) en el log de QEMU desde el byte `desde`.

        Devuelve la línea que casa, o None si se agota `tope`. Sirve para no dormir a ciegas: se
        pregunta por el evento que de verdad importa (un `power-on`, `SSBI Create Completed!`, un
        `add_off_factor`) en vez de esperar un tiempo fijo que cambia con la carga del PC.
        """
        fin = time.time() + tope
        r = re.compile(patron)
        while time.time() < fin:
            texto = self.qemu_log()[desde:]
            for linea in texto.splitlines():
                if r.search(linea):
                    return linea
            if not self.vivo():
                return None
            time.sleep(cada)
        return None

    def marca(self) -> int:
        """Longitud actual del log de QEMU, para pasársela a `espera(..., desde=marca())`."""
        return len(self.qemu_log())

    def apaga(self, espera: int = 30, intentos: int | None = None) -> bool:
        """Apagado normal (palanca ON/OFF): la cámara guarda sus ajustes y su imagen de reposo en la NAND.

        La pulsación **no necesita 600 ms** (D-24, medido el 08-12): con el chip de la cámara, 300 ms
        apagan en 3,5 s las 3 veces probadas (2 en la pantalla de disparo y 1 justo al aceptar el aviso
        de PlayMemories, `runs/d24` y `runs/d24b`: el invitado pide `stay off (poff=auto, off data
        latched, next 0x21, sus_error 0)` y el sub-micro apaga con `factor 7, warm`). Las 600 ms siguen
        ahí como **margen** y como segundo y tercer intento: la única pulsación perdida que se midió
        (`runs/d33-final-1`, 07-12) fue en un arranque que además tomó el reinicio del vigilante
        (`EMU-FID-LIRO-OOPS`), no por la duración. Se espera el evento, no un tiempo fijo.
        """
        for ms in (PALANCA_MS if intentos is None else PALANCA_MS[:intentos]):
            desde = self.marca()
            self.tecla("o", ms)
            if self.espera("sub-micro power off", tope=espera, desde=desde) is not None:
                return True
        return False

    def para(self) -> None:
        if self.vivo():
            try:
                self.hmp("quit")
            except OSError:
                pass
            try:
                self.p.wait(10)
            except subprocess.TimeoutExpired:
                self.p.kill()
                self.p.wait()


SD_OFFSET = 8192 * 512   # la partición FAT32 que crea tools/mksd.py empieza a 4 MiB

# La tarjeta de la cámara, tal como la ve su `/proc/partitions`
# (`analysis/camera-dumps/**`: `250 10 31374336 mmca10` y `250 11 31370240 mmca10p1`, en KiB): la
# tarjeta entera son 31 374 336 KiB = **62 748 672 sectores** de 512 B y la partición FAT32 empieza en
# el 8192 (la unidad de frontera de 4 MiB de las SDHC), o sea 62 740 480 sectores. Son ~29,92 GiB:
# **SDHC**, no SDSC ni SDXC (`libInfraMediaCommon+0x10770` clasifica por capacidad —> 0x80000000 B →
# 0x8201— y `libInfraFsys+0x24d14` la pasa a clase 0x8401).
SD_CAMARA_SECTORES = 62_748_672
SD_CAMARA_PART_SECTORES = SD_CAMARA_SECTORES - 8192


def sensor_pgm(origen: Path, salida: Path, ancho: int = 1024, alto: int = 683, *, foto: Path | None = None) -> Path:
    """Prepara el mismo fotograma para la vista en vivo (PGM) y la captura (PPM)."""
    from PIL import Image
    extension = origen.suffix.lower()
    if extension == ".arw":
        import numpy as np
        from gui.isp import modelo, raw_entrada  # type: ignore[import-not-found]

        raw = raw_entrada.carga(origen)
        if foto is not None:
            tablas = modelo.Tablas().con_sr2(raw["sr2"][0x7802])
            tablas.matrices[modelo.MATRIZ_DEFECTO] = raw["sr2"][0x7800].reshape(3, 3) / 1024
            rgb = modelo.aplica(raw["lin"], {"gamma": 5}, tablas, foto=True,
                                exposicion=1.0, entrada_lineal=True, tono=False)
            Image.fromarray(np.rint(rgb * 255).astype(np.uint8)).save(foto)
        rgb = modelo.revela_vista_standard(raw["lin"])
        im = Image.fromarray(np.rint((rgb @ modelo.W709) * 255).astype(np.uint8)).resize((ancho, alto))
    else:
        if extension in {".mp4", ".mov", ".mkv", ".webm", ".avi"}:
            png = salida.with_suffix(".png")
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(origen), "-frames:v", "1", str(png)], check=True)
            origen = png
        with Image.open(origen) as fuente:
            if foto is not None:
                fuente.convert("RGB").save(foto)
            im = fuente.convert("L").resize((ancho, alto))
    salida.write_bytes(b"P5\n%d %d\n255\n" % im.size + im.tobytes())
    return salida


# El worktree cuelga de .../a6000/<worktree>, y los volcados viven en el checkout principal.
REPO = Path(__file__).resolve().parents[2]
ESTADO_CAMARA = REPO.parents[1] / "sony-a6000-electronic-shutter/analysis/camera-dumps/20261206-sd-formateada/contenido"


def sd_estado_camara() -> Path | None:
    """Carpeta con lo que la cámara crea al formatear (`20261206-sd-formateada/contenido`), si está."""
    for base in (ESTADO_CAMARA, Path(os.environ.get("A6000_ANALISIS", "")) /
                 "camera-dumps/20261206-sd-formateada/contenido"):
        if base.is_dir():
            return base
    return None


def sd_mksd(imagen: Path, sectores: int, etiqueta: str = "NO NAME") -> dict:
    """MBR + FAT32 de una SDHC, con el tamaño **exacto** en sectores (espejo de `tools/mksd.py`).

    `tools/mksd.py` es del árbol de referencia y solo acepta GiB enteros; la tarjeta de la cámara no
    es un GiB entero (62 756 864 sectores), así que aquí va la misma geometría —unidad de frontera de
    4 MiB, 64 sectores por clúster (32 KiB), FAT y área de datos alineadas— con el total por dentro.
    Escribe solo la cabecera, las dos FAT (su primera entrada), el BPB y el directorio raíz: el resto
    queda como hueco disperso.
    """
    import struct

    bu, sc = 8192, 64
    sf = 1
    while True:
        rsc = bu - (2 * sf) % bu
        if rsc < 9:
            rsc += bu
        clusters = (sectores - bu - rsc - 2 * sf) // sc
        sf2 = -(-((clusters + 2) * 4) // 512)
        if sf2 > sf:
            sf = sf2
            continue
        break
    with imagen.open("wb") as f:
        f.truncate(sectores * 512)
        mbr = bytearray(512)
        # tipo 0x0c = FAT32 LBA, como la tarjeta formateada en la cámara (C-08)
        mbr[446:462] = (b"\x00" + b"\xfe\xff\xff" + b"\x0c" + b"\xfe\xff\xff" +
                        struct.pack("<II", bu, sectores - bu))
        mbr[510:512] = b"\x55\xaa"
        f.seek(0)
        f.write(mbr)
        bs = bytearray(512)
        bs[0:3] = b"\xeb\x58\x90"
        bs[3:11] = b"MSDOS5.0"
        struct.pack_into("<HBHBHHBHHHII", bs, 11, 512, sc, rsc, 2, 0, 0, 0xF8, 0, 63, 255, bu,
                         sectores - bu)
        struct.pack_into("<IHHIHH", bs, 36, sf, 0, 0, 2, 1, 6)
        bs[64] = 0x80
        bs[66] = 0x29
        struct.pack_into("<I", bs, 67, 0x12345678)
        bs[71:82] = etiqueta.encode().ljust(11)[:11]
        bs[82:90] = b"FAT32   "
        bs[510:512] = b"\x55\xaa"
        fsi = bytearray(512)
        struct.pack_into("<I", fsi, 0, 0x41615252)
        struct.pack_into("<III", fsi, 484, 0x61417272, clusters - 1, 3)
        fsi[510:512] = b"\x55\xaa"
        for base in (bu, bu + 6):
            f.seek(base * 512)
            f.write(bs)
            f.write(fsi)
        fat0 = struct.pack("<III", 0x0FFFFFF8, 0x0FFFFFFF, 0x0FFFFFFF)
        for k in range(2):
            f.seek((bu + rsc + k * sf) * 512)
            f.write(fat0)
        f.seek((bu + rsc + 2 * sf) * 512)      # raíz (clúster 2): etiqueta de volumen
        f.write(etiqueta.encode().ljust(11)[:11] + b"\x08" + bytes(20))
    return {"total": sectores, "nom": bu, "rsc": rsc, "sf": sf, "clusters": clusters,
            "data": bu + rsc + 2 * sf}


def sd_crea(imagen: Path, carpeta: Path | None = None, gb: int | None = None, *,
            estado_camara: bool = True) -> Path:
    """Imagen de SD de a6k (MBR + FAT32) con el contenido de CARPETA copiado por mtools.

    Por defecto la tarjeta es **la de la cámara** (C-08): 31 374 336 KiB de partición, SDHC de
    ~29,93 GiB (`SD_CAMARA_SECTORES`), y se parte de **lo que la cámara deja al formatear**
    (`sd_estado_camara`): AVF_INFO con INP/BNP de 32 MiB, M4ROOT, AVCHD/BDMV, SONYCARD.IND,
    DCIM/10040101 y MP_ROOT/100ANV01. `gb=N` sigue haciendo una tarjeta de N GiB para las pruebas que
    quieren una SD pequeña. La imagen es **dispersa**: solo se escriben cabeceras, FAT y ficheros.
    """
    if gb is None:
        sd_mksd(imagen, SD_CAMARA_SECTORES)
    else:
        import runpy
        runpy.run_path(str(E / "tools/mksd.py"))["mksd"](str(imagen), gb)
    origen = carpeta if carpeta is not None else (sd_estado_camara() if estado_camara else None)
    if origen:
        for it in sorted(origen.iterdir()):
            subprocess.run(["mcopy", "-i", f"{imagen}@@{SD_OFFSET}", "-s", "-Q", str(it), "::"], check=True)
        # Las fotos del volcado son contenido del usuario, **no del formateo**: una tarjeta recién
        # formateada no las tiene. Además el invitado se pasa ~64 s decodificando el JPEG del volcado
        # para su índice (`zma0: job #N`), y con la foto dentro se queda sin pantalla de disparo más de
        # 3 min (medido: `runs/t-camara-hoy`, `runs/t-4gb-hoy`). Se dejan las carpetas.
        for f in sd_fotos(imagen):
            subprocess.run(["mdel", "-i", f"{imagen}@@{SD_OFFSET}", f"::/{f}"], check=False)
    return imagen


def sd_lista(imagen: Path) -> list[str]:
    """Rutas de los ficheros de la SD (mdir recursivo)."""
    r = subprocess.run(["mdir", "-i", f"{imagen}@@{SD_OFFSET}", "-/", "-b", "::"], capture_output=True, text=True, check=False)
    return [ln.removeprefix("::/") for ln in r.stdout.splitlines() if ln.strip() and "." in Path(ln).name]


def sd_lee(imagen: Path, ruta: str) -> bytes:
    """Bytes de un fichero de la SD, recortados en el `ffd9` si el JPEG acaba antes del tamaño declarado.

    shortcut: la entrada de directorio de las fotos de este emulador declara 819 200 B (el buffer
    redondeado) y detrás del `EOI` quedan restos del disco (D-27). El JPEG está completo —`ffd9` en
    708 708— así que se recorta ahí; se quita cuando el modelo escriba el tamaño real en la entrada.
    """
    d = subprocess.run(["mtype", "-i", f"{imagen}@@{SD_OFFSET}", f"::/{ruta}"], capture_output=True, check=False).stdout
    if d[:2] == b"\xff\xd8":
        i = d.rfind(b"\xff\xd9")
        if i > 0:
            return d[:i + 2]
    return d


def sd_cola_ceros(imagen: Path, ruta: str) -> dict:
    """Pone a cero lo que hay en un JPEG de la SD **detrás del `EOI`**, hasta su tamaño declarado.

    Es lo que hace la cámara: en sus 82 fotos el tamaño es múltiplo de 32 768 B, el `EOI` va antes y
    la cola está **a ceros** (`analysis/camera-dumps/20261206-sd-usb`, C-19). En el emulador el
    invitado declara el mismo tamaño redondeado pero vuelca en la cola restos de su propio búfer —un
    JPEG con `EXIF` de la escena de entrada, idéntico en todas las tomas y ya presente el 05-12 en
    `reports/evidence/e26-r90-repos-externos/a6k-capture.jpg`—, así que la tarjeta emulada no queda
    como la de la cámara. Se sanea aquí, sobre la tarjeta, no en el lector: así cualquier herramienta
    que abra el fichero ve lo mismo que vería con la tarjeta de la cámara (D-27).
    """
    datos = sd_lee(imagen, ruta)
    antes = subprocess.run(["mtype", "-i", f"{imagen}@@{SD_OFFSET}", f"::/{ruta}"],
                           capture_output=True, check=False).stdout
    i = antes.rfind(b"\xff\xd9")
    if i < 0 or not any(antes[i + 2:]):        # ya está a ceros: no se toca (idempotente)
        return {"ruta": ruta, "cambiada": False, "bytes": len(antes)}
    sano = antes[:i + 2] + b"\x00" * (len(antes) - i - 2)
    tmp = imagen.with_suffix(".sano")
    tmp.write_bytes(sano)
    subprocess.run(["mcopy", "-o", "-i", f"{imagen}@@{SD_OFFSET}", str(tmp), f"::/{ruta}"], check=True)
    tmp.unlink()
    return {"ruta": ruta, "cambiada": True, "bytes": len(antes), "eoi": i, "jpg": len(datos)}


def sd_sana_colas(imagen: Path) -> list[dict]:
    """`sd_cola_ceros` sobre todos los JPEG de `DCIM/`; devuelve una entrada por fichero."""
    return [sd_cola_ceros(imagen, f) for f in sd_lista(imagen) if f.upper().startswith("DCIM/")
            and f.upper().endswith((".JPG", ".JPEG"))]


def sd_extrae(imagen: Path, destino: Path) -> Path:
    destino.mkdir(parents=True, exist_ok=True)
    subprocess.run(["mcopy", "-i", f"{imagen}@@{SD_OFFSET}", "-s", "-n", "-Q", "::/", str(destino)], check=False)
    return destino


def dialogo(png: Path) -> bool:
    """¿La pantalla es un diálogo de la cámara? Tiene un botón de acción naranja grande (miles de píxeles)."""
    from PIL import Image
    d = Image.open(png).convert("RGB").tobytes()
    return sum(1 for r, g, b in zip(d[0::3], d[1::3], d[2::3], strict=True)
               if r > 110 and 0.25 * r < g < 0.7 * r and b < 0.4 * r) > 4000


def negra(png: Path) -> bool:
    from PIL import Image, ImageStat
    return ImageStat.Stat(Image.open(png).convert("L")).mean[0] < 8


def brillo(png: Path) -> float:
    """Brillo medio 0..255 de la captura: distingue el monitor apagado (0) del atenuado (~9)."""
    from PIL import Image, ImageStat
    return round(ImageStat.Stat(Image.open(png).convert("L")).mean[0], 1)


def sd_fotos(imagen: Path) -> dict[str, str]:
    """`{ruta: sha256}` de las fotos de `DCIM/` de la SD.

    La tarjeta con la que arranca la cámara ya trae `DCIM/10040101/DSC04308.JPG` (la del formateo del
    06-12, C-08) y el invitado escribe su primera foto **con ese mismo nombre y el mismo tamaño**: el
    JPEG va rellenado a múltiplo de 32 768 (D-27) y la foto de la plantilla mide igual. Por eso «foto
    nueva» se mide por **contenido**, no por nombre ni por tamaño (los dos dieron falso negativo:
    `runs/acept-190`, `runs/acept-190c`).
    """
    import hashlib

    fuera = {}
    for f in sd_lista(imagen):
        if f.upper().startswith("DCIM/") and f.upper().endswith((".JPG", ".JPEG")):
            datos = subprocess.run(["mtype", "-i", f"{imagen}@@{SD_OFFSET}", f"::/{f}"],
                                   capture_output=True, check=False).stdout
            fuera[f] = hashlib.sha256(datos).hexdigest()[:16]
    return fuera


def sd_nuevas(antes: dict[str, str], despues: dict[str, str]) -> list[str]:
    """Fotos que aparecieron o cambiaron de contenido entre los dos inventarios de `sd_fotos`."""
    return [f for f, h in despues.items() if antes.get(f) != h]


# PC de la trampa de división por cero de av-cam (`movs r3,#0; strb r3,[r3]`), medida en
# EMU-FID-LIRO-OOPS: todos los oops de `liro-kliro_99` de este perfil salen ahí, y el
# `cxd4115-wdt` que reinicia (D-37) es su consecuencia.  Se compara con el `PC is at` del anillo.
TRAMPA_DIV0 = "0x43a3aa5a"


def oops_pc(klog: list[str]) -> list[str]:
    """`PC is at 0x…` de cada oops del anillo klog: dice de qué familia es el fallo sin leer 16 klogs.

    El anillo se borra en cada reinicio, así que un `watchdog expired` puede no traer su oops; cuando
    lo trae, este campo es lo que separa «oops de la trampa de av-cam» (`0x43a3aa5a`, EMU-FID-LIRO-OOPS)
    de cualquier otro fallo del invitado.  Medido el 08-12-2026: `runs/d37-pausa-…/w{0,1}-klog.txt`.
    """
    fuera = []
    for linea in klog:
        if "PC is at " not in linea:
            continue
        fuera.append(linea.split("PC is at ", 1)[1].split()[0].rstrip(":,."))
    return fuera


FOTO_MINIMO_S = 1.0


def foto_valida(fotos: list[str], segundos: float) -> bool:
    """¿La foto es del disparo? Exige contenido nuevo **y** tiempo: una foto en <1 s es imposible.

    El JPEG lo codifica el invitado, se rellena a múltiplo de 32 768 y llega a la tarjeta a los 3-90 s
    (medido: 3,2 s en `runs/d33-final`, 64-88 s con la tarjeta de 4 GiB). Un «foto en 0,51 s» era el
    fichero que ya traía la tarjeta (`runs/temp-verifica`): así no se cuela.
    """
    return bool(fotos) and segundos >= FOTO_MINIMO_S


def listo(s: Sesion, carpeta: Path, dialogos: int = 0) -> int:
    """Deja la cámara en la pantalla de disparo: acepta diálogos de primera vez (botón naranja), despierta la cámara
    si el ahorro de energía la apagó (pantalla negra) y espera cuatro vistas seguidas estables."""
    libres = pulsadas = 0
    for _ in range(70):
        png = s.captura(carpeta / "dlg.png")
        if dialogo(png):
            libres = 0
            pulsadas += 1
            s.tecla("ret"); time.sleep(15)
            continue
        if negra(png):
            libres = 0
            s.hmp("system_wakeup")
        else:
            libres += 1
        if libres >= 4 and pulsadas >= dialogos:
            return pulsadas
        time.sleep(8)
    return pulsadas


def prueba(nand: Path, carpeta: Path, *, sensor: Path | None = None, segundos: int = 150,
           dialogos: int = 4) -> dict:
    """Autoprueba de la máquina completa (equivalente a autoprueba.py del arnés de UI): arranca con SD y sensor,
    comprueba que MENU abre y cierra el menú y que el disparador deja una foto en la SD. PASS/FAIL con evidencia."""
    from PIL import Image, ImageChops
    carpeta.mkdir(parents=True, exist_ok=True)
    copia, sd = carpeta / "prueba.nand", carpeta / "sd.img"
    subprocess.run(["cp", "--reflink=auto", str(nand), str(copia)], check=True)
    sd_crea(sd)
    s = Sesion(copia, carpeta / "vm", sd=sd, sensor=sensor)
    res: dict = {}

    def cambia(a: Path, b: Path) -> float:
        d = ImageChops.difference(Image.open(a).convert("L"), Image.open(b).convert("L"))
        return d.point(lambda v: 255 if v > 24 else 0).histogram()[255] / (d.width * d.height)
    try:
        time.sleep(segundos)
        # diálogos de la primera vez (fecha → Cancelar, aviso de PlayMemories, crear la base de datos de imágenes de
        # la SD en blanco, «Completado.»): se pulsa mientras la pantalla sea un diálogo (botón naranja), sin esperas fijas
        s.tecla("down"); time.sleep(2)
        listo(s, carpeta, dialogos)
        base = s.captura(carpeta / "0-base.png")
        s.tecla("m"); time.sleep(12)
        menu = s.captura(carpeta / "1-menu.png")
        res["menu_abre"] = cambia(base, menu) > 0.02
        s.tecla("m"); time.sleep(12)
        listo(s, carpeta)
        # D-24: sin teclas el monitor se apaga solo y la captura sale negra. Se guarda la de antes de
        # despertar (la prueba de que era eso) y se mide el menú cerrado con la pantalla ya encendida.
        apagada = s.captura(carpeta / "2-cerrado-apagada.png")
        s.hmp("system_wakeup"); time.sleep(4)
        cerrado = s.captura(carpeta / "2-cerrado.png")
        res["menu_cierra"] = cambia(base, cerrado) < 0.02
        res["menu_cierra_detalle"] = {"brillo_antes_de_despertar": brillo(apagada),
                                      "brillo_despues": brillo(cerrado), "ulog": len(s.ulog())}
        listo(s, carpeta)
        antes_fotos = sd_fotos(sd)
        disparo_t = time.time()
        s.tecla("spc", 1500)   # disparador a fondo (mantener: av-cam muestrea cada ~43 ms y el pipeline retrasa una tecla)
        res["fotos_sd"] = []
        for _ in range(18):   # el JPEG se codifica en el modelo: la foto llega a la SD a los 20-150 s
            time.sleep(10)
            res["fotos_sd"] = sd_nuevas(antes_fotos, sd_fotos(sd))
            if foto_valida(res["fotos_sd"], time.time() - disparo_t):
                break
        s.captura(carpeta / "3-disparo.png")
        listo(s, carpeta)
        res["seg_foto"] = round(time.time() - disparo_t, 2)
        res["foto_en_sd"] = foto_valida(res["fotos_sd"], res["seg_foto"])
        listo(s, carpeta)
        s.tecla("r"); time.sleep(20); s.captura(carpeta / "4-grabando.png"); s.tecla("r"); time.sleep(20)
        res["clips_sd"] = []
        for _ in range(6):   # el clip se cierra al parar; se espera hasta 1 min a que aparezca en la SD
            time.sleep(10)
            res["clips_sd"] = [f for f in sd_lista(sd) if f.upper().endswith((".MP4", ".MTS")) or "/CLIP/" in f.upper()]
            if res["clips_sd"]:
                break
        s.captura(carpeta / "5-clip.png")   # informativo: no entra en PASS
    finally:
        s.para()
    res["PASS"] = all(res[k] for k in ("menu_abre", "menu_cierra", "foto_en_sd"))
    (carpeta / "prueba.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))
    return res


def perfil_guarda(nand: Path, destino: Path, *, sensor: Path | None = None, segundos: int = 150, dialogos: int = 2) -> dict:
    """Perfil de cámara de 3.21 (lo que persiste de verdad): arranca, acepta los diálogos de primera vez, apaga con la
    palanca y deja NAND + SD en DESTINO. `perfil_prueba` los arranca sin repetir esos diálogos."""
    destino.mkdir(parents=True, exist_ok=True)
    n, sd = destino / "perfil.nand", destino / "perfil-sd.img"
    subprocess.run(["cp", "--reflink=auto", str(nand), str(n)], check=True)
    sd_crea(sd)
    s = Sesion(n, destino / "vm", sd=sd, sensor=sensor)
    try:
        time.sleep(segundos)
        # ajuste de área/fecha/hora como lo hace un usuario (no Cancelar): Intro, área, Fecha/Hora (valores del reloj
        # del anfitrión), Intro sobre el botón; después los avisos de PlayMemories y de la base de datos de imágenes
        for k in ("ret", "ret", "down", "ret", "ret", "down", "down", "ret"):
            s.tecla(k); time.sleep(20)
        s.captura(destino / "tras-fecha.png")
        pulsadas = listo(s, destino, dialogos)
        apagada = s.apaga()
    finally:
        s.para()
    return {"dialogos_aceptados": pulsadas, "apagado_limpio": apagada, "nand": str(n), "sd": str(sd)}


def perfil_prueba(destino: Path, carpeta: Path, *, segundos: int = 150) -> dict:
    """Arranca el perfil guardado (copia): PASS si llega a la pantalla de disparo sin ningún diálogo de primera vez."""
    carpeta.mkdir(parents=True, exist_ok=True)
    n, sd = carpeta / "perfil.nand", carpeta / "perfil-sd.img"
    for f in (n, sd):
        subprocess.run(["cp", "--reflink=auto", str(destino / f.name), str(f)], check=True)
    s = Sesion(n, carpeta / "vm", sd=sd)
    try:
        time.sleep(segundos)
        pulsadas = listo(s, carpeta, 0)
        png = s.captura(carpeta / "perfil.png")
        res = {"dialogos": pulsadas, "pantalla_negra": negra(png), "dialogo_al_final": dialogo(png)}
    finally:
        s.para()
    res["PASS"] = res["dialogos"] == 0 and not res["pantalla_negra"] and not res["dialogo_al_final"]
    return res


PERFIL_CAMARA = MAQ / "runs/esc184/perfil-camara"


def perfil_camara() -> dict:
    """Maestra de solo lectura «cámara en uso»: NAND con el asistente hecho y el reloj conservado.

    La prepara una vez `prueba_d33_intro.py` (arranque 1: asistente de área/fecha/hora completado,
    apagado, reencendido en caliente y apagado) sobre una copia de `runs/esc184/escalera.nand`, y se
    guarda junto a ella como `perfil-camara/{perfil.nand,reloj.bin}` más la memoria del sub-micro si
    el modelo la dejó (`micro.bin`). Es lo que necesita cualquier medida de tiempos: con el reloj
    perdido la cámara **pregunta la fecha en cada arranque** (fiel: es una cámara recién instalada) y
    con el aviso en pantalla el disparador no hace nada (D-28), así que medir sin este perfil mide el
    aviso, no el disparo.
    """
    nand = PERFIL_CAMARA / "perfil.nand"
    if not nand.exists():
        raise SystemExit(f"falta la maestra «cámara en uso»: {nand}\n"
                         "prepárala con: scripts/emu/prueba_d33_intro.py runs/d33-intro")
    return {"nand": nand, "reloj": PERFIL_CAMARA / "reloj.bin",
            "micro": PERFIL_CAMARA / "micro.bin"}


def copia_perfil(destino: Path) -> dict:
    """Copia la maestra «cámara en uso» en DESTINO y devuelve `{nand, props}` para `Sesion`.

    `props` es la cadena de `-M`: `rtc-persist` conserva el reloj y `submicro-mem` la memoria del
    micro (parche 187), que es lo que hace que la cámara no vuelva a pedir la fecha.
    """
    m = perfil_camara()
    destino.mkdir(parents=True, exist_ok=True)
    nand, reloj = destino / "perfil.nand", destino / "reloj.bin"
    shutil.copyfile(m["nand"], nand)
    if m["reloj"].exists():
        shutil.copyfile(m["reloj"], reloj)
    props = f"sony-a6000,rtc-persist={reloj}"
    micro = destino / "micro.bin"
    if m["micro"].exists():
        shutil.copyfile(m["micro"], micro)
        props += f",submicro-mem={micro}"
    return {"nand": nand, "props": props, "reloj": reloj, "micro": micro}


COTA_RESTAURAR_S = 2.0
"""Cuánto puede tardar en volver una cámara guardada (D-23, fase 3: «en un segundo»)."""

def snapshot_guardar(s: Sesion, mig: Path, *, tope: float = 180) -> dict:
    """Guarda la cámara **entera** en MIG con `migrate "exec:cat > MIG"`.

    `savevm` no existe en esta máquina: la NAND es un `mmap` de un fichero crudo y la tarjeta es
    `raw`, así que no hay ningún dispositivo de bloque donde meter la instantánea (`bdrv_all_can_snapshot`
    la rechaza).  La migración a un fichero es el mismo código de QEMU y se restaura con `-incoming`
    en otro proceso (`snapshot_restaura`).  Mientras el `migrate` corre, QEMU para la máquina: la
    fuente queda en `paused (postmigrate)` y la NAND y la SD no se tocan.
    """
    mig.unlink(missing_ok=True)
    t0 = time.time()
    s.hmp(f'migrate "exec:cat > {mig}"')
    estado = ""
    for _ in range(int(tope * 2)):
        time.sleep(0.5)
        estado = s.hmp("info migrate")
        if "completed" in estado or "failed" in estado:
            break
    lineas = estado.splitlines()
    return {
        "mig": str(mig),
        "bytes": mig.stat().st_size if mig.exists() else 0,
        "guardar_s": round(time.time() - t0, 1),
        "completado": "completed" in " ".join(ln for ln in lineas if ln.strip().startswith("Status")),
        "status": [ln.strip() for ln in lineas if ln.strip().startswith(("Status", "total time", "downtime"))],
    }


def snapshot_restaura(nand: Path, carpeta: Path, mig: Path, props: str, sd: Path, *,
                      dispara: bool = True, ventana_ms: int = 700) -> dict:
    """Arranca un QEMU con `-incoming` y mide el `load`: segundos, pantalla, IRQ, vigilante y foto.

    `restaurar_s` es tiempo **real** desde el `Popen` hasta que el monitor dice `VM status: running`
    (lo que tarda la cámara en volver a estar en marcha, driver incluido).  Después se abre una
    ventana de `-d int` con la orden `log int` del monitor —sin `-d` de arranque, para no leer
    ejecuciones anteriores al load— que es lo que distingue «vuelve y atiende interrupciones» de
    «vuelve sorda»: antes de `194` esa ventana daba **0 IRQ** y 112 000 abortos de prefetch en
    `runs/d23-antes`.  Con `dispara`, la prueba de la foto es la del arnés: `sd_fotos` por contenido
    (sha256) y `foto_valida` (>1 s).
    """
    fuera: dict = {}
    t0 = time.time()
    s = Sesion(nand, carpeta, sd=sd, rtc_lost=False,
               extra=("-M", props, "-incoming", f"exec:cat {mig}"))
    try:
        estado = ""
        for _ in range(2400):
            try:
                estado = s.hmp("info status")
            except OSError:
                pass
            if "running" in estado:
                break
            time.sleep(0.05)
        fuera["restaurar_s"] = round(time.time() - t0, 2)
        fuera["estado"] = sorted({ln.strip() for ln in estado.splitlines() if ln.strip()})
        marca = s.marca()
        s.hmp("log int")
        time.sleep(ventana_ms / 1000)
        s.hmp("log int")
        ventana = s.qemu_log()[marca:]
        fuera["irq"] = ventana.count("[IRQ]")
        fuera["abortos"] = ventana.count("Prefetch Abort") + ventana.count("Data Abort")
        png = s.captura(carpeta / "restaurado.png")
        fuera["firma"] = hashlib.sha256(png.read_bytes()).hexdigest()[:16]
        fuera["brillo"] = brillo(png)
        fuera["nand_sha256"] = hashlib.sha256(nand.read_bytes()).hexdigest()[:16]
        avisos = [ln for ln in s.qemu_log().splitlines() if "watchdog expired" in ln]
        fuera["vigilante"] = [ln.split("warning: ")[-1][:140] for ln in avisos]
        if dispara:
            antes = sd_fotos(sd)
            for intento in range(3):
                t = time.time()
                s.tecla("spc", 1500)
                while time.time() - t < 20:
                    time.sleep(0.4)
                    nuevas = sd_nuevas(antes, sd_fotos(sd))
                    if foto_valida(nuevas, time.time() - t):
                        fuera.update(foto_s=round(time.time() - t, 1), intento=intento,
                                     fotos=nuevas, antes=len(antes))
                        break
                if fuera.get("foto_s") is not None:
                    break
                try:
                    s.hmp("system_wakeup")
                except OSError:
                    break
        fuera["vigilante_total"] = [ln.split("warning: ")[-1][:140]
                                    for ln in s.qemu_log().splitlines() if "watchdog expired" in ln]
    finally:
        s.para()
    return fuera


def snapshot_prueba(carpeta: Path, *, tope_pantalla: float = 90, dispara: bool = True) -> dict:
    """Ciclo entero de D-23 sobre una copia del perfil: arranca, guarda, restaura y dispara.

    Devuelve los dos lados con sus números: `pantalla_s` (lo que cuesta llegar a la pantalla de
    disparo, que es lo que se ahorra), `guardar_s`/`bytes` (`snapshot_guardar`) y todo lo del `load`
    (`snapshot_restaura`: `restaurar_s`, `firma`, `brillo`, `irq`, `vigilante`, `foto_s`).  La NAND y
    la tarjeta se quedan en CARPETA para que la corrida sea reproducible; el `.mig` se borra al final
    salvo que se pida conservarlo con `A6K_SNAPSHOT_MIG=1`.
    """
    carpeta.mkdir(parents=True, exist_ok=True)
    perfil = copia_perfil(carpeta / "perfil")
    sd = sd_crea(carpeta / "sd.img")
    mig = carpeta / "estado.mig"
    res: dict = {}
    s = Sesion(perfil["nand"], carpeta / "vm1", sd=sd, rtc_lost=False,
               extra=("-M", perfil["props"]))
    try:
        t0 = time.time()
        while time.time() - t0 < tope_pantalla:
            time.sleep(2)
            png = s.captura(carpeta / "pantalla.png")
            if not negra(png) and not dialogo(png):
                break
        res["pantalla_s"] = round(time.time() - t0, 1)
        res["firma_listo"] = hashlib.sha256((carpeta / "pantalla.png").read_bytes()).hexdigest()[:16]
        res["brillo_listo"] = brillo(carpeta / "pantalla.png")
        res.update({f"guardar_{k}": v for k, v in snapshot_guardar(s, mig).items()})
    finally:
        s.para()
    if not res.get("guardar_completado"):
        return res
    res.update({f"load_{k}": v for k, v in
                snapshot_restaura(perfil["nand"], carpeta / "vm2", mig, perfil["props"], sd,
                                  dispara=dispara).items()})
    if not os.environ.get("A6K_SNAPSHOT_MIG"):
        mig.unlink(missing_ok=True)
    return res


def tiempos_arranque(nand: Path | str, carpeta: Path, *, tope: int = 120,
                     accel: str | None = None) -> dict:
    """Tiempos con la cámara **en uso**: a pantalla de disparo y del disparo al JPEG completo.

    `nand="perfil"` mide sobre una copia de la maestra `perfil_camara()` (asistente hecho y reloj
    conservado, `rtc-persist` + `submicro-mem`); con una ruta se mide esa NAND tal cual. La pantalla
    se confirma cuando una captura **no es negra y no es diálogo** (muestreo cada 2 s: con el aviso de
    fecha en pantalla el disparador no hace nada, D-28) y la foto, por **sha256 nuevo** con
    `foto_valida` (>1 s). La referencia de la cámara es `runs/d33-final`: 45 s y 3,2 s; medido el
    07-12 sobre el perfil, la foto sale en 3,5-4,5 s con la tarjeta de la cámara y con una de 4 GiB.
    """
    carpeta.mkdir(parents=True, exist_ok=True)
    sd = carpeta / "sd.img"
    if str(nand) == "perfil":
        perfil = copia_perfil(carpeta / "perfil")
        copia, props = perfil["nand"], perfil["props"]
    else:
        copia, props = carpeta / "p.nand", None
        subprocess.run(["cp", "--reflink=auto", str(nand), str(copia)], check=True)
    sd_crea(sd)
    s = Sesion(copia, carpeta / "vm", sd=sd, rtc_lost=False,
               extra=("-M", props) if props else (), accel=accel)
    t0, res = time.time(), {"pantalla_s": None, "foto_s": None, "fotos": []}
    try:
        while time.time() - t0 < tope:
            time.sleep(2)
            png = s.captura(carpeta / "pantalla.png")
            if not negra(png) and not dialogo(png):
                res["pantalla_s"] = round(time.time() - t0, 1)
                res["brillo"] = brillo(png)
                break
        antes = sd_fotos(sd)
        for _ in range(3):                         # el primer disparo tras reposo se lo come el invitado
            t = time.time()
            s.tecla("spc", 1500)
            while time.time() - t < 20:
                time.sleep(0.4)
                nuevas = sd_nuevas(antes, sd_fotos(sd))
                if foto_valida(nuevas, time.time() - t):
                    res["fotos"], res["foto_s"] = nuevas, round(time.time() - t, 1)
                    break
            if res["fotos"]:
                break
            s.hmp("system_wakeup")
        res["brillo_final"] = brillo(s.captura(carpeta / "final.png"))
    finally:
        s.para()
    return res


def arranques_frios(n: int = 8, tope: float = 180, hilos: int = 1, raiz: Path | None = None) -> dict:
    """`n` arranques **en frío** sobre copias de la NAND sellada; cuenta los que no llegan a `stage 2`.

    D-35: de cuatro encendidos en frío después de instalar por USB, uno se quedó en `stage 1 (loader)`
    sin escribir nada más. Se mide con `A6K_DEBUG_CONSOLE=1` y la traza `cxd_nand_*`, y cuando uno se
    atasca se guarda el **PC de las cuatro CPU** por el monitor (`cpu N` + `info registers`) y la cola
    de la traza: con eso se ve en qué espera el cargador (registro, IRQ o NAND).
    """
    import concurrent.futures
    import re

    raiz = raiz or (E / "runs" / f"loop-frio-{time.strftime('%Y%m%d-%H%M%S')}")
    raiz.mkdir(parents=True, exist_ok=True)
    os.environ.setdefault("A6K_DEBUG_CONSOLE", "1")
    os.environ.setdefault("A6K_TRACE", "cxd_nand_*")
    sel = nand_sellada()

    def cpus(s: Sesion) -> dict:
        fuera = {}
        for k in range(4):
            try:
                s.hmp(f"cpu {k}")
                m = re.search(r"PC=([0-9a-f]{8})", s.hmp("info registers"))
            except Exception:                       # noqa: BLE001 - el invitado puede haberse ido
                fuera[k] = "?"
                continue
            fuera[k] = m.group(1) if m else "?"
        return fuera

    def uno(i: int) -> dict:
        carpeta = raiz / f"b{i}"
        carpeta.mkdir(parents=True, exist_ok=True)
        nand = carpeta / "n.nand"
        subprocess.run(["cp", "--reflink=auto", str(sel), str(nand)], check=True)
        s = Sesion(nand, carpeta / "vm")
        t0, etapa1, etapa2 = time.time(), None, None
        try:
            while time.time() - t0 < tope and s.vivo():
                log = s.qemu_log()
                if etapa1 is None and "stage 1 (loader)" in log:
                    etapa1 = round(time.time() - t0, 1)
                # la NAND sellada reanuda por LD3 (no imprime «stage 2»): vale cualquiera de las dos
                if "LD3: Load Image" in log or "stage 2 — kernel" in log:
                    etapa2 = round(time.time() - t0, 1)
                    break
                time.sleep(2)
            vivo = s.vivo()
            r = {"i": i, "etapa1_s": etapa1, "etapa2_s": etapa2, "atascado": etapa2 is None,
                 "ulog": len(s.ulog()) if vivo else 0, "klog": len(s.klog()) if vivo else 0}
            if r["atascado"] and vivo:
                r["cpus"], r["traza"] = cpus(s), s.qemu_log().splitlines()[-6:]
        finally:
            s.para()
        (carpeta / "res.json").write_text(json.dumps(r, indent=1, ensure_ascii=False))
        return r

    with concurrent.futures.ThreadPoolExecutor(max_workers=hilos) as ex:
        res = list(ex.map(uno, range(n)))
    salida = {"total": n, "atascos": [r["i"] for r in res if r["atascado"]], "res": res, "raiz": str(raiz)}
    (raiz / "loop.json").write_text(json.dumps(salida, indent=1, ensure_ascii=False))
    return salida


def arranques_perfil(n: int, raiz: Path, hilos: int = 2,
                     env_extra: dict[str, str] | None = None,
                     accel: str | None = None) -> dict:
    """`n` arranques en frío del perfil «cámara en uso» con la SD de la cámara: pantalla, foto y vigilante.

    D-36/D-37: cada arranque espera la pantalla de disparo confirmada (≤ 60 s, ni negra ni diálogo), dispara
    hasta tres veces (foto nueva por sha256, `foto_valida`) y cuenta los `watchdog expired` del `qemu.log`.
    Con `hilos=2` el anfitrión va cargado, que es cuando el vigilante saltaba sin `191`.

    Desde D-37 también se guarda el **oops** del anillo klog de la cámara (`Unable to handle kernel …`): el
    vigilante solo vence en los arranques en los que el invitado toma un fallo y su camino de error
    (`die` → `em_exception_monitor` → `errind`) se queda con las interrupciones cortadas más de 500 ms.
    Sin mirar el klog, un `watchdog expired` parece del modelo y es del invitado.  Y el `peor_sin_atender_ms`
    del propio aviso del modelo dice cuánto aguantó la CPU0 sin atender su tic de 10 ms.

    `env_extra` enciende una palanca del modelo en los n arranques; sus valores admiten `{i}`,
    que se sustituye por el índice del arranque, para que cada uno deje su evidencia aparte
    (p. ej. `{"A6K_COPIA_CALIDA": str(raiz) + "/b{i}/calida"}`).
    """
    import concurrent.futures

    raiz.mkdir(parents=True, exist_ok=True)

    def uno(i: int) -> dict:
        c = raiz / f"b{i}"
        p = copia_perfil(c / "perfil")
        sd = sd_crea(c / "sd.img")
        entorno_palanca = {k: v.replace("{i}", str(i)) for k, v in env_extra.items()} if env_extra else None
        s = Sesion(p["nand"], c / "vm", sd=sd, rtc_lost=False, extra=("-M", p["props"]),
                   env_extra=entorno_palanca, accel=accel)
        t0, r = time.time(), {"i": i, "pantalla_s": None, "foto_s": None}
        try:
            while time.time() - t0 < 60:
                time.sleep(2)
                png = s.captura(c / "pantalla.png")
                if not negra(png) and not dialogo(png):
                    r["pantalla_s"] = round(time.time() - t0, 1)
                    break
            antes = sd_fotos(sd)
            for intento in range(3):
                t = time.time()
                s.tecla("spc", 1500)
                while time.time() - t < 20 and r["foto_s"] is None:
                    time.sleep(0.4)
                    if foto_valida(nuevas := sd_nuevas(antes, sd_fotos(sd)), time.time() - t):
                        r["foto_s"], r["intento"], r["fotos"] = round(time.time() - t, 1), intento, nuevas
                if r["foto_s"] is not None:
                    break
            avisos = [x for x in s.qemu_log().splitlines() if "watchdog expired" in x]
            r["vigilante"] = [x.split("warning: ")[-1][:160] for x in avisos]
            # D-37: el vigilante no salta solo; salta cuando el invitado se queda con las
            # interrupciones cortadas en su camino de error (medido: `errind` tras un oops
            # de `liro-kliro_99`).  El anillo klog lo dice y sobrevive a la corrida.
            try:
                klog = s.klog()
            except OSError:
                klog = []
            r["oops"] = [x.strip() for x in klog if "Unable to handle kernel" in x
                         or "Internal error: Oops" in x]
            # EMU-FID-LIRO-OOPS: la familia del oops, para no confundir la trampa de av-cam
            # (`0x43a3aa5a`, la que dispara el vigilante) con otro fallo del invitado.
            r["oops_pc"] = oops_pc(klog)
            r["cruces"] = [x.split("(peor del arranque ")[-1].split(" ms)")[0] for x in avisos
                           if "peor del arranque" in x]
            # evidencia por arranque: el anillo tal cual, para poder fechar el oops y el resume
            # sin volver a arrancar la máquina (lo leen las fichas D-37 / EMU-FID-LIRO-*)
            (c / "klog.txt").write_text("\n".join(klog))
        finally:
            s.para()
            for f in (p["nand"], sd):
                f.unlink(missing_ok=True)
        return r

    with concurrent.futures.ThreadPoolExecutor(max_workers=hilos) as ex:
        res = list(ex.map(uno, range(n)))
    salida = {"total": n, "vigilante": sum(bool(r["vigilante"]) for r in res),
              "oops": sum(bool(r["oops"]) for r in res),
              "oops_trampa": sum(TRAMPA_DIV0 in r["oops_pc"] for r in res),
              "sin_pantalla": sum(r["pantalla_s"] is None for r in res),
              "sin_foto": sum(r["foto_s"] is None for r in res), "res": res}
    (raiz / "perfil.json").write_text(json.dumps(salida, indent=1, ensure_ascii=False))
    return salida


# ---------------------------------------------------------------------------------------------------
# `/setting` (nflasha2) por fichero (D-25)
#
# La cámara monta `nflasha2` —13 MiB, FAT12— y ahí viven `/setting/Backup.bin` y
# `/setting/updater/mode`.  En el **volcado lógico** de la cámara (`dev_nflasha.bin`, la tabla BOS)
# esa partición empieza en `0x640000` (`partinf.conf:16-17`, `0300_partconf`), y por eso
# `instala_paquete_nand.instala()` escribe ahí con mtools.
#
# La NAND del modelo **no** es ese volcado: es el chip (parche `184`), `DATA(512 MiB) + XTRA(2 MiB) +
# BMAP(32 KiB)`, página en `(blk·64 + pg)·2048`, bloque físico `2·par + plano`, y el reparto
# lógico→físico lo hace `mumin_map_tulist` del invitado con la lista de tuplas del eSRAM.  Medido en
# `runs/esc184/escalera.nand`: el sector de arranque de `nflasha2` de la cámara (los mismos 64 B, con
# su número de volumen) está en **`0x14440000`** = bloque físico 2594 (par 1297, plano 0), y de las
# 26 624 sectores del volumen solo 10 007 caen en el mismo desplazamiento relativo: el volumen está
# repartido, que es por lo que `mcopy` de la FAT cruda lista el directorio y devuelve un `Backup.bin`
# del tamaño correcto **sin** `BK4` (la ficha D-25).  El desplazamiento no es una constante de la
# cámara: con el chip anterior (4096 B de página, bloques de 256 KiB) la misma FAT aparecía en
# `0x12D00000` = bloque 1204.  Cambia con la geometría, luego es el reparto.
#
# Quien conoce el reparto es el invitado: `a6kcopy` dentro de su initramfs de provisión copia
# `/dev/nflasha2` a RAM (`vuelca2.cpio`, PA 0x91000000) y la escribe de vuelta desde la ventana
# `provision=` del modelo (`A6KP` + longitud en 0x40000000, la misma que usa `provision.sh`).  El
# anfitrión solo pone los bytes de la FAT, que es lo que sabe hacer mtools.
SETTING_BYTES = 0xD00000          # nflasha2: 13 MiB (`partinf.conf`: 0x00D00000)
SETTING_PA = 0x91000000           # donde `provision/vuelca2.sh` deja el volumen
PROVISION = E / "provision"       # initramfs de provisión del emulador (mkinitramfs.py)
KERNEL_PROVISION = (E / "firmware/unpacked/firmware.tar_unpacked/0700_part_image"
                    / "dev/nflasha3_unpacked_unpacked/vmlinux.bin")


def _initramfs(nombre: str, guion: str) -> Path:
    """Compone un initramfs de provisión con `guion` como `/init` y devuelve el `.cpio`.

    `mkinitramfs.py` resuelve el guion respecto de `provision/`, así que el `.sh` se deja ahí (como
    hace `lee_particiones.sh` con `init-ro.sh`).  Se rehace cada vez: son 100 ms y evita quedarse con
    un initramfs viejo.
    """
    if not PROVISION.is_dir():
        raise SystemExit(f"falta el initramfs de provisión del arnés: {PROVISION}\n"
                         f"móntalo con: scripts/emu/montar.sh")
    sh, cpio = PROVISION / f"{nombre}.sh", PROVISION / f"{nombre}.cpio"
    sh.write_text(guion, encoding="utf-8")
    subprocess.run([sys.executable, "-I", str(PROVISION / "mkinitramfs.py"), str(cpio), sh.name],
                   check=True, capture_output=True, cwd=PROVISION)
    return cpio


def _hmp(sock: Path, *ordenes: str) -> str:
    s = socket.socket(socket.AF_UNIX)
    s.settimeout(30)
    s.connect(str(sock))
    out = b""

    def lee() -> bytes:
        b = b""
        while not b.endswith(b"(qemu) "):
            c = s.recv(65536)
            if not c:
                raise OSError("el monitor de QEMU se cerró")
            b += c
        return b
    lee()
    for o in ordenes:
        s.sendall(o.encode() + b"\n")
        out += lee()
    s.close()
    return out.decode(errors="replace")


def _initramfs_arranca(carpeta: Path, cpio: Path, patron: str, *, provision: Path | None = None,
                       tope: float = 240) -> tuple[subprocess.Popen, Path]:
    """Arranca la pila NAND del invitado con `cpio` y espera `patron` en la consola.

    Devuelve el proceso **vivo** y su socket de monitor: quien necesite la RAM (`pmemsave`) tiene que
    pedírsela antes de cerrarlo.  `_initramfs_corre` es el atajo para quien no necesita nada más.
    """
    if not KERNEL_PROVISION.is_file():
        raise SystemExit(f"falta el núcleo del actualizador para el initramfs de provisión: "
                         f"{KERNEL_PROVISION} (monta el arnés con scripts/emu/montar.sh)")
    mapa = ["-M", f"sony-a6000,debug-console=on,nand={carpeta / 'n.nand'},audiodev=snd0"
            + (f",provision={provision}" if provision else "")]
    log, sock = carpeta / "qemu.log", carpeta / "mon.sock"
    sock.unlink(missing_ok=True)
    p = subprocess.Popen([str(E / "qemu/build/qemu-system-arm"), *mapa, "-audiodev", "none,id=snd0",
                          "-m", "1G", "-kernel", str(KERNEL_PROVISION), "-initrd", str(cpio),
                          "-display", "none", "-serial", "null", "-serial", "null",
                          "-serial", f"file:{log}", "-monitor", f"unix:{sock},server,nowait"],
                         cwd=E, stdout=subprocess.DEVNULL, stdin=subprocess.DEVNULL,
                         stderr=(carpeta / "qemu.err").open("wb"))   # sin esto, un fallo del modelo no se ve
    fin = time.time() + tope
    while time.time() < fin:
        if log.exists() and patron in log.read_text(errors="replace"):
            return p, sock
        if p.poll() is not None:
            break
        time.sleep(1)
    if p.poll() is None:
        p.kill()
    try:
        p.wait(10)
    except subprocess.TimeoutExpired:
        p.kill()
    texto = log.read_text(errors="replace") if log.exists() else ""
    err = carpeta / "qemu.err"
    if err.exists():
        texto += "\n[stderr]\n" + err.read_text(errors="replace")
    raise RuntimeError(f"el initramfs `{cpio.name}` no llegó a «{patron}» en {tope:.0f} s; "
                       f"cola de {log}:\n" + "\n".join(texto.splitlines()[-8:]))


def _initramfs_corre(carpeta: Path, cpio: Path, patron: str, *, provision: Path | None = None,
                     tope: float = 240) -> str:
    """`_initramfs_arranca` y cierra el invitado: para lo que solo necesita que la orden salga bien."""
    p, _ = _initramfs_arranca(carpeta, cpio, patron, provision=provision, tope=tope)
    try:
        return (carpeta / "qemu.log").read_text(errors="replace")
    finally:
        if p.poll() is None:
            p.kill()
        p.wait(10)


def _mtools(imagen: Path, orden: str, *args: str, tope: int = 180) -> str:
    """`mcopy`/`mdir` sobre el volumen extraído (masa de la FAT la lleva mtools, no el arnés)."""
    sobre = ["-o"] if orden in ("mcopy", "mdel", "mmove") else []   # mdir no lo acepta
    r = subprocess.run([orden, *sobre, "-i", str(imagen), *args], check=False, capture_output=True,
                       text=True, timeout=tope, stdin=subprocess.DEVNULL,
                       env=os.environ | {"MTOOLS_SKIP_CHECK": "1"})
    if r.returncode:
        raise RuntimeError(f"mtools falló ({orden}): {r.stderr.strip()}")
    return r.stdout


def setting_volumen(nand: Path, carpeta: Path) -> Path:
    """Extrae `nflasha2` de `nand` a `carpeta/setting.img` (13 MiB) **a través del invitado**.

    Trabaja sobre una copia reflink de `nand` (el invitado escribe la NAND al arrancar, D-21).
    """
    carpeta.mkdir(parents=True, exist_ok=True)
    copia = carpeta / "n.nand"
    if not copia.exists():
        subprocess.run(["cp", "--reflink=auto", str(Path(nand).resolve()), str(copia)], check=True)
    cpio = _initramfs("vuelca-setting", """#!/bin/sh
export PATH=/bin
mount -t proc proc /proc
insmod /kmod/devno.ko
insmod /kmod/dmac.ko pri_mode_ch_0_3=1 pri_mode_ch_4_7=1
insmod /kmod/ldec.ko
insmod /kmod/lld.ko
insmod /kmod/nand.ko boot_mode=1
mknod /dev/nflasha2 b 252 2
a6kcopy -f2p /dev/nflasha2 0x91000000
echo "a6k-setting: leido"
exec /bin/sh
""")
    p, sock = _initramfs_arranca(carpeta, cpio, "a6k-setting: leido")
    img = carpeta / "setting.img"
    try:                       # la RAM se saca con el invitado todavía vivo (el monitor escucha)
        _hmp(sock, f'pmemsave {SETTING_PA:#x} {SETTING_BYTES:#x} "{img}"')
    finally:
        if p.poll() is None:
            p.kill()
        p.wait(10)
    if not img.exists() or img.stat().st_size != SETTING_BYTES:
        raise RuntimeError(f"la extracción de nflasha2 salió mal: {img} "
                           f"({img.stat().st_size if img.exists() else 'no existe'} B)")
    return img


def setting_lee(nand: Path, nombre: str = "Backup.bin", carpeta: Path | None = None) -> bytes:
    """Bytes de `/setting/<nombre>` de una NAND del modelo, leídos **por el invitado** (D-25).

    `a6kcopy` deja `nflasha2` en RAM y el anfitrión se la lleva con `pmemsave`; a partir de ahí es un
    volumen FAT12 normal y lo lee mtools.  Sin el invitado no se puede: el fichero es el chip y la
    partición está repartida por bloques físicos (ver la nota de arriba).
    """
    with tempfile.TemporaryDirectory(dir=MAQ) as t:
        img = setting_volumen(Path(nand), Path(carpeta or t))
        destino = Path(t) / Path(nombre).name
        _mtools(img, "mcopy", f"::/{nombre}", str(destino))
        return destino.read_bytes()


def setting_escribe(nand: Path, datos: bytes, nombre: str = "Backup.bin",
                    salida: Path | None = None, carpeta: Path | None = None) -> dict:
    """Deja `datos` como `/setting/<nombre>` en una **copia** de `nand` (por omisión `<nand>-setting.nand`).

    Camino: se extrae el volumen con el invitado, se escribe el fichero en esa FAT con mtools (que
    recalcula FAT y directorio), y el invitado lo vuelve a programar en `/dev/nflasha2` desde la
    ventana `provision=`.  Se relee al final para devolver lo que quedó.
    """
    origen = Path(nand).resolve()
    destino = Path(salida) if salida else origen.with_name(origen.stem + "-setting.nand")
    if destino.resolve() != origen:
        subprocess.run(["cp", "--reflink=auto", str(origen), str(destino)], check=True)
    with tempfile.TemporaryDirectory(dir=MAQ) as t:
        tmp = Path(carpeta or t)
        img = setting_volumen(destino, tmp)
        fichero = Path(t) / Path(nombre).name
        fichero.write_bytes(datos)
        _mtools(img, "mcopy", str(fichero), f"::/{nombre}")
        cpio = _initramfs("pon-setting", """#!/bin/sh
export PATH=/bin
mount -t proc proc /proc
insmod /kmod/devno.ko
insmod /kmod/dmac.ko pri_mode_ch_0_3=1 pri_mode_ch_4_7=1
insmod /kmod/ldec.ko
insmod /kmod/lld.ko
insmod /kmod/nand.ko boot_mode=1
mknod /dev/nflasha2 b 252 2
a6kcopy 0x40000000 auto /dev/nflasha2
sync
echo "a6k-setting: escrito"
exec /bin/sh
""")
        # el volumen viaja en la ventana `provision=` del modelo (A6KP + longitud): `a6kcopy` lo lee de
        # 0x40000000 y lo programa en /dev/nflasha2, que es el único camino que conoce el reparto.
        _initramfs_corre(tmp, cpio, "a6k-setting: escrito", provision=img)
        # el invitado escribió en la copia de trabajo: sus bytes vuelven a DESTINO antes de releer
        subprocess.run(["cp", "--reflink=auto", "--remove-destination", str(tmp / "n.nand"),
                        str(destino)], check=True)
        (tmp / "setting.img").unlink(missing_ok=True)
        (tmp / "n.nand").unlink(missing_ok=True)
        img2 = setting_volumen(destino, tmp)
        leido = Path(t) / "leido.bin"
        _mtools(img2, "mcopy", f"::/{nombre}", str(leido))
        # se compara **dentro** del temporal: fuera ya no existe
        vuelta = leido.read_bytes()
    return {"nand": str(destino), "nombre": nombre, "bytes": len(datos),
            "leidos": len(vuelta), "sha256": hashlib.sha256(vuelta).hexdigest(),
            "igual": vuelta == datos}


def vuelca(nand: Path, salida: Path) -> Path:
    salida.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["./vuelca_wbi.sh", str(nand.resolve()), str(salida.resolve())], check=True, cwd=E,
                   stdout=subprocess.DEVNULL)
    return salida


# D-35: de cuatro encendidos en frío después de instalar por USB, uno se quedó en `stage 1 (loader)`
# (`runs/esc-sin113`: `avance.json` con una fila, `klog: 0`, y el `vm/qemu.log` sin escribir en 5 min).
# Un `stage 1` normal tarda ~1 s y el `stage 2` del actualizador 1,8 s, así que 4 min sin mover
# `klog`/`ulog` es un atasco y no una etapa lenta.
UMBRAL_ATASCO_S = 240.0
# Tope del arnés, no umbral que tape el rojo: cuando el `atasco` salta se espera esta gracia por si
# era una etapa lenta y **se cierra la corrida como NO sellada** (`corte: "atasco"`, con su
# `atasco.json`). Sin esto, una escalera USB atascada gastaba los 30 min del tope de la escalera
# esperando un `SSBI` que no iba a llegar: medido el 08-12, 28,6 de los 53,8 min de `runs/d35/usb1`
# (la última escritura en la NAND es de las 04:39:46 y la corrida acabó a las 05:08:21).
GRACIA_ATASCO_S = 90.0


def corta_por_atasco(t_atasco: float | None, ahora: float) -> bool:
    """¿Ya se puede cerrar la corrida porque el encendido no avanza? (D-35)

    `t_atasco` es cuándo saltó el `atasco`; se deja pasar `GRACIA_ATASCO_S` por si era una etapa
    lenta. Es un tope del arnés: la corrida se cierra **no sellada**, no se da por buena.
    """
    return t_atasco is not None and ahora - t_atasco >= GRACIA_ATASCO_S


def marcas_cargador(qemu_log: str, tope: int = 12) -> list[str]:
    """Las últimas marcas de etapa del cargador y del núcleo de un `qemu.log` (D-35).

    Se filtra a propósito: con `A6K_TRACE=cxd_nand_*` el log son decenas de miles de líneas de traza
    y lo único que localiza el atasco es en qué etapa se quedó.
    """
    return [ln.split("info: ")[-1][:120] for ln in qemu_log.splitlines()
            if "stage 1" in ln or "stage 2" in ln or "LD3:" in ln or "power-on" in ln][-tope:]


def avanza(anterior: dict | None, fila: dict) -> bool:
    """¿La cámara hizo algo entre dos muestras de `escalera`? (D-35)

    Se mira el **anillo del núcleo**: cuántas líneas tiene y cuál es la última. El `ulog` no sirve
    para esto —es un anillo que se reescribe y su cuenta oscila sola— y por eso el 08-12 un encendido
    parado en la última etapa de la escalera contaba como «vivo»: `klog` 345 y la misma última línea
    durante 400 s, con `ulog` oscilando 313-317.
    """
    if anterior is None:
        return True
    return anterior["klog"] != fila["klog"] or anterior["ultima"] != fila["ultima"]


def atasco(avance: list[dict], quieto_s: float, umbral: float = UMBRAL_ATASCO_S) -> dict | None:
    """Evidencia de un encendido que no avanza, o None si va bien.

    `avance` son las filas de `avance.json` (solo se añade fila cuando cambian `klog` o `ulog`) y
    `quieto_s` los segundos desde el último cambio. Se devuelve lo justo para saber qué pasó; el
    llamador añade las CPU y la cola de la consola, que cuestan consultas al monitor.
    """
    if not avance or quieto_s < umbral:
        return None
    return {"quieto_s": round(quieto_s, 1), "filas": len(avance), "avance_ultimo": avance[-1],
            "umbral_s": umbral}


def puerto_libre() -> int:
    """Un puerto TCP libre en 127.0.0.1, para el cable USB virtual de `escalera` (D-35).

    El modelo escucha el gadget en `usb-socket=127.0.0.1:PUERTO` y `pmca-console.py` se conecta ahí:
    con el puerto fijo, dos escaleras a la vez se pisan y una de las dos no arranca.
    """
    s = socket.socket()
    try:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]
    finally:
        s.close()


def esperando_pc(qemu_log: str) -> bool:
    """El actualizador está en modo actualización esperando al PC, no sellando (D-18).

    `Darwin: state 4 (update mode)` es la petición del invitado al sub-micro para entrar en
    actualización (protocolo de `ud_darwin_init`, E24-02 §2) y la repite mientras nadie le manda el
    paquete; el que instala es el PC (`0x14`/`0x15`). Medido: `runs/dev-viejo` (443 `state 4` en 8 min,
    0 `Kernel Jump`, 0 `SSBI Create`) frente a `runs/esc184` (`--usb`, con PC: sella y encadena `LD3`).
    """
    if "Darwin: state 4" not in qemu_log:
        return False
    return "SSBI Create Completed!" not in qemu_log and "LD3: Load Image" not in qemu_log


def instala_usb(s: Sesion, dat: Path, puerto: int, log: Path, minutos: float = 40) -> bool:
    """Instalación como en la cámara: `pmca-console.py firmware -f DAT` por el cable USB virtual. La cámara pasa al
    núcleo del actualizador (nflasha1, Loader3 lo elige por /setting/updater/mode) y Darwin escribe las particiones."""
    env = os.environ | {"A6K_USB": f"127.0.0.1:{puerto}", "PYTHONPATH": "."}
    # el gadget USB solo arranca en la pantalla de disparo: «Cancelar» en el diálogo de fecha de una NAND sin reloj
    for k in ("down", "ret"):
        s.tecla(k)
        time.sleep(3)
    time.sleep(20)
    with log.open("wb") as f:
        p = subprocess.Popen([sys.executable, "-u", "pmca-console.py", "firmware", "-d", "socket", "-f",
                              str(dat.resolve())], cwd=PMCA, env=env, stdout=f, stderr=subprocess.STDOUT)
        fin = time.time() + minutos * 60
        while p.poll() is None and time.time() < fin:
            time.sleep(15)
            # tras SWITCH_MODE la cámara pide confirmar el reinicio con OK (RE_USB_HOST_PATH §9); en modo
            # actualizador las teclas no hacen nada
            if "camera in updater mode" not in log.read_text(errors="replace") and s.vivo():
                s.tecla("ret")
        if p.poll() is None:
            p.kill()
        r = p.wait()
    texto = log.read_text(errors="replace")
    print("usb:", " | ".join(ln for ln in texto.splitlines() if ln.strip())[-400:])
    return r == 0 and "100%" in texto


def instala_usb_reintentos(s: Sesion, dat: Path, puerto: int, carpeta: Path, intentos: int = 3) -> bool:
    """Como en la cámara (R49, 28/29-11): un NG de Darwin (`Response error: 0x1063`) queda enganchado hasta un ciclo de
    alimentación; tras él la cámara vuelve al actualizador (/setting/updater/mode sigue) y se repite `firmware`."""
    for i in range(1, intentos + 1):
        log = carpeta / f"usb-{i}.log"
        if instala_usb(s, dat, puerto, log) if i == 1 else _firmware(s, dat, puerto, log):
            return True
        if "0x1063" not in log.read_text(errors="replace") or not s.vivo():
            return False
        print(f"usb: NG de Darwin en el intento {i}; ciclo de alimentación y reintento")
        s.hmp("system_reset")
        time.sleep(90)
    return False


def _firmware(s: Sesion, dat: Path, puerto: int, log: Path, minutos: float = 40) -> bool:
    env = os.environ | {"A6K_USB": f"127.0.0.1:{puerto}", "PYTHONPATH": "."}
    with log.open("wb") as f:
        r = subprocess.run([sys.executable, "-u", "pmca-console.py", "firmware", "-d", "socket", "-f",
                            str(dat.resolve())], cwd=PMCA, env=env, stdout=f, stderr=subprocess.STDOUT,
                           timeout=minutos * 60, check=False).returncode
    texto = log.read_text(errors="replace")
    print("usb:", " | ".join(ln for ln in texto.splitlines() if ln.strip())[-300:])
    return r == 0 and "100%" in texto


def escalera(paquete: Path | None, carpeta: Path, *, setting: list[Path] = (), minutos: float = 20,
             dump: Path | None = DUMP, usb: bool = False, puerto: int | None = None,
             updater: bool = False) -> dict:
    """Instala, deja correr la escalera BIS sin tocar nada hasta `SSBI Create Completed!` y vuelca nflasha5.
    usb=True instala el .dat por el cable USB virtual con el actualizador de Sony (Darwin) sobre la NAND de la cámara,
    en vez de escribir las particiones desde el PC; la escalera arranca sola al reiniciar, como en la cámara.

    Topes del arnés (no umbrales que tapen el rojo; un cierre por tope deja la corrida NO sellada y
    se apunta en `corte`): `minutos` es el tope de la escalera ya instalada; si el encendido deja de
    avanzar, `UMBRAL_ATASCO_S` (240 s sin mover el anillo del núcleo) marca el atasco y
    `GRACIA_ATASCO_S` (90 s) después la corrida se cierra con `corte: "atasco"` y su `atasco.json`.
    """
    carpeta.mkdir(parents=True, exist_ok=True)
    # por USB se parte de la cámara tal como está (reanudando su WBI, como la cámara real)
    n = nand(None if usb else paquete, carpeta / "escalera.nand", dump=dump, setting=setting,
             modo_actualizador=updater or usb)
    # `rtc-lost=on` va por defecto en `Sesion`: la WBI de la cámara se sella con la palabra de traspaso
    # 0x800210E4 = 1 (reloj sin fijar; medido en la 4.11 sellada en cámara). Con 0, udate toma el reloj del
    # submicro emulado y la WBI difiere de la de la cámara.
    puerto = puerto or puerto_libre()       # dos escaleras a la vez no pueden compartir el cable
    extra = ("-M", f"sony-a6000,usb-socket=127.0.0.1:{puerto}") if usb else ()
    if traza := os.environ.get("A6K_TRACE"):     # p. ej. `cxd_nand_*`: la traza va a CARPETA/vm/qemu.log
        extra = (*extra, "-trace", f"enable={traza}")
    s = Sesion(n, carpeta / "vm", extra)
    fin, sellado = time.time() + minutos * 60, False
    try:
        if usb:
            if paquete.suffix != ".dat":
                raise ValueError("la instalación por USB necesita el firmware_packed.dat")
            time.sleep(60)          # reanudación hasta la pantalla de disparo
            if not instala_usb_reintentos(s, paquete, puerto, carpeta):
                raise RuntimeError(f"la instalación por USB falló: {carpeta}/usb-*.log")
            fin = time.time() + minutos * 60
        # Cada 15 s se anota el avance y cada minuto se guarda la pantalla del invitado: la escalera pinta su
        # propio progreso, y el anillo de klog por sí solo ya engañó una vez (D-12).
        avance, ultimo_png, ultimo_cambio, ev_atasco, t_atasco, corte = [], 0.0, time.time(), None, None, None
        while time.time() < fin and s.vivo():
            time.sleep(15)
            klog = s.klog()
            fila = {"t": round(time.time() - (fin - minutos * 60), 1), "klog": len(klog),
                    "ulog": len(s.ulog()), "ultima": klog[-1][:120] if klog else ""}
            anterior = avance[-1] if avance else None
            if anterior is None or (anterior["klog"], anterior["ulog"]) != (fila["klog"], fila["ulog"]):
                avance.append(fila)
                (carpeta / "avance.json").write_text(json.dumps(avance, indent=1, ensure_ascii=False))
            if avanza(anterior, fila):
                ultimo_cambio = time.time()
            # D-35: si el encendido no avanza, se guarda el estado del invitado (no se corta nada).
            if ev_atasco is None and (ev := atasco(avance, time.time() - ultimo_cambio)) is not None:
                try:
                    ev["cpus"] = {f"cpu{i}": (None if (pc := s.pc(i)) is None else hex(pc))
                                  for i in range(4)}
                    ev["klog"], ev["ulog"] = len(klog), len(s.ulog())
                    ev["marcas"] = marcas_cargador(s.qemu_log())
                except OSError as e:      # el monitor ya no contesta: se guarda lo que haya
                    ev["cpus"] = f"no: {e}"
                ev_atasco, t_atasco = ev, time.time()
                (carpeta / "atasco.json").write_text(json.dumps(ev, indent=1, ensure_ascii=False))
            # Tope del arnés (D-35): un encendido atascado se detecta en minutos, no en la hora del
            # tope de la escalera. Se cierra NO sellada y con `atasco.json`, no se da por buena.
            if corta_por_atasco(t_atasco, time.time()):
                corte = "atasco"
                break
            if time.time() - ultimo_png > 60:
                ultimo_png = time.time()
                s.captura(carpeta / f"pantalla-{int(ultimo_png) % 100000}.png")
            if any(SELLADO.decode() in ln for ln in klog):
                sellado, corte = True, "sellada"
                time.sleep(20)          # que termine pm_finish y el arranque
                s.captura(carpeta / "pantalla.png")
                break
    finally:
        (carpeta / "klog.txt").write_text("\n".join(s.klog()))
        (carpeta / "ulog.txt").write_text("\n".join(s.ulog()))
        s.para()
    pasos = [ln.split("info: ")[-1] for ln in s.qemu_log().splitlines() if "LD3" in ln or "OFF_BY_BIS" in ln]
    # Fidelidad del devinfo: con el de la cámara (defecto del modelo, parche 182) la escalera **no**
    # sella (medido: reinicia a 1,67 s, D-30), así que estas corridas van con `antiguo`, que no es el
    # valor de la cámara. Se dice en el JSON para que ningún veredicto de sellado se lea como fiel.
    devinfo_usado = os.environ.get("A6K_DEVINFO", "camara")
    fiel = devinfo_usado.strip().lower() in ("camara", "cámara", "real")
    res = {"sellada": sellado, "corte": corte, "pasos": pasos, "nand": str(n), "atasco": ev_atasco,
           "esperando_pc": esperando_pc(s.qemu_log()),
           "devinfo": devinfo_usado, "devinfo_fiel": fiel,
           "nota_fidelidad": None if fiel else
           "el devinfo NO es el de la cámara: la escalera se corre con `antiguo` porque con el real no "
           "sella (D-30, C-17); el sellado no predice la cámara en este punto"}
    if os.environ.get("A6K_DEBUG_CONSOLE"):
        # D-35: la consola de depuración cambia el `console=` del invitado y la escalera por USB deja de
        # sellar — 4 de 4 corridas con consola terminan sus 5 pasos y se quedan en `Restarting system`
        # (`klog` 344-345, sin `SSBI`), frente a las que sellan sin ella a los 90 s de instalar. Se dice
        # en el JSON para que un `sellada: false` de una corrida con consola no se lea como del modelo.
        res["aviso_consola"] = ("`A6K_DEBUG_CONSOLE=1`: con la consola de depuración puesta la escalera "
                                "por USB no sella (4 de 4 medidas, D-35/`EMU-FID-ESCALERA-CONSOLA`); "
                                "para medir el sellado, sin consola")
    if res["esperando_pc"]:
        # D-18: esto es el modo actualización del actualizador esperando al PC, no una escalera rota.
        res["nota_updater"] = (
            "el actualizador está en `Darwin: state 4 (update mode)` esperando al PC: sin host no "
            "instala ni corre la escalera. El camino que instala es `escalera <…>.dat <CARPETA> --usb` "
            "(Darwin por el cable USB virtual, como la cámara con el PC conectado)")
    if sellado:
        res["nflasha5"] = str(vuelca(n, carpeta / "nflasha5.bin"))
    (carpeta / "escalera.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))
    return res


class Servicio:
    """Lo que usa la pestaña «Máquina completa» del lanzador del arnés: una tarea larga a la vez (montar, escalera)
    en segundo plano y una cámara emulada en marcha para mirar y pulsar teclas."""

    DMM = ROOT / "build/film-pb1-dmm/DmmConfig.bin"   # mapa DMM corregido que ya tiene la cámara en /setting

    def __init__(self, raiz: Path | None = None) -> None:
        import threading
        self.raiz = raiz or MAQ / "arnes"
        self.lock = threading.Lock()
        self.tarea: str | None = None
        self.log: list[str] = []
        self.resultado: dict | None = None
        self.ses: Sesion | None = None
        self.camui: subprocess.Popen | None = None

    def _apunta(self, t: str) -> None:
        self.log = (self.log + [f"{time.strftime('%H:%M:%S')} {t}"])[-200:]

    def _lanza(self, nombre: str, fn) -> dict:
        import contextlib
        import io
        import threading
        with self.lock:
            if self.tarea:
                raise RuntimeError(f"ocupado: {self.tarea}")
            self.tarea, self.resultado = nombre, None

        class Linea(io.TextIOBase):
            def write(s, x: str) -> int:
                for ln in x.splitlines():
                    if ln.strip():
                        self._apunta(ln)
                return len(x)

        def corre() -> None:
            try:
                with contextlib.redirect_stdout(Linea()):
                    self.resultado = fn()
                self._apunta(f"{nombre}: hecho")
            except Exception as e:  # noqa: BLE001 — se muestra en la página
                self._apunta(f"{nombre}: ERROR {e}")
                self.resultado = {"error": str(e)}
            finally:
                self.tarea = None
        threading.Thread(target=corre, daemon=True).start()
        return {"tarea": nombre}

    def estado(self) -> dict:
        ses = None
        if self.ses:
            vivo = self.ses.vivo()
            ses = {"viva": vivo, "pasos": [ln.split("info: ")[-1] for ln in self.ses.qemu_log().splitlines()
                                           if "LD3" in ln or "power" in ln][-12:]}
            if vivo:
                try:
                    ses["klog"] = self.ses.klog()[-14:]
                except OSError:
                    pass
        return {"motor": (E / "qemu/build/qemu-system-arm").exists(), "trabajo": str(self.raiz),
                "tarea": self.tarea, "log": self.log[-40:], "resultado": self.resultado, "sesion": ses}

    def montar(self) -> dict:
        return self._lanza("montar", lambda: (montar(), {"motor": str(E)})[1])

    def escalera(self, paquete: str, *, dmm: bool = True, sintetica: bool = False, minutos: float = 20) -> dict:
        p = Path(paquete).expanduser()
        if not p.is_file():
            raise ValueError(f"no existe el paquete {p}")
        carpeta = self.raiz / f"escalera-{time.strftime('%Y%m%d-%H%M%S')}"
        setting = [self.DMM] if dmm and self.DMM.is_file() else []
        return self._lanza("escalera", lambda: escalera(p, carpeta, setting=setting, minutos=minutos,
                                                        dump=None if sintetica else DUMP))

    def arrancar(self, nand_ruta: str = "", sd: str = "", sensor: str = "") -> dict:
        if self.ses and self.ses.vivo():
            raise RuntimeError("ya hay una cámara en marcha")
        n = Path(nand_ruta).expanduser() if nand_ruta else None
        if n is None:   # la última escalera sellada
            hechas = sorted(self.raiz.glob("escalera-*/escalera.nand"))
            if not hechas:
                raise ValueError("no hay ninguna NAND: haz antes una escalera o da la ruta")
            n = hechas[-1]
        carpeta = self.raiz / f"sesion-{time.strftime('%Y%m%d-%H%M%S')}"
        carpeta.mkdir(parents=True)
        copia = carpeta / "sesion.nand"
        subprocess.run(["cp", "--reflink=auto", str(n), str(copia)], check=True)
        sd_img = None
        if sd:   # carpeta del anfitrión → imagen de SD de a6k
            sd_img = sd_crea(carpeta / "sd.img", Path(sd).expanduser())
        self.ses = Sesion(copia, carpeta, sd=sd_img, sensor=Path(sensor).expanduser() if sensor else None)
        self._apunta(f"cámara arrancada desde {n}")
        return {"carpeta": str(carpeta)}

    def cuerpo(self, puerto: int = 8642) -> dict:
        """Cuerpo de cámara de a6k-emulator (tools/camui.py) enganchado por QMP a la cámara en marcha."""
        if not (self.ses and self.ses.vivo()):
            raise RuntimeError("no hay cámara en marcha")
        if not (self.camui and self.camui.poll() is None):
            self.camui = subprocess.Popen([sys.executable, str(E / "tools/camui.py"), "--qmp", str(self.ses.qmp),
                                           "--port", str(puerto)], cwd=E, stdout=subprocess.DEVNULL,
                                          stderr=subprocess.DEVNULL)
        return {"url": f"http://127.0.0.1:{puerto}/"}

    def parar(self) -> dict:
        if self.camui and self.camui.poll() is None:
            self.camui.terminate()
        if self.ses:
            self.ses.para()
            self._apunta("cámara parada")
        return {"ok": True}

    def tecla(self, k: str) -> dict:
        if not (self.ses and self.ses.vivo()):
            raise RuntimeError("no hay cámara en marcha")
        if not re.fullmatch(r"[a-z0-9_\-]{1,20}", k):
            raise ValueError("tecla no válida")
        self.ses.tecla(k)
        return {"ok": True}

    def captura(self) -> bytes:
        if not (self.ses and self.ses.vivo()):
            raise RuntimeError("no hay cámara en marcha")
        return self.ses.captura(self.ses.dir / "pantalla.png").read_bytes()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="orden", required=True)
    sub.add_parser("montar")
    for nombre in ("nand", "escalera"):
        a = sub.add_parser(nombre)
        a.add_argument("paquete")
        a.add_argument("salida", type=Path)
        a.add_argument("--setting", nargs="*", type=Path, default=[])
        a.add_argument("--sintetica", action="store_true", help="NAND sin cámara (mknand_synth de bionz-x-research)")
        a.add_argument("--dump", type=Path, default=DUMP)
        if nombre == "escalera":
            a.add_argument("--minutos", type=float, default=20)
            a.add_argument("--usb", action="store_true", help="instalar el .dat por el cable USB virtual (Darwin)")
            a.add_argument("--puerto", type=int, default=None,
                           help="puerto del cable USB virtual (por omisión, uno libre: dos escaleras a la vez)")
            a.add_argument("--updater", action="store_true",
                           help="deja /setting/updater/mode y arranca el núcleo del actualizador: Darwin se "
                                "queda esperando al PC (`Darwin: state 4`) e informa `esperando_pc`; para "
                                "instalar de verdad, `--usb`")
    a = sub.add_parser("arrancar")
    a.add_argument("nand", type=Path)
    a.add_argument("carpeta", type=Path)
    a.add_argument("--segundos", type=int, default=120)
    a.add_argument("--sd", type=Path, help="imagen de SD (completa.py sd crear)")
    a.add_argument("--sensor", type=Path, help="imagen, ARW de A6000 o vídeo que ve el sensor")
    a = sub.add_parser("sd", help="crear IMAGEN [--carpeta C] | lista IMAGEN | extrae IMAGEN DESTINO")
    a.add_argument("accion", choices=("crear", "lista", "extrae"))
    a.add_argument("imagen", type=Path)
    a.add_argument("destino", type=Path, nargs="?")
    a.add_argument("--carpeta", type=Path)
    a = sub.add_parser("perfil", help="guardar NAND DESTINO | probar DESTINO CARPETA: perfil de cámara que persiste (NAND+SD)")
    a.add_argument("accion", choices=("guardar", "probar"))
    a.add_argument("a", type=Path)
    a.add_argument("b", type=Path, nargs="?")
    a.add_argument("--sensor", type=Path)
    a = sub.add_parser("prueba", help="autoprueba: menú, disparador y foto en la SD (PASS/FAIL)")
    a.add_argument("nand", type=Path)
    a.add_argument("carpeta", type=Path)
    a.add_argument("--sensor", type=Path)
    a.add_argument("--segundos", type=int, default=150)
    a.add_argument("--dialogos", type=int, default=4, help="diálogos de primera vez que hay que aceptar (NAND con reloj perdido: 4)")
    a = sub.add_parser("registro", help="arranca la NAND N segundos y guarda boottime y klog como la cámara")
    a.add_argument("nand", type=Path)
    a.add_argument("carpeta", type=Path)
    a.add_argument("--segundos", type=int, default=20)
    a = sub.add_parser("dmesg", help="arranca la NAND N segundos y saca el log_buf del kernel de la RAM")
    a.add_argument("nand", type=Path)
    a.add_argument("carpeta", type=Path)
    a.add_argument("--segundos", type=int, default=60)
    a = sub.add_parser("setting", help="lee|escribe un fichero de /setting (nflasha2) por fichero (D-25)")
    a.add_argument("accion", choices=("lee", "escribe", "lista"))
    a.add_argument("nand", type=Path)
    a.add_argument("fichero", type=Path, nargs="?")
    a.add_argument("--nombre", default="Backup.bin", help="/setting/<nombre> (por omisión Backup.bin)")
    a.add_argument("--salida", type=Path, help="lee: dónde dejar los bytes; escribe: NAND de salida")
    a.add_argument("--carpeta", type=Path, help="carpeta de trabajo (por omisión, una temporal)")
    a = sub.add_parser("vuelca")
    a.add_argument("nand", type=Path)
    a.add_argument("salida", type=Path)
    x = ap.parse_args()
    if x.orden == "montar":
        montar()
    elif x.orden == "setting":
        if x.accion == "lista":
            with tempfile.TemporaryDirectory(dir=MAQ) as t:
                img = setting_volumen(x.nand, x.carpeta or Path(t))
                print(_mtools(img, "mdir", "-/", "::/"))
        elif x.accion == "lee":
            datos = setting_lee(x.nand, x.nombre, x.carpeta)
            if x.salida:
                x.salida.parent.mkdir(parents=True, exist_ok=True)
                x.salida.write_bytes(datos)
                print(f"{x.salida}: {len(datos)} B")
            else:
                import hashlib
                print(f"/setting/{x.nombre}: {len(datos)} B sha256 {hashlib.sha256(datos).hexdigest()}")
        else:
            if not x.fichero:
                raise SystemExit("setting escribe: falta el FICHERO que se deja en /setting")
            r = setting_escribe(x.nand, x.fichero.read_bytes(), x.nombre, x.salida, x.carpeta)
            print(json.dumps(r, indent=1, ensure_ascii=False))
            return 0 if r["igual"] else 1
    elif x.orden == "vuelca":
        print(vuelca(x.nand, x.salida))
    elif x.orden == "sd":
        if x.accion == "crear":
            print(sd_crea(x.imagen, x.carpeta))
        elif x.accion == "lista":
            print("\n".join(sd_lista(x.imagen)))
        else:
            print(sd_extrae(x.imagen, x.destino or Path("sd-extraida")))
    elif x.orden == "perfil":
        if x.accion == "guardar":
            r = perfil_guarda(x.a, x.b, sensor=x.sensor)
        else:
            r = perfil_prueba(x.a, x.b)
        print(json.dumps(r, indent=1, ensure_ascii=False))
        return 0 if r.get("PASS", r.get("apagado_limpio")) else 1
    elif x.orden == "prueba":
        r = prueba(x.nand, x.carpeta, sensor=x.sensor, segundos=x.segundos, dialogos=x.dialogos)
        print(json.dumps(r, indent=1, ensure_ascii=False))
        return 0 if r["PASS"] else 1
    elif x.orden == "registro":
        # mismos .bin y .txt que deja la cámara al leer por SWD (scripts/wbi está en sys.path)
        from diff_boottime import volcar  # type: ignore[import-not-found]
        x.carpeta.mkdir(parents=True, exist_ok=True)
        copia = x.carpeta / "registro.nand"
        res = subprocess.run(["cp", "--reflink=auto", str(x.nand), str(copia)], check=False,
                             capture_output=True, text=True)
        if res.returncode:
            copia.unlink(missing_ok=True)
            raise SystemExit(f"completa.py: no puedo copiar la NAND en {x.carpeta} ({res.stderr.strip()}); "
                             "hace falta espacio (537 MB, o reflink en el mismo sistema de ficheros)")
        s = Sesion(copia, x.carpeta / "vm")
        try:
            time.sleep(x.segundos)
            for f in volcar(x.carpeta, s.sock):
                print(f)
        finally:
            s.para()
    elif x.orden == "dmesg":
        x.carpeta.mkdir(parents=True, exist_ok=True)
        copia = x.carpeta / "dmesg.nand"
        subprocess.run(["cp", "--reflink=auto", str(x.nand), str(copia)], check=True)
        s = Sesion(copia, x.carpeta / "vm")
        try:
            time.sleep(x.segundos)
            lineas = s.dmesg()
        finally:
            s.para()
        (x.carpeta / "dmesg.txt").write_text("\n".join(lineas))
        print("\n".join(lineas[-40:]))
    elif x.orden == "arrancar":
        copia = x.carpeta / "arranque.nand"
        x.carpeta.mkdir(parents=True, exist_ok=True)
        subprocess.run(["cp", "--reflink=auto", str(x.nand), str(copia)], check=True)
        s = Sesion(copia, x.carpeta / "vm", sd=x.sd, sensor=x.sensor)
        try:
            time.sleep(x.segundos)
            s.captura(x.carpeta / "pantalla.png")
            klog = s.klog()
            (x.carpeta / "klog.txt").write_text("\n".join(klog))
            ulog = s.ulog()
            (x.carpeta / "ulog.txt").write_text("\n".join(ulog))
            print(f"klog: {len(klog)} líneas; init: "
                  f"{'sí' if any('init (1)' in ln for ln in klog) else 'no'}; "
                  f"ulog: {len(ulog)} trozos (último: {ulog[-1][:60] if ulog else '-'})")
        finally:
            s.para()
        print("\n".join(ln for ln in s.qemu_log().splitlines() if "LD3" in ln or "stage" in ln))
    else:
        paquete = None if x.paquete == "-" else Path(x.paquete)
        dump = None if x.sintetica else x.dump
        if x.orden == "nand":
            print(nand(paquete, x.salida, dump=dump, setting=x.setting))
        else:
            print(json.dumps(escalera(paquete, x.salida, setting=x.setting, minutos=x.minutos, dump=dump,
                                      usb=x.usb, puerto=x.puerto, updater=x.updater),
                             indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
