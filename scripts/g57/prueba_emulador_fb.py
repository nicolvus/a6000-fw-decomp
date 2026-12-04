#!/usr/bin/env python3
"""G57 / F2 — prueba de emulador de Focus Bracket: un pulso del disparador debe dar N tomas y N−1 órdenes de paso de enfoque `0x1D`.

Contrato de SA-0 (`build/emu425/harness.py`): `bloqueo()` + `Camara(nand=…)` sobre la NAND 4.28 sellada con `prepara_nand_fb.py`.

El ajuste lo deja puesto `prepara_nand_fb.py` en el `/setting/Backup.bin` del volcado (índice de la opción en la propiedad del Backup,
`0x107020E` = «Focus Bracket» y `0x107020F` = «Focus Br. paso», con el checksum `0x20` rehecho), así que aquí solo se arranca **una vez**,
se comprueba en la RAM de la cámara que los dos ids valen lo que el menú habría escrito, se da **un pulso** del disparador y se cuentan las
capturas de la SD emulada y las tramas `0x1D` de la montura.

Uso: $P scripts/g57/prueba_emulador_fb.py [build/g57-f2] [--nand build/g57-f2/escalera.nand] [--n 3]
"""
from __future__ import annotations

import argparse
import json
import os
import re
import struct
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "scripts/emu"), str(ROOT / "build/emu425")]
import camara as C
from harness import Camara, bloqueo

FB_N, FB_PASO = C.ID_FB_N, C.ID_FB_PASO               # ids de esta build (build_cfw_film.FB_IDS)
IDX_N = {3: 1, 5: 2, 10: 3, 15: 4, 20: 5, 30: 6}      # índice de la opción en la tabla de cfw_ajustes
IDX_GRUESO = 2                                        # «Focus Br. paso»: Fino 0, Medio 1, Grueso 2
PASO_GRUESO = 64                                      # valor que la tabla de cfw_ajustes da a «Grueso»


def fija_backup(img: bytes, valores: dict[int, int], *, estricto: bool = True) -> tuple[bytes, dict]:
    """Devuelve la imagen Backup con las propiedades de 1 B puestas a `valores` y el checksum rehecho, y su diagnóstico.

    Solo toca ids de 1 B que valen 0 (el hueco libre de g56) y comprueba que el checksum guardado es la suma de `Backup.suma`
    (`estricto`; el Backup leído de la RAM puede tener cambios sin guardar, porque el checksum se rehace al cerrar el menú).
    """
    b = C.Backup(img)
    guardado = struct.unpack_from("<I", img, 0x20)[0]
    diag = {"checksum_guardado": f"0x{guardado:08x}", "suma": f"0x{b.suma():08x}", "total": f"0x{b.total:x}"}
    if guardado != b.suma():
        if estricto:
            raise ValueError(f"el checksum del Backup no es la suma simple: guardado {diag['checksum_guardado']}, suma {diag['suma']}")
        diag["desfase"] = f"{guardado - b.suma():+#x}"
    d = bytearray(img)
    for pid, v in valores.items():
        e = b.entrada(pid)
        if e is None:
            raise KeyError(f"el Backup no tiene 0x{pid:X}")
        _attr, ptr = struct.unpack_from("<HI", d, e)
        sz, off = ptr >> 24, ptr & 0xFFFFFF
        if sz != 1 or d[off] != 0:
            raise ValueError(f"0x{pid:X}: no es una propiedad de 1 B a cero (sz={sz}, valor={d[off]})")
        d[off] = v
        diag[f"0x{pid:X}"] = {"entrada": f"0x{e:x}", "offset": f"0x{off:x}", "valor": v}
    d[0x20:0x24] = b"\0\0\0\0"
    suma = sum(x for i, x in enumerate(d[:b.total]) if not 0x20 <= i < 0x24) & 0xFFFFFFFF
    struct.pack_into("<I", d, 0x20, suma)
    C.Backup(bytes(d))                                # valida la imagen resultante
    diag["checksum_nuevo"] = f"0x{suma:08x}"
    diag["bytes_cambiados"] = sum(1 for a, x in zip(img, d) if a != x)
    return bytes(d), diag


