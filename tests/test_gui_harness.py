"""G22-B — arnés de la UI: formato de `bk.tbl` (gen_bk.py ↔ `bk_find` del shim) y compilación de `sonyshim.c`."""
from __future__ import annotations

import os
import shutil
import struct
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
HARNESS = ROOT / "scripts/gui/harness"
NVRAM = ROOT / "analysis/camera-dumps/20261105-volcado-total-nvram/backup_flash.bin"
CAM_LIB = ROOT / "firmware/extracted/fw321/firmware.tar_unpacked/0700_part_image/dev/nflasha7_unpacked_unpacked/lib"
WORK = Path(os.environ.get("A6000_HARNESS_WORK", ROOT / "analysis/gui/g22/harness"))


# F4: DERECHA (0x1af, índice 0x14) a los 150 s e INTRO (CEC 0xe000000, índice 0x1bc) a los 160 s abren «Ajustes personalizados», página 4
SUBMENU_ENV = ("WAIT=200 CVWAIT=0 POKE=fef348 OPENVIEW=view/ROOT,view/GLOBAL_MENU OPENVIEWAT=40 OPENVIEWGAP=14 "
               "STARTEV=11004002:100,11004012,11004013 STARTGAP=f SALVAGE=0 SKIPFN=7fa3d4=0 ACKQ0=58003f FULLLOG=1 "
               "KEYQ=7a0020 KEYONACTIVE=0 KEYINIT=7000001:1:177 KEYINITON=06A_viewUnified2 GPUDUMP=/tmp/gpu.txt "
               "DUMPAT=185 DUMPTHR=ninguno AREADUMP=stream@80000000,stream@bc000000 "
               "INJECT=96:7a0020:1af,0,1,0,14/96:7a0020:1af,0,0,0,14/a0:7a0020:e000000,0,1,0,1bc/a0:7a0020:e000000,0,0,0,1bc")
PKG379 = ROOT / "analysis/gui/g22/pkg-379w"


def filas_de_texto(png: Path) -> int:
    """Filas de ajustes de la página del submenú: franjas con texto claro en la columna de nombres."""
    import numpy as np
    from PIL import Image
    b = (np.asarray(Image.open(png))[130:420, 20:330].max(axis=2) > 128).any(axis=1)
    return int(np.count_nonzero(np.diff(b.astype(int)) == 1) + b[0])


def bk_find(tbl: bytes, wanted: int) -> bytes | None:
    """Mismo recorrido que `bk_find()` en sonyshim.c: registros {id u32, len u32, datos rellenados a 4}."""
    o = 0
    while o + 8 <= len(tbl):
        i, n = struct.unpack_from("<II", tbl, o)
        if i == wanted:
            return tbl[o + 8:o + 8 + n]
        o += 8 + ((n + 3) & ~3)
    return None


def bk_u32(tbl: bytes, wanted: int) -> int:
    d = bk_find(tbl, wanted)
    assert d is not None and len(d) == 4, hex(wanted)
    return struct.unpack("<I", d)[0]


@pytest.mark.skipif(not NVRAM.exists(), reason="volcado NVRAM no disponible")
def test_gen_bk_sirve_la_zona_mwf(tmp_path: Path) -> None:
    out = tmp_path / "bk.tbl"
    subprocess.run([sys.executable, str(HARNESS / "gen_bk.py"), str(NVRAM), str(out)], check=True)
    tbl = out.read_bytes()
    # Valores que libObj pide al servicio 0x3e014d al arrancar (G22-B avance 5): base física y tamaño de la zona fija MWF.
    assert bk_u32(tbl, 0xFA0028) == 0x82DF9000
    assert bk_u32(tbl, 0xFA005D) == 0x7C000
    assert bk_find(tbl, 0xFFFFFFFF) is None


@pytest.mark.skipif(not (shutil.which("clang") and CAM_LIB.exists() and (WORK / "sysroot/usr/include/arm-linux-gnueabihf").is_dir()),
                    reason="clang, rootfs de la cámara o sysroot Debian (setup.sh) no disponibles")
def test_shim_compila_y_exporta_los_ganchos(tmp_path: Path) -> None:
    so = tmp_path / "sonyshim.so"
    subprocess.run(["sh", str(HARNESS / "shim/build.sh"), str(WORK / "sysroot"), str(CAM_LIB), str(so)], check=True)
    syms = subprocess.run(["readelf", "--dyn-syms", "-W", str(so)], capture_output=True, text=True, check=True).stdout
    for hook in ("open", "open64", "ioctl", "mmap", "fopen", "dlopen", "pthread_cond_wait", "munmap", "abort"):
        assert f" {hook}\n" in syms or f" {hook}@" in syms, hook


def test_gpu_draw_no_descarta_listas_de_mas_de_64_vertices() -> None:
    """§5.18z⁶: el marco de foco y las filas del menú son listas de 118–454 vértices; con tope 64 no se dibujaban y el cursor desaparecía."""
    src = (HARNESS / "shim/sonyshim.c").read_text()
    draw = src[src.index("static void gpu_draw("):src.index("/* LIVE=/dev/vportNp1")]
    assert "n > 64" not in draw and "n > 4095" in draw and "sx[4096]" in draw


def test_menu_se_reabre_con_la_ruta_real_de_la_camara() -> None:
    """§5.18z⁷ + G22-MENU: MENU abre «@V00E» (DefRootView::ActionOpenSettingMenu) y lo cierra el shim volviendo a la vista de disparo.

    Medido 26-11-2026: dejar el cierre a la UI hacía falta una tercera pulsación (la siguiente al openView se perdía), así que el
    interruptor y las dos ramas viven en el shim; `menu_track` sigue corrigiéndolo con las trazas Vn/Vd si la UI cambia de vista.
    """
    src = (HARNESS / "shim/sonyshim.c").read_text()
    assert 'strncmp(p + 4, "07C_", 4)' in src and '"@V00E"' in src
    assert "m[0] == 0x1ab && m[2] == 1) { swallow = 1; menu_open = !menu_open;" in src and "view/STLREC" in src
    assert 'ln[0] == \'N\') menu_open = 0' in src  # el anfitrión avisa al conectar: el menú no está abierto


def test_arranca_en_la_pantalla_de_disparo() -> None:
    """§5.18z¹²: con ModelStillRec creado (POSTROOTEV), view/STLREC (0x88) dibuja la OSD de disparo como en la cámara ([CmnViewMgrSetSave] MAAJID);
    el emulador arranca en ella, sin el menú abierto (MENU lo abre por @V00E)."""
    live, _ = _live()
    assert "OPENVIEW=view/ROOT,view/STLREC" in live.SHIMENV and "@V00E" not in live.SHIMENV


def test_botones_y_diales_de_la_a6000_con_indices_del_driver() -> None:
    """§5.18z¹²: {clave, índice físico} de la tabla del driver de InfraInput volcada en el arranque (this+0x18, 0x30 B por índice);
    los diales llevan el paso con signo (callback_dial_signed_speed) y el dial de modos va a callback_mode_dial (KEY_POS_MODE_DIAL)."""
    live, _ = _live()
    t = live.TECLAS
    assert t["fn"] == (0x70A1, 0x95) and t["disp"] == (0x1F9, 0x21) and t["movie"] == (0x1F0, 0x1A) and t["borrar"] == (0x1F8, 0x20)
    assert t["semipulsacion"] == (0x1F1, 0x1B) and t["c1"] == (0x66, 0xD) and t["reproduccion"] == (0x1F7, 0x1F)
    assert t["rueda_der"] == (0x10000015, 0x1E5, 1) and t["rueda_izq"] == (0x10000015, 0x1E5, -1)
    assert t["dial_der"] == (0x10000014, 0x1E4, 1) and t["dial_izq"] == (0x10000014, 0x1E4, -1)
    assert live.DIAL_MODO == (0x7025, 0x27) and len(live.POSICIONES_MODO) == 7  # E2E-13 + G22-DIAL-POS: solo los estados verificados
    sent = []
    vm = type("V", (), {"tecla": lambda self, k, v, i: sent.append((k, v, i))})()
    live.pulsa(vm, "rueda_izq", 1); live.pulsa(vm, "rueda_izq", 0); live.pulsa(vm, "fn", 1); live.pulsa(vm, "fn", 0)
    assert sent == [(0x10000015, 0xFFFFFFFF, 0x1E5), (0x70A1, 1, 0x95), (0x70A1, 0, 0x95)]  # el giro no tiene suelta


