# Auditoría de fidelidad del emulador de máquina completa (Fase 0)

> **Encargo.** Medir cuánto se parece el emulador (`scripts/emu/maquina/*.patch` sobre
> a6k-emulator `28455f9`, máquina `sony-a6000`) a la A6000 real, por subsistema, para que una
> prueba que pasa en el emulador prediga el resultado en la cámara. Criterio de éxito: **una
> divergencia emulador-cámara es un bug del emulador**.
>
> **Regla de esta tabla:** solo entra como `VERIFICADO` lo que tiene bytes, volcado o traza con
> ruta; lo demás es `INFERENCIA` o `NO_VERIFICADO`. Lo que falta se pide en
> [`docs/emu/PENDIENTES-CAMARA.md`](../emu/PENDIENTES-CAMARA.md), no se inventa.
>
> **Método.** (1) Lectura del modelo QEMU aplicado (`~/.cache/a6000-emu/emu-fidelidad/a6000-qemu`,
> 28 parches), con su comentario de procedencia por bloque. (2) Volcados de cámara de
> `analysis/camera-dumps/` (WBI 4.11, NAND 3.21/3.37, NVRAM BK4, regiones MMIO, klog real).
> (3) Informes de `reports/emu-wbi-100/` y `docs/`. (4) Dos arranques propios en frío del mismo
> binario con dos `devinfo` distintos (§2) y verificación por bytes del `devinfo` de la cámara
> (§2.1). Los volcados `part*.bin` y `dev_nflasha.bin` **no están versionados** (`*.bin` en
> `.gitignore`): se leen del checkout principal, no se copian al repo.

## Tabla maestra

| # | Subsistema | Estado | Evidencia principal | Coste de cerrarlo | ¿Dump en cámara? |
|---|---|---|---|---|---|
| 1 | CPU/SoC (núcleos, MMU, GIC, timers, DMA, caché, RTC) | **parcial** | `hw/arm/sony_a6000.c`, `hw/misc/arm_l2x0.c`, `hw/timer/cxd4115_timer.c`; `reports/emu-wbi-100/tema-13-contexto-cpu.md`, `tema-10-relojes.md`, `tema-22-gic.md` | medio: falta semántica (MMIO sin decodificar = 0, MPCore, GIC en vuelo), no RE nueva | **sí**: `0xF2A01000`, MPCore, AUX del PL310 |
| 2 | NAND (geometría, ECC, bloques malos, escritura interrumpida) | **parcial** | `hw/block/cxd90014_nand.c` (2048 bloques × 64 págs × 4104 B), `scripts/emu/maquina/mknand_synth.py`; `reports/emu-wbi-100/tema-14-nand.md`, `tema-27-nand-huecos.md`, `tema-71-nand-cierre.md` | medio-alto: el `devinfo` ya está en bytes (§2), falta el registro a registro del NANDC y el ECC real | **sí**: `nand.g_dev+0xc8`, NAND cruda con área extra |
| 3 | Sistemas de archivos (por partición) | **parcial** | 8 montajes y 38 `insmod` reales en `reports/film-pb-1-sub-arranque-wbi-20261128.md:20-21`; `/setting` vfat12 830 clústeres (`tema-14-nand.md:39`) | bajo-medio: el formato está verificado en bytes; lo caro es que el invitado llegue a montar en frío (§12) | no para el formato; **sí** para el contenido de `/setting` |
| 4 | SD (FAT, fotos, vídeo, nombres, clase) | **parcial** | `scripts/emu/completa.py:243` (`mksd.py`, MBR+FAT32 4 GiB); `docs/gui/g22-avcam-puente.md:426-427`; `analysis/s87_storage/storage_filesystem.md:28` | alto para escritura por el firmware; bajo para particionado/clase/nombres | **sí**: sector 0 de una tarjeta formateada en cámara y `+0x24` |
| 5 | Sensor e ISP (RAW→JPEG, obturador, Film, NR, grano, de-squeeze, OpenGate, Min.SS, ráfaga) | **stub** (fuera del firmware) | foto/JPEG/clip los produce el **anfitrión** (`scripts/gui/harness/captura.py:5-6`); ISP en software `docs/gui/g23-isp-bionz-emulado.md`; grano en cámara medido `reports/grano-f3-cadena-20261203.md:169` | **alto**: el ISP de la BIONZ X es hardware fijo; falta base en ejecución del bloque de color | **sí**: traza de `0x437a4450`, carta de color, tabla `r5` |
| 6 | Vídeo (codificador, XAVC S/AVCHD, bitrate, PP en vídeo, audio) | **ausente** en el firmware; **stub** en el anfitrión | `docs/gui/g77-4k-interno.md:9`, `g79-xavcs-sin-restriccion-de-tarjeta.md:6`; el clip lo graba ffmpeg, sin audio (`captura.py:6,28`) | alto en codificador, medio en contenedor, bajo en audio | **sí**: audio de un clip real, cabecera/XML de un XAVC S, reparto DMM al grabar |
| 7 | Pantalla/EVF/LCD | **parcial** (framebuffer sí, panel no) | `hw/display/a6k_fbview.c` (vista de depuración de 640×480 rgb565 en `0x8F758000`), GPU DMP real `docs/gui/g22-arnes-ui-qemu.md:445-465` | bajo para OSD/texto; alto para el visor | no para texto/OSD; **sí** para el visor y color del panel |
| 8 | Entradas (dial, rueda, Fn, Menu, S1/S2, interruptores) | **parcial** | mapa físico de 11+ botones `docs/gui/g22-t7-mapa-teclas.md:82-96`; `hw/misc/cxd90014_jog.c`; palanca y micro `reports/emu-wbi-100/tema-17-sensores.md:113` | medio: el bloqueo de S1/S2 no es de teclado sino del evento `0x3100:0x7501` de av-cam | **sí**: muescas del dial de modos |
| 9 | Periféricos (USB, Wi-Fi/NFC, batería, térmica, flash, lente) | **parcial** | USB completo medido `reports/emu-wbi-100/tema-18-usb-darwin.md:10-30`; lente HLE `hw/misc/cxd90014_lens.c`; flash **sin modelo** (`docs/hardware-inventory.md:23`) | medio-alto: térmica y errores de lente son umbrales/estados, no stubs | **sí**: curva caja/temperatura, error de objetivo, cualquier dato de flash o carga |
| 10 | Android/userland (`s_start_android.sh`, vigilantes, servicios) | **parcial** | `s_start_android.sh` de fábrica `analysis/gui/g01-inventory.json:2160`; vigilantes en `docs/STATE.md:5,17`; `osal_uipc` entre procesos **no existe** `docs/gui/g22-osal-uipc-spec.md:56` | alto por `osal_uipc`; bajo para módulos y `/dev/uipc` | **sí**: protocolo de `BufferManager`/`OpenUnit` |
| 11 | Actualizador y arranque (Loader3, escalera BIS, `.dat`, frío, apagado) | **parcial** (lo más avanzado) | Loader3 sustituto `01-loader3-escalera-wbi.patch`; WBI sellada en el PC igual a la de la cámara (`knowledge/CURRENT.md:17-19`); `reports/emu-wbi-100/tema-56-*`…`tema-71-nand-cierre.md` | medio: el dato está medido, falta el frío (§12) y el sello con los bytes de la cámara (§2) | no para el `devinfo`; **sí** para bloques malos de fábrica y capacidad útil |

**Resumen:** de 11 subsistemas, **0 están completos**, 8 son `parcial`, 2 son `stub` o `ausente` en su
ruta de firmware (sensor/ISP y vídeo). Lo que hoy **sí** predice la cámara es el arranque y el
sellado de la WBI (11), el `Backup`/NVRAM (2, 9), el bus de objetivo en su trama (9) y el
particionado/formato de la NAND (2, 3). Lo que **no** predice nada todavía es foto, vídeo, Film,
grano, NR y OpenGate: en el emulador esas salidas las fabrica el anfitrión.

---

## 1. CPU/SoC

- **VERIFICADO (cámara):** 4 Cortex-A5 MPCore; MMU = 13 palabras CP15 en la WBI (cámara y
  emulador iguales salvo TTBR0/CONTEXTIDR/TPIDRURO/TPIDRPRW); `SCTLR.V=1`, vectores en
  `0xFFFF0000`, `ACTLR 0x00006041` (SMP+FW) — `reports/emu-wbi-100/tema-13-contexto-cpu.md:7,27,81`.
- **VERIFICADO (cámara):** el GIC no se reinicializa; su estado viaja como `gic_save` de 154
  palabras en `0x40393F80`; `IRQ_LDEC=171`, `IRQ_NANDC=172`, `IRQ_BOSS=170`; la cámara sella
  171/172 **enmascaradas** en sus dos WBI — `tema-22-gic.md:31`, `tema-13:9-11`.
- **VERIFICADO (cámara):** PL310 de 16 vías / 32 KB / 512 KB con filtro `0x80000000-0xd0000000`;
  timers CXD4115 a 4 MHz (`CTRL 0x1031` free-run 2 MHz, ch5..8 = 1 MHz por CPU), hwtimer de 32
  bits ⇒ vuelta en 71,6 min, WDT a 500 ms — `tema-13:20-22`, `tema-10-relojes.md:52-53`.
- **VERIFICADO (cámara):** el RTC vive en el sub-micro; ranura A bytes 6..12 =
  `{status,yy,mon,día,h,m,s}` UTC, año 2000+yy; sin batería ≥10 min vuelve a 2014-01-01 —
  `tema-10:49`, `docs/capture/e26-r63-swd-efcs-on-off.md:35`.
- **Modelado:** `hw/arm/sony_a6000.c` (MPCore `0xF8000000`, GPIO, PMIC, sub-micro, CAIF),
  `hw/misc/arm_l2x0.c`, `hw/timer/cxd4115_timer.c`, `hw/dma/*` (AIF/MDMA/DMAC), `cxd90014_ddrc.c`
  (solo la parte que usa el código de sueño de IRAM).
- **Divergencias conocidas:** MMIO no decodificado devuelve 0 sin abortar (P1); latch genérico en
  los *regfile* (P2); LDEC «más rápido que la cámara», así que los timeouts no saltan (P4);
  temporizadores sobre `QEMU_CLOCK_VIRTUAL` sin icount (`-icount auto` no arranca) —
  `reports/emu-wbi-100/tema-19-estrictez.md`, `tema-59-alineacion-ram.md:57`.
- **NO_VERIFICADO:** TRM del Cortex-A5 (no está en el repo); si el SoC decodifica `0xF2A01000`;
  mapa de registros del MPCore.
- **Coste:** medio. **Dump:** sí (3 lecturas SWD).

## 2. NAND

- **VERIFICADO (modelo y cámara):** chip **1 die, 1 plano, 2048 bloques × 64 páginas de
  (4096 + 8) B** = 512 MiB lógicos; `max_bad=0x2E`; bloques de usuario `0x0c…0x7ff`;
  `hw/block/cxd90014_nand.c:40-48` (`NBLK 2048`, `PPB 64`, `PSZ 4096`, `XSZ 8`) y
  `reports/emu-wbi-100/tema-14-nand.md:56,64,71`.
- **VERIFICADO (cámara):** 30 ventanas `nflasha` en `partinf.conf` y en el sector 0; `/setting` =
  `nflasha2` (13 MB, vfat12); WBI = `nflasha5` (60 MB, tipo 2); Backup MPR = `nflasha4` (10 MB) —
  `tema-14:37-52`.
- **VERIFICADO (cámara):** la Backup NVRAM es `/setting/Backup.bin` (852 647 B) con `Backup.bak`,
  copiada a RAM por Loader3 — `tema-06-backup.md:21,60,152`.
- **VERIFICADO (cámara):** bloques malos de fábrica en dos lecturas SWD — lista
  `{0,1,2,3,4,5}` en PA `0xC0000C00` y contador 6 en SRAM ARM7 `0x3F08` — `tema-27-nand-huecos.md:13`.
- **VERIFICADO EN BYTES (este informe, §2.1):** el bloque `devinfo` de 13 palabras de la cámara es
  `0,0xc0000c00,6,1,0x1000,0x56,5,0x186a0,1,0,0,0,1`, leído en la WBI 4.11 en PA `0x4cff9f40`
  (`lld.ko` `.bss+0x9f40`). Las palabras 4 (`(die+1)·w4`), 1-2 (lista y contador de bloques malos)
  y 12 (umbral de ECC) son las que consume `lld.ko`; la geometría que ve MuMin sale de los
  registros del NANDC, **no** de aquí — `reports/emu-wbi-100/tema-71-nand-cierre.md:155-190`.
- **PARCIAL:** ECC por página: el modelo devuelve 0 (limpio) salvo `fallos=ecc:…`; el umbral real
  (palabra 12 = 1) hoy no tiene efecto porque nadie inyecta errores y el chip no los genera.
  Escritura interrumpida: **no medida** en cámara; el parche `114-nand-fiel.patch` la puede inyectar
  y está apagado por defecto.
- **Divergencias:** tres listas de bloques malos incoherentes entre sí (chip `{0..5}`, PA
  `0xC0000C00` con `0x10` y 7 entradas, contador 6) — `tema-71 §8 D1`; `mknand_synth` acaba en
  `0x1BAC0000` y el volcado lógico de la cámara mide `0x1D900000` (30,25 MiB sin representar) —
  `tema-71 §7 D9`.
- **Coste:** medio-alto. **Dump:** sí (`nand.g_dev+0xc8` y una NAND cruda con área extra).

### 2.1 Reconciliación del `devinfo` (111 frente a 112) — hecho

Medido en esta sesión sobre el volcado genuino `analysis/camera-dumps/20261128-411-wbi1`
(8 partes `part0*.bin`, 62 914 560 B, `sha256sum -c SHA256SUMS` **OK**) descomprimido con
`scripts/wbi/snapram.py` (970 secciones):

```
PA 0x4cff9f40 (= lld.ko .bss+0x9f40, cabecera VA 0x8cff9f40)
00000000 c0000c00 00000006 00000001 00001000 00000056 00000005 000186a0
00000001 00000000 00000000 00000000 00000001
```

- Ese bloque es **exactamente** el que pone `111-nand-devinfo-camara.patch`. La afirmación de su
  comentario («VA 0x3f018b78») es imprecisa (la dirección buena es `lld .bss+0x9f40`), pero los
  **valores son los de la cámara**.
- Los valores antiguos del emulador (`0x800, 0x2e, 0xc350, 0, 4`) **no aparecen en ninguna sección**
  de esa WBI: la búsqueda del patrón completo de 13 palabras y de las sub-tuplas
  `{0x800,0x2e}`, `{0xc350,0}` y `{0x1000,0x56}` da negativo en las 970 secciones. La justificación
  de `112-nand-devinfo-escalera.patch` («la WBI genuina guarda exactamente estas») es **FALSA**.
- La justificación del propio `111` («la palabra 4 contradecía la página de 4096 B del modelo»)
  también es **FALSA**: la palabra 4 es la cota de bloques por die, no el tamaño de página
  (`tema-71 §6.3`).

**Acción tomada:** `111` pasa a llevar los bytes de la cámara con el comentario corregido y una
palanca de bisección (`A6K_DEVINFO=a,b,…`, 13 u32); `112` se retira de `orden.txt` y del árbol.
Con el árbol así, el arranque en frío de una NAND de fábrica da **el mismo resultado con los dos
juegos de valores** (medido: dos arranques de 200 s, `qemu.log` idénticos salvo el `devinfo`), es
decir que el «con 111 la NAND no arranca» del bisecado del 05-12 **no** se reproduce en frío: el
frío muere más tarde y por otra causa (§12). El sello de la escalera con los bytes de la cámara se
comprueba con la regresión `tests/emu/test_devinfo_escalera.py` (opt-in, ver §13).

## 3. Sistemas de archivos

- **VERIFICADO (cámara):** 8 puntos de montaje en frío (`/proc`, `/rootfs`, `/usr`, `/tmp`,
  `/system`, `/setting`, `/log`, `/lens`), 38 `insmod` y `pivot_root` —
  `reports/film-pb-1-sub-arranque-wbi-20261128.md:20-21`.
- **VERIFICADO (cámara):** `/tmp` es **vfat de 5 MB en `nflasha10`**, no tmpfs, y solo existe tras
  `/sbin/init`; en caliente es lo que quedó en RAM — `ib.:251`.
- **VERIFICADO (cámara):** `/rootfs` = ext2 de `nflasha7` con `pivot_root`/`chroot`; `/usr` =
  ext2→cramfs→vfat sobre `nflasha15` — `ib.:74-76,160,222`.
- **VERIFICADO (cámara):** `/setting` = vfat12 con 830 clústeres (496 usados, 334 libres),
  reproducida con geometría `mkdosfs` exacta — `tema-14:39`, `tema-27:20`.
- **INFERENCIA:** `/system` se describe como «vfat sobre `nflasha3`» pero `nflasha3` es TPZL/LZPT:
  se refiere al dispositivo **descomprimido**, no al crudo; no está reconciliado en ningún informe.
- **AUSENTE:** no hay UBI ni YAFFS en ninguna evidencia (FAT/ext2/cramfs/TPZL); no hay journal,
  replay ni fsck en el modelo, y la NAND sintética se genera con `mkdosfs` del anfitrión.
- **NO_VERIFICADO:** opciones de montaje reales, `MEDIAPRO.XML`/`STATUS.BIN`, y el árbol completo de
  `/setting` en producción.
- **Coste:** bajo-medio. **Dump:** no para el formato; sí para `/setting`.

## 4. SD

- **VERIFICADO (cámara):** SDHC **FAT32 sin tabla de particiones** (superfloppy), con
  `DCIM/100MSDCF`, `PRIVATE/M4ROOT/CLIP`, `PRIVATE/AVCHD` — `docs/gui/g22-avcam-puente.md:153,553`.
- **VERIFICADO (cámara):** nombre de foto `DCIM/100MSDCF/DSC%05d.ARW`, carpetas `NNNMSDCF` —
  `analysis/s87_storage/storage_filesystem.md:28,36`.
- **VERIFICADO (cámara):** la cámara clasifica la tarjeta (`SDSC/SDHC/SDXC` → Fsys
  `0x8400/0x8401/0x8402`) y con FS ≠ exFAT inhibe XAVC S (factor `0x20000`); FAT32 = 3, exFAT = 4 —
  `g22-avcam-puente.md:426-427`, `docs/gui/g79-xavcs-sin-restriccion-de-tarjeta.md:7-16`.
- **INFERENCIA:** velocidad = campo `+0x24` en MB/s con umbrales `≤0x4f`→`0x40000` y
  `≤0x27`→`0x80000`; el arnés emite `0x50` por elección, no medido en tarjeta real.
- **AUSENTE:** la escritura de foto y vídeo **no la hace el firmware**: la hace el anfitrión
  (`capture.py`: 1536×1024 JPEG q92 con EXIF mínimo) y la ruta de captura del firmware no produce
  imagen (`docs/gui/g22-emulador-uso.md:39`). `AVF_INFO` son cinco ficheros de 0 B; no hay clips
  XAVC S ni sidecars (`docs/gui/g22-reproduccion-sd.md:33-42`).
- **Divergencia medida:** la máquina completa crea la SD con **MBR + FAT32 en 4 MiB** (`mksd.py` vía
  `completa.py:243`) mientras el arnés `-M virt` usa superfloppy; la tarjeta real es superfloppy.
  Además la clase vista por el invitado sale `0x8400` y la cámara dará `0x8401` en SDHC.
- **Coste:** alto para la escritura por firmware, bajo para particionado/clase/nombres.
  **Dump:** sí (sector 0 de una tarjeta formateada en cámara, `+0x24`, y un par
  `MP4 + AVF_INFO/AVIN0001.INP`).

## 5. Sensor e ISP

- **VERIFICADO (cámara):** IMX210 6000×4000 a 14,98 Hz (66,8 ms); modos de vídeo 1996×1124 a
  50/59,94 Hz — `docs/capture/imx210-video-readout.md:57`.
- **VERIFICADO (cámara):** tres estados de obturador medidos: mecánico `(+0x210,+0x238)=(1,0)`,
  EFCS `(0,0)`, Silent `(1,1)` — `docs/gui/g22a-tres-estados-obturador.md:20`.
- **VERIFICADO (cámara):** el grano se ejecuta **en la cámara, por software, sobre el JPEG**
  (+5 / +26…97 / +80…248 % de tamaño; 7,78 B de media) — `reports/grano-f3-cadena-20261203.md:169`.
- **VERIFICADO (cámara):** Film = LUT 3D 5×9×9 en el ISP + curva 1D de 1024 puntos; 38 looks a
  0,616 ΔE2000 — `docs/gui/g121-fidelidad-mecanismos.md:11`, `knowledge/CURRENT.md:1`.
- **AUSENTE en el emulador:** `av-cam` ve hardware inventado («sin sensor, ISP ni mecánica»: MMIO a
  cero salvo `mmio_reglas.json`) — `docs/gui/g22-avcam-puente.md:41`. La foto es el fotograma del
  sensor emulado a 1536×1024 JPEG q92 y **no se escribe ARW**; el clip lo graba ffmpeg.
- **INFERENCIA:** ISP modelado en software con ΔE76 medio 4,8 en 33 ARW reales (saturados 7,1),
  criterio <5 **no** cumplido — `docs/gui/g23-isp-bionz-emulado.md:69`; la etapa 7
  (YCbCr/rango/ruido/nitidez) es `NO_VERIFICADO` y la cámara lleva NR y realce que el modelo no tiene.
- **NO_VERIFICADO:** Min.SS (F5) no se puede resolver: sin objetivo con diafragma la AE no corre y
  ninguna de las dos puertas se ejecuta en 90 s — `docs/PENDIENTES.md:1156`. Ráfaga: solo hay fases
  de la máquina de 49 estados; no hay modelo. Falta la base en ejecución del bloque de color
  (`0x437a4450`) — `g23:61`.
- **Coste: ALTO.** Es hardware fijo: lo que falta son parámetros de ejecución o una carta de color.
  **Dump:** sí (traza del bloque de color, carta de color, tabla `r5`).

## 6. Vídeo

- **VERIFICADO (cámara):** el codificador `ExCodecEncMp4` **no** tiene 3840×2160; sí 1920×1080
  25p/50p, 1440×1080, 1280×720, 640×480 y 800×480 200p — `docs/gui/g77-4k-interno.md:9`.
- **VERIFICADO (cámara):** XAVC S exige exFAT y clase SDXC; MP4 y AVCHD graban en FAT32 —
  `docs/gui/g79-xavcs-sin-restriccion-de-tarjeta.md:6`.
- **VERIFICADO (cámara):** al grabar, el sensor pasa a 1996×1124 — `docs/gui/g112-opengate-video-3-2.md:16`.
- **AUSENTE:** nada del codificador está modelado; el clip lo graba ffmpeg en el anfitrión (H.264
  MP4, **sin audio**, sin XML ni base de datos) — `scripts/gui/harness/captura.py:6,28`. La cadena
  de grabación del firmware no corre (`docs/PENDIENTES.md:415`).
- **INFERENCIA:** «XAVC S 50 Mbps ≈ 11 min en FAT32» es estimación, no medida.
- **Coste:** alto en codificador (no hay ruta 4K ni forma de medirla), medio en contenedor, bajo en
  audio. **Dump:** sí (audio de un clip real, cabecera/XML de un XAVC S, reparto DMM al grabar).

## 7. Pantalla / EVF / LCD

- **VERIFICADO (cámara):** la pantalla no es un framebuffer plano; `/dev/fb0` solo existe dentro de
  `libObj` y la GPU es DMP (`/dev/dmpgles2`) con tabla de 0x320 trabajos de 0x8c B —
  `docs/gui/g22-arnes-ui-qemu.md:108,199`.
- **VERIFICADO (modelo):** la copia `0x4401` lleva el búfer de color `0xb4000000` a la pantalla y su
  volcado tras abrir el menú es idéntico a `gpu_raster.py` — `ib.:465`.
- **Modelado en la máquina completa:** `hw/display/a6k_fbview.c` presenta en una consola de QEMU un
  búfer físico del invitado (por defecto `0x8F758000,640,480,1280,rgb565`, capas con alfa). Es una
  **vista de depuración**: no tiene MMIO y el firmware no puede saber que existe. El **controlador
  de display (VDF scan-out) no está modelado** — lo dice su propia cabecera
  (`qemu/hw/display/a6k_fbview.c:3-8`).
- **Consecuencia para el arnés:** las capturas (`Sesion.captura` → `screendump` → PNG) ya son
  lectura directa del búfer, no una invención; el OCR solo interpreta píxeles. `camara.py` ya tiene
  `fila_resaltada`/`pestana_resaltada` por píxeles, sin OCR: la fila por su banda naranja y la pestaña
  por el **marco claro** de la celda activa (medido el 06-12 en el menú del 4.28: x=319/419 para
  aplicaciones, 419/519 para reproducción; la barra naranja de debajo del número subraya la *página*,
  no la pestaña). Golden: `tests/emu/data/ui-menu-pestana-{3,4}.png`.
- **AUSENTE:** visor/EVF y sensor de ojo (`KEY_TACT_FINDER`, `SLIKEY_EVF_OPEN/CLOSE`) —
  `docs/gui/g22-funciones-identicas.md:28`.
- **NO_VERIFICADO:** resolución y color reales del LCD y del visor (no hay captura del panel).
- **Coste:** bajo para OSD/texto, alto para el visor. **Dump:** no para OSD; sí para el visor.

## 8. Entradas

- **VERIFICADO (cámara):** tabla física del driver (`InfraInput`, 512 × 0x30 B, firma `0x2159454b`)
  y clave+índice de 11 botones (`S1 0x1f1/0x1b`, `S2 0xa7/0xe`, `MOVIE 0x1f0/0x1a`,
  `Fn 0x70a1/0x95`, `MENU 0x1ab/0x11`, dial superior `0x10000014/0x1e4`, rueda `0x10000015/0x1e5`,
  dial de modos `0x7025/0x27`) — `docs/gui/g22-t7-mapa-teclas.md:82-96`.
- **VERIFICADO (cámara):** traducción evento↔tecla de app: 61 pares en `libScalarDaemon 0x1cb50c`
  (7/7 medidos cuadran) — `ib.:4,13-21`.
- **VERIFICADO (cámara):** INTRO no tiene tecla propia; el único ENTER es el de CEC/HDMI
  (`0xe000000`) — `ib.:20`.
- **Modelado:** botonera completa en el arnés de UI, palanca ON/OFF (`a6k_power_lever`, factor 7) y
  micro `CAkey1` en la máquina completa, diales por `hw/misc/cxd90014_jog.c`.
- **AUSENTE:** la tecla S1 llega a la cola pero no dispara: el manejador `0x67c2cc` de
  `ModelStillRec` la rechaza por `[this+0xb2c]=0` — `docs/gui/g75-arnes-e2e-objetivos.md:105-125`.
- **NO_VERIFICADO:** número de cada muesca del dial de modos y formato de `w2`; la tecla de encendido
  no se expone (apagaría la UI emulada).
- **Coste:** medio (no es teclado: es el evento `0x3100:0x7501` que av-cam nunca emite).
  **Dump:** sí (muescas del dial de modos).

## 9. Periféricos

- **USB — VERIFICADO (cámara y modelo):** `idProduct 03e2/0336/0994`; camino completo medido
  (mass storage → `SWITCH_MODE` → actualizador → Darwin) y `0x1043/0x1063` reproducidos en el mismo
  sitio que la cámara — `reports/emu-wbi-100/tema-18-usb-darwin.md:10-30,124-150`,
  `analysis/emu-escalera-20261129/README.md:21`. El parche `118` añade CRC y estado `Upd` reales.
- **Batería/térmica — VERIFICADO (cámara):** el dato térmico sale de la ranura A del sub-micro
  (`+0x3A` caja = `0x0263`, `+0x3E` batería = `0x6d`) y el factor 19 lo decide `upm` (único
  `mov r2,#0x13` en `0x71c`) — `tema-03-termicos.md:42-66,162`. Tras el injerto, 13 palabras de
  batería de `upm.ko:.data` idénticas a la cámara; quedan 4 distintas — `tema-02-bateria-ib.md:52-104`.
- **Térmica — DIVERGENCIA:** en el emulador la térmica **no dispara**: la 4.20 sellada en el PC lee
  caja 637 → nivel 2, nunca 19 — `tema-38-termica-medida.md:15`.
- **Lente — VERIFICADO (cámara):** trama `F0`+longitud u16+commtype+payload+cksum+`0x55`; la orden
  de paso de enfoque es el comando `0x1D` con paso s16, emitida por av-cam en `0x43adb17a` —
  `analysis/s66/lens_fwupdate_dsp.md:138`, `docs/gui/g57-focus-bracket.md:14,16`. El modelo
  (`hw/misc/cxd90014_lens.c`, HLE) sella la trama y la vuelca con `A6K_LENS_LOG=1` (parche `152`).
- **AUSENTE:** **flash/destello** no tiene modelo ni opción `-M` (solo figura en el inventario);
  los estados de error de objetivo (`241/253/255`) no son alcanzables (con `ekit` siempre contesta);
  los chequeos de enlace de lente y NFC solo avisan (`LOG_GUEST_ERROR`); **no hay I2C**, así que
  acelerómetro/magnetómetro/brújula no pueden sondear.
- **Coste:** medio-alto. **Dump:** sí (curva caja/temperatura que cruza 424, error de objetivo).

## 10. Android / userland

- **VERIFICADO (cámara):** kernel 3.0.27 (`vermagic 3.0.27_nl-rt106`), 19 librerías de
  `/system/lib` enlazan `libosal_uipc.so` — `docs/gui/g22-t6-apps-pmca.md:14`.
- **VERIFICADO (cámara):** `s_start_android.sh` de fábrica monta tmpfs `/android`, descomprime
  `ramdisk.img`, monta ext2 `dnflasha16` y vfat `nflasha17`, `insmod usbg_adb.ko`, cgroup 113 MiB y
  `chroot /android /init` con `taskset 0x8` — `analysis/gui/g01-inventory.json:2160`.
- **VERIFICADO (cámara):** no hay `head` ni `tr`; el `grep` 1.13.4 no tiene `-x` — `docs/STATE.md:11`.
- **VERIFICADO (cámara y modelo):** los dos vigilantes del CFW (de-squeeze y grano) se lanzan con
  `( trap '' HUP; exec /bin/sh … ) &` desde `s_start_android.sh`, probados en `chroot` con el busybox
  real — `docs/STATE.md:5,17`.
- **AUSENTE:** `osal_uipc` entre procesos no existe (`uipc_stub` responde `0x80000010` y el `mmap`;
  con `gralloc.diadem` system_server muere por `BufferManager`) — `g22-t6:17`,
  `docs/gui/g22-osal-uipc-spec.md:56`. En frío el invitado no monta `/usr`, así que no hay
  `s_start_android.sh`, ni Android, ni shell, ni clip — `docs/STATE.md:36`.
- **Coste:** alto por `osal_uipc`, bajo para módulos y `/dev/uipc`. **Dump:** sí (`BufferManager`,
  `OpenUnit`/`CloseUnit`).

## 11. Actualizador y arranque

- **VERIFICADO (cámara):** `lld` copia 13 palabras u32 en PA `0x3F00`
  (`boss_lld_direct_get_dev_info_save_sram`); ver §2.1 — `tema-71-nand-cierre.md:155-176`.
- **VERIFICADO (cámara):** batería con la palanca en OFF → Loader2/Loader3 ~0,87 s y se apaga sola;
  interruptor → **un solo** arranque continuo hasta el bucle de LED (`BootMode 11`) en ~2,7 s —
  `docs/capture/e26-r49-cierre-recuperacion-326.md:56-59`.
- **VERIFICADO (cámara):** los 7-8 registros `L:` de Loader3 y sus valores en 31 capturas
  (`KEY_E/KEY_L/RMEM/HIC/R_REQ/H-C`, `IC#7 00.46/00.78`, `DATE#` 1⇔MODE#12) — `tema-07-loader3.md:48-77`.
- **VERIFICADO (cámara):** la WBI es una escalera de 4 arranques (`prof` → perfilado → `WBI0` →
  `WBI1`, vectores `0x800523a4/ac/b4/bc`) y la puerta `MODE#12` es PMIC `+0x14` bit 6 == 0 —
  `docs/PENDIENTES.md:984`, `tema-16-pmic.md:82`.
- **VERIFICADO (bytes):** apagado de fábrica `{0x27,0x1c,0x20}` (`COLDOFF`) frente a
  `{7,0x1b,0x1f}` del CFW — `reports/film-pb-1-wbi-escalera-ssbi-20261128.md:89-99`.
- **VERIFICADO (bytes):** FDAT cifrado y no firmado; guard = CRC + modelo + región + versión
  estrictamente mayor; `modeType` en `0x10` — `docs/capture/custom-fw-recovery-and-install.md:9-20`.
- **VERIFICADO (modelo):** instala `.dat` por USB como la cámara (100 % `Done`) y la WBI sellada en
  el PC sale igual a la de la cámara en `audita_wbi` (0 fallos) — `knowledge/CURRENT.md:17-19`.
- **VERIFICADO (cámara, 05-12):** la línea de órdenes del núcleo de la cámara trae
  `xrstreq=1 wdt.mode=1 warm.mode=2 warm.tmo=50000 warm.ignore_drop=1 pm.resume=0x80021054
  pm.sus_error=0x80021060` (en el `dmesg` de los volcados de `analysis/camera-dumps/`): el camino
  cálido está armado en la cámara y las direcciones de `resume`/`sus_error` son las que usa el modelo.
  `xrstreq=1` deja `MISC_RSTREQ_EN` (0x10) escrito en `0xF2915044` al arrancar (`core.c:276-296`) y el
  reinicio escribe después `0x11`; el modelo dispara con ver `0x11` sin exigir el `0x10` previo, y como
  el invitado siempre lo escribe antes, lo observable no cambia (**NO_VERIFICADO** que la cámara exija el
  `EN` para reiniciar).
- **AUSENTE:** `-201` (Loader2, `Load LDR3`) no es provocable porque el sustituto no carga un
  Loader3 real (es HLE); la cadena de `L: check POWER[KEY_E#…]` vive en INFO 6, no adquirido.
- **Coste:** medio. **Dump:** no para el `devinfo`; sí para bloques malos de fábrica y capacidad útil.

## 12. Estado del arranque en frío y de la escalera (medido hoy)

### 12.1 El reloj: la diferencia entre arrancar y apagarse

Provisionada la NAND **de fábrica** del volcado (`nand-20261020/dev_nflasha.bin`) y arrancada con
`Sesion` (que desde esta sesión usa `rtc-lost=on`, el estado real de un frío con la pila fuera):

| reloj | klog | anillo de boottime | final |
|---|---|---|---|
| `rtc-lost=off` | 0 líneas | `add_off_factor: 0x13` → `0x1d` + `setting SUS_ERROR` | `sub-micro power off (factor 29)` a ~13 s de invitado |
| `rtc-lost=on` | **359-418 líneas**, `init (1)` | `L: Kernel Jump[MODE#12]`, `profile_init()` | corre; no se apaga |

- La cadena de la primera fila **coincide línea a línea** con la que la cámara real hizo con el CFW
  4.20 (`analysis/camera-dumps/20261130-420-instalacion/lectura/0001-211628/bt.txt`, CAM-418), así
  que era un **estado de partida**, no un fallo del modelo: el udate tomaba la hora del sub-micro
  emulado en vez del traspaso `0x800210E4 = 1`.
- `rtc-lost=on` es lo que ya usaba `completa.escalera()` y lo que exige la WBI sellada en el PC igual
  a la de la cámara (`knowledge/CURRENT.md:17-19`). Ahora es el defecto de `Sesion` y del CLI
  `arrancar`, y lo vigila `tests/emu/test_arranque_frio.py` (opt-in `A6000_FRIO=1`).
- **El `devinfo` no cambia nada aquí:** las dos variantes (bytes de la cámara y valores viejos del
  emulador) llegan a `init (1)` sobre la misma NAND (`runs/BIS/camara/klog.txt` 362 líneas,
  `runs/BIS/viejos/klog.txt` 418). Evidencia: `runs/BIS/bisecado.json`.

### 12.2 La escalera BIS no sella: se queda en el perfilado

Con la NAND del CFW (`cfw428-listo2`, 4.28) y el `devinfo` de la cámara, la escalera **sí arranca**:

```
L: Kernel Jump[MODE#12 NR_RES#0]     ← peldaño 0 de la BIS
0: profile_init()
0: ssboot_basic_optimizer_init_module
[    0.884123] Set MinDrv: b-252
[    0.888843] init (1): /proc/1/oom_adj is deprecated
```

`init` corre y después el anillo de klog **deja de crecer**: 359 líneas a los 30 s y las mismas a los
720 s (`runs/ESC-larga/progreso.json`, 12 muestras planas). El invitado **no está girando**: con
`info registers` del monitor, CPU0 queda en `R15 = 0x40049e9c`, que es exactamente el PC que la
cámara real dejó en `analysis/camera-dumps/20261107-swd-339-pantalla-negra/estado-cpu.txt` (línea 1),
donde `mem@pc = e1a0f00e` = `mov pc, lr`, la rutina de reposo del kernel con el kernel vivo
(`docs/gui/g09-silent-a6300-menu.md:212`). Es decir: **el bloqueo es de userland**, no del kernel ni
del modelo de CPU. La traza comparable queda en `tests/emu/test_arranque_frio.py`
(`test_la_escalera_se_queda_en_reposo_y_no_en_un_bucle`, opt-in) y en `Sesion.pc()`. En 22 min de `completa.py escalera` no llega a
`SSBI Create Completed!`, así que **no sella**. Lo que falta es el peldaño de perfilado, y ahí entran
las medidas de temperatura (D-05) y la máquina de 49 estados que el modelo no tiene.
Evidencia: `runs/ESC-dev-cam/qemu.log` (registro de QEMU) y `runs/ESC-larga/progreso.json`.

**Medido otra vez el 05-12-2026 con el paquete del CFW provisionado (no solo con la escalera) y con
números en vez de impresiones** (`runs/d12-traza2/muestras.json`): 359 líneas de klog a los 20 s y las
mismas 359 a los 220 s; CPU0 en `0x40049e9c` en las 12 muestras; la traza de la máquina
(`-M sony-a6000,trazas=…`) **no anota ni un MMIO ni un evento** después del `reset_soc peticion=0x11`
de t=2 s → el invitado no está esperando a ningún dispositivo que el modelo tenga que contestar; y
**sin tarjeta SD el resultado es idéntico** (`runs/d12-variantes/noC2-sin-sd`), así que no es la SD.
Con la NAND **de fábrica** el mismo modelo pasa de init y a los 13,5 s entra en el reposo de la cámara
(`Freezing user space processes …`, `runs/d12-variantes/fabrica-con-sd`), pero por la **reanudación**
(su primera línea es `WARMBOOT`, la WBI sellada), no en frío: el modelo **sí** corre userland, lo que
nunca se ha visto es un **frío** que llegue a userland, ni con el paquete del CFW ni con la NAND de
fábrica. Eso apunta a que el frío del emulador se queda en `init` y que el camino que funciona hoy
—como en la cámara— es sellar la WBI (EMU-FID-ESCALERA). La cámara real, justo después de
`init (1)`, escribe `init: cannot find '/system/etc/install-recovery.sh'` un segundo más tarde y sigue
(`analysis/camera-dumps/20261109-swd-360/klog.txt:29182-29223`); en el emulador esa línea no llega.
La cáscara del invitado (`A6K_SHELL`) tampoco responde (`runs/d12-shell`), así que no es que init esté
vivo y solo falte el log. **Y el invitado no está dormido**: con `-d int`, en 160 s hay 67 236 IRQ y 2 898 SVC
(los timers llegan), pero el userland entra en un **bucle de abortos** —4 849 Prefetch Abort y 8 412 Data Abort
desde EL0, `IFSR`/`DFSR = 0x17` = **fallo de traducción de página** (FS[4]=0, FS[3:0]=7; ‹aborto externo en el walk› era una lectura mía equivocada, corregida con `A6K_PTW_LOG`) y los mismos ~80 PC repitiéndose 80 veces—
(`runs/d12-int/int.log`). Con `-trace enable=cxd_nand_*` la NAND solo se toca para cargar el kernel (747 líneas,
52 lecturas) frente al arranque de fábrica que reanuda (16 402 líneas, 1 246 lecturas): después del kernel no se
lee NAND, así que **el primer paso que falla es de memoria/paginación, no de almacenamiento**. Y no es del CFW:
una NAND de fábrica 3.21 sin rastro del paquete hace lo mismo (`runs/d12-int-base`: 65 551 IRQ, 2 889 SVC, 4 131
prefetch, 7 318 data). Es **D-12**, el bloqueante número uno de la aceptación: mientras la máquina
completa no llegue a la pantalla de disparo con una NAND del CFW, `scripts/emu/aceptar.py` marca `ui`
en rojo y las funciones en `BLOQUEADO` en vez de dar un verde que no significa nada.

**Matizado el 05-12-2026 (segunda lectura de los mismos logs): con la NAND de fábrica se llega a la UI y al
menú, pero por la reanudación de la WBI, no por el frío.** Los tres runs que muestran pantalla
(`runs/pantalla`, `runs/ui`, `runs/ui2`) arrancan con `LD3: Load Image WBI1 MODE#11 (RMEM lost)`
(`runs/pantalla/qemu.log:8`), o sea el camino de reanudación del *loader*; `runs/base-hoy` —misma NAND de
fábrica, **misma** línea `LD3 WBI1`— suspende a los 13,2 s y se apaga en frío (`next 0x21, sus_error 1`).
Así que el mismo camino de arranque unas veces pinta y otras se apaga: **qué decide una cosa y la otra
está `NO_VERIFICADO`** y es la pista más barata para D-17 (no es «frío contra caliente»). El frío de
verdad, el `stage 2` del *loader* (`runs/dev-viejo/vm/qemu.log:12`), solo se ha visto con el núcleo del
actualizador.

**Lo medido antes sigue en pie para el contenido:**
Una copia de `base.nand` con `rtc-lost=on` muestra a los 100 s el diálogo de primera vez
**«Ajustar área/fecha/hora.»** (`runs/pantalla/pantalla.png`: 640×480, 134 colores, **no** negra), después
el aviso de PlayMemories (`runs/ui/2-tras-cancelar.png`) y, con cuatro `ret`, el menú **«Ajuste fecha/hora»**
(`runs/ui2/3-pantalla.png`). El invitado programa la pantalla (`cxd90014_hdmi_write` ×4) y el pipeline de
imagen corre (`cxd_campig_sg_start` 2 771 eventos). Así que **userland, UI, menús y teclas funcionan en el
frío con la NAND de fábrica**; lo que se queda tras `init (1)` es el frío con las NAND **provisionadas del
CFW**, que es por donde sigue abierta D-12 (apunta al `/usr`/`/system` del paquete, no al modelo).
La medida que engañaba era el anillo klog: **deja de escribirse a los 3,4 s** (`Restarting tasks ... done.`,
107 líneas estables) y el *userland* sigue en otra área, `0x83430000`, leída con `Sesion.ulog()`
(`runs/frio-tex/83430000.bin`: `[00065.337] [CAMERA_MAIN_SYNC]: VD_Sequence …`, `[CLK_CTRL]`,
`[CAMERA_MAIN_IM]`, `[ViewRootPowerSw]`). El invitado no está colgado: 127 228 IRQ y 72 019 SVC en
`runs/frio-int`, y 268 palabras cambiando en 3 s en 16 ventanas de 256 KiB de los primeros 64 MiB
(`runs/frio-mem2`; el contador de `0x83438008` sube a ~250 Hz). `pExpModeLCD is NULL` y
`osd_pin send failed` **también los escribe la cámara** (`20261128-410-arranque/ring.txt:47-52`), así que no
son divergencia; `GetImagerTemperature` cada segundo sí es candidata (0 apariciones en las capturas de la
cámara). Y el «unknown partition table» queda descartado: solo sale con las NAND del CFW y el emulador
imprime la tabla cuando la NAND está bien (`analysis/emu-wbi-100/tema-31/klog-final.txt:174`).

**Atajo descartado con bytes (D-13).** Para no esperar al sellado se probó meter el paquete 4.28 en el volcado
3.21 **conservando** la cabecera `invl` de la WBI sellada de la cámara (`runs/abi.nand`, programada en 15 s):
reanuda (`LD3: Load Image WBI1 MODE#11`) y el userland arranca (128 mensajes de ulog), pero a los 3,5 s el núcleo
hace `Oops: 5` con `PC is at 0x43fb8f04` y `Code: 2020 2020 a0a0 a0a0 (5a5a) 5a5a` — ejecutando datos, la tabla que
el DMAC copia al RC — y a los ~49 s el invitado se para con la pantalla negra; el control con la NAND de fábrica da
134 colores y 239 s de userland (`runs/ab-fabrica`). Es un estado imposible en la cámara (RAM 3.21 + código 4.28),
así que **el CFW necesita sellar su propia WBI**: el único camino vivo es EMU-FID-ESCALERA.

### 12.3 Lo que sigue siendo divergencia de este arranque

Las líneas `L:` del sustituto de Loader3 no son las de la cámara: `KEY_L#21 RMEM#FFFFFFFF R_REQ#1`
frente a `KEY_L#801 RMEM#0 R_REQ#0`, `IC#7 VER.B#00.70 C#00.120` frente a `00.46/00.78`, y escribe
`L: log escape` donde la cámara no (D-03, EMU-FID-L3-LINEA).

## 13. Cómo se reproduce (comandos)

```bash
# árbol propio del emulador (reflink: 0 B exclusivos) y compilación de la pila de 28 parches
mkdir -p ~/.cache/a6000-emu/emu-fidelidad
cp --reflink=always -a ~/.cache/a6000-emu/completo/a6000-qemu ~/.cache/a6000-emu/emu-fidelidad/
A6000_COMPLETO=~/.cache/a6000-emu/emu-fidelidad bash scripts/emu/montar.sh

# NAND de fábrica provisionada (15 s) y arranque en frío (200 s)
M=~/Documents/a6000/sony-a6000-electronic-shutter
export A6000_COMPLETO=~/.cache/a6000-emu/emu-fidelidad A6000_DUMP=$M/analysis/camera-dumps/nand-20261020/dev_nflasha.bin
.venv/bin/python scripts/emu/completa.py nand - $A6000_COMPLETO/runs/base.nand --dump $A6000_DUMP
.venv/bin/python scripts/emu/completa.py arrancar $A6000_COMPLETO/runs/base.nand $A6000_COMPLETO/runs/A --segundos 200
```

Probar un cambio **sin** construir ni sellar un `.dat` (fase 3): `scripts/emu/emu.py inject` escribe
un `firmware.tar`/`firmware_packed.dat` sobre una NAND en menos de un segundo y `hashes` da el
SHA-256 por partición. La equivalencia con el `.dat` instalado está probada contra la cámara: el
miembro `nflasha3` del paquete oficial 3.21 es byte a byte el prefijo de `dev_nflasha3.bin` del
volcado real (`tests/emu/test_inject.py`). Guía: [`docs/emu/README.md`](../emu/README.md).

El `devinfo` de la cámara se re-deriva del volcado con:

```bash
.venv/bin/python - <<'PY'
import sys, struct; sys.path[:0]=['scripts','scripts/wbi']
from pathlib import Path; import snapram
r = snapram.Ram(Path('analysis/camera-dumps/20261128-411-wbi1/part00.bin'))  # o el fichero unido
a = next(r.finds(struct.pack('<4I', 0, 0xc0000c00, 6, 1)))
print(hex(a), [hex(x) for x in struct.unpack('<13I', r.read(a, 52))])
PY
```

## 14. Divergencias y prioridad de cierre

El registro vivo está en [`docs/emu/DIVERGENCIAS.md`](../emu/DIVERGENCIAS.md). Por valor para el
desarrollo del CFW:

1. **D-01 frío se apaga** (§12) — no es divergencia (reproduce la cadena de la cámara), pero
   bloquea toda prueba que parta de NAND de fábrica: hace falta un estado de partida sano.
2. **D-02 `devinfo`** (§2.1) — resuelto en bytes; falta el sello con los valores de la cámara.
3. **D-03 líneas `L:` de Loader3** (§12) — `RMEM`, `R_REQ` y la versión del PMIC no son las de la cámara.
4. **D-04 SD con MBR y clase `0x8400`** (§4) — cambia lo que el firmware ve de la tarjeta.
5. **D-05 térmica que no dispara** (§9) — hoy no reproduce el `0x13` de la cámara.
6. **D-06 MMIO sin decodificar = 0 y relojes sin icount** (§1) — un registro mal leído se comporta
   como bueno y los tiempos no son comparables con la cámara.

Lo que sigue sin poder probarse sin la cámara está en
[`docs/emu/PENDIENTES-CAMARA.md`](../emu/PENDIENTES-CAMARA.md).

## 15. Informe final (05-12-2026)

### 15.1 Qué es fiel, con qué evidencia

| Subsistema | Qué es fiel | Evidencia |
|---|---|---|
| `devinfo` NAND (13 palabras) | Los bytes son los de la cámara: PA `0x4cff9f40` de la WBI 4.11 sellada | `tests/emu/test_devinfo_camara.py` (6 pruebas: array del parche, re-derivación del volcado, ningún parche lo revierte) |
| Arranque en frío | Con la pila fuera (`rtc-lost=on`) llega a `init (1)` y **no** se apaga; con el reloj emulado reproduce la cadena térmica real hasta `power off` | `tests/emu/test_arranque_frio.py`, `runs/reg1/{bt,klog}.txt`, `analysis/camera-dumps/20261130-420-instalacion/…/bt.txt` |
| PC de reposo | CPU0 en `0x40049e9c` (`mov pc, lr`), el mismo que la cámara en pantalla negra | `Sesion.pc()`, `analysis/camera-dumps/20261107-swd-339-pantalla-negra/estado-cpu.txt` |
| Instalación de un paquete | `emu inject` deja el mismo contenido que el `.dat`: el miembro oficial 3.21 es prefijo byte a byte de la partición del volcado real | `tests/emu/test_inject.py`, `scripts/emu/emu.py inject` |
| Estado de la cámara sin OCR | Firma del framebuffer, fila resaltada (banda naranja) y **pestaña activa por el marco claro de su celda**, 10 ids del Backup leídos de la RAM, contador de la SD, klog y PC | `scripts/emu/camara.py:estado()`, golden `tests/emu/data/ui-menu-pestana-{3,4}.png` + `ui-disparo-428.png` en `tests/emu/test_camara.py`, `docs/PENDIENTES.md` EMU-FID-ACEP-SIN-OCR |
| Líneas `L:` de Loader3 | **Todas** las que escribe el emulador existen tal cual en alguna captura de la cámara (`KEY_L#201 RMEM#0 R_REQ#0 H/C#0`, `IC#7 VER.B#00.46 C#00.78`, `BACKUP[FILE#1 RST#0 ERR#0-0] DATE[1] DDR[0]`) | `tests/emu/test_lineas_loader3.py` (`A6000_FRIO=1`), verde |
| OpenGate (bytes) | La pila del 4.28 con `og`, en el orden del constructor, conserva los dos ganchos y las dos cuevas | `tests/gui/test_og_pila_bytes.py`, verde |
| Mapa de memoria | El invitado ve lo mismo que la cámara: `Memory: 256MB 576MB = 832MB total` y los mismos `memplug` en `0x90000000…` | `tests/emu/test_lineas_loader3.py::test_el_mapa_de_memoria_es_el_de_la_camara` (verde, mismo arranque que las líneas `L:`) |
| Userland y UI tras reanudar la WBI | Con NAND de fábrica (`LD3 WBI1 MODE#11`) el invitado pinta el diálogo de primera vez y navega el menú (`runs/pantalla/pantalla.png`, `runs/ui2/3-pantalla.png`); el ulog del userland va por `[00065.337] [CAMERA_MAIN_SYNC]…` | `tests/emu/test_arranque_frio.py::test_el_frio_llega_a_init_y_no_se_apaga_por_la_cadena_termica` (`A6000_FRIO=1`, mide `init (1)`), `Sesion.ulog()` |
| Entrada de teclas | `down`+`ret` cierran el diálogo y `ret` navega el menú de ajuste, con la pantalla cambiando | `runs/ui/2-tras-cancelar.png`, `runs/ui2/3-pantalla.png` |
| `SSBI Create Completed!` | El emulador **no** lo imprime en un arranque normal porque su WBI ya está sellada (vector `…_ssboot`), igual que la cámara | `docs/emu/DIVERGENCIAS.md` D-14, `pm.c:272-277`, `resume.S:51-70` |
| Pila de parches | Aplica entera sobre `28455f9` en orden y reconstruye desde cero | `tests/test_emu_wbi_25_integracion.py::test_la_pila_aplica_entera_sobre_28455f9`, `scripts/audit/check_order.py` |

### 15.2 Qué no es fiel (y se sabe por qué)

D-03 (líneas `L:` de Loader3), D-04 (SD con MBR y clase `0x8400`), D-05 (térmica que no dispara),
D-06 (MMIO sin decodificar = 0, relojes sin `icount`), D-07 (errores de lente inalcanzables), D-08
(sensor/ISP inventado: no hay ARW ni pipeline RAW→JPEG), D-09 (codificador de vídeo: lo graba ffmpeg
en el anfitrión), D-10 (`-M virt` del arnés no es la máquina completa). Cada una con su riesgo y su
detector en [`docs/emu/DIVERGENCIAS.md`](../emu/DIVERGENCIAS.md).

### 15.3 Qué quedó bloqueado y por qué

1. **D-12, acotada al paquete del CFW (05-12-2026).** La **NAND de fábrica** sí llega a la UI (por `LD3 WBI1`, ver §12)
   y a los menús (§12, `runs/ui2/3-pantalla.png`, prueba opt-in verde). Lo que no arranca es el frío con
   las NAND del CFW: no reanudan la WBI (`stage 2 — kernel+initrd from NAND`, `runs/cfw-ui`) y acaban en
   `init (1)` con el ulog vacío y la pantalla negra. El atajo «paquete 4.28 sobre la WBI 3.21» también se
   midió y **no vale** (D-13: `Oops: 5`, `PC is at 0x43fb8f04` ejecutando datos).
2. **Sellado de la escalera BIS** (EMU-FID-ESCALERA): arranca, llega a `profile_init()` y no llega a
   `SSBI Create Completed!`. Ojo: la **ausencia** de `SSBI Create Completed!` en un arranque normal no es
   un fallo — solo se imprime cuando la cabecera de la WBI trae el vector `…_ssboot_pre` (D-14, medido en
   el código de Sony). Medido el 05-12 en dos mitades:
   * **D-17 (causa que hoy manda):** cada paso acaba en **apagado en frío**, no en el reinicio que encadena
     el siguiente: el núcleo suspende (`Suspending console(s)`), el invitado deja `sus_error 1` y el
     sub-micro decide `stay off … (factor 29, cold)` (`runs/esc3/vm/qemu.log`). Sin encadenar no hay
     peldaños. La cadena de suspensión del núcleo **entera y limpia** se ve con
     `Sesion(cmdline_extra="no_console_suspend")`: los ~40 `UDIF: suspend start/end` terminan bien, así que
     no falla ningún `.suspend()` de dispositivo. El `sus_error = 1` de `0x80021060` lo escribe el espacio de
     **módulo** (watchpoint de gdb: `pc = 0x3f3353d0`, `str r1,[r2,r3]` con `r3 = 0xC0000000`) **antes** del
     dato de apagado, y por eso el invitado elige `código 0x21` («quedarse apagado»), que no es ninguno de los
     dos que tiene la cámara (`0x20` COLDOFF de la WBI 3.21, `0x1f` suspensión).
   * **D-16:** el núcleo del actualizador, que es lo que Loader3 carga con `/setting/updater/mode`, sí
     arranca entero (236 líneas de `dmesg`, `Restarting system.` a 1,763 s) pero **se para antes** de
     escribir el reinicio. `0xf2a30064/0x68` **no** son la PMU (son `IPCLKEN4` SET/CLR, compuertas de
     reloj): el reinicio es `0x11` en `0xF2915044` (`MISC_RSTREQ_SET`), que **el modelo ya implementa**
     (`hw/misc/cxd90014_sysctl.c`); con `-d exec -dfilter` se comprueba que el invitado no llega a
     ejecutar ese hook (0 de 69 167 TB) y los cuatro CPU quedan en `default_idle`/`platform_do_lowpower`.
     El parón está dentro del invitado, no en el registro.
3. **OG-BOOT**: no se pudo reproducir como causa del cuelgue porque las NAND del CFW que hay en el SSD
   no llevan los ganchos A1/C2 (0 apariciones de sus bytes); con D-12 delante, la prueba A/B de
   OpenGate necesita antes una NAND que arranque.
4. **Aceptación de funciones de extremo a extremo**: depende de 1–3. El arnés `-M virt`
   (`build/emu425/aceptacion428.py`) sí las recorre, pero por D-10 no predice la máquina completa.

### 15.4 Qué sigue sin poder probarse sin la cámara

Todo lo del listado [`docs/emu/PENDIENTES-CAMARA.md`](../emu/PENDIENTES-CAMARA.md), por orden de lo
que desbloquean: C-01 (NAND + WBI de un estado que llegue a la pantalla de disparo), C-02
(batería/térmica: los 49 estados y las medidas de temperatura que necesita la escalera), los volcados
de `/setting`, SD real y las mediciones de sensor/vídeo. Nada de eso se pidió durante el trabajo: se
modeló lo que se sabía, se marcó `NO_VERIFICADO` lo demás y se dejó aquí.

### 15.5 Estado de los entregables (05-12-2026)

| # | Entregable | Dónde | Evidencia de que está |
|---|---|---|---|
| 1 | Tabla de fidelidad por subsistema | este informe (§1–§14, y §15.1/15.2 para el resumen) | Cada fila con estado (`real`/`parcial`/`stub`/`ausente`/`NO_VERIFICADO`) y su fuente; las 17 divergencias en [`docs/emu/DIVERGENCIAS.md`](../emu/DIVERGENCIAS.md) |
| 2 | Fase 1 con tests | `tests/emu/test_devinfo_camara.py`, `test_devinfo_escalera.py`, `test_arranque_frio.py`, `test_ldec_fidelidad.py`, `test_frontera.py`, `test_api.py` | `84 passed, 11 skipped` en `tests/emu`. `devinfo` reconciliado por bytes (EMU-FID-DEVINFO) y **su efecto medido el 06-12** (EMU-FID-DEVINFO-CONTROL): con `A6K_DEVINFO=antiguo` la escalera por USB sella y con el de la cámara no, y el bisectado de las 13 palabras dice que son la **4** y la **5** (geometría y presupuesto de bloques malos), no `udif_driver_suspend`; falta la geometría real del chip (C-17). Frío con NAND de fábrica hasta init y UI (opt-in, 100 s). **Pantalla alcanzada el 06-12** (D-17 cerrado: era el termistor de caja a 0; diálogo de primera vez, 134 colores) y **aceptación sin ningún fallo** en `runs/acept-cfw4` (`arranque`, `ui`, `estado`, `apagado` en verde; `arranque_frio`, `verifica` y `foto` bloqueados con causa). **Sellada el 06-12 por el camino de la cámara**: `escalera <…>.dat --usb` instala, encadena cinco pasos y deja `SSBI Create Completed!` (`runs/esc-usb`). **Aceptación con foto**: sobre la NAND sellada y con SD, `arranque`, `ui`, `estado`, `foto` y `apagado` en verde (`runs/acept-sellada`, JPEG 6 000×4 000). **Y con el menú (06-12)**: `runs/acept-fn3` da `pila`, `devinfo`, `inject`, `arranque`, `ui`, `estado`, `fn`, `menu`, `foto` y `apagado` en verde y solo `arranque_frio` bloqueado (opt-in); el paso `menu` mide la pestaña activa por el marco claro (3 → 4 al pulsar `right`), un renglón resaltado en `(120, 133)` y el selector de Picture Profile a `00` (PP1). **Última corrida (06-12, `runs/acept-func3`, NAND de partida `runs/estado-listo`)**: once pasos en verde —`pila`, `devinfo`, `inject`, `arranque`, `ui`, `estado`, `fn`, `menu`, `funciones`, `foto`, `apagado`— y solo `arranque_frio` bloqueado porque es opt-in; `menu` mide la pestaña activa y `funciones` lee los selectores del CFW del Backup (`pp` 00, Film Kodak 00, NR 02). **Corrida de referencia (06-12, `runs/acept-pp6`)**: doce pasos en verde —los once de arriba más **`funcion_pp`**—, único bloqueado `arranque_frio` (opt-in); `funcion_pp` cambia el PP (`00`→`06`), saca la segunda foto y exige JPEG distinto |
| 3 | Subsistemas modelados con test de oro | `tests/emu/test_ldec_fidelidad.py` (decodificador real de Sony), `tests/emu/test_nand_particiones.py` (tabla SDM de la cámara), `tests/emu/test_inject.py` (particiones de la cámara) | Los tres comparan contra bytes de la cámara, no contra el emulador. El resto de la tabla §15.2 sigue en `parcial` |
| 4 | `emu inject` + snapshots + API + aceptación | `scripts/emu/emu.py` (`inject`, `hashes`, `snap`), `scripts/emu/api.py`, `scripts/emu/aceptar.py` | `tests/emu/test_inject.py` (equivalencia con el paquete oficial: el miembro es el prefijo de la partición volcada), `test_api.py`, `test_aceptar_veredicto.py`; orden única documentada en [`docs/emu/README.md`](../emu/README.md) §1–§5 |
| 5 | `DIVERGENCIAS.md` y `README.md` | `docs/emu/` | `D-01`…`D-17`, cada una con evidencia, riesgo y cómo se detecta; README con los comandos copiables |
| 6 | `PENDIENTES-CAMARA.md` | `docs/emu/PENDIENTES-CAMARA.md` | `C-01`…`C-16` ordenados por lo que desbloquean, con procedimiento, riesgo y prueba que desbloquean |
| 7 | Informe final | §15.1–15.5 de este informe | Qué es fiel, qué no, qué quedó bloqueado y por qué |

**Lo que queda abierto y por qué** (no se puede cerrar sin cámara o sin más REA):

1. **D-17** — cada paso de la escalera acaba en apagado en frío; la fuente de Sony ancla el candidato en
   `udif_driver_suspend()` (`pm.c:249`). Siguiente medida, sin cámara: REA del `udif_driver_suspend`
   empotrado en el núcleo (símbolo no exportado en `upm.ko`, que solo trae `k_upm_suspend`).
2. **D-16** — el núcleo del actualizador se para antes de escribir `0x11` en `0xF2915044`; el registro ya
   está modelado, así que el trabajo es del lado del invitado/reemplazo del bootloader.
3. **D-12** (NAND del CFW), **D-11** (OG-BOOT) y la aceptación de extremo a extremo dependen de 1–2.
4. Todo lo que necesita medida en la cámara, en `PENDIENTES-CAMARA.md`.

## 16. Informe final (06-12-2026)

Esta sección **sustituye** el estado de §15 (que es la foto del 05-12). Lo medido hoy, con su evidencia.

### 16.1 Qué es fiel, con qué evidencia

| Subsistema | Qué es fiel | Evidencia |
|---|---|---|
| NAND, `devinfo` (bytes) | Las 13 palabras son las de la cámara (PA `0x4cff9f40` de la WBI 4.11) y `A6K_DEVINFO` permite bisecar; el defecto de la escalera es `antiguo` y está documentado por qué | `tests/emu/test_devinfo_camara.py`, `scripts/emu/devinfo.py`, EMU-FID-DEVINFO |
| NAND, efecto de las palabras | **Bisecado**: la 4 (`n_pblks/die`) y la 5 (`max_bad`) rompen cada una el paso a modo actualización; la 7, 8 y 12 no. La traza NAND no lleva errores: el invitado se para en la primera página en blanco | `runs/sonda-devinfo/biseccion.json`, `runs/traza-devinfo/*/nand.trace`, D-19 |
| Actualizador → escalera BIS | Instalación por USB «5 %→100 % Done», cinco pasos del *loader* (`OFF_BY_BIS` → `prof MODE#12` → `WBI0 MODE#11`) y **sellado**: `[ 3.805851] SSBI Create Completed!`, `escalera.json {"sellada": true}` | `runs/esc-usb`, `runs/ctrl-viejo` (repetido), D-18b |
| Térmica / cadena de apagado | La trama del sub-micro lleva la medida de caja (`+0x3A = 0x027D`, juego D); con 0 la cámara se apagaba y con la medida no, igual que la real | `170-termistor-caja-medido.patch`, `runs/box-{fabrica,cfw,maestro}`, golden `tests/emu/data/ui-{fabrica,cfw}-134.png` |
| Arranque en frío | Con la pila fuera llega a `init` y no se apaga; reproduce la cadena térmica cuando la medida es 0 | `tests/emu/test_arranque_frio.py` (opt-in), `runs/reg1` |
| Pantalla (búfer real) | Capturas del búfer del invitado: pantalla de disparo del 4.28 (45 colores), menú de aplicaciones y de reproducción con la pestaña activa medida por el marco claro | `tests/emu/data/ui-disparo-428.png`, `ui-menu-pestana-{3,4}.png`, `tests/emu/test_camara.py` |
| Foto (JPEG) | El CFW escribe `DCIM/10040101/DSC03046.JPG` de 6 000×4 000 con el `ffd9` en el byte 708 708 (fichero de 708 710, como el golden). La entrada de directorio declara 819 200 B y detrás del `EOI` hay restos del disco: `completa.sd_lee` recorta (D-27) | `runs/acept-sellada`, `runs/acept-menu`, `runs/efecto-qom` (`mdir` 819200, `ffd9` en 708708), golden `tests/emu/data/foto-cfw-428.jpg` |
| Menú (función del CFW) | Se abre con `m`, navega con `right` (pestaña 3 → 4) y se cierra con `ret`; leído sin OCR | `runs/func-menu/func-menu.json`, paso `menu` de `scripts/emu/aceptar.py`, `runs/acept-menu` |
| Fn (función del CFW) | Desde la vista en vivo `f` abre la rejilla de Fn, con la celda 1 (flash) seleccionada y el rótulo «Cebra»; la celda se lee por el naranja de la rejilla y se cierra con `f` (`ret` no la cierra) | `runs/fn-vivo/{1-fn.png,fn-vivo.json}`, paso `fn` de `scripts/emu/aceptar.py` (`runs/acept-fn3`, `cerrado_con: f`), `camara.celda_resaltada`, golden `tests/emu/data/ui-fn-428.png` |
| **Efecto de una función del CFW sobre la foto** | Cambiar el selector del Picture Profile en la copia de RAM del Backup (`qom-set /machine backup 107031C=06`, parche `181`) cambia el JPEG de la misma escena: primer byte distinto en el **268** (`sha` `ddaee5f7…` → `bd4a032d…`), la cámara sigue viva y se apaga limpia. Es lo que prueba que el ajuste **manda**, no solo que el selector existe | `runs/efecto-qom/efecto.json`, `runs/acept-pp6/aceptacion.json` (paso `funcion_pp` verde en la aceptación completa: `00`→`06`, `DSC03046` 708 710 B `sha` `8a72833c…` ≠ `DSC03047` `6b428c67…`, los dos con `EOI`), `scripts/emu/prueba_efecto_pp.py`, `tests/emu/test_ajustes_nand.py` |
| Estado sin OCR | Firma del framebuffer, fila resaltada, pestaña activa, diez ids del Backup de la RAM, contador de la SD, klog y PC | `scripts/emu/camara.py:estado()` |
| `emu inject` | Deja el mismo contenido que el `.dat` (el miembro oficial 3.21 es prefijo byte a byte de la partición del volcado) | `tests/emu/test_inject.py`, `scripts/emu/emu.py inject` |
| Líneas `L:` de Loader3 y mapa de memoria | Todas existen en capturas de la cámara; el invitado ve `Memory: 256MB 576MB = 832MB` y los mismos `memplug` | `tests/emu/test_lineas_loader3.py` |
| SD | Con la NAND sellada la tarjeta no estorba y la foto aparece en `DCIM/`; sin sellar deja la pantalla negra (D-20) | `runs/sd-sellada`, `runs/acept-menu` |
| Pila de parches | Aplica entera en orden y reconstruye desde cero; `orden.txt` incluye `111`, `113` y `170` | `tests/test_emu_wbi_25_integracion.py`, `scripts/audit/check_order.py` |

### 16.2 Qué no es fiel (y se sabe por qué)

- **Geometría del chip NAND**: el modelo es 2048 × 64 × 4096 B porque es lo que reparte el volcado; las
  palabras de la cámara (4096 bloques/die) no caben ahí y por eso el actualizador no entra en modo
  actualización. Probado `4096 × 32`: el *loader* no encuentra ni la etapa 2. Falta el dato real (C-17).
- **Sensor/ISP**: no hay pipeline RAW→JPEG ni ARW; la foto sale del camino del CFW con la escena del
  sensor emulado (`cxd90014-sa.still-source`), no de un sensor modelado (D-08).
- **Vídeo**: no hay codificador; lo graba ffmpeg en el anfitrión (D-09).
- **Display**: el controlador VDF (scan-out) no está modelado; lo que se ve es una vista del búfer
  (`a6k_fbview`), suficiente para OSD pero no para el visor.
- **MMIO sin decodificar, relojes sin `icount`** (D-06) y **errores de lente inalcanzables** (D-07).
- **Temperatura del imager**: `GetImagerTemperature` falla una vez por segundo; la caja se modela con el
  valor medido del juego D, no con un canal del ADC (C-18).

### 16.3 Qué quedó bloqueado y por qué

1. **Palabras 4/5 del `devinfo` con el valor de la cámara** — el invitado no entra en modo actualización.
   Bloqueado por la geometría real del chip (C-17). El resto de la misión no depende de ello: la
   escalera y la aceptación van con `A6K_DEVINFO=antiguo`.
2. **`verifica` (bytes del paquete)** — falta `build/cfw425/firmware.tar`, que no está ni en el repo ni
   en `a6000-archivo/build`; sin la base no se puede decir ni sí ni no. Es un paso `BLOQUEADO` con causa.
3. **Snapshots** — **CERRADO el 08-12-2026, ver §17.20** (0,92 s de restore y foto nueva; lo que faltaba
   era el `DACR` del mundo seguro y el `vmstate` de los dispositivos). Texto de entonces: la migración de
   QEMU **sí** guarda y restaura la RAM (164 MB, `Status: completed`), vuelta en 0,2 s, pero tras
   restaurar la pantalla quedaba **negra** y el disparador no escribía foto
   (`runs/snapshot/snapshot.json`, D-23). **Medido el 06-12 con `180-snapshot-congelado.patch`**
   (`VMStateDescription` para la máquina y para los 16 canales de `cxd4115-timer`): el reloj ya viaja
   —el vigilante del invitado dispara a los 500 ms del load, `cxd4115-wdt: watchdog expired at
   99487 ms, 500 ms after the last restart ... CPU0 pc 0xffff000c, resetting system`
   (`runs/snapshot/vm2/qemu.log`)— pero **las cuatro CPU siguen paradas en `WFI`** (`pc=0xffff000c` en
   tres lecturas separadas) y ninguna interrupción las saca; el reinicio del vigilante es lo único que
   anima la sesión. Lo que falta es el camino de IRQ tras el load (los 20 dispositivos de
   `hw/misc/cxd90014_*.c` tampoco declaran `vmstate`), no la RAM ni los temporizadores. El atajo que
   sí da «cámara lista» en un segundo está **hecho y medido**: `scripts/emu/caliente.py` prearranca
   cámaras, las pausa y las entrega a un cliente en **98 ms** con la misma firma de pantalla,
   foto (`DCIM/10040101/DSC03046.JPG`) y apagado limpio (`runs/pool`); la imagen de partida la
   fabrica `scripts/emu/prepara_arranque.py` (`runs/estado-listo/camara.nand`, sha256
   `ae1a60b5…`), que sale de la app de PlayMemories y apaga limpia.
4. **`escalera --updater`** — no llega a la escalera: el núcleo del actualizador arranca y su Darwin se
   queda en `state 4` esperando al PC (D-18). El camino comparable es `--usb`.
5. **Las funciones del CFW una por una** (Film/LUT, Picture Profile, NR, grano, de-squeeze,
   OpenGate, Min.SS, Focus Bracket, vídeo): el paso `funciones` ya mide **lo que el emulador puede
   atestiguar**: que los selectores del CFW estén puestos en la cámara que corre y que el lector del
   Backup los lea de verdad —`0x107031C` (PP) = `00`, `0x1070210` (Film Kodak) = `00`, `0x1070107`
   (NR, de Sony) = `02`— (`runs/acept-func2`, paso `menu` en verde el 06-12). Lo que **sigue sin
   medirse con una orden** es la ruta de menú hasta la fila de cada función y el efecto de cada una
   sobre el JPEG (`pendiente_de_ui`), y la NAND sellada entra en la app de PlayMemories al arrancar
   (D-24). El gancho `bl` de Focus Bracket (`0x438C6F68` en la build de G57) sale `00000000` en el
   4.28: esa dirección no sirve como gate.
6. **Fn** — ~~sin medir~~ **medido el 06-12**: desde la vista en vivo `f` **sí** abre la rejilla de Fn
   (`runs/fn-vivo`: firma `00282f4c…` → `9a5ae485…`, navegación con `down`/`right` y vuelta con `ret`), la
   celda seleccionada se lee por el naranja de la rejilla (`camara.celda_resaltada` = 1, golden
   `tests/emu/data/ui-fn-428.png`) y el Picture Profile sigue en `00` (PP1). Lo que **no** abre nada es
   `f` sobre la pestaña de reproducción del menú.

### 16.4 Lo que no se puede probar sin la cámara

Todo lo que necesita un volcado o una medida en la máquina real está en
[`docs/emu/PENDIENTES-CAMARA.md`](../emu/PENDIENTES-CAMARA.md), ordenado por lo que desbloquea: la
geometría del chip (C-17), el código de temperatura de caja (C-18), la batería/térmica (C-02), el
visor y el sensor. Ninguna prueba del emulador se apoya en esos datos: van marcadas `NO_VERIFICADO`.

## 17. Informe de la integración de los datos de la cámara 4.27 (06-12-2026)

Datos: `analysis/camera-dumps/20261206-{sd-usb,sd-formateada,serie-color,swd}` y `regiones-20261020`
(solo lectura, en el checkout principal). Lo que sigue dice **qué se cambió en el emulador por cada
dato**, con la ruta de la evidencia; lo que no se pudo cerrar va con su causa medida.

### 17.1 Lo que se corrigió (y su prueba)

| Cambio | Por qué (dato de la cámara) | Prueba |
|---|---|---|
| `182-devinfo-camara-por-defecto.patch`: el devinfo por defecto son las palabras de la cámara | El devinfo vivo es **el del 111** en tres fuentes: SRAM `+0x3F00`, service mode del 20-10 y la copia de `lld.ko` en la RAM, PA `0x8cff9f40` | `tests/emu/test_va_pa.py` (lee las 13 palabras de PA `0x8cff9f40`), `test_devinfo_escalera.py` (el defecto es `devinfo.CAMARA` y el parche las lleva) |
| `pp.py`: tabla del selector (PP1…PP9 = `00`…`08`, **Off = `09`**, PP10 = `0A`) | El código ponía `06` creyendo «Off» y era PP7 | `test_pp_cola.py::test_tabla_del_selector_medida_en_la_camara` |
| `camara.huella_jpeg()` y `funcion_pp` por **píxeles**; si no cambian → `BLOQUEADO` | Los dos JPEG con distinto PP difieren solo en APP1/EXIF | `test_pp_cola.py::test_la_huella_es_de_pixeles_no_del_fichero` |
| `completa.sd_cola_ceros()` / `sd_sana_colas()`: la cola del JPEG a ceros en la tarjeta | 82 fotos de la cámara: tamaño múltiplo de 32 768 B, `EOI` antes y cola a ceros | `test_pp_cola.py::test_cola_a_ceros_tras_el_eoi` y `::test_lo_que_la_camara_hace_con_sus_fotos` |
| `sd_crea()` parte del árbol que deja la cámara al formatear | `20261206-sd-formateada` (AVF_INFO, M4ROOT, AVCHD/BDMV, SONYCARD.IND, DCIM/10040101, MP_ROOT/100ANV01) | `tests/emu/test_sd_camara.py` (MBR contra el volcado y tamaños de INP/BNP/PRV) |
| `scripts/emu/serie_color.py`: ΔE por look y por PP | Serie de color con RAW+JPEG de cada toma | `runs/serie-color/delta-e.json` (abajo) |
| `scripts/emu/va_pa.py`: lectura del volcado de 1 GiB por dirección física | Hacía falta leer la RAM por PA, no por VA | `tests/emu/test_va_pa.py` |

### 17.2 Serie de color: la referencia de la cámara (`runs/serie-color/delta-e.json`)

ΔE76 medio por toma contra su referencia, comparando a 400 px de lado (mismo encuadre, misma escena):

| Medida | ΔE medio | Lectura |
|---|---|---|
| **Ruido de luz** (`base_final` vs `base`) | **7,27** (mediana 7,56; p95 11,16) | el listón: por debajo de esto no se puede atribuir nada al look |
| Film, los 41 looks | de 8,6 a **57,3** (look30 57,3; look35 49,4; look21 47,9) | los 41 se notan por encima del ruido |
| Picture Profile (`pp_off` como referencia) | pp10 **16,2**, pp1 8,8, pp2 7,9, pp4 7,1, pp9 16,0 | el PP mueve menos que el Film, y pp2/pp4 quedan en el borde del ruido |
| Grano 20 y 50 | 4,7 y 6,4 | **por debajo del ruido**: en la 4.27 el grano casi no cambia la imagen (coincide con FILM-16) |

**Lo que el emulador no puede hacer todavía con esto:** su ISP es sintético (D-08), así que el JPEG que
produce no depende del look; la prueba de aceptación de una función de imagen queda `BLOQUEADO` con esa
causa. La tabla de arriba es lo que habrá que batir cuando el ISP aplique algo: el criterio será
«el ΔE(emulador, cámara) de cada look es menor que el ruido de luz de la serie (7,27)».

### 17.3 Lo que se midió y no salió como se esperaba

- **La escalera de instalación con el devinfo de la cámara no sella**: el invitado reinicia a los 1,67 s
  (`runs/esc-camara`: 180 líneas de klog, `Restarting system.`, `ulog` 0) frente a los cinco pasos y
  `SSBI Create Completed!` con `antiguo` (`runs/esc-usb`). No es `udif_driver_suspend`: la causa está en
  que la palabra 4 son **bloques por die** (`lld.ko`, `mumin_devif_get_initial_bad_pblks`: `mul
  r2,[r3+0x10],r0+1`, con `[r3+0x10]` = palabra 4) y 4096 no cabe en la geometría del modelo (2048
  bloques × 64 páginas × 4096 B). Queda en C-17 y D-30, con una pista nueva: **el registro `0x170` del
  controlador en la cámara vale `0x800`** (`regiones-20261020/nandreg_0x20000_0x10000.bin`), no `0x1000`.
- **El devinfo de la cámara no rompe el arranque**: frío desde NAND de fábrica → userland (128 líneas,
  `runs/c17-camara`) y NAND sellada → userland (244 líneas, `runs/sellada-camara`). El defecto `antiguo`
  solo hacía falta para la escalera.
- **El negro tras la foto no es un reinicio**: en `runs/acept-pp6/vm/qemu.log` hay **un** `power-on (DDR
  and IRAM cleared)` y **un** `stage 1 (loader)` en toda la sesión, que incluye dos fotos y los ~2 min de
  pantalla negra de cada una (D-29). Sigue sin medirse **qué** consume ese tiempo (cómputo del codificador
  en el anfitrión o espera de un mensaje de enlace): el método está en EMU-FID-FOTO-RAPIDA.
- **C-07, registros del controlador**: comparados los 47 registros que el modelo fija en `nand_reset`
  contra `nandreg_0x20000_0x10000.bin`, **32 coinciden y 15 no**; las diferencias no son ruido, son
  parámetros: `0x100` 0x1f1f→**0x1010**, `0x110` 0xb4d→**0xe1a**, `0x170` 0x1000→**0x800**, `0x180`
  0x100→**0x40**, `0x1b0` 0x420010→**0xa0008**.
- **VA→PA no se puede hacer con este volcado**: no hay tablas de páginas en los primeros 512 MiB y el
  layout de un `.ko` cargado no sale de sus `sh_addr` (todas 0). Medido con `upm`: su cadena está en PA
  `0x8d0d3588` y ningún layout calculado cuadra. Por eso C-18/C-02 quedan bloqueadas por C-20
  (`/sys/module/*/sections/*`).
- **`verifica` con el paquete del 4.28** (`cfw428-listo2/firmware.tar`, base `build/cfw425/firmware.tar`
  copiada de `work/camara-integrado`): el verificador corre entero y **solo falla
  `avcam.bytes_en_el_paquete`** (`runs/verifica-0612/verifica.json`) — ese paquete **no** lleva el av-cam
  parcheado, que es lo que ya decía D-22; el resto de comprobaciones (grano, `libObj`, `.uxc`) pasan.

### 17.3bis La foto rápida: 3,02 s, sin pantalla negra y sin aviso de fecha (medido 06-12)

Corrección de lo que decía este apartado. La medición anterior (`mide_foto.py`, `runs/foto-med`)
concluía «203-273 % de un núcleo y luego ~108 % durante más de un minuto, es el codificador de JPEG a
velocidad de TCG». **Era un artefacto de la medida**: en esas corridas el modal de fecha estaba
delante, así que el disparo no llegaba al obturador y la foto aparecía minutos después, cuando una
pulsación posterior cerraba el diálogo. Con la cámara en la pantalla de disparo —modal cerrado con
`down`+`ret` sobre *Cancelar*— la foto se guarda enseguida:

| Medida | Valor | Corrida |
|---|---|---|
| Disparo → JPEG en la SD | **3,02 s** (sondeo de 0,3 s) | `runs/foto-rapida` |
| Lo mismo con sondeo de 0,5 / 0,25 s | 3,68 s y 4,06 s (el paso del sondeo manda) | `runs/pc-foto3`, `runs/pc-foto4` |
| Fichero | `DSC04309.JPG`, 6000×4000, 708 710 B, con `EOI` | los tres |
| Pantalla a +1 s, +5 s y +15 s | **no negra**, sin diálogo | `runs/foto-rapida/{tras1s,tras5s,tras15s}.png` |
| Reinicio | no: **un solo** `power-on (DDR and IRAM cleared)` | `runs/foto-rapida/vm/qemu.log` |

Y **no es cómputo a tope**: muestreando el PC del invitado (`scripts/emu/muestrea_pc.py`, nuevo) cada
0,25 s durante la ventana, la CPU 0 está en el reposo del kernel (`0x40049e9c`) en 6 de 16 muestras y
el resto se reparte entre el kernel (`0x4003d9f8`, `0x40052744`), `liro` (`0x3f419630`, base
`0x3f416000` de `modules.txt`) y un lazo de userland en `0x4398f8f4-0x43990ce6`. No hay ningún sondeo
a un registro del modelo: si el invitado espera, espera a algo que el modelo ya sirve.

Lo que quedaba del tope de 3 s era el **paso del sondeo** con el que se comprobaba la SD. Para
quitarlo del medio no vale mirar el tamaño —la entrada de directorio está preasignada a 819 200 B
desde el primer instante, así que «tamaño estable» no dice nada (medido con `mdir`)— ni el `mtime`,
que el invitado fija al crear el fichero. El criterio que sí funciona es **que el JPEG decodifique**:
`Image.open(BytesIO(d)); im.draft('RGB',(64,64)); im.load()` tarda 36 ms y lanza `OSError` mientras
el fichero está a medias. Con él, cinco tomas seguidas y el reloj del anfitrión (`runs/foto7`):

| Toma | 1 | 2 | 3 | 4 | 5 | Mediana | Máximo |
|---|---|---|---|---|---|---|---|
| Disparo → JPEG completo (s) | 2,814 | 2,081 | 2,029 | 2,094 | 2,037 | **2,081** | **2,814** |

Las cinco con `DSC04309`…`DSC04313`, la pantalla de disparo delante (45 colores, la misma firma que en
las corridas anteriores) y sin un solo `stay off`. La primera es la más lenta por el arranque del
codificador; el resto se queda en 2,03-2,09 s. **Ninguna pasa de 3 s**, así que la ficha
EMU-FID-FOTO-RAPIDA se cierra como **medida**: la foto se guarda en 2,1 s de mediana (2,8 s la peor),
sin pantalla negra, sin aviso de fecha y sin reinicio. Lo que se veía antes no era el codificador: era
el modal de fecha delante del obturador.

**Y no es el modelo: la ventana medida con la traza.** `trazas=` no sirve aquí (solo anota eventos de
decisión), así que la ventana se midió con la traza de los periféricos (`-trace enable=cxd_* -D
trace.log`, `runs/foto8`) tomando los bytes escritos entre el disparo y el JPEG completo (**3,232 s**):

| Qué se ve en la ventana | Cuenta | Lectura |
|---|---|---|
| `cxd_aif_start` (grupos del *still pipeline*) | 1 214: `0xf3800000` 382, `0xf30a1000` 260, `0xf3811000` 254, `0xf3891000` 250 | cada arranque de DMA es una franja real de la foto |
| `cxd_aif_done` | 549 en la ventana, con la cuenta casada por grupo (`0xf30a1000` 131/130, `0xf3811000` 127/127) | **todas** las transferencias terminan: no hay ninguna esperando al modelo |
| `cxd_sa_reg` (SA DSP, modelo «null SA») | 2 788 accesos; el registro más leído, `SA0+0x104`, **228** veces (71/s) | no es un sondeo: son los estados de las tres fuentes |
| `cxd_sio_*` | ~30 000 | el canal serie del log del invitado, no la foto |

El retardo modelado más largo es **100 µs** por transferencia VFX/SRC: 1 214 × 100 µs = **0,12 s**
(3,7 % de la ventana) incluso si se serializaran. Ningún registro con miles de lecturas, ninguna
transferencia sin `done`: el tiempo es el *pipeline* de foto del firmware corriendo en TCG, no una
espera al modelo. El PC de reposo del invitado (`0x40049e9c`) es además el mismo que dejó la cámara en
su propio volcado por SWD (`analysis/camera-dumps/20261107-swd-339-pantalla-negra/estado-cpu.txt:1`).

### 17.3quater El reloj del sub-micro, persistido por NAND (parche `185`, medido 06-12)

Implementado lo que pedía D-33: `-M sony-a6000,rtc-persist=FILE` guarda el desfase de reloj que fija
el invitado (el mismo `rtc_offset` con el que el modelo responde a la lectura de la hora) y lo
recupera al arrancar; con un reloj guardado, el arranque presenta `0x800210E4 = 0` y deja de ser una
primera puesta en marcha. Sin la propiedad no se lee ni se escribe nada, así que el camino de D-01
(`rtc-lost=on` con la pila perdida) queda igual. Fichero: 8 B `A6KRTC01` + int64 LE de desfase.

| Caso | Medida |
|---|---|
| **Guardar**: el invitado pone la hora (Abajo+Intro sobre *Cancelar*, que deja el reloj de reserva 2014-01-01) | el modelo escribe el fichero: `41364b5254433031 e578ade7ffffffff` (`runs/d33f`) |
| **Cargar** con NAND de fábrica y desfase 0 | «RTC conservado» en el log, pero el diálogo **sigue saliendo**: el invitado está en «fecha no ajustada» (`runs/d33b`) |
| **Cargar** con un perfil ya arrancado (`first_ssboot` borrado) y desfase 0 | **no sale el diálogo** (`runs/d33c`, `dialogo False`) |
| Control con `rtc-lost=off` sobre el mismo perfil | **no sale**, y el userland corre (`runs/perfil-rtc`, `ulog 241`) |

**Y el aviso sigue saliendo: el reloj era necesario, no suficiente (medido la noche del 06-12).** Tres
arranques seguidos de la misma NAND con `rtc-persist` y desfase 0 —o sea la hora del anfitrión,
2026-12-07, que es la que tiene una cámara con la pila puesta— dan «RTC conservado» y **el aviso otra
vez** (`runs/d33-reboot`: `b2` y `b3` con `dialogo = True`). Se descartaron midiendo cuatro causas:

| Causa | Medida | Resultado |
|---|---|---|
| El reloj | `rtc-persist` con desfase 0, hand-off `0x800210E4 = 0` | el aviso sale igual |
| La NAND | `b2` **acepta** el aviso (Intro) y `b3` vuelve a pedirlo, con el perfil que escribió el invitado | no está en la NAND |
| El apagado sucio | arranque que acepta y **apaga con la palanca** (`Sesion.apaga` → «sub-micro power off») | el siguiente arranque vuelve a pedirlo (`runs/d33-apagado`) |
| El Backup BK4 (RAM, `0x82EC0000`) | 852 647 B por `pmemsave` antes y después de aceptar el aviso; cabecera BK4 válida (ns=403, np=17167) | **0 bytes distintos** (`runs/d33-bk4`) |

Y dos medidas más, las últimas de la noche:

* **La memoria del sub-micro no se toca.** Se añadió `-M submicro-mem=FILE` (parche `187`), que guarda y
  recupera las cuatro regiones de `sm_mem` —la pila del propio micro las mantiene en la cámara—. En el
  arranque que acepta el aviso **el fichero no llega a crearse** (`runs/d33-smem`: `micro.bin = no`): el
  invitado no escribe ni un byte en esa memoria al aceptar, así que el estado no está ahí.
* **La NAND sí cambia, y se sabe dónde (y qué no es).** `cmp -l` entre la NAND de partida y la del arranque
  que aceptó el aviso y se apagó con la palanca: **180 rangos, 10 485 760 B** distintos (0x00880000 ..
  0x20103000), **63 rangos por encima de `0x10000000`** y los mayores en la zona de `/setting`
  (`0x12e58000..0x12e73000`, 110 592 B; `0x1366b000..0x13671000`, 24 576 B). Pero el ajuste **no está ahí**:
  el `Backup.bin` de las **tres** copias de `/setting` (`0x12D00000`, `0x13640000`, `0x13641000`, sacadas
  con `mcopy`) sale con el **mismo sha256** antes y después del arranque que aceptó el aviso. Es decir: el
  invitado escribe en la NAND (logs y demás) pero **el «área/fecha/hora puesto» no se persiste en nada que
  el modelo conserve** — ni el reloj, ni la NAND, ni el Backup BK4 de la RAM, ni la memoria del sub-micro.

Y dos medidas más, que dejan la causa localizada:

* **El Backup no guarda nada de esto.** El BK4 de la cámara del 06-12 (`ram_0x80000000.bin`, PA `0x82EC0000`)
  y el del emulador después de aceptar el aviso (`runs/d33-bk4/bk4-despues.bin`) tienen **las mismas 83
  propiedades, con los mismos valores**: 0 diferencias. La copia de la cámara sirve de control y descarta el
  Backup como sitio del «ya está puesta la fecha».
* **El fichero que dispara el aviso sobrevive al borrado del invitado.** `SSBOOT` aparece **4 veces** en la
  NAND de partida y **4 veces** en la del arranque que aceptó el aviso y se apagó con la palanca: el invitado
  borra `/setting/first_ssboot` en *su* `/setting`, pero el borrado **no llega a la imagen** que lee el
  arranque siguiente. Eso es la escritura de `/setting` del modelo —página+repuesto—, que es justo **D-25**.

Así que el aviso de fecha **no es un problema del reloj ni del estado de la cámara: es el mismo agujero que
D-25**, y se cerrará cuando el modelo refleje en la imagen lo que el invitado escribe en `/setting`. Un volcado
de RAM de 1 GiB antes y después de aceptar el aviso (`runs/d33-ram`: 2 382 rangos, 38 518 784 B) no sirve para
señalar el byte: el invitado está vivo y escribe por todas partes.

Mientras tanto, la aceptación cierra el aviso con una tecla y la foto sale en 2,1 s de mediana (§17.3bis),
así que el aviso no bloquea ninguna prueba.

O sea: la persistencia funciona y es el mecanismo correcto (el aviso no lo quita `first_ssboot`), pero
el invitado solo deja de preguntar cuando el reloj guardado es **plausible**: con el reloj de reserva
2014 sigue preguntando, igual que la cámara con la pila gastada. Lo que falta para que no pregunte
*por defecto* en cada corrida es que alguna vez se ajuste la fecha de verdad en el diálogo (navegarlo
hasta «Fecha/Hora» y escribir un valor); hoy el arnés solo pulsa Intro/Abajo, así que el reloj que se
guarda es el de reserva.

### 17.4 Aceptación con todos los cambios (`runs/acept-183`)

Corrida del 06-12 (tarde) sobre la NAND sellada y con el defecto de la cámara puesto
(`aceptar.py … --paquete build/cfw425/firmware.tar`): **12 verdes** —`pila`, `devinfo`, `inject`,
`arranque`, `ui`, `estado`, `foto`, `cola`, `fn`, `menu`, `funciones`, `apagado`—, `arranque_frio`
**bloqueado por opt-in** y `funcion_pp` **bloqueado con causa** (ISP sintético, D-08). El paso `verifica`
sale en rojo **solo** si el paquete que se dice probar es el propio tar base 4.25 (no es un CFW: le
faltan `libObj.serie` y `uxc`), que es lo que pasó al pasarlo como `--paquete`. La comprobación buena,
con el paquete del 4.28 sobre esa base, da **todo verde salvo `avcam.bytes_en_el_paquete`**
(`runs/verifica-listo2/verifica.json`), y esa única diferencia es la de D-22: el paquete del 4.28 no
lleva el av-cam parcheado.

Antes de esta corrida, `tests/emu`: **135 pasan, 14 omitidas**; los tests de las fichas que se citan
(`test_pp_cola`, `test_sd_camara`, `test_serie_color`, `test_nand_geometria`, `test_nand_initparam`,
`test_va_pa`): **19 pasan**.

**Y la corrida de cierre del 06-12 (noche), con el modelo del termistor de la cámara (`186`),
`build/emu/acept-186`:** **11 pasos en verde** —`pila`, `devinfo`, `inject`, `arranque`, `ui`, `estado`,
`foto`, `cola`, `fn`, `menu`, `funciones`, `apagado` (doce con `arranque`)—, `arranque_frio`
**bloqueado por opt-in** (necesita `A6000_FRIO=1` y 2,5 min de arranque) y `funcion_pp` **bloqueado con
causa** (D-08: el ISP del emulador no aplica el PP). `verifica` salía en rojo por el mismo motivo que
§17.4 describe —se le pasaba la **base** 4.25 como paquete— y ahora ese caso se dice en vez de
suspenderlo: `aceptar.py` devuelve **BLOQUEADO con causa** («es el paquete base 4.25 (la referencia de
`verifica`), no un CFW instalado») y la corrida con el paquete del 4.28 (`build/emu/acept-186c`, de
`cfw428-listo2` en el SSD) deja **una sola** comprobación en rojo, `avcam.bytes_en_el_paquete`, que es
D-22. `tests/emu`: **139 pasan, 14 omitidas**. `tests/knowledge`: 79 pasan tras la reindexación.
`ruff` sobre los ficheros tocados: limpio (el árbol arrastra 927 avisos de estilo previos al no tener
configuración de `ruff` en el worktree, y ninguno cae en los ficheros de este cambio).

**Corrida final con el código de cierre (`build/emu/acept-final`):** **11 verdes, 0 rojos y 3 bloqueados
con causa** — `arranque_frio` (opt-in), `verifica` (se le pasa el tar base 4.25, que no es un CFW) y
`funcion_pp` (D-08). Es la misma foto que `acept-186` con el `verifica` ya honesto.

### 17.5 Estado de las fichas de cámara

Cerradas por estos datos: **C-03** (clip real), **C-06** (bloques malos), **C-08** (SD formateada),
**C-19** (tamaño y cola de la foto) y **C-17** (las 13 palabras, ya aplicadas al modelo en su efecto
térmico). Superadas: **C-01, C-15, C-16**. Avanzadas: **C-05** (serie en vez de carta), **C-14** (volcado
de userland con Tweak abierto) y **C-07** (registros de octubre). **C-20 se retira**: no hace falta
pedir `/sys/module/*/sections/*`, porque la traducción VA→PA sale del propio volcado (§17.7). La única
que sigue abierta de la NAND es **C-21** (volcado crudo del chip). Siguen pidiendo cámara: C-04, C-09,
C-10, C-11, C-12, C-13 y la traza del bloque de color.

### 17.6 NAND: el modelo sirve un chip que no es el de la cámara (06-12-2026, tarde)

La ficha C-07 tenía una pista que se siguió hasta el final: los 47 registros del controlador que el
modelo fija en `nand_reset` contra los 47 del volcado vivo de la cámara daban **32 iguales y 15
distintos**, y entre ellos estaban justo los de geometría (`0x170`, `0x180`, `0x6D0`), los planos
(`0x140`, `0x270`) y el fabricante del chip (`0x300`). No eran parámetros: **era otro chip**.

Lo que se midió y con qué:

| Medida | Cámara | Modelo | Evidencia |
|---|---|---|---|
| Página (datos) | 2048 B | 4096 B | `reg 0x170 = 0x800` vivo **y** en el `init_param` del cargador |
| Repuesto | 64 B | 256 B | `reg 0x180 = 0x40` |
| Sectores/página | 4 | 8 | `reg 0x6D0 = 0x170 >> 9` |
| Bloques por die | 4096 | 2048 | `devinfo[4] = 0x1000` (SRAM `+0x3F00`, RAM `0x8cff9f40`) |
| Planos | 2 | 1 | `reg 0x140 = 1`, `reg 0x270 = 1` |
| Fabricante | Hynix `0xAD` | Samsung `0xEC` | `reg 0x300` |

De paso quedó cerrada la duda de los registros: el juego de 50 words que llevaba el modelo **no está en
ningún volcado de la cámara**. El `init_param` medido en el eSRAM (`20261108-swd-344a/esram-0xc0000000.bin`
+`0x1500`: cabecera `{0,0xC0000C00,6,1,0xC0001514}` y 50 words) aplicado como `nand_reset` reproduce
**43 de los 45** registros vivos; los otros dos (`0x070`, `0x3C0`) los mueve el driver. Prueba:
`tests/emu/test_nand_initparam.py`.

Se probó a alinear el modelo con el chip de la cámara, en tres pasos, y los tres están medidos:

1. `PSZ = 2048`, `NBLK = 4096`, `PPB = 64` + el `init_param` medido ⇒ el modelo expone
   `nflasha0 = 484 352 KiB`, **exacto al de la cámara** (`datos/partitions.txt`; el modelo viejo daba
   494 592). Pero `mumin_mount()` falla con **-65543** y no aparece `/dev/nflasha`.
2. La causa está localizada: MUMIN pide escribir **grupos de 128 páginas de 2048 B** (256 KiB, su
   «sector») con `write_pages_in_pblkgroup`, y la implementación hace una operación por bloque de 64.
3. Partiendo el grupo en los dos bloques (`do_read_n`/`do_write_n`, página lineal 0..127) y añadiendo
   el entretejido de planos (`bloque = pblk × planos + plane × arranque`, que con `0x270 = 1` deja los
   dos bloques del grupo consecutivos), el dispositivo **ni se crea**: el reparto exacto de un grupo de
   dos planos (qué bloque va con cada mitad y qué es `GINFO.n` frente a `PAGEGROUP.plane`) no está
   averiguado, y adivinarlo no vale.

Estado: el modelo se queda con el chip que sabe servir (4096 B de página, 2048 bloques, un plano,
Samsung `0xEC`) y **D-30 queda BLOQUEADA con bytes**; el defecto del devinfo sigue siendo el de la
cámara, así que **ningún veredicto de sellado con el defecto puesto es fiel** (`A6K_DEVINFO=antiguo` es
la palanca, y `escalera.json` lo dice en cada corrida). Todo el detalle, con la tabla de los 15
registros y los 50 words medidos, en `docs/emu/NAND_PROTOCOL.md`. Para cerrarlo hace falta REA del
reparto de grupos en `nand.ko` o un volcado crudo del chip (ficha **C-21**).

Pruebas: `tests/emu/test_nand_geometria.py` (clava las dos geometrías para que el cambio no se haga a
escondidas), `tests/emu/test_nand_initparam.py` (los 43/45) y `tests/emu` entero: **134 pasan, 14
omitidas**. Comprobación de que el árbol sigue sano tras revertir el intento: arranque con el defecto de
la cámara (`runs/verif-geo`) hasta userland, 297 líneas de ulog.

### 17.7 VA→PA en el volcado de 1 GiB: D-31 cerrada, C-20 retirada, C-18 y C-02 leídas

Lo que el 06-12 se dio por imposible era falso. `swapper_pg_dir` está **dentro** del volcado, en PA
`0x80034000`: una L1 de descriptores cortos con tablas L2 *coarse* para la zona de módulos
(`0x3f000000`–`0x3fffffff`). Con ella, `0x3f339588 → 0x8d0d3588`, que es **la misma** cadena de `upm`
que se había localizado por contenido — dos vías independientes que coinciden. El fallo anterior era
buscar descriptores en los primeros 512 MiB y suponer el layout genérico del cargador de módulos.

`scripts/emu/va_pa.py` traduce VA→PA (sección de 1 MiB, coarse → página de 4 KiB o 64 KiB) y lee
cualquier VA. Para las secciones de un módulo usa dos anclas verificables: `.text` en la base de
`/proc/modules` (`upm` = `0x3f326000`, con los primeros bytes iguales al `.ko`) y `.data` justo antes
de `struct module` (`this_module` = `0x3f33b208`, hallado por su `name = "upm"` → `.data` =
`0x3f33a940`; el 83 % de sus bytes coinciden con el `.ko`).

Valores medidos (cámara con Tweak abierto, no en la pantalla de disparo):

| Ficha | Dirección | Valor | Lectura |
|---|---|---|---|
| C-18 | `upm.data+0x346` | `01 00 8f 02` | `{validez 1, 00, código u16 0x028F}` |
| C-18 | `upm.data+0x120` / `+0x124` | `1` / `2` | `kind` / `nivel` (en el emulador: 0 y 5, D-17) |
| C-02 | `upm.data+0x130` | `3` | contador de estado |
| C-02 | `upm.data+0x370` | `103` | porcentaje/contador |
| C-02 | `upm.data+0x390` | `8f 02 01 00` | otra copia del bloque de temperatura, código primero |

Con eso C-18 queda **avanzada** (falta de dónde sale el código y el canal del ADC) y C-02 **leída**;
la ficha C-20 (`/sys/module/*/sections/*`) **se retira** porque ya no hace falta pedirla a la cámara.

Pruebas: `tests/emu/test_va_pa.py` (4) — traducción, secciones del módulo, C-18 y C-02 — y
`tests/emu` entero: **136 pasan, 14 omitidas**.

### 17.8 NAND: el reparto del grupo de dos planos (REA en `nand.ko`) y qué queda

La ficha D-30 pedía, antes de dar por necesaria la geometría física (C-21), hacer la REA del reparto
de un grupo de **128 páginas en dos planos**. Está hecha y con ella el modelo deja de fallar el
montaje. Resumen (detalle y tabla de evidencia en `docs/emu/NAND_PROTOCOL.md` §1.3):

- El bloque lo elige el **plano**, no la entrada de la lista de `GINFO`: con `A6K_NAND_LOG=1` la lista
  del grupo repite el par (`b0 0x7aa b1 0x7aa`).
- `pblk` es el índice de **par** y el bloque físico es `2·par + plano`, que es lo que dice
  `reg[0x270] = 1` («el plano 1 empieza en el bloque 1») del controlador vivo.
- La página de una tirada es **lineal sobre el grupo** y los planos se turnan (`page + i/planos`): así
  caben 128 páginas = 64 pasos × 2 planos. `mumin_read_pages` (`nand.ko@0x3c18`) sólo exige
  `page + n <= dev->[0x14]`, o sea que una tirada **puede cruzar de bloque**;
  `mumin_convert_into_pblkgroup` (`@0x3d7c`) valida que los dos planos declaren el mismo número de
  bloques.
- `read_extra_of_top_pages` cuenta **pares**: la cámara pide `blk 0xc n 2042` = 2048 − 6 reservados.

Con eso, más `PSZ 2048`, `NBLK 4096` y el `init_param` medido, el resultado medido es:

| Paso | Antes | Con el parche `184` |
|---|---|---|
| `provision.sh` | `mumin_mount() failed [-65543]`, sin `/dev/nflasha` | **`a6k-provision: OK`** (`runs/nand184c-prov.log`) |
| Tabla de particiones | `nflasha0: unknown partition table` | **`nflasha0: p1 p2 p3 p4 p5 p6 p7 p10 p11 p15 p16 p17 p18 p23`** (`runs/diag184c`, 173 líneas de klog) |
| Arranque hasta `init (1)` | no | **todavía no**: la traza se corta tras `WBI partition[5]: id=2, start_secor=0, num_sectors=121344`, `ulog` 0, CPU 0 en el reposo `0x40049e9c` (`runs/diag184d`, 4 min; también en una corrida de 15 min) |

Por eso el parche vivía en `scripts/emu/maquina/experimental/184-nand-chip-de-la-camara.patch`, **fuera
de `orden.txt`**: el modelo que se usaba seguía sirviendo su chip (4096 B de página, 2048 bloques) y las
pruebas de escalera seguían con `A6K_DEVINFO=antiguo`, con el efecto del devinfo real marcado
`NO_VERIFICADO`. **Corregido el 07-12-2026:** la causa de la parada era el reparto de una tirada que
arranca en el plano 1 (§17.10); `184` entra en `orden.txt` como última de la pila y es el defecto, la
escalera sella con el devinfo de la cámara y D-30 y D-32 quedan **cerradas**.

### 17.3ter El aviso de fecha: **no** es `first_ssboot`, es el reloj del sub-micro (medido 06-12)

Lo que decía §17.3bis («se quita de raíz guardando el perfil tras la primera puesta en marcha, porque
la cámara está en estado de primera puesta en marcha por `/setting/first_ssboot`») **está medido y es
falso**. Tres corridas sobre el mismo NAND:

| NAND | `/setting/first_ssboot` | `rtc-lost` | Diálogo de fecha | Evidencia |
|---|---|---|---|---|
| `runs/esc-usb/escalera.nand` (de fábrica) | **sí** (entrada VFAT `…SSBOOT~1` en `+0x199ccb7`) | on | **sí** | `runs/pc-foto3`, `runs/pc-foto4` |
| `runs/perfil-0612b/perfil.nand` (tras un arranque, el invitado lo borra) | **no** (ni `SSBOOT` en todo el fichero) | on | **sí, dos** | `runs/perfil-verif` (`dialogos vistos 2`) |
| el mismo perfil | **no** | **off** | **no** | `runs/perfil-rtc` (`dialogo False`, `ulog 241`) |

O sea: el invitado **sí** borra `first_ssboot` en el primer arranque (está comprobado por bytes), pero
el modal de fecha **sigue saliendo** mientras el reloj del sub-micro llegue perdido; con reloj válido
no sale. La causa es el **reloj**, no la bandera de primera puesta en marcha. El arreglo fiel no es
pues guardar el perfil (que ya está guardado y probado), sino que el **sub-micro conserve la hora
entre apagados** como el reloj de respaldo de la cámara: hoy el modelo nace con `rtc-lost=on` en cada
corrida y por eso cada arranque es «primera vez». Queda como ficha (D-33), con la salvedad ya medida
de que `rtc_lost=False` sobre una NAND de fábrica acaba en `SUS_ERROR` (D-01), así que el cambio pide
persistir el RTC del sub-micro, no forzar la propiedad.

### 17.8ter Los códigos de `upm.data` en el modelo: caja 655, batería 103 (D-31, parche `186`)

Con el layout de `upm` resuelto por la vía de `struct module`, los dos códigos que la cámara tiene
vivos se pueden **poner en el modelo** en vez de esperar a que su propia sonda los lea:

| Campo de `upm.data` (PA `0x8d0d4940`) | Cámara (06-12) | Modelo antes | Modelo ahora (`186`) |
|---|---|---|---|
| `+0x390`, código de caja | `0x028F` = **655** | 637 (`0x027D`, la trama capturada) | **655** |
| `+0x370`, InfoLithium | `0x67` = **103** | 0 durante los primeros 500 ms | **103** |
| `+0x38e`, compuerta | 1 | 1 | 1 |
| `+0x124`, nivel de aviso | 2 | 2 | 2 |

Los dos códigos caen en la misma banda del juego D (`0x244..0x2B4`), así que el nivel y la decisión
térmica no cambian: lo que cambia es el byte que el invitado guarda en su `.data`, que ahora es el
que tiene la cámara. Medido con el modelo recompilado (`runs/term655`): el arranque escribe
`sony-a6000: sub-micro: caja 0x28f, bateria 0x67 (upm.data de la camara, 06-12)`, **no sale el
diálogo**, no hay `stay off` y la primera foto se guarda en 3,08 s. `thermal-codes=-1,-1` sigue
devolviendo el reenvío literal de la trama capturada. Las pruebas que lo vigilan:
`tests/emu/test_va_pa.py::test_el_modelo_arranca_con_los_codigos_de_la_camara` (ata el modelo al
volcado) y `tests/emu/test_ui_pinta.py` (el `186` va el último de la pila).

### 17.8bis Qué espera el invitado de `184`: nada del modelo (medido con gdbstub y con la traza)

La pregunta era si el kernel se queda esperando una interrupción o una finalización que el modelo no
da. Con `184` puesto, sobre la NAND que él mismo provisionó:

| Medida | Valor |
|---|---|
| PC de la CPU 0 a los 20, 40, 60, 80, 100 y 120 s | `0x40049e9c` en todas (el reposo del kernel), `LR` `0x4003ebc8`, `PSR` `0x60000093` = SVC con IRQ y FIQ **enmascaradas** (el estado normal de `cpu_do_idle`) |
| `info irq` e `info pic` del monitor | **vacíos**: no hay ninguna línea pendiente en el GIC |
| Últimos accesos MMIO no decodificados (`estricto=trampa`) | 10 en total, todos a `0xf2800000`/`0xf2a30064`/`0xf2a300a4` durante el arranque; **ninguno después** |
| Últimas órdenes NAND (`A6K_NAND_LOG=1`) | `top blk 0xc n 1956`, un `ldec` y `grp rd plane 0 page 0 n 128 nb 2 b0 0x3b6 b1 0x3b7`; **ninguna falla** (`cmd … res` = 0 líneas) |
| `klog` del invitado | 173 líneas, la última `WBI partition[5]: id=2, start_secor=0, num_sectors=121344`, congelada |

Conclusión medida: **no falta ninguna interrupción del modelo** — no hay nada pendiente y no hay
trabajo ejecutable; el kernel se quedó sin nada que hacer justo después de leer 128 páginas del grupo
`0x3b6/0x3b7`. El fallo no es de finalización sino de **contenido**: lo que el kernel leyó no le sirvió
para seguir (no registró el sistema ni arrancó `init`), y se fue al reposo. El siguiente paso es
comparar esos 256 KiB leídos con lo que el propio invitado escribió al provisionar (mismo par de
bloques, mismos páginas), no mirar más interrupciones.

### 17.9 Revisión del cierre del 07-12: el aviso de fecha y la parada de `184`, medidos de nuevo

La revisión del cierre anterior encontró tres medidas que no sostenían sus conclusiones. Se
rehicieron con el binario actual.

**(a) Las corridas «sin diálogo» eran pantallas negras.** `runs/perfil-rtc` (`dialogo False negra
True`, `klog init: False`) y `runs/d33c` (`ulog 0`, `pantalla.png` toda negra) no mostraban el aviso
porque la cámara no había llegado a la imagen: el detector de diálogo daba falso negativo sobre negro.
Por eso «perfil + reloj válido → sin aviso» (§17.3ter) y «reloj conservado → sigue saliendo»
(`runs/d33-reboot`) no se contradicen: la primera nunca fue una medida del aviso.

**(b) Contar `SSBOOT` en la NAND cruda no prueba nada.** Las cuatro apariciones
(`+0x1fdccb7`, `+0x46b97c1`, `+0xee60ab7`, `+0x14da74b2`) están dentro de **datos comprimidos** (las
WBI: la caché de dentries de la RAM sellada), no en entradas FAT, y son idénticas byte a byte en la
NAND de partida, en la que aceptó el aviso y en `runs/perfil-rtc`. La conclusión «el borrado no llega
a la imagen» (D-25) quedó sin base y se retira.

**(c) El asistente se cancelaba.** Todas las corridas de D-33 cerraban el aviso con `m` o con
Abajo+Intro, que cae en **Cancelar**; la propia pantalla «Ajuste fecha/hora» dice entonces
`Fecha/Hora: No ajustado` (`runs/d33-intro/uno-4.png`). `scripts/emu/prueba_d33_intro.py` recorre el
asistente como un usuario (Intro → área → Fecha/Hora → día → Intro → botón Intro → PlayMemories
Aceptar) y llega a la pantalla de disparo (`runs/d33-intro/shot_i.png`).

**El fallo del modelo (D-33, parche `188`).** Con el asistente completo, apagado con la palanca y vuelto
a encender **en caliente** (DDR conservada: la cámara con la batería puesta), el modelo seguía
presentando `DATE[1]` y la palabra de traspaso `0x800210E4 = 1` de la página de fábrica, así que el
invitado veía otra primera puesta en marcha (`runs/d33-caliente`: aviso de nuevo). El micro real, con la
hora puesta, presenta `DATE[2]` (MODE#1/#2/#11 en 60+ capturas). `188-rtc-hora-puesta.patch` baja
`rtc_lost` cuando el invitado escribe la hora y reescribe la palabra en la página de traspaso (y en su
copia de fábrica) tras cada restauración.

| Corrida | Arranque | Resultado |
|---|---|---|
| `runs/d33-intro2` (sin `188`) | asistente completo, palanca off, frío con `rtc-persist` | aviso otra vez; el invitado reinicia la hora a 2014-01-01 05:00 |
| `runs/d33-caliente` (sin `188`) | asistente completo, palanca off, palanca on | `HOT resume`, `DATE[1]`, **aviso** |
| `runs/d33-fix`, `runs/d33-fix2` (con `188`) | asistente completo, palanca off, palanca on | `HOT resume`, **`DATE[2]`, sin aviso** (dos corridas) |
| `runs/d33-fix2` (con `188`) | lo anterior + palanca off limpia, frío con `rtc-persist` | `DATE[2]`, el invitado **no** reinicia la hora y **pide apagarse** (`off data: factor 8`, `power-off request` repetido); pantalla negra |

Lo que explica la última fila: sin `188` la restauración de la página de traspaso devolvía el `1` de
fábrica también en frío, así que `rtc-persist` nunca llegaba al invitado (por eso `d33-intro2` pedía la
fecha y disparaba). Con `188` el invitado ve por fin «reloj conservado» al reanudar la WBI1 sellada con
reloj perdido, y responde apagándose, que es la familia de D-01 (cadena de apagado con el reloj del
sub-micro; la cámara 4.20 hizo la misma en CAM-418). Si la cámara real, con la hora puesta, sobrevive a
quitar la batería y encender, el modelo diverge en ese caso; eso solo lo dice la cámara (C-22). La
aceptación no lo usa (`Sesion` arranca con `rtc-lost=on` y sin `rtc-persist`).

**`184`: la parada no es un contenido roto en un sitio fijo, es la etapa 1 que no encuentra `av-cam.bin`.**
Medidas con el binario de `184`, sobre la NAND que él mismo provisionó (`runs/nand184c.nand`):

| Medida | Resultado |
|---|---|
| `do_ldec` sin el reparto de planos (las lecturas y escrituras de grupo sí lo tenían) | corregido en `184` (usa `pg_de_grupo`); **no cambia** la parada (`runs/diag184h`) |
| Fin de orden del ARM7 diferido 50 µs (`A6K_ARM7_US=50`, binario de prueba) | **no cambia** la parada (`runs/diag184l`); no se guarda |
| LDEC de hardware (`0xF2903000`) en la parada | todos sus registros a 0: no interviene (`runs/diag184j`) |
| DMAC 0 canal 0 en la parada | última copia de 512 B hecha y acusada (estado 0) |
| Las cuatro CPU (`info registers -a`) | las cuatro en el reposo `0x40049e9c` (`runs/diag184m`) |
| Órdenes del ARM7 (`-trace cxd_nand*`) | **1** `ldec` (cmd 0), **542** lecturas de grupo (cmd 5); se para tras el bloque físico `0x41a`, igual en dos corridas (`runs/diag184k`, `runs/diag184m`): es determinista |
| Modelo por defecto, NAND sellada (`runs/diag-def`, `runs/diag-def2`) | `LD3: Load Image WBI1 MODE#11`, **801-835** `ldec`, 692 `read_pages_in_pblk`, userland |
| Consola de la etapa 1 con `184` (`A6K_DEBUG_CONSOLE=1`, cargador con eco, `runs/diag184n`, `runs/diag184o`) | encuentra `nflasha5 'WBI1'`, el Backup BK4 bueno y `MODE#0b`; copia la WBI (`WL=0x03c00000`), pero **`/mnt/system/av-cam.bin` e `idt_cam.bin` no se abren** (`a6kcopy: cannot open input file`) → `a6k-loader: FAILED: image stage` |

Sin el descriptor de la etapa 1, el modelo no hace la etapa 2 (no sale `stage 2 — kernel … from NAND`
y la línea de comandos es la de la placa, `wbi_memclr=0x8029fdc8`, no la de `/setting/kemco.txt`,
`0x800210e8`): el kernel arranca sin reanudar la WBI y se queda en reposo tras leer las particiones.
La comparación con el modelo por defecto confirma el sitio: allí `/system` se lee con cientos de `ldec`,
con `184` hay **uno**. O sea, lo que falla es la lectura del **dispositivo comprimido** `dnflasha3`
(lecturas `ldec` de `nand.ko` con la geometría nueva), no la WBI ni una interrupción. El siguiente paso,
sin cámara: comparar las peticiones `ldec` (PAGEGROUP, `soff`, `nsec`) de los dos modelos para el mismo
fichero y hacer la REA de `muminlzp_request` en `nand.ko`, que las construye. C-21 deja de ser la única
salida.

**Aceptación con el binario final (`188` en la pila, `build/emu/acept-188`):** 12 pasos en verde, 0 rojos y 3
bloqueados con causa (`arranque_frio` por opt-in, `verifica` porque `build/cfw425/firmware.tar` es la base 4.25 y no
un CFW —el «verde salvo avcam» del 06-12 comparaba la base consigo misma—, `funcion_pp` por D-08). `tests/emu` 142
verdes y 13 omitidas. `tests/knowledge`: el fallo por las 40 filas nuevas del índice sin triaje lo trajo esta rama y
queda resuelto con `extend_triage.py`; el otro (`manual_review.json` con el sha viejo de
`docs/capture/s164-camera-is.md`) falla igual en `main` y no es de este cambio.

### 17.10 La tirada que arrancaba en el plano 1: `184` entra en la pila y D-30 se cierra (07-12-2026)

La ficha EMU-FID-NAND184-LDEC pedía tres cosas y las tres están hechas, cada una con su medida.

**(a) Traza comparada del mismo fichero en los dos modelos.** Con un `printf` temporal en `do_ldec`
(`A6K_LDEC_LOG=1`) que vuelca `{PAGEGROUP die/plane/page/grp*, GINFO.n, bloques de la lista, soff,
nsec}` y los primeros 64 B de la salida descomprimida, el mismo bloque de `dnflasha3` sale así:

| Modelo | Petición | Elemento | Salida |
|---|---|---|---|
| por defecto (`runs/ldec-defb`, 722 `ldec`) | `n 1 off 0 dlen 65536` | `plane 0 page 0 soff 6 nsec 51`, `GINFO.n 1`, bloque `0x4e0` | **65 536 B**, `op 65536` |
| `184` antes del arreglo (`runs/ldec184b`, **1** `ldec`) | `n 1 off 0 dlen 65536` | **`plane 1 page 0`** `soff 2 nsec 51`, `GINFO.n 2`, `0x56/0x56` | **1 251 B**, luego `ip = clen` (token roto) |

El modelo por defecto lee el bloque entero y el de `184` se queda en la cabecera FAT12: el `mount` de
`dnflasha3` sale, el `open` de `av-cam.bin` no (`a6kcopy: cannot open input file`) y la etapa 1 muere
(`FAILED: image stage`). La diferencia no era el `ldec` en sí sino **qué páginas** leía: la tirada
arranca en el plano 1 (el `TPZL` ocupa 1 024 B, o sea el sector 2) y el reparto del parche ponía
`page + i/planos`, que se queda una página atrás en cuanto `plane0 = 1`.

**(b) REA de `nand.ko`** (una sesión, `mcp_rea`, `sha256 2169b84d…`):

* `muminlzp_request` (`0x11d50`) lee el índice de trozos del `TPZL` —una entrada de 8 B por bloque de
  64 KiB (`offset`, `size`)—, calcula `sector = base + (offset >> 9)`, `nsec = (size + 0x1ff + (offset & 0x1ff)) >> 9`
  y llama a `mumin_map_tulist`; después `mumin_devif_ldec_read` con `{n items, items*, resto, sectores/página, dst, 64 KiB}`.
  Solo pide un `ldec` por bloque **que no esté en su caché** (`DAT_0002cdc0` entradas por dispositivo+página).
* `mumin_ebm_convert_into_pblkgroup` deja en `PAGEGROUP+8` la **página lineal del grupo**;
  `mumin_map_tulist` la parte con `+4 = página % planos` y `+8 = página / planos`, y alarga la tirada
  comparando `page·planos + plano + i` con la página del grupo siguiente.

**(c) Bytes, que es lo que decide.** El bloque 0 de `dnflasha3` (entrada `{offset 3072, size 26112}`
del `TPZL`) está en la NAND en `0xAD p0 [1024:] · 0xAC p1 [0:] · 0xAD p1 [0:] · 0xAC p2 [0:] …` — es
decir `plano = página % 2`, `page = página / 2`, que es justo `page·planos + plano`. Ensamblado con esa
regla, el bloque descomprime **65 536 B idénticos** a los de `dev/nflasha3` del paquete oficial
(comprobado byte a byte con el decodificador de `fwtool`).

**(d) El arreglo y lo que desbloquea.** `pg_de_grupo` pasa a repartir por página del grupo:

```c
uint32_t pgr = page * nplanes + plane0 + i;      /* antes: page + i / nplanes */
*b = grp_blk(grp, pgr % nplanes, NULL);
*p = pgr / nplanes;
```

Medido con el binario corregido (`runs/ldec184c`, 841 `ldec`): la etapa 1 copia la WBI **y** el
`av-cam.bin` (`image 0x03c00000 bytes staged, av-cam 0x00ae5da4, idt_cam 0x000345e0`), entra en la etapa
2 (`LD3: Load Image WBI1 MODE#11 … resume vector 0x800523bc`) y el frío llega al userland
(`runs/arr184`: **338 trozos de `ulog`**, pantalla de disparo con el aviso de fecha por delante, porque
esa NAND no tiene reloj). La regresión queda en `tests/emu/test_nand_grupo_dos_planos.py` (compila
`pg_de_grupo` tal cual y fija el orden; falla con la fórmula vieja, verificado).

**`184` entra en `orden.txt` (la última) y es el defecto.** Con el devinfo de la cámara —no
`A6K_DEVINFO=antiguo`— y el paquete 4.28, la escalera por USB **sella**: cinco pasos
(`OFF_BY_BIS` → `prof` ×2 → `WBI0`) y `SSBI Create Completed!` a los 3,65 s del último arranque
(`runs/esc184`, `devinfo_fiel: true`). La aceptación completa con ese modelo (`build-acept184c`)
da **12 pasos en verde, 0 rojos y 3 bloqueados con causa**: `arranque_frio` por opt-in (`A6000_FRIO=1`),
`verifica` porque falta la referencia 3.80 (`analysis/gui/g22/base-380.tar`, no versionada) y
`funcion_pp` por D-08.

**Lo que hay que saber antes de usarlo:** cambia la geometría del chip, así que las NAND de antes
(4096 B de página) **no se abren**: hay que reprovisionar. Los `runs/` anteriores son historia y se
quedan como están.

**Dos averías del propio arnés, encontradas por el camino y arregladas:** el paso `verifica` de
`aceptar.py` le pasaba el `.dat` al verificador (que come un `firmware.tar`) y moría con `TarError`; y
el primer disparo tras un rato de inactividad se lo comía el invitado (`build-acept184b`: `foto` sin
fichero con la pantalla de disparo delante), así que ahora se reintenta tres veces antes de darlo por
rojo.

**D-33 en frío: no era una divergencia, era el autoapagado de la cámara.** Vuelto a medir el frío con
`rtc-persist` y el parche `188` (`runs/d33g1`), a los 89,7 s de `ulog` sale
`[M_ROOT] setCautionOffFactor() OffFactor : OFF_BY_APO1` y la línea de apagado del modelo
(`factor 8`, `power-off line p0.10 low`, `stay off`): es el **autoapagado por inactividad de la propia
cámara** (factor 8 = APO1, `k_upm_mss_apo_cb` de `upm.ko`), no una decisión del modelo, y por eso la
captura a 140 s sale negra. Medido **a los 45 s** con `scripts/emu/prueba_d33_intro.py` corregido
(`runs/d33-frio`): pantalla de disparo (`negra` no, `dialogo` no, `ulog` 354), aviso **no**, y foto de
**6000×4000 en 3,1 s** con la hora que puso el usuario en el asistente (2014-01-02 01:05) — la hora no
se reinicia. La cámara real lo confirma (dato del usuario, 07-12: con la pila interna buena, sacar la
batería conserva la hora y no hay aviso; el que la pierde es el CFW). El arnés sigue arrancando la
instalación con `rtc-lost=on`, así que un CFW nuevo vuelve a pedir la fecha como la cámara. C-22 queda
**respondida por el usuario** y D-33 **cerrada**.

**(e) El frío con la cadena entera y la pila final (07-12, `runs/d33-final`).** `prueba_d33_intro.py` sin
`--solo-dos`, sobre una copia de la NAND sellada con `184`, hace los cuatro tiempos: el arranque 1 pide
el aviso (`dialogo True`, `ulog` 335), recorre el asistente, **apaga limpio** (`apagado_limpio: True`,
`OFF_BY_KEY` = factor 7), **enciende en caliente** (`power-on, HOT resume (DDR kept) -> 0x800523cc`,
`DATE[2]`) y **apaga otra vez** (`apagado_final: True`). El arranque 2 —en frío, mismo `rtc-persist` y
misma memoria del sub-micro— se mide a los **45,1 s**: `dialogo False`, `negra False`, `ulog` 350,
`apo []` (ni `OFF_BY_APO` ni `factor 8`) y foto `DCIM/10140102/DSC03046.JPG` de **6000×4000** con
`DateTime 2014:01:02 00:02:06` en **3,2 s**: la hora que se puso en el arranque 1.

**Control: un CFW nuevo vuelve a pedir la fecha** (`runs/d33-control`, `scripts/emu/prueba_cfw_nuevo_pide_fecha.py`).
Una copia de la NAND que selló la escalera con `184` —sellada el 07-12 con el devinfo de la cámara y con
`rtc-lost=on`, que es como queda una cámara recién actualizada— arranca **sin** `rtc-persist` y el aviso
sale a los **20,1 s** (`dialogo True`, `negra False`, `ulog` 260, factor `OFF_BY_BIS`): `188` no le
regala la hora a un CFW que no la tenía.

**Dos cosas del arnés, medidas y arregladas por el camino.** (1) Tras aceptar «PlayMemories» el invitado
**se suspende** (`PM: Syncing filesystems ... done`, `Suspending console(s)` en el anillo) y una pulsación
de palanca de 300 ms se pierde: `runs/d33-final-1` se quedó sin apagado, sin caliente y sin apagado final,
con la pantalla negra y el `P` de la transición. `Sesion.apaga` mantiene ahora la palanca 600 ms y
reintenta tres veces (`tests/emu/test_palanca_reintenta.py`). (2) El frío **después de un ciclo en
caliente tarda más de 45 s** en pintar (mantenimiento de la NAND: en `runs/d33-final-2` a los 45 s seguía
negra), así que la espera es adaptativa: mide a los 45 s y solo alarga hasta 80 s mientras la pantalla
siga negra (`medido_a_los_s` va en el resultado).

### 17.11 Limpieza del registro, la SD de la cámara y el error de temperatura del imager (07-12-2026)

Tres bloques, cada uno con lo que se midió y lo que quedó abierto.

**(a) El registro, al día.** Cinco fichas se cierran con la evidencia que ya existía y una sale de la
pila:

| Ficha | Qué la cierra |
|---|---|
| **D-15** (tabla SDM y `ldec`) | el termistor de caja: con `170` (caja `0x027D`) y `186` (caja 655, batería 103) el CFW arranca hasta la UI (`runs/box-cfw`: `klog` 1576, `ulog` 335, pantalla con contenido); la tabla y el `ldec` ya estaban medidos fieles (`test_ldec_fidelidad.py`, 65 536/65 536 B) |
| **D-17** (suspensión → apagado en frío) | `runs/box-cfw` y `runs/esc184` no vuelven a dar `sus_error 1`: la cadena era térmica (`OFF_BY_BOX_THERMAL`) |
| **D-16** (reinicio del SoC) | `runs/esc184/vm/qemu.log` trae `R_REQ#1` y tres `power-on after OFF_BY_BIS (DDR kept)` encadenados hasta `SSBI Create Completed!` (5 pasos, `sellada: true`) |
| **D-18** (`escalera --updater` no instala) | **ACOTADA**: eso es el actualizador esperando al PC, no la escalera; el camino comparable (`escalera … --usb`) sella (`runs/esc184`) |
| **D-19** (`devinfo` de provisión y de arranque) | el defecto es el de la cámara (`182`) y lo usan las dos mitades (ninguna pone `A6K_DEVINFO`); `runs/esc184/escalera.json`: `devinfo: camara`, `devinfo_fiel: true` |
| **D-28** (el aviso vuelve tras la primera foto) | era D-33: con el asistente completo y `188`, `runs/d33-final` da `dialogo False` **y `dialogo_tras_foto` False** y la foto sale en 3,2 s |
| **C-21** (volcado físico del chip) | **no hizo falta**: la geometría salió de los registros del controlador y del `init_param` del eSRAM; `184` sirve el chip y el frío llega al userland |

**`113-nand-devinfo-defecto-escalera` sale de la pila** (a `experimental/`, con nota en su README). Medido,
no supuesto: su hunk lo pisaba entero `182`, y una copia nueva del árbol de referencia con la pila
**sin** `113` produce el **mismo** `sony_a6000.c` que el árbol montado —el `diff` es un comentario— y
ningún otro fichero cambia (`diff -rq` excluyendo `build/`: solo `.orig`). La corrida de control con ese
binario (`runs/esc-sin113`) instaló el firmware por USB al 100 % pero **no llegó a encadenar la
escalera**: a los 5 min seguía en `stage 1`, con `klog`/`ulog` a cero; se cortó a los 25 min y no se usa
como prueba de sellado (el sellado es `runs/esc184`, y la equivalencia de fuentes es lo que sostiene que
sea el mismo modelo). `A6K_QEMU=<ese binario>` sobre la NAND sellada arranca igual (`runs/boot-sin113`).

**(b) La temperatura del imager: medido el síntoma, no la causa (queda `NO_VERIFICADO`).** En la pantalla
de disparo el invitado escribe `[CAMERA_MAIN_IM]: Error : GetImagerTemperature` **una vez por segundo**
(`runs/imp-temp`: 58 en 58 s de `ulog`; `runs/arr184`: 91 en 91 s). Se descartaron midiendo las dos
causas fáciles: con `-d unimp` hay **0** accesos sin decodificar y con `-trace enable=cxd_p2s_*` hay **0**
transferencias del serializador del imager en 40 s con 30 errores (`runs/imp-p2s`) → no falta ningún
dispositivo: av-cam **lee un valor de un registro modelado y lo rechaza**. La cadena estática llega hasta
el slot `0x6c` del objeto imager (`analysis/s129_camera_main_im/camera_main_im.md` §5); la sesión REA de
esta máquina cargó `av-cam.bin` (sha256 `b60c845c…`) con **base 0** y no resuelve ni `0x43c936a3` ni su
desplazamiento `0x7536a3`, así que el registro y el formato quedan sin identificar. **No se toca el
modelo**: inventar un valor en un registro que no se sabe leer es peor que el error. Ficha
`EMU-FID-TEMP-IMAGER` (ABIERTA, `NO_VERIFICADO`) y dato de cámara **C-23** (el valor del IMX210 en reposo
y cómo lo empaqueta el driver).

**(c) La SD es la de la cámara (D-04 cerrada).** `completa.sd_crea` crea ahora una imagen **dispersa** de
62 748 672 sectores —31 374 336 KiB, exactamente el `250 10 31374336 mmca10` de la cámara— con MBR tipo
`0x0C` en el 8192, `mmca10p1` de 62 740 480 sectores (31 370 240 KiB, `250 11 31370240`), FAT32 de 32 KiB
de clúster y el árbol de C-08 (`sd_mksd`, espejo de `tools/mksd.py` porque el de referencia solo acepta
GiB enteros). Son 32 127 320 064 B: el invitado la clasifica **SDHC** (`libInfraMediaCommon+0x10770` →
`0x8201`; `libInfraFsys+0x24d14` → clase **0x8401**), no SDSC ni SDXC. Lo que hubo que arreglar en el
modelo: QEMU exigía que la tarjeta fuera **potencia de 2** (`hw/sd/sd.c`, regla del CSD v1) y rechazaba
la de la cámara con `Invalid SD card size: 29.9 GiB`; `189-sd-capacidad-de-la-camara.patch` la admite
cuando es SDHC/SDXC y múltiplo de 512 KiB, que es lo único que el CSD v2 necesita. Medido: arranque con
la tarjeta, `mmca10: p1` en el anillo, pantalla de disparo y foto **6000×4000 completa** (708 710 B) en
`runs/sd-camara`; la aceptación completa con esa tarjeta da **12 verdes y 0 rojos** (`build-acept-sd`).
La imagen ocupa **73 MiB reales** (de 30 GiB nominales) y se borra al acabar cada corrida. Rutas por
clase y tamaño: `libObj+0x942156` inhibe el formato de película para cualquier FS ≠ exFAT y para exFAT
solo con clase en `{0x8004,0x8005,0x8402}`; con `0x8401` el comportamiento es el de una SDHC real, así
que no cambia ninguna ruta (medido en el arnés de UI, §5.38 de `docs/gui/g22-avcam-puente.md`).

**(c) Correcciones del 07-12: la temperatura del imager, medida en vivo (D-34, C-23).** El error
`[CAMERA_MAIN_IM]: Error : GetImagerTemperature` no era un dispositivo que faltara ni el serializador
P2S: era **el valor**. La implementación está en `0x435434A8` (Thumb), colgada del slot `0x6C` de la
vtable `0x43FCC090`, y hace tres cosas:

1. Pide dos punteros a `0x43561508` (`man->vtbl[0xb8](0xF900E0)` y `(0xF900D9)`) y con ellos llama a
   `0x43B5E098`, que si el primero es ≤ 1 salta a `0x4398EE14`: `base + ((a<<10) + b)*4 + 4`, un `ldrh`.
   `base` es el literal `0xF2406010`, o sea **el ADC del CXD90014**: unidad `a`, canal `b`,
   `0xF2406014 + 4*b` — el registro de resultados del modelo (`hw/misc/cxd90014_adc.c`).
2. Convierte la cuenta a temperatura con la NTC del literal pool: `3.1` V (`0x43543550`), `1023.0`
   (`0x43543554`), `4700.0` (`0x43543558`), `10000.0` (`0x4354355C`), `298.15` (`0x43543560`), `273.15`
   (`0x43543564`) y β = `3380.0` en `0x43543518` (`0x40AA680000000000`); el logaritmo es `0x439BE38C`.
3. Si `3.1 - x*3.1/1023 == 0` devuelve **código 5** con `*out = 0`. Eso solo pasa con `x = 1023`.

Medido con gdb sobre la máquina en marcha (`-s`, NAND sellada, `runs/temp-gdb3/gdb.txt`): en
`0x435434C6`, justo después de la llamada al ADC, **`x = 1023`, `a = 1`, `b = 11`** y la lectura en
`0xF2407040` vale `0x03FF` — el defecto del canal (nadie lo tocaba). Es decir: el imager reporta su
termistor en **ADC 1.11** y el modelo lo tenía a fondo de escala. `-d unimp` con 0 líneas y la traza
`cxd_p2s_*` con 0 transferencias ya lo habían descartado como dispositivo ausente.

Arreglo: parche **`190-termistor-imager-adc.patch`**, `cxd90014_adc_set_idle(s->adc[1], 11, 0x28F)`.
655 cuentas son 1.985 V, 8.36 kΩ y **29.8 °C**, y el número viene de un dato de la cámara: el código
vivo del termistor en `upm.data` del 06-12 (PA `0x8d0d4940 +0x390 = 0x028F`, el mismo que usa `186`
para la caja). Que el canal del imager traiga exactamente ese número solo se puede leer en hardware,
así que queda como lo único pendiente de C-23.

Verificación (`runs/temp-verifica`): pantalla de disparo, **120 s seguidos con 0 errores**
(`medida.json`: `errores_2min: 0`, `ulog: 314`), pantalla **no negra** y sin diálogo, y la foto
`DCIM/10040101/DSC04308.JPG` en **0.51 s**. Regresión: `tests/emu/test_temperatura_imager.py` (la
fórmula, que 1023 divide por cero, el valor del parche y la dirección `0xF2407040`). Y la autoprueba con
`190` (`runs/prueba-190/prueba.json`) abre el menú y deja la foto en la SD; su `menu_cierra: false` es el
autoapagado del monitor con la cámara sin tocar (D-24, mitigado en el arnés), no el ADC: la captura
`2-cerrado.png` tiene 45 colores y brillo 9,3, la firma del monitor apagado.

**(d) La escalera por USB, dos veces desde cero con el binario de HEAD (D-18b, D-35).** Quedaba una duda
abierta: la corrida de control del 07-12 sin `113-nand-devinfo-defecto-escalera` (`runs/esc-sin113`)
instaló al 100 % por USB y **no encadenó**. Antes de dar el parche por bueno se repitió la escalera dos
veces desde cero con el binario de HEAD, el mismo que ya no lleva `113`:

| corrida | instalación | sellado | evidencia |
|---|---|---|---|
| `runs/esc-h1` | 100 % «Done» (el primer intento se cayó con `Device detached` y el reintento del arnés lo completó) | **sí** — `sellada: true`, devinfo `camara`, cinco pasos | `escalera.json`, `klog.txt` con `SSBI Create Completed!` |
| `runs/esc-h2` | 100 % «Done» | **sí** — `sellada: true`, devinfo `camara`, cinco pasos | `escalera.json`, `klog.txt` con `SSBI Create Completed!` |

Las dos sellan con el **devinfo de la cámara** (`devinfo_fiel: true`), así que la ausencia de `113` no
cambia nada y `runs/esc-sin113` fue un caso aislado. Qué le pasó, con sus marcas: el `usb-1.log` llega a
«Done» (13:44:18), el invitado hace el `power-on (DDR and IRAM cleared)` de después de instalar —con
`KEY_L#201`, que es el valor **normal**, también en las corridas buenas— y su `vm/qemu.log` se queda en
`stage 1 (loader)` sin escribir una línea más hasta que el arnés lo termina (13:49:18). Un `stage 1`
normal tarda ~1 s, así que **el encendido en frío se atascó**: una de cada cuatro instalaciones. No es
del binario (la pila sin `113` compila el mismo `sony_a6000.c`, medido con `diff`), y queda como **D-35
(ABIERTA, sin causa medida)**, con la forma de detectarlo: `avance.json` en una sola fila con `klog: 0`
y el `qemu.log` parado en `stage 1 (loader)` más de 2 min.

De paso quedó cerrada **D-12** (el userland que se quedaba en `init (1)` en una NAND del CFW
provisionada desde el PC): con la pila de hoy ese mismo escenario arranca —`stage 2 — kernel … from
NAND`, `klog` 1 577 líneas, `init: sí` y **`ulog` 321 trozos** con `[CAMERA_MAIN_SYNC]` a los 109 s— en
`runs/d12-cfw428/arranque.log`. Lo que cambió desde la medida del 05-12 es la geometría del chip (`184`)
y el reloj (`185`/`188`).

### 17.12 Los cuatro cierres del 07-12 (tarde): valor provisional, mapa del ADC, aceptación y el atasco de `stage 1`

**(a) D-34 pasa a «causa cerrada, valor provisional».** Lo que quedó arreglado el 07-12 es la **causa**
(el ADC de la unidad 1, canal 11, ya no está a fondo de escala y `GetImagerTemperature` devuelve 0 con una
temperatura); el **número** es provisional: 655 (0x028F) es el código del termistor **de caja** medido en
`upm.data`, no la lectura del sensor del imager. Se queda porque cae en la banda térmicamente inocua
(1.985 V, 8.36 kΩ, 29.8 °C) y quita el error de una vez por segundo, y lo sustituirá la ficha nueva
**`EMU-FID-TEMP-IMAGER-VALOR`** (ABIERTA, `NO_VERIFICADO`) en cuanto la cámara diga qué trae PA
`0xF2407040`. El parche `190` lo dice en su comentario y `tests/emu/test_temperatura_imager.py` lo exige:
la ficha tiene que existir, estar ABIERTA y estar nombrada en el parche.

**(b) Qué lee el ADC, medido en bytes.** Barrido de las constantes `0xF2406000/6010/6014` y
`0xF2407000/7014/7018` sobre los **63 `.ko`** de `nflasha15`, `vmlinux.bin` y `av-cam.bin`: **solo
`av-cam.bin`** toca el ADC — `input.ko` no tiene ni una, y decodifica las teclas con su tabla `key_tbl`
(cadenas `*** ADC KeyConfig ***`, `kbd: select adc`, `proc getkey mode`), valores que le llegan del
driver. El accesor de un canal es `0x4398EE14(a,b)` = `u16` en `0xF2406010 + ((a<<10)+b)*4 + 4`, y hay:

| quién | qué lee | para qué |
|---|---|---|
| `0x4398E470` | unidad 1, canales **0..11** | barrido a un array de 12 `u16` + `bl 0x435611D4` |
| `0x4398E4A0` | unidad 0, canales **0..11** | lo mismo con `movs r0,#0` |
| `0x435434A8`, `0x436D64xx`, `0x43721974`, `0x437D5204` | **unidad 1, canal 11** | temperatura del imager (cargan el par `0xF900E0`/`0xF900D9`) |
| `0x43A0B9C0` | unidad 0, canales **6 y 7** | sensor de postura (umbrales `0x1D1`/`0x210`) |
| escaleras de tecla (modelo, tabla de `Backup.bin`) | unidad 1, **0..4** (RET 45, UP 182, LEFT 356, DOWN 520, RIGHT 686) y unidad 0 **canal 0** (AEL 182, Fn 356, C1 520); dial en unidad 1 **2 y 3** | teclas y dial |
| batería | no va por el ADC | upm/InfoLithium (`upm.data +0x370`, parche `186`) |

**655 no cae en ninguna banda de tecla**: el canal 11 no es canal de tecla, solo lo leen las cuatro
envolturas de temperatura y lo copia el barrido de los 12; medido, 120 s en la pantalla de disparo con
foto no produjeron ni una pulsación (`runs/temp-verifica`, `runs/prueba-190`).

**(c) Aceptación completa con `190` y dos averías del arnés.** La primera pasada (`runs/acept-190`) salió
`NO LISTO` con `foto`, `cola`, `fn`, `menu` y `apagado` en rojo y dos causas del **arnés**, no del modelo:

* **La foto existía y no se veía.** La tarjeta de la cámara del 06-12 trae `DCIM/10040101/DSC04308.JPG`
  (C-08) y el invitado escribe su primera foto **con ese mismo nombre** (`mdir` de la tarjeta al acabar:
  3 506 176 B, 15:49), así que el arnés —que comparaba **nombres** con `sd_lista`— no veía ninguna foto
  nueva. Arreglado con `sd_fotos`/`sd_nuevas` (nombre **y** tamaño declarado en la FAT) y con
  `tests/emu/test_sd_camara.py::test_la_foto_se_detecta_por_tamano_y_no_solo_por_nombre`.
* **`despierta()` no despertaba.** Cortaba en `negra()` (<8 de brillo) y la pantalla apagada/atenuada de
  esta cámara mide ~9 con 45 colores: pasaba el filtro sin despertar y las teclas se perdían. Ahora el
  umbral es de **brillo** (<20 → `system_wakeup`), y de cada espera se guarda en el JSON la serie de
  brillos, el **PC de la CPU 0** y la última línea del klog (`pasos.pantallas.despertares`), que es lo
  que hacía falta para distinguir «monitor apagado» de «invitado colgado».

**(d) La aceptación, medida a fondo: los rojos no son del modelo térmico.** Con los dos arreglos del
arnés, la aceptación se repitió dos veces (`runs/acept-190c`) y siguió en `NO LISTO` con `foto`, `cola`,
`fn`, `menu` y `apagado` en rojo. Lo medido, que descarta a `190`:

| corrida | tarjeta | binario | disparo | pantalla tras el disparo |
|---|---|---|---|---|
| `runs/acept-190c` | la de la cámara (trae `DSC04308.JPG`) | con `190` | **ninguna foto** | negro (brillo 0.2) |
| `runs/prueba-corto` | la de la cámara | con `190` | **ninguna foto** | negro (brillo 0.2) |
| `runs/sd-vacia` | formateada **sin** fotos | con `190` | **ninguna foto** | 16.7 → 11.9 |
| `runs/sd-vacia-sin190` | formateada **sin** fotos | **sin `190`** | **ninguna foto** | 16.7 → **0.3** |

Es decir: **el disparo no escribe JPEG ni con ni sin `190`, ni con la tarjeta de la cámara ni con una
vacía**, así que no es el ADC ni un choque de nombres. Lo que sí queda medido del estado del invitado es
que **no está colgado**: en `runs/acept-190c` el `pc` de la CPU 0 es `0x40049e9c` (el reposo `WFI` que el
modelo ya documenta) y el último `klog` es de los 18 s, con `ulog` 250-320: el userland vive y el
invitado está esperando. Queda como **D-36** (ABIERTA) con la sospecha anotada: la NAND sellada
`runs/esc184/escalera.nand` se ha arrancado ~30 veces hoy y la cámara la escribe en cada arranque (D-21),
así que el estado puede haber derivado; comprobarlo pide una escalera nueva (30 min) y volver a medir el
disparo sobre esa copia.

**`menu_cierra` no era el monitor apagado.** Con el arnés arreglado, la medida es
`brillo_antes_de_despertar: 10.0` → `brillo_despues: 9.3` con `ulog: 321` (`runs/prueba-corto`): la
pantalla **estaba encendida** antes de despertar (10.0, no 0), así que el `menu_cierra: false` es una
diferencia real de la UI (el menú no vuelve a la pantalla de disparo en 12 s con esta NAND), no D-24. En
`runs/acept-190` sí había pantallas de 973 B y brillo 0.0: ésas sí eran monitor apagado.

**(e) D-35: ocho arranques en frío, ninguno atascado — y el criterio del contador estaba mal.** El
contador nuevo (`completa.arranques_frios`, `tests/emu/test_arranque_frio_rep.py`, opt-in con
`A6K_LOOP_FRIO=1`) hizo **8 arranques en frío sobre copias de la NAND sellada** con `A6K_DEBUG_CONSOLE=1`
y `A6K_TRACE=cxd_nand_*` (`~/.cache/a6000-emu/emu-fidelidad/a6000-qemu/runs/loop-frio-20261207-165014`,
`loop.json`): **8 de 8 llegaron al userland** en 4-8 s de etapa 1 (`LD3: Load Image` en el `qemu.log` de
las ocho, `ulog` 305-319, `klog` 107-398). Cero atascos. El «atascado: true» que salió en `loop.json` era
del **detector**, no del invitado: buscaba «stage 2 — kernel» y una NAND sellada reanuda por **LD3**, no
por `stage 2`; queda corregido (vale cualquiera de las dos marcas) y el test lo vigila. Con eso, el
atasco de `runs/esc-sin113` (1 de 4, justo después de instalar por USB) **no se reproduce** en arranques
de proceso nuevo: si vuelve, hay que cazarlo en el encendido que sigue a la instalación, y el contador ya
guarda el `PC` de las cuatro CPU y la cola de la traza para ese caso.

**(f) D-36, bisecado: es la tarjeta de la cámara (CSD v2), no `190` ni la NAND.** Con el detector nuevo
(`sd_fotos` por **contenido**, sha256, porque la foto de la plantilla mide los mismos 3 506 176 B que el
JPEG del invitado — el mismo falso positivo de `runs/temp-verifica`), sobre copias de
`runs/esc184/escalera.nand` y con `runs/d33-final` como última foto real (3,2 s, SD de 4 GiB, antes de
`189`):

| corrida | tarjeta | binario | disparo |
|---|---|---|---|
| `runs/bis-c-sin190-4gb` | 4 GiB | sin `190` | **foto**: `DSC04309.JPG` en 88,3 s |
| `runs/bis-d-actual-4gb` | 4 GiB | actual (`189`+`190`) | **foto**: `DSC04309.JPG` en 64,2 s |
| `runs/bis-b2-camara` | la de la cámara (30 GiB) | actual | **ninguna**; pantalla de disparo (16.7) → negra (0.2) |
| `runs/bis-b-camara-traza` | la de la cámara | actual | **ninguna**; la traza `sdcard_*` **no tiene ni un CMD24/CMD25**: solo `CMD18/CMD13/CMD12` (lecturas) |

Así que `190` queda descartado (sin él, con 4 GiB, la foto sale) y lo que cambia el comportamiento es la
**tarjeta**: 4 GiB es *exactamente* `SDSC_MAX_CAPACITY` (CSD v1, SDSC, clase `0x8400`), mientras que la de
la cámara (62 748 672 sectores, 29,92 GiB útiles) es **CSD v2/SDHC, clase `0x8401`**. El BPB de las dos
está sano (`sec_per_cluster` 64, `tot_sec32` 62 740 480, `fatsz32` 7 658 para 980 064 clústeres), así que
no es el FAT: **el driver del invitado no llega a mandar la escritura con una tarjeta de alta capacidad**,
y ahí se queda D-36: el siguiente paso es ver qué campo del CSD/OCR/SCR lee `libInfraMediaCommon`/`mmca`
para decidir que no escribe (con `190` y `189` fuera de la lista de sospechosos).

**(g) Verificaciones invalidadas por los falsos positivos.** Se dieron por buenas con la tarjeta de la
cámara y el detector por nombre: **D-04/`189`** (`runs/sd-camara`: «foto completa 6000×4000 en 4,68 s»;
la medida era el `DSC04308.JPG` de la plantilla) y **D-34/`190`** (`runs/temp-verifica`: «foto en 0,51 s»;
el mismo fichero). Ninguna de las dos prueba ya lo que decía: la foto de verdad, con el detector por
contenido, **no sale con la tarjeta de la cámara** y sí con una de 4 GiB. La aceptación `build-acept-sd`
(12 verdes) queda en la misma duda: su paso `foto` usaba la detección por nombre.

**(h) La aceptación, sin rojos (`runs/acept-190d`).** Con la espera en **300 s** (el defecto nuevo de
`aceptar.py`) y los detectores por contenido, la aceptación completa con la pila actual y la tarjeta de la
cámara da **14 pasos medidos en verde y 0 rojos**: `pila`, `devinfo`, `inject`, `arranque`, `ui`, `estado`,
**`foto` (`DCIM/10040101/DSC04309.JPG`)**, `cola` (a ceros como la cámara, C-19), `pantallas`, `fn`, `menu`,
`funciones`, `apagado`. Quedan **tres bloqueados, ninguno del modelo**: `arranque_frio` (opt-in, 3 saltados),
`verifica` (falta la referencia 3.80, `analysis/gui/g22/base-380.tar`, que no está versionada) y
`funcion_pp` (**D-08**: el ISP emulado no aplica el Picture Profile). El veredicto sale `NO LISTO` y no
`LISTO` solo por esos bloqueos: no hay ni un `FAIL`.

### 17.13 La foto tarda 64 s: el rojo de verdad (D-36 abierta otra vez)

**(a) Lo que se midió, con copias de `runs/esc184/escalera.nand` y detector por contenido**

| corrida | tarjeta | tiempo a pantalla de disparo | del disparo al JPEG |
|---|---|---|---|
| `runs/d33-final` (pila `86231875`, antes de `189`) | 4 GiB | 45 s | **3,2 s** |
| `runs/t-camara-hoy` | la de la cámara (29,92 GiB) | >420 s sin estabilizar (brillo 8,9) | **64,2 s** |
| `runs/t-4gb-hoy` | 4 GiB | >420 s sin estabilizar | **64,4 s** |
| `runs/t-camara-sin-foto` | la de la cámara **sin** las fotos del volcado | >420 s sin estabilizar | **64,1 s** (`DSC03046.JPG`) |

Tres conclusiones que tiran las hipótesis anteriores: **no es el tamaño de la tarjeta** (64,4 s con 4 GiB),
**no es la foto del volcado** (64,1 s con la tarjeta limpia; lo único que cambia es que el invitado ya no
reutiliza el nombre `DSC04308` y escribe `DSC03046`), y **no es `190`** (`runs/bis-c-sin190-4gb`). Lo que
queda es que **el disparo es ~20 veces más lento que en `runs/d33-final` con la misma NAND**, y eso es la
regresión que D-36 tiene que cerrar. La aceptación `runs/acept-190d` se dio por buena con la espera de
300 s: era esconder el rojo, y la espera vuelve a **180 s** (`aceptar.py`) y **150 s** (`completa.prueba`).

**(b) `zma0` y la SD: lo medido hasta ahora.** En la traza `sdcard_*` de una corrida completa con la
tarjeta de la cámara (`runs/bis-b-camara-traza`) hay **33 `CMD18`, 2 `CMD17`, 43 `CMD13`, 33 `CMD12`, 5
`CMD6`, 1 `CMD0/2/3/8/9/16`** y **ni un `CMD24/CMD25`**: el invitado lee poco y en multi-bloque, así que
**no se pasa minutos leyendo la tarjeta** — el tiempo se va en trabajo de CPU del propio invitado, con
`zma0: job #N` (127 descompresiones en `runs/acept-190c`) detrás. Queda por medir, con la traza también de
`sdhci_*`, cuántos bytes por segundo sirve el modelo y si el atasco está en la descompresión del índice o en
la decodificación del JPEG; y comparar con la cámara (su klog no trae marcas de `zma0`, así que la
comparación es por tiempo total: la cámara llega a la pantalla de disparo en segundos).

**(c) Arreglos de esta vuelta.** `sd_crea` ya **no copia las fotos del volcado**: una tarjeta recién
formateada no las tiene y el invitado se pasaba decodificando la del volcado. Y el detector de foto es por
contenido con `foto_valida` (>1 s). Ni lo uno ni lo otro arregla el tiempo: la causa sigue abierta.

**(d) Qué era de verdad (07-12, noche; premisas corregidas por el usuario).** `runs/d33-final` **sí** usó la
misma NAND: en `86231875` `prueba_d33_intro.py` copia `nand_sellada()`, que desde `43cdfb67` es
`runs/esc184/escalera.nand`. Y el aviso de área/fecha/hora en cada arranque **es fiel**: `aceptar.py`,
`completa.listo`, `camara.listo` y `tiempos_arranque` arrancan sin `rtc-persist` ni `submicro-mem`, así que el
reloj está perdido —como una cámara recién instalada, que también pregunta— y con el aviso en pantalla el
disparador no hace nada (D-28). Los 86-96 s y la ausencia de JPEG eran eso, no el pipeline.

Para medir el disparo hay un perfil «cámara en uso»: `runs/esc184/perfil-camara/{perfil.nand,reloj.bin}`
(solo lectura), preparado una vez con el arranque 1 de `prueba_d33_intro.py` (asistente completado, apagado,
caliente, apagado). `completa.perfil_camara()` / `copia_perfil()` lo copian y
`tiempos_arranque("perfil", …)` mide sobre copias con `-M rtc-persist=…,submicro-mem=…`. Medido así, en frío,
con `sd_fotos` por sha256 y `foto_valida` (>1 s), sobre copias de la maestra:

| corrida | binario | tarjeta | pantalla de disparo | del disparo al JPEG |
|---|---|---|---|---|
| `runs/a-86231875-4gb` | `86231875` | 4 GiB | 22,5 s | **3,52 s** |
| `runs/a2-86231875-4gb` | `86231875` | 4 GiB | 18,2 s | **4,02 s** |
| `runs/e-sin190-4gb` | `86231875` + 189 | 4 GiB | 48,6 s | **4,02 s** |
| `runs/e2-sin190-4gb` | `86231875` + 189 | 4 GiB | 20,2 s | **4,52 s** |
| `runs/d-head-camara` | HEAD (189+190) | la de la cámara | 32,5 s | **sin JPEG** |
| `runs/d2-head-camara` | HEAD | la de la cámara | 30,5 s | **3,52 s** |
| `runs/f-sin190-camara` | `86231875` + 189 | la de la cámara | 31,0 s | **sin JPEG** |

De ahí salen cuatro cosas medidas: **(i) no hay regresión de 20×** — la foto tarda 3,5-4,5 s con los dos
binarios y las dos tarjetas, en línea con los 3,2 s de `runs/d33-final`; los «64 s» eran el aviso de fecha;
**(ii)** la tarjeta de 4 GiB y la de la cámara dan lo mismo, así que la capacidad no manda en el tiempo;
**(iii)** `189` y `190` no lo cambian (con y sin ellos, 3,5-4,5 s); y **(iv)** queda un fallo **intermitente**:
en 2 de 7 corridas (`d`, `f`) el disparador **no produce JPEG** —la tecla perdida que `aceptar.py` ya reintenta
tres veces— y es lo único que le queda a D-36. `zma0` no discrimina: 127 trabajos en todas las corridas (254 en
una), y el codificador de la cámara (`cxd90014-sa`) cachea el escaneo por tamaño y tablas, así que no es él.

**(e) Cierre del 08-12: 8 de 8 sobre el perfil, la aceptación sin rojos y los «sin JPEG» eran el vigilante.**
Bucle de 8 arranques en frío sobre copias del perfil «cámara en uso» con la tarjeta de la cámara, dos QEMU a la vez
(`runs/d36-bucle/bucle.json`, guion de un solo uso): **8/8** llegan a la pantalla de disparo (confirmada: ni negra ni
diálogo) en **22-41 s** y hacen la foto **al primer intento** en **3,6-4,4 s** (uno solo: 2,8-3,2 s, `runs/d36-tiempos.json`).
Los dos arranques lentos (38 y 41 s) son los que tuvieron un reinicio del vigilante a los 11 s. Y los dos «sin JPEG» de
la tabla anterior tienen un `cxd4115-wdt: watchdog expired` en la ventana del disparo (`runs/d-head-camara` a 35,5 s,
`runs/f-sin190-camara` a 33,0 s): la máquina se reinicia y la pulsación cae en el arranque. No hay tecla perdida; hay
un vigilante que salta donde la cámara no lo hace → **D-37** (24 de 222 `qemu.log` de `runs/` lo tienen).

| medida | resultado |
|---|---|
| aceptación sobre el perfil (`runs/acept-perfil`) | 14 PASS, 0 FAIL; BLOQ `arranque_frio`, `verifica`, `funcion_pp`; `foto` `DSC03046.JPG`; `primera_vez` pide la fecha |
| D-34 reverificado (`runs/reverif-perfil`) | 0 `GetImagerTemperature` en 2 min |
| D-04 reverificado (misma corrida, SD de 31 374 336 KiB) | foto nueva 6000×4000 en 4,0 s, sin vigilante |

D-36 y `EMU-FID-RE-VERIF` quedan cerrados; lo que sigue es `EMU-FID-WDT` (D-37). La cota del test de tiempos es
4,0 s (la referencia `runs/d33-final` da 3,2 s; con el anfitrión cargado sale 4,4 s, así que se mide con un QEMU solo).

### 17.14 TAREA 0: la pila vuelve a terminar en 190 (08-12-2026)

`191-hwtimer-tiempo-de-chip.patch` y `192-tlbi-rango-una-vez.patch` **no arreglan el vigilante** (D-37): en
`runs/d37-ablacion` el modelo base, el que lleva el 191 y el que lleva 191+192 reinician igual, unos **3 de cada
8** arranques. Quedan fuera de la pila: en `scripts/emu/maquina/experimental/` con la nota de lo medido, sin
línea en `orden.txt`, sin marcas `.aplicado-19*`, sin `tests/emu/test_hwtimer_tiempo_de_chip.py` y con
`tests/emu/test_ui_pinta.py` otra vez en «190 el último». El árbol de QEMU se revirtió a mano (los dos parches
en reversa, sin rechazos) y se recompiló (`qemu/build/qemu-system-arm`, 08-12 01:25).

**Comprobación de que el binario limpio arranca el perfil hasta la pantalla de disparo.** `runs/d37-base2`,
cuatro arranques del perfil «cámara en uso» con `completa.arranques_perfil(4, …, hilos=2)`:

| arranque | pantalla de disparo | foto | `watchdog expired` |
|---|---|---|---|
| b0 | 20,1 s | — | 0 |
| b1 | 20,2 s | **3,6 s** | 0 |
| b2 | 22,3 s | — | 0 |
| b3 | — (negra) | — | 0 |

Tres de cuatro llegan a la pantalla en ~20 s y **ningún** arranque reinicia por el vigilante en esta muestra, así
que el binario está sano. Quedan a la vista las dos intermitencias que hay que cerrar: **un arranque en negro de
cuatro** y **tres de cuatro disparos perdidos** (la tecla de D-36/D-28). Se conserva
`completa.arranques_perfil(n, raiz, hilos)` —pantalla confirmada, foto por sha256 (`foto_valida`) y conteo de
`watchdog expired`— con test de fuente en `tests/emu/test_tiempos_camara.py`.

### 17.15 El paso `verifica` vuelve a medir: la base 3.80 no faltaba, estaba sin rehacer (08-12-2026)

**(a) Qué bloqueaba y qué faltaba, con nombre y ruta.** El paso salía `BLOQUEADO` con

```
falta la referencia 3.80 de `verifica`: /home/nicolas/Documents/a6000/work/emu-fidelidad/analysis/gui/g22/base-380.tar (no está versionada)
```

y el bloqueo era **correcto**: `verifica_cfw428.py:194` saca de ese tar el `av-cam` de origen de los parches
(`orig = avcam(miembros(C.BASE_TAR)[N3])`, «3.80 CFW = 3.38 + tres estados») y sin él no se puede decir ni sí
ni no. Lo que no era cierto es que no se pudiera tener. Búsqueda hecha el 08-12 (sin QEMU, sin cámara):

| comando | resultado |
|---|---|
| `find /home/nicolas -xdev -name "*base*38*" -o -name "base380*"` | **ningún tar**: dos `base-380.tar` que son **symlinks rotos** (`work/emu-fidelidad` y `work/camara-integrado`) al mismo destino inexistente, `/home/nicolas/Documents/a6000/sony-a6000-electronic-shutter/analysis/gui/g22/base-380.tar` |
| `grep -rn "base-380"` en el repo | lo citan `build_cfw_completo.py:34`, `build_overlay_objetivos.py:44`, `build_cfw_film.py:93`, `aceptar.py:67` y cuatro informes; **nadie lo genera ni lo versiona** (`git check-ignore -v` → `.gitignore:124 analysis/gui/g22/*.tar`) |
| `find /home/nicolas -name "firmware.integrated.tar" -o -name "av-cam.integrated.bin"` | **sí están**, en `sony-a6000-electronic-shutter/analysis/e25-27/artifacts-338/` (fuera de este clon y fuera de git) |
| montajes `/run/media/nicolas/*` | vacío: el SSD `a6000-archivo` no está puesto, así que el `.dat` de entrega y su carpeta tampoco |

**(b) De dónde sale y cómo se rehace (9 s, sin instalar nada).** `scripts/g22/build_base_tar.py` ya era el
generador; lo que le faltaba era poder leer los artefactos fuera del árbol (`--desde DIR`). La receta, con sus
huellas, es esta:

| pieza | ruta | sha256 |
|---|---|---|
| 3.38 integrado (105 miembros, `part_image.sum`) | `analysis/e25-27/artifacts-338/firmware.integrated.tar` | `fa56ecfb0095e7f763fa070f19dc531e66b0fc3a2c8585b3d4a32f44e5b081b9` |
| `av-cam` del 3.38 (+ `g22.patch_tristate`: `cap+0x41c` = EFCS \| silent, 105 bytes) | `analysis/e25-27/artifacts-338/av-cam.integrated.bin` = `patch_tristate.SHA256_3_38` | `2e9a56a5cbcccbd26a08a4c153b5c1378fd19d770b6d3c30b2dc03bbb70f782e` |
| partición `nflasha3` de Sony (la que valida `build.load_originals()`) | `firmware/extracted/fw321/firmware.tar` | (la del 3.21, ya comprobada por el código) |
| **salida**: `analysis/gui/g22/base-380.tar` | 212 011 520 B, 105 miembros, `nflasha3` 11 489 280 B | **`ac842a74221984627da3834130b403b2269bb819d64e9741d4a56105e16c2ab6`** |

```bash
python3 scripts/gui/base_380.py --rehace          # resuelve los artefactos, genera y comprueba el sha256
python3 scripts/g22/build_base_tar.py SALIDA.tar --desde <artifacts-338>   # el generador, a mano
```

`scripts/gui/base_380.py` (nuevo) busca los artefactos en `$A6000_ARTEFECTOS`, en `analysis/e25-27/artifacts-338`
del repo, en `$A6000_ARCHIVO/…` y en cualquier clon hermano de `work/`, **solo los acepta con esos dos sha256**,
escribe a un temporal y renombra, y comprueba la huella de la salida. El tar sigue **sin versionar** (212 MB de
firmware de Sony): lo que se versiona es la receta y su huella.

**(c) La prueba de que la base rehecha es la de verdad, por bytes.** Un tar base puede tener el tamaño correcto y
estar mal. Lo que se midió, sobre el paquete del 4.28 que hay en el otro worktree
(`work/camara-integrado/build/cfw428-listo2/firmware.tar`, el mismo que cita `docs/emu/README.md` §2 bis):

* `F.bionz_de({"film","pp","exfine","nr","fb","minss"})(av-cam de la base rehecha)` **==** `av-cam` del
  `base-film.tar` de esa build **==** `av-cam` del paquete: **0 bytes distintos** de 11 427 236. Si la base
  tuviera otro `av-cam`, esa igualdad no puede salir (los parches se aplican sobre él).
* `verifica_cfw428.py …/cfw428-listo2/firmware.tar --rapido --funciones film,pp,exfine,nr,fb,minss` →
  **`todo_ok: true`**, 36 comprobaciones booleanas en verde (`avcam.*`, `libObj.*`, `uxc.*`, `sumas_ok`,
  `miembros_previstos`) y `verifica.json` de 2,9 kB. Sin la base esto ni se intentaba.

**(d) Dos defectos del arnés que salieron al medirlo** (arreglados aquí):

1. **`aceptar.py` no decía con qué `--funciones` se construyó el paquete.** Con el defecto del verificador
   (`film,pp,exfine,nr,fb`) el paquete entregado sale con `avcam.bytes_en_el_paquete: false` por **149 bytes**
   (le falta `minss` en la pila esperada) y el paso se ponía en rojo por un dato del arnés, no del paquete.
   Arreglado **de raíz, sin banderas**: `aceptar._juego_de(paquete)` resuelve el juego en este orden y lo deja
   escrito en el JSON del paso (`funciones`, `funciones_de`):

   1. el `container.json` que la build deja junto al paquete (`pkg-<versión>/container.json`), que ahora lo
      escribe `build_package_nflasha15.main(..., funciones=…)` — `build_cfw_film` pasa su `--funciones` y
      `build_cfw_completo` su `"pp"`. Solo se usa si el `tar_sha256` que declara es el del paquete: metadata de
      otra build no vale;
   2. si no lo trae (los `.dat` que corren hoy se construyeron antes de este cambio), `aceptar.FUNCIONES_428`
      = `film,pp,exfine,nr,fb,minss`, con el comentario de dónde sale (los 149 B medidos aquí).

   `--funciones` sigue existiendo solo para forzar un juego a mano. La corrida de verdad, **sin banderas**
   (08-12-2026, el `.dat` de entrega):

   ```
   $ python3 scripts/emu/aceptar.py --solo-offline ~/.cache/a6000-emu/emu-fidelidad/runs/verif-380-2 \
       --paquete …/cfw428-listo2/package-4.28/firmware_packed.dat --json
   PASS  pila / devinfo / inject / verifica      BLOQ  arranque_frio     NO LISTO ; bloqueados: ['arranque_frio']
   ```

   `pasos.verifica` = `{"ok": true, "detalle": "36 comprobaciones, todo_ok", "funciones":
   "film,pp,exfine,nr,fb,minss", "funciones_de": "el juego del 4.28 entregado (…): ni el paquete ni su build lo
   declaran (el container.json no trae funciones)", "base_380": "…/base-380.tar (ac842a7422198462…)"}`
   (`build/emu/aceptar/aceptacion.json`). El único bloqueo que queda es el `arranque_frio` opt-in
   (`A6000_FRIO=1`, que sí necesita QEMU y lo corre otro subagente).
2. **Un `is_file()` no distingue una base de un symlink roto.** El paso daba por bueno el criterio «existe o no
   existe»; ahora `base_380.esta_bien()` exige tamaño y sha256, y el mensaje de bloqueo lleva **las dos rutas que
   faltan, sus dos sha256, el sha256 que tendría que salir y el comando que lo rehace** — nunca un «no se
   encuentra» a secas.

**(e) Lo que vigila, y lo que queda.** `tests/emu/test_verifica_base_380.py` (4 pruebas, sin QEMU): el tar base
tiene 105 miembros, la WBI y el `/usr` de Sony, `av-cam` == 3.38 + tres estados y la `part_image.sum` que cuadra;
un fichero que no es ese tar (ni un symlink roto) no pasa por la base; sin base ni artefactos el paso sale
`BLOQUEADO` con ruta, sha256 y receta; y `aceptar.py`/`verifica_cfw428.py` usan el resolvedor. Con la base en su
sitio se desbloquean además `tests/gui/test_og_pila_bytes.py` (pila con OpenGate sobre la base real: 1 passed) y
`tests/test_avcam_fuente.py` (`av-cam` extraído del tar construido). `tests/emu/test_verifica_funciones.py` (4
más uno opt-in con el paquete de verdad, `A6000_VERIFICA428=1 A6000_PAQUETE428=<.dat|.tar>`) fija el resolvedor
del juego: container del paquete, container sin `funciones`, container de otra build que no cuadra por
`tar_sha256`, y que el paso llama al verificador **con** el juego resuelto sin que nadie lo pase. Queda: (i) el
límite sigue siendo que los
artefactos del 3.38 están en **otro** clon — en un PC sin ellos el paso vuelve a `BLOQUEADO` con nombre y ruta,
que es lo que debe hacer; (ii) `verifica` sobre el `.dat` del SSD y sobre la NAND sellada no se ha podido correr
hoy (el SSD no está montado); (iii) los `.dat` de entrega que ya existen no traen `funciones` en su
`container.json`, así que se miden con el juego del 4.28 de la tabla — la próxima build lo escribe y ese
`funciones_de` pasará a decir de dónde viene de verdad.

### 17.16 D-37: el vigilante no miente — el reinicio es el camino de error del invitado (08-12-2026)

**(a) Se reproduce, y no es del modelo.** Con la pila que termina en `190` (sin `191`/`192`), 16 arranques del
perfil «cámara en uso» sobre copias de la maestra y la tarjeta de la cámara, dos QEMU a la vez
(`completa.arranques_perfil(16, …, hilos=2)`): **8 de 16** con `watchdog expired` (`runs/d37-repro.out`,
`runs/d37-repro-20261208-013953/`), en la línea de los 7/16 que ya había medido el orquestador con `191`+`192`
(`runs/d37-dieciseis.out`). La muestra de 4 arranques (`runs/d37-base2`: 0 de 4) era pequeña, no sana.

**(b) El volcado del vencimiento (palanca `A6K_WDT_PAUSA=1`, parche `193`).** Al vencer, el modelo **pausa la VM**
en vez de reiniciarla y deja en el `qemu.log` los registros de las cuatro CPU, la cadena de marcos y la pila de la
CPU0 leídas de la memoria del invitado, el estado del GIC para la IRQ 153 y el de los dos bloques de temporizador
(`runs/d37-pausa-20261208-014923/b0`, `runs/d37-pausa-20261208-015824/b{0,1}`; anillo klog en
`w0-klog.bin`/`w1-klog.bin` de esa misma corrida). Lo que dicen los números:

| medida | valor | qué descarta |
|---|---|---|
| atraso de los disparos del temporizador | **9 µs** el último, **2 454 µs** el peor del arranque | el bucle principal **no** llega tarde: la carga del anfitrión no es la causa en esa corrida |
| canal 0 (tic de 10 ms de la CPU0) al vencer | `ctrl=0x1102 cmp=10000` `pendiente=1` | el tic está pedido y sin atender |
| GIC IRQ 153 | `enable=255 pendiente=0x00 activa=0x00 nivel=0xff destino=0x01 prioridad=0`; CPU0 `pmr=0xf0 rpr=0x100` | está **habilitada, con destino a la CPU0, nivel alto, sin nada activo y por encima del PMR**: el GIC la entrega; no hay EOI perdido ni enmascaramiento |
| CPU0 al vencer | `psr=0x20000193` (b0) y `0x00000393` (b2) → **CPSR.I=1**, `irq-mascarada=1` | el invitado la tiene cortada: **sección larga con las interrupciones cortadas** |
| refrescos del vigilante | **898 en 10,4 s** (uno cada 11,6 ms), el último **desde la CPU0 en `watchdog_tick+0x3c` (0x4004f420)**, 500 ms antes del vencimiento | quien alimenta al vigilante es el *timer wheel* del núcleo, no un hilo aparte: si no corre, no hay refresco |
| PC de la CPU0 | `set_led+0x38`, `cxd4115_read_cycles+0x10`, `sched_clock+0x10`, `hwtimer_read_clock_cpu+0x30`, `cpu_v7_do_idle+0x8` | son el `udelay` de `errind_delay` y el reloj |

La cadena de marcos y la pila de la CPU0, nombradas con el kallsyms de la cámara
(`analysis/camera-dumps/senser-shell-20261020-180946/shell.txt`), dan el sitio exacto:

```
pila 0x4ccafc80 = 0x400517ec  errind_delay+0x14
pila 0x4ccafc98 = 0x400518c8  errind_work+0x60
                 0x400a69e0  em_exception_monitor+0x234
                 0x40041610  die+0x158
                 0x40046bf8  __do_kernel_fault+0x6c
```

Es decir: un **fallo del núcleo** entra en `die()`, Sony llama a su `em_exception_monitor` y el indicador de error
(`errind_work` → `errind_delay`/`set_led`) se queda con las interrupciones cortadas. Con CPSR.I=1 no corre el
*timer wheel*, no corre `watchdog_tick`, no hay refresco y a los **500,5 ms** (`cmp 500500` a 1 MHz) vence el
vigilante. Con la palanca, además, en una de las corridas el tic se veía atendido (huecos de 0-10 ms) y el
refresco parado igual: la misma sección, pero con las *softirqs* diferidas en vez de las IRQ cortadas.

**(c) El fallo que dispara todo, en el anillo de la cámara.** El `klog` que deja la palanca
(`A6K_WDT_PAUSA_FICHERO=<prefijo>` → `<prefijo>-klog.bin`) lo dice palabra por palabra, y sale en **5 de 16**
arranques (`runs/d37-dieciseis.out`, tabla por arranque):

```
[    6.467764] Unable to handle kernel NULL pointer dereference at virtual address 00000000
[    6.469155] Internal error: Oops: 817 [#1] PREEMPT SMP
[    6.474682] PC is at 0x43a3aa5a
[    6.479759] Process liro-kliro_99 (pid: 682, stack limit = 0x4ccae128)
[    6.484591] Backtrace:
[<3f04b280>] (__default_cb [osal_uipc]) from [<3f04cb5c>] (__osal_snd_sync_msg+0x14c [osal_uipc])
[<3f04ca10>] (__osal_snd_sync_msg) from [<3f04cbd0>] (osal_snd_sync_msg+0x18 [osal_uipc])
[<3f04cbb8>] (osal_snd_sync_msg) from [<4356123b>] (av-cam)
[<3f4183d0>] (tsk_thread_helper [liro]) from [<3f416bac>] (dfl_tsk_entry+0x60 [liro])
```

`strb r3,[r3]` con `r3=0` (`Code: … (701b) …`) dentro de av-cam, en el hilo `liro-kliro_99`, al enviar un mensaje
síncrono por `osal_uipc`. Es el mismo fallo que ya estaba en `runs/d33g1/klog.txt` del 07-12 (mismo `PC
0x43a3aa5a`, mismo `pid`), o sea que **no lo trae `193`**: es una divergencia vieja del camino
`liro resume (WBI)` → av-cam. Pasa en un tercio de los arranques y no siempre tumba la máquina: de los 16, cuatro
arranques tienen oops **y** reinicio, uno tiene reinicio sin oops en el anillo (el anillo se reinicia en cada
reset) y uno tiene oops sin reinicio. Lo que decide es si la sección de error pasa de 500,5 ms.

**(d) La cámara hace lo mismo con un oops, y por eso el vigilante se queda fiel.** En el volcado de la cámara
(`analysis/camera-dumps/mem-20261020-log/log.txt`) hay un `Unable to handle kernel NULL pointer dereference`
seguido, 2,3 ms después, de `WDT:RSTREQ_STAT=0x0`, `kernel BUG at arch/arm/mach-cxd90014/wdt.c:182!` y el
`WARMBOOT` de la vuelta: el vigilante de la cámara también vence y también reinicia cuando el núcleo se queda sin
alimentarlo. `wdt.c:199` fija `count = ticks_por_ms × timeout` = 500 ms y el `wdt_intr` de `wdt.c:174-182` es el
que imprime y reinicia. Por eso **no se toca** el modelo: el `cxd4115-wdt` vence a su hora (con `cmp 500500` y
sin reiniciar antes) y el invitado ve lo que ve la cámara.

**(e) El límite que queda escrito: la velocidad de TCG.** La sección de `errind` mezcla esperas medidas con el
contador (fieles en tiempo de pared) y trabajo de CPU —`printk` del oops con resolución de símbolos, parpadeo del
LED— que bajo TCG tarda varias veces más que en el chip. Por eso la sección cae justo **alrededor** de los 500 ms
del vigilante y el resultado es ~1/3-1/2 de los arranques en vez de 0 o de todos. Y hay un segundo efecto, menor y
también del anfitrión: en `runs/d37-diecisei-…/b15` un vencimiento llegó **342 ms tarde** (`842 ms after the last
restart` con `cmp 500500`), o sea el bucle principal parado por el anfitrión; con la máquina sola ese caso no
aparece (peor atraso 2,5 ms en las corridas de la palanca).

**(f) Lo que hay para volver a medirlo.** `completa.arranques_perfil(n, raiz, hilos=2)` cuenta ahora, además de
pantalla y foto, el `oops` del anillo klog y el `peor del arranque` de la CPU0 sin atender su tic
(`tests/emu/test_vigilante_pausa.py` vigila las dos cosas). La palanca, documentada y sin efecto sin ella:

```bash
A6K_WDT_PAUSA=1 A6K_WDT_PAUSA_FICHERO=$PWD/runs/x/w0 qemu-system-arm -M sony-a6000,…
# al vencer: pausa la VM, escribe en el log CPU0..3, marcos, pila, GIC 153 y canales, y deja
# $PWD/runs/x/w0-klog.bin (anillo de la cámara) y w0-pila0.bin
```

Límite conocido de la palanca: con la VM pausada el monitor HMP **no responde** (`screendump`, `info status` y
`pmemsave` se quedan esperando), así que el anillo se deja en fichero desde el modelo y no se pide por el monitor.

**Lo que queda abierto, y dónde.** El reinicio del vigilante no se cierra tocando el vigilante: se cierra cuando el
invitado deje de llevarse ese oops de av-cam/`osal_uipc` en `liro-kliro_99` → ficha **EMU-FID-LIRO-OOPS**
(`docs/PENDIENTES.md`), con la evidencia de arriba. D-37 queda cerrada como **causa medida y ajena al modelo**.

**Corrección del orquestador (08-12, 02:15).** El parche `193` (la palanca `A6K_WDT_PAUSA`, con la que se midió
D-37) **no se queda en la pila**: es una herramienta de observación y el encargo la pedía «sin subir». Está en
`scripts/emu/maquina/experimental/193-vigilante-pausa-y-tic-sin-atender.patch` con la nota de cómo se aplica y qué
se midió con ella, `orden.txt` vuelve a terminar en `190-termistor-imager-adc.patch`, el árbol de QEMU se revirtió
(compilado a las 02:13, sin `A6K_WDT_PAUSA` en `sony_a6000.c`) y `tests/emu/test_vigilante_pausa.py` comprueba las
dos cosas: que la palanca está fuera y que sin ella el vigilante reinicia como en la cámara. Las cifras de D-37
siguen siendo las de §17.16 y `runs/d37-repro.out`.

### 17.17 EMU-FID-LIRO-OOPS: el oops de `liro-kliro_99` es una división por cero de av-cam (08-12-2026)

D-37 dejó escrito que el vigilante no miente y que lo que lo tumba es un oops de `liro-kliro_99` con
`PC 0x43a3aa5a`. Medido en bytes y con gdb sobre la máquina en marcha, **ese oops no es un puntero NULL que
venga de un registro del modelo: es el invitado escribiéndose a sí mismo en la dirección 0 porque ha hecho
`0/0`.**

**(a) La instrucción, y la base de LIRO que estaba mal.** El `strb` está en `0x43a3aa5a` y el
`movs r3,#0` que lo alimenta, dos bytes antes:

```
0x43a3aa4c: push {r3,lr} / movs r0,#1 / bl 0x43560b94 / movs r0,#0 / pop {r3,pc}
0x43a3aa58: 00 23        movs r3, #0
0x43a3aa5a: 1b 70        strb r3, [r3]      <-- PC del oops
0x43a3aa5c: 08 b5        push {r3,lr}       (cuatro stubs: 0x5c, 0x62, 0x68, 0x6e)
0x43a3aa5e: ff f7 fb ff  bl 0x43a3aa58
0x43a3aa74: 70 47        bx lr
```

La base de LIRO es **`0x43541000`**, no `0x43540000`: con la del encargo el fichero saldría en `0x4FAA5A` y
allí hay `b2 f5 80 7f` (`cmp.w r2,#0x80`). El sitio bueno es **fichero `0x4F9A58`** y coincide byte a byte con
el `Code: f0a0 2000 bd08 2300 (701b) b508` que imprime el núcleo y con la memoria del invitado. La base la
confirma el propio klog (`entry_resume:43541078`, `ft_backup … (435410d8-4354141c)`) y `0x43541078` es la
entrada que el modelo ya conocía. Los **30 bytes** de la trampa son **idénticos** en el `av-cam` de la A6000
(3.21, `0x43a3aa58`), de la A7S (3.20, fichero `0x4DEA78`) y de la A6300 (2.00, fichero `0x587DE0`), así que
no es basura ni un salto perdido: es la rutina de pánico de Sony, escrita a mano y compartida por las tres.

**(b) Cómo se entra, y por qué el `LR` es siempre el mismo.** Se entra por el stub `0x43a3aa62`
(`push {r3,lr}` + `bl 0x43a3aa58`), que deja `LR = 0x43a3aa69`. Por eso el del 07-12
(`runs/d33g1/klog.txt`), los dos de la palanca (`runs/d37-pausa-20261208-015824/w{0,1}-klog.txt`) y los de
gdb traen el mismo `LR`. Barriendo los 11,4 MB del fichero, **las únicas referencias** a ese stub son dos
`B.W`: `0x4355fd48` y `0x4355fff8`.

**(c) La condición es `0/0`, no «divisor cero».** Esas dos ramas son las de divisor cero de libgcc:

```
0x4355faf0  __aeabi_uidiv:  subs r2,r1,#1 / it eq / bxeq lr / blo.w 0x4355fd42
0x4355fd42                  cbz r0, 0x4355fd48   ; dividendo 0 -> trampa
0x4355fd44                  mov.w r0,#-1         ; dividendo != 0 -> devuelve -1
0x4355fd48                  b.w  0x43a3aa62
0x4355ffea  __aeabi_idiv:   cmp r0,#0 / it gt / it lt / b.w 0x43a3aa62
```

Con divisor 0 y dividendo distinto de 0 el helper **devuelve −1 y no mata**. Sólo el `0/0` cae en la trampa.
Medido con gdb, punto de parada en `0x43a3aa58` antes del `movs`: `r0=0`, `r1=0`, y `r2=0xffffffff`
(`__aeabi_uidiv`) o `r2=0xb0` (`__aeabi_idiv`).

**(d) Los dos sitios vivos que dividen cero entre cero.** Con el `LR` de la trampa se identifica el llamante,
y en 13 botas con gdb salieron dos:

| sitio | función | operación | registro de entrada |
|---|---|---|---|
| `0x43b28e08` | `FUN_43b28d88` | `ldrsb X[0xa] << 8` / `ldrb X[0xc]` → `[r5+6]` | `X = FUN_438fb004()` |
| `0x4379c1d8` | `FUN_4379bb90` (productor YC/VD) | `(ctx[0x2c][0x5c] << 4) / ctx[0x2c][0x58]` → u16 en `[0x43e9f178+0x6c]` | `ctx` |

`FUN_438fb004` es un accesor de dos ranuras del GOT `0x4401eee4` (`+0x7a24` y `+0xba4`) elegidas por el byte
de `0x43fa28a6`; `FUN_43b28d88` vuelca ese registro en un bloque de registros del imager que acaba en un búfer
del núcleo (`0x83344…`).

**(e) El registro llega a cero desde el backup cálido del propio invitado, no de un registro del modelo.**
Con gdb, en el sitio `0x43b28e08`: `X = 0x43f7f5ee` **todo a cero**, su gemelo de la otra rama
(`0x43f7f5c6`) también, y la bandera que elige rama (`0x43fa28a6`) a 0. Un **watchpoint de escritura** sobre
`X` durante una bota entera salta **una sola vez**, con `pc=0x4017c518` (núcleo): es el `memcpy` del
`cp_backup` que LIRO anuncia al reanudar,

```
[LIRO]: liro resume (WBI)
ft_backup c2af6000 size:836 (435410d8-4354141c)
cp_backup c2fff000 size:1416487 (43f430d9-4409ce00)
```

Nada más escribe ese bloque en toda la bota. Es decir: **no hay un dispositivo del modelo devolviendo cero en
ese instante; el bloque de parámetros de LIRO ya viene a cero en la copia de arranque cálido que el invitado
restaura**, y la conversión lo divide por sí mismo. Eso cambia el sitio donde hay que mirar: el WBI
(`wbimem=0x500000@0x82FC0000` → `0x43f430d9`) y no el GIC, el ADC ni ningún registro del imager. Queda
**ABIERTO** con esa dirección escrita (ver más abajo).

**(f) Por qué unos arranques sí y otros no.** El registro está a cero **siempre**; lo que cambia es si la
conversión llega a ejecutarse. En las botas con gdb: 5 de 13 intentos paran en la trampa (38 %), y en las que
no paran el breakpoint de `0x43b28df4` no se alcanza en la ventana medida. Con la máquina cargada (dos
análisis de Ghidra a la vez) la proporción baja, así que el «a veces» es de **cuándo se ejecuta el camino**,
no de qué valor tiene el registro.

**(g) Cierre: 16 arranques con `hilos=2`.**

`completa.arranques_perfil(16, …, hilos=2)` sobre copias de la maestra y la tarjeta de la cámara, con la pila que
termina en `190` (`runs/liro-oops-16-20261208-024407`, tabla en `runs/liro-oops-16.out`, 382,8 s):

| arranque | pantalla_s | foto_s | intento | `watchdog expired` | oops | `oops_pc` |
|---|---|---|---|---|---|---|
| b0 | 20,1 | 4,0 | 0 | 0 | 0 | — |
| b1 | 20,1 | 4,0 | 0 | 0 | 0 | — |
| b2 | 36,8 | 4,4 | 0 | 1 | 2 | `0x43a3aa5a` |
| b3 | 22,1 | 4,0 | 0 | 0 | 0 | — |
| b4 | 38,3 | 3,6 | 0 | 1 | 2 | `0x43a3aa5a` |
| b5 | 26,1 | 4,0 | 0 | 0 | 0 | — |
| b6 | — | — | — | 1 | 4 | `0x43a3aa5a` ×2 |
| b7 | 26,2 | 4,0 | 0 | 0 | 0 | — |
| b8 | 24,1 | 4,0 | 0 | 0 | 0 | — |
| b9 | 24,5 | 3,6 | 0 | 0 | 0 | — |
| b10 | 24,2 | 4,0 | 0 | 0 | 0 | — |
| b11 | 38,2 | 4,0 | 0 | 1 | 2 | `0x43a3aa5a` |
| b12 | 38,7 | 4,0 | 0 | 1 | 2 | `0x43a3aa5a` |
| b13 | 38,3 | 4,0 | 0 | 1 | 2 | `0x43a3aa5a` |
| b14 | 24,5 | 3,6 | 2 | 1 | 0 | — |
| b15 | 24,1 | — | — | 1 | 0 | — |

Resumen: **`{"total": 16, "vigilante": 8, "oops": 6, "oops_trampa": 6, "sin_pantalla": 1, "sin_foto": 2}`**.
Tres lecturas que salen de la tabla:

1. **Los 6 arranques con oops son la trampa** (`oops_trampa = 6 = oops`): en 16 arranques no ha aparecido ni un
   oops de otra familia. Los 6 llevan su `watchdog expired`, así que **6 de los 8 reinicios quedan explicados
   por este camino** (el anillo se borra en cada reset: b14 y b15 reinician sin oops en el anillo, el caso que
   ya dejó escrito D-37).
2. **El reinicio cae antes del disparo**, por eso la foto sale igual: los arranques con oops llegan a la
   pantalla de disparo en 36-38 s (arrancaron dos veces) y los limpios en 20-26 s; aun así **14 de 16 hacen
   foto** (b6 se quedó sin pantalla y b15 sin foto en el intento medido).
3. **No se llega al criterio de cierre de la ficha** (0 reinicios por vigilante en 16): sigue en **8 de 16**,
   igual que la medida de D-37. Lo que cambia es que ya no es «un oops de origen desconocido».

**(h) Lo que sí se cambió.** `arranques_perfil` contaba `oops` con cualquier `Unable to handle kernel`, y eso
mezclaba familias. Ahora cada arranque deja **`oops_pc`** (el `PC is at` de cada oops) y el resumen
**`oops_trampa`**, con `completa.TRAMPA_DIV0 = "0x43a3aa5a"`. Es lo que permite firmar la tabla de arriba sin
leer 16 anillos a mano, y lo que hará visible el día que aparezca un oops de otra familia.
`tests/emu/test_liro_oops_div0.py` fija el campo **y** los bytes de la trampa (los 30 bytes, que las únicas
referencias al stub son los dos `B.W` de las rutas de divisor cero, y que la base de LIRO es `0x43541000`).
Falla antes del cambio.

**(i) Lo que queda abierto, y por qué no se toca el modelo.** El hueco no está en un dispositivo: está en el
**contenido de la copia cálida de LIRO** que el invitado restaura (`cp_backup …(43f430d9-4409ce00)`, origen
`wbimem=0x500000@0x82FC0000`). Ahí el bloque de parámetros del imager está a cero y la conversión lo divide por
sí mismo; el modelo no participa en ese valor. Cerrarlo exige comparar ese bloque con el de una copia cálida de
la cámara — que en este árbol no está: los `wbi1` versionados son los del actualizador (`analysis/camera-dumps/
20261128-{411,412}-wbi1`, sin los patrones de LIRO) y la NAND guarda el WBI **comprimido** (los seis patrones de
`0x43f4…0x4409` no aparecen en claro en `runs/esc184/escalera.nand` ni en `perfil-camara/perfil.nand`). Ficha
nueva: **EMU-FID-LIRO-WBI**. Y una nota de método: el «NULL pointer» del klog engaña — aquí el invitado escribe
en 0 a propósito, así que buscar un registro del modelo que «devuelva 0» no llevaba a ninguna parte.

**Sesión REA.** Se abrió **una** (`session_daemon.py` sobre `av-cam.bin`, base `0x43541000`) y se cerró; el
motor frío tarda ~500 s (`analysis_ready cold_s: 506`). Las conclusiones de arriba salen de **bytes + gdb**; la
sesión sirvió para confirmar `FUN_4379bb90` como productor YC/VD (ya documentado en
`docs/capture/s33-yc-rendezvous-producer.md`). Dos averías del propio demonio, para el que venga:
`q.py` espera una **lista** de llamadas (con `{"calls": …}` se come el objeto y muere con
`TypeError: string indices must be integers`) y una conexión que se cierra sin enviar la línea deja el bucle
`while not data.endswith(b"\n"): data += c.recv(...)` girando para siempre y bloquea el `listen(4)` (matado por
PID; la siguiente sesión hay que abrirla con un cliente que siempre mande la línea).

### 17.18 La aceptación completa sobre el perfil «cámara en uso», sin rojos, y tres corridas de tiempos (08-12-2026)

**(a) Qué se corrió.** La orden del encargo, entera (pasos offline + máquina + `primera_vez`), sobre la
pila que termina en `190` y el `.dat` entregado del 4.28:

```bash
A6000_COMPLETO=~/.cache/a6000-emu/emu-fidelidad python scripts/emu/aceptar.py \
  $A6000_COMPLETO/runs/esc184/escalera.nand \
  $A6000_COMPLETO/runs/acept-perfil-20261208 \
  --paquete /home/nicolas/Documents/a6000/work/camara-integrado/build/cfw428-listo2/package-4.28/firmware_packed.dat \
  --segundos 180 --json
```

La NAND que se le pasa es la **maestra de solo lectura** `runs/esc184/escalera.nand` y sólo la usa el paso
`primera_vez` (copia con `cp --reflink=auto` para medir el arranque con el reloj perdido); el resto de la
máquina corre sobre `completa.copia_perfil()`, es decir sobre una copia de `runs/esc184/perfil-camara`
(`rtc-persist` + `submicro-mem`).

**(b) Veredicto paso a paso** (`runs/acept-perfil-20261208/aceptacion.json`): **0 rojos**, 15 verdes y los
2 bloqueos conocidos. `veredicto: NO LISTO` con `causa: bloqueados: ['arranque_frio', 'funcion_pp']` — el
veredicto del arnés exige que no quede **ningún** bloqueo, así que la palabra «LISTO» no se toca; lo que se
mide es que no hay ningún paso en rojo.

| paso | ok | detalle medido |
|---|---|---|
| `pila` | PASS | `ORDEN: todo cumple` (la pila termina en `190`) |
| `devinfo` | PASS | 6 pruebas (bytes del chip de la cámara) |
| `inject` | PASS | 4 pruebas (equivalencia con el `.dat`) |
| `arranque_frio` | BLOQ | 3 `skipped`: es opt-in (`A6000_FRIO`/`A6000_NAND`) y necesita una NAND de fábrica provisionada. **Bloqueo conocido**, no rojo |
| `verifica` | PASS | **36 comprobaciones, `todo_ok`**, con la base 3.80 rehecha del 3.38 y el juego de funciones sacado del `container.json` del paquete (nada de banderas) |
| `arranque` | PASS | userland hablando (`ulog` 254); `init (1)` **no** está en el anillo porque el reinicio del vigilante lo borró, y el criterio del paso es llegar a uno de los dos |
| `ui` | PASS | pantalla de disparo no negra (18 971 B) |
| `estado` | PASS | firma `adb06739050359fd`, Backup leído sin OCR, `klog` con `mmca10: p1` |
| `foto` | PASS | `DCIM/10140102/DSC03046.JPG`, 708 710 B, sha256 `3290d6997afd572e…`, 6000×4000, `EOI=ffd9` |
| `primera_vez` | PASS | con el reloj perdido pide área/fecha/hora (fiel: es una cámara recién instalada) |
| `cola` | PASS | la cola del JPEG hasta 819 200 B queda a ceros y la relectura no cambia nada (C-19) |
| `pantallas` | PASS | 2 despertares del monitor, brillos 9,3 y 10,0 (D-24) |
| `funcion_pp` | BLOQ | PP1 → Off (`09`) leído del Backup y segunda foto `DSC03047.JPG` con el **mismo** hash de píxeles (`58e5c175d6a72168`): el ISP emulado no aplica el ajuste. **Bloqueo conocido (D-08)** |
| `fn` | PASS | rejilla de Fn con la celda 1 resaltada, cerrada con `f` |
| `menu` | PASS | se abre en la pestaña 3 y la flecha derecha la lleva a la 4 con firma distinta |
| `funciones` | PASS | selectores del CFW en el Backup de la cámara que corre (`pp 09`, `film_kodak 00`, `nr 02`); el gancho de `0x438C6F68` se informa (`00000000`) y **no** decide |
| `apagado` | PASS | apagado limpio (`OFF_BY_KEY`) |

**(c) Las tres corridas de tiempos, seguidas y sin tocar cotas**
(`A6K_TIEMPOS=1 pytest tests/emu/test_tiempos_camara.py`, un QEMU solo):

| corrida | resultado | pantalla de disparo | del disparo al JPEG | foto | reinicios del vigilante |
|---|---|---|---|---|---|
| `tiempos-1` | **3 passed** en 21,9 s | **18,1 s** | **3,2 s** | `DSC03046.JPG` | 0 |
| `tiempos-2` | **3 passed** en 20,0 s | **16,1 s** | **3,2 s** | `DSC03046.JPG` | 0 |
| `tiempos-3` | **3 passed** en 28,4 s | **24,6 s** | **3,2 s** | `DSC03046.JPG` | **1** (8 225 ms) |

Las tres dentro de las cotas del test (60 s de pantalla y 4,0 s de foto, las de `runs/d33-final`): el
peor caso medido es **24,6 s** y **3,2 s**, con el anfitrión sin carga. La tercera corrida arrancó dos
veces por el vigilante y aun así salió verde, con la pantalla 6-8 s más tarde — que es exactamente la
firma del suceso conocido, no un fallo del CFW. Los números de cada corrida los deja el propio test en
`tiempos-<i>.json` (ver (f)).

**(d) El límite conocido, contado en esta sesión.** `EMU-FID-LIRO-OOPS` / D-37: el invitado toma un oops
en `liro-kliro_99` (trampa de división `0/0` de `av-cam` en `0x43a3aa5a`), su camino de error se queda con
las interrupciones cortadas más de 500 ms y el `cxd4115-wdt` reinicia. Frecuencia ya medida el 08-12 con
dos QEMU a la vez: **8 de 16** arranques con reinicio, **1 de 16** sin pantalla, **14 de 16** con foto.
En esta sesión, cinco arranques en total (2 de la aceptación + 3 de los tiempos) y **2 con reinicio**
(`acept-perfil-20261208/vm/qemu.log`, 8 771 ms; `tiempos-3`, 8 225 ms), **0 sin pantalla** y **5 con foto**.
No se ha tocado ninguna espera ni ninguna cota, y el paso `foto` de la aceptación salió en verde en el
primer arranque **a pesar** del reinicio (el JPEG llega a los ~11 s del arranque de la interfaz, muy lejos
de los 180 s del paso). Donde se cuenta el suceso es en `completa.arranques_perfil()` (`vigilante`,
`oops_pc`, `oops_trampa`); en la aceptación se lee del `vm/qemu.log` que se guarda al lado del JSON.

**(e) Lo que sigue abierto.** (1) `EMU-FID-LIRO-WBI`: el cero del bloque de parámetros que LIRO restaura de
su copia cálida — es lo que dispara el oops y, con él, el reinicio; mientras no se cierre, la aceptación
puede caer en un reinicio y hay que repetirla (por eso el paso `foto` reintenta y el informe de la corrida
se lee con su `qemu.log`). (2) `EMU-FID-TEMP-IMAGER-VALOR`: el 655 del ADC es el termistor de caja, no el
del imager. (3) `arranque_frio` sigue siendo opt-in: medirlo en la aceptación exige pasar `A6000_FRIO=1` y
una NAND de fábrica. (4) `funcion_pp` seguirá bloqueado hasta que el ISP emulado aplique el Picture
Profile (D-08).

**(f) Una trampa del arnés, medida y evitada.** Las tres corridas de tiempos escriben su medida en
`tiempos-<i>.json` (`A6K_TIEMPOS_JSON`, añadido al test en `8234bbe6`; no cambia ninguna cota) y su salida
de pytest en `tiempos-<i>.txt`. La primera tentativa de guardar además la VM dentro de la carpeta de la
corrida (`--basetemp=runs/acept-perfil-20261208/tmp-tiempos-i`) murió en **12 s** con
`OSError: AF_UNIX path too long`: el socket del monitor es `…/tiempos/vm/mon.sock`, 145 caracteres frente
al máximo de 108, y el fallo es del arnés, no de la cámara. Por eso la VM vive en `/tmp/a6kt-<i>` y lo que
se guarda junto a la corrida son los números, la salida y el `qemu.log` de cada arranque
(`tiempos-<i>-qemu.log`).

**(g) Rutas.** `runs/acept-perfil-20261208/{aceptacion.json,aceptacion.out,offline.json,verifica.json,
sd-fotos.json,tiempos-{1,2,3}.{json,txt},tiempos-{1,2,3}-qemu.log,vm/qemu.log,*.png}` — los `*.nand` y los
`sd.img` de la corrida se borraron al cerrar, como pide la regla (eran 61 GB aparentes y 162 MB
exclusivos, `btrfs filesystem du`). Maestras intactas: `runs/esc184/{escalera.nand,perfil-camara/}`.

### 17.19 Cinco fichas menos: el maestro de solo lectura, el actualizador que espera al PC, `/setting` por fichero y la palanca corta (08-12-2026)

Cinco fichas de `docs/emu/DIVERGENCIAS.md`, cada una con lo medido, lo arreglado y su regresión. Dos se
cierran como **no divergencia** (el emulador ya hacía lo que la cámara y el fallo era del arnés), una con
**causa explicada y herramienta nueva**, dos con el arnés arreglado y la medida delante.

**(a) D-21: el maestro no se arranca, se copia.** El invitado escribe la NAND en cada arranque —sella la
WBI y deja marcas—, así que una maestra ya arrancada no vuelve a arrancar igual: el maestro recién
provisionado llega a `init` (364 líneas de `klog`, `runs/acept-cfw4`) y el mismo fichero, tras un
arranque, se queda en 107 (`Restarting tasks … done.` y nada más, `runs/acept-cfw3`). El arnés ya
trabajaba sobre copias (`cp --reflink=auto`, `copia_perfil`), pero nada impedía arrancar la maestra «para
mirar». Hecho: `completa.revisa_maestra()` conoce las dos maestras (`runs/esc184/escalera.nand` y
`runs/esc184/perfil-camara/perfil.nand`), falla con un `SystemExit` que dice cuál es y qué copiar, y
`Sesion.__init__` lo llama **antes** de lanzar QEMU. Regresión: `tests/emu/test_maestra_solo_lectura.py`
(5 casos: la lista, las dos maestras, que una copia pasa y que `Sesion` pasa por el control antes de
`subprocess.Popen`).

**(b) D-18: `escalera --updater` sin PC no instala, y es fiel.** Con `/setting/updater/mode`, Loader3
arranca el núcleo del actualizador (`stage 2 — kernel 977820 B @0x81528000 from NAND`) y su userland pide
el modo actualización al sub-micro: `Darwin: state 4 (update mode)` **443 veces en 8 min**, 0
`Kernel Jump`, 0 `SSBI Create`, `klog` parado en 180 líneas y `escalera.json` = `{"sellada": false}`
(`runs/dev-viejo`). Ese `0x11 [1]=4` es la petición de `ud_darwin_init` y **el que instala es el PC** que
manda las tramas `0x14`/`0x15` (`ud_darwin_firmup`; en el modelo, `a6k_darwin_upd`). El mismo camino
**con** PC —`escalera <…>.dat <CARPETA> --usb`, que también deja `updater/mode`— instala al 100 % y sella
(`runs/esc184`, `runs/esc-h1`, `runs/esc-h2`: `SSBI Create Completed!`, cinco pasos). Lo único que
difería era el **arnés**: la ayuda del flag prometía «corre la escalera BIS» y la corrida salía como un
`sellada: false` a secas. Ahora `escalera` informa `esperando_pc` y `nota_updater` (con el camino que sí
instala) y la ayuda dice que para instalar hace falta `--usb`. Regresión:
`tests/emu/test_updater_espera_pc.py` (5 casos, con el log real recortado de `runs/dev-viejo` y el de
`runs/esc184`).

**(c) D-25: `/setting` no está «en otro sitio»; el fichero es el chip.** La cámara pone `nflasha2` en
`0x00640000` **del dispositivo lógico** (`partinf.conf:16-17`: `0x00640000,0x00D00000`, 13 MiB; tabla BOS
de `dev_nflasha.bin`), y ahí escribe `instala_paquete_nand.instala()` cuando trabaja sobre un volcado
lógico. La NAND del modelo es el **chip** del parche `184`: `DATA(512 MiB) + XTRA(2 MiB) + BMAP(32 KiB)`,
página en `(blk·64 + pg)·2048`, bloque físico `2·par + plano`, y el reparto lógico→físico lo hace
`mumin_map_tulist` con la lista de tuplas del eSRAM. Un desplazamiento lógico no existe en el fichero, y
se midió dónde cae de verdad:

| Qué se buscó | Dónde está | Cuentas |
|---|---|---|
| sector de arranque de `nflasha2` de la cámara (los mismos 64 B, con su número de volumen) en `runs/esc184/escalera.nand` | **`0x14440000`** | bloque físico **2594** (par 1297, plano 0), página 166 016 |
| los 26 624 sectores del volumen a partir de ahí | **10 007** coinciden en el mismo desplazamiento relativo | el volumen está **repartido**: por eso `mcopy` de la FAT cruda lista el directorio y devuelve un `Backup.bin` de 852 647 B **sin** `BK4` en `+0xC` |
| la misma FAT con el chip anterior (4096 B de página, bloques de 256 KiB) | `0x12D00000` | bloque 1204 — **cambia con la geometría**: luego es el reparto, no una constante de la cámara |

Herramienta nueva, `completa.setting_lee/escribe` (CLI `completa.py setting lee|escribe|lista`): saca
`/dev/nflasha2` a RAM con `a6kcopy` en su initramfs de provisión, lo lee/escribe con `mtools` **sobre una
copia** y lo vuelve a programar por la ventana `provision=` del modelo. Medido sobre una copia de la
maestra: `Backup.bin` de 852 647 B con la PA `0x82EC0000` en `+0` y `BK4` en `+0xC`, y la escritura ida y
vuelta sale idéntica (`igual: true`; `runs/d25-medida`). Regresión: `tests/emu/test_setting_fichero.py`
(la constante contra `partinf.conf`, `mtools` sobre un volumen de 1 MiB y la ida y vuelta real, opt-in
`A6K_SETTING=1`). Límite declarado: `mcopy -i NAND@@0x640000` no puede funcionar nunca sobre el chip.

**(d) D-24: la palanca no necesita 600 ms; 300 bastan (medido).** El arnés mantenía la palanca 600 ms
porque una pulsación de 300 ms se había perdido una vez (`runs/d33-final-1`, 07-12). Medido el 08-12 con
el chip de la cámara, en los dos estados que importan:

| corrida | estado | 300 ms | 600 ms | 1 200 ms |
|---|---|---|---|---|
| `runs/d24` | perfil «cámara en uso», pantalla de disparo | **apaga en 4,0 s** | apaga en 3,5 s | **no apaga** — ese arranque tomó el reinicio del vigilante (dos `LD3: Load Image`, `klog` 1 012, CPU0 en `0x40049e9c`) |
| `runs/d24b` | NAND sellada, **justo al aceptar el aviso de PlayMemories** | **apaga en 3,5 s** | apaga en 3,5 s | — |

La cadena del sub-micro es la misma en todos los que apagan: `stay off (poff=auto, off data latched, next
0x21, sus_error 0)` → `sub-micro power off (factor 7, warm, wake 81 81 81)`, y el `klog` pasa de 107 a 119
líneas. Es decir: la pérdida histórica no fue de duración sino de **arranque** (el oops que reinicia,
`EMU-FID-LIRO-OOPS`). Hecho: `completa.PALANCA_MS = (300, 600, 600)` y `Sesion.apaga` pulsa **300 ms**
primero, sube a 600 en los reintentos y espera siempre el evento `sub-micro power off` (no un tiempo
fijo). Regresión: `tests/emu/test_palanca_reintenta.py`. El resto de la ficha —el aviso de PlayMemories en
cada arranque, el `m` que se perdía y el monitor que se apaga solo— ya estaba mitigado en el arnés y no
cambia.

**(e) D-35: ocho encendidos en frío tras instalar, cero atascos en `stage 1` — y el sellado no llega
cuando se pide la consola de depuración.** El atasco de `runs/esc-sin113` (1 de 4 encendidos en frío
después de instalar, parado en `stage 1 (loader)` con `klog` 0) no se reprodujo: **8 de 8 encendidos en
frío tras instalar** llegaron a `stage 2`. Se probaron las dos formas de dejar la NAND como la deja una
instalación, porque el encendido que sigue es el mismo en las dos:

| tanda | cómo se instala | corridas | qué pasó |
|---|---|---|---|
| A | desde el PC (`escalera - CARPETA --updater`, deja `/setting/updater/mode`) | 4 (`upd1..upd4`, 4,3 min cada una) | las cuatro `stage 1 (loader)` → `stage 2 — kernel 977820 B @0x81528000 from NAND` → `Darwin: state 4` (esperando al PC, D-18); **0 atascos**, 0 vigilante, `esperando_pc: true` |
| B | por el cable USB virtual (`escalera <…>.dat CARPETA --usb`, el camino de la cámara) | 4 (`usb1..usb4`, 53,8 min cada una) | las cuatro instalan al 100 % («Done») y encadenan **5 pasos** (`stage 1` ×5, `stage 2` ×4, `LD3: Load Image` ×4, `R_REQ`/`OFF_BY_BIS`): **0 atascos en `stage 1`** … y **ninguna sella** |

El sellado que no llega tiene firma propia y está medida. La corrida que sella lo hace **en 60-75 s** y
deja `klog` de **1 574-1 710** líneas (`runs/esc184`, `runs/esc-h1`, `runs/esc-h2`). Las de la tanda B
llegan al último paso —`LD3: Load Image WBI0 MODE#11 … resume vector 0x800523b4`— y ahí se quedan: el
anillo del núcleo clavado en **344-345 líneas** con `[ 4.4] Restarting system.` como última línea
durante los 30 min de la ventana, CPU0 en reposo (`0x40052f44`, `0x40049e9c`), `SSBI Create Completed!`
nunca. `usb2/atasco.json` es la evidencia que ahora deja el arnés sola: `quieto_s 240,1`, `filas 27`,
`ultima` repetida y las cinco marcas del cargador.

**Lo que cambia entre las que sellan y las que no es la consola.** Las ocho corridas de hoy llevaban
`A6K_DEBUG_CONSOLE=1` (la receta de esta ficha, para ver la consola del cargador) y las tres que sellaron
no lo llevaban (`grep -c a6k-loader` = 0 en `esc184`, `esc-h1` y `esc-h2`; con la consola puesta el
cargador escribe `a6k-loader: entering stage 2` en el `qemu.log`). O sea: **pedir la consola no es gratis**
—cambia el `console=` de la línea de órdenes del invitado—, y con ella la escalera completa sus cinco
pasos pero el invitado no imprime el sellado.

**La prueba que faltaba está hecha y la causa es la consola:** cuatro escaleras USB **sin**
`A6K_DEBUG_CONSOLE` y **dos a la vez** (o sea, con la misma carga en paralelo que las que no sellaban)
sellan las **cuatro**, a los **90 s** de instalar (`avance.json` con la última fila en `t` = 90,1-90,2 s) y
con `klog` de **1 586-1 639** líneas, `corte: "sellada"` y `nflasha5` de 62 914 560 B
(`runs/d35c/{A1,B1,A2,B2}`, `d35c.json`). La carga en paralelo no era la causa; la consola sí. Queda
abierto *por qué* lo impide (`EMU-FID-ESCALERA-CONSOLA`, con la sospecha puesta en el `ttyAM1` del
reinicio: el invitado se queda en `[ 4.4] Restarting system.`), y el arnés lo dice solo en el JSON de la
corrida (`aviso_consola`) y en `docs/emu/README.md` §4. Lo que pedía la ficha queda cerrado: el atasco de
`stage 1` no se reproduce en doce encendidos y el arnés guarda la evidencia sola si vuelve.

**Y el tope que se comía la hora.** Los 53,8 min de una escalera USB no eran trabajo: en `runs/d35/usb1`
la NAND se escribió por última vez a las 04:39:46 y la corrida acabó a las 05:08:21, con el invitado
parado desde el último `LD3` y el bucle esperando un `SSBI` que no iba a llegar. Desglose medido: provisión
0,4 min, pantalla de disparo 1 min, **instalación de Darwin 23,3 min** (`usb-1.log`, 04:14:53→04:38:13,
5 %→100 %) y **28,6 min de espera muerta**. `completa.corta_por_atasco()` cierra la corrida 90 s después de
que el detector marque el atasco (`GRACIA_ATASCO_S`, sobre el `UMBRAL_ATASCO_S` de 240 s) y la deja **NO
sellada** con `corte: "atasco"` y su `atasco.json`: es tope del arnés, no un umbral que tape el rojo. Con
él, la escalera completa —instalar, arrancar y sellar— son **25,5-25,7 min** (`runs/d35c`), y una atascada
se cerraría en ~31 min en vez de 53,8. Las cuatro corridas de `runs/d35c` no se atascaron, así que el
recorte no se ha ejercitado en vivo: lo cubre `tests/emu/test_escalera_atasco.py` (la gracia, el tope de
10 min y el `corte: "atasco"` en el JSON de `escalera`).

Y dos averías del arnés que mataban corridas, encontradas al hacer esto: (1) el **puerto del cable USB
virtual** estaba fijo en 7643, así que con dos escaleras a la vez la segunda no conseguía su cable y moría
al arrancar (`runs/d35` primera tanda: `vm/qemu.log` cortado en el `power-on` y `terminating on signal 15`
en la salida); ahora `completa.puerto_libre()` elige uno y `--puerto` lo fuerza
(`tests/emu/test_escalera_puerto.py`). (2) El **detector de atasco** contaba el `ulog`, que es un anillo
que se reescribe y cuya cuenta oscila sola (313-317 en `usb1`): un encendido parado contaba como vivo y
no se apuntaba nada. `completa.avanza()` decide con el anillo del núcleo (cuenta de líneas o última
línea) y `escalera` lo usa para el reloj del atasco (`tests/emu/test_escalera_atasco.py`).

### 17.20 D-23 cerrada: guardar la cámara, volver en 0,92 s y disparar (08-12-2026)

La fase 3 pedía «arrancar una vez y volver al estado cámara encendida en un segundo». Arrancar el perfil
«cámara en uso» cuesta **16,1 s** hasta la pantalla de disparo (`runs/snapshot/snapshot.json`, la misma
medida que da `A6K_TIEMPOS=1` en `test_tiempos_camara.py`: 16-45 s según la carga del anfitrión). Ahora
la instantánea vuelve en **0,92 s** y la cámara restaurada **hace foto**: `DCIM/10140102/DSC03046.JPG`
en **3,6 s**, con sha256 nuevo y `foto_valida` (>1 s).

**`savevm` no es el camino, y no por el arnés.** `savevm`/`loadvm` necesita un dispositivo de bloque con
`vm_state`: en esta máquina la NAND es un `mmap` de un fichero crudo (`-M sony-a6000` la mapea el modelo,
no es un `-drive`) y la tarjeta es `raw`, así que `bdrv_all_can_snapshot` no encuentra dónde escribir. El
camino que queda es la **migración a fichero** —`migrate "exec:cat > f"` y `-incoming "exec:cat f"`—, que
es exactamente el mismo código de QEMU que usa `savevm` por dentro: lo que cambia es dónde se guarda.

**(a) Lo que no volvía, medido y no supuesto.** La RAM vuelve **idéntica**: comparadas siete ventanas de
1 MiB de la DDR antes (con la fuente parada tras el `migrate`) y después del load, coinciden las siete —
incluidas las tablas de páginas (`0x8DB38000`) y el framebuffer (`0x8F758000`)—, y las cuatro CPU vuelven
con sus registros (`PC`, `CPSR`, `SCTLR`, `TTBR0`, `halted`). Lo que no volvía era el **estado del mundo
seguro**: `DACR` sólo viaja en su banco non-secure (`add_cpreg_to_hashtable` marca el otro `ARM_CP_ALIAS`;
medido en la lista de cpregs: `DACR key=200f1800 fieldoff=0x398` = `cp15.dacr_ns`), y este invitado corre
en el mundo seguro (`cpsr=0x13` con `SCR.NS=0` → EL3), así que al restaurar `dacr_s` volvía **0** = «todos
los dominios sin acceso». Consecuencia medida con `-d int` en la ventana de 700 ms posterior al load
(`runs/d23-antes/sonda.json`): **0 IRQ**, **112 000 abortos de prefetch** en el vector `0xFFFF000C` y el
vigilante del invitado reiniciando la máquina a los 500 ms — lo que «volvía» era una cámara **reiniciada**,
y la foto que parecía salir después de restaurar salía del arranque, no de la instantánea.

**(b) Lo que faltaba después: los dispositivos.** Con el `DACR` en la corriente (`cpu/secure-dacr`,
`target/arm/machine.c`) la cámara volvía viva y con la pantalla idéntica —firma `c449d5e6c9679db7`,
2 661 IRQ en 700 ms, restore **0,91 s**— pero el **disparador no escribía foto** (`runs/d23-repro`). La
razón: las líneas del teclado de la cámara son GPIO del modelo (`P0.1`/`P0.11`/`P1.5`/`P0.13`) y **ningún**
dispositivo de `hw/misc/cxd90014_*.c`, `hw/gpio/cxd90014_gpio.c` ni `hw/block/cxd90014_nand.c` declaraba
`vmstate`: sus registros volvían a cero, así que el invitado no veía la pulsación (la vista en vivo seguía
—el `ulog` avanzaba— porque eso no depende de esos registros).

**Hecho.** Parche `194-snapshot-dispositivos.patch`, el último de `orden.txt`: `VMStateDescription` en
`target/arm/machine.c` (subsección `cpu/secure-dacr`) y en los 20 dispositivos del modelo (registros,
latches, contadores y estados de trabajo). No viajan, a propósito y anotado: la NAND (su contenido *es* el
fichero `mmap`, que la migración no toca) y `cxd90014_regfile` (ventanas de registro-basura con una
`GHashTable` dispersa). Los `QEMUTimer` no se migran nunca —son del anfitrión—: los periódicos de la
máquina los rearma `180-snapshot-congelado.patch` y los de trabajo se descartan al cargar, así que una
instantánea tomada con una operación de µs en vuelo pierde esa operación (no se midió como problema: a la
vista de disparo no hay ninguna).

**Números de la corrida** (`runs/snapshot/snapshot.json`, `scripts/emu/prueba_snapshot.py`; y su repetición
`snapshot-pytest.json`):

| medida | valor |
| --- | --- |
| pantalla de disparo (lo que se ahorra) | 16,1 s |
| guardar (`migrate`) | 2,5 s, 146 493 716 B |
| **restaurar** (`Popen` → `VM status: running`) | **0,92 s** (repetición: 0,72 s) |
| pantalla tras el load | brillo 10,1 (firma nueva, la vista sigue viva) |
| IRQ en los 700 ms posteriores al load | 2 531 (repetición: 3 193) |
| abortos de prefetch en esa ventana | 106 (un arranque normal: 293) |
| `watchdog expired` tras el load | **0** |
| foto nueva | `DCIM/10140102/DSC03046.JPG` en **3,6 s** |

**Regresión.** `tests/emu/test_snapshot_restaura.py`: la cota (`COTA_RESTAURAR_S = 2,0`) y los ayudantes se
comprueban sin QEMU; la corrida entera es opt-in (`A6K_SNAPSHOT=1`, ~2 min) y **falla antes del cambio**,
que es como se encontró: sin `194` la ventana da 0 IRQ y el log trae el `watchdog expired`, y sin la foto
nueva no hay verde. La corrida de referencia se lee de `runs/snapshot/snapshot.json` para que un rojo no se
pueda tapar reejecutando. El arnés estrena `completa.snapshot_guardar`, `snapshot_restaura` y
`snapshot_prueba` (el ciclo entero), y `prueba_snapshot.py` pasa a ser su envoltorio de línea de órdenes.

**Lo que sigue abierto, con su motivo.** `savevm` sobre `qcow2` exigiría que la NAND fuese un dispositivo de
bloque (hoy es un `mmap` del fichero que el modelo lee y escribe) o un `-drive` extra sólo para la
instantánea: no se hizo porque la migración a fichero ya cumple la medida y no cambia la fidelidad de nada
observable. `cxd90014_regfile` queda fuera por su `GHashTable`: migrarlo es un `VMStateInfo` a mano y
ninguna medida de esta ficha lo necesita.

### 17.21 D-06/D-10: el inventario de MMIO sin modelar, medido y con lector (08-12-2026)

**(a) El instrumento no medía lo que parecía.** `-d unimp` **no** sirve para esto en QEMU 10.1: un acceso
a memoria no asignada no imprime nada (`system/memory.c:1334` sólo escribe con `DEBUG_UNASSIGNED`, que es
de compilación). Lo que sí imprime son los **registro-basura** (`cxd90014-regfile`, `qemu_log_mask(LOG_UNIMP)`
por acceso) y la **trampa** del parche `119` (`estricto=trampa`, prioridad `INT32_MIN`: sólo ve lo que
ningún dispositivo reclama). Y la traza de esa trampa topaba a **135 líneas** en una corrida entera: 64
parejas `(pa, pc)` para la trampa y 32 por registro-basura, y luego una de cada 4 096. O sea que la
medida de §17.11 («`-d unimp`: 0 accesos sin decodificar») era cierta y **no significaba nada**.

Parche **`195-mmio-inventario`**: sube las tablas (512 parejas en la trampa, 4 096 por registro-basura) y
anota **una línea por pareja** en la traza, con el mismo nombre de evento y el mismo formato. No cambia ni
un byte de lo que ve el invitado; el recuento por dirección sale del `-d unimp` de los registro-basura
(que ya existía) y la traza pone el lector. Test: `tests/emu/test_mmio_inventario.py`.

**(b) Lo medido** (`runs/d06-traza-2`, copia del perfil «cámara en uso», tarjeta de la cámara,
`-M …,estricto=trampa,trazas=…` y `-d unimp,guest_errors`; fases separadas por el **desplazamiento** del
fichero de traza en cada frontera, no por tiempo):

| fase | accesos sin modelar | direcciones distintas | parejas (pa,pc) en la traza |
|---|---|---|---|
| arranque hasta la pantalla | **807 324** | 21 336 | 7 350 |
| UI (menú, navegación) | **423 972** | 1 461 | — |
| foto | **75 201** | 3 812 | — |

De los 918 registros que el invitado **lee**, **357 se leen como 0 y no se escriben nunca** (estado puro);
el resto son *eco* (el registro-basura devuelve lo último escrito, y el invitado escribe antes de leer:
13 000 lecturas y 13 000 escrituras en `0xF3003C28`, 4 353 en `0xF2A30034/38/B4`…) o **sólo escritura**
(`0xF3C08280/84/88/8C`, 9 762 escrituras y 0 lecturas en el arranque: no hay valor que modelar).

**(c) Quién los lee** (VA de av-cam; desensamblado con capstone sobre `av-cam.bin` de fábrica,
sha256 `b60c845c…`, base `0x43541000` — la sesión REA se abrió una vez para esta ficha y el proveedor
Ghidra agotó su presupuesto de 60 s en `read_bytes`, así que el desensamblado se hizo contra bytes):

| registro | lecturas | lector | qué hace con el 0 |
|---|---|---|---|
| `0xF3003300` | 6 098 | `0x43AD06E4` | `ldr r0,[r0]` + `and r0,#1` + `bx lr`: **getter del bit 0**. El setter (`0x43AD06EC`, `bfi/st`) no se usa en toda la corrida |
| `0xF3003538..0xF3003560` | 1 652 × 9 | `0x43B69EE2`… | nueve getters de campo (`ldr` + `lsls/lsrs` o `ubfx`): bits 0-12, bits 0-8, bits 16-24. Devuelven 0 = campo a cero |
| `0xF3015600/04` | 1 445 | `0x43B672AA/BA` | lectura de dos palabras de estado en un lazo de 3 s |
| `0xF3015700..0xF30157FC` | 549 × 64 | `0x439C5350/58` | **copia en bloque** (`ldm.w`/`stm.w` de 16 B): el invitado se trae 0x100 B de tabla que en la cámara existen y aquí son ceros |
| `0xF3015Fxx`, `0xF30A0xxx`, `0xF389xxxx` | 100-2 500 | varios | getters de campo del mismo estilo |

**(d) ¿Cambia la conducta? Sí, en la ruta del disparo — y por eso no se modela a ciegas.** La corrida de
la tabla arranca, llega a la pantalla de disparo y deja la foto con esos 357 registros a 0, pero eso no
prueba que el valor dé igual. Prueba de sensibilidad: `A6K_REGFILE_VENENO=1` (parche `195`, sólo con
`estricto`) devuelve **`0xFFFFFFFF`** en cada registro sin modelar que se lee; misma sesión, mismo perfil y
misma tarjeta, sin `-d` (la primera pasada sí llevaba `-d unimp` y escribió **1 GB** de log, así que se
repitió sin él):

| corrida | no modelados | pantalla | brillo | klog/ulog | foto |
|---|---|---|---|---|---|
| `runs/d04-197` (control de la misma configuración) | **0** | 18,1 s | 10,0 | 111/362 | `DSC03046.JPG` 6000×4000 en **3,0 s** |
| `runs/d06-veneno2` (sin `-d`) | **0xFFFFFFFF** | 18,1 s | 10,0 | 119/347 | **ninguna en 90,3 s** |
| `runs/d06-veneno` (con `-d unimp`) | 0xFFFFFFFF | 22,6 s | 9,3 | 117/336 | ninguna en 91,7 s |

Con el veneno el invitado arranca **igual** (18,1 s, mismo brillo, misma pantalla de UI: `ui.png` 23,3 en
las tres) y **no dispara**. O sea: el valor de esos registros **no es inocuo en la ruta del disparo**, y
modelarlos con un número inventado sí puede cambiar la conducta. Cuál de los 357 lo decide no se ha
identificado (habría que repetir el veneno por bloques; el candidato es la copia en bloque de 0x100 B de
`0xF3015700`, que es lo que pide **C-27**). Regla que sale de aquí: **lo que no tiene dato medido se queda
documentado, no modelado**.

**(e) D-10 (`-M virt` frente a máquina completa).** La ficha pedía «correr la misma prueba en las dos
máquinas». La parte que se puede cerrar con lo medido: la aceptación de este repositorio ya **no** usa el
arnés `-M virt` (`aceptar.py` arranca `run.sh`, la máquina completa) y el arranque/UI/foto de esta ficha
se midió en la máquina completa, o sea que el límite queda en la herramienta vieja (`build/emu425/
aceptacion428.py`, no versionada) y no en la aceptación de hoy. Queda `ACOTADA` con eso escrito.

### 17.22 D-05: las dos palancas térmicas, con el factor de upm medido en su propio anillo

**(a) Qué se modela y qué no.** La cadena térmica **no** es del modelo: `upm` compara el código que publica
av-cam (`upm.data+0x346` = `{validez,00,code u16}`) con sus cuatro juegos de umbrales de 10 bits, deja
`nivel` (`+0x124`) y `kind` (`+0x120`) y, con `kind==1` y nivel 3..5, encola el factor **19** (`0x13`) —
`upm_calc_heat_alert_box` 0x6968 y `k_upm_apicb_heat_alert_self_get` 0x520, tema-30. Las palancas mueven
sólo las dos entradas del invitado:

| palanca | qué mueve | dato de la cámara |
|---|---|---|
| `-M thermal-codes=BOX[,BATT]` (ya existía, 170/186) | el u16 del slot A `+0x3A` de la trama del sub-micro | **655** (`0x028F`) y **669** (`0x029D`), los dos códigos vivos de `upm.data+0x390` (`20261206-serie-color` y `ram-servicio-20261020`, los dos con nivel 2); **0** es el valor de la trama capturada («sin medida») |
| `-M adc-idle=U.C=V` (**nuevo, `196`**) | el valor de reposo de un canal del ADC del CXD90014; 1.11 = PA `0xF2407040` es el termistor del imager que lee `GetImagerTemperature` (0x435434A8) | 655 = 29,8 °C (C-23); 1023 = fondo de escala (divide por cero, código 5); 300 = 0,909 V, 1,95 kΩ, **75,2 °C** |

Escala de la NTC del literal pool (3,1 V, 1023 cuentas, 4700 Ω en serie, 10 kΩ a 25 °C, β = 3380 K):
655 → 29,8 °C · 669 → 28,9 °C · 1000 → **−37,7 °C** · 300 → **75,2 °C** · 1023 → división por cero.

**(b) Lo medido** (perfil «cámara en uso», tarjeta de la cámara, `trazas=` para el `off data` del micro y
lectura del **anillo boottime** del invitado en PA `0x834C0000`, que es donde upm escribe su propio
`add_off_factor`):

| corrida | código de caja | pantalla de disparo | factor de upm en el boottime | off data del micro |
|---|---|---|---|---|
| `runs/d05-bt-655` | 655 (medido, normal) | **30,8 s**, brillo 9,3 | **ninguno** | sólo el refresco `factor=0x00 next=0x1f` |
| `runs/d05-bt-300` | 300 (caliente, nivel 5) | no llega (se apaga) | **`add_off_factor: 0x13`** (y luego `0x1d`) | `factor=0x1d next=0x21`, `sus_error=1`, **apagado** a t=21 s |
| `runs/d05-caja-0` | 0 («sin medida») | no llega (se apaga) | — | `factor=0x1d next=0x21`, `sus_error=1`, apagado a t=46 s |

El `add_off_factor: 0x13` de `runs/d05-bt-300` es **la misma línea que dejó la cámara** en
`analysis/camera-dumps/20261130-419-reflash/lectura/0001-203730/bt.txt:229`, y el `0x1d` + `SUS_ERROR` de
después es la de la línea 334; con el código medido de caja (655) no aparece ninguno de los dos. O sea: la
palanca reproduce el aviso y el apagado térmico de la cámara, y el valor por defecto no los dispara (que es
lo que la cámara hace a temperatura ambiente).

**(c) Lo que no se pudo medir y por qué.** El **nivel** de upm (`+0x124`) no se leyó en vivo: la sonda del
parche `142` (`A6K_TERMICA_INST=1`) no llegó a encontrar el `.data` de upm en este perfil antes del apagado
y, además, su barrido (1 MiB cada 50 ms) **retrasa el arranque** — medido: con la sonda, `thermal-codes=655`
no llega a la pantalla en 60 s, y sin ella llega en 30,8 s. Lo que sí queda medido es lo que importa: la
línea del factor, que es la del invitado. El valor del canal **1.11** en la cámara sigue siendo `C-23`
(`EMU-FID-TEMP-IMAGER-VALOR`): el modelo usa 655 como **provisional** y eso no cambia con esta ficha.

Test: `tests/emu/test_palancas_termicas.py` (la propiedad, el canal 1.11, que no se puedan tocar unidades
que no existen, y la aritmética NTC con esos números).

### 17.23 D-07: las tres palancas de lente, y el observable que falta (08-12-2026)

**(a) Las palancas** (`197-palancas-lente.patch`, todas en el modelo del sub-micro/objetivo; ninguna toca
al invitado):

| propiedad | qué mueve | estado que debería salir |
|---|---|---|
| `-M lens-firmware-error=0..0xff` | el byte 5 del bloque 7 de la trama del objetivo (el `lensInfo[38]` que lee el cuerpo) | 241 `LENS FIRMERR` |
| `-M lens-silent=on` | el objetivo no contesta al bloque 7 | 253 `timeout` |
| `-M lens-power-ack=off` | el micro no acusa el TLV `0x03` (data[3] bit 0) | 255 `gave up` |

**(b) Lo medido.** El cuerpo **sí** pide el bloque 7: `f00a0002000700130055` a t≈9,2 s en la traza del
sub-micro, y el modelo contesta en los dos casos. Pero con `lens-firmware-error=0x5a` y con el objetivo
sano (`ok`), sobre el perfil «cámara en uso»:

| corrida | pantalla | klog | ulog | líneas `[BL]` en el anillo boottime |
|---|---|---|---|---|
| `runs/d07-bt-ok` | 21,1 s, brillo 9,3 | 118 | 358 | 0 (de 598 líneas) |
| `runs/d07-bt-firmerr` | 21,2 s, brillo 9,9 | 115 | 356 | 0 (de 598 líneas) |

O sea: **el error de firmware del objetivo no deja rastro en el emulador** ni cambia el arranque. La
variable de estado que documenta el tema-17 para ese camino (`0x43D707C8`) es una **PA de la cámara**:
en el emulador lee 0 con las dos palancas (`runs/d07-est-{ok,firmerr}/estado.json`: `estado=0`, `+38=0`,
`+39..3b=0`), así que tampoco sirve de observable.

**(c) Por qué no se puede cerrar aquí.** El cuerpo pide el bloque y recibe el byte, pero lo que hace con
él no está en `klog`, ni en `ulog`, ni en el anillo boottime, ni en ninguna dirección que este emulador
pueda leer. Afirmar «saca `OFF_BY_LENS_ERR`» o «no lo saca» sería una suposición; lo que hay es la
palanca, la petición medida del cuerpo y la ausencia de efecto observable. El dato que falta es de la
cámara: qué escribe en el anillo `[BL]` al fallar el objetivo y con qué valor de `lensInfo[38]` — va a
`PENDIENTES-CAMARA.md` como **C-09**, precisada con lo de hoy.

Test: `tests/emu/test_palancas_lente.py` (las tres propiedades, el rango de `lens-firmware-error` y que
el bloque 7 lleve el byte pedido).

### 17.24 D-11: OpenGate cabe en el paquete; el diferencial exige la escalera, no la inyección

**(a) El paquete lleva lo que dice.** Construido con `scripts/gui/build_cfw_film.py --version 4.28
--funciones film,pp,exfine,nr,fb,minss,og` (`$A/d11/build-og`), y el **mismo** constructor sin `og`
(`$A/d11/build-sin-og`) como control. El `av-cam` del control da sha256 `3eb75ad684bd8e82`, **idéntico al
4.28 entregado** (`analysis/gui/…/camara-integrado/build/cfw428-listo2`): el diferencial entre los dos
paquetes es exactamente `og`, y no una versión distinta de otra función. En bytes, el paquete de `og` lleva
los dos ganchos (`0x4354ab06` → `b.w` a la cueva `0x43fb8580`; `0x437937c2` → `bl` a `0x43fb8640`), las dos
cuevas escritas y la tabla de seis cuerpos despachada desde la cueva de A1.

**(b) La vía de inyección no da una NAND arrancable.** Inyectado con
`scripts/gui/instala_paquete_nand.instala` sobre copia del perfil «cámara en uso» (preservando `nflasha5`
y sin los miembros `0800_appli/setting/*`, que son del perfil): **`og` y el control `sin-og` se cuelgan los
dos igual**, parados en `stage 1 (loader)`, con el `klog` cortado a 173 líneas que acaban en
`WBI partition[5]`, `ulog` vacío, las cuatro CPU en `0x40049e9c` (`mov pc, lr`) y CPSR `0x93`
(`runs/d11-og/`, `runs/d11-sin-og/`). El síntoma es idéntico con y sin `og`, así que no dice nada de
OpenGate: la NAND que sale de `instala()` no arranca. Sospecha fundada —no comprobada—: `instala()` no escribe
`part_image.sum`, que el loader comprueba antes de saltar a la partición 5, y eso es lo primero que hay que mirar
al rehacerlo por la escalera.

**(c) El control que lo cierra.** La **misma** copia del perfil, sin inyectar, arranca a pantalla de disparo
en **20,4 s** con `klog` 113, `ulog` 353 y sin oops (`runs/d11-base/arranque.json`). O sea: el arnés, la SD
y el perfil están bien; lo que no arranca es la NAND inyectada. Para decidir si el parche se cuelga en la
cámara hay que instalar el paquete por la **vía de la escalera/actualizador** (la que usa el propio
`aceptar.py`), no por inyección directa.

### 17.25 D-04: la foto con la SD de la cámara y la pila hasta `197`, en 3,0 s

**D-04 con la pila actual, sin `-d` y sin traza** (`runs/d04-197`, copia del perfil «cámara en uso» y la
SD de la cámara de 31 374 336 KiB): pantalla de disparo en **18,1 s** (brillo 10,0, `klog` 111, `ulog` 362,
sin oops) y **foto nueva por contenido** —`DCIM/10161208/DSC03046.JPG`, 6000×4000— en **3,0 s** al primer
intento, con `foto_valida` en verde. El `DSC04308.JPG` de la plantilla de `sd_mksd` ya no se usa como
prueba: lo que cuenta es el sha256 nuevo y el tamaño. La corrida de `runs/d06-traza-2` (§17.21) dio la misma
foto en 4,5 s, pero bajo `-d unimp` y con la traza puesta, así que su tiempo no vale como número de ficha.

### 17.26 D-08 y D-09: la ruta del Picture Profile, medida hasta el ISP (08-12-2026)

Se pedía averiguar **qué registros del ISP lee o escribe `av-cam` para aplicar el Picture Profile**, por qué
los dos JPEG salen con los mismos píxeles y hasta dónde llega el vídeo. Las tres medidas son de esta sesión:
una sesión REA (Ghidra 12.1.4, `av-cam.bin` de fábrica, base `0x43541000`, cerrada al acabar), el
desensamblado con capstone contra bytes y **tres corridas** de QEMU con el perfil «cámara en uso»
(`runs/d08-isp`, `runs/d08-isp2`, `runs/d09-video`; dos QEMU a la vez como mucho, todas apagadas y con los
`*.nand` y `sd.img` borrados).

**(a) La ruta, con direcciones.** El selector del PP es **`Backup 0x107031C`** (medido en la cámara:
PP1…PP9 = `00`…`08`, Off = `09`, PP10 = `0A`; `scripts/emu/pp.py`). En `av-cam.bin` esa constante aparece
**una sola vez**, en `0x43817724`, y es la primera entrada de la tabla de identificadores del cargador:

| pieza | dirección (VA de `av-cam`) | qué hace | cómo está medido |
|---|---|---|---|
| selector del PP | `0x107031C` (Backup) | un byte; lo escribe la interfaz | serie de color de la 4.27 |
| lector de propiedades | `0x435613B0(id, u8*)` | una lectura del Backup por id | 32 llamadas dentro del cargador |
| **cargador del PP** | **`0x43817494(modo, idx)`** | lee los 54 bytes del PP y **arma el mensaje `0x4066`** | REA: `local_7e = 0x4066`, `local_80[0] = 5`, `FUN_4381a138(dir, msg, 0x36)`; bytes: `movw r1,#0x4066` + `movs r2,#0x36` en `0x43817B72`/`0x43817B76` |
| tablas por PP | `0x43817724`…`0x43817BE0` | seis juegos de ids, **0x1e de diferencia entre PP** (`id−0x1e`, `id−0x32`, `id+0x46`…) | REA: los seis `case` del `switch` sobre el selector |
| conversores | `0x4381AFBC`, `0x4381B034`, `0x4381AFD4`, `0x4381AFEC`, `0x4381B004`, `0x4381B01C`, `0x4381B04C` | campo del Backup → valor que viaja en el mensaje | REA (una llamada por campo) |
| **aplicador del ISP** | **`0x4381D4AC`** | por banderas en `[r4+2]`… lee el registro del look y llama a los escritores | bytes: lectura de `[r4+0x02]`… `[r4+0x6F]` y `bl` a los escritores; **sin llamadores resueltos** (REA y el barrido de bytes coinciden: se llama por puntero) |
| escritores del ISP | `0x43B67238` (dos llamadas), `0x43B675E0`, `0x43B69312`, `0x43B69216`, `0x43B665B6`, `0x43B6C94A`, `0x43B6CF56/CFBE`, `0x43B6747C` | matriz, saturación, detalle, etc. | `bl` directos desde el aplicador; mapa del bloque CC en el árbol de QEMU (`docs/A6000_ISP_REGISTER_MAP.md`, [V] en cámara) |
| bloque del ISP | `0xF3200000` + `0x15300` (tono, 96×u32), `+0x1550C` (matriz 3×3 Q10), `+0x156AC..C0` (saturación), `+0x15C10` (detalle) | lo que la máquina entrega en el *regfile* perezoso `io-f0` | volcado en vivo con `xp` (abajo) |

O sea: **el PP no va del Backup al ISP**. Va del Backup a un mensaje interno `0x4066` de 0x36 B que `av-cam`
se manda a sí mismo; el que escribe el ISP es `0x4381D4AC`, con los valores ya convertidos. Ni el cargador
ni el aplicador se disparan con el byte del Backup: entre los dos hay un mensaje que este arnés no envía.

**(b) El invitado hace su parte… para otras cosas.** Volcado en vivo (`xp /96xw 0xf3215300` del monitor, que
lee por el espacio de direcciones y devuelve lo que el *regfile* tiene latchado):

| fase | `0xF3215300` (tono de foto) | `0xF3015300` (la otra tabla) | `0xF3215500` matriz, `0xF32156A0` saturación |
|---|---|---|---|
| PP1 al arrancar | **96 palabras no nulas** (0x0F, 0x1E, 0x33, 0x43, 0x54, 0x65…) | 96 palabras, **otra** curva (0x0A, 0x15, 0x1F, 0x2E, 0x3E, 0x4F…) | cero |
| con PP10 (`0A` leído de vuelta) | idénticas | idénticas | cero |
| con Off (`09` leído de vuelta) | idénticas | idénticas | cero |
| tras la foto y volviendo a PP1 | idénticas | idénticas | cero |
| dial a **Movie** | idénticas | **96 palabras distintas** (0x0E, 0x1B, 0x28, 0x37, 0x48, 0x58…) + 6 de `0xF3015600` | cero |

Los cuatro volcados del PP son **idénticos palabra a palabra** (0 diferencias en 9 bloques) y el del dial a
Movie cambia 102 palabras: el instrumento ve los cambios del invitado, y el invitado **no** reacciona al
selector del PP. Su eslabón es el mensaje `0x4066`, que este arnés no envía: la interfaz del CFW escribe el
byte y nada más (G109 ya lo decía: «no sale ninguna orden a `av-cam`»).

**(c) Por qué los dos JPEG salen con los mismos píxeles.** Dos causas, y la segunda basta por sí sola:

1. El invitado no reprograma el ISP al cambiar el byte (b).
2. El codificador emulado **no usa el YC del invitado**: `cxd90014-sa` pinta el fotograma desde su propia
   fuente —`-global cxd90014-sa.still-source=file:…/sensor.ppm`, y sin fuente, barras de color— y su comentario
   lo dice: «no picture data exists in the guest (the develop / resize chain moves none)». La foto de la
   aceptación es de **barras**: 6000×4000, media `[104.5, 105.2, 104.7]`, que es lo que dan las barras al
   75 % con la rampa de gris (`0.75·97.5 + 0.25·127.5 = 105`), y el `sha256` de los píxeles es
   **`58e5c175d6a72168` en las dos fotos y en todas las corridas anteriores** (`acept-0612`, `acept-183`,
   `acept-perfil`, `acept-perfil-20261208`, `d08-isp2`). Lo único que cambia entre las dos fotos son 74 bytes
   de EXIF, que es lo que ya había medido EMU-FID-EFECTO-PP-FALSO.

**(d) Lo que se ha modelado: nada, y por qué.** El dato de la cámara para el look existe pero **no basta para
afirmar cómo cambia la imagen**: `runs/serie-color/delta-e.json` da el ΔE medio por PP contra `pp_off`
(pp10 16,2; pp1 8,8; pp2 7,9; pp4 7,1; pp9 16,0) con el ruido de luz de la misma serie en **7,27**, o sea que
solo pp10/pp9 se separan con holgura del ruido, y **es una sola escena**. Ajustar una transformación con esa
escena y darla por buena midiéndola contra sí misma no predice nada; es justo lo que D-08 prohíbe. Lo que sí se
ha hecho es que el emulador **diga dónde se pierde**: el paso `funcion_pp` de `aceptar.py` vuelca ahora la curva
de tono antes y después (campo `isp` del paso) y la causa del `BLOQUEADO` distingue «el invitado no reescribió
el ISP» de «lo reescribió y el modelo no lo mira». `tests/emu/test_pp_ruta.py` fija el analizador del volcado,
la unicidad de `0x107031C` y el armado del mensaje `0x4066`.

**(e) D-09, el vídeo.** Medido con el dial en **Movie** (propiedad `mode-dial` de la máquina, no teclas):

* el invitado **sí** entra en Movie y **sí** reescribe su tabla de tono (`0xF3015300`, 96 palabras distintas
  y 6 de `0xF3015600`): la ruta del ISP de vídeo se ejecuta en el emulador;
* **el primer punto que el modelo no da** está antes del codificador: en Movie el `ulog` se llena con
  `[CAMERA_MAIN_SYNC] job_RCV_dataset_main: RC_ERR:0x07 rcct_DistCorrectionV error!`,
  `RCV overflow VD Seq Refresh!`, `[DMAC8] pbl_dmac_close() is not open. semcnt=1` y
  `VD_Sequence: start delayed …` **142 veces en 100 s**, una por trama; la misma corrida en modo **P** tiene
  **0** de esas líneas y sí conserva sus mensajes de interfaz (`ViewStlRec`). O sea: la etapa de corrección de
  distorsión del trabajo `RCV` falla en cada trama y el anillo de log del userland (64 KiB) se satura;
* no se graba nada: 16 s con el disparador pulsado en Movie no dejan **ningún** fichero en la SD
  (`sd_tras_video: []`), ni MP4 ni XML, y el log de QEMU de esa ventana está vacío. El clip de la aceptación
  sigue siendo el que graba `ffmpeg` en el anfitrión.

Con eso, D-09 se queda en `ACOTADA`: la ruta del ISP de vídeo está medida y el límite está identificado en una
etapa concreta (`rcct_DistCorrectionV` del `job_RCV_dataset_main`), no en «nada del codificador está modelado».
La petición exacta a la cámara está en **C-28** y **C-29** de `docs/emu/PENDIENTES-CAMARA.md`.

**(f) Tests.** `python3 -m pytest tests/emu -q` → **224 verdes, 21 omitidas** (las 4 nuevas de
`test_pp_ruta.py`); `ruff check scripts/emu tests/emu` sin avisos nuevos (los 5 de `mide_foto.py` son de antes).

### 17.27 D-37: el vigilante es fiel y la sección del invitado no tiene final — medida con instrucciones (08-12-2026)

**De qué se trataba.** D-37 quedó `CERRADA` con una medida del modelo (el vigilante no llega tarde) y un
límite escrito a mano: «la sección de `errind` mezcla esperas fieles con trabajo de CPU que bajo TCG tarda
varias veces más, así que cae alrededor de los 500 ms». Eso no es una medida. Quedaba por contestar una
pregunta de dos filos: **¿el reinicio es un artefacto de la velocidad de TCG** (la sección sería corta en la
cámara y larga en el anfitrión) **o el invitado tarda de verdad lo mismo que en la cámara**?

**(a) Lo que faltaba para medirlo: contar lo que hace el invitado.** Sin `-icount`, el reloj virtual de QEMU
**es** el del anfitrión, así que la duración de un hueco de 500 ms no distingue «el invitado trabajó 500 ms»
de «el anfitrión no lo ejecutó». El parche **`198-vigilante-trabajo-del-invitado`** (en la pila, apagado por
omisión) añade lo mínimo para separarlo:

* un contador de **instrucciones ejecutadas por el invitado** (`include/hw/arm/a6k_instr.h` +
  `accel/tcg/cpu-exec.c`: suma `tb->icount` al salir de cada bloque traducido);
* `A6K_SIN_CADENA=1` → apaga el encadenado (`CF_NO_GOTO_TB` y `CF_NO_GOTO_PTR`): cada bloque vuelve al bucle
  de TCG y el contador es **exacto**, a costa de ejecutar más lento. **Es el modo con el que se cuenta.**
* `A6K_WDT_INSTR=1` (+ `A6K_WDT_INSTR_UMBRAL_MS`, 200 ms por omisión) → el vigilante anota en el `qemu.log`,
  en cada alimentación del invitado que cierra un hueco largo y al vencer, los **ms de reloj virtual**, los
  **ms de anfitrión**, las **instrucciones del invitado** del hueco, el ritmo del hueco y la media del
  arranque, y las **lecturas del registro COUNT** (cada una es una vuelta de un `udelay` sobre el reloj del
  SoC, `cxd4115_read_cycles`);
* `A6K_WDT_SIN_RESET=1` → al vencer, **no reinicia**: deja seguir al invitado para poder medir la sección
  entera. Sin la variable el vigilante reinicia como en la cámara.

Sin ninguna de las tres variables el invitado no ve diferencia y el vigilante reinicia igual que antes
(`tests/emu/test_vigilante_trabajo_invitado.py`, 6 pruebas de fuente; fallan sin el parche).

**(b) Las cifras.** Perfil «cámara en uso» sobre copias de la maestra, dos QEMU a la vez salvo donde se dice:

| corrida | modo | arranques | con `watchdog expired` | oops (trampa `0x43a3aa5a`) | sección al vencer | instrucciones del invitado en la sección |
|---|---|---|---|---|---|---|
| `runs/d37-instr-1138` | normal, `A6K_WDT_INSTR=1` | 8 | **2** (3 reinicios) | 3 | 500,6 / 500,5 / 500,6 ms | 698 825 / 333 462 / 480 480 *(por bloque: subcuenta el encadenado)* |
| `runs/d37-conteo-exacto-20261208` | `A6K_SIN_CADENA=1` | 6 | **1** (2 reinicios) | 1 | 500,6 / 500,5 ms | **24 388 032 / 21 702 953** *(exactas)* |
| `runs/d37-seccion-entera-20261208` | `+ A6K_WDT_SIN_RESET=1` | 2 | 1 (sin reinicio, palanca) | 1 | 500,5 ms | **26 159 286** |
| `runs/d37-sin-reset-klog-20261208` | normal `+ SIN_RESET`, 1 QEMU | 1 | 1 (sin reinicio) | 1 | 500,6 ms | 287 247 *(por bloque)* |

El ritmo del anfitrión en el modo exacto es **43 357-52 262 instrucciones/ms** (43-52 MIPS efectivos) y la
media del arranque entero en ese mismo modo es **50 578-52 609 instrucciones/ms**: durante la sección el
anfitrión ejecuta al **mismo ritmo que en el resto del arranque**. No hay anfitrión parado: la sección no es
un hueco de planificación, es trabajo del invitado.

**(c) La sección no termina, y eso cambia la respuesta.** Con `A6K_WDT_SIN_RESET=1` (una QEMU sola, 100 s de
tope) el vigilante vence a los 500,6 ms con la CPU0 en `0x40051730` y **el invitado no vuelve a alimentarlo**:
`runs/d37-sin-reset-klog-20261208/b0/vm/klog.txt` termina en el oops de `liro-kliro_99` (código
`f0a0 2000 bd08 2300 (701b) b508`, el `strb r3,[r3]` de la división por cero) y no imprime **nada** en el
resto de la corrida; el anillo se queda en `[3.60 s]` y no hay `WDT:RSTREQ_STAT` ni `kernel BUG at wdt.c:182`
porque la CPU0 lleva **CPSR.I=1**: su IRQ del vigilante no se atiende nunca. Lo mismo en el modo sin cadena
(`runs/d37-seccion-entera-20261208/b0`, un solo vencimiento y ni una alimentación más). O sea:

* **la sección del camino de error no es una cuenta corta que TCG alarga: no tiene final propio.** El
  indicador de error de Sony se queda encendido con las interrupciones cortadas, y de ahí solo se sale por
  el reinicio del vigilante.

**(d) Por tanto: la hipótesis «el límite es la velocidad de TCG» se rechaza en su premisa, y el vigilante se
queda como está.** El contraste con la cámara es directo, en su propio log
(`analysis/camera-dumps/mem-20261020-log/log.txt`):

| caso de la cámara | oops | lo que sigue | desenlace |
|---|---|---|---|
| `:5622` | `Internal error: Oops: 17 [#1]`, `free_block+0x4c`, `psr=60000113` | 2 ms después `WDT:RSTREQ_STAT=0x0` y `kernel BUG at arch/arm/mach-cxd90014/wdt.c:182!` | `WARMBOOT` (`:5637`) |
| `:5767` | `Oops: 817 [#1]`, `memcpy+0xcc` (LR `vsnprintf`), `r0=fffffffc` | el volcado se **corta a mitad** (`346 ` secuencia de registros) | `WARMBOOT` (`:5782`) |
| `:6099` | `Oops: 17 [#1]`, `free_block+0x4c` | el volcado se **corta a mitad** (`Stack:` sin cuerpo) | `WARMBOOT` (`:6110`) |

La cámara, con un oops, también acaba reiniciada por su propio vigilante y también con el volcado cortado a
mitad: el vigilante del modelo está haciendo lo mismo. Lo único que cambia con la velocidad es **cuánto
trabajo del invitado cabe en esos 500 ms**: 21,7-28,7 M de instrucciones medidas en el anfitrión frente a los
~200-300 M que haría un Cortex-A5 a ~600 MHz en el mismo tiempo (factor ≈ 8-12, coherente con 43-52 MIPS de
TCG frente a 400-600 MIPS de la cámara). Con una sección **acotada**, ese factor sería la diferencia entre
reiniciar y no reiniciar; con una sección **sin final**, no cambia el desenlace: el vigilante vence igual.

**(e) Qué queda abierto, y por qué no se toca el modelo.** El reinicio no es un fallo del vigilante sino el
final del camino de error del invitado, y ese camino lo abre **el oops de `liro-kliro_99`**
(`EMU-FID-LIRO-OOPS` / `EMU-FID-LIRO-WBI`). La frecuencia de reinicios (8 de 16 en D-37, 2 de 8 y 1 de 6 en
estas corridas) sigue a la del oops, no a la carga del anfitrión; en `runs/d37-instr-1138/b6` hay oops
**sin** reinicio y en `runs/d37-conteo-exacto-20261208/b0` un oops de **otra familia** (`0x439c539c`), que es
la primera vez que aparece y hay que vigilar. La petición exacta a la cámara para cerrar el oops (copia
cálida del WBI y volcados de sus oops) está en **C-30** de `docs/emu/PENDIENTES-CAMARA.md`. Hipótesis que
sigue viva y no se ha descartado: que el invitado espere a un dispositivo que el modelo no contesta
(`errind_delay` lee el reloj del SoC 86 000-891 000 veces en la sección, así que es un bucle de espera sobre
el reloj, no una espera de dispositivo, pero no se ha mirado con gdb qué compara).

**(f) Un camino que no sirve: `-icount`.** Se probó `-icount shift=0` para tener el reloj del invitado
desacoplado del anfitrión (`runs/d37-icount0-sonda`): el invitado llega al cargador (`LD3: Load Image WBI1
MODE#11 … 999 sections`) y **el monitor deja de responder** (el `screendump` deja de refrescar el PNG y no
hay pantalla en 240 s); se mató por PID. Queda anotado para no repetirlo: el conteo se hace con
`A6K_SIN_CADENA=1`, que no toca el reloj.

**(g) Cierre y evidencia.** `EMU-FID-WDT` se queda **cerrada** con la causa y ahora con la medida de que el
invitado no sale de la sección; el modelo del vigilante **no cambia** (no se toca `cmp`, ni el reinicio, ni la
entrega de la IRQ). Evidencia: `runs/d37-instr-1138/{sonda.json,b*/}`, `runs/d37-conteo-exacto-20261208/`,
`runs/d37-seccion-entera-20261208/`, `runs/d37-sin-reset-klog-20261208/b0/vm/klog.txt`,
`runs/d37-icount0-sonda/`, `runs/d37-198-arranques-20261208/`; cifras crudas en
`runs/d37-instrumentacion-20261208/numeros.json`.

### 17.28 EMU-FID-LIRO-WBI: el cero es de Sony y el oops es una carrera del invitado (08-12-2026)

**De qué se trataba.** §17.17 dejó el oops de `liro-kliro_99` reducido a su última pregunta: el registro
`0x43f7f5ee` que se divide por sí mismo (`0/0` → trampa `0x43a3aa5a`) llega a cero desde la **copia cálida**
de LIRO, y un watchpoint de gdb solo veía **una** escritura en toda la bota.  Faltaba (a) saber si el origen y
el destino de esa copia cambian entre arranques, (b) si lo que cambia es una carrera, (c) si la carga del WBI
es determinista y (d) si el cero es de **nuestro sellado**.  Los cuatro pasos, con 16 arranques del perfil y
`hilos=2`, están medidos y el informe completo con la tabla está en
`docs/emu/informe-liro-wbi-20261208.md`.

**(a) La herramienta: un watchpoint en el mapa físico, no en la MMU.** Lo que un watchpoint de gdb no puede
ver es una escritura que no venga de la CPU.  El parche **`199-copia-calida-y-escritor`** (último de
`orden.txt`, apagado por omisión) trae dos mitades: un latido de 2 ms sobre el anillo `klog` que, al ver la
línea `cp_backup` que LIRO imprime **antes** de copiar, vuelca la copia cálida entera (PA `0x82FFF000`,
1 416 487 B) y el bloque del registro (PA `0x8303B000`), y al ver `liro resume complete` vuelca el destino
(PA `0x83F430D9`) y su página del registro (PA `0x83F7F000`); y un **watchpoint de escritura físico** sobre
una región de E/S solapada a la DDR que anota ms, PA, tamaño, valor, CPU y PC y **reenvía el acceso a la RAM
byte a byte**, así que el invitado ve lo mismo.  Los repartos son los que midió `gva2gpa` sobre la máquina en
marcha, **`PA = VA + 0x40000000`**, no una suposición.  Sin las variables no se crea el latido ni se solapa
nada (`tests/emu/test_copia_calida_escritor.py`).

**(b) Los 16, con el origen y el destino en sha256.** `runs/liro-wbi-16-20261208-1140`, 16 arranques con
`hilos=2`: **6 oops de 16**, los 6 con reinicio del vigilante.  Lo que dicen los hashes:

| medida | resultado en los 16 arranques |
|---|---|
| bloque del registro en el **origen** (4 KiB en `0x8303B000`) | **idéntico en los 16** y todo a cero: `ad7facb2586fc6e966c004d7d1d16b024f5805ff7cb47c7a85dabd8b48892ca7` |
| página del registro en el **destino** (4 KiB en `0x83F7F000`) | **idéntica en los 16**: `60ed437e3018721321d87e4836d414c6c4750c44cd96c57f1eb9946fd87f4d09` |
| región del origen entera (1 416 487 B) | 16 sha256 distintos, pero **solo 20 bytes de diferencia** entre arranques: dos registros de `log` del propio invitado (`0xc2100..0xc2110`, `0xe4148..0xe4150`), fuera del bloque |
| región del destino entera | 16 sha256 distintos: es memoria viva del invitado |

O sea: **el cero viene siempre en la copia y el destino acaba siempre igual**; lo que cambia no es el
contenido, es **cuándo se lee**.  La tabla por arranque, con los sha256 completos, está en
`runs/liro-wbi-16-20261208-1140/copia-calida-sha256.json`.

**(c) La cronología, con el escritor de cada byte.** Con dos ventanas estrechas
(`0x83f7f5ee:0x4`, la palabra que escribe el relleno, y `0x83f7f5f8:0x4`, las que lee la división) la
historia de un arranque limpio (`b0`, ms de reloj virtual) es: **8 950** el `memcpy` del `cp_backup` escribe
ceros (`cpu=0 pc=0x4017c514`); **9 483** el **relleno de parámetros de av-cam** escribe los valores buenos
`0x1000`, `0x15e8`, `0x10ff`, `1`, `1`, `3`, `2` (`cpu=2 pc=0x438fb0e6`, `FUN_438fb0cc`, al que solo llama
`0x4384d67e`); **9 507** la **conversión** lee `X[0]=0x1000`, `X[0xa]=1`, `X[0xc]=3` y hace `(1<<8)/3`
(`cpu=0 pc=0x43b28dd2`, `…f4`, `…f8`); y a partir de ahí las dos se repiten cada **66 ms** (15 Hz) con el
relleno **22-24 ms por delante**.  En un arranque que oopsea (`b1`) las dos tareas salen **al revés**: la
primera conversión es a los **9 482** y lee `X[0]=0`, `X[0xa]=0`, `X[0xc]=0` → `0/0`; el primer relleno llega
a los **9 527**, ya tarde.  Con los tiempos del invitado: `cp_backup` en `[4.600]`, `liro resume complete` en
`[4.711]`, `Restarting tasks ... done.` en `[4.719]` y el oops en `[5.031]`, o sea **312 ms** después de
reanudar las tareas y **431 ms** después de la copia.  Y **en 5 de los 6 oops** la primera lectura de la
conversión es con `X[0]=0`; en los 10 limpios el relleno va delante.

**De quién es cada escritura.**  En toda una bota el bloque `0x43f7f5ee` solo lo escriben tres cosas, todas
del invitado: el `.bss` de la etapa 1 con ceros (`pc=0x4017a8e0`), el `memcpy` del `cp_backup` con ceros
(`pc=0x4017c514`) y el relleno de av-cam con los valores buenos (`pc=0x438fb0e6`).  **Ningún dispositivo
escribe ahí**, y el `cp_backup` no es el último: lo es el relleno.  La conversión es `FUN_43b28d88`, que no
tiene llamadas directas —su único rastro es un puntero Thumb en la tabla de datos `0x44024a64`— y corre en el
hilo `liro-kliro_99` **dentro** de un `osal_snd_sync_msg` (`__default_cb [osal_uipc]` ←
`__osal_snd_sync_msg+0x14c` ← `osal_snd_sync_msg` ← `0x4356123b` en la traza del oops).  El `Code:` del oops
lo firma: `r4=43f7f5ee`, `r2=0xb0` (`__aeabi_idiv`), `r0=0 r1=0` y `Code: f0a0 2000 bd08 2300 (701b) b508`.

**(d) El cero es de la cámara.**  `data/wbi/ram.bin` es el `nflasha5` de fábrica del actualizador 3.21
ya decodificado en secciones (`data/wbi/map.tsv`, 1 164 secciones; `data/README.md`: «factory warm-boot
image (nflasha5) inside the updater») y **es el mismo fichero que el de la cámara**: los primeros
42 293 120 B de `analysis/camera-dumps/nand-20261020/dev_nflasha5.bin` (repo principal) son byte a byte el miembro
`0700_part_image/dev/nflasha5` del paquete (`sha256 fe080cda…`, `WBI1` + 1 164 secciones), y el volcado
del 05-11 es idéntico (`ade69623…`).  Decodificados con `fwtool` (`fwtool.sony.wbi` + LZ77; los sellados
de la cámara dicen `prof`, se lee la cabecera sin mirar la magia), la región que copia el `memcpy`
(`PA 0x82FFF000`, 1 416 487 B) sale **idéntica en la cámara y en el paquete**
(`sha256 d439a92c8c77f7029aced843442ac180c616b14ca7b81c4530d8fe36e77eac34`): el bloque del registro
(`+0x3c515`, `0x28` B) es `00…00` (`sha256 2c34ce1d…`), la página `0x3c000..0x3d000` tiene **0 bytes no
cero** y hay **80 páginas de 4 KiB no cero**.  El volcado del emulador (`b0`) tiene el mismo bloque y la
misma página, 82 páginas no cero y difiere en **51 508 bytes, 0 de ellos en el bloque**: son punteros ya
instanciados y los `log` del invitado (`0xc2100..0xc2110`, `0xe4148..0xe4150`), que son justo las dos
páginas de más.  O sea: **el cero no es del sellado emulado, está en la imagen cálida de la cámara.**
Dos correcciones a lo que decía la primera versión de este apartado: el «82 zonas no cero, las mismas»
era el número **del emulador** (el de fábrica y el de la cámara es 80), y el `nflasha5` que hornea la
maestra **no** es el del paquete —`runs/esc184/nflasha5.bin` dice `WBI1` + **999** secciones
(`sha256 11baa397…`) y lo escribió **el invitado** en la escalera (`SSBI Create Completed!` a 3,65 s y
`LD3: Load Image WBI0 MODE#11 … 999 sections, 0xa576000 bytes`); la cámara también resella (su volcado
del 27-11 es `prof` + 1 397 secciones y ni siquiera mapea la región del bloque)—.  Eso no cambia (d),
pero deja abierto comparar sección por sección el sello del invitado con el de la cámara.  Las `wbi1`
versionadas en este repo solo traen `SHA256SUMS` y los `pull.log`, pero el binario de la cámara sí está
en el repo principal (`analysis/camera-dumps/{nand-20261020,nand-20261105,20261127-wbi-nflasha5}/`), que
es de donde `completa.py` toma `DUMP`.

**(e) Qué se concluye, y qué no se toca.**  El oops es una **carrera del invitado**: dos tareas de av-cam se
despiertan a la vez tras la reanudación de LIRO, la que rellena los parámetros del imager (cada 66 ms) y la que
ejecuta el *callback* de la conversión dentro de un mensaje síncrono; si la segunda llega primero, lee `0/0` y
se mata.  El modelo no participa en ninguno de los dos caminos: no escribe el bloque, no decide el orden y no
puede ordenar hilos del invitado.  Lo único que aporta es el tiempo —TCG es 8-12× más lento que el Cortex-A5 y
con el anfitrión cargado la ventana se abre más (con dos QEMU 6-8 de 16, con uno 0-2 de 8)—, y eso no se
arregla sin inventar conducta: las dos únicas maneras de bajar el oops a 0 son escribir valores buenos en el
bloque desde la placa (es RAM del invitado, no un registro) o retrasar la tarea del cliente.  **El número de
cierre medido, sin palancas, es `{"total": 16, "vigilante": 7, "oops": 8, "oops_trampa": 7, "sin_pantalla": 2,
"sin_foto": 4}`** (`runs/liro-wbi-16-limpio-20261208-1305`): **7 reinicios del vigilante y 8 oops de 16**, 7 de
ellos la trampa `0x43a3aa5a` y uno de **otra familia** (`0x436c5142`, `b6`, a los 23,8 s, `ldr` con `r6=0`
sobre la dirección `0x20`).  Es la misma proporción que con la palanca puesta (6 de 16).  El vigilante sigue
como estaba (§17.27) y no se toca.

**(f) Lo que queda abierto, y por qué la ficha cambia de forma.**  `EMU-FID-LIRO-WBI` se **cierra**: el cero
viene de la imagen de fábrica y la carga del WBI es determinista.  `EMU-FID-LIRO-OOPS` se queda **abierto**
con la causa y los escritores medidos, y el ojo puesto en las otras dos familias que han aparecido una vez
cada una (`0x439c539c` en `b8` de la tanda con palanca y `0x436c5142` en `b6` de la de cierre).  **C-30 pasa de provisional a petición firme**, pero pide otra
cosa de la que pedía: ya no la copia cálida, sino (1) **dos o más volcados de oops de la cámara con su línea
`Code:`** para ver si alguna vez es **esta** trampa (`PC 0x43a3aa5a`, `r0=0 r1=0 r2=0xb0 r4=43f7f5ee`,
`Code: f0a0 2000 bd08 2300 (701b) b508`) o son siempre las suyas, y (2) **los tiempos del imager** —cuánto
tarda en rellenar el bloque tras una reanudación cálida y cuánto la primera conversión—, que es la magnitud
que decide la carrera.  Si la cámara pierde también esa carrera, el emulador está siendo fiel a un fallo del
firmware y `EMU-FID-LIRO-OOPS` se cierra como NO_DIVERGENCIA.

**(g) Evidencia y método.**  `runs/liro-wbi-16-20261208-1140/` (los 16 con la palanca: `copia-calida.json`,
`copia-calida-sha256.json`, `b*/calida-*.bin`, `b*/watch.txt`, `b*/klog.txt`),
`runs/liro-wbi-16-limpio-20261208-1305/` (los 16 de cierre), `runs/liro-wbi-una-20261208-0946/` (la primera
bota con `gva2gpa`), `runs/liro-wbi-199-20261208-1000/`; `runs/liro-wbi-wbi-camara-20261208/` ((d) sin QEMU:
`wbi-camara.json` con la región decodificada de la cámara, del paquete y del emulador) y
`runs/liro-wbi-nflasha5-20261208/esc-nflasha5.bin` (`WBI1`+999 de la maestra);
`$A6000_COMPLETO/a6000-qemu/data/wbi/{ram.bin,map.tsv}`; los `nflasha5` de la cámara en el repo principal
(`analysis/camera-dumps/{nand-20261020,nand-20261105,20261127-wbi-nflasha5}/dev_nflasha5.bin`); informe
`docs/emu/informe-liro-wbi-20261208.md`.  Dos cosas del método, para el que repita: los 16 se
corrieron en **8 tandas de 2 con reintento** porque el `oom-killer` del anfitrión (15 GB, canje lleno) mata un
QEMU de vez en cuando y `arranques_perfil` se cae con `ConnectionRefusedError`; y `montar.sh` no sirve hoy
porque exige `references/external/a6k-emulator` en `28455f9` y el árbol está en `7082b40` — la palanca se
aplicó con el mismo `patch -p1 -N --fuzz=0` de `orden.txt` y `ninja qemu-system-arm`, y el árbol queda con la
pila entera, `01`…`199`.
\n
### 17.29 D-37 / EMU-FID-LIRO-OOPS: el disparador **no** es el reparto de hilos de TCG (08-12-2026)

**La pregunta que quedaba.** §17.28 dejó el oops de `liro-kliro_99` reducido a una carrera entre dos tareas
del invitado: el **relleno de parámetros del imager** (`pc=0x438fb0e6`, `FUN_438fb0cc`, `cpu=2`) y el *callback*
de la **conversión** que divide (`pc=0x43b28dd2`, `FUN_43b28d88`, `cpu=0`, dentro de un `osal_snd_sync_msg`),
que lee el bloque `0x43f7f5ee`. Si esa primera lectura cae **antes** del primer relleno lee ceros, hace `0/0` y
salta la trampa de Sony (`0x43a3aa5a`). Quedaba una hipótesis razonable sin medir: que el orden lo decidiera **el
anfitrión**. `run.sh` no pasa `-accel`, así que QEMU arranca TCG en su defecto (`thread=multi`), y la máquina
`sony-a6000` declara `default_cpus = 4` (`qemu-overlay/hw/arm/sony_a6000.c`): **cuatro hilos del anfitrión**
ejecutando las cuatro vCPU a la vez. La ablación es `-accel tcg,thread=single`, que ejecuta los vCPU de uno en
uno.

**La palanca, y por qué no cambia nada por omisión.** `completa.accel_tcg(reparto)` traduce `single`/`multi` a
`-accel tcg,thread=…`, y `Sesion`, `tiempos_arranque` y `arranques_perfil` lo aceptan. **Sin `accel` no se pasa
`-accel`**, con lo que la línea de órdenes de todas las corridas anteriores de este informe se reproduce igual
(lo fija `tests/emu/test_accel_tcg.py`, que falla antes del cambio; la prueba además comprueba que `run.sh`
sigue sin pasar `-accel`, que es lo que hace que la palanca mande).

**(a) Las dos tandas de 16, sin palancas.** Mismo perfil «cámara en uso», mismas copias de
`runs/esc184/perfil-camara`, misma tarjeta de la cámara, dos QEMU a la vez (`arranques_perfil(16, …, hilos=2)`),
16 arranques por configuración. `thread=multi` es la tanda de cierre de §17.28(e)
(`runs/liro-wbi-16-limpio-20261208-1305`); `thread=single` es nueva
(`runs/tcg-single-16-20261208`, 897,8 s de reloj de anfitrión, 8 tandas de 2 con reintento).

| medida | `thread=multi` | `thread=single` |
|---|---|---|
| **oops** (cualquier familia) | **8 de 16** | **8 de 16** |
| **trampa `0x43a3aa5a`** (`oops_trampa`) | **7 de 16** | **7 de 16** |
| `watchdog expired` (reinicios) | 7 de 16 | 8 de 16 |
| sin pantalla de disparo en 60 s | 2 de 16 | 5 de 16 |
| sin foto | 4 de 16 | 3 de 16 |
| foto, mediana (rango) | **3,8 s** (3,2-4,4) | **8,5 s** (6,8-10,1) |
| pantalla, mediana (rango) | 27,5 s (22,2-46,4) | 34,5 s (32,2-57,7) |
| familias de oops vistas (arranques) | `0x43a3aa5a` en 7, `0x436c5142` en 1 | `0x43a3aa5a` en 7, `0x439c539c` en **8** (los mismos que reinician), `0x43aeb6b6` en 1 |

Es decir: **el mismo número de trampas con los vCPU de uno en uno que con cuatro hilos en paralelo** (7 de 16 en
las dos). El paralelismo de MTTCG **no** es el disparador; si lo fuera, quitar el paralelismo habría bajado el
oops a cero. Lo único que cambia con `single` es **el precio**: la foto pasa de 3,2-4,4 s a 6,8-10,1 s (las 13
fotos de la tanda están por encima de la cota de 4 s), hay 5 arranques sin pantalla en 60 s en vez de 2, y
aparecen dos familias de oops que en `multi` no salieron en esa tanda: `0x439c539c` en los **8** arranques
que reinician (`r2=0xfffffffc`, `LR=0x438102cb`, después de la trampa y con CPSR.I=1) y `0x43aeb6b6` en uno.
Eso no cambia el recuento de trampas, pero dice que `single` **también cambia la forma del camino de error**, y
es otra razón para no ponerlo por defecto.

**(b) El orden exacto, con la palanca `199`, en los dos repartos.** La misma ablación con el watchpoint físico
(`A6K_WATCH_CALIDA=0x83f7f5ee:0x28`, `A6K_WATCH_CALIDA_LECTURAS=200`) deja, por arranque, el ms de reloj virtual
del primer relleno (`0x438fb0e6`) y de la primera lectura de la conversión (`0x43b28dd2`). Las dos tandas de 16
(`runs/liro-wbi-16-20261208-1140` para `multi`, `runs/tcg-single-199-20261208` para `single`):

| tanda | pares orden/valor medidos | conversión primero | trampa con conversión primero | trampa con relleno primero | delta (conversión − relleno) |
|---|---|---|---|---|---|
| `multi` + `199` | 16 de 16 | **5** | **5 de 5** | 1 de 11 | −45, −42, −42, −42, −40, +4, +15, +22, +22, +23, +24, +25, +26, +26, +33, +126 ms |
| `single` + `199` | 16 de 16 | **6** | **6 de 6** | 1 de 10 | −138, −115, −108, −73, −66, −44, +9, +10, +15, +19, +25, +30, +30, +33, +108, +195 ms |

Dos cosas salen de aquí, y las dos son la misma conclusión por caminos distintos:

1. **El signo del orden se da la vuelta en los dos repartos** (5 de 16 con la conversión primero en `multi`, 6 de
   16 en `single`), así que el orden **no** lo fija el paralelismo del anfitrión: se invierte igual con un solo
   hilo de TCG.  Lo que cambia es **el tamaño del hueco**: ±40-45 ms en `multi`, −66…−138 y +108…+195 en `single`
   (las tareas tardan más, todo se estira).
2. **El orden predice la trampa**: los **11** arranques que leen el `0x0` (conversión por delante) son los
   **11** que toman la trampa primero, sin una sola excepción en las dos tandas, y de los 21 con el relleno por
   delante solo 2 la toman.  Las dos excepciones dicen lo mismo que la regla: `b13` de `multi` (relleno 33 ms
   antes, primera lectura `0x1000`, trampa después, así que el bucle de 66 ms vuelve a leer) y `p2/b1` de
   `single` (relleno 30 ms antes, primera lectura `0x1000` y el primer oops es de **otra** familia;
   `0x439c539c`, `r2=0xfffffffc`).  O sea que la carrera, medida con ticks y PC, sigue siendo la de §17.28 y no
   tiene nada de MTTCG.

**(c) Qué la dispara entonces, con lo medido.** No hay ningún evento del modelo que decida el orden: los dos
únicos escritores del bloque siguen siendo del invitado (`.bss` de la etapa 1, `memcpy` del `cp_backup`, relleno
de av-cam), ninguno es un dispositivo, y el reparto de hilos del anfitrión no cambia el resultado.  Lo que el
modelo aporta es **tiempo** —TCG es 8-12× más lento que el Cortex-A5 y con el anfitrión cargado la ventana se
abre—, y el único mecanismo que ordenaría las dos tareas de forma determinista sería un planificador por
instrucciones (`-icount`), que **esta máquina no puede correr** (§17.27(f): el invitado no pasa del cargador).
La campaña de la cámara, con sus propios tiempos, es la que puede decidir si el firmware pierde la misma carrera
(C-30); mientras no llegue, **0 oops en 16 no se alcanza sin inventar conducta del invitado** (escribir el bloque
desde la placa o retrasar la tarea del cliente).

**(d) El límite, con las cifras del punto anterior.** Medido en 4 tandas de 16 (64 arranques del perfil, dos QEMU
a la vez): **7 trampas de 16 con `thread=multi` y 7 de 16 con `thread=single`** sin palancas; **6 de 16 y 7 de 16**
con la palanca `199`.  El número de cierre que se puede sostener hoy es el de la configuración por omisión:
`{"total": 16, "vigilante": 7, "oops": 8, "oops_trampa": 7, "sin_pantalla": 2, "sin_foto": 4}`
(`multi`, sin palancas).  La cláusula del encargo —«si depende de la velocidad de TCG, documenta el límite y deja
el vigilante fiel»— se cumple así: **depende de la velocidad, no del paralelismo**, el vigilante no se toca (§17.27)
y el umbral queda escrito con las dos tablas.

**(e) Dónde queda la opción.** `thread=multi` **sigue siendo el defecto** del arnés (no se pasa `-accel`, la línea
de órdenes no cambia) porque con `single` la máquina deja de servir para lo que se mide: la foto se va a 6,8-10,1 s
(la cota es 4,0 s), 5 de 16 arranques no llegan a la pantalla de disparo en 60 s y dos corridas de
`tiempos_arranque` dan **7,2 s de foto** y **ninguna foto** (`runs/tcg-tiempos-single-20261208`), contra
**3,2 s y 3,2 s** con `multi` (`runs/tcg-tiempos-multi-20261208`).  La opción queda como **palanca documentada**
(`accel="single"` en `Sesion`/`arranques_perfil`/`tiempos_arranque`) para el día que haga falta ejecutar los vCPU
de uno en uno, no como defecto.

**(f) La máquina sigue sirviendo, y la aceptación sigue sin rojos.** Con el defecto (`multi`):
`completa.tiempos_arranque("perfil", …)` dos veces → pantalla **28,2 s y 46,3 s** (cota 60 s) y foto **3,2 s y
3,2 s** (cota 4,0 s), `DCIM/10140102/DSC03046.JPG` con sha256 nuevo.  La aceptación completa (`aceptar.py` sobre
`runs/esc184/escalera.nand` + el paquete 4.28, `--segundos 180`) cierra con **15 pasos PASS, 0 FAIL** y los
mismos dos bloqueos conocidos de §17.18 (`arranque_frio`, opt-in sin `A6000_FRIO`; `funcion_pp`, ISP sintético
D-08); `verifica` en verde (**36 comprobaciones, `todo_ok`**) y la foto `DCIM/10140102/DSC03046.JPG` en la
tarjeta de la cámara.  El veredicto sigue diciendo `NO LISTO` porque cuenta los bloqueos, y eso no se toca.
Evidencia: `runs/tcg-aceptacion-20261208/{aceptacion.json,offline.json,verifica.json,pantalla.png,klog.txt}`.

**(g) C-30, en su estado final.** La petición a la cámara no cambia de forma, pero sí de motivo: ya no es «¿el
cero viene de tu copia cálida?» (viene, §17.28) sino «¿pierdes tú también esta carrera?».  Lo que sabemos de su
lado, del `klog` de `analysis/camera-dumps/senser-shell-20261020-180946/shell.txt:27553-27555`: `cp_backup` en
**2,991383**, `entry_resume:43541078(1)` en **3,008867** (17,5 ms) y `liro resume complete` en **3,021852**
(**30,5 ms** de ventana, contra 111-167 ms del emulador), `Restarting tasks ... done.` en 3,033268 y **ningún
oops** en todo el volcado.  Y sigue sin haber `43a3aa5a` en ninguno de los volcados del repo: los oops de la
cámara que hay son `free_block+0x4c` y `memcpy+0xcc`.  Lo que falta de la cámara es, por tanto, (1) el `Code:` de
dos o más de sus oops y (2) **los tiempos del imager** —cuánto tarda el relleno del bloque y cuánto la primera
conversión tras una reanudación cálida—, que es la magnitud que decide la carrera.  El dato nuevo del emulador que
afina la petición: **el oops cae 0,32 s después de `liro resume complete`** (`runs/liro-wbi-16-20261208-1140/b1`:
`cp_backup` 4,599749, `entry_resume` 4,604151, `complete` 4,710967, `Restarting tasks` 4,719, oops 5,030813), o
sea **fuera** de la ventana de la reanudación: lo que hay que cronometrar es la **primera iteración de los dos
bucles de 15 Hz** después de que el invitado reanude las tareas, no el `memcpy`.

**Evidencia.** `runs/tcg-single-16-20261208/{perfil.json,avance.txt,p*/b*/klog.txt}` (los 16 con
`thread=single`), `runs/liro-wbi-16-limpio-20261208-1305/` (los 16 con `thread=multi`, §17.28),
`runs/tcg-single-199-20261208/{perfil.json,avance.txt,p*/b*/watch.txt}` (los 16 con `single` y la palanca `199`),
`runs/liro-wbi-16-20261208-1140/` (los 16 con `multi` y la palanca `199`, §17.28),
`runs/tcg-comparacion-20261208/comparacion.json` (las cuatro tablas por arranque y los contrastes orden/trampa),
`runs/tcg-tiempos-{multi,single}-20261208/tiempos.json`, `runs/tcg-aceptacion-20261208/aceptacion.json`;
`tests/emu/test_accel_tcg.py`; `scripts/emu/completa.py` (`accel_tcg`).

**Método, para el que repita.** Igual que en §17.28(g): las tandas van de dos en dos con reintento porque el
`oom-killer` del anfitrión (15 GB, canje lleno) mata un QEMU de vez en cuando y `arranques_perfil` se cae con
`ConnectionRefusedError`; en esta sesión cayeron así 4 tandas de 16 (una se reintentó dos veces).  Y el árbol de
QEMU **no** se toca: la palanca es de línea de órdenes, así que el árbol sigue igual que `orden.txt` (la pila
`01`…`199`) sin parche nuevo.

### 17.30 D-29 / EMU-FID-SEGUNDO-DISPARO: la pantalla negra de después de la foto es el autoapagado de la cámara (08-12-2026)

**La pregunta.** D-29 decía que tras cada foto la pantalla se quedaba negra ~2 min y que en ese rato no había
ni segundo disparo ni menú; la ficha quedó **ACOTADA** esperando a que volviera sola. Faltaban dos cosas: si la
cámara hace lo mismo y, si no, **a quién espera** el invitado en el negro.

**(a) La cámara, con fichero:línea.** Lo que se puede medir en los volcados que hay, sin cámara.  Los
`analysis/camera-dumps/` que se citan están en el **repo principal**
(`/home/nicolas/Documents/a6000/sony-a6000-electronic-shutter`), no en este worktree; `reports/elf-atlas.json`,
`docs/capture/` y `knowledge/` sí están aquí.

| Qué | Dato | Fuente |
|---|---|---|
| Tiempo que la foto se queda en pantalla | **2 s** por ajuste (opciones 2/5/10 s y Off) | `reports/elf-atlas.json:32411` (`cmnViewSettingNodeCustomAutoReviewTwo_Seconds`), `:32408-32410`, nodo por defecto `:34949` |
| Ciclo de un disparo RAW+JPEG | **1,446 s** a 1/1000 y **5,633 s** a 4 s (callback de RemoteShutter) | `docs/capture/e25-22-protocolo-transporte-fisico.md:35-38` |
| Ciclo medido en la serie de color | `lastMs=3362` (3,36 s) | `analysis/camera-dumps/20261206-serie-color/serie.log:1` |
| Admite la toma siguiente | **≤ 1 s**: dos fotos con el mismo `DateTimeOriginal` (`2014:01:01 00:04:44`), 6000×4000 a 1/250 | `analysis/camera-dumps/20261206-sd-usb/DCIM/DSC04305.JPG` y `DSC04306.JPG` (EXIF leído con PIL) |
| **Autoapagado por inactividad** | **59,7 s** en una 3.21 sana (`OFF_BY_APO1`) | `knowledge/PROGRESS.md:1515`; opción de 1 minuto en `reports/elf-atlas.json:34584` (`cmnViewSettingNodeSetupStartPowerSaveOne_Minutes`; las demás, `:34581-34594`) |

O sea: la cámara vuelve a la pantalla viva en ~2 s, admite el segundo disparo en 1-3 s y **a los ~60 s sin
teclas se apaga sola**. Su «pantalla negra» de ≥ 60 s no es un cuelgue: es el ahorro de energía.

**(b) El emulador, con la pila actual.** Tres corridas sobre copias de `runs/esc184/perfil-camara` con la SD de la
cámara (`completa.sd_crea`), pantalla capturada cada 5 s y el PC de las cuatro CPU por el monitor:

| Corrida | Pantalla de disparo | Foto | Negro | Qué dice el log de QEMU |
|---|---|---|---|---|
| `runs/d29-tras-foto-20261208` | 20,2 s (45 colores) | **3,6 s** (`DSC03046.JPG`) | **+61,2 s → +154,9 s**, 1 color / 973 B / brillo 0, y ahí se queda | el `klog` pasa de 114 a 220 líneas y acaba en `Suspending console(s)` |
| `runs/d29-apagado-20261208` (con `--despierta`) | 16,1 s | 3,6 s | **+61,0 s**, y a **+71,4 s** vuelve (45 colores) hasta +122 s | `sub-micro off data: factor 8, next 0x21 (off), warm` → `sub-micro power off (factor 8, warm)` → `warm off, sus_error 0: DDR kept (self-refresh)` → `power-on, HOT resume (DDR kept) -> 0x800523cc` + `LD3: Kernel Jump MODE#2` |
| `runs/d29-segundo-disparo-20261208` | 18,1 s | 3,2 s | **ninguno** (9 muestras) | un solo `power-on`; segundo disparo **2,0 s** |

En el negro el `klog` da la cadena de suspensión entera (`klog-t066.2.txt`): `PM: Syncing filesystems ... done`,
`Freezing user space processes ... (elapsed 0.02 seconds) done`, `Freezing remaining freezable tasks ... done`,
`Suspending console(s) (use no_console_suspend to debug)`. Y el `qemu.log` dice **quién** lo pidió: el invitado, con el
factor 8 (`OFF_BY_APO1`, el `k_upm_mss_apo_cb` de `upm.ko`, `reports/elf-atlas.json:28634`). El modelo solo
obedece; el apagado es el mismo que el de la palanca, con `warm` y la DDR en self-refresh.

**(c) A quién espera: a nadie.** La pila por el gdbstub en las dos muestras negras
(`runs/d29-apagado-20261208/pila-t061.0.txt` y `pila-t066.2.txt`) no enseña ninguna espera de dispositivo:

* **+61,0 s**: las cuatro CPU `[halted]` en **`0x40049e9c`**, la rutina de reposo del núcleo de la cámara (el
  mismo PC que dejó la cámara en `analysis/camera-dumps/20261107-swd-339-pantalla-negra/estado-cpu.txt`), con la
  pila en `0x4003ed58` / `0x40283a30`;
* **+66,2 s**: CPU0 en **`0xc00200dc`** —la ruta del sub-micro; es el `pc ~0xc00200d8` que el modelo imprime en
  `power-off line p0.10 low`— y CPU1-3 en `0x40283cf8` (`0x4027c254` → `0x4003ed30`), el `WFI` del núcleo ya
  congelado.

Ni un bucle sobre un registro MMIO, ni un IRQ que falte, ni el hilo del visor: el invitado **apagó la cámara** y
el modelo la apagó. Tampoco es «dibuja y nadie compone»: el panel pasa a uniforme (1 color) porque el `VPH` deja
de recibir el plano de luma, que es lo que hace la cámara al suspender.

**(d) El arreglo: en el arnés, no en el modelo.** El valor del modelo (**59-61 s**) es el de la cámara
(**59,7 s**), así que **no hay parche nuevo en `scripts/emu/maquina/`**: inventar aquí una latencia distinta sería
la divergencia. Lo que estaba mal era leer el negro como si fuera a curarse solo:

* quien necesite la cámara después de una foto la enciende como un usuario: `system_wakeup` del monitor (lo que
  ya hace `aceptar.py:despierta()`) o la palanca; medido, la vía cálida vuelve a la pantalla viva en **~5 s**
  (`power-on, HOT resume (DDR kept)`, +66,2 → +71,4 s);
* o dispara **antes** del minuto: el cierre de esta ficha lo hace a los 5 s.

`completa.prueba`, `listo` y `despierta` ya esperan por evento y no a ciegas; lo que cambia es que ahora está
medido **por qué** hay que despertar y cuánto tarda.

**(e) El cierre: el segundo disparo.** `runs/d29-cierre-20261208` y `runs/d29-segundo-disparo-20261208`: con la
primera foto en la tarjeta (`DSC03046.JPG`, 3,2-3,6 s), se pulsa el disparador **5 s después** y la segunda foto
(`DCIM/10140102/DSC03047.JPG`) está en **2,0 s**, con sha256 distinto del de la primera; la pantalla es la de
disparo (45 colores) en **todas** las muestras de la ventana y el `qemu.log` tiene **un solo** `power-on`. Es el
tiempo de la cámara (2 s de revisión + 1,4-3,4 s de ciclo) dentro del margen del sondeo. Lo vigila
`tests/emu/test_segundo_disparo.py` (opt-in con `A6K_SEGUNDO_DISPARO=1`): segundo disparo ≤ 10 s, sha distinto,
ninguna muestra negra, un solo `power-on`, y la fila D-29 cerrada con la palabra `autoapagado`.  El propio test,
medido en esta sesión con el anfitrión cargado, da **4,8 s** la primera foto y **2,8 s** la segunda
(`sha a3b04643…` ≠ `48eb2b43…`, `runs/d29-cierre-20261208/test-segundo-disparo.json`), 0 muestras negras y un solo
`power-on`.

**(f) Lo que queda abierto.** (1) El minuto del APO **es un ajuste de la cámara**, no una constante del modelo:
viene en la NAND del perfil (1 min); con otro perfil la ventana cambia y la medida hay que repetirla. (2) No está
medido si la cámara **atenúa o apaga el panel antes** de pedir el apagado; en el emulador el panel se apaga con la
suspensión. (3) El `hwtimer_on: counter(…) has caught up expire(…)` del `klog` (cada 0,1-1,5 s) sigue ahí y es otra
ficha: dice que el temporizador del anfitrión llega tarde al compararlo con el del invitado, y no tiene que ver con
este negro (aparece también con la pantalla viva). (4) Una de las seis corridas de esta medida cayó en
`[DMM] err: Memory shortage(code=fffffeff type=e0b00)` del invitado (`[CAMERA_MAIN_SYNC] Can't get sds face mem`) y
el segundo disparo no salió; coincidió con otro QEMU en el mismo anfitrión (`load` 3,8) y la pantalla se quedó en 16
colores / brillo 1,2. Es **otra ficha** —`EMU-FID-DMM-SHORTAGE`, con la evidencia en `runs/d29-dmm-20261208`— y
`tests/emu/test_segundo_disparo.py` repite **una** vez cuando la corrida sale marcada (`dmm: true`), anotando el
reintento.

**(g) Evidencia.** `runs/d29-tras-foto-20261208/` (JSON + 30 capturas), `runs/d29-apagado-20261208/`
(`segundo-disparo.json`, `vm/qemu.log`, `pila-t061.0.txt`, `pila-t066.2.txt`, `klog-t*.txt`, `ulog-t*.txt`),
`runs/d29-segundo-disparo-20261208/`, `runs/d29-cierre-20261208/`; `scripts/emu/mide_segundo_disparo.py`;
`tests/emu/test_segundo_disparo.py`; los datos de la cámara citados en (a).

**(h) Para repetirlo.** `python3 scripts/emu/mide_segundo_disparo.py runs/d29-<fecha> --ventana 150 --muestreo 5`
(mide el negro y toma pila por el gdbstub), `… --despierta` (prueba `system_wakeup`) y `… --segundo 5`
(el cierre); el test, `A6K_SEGUNDO_DISPARO=1 pytest tests/emu/test_segundo_disparo.py`. Los `.nand` y el `sd.img`
de cada corrida se borran al terminar; quedan el JSON y las capturas.
### 17.31 D-08 y D-09: quién llama al aplicador del ISP, el consumidor del `0x4066` y qué es `rcct_DistCorrectionV` (08-12-2026)

**La pregunta.** §17.26 dejó dos cabos: el aplicador del ISP (`0x4381D4AC`) «sin llamadores resueltos» y
el cargador del Picture Profile «sin disparador», y del lado del vídeo un `RC_ERR:0x07
rcct_DistCorrectionV` que salta **antes** del codificador.  Esta sección los sigue en bytes, uno por uno, y
dice dónde se acaba el dato del repositorio.

**(a) D-08, el aplicador del ISP sí tiene llamador, y no es un puntero.**  Barriendo **todas** las ramas
Thumb (`bl` y `b.w`, que Ghidra no cuenta como llamada) y **todas** las palabras de 32 bits de la imagen:
no hay **ningún** puntero a `0x4381D4AC` ni a `0x4381D4AD` —ni en vtables ni en `.data`—, y la única
referencia es un `b.w` en **`0x43AEB564`**, dentro del *thunk* de `SetDAEParam()`.  La cadena completa:

| Sitio | Instrucción | Va a | Quién es |
|---|---|---|---|
| `0x438CB464` | `ldr r3,[r6,#4]; cmp r3,#2` (`7368022b`) | — | guarda: sólo con `[param_2+4] == 2` |
| `0x438CB490` | `bl` | `0x4379F498` | etapa **CamCore** «CasNrBase» (`FUN_438CB270`) |
| `0x4379F560` | `bl` | `0x43AEB564` | etapa **DAE** (`FUN_4379F498`): registra CapMode, ExposureID, ContID, BDROSeq, BDRObase, FrameID |
| `0x43AEB564` | `b.w` | `0x4381D4AC` | *thunk* de `SetDAEParam()` |

Y una corrección a la ficha: `0x4381D4AC` **no escribe el ISP**.  REA lo decompila como
`FUN_4381D4AC(obj, size)` y lo que hace es **publicar un descriptor de tamaño** (múltiplos de `0x4000`) por
`FUN_43B6C9B2`, hacia los accesores `0x43B6C89E/8B8/8D6/8F8` y los registros CamCore
`0x43AD1928/1930/1938/1940`.  §17.26 lo identificó mal; lo que escribe las curvas es la cadena
`0x43B6747C` (tono `0xF3215300`), `0x43B675E0` (matriz `0xF321550C`) y `0x43B69312` (saturación
`0xF32156AC`).

**(b) D-08, el cargador del PP también tiene llamador, y lo abre un byte del objeto de ajustes.**  El
cargador `0x43817494` lo llama un `bl` en **`0x43819AB4`**, dentro de `FUN_43819A3C`, que es el **caso
`estado == 2`** del despachador `FUN_43794E0C`: un `tbb` con la tabla en **`0x43794E2A`** =
`03 07 0b 0b 0b 0b` (caso 0 → `0x43794E30` → `b.w 0x43819948`; caso 1 → **`0x43794E3C`** →
`b.w 0x43819A3C`; el resto → `0x43794E40/44` → `b.w 0x43819BFC`).  Al despachador lo llama `FUN_43A46EFA`
(`bl` en **`0x43A46F1A`**), **sólo en su caso 0 de `[obj+0x66c]` y sólo si `[obj+0x62B] != 0`**
(`FUN_43A46EEE` es una sola instrucción: `ldrb.w r0,[r0,#0x62b]`, bytes `90f82b06`).  La secuencia la
arranca `FUN_43A470F2` (`bl` en `0x43A46C06`) cuando `[obj+0x658] == 1`.  Y ese byte **no viene del Backup
ni del modo**: lo copian `0x43846FBC` (`ldrb r3,[r3,#0xb0]` de `[r5+0x2c]` y `strb r3,[r4,#0x62b]`, bytes
`93f8b03084f82b36`) y `0x43833EA8` (desde `[settings+0x2a3]`).

**(c) D-08, el mensaje `0x4066` que arma el cargador sí tiene consumidor.**  No había que buscarlo en un
hilo aparte: hay una **tabla de 220 gestores** en **`0x43FFF30C`**, de 12 B por entrada (`id` u32,
gestor u32 con el bit 0 a 1, banderas u32), con ids `0x4000`…`0x40FA`; la entrada del `0x4066` está en
**`0x43FFF744`** y apunta a **`0x43802A29`** (`0x43802A28`).  El despachador es **`0x438052D8`** (único
`bl` que lo llama: `0x437FEEB4`), y recorre la tabla así: `ldrh r5,[r3,r1]` en **`0x438052F4`** (compara
el id de 16 bits), `mla r4,r4,r2,r3` en `0x438052FC` (12 B por entrada), `ldr r3,[r4,#4]` /
`blx r3` en **`0x43805302`**, y `cmp r2,#0xdc` en **`0x43805312`** (220 entradas).  La base la carga el
propio código: `ldr r3,[pc,#0x30]` en `0x438052F0` toma el literal `0x007FA016` de `0x43805324` y
`add r3, pc` en `0x438052F2` da **`0x43FFF30C`** exacto (PC = instrucción + 4, sin alinear; por eso el
literal es impar).  El gestor `0x43802A28` **vuelca los 54 B del mensaje** (offsets `+8`…`+0x31`) en
`[0x43EDF684 + 0x138] = 0x43EDF7BC` (ancla `0x006DCC54` en `0x43802B70`).  O sea: **la ruta del PP existe
entera en bytes** —Backup → 54 propiedades → mensaje `0x4066` → tabla → gestor → bloque de ajustes— y lo
que la deja muerta en el emulador es **el byte `[obj+0x62B]`**, que llega a 0 en esa copia.

**(d) D-09, qué es `rcct_DistCorrectionV` y qué registro decide.**  No es el codificador: es la etapa de
**resize/corrección de distorsión** que el driver lanza por trama.  `rcct_DistCorrectionV` (`0x4394171C`)
→ `bl 0x43944AF0` (`ResizeVSeqCt`) → `bl 0x43B4FC02`, que **reserva una ranura** y devuelve NULL —y el
error es **7**— si `[slot+0x164] != 0` (`0x43B50BA2` = `ldr.w r0,[r0,#0x164]`, bytes `d0f86401`).  La
ranura la cierra el **ISR**: `bl` a `0x43946E10` desde `0x43941D9C/DF0/E44/E98/EEC/FB2` → **`0x43B50C38`**,
que pregunta al **método de sondeo de la petición** (`vtable[2]` de `slot[0x150]`, `ldr.w r4,[r0,#0x150]`
en `0x43B50C3E`, bytes `d0f85041`) y **sólo acepta el valor 1**; después hace `0x43B50B9C(slot,6)` y
`(slot,0)` en `0x43947088` y `0x439471C0`.  El motor RC tiene su ventana en `0xF3880000` (tabla de bases
en `0x43BD301C`, 11 palabras, seis de ellas `0xF3880000`) y estos accesores:

| Accesor | Qué lee o escribe | Bytes |
|---|---|---|
| `0x43B5036A` | `(0xF388001C >> 16) & 3` — **3 = terminado**; los monitores comparan con 3 en `0x439444C6` y `0x439458C6` | `4368d869c0f30140` |
| `0x43B50374` | **bit 24 de `0xF3882008`** | `83689868c0f30060` |
| `0x43B5037E` | bit 19 de `0xF3882004` | — |
| `0x43B502F8` | *kick*: `str r1,[r3,#0x44]` | `59645b6c` |

**(e) Lo que da el modelo, medido.**  Con `estricto=trampa` se ve al invitado leer `0xF388001C` desde
**`pc=0x43B5036C`** y al modelo devolver **`0x00000100`** (estado `[17:16] = 0`, «nunca terminado»); con
`-d unimp` se ve además el bucle completo: en 8 s de Movie, **70 escrituras de `0x01000000` a
`0xF3886008` y 500 lecturas**.  Es decir: el invitado enciende el bit 24 y sondea hasta que se borre, y el
modelo no lo borraba porque `0xF3880000` caía en la ventana registro-basura `io-f0`
(`xp /8xw 0xF3880000` → `0x00000202 0x00000202 0x00077F00 0x00077F00`).  La IRQ del RC **sí** llega
(GIC 40: 528, GIC 41: 140 en 26 s), y el grupo AIF `0xF3881000` arranca canales 0/1/3 (el 2 nunca) con
`status = 0x1`, `enable = 0x0000f0f0`.

**(f) El modelo intentado y el antes/después.**  Se escribió `experimental/201-rc-estado-motor.patch`
(ventana `cxd90014-rc` de 64 KiB en `0xF3880000`, prioridad −500; `[17:16]` de `+0x01C` = 3 —terminado—,
bit 24 de `+0x2008`/`+0x6008` que no se *latcha*, palancas `A6K_RC_ESTADO` y `A6K_RC_ARRANQUE`) y se
midió con la misma máquina y el mismo dial:

| Corrida | Configuración | Ventana | `RC_ERR:0x07` | `RCV overflow` | `[DMAC8]` | Pantalla |
|---|---|---|---|---|---|---|
| `runs/tf-antes-movie` | Movie, **sin** parche | 30 s | **100** (15 antes del dial; 2,8/s) | 101 | 100 | 73,4 s |
| `runs/tf-despues-movie` | Movie + parche `201`, estado 3 | 30 s | **83** | 83 | 83 | 54,6 s |
| `runs/tf-despues2-movie` | Movie + `201`, estado 3 y bit 24 limpio | 30 s | **84** | 84 | 84 | 26,2 s |
| `runs/tf-mmio` | Movie, `estricto=trampa` | 20 s | 26 | 26 | 26 | 36,3 s |
| `runs/tf-unimp` | Movie, `-d unimp` | 8 s | 34 | 35 | 35 | 65,2 s |
| `runs/tf-irq` | Movie, trazas GIC/AIF | 20 s | 78 | 79 | 78 | 83,0 s |

Los 83-84 frente a 100 están dentro del ruido de la propia medida (la pantalla varía 26-83 s entre
corridas con el mismo perfil), así que **el parche se queda fuera de la pila** (`orden.txt` no lo lista;
vive en `experimental/` con la cabecera que documenta el resultado negativo).  Conclusión: los registros de
estado del motor son **necesarios pero no el eslabón**; el eslabón es **qué devuelve el sondeo
`vtable[2]` de `slot[0x150]`** o qué espera el motor de la cámara para darlo por bueno, y eso no está en el
binario.

**(g) La SD, para no confundir «no graba» con «no escribe».**  Al entrar en Movie el invitado **sí** crea
el andamiaje AVCHD/M4ROOT —9 ficheros: `AVF_INFO/AVIN0001.{INT,BNP,INP}`, `AVF_INFO/PRV00001.BIN`,
`PRIVATE/SONY/SONYCARD.IND`, `PRIVATE/AVCHD/BDMV/{MOVIEOBJ,INDEX}.BDM`,
`PRIVATE/M4ROOT/{MEDIAPRO.XML,STATUS.BIN}`— y **ningún clip** (ni `.MTS` ni `.MP4`), igual con el parche y
sin él.

**(h) Veredicto.**  **D-08: ACOTADA** (antes ABIERTA).  La ruta existe y está entera en bytes con
direcciones; no falta ni puntero ni consumidor del mensaje: falta **qué escribe `[obj+0x62B]`** (que hoy
llega a 0) y **qué curvas deja cada PP**, que es lo que pide **C-28**.  **D-09: ACOTADA**, con el eslabón
exacto: `[slot+0x164] != 0` → `0x43B4FC02` devuelve NULL → error 7, y la ranura sólo la cierra el sondeo
de `0x43B50C38`; lo que falta lo pide **C-29** (valor del sondeo y de `0xF388001C` / `0xF3882008` /
`0xF3886008` / `0xF3882004` antes y después de REC, más la cola del `ulog` de la cámara en Movie).

**(i) Lo que se pide a la cámara, ya afinado.**  `docs/emu/PENDIENTES-CAMARA.md`: **C-28** pide ahora
`0x200` B desde la propiedad `0x1070300` y `0x100` B desde `0x1070400` con PP Off → PP1 → PP10 → Off (cuál
de esos bytes cambia y si es el que acaba en `[settings+0x2a3]`), más `0xF3215300`/`0xF3215500`/`0xF32156A0`
en cada paso; **C-29** pide 64 palabras de `0xF3880000` y `0x10` de `0xF3882000`/`0xF3886000` cada 100 ms,
3 s antes de REC y durante 10 s de REC, la cola del `ulog` en esos 13 s y `0xF3015300`/`0xF3015600`.

**(j) Evidencia y cómo repetirlo.**  Bytes: `analysis/rea-independent/input/av-cam.bin` (barrido propio de
`bl`/`b.w` y de palabras de 32 bits, `tests/emu/test_video_rc.py`, 10 estáticos + 1 opt-in) y la sesión REA
del 08-12 sobre el mismo binario (`FUN_4381D4AC`, `FUN_43794E0C`, `FUN_43A46EFA`, `FUN_43B50C38`,
`xrefs 0x43FFF30C` → `0x438052F4`).  Corridas: `runs/tf-{antes-movie,irq,mmio,unimp,despues-movie,despues2-movie}/medida.json`.
Para repetir: `tf_mide_rc.py SALIDA --dial movie|p --segundos 30 [--estricto] [-d unimp]` (**un** QEMU a la
vez; en esta sesión había además dos QEMU de otra tanda en el anfitrión, `runs/f2-f1-16/b10` y `b11`, y las
medidas se tomaron con ese ruido encima).  Los `*.nand` y el `sd.img` de cada corrida se borran al
terminar; quedan el `medida.json`, el `ulog.txt` y las capturas.


### 17.32 `-icount` no arranca por la reanudación con la MMU, y la palanca del reloj no mueve el oops (08-12-2026)

**`-icount`.** Con `shift=0`, `shift=3` y `auto` el invitado se para en el mismo sitio y el monitor
**sí** contesta (`info status` en 0,3-0,5 ms; el `screendump` en 4-56 ms, PNG negro de 973 B): la
nota de §17.27(f) («el monitor deja de responder») era una inferencia del PNG congelado. CPU0 queda
en modo ABT en el vector de *data abort* `0xffff0010` (`b 0xffff0280`) con `sp_abt=0`,
`DFSR_S=0x817` (*translation fault* de escritura, `DFAR_S=0`), `IFSR_S=0x2d` (*permission fault*,
sección) e `IFAR_S=0x80052484`, justo después de que el código de reanudación del núcleo
(`0x400523bc`) vuelva a encender la MMU en `0x40052460`; el manejador escribe en la dirección 0
(sp=0) y se re-entra para siempre. Las otras tres CPU se quedan en el reposo de la etapa 1
(`0x8004e738`), los 16 canales del bloque `cxd4115` leen 0 y no hay **ningún** `cxd4115_fire` nuevo
tras el salto `LD3`: **no hay dispositivo en el camino**, así que es un límite de `-icount` con esta
máquina y no se toca el modelo. Corridas `runs/icount-f1-{s0,s3,auto}` (211 s, 60 s, 60 s de
muestreo) y el control sin `-icount`, `runs/icount-fase1-ref`.

**La palanca `200`.** `A6K_RELOJ_DILATA=<factor>` (apagada por omisión, factor 1 = no se crea nada)
escala la base de tiempo del bloque `cxd4115` —reloj del núcleo, `udelay` y vigilante, con
`cmp`/IRQ/reinicio sin tocar— solo entre la línea `liro resume` del klog y 1 s después de
`liro resume complete`. La ventana la abre un **gancho de escritura** sobre el anillo del klog
(región de E/S solapada que reenvía a la RAM byte a byte, el patrón de la `199`) porque el latido de
2 ms se retrasa **607-1 737 ms** con dos QEMU y abriría la ventana después de la carrera (medido, 48
arranques). 16 arranques del perfil por factor con `hilos=2`: **defecto 8 oops / 7 trampas /
7 reinicios**; **factor 1: 6 / 6 / 4** (idéntico por construcción —cada boot deja `200
A6K_RELOJ_DILATA=1 es el factor 1: no se enciende ningún gancho`— y por conducta); **factor 0,5:
6 / 6 / 8** (y `sin pantalla` 8/16 por el tope de 60 s: el invitado va la mitad de rápido en su
propio tiempo); **factor 2: 9 / 7 / 13**. Con n=16 la horquilla del 95 % de una proporción del 50 %
es 4-12 de 16 → **ningún factor mueve la carrera y la hipótesis cae**: el 0 de 16 no se alcanza sin
inventar conducta y D-37 se queda como está (carrera del invitado, modelo sin tocar). La palanca
tampoco es gratis: los avisos `hwtimer_on: counter(…) has caught up expire(…)` pasan de mediana
11,5 (defecto) y 12,5 (factor 1) a 18,0 (0,5) y 55,5 (2), y las líneas de
`clocksource`/`timekeeping` de 16 y 10 a 24 y 40.

#### 17.32(c) T-B: cuánto se acercan los tiempos a la cámara, con la palanca puesta

Se midió **intercalado** —una vuelta = un arranque de cada brazo, 4 vueltas, un QEMU a la vez,
`runs/tb-inter/{medidas.jsonl,resumen_tb.json}`— porque la primera tanda secuencial ya delató el
confusor: **el mismo brazo** (factor 1, idéntico al defecto por construcción) dio mediana de tramo
**117 ms** a las 12:10 (`runs/tb--`, 6 arranques) y **224 ms** en `runs/tb-1` (6 arranques, 12:12-12:20)
con el otro subagente corriendo dos QEMU.

| brazo | tramo `cp_backup`→`liro resume complete` (ms del invitado) | mediana | oops | reinicios | pantalla (s) | foto (s) |
|---|---|---|---|---|---|---|
| sin palanca | 118,7 · 130,8 · 169,5 · 199,8 | **150,2** | 2/4 | 1 | 33,2 · 18,1 · — · 24,1 | — · 3,2 · — · 4,0 |
| factor 1 | 92,5 · 100,0 · 177,4 · 209,2 | **138,7** | 4/4 | 4 | 32,6 · 41,1 · 28,7 · — | — · 3,6 · 3,2 · — |
| factor 0,5 | 95,8 · 149,6 · 270,2 | **149,6** | 1/3 | 2 | — · — · 30,7 | — · — · 4,0 |
| factor 2 | 108,6 · 118,1 · 170,0 · 193,1 | **144,1** | 1/4 | 3 | 30,4 · 42,9 · 26,2 · 20,1 | 2,8 · 3,6 · — · 3,6 |

La cámara hace **30,469 ms** (`analysis/camera-dumps/senser-shell-20261020-180946/shell.txt:27553→27555`).

**1) La ventana del invitado no se acerca con ningún factor.** Las cuatro medianas caen entre **138,7 y
150,2 ms**, o sea **4,5-4,9×** los 30,469 ms, y el brazo que más se acerca es el **factor 1 (138,7 ms)**,
justo el que no hace nada. El rango dentro de un brazo (92,5-270,2 ms) es **más ancho que la diferencia
entre brazos** (138,7-150,2). Y la ventana no es tiempo transcurrido: dentro de un arranque las dos líneas
caen en el **mismo ms virtual** (§17.32(b), `runs/f2-humo-hook`), así que casi todo lo que se mide es el
**salto del reloj del invitado** al restaurar su base de tiempo, una cantidad en tiempo del invitado que
no depende de la pendiente — por eso con factor 0,5 no se reduce a la mitad (149,6 ms).

**2) `tiempos_arranque("perfil", …)` por factor** (cotas del test: pantalla ≤ 60 s, foto ≤ 4,0 s):

| factor | pantalla (s) | foto (s) | ¿dentro de cota? |
|---|---|---|---|
| sin palanca | 20,1 | **4,4** | pantalla sí; **foto NO** (4,4 > 4,0) |
| 1 | 18,1 | 3,2 | sí |
| 0,5 | **38,7** | 3,2 | sí |
| 2 | 18,2 | 4,0 | sí (justo en la cota) |

Con **factor 0,5** la pantalla de disparo pasa de 20,1 s a **38,7 s**, más cerca de los **45 s** de la
cámara (`runs/d33-final`), la foto se queda en el valor de referencia (**3,2 s**) y el brazo **no empeora
el oops** (1 de 3 en la intercalada y 6 de 16 en la de 16; el defecto, 2 de 4 y 8 de 16). Pero **no es una
ganancia de fidelidad**: lo que se acerca es el **reloj de pared**, porque el invitado va la mitad de
rápido en su propio tiempo; la ventana del invitado —el número que pide T-B— **no se mueve** (149,6 contra
150,2 ms) y el coste es un reloj del invitado más ruidoso (avisos `hwtimer_on` ×1,6 y líneas de
`timekeeping` ×1,5 con 0,5; ×5 y ×2,5 con factor 2).

**3) Veredicto: «el límite de TCG está demostrado» NO; no lo está**, por estas cifras:

* la palanca **no mueve el oops**: 20 arranques por brazo (16 con `hilos=2` + 4 intercalados) dan **10/20
  sin palanca, 10/20 con factor 1, 7/19 con 0,5 y 10/20 con 2**, todos dentro de la horquilla 7-13 de 20
  de una proporción del 50 %;
* la palanca **no acerca la ventana del invitado** a los 30,469 ms de la cámara (4,5-4,9× en todos los
  brazos) y el que más se acerca es el que no hace nada;
* lo que **sí** mueve la ventana es la **carga del anfitrión**: el mismo brazo da mediana 117 ms en una
  ventana y 224 ms media hora después, y el tramo de cada arranque sigue al tiempo de pared del arranque
  (18,1 s de pantalla → 118,7 ms; 33,2 s → 169,5 ms);
* y como la ventana es casi toda **salto del reloj del invitado** (las dos líneas en el mismo ms virtual),
  ni siquiera es «tiempo que TCG no llega a ejecutar».

Demostrarlo exigiría lo que este equipo no da hoy: el anfitrión **descargado** —los dos subagentes
comparten máquina y el otro corrió dos QEMU durante toda la medida—, más repeticiones y una sonda que
separe el salto de reloj del tiempo ejecutado; `-icount` sería la buena y no arranca (§17.32(a)).

**Decisión sobre la palanca `200`.** Se queda en `orden.txt`, **apagada por omisión**: (a) su test
demuestra que sin variable no se crea **nada** —ni región de E/S, ni temporizador, ni una multiplicación,
`tests/emu/test_palanca_reloj_dilata.py`—, así que no cuesta tiempo (lo único de más es un `getenv` en
`a6k_init`), y (b) es el único instrumento que mueve la proporción reloj del invitado / reloj virtual y el
que ha dejado medido el confusor de la carga. Su coste **encendida** está en la tabla de arriba.

Detalle, disassembly del camino de reanudación, tabla por arranque y guardia
(`tests/emu/test_palanca_reloj_dilata.py`, 11 verdes) en
[`docs/emu/informe-reloj-reanudacion-20261208.md`](../emu/informe-reloj-reanudacion-20261208.md).
### 17.33 D-34 / EMU-FID-TEMP-IMAGER-VALOR: la lectura del canal estaba en el array de 12 `u16` de av-cam (08-12-2026)

**(a) Lo que había.** El parche `190` dejaba el ADC de la unidad 1 canal 11 (u16 de PA `0xF2407040`) en
**655** (`0x028F`), que es el código del termistor **de caja** de `upm.data+0x390`: servía para que
`GetImagerTemperature` (`0x435434A8`) no dividiera por cero, pero no era la lectura del sensor. La ficha
quedó «causa cerrada, valor provisional» y pendiente del número.

**(b) Dónde estaba.** No hace falta hardware ni un volcado del periférico: el propio av-cam **copia** los
12 canales de cada unidad del ADC a un array de `u16` en su `.data`. El barrido es `0x4398E470` (unidad 1,
`movs r0,#1`; `bl 0x43b5e098` por canal con `r1 = 0..11`, `strh r0,[r5],#2`) y `0x4398E4A0` (unidad 0); el
puntero sale del literal pool: `ldr r5,[0x4398E49C] = 0x005F6706`, `add r5,pc` en `0x4398E476` →
`0x43F84B80`, y `adds r5,#0x18` → **VA `0x43F84B98`** para la unidad 1 (`0x43F84B80` para la 0). Con el
mapa medido VA `0x43xxxxxx` = PA `0x83xxxxxx`, eso cae dentro de los volcados de RAM de 1 GiB:

| volcado | PA `0x83F84B98`+0x16 (u1 ch11) | NTC de `0x435434A8` | global PA `0x8401D34A` |
|---|---|---|---|
| `20261206-serie-color/datos/ram_0x80000000.bin` (pantalla de disparo) | **656** | **29.6536 °C** | **2965** (`0x0B95`) |
| `ram-servicio-20261020/ram_0x80000000.bin` (modo servicio) | **663** | **28.8454 °C** | **2885** (`0x0B45`) |

El segundo par no es una suposición sobre qué es el canal: la función que calcula la temperatura del imager
(`0x437B8774`, la que registra `Error : GetImagerTemperature` en `0x437B8D38`) escala el `float` de
`0x435434A8` por 100 y lo guarda con `strh r3,[r2]` en **`0x437B87BE`**, con
`r2 = 0x437B87A6 + 0x00864BA4` = **VA `0x4401D34A` = PA `0x8401D34A`**. En `av-cam.bin` ese global y sus
vecinos arrancan en `0xD08A` (−30000), el mismo literal con el que compara `0x437B87C2`, así que el valor del
volcado lo escribió **esa** función. Los dos pares (cuenta, centésimas) cuadran a <0.01 °C, y el canal 11 de
la **unidad 0** vale 399 en los dos volcados (no es el del imager). Comprobado en bytes que el mapa VA→PA es
el correcto: los primeros 16 B de `av-cam.bin` están en PA `0x83541000` en los dos volcados y la cadena
`[CAMERA_MAIN_IM]…` en PA `0x83CA6EFF`.

**(c) Lo que se cambió en el modelo.** Parche **`201-adc-imager-medido.patch`** (último de `orden.txt`):
`cxd90014_adc_set_idle(s->adc[1], 11, A6K_ADC_IMAGER_MEDIDO)` con
`#define A6K_ADC_IMAGER_MEDIDO 656` (el del volcado de la pantalla de disparo) y la procedencia en el
comentario; sigue siendo intercambiable **sin recompilar** con `-M sony-a6000,adc-idle=1.11=V` (parche
`196`), que se aplica después. Los 655/669 de `upm.data+0x390` se quedan donde estaban: son la **caja**
(trama del sub-micro, parche `186`).

**(d) La corrida.** Pila hasta `201` (`sha256` del binario `753f0fc6…`), perfil «cámara en uso» rehecho en
esta sesión (`runs/d33-td`: asistente completo, `reloj.bin` y `micro.bin`), SD de la cámara:

* **sin palancas** (`runs/d34-d05-default`): pantalla de disparo a los 65,9 s, **0 `GetImagerTemperature` en
  60 s**, 0 líneas `[BL]`, `sub-micro: caja 0x28f, bateria 0x67` y `off_datos factor=0x00`; el único apagado
  es `OFF_BY_APO1` a los ~96 s (autoapagado por inactividad, como la cámara). La foto no llegó a la tarjeta
  en esa corrida (`foto: null`) porque el APO estaba en pantalla; el disparo se midió en el arranque 2 del
  perfil.
* **control positivo** con el canal a fondo de escala (`runs/d34-control-1023`,
  `-M adc-idle=1.11=1023`): **23 `GetImagerTemperature` en 60 s** (una por segundo mientras av-cam corre; el
  reinicio del vigilante a los 68 s corta la cuenta). O sea el contador funciona y el 0 de arriba es del
  dato, no del silencio.

**(e) Estado.** **D-34 CERRADA** y **`EMU-FID-TEMP-IMAGER-VALOR` CERRADO**. `tests/emu/test_temperatura_imager.py`
(7 casos, uno por volcado) **vuelve a leer el canal del `.bin`** y compara con la constante del parche y con
la NTC; si los volcados no están, se salta. **A la cámara no se le pide nada**: `C-23` queda resuelta y solo
sobrevive como comprobación opcional en hardware (656 ± 2 a ~29.7 °C de ambiente).


### 17.34 D-05: el estado térmico sale del modelo, y el aviso solo con calor de verdad (08-12-2026)

**(a) La pregunta.** Si el estado puede salir del modelo en vez de la palanca `196`. Sí: los códigos de
`upm.data` ya estaban medidos y el defecto del modelo **es** ese dato (parche `186`: caja `0x028F` = 655,
batería `0x67` = 103, los campos vivos del volcado del 06-12). La palanca `196` (`thermal-codes`,
`adc-idle`) queda como **sonda** para forzar un valor, no como la fuente.

**(b) Lo medido hoy, con la pila hasta `201` y sin variables de entorno ni palancas**
(`runs/d34-d05-default`):

* `qemu.log`: `sony-a6000: sub-micro: caja 0x28f, bateria 0x67 (upm.data de la camara, 06-12)` → el defecto
  es el de la cámara, no un número del arnés.
* traza de estrictez (`-M trazas=…`): `t=16 ev=off_datos factor=0x00 next=0x1f off cold`; **ningún**
  `factor=0x13` en todo el arranque.
* 60 s de pantalla de disparo: **0** líneas de aviso térmico; el único `setCautionOffFactor` es
  `OFF_BY_APO1` (idle), que la cámara también hace (D-29).

**(c) El lado caliente sigue siendo el de la cámara.** Con `-M thermal-codes=300` el invitado encola el
factor **19 (`0x13`)**, después `0x1d` y se apaga a 21 s, línea a línea como `bt.txt:229`/`:334` de la
cámara (§17.22, `runs/d05-bt-300`). El lado del sensor, que era el que faltaba, ya tiene su lectura medida
(D-34: 656/663 en el canal 1.11).

**(d) Estado.** **D-05 CERRADA** y la fila `EMU-FID-TERMICA-PALANCAS` cerrada. Lo que no se hizo y por qué:
leer `upm.data+0x124` en vivo — la sonda del parche `142` no encuentra el `.data` y **retrasa el arranque**
(§17.22), y para decidir la ficha basta el factor y el apagado, que sí se ven.

### 17.35 D-07: el error real del objetivo es transitorio, y la cadena del invitado no se dispara (08-12-2026)

**(a) Lo que hay en los datos de la cámara.** Un error de **comunicación**, no un estado 241/253/255:
`[MOUNT_ERROR]: [BL]CAM_INFO2_RCV_WAIT_TIMEOUT_ERR[Timer=6(ms)][ErrCnt=1]`, **una sola vez por sesión** y con
6-8 ms, en cinco volcados (`20261107-swd-339-pantalla-negra/kernel-log-ram-0x83400000.txt:11`,
`20261109-swd-360/klog.txt:7156`, `20261110-swd-369/klog.txt:41`, `20261117-traza-T2T6/objetivo/log.txt:239` y
su `log_nuevas.txt`). La línea que daría el byte de estado (`[MOUNT_ERROR]: [BL]LensErr %02X%02X`) **no
aparece en ningún volcado**, ni un `OFF_BY_LENS_ERR`/`OFF_BY_MECH_ERR`: el 241/253/255 de la cámara sigue sin
dato.

**(b) Por qué la palanca no hacía nada (medido).** El objetivo es una propiedad con `none` por omisión
(`cxd90014_lens.c`, `lens-attached`): **sin `-M lens=ekit` no hay ni una trama**. Con
`-M lens=ekit,lens-silent=on` (`runs/d07-lens-ekit`, 45 s de pantalla de disparo) el cuerpo manda **4
tramas**, todas del **bloque `0x01`** y 41 B (`f029…`), y **ninguna** contestada
(`lens silent: trama de 41 B, bloque 0x01 sin respuesta`). El invitado llega a la pantalla en **57,3 s** y
**no** aparece ni una línea `[BL]` ni `OFF_BY_LENS_ERR`/`OFF_BY_MECH_ERR` (lo único que apaga es `OFF_BY_APO1`
a los 95 s). En este perfil el cuerpo **no manda el bloque 7** (`f00a0002000700130055`, el de
`lens-firmware-error`), así que esa palanca tampoco tiene nada que cambiar. Con `lens-silent` y sin objetivo
(`runs/d07-lens-silent`) el resultado es el mismo: 0 tramas y 0 errores.

**(c) Estado.** **D-07 sigue ACOTADA** y `EMU-FID-LENTE-PALANCAS` con ella: la cadena
`OFF_BY_LENS_ERR`/`OFF_BY_MECH_ERR` está **NO_VERIFICADO** y ahora se sabe por qué (no hay objetivo en el
modelo salvo que se pida, el cuerpo no convierte un objetivo mudo en error en esa ventana, y no pide el bloque
7). **Lo que se pide a la cámara (`C-09`)**: el byte de estado (`LensState`/`CommState`, la línea
`[BL]LensErr %02X%02X`) y el `lensInfo[38]` de un objetivo en error, más la trama del bloque 7 de un arranque
normal.

### 17.36 D-11: el cuelgue no está en A1 ni en C2 — está en la NAND que produce la inyección (08-12-2026)

**(a) Los bytes del parche, uno a uno.** Sobre el binario que produce `scripts/gui/og_avcam_patch.py`
(`av-cam-og.bin`, `ok … cuevas 0x43fb8580/0x43fb8640 id 0x107021b`):

* **A1** — `0x4354AB06` pasa de `df e8 03 f0` (`tbb [pc,r3]`, 4 B) a un `b.w` de 4 B a `0x43FB8580`. La cueva
  reproduce la tabla del `tbb` (`21 29 1b 30 39 42` → cuerpos `0x4354AB4C/5C/40/6A/7C/8E`) con `bx ip` y el
  bit Thumb puesto, y sale con `bx` sin tocar LR: el prólogo de la función (`push.w {r4-r8,sb,sl,fp,lr}` en
  `0x4354A678`) lo tiene guardado.
* **C2** — `0x437937C2` pasa de `95 f8 b3 30` (`ldrb.w r3,[r5,#0xb3]`, 4 B) a un `bl` de 4 B a `0x43FB8640`.
  La cueva guarda `{r0,r1,r2,lr}`, lee el byte del Backup (`0x107021b`) y **termina con el mismo
  `ldrb.w r3,[r5,#0xb3]`**, `pop.w {r0,r1,r2,lr}` y `bx lr`: vuelve a `0x437937C6` con `r3` cargado y
  `r5`/`r7` intactos, exactamente el estado que esperaba la instrucción original.
* Las dos cuevas caen en una zona que en `av-cam.bin` está **a cero** (`0x43FB8580`-`0x43FB867F`), así que no
  pisan datos de la cámara.

**(b) El cuelgue ocurre antes de que av-cam exista.** En `runs/d11-og` y `runs/d11-sin-og` el `qemu.log` se
queda en `stage 1 (loader)` y **no** llega a `cxd90014-sysctl: reset request 0x11` ni a
`LD3: Load Image WBI1 MODE#11 … 999 sections`, que sí salen en `runs/d11-base` (la misma copia del perfil sin
inyectar, pantalla a los 20,4 s). El síntoma es **idéntico con el paquete de control que no lleva `og`**, así
que no puede ser de los bytes del parche.

**(c) Lo que se arregló.** El defecto real de la vía era callar lo que no escribe: el paquete trae
`0701_part_image_sum/part_image.sum` (378 B) y los `.sum` de cada partición —lo que el actualizador valida
antes de saltar a la partición 5— y `instala_paquete_nand.instala()` los dejaba fuera sin decirlo.
Ahora `miembros_no_escritos()` los clasifica, `instala()` los apunta en `SIN_ESCRIBIR` y avisa por `stderr`,
con prueba en `tests/emu/test_inject.py` (5 casos). No convierte la NAND en arrancable, pero impide volver a
creer que la inyección es una instalación.

**(d) Estado.** **D-11 / OG-BOOT sigue ACOTADA**, con el cuelgue atribuido a la **vía de inyección** y los
bytes de A1 y C2 descartados. Cierre: instalar el paquete por la **escalera** (`completa.py escalera`) y
comparar `og` contra `sin-og` con pantalla, klog y ulog. Sin REA en esta sesión: el demonio se quedó colgado
en la primera descompilación (`procedure_info`/`procedure_pseudo_code` sin respuesta tras 20 min) y se cerró
por PID; el desensamblado se hizo con capstone sobre los mismos bytes, que es la vía que la ficha permite
cuando REA no siembra.

### 17.37 D-06 segunda parte: los MMIO sin modelar, clasificados uno a uno (08-12-2026)

**(a) El instrumento que faltaba.** El `195` dejó la prueba de sensibilidad `A6K_REGFILE_VENENO`: con
la variable puesta, un registro **no modelado** que el invitado lee sin haberlo escrito devuelve
`0xFFFFFFFF` en vez de 0. Servía para saber que el conjunto **no** es inocuo, no para saber cuál manda,
y además colgaba de `vigila`: cada tanda obligaba a arrancar con la trampa de MMIO armada, y su tabla es
una búsqueda **lineal sobre 4 096 parejas por acceso** — el arranque pasaba de **18 s a 151 s**, así que
una tanda de bloques no cabía en una sesión. El parche **`202-veneno-por-bloque`** (sólo instrumento)
hace dos cosas: admite **rangos** (`A6K_REGFILE_VENENO=0xf3021000-0xf3021354[, …][=VALOR]`, con
`0xffffffff` por omisión) y lo **desacopla** de `estricto`. Sin la variable no cambia nada de lo que ve
el invitado; con ella, una tanda de diez arranques cabe en diez minutos.

**(b) Las tres ventanas.** La corrida es `runs/d06-traza-2` —copia del perfil «cámara en uso»
(`completa.copia_perfil`), tarjeta de la cámara, `-M sony-a6000,…,estricto=trampa,trazas=…`, `-d unimp`
y `A6K_DEBUG_CONSOLE=1`—, la misma que publicó §17.21; el inventario en crudo, con el lector de cada
dirección, lo deja ahora `scripts/emu/mmio_inventario.py` en `analysis/emu-mmio-d06/inventario.json`.
Las ventanas se cortan por el **desplazamiento** del fichero de traza en cada frontera, no por tiempo:
en esa corrida la ventana `ui` acaba **en el mismo byte** que el arranque (no hubo ni una pareja
`(pa,pc)` nueva en el menú), así que el desglose por ventana sale del `-d unimp` y los lectores del
total.  El menú se ha vuelto a medir en esta sesión con la secuencia «M, bajar×2, derecha, bajar, M»
sobre la pantalla de disparo (`runs/tc-53-control-corto-unimp`): el invitado sigue moviéndose por el
mismo conjunto de registros.

| ventana | accesos sin modelar | direcciones distintas | parejas (pa,pc) |
|---|---|---|---|
| arranque hasta la pantalla de disparo | **807 324** | 21 336 | 7 350 |
| menú (abrir, moverse, cerrar) | **423 972** | 1 461 | — |
| un disparo | **75 201** | 3 812 | — |

**(c) El recuento por clase** (23 677 direcciones distintas en total).  La clase (a) son las que ya
tienen dispositivo: **12** direcciones caen en `cxd90014-sif` (`qemu/hw/misc/cxd90014_sif.c`, `info mtree`)
y **ninguna** de ellas se lee como 0; el resto de registros que un dispositivo atiende no aparece en el
inventario, porque no hay accesos sin decodificar que anotar.  Las otras dos clases se deciden con el
veneno, y ahí está el resultado incómodo: **no hay ninguna dirección que por sí sola cambie la conducta**.

| clase | direcciones | prueba |
|---|---|---|
| (a) modelada | 12 (`cxd90014-sif`) + todo lo que un dispositivo atiende y por eso no sale en el inventario | `qemu/hw/misc/cxd90014_sif.c`; `info mtree` de la corrida |
| (b) lee 0 y da igual | **358** que se leen como 0 sin escribirse nunca + **161** que se leen como 0 tras escribir 0 + **344** que se leen como 0 antes de la primera escritura | 10 tandas con el veneno por bloques; **todas** arrancan en 16,2-22,2 s y **hacen foto en 3,0-4,0 s**, con klog 110-117 y ulog 361-364 |
| (c) lee 0 y cambia la conducta | **0** direcciones sueltas | las 10 tandas disparan; ninguna se queda esperando |
| sólo escritura (no hay valor que decidir) | 22 716 | 0 lecturas en las tres ventanas |
| eco (lee lo que escribió) | 161 de 0 y 442 con valor | el registro-basura devuelve lo último escrito: `0xF3003C28` 13 000 + 13 000 |

El detalle por bloque, con la corrida de cada uno, está en `analysis/emu-mmio-d06/clase-c.json`. Los
cinco bloques que reparten las 358 (214 + 40 + 40 + 28 + 36), el bloque de las 161 y los cuatro grupos
de las 344 se envenenaron por separado, y **los diez** llegan a la pantalla y disparan:

| corrida | veneno | pantalla | foto | klog | ulog |
|---|---|---|---|---|---|
| `runs/tc-20-control` (control) | — | 20,3 s | 3,5 s | 110 | 361 |
| `runs/tc-21-A-f3021` | `0xF3021000-0xF3021354` (214) | 18,2 s | 3,5 s | 111 | 364 |
| `runs/tc-22-B-f30157-2` | `0xF3015700-0xF301579C` (40) | 18,2 s | 3,5 s | 117 | 361 |
| `runs/tc-23-C-f31157` | `0xF3115700-0xF311579C` (40) | 22,2 s | 3,5 s | 114 | 363 |
| `runs/tc-24-D-f3003` | `0xF3003300`, `0xF3003538-58`, `0xF3003E04-48` (28) | 22,2 s | 4,0 s | 112 | 362 |
| `runs/tc-25-E-resto` | los 36 sueltos | 20,4 s | 3,5 s | 113 | 362 |
| `runs/tc-31-veneno-161` | las 161 «0 tras escribir» | 16,2 s | 3,0 s | 116 | 363 |
| `runs/tc-40-g1-f280x` | 97 de `0xF2800/2/4/5/6xxx` | 16,2 s | 3,0 s | 111 | 364 |
| `runs/tc-41-g2-f30f31` | 136 de `0xF30A/0xF3014/0xF3015/0xF31xx` | 16,2 s | 3,0 s | 110 | 363 |
| `runs/tc-42-g3-f3c0fc0` | 48 de `0xF3C0x` y `0xFC0x` | 18,2 s | 3,5 s | 110 | 362 |
| `runs/tc-43-g4-resto` | 63 sueltos | 16,2 s | 3,5 s | 110 | 363 |
| **`runs/tc-30-veneno-todos`** | **las 733 a la vez** | **18,2 s** | **ninguna en 120 s** | 108 | 354 |

**(d) La conjunción, que es lo que queda abierto.** Con **todo** envenenado la cámara arranca igual
—18,2 s, klog 108, ulog 354, **cero oops y cero reinicios del vigilante**— y **no dispara**; es la
tercera vez que se mide (`runs/d06-veneno`, `runs/d06-veneno2` y `runs/tc-30-veneno-todos`), y ahora con
una corrida limpia por el criterio de (e).  Las direcciones que de verdad llegan a devolver
`0xFFFFFFFF` son **733** (nunca escritas, o escritas a 0 en el momento de la lectura: 151 894 lecturas
envenenadas, contadas reproduciendo el `-d unimp` de la corrida del inventario), y **están todas** dentro
de las 10 tandas de la tabla: cada una se envenenó al menos una vez y **ninguna** de esas corridas perdió
la foto.  O sea que el valor no es inocuo **en conjunto** y no se ha podido atribuir a una dirección ni a
un bloque: es una conjunción.

Lo que sí se ve es **por dónde** cambia el camino. Comparando `-d unimp` de un control y del veneno total
(`runs/tc-53-control-corto-unimp` y `runs/tc-54-veneno-todos-corto-unimp`, arranque + menú; las dos con
el oops conocido de `liro` porque el anfitrión estaba cargado, así que los recuentos se leen como
«cuántas veces más», no como cifras absolutas), el veneno **lee 61 direcciones que el control no lee** y
multiplica los sondeos de los bloques de `campig`/ISP:

| dirección | lecturas control → veneno | qué es |
|---|---|---|
| `0xF3003C28` | 1 120 → **20 300** | `campig`, registro de estado más sondeado del arranque |
| `0xF3003300` | 292 → **3 972** | bit 0 del `campig` (getter `0x43AD06E4`, §17.21) |
| `0xF3015600/04` | 51 → **974** | las dos palabras del lazo de 3 s (`0x43B672AA/BA`) |
| `0xF3448034` | 35 → **2 002** | bloque `0xF3448`, el mismo patrón de sondeo |
| `0xF3122300/04/0C` | 112 → **2 384** | segunda unidad `campig` |
| `0xF3015B88` | 0 → **200** (y 0 escrituras) | **sólo** se lee con el veneno: el invitado entra en una rama de error que con ceros no toma |

El invitado, con `0xFFFFFFFF`, se queda esperando en los lazos de estado del `campig` y acaba tomando
ramas de error que con 0 no toma.  Modelar eso exige el valor de la cámara: con un número inventado la
conducta cambia, y el 0 es lo único que se ha medido como bueno.  La petición concreta —direcciones,
anchura, momento y para qué las lee el invitado— está en **C-32** de `docs/emu/PENDIENTES-CAMARA.md`, y
el bloque de 0x100 B que copia la tabla sigue siendo **C-27**.

**(e) Lo que hay que saber para repetir esto: con otro QEMU al lado la medida no vale.** Este invitado
falla la ruta del disparo **sin ninguna palanca** cuando el anfitrión va cargado: en las ocho corridas
contaminadas de `runs/tc-contaminadas/` la pantalla de disparo tarda **28-41 s** (18-22 s en limpio),
aparece el oops conocido de `liro` (`0x43A3AA5A`), salta el vigilante (1-3 veces) y **no hay foto** —
con y sin veneno, o sea que ese «no dispara» no prueba nada.  Criterio que se usó aquí: la corrida vale
si la pantalla llega en **≤ 25 s** y el vigilante **no** reinicia; por eso cada bloque tiene su corrida
aceptada y las contaminadas se guardan aparte.  El veneno no depende de la carga; lo que depende es la
ruta del disparo.

**(f) Lo que no se modela y por qué.** Nada: no hay ni un dato medido de esos 733 registros en el repo
(las regiones volcadas por service mode son `0xF1000000`, `0xF2000xxx`, `0xF0200xxx` y el ARM7; los
bloques que el invitado lee como 0 están en `0xF0/F3/FA`, que el `/proc/iomem` de la cámara no declara).
Se queda documentado y pedido (C-32), con el instrumento listo para el día que llegue el volcado: basta
`A6K_REGFILE_VENENO=<rango>=<valor>` para probar el valor medido antes de escribirlo en el modelo.

**Límites.** (0) El inventario por ventanas de esta sesión **no se pudo rehacer**: con otro agente
corriendo tres o cuatro QEMU a la vez la máquina se queda sin memoria y el núcleo mata el QEMU
(`runs/tc-52-inventario/vm/qemu.log`: `completa: QEMU terminó con código -9`, dos intentos, y con
`estricto` el arranque no llega a la pantalla ni en 900 s).  Por eso el JSON sale de la corrida de
§17.21, que se midió en las mismas condiciones y con el mismo instrumento. (1) No se ha hecho la bisección por parejas que cerraría la conjunción: con 733 direcciones
son ~268 000 parejas, y el camino barato —envenenar bloques— ya está agotado (10 tandas, todas disparan).
(2) La ventana del menú se midió con la secuencia «M, bajar×2, derecha, bajar, M» sobre la pantalla de
disparo; otra navegación da otro inventario de esa ventana.  (3) La traza anota una pareja `(pa,pc)` por registro-basura y su tabla es de 4 096: la corrida del
inventario la llenó (**8 192** parejas entre las dos instancias), así que **27** de las 358 se quedan
sin lector anotado y el resto está topado; subir la tabla es un cambio de instrumento de una línea.
(4) Los lectores son los que aparecen en la
traza (`pc`), sin nombre de función salvo los que ya estaban nombrados en §17.21; nombrar los 214 getters
del bloque `0xF3021000` exige una sesión REA más.

### 17.38 T-G, el cierre: 13 de 16 arranques llegan a la pantalla, 8 reinician y 6 toman la trampa; la aceptación sigue sin rojos y la primera de las tres corridas de tiempos se cae (08-12-2026)

**(a) La medida del cierre.** `completa.arranques_perfil(16, runs/cierre-20261208, hilos=2)` con la pila
actual (termina en `202`) y la **SD de la cámara**, sobre copias de la maestra
`runs/esc184/perfil-camara`: dos QEMU a la vez, la pantalla de disparo confirmada por captura no negra y
no diálogo (≤ 60 s), hasta tres disparos de 20 s y los `watchdog expired` del `qemu.log`. No se tocó
ninguna espera. Los 16 arranques, uno a uno (`runs/cierre-20261208/perfil.json`):

| arranque | pantalla (s) | foto (s) | oops (`oops_pc`) | reinicios |
|---|---|---|---|---|
| `b0` | 50,1 | 4,4 | `0x439c539c` (NULL, 17) | 1 |
| `b1` | 46,3 | 3,6 (3.er intento) | `0x43a3aa5a` | 2 |
| `b2` | 26,2 | 4,0 | — | 0 |
| `b3` | 28,8 | 4,0 | — | 0 |
| `b4` | 30,6 | 3,6 | — | 0 |
| `b5` | 38,2 | 4,0 | `0x43a3aa5a` | 1 |
| `b6` | 26,2 | 4,0 | — | 0 |
| `b7` | 38,5 | 4,0 | `0x43a3aa5a` | 1 |
| `b8` | 26,2 | 3,2 (3.er intento) | — | 1 |
| `b9` | — | 4,0 (2.º intento) | `0x43a3aa5a` ×3 | 3 |
| `b10` | 24,6 | — | — | 0 |
| `b11` | — | 4,4 (2.º intento) | `0x43a3aa5a` ×2 | 2 |
| `b12` | 35,1 | 4,0 | — | 0 |
| `b13` | 28,4 | — | — | 0 |
| `b14` | — | — | `0x43a3aa5a` + `0x439c539c` | 2 |
| `b15` | 28,2 | 4,0 | — | 0 |
| **total** | **13 de 16** (mediana 28,8; 24,6-50,1) | **13 de 16** (mediana 4,0; 3,2-4,4) | **7 de 16**, **6 con la trampa** (9 avisos) | **8 de 16** (13 avisos) |

Los tres arranques sin pantalla (`b9`, `b11`, `b14`) son los que acumulan reinicios (3, 2 y 2): el
vigilante reinicia en mitad del arranque y la pantalla no llega a confirmarse en 60 s. **D-37 sigue
abierta** con la misma causa medida (la carrera del invitado entre el lector de LIRO y el relleno de
av-cam, §17.28/§17.29): los números de hoy —**8 de 16 con reinicio y 6 de 16 con la trampa
`0x43a3aa5a`**— son los mismos de §17.18 (8 de 16) y no se han maquillado a 0.

**(b) Un modo que no estaba contado: 2 de 16 pierden el disparo sin caerse.** `b10` y `b13` llegan a la
pantalla de disparo (misma imagen que `b2`: brillo 10,0, ni negra ni diálogo) y en 60 s de pulsaciones
—tres intentos— no aparece JPEG, pero **no hay oops, ni `watchdog expired`, ni `power off`**: el
invitado no se cae. El `qemu.log` de `b10` se queda en 60 líneas (`zma0: job` del `#1` al `#29`) y el de
`b13` en el `#101`; ninguno llega a la línea `cxd90014-sa0: JPEG 125 strips, 665627 bytes` que sí deja
`b2`, así que el disparo no llegó al codificador. No se ha separado todavía si la pulsación no llega
(arnés) o el invitado no la atiende: entra como **D-38** (`ABIERTA`, con esa firma) y como fila
`EMU-FID-DISPARO-PERDIDO`, sin atribuirlo al modelo.

**(c) La aceptación completa, de principio a fin.** La orden del encargo, sobre el perfil «cámara en
uso» y el paquete entregado del 4.28, con la espera original (`--segundos 180`) y sin tocar cotas:

```bash
A6000_COMPLETO=~/.cache/a6000-emu/emu-fidelidad python scripts/emu/aceptar.py \
  $A6000_COMPLETO/runs/esc184/escalera.nand \
  $A6000_COMPLETO/runs/acept-cierre-20261208 \
  --paquete /home/nicolas/Documents/a6000/work/camara-integrado/build/cfw428-listo2/package-4.28/firmware_packed.dat \
  --segundos 180 --json
```

`runs/acept-cierre-20261208/aceptacion.json`: **15 PASS, 0 FAIL, 2 BLOQUEADOS**, `veredicto: NO LISTO`
con `causa: ; bloqueados: ['arranque_frio', 'funcion_pp']` (los dos bloqueos conocidos, los mismos de
§17.18; el veredicto del arnés no dice «LISTO» si queda un bloqueo, y no se ha tocado).

| paso | veredicto | detalle medido |
|---|---|---|
| `pila` | PASS | `ORDEN: todo cumple` (la pila termina en `202`) |
| `devinfo` | PASS | 6 pruebas |
| `inject` | PASS | 5 pruebas |
| `arranque_frio` | BLOQ | 3 `skipped`: es opt-in (`A6000_FRIO`/`A6000_NAND`) |
| `verifica` | PASS | 36 comprobaciones, `todo_ok` (base 3.80 y funciones del `container.json` del paquete) |
| `arranque` | PASS | **`ulog` 254** cadenas del userland (`0x83430000`); `init (1)` fuera del anillo (`klog` 0 líneas), que es el otro camino que acepta el paso |
| `ui` | PASS | `pantalla.png` **18 971 B, brillo 10,0, no negra** (la misma firma que §17.18) |
| `estado` | PASS | firma `adb06739050359fd`, Backup leído sin OCR (`0x107031C` = `00`) |
| `foto` | PASS | `DCIM/10140102/DSC03046.JPG`, **708 710 B, `EOI=ffd9`**, 6000×4000 |
| `primera_vez` | PASS | con el reloj perdido pide área/fecha/hora |
| `cola` | PASS | la cola del JPEG hasta 819 200 B a ceros y la relectura no la cambia (C-19) |
| `pantallas` | PASS | 2 despertares del monitor, brillo 9,3 en los dos |
| `funcion_pp` | BLOQ | PP1 → Off (`09`) leído del Backup y segunda foto `DSC03047.JPG` con el **mismo** hash de píxeles (`58e5c175d6a72168`): el ISP emulado no aplica el ajuste (D-08) |
| `fn` | PASS | rejilla de Fn con la celda 1 resaltada |
| `menu` | PASS | se abre en la pestaña 3 y la flecha derecha la lleva a la 4 |
| `funciones` | PASS | selectores en el Backup de la cámara en marcha (`pp 09`, `film_kodak 00`, `nr 02`); el gancho `0x438C6F68` se informa (`00000000`) y no decide |
| `apagado` | PASS | `sub-micro power off (factor 7, warm)` tras la pulsación |

En este arranque de la aceptación **no hubo ningún reinicio del vigilante** (`grep -c "watchdog expired"
vm/qemu.log` = 0) —a diferencia de §17.18, donde hubo uno de 8 771 ms—, y las dos fotos de la SD se
leyeron enteras (708 710 B cada una, `ffd9`).

**(d) Las tres corridas de tiempos, seguidas y sin tocar cotas**
(`A6K_TIEMPOS=1 pytest tests/emu/test_tiempos_camara.py`, un QEMU solo; los números en
`runs/tiempos-cierre-20261208/tiempos-{1,2,3}.json`):

| corrida | resultado | pantalla de disparo | del disparo al JPEG | brillo final |
|---|---|---|---|---|
| `tiempos-1` | **1 failed, 2 passed** en 181,66 s | **nunca** (`null` en 120 s) | **nunca** | 0,0 (negra) |
| `tiempos-2` | **3 passed** en 24,43 s | **20,1 s** | **3,6 s** | 10,0 |
| `tiempos-3` | **3 passed** en 21,80 s | **18,1 s** | **3,2 s** | 9,3 |

La primera **se cae y se deja caer**: el invitado no pasó de **17 líneas** de `qemu.log` en 120 s (la
última, `sub-micro: primera medida disponible`), `pantalla.png` salió negra y `final.png` también, y
**no hay `watchdog expired`** —no es el reinicio de D-37—. Las otras dos, ya con el anfitrión en reposo,
salen verdes y por debajo de las cotas (60 s y 4,0 s). La corrida 1 arrancó 1 minuto después de la
aceptación, que acababa de crear y borrar una SD dispersa de ~30 GiB y una NAND de 539 MB (carga del
anfitrión: 1 min 0,49 · 5 min 1,77 · 15 min 3,95 al terminar las tres); no se ha demostrado que la causa
sea la carga, y por eso queda escrito como lo que se midió: **una de tres no arranca**, con la misma
firma de «sin pantalla y sin vigilante» que 2 de los 16 arranques de (a).

**(e) `pytest` y `ruff`, clasificados.** `env -u CI pytest tests/emu tests/knowledge -q`, tal como se pidió y
**antes** de regenerar el triaje (paso (f)): **361 passed, 20 skipped, 2 failed** en 46,86 s. Después de regenerar el
índice en (f) —que añade las 8 candidatas nuevas a `triage.json`— la misma orden da **362 passed, 20 skipped, 1 failed**
en 44,83 s: el verde que cambia es el de la cita `EMU-428`, y el `sha256` de `docs/capture/` sigue rojo. Los dos rojos
del primer pase son del mismo fichero y **preexistentes**
(no se ha tocado código en T-G; sólo `.gitignore` y documentación):

* `tests/knowledge/test_open_questions_triage.py::test_review_evidence_is_exact_and_has_not_changed`:
  **15 evidencias** de `docs/capture/` y `analysis/` ya no cuadran con el `sha256` que congeló la
  revisión manual (`41d853fe`, 04-12): `s164-camera-is.md`, `s156-tp-r.md`, `s166-adc-debug.md`,
  `s116-sfrs.md`, `s130-new-modules.md`, `s605-jpeg.md`, `s607-cam_cmd.md`, `s616-lens_pdr.md`,
  `s625-adr.md`, `s627-eo_sw.md` y `analysis/s116_sfrs/sfrs.md`. Es el rojo que el encargo ya daba por
  preexistente; se deja y se dice.
* `tests/knowledge/test_open_questions_triage.py::test_current_index_matches_full_citations_contexts_and_relation_types`:
  la fila `EMU-428` de `docs/PENDIENTES.md:1159` genera una cita a `reports/emu-428-arnes-20261203.md`
  que no está en el índice de triaje. La fila nació en `32bda7da` y el índice en `41d853fe`, así que
  también es anterior a esta sesión; **se pone en verde en (f)** al correr `extend_triage.py`.

`ruff check scripts/emu tests/emu`: **8 avisos, todos preexistentes** y ninguno de esta sesión (aquí no
se ha tocado Python):

| fichero:línea | regla | nació en |
|---|---|---|
| `scripts/emu/mide_foto.py:27` | `RUF100` (noqa de `E402` sin usar) | `b7dd10ae` (06-12) |
| `scripts/emu/mide_foto.py:92` | `S110` (`try`/`except`/`pass`) | `b7dd10ae` (06-12) |
| `scripts/emu/mmio_inventario.py:1` | `EXE001` (shebang sin `+x`) | `f83aad1f` (08-12, T-C) |
| `scripts/emu/mmio_inventario.py:55` | `RUF059` (`wval` sin usar) | `f83aad1f` (08-12, T-C) |
| `scripts/emu/mmio_inventario.py:100` | `PLC0206` (diccionario sin `.items()`) | `f83aad1f` (08-12, T-C) |
| `scripts/emu/muestrea_pc.py:28` | `I001` (imports sin ordenar) | `9a018391` (06-12) |
| `scripts/emu/muestrea_pc.py:28` | `RUF100` (noqa de `E402` sin usar) | `9a018391` (06-12) |
| `tests/emu/test_nand_geometria.py:76` | `FURB167` (`re.S` → `re.DOTALL`) | `55f557cc` (06-12) |

**(f) Los derivados del conocimiento.** En el orden de la skill `knowledge-maintenance`: `index_docs.py` (1467
archivos, 13 447 secciones; 4 actualizados y 1 eliminado en el primer pase), `build_graph.py` (**1461 entidades y
3720 relaciones**, 999 `CORRECTS/SUPERSEDES`), `export_corrections.py` (`docs/CORRECTIONS.md` 994 filas y
`docs/OPEN-QUESTIONS.md` 839) y otra vez `index_docs.py` (2 archivos) y `build_graph.py` para confirmar que el total
**no cambia** (1461/3720, el grafo excluye los dos documentos generados). Después,
`analysis/s400_open_questions_triage/extend_triage.py` añade **8 candidatas** nuevas al índice de triaje
(`triage.json` 1821 → 1829: 1252 `VIGENTE`, 408 `FALSO_POSITIVO`, 169 `CORRECCION_APLICADA`), que es lo que pone en
verde la cita `EMU-428`.

**(g) Limpieza y disco.** `btrfs filesystem du -s` de la caché: **21,40 GiB (7,80 exclusivos)** antes de
empezar y **23,47 GiB (7,84 exclusivos)** al cerrar; lo que queda de las corridas es lo que se guarda
(`perfil.json`, `klog.txt`, capturas y `qemu.log`): `runs/cierre-20261208` 820 KiB, `runs/tiempos-cierre-20261208`
24 KiB y `runs/acept-cierre-20261208` 161 MiB exclusivos **antes** de borrar su `*.nand` y sus `sd.img`
(61 GiB aparentes), que se borran al cerrar: con ellos borrados, `btrfs filesystem du -s` queda en
**22,33 GiB (7,70 exclusivos)**, 0 `*.nand` y 0 `sd.img` en las tres carpetas de la sesión.
`pgrep -ax qemu-system-arm` = **0**. Las maestras
`runs/esc184/escalera.nand` y `runs/esc184/perfil-camara/` no se tocaron (sólo se copian).

Lo que se deja **sin commitear a propósito**: las transcripciones de sesiones REA
`analysis/rea-independent/out/tf-lote{1..6}.{json,jsonl}` (12 ficheros nuevos) pasan al `.gitignore`
(`analysis/rea-independent/out/tf-lote*`) en vez de versionarse, y
`analysis/rea-independent/out/exp2-session-log.jsonl` **ya estaba versionado** (38 ficheros de ese
directorio lo están), así que su cambio de esta sesión se queda sin commitear: `.gitignore` no
destrackea lo que ya está en el índice.

**(h) Lo que sigue abierto y lo que solo puede dar la cámara.** (1) **D-37** con la cifra de hoy (8 de 16
reinicios, 6 de 16 trampas) y su petición **C-30** (el oops de la cámara con su `Code:` y los tiempos del
imager). (2) **D-38** (2 de 16 disparos perdidos sin reinicio, `b10` y `b13`): falta separar arnés de
invitado. (3) `arranque_frio` sigue opt-in. (4) `funcion_pp` seguirá bloqueado hasta que el ISP emulado
aplique el Picture Profile (D-08). (5) La primera corrida de tiempos de hoy es el recordatorio de que el
cierre no es determinista: la misma pila da 13 de 16 pantallas y 2 de 3 tiempos verdes.

**(i) Segunda tanda de T-G (misma sesión): las tres corridas con el anfitrión vigilado, los seis arranques de D-38 y el atasco que sí se repite.** Después de (a)-(h) la máquina no estaba sola —había otra sesión con su propio QEMU (`qemu-a6000-audit`, PID 901453, otro árbol) y el OOM killer mató un `qemu-system-arm` mío (`journalctl -k`, PID 902055, 13:50:30; swap al 99,6 %)—, así que se repitieron las dos medidas **vigilando el host antes de cada corrida** (`ps -eo comm | grep -c '^qemu'` = 0 y la memoria disponible anotada en `runs/tiempos-reposo-20261208/carga.txt`). Resultado, sin adornos: **el criterio «tres veces seguidas» no se cumple.**

| tanda | corridas | verdes | sin pantalla y sin foto | pantalla y sin JPEG | muertas por OOM |
|---|---|---|---|---|---|
| la de (d), 16:30 | 3 | 2 | 1 (17 líneas, 0 reinicios) | — | — |
| A, 16:48 (`runs/tiempos-reposo-20261208/NOTA.md`) | 3 | 1 | — | **1** (pantalla 18,1 s, sin foto) | 1 |
| B, 16:59 | 3 | 0 | 2 (28 y 71 líneas, 1 y 5 reinicios) | — | 1 |

En las **nueve** corridas de hoy: **3 verdes, 3 sin pantalla y sin foto, 1 con pantalla y sin JPEG, 2 muertas por OOM**. Las dos muertas por OOM **no son del invitado**: QEMU termina con `código -9` y el `journalctl -k` nombra el PID que el núcleo mató por falta de memoria; van a la cuenta del anfitrión, no a una divergencia. De las tres que no llegan a la pantalla, las tres tienen la **misma firma medida** en el `qemu.log`: `grep -c S2REQ` = **0** y `grep -c CAIF` = **0** — la conversación con el sub-micro no empieza nunca —, mientras que un arranque bueno del mismo perfil deja `S2REQ high` → `CAIF micro -> CPU` → `EXP_READY high` y llega a la pantalla en **18,1 s** (`runs/d38-1qemu-20261208/b1/vm/qemu.log`, `S2REQ` = 2). Hay dos variantes del corte: el registro se para tras `sub-micro: primera medida disponible` **sin ningún reinicio** (17 líneas) o tras `sub-micro off data … cold` con **1** `watchdog expired` a 8 638 ms (28 líneas), y una tercera en la que, después del reinicio, el cargador vuelve con `Load Image WBI1 MODE#11 (RMEM kept)` y el vigilante **reinicia cada ~40 s** (5 reinicios: 20,3 / 62,9 / 102,6 / 143,6 s). Los tres «sin pantalla» de (a) con `hilos=2` (`b9`, `b11`, `b14`, con 2-3 reinicios cada uno) son el mismo desenlace. Es **D-39**; el mecanismo no está separado (no se ha medido si el invitado está parado o sólo lento: el test de tiempos no instrumenta el PC) y por eso entra con la evidencia y sin causa.

**(D-38, medido aparte y con un solo QEMU.)** Seis arranques del mismo perfil, **de uno en uno** (`runs/d38-1qemu-20261208/medida.json`, con la carga del anfitrión anotada en cada uno: 3,62-7,95 y 2,7-4,0 GB disponibles): **6 de 6 con foto** (3,2-4,0 s, todas al primer intento), **los seis con el mismo último `zma0` = 127** y 5 de 6 con la pantalla de disparo a **18,1 s** clava. **El modo «pantalla y sin JPEG» de `b10`/`b13` no se reproduce con un QEMU (0 de 6)**, y el sexto arranque enseña por qué hay que mirar más de una cosa: `b0` no confirmó pantalla en 60 s (capturas negras) **pero disparó en 4,0 s**, su `PC` de la CPU0 avanzó de `0x4005274c` a `0x40049e9c` (el reposo del núcleo, el mismo valor que dejó la cámara en el volcado de §17.34) y la imagen volvió con brillo 9,3: **una captura negra no prueba un invitado parado**, es el monitor apagado de D-24/D-29. Lo que no está demostrado es por qué con dos QEMU el invitado deja de atender el disparo: no se ha medido ni la entrega de la tecla ni su consumo, así que **D-38 pasa a `ACOTADA` con el factor medido (2 de 16 con `hilos=2` contra 0 de 6 con uno) y el mecanismo sigue sin medir**. Cotas y esperas, otra vez, sin tocar.

**(j) La auditoría del coordinador, dos corridas más de tiempos (14:16-14:21).** Para no dar por bueno el
«no se cumple» de (i) sin comprobarlo, se repitieron las corridas desde fuera del subagente, con el
`A6000_COMPLETO` de esta caché y sin ningún `qemu-system-arm` vivo antes de cada una:

| corrida | carga (1/5/15 min) al empezar | resultado | detalle |
|---|---|---|---|
| 1 | 1,13 / 2,28 / 3,72 | **1 failed, 2 passed** en 183,6 s | el invariante de (d) otra vez: `sin pantalla` en 120 s |
| 2 | 11,79 / 7,20 / 5,38 | **3 passed** en 29,8 s | pantalla y foto dentro de cota |

El anfitrión no estaba libre en ninguna de las dos: en el momento de la corrida 2 había **dos `python3`
ajenos** (PID 927606 al 99,6 % de CPU y 924623 con 861 MB) y `Swap:` **16 375 de 16 383 MB usados**, o sea
la swap llena y 725 MB libres. Es la misma presión de memoria que mató dos QEMU por OOM en (i). Conclusión
honesta: **la serie de tres verdes seguidas no está demostrada**, y las dos causas candidatas están
medidas pero no separadas — (1) el atasco del invitado con `S2REQ=0`/`CAIF=0` antes de hablar con el
sub-micro (**D-39**, que es del invitado o del arnés) y (2) la falta de memoria del anfitrión, que mata
QEMU y alarga el arranque. Hasta que el anfitrión esté solo, la serie no se puede dar por buena.
