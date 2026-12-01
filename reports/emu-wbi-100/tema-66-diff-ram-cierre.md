# Tema 66 — Cierre del diff de RAM (criterio 3): revisión de las 11 082 páginas en 44 clases

EMU-WBI-100 · tema `t66-diff-ram-cierre` · **sin cámara, sin QEMU, sin commits**. Fichero propio y único:
este informe. No se ha tocado `tablero.md`, `correcciones.md`, `TRASPASO.md`, `docs/PENDIENTES.md` ni
`scripts/`.

Etiquetas: **MEDIDO** (ejecutado/leído ahora, con ruta y línea o comando), **VERIFICADO EN BYTES**
(offset, fichero, símbolo, relocación), **VERIFICADO EN CÓDIGO** (leído en el fuente de la herramienta),
**INFERENCIA**, **HIPÓTESIS**.

---

## 0. Veredicto en cinco líneas

1. **«0 clases sin explicar» se sostiene como mecanismo**: las 44 clases tienen causa mecánica nombrada
   (imagen del kernel, montón, 37 módulos, pilas, userland). **CONFIRMADO.**
2. **Pero «explicada» ≠ «atribuida»**: con la evidencia que hay hoy en disco, **3 clases quedan ABIERTAS**
   (`kernel:datos` 36 págs, `kernel:reservado` 4 págs, `usuario` 5 236 págs) porque no hay forma de nombrar
   la palabra o el campo que cambia. Las otras 41 se cierran con símbolo, sección o presupuesto medido.
3. **El diff no es re-ejecutable en esta máquina**: faltan las **dos** imágenes comparadas (§1). Todas las
   cifras de páginas/palabras de este informe son las del tema 09/11, **no re-medidas**; lo nuevo es la
   verificación estática en bytes de §5.
4. **Se corrigen 6 afirmaciones del tema 09** (§6), dos de ellas aritméticas: el total de palabras no cuadra
   con la suma de las filas (**18 227 de más**) y la fila `pila` no cuadra con su propio reparto (22 de más).
5. **La consecuencia para CAM-418 es buena**: las «4 candidatas al apagado» del tema 09 §6 **dejan de ser
   candidatas** (tema 23 + verificación propia en §5.3); `upm` no puede disparar el `0x13` por esas palabras.
   El riesgo que queda es **userland** (5 236 págs, 47 % de las páginas y 60 % de las palabras), y ahí
   `libObj` ya está acotado (§5.2) pero **no cerrado palabra a palabra**.

---

## 1. Límite duro: qué hay y qué no en esta máquina (MEDIDO)

Búsqueda en `/home/nicolas/a6000-emulador`, `/home/nicolas/a6000-arnes` y
`/home/nicolas/Documentos/a6000/sony-a6000-electronic-shutter`:

| artefacto que el tema 09 usa | ruta esperada | estado |
|---|---|---|
| WBI 4.11 **de la cámara** | `analysis/camera-dumps/20261128-411-wbi1/part00..07.bin` | **AUSENTE** (no existe ningún `part00.bin` en disco) |
| WBI 4.20 **sellada en el PC** | `build/wbi_propio/cfw-420-sellada-pc-a5/package-4.20/…/firmware_packed.dat` | **AUSENTE** (no existe `build/`) |
| cualquier otro contenedor `WBI1` | — | **AUSENTE** (barrido de ficheros >10 MB por el magic `WBI1` en los tres árboles: 0 resultados) |
| `.ko` que buscan los scripts | `analysis/camera-extract/{usr,main/initrd.img_unpacked,rootfs}/kmod` | **AUSENTE** ahí (sólo `manifest.json`, `README.md`, `usr/kmod/liro.ko`) — los 53 `.ko` reales están en `firmware/extracted/fw321/…/nflasha15_unpacked_unpacked/kmod` |
| `vmlinux.bin` del kernel | `firmware/extracted/fw321/…/nflasha3_unpacked_unpacked/vmlinux.bin` | **PRESENTE** (3 478 912 B = `0x3512C0`; **imagen cruda**, magia `d3f021e3`, sin `.symtab`) |
| kallsyms de la cámara | `analysis/camera-dumps/senser-shell-20261020-180946/shell.txt` | **PRESENTE** (25 875 símbolos; tipos en §5.4) |
| WBI 3.21 del actualizador (tercera muestra) | `firmware/extracted/wbi321/` | **PRESENTE** (1 164 secciones), pero es **3.21** y de otro sellado |

Consecuencias, dichas sin adornos:

- **No se puede re-ejecutar** `diff_ram.py`: `carga()` no tiene ni `--a` ni `--b`. Tampoco se puede correr
  `audita_wbi` en este árbol: `import audita_wbi` falla con `ModuleNotFoundError: e25_27` (MEDIDO:
  `python -m pytest arnes/tests/test_emu_wbi_09_diff_ram.py` → 1 error en colección), porque el arnés de este
  repo no incluye `scripts/` del repo principal.
- Cualquier cifra «re-medida» que apareciera en un informe de este tema sería inventada. Aquí sólo se
  re-mide **lo estático** (§5). Coincide con lo ya medido en el tema 58 §4.5 (las cuatro herramientas fallan
  «en el acto» sin los ficheros) y con el tema 60 §8.5, que también deja las 11 082 páginas como el hueco
  donde «podría esconderse algo» sin con qué separarlo.
- Lo que **sí** se puede hacer hoy y se ha hecho: comprobar la aritmética de los recuentos (VERIFICADO EN
  CÓDIGO), verificar en bytes las atribuciones simbólicas (factor de apagado, `g_bf`/`g_ps`/`dfs2010`,
  presupuesto de los 37 módulos) y acotar el riesgo de `libObj`.

---

## 2. Qué son exactamente «44 clases» (VERIFICADO EN CÓDIGO)

