#!/usr/bin/env python3
"""API de control de la cámara emulada: **una orden por línea, JSON por respuesta**.

Sirve para que cualquier agente o script maneje la máquina completa sin importar Python: pulsar teclas,
leer el estado (firma del framebuffer, fila y pestaña resaltadas, Backup de la RAM, contador de la SD),
esperar por **evento** en vez de dormir, leer memoria, sacar ficheros de la SD y apagar limpio.

Uso (raíz del repo):

```
api.py servidor NAND [--socket RUTA] [--sd IMAGEN] [--carpeta C]      # arranca la cámara y sirve
api.py cliente [--socket RUTA] '{"cmd": "estado"}'
api.py cliente [--socket RUTA] '{"cmd": "tecla", "k": "m"}'
```

Órdenes: `estado`, `tecla`, `pc`, `captura`, `memoria`, `klog`, `espera`, `backup`, `sd`, `apaga`,
`parar`. Todas contestan `{"ok": true, …}` o `{"ok": false, "error": "…"}`; el servidor nunca muere por
una orden mala. La misma lógica la usa `scripts/emu/aceptar.py`: `despacha()` es pura y se prueba sin
QEMU.
"""
from __future__ import annotations

import argparse
import json
import socket
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(RAIZ / "scripts"), str(RAIZ / "scripts/emu")]

SOCKET_POR_DEFECTO = Path.home() / ".cache/a6000-emu/emu-fidelidad/api.sock"


def despacha(ses, peticion: dict, *, carpeta: Path | None = None) -> dict:
    """Una petición → una respuesta. `ses` es una `completa.Sesion` (o un doble en las pruebas)."""
    import camara as C

    cmd = peticion.get("cmd")
    destino = carpeta if carpeta is not None else getattr(ses, "dir", None)
    carpeta = Path(destino) if destino is not None else Path(".")
    if cmd == "estado":
        png = ses.captura(carpeta / "pantalla.png")
        return {"ok": True, "estado": C.estado(ses, png)}
    if cmd == "tecla":
        ses.tecla(str(peticion["k"]), int(peticion.get("ms", 300)))
        return {"ok": True}
    if cmd == "pc":
        return {"ok": True, "pc": ses.pc(int(peticion.get("cpu", 0)))}
    if cmd == "captura":
        png = ses.captura(carpeta / f"pantalla-{peticion.get('nombre', 'api')}.png")
        return {"ok": True, "png": str(png)}
    if cmd == "memoria":
        datos = ses.memoria(int(peticion["pa"]), int(peticion["n"]))
        return {"ok": True, "hex": datos.hex()}
    if cmd == "klog":
        return {"ok": True, "lineas": ses.klog()[-int(peticion.get("n", 20)):]}
    if cmd == "ulog":
        return {"ok": True, "lineas": ses.ulog()[-int(peticion.get("n", 20)):]}
    if cmd == "espera":
        linea = ses.espera(str(peticion["patron"]), tope=float(peticion.get("tope", 60)),
                           desde=int(peticion.get("desde", 0)))
        return {"ok": linea is not None, "linea": linea}
    if cmd == "backup":
        lector = C.lector_backup(ses)
        valor = C.backup(ses, int(peticion["id"]), lector=lector)
        return {"ok": valor is not None, "hex": valor.hex() if valor else None}
    if cmd == "ajuste":                      # escribir un ajuste del CFW en la cámara en marcha
        valor = bytes.fromhex(str(peticion["valor"]))
        r = C.pon_en_ram(ses, int(peticion["id"]), valor, puerto=int(peticion.get("puerto", 12345)))
        return r
    if cmd == "sd":
        import completa as K

        imagen = getattr(ses, "sd", None)
        if imagen is None:
            return {"ok": False, "error": "esta sesión no tiene tarjeta"}
        if peticion.get("accion", "lista") == "lista":
            return {"ok": True, "ficheros": K.sd_lista(imagen)}
        destino = Path(peticion["destino"])
        K.sd_extrae(imagen, destino)
        return {"ok": True, "destino": str(destino)}
    if cmd == "apaga":
        return {"ok": bool(ses.apaga()), "limpio": True}
    if cmd == "parar":
        ses.para()
        return {"ok": True, "parada": True}
    return {"ok": False, "error": f"orden desconocida: {cmd!r}"}


def sirve(ses, ruta: Path, *, carpeta: Path | None = None) -> None:
    """Bucle del servidor: una conexión, una orden por línea, una respuesta JSON por línea."""
    ruta = Path(ruta)
    ruta.unlink(missing_ok=True)
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as srv:
        srv.bind(str(ruta))
        srv.listen(4)
        print(f"api: escuchando en {ruta}", flush=True)
        parar = False
        while not parar:
            con, _ = srv.accept()
            with con, con.makefile("rwb") as f:
                for linea in f:
                    try:
                        peticion = json.loads(linea)
                        respuesta = despacha(ses, peticion, carpeta=carpeta)
                    except (ValueError, KeyError, TypeError) as e:
                        respuesta = {"ok": False, "error": f"{type(e).__name__}: {e}"}
                    f.write((json.dumps(respuesta, ensure_ascii=False) + "\n").encode())
                    f.flush()
                    parar = parar or peticion.get("cmd") == "parar"
                    if parar:
                        break


def cliente(ruta: Path, peticion: dict, *, tope: float = 600) -> dict:
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as con:
        con.settimeout(tope)
        con.connect(str(ruta))
        con.sendall((json.dumps(peticion, ensure_ascii=False) + "\n").encode())
        datos = b""
        while not datos.endswith(b"\n"):
            trozo = con.recv(65536)
            if not trozo:
                break
            datos += trozo
    return json.loads(datos or b"{}")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="orden", required=True)
    s = sub.add_parser("servidor")
    s.add_argument("nand", type=Path)
    s.add_argument("--socket", type=Path, default=SOCKET_POR_DEFECTO)
    s.add_argument("--sd", type=Path)
    s.add_argument("--carpeta", type=Path)
    s.add_argument("--segundos-espera", type=int, default=0, help="si >0, espera a init antes de servir")
    c = sub.add_parser("cliente")
    c.add_argument("peticion", help="JSON de la orden, p. ej. '{\"cmd\": \"estado\"}'")
    c.add_argument("--socket", type=Path, default=SOCKET_POR_DEFECTO)
    a = ap.parse_args()
    if a.orden == "servidor":
        import completa as K

        carpeta = a.carpeta or a.nand.parent / "api"
        carpeta.mkdir(parents=True, exist_ok=True)
        ses = K.Sesion(a.nand, carpeta / "vm", sd=a.sd)
        try:
            if a.segundos_espera:
                ses.espera(r"init \(1\)", tope=a.segundos_espera)
            sirve(ses, a.socket, carpeta=carpeta)
        finally:
            ses.para()
        return 0
    print(json.dumps(cliente(a.socket, json.loads(a.peticion)), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