def test_sensor_de_ojo_no_se_simula_en_el_anfitrion() -> None:
    """Fila 14 sigue NO: el anfitrión no puede conmutar panel/visor, así que el botón queda deshabilitado y
    no oscurece el lienzo ni envía nada (hacerlo «simulaba» el visor y tapaba el fotograma real).
    Contrato: §8.3 de docs/gui/g22-visor-contrato.md y tests/test_g22_evf_replay.py."""
    live, _ = _live()
    p = live.PAGINA
    assert 'id="ojo"' in p and 'id="evf"' not in p, "el lienzo muerto se leía como «visor negro»"
    assert 'class="evfno"' in p and "visor: no emulado (G22 fila 14)" in p
    assert "ojoB.disabled=true" in p and "KeyV" not in p and "pinta0=pinta" not in p
    assert "Monitor apagado: ojo en el visor" not in p


def test_postrootev_crea_modelstillrec_tras_view_root() -> None:
    """§5.18z⁸: tras abrir view/ROOT el shim lanza @T0E3 (POSTROOTEV), que instancia model/STILL_REC (@M00F)."""
    live, _ = _live()
    assert "POSTROOTEV=11004002:e3" in live.SHIMENV
    src = (HARNESS / "shim/sonyshim.c").read_text()
    assert 'getenv("POSTROOTEV") && !strcmp(it, "view/ROOT")' in src and 'startev(getenv("POSTROOTEV"))' in src


def test_vdf_59000e_responde_y_stat_msgq_cuenta_pendientes() -> None:
    """§5.18z⁹: cada petición a 0x59000e recibe respuesta tipo 2 (MSGID 0x8200) y stat_msgq informa los pendientes (freeOsalId no se bloquea)."""
    src = (HARNESS / "shim/sonyshim.c").read_text()
    assert "w[0] == 0x59000e && !getenv(\"NOVDF59\")" in src and "body[-1] = 0x8200" in src
    assert "o[0] = n; o[1] = ackq_q(w[0]); o[2] = o[3] = 0;" in src


def test_efcs_emula_respuesta_objcamera_y_backup_107086e() -> None:
    """g22-respuesta-efcs-objcamera §6: la orden 0x75fa (libObj+0x689745) no llega a ObjCamera en el arnés; el shim aplica
    el efecto de CMP 0x75fb/EVT 0x85a6 (ranuras SET/ACT del modelo) y escribe Backup 0x107086e (1 = Activar, 2 = Desactivar);
    al crear ModelStillRec (libObj+0x681eb2) carga las ranuras desde ese registro para que el ajuste sobreviva al arranque en frío."""
    src = (HARNESS / "shim/sonyshim.c").read_text()
    assert "base + 0x689745" in src and "efcs_pc = base + 0x681eb2" in src
    assert "0x107086e" in src and "base + 0x68e0ce + 1" in src and 'getenv("NOEFCS")' in src
    assert 'efcs_ra = getenv("EFCSEMU") ? base + 0x689745 : 0' in src, "E2E-17: el atajo EFCS es opt-in; por omisión la orden 0x75fa la atiende ObjCamera y llega a av-cam"


def test_efcs_acepta_ordenes_repetidas_aunque_objcamera_devuelva_65535() -> None:
    """E2E-6 (G75 T43): ObjCamera::IssueCommandAsync (libObj+0x98dad8) devuelve 0xffff desde la 2.ª orden 0x75fa; la emulación aplica
    el efecto igualmente y devuelve 0 (Activar -> Desactivar -> Activar persiste en 0x107086e)."""
    src = (HARNESS / "shim/sonyshim.c").read_text()
    assert "(!r || r == 65535) && (r5 == 1 || r5 == 2)" in src and "        r = 0;\n" in src


def test_50004_pinget_responde_con_eco_de_pin() -> None:
    """g22-respuesta-efcs-objcamera §10: CAMUSER (libObj 0xaeebee → 0xa14f88) pide por dataflow a 0x50004 {cate 0x1000, msg} con
    pinType/pinDir/pinNo en carga+8..+0x13 y compara la respuesta tipo 1 (0x20 B) con lo pedido (0x97ecd4); con ceros queda en error."""
    src = (HARNESS / "shim/sonyshim.c").read_text()
    assert 'w[0] == 0x50004 && !getenv("NO50004")' in src and "dataflow_reply(w[0], rq, (unsigned char *)m, 1)" in src


def test_tracefn_se_arma_en_caliente_sin_pisar_trampas_armadas() -> None:
    """§10: «E TRACEFN=…» arma trampas tras el arranque; una dirección aún armada (UDF 0xde00) no se vuelve a guardar como original.

    G22-OYENTE (26-11-2026): si el arranque no llevaba `TRACEFN`, `trc_base` está a 0 y el armado en caliente busca la base
    de `libObj` con `libbase_de()`; antes la condición exigía `trc_base` y el armado se quedaba sin efecto.
    """
    src = (HARNESS / "shim/sonyshim.c").read_text()
    assert '!strcmp(ln + 2, "TRACEFN")) { unsigned long b = trc_base ? trc_base : libbase_de("libObj.so")' in src
    assert "trace_fns(b);" in src and "if (*p == 0xde00)" in src


def test_fecha_inicial_900141_orden_3_responde_con_fecha() -> None:
    """§5.18z¹⁰: osal_get_init_date (libObj+0x4f5b94) usa snd_sync_direct a 0x900141 orden 3; el shim respondía ceros sin registrar."""
    src = (HARNESS / "shim/sonyshim.c").read_text()
    assert "qid == 0x900141 && ((unsigned short *)m)[8] == 3" in src
    # mismo orden de Backup_read que libObj+0xb58c60…0xb58dbe: año = 0x90000e + 0x90000f, luego mes, día, hora, min, seg, área, verano
    assert "0x90000e, 0x90000f, 0x900008, 0x900004, 0x900006, 0x900007, 0x900009, 0x90000a, 0x900005" in src


@pytest.mark.skipif(not (os.environ.get("A6000_HARNESS_RUN") and (WORK / "base.cpio.gz").exists() and shutil.which("qemu-system-arm")),
                    reason="prueba lenta (≈ 2 min): A6000_HARNESS_RUN=1 y setup.sh hecho")
def test_arranque_en_qemu_llega_a_la_pila_de_ventanas() -> None:
    """Referencia del avance 23: im.elf vivo, > 55 módulos, sin aborto; libgrm, WindowServer, appFw.so y viewUnified2.so cargados."""
    env = {**os.environ, "SHIMENV": "WAIT=70 CVWAIT=0 POKE=fef348 FULLLOG=1"}
    out = subprocess.run([sys.executable, str(HARNESS / "run.py"), str(WORK), str(HARNESS / "im.sh"), "220"],
                         capture_output=True, text=True, check=True, env=env).stdout
    head = next(line for line in out.splitlines() if line.startswith("alive="))
    assert "alive=" in head and "alive= " not in head, head          # im.elf sigue vivo
    assert int(head.split("modulos=")[1]) >= 55, head
    assert "EXIT=" not in out
    log = (WORK / "guest.log").read_text(errors="replace")
    assert "B  Ii 080_libgrm.so" in log and "Initialize Window System" in log
    assert "E  Ii 083_appFw.so" in log and "dlopen(viewUnified2.so) ->" in log  # hilo de aplicación (SEMSIG) y vistas cargadas


@pytest.mark.skipif(not (os.environ.get("A6000_HARNESS_RUN") and (WORK / "base.cpio.gz").exists() and shutil.which("qemu-system-arm")),
                    reason="prueba lenta (≈ 4 min): A6000_HARNESS_RUN=1 y setup.sh hecho")