`diff_ram.py` no tiene una lista de clases: las **crea** al comparar. Repaso de `compara()`:

| grupo | cómo se crea | nº |
|---|---|---|
| `kernel:reservado`, `kernel:datos`, `kernel:monton` | `Imagen._kernel_clase()` por rango de VA | 3 |
| `kernel:texto:<símbolo>` | `clave = f"kernel:texto:{det}"` — **una clase por SÍMBOLO**, no una sola | 2 |
| `modulo:<nombre>` | `grupo(f"modulo:{nombre}")` para **cada** módulo presente en las dos imágenes | 37 |
| `pila` | `grupo("pila")` | 1 |
| `usuario` | `res["usuario"]` en `compara_usuario()` | 1 |
| **total** | | **44** |

Consecuencias que el tema 09 no dice y que importan para leer el recuento:

1. **Las «44 clases» no son 44 conjuntos con diferencias, son 44 contenedores.** `grupo()` se llama para los
   37 módulos aunque no difieran en nada; una clase con 0 páginas seguiría contando como clase. El tema 09
   reparte 84 páginas entre los 37 módulos, así que en la práctica todas tenían ≥1 página.
2. **El número 44 es sensible al kernel**: `kernel:texto` se parte por símbolo, y sólo hay 2 símbolos con
   diferencias de los 3 de `audita_wbi.VARIABLES_EN_TEXTO = {cxd90014_ssboot_stat, sleep_save_sp_local,
   __v7_setup_stack}`. Si el tercero hubiera diferido, saldrían 45 clases.
3. **Identidad de páginas: cuadra.** 5 236 + 4 913 + 807 + 84 + 36 + 4 + 2 = **11 082** ✔.
4. **Identidad de palabras: NO cuadra.** Suma de las siete filas = **7 349 655** frente a las
   **7 367 882** del total → **18 227 de más** (0,25 %) → C-66-2.

---

## 3. Tabla maestra: las clases del kernel, `pila` y `usuario`

Estados: **CERRADA** = explicación con símbolo/campo y evidencia en bytes hoy · **CERRADA-M** = explicación
por mecanismo con medida de clase, sin prueba palabra a palabra · **ABIERTA** = falta un dato que no está en
disco (se dice cuál).

| # | clase | págs | palabras | explicación | evidencia | estado |
|---|---|---|---|---|---|---|
| 1 | `kernel:reservado` | 4 | 1 546 | zona **por debajo** de la imagen del kernel (trampolín de `cpu_suspend`/`resume.S`, vectores y relleno del `wbi_memclr`). Los 4 VA del tema 09 son `0x40021000/0x4002e000/0x40034000/0x40037000` | **VERIFICADO EN BYTES**: `_stext` = `0x40038160` > los cuatro VA ⇒ están fuera de la imagen (kallsyms, §5.4). **MEDIDO** (3.21): en una WBI genuina de Sony `PA 0x80021000` tiene **datos**, no `0xFF` ni ceros ⇒ el contenido de esa página **no es contrato fijo** entre sellados | **ABIERTA**: falta el contenido de las 4 páginas en las dos imágenes + el mapa de lo que escribe Loader3 (`wbi`/`sleep`) en los primeros 224 KiB |
| 2 | `kernel:texto:__v7_setup_stack` | 1 | 2 | pila local de `v7_setup` durante la reanudación; `resume.S` la usa con `adr` | **VERIFICADO EN BYTES**: símbolo `t` en `0x40283b28` < `_etext` `0x40333024`; fuente OSS `arch/arm/mm/proc-v7.S:347,527`; ya en la lista blanca `VARIABLES_EN_TEXTO` | **CERRADA** (por diseño; el arnés la audita) |
| 3 | `kernel:texto:sleep_save_sp_local` | 1 | 1 | guarda el puntero de pila del `cpu_suspend` de cada sellado | **VERIFICADO EN BYTES**: `t` en `0x4005249c` < `_etext`; fuente `arch/arm/mach-cxd90014/resume.S:112,164` | **CERRADA** (por diseño) |
| 4 | `kernel:datos` | 36 | 4 918 | `.data`/`.bss` de la imagen (`0x40333024`…`0x4038a000`): contabilidad del kernel, `init`-time escribiendo en `.bss`, 13 palabras con pinta de reloj | **VERIFICADO EN BYTES** (límites): `_etext` = `0x40333024` (único símbolo `A` de kallsyms) y fin de imagen = base + `align(0x3512C0)` = `0x4038a000` ⇒ 87 páginas de datos, 36 distintas (41 %); las 763 de texto+rodata sólo difieren en 2 (las de las filas 2-3) ⇒ **la imagen es la misma**. **VERIFICADO EN BYTES**: 0 símbolos de datos en kallsyms (`A 1, r 8 842, R 144, t 9 859, T 6 890, W 139`; **0 `D/B/d/b`**) | **ABIERTA**: falta (a) un `vmlinux` con `.symtab` o un `/proc/kallsyms` con `KALLSYMS_ALL` **del kernel de la cámara**, y (b) las 36 VA del `--json`. Sin (a) no hay nombres posibles; sin (b) no hay palabras |
| 5 | `kernel:monton` | 4 913 | 2 442 097 | montón, `struct page`/`mem_map` y búferes: posiciones distintas ⇒ punteros distintos; páginas libres en un sellado y usadas en el otro | **MEDIDO** (tema 09): 1 069 288 de 2 442 097 palabras (44 %) son `centinela` (0 frente a valor), el patrón de página libre frente a usada; 4 913 de 42 467 páginas de la instantánea | **CERRADA-M**: el heap **es** la explicación y no es contrato con el hardware; no es nombrable palabra a palabra (misma carencia de símbolos que la fila 4) |
| 6 | `pila` | 807 | 499 481 | pilas de 8 KiB de cada hilo: punto de congelación distinto (la cámara se selló con `liro-kliro_*` despiertos) | **MEDIDO** (tema 09) + **VERIFICADO EN CÓDIGO**: `Imagen.pilas` añade **exactamente 2 páginas** por clave `(comm,pid)` y `hilos_wbi.mide_pid` exige pids **distintos** ⇒ 807 páginas implican **≥ 404 claves**, no 346 → C-66-3 | **CERRADA-M** (mecanismo) con la cifra corregida |
| 7 | `usuario` | 5 236 | 4 399 974 | sesión distinta: UI en pantalla + sesión fotográfica en la cámara frente a arranque limpio en el PC. Reparto del tema 09: `im.elf` 3 363, `system_server` 1 077, `scalaralauncher` 317, `arasoftkeyboard` 178, `zygote` 170, `avindex.process` 78; por mapeo `/dev/stream` 1 759, `libmpr.so` 1 276, `[anónimo]` 1 211, `dalvik-heap` 565, `dalvik-LinearAlloc` 285, `libObj.so` 27 | **VERIFICADO EN BYTES** para `libObj` (§5.2): 273 páginas escribibles, **68 812** reubicaciones en `.data.rel.ro` + 6 237 en `.got` + 2 913 en `.data` ⇒ si la base de carga difiriera cambiarían hasta ~217 páginas; sólo cambian 27 ⇒ misma base y **estado de sesión** (INFERENCIA fuerte). La tabla de factores aporta **como máximo 72 palabras** (los 72 punteros a nombre de sus 2 copias) y **0** en `id`/`índice`, que son constantes ⇒ los códigos del factor **no** cambiaron | **ABIERTA** en detalle: falta el `--json` (página, proceso, mapeo) y, sobre todo, el volcado palabra a palabra de las 27 páginas de `libObj` — que la herramienta **hoy no sabe hacer** (§9, `palabras()` no tiene rama `usuario:`) |