def que_hay_en_pantalla(texto: str) -> str:
    """Clasifica el OCR de la pantalla: `aviso` (área/fecha), `disparo` (live view) u `otra`.

    El aviso se reconoce por su texto —«Ajustar area/fecha/hora · Cancelar < Seleccionar @ Intro»— y la pantalla de disparo por el OSD que siempre
    lleva (`FINE`/`AWB`). Con los textos reales medidos el 03-12: `build/g57-f8/disparo-1.png` es el aviso y `disparo-2.png` la pantalla de disparo.
    """
    t = C.normaliza(texto)
    if any(x in t for x in ("ajustar area", "fecha/hora", "area/fecha")):
        return "aviso"
    if "fine" in t or "awb" in t:
        return "disparo"
    return "otra"


def cierra_aviso(c: Camara, carpeta: Path) -> dict:
    """Deja la cámara en la pantalla de disparo: cierra el aviso de área/fecha y lo comprueba por OCR.

    `completa.dialogo()` reconoce los diálogos por el botón naranja grande y este aviso no lo tiene, así que `listo()` lo da por bueno y la cámara
    se queda dentro: el disparador se va en editar la fecha y salen 0 capturas (medido: `build/g57-f8/disparo-1.png`). En el aviso el botón de
    cancelar es el de la **izquierda** (la barra dice «Cancelar < Seleccionar @ Intro»), así que se va a la izquierda y se pulsa Intro; si el OCR no
    reconoce la pantalla se prueba Intro a secas. Solo se da por cerrado cuando se ve la pantalla de disparo.
    """
    pasos = []
    for intento in range(6):
        png = c.captura(f"0{intento + 1}-pantalla.png")
        texto = c.ocr(png)
        clase = que_hay_en_pantalla(texto)
        pasos.append({"captura": str(png), "ocr": C.normaliza(texto)[:160], "pantalla": clase})
        if clase == "disparo":
            break
        if clase == "aviso":
            c.teclas("left", "left", "left", "ret", pausa=3)
        else:
            c.teclas("ret", pausa=3)
        time.sleep(4)
    return {"pasos": pasos, "cerrado": pasos[-1]["pantalla"] == "disparo"}


CELDA = 0x10E2C20          # celda de la serie en el .bss de `libObj` (`+0` tomas, `+4` N; `focus_bracket_serie.CELDA`)


BASE_DDR = 0x80000000     # la DDR está mapeada aquí (`BASE_BACKUP` = 0x82EC0000, `dmesg` = 0x80000000+)


def busca_en_la_ram(c: Camara, patron: bytes, *, mib: int = 4, tope: int = 1024) -> list[int]:
    """Direcciones físicas donde aparece `patron` en la DDR (trozos de `mib` MiB desde `BASE_DDR`, como `dmesg`)."""
    paso = mib << 20
    fuera: list[int] = []
    for pa in range(BASE_DDR, BASE_DDR + (tope << 20), paso):
        try:
            datos = c.memoria(pa, paso)
        except OSError:
            break
        i = datos.find(patron)
        while i >= 0:
            fuera.append(pa + i)
            i = datos.find(patron, i + 1)
    return fuera


def celda_de_la_serie(c: Camara, *, mib: int = 16) -> dict:
    """Busca el código de la cueva en la RAM y, si está, lee la celda de la serie por su dirección física.

    Es la prueba más fuerte cuando el disparador de la emulada no es fiable: si la cueva está en RAM y la celda se arma con el pulso, el parche se
    está ejecutando. La celda vive en el `.bss` de `libObj`, así que su dirección física es `base + CELDA` con `base = PA_cueva − CAVE`
    (el `.so` se mapea con sus VA = desplazamientos).
    """
    import focus_bracket_serie as F

    firma = F.piezas()[F.CAVE][:16]
    control = F.SRC.read_bytes()[F.CAVE:F.CAVE + 16]     # bytes del 3.21/4.25 en la misma VA: testigo de que hay libObj en la DDR
    sitios = busca_en_la_ram(c, firma, mib=mib)
    testigos = busca_en_la_ram(c, control, mib=mib)
    out: dict = {"firma": firma.hex(), "posiciones": [hex(x) for x in sitios][:4],
                 "testigo_original": control.hex(), "testigos": [hex(x) for x in testigos][:4]}
    if sitios:
        base = sitios[0] - F.CAVE
        out["base_mapeo"] = hex(base)
        out["celda_pa"] = hex(base + F.CELDA)
        out["celda"] = c.memoria(base + F.CELDA, 8).hex()
    out["veredicto"] = ("la cueva esta en la DDR: corre el libObj del paquete" if sitios else
                        "libObj sin parchear en la DDR: corre el del 4.25" if testigos else
                        "no aparece ninguno de los dos: la sonda no ve el libObj")
    return out


