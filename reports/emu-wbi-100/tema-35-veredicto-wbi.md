# TEMA 35 — Criterio 3: `audita_wbi --veredicto` sin diferencias no explicadas y tabla causal 4.20 ↔ 4.11

30-11/01-12-2026 · programa EMU-WBI-100 · árbol de trabajo `$HOME/.cache/a6000-emu/ag35` (no usado: todo el tema es
lectura del PC) · sin cámara, sin SWD, sin QEMU.
Etiquetas: **MEDIDO** (ejecutado en este PC, con el comando y la salida) · **VERIFICADO EN BYTES** (fichero, offset,
tamaño, hash) · **INFERENCIA** (se deduce del código, se dice de dónde) · **HIPÓTESIS** (a probar y cómo).

## 0. Respuestas cortas

1. **Cámara, cinco capturas, 20 casillas: 0 diferencias sin explicar** (eran 3: el defecto de contexto del 4.16 venía
   con ACTLR, PRRR y los dos TTBR y el registro solo explicaba ACTLR). **MEDIDO**.
2. **La casilla del 4.13 no existía**: el paquete inicia BIS (no trae `WBI1`) y el bucle se saltaba su `boottime` y su
   `klog` de cámara, que sí se volcaron (207 mensajes). Ahora se comprueban. **MEDIDO**.
3. **Contraparte 4.11 del árbol: 1 sin explicar de 9 casillas, y es el `ACTLR`.** Es el sellado del 29-11
   (`arnes/rtc411`), con el mismo defecto ACTLR=0/PRRR/TTBRn del 4.16; el `PRRR`, los TTBRn, la RAM y los 36 módulos
   se explican como artefactos **de la contraparte**, pero el `ACTLR` se deja en rojo a propósito: es la palabra que la
   hace inservible y su recaptura es el pendiente.
4. **Contraparte 4.20 (30-11): 3 sin explicar de 5 casillas, y las tres son el defecto**: la cadena CAM-418 no está
   (`0/5` pasos) y el UDIF emulado no imprime `resume start/end` por dispositivo. No se han «explicado»: son el fallo.
5. **GIC `enable[5]`: 0xe0000403 en la cámara frente a 0xe0001c03 en el 4.19 y en el 4.20** (LDEC 171 y NANDC 172
   habilitados en el sellado del PC). Ahora es una casilla del veredicto, explicada por el tema 22 (parche 122).
   **VERIFICADO EN BYTES** (`gic_save`, VA `0x40393F80`, 154 palabras).
6. **Los códigos térmicos sellados del 4.20 ya son los de la cámara** (637/103/3,3,3/tipo 5): dejan de ser una
   diferencia 4.20↔4.11 y pasan a ser el *camino* que hay que vigilar (quién los reescribe al reanudar).

## 1. El comando único

```sh
# cámaras (5 capturas del repo) + contraparte del emulador, una sola pasada
.venv/bin/python scripts/wbi/audita_wbi.py --veredicto \
    --emulador ~/.cache/a6000-emu/ag20/verificacion-t20/emu \
    --json /tmp/veredicto-t35.json
#   salida 0  = 0 diferencias sin explicar
#   salida 1  = quedan (o algún parche de máquina no aplica)
#   salida 2  = no se pudo auditar
```

Hoy, con el árbol tal cual, ese comando sale **1** por dos motivos independientes: las 3 casillas del 4.20 (§2.3) y
`134-anillo-boottime-cargador.patch` (tema 21/28, `2 out of 5 hunks FAILED` sobre `sony_a6000.c`), que ya venía roto
de la pila de parches y no es de este tema.

Para las casillas que no necesitan emulador (todas las de cámara) basta `--veredicto --versiones 4.11,4.13,4.16,4.19,4.20`;
sale **0** con el diff de §3 (`20 casillas`, §2.1). Las tres pasadas se han lanzado por separado porque el host está a
~1–5 GB libres con otros agentes y un `--veredicto` de las cinco versiones **más** la contraparte se queda sin memoria
(mismo límite que midió el tema 20).

## 2. Matriz final

### 2.1 Cámaras (paquete del repo contra su propia captura) — **MEDIDO**

