"""F1 — recorrido de Film y PP en el arnés: Off → 2 → 1 y PP1 → PP2 → PP1, con el valor del Backup.

Cierra a mano el aviso de área/fecha («abajo» + «Intro»), entra por el MENÚ (pestaña 2, 2.º renglón = carpeta
«Film Simulation», que `add_menu_entry` inserta antes del ancla «AEL con obturador»), recorre la fila «Kodak»
y luego Picture Profile. Deja capturas, OCR y los valores del Backup por paso.

Uso: recorrido.py CARPETA --nand RUTA [--sd] [--solo-film]
Un QEMU, dentro de `with bloqueo()`.
"""
import json
import os
import sys
import time
from pathlib import Path

sys.path[:0] = ["build/emu425", "scripts", "scripts/emu", "scripts/lut", "scripts/gui"]
from harness import Camara, bloqueo  # noqa: E402
import cfw_ajustes as cfw  # noqa: E402
import film_userland as FU  # noqa: E402

AVISO = ("Ajustar area", "Configuraci", "Nueva York", "Bogot", "verano", "01-01-2014", "fecha/hora")
MODAL = ("desactivada", "desactivado", "deshabilitad", "no se puede", "no disponible")
ID_KODAK, ID_ACK, ID_PP = cfw.ID_LIBRES[0], FU.ACK_ID, 0x107031C
ID_NR, ID_TODAS = 0x1070107, cfw.ID_LIBRES[9]
IDS = (ID_KODAK, ID_ACK, ID_PP, ID_NR, ID_TODAS)


def snip(t, n=200):
    return " ".join(t.split())[:n]


def main(carpeta: Path, nand: Path, sd: bool, solo_film: bool) -> None:
    res, log = {"nand": str(nand), "sd": sd, "pasos": []}, []
    with bloqueo():
        with Camara(carpeta, sd=sd, nand=nand, arranque=float(os.environ.get("A6000_ARRANQUE", "200"))) as c:
            t0 = time.monotonic()

            def paso(nombre, *teclas, pausa=2.4):
                for t in teclas:
                    c.tecla(t)
                    time.sleep(pausa)
                txt = c.ocr(c.captura(nombre))
                linea = f"{nombre:>24} [{' '.join(teclas) or '-':>10}] {snip(txt)}"
                log.append(linea)
                print(linea, flush=True)
                res["pasos"].append({"paso": nombre, "teclas": list(teclas), "texto": snip(txt, 600),
                                     "modal": any(m in txt.lower() for m in MODAL)})
                return txt

            def bk():
                try:
                    lec = c.lector_backup()
                    return {hex(i): (c.backup(i, lector=lec) or b"").hex() for i in IDS}
                except Exception as e:  # noqa: BLE001
                    return {"error": str(e)[:60]}

            # 0-1. arranque y avisos: `Camara.listo()` de SA-0 los cierra por OCR (el de área/fecha no
            # tiene botón naranja y dejaba la cámara DENTRO de «Ajuste fecha/hora»).
            res["avisos"] = c.listo()
            res["espera_s"] = round(time.monotonic() - t0, 1)
            paso("03-live.png")
            res["backup_inicial"] = bk()

            # 2. menú → pestaña con «Film» → 2.º renglón → carpeta
            paso("10-menu.png", "m", pausa=7)
            paso("11-pestanas.png", "up", pausa=2)
            for t in range(6):
                txt = paso(f"12-tab{t}.png")
                if "Film" in txt:
                    break
                txt = paso(f"12-tab{t}-der.png", "right", pausa=3)
                if "Film" in txt:
                    break
            res["tab"] = t
            paso("13-renglon1.png", "down", pausa=1.5)
            carpeta_txt = paso("14-renglon2.png", "down", pausa=1.5)
            res["carpeta_texto"] = snip(carpeta_txt, 400)
            dentro = paso("15-carpeta.png", "ret", pausa=4)
            res["dentro_texto"] = snip(dentro, 400)
            fila = paso("16-fila-kodak.png", "ret", pausa=4)
            res["lista_texto"] = snip(fila, 400)
            res["backup_lista"] = bk()

            # 3. Off → 2 → 1 (cada vuelta: abrir lista, mover, aceptar)
            def cambia(nombre: str, *teclas) -> dict:
                for t in teclas:
                    paso(f"{nombre}-{t}.png", t, pausa=1.4)
                txt = paso(f"{nombre}-ok.png", "ret", pausa=4)
                d = {"backup": bk(), "texto": snip(txt, 400), "modal": any(m in txt.lower() for m in MODAL)}
                print(f"   -> {nombre}: {d['backup']} modal={d['modal']}", flush=True)
                return d

            paso("20-a-off-izq1.png", "left", pausa=1.4)
            paso("21-a-off-izq2.png", "left", pausa=1.4)
            res["off"] = cambia("30-off")
            res["reabre1"] = snip(paso("31-reabre.png", "ret", pausa=3), 200)
            res["op2"] = cambia("40-op2", "right", "right")
            res["reabre2"] = snip(paso("41-reabre.png", "ret", pausa=3), 200)
            res["op1"] = cambia("50-op1", "right")
            res["backup_final_film"] = bk()
            paso("59-menu-fuera.png", "m", pausa=4)

            if not solo_film:
                # 4. PP: buscar la carpeta de Picture Profile en los primeros renglones de la pestaña 1
                paso("60-menu.png", "m", pausa=6)
                paso("61-pestanas.png", "up", pausa=2)
                for k in range(6):
                    paso("62-tab1.png", "left", pausa=2)
                paso("63-fila1.png", "down", pausa=1.5)
                encontrado = False
                for fila_i in range(4):
                    txt = paso(f"70-fila{fila_i}.png", "down", pausa=1.5)
                    if "Picture" in txt or "Gamma" in txt:
                        encontrado = True
                        break
                    t2 = paso(f"71-abre{fila_i}.png", "ret", pausa=3)
                    if "Gamma" in t2 or "Black" in t2 or "Satura" in t2:
                        encontrado = True
                        break
                    paso(f"72-vuelve{fila_i}.png", "ret", pausa=2)
                res["pp_encontrado"] = encontrado
                res["backup_pp_antes"] = bk()
                res["pp2"] = cambia("80-pp2", "down")
                res["pp1"] = cambia("81-pp1", "up")
                res["backup_pp_despues"] = bk()

            # 5. Fn varias veces y estado
            n0 = c.qemu_log().count("power-on")
            for _ in range(4):
                c.tecla("f")
                time.sleep(4)
                c.tecla("f")
                time.sleep(3)
            paso("90-tras-fn.png")
            res["power_on_tras_fn"] = c.qemu_log().count("power-on") - n0
            res["asserts"] = [ln for ln in c.dmesg() if "assert" in ln or "panic" in ln][:6]
            res["backup_final"] = bk()
            res["resumen"] = c.resumen()
    (carpeta / "recorrido.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))
    (carpeta / "recorrido-traza.txt").write_text("\n".join(log))
    claves = ("avisos", "tab", "backup_inicial", "backup_lista", "off", "op2", "op1",
              "pp_encontrado", "pp2", "pp1", "power_on_tras_fn", "asserts", "backup_final")
    print(json.dumps({k: res.get(k) for k in claves}, indent=1, ensure_ascii=False)[:3000], flush=True)


if __name__ == "__main__":
    a = sys.argv[1:]
    main(Path(a[0]), Path(a[a.index("--nand") + 1]), "--sd" in a, "--solo-film" in a)
