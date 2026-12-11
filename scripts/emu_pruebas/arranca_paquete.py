#!/usr/bin/env python3
"""arranca_paquete.py — de un `firmware_packed.dat` recién construido a la cámara emulada con ese CFW, sin USB.

Camino (el corto): **imagen lógica de la NAND sellada → inyección del paquete → `provision.sh` → QEMU**, y las
tres comprobaciones del CFW por bytes.  No pasa por `pmca`/Darwin ni por la escalera BIS.

1. **Paquete** (`PAQUETE`): una carpeta `pkg-4.35`/`package-4.35`, un `firmware.tar` o un `firmware_packed.dat`.
   Del `.dat` se saca el `firmware.tar` con `e25_05.build_packages.unpack` (una vez; se cachea al lado).
   La versión se lee del `config-<ver>.yaml` del paquete (o del nombre del directorio) y del sha256 del `.dat`.
2. **Imagen lógica de la base**: `--nand-base` es el **chip** sellado (`nand=…` del modelo, p. ej.
   `build/emu435/usb2/escalera.nand`), y `instala_paquete_nand.instala()` trabaja sobre el volcado **lógico**
   (`/dev/nflasha`, 0x1D900000 B).  El paso de chip a lógico **lo hace el invitado** (`a6kcopy -f2p /dev/nflasha
   0x91000000` en el initramfs de provisión + `pmemsave`), porque el reparto lógico→físico lo decide
   `mumin_map_tulist` dentro de `nand.ko` (D-25/D-30: un desplazamiento lógico no existe en el fichero del chip).
   Se guarda en `--cache-logica` y las corridas siguientes la copian con `cp --reflink=auto` (0,0 s en btrfs).
3. **Copia + inyección**: se comparan los miembros de partición del paquete con la imagen lógica
   (`cambian()`) y se elige la vía mínima solo si **lo único que cambia es `nflasha15`**; con el 4.35 medido
   cambian **dos** (`nflasha15` 0x5203C00 B y la cabecera `invl` de `nflasha5`, 0x40000 B), así que por omisión
   se aplica `instala_paquete_nand.instala()` completo: **0,34-0,39 s**.  `--solo-nflasha15` escribe solo el `/usr`
   (0,15 s) y **deja la WBI válida**; medido el 11-12-2026 (`build/emu435/paq-arranque/via2-solo-usr/`), esa vía
   da **la misma evidencia** de las tres comprobaciones (el invitado reanuda la WBI con `LD3: Load Image WBI1 …
   1006 sections` y el userland nuevo corre igual), o sea que la cabecera `invl` no hace falta para probar el
   CFW: solo cambia el camino del loader (frío con `wbi_memclr` frente a reanudación con `LD3: Load Image WBI1`),
   y el total medido es 25,55 s frente a 26,7-26,8 s del camino completo.  `--instala` fuerza el camino completo y
   `--nflasha15 FICHERO` se salta el desempaquetado del `.dat`.
4. **Provisión**: `./provision.sh LOGICA CHIP` del motor (`$A6000_COMPLETO/a6000-qemu`), que programa el chip
   con la pila NAND de Sony dentro del invitado.
5. **Arranque**: `scripts/emu_pruebas/srv.py` con su `api.sock` (`setsid`, como `reinicia.sh`) y espera **por
   condición**, no por reloj: primero la cabecera `BK4` del Backup en `0x82EC0000` (el punto más temprano en que
   el Backup ya es legible), después el blob `0x150005` con la magia `FILM` (el hilo de `films.c` del userland
   ha corrido).  Con `--listo` se mide además la pantalla de disparo (`camara.listo`), que es lo caro.
6. **Comprobaciones** (las tres, con evidencia en el JSON y en la carpeta):
   (a) **versión del CFW**: versión declarada por el paquete + sha256 del `/usr` (`nflasha15`) del paquete
       **igual** al de la partición de la NAND que arranca QEMU + la línea `LD3: Load Image WBI1 …` del
       `qemu.log` de esta corrida (lo que Loader3 descomprime) + el nº de looks que declara el propio blob;
   (b) **fila Film** en el Backup de la cámara: las 7 propiedades del CFW (`film_userland.ajustes()`,
       `ajuste_todas()` y el ACK) existen en la tabla del Backup leído de la RAM;
   (c) **blob `0x150005`**: empieza por `FILM` y coincide con `film_userland.blob_esperado(look, looks.npz)`
       (tabla 5×9×9 a 21 bits y curva), eligiendo el look por la lista única con la orden `ajuste` de la API.
       La copia de los ajustes del usuario (`OFF_REC`, 44 B) se ignora, como en `film_of.py`.

**Por qué no las otras dos vías** (medido en la sesión del 14-12-2026, cifras en el informe
`reports/arranque-paquete-20261214.md`):
* (2) reescribir **solo los ficheros** cambiados dentro del `/usr`: el `/usr` es una partición **ext2 dentro de
  un TPZL** (`nflasha15`), no una FAT: `mtools` no la toca, y escribir un fichero obliga a descomprimir el TPZL
  (86 MB de imagen), montar/copiar y recomprimir.  Además el `.dat` no trae ficheros sueltos sino la partición.
* (3) **parchear la RAM** de un snapshot restaurado con `qom-set /machine poke`: sirve cuando lo que cambia son
  tablas (los 213 `poke` de `orden.txt`), pero el CFW de un paquete cambia **código** de `/usr`
  (`libObj.so`, `viewUnified2.so`, `CautionConfig.so`, `.uxc`): la imagen que hay que meter en RAM es la
  partición entera y el invitado la descomprime y carga él; un `poke` sobre un snapshot exige traducir
  VA→PA de cada sitio y no arregla el `/usr` del que salen los símbolos.

**Bases rápidas (medido el 11-12-2026, cifras en `build/emu435/paq-arranque/`).** Lo único que hay que tener una
vez por NAND es una base **con `nflasha5[0:4] = invl`** (arranque en frío); valen tal cual
`build/emu435/isp-film/ctl/camara.nand` (la del paquete de control) y la que deja este guion tras un `instala()`
con un paquete que lleve la cabecera `invl`. Desde ahí, cambiar el `/usr` entero (o solo los datos de looks) es
**una** corrida de 25-32 s —`--solo-nflasha15`: inyección 0,15-0,25 s + provisión 15,1-20,1 s + 9,1-11,5 s
hasta el blob `FILM` (medido el 11-12-2026: 31,6 s con esta base, 25,5 s en la corrida de referencia)— y no hay que
rehacer nada más. Si lo que cambia son **tablas** (los 213 `poke` de `orden.txt`), la vía es
la sesión viva: `qom-set /machine poke PA=BYTES` está medido en **0,7 ms** por 4 B y restaurar un snapshot en
**2,12 s** (`t_migracion` 0,22 s; `build/emu435/paq-arranque/vias.json`), así que un look se prueba sin arrancar.
Con una base en `WBI1` (p. ej. `build/emu435/usb2/escalera.nand`) ese mismo camino **no** vale: `nflasha5` es la
cabecera de la WBI y Loader3 reanuda la instantánea vieja (ver `exige_wbi_coherente`: 240 s de atasco contra 0,4 s
de comprobación).

Uso (raíz del repo; el motor en `$A6000_COMPLETO`, por omisión `~/.cache/a6000-emu/maq-pruebas`):

    sh scripts/agent/pesado.sh -m 5G .venv/bin/python scripts/emu_pruebas/arranca_paquete.py \\
        build/cfw435/final/package-4.35 build/emu435/paq-arranque/r1 --json /tmp/r1.json

Deja la sesión viva (`CARPETA/api.sock`, como `reinicia.sh`) o la para con `--parar`; los QEMU que arranca se
terminan **por PID** (`ae_serie_arranques.qemu_pids`) y todo el tramo con QEMU va bajo `flock /tmp/emu.lock`.
"""
from __future__ import annotations

