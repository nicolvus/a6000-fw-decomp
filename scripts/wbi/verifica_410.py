"""Verifica offline el candidato 4.10 y un expediente de un único encendido.

Uso: python3 scripts/wbi/verifica_410.py PAQUETE.dat [--sesion DIRECTORIO]
En el directorio, guardar boottime.txt y klog.txt del mismo encendido.
Añadir cuatro actas .txt de ese encendido. Primera línea OK o FALLO;
después, describir la observación y su evidencia:
  instalacion.txt: SHA-256 completo del DAT instalado y versión observada;
  imagen.txt: imagen en vivo en el LCD durante al menos 65 s tras aparecer,
    sin reiniciar ni reactivar el equipo. Añadir la línea LCD_CONTINUO_S=75
    con los segundos realmente observados;
  silent.txt: foto guardada con Silent activo y obturador mecánico inactivo;
  video.txt: reproducción en cámara de un clip, con avance de fotogramas.
El operador atribuye las actas y los registros a la misma sesión.
Devuelve JSON: 0 = directo, registro de al menos 65 s y cuatro OK declarados, 1 = fallo o paquete
distinto, 2 = evidencia incompleta, ambigua o de otro modo de arranque.
"""
import argparse
import hashlib
import json
import re
from pathlib import Path

DAT = "3d5d697643e256cefda179d57ef1a072af659da81a0d689d224e8ee5a3b5d9e2"
ACTAS = ("instalacion", "imagen", "silent", "video")


def arranque(boottime: bytes, klog: bytes) -> str:
    modos = re.findall(rb"L: Kernel Jump\[MODE#(\d+)\b", boottime)
    warm = re.findall(rb"(?m)^\[\s*\d+\.\d+\]\s+WARMBOOT\s*$", klog)
    sella = b"SSBI Create Completed!" in klog
    perfil = b"start profiling" in klog
    if len(modos) > 1 or len(warm) > 1 or (modos == [b"10"] and (sella or perfil)):
        return "ambiguo"
    if len(modos) == 1 and sella and (modos != [b"11"] or perfil):
        return "ambiguo"
    if sella:
        return "sellado"
    if perfil or (modos and modos != [b"10"]):
        return "otro modo"
    return "directo" if modos and warm else "incompleto"


def ventana_lcd(anillo: bytes) -> tuple[float | None, float]:
    """Firma del registro de aplicación: orden de salida OFF seguida de APO1 a ~60 s."""
    inicio = anterior = ultimo_off = None
    cobertura = 0.0
    # Los dos mensajes llevan etiquetas entre corchetes. Delimitar cada registro por su reloj.
    for m in re.finditer(rb"\[(\d{1,8}\.\d{1,6})\]([^\x00\r\n]{0,512})", anillo):
        t, mensaje = float(m[1]), m[2]
        if inicio is None or (anterior is not None and t < anterior):
            inicio, ultimo_off = t, None
        cobertura = max(cobertura, t - inicio)
        anterior = t
        if b"Mia CallForceOut(ON) OK! (0)" in mensaje:
            ultimo_off = None
        elif b"Mia CallForceOut(OFF) OK! (0)" in mensaje:
            ultimo_off = t
        elif b"setCautionOffFactor() OffFactor : OFF_BY_APO1" in mensaje and ultimo_off is not None:
            diferencia = t - ultimo_off
            if 55 <= diferencia <= 65:
                return round(diferencia, 3), cobertura
            ultimo_off = None
    return None, cobertura


def evaluar(paquete: Path, sesion: Path | None, esperado: str | None = None,
            anillo: Path | None = None) -> tuple[dict, int]:
    with paquete.open("rb") as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()
    datos = {}
    huellas = {}
    for nombre in ("boottime", "klog", *ACTAS):
        ruta = sesion / (nombre + ".txt") if sesion else None
        if ruta and ruta.exists():
            contenido = ruta.read_bytes()
            datos[nombre] = contenido
            huellas[ruta.name] = hashlib.sha256(contenido).hexdigest()
    boot = arranque(datos.get("boottime", b""), datos.get("klog", b""))
    actas = {}
    for nombre in ACTAS:
        lineas = datos.get(nombre, b"").decode("utf-8").splitlines()
        actas[nombre] = (lineas[0] if len(lineas) >= 2 and lineas[0] in ("OK", "FALLO")
                         and any(l.strip() for l in lineas[1:]) else "pendiente")
    if actas["instalacion"] == "OK" and digest.encode() not in datos["instalacion"].split():
        actas["instalacion"] = "pendiente"
    intervalo = None
    cobertura = 0.0
    if anillo is not None:
        raw = anillo.read_bytes()
        huellas["anillo_aplicacion"] = hashlib.sha256(raw).hexdigest()
        intervalo, cobertura = ventana_lcd(raw)
    segundos = re.findall(rb"(?m)^LCD_CONTINUO_S=(\d{1,6})\r?$", datos.get("imagen", b""))
    duracion = int(segundos[0]) if len(segundos) == 1 else None
    if actas["imagen"] == "OK" and (duracion is None or duracion < 65):
        actas["imagen"] = "pendiente"
    referencia = esperado or DAT
    if digest != referencia or "FALLO" in actas.values() or intervalo is not None:
        estado, codigo = "fallo", 1
    elif boot == "directo" and cobertura >= 65 and all(v == "OK" for v in actas.values()):
        estado, codigo = "directo con funciones confirmadas por el operador", 0
    else:
        estado, codigo = "sin verificar", 2
    return {"sha256_dat": digest, "candidato_auditado": digest == referencia,
            "lcd_apo": {"intervalo_s": intervalo, "lcd_continuo_s_declarados": duracion,
                        "anillo_aportado": anillo is not None, "tramo_registro_s": round(cobertura, 3)},
            "arranque_registrado": boot, "actas_del_operador": actas,
            "sha256_evidencias": huellas, "resultado": estado}, codigo


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("paquete", type=Path)
    p.add_argument("--sesion", type=Path)
    p.add_argument("--volcado", type=Path, help="para otros CFW, audita primero el DAT contra su WBI1 final")
    p.add_argument("--anillo", type=Path, help="registro de aplicación del mismo encendido, binario o texto")
    args = p.parse_args()
    try:
        estatico = None
        if args.volcado:
            from audita_cfw import audita
            estatico = audita(args.paquete, args.volcado)
        informe, codigo = evaluar(args.paquete, args.sesion, estatico["sha256_dat"] if estatico else None, args.anillo)
        if estatico:
            informe["auditoria_estatica"] = estatico
    except (OSError, UnicodeError) as exc:
        p.exit(2, f"Error de lectura: {exc}\n")
    print(json.dumps(informe, indent=2, ensure_ascii=False))
    return codigo


if __name__ == "__main__":
    raise SystemExit(main())
