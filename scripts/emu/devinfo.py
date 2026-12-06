"""Los dos juegos de palabras del `devinfo` NAND, con nombre, y la palanca `A6K_DEVINFO` resuelta.

El modelo (`hw/block/cxd90014_nand.c`, parches `111`, `113` y `182`) lee 13 u32 de la SRAM (`0x3F00`) y
reparte la NAND con ellos. El **defecto es el de la cámara** (`182`, 06-12-2026): sus palabras están
medidas en tres fuentes —la SRAM del ARM7 que deja el cargador, el service mode de octubre y la copia de
`lld.ko` en la RAM, PA `0x8cff9f40`— y con ellas el frío llega a userland igual que con las viejas
(`runs/c17-{camara,antiguo}`). `A6K_DEVINFO=antiguo` queda para bisecar: es el juego que el emulador usó
mientras la geometría del chip del modelo (2048 bloques) no cuadraba con la cámara.

`A6K_DEVINFO` acepta el número o el nombre: `A6K_DEVINFO=antiguo` y `A6K_DEVINFO=camara` se expanden antes
de arrancar QEMU (`Sesion`), porque el modelo solo entiende enteros.
"""

from __future__ import annotations

# Palabras 0-12. La 4 es la cota de bloques por die (no el tamaño de página: las páginas del modelo son
# de 4096 B), la 5 el número de páginas por bloque y la 7 el tamaño del die en bytes.
ANTIGUO = (0x0, 0xC0000C00, 6, 1, 0x800, 0x2E, 5, 0xC350, 0, 0, 0, 0, 4)
CAMARA = (0x0, 0xC0000C00, 6, 1, 0x1000, 0x56, 5, 0x186A0, 1, 0, 0, 0, 1)

DEFECTO = CAMARA          # el del parche 182; `antiguo` solo para bisecar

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
