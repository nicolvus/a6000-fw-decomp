# Tema 9 — Diff global de RAM: WBI 4.20 sellada en el PC frente a la 4.11 genuina de la cámara

Alcance: comparar **toda** la RAM de las dos `WBI1` (no solo `upm`), clasificar cada diferencia y decir cuáles
pueden provocar el apagado `add_off_factor 0x13 → check 0x1 → 0x1d → SUS_ERROR` (CAM-418).
Herramienta nueva: `scripts/wbi/diff_ram.py` (un comando, ver §10). No se ha tocado la cámara, ni QEMU, ni
`audita_wbi.py` (su cambio va como diff en §9).

## 1. Veredicto

| | |
|---|---|
| Páginas comparadas | 42 467 (4.20, PC) y 42 496 (4.11, cámara); 34 659 en las dos |
| Páginas distintas en el mismo espacio virtual | **11 082** de 34 659 (32 %) |
| Palabras distintas | 7 367 882 |
| Clases de diferencia | 44 (imagen del kernel —texto, datos, reservado—, montón, 37 módulos, pilas de tarea, userland) |
| Clases sin explicar | **0** |
| Diferencias que **no** se pueden declarar inocuas sin la cámara | **4 palabras de `upm.ko:.data`** (§6) |
| Candidatas al apagado | 4 (§6), la primera es `g_bf+0x8` |

Las 11 082 páginas se reparten así: 5 236 de userland, 4 913 de montón del kernel, 807 de pilas de tarea,
84 de módulos, 36 de `.data` del kernel y 4+2 de la zona reservada y `.text`. **Todas** caen en una de las
causas mecánicas de §4; las únicas que además *podrían* cambiar el comportamiento son las 4 palabras de §6.

## 2. Qué se compara y con qué convenio

- **MEDIDO**: la 4.20 es `build/wbi_propio/cfw-420-sellada-pc-a5/package-4.20` (`nflasha5` del DAT, DAT
  `a2da0f0f…`, 39 539 680 B, cabecera `WBI1`, 1 007 secciones, 42 467 páginas de 4 KiB); la 4.11 es
  `analysis/camera-dumps/20261128-411-wbi1/part00..07.bin` (62 914 560 B, `WBI1`, 970 secciones, 42 496
  páginas). Las dos se leen con el mismo decodificador (LZ77 de `references/fwtool`).
- **Se compara por espacio virtual, no por dirección física.** Las secciones de la WBI llevan la dirección
  física; el mismo objeto puede estar en otra página física en la otra imagen (MEDIDO: 2 766 páginas sólo
  presentes en una de las dos tienen gemela exacta por contenido en la otra). Comparar por PA daría 12 922
  «diferencias» que en su mayoría son reubicaciones. El espacio de cada página se reconstruye así:
  - **kernel**: identidad `VA = PA − 0x40000000` (PAGE_OFFSET 0x40000000, VMSPLIT_1G); se parte en
    `reservado` (< `0x40038000`), `texto` (< `_etext` `0x40333024`), `datos` (imagen: < `0x4038a000` =
    0x40038000 + tamaño de `vmlinux.bin`) y `monton` (el resto, VA ≥ `0x4038a000`);
  - **módulos**: VA de la zona de módulos resuelta por las tablas de páginas del `im.elf` congelado
    (`ZonaModulos`; los 37 módulos están en las **mismas** direcciones en las dos imágenes, MEDIDO:
    `core` del primer módulo `0x3f326000` en ambas); la base real de cada sección dentro del `core` **no se
    supone**: se mide por contenido (§7);
  - **pilas**: `task->stack` (+0x08) de cada hilo, emparejadas por `(comm, pid)`;
  - **userland**: recorrido de las tablas de cada `mm` (`mm->pgd`, +0x24) hasta `0x3F000000` — **la zona de
    módulos se copia en cada `pgd`** (`USER_PTRS_PER_PGD`), y sin ese tope se contaba como «usuario» (fallo
    encontrado y corregido en la herramienta);
  - **tablas de páginas**: **NINGUNA** de las 1 824 tablas de segundo nivel que referencian los `pgd` está en
    la instantánea (MEDIDO, las dos imágenes). La WBI no guarda tablas: se reconstruyen al reanudar. Por eso
    no hay clase «tabla» que explicar, y por eso el emulador no necesita modelarlas.
