# Subagente kernel — escalera SSBI y estado persistido en la WBI

28-11-2026. Trabajo **100 % estático**: bytes de `vmlinux.bin`, OSS de Sony, `bootloader.bin` citado
solo como contexto y las dos WBI del PC. Sin cámara, sin flashear, sin ejecutar firmware.

Este informe no repite el trabajo de Loader3 ni el del anillo de usuario. Se limita al **kernel** y a la
máquina de estados SSBI: qué instrucción escribe cada campo, en qué orden, y qué queda **dentro de la
imagen** que se sella como `WBI1`.

## 0. Veredicto en cinco líneas

1. La escalera es determinista y está entera en `vmlinux.bin` (base `0x40038000`): cuatro stubs de
   reanudación escriben `stat=1..4` en `0x400523a0`; `ssboot_setmode` traduce el `stat` a
   `imgmode/opmode/resmode/state`; `cxd90014_create_warmbootimage` elige el vector y la firma de la
   imagen; `cxd90014_pm_finish` sella `WBI1`.
2. **Solo el peldaño 2 crea una imagen nueva con `stat=2`, `resmode=2`, `state=2` e `imgmode=3`.**
   Es el único sitio donde `ssboot_setmode(2)` escribe `resmode=REWRITE`.
3. La WBI de fábrica de Sony tiene exactamente `stat=2`, `imgmode=3`, `resmode=2`, `state=2`: es una
   foto del peldaño 2 con la cabecera ya promovida a `WBI1`/`_ssboot` por el peldaño 3.
4. La WBI del CFW 4.10 (`20261128-wbi1-sellada`) tiene `stat=0`, `imgmode=1`, `resmode=0`, `state=0`:
   en sus campos SSBI es **el inicializador de `ssboot`** y, salvo 5 B de cabecera, **la misma foto
   `prof` del paso 0** (`20261128-paso0-prof`). No ejecutó el peldaño 2; la imagen no contiene ningún
   resultado de los peldaños 1–2. Solo se le promovió la cabecera y `pm_finish` la selló.
   `SSBI Create Completed!` prueba el peldaño 3, **no** el 2.
5. Para aceptar el 4.11 no basta `WBI1` ni el mensaje: hay que leer el **payload** de la imagen y exigir
   `(0x400523a0, 0x4037e3b8, 0x4037e3bc, 0x4037e3c0, 0x4037e3c4) = (2, 3, 0, 2, 2)`. El 4.10 da
   `(0, 1, 0, 0, 0)`. El `stat` vivo tras arrancar será 4; el `stat` guardado en la imagen es el
   histórico del momento de la captura.

Etiquetas: **VERIFICADO** (bytes o fuente citada), **INFERENCIA** (encaje razonado), **NO PROBADO**
(hace falta cámara).

## 1. Material, base y método

| Elemento | Ruta / valor |
| --- | --- |
| Kernel | `firmware/extracted/fw321/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked_unpacked/vmlinux.bin` |
| Tamaño / SHA-256 | `3 478 912 B` (`0x351580`) / `1ad249a2f231785e8d036fb8be2bbb90ca7bcbb00fd24f4a87647a92acd55053` |
| Base de carga | `0x40038000`; `offset = VA - 0x40038000`; `física = VA + 0x40000000` |
| Kallsyms | `analysis/camera-dumps/senser-shell-20261020-180946/shell.txt` |
| OSS principal | `analysis/session18/codex-g/oss-linux/linux/` (`arch/arm/mach-cxd90014/{pm.c,resume.S,sleep.S}`, `arch/arm/common/warm.c`, `kernel/power/ssboot/main.c`, `kernel/power/suspend.c`) |
| OSS equivalente | `analysis/session18/main/sony-oss-extracted/linux/`: `pm.c` y `resume.S` idénticos; no trae `kernel/power/ssboot/` |
| WBI 4.10 | `analysis/camera-dumps/20261128-wbi1-sellada/part00..07.bin`, 62 914 560 B, SHA-256 `491de85c…` |
| WBI paso 0 | `analysis/camera-dumps/20261128-paso0-prof/part00..07.bin`, SHA-256 `19230367…` |
| WBI Sony 3.21 | `firmware/extracted/fw321/firmware.tar_unpacked/0700_part_image/dev/nflasha5`, SHA-256 `fe080cda…` |

La base se comprueba con tres anclas independientes:

- `_stext = 0x40038160` en kallsyms y el código de excepción empieza en el offset `0x160` del fichero.
- El literal `0x400523a0` aparece en el pool de `pm_finish` y el valor inicial de esa VA en el fichero
  es `00 00 00 00`.
- Los stubs de `resume.S` en `0x400523a4..0x400523cc` coinciden instrucción a instrucción con el OSS y
  con el `str r1,[r0]` que calcula `0x400523a0` (ver §2.1).

## 2. Símbolos, VA, offsets y bytes

| Símbolo | VA | Offset en `vmlinux.bin` | Papel |
| --- | ---: | ---: | --- |
| `cxd90014_ssboot_stat` | `0x400523a0` | `0x1a3a0` | palabra de estado; `.long 0` |
| `cxd90014_cpu_resume_profile` | `0x400523a4` | `0x1a3a4` | stub `stat=1` |
| `cxd90014_cpu_resume_optimize` | `0x400523ac` | `0x1a3ac` | stub `stat=2` |
| `cxd90014_cpu_resume_ssboot_pre` | `0x400523b4` | `0x1a3b4` | stub `stat=3` |
| `cxd90014_cpu_resume_ssboot` | `0x400523bc` | `0x1a3bc` | stub `stat=4` |
| `cxd90014_cpu_resume_common` | `0x400523c4` | `0x1a3c4` | `sub r0,pc,#0x2c`; `str r1,[r0]` |
| `cxd90014_pm_finish` | `0x40051ee8` | `0x19ee8` | sella `WBI1` si `stat==3` |
| `cxd90014_create_warmbootimage` | `0x400522ec` | `0x1a2ec` | elige vector/firma según `stat` |
| `cxd_create_warmbootimage` | `0x4004be04` | `0x13e04` | crea la imagen; `do_make_image` inline |
| `cxd_rewrite_wbheader` | `0x4004c120` | `0x14120` | reescribe solo la cabecera |
| `ssboot_setmode` | `0x400935e4` | `0x5b5e4` | traduce `stat` a `img/op/res/state` |
| `get_ssboot_stat` | `0x40051ecc` | `0x19ecc` | lee `stat` |
| `cxd90014_pm_enter` | `0x40052220` | `0x1a220` | llama `ssboot_setmode` al reanudar |
| `ssboot` (struct) | `0x4037e1b0` | `0x3461b0` | `memmap` + configuración SSBI |

