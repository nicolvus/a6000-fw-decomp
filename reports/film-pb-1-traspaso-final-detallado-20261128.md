# FILM-PB-1 — Traspaso final ultra detallado

**Fecha:** 28-11-2026. **Estado:** cierre estático; prueba física pendiente.
**Cámara:** intacta. No se ha flasheado, ejecutado firmware ni conectado SWD en esta sesión.
**Objeto:** explicar por qué la WBI custom del 4.10 se queda en negro, verificar la cadena por bytes y dejar el CFW 4.11 reproducible y auditado antes de cualquier prueba física.

---

## 0. Auditoría (28-11, tarde, Claude) — prevalece sobre el resto

Revisado estáticamente y sin cámara.

**Se confirma, con bytes:**
- La WBI del 4.10 es la foto del paso 0 con 5 B cambiados. `cmp` de los 62 914 560 B: diferencias solo en `0x0-0x3` y `0xc`.
  La causa está documentada en el [traspaso de la escalera](film-pb-1-traspaso-escalera-camara-20261128.md) §0 y §6: la
  cabecera se cambió a mano a `WBI0` + `_ssboot_pre`, y el peldaño 2 nunca se ejecutó.
- Hashes del 4.11 en disco: DAT `e71115c5…` y tar `36e33363…`.
- `verifica_411.py` y `verifica_no_inicio.py` pasan (código 0).

**Error corregido.** `boottime-mode12-reset.txt` **no** es la cronología de la foto de Sony:
- las líneas 1-201 son una reanudación BIS 2nd de una foto del CFW del 26-11, abortada;
- desde la línea 202 es el arranque en frío (`MODE#1`, con `telnetd`) que vino después.

Por eso los «76 `F00_*` en Sony» y las filas `@M0DC`/`Tc 100` «Sony BIS» de `film-pb-1-cfw411-bis-20261128.md` corresponden
a ese arranque en frío sano. Ya están corregidos aquí, en ese informe y en el traspaso operativo. La comparación sigue valiendo
como referencia de un arranque sano (llega a `Tc 0E3`), pero no describe la sesión BIS de fábrica.

**Resuelto: qué dispara la acción 4.** Es automática, sin tecla ni temporizador. **VERIFICADO** en `viewUnified2.so`, igual en
Sony y en el 4.11; `verifica_411.py` → `verifica_maquina_bis`. El slot `+0xE4` de la vtable de `ViewSnapShotBoot` es la máquina
de estados `0x16bf44`: estado `[this+4]` (`tbb` `03 08 1f 30 3b`) y evento `ViewBase::GetEventId()`.

| Estado | Evento | Acción | Siguiente estado |
|---|---|---|---|
| 0 | `0x11012001` (lo publica `viewManagerIf::openView`) | 3: `requestModel("@T100")` + `ActivateModelPrepare(true, 2)` | 1 |
| 1 | 2: `@M0DC` preparado (`AttachModelPrepareAndTreeComp("@M0DC", 2)`) | 4: `requestModelExecute("@M001", 2, {0x105:0x21, 0x106:3, 0x107:1})` → `OFF_BY_BIS` | 1 |
| 1 | 1 (`@M001`, `EventFilter`) | 0 (`openView("@V06A")`) o 2 (`suspend`) | 1 / 2 |

`GetEventId` (`libObj 0x121d58`) devuelve el número bajo de los eventos de vista `0x13000000 + (vista<<12) + n`. Por tanto el `2`
**sí** es el identificador de evento que la vista recibe al preparar `@M0DC`. Lo que se retiró fue «evento 2 de `@M0DC`» como
subtipo `Mi/Ma/Md/Mt`. La vista está registrada como `view/SNAP_SHOT_BOOT` → `viewSnapShotBoot.so` (`viewUnified2.so 0x3a2595`).

