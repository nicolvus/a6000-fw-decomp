#!/usr/bin/env python3
"""F5 (quinta vuelta) — ¿dónde está el **máximo del rango de ISO AUTO** que configura el usuario?

Respuesta medida en esta herramienta: **no está en la decisión (`0x437b061c`) ni en el estado de la AE que
esa decisión consulta**. Lo que hay es el **mínimo**, dos veces y en dos formas:

* `+0x58` (directo, u16): lo compara el control de exposición (`0x4383ff34`: `ldrh.w r3,[r8,#0x58]`,
  `cmp r7,r3`, error `EC::CapISO Error : ISO %x  MinCap %x` en `0x43cb55dc`) ⇒ suelo de ISO.
* `+0x5a` (complementado, u16): es el único tope del eje ISO de `0x437b061c` (`0x437b0786`), y es un
  **suelo**: `r2 = min(r2,[0x5a])` con `Sv = 0x1000 − r2` ⇒ obliga a `Sv ≥ 0x1000 − [0x5a]`. Medido con
  Unicorn sobre los bytes reales (§`sonda`): subir `[0x5a]` **sube** el ISO y nunca lo baja.

El estado de la AE es `*(0x43eae26c)` (`0x43eae26c` = contenido del slot GOT `0x619c` de `0x44025080`). El
juego **completo** de campos que la decisión lee está en `campos_leidos()`: `+0x38`, `+0x3a`, `+0x4c`,
`+0x4e`, `+0x5a` y los bytes de anulación `+0x1c8…+0x1ca`. No hay ningún campo que actúe de máximo del ISO:
`+0x5c` (el hermano que sí escribe el desempaquetador) **no lo lee nadie** de las 66 funciones que usan ese
objeto.

Los dos sitios que mueven el bloque (medidos, con bytes):

| función | qué hace | sitios |
|---|---|---|
| `0x437b0810` (desempaquetador; llaman `0x437b48c0` y `0x438419ac`) | `blob+0xbe4 → +0x58`, `blob+0xc68 → +0x5a`, `blob+0xc6a → +0x5c` | `0x437b0afa`, `0x437b0b0c/b10/b1a` |
| `0x43853ec2` (empaquetador) | `+0x156`/`+0x154` (según la bandera `blob+0xc66`) `→ blob+0xc68` | `0x4385436e…86` |

Y el volcado de RAM de la NAND sellada (`--ram`, con el arnés) enseña el objeto **sin inicializar** con la
AE parada: `+0x58 = 0x1a00`, `+0x5a = 0x1000`, `+0x15e = 0x0802`, `+0x164 = 0x8080` — ningún par de esos
puede ser un rango ISO 100…25600. Es la tercera confirmación de que el emulador no ejecuta la AE.

Con eso, el ajuste del usuario no se puede leer aquí: queda del lado del modelo de `libObj` (`pModel`), que
es lo único que puede topar el ISO *antes* de pedirlo a la AE. `--barrido` cierra la pregunta por el lado
del Backup: los ids `0x1070xxx` con valor de 1–2 B y su literal en `/usr`/`av-cam` (§`barrido_ids`).

Uso:
    shutter_limit_iso_max.py                 # mapa del bloque de la AE (bytes) y veredicto
    shutter_limit_iso_max.py --sonda         # tabla de monotonicidad con Unicorn (bytes reales)
    shutter_limit_iso_max.py --barrido       # ids de Backup 0x1070000…0x1070400 del volcado de la cámara
    shutter_limit_iso_max.py --ram           # volcado del bloque en la NAND sellada (1 QEMU, ~3 min)
"""
from __future__ import annotations

import io
import re
import struct
import sys
from pathlib import Path

from capstone import CS_ARCH_ARM, CS_MODE_THUMB, Cs

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts/gui")]