- Cada palabra de 4 B distinta se clasifica con una heurística explícita (`clase_valor`): `puntero-lineal`,
  `puntero-modulo`, `puntero-usuario`, `bandera` (< 0x1000), `contador` (< 1 MiB), `reloj-epoch`,
  `centinela` (uno de los dos es 0/0xFFFFFFFF) o `valor`. Es una clasificación **por el valor**, no por el
  tipo C; el informe la usa tal cual, sin reinterpretarla.

## 3. Recuento por clase (MEDIDO, `--json` del comando de §10)

| clase | páginas | palabras | reparto por tipo de palabra |
|---|---|---|---|
| `usuario` (userland) | 5 236 | 4 399 974 | (no desglosado: ver §5) |
| `kernel:monton` | 4 913 | 2 442 097 | centinela 1 069 288, puntero-usuario 534 191, valor 324 018, bandera 270 915, puntero-lineal 117 974, contador 112 772, reloj-epoch 12 295, puntero-modulo 644 |
| `pila` (807 páginas de 346 tareas) | 807 | 499 481 | centinela 227 861, puntero-usuario 97 855, valor 60 623, puntero-lineal 50 279, contador 36 679, bandera 22 963, reloj-epoch 3 199 |
| `modulo:*` (37 módulos) | 84 | 1 636 | puntero-lineal 1 172, puntero-usuario 215, bandera 134, contador 43, centinela 27, puntero-modulo 26, valor 19 |
| `kernel:datos` (imagen) | 36 | 4 918 | puntero-usuario 2 311, valor 1 491, puntero-lineal 728, centinela 153, contador 118, bandera 104, reloj-epoch 13 |
| `kernel:reservado` | 4 | 1 546 | centinela 908, puntero-lineal 344, valor 222, puntero-usuario 70, bandera 2 |
| `kernel:texto` | 2 | 3 | valor 3 |
| **total** | **11 082** | **7 367 882** | |

Páginas que están en una imagen y no en la otra: 7 808 sólo en la 4.20 y 7 837 sólo en la 4.11 (por dirección
física); de ellas 2 766 / 2 818 tienen gemela exacta por contenido. En userland, por `(proceso, VA)`: 9 839
páginas sólo en la 4.20 y 9 712 sólo en la 4.11 (§5).

## 4. Tabla de diferencias explicadas

