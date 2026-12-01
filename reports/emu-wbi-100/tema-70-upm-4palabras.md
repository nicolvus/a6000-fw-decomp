# Tema 70 — Las cuatro palabras de estado de `upm`: dónde viven, quién las escribe y qué valen

EMU-WBI-100 · tema `t23-gbf-estado` (segunda pasada) · sin cámara, sin QEMU, sin commits, sin tocar ficheros
compartidos. Ficheros míos: este informe y los scripts de trabajo en `~/.cache/a6000-emu/ag70/` (fuera del repo).
Base: `tema-23-gbf-estado.md` (corregido aquí en §5), `tema-05-upm-resume.md`, `correcciones.md`.

Etiquetas: **MEDIDO** (leído en una imagen/fichero concreto, con ruta y offset) · **VERIFICADO EN BYTES**
(instrucción, reubicación u offset citados) · **INFERENCIA** (deducido del código; se dice de dónde) ·
**HIPÓTESIS** (a probar, con criterio).

---

## 0. Respuesta corta

Las cuatro palabras, con su sitio exacto en el fichero y en `.data`, y los tres valores disponibles:

| palabra | fichero `upm.ko` | `.data` | VA (todas las WBI) | valor `[ko]` | **WBI oficial fw321 (Sony)** | 4.11 cámara (tema 9/11) | 4.20 PC (tema 9/11) |
|---|---|---|---|---|---|---|---|
| `bfkey` (`g_bf+0x8`) | `0x150fc` | `+0x5f0` | `0x3f33af30` | 2 | **0** `BF_KEY_DEFAULT` | 3 ó 0 (**en conflicto**) | 0 ó 3 |
| máscara de causas (`g_bf+0x14`) | `0x15108` | `+0x5fc` | `0x3f33af3c` | 0 | **`0x04370001`** | `0x04170001` | `0x043f0001` |
| tipo de alimentación (`g_ps+0x8`) | `0x15174` | `+0x668` | `0x3f33afa8` | `-1` | **1** `PS_TYPE_ACV` | 1 ó 2 (**en conflicto**) | 2 ó 1 |
| «gear» DFS (`dfs2010+0x14`) | `0x15198` | `+0x68c` | `0x3f33afcc` | 0 | **7** | 8 | 7 |

Lo nuevo de este tema, en una línea cada cosa:

1. **Primera vez que las cuatro palabras se leen en una imagen de cámara real**: la WBI1 oficial del paquete
   fw321 (`nflasha5`), que **no** hemos fabricado. `upm.ko:.data` está en **PA `0x8d125940`**, y el `.text`
   cargado es **byte a byte el `upm.ko` de fw321** (2 623 palabras distintas = exactamente los 2 623 sitios de
   `R_ARM_*` de `.rel.text`; 0 diferencias fuera de reubicación). **MEDIDO / VERIFICADO EN BYTES**.
2. **La máscara de causas tiene DOS productores, no uno**: además de la cadena de bits de
   `k_upm_setup_boot_factor` (rama `r5==4`), la escribe una **función anónima en `.text+0xb9c4`** (rama
   `r5==7`) que **permuta bits de una tabla de 32 B guardada en el Backup (`0x920046`)** aplicada a la palabra
   del cargador `0x510014`. Es la única puerta capaz de producir los **bits 0 y 26** que aparecen en *todas*
   las imágenes conocidas. **VERIFICADO EN BYTES**.
3. **`dfs2010+0x14` no es un «gear»**: `k_dfs_apicb` lo **incrementa en 1** (`0x11f04: add r2,r2,#1`) y lo
   **pone a 0** al primer *opener* (`0x11f4c`); es un **contador de actividad del DFS**, y el 7 de las tres
   imágenes es «siete eventos», no un grado de frecuencia. **VERIFICADO EN BYTES** (corrige tema-23 §5).
4. **El tipo de alimentación sí queda cerrado de punta a punta**, y medido: `Backup 0x51000f` → `.bss+0xa4`
   (`k_upm_get_ldr_mode()`) → `0x0c` ⇒ `k_upm_Backup_read_power_status` escribe **1** en `g_ps+8` y `g_ps+0xc`.
   En la imagen de Sony `.data+0x2ec` (`bkid_ldr_boot_mode`) vale `0xffffff0c` y `g_ps+0x8 = g_ps+0xc = 1`:
   coherente con esa rama. **MEDIDO**.
