# F4 — el handle del YC, resuelto: **es un slot importado y está a cero en los bytes** (05-12-2026)

**Respuesta corta.** `FUN_43561604` **no decodifica el handle**: son 10 instrucciones que hacen `blx` a la casilla `+0x308` de
una **tabla de servicios importados** del propio módulo, y esa casilla (`0x435413BC`) vale **cero en el fichero de firmware**.
De los 70 thunks de `av-cam` con ese patrón, **los 70 slots están a cero** en los 11,4 MB. El mensaje de 0x54 B que va al motor
JPEG lleva el handle en `+0` y en `+4` el búfer de **salida** (`ctx+0x4ECC`), y **ningún otro campo es una dirección**: el plano
Y de entrada no está, en ninguna forma, en el espacio de direcciones de `av-cam`. Por eso **no se instala gancho**: el puntero, el
paso y el formato del plano Y no se pueden sacar de los bytes, y escribir en un puntero supuesto congela la cámara.

Código: `scripts/lut/yc_handle_rea.py` (nuevo, reproducible, sin dependencias fuera de la biblioteca estándar).
Regresión: 4 casos nuevos en `tests/lut/test_grano_avcam.py` (23 en total).

## 1. `FUN_43561604` = `*(tabla de servicios + 0x308)`, con `r0` intacto

La cadena, instrucción por instrucción (`python3 scripts/lut/yc_handle_rea.py`):

```
0x43561604: 08b5        push {r3, lr}
0x43561606: 4b04        ldr  r3, [pc, #0x10]   ; literal 0x00ABD8D6 (relativo)
0x43561608: 4a04        ldr  r2, [pc, #0x10]   ; índice del GOT 0x16DC
0x4356160a: 447b        add  r3, pc            ; GOT del módulo = 0x4401EEE4
0x4356160c: 589b        ldr  r3, [r3, r2]      ; *(GOT) = 0x43541000 = cabecera de av-cam
0x4356160e: 695b        ldr  r3, [r3, #0x14]   ; tabla de servicios = 0x435410B4
0x43561610: d3f80833    ldr.w r3, [r3, #0x308]; casilla 0x435413BC = 0x00000000 en el fichero
0x43561614: 9847        blx  r3                ; r0 (el handle) pasa tal cual
0x43561616: 08bd        pop  {r3, pc}
```

Cuatro precisiones que **corrigen** lo que decía `docs/gui/g65` §2 y el §2.2 del informe de F3:

1. **No es una «tabla virtual de C++ elegida en ejecución»**: `*(GOT)` no es un singleton, es la **cabecera del propio módulo**
   `av-cam` (`0x43541000`: `ea00000a` = `b 0x43541030`, `4c49524f` = `"ORIL"`, versión `4`, y los ocho punteros de los stubs
   `0x43541044…0x435410A0`; comprobado con `b … 0x43541030` + `push {r4-r12,lr}; blx …; pop`). Su palabra `+0x14` es la tabla
   de servicios.
2. **`add r3, pc` lee la dirección de la instrucción + 4 sin alinear** (`0x4356160E`): es la única forma de que `0xABD8D6 +
   0x4356160E = 0x4401EEE4` cuadre con el índice `0x16DC` → `0x440205C0`, que **contiene `0x43541000`**. Ghidra lo decompila
   igual (`*(DAT_43561618 + 0x4356160e + DAT_4356161c)`), y así lo confirma REA: es la cadena de `FUN_43561604`.
3. **La casilla está a cero**: `0x435413BC` = `0x00000000` en el fichero. El barrido de la tabla entera
   (`0x435410B4…0x435414B4`, 0x400 B) da **8 palabras no nulas** — y ninguna es la del YC; son un descriptor de regiones
   (`0x43FA8F00`, `0x75FE4`, `0x43CFE37F`, `0x244D5A`, `0x4409CE00`, `4`, `0x44140FFC`, `4`).
4. **70 de 70 thunks con el mismo patrón tienen el slot a cero.** El patrón (`push {r3,lr}` + dos `ldr` de literales + `add r3,pc`
   + `ldr r3,[r3,r2]` + `ldr r3,[r3,#0x14]` + `ldr.w r3,[r3,#slot]` + `blx r3` + `pop {r3,pc}`) aparece 70 veces en `av-cam`,
   con slots desde `+0x080` hasta `+0x318`; **ninguno** está resuelto en el fichero. Es la tabla de importación del módulo,
   rellenada por el cargador, no una vtable.