Los nombres y direcciones salen de kallsyms (`shell.txt:952, 953, 1137, 1138, 1148, 1151–1158, 2888`).
La correspondencia VA→offset se verificó con los literales del propio código.

### 2.1 `stat` y los cuatro stubs de reanudación

Bytes en `0x400523a0..0x400523cc` (idénticos en `vmlinux.bin`, en la WBI 4.10 y en la de Sony salvo el
primer word):

```text
400523a0: 00 00 00 00   .long 0                  ; cxd90014_ssboot_stat
400523a4: 01 10 a0 e3   mov r1, #1               ; _profile
400523a8: 05 00 00 ea   b   0x400523c4
400523ac: 02 10 a0 e3   mov r1, #2               ; _optimize
400523b0: 03 00 00 ea   b   0x400523c4
400523b4: 03 10 a0 e3   mov r1, #3               ; _ssboot_pre
400523b8: 01 00 00 ea   b   0x400523c4
400523bc: 04 10 a0 e3   mov r1, #4               ; _ssboot
400523c0: ff ff ff ea   b   0x400523c4
400523c4: 2c 00 4f e2   sub r0, pc, #0x2c        ; pc=0x400523cc → r0=0x400523a0
400523c8: 00 10 80 e5   str r1, [r0]             ; *stat = r1
400523cc: d3 f0 21 e3   msr cpsr_c, #0xd3        ; cxd90014_cpu_resume
```

La aritmética del `pc` es la prueba de que `0x400523c4` escribe exactamente en `0x400523a0`:
`0x400523cc - 0x2c = 0x400523a0`. **VERIFICADO** (bytes).

Consecuencia: **quien elige el peldaño es el loader**, al saltar al `resume_vector` de la cabecera. El
kernel no deduce el peldaño: lo recibe escrito por el stub. Si el loader arranca en frío (caso `invl`),
no pasa por ningún stub y `stat` se queda en el `.long 0`.

### 2.2 `cxd90014_pm_finish` — el sello `WBI1`

`VA 0x40051ee8`, offset `0x19ee8`. La rama relevante:

```text
40051efc: 44 40 9f e5   ldr r4, [pc, #0x44]   ; r4 = 0x400523a0
...
40051f14: 00 30 94 e5   ldr r3, [r4]         ; r3 = stat
40051f18: 03 00 53 e3   cmp r3, #3           ; SSBOOT_SSBOOT_PRE
40051f1c: 06 00 00 1a   bne 0x40051f3c       ; si no, solo wbi_resume_drop()
40051f20: 24 00 9f e5   ldr r0, [pc, #0x24]  ; 0x402f7cf0 = "WBI1"
40051f24: 24 10 9f e5   ldr r1, [pc, #0x24]  ; 0x400523bc = _ssboot
40051f28: 7c e8 ff eb   bl  0x4004c120      ; cxd_rewrite_wbheader("WBI1", _ssboot)
40051f2c: 20 00 9f e5   ldr r0, [pc, #0x20]  ; 0x402f7cf5 = "SSBI Create Completed!\n"
40051f30: 04 30 a0 e3   mov r3, #4
40051f34: 00 30 84 e5   str r3, [r4]         ; stat = 4
40051f38: 44 d6 08 eb   bl  0x40287850      ; printk
40051f3c: e0 e6 ff eb   bl  0x4004bac4      ; wbi_resume_drop()
40051f40: 18 a8 9d e8   ldm sp, {r3, r4, fp, sp, pc}
```

Pool de literales:

```text
40051f44: bc 46 39 40  → 0x403946bc   (reboot_reason/estado auxiliar)
40051f48: a0 23 05 40  → 0x400523a0   (stat)
40051f4c: f0 7c 2f 40  → 0x402f7cf0   "WBI1"
40051f50: bc 23 05 40  → 0x400523bc   _ssboot
40051f54: f5 7c 2f 40  → 0x402f7cf5   "SSBI Create Completed!\n"
```

La rama solo se ejecuta con `stat==3`. Escribe `stat=4` **en RAM** y reescribe **solo la cabecera** de
la imagen (ver §2.4); no vuelve a capturar páginas. Es el peldaño 3→4.

### 2.3 `cxd90014_create_warmbootimage` — qué imagen y qué vector

`VA 0x400522ec`, offset `0x1a2ec`. Empieza poniendo `cxd90014_mem_alive = 0` y ramifica por `stat`:

```text
400522f8: 70 30 9f e5   ldr r3, [pc, #0x70]   ; 0x403946bc (mem_alive)
400522fc: 00 40 a0 e3   mov r4, #0
40052300: 00 40 83 e5   str r4, [r3]         ; cxd90014_mem_alive = 0
40052304: 68 30 9f e5   ldr r3, [pc, #0x68]  ; 0x400523a0 (stat)
40052308: 00 30 93 e5   ldr r3, [r3]
4005230c: 01 00 53 e3   cmp r3, #1
40052310: 07 00 00 0a   beq 0x40052334       ; caso 1: PROFILE
40052314: 02 00 00 3a   blo 0x40052324       ; caso 0: MINSSBI
40052318: 02 00 53 e3   cmp r3, #2
4005231c: 0f 00 00 1a   bne 0x40052360       ; default (3, 4, otros)
40052320: 07 00 00 ea   b   0x40052344       ; caso 2: OPTSSBI
```

