# Subagente SSBI — cadena `invl` → Loader3 modo 12 → OPTSSBI → `2/2/2`

28-11-2026. **Solo estático**: bytes de Loader3, `vmlinux.bin`, `libupdaterbody.so`, `uc_crc32sum.elf`,
las dos WBI y el tar 4.11. Sin cámara, sin SWD, sin flashear. Sin commit.

Fuentes y mapas usados:

| Fichero | Mapa VA ↔ offset |
|---|---|
| `analysis/camera-dumps/updater-20261020-175427/bootloader.bin` (Loader3) | `VA = offset - 0x22800 + 0xc01f0000` |
| `firmware/extracted/fw321/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked_unpacked/vmlinux.bin` | `VA = offset + 0x40038000` |
| `firmware/extracted/fw321/updater.img_unpacked/bodylib/libupdaterbody.so` | primer `PT_LOAD`: `VA = offset` |
| `firmware/extracted/fw321/updater.img_unpacked/bin/uc_crc32sum.elf` | primer `PT_LOAD`: `VA = offset + 0x8000` |

Desensamblado con capstone 5.0.7 (Thumb-2 para Loader3, `libupdaterbody` y `uc_crc32sum`; ARM para
`vmlinux.bin`). Script reproducible: `analysis/wbi-bis-20261128/verifica_no_inicio.py` (§5).

---

## 0. Resumen

1. **Loader3 lee 44 B (0x2c)**, no más: `sub sp,#0x2c` en `0xc01f2b86`, `movs r2,#0x2c` en
   `0xc01fbf4e`/`0xc01fbf78`/`0xc01fbf8a` y copia final con el bucle de `0xc01fc1f8`. El resto del
   sector de 0x200 B se usa solo como origen.
2. **`invl` + Backup `0x510027`≠0 + PMIC=0 ⇒ modo 12.** `0xc01f281e` lee la propiedad `0x510027` del
   Backup (literal `0x00510018` + `0x0f`),
   exige byte ≠ 0, llama a `0xc01f5614` (bit 6 del byte `+0x14` del PMIC) y compara los 4 primeros bytes
   con `invl` (`0xc01f2b84`) y `prof` (`0xc01f2ba6`). Si alguna coincide, `0xc01f1e56` carga `r0=0xc` y
   salta al commit del modo (`0xc01f212c`). Con `invl`, `0xc01f0c94` comprueba `prof`: si no, **carga en frío**.
3. **El kernel escribe `2/2/2` en el peldaño OPTSSBI.** `ssboot_setmode(2)` (`vmlinux.bin@0x400935e4`,
   caso 2 de la tabla) escribe `state=2` en `[0x4037e1b0+0x214]`, `resmode=2` en `+0x210` e `imgmode=3`
   en `+0x208`. Lo llama `_cxd90014_pm_enter` (`0x40052290`) después de `WARMBOOT`, en la reanudación
   del vector `_optimize`; la captura siguiente (el `warm` del peldaño 2) escribe `WBI0` con el struct
   ya puesto a `2/2/2`.
4. **La WBI del 4.10 guarda `0/0/0` (imgmode 1)** = valores **iniciales** del struct `ssboot`
   (`main.c:42-48`), no los del peldaño 2. Es la captura `20261128-paso0-prof` (un frío normal) con solo
   **5 bytes** cambiados (`prof`→`WBI1` y vector `_profile`→`_ssboot`), no una imagen creada por la
   escalera BIS. La de Sony guarda `2/2/2` (imgmode 3). El negro no lo decide el `stat` guardado al
   reanudar (el vector `_ssboot` lo pone a 4): es la sesión de usuario fotografiada (app ya encendida,
   `Tc 100`), ya documentada en el traspaso. La diferencia de 5 bytes está verificada en
   `reports/film-pb-1-traspaso-auditoria-wbi-410-20261128.md:18`.
5. **El actualizador escribe el tamaño del miembro, no el de la partición.** `extractImageFile`
   (`libupdaterbody.so@0x12ca4`) toma `st_size` del `struct stat` embebido en `PackedFileHeader`
   (`[stat+0x2c]`) y hace `read`/`write` exactamente de esos bytes. El tar declara `0x40000` y el
   `part_image.sum` del 4.11 declara `00040000`/CRC `192f7dae`; la partición mide `0x2855780`.
   Más allá de `0x40000` no se escribe nada y Loader3 no lo lee con `invl`.

---

## 1. Loader3: instrucción a instrucción

### 1.1 Selección del modo (`0xc01f1e56`)

```
0xc01f1e56: 00 f0 e2 fc   bl   0xc01f281e        ; ¿BIS?
0xc01f1e5a: 08 b1         cbz  r0, 0xc01f1e60
0xc01f1e5c: 0c 20         movs r0, #0x0c        ; 12 = LDR_BOOT_MODE_BIS
0xc01f1e5e: 65 e1         b    0xc01f212c
```

`0xc01f212c` guarda el modo en la pila, lo registra (`bl 0xc01f159a`) y lo publica con
`bl 0xc01f51f4` (4 B). La correspondencia 12 = BIS está en `upm.ko`:
`ldr_mode2str` (símbolo `.text+0xbc34`) y las cadenas `LDR_BOOT_MODE_WARM` / `LDR_BOOT_MODE_BIS`
(`strings -t x upm.ko`: 0x13b18 y 0x13b3c). Además, la cámara ya midió `Kernel Jump[MODE#12 NR_RES#0]`
con cabecera `prof` (`analysis/camera-dumps/20261128-paso1-perfil/boottime.txt:7`).

### 1.2 Chequeo BIS (`0xc01f281e`)

