# Subagente 4.11 — reauditoría independiente del CFW BIS

28-11-2026. Trabajo **100 % estático**: lectura del DAT, del tar, de los ELF y de los binarios del
actualizador. Sin cámara, sin SWD, sin flashear y sin ejecutar firmware (el arranque QEMU se omitió con
`--sin-arranque`). Sin commit. El paquete original no se ha modificado; la reconstrucción y los
desensamblados viven en `/tmp/opencode/` (`verify_ext2.py`, `disasm_411.py`, `disasm_updater.py`,
`diff_sony_411.py`).

## 0. Veredicto

1. El DAT 4.11 es **reproducible byte a byte**: una construcción nueva con `--bis` da el mismo SHA-256
   `e71115c5…` y el mismo `firmware.tar` que el candidato.
2. El 4.11 cambia **solo tres miembros** (`nflasha5`, `nflasha15`, `part_image.sum`). `nflasha5` lleva
   `invl` en los primeros 4 B, 40 B copiados de la cabecera del WBI 4.10 y ceros hasta `0x40000`;
   `nflasha15` solo difiere del 4.10 en cuatro bytes del ext2 (`0xd79744: 01 20 70 47 → 06 4b 80 b5`),
   que en `im.elf` son el offset `0x1f44` / VA `0x9f44`.
   Las cinco líneas `dev/*` de `part_image.sum` verifican, incluida `nflasha5` con CRC `192f7dae`.
3. El actualizador acepta estáticamente el miembro corto: `PartitionImageKeyTag::Extract` recorta el
   prefijo `part_image`, construye un `NewFirmwareImageFile` y `extractImageFile` escribe exactamente el
   tamaño declarado (`0x40000`), sin compararlo con el tamaño de la partición. `uc_crc32sum` relee esa
   misma longitud en bloques de hasta `0x20000` B y compara el CRC.
4. Las auditorías no encuentran **ningún FALLO nuevo** respecto al 4.10. `audita_cfw` pasa de 5 a 4
   `NO_VERIFICADO` porque el acoplamiento WBI ahora es una cabecera BIS explícita; no hay ningún check
   que pase de OK a FALLO. `audita_wbi` directo sobre el DAT 4.11 se detiene en un guard esperado
   (no hay WBI1 que auditar); con `--volcado` de la WBI 4.10 da exactamente el mismo resultado que el
   4.10, sin páginas de solo lectura nuevas.
5. `viewUnified2.so` conserva el `EventFilter` de `@M001`, el
   `AttachModelPrepareAndTreeComp("@M0DC", 2)`, el layout `0x7bbe3eef`, el slot `+0xF0` y la
   acción 4; `im.elf` es byte a byte el de Sony y conserva la rama `warm` de `0x9fca`/`0xa012`.
6. No hay fallo real que parchear. Las únicas salidas `FALLO` son el guard de `audita_wbi` y los dos
   defectos ya conocidos de la WBI 4.10: estado de fábrica/modo 12 y sesión fotografiada con
   `POWER_ON` antes de `OFF_BY_BIS`.

## 1. Reproducibilidad del DAT

```sh
rm -rf /tmp/opencode/reaudita-411
.venv/bin/python scripts/gui/build_package_wbi_propio.py --bis \
  build/wbi_propio/candidato-sellada-410/firmware.tar \
  /tmp/opencode/reaudita-411 4.11
```

Salida:

```text
OK /tmp/opencode/reaudita-411/package-4.11/firmware_packed.dat \
  e71115c5ba3a5ac3e0681ce2773d8c10e30c53e6d603f3594179d885022d2e98 \
  wbi 262144 memclr True reemplazados \
  ['0700_part_image/dev/nflasha15', '0700_part_image/dev/nflasha5', '0701_part_image_sum/part_image.sum']
real 0m40,458s
```

| Fichero | SHA-256 |
| --- | --- |
| `firmware_packed.dat` candidato | `e71115c5ba3a5ac3e0681ce2773d8c10e30c53e6d603f3594179d885022d2e98` |
| `firmware_packed.dat` reconstruido | `e71115c5ba3a5ac3e0681ce2773d8c10e30c53e6d603f3594179d885022d2e98` |
| `firmware_packed.dat` 4.10 (referencia) | `3d5d697643e256cefda179d57ef1a072af659da81a0d689d224e8ee5a3b5d9e2` |
| `firmware_packed.fdat` candidato | `56b935ebc0602576d919cce7ab78df81eee20e7c0632ff9d4c6ca8ac6a3d81d8` |
| `firmware_packed.fdat` reconstruido | `56b935ebc0602576d919cce7ab78df81eee20e7c0632ff9d4c6ca8ac6a3d81d8` |
| `firmware.tar` candidato | `36e33363c9ca220f2fdb33941c9296250ac35cafd8b5ac412e80e68cdc6b6539` |
| `firmware.tar` reconstruido | `36e33363c9ca220f2fdb33941c9296250ac35cafd8b5ac412e80e68cdc6b6539` |
| `firmware.tar` base 4.10 | `0e1b35e3f87517fe422744e77a95a70260a8f1a1dca2e0e3b4ec4ce059d25cc5` |

