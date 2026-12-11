#!/usr/bin/env python3
"""D-45 — la foto del look de Film, en el anfitrión y tras la captura: gamma del ISP → curva T → LUT 5×9×9.

**Por qué esta etapa existe** (D-38/D-43g): el modelo de QEMU pinta el JPEG de la captura tal cual desde
`-global cxd90014-sa.still-source=file:…` (la fuente del sensor), así que **el emulador no ejecuta el ISP** y su
JPEG no lleva el look.  Lo que se construye aquí es la etapa que convierte esa captura en la foto que la cámara
habría dado con el look elegido, **sin recompilar el motor**, y que cualquier otra prueba puede importar:

    from foto_film import aplica_isp
    foto = aplica_isp(origen, gamma=GAMMA_96, T=tablas["T"], lut=tablas["lut"])

**El orden es el de la cadena del ISP** (`cube_a6000`, G71 §2) y no se puede cambiar:

1. **gamma del ISP** — las 96 palabras de 10 bits que el firmware deja en `0xF3015300`/`0xF3115300` (medidas el
   10-12-2026, `tests/emu/test_parche_213_poke.py::GAMMA_MEDIDO`), convertidas a la curva de 2048 puntos con
   `tabla_hw.curva_2048` (`gamma_curva`).  Lleva la entrada (luz/empuje del sensor) al código de 10 bits.
2. **curva T del look** — 1024 u16 sobre ese código (`aplica_t`, la misma cuenta que `sosang_a6000.aplica_hw`,
   o sea la del modelo offline de hoy, para que las dos cuentas sean comparables).
3. **LUT 5×9×9** — los 405 nodos s7 del look en YCbCr, con **la interpolación de `cube_a6000.aplica_lut3d`**
   (trilineal en Y/Cb/Cr, BT.601) y sus constantes de unidad (ΔY 1/256, Δ croma 0,75/256).  Se llama a la
   función original, no a una copia.

**Off no toca nada**: sin curva T y sin LUT la función devuelve la entrada tal cual (gamma incluida), porque el
JPEG del emulador ya sale así y el comportamiento por defecto del arnés no puede cambiar.  La gamma entra en la
cadena **solo cuando hay look**: es la etapa que hay que deshacer para volver a poner la fuente del sensor en el
código de 10 bits sobre el que trabajan T y LUT.

**Qué NO modela** (por eso el resultado es una **cota**, no la foto de la cámara; el JSON lo repite en `no_modela`):

* la **matriz de color 3×3 M** (G27, 9 s16 Q10) que va antes de la gamma/T en la cadena de la cámara;
* la **etapa de codificación JPEG de av-cam** (D-43g: cuantización, submuestreo de croma, EXIF): aquí el JPEG de
  salida lo escribe Pillow, así que los bytes no son los de la cámara aunque el píxel se parezca;
* **viñeta, grano** (`film_userland.GRANO`), **DRO**, **NR**, nitidez y `grade`/`vig`/`grain` de OpenFilm6K;
* la **abscisa** de la rejilla de `tabla_hw` (6 grupos de 16 nudos con paso 2^k) no está verificada con una tabla
  de cámara: su propio docstring lo dice y el 25 % alto de la luz lineal se va a blanco;
* el **dominio de la gamma**: la curva del firmware espera luz lineal y la captura del emulador es un JPEG de
  pantalla (sRGB), así que la gamma de la etapa 1 se aplica sobre código de pantalla.  Cuál es el mapeo correcto
  (código → lineal → gamma, o la curva sobre el código tal cual) **no está verificado**: es lo que separan las
  cinco variantes de `scripts/lut/audita_camara.py::VARIANTES_T`;
* el balance de blancos, la exposición y el Picture Profile con que el invitado disparó (se toma la captura ya
  revelada por el modelo, con la escena que se le puso en `SENSOR=`).

**De dónde salen las tablas** (`tablas_de_*`): del **blob `0x150005` que entregó el invitado** (tabla 5×9×9 a 21
bits en `+16`, curva T en `0x1000`; `tablas_de_blob`), del `looks.npz` del catálogo (`tablas_de_npz`) o, si el
tramo C ya dejó `scripts/emu_pruebas/lee_isp_film.py`, de lo que el **firmware** programó en el ISP
(`tablas_de_sesion(fuente="lee_isp_film")`, que además compara esa tabla con la del blob en
`lee_isp_film_igual_al_blob`; pulsa teclas y cambia el look, ~30-60 s por look, así que no es lo de por omisión).
`aplica_isp` **nunca lee tablas**: las recibe como parámetro.

uso (la sesión la arranca `arranca_paquete.py`, ~27 s, y este guion la usa por su `api.sock`):

    foto_film.py --sesion CARPETA --looks 1,42 [--origen IMAGEN] [--salida DIR] [--ancho N] [--npz LOOKS.npz]
                 [--fuente blob|auto|lee_isp_film]

Con `--origen IMAGEN` la misma cuenta se aplica a cualquier fichero (una foto de la cámara, el JPEG `base` del
tramo E) en vez de a la captura de la sesión (`CARPETA/vm/sensor.ppm`).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts/lut"), str(ROOT / "scripts"), str(ROOT / "scripts/gui"),
                str(ROOT / "scripts/gui/isp"), str(ROOT / "scripts/emu")]

import cube_a6000 as C
import tabla_hw

#: Las 96 palabras de 10 bits que el firmware deja en `0xF3015300`/`0xF3115300` (medidas el 10-12-2026; iguales con
#: los 11 Picture Profile).  Son las mismas de `tests/emu/test_parche_213_poke.GAMMA_MEDIDO` y de
#: `scripts/lut/audita_camara.GAMMA_96`; la prueba barata comprueba que las tres coinciden.
GAMMA_96 = (10, 21, 31, 46, 62, 79, 95, 110, 122, 136, 151, 168, 182, 199, 214, 226, 238, 250, 261, 275, 289, 303,
            314, 325, 336, 348, 360, 376, 385, 395, 405, 416, 437, 458, 474, 488, 502, 519, 533, 546, 557, 571, 583,
            595, 607, 620, 631, 642, 662, 681, 698, 714, 729, 745, 758, 770, 783, 793, 803, 812, 821, 829, 837, 845,
            859, 874, 888, 900, 911, 920, 928, 936, 943, 949, 956, 962, 966, 970, 974, 976, 985, 993, 999, 1004, 1010,
            1015, 1021) + (1023,) * 9

BK_ID, BK_TAM, MAGIC = 0x150005, 16384, 0x4D4C4946      # blob del userland de Film (`film_userland`)
LEER_NPZ = ROOT / "analysis/lut/of6k/looks-todos.npz"    # el catálogo de `lee_isp_film`, por si el llamante no da otro
OFF_LUT, OFF_T, TAM_LUT_21, N_LUT, N_T = 16, 0x1000, 1064, 405, 1024

NO_MODELA = (
    "la matriz de color 3×3 M (G27) que va antes de la gamma/T en la cadena de la cámara",
    "la etapa de codificación JPEG de av-cam (D-43g): cuantización, submuestreo de croma y EXIF los pone Pillow",
    "viñeta, grano (film_userland.GRANO), DRO, NR y nitidez",
    "grade/vig/grain de OpenFilm6K (el catálogo OF los declara como nodos ignorados)",
    "la abscisa de la rejilla de tabla_hw (NO_VERIFICADA: 25 % de la luz lineal se va a blanco)",
    ("el dominio de la gamma: la curva del firmware espera luz lineal y la captura es un JPEG de pantalla (sRGB); "
     "el mapeo código→lineal antes de la gamma no está verificado (audita_camara.VARIANTES_T prueba cinco)"),
    "el balance de blancos, la exposición y el Picture Profile: se parte de la captura ya revelada por el modelo",
)


# ---------- las tres etapas ----------
def gamma_curva(palabras: object = GAMMA_96) -> np.ndarray:
    """Gamma del ISP como curva monótona de 2048 puntos 0…1 (`tabla_hw.curva_2048`). Acepta las 96 palabras o la
    curva ya hecha (para no rehacerla por foto)."""
    a = np.asarray(palabras, float)
    if a.shape == (2048,):
        return np.clip(a, 0, 1)
    return tabla_hw.curva_2048([int(v) for v in a])


def aplica_gamma(x: np.ndarray, curva: np.ndarray) -> np.ndarray:
    """Entrada 0…1 → código de 10 bits del firmware → 0…1, con la curva de 2048 puntos."""
    return np.interp(np.clip(x, 0, 1) * 2047, np.arange(2048), curva)


def aplica_t(x: np.ndarray, T: np.ndarray) -> np.ndarray:
    """Curva T del look (1024 u16, unidades 0…1023) sobre el código, la misma cuenta que `sosang_a6000.aplica_hw`."""
    tab = np.asarray(T, float)
    if tab.shape != (N_T,):
        raise ValueError(f"la curva T tiene que ser de {N_T} entradas, llegaron {tab.shape}")
    return np.interp(np.clip(x, 0, 1) * 1023, np.arange(N_T), tab / 1023)


def aplica_lut(x, lut, trozo: int = 250_000) -> np.ndarray:
    """LUT 5×9×9 (405 nodos s7) con la interpolación de `cube_a6000.aplica_lut3d` — la original, no una copia.

    `x` puede ser [M,3] o una imagen [H,W,3] (se aplana por dentro); por trozos, porque `pesos` de la LUT pide
    8·M·8 B de más.
    """
    q = np.asarray(lut)
    if q.shape != (N_LUT, 3):
        raise ValueError(f"la LUT tiene que ser de ({N_LUT}, 3), llegó {q.shape}")
    a = np.asarray(x, float)
    forma, y = a.shape, a.reshape(-1, 3)
    out = np.empty_like(y)
    for i in range(0, len(y), trozo):
        out[i:i + trozo] = C.aplica_lut3d(q.astype(np.int8), np.clip(y[i:i + trozo], 0, 1))
    return out.reshape(forma)


# ---------- la función que se importa ----------
def carga(origen, ancho: int | None = None) -> np.ndarray:
    """Imagen (ruta, `PIL.Image` ya abierta o array) → float [H,W,3] 0…1. `ancho` la reduce (LANCZOS)."""
    if isinstance(origen, np.ndarray):
        a = origen
    elif hasattr(origen, "convert") and hasattr(origen, "resize"):            # PIL.Image
        from PIL import Image
        im = origen
        if ancho and im.width > ancho:
            im = im.resize((ancho, round(im.height * ancho / im.width)), Image.LANCZOS)
        a = np.asarray(im.convert("RGB"))
    else:
        from PIL import Image
        with Image.open(Path(origen)) as im:
            if ancho and im.width > ancho:
                im = im.resize((ancho, round(im.height * ancho / im.width)), Image.LANCZOS)
            a = np.asarray(im.convert("RGB"))
    if a.dtype == np.uint8:
        return a.astype(np.float64) / 255
    return np.clip(np.asarray(a, np.float64), 0, 1)


def a_bytes(x: np.ndarray) -> np.ndarray:
    """0…1 → uint8 redondeado (el mismo redondeo que `aplica_todos.py`: `*255 + 0,5`)."""
    return np.clip(np.asarray(x, float) * 255 + 0.5, 0, 255).astype(np.uint8)


def aplica_isp(origen, *, gamma: object | None = GAMMA_96, T=None, lut=None, bn: bool = False,
               ancho: int | None = None, trozo: int = 250_000) -> np.ndarray:
    """La cadena del ISP sobre una captura: **gamma → curva T → LUT 5×9×9**, en ese orden.

    `origen`: ruta (JPEG/PPM/ARW-no) o array [H,W,3]/[M,3] 0…1 (o uint8).  Devuelve float64 0…1 con la forma del
    origen.  Sin look (`T=None` y `lut=None`) devuelve la entrada **sin tocar**, gamma incluida (Off = el JPEG del
    emulador tal cual).  `bn=True` pasa a monocromo (BT.601) entre la gamma y la T, como el estilo B/N nativo
    (`bn.py`, lo mismo que hace `aplica_todos.py`): el look B/N sólo aporta tono.

    `gamma`/`T`/`lut` se reciben hechos: ni esta función ni las etapas leen nada del disco.  `gamma` admite las 96
    palabras del firmware o la curva de 2048 puntos ya calculada; `None` la salta.
    """
    x = carga(origen, ancho)
    forma = x.shape
    if T is None and lut is None:                      # Off: nada que aplicar
        return x.copy()
    y = x.reshape(-1, 3)
    if gamma is not None:
        y = aplica_gamma(y, gamma_curva(gamma))
    if bn:
        y = np.repeat((y @ np.array([0.299, 0.587, 0.114]))[:, None], 3, 1)
    if T is not None:
        y = aplica_t(y, T)
    if lut is not None:
        y = aplica_lut(y, lut, trozo)
    return np.clip(y, 0, 1).reshape(forma)


# ---------- las tablas (blob del invitado, npz, sesión) ----------
def desempaqueta_21(tabla_21: bytes) -> np.ndarray:
    """405 × 21 bits (c0<<14|c1<<7|c2, `avcam_dinamico.empaqueta_21`) → nodos s7 [405,3] como los usa la LUT."""
    if len(tabla_21) < TAM_LUT_21:
        raise ValueError(f"la tabla 5×9×9 a 21 bits son {TAM_LUT_21} B, llegaron {len(tabla_21)}")
    bits = int.from_bytes(tabla_21[:TAM_LUT_21], "little")
    v = np.array([[(bits >> (21 * i) >> 14) & 127, (bits >> (21 * i) >> 7) & 127, (bits >> (21 * i)) & 127]
                  for i in range(N_LUT)])
    return np.where(v >= 64, v - 128, v).astype(np.int8)     # s7 en complemento a dos


def tablas_de_blob(blob: bytes) -> dict:
    """Tablas del blob `0x150005` que dejó **el invitado**: (T, lut) y la cabecera, sin interpretar nada más.

    Cabecera (`film_userland.blob_esperado`): magia `FILM`, `[4]`=1, `[5]`=nº de look, `[6]`=looks del catálogo,
    `[8]`=hay LUT, `[9]`=hay T; tabla a 21 bits en `+16` (1064 B) y curva T en `0x1000` (2048 B).
    """
    blob = bytes(blob)
    if len(blob) != BK_TAM:
        raise ValueError(f"el blob {BK_ID:#x} son {BK_TAM} B, llegaron {len(blob)}")
    import struct
    if struct.unpack_from("<I", blob, 0)[0] != MAGIC:
        raise ValueError("el blob no empieza por FILM")
    return {"look": blob[5], "n_looks": blob[6],
            "lut": desempaqueta_21(blob[OFF_LUT:OFF_LUT + TAM_LUT_21]) if blob[8] else None,
            "T": np.frombuffer(blob[OFF_T:OFF_T + 2 * N_T], "<u2").astype(float) if blob[9] else None,
            "sha256_blob": hashlib.sha256(blob).hexdigest(), "procedencia": "invitado (blob 0x150005)"}


def tablas_de_npz(npz: Path, ident: str) -> dict:
    """Tablas del catálogo (`looks.npz`): (T, lut) del look `ident`, con `sin_T` = sin curva."""
    z = np.load(npz, allow_pickle=True)
    k = [str(i) for i in z["ids"]].index(ident)
    sin_t = str(z["curva"][k]) == "sin_T"
    return {"look": k, "curva": str(z["curva"][k]), "lut": z["q"][k].astype(np.int8),
            "T": None if sin_t else z["T"][k].astype(float), "procedencia": f"catálogo ({Path(npz).name})"}


def huella(tablas: dict) -> dict:
    """sha256 canónico de las tablas (sirve para comparar npz contra invitado) y lo que ocupa cada una."""
    lut, T = tablas.get("lut"), tablas.get("T")
    h = {"sha256_q": None if lut is None else hashlib.sha256(np.asarray(lut, np.int8).tobytes()).hexdigest(),
         "sha256_T": None if T is None else hashlib.sha256(np.asarray(np.round(T), "<u2").tobytes()).hexdigest(),
         "nodos_q_distintos_de_0": None if lut is None else int(np.count_nonzero(np.any(np.asarray(lut) != 0, 1))),
         "max_abs_q": None if lut is None else int(np.abs(np.asarray(lut, int)).max()),
         "T_primero_y_ultimo": None if T is None else [float(T[0]), float(T[-1])],
         "procedencia": tablas.get("procedencia")}
    for k in ("sha256_blob", "lee_isp_film_igual_al_blob", "lee_isp_film_origen_de_la_tabla"):
        if tablas.get(k) is not None:
            h[k] = tablas[k]
    return h


def tablas_de_sesion(carpeta: Path, look: int, *, npz: Path | None = None, fuente: str = "blob",
                     tope: float = 240.0) -> dict:
    """Tablas del look `look` (1…N de la lista única) **tal como las entregó el invitado**.

    La fuente por omisión es el **blob `0x150005`** que publica el userland del CFW, leído de la RAM de la cámara
    por la API (`cmd: ajuste` sobre la lista única + `cmd: backup`): es lo que la cámara entrega y no toca nada.

    `fuente="lee_isp_film"` (o `"auto"` cuando el módulo del tramo C está) usa además
    `lee_isp_film.lee_isp_film(carpeta, look, npz=…)` — que lee lo que el **firmware** dejó en el ISP y **pulsa
    teclas y cambia el look para disparar la ruta**, ~30-60 s por look.  Su tabla (405 palabras de 21 bits) se
    compara en todo caso con la del blob (`lee_isp_film_igual_al_blob`), y con `fuente="lee_isp_film"` es la que
    se usa para la foto.  Su `Sesion` acepta la carpeta de la sesión (o su `api.sock`), no un cliente ya hecho.
    """
    import api
    sock = Path(carpeta) / "api.sock"
    cli = lambda p, t=120: api.cliente(str(sock), p, tope=t)
    t = _tablas_del_blob(cli, look, tope)
    if look and fuente in {"auto", "lee_isp_film"} and _lee_isp_film() is not None:
        try:
            r = _lee_isp_film()(str(carpeta), look, npz=npz or LEER_NPZ)
        except Exception as e:                                   # noqa: BLE001 — el módulo es de otro tramo
            print(f"lee_isp_film no sirvió para el look {look} ({e!r}): manda el blob 0x150005", file=sys.stderr)
        else:
            datos = ((r or {}).get("palabras") or {}).get("datos")
            if datos:
                q = desempaqueta_21(datos)
                t["lee_isp_film_igual_al_blob"] = bool(np.array_equal(q, np.asarray(t["lut"], np.int8)))
                t["lee_isp_film_origen_de_la_tabla"] = ((r.get("palabras") or {}).get("origen"))
                if fuente == "lee_isp_film":
                    t["lut"] = q
                    t["procedencia"] = f"invitado (ISP del invitado, lee_isp_film; {t['lee_isp_film_origen_de_la_tabla']})"
    return t


def _tablas_del_blob(cli, look: int, tope: float = 240.0) -> dict:
    """El blob `0x150005` del look `look` (lista única) leído por la API y decodificado con `tablas_de_blob`."""
    import film_userland as FU
    if not 0 <= look <= 255:
        raise ValueError(f"look fuera de la lista única: {look}")
    cli({"cmd": "ajuste", "id": FU.ajuste_todas().backup, "valor": f"{look:02x}"})
    t0, blob = time.monotonic(), b""
    while time.monotonic() - t0 < tope:
        r = cli({"cmd": "backup", "id": BK_ID})
        blob = bytes.fromhex(r.get("hex") or "")
        if len(blob) == BK_TAM and blob[4] == 1 and blob[5] == look:   # el userland ya publicó este look
            return tablas_de_blob(blob)
        time.sleep(1.0)
    raise TimeoutError(f"el invitado no publicó el blob del look {look} en {tope:.0f} s "
                       f"(cabecera {blob[:8].hex() or 'vacía'})")


def _lee_isp_film():
    """`lee_isp_film.lee_isp_film` si el tramo C lo dejó, o None (no se importa nada que no exista)."""
    try:
        import lee_isp_film
    except ImportError:
        return None
    return getattr(lee_isp_film, "lee_isp_film", None)


# ---------- la foto y su JSON ----------
def foto(origen, tablas: dict, *, gamma: object | None = GAMMA_96, bn: bool = False,
         ancho: int | None = None) -> dict:
    """Una foto: aplica la cadena con las tablas dadas y devuelve (array, huellas) para el JSON."""
    x = carga(origen, ancho)
    y = aplica_isp(x, gamma=gamma, T=tablas.get("T"), lut=tablas.get("lut"), bn=bn)
    px = a_bytes(x)
    py = a_bytes(y)
    return {"foto": y, "px": px, "py": py,
            "sha256_entrada": hashlib.sha256(px.tobytes()).hexdigest(),
            "sha256_salida": hashlib.sha256(py.tobytes()).hexdigest()}


def de_entre(a8: np.ndarray, b8: np.ndarray) -> dict:
    """ΔE CIEDE2000 (`cube_a6000.de2000`) entre dos fotos uint8: medio, p95, máximo y % de píxeles > 1."""
    a, b = a8.reshape(-1, 3) / 255, b8.reshape(-1, 3) / 255
    d = C.de2000(a, b)
    return {"de_medio": round(float(d.mean()), 3), "de_p95": round(float(np.percentile(d, 95)), 3),
            "de_max": round(float(d.max()), 3), "pct_px_de_mayor_1": round(float(100 * np.mean(d > 1)), 2),
            "identicas": bool(np.array_equal(a8, b8))}


def fotos(salida: Path, looks: list[int], *, origen=None, npz: Path | None = None, sesion: Path | None = None,
          gamma: object | None = GAMMA_96, ancho: int | None = None, calidad: int = 95,
          fuente: str = "blob") -> dict:
    """Las fotos de `looks` sobre el mismo origen, sus JPEG y el JSON con sha256 y ΔE entre ellas."""
    import film_userland as FU
    from PIL import Image
    salida = Path(salida)
    salida.mkdir(parents=True, exist_ok=True)
    if origen is None:
        origen = (Path(sesion) / "vm/sensor.ppm") if sesion else None
        if not origen or not Path(origen).is_file():
            raise FileNotFoundError("sin --origen y sin la captura de la sesión (CARPETA/vm/sensor.ppm)")
    origen = Path(origen)
    x = carga(origen, ancho)
    Image.fromarray(a_bytes(x)).save(salida / "origen.jpg", quality=calidad)
    orden = FU.orden()
    curva = None if gamma is None else gamma_curva(gamma)
    hechas, pixeles = [], {}
    for n in looks:
        ident = orden[n - 1] if 0 < n <= len(orden) else "?"
        t = tablas_de_sesion(Path(sesion), n, npz=npz, fuente=fuente) if sesion else None
        if t is None and npz is not None:
            t = tablas_de_npz(npz, ident)
        if t is None:
            raise ValueError(f"look {n}: sin sesión ni --npz del que sacar las tablas")
        t = {**t, "comparacion_npz": None}
        if npz is not None and sesion:                       # las del invitado contra el catálogo, cuando hay las dos
            try:
                t["comparacion_npz"] = huella(tablas_de_npz(npz, ident))
            except ValueError:
                pass
        bn = ident.startswith("bn_")
        r = foto(x, t, gamma=gamma, ancho=None, bn=bn)
        nombre = f"{n:02d}_{ident}.jpg"
        Image.fromarray(r["py"]).save(salida / nombre, quality=calidad)
        de_npz = (t["comparacion_npz"] or {}).get("sha256_q")
        pixeles[n] = r["py"]
        hechas.append({"look_n": n, "look": ident, "bn": bn, "fichero": nombre,
                       "sha256_jpeg": hashlib.sha256((salida / nombre).read_bytes()).hexdigest(),
                       "sha256_entrada": r["sha256_entrada"], "sha256_salida": r["sha256_salida"],
                       "tabla": huella(t), "tabla_coincide_con_npz": (None if de_npz is None else de_npz == huella(t)["sha256_q"]),
                       "de_contra_la_captura": de_entre(a_bytes(x), r["py"]),
                       "px": list(r["py"].shape[:2])})
        print(f"{n:3d} {ident:<28s} q {huella(t)['sha256_q'][:12]}  foto {hechas[-1]['sha256_jpeg'][:12]}", flush=True)
    pares = [{"par": [a["look_n"], b["look_n"]], **de_entre(pixeles[a["look_n"]], pixeles[b["look_n"]])}
             for i, a in enumerate(hechas) for b in hechas[i + 1:]]
    out = {
        "que_es": ("D-45 — la foto del look de Film en el anfitrión tras la captura: gamma del ISP (96 palabras) → "
                   "curva T (1024 u16) → LUT 5×9×9 (interpolación de cube_a6000.aplica_lut3d). El emulador no ejecuta "
                   "el ISP (D-38/D-43g): esta etapa es lo que convierte su captura en la foto del look."),
        "es_una_cota": ("el resultado es una cota, no la foto de la cámara: faltan las etapas de `no_modela`"),
        "no_modela": list(NO_MODELA),
        "origen": {"fichero": str(origen), "sha256": hashlib.sha256(origen.read_bytes()).hexdigest(),
                   "sha256_px": hashlib.sha256(a_bytes(x).tobytes()).hexdigest(), "px": list(x.shape[:2]),
                   "de_la_sesion": origen.name == "sensor.ppm"},
        "gamma": {"palabras": None if gamma is None else int(np.size(gamma)),
                  "sha256_curva": None if curva is None else hashlib.sha256(np.round(curva * 2047).astype("<u2").tobytes()).hexdigest(),
                  "fuente": "0xF3015300/0xF3115300 (medida 10-12-2026)"},
        "orden": ["gamma", "curva T", "LUT 5×9×9"],
        "fotos": hechas, "de": pares,
    }
    return out


# ---------- línea de órdenes ----------
def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--sesion", type=Path, help="carpeta de la sesión del emulador (tiene api.sock)")
    ap.add_argument("--looks", default="1", help="números de look de la lista única, separados por comas")
    ap.add_argument("--origen", type=Path, help="imagen de partida (por omisión, la captura de la sesión)")
    ap.add_argument("--salida", type=Path, help="carpeta de las fotos (por omisión, CARPETA/foto-film)")
    ap.add_argument("--npz", type=Path, help="looks.npz: compara sus tablas con las del invitado")
    ap.add_argument("--ancho", type=int, help="reduce el origen a este ancho (None = sin reducir)")
    ap.add_argument("--fuente", choices=("blob", "auto", "lee_isp_film"), default="blob",
                    help="de dónde salen las tablas: el blob 0x150005 del invitado (rápido), o también lee_isp_film "
                         "(el ISP del invitado; pulsa teclas y cambia el look, ~30-60 s por look)")
    a = ap.parse_args(argv)
    try:
        looks = [int(v) for v in str(a.looks).replace(" ", "").split(",") if v]
        salida = a.salida or (Path(a.sesion) / "foto-film" if a.sesion else None)
        if salida is None:
            ap.error("hace falta --salida o --sesion")
        out = fotos(salida, looks, origen=a.origen, npz=a.npz, sesion=a.sesion, ancho=a.ancho, fuente=a.fuente)
        (Path(salida) / "foto-film.json").write_text(json.dumps(out, indent=1, ensure_ascii=False))
        for p in out["de"]:
            print(f"ΔE {p['par']}: medio {p['de_medio']} p95 {p['de_p95']} máx {p['de_max']}", flush=True)
        print(f"{len(out['fotos'])} fotos + foto-film.json en {salida}")
        return 0
    except (FileNotFoundError, ValueError, TimeoutError) as e:      # error del arnés, no traza kilométrica
        print(f"foto_film: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
