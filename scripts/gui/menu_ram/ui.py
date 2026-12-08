"""Teclas y fotogramas del arnés live. Uso: ui.py SALIDA.png [tecla …]   (el invitado atiende ~1 tecla cada 3 s)."""
import base64
import json
import sys
import time
import urllib.request
from pathlib import Path

B = "http://127.0.0.1:8611"


def _post(ruta: str, cuerpo: bytes = b"") -> None:
    urllib.request.urlopen(urllib.request.Request(B + ruta, cuerpo, method="POST"), timeout=10).read()


def tecla(k: str, espera: float = 3.5) -> None:
    _post("/tecla", json.dumps({"k": k, "v": 1}).encode())
    if k != "menu":  # MENU es un interruptor de una pulsación
        _post("/tecla", json.dumps({"k": k, "v": 0}).encode())
    time.sleep(espera)


def foto(ruta: str, timeout: float = 25) -> str | None:
    _post("/refrescar")
    with urllib.request.urlopen(B + "/eventos", timeout=timeout) as r:
        fin = time.time() + timeout
        while time.time() < fin:
            linea = r.readline()
            if linea.startswith(b"data: "):
                Path(ruta).write_bytes(base64.b64decode(linea[6:].strip()))
                return ruta
    return None


if __name__ == "__main__":
    for k in sys.argv[2:]:
        tecla(k)
    print(foto(sys.argv[1]))
