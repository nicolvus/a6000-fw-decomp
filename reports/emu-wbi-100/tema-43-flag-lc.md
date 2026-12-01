# Tema 43 — El flag que hace que av-cam reinicie el módulo LC al reanudar

| | |
|---|---|
| Caso | EMU-WBI-100 / CAM-418 · emulador G22 bajo QEMU |
| Fecha | 03-12-2026 |
| Estado | **Cerrado en estático con corrección del encargo**: en las dos WBI **no hay** ninguna palabra de estado de av-cam (su memoria no se sella) y las palabras que gobiernan la recarga son **idénticas** (0/4/2). El «necesita init» no es un dato: es que la tarea «Liro Start» de av-cam **vuelva a correr** |
| Test | `tests/test_emu_wbi_43_flag_lc.py` (5 casos; 35 s) |
| Parche | ninguno de máquina; el cambio va como **diff** en §6 (no aplicado) |
| Fuentes | `analysis/rea-independent/input/av-cam.bin` (11 427 236 B), `analysis/camera-extract/usr/kmod/liro.ko`, `…/nflasha3_unpacked_unpacked/vmlinux.bin`, WBI 4.20 `build/wbi_propio/cfw-420-sellada-pc-a5/package-4.20/firmware_packed.dat`, WBI 4.11 `analysis/camera-dumps/20261128-411-wbi1` |
| Relacionados | `tema-33-lc-re.md` (quién imprime `LC start.`), `tema-03-termicos.md`, `tema-09-diff-ram.md`, `tema-12-userland.md`, `correcciones.md` C-1 |

Etiquetas: **MEDIDO** (ejecutado, con ruta/línea), **VERIFICADO EN BYTES** (fichero/offset/instrucción),
**INFERENCIA** (deducido del código), **HIPÓTESIS** (a probar y cómo). Sin cámara, sin SWD, sin flasheo,
sin QEMU (no se arrancó ninguno: toda la evidencia es estática o de volcados ya en disco).

---

## 0. Respuesta corta

1. **La premisa del encargo no se sostiene**: el estado de av-cam **no viaja en ninguna de las dos WBI**.
   Su carril físico (PA `0x834C0000`–`0x84141000`, 12,5 MB: `idt_cam` en `0x83501000`, la imagen
   `av-cam.bin` en `0x83541000` y su `.data/.bss` hasta `0x84141000`) es un **hueco idéntico** en las dos
   y el sello `ORIL` aparece **0 veces** en ambas. **VERIFICADO EN BYTES + MEDIDO** (§2).
2. **El «necesita init» no es una palabra de estado**: `LC start. ` la imprime **0x437C1468**, llamada sin
   condición desde **0x437881BE**, y esa función es el cuerpo del **task** «Liro Start», cuya fila de tabla
   está en **0x43FD361C** = `{0x43787F79, prio 7, pila 0x1000}`. Encender LC = que ese task **se ejecute**;
   apagarlo en la 4.11 = que **no** se re-ejecute al reanudar. **VERIFICADO EN BYTES**.
3. **La puerta sí está localizada y es del lado Linux**: `liro_resume` (`liro.ko` 0xe8) solo reescribe la
   imagen si `pm_get_state()==4` **y** `pm_is_mem_alive()==0`; `[0x403946BC]` lo pone a **1** el trampolín
   de reanudación (`0x4037BF2C`) y a **0** `cxd90014_create_warmbootimage` (`0x40052300`). **VERIFICADO EN BYTES**.
4. **En las dos WBI esas palabras valen lo mismo**: `[0x403946BC]=0`, `[0x4037947C]=4`,
   `[0x400523A0]=2`, y `liro.ko` solo difiere en **18 punteros** (reubicación). Conclusión: **no hay palabra
   que corregir en el sellado**; el sello debe **no** tocar el carril LIRO y el arnés debe ejecutar el
   trampolín para que el valor sellado (0) no decida. **MEDIDO** (§5).

---

## 1. Qué se compara y cómo

- **MEDIDO**: WBI 4.20 (PC) = `nflasha5` del DAT `a2da0f0f…`, 1 007 secciones, 42 467 páginas; WBI 4.11
  (cámara) = `part00..07.bin`, 970 secciones, 42 496. Leídas con `scripts/wbi/snapram.py` (secciones
  `physicalAddr−0x40000000`) y `scripts/wbi/diff_ram.py::carga`.
- La cadena medida (`LC start.` → factor 19 → `check 0x1` → `SUS_ERROR`) **no se repite**: se usa la del
  encargo y la de `tema-29`/`tema-33`.
- Herramientas: `snapram.Ram` (lectura por sección), `audita_wbi.ZonaModulos`/`lista_modulos` (módulos en
  `0x3F000000`), `fbm_tabla.Proceso` (no hizo falta: `im.elf` no guarda nada de av-cam), `capstone` 5.0.7.

## 2. El estado de av-cam no se sella (la premisa cae)

