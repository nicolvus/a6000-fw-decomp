# Tema 7 — Loader3 y Loader2: sustituto fiel al real

Estado: **parcial (cerrado en estático y en el sustituto; falta la comprobación de integración en QEMU,
que el orquestador aplazó por RAM)**. Sin cámara, sin SWD, sin flasheo. Solo lectura del PC.

Etiquetas: **MEDIDO** (leído en una captura del repo o ejecutado), **VERIFICADO EN BYTES** (offset/fichero),
**INFERENCIA** (se deduce del código, se dice de dónde), **HIPÓTESIS** (a probar y cómo).

## 0. Qué se ha tocado

| Fichero | Qué |
|---|---|
| `scripts/emu/maquina/17-loader3-fiel.patch` (**nuevo**) | sustituye el `exit(1)` mudo por el código LED real y escribe en el anillo de boottime las líneas `L:` que escribe el Loader3, más Backup `0x510020` (NR_RES). Aplica **después** de `01-loader3-escalera-wbi.patch`. |
| `tests/test_emu_wbi_07_loader3.py` (**nuevo**) | 10 pruebas verdes + 1 de integración saltada (necesita NAND y binario). |
| `scripts/emu/maquina/01-loader3-escalera-wbi.patch` | **sin cambios** (lo poseo, pero todo lo nuevo va en `17-`; así `montar.sh` sigue siendo idempotente y no hay que resucitar su marca `.aplicado-`). |

No se ha tocado `scripts/emu/completa.py` ni `montar.sh`: `montar.sh` recorre `scripts/emu/maquina/*.patch`
en orden alfabético y aplica el 17 solo. No hace falta diff para el orquestador.

## 1. Cómo se ha obtenido (REA/RE offline)

- Loader2/Loader3 **no están en el árbol REA** (REA indexa `av-cam.bin`); la ingeniería inversa de
  `bootloader.bin` se hace con las herramientas del propio repo, como E26-R13/R24/R25:
  `analysis/e26-recovery/r13_loader3.py` (`disasm`, `listing`, `cstr`, base `0xc01f0000` = fichero `0x22800`).
- Fuente: `analysis/camera-dumps/updater-20261020-175427/bootloader.bin` (491 520 B, Loader2 en
  `0x600–0x7200`, Loader3 en `0x22800–0x38000` = INFO 5, 43 páginas) y `…/backup.bin`.
- Capturas: `analysis/camera-dumps/20261128-411-bis/bt-encendio.bin`, `bt-caliente1.txt`, `bt-video.txt`,
  `20261128-paso1-captura/c1-bt-0.bin`, `20261129-413-escalera/*/bt.txt`, `20261109-swd-360/klog.txt`,
  `20261020-*` (servicio) y `nand-20261105-total/dev_nflasha.bin` (log de un arranque `MODE#2 NR_RES#3`).

## 2. Lo que el Loader3 real escribe (dirección, valor, cuándo)

