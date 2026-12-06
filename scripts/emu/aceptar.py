#!/usr/bin/env python3
"""Aceptación del CFW en la máquina completa: **una orden, un JSON con veredictos**.

Cada paso dice qué se midió y con qué evidencia; lo que no se puede medir sale `BLOQUEADO` con la
causa, nunca en verde. El estado de la cámara se lee (firma del framebuffer, fila y pestaña
resaltadas, Backup de la RAM, contador de la SD, klog, PC); el OCR **no** decide nada.

Uso (raíz del repo):
  aceptar.py NAND CARPETA [--paquete firmware_packed.dat] [--segundos 180] [--json]
  aceptar.py --solo-offline [CARPETA]

Pasos: `pila` (orden de los parches), `devinfo` (bytes de la cámara), `inject` (equivalencia con el
`.dat`), `verifica` (bytes del paquete), `arranque` (frío hasta `init`), `estado` (lectura sin OCR),
`ui` (pantalla de disparo no negra), `menu` (el menú se abre y navega; se lee la pestaña activa),
`fn` (la rejilla de Fn se abre y se lee la celda seleccionada),
`foto` (JPEG en la SD), `apagado` (apagado limpio).
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(RAIZ / "scripts"), str(RAIZ / "scripts/emu")]

PY = sys.executable
IDS_OFICIALES = ("film", "pp", "exfine", "nr", "fb", "minss", "og")   # lo que cubre la aceptación


def _pytest(objetivo: str, env: dict | None = None) -> dict:
    """Un nodo de pytest como paso: verde = 0, rojo = su salida (recortada), salto = 5."""
    r = subprocess.run([PY, "-m", "pytest", objetivo, "-q", "--no-header", "-p", "no:cacheprovider"],
                       check=False, cwd=RAIZ, capture_output=True, text=True, env={**__import__("os").environ, **(env or {})},
                       timeout=1800)
    cola = (r.stdout + r.stderr).strip().splitlines()
    ultima = cola[-1] if cola else ""
    salto = "skipped" in ultima or r.returncode == 5      # omitida no es verde: es bloqueado
    return {"ok": r.returncode == 0 and not salto, "bloqueado": salto, "detalle": ultima, "codigo": r.returncode}


def offline(carpeta: Path) -> dict:
    pasos: dict = {}
    r = subprocess.run([PY, "scripts/audit/check_order.py"], check=False, cwd=RAIZ, capture_output=True, text=True)
    pasos["pila"] = {"ok": r.returncode == 0, "detalle": (r.stdout + r.stderr).strip().splitlines()[-1:]}
    pasos["devinfo"] = _pytest("tests/emu/test_devinfo_camara.py")
    pasos["inject"] = _pytest("tests/emu/test_inject.py")
    pasos["arranque_frio"] = _pytest("tests/emu/test_arranque_frio.py")
    (carpeta / "offline.json").write_text(json.dumps(pasos, indent=1, ensure_ascii=False))
    return pasos


def verifica(paquete: Path, carpeta: Path) -> dict:
    """Bytes del paquete con `verifica_cfw428` (solo si se da el `.dat`/`.tar`)."""
    base = RAIZ / "build/cfw425/firmware.tar"
    if not base.is_file():
        # El verificador compara contra el paquete base 4.25, que no está en este árbol ni en el
        # archivo del SSD: sin él no se puede decir ni sí ni no.
        return {"ok": False, "bloqueado": True,
                "causa": f"falta el paquete base para verificar: {base} (no está en el repo ni en "
                         "a6000-archivo/build)"}
    r = subprocess.run([PY, "scripts/gui/verifica_cfw428.py", str(paquete), "--rapido",
                        "--json", str(carpeta / "verifica.json")], check=False, cwd=RAIZ, capture_output=True, text=True,
                       timeout=1800)
    fallos = []
    if (carpeta / "verifica.json").is_file():
        d = json.loads((carpeta / "verifica.json").read_text())
        fallos = sorted(k for k, v in d.items() if v is False)
    return {"ok": r.returncode == 0 and not fallos, "detalle": fallos or (r.stdout + r.stderr)[-200:]}


def maquina(nand: Path, carpeta: Path, segundos: int = 180, dialogos: int = 4) -> dict:
    import camara as C
    import completa as K

    carpeta.mkdir(parents=True, exist_ok=True)
    copia, sd = carpeta / "acept.nand", carpeta / "sd.img"
    subprocess.run(["cp", "--reflink=auto", str(nand), str(copia)], check=True)
    K.sd_crea(sd)
    # Con la NAND sellada la tarjeta SD no estorba: se midió el 06-12 que una copia sellada
    # (`runs/esc-usb/escalera.nand`) con SD pinta el diálogo (134 colores). Sin sellar (el
    # maestro) la SD deja la pantalla negra (D-20); por eso la aceptación va sobre una NAND ya
    # sellada y el paso `foto` se mide.
    s = K.Sesion(copia, carpeta / "vm", sd=sd)
    pasos: dict = {}
    try:
        espera = segundos
        # `init (1)` puede quedar fuera del anillo si el arranque avanza (el anillo se reescribe):
        # el criterio es llegar a `init` **o** tener userland hablando (medido el 06-12 en la NAND
        # sellada, donde el anillo ya no lleva el `init` pero el userland corre).
        while espera > 0 and s.vivo() and not (any("init (1)" in ln for ln in s.klog()) or s.ulog()):
            time.sleep(5)
            espera -= 5
        klog = s.klog()
        pasos["arranque"] = {"ok": any("init (1)" in ln for ln in klog) or bool(s.ulog()),
                             "init_en_el_anillo": any("init (1)" in ln for ln in klog),
                             "ulog": len(s.ulog()), "klog_lineas": len(klog),
                             "apagado_por_termica": any("add_off_factor: 0x1d" in ln for ln in klog)}
        (carpeta / "klog.txt").write_text("\n".join(klog))
        if not pasos["arranque"]["ok"]:
            return pasos
        C.listo(s, carpeta, dialogos)                      # diálogos de primera vez (teclas, sin OCR de decisión)
        if getattr(s, "dialogos_incompletos", False):
            # Sin los diálogos cerrados no hay pantalla de disparo: se dice y se para, en vez de medir
            # pasos de UI sobre una pantalla que no es la de disparo.
            pasos["ui"] = {"ok": False, "bloqueado": True,
                           "causa": "los diálogos de primera vez no se cerraron en el tope de reloj"}
            return pasos
        png = s.captura(carpeta / "pantalla.png")
        pasos["ui"] = {"ok": not K.negra(png), "pantalla": str(png), "bytes": png.stat().st_size}
        pasos["estado"] = {"ok": True, "leido": C.estado(s, png)}      # lectura, no interpretación
        # Fn: desde la vista en vivo `f` abre la rejilla (medido el 06-12, `runs/fn-vivo`): la celda
        # seleccionada se lee por el naranja de la rejilla (`celda_resaltada`, la del flash = 1) y `ret` cierra.
        png_vivo = s.captura(carpeta / "vivo.png")
        e_vivo = C.estado(s, png_vivo)
        s.tecla("f")
        time.sleep(3)
        png_fn = s.captura(carpeta / "fn.png")
        e_fn = C.estado(s, png_fn)
        # Cerrar la rejilla no es `ret` (medido: `ret` no la cierra y el menú siguiente se queda dentro).
        # Se prueban las tres salidas plausibles y se anota cuál devuelve la pantalla de disparo.
        cerrado = None
        for estrategia in (("f",), ("ret", "f"), ("m",)):
            for k in estrategia:
                s.tecla(k)
                time.sleep(1.5)
            if C.estado(s, s.captura(carpeta / "tras-fn.png"))["firma"] == e_vivo["firma"]:
                cerrado = "+".join(estrategia)
                break
        pasos["fn"] = {"ok": C.celda_resaltada(png_fn) is not None and e_vivo["firma"] != e_fn["firma"],
                       "celda": C.celda_resaltada(png_fn), "firma_vivo": e_vivo["firma"],
                       "firma_fn": e_fn["firma"], "cerrado_con": cerrado}
        if cerrado is None:      # sin vista en vivo el menú mediría otra cosa: se dice, no se falsea
            pasos["menu"] = {"ok": False, "bloqueado": True,
                             "causa": "la rejilla de Fn no se cerró con f / ret+f / m: el menú se mediría dentro de Fn"}
        if cerrado is not None:      # sin vista en vivo, el menú mediría otra cosa (paso bloqueado arriba)
            # MENÚ: primera función del CFW que se puede medir en la pantalla. Con la NAND sellada del
            # 4.28 (`runs/func-menu`, 06-12): `m` abre el menú con la celda de aplicaciones enmarcada
            # (pestaña 3) y un renglón resaltado, `right` pasa a reproducción (4) y `ret` cierra.
            s.tecla("m")
            time.sleep(3)
            e_menu = C.estado(s, s.captura(carpeta / "menu.png"))
            s.tecla("right")
            time.sleep(2)
            e_der = C.estado(s, s.captura(carpeta / "menu-derecha.png"))
            s.tecla("ret")
            time.sleep(2)
            # criterio: el menú pinta un renglón resaltado, `right` pasa a la pestaña siguiente (la que
            # sea: la primera pestaña puede cambiar con el Backup) y la pantalla cambia. Medido: 3 → 4.
            siguiente = None if e_menu.get("pestana") is None else e_menu["pestana"] + 1
            pasos["menu"] = {"ok": bool(e_menu.get("fila")) and e_der.get("pestana") == siguiente
                             and e_menu["firma"] != e_der["firma"],
                             "abierto": {"pestana": e_menu.get("pestana"), "fila": e_menu.get("fila"),
                                         "firma": e_menu["firma"]},
                             "derecha": {"pestana": e_der.get("pestana"), "firma": e_der["firma"]},
                             "pp": e_menu["backup"].get("0x107031C")}
        # LAS FUNCIONES DEL CFW, una por una: se nombran todas, sin fingir ninguna.
        # Medido el 06-12 (`runs/pp-final`, `runs/barrido-pp*`): la NAND sellada por el camino de la
        # cámara arranca dentro de la aplicación de PlayMemories y el menú de disparo aparece tras
        # salir de ella; a partir de ahí el menú abre y navega, pero la ruta hasta la fila de cada
        # función (Picture Profile, Film, NR, Min.SS…) no está medida, así que ninguna se aprueba.
        pasos["funciones"] = {
            "ok": False, "bloqueado": True,
            "causa": "sin ruta de UI medida hasta la fila de cada función (D-24, EMU-FID-ACEPT-FUNCIONES)",
            "ids": list(IDS_OFICIALES),
            "medido": {"pp_selector_0x107031C": (pasos.get("menu") or {}).get("pp")},
        }
        antes = K.sd_lista(sd)
        s.tecla("spc", 1500)
        fotos: list[str] = []
        for _ in range(18):
            time.sleep(10)
            fotos = [f for f in K.sd_lista(sd) if f.upper().startswith("DCIM/") and f not in antes]
            if fotos:
                break
        pasos["foto"] = {"ok": bool(fotos), "ficheros": fotos}
        pasos["apagado"] = {"ok": bool(s.apaga())}
    finally:
        s.para()
    return pasos


def veredicto(pasos: dict) -> tuple[str, str]:
    """`LISTO` solo si todos los pasos están en verde; lo bloqueado se nombra aparte, no se aprueba."""
    if pasos.get("ui") and not pasos["ui"].get("ok"):
        # sin pantalla de disparo no se puede medir ninguna función del CFW
        pasos.setdefault("funciones", {"ok": False, "bloqueado": True,
                                      "detalle": f"sin UI: {list(IDS_OFICIALES)}"})
    bloqueados = [k for k, v in pasos.items() if v.get("bloqueado")]
    caidos = [k for k, v in pasos.items() if not v.get("ok") and k not in bloqueados]
    causa = (f"fallan {caidos}" if caidos else "") + (f"; bloqueados: {bloqueados}" if bloqueados else "")
    return ("LISTO" if not caidos and not bloqueados else "NO LISTO"), causa


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("nand", type=Path, nargs="?")
    ap.add_argument("carpeta", type=Path, nargs="?", default=Path("build/emu/aceptar"))
    ap.add_argument("--paquete", type=Path, help="firmware_packed.dat o firmware.tar que se dice estar probando")
    ap.add_argument("--segundos", type=int, default=180)
    ap.add_argument("--dialogos", type=int, default=4)
    ap.add_argument("--solo-offline", action="store_true")
    ap.add_argument("--json", action="store_true", help="imprime el informe JSON en lugar del resumen")
    a = ap.parse_args()
    a.carpeta = a.carpeta.resolve()      # QEMU arranca con cwd del árbol del emulador: rutas relativas no valen
    a.carpeta.mkdir(parents=True, exist_ok=True)
    informe: dict = {"carpeta": str(a.carpeta), "nand": str(a.nand) if a.nand else None,
                     "paquete": str(a.paquete) if a.paquete else None, "pasos": {}}
    informe["pasos"].update(offline(a.carpeta))
    if a.paquete:
        informe["pasos"]["verifica"] = verifica(a.paquete, a.carpeta)
    if not a.solo_offline:
        if not a.nand:
            ap.error("falta la NAND (o usa --solo-offline)")
        informe["pasos"].update(maquina(a.nand, a.carpeta, a.segundos, a.dialogos))
    informe["veredicto"], informe["causa"] = veredicto(informe["pasos"])
    (a.carpeta / "aceptacion.json").write_text(json.dumps(informe, indent=1, ensure_ascii=False))
    if a.json:
        print(json.dumps(informe, indent=1, ensure_ascii=False))
    else:
        for k, v in informe["pasos"].items():
            print(f"{'PASS' if v.get('ok') else ('BLOQ' if v.get('bloqueado') else 'FAIL')}  {k}")
        print(f"\n{informe['veredicto']} {informe['causa']}".strip())
    return 0 if informe["veredicto"] == "LISTO" else 1


if __name__ == "__main__":
    sys.exit(main())
