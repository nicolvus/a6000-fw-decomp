"""Los dos juegos de palabras del `devinfo` NAND, con nombre, y la palanca `A6K_DEVINFO` resuelta.

El modelo (`hw/block/cxd90014_nand.c`, parches `111` y `113`) lee 13 u32 de la SRAM (`0x3F00`) y reparte
la NAND con ellos. Los bytes de la cámara están medidos (`tests/emu/test_devinfo_camara.py`), pero su
**efecto** no: con ellos la escalera no selló y con los viejos sí. Mientras eso siga así, las pruebas de
escalera usan `antiguo` (el defecto del modelo desde el parche `113`) y el efecto del valor real queda
`NO_VERIFICADO` en `docs/emu/PENDIENTES-CAMARA.md` (C-17).

`A6K_DEVINFO` acepta el número o el nombre: `A6K_DEVINFO=antiguo` y `A6K_DEVINFO=camara` se expanden antes
de arrancar QEMU (`Sesion`), porque el modelo solo entiende enteros.
"""

from __future__ import annotations

# Palabras 0-12. La 4 es la cota de bloques por die (no el tamaño de página: las páginas del modelo son
# de 4096 B), la 5 el número de páginas por bloque y la 7 el tamaño del die en bytes.
ANTIGUO = (0x0, 0xC0000C00, 6, 1, 0x800, 0x2E, 5, 0xC350, 0, 0, 0, 0, 4)
CAMARA = (0x0, 0xC0000C00, 6, 1, 0x1000, 0x56, 5, 0x186A0, 1, 0, 0, 0, 1)

NOMBRES = {
    "antiguo": ANTIGUO,
    "viejo": ANTIGUO,
    "camara": CAMARA,
    "cámara": CAMARA,
    "real": CAMARA,
}


def texto(palabras: tuple[int, ...]) -> str:
    return ",".join(str(w) for w in palabras)


def resuelve(valor: str | None) -> str | None:
    """`antiguo`/`camara` → la lista de 13 enteros; cualquier otra cosa (o None) se deja igual."""
    if not valor:
        return valor
    return (
        texto(NOMBRES[valor.strip().lower()])
        if valor.strip().lower() in NOMBRES
        else valor
    )
