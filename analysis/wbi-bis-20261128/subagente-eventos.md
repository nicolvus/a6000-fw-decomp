# Subagente de eventos: `@M0DC`, acción 4 y layout UXC (28-11-2026)

Trabajo 100 % estático. No se ha tocado cámara, firmware ni ningún análisis previo.
Binarios usados:

- `analysis/camera-extract/usr/lib/libObj.so`
- `analysis/camera-extract/usr/lib/viewUnified2.so`
- `firmware/extracted/fw321/firmware.tar_unpacked/0700_part_image/dev/nflasha15_unpacked_unpacked/share/app/*.uxc`

Método: `pyelftools` para VA↔offset, `capstone` (ARM/Thumb) para desensamblar, `readelf -sW --dyn-syms`
para símbolos y `.rel.plt`, `xxd`/Python para los bytes. En `libObj.so` y hasta `0xfca5a4` el primer
`PT_LOAD` tiene `p_vaddr = p_offset = 0`, así que **VA = offset ELF**. En `viewUnified2.so` ocurre lo
mismo hasta `0x43b964`; por encima, `offset = VA - 0x8000`.

---

## Parte A. Qué es el entero 2 de la llamada de `0x16b8c8` (premisa corregida)

La premisa `attachEventId("@M0DC", 2, 1)` es incorrecta: en `0x16b8c8` no se llama a
`EventFilter::attachEventId`, sino a `ViewBase::AttachModelPrepareAndTreeComp("@M0DC", 2)`.
La única llamada a `attachEventId` del inicializador es la de `0x16b8b8`, con `"@M001", 1, 1`.

### A.1. `EventFilter::attachEventId` — `libObj.so` VA `0xf383d` (offset `0xf383d`)

Símbolo dinámico: `EventFilter::attachEventId(char const*, int, int)`, 54 B.

```
0f383c: f0b5        push  {r4,r5,r6,r7,lr}
0f383e: 83b0        sub   sp,#0xc
0f3840: 0446        mov   r4,r0              ; this
0f3842: 0846        mov   r0,r1              ; r0 = string
0f3844: 00af        add   r7,sp,#0
0f3846: 1146        mov   r1,r2              ; r1 = 2º entero (slot)
0f3848: 1d46        mov   r5,r3              ; r5 = 3er entero (payload)
0f384a: 39f099ff    bl    0x12d780           ; IdGenerator::Get(string, slot)
0f384e: 07f10806    add.w r6,r7,#8
0f3852: 0146        mov   r1,r0
0f3854: 46f8040d    str   r0,[r6,#-4]!       ; id compuesto en pila
0f3858: 2046        mov   r0,r4
0f385a: eff73ee8    blx   0xe28d8            ; lock/guard del filtro
0f385e: 04f11c00    add.w r0,r4,#0x1c
0f3862: 3146        mov   r1,r6
0f3864: fff7b5ff    bl    0xf37d2            ; busca/inserta el id en el mapa
0f3868: 0560        str   r5,[r0]            ; guarda el 3er entero como valor
0f386a: 07f10c07    add.w r7,r7,#0xc
0f386e: bd46        mov   sp,r7
0f3870: f0bd        pop   {r4,r5,r6,r7,pc}
```

Conclusión parcial: el **2º entero participa en la composición del id**; el **3er entero (1) es el
valor que se guarda en el mapa** de `EventFilter`.

### A.2. `IdGenerator::Get` — `libObj.so` VA `0x12d780` (offset `0x12d780`)

Es la variante de dos argumentos (`char const*, int`). El camino relevante:

```
12d78a: 0378        ldrb  r3,[r0]        ; primer carácter
12d78c: 402b        cmp   r3,#0x40       ; '@'
12d78e: 49d0        beq   0x12d824
...
12d824: b2f7c8eb    blx   0xdffb8        ; PLT: parsea el número de modelo
12d828: 6378        ldrb  r3,[r4,#1]     ; 2º carácter
12d82a: 4d2b        cmp   r3,#0x4d       ; 'M'
12d82c: 0146        mov   r1,r0          ; r1 = número de modelo
12d82e: 02d1        bne   0x12d836
12d830: 4ff09050    mov.w r0,#0x12000000 ; base modelos
12d834: 03e0        b     0x12d83e
12d836: 562b        cmp   r3,#0x56       ; 'V'
12d838: 06d1        bne   0x12d848
12d83a: 4ff09850    mov.w r0,#0x13000000 ; base vistas
12d83e: 3246        mov   r2,r6          ; r2 = 2º argumento
12d840: f2f792fc    bl    0x120168       ; compose(base, modelo, slot)
12d844: 0446        mov   r4,r0
```

`IdGenerator::Get(char const*)` (un argumento) está en `0x12d671` y comparte la misma idea; para
`@M0DC` el número de modelo es `0x0DC` (220), que es justo el `0DC` que imprime el log.

