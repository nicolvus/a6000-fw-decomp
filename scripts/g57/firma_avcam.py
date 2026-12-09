"""Firma de `av-cam` para las ventanas `207`/`208` del modelo: qué bytes y con qué desplazamiento.

`av-cam.bin` no es un ELF sino una imagen **plana**: Loader3 copia el fichero entero a la PA que
declara el RAMCFG de la cámara (Backup `0xFA0080`, fila `\\av-cam.bin` → `0x83541000`, ventana de
12 MB para un fichero de 11 427 236 B) y el invitado lo ve en la VA `0x43541000` (PA − 0x40000000).
Por eso el desplazamiento de un byte en el fichero es exactamente `VA − 0x43541000`:

* REA, informe de carga de la propia sesión de `av-cam.bin`: «file offset 0 is mapped at that
  address» (`analysis/rea-independent/out/av-cam-session-evidence-bundle.json.gz`, registro
  `inspect_native_load_image`, entrada `0x43541000`);
* medido en la **cámara**: la página de `0x83803000` es idéntica a los 4096 B del fichero en
  `0x2C2000` (`analysis/camera-dumps/mem-20261020-silent/mem_83803000_1000.bin`).

De ahí la regla que faltaba (D-43ae): como la ventana `207` **busca la firma en la DDR**, sus bytes
tienen que ser los que el **paquete instala**, no los de fábrica.  `focus_bracket_patch` reescribe
cuatro bytes en `0x438C6F68` (`bl 0x438C6D30` → `bl ENVOLTORIO`) y con eso el comienzo de la ventana
que usaba `serie_435.py` (`0x385F68`) deja de existir en la imagen instalada; el modelo contesta «la
firma … no esta en la DDR» aunque la página esté residente.  Este módulo da los desplazamientos y
las firmas que **sí** son las de la imagen instalada, y dice cuáles pisa el CFW.
"""
from __future__ import annotations

from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
#: Imagen de `av-cam` de fábrica (3.21, sha256 `b60c845c…`): la base sobre la que parchea el CFW.
FICHERO = RAIZ / "analysis/rea-independent/input/av-cam.bin"
#: VA donde el invitado ve el módulo (la PA es `BASE + 0x40000000` = `0x83541000`).
BASE = 0x43541000
#: `Stage_EncodeJpeg_MainYC`: una llamada por toma.  Su cuerpo es `0x438C6E90..0x438C6FC2`.
ETAPA = 0x438C6E90
#: El `bl` que sustituye `focus_bracket_patch` (`GANCHO`/`GANCHO_VIEJO` de ese módulo), dentro de la etapa.
GANCHO = 0x438C6F68
#: 4 B después del `bl`: la misma zona de la etapa, fuera de todo byte que reescribe el CFW.
CODIFICA_OFF = 0x385F6C
#: El mismo tamaño de ventana que usan las demás ventanas de `207`.
TAM = 0x40
#: Los 12 primeros bytes de la etapa: igual en fábrica, en `base-380` y en los paquetes 4.34 y 4.35.
ENTRADA = bytes.fromhex("2de9f041aeb020f2a1fb4ff49571")
#: Rangos de `av-cam` que reescribe `focus_bracket_patch`, en VA: el `bl` del gancho, la cueva
#: `fb_paso`, el envoltorio y la celda del contador.  En el paquete 4.34/4.35 las tres últimas viven
#: en `ZONA_G18` (`build_cfw_film._reubica_fb`), no en el hueco de la cabecera.
REESCRITO = (
    (0x438C6F68, 0x438C6F6C),   # `bl 0x438C6D30` → `bl ENVOLTORIO` (4 B)
    (0x43FB8160, 0x43FB8220),   # cueva `fb_paso`
    (0x43FB8220, 0x43FB8240),   # envoltorio
    (0x43FB8240, 0x43FB8244),   # celda del contador de tomas
)


def desplazamiento(va: int) -> int:
    """Desplazamiento de `va` en `av-cam.bin` (imagen plana en `BASE`)."""
    off = va - BASE
    if off < 0:
        raise ValueError(f"{va:#x} cae por debajo de la base del módulo {BASE:#x}")
    return off


def direccion(off: int) -> int:
    """VA que el invitado ve en el desplazamiento `off` del fichero."""
    return BASE + off


def pisa_bytes_del_cfw(off: int, tam: int = TAM) -> bool:
    """¿La ventana `[off, off+tam)` contiene bytes que reescribe el CFW?  Si sí, la firma no vale.

    Una ventana `207` se arma buscando esos bytes en la DDR: si el paquete cambia uno solo, la
    búsqueda falla y el «cero lecturas» que salga después no significa nada (D-43ae).  La prueba
    `tests/g57/test_firma_avcam.py` fija que `0x385F68` (la que usaba `serie_435.py`) cae dentro y
    que `CODIFICA_OFF` no.
    """
    ini, fin = off, off + tam
    for va_ini, va_fin in REESCRITO:
        a, b = desplazamiento(va_ini), desplazamiento(va_fin)
        if a < fin and ini < b:
            return True
    return False


def firma(off: int = CODIFICA_OFF, tam: int = TAM, fichero: Path | None = None) -> bytes:
    """Los `tam` bytes del fichero en `off` (por omisión, la ventana de la codificación)."""
    datos = (fichero or FICHERO).read_bytes()
    if off + tam > len(datos):
        raise ValueError(f"0x{off:x}+0x{tam:x} se sale de {fichero or FICHERO} ({len(datos)} B)")
    return datos[off:off + tam]


def ventana_codifica(fichero: Path | None = None, etiqueta: str = "codifica_0x438c6f6c") -> dict:
    """Ventana `207` de la codificación: la etapa que corre una vez por toma.

    Es la ventana que `serie_435.ventanas_arma` arma con `0x385F68` (los 4 B del `bl` de fábrica):
    con el paquete instalado esos bytes son `bl ENVOLTORIO` y la búsqueda no encuentra nada (D-43ae).
    """
    return {"etiqueta": etiqueta, "fichero": str(fichero or FICHERO),
            "off": CODIFICA_OFF, "va": direccion(CODIFICA_OFF), "tam": TAM}


def ventana_etapa(fichero: Path | None = None, etiqueta: str = "etapa_0x438c6e90") -> dict:
    """Ventana `207` sobre la **entrada** de la etapa: responde «¿se ejecutó la codificación?»."""
    return {"etiqueta": etiqueta, "fichero": str(fichero or FICHERO),
            "off": desplazamiento(ETAPA), "va": ETAPA, "tam": TAM}