```sh
cmp /tmp/opencode/reaudita-411/package-4.11/firmware_packed.dat \
    build/wbi_propio/candidato-bis-411/package-4.11/firmware_packed.dat   # DAT idéntico
cmp /tmp/opencode/reaudita-411/firmware.tar \
    build/wbi_propio/candidato-bis-411/firmware.tar                       # tar idéntico
diff -r /tmp/opencode/reaudita-411/package-4.11 \
    build/wbi_propio/candidato-bis-411/package-4.11                       # paquete idéntico
```

También se desembaló el DAT con el empaquetador del repo y el `firmware.tar` extraído tiene el mismo
SHA-256 `36e33363…`; no hay diferencia entre el tar del DAT y el tar del directorio del candidato.

## 2. Contenido: solo tres miembros

El tar 4.11 tiene **105 miembros**, en el mismo orden y con los mismos `typeflag` que el 4.10. Solo
difieren los datos de:

```text
0700_part_image/dev/nflasha15
0700_part_image/dev/nflasha5
0701_part_image_sum/part_image.sum
```

De las 105 cabeceras tar, 104 son byte a byte iguales; la única cabecera distinta es la de `nflasha5`,
porque cambia el campo de tamaño (`0x021a4ba0` → `0x00040000`) y su checksum. Los otros 102 miembros
—menú, `av-cam.bin`, Darwin, `kemco.txt` con `memclr`, etc.— son idénticos al 4.10.

### 2.1 `nflasha5`

| Propiedad | Valor |
| --- | --- |
| Tamaño | `0x40000` = 262 144 B |
| Cabecera | `696e766c` (`invl`) + 40 B copiados del WBI 4.10 (`fd040000…0f0f0f0f`) |
| Resto | ceros desde el offset 44 (`not any(datos[44:])` es `True`) |
| CRC-32 | `192f7dae` |
| Línea en `part_image.sum` | `0,192f7dae,00040000,…,dev/nflasha5,` |

La igualdad exacta comprobada es:

```python
bloque == (b"invl" + wbi410[4:44]).ljust(0x40000, b"\0")
```

Cabecera 4.10:

```text
57424931 fd040000 09000000 bc230580
24020620 00020000 00ac1502 00000000
00000000 0f0f0f0f 00f0ad09
```

Cabecera 4.11:

```text
696e766c fd040000 09000000 bc230580
24020620 00020000 00ac1502 00000000
00000000 0f0f0f0f 00f0ad09
```

### 2.2 `nflasha15` y `im.elf`

El miembro TPZL mide `84 615 168 B` (`0x050b2000`) y descomprime a un ext2 de `155 516 928 B`.
Comparado con el ext2 del 4.10, hay **exactamente cuatro bytes distintos**:

```text
offsets: 0xd79744, 0xd79745, 0xd79746, 0xd79747
4.10: 01 20 70 47
4.11: 06 4b 80 b5
```

La correspondencia con `im.elf` se comprobó con `debugfs`, no solo por aritmética:

```text
block size = 1024
bmap /bin/im.elf 7 = 13797
13797 * 1024 + 0x344 = 0xd79744
```

`/bin/im.elf` tiene 23 108 B. El segmento `PT_LOAD` que lo contiene tiene `p_offset=0`,
`p_vaddr=0x8000`; por tanto el offset de fichero `0x1f44` es la VA `0x8000 + 0x1f44 = 0x9f44`.

| Imagen | SHA-256 de `im.elf` | Bytes en `0x1f44` |
| --- | --- | --- |
| Sony 3.21 / 4.11 | `f0f181426af4add55a8510c5441ff86c3121678fd1f7e0467152070e870d803a` | `06 4b 80 b5` |
| 4.10 | `522f2f2ef64b895cb8d01c05ca9fd7562a7dc1485f278b18373903831013be7d` | `01 20 70 47` |

El `im.elf` extraído del 4.11 es **byte a byte igual al de Sony**; el del 4.10 difería solo en esos
cuatro bytes.

### 2.3 `part_image.sum`

Tiene 455 B y 6 líneas. Solo cambian las líneas de `nflasha5` y `nflasha15`; las otras cuatro son
idénticas al 4.10. Las cinco líneas `dev/*` verifican con `scripts/e25_27/sums.py`:

