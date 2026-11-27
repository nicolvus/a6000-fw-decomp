# La entrada conserva todos los pasos y su orden bajo intercalación real de hilos.
import re
import shutil
import subprocess
from pathlib import Path

import pytest

SHIM = Path(__file__).resolve().parents[1] / "scripts/gui/harness/shim/sonyshim.c"


@pytest.fixture(scope="module")
def driver(tmp_path_factory):
    cc = shutil.which("cc") or shutil.which("clang")
    if not cc:
        pytest.skip("sin compilador C del anfitrión")
    src = SHIM.read_text()
    queue = src[
        src.index("static struct { unsigned q; void *msg;") : src.index(
            "/* Mensajes dataflow"
        )
    ]
    take = re.search(r"static int mbx_take\(.*?\n}", src, re.DOTALL).group()
    call = re.search(r"else \{ (mbx_post_(?:raw|input)\([^;]+); if \(wl_on", src).group(
        1
    )
    call = re.sub(r"\bm\b", "req", call)
    code = (
        r"""#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
#define LOG(...) ((void)0)
#define E_TMOUT (-50)
#define Q 0x7a0020u
static unsigned long hexv(const char *s, const char **e) {
    char *end; unsigned long n = strtoul(s, &end, 16); if (e) *e = end; return n;
}
"""
        + queue
        + take
        + "\nstatic void input(unsigned *req) { "
        + call
        + "; }\n"
        + r"""
static void post(unsigned n, unsigned q) {
    unsigned req[12] = {0x10000015, 0, n, 0, 0x1e5};
    if (q == Q) input(req); else mbx_post_raw(q, req);
}
static int receive(unsigned q) {
    void *out; if (mbx_take(q, 100, &out)) return -1;
    unsigned n = ((unsigned *)out)[2]; free((char *)out - 0x20); return (int)n;
}
static void *burst(void *unused) {
    (void)unused; for (unsigned n = 1; n <= 64; n++) post(n, Q); return 0;
}
int main(int argc, char **argv) {
    (void)argc; (void)tron_base; dynq_add(Q); dynq_add(Q + 1);
    if (!strcmp(argv[1], "fifo")) {
        post(1, Q); post(2, Q); printf("%d ", receive(Q));
        post(3, Q); printf("%d ", receive(Q)); printf("%d\n", receive(Q));
    } else if (!strcmp(argv[1], "burst")) {
        pthread_t producer; pthread_create(&producer, 0, burst, 0);
        usleep(50000);
        for (int i = 0; i < 64; i++) {
            int n = receive(Q); if (n < 0) break; printf("%d ", n);
        }
        pthread_join(producer, 0);
    } else if (!strcmp(argv[1], "raw")) {
        unsigned req[12] = {0};
        for (unsigned n = 1; n <= 17; n++) { req[2] = n; mbx_post_raw(Q + 1, req); }
        for (int i = 0; i < 16; i++) printf("%d ", receive(Q + 1));
    } else if (!strcmp(argv[1], "saturated")) {
        for (unsigned n = 1; n <= 16; n++) post(n, Q + 1);
        pthread_t producer; pthread_create(&producer, 0, burst, 0); usleep(50000);
        for (int i = 0; i < 16; i++) (void)receive(Q + 1);
        for (int i = 0; i < 64; i++) {
            int n = receive(Q); if (n < 0) break; printf("%d ", n);
        }
        pthread_join(producer, 0);
    } else if (!strcmp(argv[1], "mixed")) {
        post(10, Q + 1); post(1, Q); post(2, Q); printf("%d ", receive(Q));
        post(3, Q); printf("%d ", receive(Q + 1));
        printf("%d ", receive(Q)); printf("%d\n", receive(Q));
    }
    return 0;
}
"""
    )
    folder = tmp_path_factory.mktemp("input-fifo")
    cfile, binary = folder / "driver.c", folder / "driver"
    cfile.write_text(code)
    subprocess.run(
        [
            cc,
            "-pthread",
            "-Wall",
            "-Werror",
            "-Wno-unused-function",
            "-Wno-empty-body",
            str(cfile),
            "-o",
            str(binary),
        ],
        check=True,
    )
    return binary


def result(driver, scenario):
    run = subprocess.run(
        [str(driver), scenario], check=True, capture_output=True, text=True, timeout=5
    )
    return [int(n) for n in run.stdout.split()]


def test_un_paso_nuevo_no_adelanta_los_pendientes(driver):
    assert result(driver, "fifo") == [1, 2, 3]


def test_rafaga_de_64_pasos_no_pierde_ni_reordena(driver):
    assert result(driver, "burst") == list(range(1, 65))


def test_productores_internos_no_bloquean_con_buzon_lleno(driver):
    assert result(driver, "raw") == list(range(1, 17))


def test_la_actividad_de_otra_cola_no_reordena_la_entrada(driver):
    assert result(driver, "mixed") == [1, 10, 2, 3]


def test_esperar_capacidad_no_impide_consumir_otras_colas(driver):
    assert result(driver, "saturated") == list(range(1, 65))
