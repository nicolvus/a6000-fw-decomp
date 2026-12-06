"""SA-0 — el binario de QEMU tiene que llevar los parches aplicados, no solo el árbol.

Pasó de verdad: `152-lente-trama-log.patch` quedó aplicado en el árbol (y el objeto compilaba), pero
`ninja` no llegó a reenlazar y la corrida con `--lente` se quedó sin la trama en hexa en el log. Ahora
`prepara_emu.aplica()` mira la fecha del binario contra la de los parches y reenlaza si se quedó atrás.

Estas pruebas no compilan nada: usan un árbol de mentira y comprueban la decisión (qué parche está
adelante y que con el binario atrasado se intenta compilar).
"""
from __future__ import annotations

import os
from pathlib import Path

import prepara_emu as P


def _arbol(tmp_path: Path, *, binario: float, parches: dict[str, float]):
    """Árbol mínimo: `qemu/build/qemu-system-arm` y la carpeta de parches con fechas dadas."""
    raiz = tmp_path / "emu"
    (raiz / "qemu/build").mkdir(parents=True)
    b = raiz / "qemu/build/qemu-system-arm"
    b.write_bytes(b"")
    os.utime(b, (binario, binario))
    maquina = tmp_path / "maquina"
    maquina.mkdir()
    for nombre, cuando in parches.items():
        p = maquina / nombre
        p.write_text("")
        os.utime(p, (cuando, cuando))
    return raiz, maquina


def test_binario_viejo_nombra_el_parche_posterior(tmp_path):
    raiz, maquina = _arbol(tmp_path, binario=1000.0,
                           parches={"001-viejo.patch": 900.0, "152-nuevo.patch": 1010.0})
    assert P.binario_viejo(raiz, maquina) == "152-nuevo.patch"


def test_binario_al_dia_no_pide_compilar(tmp_path):
    raiz, maquina = _arbol(tmp_path, binario=2000.0, parches={"001-viejo.patch": 900.0})
    assert P.binario_viejo(raiz, maquina) is None


def test_sin_binario_lo_dice(tmp_path):
    raiz, maquina = _arbol(tmp_path, binario=2000.0, parches={})
    (raiz / "qemu/build/qemu-system-arm").unlink()
    assert P.binario_viejo(raiz, maquina) == "sin binario"


def test_aplica_compila_si_el_binario_se_quedo_atras(tmp_path, monkeypatch):
    """Parche ya aplicado (dry-run inverso) y binario anterior al parche: tiene que compilar."""
    raiz, maquina = _arbol(tmp_path, binario=1000.0, parches={"401-fila.patch": 1100.0})
    cuando = 1100.0
    destino = raiz / "hw" / "x.c"
    destino.parent.mkdir()
    destino.write_text("nuevo\n")
    (maquina / "401-fila.patch").write_text(
        "--- a/hw/x.c\n+++ b/hw/x.c\n@@ -1 +1 @@\n-viejo\n+nuevo\n")
    os.utime(maquina / "401-fila.patch", (cuando, cuando))    # escribir cambia la fecha
    (maquina / "orden.txt").write_text("401-fila.patch\n")
    monkeypatch.setattr(P, "MAQUINA", maquina)
    monkeypatch.setattr(P.harness.K, "E", raiz)

    def compila_falso() -> dict:
        compila_falso.llamado = True
        return {"compilado": True, "compilacion_s": 0.0, "compilacion_ok": False, "salida": []}

    compila_falso.llamado = False
    monkeypatch.setattr(P, "compila", compila_falso)
    res = P.aplica()
    assert res["aplicados"] == [], res
    assert res["atrasado"] == "401-fila.patch", res
    assert compila_falso.llamado is True, "no reenlazó con el binario atrasado"
    assert res["compilado"] is True


def test_aplica_no_compila_si_el_binario_esta_al_dia(tmp_path, monkeypatch):
    raiz, maquina = _arbol(tmp_path, binario=5000.0, parches={"401-fila.patch": 1100.0})
    cuando = 1100.0
    destino = raiz / "hw" / "x.c"
    destino.parent.mkdir()
    destino.write_text("nuevo\n")
    (maquina / "401-fila.patch").write_text(
        "--- a/hw/x.c\n+++ b/hw/x.c\n@@ -1 +1 @@\n-viejo\n+nuevo\n")
    os.utime(maquina / "401-fila.patch", (cuando, cuando))    # escribir cambia la fecha
    (maquina / "orden.txt").write_text("401-fila.patch\n")
    monkeypatch.setattr(P, "MAQUINA", maquina)
    monkeypatch.setattr(P.harness.K, "E", raiz)
    monkeypatch.setattr(P, "compila", lambda: {"compilado": True})
    res = P.aplica()
    assert res["compilado"] is False, res


def test_el_parche_de_provision_no_comparte_el_log(tmp_path: Path) -> None:
    """`provision.sh` escribía un único `state/provision.log` y esperaba su «a6k-provision: OK».

    Dos provisiones a la vez (dos agentes, dos NAND) escriben en el mismo fichero: una puede leer el OK
    de la otra y dar por programada una NAND que no lo está —el control del orquestador murió así el
    04-12-2026—. El parche 160 manda el log al lado de la salida y trunca antes de arrancar. Esta prueba
    no aplica nada: comprueba que el parche dice eso y que está en la pila.
    """
    maquina = Path(__file__).resolve().parents[2] / "scripts/emu/maquina"
    parche = maquina / "160-provision-log-por-nand.patch"
    texto = parche.read_text()
    assert 'LOG="${A6K_PROVISION_LOG:-$(dirname "$OUT")/provision.log}"' in texto
    assert '-LOG="$E/state/provision.log"' in texto          # el fichero único desaparece
    assert ": > \"$LOG\"" in texto                           # y no queda el OK de una corrida anterior
    lineas = [ln.strip() for ln in (maquina / "orden.txt").read_text().splitlines()]
    assert "160-provision-log-por-nand.patch" in lineas, "el parche no está en la pila"
    # El 180 (snapshots) solo toca `hw/` de QEMU, así que puede ir detrás sin pisar contextos; lo que no
    # puede quedar detrás es otro parche que escriba `provision.sh`.
    despues = lineas[lineas.index("160-provision-log-por-nand.patch") + 1:]
    for nombre in despues:
        assert "provision.sh" not in (maquina / nombre).read_text(), f"{nombre} pisa provision.sh"
