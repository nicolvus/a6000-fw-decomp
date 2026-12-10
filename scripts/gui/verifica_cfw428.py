#!/usr/bin/env python3
"""SA-6 — verificador por bytes del CFW 4.28 sobre la base `build/cfw425/firmware.tar` (el 4.27 instalado).

Comprueba, y **falla** si algo se sale de ahí:

* de los miembros del tar solo cambian `nflasha3`, `nflasha15` y `part_image.sum`, y sus sumas cuadran;
* el `av-cam` del paquete es **exactamente** el que produce el comando documentado
  (`build_cfw_film.py --version 4.28 --funciones film,pp,exfine,nr,fb --iconos --serie-fb`);
* cada parche de `av-cam` (PP del núcleo, Film, NR, Focus Bracket) está byte a byte, **no se solapa** con
  los otros y sus cuevas caen en `ZONA_G18` sin pisarse;
* el motor de grano de FILM-16 (con `grano` en `--funciones`) está donde toca y **no** lleva ganchos: los cuatro sitios de la
  curva de Film y el `0x438C6F68` siguen de fábrica (la resolución del plano Y seguía sin verificar al entregar);
* **no** va el núcleo ISO ni el *opengate* (bucle de reinicios de G105-B / lo que no lleva el 4.28), y con `og`
  fuera de `FUNC` los dos ganchos de OpenGate tienen que ser los de fábrica y sus cuevas estar a cero;
* el `libObj.so` lleva los tres arreglos de `libObj` (eco, PP y el motor de serie de Focus Bracket) con
  los ganchos puestos, la cueva de la serie escrita y **sin solapes** con la del eco, la del PP y la de g61;
* el `image_cmn_169.uxc` que viaja es el **aprobado por el emulador** (SHA-256 de
  `analysis/gui/f4-iconos/emulador-aprobado.json`, la lista blanca de `reempaqueta_cfw.py`), es sustitución
  en su sitio del de Sony y su esqueleto y su conformidad no delatan nada;
* dentro de `/usr` solo cambian los ficheros previstos (`debugfs rdump` + comparación por ruta) y
  cambian los tres que traen los arreglos: `libObj.so` (F2), `viewUnified2.so` (F1/F3) e `image_cmn_169.uxc` (F4);
* con `--reconstruye`, además, cada fichero de `/usr` es byte a byte el que produce el comando.

Uso: verifica_cfw428.py TAR_FINAL [TAR_BASE] [--rapido] [--reconstruye] [--json SALIDA]
Sale 0 solo si todo pasa.
"""
from __future__ import annotations

import argparse
import fnmatch
import hashlib
import itertools
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _d in ("scripts/gui", "scripts", "scripts/lut", "scripts/g57"):
    sys.path.insert(0, str(ROOT / _d))

import avcam_dinamico as D
import base_380
import build_cfw_completo as C
import build_cfw_film as F
import build_package_wbi_propio as P
import focus_bracket_patch as FBK
import focus_bracket_serie as FBS
import patch_libobj_eco
import patch_libobj_ppeco
import reempaqueta_cfw as R
import uxc_imagenes
from e25_27 import build, fatimg, sums, tarball, tpzl

FUNC = frozenset({"film", "pp", "exfine", "nr", "fb"})      # lo que lleva el 4.28 y nada más
N3, N15 = build.NFLASHA3, "0700_part_image/dev/nflasha15"
BASE_POR_DEFECTO = ROOT / "build/cfw425/firmware.tar"
UXC = "share/app/image_cmn_169.uxc"
BLOQUE = 4096

# Los tres ficheros que TIENEN que cambiar (cada arreglo que va en el paquete deja el suyo):
OBLIGATORIOS = ("lib/libObj.so", "lib/viewUnified2.so", UXC)   # F2 (serie), F1+F3 (pids y grano), F4 (iconos)