5. Lo que **no** se puede cerrar aquí: los **valores de entrada** de las tres primeras palabras viven en
   propiedades de Backup/cargador (`0x510013`, `0x510014`, `0x920046`, `0x920044`, `0x920045`, `0x92002a`,
   `0x51000f`, `0xfa0018`, `0xfa0029`) que **no están en ninguna imagen disponible** (la WBI no cubre
   `0x82EC0000`; falta la NAND). §7 da el punto de lectura exacto.

---

## 1. Fuentes, y por qué no hay «cámara» en este repo

| fuente | qué es | estado |
|---|---|---|
| `firmware/extracted/fw321/…/dev/nflasha15_unpacked_unpacked/kmod/upm.ko` (repo principal) | `upm.ko` de fw321, **md5 `95ae9fce0e382606af0e33ac8f96c4f6`**, 125 096 B | presente; es el mismo binario que citan los temas 05/23 |
| `firmware/extracted/fw321/…/dev/nflasha5` (42 293 120 B, `WBI1`, 1 164 secciones, 172 998 656 B útiles) | **WBI1 oficial del paquete 3.21** (la imagen de arranque en caliente que Sony distribuye) | presente; es la «cámara real» de este informe |
| `analysis/camera-dumps/*` (108 directorios) | volcados de 10/2026 | **solo `README.md` + `SHA256SUMS`**: los binarios no están en este repo |
| NAND de la cámara (`dev_nflasha.bin`), CFW 4.19/4.20/4.11 | Backup, WBI del PC | **no están en disco** (bloqueante conocido) |

Consecuencias de método, dichas sin adornos: **no** he podido releer las WBI de la cámara 4.11 ni del PC 4.20
(sus valores se citan del tema 9/11 y se marcan como heredados), **no** he arrancado QEMU, y lo que aporto de
primera mano es (a) el binario, byte a byte, y (b) la WBI **de Sony** del paquete 3.21.

Herramientas propias (`~/.cache/a6000-emu/ag70/`): lector ELF con `capstone 5.0.7` en `CS_MODE_ARM`,
resolución de literales `ldr rX,[pc,#imm]` con las reubicaciones de `.rel.text`, inventario de accesos por
propagación de registro, y un lector de WBI sobre `references/fwtool` (`fwtool.sony.wbi`). Reproducible con el
`.venv` del repo principal (Python 3.14.8).

---

## 2. Dónde viven: verificación en bytes del fichero

`upm.ko` es ELF32-LE ARM. Cabecera de secciones (fichero): `.text` off `0x34`/size `0x130e8`, `.data`
**off `0x14b0c`**/size **`0x8c8`**, `.bss` off `0x15500`/size `0xf4`, `.symtab` off `0x15d20`.

| símbolo (`.symtab`) | `.data` | tamaño | fichero | valor inicial |
|---|---|---|---|---|
| `g_bf` | `0x5e8` | `0x20` | `0x150f4` | `00…00 02000000 01000000 01000000 00000000 01000000 00000000` |
| `g_ps` | `0x660` | `0x18` | `0x1516c` | `0…0 ffffffff ffffffff 0 0` |
| *(sin símbolo)* `dfs2010` | `0x678` | ≥ `0x28` | `0x15184` | `0…0 01000000 0…0` (solo `+0xc = 1`) |
| `g_off_factor` *(sin símbolo)* | `0x608` | — | `0x15114` | `+8=6, +0xc=0x1a, +0x10=0x1f` (dos copias) |

`g_bf` y `g_ps` son símbolos `OBJECT` con tamaño; `dfs2010` **no tiene símbolo**: se reconoce por los 13
literales `R_ARM_ABS32` con sumando `0x678` y por `g_ps` terminando justo en `0x678`. `g_off_factor` es
`g_bf+0x20`, confirmado aquí por `[ko]+0x608 = 0` y por el literal `.text+0xfd68`.

**Las cuatro palabras** son, por tanto, `.data+0x5f0` (bfkey), `.data+0x5fc` (máscara), `.data+0x668` (tipo) y
`.data+0x68c` («gear»). Los cuatro valores del fichero son triviales (2, 0, `-1`, 0): **cualquier otro valor
que se vea en una imagen lo escribió código**, nunca el cargador de módulos. **VERIFICADO EN BYTES**.

---

## 3. Quién las escribe: inventario completo (y una puerta que faltaba)

Método: todas las `R_ARM_ABS32` de `.rel.text` que apuntan a `.data`, con su sumando; luego desensamblado en
ARM de cada función con esas puertas y seguimiento del registro base (`ldr rX,[pc,#imm]` → `str/ldr [rX,#off]`,
incluidas `strne`/`orreq` y desplazamientos negativos). **VERIFICADO EN BYTES**.

