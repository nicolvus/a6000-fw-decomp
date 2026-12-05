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
# con --prepara aplica los parches del emulador y reenlaza QEMU dentro de la misma plaza
$P build/emu425/aceptacion428.py build/cfw428/firmware.tar build/emu/acept-428 --prepara
```

El volcado de la cámara (`dev_nflasha.bin`, 473 MiB) no se versiona: se busca en `A6000_DUMP`, en
`analysis/camera-dumps/nand-20261020/` y en el repo principal; sin ninguno, la NAND sale sintética y la
escalera tarda lo mismo pero no es la de la cámara. La ruta usada queda en `aceptacion.json` (`dump`).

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

    # La navegación por OCR (`_menu`, `_pagina`, `_abre`, `_tras_ret`, `_escoge`, `_carpeta`) la
    # hereda de `prueba_film.Prueba`: se arregla una vez y sirve para los dos guiones.

    # ------------------------------------------------------------------ pasos

    def fn_tres(self) -> None:
        """Fn tres veces seguidas: abre y cierra cada vez, sin reinicio, assert ni «osd_pin send failed»."""
        antes = self.c.qemu_log().count("power-on")
        for i in range(3):
            vista = self.paso(f"fn-{i}-antes", pausa=0.2)
            e = self.paso(f"fn-{i}", "f", pausa=16)          # margen: pulsar antes reiniciaba la cámara
            cambia = C.cambia(self.c.carpeta / vista["png"], self.c.carpeta / e["png"]) > 0.02
            self.comprueba(f"fn_{i}_abre", cambia, "la pantalla cambia al pulsar Fn")
            self.paso(f"fn-{i}-cierra", "f", pausa=16)
            if not self.c.resaltado("fn").strip() and not C.texto(self.c.captura("fn-ver")).strip():
                self.c.espera_pantalla()                       # se reinició: esperar a que vuelva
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

    def pp_off(self) -> None:
        """Picture Profile en Off antes de probar Film: con un PP elegido las filas de Film van en gris (exclusión mutua de
        G111). La NAND emulada sale del volcado de la cámara con PP1 (selector 0x107031C = 0; Off es 9)."""
        if not self._carpeta(("picture profile", "perfil de imagen"), "pp_off"):
            return
        self.paso("pp-selector", "ret", pausa=4)            # primera fila de la carpeta = selector: abre su lista (Off, PP1…)
        # La lista da la vuelta (16 «arriba» no llegan al principio): se cuentan las pulsaciones desde el valor actual.
        # Orden de la lista: Off, PP1…PP9, PP10; valores del selector: Off = 9, PPn = n-1 (n ≤ 9), PP10 = 10.
        actual = self.c.backup(0x107031C)
        v0 = actual[0] if actual else 0
        subir = 0 if v0 == 9 else (v0 + 1 if v0 <= 8 else 10)
        for _ in range(subir):
            self.c.tecla("up")
            time.sleep(1.2)
        self.paso("pp-elige-off", "ret", pausa=6)
        ok, t = True, "primera opción de la lista"
        v = self.c.backup(0x107031C)
        self.comprueba("pp_off", ok and v == b"\x09", f"selector PP = {v!r} tras elegir «{t}» (esperado 09 = Off)")
        self.paso("pp-off-fuera", "m", pausa=10)

    def pp(self) -> None:
        """PP1 → PP2 → PP1 en la carpeta Picture Profile (por OCR), sin reinicio."""
        if not self._carpeta(("picture profile", "perfil de imagen"), "pp"):
            return
        antes = self.c.qemu_log().count("power-on")
        self.paso("pp-selector", "ret", pausa=4)            # abre la lista del selector (primera fila de la carpeta)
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
        if not self._carpeta(("cfw",), "cfw"):
            return
        if self._abre_pagina(("focus bracket", "horquillado"), "fb") is None:
            self.comprueba("fb_fila", False, "la carpeta CFW no tiene la fila de Focus Bracket")
            self.paso("fb-fuera", "m", pausa=10)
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
        d = self.c.dispara_fiable(espera=90, intentos=2)     # una captura de verdad, o el motivo
        self.res["fb_disparo"] = d
        self.comprueba("fb_disparo", d["nuevas"] >= 1,
                       f"{d['nuevas']} captura(s) con el primer pulso; {d['motivo'] or 'sin incidencias'}")
        for _ in range(24):                                  # la serie sigue: hasta N tomas
            if self.c.capturas() - antes >= n:
                break
            time.sleep(10)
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

    def _etapa(self, nombre: str, fn, *a, **kw) -> None:
        """Un paso del guion; si revienta, se apunta como fallo y la aceptación sigue con el resto."""
        try:
            fn(*a, **kw)
        except Exception as e:                      # noqa: BLE001 - una corrida no debe caerse a medias
            self.comprueba(f"excepcion_{nombre}", False, f"{type(e).__name__}: {e}")
            self.paso(f"{nombre}-error", pausa=0.2)

    def guion(self, n_fb: int = 3) -> dict:
        """Los diez pasos en orden; devuelve el resultado con `PASS` global."""
        self._etapa("arranque", self.arranque)              # 2. arranque y live view
        self._etapa("fn", self.fn_tres)                     # 3. Fn ×3
        self.c.espera_pantalla()                            # si Fn reinició la cámara, que vuelva antes
        self._etapa("pp_off", self.pp_off)                  # 4a. PP en Off (Film queda en gris con un PP elegido)
        self._etapa("film", self.film)                      # 4. Film Off → 2 → 1
        self._etapa("sale-menu", self.sale_menu)
        self._etapa("pp", self.pp)                          # 5. PP
        self._etapa("nr", self.nr)                          # 6. NR
        if self.con_sd:
            self._etapa("focus_bracket", self.focus_bracket, n_fb)   # 7. Focus Bracket
            self._etapa("grano", self.grano)                # 8. grano
            self._etapa("foto", self.foto, "foto-normal")   # 9. foto normal
            self._etapa("ciclo", self.ciclo)                # 10. apagado y arranque
        return self.cierre()


def main(paquete: Path | None, carpeta: Path, con_sd: bool = True, nand: Path | None = None,
         minutos: float = 20, prepara: bool = False, objetivo: str | None = None) -> dict:
    """Aceptación completa: escalera (si no se da `nand`), guion de la cámara y `aceptacion.json`.

    Escalera y cámara van en la **misma plaza** del emulador para no pedir dos turnos seguidos;
    `prepara=True` aplica los parches pendientes y reenlaza QEMU dentro de esa misma plaza.
    """
    carpeta = Path(carpeta).resolve()
    carpeta.mkdir(parents=True, exist_ok=True)
    res: dict = {"paquete": str(paquete) if paquete else None, "carpeta": str(carpeta), "sd": con_sd}
    with harness.bloqueo():
        if prepara:
            import prepara_emu
            print(f"aceptacion: emulador preparado {prepara_emu.aplica()}", flush=True)
        if nand is None:
            if paquete is None:
                raise SystemExit("aceptacion428: hace falta el paquete o --nand")
            # el volcado de la NAND no se versiona (916 MB): se busca en el repo, en el repo principal
            # o en A6000_DUMP; sin ninguno, la NAND sale sintética en vez de reventar a mitad
            dump = K.busca_dump()
            res["dump"] = str(dump) if dump else None
            print(f"aceptacion: volcado {dump or 'ninguno (NAND sintética)'}", flush=True)
            esc = K.escalera(Path(paquete), carpeta / "escalera", minutos=minutos, dump=dump)
            res["escalera"] = esc
            if not esc.get("sellada"):
                res["PASS"] = False
                (carpeta / "aceptacion.json").write_text(
                    json.dumps(res, indent=1, ensure_ascii=False))
                return res
            nand = Path(esc["nand"])
        with harness.Camara(carpeta / "camara", sd=con_sd, nand=nand, lente=objetivo) as c:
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
    ap.add_argument("--prepara", action="store_true",
                    help="aplica los parches pendientes y reenlaza QEMU en la misma plaza")
    ap.add_argument("--objetivo", choices=("ekit",), default=None,
                    help="objetivo emulado (ekit): sin él no hay ninguna trama de lente")
    a = ap.parse_args(argv)
    res = main(a.paquete, a.carpeta, con_sd=not a.sin_sd, nand=a.nand, minutos=a.minutos,
               prepara=a.prepara, objetivo=a.objetivo)
    fallos = [k for k, v in res.get("comprobaciones", {}).items() if not v["ok"]]
    print(json.dumps({"PASS": res.get("PASS"), "fallos": fallos,
                      "escalera": (res.get("escalera") or {}).get("sellada"),
                      "json": str(a.carpeta / "aceptacion.json")}, indent=1, ensure_ascii=False))
    return 0 if res.get("PASS") else 1


if __name__ == "__main__":
    raise SystemExit(main_cli(sys.argv[1:]))