---

## 4. Las 37 clases de módulo, una por una

Presupuesto = palabras disponibles en `.data` + `.bss` + `.gnu.linkonce.this_module` del `.ko`
(**VERIFICADO EN BYTES**, `readelf`/`elftools` sobre los 53 `.ko` de
`firmware/extracted/fw321/…/nflasha15_unpacked_unpacked/kmod`; `upm.ko` sha256 `6072d9e5…`, **idéntico** al
`analysis/camera-extract/usr/kmod/upm.ko` que cita el tema 23 y al de `analysis/gui/g22/harness/stage/cam/`).
Palabras y reparto: tema 11 (§2-§4, MEDIDO con su propio script: `.data` 58 / `this_module` 443 / `.bss`
1 111, **0 fuera**, `.text` idéntico en los 37).

`libro` = `struct module`/`kobject` del cargador; `puntero` = dirección de este arranque (heap, buffers);
`dato` = escalar de hardware vivo o contador.

| # | clase | core (tema 11) | palabras | presupuesto | libro | puntero | dato | explicación del grupo `dato` (campo) | estado |
|---|---|---|---|---|---|---|---|---|---|
| 8 | `modulo:upm` | `0x3f326000` | 47 | 698 (`.data` 0x8c8 + `.bss` 0xf4 + this) | 11 | 32 | 4 | `g_bf+0x8` = `bfkey` (`3` `BF_KEY_POWER_SLIDE` cámara / `0` `BF_KEY_DEFAULT` PC), `g_bf+0x14` = máscara de causas (bits 19 y 21), `g_ps+0x8` = tipo de alimentación (1 `ACV` / 2 `BATTERY`), `dfs2010+0x14` = gear del DFS (7/8) | **CERRADA** (§5.3) |
| 9 | `modulo:nfc` | `0x3f344000` | 12 | 132 | 11 | 1 | 0 | sin `dato` | CERRADA-M |
| 10 | `modulo:grm_ma` | `0x3f34a000` | 15 | 136 | 11 | 3 | 1 | contador de reloj/IRQ (`0x19b42808` frente a `0x19b22808`) | CERRADA-M |
| 11 | `modulo:grm_gles` | `0x3f353000` | 16 | 133 | 13 | 3 | 0 | sin `dato` | CERRADA-M |
| 12 | `modulo:hdmi` | `0x3f358000` | 35 | 5 807 | 13 | 17 | 5 | espejo de registros: `hdmi_inter_shadow+0x308`, `Ghdmi_data+0x9c/0xa0/0xa8/0xac` | CERRADA-M |
| 13 | `modulo:cec` | `0x3f37f000` | 32 | 1 029 | 11 | 13 | 8 | `cec_inter_shadow+0x2dc`, `g_cec_core_tx_control+0x3fc`, `.bss+0x0/0x90/0x94/0x2b0` | CERRADA-M |
| 14 | `modulo:accel` | `0x3f394000` | 13 | 132 | 11 | 2 | 0 | sin `dato` | CERRADA-M |
| 15 | `modulo:mag` | `0x3f39a000` | 13 | 127 | 11 | 2 | 0 | sin `dato` | CERRADA-M |
| 16 | `modulo:compass` | `0x3f3a0000` | 13 | 118 | 11 | 2 | 0 | sin `dato` | CERRADA-M |
| 17 | `modulo:mcmn_drv` | `0x3f3a4000` | 91 | 644 | 13 | 78 | 0 | sin `dato` | CERRADA-M |
| 18 | `modulo:ms_drv` | `0x3f3bb000` | 21 | 1 330 | 13 | 8 | 0 | sin `dato` | CERRADA-M |
| 19 | `modulo:mmc_drv` | `0x3f3f1000` | 33 | 1 281 | 11 | 22 | 0 | sin `dato` | CERRADA-M |
| 20 | `modulo:sprop` | `0x3f410000` | 12 | 108 | 11 | 1 | 0 | sin `dato` | CERRADA-M |
| 21 | `modulo:liro` | `0x3f416000` | 18 | 1 870 | 13 | 5 | 0 | sin `dato` | CERRADA-M |
| 22 | `modulo:wlanMemoryAllocator` | `0x3f429000` | 14 | 80 (`.data` 0 + `.bss` 20 B) | 11 | 3 | 0 | todo en `this_module` | CERRADA-M |
| 23 | `modulo:devno` | `0x3f000000` | 12 | 300 | 12 | 0 | 0 | sólo libro del cargador | CERRADA-M |
| 24 | `modulo:dmac` | `0x3f004000` | 14 | 367 | 14 | 0 | 0 | sólo libro del cargador | CERRADA-M |
| 25 | `modulo:ldec` | `0x3f00a000` | 14 | 169 | 13 | 0 | 1 | descriptor DMA `0x18b80a44`/`0x18595a44` (longitud + dirección) | CERRADA-M |
| 26 | `modulo:lld` | `0x3f00f000` | 30 | 236 | 13 | 5 | 12 | copia del *devinfo* de la NAND (`+0x10/0x14/0x1c/0x20`: `0x800`/`0x1000`, `0x2e`/`0x56`, `0xc350`/`0x186a0`) | CERRADA-M |
| 27 | `modulo:nand` | `0x3f01f000` | 136 | 1 162 | 12 | 90 | 34 | `g_dev+0xc4/0xc8/0xe8/0x150`, `.data+0xc0`, `init_param+0xedc`, `init_reg_param+0xefc…0xf1c` | CERRADA-M |
| 28 | `modulo:osal_utm` | `0x3f045000` | 12 | 107 | 11 | 1 | 0 | sin `dato` | CERRADA-M |
| 29 | `modulo:osal_uipc` | `0x3f049000` | 258 | 1 550 | 13 | 227 | 18 | `rtpool`, `vpool`, `uipc_stat` (contabilidad del pool) + base del pool `0x4d000000`(PC)/`0x40a80000`(cámara) | CERRADA-M |
| 30 | `modulo:utimer` | `0x3f056000` | 186 | 2 259 | 11 | 170 | 5 | 3 timetags (`0x016cbe66`/`0x0384aafe`) | CERRADA-M |
| 31 | `modulo:backup` | `0x3f05f000` | 17 | 1 330 | 14 | 3 | 0 | sin `dato` | CERRADA-M |
| 32 | `modulo:osal_ulogio` | `0x3f078000` | 25 | 320 | 12 | 9 | 4 | 3 × `0x040cd010`/`0x04081010` + fin de traza | CERRADA-M |
| 33 | `modulo:input` | `0x3f084000` | 21 | 175 | 12 | 8 | 1 | contador `0xffff940b`/`0xffffa14d` | CERRADA-M |
| 34 | `modulo:udate` | `0x3f08d000` | 16 | 163 | 12 | 2 | 2 | segundos desde el arranque (`0x45da09`≈52,9 d / `0x55602d`≈64,8 d) y nº de arranques (19/53) | CERRADA-M |
| 35 | `modulo:indctr` | `0x3f093000` | 16 | 127 | 11 | 5 | 0 | sin `dato` | CERRADA-M |
| 36 | `modulo:i2c` | `0x3f098000` | 26 | 148 | 11 | 3 | 12 | estado del adaptador (nº de dispositivos, reintentos, flags; `0x41720087`) | CERRADA-M |
| 37 | `modulo:sircs` | `0x3f09f000` | 15 | 213 | 11 | 4 | 0 | sin `dato` | CERRADA-M |
| 38 | `modulo:stream` | `0x3f0a5000` | 14 | 135 | 11 | 3 | 0 | sin `dato` | CERRADA-M |
| 39 | `modulo:stream2` | `0x3f0a9000` | 13 | 155 | 11 | 2 | 0 | sin `dato` | CERRADA-M |
| 40 | `modulo:usb_portMonitor` | `0x3f0ad000` | 13 | 160 | 11 | 2 | 0 | sin `dato` | CERRADA-M |
| 41 | `modulo:usbg_sen` | `0x3f0b3000` | 19 | 2 299 | 13 | 6 | 0 | sin `dato` | CERRADA-M |
| 42 | `modulo:usb_extcmd` | `0x3f0bf000` | 14 | 119 | 13 | 1 | 0 | sin `dato` | CERRADA-M |
| 43 | `modulo:kikilog` | `0x3f0c5000` | 18 | 306 | 13 | 3 | 2 | `.data+0xe4` / `notify_thread_qid` (`0x01106091`/`0x01106093`) | CERRADA-M |
| 44 | `modulo:dmm` | `0x3f0d2000` | 338 | 568 077 | 14 | 24 | 300 | mapa/estadísticas del gestor multimedia (bloque `.bss` `0x11c…0x80d54`, depende del `DmmConfig` y de la carga) | CERRADA-M |