```
comprobación                        4.11            4.13            4.16            4.19            4.20
estático                              OK        SIN-WBI1        ESPERADA              OK              OK
boottime (cámara)                     OK              OK              OK              OK              OK
klog (cámara)                         OK              OK       SIN-DATOS              OK              OK
emulador                 SIN-CONTRAPARTE SIN-CONTRAPARTE SIN-CONTRAPARTE SIN-CONTRAPARTE SIN-CONTRAPARTE

SIN DIFERENCIAS NO EXPLICADAS: 0 diferencias sin explicar de 20 casillas
```

- 4.11, 4.19 y 4.20 estaban ya a 0 (tema 20); el 4.19 y el 4.20 se re-confirman hoy con la WBI de su propio DAT.
- **4.16**: 3 diferencias que el registro no casaba (`PRRR … con NOSn`, `TTBR0 …`, `TTBR1 …`). Son el mismo defecto de
  sellado que el `ACTLR 0x0` que ya estaba explicado (tema 13, §5b del informe de la escalera). Una sola entrada nueva
  las cubre; la firma de cuatro fallos está en el `assert` de `fallos_cpu`.
- **4.13**: no hay auditoría estática posible (`invl`, sin `WBI1`), pero su `boottime` (`bt-2.txt`, `MODE#12`) y su
  `klog` (`kl-2.bin`, 207 mensajes) **no se comprobaban**. Ahora sí: las dos casillas dicen OK.
- La fila `emulador` es todo lo que queda cuando no se pasa `--emulador`: no inventa diferencias.

### 2.2 Contraparte del 4.11 (sellado en el emulador el 29-11) — **MEDIDO**

```
comprobación                       4.11
estático                             OK
boottime (cámara)                    OK
klog (cámara)                        OK
estático (emulador)            ESPERADA
contexto de CPU                     DIF
GIC (enable[5])                ESPERADA
RAM                            ESPERADA
módulos (.data/.bss)           ESPERADA
respaldo LIRO                  ESPERADA

HAY DIFERENCIAS NO EXPLICADAS: 1 diferencias sin explicar de 9 casillas
DIF  [4.11] contexto de CPU: ACTLR: emulador 0x0 ≠ cámara 0x6041
```

Eran 7 diferencias sueltas; queda **una**, y es la que tiene que quedar. El resto son el **defecto de la contraparte**,
no del 4.11: PRRR `0xff0a81a8` y los dos TTBR con NOS (`0x8db3006a`, `0x8003406a` = la firma del 4.16), que además
arrastran `RAM` (7 747 páginas solo en la cámara) y los 36 módulos; y `cp_backup: 2 070 B distintos`, la copia de
**av-cam** que `liro.ko` escribe al suspender y restaura al reanudar (RAM de la sesión, no huella del sellado).
El `ACTLR` se deja **sin explicar a propósito**: es la palabra que hace inservible la contraparte (`SMP|FW` a cero) y
el test del tema 20 exige que siga siendo fallo duro; su cierre es volver a sellar el 4.11 en el emulador con la pila
actual (`completa.py escalera` + `vuelca`).

### 2.3 Contraparte del 4.20 (captura del emulador del 30-11) — **MEDIDO**

```
comprobación                       4.20
estático                             OK
boottime (cámara)                    OK
klog (cámara)                        OK
boottime (emulador)                 DIF
klog                                DIF

DIF  [4.20] boottime (emulador): cadena CAM-418 completa=False (0/5 pasos, factores []) y la cámara hace True
DIF  [4.20] klog: solo cámara: 5× UDIF: resume start: b-252
DIF  [4.20] klog: solo cámara: 5× UDIF: resume end: b-252

HAY DIFERENCIAS NO EXPLICADAS: 3 diferencias sin explicar de 5 casillas
```

De 13 a 3 sin tocar el diagnóstico: las diez que desaparecen son artefactos de **captura** del 30-11, cada una con su
motivo y su criterio de cierre en el registro (§3): `Loader3 None` (el anillo de boottime se borra al saltar de etapa,
ARNES-BOOTTIME), `Restarting tasks ... done.` partido por la vuelta del anillo, `WARMBOOT`/`Enabling non-boot CPUs`/
`CPU1 is up`/`CPU2 is up` que la captura del emulador ya no conserva, y los `… after N msecs` (tiempo de silicio).
Las tres que quedan **son el fallo**: la cadena de CAM-418 no llega a escribirse y el UDIF emulado no reanuda sus cinco
dispositivos (ni imprime `start`/`end`), que es la permisividad que ya inventarió el tema 19. **No se registran como
explicadas a propósito**: son las que el criterio 3 tiene que ver en rojo hasta que el emulador falle igual.