BASE = 0x43541000
AVCAM = ROOT / "analysis/rea-independent/input/av-cam.bin"
FUNC, FUNC_FIN = 0x437B061C, 0x437B07F2        # decisión del par (SS, ISO)
DESEMPAQUETA = 0x437B0810                       # blob → estado de la AE
EMPAQUETA = 0x43853EC2                          # estado de la AE → blob
SLOT_GOT = 0x619C                               # desplazamiento del slot en la GOT de av-cam
GOT_BASE = 0x4401EEE4                           # base de la GOT que usa 0x437b061c (`add r4,pc` + 0x86e898)
AE_GLOBAL = 0x43EAE26C                          # *(VA) = estado de la AE
DUMP_BACKUP = ROOT / "build/g57-f2/ajuste/Backup.bin"
ARBOLES = (ROOT / "build/cmp/t425", ROOT / "firmware/extracted/fw321/firmware.tar_unpacked/0700_part_image/dev/usr")
# Campos del estado de la AE que la decisión consulta, con su papel (todos verificados por bytes).
PAPEL = {
    0x1C8: "bandera (rama del eje ISO)",
    0x1C9: "paso de EV (1/3)",
    0x1CA: "paso de EV (2/3)",
    0x38: "suelo de Tv (= «Vel. mín.» de fábrica)",
    0x3A: "segundo suelo de Tv, acotado por el ancla",
    0x4C: "corrección del eje (se suma a Tv y se resta a Sv)",
    0x4E: "corrección del eje",
    0x5A: "suelo de ISO en forma complementada (0x1000 − Sv_min)",
}


def _bin() -> bytes:
    return AVCAM.read_bytes()


def _insns(datos: bytes, va: int, n: int) -> list:
    return list(Cs(CS_ARCH_ARM, CS_MODE_THUMB).disasm(datos[va - BASE:va - BASE + n], va))


def campos_leidos(datos: bytes | None = None) -> dict[int, list[int]]:
    """Desplazamientos de `sl` (estado de la AE) que lee la decisión: {desplazamiento: [direcciones]}.

    `sl` es el objeto que la función carga en `0x437b0658` (`ldr.w sl,[r3]` sobre el slot GOT `0x619c`).
    """
    datos = _bin() if datos is None else datos
    fuera: dict[int, list[int]] = {}
    for i in _insns(datos, FUNC, FUNC_FIN - FUNC + 8):
        if i.mnemonic.startswith(("ldr", "str")):
            m = re.search(r"\[sl, #(0x[0-9a-f]+|\d+)\]", i.op_str)
            if m:
                fuera.setdefault(int(m.group(1), 0), []).append(i.address)
    return fuera


def estado_ae(datos: bytes | None = None) -> dict:
    """Resuelve la cadena `GOT[0x619c] → 0x43eae26c → *(0x43eae26c)`: el estado de la AE, con sus bytes."""
    datos = _bin() if datos is None else datos
    slot = struct.unpack_from("<I", datos, GOT_BASE + SLOT_GOT - BASE)[0]
    # `0x437b0652: ldr r3,[pc,#0x1a4]` → el literal del *pool* está en 0x437b07f8 (= 0x619c)
    literal = struct.unpack_from("<I", datos, 0x437B07F8 - BASE)[0]
    # `0x437b0658: ldr.w sl,[r3]` — el estado de la AE entra en `sl`
    lee_sl = [i.address for i in _insns(datos, 0x437B0656, 0x6)
              if i.mnemonic.startswith("ldr") and i.op_str.startswith("sl,")]
    return {"slot": slot, "literal_del_pool": literal, "carga_sl": lee_sl,
            "global": slot, "objeto": f"*({slot:#x})"}


def desempaquetador(datos: bytes | None = None) -> list[tuple[int, int, str]]:
    """Los tres traslados `blob+… → estado+…` del desempaquetador, leídos de los bytes.

    Devuelve [(origen_en_el_blob, destino_en_el_estado, instrucción)] en el orden del código.
    """
    datos = _bin() if datos is None else datos
    cargas: dict[str, int] = {}
    fuera = []
    for i in _insns(datos, 0x437B0AF6, 0x2A):
        if i.mnemonic == "ldrh.w":                       # ldrh.w rX, [r6, #origen]
            m = re.search(r"(r\d+), \[r6, #(0x[0-9a-f]+)\]", i.op_str)
            if m:
                cargas[m.group(1)] = int(m.group(2), 0)
        elif i.mnemonic == "strh.w":                     # strh.w rX, [r4, #destino]
            m = re.search(r"(r\d+), \[r4, #(0x[0-9a-f]+)\]", i.op_str)
            if m and m.group(1) in cargas:
                fuera.append((cargas.pop(m.group(1)), int(m.group(2), 0)))
    return fuera


def sonda() -> list[tuple[int, int, int, int, int]]:
    """Unicorn sobre los bytes reales: (valor de +0x5a, out[0], out[1], out[2], out[3]).

    `out[2]` = lado ISO en Q8.8 (`0x100` = 1 EV, 0 = ISO 100); `[+0x5a]` es el suelo complementado, así que
    subirlo sube el ISO (`out[2]` monótono no decreciente).
    """
    import ae_pair_437b061c as A

    filas = []
    for v in (0x0000, 0x0400, 0x0500, 0x0600, 0x0700, 0x0900, 0x0C00):
        out = A.par(0x1600, 0x1000, 0x1000, cfg={"ae": {0x5A: v}})
        filas.append((v, *out))
    return filas


