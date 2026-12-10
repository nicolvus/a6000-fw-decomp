#!/usr/bin/env python3
"""El autodisparador en la máquina completa: ¿lo decide el ajuste `0x107010E`?

Hipótesis de la fila 15 de la matriz de fidelidad
([`reports/autodisparador-qemu-20261213.md`](../../reports/autodisparador-qemu-20261213.md)):
la cadena está entera en `libObj` (76/76 eslabones, `reports/rea-autodisparador-20261213.md`),
pero en el emulador **no corre** porque la NAND trae el ajuste `0x107010E = 02` («sin
autodisparador») y el `cmp r3,#2` de `0x67DD36` manda el flujo por la rama del disparo directo, sin
armar `[+0x1b4]` ni programar el `TimerEvent` de `0x66DE44`.

Qué hace este guion, en orden:

1. **Deja el ajuste en la NAND** (`--ajusta-nand`) con `completa.setting_escribe` (D-25), o sea
   **antes** de que el invitado lo lea, o usa el ajuste que ya traiga la NAND. En `--modo ram` el
   modo se queda en el del chip y se cambia en caliente con `qom-set /machine backup 107010E=00`
   (parche `181`, con lectura de vuelta). Lo que decide `0x67DD32`/`0x67DD36` es la copia de RAM
   del Backup y se comprueba leyéndola (`serie_435.lee_ajustes`), no se da por hecha.
2. **Espera la pantalla de disparo** con `viva()` (D-43x: `negra()` llama negra a la pantalla de
   disparo) y con un OCR que **no** sea el menú de cuadrícula (D-43av: el asistente de la 4.35
   puede dejar al invitado ahí, y en ese menú `S2` no dispara). No se pulsa nada hasta verlo.
3. **Arma la palanca 207** sobre los sitios de la cadena (la PA del módulo cambia de una corrida a
   otra, D-43aa; y la PA de una ventana puede cambiar de dueño dentro de la corrida, D-43au, así
   que `ejecutada` exige `delta_unico`).
4. **Un pulso de S2** y una espera con latido, apuntando la hora de cada JPEG nuevo de la SD (por
   contenido, D-27) y los contadores del modelo (`S2REQ`, `EXP_READY`, `CAP_REQ`).
5. Cierra con `apaga()` (la cámara guarda sus ajustes) y deja `serie.json`, `serie.jsonl`,
   `watch-caliente.txt` y `ulog.txt`.

Uso (raíz del repo):
    # las dos NAND de la corrida se hacen una vez, con el Backup ya cambiado en el chip:
    python3 …/completa.py setting lee   build/emu435/usb5/escalera.nand --salida backup.bin
    python3 …/completa.py setting escribe build/emu435/usb5/escalera.nand backup-N.bin \\
            --salida build/emu435/autodisp/nand-auto.nand

    sh scripts/agent/pesado.sh -m 4G python3 scripts/g57/autodisparador.py build/emu435/autodisp/serie-n \\
        --nand build/emu435/autodisp/nand-auto.nand --modo nand --rtc-vivo
    … --nand build/emu435/autodisp/nand-ram.nand --modo ram --rtc-vivo

El periodo del tick (`0x10708FF`, 4 B) **no** lo puede escribir `qom-set /machine backup` (el modelo
solo escribe ajustes de 1 B, parche `181`): va siempre en la NAND.
"""
from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import shutil
import struct
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
EMU = Path("/home/nicolas/Documents/a6000/work/auditoria-427-codex/scripts/emu")
sys.path[:0] = [str(EMU), str(EMU.parent), str(RAIZ / "scripts/g57")]

import camara as C
import completa as K
import serie_435 as S

