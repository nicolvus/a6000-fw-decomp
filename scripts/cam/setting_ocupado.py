#!/usr/bin/env python3
"""Comprueba /setting tras limpiarla desde la shell del actualizador (runbook-setting-llena.md).
Lee la salida de ushell.py por stdin, toma el `ls -l /setting` posterior a la marca __TRAS__ y falla si
sigue `init_bk.bak` o si quedan menos de MARGEN libres: el paquete escribe ~1,4 MB en /setting
(0800_appli/setting: init_bk.bak de fábrica, facedmy.bin, kemco.txt). Sin `df` en el actualizador:
se suman los ficheros redondeados a clústeres de 16 KB (vfat de 830 clústeres).
Uso: ushell.py ... | setting_ocupado.py"""
import re
import sys

CLUSTER, CLUSTERS = 16384, 830
MARGEN = 2 * 1024 * 1024
LS = re.compile(r"^([-d])\S{9}\s+\d+\s+\S+\s+\S+\s+(\d+)\s+.*\s(\S+)$")


def ocupado(listado: str) -> tuple[int, list[str]]:
    usados, nombres = 0, []
    for linea in listado.splitlines():
        m = LS.match(linea.replace("/ # ", "").strip())
        if m:
            nombres.append(m[3])
            usados += max(1, -(-int(m[2]) // CLUSTER)) if m[1] == "d" or int(m[2]) else 0
    return usados, nombres


def comprueba(salida: str) -> tuple[bool, str]:
    if "__TRAS__" not in salida:
        return False, "la shell no llegó a listar /setting tras la limpieza"
    # La última marca: si la shell repite la orden, la primera es el eco.
    usados, nombres = ocupado(salida.rsplit("__TRAS__", 1)[1])
    libres = (CLUSTERS - usados) * CLUSTER
    if not nombres:
        return False, "listado de /setting vacío o ilegible"
    if "init_bk.bak" in nombres:
        return False, f"init_bk.bak sigue en /setting ({libres // 1024} KB libres)"
    return libres >= MARGEN, f"/setting: {usados}/{CLUSTERS} clústeres, {libres // 1024} KB libres"


if __name__ == "__main__":
    ok, msg = comprueba(sys.stdin.read())
    print(("OK " if ok else "FALLO ") + msg)
    sys.exit(0 if ok else 1)