**Comprobado en esta entrega: los 37 presupuestos se cumplen** (ninguna clase declara más palabras de las
que caben en `.data`+`.bss`+`this_module`; el módulo más ajustado es `wlanMemoryAllocator` con 80 palabras
disponibles para 14, y el más holgado `dmm` con 568 077 para 338). Es una condición **necesaria**, no
suficiente: no prueba el *contenido*, pero descarta el error grueso de contar palabras donde no hay sitio.

---

## 5. Verificaciones nuevas de este tema (bytes, hoy, sin cámara)

### 5.1 La tabla de factores de `libObj.so` — C-1 confirmada y afinada

**VERIFICADO EN BYTES** (`firmware/extracted/fw321/…/lib/libObj.so`, sha256 `8e8a937a…`, **idéntico** a
`analysis/rea-independent/input/libObj.so`). Dos copias idénticas de 36 entradas × 12 B:

| copia | offset de fichero | VA | sección | layout |
|---|---|---|---|---|
| 1 | `0xfcc1a0` | `0xfd41a0` | `.data.rel.ro` (VA = offset + `0x8000`) | `[u32 id][u32 índice][u32 ptr_nombre]` |
| 2 | `0xfcc350` | `0xfd4350` | `.data.rel.ro` | ídem (`cmp` de 432 B: **iguales** byte a byte) |