# --- los sitios de la cadena, en desplazamientos de fichero (VA == offset en `.text`) ------------
#
# Todos verificados con los bytes de la imagen instalada
# (`build/cfw435/stage/files/lib/libObj.so`, sha256 `21263ac6…`): la primera instrucción de cada
# ventana es la de la tabla del informe del 13-12 y el bloque de 0x40/0x50 B aparece **una vez** en
# el fichero, que es lo que la palanca 207 necesita para no armarla sobre otra copia.
PUERTA = 0x67DBF0       # pvt_ActionExeCaptureStart: el «TIMER_REQ_CMD» de la pulsación
PEDIDO = 0x67DA78       # (0x3100,0x753e) al ObjCamera: el pedido del autodisparador
ARMA = 0x67DE2A         # `movs r1,#1` + `str.w r1,[r4,#0x1b4]`: el armado del estado
DIRECTO = 0x67DD3A      # primera instrucción de la rama del modo 2 (el `bne` de 0x67DD38 no se tomó)
CMP = 0x66DE44          # el CMP del 0x9502 («TIMER START») y su emisión de (0x3100,0x753f)
DISPARO = 0x67E2F6      # el tick: los dos `bl 0x67b4b0` de la función (0x67e2f6 y 0x67e320)
EMISOR = 0x67B4B0       # único productor de (0x3100,0x750a) de todo el /usr
MODO = 0x688684         # pvt_ActionSetSelfTimerModefromBackup: copia 0x107010E a [+0x19c]

#: Tamaño de ventana: **0x10**, no 0x40.  Cada acceso a la ventana se traga en el anfitrión (D-43ab),
#: y con el invitado paginando el sistema se resiente: medido el 13-12-2026 con cinco ventanas de 0x40
#: el vigilante del SoC venció a los 23,3 s (`build/emu435/autodisp/serie-n`).  Con 0x10 se vigila la
#: misma primera instrucción y se paga una cuarta parte.
TAM = 0x10
VENTANAS: dict[str, tuple[int, int]] = {
    "puerta_0x67dbf0": (PUERTA, TAM),
    "pedido_0x67da78": (PEDIDO, TAM),
    "arma_0x67de2a": (ARMA, TAM),
    "cmp_0x66de44": (CMP, TAM),
    "directo_0x67dd3a": (DIRECTO, TAM),       # prueba positiva de la rama del modo 2
    "disparo_0x67e2f6": (DISPARO, 0x30),      # de 0x67e2f6 a 0x67e325: los dos `bl 0x67b4b0`
    "emisor_0x67b4b0": (EMISOR, TAM),
    "modo_0x688684": (MODO, TAM),
}

#: Las cinco de la corrida por omisión: la cadena de punta a punta sin pasar de seis ventanas en un
#: arranque (D-43ad: con diez armadas el modelo aborta).
CADENA = ("puerta_0x67dbf0", "pedido_0x67da78", "arma_0x67de2a", "cmp_0x66de44",
          "disparo_0x67e2f6")

#: Los ajustes que se leen de vuelta: los tres del autodisparador y los dos del Focus Bracket.
AJUSTES = (0x107010E, 0x10708FF, 0x1070900, 0x107020E, 0x107020F)

MODO_AJUSTE = 0x107010E     # el modo (1 B): es el que `0x67DD36` compara con 2
INTERVALO = 0x10708FF       # el periodo del tick (4 B): `[+0x1a0]` y el plazo de `0x131F28`
REPITE = 0x1070900          # REPEAT (1 B)

#: Total de la cuenta por modo (`0x67E164`, y el mismo mapa en `0x68871E`): 0 → 10 s, 1 → 2 s, 4 → 3 s.
TOTAL_MS = {0x00: 10000, 0x01: 2000, 0x04: 3000}

#: Focus Bracket ×3 con paso Grueso: los dos ajustes que el arnés ya escribe y lee de vuelta.
FB_SERIE = {0x107020E: 0x01, 0x107020F: 0x02}

# --- pantalla de disparo (D-43x/D-43av) ----------------------------------------------------------

#: Marcas de la pantalla de disparo en el OCR (medido en `build/emu435/fb753d`: «P 7 3465 EE 24w
#: FINE N 100% O AWB …»). Con una basta: el OCR del arnés pierde letras.
MARCAS_DISPARO = ("FINE", "AWB", "24M", "AUTO")

#: Marcas del menú de cuadrícula del asistente de la 4.35 (D-43av): ahí `S2` no dispara.
MARCAS_MENU = ("cuadric", "CUADRIC", "Seleccionar", "eccionar", "Linea de", "LINEA DE")