### 3.1 Las puertas a los cuatro bloques (inventario cerrado)

| bloque | literales de `.text` (offset) | quién carga |
|---|---|---|
| `g_bf` (`0x5e8`) | `0xb9bc`, `0xbb84` | **`sub_0xb9c4`** (anónima, ver §3.2) |
| | `0xd14c` | `k_upm_setup_boot_factor` (39 cargas) |
| | `0xd34c` | `k_upm_setup_boot_factor_default` |
| | `0xd384` | `k_upm_exit_boot_factor` |
| | `0xd40c` | `k_upm_init_boot_factor` |
| | `0xd5dc` | `k_upm_apicb_boot_factor` |
| `g_ps` (`0x660`) | `0x10db4`, `0x10e64`, `0x10f4c`, `0x11218` | `k_upm_exit_power_status`, `k_upm_Backup_read_power_status`, `k_upm_init_power_status`, `k_upm_apicb_power_status` |
| `dfs2010` (`0x678`) | 13 literales `0x11308…0x12068` | `k_dfs_*` / `k_upm_*_dfs2010` |
| `g_off_factor` (`0x608`) | 21 literales | manejadores de factores y `*_off_*` |

**Corrección a tema-23 §1**: los dos literales `0xb9bc` y `0xbb84` **no son anónimos muertos**: los carga la
función sin símbolo que empieza en **`.text+0xb9c4`** (`ldr r3,[pc,#0x38]` en `0xb97c`; `ldr r3,[pc,#0xb4]`,
`#0x74`, `#0x3c` en `0xbac8`, `0xbb08`, `0xbb40`). Esa función **escribe las dos primeras palabras**.

### 3.2 `sub_0xb9c4` — la máscara como **permutación de una tabla del Backup**

Llamada **una sola vez** en todo el módulo: `0xca14`, dentro de la rama `r5 == 7` de
`k_upm_setup_boot_factor`, con `r0=[fp-0x3c]` (valor de Backup **`0x510013`**), `r1=[fp-0x40]`
(**`0x510014`**), `r2=0x20`, `r3=fp-0x44` y un 4.º argumento en pila `fp-0x48`. Cuerpo (**VERIFICADO EN
BYTES**):

```
0xb9f0  memset(fp-0x44, 0, 0x20)          ; tabla[32]
0xba08  Backup_read(0x920046, fp-0x44)    ; <-- la tabla de posiciones de bit
0xba30  Backup_read(0x920044, fp-0x20)
0xba6c  Backup_read(0x920045, fp-0x24)
0xbaa8…0xbac4  i = bsf(r4 = 0x510013)     ; primer bit a 1 (hasta 0x20)
0xbad8  si i == 0x20: g_bf+8 = 0
0xbb04  si no:        g_bf+8 = tabla[i]   ; <-- bfkey
0xbb0c  m = g_bf+0x14 (lectura-modificación)
0xbb18…0xbb30  para cada bit i de r6 (=0x510014): m |= 1 << tabla[i]
0xbb44  g_bf+0x14 = m                     ; <-- máscara de causas
```

Consecuencia que importa: **`bfkey` y la máscara pueden venir de aquí**, y aquí **cualquier** bit de la palabra
es alcanzable, incluidos el 0 y el 26.

### 3.3 `k_upm_setup_boot_factor` (`0xc1d0`, 0x1144 B) — las 14 lecturas y las dos cadenas

Las 14 `Backup_read`, en orden (ids leídos del pool, **VERIFICADO EN BYTES**):

`0xfa0029`→`fp-0x24` (es una **dirección física**; `arch_phys_to_noncache` + `ldr` ⇒ **`r5`**, y ojo:
`0xc4e0: uxth r5,r5` ⇒ **el motivo de PON es un `u16`, no una palabra**), `0x510013`→`fp-0x3c`,
`0x510014`→`fp-0x40`, `0x51000f`→`.bss+0xa4`, `0x920025`→`fp-0x34`, `0x920028`→`fp-0x38`,
`0xfa0018`→`fp-0x4c` (dirección física del búfer de claves), `0x920036`→`.bss+0xa8`,
`0x920039`→`fp-0x1e`, `0x920038`→`fp-0x1d`, `0x920037`→`fp-0x1f`, `0x92003a`→**`.data+0x604`**
(`g_bf+0x1c`), `0x92001b`→`fp-0x28`, `0x92001a`→`fp-0x30`. Después, un `Backup_write(0x92001b, …)` con un
registro que arma en `fp-0x28` (`orr` con `0x10000`, `0x104`, `0x1`, `0x22`; `bic #0xff0000`).

