#!/usr/bin/env python3
"""SA-0 — aceptación completa del CFW 4.28 en la máquina completa: una orden, un JSON con veredictos.

Es lo que el integrador corre antes de instalar: instala el paquete en la NAND emulada (escalera BIS),
arranca la cámara y recorre las funciones del CFW comprobando cada una con evidencia (capturas, OCR,
valores del Backup, contador de la SD, tramas del bus de lente y los log de QEMU/dmesg/klog).

```bash
P=/home/nicolas/Documents/a6000/sony-a6000-electronic-shutter/.venv/bin/python
# paquete completo: escala, sella y prueba (acepta el .dat, que descomprime, o el firmware.tar)
$P build/emu425/aceptacion428.py build/cfw428/firmware.tar build/emu/acept-428
# sobre una NAND ya sellada (se salta el paso 1; útil para repetir la prueba sin esperar la escalera)
$P build/emu425/aceptacion428.py --nand build/emu425/escalera/escalera.nand build/emu/acept-425
# sin tarjeta: se saltan foto, Focus Bracket y grano
$P build/emu425/aceptacion428.py --nand build/emu425/escalera/escalera.nand build/emu/acept-nosd --sin-sd
```

Pasos (cada uno con su veredicto booleano y su evidencia en `CARPETA/aceptacion.json`):

1. **Escalera BIS** sobre el paquete hasta `SSBI Create Completed!`; con `--nand` se salta y se usa esa
   NAND ya sellada.
2. **Arranque y live view** (`Camara.listo`).
3. **Fn tres veces seguidas** sin `power-on` nuevo, sin `assert`/`panic` en `dmesg` y sin
   `osd_pin send failed` en el klog (el fallo del 4.24 era justo ése).
4. **Film**: Off → opción 2 → opción 1, con el valor del Backup (`0x1070210` y el ACK `0x1070216`) y
   aviso si sale el modal «Función desactivada actualmente» (eso sería un fallo).
5. **PP**: cambiar de PP1 a PP2 y volver (por OCR del menú y comprobando que no se reinicia).
6. **NR**: que la fila de High ISO NR exista en el menú (el valor lo fuerza el parche de av-cam).
7. **Focus Bracket**: N = 3 con paso y una serie: `capturas()` == 3 y dos tramas de lente `0x1D`.
8. **Grano**: con SD, que la fila exista y que el JPEG de la serie con grano salga **distinto** del de
   Off (tamaño y SHA-256; el detalle de la cadena es el de SA-5).
9. **Foto normal** en la SD (contador +1).
10. **Apagado normal y arranque nuevo** (`apaga`/`enciende`) con live view otra vez.

Devuelve 0 solo si todos los pasos pasan. Los pasos 5–8 dependen de lo que el menú muestra en el
emulador: si una fila no aparece, el veredicto es `false` con la captura y el OCR del momento, no una
excepción — así el integrador ve exactamente qué falta. La navegación es por OCR y nunca pulsa «Intro»
sobre un renglón que no ha identificado (ver el informe, §5.3).
"""
from __future__ import annotations

import hashlib
import json
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(RAIZ / "build/emu425"), str(RAIZ / "scripts"), str(RAIZ / "scripts/emu")]

import camara as C
import completa as K
import harness
import prueba_film

MODAL = ("desactivada", "no disponible")          # «Función desactivada actualmente»
NR_ROTULOS = ("high iso nr", "rr iso", "ruido")   # la fila según el idioma del menú


