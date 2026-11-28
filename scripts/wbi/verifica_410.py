"""Verifica offline el candidato 4.10 y un expediente de un único encendido.

Uso: python3 scripts/wbi/verifica_410.py PAQUETE.dat [--sesion DIRECTORIO]
En el directorio, guardar boottime.txt y klog.txt del mismo encendido.
Aportar --lcd MP4 --zona ANCHO:ALTO:X:Y y las actas .txt de ese encendido. Primera línea OK o FALLO;
después, describir la observación y su evidencia:
  instalacion.txt: SHA-256 completo del DAT instalado y versión observada;
  imagen.txt (opcional): observación en vivo en el LCD durante al menos 45 s tras aparecer,
    sin reiniciar ni reactivar el equipo (a los 60 s apaga el ahorro de energía). Añadir la línea
    LCD_CONTINUO_S=50 con los segundos realmente observados;
  silent.txt: foto guardada con Silent activo y obturador mecánico inactivo;
  video.txt: reproducción en cámara de un clip, con avance de fotogramas.
El operador atribuye las actas y los registros a la misma sesión.
Devuelve JSON: 0 = directo, registro y patrón óptico de al menos 45 s, y tres actas OK, 1 = fallo o paquete
distinto, 2 = evidencia incompleta, ambigua o de otro modo de arranque.
"""
import argparse
import hashlib
import json
import re
import subprocess
from pathlib import Path

DAT = "3d5d697643e256cefda179d57ef1a072af659da81a0d689d224e8ee5a3b5d9e2"
ACTAS = ("instalacion", "imagen", "silent", "video")
# La instantánea apaga por ahorro de energía (OFF_BY_APO1, PARAMID_APO_TIMER_SECOND) a los 60 s sin
# tocarla, igual que el 3.21 sano (mem-20261020-log: APO1 59,7 s tras el último evento): pedir menos.
MIN_LCD_S = 45
MIN_INVERSIONES = 20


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
    """Salida OFF seguida de APO1 a ~60 s. Solo informativo: la salida OFF la da el sensor de ojo
    (ActionCallEypieceDetectOn, paso al visor) y APO1 el ahorro de energía; una cámara sana repite ambos."""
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


def prueba_optica(clip: Path, zona: str) -> dict:
    """Mide la inversión del patrón en una región interior del LCD a cuatro muestras/s."""
    if not re.fullmatch(r"[1-9]\d*:[1-9]\d*:\d+:\d+", zona):
        raise ValueError("zona esperada: ANCHO:ALTO:X:Y")
    w, h, x, y = map(int, zona.split(":"))
    if min(w, h) < 16:
        raise ValueError("la región del LCD debe medir al menos 16 x 16 píxeles")
    src = ["-protocol_whitelist", "file,pipe", "-f", "mov", "-i", str(clip.resolve())]
    meta = subprocess.check_output(["ffprobe", "-v", "error", *src, "-select_streams", "v:0",
                                    "-show_entries", "stream=width,height", "-of", "json"])
    streams = json.loads(meta)["streams"]
    if not streams or x+w > streams[0]["width"] or y+h > streams[0]["height"]:
        raise ValueError("región fuera del fotograma original")
    filtro = f"crop={zona}:exact=1,fps=4,scale=2:1:flags=area,format=gray"
    muestras = subprocess.check_output(["ffmpeg", "-v", "error", "-xerror", "-nostdin", "-noautorotate",
                                        *src, "-map", "0:v:0", "-t", "121", "-vf", filtro,
                                        "-f", "rawvideo", "-pix_fmt", "gray", "pipe:1"])
    inicio = ultimo = signo = cambios = 0
    perdida = vista = False
    sin_contraste = 0
    n = len(muestras) // 2
    for i, (izq, der) in enumerate(zip(muestras[::2], muestras[1::2])):
        delta = izq - der
        actual = (1 if delta > 0 else -1) if abs(delta) >= 40 else 0
        if signo and i - ultimo > 11:  # inversión cada 2 s; margen de 0,75 s. Con contraste: congelado
            perdida |= cambios >= 2
            signo = cambios = 0
        if not actual:
            sin_contraste += 1
            if sin_contraste > 2:
                # Panel apagado: tras MIN_LCD_S de imagen es el ahorro de energía de fábrica; antes, fallo.
                cumple = signo and cambios >= MIN_INVERSIONES and (i - inicio) / 4 >= MIN_LCD_S
                vista |= bool(cumple)
                perdida |= cambios >= 2 and not cumple
                signo = cambios = 0
            continue
        sin_contraste = 0
        if not signo:
            inicio = ultimo = i
        elif actual != signo:
            if cambios and i - ultimo < 5:
                perdida |= cambios >= 2
                inicio, cambios = i, 0
            else:
                cambios += 1
            ultimo = i
        signo = actual
    duracion = (n - 1 - inicio) / 4 if signo else 0
    vista |= bool(signo and duracion >= MIN_LCD_S and cambios >= MIN_INVERSIONES
                  and abs(muestras[-2] - muestras[-1]) >= 40)
    valido = vista and not perdida and n <= 480
    resultado = "visible" if valido else "patrón perdido" if perdida else "sin evidencia suficiente"
    with clip.open("rb") as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()
    return {"resultado": resultado, "sha256": digest, "zona": zona, "muestras": n,
            "inversiones": cambios, "tramo_final_s": duracion}


