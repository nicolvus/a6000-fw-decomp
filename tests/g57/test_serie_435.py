"""La serie de Focus Bracket en QEMU (`scripts/g57/serie_435.py`), sin arrancar la máquina.

Lo que se fija aquí es lo que no puede cambiar sin volver a medir:

* la secuencia del asistente de primera vez, tal como se midió tecla a tecla
  (`build/emu435/nav{,2}/nav.json`): si alguien la toca, este test lo dice;
* que la máquina se arranca **con objetivo** (`lens=ekit`): sin él el modelo no tiene objetivo y no
  hay tramas del bus cuerpo→objetivo que contar (`qemu/hw/arm/sony_a6000.c`, el `a6k-lens` solo se
  crea con `lens=ekit`);
* que la celda de la cueva se lee de la RAM por la **firma** de la cueva y por el **patrón**
  `[tomas, N, impactos, fines]`, con un doble de `Sesion` (sin QEMU).
"""
from __future__ import annotations

import struct
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(RAIZ / "scripts/g57")]

serie = pytest.importorskip("serie_435")


def test_el_asistente_es_la_secuencia_medida():
    """Diez pulsaciones con los milisegundos medidos: Intro necesita 600 ms en este modelo."""
    assert serie.ASISTENTE == (("ret", 600), ("ret", 600), ("down", 300), ("ret", 600), ("up", 300),
                               ("ret", 600), ("down", 300), ("down", 300), ("ret", 600), ("ret", 600))


def test_la_celda_y_la_cueva_son_las_del_parche():
    """La celda que se busca es la del `.bss` y la firma se lee del desplazamiento de la cueva."""
    assert serie.CELDA == 0x10E2C20
    assert serie.CUEVA == 0x264ED8            # `focus_bracket_serie.CAVE`
    assert serie.FIRMA >= 32


def test_la_maquina_lleva_objetivo_y_reloj_persistente():
    """El arranque de la serie pide objetivo y conserva reloj y memoria del sub-micro."""
    fuente = (RAIZ / "scripts/g57/serie_435.py").read_text()
    assert "lens=ekit" in fuente
    assert "rtc-persist=" in fuente and "submicro-mem=" in fuente
    assert '"enable=a6k_lens_frame"' in fuente     # la traza que da las tramas 0x1D


class _Doble:
    """`Sesion` mínima: un diccionario de trozos de DDR."""

    def __init__(self, trozos: dict[int, bytes]) -> None:
        self.trozos = trozos
        self.sd = None

    def memoria(self, pa: int, n: int) -> bytes:
        for base, datos in self.trozos.items():
            if base <= pa and pa + n <= base + len(datos):
                return datos[pa - base:pa - base + n]
        raise AssertionError(f"sin datos en {pa:#x} +{n:#x}")


def _diario():
    class D:
        def __init__(self) -> None:
            self.lineas: list[dict] = []

        def __call__(self, **kw):
            self.lineas.append(kw)

    return D()


@pytest.mark.parametrize("celda,esperado", [
    ((0, 3, 1, 3), (0, 3, 1, 3)),      # serie terminada
    ((1, 3, 1, 2), (1, 3, 1, 2)),      # en mitad
])
def test_busca_celda_por_firma_y_por_patron(tmp_path, celda, esperado):
    """Con la cueva en su sitio, la celda se lee en `base + CELDA` y también sale por el patrón."""
    firma = (RAIZ / "build/cfw435/stage/files/lib/libObj.so")
    if not firma.is_file():
        pytest.skip("falta el libObj de la 4.35 (build/cfw435/stage/files)")
    # el trozo tiene que cubrir la cueva y la celda de esa misma copia: la celda está
    # `CELDA - CUEVA` = 0xA5A030 bytes por encima de la cueva (fin del `.bss` del módulo).
    off_cueva = 0x1000
    largo = off_cueva + (serie.CELDA - serie.CUEVA) + 0x1000
    datos = bytearray(largo)
    cueva = firma.read_bytes()[serie.CUEVA:serie.CUEVA + serie.FIRMA]
    base_pa = 0x80000000
    datos[off_cueva:off_cueva + serie.FIRMA] = cueva
    off_celda = off_cueva - serie.CUEVA + serie.CELDA
    datos[off_celda:off_celda + 16] = struct.pack("<4I", *celda)
    doble = _Doble({base_pa: bytes(datos)})
    r = serie.busca_celda(doble, _diario(), desde=base_pa, hasta=base_pa + largo, trozo=largo)
    assert r["copias"], "no encontró la copia por firma"
    copia = r["copias"][0]
    assert copia["pa_cueva"] == base_pa + off_cueva
    assert (copia["tomas"], copia["n"], copia["impactos"], copia["fines"]) == esperado
    assert copia["parece_celda"] is True
    assert any(tuple(p[k] for k in ("tomas", "n", "impactos", "fines")) == esperado
               for p in r["patron"])


def test_busca_celda_no_inventa_celdas():
    """Sin la firma no hay copias; el patrón solo cuenta lo que cumple las condiciones."""
    doble = _Doble({0x80000000: bytes(0x4000)})
    r = serie.busca_celda(doble, _diario(), desde=0x80000000, hasta=0x80004000, trozo=0x4000)
    assert r == {"copias": [], "patron": []}


# --- la palanca en caliente (modelo 207) ------------------------------------------------------------------
# La pregunta que hay que poder responder con la serie: ¿el pulso entra en `pvt_ActionExeCaptureStart`
# (`libObj` 0x67DBF0) y llega a la cueva?  La palanca 207 arma el watchpoint de 199 **en el mismo
# arranque**, buscando la firma de la función en la DDR; su registro se atribuye a cada ventana por la
# línea «== armado en caliente firma=… pa=… ==» que deja el modelo al armarla (D-43aa/D-43w).