```text
dev/nflasha7   verify True  crc b969856d  size 0x32ba4f
dev/nflasha5   verify True  crc 192f7dae  size 0x40000
dev/nflasha15  verify True  crc 9c1009ff  size 0x50b2000
dev/nflasha16  verify True  crc c77af80c  size 0x38477ef
dev/nflasha3   verify True  crc 377ac2c4  size 0xaf5000
```

## 3. Actualizador: por qué acepta el miembro corto

El `updater.img` del DAT es el oficial (`b6d5175245c8fb26879c5376f0e6e0d9ff13064f805d591954ff2a48a8c2566c`).
Dentro:

| Fichero | SHA-256 |
| --- | --- |
| `bodylib/libupdaterbody.so` | `8d1dc242decea362c65c6dcaf320046df93f06e2fc97c547b7b250b2cc3057d6` |
| `bin/uc_crc32sum.elf` | `8e368185be4a074034a3f86a7ff06123ba0936e5cb70fea963009f6f8628f4da` |

`libupdaterbody.so` es un ELF `DYN` con `LOAD 0: offset 0 / vaddr 0`, así que VA = offset. Los símbolos
dinámicos resuelven las direcciones del informe:

```text
0x10cc0  PartitionImageKeyTag::Extract(BodyInformation*, PackedFirmwareBuffer*,
                                        const NewFirmwareFileInformation_t&)
0x12bfc  NewFirmwareImageFile::extractFile(PackedFirmwareBuffer*)
0x12ca4  NewFirmwareImageFile::extractImageFile(PackedFirmwareBuffer*)
```

### 3.1 `PartitionImageKeyTag::Extract` (`0x10cc0`)

Desensamblado Thumb-2 relevante:

```text
10d26: 6820        ldr   r0, [r4]                 ; StringHandler del nombre empaquetado
10d28: f7fc ef7e   blx   0xdc28                  ; GetCharString()
10d2c: 4606        mov   r6, r0
10d2e: 6820        ldr   r0, [r4]
10d30: f7fd e93e   blx   0xdfb0                  ; GetSize()
10d34: f1a0 020a   sub.w r2, r0, #0xa           ; tamaño - 10
10d38: f106 010a   add.w r1, r6, #0xa           ; puntero + 10
10d3c: f107 0030   add.w r0, r7, #0x30
10d40: f7fd e816   blx   0xdd70                  ; SetString(ptr+10, size-10)
10d5a: f7fd e8a0   blx   0xde9c                  ; NewFirmwareFileInformation_t(...)
10d70: f7fd e98c   blx   0xe08c                  ; NewFirmwareImageFile::NewFirmwareImageFile(...)
10d80: f7fc eb2e   blx   0xd3e0                  ; BaseNewFirmwareFile::Extract(...)
```

El prefijo recortado son 10 B: `part_image`. El nombre `part_image/dev/nflasha5` queda como
`/dev/nflasha5` (la línea de `part_image.sum` lo escribe relativo, `dev/nflasha5`, y
`uc_crc32sum` se ejecuta desde `/`). La llamada final es `BaseNewFirmwareFile::Extract` (símbolo del
`.plt`), que despacha al método virtual del objeto.

### 3.2 `NewFirmwareImageFile::extractFile` (`0x12bfc`) → `extractImageFile` (`0x12ca4`)

`extractFile` lee el tipo de fichero en `[r0+0x14]`:

- tipos `0`, `0x30` y `0x37` → ruta normal, y en `0x12c40`–`0x12c48` llama
  `ldr r3,[r5]` / `ldr r3,[r3,#0x1c]` / `blx r3`. Como el `vptr` apunta a `vtable+8`, `+0x1c`
  es `vtable+0x24`, que es `NewFirmwareImageFile::extractImageFile` (`0x12ca4`).
- tipos `0x35` y `0x44` → `movs r0,#1` y retorno (se saltan).

El miembro `0700_part_image/dev/nflasha5` del tar 4.11 tiene `typeflag` `0x30` (`'0'`), que es
exactamente uno de los tipos que llegan a `extractImageFile`; no cae en la rama de los tipos
`0x35`/`0x44` que se saltan.

`extractImageFile` abre el dispositivo y escribe el tamaño declarado:

```text
12cb0: 8068        ldr   r0, [r0, #8]            ; StringHandler de la ruta
12cb2: faf7 baef   blx   0xdc28                  ; GetCharString()
12cbe: faf7 6cec   blx   0xd598                  ; FileHandler::FileHandler()
12cc8: fbf7 bee8   blx   0xde48                  ; FileHandler::Open(path, 1)
12d00: 2b69        ldr   r3, [r5, #0x10]         ; información del miembro
12d02: de6a        ldr   r6, [r3, #0x2c]         ; tamaño declarado (st_size)
12d08: 26ea e676   bic.w r6, r6, r6, asr #31    ; max(0, tamaño)
12d0e: 4846        mov   r0, sb
12d10: 07f1 0c01   add.w r1, r7, #0xc
12d14: 3246        mov   r2, r6
12d16: faf7 2eef   blx   0xdb74                  ; PackedFirmwareBuffer::ReadDataWithoutCopy
12d1a: 0546        mov   r5, r0                  ; bytes leídos
12d20: ...                               ; FileHandler::WriteAll(buffer, r5)
12d6c: 4846        mov   r0, sb
12d6e: 2946        mov   r1, r5
12d70: faf7 86ed   blx   0xd880                  ; PackedFirmwareBuffer::SkipBlock(r5)
12d76: 761b        subs  r6, r6, r5              ; quedan = quedan - escritos
12d78: 002e        cmp   r6, #0
12d7a: c8d1        bne   0x12d0e
```

No hay ninguna comparación de `r6` con el tamaño de la partición. El bucle termina cuando se han
consumido exactamente los bytes declarados por el miembro del tar. Para `nflasha5` eso son `0x40000`
bytes; el resto de la partición no se toca.

### 3.3 `uc_crc32sum.elf` (`0x8b0c` / `0x8a94`)

`uc_crc32sum.elf` es `EXEC` con `LOAD 0: offset 0 / vaddr 0x8000`; las direcciones de esta sección
son VA (`VA = offset + 0x8000`).

`0x8a94` es la relectura exacta:

```text
8a94: push.w {r4,r5,r6,r7,r8,sb,sl,lr}
8aa0: blx    0x8770                  ; open(ruta, O_RDONLY)
8ab2: cmp.w  r4, #0x20000
8ab6: ite    lo
8ab8: movlo  sb, r4
8aba: movhs.w sb, #0x20000            ; chunk = min(restante, 0x20000)
8ac4: blx    0x8814                  ; read(fd, buffer, chunk)
8ac8: cmp    r0, sb
8acc: beq    0x8ada                  ; si read != chunk -> error
8ada: bl     0x8a6c                  ; crc32_update
8ae0: rsb    r4, r8, r4              ; restante -= leídos
8aea: cmp    r4, #0
8aec: bne    0x8ab2                  ; hasta agotar la longitud
```

`0x8b0c` es el verificador de una línea del manifiesto:

```text
8b14: add.w  r4, r1, #0x60           ; ruta
8b1e: mov    r0, r4
8b20: add.w  r1, r7, #0x800
8b24: bl     0x913c                  ; lstat(ruta, &st)
8b3c: ldr    r2, [r5, #8]            ; tamaño declarado
8b3e: ite    ne
8b40: ldrne.w r3, [r7, #0x82c]       ; tamaño real de lstat
8b44: moveq  r3, r2
8b46: cmp    r3, r2
8b48: beq    0x8b5c                  ; si coincide, sigue; si no, error "size mismatch"
8b5c: ...
8b68: mov    r1, r3
8b6a: bl     0x8a94                  ; CRC sobre exactamente r3 bytes
8b7e: ldr    r2, [r5, #4]            ; CRC esperado
8b80: ldr.w  r3, [r7, #0x85c]        ; CRC calculado
8b84: cmp    r2, r3
8b86: beq    0x8bfe                  ; si coincide, sigue; si no, error "crc mismatch"
```

El detalle que hace aceptable el miembro corto es el modo `-s`:

- `config.xml` asocia `part_image_sum/part_image.sum` con `us_crc32sum.sh part_image image`
  (líneas 16–18 del `config.xml` del updater).
- `us_crc32sum.sh` en modo `image` ejecuta `uc_crc32sum.elf -s -c`
  (`EXEC_CRC32="uc_crc32sum.elf -s -c"`, líneas 44–48).
- El parser de opciones (`0x8950`) pone `DAT_000121b4 = 1` para `-s`; la cadena del binario lo
  documenta como `[CRC32SUM] -s : not check size mode`.
- Ese valor llega como primer argumento a `0x8b0c`. Con `param_1 == 1`, la función toma
  `local_4c = [línea+8]` (tamaño declarado) y la comparación `local_4c != iVar2` es trivial; el CRC
  se calcula sobre ese tamaño. Sin `-s`, `local_4c` sería el `st_size` real de `lstat` y compararía
  el tamaño del dispositivo de bloque con `0x40000`, con fallo probable.

Por eso la ruta oficial `image` acepta el miembro de `0x40000` B: no comprueba el tamaño del
dispositivo, usa el tamaño de la lista y relee exactamente esa longitud. Conclusión estática: el
actualizador escribe `0x40000` B y valida su CRC sin exigir el tamaño de la partición; la aceptación
física en la cámara sigue siendo **NO VERIFICADA**.