| # | clase / símbolo | qué es | por qué difiere | ¿puede apagar? |
|---|---|---|---|---|
| 1 | `kernel:texto` → `__v7_setup_stack+0x4/+0x10` (2 palabras) y `sleep_save_sp_local+0x0` (1) | variables del kernel escritas **dentro** de `.text` por `resume.S`/`sleep.S` (`audita_wbi.VARIABLES_EN_TEXTO`) | guardan el puntero y la pila del `cpu_suspend` de cada sellado; por diseño | No (el arnés ya las audita) |
| 2 | `kernel:datos` imagen (36 págs, 4 918 palabras, `0x40339000…0x40389000`) | `.data`/`.bss` del kernel: punteros internos, banderas, contadores de los subsistemas, 13 palabras con pinta de reloj | el montón del kernel está en otras direcciones (`puntero-lineal`/`usuario`), los contadores de arranque difieren, y hay `init`-time escribiendo en `.bss` | No hay símbolos de datos (§7), pero el reparto (punteros y banderas, sin `centinela` masivo) es el de la contabilidad del kernel |
| 3 | `kernel:monton` (4 913 págs, 2.4 M palabras) | montón, `struct page`/`mem_map` y búferes del kernel | posiciones distintas ⇒ punteros distintos; páginas libres en una imagen y usadas en la otra (centinelas 0 vs valor) | No: el kernel reanuda con su propio montón; nada de esto es contrato con el hardware |
| 4 | `pila` (807 págs, 346 tareas) | pilas de 8 KiB de cada hilo | punto de congelación distinto: la cámara se selló en su sesión (con `liro-kliro_*` despiertos) y el PC en otro instante | No por sí mismo: `audita_wbi` ya compara el punto de congelación por hilo y sale 0 fallos |
| 5 | `modulo:dmm` 18 págs / 339 palabras | `.data`, `.gnu.linkonce.this_module` y `.bss` de `dmm` | punteros al montón y a buffers de vídeo + banderas de estado | No (dmm no participa en el apagado) |
| 6 | `modulo:osal_uipc` 258, `utimer` 187, `nand` 137, `mcmn_drv` 92, `hdmi` 36, `mmc_drv` 33, `i2c` 27, `ms_drv` 22, `cec` 5, … (37 módulos, 1 636 palabras) | `.data`/`.rodata`/`.bss`/`this_module` de cada módulo | 1 172 punteros lineales + 215 a userland + 26 a módulo (reubicados), 134 banderas, 43 contadores, 27 centinelas, 19 valores; ni un reloj en módulos | No, salvo lo de §6 |
| 7 | `modulo:upm` 3 págs / 47 palabras | `.data` de `upm` (sub-micro, batería, térmicos) | **43 punteros** a su mismo montón en otra dirección + **4 palabras de estado** | **Sí: esas 4 palabras → §6** |
| 8 | `usuario` (5 236 págs, 4.4 M palabras) | userland de 17 `mm` | sesiones distintas: GUI abierta y sesión fotográfica en la cámara, arranque limpio+escalera en el PC; ver §5 | No como clase; `libObj` (27 págs) se vigila aparte (§5) |
| 9 | `kernel:reservado` (4 págs: `0x40021000`, `0x4002e000`, `0x40034000`, `0x40037000`) | zona por debajo de la imagen del kernel (trampolines de reanudación y tablas de vectores; hay código ARM en `0x40033000`) | en la cámara `0x40021000` está a `0xFF` (fondo del `wbi_memclr`) y en el PC tiene datos; `0x4002e000` difiere en 384 palabras de una tabla de punteros | No: es zona de Loader3/`sleep.S`, no estado que `upm` lea |

## 5. Userland en detalle (MEDIDO)

5 236 páginas distintas (4 399 974 palabras) y 9 839 / 9 712 páginas presentes sólo en una. Por proceso:
`im.elf` 3 363, `system_server` 1 077, `scalaralauncher` 317, `arasoftkeyboard` 178, `zygote` 170,
`avindex.process` 78. Por mapeo: `/dev/stream` 1 759, `/usr/lib/libmpr.so` 1 276, `[anónimo]` 1 211,
`dalvik-heap` 565, `dalvik-LinearAlloc` 285, **`/usr/lib/libObj.so` 27**, resto < 10.

- `/dev/stream` y `libmpr.so` son **búferes y recursos gráficos compartidos** de `im.elf` (la UI en pantalla
  en el momento de sellar): su contenido depende de la escena y de la sesión. `/dev/uipc` ya estaba
  documentado como memoria dinámica del propio `uipc` (informe §5b).
- `libObj.so` es donde vive la tabla de factores de apagado (`testSetCautionOffFactor`): 27 páginas de
  `.data`/`.bss` distintas **por punteros y estado de la UI**, no por las constantes de la tabla. Es la
  zona que hay que vigilar si el apagado no se explica por §6: comprobar con
  `diff_ram.py --palabras` (pendiente, §11) qué símbolo contiene cada palabra.

## 6. Estado de hardware y candidatas al fallo

En las dos WBI, el estado del sub-micro/batería/térmicos del kernel está en `upm.ko:.data`. Tras la
injerción de batería del 4.20 (`injerta_bateria.py`) quedan **47** palabras distintas, de las que **43 son
punteros** al montón de `upm` (mismo desplazamiento relativo, otra dirección base: `0x40aa8560` frente a
`0x4d028540`) y **4 son estado** (MEDIDO, `--palabras modulo:upm`; los símbolos se obtienen midiendo la base
de `.data` por contenido, VERIFICADO EN BYTES: `.data` de `upm` empieza en `core+0x14940` en las dos, con
`.data` de 0x8c8 B, `g_bf` en `+0x5e8` (0x20 B) y `g_ps` en `+0x660` (0x18 B)):