def motor_del_arnes() -> Path | None:
    """El binario con el que arranca `serie_435.py` (`$A6000_COMPLETO/qemu/build/qemu-system-arm`)."""
    import os
    maq = Path(os.environ.get("A6000_COMPLETO") or (Path.home() / ".cache/a6000-emu/completo"))
    qemu = maq / "a6000-qemu/qemu/build/qemu-system-arm"
    return qemu if qemu.exists() else None


def test_la_palanca_208_existe_en_el_motor():
    """**La palanca 208 (`captura-orden`) tiene que estar en el motor**, no sólo en el árbol.

    Sin ella el modelo no consume el pedido de captura del objeto (`0x3100:0x750a`) y la
    serie se queda en una toma (D-43ai/D-43aj): el invitado vuelve a entrar en `0x67B4B0` y
    no sube `S2REQ`.  La propiedad se lista con `-M sony-a6000,help` sin arrancar la máquina,
    así que la prueba es barata y falla si el binario del arnés es el viejo (maq-pruebas del
    08-12 no la tiene, D-43af).
    """
    qemu = motor_del_arnes()
    if qemu is None:
        pytest.skip("no hay motor del arnés en $A6000_COMPLETO")
    import subprocess
    salida = subprocess.run([str(qemu), "-M", "sony-a6000,help"],
                            capture_output=True, text=True, timeout=120, check=False)
    assert "captura-orden=" in salida.stdout, salida.stdout[-400:]


def test_la_orden_de_la_palanca_208_es_la_del_emisor():
    """La palanca 208 se arma sobre el emisor `0x67B4B0`, con el formato de la 207."""
    v = serie.orden_ventana(Path("/tmp/libObj.so"))
    assert v["off"] == 0x67B4B0
    assert v["tam"] == serie.TAM_ORDEN == 0x4      # la primera instrucción: el solape mínimo
    assert serie.orden_arma_captura(v) == \
        "qom-set /machine captura-orden /tmp/libObj.so:0x67b4b0:0x4:96"


def test_la_orden_de_armado_es_la_de_la_propiedad_207():
    v = {"etiqueta": "puerta", "fichero": "/tmp/libObj.so", "off": 0x67DBF0, "tam": 0x40}
    assert serie.orden_arma(v, lecturas=96) == \
        "qom-set /machine watch-calida /tmp/libObj.so:0x67dbf0:0x40:96"


def test_las_ventanas_son_las_de_la_pregunta_y_sus_desplazamientos():
    """Puerta, sitios del disparo, cueva, `InfraInput`, el pin de `av-cam`, el emisor, el tick y la codificación."""
    vs = {v["etiqueta"]: v for v in serie.ventanas_arma(Path("/tmp/libObj.so"))}
    assert vs["puerta_0x67dbf0"]["off"] == 0x67DBF0
    assert vs["rama109_0x67dc30"]["off"] == 0x67DC30          # `movw r1,#0x109`, el getter y el `cbz`
    assert vs["rama265_0x67dc70"]["off"] == 0x67DC70          # rechazos 0x16F/0x174 y la lectura de 0x265
    assert vs["sitios_0x67dd50"]["off"] == 0x67DD40          # cubre 0x67DD50 y 0x67DD58
    assert vs["cueva_0x264ed8"]["off"] == serie.CUEVA
    assert vs["infra_0x806b24"]["off"] == 0x806B24           # libObj `InfraInput`, cola 0x7A0020
    assert vs["avcam_pin_0x1e9948"]["off"] == 0x1E9948       # VA 0x4372A758 − 0x43540E10
    assert vs["emisor_0x67b4b0"]["off"] == 0x67B4B0           # único productor de 0x3100:0x750a
    assert vs["tick_0x67e2e0"]["off"] == 0x67E2E0             # tick del autodisparador (0x67E2F6)
    assert vs["codifica_0x438c6f6c"]["off"] == 0x385F6C        # la firma de la imagen instalada (D-43ae)
    assert vs["daemon_sdcom_0xf9e44"]["off"] == 0xF9E44        # `createProcessor(SDComMsg&)`
    assert vs["daemon_despacho_0xf9ae4"]["off"] == 0xF9AE4     # el escalón id→clase
    assert vs["daemon_audio_0x13a498"]["off"] == 0x13A498      # la clase 0x3100 (Audio)
    # el CMP del rearme y su respuesta (12-12-2026): manejador, rama de éxito, emisor de 0x753f,
    # filtro, consumidor de 0x750a, cadena, envío y rearme del tick
    assert vs["handler_0x66de74"]["off"] <= 0x66DE94 < vs["handler_0x66de74"]["off"] + 0x40
    assert vs["respuesta_0x66df10"]["off"] == 0x66DF10 and vs["emite753f_0x66df90"]["off"] == 0x66DF90
    assert vs["filtro_0x69a7f0"]["off"] == 0x69A7F0
    assert vs["consumidor_0x989a54"]["off"] == 0x989A54
    assert vs["despacho_0x989dcc"]["off"] == 0x989DCC
    assert vs["envia_0x132374"]["off"] == 0x132374
    assert vs["rearme_0x131f28"]["off"] == 0x131F28
    # El eslabón que falta (13-12-2026): el volcado de estado, su llamada al despachador, el
    # despachador, el caso 22 (`0x1200F017`), la cola común de los ack y el constructor.
    assert vs["estado_0x69a204"]["off"] == 0x69A204           # `ldr r5,#0x1200F001`
    assert vs["llamada_0x69a3a8"]["off"] == 0x69A3A8          # `bl 0x691a10` con r0 = id ausente
    assert vs["notifica_0x691a10"]["off"] == 0x691A10         # `tbh` en 0x691A26
    assert vs["ack753f_0x6922a8"]["off"] == 0x6922A8          # `movw r0,#0x753f`
    assert vs["cola_ack_0x691acc"]["off"] == 0x691ACC         # `mov r2,r4` + `bl 0x6908cc`
    assert vs["ack_ctor_0x6908cc"]["off"] == 0x6908CC         # `ObjMsg(0x3100,id)+0x9502`
    assert len(vs) == 27
    assert all(v["tam"] == 0x40 for v in vs.values())