# Lo único que puede cambiar dentro de /usr en el 4.28 (y por qué):
PREVISTOS = {
    "bin/s_start_android.sh": "una línea de arranque del vigilante del de-squeeze (G127)",
    "lib/libObj.so": "serie de Focus Bracket (F2) sobre eco y PP de la base",
    "lib/viewUnified2.so": "userland de Film, tabla de grano 0/20/50/100 (F3) y pids PP como lista (F1)",
    "lib/CautionConfig.so": "«Extra fine» en Calidad y «OFF (total)» de High ISO NR",
    "lib/libmprctrl.so": "tamaños de Extra fine a 0 en la A6000",
    "lib/viewUnified4.so": "páginas del menú de PP",
    "lib/viewUnified7.so": "páginas del menú de PP",
    "share/app/string_*.uxc": "«OFF (total)» en los 25 idiomas",
    UXC: "iconos de Film y del selector PP (F4), sustitución en su sitio",
}


# --------------------------------------------------------------------- utilidades

def miembros(tar: Path) -> dict[str, bytes]:
    """{nombre: bytes} de los miembros de un `firmware.tar`."""
    return {e.name: e.data for e in tarball.parse(Path(tar).read_bytes())[0]}


def avcam(nflasha3: bytes) -> bytes:
    """El `av-cam.bin` que viaja dentro de `nflasha3` (FAT16 dentro del TPZL)."""
    return fatimg.Fat16.parse(tpzl.TpzlImage.parse(nflasha3).decompressed()).read(build.AVCAM_NAME)


def ext2(particion: bytes) -> bytes:
    """La imagen ext2 de una partición TPZL de `/usr`, descomprimida."""
    return tpzl.TpzlImage.parse(particion).decompressed()


def trozos(a: bytes, b: bytes) -> set[int]:
    """Índices de byte que cambian entre `a` y `b` (mismo tamaño)."""
    assert len(a) == len(b), (len(a), len(b))
    return {i for i in range(len(a)) if a[i] != b[i]}


def intervalos(offs: set[int]) -> list[tuple[int, int]]:
    """Conjunto de offsets → intervalos [ini, fin) ordenados y pegados."""
    out: list[list[int]] = []
    for i in sorted(offs):
        if out and i == out[-1][1]:
            out[-1][1] = i + 1
        else:
            out.append([i, i + 1])
    return [(a, b) for a, b in out]


def solape(uno, otro) -> set[int]:
    """Bytes que caen en los dos conjuntos (`range` o `set`)."""
    return set(uno) & set(otro)


def pares_solapados(*conjuntos) -> list[str]:
    """Pares (por índice) de conjuntos que se solapan."""
    return [f"{i}~{j}" for i, j in itertools.combinations(range(len(conjuntos)), 2)
            if solape(conjuntos[i], conjuntos[j])]


def previsto(ruta: str) -> str | None:
    """Patrón de la lista blanca que cubre una ruta de `/usr` (`None` si no está prevista)."""
    limpia = ruta.lstrip("/")
    for pat in PREVISTOS:
        if limpia == pat or fnmatch.fnmatch(limpia, pat):
            return pat
    return None


# --------------------------------------------------------------------- /usr

def arbol_usr(particion: bytes, destino: Path) -> dict[str, bytes]:
    """Árbol de `/usr` volcado con `debugfs rdump`: {ruta: bytes} de los ficheros regulares.

    `build_nflasha15` rehace el ext2 fichero a fichero, así que la disposición de bloques **no** es
    comparable (2535 bloques distintos y 2511 de metadatos en el 4.28): lo que se compara es el contenido
    por ruta, que es lo que viaja a la cámara.
    """
    destino = Path(destino)
    destino.mkdir(parents=True, exist_ok=True)
    img = destino / "usr.ext2"
    img.write_bytes(ext2(particion))
    raiz = destino / "arbol"
    raiz.mkdir(parents=True, exist_ok=True)
    subprocess.run(["debugfs", "-R", f"rdump / {raiz}", str(img)], check=False, capture_output=True, text=True)
    return {"/" + str(f.relative_to(raiz)): f.read_bytes()
            for f in raiz.rglob("*") if f.is_file() and not f.is_symlink()}


def cambian(base: dict[str, bytes], final: dict[str, bytes]) -> dict:
    """Ficheros que cambian, que se añaden y que desaparecen entre dos árboles de `/usr`."""
    return {"cambiados": sorted(k for k in base if k in final and base[k] != final[k]),
            "nuevos": sorted(set(final) - set(base)),
            "borrados": sorted(set(base) - set(final)),
            "ficheros": len(base), "ficheros_final": len(final)}