def es_disparo(texto: str) -> bool:
    """¿El OCR es la pantalla de disparo? (no el menú de cuadrícula del asistente, D-43av)."""
    if any(m in texto for m in MARCAS_MENU):
        return False
    return any(m in texto for m in MARCAS_DISPARO)


# --- ventanas y ajustes (lo que se puede probar sin QEMU) ----------------------------------------

def ventanas(libobj: Path, etiquetas: str | None = None) -> list[dict]:
    """Las ventanas de la palanca 207, con la forma que espera `serie_435.analiza_watch`.

    `etiquetas="ninguna"` no arma ninguna: es la corrida de control, sin el coste de E/S de las
    ventanas (cada acceso se traga en el anfitrión, y con el invitado paginando se nota, D-43ab).
    """
    if (etiquetas or "").strip() == "ninguna":
        return []
    pedidas = [e.strip() for e in (etiquetas or ",".join(CADENA)).split(",") if e.strip()]
    faltan = [e for e in pedidas if e not in VENTANAS]
    if faltan:
        raise SystemExit(f"ventanas desconocidas: {faltan} (hay {sorted(VENTANAS)})")
    if len(pedidas) > 6:
        raise SystemExit(f"{len(pedidas)} ventanas en un arranque: el modelo aborta con más de seis "
                         "(D-43ad)")
    return [{"etiqueta": e, "fichero": str(libobj), "off": VENTANAS[e][0],
             "va": VENTANAS[e][0], "tam": VENTANAS[e][1]} for e in pedidas]


def orden_modo(pid: int = MODO_AJUSTE, valor: int = 0x00) -> str:
    """La orden del monitor para un ajuste de 1 B (parche `181`: `PID=VALOR` en hexa)."""
    return f"qom-set /machine backup {pid:X}={valor:02x}"


def setting_bytes(valor: int, tam: int) -> bytes:
    """El valor de un ajuste con **el tamaño que le da la tabla del Backup** (no el mínimo)."""
    if not 0 <= valor < 1 << (8 * tam):
        raise ValueError(f"{valor:#x} no cabe en {tam} B")
    return valor.to_bytes(tam, "little")


def _entrada(datos: bytes, pid: int) -> tuple[int, int]:
    """(tamaño, desplazamiento) del dato de `pid` dentro del Backup, de su tabla de propiedades."""
    b = C.Backup(datos)
    e = b.entrada(pid)
    if e is None:
        raise KeyError(f"el Backup no tiene 0x{pid:X}")
    _, ptr = struct.unpack_from("<HI", datos, e)
    return ptr >> 24, ptr & 0xFFFFFF


def cambia_backup(datos: bytes, cambios: dict[int, int]) -> bytes:
    """Backup con `{pid: valor}` escrito y `Data_CalChecksum` recalculado (`ajustes_nand`)."""
    import ajustes_nand as A
    fuera = bytes(datos)
    for pid, valor in cambios.items():
        tam, _ = _entrada(fuera, pid)
        fuera = A.pon_backup(fuera, pid, setting_bytes(valor, tam))
    return fuera


#: Nombres que la cadena imprime en el log del *userland* (`0x67a340`/`0x67a290`, que escriben en
#: `0x83430000`): son la traza que el propio firmware deja cuando cada función se ejecuta, así que
#: sirven de oráculo **sin** ventanas de la palanca 207.  Medido el 13-12-2026: con `107010E = 02`
#: ninguna aparece tras el pulso (`build/emu435/autodisp/serie-n/ulog.txt`).
TRAZAS = ("TIMER_REQ_CMD", "TIMER START", "TIMER STOP", "TIMER CANCEL", "SelfTimer", "TimerC",
          "mode, keep", "Keep", "Not Keep")


def trazas_del_autodisparador(ulog: list[str]) -> dict:
    """Qué trazas de la cadena aparecen en el log del userland, con su línea."""
    fuera = {}
    for t in TRAZAS:
        lineas = [ln for ln in ulog if t in ln]
        if lineas:
            fuera[t] = lineas[:4]
    return fuera


