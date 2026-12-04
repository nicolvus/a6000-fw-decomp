"""F1 — Film y PP en el arnés: elegir un look y después intentar cambiarlo (el bloqueo), y PP.

Secuencia: (1) quitar el reloj/área de la NAND sin pila; (2) menú Fn → lista de Film → elegir un look;
(3) volver a la lista e intentar Off → captura + OCR (busca el modal) + Backup; (4) intentar la opción 2;
(5) PP en la ranura siguiente del Fn; (6) Fn varias veces sin reinicios.

Uso: prueba_film_pp.py CARPETA_ABSOLUTA --nand RUTA [--sd]   (un QEMU, dentro de `with bloqueo()`)
"""
import json
import sys
import time
from pathlib import Path

sys.path[:0] = ["build/emu425", "scripts", "scripts/emu", "scripts/lut", "scripts/gui"]
from harness import Camara, bloqueo  # noqa: E402
import cfw_ajustes as cfw  # noqa: E402
import film_userland as FU  # noqa: E402

DIALOGO = ("Ajustar area", "Configuraci", "Nueva York", "Bogot", "verano", "01-01-2014", "Seleccionar")
MODAL = ("desactivada", "deshabilitada", "no se puede", "no disponible", "No se puede")
IDS = (cfw.ID_LIBRES[0], cfw.ID_LIBRES[9], FU.ACK_ID, FU.ID_GRANO, 0x1070107)


def snip(t: str, n: int = 160) -> str:
    return " ".join(t.split())[:n]


def main(carpeta: Path, nand: Path, sd: bool) -> None:
    log, res = [], {"nand": str(nand), "pasos": []}
    with bloqueo():
        with Camara(carpeta, sd=sd, nand=nand) as c:
            def paso(nombre, *teclas, pausa=2.2):
                for t in teclas:
                    c.tecla(t)
                    time.sleep(pausa)
                png = c.captura(nombre)
                txt = c.ocr(png)
                linea = f"{nombre:>24} [{' '.join(teclas) or '-':>12}] {snip(txt)}"
                log.append(linea)
                print(linea, flush=True)
                res["pasos"].append({"paso": nombre, "teclas": list(teclas), "texto": snip(txt, 500),
                                     "modal": any(m in txt for m in MODAL)})
                return txt

            def bk():
                lec = c.lector_backup()
                return {hex(i): (c.backup(i, lector=lec) or b"").hex() for i in IDS}

            # 1. arranque
            for k in range(20):
                txt = paso("00-arranque.png")
                if not any(s in txt for s in DIALOGO):
                    break
                c.tecla("ret" if k % 2 else "down")
                time.sleep(2)
                c.tecla("ret")
                time.sleep(6)
            res["dialogos"] = k
            res["backup_inicial"] = bk()
            paso("01-live.png")

            # 2. menú Fn y lista de Film
            res["fn"] = snip(paso("10-fn.png", "f", pausa=8), 400)
            res["lista"] = snip(paso("11-lista.png", "ret", pausa=5), 400)
            res["backup_lista"] = bk()

            # 3. elegir un look (2 pulsaciones a la derecha = segunda opción de la franja) y aceptar
            paso("20-look-der1.png", "right", pausa=1.5)
            paso("21-look-der2.png", "right", pausa=1.5)
            res["look_ret"] = snip(paso("22-look-ret.png", "ret", pausa=5), 400)
            res["backup_con_look"] = bk()
            res["modal_al_elegir_look"] = any(m in res["look_ret"] for m in MODAL)

            # 4. con el look puesto, volver a la lista e intentar Off
            res["fn2"] = snip(paso("30-fn2.png", "f", pausa=8), 300)
            res["lista2"] = snip(paso("31-lista2.png", "ret", pausa=5), 400)
            res["backup_lista2"] = bk()
            paso("32-off-izq1.png", "left", pausa=1.5)
            paso("33-off-izq2.png", "left", pausa=1.5)
            off = paso("34-off-ret.png", "ret", pausa=5)
            res["off_texto"] = snip(off, 400)
            res["backup_off"] = bk()
            res["modal_off"] = any(m in off for m in MODAL)
            paso("35-off-aceptar.png", "ret", pausa=4)     # cerrar el modal si lo hay
            res["backup_off2"] = bk()

            # 5. intentar la opción 2
            res["fn3"] = snip(paso("40-fn3.png", "f", pausa=8), 300)
            res["lista3"] = snip(paso("41-lista3.png", "ret", pausa=5), 400)
            paso("42-op2-der1.png", "right", pausa=1.5)
            paso("43-op2-der2.png", "right", pausa=1.5)
            op2 = paso("44-op2-ret.png", "ret", pausa=5)
            res["op2_texto"] = snip(op2, 400)
            res["backup_op2"] = bk()
            res["modal_op2"] = any(m in op2 for m in MODAL)
            paso("45-op2-aceptar.png", "ret", pausa=4)

            # 6. PP (ranura siguiente del menú Fn)
            paso("50-fn4.png", "f", pausa=8)
            paso("51-fn-der.png", "right", pausa=2)
            res["pp_lista"] = snip(paso("52-pp-lista.png", "ret", pausa=5), 400)
            paso("53-pp-baja.png", "down", pausa=2)
            pp = paso("54-pp-ret.png", "ret", pausa=5)
            res["pp_texto"] = snip(pp, 400)
            res["backup_pp"] = bk()
            res["modal_pp"] = any(m in pp for m in MODAL)

            # 7. Fn varias veces y estado final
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
    (carpeta / "prueba.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))
    (carpeta / "traza.txt").write_text("\n".join(log))
    claves = ("dialogos", "backup_inicial", "backup_lista", "backup_con_look", "modal_al_elegir_look",
              "backup_off", "modal_off", "backup_op2", "modal_op2", "backup_pp", "modal_pp",
              "power_on_tras_fn", "asserts", "backup_final")
    print(json.dumps({k: res.get(k) for k in claves}, indent=1, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    args = sys.argv[1:]
    main(Path(args[0]), Path(args[args.index("--nand") + 1]), "--sd" in args)