# --------------------------------------------------------------------- comprobaciones

def opengate_checks(nuevo: bytes) -> dict:
    """G125 — estado del OpenGate **por bytes** en el `av-cam` del paquete, y que sea el que toca.

    El ajuste son dos ganchos (A1 `tbb` del aspecto `0x4354ab06`, C2 `ldrb` del modo de sensor `0x437937c2`) a dos cuevas de
    `ZONA_G18`. Si la build no lo lleva (`"og"` fuera de `FUNC`) los ganchos tienen que ser los de fábrica y las cuevas estar a
    cero; si lo lleva, al revés. Las cuevas no pueden pisar Film, NR ni las dos de Focus Bracket.
    """
    base = F.og_avcam_patch.BASE
    quiere = "og" in FUNC
    sitios = {f"{va:#x}": ("parcheado" if bytes(nuevo[va - base:va - base + 4]) == nueva else
                           "fábrica" if bytes(nuevo[va - base:va - base + 4]) == orig else "otra cosa")
              for va, orig, nueva in F.og_avcam_patch.sitios()}
    cuevas = {f"{va:#x}": ("escrita" if bytes(nuevo[va - base:va - base + len(c)]) == c else
                           "ceros" if not any(nuevo[va - base:va - base + len(c)]) else "otra cosa")
              for va, c in F.og_avcam_patch.cuevas()}
    puesto = set(sitios.values()) == {"parcheado"} and set(cuevas.values()) == {"escrita"}
    limpio = set(sitios.values()) == {"fábrica"} and set(cuevas.values()) == {"ceros"}
    propia = [range(va - base, va - base + len(c)) for va, c in F.og_avcam_patch.cuevas()]
    otras = [range(F.film_patch.CELDA - base, F.film_patch.CELDA - base + 0x2D0),
             range(F.nr_avcam_patch.CUEVA - base, F.nr_avcam_patch.CUEVA - base + 0x100),
             range(FBK.CAVE - base, FBK.CAVE_END - base),
             range(FBK.ENVOLTORIO - base, FBK.ENVOLTORIO_FIN - base)]
    zona = range(D.ZONA_G18[0] - base, D.ZONA_G18[1] - base)
    return {"avcam.opengate_esperado": "sí" if quiere else "no", "avcam.opengate_sitios": sitios,
            "avcam.opengate_cuevas": cuevas,
            "avcam.opengate_coherente": (puesto if quiere else limpio),
            "avcam.opengate_cuevas_en_zona_g18": all(not (set(c) - set(zona)) for c in propia),
            "avcam.opengate_sin_solape": not any(solape(a, b) for a in propia for b in otras)}