| `stat` | Rama | Qué hace | Bytes clave | Vector/firma resultante |
| ---: | --- | --- | --- | --- |
| 0 | `0x40052324` | `cxd_create_warmbootimage(_profile, 0)` | `04 10 a0 e1`; `ldr r0,[pc,#0x48]`→`0x400523a4`; `bl 0x4004be04` | imagen completa, `prof` + `_profile` |
| 1 | `0x40052334` | **solo** `cxd_rewrite_wbheader("prof", _optimize)` | `ldr r1`→`0x400523ac`; `ldr r0`→`0x402f6954`; `bl 0x4004c120` | cabecera `prof` + `_optimize`; **no crea imagen** |
| 2 | `0x40052344` | `cxd_create_warmbootimage(_ssboot_pre, 0)` y `em_reboot(1)` | `ldr r0`→`0x400523b4`; `bl 0x4004be04`; `mov r0,#1`; `bl 0x400522cc` | imagen nueva `WBI0` + `_ssboot_pre`, reinicio duro |
| 3, 4, otros | `0x40052360` | `cxd_create_warmbootimage(_cpu_resume, 0)` | `ldr r0`→`0x400523cc`; `bl 0x4004be04` | imagen normal; `do_make_image` deja `invl` (default) |

Pool:

```text
40052370: bc 46 39 40  → 0x403946bc
40052374: a0 23 05 40  → 0x400523a0  stat
40052378: a4 23 05 40  → 0x400523a4  _profile
4005237c: ac 23 05 40  → 0x400523ac  _optimize
40052380: 54 69 2f 40  → 0x402f6954  "prof"
40052384: b4 23 05 40  → 0x400523b4  _ssboot_pre
40052388: cc 23 05 40  → 0x400523cc  _cpu_resume
```

La rama 2 es la única que crea una imagen después de que el stub `_optimize` haya escrito `stat=2` y
después de que `ssboot_setmode(2)` haya dejado `resmode=2`, `state=2`, `imgmode=3`. Es, por tanto, la
única rama que puede producir el payload `2/2/2` (con `imgmode=3`).

### 2.4 `cxd_rewrite_wbheader` — escribe 4 B de firma y 4 B de vector

`VA 0x4004c120`, offset `0x14120`. Bytes relevantes:

```text
4004c154: c8 40 9f e5   ldr r4, [pc, #0xc8]   ; 0x4037947c (estructura con wbheader en +0x7c)
4004c158: 01 51 85 e2   add r5, r5, #0x40000000 ; entry VA → física
4004c15c: 7c 00 84 e2   add r0, r4, #0x7c    ; &wbheader
4004c160: a3 08 00 eb   bl  0x4004e3f4       ; open/read del dispositivo
4004c164: 7c 00 84 e2   add r0, r4, #0x7c    ; &wbheader.fVersion
4004c168: 06 10 a0 e1   mov r1, r6          ; fver
4004c16c: 04 20 a0 e3   mov r2, #4
4004c170: 2a c0 04 eb   bl  0x4017c220      ; memcpy(fVersion, fver, 4)
4004c174: 88 50 84 e5   str r5, [r4, #0x88]  ; wbheader.resume_vector = entry + 0x40000000
4004c178: 7c 00 84 e2   add r0, r4, #0x7c
4004c17c: 5f 08 00 eb   bl  0x4004e300      ; wbi_rewrite_header(&wbheader)
```

`r4+0x7c` es la base del `struct wb_header`; `r4+0x88 = (r4+0x7c)+0xc` es `resume_vector`. El OSS lo
confirma (`warm.c:1223-1235`: `wbi_read_header`, `memcpy(fVersion, fver, 4)`,
`resume_vector = virt_to_phys(entry)`, `wbi_rewrite_header`). **No toca las secciones ni el payload.**

### 2.5 `ssboot_setmode` — el traductor `stat` → estado

`VA 0x400935e4`, offset `0x5b5e4`. Base del struct en el literal `0x40093680 = 0x4037e1b0`:

```text
400935f0: 88 30 9f e5   ldr r3, [pc, #0x88]  ; r3 = 0x4037e1b0 (ssboot)
400935f4: 04 00 50 e3   cmp r0, #4
400935f8: 00 f1 9f 97   ldrls pc, [pc, r0, lsl #2]
400935fc: 1a 00 00 ea   b 0x4009366c          ; default
40093600: 14 36 09 40   .word 0x40093614      ; case 0
40093604: 28 36 09 40   .word 0x40093628      ; case 1
40093608: 40 36 09 40   .word 0x40093640      ; case 2
4009360c: 54 36 09 40   .word 0x40093654      ; case 3
40093610: 54 36 09 40   .word 0x40093654      ; case 4
```

Los stores de cada caso (direcciones relativas a `0x4037e1b0`):

| `stat` | `state` `+0x214` | `resmode` `+0x210` | `imgmode` `+0x208` | Bytes |
| ---: | ---: | ---: | ---: | --- |
| 0 | 1 PREPARE | 0 NORMAL | 1 MIN | `40093614: 01 20 a0 e3`; `4009361c: 14 22 83 e5`; `40093620: 10 12 83 e5`; `40093678: 08 22 83 e5` |
| 1 | 2 SNAPSHOT | 1 PROFILE | 3 OPTIMIZE | `40093628: 02 20 a0 e3`; `4009362c: 14 22 83 e5`; `40093630: 01 20 a0 e3`; `40093634: 10 22 83 e5`; `40093638: 02 20 82 e2` |
| 2 | 2 SNAPSHOT | 2 REWRITE | 3 OPTIMIZE | `40093640: 02 20 a0 e3`; `40093644: 14 22 83 e5`; `40093648: 10 22 83 e5`; `4009364c: 01 20 82 e2` |
| 3 y 4 | 2 SNAPSHOT | 0 NORMAL | 3 OPTIMIZE | `40093654: 02 20 a0 e3`; `40093658: 14 22 83 e5`; `4009365c: 00 20 a0 e3`; `40093660: 10 22 83 e5`; `40093664: 03 20 82 e2` |
| otro | 0 IDLE | 0 NORMAL | 0 NULL | `4009366c: 00 20 a0 e3`; `40093670: 14 22 83 e5`; `40093674: 10 22 83 e5` |

