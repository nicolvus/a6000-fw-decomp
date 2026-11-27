"""G22 fila 12 — el contrato offline de la conexión a PC se sostiene sobre el firmware real.

Los números están fijados a 3.21: si el .so cambia o alguien toca el comprobador, el test
falla en vez de dar por bueno un soporte USB que no existe (arnés y cámara siguen sin
medida: esto solo prueba qué hay en los bytes). Los controles de ausencia, argumentos y
truncado no dependen del firmware y corren siempre.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "scripts/gui/harness"))
import usb_pc_contract as uc  # type: ignore[import-not-found]

LIB = uc.USR / "lib"
fw = pytest.mark.skipif(not (LIB / "viewUnified6.so").is_file(),
                        reason="falta firmware/extracted/fw321")
ELFS = ("viewUnified2.so", "viewUnified6.so", "libObj.so")


def copia(usr: Path, nombre: str, cambia=None) -> None:
    """Copia un .so del firmware a un /usr de prueba, opcionalmente alterado."""
    (usr / "lib").mkdir(parents=True, exist_ok=True)
    b = (LIB / nombre).read_bytes()
    (usr / "lib" / nombre).write_bytes(cambia(b) if cambia else b)


def sin_cadenas(*nombres: str):
    """Borra cadenas del .rodata conservando el tamaño (los offsets no se mueven)."""
    def cambia(b: bytes) -> bytes:
        for n in nombres:
            b = b.replace(n.encode(), b"\0" * len(n))
        return b
    return cambia


@fw
def test_contrato_cumplido_y_salida_cero(capsys):
    assert uc.main([]) == 0
    texto = capsys.readouterr().out
    assert texto.count("OK  ") == 10 and "FALLA" not in texto


@fw
def test_evidencia_fijada_en_bytes():
    vu2 = (LIB / "viewUnified2.so").read_bytes()
    c2 = uc.cadenas(vu2)
    # DefRootView::ActionOpenUSB: los cuatro nombres en un mismo bloque de 0x36 B
    cerca = {k: [a for a in uc.refs(vu2, c2, n) if a < 0x180000]
             for k, n in uc.VISTAS.items()}
    assert cerca == {"AUTO": [0x172CCC], "MASS": [0x172CDE],
                     "MTP": [0x172CF0], "REMOTE": [0x172D02]}
    # el byte que decide es la propiedad de Backup 0x107001F, en su literal pool
    assert uc.palabras(vu2, uc.SELECTOR, 0x172C00, 0x172D40) == [0x172CA8]
    # las cuatro entradas son funciones exportadas de 36 B, no cadenas sueltas
    sym = {n: (va, sz) for n, va, sz, t, shn
           in uc.dynsym((LIB / "viewUnified6.so").read_bytes()) if shn and t == 2}
    assert {n: sym[n] for n in (p[1] for p in uc.LANZADORES.values())} == {
        "ViewUsbAutoToInstance": (0x14A83, 36),
        "ViewUsbMassStorageToInstance": (0x18B53, 36),
        "ViewUsbMTPToInstance": (0x16E4B, 36),
        "ViewUsbRemotePcToInstance": (0x1A0FF, 36)}


@fw
def test_estados_distintos_por_vista():
    c6 = uc.cadenas((LIB / "viewUnified6.so").read_bytes())
    # Mass Storage no tiene capa MTP y Auto sí trae las dos transiciones
    assert not uc.tiene_estado(c6, "viewusbmassstorage", "CONNECTED_MTP")
    assert uc.tiene_estado(c6, "viewusbauto", "CONNECTING_MTP")
    assert uc.tiene_estado(c6, "viewusbremotepc", "TIMEOUT")
    # el registro nombra .so que no existen: no hay fichero que montar
    assert not [p for p in ("viewUsbMassStorage.so", "viewUsbMTP.so") if (LIB / p).exists()]


@fw
def test_informe_json_coincide_con_el_contrato(capsys):
    assert uc.main(["--json"]) == 0
    datos = json.loads(capsys.readouterr().out)
    assert datos == uc.contrato(uc.USR) and all(v["ok"] for v in datos.values())


@fw
def test_sin_lanzadores_es_falla_y_no_keyerror(tmp_path, capsys):
    """Regresión: sin las cadenas de lanzador el control falla; antes reventaba con KeyError."""
    usr = tmp_path / "usr"
    copia(usr, "viewUnified6.so")
    copia(usr, "libObj.so")
    copia(usr, "viewUnified2.so",
          sin_cadenas("viewUsbMassStorage.so", "ViewUsbMassStorageToInstance"))
    c = uc.contrato(usr)  # no lanza
    assert c["lanzadores-en-el-registro"]["ok"] is False
    falta = c["lanzadores-en-el-registro"]["evidencia"]
    assert "6/8 cadenas" in falta and "viewUsbMassStorage.so" in falta
    assert uc.main(["--usr", str(usr)]) == 1
    salida = capsys.readouterr()
    assert "FALLA lanzadores-en-el-registro" in salida.out
    assert "Traceback" not in salida.out + salida.err


@fw
def test_sin_nombre_de_vista_es_falla_y_no_keyerror(tmp_path, capsys):
    """Regresión: sin `view/USBMASSSTORAGE` ni el registro ni la selección pueden petar."""
    usr = tmp_path / "usr"
    copia(usr, "viewUnified6.so")
    copia(usr, "libObj.so")
    copia(usr, "viewUnified2.so", sin_cadenas("view/USBMASSSTORAGE"))
    c = uc.contrato(usr)
    assert c["registro-de-vistas"]["ok"] is False
    assert c["seleccion-por-backup"]["ok"] is False
    assert uc.main(["--usr", str(usr)]) == 1
    assert "Traceback" not in capsys.readouterr().out


@fw
def test_so_truncado_real_es_fallo_de_estructura(tmp_path, capsys):
    usr = tmp_path / "usr"
    copia(usr, "viewUnified2.so")
    copia(usr, "libObj.so")
    copia(usr, "viewUnified6.so", lambda b: b[:0x2000])
    assert uc.main(["--usr", str(usr)]) == 1
    err = capsys.readouterr().err
    assert "estructura del .so no válida" in err and "Traceback" not in err


def test_so_que_no_es_elf_devuelve_1(tmp_path, capsys):
    usr = tmp_path / "usr"
    (usr / "lib").mkdir(parents=True)
    for n in ELFS:
        (usr / "lib" / n).write_bytes(b"\x7fELF" + b"\0" * 0x100)
    assert uc.main(["--usr", str(usr)]) == 1
    err = capsys.readouterr().err
    assert "estructura del .so no válida" in err and "Traceback" not in err


def test_faltan_ficheros_requeridos_devuelve_2(tmp_path, capsys):
    usr = tmp_path / "usr"
    (usr / "lib").mkdir(parents=True)
    (usr / "lib/viewUnified6.so").write_bytes(b"\x7fELF" + b"\0" * 0x40)
    assert uc.main(["--usr", str(usr)]) == 2
    err = capsys.readouterr().err
    assert "lib/viewUnified2.so" in err


def test_usr_sin_valor_es_error_de_uso():
    with pytest.raises(SystemExit) as excusa:
        uc.main(["--usr"])
    assert excusa.value.code == 2


def test_usr_inexistente_devuelve_2(tmp_path, capsys):
    assert uc.main(["--usr", str(tmp_path)]) == 2
    assert "falta el firmware" in capsys.readouterr().err


# --- la acción que abre las vistas: id medido, ruta medida y control del shim ---------
SHIM = RAIZ / "scripts/gui/harness/shim/sonyshim.c"
MINIMOS = {"lee-el-control": 'getenv("USBPC")',
           "sintetiza-el-backup": "0x0107001f",
           "id-medido": "id == 3",
           "accion-por-execaction": "_ZN11DefRootView21ActionCheckerListBase10execActionEi",
           "abi-verificada": "0x4510e8",
           "falla-cerrado": "no se emite nada",
           "apagado-por-omision": "0 = apagado"}


def control_usbpc(fuente: str) -> dict[str, bool]:
    """Mínimos que el control `USBPC` del shim debe seguir cumpliendo (texto del fuente)."""
    return {k: v in fuente for k, v in MINIMOS.items()}


@fw
def test_accion_usb_con_el_id_medido():
    c = uc.contrato(uc.USR)["accion-usb-en-el-arbol-raiz"]
    assert c["ok"] is True
    # el id sale del `movs r2,#3` del registro, no de una tabla en ejecución
    assert f"id {uc.ACCION['id']}" in c["evidencia"] and "`movs r2,#3`" in c["evidencia"]
    assert f"{uc.ACCION['registro']:#x}" in c["evidencia"]
    assert f"{uc.ACCION['vtable']:#x}" in c["evidencia"]


@fw
def test_la_vtable_sale_del_rtti_y_no_de_una_constante(tmp_path):
    """Si el RTTI no está, el control se cae en vez de devolver un número copiado."""
    vu2 = (LIB / "viewUnified2.so").read_bytes()
    assert uc.vtable_de(vu2, uc.ACCION["rtti"]) == (0x4510D0, uc.ACCION["vtable"])
    assert uc.vtable_de(vu2, uc.ACCION["lista_rtti"]) == (0x4515B4, uc.ACCION["lista_vtable"])
    usr = tmp_path / "usr"
    copia(usr, "viewUnified6.so")
    copia(usr, "libObj.so")
    copia(usr, "viewUnified2.so", sin_cadenas(uc.ACCION["rtti"]))
    with pytest.raises(uc.Estructura):
        uc.contrato(usr)


@fw
def test_cambiar_el_id_del_registro_rompe_el_contrato(tmp_path, capsys):
    """El id 3 no es un adorno: si el inmediato del registro cambia, el control falla."""
    usr = tmp_path / "usr"
    copia(usr, "viewUnified6.so")
    copia(usr, "libObj.so")
    b = (LIB / "viewUnified2.so").read_bytes()
    assert b[uc.ACCION["adden"]:uc.ACCION["adden"] + 2] == b"\x03\x22"  # movs r2,#3
    cambia = bytearray(b)
    cambia[uc.ACCION["adden"]] = 0x04
    (usr / "lib").mkdir(parents=True, exist_ok=True)
    (usr / "lib/viewUnified2.so").write_bytes(bytes(cambia))
    assert uc.contrato(usr)["accion-usb-en-el-arbol-raiz"]["ok"] is False
    assert uc.main(["--usr", str(usr)]) == 1
    salida = capsys.readouterr()
    assert "FALLA accion-usb-en-el-arbol-raiz" in salida.out
    assert "Traceback" not in salida.out + salida.err


@fw
def test_dispatch_event_no_lleva_el_id_de_la_accion(tmp_path):
    """La ruta medida es `execAction(3)`: DispatchEvent solo mira los ids 2 y 4."""
    ruta = uc.contrato(uc.USR)["ruta-de-ejecucion-usb"]
    assert ruta["ok"] is True
    assert "DispatchEvent(3) no ejecuta la acción" in ruta["evidencia"]
    assert f"{uc.ACCION['execaction']:#x}" in ruta["evidencia"]
    # y los bytes que lo sostienen son los `cmp r1,#2`/`cmp r1,#4` del DispatchEvent del árbol
    b = (LIB / "viewUnified2.so").read_bytes()
    assert b[uc.ACCION["dispatch"]:uc.ACCION["dispatch"] + 2] == b"\x02\x29"
    assert b[uc.ACCION["dispatch"] + 8:uc.ACCION["dispatch"] + 10] == b"\x04\x29"
    usr = tmp_path / "usr"
    copia(usr, "viewUnified6.so")
    copia(usr, "libObj.so")
    cambia = bytearray(b)
    cambia[uc.ACCION["dispatch"] + 8] = 0x03
    (usr / "lib").mkdir(parents=True, exist_ok=True)
    (usr / "lib/viewUnified2.so").write_bytes(bytes(cambia))
    assert uc.contrato(usr)["ruta-de-ejecucion-usb"]["ok"] is False


def test_control_usbpc_del_shim_cumple_los_minimos():
    faltan = [k for k, v in control_usbpc(SHIM.read_text()).items() if not v]
    assert not faltan, f"el control USBPC perdió: {faltan}"


def test_control_usbpc_sin_fallo_cerrado_no_cumple():
    """La comprobación muerde: sin el mensaje de fallo cerrado, el contrato dice que no."""
    fuente = SHIM.read_text().replace("no se emite nada", "")
    c = control_usbpc(fuente)
    assert c["falla-cerrado"] is False and c["lee-el-control"] is True


# --- orden, vida y exclusión del control del shim (revisión C0–C4, C8) -----------------
def bloque_usbpc() -> str:
    """El tramo del shim que implementa USBPC: del comentario del control a `usbpc_init`."""
    s = SHIM.read_text()
    return s[s.index("/* USBPC=<0..4> (por omisión apagado"):s.index("static void usbpc_init(void)")]


def test_usbpc_resuelve_execaction_despues_de_ver_el_registro():
    """C0: el símbolo se busca al ejecutar (tras ver el registro), no al crear el hilo.

    Antes fallaba: la resolución estaba lo primero y `lobj_h` aún valía NULL en el
    constructor, así que el hilo salía por el camino de fallo en todas las carreras.
    """
    b = bloque_usbpc()
    assert b.index("!usbpc_lista") < b.index("execActionEi")


def test_usbpc_revalida_los_punteros_justo_antes_de_llamar():
    """C1: `readable` + vptr del árbol (`0x4515c8`) y de la acción (`0x4510e8`) antes de usar."""
    b = bloque_usbpc()
    reval = b[b.index("static int usbpc_vivo"):b.index("static void usbpc_hazlo")]
    assert reval.count("readable(") >= 2, "hay que comprobar que ambos punteros son legibles"
    assert "0x4515c8" in reval and "0x4510e8" in reval
    hazlo = b[b.index("static void usbpc_hazlo"):]
    assert hazlo.index("usbpc_vivo(") < hazlo.index("(lista, 3)"), "se revalida antes de llamar al ejecutor"
    assert "no se emite nada" in b
    # y el árbol se puede reconstruir: la captura no se queda anclada al primero
    assert "!usbpc_accion" not in b


def test_usbpc_se_ejecuta_en_el_hilo_de_la_ui():
    """C2: marca pendiente consumida en `issue_cmd` (como `msg_pend`), no desde un hilo propio."""
    s = SHIM.read_text()
    cuerpo = s[s.index("static int issue_cmd("):]
    cuerpo = cuerpo[:cuerpo.index("\n}\n")]
    assert "usbpc_pend" in cuerpo and "usbpc_hazlo()" in cuerpo
    b = bloque_usbpc()
    assert "usbpc_tid" in b and "syscall(224)" in b, "sólo el hilo dueño del mapa puede ejecutar la acción"
    assert "ex(usbpc_lista" not in b   # el hilo no llama al ejecutor de acciones


def test_usbpc_no_se_traga_el_registro_si_falta_elsimbolo_real():
    """C3: si `nextsym(addAction)` falla se registra; con el control apagado sólo se reenvía."""
    b = bloque_usbpc()
    i = b.index('if (!real) real = nextsym("_ZN11DefRootView21ActionCheckerListBase9addActionEiPNS_10ActionBaseE")')
    assert "efp(" in b[i:i + 500] and "se pierde" in b[i:i + 500]
    j = b.index("real(lista, id, accion)")
    assert "usbpc_m && id == 3" in b[j:], "la captura debe quedar detrás de usbpc_m (apagado = no hace nada)"


def test_usbpc_desarma_y_deja_de_sintetizar_el_backup():
    """C8: al fallar se apaga `usbpc_m`, así que `bk_find` deja de mentir sobre 0x107001f."""
    b = bloque_usbpc()
    desarma = b[b.index("static void usbpc_desarma"):b.index("static void usbpc_captura")]
    assert "usbpc_m = 0" in desarma and "desarmado" in desarma
    assert b.count("usbpc_desarma(") >= 4, "captura, hilo y ejecutor desarman al fallar"
    s = SHIM.read_text()
    assert "static void *volatile usbpc_lista, *volatile usbpc_accion" in s   # C4


def test_usbpc_esta_documentado():
    """C5: el convenio del repo documenta las variables del shim en docs/gui."""
    doc = (RAIZ / "docs/gui/g22-usb-pc-contrato.md").read_text().lower()
    for var in ("usbpc=", "usbpcw", "usbpcat"):
        assert var in doc
    assert "execaction(3)" in doc and "0x176efc" in doc   # el id medido y su ruta