Secuencia de siembra (importante para el orden):

```
0xc4f8  bl k_upm_setup_hold_data(r5)      ; función real en 0xbe64 (lee 0xfa0018: bytes +5 y +0x41)
0xc500  g_bf+8   = 0                      ; <- SIEMPRE se pone a 0
0xc504  g_bf+0x14 = 0                     ; <- SIEMPRE se pone a 0
0xc510  dispatch por r5: 5 → salto; 6 → máscara |= 2 y 4 (byte +1 de 0x510013, fp-0x3f), bfkey 1/2 (byte +3, fp-0x3b);
        1 → máscara |= 0x40/4/0x20/0x80 (byte +1), bfkey 6/2/5/7 (byte +3);
        4 → tabla de claves de 5 bits + máscara ≥ bit 16; 7 → sub_0xb9c4
0xca70… g_bf+0xc = 1|4|8 según ldr_mode; g_bf+0x18 = 1|2
```

**Rama `r5==4` (bfkey + máscara desde el búfer de `0xfa0018`)**, con las **direcciones** ya bien contadas:
`r0 = noncache(*[0xfa0018]) + 4`, luego los bytes que se miran son **`PA+5`, `PA+7`, `PA+9`, `PA+10`**
(no `+1/+3/+5/+6` como dice tema-23 §3.4; ver §5.1). claves y bits:

| byte | prueba | bit de la máscara |
|---|---|---|
| `PA+5` | `&0x10` | `0x800000` (23) |
| `PA+7` | `&1`, `&2`, `&4` | `0x100000` (20), `0x1000000` (24), `0x40000` (18) |
| `PA+9` | `&1`, `&4`, `&8`, `&0x40`, y signo ≥ 0 | `0x8` (3), `0x200000` (21), `0x80000` (19), `0x20000` (17), `0x20000` |
| `PA+10` | `&2`, `&1` | `0x10000` (16), `0x10000` |

y la clave de `bfkey` se toma con `0xc62c: add r0,r6,#3` + `and`/`lsr` (`(b&7)|((b>>4)<<3)`) contra la tabla
`0x2e/0x2f→0x11, 0x18→0x14, 0x19→0x18, 0x28→3, 0x1a→0x12, 0x1b→3, 0xc→0x17, 0x2b→0x13, 0x2a→0x15,
0x30/0x31→0x10`. Nombres en `bfkey2str` (`0xbcdc`): `3 = BF_KEY_POWER_SLIDE`, `0 = BF_KEY_DEFAULT`,
`2 = BF_KEY_POWER`…

**Barrido exhaustivo de inmediatos** en todo `.text`: no existe **ningún** `orr …, #0x4000000` ni escritura de
`g_bf+0x14` fuera de `0xc504`, la cadena `0xc7dc…0xc9e0` y `sub_0xb9c4`. Es decir: **la rama `r5==4` es
incapaz de producir los bits 0 y 26**. **VERIFICADO EN BYTES**.

### 3.4 `g_ps+0x8` (tipo de alimentación)

| sitio | instrucción | qué pone |
|---|---|---|
| `0x10e48` (`k_upm_Backup_read_power_status`) | `str r2,[r3,#8]` (+ `0x10e4c` en `+0xc`) | **1** si `Backup 0x92002a == 1` **o** `k_upm_get_ldr_mode()==0x0c`; **`-1`** en cualquier otro caso. **Nunca 2** |
| `0x110a0` (`k_upm_apicb_power_status`) | `str r3,[r6,#8]` | el valor de `msg[4]` del mensaje vivo **`0x920131`** (1 ACV / 2 BATTERY / …) |
| ~~`0x110d8`~~ | `str r0,[r3,#8]` (+`0xc`) | **falso positivo**: `r3` es el **mensaje de respuesta** (`osal_valloc_msg_wait` en `0x110b4`), no `g_ps`. Descartado |

`k_upm_get_ldr_mode` (`0xbc18`) es `ldr r0,[.bss+0xa4]`, y `.bss+0xa4` lo llena la lectura nº4
(`Backup 0x51000f`). Hay incluso una cadena de depuración propia: `.rodata.str1.1+0xd46 = "    g_ps @ %p\n"`.
**VERIFICADO EN BYTES**. Cadenas `PS_TYPE_ACV` (=1) y `PS_TYPE_BATTERY` (=2) en `.rodata.str1.1`.

### 3.5 `dfs2010+0x14`