| VA | símbolo | 4.20 (PC) | 4.11 (cámara) | lectura | ¿candidata? |
|---|---|---|---|---|---|
| `0x3f33af30` | `.data:g_bf+0x8` (`.data+0x5f0`) | `0x00000000` | `0x00000003` | bandera/estado del bloque `g_bf` | **Sí, la primera** |
| `0x3f33af3c` | `.data:g_bf+0x14` (`.data+0x5fc`) | `0x043f0001` | `0x04170001` | dos mitades de 16 b: `0x043f`=1087 frente a `0x0417`=1047, y `0x0001` en las dos; pinta de magnitud con escala de temperatura (1087/16 = 67,9 °C frente a 1047/16 = 65,4 °C) — **INFERENCIA**, no leída de una tabla | **Sí** |
| `0x3f33afa8` | `.data:g_ps+0x8` (`.data+0x668`) | `0x00000002` | `0x00000001` | contador/estado del bloque `g_ps` | Sí (menor) |
| `0x3f33afcc` | `.data+0x68c` (tras `g_ps`, sin símbolo: `g_ps` mide 0x18) | `0x00000007` | `0x00000008` | entero suelto en el hueco siguiente | Sí (menor) |

Por qué estas y no otras (todo de bytes y del `.ko`, sin cámara):

- **VERIFICADO EN BYTES**: `g_bf` es el **único** bloque de `.data` de `upm` que referencia
  `k_upm_off_factor_handler_inactive` (reubicación `R_ARM_ABS32` en `.rel.text`); `g_ps` lo referencia
  `k_mss_fire_all_expired_nr`. Es decir, las 4 palabras están en los dos bloques que el manejador de factores
  de apagado y el temporizador del sub-micro consultan: es el sitio donde un valor sellado en el PC puede
  producir `0x13`.
- **INFERENCIA**: `g_bf+0x8` = 0 en el PC frente a 3 en la cámara encaja con «sin dato todavía» frente a
  «3 lecturas/estado válido»; `g_bf+0x14` con una temperatura 40 unidades más alta en el PC encaja con el
  aviso de «calentamiento» del 4.19/4.20 en cámara fría (informe §6c) y con que `0x13` sea
  `OFF_BY_BOX_THERMAL` por orden de la tabla de `libObj.so`. **HIPÓTESIS**, se probaría sin cámara así:
  (a) con `diff_ram.py` sobre la WBI que selle el emulador 4.20 (si el emulador no escribe estas 4 palabras,
  no puede reproducir el fallo: es el motivo por el que «el emulador ni siquiera escribe `EV OFF`»);
  (b) en estático, desensamblar `k_upm_off_factor_handler_inactive` (`upm.ko@0xfa18`) con REA para ver qué
  umbral compara contra `g_bf+0x8`/`g_bf+0x14`; el desensamblado con capstone de esta copia no arranca bien
  desde el `st_value` del símbolo (posible `bl` a `.text` con cabecera propia), así que queda para REA.
- **Lo que NO es candidato**: la batería (`g_upm_batt_level`, `backup_battery_data`, `frt_batt_data_box`,
  `g_upm_front`, `g_upm`) ya no tiene ni una palabra de estado distinta: sólo punteros. Es la confirmación
  independiente de que `injerta_bateria.py` hizo su trabajo en el 4.20 (14 campos, 2 páginas).
- Tampoco hay temperatura en el kernel (clase `kernel:datos` sin valores con pinta de térmico) ni en otro
  módulo: los únicos bloques de estado del sub-micro están en `upm`.

## 7. Fidelidad del método y limitaciones (para que el informe no prometa de más)

1. **Símbolos del kernel**: `analysis/camera-dumps/senser-shell-20261020-180946/shell.txt` sólo trae
   `t/T/r/R` (0 entradas `D/B/d/b`, MEDIDO). Por eso `kernel:datos` se etiqueta con su VA y no con un nombre,
   y `kernel:texto` sí con nombre. No se ha inventado ningún nombre.