| Dirección | Valor | Cuándo / condición | Prueba |
|---|---|---|---|
| `0x834C0000` (anillo boottime; base = Backup `0xFA000B`, largo = `0xFA0040`) | cabecera 24 B `{WCUN, 0x18, cursor, fin, 0x40, nº}` y por cada línea un registro de `0x48` B `{u64 t, char txt[0x40]}` | al arrancar (`c01f2934`) y antes de cada línea `L:` (`c01fc2b8`) | **VERIFICADO EN BYTES**: `c01fc2b8` (`strd r0,r1,[r4]` tiempo; `memcpy(+8, txt, 0x40)`), `c01fc314` (`r6=0x40`, `r5=0x18`, `strd r3(=0x4E554357),r5,[r4]`, `fin = 0x18 + 0x48*((len-0x18)/0x48)`); **MEDIDO**: `bt-encendio.bin` header `5743554e 18000000 48a80000 f8ff0100 40000000 55020000` y registros en `0x18, 0x60, 0xa8…` |
| Backup `0x51000F` (1 B) | modo de arranque | en la decisión de modo (`0xc01f1944` es el literal) | **VERIFICADO EN BYTES** (literal) + **MEDIDO**: `upm` lee el modo de ahí (informe horneado §2.4/2.5) |
| Backup `0x510020` (4 B) = `0x51001F+1` | `NR_RES`: **+1 si modo 2 o 10**, `0` en cualquier otro modo | en `c01f04b6` (Kernel Jump), *antes* de la línea `L: Kernel Jump` | **VERIFICADO EN BYTES** (`c01f04c4 ldr r6,=0x51001f; adds r6,#1`, `c01f04e0…c01f04e6 bl c01f4aa0` con `r0=0x51`, `c01f0516 adds r0,#1`) + **MEDIDO**: `Kernel Jump[MODE#2 NR_RES#3]` y Backup `0x510020`=`03 00 00 00` |
| `0xC00E0000` (4 B) | `resume_vector` de la cabecera | tras validar cabecera + suma (`c01f2c06`), en la ruta de carga | **VERIFICADO EN BYTES**: `c01f2c20 cbnz r4; c01f2c22 ldr r0,[sp,#0xc]; str r0,[r5]` con `r5`=`0xC00E0000` (`c01f0768`) |
| `0xC00E0014` | `1` = log de arranque habilitado | en `c01f2934` (Init boottime); `0` mientras se inicializa | **VERIFICADO EN BYTES**: `c01f2940 str r0,[r4]` (r4=`0xC00E0014`), `c01f2972 movs r0,#1; str r0,[r4]` |
| `0xC00E0400` / `0xC00E0404` | puntero al anillo / tamaño de registro `0x40` | `c01fc31e` | **VERIFICADO EN BYTES** (`strd r4,r6,[r0]`) |
| DDR, direcciones de la tabla de secciones | secciones descomprimidas (LZPT `0xF0`/`0x0F`) | `LD3:Load Image` (modos 10/11; 12 sólo si la cabecera es `prof`) | **INFERENCIA** de `c01f0b32`–`c01f0be2` + informe horneado §2.4; ya lo hacía el sustituto |
| `0xF2910048` ← `1`, espera, `0xF2910044` ← `1` | pulso de LED (polaridad activo-bajo) | en el bucle de error `c01f3b74` → `c01f6d18`, y en su gemela de Loader2 `c0030c7c` | **VERIFICADO EN BYTES** (E26-R13 §2) |

Área `0xC00E….` adicional que el real **lee** (y el sustituto no necesita): `0xC00E0004` = modo (`c01f2156`),
`0xC00E002C` byte de RST (`c01f355e`), `0xC00E0054` = puntero a la tupla `{DDR, ERR_lo, ERR_hi}`
(`c01f4ae4/c01f4afa/c01f4b02`).

## 3. Los siete registros `L:` (MEDIDO en capturas; productor en bytes)

Orden real y productor (direcciones de la cadena de formato en Loader3):

| # | Línea | Cadena | Condición |
|---|---|---|---|
| 1 | `L: BOOT (VER 01.90)` | `0xc01f0e78` (`"L: BOOT (VER %s.%s)"`, con `"01"` en `0xc01f0e74` y `"90"` en `0xc01f0e70` (los dos `adr` de `c01f0ac8`–`c01f0ad8`)) | siempre, tras Init boottime |
| 2 | `L: log escape` | `0xc01f0ed0` | si `(r_req≠0 \|\| crash≠0)` **y** la cabecera de la imagen no es exactamente `WBI0` (`c01f2be6`: `c01fbf0e` + `memcmp(…,"WBI0",4)`) → **VERIFICADO EN BYTES**; MEDIDO en 19 capturas (todas con `RMEM#0`) |
| 3 | `L: load image` | `0xc01f0ef0` | modos 10/11 (`c01f0b32`); **nunca** en modo 12 (`prof` usa `LD3:Load Image 2nd`, sin línea `L:`) |
| 4 | `L: normal load config` | `0xc01f0fec` | siempre, al final de la config (`c01f0c76`) |
| 5 | `L: check POWER[KEY_E#%X KEY_L#%X RMEM#%X HIC#%x R_REQ#%x H/C#%x]` | **`0xc020e1b8`** (literal `ldr r2,[pc,#0x288]` en `c01f0608`) → **fuera del prefijo adquirido (INFO 6)**; los argumentos sí están: `c01f0590`–`c01f0604` | modos ≠ 3 |
| 6 | `L: check POWER[IC#%x VER.B#%02d.%02d C#%02d.%02d]` | `0xc01f0898` | sólo si `c01f5314()==7` (IC 7) |
| 7 | `L: check BACKUP[FILE#%d RST#%d ERR#%u-%u] DATE[%d] DDR[%d]` | `0xc01f08cc` | siempre |
| 8 | `L: Kernel Jump[MODE#%d NR_RES#%u]` | `0xc01f07fc` | modos ≠ 3, tras escribir `0x510020` |