| sitio | instrucción | qué hace |
|---|---|---|
| `0x11f08` (`k_dfs_apicb`) | `add r2,r2,#1` + `str r2,[r3,#0x14]` | **incrementa** el contador |
| `0x11f4c` (`k_dfs_apicb`) | `str r1,[r3,#0x14]` con `r1=0` | lo **pone a 0** al primer *opener* |
| `0x119a4`, `0x11ac0` (`k_dfs_tsk`) | `str r6,[r4,#0x14]` / `str r3,[r4,#0x14]` | lo fija con un valor que viene del mensaje o de la cola del DFS |

Lectores: `k_dfs_dump_ng` `0x11b1c`, `k_dfs_apicb` `0x11efc`, y los `%d` del log del DFS. **Nadie más en el
módulo lo mira**, y desde luego nadie del camino de apagado ni del térmico. **VERIFICADO EN BYTES**.

---

## 4. El primer encadenado medido: las cuatro palabras en una imagen real de Sony

### 4.1 Localización de `upm.ko` dentro de la WBI (sin adivinar)

1. Firma: los 20 B de `.text+0xefb4` (`k_upm_off_factor_handler_active`) aparecen **una sola vez** en la WBI
   ⇒ `.text` en **PA `0x8d111000`** (el desplazamiento dentro de página coincide: `0xefb4 & 0xfff = 0xfb4`).
2. `.data`: 54 ventanas de 24 B sin punteros reubicados que son **únicas** en la imagen; **48** de ellas dan
   la **misma** base ⇒ `.data` en **PA `0x8d125940`**. **MEDIDO**.
3. Comprobación global: el bloque de `0x8c8` B difiere del fichero en **145** palabras, de las que **10** son
   exactamente los offsets de `.rel.data` y **135** son estado vivo (punteros al heap `0x40aa7xxx`, tabla
   térmica, `g_off_factor`, etc.). Cero diferencias inesperadas. **VERIFICADO EN BYTES**.
4. `.text` cargado vs fichero: **2 623** palabras distintas y **2 623/2 623** caen en una reubicación
   `R_ARM_*` de `.rel.text` ⇒ **el binario que corrió en esa cámara es este `upm.ko`**. **VERIFICADO EN BYTES**.
5. Mapa VA↔PA: `VA = PA - 0x4ddeb000` ⇒ `.text` **VA `0x3f326000`**, `.data` **VA `0x3f33a940`** — que es
   exactamente la base que venían usando `scripts/wbi/upm_modulo.py` (`g_off_factor` = `0x3f33af48`) y el
   tema 9 (`0x3f33af3c`). **MEDIDO** (coincidencia independiente, buena señal).

### 4.2 Las cuatro palabras, leídas (PA `0x8d125940` = `.data`)

| `.data` | palabra | valor | lectura |
|---|---|---|---|
| `+0x5f0` (PA `0x8d125f30`) | `bfkey` | **`0x00000000`** | `BF_KEY_DEFAULT`: **ningún** factor de arranque reconocido en este arranque |
| `+0x5fc` (PA `0x8d125f3c`) | máscara | **`0x04370001`** | bits `{0, 16, 17, 18, 20, 21, 26}` |
| `+0x668` (PA `0x8d125fa8`) | tipo | **`0x00000001`** | `PS_TYPE_ACV`, con `jack = 1` (`g_ps+0xc`) |
| `+0x68c` (PA `0x8d125fcc`) | contador DFS | **`0x00000007`** | 7 eventos contados |

Contexto del mismo bloque (para que se pueda contrastar): `g_bf = {0x40aa7e40, 0x920111, 0, 4, 1, 0x04370001,
2, 0}`; `g_ps = {0x40aa7e80, 0x920111, 1, 1, 0, 0}`; `dfs2010 = {0x40aa8680, 0x4e2beca0, 0, 1, 0x926003, 7,
0x926084, 1, 0x94016a, 0, 0x3c60e8, …}`; `g_off_factor = {0x40aa84c0, 0x920141, 0x27, 0x1c, 0x20, 0x920141,
0x27, 0x1c, 0x20, 0x3f33af6c (cabeza de lista), …, +0x48=7, +0x4c=0x80021060, +0x50=2}`; `g_upm[0] = 0x22`.
Los `0x27/0x1c/0x20` confirman el «último apagado» que ya midió el tema 5, aquí en su fuente original.

### 4.3 El encadenado, eslabón a eslabón