def shell_camara(puerto: int, orden: str, espera: float = 6) -> str:
    """Ejecuta `orden` en la consola de la cámara (el modelo la abre con `shell-socket`) y devuelve lo que conteste."""
    import socket

    with socket.create_connection(("127.0.0.1", puerto), timeout=10) as s:
        s.settimeout(espera)
        s.sendall(f"{orden}\n".encode())
        datos = b""
        try:
            while True:
                trozo = s.recv(65536)
                if not trozo:
                    break
                datos += trozo
        except OSError:
            pass
    return datos.decode("utf-8", "replace")


def huellas_de_la_camara(carpeta: Path, puerto: int) -> dict:
    """`md5sum` de `/usr/lib/libObj.so` y `/system/av-cam.bin` dentro de la cámara: dice qué código corre de verdad.

    Se compara con los hashes del paquete: si coinciden, la NAND sellada reanuda el 4.28; si no, la foto de la WBI manda y el parche no está
    en RAM (que es lo que explicaría que un pulso dé una sola toma y no salga ninguna trama `0x1D`).
    """
    out: dict = {}
    for etiqueta, ruta in (("libObj", "/usr/lib/libObj.so"), ("avcam", "/system/av-cam.bin")):
        salida = shell_camara(puerto, f"md5sum {ruta}; ls -l {ruta}")
        out[etiqueta] = {"ruta": ruta, "salida": salida.strip()[-300:]}
    out["mounts"] = shell_camara(puerto, "cat /proc/mounts | grep -i nflasha", espera=4).strip()[-400:]
    (carpeta / "shell.txt").write_text(json.dumps(out, indent=1, ensure_ascii=False))
    return out


def maquina_con_objetivo(carpeta: Path, shell: int | None = None) -> tuple[str, ...]:
    """`-M` completa con un objetivo E montado (`lens=ekit`), que es lo que hace falta para que salgan tramas de montura.

    `run.sh` fija `-M sony-a6000` sin propiedades de objetivo y su valor por defecto es la montura vacía (`lens=none`): sin objetivo,
    `av-cam` no abre el puerto de la montura y el modelo no registra **ninguna** trama (`tramas_lente()` = 0 aunque el código emita la orden).
    Se repite aquí la cadena de `run.sh` + `lens=ekit`; si SA-0 expone `Camara(lente=…)`, esto se sustituye por ese parámetro.
    """
    from completa import E

    nand = (carpeta / "camara.nand").resolve()
    maquina = (f"sony-a6000,audiodev=snd0,submicro=on,submicro-frames={E}/data/submicro_frames.bin,"
               f"nand={nand},loader={E}/provision/loader.cpio,preload={E}/data/handoff_80021000.bin@0x80021000,"
               f"lens=ekit")
    if shell:
        maquina += f",shell-socket=127.0.0.1:{shell}"
    return ("-M", maquina)


def comprueba_menu(c: Camara, carpeta: Path) -> dict:
    """Abre el menú por OCR: ¿está la carpeta «CFW» (⇒ la `/usr` que corre es la del 4.28) y qué enseña la fila?.

    Es la prueba de que la NAND sellada arranca el código del paquete, no la foto del 4.25: la carpeta «CFW» y sus filas solo existen en el
    `lib/viewUnified*.so` del paquete. La fila «Focus Bracket» se lee de la pantalla para ver si el ajuste del Backup llegó a la cámara.
    """
    out: dict = {}
    png, texto = c.abre_menu(espera=15)
    out["pantalla"] = png.name
    out["ocr"] = texto[:600]
    out["tiene_cfw"] = "cfw" in C.normaliza(texto)
    if out["tiene_cfw"]:
        carpeta_cfw = c.abre_carpeta("CFW", pestanas=13)   # SA-3: la carpeta está en la página 10 del menú
        out["carpeta"] = {k: carpeta_cfw.get(k) for k in ("ok", "pestana", "renglon", "destino", "vacia")}
        if carpeta_cfw.get("ok") and not carpeta_cfw.get("vacia"):
            aj = c.abre_ajuste("Focus Bracket", menu_abierto=True)
            out["ajuste"] = {k: aj.get(k) for k in ("ok", "renglon", "origen", "destino", "vacia")}
            out["valor"] = aj.get("destino", "")
    c.tecla("m")
    time.sleep(8)
    png = c.captura("02-tras-menu.png")
    out["tras_cerrar"] = c.ocr(png)[:200]
    return out


