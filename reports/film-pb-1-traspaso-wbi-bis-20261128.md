# FILM-PB-1 — Traspaso: por qué la WBI del CFW sale negra y cómo la fabrica la propia cámara (modo BIS)

28-11-2026. **Todo estático**: bytes de las dos WBI (`firmware/extracted/fw321/.../dev/nflasha5`, Sony;
`build/wbi_propio/candidato-sellada-410` = 4.10), Loader3 (`analysis/camera-dumps/updater-20261020-175427/bootloader.bin`,
VA = offset − 0x22800 + 0xc01f0000), `upm.ko`, `libObj.so`, `im.elf`, `/sbin/init`, el OSS del kernel y registros que ya
estaban en disco. Sin cámara ni SWD. Scripts y extractos: `analysis/wbi-bis-20261128/`.
Continúa la [auditoría estática](film-pb-1-auditoria-estatica-wbi-20261128.md) (§4: cadena del cuelgue en `0x6301ae6`).

Etiquetas: **VERIFICADO** (bytes/registro citado), **INFERENCIA**, **NO PROBADO** (requiere cámara).

## 0. Resumen

1. **Causa del negro (VERIFICADO).** La WBI del CFW es la foto de una sesión en la que la app **ya se había encendido**
   y la de fábrica es la de una sesión en la que **nunca se encendió**. Anillo de log guardado en cada WBI (PA `0x83400000`):
   - 4.10: `19.40 s [INPUTSERVICE] toActive insert key_code=0x2 event_code=0x15010010` (tecla de encendido) →
     `getCurrentLayout_POWER_ON` → `ViewStlRec` → `VD_Sequence` (imagen en vivo) → `36.05 s INH event 0x15010010` →
     `38.1 s OFF_BY_BIS` + `[ViewRoot] … ScalarView::Halt is Called`.
   - Sony: ningún `INPUTSERVICE`, ningún `ViewRootPowerSw`; solo `CmnViewMgrSetSave`, `CallForceOut(OFF)` y
     `31.02 s [M_ROOT] setCautionOffFactor() OffFactor : OFF_BY_BIS`, sin tecla.
2. **Consecuencia tras reanudar (VERIFICADO con `boottime.txt`).** En las cuatro reanudaciones de fotos del CFW
   (`20261128-410-arranque`, `-reanudacion-normal`, `-paso1-perfil`, `-paso1-captura`) la cadena de transiciones del
   `ModelManager` termina en `Tc 100`. En todos los arranques sanos (fríos y `mem`) sigue inmediatamente `Tc 0E3`/`Tc 0CE`:
   el modelo de disparo. Ninguna vista lo pide (`View::requestModel` `0x7f1ae4` → `0x7f25f0`, que solo encola
   `0x11004002` si `[ViewManager+0x5c]` es la vista que pide) ⇒ pantalla negra. Al apagar, `CamManager` sigue ocupado y
   `ObjCamera::onSuspending` espera para siempre en `0x6301ae6` (auditoría §4).
3. **Cómo la hace fábrica (VERIFICADO en Loader3).** `0xc01f281e` («`BOM:chk image_update`», «`BOM:-chk BIS %s%s`»):
   modo **12 = `LDR_BOOT_MODE_BIS`** (`upm.ko` `ldr_mode2str`) si se cumplen tres cosas:
   - Backup `0x510027` ≠ 0;
   - `0xc01f5614()` == 0;
   - la cabecera de `nflasha5` es `invl` («1st») o `prof` («2nd»).

   Con `invl` hace carga en frío normal y con `prof` reanuda la imagen (`0xc01f0c7c-0xc01f0c9e`). Lo llama la selección de
   modo en `0xc01f1e56`, antes de `chk warmboot`.
4. **Esta cámara ya tiene `0x510027 = 1`** (todos los `backup_mem.bin` volcados en `analysis/camera-dumps/*`, y el
   Backup por defecto `CX77500_ALLLANG.bin` del 3.21). Con eso se explican los modos medidos:
   - el paso 0 del 28-11 fue frío (`MODE#1`) porque la cabecera estaba a cero (`ud_wbi_drop`), no `invl`;
   - el paso 1 fue `MODE#12` porque la cabecera era `prof`; ahí `0xc01f5614()` dio 0.