```
0xc01f281e: 1a 48         ldr  r0, [pc, #0x68]   ; [0xc01f2888] = 0x00510018
0xc01f2820: 38 b5         push {r3, r4, r5, lr}
0xc01f2822: 0f 30         adds r0, #0x0f          ; 0x510027
0xc01f2824: 69 46         mov  r1, sp
0xc01f2826: 02 f0 b1 f8   bl   0xc01f498c        ; Backup_read(0x510027, &byte)
0xc01f282a: 00 28         cmp  r0, #0
0xc01f282c: 09 db         blt  0xc01f2842        ; error -> 0
0xc01f282e: 9d f8 00 00   ldrb.w r0, [sp]
0xc01f2832: 30 b1         cbz  r0, 0xc01f2842   ; Backup[0x510027] == 0 -> 0
0xc01f2834: 05 20         movs r0, #5
0xc01f2836: 32 a1         adr  r1, 0xc01f2904   ; "chk image_update\n"
0xc01f2838: 00 f0 1a ff   bl   0xc01f3670        ; log
0xc01f283c: 02 f0 ea fe   bl   0xc01f5614        ; PMIC
0xc01f2840: 08 b1         cbz  r0, 0xc01f2846
0xc01f2842: 00 20         movs r0, #0
0xc01f2844: 38 bd         pop  {r3, r4, r5, pc}
0xc01f2846: 00 f0 ae f9   bl   0xc01f2ba6        ; ¿"prof"?
0xc01f284a: 08 b1         cbz  r0, 0xc01f2850
0xc01f284c: 32 a4         adr  r4, 0xc01f2918   ; "2nd"
0xc01f284e: 00 e0         b    0xc01f2852
0xc01f2850: 13 a4         adr  r4, 0xc01f28a0   ; ""
0xc01f2852: 00 f0 97 f9   bl   0xc01f2b84        ; ¿"invl"?
0xc01f2856: 08 b1         cbz  r0, 0xc01f285c
0xc01f2858: 30 a2         adr  r2, 0xc01f291c   ; "1st"
0xc01f285a: 00 e0         b    0xc01f285e
0xc01f285c: 10 a2         adr  r2, 0xc01f28a0   ; ""
0xc01f285e: 23 46         mov  r3, r4
0xc01f2860: 06 20         movs r0, #6
0xc01f2862: 2f a1         adr  r1, 0xc01f2920   ; "BOM:-chk BIS %s%s\n"
0xc01f2864: 00 f0 04 ff   bl   0xc01f3670
0xc01f2868: 00 f0 8c f9   bl   0xc01f2b84        ; invl?
0xc01f286c: 18 b9         cbnz r0, 0xc01f2876   ; sí -> 1
0xc01f286e: 00 f0 9a f9   bl   0xc01f2ba6        ; prof?
0xc01f2872: 00 28         cmp  r0, #0
0xc01f2874: e6 d0         beq  0xc01f2844        ; no -> 0
0xc01f2876: 01 20         movs r0, #1
0xc01f2878: 38 bd         pop  {r3, r4, r5, pc}
```

Literales exactos:

| VA | bytes | valor | uso |
|---|---|---|---|
| `0xc01f2888` | `18 00 51 00` | `0x00510018` | `+0x0f = 0x510027`; propiedad del Backup |
| `0xc01f2904` | `"chk image_update\n"` | — | log nivel 5 |
| `0xc01f2918` | `"2nd\0"` | — | rama `prof` |
| `0xc01f291c` | `"1st\0"` | — | rama `invl` |
| `0xc01f2920` | `"BOM:-chk BIS %s%s\n"` | — | log de la decisión |

El primer bloque `0xc01f281e` imprime `BOM:-chk BIS 1st` (invl) o `BOM:-chk BIS 2nd` (prof). El log está
en el tramo `0xc01f2900..0xc01f2937`; los dos `%s` son r2 (primero) y r3 (segundo).

### 1.3 PMIC (`0xc01f5614`)

```
0xc01f5614: 3f 48         ldr  r0, [pc, #0xfc]   ; descriptor del PMIC
0xc01f5616: 10 b5         push {r4, lr}
0xc01f5618: 40 6b         ldr  r0, [r0, #0x34]   ; tipo (5, 4 o 7)
0xc01f561a: 05 28         cmp  r0, #5
0xc01f561c: 05 d0         beq  0xc01f562a
0xc01f561e: 04 28         cmp  r0, #4
0xc01f5620: 0a d0         beq  0xc01f5638
0xc01f5622: 07 28         cmp  r0, #7
0xc01f5624: 0e d0         beq  0xc01f5644
0xc01f5626: 00 20         movs r0, #0
0xc01f5628: 10 bd         pop  {r4, pc}
0xc01f5644: 03 f0 7f f8   bl   0xc01f8746
0xc01f5648: 00 7d         ldrb r0, [r0, #0x14]
0xc01f564a: c0 f3 80 10   ubfx r0, r0, #6, #1
0xc01f564e: 10 bd         pop  {r4, pc}
```

Con PMIC tipo 7 devuelve el bit 6 del byte `+0x14`; el chequeo BIS exige **0**. Es el único requisito
de hardware además del Backup.

### 1.4 Comparaciones `invl` / `prof`

`0xc01f2b84` (invl) y `0xc01f2ba6` (prof) son gemelas; solo cambia el literal:

```
0xc01f2b84: 00 b5         push {lr}
0xc01f2b86: 8b b0         sub  sp, #0x2c          ; buffer de 44 B
0xc01f2b88: 68 46         mov  r0, sp
0xc01f2b8a: 09 f0 c0 f9   bl   0xc01fbf0e        ; lee la cabecera
0xc01f2b8e: 28 b9         cbnz r0, 0xc01f2b9c   ; error -> 0
0xc01f2b90: 04 22         movs r2, #4
0xc01f2b92: 69 46         mov  r1, sp
0xc01f2b94: 87 a0         adr  r0, 0xc01f2db4   ; "invl"
0xc01f2b96: 19 f0 46 eb   blx  0xc020c224        ; comparación de 4 B
0xc01f2b9a: 10 b1         cbz  r0, 0xc01f2ba2
0xc01f2b9c: 00 20         movs r0, #0
0xc01f2b9e: 0b b0         add  sp, #0x2c
0xc01f2ba0: 00 bd         pop  {pc}
0xc01f2ba2: 01 20         movs r0, #1
0xc01f2ba4: fb e7         b    0xc01f2b9e
```

`0xc01f2ba6` es idéntica; su literal es `0xc01f2dbc` (`"prof"`). Cadenas contiguas en
`0xc01f2db4..0xc01f2dd0`: `invl\0\0\0\0prof\0\0\0\0WBI1\0\0\0\0WBI0\0\0\0\0`.