| qué | valor | etiqueta |
|---|---|---|
| Carril LIRO (VA = PA−0x40000000) | **0x434C0000–0x44141000**, 12,50 MB | MEDIDO |
| Secciones de las dos WBI que lo solapan | **ninguna** (`{(s,s+len)}∩carril = ∅` en 4.20 y 4.11) | MEDIDO |
| Imagen av-cam en el carril | `0x43541000` + 11 427 236 B = **0x44026DA4**; cola `.data/.bss` = 1 155 164 B | VERIFICADO EN BYTES |
| `ORIL` en la WBI 4.20 / 4.11 | **0 / 0** | MEDIDO |
| `"LC start. "` en la WBI 4.20 / 4.11 | 0 / 0 (la cadena solo existe en `av-cam.bin`, 0x766727) | MEDIDO |

`liro_vm.py` usa el mismo carril (`BASE, IMG_LO, IMG_SZ = 0x43541000, 0x43540000, 0x00D00000`), así que el
mapa no es una suposición mía. **Consecuencia**: `.data`, `.bss`, montón propio y zona compartida de av-cam
no están en el fichero que se sella; no hay una sola palabra de av-cam que comparar entre las dos WBI
(**0 palabras**, no «pocas»).

Lo que **sí** se sella y rodea a av-cam son: el anillo de klog (`0x43420000`, con un `[CAMERA_MAIN]: Liro
Start` a los 4,3 s / 5,4 s del sello), el `.data/.bss` de `liro.ko`, y el `pm` del kernel. Ahí se buscó.

## 3. Dónde está el «necesita init» (bytes de av-cam)

| qué | VA | bytes / contenido | etiqueta |
|---|---|---|---|
| cadena | 0x43CA7727 | `4c 43 20 73 74 61 72 74 2e 20 00`, **1** vez | VERIFICADO EN BYTES |
| la imprime | 0x437C1468 | `30 b5 85 b0`; pool 0x437C162C = `VA−0x437C1566` | VERIFICADO EN BYTES |
| llamante (único) | 0x437881BE | `39 f0 53 f9` = `bl #0x437C1468`, **sin ramas** alrededor | VERIFICADO EN BYTES |
| cuerpo «Liro Start» | 0x43787F78 | materializa `[CAMERA_MAIN]: Liro Start` (0x43CA1757) en **0x43787F90** (`ldr r0,[pc]; add r0,pc`) | VERIFICADO EN BYTES |
| su descriptor de tarea | **0x43FD361C** | `{0x43787F79, 7, 0x1000, 0, 2}` = entry Thumb, prio, pila | VERIFICADO EN BYTES |
| referencias a 0x43FD361C / 0x43787F78 | — | **0** punteros `u32` y **0** `add rD,pc` (se recorre por sesgo) | MEDIDO |
| entrada `main` del ORIL | 0x43541058 | `blx 0x4356082C` → dos bucles `for` sobre la tabla de ctors (`56 f8 04 3b` ×2) | VERIFICADO EN BYTES |

**INFERENCIA**: no existe un booleano «LC suspendido» en av-cam; la inicialización de LC es parte de la
secuencia de arranque de av-cam y se ejecuta cuando esa tarea corre. Que en la cámara fría (sello) salga
`Liro Start` **sin** `LC start.` y en la reanudación que falla salgan ambos significa que, al reanudar,
**la secuencia se vuelve a ejecutar desde el principio** (o al menos hasta 0x437881BE), y en la 4.11 no.

## 4. La puerta del lado Linux (exacta)

`liro.ko`, `liro_resume` @0xe8 — **VERIFICADO EN BYTES**:

```
0x0114  bl pm_get_state            0x0118  cmp r0,#4        0x011c  bne 0x22c   ; estado≠4 → no decide
0x0120  bl pm_is_mem_alive         0x0124  cmp r0,r5 (0)   0x0128  bne 0x210   ; viva≠0 → vfree y seguir
0x012c  … vmalloc+memcpy de la imagen y de la tabla (0x408/0x40c/0x418)       ; muerta → RECARGA
0x0110  str r5,[r4,#0x28] (0)      0x0134  str r6,[r4,#0x28] (1 = hubo recarga)
```

`liro_suspend` @0x348 es quien guarda esas copias al sellar (`0x408` `mov r0,#0x344`; `0x40C`/`0x418`
`bl vmalloc`): **son las únicas páginas de av-cam que viajan**, y viajan dentro del montón del kernel.

`vmlinux` — **VERIFICADO EN BYTES**:

| qué | VA | instrucción |
|---|---|---|
| `pm_get_state` | 0x4004ADDC | `ldr r3,[pc,#4]` → literal 0x4004ADF4 = **0x4037947C**; `ldr r0,[r3]` |
| `pm_is_mem_alive` | 0x40051EB0 | literal 0x40051EC8 = **0x403946BC**; `ldr r0,[r3]` |
| lo pone a **1** | 0x4037BF2C | `mov r0,#1` / `ldr r1,[pc,#0x54]` (→0x403946BC) / `str r0,[r1]` (trampolín de `cpu_resume`) |
| lo pone a **0** | 0x400522FC | `mov r4,#0` / `str r4,[r3]` (`cxd90014_create_warmbootimage`), antes del trampolín |
| `ssboot_stat` | 0x400523A0 | leído por `cxd90014_pm_finish`/`create_warmbootimage` (`cmp #1/#2/#3`) |