### A.3. `compose` — `libObj.so` VA `0x120168` (offset `0x120168`)

```
120168: 0346        mov   r3,r0           ; r3 = base (0x12000000 / 0x13000000)
12016a: 22f47e60    bic   r0,r2,#0xfe0    ; limpia bits 5..11 del 2º entero
12016e: 20f01f00    bic   r0,r0,#0x1f     ; limpia bits 0..4
120172: 80b5        push  {r7,lr}
120174: 00af        add   r7,sp,#0
120176: 10b9        cbnz  r0,0x12017e    ; si el 2º entero tiene bits >=5, ya es un id completo
120178: 0903        lsls  r1,r1,#0xc     ; modelo << 12
12017a: 5218        adds  r2,r2,r1       ; + slot
12017c: d218        adds  r2,r2,r3       ; + base
12017e: 1046        mov   r0,r2
120180: 80bd        pop   {r7,pc}
```

Fórmula:

```
si slot < 32:  id = base | (modelo << 12) | slot
si slot >= 32: id = slot   (se usa tal cual)
```

Bytes clave: `22 f4 7e 60`, `20 f0 1f 00`, `10 b9`, `09 03`, `52 18`, `d2 18`, `10 46`, `80 bd`.

`IdTable` (`libObj.so` `0xf8715` ctor, `0xf8acf` `findId`, `0xf8df5` `createId`) es la tabla de
identificadores textuales del generador. La ruta `@M`/`@V` de `0x12d780` **no la consulta**:
compone directamente con `0x120168`. Por eso `findId`/`createId` no intervienen en el id de
`@M0DC`.

Si `@M0DC` pasara por `IdGenerator::Get` con slot 2, el id sería
`0x12000000 | (0x0DC << 12) | 2` = **`0x120DC002`** (el helper de parseo `0xdffb8` es un PLT
importado; `0x0DC` se deduce del literal y del log `Md 0DC`). Pero la llamada real de `0x16b8c8`
usa el compositor de **vistas** `0x1208d2`, con base `0x13000000`; el resultado es
`0x13000000 + (viewId << 12) + 2`.

### A.4. Las dos llamadas del inicializador de `LayoutSSBI` (`viewUnified2.so` `0x16b894`)

**Corrección importante:** la segunda llamada (0x16b8c8) **no es** `attachEventId`. Va a la PLT
`0xe8bf4`, que resuelve a `ViewBase::AttachModelPrepareAndTreeComp(char const*, int)`
(relocación `.rel.plt` en GOT `0x49c104`, `libObj.so` símbolo en `0x122e83`).

```
16b894: 0e4b        ldr  r3,[pc,#0x38]
16b896: 0022        movs r2,#0
16b898: b0b5        push {r4,r5,r7,lr}
16b89a: 7b44        add  r3,pc
16b89c: 0a60        str  r2,[r1]          ; *out = 0
16b89e: 00af        add  r7,sp,#0
16b8a0: 0c4a        ldr  r2,[pc,#0x30]
16b8a2: 0446        mov  r4,r0
16b8a4: 0949        ldr  r1,[pc,#0x24]
16b8a6: 9a58        ldr  r2,[r3,r2]
16b8a8: 7af79aeb    blx  0xe5fe0
16b8ac: 0a49        ldr  r1,[pc,#0x28]      ; @M001
16b8ae: 0122        movs r2,#1
16b8b0: 04f12800    add.w r0,r4,#0x28       ; subobjeto this+0x28
16b8b4: 1346        mov  r3,r2              ; 3er arg = 1
16b8b6: 7944        add  r1,pc               ; -> 0x38fb3f "@M001"
16b8b8: 7df742e9    blx  0xe8b40              ; attachEventId("@M001", 1, 1)
16b8bc: 0749        ldr  r1,[pc,#0x1c]
16b8be: 2046        mov  r0,r4
16b8c0: 0222        movs r2,#2
16b8c2: 7944        add  r1,pc               ; -> 0x395a44 "@M0DC"
16b8c4: bde8b040    pop.w {r4,r5,r7,lr}
16b8c8: 7df794b9    b.w  0xe8bf4              ; AttachModelPrepareAndTreeComp("@M0DC", 2)
```

- `0x38fb3f` = `"@M001"` (rodata).
- `0x395a44` = `"@M0DC"` (rodata).
- Llamada 1 (`0x16b8b8`): `EventFilter::attachEventId("@M001", 1, 1)` sobre `this+0x28`;
  slot 1, payload 1.
- Llamada 2 (`0x16b8c8`): `ViewBase::AttachModelPrepareAndTreeComp("@M0DC", 2)` sobre la vista;
  el 2 no es un slot de `attachEventId`.

#### A.4.1. Qué hace `AttachModelPrepareAndTreeComp("@M0DC", 2)`