## 4. Auditorías completas

### 4.1 `audita_cfw.py` — 4.11 frente a 4.10

```sh
.venv/bin/python scripts/gui/harness/audita_cfw.py \
  build/wbi_propio/candidato-bis-411/package-4.11/firmware_packed.dat \
  --completo --sin-arranque --salida /tmp/opencode/audita411-out
```

Resultado 4.11: **AVISO**, 37 `ok`, 0 `FALLO`, 4 `NO_VERIFICADO`, 22,3 s.
Resultado 4.10: **AVISO**, 36 `ok`, 0 `FALLO`, 5 `NO_VERIFICADO`, 23,2 s.

| Check | 4.10 | 4.11 | Nota |
| --- | --- | --- | --- |
| `contenedor.bloques_suma` | OK | OK | 201679 → 167350 bloques; sin sumas malas |
| `contenedor.cabecera_crc` | OK | OK | `d9055779` → `2fee5392`; ambos cuadran |
| `contenedor.dend_crc` | OK | OK | `a91d1487` → `35bb6777`; ambos cuadran |
| `contenedor.descifrado_vs_fdat` | OK | OK | 205711872 → 170696192 B; coincide con el `.fdat` |
| `contenedor.fdat_multiplo_1024` | OK | OK | 206519296 → 171366400 B |
| `contenedor.tar_dentro_fdat` | OK | OK | `tar@143872+205568000` → `+170552320` |
| `contenedor.version_valida` | OK | OK | 4.10 → 4.11 |
| `contenedor.wbi_acoplamiento` | NO_VERIF | OK | 4.10: TOC movido; 4.11: cabecera BIS sin instantánea |
| `usr.cambios_declarados` | AVISO | AVISO | 29 → 28 cambiados, todos sin declarar |
| `estructura.elf` | OK | OK | 29 → 28 ficheros; 0 problemas |
| `estructura.parches` | AVISO | AVISO | 29 → 28 con bytes sin declarar; desaparece `bin/im.elf` |
| `estructura.uxc` | OK | OK | 25 UXC verificados; 0 errores |
| `estructura.uxc_formato` | NO_VERIF | NO_VERIF | 196 UXC no soportados por el parser |
| `estructura.recursos` | NO_VERIF | NO_VERIF | el CFW no declara recursos |
| `estructura.nvram` | NO_VERIF | NO_VERIF | el CFW no declara ids de Backup/NVRAM |
| `arranque.omitido` | NO_VERIF | NO_VERIF | `--sin-arranque` |
| resto de checks de contenedor y `/usr` | OK | OK | sin cambios de estado |

No hay ningún check que pase de `OK` a `FALLO`. El único cambio material es
`contenedor.wbi_acoplamiento`: el 4.11 ya no lleva una WBI de Sony desacoplada del `/usr`, sino una
cabecera BIS explícita; el auditor la acepta y desaparece el `NO_VERIFICADO`. Los dos avisos
(`usr.cambios_declarados` y `estructura.parches`) son heredados del 4.10: pasan de 29 a 28 ficheros
de `/usr` sin declarar al dejar de contar `bin/im.elf` como cambiado. El 4.11 no añade ningún aviso
nuevo.

Estados completos de los 41 checks (misma ejecución, `--sin-arranque`):

| Check | 4.10 | 4.11 |
| --- | --- | --- |
| `arranque.omitido` | NO_VERIF | NO_VERIF |
| `contenedor.bloques_longitud` | OK | OK |
| `contenedor.bloques_padding` | OK | OK |
| `contenedor.bloques_suma` | OK | OK |
| `contenedor.bloques_ultimo` | OK | OK |
| `contenedor.cabecera_crc` | OK | OK |
| `contenedor.datv_prov` | OK | OK |
| `contenedor.dend_crc` | OK | OK |
| `contenedor.descifrado_vs_fdat` | OK | OK |
| `contenedor.fdat_magica` | OK | OK |
| `contenedor.fdat_multiplo_1024` | OK | OK |
| `contenedor.filesystems` | OK | OK |
| `contenedor.magia_dat` | OK | OK |
| `contenedor.modelo_a6000` | OK | OK |
| `contenedor.modo_luw` | OK | OK |
| `contenedor.nflasha15_bloque_0_igual_sony` | OK | OK |
| `contenedor.nflasha15_cabe_en_particion` | OK | OK |
| `contenedor.nflasha15_ldec` | OK | OK |
| `contenedor.nflasha15_mismo_numero_bloques` | OK | OK |
| `contenedor.nflasha15_presente` | OK | OK |
| `contenedor.nflasha15_tpzl` | OK | OK |
| `contenedor.no_accesorio` | OK | OK |
| `contenedor.orden_chunks` | OK | OK |
| `contenedor.region` | OK | OK |
| `contenedor.sin_cola` | OK | OK |
| `contenedor.tar_dentro_fdat` | OK | OK |
| `contenedor.tar_sumas` | OK | OK |
| `contenedor.tar_valido` | OK | OK |
| `contenedor.updater_oficial` | OK | OK |
| `contenedor.version_valida` | OK | OK |
| `contenedor.wbi_acoplamiento` | NO_VERIF | OK |
| `estructura.elf` | OK | OK |
| `estructura.nvram` | NO_VERIF | NO_VERIF |
| `estructura.parches` | AVISO | AVISO |
| `estructura.recursos` | NO_VERIF | NO_VERIF |
| `estructura.uxc` | OK | OK |
| `estructura.uxc_formato` | NO_VERIF | NO_VERIF |
| `usr.base_sony` | OK | OK |
| `usr.cambios_declarados` | AVISO | AVISO |
| `usr.declaraciones_coherentes` | OK | OK |
| `usr.ficheros_quitados` | OK | OK |