**Consecuencia para la escalera BIS:** si en el modo 12 se abre `ViewSnapShotBoot`, la propia vista pide el apagado
`OFF_BY_BIS` en cuanto `@T100`/`@M0DC` terminan de prepararse. Esto encaja con el anillo de fábrica: `OFF_BY_BIS` a los 31,02 s
sin ninguna tecla.

**Quién abre `view/SNAP_SHOT_BOOT` (VERIFICADO el salto; INFERENCIA el contexto).** Lo abre
`ViewScalarboot::Action(0)` (`viewUnified8.so 0x15ac2` → `0x15a44`): `closeView`, luego `Bkup_Read(0x01070a4d)`.
- Si vale 1, abre `view/ROOT`.
- Si no, abre `view/SNAP_SHOT_BOOT`.

`Backup 0x01070a4d` vale `0` en los 31 `backup_mem.bin` de esta cámara, así que se abriría la vista BIS. El CFW no toca
`viewUnified8.so`; `verifica_411.py` → `verifica_scalarboot` lo comprueba.

**INFERENCIA:** `ViewScalarboot` es la vista de arranque del modo BIS, porque en los arranques normales no se abre (se abre
`view/ROOT`). Lo que sí está localizado: `ViewConfig` (vtable `viewUnified2.so 0x466568`, typeinfo `10ViewConfig`) tiene dos métodos de arranque.
El slot 11 (`0x2058f4`) construye el evento `openView` `0x11012001` con `IdGenerator::Get("view/SCALARBOOT")`; el slot 12
(`0x1ec904`) hace lo mismo con `view/ROOT`. No se ha localizado quién elige entre los dos según `INFO_BOOT_BIS`: una
búsqueda de llamadas a esos slots junto a `0x10d` en `libObj.so` y `viewUnified2.so` no dio resultados. Si en la cámara no
llegara el `OFF_BY_BIS`, el respaldo es el ya probado en el paso 0: `swd_upm_coldoff_0x27.cfg`, armado con el arranque
terminado.

---

## 1. Resumen ejecutivo

1. La WBI sellada del CFW 4.10 **no es una captura nueva**: es la foto `20261128-paso0-prof` con solo **5 bytes** cambiados. El payload SSBI sigue siendo el del paso 0: `stat=0`, `imgmode=1`, `opmode=0`, `resmode=0`, `state=0`. La WBI de fábrica de Sony tiene `stat=2`, `imgmode=3`, `opmode=0`, `resmode=2`, `state=2`.
2. El 4.10 solo promovió la cabecera `prof` a `WBI1` y cambió el vector `0xa4` a `0xbc`. No ejecutó el peldaño 2 (OPTSSBI) ni recapturó el payload. `SSBI Create Completed!` prueba el peldaño 3 (`pm_finish`), no el 2.
3. El CFW 4.11 no instala una WBI sellada: escribe `invl` en los primeros `0x40000` B de `nflasha5`. Loader3 selecciona BIS 1st en frío; la escalera del kernel debe escribir un `WBI1` con `2/3/0/2/2`, como el de Sony.
4. La traza de usuario del 4.10 lo confirma: solo llega a `Tc 100`; no hay `Tc 0E3` ni `Tc 0CE`, no se crean modelos `F00_*` (0 frente a 76 en el arranque en frío sano del CFW (`MODE#1`, 26-11, `boottime-mode12-reset.txt` desde la línea 202)) y falta la activación `Vo 00000002` → `000_viewUnified8.so` + `088_viewUnified2.so` → `Vo 00000006`, previa a `Tc 0E3`.
5. El 4.11 está reconstruido y auditado: DAT reproducible byte a byte `e71115c5…`, solo cambian tres miembros, el ext2 solo difiere en los 4 B de `im.elf` y el actualizador acepta el miembro corto de `0x40000` B.
6. Se corrigió una premisa anterior: `0x16b8c8` **no** es `attachEventId("@M0DC", 2, 1)`, sino `ViewBase::AttachModelPrepareAndTreeComp("@M0DC", 2)`. El `2` no es un subtipo `Mi/Ma/Md/Mt`. El `2` del `.uxc` es la versión menor `0.2.9`. La acción 4 está en el código (`0x16bc64`).
7. Queda la prueba física del 4.11. El disparo de la acción 4 está resuelto (§0); queda localizar estáticamente quién abre `view/SNAP_SHOT_BOOT` en BIS.