## 5. Las dos WBI, en esas palabras — **MEDIDO**

| palabra | 4.20 (PC) | 4.11 (cámara) | ¿difiere? |
|---|---|---|---|
| `[0x403946BC]` memoria viva | **0** | **0** | no |
| `[0x4037947C]` `pm` estado | **4** | **4** | no |
| `[0x400523A0]` `ssboot_stat` | **2** | **2** | no |
| `sleep_save_sp_local` | 0x8DAE7E28 | 0x8DB07E28 | solo la página (reubicación) |
| `liro.ko` (core 0x3F416000, 0xC4A7 B) | — | — | **18 palabras, todas punteros** |
| carril LIRO (idt+av-cam+`.data`) | ausente | ausente | no |
| cabecera WBI (`entry`) | `0x800523BC` | `0x800523BC` | no |

**Veredicto**: **no existe** la palabra que el encargo busca; no porque esté escondida, sino porque el
carril de av-cam no se sella. Las palabras que gobiernan la recarga están **iguales** en las dos imágenes,
así que la diferencia de comportamiento en cámara **no puede venir del contenido sellado**. Lo que queda
como causa es el **camino**: que el arnés (o el Loader3 de la 4.20) no ejecute el trampolín que deja
`pm_is_mem_alive()==1`, y entonces `liro_resume` recarga la imagen (sus copias de `liro_suspend`) y av-cam
**vuelve a correr** su arranque → `LC start.` → caja a 0 → factor 19. **HIPÓTESIS** (§7).

## 6. Criterio de corrección del sellado y diff propuesto (no aplicado)

**Criterio** (justificado con la cámara): el sello **no debe inventar ni escribir estado de av-cam** —la
cámara sella 0 páginas de su carril— y **no debe corregir** `0x403946BC`/`0x4037947C`/`0x400523A0`, cuyos
valores sellados (0/4/2) son los que la cámara tiene en sus dos instantáneas. Lo que debe cambiar es el
**camino del arnés**: tras restaurar la WBI, ejecutar el trampolín (`0x4037BF2C`), como la cámara, para que
`liro_resume` no recargue. Nada de esto es «más permisivo»: es el código real de la cámara.

Diff propuesto (para el orquestador; **no** lo he aplicado):

```diff
--- a/scripts/gui/build_package_wbi_propio.py
+++ b/scripts/gui/build_package_wbi_propio.py
@@ def auditoria_sellado(wbi):  # barras de auditoría del sello
+    # tema 43: la cámara NUNCA sella el carril LIRO (idt_cam + av-cam + .data/.bss)
+    # y no toca las palabras de la puerta de reanudación.
+    CARRIL = (0x434C0000, 0x44141000)              # VA = PA - 0x40000000
+    PUERTA = {0x403946BC: 0, 0x4037947C: 4, 0x400523A0: 2}
+    for s, b in wbi.secciones():
+        assert not (s < CARRIL[1] and s + len(b) > CARRIL[0]), f"carril LIRO sellado en {s:#x}"
+    for a, v in PUERTA.items():
+        assert wbi.u32(a) == v, f"{a:#x}: {wbi.u32(a):#x} != {v:#x}"
--- a/scripts/wbi/injerta_bateria.py
+++ b/scripts/wbi/injerta_bateria.py
@@ lista de palabras que el sello no debe inventar
+# tema 43: NO añadir 0x403946BC / 0x4037947C / 0x400523A0; sus valores de cámara son 0/4/2
```

## 7. Abierto

- **HIPÓTESIS** (cerrable con **un** QEMU): el arnés restaura la WBI y **no** pasa por `0x4037BF2C`, así que
  `[0x403946BC]` sigue a 0 y `liro_resume` recarga. Cierre: `arrancar` + `dmesg`/QMP y leer `0x403946BC`
  tras `LIRO resume end`; si vale 1 y aun así hay `LC start.`, la causa es otra. Sin cámara.
- `LIRO` (0x008E) y `liroapp resume` salen en las tres capturas (cámara 4.11, cámara 4.19 y emulador), así
  que el módulo **sí** se reanuda en los tres; lo que cambia es la recarga de la imagen. **MEDIDO**.
- No he podido anclar la base de `.bss` de `liro.ko` (`ancla` no sirve sin contenido); el `[ctrl+0x28]` de
  la recarga queda sin valor medido. No afecta al veredicto.

## 8. Comprobaciones

```
.venv/bin/python -m pytest tests/test_emu_wbi_43_flag_lc.py -q      # 5 passed in 35,10s
python3 scripts/audit/check_order.py
.venv/bin/python -m pytest tests/test_order.py -q
.venv/bin/ruff check tests/test_emu_wbi_43_flag_lc.py
.venv/bin/mypy tests/test_emu_wbi_43_flag_lc.py
```