**a) Tipo de alimentación — cadena cerrada y medida.** `Backup 0x51000f → .bss+0xa4` ⇒
`k_upm_get_ldr_mode() == 0x0c` ⇒ `k_upm_Backup_read_power_status` escribe **1** en `g_ps+8` **y** `g_ps+0xc`
(una sola tienda doble, `0x10e48/0x10e4c`). En la imagen, `.data+0x2ec` (`bkid_ldr_boot_mode`) = `0xffffff0c`
(byte bajo `0x0c`) y `g_ps = {…, 1, 1, …}`. Es la primera vez que este valor se explica **con el mecanismo y
el dato a la vez** en una imagen real. **MEDIDO + VERIFICADO EN BYTES**. Corolario: **el mensaje vivo
`0x920131` no hizo falta**; el 2 (`PS_TYPE_BATTERY`) solo puede entrar por ahí.

**b) `bfkey` y máscara — mecanismo cerrado, entradas sin capturar.** La máscara observada tiene los bits
**0 y 26**, que la rama `r5==4` no puede producir (§3.3) y solo `sub_0xb9c4` puede (§3.2). Como la lista de
puertas a `g_bf+0x14` es **cerrada** (dos escritores y nada más), la conclusión es directa:

> La imagen tomó la rama **`r5 == 7`**: `bfkey = tabla[bsf(0x510013)]` y
> `máscara = OR(1 << tabla[i])` para cada bit `i` de `0x510014`, con `tabla` = los 32 B de
> **`Backup 0x920046`**. **INFERENCIA** (mecanismo VERIFICADO EN BYTES; los valores de esas tres propiedades
> no están en ninguna imagen disponible).

Y encaja con lo observado: con `bfkey = 0` la rama `r5==4` exigiría una clave fuera de tabla; con la rama 7 el
`0` sale de `tabla[bsf(0x510013)] == 0`. Las dos lecturas son posibles en teoría, pero **solo la rama 7 explica
los bits 0 y 26**, que están en las **tres** imágenes conocidas (Sony, cámara 4.11, PC 4.20).

**c) Contador DFS — sin modelo, y no hace falta.** `7` en Sony, `7`/`8` en cámara/PC según la fuente (§5.3).
Es un contador de actividad: para igualarlo habría que modelar eventos del DFS, no un periférico. **Se deja
como diferencia explicada**, no como candidato a injerto.

### 4.4 Qué cambia esto en la cadena del `0x13`

Nada: se confirma lo que ya decía tema-23 §7 (ninguna de las cuatro toca el camino térmico; el barrido de
literales de `0x520`, `0x6064` y `0x6968` sigue sin una sola referencia a `.data+0x5e8..0x608` ni
`+0x660..0x678`). Lo que sí cambia es **qué hay que vigilar** si alguien quiere «arreglar» el sellado: la
máscara no es una huella de temperatura ni del búfer de PON del cargador, es **una permutación de
`0x510014` por `0x920046`** (o la cadena de bytes de `0xfa0018`, según la rama).

---

## 5. Correcciones a los informes anteriores

### 5.1 tema-23 §3.4 — los índices de byte del búfer de `0xfa0018` estaban desplazados

El código hace `0xc89c: bl arch_phys_to_noncache` y **`0xc8a0: add r0,r0,#4`** antes de leer. Por tanto los
bytes que deciden la máscara son **`PA+5`, `PA+7`, `PA+9`, `PA+10`**, no `+1/+3/+5/+6`. La clave de `bfkey`
sí es `PA+3` (`0xc62c: add r0,r6,#3`), como decía tema-23. **VERIFICADO EN BYTES**.

### 5.2 tema-23 §3.2 — `r5` es un `u16`

`0xc4e0: uxth r5,r5` trunca antes del despacho: el «motivo de PON» que el cargador deja en el búfer apuntado
por `Backup 0xfa0029` se lee como **media palabra**. Un valor con la mitad alta puesta no cambia la rama, y
el volcado que se haga de ese búfer debe compararse con `& 0xffff`. **VERIFICADO EN BYTES**.

### 5.3 tema-9 vs tema-11 — las dos tablas se contradicen, y ninguna se puede revalidar aquí

- tema-9 (columnas «4.20 PC | 4.11 cámara»): `bfkey 0|3`, máscara `0x043f0001|0x04170001`, tipo `2|1`,
  contador `7|8`.
- tema-11 (columnas «PC | cámara»): `bfkey 3|0`, máscara `0x04170001|0x043f0001`, tipo `1|2`, contador `8|7`.