def main(carpeta: Path, nand: Path, n: int, menu: bool = True) -> dict:
    carpeta, nand = carpeta.resolve(), Path(nand).resolve()   # QEMU abre el monitor con esta ruta
    carpeta.mkdir(parents=True, exist_ok=True)
    res: dict = {"nand": str(nand), "n": n, "paso": PASO_GRUESO, "esperado": {"fb_n": f"{IDX_N[n]:02x}", "fb_paso": f"{IDX_GRUESO:02x}"}}
    puerto = int(os.environ.get("A6000_FB_SHELL") or 0)
    mira_ram = os.environ.get("A6000_FB_RAM", "no") != "no"
    extra = maquina_con_objetivo(carpeta, puerto) if os.environ.get("A6000_FB_OBJETIVO", "ekit") != "no" else ()
    with bloqueo(), Camara(carpeta, sd=True, nand=nand, arranque=170, extra=extra,
                           lente=None if (os.environ.get("A6000_FB_OBJETIVO", "ekit") == "no" or puerto) else "ekit") as c:
        res["listo"] = c.listo()
        res["aviso"] = cierra_aviso(c, carpeta)
        if puerto:
            res["huellas"] = huellas_de_la_camara(carpeta, puerto)
        lector = c.lector_backup()
        res["backup_en_camara"] = {hex(k): (c.backup(k, lector) or b"").hex() for k in (FB_N, FB_PASO)}
        if menu:
            res["menu"] = comprueba_menu(c, carpeta)
        res["celda_antes"] = c.memoria(CELDA, 8).hex()
        if mira_ram:
            res["ram_antes"] = celda_de_la_serie(c)
        antes_n, antes_t = c.capturas(), len(c.tramas_lente(0x1D))
        c.marca("un pulso")
        res["disparo"] = c.dispara_fiable(espera=60, intentos=2)     # un solo pulso, esperando el JPEG de verdad
        fin = time.monotonic() + 150                                 # si la serie va, quedan N−1 tomas por salir
        while time.monotonic() < fin and c.capturas() < antes_n + n:
            time.sleep(5)
        time.sleep(15)                                              # margen para la última codificación JPEG
        res["capturas"] = c.capturas()
        res["capturas_nuevas"] = res["capturas"] - antes_n
        tramas = c.tramas_lente(0x1D)[antes_t:]
        res["tramas_1d"] = len(tramas)
        res["pasos_1d"] = [t.get("paso") for t in tramas]
        res["tramas_1d_datos"] = [t.get("datos") for t in tramas]
        res["celda_despues"] = c.memoria(CELDA, 8).hex()
        if mira_ram:
            res["ram_despues"] = celda_de_la_serie(c)
        res["tramas_todas"] = len(c.tramas_lente())
        res["fotos"] = c.fotos()
        res["asserts"] = [ln for ln in c.dmesg() if re.search(r"assert|panic|Oops|BUG", ln)][:10]
        c.captura("99-final.png")
        res["resumen"] = c.resumen()
    res["PASS"] = (res["backup_en_camara"][hex(FB_N)] == "01" and res["backup_en_camara"][hex(FB_PASO)] == "02"
                   and res["capturas_nuevas"] == n and res["tramas_1d"] == n - 1
                   and set(res["pasos_1d"]) == {PASO_GRUESO} and not res["asserts"])
    (carpeta / "prueba.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))
    return res


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("carpeta", type=Path, default=ROOT / "build/g57-f2")
    ap.add_argument("--nand", type=Path, default=ROOT / "build/g57-f2/escalera.nand")
    ap.add_argument("--n", type=int, default=3)
    ap.add_argument("--sin-menu", action="store_true", help="no abre el menú (la prueba tarda menos)")
    a = ap.parse_args()
    r = main(a.carpeta, a.nand, a.n, menu=not a.sin_menu)
    print(json.dumps(r, indent=1, ensure_ascii=False))
    raise SystemExit(0 if r.get("PASS") else 1)