El store común de `imgmode` está en `0x40093678: 08 22 83 e5` (`str r2,[r3,#0x208]`). El layout del
struct (`internal.h:138-148`) da los offsets:

```text
memmap:  num_region(4) + padding(4) + 32 * 16 = 0x208
0x4037e1b0 + 0x208 = 0x4037e3b8   imgmode
0x4037e1b0 + 0x20c = 0x4037e3bc   opmode
0x4037e1b0 + 0x210 = 0x4037e3c0   resmode
0x4037e1b0 + 0x214 = 0x4037e3c4   state
```

Enumerados del OSS (`internal.h:103-135`): `IMGMODE NULL/MIN/MAX/OPTIMIZE = 0/1/2/3`;
`RESMODE NORMAL/PROFILE/REWRITE = 0/1/2`; `STATE IDLE/PREPARE/SNAPSHOT/WRITING/RESUMED/ERROR = 0..5`.
Los inmediatos del binario coinciden. **VERIFICADO** (bytes) + nombres del OSS.

Quién llama a `ssboot_setmode`: `cxd90014_pm_enter`, `VA 0x40052220`, en `0x40052290`:

```text
40052254: e0 e2 ff eb   bl  pm_get_state
40052258: 04 00 50 e3   cmp r0, #4              ; PM_SUSPEND_DISK ("warm")
4005225c: 0c 00 00 1a   bne 0x40052294
40052260: 12 ff ff eb   bl  pm_is_mem_alive
40052264: 00 00 50 e3   cmp r0, #0
40052268: 09 00 00 1a   bne 0x40052294
...
40052280: 28 00 9f e5   ldr r0, [pc, #0x28]   ; 0x402f7da5 = "WARMBOOT\n"
40052284: 71 d5 08 eb   bl  printk
40052288: 24 30 9f e5   ldr r3, [pc, #0x24]   ; 0x400523a0
4005228c: 00 00 93 e5   ldr r0, [r3]           ; r0 = stat
40052290: d3 04 01 eb   bl  0x400935e4        ; ssboot_setmode(stat)
```

Es exactamente el OSS `pm.c:180-192`: solo en `PM_SUSPEND_DISK` y con `pm_is_mem_alive()==0`, tras
volver de `cxd90014_cpu_suspend`. Es decir, **en la reanudación de un `warm`**, no en un arranque frío.

### 2.6 `do_make_image` — la firma `"invl"` → `"prof"` / `"WBI0"`

Está inline en `cxd_create_warmbootimage` (`VA 0x4004be04`). Primero escribe `"invl"`:

```text
4004beec: 00 12 9f e5   ldr r1, [pc, #0x200]  ; 0x402f68fe = "invl"
4004bef0: 04 20 a0 e3   mov r2, #4
4004bef4: ec 01 9f e5   ldr r0, [pc, #0x1ec]  ; 0x403794f8 = &wbheader.fVersion
4004bef8: c8 c0 04 eb   bl  0x4017c220      ; memcpy(fVersion, "invl", 4)
```

Al final, según `get_ssboot_stat()`:

```text
4004bfa0: c9 17 00 eb   bl  0x40051ecc       ; get_ssboot_stat()
4004bfa4: 00 00 50 e3   cmp r0, #0
4004bfa8: 02 00 00 0a   beq 0x4004bfb8      ; stat 0 → "prof"
4004bfac: 02 00 50 e3   cmp r0, #2
4004bfb0: 08 00 00 1a   bne 0x4004bfd8      ; default → warning, deja "invl"
4004bfb8: 28 01 9f e5   ldr r0, [pc, #0x128] ; &wbheader
4004bfbc: 3c 11 9f e5   ldr r1, [pc, #0x13c] ; 0x402f6954 = "prof"
4004bfc0: 01 00 00 ea   b   0x4004bfcc
4004bfc4: 1c 01 9f e5   ldr r0, [pc, #0x11c] ; &wbheader
4004bfc8: 34 11 9f e5   ldr r1, [pc, #0x134] ; 0x402f6959 = "WBI0"
4004bfcc: 04 20 a0 e3   mov r2, #4
4004bfd0: 92 c0 04 eb   bl  0x4017c220      ; memcpy(fVersion, r1, 4)
```

Literales: `0x4004c0e8 → 0x403794f8`; `0x4004c0f4 → 0x402f68fe` (`"invl"`);
`0x4004c100 → 0x402f6954` (`"prof"`); `0x4004c104 → 0x402f6959` (`"WBI0"`);
`0x4004c108 → 0x402f695e` (warning). **VERIFICADO** (bytes) y OSS `warm.c:1128, 1152-1168`.

## 3. La escalera, paso a paso

La tabla siguiente separa **`stat` en RAM** (lo que escribe el stub al reanudar) de **payload de la
imagen** (lo que queda en `nflasha5`). Es la distinción clave:

