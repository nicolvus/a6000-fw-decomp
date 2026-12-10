#!/usr/bin/env python3
"""¿Se puede «congelar» la cámara encendida y volver a ella en menos de dos segundos? (D-23)

`savevm` no existe en esta máquina (la NAND es un `mmap` de un fichero crudo y la tarjeta es `raw`, así
que no hay ningún dispositivo de bloque donde guardar la instantánea), pero sí la migración a un
fichero: `migrate "exec:cat > f"` guarda RAM y estado de los dispositivos, y `-incoming "exec:cat f"`
lo restaura en otro proceso. Este guion mide el ciclo entero sobre una copia del perfil «cámara en
uso»: lo que cuesta llegar a la pantalla de disparo (lo que se ahorra), lo que cuesta guardar, **el
tiempo real del load** y si la cámara restaurada hace una foto nueva.

Lo que mide cada número y por qué se juzga así está en `completa.snapshot_prueba` (arnés) y en
`tests/emu/test_snapshot_restaura.py` (cota de 2 s opt-in).  La corrida de referencia del 08-12 está
en `runs/snapshot/snapshot.json`: restore 1,18 s y foto nueva en 3,6 s.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(RAIZ / "scripts/emu"), str(RAIZ / "build/emu425")]

import completa as K

SALIDA = Path(os.environ.get("A6K_SNAPSHOT_DIR",
                             Path.home() / ".cache/a6000-emu/emu-fidelidad/runs/snapshot"))


def main() -> int:
    """Corre el ciclo, escribe SALIDA/snapshot.json y devuelve 0 sólo si la cámara vuelve y dispara."""
    res = K.snapshot_prueba(SALIDA)
    (SALIDA / "snapshot.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))
    print(json.dumps(res, indent=1, ensure_ascii=False))
    return 0 if (res.get("load_restaurar_s", 99) < K.COTA_RESTAURAR_S
                 and res.get("load_foto_s") is not None) else 1


if __name__ == "__main__":
    sys.exit(main())