def test_las_ventanas_del_ack_753f_son_las_de_los_bytes_del_13_12():
    """Los seis sitios caen en los bytes que los identifican en la imagen instalada (no en la de fábrica).

    Si el desplazamiento se moviera, la ventana miraría otra instrucción y su cero no probaría nada.
    """
    import struct
    from pathlib import Path as _P
    libobj = _P("build/cfw435/stage/files/lib/libObj.so")
    if not libobj.exists():                      # sin la imagen no hay bytes que contrastar
        pytest.skip("falta build/cfw435/stage/files/lib/libObj.so")
    b = libobj.read_bytes()
    vs = {v["etiqueta"]: v for v in serie.ventanas_arma(libobj)}
    firmas = {
        "estado_0x69a204": bytes.fromhex("2de9f041"),        # `push.w {r4,r5,r6,r7,r8,lr}`
        "llamada_0x69a3a8": bytes.fromhex("f7f732fb"),       # `bl 0x691a10`
        "notifica_0x691a10": bytes.fromhex("ae4b"),          # `ldr r3,[pc,#0x2b8]` (0xEDFF0FFF)
        "ack753f_0x6922a8": bytes.fromhex("47f23f50"),       # `movw r0,#0x753f`
        "cola_ack_0x691acc": bytes.fromhex("2246" "fef7fdfe"),   # `mov r2,r4` + `bl 0x6908cc`
        "ack_ctor_0x6908cc": bytes.fromhex("2de9f041"),      # `push.w` del constructor
    }
    for etiqueta, esperado in firmas.items():
        off = vs[etiqueta]["off"]
        assert b[off:off + len(esperado)] == esperado, etiqueta
    # el id ausente con el que arranca el recorrido y el tope +1
    assert struct.unpack_from("<I", b, 0x69A444)[0] == 0x1200F001
    assert struct.unpack_from("<I", b, 0x69A448)[0] == 0x1200F03F
    # el despachador resta exactamente 0x1200F001 (índice = id − 0x1200F001, `cmp #0x3d`)
    assert struct.unpack_from("<I", b, 0x691CCC)[0] == 0xEDFF0FFF
    assert (0x1200F001 + 0xEDFF0FFF) & 0xFFFFFFFF == 0   # índice 0 = el primer id del recorrido


def test_analiza_watch_atribuye_por_la_pa_armada_y_cuenta_las_busquedas():
    """Una lectura con el PC dentro de la ventana es una **búsqueda de instrucción**: la función corrió."""
    texto = (
        "== armado en caliente firma=/l/libObj.so+0x67dbf0 pa=0x8ac26bf0 tam=0x40 lecturas=96 ==\n"
        "12 ms lectura   pa=0x8ac26bf0 tam=4 valor=0x0004e8b0 cpu=2 pc=0x0067dbf0\n"
        "13 ms lectura   pa=0x8ac26bf4 tam=4 valor=0xdeadbeef cpu=2 pc=0x0067dbf4\n"
        "40 ms lectura   pa=0x8ac26c10 tam=4 valor=0x00000000 cpu=2 pc=0x4017a8cc\n"
        "41 ms lectura   pa=0x8ac26c14 tam=4 valor=0x00000000 dispositivo=-1 pc=0x00000000\n"
        "== armado en caliente firma=/l/libObj.so+0x264ed8 pa=0x8c16ded8 tam=0x40 lecturas=96 ==\n"
        "50 ms escritura pa=0x8c16ded8 tam=4 valor=0x00000001 cpu=3 pc=0x00264ed8\n"
    )
    r = serie.analiza_watch(texto, serie.ventanas_arma(Path("/l/libObj.so")))
    p = r["puerta_0x67dbf0"]
    assert p["ventanas"] == [{"pa": 0x8AC26BF0, "tam": 0x40}]
    assert p["lecturas"] == 4 and p["busquedas"] == 2 and p["ejecutada"] is True
    assert p["delta"] == 0x8AC26BF0 - 0x67DBF0          # PA − VA constante dentro de la página
    assert r["cueva_0x264ed8"]["escrituras"] == 1 and r["cueva_0x264ed8"]["busquedas"] == 1
    assert r["cueva_0x264ed8"]["delta"] == 0x8C16DED8 - 0x264ED8   # página de 4 KiB: PA y VA comparten desplazamiento
    assert r["sitios_0x67dd50"]["lecturas"] == 0 and r["sitios_0x67dd50"]["ejecutada"] is False


def test_analiza_watch_sin_copia_residente_lo_dice_y_no_inventa():
    r = serie.analiza_watch("", serie.ventanas_arma(Path("/l/libObj.so")))
    assert all(v["ventanas"] == [] and v["ejecutada"] is False for v in r.values())