Es la misma tabla con las columnas **permutadas**; una de las dos etiquetas está mal y **no hay forma de
resolverlo en este repo** (los volcados de 11/2026 no están). Lo único nuevo y de primera mano es la imagen de
Sony: `bfkey 0`, máscara `0x04370001`, tipo `1`, contador `7`. **Pendiente de cerrar** con el volcado de la
cámara 4.11 (no está en disco).

### 5.4 tema-23 §5 — `dfs2010+0x14` no es un «gear»

`k_dfs_apicb` lo **incrementa en 1** y lo **pone a 0**; es un contador de actividad. Llamarlo «grado del DFS»
sugiere un DVFS que el código no hace. **VERIFICADO EN BYTES**.

### 5.5 tema-23 §1 — los dos literales «anónimos» tienen dueño

`0xb9bc` y `0xbb84` los carga `sub_0xb9c4` (§3.2), que **escribe** `g_bf+8` y `g_bf+0x14`. El inventario de
tema-23 era correcto en la lista, incompleto en la atribución.

---

## 6. Cámara frente a emulador: qué está medido y qué no

| dato | fuente | valor | etiqueta |
|---|---|---|---|
| `bfkey` en WBI oficial de Sony | este informe | 0 | **MEDIDO** |
| máscara en WBI oficial de Sony | este informe | `0x04370001` | **MEDIDO** |
| tipo en WBI oficial de Sony | este informe | 1 (ACV, `jack=1`) | **MEDIDO** |
| contador DFS en WBI oficial de Sony | este informe | 7 | **MEDIDO** |
| `.text` de la imagen == `upm.ko` fw321 | este informe | 2 623/2 623 reubicaciones | **VERIFICADO EN BYTES** |
| las cuatro palabras en cámara 4.11 / PC 4.20 | tema 9 y tema 11 | tabla de §0 (contradichas, §5.3) | heredado, **no revalidado** |
| las cuatro palabras en el emulador **hoy** | — | **no medido**: hace falta la NAND, que no está en disco | pendiente |
| el emulador y la cámara parten del mismo Backup | tema 6 | sí (misma `Backup.bin`) | heredado |

Por qué importa la fila «Sony»: la 4.11 de la cámara y la 4.20 del PC se **sellaron** en el PC; la de Sony la
hizo Sony. Que las tres compartan los bits 0 y 26 es la prueba de que ésos **no** son ruido de sellado, y es lo
que ha permitido encontrar el segundo productor.

---

## 7. Punto de lectura exacto (lo que falta, con coordenadas)

Todo lo pendiente se cierra leyendo **siete propiedades de Backup** y **dos búferes**, en el emulador (cuando
haya NAND) y en la próxima captura de la cámara. No hay que inventar nada.

**Direcciones fijas** (idénticas en fw321, 4.11 y 4.20; `VA→PA = -0x4ddeb000` en la WBI de Sony):

| qué | VA | PA en la WBI de Sony | fichero `.ko` |
|---|---|---|---|
| `g_bf` | `0x3f33af28` | `0x8d125f28` | `0x150f4` |
| `bfkey` (`g_bf+8`) | `0x3f33af30` | `0x8d125f30` | `0x150fc` |
| máscara (`g_bf+0x14`) | `0x3f33af3c` | `0x8d125f3c` | `0x15108` |
| tipo (`g_ps+8`) | `0x3f33afa8` | `0x8d125fa8` | `0x15174` |
| contador DFS (`dfs+0x14`) | `0x3f33afcc` | `0x8d125fcc` | `0x15198` |
| `sub_0xb9c4` (escritor 2) | `.text+0xb9c4` = `0x3f3319c4` | — | — |
| `k_upm_setup_boot_factor` | `0x3f3321d0` | — | — |
| escrituras clave | `0x3f332500`/`0x3f332504` (puesta a cero), `0x3f331ad8`/`0x3f331b04` (bfkey, rama 7), `0x3f331b44` (máscara, rama 7), `0x3f336e48` (tipo), `0x3f337f08`/`0x3f337f4c` (contador) | — | — |

**Propiedades a leer** (parser de Backup del tema 5 §12.2, sobre `0x82EC0000` restaurado desde
`/setting/Backup.bin`):

