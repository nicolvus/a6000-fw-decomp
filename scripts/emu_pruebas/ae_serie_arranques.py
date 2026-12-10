#!/usr/bin/env python3
"""ae_serie_arranques.py — un punto de la serie por ARRANQUE (la captura sólo da una toma).

Por qué así: medido el 09-12-2026, la captura de la máquina completa se atasca tras la
**primera** foto: la segunda pulsación de S2 no arranca ningún trabajo del ISP (0 comandos
`cxd_sa_command` nuevos), el par publicado no cambia y la pantalla deja de refrescar
(`build/emu434/ae-arm[AB]/atasco/arm-*.json`).  Mientras eso no esté arreglado, la serie se
mide con **un arranque por punto**: cada punto es una QEMU nueva desde la NAND sellada, una
toma, la lectura del par y el apagado.  Se paga el arranque (~90 s) y se gana que cada fila
sea independiente y reproducible.

Uso:
    python3 scripts/emu_pruebas/ae_serie_arranques.py --puntos build/emu434/ae-m3/puntos.json

Formato de `puntos.json` (lista):

    [{"nombre": "clara-off", "escena": "build/emu434/ae-med/escenas/clara.png",
      "minss": "00", "teclas": [], "levers": "on"}, …]

`levers` = "on" enciende el modelo (202/203/204/205/206) con k=113 y las cotas 0x0B08/0x1BF7;
"off" arranca el emulador tal cual (palanca apagada).  Evidencia en
`build/emu434/<sesión>/serie-arranques/{puntos.json,resultados.json}`.

Con `--snapshot` la base de cada grupo se guarda **despierta** y se **verifica** restaurándola, y cada
punto espera su restauración **por condición** (`restaura.espera`: migración hecha, cabecera `BK4` en
0x82EC0000 y pantalla pintada).  La espera de «una QEMU a la vez» mira los nombres reales del proceso
(`NOMBRES_QEMU`): antes buscaba `qemu-a6000-audi`, que en esta máquina no existe, así que no esperaba
nada.  Todo eso, y las tres formas de fallar que quita, en `reports/humo-436-20261213.md` §2.
"""
from __future__ import annotations

import argparse
import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ae_api
import restaura

RAIZ = Path(__file__).resolve().parents[2]
EMU = RAIZ / "build/emu434"
PY = sys.executable
OFF = 0x40000000
ID_MINSS = 0x1070205
PL_OBJ = 0x43EA5B4C
AE_PTR = 0x43EAE26C
FP_OBJ = 0x43EA6AD4          # `fp` de la decisión (`*(0x4401EEE4+0x353C)`): banderas Tv/ISO fijo
ISO_CODIGO = 0x44000418      # global del código ISO que lee 0x4382FD48

# Nombres con los que puede aparecer QEMU en el sistema: `maq-ae`/`maq-pruebas` tienen el binario como
# `qemu-system-arm` y en otras máquinas va por los enlaces `qemu-a6000-audit`/`qemu-a6000-audi`.  La
# espera de «una QEMU a la vez» miraba solo `qemu-a6000-audi`, que en esta máquina **no existe nunca**:
# o sea que no esperaba nada (medido el 13-12-2026, `reports/humo-436-20261213.md` §2.4).
NOMBRES_QEMU = ("qemu-system-arm", "qemu-a6000-audit", "qemu-a6000-audi")

LEVERS = ("-global cxd90014-opd.medida-ae-techo=0x1BF7 "
          "-global cxd90014-opd.medida-ae-suelo=0x0B08 "
          "-global cxd90014-opd.medida-ae-pl=on")


def u16(ses: str, va: int) -> int:
    return int.from_bytes(ae_api.mem(ses, va + OFF, 2), "little")


def u32(ses: str, va: int) -> int:
    return int.from_bytes(ae_api.mem(ses, va + OFF, 4), "little")