| Paso | `stat` RAM | Entrada (vector) | Quién escribe `stat` | `ssboot_setmode` (img/op/res/state) | Acción en el `warm` | Cabecera/vector en flash | Payload persistido |
| ---: | ---: | --- | --- | --- | --- | --- | --- |
| 0 MINSSBI | 0 | arranque frío (sin stub) | `.long 0` de `resume.S` | no se llama: inicializador `1/0/0/0` | caso 0: imagen completa `_profile` | `prof` / `0x800523a4` | `1/0/0/0`, `stat=0` |
| 1 PROFILE | 1 | `0x800523a4` | `_profile` (`0x400523a4`) | `3/0/1/2` | caso 1: **solo** cabecera `_optimize` | `prof` / `0x800523ac` | sigue el paso 0: `1/0/0/0` |
| 2 OPTSSBI | 2 | `0x800523ac` | `_optimize` (`0x400523ac`) | `3/0/2/2` | caso 2: imagen nueva `_ssboot_pre` + `em_reboot(1)` | `WBI0` / `0x800523b4` | **`3/0/2/2`, `stat=2`** |
| 3 SSBOOT_PRE | 3 | `0x800523b4` | `_ssboot_pre` (`0x400523b4`) | `3/0/2/2` | `pm_finish`: cabecera `WBI1`/`_ssboot`, `stat=4`, printk | `WBI1` / `0x800523bc` | **sigue el paso 2: `3/0/2/2`** |
| 4 SSBOOT | 4 | `0x800523bc` | `_ssboot` (`0x400523bc`) | `3/0/2/2` | default: imagen `invl`/`_cpu_resume` si hay otro `warm` | `invl` / `0x800523cc` | el paso 2 si no se recaptura |

Notas:

- La llamada a `cxd90014_create_warmbootimage` está en `cxd90014_cpu_suspend` (`sleep.S`, VA
  `0x4037bea0`), en `0x4037bf10: f5 58 f3 eb  bl 0x400522ec`, y solo se ejecuta si
  `modeflag == PM_ENTER_NORMAL` (`0x4037bf04: ldr r0,[modeflag]; cmp r0,#0; bne goto_suspend`).
  Si `create` devuelve 0, el flujo sigue a `goto_suspend`; si devuelve distinto de 0, restaura
  registros y vuelve. Es el punto que convierte un `warm` en una captura de imagen.
- El paso 1 **no rehace la imagen**: `cxd_rewrite_wbheader` solo mueve el vector. El payload sigue
  siendo el del paso 0. Esto es importante: la cabecera `prof` con vector `_optimize` no implica que
  haya una foto nueva.
- El paso 2 **sí rehace la imagen**: es el único `cxd_create_warmbootimage` que se ejecuta con
  `stat==2`, y el único que deja `resmode=2`. Además, `em_reboot(1)` reinicia en duro.
- El paso 3 **no rehace la imagen**: `pm_finish` solo reescribe la cabecera y `stat=4` en RAM.
- El paso 4, si se produce un `warm`, crea una imagen normal con `invl` (el `switch` de `do_make_image`
  no escribe firma en el `default`). Ese `invl` hace que el siguiente arranque sea frío.

### 3.1 Secuencia completa desde un frío con `invl`

```text
Loader lee "invl" → arranque frío (no resume)
  kernel: stat = 0 ; ssboot = {img=1, op=0, res=0, state=0}
  usuario: warm
  sleep.S → cxd90014_create_warmbootimage(stat=0)
          → cxd_create_warmbootimage(_profile)
          → do_make_image: fVersion "prof", vector 0x800523a4
          → payload {1,0,0,0}, stat=0
  apagado

Loader lee "prof" → modo 12, salta 0x800523a4
  stub _profile: stat = 1
  pm_enter: ssboot_setmode(1) → {3,0,1,2}
  usuario: warm
  caso 1: cxd_rewrite_wbheader("prof", 0x800523ac)   ← no hay imagen nueva
  apagado

Loader lee "prof" → salta 0x800523ac
  stub _optimize: stat = 2
  pm_enter: ssboot_setmode(2) → {3,0,2,2}
  usuario: warm
  caso 2: cxd_create_warmbootimage(_ssboot_pre)
          do_make_image: fVersion "WBI0", vector 0x800523b4
          payload {3,0,2,2}, stat=2
          em_reboot(1)

Loader lee "WBI0" → salta 0x800523b4
  stub _ssboot_pre: stat = 3
  pm_enter: ssboot_setmode(3) → {3,0,2,2}
  pm_finish: cxd_rewrite_wbheader("WBI1", 0x800523bc)
             stat = 4 ; printk("SSBI Create Completed!")
  payload sigue {3,0,2,2}, stat=2

Loader lee "WBI1" → salta 0x800523bc
  stub _ssboot: stat = 4
  pm_enter: ssboot_setmode(4) → {3,0,2,2}
  arranque caliente normal
```

Por tanto, **el `2/2/2` no lo produce el arranque frío con `invl`**: lo produce el cuarto ciclo, y queda
grabado en el payload que se creó en el paso 2. El `invl` solo garantiza que la escalera empiece en 0.
**VERIFICADO** (bytes/OSS); la travesía física del 4.11 sigue **NO PROBADA**.

## 4. Contraste byte a byte: 4.10 frente a Sony

### 4.1 Cabeceras

| Campo (offset en la cabecera) | 4.10 sellada | Sony 3.21 |
| --- | --- | --- |
| `fVersion` (0x00) | `WBI1` | `WBI1` |
| `sections` (0x04) | 1277 (`0x4fd`) | 1164 (`0x48c`) |
| `flag` (0x08) | `0x9` | `0x9` |
| `resume_vector` (0x0c) | `0x800523bc` (`_ssboot`) | `0x800523bc` (`_ssboot`) |
| `dVersion` (0x10) | `0x20060224` | `0x20060224` |
| `sector_size` (0x14) | `0x200` | `0x200` |
| `r_data_size` (0x18) | `0x215ac00` | `0x280c600` |
| `kern_start/size` (0x1c/0x20) | `0/0` | `0/0` |
| `kern_cksum` (0x24) | `0x0f0f0f0f` | `0x0f0f0f0f` |
| `o_data_size` (0x28) | `0x9adf000` | `0xa4fc000` |

Hex de las dos cabeceras (44 B):

```text
4.10: 57424931 fd040000 09000000 bc230580 24020620 00020000 00ac1502 00000000 00000000 0f0f0f0f 00f0ad09
Sony: 57424931 8c040000 09000000 bc230580 24020620 00020000 00c68002 00000000 00000000 0f0f0f0f 00c04f0a
```

Las dos cabeceras son `WBI1`/`_ssboot`. **La cabecera no distingue el peldaño**: las dos apuntan al
mismo vector de arranque caliente.

### 4.2 Payload SSBI