| id | para qué | efecto esperado |
|---|---|---|
| `0xfa0029` | dirección física del búfer de motivo de PON | da el **`u16` `r5`** y con él la rama (4, 7, 1, 6, 5) |
| `0xfa0018` | dirección física del búfer de claves | `PA+3` → clave de `bfkey`; `PA+5/+7/+9/+10` → bits de la máscara |
| `0x510013` | palabra para la rama 7 | `tabla[bsf(valor)]` = `bfkey` |
| `0x510014` | bits para la rama 7 | `OR(1<<tabla[i])` = máscara |
| `0x920046` | **tabla de 32 B** de posiciones de bit | explica los bits 0 y 26 |
| `0x920044`, `0x920045` | máscaras auxiliares de la rama 7 | — |
| `0x51000f` | modo del cargador (`0x0c` ⇒ ACV) | fija `g_ps+8 = 1` |
| `0x92002a`, `0x920012` | estado de alimentación de respaldo | alternativa para `g_ps+8 = 1` |

**Procedimiento concreto en el emulador** (no ejecutado aquí; QEMU no es mío):

1. Volcar la DRAM (`pmemsave`) o usar una instantánea WBI del arranque 4.20.
2. Localizar `.data` de `upm` **por contenido** (las 48 ventanas únicas de §4.1) o por tablas de páginas
   (`scripts/wbi/upm_modulo.py`); no por aritmética de VA sobre la zona de módulos (tema-23 §6.4: sale ceros).
3. Leer las cuatro palabras y las siete propiedades antes y después de `UDIF: resume start: UPM`
   (≈7,7-7,9 s en el arranque medido del tema 5). Con eso se ve la rama y se cierra §4.3-b sin ambigüedad.
4. Si se quiere el **instante exacto** de la escritura: sonda `a6ktrace` en `0x3f3319c4` (r0/r1 = `0x510013`/
   `0x510014`) y en `0x3f3321d0`, y un *watchpoint* de escritura del gdbstub de QEMU sobre `0x3f33af3c`.
5. Criterio de cierre de la duda de §5.3: dos volcados del **mismo** 4.20 con el mismo Backup, uno con la
   cámara encendida con el interruptor y otro por USB; si `bfkey` cambia, la tabla de la rama 7 está en juego.

---

## 8. Reproducción y tests

- De los 10 tests de `tests/test_emu_wbi_23_gbf_estado.py`, **8 pasan**, 1 se salta (el que exige
  `A6000_WBI23_DUMP`) y 1 falla **solo** por la ruta de import de `injerta_bateria` al ejecutar una copia
  fuera del árbol (`~/.cache/a6000-emu/ag70/t23copy.py`, con `KO` apuntando al `upm.ko` de fw321). **MEDIDO**.
- Scripts de este tema (en `~/.cache/a6000-emu/ag70/`, no en el repo): `elf.py`, `syms.py`, `dumpdata.py`,
  `reubic.py`, `ana.py` (desensamblador con literales resueltos), `accesos.py`/`accesos2.py` (inventario de
  accesos), `barrido.py` (barrido alineado de `ldr`), `wbiro.py` (lector WBI), `localiza.py`, `finddata.py`,
  `leedata.py`, `verifica_text.py`, `verifica_data.py`. Todos usan el `.venv` del repo principal.
- No he añadido tests al repo: lo que fijan mis medidas sobre una **imagen** no debe convertirse en un test que
  dependa de `firmware/extracted/` (no está en el repo del emulador). Lo que sí recomiendo fijar cuando haya
  NAND: `CAMPOS_ESTADO_UPM = (0x5F0, 0x5FC, 0x668, 0x68C)` con los valores esperados **medidos**, como pide
  tema-9 §«candidata».

## 9. Límites (lo que no está demostrado)

- **No** he medido las cuatro palabras en el emulador ni en la cámara 4.11/4.20: falta la NAND y los volcados
  de 11/2026 no están en este repo. La tabla de §0 mezcla, y lo dice, medido propio con heredado.
- La asignación «bits 0 y 26 ⇒ rama `r5==7`» es **INFERENCIA** sobre un inventario de escritores que sí está
  verificado; su prueba definitiva es leer `0x510013/0x510014/0x920046` (§7).
- No sé qué significa funcionalmente `r5 == 7` (el «motivo de PON» que publica Loader3): el código solo dice
  que toma `0x510013/0x510014` y la tabla `0x920046`. La etiqueta «7 = ?» sigue abierta en tema-23 §3.2.
- La WBI de Sony es **del paquete 3.21**, no una captura de la cámara del usuario; sus valores son de fábrica
  y no tienen por qué coincidir con los de la 4.11. Sirven como **tercer punto** y como prueba de mecanismo,
  no como sustituto de la captura que falta.
- `g_ps+8 = 1` en la imagen de Sony es coherente con `ldr_mode == 0x0c`, pero también saldría 1 si
  `0x92002a == 1`; sin el Backup no se distingue cuál de las dos condiciones se cumplió.