def avcam_checks(nuevo: bytes, base425: bytes) -> dict:
    """`av-cam`: pipeline exacto del comando, cada parche byte a byte y cero solapes."""
    orig = avcam(miembros(C.BASE_TAR)[N3])          # 3.80 CFW (3.38 + tres estados): el origen de los parches
    F._reubica_fb()                                 # cuevas de Focus Bracket en ZONA_G18, como en la build
    d0 = orig
    d1 = F.build_base_pp.bionz_cfw(d0)              # PP del núcleo (+ Silent calibrado, S-Log3, B/N, Hi-Light)
    d2 = F.film_patch.apply_bytes(d1)               # Film (LUT + curva)
    d3 = F.iso_avcam_patch.apply_bytes(d2)          # ISO: NO va (rama aparte, solo para sus bytes)
    d4 = F.og_avcam_patch.apply_bytes(d2)           # opengate (C2+A1): sólo si la build lo lleva
    con_og = d4 if "og" in FUNC else d2             # el resto de parches se aplican sobre lo que lleva la build
    d5 = F.nr_avcam_patch.apply_bytes(con_og)[0]    # NR «OFF (total)»
    d6 = F.focus_bracket_patch.apply_bytes(d5)      # Focus Bracket (paso de enfoque)
    d6 = F.min_ss_patch.apply_bytes(d6) if "minss" in FUNC else d6   # F5: Min.SS (velocidad mínima en A)
    d7 = F.grano_avcam_patch.apply_bytes(d6) if "grano" in FUNC else d6   # FILM-16: motor de grano (sin gancho)
    esperado = F.bionz_de(FUNC)(orig)
    nombres = ("pp", "film", "og", "nr", "fb", "grano")
    t_pp, t_film = trozos(d0, d1), trozos(d1, d2)
    t_iso, t_og = trozos(d2, d3), trozos(d2, d4)
    t_nr, t_fb = trozos(con_og, d5), trozos(d5, d6)
    t_grano = trozos(d6, d7)
    idx = (t_pp, t_film, t_og, t_nr, t_fb, t_grano)
    r = {
        "avcam.mismo_tamano": len(nuevo) == len(orig),
        "avcam.pipeline_igual_al_comando": d7 == esperado,
        "avcam.bytes_en_el_paquete": nuevo == esperado,
        "avcam.bytes_cambiados_vs_4_27": sum(1 for a, b in zip(base425, nuevo) if a != b),
        "avcam.parches": {n: len(t) for n, t in zip(nombres, idx)},
        "avcam.solapes": pares_solapados(*idx),
        "avcam.coincide_con_iso": sum(1 for i in t_iso if nuevo[i] == d3[i]),
        "avcam.coincide_con_og": sum(1 for i in t_og if nuevo[i] == d4[i]),
    }
    r["avcam.sin_solapes"] = not r["avcam.solapes"]
    r["avcam.sin_nucleo_iso"] = not all(nuevo[i] == d3[i] for i in t_iso)
    og_dentro = all(nuevo[i] == d4[i] for i in t_og)
    r["avcam.sin_opengate"] = (og_dentro if "og" in FUNC else not og_dentro)   # según lo que declare la build
    base = FBK.BASE
    assert F.film_patch.BASE == F.nr_avcam_patch.BASE == FBK.BASE == base, "bases de los parches de av-cam distintas"
    cuevas = {
        "film": range(F.film_patch.CELDA - base, F.film_patch.CELDA - base + 0x2D0),
        "nr": range(F.nr_avcam_patch.CUEVA - base, F.nr_avcam_patch.CUEVA - base + 0x100),
        "fb_paso": range(FBK.CAVE - base, FBK.CAVE_END - base),
        "fb_envoltorio": range(FBK.ENVOLTORIO - base, FBK.ENVOLTORIO_FIN - base),
        "grano": range(F.grano_avcam_patch.TABLA_GRANO - base, F.grano_avcam_patch.CELDA + 4 - base),
    }
    r["avcam.cuevas"] = {k: [hex(base + v.start), hex(base + v.stop)] for k, v in cuevas.items()}
    r["avcam.cuevas_sin_solape"] = not any(solape(a, b) for a, b in itertools.combinations(cuevas.values(), 2))
    zona = range(D.ZONA_G18[0] - base, D.ZONA_G18[1] - base)
    r["avcam.cuevas_en_zona_g18"] = all(not (set(v) - set(zona)) for v in cuevas.values())
    r["avcam.cuevas_escritas"] = {k: bool(set(v) & set().union(*idx)) for k, v in cuevas.items()}
    r.update(opengate_checks(nuevo))                 # G125: el OpenGate, byte a byte y sin solapes
    r.update(grano_checks(nuevo, d6))                # FILM-16: el motor de grano, su sitio y la ausencia de ganchos
    return r


def grano_checks(nuevo: bytes, antes: bytes) -> dict:
    """FILM-16: el motor de grano va en `ZONA_G18`, dentro de su ventana, y **no** pone ganchos.

    Con `grano` en `--funciones` la ventana (tabla + cueva + celda) tiene que estar escrita y el parche **no puede tocar** ninguno de
    los cinco ganchos que llevan a la ruta de la imagen (los cuatro `SITIOS_T` de Film y el del JPEG `0x438C6F68`, que en las builds
    con Focus Bracket es el envoltorio de fb): se comparan con `antes`, la cadena justo antes del grano. Sin `grano`, la ventana
    tiene que seguir a cero. El enganche por píxel no está resuelto (`reports/grano-f3-avcam-20261204.md` §2).
    """
    GR = F.grano_avcam_patch
    base = D.BASE
    quiere = "grano" in FUNC
    ventana = range(GR.TABLA_GRANO - base, GR.CELDA + 4 - base)
    dentro = not (set(ventana) - set(range(D.ZONA_G18[0] - base, D.ZONA_G18[1] - base)))
    escrito = any(nuevo[i] for i in ventana)
    sitios = tuple(F.film_patch.SITIOS_T) + (0x438C6F68,)
    return {
        "grano.en_zona_g18": dentro,
        "grano.ventana_escrita": escrito if quiere else not escrito,
        "grano.sin_ganchos": all(nuevo[h - base:h - base + 4] == antes[h - base:h - base + 4] for h in sitios),
        "grano.funciones_conocidas": {"og", "grano"} <= set(F.FUNCIONES) and set(FUNC) <= set(F.FUNCIONES),
    }