## 3. Diff propuesto para `audita_wbi.py` (es del tema 20; se aplica, se prueba y se revierte)

Siete cambios, todos con su prueba en `tests/test_emu_wbi_35_veredicto_wbi.py` (§3.2). Verificado aplicando el diff
sobre una copia del árbol con el resto de `scripts/` enlazado: **12 tests del tema 20 siguen en verde** y los 6 nuevos
también.

| # | qué | por qué |
|---|---|---|
| 1 | `gic()` lee `gic_save` (VA `0x40393F80`, 154 palabras) y devuelve `enable[5]` + si LDEC/NANDC están on | la diferencia más viva entre cámara y PC no tenía casilla; ahora el veredicto dice `0xe0000403` frente a `0xe0001c03` (tema 13/22) |
| 2 | casilla `GIC (enable[5])` en el veredicto, solo si hay contraparte y difiere | compara la palabra que cubre 160-191; no duplica el resto de la foto (153/154 iguales) |
| 3 | `matriz()` calcula el ancho de columna con el estado más largo | `SIN-CONTRAPARTE` (15) pisaba la columna siguiente y la tabla no se podía leer |
| 4 | la entrada del 4.16 cubre ACTLR **y** PRRR/NOSn **y** TTBRn/NOS | son cuatro palabras del mismo defecto de sellado (`cxd90014_cpu_suspend` del 29-11); antes quedaban 3 sueltas |
| 5 | entrada de `respaldo LIRO`/`cp_backup` | es RAM de av-cam de la sesión (clase «sesión» del criterio 3), 70 540 B distintos entre dos sellados |
| 6 | entradas de la contraparte del 4.11: `PRRR` y `cp_backup` (el `ACTLR` se deja en rojo) | la única contraparte del árbol es el sellado defectuoso del 29-11; se explica lo explicable y queda `DIF` la palabra que la invalida |
| 7 | un paquete BIS ya no se salta `boottime`/`klog` de cámara | laguna real: el 4.13 tenía captura y no se comprobaba |