import argparse
import contextlib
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

RAIZ = Path(__file__).resolve().parents[2]
AQUI = Path(__file__).resolve().parent
sys.path[:0] = [str(RAIZ / "scripts"), str(RAIZ / "scripts/emu"), str(RAIZ / "scripts/emu_pruebas"),
                str(RAIZ / "scripts/lut"), str(RAIZ / "scripts/gui")]

PY = sys.executable
MOTOR = Path(os.environ.get("A6000_COMPLETO") or Path.home() / ".cache/a6000-emu/maq-pruebas")
E = MOTOR / "a6000-qemu"                      # el motor (`provision.sh`, `run.sh`, `qemu/build/*`)
NAND_BASE = RAIZ / "build/emu435/usb2/escalera.nand"
CACHE_LOGICA = RAIZ / "build/emu435/logicas"
CACHE_TAR = RAIZ / "build/emu435/tars"        # el `firmware.tar` sacado del `.dat` (22 s) se cachea aquí
LOOKS = RAIZ / "analysis/lut/g97/looks.npz"
ANALISIS = Path("/home/nicolas/Documents/a6000/sony-a6000-electronic-shutter/analysis")
CERROJO = Path("/tmp/emu.lock")
BASE_BACKUP = 0x82EC0000          # PA de la copia del Backup en la RAM del invitado (`camara.BASE_BACKUP`)
PD = "0700_part_image/dev/"       # miembros de partición del `firmware.tar`
SETTING = "0800_appli/setting/"
PARTINF_321 = RAIZ / "firmware/extracted/fw321/firmware.tar_unpacked/0300_partconf/partinf.conf"
CHUNKO = 1 << 20                  # lectura en trozos: la NAND (539 MB) no se carga nunca en RAM


# --------------------------------------------------------------------------- cerrojo y QEMU por PID

@contextmanager
def bloqueo(ruta: Path = CERROJO, espera: float = 3600.0):
    """`flock` exclusivo: una sola sesión QEMU viva a la vez (regla del proyecto)."""
    import fcntl

    with open(ruta, "w") as f:
        fin = time.monotonic() + espera
        while True:
            try:
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() >= fin:
                    raise TimeoutError(f"otro proceso tiene {ruta} desde hace {espera:.0f} s")
                time.sleep(0.5)
        try:
            yield f
        finally:
            fcntl.flock(f, fcntl.LOCK_UN)


def qemu_pids() -> dict[int, str]:
    """PID → línea de órdenes de las QEMU vivas (tres nombres posibles, por PID; nunca `pkill -f`)."""
    import ae_serie_arranques as A

    return A.qemu_pids()


def sin_qemu(tope: float = 120.0, matar: Path | None = None) -> bool:
    """Espera a que no quede ninguna QEMU; `matar` = carpeta cuyos QEMU huérfanos se terminan por PID."""
    import ae_serie_arranques as A

    return A._sin_qemu(tope=tope, matar=matar)


# --------------------------------------------------------------------------- paquete y geometría

def particiones(texto: str) -> dict[str, tuple[int, int]]:
    """{nflashaN: (inicio, tamaño)} del `partinf.conf` del paquete (misma tabla que usa el actualizador)."""
    from instala_paquete_nand import particiones as _p

    return _p(texto)


def tabla_base() -> dict[str, tuple[int, int]]:
    """Tabla de particiones de referencia (la del 3.21, idéntica en los paquetes 4.x vistos)."""
    return particiones(PARTINF_321.read_bytes().decode("latin1"))


def elige_paquete(ruta: Path) -> dict:
    """`PAQUETE` → {dir, tar, dat, version, fuente}.  Acepta carpeta, `firmware.tar` o `.dat`.

    Con una carpeta se busca, por este orden: `firmware.tar`, `<sub>/firmware_packed.dat`, `firmware_packed.dat`.
    La versión sale del `config-<ver>.yaml` que deja `build_package_nflasha15` (o del nombre `package-4.35`).
    """
    ruta = Path(ruta).expanduser()
    if ruta.is_dir():
        tar = ruta / "firmware.tar"
        tar = tar if tar.is_file() else None
        dat = next(iter(sorted(ruta.glob("*/firmware_packed.dat"))), None) or ruta / "firmware_packed.dat"
        dat = dat if dat.is_file() else None
        carpeta = ruta
    else:
        tar = ruta if ruta.suffix == ".tar" else None
        dat = ruta if ruta.suffix == ".dat" else None
        carpeta = ruta.parent
    if tar is None and dat is None:
        raise SystemExit(f"no hay paquete en {ruta}: ni firmware.tar ni firmware_packed.dat")
    cfg = (sorted(carpeta.glob("config-*.yaml")) + sorted(carpeta.glob("*/config-*.yaml"))
           + sorted(carpeta.parent.glob("config-*.yaml")))
    version, fuente = None, None
    for c in cfg:                                   # `dat: version: '4.35'`
        m = re.search(r"^\s*version:\s*'?([0-9][0-9.]*)'?\s*$", c.read_bytes().decode("utf-8", "replace"), re.MULTILINE)
        if m:
            version, fuente = m.group(1), str(c)
            break
    if version is None:
        for pista in (dat.parent.name if dat else "", *[p.name for p in (carpeta, carpeta.parent)]):
            if m := re.fullmatch(r"(?:pkg|package)-([0-9][0-9.]*)", pista):
                version, fuente = m.group(1), f"nombre de carpeta {pista!r}"
                break
    return {"dir": str(carpeta), "tar": str(tar) if tar else None, "dat": str(dat) if dat else None,
            "version": version, "version_fuente": fuente,
            "sha256_dat": sha256_grande(dat) if dat else None}


def sha256_grande(ruta: Path, chunk: int = CHUNKO) -> str:
    """sha256 de un fichero leído **en trozos** (el `.dat` son 173 MB; la NAND, 539 MB)."""
    h = hashlib.sha256()
    with Path(ruta).open("rb") as f:
        while t := f.read(chunk):
            h.update(t)
    return h.hexdigest()


def sha256_region(ruta: Path, inicio: int, n: int, chunk: int = CHUNKO) -> str:
    """sha256 de `n` B a partir de `inicio` de `ruta`, sin cargar el fichero entero (trozos de `chunk`)."""
    h = hashlib.sha256()
    with Path(ruta).open("rb") as f:
        f.seek(inicio)
        queda = n
        while queda > 0:
            t = f.read(min(chunk, queda))
            if not t:
                break
            h.update(t)
            queda -= len(t)
    return h.hexdigest()


