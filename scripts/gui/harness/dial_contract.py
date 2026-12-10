"""G22 — contrato estático de MR y panorámica en el dial de modos (sin QEMU, sin cámara).

Lo que fija este módulo son los **bytes** de `viewUnified2.so` 3.21
(md5 `1adc83954cfad8b17ff2e7199090f923`), no lo que hace el invitado:

* `WrapperSettingUtil::getExposureMode` (`+0x18e454`) **sí distingue** MR (posición 1) de
  panorámica (0x10): devuelve iconos distintos (0/1 frente a 0x10/0x12/0x14), cada uno con su
  rama y su consulta hija.
* La vista de disparo no es única: el firmware tiene `view/STLREC`, `view/STL_REC_AUTO`,
  `view/STL_REC_CLASSIC`, `view/STL_REC_SCN`, `view/STL_REC_PNTL` y, aparte,
  `view/PANORAMA_STL` / `view/PANORAMA_MODE` / `view/PANORAMAPB`.

El arnés abre **siempre** `view/STLREC` (SHIMENV `OPENVIEW`), así que MR y panorámica llegan a
la misma vista con su número de modo y se pintan igual (medido en G22-DIAL-POS,
`docs/gui/g22-dial-fn-rueda.md` §3.1). Informe: `docs/gui/g22-dial-mr-panoramica-contrato.md`.

Uso: `from dial_contract import icono_mr, icono_panoramica, BYTES, VISTA_DEL_ARNES`.
"""
from __future__ import annotations

MD5 = "1adc83954cfad8b17ff2e7199090f923"  # viewUnified2.so del fw 3.21 (el mismo que mide G22-DIAL-POS)
RUTA_BINARIO = (
    "firmware/extracted/fw321/firmware.tar_unpacked/0700_part_image/dev/"
    "nflasha15_unpacked_unpacked/lib/viewUnified2.so"
)

# Posiciones del dial (KEY_POS_MODE_DIAL 0x7025) con rama propia en getExposureMode (+0x18e454).
MR, PANORAMICA = 0x1, 0x10
# Consulta hija de cada rama (id de parámetro del modelo, literal en .rodata):
# MR -> `+0x18e47e: bl 0x18e324`, literal 0x01070a5e en 0x18e340;
# panorámica -> `+0x18e570: bl 0x18e364`, literal 0x0107099a en 0x18e380.
# Si la consulta falla, la función devuelve el propio estado del dial (0x18e486 -> 0x18e970).
HIJA_MR, HIJA_PANORAMICA = 0x01070A5E, 0x0107099A

# Vista que abre el arnés para cualquier posición (live.py: `OPENVIEW=view/ROOT,view/STLREC`).
VISTA_DEL_ARNES = "view/STLREC"
# Vistas de disparo del firmware 3.21 (.rodata de viewUnified2.so; dirección = VA = desplazamiento).
VISTAS = {
    "view/STLREC": 0x39738A,
    "view/STL_REC_AUTO": 0x39783A,
    "view/STL_REC_CLASSIC": 0x397864,
    "view/STL_REC_SCN": 0x397894,
    "view/STL_REC_PNTL": 0x397C83,
    "view/PANORAMA_STL": 0x397610,
    "view/PANORAMA_MODE": 0x3A1BBF,
    "view/PANORAMAPB": 0x3A1C2E,
}
# Vistas propias de panorámica: el arnés no abre ninguna.
VISTAS_PANORAMICA = ("view/PANORAMA_STL", "view/PANORAMA_MODE", "view/PANORAMAPB")