def test_la_espera_del_aviso_no_es_muda():
    """D-43q/D-43t: la espera del aviso late (medio disparo), o el invitado se apaga a los ~40 s.

    Medido en `build/emu435/palanca1`: la espera muda dejó el monitor negro 220 s y el `qemu.log`
    acabó en `sub-micro off data: factor 7, next 0x21 (off), warm` (apagado por inactividad).
    """
    fuente = (RAIZ / "scripts/g57/serie_435.py").read_text()
    trozo = fuente[fuente.index("def espera_aviso"):fuente.index("ASISTENTE =")]
    assert 's.tecla("s", 200)' in trozo
    assert "latido: bool = True" in trozo


# --- la corrida de la sesión N: emisor, tick y codificación, y la copia cálida del modelo --------

def test_las_ventanas_cubren_emisor_tick_y_codificacion(tmp_path):
    """Con un pulso hay que ver, además de la puerta, **quién emite** la orden de captura.

    La serie puede colgar del emisor (`0x67B4B0`, único productor de `0x3100:0x750a`) o de la
    codificación JPEG de `av-cam` (`0x438C6F68`): sin ventanas en los dos, un «cero lecturas» no
    distingue «no se ejecuta» de «no lo estaba mirando» (D-43aa).
    """
    libobj = RAIZ / "build/cfw435/stage/files/lib/libObj.so"
    ventanas = {v["etiqueta"]: v for v in serie.ventanas_arma(libobj)}
    emisor = ventanas["emisor_0x67b4b0"]
    assert emisor["off"] == 0x67B4B0 and emisor["va"] == 0x67B4B0
    assert emisor["fichero"] == str(libobj)
    tick = ventanas["tick_0x67e2e0"]
    assert tick["off"] <= 0x67E2F6 < tick["off"] + tick["tam"]      # el disparo del autodisparador
    jpeg = ventanas["codifica_0x438c6f6c"]
    assert jpeg["va"] == 0x438C6F6C                                  # `Stage_EncodeJpeg_MainYC`
    assert jpeg["off"] == 0x385F6C          # 4 B después del `bl` que reescribe el CFW (D-43ae)
    assert jpeg["fichero"] == str(serie.firma_avcam.FICHERO)
    assert not serie.firma_avcam.pisa_bytes_del_cfw(jpeg["off"])     # la firma sobrevive al parche


def test_la_copia_calida_del_modelo_se_pide_con_palanca():
    """La `0x109` vive en RAM: para saber qué trae el arranque hay que volcar la copia cálida.

    La palanca `A6K_COPIA_CALIDA` del parche `199` vuelca la copia **antes** del `memcpy` de LIRO,
    así que sus bytes son los que restaura el arranque, no los que deja el invitado después.
    """
    fuente = (RAIZ / "scripts/g57/serie_435.py").read_text()
    assert "A6K_COPIA_CALIDA" in fuente
    assert '"--calida"' in fuente


def test_la_copia_calida_se_anota_en_el_resultado():
    """Los ficheros del volcado tienen que quedar en `serie.json` con su tamaño, o no hay evidencia."""
    fuente = (RAIZ / "scripts/g57/serie_435.py").read_text()
    assert "copia_calida" in fuente and "origen.bin" in fuente


# --- la celda de la 0x109 en la DDR del invitado (pregunta 1 de la sesión N) ----------------------

def test_busca_109_recorre_la_ddr_y_deduplica_por_celda():
    """El barrido devuelve candidatos de `param_109.nodos` con su PA y no repite la misma celda."""
    import struct as _s
    nodo = _s.pack('<7I', 0x4046C904, 0x109, 0x4046C8C4, 1, 1, 0, 0)
    datos = b'\x00' * 0x100 + nodo + b'\x00' * 0x100
    cand = serie.busca_109(_Doble({0x80000000: datos}), 0x80000000, 0x80000000 + len(datos), 0x10000)
    assert [c["pa"] for c in cand] == [0x80000000 + 0x100]
    assert cand[0]["valor"] == 1


def test_la_aguja_del_nodo_se_arma_contra_el_modelo(tmp_path):
    """Con la aguja del nodo, la ventana del 207 cae en la celda del valor y no en la página del código."""
    import sys as _sys
    _sys.path[:0] = [str(RAIZ / "scripts/g57")]
    import param_109
    nodo = {"bytes": (b"\x04\xc9\x46\x40" + b"\x09\x01\x00\x00" + b"\xc4\xc8\x46\x40"
                      + b"\x01\x00\x00\x00" + b"\x01\x00\x00\x00"
                      + b"\x00\x00\x00\x00" + b"\x00\x00\x00\x00").hex()}
    ruta = tmp_path / "nodo-109.bin"
    ruta.write_bytes(param_109.firma(nodo))
    assert ruta.read_bytes()[:8].hex() == "04c9464009010000"
    assert param_109.orden_vigila(ruta) == f"qom-set /machine watch-calida {ruta}:0xc:0x4:0"


def test_el_filtro_de_ventanas_no_deja_armar_mas_de_las_pedidas():
    """D-43ad: con diez ventanas el modelo aborta; el filtro deja solo las que pide la corrida."""
    todas = serie.ventanas_arma(Path("/tmp/libObj.so"))
    seis = serie.filtra_ventanas(todas, "puerta_0x67dbf0,rama109_0x67dc30,rama265_0x67dc70,"
                                        "sitios_0x67dd50,cueva_0x264ed8,emisor_0x67b4b0")
    assert [v["etiqueta"] for v in seis] == ["puerta_0x67dbf0", "rama109_0x67dc30", "rama265_0x67dc70",
                                            "sitios_0x67dd50", "cueva_0x264ed8", "emisor_0x67b4b0"]
    assert serie.filtra_ventanas(todas, None) == todas
    with pytest.raises(SystemExit):
        serie.filtra_ventanas(todas, "no_existe")