def libobj_checks(part_base: bytes, part_final: bytes) -> dict:
    """`libObj.so` del 4.28 = el del 4.27 **más** el motor de serie de Focus Bracket, y nada más.

    Los arreglos de eco y PP ya venían en la base; el de F2 (`focus_bracket_serie`) se aplica encima. Se
    comprueba byte a byte contra `apply_bytes` del base, que los ganchos apuntan a la cueva, que la cueva está
    escrita dentro de la función muerta y que no se pisa con las otras cuevas del `libObj` (eco, PP y g61).
    """
    previo = R.fichero(part_base, "lib/libObj.so")
    nuevo = R.fichero(part_final, "lib/libObj.so")
    esperado = FBS.apply_bytes(previo)
    t_serie = trozos(previo, nuevo)
    cueva = range(FBS.CAVE, FBS.CAVE_FIN)
    g61 = range(0x2648D8, 0x2648D8 + 0x500)                     # cueva del intervalómetro de g61: no va en el 4.28
    eco = {s[0] for s in patch_libobj_eco.SITES}
    pp = range(patch_libobj_ppeco.CAVE_VA, patch_libobj_ppeco.CAVE_VA + 0x100)
    disparos = {hex(a): nuevo[a:a + 4] == FBS.bl(a, FBS.CAVE) for a, _ in FBS.DISPARO}
    r = {
        "libObj.sha256": hashlib.sha256(nuevo).hexdigest(),
        "libObj.bytes": len(nuevo),
        "libObj.mismo_tamano": len(nuevo) == len(previo),
        "libObj.solo_la_serie": nuevo == esperado,
        "libObj.bytes_de_la_serie": len(t_serie),
        "libObj.cueva_serie": [hex(FBS.CAVE), hex(FBS.CAVE_FIN)],
        "libObj.cueva_serie_dentro_de_la_funcion_muerta": FBS.CAVE >= 0x2648D8 and FBS.CAVE_FIN <= 0x2648D8 + 0x9D4,
        "libObj.cueva_serie_escrita": nuevo[FBS.CAVE:FBS.CAVE + 4] != previo[FBS.CAVE:FBS.CAVE + 4],
        "libObj.celda": hex(FBS.CELDA),
        "libObj.celda_en_bss": 0x10E2BD0 <= FBS.CELDA and FBS.CELDA + 8 <= 0x10E3000,   # cola libre de la página del .bss
        "libObj.cueva_serie_sin_solape_con_eco": not solape(cueva, eco),
        "libObj.cueva_serie_sin_solape_con_pp": not solape(cueva, pp),
        "libObj.cueva_serie_sin_solape_con_g61": not solape(cueva, g61),
        "libObj.byte_de_la_serie_fuera_de_eco_pp_g61": not solape(t_serie, eco | set(pp) | set(g61)),
    }
    r["libObj.serie"] = all(disparos.values()) and r["libObj.cueva_serie_escrita"] and r["libObj.solo_la_serie"]
    r["libObj.sin_solapes"] = not any(not v for k, v in r.items() if "sin_solape" in k or "fuera_de" in k)
    return r


