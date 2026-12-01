"""EMU-WBI-100 tema 48 — ¿en qué punto del arranque de av-cam se selló cada WBI?

Acompaña a `reports/emu-wbi-100/tema-48-punto-sellado.md`. Sin cámara y sin QEMU:

1. **Dónde vive «Liro Start»** (`av-cam.bin`, estático): las 113 tareas μITRON de av-cam son filas de
   0x9C B encadenadas por su propio puntero (+0x3C) desde 0x43FD144C; la tarea **id 0x41** —entrada
   0x43787F79, prioridad 7, pila 0x1000— es la **fila 55 = 0x43FD35D0**. El «0x43FD361C» que el tema 43
   citaba como «fila de tarea» es el **campo +0x4C** de esa fila, no una fila aparte.
2. **Cada tarea μITRON es un kthread** `liro-kliro_<id>`: su pila de kernel guarda un puntero a su propia
   fila, así que el mapa comm↔fila es una biyección medida, no una heurística (113 ↔ 113).
3. **Las dos WBI sellan el mismo punto** (el test compara los dos PC): en las dos, las 113 tareas están
   en estado `D`, PC del kernel `__schedule+0x370`, cadena `__schedule+0x370 ← schedule+0x98 ←
   tsk_thread_helper+0x90 ← dfl_tsk_entry+0x60`, y el contexto guardado en su fila es PC
   `tsk_thread_helper+0x0` / LR `tsk_thread_helper+0x28`, con los mismos id, entrada y prioridad. Ni en
   las pilas de 8 KiB ni en el respaldo `cp_backup` hay una sola palabra que apunte a «Liro Start»
   (0x43787F78), a la emisora de `LC start.` (0x437C1468) ni a su única llamante (0x437881BE).
"""

from __future__ import annotations

import io
import struct
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RAIZ / "scripts"), str(RAIZ / "scripts" / "wbi")]

AVCAM = RAIZ / "analysis/rea-independent/input/av-cam.bin"
LIRO = RAIZ / "analysis/camera-extract/usr/kmod/liro.ko"
WBI_411 = RAIZ / "analysis/camera-dumps/20261128-411-wbi1"
WBI_420 = RAIZ / "build/wbi_propio/cfw-420-sellada-pc-a5/package-4.20/firmware_packed.dat"

BASE = 0x43541000             # VA de av-cam.bin (ORIL) en el carril LIRO
TABLA, FILA, N_FILAS = 0x43FD144C, 0x9C, 113      # tabla de tareas μITRON de av-cam
F_ESTADO, F_ID, F_PRIO, F_PROPIA = 0x00, 0x18, 0x1C, 0x3C
F_ENTRADA, F_PILA, F_CTX, F_LR = 0x4C, 0x54, 0x68, 0x88
ID_LIRO_START = 0x41
FILA_LIRO_START = TABLA + 55 * FILA              # 0x43FD35D0
CAMPO_ENTRADA_43 = FILA_LIRO_START + F_ENTRADA   # 0x43FD361C, el «0x43FD361C» del tema 43

LIRO_START = 0x43787F78        # cuerpo de la tarea «Liro Start» (temas 42/43)
EMISOR_LC = 0x437C1468         # imprime «LC start. » (temas 33/42/43)
LLAMANTE_LC = 0x437881BE       # única `bl` a EMISOR_LC, dentro de LIRO_START
FIN_CODIGO = 0x43F430D9        # cp_backup empieza aquí: respalda .data/.bss, no el código

NUCLEO_LIRO = 0x3F416000       # core de liro.ko en la zona de módulos (tema 43)
TSK_HELPER, DFL_ENTRY = "tsk_thread_helper", "dfl_tsk_entry"
PC_PARADO, LR_PARADO = 0x3F4183D0, 0x3F4183F8    # tsk_thread_helper+0x0 / +0x28
CADENA_KERNEL = ("__schedule+0x370", "schedule+0x98", f"{TSK_HELPER}+0x90", f"{DFL_ENTRY}+0x60")
SCHEDULE_PC = 0x40287CD8       # __schedule+0x370 (kallsyms de la cámara 3.21)
ESTADO_D = 2


def _faltan(*rutas: Path) -> None:
    for r in rutas:
        if not r.exists():
            pytest.skip(f"falta {r.relative_to(RAIZ)}")


def _avcam() -> bytes:
    _faltan(AVCAM)
    return AVCAM.read_bytes()