Valores medidos y de dónde salen (todo **MEDIDO**, productor **VERIFICADO EN BYTES**):

| Campo | Fuente en el código | Valores en cámara |
|---|---|---|
| `KEY_E`, `KEY_L` | `c01f54f0(&E,&L,&D,0,r4)` en `c01f05b4` (`LD3:<< KEY E:.. >>`) | frío `0/201`; tras `OFF_BY_BIS` `0/21`; palanca en caliente `1/1`; servicio `801/811/a01/a09` |
| `RMEM` | `c01f5650(&v)` en `c01f05e0`; si falla, 0 | `0`, `7`, `8`, `27` (factor de apagado, en hex) |
| `HIC` | `c01f531a()` | `0` en las 31 capturas |
| `R_REQ` | `c01f5614()` | `0` frío/palanca, `1` tras `OFF_BY_BIS` o reset pedido |
| `H/C` | `c01f5f18()` | `0` frío/WBI, `1` caliente |
| `IC#`/`VER.B`/`C` | `c01f5314()`+`r4` (bytes del PMIC) | `IC#7 VER.B#00.46 C#00.78` en las 31 |
| `FILE#` | `c01f1650()` (prop `0xfa007f`) | `1` (siempre que hay un `Backup.bin`); `3` en los logs de servicio del 20-10 |
| `RST#` | `c01f355e()` = byte `0xC00E002C` | `0` |
| `ERR#a-b` | `c01f4afa()`/`c01f4b02()` = `[[0xC00E0054]+4/+8]` | `0-0` |
| `DATE#` | `c01f2192()` (props `0x920041+0x11`) | `1` ⇔ `MODE#12`; `2` ⇔ `MODE#1/#2/#11`; `4` sólo con `FILE#3` (servicio) — regla comprobada en **todas** las capturas del repo por test |
| `DDR#` | `c01f4ae4()` = `[[0xC00E0054]+0]` | `0` |

## 4. Códigos LED (los tres cargadores)

Aritmética **VERIFICADA EN BYTES**: Loader3 (`c01f3b74`) usa `n=|code|`; Loader2 (`c0030c7c`) suma 1000
antes (`c00303e4: sub.w r0,r4,#0x3e8`); el BootROM (`FUN_ffff0d62`) parte `(code>>12)-1` largos y
`code&0xfff` cortos. Grupos: `LDR2=n/1000`, `LNG=(n%1000)/100`, `SHT=n%100`; periodo `d=0x3d0900`,
`d/2`, `d/4`, `d/8` (2,0 / 1,0 / 0,5 / 0,25 s con 2 MHz — **HIPÓTESIS** de reloj de E26-R13 §5).

| Código | Cargador de origen | Patrón | Evidencia |
|---|---|---|---|
| **−201** | **Loader2**, paso `Load LDR3` (`c0030de8`, `INS_E:ROM size/info/Load ROM`) | **1 largo + 2 medios + 1 corto** (`n=1201`) | **MEDIDO** en cámara tras instalar el 4.18 (`analysis/camera-dumps/20261130-419-reflash`) — es el caso guía del tema |
| −302 | Loader3 (BOS/CFG/FAT; R13 §3) | 3 medios + 2 cortos (`0/3/2`) | **VERIFICADO EN BYTES** (literales `0xfffffed2` y productores) |
| −306 | Loader3 `NOTREACHED` (`c01f04b2`, literal en `0xc01f07f8`) | 3 medios + 6 cortos | **VERIFICADO EN BYTES**; con Loader2 sería `1/3/6` (R24 §3) |
| −305 | fin de cadena de clústeres (P6) | 3 + 5 | **VERIFICADO EN BYTES** |
| 0x1001… | BootROM (R12/R22) | 0 largos + `code&0xfff` cortos | **VERIFICADO EN BYTES** |

