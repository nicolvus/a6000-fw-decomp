#!/usr/bin/env python3
"""Tema 63 — modelo temporal del resume de liro (aritmética reproducible, sin QEMU).

Todo lo que el informe `arnes/reports/emu-wbi-100/tema-63-modelo-temporal.md` afirma como
calculado sale de aquí.  No lanza QEMU ni toca la cámara: sólo lee klogs y aplica aritmética
explícita con las constantes medidas por los temas 41/55/56.

Al importarlo deja calculadas las magnitudes del modelo (EXCESO, CUANTOS_EXCESO, DORMIDO,
TRABAJO, RAMAS, CENTRAL, SCR_FIJO, …) para que `arnes/tests/test_emu_wbi_63_modelo_temporal.py`
las compruebe.  Uso:

    python3 arnes/analysis/emu-wbi-100/tema-63/modelo.py
"""
from __future__ import annotations

import math
import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[4]
AN = RAIZ / "arnes" / "analysis" / "emu-wbi-100"

# ---------------------------------------------------------------- klogs en disco
CORRIDAS = {
    "tema-31 (klog-final.txt)": AN / "tema-31" / "klog-final.txt",
    "tema-21 (corregido)": AN / "tema-21" / "emulador-20261130-419-corregido" / "klog.txt",
    "tema-34 (klog.txt)": AN / "tema-34" / "klog.txt",
}

RE_MARCA = {
    "early": r"\[\s*([0-9.]+)\] PM: early resume of devices complete after ([0-9.]+) msecs",
    "cp_backup": r"\[\s*([0-9.]+)\] cp_backup",
    "entry_resume": r"\[\s*([0-9.]+)\] \[LIRO\]: entry_resume",
    "complete": r"\[\s*([0-9.]+)\] \[LIRO\]: liro resume complete",
    "pm_resume": r"\[\s*([0-9.]+)\] PM: resume of devices complete after ([0-9.]+) msecs",
}

# ------------------------------------------------ datos de otras fuentes (cita)
# Cámara 4.20 sellada en el PC: `kl.txt:209-218`, tomado del tema 56 §1.  Ese volcado NO está
# en este repo, así que estos tres números son una CITA y no se pueden reverificar aquí.
CAMARA = {"cp_backup": 16.97, "entry_resume": 13.15, "pm_resume": 0.699}
# Arnés 4.20 sin sonda (`a420`) y con la sonda 157 (`o420`), tema 56 §1/§3.
ARNES_OTROS = {"a420": {"cp_backup": 2.63, "entry_resume": 90.95},
               "o420": {"entry_resume": 101.52}}
# r420c (sonda 155, tema 55 §3): marcas del anillo y del klog de la MISMA corrida, en ms.
R420C = {"entry_resume": 3090.241, "thread_resume_ini": 3090.482,
         "thread_resume_fin": 3168.067, "liroapp_end": 3179.945, "complete": 3179.966}
# Corte del tema 55 entre "trabajo" y "dormido", en ms de reloj virtual.
CORTE_T55 = 3132.6
# Flancos de las dos fuentes periódicas (tema 56 §2), en ms de reloj virtual.
IRQ153 = [3125.115, 3135.115, 3145.118, 3155.121, 3165.126, 3175.130]
IRQ157 = [3130.883, 3140.886, 3150.889, 3160.895, 3170.899]
# Traza MMIO del resume (tema 56 §3, corrida o420).
ACC_TRAZA, VENTANA_TRAZA_MS = 254_385, 320.0
ACC_RITMO = ACC_TRAZA / VENTANA_TRAZA_MS     # media del tramo trazado, accesos/ms
ACC_RITMO_PICO = 900.0                        # ritmo sostenido en el bucle, accesos/ms
TICK_MS = 10.0                                # periodo medido de 153/156 y 157
F_CPU = 400e6                                 # Cortex-A5 del CXD90014, Hz (orden de magnitud)


def marcas(ruta: Path) -> dict[str, tuple[float, ...]]:
    t = ruta.read_text(errors="replace")
    out: dict[str, tuple[float, ...]] = {}
    for k, rx in RE_MARCA.items():
        m = re.search(rx, t)
        if m:
            out[k] = tuple(float(g) for g in m.groups())
    return out