`libObj.so` `0x122e83` (Thumb `0x122e82`):

```
122e88: 0546        mov   r5,r0          ; this (ViewBase)
122e8c: 0846        mov   r0,r1          ; r0 = "@M0DC"
122e8e: 1646        mov   r6,r2          ; r6 = 2
122e90: bdf792e8    blx   0xdffb8        ; parsea el modelo -> r0 = 0x0DC
122e94: 8046        mov   r8,r0
122e96: 0c20        movs  r0,#0xc
122e98: b9f732e9    blx   0xdc100        ; new(12)
122e9c: 4146        mov   r1,r8          ; modelo 0x0DC
122e9e: 3246        mov   r2,r6          ; 2
122ea0: 0123        movs  r3,#1
122ea2: 0446        mov   r4,r0
122ea4: fff7d2ff    bl    0x122e4c       ; ctor(rec, modelo, 2, 1)
122ea8: 07f10801    add.w r1,r7,#8
122eac: d5f8f800    ldr.w r0,[r5,#0xf8]  ; lista de "model prepare"
122eb0: 41f8044d    str   r4,[r1,#-4]!
122eb4: fff792ff    bl    0x122ddc       ; push_back(rec)
```

El constructor `0x122e4c` deja el registro de 12 B así:

```
122e6a: c4f80890    str.w sb,[r4,#8]   ; +8 = std::string con el nombre del modelo
122e70: 2660        str   r6,[r4]      ; +0 = 2  (el entero que nos interesa)
122e72: 84f80480    strb.w r8,[r4,#4]  ; +4 = 1
122e76: 6371        strb  r3,[r4,#5]   ; +5 = 0
```

Cuando la lista se ejecuta, `0x12228a` toma `[rec+0]` (el 2), compone un **evento de vista** y lo
encola:

```
1222a0: baf774eb    blx   0xdc98c        ; id de la vista
1222a4: 2168        ldr   r1,[r4]        ; r1 = 2
1222a6: fef714fb    bl    0x1208d2       ; id = 0x13000000 + (viewId<<12) + 2
1222aa: 8046        mov   r8,r0          ; guarda el id
1222ac: 1020        movs  r0,#0x10
1222ae: b9f728ef    blx   0xdc100        ; new Event(16)
1222b2: 4146        mov   r1,r8
1222b4: 0422        movs  r2,#4
1222b6: 0023        movs  r3,#0
1222ba: b9f7d8e9    blx   0xdb66c        ; Event::Event(id, 4, 0)
1222be: 2846        mov   r0,r5
1222c0: 3146        mov   r1,r6
1222c2: b9f7d2e8    blx   0xdb468        ; pushEvent
```

`0x1208d2` es el mismo compositor de id que `0x120168`, pero con base `0x13000000` (vistas):

```
1208d2: 21f47e63    bic   r3,r1,#0xfe0
1208d6: 23f01f03    bic   r3,r3,#0x1f
1208de: 1bb9        cbnz  r3,0x1208e8
1208e0: 0003        lsls  r0,r0,#0xc     ; viewId << 12
1208e2: 0918        adds  r1,r1,r0       ; + 2
1208e4: 01f19851    add.w r1,r1,#0x13000000
1208e8: 0846        mov   r0,r1
```

Por tanto el 2 es el **slot bajo (bits 0..4) de un evento de vista** que se emite cuando el modelo
`@M0DC` se prepara. No es un estado `Mi/Ma/Md/Mt`; es el índice de evento `0x…002` de la vista.

### A.5. Por qué el 2 **no** es `Mi`, `Ma`, `Md` ni `Mt`

En el log de Sony, `Mi/Md/Mt` son **etiquetas del trazador de módulos**, no estados del modelo. La
prueba está en la propia línea:

```
3: 83 B  Md 0DC_libObj.so   : 28052 [ms]
3: 83 E  Md 0DC_libObj.so   : 28052 [ms]
3: 83 B  Mt 0DC_libObj.so   : 28052 [ms]
3: 83 E  Mt F00_00C_libObj.so : 28034 [ms]
1: 83 B  Mi F01_F01_libObj.so : 28074 [ms]
```

Llevan el nombre de la biblioteca (`.so`) pegado; un estado de modelo nunca imprimiría el `.so`.
La línea del modelo es otra: `@M0DC modelRecPbNeutral INIT` (`libObj.so` rodata `0xd36b7b`).
Por tanto:

1. En la llamada a `@M0DC`, el 2 es el **slot bajo (bits 0..4)** del id del evento de vista
   (`0x13000000 + (viewId<<12) + 2`), no una etiqueta de ciclo de vida.
2. En la llamada a `@M001`, el slot es 1 y el 3er argumento `1` es el payload que se guarda en el
   `EventFilter` (`this+0x28`). Son dos mecanismos distintos.
