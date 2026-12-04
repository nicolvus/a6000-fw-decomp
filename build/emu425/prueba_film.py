#!/usr/bin/env python3
"""SA-0 — prueba automática del CFW 4.28 en la máquina completa: **Film, Fn, disparador, contador y lente**.

Lo que hace, en una sola sesión (dos con `--sin-sd`), y todo comprobado contra el Backup y la SD:

1. arranca la NAND sellada 4.25, espera live view y acepta los diálogos de primera vez;
2. abre el menú y entra en la carpeta **Film** (la busca por OCR para no depender de una posición
   fija), elige **look 2** y luego **look 1** partiendo de **Off**, y en cada paso comprueba que el
   valor del Backup cambia como debe (`0x1070210` fila Kodak y `0x1070216` ACK que vigila av-cam);
3. sale del menú, **hace una foto** y espera el **JPEG en la SD** (contador de capturas: 1, no 0);
4. pulsa **Fn**, comprueba que la pantalla cambia y que la cámara **no se reinicia** (`power-on` del
   log de QEMU y `dmesg` sin asserts) — el fallo del 4.24 era justo ése;
5. con `--lente`, pone **Focus Bracket** en 3 y repite la foto: `av-cam` emite la trama de lente
   `0x1D` (paso de enfoque) en la codificación JPEG y aquí se comprueba que aparece, con su paso s16;
6. deja capturas numeradas, `ocr.txt`, `resultado.json` y `PASS/FAIL` con el motivo.

Uso:

```bash
P=/home/nicolas/Documents/a6000/sony-a6000-electronic-shutter/.venv/bin/python
$P build/emu425/prueba_film.py build/emu/SA0-film --sd
$P build/emu425/prueba_film.py build/emu/SA0-film-sin-sd --sin-sd
```

Sin SD no hay dónde guardar el JPEG (la cámara real tampoco guarda): se comprueba menú, Film en el
Backup y Fn, y el contador debe dar 0. Las líneas de `--lente` necesitan la SD (la trama sale al
codificar la foto).
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(RAIZ / "build/emu425"), str(RAIZ / "scripts"), str(RAIZ / "scripts/emu")]

import camara as C
import harness

# Ids del Backup que se vigilan: los de las filas de Film, el ACK, el grano y los de la build 4.25.
IDS = {
    "film_kodak": C.ID_FILM_KODAK, "film_fuji": C.ID_FILM_FUJI, "film_sim": C.ID_FILM_SIM,
    "film_bn": C.ID_FILM_BN, "film_todas": C.ID_FILM_TODAS, "film_ack": C.ID_FILM_ACK,
    "grano": C.ID_GRANO, "fb_n": C.ID_FB_N, "fb_paso": C.ID_FB_PASO, "nr": C.ID_NR,
}


class Prueba:
    """Una sesión de prueba: bitácora, capturas numeradas y comprobaciones con su motivo."""

    def __init__(self, c: harness.Camara, con_sd: bool) -> None:
        self.c = c
        self.con_sd = con_sd
        self.bitacora: list[dict] = []
        self.res: dict = {"sd": con_sd, "capturas_dir": str(c.carpeta), "comprobaciones": {}}

    # ------------------------------------------------------------------ utilidades

    def paso(self, nombre: str, *teclas: str, pausa: float = 1.6, ocr: bool = True) -> dict:
        """Pulsa las teclas, deja captura `<nn>-<nombre>.png` y (si se pide) su OCR."""
        for t in teclas:
            self.c.tecla(t)
            time.sleep(pausa)
        png = self.c.captura(f"{len(self.bitacora):02d}-{nombre}")
        txt = self.c.ocr(png) if ocr else ""
        e = {"paso": nombre, "teclas": list(teclas), "png": png.name, "ocr": txt}
        self.bitacora.append(e)
        with (self.c.carpeta / "ocr.txt").open("a") as f:
            f.write(f"== {png.name} {' '.join(teclas)}\n{txt}\n")
        print(f"prueba: {png.name} {' '.join(teclas)} -> {txt[:110]}", flush=True)
        return e

    def ids(self) -> dict[str, str]:
        """Valor de todos los ids vigilados (hexa, '' si el id no existe en el Backup)."""
        lect = self.c.lector_backup()
        return {k: (self.c.backup(v, lector=lect) or b"").hex() for k, v in IDS.items()}

    def comprueba(self, nombre: str, ok: bool, detalle: str) -> bool:
        self.res["comprobaciones"][nombre] = {"ok": bool(ok), "detalle": detalle}
        print(f"prueba: [{'OK' if ok else 'FALLO'}] {nombre}: {detalle}", flush=True)
        return bool(ok)

    # ------------------------------------------------------------------ navegación por OCR

    def _menu(self) -> None:
        """Abre el menú y deja el cursor en la barra de pestañas, en la primera (la de cámara).

        Medido en la NAND 4.25: un «up» pone el foco en la barra y cada «left»/«right» cambia de pestaña
        y devuelve el foco a los renglones, así que el par es «left» y luego «up». Siete pares dan la
        vuelta a las seis pestañas y acaban en la primera con el foco en la barra.
        """
        self.paso("menu-abre", "m", pausa=10)
        for _ in range(7):
            self.c.tecla("left")
            time.sleep(0.3)
            self.c.tecla("up")
            time.sleep(0.3)

    def _pagina(self, rotulos: tuple[str, ...], pestanas: int = 6) -> dict | None:
        """Busca la página del menú con un renglón que contenga alguno de `rotulos` (sin abrir nada)."""
        for tab in range(pestanas):
            png = self.c.captura(f"{len(self.bitacora):02d}-pagina-{tab}")
            filas = self._filas_pagina(png)
            self.bitacora.append({"paso": f"pagina-{tab}", "teclas": [], "png": png.name,
                                  "ocr": " | ".join(r["texto"] for r in filas)})
            for i, r in enumerate(filas):
                if any(x in r["texto"].lower() for x in rotulos):
                    return {"tab": tab, "i": i, "texto": r["texto"], "png": png.name,
                            "filas": [x["texto"][:22] for x in filas]}
            self.c.tecla("right")
            time.sleep(1.5)
            self.c.tecla("up")
            time.sleep(0.3)
        return None

    def _abre_pagina(self, rotulos: tuple[str, ...], nombre: str, tope: int = 10) -> dict | None:
        """Baja por la página **que ya está en pantalla** leyendo la fila resaltada y abre la que toca.

        Se guía por el texto resaltado y no por el número de renglón: así funciona igual en una página
        del menú, dentro de una carpeta y en una lista, y no depende de si el cursor entra en la fila 0
        con el primer «down» (que es como se comporta la cámara real, medido en la NAND 4.25).
        """
        for _ in range(9):
            self.c.tecla("up")
            time.sleep(0.2)
        texto = ""
        for _ in range(tope):
            self.c.tecla("down")
            time.sleep(0.5)
            texto, _ = self._resaltado(f"{nombre}-fila")
            if any(x in texto.lower() for x in rotulos):
                return self._tras_ret(nombre, 0)
        self.comprueba(f"fila_{nombre}", False,
                       f"{rotulos} no está en la página; última fila resaltada: «{texto}»")
        return None

    def _abre(self, rotulos: tuple[str, ...], nombre: str) -> dict | None:
        """Busca la pestaña que tiene la fila `rotulos` (sin abrir nada) y la abre con `_abre_pagina`."""
        sitio = self._pagina(rotulos)
        if sitio is None:
            self.comprueba(f"fila_{nombre}", False, f"{rotulos} no aparece en 6 pestañas")
            return None
        return self._abre_pagina(rotulos, nombre)

    def _tras_ret(self, tab: int, i: int) -> dict:
        """Abre la fila y, si la página queda negra, distingue lista vacía de aviso sin texto.

        Medido en la NAND 4.25: «Intro» sobre «Film Simulation» deja el menú con el área de items en
        negro (captura `05-film-abre-2-3.png`). Un «down» y otro «Intro» dicen cuál de los dos casos es:
        si con «down» aparece texto, era una lista que tardaba en pintar; si con «Intro» vuelve la
        página de antes, era un aviso modal sin texto.
        """
        e = self.paso(f"abre-{tab}-{i}", "ret", pausa=6)
        if e["ocr"].strip():
            return e
        self.c.tecla("down")
        time.sleep(3)
        e2 = self.paso(f"abre-{tab}-{i}-down")
        if e2["ocr"].strip():
            self.res["film_pagina_tardia"] = True
            return e2
        e3 = self.paso(f"abre-{tab}-{i}-ret2", "ret", pausa=5)
        if e3["ocr"].strip():
            self.res["film_aviso_sin_texto"] = True
            return e3
        self.res["film_pagina_negra"] = e["png"]
        return e

    def _resaltado(self, nombre: str) -> tuple[str, Path]:
        png = self.c.captura(f"{len(self.bitacora):02d}-{nombre}")
        return C.etiqueta_en(png), png

    def _escoge(self, opcion: str, tope: int = 14) -> tuple[bool, str]:
        """En la lista abierta, baja hasta el renglón resaltado que contiene `opcion` y confirma."""
        for _ in range(16):
            self.c.tecla("up")
            time.sleep(0.15)
        texto = ""
        for _ in range(tope):
            texto, _ = self._resaltado("lista")
            if opcion.lower() in texto.lower():
                self.paso(f"elige-{opcion}", "ret", pausa=5)
                return True, texto
            self.c.tecla("down")
            time.sleep(0.8)
        return False, texto

    def _carpeta(self, rotulos: tuple[str, ...], nombre: str) -> bool:
        """Abre el menú, busca la fila `rotulos` y comprueba que dentro hay algo."""
        self._menu()
        e = self._abre(rotulos, nombre)
        if e is None:
            return False
        dentro = bool(e["ocr"].strip())
        self.comprueba(f"carpeta_{nombre}", dentro, f"{rotulos}: {e['ocr'][:130]}")
        return dentro

    # ------------------------------------------------------------------ etapas

    def arranque(self) -> None:
        self.res["dialogos"] = self.c.listo()
        self.res["backup_inicial"] = self.ids()
        self.paso("live")

    def film(self, looks: tuple[int, ...] = (2, 1)) -> None:
        """Menú → carpeta Film → fila «Kodak» → look 2 y luego look 1, comprobando el Backup en cada paso.

        Cada elección vuelve a abrir la lista de la fila «Kodak» y sube hasta «Off» antes de bajar, así
        no depende de dónde dejó el cursor la vez anterior.
        """
        self.paso("menu", "m", pausa=10)
        if not self._entra_film():
            return
        for look in looks:
            self._elige_look(look)

    def _elige_look(self, look: int) -> None:
        """Elige la opción `look` (0 = Off) de la fila «Kodak» y comprueba el valor en el Backup."""
        for _ in range(6):                     # la fila «Kodak» es la primera de la carpeta
            self.c.tecla("up")
            time.sleep(0.25)
        self.paso("film-kodak", "ret", pausa=5)
        for _ in range(16):                    # al principio de la lista: «Off»
            self.c.tecla("up")
            time.sleep(0.2)
        for _ in range(look):
            self.c.tecla("down")
            time.sleep(0.6)
        e = self.paso(f"film-look{look}", "ret", pausa=4)
        esperado = f"{look:02x}"
        v = self.ids()
        self.comprueba(f"film_look{look}_backup", v["film_kodak"] == esperado,
                       f"0x1070210 = {v['film_kodak']} (esperado {esperado}); pantalla: {e['ocr'][:90]}")
        self.comprueba(f"film_look{look}_ack", v["film_ack"] == esperado,
                       f"0x1070216 ACK = {v['film_ack']} (esperado {esperado})")

    def _filas_pagina(self, png: Path) -> list[dict]:
        """Renglones del área de items del menú (deja fuera la barra de pestañas y la de ayuda)."""
        return [r for r in C.filas_ocr(png) if 55 <= r["y0"] and r["y1"] <= 415]

    def _entra_film(self) -> bool:
        """Va a la barra de pestañas, busca la fila «Film…» leyendo cada página y la abre.

        El menú abre en la última pestaña usada, así que se va a la izquierda antes de buscar. No se
        pulsa «Intro» sobre una fila que no se ha identificado: en la primera corrida, «Intro» sobre una
        fila desconocida abrió la app y cerró el menú (capturas 03…08 de `build/emu/SA0-film`).
        """
        self._menu()
        for tab in range(6):
            png = self.c.captura(f"{len(self.bitacora):02d}-tab-{tab}")
            filas = self._filas_pagina(png)
            self.bitacora.append({"paso": f"tab-{tab}", "teclas": [], "png": png.name,
                                  "ocr": C.texto(png)})
            for i, r in enumerate(filas):
                if "film" not in r["texto"].lower():
                    continue
                self.res["film_fila"] = {"pestana": tab, "indice": i, "rotulo": r["texto"]}
                for _ in range(9):
                    self.c.tecla("up")
                    time.sleep(0.2)
                for _ in range(i + 1):
                    self.c.tecla("down")
                    time.sleep(0.6)
                e = self._tras_ret(tab, i)
                dentro = any(x in e["ocr"].lower() for x in ("kodak", "fujifilm", "ektar"))
                motivo = (f"pestaña {tab}, renglón {i} («{r['texto']}») → {e['ocr'][:110]}")
                if not dentro and not e["ocr"].strip():
                    motivo += (f"; el área de items quedó en negro ({e['png']}), sin renglones ni tras"
                               f" «down» ni tras otro «Intro»")
                self.comprueba("film_carpeta", dentro, motivo)
                if dentro:
                    return True
                self.c.tecla("m")       # cerrar y volver a abrir el menú
                time.sleep(6)
                self.c.tecla("m")
                time.sleep(8)
                return False
            self.comprueba(f"film_pestana_{tab}_vacia", True,
                           f"pestaña {tab}: {[r['texto'][:18] for r in filas][:6]}")
            self.c.tecla("right")           # siguiente pestaña
            time.sleep(1.5)
        self.comprueba("film_carpeta", False, "no se encontró la fila Film en 6 pestañas")
        return False

    def sale_menu(self) -> None:
        self.paso("menu-fuera", "m", pausa=10)

    def foto(self, nombre: str = "foto") -> list[str]:
        """Dispara y comprueba el contador: con SD sube en 1 (JPEG nuevo), sin SD se queda en 0."""
        antes = self.c.capturas()
        if self.con_sd:
            nuevas = self.c.foto(espera=180)
        else:
            self.c.dispara()
            time.sleep(20)
            nuevas = []
        self.paso(nombre, pausa=0.2)
        self.res.setdefault("fotos", []).extend(nuevas)
        if self.con_sd:
            self.comprueba(f"jpeg_{nombre}", len(nuevas) >= 1 and self.c.capturas() == antes + 1,
                           f"{len(nuevas)} JPEG nuevo(s), contador {antes} -> {self.c.capturas()}: {nuevas}")
        else:
            self.comprueba(f"sin_sd_{nombre}", self.c.capturas() == antes,
                           f"sin tarjeta no se guarda nada: contador sigue en {self.c.capturas()}")
        return nuevas

    def fn(self) -> None:
        antes = self.c.qemu_log().count("power-on")
        vista = self.paso("fn-antes")
        e = self.paso("fn", "f", pausa=15)
        cambia = C.cambia(self.c.carpeta / vista["png"], self.c.carpeta / e["png"]) > 0.02
        time.sleep(15)
        reinicios = self.c.qemu_log().count("power-on") - antes
        dm = self.c.dmesg()
        asserts = [ln for ln in dm if "assert" in ln.lower() or "panic" in ln.lower()]
        self.res["fn_asserts"] = asserts[:10]
        self.comprueba("fn_abre", cambia, "la pantalla cambia al pulsar Fn")
        self.comprueba("fn_sin_reinicio", reinicios == 0, f"{reinicios} power-on nuevos en el log")
        self.comprueba("fn_sin_asserts", not asserts, f"{len(asserts)} líneas de assert/panic en dmesg")
        self.paso("fn-cierra", "f", pausa=10)

    def lente(self) -> None:
        """Focus Bracket en 3 con paso y una foto: la trama 0x1D debe salir con el paso del ajuste.

        La navegación es por OCR: la carpeta «CFW» no está siempre en el mismo renglón (en la NAND 4.25
        la pestaña de cámara trae AEL, Silent Shooting, Picture Profile, Film Simulation, CFW, e-Prim…).
        """
        # 0x43541000/0x438C6F68/0x43FB8160 son direcciones VIRTUALES de av-cam: `memoria` lee direcciones
        # FÍSICAS, así que aquí solo se apunta lo que sale.
        self.res["fb_ram"] = {"0x43541000": self.c.memoria(0x43541000, 8).hex(),
                              "0x438C6F68": self.c.memoria(0x438C6F68, 4).hex(),
                              "0x43FB8160": self.c.memoria(0x43FB8160, 8).hex()}
        if not self._carpeta(("cfw",), "cfw"):
            self.comprueba("lente_fb", False, "no se abrió la carpeta CFW")
            return
        if self._abre_pagina(("focus bracket", "horquillado"), "fb") is None:
            self.comprueba("lente_fb", False, "la carpeta CFW no tiene la fila de Focus Bracket")
            return
        ok, texto = self._escoge("3")
        self.comprueba("lente_fb", ok, f"N=3 elegido sobre «{texto}»")
        self.res["backup_fb"] = {k: self.ids()[k] for k in ("fb_n", "fb_paso")}
        self.paso("cfw-fuera", "m", pausa=10)
        self.foto("foto-fb")
        t = self.c.tramas_lente(C.LENTE_CMD_ENFOQUE)
        self.res["tramas_lente"] = t
        self.res["tramas_lente_todas"] = self.c.tramas_lente()
        paso_ok = any(e.get("paso") is not None for e in t)
        self.comprueba("lente_0x1D", bool(t), f"{len(t)} trama(s) de lente 0x1D")
        self.comprueba("lente_paso", paso_ok,
                       "paso s16 leído de la trama: " + ", ".join(str(e.get("paso")) for e in t))

    def ciclo(self) -> None:
        """Apagado normal con la palanca y arranque nuevo: el look elegido tiene que seguir en el Backup."""
        antes = self.ids()
        apagada = self.c.apaga()
        self.c.enciende()
        despues = self.ids()
        self.res["ciclo"] = {"apagada": apagada, "antes": antes, "despues": despues}
        self.comprueba("ciclo_apaga", apagada, "apagado normal con la palanca (sub-micro power off en el log)")
        self.comprueba("ciclo_persiste", antes["film_kodak"] == despues["film_kodak"] != "00",
                       f"0x1070210 antes {antes['film_kodak']} / después {despues['film_kodak']}")

    def cierre(self) -> dict:
        self.res["backup_final"] = self.ids()
        self.res["resumen"] = self.c.resumen()
        self.res["bitacora"] = self.bitacora
        ok = all(v["ok"] for v in self.res["comprobaciones"].values()) and bool(self.res["comprobaciones"])
        self.res["PASS"] = ok
        return self.res


def main(carpeta: Path, con_sd: bool = True, lente: bool = False, fn: bool = True,
         ciclo: bool = False, prepara: bool = False) -> dict:
    """Una sesión: (opcional) parches y compilación del emulador, y después la prueba con la cámara.

    `prepara=True` aplica los parches pendientes y recompila **dentro de la misma plaza**: así la sonda
    de la trama de lente entra en esta corrida sin pedir dos turnos seguidos.
    """
    carpeta.mkdir(parents=True, exist_ok=True)
    with harness.bloqueo():
        if prepara:
            import prepara_emu
            print(f"prueba: emulador preparado {prepara_emu.aplica()}", flush=True)
        with harness.Camara(carpeta, sd=con_sd) as c:
            p = Prueba(c, con_sd)
            try:
                p.arranque()
                p.film()
                p.sale_menu()
                p.foto("foto")
                if fn:
                    p.fn()
                if lente and con_sd:
                    p.lente()
                if ciclo:
                    p.ciclo()
                p.res = p.cierre()
            finally:
                (carpeta / "resultado.json").write_text(json.dumps(p.res, indent=1, ensure_ascii=False))
        print(json.dumps({k: v for k, v in p.res.items() if k != "bitacora"}, indent=1, ensure_ascii=False))
        return p.res


def main_cli(argv: list[str]) -> int:
    import argparse
    ap = argparse.ArgumentParser(description="Prueba de máquina completa: Film, Fn, disparador y lente (CFW 4.28).")
    ap.add_argument("carpeta", type=Path)
    ap.add_argument("--sd", action="store_true", help="con tarjeta SD (por defecto también; explícito para el guion)")
    ap.add_argument("--sin-sd", action="store_true", help="sin tarjeta: menú, Film y Fn; sin JPEG")
    ap.add_argument("--lente", action="store_true", help="Focus Bracket 3 + foto para ver la trama 0x1D")
    ap.add_argument("--sin-fn", action="store_true", help="no pulsar Fn")
    ap.add_argument("--ciclo", action="store_true", help="apagar y encender al final para ver que persiste")
    ap.add_argument("--prepara", action="store_true",
                    help="aplica los parches pendientes y recompila el emulador en la misma plaza")
    a = ap.parse_args(argv)
    res = main(a.carpeta, con_sd=not a.sin_sd, lente=a.lente, fn=not a.sin_fn, ciclo=a.ciclo,
               prepara=a.prepara)
    return 0 if res.get("PASS") else 1


if __name__ == "__main__":
    raise SystemExit(main_cli(sys.argv[1:]))