def uxc_checks(part15: bytes) -> dict:
    """El `.uxc` de imágenes es el aprobado por el emulador y es sustitución en su sitio del de Sony."""
    nuevo = R.fichero(part15, UXC)
    original = (P.FW / "firmware.tar_unpacked" / (N15 + "_unpacked_unpacked") / UXC).read_bytes()
    sha = hashlib.sha256(nuevo).hexdigest()
    sello = R.aprobados().get(UXC, {})
    r = {
        "uxc.sha256": sha,
        "uxc.aprobado": sello.get("sha256"),
        "uxc.en_la_lista_blanca": sello.get("sha256") == sha,
        "uxc.mismo_tamano": len(nuevo) == len(original),
        "uxc.esqueleto_vacio": uxc_imagenes.esqueleto(nuevo, original) == [],
        "uxc.conformidad_vacia": uxc_imagenes.conformidad(nuevo) == [],
        "uxc.distinto_del_de_sony": nuevo != original,
    }
    r["uxc.ok"] = all(r[k] for k in ("uxc.en_la_lista_blanca", "uxc.mismo_tamano", "uxc.esqueleto_vacio",
                                     "uxc.conformidad_vacia", "uxc.distinto_del_de_sony"))
    return r


def usr_checks(part_base: bytes, part_final: bytes, completo: bool = True) -> dict:
    """Dentro de `/usr` solo cambian los ficheros de la lista prevista, y de esos cambia lo esperado."""
    if not completo:
        return {}
    with tempfile.TemporaryDirectory(prefix="usr-diff-") as t:
        a = arbol_usr(part_base, Path(t) / "base")
        b = arbol_usr(part_final, Path(t) / "final")
    d = cambian(a, b)
    fuera = [x for x in d["cambiados"] + d["nuevos"] + d["borrados"] if previsto(x) is None]
    cubiertos = {previsto(x) for x in d["cambiados"] if previsto(x)}
    r = {
        "usr.ficheros": d["ficheros"],
        "usr.ficheros_final": d["ficheros_final"],
        "usr.cambiados": d["cambiados"],
        "usr.nuevos": d["nuevos"],
        "usr.borrados": d["borrados"],
        "usr.fuera_de_lo_previsto": fuera,
        "usr.previstos_que_no_cambian": sorted(set(PREVISTOS) - cubiertos),
        "usr.obligatorios": {x: "/" + x in d["cambiados"] for x in OBLIGATORIOS},
    }
    r["usr.solo_lo_previsto"] = not fuera and not d["nuevos"] and not d["borrados"]
    r["usr.obligatorios_cambian"] = all(r["usr.obligatorios"].values())
    return r


def dat_checks(dat: Path, final: Path) -> dict:
    """El `.dat` que se entrega descomprime al **mismo** `firmware.tar` que se ha verificado.

    Lo que se instala es el `.dat`, no el tar: si el empaquetado de Sony añadiera o quitara algo, esto lo
    canta. (El `.fdat` es el mismo paquete con la cabecera del actualizador que lo pide así.)
    """
    from e25_05.build_packages import unpack
    with tempfile.TemporaryDirectory() as t:
        unpack(Path(dat), Path(t))
        m = miembros(Path(t) / "firmware.tar")
    return {"dat.sha256": hashlib.sha256(Path(dat).read_bytes()).hexdigest(),
            "dat.miembros": len(m),
            "dat.igual_al_tar": m == miembros(final)}


def compara_files(part15: bytes, files: Path) -> dict:
    """Cada fichero que el comando deja en `files/` es byte a byte el que viaja dentro de `/usr`."""
    man = json.loads((Path(files) / "MANIFEST.json").read_text())
    previstos = sorted(set(man["parcheados"]) | set(man["nuevos"]))
    distintos = [rel for rel in previstos if (Path(files) / rel).read_bytes() != R.fichero(part15, rel)]
    return {"reconstruye.ficheros": len(previstos), "reconstruye.distintos": distintos,
            "reconstruye.iguales": not distintos}


def reconstruye(part15: bytes) -> dict:
    """Reconstruye `files/` con el comando documentado y compara cada fichero con el que viaja."""
    con_iconos = F.CON_ICONOS
    with tempfile.TemporaryDirectory(prefix="cfw428-reconstruye-") as t:
        try:
            F.CON_ICONOS = True
            F._reubica_fb()
            files = F.build_files(Path(t), F.LOOKS, False, 99, FUNC, serie_fb=True)
            return compara_files(part15, files)
        finally:
            F.CON_ICONOS = con_iconos