### 4.2 `audita_wbi.py`

```sh
.venv/bin/python scripts/wbi/audita_wbi.py \
  build/wbi_propio/candidato-bis-411/package-4.11/firmware_packed.dat
```

Salida (exit 1):

```text
FALLO la cabecera invl inicia BIS, para auditar la captura usa --volcado con una WBI1 sellada
```

No es un fallo del paquete: el 4.11 **no contiene una WBI1**, solo la cabecera BIS de `0x40000` B. El
guard impide interpretar esos bytes como una instantánea. El 4.10 directo tampoco sale 0; audita su
WBI1 y termina con los dos defectos conocidos:

```text
DAT 4.10: WBI1 1277 secciones, vector 0x800523bc (stat 4), fábrica=False;
kernel 763/849 páginas iguales, 2 distintas; módulos {'igual': 37};
402 tareas, 16 procesos, 283 ficheros mapeados;
páginas de solo lectura 1877 iguales / 0 distintas; escribibles modificadas 511
FALLO estado de fábrica (upm/memclr/wbimem) no cumple
FALLO sesión fotografiada: off_by_bis_s=38.125601, inicio_app_visible=True,
      encendidos_antes_de_bis_s=[19.400869, 19.418224, 19.418653, 19.418995],
      paginas_ausentes=0, estado_sd=3
```

Para comparar de verdad, se pasó la WBI 4.10 (`/tmp/opencode/wbi410.bin`, SHA-256
`491de85cd227f37fdcd213d461d69960d5f6d6407aa46fb691f3a744ded7493b`) contra el paquete 4.11:

```sh
.venv/bin/python scripts/wbi/audita_wbi.py \
  build/wbi_propio/candidato-bis-411/package-4.11/firmware_packed.dat \
  --volcado /tmp/opencode/wbi410.bin
```

El resultado es **idéntico** al del 4.10: mismos 1277 secciones, mismo vector, `763/849` páginas de
kernel iguales, 2 distintas, 37 módulos iguales, `1877` páginas de solo lectura iguales y **0
distintas**, y los mismos dos `FALLO` de estado de fábrica y sesión fotografiada. El cambio de cuatro
bytes en `im.elf` no introduce ninguna página de solo lectura distinta ni ningún módulo distinto.

### 4.3 `check_order.py`

```sh
.venv/bin/python scripts/audit/check_order.py
# ORDEN: todo cumple  (exit 0)
```

### 4.4 `verifica_411.py` y `verifica_no_inicio.py`

```sh
.venv/bin/python analysis/wbi-bis-20261128/verifica_411.py
# exit 0
```

Salida (resumen):

```text
Miembros distintos: 0700_part_image/dev/nflasha15, 0700_part_image/dev/nflasha5,
  0701_part_image_sum/part_image.sum. Ext2: solo cuatro bytes desde 0xd79744.
nflasha5: 0x40000 bytes, CRC-32 192f7dae.
Modo 12: upm publica AppBootBis=2 y SendEventInitData omite el reenvío inicial de teclas.
ViewSnapShotBoot: layout 0x7bbe3eef, EventFilter @M001(1,1) y
  AttachModelPrepareAndTreeComp(@M0DC,2); ProductAction → slot +0xF0.
ViewSnapShotBoot: @M001 req 2, params 0x105/0x106/0x107 = 0x21/3/1
  → ActionReqPowerOff → UPM 0x920141/0x27/0x1c/0x20. Ruta igual a Sony.
b'invl', Backup=1, PMIC=0: BIS 1st, frío
b'prof', Backup=1, PMIC=0: BIS 2nd, reanuda
b'WBI1', Backup=1, PMIC=0: sigue selección normal
b'\x00\x00\x00\x00', Backup=1, PMIC=0: sigue selección normal
b'invl', Backup=0, PMIC=0: sigue selección normal
b'invl', Backup=1, PMIC=1: sigue selección normal
Backup 0x510027 = 1 en Sony y 31 volcados históricos.
```