# --- la palanca 208 encadena **después** de la primera toma (D-43am) ------------------------------
# Medido el 09-12-2026: con la palanca pidiendo una captura en **cada** entrada del emisor, el pulso
# no produce ninguna toma (`build/emu435/serie435r/serie435t`: `S2REQ high` 0).  La orden
# `0x3100:0x750a` de la **primera** entrada es la de la propia pulsación —la capa que la consume en la
# cámara la convierte en esa toma—, así que pedir otra ahí adelanta una captura a la del pulso.  La
# palanca solo encadena desde que hay una toma terminada.

def modelo_qemu() -> Path | None:
    """El árbol del modelo del que sale el motor (`hw/arm/sony_a6000.c`)."""
    import os
    for base in (os.environ.get("A6K_MODELO"),
                 Path.home() / ".cache/a6000-emu/emu-fidelidad/a6000-qemu",
                 Path.home() / ".cache/a6000-emu/maq-pruebas/a6000-qemu"):
        if base:
            f = Path(base) / "qemu/hw/arm/sony_a6000.c"
            if f.is_file():
                return f
    return None


def test_la_palanca_208_no_encadena_antes_de_una_toma_terminada():
    """`a6k_orden_pide` mira las tomas terminadas: sin una, la orden es la del pulso y no pide otra."""
    fuente = modelo_qemu()
    if fuente is None:
        pytest.skip("no hay árbol del modelo (A6K_MODELO)")
    texto = fuente.read_text()
    assert "static void a6k_orden_pide" in texto
    trozo = texto[texto.index("static void a6k_orden_pide"):]
    trozo = trozo[:trozo.index("\n}\n") + 3]
    assert "caif_tomas" in trozo, trozo
    assert "primera entrada" in trozo, trozo


def test_el_motor_del_arnes_encadena_despues_de_la_primera_toma():
    """La regla tiene que estar en el **binario** del arnés, no sólo en el árbol del modelo."""
    qemu = motor_del_arnes()
    if qemu is None:
        pytest.skip("no hay motor del arnés en $A6000_COMPLETO")
    assert b"primera entrada" in qemu.read_bytes()


def test_cuenta_disparos_separa_pedido_pulso_y_encadenado():
    """El contador del arnés tiene que distinguir las tres respuestas de la palanca en `qemu.log`."""
    log = ("sony-a6000: S2REQ high\n"
           "sony-a6000: orden de captura del objeto (0x3100:0x750a): primera entrada (entrada 1), "
           "la toma la pide el pulso; no se encadena todavia\n"
           "sony-a6000: EXP_READY high\n"
           "sony-a6000: orden de captura del objeto (0x3100:0x750a): CAP_REQ\n"
           "sony-a6000: orden de captura del objeto (0x3100:0x750a): ya hay una toma en vuelo, "
           "se ignora\n"
           "sony-a6000: orden de captura del objeto (0x3100:0x750a): CAP_REQ\n")
    r = serie.cuenta_disparos(log)
    assert r["s2req"] == 1 and r["exp_ready"] == 1
    assert r["orden"] == 4
    assert r["orden_primera"] == 1 and r["orden_pide"] == 2 and r["orden_en_vuelo"] == 1


def test_las_tramas_del_objetivo_se_leen_del_fichero_de_la_traza():
    """`-trace … -D fichero` escribe las tramas en `qemu-trace.log`, no en `qemu.log`.

    Contar `0x1D` solo en el `qemu.log` da siempre cero y un «no hay tramas» no distinguiría
    «el gancho no corre» de «no lo estaba leyendo» (D-43ae). La corrida tiene que juntar los dos.
    """
    fuente = (RAIZ / "scripts/g57/serie_435.py").read_text()
    trozo = fuente[fuente.index("tramas_lente"):fuente.index('res["tramas_1d"]')]
    assert "qemu-trace.log" in trozo and "read_text" in trozo, trozo


# --- el consumidor del mensaje en libScalarDaemon (pregunta de la sesión del 12-12-2026) ---------
#
# El mensaje `0x3100:0x750a` que emite `libObj 0x67B4B0` no se puede seguir por bytes hasta un
# receptor sin mirar el despacho del daemon escalar: `libScalarDaemon.so` convierte un id en una
# *clase* con una tabla de rangos (`getMessageCategoryId`, 0xF9A94) y luego construye el
# `CommandProcessorFactory<Clase>` y le pide un procesador.  Las ventanas del arnés tienen que caer
# en esos tres sitios, y en la copia del `/usr` que el invitado carga (no en una inventada).

def test_las_ventanas_del_daemon_son_las_del_despacho_y_el_prologo_coincide():
    """Los tres sitios del despacho, con su prólogo de bytes (sin esto la ventana mira otro sitio)."""
    daemon = serie.DAEMON
    assert daemon.is_file(), daemon
    b = daemon.read_bytes()
    assert b[serie.DESPACHO:serie.DESPACHO + 2] == b"\x90\xb5"        # `push {r4,r7,lr}` del escalón
    assert b[serie.SDCOM:serie.SDCOM + 2] == b"\x12\x4b"             # `ldr r3,[pc,#0x48]` de la entrada
    assert b[serie.AUDIO:serie.AUDIO + 2] == b"\x98\xb5"             # `push {r3,r4,r7,lr}` de Audio
    # el segmento ejecutable tiene `p_vaddr == p_offset`: desplazamiento de fichero == VA
    import struct as _s
    e_phoff = _s.unpack_from("<I", b, 0x1C)[0]
    e_phnum = _s.unpack_from("<H", b, 0x2C)[0]
    cargas = [_s.unpack_from("<8I", b, e_phoff + i * 32) for i in range(e_phnum)]
    for off in (serie.DESPACHO, serie.SDCOM, serie.AUDIO):
        assert any(t == 1 and o == 0 and va == 0 and off < fs for t, o, va, _pa, fs, _ms, _fl, _al in cargas)