3. No existe en `libObj.so`/`viewUnified2.so` una tabla/enum que asigne 0..3 a `Mi/Ma/Md/Mt`; las
   cadenas `Mi`, `Ma`, `Md`, `Mt` no aparecen como símbolos ni como cadenas independientes.
4. La tabla de modelos que se creía en `0x44a000` es **código Thumb** (el `0x44a000` de `libObj.so`
   está dentro de `.text`), no una tabla de estados. Descartada.

Conclusión de la parte A: el 2 identifica el **slot de evento de vista 2** que se emite al preparar
`@M0DC`; no es `Mi`, `Ma`, `Md` ni `Mt`. La asignación `2 → Mi/Ma/Md/Mt` no está soportada por los
binarios; las etiquetas del log son marcas del trazador de módulos.

---

## Parte B. Layout UXC de `viewSnapShotBoot`

### B.1. Ficheros que existen y ficheros que no

`viewScalarboot.uxc` y `viewRoot.uxc` **no existen** en fw321 (ni en a7s fw320 ni en a6300 fw201):

```
$ find firmware/extracted -iname 'viewScalar*' -o -iname 'viewRoot*.uxc' -o -iname 'viewSoftSkin*'
.../share/app/viewSoftSkin.uxc
.../share/app/viewRootPowerSw.uxc
```

Los nombres del registro de vistas de `viewUnified2.so` (`0x3a2000`–`0x3a2600`) son módulos
**`.so`**, no `.uxc`:

```
0x3a1fe8  viewRootPowerSw
0x3a2015  viewRootSelector.so
0x3a20d9  view/SCALARBOOT
0x3a20e9  viewScalarboot.so
0x3a2595  view/SNAP_SHOT_BOOT
0x3a25a9  viewSnapShotBoot.so
0x3a25d8  view/SOFT_SKIN
0x3a25e7  viewSoftSkin.so
```

Es decir: `viewScalarboot` y `viewRootSelector` son entradas del registro que resuelve
`viewUnified2.so`; su contrapartida de layout no está en `share/app` con esos nombres. La comparación
posible es con `viewSoftSkin.uxc` (5 grupos) y `viewRootPowerSw.uxc` (7 grupos), que sí existen.

### B.2. Cabecera UXC (16 bytes)

Formato verificado sobre `viewSnapShotBoot.uxc` (132 B) y contrastado con 146 `view*.uxc`:

| offset | tipo | valor en Snapshot | significado |
|---|---|---|---|
| `0x00` | u32 | `0x07637875` = `75 78 63 07` | magic `uxc\x07` |
| `0x04` | u32 | 0 | reservado |
| `0x08` | u16 | 8 | versión de cabecera (constante en los 146 `view*.uxc` de fw321 y en `string_*.uxc`) |
| `0x0a` | u16 | 108 (`0x6c`) | clave/constante del recurso, estable por vista entre firmwares (ver B.2.1) |
| `0x0c` | u32 | `0x2001` | palabra empaquetada; en `string_*.uxc` los 13 bits bajos son la cuenta de ranuras; en layouts su semántica no está cerrada (ver B.2.2) |
| `0x10` | — | `00 00 00 00` | primeros 4 B del preámbulo del primer grupo (padding) |

El magic se comprueba en `libObj.so` `0x79628c`:

```
7962c2: 2068        ldr  r0,[r4]        ; primer u32 del buffer
7962c4: 054b        ldr  r3,[pc,#0x14]  ; PC=0x7962c8 -> 0x7962dc
7962c6: c3eb000c    rsb  ip,r3,r0
7962ca: dcf10000    rsbs.w r0,ip,#0
7962ce: 40eb0c00    adc.w  r0,r0,ip
...
7962dc: 75 78 63 07  ; 0x07637875 "uxc\x07"
```

#### B.2.1. Campo `0x0a`

No es tamaño, ni cuenta de grupos, ni checksum. Es una constante **por recurso/vista**: vale 108
para `viewSnapShotBoot.uxc` en fw321, a7s fw320 y a6300 fw201; 114 para `viewSoftSkin`; 83 para
`viewCaution` incluso cuando el fichero pasa de 4340 a 4644 B. Su derivación exacta no se ha
cerrado (probablemente una clave/hash de recurso usada por el gestor de layouts). **NO_VERIFICADO**
su algoritmo; **VERIFICADO** que es estable y no depende del contenido.

#### B.2.2. Campo `0x0c`

- En `string_english.uxc`: `0x01747746 & 0x1fff = 5958` = número de ranuras; el parser
  `scripts/gui/uxc_strings.py` lo usa y reconstruye el fichero byte a byte. **VERIFICADO**.
