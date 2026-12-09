"""G57 / F2 — la serie de Focus Bracket se dispara sola desde la cámara: un pulso del disparador = N tomas con el enfoque movido entre ellas.

Hasta el 4.27 el parche de Focus Bracket solo vivía en `av-cam` (`focus_bracket_patch.py`): movía el enfoque tras cada captura, pero **nadie pedía la
segunda captura**, así que un pulso daba una foto. Este módulo añade el motor que falta en `libObj` y lo hace con la maquinaria de fábrica del
autodisparador, no con código nuevo de temporización.

Cadena verificada en bytes de `libObj.so` (VA = offset; 3.21 del `.dat` y el `/usr` del 4.25 son idénticos en los tres sitios):

1. `0x67DBF0` es el manejador de la petición de captura del disparador (`+0x318` estado, `+0x1a4` REPEAT, `+0x1a0` periodo del tick, `+0x1b4` estado de la
   cuenta, `+0x1b8` acumulado, `+0x1bc` retardo, `+0x268` tabla del temporizador del modelo). Con el autodisparador en «sin autodisparador»
   (`[+0x19c] == 2`) dispara ya: `mov r0, r4` + `bl 0x67b4b0` en **0x67DD50** y **0x67DD58** (dos variantes del parámetro `[r7+0x40]`).
2. `0x67B4B0` emite la orden `0x3100:0x750a` (captura) con `0x132374(this, …)`, es decir **registra al propio objeto para el CMP** de esa orden.
3. El CMP llega a `0x66DE44` (`[msg+0x34]` = `0x9502`): si el resultado es `0xf000` y `[+0x1b4] == 1`, deja `[+0x1b8] = 0` y **rearma el tick** del
   temporizador del modelo con `0x131F28(this, [+0x268], 0x5c, [+0x1a0])` en **0x66DF4E**.
4. El tick (evento `0x5c`, `0x67E234`) suma `[+0x1b8] += [+0x1a0]`; mientras `[+0x1bc] > [+0x1b8]` se rearma, y al alcanzarlo **vuelve a disparar**
   (`0x67E2F6`/`0x67E320` → `0x67b4b0`). Tras el disparo, si `[+0x1a4]` (REPEAT) ≠ 0 deja `[+0x1b8] = 0` y espera el CMP, que rearma otra vez.

Por tanto la serie completa — N tomas, una cada `[+0x1bc]` ms, sin PC en el bucle — **es una propiedad de datos de ese objeto**: basta con armarlo al
disparar y desarmarlo al llegar a N. Eso hacen las dos cuevas:

* `cueva_serie` (en los dos sitios de disparo inmediato): si «Focus Bracket» ≠ Off y no hay serie en curso, deja el objeto armado (REPEAT = 1, estado = 1,
  acumulado = 0, retardo = `ESPERA_MS`, tick = 100 ms) con el contador a 1 y **deja pasar el disparo original** (la primera toma sale al instante).
* `cueva_toma` (en el rearme de fin de toma): cuenta la toma; mientras queden tomas encadena el rearme de fábrica, y en la N-ésima restaura el objeto
  (REPEAT = 0, estado 0, contadores a 0) y **no rearma**: la serie acaba sola y la cámara queda como estaba.

Espera entre tomas: el movimiento de enfoque lo emite `av-cam` durante la codificación JPEG de la toma k (antes de su CMP), y la toma k+1 se pide
`ESPERA_MS` ms después de ese CMP; el objetivo tiene toda esa ventana para terminar el paso (el valor es un parámetro de diseño, ver `FOCUSSHIFT-UNIDADES`).

Excluyente con `scripts/g61/intervalo_patch.py` (mismo sitio de gancho `0x66DF4E` y mismo motor); `apply_bytes` falla si ya está parcheado.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import cfw_ajustes as cfw
from e25_24.thumb import b_w, bl

SRC = ROOT / "firmware/extracted/fw321/firmware.tar_unpacked/0700_part_image/dev/nflasha15_unpacked_unpacked/lib/libObj.so"

# --- sitios (bytes originales verificados también en build/cmp/t425/lib/libObj.so, el /usr del 4.25/4.27) -------------------------------
DISPARO = ((0x67DD50, bytes.fromhex("fdf7aefb")), (0x67DD58, bytes.fromhex("fdf7aafb")))   # `bl 0x67b4b0` (captura inmediata, sin autodisparador)
TOMA = (0x66DF4E, bytes.fromhex("c3f6ebf7"))                                               # `bl 0x131f28` (rearme del tick tras la toma)
DESTINO_DISPARO = 0x67B4B0      # emisor de `0x3100:0x750a` (registra el CMP del propio objeto)
DESTINO_REARME = 0x131F28       # temporizador del modelo: (this, [+0x268], 0x5c, ms)
FIN_TOMA = 0x66DF52             # continuación de fábrica tras el `bl` del rearme (salto al epílogo)

# --- hueco y celda ---------------------------------------------------------------------------------------------------------------
# D-43v: la cueva vive en `0x2648D8` (cuerpo muerto de 0x2534 B que da `hueco_libobj.py`, dentro del único `PT_LOAD`
# ejecutable). Su distancia de 4,3 MB a los sitios no rompe la rama: ese `PT_LOAD` tiene `p_vaddr == p_offset`
# (offset 0, vaddr 0, filesz 0xfca5a4), así que `VA(destino) − VA(sitio) = offset(destino) − offset(sitio)` y un `bl`
# calculado con desplazamientos de fichero acierta con cualquier base real. Lo que no es lineal es VA↔PA del invitado
# (páginas residentes por demanda, D-43w); por eso `comprueba_ramas()` exige el mismo segmento y `vaddr == offset`, y
# cuenta el alcance con el segmento (el rango que el cargador tiene que haber mapeado), no con la distancia.
MUERTA = (0x2648D8, 0x9D4)     # cuerpo muerto que espera el verificador (0x2648D8…0x2652AC)
CAVE, CAVE_FIN = 0x264ED8, 0x264ED8 + 0x200   # las dos cuevas, dentro de `MUERTA`
CELDA = 0x10E2C20                                      # cola de página del .bss (el .bss acaba en 0x10e2bd0; g61 usa 0x10e2c00)
# Celda: `+0` tomas hechas, `+4` N de la serie en curso, `+8` impactos en `cueva_serie`, `+12` fines de toma.
# Los dos últimos son monótonos: son la prueba externa de que la rama llega a la cueva (se leen de la RAM del invitado).
CELDA_ARMADOS, CELDA_FINES = CELDA + 8, CELDA + 12
ESPERA_MS = 600                                        # retardo entre tomas (parámetro de diseño: ventana del paso de enfoque)
TICK_MS = 100                                          # periodo del tick del autodisparador en el arranque (g60 §2)

BLX_BACKUP = "@@blx 0xdd5f4"    # lectura nativa de Backup(id, &out), como `pvt_ActionSetSelfTimerModefromBackup` (0x688684)


def _blx(addr: int, target: int) -> bytes:
    """`blx target` (Thumb-2 T2, destino ARM alineado a 4)."""
    off = target - ((addr + 4) & ~3)
    s, i1, i2 = (off >> 24) & 1, (off >> 23) & 1, (off >> 22) & 1
    hw1 = 0xF000 | (s << 10) | ((off >> 12) & 0x3FF)
    hw2 = 0xC000 | ((1 - (i1 ^ s)) << 13) | ((1 - (i2 ^ s)) << 11) | (((off >> 2) & 0x3FF) << 1)
    return hw1.to_bytes(2, "little") + hw2.to_bytes(2, "little")


def _ens(asm: str, va: int) -> bytes:
    """Ensambla con Keystone; las ramas `@@bl|blx|b.w 0xDEST` se codifican aparte (marcador de 4 B y parche posterior).

    Keystone codifica las ramas a destino absoluto con +2 cuando conoce la VA: las escribe `e25_24.thumb`, y el test las comprueba con Capstone.
    """
    marcas: list[tuple[str, int]] = []

    def rep(m):
        marcas.append((m.group(1), int(m.group(2), 16)))
        return f".word {0xA5A50000 + len(marcas) - 1:#x}"

    asm = re.sub(r"@@(blx|bl|b\.w) (0x[0-9a-fA-F]+)", rep, asm)
    code = cfw.ensamblar(asm, va)
    for k, (tipo, destino) in enumerate(marcas):
        m = (0xA5A50000 + k).to_bytes(4, "little")
        pos = code.find(m)
        assert pos >= 0 and pos % 2 == 0 and code.count(m) == 1, (tipo, hex(destino))
        code = code[:pos] + {"bl": bl, "b.w": b_w, "blx": _blx}[tipo](va + pos, destino) + code[pos + 4:]
    return code


def _base(entrada: int) -> str:
    """Deja en `r6` la **base** del módulo (la VA donde el cargador lo puso), sin suponerla.

    `mov r6, pc` da la VA de ejecución de esa instrucción + 4 (Thumb), y como es la primera de
    la cueva, restando la VA de ensamblado (`entrada`) sale la base.  Sin esto la celda se
    direcciona con el **desplazamiento del fichero** (`0x10E2C20`) y el invitado se sale de su
    mapa en cuanto el módulo no está en 0: medido en QEMU el 09-12-2026 con base `0x0590F000`
    (`build/emu435/serie435p/watch-caliente.txt`), la cueva se corta en `0x264EE4`
    (`ldr r1,[r0,#8]` con `r0 = 0x010E2C20`), la captura queda en `S2REQ high` = 1 y
    `EXP_READY high` = 0, y no sale ningún JPEG.

    `r6` es callee-saved y sobrevive al `blx` del PLT que lee el Backup; `r12` es de usar y
    tirar (el ABI no lo conserva), así que sirve de raspón antes del `push`.
    """
    return f"""
        mov r6, pc
        subs r6, #4
        movw r12, #({entrada} & 0xFFFF)
        movt r12, #({entrada >> 16} & 0xFFFF)
        sub.w r6, r6, r12
    """


def _celda() -> str:
    """Carga en r0 la celda (`r6` = base del módulo): tomas en `+0`, N en `+4`, contadores en `+8`/`+12`."""
    return f"""
        movw r0, #{CELDA & 0xFFFF:#x}
        movt r0, #{CELDA >> 16:#x}
        add r0, r6, r0
    """


def _cuenta(desplazamiento: int, registro: str = "r1") -> str:
    """Suma uno al contador monótono de la celda que está en `desplazamiento`; `r0` trae la celda."""
    return f"""
        ldr {registro}, [r0, #{desplazamiento:#x}]
        adds {registro}, #1
        str {registro}, [r0, #{desplazamiento:#x}]
    """


def cueva_serie_bytes() -> bytes:
    """Armado de la serie en el disparo inmediato: una sola vez por pulsación, y deja pasar el disparo original (1.ª toma al instante).

    Celda: `+0` tomas hechas, `+4` N de la serie en curso (0 = no hay serie). Con N en la celda y el objeto armado (REPEAT ≠ 0) no vuelve a armar,
    así que un segundo disparo durante la serie no la reinicia; si el objeto está en reposo, la N es de una serie cortada y se arma una nueva.
    `+8` cuenta las entradas: es el impacto en la cueva que se lee desde fuera, en la RAM del invitado.
    """
    asm = f"""
        {_base(CAVE)}
        push {{r0, r1, r2, r3, r6, lr}}
        {_celda()}
        {_cuenta(8)}
        {cfw.leer_asm(cfw.POR_ID["fb_n"], "fn", BLX_BACKUP)}
        cbz r0, fin_fs
        mov r12, r0
        {_celda()}
        ldr r1, [r0, #4]
        cbz r1, arma_fs
        ldr.w r1, [r4, #0x1a4]
        cbnz r1, fin_fs
    arma_fs:
        movs r1, #1
        str.w r1, [r4, #0x1a4]
        str.w r1, [r4, #0x1b4]
        movs r1, #0
        str r1, [r0]
        str.w r1, [r4, #0x1b8]
        movw r1, #{ESPERA_MS:#x}
        str.w r1, [r4, #0x1bc]
        mov.w r1, #{TICK_MS:#x}
        str.w r1, [r4, #0x1a0]
        str.w r12, [r0, #4]
    fin_fs:
        pop {{r0, r1, r2, r3, r6, lr}}
        @@b.w {DESTINO_DISPARO:#x}
    """
    return asm


def cueva_toma_bytes(entrada: int) -> bytes:
    """Fin de toma: cuenta, encadena el rearme de fábrica mientras queden tomas y desarma al llegar a N.

    Sin serie en curso (`+4` = 0) no toca nada: el rearme de fábrica sigue igual. La N sale de la celda, no del Backup, para que la serie no
    cambie si se toca el ajuste a mitad.
    """
    asm = f"""
        {_base(entrada)}
        push {{r0, r1, r2, r3, r5, r6, lr}}
        {_celda()}
        {_cuenta(12)}
        ldr r5, [r0, #4]
        cbz r5, seg_t
        ldr r1, [r0]
        adds r1, #1
        str r1, [r0]
        cmp r1, r5
        blo.w seg_t
        movs r1, #0
        str r1, [r0]
        str r1, [r0, #4]
        str.w r1, [r4, #0x1a4]
        str.w r1, [r4, #0x1b4]
        str.w r1, [r4, #0x1b8]
        str.w r1, [r4, #0x1bc]
        str.w r1, [r4, #0x1c8]
        mov.w r1, #{TICK_MS:#x}
        str.w r1, [r4, #0x1a0]
        pop {{r0, r1, r2, r3, r5, r6}}
        pop {{pc}}
    seg_t:
        pop {{r0, r1, r2, r3, r5, r6}}
        @@b.w {DESTINO_REARME:#x}
    """
    return asm


def piezas() -> dict[int, bytes]:
    """{VA: código} de las cuevas, colocadas seguidas desde `CAVE` (alineadas a 4).

    La segunda se ensambla **después** de saber cuánto ocupa la primera: su prólogo calcula la
    base del módulo con su propia VA (`_base(entrada)`), así que necesita conocerla.
    """
    fuera = {}
    va = CAVE
    code = _ens(cueva_serie_bytes(), va)
    fuera[va] = code
    va = (va + len(code) + 3) & ~3
    code = _ens(cueva_toma_bytes(va), va)
    fuera[va] = code
    va += len(code)
    assert va <= CAVE_FIN, hex(va)
    return fuera


def apply_bytes(data: bytes) -> bytes:
    """Instala las dos cuevas y cambia los tres `bl` por los ganchos sobre los bytes originales de `libObj.so`."""
    for a, b in DISPARO:
        if data[a:a + len(b)] != b:
            raise ValueError(f"el sitio de disparo {a:#x} no es el original (¿ya parcheado? ¿g61?)")
    a, b = TOMA
    if data[a:a + len(b)] != b:
        raise ValueError(f"el sitio de fin de toma {a:#x} no es el original (¿intervalo de g61?)")
    a, b = PUERTA_109
    if data[a:a + len(b)] != b:
        raise ValueError(f"la puerta de la 0x109 {a:#x} no es la de fábrica (¿ya parcheada?)")
    if not (MUERTA[0] <= CAVE and CAVE_FIN <= MUERTA[0] + MUERTA[1]):
        raise ValueError(f"la cueva se sale del cuerpo de la función muerta {MUERTA[0]:#x}")
    if CELDA + 16 > 0x10E3000:                      # la página del .bss se mapea hasta 0x10e3000 (g61 §3)
        raise ValueError("la celda no cabe en la página del .bss")
    out = bytearray(data)
    for va, code in piezas().items():
        out[va:va + len(code)] = code
    for a, _ in DISPARO:
        out[a:a + 4] = bl(a, CAVE)
    out[TOMA[0]:TOMA[0] + 4] = bl(TOMA[0], TOMA_VA())
    out[PUERTA_109[0]:PUERTA_109[0] + len(PUERTA_109_SALTO)] = PUERTA_109_SALTO
    fuera = bytes(out)
    comprueba_ramas(fuera)                     # D-43v: no se entrega una imagen cuya rama no caiga en la cueva
    return fuera


def TOMA_VA() -> int:
    """VA de la cueva de fin de toma (la segunda pieza)."""
    vas = sorted(piezas())
    return vas[1]


def comprueba_ramas(img: bytes) -> dict:
    """Comprueba **sobre los bytes** que cada gancho cae en su cueva y que la rama relativa vale en el invitado.

    Un `bl` Thumb codifica un desplazamiento relativo, así que da igual dónde cargue el módulo **siempre que**
    el sitio y la cueva estén en el mismo `PT_LOAD` y ese segmento tenga `p_vaddr == p_offset` (el `libObj` de
    la 3.21 lo cumple: `.text` vive en el `LOAD` R E que empieza en 0 en las dos columnas). Si no se cumple,
    la rama aterrizaría en otro sitio con una base real y la serie no se ejecutaría nunca: es la comprobación
    que faltaba cuando D-43v se apuntó como «la imagen no es lineal».

    Devuelve `{"ok": True, "ramas": [...]}`; lanza `ValueError` con el motivo en el mensaje.
    """
    import capstone
    import hueco_libobj as H

    md = capstone.Cs(capstone.ARCH_ARM if hasattr(capstone, "ARCH_ARM") else capstone.CS_ARCH_ARM,
                     capstone.CS_MODE_THUMB)
    esperado = {a: CAVE for a, _ in DISPARO} | {TOMA[0]: TOMA_VA()}
    cuevas = piezas()
    ramas = []
    for sitio, destino in esperado.items():
        (ins,) = list(md.disasm(img[sitio:sitio + 4], sitio))
        if ins.mnemonic != "bl":
            raise ValueError(f"el sitio {sitio:#x} no es un bl: {ins.mnemonic} {ins.op_str}")
        real = int(ins.op_str.lstrip("#"), 16)
        if real not in cuevas:
            raise ValueError(f"la rama de {sitio:#x} no cae en ninguna cueva: {real:#x}")
        if real != destino:
            raise ValueError(f"la rama de {sitio:#x} va a {real:#x} y no a {destino:#x}")
        seg_sitio = H.segmento_de(img, sitio)
        seg_cueva = H.segmento_de(img, real)
        if seg_sitio is None or seg_cueva is None or seg_sitio != seg_cueva:
            raise ValueError(f"la cueva de {sitio:#x} no está en el mismo segmento: "
                             f"{seg_sitio} frente a {seg_cueva}")
        if seg_sitio.vaddr != seg_sitio.offset:
            raise ValueError(f"el segmento de {sitio:#x} no tiene vaddr == offset ({seg_sitio}), "
                             "la rama relativa no valdría con una base real")
        if img[real:real + len(cuevas[real])] != cuevas[real]:
            raise ValueError(f"los bytes de la cueva {real:#x} no son los que se instalan")
        ramas.append({"sitio": sitio, "destino": real, "segmento": seg_sitio})
    return {"ok": True, "ramas": ramas}


def emular(img: bytes, n: int, base: int = 0):
    """Emula el motor real sobre los bytes parcheados: (disparos, rearmes, objeto final, celda final).

    `base` es la VA donde se carga el módulo.  Con `base=0` el fichero vale como imagen, que es
    lo cómodo para mirar la lógica; la prueba que mira la **dirección de la celda** usa una base
    real (`0x0590F000`, la medida en QEMU), porque un `movw/movt` absoluto sólo acierta con base 0.

    `n` es el valor de «Focus Bracket» (N de tomas; 0 = Off). El byte del Backup es el índice de la opción, así que se traduce con la tabla de
    `cfw_ajustes` (un byte fuera de tabla —fila 200— equivale a Off, como en la cámara). Se emula la pulsación (cueva de serie) y luego hasta 12 fines de toma seguidos,
    encadenando el rearme como hace el CMP de fábrica; se anota en qué punto deja de rearmar: N tomas ⇒ N−1 rearmes y el disparo de la pulsación.
    """
    from unicorn import UC_ARCH_ARM, UC_HOOK_CODE, UC_MODE_THUMB, Uc, UcError
    from unicorn.arm_const import (
        UC_ARM_REG_CPSR,
        UC_ARM_REG_LR,
        UC_ARM_REG_PC,
        UC_ARM_REG_R0,
        UC_ARM_REG_R1,
        UC_ARM_REG_R2,
        UC_ARM_REG_R3,
        UC_ARM_REG_R4,
        UC_ARM_REG_SP,
    )

    obj, pila = 0x20000000, 0x10000000
    mu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    mu.mem_map(base, (len(img) + 0xFFF) & ~0xFFF)
    mu.mem_write(base, img)
    mu.mem_map(obj, 0x1000)
    mu.mem_map(pila, 0x10000)
    mu.mem_map(base + 0x10E2000, 0x2000)   # cola de página del .bss (en el fichero no existe)
    for off, val in ((0x1A0, 0x3E8), (0x1A4, 0), (0x1B4, 0), (0x1B8, 0xDEAD), (0x1BC, 0), (0x1C8, 1), (0x268, 0x12345)):
        mu.mem_write(obj + off, val.to_bytes(4, "little"))   # centinelas: la cueva los pisa al armar y al desarmar
    valores = [v for _, v in cfw.POR_ID["fb_n"].opciones]
    idx = valores.index(n) if n in valores else 200          # la UI guarda el índice de la opción
    disparos, rearmes = [], []

    def vuelve(uc, destino):
        uc.reg_write(UC_ARM_REG_PC, destino & ~1)
        cpsr = uc.reg_read(UC_ARM_REG_CPSR)
        uc.reg_write(UC_ARM_REG_CPSR, (cpsr | 0x20) if destino & 1 else (cpsr & ~0x20))

    def code(uc, addr, size, _):
        if addr == base + 0xDD5F4:              # Backup(id, &out): escribe el byte y vuelve (PLT en ARM)
            uc.mem_write(uc.reg_read(UC_ARM_REG_R1), bytes([idx]))
            vuelve(uc, uc.reg_read(UC_ARM_REG_LR))
        elif addr == base + DESTINO_DISPARO:    # emisor de `0x3100:0x750a`
            disparos.append(addr)
            uc.emu_stop()
        elif addr == base + DESTINO_REARME:     # temporizador del modelo: rearme de fábrica
            rearmes.append((uc.reg_read(UC_ARM_REG_R2), uc.reg_read(UC_ARM_REG_R3)))
            uc.emu_stop()
        elif addr == base + FIN_TOMA:           # vuelve a la continuación de fábrica sin rearmar: fin de la serie
            rearmes.append("fin")
            uc.emu_stop()
    for a in (0xDD5F4, DESTINO_DISPARO, DESTINO_REARME, FIN_TOMA):
        mu.hook_add(UC_HOOK_CODE, code, begin=base + a, end=base + a)

    def corre(pc, lr):
        mu.reg_write(UC_ARM_REG_SP, pila + 0x8000)
        mu.reg_write(UC_ARM_REG_R0, obj)
        mu.reg_write(UC_ARM_REG_R4, obj)
        mu.reg_write(UC_ARM_REG_R1, 0x12345)
        mu.reg_write(UC_ARM_REG_R2, 0x5C)                                    # evento 0x5c (tick del autodisparador)
        mu.reg_write(UC_ARM_REG_R3, int.from_bytes(mu.mem_read(obj + 0x1A0, 4), "little"))   # periodo del tick, como el llamante real
        mu.reg_write(UC_ARM_REG_LR, lr | 1)
        try:
            mu.emu_start(pc | 1, 0, count=200000)
        except UcError as e:                    # una cueva que se sale es un fallo del parche, no del test
            raise AssertionError(f"la cueva se salió de su flujo en {pc:#x}: {e}") from e

    corre(base + CAVE, base + DISPARO[0][0] + 4)
    vueltas = n + 2 if (n and n in valores) else 12   # N tomas ⇒ N CMP: N−1 rearmes y el «fin» en el último
    for _ in range(vueltas):
        if rearmes and rearmes[-1] == "fin":
            break
        corre(base + TOMA_VA(), base + FIN_TOMA)
    leer = lambda off: int.from_bytes(mu.mem_read(obj + off, 4), "little")
    estado = {hex(o): leer(o) for o in (0x1A0, 0x1A4, 0x1B4, 0x1B8, 0x1BC, 0x1C8)}
    celda = [int.from_bytes(mu.mem_read(base + CELDA + o, 4), "little") for o in (0, 4, 8, 12)]
    return disparos, rearmes, estado, celda


DISPARO_INI = 0x67DD4E      # `mov r0, r4` inmediatamente antes del `bl` de disparo inmediato


def emular_pulsacion(img: bytes, n: int, celda: tuple[int, int] = (0, 0), objeto: dict[int, int] | None = None,
                      base: int = 0):
    """Emula los dos bytes de fábrica del sitio de disparo (`0x67dd4e`: `mov r0, r4` + `bl`) y devuelve (objeto, celda) al llegar al emisor.

    Funciona igual con la imagen original (el `bl` va directo a `0x67b4b0`: una sola toma y el autodisparador sin armar) que con la parcheada
    (el `bl` pasa por la cueva, que arma la serie). `n` es el N del ajuste «Focus Bracket»; `celda` y `objeto` fijan el estado previo.
    """
    from unicorn import UC_ARCH_ARM, UC_HOOK_CODE, UC_MODE_THUMB, Uc
    from unicorn.arm_const import (
        UC_ARM_REG_CPSR,
        UC_ARM_REG_LR,
        UC_ARM_REG_PC,
        UC_ARM_REG_R1,
        UC_ARM_REG_R4,
        UC_ARM_REG_SP,
    )

    obj, pila = 0x20000000, 0x10000000
    mu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    mu.mem_map(base, (len(img) + 0xFFF) & ~0xFFF)
    mu.mem_write(base, img)
    mu.mem_map(obj, 0x1000)
    mu.mem_map(pila, 0x10000)
    mu.mem_map(base + 0x10E2000, 0x2000)
    previo = {0x1A0: 0x3E8, 0x1A4: 0, 0x1B4: 0, 0x1B8: 0xDEAD, 0x1BC: 0, 0x1C8: 1, 0x268: 0x12345} | (objeto or {})
    for off, val in previo.items():
        mu.mem_write(obj + off, val.to_bytes(4, "little"))
    for k, val in enumerate(celda):
        mu.mem_write(base + CELDA + 4 * k, val.to_bytes(4, "little"))
    valores = [v for _, v in cfw.POR_ID["fb_n"].opciones]
    idx = valores.index(n) if n in valores else 200

    def code(uc, addr, size, _):
        if addr == base + 0xDD5F4:               # Backup(id, &out) en el PLT (ARM)
            uc.mem_write(uc.reg_read(UC_ARM_REG_R1), bytes([idx]))
            uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR) & ~1)
            uc.reg_write(UC_ARM_REG_CPSR, uc.reg_read(UC_ARM_REG_CPSR) | 0x20)
        elif addr == base + DESTINO_DISPARO:     # se para al llegar al emisor real
            uc.emu_stop()
    for a in (0xDD5F4, DESTINO_DISPARO):
        mu.hook_add(UC_HOOK_CODE, code, begin=base + a, end=base + a)
    mu.reg_write(UC_ARM_REG_SP, pila + 0x8000)
    mu.reg_write(UC_ARM_REG_R4, obj)
    mu.reg_write(UC_ARM_REG_LR, base + DISPARO[0][0] + 4 | 1)
    mu.emu_start(base + DISPARO_INI | 1, 0, count=200000)
    leer = lambda desp, off: int.from_bytes(mu.mem_read(desp + off, 4), "little")
    return ({hex(o): leer(obj, o) for o in (0x1A0, 0x1A4, 0x1B4, 0x1B8, 0x1BC, 0x1C8)},
            [leer(base + CELDA, o) for o in (0, 4, 8, 12)])


if __name__ == "__main__":
    orig = SRC.read_bytes()
    img = apply_bytes(orig)
    d, r, est, cel = emular(img, 0)
    assert d == [DESTINO_DISPARO], ("Off: la pulsación dispara igual (lo de fábrica)", d)
    assert est == {"0x1a0": 0x3E8, "0x1a4": 0, "0x1b4": 0, "0x1b8": 0xDEAD, "0x1bc": 0, "0x1c8": 1}, ("Off: objeto intacto", est)
    assert cel == [0, 0, 0, 0], ("Off", cel)
    assert r == [(0x5C, 0x3E8)] * 12, ("Off: el rearme de fábrica sigue intacto", r)
    for n in (3, 5, 30):
        d, r, est, cel = emular(img, n)
        assert d == [DESTINO_DISPARO], ("una pulsación = una primera toma", d)
        assert r == [(0x5C, TICK_MS)] * (n - 1) + ["fin"], (n, r)
        assert est == {"0x1a0": TICK_MS, "0x1a4": 0, "0x1b4": 0, "0x1b8": 0, "0x1bc": 0, "0x1c8": 0}, (n, est)
        assert cel == [0, 0, 1, n], ("una pulsación y n fines de toma", n, cel)
    print("OK")


# --- puerta de fábrica de `pvt_ActionExeCaptureStart` (0x67DBF0) -------------------------------------------------------------------
#
# El motor de serie se engancha en 0x67DD50/58, que están **dentro** de `pvt_ActionExeCaptureStart` y por debajo de cinco rechazos con retorno
# temprano. Los nombres y las líneas salen de los literales del propio binario (`ldr rX,[pc,#imm]` + `add rX,pc`, resueltos contra los bytes del
# 3.21; ver `reports/focus-bracket-puerta-0x109-20261209.md` §1) y de los `movw` de cada `cmp`:
#
#   0x67DC32 bl 0x42ac00(lista, 0x109)          → si la lectura falla: «Invalid ParamList», línea 0x16a, retorno
#   0x67DC5A cmp valor,#1 / bls                 → valor ≥ 2: «Invalid PARAMID_STS_SPINAL (state)», línea 0x16f, retorno
#   0x67DC7E cbz valor                          → valor == 1: «CapStart», línea 0x174, retorno   ← el informe del 4.32 decía 1 aquí
#   0x67DC9C bl 0x42ac00(lista, 0x265)          → si falla: «Invalid PARAMID_DATA_CAPTURE_KEY_TYPE», línea 0x182, retorno
#   0x67DCB8 valor de 0x265 ∈ {0,2,3}           → si no: «Error PARAMID_DATA_CAPTURE_KEY_TYPE», línea 0x182, retorno
#   0x67DCE8 [this+0x318] ∉ {3,4}               → si no: «Skip Capture Start!!», línea 0x18b, retorno
#   0x67DD1E [this+0xb2c] y [this+0xb2d] ≠ 0    → si no: «Skip Capture Start Dev» (0x67DF00), sin disparo
#   0x67DD32 [this+0x19c] == 2                  → si no: cuenta atrás del autodisparador (0x67DDE8)
#   0x67DD3A 0x265 == 3 → 0x67DD5E | == 2 → 0x67DD50 si [this+0xd0c]==0 | resto → 0x67DD58 (los dos sitios enganchados)
#
# Es decir: **un pulso solo llega a los ganchos si la lectura de 0x109 da 0**. Productor verificado de ese 0: `libScalarDaemon.so`
# `SystemEventIssuerCamera::captureStart` (0xE36DE, informe `analysis/functions/SystemEventIssuerCamera.captureStart.asm.txt`), que publica
# `SysParamList{0x109: 0}` con el evento `(3,7)`; `captureStop` (0xE3656) y los emisores (3,5)/(3,6)/(0xF2348) publican también 0 y **ninguno
# publica 1** en todo `/usr/lib`.
# La puerta de la `0x109`, abierta por el CFW (sesión N, 09-12-2026). Con **1** la función retorna por
# «CapStart» (línea `0x174`) **sin emitir** `0x3100:0x750a`: el único productor inmediato de esa orden
# (`0x67B4B0`, siete llamantes) está debajo, así que un 1 pegado en la `ParamList` deja el disparo mudo y
# sin diagnóstico. Y el 1 no tiene productor: los 981 `movw #0x109` de **todo** el firmware están barridos
# (`scripts/g57/propiedad_109.py --todo`) y los cinco publicadores de `libScalarDaemon` escriben 0.
# El caso 0 sigue pasando igual y el ≥2 sigue siendo «estado inválido» (lo corta el `bls` de `0x67DC5C`).
PUERTA_109 = (0x67DC7E, bytes.fromhex("3ab1"))      # `cbz r2, 0x67dc90` (valor == 0 → sigue a 0x265)
PUERTA_109_SALTO = bytes.fromhex("07e0")            # `b #0x67dc90` (Keystone, misma VA): quita el caso 1
STS_SPINAL = 0x109                  # PARAMID_STS_SPINAL: 0 = se puede disparar
CAPTURE_KEY_TYPE = 0x265            # PARAMID_DATA_CAPTURE_KEY_TYPE: 0, 2 o 3
LINEA_LECTURA_109 = 0x16A
LINEA_ESTADO_109 = 0x16F
LINEA_109_NO_CERO = 0x174
LINEA_265 = 0x182
LINEA_318 = 0x18B
LINEA_DESPUES_PUERTA = 0x20D       # cola común de fábrica (0x67DF92): «Skip Capture Start Dev» y otras salidas
LINEA_DESPUERTA_D0C = 0x20D        # 0x67DD4A → 0x67DF10, misma cola


def puerta(v109: int | None, v265: int | None, campo_318: int = 0, b2c: int = 1, b2d: int = 1, modo_19c: int = 2,
           d0c: int = 0, sin_puerta_109: bool = False) -> dict:
    """Réplica en Python del orden de rechazos de `pvt_ActionExeCaptureStart` (bytes del 3.21).

    `None` = la lectura del id falla (0x42AC00 devuelve 1). Devuelve `{"disparo": VA|None, "linea": int|None, "motivo": str}`:
    `linea` es la de fábrica del rechazo; `motivo` nombra el literal del binario. Con `sin_puerta_109`
    (el parche del CFW, `PUERTA_109`) el valor 1 ya no rechaza: se comporta como el 0.
    """
    if v109 is None:
        return {"disparo": None, "linea": LINEA_LECTURA_109, "motivo": "Invalid ParamList"}
    if v109 >= 2:
        return {"disparo": None, "linea": LINEA_ESTADO_109, "motivo": "Invalid PARAMID_STS_SPINAL (state)"}
    if v109 == 1 and not sin_puerta_109:
        return {"disparo": None, "linea": LINEA_109_NO_CERO, "motivo": "CapStart"}
    if v265 is None:                       # 0x67DCA0: si la lectura falla, el valor queda en 1 y **se salta** el filtro (0x67DCE8)
        v265, filtrado = 1, False
    else:
        filtrado = True
    if filtrado and v265 not in (0, 2, 3):
        return {"disparo": None, "linea": LINEA_265, "motivo": "Error PARAMID_DATA_CAPTURE_KEY_TYPE"}
    if campo_318 in (3, 4):
        return {"disparo": None, "linea": LINEA_318, "motivo": "Skip Capture Start!!"}
    if not b2c or not b2d:
        return {"disparo": None, "linea": LINEA_DESPUES_PUERTA, "motivo": "Skip Capture Start Dev"}
    if modo_19c != 2:
        return {"disparo": None, "linea": None, "motivo": "autodisparador: cuenta atrás (0x67DDE8)"}
    if v265 == 2 and d0c != 0:
        return {"disparo": None, "linea": LINEA_DESPUERTA_D0C, "motivo": "0x265=2 con [0xd0c] != 0 (0x67DF10)"}
    if v265 == 3:
        return {"disparo": None, "linea": None, "motivo": "0x265=3: rama de fábrica 0x67DD5E (no enganchada)"}
    return {"disparo": 0x67DD50 if (v265 == 2 and d0c == 0) else 0x67DD58, "linea": None, "motivo": "dispara"}


def emular_puerta(img: bytes, valores: dict[int, int], objeto: dict[int, int] | None = None) -> dict:
    """Ejecuta los **bytes reales** de `0x67DBF0` en Unicorn con las lecturas de ParamList cableadas y devuelve `puerta()` medido.

    Sustituye solo las funciones externas (constructores, lectores, loggers y el emisor `0x67B4B0`); las comparaciones, las ramas y los
    saltos son los del binario. `valores` es `{id: valor}` leído por `0x42AC00`; un id ausente hace que la lectura falle (devuelve 1),
    como el original. `objeto` fija los campos del objeto (`0x19C`, `0x318`, `0xb2c`, `0xb2d`, `0xd0c`, `0x268`).
    """
    from unicorn import UC_ARCH_ARM, UC_HOOK_CODE, UC_MODE_THUMB, Uc
    from unicorn.arm_const import (
        UC_ARM_REG_CPSR,
        UC_ARM_REG_LR,
        UC_ARM_REG_PC,
        UC_ARM_REG_R0,
        UC_ARM_REG_R1,
        UC_ARM_REG_R2,
        UC_ARM_REG_R4,
        UC_ARM_REG_SP,
    )

    obj, pila, lista = 0x20000000, 0x10000000, 0x30000000
    mu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    mu.mem_map(0, (len(img) + 0xFFF) & ~0xFFF)
    mu.mem_write(0, img)
    for base in (obj, lista, pila):
        mu.mem_map(base, 0x10000)
    campos = {0x19C: 2, 0x318: 0, 0xB2C: 1, 0xB2D: 1, 0xD0C: 0, 0x268: 0x12345} | (objeto or {})
    for off, val in campos.items():
        if off in (0xB2C, 0xB2D):
            mu.mem_write(obj + off, bytes([val]))
        else:
            mu.mem_write(obj + off, val.to_bytes(4, "little"))
    leidos: dict[int, int] = {}
    rechazo: dict = {}

    def vuelve(uc, valor: int | None = None) -> None:
        if valor is not None:
            uc.reg_write(UC_ARM_REG_R0, valor)
        destino = uc.reg_read(UC_ARM_REG_LR)
        uc.reg_write(UC_ARM_REG_PC, destino & ~1)
        cpsr = uc.reg_read(UC_ARM_REG_CPSR)
        uc.reg_write(UC_ARM_REG_CPSR, (cpsr | 0x20) if destino & 1 else (cpsr & ~0x20))

    mudas = {0x67A340, 0x67A276, 0x67A2AA, 0x67A2C4, 0x67A1E6, 0x42ABCC, 0x449E48, 0x67A208, 0x67D098, 0x67B610, 0x132374, 0x44A284}

    def code(uc, addr, size, _):
        if addr in (0x42AC00, 0x42AC90, 0x42AC24):        # lectura de la ParamList: (r0=envoltorio, r1=id, r2=&salida)
            ident = uc.reg_read(UC_ARM_REG_R1)
            if ident not in valores:
                vuelve(uc, 1)
                return
            valor = valores[ident]
            leidos[ident] = valor
            uc.mem_write(uc.reg_read(UC_ARM_REG_R2), valor.to_bytes(4, "little"))
            vuelve(uc, 0)
        elif addr == 0x13200A:                            # `this->[0x14]`: la lista que envuelve 0x42ABCC
            vuelve(uc, lista)
        elif addr == 0x68D302:                            # logger de rechazo: (this, línea, formato, …)
            rechazo["linea"] = uc.reg_read(UC_ARM_REG_R1)
            uc.emu_stop()
        # `bl` desde 0x67DD50 o 0x67DD58: se anota el **sitio**, no el destino. Con el parche de la
        # serie el destino es la cueva (`CAVE`) y sin él el emisor (`DESTINO_DISPARO`): los dos valen.
        elif addr in (DESTINO_DISPARO, CAVE):
            rechazo["disparo"] = (uc.reg_read(UC_ARM_REG_LR) & ~1) - 4
            uc.emu_stop()
        elif addr in mudas:
            vuelve(uc)
    for a in (0x42AC00, 0x42AC90, 0x42AC24, 0x13200A, 0x68D302, DESTINO_DISPARO, CAVE, *mudas):
        mu.hook_add(UC_HOOK_CODE, code, begin=a, end=a)
    mu.reg_write(UC_ARM_REG_SP, pila + 0x8000)
    mu.reg_write(UC_ARM_REG_R0, obj)
    mu.reg_write(UC_ARM_REG_R4, obj)
    mu.reg_write(UC_ARM_REG_LR, 0xDEAD0000)
    try:
        mu.emu_start(PUERTA_SITIO | 1, 0xDEAD0000, count=200000)
    except Exception as e:                                # una rama que se sale es un fallo del emulador, no del firmware
        raise AssertionError(f"la puerta se salió de su flujo: {e}") from e
    return {"disparo": rechazo.get("disparo"), "linea": rechazo.get("linea"), "motivo": ""}


PUERTA_SITIO = 0x67DBF0