5. **Solución propuesta (NO PROBADO):** paquete **4.11** = 4.10 con dos cambios.
   - **`nflasha5` = cabecera `invl`.** Es lo que deja el propio kernel si una foto queda a medias (`warm.c:1128` escribe
     `invl` y solo al final la reescribe a `prof`/`WBI0`, `warm.c:1150-1168`).
   - **`/usr/bin/im.elf` de Sony**, sin el parche `0x9F44`. El apagado de tipo 2 (factor `0x27`) ya escribe `warm` sin
     condición (`im.elf 0x9fca → 0xa012`). El parche fuerza también `warm` en el apagado por interruptor (tipo 1). Con
     la `WBI1` ya sellada, eso escribiría `invl` en cada apagado (`warm.c:1160`, caso por defecto) y repetiría la
     escalera BIS en cada encendido.

   Tras instalarlo, la cámara recorre sola la escalera de fábrica con el `/usr` del CFW:

   | Peldaño | Cabecera al arrancar | Modo | Qué pasa |
   |---|---|---|---|
   | BIS 1st | `invl` | 12, carga en frío | app sin interfaz; apagado `OFF_BY_BIS` (factor `0x27`); la foto queda como `prof` |
   | BIS 2nd | `prof` | 12, reanudación | perfilado; apagado; vector `_optimize` |
   | optimize | `prof` | 12, solo hilos del kernel | foto optimizada `WBI0` y `em_reboot(1)` |
   | sellado | `WBI0` | 11 | `SSBI Create Completed!`; la cabecera pasa a `WBI1` |

## 1. Evidencia detallada

| Dato | Sony 3.21 | 4.10 CFW | Dónde |
|---|---|---|---|
| Tecla de encendido antes de la foto | no | `toActive insert key_code=0x2` a 19,40 s | `anillo-*-claves.txt` |
| `getCurrentLayout_POWER_ON` / `ViewStlRec` | no | sí (19,41 s) | ídem |
| Apagado fotografiado | `OFF_BY_BIS` 31,0 s, sin tecla | `OFF_BY_BIS` 38,1 s (SWD 7→`0x27`) + `ScalarView::Halt` | ídem |
| Sesión SD (`libInfraMediaCommon` .bss `0x4463c`) | 0 | 3 | auditoría §3 |
| `ModelManager` (`mm+0xa4`, nodos actual/destino, cola `mm+0x38`) | `0x50000`, `1`/`0x100`, vacía | igual | `vuelca.py`; `mm` = `[ModelBoot+0x20]` (Sony `0x08395618`, CFW `0x17d03e20`) |
| Estado `InfraMediaPwrMgr` (`[[bias+0x10db7ac]]+4`) | `0x1009` | `0x1009` | igual: descarta esa vía |
| `upm` modo del cargador (`.bss+0xa4`, VA `0x3f33b3d8`) | 12 | 1 | **no decisivo**: `k_upm_resume` lo relee (Backup `0x0051000f`) |
| Reanudación (boottime) | — | `E Tr` → `Tc 100` y nada más | `analysis/camera-dumps/20261128-*/boottime*.txt` |

Otras piezas verificadas:
- `init` en BIS (`0x991C`): formatea `/log` (`nflasha11`), prepara el compswap (`swap_prepare.sh`) y no lanza `sen.elf`.
- `upm` en BIS fuerza el estado de alimentación a 1 (`k_upm_Backup_read_power_status` `0x10e1c`).
- `libObj` `M_ROOT` expone `INFO_BOOT_BIS` (param `0x10d`, `onGetInfo` lee un campo `+0x94` de su objeto, `0x63d418`).
- Diferencias de paquete 4.10 frente a 3.21 (`difpaq-410-vs-321.txt`):
  - `/usr`: 30 ficheros. `im.elf` 4 B, `libObj.so` 33 B, `viewUnified2.so` +2,27 MB, `CautionConfig.so` +196 KB, 26 `.uxc`.
    Cambian de tamaño, así que no se puede reutilizar la WBI de Sony con el `/usr` del CFW.
  - `nflasha3`: 233 B en `av-cam.bin`.
  - `/` y `/android/system`: idénticos.