def evaluar(paquete: Path, sesion: Path | None, esperado: str | None = None,
            anillo: Path | None = None, clip: Path | None = None, zona: str | None = None) -> tuple[dict, int]:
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
    if actas["imagen"] == "OK" and (duracion is None or duracion < MIN_LCD_S):
        actas["imagen"] = "pendiente"
    if (clip is None) != (zona is None):
        raise ValueError("--lcd y --zona deben usarse juntos")
    optica = prueba_optica(clip, zona) if clip is not None and zona is not None else {"resultado": "sin grabación"}
    referencia = esperado or DAT
    if digest != referencia or "FALLO" in actas.values() or optica["resultado"] == "patrón perdido":
        estado, codigo = "fallo", 1
    elif boot == "directo" and cobertura >= MIN_LCD_S and optica["resultado"] == "visible" and all(
            actas[k] == "OK" for k in ("instalacion", "silent", "video")):
        estado, codigo = "directo con LCD verificado ópticamente y funciones declaradas por el operador", 0
    else:
        estado, codigo = "sin verificar", 2
    return {"sha256_dat": digest, "candidato_auditado": digest == referencia,
            "lcd_optico": optica, "lcd_apo": {"intervalo_s": intervalo, "lcd_continuo_s_declarados": duracion,
                        "anillo_aportado": anillo is not None, "tramo_registro_s": round(cobertura, 3)},
            "arranque_registrado": boot, "actas_del_operador": actas,
            "sha256_evidencias": huellas, "resultado": estado}, codigo


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("paquete", type=Path)
    p.add_argument("--sesion", type=Path)
    p.add_argument("--volcado", type=Path, help="para otros CFW, audita primero el DAT contra su WBI1 final")
    p.add_argument("--anillo", type=Path, help="registro de aplicación del mismo encendido, binario o texto")
    p.add_argument("--lcd", type=Path, help="grabación externa MP4/MOV de la pantalla en esta sesión")
    p.add_argument("--zona", help="región del patrón dentro del LCD, ANCHO:ALTO:X:Y (sin autorrotación)")
    args = p.parse_args()
    try:
        estatico = None
        if args.volcado:
            from audita_cfw import audita
            estatico = audita(args.paquete, args.volcado)
        informe, codigo = evaluar(args.paquete, args.sesion, estatico["sha256_dat"] if estatico else None, args.anillo,
                                  args.lcd, args.zona)
        if estatico:
            informe["auditoria_estatica"] = estatico
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        p.exit(2, f"Error de lectura: {exc}\n")
    print(json.dumps(informe, indent=2, ensure_ascii=False))
    return codigo


if __name__ == "__main__":
    raise SystemExit(main())