def bases(ventanas: list[dict], watch: dict) -> dict:
    """Base del módulo que la ventana acabó mirando: `pa - VA`, por ventana.

    La palanca 207 arma sobre la **primera** copia de la firma que encuentra en la DDR, y en un
    arranque en caliente (`warm-resume=on`) hay más de una copia de `libObj`: medido el 13-12-2026,
    `0x67DBF0` quedó en una copia con base `0x85358000` y `0x66DE44` en otra con base `0x821DE000`,
    y el invitado puso a cero esa segunda página (`pc=0x4017C9A4`, `clear_page` del núcleo).  Si las
    ventanas del mismo fichero no comparten base, **no están mirando el mismo módulo** y el cero (o
    el sí) de cada una hay que leerlo con esa reserva.
    """
    fuera: dict[str, dict] = {}
    for v in ventanas:
        w = watch.get(v["etiqueta"]) or {}
        pas = [c["pa"] for c in w.get("ventanas") or []]
        fuera[v["etiqueta"]] = {"pa": pas[0] if pas else None,
                                "base": (pas[0] - v["off"]) if pas else None}
    usadas = sorted({b["base"] for et, b in fuera.items() if b["base"] is not None})
    fuera["_unica"] = {"base": usadas[0] if len(usadas) == 1 else None,
                       "bases": usadas, "una_sola": len(usadas) == 1}
    return fuera


def _intervalos(tomas: list[float]) -> list[float]:
    return [round(b - a, 1) for a, b in itertools.pairwise(tomas)]


def resumen(serie: dict) -> dict:
    """Las tres preguntas de la hipótesis, contestadas con la corrida y sin adornos.

    * (1) ¿se arma y dispara el autodisparador? — `arma` es la ventana del `str.w r1,[r4,#0x1b4]`
      (0x67DE2A) y `cmp` la del «TIMER START» (0x66DE44); `disparo` la de los dos `bl 0x67b4b0`.
    * (2) ¿corre el camino del ack `(0x3100,0x753F)` y salen tres JPEG con las tramas `0x1D`? — el
      ack sale de `0x66DF90`, dentro de `0x66DE44`: lo dice la ventana `cmp` más la cuenta de JPEG y
      de tramas `0x1D` del bus cuerpo→objetivo.
    * (3) ¿hace falta además el estado de la `ParamList` (`0x1200F017`)? — se contesta con el ack y
      con la cuenta: si el ack corre y no hay serie, el eslabón que falta es otro.
    """
    w = serie.get("watch") or {}
    dudoso = sorted(k for k, v in w.items() if v.get("busquedas") and v.get("delta_unico") is False)
    tomas = sorted((serie.get("jpegs") or {}).values())
    disparos = serie.get("disparos") or {}
    tramas_1d = serie.get("tramas_1d")
    uno = {
        "ejecutadas": sorted(k for k, v in w.items() if v.get("ejecutada")),
        "busquedas": {k: v.get("busquedas") for k, v in w.items() if v.get("busquedas")},
        "dudoso": dudoso,
        "arma": bool(w.get("arma_0x67de2a", {}).get("ejecutada")),
        "cmp": bool(w.get("cmp_0x66de44", {}).get("ejecutada")),
        "tick": bool(w.get("disparo_0x67e2f6", {}).get("ejecutada")),
        "directo": bool(w.get("directo_0x67dd3a", {}).get("ejecutada")),
        "emisor": bool(w.get("emisor_0x67b4b0", {}).get("ejecutada")),
        "jpegs": len(tomas),
        "tomas_s": [round(t, 1) for t in tomas],
        "intervalos_s": _intervalos([round(t, 1) for t in tomas]),
        "s2req": disparos.get("s2req"),
        "exp_ready": disparos.get("exp_ready"),
        "cap_req": disparos.get("orden_pide"),
        "tramas_1d": len(tramas_1d) if tramas_1d is not None else None,
        "ajustes": serie.get("ajustes_antes_del_disparo"),
    }
    uno["rama"] = ("autodisparador (estado armado)" if uno["arma"] else
                   "disparo directo (modo 2)" if (w.get("puerta_0x67dbf0", {}).get("ejecutada")
                                                 and not uno["arma"]) else
                   "no se pulsó: la puerta no se ejecutó")
    uno["prueba_rama"] = ("la rama del modo 2 (0x67DD3A) se ejecutó y el armado (0x67DE2A) no: el "
                          "`cmp r3,#2` de 0x67DD36 valió 2"
                          if uno["directo"] and not uno["arma"] else
                          "el armado se ejecutó" if uno["arma"] else
                          "sin ventana en la rama del modo 2")
    uno["veredicto"] = ("armado y disparado" if uno["arma"] and uno["tick"] else
                        "armado, sin tick" if uno["arma"] else
                        "la rama del autodisparador no se tomó")
    return uno