def test_las_ventanas_incluyen_el_daemon_y_la_audio_no_dependen_del_libobj():
    """Las tres ventanas nuevas van con el fichero del daemon, no con el `libObj` que se les pase."""
    ventanas = {v["etiqueta"]: v for v in serie.ventanas_arma(Path("/tmp/libObj.so"))}
    for etiqueta, off in (("daemon_despacho_0xf9ae4", serie.DESPACHO),
                          ("daemon_sdcom_0xf9e44", serie.SDCOM),
                          ("daemon_audio_0x13a498", serie.AUDIO)):
        v = ventanas[etiqueta]
        assert v["fichero"] == str(serie.DAEMON) and v["off"] == off and v["va"] == off
    # y el filtro deja armar exactamente las seis de una corrida (D-43ad: diez abortan el modelo)
    seis = serie.filtra_ventanas(serie.ventanas_arma(Path("/tmp/libObj.so")),
                                 "emisor_0x67b4b0,puerta_0x67dbf0,sitios_0x67dd50,"
                                 "daemon_sdcom_0xf9e44,daemon_despacho_0xf9ae4,daemon_audio_0x13a498")
    assert len(seis) == 6


# --- la aceleración de las ventanas se pide, no se hereda (D-43ak) --------------------------------

def test_las_ventanas_no_heredan_la_aceleracion_que_mata_el_disparo(tmp_path):
    """D-43ak: con `-accel tcg,thread=multi,tb-size=64` el pulso de S2 no produce captura.

    Esa aceleración se puso por el solape de E/S de la palanca 207 (D-43ab, memoria del anfitrión),
    pero medida junto al disparo lo deja en `S2REQ` 0.  Por eso el arnés **no** la pone salvo que se
    pida: una corrida con ventanas armadas tiene que poder disparar, o no mide el disparo.
    """
    sin = serie.opciones_extra(tmp_path, ",lens=ekit", vigila=True, acelera=False)
    assert "-accel" not in sin
    con = serie.opciones_extra(tmp_path, ",lens=ekit", vigila=True, acelera=True)
    assert con[con.index("-accel") + 1] == "tcg,thread=multi,tb-size=64"
    # el objetivo y la traza de las tramas van siempre
    assert "sony-a6000,rtc-persist=" in sin[1] and sin[1].endswith(",lens=ekit")
    assert "enable=a6k_lens_frame" in sin
    # sin vigilancia no se arma ninguna ventana (ni se pide la aceleración)
    assert "watch" not in " ".join(serie.opciones_extra(tmp_path, "", vigila=False, acelera=True))


# --- el modo de autodisparador que decide la rama del disparo -----------------------------------

def test_se_leen_los_tres_ajustes_que_deciden_la_rama_del_disparo():
    """`pvt_ActionSetSelfTimerModefromBackup` (`libObj` 0x688684) copia a `[+0x19c]` tres ids.

    Bytes: `0x6886CC` carga el literal `0x107010E` (modo de autodisparador), `0x6886E4` el
    `0x10708FF` (periodo del tick, `[+0x1a0]`) y `0x6886F4` el `0x1070900` (REPEAT, `[+0x1a4]`).
    La rama del disparo inmediato exige `[+0x19c] == 2` (`0x67DD40`), así que sin leer el 0x107010E
    no se puede decir si el modelo está en el mismo estado que la cámara al pulsar.
    """
    for pid in (0x107010E, 0x10708FF, 0x1070900):
        assert pid in serie.AJUSTES


# --- armar **después** del pulso: la página del despachador se pagina por demanda -----------------

def test_rearmar_tras_el_pulso_reintenta_las_ventanas_que_no_se_armaron():
    """Medido el 12-12-2026: al armar antes del pulso, `libScalarDaemon 0xF9E44/0xF9AE4` no está en

    la DDR («la firma … no esta en la DDR») y su ventana no se arma; la de `0x13A498` sí.  Eso no
    dice nada del pulso: el código del daemon se pagina por demanda.  El rearme **después** del
    pulso lo mide, y solo reintenta las que fallaron.
    """
    leidas = []

    class S:
        def hmp(self, orden):
            leidas.append(orden)
            # la primera ventana se arma a la tercera; la segunda nunca
            n = sum(1 for o in leidas if "0x111" in o)
            return "1 copia(s) residentes" if ("0x111" in orden and n >= 3) else "no esta en la DDR"

        def tecla(self, *a, **k):
            return None

    class D:
        def __call__(self, **kw):
            return None

    ventanas = [{"etiqueta": "a", "fichero": "/f/libScalarDaemon.so", "off": 0x111, "va": 0x111, "tam": 64},
                {"etiqueta": "b", "fichero": "/f/libScalarDaemon.so", "off": 0x222, "va": 0x222, "tam": 64}]
    import time as _t
    _t.sleep, dormir = (lambda *_a, **_k: None), _t.sleep
    try:
        r = serie.rearma_caliente(S(), D(), ventanas, intentos=4, espera_s=0)
    finally:
        _t.sleep = dormir
    assert r["a"]["armada"] is True and r["a"]["intentos"] == 3
    assert r["b"]["armada"] is False and r["b"]["intentos"] == 4