```diff
--- a/scripts/wbi/audita_wbi.py
+++ b/scripts/wbi/audita_wbi.py
@@ -659,6 +659,8 @@
 
 
 SLEEP_SAVE_SP = 0x4005249C  # sleep_save_sp: PA del contexto que guarda cpu_suspend (se restaura al reanudar)
+GIC_SAVE, N_GIC = 0x40393F80, 154  # static struct gic_info gic_save (VA con PAGE_OFFSET; tema 13: cámara 153/154)
+ENABLE5 = 5  # gic_save.enable[5] cubre las IRQ 160-191: LDEC 171 y NANDC 172
 CTX = ("DACR", "CPACR", "TTBCR", "TTBR0", "TTBR1", "CONTEXTIDR", "TPIDRURW", "TPIDRURO", "TPIDRPRW", "PRRR", "NMRR",
        "SCTLR", "ACTLR")
 
@@ -668,6 +670,17 @@
     return {n: r.u(k + 4 * i) for i, n in enumerate(CTX)}
 
 
+def gic(r: Ram) -> dict[str, str]:
+    """La foto del GIC que viaja en la WBI: solo la palabra que distingue cámara y emulador (tema 13/22)."""
+    try:
+        palabras = struct.unpack(f"<{N_GIC}I", r.read(GIC_SAVE, 4 * N_GIC))
+    except Missing:
+        return {}  # la instantánea no guarda esa página: no hay foto del GIC que comparar
+    return {"enable[5]": f"{palabras[ENABLE5]:#010x}",
+            "ldec_nandc": f"LDEC/171={'on' if palabras[ENABLE5] >> 11 & 1 else 'off'} "
+                          f"NANDC/172={'on' if palabras[ENABLE5] >> 12 & 1 else 'off'}"}
+
+
 def fallos_cpu(c: dict[str, int]) -> list[str]:
     """Lo que el Cortex-A5 de la cámara no admite al reanudar (informe film-pb-1-wbi-escalera-emulada §5b): sin
     ACTLR.SMP|FW no hay coherencia y el kernel se cuelga tras Kernel Jump; NOS se lee a 0 (sin Outer Shareable)."""
@@ -724,7 +737,7 @@
                 "montajes": sorted((m["path"], m["dev"], m["fs"], m["ro"]) for m in mounts(r)),
                 "kernel": kernel(r, vml, Kernel()) if vml else {"resultado": "vmlinux.bin no está en el paquete"},
                 "printk": printk(r), "liro": liro(r, ZonaModulos(r, pgd)),
-                "contexto_cpu": {n: hex(v) for n, v in contexto_cpu(r).items()},
+                "contexto_cpu": {n: hex(v) for n, v in contexto_cpu(r).items()}, "gic": gic(r),
                 "modulos": modulos(r, pgd, fich, Kernel()), "procesos": lista, "hilos": hilos,
                 "ram": firma_ram(r), "modulos_datos": datos_modulos(r, pgd), **resumen}
 
@@ -1026,6 +1039,9 @@
     """Los cinco planos del criterio de éxito, cámara↔emulador: boottime, klog, RAM, módulos y contexto de CPU."""
     return {"contexto_cpu": {n: [a["contexto_cpu"][n], b["contexto_cpu"][n]]
                              for n in a["contexto_cpu"] if a["contexto_cpu"].get(n) != b["contexto_cpu"].get(n)},
+            "gic": [(f"enable[5]: emulador {b['gic']['enable[5]']} ({b['gic']['ldec_nandc']}) "
+                    f"≠ cámara {a['gic']['enable[5]']} ({a['gic']['ldec_nandc']})")]
+                   if a.get("gic", {}).get("enable[5]") != b.get("gic", {}).get("enable[5]") else [],
             "ram": compara_ram(a["ram"], b["ram"]),
             "modulos_datos": {n: {"aqui": a["modulos_datos"].get(n), "referencia": b["modulos_datos"].get(n)}
                               for n in sorted(a["modulos_datos"].keys() | b["modulos_datos"].keys())
@@ -1083,12 +1099,48 @@
     {"version": "*", "comprobacion": "módulos (.data/.bss)", "patron": r"^\w+: \{",
      "tema": 11, "motivo": "datos escribibles del módulo (mismo tamaño, contenido con punteros); su .text ya se "
                            "compara byte a byte contra el .ko en la casilla estático"},
-    {"version": "4.16", "comprobacion": "estático", "patron": r"ACTLR 0x0 sin SMP",
-     "tema": 13, "motivo": "el 4.16 sellado en el PC es DEFECTUOSO por diseño (ACTLR=0): la cámara se cuelga tras "
-                           "Kernel Jump; lo sustituye el 4.18 (informe escalera-emulada §5b)"},
+    {"version": "4.16", "comprobacion": "estático",
+     "patron": r"(ACTLR 0x0 sin SMP|PRRR 0x[0-9a-f]+ con NOSn|TTBR[01] 0x[0-9a-f]+ con NOS \(bit 5\))",
+     "tema": 13, "motivo": "el 4.16 sellado en el PC es DEFECTUOSO por diseño: el mismo `cxd90014_cpu_suspend` del "
+                           "29-11 dejó ACTLR=0 (sin SMP|FW), PRRR con NOSn y TTBRn con NOS (bit 5) — las cuatro "
+                           "palabras son el mismo defecto de sellado; la cámara se cuelga tras Kernel Jump y lo "
+                           "sustituye el 4.18 (informe escalera-emulada §5b)"},
+    {"version": "*", "comprobacion": "respaldo LIRO", "patron": r"^cp_backup:",
+     "tema": 6, "motivo": "`cp_backup` es la copia de av-cam que liro.ko escribe al suspender y restaura al reanudar: "
+                          "su contenido es RAM de la sesión (pila, montón y punteros), no una huella del sellado; solo "
+                          "es comparable entre dos sellados de la misma sesión"},
+    {"version": "4.11", "comprobacion": "estático (emulador)",
+     "patron": r"contexto de CPU: (ACTLR 0x0 sin SMP|PRRR 0x[0-9a-f]+ con NOSn|TTBR[01] 0x[0-9a-f]+ con NOS)",
+     "tema": 13, "motivo": "la única contraparte del 4.11 que hay en el árbol (`arnes/rtc411`) es el sellado del "
+                           "29-11, con el mismo defecto de contexto que el 4.16 (ACTLR=0, PRRR con NOSn, TTBRn con "
+                           "NOS): no es una diferencia del 4.11 sino de la contraparte. Criterio de cierre: volver a "
+                           "sellar el 4.11 en el emulador con la pila de parches actual"},
+    {"version": "4.11", "comprobacion": "contexto de CPU", "patron": r"^PRRR:",
+     "tema": 13, "motivo": "PRRR de la contraparte del 29-11 con el defecto del 4.16 (ver la casilla «estático "
+                           "(emulador)»). ACTLR se deja SIN explicar a propósito: es la palabra que hace inservible "
+                           "la contraparte y tiene que seguir en rojo hasta que se vuelva a sellar"},
+    {"version": "*", "comprobacion": "GIC (enable[5])", "patron": r"^enable\[5\]:",
+     "tema": 22, "motivo": "la cámara enmascara LDEC (171) y NANDC (172) entre peticiones y su foto lo recoge "
+                           "(0xe0000403); el emulador los sella habilitados (0xe0001c03) mientras su modelo del LDEC "
+                           "deje un trabajo en vuelo. Es un defecto VIVO del modelo, no del sellado: parche 122. No "
+                           "emite un factor de apagado por sí mismo (el 0x13 lo decide upm tras IM_RES_CMP->ACT_ALL)"},
     {"version": "*", "comprobacion": "contexto de CPU", "patron": r"^(TTBR0|TTBR1|CONTEXTIDR|TPIDRURO|TPIDRPRW):",
      "tema": 13, "motivo": "dirección de tabla de páginas y ASID/TPIDR: dependen de la asignación de la instantánea "
                            "(ACTLR, PRRR y los NOS de TTBRn siguen siendo fallo duro en `fallos_cpu`)"},
+    {"version": "*", "comprobacion": "boottime (emulador)", "patron": r"^Loader3 None y en la cámara",
+     "tema": 21, "motivo": "el anillo de boottime del emulador se borra al saltar de etapa (ARNES-BOOTTIME), así que "
+                           "la captura no trae las líneas `L:` de Loader3 que sí conserva la de la cámara; no dice "
+                           "nada del arranque. Criterio de cierre: parche 121 y recapturar con --captura-emulador"},
+    {"version": "*", "comprobacion": "klog", "patron": r"^solo (cámara|emulador): \d+× (Restarting tasks \.\.\. done\.|done\.)$",
+     "tema": 8, "motivo": "la vuelta del anillo corta la línea por la junta: el emulador guarda el final («done.») y la "
+                          "cámara la frase entera («Restarting tasks ... done.»); es la misma línea del mismo paso"},
+    {"version": "*", "comprobacion": "klog",
+     "patron": r"^solo cámara: \d+× (WARMBOOT|Enabling non-boot CPUs( \.\.\.)?|CPU\d is up)$",
+     "tema": 21, "motivo": "líneas de arranque que la captura del emulador ya no tiene: su anillo da la vuelta al "
+                           "saltar de etapa y solo conserva el final del resume"},
+    {"version": "*", "comprobacion": "klog", "patron": r"^solo (cámara|emulador): \d+× PM: .* after \d+\.\d+ msecs$",
+     "tema": 10, "motivo": "los milisegundos que tarda el resume son tiempo de silicio, como el contador del "
+                           "temporizador; el paso (early resume / resume of devices) sí es el mismo"},
 ]
 
 
@@ -1147,24 +1199,27 @@
             cam = hacer(paquete, ROOT / cap["volcado"] if cap["volcado"] else None)
             estaticos = fallos(cam, None)
         except (KeyError, ValueError, TypeError, struct.error) as e:
-            # Un paquete BIS (`invl`) no trae WBI1: no hay nada que auditar, y eso no es una diferencia.
+            # Un paquete BIS (`invl`) no trae WBI1: no hay nada que auditar, y eso no es una diferencia. Las capturas
+            # de la cámara sí existen (escalera sellada), así que las casillas de boottime y klog se comprueban igual.
             bis = isinstance(e, ValueError) and "inicia BIS" in str(e)
+            cam = None
             filas.append({"version": v, "comprobacion": "estático", "estado": "SIN-WBI1" if bis else "DIF",
                           "no_explicadas": [f"auditando: {e}"] if not bis else [], "explicadas": [],
                           "nota": f"{cap['nota']} · el paquete inicia BIS, no trae WBI1" if bis else cap["nota"]})
-            continue
-        filas.append(fila(v, "estático", estaticos, reglas, cap["nota"]))
+        if cam is not None:
+            filas.append(fila(v, "estático", estaticos, reglas, cap["nota"]))
         bt_cam = (ROOT / cap["boottime"]).read_bytes()
         obs_cam = perfil_boottime(bt_cam)
         filas.append(fila(v, "boottime (cámara)", _perfil_difs(obs_cam, cap["esperado"]), reglas))
         kl_cam = lineas_klog((ROOT / cap["klog"]).read_bytes())
         filas.append({"version": v, "comprobacion": "klog (cámara)", "estado": "OK" if kl_cam else "SIN-DATOS",
                       "no_explicadas": [], "explicadas": [], "nota": f"{len(kl_cam)} mensajes en la captura"})
-        dir_emu = None if emulador is None else emulador / v
+        dir_emu = None if (emulador is None or cam is None) else emulador / v
         if dir_emu is None or not dir_emu.is_dir():
             filas.append({"version": v, "comprobacion": "emulador", "estado": "SIN-CONTRAPARTE",
                           "no_explicadas": [], "explicadas": [],
-                          "nota": "-" if emulador is None else str(dir_emu)})
+                          "nota": "sin WBI1 en el paquete" if cam is None and emulador is not None else
+                                  ("-" if emulador is None else str(dir_emu))})
             continue
         if (dir_emu / "bt.bin").is_file():
             obs_emu = perfil_boottime((dir_emu / "bt.bin").read_bytes())
@@ -1181,6 +1236,10 @@
             filas.append(fila(v, "contexto de CPU",
                               [f"{n}: emulador {v2[1]} ≠ cámara {v2[0]}" for n, v2 in cmp_v["contexto_cpu"].items()],
                               reglas))
+            if cmp_v["gic"]:
+                filas.append(fila(v, "GIC (enable[5])", cmp_v["gic"], reglas,
+                                  "LDEC 171 y NANDC 172: la cámara los sella enmascarados; el emulador, "
+                                  "habilitados si su modelo del LDEC deja un trabajo en vuelo (parche 122)"))
             ram = cmp_v["ram"]
             difs_ram = [f"bloque {k:#010x}: {n} pág. distintas" for k, n in sorted(ram["bloques"].items())[:12]]
             if ram["paginas_solo_aqui"]:
@@ -1206,12 +1265,11 @@
 def matriz(informe: dict) -> str:
     """La matriz del veredicto en texto: una fila por comprobación y una columna por versión."""
     versiones = sorted({f["version"] for f in informe["filas"]})
-    lineas = [f"{'comprobación':<24}" + "".join(f"{v:>14}" for v in versiones)]
+    estados = {(f["version"], f["comprobacion"]): f["estado"] for f in informe["filas"]}
+    ancho = max([14] + [len(e) for e in estados.values()]) + 1  # que «SIN-CONTRAPARTE» no pise la columna siguiente
+    lineas = [f"{'comprobación':<24}" + "".join(f"{v:>{ancho}}" for v in versiones)]
     for comp in dict.fromkeys(f["comprobacion"] for f in informe["filas"]):
-        celdas = ""
-        for v in versiones:
-            f = next((x for x in informe["filas"] if x["version"] == v and x["comprobacion"] == comp), None)
-            celdas += f"{(f['estado'] if f else '-'):>14}"
+        celdas = "".join(f"{estados.get((v, comp), '-'):>{ancho}}" for v in versiones)
         lineas.append(f"{comp:<24}{celdas}")
     return "\n".join(lineas)
 
```

