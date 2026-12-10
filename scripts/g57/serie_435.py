#!/usr/bin/env python3
"""La serie de Focus Bracket en la máquina completa, con la build 4.35 y su cueva contada.

Qué mide, en orden, y por qué así:

1. **Primer arranque de la NAND 4.35 (D-43x).** Se espera al aviso «Ajustar area/fecha/hora» con
   OCR (no a un tiempo fijo: en `build/emu435/fb435c` el aviso sale a los ~51 s y antes la pantalla
   está negra) y se cierra con **MENU = Cancelar** (`camara.listo()` ya lo documenta: el aviso no
   tiene botón naranja). Es la vía de la cámara: el diálogo se acepta con sus teclas, no se toca el
   modelo. Con `rtc-persist` y `submicro-mem` el estado del sub-micro sobrevive a los arranques.
2. **Los dos ajustes de la serie** (`0x107020E = 01` Focus Bracket ×3, `0x107020F = 02` paso Grueso)
   se escriben en la copia de RAM del Backup y **se leen de vuelta** antes de disparar.
3. **Un pulso con latido** (`spc` 1500 ms; medios disparos cada pocos segundos para que no salte el
   apagado por inactividad, D-43q/D-43t).
4. **Los JPEG de la SD** se cuentan por contenido (`K.sd_fotos`: la plantilla ya trae un DSC y el
   invitado reutiliza nombre y tamaño, D-27).
5. **Los contadores de la cueva** (`libObj` 0x10E2C20: `[tomas, N, impactos, fines]`) se buscan en la
   DDR por la firma de la cueva (base + 0x264ED8), no por un patrón de valores: así se lee la celda
   exacta de cada copia residente del módulo y se distingue «la rama llegó» de «la puerta rechazó».
6. **Las tramas del objetivo** salen de la traza `a6k_lens_frame` del modelo (`-trace`): un `0x1D` es
   el paso de enfoque (`camara.tramas_lente`).

Uso:
    python3 scripts/g57/serie_435.py [CARPETA] [--nand NAND] [--n 3] [--espera-aviso 180]
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import struct
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
EMU = Path("/home/nicolas/Documents/a6000/work/auditoria-427-codex/scripts/emu")
sys.path[:0] = [str(EMU), str(EMU.parent)]

import camara as C
import completa as K
import firma_avcam
import param_109

#: La NAND **con el CFW 4.35 instalado**.  No vale cualquiera de `build/emu435/usb*/`: medido el
#: 10-12-2026, `usb` (sha256 `a4c84e40…`) arranca con **982 secciones** y `usb2`/`usb3` con 1006, pero
#: **solo `usb5` (`56356041…`) da 1033** y deja residente la cueva de `focus_bracket_serie`
#: (`serie_435.busca_celda` → `copias`, `build/emu435/fb753c`).  Con la de 982 el arranque es el de
#: fábrica: la puerta de la `0x109` no está parcheada y la cueva no existe, así que la corrida mide
#: otro firmware (D-43aq).
NAND_435 = RAIZ / "build/emu435/usb5/escalera.nand"
NAND_434 = RAIZ / "build/emu434/usb/escalera.nand"

# La cueva de `focus_bracket_serie` en `libObj.so` (desplazamiento de fichero == VA en el módulo) y
# la celda del `.bss` que escribe. `CELDA` viene de `focus_bracket_serie.CELDA`.
CUEVA = 0x264ED8
CELDA = 0x10E2C20
FIRMA = 64                      # bytes de la cueva que se buscan en la RAM (32 bastan; 64 no cuestan)


def ahora() -> float:
    return round(time.monotonic(), 1)


class Diario:
    """JSON-lines a pantalla y a fichero: la evidencia se lee sin volver a correr nada."""

    def __init__(self, ruta: Path) -> None:
        self.ruta = ruta
        self.lineas: list[dict] = []

    def __call__(self, **kw) -> None:
        kw.setdefault("t", ahora())
        self.lineas.append(kw)
        with self.ruta.open("a") as f:
            f.write(json.dumps(kw, ensure_ascii=False) + "\n")
        print(json.dumps(kw, ensure_ascii=False), flush=True)


def ocr(png: Path) -> str:
    try:
        return C.texto(png, psm=6).replace("\n", " | ")[:220]
    except (OSError, ValueError) as e:      # tesseract ausente o PNG ilegible: se anota
        return f"OCR no disponible: {type(e).__name__}: {e}"


def viva(png: Path) -> bool:
    """¿Hay interfaz dibujada? (no basta el brillo medio: la pantalla de disparo es oscura).

    Medido en `build/emu435/despierta/`: la pantalla de disparo tras aceptar el asistente tiene
    media 7,4 —`K.negra()` la llama negra— pero max 221 y un 4 % de píxeles > 40 (iconos, barra,
    «FINE», «AWB»). El monitor apagado tiene max 0 y 0 %. El umbral separa los dos casos.
    """
    import numpy as np
    from PIL import Image
    a = np.asarray(Image.open(png).convert("L"))
    return int(a.max()) >= 100 and float((a > 40).mean()) >= 0.01


def pantalla(s: K.Sesion, carpeta: Path, nombre: str) -> tuple[Path, str]:
    png = s.captura(carpeta / nombre)
    return png, ocr(png)


def espera_aviso(s: K.Sesion, carpeta: Path, diario: Diario, tope: float = 200.0,
                 latido: bool = True) -> dict:
    """Espera a que el OCR vea el aviso «Ajustar area/fecha/hora» (no pulsa nada).

    No se pulsa a ciegas: antes de los ~15-50 s la pantalla está negra y una tecla se pierde; es lo
    que hizo creer (D-43x) que «el userland no toma las teclas». Medido: el aviso sale a los ~16 s
    (`build/emu435/serie3/serie.jsonl`) y, cuando la medida se hizo a los 100 s, las teclas sí
    responden (`build/emu435/nav/nav.json`: Intro 0,249 de píxeles cambiados).
    """
    t0, txt, png = time.monotonic(), "", None
    while time.monotonic() - t0 < tope:
        if latido:
            # D-43q/D-43t: sin teclas el invitado suspende y se apaga a los ~40 s y no vuelve.  La
            # espera del aviso **no** puede ser muda: en `build/emu435/palanca1` el `qemu.log`
            # termina en `sub-micro off data: factor 7, next 0x21 (off)` y la pantalla se quedó
            # negra los 220 s.  Medio disparo cada vuelta no dispara (es medio) y mantiene viva la
            # máquina hasta que haya pantalla que mirar.
            s.tecla("s", 200)
        time.sleep(4)
        png = s.captura(carpeta / "aviso.png")
        txt = ocr(png)
        diario(fase="espera_aviso", t_s=round(time.monotonic() - t0, 1), negra=K.negra(png),
               dialogo=K.dialogo(png), aviso=C.aviso_fecha(txt), ocr=txt[:110])
        if C.aviso_fecha(txt):
            return {"aviso_visto": True, "t_s": round(time.monotonic() - t0, 1), "ocr": txt}
    return {"aviso_visto": False, "ocr": txt}


#: El asistente de primera vez de la 4.35, medido tecla a tecla en `build/emu435/nav{,2}/nav.json`:
#: aviso → Configuración area (Intro) → Ajuste fecha/hora (Intro) → Fecha/Hora (Abajo, Intro abre el
#: modal) → Intro lo acepta → Abajo, Abajo hasta el botón → Intro acepta el asistente y sale el aviso
#: de PlayMemories → Intro lo cierra. Los `ms` son los que se midieron: Intro necesita 600 ms.
ASISTENTE = (("ret", 600), ("ret", 600), ("down", 300), ("ret", 600), ("up", 300),
             ("ret", 600), ("down", 300), ("down", 300), ("ret", 600), ("ret", 600))


def hasta_disparo(s: K.Sesion, carpeta: Path, diario: Diario, *, aviso: bool = True,
                  tope_s: float = 220.0) -> Path:
    """Completa el asistente de primera vez y espera la pantalla de disparo **con latido**.

    El invitado suspende y se apaga a los ~40-45 s sin teclas (D-43q/D-43t), así que la espera
    final pulsa medio disparo (`s`) cada pocos segundos. La secuencia del asistente está medida
    (ver `ASISTENTE`), no adivinada.
    """
    for i, (k, ms) in enumerate(ASISTENTE if aviso else (), 1):
        s.tecla(k, ms)
        time.sleep(3.5)
        png = s.captura(carpeta / f"asistente-{i:02d}.png")
        txt = ocr(png)
        diario(fase="asistente", paso=i, tecla=k, negra=K.negra(png), dialogo=K.dialogo(png),
               aviso=C.aviso_fecha(txt), ocr=txt[:110])
    # El aviso aceptado deja la cámara en la aplicación de PlayMemories (pantalla negra con el
    # userland vivo: `[HLMNG]getWidgetList() err:3`, `build/emu435/serie4`). El camino medido para
    # volver a la vista en vivo es el apagado limpio y el encendido en caliente — el mismo que usa
    # la cámara y que ya midió D-33 (`runs/d33-final`).
    if aviso:
        # D-43x: la pantalla de disparo tiene **media 7,4 y máx 221** (3,99 % de píxeles > 40), así que
        # `completa.negra()` —que mira la media— la llama negra, y pulsar la palanca `o` sobre ella
        # **apaga el monitor** (media 0,0, máx 0).  Se mira con `viva()` y solo se toca la palanca si
        # de verdad no hay imagen (máx < 100 o menos del 1 % de píxeles iluminados).  Medido el
        # 13-12-2026: con `K.negra()` el asistente de la 4.35 acababa en `palanca` ×5 y el monitor
        # quedaba apagado (`build/emu435/ack753f-a/serie.jsonl`), y de ahí no vuelve.
        for i in (1, 2, 3, 4, 5):
            png = s.captura(carpeta / f"palanca-{i}.png")
            if viva(png):
                diario(fase="palanca", intento=i, negra=False, pulsada=False, ocr=ocr(png)[:100])
                break
            s.tecla("o", 900)
            time.sleep(15)
            png = s.captura(carpeta / f"palanca-{i}.png")
            diario(fase="palanca", intento=i, negra=not viva(png), pulsada=True, ocr=ocr(png)[:100])
            if viva(png):
                break
    t0, previo, iguales, libres, negras, png = time.monotonic(), None, 0, 0, 0, carpeta / "vivo.png"
    while time.monotonic() - t0 < tope_s:
        png = s.captura(carpeta / "vivo.png")
        txt = ocr(png)
        datos = png.read_bytes()
        iguales = iguales + 1 if datos == previo else 1
        previo = datos
        negra, dialogo, aviso = not viva(png), K.dialogo(png), C.aviso_fecha(txt)
        if dialogo or aviso:
            s.tecla("ret" if dialogo else "m", 600)
            libres = 0
        elif negra:
            # El monitor apagado se enciende con la palanca; la pantalla oscura de disparo **no**:
            # pulsar `o` la apaga (medido: tras el asistente ya era la pantalla de disparo y las
            # pulsaciones de `o` la dejaban a 0). Se intenta la palanca solo de vez en cuando.
            negras += 1
            if negras % 4 == 0:
                s.tecla("o", 600)
            s.tecla("s", 200)
            libres = 0
        else:
            s.tecla("s", 200)              # latido: medio disparo, no dispara
            libres += 1
        diario(fase="hasta_disparo", t_s=round(time.monotonic() - t0, 1), negra=negra,
               dialogo=dialogo, aviso=aviso, libres=libres, iguales=iguales, ocr=txt[:110])
        if libres >= 4 and iguales >= 2:
            return png
        time.sleep(3)
    return png


# --- la palanca en caliente (modelo 207): ¿se ejecuta la acción de captura con un pulso? --------------
#
# El watchpoint físico de 199 se arma al inicializar la máquina, y con eso no se puede responder la
# pregunta de esta sesión: **la PA de las páginas de `libObj` cambia en cada arranque** (prólogo de
# `0x67DBF0` en `0x8AC26BF0` y en `0x8A345BF0` en dos corridas seguidas,
# `build/emu435/s2-base{1,2}/base.json`), así que una ventana fija mira otra página (D-43aa).  La
# propiedad `watch-calida` del modelo (parche `207`) recibe una firma del binario, la busca en la DDR y
# solapa la ventana sobre cada copia residente en el mismo arranque en que se pulsa.
PUERTA = 0x67DBF0              # `pvt_ActionExeCaptureStart` (`libObj`, desplazamiento == VA)
RAMA109 = 0x67DC30             # `movw r1,#0x109` + el `bl` del getter + el `cbz` que decide la rama
RAMA265 = 0x67DC70             # los rechazos de las líneas 0x16F/0x174 y la lectura de 0x265
SITIOS = 0x67DD40              # cubre los dos sitios del disparo (0x67DD50 y 0x67DD58)
INFRA = 0x806B24               # `InfraInput` de `libObj`: recibe la cola OSAL 0x7A0020
EMISOR = 0x67B4B0              # único productor de `0x3100:0x750a` (captura) de todo el `/usr`
TICK = 0x67E2E0                # tick del autodisparador: `0x67E2F6`/`0x67E320` vuelven a disparar
CODIFICA = 0x438C6F68          # `Stage_EncodeJpeg_MainYC` de `av-cam`: una vez por toma (G65)
# El volcado de `av-cam` **no es lineal** con la VA (como `libObj`): el desplazamiento verificado por
# bytes del gancho de la codificación es 0x385F68 (`ff f7 e2 fe`, el `bl` de fábrica que sustituye
# `scripts/g57/focus_bracket_patch.py` con `BASE = 0x43541000`), pero **esos 4 B los reescribe el
# CFW** (`bl ENVOLTORIO`): la firma de la ventana `207` se busca en la DDR, así que tiene que ser la
# de la imagen **instalada** (D-43ae).  La da `firma_avcam.ventana_codifica()`, 4 B más allá del
# gancho, donde no llega ningún parche (EMU-AVCAM-FIRMA-207).
CODIFICA_OFF = firma_avcam.CODIFICA_OFF
AVCAM = RAIZ / "analysis/rea-independent/input/av-cam.bin"

# --- ¿quién contesta el CMP del rearme? (bytes del 12-12-2026, §1 de `rea-datos-pendientes`) ------
#
# El manejador `0x66DE44` lee el parámetro `0x9502` del mensaje y solo rearma el tick si vale
# `0xF000`; en **todas** las salidas emite `(0x3100, 0x753f)` con `0x68d49c` (parámetro `0x18f`) y
# vuelve a armar el temporizador (`0x68d2cc`, `0x193`).  `0x753f` solo aparece en `libObj` (3 sitios:
# este emisor, el filtro `0x69a800` y la suscripción `0x6922a8`), así que el que **contesta** no está
# en el `/usr`: lo que sí se puede medir es si el mensaje sale, si alguien lo recibe y si el
# consumidor del `0x750a` (`0x989a54`, ver D-43ao) llega a ejecutarse.
HANDLER = 0x66DE74             # `movw r1,#0x9502`, el `bl 0x449ee8` y el `cmp.w r2,#0xf000` (0x66DE94)
RESPUESTA = 0x66DF10           # la rama «éxito» del CMP: `0x66DF4E` es el sitio que parchea la cueva
EMITE753F = 0x66DF90           # `movw r3,#0x753f` + `bl 0x68d49c`: el único emisor de (0x3100,0x753f)
FILTRO = 0x69A7F0              # arma el filtro (0x3100,0x753f) y llama al manejador en `0x69A810`
CONSUMIDOR = 0x989A54          # `GetCategoryId()==0x3100 && GetMessageId()==0x750a` (corrige D-43ao)
DESPACHO_CADENA = 0x989DCC     # llama a `0x989A54` y sigue la cadena de receptores del objeto
ENVIA = 0x132374               # empaqueta (`0x131BCC`) y manda (`0x13228C` → `0xde480`)
REARME = 0x131F28              # `bl 0x131F28`: el rearme del tick que parchea la cueva de la serie

# --- ¿quién dispara el bloque del `0x753f`? (bytes leídos el 13-12-2026) --------------------------
#
# La cadena, instrucción a instrucción, en `build/cfw435/stage/files/lib/libObj.so`:
#
#   `0x69A204` volca el estado (`(FocusState, FocusType, FocusWindow)`, `(CapSS, CapF, CapISO)`,
#   `PantiltInfo`) y **antes** busca el primer id ausente de la `ParamList` recorriendo
#   `0x1200F001..0x1200F03E` (`ldr r5,[pc]` en `0x69A22E` → `0x1200F001`; el tope, `0x1200F03F`,
#   en `0x69A448`): `bl 0x42abdc` (get del id) y, al primero que **no** está, sale del bucle
#   (`0x69A25C`) y loguea el id (`0x69A24C` → `0x67a24e`).
#   Al final, `0x69A3A4` `mov r0,r5` + `0x69A3A6` `ldr r1,[r7,#0x14]` + `0x69A3A8` `bl 0x691a10`.
#
#   `0x691A10` resta `0x1200F001` (`ldr r3,[pc]` en `0x691A10` → `0xEDFF0FFF`, `adds r3,r0,r3`,
#   `cmp r3,#0x3d`) y salta por `tbh` (`0x691A26`, tabla en `0x691A2A`): el **caso 22** es el id
#   `0x1200F017` y aterriza en `0x6922A8`; los casos 1/3/4/5 emiten `0x7501`/`0x7509`/`0x7507`/`0x750b`.
#
#   `0x6922A8` `movw r0,#0x753f` + `ldr r1,[pc]` (pool `0x6925F8` = `0x3100753F`) + `b 0x691ACC`;
#   `0x691ACC` `mov r2,r4` + `bl 0x6908CC`; y `0x6908CC` construye el mensaje con
#   `ObjMsg(0x3100,0x753F)` + `Param<int,7>(0xF000)` + `AddParam(0x9502)` y lo envía (`0x690868`).
#
# O sea: **el ack del `0x753f` no lo pide un mensaje entrante, lo emite el volcado de estado cuando
# el primer id ausente es exactamente `0x1200F017`**.  Estas seis ventanas separan «el volcado corre»
# de «el despachador recibe `0x1200F017`».
ESTADO = 0x69A204              # el volcado de estado: `push.w` + el `ldr r5,#0x1200F001`
LLAMADA = 0x69A3A8             # `bl 0x691a10` con r0 = primer id ausente, r1 = su valor
NOTIFICA = 0x691A10            # el despachador por id ausente (`tbh` en 0x691A26)
ACK753F = 0x6922A8             # caso 22 = `0x1200F017`: `movw r0,#0x753f` + `b 0x691acc`
COLA_ACK = 0x691ACC            # cola común de los ack: `mov r2,r4` + `bl 0x6908cc`
ACK_CONSTRUCTOR = 0x6908CC     # `ObjMsg(0x3100,id)` + `Param<int,7>(0xf000)` + `AddParam(0x9502)`
#: El `/usr/lib/libScalarDaemon.so` que el invitado carga (el del `.dat`, idéntico al de la 4.34/4.35
#: en estos sitios; el CFW no lo reescribe: el paquete 4.35 solo trae `libObj`, `viewUnified*`,
#: `libmprctrl` y `CautionConfig`).  Sirve para seguir el mensaje `0x3100:0x750a` **dentro del
#: invitado**: si el pulso llega a su despacho, estas tres ventanas lo cuentan por ejecución.
DAEMON = (RAIZ / "firmware/extracted/fw321/firmware.tar_unpacked/0700_part_image/"
                 "dev/nflasha15_unpacked_unpacked/lib/libScalarDaemon.so")
DESPACHO = 0xF9AE4             # `CommandProcessorFactory::createProcessor(MESSAGE_ID)`: el escalón
SDCOM = 0xF9E44                # `CommandProcessorFactory::createProcessor(SDComMsg&)`: saca el id
AUDIO = 0x13A498               # `CommandProcessorFactoryAudio::createProcessor`: la clase 0x3100
AVCAM_DELTA = 0x43540E10       # VA − desplazamiento en el volcado de `av-cam`: el literal de 0x1E997C
                               # (0x00F90139, el parámetro del pin) es el que carga 0x4372A760 desde 0x4372A78C
AVCAM_TECLA = 0x4372A758       # la función de `av-cam` que lee el pin del disparador (0x43B5E0CC)
AVCAM_PIN_OFF = AVCAM_TECLA - AVCAM_DELTA   # su desplazamiento en el volcado: 0x1E9948
TAM_VENTANA = 0x40
#: DDR del invitado donde vive el heap de usuario (la copia cálida restaura 0x42FFF000-0x4409CE00 y
#: las secciones de la WBI de la cámara llegan a 0x56xxxxxx: por debajo de 0xA0000000 está todo).
RANGO_109 = (0x80000000, 0xA0000000)


def ventanas_arma(libobj: Path) -> list[dict]:
    """Las ventanas de la pregunta, en desplazamientos de fichero (nunca en PA: D-43w)."""
    return [
        {"etiqueta": "puerta_0x67dbf0", "fichero": str(libobj), "off": PUERTA,
         "va": PUERTA, "tam": TAM_VENTANA},
        {"etiqueta": "rama109_0x67dc30", "fichero": str(libobj), "off": RAMA109,
         "va": RAMA109, "tam": TAM_VENTANA},
        {"etiqueta": "rama265_0x67dc70", "fichero": str(libobj), "off": RAMA265,
         "va": RAMA265, "tam": TAM_VENTANA},
        {"etiqueta": "sitios_0x67dd50", "fichero": str(libobj), "off": SITIOS,
         "va": SITIOS, "tam": TAM_VENTANA},
        {"etiqueta": "cueva_0x264ed8", "fichero": str(libobj), "off": CUEVA,
         "va": CUEVA, "tam": TAM_VENTANA},
        {"etiqueta": "infra_0x806b24", "fichero": str(libobj), "off": INFRA,
         "va": INFRA, "tam": TAM_VENTANA},
        {"etiqueta": "avcam_pin_0x1e9948", "fichero": str(AVCAM),
         "off": AVCAM_PIN_OFF, "va": AVCAM_TECLA, "tam": TAM_VENTANA},
        # Quién emite la orden de captura y quién codifica la toma: si la serie cuelga del emisor
        # (`0x67B4B0`) o de `Stage_EncodeJpeg` de `av-cam`, estas dos ventanas son la prueba.
        {"etiqueta": "emisor_0x67b4b0", "fichero": str(libobj), "off": EMISOR,
         "va": EMISOR, "tam": TAM_VENTANA},
        {"etiqueta": "tick_0x67e2e0", "fichero": str(libobj), "off": TICK,
         "va": TICK, "tam": TAM_VENTANA},
        # La codificación de `av-cam`: la firma de la **imagen instalada**, no la de fábrica (D-43ae).
        {"etiqueta": "codifica_0x438c6f6c", "fichero": str(firma_avcam.FICHERO),
         "off": CODIFICA_OFF, "va": firma_avcam.direccion(CODIFICA_OFF), "tam": TAM_VENTANA},
        # El CMP del rearme y su respuesta: el manejador (`0x66DE44`), la rama de éxito, el único
        # emisor de (0x3100,0x753f) y el filtro que se lo entrega al manejador.
        {"etiqueta": "handler_0x66de74", "fichero": str(libobj), "off": HANDLER,
         "va": HANDLER, "tam": TAM_VENTANA},
        {"etiqueta": "respuesta_0x66df10", "fichero": str(libobj), "off": RESPUESTA,
         "va": RESPUESTA, "tam": TAM_VENTANA},
        {"etiqueta": "emite753f_0x66df90", "fichero": str(libobj), "off": EMITE753F,
         "va": EMITE753F, "tam": TAM_VENTANA},
        {"etiqueta": "filtro_0x69a7f0", "fichero": str(libobj), "off": FILTRO,
         "va": FILTRO, "tam": TAM_VENTANA},
        # El consumidor de `0x3100:0x750a` (D-43ao): su despacho de cadena y el envío del mensaje.
        {"etiqueta": "consumidor_0x989a54", "fichero": str(libobj), "off": CONSUMIDOR,
         "va": CONSUMIDOR, "tam": TAM_VENTANA},
        {"etiqueta": "despacho_0x989dcc", "fichero": str(libobj), "off": DESPACHO_CADENA,
         "va": DESPACHO_CADENA, "tam": TAM_VENTANA},
        {"etiqueta": "envia_0x132374", "fichero": str(libobj), "off": ENVIA,
         "va": ENVIA, "tam": TAM_VENTANA},
        {"etiqueta": "rearme_0x131f28", "fichero": str(libobj), "off": REARME,
         "va": REARME, "tam": TAM_VENTANA},
        # El eslabón que falta: el volcado de estado que emite el ack del `0x753f` por id ausente.
        {"etiqueta": "estado_0x69a204", "fichero": str(libobj), "off": ESTADO,
         "va": ESTADO, "tam": TAM_VENTANA},
        {"etiqueta": "llamada_0x69a3a8", "fichero": str(libobj), "off": LLAMADA,
         "va": LLAMADA, "tam": TAM_VENTANA},
        {"etiqueta": "notifica_0x691a10", "fichero": str(libobj), "off": NOTIFICA,
         "va": NOTIFICA, "tam": TAM_VENTANA},
        {"etiqueta": "ack753f_0x6922a8", "fichero": str(libobj), "off": ACK753F,
         "va": ACK753F, "tam": TAM_VENTANA},
        {"etiqueta": "cola_ack_0x691acc", "fichero": str(libobj), "off": COLA_ACK,
         "va": COLA_ACK, "tam": TAM_VENTANA},
        {"etiqueta": "ack_ctor_0x6908cc", "fichero": str(libobj), "off": ACK_CONSTRUCTOR,
         "va": ACK_CONSTRUCTOR, "tam": TAM_VENTANA},
        # El consumidor del mensaje, dentro del invitado (`libScalarDaemon.so`): la entrada que
        # saca el id del `SDComMsg` (`0xF9E44`), el escalón id→clase (`0xF9AE4`) y el procesador
        # de la clase `0x3100` (`0x13A498`, la fábrica de Audio: ver `reports/` de esta sesión).
        {"etiqueta": "daemon_sdcom_0xf9e44", "fichero": str(DAEMON), "off": SDCOM,
         "va": SDCOM, "tam": TAM_VENTANA},
        {"etiqueta": "daemon_despacho_0xf9ae4", "fichero": str(DAEMON), "off": DESPACHO,
         "va": DESPACHO, "tam": TAM_VENTANA},
        {"etiqueta": "daemon_audio_0x13a498", "fichero": str(DAEMON), "off": AUDIO,
         "va": AUDIO, "tam": TAM_VENTANA},
    ]


#: Tope de lecturas **por ventana** de la palanca 207.  Ojo: el tope se gasta también con las
#: lecturas que hace el propio arnés (`pmemsave` de `busca_celda` barre la DDR en trozos de 64 MiB),
#: así que 96 se agotaba antes del pulso y un «cero búsquedas» podía ser el tope, no el invitado
#: (medido el 10-12-2026 en `build/emu435/fb753c`: la ventana del consumidor quedó en 64 de 96).
LECTURAS = 4000


def orden_arma(v: dict, lecturas: int = LECTURAS) -> str:
    """La orden del monitor: la propiedad 207 espera `fichero:desplazamiento:tamaño[:lecturas]`."""
    return (f"qom-set /machine watch-calida {v['fichero']}:{v['off']:#x}:{v['tam']:#x}:{lecturas}")


def filtra_ventanas(ventanas: list[dict], etiquetas: str | None) -> list[dict]:
    """Deja solo las ventanas pedidas (D-43ad: con diez armadas en el mismo arranque QEMU aborta)."""
    if not etiquetas:
        return ventanas
    pedidas = [e.strip() for e in etiquetas.split(",") if e.strip()]
    fuera = [v for v in ventanas if v["etiqueta"] in pedidas]
    faltan = [e for e in pedidas if e not in {v["etiqueta"] for v in fuera}]
    if faltan:
        raise SystemExit(f"ventanas desconocidas: {faltan}")
    return fuera


def arma_caliente(s: K.Sesion, diario: Diario, ventanas: list[dict], lecturas: int = LECTURAS) -> list[dict]:
    """Arma las ventanas una a una y guarda lo que contesta el monitor (una línea por ventana)."""
    salida = []
    for v in ventanas:
        orden = orden_arma(v, lecturas)
        texto = s.hmp(orden)
        salida.append({"etiqueta": v["etiqueta"], "orden": orden, "monitor": texto.strip()[-300:]})
        diario(fase="arma", **salida[-1])
    return salida


def rearma_caliente(s: K.Sesion, diario, ventanas: list[dict], intentos: int = 8,
                    espera_s: float = 3.0) -> dict:
    """Reintenta armar las ventanas **que no se armaron**, con latido entre intentos.

    Medido el 12-12-2026 (`build/emu435/diag750b`): al armar antes del pulso, la firma de
    `libScalarDaemon.so+0xF9E44` y `+0xF9AE4` no está en la DDR —el módulo se pagina por demanda y su
    despacho solo se toca cuando llega un mensaje— mientras que la de `0x13A498` sí estaba.  Un
    «no se arma» antes del pulso no dice nada; armarla después sí.  Se para cuando todas están.
    """
    res: dict[str, dict] = {}
    pendientes = list(ventanas)
    for i in range(1, intentos + 1):
        for v in list(pendientes):
            texto = s.hmp(orden_arma(v)).strip()
            armada = "copia(s) residentes" in texto
            res[v["etiqueta"]] = {"armada": armada, "intentos": i, "monitor": texto[-160:]}
            diario(fase="rearma", etiqueta=v["etiqueta"], n=i, armada=armada,
                   monitor=texto[-160:])
            if armada:
                pendientes.remove(v)
        if not pendientes:
            break
        s.tecla("s", 250)
        time.sleep(espera_s)
    for v in pendientes:                       # las que nunca se armaron quedan con su último estado
        res.setdefault(v["etiqueta"], {"armada": False, "intentos": intentos})
    return res


RE_ARMADO = re.compile(r"== armado en caliente firma=(?P<firma>.+) pa=0x(?P<pa>[0-9a-f]+) "
                       r"tam=0x(?P<tam>[0-9a-f]+) lecturas=(?P<lect>\d+) ==")
RE_ACCESO = re.compile(r"^(?P<ms>\d+) ms (?P<tipo>lectura|escritura)\s+pa=0x(?P<pa>[0-9a-f]+) "
                       r"tam=(?P<tam>\d+) valor=0x(?P<valor>[0-9a-f]+) "
                       r"(?P<quien>cpu|dispositivo)=(?P<cpu>-?\d+) pc=0x(?P<pc>[0-9a-f]+)")


def orden_arma_captura(ventana: dict, lecturas: int = 96) -> str:
    """La orden de la palanca **208** (`captura-orden`): el mismo formato que 207.

    La diferencia no está en el texto sino en lo que hace el modelo con la ventana: cada
    búsqueda de instrucción en la primera instrucción de la función firmada la toma por una
    entrada en ella y pide **una captura CAIF más** (`a6k_orden_pide`, `hw/arm/sony_a6000.c`).
    Es el HLE del pedido `0x3100:0x750a` del objeto, que en la cámara consume la capa del
    daemon escalar y en el modelo no tiene consumidor (D-43ai/D-43al).
    """
    return f"qom-set /machine captura-orden {ventana['fichero']}:{ventana['off']:#x}:{ventana['tam']:#x}:{lecturas}"


def arma_orden(s: K.Sesion, diario: Diario, libobj: Path, intentos: int = 20,
               espera_s: float = 2.0) -> dict:
    """Arma la palanca 208 **reintentando** hasta que la firma esté en la DDR.

    La ventana de 207/208 se arma sobre la copia **residente** del módulo.  La página del
    emisor (`0x67B4B0`) no está en la DDR hasta que alguien la toca: medido el 09-12-2026,
    el mismo `qom-set` contesta «1 copia(s) residentes» en una corrida
    (`build/emu435/serie435r/serie.jsonl`) y «la firma … no esta en la DDR: no se arma
    nada» en la siguiente con el mismo binario y el mismo momento del arranque
    (`build/emu435/serie435s`).  Se reintenta con medio disparo entre intentos (que es lo
    que hace que el invitado trabaje) y se para al primer armado.
    """
    ventana = orden_ventana(libobj)
    orden = orden_arma_captura(ventana)
    res: dict = {"orden": orden, "intentos": []}
    for i in range(1, intentos + 1):
        texto = s.hmp(orden).strip()
        armado = "copia(s) residentes" in texto
        res["intentos"].append({"n": i, "armado": armado, "monitor": texto[-160:]})
        diario(fase="orden_intento", n=i, armado=armado, monitor=texto[-160:])
        if armado:
            break
        s.tecla("s", 250)
        time.sleep(espera_s)
    res["armado"] = bool(res["intentos"] and res["intentos"][-1]["armado"])
    return res


#: La ventana de la palanca 208 es de **4 B** (la primera instrucción), no de 0x40: el solape de
#: E/S de la ventana 207 se paga en cada acceso a esos bytes, y medido el 09-12-2026 el invitado
#: pierde sus plazos con ella puesta (`build/emu435/serie435v`: `VD_Pre wait timeout` y 0 JPEG;
#: `serie435w`: `cxd4115-wdt: watchdog expired`, reinicio y 0 `S2REQ`). Para contar entradas basta
#: la búsqueda de la primera instrucción (`a6k_orden_pide` solo mira `off < 4`).
TAM_ORDEN = 0x4


def orden_ventana(libobj: Path) -> dict:
    """La ventana de la palanca 208: el emisor del pedido de captura (`0x67B4B0`)."""
    return {"etiqueta": "orden_0x67b4b0", "fichero": str(libobj), "off": EMISOR,
            "va": EMISOR, "tam": TAM_ORDEN}


def analiza_watch(texto: str, ventanas: list[dict]) -> dict:
    """Cuenta por ventana los accesos anotados y, sobre todo, las **búsquedas de instrucción**.

    La ventana reenvía los accesos a la RAM y anota cada uno con su PC.  Dos cuentas distintas:

    * **lecturas/escrituras**: quién toca esos bytes (por PA, atribuida con la línea
      `== armado en caliente firma=… pa=… ==`; la PA no se deduce de la VA, D-43w).
    * **búsquedas**: lecturas de ≤4 B hechas por una **CPU** con el **mismo desplazamiento de página**
      que la PA leída (`(pa − pc) % 0x1000 == 0`).  Una búsqueda de instrucción se sirve así —2 B por
      instrucción Thumb— y el modelo anota el PC, que es la VA de la instrucción: la pareja (pa, pc)
      demuestra que esa página se ejecutó.  Medido en `build/emu435/palanca2`: `pa=0x8372a94c
      valor=0xb510 pc=0x4372a94c` es el `push {r4, lr}` de `av-cam`.  No se compara el PC con la VA
      *supuesta* de la ventana (la base del módulo no se deduce, D-43w): el desplazamiento de página
      sí es invariante.

    **D-43au (13-12-2026): el desplazamiento de página solo no basta.**  El invitado reutiliza
    páginas físicas dentro de una misma corrida —medido en `build/emu435/ack753f-e`: los 0x40 B de la
    ventana de `0x6922A8` (PA `0x8CABF2A8`) los reescriben `pc=0x3F01497C` a los 112 s y
    `pc=0x3F005100` a los 142 s con código que no es el del caso 22— así que cualquier PC cuyo
    desplazamiento de página coincida entra como «búsqueda» sin serlo (en esa corrida las 18 de
    `0x691A10` llevan `delta = 0x86AB4000`, que no puede ser el de `libObj`: la base saldría
    negativa).  Por eso se guarda **`deltas`** y `ejecutada` exige `delta_unico` (un solo
    desplazamiento en todas las búsquedas de esa ventana), que es la condición que sí cumplía la del
    consumidor de `build/emu435/fb753d` (385 búsquedas, todas con el mismo `delta`).
    """
    por_etiqueta = {v["etiqueta"]: {"fichero": v["fichero"], "off": v["off"],
                                    "va": v.get("va", v["off"]),
                                    "ventanas": [], "lecturas": 0, "escrituras": 0,
                                    "busquedas": 0, "pcs": [], "delta": None,
                                    "deltas": [], "delta_unico": None, "copias": [],
                                    "ejecutada": False}
                    for v in ventanas}
    for linea in texto.splitlines():
        m = RE_ARMADO.search(linea)
        if m:
            firma = m.group("firma")
            for v in ventanas:
                # El registro lleva la ruta con la que se armó; la etiqueta se casa por el nombre del
                # fichero y el desplazamiento, no por la ruta completa (la corrida pudo armarla con
                # otra raíz o con un enlace).
                if (firma.endswith(f"+0x{v['off']:x}")
                        and firma.rsplit("+0x", 1)[0].split("/")[-1]
                        == v["fichero"].split("/")[-1]):
                    por_etiqueta[v["etiqueta"]]["ventanas"].append(
                        {"pa": int(m.group("pa"), 16), "tam": int(m.group("tam"), 16),
                         "lecturas": 0, "escrituras": 0, "busquedas": 0, "deltas": [], "pcs": []})
                    break
            continue
        a = RE_ACCESO.match(linea)
        if not a:
            continue
        pa, pc = int(a.group("pa"), 16), int(a.group("pc"), 16)
        for d in por_etiqueta.values():
            for w in d["ventanas"]:
                if not (w["pa"] <= pa < w["pa"] + w["tam"]):
                    continue
                if a.group("tipo") == "lectura":
                    d["lecturas"] += 1
                    w["lecturas"] += 1
                else:
                    d["escrituras"] += 1
                    w["escrituras"] += 1
                if (a.group("quien") == "cpu" and int(a.group("cpu")) >= 0
                        and int(a.group("tam")) <= 4 and (pa - pc) % 0x1000 == 0):
                    d["busquedas"] += 1
                    w["busquedas"] += 1
                    d["delta"] = pa - pc
                    if pa - pc not in d["deltas"]:
                        d["deltas"].append(pa - pc)
                    if pa - pc not in w["deltas"]:
                        w["deltas"].append(pa - pc)
                    if len(d["pcs"]) < 8:
                        d["pcs"].append({"ms": int(a.group("ms")), "pa": pa, "pc": pc,
                                         "cpu": int(a.group("cpu"))})
                break
            else:
                continue
            break
    for d in por_etiqueta.values():
        # D-43au: con más de un desplazamiento la ventana mezcla copias (o una página que cambió de
        # dueño), y entonces ni el cero ni el recuento dicen qué se ejecutó.
        d["delta_unico"] = len(d["deltas"]) == 1 if d["deltas"] else None
        d["ejecutada"] = d["busquedas"] > 0
        # D-43ax: la palanca 207 arma **una ventana por copia residente**.  La cuenta por copia es la
        # que permite decir en cuál se ejecutó la función cuando hay tres copias de `libObj`: la PA de
        # cada ventana da la base (`pa − off`) y las búsquedas de esa ventana, su delta.
        d["copias"] = [{"pa": w["pa"], "tam": w["tam"], "base": w["pa"] - d["off"],
                        "lecturas": w["lecturas"], "escrituras": w["escrituras"],
                        "busquedas": w["busquedas"], "deltas": w["deltas"],
                        "delta_unico": len(w["deltas"]) == 1 if w["deltas"] else None,
                        "ejecutada": w["busquedas"] > 0, "pcs": w["pcs"]}
                       for w in d["ventanas"]]
        # `ventanas` se queda con la forma de siempre (`pa`, `tam`): es lo que leen `bases()` y las
        # pruebas del arnés desde el 13-12; la cuenta por copia va en `copias`.
        d["ventanas"] = [{"pa": c["pa"], "tam": c["tam"]} for c in d["copias"]]
    return por_etiqueta


def busca_109(s, desde: int, hasta: int, trozo: int = 0x4000000, *,
              valor: int | None = None) -> list[dict]:
    """Barre la DDR a trozos y devuelve los nodos de la `ParamList` con el id `0x109` (`param_109`).

    Se busca en la **memoria**, no en la VA: el invitado reparte páginas por demanda y la PA de los
    nodos cambia en cada arranque (D-43w). Los nodos se deduplican por PA: la misma celda puede caer
    dos veces si el trozo se solapa con otro.
    """
    fuera: list[dict] = []
    vistos: set[int] = set()
    for pa in range(desde, hasta, trozo):
        n = min(trozo, hasta - pa)
        datos = s.memoria(pa, n)
        for c in param_109.nodos(datos, pa, valor=valor):
            if c["pa"] not in vistos:
                vistos.add(c["pa"])
                fuera.append(c)
    return fuera


#: Los ajustes que se leen de vuelta antes y después del pulso.  Los seis primeros son la serie
#: (Focus Bracket y su paso, `0x107020E`/`0x107020F`) y el resto los tres que
#: `pvt_ActionSetSelfTimerModefromBackup` (`libObj` 0x688684) copia al objeto: `0x107010E` decide la
#: rama (`[+0x19c] == 2` es «sin autodisparador», `0x67DD40`) y `0x10708FF`/`0x1070900` son el
#: periodo del tick y el REPEAT de la serie.
AJUSTES = (0x107020C, 0x107020D, 0x107020E, 0x107020F, 0x1070210, 0x1070211,
           0x107010E, 0x10708FF, 0x1070900)


def lee_ajustes(s: K.Sesion) -> dict:
    lector = C.lector_backup(s)
    return {f"0x{i:07X}": (b.hex() if (b := C.backup(s, i, lector=lector)) else None)
            for i in AJUSTES}


def fotos(s: K.Sesion) -> dict[str, str]:
    return K.sd_fotos(s.sd) if getattr(s, "sd", None) else {}


def cuenta_disparos(log: str) -> dict:
    """Los contadores del disparo, que no dependen del nombre ni del contenido del JPEG.

    Cada captura deja un `S2REQ high` y un `EXP_READY high` en el modelo (handshake CAIF), y la
    palanca 208 deja una línea por entrada en el emisor con **tres** respuestas posibles:

    * `primera entrada` — la orden es la de la propia pulsación y todavía no hay ninguna toma
      terminada: no se encadena (D-43am);
    * `CAP_REQ` — se pide una captura más (el HLE del pedido `0x3100:0x750a`);
    * `ya hay una toma en vuelo, se ignora` — una sola toma por pedido.
    """
    return {"s2req": log.count("S2REQ high"), "exp_ready": log.count("EXP_READY high"),
            "orden": log.count("orden de captura del objeto"),
            "orden_pide": log.count("CAP_REQ"),
            "orden_en_vuelo": log.count("ya hay una toma en vuelo"),
            "orden_primera": log.count("primera entrada")}


def busca_celda(s: K.Sesion, diario: Diario, desde: int = 0x80000000,
                hasta: int = 0xC0000000, trozo: int = 0x4000000, *,
                firma: Path | None = None, cueva: int = CUEVA) -> dict:
    """Busca la copia residente de la cueva y su celda, y barre la DDR por el patrón de la celda.

    Dos medidas independientes, porque la celda vive al final del `.bss` del módulo y las páginas
    del `.bss` **no** se asignan hasta que alguien las toca (si la cueva no ha corrido, leer
    `base + CELDA` devuelve memoria de otra cosa):

    * **por firma**: los 64 B de la cueva en la DDR dan la base de cada copia residente; se lee
      `base + CELDA` y se dice si parece la celda (`N` en la tabla y `impactos >= 1`).
    * **por patrón**: `[tomas, N, impactos, fines]` con `N` de la tabla, `1 <= impactos < 10 000`,
      `impactos <= fines < 10 000` y `tomas <= N`, en cualquier parte de la DDR.

    El patrón solo es concluyente si aparece **uno**: es la forma de ver la celda cuando su base no
    se puede derivar (el `.bss` no sigue al texto).
    """
    import numpy as np

    firma = firma or (RAIZ / "build/cfw435/stage/files/lib/libObj.so")
    if not firma.is_file():
        diario(fase="celda", error=f"falta {firma}")
        return {"copias": [], "patron": []}
    with firma.open("rb") as f:
        f.seek(cueva)
        aguja = np.frombuffer(f.read(FIRMA), dtype=np.uint8)
    copias, patron = [], []
    ns = (0, 3, 5, 10, 15, 20, 30)
    for pa in range(desde, hasta, trozo):
        d = np.frombuffer(s.memoria(pa, trozo), dtype=np.uint8)
        if d.size < trozo:
            continue
        for i in np.flatnonzero(d == aguja[0]):
            i = int(i)
            if i + FIRMA <= d.size and np.array_equal(d[i:i + FIRMA], aguja):
                base = pa + i - cueva
                celda = base + CELDA
                if not 0 < celda < 0x100000000 - 16:
                    continue
                tomas, n, impactos, fines = struct.unpack("<4I", s.memoria(celda, 16))
                copias.append({"pa_cueva": pa + i, "base": base, "pa_celda": celda, "tomas": tomas,
                               "n": n, "impactos": impactos, "fines": fines,
                               "parece_celda": n in ns and 1 <= impactos < 10000 and impactos <= fines})
        # patrón de la celda, alineado a 4 B, vectorizado
        v = np.frombuffer(d[:d.size - d.size % 4].tobytes(), dtype="<u4")
        ok = ((v[:-3] <= 30) & np.isin(v[1:-2], ns) & (v[2:-1] >= 1) & (v[2:-1] < 10000)
              & (v[3:] >= v[2:-1]) & (v[3:] < 10000))
        for j in np.flatnonzero(ok)[:20]:
            patron.append({"pa": pa + 4 * int(j), "tomas": int(v[j]), "n": int(v[j + 1]),
                           "impactos": int(v[j + 2]), "fines": int(v[j + 3])})
    diario(fase="celda", copias=copias, patron=len(patron))
    return {"copias": copias, "patron": patron}


def opciones_extra(carpeta: Path, objetivo: str, *, vigila: bool, acelera: bool,
                   backup_carga: Path | None = None) -> tuple[str, ...]:
    """Las opciones de `-M` y de traza de la corrida, en un sitio que se puede probar sin QEMU.

    D-43ak: `-accel tcg,thread=multi,tb-size=64` se puso por el solape de E/S de las ventanas 207
    (D-43ab lo necesitaba por memoria: 2,05 GB con la caché de TB de fábrica), pero medido junto al
    disparo lo deja en `S2REQ` 0 aunque la pantalla de disparo esté delante.  Por eso la aceleración
    **se pide** (`--acelera`) y no se hereda: una corrida con ventanas armadas tiene que poder
    disparar, o no mide el disparo.  El coste de no pedirla es memoria del anfitrión, no fidelidad.
    """
    # `backup-carga` (parche 211) hace que el modelo copie el `/setting/Backup.bin` del chip a la PA
    # de su cabecera en **cada** encendido, como Loader3 (tema-06 §4).  Sin él, la reanudación
    # caliente salta `stage 1` y la DDR conserva la copia del encendido anterior (D-43az).  Se pasa
    # solo si se da el fichero: la palanca está apagada por omisión.
    maquina = (f"sony-a6000,rtc-persist={carpeta / 'reloj.bin'},"
               f"submicro-mem={carpeta / 'micro.bin'}{objetivo}")
    if backup_carga is not None:
        maquina += f",backup-carga={Path(backup_carga).resolve()}"
    extra = ("-M", maquina,
             "-trace", "enable=a6k_lens_frame", "-D", str(carpeta / "qemu-trace.log"))
    if vigila and acelera:
        extra = (*extra, "-accel", "tcg,thread=multi,tb-size=64")
    return extra


def copia_calida(carpeta: Path, diario: Diario) -> dict:
    """Los volcados de la palanca `199` (`A6K_COPIA_CALIDA`): origen y destino del `memcpy` de LIRO.

    El origen (`<prefijo>-origen.bin`) es la copia cálida **antes** de copiarse: es la RAM con la
    que amanece el arranque en caliente, así que un valor que ya esté ahí no lo ha escrito nadie del
    invitado en este arranque. El bloque del registro (`-x.bin`) es una página de contexto.
    """
    salida = {}
    for sufijo in ("origen.bin", "destino.bin", "origen-x.bin", "destino-x.bin", "eventos.txt"):
        f = carpeta / f"calida-{sufijo}"
        if f.exists():
            salida[sufijo] = {"ruta": str(f), "bytes": f.stat().st_size}
    diario(fase="copia_calida", **{k: v["bytes"] for k, v in salida.items()})
    return salida


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("carpeta", nargs="?", type=Path, default=RAIZ / "build/emu435/serie")
    ap.add_argument("--nand", type=Path, default=NAND_435)
    ap.add_argument("--n", type=int, default=3)
    ap.add_argument("--spc-ms", type=int, default=1500, help="pulsación de S2 (ms)")
    ap.add_argument("--pulsos", type=int, default=1, help="pulsos de S2 separados 2 s (el modelo solo encadena si S2 sube con la trama abierta)")
    ap.add_argument("--espera-aviso", type=float, default=200.0)
    ap.add_argument("--espera-serie", type=float, default=180.0)
    ap.add_argument("--libobj", type=Path, help="libObj parcheado del que se saca la firma de la cueva")
    ap.add_argument("--cueva", type=lambda x: int(x, 0), default=CUEVA)
    ap.add_argument("--rtc-vivo", action="store_true",
                    help="reloj del sub-micro vivo (batería puesta): sin aviso de fecha (D-33)")
    ap.add_argument("--arma", action="store_true",
                    help="arma la palanca 207 en caliente (puerta, sitios, cueva, InfraInput, av-cam) antes del pulso")
    ap.add_argument("--ventanas",
                    help="lista de etiquetas separadas por comas; por omisión se arman las diez "
                         "(con más de seis en un arranque el modelo aborta: D-43ad)")
    ap.add_argument("--orden", action="store_true",
                    help="arma la palanca 208 (captura-orden) sobre el emisor 0x67B4B0: cada ejecución "
                         "del pedido de captura del objeto arranca una captura CAIF más (HLE, D-43al)")
    ap.add_argument("--param109", action="store_true",
                    help="busca la celda de la `ParamList` 0x109 en la DDR y la vigila (palanca 207) "
                         "antes y después del pulso: es la pregunta «quién la escribe»")
    ap.add_argument("--rango-109", default="0x80000000:0xA0000000",
                    help="DDR que se barre para la celda (desde:hasta); la de fábrica son 512 MiB")
    ap.add_argument("--calida", action="store_true",
                    help="volca la copia cálida del modelo (palanca 199) antes del memcpy de LIRO: "
                         "son los bytes con los que arranca la RAM, no los que deja el invitado")
    ap.add_argument("--rearma-todos", action="store_true",
                    help="vuelve a armar TODAS las ventanas después del primer pulso y da un pulso de "
                         "control: las páginas que el invitado no había tocado no están residentes al "
                         "armar (D-43aa) y un cero de la primera pasada no prueba nada")
    ap.add_argument("--arma-tras-pulso", action="store_true",
                    help="reintenta armar las ventanas que fallaron y da un pulso de control: las "
                         "páginas del daemon se pagan por demanda (medido 12-12-2026)")
    ap.add_argument("--reintentos-arma", type=int, default=8,
                    help="intentos del rearme tras el pulso (con latido entre ellos)")
    ap.add_argument("--acelera", action="store_true",
                    help="añade `-accel tcg,thread=multi,tb-size=64` (memoria del anfitrión, pero "
                         "medido mata el disparo: D-43ak)")
    ap.add_argument("--sin-objetivo", action="store_true",
                    help="no pasar lens=ekit (control: el modelo sin objetivo)")
    a = ap.parse_args(argv)

    carpeta = a.carpeta.resolve()
    carpeta.mkdir(parents=True, exist_ok=True)
    diario = Diario(carpeta / "serie.jsonl")
    nand, sd = carpeta / "camara.nand", carpeta / "sd.img"
    if not nand.exists():
        shutil.copyfile(a.nand, nand)      # la maestra se copia, nunca se arranca
    if not sd.exists():
        K.sd_crea(sd)
    diario(fase="preparado", nand=str(nand), nand_origen=str(a.nand), sd=str(sd),
           sha256_nand_origen=__import__("hashlib").sha256(a.nand.read_bytes()).hexdigest())

    objetivo = "" if a.sin_objetivo else ",lens=ekit"
    # La palanca 208 sola **no** cambia la aceleración: medido el 09-12-2026, con
    # `-accel tcg,thread=multi,tb-size=64` (lo que pide el solape de las ventanas de 207,
    # D-43ab) el pulso de S2 no produce ninguna captura (`build/emu435/serie435s`: 0 S2REQ
    # con tres segundos de pulsación y la pantalla de disparo delante).
    vigila = a.arma or a.param109
    extra = opciones_extra(carpeta, objetivo, vigila=vigila, acelera=a.acelera)
    env_extra = {"A6K_WATCH_CALIDA_FICHERO": str(carpeta / "watch")} if vigila else {}
    if a.calida:
        env_extra["A6K_COPIA_CALIDA"] = str(carpeta / "calida")
    env_extra = env_extra or None
    s = K.Sesion(nand, carpeta / "vm", sd=sd, extra=extra, rtc_lost=not a.rtc_vivo,
                 env_extra=env_extra)
    res: dict = {"carpeta": str(carpeta), "nand": str(nand)}
    try:
        t_arranque = time.monotonic()
        res["aviso"] = espera_aviso(s, carpeta, diario, tope=a.espera_aviso)
        png = hasta_disparo(s, carpeta, diario, aviso=bool(res["aviso"].get("aviso_visto")))
        if K.dialogo(png) or C.aviso_fecha(ocr(png)):
            diario(fase="sin_pantalla_de_disparo", png=str(png), dialogo=K.dialogo(png), ocr=ocr(png))
            raise SystemExit("no se llegó a la pantalla de disparo: revisa serie.jsonl")
        res["vivo"] = {"png": str(png), "negra": K.negra(png), "ocr": ocr(png),
                       "a_los_s": round(time.monotonic() - t_arranque, 1)}
        res["estado_antes"] = C.estado(s, png)
        antes = fotos(s)
        res["fotos_antes"] = len(antes)

        libobj = a.libobj or (RAIZ / "build/cfw435/stage/files/lib/libObj.so")
        if vigila:
            res["arma"] = arma_caliente(s, diario,
                                        filtra_ventanas(ventanas_arma(libobj), a.ventanas))
        desde, hasta = (int(x, 0) for x in a.rango_109.split(":"))
        if a.orden:
            res["orden"] = arma_orden(s, diario, libobj)

        if a.param109:
            t0 = time.monotonic()
            cand = busca_109(s, desde, hasta)
            nodo = next((c for c in cand if c["valor"] == 1 and c["valor2"] == 1),
                        cand[0] if cand else None)
            res["param109"] = {"rango": [hex(desde), hex(hasta)], "candidatos": cand,
                               "segundos": round(time.monotonic() - t0, 1),
                               "nodo": nodo}
            diario(fase="param109_antes", n=len(cand), s=res["param109"]["segundos"],
                   candidatos=cand[:8])
            if nodo:
                firma = carpeta / "nodo-109.bin"
                firma.write_bytes(param_109.firma(nodo))
                orden = param_109.orden_vigila(firma)
                res["param109"]["firma"] = str(firma)
                res["param109"]["arma"] = {"orden": orden, "monitor": s.hmp(orden).strip()[-300:]}
                diario(fase="param109_arma", orden=orden, pa=hex(nodo["pa"]), valor=nodo["valor"],
                       monitor=res["param109"]["arma"]["monitor"])
        res["ajuste_E"] = C.pon_en_ram(s, 0x107020E, bytes([0x01]))
        res["ajuste_F"] = C.pon_en_ram(s, 0x107020F, bytes([0x02]))
        res["ajustes_antes_del_disparo"] = lee_ajustes(s)
        diario(fase="ajustes", **{k: res[k] for k in ("ajuste_E", "ajuste_F", "ajustes_antes_del_disparo")})

        s.tecla("s", 300)                  # medio disparo: despierta y arma la AE
        time.sleep(3)
        for _ in range(a.pulsos):
            s.tecla("spc", a.spc_ms)
            time.sleep(2.0)
        t_disparo = time.monotonic()
        diario(fase="disparo", spc_ms=a.spc_ms, fotos_antes=list(antes))
        if vigila and a.rearma_todos:
            # D-43aa: la ventana se arma buscando la firma en la DDR; la página de una función que
            # todavía no se ha ejecutado **no está residente**, así que la primera pasada puede no
            # encontrar nada.  Se arma otra vez **después** del pulso (memmem sobre la DDR otra vez,
            # acumulando) y se da un pulso de control: lo que se ejecute a partir de ahí cuenta.
            time.sleep(6)
            todos = filtra_ventanas(ventanas_arma(libobj), a.ventanas)
            res["rearma"] = arma_caliente(s, diario, todos)
            res["rearma_pulso"] = True
            diario(fase="rearma_todos", n=len(todos))
            s.tecla("spc", a.spc_ms)
            time.sleep(8)
        if vigila and a.arma_tras_pulso:
            # Las páginas del daemon se pagan por demanda: si el pulso las toca, después del pulso
            # se pueden armar (medido: antes del pulso `0xF9E44`/`0xF9AE4` no están en la DDR).  Se
            # rearma y se da un **pulso de control** para ver, con la ventana puesta, quién ejecuta.
            time.sleep(6)
            armadas = {x["etiqueta"] for x in res.get("arma", []) if "residentes" in x["monitor"]}
            faltan = [v for v in filtra_ventanas(ventanas_arma(libobj), a.ventanas)
                      if v["etiqueta"] not in armadas]
            res["rearma"] = rearma_caliente(s, diario, faltan, intentos=a.reintentos_arma)
            s.tecla("spc", a.spc_ms)
            diario(fase="pulso_tras_rearma", spc_ms=a.spc_ms,
                   armadas=sorted(armadas),
                   rearmadas=sorted(k for k, v in res["rearma"].items() if v.get("armada")))
            time.sleep(8)
        nuevas: dict[str, float] = {}
        while time.monotonic() - t_disparo < a.espera_serie:
            time.sleep(3)
            s.tecla("s", 250)              # latido: el invitado no se duerme (D-43q)
            ahora_fotos = fotos(s)
            for ruta, sha in ahora_fotos.items():
                if ruta not in antes and ruta not in nuevas:
                    nuevas[ruta] = round(time.monotonic() - t_disparo, 1)
                    diario(fase="jpeg", ruta=ruta, sha256=sha[:16], t_s=nuevas[ruta])
            if len(nuevas) >= a.n:
                break
        res["jpegs"] = nuevas
        res["n_jpegs"] = len(nuevas)
        png = s.captura(carpeta / "tras-serie.png")
        res["estado_despues"] = C.estado(s, png)
        res["celda"] = busca_celda(s, diario, firma=libobj, cueva=a.cueva)
        if vigila:
            registro = carpeta / "watch-caliente.txt"
            res["watch"] = analiza_watch(registro.read_text() if registro.exists() else "",
                                         ventanas_arma(libobj))
            diario(fase="watch", **{k: {kk: v[kk] for kk in ("ventanas", "lecturas", "escrituras",
                                                             "busquedas", "ejecutada", "delta")}
                                    for k, v in res["watch"].items()})
        res["ajustes_despues"] = lee_ajustes(s)
        # Los contadores de la captura y de la palanca 208, leídos del `qemu.log` (ver
        # `cuenta_disparos`): no dependen del nombre ni del contenido del JPEG (D-27: la cámara
        # reutiliza nombre y tamaño, y dos tomas idénticas dan el mismo sha256).
        log = s.qemu_log()
        res["disparos"] = cuenta_disparos(log)
        # Las tramas del bus cuerpo→objetivo van al fichero de `-trace enable=a6k_lens_frame`
        # (`-D`), no al `qemu.log`: leer solo el segundo deja la cuenta siempre en cero y un
        # «`tramas_1d: []`» no significaría nada. Se juntan los dos textos.
        traza = carpeta / "qemu-trace.log"
        res["tramas_lente"] = C.tramas_lente(log + "\n" + (traza.read_text() if traza.exists() else ""))
        res["tramas_1d"] = [t for t in res["tramas_lente"] if t.get("id") == 0x1D]
        res["klog"] = s.klog()[-6:]
        res["ulog"] = s.ulog()[-6:]
        # El volcado de estado loguea el **primer id ausente** de la `ParamList` (`0x69A24C` →
        # `0x67a24e` con el id en `r2`).  Se guarda el área entera, no las seis últimas líneas: si la
        # línea sale, el id del corte está aquí y no hay que deducirlo de una ventana.
        ulog_completo = s.ulog()
        (carpeta / "ulog.txt").write_text("\n".join(ulog_completo), errors="replace")
        res["ulog_lineas"] = len(ulog_completo)
        res["ulog_param"] = [ln for ln in ulog_completo if "aram" in ln or "1200" in ln.lower()][:20]
        if a.param109:
            res["param109_despues"] = busca_109(s, desde, hasta)
            diario(fase="param109_despues", n=len(res["param109_despues"]),
                   nodos=[{k: c[k] for k in ("pa", "valor", "valor2")} for c in res["param109_despues"]])
        if a.calida:
            res["copia_calida"] = copia_calida(carpeta, diario)
        res["apagado_limpio"] = s.apaga()
    finally:
        (carpeta / "serie.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))
        s.para()
    print(json.dumps({k: res[k] for k in ("n_jpegs", "jpegs", "celda", "watch", "tramas_1d",
                                          "disparos") if k in res},
                     ensure_ascii=False, indent=1), flush=True)
    return 0 if res.get("n_jpegs", 0) >= a.n else 1


if __name__ == "__main__":
    raise SystemExit(main())