def ids_del_volcado(ruta: Path = DUMP_BACKUP) -> dict[int, bytes]:
    """{id: bytes} del `Backup.bin` de la cámara (sin la suma de control: la valida `pmca`)."""
    sys.path[:0] = [str(ROOT / "references/pmca")]
    from pmca.backup import BackupFile

    b = BackupFile(io.BytesIO(ruta.read_bytes()))
    return {i: bytes(p.data) for i, p in b.listProperties()}


def literales(ident: int, arboles=ARBOLES, avcam: Path = AVCAM) -> list[str]:
    """Ficheros que nombran el id como palabra de 32 bits (código que lo usa con número fijo)."""
    pat = struct.pack("<I", ident)
    fuera, av = [], avcam.read_bytes()
    if (i := av.find(pat)) >= 0:
        fuera.append(f"{avcam.name}@{i:#x}")
    for arbol in arboles:
        if not arbol.is_dir():
            continue
        for f in sorted(arbol.rglob("*")):
            if f.is_file() and (i := f.read_bytes().find(pat)) >= 0:
                fuera.append(f"{f.relative_to(ROOT)}@{i:#x}")
    return fuera


def indice_literales(desde: int = 0x1070000, hasta: int = 0x1070400, arboles=ARBOLES,
                     avcam: Path = AVCAM) -> dict[int, list[str]]:
    """Igual que `literales` pero en **una pasada** por fichero: {id: [ficheros]}. `desde`/`hasta` tienen que
    caber en la misma página de 0x100 (`0x1070000…0x10703ff`); es lo que necesita el barrido y evita leer
    los 2,8 GB del `/usr` una vez por id."""
    assert desde >> 16 == (hasta - 1) >> 16, "el rango tiene que caber en una página de 0x10000"
    alto = (desde >> 16) & 0xFF                          # byte 2 y 3 de la palabra: fijos
    medio = (desde >> 8) & 0xFF
    forma = rb"[\x00-\xff][\x%02x-\x%02x]%s%s" % (medio, ((hasta - 1) >> 8) & 0xFF,
                                                  bytes([alto]), bytes([(desde >> 24) & 0xFF]))
    pat = re.compile(forma)
    fuera: dict[int, list[str]] = {}
    ficheros = [avcam] if avcam.is_file() else []
    for arbol in arboles:
        if arbol.is_dir():
            ficheros += [f for f in sorted(arbol.rglob("*")) if f.is_file()]
    for f in ficheros:
        try:
            datos = f.read_bytes()
        except OSError:
            continue
        for m in pat.finditer(datos):
            w = int.from_bytes(m.group(), "little")
            if desde <= w < hasta:
                fuera.setdefault(w, []).append(f"{f.name}@{m.start():#x}")
    return fuera


def clasifica(ident: int, prop: dict[int, bytes], lit) -> dict:
    """¿Sirve este id para guardar el máximo del rango ISO AUTO? Criterio y motivo.

    Un id sirve si existe, tiene 1–2 B, su valor cabe en el espacio de código/`enum` del ISO
    (`0x00…0x2c` código de la tabla de av-cam, `0x0f…0x2f`/`0x50…0x58` `WRAPPER_ISO`) y **alguien lo nombra**
    (literal de 32 bits): un ajuste del usuario siempre tiene quien lo lea.
    """
    v = prop.get(ident)
    if v is None:
        return {"apto": False, "motivo": "no existe en el volcado"}
    if len(v) > 2:
        return {"apto": False, "motivo": f"{len(v)} B"}
    n = int.from_bytes(v, "little")
    en_rango = n <= 0x2C or 0x0F <= n <= 0x2F or 0x50 <= n <= 0x58
    lits = lit(ident)
    if not en_rango:
        return {"apto": False, "motivo": f"valor {n:#06x} fuera del espacio ISO"}
    if not lits:
        return {"apto": False, "motivo": f"valor {n:#06x} con forma de ISO pero sin literal"}
    return {"apto": True, "motivo": f"{len(v)} B = {n:#06x} (forma de ISO) y nombrado por {len(lits)} fichero(s)",
            "literales": lits}