# --------------------------------------------------------------------- principal

def verifica(final: Path, base: Path = BASE_POR_DEFECTO, completo: bool = True,
             reconstruye_usr: bool = False, funciones: frozenset | None = None) -> dict:
    """Todas las comprobaciones del 4.28 sobre el par (paquete, base 4.27). Devuelve el informe.

    `funciones` (G125): el conjunto de `--funciones` con el que se construyó el paquete, para verificar también las builds
    que llevan OpenGate (`{"film","pp","exfine","nr","fb","og"}`). Por defecto, el 4.28 entregado.
    """
    global FUNC
    if funciones is not None:
        FUNC = frozenset(funciones)
    mf, mb = miembros(final), miembros(base)
    r: dict = {"paquete": str(final), "base": str(base),
               "sha256_paquete": hashlib.sha256(Path(final).read_bytes()).hexdigest(),
               "miembros_cambiados": sorted(k for k in mb if mb[k] != mf.get(k)),
               "miembros_igual_conjunto": set(mf) == set(mb)}
    previstos = {N3, N15, build.PART_SUM}       # `nflasha3` puede coincidir con el de la base si el av-cam no cambia
    cambiados = set(r["miembros_cambiados"])
    r["miembros_previstos"] = cambiados <= previstos and N15 in cambiados
    r["sumas"] = {dev: sums.verify(mf[build.PART_SUM].decode("ascii"), f"dev/nflasha{dev}", mf[P.N[dev]])
                  for dev in (3, 15)}
    r["sumas_ok"] = all(r["sumas"].values())
    r.update(avcam_checks(avcam(mf[N3]), avcam(mb[N3])))
    r.update(libobj_checks(mb[N15], mf[N15]))
    r.update(uxc_checks(mf[N15]))
    r.update(usr_checks(mb[N15], mf[N15], completo=completo))
    if reconstruye_usr:
        r.update(reconstruye(mf[N15]))
    r["todo_ok"] = r["miembros_igual_conjunto"] and all(v for k, v in r.items() if isinstance(v, bool))
    return r


def main_cli(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description="Verificador por bytes del CFW 4.28.")
    ap.add_argument("final", type=Path, help="firmware.tar del 4.28")
    ap.add_argument("base", type=Path, nargs="?", default=BASE_POR_DEFECTO,
                    help="firmware.tar de la base (4.27 instalado)")
    ap.add_argument("--rapido", action="store_true", help="sin el barrido de bloques de /usr")
    ap.add_argument("--reconstruye", action="store_true",
                    help="reconstruye /usr con el comando documentado y compara byte a byte")
    ap.add_argument("--dat", type=Path, help="firmware_packed.dat que se entrega (se compara con el tar)")
    ap.add_argument("--json", type=Path, help="escribe el informe JSON aquí")
    ap.add_argument("--funciones", help="G125: funciones con las que se construyó (por defecto, las del 4.28); p. ej. "
                                        "film,pp,exfine,nr,fb,og para una build con OpenGate")
    a = ap.parse_args(argv)
    if base_380.asegura() is None:      # `avcam_checks` saca de la base 3.80 el `av-cam` de origen
        raise SystemExit(base_380.causa())
    fun = None if not a.funciones else frozenset(x for x in a.funciones.split(",") if x)
    res = verifica(a.final, a.base, completo=not a.rapido, reconstruye_usr=a.reconstruye, funciones=fun)
    if a.dat:
        res.update(dat_checks(a.dat, a.final))
        res["todo_ok"] = res["todo_ok"] and res["dat.igual_al_tar"]
    if a.json:
        a.json.parent.mkdir(parents=True, exist_ok=True)
        a.json.write_text(json.dumps(res, indent=1, ensure_ascii=False))
    resumen = {k: v for k, v in res.items() if isinstance(v, bool) or k.startswith(("miembros_c", "sumas", "uxc.sha"))}
    print(json.dumps(resumen, indent=1, ensure_ascii=False))
    fallos = [k for k, v in res.items() if isinstance(v, bool) and not v]
    if fallos:
        print("FALLOS: " + ", ".join(fallos), file=sys.stderr)
    return 0 if res["todo_ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main_cli(sys.argv[1:]))