### 1.5 Lectura de la cabecera (`0xc01fbf0e`): 44 B exactos

```
0xc01fbf0e: 70 b5         push {r4, r5, r6, lr}
0xc01fbf10: 35 4d         ldr  r5, [pc, #0xd4]   ; [0xc01fbfe8] = 0xc00e03dc (flag de caché)
0xc01fbf12: 04 00         movs r4, r0             ; destino
0xc01fbf14: ad f5 00 7d   sub.w sp, sp, #0x200    ; sector
0xc01fbf18: 6f f4 7a 76   mvn  r6, #0x3e8
0xc01fbf1c: 27 d0         beq  0xc01fbf6e
0xc01fbf1e: 28 68         ldr  r0, [r5]
0xc01fbf20: 01 28         cmp  r0, #1
0xc01fbf22: 13 d0         beq  0xc01fbf4c        ; caché válida
...
0xc01fbf4c: 6e 49         ldr  r1, [pc, #0x1b8]  ; [0xc01fc108] = 0xc00e0ee0 (caché)
0xc01fbf4e: 2c 22         movs r2, #0x2c          ; 44 B
0xc01fbf50: 20 46         mov  r0, r4
0xc01fbf52: 00 f0 51 f9   bl   0xc01fc1f8        ; copia 44 B
0xc01fbf56: 00 20         movs r0, #0
0xc01fbf58: 0d f5 00 7d   add.w sp, sp, #0x200
0xc01fbf5c: 70 bd         pop  {r4, r5, r6, pc}
```

Camino de lectura del sector (caché vacía):

```
0xc01fbf74: 64 48         ldr  r0, [pc, #0x190]  ; 0xc00e0ee0
0xc01fbf76: 00 21         movs r1, #0
0xc01fbf78: 2c 22         movs r2, #0x2c
0xc01fbf7a: f8 f7 3e ff   bl   0xc01f4dfa        ; memset(caché, 0, 44)
0xc01fbf7e: 62 48         ldr  r0, [pc, #0x188]  ; 0xc00e0ee0
0xc01fbf80: 2c 22         movs r2, #0x2c
0xc01fbf82: 69 46         mov  r1, sp
0xc01fbf84: 10 f0 0e ea   blx  0xc020c3a4        ; copia de plataforma (helper)
0xc01fbf88: 5f 49         ldr  r1, [pc, #0x17c]  ; 0xc00e0ee0
0xc01fbf8a: 2c 22         movs r2, #0x2c
0xc01fbf8c: 20 46         mov  r0, r4
0xc01fbf8e: 00 f0 33 f9   bl   0xc01fc1f8        ; memcpy(destino, caché, 44)
0xc01fbf92: 01 20         movs r0, #1
0xc01fbf94: 28 60         str  r0, [r5]
```

`0xc01fc1f8` es un bucle `ldrb`/`strb` (verificado), y `0xc01f4dfa` un `memset` byte a byte. La lectura
previa del sector (`0xc01fbea4`, 0x200 B) solo sirve para llenar `sp`; la cabecera que se compara son
**44 B**. `0xc01fbf9a` (validación de checksum del cuerpo) **no** se llama desde `0xc01f2b84/0xc01f2ba6`.

### 1.6 `invl` en frío; `prof` reanuda (`0xc01f0c94`)

```
0xc01f0c7c: 20 68         ldr  r0, [r4]           ; modo
0xc01f0c7e: 02 28         cmp  r0, #2
0xc01f0c80: 06 d0         beq  0xc01f0c90
0xc01f0c82: 0a 28         cmp  r0, #0x0a
0xc01f0c84: 09 d0         beq  0xc01f0c9a
0xc01f0c86: 0b 28         cmp  r0, #0x0b
0xc01f0c88: 07 d0         beq  0xc01f0c9a
0xc01f0c8a: 0c 28         cmp  r0, #0x0c          ; modo 12
0xc01f0c8c: 02 d0         beq  0xc01f0c94
0xc01f0c8e: 06 e0         b    0xc01f0c9e
0xc01f0c90: 3c 46         mov  r4, r7
0xc01f0c92: 05 e0         b    0xc01f0ca0
0xc01f0c94: 01 f0 87 ff   bl   0xc01f2ba6        ; ¿"prof"?
0xc01f0c98: 08 b1         cbz  r0, 0xc01f0c9e
0xc01f0c9a: 34 46         mov  r4, r6              ; reanuda
0xc01f0c9c: 00 e0         b    0xc01f0ca0
0xc01f0c9e: 44 46         mov  r4, r8              ; frío
0xc01f0ca0: 02 20         movs r0, #2
0xc01f0ca2: 22 46         mov  r2, r4
0xc01f0ca4: d7 a1         adr  r1, 0xc01f1004      ; "LD3:Run Config(load:%X)\n"
0xc01f0ca6: 02 f0 e3 fc   bl   0xc01f3670
```

Con `invl` y modo 12 no se reanuda: se elige la dirección fría (`r8`). Con `prof`, la de reanudación
(`r6`). Por eso `invl` sirve para forzar el primer peldaño BIS aunque la partición tenga detrás una WBI
completa.

---

## 2. Kernel: quién escribe `stat=2`, `resmode=2`, `state=2`

### 2.1 Fuente OSS (Sony, GPL)

- `kernel/power/ssboot/internal.h:119-146`: enums `ssboot_resmode` (0 NORMAL, 1 PROFILE, **2 REWRITE**)
  y `ssboot_state` (0 IDLE, 1 PREPARE, **2 SNAPSHOT**, 3 WRITING, 4 RESUMED, 5 ERROR); struct
  `ssboot_core` con `imgmode`, `opmode`, `resmode`, `state`.
- `kernel/power/ssboot/main.c:685-713`: `ssboot_setmode(stat)`. Caso `SSBOOT_CREATE_OPTSSBI` (2):
  ```c
  case SSBOOT_CREATE_OPTSSBI:
      ssboot.state   = SSBOOT_STATE_SNAPSHOT;   /* 2 */
      ssboot.resmode = SSBOOT_RESMODE_REWRITE;  /* 2 */
      ssboot.imgmode = SSBOOT_IMGMODE_OPTIMIZE; /* 3 */
  ```