def test_ciclo_de_modelos_completo_con_acuse_adf() -> None:
    """§5.18v–w: con la respuesta dataflow de ADF (ACKQ0=58003f) ObjMic termina Og, Mi 0ED cierra y el arranque llega a Ts y Mr."""
    env = {**os.environ, "SHIMENV": "WAIT=200 CVWAIT=0 POKE=fef348 OPENVIEW=view/ROOT OPENVIEWAT=40 STARTEV=11004002:100,11004012,11004013 "
                                     "STARTGAP=f SALVAGE=0 SKIPFN=7fa3d4=0 ACKQ0=58003f FULLLOG=1 "
                                     "KEYQ=7a0020 KEYONACTIVE=0 KEYINIT=7000001:1:177 KEYINITON=06A_viewUnified2"}
    subprocess.run([sys.executable, str(HARNESS / "run.py"), str(WORK), str(HARNESS / "im.sh"), "300"],
                   capture_output=True, text=True, check=True, env=env)
    log = (WORK / "guest.log").read_text(errors="replace")
    assert "PrcGetFuncComp(seq_id=" in log and "Unregisterd msg" not in log
    for tag in ("E  Og 001_ObjMic", "E  Mi 0ED_libObj.so", "E  Ts", "E  Mr 0DC_libObj.so"):
        assert tag in log, tag
    # §5.18w: estado inicial del jack USB (KEYINIT) → el checker de ViewRootPowerSw coincide con la cámara sin PATCHFN
    assert "execCheck timeSettled : 2, jackStatus : 2" in log and "execCheck retVal : 0" in log


def test_gpu_jobs_decodifica_lista_y_tabla() -> None:
    """Formato medido en §5.18y: pares registro/valor, escritura consecutiva (0x0450f026 + 5 palabras) y fin 0x010=0x12345678."""
    import struct as st
    sys.path.insert(0, str(HARNESS))
    from gpu_jobs import decodifica_lista, trabajos
    words = [0x0041F000, 2, 0x0450F026, 7, 1, 2, 3, 4, 0x0202F000, 0x90000004, 0x0010F000, 0x12345678, 0xDEAD]
    lista = decodifica_lista(st.pack(f"<{len(words)}I", *words), 0, len(words))
    assert lista == [(0x41, [2]), (0x450, [7, 1, 2, 3, 4]), (0x202, [0x90000004]), (0x10, [0x12345678])]
    win = bytearray(0xE8 + 2 * 0x8C)
    st.pack_into("<I", win, 0xE8 + 0x8C + 16, 7)
    assert [(k, e[4]) for k, e in trabajos(bytes(win))] == [(1, 7)]


def test_gpu_raster_dibuja_cuadrilatero_a8_trasladado(tmp_path: Path) -> None:
    """§5.18z: textura A8 en mosaico 8×8, cuadrilátero local 8×8 con traslación (10, 20) por la matriz afín del vértice."""
    import numpy as np
    from PIL import Image
    sys.path.insert(0, str(HARNESS))
    from gpu_raster import main
    tex = bytearray(64)
    tex[0] = 0xFF  # píxel (0, 0) de la textura: índice de Morton 0
    (tmp_path / "area_stream_80000000.bin").write_bytes(bytes(tex))
    regs = "0586 0000f000 00080008\n0589 0000f000 10000000\n058f 0000f000 00000008\n0202 0000f000 90000004\n"
    vtx = "".join(f"VTX {k} {x} {y} 1 1 1 1 1 {u} {v} 1 0 10 0 1 20 0\n" for k, (x, y, u, v) in enumerate([(0, 0, 0, 0), (0, 8, 0, 1), (8, 0, 1, 0), (8, 8, 1, 1)]))
    (tmp_path / "gpu.txt").write_text("JOB 1 lista=0x800a4740\n" + regs + vtx)
    main(tmp_path, tmp_path / "out.png")
    img = np.asarray(Image.open(tmp_path / "out.png"))
    assert img[20, 10].tolist() == [255, 255, 255]   # texel (0,0) opaco → blanco en (10, 20)
    assert img[20, 11].tolist() == [0, 0, 0] and img[19, 10].tolist() == [0, 0, 0]
    assert int(img.sum()) == 3 * 255


@pytest.mark.skipif(not (os.environ.get("A6000_HARNESS_RUN") and (WORK / "base.cpio.gz").exists() and shutil.which("qemu-system-arm")),
                    reason="prueba lenta (≈ 5 min): A6000_HARNESS_RUN=1 y setup.sh hecho")
def test_menu_global_se_dibuja() -> None:
    """§5.18z: con la cola de la GPU sin reencolados y /dev/ldec emulado, view/GLOBAL_MENU lanza ≥ 15 listas; el rasterizador saca texto e imágenes."""
    import numpy as np
    from PIL import Image
    gpu = WORK / "gpu.txt"
    gpu.unlink(missing_ok=True)
    env = {**os.environ, "SHIMENV": "WAIT=160 CVWAIT=0 POKE=fef348 OPENVIEW=view/ROOT,view/GLOBAL_MENU OPENVIEWAT=40 OPENVIEWGAP=14 "
                                     "STARTEV=11004002:100,11004012,11004013 STARTGAP=f SALVAGE=0 SKIPFN=7fa3d4=0 ACKQ0=58003f FULLLOG=1 "
                                     "KEYQ=7a0020 KEYONACTIVE=0 KEYINIT=7000001:1:177 KEYINITON=06A_viewUnified2 GPUDUMP=/tmp/gpu.txt "
                                     "DUMPAT=150 DUMPTHR=ninguno AREADUMP=stream@80000000,stream@bc000000"}
    subprocess.run([sys.executable, str(HARNESS / "run.py"), str(WORK), str(HARNESS / "im.sh"), "270"],
                   capture_output=True, text=True, check=True, env=env)
    assert gpu.read_text().count("\n0202 0000f000 90000004") >= 15
    subprocess.run([sys.executable, str(HARNESS / "gpu_raster.py"), str(WORK), str(WORK / "menu.png")], check=True, capture_output=True)
    img = np.asarray(Image.open(WORK / "menu.png"))
    assert (img.max(axis=2) > 128).sum() > 5000  # texto blanco/gris de las seis categorías y el título
    mx = img.max(axis=2)
    assert ((mx > 20) & (mx < 128)).sum() > 60000  # medios tonos de las fotos de fondo: imágenes LZPT de /dev/ldec (§5.18z; sin ellas el fondo es negro)


@pytest.mark.skipif(not (os.environ.get("A6000_HARNESS_RUN") and (WORK / "base.cpio.gz").exists() and shutil.which("qemu-system-arm")),
                    reason="prueba lenta (≈ 5 min): A6000_HARNESS_RUN=1 y setup.sh hecho")
def test_teclas_derecha_e_intro_abren_submenu() -> None:
    """§5.18z (F4): DERECHA (clave 0x1af, índice 0x14) y INTRO (CEC 0xe000000, índice 0x1bc) por la cola del driver 0x7a0020
    abren la vista 0x27 (Ajustes personalizados); el submenú se dibuja con tiras de 16 vértices (pestaña activa)."""
    import numpy as np
    from PIL import Image
    gpu = WORK / "gpu.txt"
    gpu.unlink(missing_ok=True)
    env = {**os.environ, "SHIMENV": SUBMENU_ENV}
    subprocess.run([sys.executable, str(HARNESS / "run.py"), str(WORK), str(HARNESS / "im.sh"), "300"],
                   capture_output=True, text=True, check=True, env=env)
    log = (WORK / "guest.log").read_text(errors="replace")
    assert "E  Vo 00000027" in log  # vista del submenú abierta por la tecla
    assert "\n0202 0000f000 90000010" in gpu.read_text()
    subprocess.run([sys.executable, str(HARNESS / "gpu_raster.py"), str(WORK), str(WORK / "submenu.png")], check=True, capture_output=True)
    img = np.asarray(Image.open(WORK / "submenu.png"))
    assert (img[130:380, 20:620].max(axis=2) > 128).sum() > 8000  # cinco filas de ajustes con su valor
    assert filas_de_texto(WORK / "submenu.png") == 5  # firmware de Sony; el 3.79 añade dos (F5)


@pytest.mark.skipif(not ((PKG379 / "nflasha15-379.bin").exists() and (WORK / "stage/cam/usr").is_dir() and shutil.which("debugfs")),
                    reason="CFW 3.79 construido y setup.sh hecho")