| id | nombre | índice de tabla |
|---|---|---|
| `0x0a` (10) | `OFF_BY_CEC_STB` | 19 |
| **`0x13` (19)** | **`OFF_BY_BOX_THERMAL`** | 6 |
| **`0x1d` (29)** | **`OFF_BY_MEDIA_THERMAL`** | 20 |

⇒ **C-1 correcta**: los informes 12 y 17 daban la tabla desplazada; el `0x13` de CAM-418 es
`OFF_BY_BOX_THERMAL`, el termistor de caja. Coincide además con `analysis/emu-wbi-100/factores_apagado.json`
(mismo sha256, mismos ids e índices) y con el emisor medido: `k_upm_apicb_heat_alert_self_get` `+0x1fc`.

*Aviso de lectura*: el JSON dice `nombres_seccion: ".rodata (VA==offset en el primer LOAD)"`. Eso vale para
las **cadenas**; la **tabla** está en `.data.rel.ro` y su VA es `offset + 0x8000`. Quien resuelva la tabla
por `VA == offset` leerá 32 KiB antes y verá otra cosa (me pasó en la primera pasada).

### 5.2 `libObj.so`: por qué 27 páginas y no 200

**VERIFICADO EN BYTES** (mismo `.so`):

| sección | tamaño | páginas de 4 KiB tocadas | reubicaciones (`.rel.dyn`) |
|---|---|---|---|
| `.data.rel.ro` | `0x5a090` | 91 | **68 812** |
| `.got` | `0x8750` | 10 | 6 237 |
| `.data` | `0x73588` | 116 | 2 913 |
| `.text` | `0xae6a1c` | 2 792 | 2 180 |
| `.rodata` | `0x2c8a1a` | 713 | 1 586 |
| `.bss` | `0x3a328` | 59 | — |
| **PT_LOAD escribible** | `0x11062c` | **273 distintas** (`.init_array` 1 + 91 + 10 + 116 + 59 = 277 tocadas; 4 compartidas en los bordes) | 75 000 en total |

INFERENCIA (aritmética): si `libObj` estuviera cargado en **otra** dirección en cada imagen, las ~69 000
reubicaciones cambiarían (las 91 páginas de `.data.rel.ro`, las 10 de `.got` y buena parte de las 116 de
`.data`: hasta ~217 de las 273). Sólo cambian **27** ⇒ misma base de
carga y diferencias de **estado de sesión**. Corolario para el tema 09: la frase «no por las constantes de la
tabla» ahora tiene prueba: la tabla sólo puede aportar **72 palabras** (los `ptr_nombre` de las dos copias) y
**cero** en `id`/`índice`, que son bytes constantes del fichero.

### 5.3 `upm.ko`: las 4 palabras y el camino del `0x13` (verificación independiente)

**VERIFICADO EN BYTES** (`upm.ko`, sha256 `6072d9e5…`):

- `g_bf` = `OBJECT` en `.data` `+0x5e8`, tamaño 32 B; `g_ps` = `.data` `+0x660`, 24 B; `.data` = `0x8c8`,
  `.bss` = `0xf4`. `0x5f0` = `g_bf+0x8`, `0x5fc` = `g_bf+0x14`, `0x668` = `g_ps+0x8`, `0x68c` = `dfs2010+0x14`.
- `.rel.data` tiene **10** reubicaciones (`0x834, 0x838, 0x870, 0x89c, 0x8a0, 0x8a4, 0x8ac, 0x8b0, 0x8bc,
  0x8c0`) y **ninguna** cae en las 4 palabras ⇒ **no son reubicaciones de carga**: son estado escrito en
  marcha (coherente con «43 punteros de heap + 4 de estado» del tema 09).
- Referencias a `.data` desde `.text` resueltas por `.rel.text` (sección símbolo + sumando):
  - `g_bf` (`+0x5e8`): 7 sitios en `k_upm_apicb_boot_factor`, `k_upm_exit_boot_factor`,
    `k_upm_init_boot_factor`, `k_upm_setup_boot_factor`; `+0x5f4` y **`+0x5fc`** sólo en
    `k_upm_setup_boot_factor`.
  - `g_ps` (`+0x660`): `k_upm_Backup_read_power_status`, `k_upm_apicb_power_status`,
    `k_upm_exit_power_status`, `k_upm_init_power_status`; `+0x664` en `k_upm_notify_power_status`;
    `+0x5a0` (otro bloque) y **`g_ps` por símbolo** en `k_mss_fire_all_expired_nr` (`0xa928`).
  - `dfs2010` (`+0x678`): 13 sitios (`k_dfs_add_ng`, `k_dfs_apicb`, `k_dfs_close_nr`,
    `k_dfs_disable_handler`, …).
  - `g_off_factor` (`+0x608`): `add_off_factor`, `del_off_factor`, `del_all_off_factor`, `clear_hcrn` y
    `k_upm_off_factor_handler_inactive` (`0xfd68`) — el literal que cita el tema 23.
  - **`k_upm_apicb_heat_alert_self_get` (`0x520…0x7c8`, el que emite el `0x13` en `+0x1fc` = `0x71c`) no
    tiene NI UNA referencia a `.data`**: sólo llamadas a `osal_valloc_msg_wait`/`osal_snd_msg`/
    `osal_free_msg`. El factor que emite sale de su argumento, no de `g_bf`/`g_ps`/`dfs2010`.
  - `upm_calc_heat_alert_box` (`0x6968…0x6c6c`) sólo referencia `.data+0x50` (el bloque térmico se toca por
    base + desplazamiento de registro, por eso las reubicaciones no lo ven).

