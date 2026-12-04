"""F1 — recorrido de cierre de Film y PP en el arnés (segunda generación, 03-12-2026 noche).

Qué arregla respecto de `recorrido.py` (que no sirvió) y de la primera versión de este:

* **El arranque.** El aviso de primera vez («Set Area/Date/Time», «Configuración área») se contesta con
  **«m»** (MENU = Cancelar/retorno; medido en `build/emu/dlg-aviso-fecha-2244.png`, barra inferior
  «4 Seleccionar $H. @ Intro E@Cancelar»). Con «abajo»+«Intro» la cámara **entra** en «Ajuste
  fecha/hora», una página que **no tiene «Cancelar»** y donde «abajo» mueve la hora: es la trampa que dejó
  las sesiones anteriores mirando esa pantalla 11 minutos. Se sale con «m».
* **La ruta del menú**, medida por SA-3 (`reports/iconos-f4-sustitucion-en-sitio-20261203.md` §5.2): el
  menú abre en la página 0 y **`right` recorre las páginas**; la **10** trae «Picture Profile | Film
  Simulation | CFW», y un renglón se abre con `up`×20 + `down`×n + «Intro». No se usa
  `Camara.abre_carpeta`: su barrido «right»+«up» oscila entre dos páginas (medido en
  `build/emu/SA1-r2-antes/nav-simulation-t*p0.png`, páginas 0 y 1 alternas), y su nombre de captura lleva
  espacios si la etiqueta los lleva («Film Simulation»), lo que rompe `screendump`.
* **La lista de valores** no se recorre a ciegas: se mueve y se **comprueba con el Backup**, que es lo
  que cambia de verdad, y si un eje no mueve el valor se prueba el otro (vertical para las carpetas del
  menú, franja horizontal para el selector).

Recorrido (con el Backup leído después de cada paso):

 1. Film: «Film Simulation» → «Kodak» → Ektar 100 ⇒ `0x1070210` = 02.
 2. Intento de **Off** con el look activo ⇒ antes (sin el arreglo) sale el modal y el Backup NO se mueve;
    con el arreglo baja a 00.
 3. Intento de opción 1 (Ektachrome) ⇒ antes: modal, sigue en 02 · con el arreglo: 01.
 4. Off definitivo (sin look, que es como PP deja de estar en gris por diseño).
 5. Picture Profile: PP2 (`0x107031c` = 01) y PP1 (00).
 6. High ISO NR intacto (`0x1070107`) y Fn ×4 sin reinicio (`power-on`) ni asserts.

Uso: `recorrido2.py CARPETA --nand RUTA [--sd] [--solo-film]`
Un QEMU, dentro de `with bloqueo()`.
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(RAIZ / "build/emu425"), str(RAIZ / "scripts"), str(RAIZ / "scripts/emu"),
                str(RAIZ / "scripts/lut"), str(RAIZ / "scripts/gui")]
import camara as C
import cfw_ajustes as cfw
import completa as K
import film_userland as FU
from harness import Camara, bloqueo

IDS = {
    "film_kodak": cfw.ID_LIBRES[0],      # 0x1070210  fila «Kodak» (look activo)
    "film_fuji": cfw.ID_LIBRES[1],       # 0x1070211  fila «Fujifilm»
    "film_sim": cfw.ID_LIBRES[2],        # 0x107020C  fila «Fujifilm Sim»
    "film_bn": cfw.ID_LIBRES[3],         # 0x107020D  fila «B/N»
    "film_ack": FU.ACK_ID,               # 0x1070218  ACK del registro de looks
    "pp_sel": 0x107031C,                 # 00 = PP1, 01 = PP2 (G109, medido)
    "nr": 0x1070107,                     # High ISO NR de Sony
    "grano": FU.ID_GRANO,                # 0x107021A  fila «Grano»
}
#: Palabras del aviso «Función desactivada actualmente» / «This function is currently disabled».
MODAL = ("desactivada", "desactivado", "deshabilitad", "no se puede", "no disponible", "no ajustable",
         "disabled", "not available", "cannot")
#: Opciones que solo se ven con la lista de valores ABIERTA (la carpeta, en cambio, trae Kodak/Fujifilm).
OPCIONES = ("ektar", "ektachrome", "gold", "portra", "pp1", "pp2", "gamma", "black level")


class Rec:
    """La sesión + la bitácora: cada paso deja captura, OCR, fila resaltada y valor del Backup."""

    def __init__(self, c: Camara) -> None:
        self.c = c
        self.n = 0
        self.lineas: list[str] = []
        self.pasos: list[dict] = []

    def nota(self, linea: str) -> None:
        print(linea, flush=True)
        self.lineas.append(linea)

    def foto(self, nombre: str) -> tuple[Path, str]:
        """Captura numerada + OCR."""
        self.n += 1
        png = self.c.captura(f"{self.n:02d}-{nombre}.png")
        return png, C.texto(png)

    def paso(self, nombre: str, *teclas: str, pausa: float = 1.3, espera: float = 2.5) -> str:
        for t in teclas:
            self.c.tecla(t)
            time.sleep(pausa)
        time.sleep(espera)
        png, txt = self.foto(nombre)
        fila = self.c.resaltado(f"{self.n:02d}-{nombre}-fila.png")
        self.nota(f"{self.n:>3} {nombre:<26} [{' '.join(teclas) or '-':>11}] "
                  f"«{' '.join(txt.split())[:120]}» · fila «{fila[:35]}»")
        self.pasos.append({"paso": nombre, "png": png.name, "teclas": list(teclas),
                           "texto": " ".join(txt.split())[:600], "resaltado": fila[:120],
                           "modal": es_modal(txt)})
        return txt

    def bk(self) -> dict:
        """Valores del Backup de todos los ids que mira la prueba (1 B cada uno, en hexa)."""
        try:
            lec = self.c.lector_backup()
            return {k: (self.c.backup(i, lector=lec) or b"").hex() for k, i in IDS.items()}
        except Exception as e:  # noqa: BLE001
            return {"error": str(e)[:80]}

    def valor(self, clave: str) -> int | None:
        v = self.bk().get(clave)
        return int(v, 16) if v and len(v) <= 2 else None


def es_modal(txt: str) -> bool:
    n = C.normaliza(txt)
    return any(m in n for m in MODAL)


def arranque(rec: Rec, tope: float = 1500) -> dict:
    """Deja la cámara en la vista en vivo.

    Los avisos de primera vez se contestan con «m» (MENU = Cancelar, medida la barra inferior del aviso
    en `build/emu/dlg-aviso-fecha-2244.png`); si un aviso sigue en pantalla se prueba «abajo»+«Intro» y
    «Intro». La página «Ajuste fecha/hora» también se sale con «m».
    """
    c = rec.c
    opciones = {
        "pagina_fecha": (("m",),),
        "config_area": (("m",), ("down", "ret"), ("ret",)),
        "dialogo": (("m",), ("down", "ret"), ("ret",), ("up", "ret")),
    }
    cuenta: dict[str, int] = {}
    t0 = time.monotonic()
    libres = salidas = 0
    vistos: list[str] = []
    while time.monotonic() - t0 < tope:
        png = c.captura("00-arranque.png")
        txt = C.texto(png)
        n = C.normaliza(txt)
        if K.negra(png):
            libres = 0
            if time.monotonic() - c.t0 > c.arranque:
                c.sesion.hmp("system_wakeup")
            time.sleep(5)
            continue
        if re.search(r"ajuste\s*fecha|horario verano|formato de fecha|area\s*/?\s*date", n):
            clase = "pagina_fecha"
        elif re.search(r"configuracion\s*area|nueva\.?york|chicago|bogota|area\s*setting", n):
            clase = "config_area"
        elif K.dialogo(png) or C.aviso_fecha(txt) or re.search(r"set\s*area|area/date", n):
            clase = "dialogo"
        else:
            clase = ""
        if clase:
            i = cuenta.get(clase, 0)
            cuenta[clase] = i + 1
            teclas = opciones[clase][min(i, len(opciones[clase]) - 1)]
            vistos.append(" ".join(txt.split())[:300])
            salidas += clase == "pagina_fecha"
            rec.nota(f"arranque: {clase} #{i + 1} «{' '.join(txt.split())[:90]}» → {'+'.join(teclas)}")
            for k in teclas:
                c.tecla(k)
                time.sleep(1.4)
            time.sleep(6)
            libres = 0
            continue
        libres += 1
        if libres >= 3:
            break
        time.sleep(5)
    png, txt = rec.foto("live")
    segundos = round(time.monotonic() - t0, 1)
    rec.nota(f"arranque: live view a los {segundos} s · «{' '.join(txt.split())[:110]}»")
    return {"vistos": vistos, "salidas_fecha": salidas, "libres": libres, "segundos": segundos,
            "pantalla": " ".join(txt.split())[:300], "png": png.name}


def abre_fila(rec: Rec, rotulo: str, *, indice: int, ya_en_menu: bool = False, paginas: int = 30,
              espera: float = 6) -> dict:
    """Menú: busca la página que trae `rotulo` (con `right`), sube al primer renglón y lo abre.

    Ruta medida por SA-3 (§5.2 de su informe): «MENU abre en la página 0 de Shooting y `right` recorre las
    páginas; la 10 trae Picture Profile | Film Simulation | CFW; para abrir un renglón, up×20 + down×n +
    ret». `ya_en_menu` evita el «m» cuando ya estamos dentro (p. ej. al salir de la carpeta de Film).
    """
    c = rec.c
    if not ya_en_menu:
        c.tecla("m")
        time.sleep(8)
        rec.nota("menú: abierto con «m»")
    pagina, filas = None, []
    for k in range(paginas):
        png, txt = rec.foto(f"pag{k}")
        filas = C.filas_ocr(png)
        if any(rotulo in C.normaliza(f["texto"]) for f in filas):
            pagina, texto = k, " ".join(txt.split())
            rec.nota(f"menú: «{rotulo}» en la página {k} · «{texto[:150]}»")
            break
        rec.nota(f"menú: página {k} sin «{rotulo}» · «{' '.join(txt.split())[:90]}»")
        c.tecla("right")
        time.sleep(1.5)
    if pagina is None:
        return {"ok": False, "motivo": f"«{rotulo}» no está en {paginas} páginas"}
    # `indice` = renglón contado desde arriba en esa página (1 = primero; medido en
    # `build/emu/SA1-r2-antes2/recorrido2.log`: 2 «down» desde el tope dejan el cursor en «Picture
    # Profile», así que cada «down» baja un renglón y hacen falta `indice` pulsaciones). Página 10:
    # 1 Silent Shooting · 2 Picture Profile · 3 Film Simulation · 4 CFW. No se busca por «fila
    # resaltada»: `fila_resaltada` engancha la insignia del número de página («1234506», medido en
    # build/emu/SA1-r2-antes/recorrido2.json) y la fila nunca coincide.
    for _ in range(20):
        c.tecla("up")
        time.sleep(0.3)
    for _ in range(max(indice, 0)):
        c.tecla("down")
        time.sleep(0.8)
    fila = rec.c.resaltado(f"renglon-{rotulo}")
    txt = rec.paso(f"abre-{rotulo}", "ret", espera=espera)
    destino = " ".join(txt.split())
    ok = any(w in C.normaliza(destino) for w in ("kodak", "fujifilm", "grano", "gamma"))
    return {"ok": ok, "pagina": pagina, "indice": indice, "resaltado": fila[:60],
            "destino": destino[:400]}


def abre_lista(rec: Rec, nombre: str) -> bool:
    """Abre la lista de valores del renglón resaltado (cierra antes cualquier modal) y dice si abrió."""
    _, txt = rec.foto(f"antes-lista-{nombre}")
    if es_modal(txt):
        rec.nota("lista: había un modal en pantalla → lo cierro con «m»")
        rec.paso(f"cierra-modal-{nombre}", "m", espera=2.5)
    txt = rec.paso(f"abre-lista-{nombre}", "ret", espera=3.5)
    abierta = any(w in C.normaliza(txt) for w in OPCIONES)
    rec.nota(f"lista «{nombre}»: {'abierta' if abierta else 'NO se abrió'} · "
             f"«{' '.join(txt.split())[:110]}»")
    return abierta


def elige(rec: Rec, objetivo: str, *, clave: str, meta: int, pasos: int = 40) -> dict:
    """Lleva el valor de `clave` a `meta` dentro de la lista abierta y lo comprueba con el Backup.

    El eje no se adivina: en las carpetas del menú la lista baja con «down» y en el selector (franja) se
    mueve con «right». Se cuentan los pasos con el valor actual del Backup, se acepta con «Intro» y se
    comprueba el resultado; si no llegó, se reabre la lista y se prueba el otro eje.
    """
    c = rec.c
    for eje in ("down", "right"):
        actual = rec.valor(clave)
        if actual is None:
            return {"ok": False, "motivo": "sin valor de Backup"}
        delta = meta - actual
        if delta == 0:
            rec.paso(f"cierra-{objetivo}", "m", espera=2.5)
            return {"ok": True, "eje": "ya estaba", "backup": rec.bk(),
                    "texto": f"«{clave}» ya valía {meta}"}
        tecla = eje if delta > 0 else ("up" if eje == "down" else "left")
        rec.nota(f"lista: «{clave}»={actual:#04x} → {meta:#04x} con «{tecla}»×{abs(delta)}")
        for _ in range(min(abs(delta), pasos)):
            c.tecla(tecla)
            time.sleep(0.7)
        txt = rec.paso(f"acepta-{objetivo}-{eje}", "ret", espera=4)
        bk = rec.bk()
        d = {"eje": eje, "resaltado": c.resaltado(f"acepta-{objetivo}")[:60],
             "texto": " ".join(txt.split())[:300], "modal": es_modal(txt), "backup": bk}
        if es_modal(txt):
            rec.nota(f"lista: MODAL al aceptar «{objetivo}» con «{eje}» · {compacto(bk)}")
            return {**d, "ok": False}
        if rec.valor(clave) == meta:
            rec.nota(f"lista: «{objetivo}» aceptado con «{eje}» · {compacto(bk)}")
            return {**d, "ok": True}
        rec.nota(f"lista: aceptado con «{eje}» pero «{clave}»={rec.valor(clave)} · {compacto(bk)}")
        if not abre_lista(rec, clave):
            return {**d, "ok": False, "motivo": "no se reabrió la lista para probar el otro eje"}
    return {**d, "ok": False}


def compacto(bk: dict) -> str:
    claves = ("film_kodak", "film_ack", "pp_sel", "nr")
    return " ".join(f"{k}={bk.get(k, '?')}" for k in claves)


def main(carpeta: Path, nand: Path, sd: bool, solo_film: bool) -> None:
    res: dict = {"nand": str(nand), "sd": sd, "ids": {k: hex(v) for k, v in IDS.items()}}
    with (bloqueo(),
          Camara(carpeta, sd=sd, nand=nand, arranque=float(os.environ.get("A6000_ARRANQUE", "200")),
                 agente=os.environ.get("A6000_AGENTE", "SA-1")) as c):
        rec = Rec(c)
        res["arranque"] = arranque(rec)
        res["backup_inicial"] = rec.bk()
        rec.nota(f"backup inicial: {compacto(res['backup_inicial'])}")

        # 1. Film: la carpeta «Film Simulation» (página 10 del menú) y sus filas
        r_film = abre_fila(rec, "simulation", indice=3)
        res["film_abre"] = {k: str(v)[:300] for k, v in r_film.items()}
        res["film_filas"] = c.renglones()
        rec.nota(f"film filas: {res['film_filas']}")
        if r_film["ok"]:
            rec.paso("film-fila-kodak", espera=1.0)          # el cursor queda en la 1.ª fila («Kodak»)
            # 2. look 2 (Ektar 100)
            if abre_lista(rec, "kodak"):
                res["s1_ektar"] = elige(rec, "ektar", clave="film_kodak", meta=FU.orden().index("kodak_ektar_100") + 1)
            # 3. Off con el look activo  → el fallo
            if abre_lista(rec, "kodak"):
                res["s2_off"] = elige(rec, "off", clave="film_kodak", meta=0)
            # 4. opción 1 (Ektachrome)  → sigue bloqueado si el fallo está
            if abre_lista(rec, "kodak"):
                res["s3_op1"] = elige(rec, "ektachrome", clave="film_kodak",
                                      meta=FU.orden().index("kodak_ektachrome_100") + 1)
            # 5. Off definitivo (para que PP deje de estar en gris por diseño)
            if not solo_film and abre_lista(rec, "kodak"):
                res["s4_off2"] = elige(rec, "off", clave="film_kodak", meta=0)
            res["backup_tras_film"] = rec.bk()
            rec.nota(f"backup tras Film: {compacto(res['backup_tras_film'])}")
            rec.paso("menu-tras-film", "m", espera=4)

        if not solo_film:
            # 6. Picture Profile: la fila «Picture Profile» de la misma página del menú
            r_pp = abre_fila(rec, "profile", indice=2, ya_en_menu=True)
            res["pp_abre"] = {k: str(v)[:300] for k, v in r_pp.items()}
            res["pp_filas"] = c.renglones()
            rec.nota(f"pp filas: {res['pp_filas']}")
            if r_pp["ok"]:
                rec.paso("pp-fila-sel", espera=1.0)
                if abre_lista(rec, "pp"):                 # selector Off, PP1…PP6 (00 = PP1, 01 = PP2)
                    res["pp2"] = elige(rec, "pp2", clave="pp_sel", meta=1)
                if abre_lista(rec, "pp"):
                    res["pp1"] = elige(rec, "pp1", clave="pp_sel", meta=0)
                res["backup_tras_pp"] = rec.bk()
                rec.nota(f"backup tras PP: {compacto(res['backup_tras_pp'])}")
                rec.paso("menu-tras-pp", "m", espera=3)

        # 7. Fn ×4 y estado
        rec.paso("cierra-menu", "m", espera=3)
        n0 = c.qemu_log().count("power-on")
        for i in range(4):
            rec.paso(f"fn{i}", "f", espera=3.5)
            res[f"fn{i}_pantalla"] = " ".join(rec.pasos[-1]["texto"].split())[:100]
            rec.paso(f"fn{i}-cierra", "f", espera=3.0)
        res["power_on_tras_fn"] = c.qemu_log().count("power-on") - n0
        res["asserts"] = [ln for ln in c.dmesg() if "assert" in ln or "panic" in ln][:6]
        res["capturas_sd"] = c.capturas()
        res["backup_final"] = rec.bk()
        res["resumen"] = c.resumen()
        rec.nota(f"fn: power-on nuevos = {res['power_on_tras_fn']} · asserts = {res['asserts']} · "
                 f"capturas SD = {res['capturas_sd']}")
        rec.nota(f"backup final: {compacto(res['backup_final'])}")
        res["traza"] = rec.lineas
        res["pasos"] = rec.pasos
    (carpeta / "recorrido2.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))
    (carpeta / "recorrido2-traza.txt").write_text("\n".join(rec.lineas) + "\n")
    print(json.dumps({k: res.get(k) for k in ("arranque", "backup_inicial", "s1_ektar", "s2_off",
                                              "s3_op1", "s4_off2", "pp2", "pp1",
                                              "backup_tras_film", "backup_tras_pp",
                                              "power_on_tras_fn", "asserts", "capturas_sd")},
                     indent=1, ensure_ascii=False)[:4000], flush=True)


if __name__ == "__main__":
    a = sys.argv[1:]
    main(Path(a[0]), Path(a[a.index("--nand") + 1]), "--sd" in a, "--solo-film" in a)