---

## 2. Punto de partida y cronología

El traspaso anterior dejó el CFW 4.11 construido y un auditor que distinguía la WBI de Sony de la del 4.10. Esta sesión cerró la causa del negro y reauditó el paquete.

| Commit | Contenido |
| --- | --- |
| `9e165907` | Empaquetador BIS, auditor de sesión y primer 4.11. |
| `a4cea0b1` | Campos de modo fotografiado y refresco en reanudación. |
| `a1671758` | Verificación del emisor nativo del apagado BIS. |
| `f1a39c05` | Traspaso inicial del 4.11. |
| `5026ec68` | Verificación del `EventFilter` de `@M001` y del despacho `ProductAction` → slot `+0xF0`. |
| `6e0fa186` | Cierre documental del traspaso. |
| `53766d7b` | Estado SSBI de la WBI del 4.10 y `verifica_no_inicio.py`. |
| `2fc1c124` | Cierre estático, evidencia del paso 0 e informes de subagentes. |

Los commits están en `origin/main`.

---

## 3. El CFW 4.11: qué cambia exactamente

Base: `build/wbi_propio/candidato-sellada-410/firmware.tar` (4.10).
Empaquetador: `scripts/gui/build_package_wbi_propio.py --bis`.

### 3.1 Miembros cambiados

El tar 4.11 tiene los mismos 105 miembros y `typeflag` que el 4.10. Solo cambian:

- `0700_part_image/dev/nflasha5`
- `0700_part_image/dev/nflasha15`
- `0701_part_image_sum/part_image.sum`

### 3.2 `nflasha5`

- Miembro de `0x40000` B.
- Primeros 4 B: `invl`.
- Bytes 4..43: copiados de la cabecera del WBI 4.10.
- Desde el offset 44: todo cero.
- CRC-32: `192f7dae`.
- Línea del `part_image.sum`:

```text
0,192f7dae,00040000,000001a4,00000000,000003e8,root,root,-1,-1,dev/nflasha5,
```

### 3.3 `nflasha15` / `im.elf`

El ext2 de `nflasha15` solo difiere del 4.10 en cuatro bytes, en el offset de ext2 `0xd79744`:

```text
4.10: 01 20 70 47
4.11: 06 4b 80 b5
```

En `im.elf` corresponden al offset ELF `0x1f44` / VA `0x9f44`: se restauran los cuatro bytes de Sony. El `im.elf` del 4.11 es entero el de Sony. El resto del ext2 coincide con el 4.10; se conservan el menú Silent y `memclr`.

### 3.4 Reproducibilidad

Tres construcciones independientes dan el mismo DAT:

```text
e71115c5ba3a5ac3e0681ce2773d8c10e30c53e6d603f3594179d885022d2e98
```

Hashes auxiliares:

| Fichero | SHA-256 |
| --- | --- |
| `firmware_packed.dat` 4.11 | `e71115c5…` |
| `firmware_packed.fdat` 4.11 | `56b935ebc0602576d919cce7ab78df81eee20e7c0632ff9d4c6ca8ac6a3d81d8` |
| `firmware.tar` 4.11 | `36e33363c9ca220f2fdb33941c9296250ac35cafd8b5ac412e80e68cdc6b6539` |
| `firmware_packed.dat` 4.10 | `3d5d697643e256cefda179d57ef1a072af659da81a0d689d224e8ee5a3b5d9e2` |

---

## 4. Loader3: de `invl` a modo 12

Mapa: `VA = offset - 0x22800 + 0xc01f0000` sobre `analysis/camera-dumps/updater-20261020-175427/bootloader.bin`.

### 4.1 Lectura de 44 B