def test_pkg_usr_saca_solo_los_ficheros_del_paquete(tmp_path: Path) -> None:
    """F5: el /usr leído de la imagen TPZL del 3.79 difiere del de Sony justo en los ficheros que el constructor sustituyó."""
    import json
    out = subprocess.run([sys.executable, str(HARNESS / "pkg_usr.py"), str(PKG379 / "nflasha15-379.bin"), str(WORK / "stage/cam/usr"), str(tmp_path)],
                         capture_output=True, text=True, check=True).stdout.split()
    assert out == json.loads((PKG379 / "build-nflasha15.json").read_text())["ficheros"]
    assert (tmp_path / "cam/usr/lib/viewUnified2.so").stat().st_mode & 0o111


@pytest.mark.skipif(not (os.environ.get("A6000_HARNESS_RUN") and (WORK / "base.cpio.gz").exists() and shutil.which("qemu-system-arm")
                         and (PKG379 / "nflasha15-379.bin").exists()),
                    reason="prueba lenta (≈ 5 min): A6000_HARNESS_RUN=1, setup.sh hecho y CFW 3.79 construido")
def test_cfw_379_muestra_silent_y_picture_profile(tmp_path: Path) -> None:
    """F5: con el /usr del nflasha15 del 3.79 la página 4 de «Ajustes personalizados» tiene 6 filas (Sony: 5): «Silent Shooting» y «Picture Profile»."""
    subprocess.run([sys.executable, str(HARNESS / "pkg_usr.py"), str(PKG379 / "nflasha15-379.bin"), str(WORK / "stage/cam/usr"), str(tmp_path / "ovl")],
                   capture_output=True, check=True)
    w = tmp_path / "w"
    w.mkdir()
    for n in ("vmlinuz", "base.cpio.gz", "overlay"):
        (w / n).symlink_to(WORK / n)
    env = {**os.environ, "SHIMENV": SUBMENU_ENV, "OVERLAY2": str(tmp_path / "ovl")}
    subprocess.run([sys.executable, str(HARNESS / "run.py"), str(w), str(HARNESS / "im.sh"), "300"], capture_output=True, text=True, check=True, env=env)
    assert "E  Vo 00000027" in (w / "guest.log").read_text(errors="replace")
    subprocess.run([sys.executable, str(HARNESS / "gpu_raster.py"), str(w), str(w / "submenu.png")], check=True, capture_output=True)
    assert filas_de_texto(w / "submenu.png") == 6


def _live():
    sys.path.insert(0, str(HARNESS))
    import live
    import run
    return live, run


def test_bk_patch_sustituye_y_anade_registros() -> None:
    _, run = _live()
    tbl = struct.pack("<II", 1, 1) + b"\x05\0\0\0" + struct.pack("<II", 2, 5) + b"abcde\0\0\0"
    out = run.bk_patch(tbl, {1: b"\x09", 2: b"xy", 7: b"\x01\x02\x03\x04"})
    assert out == (struct.pack("<II", 1, 1) + b"\x09\0\0\0" + struct.pack("<II", 2, 2) + b"xy\0\0" + struct.pack("<II", 7, 4) + b"\x01\x02\x03\x04")
    assert run.bk_patch(tbl, {}) == tbl


def test_huella_cambia_con_el_shim_el_entorno_y_el_overlay(tmp_path: Path) -> None:
    live, _ = _live()
    (tmp_path / "overlay/cam/usr/lib").mkdir(parents=True)
    so = tmp_path / "overlay/cam/usr/lib/sonyshim.so"
    so.write_bytes(b"uno")
    pkg = tmp_path / "pkg"
    pkg.mkdir()
    base = live.huella(tmp_path, "", "A=1")
    assert live.huella(tmp_path, "", "A=1") == base
    assert live.huella(tmp_path, "", "A=2") != base
    so.write_bytes(b"dos")
    assert live.huella(tmp_path, "", "A=1") != base
    (pkg / "x").write_bytes(b"1")
    assert live.huella(tmp_path, str(pkg), "A=1") != live.huella(tmp_path, "", "A=1")


def test_escribe_atomico_no_deja_temporales(tmp_path: Path) -> None:
    live, _ = _live()
    f = tmp_path / "nvram.json"
    live.escribe_atomico(f, b"{}")
    live.escribe_atomico(f, b'{"a": 1}')
    assert f.read_bytes() == b'{"a": 1}' and [p.name for p in tmp_path.iterdir()] == ["nvram.json"]


def test_msg_hora_lleva_la_hora_local() -> None:
    live, _ = _live()
    import time
    t = 1_800_000_000.7
    assert live.msg_hora(t) == f"T {int(t) + time.localtime(t).tm_gmtoff:x}\n".encode()


def test_emu_config_valida_teclas_y_defaults(tmp_path: Path) -> None:
    """T3: la config se completa con valores por defecto, rechaza botones/teclas repetidas y se guarda de forma atómica."""
    sys.path.insert(0, str(HARNESS))
    import emu_config as E
    botones = E.botones_conocidos()
    assert {"arriba", "abajo", "izquierda", "derecha", "menu", "intro", "disparador"} <= set(botones)  # las claves del literal TECLAS de live.py
    cfg = E.valida_config({"teclas": {"disparador": ["KeyP"], "menu": ["Escape"]}}, botones)
    assert cfg["teclas"]["disparador"] == ["KeyP"] and cfg["teclas"]["arriba"] == ["ArrowUp"] and cfg["sd"]["tamano_gb"] == 4
    assert E.mapa_inverso(cfg["teclas"])["KeyP"] == "disparador"
    assert E.valida_config({"teclas": {"menu": ["KeyF"]}}, botones)["teclas"]["fn"] == []  # un botón nuevo no hereda una tecla ya asignada
    for malo in ({"teclas": {"menu": ["KeyM"], "intro": ["KeyM"]}}, {"teclas": {"zoom": ["KeyF"]}}, {"teclas": {"menu": ["Ctrl+M"]}},
                 {"firmware": {"origen": "dat"}}, {"firmware": {"origen": "x"}}, {"sd": {"tamano_gb": 0}}, {"sensor": {"fuente": "tv"}}):
        with pytest.raises(ValueError):
            E.valida_config(malo, botones)
    ruta = tmp_path / "c/config.json"
    assert E.carga_config(ruta) == E.valida_config({})  # sin fichero: valores por defecto
    E.guarda_config({"red": {"telnet": True}}, ruta)
    assert E.carga_config(ruta)["red"] == {"telnet": True, "wifi": False, "puerto": 2323}


def test_emu_config_detecta_paquete_a6000() -> None:
    """T3: la cabecera FDAT identifica modelo/versión; un .dat de otra cámara o un fichero cualquiera dan un error claro."""
    sys.path.insert(0, str(HARNESS))
    import emu_config as E
    a6000, a6300 = ROOT / "analysis/darwin-patch/fdat/firmware_packed.dat", ROOT / "firmware/extracted/a6300-fw201/FirmwareData_ILCE6300.dat"
    if not (a6000.exists() and a6300.exists()):
        pytest.skip("faltan los .dat de ejemplo")
    assert E.cabecera_dat(a6000.read_bytes())["version"] == "3.22"
    with pytest.raises(E.DatError, match="otro modelo"):
        E.cabecera_dat(a6300.read_bytes())
    with pytest.raises(E.DatError, match="No es un paquete"):
        E.cabecera_dat(b"no soy un dat" * 100)


def test_sd_emu_numeracion_cuota_y_exif(tmp_path: Path) -> None:
    """T4: DCIM/NNNMSDCF/DSCnnnnn (modo Serie, paso de carpeta a los 9999), clips C%04d, cuota y EXIF mínimo."""
    sys.path.insert(0, str(HARNESS))
    import io

    import sd_emu as S
    from PIL import Image
    assert S.siguiente_foto(tmp_path) == (100, 1) and S.siguiente_clip(tmp_path) == 1
    assert S.ruta_foto(tmp_path, 100, 1) == tmp_path / "DCIM/100MSDCF/DSC00001.JPG"
    d = tmp_path / "DCIM/100MSDCF"
    d.mkdir(parents=True)
    (d / "DSC00007.ARW").write_bytes(b"x" * 10)  # los RAW también cuentan en la serie
    assert S.siguiente_foto(tmp_path) == (100, 8)
    (d / "DSC09999.JPG").write_bytes(b"x")
    assert S.siguiente_foto(tmp_path) == (101, 1)
    c = tmp_path / "PRIVATE/M4ROOT/CLIP"
    c.mkdir(parents=True)
    (c / "C0003.MP4").write_bytes(b"x")
    assert S.siguiente_clip(tmp_path) == 4 and S.ruta_clip(tmp_path, 4) == c / "C0004.MP4"
    assert S.usado(tmp_path) == 12 and S.cabe(tmp_path, 1, 1 << 30) is False and S.cabe(tmp_path, 1, 1000)
    assert S.estado(tmp_path, 4)["libre"] == 4 * (1 << 30) - 12
    buf = io.BytesIO()
    Image.new("RGB", (30, 20), "red").save(buf, "JPEG")
    ex = Image.open(io.BytesIO(S.jpeg_con_exif(buf.getvalue()))).getexif()
    assert (ex[0x010F], ex[0x0110]) == ("SONY", "ILCE-6000") and ex.get_ifd(0x8769)[0x9003] == ex[0x0132]