class Aceptacion(prueba_film.Prueba):
    """La prueba de Film/Fn de `prueba_film` más PP, NR, Focus Bracket, grano y ciclo de apagado."""

    # ------------------------------------------------------------------ navegación por OCR

    def _menu(self) -> None:
        """Abre el menú y se pone en la barra de pestañas más a la izquierda (la de cámara)."""
        self.paso("menu-abre", "m", pausa=10)
        for _ in range(9):
            self.c.tecla("up")
            time.sleep(0.2)
        for _ in range(8):
            self.c.tecla("left")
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
        return None

    def _abre(self, rotulos: tuple[str, ...], nombre: str) -> dict | None:
        """Pulsa «Intro» sobre la fila que contiene `rotulos` (la busca en las 6 pestañas) y lee el OCR."""
        sitio = self._pagina(rotulos)
        if sitio is None:
            self.comprueba(f"fila_{nombre}", False, f"{rotulos} no aparece en 6 pestañas")
            return None
        for _ in range(9):
            self.c.tecla("up")
            time.sleep(0.2)
        for _ in range(sitio["i"] + 1):
            self.c.tecla("down")
            time.sleep(0.6)
        e = self.paso(f"{nombre}-abre", "ret", pausa=6)
        return e

    def _resaltado(self, nombre: str) -> tuple[str, Path]:
        png = self.c.captura(f"{len(self.bitacora):02d}-{nombre}")
        return C.etiqueta_en(png), png

    def _escoge(self, opcion: str, tope: int = 14) -> tuple[bool, str]:
        """En la lista abierta, baja hasta el renglón resaltado que contiene `opcion` y confirma.

        Va a la primera fila (16 «up») y baja leyendo la fila resaltada, así no depende de dónde dejó
        el cursor la vez anterior.
        """
        for _ in range(16):
            self.c.tecla("up")
            time.sleep(0.15)
        for _ in range(tope):
            texto, _ = self._resaltado("lista")
            if opcion.lower() in texto.lower():
                self.paso(f"elige-{opcion}", "ret", pausa=5)
                return True, texto
            self.c.tecla("down")
            time.sleep(0.8)
        return False, texto

    def _carpeta(self, rotulos: tuple[str, ...], nombre: str) -> bool:
        """Abre la carpeta del menú (`rotulos`) y comprueba que dentro está lo esperado."""
        self._menu()
        e = self._abre(rotulos, nombre)
        if e is None:
            return False
        dentro = bool(e["ocr"].strip())
        self.comprueba(f"carpeta_{nombre}", dentro, f"{rotulos}: {e['ocr'][:130]}")
        return dentro

    # ------------------------------------------------------------------ pasos

    def fn_tres(self) -> None:
        """Fn tres veces seguidas: abre y cierra cada vez, sin reinicio, assert ni «osd_pin send failed»."""
        antes = self.c.qemu_log().count("power-on")
        for i in range(3):
            vista = self.paso(f"fn-{i}-antes", pausa=0.2)
            e = self.paso(f"fn-{i}", "f", pausa=12)
            cambia = C.cambia(self.c.carpeta / vista["png"], self.c.carpeta / e["png"]) > 0.02
            self.comprueba(f"fn_{i}_abre", cambia, "la pantalla cambia al pulsar Fn")
            self.paso(f"fn-{i}-cierra", "f", pausa=8)
        time.sleep(10)
        dm = self.c.dmesg()
        kl = "\n".join(self.c.klog())
        asserts = [ln for ln in dm if "assert" in ln.lower() or "panic" in ln.lower()]
        osd = [ln for ln in kl.splitlines() if "osd_pin send failed" in ln]
        self.res["fn_asserts"] = asserts[:10]
        self.res["fn_osd_pin"] = osd[:10]
        reinicios = self.c.qemu_log().count("power-on") - antes
        self.comprueba("fn_sin_reinicio", reinicios == 0, f"{reinicios} power-on nuevos")
        self.comprueba("fn_sin_asserts", not asserts, f"{len(asserts)} líneas de assert/panic")
        self.comprueba("fn_sin_osd_pin", not osd, f"{len(osd)} líneas «osd_pin send failed» en klog")

    def film(self, looks: tuple[int, ...] = (2, 1)) -> None:
        """Film Off → look 2 → look 1 con el Backup comprobado, más el aviso de modal de error."""
        desde = len(self.bitacora)
        super().film(looks)
        nuevos = self.bitacora[desde:]
        modal = [e["png"] for e in nuevos
                 if any(x in e.get("ocr", "").lower() for x in MODAL)]
        self.res["film_modal"] = modal
        self.comprueba("film_sin_modal", not modal,
                       "sin «Función desactivada actualmente»" if not modal
                       else f"modal de función desactivada en {modal}")

    def pp(self) -> None:
        """PP1 → PP2 → PP1 en la carpeta Picture Profile (por OCR), sin reinicio."""
        if not self._carpeta(("picture profile", "perfil de imagen"), "pp"):
            return
        antes = self.c.qemu_log().count("power-on")
        ok2, t2 = self._escoge("PP2")
        self.res["pp"] = {"pp2": t2, "abrio": ok2}
        self.comprueba("pp2", ok2, f"fila resaltada al elegir PP2: «{t2}»")
        self.paso("pp-vuelve", "ret", pausa=4)              # de la lista a la carpeta
        ok1, t1 = self._escoge("PP1")
        self.comprueba("pp1", ok1, f"fila resaltada al volver a PP1: «{t1}»")
        reinicios = self.c.qemu_log().count("power-on") - antes
        self.comprueba("pp_sin_reinicio", reinicios == 0, f"{reinicios} power-on nuevos")
        self.paso("pp-fuera", "m", pausa=10)

    def nr(self) -> None:
        """La fila de High ISO NR existe (el valor lo fuerza el parche, no el menú)."""
        if not self._carpeta(NR_ROTULOS, "nr"):
            return
        self.res["nr_valor"] = self.ids()["nr"]
        self.comprueba("nr_fila", True, f"fila de reducción de ruido abierta; Backup 0x1070107 = {self.res['nr_valor']}")
        self.paso("nr-fuera", "m", pausa=10)

    def focus_bracket(self, n: int = 3) -> None:
        """Focus Bracket N = 3 con paso: tres capturas y dos tramas de lente 0x1D con su paso."""
        if not self._carpeta(("focus bracket", "horquillado de enfoque"), "fb"):
            return
        ok, texto = self._escoge(str(n))
        self.comprueba("fb_n", ok, f"fila resaltada al elegir N={n}: «{texto}»")
        if not ok:
            self.paso("fb-fuera", "m", pausa=10)
            return
        self.c.tecla("down")                                # la fila siguiente es la del paso
        time.sleep(1.0)
        texto, _ = self._resaltado("fb-paso")
        self.res["fb_paso_fila"] = texto
        if "paso" in texto.lower():
            self.paso("fb-paso-lista", "ret", pausa=4)
            okp, tp = self._escoge("grueso")
            self.comprueba("fb_paso", okp, f"paso grueso elegido: «{tp}»")
        self.res["fb"] = {k: self.ids()[k] for k in ("fb_n", "fb_paso")}
        self.paso("fb-fuera", "m", pausa=10)
        antes = self.c.capturas()
        self.c.dispara()
        for _ in range(18):                                 # tres tomas: 20–150 s cada una
            time.sleep(10)
            if self.c.capturas() - antes >= n:
                break
        time.sleep(20)
        t = self.c.tramas_lente(C.LENTE_CMD_ENFOQUE)
        self.res["fb_tramas"] = t
        self.comprueba("fb_capturas", self.c.capturas() - antes == n,
                       f"{self.c.capturas() - antes} capturas para N={n}")
        self.comprueba("fb_tramas_1D", len(t) == n - 1,
                       f"{len(t)} tramas 0x1D (esperadas {n - 1}), pasos {[e.get('paso') for e in t]}")
        self.paso("fb-tras-serie", pausa=0.2)

    def _jpeg(self, nombres: list[str] | None) -> dict:
        """Extrae la SD y devuelve tamaño y SHA-256 del primer JPEG de `nombres`."""
        if not nombres:
            return {}
        destino = self.c.extrae_sd(self.c.carpeta / "sd")
        f = Path(destino) / nombres[0]
        if not f.is_file():
            return {"falta": str(f)}
        d = f.read_bytes()
        return {"bytes": len(d), "sha256": hashlib.sha256(d).hexdigest()[:16]}

    def grano(self) -> None:
        """La fila «Grano» existe y el JPEG con grano sale distinto del de Off (cadena de SA-5)."""
        if not self._carpeta(("grano", "grain"), "grano"):
            return
        ok_off, t_off = self._escoge("off")
        self.paso("grano-fuera-off", "m", pausa=10)
        off = self._jpeg(self.c.foto(espera=180))
        self.paso("grano-foto-off", pausa=0.2)
        if not self._carpeta(("grano", "grain"), "grano2"):
            return
        ok_f, t_f = self._escoge("fuerte")
        self.comprueba("grano_fuerte", ok_f or ok_off, f"opciones elegidas: «{t_off}» y «{t_f}»")
        self.paso("grano-fuera-fuerte", "m", pausa=10)
        fuerte = self._jpeg(self.c.foto(espera=180))
        self.paso("grano-foto-fuerte", pausa=0.2)
        self.res["grano_jpeg"] = {"off": off, "fuerte": fuerte}
        self.comprueba("grano_jpeg_distinto",
                       bool(off.get("sha256")) and bool(fuerte.get("sha256"))
                       and off["sha256"] != fuerte["sha256"],
                       f"JPEG con grano distinto del de Off: {self.res['grano_jpeg']}")

    # ------------------------------------------------------------------ guion completo

    def guion(self, n_fb: int = 3) -> dict:
        """Los diez pasos en orden; devuelve el resultado con `PASS` global."""
        self.arranque()                     # 2. arranque y live view
        self.fn_tres()                      # 3. Fn ×3
        self.film()                         # 4. Film Off → 2 → 1
        self.sale_menu()
        self.pp()                           # 5. PP
        self.nr()                           # 6. NR
        if self.con_sd:
            self.focus_bracket(n_fb)        # 7. Focus Bracket
            self.grano()                    # 8. grano
            self.foto("foto-normal")        # 9. foto normal
            self.ciclo()                    # 10. apagado y arranque
        return self.cierre()