- `arch/arm/mach-cxd90014/pm.c:186-193`: tras `cxd90014_cpu_suspend`, si el estado es
  `PM_SUSPEND_DISK` y la memoria no sobrevive, imprime `WARMBOOT` y llama
  `ssboot_setmode(cxd90014_ssboot_stat)`.
- `arch/arm/mach-cxd90014/pm.c:384-391`: caso `CREATE_OPTSSBI` de `cxd90014_create_warmbootimage`:
  `cxd_create_warmbootimage(_ssboot_pre, 0); em_reboot(1);`.
- `arch/arm/mach-cxd90014/pm.c:271-279`: `cxd90014_pm_finish` con `stat==SSBOOT_SSBOOT_PRE` (3)
  reescribe `WBI1` + `_ssboot`, pone `stat=4` e imprime `SSBI Create Completed!`.
- `arch/arm/common/warm.c:1150-1168`: el escritor pone `fVersion="WBI0"` en el caso OPTSSBI
  (`WBI_PRE_VER`) y `"WBI1"` en el sellado.

### 2.2 Bytes en `vmlinux.bin` (VA = offset + 0x40038000)

`ssboot_setmode` @ `0x400935e4` (fichero `0x5b5e4`). Base del struct en el literal de `0x40093680`:

```
0x400935f0: 88 30 9f e5   ldr  r3, [pc, #0x88]   ; [0x40093680] = 0x4037e1b0
0x400935f4: 04 00 50 e3   cmp  r0, #4
0x400935f8: 00 f1 9f 97   ldrls pc, [pc, r0, lsl #2]
0x40093600: 14 36 09 40   .word 0x40093614        ; stat 0
0x40093604: 28 36 09 40   .word 0x40093628        ; stat 1
0x40093608: 40 36 09 40   .word 0x40093640        ; stat 2
0x4009360c: 54 36 09 40   .word 0x40093654        ; stat 3
0x40093610: 54 36 09 40   .word 0x40093654        ; stat 4
0x40093640: 02 20 a0 e3   mov  r2, #2
0x40093644: 14 22 83 e5   str  r2, [r3, #0x214]   ; state = 2
0x40093648: 10 22 83 e5   str  r2, [r3, #0x210]   ; resmode = 2
0x4009364c: 01 20 82 e2   add  r2, r2, #1         ; r2 = 3
0x40093650: 08 00 00 ea   b    0x40093678
0x40093678: 08 22 83 e5   str  r2, [r3, #0x208]   ; imgmode = 3
```

`_cxd90014_pm_enter` @ `0x40052220` (fichero `0x1a220`), llamada a setmode:

```
0x4005226c: 38 30 9f e5   ldr  r3, [pc, #0x38]   ; 0x403946bc (logbuf_noclear)
0x40052270: 0c 30 93 e5   ldr  r3, [r3, #0xc]
0x40052274: 00 00 53 e3   cmp  r3, #0
0x40052278: 00 00 00 1a   bne  0x40052280
0x4005227c: 68 3e 00 eb   bl   0x40061c24        ; clear_logbuf
0x40052280: 28 00 9f e5   ldr  r0, [pc, #0x28]   ; "WARMBOOT\n"
0x40052284: 71 d5 08 eb   bl   0x40287850        ; printk
0x40052288: 24 30 9f e5   ldr  r3, [pc, #0x24]   ; 0x400523a0
0x4005228c: 00 00 93 e5   ldr  r0, [r3]           ; stat
0x40052290: d3 04 01 eb   bl   0x400935e4        ; ssboot_setmode(stat)
```

`cxd90014_create_warmbootimage` @ `0x400522ec` (fichero `0x1a2ec`), caso 2:

```
0x40052304: 68 30 9f e5   ldr  r3, [pc, #0x68]   ; 0x400523a0
0x40052308: 00 30 93 e5   ldr  r3, [r3]           ; stat
0x4005230c: 01 00 53 e3   cmp  r3, #1
0x40052310: 07 00 00 0a   beq  0x40052334        ; PROFILE -> cabecera "prof" + _optimize
0x40052314: 02 00 00 3a   blo  0x40052324
0x40052318: 02 00 53 e3   cmp  r3, #2
0x4005231c: 0f 00 00 1a   bne  0x40052360
0x40052320: 07 00 00 ea   b    0x40052344
0x40052344: 04 10 a0 e1   mov  r1, r4
0x40052348: 34 00 9f e5   ldr  r0, [pc, #0x34]   ; 0x400523b4 = _ssboot_pre
0x4005234c: ac e6 ff eb   bl   0x4004be04        ; cxd_create_warmbootimage
0x40052350: 01 00 a0 e3   mov  r0, #1
0x40052354: dc ff ff eb   bl   0x400522cc        ; em_reboot(1)
```

`cxd90014_pm_finish` @ `0x40051ee8` (fichero `0x19ee8`), sellado:

```
0x40051f14: 00 30 94 e5   ldr  r3, [r4]           ; stat
0x40051f18: 03 00 53 e3   cmp  r3, #3
0x40051f1c: 06 00 00 1a   bne  0x40051f3c
0x40051f20: 24 00 9f e5   ldr  r0, [pc, #0x24]   ; "WBI1"
0x40051f24: 24 10 9f e5   ldr  r1, [pc, #0x24]   ; 0x400523bc = _ssboot
0x40051f28: 7c e8 ff eb   bl   0x4004c120        ; cxd_rewrite_wbheader
0x40051f2c: 20 00 9f e5   ldr  r0, [pc, #0x20]   ; "SSBI Create Completed!\n"
0x40051f30: 04 30 a0 e3   mov  r3, #4
0x40051f34: 00 30 84 e5   str  r3, [r4]           ; stat = 4
0x40051f38: 44 d6 08 eb   bl   0x40287850        ; printk
```