## 2. Nadie escribe esa casilla en los bytes del firmware

`yc_handle_rea.escritores_de_la_casilla()` hace las cuatro comprobaciones que cerrarían el caso si fallaran:

| Búsqueda | Resultado |
|---|---|
| literales de 32 bits con `0x435413BC` en los 11,4 MB | **ninguno** |
| `movw`/`movt` que construyan `0x435413BC` | **ninguno** |
| `str`/`strh`/`strb` con desplazamiento `0x308` | 29 sitios, **ninguno alcanza la casilla** |
| literales de `0x435410B4` (la tabla) | **uno**: la palabra `+0x14` de la cabecera, en `0x43541014` |

Es decir: para escribir esa casilla habría que cargar primero la tabla, y la tabla solo se nombra a sí misma desde la cabecera.
**No hay código en `av-cam` que pueda escribirla**: la rellena el cargador del módulo (o no se rellena nunca, y la cámara no
tendría JPEG). Cualquier valor que se pusiera ahí a mano antes de la carga sería pisado, y poner un puntero supuesto en su lugar
es exactamente lo que congela la cámara.

## 3. El mensaje de 0x54 B al motor JPEG: handle y **salida**, ninguna entrada

Marco del JPEG (`0x438C6E90…0x438C6FBC`), leído instrucción por instrucción con `yc_handle_rea.mensaje_jpeg()`; los campos que
se escriben en `sp+0x90`:

| Campo | Bytes | Instrucción | Qué es |
|---|---|---|---|
| `+0x00` | 2 | `0x438C6F18` `strh.w r0,[sp,#0x90]` | **handle del YC** (u16 devuelto por `FUN_437FAF0C`) |
| `+0x04` | 4 | `0x438C6F22` `str r3,[sp,#0x94]` | búfer de **salida** del JPEG, `[ctx+0x4ECC]` (CPU) |
| `+0x08` | 2 | `0x438C6F2A` | u16 de `[ctx+0x4B08]` |
| `+0x0C` | 4 | `0x438C6F20` | 0 |
| `+0x10` | 4 | `0x438C6F3A` | tamaño máximo, `FUN_437F8244(ctx)` |
| `+0x14` | 4 | `0x438C6F32` | 0 |
| `+0x18` | 4 | `0x438C6F40` | copia de 4 B de `ctx+0x4F06` (`memcpy` `0x439C5320`) |
| `+0x1C` | 4 | `0x438C6F46` | copia de 4 B de `ctx+0x4F06` |
| `+0x20` | 1 | `0x438C6F50` | 2 o 3 según `[ctx+0x1E0] == 0x15` |
| `+0x21` | 1 | `0x438C6F5A` | byte de `FUN_437FA758([ctx+0x34])` |
| `+0x22` | 1 | `0x438C6F64` | 0 |

El mensaje se declara de **0x54 B** (`local_80 = 0x54` en `FUN_438C6D30`) y el único puntero que lleva es el de salida. Por eso
la conclusión de F3 §2.2 queda afinada: no es que «la dirección viva en un objeto que se construye y se destruye», es que **la
dirección del plano Y no cruza nunca el espacio de direcciones de `av-cam`**: el YC entra por referencia opaca al servicio
importado y el resultado (el JPEG) vuelve a memoria de la CPU. `av-cam` no ve los píxeles.

## 4. El handle, el rango y el formato: qué falta exactamente

- **Qué devuelve el handle.** Nada que `av-cam` pueda interpretar: `FUN_43561604(handle)` es
  `(*(tabla_de_servicios + 0x308))(handle)`, y esa implementación **no está en el binario**. El propio transporte del servicio de
  memoria (el que abriría un mapeo para la CPU) es también un slot importado: `FUN_43902DF8` → `FUN_43561524` →
  `*(tabla + 0x2E4)` = `0x43541398` = **cero** en el fichero (S33 §«contrato AllocShare» ya lo documentó: `open=0` en los dos
  callsites, es decir, **sin mapeo a la CPU**).
- **Paso, ancho/alto y formato.** No están en `av-cam`: el mensaje no lleva ni una dimensión del YC (solo `+0x20` = 2 o 3, que es
  un discriminante de modo, no un formato de plano: depende de `[ctx+0x1E0] == 0x15`, un modo de disparo). Sin el descriptor no
  hay ni `paso` ni `ancho`/`alto` que darle a `grano_foto`.