### 3.2 Test

`tests/test_emu_wbi_35_veredicto_wbi.py`, 6 pruebas: el defecto de contexto del 4.16 como una sola entrada; la casilla
del GIC (comparación y registro); la contraparte defectuosa del 4.11, con `PRRR` explicado y **`ACTLR` en `DIF`** (y que
el mismo defecto en un 4.20 no se explique); el paquete BIS que ya no se salta las capturas de cámara; `cp_backup` como
sesión; y, con la captura real, que la foto del GIC de la cámara es `enable[5] = 0xe0000403` (LDEC/NANDC off).
Hasta que el diff se integre el módulo se **omite** (`skipif not hasattr(A, "gic")`) para no teñir de rojo la suite:
MEDIDO, `6 passed` con el diff aplicado y `6 skipped` sin él; `tests/test_emu_wbi_20_verificacion.py` sigue `12 passed`.

## 4. Tabla causal: 4.20 sellado en el PC frente a la 4.11 genuina

Fotos: **4.20** = `build/wbi_propio/cfw-420-sellada-pc-a5/package-4.20/firmware_packed.dat` (DAT `a2da0f0f…`, `WBI1`,
1 007 secciones, 42 467 páginas); **4.11** = `analysis/camera-dumps/20261128-411-wbi1/part00..07.bin` (`WBI1`, 970
secciones, 42 496 páginas). Orden: primero lo comprobado en bytes hoy, luego lo medido en el emulador, luego inferencia.

