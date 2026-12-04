"""F4/ICON-1: repertorio de tokens de los flujos LZPT de `image_cmn_169.uxc` (Sony) frente a los que escribe `tpzl.encode_lz`.

Solo lectura del firmware; no construye nada. Recorre cada bloque (`0xF0`) de cada registro y cuenta:
  - tamaño de salida del bloque (¿4096 salvo el último?),
  - posición del terminador (distancia 0) dentro del byte de flags y si quedan bits sin usar,
  - grupos de 8 literales (flags == 0) y su posición (¿antes del terminador?),
  - longitudes de copia y distancias usadas (¿distancia 1? ¿copias solapadas?),
  - bytes consumidos frente a la longitud del descriptor.

Uso: tokens_uxc.py UXС [--propio ICONO.png]
"""
from __future__ import annotations

import collections
import sys
from pathlib import Path

import numpy as np

sys.path[:0] = [str(Path(__file__).resolve().parents[3] / "scripts/gui"), str(Path(__file__).resolve().parents[3] / "scripts")]
import uxc_imagenes as U
from e25_27 import tpzl

LARGOS = tpzl._LENGTHS


def recorre(stream: bytes) -> list[dict]:
    """Bloques del flujo: salida, terminador, grupos de literales y tokens."""
    bloques, pos = [], 0
    while pos < len(stream) and stream[pos] in (0xF0, 0x0F):
        ini = pos
        tipo = stream[pos]
        pos += 1
        if tipo == 0x0F:
            datos, pos = tpzl._inflate_segment(stream, ini)
            bloques.append(dict(tipo=0x0F, salida=len(datos), consumido=pos - ini, grupos8=0, terminador_bit=None, tokens=[]))
            continue
        salida, grupos8, term = 0, 0, None
        tokens = []
        while True:
            flags = stream[pos]
            pos += 1
            if flags == 0:
                grupos8 += 1
                pos += 8
                salida += 8
                tokens.append((0, 8, None))
                continue
            for bit in range(8):
                if not (flags >> bit) & 1:
                    pos += 1
                    salida += 1
                    continue
                a, c = stream[pos], stream[pos + 1]
                pos += 2
                d = ((a & 15) << 8) | c
                if d == 0:
                    term = bit
                    break
                largo = LARGOS[a >> 4]
                tokens.append((LARGOS.index(largo) + 3, largo, d))
                salida += largo
            if term is not None:
                break
        bloques.append(dict(tipo=0xF0, salida=salida, consumido=pos - ini, grupos8=grupos8, terminador_bit=term,
                            tokens=tokens, resto_bits=stream[pos - 1] & ~((1 << term) | ((1 << term) - 1))))
    return bloques


def resume(nombre: str, bloques: list[dict]) -> str:
    salidas = collections.Counter(b["salida"] for b in bloques)
    term = collections.Counter((b["terminador_bit"], b["grupos8"] > 0, b["resto_bits"]) for b in bloques if b["tipo"] == 0xF0)
    dist = collections.Counter()
    lar = collections.Counter()
    for b in bloques:
        for _, l, d in b["tokens"]:
            if d is not None:
                dist[d] += 1
                lar[l] += 1
    return (f"{nombre}: bloques {len(bloques)}, salidas {salidas.most_common(6)}, "
            f"(terminador_bit, hay_grupo8, bits_resto) {term.most_common(6)}, "
            f"distancias min {min(dist) if dist else None} max {max(dist) if dist else None} n {len(dist)}, "
            f"largo copia {sorted(lar.items())[:12]}")


def main(path: Path, propio: Path | None) -> None:
    d = path.read_bytes()
    n, base, primero, tab = U._indice(d)
    regs = U.registros(d)
    todos: list[dict] = []
    por_tam: dict[tuple[int, int], list[dict]] = collections.defaultdict(list)
    for rid in sorted(regs):
        r, p = regs[rid]
        w, h, ln = r[3], r[4], r[5]
        bl = recorre(d[p:p + ln])
        todos += bl
        por_tam[(w, h)].append(dict(rid=rid, ln=ln, bloques=bl, consumido=sum(b["consumido"] for b in bl)))
    print(resume("Sony image_cmn_169 (todo)", todos))
    malos = [x for v in por_tam.values() for x in v if x["consumido"] != x["ln"]]
    print("registros cuyo consumo != longitud:", len(malos), [hex(m["rid"]) for m in malos[:8]])
    esperado = [x for v in por_tam.values() for x in v if any(b["salida"] != tpzl.RECORD for b in x["bloques"][:-1])]
    print("registros con bloque no final != 4096:", len(esperado))
    for tam in ((70, 60), (70, 35), (105, 66), (116, 100)):
        v = por_tam.get(tam)
        if not v:
            continue
        ln = [x["ln"] for x in v]
        bl = [len(x["bloques"]) for x in v]
        print(f"  {tam}: {len(v)} registros, longitud min/med/max {min(ln)}/{int(np.median(ln))}/{max(ln)}, "
              f"bloques {collections.Counter(bl)}, salida último bloque {collections.Counter(x['bloques'][-1]['salida'] for x in v).most_common(4)}")
    if propio and propio.exists():
        from PIL import Image
        img = np.asarray(Image.open(propio).convert("RGBA"))
        s = U.codifica(img)
        bl = recorre(s)
        print(resume(f"propio {propio.name} ({img.shape[1]}x{img.shape[0]})", bl))
        print("  longitud", len(s), "consumido", sum(b["consumido"] for b in bl), "salidas", [b["salida"] for b in bl])


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[3]) if len(sys.argv) > 3 else None)