Vectores de la escalera (`0x400523a4..0x400523cc`): `mov r1,#1/2/3/4 ; b 0x400523c4`;
`0x400523c4: 2c 00 4f e2` (`sub r0,pc,#0x2c` → `0x400523a0`), `0x400523c8: 00 10 80 e5`
(`str r1,[r0]`). Es la única palabra que fija el peldaño.

Predicado `ssboot_is_rewriting` @ `0x40092cac` (fichero `0x5acac`):

```
0x40092c58: 14 30 9f e5   ldr  r3, [pc, #0x14]   ; 0x4037e1b0
0x40092c5c: 14 02 93 e5   ldr  r0, [r3, #0x214]   ; state
0x40092c60: 02 00 50 e3   cmp  r0, #2
0x40092c64: 04 00 50 13   cmpne r0, #4
0x40092c68: 00 00 a0 13   movne r0, #0
0x40092c6c: 01 00 a0 03   moveq r0, #1
...
0x40092cc8: 10 02 93 e5   ldr  r0, [r3, #0x210]   ; resmode
0x40092ccc: 02 20 40 e2   sub  r2, r0, #2
0x40092cd0: 00 00 72 e2   rsbs r0, r2, #0
0x40092cd4: 02 00 a0 e0   adc  r0, r0, r2          ; 1 si resmode == 2
```

### 2.3 Por qué Sony guarda `2/2/2` y el 4.10 `0/0/0`

El struct `ssboot` vive en `0x4037e1b0` (el literal de `setmode`; los getters usan `+0x208/+0x210/+0x214`).
Valores leídos de las dos WBI:

| WBI | stat `0x400523a0` | imgmode `+0x208` | opmode `+0x20c` | resmode `+0x210` | state `+0x214` |
|---|---|---|---|---|---|
| Sony 3.21 (`WBI1`) | **2** | **3** | 0 | **2** | **2** |
| 4.10 cámara (`WBI1`) | **0** | **1** | 0 | **0** | **0** |

`2/3/2/2` es exactamente lo que escribe `ssboot_setmode(2)`. `0/1/0/0` es exactamente el **inicializador**
de `ssboot` (`main.c:42-48`: `imgmode=MIN(1)`, `opmode=NORMAL(0)`, `resmode=NORMAL(0)`, `state=IDLE(0)`)
más el literal `stat=0` de `0x400523a0`. La diferencia es el **momento de la captura**:

- **Sony (peldaño 2):** el vector `_optimize` deja `stat=2` al reanudar; `_cxd90014_pm_enter` ejecuta
  `ssboot_setmode(2)` en esa reanudación (después de que `cpu_suspend` retorne) y deja el struct a
  `2/2/2`. La captura siguiente (el `warm` del peldaño 2) escribe `WBI0` + `_ssboot_pre` con ese
  payload. Al reanudar, `pm_finish` sella `WBI1` y deja `stat=4`. La imagen **guardada** conserva
  `2/2/2`.
- **4.10 (captura `prof` del paso 0):** `stat=0`; el primer y único `suspend` crea la imagen **antes** de
  que `_cxd90014_pm_enter` ejecute `ssboot_setmode(0)`. La foto guarda el struct inicial `0/1/0/0`. El
  empaquetador la pasó de `prof` a `WBI1` cambiando **solo 5 bytes** (`[0,1,2,3]` y `[12]`): firma
  `prof`→`WBI1` y vector `0x800523a4`→`0x800523bc` (`reports/film-pb-1-traspaso-auditoria-wbi-410-20261128.md:18`).
  La memoria sigue siendo la de un frío normal, no la del peldaño 2.

Consecuencia para el arranque: al reanudar una `WBI1`, el vector `_ssboot` escribe `stat=4` antes de
`pm_finish`; el `stat` **guardado** (0 o 2) no decide nada en ese arranque. El `0/0/0` es la **firma**
de que la imagen no se fabricó con la escalera BIS. El negro del 4.10 viene de la sesión de usuario
fotografiada (app ya encendida, `ModelManager` termina en `Tc 100`), como está documentado en
`reports/film-pb-1-traspaso-wbi-bis-20261128.md` §0.2. La WBI de Sony, en cambio, es una sesión BIS sin
`POWER_ON` (sin `INPUTSERVICE`, `OFF_BY_BIS` sin tecla).

---

## 3. Actualizador: `nflasha5` corto de 0x40000 B

### 3.1 `PartitionImageKeyTag::Extract` — `libupdaterbody.so@0x10cc0` (288 B)

Símbolo dinámico: `_ZN7Updater20PartitionImageKeyTag7ExtractEPNS_15BodyInformationEPNS_20PackedFirmwareBufferERKNS_28NewFirmwareFileInformation_tE`,
`st_value=0x10cc1` (Thumb), `st_size=0x120`. Primer `PT_LOAD` con `p_vaddr=0`: VA = offset.

```
0x10cc0: 2d e9 f0 41   push.w {r4, r5, r6, r7, r8, lr}
0x10cc4: 92 b0         sub    sp, #0x48
0x10cd2: 29 b1         cbz    r1, 0x10ce0
0x10cd4: 22 b1         cbz    r2, 0x10ce0
0x10cd6: 08 46         mov    r0, r1
0x10cd8: fc f7 dc eb   blx    0xd494             ; BodyInformation::GetXmlConfigHandler
0x10cdc: 00 28         cmp    r0, #0
0x10cde: 69 d1         bne    0x10db4
...
0x10db4: 20 68         ldr    r0, [r4]
0x10db6: fd f7 fc e8   blx    0xdfb0             ; StringHandler::GetSize
0x10dba: 09 28         cmp    r0, #9
0x10dbc: af d8         bhi    0x10d1e
...
0x10d26: 20 68         ldr    r0, [r4]            ; nombre del miembro
0x10d28: fc f7 7e ef   blx    0xdc28             ; GetCharString
0x10d2c: 06 46         mov    r6, r0
0x10d2e: 20 68         ldr    r0, [r4]
0x10d30: fd f7 3e e9   blx    0xdfb0             ; strlen
0x10d34: a0 f1 0a 02   sub.w  r2, r0, #0x0a      ; longitud - 10
0x10d38: 06 f1 0a 01   add.w  r1, r6, #0x0a      ; nombre + 10
0x10d3c: 07 f1 30 00   add.w  r0, r7, #0x30
0x10d40: fd f7 16 e8   blx    0xdd70             ; StringHandler::SetString
```