2. **Módulos**: los `.ko` salen de `analysis/camera-extract/{main/initrd.img_unpacked,usr,rootfs}/kmod`.
   Faltan `ath6kl_sdio`, `cfg80211`, `mac80211`, `mmc_core`, `scsi_mod`, `usbcore`, etc. en algunos directorios
   pero los 37 cargados se encuentran (MEDIDO: 37/37 con `.text` anclado). La base de cada sección se
   **mide** buscando ventanas de 8 B del `.ko` dentro del `core` de la RAM y se acepta sólo si coinciden
   ≥ 40 % de 200 ventanas no reubicadas; si no, el símbolo se cita `core+0x…` y nunca se inventa.
   `.bss` se deduce del final del `core` sólo si queda alineada y pegada al final.
3. **Pilas**: se comparan palabra a palabra; no se desenrolla la pila (eso ya lo hace `audita_wbi` con
   `hilos_wbi`), así que el informe habla de «punto de congelación distinto», no de una función concreta.
4. **Userland**: sin símbolos por página (no se ha cargado cada `.so` para resolver VA→símbolo); el detalle es
   por proceso y por mapeo. Para `libObj`/`im.elf` está previsto (§11).
5. **Clasificación por valor**: `puntero-usuario` significa «< 0x40000000 y > 0x100000», que en `.data` del
   kernel puede ser un entero grande; no se ha usado como prueba de nada.

## 8. Riesgos

- Si el apagado fuese por **userland** (`libObj`/`im.elf`) y no por `upm`, este diff no lo cierra: las 5 236
  páginas de userland son de sesión y no hay símbolo por palabra todavía.
- Las 4 candidatas podrían ser **consecuencia** y no causa (el PC no tiene sub-micro: cualquier campo que él
  rellene al arrancar tendrá un valor de fantasía). El criterio de cierre es que la cámara deje de apagarse
  con un CFW que inyecte también estas 4 palabras desde la WBI genuina — eso es cámara, no este tema.

## 9. Cambio propuesto para `audita_wbi.py` (es del tema 20: NO aplicado)

Motivo: que la auditoría del PC vea lo que este diff ha encontrado sin correr el diff entero — que el estado
del sub-micro de `upm` no coincide con el de una WBI de referencia, y que un módulo cuyo `.text` no se pueda
anclar es señal de que la RAM no es del paquete que se audita.

```diff
--- a/scripts/wbi/audita_wbi.py
+++ b/scripts/wbi/audita_wbi.py
@@
 MAX_DIFS = 4  # páginas distintas desensambladas por fichero
+# Estado del sub-micro en upm.ko:.data que el PC no modela (tema 9, reports/emu-wbi-100/tema-09-diff-ram.md).
+# Desplazamientos dentro de .data, medidos por contenido: g_bf en +0x5e8 (0x20 B) y g_ps en +0x660 (0x18 B).
+CAMPOS_ESTADO_UPM = (0x5F0, 0x5FC, 0x668, 0x68C)
+
+
+def estado_upm(r: Ram) -> dict[int, int]:
+    """Palabras de estado del sub-micro que viajan en la WBI (no son punteros: no dependen del montón)."""
+    import bisect
+    base, _ = next(r.tasks(b"im.elf"))
+    z = ZonaModulos(r, r.u(r.u(base + T_MM) + MM_PGD))
+    m = dict(lista_modulos(z))["upm"]
+    core = z.u(m + M_CORE)
+    d = z.lee(core, z.u(m + M_CORE_SIZE))
+    # `.data` de upm: primera ventana de 24 B del .ko que aparece una sola vez en el core
+    ko = (ROOT / "analysis/camera-extract/usr/kmod/upm.ko").read_bytes()
+    ...
+    return {o: struct.unpack_from("<I", d, pos + o)[0] for o in CAMPOS_ESTADO_UPM}
```

(El cuerpo completo es el de `diff_ram.upm_data`/`ancla`; en `audita_wbi` basta con reutilizar
`diff_ram.ko('upm')`, `diff_ram.ancla` e `Imagen.simbolo_mod`, que ya están probados. `fallos()` añadiría
`upm: estado del sub-micro distinto en 0x5f0,0x668` cuando se pase `--referencia`.)

## 10. Reproducir