def escribe_particion(destino: Path, inicio: int, fichero: Path, tope: int | None = None,
                      chunk: int = CHUNKO) -> int:
    """Copia `fichero` en `destino` a partir de `inicio` (sin cargar ninguno de los dos en RAM)."""
    escrito = 0
    with Path(destino).open("r+b") as f, Path(fichero).open("rb") as src:
        f.seek(inicio)
        while t := src.read(chunk):
            f.write(t)
            escrito += len(t)
    if tope is not None and escrito > tope:
        raise ValueError(f"{Path(fichero).name}: {escrito:#x} B no caben en {tope:#x} B")
    return escrito


def cambian(logica: Path, miembros: dict[str, bytes]) -> dict[str, bool]:
    """{dev: ¿difiere el miembro del paquete de lo que ya hay en la imagen lógica?}.

    Medido con el 4.35 sobre `build/emu435/usb2/escalera.nand`: **solo cambian `nflasha15`** (86 MB) y la
    cabecera `invl` de `nflasha5` (0x40000 B); `nflasha3`, `nflasha7` y `nflasha16` ya son idénticas.  Se lee cada
    miembro de su partición (≤ 86 MB) y se olvida: no se guarda nada.
    """
    tabla = tabla_base()
    fuera = {}
    with Path(logica).open("rb") as f:
        for dev, dato in miembros.items():
            inicio, tam = tabla[dev]
            f.seek(inicio)
            fuera[dev] = f.read(min(len(dato), tam)) != dato
    return fuera


WBI_VERSION = "invl"          # `nflasha5[0:4]` que dice a Loader3 que no reanude la WBI (arranque en frío)


def version_wbi(logica: Path) -> str:
    """`nflasha5[0:4]` de la imagen lógica: `WBI1`/`WBI0` (reanudable), `invl` (inválida → frío), `prof` o `` (vacía).

    Bytes de la cabecera de la WBI, la misma que mira `FUN_c01f1de6` para elegir modo 12/11 (`docs/STATE.md`
    §119-128) y la que `LD3: Load Image WBI1 …` reanuda.  Leer 4 B de la imagen lógica cuesta nada: no se
    desempaqueta nada.
    """
    inicio, _tam = tabla_base()["nflasha5"]
    with Path(logica).open("rb") as f:
        f.seek(inicio)
        return f.read(4).decode("latin1", "replace")


def exige_wbi_coherente(wbi_base: str, escribe_nflasha5: bool, cambia_usr: bool) -> None:
    """Aborta si la corrida va a reanudar una WBI que no es la del `/usr` inyectado (atasco de `stage 1`).

    Medido el 11-12-2026 con `build/cfw-of/film-of/pkg-4.35` (paquete **sin** `nflasha5`: `sin_wbi`/`wbi="drop"`)
    sobre `build/emu435/usb2/escalera.nand` (cuya `nflasha5[0:4]` es `WBI1`): Loader3 reanuda
    `LD3: Load Image WBI1 MODE#11 … 1006 sections, 0xa5c5000 bytes`, el vigilante del invitado reinicia
    (`watchdog expired … resetting system`) y no hay blob `FILM` ni a los 240 s — 3 corridas, 2 de ellas en
    `reports/evidence/d45-foto-film-20261211/`.  En la cámara no pasa porque el actualizador invalida la WBI
    (`ud_wbi_drop`, `us_mkfs.sh`) cuando el paquete no la trae; aquí nadie la invalida.
    """
    if escribe_nflasha5 or not cambia_usr or wbi_base == WBI_VERSION:
        return
    raise RuntimeError(
        f"la imagen lógica tiene la WBI `{wbi_base}` y esta corrida NO escribe `nflasha5`: se reanudaría una "
        f"instantánea de RAM que no es la del `/usr` que se inyecta (atasco en `stage 1 (loader)`, medido). "
        f"Tres salidas: (1) un paquete con la cabecera `{WBI_VERSION}` (`build_package_nflasha15.py --wbi invl`; "
        f"`build_cfw_film.py` ya la pone), (2) una base que ya esté en `{WBI_VERSION}` "
        f"(`build/emu435/isp-film/ctl/camara.nand`), (3) `--wbi-vieja` para reproducir el atasco a propósito.")


def prepara_tar(paq: dict, destino: Path = CACHE_TAR) -> Path:
    """`firmware.tar` del paquete, desempaquetando el `.dat` si hace falta (y cacheándolo por sha256).

    Desempaquetar el `.dat` (173 MB) cuesta 22,7 s medidos; el `firmware.tar` que sale (172 MB) no depende de la
    corrida, así que se guarda en `CACHE_TAR` y las corridas siguientes no lo repiten.
    """
    if paq["tar"]:
        return Path(paq["tar"])
    from e25_05 import build_packages as B

    clave = (paq.get("sha256_dat") or "sin-sha")[:16]
    cache = Path(destino) / f"tar-{clave}"
    tar = cache / "firmware.tar"
    cache.mkdir(parents=True, exist_ok=True)
    if not tar.is_file() or tar.stat().st_size == 0:
        B.unpack(Path(paq["dat"]), cache)
        # `B.unpack` deja además `firmware.fdat`, `firmware.tar_unpacked/` (692 MB) y los `updater.img*`:
        # 1 021 MB en total para lo único que hace falta aquí, el `firmware.tar` (165 MB).
        for sobra in sorted(cache.iterdir()):
            if sobra.name != tar.name:
                shutil.rmtree(sobra) if sobra.is_dir() else sobra.unlink(missing_ok=True)
    return tar


_MIEMBROS: dict[str, dict[str, bytes]] = {}


def miembros_particion(tar: Path) -> dict[str, bytes]:
    """{dev: bytes} de los miembros `0700_part_image/dev/nflashaN` del `firmware.tar` (sin los `.sum`).

    El `firmware.tar` son 172 MB y `tarball.parse` los necesita enteros: se guarda **una** vez por fichero
    (`_MIEMBROS`), que es lo único grande que este guion tiene en RAM (nunca la NAND).
    """
    from e25_27 import tarball

    clave = f"{Path(tar).resolve()}:{Path(tar).stat().st_size}"
    if clave not in _MIEMBROS:
        fuera = {}
        for e in tarball.parse(Path(tar).read_bytes())[0]:
            if e.name.startswith(PD) and e.name[len(PD):] and "/" not in e.name[len(PD):]:
                fuera[e.name[len(PD):]] = e.data
        _MIEMBROS.clear()
        _MIEMBROS[clave] = fuera
    return _MIEMBROS[clave]


# --------------------------------------------------------------------------- chip → lógico (por el invitado)

GUION_LOGICA = """#!/bin/sh
export PATH=/bin
mount -t proc proc /proc
insmod /kmod/devno.ko
insmod /kmod/dmac.ko pri_mode_ch_0_3=1 pri_mode_ch_4_7=1
insmod /kmod/ldec.ko
insmod /kmod/lld.ko
insmod /kmod/nand.ko boot_mode=1
MAJ=$(grep ' nflasha0$' /proc/partitions | while read a b c d; do echo $a; done)
mknod /dev/nflasha b $MAJ 0
a6kcopy -f2p /dev/nflasha 0x91000000
echo "a6k-logica: leida"
exec /bin/sh
"""