El bloque `ssboot` está en `0x4037e1b0`; los campos útiles, en `0x4037e3b0..0x4037e3c8`:

| Dirección | Campo | `vmlinux.bin` (inicializador) | 4.10 | Sony |
| --- | --- | ---: | ---: | ---: |
| `0x400523a0` | `stat` | `0` | `0` | `2` |
| `0x4037e3b8` | `imgmode` | `1` (MIN) | `1` | `3` (OPTIMIZE) |
| `0x4037e3bc` | `opmode` | `0` (NORMAL) | `0` | `0` |
| `0x4037e3c0` | `resmode` | `0` (NORMAL) | `0` | `2` (REWRITE) |
| `0x4037e3c4` | `state` | `0` (IDLE) | `0` | `2` (SNAPSHOT) |

Bytes crudos del bloque (16 B en `0x4037e3b8`):

```text
vmlinux : 01 00 00 00  00 00 00 00  00 00 00 00  00 00 00 00
4.10    : 01 00 00 00  00 00 00 00  00 00 00 00  00 00 00 00
Sony    : 03 00 00 00  00 00 00 00  02 00 00 00  02 00 00 00
```

Y el bloque completo `0x4037e3b0..0x4037e3c8`:

```text
vmlinux : 00000000 00000000 01000000 00000000 00000000 00000000
4.10    : 00000000 00000000 01000000 00000000 00000000 00000000
Sony    : 00000000 00000000 03000000 00000000 02000000 02000000
```

El `stat` está fuera de ese bloque, en `0x400523a0`, y solo cambia su primer word; el código de los
stubs que sigue es idéntico:

```text
0x400523a0 (16 B):
vmlinux/4.10: 00 00 00 00  01 10 a0 e3  05 00 00 ea  02 10 a0 e3
Sony        : 02 00 00 00  01 10 a0 e3  05 00 00 ea  02 10 a0 e3
```

### 4.3 El 4.10 es el inicializador, no una foto del peldaño 2

Comparación del bloque de 0x220 B (`0x4037e1b0..0x4037e3d0`) contra `vmlinux.bin`:

```text
4.10: 4 bytes distintos, todos en memmap (0x4037e1b0, 0x4037e1bb, 0x4037e1c3, 0x4037e1c7)
Sony: 7 bytes distintos: los 4 de memmap + imgmode (0x4037e3b8) + resmode (0x4037e3c0) + state (0x4037e3c4)
```

Es decir: **el 4.10 no difiere del inicializador en ninguno de los campos SSBI**. Su `ssboot` es el
estado de un arranque frío que nunca ejecutó `ssboot_setmode` (o que solo ejecutó el inicializador).
Sony difiere, además de los 4 B de `memmap`, exactamente en los tres campos que escribe
`ssboot_setmode(2)`.

### 4.4 El 4.10 es la foto `prof` del paso 0 con 5 B de cabecera cambiados

Comparación de los 62 914 560 B del volcado sellado contra `20261128-paso0-prof`:

```text
diff offsets (0-based): 0, 1, 2, 3, 12
0x00..0x03: "prof" → "WBI1"
0x0c:       0xa4   → 0xbc        (vector 0x800523a4 → 0x800523bc)
```

Todo lo demás —las 1277 secciones, el payload, el `stat=0`, el `ssboot` inicializador— es **idéntico**.
La cabecera del paso 0 era:

```text
70726f66 fd040000 09000000 a4230580 24020620 00020000 00ac1502 ...
"prof",   1277,    0x9,      0x800523a4, ...
```

La secuencia de la sesión del 28-11 fue: foto `prof` del paso 0 → `escalera.py --paso pre` escribe
`WBI0`/`_ssboot_pre` en el sector 0 → la cámara reanuda, `pm_finish` ejecuta el peldaño 3 y la sella
como `WBI1`/`_ssboot` → volcado. El payload no se volvió a capturar. **VERIFICADO** (diff de 5 B) y
coherente con el traspaso de la sesión.

El paquete 4.10 instala este mismo miembro: su `nflasha5` mide 35 277 728 B y coincide con los
primeros 35 277 728 B del volcado (`reports/film-pb-1-traspaso-auditoria-wbi-410-20261128.md`). Por eso
el negro del 4.10 es el de esta foto, no el de una imagen creada por la escalera.

### 4.5 El klog del sellado

En `analysis/camera-dumps/20261128-reanudacion-normal/klog.txt`:

```text
[    2.641378] WARMBOOT
...
[    2.775875] SSBI Create Completed!
```

No hay líneas de `start profiling`, `optimize`, `count_sections` ni `do_make_image` en ese arranque.
El mensaje sale de `pm_finish` con `stat==3`; es la prueba del peldaño 3, no la del 2.

## 5. Por qué `stat=0/resmode=0/state=0` prueba que no hubo peldaño 2

El argumento tiene tres piezas y no depende de interpretar el klog:

1. **El peldaño 2 es el único que escribe `resmode=2`.** `ssboot_setmode` es el único escritor de
   `resmode` en el camino WBI (`warm.c` no lo toca; `suspend.c` no llama a `ssboot_prepare` ni a
   `ssboot_finish` cuando `CONFIG_WARM_BOOT_IMAGE` está activo y el estado es `PM_SUSPEND_DISK`; en
   `/proc/ssboot`, `resmode` y `state` son de solo lectura, `proc.c:309,589`; el cmdline guardado no
   trae `ssboot_resmode`, 0 coincidencias en las dos WBI). Solo el `case 2`
   (`0x40093640..0x40093650`) escribe `resmode=2`. Por tanto, una imagen nacida en el peldaño 2
   **tiene que** llevar `resmode=2`.
2. **El peldaño 2 es el único que crea una imagen con `stat=2`.** El stub `_optimize` escribe `stat=2`
   antes de reanudar; el `case 2` de `cxd90014_create_warmbootimage` es el único que llama a
   `cxd_create_warmbootimage` después de eso. Esa imagen es la que lleva `stat=2` en el payload.