```sh
.venv/bin/python analysis/wbi-bis-20261128/verifica_no_inicio.py
# exit 0
```

Salida:

```text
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

Ambos terminan con código 0. No hay ningún `assert` fallido.

## 5. Enganche `ViewSnapShotBoot` y rama `warm`

### 5.1 `viewUnified2.so` del 4.11

El fichero completo **no** es idéntico al de Sony: mide `7 226 968 B` frente a `4 953 524 B` y tiene
54 bytes distintos en el prefijo común. Es una build distinta; lo que importa es que las regiones del
enganche son byte a byte iguales a Sony:

| Región | Bytes 4.11 | Igual a Sony |
| --- | --- | --- |
| `0x16b894 + 0x40` (inicializador) | `0e4b0022…7df794b9ef3ebe7b` | sí |
| `0x16bc64 + 0x30` (despachador) | `b0b50446…fff791bfbde8` | sí |
| `0x198444 + 0x0c` (`ProductAction`) | `036880b500afd3f8f0309847` | sí |
| `0x38fb3f` (`@M001`) | `404d30303100` | sí |
| `0x395a44` (`@M0DC`) | `404d30444300` | sí |

Bytes e instrucciones clave:

```text
16b8a8: 7af7 9aeb   blx   0xe5fe0        ; setLayoutManagementInformation
16b8cc: ef3e be7b                  ; 0x7bbe3eef, id de layout resuelto por GOT
16b8b8: 7df7 42e9   blx   0xe8b40        ; EventFilter::attachEventId("@M001", 1, 1)
16b8c8: 7df7 94b9   b.w   0xe8bf4        ; ViewBase::AttachModelPrepareAndTreeComp("@M0DC", 2)