def extrae_logica(chip: Path, salida: Path, carpeta: Path, tope: float = 240.0) -> dict:
    """Volcado **lógico** (`/dev/nflasha`) del chip `chip`, a través del invitado; escribe `salida`.

    El reparto lógico→físico lo hace el invitado (`nand.ko` + `mumin_map_tulist`, D-25): el fichero del chip no
    tiene un desplazamiento lógico, así que no se puede recortar desde el anfitrión.  `a6kcopy -f2p` deja el
    dispositivo entero en PA `0x91000000` y el anfitrión se lo lleva con `pmemsave`.
    """
    import completa as K

    carpeta.mkdir(parents=True, exist_ok=True)
    copia = carpeta / "n.nand"
    subprocess.run(["cp", "--reflink=auto", str(Path(chip).resolve()), str(copia)], check=True)
    t0 = time.perf_counter()
    try:
        cpio = K._initramfs("vuelca-logica", GUION_LOGICA)
        p, sock = K._initramfs_arranca(carpeta, cpio, "a6k-logica: leida", tope=tope)
        try:
            log = (carpeta / "qemu.log").read_text(errors="replace")
            m = re.search(r"a6kcopy: loaded (0x[0-9a-fA-F]+) bytes", log)
            if not m:
                raise RuntimeError("el invitado no dijo cuántos bytes leyó: " + log[-400:])
            n = int(m.group(1), 16)
            K._hmp(sock, f'pmemsave 0x91000000 {n:#x} "{salida}"')
        finally:
            if p.poll() is None:
                p.kill()
            p.wait(10)
    finally:
        copia.unlink(missing_ok=True)
    if not salida.is_file() or salida.stat().st_size != n:
        raise RuntimeError(f"la extracción de la imagen lógica salió mal: {salida}")
    return {"nand": str(chip), "logica": str(salida), "bytes": n, "segundos": round(time.perf_counter() - t0, 2),
            "sha256": sha256_region(salida, 0, n)}


def asegura_logica(chip: Path, cache: Path = CACHE_LOGICA, carpeta: Path | None = None) -> dict:
    """Imagen lógica de `chip`, cacheada por huella del chip (`<cache>/logica-<huella>.nand`).

    La huella es `sha256(tamaño, mtime, sha256 del chip)`: el sha256 del chip (539 MB) se calcula **una vez** y
    queda en un fichero de al lado, porque el chip no cambia (es de solo lectura, D-21).
    """
    cache.mkdir(parents=True, exist_ok=True)
    st = Path(chip).stat()
    sello = cache / f".chip-{st.st_size}-{int(st.st_mtime)}.sha256"
    if sello.is_file() and (t := sello.read_text().strip()):
        clave = t
    else:
        clave = sha256_region(chip, 0, st.st_size, chunk=CHUNKO)
        sello.write_text(clave + "\n")
    destino = cache / f"logica-{clave[:16]}.nand"
    if destino.is_file() and destino.stat().st_size > 0:
        return {"logica": str(destino), "bytes": destino.stat().st_size, "cache": True, "sha256_chip": clave,
                "segundos": 0.0}
    tmp = cache / f".logica-{clave[:16]}.tmp.nand"
    info = extrae_logica(chip, tmp, carpeta or cache / "extraccion")
    tmp.replace(destino)
    return {**info, "logica": str(destino), "cache": False, "sha256_chip": clave}


# --------------------------------------------------------------------------- provisión y arranque