```bash
# una pasada, ~2 min, sin cámara ni QEMU (~5 GB de RAM para descifrar el DAT)
.venv/bin/python scripts/wbi/diff_ram.py \
  --a build/wbi_propio/cfw-420-sellada-pc-a5/package-4.20/firmware_packed.dat \
  --b analysis/camera-dumps/20261128-411-wbi1 \
  --json /tmp/diff-420-vs-411.json
# detalle palabra a palabra de una clase
.venv/bin/python scripts/wbi/diff_ram.py --a … --b … --palabras modulo:upm --max-palabras 60
```
`--a/--b` aceptan `.dat` de paquete, directorio de miembros, directorio de `partNN.bin` o una `WBI1` suelta.
El trabajo temporal va a `~/.cache/a6000-emu/tmp-diff-ram` (`/tmp` es tmpfs: llenarlo tumbó una ejecución).
Si el `.dat` no cupo en RAM, vale cualquier `nflasha5` ya extraído.
Tests: `tests/test_emu_wbi_09_diff_ram.py` (clasificador, anclaje por contenido y carga de las cuatro formas).

## 11. Pendiente / traspaso

- **Siguiente paso concreto (barato)**: correr `diff_ram.py` contra la WBI que sella el **emulador** con el
  paquete 4.20 (comando de §10 con `--a` apuntando al `nflasha5` volcado por `completa.py vuelca`). Si el
  emulador escribe `0` en `g_bf+0x8` y `0x043f0001` en `g_bf+0x14`, el emulador *tiene* el estado malo y el
  fallo debe reproducirse; si escribe otra cosa, la diferencia PC↔emulador explica por qué no falla.
- **Candidato a CFW (cámara, decide el orquestador)**: extender `injerta_bateria.py` con
  `CAMPOS_ESTADO = (0x5F0, 0x5FC, 0x668, 0x68C)` (ya probado en `diff_ram`), o sea el 4.21. Es la prueba
  directa de §6 y no necesita RE.
- **REA**: desensamblar `k_upm_off_factor_handler_inactive` (`upm.ko@0xfa18`) y `k_mss_fire_all_expired_nr`
  (`0xa84c`) para nombrar los campos de `g_bf`/`g_ps`; con eso las 4 candidatas pasan de HIPÓTESIS a
  explicadas.
- **Aviso de integración**: `diff_ram.py` reutiliza `audita_wbi` (`Ram`, `tareas`, `mide_pid`, `ZonaModulos`,
  `lista_modulos`, `MM_PGD`/`T_MM`/`M_*`, `V_*`, `resolutor`, `miembros`, `PD`). Ese fichero está siendo tocado
  por el tema 20 en el mismo árbol de trabajo: si renombra alguno de esos símbolos, el diff falla en el acto
  (importa el módulo, no copia código); conviene correr los tests de §12 tras integrar los dos temas.
- **Herramienta**: `--palabras usuario:libObj` (resolver VA→símbolo con `elf_wbi.Elf` sobre
  `analysis/camera-extract`) para cerrar el userland; y `char`/`u16` en `clase_valor` para no perder
  diferencias de 1 B (hoy se compara a 4 B: si cambia un solo byte dentro de una palabra, se cuenta como
  palabra distinta, pero no se dice cuál).

## 12. Comprobaciones de esta entrega

- `python3 scripts/audit/check_order.py` → `ORDEN: todo cumple`; `pytest tests/test_order.py -q` → 2 passed.
- `.venv/bin/python -m pytest tests/test_emu_wbi_09_diff_ram.py tests/test_emu_bateria.py -q` → 10 passed.
- `.venv/bin/ruff check scripts/wbi/diff_ram.py tests/test_emu_wbi_09_diff_ram.py` → All checks passed;
  `.venv/bin/mypy scripts/wbi/diff_ram.py` → 0 errores (el repositorio no está limpio de mypy en general:
  `audita_wbi.py` tiene 34).
- Ejecución completa (MEDIDO, salida en `~/.cache/a6000-emu/t9/out_pc_cam.txt`):
  `4.20: firma WBI1 secciones 1007 páginas 42467 censo {…}` / `4.11 (8 trozos): secciones 970 páginas 42496`.
  El intento con `--a …/firmware_packed.dat` murió con **exit 137 (sin memoria)**: descifrar el DAT de 211 MB
  más las dos imágenes no cabe con 20 agentes en marcha; por eso el comando de §10 se lanzó con el `nflasha5`
  ya extraído. La ruta del `.dat` está soportada pero necesita ≥ 4 GB libres.