def ev100(out0: int, out2: int, f: float = 3.5) -> float:
    import math
    t = 2.0 ** ((0x1000 - out0) / 256.0)
    iso = 100.0 * 2.0 ** (out2 / 256.0)
    return math.log2(f * f / t) - math.log2(iso / 100.0)


def ocr(png: Path) -> str:
    r = subprocess.run(["tesseract", str(png), "stdout", "--psm", "11"],
                       capture_output=True, text=True, check=False)
    return " ".join(r.stdout.split())


def _zombi(pid: int) -> bool:
    """¿El proceso está en estado `Z`?  Un QEMU **muerto y sin recoger** no es una máquina viva.

    Medido el 13-12-2026 (`build/emu435/humo436/r1b`): un servidor que se quedó en `accept()` con su
    QEMU ya terminado dejaba el hijo en `<defunct>`; `pgrep -x` lo seguía listando y `_sin_qemu` no
    daba el sí **nunca**, así que los tres bloques siguientes del humo se negaron a medir («hay una
    QEMU viva que no se va») con la máquina apagada.
    """
    try:
        campos = Path(f"/proc/{pid}/stat").read_text().split()
    except OSError:
        return True          # ya no existe: tampoco es una QEMU viva
    return len(campos) > 2 and campos[2] == "Z"


def qemu_pids() -> dict[int, str]:
    """PID → línea de órdenes de las QEMU vivas, mirando los tres nombres posibles **por PID**.

    `pgrep -x` (nunca `pgrep -f` con la ruta, que se encontraría a sí mismo) y la línea de órdenes se
    lee de `/proc/<pid>/cmdline`.  Con el nombre equivocado —`qemu-a6000-audi`, que en esta máquina no
    existe— la espera de «una QEMU a la vez» volvía al instante y la sesión siguiente arrancaba con la
    anterior todavía soltando su ~1,5 GB.  Los hijos en estado `Z` (muertos sin recoger) se descartan.
    """
    fuera: dict[int, str] = {}
    for nombre in NOMBRES_QEMU:
        r = subprocess.run(["pgrep", "-x", nombre], capture_output=True, text=True, check=False)
        for trozo in r.stdout.split():
            pid = int(trozo)
            if _zombi(pid):
                continue
            try:
                fuera[pid] = Path(f"/proc/{pid}/cmdline").read_bytes().replace(b"\0", b" ").decode(errors="replace")
            except OSError:
                pass
    return fuera


def servidores_pids() -> dict[int, str]:
    """PID → línea de órdenes de los `srv.py` del arnés, para no dejar uno colgado con su QEMU muerto."""
    fuera: dict[int, str] = {}
    for d in Path("/proc").iterdir():
        if not d.name.isdigit():
            continue
        try:
            cmd = (d / "cmdline").read_bytes().replace(b"\0", b" ").decode(errors="replace")
        except OSError:
            continue
        if "srv.py" in cmd and str(EMU) in cmd and not _zombi(int(d.name)):
            fuera[int(d.name)] = cmd
    return fuera


def _mata_servidor(carpeta: Path, tope: float = 10) -> list[int]:
    """Termina por PID los servidores de **esa** carpeta de sesión; devuelve los que se mataron.

    Un servidor en `accept()` no se entera de que su QEMU murió: se queda vivo con el `api.sock`
    enlazado y su hijo en `<defunct>`.  Se mata solo si su línea de órdenes lleva la carpeta.
    """
    muertos: list[int] = []
    for pid, cmd in servidores_pids().items():
        if str(carpeta) not in cmd:
            continue
        try:
            os.kill(pid, signal.SIGTERM)
            muertos.append(pid)
        except OSError:
            pass
    fin = time.time() + tope
    while muertos and time.time() < fin:
        # `Z` cuenta como muerto: si el padre no lo recoge, `/proc/<pid>` sigue ahí sin ser un proceso vivo.
        if all(not Path(f"/proc/{p}").exists() or _zombi(p) for p in muertos):
            break
        time.sleep(0.2)
    for p in muertos:
        try:
            os.kill(p, signal.SIGKILL)
        except OSError:
            pass
    return muertos