```text
0xc01f2b86: 8b b0        sub sp, #0x2c
0xc01fbf4e: 2c 22        movs r2, #0x2c
0xc01fbf78: 2c 22        movs r2, #0x2c
0xc01fbf8a: 2c 22        movs r2, #0x2c
0xc01fbf52: 00 f0 51 f9  bl 0xc01fc1f8   ; memcpy
```

Loader3 lee 44 B del inicio de la partición tipo 2 y no usa el resto del sector de `0x200` B salvo como origen.

### 4.2 Comparación de firmas

```text
0xc01f2db4: "invl"
0xc01f2dbc: "prof"
0xc01f2b84: sub sp, #0x2c; bl 0xc01fbf0e; comparación de 4 B
0xc01f2ba6: sub sp, #0x2c; bl 0xc01fbf0e; comparación de 4 B
```

### 4.3 Backup y PMIC

```text
0xc01f2888: literal 0x00510018
0xc01f281e: adds r0, #0x0f          ; 0x510027
0xc01f2826: bl 0xc01f498c           ; Backup_read(0x510027, &byte)
0xc01f2832: cbz r0, fallo           ; si es 0, no BIS
0xc01f283c: bl 0xc01f5614           ; comprobación PMIC
0xc01f5648: ldrb r0, [r0, #0x14]
0xc01f564a: ubfx r0, r0, #6, #1     ; bit 6
```

La cámara tiene `Backup[0x510027]=1`; Sony y 31 volcados históricos también.

### 4.4 Selección del modo

```text
0xc01f1e56: bl 0xc01f281e
0xc01f1e5a: cbz r0, 0xc01f1e60
0xc01f1e5c: movs r0, #0x0c          ; 12 = LDR_BOOT_MODE_BIS
0xc01f1e5e: b 0xc01f212c
```

Con `invl`, `0xc01f0c94` comprueba `prof`: si no, **carga en frío**. Con `prof`, reanuda la imagen.

---

## 5. Kernel: la escalera SSBI y el estado persistido

Mapa: `VA = offset + 0x40038000` sobre `vmlinux.bin`.

### 5.1 Stubs de reanudación