def _tabla(datos: bytes) -> list[tuple[int, int, int, int]]:
    """(va de la fila, id, prioridad, entrada) de cada fila, encadenada por su puntero propio (+0x3C)."""
    out = []
    for i in range(2 * N_FILAS):
        va = TABLA + i * FILA
        o = va - BASE
        if o + FILA > len(datos):
            break
        if struct.unpack_from("<I", datos, o + F_PROPIA)[0] != va + F_PROPIA:
            break                                  # la tabla termina donde deja de apuntarse a sí misma
        out.append((va, struct.unpack_from("<I", datos, o + F_ID)[0],
                    struct.unpack_from("<I", datos, o + F_PRIO)[0],
                    struct.unpack_from("<I", datos, o + F_ENTRADA)[0]))
    return out


# ---------------------------------------------------------------- 1. la tabla de tareas
def test_liro_start_es_la_tarea_0x41_en_la_fila_0x43fd35d0():
    filas = _tabla(_avcam())
    assert len(filas) == N_FILAS
    ids = [f[1] for f in filas]
    assert len(set(ids)) == N_FILAS and (min(ids), max(ids)) == (1, 0x7F)   # 1…127, no contiguos
    va, tid, prio, entrada = next(f for f in filas if f[1] == ID_LIRO_START)
    assert (va, tid, prio, entrada) == (FILA_LIRO_START, ID_LIRO_START, 7, LIRO_START + 1)
    assert struct.unpack_from("<I", _avcam(), FILA_LIRO_START - BASE + F_PILA)[0] == 0x1000
    # nadie referencia el campo entrada como si fuera una fila (la tabla se recorre por sesgo),
    # la misma comprobación que el tema 43 y por eso 0x43FD361C no es una fila
    assert _avcam().count(struct.pack("<I", CAMPO_ENTRADA_43)) == 0
    # y todas las entradas caen en el código de av-cam
    assert all(BASE <= f[3] < FIN_CODIGO for f in filas)


def test_liro_ko_nombra_el_sitio_donde_se_paran_las_tareas():
    _faltan(LIRO)
    from elftools.elf.elffile import ELFFile

    e = ELFFile(io.BytesIO(LIRO.read_bytes()))
    syms = sorted((s["st_value"], s.name) for s in e.get_section_by_name(".symtab").iter_symbols()
                  if s["st_info"]["type"] == "STT_FUNC" and s["st_value"])

    def nombre(va: int) -> str:
        base, n = max(x for x in syms if x[0] <= va - NUCLEO_LIRO)
        return f"{n}+{va - NUCLEO_LIRO - base:#x}"

    assert (nombre(PC_PARADO), nombre(LR_PARADO)) == (f"{TSK_HELPER}+0x0", f"{TSK_HELPER}+0x28")
    assert [nombre(NUCLEO_LIRO + o) for o in (0x2460, 0xBAC)] == [CADENA_KERNEL[2], CADENA_KERNEL[3]]


# ---------------------------------------------------------------- 2. las dos WBI
@pytest.fixture(scope="module")
def dos_wbi(tmp_path_factory):
    """Por WBI: filas de tarea (de cp_backup), estado de los kthreads y sus pilas de 8 KiB.

    La extracción del `.dat` y los volúmenes va a `tmp_path_factory` y se borra en cuanto la
    instantánea está en memoria: en `/tmp` (tmpfs compartido) no caben dos árboles extraídos.
    """
    _faltan(AVCAM, WBI_411, WBI_420)
    import shutil

    import audita_wbi as A  # type: ignore[import-not-found]
    import diff_ram as D  # type: ignore[import-not-found]
    from hilos_wbi import THREAD_SIZE  # type: ignore[import-not-found]
    from snapram import Ram  # type: ignore[import-not-found]

    tmp = tmp_path_factory.mktemp("t48")
    out = []
    for spec, nombre in ((WBI_420, "420"), (WBI_411, "411")):
        sub = tmp / f"extraido-{nombre}"
        sub.mkdir()
        datos, _ = D.carga(spec, sub)
        ruta = tmp / f"{nombre}.wbi"
        ruta.write_bytes(datos)
        del datos
        shutil.rmtree(sub, ignore_errors=True)
        r = Ram(ruta)
        ruta.unlink()
        _base, mm = next(r.tasks(b"im.elf"))
        resp = A.liro(r, A.ZonaModulos(r, r.u(mm + A.MM_PGD)))   # ft_backup / cp_backup de av-cam
        hilos = {}
        for t, comm, _mm in A.tareas(r):
            if comm.startswith("liro-kliro_"):
                st = r.u(t + 8)
                hilos[comm] = (r.u(t), struct.unpack("<10I", r.read(st + 0x1C, 40))[9], r.read(st, THREAD_SIZE))
        destino = resp["cp_backup"]["destino"]
        out.append({"hilos": hilos, "resp": resp, "cp": resp["cp_backup"]["_datos"],
                    "cp_lo": int(destino.split("-")[0], 16), "cp_hi": int(destino.split("-")[1], 16)})
    return out