⇒ **Ninguna de las 4 palabras puede producir el `0x13`**, y el tema 23 explica qué es cada una. La clase
`modulo:upm` pasa a **CERRADA** y las «4 candidatas» del tema 09 §6 a **0**.

### 5.4 kallsyms: el inventario de símbolos, con tipos

**VERIFICADO EN BYTES** (`analysis/camera-dumps/senser-shell-20261020-180946/shell.txt`, 25 875 líneas de
símbolo, sin `\r`):

| tipo | nº |
|---|---|
| `t` (local texto) | 9 859 |
| `T` (global texto) | 6 890 |
| `r` (local rodata) | 8 842 |
| `R` (global rodata) | 144 |
| `W` (weak) | 139 |
| `A` (absoluto) | 1 (`_etext` = `0x40333024`) |
| **`D/d/B/b` (datos/bss)** | **0** |

`_stext` = `0x40038160`; `__start_rodata` = `0x4028b000`; `__end_rodata` = `0x40333000`. Las tres variables
en texto: `cxd90014_ssboot_stat` `T 0x400523a0`, `sleep_save_sp_local` `t 0x4005249c`,
`__v7_setup_stack` `t 0x40283b28` — todas por debajo de `_etext`, como sostiene el tema 09. Y la conclusión
del §7.1 del tema 09 (no hay con qué nombrar `kernel:datos`) queda **confirmada**: no es un fallo de la
herramienta, es que el kernel no tiene símbolos de datos en ninguna fuente disponible.

### 5.5 Tercera muestra: la WBI 3.21 del actualizador

**MEDIDO** (`firmware/extracted/wbi321/`, 1 164 secciones): `PA 0x80021000` (una de las cuatro páginas de
`kernel:reservado`) contiene **datos** (`a3041470 506826b1…`), ni `0xFF` ni ceros; ninguna de las 1 164
secciones es `0xFF` y 61 son todo ceros. No sirve como referencia del 4.11 (otra versión, otro formato de
secciones: 1 164 trozos de hasta 917 504 B frente a las 970 del 4.11 y 1 007 del 4.20), pero **sí** descarta
que el relleno `0xFF` sea el estado «normal» de esa página.

---

## 6. Correcciones al tema 09

| # | dónde | dice | queda |
|---|---|---|---|
| **C-66-1** | §1 y §6 | «Diferencias que no se pueden declarar inocuas: 4 palabras de `upm.ko:.data`» / «Candidatas al apagado: 4» | **0 candidatas**. Las 4 palabras son `bfkey`, máscara de causas de arranque, tipo de alimentación y gear del DFS (tema 23) y **el emisor del `0x13` no lee `.data`** (§5.3, VERIFICADO EN BYTES). Se mantiene como está el resto de §6 (batería sin palabras de estado distintas) |
| **C-66-2** | §3 | total «7 367 882 palabras» | la suma de las siete filas da **7 349 655**: el total declarado tiene **18 227 palabras de más** (0,25 %). Las **páginas sí cuadran** (11 082). No se puede decir en qué fila está el desvío sin el `--json` |
| **C-66-3** | §3 | «`pila` (807 páginas de 346 tareas)» y reparto con 7 tipos | (a) con 2 páginas por clave `(comm,pid)` y pids distintos, **807 páginas ⇒ ≥ 404 claves**; «346 tareas» no puede ser el número de claves. (b) el reparto de esa fila suma **499 459** frente a las 499 481 declaradas: faltan **22** palabras de un tipo que no se listó (candidato obvio: `puntero-modulo`, que en las otras filas aparece) |
| **C-66-4** | §4 fila 6 vs tema 11 | por módulo: `utimer` 187, `nand` 137, `mcmn_drv` 92, `hdmi` 36, `i2c` 27, `ms_drv` 22, `cec` 5; total 1 636 | el tema 11 mide, sobre las **mismas** imágenes y los **mismos** `.ko`, `utimer` 186, `nand` 136, `mcmn_drv` 91, `hdmi` 35, `i2c` 26, `ms_drv` 21, **`cec` 32**, total **1 612**. Hay un **+1 sistemático** en 6 clases y **−27 en `cec`**; la diferencia de totales es de **24 palabras**. Causa probable (INFERENCIA): `diff_ram` compara **páginas** del `module_core` completo (incluida la cola `.symtab/.strtab/.shstrtab` que copia el cargador) y el tema 11 compara **secciones** (`.data`/`this_module`/`.bss`). Se resuelve con los dos `--json` (§8) |
| **C-66-5** | §5 | «`libObj` 27 páginas de `.data`/`.bss` … no por las constantes de la tabla» | correcto en el fondo y ahora **acotado**: 273 páginas escribibles distintas (`.data.rel.ro` 91, `.got` 10, `.data` 116, `.bss` 59, `.init_array` 1), 27 distintas = 10 %; la tabla sólo aporta ≤72 palabras y 0 en `id`/`índice` (§5.2). «27 páginas de `.data`/`.bss`» se queda corto: el reparto exacto por sección no se puede saber sin las VAs |
| **C-66-6** | §7.1 | «`shell.txt` sólo trae `t/T/r/R` (0 entradas `D/B/d/b`)» | exacto en lo esencial, incompleto: hay además **`W` 139** y **`A` 1** (`_etext`). La conclusión (no hay símbolos de datos) **no cambia** (§5.4) |

---

