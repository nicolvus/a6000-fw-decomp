"""F1 — Film y PP en el arnés, en UNA sesión: primero el 4.25 sellado (el bloqueo) y después el 4.28 con el
arreglo (Film Off → 2 → 1 y PP cambia). Deja por fase capturas, OCR, valores del Backup y un JSON.

Uso: prueba_f1.py CARPETA --nand-antes RUTA --nand-despues RUTA [--sd]
Un solo QEMU a la vez; toda la sesión va dentro de `with bloqueo()`.
"""
import json
import sys
import time
from pathlib import Path

sys.path[:0] = ["build/emu425", "scripts", "scripts/emu", "scripts/lut", "scripts/gui"]
from harness import Camara, bloqueo  # noqa: E402
import camara as C  # noqa: E402
import cfw_ajustes as cfw  # noqa: E402
import film_userland as FU  # noqa: E402

DIALOGO = ("Ajustar area", "Configuraci", "Nueva York", "Bogot", "verano", "01-01-2014", "Seleccionar")
MODAL = ("desactivada", "deshabilitado", "desactivado", "no se puede", "no disponible")
IDS = (cfw.ID_LIBRES[0], cfw.ID_LIBRES[9], FU.ACK_ID, FU.ID_GRANO, 0x1070107)


def snip(t: str, n: int = 170) -> str:
    return " ".join(t.split())[:n]


def fase(carpeta: Path, nand: Path, sd: bool, etiqueta: str) -> dict:
    res, log = {"nand": str(nand), "pasos": []}, []
    with Camara(carpeta, sd=sd, nand=nand, arranque=60) as c:
        t0 = time.monotonic()

        def paso(nombre, *teclas, pausa=2.2):
            for t in teclas:
                c.tecla(t)
                time.sleep(pausa)
            png = c.captura(nombre)
            txt = c.ocr(png)
            linea = f"{etiqueta} {nombre:>22} [{' '.join(teclas) or '-':>10}] {snip(txt)}"
            log.append(linea)
            print(linea, flush=True)
            res["pasos"].append({"paso": nombre, "teclas": list(teclas), "texto": snip(txt, 500),
                                 "modal": any(m in txt.lower() for m in MODAL)})
            return txt

        def bk():
            try:
                lec = c.lector_backup()
                return {hex(i): (c.backup(i, lector=lec) or b"").hex() for i in IDS}
            except Exception as e:  # noqa: BLE001
                return {"error": str(e)[:80]}

        # 0. esperar a que el userland esté arriba (cabecera BK4 del Backup en RAM)
        for k in range(60):
            if "error" not in bk():
                break
            time.sleep(10)
        res["espera_userland_s"] = round(time.monotonic() - t0, 1)

        # 1. quitar el reloj/área de la NAND sin pila
        for k in range(20):
            txt = paso("00-arranque.png")
            if txt.strip() and not any(s in txt for s in DIALOGO):
                break
            c.tecla("ret" if k % 2 else "down")
            time.sleep(2)
            c.tecla("ret")
            time.sleep(6)
        res["dialogos"] = k
        res["backup_inicial"] = bk()
        paso("01-live.png")

        # 2. menú Fn → lista de Film
        res["fn"] = snip(paso("10-fn.png", "f", pausa=8), 400)
        res["lista_off"] = snip(paso("11-lista.png", "ret", pausa=5), 400)
        res["backup_lista_off"] = bk()

        # 3. elegir un look: 2 a la derecha y aceptar
        paso("20-look-der1.png", "right", pausa=1.5)
        paso("21-look-der2.png", "right", pausa=1.5)
        res["look_ret"] = snip(paso("22-look-ret.png", "ret", pausa=5), 400)
        res["backup_con_look"] = bk()
        res["modal_al_elegir_look"] = any(m in res["look_ret"].lower() for m in MODAL)
        (carpeta / f"{etiqueta}-parcial.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))

        # 4. con el look puesto: volver a la lista e intentar Off
        res["fn2"] = snip(paso("30-fn2.png", "f", pausa=8), 300)
        res["lista_con_look"] = snip(paso("31-lista2.png", "ret", pausa=5), 400)
        paso("32-off-izq1.png", "left", pausa=1.5)
        off = paso("33-off-ret.png", "ret", pausa=5)
        res["off_texto"] = snip(off, 400)
        res["backup_off"] = bk()
        res["modal_off"] = any(m in off.lower() for m in MODAL)
        paso("34-off-aceptar.png", "ret", pausa=4)
        res["backup_off2"] = bk()

        # 5. intentar la opción 2 (dos a la derecha de Off)
        res["fn3"] = snip(paso("40-fn3.png", "f", pausa=8), 300)
        res["lista3"] = snip(paso("41-lista3.png", "ret", pausa=5), 400)
        paso("42-op2-der1.png", "right", pausa=1.5)
        op2 = paso("43-op2-ret.png", "ret", pausa=5)
        res["op2_texto"] = snip(op2, 400)
        res["backup_op2"] = bk()
        res["modal_op2"] = any(m in op2.lower() for m in MODAL)
        paso("44-op2-aceptar.png", "ret", pausa=4)

        # 6. PP: ranura siguiente del Fn
        paso("50-fn4.png", "f", pausa=8)
        paso("51-fn-der.png", "right", pausa=2)
        res["pp_lista"] = snip(paso("52-pp-ret.png", "ret", pausa=5), 400)
        paso("53-pp-baja.png", "down", pausa=2)
        pp = paso("54-pp-ok.png", "ret", pausa=5)
        res["pp_texto"] = snip(pp, 400)
        res["backup_pp"] = bk()
        res["modal_pp"] = any(m in pp.lower() for m in MODAL)

        # 7. Fn cuatro veces: sin reinicios ni asserts
        n0 = c.qemu_log().count("power-on")
        for _ in range(4):
            c.tecla("f")
            time.sleep(4)
            c.tecla("f")
            time.sleep(3)
        paso("60-tras-fn.png")
        res["power_on_tras_fn"] = c.qemu_log().count("power-on") - n0
        res["asserts"] = [ln for ln in c.dmesg() if "assert" in ln or "panic" in ln or "wdt" in ln][:6]
        res["backup_final"] = bk()
        res["resumen"] = c.resumen()
        res["log"] = log
    (carpeta / f"{etiqueta}.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))
    (carpeta / f"{etiqueta}-traza.txt").write_text("\n".join(log))
    print(f"== {etiqueta}: modal_off={res.get('modal_off')} modal_op2={res.get('modal_op2')} "
          f"backup_con_look={res.get('backup_con_look')} backup_off={res.get('backup_off')} "
          f"backup_op2={res.get('backup_op2')} modal_pp={res.get('modal_pp')}", flush=True)
    return res


if __name__ == "__main__":
    a = sys.argv[1:]
    base = Path(a[0])
    antes, despues = Path(a[a.index("--nand-antes") + 1]), Path(a[a.index("--nand-despues") + 1])
    with bloqueo():
        fase(base / "antes", antes, "--sd" in a, "antes")
        fase(base / "despues", despues, "--sd" in a, "despues")