def _filas_wbi(img: dict) -> dict[int, bytes]:
    cp, lo = img["cp"], img["cp_lo"]
    assert lo == FIN_CODIGO                     # el respaldo no guarda el código de av-cam
    return {i: cp[TABLA + i * FILA - lo:TABLA + (i + 1) * FILA - lo] for i in range(N_FILAS)}


def test_las_dos_wbi_sellan_el_mismo_punto_de_av_cam(dos_wbi):
    a, b = dos_wbi
    assert sorted(a["hilos"]) == sorted(b["hilos"]) and len(a["hilos"]) == N_FILAS
    fa, fb = _filas_wbi(a), _filas_wbi(b)
    for i in range(N_FILAS):
        x, y = fa[i], fb[i]
        for off in (F_ESTADO, F_ID, F_PRIO, F_ENTRADA, F_ENTRADA + 4, F_PILA):
            assert x[off:off + 4] == y[off:off + 4], f"fila {i} +{off:#x}"
        for off, esperado in ((F_CTX, PC_PARADO), (F_LR, LR_PARADO)):
            assert struct.unpack_from("<I", x, off)[0] == esperado, f"fila {i} +{off:#x} 4.20"
            assert struct.unpack_from("<I", y, off)[0] == esperado, f"fila {i} +{off:#x} 4.11"
        # ningún campo de la fila (salvo la entrada) apunta al código de av-cam: ahí no hay PC av-cam
        for off in range(0, FILA, 4):
            if off in (F_ENTRADA, F_ENTRADA + 4, F_ENTRADA + 8):
                continue
            for f in (x, y):
                v = struct.unpack_from("<I", f, off)[0]
                assert not BASE <= v < FIN_CODIGO, f"fila {i} +{off:#x} = {v:#x}"


def test_las_tareas_estan_paradas_en_liro_ko_en_las_dos(dos_wbi):
    fila_de_id = {f[1]: f[0] for f in _tabla(_avcam())}
    for img in dos_wbi:
        assert len(img["hilos"]) == N_FILAS
        for comm, (estado, pc, pila) in img["hilos"].items():
            fila = fila_de_id[int(comm.rsplit("_", 1)[1])]
            assert estado == ESTADO_D, comm                 # D: espera ininterrumpible
            assert pc == SCHEDULE_PC, comm                  # __schedule+0x370
            palabras = struct.unpack(f"<{len(pila) // 4}I", pila)
            assert palabras.count(fila) >= 1, comm          # la pila apunta a su propia fila
            # ninguna de las tres direcciones de la cadena de `LC start.` está en la pila sellada:
            # el punto μITRON de cada tarea no viaja en la pila de kernel
            for va in (LIRO_START, EMISOR_LC, LLAMANTE_LC):
                assert va not in palabras, f"{comm} {va:#x}"


def test_ni_liro_start_ni_el_emisor_de_lc_aparecen_en_lo_sellado(dos_wbi):
    a, b = dos_wbi
    for img in (a, b):
        for va in (LIRO_START, EMISOR_LC, LLAMANTE_LC):
            assert img["cp"].find(struct.pack("<I", va)) < 0, hex(va)
    # el respaldo del encabezado de av-cam es bit a bit igual en las dos: mismo punto de imagen
    assert a["resp"]["ft_backup"]["sha256"] == b["resp"]["ft_backup"]["sha256"]
    # cp_backup cubre solo datos: su destino empieza donde acaba el código y es el mismo en las dos
    for img in (a, b):
        assert (img["cp_lo"], img["cp_hi"]) == (FIN_CODIGO, 0x4409CE00)
        assert img["cp_lo"] <= TABLA and TABLA + N_FILAS * FILA <= img["cp_hi"]