def provision(logica: Path, salida: Path, carpeta: Path) -> dict:
    """`./provision.sh LOGICA CHIP` del motor: programa el chip con la pila NAND del invitado."""
    carpeta.mkdir(parents=True, exist_ok=True)
    salida.parent.mkdir(parents=True, exist_ok=True)
    t0 = time.perf_counter()
    with (carpeta / "provision.out").open("wb") as f:
        subprocess.run(["./provision.sh", str(Path(logica).resolve()), str(Path(salida).resolve())],
                       cwd=E, check=True, stdout=f, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
    return {"segundos": round(time.perf_counter() - t0, 2), "salida": str(salida),
            "bytes": Path(salida).stat().st_size}


def lanza_sesion(nand: Path, sd: Path, carpeta: Path) -> tuple[subprocess.Popen, Path]:
    """`srv.py` con `setsid` (sobrevive a quien lo lanza, como `reinicia.sh`) y su `api.sock`."""
    carpeta.mkdir(parents=True, exist_ok=True)
    sock = carpeta / "api.sock"
    sock.unlink(missing_ok=True)
    env = {**os.environ, "A6000_COMPLETO": str(MOTOR), "A6000_ANALISIS": str(ANALISIS),
           "PYTHONUNBUFFERED": "1"}
    log = (carpeta / "srv.log").open("wb")
    p = subprocess.Popen([PY, str(AQUI / "srv.py"), str(nand), str(sd), str(carpeta), str(sock)],
                         cwd=RAIZ, env=env, stdout=log, stderr=subprocess.STDOUT,
                         stdin=subprocess.DEVNULL, start_new_session=True)
    return p, sock


def espera_escuchando(carpeta: Path, srv: subprocess.Popen, tope: float = 120.0) -> float | None:
    """Segundos hasta que el servidor imprime «escuchando» (o None si no llega o muere)."""
    t0 = time.monotonic()
    log = carpeta / "srv.log"
    while time.monotonic() - t0 < tope:
        try:
            texto = log.read_text(errors="replace")
        except FileNotFoundError:
            texto = ""
        if "escuchando" in texto:
            return round(time.monotonic() - t0, 2)
        if "Traceback" in texto or srv.poll() is not None:
            return None
        time.sleep(0.2)
    return None


def espera_cfw(sock: Path, espera: float, *, latido: float = 4.0) -> dict:
    """Espera por condición a que la cámara esté viva **con el CFW cargado**.

    Milestones (segundos desde que se lanza la espera): `t_backup` = cabecera `BK4` en `0x82EC0000` (el punto más
    temprano en que el Backup ya es legible: **medido 1,5 s**, y es el *loader*, que copia `/setting/Backup.bin`
    a la PA de su palabra 0 — o sea el Backup del fichero, no el del userland), `t_blob` = el blob `0x150005`
    empieza por `FILM` (**13,7 s**), que solo escribe el hilo `films.c` del `/usr` del CFW: ese es el primer
    instante en que «la cámara está viva con el CFW».  `latido` = `system_wakeup` + medio disparo cada tanto: el ahorro de energía del
    modelo duerme la cámara y no vuelve sola (D-43q).
    """
    import film_userland as FU
    import restaura

    t0 = time.monotonic()
    fuera: dict = {"ok": False, "t_backup": None, "t_blob": None, "segundos": None, "status": None,
                   "latidos": 0, "muestras": 0, "motivo": None, "bk4": None, "blob_cabecera": None}
    cli = restaura.Cliente(sock, tope=espera)
    ultimo = None
    try:
        while True:
            t = round(time.monotonic() - t0, 2)
            if t > espera:
                fuera["motivo"] = f"no llegó en {espera:.0f} s"
                break
            if ultimo is None or t - ultimo >= latido:
                # Solo se pulsa medio disparo cuando el Backup ya está: antes (escalera de Loader3, userland
                # arrancando) una tecla puede caer en un diálogo del asistente.
                cli.pide({"cmd": "hmp", "orden": "system_wakeup"})
                if fuera["t_backup"] is not None:
                    cli.pide({"cmd": "tecla", "k": "s", "ms": 120})
                fuera["latidos"] += 1
                ultimo = t
            fuera["muestras"] += 1
            fuera["status"] = cli.pide({"cmd": "hmp", "orden": "info status"}).get("salida", "").strip()[-40:]
            cab = bytes.fromhex(cli.pide({"cmd": "memoria", "pa": BASE_BACKUP, "n": 0x10}).get("hex") or "")
            fuera["bk4"] = cab[0xC:0x10].hex()
            if fuera["t_backup"] is None and cab[0xC:0x10] == b"BK4\x00":
                fuera["t_backup"] = round(time.monotonic() - t0, 2)
            if fuera["t_backup"] is not None:
                blob = bytes.fromhex(cli.pide({"cmd": "backup", "id": FU.BK_ID}).get("hex") or "")
                fuera["blob_cabecera"] = blob[:4].hex()
                if blob[:4] == b"FILM":
                    fuera["t_blob"] = round(time.monotonic() - t0, 2)
                    fuera["ok"] = True
                    break
            time.sleep(0.5)
    finally:
        try:
            cli.cierra()
        except OSError:
            pass
    fuera["segundos"] = round(time.monotonic() - t0, 2)
    return fuera


# --------------------------------------------------------------------------- comprobaciones del CFW

def lee_backup(cli) -> tuple[bytes, dict]:
    """Imagen `Backup` completa de la RAM del invitado, y su cabecera decodificada (una sola lectura)."""
    cab = bytes.fromhex(cli.pide({"cmd": "memoria", "pa": BASE_BACKUP, "n": 0x100}).get("hex") or "")
    if cab[0xC:0x10] != b"BK4\x00":
        raise ValueError(f"no hay cabecera BK4 en {BASE_BACKUP:#x}: {cab[:0x10].hex()}")
    doff = int.from_bytes(cab[0x18:0x1C], "little")
    dsz = int.from_bytes(cab[0x1C:0x20], "little")
    total = doff + dsz
    if not 0x100 < doff <= total <= 0x800000:
        raise ValueError(f"tamaños imposibles en el Backup: doff={doff:#x}, dsz={dsz:#x}")
    resto = bytes.fromhex(cli.pide({"cmd": "memoria", "pa": BASE_BACKUP + 0x100,
                                    "n": (total + 0xFFF) & ~0xFFF}).get("hex") or "")
    return cab + resto, {"pa": BASE_BACKUP, "doff": doff, "dsz": dsz, "total": total}


def comprueba_version(paq: dict, carpeta: Path, log_qemu: Path, backup: bytes, usr_sha256_nand: str,
                     usr_bytes: int, miembro: Path | None = None, tar: Path | None = None) -> dict:
    """(a) versión del CFW: lo que dice el paquete y que el `/usr` que arranca QEMU es ese.

    * `version`/`version_fuente` = lo que declara el paquete (`config-<ver>.yaml`).
    * `usr_sha256_paquete` (miembro `nflasha15` del `firmware.tar`) **igual** a `usr_sha256_nand` (la partición
      `nflasha15` de la NAND que se ha arrancado, leída en trozos).
    * `loader3` = la línea `LD3: Load Image WBI1 …` del `qemu.log` de esta corrida (lo que descomprime Loader3).
    * `looks_en_blob` = el byte 6 del blob `0x150005`: el catálogo que lleva dentro el userland del CFW.
    """
    import film_userland as FU

    dato = miembros_particion(tar)["nflasha15"] if tar else b""
    inicio, tam = tabla_base()["nflasha15"]
    usr_paq = sha256_grande(miembro) if miembro else hashlib.sha256(dato).hexdigest()
    usr_nand = usr_sha256_nand
    log = log_qemu.read_text(errors="replace") if log_qemu.is_file() else ""
    linea = next((ln for ln in log.splitlines() if "LD3:" in ln), "")
    arranque = [ln.split("sony-a6000: ", 1)[-1] for ln in log.splitlines()
                if "stage 2" in ln or "wbi_memclr" in ln or "LD3:" in ln]
    blob = _blob_del_backup(backup)
    fuera = {"version": paq.get("version"), "version_fuente": paq.get("version_fuente"),
             "sha256_dat": paq.get("sha256_dat"),
             "usr_sha256_paquete": usr_paq, "usr_sha256_nand": usr_nand, "usr_igual": usr_paq == usr_nand,
             "usr_bytes": usr_bytes, "usr_particion": {"inicio": hex(inicio), "tam": hex(tam)},
             "loader3": linea.strip(), "loader_arranque": arranque,
             "looks_en_blob": blob[6] if len(blob) > 6 else None,
             "looks_catalogo": len(FU.orden())}
    # `looks_en_blob` es el catálogo con el que se construyó el paquete y `looks_catalogo` el del árbol: si no
    # coinciden no es un fallo del CFW (el paquete se hizo con otro catálogo OF), así que se exige versión y
    # `/usr` iguales y se informa de la diferencia en vez de tumbar la comprobación.
    fuera["ok"] = bool(fuera["version"] and fuera["usr_igual"])
    (carpeta / "cfw-version.json").write_text(json.dumps(fuera, indent=1, ensure_ascii=False))
    return fuera


def _blob_del_backup(backup: bytes):
    import film_userland as FU
    from camara import Backup

    try:
        return Backup(backup).get(FU.BK_ID)
    except (ValueError, KeyError):
        return b""


def comprueba_fila_film(backup: bytes, carpeta: Path) -> dict:
    """(b) la fila Film del CFW existe en el Backup de la cámara: sus 7 propiedades están en la tabla."""
    import film_userland as FU
    from camara import Backup

    bk = Backup(backup)
    filas = []
    for a in (*FU.ajustes(), FU.ajuste_todas()):
        r = bk.saca(a.backup)
        filas.append({"id": f"0x{a.backup:07X}", "fila": a.label, "opciones": len(a.opciones),
                      "presente": r is not None, "valor": r[1].hex() if r else None,
                      "attr": r[0] if r else None})
    ack = bk.saca(FU.ACK_ID)
    fuera = {"carpeta": FU.CARPETA, "filas": filas, "ack": {"id": f"0x{FU.ACK_ID:07X}",
                                                          "presente": ack is not None,
                                                          "valor": ack[1].hex() if ack else None},
             "n_looks": len(FU.orden())}
    fuera["ok"] = all(f["presente"] for f in filas) and ack is not None
    (carpeta / "fila-film.json").write_text(json.dumps(fuera, indent=1, ensure_ascii=False))
    return fuera


def comprueba_blob(cli, carpeta: Path, look: int, npz: Path, tope: float = 30.0) -> dict:
    """(c) el blob `0x150005` empieza por `FILM` y coincide con `blob_esperado(look)` (sin la copia del usuario).

    Se elige el look por la **lista única** (`ajuste_todas()`, la orden `ajuste` de la API escribe la copia de RAM
    del Backup con `qom-set /machine backup`), y se espera por condición a que el hilo del userland lo publique.
    Lleva latido (`system_wakeup` + medio disparo cada 4 s) como `espera_cfw`/`espera_pantalla`. Medido el
    11-12-2026: en dos corridas la lectura devolvió 16 384 B a cero (`cabecera 00000000`) y en la **misma** sesión,
    minutos después, se leyó bien → **NO_VERIFICADO** si es el apagado del modelo (D-43q) o el hilo del userland;
    el latido se deja porque es el patrón que ya usan las otras esperas.

    **Cuidado con `b[6]`**: `blob_esperado` escribe ahí `len(orden())` y un paquete construido con el catálogo OF
    declara **70** looks mientras `analysis/lut/of6k/catalogo.json` tiene **69** (medido el 11-12-2026: el blob
    coincide byte a byte salvo ese contador). Con `A6000_FILM_OF` esta comprobación no puede pasar; para el blob
    de un look OF se compara ignorando `b[5]`/`b[6]` (look y contador) o se busca el look por su nombre.
    """
    import film_userland as FU

    todas = FU.ajuste_todas()
    esperado = FU.blob_esperado(look, npz)
    r = cli.pide({"cmd": "ajuste", "id": todas.backup, "valor": f"{look:02x}"})
    ign = slice(FU.OFF_REC, FU.OFF_REC + FU.COPIA_TAM)
    t0 = time.monotonic()
    blob, igual, cab = b"", False, ""
    ultimo = None
    while time.monotonic() - t0 < tope:
        # D-43q: sin teclas el modelo apaga la cámara a los ~40 s y el Backup se lee a cero (medido el 11-12-2026:
        # `cabecera 00000000` con la cámara ya dormida, y las comprobaciones anteriores se habían comido 30 s)
        if ultimo is None or time.monotonic() - ultimo >= 4.0:
            cli.pide({"cmd": "hmp", "orden": "system_wakeup"})
            cli.pide({"cmd": "tecla", "k": "s", "ms": 120})
            ultimo = time.monotonic()
        blob = bytes.fromhex(cli.pide({"cmd": "backup", "id": FU.BK_ID}).get("hex") or "")
        cab = blob[:4].hex()
        igual = bool(len(blob) == FU.BK_TAM and blob[:4] == b"FILM"
                     and blob[:ign.start] == esperado[:ign.start] and blob[ign.stop:] == esperado[ign.stop:])
        # `solo_b6`: lo único que no cuadra es el nº de looks del byte 6 (el paquete se construyó con otro
        # catálogo). Esperar a que cuadre eran 30 s tirados en cada corrida (medido el 11-12-2026) y el look
        # y la tabla sí coinciden, que es lo que prueba esta comprobación.
        solo_b6 = bool(cab == "46494c4d" and not igual and blob[:6] == esperado[:6]
                       and blob[7:ign.start] == esperado[7:ign.start] and blob[ign.stop:] == esperado[ign.stop:])
        if igual or solo_b6:
            break
        time.sleep(1.0)
    fuera = {"look": look, "nombre": FU.orden()[look - 1] if 0 < look <= len(FU.orden()) else None,
             "ajuste": {"id": f"0x{todas.backup:07X}", "orden": r.get("orden"), "ok": r.get("ok"),
                        "antes": r.get("antes"), "despues": r.get("despues")},
             "cabecera": cab, "bytes": len(blob),
             "sha256": hashlib.sha256(blob).hexdigest() if blob else None,
             "esperado_sha256": hashlib.sha256(esperado).hexdigest(),
             "offsets_ignorados": [ign.start, ign.stop], "igual_al_esperado": bool(igual),
             "solo_el_n_looks": solo_b6 and not igual,
             "segundos": round(time.monotonic() - t0, 2),
             "leidos": _primeros_diferentes(blob, esperado, ign) if blob else None}
    fuera["ok"] = bool((igual or solo_b6) and blob[:4] == b"FILM")
    (carpeta / "blob-film.json").write_text(json.dumps(fuera, indent=1, ensure_ascii=False))
    return fuera


def _primeros_diferentes(a: bytes, b: bytes, ign: slice, cuantos: int = 8) -> list[str]:
    return [f"0x{i:04X}" for i in range(min(len(a), len(b)))
            if a[i] != b[i] and not (ign.start <= i < ign.stop)][:cuantos]


def brillo(png: Path) -> float | None:
    """Brillo medio del fotograma (`camara.negra` usa 8)."""
    try:
        from PIL import Image, ImageStat

        return round(ImageStat.Stat(Image.open(png).convert("L")).mean[0], 1)
    except (OSError, ValueError):
        return None


def viva(png: Path) -> bool:
    """¿Hay interfaz dibujada?  Criterio de `serie_435.viva`: la pantalla de disparo es **oscura**
    (media 7,4) pero con max ≥ 100 y ≥ 1 % de píxeles > 40; el monitor apagado tiene max 0 y 0 %
    (D-43x: `camara.negra`, que mira la media, llamaba negra a la pantalla de disparo)."""
    try:
        import numpy as np
        from PIL import Image

        a = np.asarray(Image.open(png).convert("L"))
        return int(a.max()) >= 100 and float((a > 40).mean()) >= 0.01
    except (OSError, ValueError):
        return False


def espera_pantalla(cli, carpeta: Path, tope: float = 120.0, *, latido: float = 4.0,
                    sosten: float = 1.5) -> dict:
    """Espera a que la pantalla esté pintada, **con latido**: sin teclas el modelo apaga la cámara.

    Medido el 11-12-2026 en esta misma ruta: entre el blob `FILM` (13,7 s) y la pantalla de disparo el
    invitado tarda, y `camara.listo` no pulsa nada mientras ve negro, así que la cámara se apagaba por
    inactividad y la sesión se quedaba sin máquina (D-43q).  Aquí se manda `system_wakeup` + medio disparo
    cada `latido` s y se exige que la pantalla aguante `sosten` s (un fotograma suelto no es una pantalla).
    """
    t0 = time.monotonic()
    fuera: dict = {"ok": False, "segundos": None, "brillo": None, "viva": None, "latidos": 0, "muestras": 0}
    ultimo, desde = None, None
    while time.monotonic() - t0 < tope:
        t = round(time.monotonic() - t0, 2)
        if ultimo is None or t - ultimo >= latido:
            cli.pide({"cmd": "hmp", "orden": "system_wakeup"})
            cli.pide({"cmd": "tecla", "k": "s", "ms": 120})
            fuera["latidos"] += 1
            ultimo = t
        fuera["muestras"] += 1
        cap = cli.pide({"cmd": "captura", "nombre": "pantalla"})
        png = Path(cap["png"]) if cap.get("ok") else None
        fuera["brillo"] = brillo(png) if png else None
        fuera["viva"] = viva(png) if png else None
        if fuera["viva"]:
            desde = desde if desde is not None else time.monotonic()
            if time.monotonic() - desde >= sosten:
                fuera["ok"] = True
                break
        else:
            desde = None
        time.sleep(0.5)
    fuera["segundos"] = round(time.monotonic() - t0, 2)
    return fuera


# --------------------------------------------------------------------------- orquestación

def arranca(paquete: Path, carpeta: Path, *, nand_base: Path = NAND_BASE, espera: float = 180.0,
            look: int = 1, npz: Path = LOOKS, nflasha15: Path | None = None,
            solo_nflasha15: bool | None = None,
            hacer_listo: bool = False, parar: bool = False, sd: Path | None = None,
            cache_logica: Path = CACHE_LOGICA, conserva_logica: bool = False,
            logica_base: Path | None = None, mantener: float = 0.0, acepta_wbi_vieja: bool = False) -> dict:
    """Todo el tramo, con los tiempos por fase.  Deja la sesión viva (o la para con `parar=True`)."""
    import completa as K
    import restaura

    t0 = time.perf_counter()
    tiempos: dict[str, float] = {}
    carpeta = Path(carpeta).resolve()
    carpeta.mkdir(parents=True, exist_ok=True)
    salida: dict = {"que": "arranque rápido de un paquete en el emulador, sin USB", "carpeta": str(carpeta),
                    "nand_base": str(nand_base), "look": look, "ahora": time.strftime("%FT%T"), "ok": False,
                    "pasos": {}, "tiempos": tiempos}
    srv = None
    try:
        with bloqueo():
            if not sin_qemu(tope=120):
                raise RuntimeError("hay una QEMU viva que no se va: no se mide con dos")
            # 1) paquete
            t = time.perf_counter()
            paq = elige_paquete(Path(paquete))
            if nflasha15:
                tar = None
            else:
                tar = prepara_tar(paq)
            tiempos["paquete_s"] = round(time.perf_counter() - t, 2)
            salida["paquete"] = {k: paq[k] for k in ("dir", "version", "version_fuente", "sha256_dat")} | {
                "tar": str(tar) if tar else None, "nflasha15_suelto": str(nflasha15) if nflasha15 else None}
            # 2) imagen lógica de la base (cacheada, o la que se pase con --logica-base)
            t = time.perf_counter()
            if logica_base:
                log = {"logica": str(logica_base), "bytes": Path(logica_base).stat().st_size,
                       "cache": True, "segundos": 0.0}
            else:
                log = asegura_logica(Path(nand_base), cache_logica, carpeta / "extraccion")
            tiempos["logica_base_s"] = round(time.perf_counter() - t, 2)
            salida["pasos"]["logica"] = log
            # 3) copia + inyección
            t = time.perf_counter()
            logica = carpeta / "logica.nand"
            miembro_usr: Path | None = None
            miembros = miembros_particion(tar) if tar else {}
            wbi_base = version_wbi(Path(log["logica"]))
            cambios: dict[str, bool] = {}
            if solo_nflasha15 is None:                      # automático: la vía mínima si es equivalente
                solo_nflasha15 = False
                if tar:
                    cambios = cambian(Path(log["logica"]), miembros)
                    salida["pasos"]["particiones_que_cambian"] = cambios
                    # la cabecera `invl` de `nflasha5` (0x40000 B) solo se puede dejar de escribir si la base ya
                    # está en `invl`: si no, Loader3 reanuda la WBI vieja y se atasca en `stage 1` (medido)
                    cambiadas = {d for d, v in cambios.items() if v}
                    solo_nflasha15 = cambiadas == {"nflasha15"}
            if tar:
                escribe_nflasha5 = (not solo_nflasha15) and "nflasha5" in miembros
                if "nflasha15" not in cambios:
                    cambios |= cambian(Path(log["logica"]), {"nflasha15": miembros["nflasha15"]})
                salida["pasos"]["wbi"] = {"base": wbi_base, "escribe_nflasha5": escribe_nflasha5,
                                          "cambia_nflasha15": cambios.get("nflasha15"),
                                          "paquete_lleva_nflasha5": "nflasha5" in miembros}
                if not acepta_wbi_vieja:
                    exige_wbi_coherente(wbi_base, escribe_nflasha5, bool(cambios.get("nflasha15")))
            else:
                salida["pasos"]["wbi"] = {"base": wbi_base, "escribe_nflasha5": False, "cambia_nflasha15": None,
                                          "nota": "`--nflasha15` con un fichero suelto: no se compara ni se comprueba"}
            if tar:
                if solo_nflasha15:
                    salida["pasos"]["eleccion"] = ("solo cambia nflasha15 en el paquete: se escribe solo esa "
                                                   "partición (sin tocar /setting ni la cabecera de la WBI)")
                else:
                    salida["pasos"]["eleccion"] = ("el paquete cambia más de una partición: instala() completo")
            if solo_nflasha15 or nflasha15:
                subprocess.run(["cp", "--reflink=auto", log["logica"], str(logica)], check=True)
                t_copia = time.perf_counter() - t
                miembro_usr = carpeta / "nflasha15.miembro"
                if nflasha15:
                    shutil.copyfile(nflasha15, miembro_usr)
                else:
                    miembro_usr.write_bytes(miembros_particion(tar)["nflasha15"])
                inicio, tam = tabla_base()["nflasha15"]
                n = escribe_particion(logica, inicio, miembro_usr, tam)
                salida["pasos"]["inyeccion"] = {"modo": "solo nflasha15", "bytes": n,
                                                "origen": str(nflasha15 or "miembro del firmware.tar")}
            else:
                from instala_paquete_nand import instala

                with (carpeta / "instala.log").open("w", encoding="utf-8") as f, \
                        contextlib.redirect_stderr(f), contextlib.redirect_stdout(f):
                    hecho = instala(Path(log["logica"]), tar, logica)
                t_copia = 0.0
                salida["pasos"]["inyeccion"] = {"modo": "instala() completo", "miembros": hecho}
            tiempos["copia_inyeccion_s"] = round(time.perf_counter() - t, 2)
            tiempos["copia_reflink_s"] = round(t_copia, 2)
            # La identidad del `/usr` se mide en la imagen **lógica** (el chip no tiene desplazamiento lógico,
            # D-25) y es la que `provision.sh` programa después: es la misma que arranca QEMU.
            inicio_usr, _ = tabla_base()["nflasha15"]
            n_usr = (miembro_usr.stat().st_size if miembro_usr
                     else (len(miembros_particion(tar)["nflasha15"]) if tar else 0))
            usr_logica = sha256_region(logica, inicio_usr, n_usr) if n_usr else None
            # 4) provisión
            prov = provision(logica, carpeta / "camara.nand", carpeta)
            tiempos["provision_s"] = prov["segundos"]
            salida["pasos"]["provision"] = prov
            if not conserva_logica:
                logica.unlink(missing_ok=True)      # 539 MB de intermedio: sobra tras programar el chip
            # 5) arranque
            t = time.perf_counter()
            if sd is None:
                sd = carpeta / "sd.img"
                if not Path(sd).exists():
                    K.sd_crea(Path(sd))
            else:
                sd = Path(sd)
            srv, sock = lanza_sesion(carpeta / "camara.nand", Path(sd), carpeta)
            del sock
            t_esc = espera_escuchando(carpeta, srv)
            if t_esc is None:
                raise RuntimeError(f"el servidor no llegó a escuchar ({carpeta/'srv.log'}): "
                                   + (carpeta / "srv.log").read_text(errors="replace")[-400:])
            salida["pasos"]["escuchando_s"] = t_esc
            listo: dict | None = None
            vivo = espera_cfw(carpeta / "api.sock", espera)
            salida["pasos"]["espera"] = vivo
            tiempos["arranque_s"] = round(time.perf_counter() - t, 2)
            if not vivo["ok"]:
                raise RuntimeError(f"la cámara no llegó a estar viva con el CFW en {espera:.0f} s: "
                                   f"{vivo['motivo']}")
            # 6) comprobaciones
            t = time.perf_counter()
            cli = restaura.Cliente(carpeta / "api.sock", tope=420)     # `listo` puede gastar 240 s
            try:
                backup, cab = lee_backup(cli)
                estado = cli.pide({"cmd": "estado"})
                ver = comprueba_version(paq, carpeta, carpeta / "vm" / "qemu.log", backup,
                                        usr_sha256_nand=usr_logica, usr_bytes=n_usr,
                                        miembro=miembro_usr, tar=tar)
                if miembro_usr:                       # 86 MB de copia del miembro: ya solo hace falta su sha256
                    miembro_usr.unlink(missing_ok=True)
                fila = comprueba_fila_film(backup, carpeta)
                blob = comprueba_blob(cli, carpeta, look, npz)
                if hacer_listo:
                    t_l = time.perf_counter()
                    pant = espera_pantalla(cli, carpeta, tope=max(60.0, espera / 2))
                    tiempos["pantalla_s"] = pant["segundos"]
                    r = cli.pide({"cmd": "listo", "tope": 90})
                    tiempos["listo_s"] = round(time.perf_counter() - t_l, 2)
                    cli.pide({"cmd": "captura", "nombre": "tras-listo"})
                    listo = {"pantalla": pant, "dialogos": r.get("dialogos"), "incompletos": r.get("incompletos"),
                             "pantalla_tras": str(carpeta / "pantalla-tras-listo.png"),
                             "brillo_tras": brillo(carpeta / "pantalla-tras-listo.png")}
                if mantener:
                    espera_pantalla(cli, carpeta, tope=float(mantener))   # deja la cámara despierta y viva
            finally:
                cli.cierra()
            tiempos["comprobaciones_s"] = round(time.perf_counter() - t, 2)
            salida.update({"cfw": ver, "fila_film": fila, "blob": blob, "listo": listo,
                           "backup": cab, "estado": (estado or {}).get("estado")})
            salida["ok"] = bool(ver.get("ok") and fila["ok"] and blob["ok"])
            if not salida["ok"]:
                salida["motivo"] = "alguna comprobación del CFW no pasó"
        return salida
    except (RuntimeError, OSError, subprocess.SubprocessError, ValueError) as e:
        salida["motivo"] = f"{type(e).__name__}: {e}"
        return salida
    finally:
        salida["tiempos"]["total_s"] = round(time.perf_counter() - t0, 2)
        t_p = time.perf_counter()
        if parar:
            _para(carpeta)
        elif srv is not None and srv.poll() is not None:
            _para(carpeta)          # el servidor murió: no dejar su QEMU huérfana (por PID)
        else:
            salida["sesion"] = {"api_sock": str(carpeta / "api.sock"),
                                "nota": "viva; el modelo la apaga a los ~40 s sin teclas (D-43q)"}
        salida["tiempos"]["parada_s"] = round(time.perf_counter() - t_p, 2)


def _para(carpeta: Path) -> None:
    """Para la sesión por la API y, si no contesta, termina **sus** QEMU por PID."""
    import ae_serie_arranques as A

    try:
        import api

        api.cliente(carpeta / "api.sock", {"cmd": "parar"}, tope=60)
    except (OSError, ValueError):
        pass
    sin_qemu(tope=60, matar=carpeta)
    A._mata_servidor(carpeta)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="De un firmware_packed.dat a la cámara emulada con ese CFW, sin USB.",
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("paquete", type=Path, help="carpeta pkg-4.35/package-4.35, firmware.tar o firmware_packed.dat")
    ap.add_argument("carpeta", type=Path, help="carpeta de la sesión (NAND programada, api.sock, JSON)")
    ap.add_argument("--nand-base", type=Path, default=NAND_BASE, help="chip sellado de partida (no se toca)")
    ap.add_argument("--espera", type=float, default=180.0, help="tope de la espera a la cámara viva (s)")
    ap.add_argument("--json", type=Path, help="dónde dejar el JSON (por omisión CARPETA/arranca_paquete.json)")
    ap.add_argument("--look", type=int, default=1, help="nº de look de la lista única para el blob (1…N)")
    ap.add_argument("--looks", type=Path, default=LOOKS, help="looks.npz del catálogo del CFW")
    ap.add_argument("--nflasha15", type=Path, help="miembro nflasha15 ya extraído (salta el desempaquetado)")
    ap.add_argument("--solo-nflasha15", action="store_true",
                    help="escribe solo la partición nflasha15 (por omisión se elige solo si es lo único que cambia)")
    ap.add_argument("--instala", action="store_true", help="fuerza instala() completo (todas las particiones)")
    ap.add_argument("--logica-base", type=Path, help="imagen lógica ya extraída (no extrae ni cachea)")
    ap.add_argument("--cache-logica", type=Path, default=CACHE_LOGICA)
    ap.add_argument("--sd", type=Path, help="sd.img que se usa (por omisión CARPETA/sd.img: 30 GiB dispersos)")
    ap.add_argument("--listo", action="store_true", help="mide además la pantalla de disparo (camara.listo)")
    ap.add_argument("--parar", action="store_true", help="para la sesión al terminar (por omisión se deja viva)")
    ap.add_argument("--mantiene", type=float, default=0.0,
                    help="segundos de latido tras las comprobaciones (el modelo apaga la cámara sin teclas)")
    ap.add_argument("--conserva-logica", action="store_true", help="no borra CARPETA/logica.nand (473 MiB)")
    ap.add_argument("--wbi-vieja", action="store_true",
                    help="acepta reanudar la WBI de la base aunque no sea la del /usr inyectado (reproduce el "
                         "atasco de `stage 1`; por omisión se aborta con la receta)")
    a = ap.parse_args(argv)
    salida = arranca(a.paquete, a.carpeta, nand_base=a.nand_base, espera=a.espera, look=a.look, npz=a.looks,
                     nflasha15=a.nflasha15,
                     solo_nflasha15=True if a.solo_nflasha15 else (False if a.instala else None),
                     hacer_listo=a.listo,
                     parar=a.parar, sd=a.sd, cache_logica=a.cache_logica, conserva_logica=a.conserva_logica,
                     logica_base=a.logica_base, mantener=a.mantiene, acepta_wbi_vieja=a.wbi_vieja)
    destino = a.json or (a.carpeta / "arranca_paquete.json")
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(json.dumps(salida, indent=1, ensure_ascii=False))
    print(json.dumps({"ok": salida["ok"], "motivo": salida.get("motivo"), "tiempos": salida["tiempos"],
                      "cfw": {k: (salida.get("cfw") or {}).get(k) for k in ("version", "usr_igual", "looks_en_blob")},
                      "fila_film": (salida.get("fila_film") or {}).get("ok"),
                      "blob": {k: (salida.get("blob") or {}).get(k) for k in ("look", "cabecera", "igual_al_esperado")},
                      "json": str(destino)}, ensure_ascii=False))
    return 0 if salida["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