Bytes en `0x400523a0..0x400523cc`:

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
400523cc: d3 f0 21 e3   msr cpsr_c, #0xd3
```

La aritmética `0x400523cc - 0x2c = 0x400523a0` prueba que el stub escribe exactamente `stat`.

### 5.2 `ssboot_setmode(2)`

`VA 0x400935e4`. El caso 2 escribe sobre `0x4037e1b0`:

| Campo | Offset | VA | Valor |
| --- | ---: | ---: | ---: |
| `imgmode` | `+0x208` | `0x4037e3b8` | `3` |
| `opmode` | `+0x20c` | `0x4037e3bc` | `0` |
| `resmode` | `+0x210` | `0x4037e3c0` | `2` |
| `state` | `+0x214` | `0x4037e3c4` | `2` |

Bytes clave:

```text
0x40093640: 02 20 a0 e3   mov r2, #2
0x40093644: 14 22 83 e5   str r2, [r3, #0x214]   ; state=2
0x40093648: 10 22 83 e5   str r2, [r3, #0x210]   ; resmode=2
0x4009364c: 01 20 82 e2   add r2, r2, #1
0x40093650: 08 00 00 ea   b ...
0x40093678: 08 22 83 e5   str r2, [r3, #0x208]   ; imgmode=3
```

`_cxd90014_pm_enter` (`0x40052290`) llama a `ssboot_setmode(stat)` tras `WARMBOOT`.

### 5.3 Creación de la imagen y sellado

`cxd90014_create_warmbootimage` (`0x400522ec`) elige:

- `stat=0`: imagen completa `_profile`, cabecera `prof`.
- `stat=1`: solo reescribe cabecera `prof` + `_optimize`; no crea imagen.
- `stat=2`: crea imagen `_ssboot_pre` + `WBI0`, llama `em_reboot(1)`.
- `stat=3`: `pm_finish` sella `WBI1` + `_ssboot` y deja `stat=4`.

`cxd90014_pm_finish` (`0x40051ee8`):

```text
40051f14: ldr r3, [r4]              ; stat
40051f18: cmp r3, #3
40051f1c: bne salir
40051f20: ldr r0, =0x402f7cf0       ; "WBI1"
40051f24: ldr r1, =0x400523bc       ; _ssboot
40051f28: bl 0x4004c120             ; cxd_rewrite_wbheader
40051f2c: ldr r0, =0x402f7cf5       ; "SSBI Create Completed!\n"
40051f34: str r3, [r4]              ; stat=4
```

`cxd_rewrite_wbheader` (`0x4004c120`) solo toca la cabecera: `memcpy(fVersion, 4)` y el vector de reanudación. No toca el payload.

### 5.4 Estados

| Paso | `stat` | Vector | Quién lo escribe | `img/op/res/state` | Acción | Cabecera |
| ---: | ---: | --- | --- | --- | --- | --- |
| 0 | 0 | frío, sin stub | `.long 0` | `1/0/0/0` | imagen completa `_profile` | `prof` |
| 1 | 1 | `_profile` | stub | `1/0/0/0` | solo cabecera `_optimize` | `prof` |
| 2 | 2 | `_optimize` | stub | `3/0/2/2` | imagen `_ssboot_pre` + `WBI0`; `em_reboot(1)` | `WBI0` |
| 3 | 3 | `_ssboot_pre` | stub | `3/0/2/2` | `pm_finish` sella | `WBI1` |
| 4 | 4 | `_ssboot` | `pm_finish` | `3/0/2/2` | arranque caliente | `WBI1` |

---

## 6. La prueba de los 5 bytes

Comparación de los 62.914.560 B de `analysis/camera-dumps/20261128-wbi1-sellada/part00..07` con `analysis/camera-dumps/20261128-paso0-prof/part00..07`:

```text
sizes 62914560 62914560
difs 5 ['0x0', '0x1', '0x2', '0x3', '0xc']
0x0 0x70 0x57  b'prof' → b'WBI1'
0x1 0x72 0x42
0x2 0x6f 0x49
0x3 0x66 0x31
0xc 0xa4 0xbc  vector _profile 0x800523a4 → _ssboot 0x800523bc
```

Estados leídos en el payload:

```text
4.10 sellada: stat=0 imgmode=1 opmode=0 resmode=0 state=0
4.10 paso 0:  stat=0 imgmode=1 opmode=0 resmode=0 state=0
Sony 3.21:    stat=2 imgmode=3 opmode=0 resmode=2 state=2
```

Conclusión: el 4.10 **no recapturó** el payload del peldaño 2. La cabecera y el vector se promovieron, pero el payload sigue siendo el del paso 0. `SSBI Create Completed!` solo prueba que `pm_finish` pasó por `stat==3`; no prueba que el payload sea el del peldaño 2.

---

## 7. Espacio de usuario: por qué la pantalla queda negra

### 7.1 Anillo de la WBI

`audita_wbi.sesion_bis()` sobre los dos anillos:

```text
4.10 {'ok': False, 'off_by_bis_s': 38.125601,
      'inicio_app_visible': True,
      'encendidos_antes_de_bis_s': [19.400869, 19.418224, 19.418653, 19.418995],
      'paginas_ausentes': 0, 'estado_sd': 3}
Sony {'ok': True, 'off_by_bis_s': 31.023893,
      'inicio_app_visible': True, 'encendidos_antes_de_bis_s': [],
      'paginas_ausentes': 0, 'estado_sd': 0}
```

Eventos exactos del anillo 4.10:

| Evento | 4.10 | Sony |
| --- | --- | --- |
| Tecla de encendido `0x15010010` | 19,400869 s | ausente |
| `POWER_ON` | 19,418224 s (y 19,418653/19,418995) | ausente |
| Vista de disparo | 19,430425 s | ausente |
| `OFF_BY_BIS` | 38,125601 s | 31,023893 s |
| Estado SD | 3 (abierta) | 0 (cerrada) |

### 7.2 Traza de usuario

En las cuatro reanudaciones del 4.10:

- Solo se alcanza `Tc 100`.
- No hay `Tc 0E3` ni `Tc 0CE`.
- No se crea ningún modelo `F00_*`: 0 líneas frente a 76 en el arranque en frío sano del CFW (`MODE#1`, 26-11, `boottime-mode12-reset.txt` desde la línea 202).
- Falta la activación `Vo 00000002` → `000_viewUnified8.so` + `088_viewUnified2.so` → `Vo 00000006`, que en Sony ocurre antes de `Tc 0E3`.
- El 4.10 se queda en la vista 040 (`Vo 00000025`).

`Tc` no es una constante: el binario imprime `[mm+0x34]`, fijado por el parámetro `0x18` del evento `0x11004002` (literal único en `libObj+0x7f2648`). En las dos fotos `[mm+0x34] = -1`.

### 7.3 Cadena del cuelgue

| Función | 3.21 | 4.10 | Bytes |
| --- | ---: | ---: | --- |
| `ObjCamera::onSuspending`, espera | `0x987ae2` | `0x6301ae2` | `4f f0 ff 32 5a f7 bc cc` = `mov.w r2,#-1`; `blx osal_rcv_msg_tmo` |
| `CamManager`, puerta | `0xae7e4a` | `0x6461e4a` | `cmp r0,#0xb1`; `bne.w 0xae8352` |
| `SeqBase::Begin` | `0xa15ea4` | `0x638fea4` | `movs r1,#0xb0`; `bl 0xa19b56` |
| `SeqBase::End` | `0xa15f3c` | `0x638ff3c` | `movs r1,#0xb1`; `bl 0xa19b56` |

La foto tiene `0xb1`; el `0xb0` del instante del cuelgue es inferencia. La espera es sin límite (`-1`).

---

## 8. `ViewSnapShotBoot` y la acción 4

### 8.1 Inicializador

`viewUnified2.so+0x16b894`:

- `setLayoutManagementInformation(0x7bbe3eef, 0x16bab9)`.
- `EventFilter::attachEventId("@M001", 1, 1)` en `0x16b8b8`.
- `ViewBase::AttachModelPrepareAndTreeComp("@M0DC", 2)` en `0x16b8c8`.
- Cadenas: `@M001` en `0x38fb3f`; `@M0DC` en `0x395a44`.

La segunda llamada **no es un evento**. El `2` es un parámetro de preparación de modelo. La premisa anterior de “evento 2 de `@M0DC`” queda retirada. La tabla de `@M0DC` no es una tabla `Mi/Ma/Md/Mt`; el `Mi/Ma/Md/Mt` del log son etiquetas del trazador de módulos.

### 8.2 Layout UXC

`viewSnapShotBoot.uxc` es un layout de 132 B:

- Cabecera `uxc\x07`.
- El `2` de `0x20` es la **versión menor 0.2.9**, no una acción.
- 2 grupos, 9 nodos; los offsets `0x38/0x68/0x69/0x69` son relativos a `G=0x18` y dan `0x50/0x80/0x81/0x81`.
- La sección 1 son 48 B de widget; la sección 2 es 1 B `0x00`; la tercera está vacía.
- La acción 4 **no está en el layout**: está en el código.

### 8.3 Despachador y acción 4

`ViewSnapShotBoot::Action(int)` en `0x16bc64`; tabla TBB en `0x16bc72`:

```text
1d 04 08 16 0c 10 14 1b
```

Índice 4 → `0x16bc8a` → `0x16bbb4`. La acción 4:

- Crea `ParamList` y parámetros `0x105=0x21`, `0x106=3`, `0x107=1`.
- Llama `ViewBase::requestModelExecute("@M001", 2, params)` en `0x16bc28..0x16bc36`.
- El framework lo empaqueta como `0x11004003`, comando `0x12001002`.

`ModelRoot::ActionReqPowerOff` (`0x63dd90`) lee las claves:

- Tabla `0xfd41a0`, fila `0xfd432c`: `{0x27, 0x21, "OFF_BY_BIS"}`.
- Tipo 3 → `0x1c` (`0x63c804`).
- Tecla 1 → `0x20` (`0x63c89c`).
- `0x63de2a` → `requestPowerOff` (`0x41b330`) → UPM `{0x920141, 0x27, 0x1c, 0x20}`.

`ViewBaseProduct::ProductAction` (`0x198444`) despacha al slot virtual `+0xF0`, que en `ViewSnapShotBoot` apunta a `0x16bc65`.

La tupla final coincide con la guardada en la WBI de Sony.

---

## 9. Auditorías

### 9.1 `audita_wbi`

- Sony: pasa, modo 12, `AppBootBis=2`, `OFF_BY_BIS` 31,023893 s, sin `POWER_ON`, SD 0.
- 4.10: falla, modo 1, `AppBootBis=1`, `POWER_ON` 19,400869 s, SD 3.
- 4.10 contra el DAT 4.11: falla aunque coincidan TOC, código y módulos.

### 9.2 `audita_cfw`

- 4.11: 37 OK, 0 FALLO, 4 NO_VERIFICADO.
- 4.10: 36 OK, 0 FALLO, 5 NO_VERIFICADO.
- Ningún check pasa de OK a FALLO.
- `contenedor.wbi_acoplamiento` pasa de NO_VERIFICADO a OK.

### 9.3 4.11 reauditado

- Tercera construcción independiente: DAT idéntico.
- Solo tres miembros cambiados.
- `nflasha5`: `invl` + 40 B del 4.10 + ceros hasta `0x40000`, CRC `192f7dae`.
- `nflasha15`: solo 4 B de `im.elf` (`0x1f44`).
- `part_image.sum`: las cinco líneas `dev/*` verifican.
- `viewUnified2.so` no es idéntico a Sony (54 B distintos), pero los tramos verificados del `EventFilter`, el despachador y `ProductAction` sí coinciden.

---

## 10. Actualizador y CRC

- `PartitionImageKeyTag::Extract` (`libupdaterbody.so+0x10cc0`) recorta `0700_` y `part_image`.
- `NewFirmwareImageFile::extractImageFile` (`0x12ca4`) toma `st_size` de `[stat+0x2c]` y escribe exactamente `0x40000` B; no compara con el tamaño de la partición.
- `uc_crc32sum.elf` (`0x8b0c..0x8a94`) relee esos `0x40000` B en bloques de `0x20000` y compara el CRC. `-s` es “not check size mode”.
- El `part_image.sum` del 4.11 declara `00040000` y `192f7dae`.
- Más allá de `0x40000` no se escribe; Loader3 no lo lee con `invl`.

---

## 11. Subagentes estáticos

Se abrieron cinco subagentes, todos sin cámara y sin commit. Cuatro cerraron y el quinto (negro) cerró al final:

| Subagente | Informe | Aporte |
| --- | --- | --- |
| Eventos / layout | `analysis/wbi-bis-20261128/subagente-eventos.md` | UXC 0.2.9; corrección de `@M0DC`; acción 4 en código. |
| Kernel SSBI | `subagente-kernel.md` | `stat=2`, `pm_finish`, escalera y payload. |
| SSBI / Loader3 | `subagente-ssbi.md` | 44 B, modo 12, actualizador, 5 B. |
| 4.11 | `subagente-411.md` | Reproducibilidad, tres miembros, auditorías. |
| Negro | `subagente-negro.md` | `Tc 100`, `F00_*`, vista 040, `onSuspending`. |

No se les han dado más tareas.

---

## 12. Validación reproducible

Comandos que se ejecutaron y pasaron:

```sh
.venv/bin/python analysis/wbi-bis-20261128/verifica_411.py
.venv/bin/python analysis/wbi-bis-20261128/verifica_no_inicio.py
.venv/bin/python scripts/audit/check_order.py
.venv/bin/ruff check analysis/wbi-bis-20261128/verifica_411.py \
  analysis/wbi-bis-20261128/verifica_no_inicio.py
MYPYPATH=scripts:references/pmca .venv/bin/mypy --follow-imports=silent \
  analysis/wbi-bis-20261128/verifica_411.py \
  analysis/wbi-bis-20261128/verifica_no_inicio.py
.venv/bin/python -m pytest -q tests/test_wbi_escalera.py \
  tests/test_gui_audita_cfw.py tests/test_order.py
```

Resultado: `verifica_411.py` y `verifica_no_inicio.py` con código 0; `ORDEN: todo cumple`; ruff/mypy limpios; **37 pruebas aprobadas, 1 omitida**.

Salida clave de `verifica_no_inicio.py`:

```text
WBI                         firma  stat imgmode resmode state
4.10 cámara (sellada)       b'WBI1'  0   1       0       0
Sony 3.21 (fábrica)         b'WBI1'  2   3       2       2

4.10 = paso 0 + 5 B: 'prof'→'WBI1' (0x0-0x3) y vector 0xa4→0xbc (0xc); payload idéntico.
```

Salida clave de `verifica_411.py`:

```text
ViewSnapShotBoot: layout 0x7bbe3eef, EventFilter @M001(1,1) y
AttachModelPrepareAndTreeComp(@M0DC,2); ProductAction → slot +0xF0.
ViewSnapShotBoot: @M001 req 2, params 0x105/0x106/0x107 = 0x21/3/1
  → ActionReqPowerOff → UPM 0x920141/0x27/0x1c/0x20. Ruta igual a Sony.
```

Persisten dos fallos previos de `tests/knowledge/test_open_questions_triage.py` sobre el índice y las huellas de evidencia; no son de este cambio.

---

## 13. Estado de la cámara y lo que queda

- La cámara **no se ha tocado** en esta sesión. El último estado físico documentado es el 4.10 en negro tras reanudar.
- El 4.11 está construido y auditado en el PC, pero no se ha instalado.
- Lo que queda:
  1. Prueba física: R48, instalar el 4.11 sin SD, observar `MODE#12` y `OFF_BY_BIS` sin `POWER_ON`, esperar el sellado, volcar `nflasha5` y auditarlo.
  2. Arranque caliente: `MODE#10`, `Tc 0E3` o `Tc 0CE`, imagen en directo y menú.
  3. Repetir apagado/encendido y comprobar que no vuelve la espera de `ObjCamera`.
  4. Acción 4 resuelta (§0). Falta quién abre `view/SNAP_SHOT_BOOT` en BIS y el emisor exacto de `requestModel(0x0E3)`; la premisa de `@M0DC` evento 2 como subtipo está retirada.
- No hay más tareas estáticas pendientes para el arranque; el resto requiere cámara.

---

## 14. Índice de ficheros

| Ruta | Contenido |
| --- | --- |
| `reports/film-pb-1-cfw411-bis-20261128.md` | Informe técnico del 4.11, estado SSBI y cadena de usuario. |
| `reports/film-pb-1-traspaso-cfw411-bis-20261128.md` | Traspaso operativo y cierre estático. |
| `analysis/wbi-bis-20261128/verifica_411.py` | Verificador del DAT, Loader3, kernel, vista y actualizador. |
| `analysis/wbi-bis-20261128/verifica_no_inicio.py` | Prueba de los 5 B, estados SSBI y reproducibilidad. |
| `analysis/wbi-bis-20261128/subagente-*.md` | Auditorías independientes. |
| `build/wbi_propio/candidato-bis-411/package-4.11/firmware_packed.dat` | CFW 4.11 (local, no versionado). |

**Commit de este informe:** se publica junto con esta edición en `origin/main`.