## 7. Las que siguen abiertas, con el dato exacto que falta

| # | clase | qué falta exactamente | cómo se cierra |
|---|---|---|---|
| **A-1** | `kernel:datos` (36 págs / 4 918 pal.) | (a) un `vmlinux` con `.symtab` **del kernel de la cámara** o un `/proc/kallsyms` con `KALLSYMS_ALL`; (b) las 36 VA y sus palabras (`--json` + `--palabras kernel:datos`) | con (a) se nombran las 36 páginas por símbolo; con (b) se dice qué campo cambia. Sin (a) el techo es «es `.data`/`.bss` del kernel», que es lo que ya dice el tema 09 |
| **A-2** | `usuario` (5 236 págs / 4 399 974 pal.) — mismo hueco que señala el tema 60 §8.5 | (a) el `--json` con `usuario.procesos` y `usuario.mapeos` **por página** (hoy el JSON sólo trae contadores); (b) un `--palabras usuario:libObj` que **la herramienta no tiene** (§9); (c) idealmente los símbolos de `libObj`/`im.elf` para VA→símbolo | primero (b): con `libObj` resuelto se cierra o se abre el bloque de 27 páginas (10 % de sus páginas escribibles). Después `im.elf` (3 363 págs) por mapeo |
| **A-3** | `kernel:reservado` (4 págs / 1 546 pal.) | las 4 páginas (`VA 0x40021000/0x4002e000/0x40034000/0x40037000`) en las dos imágenes + el mapa de lo que escribe el cargador en los primeros 224 KiB de DRAM | `--palabras kernel:reservado` en las dos imágenes y comparar con `resume.S`/`wbi` (§5.5: en la WBI 3.21 esa página tiene datos, no `0xFF`) |
| **A-4** | aritmética del censo | `--json` de la corrida del tema 09 para ver en qué clase están las **18 227** palabras del desvío y las **22** de `pila` | sumar `paginas` y `palabras` del JSON y comparar con la tabla §3 |
| **A-5** | reconciliación tema 09 ↔ tema 11 | los dos `--json` (`diff_ram --json` y `test_emu_wbi_11_modulos.py --tabla --json`) de la **misma** pareja de imágenes | la diferencia debe ser exactamente la cola del `module_core` que el tema 11 excluye; si no, hay un fallo en uno de los dos comparadores |
| **A-6** | *(nueva)* `modulo:upm` a nivel de campo | para pasar de «bloque» a «campo» en los módulos (los 760 `puntero` y los 409 `dato`) hace falta desensamblado, no reubicaciones (el código accede por base + desplazamiento de registro, §5.3) | no es necesario para el criterio 3: los 4 campos de `upm` ya están nombrados por el tema 23 |

**Lo que NO queda abierto**: ni una sola clase se sostiene sobre «no lo sé». Las 44 tienen causa mecánica
nombrada; de ellas 41 tienen además atribución (símbolo, sección o presupuesto medido).

---

## 8. Reproducir / cerrar (comandos exactos)

```bash
# 0) los árboles con datos: el repo del arnés NO tiene las imágenes (§1).
cd /home/nicolas/Documentos/a6000/sony-a6000-electronic-shutter   # o donde estén las dos WBI
export PATH=/home/nicolas/.venvs/a6000/bin:$PATH

# 1) el diff completo (necesita las DOS imágenes; hoy faltan: FileNotFoundError en carga())
.venv/bin/python scripts/wbi/diff_ram.py \
  --a build/wbi_propio/cfw-420-sellada-pc-a5/package-4.20/firmware_packed.dat \
  --b analysis/camera-dumps/20261128-411-wbi1 \
  --json /tmp/diff-420-vs-411.json --top 40

# 2) A-4: la aritmética del censo (esto es lo que cierra C-66-2 y C-66-3)
python3 - <<'PY'
import json; d=json.load(open('/tmp/diff-420-vs-411.json'))
print(sum(v['paginas'] for v in d.values()), sum(v['palabras'] for v in d.values()))
print(len([k for k in d if k!='usuario' and k!='_usuario']), 'clases no-usuario')
PY

# 3) A-1 / A-3: palabras de una clase
.venv/bin/python scripts/wbi/diff_ram.py --a … --b … --palabras kernel:datos   --max-palabras 4000
.venv/bin/python scripts/wbi/diff_ram.py --a … --b … --palabras kernel:reservado

# 4) A-5: los módulos, con el otro comparador
.venv/bin/python tests/test_emu_wbi_11_modulos.py --pc <DAT|WBI|carpeta> \
  --camara analysis/camera-dumps/20261128-411-wbi1 --tabla --json /tmp/modulos-11.json

# 5) la tabla de factores (no necesita imágenes; ya ejecutado en este tema)
python3 - <<'PY'
import struct
from elftools.elf.elffile import ELFFile
P="firmware/extracted/fw321/firmware.tar_unpacked/0700_part_image/dev/nflasha15_unpacked_unpacked/lib/libObj.so"
raw=open(P,'rb').read(); e=ELFFile(open(P,'rb'))
dr=e.get_section_by_name('.data.rel.ro'); delta=dr['sh_addr']-dr['sh_offset']
for base in (0xfcc1a0,0xfcc350):
    for i in range(36):
        w0,w1,w2=struct.unpack_from('<III',raw,base+i*12)
        print(f"0x{base:x} i={i:2d} id={w0:2d} nombre={raw[w2:raw.find(b'\0',w2)].decode('latin1')}")
PY
```

---

## 9. Cambios propuestos a las herramientas (NO aplicados)

1. **`diff_ram.palabras()` no tiene rama `usuario:`** — el `--palabras usuario:libObj` que pide el tema 09
   §11 devuelve vacío en silencio. Es el único bloqueo de A-2 que se arregla con código:

