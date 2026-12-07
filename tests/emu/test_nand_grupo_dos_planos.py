"""El reparto de una tirada que **arranca en el plano 1** (parche `184`, ya en la pila).

Lo que costó una tarde de arranque en frío: `nand.ko` no pide páginas sueltas al descompresor, pide
una *tirada* de sectores por `PAGEGROUP`, y la traza del modelo dio el caso exacto (`runs/ldec184b`):

    LDEC n 1 off 0 dlen 65536
      it0 … plane 1 page 0 grp … ginfo.n 2 gblk0 0x56 gblk1 0x56 soff 2 nsec 51

Es decir: arranca en el plano 1, página 0, sector 2; lo siguiente que hay que leer es el plano 0
**página 1** — no la página 0. Con `page + i / planos` (lo que ponía el parche antes) la tirada se
quedaba una página atrás y el bloque de 64 KiB de `dnflasha3` descomprimía 1 251 B en vez de 65 536:
el montaje salía, `av-cam.bin` no (`a6kcopy: cannot open input file`), y el arranque moría en la
etapa 1 (`a6k-loader: FAILED: image stage`).

Dos respaldos independientes de la fórmula `página del grupo = page * planos + plano + i`:

* **bytes**: los 51 sectores del bloque 0 de `nflasha3` están en la NAND en ese orden, y solo con él
  el `ldec` devuelve los 65 536 B de la imagen oficial (`runs/ldec184b`, comprobado contra
  `firmware/extracted/fw321/.../dev/nflasha3`);
* **REA** (`nand.ko`): `mumin_ebm_convert_into_pblkgroup` deja la página lineal del grupo en
  `PAGEGROUP+8`, y `mumin_map_tulist` la parte en `+4 = página % planos` y `+8 = página / planos`.

Este test compila esa función **tal cual** desde el árbol montado con el parche aplicado y fija el
orden. No necesita QEMU ni la NAND: solo `gcc`, `patch` y el árbol de `A6000_COMPLETO`.
"""
from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
PARCHE = RAIZ / "scripts/emu/maquina/184-nand-chip-de-la-camara.patch"
C_MODELO = "qemu/hw/block/cxd90014_nand.c"


def _hunks() -> str:
    """Solo los hunks del modelo NAND (el parche también toca `sony_a6000.c`)."""
    if not PARCHE.is_file():
        pytest.skip(f"no está {PARCHE}")
    trozos, actual = [], None
    for linea in PARCHE.read_text(encoding="utf-8").splitlines(keepends=True):
        if linea.startswith("--- a/"):
            actual = linea[6:].strip()
        if actual == C_MODELO and not linea.startswith("+++ b/"):
            trozos.append(linea if linea.endswith("\n") else linea + "\n")
    assert trozos, f"el parche no toca {C_MODELO}"
    return "".join(trozos)


def _fuente(tmp_path: Path) -> str:
    """El `cxd90014_nand.c` del árbol montado **con el parche 184 aplicado**."""
    completo = os.environ.get("A6000_COMPLETO")
    if not completo:
        pytest.skip("sin A6000_COMPLETO: hace falta el árbol de QEMU montado")
    fuente = Path(completo).expanduser() / "a6000-qemu" / C_MODELO
    if not fuente.is_file():
        pytest.skip(f"no está {fuente}")
    if "static bool pg_de_grupo(" in fuente.read_text(encoding="utf-8"):
        return fuente.read_text(encoding="utf-8")      # el árbol ya trae el parche aplicado
    copia = tmp_path / C_MODELO
    copia.parent.mkdir(parents=True, exist_ok=True)
    copia.write_text(fuente.read_text(encoding="utf-8"), encoding="utf-8")
    (tmp_path / "hunk.diff").write_text(_hunks(), encoding="utf-8")
    subprocess.run(["patch", "-p1", "-s", "--no-backup-if-mismatch", "-i", str(tmp_path / "hunk.diff")],
                   cwd=tmp_path, check=True)
    texto = copia.read_text(encoding="utf-8")
    assert "static bool pg_de_grupo(" in texto, "el parche no trae pg_de_grupo"
    return texto


def _cuerpo(texto: str, firma: str) -> str:
    i = texto.index(firma)
    return texto[i:texto.index("\n}\n", i) + 3]