def _sin_qemu(tope: float = 60, matar: Path | None = None) -> bool:
    """Espera (por condición, no 3 s fijos) a que no quede ninguna QEMU; False si sigue habiendo.

    `matar` = carpeta de sesión cuyas QEMU huérfanas se pueden terminar **por PID** (nunca por patrón
    de la línea de órdenes): sirve cuando el servidor de la API murió y nadie pudo parar su QEMU — la
    siguiente arrancaba con dos a la vez y el invitado no llegaba ni a pintar (medido el 13-12-2026:
    `serie_435.py` con la pantalla negra 220 s y **0** `S2REQ`).
    """
    fin = time.time() + tope
    while True:
        vivos = qemu_pids()
        if not vivos:
            return True
        if matar is not None:
            for pid, cmd in vivos.items():
                if str(matar) in cmd:
                    try:
                        os.kill(pid, signal.SIGTERM)
                    except OSError:
                        pass
        if time.time() >= fin:
            return False
        time.sleep(0.3)


def _par_estable(nombre: str, tope: float = 15) -> None:
    """Tras la toma, espera a que el par publicado (`pl_74`) sea distinto de 0 y no cambie en dos lecturas a 1 s."""
    fin = time.time() + tope
    ant = None
    while time.time() < fin:
        v = u16(nombre, PL_OBJ + 0x74)
        if v and v == ant:
            return
        ant = v
        time.sleep(1)


def _brillo(png: Path) -> float:
    """Brillo medio del fotograma: lo usa el humo para decidir si una captura está viva."""
    from PIL import Image, ImageStat
    return ImageStat.Stat(Image.open(png).convert("L")).mean[0]


def _extra(p: dict) -> str:
    """Palancas del punto: las 202-206, más el ISO por índice (207) si el punto lo pide."""
    if p.get("levers", "on") != "on":
        return ""
    extra = LEVERS
    if p.get("iso") is not None:
        extra += f" -global cxd90014-opd.iso-codigo={int(p['iso'])}"
    return extra.strip()


def _arranca(nombre: str, p: dict, snap: str | None = None) -> bool:
    """Lanza la sesión (`snap` = arranque desde snapshot) y espera a que escuche; False si no llega."""
    env = {**os.environ, **({"SNAP": snap} if snap else {})}
    t_lanz = time.time()
    subprocess.run(["sh", str(RAIZ / "scripts/emu_pruebas/arranca_ae.sh"), nombre,
                    p["escena"], str(p.get("k", 113)), _extra(p)],
                   capture_output=True, text=True, timeout=180, check=False, env=env)
    # `arranca_ae.sh` lanza el servidor y vuelve: hay que esperar a que escuche, o `listo`
    # se come un «Connection refused» y deja una QEMU huérfana arrancando (medido: 8 en 20 s).
    # El `srv.log` se reescribe al lanzar: se exige que su fecha sea **de este lanzamiento**, o un
    # fichero de una corrida anterior con «escuchando» daría por buena una sesión que aún no existe.
    srv_log = EMU / nombre / "srv.log"
    fin = time.time() + 120
    while time.time() < fin:
        try:
            if srv_log.stat().st_mtime >= t_lanz - 1 and "escuchando" in srv_log.read_text(errors="replace"):
                return True
        except FileNotFoundError:
            pass
        time.sleep(0.3)
    return False


def _para(nombre: str) -> None:
    """Para la sesión y, si su servidor no contesta, termina **su** QEMU por PID.

    Medido el 13-12-2026: una sesión cuyo servidor se quedó colgado sobrevivió a `parar` y a
    `_sin_qemu()`; su QEMU siguió con los 1,5 GB puestos y los dos bloques siguientes del humo se
    negaron a medir con razón («hay una QEMU viva que no se va»).  Se mata por PID y solo si la línea de
    órdenes lleva la carpeta de **esta** sesión.
    """
    ae_api.api(nombre, {"cmd": "parar"}, tope=60)
    _sin_qemu(matar=EMU / nombre)
    # Si el servidor siguió en `accept()` con su QEMU ya muerto, se queda con el `api.sock` y su hijo en
    # `<defunct>`: `_sin_qemu` lo leía como una máquina viva y el humo se negaba a medir (r1b, 13-12-2026).
    _mata_servidor(EMU / nombre)