# --- la corrida ---------------------------------------------------------------------------------

def prepara_nand(origen: Path, destino: Path, *, ajusta: dict[int, int] | None,
                 carpeta: Path, diario) -> dict:
    """Copia la NAND y, si se pide, cambia `/setting/Backup.bin` **en el chip** (antes de arrancar).

    Se escribe en la imagen, no en la RAM del invitado, para que el ajuste esté puesto *antes* de
    que el invitado lo lea — que es la condición de la hipótesis. `ajusta=None` deja la NAND tal cual.
    """
    if destino.exists():
        destino.unlink()
    if not ajusta:
        shutil.copyfile(origen, destino)
        return {"nand": str(destino), "cambios": {}, "sha256_nand": hashlib.sha256(
            destino.read_bytes()).hexdigest()}
    shutil.copyfile(origen, destino)
    datos = K.setting_lee(destino, "Backup.bin", carpeta=carpeta / "lee")
    antes = {f"0x{pid:X}": datos[off:off + tam].hex() for pid, (tam, off)
             in ((p, _entrada(datos, p)) for p in ajusta)}
    nuevos = cambia_backup(datos, ajusta)
    leido = K.setting_escribe(destino, nuevos, "Backup.bin", salida=destino,
                              carpeta=carpeta / "escribe")
    # los mismos bytes que quedan en el chip, para `-M ...,backup-carga=` (parche 211): así el modelo
    # deja esa copia en la DDR en cada encendido, también cuando la reanudación caliente salta
    # `stage 1` (D-43az)
    (carpeta / "backup-chip.bin").write_bytes(nuevos)
    diario(fase="nand_ajustes", antes=antes, pedido={f"0x{p:X}": f"{v:#x}" for p, v in ajusta.items()},
           leido={k: v for k, v in leido.items() if k != "nand"},
           sha256_nand=hashlib.sha256(destino.read_bytes()).hexdigest())
    return {"nand": str(destino), "cambios": antes, "leido": leido}


def espera_backup(s: K.Sesion, tope: float = 180.0, cada: float = 0.2) -> dict:
    """Espera a que el invitado tenga su copia de RAM del Backup (`BK4` en `0x82EC0000`).

    Escribir el ajuste **antes** de que el invitado lo lea es la condición de la hipótesis: la copia
    de RAM la crea `backup.ko` al arrancar y `pvt_ActionSetSelfTimerModefromBackup` (`0x688684`) la
    copia a `[+0x19c]`. Se sondea la cabecera y no se duerme un tiempo fijo.
    """
    t0 = time.monotonic()
    while time.monotonic() - t0 < tope:
        try:
            cab = s.memoria(C.BASE_BACKUP, 0x100)
        except OSError:
            cab = b""
        if len(cab) == 0x100 and cab[0xC:0x10] == b"BK4\x00" and \
                struct.unpack_from("<I", cab, 4)[0] == C.Backup.COOKIE:
            return {"bk4": True, "t_s": round(time.monotonic() - t0, 1)}
        time.sleep(cada)
    return {"bk4": False, "t_s": round(time.monotonic() - t0, 1)}