- En `view*.uxc`: no es la cuenta de grupos. Ejemplos: Snapshot `0x2001` (1 grupo), SoftSkin
  `0x0660` (5 grupos), Caution `0xe00d` (11–12 grupos), Root `0xa00a` (7 grupos). Los valores
  `0x2001`, `0x6006`, `0x4003`, `0xe00d` parecen empaquetar dos cuentas, pero `0x0660` no encaja.
  No se ha encontrado ningún consumidor de este campo en el camino de layout trazado.
  **ABIERTO**.

### B.3. Registro de grupo y cabecera de 0x38 bytes

El fichero, tras los 16 B de cabecera, es una concatenación de **registros de grupo**. Cada grupo
tiene, inmediatamente antes de su cabecera, un `u32 layout_group_id` con el byte alto `0x7e`:

```
G-4 : u32 layout_group_id      ; 0x7e______
G+0x00 : u64 0                 \  versión de datos de layout
G+0x08 : u64 2                 >  0.2.9
G+0x10 : u64 9                 /
G+0x18 : u32 off_widgets       ; siempre 0x38
G+0x1c : u32 off_anims
G+0x20 : u32 off_end
G+0x24 : u32 off_end2          ; == off_end en 894/894 grupos
G+0x28 : 16 B a cero
G+0x38 : sección 1 (widgets)   [G+0x38, G+off2)
G+off2 : sección 2 (animaciones) [G+off2, G+off3); si no hay, 1 byte 0x00
G+off3 : fin                   (== G+off4)
```

Los cuatro offsets son **relativos a G**, no absolutos. `off1 = 0x38` = tamaño de la cabecera fija.

#### B.3.1. Los enteros 2 y 9 son la versión 0.2.9 (VERIFICADO)

Validador en `libObj.so` `0x59851c` (función interna de `LayoutGroupConverter`): llama a
`[vtable+0x94]` para obtener tres `u64` y los compara con `0`, `2`, `9`:

```
59855c: 0222        movs r2,#2
59855e: 0023        movs r3,#0
598560: 6240        eors r2,r4
598562: 6b40        eors r3,r5
598564: 52ea0301    orrs.w r1,r2,r3
598568: 08d1        bne  0x59857c       ; != 2 -> error
59856a: 0922        movs r2,#9
59856c: 0023        movs r3,#0
59856e: 82ea0802    eor.w r2,r2,r8
598572: 83ea0903    eor.w r3,r3,sb
598576: 52ea0301    orrs.w r1,r2,r3
59857a: 1ed0        beq  0x5985ba       ; == 9 -> OK
59857c: ...                                ; log de error
5985ae: 4ff08040    mov.w r0,#0x40000000
5985b2: 49f7b0e1    blx  0xe1914
```

El mensaje de error está en `libObj.so` rodata `0xd2326f`:

```
"unmatch layout data version. (data version %llu.%llu.%llu / system version %llu.%llu.%llu). (layout_group_id %lu) <UX_LOG_ERROR>"
```

Por tanto:

- `G+0x00 = 0` = **major**
- `G+0x08 = 2` = **minor**
- `G+0x10 = 9` = **patch**

El 2 **no** es una acción, ni un tipo de evento, ni un estado: es la versión menor del formato de
layout. El 9 es la versión de parche.

#### B.3.2. El `layout_group_id` (VERIFICADO)

En los 894 grupos de los 146 `view*.uxc`, el u32 en `G-4` tiene byte alto `0x7e`:

```
viewSnapShotBoot : 0x7e0d8000
viewSoftSkin     : 0x7e0e4000, 0x7e0e4001, ... 0x7e0e4004
viewRootPowerSw  : 0x7e060000, 0x7e060001, 0x7e060002, 0x7e060005, ...
viewCaution      : 0x7e0a6001 ... 0x7e0a600c
```

Es el `layout_group_id` que imprime el validador de versión. La correspondencia con el código es
directa: `MyLayoutGroupConverter` de `viewSnapShotBoot` devuelve la constante **`0x020d8000`**
(literales en `viewUnified2.so` `0x16b7b8` y `0x16b7d0`) y el de `viewSoftSkin` devuelve
**`0x020e4000`** (literales en `0x10b7a0` y `0x10b7b8`). Coinciden los 24 bits bajos
(`0x0d8000`, `0x0e4000`); cambia la etiqueta de tipo (`0x7e` en el `.uxc`, `0x02` en el objeto).
El mismo patrón aparece con `0x02060000` en `0x16e3c0`/`0x16e3d8`, pero no se ha verificado a qué
clase pertenece esa función, así que no se usa como prueba.

### B.4. `viewSnapShotBoot.uxc` byte a byte