3. **El 4.10 tiene `resmode=0`, `state=0`, `imgmode=1`, `stat=0`.** No es el resultado de ninguna de
   las ramas del peldaño 2. Es exactamente el inicializador de `ssboot` y el payload del paso 0. No
   hay ninguna otra rama que produzca esa combinación: el paso 0 produce
   `(img,op,res,state) = (1,0,0,0)`; el paso 1 no crea imagen; el paso 3 no crea imagen; el paso 4
   produce `(3,0,2,2)`. Luego el 4.10 no pasó por el 2.

La pieza que podría confundir es el mensaje `SSBI Create Completed!`. Ese mensaje lo imprime
`cxd90014_pm_finish` cuando `stat==3`, y `pm_finish` **solo reescribe la cabecera**. No crea la imagen,
no vuelve a capturar páginas y no escribe `resmode`. El 4.10 lo demuestra empíricamente: la cabecera es
`WBI1`/`_ssboot` y el payload sigue siendo el del paso 0. Por tanto:

> `WBI1` + `SSBI Create Completed!` prueban el peldaño 3. El único que prueba el peldaño 2 es el
> payload `stat=2, imgmode=3, resmode=2, state=2`.

Esto explica el negro del 4.10 sin recurrir al anillo: al arrancar, el loader salta a `_ssboot` y el
stub escribe `stat=4`; `pm_enter` llama `ssboot_setmode(4)` y deja `(img,op,res,state) = (3,0,2,2)`
en RAM, pero la foto de RAM restaurada es la del paso 0 (app en un estado normal, sin la optimización
del paso 2). El estado SSBI “vivo” y el contenido de la foto no son coherentes: se reanuda una foto
fría como si fuera un SSBI optimizado.

## 6. Qué implica para el 4.11 y cómo aceptarlo

El `nflasha5` del 4.11 es un bloque de `0x40000` B con cabecera `invl` (44 B) y el resto a cero:

```text
696e766c fd040000 09000000 bc230580 24020620 00020000 00ac1502 ...
"invl",   1277,    0x9,      0x800523bc, ...
CRC-32 0x192f7dae ; 0 B no nulos después del byte 44
```

Ese `invl` no es una imagen: es una lápida para que Loader3 elija el arranque frío. El kernel empieza
en `stat=0` y la escalera debe recorrer los cuatro ciclos. El resultado que hay que buscar en el volcado
final es:

```text
0x400523a0 = 0x00000002   stat   = CREATE_OPTSSBI
0x4037e3b8 = 0x00000003   imgmode= OPTIMIZE
0x4037e3bc = 0x00000000   opmode = NORMAL
0x4037e3c0 = 0x00000002   resmode= REWRITE
0x4037e3c4 = 0x00000002   state  = SNAPSHOT
```

Criterio de aceptación:

- **Válido**: cabecera `WBI1`/`0x800523bc` **y** payload `(2,3,0,2,2)`.
- **No válido**: cabecera `WBI1`/`0x800523bc` con payload `(0,1,0,0,0)` — es el caso 4.10: se saltó el
  peldaño 2.
- **No válido**: cabecera `prof` o `WBI0` — la escalera no terminó.
- No usar `SSBI Create Completed!` como único criterio: el 4.10 también lo imprimió.

Advertencia: el `stat` **vivo** después de arrancar desde una `WBI1` será 4, porque el stub `_ssboot`
lo escribe. El `stat=2` que se exige es el **guardado en la imagen** (el histórico del momento de la
captura). Hay que leerlo del volcado de `nflasha5`, no de `/proc` ni de la RAM en marcha. Lo mismo vale
para `resmode/state`: en caliente, `ssboot_setmode(4)` deja `(img,op,res,state) = (3,0,2,2)`; en la
imagen, el payload del paso 2 deja `(3,0,2,2)` con `stat=2`. La diferencia `stat 2` vs `stat 4` es la
que identifica el origen.

## 7. Comandos reproducibles

Desde la raíz del repo. Todo es lectura; no se toca la cámara.

### 7.1 SHA-256 y base

```sh
sha256sum firmware/extracted/fw321/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked_unpacked/vmlinux.bin
# 1ad249a2f231785e8d036fb8be2bbb90ca7bcbb00fd24f4a87647a92acd55053
```

### 7.2 Desensamblar las funciones

```sh
.venv/bin/python - <<'EOF'
from capstone import *
p = "firmware/extracted/fw321/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked_unpacked/vmlinux.bin"
d = open(p, "rb").read()
base = 0x40038000
md = Cs(CS_ARCH_ARM, CS_MODE_ARM)
for name, va, n in [
    ("pm_finish", 0x40051ee8, 0x5c),
    ("create_warmbootimage", 0x400522ec, 0x84),
    ("ssboot_setmode", 0x400935e4, 0x9c),
    ("rewrite_wbheader", 0x4004c120, 0x60),
    ("resume_stubs", 0x400523a0, 0x30),
]:
    print("==", name, hex(va))
    for i in md.disasm(d[va-base:va-base+n], va):
        print(f"{i.address:08x}: {i.bytes.hex():8s} {i.mnemonic:8s} {i.op_str}")
EOF
```

### 7.3 Leer el estado SSBI de una WBI

```sh
.venv/bin/python - <<'EOF'
import sys
from pathlib import Path
sys.path[:0] = ["scripts/wbi", "scripts"]
from snapram import Ram

def estado(p):
    r = Ram(Path(p))
    return tuple(r.u(a) for a in (0x400523a0, 0x4037e3b8, 0x4037e3bc, 0x4037e3c0, 0x4037e3c4))

print("Sony :", estado("firmware/extracted/fw321/firmware.tar_unpacked/0700_part_image/dev/nflasha5"))
print("4.10 :", estado("/tmp/opencode/wbi410.bin"))
EOF
```

Para generar `/tmp/opencode/wbi410.bin`:

```sh
cat analysis/camera-dumps/20261128-wbi1-sellada/part*.bin > /tmp/opencode/wbi410.bin
```