```diff
--- a/scripts/wbi/diff_ram.py
+++ b/scripts/wbi/diff_ram.py
@@ def palabras(im_a: Imagen, im_b: Imagen, clase: str, tope: int) -> list[str]:
     if clase.startswith("modulo:"):
         ...
+    elif clase.startswith("usuario:"):
+        # `usuario:<proceso>`: misma (proceso, VA) en las dos imágenes, palabra a palabra.
+        proc = clase.split(":", 1)[1]
+        ia = {va: pa for pa, (va, p, _) in im_a.usuario.items() if p == proc and pa in im_a.paginas}
+        ib = {va: pa for pa, (va, p, _) in im_b.usuario.items() if p == proc and pa in im_b.paginas}
+        for va in sorted(set(ia) & set(ib)):
+            pa, pb = im_a.paginas[ia[va]], im_b.paginas[ib[va]]
+            if pa == pb:
+                continue
+            for o in range(0, 4096, 4):
+                x, y = struct.unpack_from("<I", pa, o)[0], struct.unpack_from("<I", pb, o)[0]
+                if x != y:
+                    linea(va + o, x, y, f"{proc}:{im_a.mapeo_de(proc, va + o)}")
+                    if len(out) >= tope:
+                        return out
```

2. **Invariantes del censo**: al final de `main()`, comprobar `suma(paginas) == print` y
   `suma(palabras) == print` y **abortar con código ≠ 0** si no cuadran. Habría cazado C-66-2 en el acto.
3. **`--paginas CLASE`**: volcar (VA, proceso, mapeo, sección) de cada página distinta. Hoy el JSON guarda
   sólo las primeras 400 VA y no dice la sección de usuario; sin esto A-2 tampoco se cierra.
4. **`audita_wbi`**: **no** añadir `CAMPOS_ESTADO_UPM` del tema 09 §9 como «fallo». El tema 23 demostró que
   esas 4 palabras son `bfkey`/máscara/PS/DFS y el §5.3 que el emisor del `0x13` no las lee: como fallo daría
   un falso positivo permanente en cualquier WBI sellada en el PC. Como **informativo** (`--estado-upm`) sí
   vale.

---

## 10. Comprobaciones de esta entrega

- **Tests del tema 09, ejecutados (MEDIDO)**: sin preparar el entorno fallan en colección
  (`ModuleNotFoundError: No module named 'e25_27'`, que vive en `a6000-arnes/scripts/e25_27`). Con
  `PYTHONPATH=a6000-arnes/scripts:a6000-arnes/references/fwtool` y el intérprete del venv de `a6000-arnes`
  (pyelftools 0.33): **6 pasan, 1 falla**, y el que falla es
  `test_mod_de_upm_tiene_su_data_y_sus_dos_bloques_de_estado` → `D.ko("upm") is None`, es decir **por el dato
  que falta** (`KO_DIRS` apunta a `analysis/camera-extract/usr/kmod`, ausente, §1), no por lógica. El
  clasificador `clase_valor`, el anclaje por contenido y las cuatro formas de `carga()` están en verde.
- Scripts de verificación usados (fuera del repo, en `/tmp`: `libobj_check.py`, `libobj_tabla.py`,
  `lb3.py`, `lb4.py`, `lb5.py`, `mods.py`, `upm_heat2.py`, `upm_mss.py`), con
  `/home/nicolas/a6000-arnes/.venv/bin/python` (pyelftools 0.33): 0 fallos propios.
- Sumas y recuentos verificados a mano: páginas del censo (11 082 ✔), palabras (7 349 655 ≠ 7 367 882),
  presupuestos de los 37 módulos (37/37 ✔), tipos de kallsyms (25 875 símbolos, 0 de datos).
- **Introspección de la herramienta** (MEDIDO, `inspect.getsource`): `diff_ram.palabras()` tiene sólo dos
  ramas (`modulo:*` y `kernel:{datos,texto,reservado,monton}`); no hay rama `usuario:*`, así que el
  `--palabras usuario:libObj` que pide el tema 09 §11 devuelve vacío (§9).
- Todo lo citado de los temas 09/11/23 va atribuido; **nada de este informe depende de haber arrancado QEMU
  ni de haber tocado la cámara**.

---

## 11. Impacto en el criterio 3

El criterio 3 (`audita_wbi --veredicto` con 0 casillas sin explicar) **no depende de este tema**: sus 20
casillas son las del arnés de auditoría, no el diff de RAM. Lo que este tema cambia es la **lectura** del
diff, y en tres direcciones:

1. **A favor**: las «4 candidatas al apagado» desaparecen. El diff ya **no** señala a `upm`: los cuatro
   campos son estado de arranque/alimentación/DFS y el emisor del `0x13` no lee `.data`. La cadena causal de
   CAM-418 sigue siendo la temporal (fase del LC respecto de `ACT_ALL`, temas 50-56), no un valor de RAM.
2. **En contra de dar el tema por cerrado**: 5 236 de las 11 082 páginas (47 %) y 4,4 de las 7,3 M de
   palabras (60 %) son **userland**, y el único sitio de userland que el tema 09 marcaba como crítico
   (`libObj`, tabla de factores) está acotado pero **no cerrado palabra a palabra**. Mientras no exista
   `--palabras usuario:*` (§9), la frase «0 sin explicar» seguirá apoyándose en el reparto por proceso y
   mapeo, no en símbolos.
3. **Para el tablero**: la fila del tema 09 puede mantener «0 clases sin explicar» **si** se le añade la
   apostilla «0 sin mecanismo, 3 sin atribución (A-1/A-2/A-3)» y la nota de que hoy el diff **no es
   reproducible** en el árbol del arnés por falta de las dos imágenes. La integración de esa fila la hace el
   orquestador (no se toca `tablero.md` desde aquí).