```
0000: 75 78 63 07 00 00 00 00 08 00 6c 00 01 20 00 00
0010: 00 00 00 00 00 80 0d 7e 00 00 00 00 00 00 00 00
0020: 02 00 00 00 00 00 00 00 09 00 00 00 00 00 00 00
0030: 38 00 00 00 68 00 00 00 69 00 00 00 69 00 00 00
0040: 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00
0050: 01 03 00 f5 41 5a 1a b0 64 e9 4d 00 00 00 00 00
0060: 02 1b 57 22 04 01 0e 08 00 00 00 00 08 00 00 00
0070: 00 1f 02 80 55 02 08 00 00 00 00 08 00 00 00 00
0080: 00 00 00 00
```

Interpretación:

| offset | bytes | valor | significado |
|---|---|---|---|
| `0x00` | `75 78 63 07` | `0x07637875` | magic |
| `0x04` | `00 00 00 00` | 0 | reservado |
| `0x08` | `08 00` | 8 | versión de cabecera |
| `0x0a` | `6c 00` | 108 | clave del recurso |
| `0x0c` | `01 20 00 00` | `0x2001` | palabra empaquetada |
| `0x10` | `00 00 00 00` | 0 | padding del preámbulo |
| `0x14` | `00 80 0d 7e` | `0x7e0d8000` | **layout_group_id** |
| `0x18` | 8 B cero | 0 | versión major |
| `0x20` | `02 00 00 00 00 00 00 00` | 2 | **versión minor** |
| `0x28` | `09 00 00 00 00 00 00 00` | 9 | **versión patch** |
| `0x30` | `38 00 00 00` | `0x38` | offset sección widgets (= cabecera) |
| `0x34` | `68 00 00 00` | `0x68` | offset sección animaciones |
| `0x38` | `69 00 00 00` | `0x69` | offset fin |
| `0x3c` | `69 00 00 00` | `0x69` | offset fin (duplicado) |
| `0x40` | 16 B cero | 0 | reservado |
| `0x50` | 48 B | widget | sección 1: `0x50..0x7f` |
| `0x80` | `00` | 0 | sección 2: **vacía** (1 byte) |
| `0x81` | `00 00 00` | 0 | cola hasta EOF |

Offsets absolutos: `G + 0x38 = 0x50`, `G + 0x68 = 0x80`, `G + 0x69 = 0x81`,
`G + 0x69 = 0x81`.

### B.5. Comparación con otros layouts

| fichero | tamaño | grupos | G del 1º | off2 / off3 / off4 | sección 2 (animaciones) |
|---|---|---|---|---|---|
| `viewSnapShotBoot.uxc` | 132 | 1 | `0x18` | `0x68 / 0x69 / 0x69` | 1 B: `00` |
| `viewSoftSkin.uxc` | 1648 | 5 | `0x20` | `0x22b / 0x22c / 0x22c` | 1 B: `00` (grupo 1); grupo 4: `0x15` B |
| `viewRootPowerSw.uxc` | 1764 | 7 | `0x28` | `0x68 / 0x69 / 0x69` | 1 B: `00`; grupos 4–7: hasta `0x110` B |
| `viewCaution.uxc` | 4340 | 11 | `0x30` | `0x151 / 0x152 / 0x152` | 1 B: `00` en los 11 |
| `viewNoImage.uxc` | 1804 | 5 | `0x20` | `0x89 / 0x8a / 0x8a` | 1 B: `00`; grupos 4–5: `0x6c` y `0x49` B |
| `view24pMode.uxc` | 748 | 1 | `0x18` | `0x2d1 / 0x2d2 / 0x2d2` | 1 B: `00` |

Datos globales de los 146 `view*.uxc` de fw321:

- 894 grupos con la terna `0,2,9`.
- `off1 = 0x38` en **894/894**.
- `off3 == off4` en **894/894** → la tercera sección está siempre vacía.
- `layout_group_id` con byte alto `0x7e` en **894/894**.

La sección 1 de 48 B de Snapshot es **byte-idéntica** a la de otros 11 layouts
(`viewRootPowerSw`, `viewSoftSkin`, `viewSinglePb`, `viewZoomPb`, `viewSmileShutter`,
`viewStillImageSize`, `viewStlrec`, `viewManualRepair`, `viewCleaningMode`, `viewDemoMoviePb`,
`viewPanoramaPb`). Es un descriptor de widget base genérico, no una tabla específica de esta
pantalla.

La sección 2 solo es no vacía cuando el grupo tiene animación; empieza por `01 03 00 27 39 0c d1 ...`
(en Root) y contiene IDs `8d 00`, `8d 01`, … (en NoImage). Es la única sección variable que puede
describir una transición visual. En Snapshot mide **1 byte y vale 0x00**: no hay animación.

### B.6. La clase `LayoutSSBI` y el layout

`LayoutSSBI` (typeinfo `0x4503d0`) y `MyLayoutGroupConverter` están en `viewUnified2.so`. El bloque
`0x450330` tiene cabecera `0 / typeinfo 0x4503d0`; el bloque `0x4503b0` es la tabla de la interfaz
secundaria. Entradas relevantes (punteros Thumb, por eso el LSB va a 1):