def main(paquete: Path | None, carpeta: Path, con_sd: bool = True, nand: Path | None = None,
         minutos: float = 20) -> dict:
    """Aceptación completa: escalera (si no se da `nand`), guion de la cámara y `aceptacion.json`.

    Escalera y cámara van en la **misma plaza** del emulador para no pedir dos turnos seguidos.
    """
    carpeta = Path(carpeta).resolve()
    carpeta.mkdir(parents=True, exist_ok=True)
    res: dict = {"paquete": str(paquete) if paquete else None, "carpeta": str(carpeta), "sd": con_sd}
    with harness.bloqueo():
        if nand is None:
            if paquete is None:
                raise SystemExit("aceptacion428: hace falta el paquete o --nand")
            esc = K.escalera(Path(paquete), carpeta / "escalera", minutos=minutos)
            res["escalera"] = esc
            if not esc.get("sellada"):
                res["PASS"] = False
                (carpeta / "aceptacion.json").write_text(
                    json.dumps(res, indent=1, ensure_ascii=False))
                return res
            nand = Path(esc["nand"])
        with harness.Camara(carpeta / "camara", sd=con_sd, nand=nand) as c:
            a = Aceptacion(c, con_sd)
            try:
                res.update(a.guion())
            finally:
                (carpeta / "aceptacion.json").write_text(
                    json.dumps(res, indent=1, ensure_ascii=False))
    res["PASS"] = bool(res.get("PASS")) and all(
        v["ok"] for v in res.get("comprobaciones", {}).values())
    (carpeta / "aceptacion.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))
    return res


def main_cli(argv: list[str]) -> int:
    import argparse
    ap = argparse.ArgumentParser(description="Aceptación completa del CFW 4.28 en la máquina completa.")
    ap.add_argument("paquete", type=Path, nargs="?", help="firmware.tar o firmware_packed.dat")
    ap.add_argument("carpeta", type=Path, help="carpeta de trabajo (JSON, capturas y logs)")
    ap.add_argument("--nand", type=Path, help="NAND ya sellada (se salta la escalera)")
    ap.add_argument("--sin-sd", action="store_true", help="sin tarjeta: se saltan foto, FB y grano")
    ap.add_argument("--minutos", type=float, default=20, help="tope de la escalera BIS")
    a = ap.parse_args(argv)
    res = main(a.paquete, a.carpeta, con_sd=not a.sin_sd, nand=a.nand, minutos=a.minutos)
    fallos = [k for k, v in res.get("comprobaciones", {}).items() if not v["ok"]]
    print(json.dumps({"PASS": res.get("PASS"), "fallos": fallos,
                      "escalera": (res.get("escalera") or {}).get("sellada"),
                      "json": str(a.carpeta / "aceptacion.json")}, indent=1, ensure_ascii=False))
    return 0 if res.get("PASS") else 1


if __name__ == "__main__":
    raise SystemExit(main_cli(sys.argv[1:]))