- **Rango válido del handle / de quién es el búfer.** El handle es un u32 leído de `[ctx+0x4EC0]` en cada JPEG (bloque
  `ctx+0x4B70…0x4FE0` que copia `Stage_DevLater` `0x437EDAF8` desde `ctx2+0x27E4`); no hay ningún rango comprobable en los bytes,
  y el búfer es **del codificador/servicio**, no de la cámara: `av-cam` solo tiene el derecho de paso a través del handle.
- **Lo que sí se puede escribir desde `av-cam`** es el búfer de **salida** (`ctx+0x4ECC`), que ya está comprimido: no sirve para
  el grano.

**Conclusión**: el bloqueo no es tamaño ni tiempo (el motor entra en 426 B y 0,59 s/foto extrapolados). Es que el plano Y **no
tiene dirección en el espacio de `av-cam`**. Las dos salidas posibles, ninguna de ellas un `bl` más:

1. un emulador que **cargue el módulo** (con su cargador de importaciones) para leer lo que el cargador pone en `0x435413BC` y
   seguir la implementación hasta el descriptor `{puntero, paso, formato}` — hoy no lo tenemos (§5);
2. enganchar en un punto donde el Y ya sea un puntero de la CPU, y **no hay ninguno en la ruta de foto** (F3 §2.2: barrido de
   los 11,4 MB, los únicos bucles por byte son `memmove`/`memset`).

## 5. Emulador: lo que se midió y por qué no resuelve esto

El §5 del informe de F3 ya había llegado a la conclusión correcta (`pmemsave` lee **físico** y `0x43FB8800`/`0x438C6F68` son
**virtuales** de `av-cam`: devuelven ceros y no distinguen builds). Esta sesión añade la prueba dura de **por qué**, con lecturas
**pasivas** (`pmemsave` del monitor HMP, ni una escritura) sobre un QEMU que estaba vivo:

| Lectura | Resultado |
|---|---|
| `info mtree -f` | la DDR del modelo es **`0x80000000–0xBFFFFFFF`**; **no hay RAM en `0x43541000`** |
| `pmemsave 0x43541000 0x40` | 64 B **a cero** (la cabecera `0a0000ea4f52494c` no está ahí) |
| `pmemsave 0x43561604 0x1c` | 28 B a cero (el thunk del YC tampoco) |
| `pmemsave 0x438c6f68 0x20` | 32 B a cero (el `fff7e2fe` del `bl` tampoco) |
| `pmemsave 0x435410b4 0x400` | 0x400 B **a cero**, incluidos los 8 pares que el fichero sí tiene en esa dirección |
| barrido de los 1 024 MB de DDR buscando `0a0000ea4f52494c` (magic `ORIL`) | **0 apariciones** |

Es decir: `0x43541000` es una dirección **lógica** de `av-cam`, el mapeo lo pone una MMU que el monitor (`pmemsave`, físico) no
atraviesa, y la imagen no aparece en la DDR del modelo. Con eso el emulador **no puede** resolver la tabla de servicios ni decir
qué gancho hay en `0x438C6F68`: para eso haría falta leer la RAM virtual (traducir con las tablas de páginas) o inyectar código en
la cámara emulada, que es justo lo que este hito no hace. Artefactos: `build/grano-avcam/yc/` (`vivo-435410b0.bin`, `klog.txt`).

La prueba de disparo sigue sin hacerse: la NAND sellada no lleva este parche (la BIS no sella desde el 03-12 22:45,
`reports/cfw-428-entrega-20261204.md` §6) y el grano **no debe** engancharse hasta que el plano esté resuelto.

## 6. Reproducir

```bash
P=/home/nicolas/Documents/a6000/sony-a6000-electronic-shutter/.venv/bin/python
cd /home/nicolas/Documents/a6000/work/camara-integrado

$P scripts/lut/yc_handle_rea.py                # la cadena, los 70 thunks, la casilla y el mensaje, con veredicto
$P scripts/lut/yc_handle_rea.py --json         # lo mismo en JSON
$P -m pytest tests/lut/test_grano_avcam.py -q  # 23 passed (4 nuevos sobre este volcado)
$P scripts/gui/build_cfw_film.py build/grano-avcam/build --version 4.28 --funciones film,pp,exfine,nr,fb,og,grano
$P scripts/gui/verifica_cfw428.py build/grano-avcam/build/firmware.tar --funciones film,pp,exfine,nr,fb,og,grano
```