| bloque | offset | VA | qué hace |
|---|---|---|---|
| `0x450330` | `+0x04` | `0x4503d0` | typeinfo `LayoutSSBI` |
| `0x450330` | `+0x08` | `0x16b979` | constructor del converter |
| `0x450330` | `+0x0c` | `0x16b99d` | destructor |
| `0x450330` | `+0x10` | `0x16b785` | devuelve `0x7bbe3eef` |
| `0x450330` | `+0x14` | `0x16b7bd` | devuelve `0xf5d323d4` |
| `0x450330` | `+0x2c` | `0x16b7b1` | devuelve `0x020d8000` |
| `0x450330` | `+0x30` | `0x16b7c9` | devuelve `0x020d8000` |
| `0x4503b0` | `+0x1c` | `0x16b791` | versión `(1, 0, 2, 9)` |

`0x16b790` es la prueba directa de que la terna del UXC es la versión:

```
16b790: b0b5        push  {r4,r5,r7,lr}
16b792: 0220        movs  r0,#2
16b794: 0024        movs  r4,#0
16b796: 0025        movs  r5,#0
16b798: 00af        add   r7,sp,#0
16b79a: c1e90045    strd  r4,r5,[r1]   ; *r1 = 0
16b79e: 0021        movs  r1,#0
16b7a0: 0924        movs  r4,#9
16b7a2: c2e90001    strd  r0,r1,[r2]   ; *r2 = 2
16b7a6: 0025        movs  r5,#0
16b7a8: 0120        movs  r0,#1
16b7aa: c3e90045    strd  r4,r5,[r3]   ; *r3 = 9
16b7ae: b0bd        pop   {r4,r5,r7,pc}
```

Es decir: devuelve éxito (`1`) y escribe la terna **0, 2, 9**, exactamente la del fichero y la que
valida `0x59851c`. El `2` del layout es la versión menor; el `9`, la de parche.

### B.7. ¿Dónde está la acción 4? En el código, no en el UXC

`ViewSnapShotBoot` tiene una virtual `Action(int)`: el puntero Thumb `0x16bc65` aparece en el
bloque de tablas virtuales de la vista, en `0x450590`. El despacho está en `0x16bc64`:

```
16bc64: b0b5        push  {r4,r5,r7,lr}
16bc66: 0446        mov   r4,r0
16bc68: 00af        add   r7,sp,#0
16bc6a: 0729        cmp   r1,#7
16bc6c: 23d8        bhi   0x16bcb6
16bc6e: dfe801f0    tbb   [pc,r1]
16bc72: 1d 04 08 16 0c 10 14 1b   ; tabla TBB
```

Destinos (TBB: `PC = 0x16bc72`, salto = `PC + 2*tabla[i]`):

| acción | destino | efecto |
|---|---|---|
| 0 | `0x16bcac` | `requestModelExecute(..., 0, ...)` |
| 1 | `0x16bc7a` | `0x16bb7c` |
| 2 | `0x16bc82` | `0x16bb88` |
| 3 | `0x16bc9e` | `0x16bb94` |
| 4 | `0x16bc8a` | `0x16bbb4` → `requestModelExecute("@M001", 2, ParamList)` |
| 5 | `0x16bc92` | `0x16bc4c` → `requestModelExecute("@M001", 4, 0)` |
| 6 | `0x16bc9a` | `0x16bb7c` + `0x16bb94` |
| 7 | `0x16bca8` | `0x16bb7c` + `0x16bb64` |

La rama de la acción 5 (`0x16bc4c`) es la que pasa el **4** como comando:

```
16bc4c: 0449        ldr   r1,[pc,#0x10]   ; -> 0x38fb3f "@M001"
16bc4e: 0422        movs  r2,#4
16bc50: 80b5        push  {r7,lr}
16bc52: 7944        add   r1,pc
16bc54: 00af        add   r7,sp,#0
16bc56: 0023        movs  r3,#0
16bc58: bde88040    pop.w {r7,lr}
16bc5c: 7ff7d6bc    b.w   0xeb60c
```

`0xeb60c` es un stub PLT: `78 47 c0 46` (`bx pc; nop`) y, en ARM, `add ip,pc,...; add ip,ip,...;
ldr pc,[ip,#0x744]!`. El destino es el GOT `0x49cd5c` (offset ELF `0x494d5c`), cuya relocación
`.rel.plt` resuelve a:

```
_ZN8ViewBase19requestModelExecuteEPKcmP9ParamList
ViewBase::requestModelExecute(char const*, unsigned long, ParamList*)
```

Por tanto la transición que ejecuta la acción/comando 4 es una llamada **desde el código de la
vista** a `ViewBase::requestModelExecute`, no una tabla del `.uxc`. El layout no contiene ni
`action=4`, ni `timer`, ni `event`, ni una tabla de transiciones.