def _tramos() -> tuple[list[float], list[float]]:
    xs, ys = [], []
    for ruta in CORRIDAS.values():
        m = marcas(ruta)
        xs.append((m["entry_resume"][0] - m["cp_backup"][0]) * 1000)
        ys.append((m["complete"][0] - m["entry_resume"][0]) * 1000)
    return xs, ys


# ------------------------------------------------------------------ magnitudes
XS, YS = _tramos()
T0 = R420C["thread_resume_ini"] - R420C["entry_resume"]
T1 = R420C["thread_resume_fin"] - R420C["thread_resume_ini"]
T2 = R420C["liroapp_end"] - R420C["thread_resume_fin"]
T3 = R420C["complete"] - R420C["liroapp_end"]
TOTAL = R420C["complete"] - R420C["entry_resume"]
TRABAJO = CORTE_T55 - R420C["thread_resume_ini"]
DORMIDO = R420C["liroapp_end"] - CORTE_T55
EXCESO = TOTAL - CAMARA["entry_resume"]
CUANTOS_EXCESO = EXCESO / TICK_MS
CUANTOS_CAMARA = CAMARA["entry_resume"] / TICK_MS
DESFASE = IRQ157[0] - IRQ153[0]
US_ACCESO = 1000.0 / ACC_RITMO_PICO            # µs por acceso
N_PARA_EXCESO = EXCESO * 1000 / US_ACCESO
N_CABEN = TOTAL * 1000 / US_ACCESO

# ajuste entry = B_FIJO + A_PEND * cp_backup (3 puntos)
_n = len(XS)
_xb, _yb = sum(XS) / _n, sum(YS) / _n
_sxx = sum((x - _xb) ** 2 for x in XS)
_sxy = sum((x - _xb) * (y - _yb) for x, y in zip(XS, YS))
A_PEND = _sxy / _sxx
B_FIJO = _yb - A_PEND * _xb
_ssr = sum((y - (B_FIJO + A_PEND * x)) ** 2 for x, y in zip(XS, YS))
_sst = sum((y - _yb) ** 2 for y in YS)
R2 = 1 - _ssr / _sst
S_RES = math.sqrt(_ssr / (_n - 2))
SE_B = S_RES * math.sqrt(1 / _n + _xb ** 2 / _sxx)
SE_A = S_RES / math.sqrt(_sxx)

# contraste de modelos con término fijo impuesto
_sxx0 = sum(x * x for x in XS)
SCR_FIJO: dict[str, float] = {}
for _etq, _b in (("0", 0.0), ("ajuste", B_FIJO), ("47,3", 47.3)):
    _k = sum(x * (y - _b) for x, y in zip(XS, YS)) / _sxx0
    SCR_FIJO[_etq] = sum((y - (_b + _k * x)) ** 2 for x, y in zip(XS, YS))