### 4.1 Lo vivo

| # | qué diferencia el 4.20 del 4.11 | evidencia | ¿puede disparar el `0x13`? | razón |
|---|---|---|---|---|
| 1 | **Códigos térmicos sellados** de `upm.ko:.data`: caja `0x390/0x348/0x454`, batería `0x370/0x3bc`, estados `0x130/0x134/0x138`, tipo `0x350` | **VERIFICADO EN BYTES** hoy, con `upm_modulo.py` sobre las dos WBIs: 4.11 = 637 / 103 / 3,3,3 / tipo 5; **4.20 = 637 / 103 / 3,3,3 / tipo 5** (idénticos); 4.19 sin injerto = 611 / 109 / 1,1,1 / tipo 4 | **sí, es la entrada exacta de la decisión** (hoy **sin diferencia** que lo dispare) | `upm_calc_heat_alert_box`: caja `0x0000` o ≤ 401 → estado 2 → nivel 5 → **factor 19**; batería `0xff` → nivel 5 → factor 15 (tema 03). Con 637/103 no dispara: lo vivo es **quién los reescribe al reanudar** (`k_upm_init_battery` vuelve a pedir `0x2802DF`/`0x28022A`) |
| 2 | **GIC `enable[5]`** = `0xe0001c03` → `0xe0000403` (LDEC 171 y NANDC 172 habilitados en el PC) | **MEDIDO** hoy: casilla nueva del veredicto (§2.2/§2.3) y lectura directa de `gic_save` (VA `0x40393F80`, palabra 5); tema 13 = 153/154 palabras iguales | **no** por sí mismo | el factor lo emite `upm` (nivel 5 de caja) tras `IM_RES_CMP → ACT_ALL`; la máscara del GIC no escribe ningún factor, pero `gic_cxd90014_resume()` la restaura tal cual y los drivers creen sus IRQ enmascaradas → parche 122 (tema 22) |
| 3 | **Bloque añadido de userland** (`PT_LOAD` sin sección): `libObj.so` 18 127 472 B `f5d90277` (2 segmentos, 660 976 B) frente a 17 436 172 B `de94ffcd` (0); `CautionConfig.so` 2 767 952 `8bac5bb3` (4) frente a 1 900 940 `4fbb210a` (1); `viewUnified2.so` 8 216 112 `78669e63` (7) frente a 7 226 968 `ffcd0360` (3) | **VERIFICADO EN BYTES** hoy (pyelftools sobre los dos DAT) + tema 12: 26 páginas residentes, 917 palabras escritas por el constructor | **no por sí mismo** | no hay cadenas `OFF_BY_*` ni tablas de cautions distintas (tema 12 §1.4); es dato numérico que el constructor escribe en RAM. Vive como estado que el 4.20 lleva y el 4.11 no |
| 4 | **Estado de av-cam que restaura LIRO**: `cp_backup` 70 540 B distintos (`ft_backup` igual) | **MEDIDO** hoy: `audita_wbi.py … --base-411` (clave `liro`); en la contraparte del 4.11 eran 2 070 B | **no** | es la copia de av-cam de la sesión (pila, montón, punteros): clase «sesión» del criterio 3 |
| 5 | **Estado de `libObj`/`viewUnified2` en RAM**: 116 y 122 páginas escribibles distintas; `CautionConfig` 39, `libScalarDaemon` 29 | **MEDIDO** hoy: `--base-411` (`im_elf_paginas_escribibles_distintas`) | **no** | mismas páginas escribibles de siempre (montón y `.data.rel.ro` de userland), no código: las de solo lectura son 1 880 iguales / 0 distintas |
| 6 | **Pool `osal_uipc`** mapeado en `0x8d000000` frente a `0x80a80000`; 3 tareas más (409/406, Binder 11/9); ashmem en otra dirección; suspensión a 4,855 859 s frente a 11,542 599 s | **MEDIDO** hoy: `--base-411` (`dispositivos`, `tareas`, `hilos_por_nombre_distintos`, `ficheros_solo_*`, `momento_de_la_foto`); tema 24 | **no** | `__get_free_pages(order 7)` en el primer hueco del buddy (puntero), sesión de UI y reloj: el emulador se fotografió a 4,9 s y la cámara a 11,5 s |