Recorta los **10 primeros caracteres**. El prefijo es `part_image` (literal en `0x166ce`), de modo que
`part_image/dev/nflasha5` → `/dev/nflasha5`. El nombre del tar es `0700_part_image/dev/nflasha5`;
`PackedFileHeader::removeIndex` (`0xed8c`) salta los 5 primeros caracteres (`adds r4,r2,#5` en `0xedc4`,
bytes `54 1d 20 46`) y deja `part_image/dev/nflasha5`; después el KeyTag quita los 10 de `part_image`.
Después construye un `NewFirmwareFileInformation_t`
(ctor `0xde9c`, firma `(StringHandler, StringHandler, StringHandler, struct stat const&, char)`) y un
`NewFirmwareImageFile` (`0x10c50`), y llama a `BaseNewFirmwareFile::Extract` (`0x10d80` → PLT
`0x212e8`). El `char` de tipo sale del `typeflag` del tar (`+0x14` del objeto).

### 3.2 `NewFirmwareImageFile::extractFile` — `0x12bfc` (168 B)

```
0x12bfc: 2d e9 f0 41   push.w {r4, r5, r6, r7, r8, lr}
0x12c08: 06 7d         ldrb   r6, [r0, #0x14]     ; typeflag
0x12c0e: 35 2e         cmp    r6, #0x35           ; '5' = directorio
0x12c10: 38 d0         beq    0x12c84
0x12c14: 3e b1         cbz    r6, 0x12c26
0x12c16: 30 2e         cmp    r6, #0x30           ; '0' = fichero normal
0x12c18: 18 d1         bne    0x12c4c
0x12c26: a8 68         ldr    r0, [r5, #8]        ; nombre
0x12c28: fa f7 fe ef   blx    0xdc28
0x12c38: 14 f8 01 3c   ldrb   r3, [r4, #-1]
0x12c3c: 2f 2b         cmp    r3, #0x2f           ; termina en '/'
0x12c3e: 21 d0         beq    0x12c84
0x12c40: 2b 68         ldr    r3, [r5]
0x12c44: 41 46         mov    r1, r8
0x12c46: db 69         ldr    r3, [r3, #0x1c]     ; vtable+0x1c = extractImageFile
0x12c48: 98 47         blx    r3
```

Para `nflasha5` el `typeflag` es `'0'`; entra por `extractImageFile`.

### 3.3 `NewFirmwareImageFile::extractImageFile` — `0x12ca4` (348 B)

```
0x12ca4: 2d e9 f0 43   push.w {r4, r5, r6, r7, r8, sb, lr}
0x12cb0: 80 68         ldr    r0, [r0, #8]        ; StringHandler del destino
0x12cb2: fa f7 ba ef   blx    0xdc28             ; GetCharString -> "/dev/nflasha5"
0x12cbc: 38 46         mov    r0, r7
0x12cbe: fa f7 6c ec   blx    0xd598             ; FileHandler::ctor
0x12cc2: 38 46         mov    r0, r7
0x12cc4: 41 46         mov    r1, r8
0x12cc6: 01 22         movs   r2, #1
0x12cc8: fb f7 be e8   blx    0xde48             ; FileHandler::Open(path, 1)
0x12d00: 2b 69         ldr    r3, [r5, #0x10]     ; struct stat* (info+0xc)
0x12d02: de 6a         ldr    r6, [r3, #0x2c]     ; st_size
0x12d04: 00 23         movs   r3, #0
0x12d06: fb 60         str    r3, [r7, #0xc]
0x12d08: 26 ea e6 76   bic.w  r6, r6, r6, asr #31  ; max(st_size, 0)
0x12d0c: 34 e0         b      0x12d78
0x12d0e: 48 46         mov    r0, sb
0x12d10: 07 f1 0c 01   add.w  r1, r7, #0xc
0x12d14: 32 46         mov    r2, r6
0x12d16: fa f7 2e ef   blx    0xdb74             ; ReadDataWithoutCopy(&p, n)
0x12d1a: 05 46         mov    r5, r0
0x12d1c: 00 28         cmp    r0, #0
0x12d1e: 4d d0         beq    0x12dbc
0x12d20: 00 23         movs   r3, #0
0x12d22: 38 46         mov    r0, r7
0x12d24: bb 60         str    r3, [r7, #8]
0x12d26: 2a 46         mov    r2, r5
0x12d28: f9 68         ldr    r1, [r7, #0xc]
0x12d2a: 07 f1 08 03   add.w  r3, r7, #8
0x12d2e: fb f7 4c e9   blx    0xdfc8             ; FileHandler::WriteAll(p, n, &w)
0x12d6c: 48 46         mov    r0, sb
0x12d6e: 29 46         mov    r1, r5
0x12d70: fa f7 86 ed   blx    0xd880             ; PackedFirmwareBuffer::SkipBlock(n)
0x12d74: f8 b1         cbz    r0, 0x12db6
0x12d76: 76 1b         subs   r6, r6, r5
0x12d78: 00 2e         cmp    r6, #0
0x12d7a: c8 d1         bne    0x12d0e
```

El bucle termina cuando `r6` (st_size) llega a 0. **No hay ninguna referencia al tamaño de la partición**
(`0x2855780`) ni un `lseek` al final ni un relleno. `st_size` viene del `struct stat` embebido en
`PackedFileHeader` en `+0x28` (`GetFileStatus` devuelve `this+0x28`; `st_size` está en `+0x2c`, es decir,
`this+0x54`). `PackedFileHeader::Parse` (`0xf1b4`) copia los 0x200 B del tar a `+0x80`, lee el campo
`size` octal del offset 124 (`+0xfc`) y lo convierte con `CreateValueFromOctalString<long>` en `+0x54`:

```
0xf258: 04 f1 54 00   add.w r0, r4, #0x54
0xf25c: 04 f1 fc 01   add.w r1, r4, #0xfc
0xf260: 0c 22         movs  r2, #0x0c
0xf262: fe f7 4c eb   blx   0xd8fc             ; CreateValueFromOctalString<long>
```