## 2. Lo que falta (orden)

1. **Construir el 4.11** con `scripts/gui/build_package_wbi_propio.py`. Añadir el modo `--bis`:
   - miembro `0700_part_image/dev/nflasha5` = cabecera de 44 B con `fVersion="invl"` (el resto, el `wbheader` del
     4.10), rellenada a 0x40000 B, y su línea en `part_image.sum`;
   - `nflasha15` con `im.elf` de Sony: `TpzlImage.patch_decompressed` (`scripts/e25_27/tpzl.py:417`) sobre los 4 B
     en su sitio (`cmp -l`: offsets 0x8005-0x8008 del fichero).

   Base: `build/wbi_propio/candidato-sellada-410/firmware.tar`, que ya lleva el `kemco.txt` con `memclr`.

   Pendiente de verificar:
   - que el actualizador acepte un miembro `nflasha5` corto (`uc_crc32sum.elf -s -c` sobre `part_image.sum`; quién lo
     escribe en la partición no está localizado);
   - que `0xc01fbf0e` no valide nada más de la cabecera aparte de leer 44 B.
2. **Verificador estático nuevo** en `scripts/wbi/audita_wbi.py`, que se pasa al volcado de `nflasha5` antes de
   empaquetar:
   - comprobación `sesion_fotografiada`: lee el anillo de la WBI (PA `0x83400000`, `logs_ram.zona`) y falla si antes
     del `OFF_BY_BIS` aparece `toActive insert … 0x15010010` o `getCurrentLayout_POWER_ON`;
   - exige además `OFF_BY_BIS` y la sesión SD cerrada.

   Regresión: Sony pasa y el 4.10 falla (es el test que habría cazado el fallo). Simular también en el PC la decisión de
   Loader3 (Backup `0x510027` de los volcados + cabecera del paquete) para ver que sale «BIS 1st».
3. **Cámara (cuando se autorice).** Antes de empezar:
   - recuperar con R48 + `scripts/cam/r48_instalar.sh`; la cámara está ahora en el 4.10 negro;
   - sin tarjeta SD;
   - `/android/data` sin Tweak, RemoteShutter ni WbiMaker (EBUSY);
   - `/setting` con espacio (`LIMPIA_SETTING=1`).

   Después:
   1. Instalar el 4.11 y encender: el log debe mostrar `BOM:-chk BIS 1st` y `MODE#12`.
   2. Esperar el apagado solo. Si no llega, armar `scripts/cam/swd_upm_coldoff_0x27.cfg` con el arranque ya terminado y
      apagar con el interruptor. La app sigue sin interfaz porque no hubo `POWER_ON`.
   3. Encender dos veces más (2nd, optimize) hasta `SSBI Create Completed!`.
   4. Volcar `nflasha5` (`ushell_pull_part.py`), pasar `verifica_410.py` y el nuevo `sesion_fotografiada`.
   5. Arranque normal `MODE#10`: imagen y menú.
4. Actualizar `docs/STATE.md` y `knowledge/CURRENT.md` cuando haya resultado en cámara.

## 3. Límites e incógnitas

- **INFERENCIA:** que en BIS la app se apague sola. Solo lo vemos en la foto de fábrica (`OFF_BY_BIS` sin tecla).
  El emisor del factor `0x27` no está localizado (no es `upm`, que solo lo recibe).
- `0xc01f5614()` lee un bit del PMIC (tipo 7: `[0xc01f8746()+0x14]` bit 6). Dio 0 en el paso 1, encendido con el
  interruptor. No se sabe qué bit es.
- No verificado que encender con el interruptor en BIS no haga `POWER_ON`. En fábrica no hubo tecla.
- Si la escalera se corta, la cabecera queda `invl`/`prof` y vuelve a BIS: se autorrepara. Se sale con cualquier
  paquete con `nflasha5` `WBI1` o con el 4.08 (`build/wbi_propio/revivir`).
- Quién borra el Backup `0x510027` tras la escalera: no localizado. Con `WBI1` no influye: Loader3 exige `invl`/`prof`.