# factor de velocidad del invitado, medido con el memcpy de cp_backup
FACTORES = [CAMARA["cp_backup"] / v["cp_backup"] for v in ARNES_OTROS.values() if "cp_backup" in v]
FACTORES += [CAMARA["cp_backup"] / x for x in XS]
S_MED = sorted(FACTORES)[len(FACTORES) // 2]
C_ALTO = CAMARA["entry_resume"] / min(FACTORES)          # toda la cámara fuese cómputo
C_BAJO = max(0.0, CAMARA["entry_resume"] - TICK_MS - 3.0) / S_MED   # 1 tick + 3 ms de L2

# predicción: entry_resume' = t0 + t3 + C + W
RAMAS: dict[str, tuple[float, float]] = {}
for _etq, _w in (("A", 0.0), ("B", TICK_MS / 2), ("C", TICK_MS)):
    RAMAS[_etq] = (T0 + T3 + 0.0 + _w, T0 + T3 + C_ALTO + _w)
RAMAS["D"] = (T0 + T3 + C_ALTO + DORMIDO, T0 + T3 + C_ALTO + DORMIDO)
CENTRAL = T0 + T3 + 10.0 / S_MED + TICK_MS
ENVOLVENTE = (T0 + T3, max(hi for etq, (lo, hi) in RAMAS.items() if etq != "D"))
# fase LC respecto de ACT_ALL (tema 55 §4, filas 3 y 4)
LC_CAM, LC_EMU = 1473.96, -1092.2
HUECO_FASE = LC_CAM - LC_EMU


def lineas() -> list[str]:
    L: list[str] = []
    L.append("=" * 78)
    L.append("TEMA 63 — MODELO TEMPORAL DEL RESUME DE LIRO (aritmética, sin QEMU)")
    L.append("=" * 78)

    L.append("\n[1] TRAMO cp_backup->entry_resume->complete EN LAS TRES CORRIDAS EN DISCO")
    L.append(f"{'corrida':26s} {'cp->entry':>10s} {'entry->comp':>12s} {'ratio':>7s} {'early':>6s} {'PM':>6s}")
    for (nombre, ruta), x, y in zip(CORRIDAS.items(), XS, YS):
        m = marcas(ruta)
        L.append(f"{nombre:26s} {x:10.3f} {y:12.3f} {y / x:7.1f} "
                 f"{m['early'][1]:6.3f} {m['pm_resume'][1]:6.3f}")
    L.append(f"{'cámara 4.20 (tema 56)':26s} {CAMARA['cp_backup']:10.3f} "
             f"{CAMARA['entry_resume']:12.2f} {CAMARA['entry_resume'] / CAMARA['cp_backup']:7.2f}")

    L.append("\n[2] AJUSTE  entry_resume = B + A * (cp_backup)   [3 puntos]")
    L.append(f"    A = {A_PEND:.2f} +/- {SE_A:.2f} ms/ms    B = {B_FIJO:.2f} +/- {SE_B:.2f} ms"
             f"    R2 = {R2:.4f}   (IC95% de B: +/- {4.303 * SE_B:.1f} ms)")
    L.append("    B es la parte que NO escala con la velocidad del invitado (espera cuantizada).")
    for _etq, _scr in SCR_FIJO.items():
        L.append(f"    contraste con término fijo B={_etq:>6s} ms:  suma de residuos^2 = {_scr:7.1f}")

    L.append("\n[3] REPARTO INTERNO DE r420c (marcas del anillo y del klog de la misma corrida)")
    for etq, v, que in (
        ("t0", T0, "print entry_resume -> arranque del hilo liroapp"),
        ("t1", T1, "thread_resume: stub de 4 instrucciones de av-cam + cadena de callbacks"),
        ("t2", T2, "complete() -> el que espera escribe 'liroapp resume end'"),
        ("t3", T3, "'liroapp resume end' -> printk 'liro resume complete'"),
    ):
        L.append(f"    {etq} = {v:7.3f} ms   {que}")
    L.append(f"    total = {TOTAL:7.3f} ms")
    L.append(f"    tramo 'trabajo' del tema 55 = {TRABAJO:.3f} ms (dentro de t1)")
    L.append(f"    tramo 'dormido' del tema 55 = {DORMIDO:.3f} ms = "
             f"{T1 - TRABAJO:.3f} ms (cola de t1, dentro del callback) + {T2:.3f} ms (t2)")

    L.append("\n[4] FUENTES PERIÓDICAS (tema 56 §2): dos canales de 10 ms desfasados")
    p153 = [IRQ153[i + 1] - IRQ153[i] for i in range(len(IRQ153) - 1)]
    p157 = [IRQ157[i + 1] - IRQ157[i] for i in range(len(IRQ157) - 1)]
    L.append(f"    periodo 153/156 = {min(p153):.3f}-{max(p153):.3f} ms; 157 = {min(p157):.3f}-{max(p157):.3f} ms")
    L.append(f"    desfase 157-153 = {DESFASE:.3f} ms -> huecos de {DESFASE:.3f} y {TICK_MS - DESFASE:.3f} ms"
             f" (peor caso {TICK_MS:.1f} ms)")

    L.append("\n[5] ¿PUEDE EL TICK DE 10 ms EXPLICAR EL EXCESO, ÉL SOLO?")
    L.append(f"    exceso medido E = {TOTAL:.3f} - {CAMARA['entry_resume']:.2f} = {EXCESO:.3f} ms")
    L.append(f"    E en cuantos de {TICK_MS:.4f} ms: {CUANTOS_EXCESO:.2f};"
             f" en huecos de {TICK_MS / 2:.3f} ms: {EXCESO / (TICK_MS / 2):.2f}")
    L.append(f"    presupuesto de la cámara: {CUANTOS_CAMARA:.2f} cuantos de 10 ms")
    L.append(f"    => el mismo binario y la misma HZ tendrían que gastar {CUANTOS_EXCESO:.1f} cuantos"
             " MÁS en el arnés que en la cámara")
    L.append(f"    cota dura: lo dormido medido en r420c es {DORMIDO:.1f} ms"
             f" ({100 * DORMIDO / EXCESO:.0f} % de E); el resto ({EXCESO - DORMIDO:.1f} ms) es trabajo")

    L.append("\n[6] TÉRMINO MMIO (l2x0_cc 0xF8002770: una escritura por línea de 32 B)")
    L.append(f"    ritmo sostenido medido {ACC_RITMO_PICO:.0f} accesos/ms  =>  {US_ACCESO:.2f} µs por acceso"
             f"   (media del tramo trazado: {ACC_RITMO:.0f}/ms)")
    L.append(f"    bucle del invitado (pl310_inv_range): 4 instrucciones ~ {4 / F_CPU * 1e9:.0f} ns"
             f"  =>  el {100 * (1 - 4 / F_CPU / (US_ACCESO * 1e-6)):.1f} % del coste es la salida MMIO")
    L.append(f"    accesos que caben en el tramo de {TOTAL:.1f} ms: {N_CABEN:.0f}")
    L.append(f"    accesos necesarios para explicar E: {N_PARA_EXCESO:.0f}"
             f"  ({N_PARA_EXCESO * 32 / 2 ** 20:.2f} MiB de líneas)")
    L.append(f"    fracción de los {ACC_TRAZA} accesos trazados que tendría que caer dentro:"
             f" {100 * N_PARA_EXCESO / ACC_TRAZA:.0f} %")
    _ns_cam = 1e6 * CAMARA["entry_resume"] / N_PARA_EXCESO
    L.append(f"    si la cámara hiciera esos mismos accesos: <= {_ns_cam:.0f} ns cada uno"
             f"  =>  penalización >= {US_ACCESO * 1000 / _ns_cam:.1f}x"
             f" (~{US_ACCESO * 1000 / 40:.0f}x con 40 ns/c65 reales)")

    L.append("\n[7] PREDICCIÓN SIN QEMU (si los accesos a l2x0_cc dejan de costar MMIO)")
    L.append("    entry_resume' = t0 + t3 + C + W   (C = cómputo, W = espera cuantizada)")
    L.append(f"    factor de velocidad del invitado (cp_backup, cámara/arnés) = "
             f"{min(FACTORES):.2f}..{max(FACTORES):.2f} (mediana {S_MED:.2f})")
    L.append(f"    t0+t3 (suelo medido) = {T0 + T3:.3f} ms;   C en [{C_BAJO:.2f}, {C_ALTO:.2f}] ms")
    for etq, rango in RAMAS.items():
        lo, hi = rango
        L.append(f"      rama {etq}: {lo:6.2f} .. {hi:6.2f} ms   => caída {TOTAL - hi:5.1f} .. {TOTAL - lo:5.1f} ms")
    L.append(f"    rama D = espera intacta: DESCARTADA (la cámara entera son {CAMARA['entry_resume']:.2f} ms"
             f" < {DORMIDO:.1f} ms de espera)")
    L.append(f"    ENVOLVENTE [{ENVOLVENTE[0]:.1f}, {ENVOLVENTE[1]:.1f}] ms;  central {CENTRAL:.1f} ms")
    L.append("    criterio del tema 56 (<= 20 ms): se cumple en A, B y C; sólo lo incumple D")

    L.append("\n[8] EFECTO SOBRE LA FASE (tema 55 §4, filas 3 y 4)")
    L.append(f"    LC-ACT_ALL: cámara {LC_CAM:+.1f} ms, arnés {LC_EMU:+.1f} ms, hueco {HUECO_FASE:.1f} ms")
    for pred in (CENTRAL, ENVOLVENTE[1]):
        d = TOTAL - pred
        L.append(f"      con entry_resume = {pred:5.1f} ms (caída {d:.1f}): cierra"
                 f" {100 * d / HUECO_FASE:.1f} %, quedan {HUECO_FASE - d:.1f} ms")
    return L


if __name__ == "__main__":
    print("\n".join(lineas()))