Cabecera real del tar del 4.11 (`miembro.offset` = 165 427 200; campo `size` en `+124`):

```
00001000000\0   = 0o1000000 = 262144 = 0x40000
mode 0000644, uid/gid 0, typeflag '0'
```

### 3.4 `uc_crc32sum.elf`: CRC-32 y el flag `-s`

Símbolo `main`/funciones sin tabla de símbolos; los tramos pedidos:

- `0x8a6c` (fichero `0xa6c`): actualización CRC-32 byte a byte:
  `r0 = tabla[(r0 ^ byte) & 0xff] ^ (r0 >> 8)`. Tabla en `0x9408` (fichero `0x1408`), con
  `tabla[1] = 0x77073096` (polinomio estándar).
- `0x8a94` (fichero `0xa94`): CRC de fichero por bloques:
  ```
  0x8aa0: ff f7 66 ee   blx   0x8770           ; open(ruta, O_RDONLY)
  0x8ab2: b4 f5 00 3f   cmp.w r4, #0x20000     ; 128 KiB por bloque
  0x8ac4: ff f7 a6 ee   blx   0x8814           ; read(fd, buf, chunk)
  0x8ae4: ff f7 c2 ff   bl    0x8a6c           ; crc32_update
  0x8aee: f6 43         mvns  r6, r6             ; xor 0xffffffff
  0x8af2: ca f8 00 60   str.w r6, [sl]           ; *out = crc
  ```
- `0x8b0c` (fichero `0xb0c`): comprobador de una línea del `.sum`. `0x913c` es `lstat(ruta, &st)`
  (`st_mode` en `[r7+0x810]`, `st_size` en `[r7+0x82c]`). `r6` es el modo: con `r6==1`
  (`-s`) hace `r3=r2` y no compara tamaño; si no, compara `st_size` con el tamaño de la lista
  (`[r5+8]`) y falla con `size mismatch`. Después compara el CRC de la lista (`[r5+4]`) con el calculado
  (`[r7+0x85c]`) y falla con `crc mismatch`. También valida el tipo (`st_mode & 0xf000`: 0xa000 symlink,
  0x4000 directorio, …) y los permisos. Las cadenas están en `.rodata`:
  `"[CRC32SUM] uc_crc32sum [-s] -c file"` (VA `0x9154`), `"[CRC32SUM] -s : not check size mode"`
  (VA `0x9198`) y `"size mismatch (stat size = %ld, list size = %ld)"`.
  El `getopt` es `"v s c:"`; `-s` desactiva la comprobación de tamaño y deja solo la de CRC.

### 3.5 `part_image.sum` del 4.11 y reconstrucción

Formato de línea: `tipo,crc32,tamaño,modo,uid,gid,user,group,-1,-1,ruta,`.

```
0,192f7dae,00040000,000001a4,00000000,000003e8,root,root,-1,-1,dev/nflasha5,
0,9c1009ff,050b2000,000001a4,00000000,000003e8,root,root,-1,-1,dev/nflasha15,
```

Reconstruido con `zlib.crc32` (idéntico al bucle de `0x8a6c`):

| Miembro | Tamaño real | CRC-32 | Línea del sum |
|---|---|---|---|
| `dev/nflasha5` (4.11) | `0x40000` | `0x192f7dae` | `00040000` / `192f7dae` ✓ |
| `dev/nflasha15` (4.11) | `0x50b2000` (84 615 168) | `0x9c1009ff` | `050b2000` / `9c1009ff` ✓ |
| `dev/nflasha5` (Sony 3.21) | `0x2855780` (42 293 120) | `0x9cb10112` | `02855780` / `9cb10112` ✓ |

La línea de Sony demuestra que el campo 3 es el tamaño real del miembro (42 MB), no una constante; la
del 4.11 declara 0x40000 porque el miembro empaquetado mide 0x40000. `uc_crc32sum -s -c` acepta ambos
porque el CRC se calcula sobre los bytes realmente presentes.

### 3.6 Los 0x40000 B son suficientes; qué queda más allá

- Loader3 solo lee **44 B** del primer sector (0x2c; §1.5). El miembro del 4.11 contiene la cabecera
  completa de 44 B: `bloque[4:44] == wbi410[4:44]` (verificado) y `bloque[:4] == "invl"`. El sector
  que lee `0xc01fbea4` es de 0x200 B; el miembro de 0x40000 B tiene 0x3FE00 B de sobra.
- El actualizador abre `/dev/nflasha5` y escribe exactamente `st_size` = 0x40000 B desde el offset 0.
  En el bucle no hay `ftruncate` ni relleno; en un dispositivo de bloques/mtd el resto de la partición
  conserva lo que hubiera. En la cámara del 4.10 eso son las secciones de la WBI1 anterior: el miembro
  del 4.10 mide `0x21A4BA0` (35 277 728 B = `0x40000 + 0x215AC00 + 1277*32`) y coincide con los primeros
  bytes del volcado `20261128-wbi1-sellada` (**VERIFICADO** en
  `reports/film-pb-1-traspaso-auditoria-wbi-410-20261128.md:15-17`). Tras escribir 0x40000, los bytes
  `0x40000..0x21A4BA0` siguen siendo las secciones antiguas (**INFERENCIA**: no hay volcado posterior a
  la instalación del 4.11); el resto de la partición (hasta `0x2855780`) queda como esté.
- Ese resto **no interviene** en la selección BIS: con `invl`, `0xc01f0c94` no reanuda y no se lee
  ninguna sección del cuerpo. La escalera reescribe después la imagen (`WBI0` → `WBI1`) con el escritor
  del kernel, que sustituye las páginas que necesita.
- `0xc01fbf9a` (validación de checksum del cuerpo) no se llama desde las comparaciones de cabecera;
  solo `0xc01fbf0e` (lectura de 44 B) interviene en la decisión.

---

## 4. Tabla final de estados

