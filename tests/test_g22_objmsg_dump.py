"""G22 fila 14 — `IMCMDLOG` no puede leer más allá del `MWF::ObjMsg` (8 B de envoltorio + 0x38 B de cuerpo).

Antes volcaba 24 palabras (96 B) de un objeto de 8 B: hasta 3 páginas más allá del mensaje. Aquí se
prueba `objmsg_dump` (`scripts/gui/harness/shim/objmsgdump.h`) con el envoltorio y el cuerpo pegados al
final de una página cuya siguiente está sin permisos: el volcado acotado no revienta y el viejo sí.

Sin QEMU: dobles de `readable` y `mmap`/`mprotect` en proceso.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
SHIM = RAIZ / "scripts/gui/harness/shim"
SONYSHIM = SHIM / "sonyshim.c"

CONDUCTOR = r"""
#include <stdio.h>
#include <string.h>
#include <sys/mman.h>
#include <unistd.h>

static unsigned legibles;   /* llamadas a readable() */

static int legible(const void *p);
#define readable legible
#include "objmsgdump.h"

/* mismo doble que el shim: la página debe estar mapeada (msync no comprueba PROT_NONE) */
static int legible(const void *p) {
    legibles++;
    return (unsigned long)p > 0x10000 && msync((void *)((unsigned long)p & ~4095UL), 4, MS_ASYNC) == 0;
}

/* volcado VIEJO (HEAD): 24 palabras siempre que readable(msg) — 96 B de un objeto de 8 B */
static void viejo_dump(void *msg, char *t, int n) {
    int o = 0;
    if (legible(msg)) for (int q = 0; q < 24; q++) o += snprintf(t + o, (size_t)(n - o), "%08x ", ((unsigned *)msg)[q]);
    t[o] = 0;
}