### B.8. Conclusión de la parte B

1. `viewSnapShotBoot.uxc` es un layout de **un solo grupo**: un widget base de 48 B (idéntico al de
   otros 11 layouts) y una sección de animaciones **vacía** (1 byte `0x00`).
2. Su cabecera de grupo lleva la versión de datos **0.2.9**; el `2` de `0x20` es la versión menor,
   no una acción ni un estado.
3. Los cuatro offsets son relativos a `G = 0x18`: `0x50`, `0x80`, `0x81`, `0x81`. El tercero y el
   cuarto coinciden porque la tercera sección está vacía (894/894 grupos en todo fw321).
4. No hay ninguna tabla de acciones/timers/eventos. El despacho `ViewSnapShotBoot::Action(int)`
   (`0x16bc64`, tabla TBB en `0x16bc72`) ejecuta:
   - índice 4 → `0x16bbb4` → `ViewBase::requestModelExecute("@M001", 2, ParamList)`.
   - índice 5 → `0x16bc4c` → `ViewBase::requestModelExecute("@M001", 4, nullptr)`.
   La llamada termina en la PLT `0xeb60c`, GOT `0x49cd5c`. Es código de la vista, no layout.
   Si “acción 4” significa el índice 4, el comando enviado es 2; si significa el comando 4, el
   índice es 5. En ambos casos la transición vive en `viewUnified2.so`, no en el `.uxc`.
5. `viewScalarboot.uxc` y `viewRoot.uxc` no existen; sus equivalentes son entradas `.so` del
   registro de vistas. La comparación real se hizo con `viewSoftSkin.uxc` y
   `viewRootPowerSw.uxc`.

---

## Límites y lo que falta

- **Campo `0x0a`**: clave por recurso estable; no se ha identificado el algoritmo que la genera.
- **Campo `0x0c`**: en `string_*.uxc` es cuenta|flags (verificado); en `view*.uxc` no se ha
  encontrado el consumidor ni un desglose que cuadre con todos los ficheros.
- **Nombres de sección**: “widgets” y “animaciones” se apoyan en el contenido (blob de widget
  compartido por 12 pantallas; registros `8d XX` solo en grupos con sección 2 no vacía) y en la
  API `LayoutSSBI`/`AnimationPartsConverter`. No se ha localizado la línea exacta del parser que
  lea `G+0x1c`, así que el nombre es **INFERENCIA FUERTE**, no una cadena del binario.
- **Asignación `2 → Mi/Ma/Md/Mt`**: no existe. Las etiquetas del log son marcas del trazador de
  módulos (llevan `_libObj.so`). El 2 es el slot bajo del evento de vista que se emite al preparar
  `@M0DC` (`0x13000000 + (viewId<<12) + 2`). Para nombrar funcionalmente ese slot 2 falta trazar
  qué handler de la vista atiende el evento `0x…002`; no se ha hecho en este trabajo. El mapa de
  `EventFilter` en `this+0x1c` es otro mecanismo (el de `@M001`, slot 1).

## Comandos reproducibles

```bash
# símbolos y vtables
readelf -sW --dyn-syms analysis/camera-extract/usr/lib/libObj.so | c++filt | grep -E 'attachEventId|IdGenerator|IdTable'
readelf -sW --dyn-syms analysis/camera-extract/usr/lib/viewUnified2.so | c++filt | grep -E 'ViewSnapShotBoot|requestModelExecute'

# desensamblado (capstone, Thumb)
python3 - <<'PY'
from capstone import *
from elftools.elf.elffile import ELFFile
p='analysis/camera-extract/usr/lib/libObj.so'
f=open(p,'rb'); e=ELFFile(f); md=Cs(CS_ARCH_ARM,CS_MODE_THUMB); md.skipdata=True
for a,b in [(0xf383c,0xf3872),(0x12d780,0x12d856),(0x120168,0x120182),(0x59851c,0x5985c4)]:
    f.seek(a)
    for i in md.disasm(f.read(b-a),a):
        print(f'{i.address:06x}: {i.bytes.hex():<12} {i.mnemonic:<9} {i.op_str}')
PY

# UXC: localizar grupos y secciones
python3 - <<'PY'
import struct
b=open('firmware/extracted/fw321/firmware.tar_unpacked/0700_part_image/dev/nflasha15_unpacked_unpacked/share/app/viewSnapShotBoot.uxc','rb').read()
pat=struct.pack('<QQQ',0,2,9)
i=b.find(pat); G=i
o=struct.unpack_from('<IIII',b,i+24)
print('G',hex(G),'id',hex(struct.unpack_from('<I',b,G-4)[0]),'offs',[hex(x) for x in o])
print('abs',[hex(G+x) for x in o])
PY
```

Sin commit, sin cámara, sin flasheo.