| Artefacto | Cabecera | stat | imgmode | resmode | state | Qué significa |
|---|---|---|---|---|---|---|
| Sony 3.21 `nflasha5` | `WBI1` | 2 | 3 | 2 | 2 | imagen creada por el peldaño OPTSSBI; sellada a `WBI1` por `pm_finish` |
| 4.10 cámara `nflasha5` | `WBI1` | 0 | 1 | 0 | 0 | captura `paso0-prof` (frío normal) re-firmada con 5 B; no pasó por el peldaño 2 |
| 4.11 `0700_part_image/dev/nflasha5` | `invl` | — | — | — | — | fuerza BIS 1st (modo 12, frío); solo 44 B usados |
| Kernel tras `ssboot_setmode(2)` | — | 2 | 3 | 2 | 2 | valores escritos por el caso 2 de `0x400935e4` |

---

## 5. Verificación reproducible

Script ampliado: `analysis/wbi-bis-20261128/verifica_no_inicio.py`. Añade a los asserts originales:

- Loader3: `sub sp,#0x2c`, `movs r2,#0x2c`, literales `invl`/`prof`, `adr` a `0xc01f2db4/0xc01f2dbc`,
  Backup `0x510018+0xf=0x510027`, PMIC `ubfx #6`, modo 12 (`0xc01f1e56`) y ruta fría (`0xc01f0c94`).
- Kernel: tabla de `ssboot_setmode` (caso 2), base `0x4037e1b0`, `_optimize`, llamada de `pm_enter`,
  caso 2 de `create_warmbootimage` y sellado de `pm_finish`.
- WBI: `4.10 == (0,1,0,0,0,WBI1)` y `Sony == (2,3,0,2,2,WBI1)`; además, el 4.10 es el paso 0 con
  exactamente 5 bytes distintos (`[0,1,2,3,0xc]`: `prof`→`WBI1` y vector `0xa4`→`0xbc`).
- 4.11: `invl`, `0x40000`, cola de cabecera igual al 4.10, campo octal del tar `00001000000\0`,
  `sums.verify` de `nflasha5`/`nflasha15` y CRC de Sony.
- Actualizador: bytes de `0x10cc0` (recorte de 10), `removeIndex` (`0xed8c`, salto de `0700_`),
  `0x12bfc`, `0x12ca4` (`[hdr+0x2c]`), bucle read/write, y CRC por bloques de `uc_crc32sum` + cadena `-s`.

Ejecución (28-11-2026, PC, sin cámara):

```
$ python3 analysis/wbi-bis-20261128/verifica_no_inicio.py
WBI                         firma  stat imgmode resmode state
4.10 cámara (sellada)       b'WBI1'  0   1       0       0
Sony 3.21 (fábrica)         b'WBI1'  2   3       2       2

4.10 = paso 0 + 5 B: 'prof'→'WBI1' (0x0-0x3) y vector 0xa4→0xbc (0xc); payload idéntico.

Loader3 (VA = offset - 0x22800 + 0xc01f0000):
  0xc01f2b84/0xc01f2ba6  sub sp,#0x2c; bl 0xc01fbf0e; comparación de 4 B con 'invl'/'prof'
  0xc01fbf4e/0xc01fbf78  movs r2,#0x2c; memcpy de 44 B (sector de 0x200 B)
  0xc01f281e             Backup 0x510027 != 0 y PMIC(bit 6)=0 -> BIS
  0xc01f1e56             bl 0xc01f281e; si 1 -> movs r0,#12 (LDR_BOOT_MODE_BIS)

Kernel (vmlinux.bin, VA = offset + 0x40038000):
  0x400935e4 ssboot_setmode: caso 2 -> [0x4037e1b0+0x214]=2 [..+0x210]=2 [..+0x208]=3
  0x40052290 _cxd90014_pm_enter -> bl ssboot_setmode(stat) tras 'WARMBOOT'
  0x40052344 CREATE_OPTSSBI -> cxd_create_warmbootimage(_ssboot_pre); em_reboot(1)
  0x40051f20 pm_finish stat==3 -> cabecera 'WBI1' + _ssboot; stat=4

4.11 (firmware.tar):
  nflasha5: 0x40000 B, cabecera b'invl', CRC-32 192f7dae
  sum:      0,192f7dae,00040000,000001a4,00000000,000003e8,root,root,-1,-1,dev/nflasha5,
  Sony:     0x2855780 B (partición), CRC-32 9cb10112

Actualizador (libupdaterbody.so VA = offset; uc_crc32sum.elf VA = offset + 0x8000):
  0x10cc0 PartitionImageKeyTag::Extract: recorta 'part_image' y construye el fichero
  0x12ca4 extractImageFile: [hdr+0x2c]=st_size=0x40000; bucle read/write de 0x40000 B
  0x8a94  uc_crc32sum: CRC-32 por bloques de 0x20000 B; '-s' omite el tamaño

Más allá de 0x40000: el actualizador escribe solo st_size=0x40000 B desde el offset 0;
el resto de nflasha5 conserva la WBI anterior. Con 'invl' Loader3 no reanuda (0xc01f0c94 → frío).
```

Todos los `assert` pasan. El script no abre la cámara ni escribe en `firmware/`.

---

## 6. Límites

- **No probado en cámara:** que el 4.11 real recorra `BIS 1st → OFF_BY_BIS → prof → WBI0 → WBI1`.
  La cadena está verificada en bytes y con el OSS; falta la ejecución.
- **Inferencia:** el contenido de `nflasha5` más allá de `0x40000` tras instalar el 4.11 es la WBI1 del
  4.10 (no hay volcado posterior). No afecta a la selección BIS con `invl`.
- **No verificado:** el bit físico concreto del PMIC (tipo 7, byte `+0x14`, bit 6) y por qué la cámara
  encendida con el interruptor lo deja a 0. El código y el valor medido (0) sí están verificados.
- **`ldr_mode2str`:** el símbolo y las cadenas `LDR_BOOT_MODE_WARM/BIS` están en `upm.ko`; la tabla de
  strings concreta no se reconstruyó porque las reubicaciones del `.ko` no se resolvieron aquí. El
  valor 12 sale del código de Loader3 y del log medido `Kernel Jump[MODE#12]`.