# --- lo medido el 12-12-2026: la NAND, el tope de lecturas y el rearme completo -------------------


def test_la_nand_por_omision_es_la_del_cfw_435():
    """`usb/escalera.nand` arranca de fábrica (982 secciones): la serie tiene que usar la del CFW.

    Medido el 12-12-2026 con `Load Image WBI1 … N sections` del modelo: `usb` = 982, `usb2`/`usb3` =
    1006 y **`usb5` = 1033**, que es la única que deja residente la cueva de `focus_bracket_serie`
    (`build/emu435/fb753c/serie.json → celda.copias`, 1 copia).  Con la de 982 la corrida mide el
    firmware de fábrica y todas las ventanas de `libObj` dicen la verdad de otro firmware.
    """
    assert serie.NAND_435.name == "escalera.nand"
    assert serie.NAND_435.parent.name == "usb5", serie.NAND_435
    if serie.NAND_435.is_file():
        import hashlib

        assert (
            hashlib.sha256(serie.NAND_435.read_bytes())
            .hexdigest()
            .startswith("56356041")
        )


def test_el_tope_de_lecturas_de_la_ventana_no_se_lo_come_el_arnes():
    """El tope de `207` es **por ventana** y lo gastan también los `pmemsave` del arnés.

    Medido en `build/emu435/fb753c`: con 96, la ventana del consumidor quedó en 64 de 96 —24
    búsquedas de instrucción y 40 lecturas de `busca_celda`— y el registro se cortó.  Por eso el
    valor va por omisión en `LECTURAS` y la orden lo lleva.
    """
    assert serie.LECTURAS >= 512
    v = {
        "etiqueta": "x",
        "fichero": "/f/libObj.so",
        "off": 0x989A54,
        "va": 0x989A54,
        "tam": 0x40,
    }
    assert serie.orden_arma(v).endswith(f":{serie.LECTURAS}")
    assert serie.orden_arma(v, lecturas=96).endswith(":96")


def test_el_rearme_completo_es_un_argumento_y_rearma_todas(tmp_path):
    """`--rearma-todos`: la página de una función que aún no ha corrido no está residente (D-43aa).

    El rearme de `rearma_caliente` se salta las ventanas que ya se armaron; éste las vuelve a armar
    **todas** después del pulso y da un pulso de control, que es la única forma de que un «cero
    búsquedas» de la primera pasada no sea un artefacto de la página ausente.
    """
    fuente = (RAIZ / "scripts/g57/serie_435.py").read_text()
    assert '"--rearma-todos"' in fuente
    trozo = fuente[
        fuente.index("if vigila and a.rearma_todos:") : fuente.index(
            "if vigila and a.arma_tras_pulso:"
        )
    ]
    assert "arma_caliente(s, diario, todos)" in trozo  # todas, no solo las que faltan
    assert 's.tecla("spc", a.spc_ms)' in trozo  # pulso de control


def test_las_ventanas_del_cmp_son_las_de_los_bytes_del_12_12():
    """Los ocho sitios nuevos, con sus bytes: `0x9502`/CMP, la rama de éxito y el emisor de `0x753f`."""
    libobj = RAIZ / "build/cfw435/stage/files/lib/libObj.so"
    if not libobj.is_file():
        pytest.skip("falta el libObj del stage")
    b = libobj.read_bytes()
    assert b[0x66DE74:0x66DE78] == bytes.fromhex("49f20251")  # `movw r1,#0x9502`
    assert b[0x66DE94:0x66DE98] == bytes.fromhex("b2f5704f")  # `cmp.w r2,#0xf000`
    assert b[0x66DF90:0x66DF94] == bytes.fromhex(
        "47f23f53"
    )  # `movw r3,#0x753f` (el único emisor)
    assert b[0x69A800:0x69A804] == bytes.fromhex("47f23f53")  # el filtro de `0x69a7f0`
    assert b[0x66DF10:0x66DF12] == bytes.fromhex("d4f8")  # la rama de éxito del CMP
    assert b[0x989A6C:0x989A70] == bytes.fromhex("b4f5445f")  # `cmp.w r4,#0x3100`
    assert b[0x989A74:0x989A78] == bytes.fromhex(
        "47f20a53"
    )  # `movw r3,#0x750a` (el consumidor)
    assert b[0x989DDE:0x989DE2] == bytes.fromhex(
        "fff739fe"
    )  # `bl 0x989a54` (la cadena)
    assert b[0x131F28:0x131F2C] == bytes.fromhex("2de9f041")  # el rearme del tick
    assert b[0x132374:0x132376] == bytes.fromhex("b0b5")  # el que empaqueta y manda


# --- D-43au: una «búsqueda» con dos desplazamientos no dice qué se ejecutó ------------------------
def test_una_busqueda_con_dos_desplazamientos_no_es_concluyente():
    """D-43au: la PA de una página de módulo cambia de dueño dentro de la corrida (medido 13-12-2026).

    La ventana se arma buscando la firma en la DDR; si después el invitado reescribe esos bytes con
    otro código, cualquier PC con el mismo desplazamiento de página entra como «búsqueda» sin serlo
    (`pc=0x60A0A38` con `pa=0x8CABEA38` dio `delta=0x86AB4000`, imposible para `libObj`).  Con más de
    un desplazamiento la ventana no es concluyente ni para el sí ni para el no.
    """
    texto = (
        "== armado en caliente firma=/l/libObj.so+0x691a10 pa=0x8cabea10 tam=0x40 lecturas=4000 ==\n"
        "112 ms lectura   pa=0x8cabea18 tam=2 valor=0x0045 cpu=2 pc=0x3f000a18\n"
        "142 ms lectura   pa=0x8cabea38 tam=2 valor=0x0045 cpu=3 pc=0x60a00a38\n"
    )
    r = serie.analiza_watch(texto, serie.ventanas_arma(Path("/l/libObj.so")))["notifica_0x691a10"]
    assert r["busquedas"] == 2 and r["delta_unico"] is False and len(r["deltas"]) == 2