## 5. El sustituto tras el parche 17 (qué hace ya igual)

1. **Anillo de boottime**: `a6k_bt_init()` replica `c01fc314` (cabecera `WCUN`, `fin = 0x18 + 0x48*((len-0x18)/0x48)`,
   conserva una cabecera válida para que el kernel siga escribiendo en los mismos registros, como en la cámara) y
   `a6k_bt_write()` replica `c01fc2b8` (registro de `0x48` B con el tiempo del temporizador y 64 B de texto, avance del
   cursor y del contador con vuelta a `0x18`). Base y largo se leen de las **mismas** props (`0xFA000B`, `0xFA0040`), con
   los valores de la cámara como respaldo (`0x834C0000`, `0x20000`).
2. **Las líneas `L:`** se emiten en los tres caminos que tiene el arnés: reanudación de imagen (modos 10/11/12 con
   `L: load image` sólo en la 1.ª carga), encendido en caliente (`MODE#2`) y stage-2 en frío (`MODE#1`, modo leído del
   Backup). Con los valores medidos por clase de encendido (§3) y el PMIC `IC#7 00.46/00.78`.
3. **NR_RES**: lee/escribe Backup `0x510020` con la regla de `c01f04b6` (+1 en modo 2/10, 0 en el resto), manteniendo
   la suma de cabecera del Backup.
4. **Códigos LED**: `a6k_led(code, etapa, motivo)` calcula el patrón de los tres cargadores, escribe el primer pulso en
   `0xF2910048`/`0xF2910044` y **sale con error** en vez del `exit(1)` mudo. Cableado en las rutas de imagen del
   sustituto: cabecera/secciones inválidas → **−306**; `Sync Ierr`/LZPT/tamaño → **−302**.

## 6. Lo que NO se ha podido cerrar (y qué haría falta)

1. **La cadena de formato de `L: check POWER[KEY_E#…]` está en INFO 6** (`0xc020e1b8`), que no se adquirió (límite ya
   documentado en E26-R5/R13/R25). Su contenido no hace falta (está MEDIDO en los volcados), pero para *verificar los
   argumentos* en bytes haría falta **una captura completa de `bootloader.bin`**: `dd if=/dev/nflasha1` (solo lectura)
   desde la shell del actualizador, o el `bootloader.bin` entero dentro de un paquete oficial. Sin cámara aquí.
2. **`-201` no es provocable en el emulador**: el paso `Load LDR3` copia las INFO 5/6 a `0xc01f0000`; el sustituto no
   carga un LDR3 (es HLE), así que esa ruta no existe. Criterio de cierre: ejecutar el Loader2 real (fuera de alcance)
   o aceptar la tabla + test unitario como evidencia. `tests/test_emu_wbi_07_loader3.py` cubre el patrón `1/2/1`.
3. **`L: log escape`**: la regla `(r_req||crash) && cabecera≠WBI0` está en bytes, pero el arnés reanuda con `WBI1` ya
   sellada, así que el emulador escribirá `L: log escape` en una reanudación donde la cámara del 4.11 no lo escribió
   (allí la cabecera era `WBI0` en ese arranque). Diferencia legítima de estado de entrada, **a confirmar** en la primera
   pasada de `diff_boottime.py` entre cámara y emulador (HIPÓTESIS: saldrá como divergencia explicada).
4. **Orden de las líneas 5–8 respecto a la carga**: en el real, 5–8 van *después* de la carga de la imagen y de las
   configuraciones; en el emulador se escriben justo antes de saltar al vector. Si en la primera pasada de integración
   aparece un desfase de 1 registro en `bt.bin`, mover el `a6k_ld3_jump()` detrás del `a6k_handoff_keep_live()`.