### 4.2 Lo ya descartado (y con qué)

| qué | qué lo descarta |
|---|---|
| **Batería** (`upm.data`, pack IB) | tema 02: el 4.20 **con** `injerta_bateria.py` (batería idéntica a la de la cámara) se apaga igual en cámara → no es el disparador |
| **4 palabras de `upm`** (`g_bf+0x8`, `g_bf+0x14`, `g_ps+0x8`, `.data+0x68c`) | tema 23: `g_bf+0x8` es `bfkey` (cámara 3 = `BF_KEY_POWER_SLIDE`, PC 0 = ninguno) y `g_bf+0x14` una máscara de causas de arranque; se **recalculan** en `k_upm_resume+0x1c` desde Backup y no intervienen en el camino del `add_off_factor` (queda el matiz: el tema 9 las dejó como candidatas hasta este desensamblado) |
| **Relojes y timetags** | tema 10: negativo; y las únicas marcas que difieren entre las dos capturas son tiempo de silicio (`… after N ms msecs`, `hwtimer_on: counter(…)`) |
| **Backup** (`0x82EC0000`, propiedades, persistencia) | tema 06: la 4.11 y la 4.20 arrancan con la **misma** Backup y no persiste el factor |
| **Pool `osal_uipc` como causa** | tema 24 §8: la página viaja con la cabecera intacta y punteros coherentes; el desplazamiento es síntoma |
| **Kernel, `.text` de módulos y código de userland** | **MEDIDO** hoy `--base-411`: 763/849 páginas de kernel iguales (2 distintas, variables en texto), 37 módulos con `.text` igual, 1 880 páginas de solo lectura iguales y 0 distintas |
| **`ACTLR`/`PRRR` del sellado** | no es diferencia 4.20↔4.11: las dos WBIs llevan `0x6041` y `0x000a81a8`; el defecto es solo del 4.16 y de la contraparte del 29-11 |

