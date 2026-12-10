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
`foto` (JPEG en la SD), `funcion_pp` (el PP cambia el JPEG de la misma escena),
`apagado` (apagado limpio).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(RAIZ / "scripts"), str(RAIZ / "scripts/emu")]
sys.path.append(str(RAIZ / "scripts/gui"))   # `base_380`, el resolvedor de la referencia 3.80 (al final: no tapa nada)

import base_380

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


# El `--funciones` del 4.28 **entregado** (`build/cfw428-listo2`): lleva Min.SS además del juego del
# verificador. Medido el 08-12-2026 sobre su `av-cam`: `bionz_de` con este juego lo reproduce byte a byte
# (0 de 11 427 236 distintos) y con el defecto del verificador fallaban justo los bytes de `minss` (149).
FUNCIONES_428 = "film,pp,exfine,nr,fb,minss"


def _juego_de(paquete: Path) -> tuple[str, str]:
    """{a qué tar corresponde: funciones} del `container.json` que deja la build, junto al paquete."""
    for c in (paquete.parent / "container.json",
              paquete.parent.parent / "container.json",
              *sorted(paquete.parent.parent.glob("pkg-*/container.json"))):
        if not c.is_file():
            continue
        try:
            d = json.loads(c.read_text())
        except (OSError, ValueError):
            continue
        if not d.get("funciones"):
            continue
        # Si el paquete es el tar y el container dice cuál es, tienen que ser el mismo: si no, es
        # metadata de otra build y no se usa.
        if (paquete.suffix == ".tar" and d.get("tar_sha256")
                and hashlib.sha256(paquete.read_bytes()).hexdigest() != d["tar_sha256"]):
            continue
        return str(d["funciones"]), f"container.json del paquete: {c}"
    return FUNCIONES_428, (f"el juego del 4.28 entregado ({FUNCIONES_428}): ni el paquete ni su build lo "
                           "declaran (el `container.json` no trae `funciones`)")


def verifica(paquete: Path, carpeta: Path, funciones: str | None = None) -> dict:
    """Bytes del paquete con `verifica_cfw428` (solo si se da el `.dat`/`.tar`).

    El verificador come un `firmware.tar`; si lo que se le pasa es el `.dat` que se entrega, se
    descomprime antes (`e25_05.build_packages.unpack`, el mismo camino que `emu inject`). Sin esto el
    paso moría con `TarError` al interpretar el `.dat` como tar (medido el 07-12-2026 con el 4.28).
    El `--funciones` (G125) **no se pasa a mano**: sale del `container.json` que la build deja junto al
    paquete y, si no lo trae, del juego con el que se construyó el 4.28 entregado (`FUNCIONES_428`). Con
    el defecto del verificador —sin `minss`— el `av-cam` del 4.28 salía distinto por 149 B (medido el
    08-12-2026), así que el verde no puede depender de una bandera. Se deja escrito en el JSON del paso
    qué juego se usó y de dónde salió; `funciones` (el argumento) solo manda si alguien lo fuerza.
    """
    base = RAIZ / "build/cfw425/firmware.tar"
    # `verifica_cfw428` saca de la base 3.80 (`build_cfw_completo.BASE_TAR`) el `av-cam` de origen de
    # los parches. No está versionada (212 MB, deriva de firmware de Sony), pero se rehace en 9 s de
    # los artefactos del 3.38 con `scripts/gui/base_380.py`: se rehace y se sigue; si no hay con qué,
    # el paso queda BLOQUEADO con las rutas exactas.
    referencia = base_380.asegura()
    if referencia is None:
        return {"ok": False, "bloqueado": True, "causa": base_380.causa()}
    juego, de_donde = (funciones, "el argumento `--funciones`") if funciones else _juego_de(paquete)
    temporal = None
    if paquete.suffix == ".dat":
        from e25_05.build_packages import unpack
        temporal = tempfile.TemporaryDirectory(dir=carpeta)
        unpack(paquete, Path(temporal.name))
        paquete = Path(temporal.name) / "firmware.tar"
    if paquete.resolve() == base.resolve():
        # El tar 4.25 es la BASE del CFW, no un CFW: no lleva `libObj.serie` ni el `.uxc` con iconos,
        # así que las comprobaciones que comparan contra un paquete instalado no se pueden dar por
        # buenas ni por malas.  Se dice y se sigue: el paso queda BLOQUEADO, no en rojo.
        return {"ok": False, "bloqueado": True,
                "causa": f"{paquete} es el paquete base 4.25 (la referencia de `verifica`), no un CFW "
                         "instalado: no tiene `libObj.serie` ni el `.uxc` de los iconos"}
    if not base.is_file():
        # El verificador compara contra el paquete base 4.25, que no está en este árbol ni en el
        # archivo del SSD: sin él no se puede decir ni sí ni no.
        return {"ok": False, "bloqueado": True,
                "causa": f"falta el paquete base para verificar: {base} (no está en el repo ni en "
                         "a6000-archivo/build)"}
    orden = [PY, "scripts/gui/verifica_cfw428.py", str(paquete), "--rapido",
             "--json", str(carpeta / "verifica.json"), "--funciones", juego]
    r = subprocess.run(orden, check=False, cwd=RAIZ, capture_output=True, text=True,
                       timeout=1800)
    if temporal is not None:
        temporal.cleanup()
    d = {}
    if (carpeta / "verifica.json").is_file():
        d = json.loads((carpeta / "verifica.json").read_text())
    fallos = sorted(k for k, v in d.items() if v is False)
    ok = r.returncode == 0 and not fallos
    comprobaciones = len([k for k, v in d.items() if isinstance(v, bool)])
    return {"ok": ok, "detalle": f"{comprobaciones} comprobaciones, todo_ok" if ok
            else (fallos or (r.stdout + r.stderr)[-200:]),
            "funciones": juego, "funciones_de": de_donde,
            "base_380": f"{referencia} ({base_380.SHA256_BASE[:16]}…)"}