def barrido_ids(desde: int = 0x1070000, hasta: int = 0x1070400) -> dict[int, dict]:
    """Ids de la página con forma de ajuste ISO: valor en el espacio del ISO **y** con literal de 32 bits."""
    prop = ids_del_volcado()
    idx = indice_literales(desde, hasta)
    fuera = {}
    for ident in range(desde, hasta):
        c = clasifica(ident, prop, lambda i: idx.get(i, []))
        if c["apto"]:
            fuera[ident] = c
    return fuera


def ram(carpeta: str = "build/emu/SA4/f5iso") -> dict:
    """Lee `*(0x43eae26c)` y su bloque en la RAM de la NAND sellada (un QEMU, ~3 min; `with bloqueo()`).

    Con la AE parada el objeto está **sin inicializar**: lo que sale no es un rango ISO. Es la medida que
    cierra la vía del emulador (informe §4). Necesita el árbol del emulador montado.
    """
    sys.path[:0] = [str(ROOT / "build/emu425"), str(ROOT / "scripts/emu")]
    from harness import Camara, bloqueo

    salida = ROOT / "build/f5-iso"
    salida.mkdir(parents=True, exist_ok=True)
    d: dict = {}
    with bloqueo(), Camara(ROOT / carpeta, sd=False) as c:
        try:
            c.listo()
            d["pantalla"] = c.pantalla_final
            ptr = struct.unpack("<I", c.memoria(AE_GLOBAL + 0x40000000, 4))[0]
            d["ae_ptr"] = f"{ptr:#x}"
            if not 0x43000000 < ptr < 0x44000000:
                d["error"] = "*(0x43eae26c) no apunta a un VA de av-cam"
                return d
            est = c.memoria(ptr + 0x40000000, 0x200)
            (salida / "ae.bin").write_bytes(est)
            d["campos"] = {f"+{o:#04x}": f"{struct.unpack_from('<H', est, o)[0]:#06x}"
                           for o in (0x38, 0x3A, 0x4C, 0x4E, 0x58, 0x5A, 0x5C, 0x15E, 0x164)}
            c.captura("00-disparo.png")
        finally:
            c.apaga()
    (salida / "sonda.json").write_text(__import__("json").dumps(d, indent=1, ensure_ascii=False))
    return d


def main(argv: list[str]) -> int:
    if "--ram" in argv:
        d = ram()
        print(__import__("json").dumps(d, indent=1, ensure_ascii=False))
        return 0
    if "--sonda" in argv:
        print("  +0x5a    out[0]  out[1]  out[2]  out[3]   (out[2] = lado ISO, 0x100 = 1 EV)")
        for v, o0, o1, o2, o3 in sonda():
            print(f"  {v:#06x}  {o0:#06x}  {o1:#06x}  {o2:#06x}  {o3:#06x}")
        return 0
    if "--barrido" in argv:
        prop = ids_del_volcado()
        filas = barrido_ids()
        bajos = {i: v for i, v in prop.items() if len(v) <= 2 and int.from_bytes(v, "little") and 0x1070000 <= i < 0x1070400}
        print(f"propiedades del volcado: {len(prop)}")
        print(f"ids 0x1070000…0x10703ff con 1–2 B y valor ≠ 0: {len(bajos)}")
        print(f"de ellos, con valor de 1 B (forma de código) y nombrados: {sum(1 for v in bajos.values() if len(v) == 1)}"
              f"  ·  la condición «forma de ISO + literal» la cumplen {len(filas)} ⇒ **no discrimina**")
        print("  (el espacio de código del ISO solapa con cientos de enumeraciones pequeñas de libObj:")
        print("   el id del máximo del rango hay que fijarlo por CAMBIO, con volcado antes/después)")
        for ident, f in sorted(filas.items())[:8]:
            print(f"  {ident:#09x}  {f['motivo']}")
            for lit in f["literales"][:2]:
                print(f"      {lit}")
        return 0
    print(f"estado de la AE: {estado_ae()}")
    print("campos que lee la decisión:")
    for off, sitios in sorted(campos_leidos().items()):
        print(f"  +{off:#04x}  {PAPEL.get(off, '¿?'):52s} {[hex(s) for s in sitios]}")
    print("desempaquetador (blob → estado):", [(hex(a), hex(b)) for a, b in desempaquetador()])
    print("veredicto: el bloque de la AE sólo tiene MÍNIMO de ISO (+0x58 directo, +0x5a complementado);"
          " ningún campo actúa de máximo del rango ⇒ el máximo del usuario no se lee aquí")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