def espera_disparo(s: K.Sesion, carpeta: Path, diario, *, tope: float = 240.0,
                   salir_del_menu: int = 2) -> dict:
    """Espera la pantalla de disparo con latido; si sale el menú de cuadrícula, lo cierra.

    D-43av: el asistente de la 4.35 puede dejar al invitado en el **menú de cuadrícula**
    (`ocr "Linea de cuadricula Cuadric. cuadrada … Seleccionar @ Intro"`), donde `S2` no dispara.
    D-43x: la pantalla de disparo tiene media 7,4 y `negra()` la llama negra, así que se decide con
    `viva()` (máx ≥ 100 y ≥ 1 % de píxeles > 40). No se pulsa nada mientras no haya imagen.
    """
    t0, txt, png, menus, asistente = time.monotonic(), "", None, 0, False
    iguales, previo = 0, None
    while time.monotonic() - t0 < tope:
        png = s.captura(carpeta / "vivo.png")
        txt = S.ocr(png)
        vivo = S.viva(png)
        iguales = iguales + 1 if txt == previo else 1
        previo = txt
        diario(fase="espera_disparo", t_s=round(time.monotonic() - t0, 1), vivo=vivo,
               aviso=C.aviso_fecha(txt), iguales=iguales, ocr=txt[:110])
        if vivo and es_disparo(txt):
            diario(fase="disparo_listo", t_s=round(time.monotonic() - t0, 1), ocr=txt[:110])
            return {"pantalla": True, "t_s": round(time.monotonic() - t0, 1), "ocr": txt[:200]}
        if K.dialogo(png):
            # Un diálogo de la cámara se acepta con Intro (`serie_435.ASISTENTE` cierra así el
            # aviso de PlayMemories); MENU se guarda para el aviso de fecha, que no tiene botón.
            teclas = C.teclas_dialogo(txt, iguales - 1)
            for k in teclas:
                s.tecla(k, 600)
            time.sleep(4)
            continue
        if C.aviso_fecha(txt):
            # El aviso de área/fecha no tiene botón: su camino medido es la secuencia `ASISTENTE`
            # de `serie_435` (tecla a tecla, `build/emu435/nav{,2}/nav.json`). MENU = Cancelar
            # devuelve al aviso y se queda en bucle (medido el 13-12-2026, `autodisp/a2`).
            if asistente:
                s.tecla("ret", 600)
                time.sleep(4)
                continue
            asistente = True
            for k, ms in S.ASISTENTE:
                s.tecla(k, ms)
                time.sleep(3.5)
            diario(fase="asistente", teclas=len(S.ASISTENTE))
            continue
        if vivo and menus < salir_del_menu and any(m in txt for m in MARCAS_MENU):
            menus += 1
            diario(fase="menu_cuadricula", intento=menus, ocr=txt[:150])
            s.tecla("m", 600)              # MENU cierra el menú de cuadrícula y vuelve a la vista
            time.sleep(6)
            continue
        s.tecla("s", 200)                  # latido: medio disparo no dispara (D-43q)
        time.sleep(3)
    diario(fase="sin_disparo", t_s=round(time.monotonic() - t0, 1), ocr=txt[:150],
           png=str(png) if png else None)
    return {"pantalla": False, "t_s": round(time.monotonic() - t0, 1), "ocr": txt[:200]}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("carpeta", type=Path)
    ap.add_argument("--nand", type=Path, default=S.NAND_435)
    ap.add_argument("--modo", choices=("nand", "ram"), default="nand",
                    help="nand: el ajuste del modo va en el Backup del chip (antes de leerlo); "
                         "ram: se deja el del chip y se cambia con `qom-set /machine backup`")
    ap.add_argument("--autodisp", type=lambda x: int(x, 0), default=0x00,
                    help="valor de 0x107010E (00 = 10 s, 01 = 2 s, 04 = 3 s)")
    ap.add_argument("--intervalo", type=lambda x: int(x, 0), default=0x3E8,
                    help="valor de 0x10708FF (periodo del tick, ms); el del chip necesita horas")
    ap.add_argument("--ajusta-nand", action="store_true",
                    help="escribe el modo y el intervalo en el Backup del chip (si no, usa el que traiga)")
    ap.add_argument("--fb", action="store_true", help="pone Focus Bracket ×3 y paso Grueso")
    ap.add_argument("--ventanas", help="etiquetas separadas por comas (por omisión, la cadena de 5)")
    ap.add_argument("--pulsos", type=int, default=1)
    ap.add_argument("--spc-ms", type=int, default=1500)
    ap.add_argument("--segundos", type=float, default=30.0, help="espera de la serie tras el pulso")
    ap.add_argument("--espera-disparo", type=float, default=240.0)
    ap.add_argument("--reloj", type=Path,
                    help="`reloj.bin` de una corrida anterior: con un reloj guardado el arranque no es "
                         "un primer encendido y no sale el aviso de área/fecha (D-33)")
    ap.add_argument("--frio", action="store_true",
                    help="arranque en frío (`warm-resume=off`): la DDR no conserva copias viejas de "
                         "libObj, pero el arranque completo tarda >240 s en esta NAND (medido el "
                         "13-12-2026, `build/emu435/autodisp/a1`)")
    ap.add_argument("--backup-carga", type=Path,
                    help="Backup del chip que el modelo copia a la DDR en cada encendido (palanca 211); "
                         "por omisión, el que deja `--ajusta-nand` en CARPETA/backup-chip.bin")
    ap.add_argument("--libobj", type=Path, default=RAIZ / "build/cfw435/stage/files/lib/libObj.so")
    ap.add_argument("--rtc-vivo", action="store_true",
                    help="reloj del sub-micro vivo: sin asistente de fecha (D-33), de una pieza a "
                         "la pantalla de disparo")
    a = ap.parse_args(argv)

    carpeta = a.carpeta.resolve()
    carpeta.mkdir(parents=True, exist_ok=True)
    diario = S.Diario(carpeta / "serie.jsonl")
    res: dict = {"carpeta": str(carpeta), "modo_ajuste": a.modo, "nand_origen": str(a.nand),
                 "sha256_origen": hashlib.sha256(a.nand.read_bytes()).hexdigest()}

    # 1. la NAND de la corrida y sus ajustes (los lee el invitado al arrancar)
    nand, sd = carpeta / "camara.nand", carpeta / "sd.img"
    if not nand.exists():
        ajusta: dict[int, int] = {}
        if a.ajusta_nand:
            if a.modo == "nand":
                ajusta[MODO_AJUSTE] = a.autodisp
            ajusta[INTERVALO] = a.intervalo
        res["nand"] = prepara_nand(a.nand, nand, ajusta=ajusta or None,
                                   carpeta=carpeta, diario=diario)
    if not sd.exists():
        K.sd_crea(sd)
    diario(fase="preparado", nand=str(nand), sd=str(sd),
           sha256=hashlib.sha256(nand.read_bytes()).hexdigest())

    if a.reloj and not (carpeta / "reloj.bin").exists():
        shutil.copyfile(a.reloj, carpeta / "reloj.bin")
        diario(fase="reloj", origen=str(a.reloj),
               bytes=(carpeta / "reloj.bin").stat().st_size)

    # 2. la máquina, con las ventanas de la cadena armadas en caliente
    carga = a.backup_carga or (carpeta / "backup-chip.bin" if (carpeta / "backup-chip.bin").exists()
                               else None)
    res["backup_carga"] = str(carga) if carga else None
    extra = list(S.opciones_extra(carpeta, ",lens=ekit", vigila=True, acelera=False,
                                  backup_carga=carga))
    if a.frio:
        # `-global sony-a6000.warm-resume=off` **no** vale: el modelo contesta «invalid class
        # name» y sigue con su valor. Se añade a la cadena de `-M`.
        extra[extra.index("-M") + 1] += ",warm-resume=off"
    s = K.Sesion(nand, carpeta / "vm", sd=sd, extra=tuple(extra), rtc_lost=not a.rtc_vivo,
                 env_extra={"A6K_WATCH_CALIDA_FICHERO": str(carpeta / "watch")})
    try:
        t0 = time.monotonic()
        if a.modo == "ram":
            # lo antes posible: en cuanto el invitado tenga su copia de RAM del Backup
            res["backup_temprano"] = espera_backup(s)
            res["ajuste_ram_temprano"] = C.pon_en_ram(s, MODO_AJUSTE, bytes([a.autodisp]))
            diario(fase="ajuste_ram_temprano", **res["backup_temprano"],
                   **res["ajuste_ram_temprano"])
        res["pantalla"] = espera_disparo(s, carpeta, diario, tope=a.espera_disparo)
        res["a_los_s"] = round(time.monotonic() - t0, 1)
        if not res["pantalla"]["pantalla"]:
            # Sin pantalla de disparo no se pulsa: en el menú de cuadrícula (D-43av) o con el monitor
            # apagado un `S2` no dispara y el cero no diría nada de la cadena.
            raise SystemExit("no se llegó a la pantalla de disparo: revisa serie.jsonl")
        antes = S.fotos(s)
        res["fotos_antes"] = len(antes)

        if a.fb:
            res["fb"] = {f"0x{p:X}": C.pon_en_ram(s, p, bytes([v])) for p, v in FB_SERIE.items()}
            diario(fase="focus_bracket", **res["fb"])
        if a.modo == "ram":
            res["ajuste_ram"] = C.pon_en_ram(s, MODO_AJUSTE, bytes([a.autodisp]))
            diario(fase="ajuste_ram", **res["ajuste_ram"])
        res["ajustes_antes_del_disparo"] = S.lee_ajustes(s)
        diario(fase="ajustes", **res["ajustes_antes_del_disparo"])

        vs = ventanas(a.libobj, a.ventanas)
        res["arma"] = S.arma_caliente(s, diario, vs)
        res["ventanas"] = [v["etiqueta"] for v in vs]

        s.tecla("s", 300)                  # medio disparo: despierta y arma la AE
        time.sleep(3)
        for _ in range(a.pulsos):
            s.tecla("spc", a.spc_ms)
            time.sleep(2.0)
        t_disparo = time.monotonic()
        diario(fase="disparo", spc_ms=a.spc_ms, fotos_antes=list(antes))

        tomas: dict[str, float] = {}
        while time.monotonic() - t_disparo < a.segundos:
            time.sleep(2)
            s.tecla("s", 200)                       # latido
            for ruta, sha in S.fotos(s).items():
                if antes.get(ruta) != sha and ruta not in tomas:
                    tomas[ruta] = round(time.monotonic() - t_disparo, 1)
                    diario(fase="jpeg", ruta=ruta, sha256=sha, t_s=tomas[ruta])
        res["jpegs"] = tomas
        res["n_jpegs"] = len(tomas)
        res["estado_despues"] = C.estado(s, s.captura(carpeta / "tras-serie.png"))
        registro = carpeta / "watch-caliente.txt"
        res["watch"] = S.analiza_watch(registro.read_text() if registro.exists() else "", vs)
        res["bases"] = bases(vs, res["watch"])
        diario(fase="bases", **res["bases"])
        diario(fase="watch", **{k: {kk: v[kk] for kk in ("ventanas", "lecturas", "escrituras",
                                                         "busquedas", "ejecutada", "delta",
                                                         "delta_unico")}
                                for k, v in res["watch"].items()})
        res["ajustes_despues"] = S.lee_ajustes(s)
        log = s.qemu_log()
        res["disparos"] = S.cuenta_disparos(log)
        traza = carpeta / "qemu-trace.log"
        res["tramas_lente"] = C.tramas_lente(log + "\n" + (traza.read_text()
                                                           if traza.exists() else ""))
        res["tramas_1d"] = [t for t in res["tramas_lente"] if t.get("id") == 0x1D]
        res["ulog"] = s.ulog()
        (carpeta / "ulog.txt").write_text("\n".join(res["ulog"]), errors="replace")
        res["ulog_timer"] = trazas_del_autodisparador(res["ulog"])
        res["apagado_limpio"] = s.apaga()
    finally:
        res["resumen"] = resumen(res)
        (carpeta / "serie.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))
        s.para()
    print(json.dumps(res["resumen"], ensure_ascii=False, indent=1), flush=True)
    return 0 if res["resumen"]["arma"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