def _base_valida(snap: str, p: dict) -> dict:
    """Restaura la base recién guardada y comprueba lo que necesita el humo: Backup en RAM y pantalla.

    Es la verificación que faltaba: una base guardada con la cámara dormida restaura una pantalla negra
    **para siempre** (el ahorro de energía del modelo no vuelve, ni con `system_wakeup` ni con teclas:
    medido el 13-12-2026, brillo 0,3 con las tres cosas) y los tres puntos de su grupo se pierden.

    Si la sesión no llega a escuchar se dice (`ok: False`) y **se para igual**: antes se seguía de
    largo, el `connect` del `api.sock` lanzaba `ConnectionRefusedError`, se caía el bloque entero del
    humo y su QEMU se quedaba viva (`build/emu434/humo-snap1-verifica/vm/qemu.log`).
    """
    nombre = f"{snap}-verifica"
    if not _arranca(nombre, p, snap):
        _para(nombre)
        return {"ok": False, "motivo": "la sesión de verificación no llegó a escuchar",
                "status": None, "brillo": None, "reinicios": 0, "segundos": None}
    try:
        sonda = restaura.SondaApi(nombre, RAIZ)
        try:
            return restaura.espera(sonda, tope=120)
        finally:
            sonda.cierra()
    except OSError as e:
        return {"ok": False, "motivo": f"la sonda de verificación falló: {type(e).__name__}: {e}",
                "status": None, "brillo": None, "reinicios": 0, "segundos": None}
    finally:
        _para(nombre)


def prepara_snap(p: dict, snap: str, intentos: int = 2, diario: Path | None = None) -> dict:
    """Un arranque en frío hasta `listo` (antes de escribir Min.SS), guarda la cámara en `snap` y la para.

    La base se guarda **despierta** y se **verifica** restaurándola; si la comprobación falla se repite
    el arranque en frío (`intentos`).  Antes no se miraba nada: si `listo` se rendía por su tope de
    reloj (240 s) o la pantalla no volvía, se guardaba igual una base muerta y los puntos
    de ese grupo salían «sin pantalla» (medido: `build/emu434/repro-tenue-snap0-base/pantalla-00-despierta.png`,
    brillo 0,3, y 3/3 puntos perdidos).

    `diario` — el JSON de intentos se escribe **tras cada intento** (no al final): si algo revienta,
    la evidencia de lo que sí se midió queda en disco.
    """
    nombre = f"{snap}-base"
    destino = EMU / snap
    historial = []

    def _apunta() -> None:
        if diario is not None:
            diario.parent.mkdir(parents=True, exist_ok=True)
            diario.write_text(json.dumps({"ok": False, "snap": snap, "intentos": historial},
                                         indent=1, ensure_ascii=False))

    for intento in range(1, intentos + 1):
        if not _arranca(nombre, p):
            historial.append({"intento": intento, "fallo": "la sesión no llegó a escuchar"})
            _apunta()
            continue
        r = ae_api.api(nombre, {"cmd": "listo", "tope": 240}, tope=280)
        fila: dict = {"intento": intento, "listo_ok": bool(r.get("ok")),
                      "listo_incompleto": bool(r.get("incompletos"))}
        if not (r.get("ok") and not r.get("incompletos")):
            fila["fallo"] = f"listo: {json.dumps(r, ensure_ascii=False)[:160]}"
            historial.append(fila)
            _apunta()
            _para(nombre)
            continue
        destino.mkdir(parents=True, exist_ok=True)
        # La base se guarda con la cámara despierta: `espera` manda `system_wakeup` + latido y exige
        # brillo > 20 antes de dar el sí.
        sonda = restaura.SondaApi(nombre, RAIZ)
        try:
            despierta = restaura.espera(sonda, tope=90)
        finally:
            sonda.cierra()
        fila["despierta"] = despierta
        if despierta["ok"]:
            mig = destino / "estado.mig"
            g = ae_api.api(nombre, {"cmd": "guardar", "mig": str(mig)}, tope=280)
            fila["guardar"] = {k: g.get(k) for k in ("ok", "completado", "bytes", "guardar_s",
                                                     "existe", "motivo", "status")}
            if g.get("ok") and g.get("completado") and restaura.mig_ok(mig):
                for f in ("camara.nand", "sd.img"):
                    subprocess.run(["cp", "--reflink=auto", str(EMU / nombre / f), str(destino / f)], check=True)
                _para(nombre)
                try:
                    fila["verifica"] = _base_valida(snap, p)
                except OSError as e:   # la sonda de verificación: se trata como intento fallido
                    fila["verifica"] = {"ok": False, "motivo": f"{type(e).__name__}: {e}"}
                historial.append(fila)
                _apunta()
                if fila["verifica"]["ok"]:
                    return {"ok": True, "snap": snap, "intentos": historial}
                continue
            fila["fallo"] = (f"no se guardó la base: {json.dumps(fila['guardar'], ensure_ascii=False)[:160]}"
                             f"; estado.mig={'sí' if mig.is_file() else 'no'}")
        else:
            fila["fallo"] = f"la base no se despertó: {despierta['motivo']}"
        _para(nombre)
        historial.append(fila)
        _apunta()
    return {"ok": False, "snap": snap, "intentos": historial}


