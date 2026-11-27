"""G22 fila 14 — el control del visor no lee palabras crudas, no toma cerrojos, no emite y se apaga con EVFNATIVE=0.

Regresión de los defectos del intento rechazado (e751e8ae) y de la revisión independiente
(`autonomo/evf-revision.ENTREGA.md`: D1 contador de lecturas, D2 estado de la ablación, D3 lectura sin
cerrojo de MWF) sobre el código nuevo (`scripts/gui/harness/shim/evfdiag.h`), con dobles del shim: sin
QEMU y sin cámara.

1. `((unsigned*)msg)[0]`/`[1]` no son categoría/id: con un mensaje con la forma real de la ABI (palabra 0
   = puntero al cuerpo; categoría/id en cuerpo+4/+8) el lector de palabras no acierta y el directo sí;
   con las palabras 0/1 puestas a 0x3400/0x200b (el esquema rechazado) no se acepta nada.
2. No se reenvía ni se copia: no hay ninguna ruta de emisión, no se guardan punteros y tras observar un
   mensaje cuyo cuerpo se desmapea, `evf_informa()` sigue informando sin tocarlo.
3. Ablación: sin EVFNATIVE (=1 exacto) no se lee ni se registra nada; con 1 se lee y se registra.
4. D1: `evf_lecturas` cuenta **cada** cuerpo leído, sea o no la orden.
5. D2: `evf_informa()` dice `diag=on|off` y el valor crudo de EVFNATIVE, así que la ablación se
   distingue de «encendido sin órdenes».
6. D3: la captura **no** llama a `GetCategoryId`/`GetMessageId` (toman el cerrojo del cuerpo): lee
   cuerpo+4 y cuerpo+8 con cargas alineadas y comprobación de legibilidad.
7. El anfitrión no puede apagar el lienzo para «simular» el visor: botón deshabilitado, sin oscurecido,
   sin envío y sin el lienzo muerto `#evf`.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
SHIM = RAIZ / "scripts/gui/harness/shim"
CABECERA = SHIM / "evfdiag.h"
SONYSHIM = SHIM / "sonyshim.c"

CONDUCTOR = r"""
#include <stdio.h>
#include <string.h>
#include <sys/mman.h>
#include <unistd.h>

static unsigned legibles, ns_calls;
static char logtxt[512];

static int legible(const void *p);
char *t_getenv(const char *n);
static const char *entorno;

/* si el diagnóstico pidiera los accesores por símbolo, esto lo delataría (y permite compilar el
 * conductor contra la cabecera anterior, que los usaba, para ver el «antes») */
static void *nextsym(const char *n) { (void)n; ns_calls++; return 0; }

#define readable legible
#define LOG(...) do { snprintf(logtxt, sizeof logtxt, __VA_ARGS__); } while (0)
#include "evfdiag.h"