# Qué dice hoy el contrato de cada posición. `vista_en_la_camara` sólo se afirma con medida;
# los valores son los inyectados históricamente, no una identificación física del dial.
# El callback nativo usa el valor de getRecViewFromDial: 8/9 eligen PANORAMA_STL; 0x10 elige
# STLREC con otro argumento. La correspondencia física y la imagen final siguen NO_VERIFICADO.
CONTRATO = {
    "MR": {
        "posicion": MR,
        "iconos": (1, 0),  # 1 por defecto; 0 si la hija 0x01070a5e vale 7 u 8
        "hija": HIJA_MR,
        "vista_en_el_arnes": VISTA_DEL_ARNES,
        "vista_en_la_camara": None,
        "estado_vista": "NO_VERIFICADO",
    },
    "Panorámica": {
        "posicion": PANORAMICA,
        "iconos": (PANORAMICA, 0x12, 0x14),  # por defecto/0x2b/fallo; 2D (0x30); 3D (0x31)
        "hija": HIJA_PANORAMICA,
        "vista_en_el_arnes": VISTA_DEL_ARNES,
        "vista_en_la_camara": None,
        "estado_vista": "NO_VERIFICADO",
    },
}
ESTADOS = ("VERIFICADO", "INFERENCIA", "NO_VERIFICADO")


def icono_mr(hija: int | None) -> int:
    """Icono de la esquina en MR (1) según la consulta hija 0x01070a5e.

    Bytes: `+0x18e48c: cmp r3,#7` / `+0x18e48e: beq.w 0x18e7d6` (`movs r4,#0`) /
    `+0x18e492: subs.w r4,r3,#8` + `it ne` / `movne r4,#1`. 7 y 8 dan 0; cualquier otro valor
    da 1; consulta fallida (None) también 1, porque el epílogo devuelve r4 = estado del dial.
    """
    return 0 if hija in (7, 8) else 1


def icono_panoramica(hija: int | None) -> int:
    """Icono de la esquina en panorámica (0x10) según la consulta hija 0x0107099a.

    Bytes: `+0x18e584: cmp r3,#0x30` -> `movs r4,#0x12`; `+0x18e58a: cmp r3,#0x31` -> 0x14
    (`moveq r4,#0x14` / `movne r4,#0x10`); 0x2b salta al epílogo con r4 = estado del dial;
    fallo (None) y cualquier otro valor también 0x10.
    """
    iconos: dict[int | None, int] = {0x30: 0x12, 0x31: 0x14}
    return iconos.get(hija, PANORAMICA)


# (VA, bytes esperados, qué instrucción es). Direcciones = VA = desplazamiento en el fichero;
# .text empieza en 0xec428 y .rodata en 0x38ed18 en este build.
BYTES = (
    (0x18E474, "012c", "cmp r4,#1 — rama MR del despachador de getExposureMode"),
    (0x18E47E, "fff751ff", "bl 0x18e324 — consulta hija de MR"),
    (0x18E48C, "072b", "cmp r3,#7 — MR: valor 7 de la hija"),
    (0x18E492, "b3f10804", "subs.w r4,r3,#8 — MR: valor 8 de la hija"),
    (0x18E498, "0124", "movne r4,#1 — MR: icono 1"),
    (0x18E7D6, "0024", "movs r4,#0 — MR: icono 0 (hija 7/8)"),
    (0x18E566, "102c", "cmp r4,#0x10 — rama panorámica del despachador"),
    (0x18E584, "302b", "cmp r3,#0x30 — panorámica 2D"),
    (0x18E58A, "312b", "cmp r3,#0x31 — panorámica 3D"),
    (0x18E58E, "1424", "moveq r4,#0x14 — icono de panorámica 3D"),
    (0x18E590, "1024", "movne r4,#0x10 — icono de panorámica por defecto"),
    (0x18E84E, "1224", "movs r4,#0x12 — icono de panorámica 2D"),
    (0x18E922, "1024", "movs r4,#0x10 — icono 0x10 de la tabla de la rama 0x2b"),
    (0x18E92A, "1424", "movs r4,#0x14 — icono 0x14 de la tabla de la rama 0x2b"),
    (0x18E340, "5e0a0701", "literal 0x01070a5e — parámetro del modelo de la hija de MR"),
    (0x18E380, "9a090701", "literal 0x0107099a — parámetro del modelo de la hija de panorámica"),
    (0x39738A, "766965772f53544c524543", "«view/STLREC» — vista que abre el arnés"),
    (0x397610, "766965772f50414e4f52414d415f53544c", "«view/PANORAMA_STL» — vista de panorámica"),
    (0x397894, "766965772f53544c5f5245435f5343", "«view/STL_REC_SCN» — vista de SCN"),
)