### 7.4 Verificar los 5 B de diferencia con el paso 0

```sh
cat analysis/camera-dumps/20261128-paso0-prof/part*.bin > /tmp/opencode/paso0.bin
cat analysis/camera-dumps/20261128-wbi1-sellada/part*.bin > /tmp/opencode/sellada.bin
cmp -l /tmp/opencode/paso0.bin /tmp/opencode/sellada.bin
# 1 160 127   (0x70 'p' -> 0x57 'W')
# 2 162 102   (0x72 'r' -> 0x42 'B')
# 3 157 111   (0x6f 'o' -> 0x49 'I')
# 4 146 61    (0x66 'f' -> 0x31 '1')
# 13 244 274  (0xa4 -> 0xbc)
```

`cmp -l` usa posiciones 1-based y valores en **octal**; los offsets 0-based son `0,1,2,3,12`.

### 7.5 Script existente

```sh
.venv/bin/python analysis/wbi-bis-20261128/verifica_no_inicio.py
# Debe mostrar 4.10 stat/resmode/state = 0/0/0 y Sony = 2/2/2;
# y el nflasha5 del 4.11 = invl, 0x40000 B.
```

La versión de ese script puede crecer con comprobaciones de Loader3; lo que importa aquí son los tres
valores SSBI y el bloque `invl`.

## 8. Límites y lo que no está demostrado

- **Solo estático.** No se ha ejecutado el 4.11 ni se ha observado la escalera en la cámara. Lo que
  queda demostrado es que el código, si el loader encadena las cabeceras, produce el payload
  `(2,3,0,2,2)`, y que el 4.10 no lo tiene.
- **Loader3 no se reanaliza aquí.** Que `invl` elija arranque frío y que `prof`/`WBI0`/`WBI1` se
  acepten con los modos 12/11 está en `reports/film-pb-1-cfw411-bis-20261128.md` §2 y
  `reports/evidence/g22-silent-wbi-20261127/D17.md`. Este informe solo usa esas conclusiones como
  entrada.
- **OSS vs binario.** El árbol OSS es la referencia de comportamiento; el compilador pudo inlinear
  `do_make_image` (de hecho lo hizo) y cambiar límites de función. Los bytes citados son los del
  `vmlinux.bin` real; las líneas OSS se citan para explicar la semántica, no como sustituto de los
  bytes.
- **El 4.10 es un artefacto de la sesión del 28-11.** Su procedencia (paso 0 + promoción de cabecera)
  está documentada en `reports/film-pb-1-traspaso-escalera-camara-20261128.md`; el diff de 5 B la
  confirma. No es una imagen salida de la escalera completa.
- **El `stat` vivo no es el de la imagen.** Cualquier comprobación en caliente leerá 4 tras `_ssboot`.
  La auditoría debe leer el payload del volcado, como hace `scripts/wbi/audita_wbi.py`.
- **La travesía física del 4.11** (que la cámara acepte `prof`, complete el perfilado, cree `WBI0`,
  reinicie y selle) sigue siendo el experimento pendiente. Este informe da el criterio byte a byte
  para aceptar o rechazar el resultado.

### 8.1 Trazabilidad con la evidencia previa

| Evidencia | Qué aporta | Cómo encaja aquí |
| --- | --- | --- |
| `A5.md` §2.6 | `upm.ko` con factor `0x27` para el perfilado | contexto del disparo; no se reanaliza |
| `A7.md` §2.3–2.5 | tabla de estados, ramas de `cxd90014_create_warmbootimage`, desensamblado de `pm_finish` | este informe lo confirma con bytes y añade el payload persistido |
| `B1.md` | tabla VA/offset de los stubs y del `stat` | coincide con §2 |
| `B2.md` | alcanzabilidad del optimizador en el peldaño 2 | coincide con §3/§5 |
| `B6.md` | `invl` transitorio en la imagen del peldaño 2 y vector `_ssboot_pre` | coincide con §2.6 y §4.4 |
| `B10.md` | breakpoint SWD en `0x400523c8` | §2.1 aclara que es el `str` común, no un vector |
| `C5.md`, `C6.md`, `C8.md` | `WBI1` lo escribe `pm_finish`; predicado `0x4037e3c0/4`; secuencia del sellado | coincide con §2.2/§5 |
| `D13.md` | orden de la escalera `prof → WBI0 → WBI1` | coincide con §3 |

La diferencia de este informe es el foco en el **payload de la imagen** (no solo en la cabecera o el
klog) y la separación explícita entre `stat` vivo y `stat` guardado.

## 9. Resumen de direcciones para la auditoría

`física = VA + 0x40000000` (el `stat` cae en `0x800523a0`).

```text
stat                0x400523a0   (imagen: 2 en el peldaño 2; 0 en el 4.10)
imgmode             0x4037e3b8   (3 en el peldaño 2; 1 en el 4.10)
opmode              0x4037e3bc   (0 en ambos)
resmode             0x4037e3c0   (2 en el peldaño 2; 0 en el 4.10)
state               0x4037e3c4   (2 en el peldaño 2; 0 en el 4.10)
stub _profile       0x400523a4   (stat=1)
stub _optimize      0x400523ac   (stat=2)
stub _ssboot_pre    0x400523b4   (stat=3)
stub _ssboot        0x400523bc   (stat=4)
pm_finish           0x40051ee8   (sella WBI1 si stat==3)
create_warmbootimage 0x400522ec  (elige vector/firma por stat)
ssboot_setmode      0x400935e4   (stat → img/op/res/state)
cxd_rewrite_wbheader 0x4004c120  (4 B firma + 4 B vector)
```

La huella que separa una imagen del peldaño 2 de una foto fría promovida es, por tanto, de cinco
palabras:

```text
(0x400523a0, 0x4037e3b8, 0x4037e3bc, 0x4037e3c0, 0x4037e3c4)
peldaño 2 : (2, 3, 0, 2, 2)
4.10      : (0, 1, 0, 0, 0)
inicial   : (0, 1, 0, 0, 0)
```