def _arnes(tmp_path: Path) -> Path:
    texto = _fuente(tmp_path)
    fuente = tmp_path / "grupo.c"
    fuente.write_text(
        "#include <stdbool.h>\n#include <stdint.h>\n#include <stdio.h>\n#include <stdlib.h>\n\n"
        "typedef uint64_t hwaddr;\n"
        "#define PPB 64\n#define NBLK 4096\n"
        "#define MAX(a, b) ((a) > (b) ? (a) : (b))\n\n"
        "static uint32_t sram[64];\n"
        "static uint32_t g32(hwaddr a) { return sram[a / 4]; }\n"
        "static void p32(hwaddr a, uint32_t v) { sram[a / 4] = v; }\n\n"
        + _cuerpo(texto, "static uint32_t blk_fis(") + "\n"
        + _cuerpo(texto, "static uint32_t grp_blk(") + "\n"
        + _cuerpo(texto, "static bool pg_de_grupo(") + "\n"
        """
/* grupo de prueba: PBLKGROUP{g0, GINFO*} -> GINFO{i0, n = planos, pblks = [par, par]} */
#define PBLKGROUP 0x100
static void grupo(uint32_t planos, uint32_t par)
{
    p32(PBLKGROUP + 4, 0x140);
    p32(0x140 + 4, planos);
    p32(0x140 + 8, 0x180);
    p32(0x180, par);
    p32(0x180 + 4, par);
}

int main(int argc, char **argv)
{
    uint32_t planos = strtoul(argv[1], NULL, 0), par = strtoul(argv[2], NULL, 0);
    uint32_t plano = strtoul(argv[3], NULL, 0), pagina = strtoul(argv[4], NULL, 0);
    grupo(planos, par);
    for (uint32_t i = 0; i < 8; i++) {
        uint32_t b, p;
        if (!pg_de_grupo(PBLKGROUP, 0, plano, pagina, i, &b, &p)) {
            printf("%u -1 -1\\n", i);
            continue;
        }
        printf("%u %u %u\\n", i, b, p);
    }
    return 0;
}
""")
    exe = tmp_path / "grupo"
    subprocess.run(["gcc", "-O2", "-o", str(exe), str(fuente)], check=True)
    return exe


def _corre(exe: Path, planos: int, par: int, plano: int, pagina: int) -> list[tuple[int, int]]:
    r = subprocess.run([str(exe), str(planos), str(par), str(plano), str(pagina)],
                       check=True, capture_output=True, text=True)
    return [(int(b), int(p)) for _, b, p in (ln.split() for ln in r.stdout.splitlines())]


def test_la_tirada_que_arranca_en_el_plano_1_sigue_el_orden_del_grupo(tmp_path):
    if not shutil.which("gcc") or not shutil.which("patch"):
        pytest.skip("sin gcc o patch")
    exe = _arnes(tmp_path)
    # plano 1 página 0 (el caso de runs/ldec184b): 0xAD/0, luego 0xAC/1, 0xAD/1, 0xAC/2 …
    assert _corre(exe, 2, 0x56, 1, 0)[:4] == [(0xAD, 0), (0xAC, 1), (0xAD, 1), (0xAC, 2)]
    # plano 0 página 0: los planos se turnan y la página sube cada dos
    assert _corre(exe, 2, 0x56, 0, 0)[:4] == [(0xAC, 0), (0xAD, 0), (0xAC, 1), (0xAD, 1)]
    # página 3 del plano 1: la tirada sigue en el plano 0 página 4
    assert _corre(exe, 2, 0x56, 1, 3)[:2] == [(0xAD, 3), (0xAC, 4)]
    # la tirada se acaba al salir del bloque
    assert _corre(exe, 2, 0x56, 1, 63)[:2] == [(0xAD, 63), (-1, -1)]
    # un grupo de un solo plano (el chip del modelo por defecto): página lineal y bloque fijo
    assert _corre(exe, 1, 0x270, 0, 0)[:4] == [(0x4E0, 0), (0x4E0, 1), (0x4E0, 2), (0x4E0, 3)]


def test_el_ldec_usa_ese_reparto(tmp_path):
    """El `ldec` es justo el camino que fallaba: tiene que pasar por `pg_de_grupo`."""
    ldec = _cuerpo(_fuente(tmp_path), "static uint32_t do_ldec(")
    assert "pg_de_grupo(" in ldec, "do_ldec no reparte la tirada por planos"