## 5. Lo que no cierra este tema

| qué | criterio de cierre |
|---|---|
| **No existe una WBI 4.20 sellada en el emulador**: la contraparte disponible es `bt/kl` del 30-11 y una `wbi.bin` del 4.11 sellada con el defecto ACTLR=0 | `completa.py escalera` + `arrancar` + `vuelca` con la pila actual (≥ 2 500 MB libres, un solo QEMU) y `--veredicto --emulador` → las casillas de RAM, módulos y GIC del 4.20 y la cadena CAM-418. **No se ha hecho**: el host estaba a ~1–5 GB con otro QEMU de otro agente (ag30) y este tema no necesitaba emulador para el criterio estático |
| **Las 3 casillas DIF del 4.20** (§2.3) | que el emulador escriba la cadena `IM_RES_CMP → ACT_ALL → 0x13 → check 0x1 → 0x1d → SUS_ERROR` y que el UDIF emulado reanude e imprima sus 5 `start`/`end` |
| **`cp_backup` como clase «sesión»** | se cerrará cuando la comparación sea entre dos sellados de la **misma** sesión (emulador ↔ emulador); mientras, la entrada del registro lo dice |
| **`134-anillo-boottime-cargador.patch` no aplica** (2/5 hunks) | es de los temas 21/28, no de este: mientras siga, `--veredicto` sale 1 aunque no queden diferencias |

## 6. Riesgos y límites

- Las entradas nuevas del registro son **juicios con motivo**, no medidas: sobre todo las de la captura del 30-11
  (`Loader3 None`, anillo cortado, `WARMBOOT`…). Se han escrito con su criterio de cierre; si el orquestador prefiere
  verlas en rojo, basta quitarlas de `ESPERADAS` y el veredicto vuelve a 13 sin tocar nada más.
- `gic()` asume `gic_save` en `0x40393F80` (tema 13). Si una captura no trae esa página, devuelve `{}` y la casilla no
  se imprime (no inventa diferencias).
- La pasada de las cinco capturas tarda ~4 min y ~1,5 GB de RAM por versión; con la contraparte del emulador, ~2 GB. En
  este host no caben dos a la vez.
- Nada de este informe ha ejecutado firmware ni tocado la cámara: solo ficheros del PC (`analysis/camera-dumps/`,
  `build/wbi_propio/`, `scripts/wbi/`).