def test_red_args_telnet_y_wifi():
    import live
    assert live.red_args(None) == ("", [])
    assert live.red_args({"telnet": False, "wifi": False}) == ("", [])
    net, args = live.red_args({"telnet": True, "wifi": True, "puerto": 8623})
    assert net == " NET=telnet,wifi"
    assert "user,id=n0,hostfwd=tcp:127.0.0.1:8623-:23" in args and "virtio-net-device,netdev=n0,mac=fc:c2:de:3a:5d:5c" in args
    net, args = live.red_args({"wifi": True})
    assert net == " NET=wifi" and "hostfwd" not in args[1]


def test_red_puerto_valido():
    import emu_config as E
    with pytest.raises(ValueError, match="puerto"):
        E.valida_config({"red": {"puerto": 80}})


def test_build_initrd_incluye_nflasha4_solo_si_se_pide(tmp_path: Path) -> None:
    """§5.43: la imagen de /dev/nflasha4 (opt-in) viaja en /usr/share/nflasha4.img del initrd."""
    import gzip
    import subprocess as sp

    sys.path.insert(0, str(ROOT / "scripts" / "gui" / "harness"))
    import run

    work = tmp_path / "w"
    work.mkdir()
    (work / "base.cpio.gz").write_bytes(gzip.compress(b""))
    img = tmp_path / "n4.bin"
    img.write_bytes(b"\xff" * 8192)
    script = tmp_path / "s.sh"
    script.write_text("#!/bin/sh\n")
    for con in (False, True):
        t = tmp_path / f"t{con}"
        t.mkdir()
        ini = run.build_initrd(work, script, t, nflash4=img if con else None)
        lista = sp.run(["cpio", "-it", "--quiet"], input=gzip.decompress(ini.read_bytes()), capture_output=True, check=True).stdout.decode()
        assert ("cam/usr/share/nflasha4.img" in lista) is con


def test_shim_entrega_a_los_lectores_propios_de_cola_estatica() -> None:
    """E2E-9: ObjCamera espera en EE_START la concesión de InfraSelector (0x630130) y el aviso de CAMUSER_CAM_CAP (0x102021f); ambos hilos hacen rcv_msg sobre la cola y
    reciben lo que el propio im.elf les envía. Antes el shim descartaba esos envíos («a la cola de kernel … (descartado)») y EEStart no terminaba."""
    src = (HARNESS / "shim/sonyshim.c").read_text()
    assert 'if (!e) e = "630130,102021f"' in src and "buzón del lector propio" in src
    assert "memcpy(ol - 3, (unsigned *)m - 3, 12)" in src  # conserva la cola de respuesta que ObjCamera pone en la cabecera (−1)


def test_shim_solo_entrega_a_los_lectores_verificados_y_registra_quien_lee_y_envia() -> None:
    """E2E-11: entregar además 0x2a0116/0x290119/0x260185 deja EE_START sin cerrar (medido); la lista verificada sigue siendo 630130,102021f. El registro de rcv_msg/(descartado) lleva el llamador (ra=)."""
    src = (HARNESS / "shim/sonyshim.c").read_text()
    assert 'if (!e) e = "630130,102021f"' in src and "uipc_ra = __builtin_return_address(0)" in src
    assert 'LOG("uipc rcv_msg qid=%#x tmo=%d ra=%s"' in src and "(descartado) cab=%02x%02x%02x%02x datos=%08x %08x ra=%s" in src


def test_shimenv_deja_pasar_la_cola_0x4015e_a_av_cam() -> None:
    """E2E-3/T12: sin atajo del shim, libObj habla con el CapIdTblMgr real de av-cam (si no, av-cam no recibe InitEnd y el factor 26 de RelMgr no se libera)."""
    sys.path.insert(0, str(ROOT / "scripts/gui/harness"))
    import live

    assert "NO4015E=1" in live.construye_shimenv()


def test_camgr_0x30001_no_lo_atiende_ningun_atajo_por_omision() -> None:
    """OSD-ICONOS-1: los iconos de la pantalla de disparo los puebla el CamMgr real de av-cam (puente AVQ); ni el shim ni la LIRO VM inventan respuestas."""
    shim = (HARNESS / "shim/sonyshim.c").read_text()
    assert 'w[0] == 0x30001 && getenv("CAMGREMU")' in shim
    assert "0x30001" not in (ROOT / "scripts/gui/avcam/liro_vm.py").read_text().split("def servicio_kernel")[1].split("def entrega")[0]


def test_escritura_de_ui_al_backup_llega_al_backup_de_la_liro_vm(tmp_path: Path) -> None:
    """E2E-2: av-cam lee el mismo Backup que la UI escribe (NV), no solo el volcado estático."""
    import threading
    from types import SimpleNamespace
    sys.path.insert(0, str(ROOT / "scripts/gui/harness"))
    import live
    vm = SimpleNamespace(bk={0x1070217: b"\0"})
    v = live.Vm.__new__(live.Vm)
    v.nvram, v.nvram_f = {}, tmp_path / "nvram.json"
    v.puente = SimpleNamespace(cerrojo=threading.RLock(), vm=vm)
    v.nv("1070217 02")
    assert vm.bk[0x1070217] == b"\x02" and v.nvram[0x1070217] == b"\x02"


def test_issue_cmd_registra_categoria_id_y_retorno_bruto() -> None:
    """E2E-17 (G75 T49): IMCMDLOG distingue las órdenes por categoría/id y guarda el retorno de ObjCamera antes del efecto EFCS del shim."""
    src = (HARNESS / "shim/sonyshim.c").read_text()
    cuerpo = src[src.index("static int issue_cmd("):src.index("_ZN3MWF5ObjIf17IssueCommandAsyncEPvPNS_6ObjMsgE(void *h, void *msg) {")]
    assert "r_raw = r" in cuerpo and "GetCategoryId" in cuerpo and "GetMessageId" in cuerpo and "IssueCommandAsync cat=%#x id=%#x raw=%d" in cuerpo