def _dispara(nombre: str, intentos: int = 2) -> int:
    """Medio disparo + disparo y comprobación del par publicado; devuelve el intento que lo consiguió.

    El modelo pierde pulsaciones: medido el 13-12-2026, `humo-clara-off` (la primera restauración tras
    crear la base) quedó con `pl_74 = 0` y **ni un** `S2REQ high` en el `qemu.log` mientras el invitado
    seguía midiendo la AE (1 494 líneas) — la tecla no llegó.  Repetir el disparo cuesta 3 s y evita
    perder el punto por el arnés; la decisión que se mide sigue siendo la primera que la cámara publica.
    """
    for intento in range(1, intentos + 1):
        ae_api.api(nombre, {"cmd": "tecla", "k": "s", "ms": 400})
        time.sleep(0.8)
        ae_api.api(nombre, {"cmd": "tecla", "k": "spc", "ms": 1500})
        time.sleep(3)
        _par_estable(nombre, tope=8)
        if u16(nombre, PL_OBJ + 0x74):
            return intento
    return 0


def un_punto(p: dict, k: int, snap: str | None = None) -> dict:
    """El punto medido, con **tandas**: si la cámara no publica par, se repite la sesión entera.

    La captura de la máquina completa pierde alguna pulsación de S2 (D-43q/D-43t): medido el 13-12-2026,
    `humo-tenue-off` y `humo-tenue-1000` quedaron con `pl_74 = 0` con el invitado `running`, la pantalla
    pintada y **ningún** `S2REQ high`, también tras repetir el disparo.  Lo que sí funciona es una sesión
    nueva desde la misma base (así se midieron los seis puntos del 12-12, uno por arranque), así que el
    punto se reintenta entero (`tandas`, 3) y la fila dice cuántas costó.
    """
    tandas = int(p.get("tandas", 3))
    for tanda in range(1, tandas + 1):
        fila = _una_tanda(p, k, snap)
        if fila.get("pl_74") or fila.get("error"):
            fila["tandas"] = tanda
            return fila
    fila["tandas"] = tandas
    return fila