/* mismo doble que el shim: la página debe estar mapeada (msync no comprueba PROT_NONE) */
static int legible(const void *p) {
    legibles++;
    return (unsigned long)p > 0x10000 && msync((void *)((unsigned long)p & ~4095UL), 4, MS_ASYNC) == 0;
}
char *t_getenv(const char *n) { (void)n; return (char *)entorno; }
int main(int argc, char **argv) {
    void *msg[4] = {0};                    /* envoltorio: palabra 0 = puntero al cuerpo */
    unsigned *cuerpo, cat0 = 0x3400, id0 = 0x200b;
    long pag = sysconf(_SC_PAGESIZE);
    void *zona = mmap(0, 2 * pag, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    const char *esc;
    if (zona == MAP_FAILED || argc < 2) return 2;
    esc = argv[1];
    cuerpo = (unsigned *)zona;
    entorno = strcmp(esc, "sin") ? "1" : 0;
    if (!strcmp(esc, "cero")) entorno = "0";
    if (!strcmp(esc, "vacia")) entorno = "";
    if (!strcmp(esc, "dos")) entorno = "10";
    if (!strcmp(esc, "informa-off")) entorno = 0;
    if (!strcmp(esc, "otra")) { cat0 = 0x3100; id0 = 0x75fa; }   /* EFCS: no es la orden del visor */
    if (!strcmp(esc, "palabras")) {                              /* esquema rechazado: 0/1 = cat/id */
        msg[0] = (void *)0x3400; msg[1] = (void *)0x200b;
    } else {
        cuerpo[1] = cat0; cuerpo[2] = id0;
        msg[0] = zona; msg[1] = (void *)0xdeadbeef;              /* segunda palabra: tabla, no el id */
    }
    evf_observa(msg);
    if (!strcmp(esc, "libre")) {            /* cuerpo fuera: informar no debe tocarlo */
        mprotect(zona, 2 * pag, PROT_NONE);
        evf_informa();
    }
    if (!strncmp(esc, "informa", 7)) evf_informa();
    printf("%u %u %u %u %u|%s\n", legibles, evf_lecturas, evf_ordenes, ns_calls,
           (int)(unsigned long)(msg[0] == (void *)0x3400), logtxt);
    return 0;
}
"""


@pytest.fixture(scope="module")
def conductor(tmp_path_factory) -> Path:
    cc = shutil.which("cc") or shutil.which("clang")
    if not cc:
        pytest.skip("sin compilador C")
    carpeta = tmp_path_factory.mktemp("evf-replay")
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
            "-Dgetenv=t_getenv",
            f"-I{SHIM}",
            str(fuente),
            "-o",
            str(binario),
        ],
        check=True,
    )
    return binario


def corre(conductor: Path, escenario: str) -> dict:
    salida = subprocess.run(
        [str(conductor), escenario],
        check=False,
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert salida.returncode == 0, (escenario, salida.returncode, salida.stderr)
    cifras, _, texto = salida.stdout.partition("|")
    legibles, lecturas, ordenes, ns, crudo = (int(x) for x in cifras.split())
    return {
        "legibles": legibles,
        "lecturas": lecturas,
        "ordenes": ordenes,
        "nextsym": ns,
        "palabras": bool(crudo),
        "texto": texto.rstrip("\n"),
    }


@pytest.mark.parametrize("escenario", ["cero", "vacia", "dos"])
def test_sin_evfnative_uno_no_se_lee_ni_se_registra(conductor, escenario):
    r = corre(conductor, escenario)
    assert (r["legibles"], r["lecturas"], r["ordenes"]) == (0, 0, 0), r


def test_el_defecto_del_arnes_es_apagado(conductor):
    """Sin la variable en el entorno del invitado: ni lectura ni traza (EVFNATIVE=0 es el defecto)."""
    assert CABECERA.is_file()
    assert "e[0] == '1' && e[1] == 0" in CABECERA.read_text(), (
        "el diagnóstico debe exigir EVFNATIVE=1 exacto"
    )
    r = corre(conductor, "cero")
    assert r["lecturas"] == 0 and r["legibles"] == 0


def test_con_evfnative_uno_lee_cuerpo_y_no_emite(conductor):
    r = corre(conductor, "uno")
    assert (r["lecturas"], r["ordenes"]) == (1, 1), r
    assert r["legibles"] == 3, (
        "mensaje + cuerpo + cuerpo+8: las comprobaciones de legibilidad"
    )
    texto = CABECERA.read_text()
    assert "_ZN3MWF5ObjIf17IssueCommandAsync" not in texto, (
        "el control no puede emitir: no resuelve ni llama al emisor"
    )
    assert "((unsigned *)msg)[" not in texto and "((unsigned*)msg)[" not in texto


def test_las_palabras_0_y_1_del_mensaje_no_son_categoria_e_id(conductor):
    """Mensaje real (cuerpo en [0]) y mensaje del esquema rechazado (palabras 0/1 = cat/id)."""
    real = corre(conductor, "uno")
    assert real["ordenes"] == 1, "la ABI real (cuerpo+4 / cuerpo+8) sí se reconoce"
    crudo = corre(conductor, "palabras")
    assert crudo["palabras"] is True, (
        "el mensaje del esquema rechazado tiene 0x3400/0x200b en 0/1"
    )
    assert crudo["ordenes"] == 0, (
        "con las palabras crudas no se acepta la orden: no se interpreta [0] como categoría"
    )


def test_d1_lecturas_cuenta_cada_cuerpo_leido(conductor):
    """D1: una orden que NO es la del visor también es una lectura (antes daba lecturas=0)."""
    r = corre(conductor, "otra")
    assert (r["lecturas"], r["ordenes"]) == (1, 0), r
    assert r["texto"] == "", "no es la orden: no se registra como tal"


def test_d1_lecturas_es_cero_con_la_ablacion(conductor):
    r = corre(conductor, "sin")
    assert (r["lecturas"], r["ordenes"], r["legibles"]) == (0, 0, 0), r


def test_d2_informa_dice_el_estado_de_la_ablacion(conductor):
    """D2: la traza `V` distingue apagado de encendido-sin-órdenes."""
    apagado = corre(conductor, "informa-off")
    assert "diag=off" in apagado["texto"], apagado["texto"]
    assert "EVFNATIVE=(sin variable)" in apagado["texto"], apagado["texto"]
    assert "lecturas=0" in apagado["texto"] and "ordenes=0" in apagado["texto"], (
        apagado["texto"]
    )
    encendido = corre(conductor, "informa-on")
    assert "diag=on" in encendido["texto"] and "EVFNATIVE=1" in encendido["texto"], (
        encendido["texto"]
    )
    assert "lecturas=1" in encendido["texto"] and "ordenes=1" in encendido["texto"], (
        encendido["texto"]
    )


def test_d3_la_captura_no_llama_a_los_accesores_con_cerrojo(conductor):
    """D3: los accesores toman lock/unlock del cuerpo; la captura lee las palabras directamente."""
    texto = re.sub(
        r"/\*.*?\*/", "", CABECERA.read_text(), flags=re.DOTALL
    )  # sin comentarios
    for prohibido in ("GetCategoryId", "GetMessageId", "nextsym", "lock"):
        assert prohibido not in texto, f"la captura no puede usar {prohibido}"
    for escenario in ("uno", "otra"):
        assert corre(conductor, escenario)["nextsym"] == 0, (
            "no se resuelve ningún símbolo de MWF: la lectura es directa"
        )


def test_no_guarda_punteros_al_mensaje(conductor):
    r = corre(
        conductor, "libre"
    )  # tras observar, el cuerpo se desmapea y se informa: no revienta
    assert r["ordenes"] == 1
    assert "diag=on" in r["texto"], (
        "informa con los valores copiados, no con el puntero"
    )


def test_el_shim_lee_antes_de_la_llamada_real_y_no_con_palabras_crudas():
    fuente = SONYSHIM.read_text()
    assert '#include "evfdiag.h"' in fuente
    trozo = fuente[fuente.index("static int issue_cmd(") :]
    trozo = trozo[: trozo.index("static int (*real)") + 400]
    assert trozo.index("evf_observa(msg)") < trozo.index("real(h, msg)"), (
        "se lee antes de la llamada: después, el mensaje puede ser del receptor"
    )
    assert not re.search(
        r"\(\s*\(unsigned\s*\*\)\s*msg\s*\)\s*\[", CABECERA.read_text()
    )


def test_el_comando_v_exige_separacion():
    fuente = SONYSHIM.read_text()
    linea = [
        ln for ln in fuente.splitlines() if "evf_informa()" in ln and "ln[0]" in ln
    ]
    assert linea, "el comando V debe seguir existiendo"
    assert "ln[1] == ' '" in linea[0] and "!ln[1]" in linea[0], linea[0]


def test_control_no_puede_apagar_el_lienzo_sin_conmutacion_nativa(tmp_path):
    node = shutil.which("node")
    if not node:
        pytest.skip("sin node")
    live = (RAIZ / "scripts/gui/harness/live.py").read_text()
    assert 'id="evf"' not in live, (
        "el lienzo muerto del visor se retira (se leía como «visor negro»)"
    )
    assert "visor: no emulado" in live
    bloque = re.search(r"/\* sensor de ojo:.*?(?=const MODOS=)", live, re.DOTALL)
    assert bloque
    guion = (
        r"""
let blackout=0, sent=0;
const button={disabled:false,setAttribute:()=>{}}, c={};
const x={fillStyle:'',font:'',textAlign:'',fillRect:()=>{},fillText:()=>{blackout++}};
const context={fillStyle:'',fillRect:()=>{},drawImage:()=>{}};
const document={getElementById:id=>id==='ojo'?button:{getContext:()=>context}};
let pinta=()=>{};
const fetch=()=>{sent++;return Promise.resolve({ok:true})};
const addEventListener=()=>{};
"""
        + bloque.group()
        + r"""
if (!button.disabled && button.onclick) button.onclick();
console.log(JSON.stringify({disabled:button.disabled,blackout,sent}));
"""
    )
    fichero = tmp_path / "control.js"
    fichero.write_text(guion)
    salida = subprocess.run(
        [node, str(fichero)], check=True, capture_output=True, text=True, timeout=10
    )
    assert json.loads(salida.stdout) == {"disabled": True, "blackout": 0, "sent": 0}