def test_e2e_drv_interpreta_pasos() -> None:
    import importlib.util
    spec = importlib.util.spec_from_file_location("e2e_drv", HARNESS / "e2e_drv.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert callable(mod.captura) and callable(mod.post)


def test_t52_cadena_sq_menu_orden_confirmacion_avcam() -> None:
    """E2E-17 (G75 T52): S&Q 120/100 en el menú -> orden 0x75e4 con retorno 0 -> confirmación nativa 0x75e5 (libObj+0x98d27e/0x98d2a2, ranura 0x75e4) -> 0x408f valor 0x0107 en av-cam."""
    t = (HARNESS.parents[2] / "docs/gui/img/g75/t52-ordenes-y-confirmaciones.txt").read_text()
    assert "id=0x75e4 raw=0 " in t and "TRACE 98d27e" in t and "r0=75e5" in t and "r3=75e4" in t
    assert '"datos": "05008f40' in t and t.rstrip().splitlines()[-1].endswith('0107"}')


def test_t93_bootinfo_real_es_opt_in_con_valores_verificados() -> None:
    """E2E-3 (G75 T93): BOOTINFO=real contesta a 0x920111 (cola 0x924127) con el g_bf real de upm.ko (0,8,2,0x170001,1; 46 volcados);
    por omisión NO se contesta (con la respuesta el arranque en frío recorta las órdenes libObj→av-cam 0x30001: 44→0–14)."""
    src = (HARNESS / "shim/sonyshim.c").read_text()
    assert 'strcmp(e, "real") ? "0,8,2,170001,1" : e' in src
    assert 'getenv("NOBOOTINFO")' not in src and 'upmon_env' not in src


def test_t95_reqrsrc_contada_por_tipo() -> None:
    """E2E-3 (G75 T95): con TRACEFN2=81b0ec el shim cuenta ReqRsrc por tipo y solo imprime los tipos 20-23 (pin de captura) y la 1.ª de cada tipo."""
    src = (HARNESS / "shim/sonyshim.c").read_text()
    assert "trc_base + 0x81b0ec" in src and "t >= 20 && t <= 23" in src


# ------------------------------------------------------------------------------------------- G22-E: batería, carga y USB
def test_configurador_guarda_la_seccion_camara(tmp_path: Path) -> None:
    """G22-E: la sección `camara` (batería 0-100, usb, hdmi) tiene valores por defecto, se valida y persiste."""
    sys.path.insert(0, str(HARNESS))
    import emu_config as E

    assert E.valida_config({})["camara"] == {"bateria": 100, "usb": False, "hdmi": False}
    assert E.valida_config({"camara": {"bateria": 7, "usb": True}})["camara"] == {"bateria": 7, "usb": True, "hdmi": False}
    assert E.valida_config({"camara": {"bateria": 0}})["camara"]["bateria"] == 0
    for malo in ({"camara": {"bateria": 101}}, {"camara": {"bateria": -1}}, {"camara": {"bateria": "50"}},
                 {"camara": {"bateria": True}}, {"camara": {"bateria": 5.5}}):
        with pytest.raises(ValueError, match="camara.bateria"):
            E.valida_config(malo)
    ruta = tmp_path / "c/config.json"
    E.guarda_config({"camara": {"bateria": 5, "usb": True, "hdmi": True}}, ruta)
    assert E.carga_config(ruta)["camara"] == {"bateria": 5, "usb": True, "hdmi": True}


def test_estado_camara_modelo_usb_implica_carga() -> None:
    """G22-E: modelo puro del anfitrión; el jack USB implica carga y cada estado se traduce a las órdenes del shim."""
    sys.path.insert(0, str(HARNESS))
    import estado_camara as C

    e = C.Estado()
    assert (e.bateria, e.usb, e.hdmi, e.cargando) == (100, False, False, False)
    assert e.ordenes() == [b"B 100\n", b"U 0\n"]
    cargando = e.con(usb=True)
    assert cargando.cargando and not e.cargando and cargando.ordenes()[1] == b"U 1\n"  # no muta el original
    assert e.con(bateria=5).a_dict() == {"bateria": 5, "usb": False, "hdmi": False, "cargando": False}
    for malo in (-1, 101, True, "50", 1.5):
        with pytest.raises(ValueError, match="camara.bateria"):
            C.pct(malo)
    assert C.desde_config({"camara": {"bateria": 9, "usb": True}}) == C.Estado(bateria=9, usb=True)  # desde el config normalizado
    assert C.a_config(C.Estado(bateria=3, hdmi=True)) == {"bateria": 3, "usb": False, "hdmi": True}


class _H:  # manejador HTTP mínimo: guarda lo que el módulo responde
    def __init__(self) -> None:
        self.codigo, self.cuerpo, self.tipo = 0, b"", ""

    def send_response(self, c: int) -> None:
        self.codigo = c

    def send_header(self, k: str, v: str) -> None:
        self.tipo = v if k == "Content-Type" else self.tipo

    def end_headers(self) -> None:
        pass

    def send_error(self, c: int) -> None:
        self.codigo = c

    @property
    def wfile(self):  # imita a BaseHTTPRequestHandler
        return self

    def write(self, d: bytes) -> None:
        self.cuerpo += d


def test_camara_web_puntos_y_pagina(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """G22-E: GET /camara/estado, POST /camara/{bateria,usb,hdmi} → orden LIVE al invitado y sección `camara` del config."""
    import json
    from types import SimpleNamespace

    sys.path.insert(0, str(HARNESS))
    import camara_web as W
    import emu_config as E

    monkeypatch.setattr(W, "CONFIG_RUTA", tmp_path / "config.json")
    sys.path.insert(0, str(HARNESS))
    import live
    monkeypatch.setitem(live.CONFIG, "ruta", "")  # sin --config: se usa CONFIG_RUTA (el del configurador)
    enviado: list[bytes] = []
    vm = SimpleNamespace(envia=enviado.append, sock=None, dir=tmp_path / "perfil")
    (tmp_path / "perfil").mkdir()
    (vm.dir / "shim.log").write_text("[shim] JACK USB estado=1 (LIVE, driver de entrada 0x7a0020)\n")

    def punto(metodo: str, ruta: str, cuerpo: bytes = b"") -> _H:
        h = _H()
        assert W.maneja(h, metodo, ruta, cuerpo, vm) is True
        return h

    h = punto("GET", "/camara/")
    assert h.codigo == 200 and "cam_usb" in h.cuerpo.decode() and h.tipo.startswith("text/html")
    h = punto("GET", "/camara/estado")
    j = json.loads(h.cuerpo)
    assert j["modelo"] == {"bateria": 100, "usb": False, "hdmi": False, "cargando": False}
    assert j["invitado"]["conectado"] is False and j["invitado"]["shim"] == ["[shim] JACK USB estado=1 (LIVE, driver de entrada 0x7a0020)"]
    assert punto("POST", "/camara/bateria", b'{"pct": 5}').codigo == 200 and enviado == [b"B 5\n"]
    h = punto("POST", "/camara/usb", b'{"on": true}')
    assert enviado[-1] == b"U 1\n" and json.loads(h.cuerpo)["modelo"]["cargando"] is True
    assert punto("POST", "/camara/usb", b'{"on": false}').codigo == 200 and enviado[-1] == b"U 0\n"
    h = punto("POST", "/camara/hdmi", b'{"on": true}')
    assert len(enviado) == 3 and json.loads(h.cuerpo)["modelo"]["hdmi"] is True and "NO_VERIFICADO" in json.loads(h.cuerpo)["nota"]
    assert E.carga_config(tmp_path / "config.json")["camara"] == {"bateria": 5, "usb": False, "hdmi": True}  # persistido
    assert punto("POST", "/camara/bateria", b'{"pct": 101}').codigo == 400 and len(enviado) == 3  # nada se envía si no vale
    assert json.loads(punto("POST", "/camara/bateria", b'{"pct": 101}').cuerpo)["error"]
    assert W.maneja(_H(), "GET", "/isp/estado", b"", vm) is False  # no se queda con rutas ajenas


def test_shim_comandos_live_de_bateria_y_jack_usb() -> None:
    """G22-E: el protocolo LIVE del shim tiene «U <0|1>» (jack USB con la misma construcción que KEYINIT) y «B <0..100>»."""
    src = (HARNESS / "shim/sonyshim.c").read_text()
    assert "#define CLAVE_JACK_USB 0x7000001u" in src and "#define IDX_JACK_USB   0x177u" in src  # §5.18w, sin índices inventados
    assert "entrada_estado(km[0], km[2], km[4]);" in src  # KEYINIT usa el mismo constructor
    assert "entrada_estado(CLAVE_JACK_USB, st ? 1u : 0u, IDX_JACK_USB);" in src
    assert "((unsigned *)m)[3] = bateria_pct();" in src  # CAMGREMU: batería del modelo, 100 % por omisión
    assert "cam_bateria = (int)bv;" in src and "bv = bv * 10 + (unsigned)(*p - '0')" in src  # «B» en decimal (100 = cien) y sin strtol
    assert 'atoi(getenv("RTMAP"))' not in src  # atoi pasa por __isoc23_strtol, que la glibc 2.11 del invitado no tiene (EXIT=127 medido)


def test_live_engancha_camara_web_en_get_y_post() -> None:
    """G22-E: solo dos líneas backend en live.py (do_GET y do_POST), junto a los otros módulos de página."""
    src = (HARNESS / "live.py").read_text()
    assert src.count('camara_web.maneja(self, "GET"') == 1 and src.count('camara_web.maneja(self, "POST"') == 1
    assert "import camara_web" in src
def test_al_restaurar_vm_no_espera_al_puente(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """G22-ARR2: la LIRO VM arranca en un hilo, así que `Vm.__init__` vuelve (QEMU ya restaurando y el lector puede conectar) sin
    esperar sus ≈3 s. Antes, al restaurar, ese arranque era el 70 % del tiempo hasta el primer fotograma."""
    import queue
    import threading
    import time
    from types import SimpleNamespace

    live, _ = _live()
    work = tmp_path / "work"
    (work / "live/optA").mkdir(parents=True)

    entro = threading.Event()

    class PuenteLento:  # lo que tarda la LIRO VM, sin unicorn
        def __init__(self, enviar, registro, ae, avcam) -> None:
            time.sleep(1.0)
            self.vm = SimpleNamespace(bk={})
            entro.set()

        def desde_invitado(self, linea: str) -> None:  # los usa `avq_hilo` tras arrancar
            pass

        def cabecera_desde_invitado(self, linea: str) -> None:
            pass

    mod = SimpleNamespace(Puente=PuenteLento, colas_avcam=lambda _r: [0x30001], A=SimpleNamespace(Emisor=lambda _x: None))
    monkeypatch.setitem(sys.modules, "puente", mod)
    monkeypatch.setattr(live.run, "qemu_cmd", lambda *a, **k: ["qemu-falso"])  # no se arranca QEMU
    monkeypatch.setattr(live.subprocess, "Popen", lambda *a, **k: SimpleNamespace(poll=lambda: None, terminate=lambda: None, wait=lambda: None))

    d = work / "live/optA"  # estado y initrd presentes y huella que casa: es una restauración
    shimenv = live.construye_shimenv(True) + " AVQ=30001"
    for f in ("estado.zst", "initrd.gz"):
        (d / f).write_bytes(b"x")
    (d / "huella.txt").write_text(live.huella(work, "", shimenv, ""))

    t = time.monotonic()
    vm = live.Vm(work, "", "optA", None, True, True, False, "")
    dt = time.monotonic() - t
    assert vm.restaurado and vm.puente is None and dt < 0.5  # no bloquea: el Puente sigue arrancando
    assert not entro.is_set()
    assert vm.puente_listo.wait(5) and vm.puente is not None and entro.is_set()  # y queda listo para /avmem y los AVQ
    assert vm.avq_cola is not None and isinstance(vm.avq_cola, queue.Queue)


def test_lo_que_el_invitado_manda_antes_del_puente_se_entrega_despues_y_en_orden(tmp_path: Path) -> None:
    """G22-ARR2: al restaurar, el invitado puede mandar AVH/AVQ mientras la LIRO VM aún arranca; antes ese AVH se perdía
    (`if self.puente:` era falso). Ahora se encola y se entrega en orden cuando el Puente está listo."""
    import queue
    import threading
    import time
    from types import SimpleNamespace

    live, _ = _live()
    visto: list[tuple[str, str]] = []

    class PuenteFalso:
        def __init__(self, *_a) -> None:
            self.vm = SimpleNamespace(bk={})
            time.sleep(0.4)

        def cabecera_desde_invitado(self, linea: str) -> None:
            visto.append(("AVH", linea))

        def desde_invitado(self, linea: str) -> None:
            visto.append(("AVQ", linea))

    mod = SimpleNamespace(Puente=PuenteFalso, A=SimpleNamespace(Emisor=lambda _x: None))
    v = live.Vm.__new__(live.Vm)
    v.envia, v.dir, v.nvram, v.avcam_ruta = (lambda _d: None), tmp_path, {}, None
    v.puente, v.puente_error, v.puente_listo, v.avq_cola = None, None, threading.Event(), queue.Queue()
    threading.Thread(target=v.arranca_puente, args=(mod, False), daemon=True).start()
    assert not v.puente_listo.is_set() and v.puente is None  # aún arrancando: no bloquea al llamante
    for m in (("AVH", "0 0 0 0"), ("AVQ", "56000f 8 cab cuerpo"), ("AVQ", "30001 4 cab cuerpo")):
        v.avq_cola.put(m)
    assert v.puente_listo.wait(5)
    for _ in range(60):
        if len(visto) == 3:
            break
        time.sleep(0.05)
    assert visto == [("AVH", "0 0 0 0"), ("AVQ", "56000f 8 cab cuerpo"), ("AVQ", "30001 4 cab cuerpo")]


def test_puente_que_no_arranca_deja_el_error_para_relanzarlo_en_frio(tmp_path: Path) -> None:
    """G22-ARR2: si la LIRO VM no arranca, en frío el error se relanza en `__init__` (como antes) y al restaurar queda anotado
    (`puente_error`) en vez de perderse en un hilo."""
    import queue
    import threading
    from types import SimpleNamespace

    live, _ = _live()

    class PuenteRoto:
        def __init__(self, *_a) -> None:
            raise RuntimeError("sin unicorn")

    v = live.Vm.__new__(live.Vm)
    v.envia, v.dir, v.nvram, v.avcam_ruta = (lambda _d: None), tmp_path, {}, None
    v.puente, v.puente_error, v.puente_listo, v.avq_cola = None, None, threading.Event(), queue.Queue()
    v.arranca_puente(SimpleNamespace(Puente=PuenteRoto, A=SimpleNamespace(Emisor=lambda _x: None)), False)  # en el hilo actual
    assert v.puente is None and v.puente_error is not None and isinstance(v.puente_error, RuntimeError) and v.puente_listo.is_set()


def test_configuracion_se_cachea_por_mtime(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """G22-ARR2: `/config` (una vez por carga de página) validaba el JSON en cada petición (≈15 ms, `valida_config` analiza `live.py`);
    se cachea por mtime y tamaño, así que el configurador puede cambiarla y la página siguiente la ve."""
    import json

    live, _ = _live()
    from emu_config import CONFIG_DEFECTO

    f = tmp_path / "config.json"
    f.write_text(json.dumps(CONFIG_DEFECTO))
    monkeypatch.setitem(live.CONFIG, "ruta", str(f))
    monkeypatch.setitem(live.CONFIG, "lanzador", "")
    live._CFG.clear()
    primera = live.configuracion()
    segunda = live.configuracion()
    assert primera == segunda and primera["mapa"]["KeyM"] == "menu" and primera["sensor"] == CONFIG_DEFECTO["sensor"]
    assert len(live._CFG) == 1  # una sola validación para las dos peticiones
    otro = {**CONFIG_DEFECTO, "sensor": {"fuente": "video", "ruta": "/tmp/x.png"}}
    f.write_text(json.dumps(otro))
    assert live.configuracion()["sensor"]["fuente"] == "video"  # mtime nuevo: se relee


def test_arranca_puente_con_la_vm_real_entrega_el_primer_mensaje(tmp_path: Path) -> None:
    """G22-ARR2, cadena completa: `Vm.arranca_puente` en un hilo con el `puente` real (LIRO VM con av-cam.bin) deja el Puente
    listo y `avq_hilo` entrega en orden lo que el invitado mandó antes, recibiendo la respuesta real de av-cam (petición capturada
    en el arnés el 13-11-2026). Sin QEMU."""
    import queue
    import sys as _sys
    import threading
    import time

    live, _ = _live()
    _sys.path.insert(0, str(ROOT / "scripts/gui/avcam"))
    puente = pytest.importorskip("puente")
    if not puente.L.AVCAM.exists() or not puente.L.LIRO_KO.exists():
        pytest.skip("faltan av-cam.bin o liro.ko (no versionados)")
    salida: list[bytes] = []
    v = live.Vm.__new__(live.Vm)
    v.envia, v.dir, v.nvram, v.avcam_ruta = salida.append, tmp_path, {}, None
    v.puente, v.puente_error, v.puente_listo, v.avq_cola = None, None, threading.Event(), queue.Queue()
    threading.Thread(target=v.arranca_puente, args=(puente, False), daemon=True).start()
    assert v.puente_listo.wait(90) and v.puente is not None and v.puente_error is None
    v.avq_cola.put(("AVQ", ("5700f9 28 000000000000000020015500 "  # petición dataflow capturada en el arnés
                            "20015500a0a0a0a0010028001400000028000000001000001400020000000000020000000000000000000000")))
    t0 = time.time()
    while not any(x.startswith(b"Q ") for x in salida) and time.time() - t0 < 5:
        time.sleep(0.05)
    v.puente.cierra()
    qs = [x for x in salida if x.startswith(b"Q ")]
    _, cola, cab, cuerpo = qs[0].decode().split()
    assert int(cola, 16) == 0x550120 and cab.endswith("f9005700")  # la cola de respuesta viaja en la petición (+0)
    assert cuerpo[8:16] == "a0a0a0a0" and cuerpo[40:48] == "00100080"  # dataflow: cate 0x1000, msg 0 ^ 0x8000


def test_sin_avcam_el_cierre_no_espera_al_puente(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """G22-ARR2: el cierre espera a que el Puente esté listo antes de parar su hilo, pero sin LIRO VM (`--no-avcam`) no hay nada
    que esperar: el evento nace puesto y `POST /salir` no se queda 60 s."""
    import time
    from types import SimpleNamespace

    live, _ = _live()
    work = tmp_path / "work"
    d = work / "live/optA"
    d.mkdir(parents=True)
    monkeypatch.setattr(live.run, "qemu_cmd", lambda *a, **k: ["qemu-falso"])
    monkeypatch.setattr(live.subprocess, "Popen", lambda *a, **k: SimpleNamespace(poll=lambda: None, terminate=lambda: None, wait=lambda: None))
    shimenv = live.construye_shimenv(True)
    for f in ("estado.zst", "initrd.gz"):
        (d / f).write_bytes(b"x")
    (d / "huella.txt").write_text(live.huella(work, "", shimenv, ""))
    t = time.monotonic()
    vm = live.Vm(work, "", "optA", None, False, True, False, "")
    assert vm.puente is None and vm.avq_cola is None
    assert vm.puente_listo.is_set() and vm.puente_listo.wait(5) and time.monotonic() - t < 0.5


def test_botones_conocidos_se_cachea_y_se_rehace_si_cambia_el_fichero(tmp_path: Path) -> None:
    """G22-ARR3: el ast.parse de live.py no se repite en cada petición, pero un fichero nuevo se vuelve a leer."""
    sys.path.insert(0, str(HARNESS))
    import emu_config as E

    f = tmp_path / "live.py"
    f.write_text("TECLAS = {'uno': (1, 2)}\n")
    assert E.botones_conocidos(f) == ["uno"]
    f.write_text("TECLAS = {'uno': (1, 2), 'dos': (3, 4)}\n")
    assert E.botones_conocidos(f) == ["uno", "dos"]
    assert E.botones_conocidos(HARNESS / "live.py")[:2] == ["arriba", "abajo"]


def test_destkeyv_parchea_los_tres_sitios_medidos_y_comprueba_los_bytes() -> None:
    """G22-TECLA: `DESTKEYV=1` cambia el destino de los tres eventos de la tecla Reproducción (`04 22` → `0c 22`).

    Medido: con `DESTKEY=1` (el `movs` de `libObj+0x111972`) el destino siguió saliendo `4`; el llamante real de
    `InputService::createEvent` que señala `TRACE 1106b8` (`lr=libObj+0x113080`) es el de `libObj+0x11307c`, cuyo `movs`
    está en `libObj+0x113076`, y las dos copias sintéticas salen de los literales del filtro de la vista. El interruptor
    tiene que comprobar los bytes antes de escribir y ser idempotente (viewUnified2 entra por dlopen después de libObj).
    """
    src = (HARNESS / "shim/sonyshim.c").read_text()
    assert 'getenv("DESTKEYV")' in src and "*p != 0x2204" in src and "*p = 0x220c" in src
    for off in ("0x113076", "0x18201c", "0x182042"):
        assert off in src, f"DESTKEYV debe parchear {off}"
    assert 'dest4_a_c(libbase_de("libObj.so"), 0x113076, "libObj")' in src
    # se llama en los dos ganchos: libObj (la tecla) y viewUnified2 (las copias del filtro)
    assert src.count("destkeyv();") == 2


def test_oyd_pone_un_udf_repetible_en_10e914_y_emula_la_carga() -> None:
    """G22-OYENTE: `OYD=1` instrumenta el reparto multicast sin tocar la instrucción siguiente.

    La trampa va en `libObj+0x10e914` (`68 03` = `ldr r3,[r0]`, dentro del bucle del reparto de `UtilityManager`), y se
    EMULA en el manejador (`c->arm_r3 = vt; c->arm_pc = pc + 2`) para que sea repetible: `TRACEREP` parchearía `0x10e916`,
    que también ejecutan otros hilos. Tiene que comprobar los bytes antes de escribir e imprimir «biblioteca+desplazamiento»
    del oyente, su vtable, la ranura `+8` y el nombre RTTI (es lo que identifica a los 8 oyentes medidos).
    """
    src = (HARNESS / "shim/sonyshim.c").read_text()
    assert 'getenv("OYD")' in src
    assert '"libObj.so"), 0x10e914' not in src  # la base se busca en la propia función, no en el gancho
    assert "0x10e914" in src and "*p != 0x6803" in src and "*p = 0xde00" in src
    assert "oyd_hit(c)" in src and "oyd_arm();" in src
    # emulación de `ldr r3,[r0]`: se escribe la vtable en r3 y se salta la instrucción
    bloque = src[src.index("static void oyd_hit") : src.index("static void oyd_arm")]
    assert "c->arm_r3 = vt; c->arm_pc = pc + 2" in bloque
    assert "dladdr" in bloque and "strncpy(rt, nm" in bloque  # nombre RTTI del oyente
    assert "oyentes=%u" in bloque and "arm_r5 + 0x14" in bloque  # cuenta del mapa en this+0x28


def test_autoprueba_cuenta_las_filas_que_cambian_entre_dos_fotogramas(tmp_path: Path) -> None:
    """G22-PLAYVIEW se mide en la autoprueba con `_distintas`: 0 filas = la tecla no hizo nada; cientos = la vista cambió.

    Se prueba con PNG reales de 4x3 para no depender de QEMU: idénticos → 0; una sola fila distinta → 1.
    """
    sys.path.insert(0, str(HARNESS))
    import autoprueba
    from PIL import Image

    a, b, c = tmp_path / "a.png", tmp_path / "b.png", tmp_path / "c.png"
    Image.new("RGBA", (4, 3), (10, 20, 30, 255)).save(a)
    Image.new("RGBA", (4, 3), (10, 20, 30, 255)).save(b)
    im = Image.new("RGBA", (4, 3), (10, 20, 30, 255))
    im.putpixel((0, 1), (200, 0, 0, 255))
    im.save(c)
    assert autoprueba._distintas(a, b) == 0
    assert autoprueba._distintas(a, c) == 1
    assert autoprueba._distintas(a, tmp_path / "no-existe.png") == 0  # sin fichero no revienta: cuenta 0


@pytest.mark.parametrize(("estado_nuevo", "http", "rc", "ok"), [
    (b"nuevo", 200, 0, True),
    (None, 200, 0, False),
    (b"", 200, 0, False),
    (b"nuevo", 200, 245, False),
    (b"nuevo", 500, 0, False),
])
def test_autoprueba_exige_un_cierre_limpio_y_un_snapshot_nuevo(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, estado_nuevo: bytes | None, http: int, rc: int, ok: bool,
) -> None:
    from unittest.mock import MagicMock

    sys.path.insert(0, str(HARNESS))
    import autoprueba

    estado = tmp_path / "estado.zst"
    estado.write_bytes(b"anterior")

    def salir(url: str, **kwargs) -> tuple[int, bytes]:
        assert url.endswith("/salir")
        if estado_nuevo is not None:
            temporal = estado.with_suffix(".tmp")
            temporal.write_bytes(estado_nuevo)
            temporal.replace(estado)
        return http, b""

    proceso = MagicMock()
    proceso.wait.return_value = rc
    conexion = MagicMock()
    conexion.__enter__.return_value.connect_ex.return_value = 1
    monkeypatch.setattr(autoprueba, "_post", salir)
    monkeypatch.setattr(autoprueba.socket, "socket", lambda: conexion)

    assert autoprueba._cierra_sesion("http://127.0.0.1:8695", proceso, estado, 8695)[0] is ok