int main(int argc, char **argv) {
    long pag = sysconf(_SC_PAGESIZE);
    char *z = mmap(0, 8 * pag, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    char t[600];
    void *msg = 0, *cuerpo = 0, *fuera = 0;
    if (z == MAP_FAILED || argc < 2) return 2;
    fuera = z + 7 * pag;                       /* dentro del mmap pero fuera de las páginas usadas: no mapeada */
    munmap(fuera, pag);
    if (!strcmp(argv[1], "borde4") || !strcmp(argv[1], "viejo-borde4")) munmap(z + 2 * pag, pag);  /* vecina NO mapeada */
    else mprotect(z + 2 * pag, pag, PROT_NONE); /* vecina del envoltorio (msync no mira PROT_NONE: el tope real es «no mapeada») */
    mprotect(z + 4 * pag, pag, PROT_NONE);     /* vecina del cuerpo */
    msg = z + 2 * pag - 8;                     /* envoltorio: últimos 8 B de la página 1 */
    if (!strcmp(argv[1], "borde4") || !strcmp(argv[1], "viejo-borde4")) msg = z + 2 * pag - 4;  /* solo 4 B antes del límite */
    memset(msg, 0, (char *)z + 2 * pag - (char *)msg);   /* nunca escribe en la página protegida */
    if (!strcmp(argv[1], "cuerpo") || !strcmp(argv[1], "cuerpo-ilegible")) {
        cuerpo = z + 4 * pag - OBJMSG_CUERPO_B; /* cuerpo: 0x38 B que acaban justo en el límite */
        memset(cuerpo, 0, OBJMSG_CUERPO_B);
        *(void **)msg = cuerpo;
        ((unsigned *)cuerpo)[1] = 0x3400;       /* categoría en cuerpo+4 (ABI §8.1) */
        ((unsigned *)cuerpo)[2] = 0x200b;       /* id en cuerpo+8 */
    }
    if (!strcmp(argv[1], "cuerpo-ilegible")) *(void **)msg = fuera;
    if (!strcmp(argv[1], "mensaje-ilegible")) msg = fuera;
    if (!strcmp(argv[1], "viejo") || !strcmp(argv[1], "viejo-borde4")) {
        viejo_dump(msg, t, sizeof t); printf("VIEJO\n"); return 0;
    }
    t[0] = 0;
    objmsg_dump(msg, t, sizeof t);
    printf("%u %d %s\n", legibles, (int)strlen(t), t);
    return 0;
}
"""


@pytest.fixture(scope="module")
def conductor(tmp_path_factory) -> Path:
    cc = shutil.which("cc") or shutil.which("clang")
    if not cc:
        pytest.skip("sin compilador C")
    carpeta = tmp_path_factory.mktemp("objmsg-dump")
    fuente = carpeta / "conductor.c"
    fuente.write_text(CONDUCTOR)
    binario = carpeta / "conductor"
    subprocess.run(
        [
            cc,
            "-Wall",
            "-Werror",
            "-Wno-unused-function",
            "-std=gnu99",
            f"-I{SHIM}",
            str(fuente),
            "-o",
            str(binario),
        ],
        check=True,
    )
    return binario


def corre(conductor: Path, escenario: str) -> tuple[int, str]:
    salida = subprocess.run(
        [str(conductor), escenario],
        check=False,
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert salida.returncode == 0, (escenario, salida.returncode, salida.stderr)
    primera = salida.stdout.split(" ", 2)
    return int(primera[0]), primera[2].rstrip("\n")


def test_el_volcado_viejo_lee_fuera_del_objeto_y_revienta(conductor):
    """Reproduce el defecto: 96 B desde un envoltorio de 8 B pegado al borde de la página."""
    salida = subprocess.run(
        [str(conductor), "viejo"],
        check=False,
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert salida.returncode != 0, (
        "el volcado de 24 palabras debe salirse del mensaje (SIGSEGV)"
    )


def test_envoltorio_al_borde_no_lee_mas_alla(conductor):
    legibles, texto = corre(conductor, "envoltorio")
    assert legibles == 2, "se comprueban las dos palabras del envoltorio"
    assert len(texto.split()) == 2, "dos palabras = 8 B de envoltorio"


def test_cuerpo_completo_justo_hasta_el_borde(conductor):
    legibles, texto = corre(conductor, "cuerpo")
    assert legibles == 4, "dos palabras del envoltorio + principio y final del cuerpo"
    palabras = texto.split()
    assert palabras[2] == "|" and palabras[3] == "cuerpo", palabras
    assert len(palabras) == 2 + 3 + 14, (
        "8 B de envoltorio + '| cuerpo <ptr>' + 0x38 B de cuerpo"
    )
    assert palabras[6] == "00003400" and palabras[7] == "0000200b", (
        palabras
    )  # cuerpo+4 / cuerpo+8


def test_cuerpo_no_legible_se_anota_y_no_se_toca(conductor):
    legibles, texto = corre(conductor, "cuerpo-ilegible")
    assert legibles == 3
    assert "no legible" in texto


def test_envoltorio_a_4b_del_borde_no_lee_la_segunda_palabra(conductor):
    """ΔN1: `readable(msg)` no cubre las 8 B; con el mensaje a 4 B del borde se comprueba cada palabra."""
    legibles, texto = corre(conductor, "borde4")
    assert legibles == 2, "mensaje y segunda palabra, comprobadas antes de leer"
    assert texto.split()[0] == "00000000", "solo la primera palabra"
    assert "2a palabra no legible" in texto


def test_el_volcado_viejo_revienta_tambien_a_4b_del_borde(conductor):
    salida = subprocess.run(
        [str(conductor), "viejo-borde4"],
        check=False,
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert salida.returncode != 0, (
        "leer 8 B con 4 B antes del límite debe salirse del mensaje"
    )


def test_mensaje_no_legible_se_anota(conductor):
    legibles, texto = corre(conductor, "mensaje-ilegible")
    assert legibles == 1 and "no mapeado" in texto


def test_el_shim_usa_el_volcado_acotado():
    fuente = SONYSHIM.read_text()
    linea = [
        ln for ln in fuente.splitlines() if "IMCMDLOG" in ln and "objmsg_dump" in ln
    ]
    assert linea, "IMCMDLOG debe volcar con objmsg_dump"
    assert '#include "objmsgdump.h"' in fuente
    bloque_viejo = [ln for ln in fuente.splitlines() if "q < 24" in ln and "msg" in ln]
    assert not bloque_viejo, f"queda el volcado de 24 palabras: {bloque_viejo}"