198444: 0368        ldr   r3, [r0]        ; vptr
198446: 80b5        push  {r7,lr}
198448: 00af        add   r7, sp, #0
19844a: d3f8 f030   ldr.w r3, [r3, #0xf0] ; slot virtual +0xF0
19844e: 9847        blx   r3
```

El destino `0xe8bf4` es un stub Thumb `bx pc; nop` que salta al PLT ARM `0xe8bf8`; la relocación
`0x49c104` resuelve `ViewBase::AttachModelPrepareAndTreeComp(const char*, int)`. No es
`attachEventId`: `@M001` usa `EventFilter::attachEventId` y `@M0DC` usa
`AttachModelPrepareAndTreeComp`. Ambos enganches se conservan.

Acción 4 del despachador:

```text
16bc64: b0b5        push  {r4,r5,r7,lr}
16bc66: 0446        mov   r4, r0
16bc68: 00af        add   r7, sp, #0
16bc6a: 0729        cmp   r1, #7
16bc6c: 23d8        bhi   0x16bcb6
16bc6e: dfe8 01f0   tbb   [pc, r1]
16bc72: 1d 04 08 16 0c 10 14 1b   ; índice 4 -> 0x0c -> 0x16bc8a
16bc8a: bde8 b040   pop.w {r4,r5,r7,lr}
16bc8e: fff7 91bf   b.w   0x16bbb4
```

En `0x16bbb4` se preparan los parámetros y se llama a `requestModelExecute`:

```text
16bbce: 2121        movs  r1, #0x21        ; 0x105 = 0x21
16bbdc: 0321        movs  r1, #3           ; 0x106 = 3
16bbea: 0121        movs  r1, #1           ; 0x107 = 1
16bc2c: 0222        movs  r2, #2
16bc36: 7ff7 e9bc   b.w   0xeb60c          ; requestModelExecute("@M001", 2, params)
```

La cadena hasta UPM (`0x920141/0x27/0x1c/0x20`) la verifica `verifica_411.py` en `libObj.so`; no se
repite aquí.

### 5.2 `im.elf`

El `im.elf` del 4.11 es idéntico al de Sony (`f0f18142…`), no solo en los cuatro bytes restaurados.
La rama `warm` (`0x9fca` → `0xa012`) está en el mismo sitio:

```text
9fca: 022d        cmp   r5, #2
9fcc: 02d1        bne   0x9fd4
9fce: 00f0 81fd   bl    0xaad4
9fd2: 1ee0        b     0xa012            ; rama warm
...
a012: 2046        mov   r0, r4
a014: 1249        ldr   r1, [pc, #0x48]
a016: 0422        movs  r2, #4
a018: 0fe0        b     0xa03a
```

El parche del 4.10 en `0x9f44` era `01 20 70 47` (`movs r0,#1; bx lr`), un retorno forzado. El 4.11
tiene `06 4b 80 b5`, la comprobación original de Sony; el `0x9f44` restaurado permite que `0x9ff2`
decida de verdad y no fuerza la rama. La comparación byte a byte del fichero completo confirma que no
queda ningún otro cambio en `im.elf`.

## 6. Discrepancias con `reports/film-pb-1-cfw411-bis-20261128.md`

No hay contradicción material. Precisiones que conviene dejar escritas:

1. El informe dice «El ELF extraído coincide entero con Sony»; es correcto para `im.elf`, pero **no**
   para `viewUnified2.so` ni `libObj.so`. `viewUnified2.so` es una build distinta (7 226 968 B frente
   a 4 953 524 B; 54 B distintos en el prefijo común) y `libObj.so` tiene 33 B distintos repartidos
   en `0x686de6..0x686e0d`. Las regiones que el informe dice verificar —enganche, despachador,
   `ProductAction` y cadenas— son byte a byte iguales a Sony; la tabla de `ActionReqPowerOff` y su
   traducción a UPM pasan las aserciones de `verifica_411.py`.
2. El informe dice «Dos construcciones dieron el mismo DAT». Se confirma con una tercera construcción
   independiente; no hay discrepancia.
3. El informe propone `audita_wbi.py ... --volcado` después de capturar una WBI1. Es la única forma
   correcta: la invocación directa sobre el DAT 4.11 se detiene en el guard de `invl`. No es un fallo
   del paquete.
4. La tabla del informe dice `nflasha5` «cabecera invl de 44 B y relleno a cero». Se confirma: los
   primeros 44 B son `invl` + 40 B del WBI 4.10 y desde el offset 44 todo es cero.
5. El informe dice que la extracción `0x12bfc → 0x12ca4` escribe los bloques declarados sin exigir el
   tamaño de la partición. Se confirma instrucción a instrucción; el tamaño sale de `[info+0x2c]` y
   el bucle resta los bytes escritos hasta cero.
6. El informe describe `@M001` y `@M0DC` como dos registros «con valor 1 en el filtro de eventos».
   La primera parte es correcta: `0x16b8b8` llama `EventFilter::attachEventId("@M001", 1, 1)`. Pero
   `@M0DC` no pasa por `attachEventId`: `0x16b8c8` salta al stub `0xe8bf4` y la relocación `0x49c104`
   resuelve `ViewBase::AttachModelPrepareAndTreeComp("@M0DC", 2)`; el argumento es 2, no 1. El
   enganche se conserva; cambia la descripción del mecanismo, no el comportamiento observado. Es la
   única discrepancia de redacción que he encontrado.

## 7. Límites

- El árbol de trabajo tiene cambios locales en `verifica_411.py`, `verifica_no_inicio.py` y los
  informes; no los he modificado. Las ejecuciones de este informe usan la versión actual del árbol.
- No se ha arrancado QEMU ni se ha ejecutado firmware: la etapa 4 de `audita_cfw` queda
  `NO_VERIFICADO`.
- La aceptación del miembro corto por el actualizador de la cámara es **estática**. Que la cámara
  escriba, valide y arranque con `invl` sigue pendiente de prueba física.
- `audita_wbi` no puede auditar la cabecera BIS; la auditoría de una WBI1 real requiere capturarla
  después de la escalera y usar `--volcado`.
- El enganche de `viewUnified2` y la rama `warm` están verificados en bytes; qué evento dispara la
  acción 4 durante el BIS 1st y el comportamiento del menú solo se confirman en cámara.
- La restauración de `im.elf` elimina el retorno forzado del 4.10; la rama `warm` y la comprobación
  original están verificadas en bytes, pero el apagado normal y la reapertura solo se confirman en
  cámara.

## 8. Conclusión

El 4.11 es reproducible, cambia solo lo declarado, conserva las sumas y el camino del actualizador
para el miembro corto, y no introduce regresiones en las comprobaciones estáticas: `audita_cfw` no
tiene ningún FALLO nuevo, `audita_wbi` con la WBI 4.10 da el mismo resultado que el 4.10, y
`check_order` cumple. El `EventFilter` de `@M001`, el
`AttachModelPrepareAndTreeComp("@M0DC", 2)`, el layout `0x7bbe3eef`, el slot `+0xF0`, la acción 4
y la rama `warm` de `im.elf` están intactos. No hay fallo real que corregir; lo que falta es la
verificación física.