def test_una_busqueda_con_un_solo_desplazamiento_si_es_concluyente():
    texto = (
        "== armado en caliente firma=/l/libObj.so+0x691a10 pa=0x8cabea10 tam=0x40 lecturas=4000 ==\n"
        "112 ms lectura   pa=0x8cabea18 tam=2 valor=0x0045 cpu=2 pc=0x3f000a18\n"
        "143 ms lectura   pa=0x8cabea1a tam=2 valor=0x0045 cpu=2 pc=0x3f000a1a\n"
    )
    r = serie.analiza_watch(texto, serie.ventanas_arma(Path("/l/libObj.so")))["notifica_0x691a10"]
    assert r["busquedas"] == 2 and r["delta_unico"] is True and r["ejecutada"] is True


def test_una_lectura_del_arnes_no_cuenta_como_busqueda():
    """`pmemsave` sale con `dispositivo=-1`: leer la DDR desde el arnés no es ejecutar la función."""
    texto = (
        "== armado en caliente firma=/l/libObj.so+0x691a10 pa=0x8cabea10 tam=0x40 lecturas=4000 ==\n"
        "102 ms lectura   pa=0x8cabea10 tam=4 valor=0xe92d4bae dispositivo=-1 pc=0x000000a10\n"
    )
    r = serie.analiza_watch(texto, serie.ventanas_arma(Path("/l/libObj.so")))["notifica_0x691a10"]
    assert r["lecturas"] == 1 and r["busquedas"] == 0 and r["ejecutada"] is False


def test_la_cadena_del_ack_753f_esta_en_los_bytes_de_la_imagen_instalada():
    """`scripts/rea_753f/ack_753f.py`: el volcado de estado, el despachador, el caso 22 y el emisor."""
    from scripts.rea_753f import ack_753f as A
    if not A.LIBOBJ.exists():
        pytest.skip("falta build/cfw435/stage/files/lib/libObj.so")
    r = A.cadena()
    assert r["ok"] is True
    assert r["id_min"] == "0x1200f001" and r["id_tope_mas_uno"] == "0x1200f03f"
    assert r["indice_de_id_min"] == 0                       # índice = id − 0x1200F001
    assert r["indice_caso_753f"] == 22 and r["id_del_caso_753f"] == "0x1200f017"
    assert r["caso"] == "47f23f50d2490de4"                  # movw r0,#0x753f; ldr r1,[pc]; b 0x691acc
    assert r["cola"] == "2246fef7fdfe"                      # mov r2,r4; bl 0x6908cc
    assert r["pool_753f"] == "0x3100753f"
    assert r["emisor_por_id"]["0x1200f017"] == "0x753f"


# --- D-43ax: la ventana se arma sobre TODAS las copias; hay que decir en cuál corrió -------------
def test_cada_copia_trae_su_propia_cuenta_y_su_base():
    """Con tres copias en la DDR, el recuento junto ya no sirve: la ventana dice cuál se ejecutó.

    Medido el 13-12-2026 (`build/emu435/autodisp/a5`): las ventanas del mismo fichero cayeron en tres
    bases (`0x87E3A000`, `0x8796A000`, `0x81DA2000`) y la única que corrió fue la primera.  La PA de
    cada ventana da su base (`pa − off`) y cada copia lleva sus propias búsquedas y su `delta`.
    """
    texto = (
        "== armado en caliente firma=/l/libObj.so+0x67dbf0 pa=0x87e3abf0 tam=0x10 lecturas=64 ==\n"
        "== armado en caliente firma=/l/libObj.so+0x67dbf0 pa=0x8796abf0 tam=0x10 lecturas=64 ==\n"
        "61900 ms lectura   pa=0x87e3abf0 tam=2 valor=0x4df0 cpu=1 pc=0x87e3abf0\n"
        "61902 ms lectura   pa=0x87e3abf2 tam=2 valor=0x5c97 cpu=1 pc=0x87e3abf2\n"
    )
    vs = [{"etiqueta": "puerta_0x67dbf0", "fichero": "/l/libObj.so", "off": 0x67DBF0,
           "va": 0x67DBF0, "tam": 0x10}]
    r = serie.analiza_watch(texto, vs)["puerta_0x67dbf0"]
    assert r["ejecutada"] is True and r["busquedas"] == 2
    assert [c["pa"] for c in r["copias"]] == [0x87E3ABF0, 0x8796ABF0]
    assert [c["base"] for c in r["copias"]] == [0x877BD000, 0x872ED000]
    assert [c["ejecutada"] for c in r["copias"]] == [True, False]
    assert r["copias"][0]["deltas"] == [0] and r["copias"][1]["deltas"] == []
    assert r["copias"][1]["delta_unico"] is None
    # la forma de siempre sigue intacta: `bases()` y las pruebas del 13-12 leen `ventanas`
    assert r["ventanas"] == [{"pa": 0x87E3ABF0, "tam": 0x10}, {"pa": 0x8796ABF0, "tam": 0x10}]