def _una_tanda(p: dict, k: int, snap: str | None = None) -> dict:
    nombre = p["nombre"]
    restauracion = None
    intentos_restaura = []
    if snap:
        # Por condición (`restaura.espera`), no por reloj: migración terminada, Backup en RAM (la lectura
        # que fallaba con 16 B a cero venía de leer la DDR antes de que el `-incoming` la cargara), pantalla
        # pintada **y el invitado ejecutando** (`running`; ver `restaura.espera`).  Si la restauración sale
        # dormida se repite una vez: es un estado del `load`, no de la base, y el punto no se puede medir
        # sobre un invitado parado.
        for intento in (1, 2):
            if not _arranca(nombre, p, snap):
                _para(nombre)
                restauracion = {"ok": False, "motivo": "la sesión no llegó a escuchar"}
                intentos_restaura.append({"intento": intento, "ok": False,
                                          "motivo": restauracion["motivo"]})
                continue
            sonda = restaura.SondaApi(nombre, RAIZ)
            try:
                restauracion = restaura.espera(sonda, tope=float(p.get("tope_restaura", 240)))
            finally:
                sonda.cierra()   # el servidor atiende una conexión cada vez: no se deja abierta
            servidor = EMU / nombre / "restauracion.json"
            if servidor.is_file():
                restauracion["servidor"] = json.loads(servidor.read_text())
            intentos_restaura.append({"intento": intento, "ok": restauracion["ok"],
                                      "motivo": restauracion["motivo"],
                                      "segundos": restauracion["segundos"],
                                      "status": restauracion["status"],
                                      "reinicios": restauracion["reinicios"]})
            if restauracion["ok"]:
                break
            # La evidencia de la intentona queda al lado antes de que la sesión siguiente la pise.
            (EMU / nombre / f"restauracion-fallida-{intento}.json").write_text(
                json.dumps(restauracion, indent=1, ensure_ascii=False))
            _para(nombre)
        if not restauracion["ok"]:
            return {"punto": nombre, "error": f"snapshot no listo: {restauracion['motivo']}",
                    "restauracion": restauracion, "intentos_restaura": intentos_restaura}
        r = {"ok": True}
    else:
        _arranca(nombre, p)
        r = ae_api.api(nombre, {"cmd": "listo", "tope": 240}, tope=280)
    if not r.get("ok"):
        _para(nombre)
        return {"punto": nombre, "error": f"listo: {str(r)[:200]}"}
    if "minss" in p:
        ae_api.api(nombre, {"cmd": "ajuste", "id": ID_MINSS, "valor": str(p["minss"])})
    leido = ae_api.api(nombre, {"cmd": "backup", "id": ID_MINSS}).get("hex")
    for tecla in p.get("teclas", []):
        t, _, ms = str(tecla).partition(":")
        ae_api.api(nombre, {"cmd": "tecla", "k": t, "ms": int(ms or 250)})
        time.sleep(0.7)
    time.sleep(1.5)
    cap = ae_api.api(nombre, {"cmd": "captura", "nombre": f"{k:02d}-{nombre}"})
    texto = ocr(Path(cap["png"])) if cap.get("ok") else ""
    disparo = _dispara(nombre)
    obj = u32(nombre, AE_PTR)
    # 207: el par de la decisión está en `+0x74` (Tv), `+0xEC` (0x1000 − Sv = ganancia de ISO,
    # 0 = ISO 100) y `+0xDE` (Sv).  `+0x76` es `out[1]` y el firmware lo escribe **siempre 0**
    # (`0x437B07E4 strh r2,[r0,#2]` con `r2 = 0`): leerlo como Sv fue el «Sv = 0» del 09-12.
    par = {"pl_74": u16(nombre, PL_OBJ + 0x74), "pl_76": u16(nombre, PL_OBJ + 0x76),
           "pl_ec": u16(nombre, PL_OBJ + 0xEC), "pl_de": u16(nombre, PL_OBJ + 0xDE),
           "pl_22": u16(nombre, PL_OBJ + 0x22), "pl_24": u16(nombre, PL_OBJ + 0x24),
           "iso_codigo": u32(nombre, ISO_CODIGO) & 0xFF,
           "fp_31": int.from_bytes(ae_api.mem(nombre, FP_OBJ + 0x31 + OFF, 1), "little"),
           "fp_0c": u16(nombre, FP_OBJ + 0x0C)}
    if 0x80000000 <= obj < 0xC0000000:
        par.update({"ae_38": u16(nombre, obj + 0x38), "ae_3a": u16(nombre, obj + 0x3A),
                    "ae_5a": u16(nombre, obj + 0x5A), "ae_184": u16(nombre, obj + 0x184),
                    "ae_154": u16(nombre, obj + 0x154), "ae_164": u16(nombre, obj + 0x164)})
    _para(nombre)
    fila = {"punto": nombre, "disparo_intentos": disparo,
            "escena": p["escena"], "levers": p.get("levers", "on"),
            "minss_escrito": p.get("minss"), "minss_leido": leido,
            "teclas": p.get("teclas", []), "ocr": texto, **par}
    if restauracion is not None:
        fila["restauracion"] = {k: restauracion.get(k) for k in ("t_migracion", "t_backup", "t_pantalla",
                                                                  "t_corriendo", "status", "reinicios",
                                                                  "vigilante", "brillo")}
        fila["intentos_restaura"] = intentos_restaura
        if "servidor" in restauracion:
            fila["restauracion"]["servidor"] = {k: restauracion["servidor"][k]
                                                for k in ("segundos", "t_migracion", "t_backup",
                                                          "t_pantalla", "t_corriendo", "vigilante",
                                                          "latidos", "reinicios")}
    if par["pl_74"]:
        fila["ev100"] = round(ev100(par["pl_74"], par["pl_ec"], p.get("f", 3.5)), 3)
        fila["iso"] = round(100.0 * 2.0 ** (par["pl_ec"] / 256.0), 1)
    return fila


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--puntos", required=True)
    ap.add_argument("--snapshot", action="store_true", help="arranca desde snapshot los puntos con la misma escena, k y palancas")
    a = ap.parse_args()
    puntos = json.loads(Path(a.puntos).read_text())
    carpeta = EMU / (puntos[0].get("sesion") or "ae-serie-arranques")
    (carpeta / "serie-arranques").mkdir(parents=True, exist_ok=True)
    destino = carpeta / "serie-arranques"
    (destino / "puntos.json").write_text(json.dumps(puntos, indent=1))
    # Puntos que comparten escena, k y palancas parten del mismo estado: una sola vez en frío (con `--snapshot`) y el
    # resto, y también el primero, desde el snapshot (7 s en vez de ~90 s). Los grupos de un solo punto van en frío.
    grupos: dict[tuple, list[int]] = {}
    for i, p in enumerate(puntos):
        grupos.setdefault((p["escena"], p.get("k", 113), p.get("levers", "on"), p.get("f"),
                           p.get("iso")), []).append(i)
    snaps: dict[int, str] = {}
    if a.snapshot:
        for g, idx in enumerate(v for v in grupos.values() if len(v) > 1):
            nombre = f"{puntos[0].get('sesion') or 'ae-serie-arranques'}-snap{g}"
            base = prepara_snap(puntos[idx[0]], nombre, diario=destino / f"base-{nombre}.json")
            (destino / f"base-{nombre}.json").write_text(json.dumps(base, indent=1, ensure_ascii=False))
            if base["ok"]:
                snaps.update({i: nombre for i in idx})
            else:
                print(f"snapshot {nombre}: {base['intentos'][-1].get('fallo', 'no se pudo verificar')}; "
                      "esos puntos van en frío", flush=True)
    filas = []
    for k, p in enumerate(puntos):
        fila = un_punto(p, k, snaps.get(k))
        fila["arranque"] = "snapshot" if k in snaps else "frio"
        filas.append(fila)
        (destino / "resultados.json").write_text(json.dumps(filas, indent=1, ensure_ascii=False))
        print(json.dumps(fila, ensure_ascii=False)[:700], flush=True)
    print(json.dumps({"puntos": len(filas), "json": str(destino / "resultados.json")}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