5. **Sin comprobación en QEMU**: el orquestador pidió no arrancar máquinas nuevas con la RAM por debajo de 2,5 GB
   (había 2,3 GB con 20 agentes). Antes de esa nota se hizo **un** arranque de 55 s con `arnes/bt419/e.nand` que
   confirmó que el camino de imagen sigue funcionando con el parche (`info: LD3: Load Image WBI1 MODE#11 (RMEM
   lost): 1007 sections…`), pero el volcado del anillo no llegó a hacerse. **Criterio de cierre**: con ≥2,5 GB,
   `A6K_TEST_NAND=<nand> A6000_COMPLETO=… pytest tests/test_emu_wbi_07_loader3.py -k emulador` y comparar con
   `python3 scripts/wbi/diff_boottime.py comparar bt-camara bt-emulador`.

## 7. Evidencia ejecutada

```
$ cd /tmp/t7/chk && patch -p1 --dry-run -s < scripts/emu/maquina/17-loader3-fiel.patch   # sobre 28455f9 + 01
APLICA LIMPIO
$ (build del árbol del arnés) ninja qemu-system-arm
[3/3] Linking target qemu-system-arm                       # sin avisos nuevos
$ .venv/bin/python -m pytest tests/test_emu_wbi_07_loader3.py -q
10 passed, 1 skipped in 0.42s
$ .venv/bin/python -m ruff check tests/test_emu_wbi_07_loader3.py ; mypy …
All checks passed! / Success: no issues found
$ python3 scripts/audit/check_order.py ; pytest tests/test_order.py -q
ORDEN: todo cumple / 2 passed
```

Las pruebas unitarias fijan contra los bytes de la cámara: los tres patrones LED (−201 → `1/2/1`, −302 → `0/3/2`,
−306 → `0/3/6`), los literales `0xfffffed2`/`0xfffffece` y el `ldr r0,[pc,#0x344]` de `c01f04b2` con su literal en
`0xc01f07f8`, las props del Backup real (`0xFA000B`=`0x834C0000`, `0xFA0040`=`0x20000`, `0x510020`=3, `0x510027`=1),
el anillo de `bt-encendio.bin` (cabecera, 7 líneas `L:` en orden y el kernel continuando detrás), `DATE#`⇔modo en
todas las capturas y la regla de `NR_RES`.

## 7b. Orden de aplicación con los parches de los demás temas

Probado sobre `28455f9` + las secciones de `sony_a6000.c` de **01, 116-pmic, 118-darwin-sio-real** (los que tocan
ese fichero hoy): `17-loader3-fiel.patch` **aplica limpio detrás de todos** en el orden alfabético de `montar.sh`.
Coordinación: `116-pmic.patch` modela el PMIC; si acaba exponiendo las versiones del IC, la línea
`L: check POWER[IC#7 VER.B#.. C#..]` debería leerlas de ese modelo en vez de las constantes medidas
(`00.46`/`00.78`) que usa ahora mi bloque. Criterio: cuando 116 esté integrado, cambiar
`a6k_ld3_checks()` por una consulta al PMIC y comparar con `bt-encendio.bin`.

## 8. Riesgos

- El parche 17 toca `hw/arm/sony_a6000.c` después del 01: si otro tema modifica el mismo fichero, el orden de
  `montar.sh` (alfabético) importa. Todo lo nuevo está en un bloque contiguo y en 7 puntos de llamada, para
  poder reordenar.
- `a6k_bt_init()` se ejecuta por cada registro (6 veces por arranque) y lee el Backup completo (~0,85 MB) para dos
  props: cuesta milisegundos y no toca estado del invitado, pero si molesta se puede cachear.
- Los valores de `KEY_E/KEY_L` por clase de encendido son la **tabla medida** de tres casos; si el arnés arranca por
  otra causa (p. ej. `usb-charger`), saldrá `0/201` aunque la cámara pudiera dar otro valor (los `811/801/a09` de los
  logs de servicio no están modelados). Es el punto más abierto del tema y no es más permisivo que la cámara: solo
  repite lo medido.