def maquina(nand: Path, carpeta: Path, segundos: int = 180, dialogos: int = 4) -> dict:
    import camara as C
    import completa as K
    import pp
    from diff_boottime import BT_PA, TAM  # type: ignore[import-not-found]

    carpeta.mkdir(parents=True, exist_ok=True)
    sd = carpeta / "sd.img"
    copia = carpeta / "camara.nand"
    shutil.copyfile(nand, copia)
    K.sd_crea(sd)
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
        boottime = s.memoria(BT_PA, TAM)
        pasos["arranque"] = {"ok": any("init (1)" in ln for ln in klog) or bool(s.ulog()),
                             "init_en_el_anillo": any("init (1)" in ln for ln in klog),
                             "ulog": len(s.ulog()), "klog_lineas": len(klog),
                             "factor_termico_observado": bool(re.search(rb"add_off_factor: 0x0*13\b", boottime))}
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
        def despierta(tope: int = 180) -> str:
            """Espera a que la pantalla vuelva y, si hay aviso, lo cierra.

            Medido el 06-12 en `runs/acept-pp{3,4}`: **después de cada foto la cámara se queda con la
            pantalla en negro ~2 min** y en ese rato las teclas no hacen nada (el segundo disparo no
            deja fichero y `f`/`m` tampoco responden; el `apagado` sí es limpio). Con la pantalla en
            negro se pierde todo lo que se pulse, así que se espera aquí, con tope de reloj, en vez de
            pulsar a ciegas. El monitor apagado (D-24) es una imagen **uniforme** (973 B, brillo 0), no
            la pantalla de disparo de escena oscura (~19 KB, brillo ~10): por eso se corta con
            `negra()` y se anota el brillo de cada espera.
            """
            fin, brillos = time.time() + tope, []
            while time.time() < fin:
                png = s.captura(carpeta / "espera.png")
                b = K.brillo(png)
                brillos.append(b)
                if not K.negra(png):
                    break
                s.hmp("system_wakeup")
                time.sleep(3)
            pantallas = pasos.setdefault("pantallas", {"ok": True, "despertares": []})
            pantallas["despertares"].append({"brillos": brillos[-6:], "pc": s.pc(0),
                                             "klog": (s.klog() or [""])[-1][:80]})
            if K.dialogo(s.captura(carpeta / "aviso.png")):
                C.listo(s, carpeta, dialogos=0, tope=10, espera=2)
                return "aviso"
            return "pantalla"

        png = s.captura(carpeta / "pantalla.png")
        pasos["ui"] = {"ok": not K.negra(png), "pantalla": str(png), "bytes": png.stat().st_size}
        pasos["estado"] = {"ok": True, "leido": C.estado(s, png)}      # lectura, no interpretación
        antes = K.sd_fotos(sd)      # nombre **y** tamaño: la tarjeta trae ya la foto del formateo (C-08)
        fotos: list[str] = []
        # El primer disparo tras un rato de inactividad se lo come el invitado (medido el 07-12 en
        # `build-acept184b`: la tecla no deja fichero y la siguiente sí), así que se reintenta antes de
        # dar el paso por rojo: 3 pulsaciones separadas 20 s.
        for intento in range(3):
            if intento:
                despierta()
            s.tecla("spc", 1500)
            for _ in range(6):
                time.sleep(10)
                fotos = K.sd_nuevas(antes, K.sd_fotos(sd))
                if fotos:
                    break
            if fotos:
                break
        pasos["foto"] = {"ok": bool(fotos), "ficheros": fotos, "segundos": segundos}
        # PRIMERA VEZ: con el reloj perdido (como una cámara recién instalada) la cámara **pide la
        # fecha**. Es fiel y es lo que D-28/D-33 dejaron medido: no es un fallo del modelo.
        primera = carpeta / "primera-vez"
        primera.mkdir(exist_ok=True)
        copia1 = primera / "p.nand"
        subprocess.run(["cp", "--reflink=auto", str(nand), str(copia1)], check=True)
        s1 = K.Sesion(copia1, primera / "vm", sd=K.sd_crea(primera / "sd.img"))
        try:
            fin, visto = time.time() + 150, False
            while time.time() < fin and not visto:
                time.sleep(5)
                visto = K.dialogo(s1.captura(primera / "aviso.png"))
            pasos["primera_vez"] = {"ok": visto, "detalle": "con el reloj perdido pide área/fecha/hora"}
        finally:
            s1.para()
        # La tarjeta emulada tiene que quedar como la de la cámara: el JPEG y **ceros** hasta el tamaño
        # declarado (múltiplo de 32 768). El invitado del emulador vuelca en la cola restos de su búfer
        # (D-27), así que se sanea aquí y se informa de lo que se cambió.
        cola = K.sd_sana_colas(sd) if fotos else []
        # verde solo si, tras el saneado, ya no queda nada que sanear (se relee la tarjeta)
        pasos["cola"] = {"ok": bool(cola) and not any(K.sd_cola_ceros(sd, c["ruta"])["cambiada"] for c in cola),
                         "ficheros": cola,
                         "detalle": "la cola del JPEG queda a ceros, como en la cámara (C-19)"}
        # EFECTO DE UNA FUNCIÓN DEL CFW SOBRE LA FOTO. Los selectores del Backup prueban que la función
        # está *puesta*; esto prueba que **manda**: se cambia el Picture Profile en la copia de RAM del
        # Backup (propiedad `backup`, parche 181: el mismo byte que escribe la interfaz, con su checksum),
        # se comprueba leyéndolo y se repite la misma escena. JPEG distinto = el ajuste llega al encoder.
        paso_pp: dict = {"ok": False, "bloqueado": True}
        paso_pp["pantalla_antes_de_pp"] = despierta()
        if fotos:
            lector = C.lector_backup(s)
            actual = C.backup(s, 0x107031C, lector=lector)
            perfil, nuevo = pp.otro(actual)   # PP1…PP9 = 00…08, Off = 09, PP10 = 0A (medido en la cámara)
            # REGISTRO VIGILADO (D-08). El Picture Profile no llega al JPEG de dos formas distintas y
            # conviene no confundirlas: el invitado puede **no reprogramar el ISP** (su cargador del
            # PP, `av-cam+0x327494`, arma un mensaje 0x4066 que este arnés no dispara) o puede
            # reprogramarlo y el modelo del codificador no mirarlo (pinta el fotograma desde su propia
            # fuente). Se vigila la curva de tono del CamCore: 96 palabras en `0xF3215300`, que el
            # invitado deja escritas al arrancar (medido el 08-12-2026, `runs/d08-isp2`).
            def tono_isp() -> list[int]:
                # las tres unidades del ISP (10-12-2026, parche 213): la tabla que el invitado deja escrita
                # va a `0xF3015300` y `0xF3115300` (0x43B67414 copia 0x180 B a base+0x15300 con base
                # 0xF3000000 y 0xF3100000); `0xF3215300` solo se rellena en otras sesiones
                return [w for a in ("f3015300", "f3115300", "f3215300")
                        for w in C.lee_xp(s.hmp(f"xp /96xw 0x{a}"), 96)]
            isp_antes = tono_isp()
            antes2 = K.sd_fotos(sd)
            puesto = C.pon_en_ram(s, 0x107031C, nuevo)
            leido = C.backup(s, 0x107031C)
            fotos2: list[str] = []
            if puesto and leido == nuevo:
                s.tecla("spc", 1500)      # el disparo, con el ajuste ya puesto
                for _ in range(18):
                    time.sleep(10)
                    fotos2 = K.sd_nuevas(antes2, K.sd_fotos(sd))
                    if fotos2:
                        break
            jpeg = {}
            for etiqueta, fichero in (("base", fotos[0]), ("tras", fotos2[0] if fotos2 else None)):
                if not fichero:
                    continue
                datos = K.sd_lee(sd, fichero)
                jpeg[etiqueta] = {"fichero": fichero, "bytes": len(datos),
                                  "sha": hashlib.sha256(datos).hexdigest()[:16],
                                  "eoi": datos[-2:].hex(), **C.huella_jpeg(datos)}
            distintas = bool(jpeg.get("base") and jpeg.get("tras")
                             and jpeg["base"].get("pixeles") != jpeg["tras"].get("pixeles"))
            # Si los píxeles no cambian, el emulador **no puede** demostrar el efecto: el ISP es
            # sintético (D-08) y el ajuste solo llega al EXIF. Se dice BLOQUEADO, no verde. El volcado
            # del ISP dice **dónde** se pierde: si el invitado no movió la curva de tono, el eslabón
            # que falta es suyo (el mensaje 0x4066 que no se envía); si la movió, el que no mira es el
            # modelo del codificador.
            sin_efecto = bool(jpeg.get("base") and jpeg.get("tras")) and not distintas
            isp_despues = tono_isp()
            isp = {"pa": ["0xf3015300", "0xf3115300", "0xf3215300"], "palabras": 96,
                   "antes": hashlib.sha256(str(isp_antes).encode()).hexdigest()[:16],
                   "despues": hashlib.sha256(str(isp_despues).encode()).hexdigest()[:16],
                   "cambia": isp_antes != isp_despues, "leidas": len(isp_antes), "muestra": isp_antes[:6]}
            causa = None
            if not distintas:
                if not sin_efecto:
                    causa = "no se pudo disparar la segunda foto"
                elif not isp["cambia"]:
                    causa = ("los píxeles no cambian y el invitado no reescribió la curva de tono del ISP "
                             f"({len(isp_antes)} palabras en 0xF3215300): el cambio del Backup no llega a "
                             "av-cam (D-08); falta el mensaje 0x4066 del cargador del PP")
                else:
                    causa = ("el invitado sí reescribió la curva de tono del ISP y los píxeles siguen "
                             "iguales: el modelo del codificador pinta su propio fotograma (D-08)")
            paso_pp = {"ok": bool(distintas), "bloqueado": actual is None or sin_efecto,
                       "pp_etiqueta_antes": pp.nombre(actual), "pp_etiqueta_puesta": perfil,
                       "pp_antes": actual.hex() if actual is not None else None,
                       "pp_puesto": nuevo.hex(), "pp_leido": leido.hex() if isinstance(leido, bytes) else leido,
                       "fotos": fotos2, "jpeg": jpeg, "distintas": distintas, "isp": isp, "causa": causa}
        pasos["funcion_pp"] = paso_pp
        # Fn: desde la vista en vivo `f` abre la rejilla (medido el 06-12, `runs/fn-vivo`): la celda
        # seleccionada se lee por el naranja de la rejilla (`celda_resaltada`, la del flash = 1) y `ret` cierra.
        despierta()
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
            # Criterio de estado, no de píxel: la rejilla de Fn pinta el marco naranja de la celda
            # seleccionada (`celda_resaltada`), así que «cerrada» = ese marco ya no está. Comparar la
            # firma con la vista en vivo fallaba cuando la pantalla aún se estaba pintando (medido el
            # 06-12 en `runs/acept-func`: `menu` quedaba bloqueado con la rejilla ya cerrada).
            if C.celda_resaltada(s.captura(carpeta / "tras-fn.png")) is None:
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
                             "pp": e_menu["backup"].get("0x107031C"),
                             "backup": e_menu["backup"]}
        # LAS FUNCIONES DEL CFW, por lo que el emulador puede atestiguar de verdad: que estén **puestas
        # en la cámara que corre** (gancho en RAM y selectores del Backup), no que se hayan recorrido
        # por el menú. El gancho de Focus Bracket es un `bl` Thumb-2 en `0x438C6F68`
        # (`Stage_EncodeJpeg_MainYC`): en el original salta a `0x438C6D30` y con la build de Film al
        # envoltorio de la zona del parche. Los selectores se leen del Backup de la RAM.
        # Se lee el Backup aquí, no del paso `menu`: si el menú se bloquea, las funciones no pueden
        # quedarse sin medir por arrastre.
        lector = C.lector_backup(s)
        bytes_gancho = s.memoria(0x438C6F68, 4)
        gancho = C.bl_thumb(bytes_gancho, 0x438C6F68)
        funciones = {
            "gancho_focus_bracket": f"0x{gancho:08X}" if gancho else None,
            "bytes_0x438C6F68": bytes_gancho.hex(),
            "pp": C.backup(s, 0x107031C, lector=lector),
            "film_kodak": C.backup(s, 0x1070210, lector=lector),
            "nr": C.backup(s, 0x1070107, lector=lector),
        }
        for k in ("pp", "film_kodak", "nr"):
            if isinstance(funciones[k], bytes):
                funciones[k] = funciones[k].hex()
        # El gancho se informa, pero no decide: `0x438C6F68` es la dirección medida en la build de Film
        # de G57 y en el 4.28 esa página puede estar a cero (medido el 06-12: `00000000`). Lo que sí
        # prueba que las funciones del CFW están *puestas* es que sus selectores existan en el Backup de
        # la cámara en marcha (y `nr` es de Sony, así que también valida el lector).
        puestos = all(funciones[k] is not None for k in ("pp", "film_kodak", "nr"))
        pasos["funciones"] = {
            "ok": puestos,
            "bloqueado": not puestos,
            "detalle": funciones,
            "ids": list(IDS_OFICIALES),
            "causa": None if puestos else "sin gancho de Focus Bracket ni selector de PP en la cámara en marcha",
            # Lo que sigue sin medirse con una orden: la **ruta de UI** hasta la fila de cada función y
            # el efecto de cada una sobre el JPEG. Se nombra para no darlo por probado.
            "pendiente_de_ui": list(IDS_OFICIALES),
        }
        apagado = bool(s.apaga())
        pasos["apagado"] = {"ok": apagado,
                            # si no se apaga, se guarda la prueba de dónde se quedó (no se adivina)
                            "estado_vm": [ln.strip() for ln in s.hmp("info status").splitlines() if "status" in ln],
                            "pantalla": str(s.captura(carpeta / "antes-de-apagar.png")) if not apagado else None}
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
    ap.add_argument("--funciones", help="solo para forzar el juego: por defecto sale del container.json del "
                                        "paquete y, si no lo trae, del que se usó para el 4.28 entregado "
                                        "(film,pp,exfine,nr,fb,minss)")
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
        informe["pasos"]["verifica"] = verifica(a.paquete, a.carpeta, a.funciones)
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
