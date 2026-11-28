# FILM-PB-1 — WBI del CFW: por qué se quedaba en negro, cómo se resolvió y cómo repetirlo

28-11-2026. Informe de cierre de `FILM-PB-1-WBI-ESCALERA`. Resume las sesiones del 26 al 28-11 y la prueba en cámara del 4.11.
Detalle: [traspaso final](film-pb-1-traspaso-final-detallado-20261128.md) (estático),
[4.11 en cámara](film-pb-1-cfw411-camara-20261128.md) (medido), [escalera SSBI](film-pb-1-wbi-escalera-ssbi-20261128.md).
Etiquetas: **MEDIDO** (cámara), **VERIFICADO** (bytes), **INFERENCIA**.

## 0. En una frase

La WBI es una foto de la RAM tomada en un instante muy concreto de una sesión especial de fábrica (modo **BIS**). Nuestros CFW
la fotografiaban en otro momento, con la app ya encendida, y al reanudarla la interfaz no arrancaba. El 4.11 hace que la
propia cámara repita la sesión de fábrica con el `/usr` del CFW. Así sale una WBI auténtica (estado SSBI `2/3/0/2/2`, igual que
la de Sony) que arranca con imagen, menú y Silent.

## 1. Qué es la WBI y por qué un CFW la necesita

- `nflasha5` guarda la **WBI** (*warm boot image*): una instantánea comprimida de la RAM con el kernel, los módulos y los
  procesos ya iniciados. Al encender, Loader3 la reanuda en vez de arrancar en frío. Es el arranque rápido de la cámara.
- La WBI de Sony fotografía el `/usr` de Sony. Si el CFW cambia `/usr`, esa foto queda incoherente: páginas de código y
  cachés que ya no corresponden con los ficheros (G11 §11: 0 de 6 arranques). Por eso los CFW anteriores se instalaban **sin
  WBI**, en frío.
- En frío faltaban cosas: Silent necesita su entrada de menú en `/usr`, y la reproducción de vídeo fallaba. Además la cámara
  no regenera su WBI sola: `im.elf` (`0x9F44`) solo escribe `warm` mientras un contador persistente (Backup `0x940004`) no
  supere su límite; después escribe `mem` y no hay foto nueva.

## 2. Por qué salía negro (la cadena completa)

1. **4.07 (27-11):** se re-firmó como `WBI1` una captura `prof`. Pero el vector seguía siendo `_profile`, así que la
   reanudación entraba en perfilado y salía negro.
2. **Captura del 27-11:** el SWD cambió el factor de apagado solo dentro de `im.elf`. `upm` guardó `{7, 0x1b, 0x1f}` en vez
   del `{0x27, 0x1c, 0x20}` de fábrica, y la reanudación se comportaba como una vuelta de suspensión.
3. **4.10 (28-11, mañana):** paso 0 en frío con el apagado convertido por SWD (`swd_upm_coldoff_0x27.cfg`). El paso 1
   (perfilado) salió negro, y la cabecera se **promovió a mano** a `WBI0`/`WBI1`. Por bytes (VERIFICADO), la `WBI1` del 4.10
   es la foto del paso 0 con solo **5 B** cambiados (firma y vector), y su estado SSBI es `0/1/0/0/0`: nunca pasó por el
   peldaño de optimización.
4. **La causa raíz del negro (VERIFICADO en el anillo de log de la WBI):** esa foto se tomó con la app **ya encendida**:
   tecla de encendido `0x15010010` a los 19,40 s, `getCurrentLayout_POWER_ON` e imagen en vivo antes del `OFF_BY_BIS` (38,1 s),
   con la tarjeta SD abierta. La de Sony se tomó en una sesión en la que la app **nunca se encendió**.
5. **Consecuencia al reanudar (MEDIDO):** el `ModelManager` se quedaba en `Tc 100` y nunca pedía el modelo de disparo
   `Tc 0E3`: pantalla negra. Al apagar, `ObjCamera::onSuspending` esperaba sin límite (`0x6301ae6`), con `CamManager` ocupado:
   el cuelgue.

## 3. Cómo lo hace la fábrica (VERIFICADO en Loader3, kernel, upm y libObj)

- **Loader3** (`0xc01f281e`, «`BOM:-chk BIS`»): elige el **modo 12 (BIS)** si se cumplen tres condiciones:
  - Backup `0x510027` ≠ 0 (esta cámara tiene 1);
  - `0xc01f5614()` == 0 (un bit del PMIC);
  - la cabecera de `nflasha5` es `invl` («1st», carga en frío) o `prof` («2nd», reanuda).
- **`upm`** en BIS publica `AppBootBis=2`, y la app omite el reenvío inicial de teclas: no hay `POWER_ON`.
- **`ViewScalarboot::Action(0)`** (`viewUnified8.so 0x15ac2`) abre `view/SNAP_SHOT_BOOT` si Backup `0x01070a4d` ≠ 1 (vale 0).
- **`ViewSnapShotBoot`** (máquina de estados `0x16bf44`):
  - al abrirse pide `@T100` y arma la preparación de `@M0DC`;
  - cuando `@M0DC` está listo pide **sola** el apagado `OFF_BY_BIS` (factor `0x27`), sin tecla ni temporizador.
- **Kernel, la escalera SSBI** (`cxd90014_ssboot_stat`; el `stat` lo fija el vector por el que se reanuda):

  | stat | Qué pasa | Cabecera al terminar |
  |---|---|---|
  | 0 | apagado tras arranque en frío: imagen completa con vector `_profile` | `prof` |
  | 1 | se reanuda y perfila; en el apagado solo reescribe la cabecera con `_optimize` | `prof` |
  | 2 | optimiza con el perfil, escribe la imagen con `_ssboot_pre` y `em_reboot(1)` | `WBI0` |
  | 3 | `pm_finish` sella: `SSBI Create Completed!` | `WBI1` + `_ssboot` (stat 4) |

## 4. La solución: CFW 4.11

4.11 = 4.10 con **dos** cambios (`scripts/gui/build_package_wbi_propio.py --bis`):
1. **`nflasha5` = solo la cabecera `invl`** (44 B, el resto a cero hasta `0x40000`). Es lo que deja el propio kernel con
   una foto a medias (`warm.c:1128`), y hace que Loader3 arranque en BIS 1st.
2. **`/usr/bin/im.elf` de Sony**: se restauran los 4 B del parche en `0x9F44`. Con el parche, el apagado por interruptor
   escribía `warm` siempre, y con `WBI1` eso habría reabierto la escalera en cada apagado. El apagado BIS (factor `0x27`) ya
   escribe `warm` sin condición.

Todo lo demás (menú Silent, `memclr` en `kemco.txt`) queda como en el 4.10. DAT `e71115c5…`, reproducible byte a byte.

## 5. Lo que pasó en la cámara (MEDIDO, 28-11 19:02–19:50)

1. Instalación por R48. Hubo dos cuelgues en `Initializing firmware update` (shell y `pmca` en el mismo arranque del
   actualizador) y un `0x1063` al 60 %. `Done` a las 19:22.
2. **La escalera se hizo sola:**
   - `MODE#12` (BIS);
   - varios apagados y reinicios, con el LED rojo parpadeando mientras escribía;
   - `MODE#11` con `SSBI Create Completed!`, `Tc 0E3` y `EV CamReady`.
   
   Nadie pulsó nada; el SWD no intervino.
3. **Batería fuera y encendido:** `MODE#11`, `WARMBOOT`, `liro resume (WBI)`, `Tc 0E3`. El usuario confirma imagen en vivo,
   menú y Silent funcionando. El apagado por interruptor da un arranque hot (`MODE#2`) y no se cuelga.
4. **Volcado y auditoría** (`analysis/camera-dumps/20261128-411-wbi1/`, `audita.py`): **0 fallos**.
   - `WBI1` con vector `_ssboot`, SSBI **`2/3/0/2/2`** igual que la de Sony;
   - sesión BIS sin encendido (`OFF_BY_BIS` a los 21,83 s), SD cerrada;
   - registro `upm` de fábrica, kernel y los 37 módulos iguales;
   - 1 880 páginas de solo lectura iguales.

## 6. Cómo repetirlo con un CFW nuevo

Regla: **un CFW que cambie `/usr`, `nflasha3` o el kernel necesita una WBI que coincida con esos mismos ficheros**. La WBI
de otra versión, sin adaptar, no vale.

**Camino corto (desde el 28-11, [informe](film-pb-1-wbi-lista-20261128.md)): CFW derivado del 4.11, una pasada, sin cámara.**
`build_package_wbi_propio.py --lista TAR_DERIVADO SALIDA VERSION` toma la `WBI1` que selló la cámara con el 4.11. Le sustituye
las páginas que cambian en la RAM de la foto y el TOC TPZL. Después empaqueta y audita el resultado contra la base 4.11. Vale
para cambios del mismo tamaño en ficheros existentes, que es el caso de los parches de bytes. Si cambia el kernel, el initrd,
un módulo, o algún fichero se crea, se borra o cambia de tamaño, el modo se niega a construir y hay que recorrer el camino
largo (A–E) para fabricar una base nueva.

**A. Construir el paquete BIS** (sin cámara)
1. Tener el tar final del CFW (`/usr`, `nflasha3`, `kemco.txt` con `memclr` vía `--memclr`).
2. `python scripts/gui/build_package_wbi_propio.py --bis BASE.tar SALIDA VERSION`.
   - Mete la cabecera `invl` en `nflasha5`.
   - Restaura `im.elf` de Sony. Exige que el único cambio frente a Sony sea el parche de `0x9F44`; si el CFW toca más
     `im.elf`, revisarlo antes.
3. Comprobar con `analysis/wbi-bis-20261128/verifica_411.py` (adaptando rutas y hash): miembros cambiados, CRC del
   `part_image.sum`, y que Loader3, `ViewSnapShotBoot` y `ViewScalarboot` siguen siendo los de Sony.

**B. Preparar la cámara**
- Sin tarjeta SD.
- `/android/data` sin apps que retengan el montaje (Tweak, RemoteShutter, WbiMaker): si no, `umount` da `EBUSY` y el
  apagado BIS aborta.
- `/setting` con espacio.

**C. Instalar**
1. `scripts/cam/r48_instalar.sh PAQUETE.dat` con `LIMPIA_SETTING=1`.
   - La limpieza se verifica con `setting_ocupado.py`; si no queda limpia, no instala.
   - Si después `pmca` se cuelga en `Initializing`, hacer un ciclo de batería: el script ya no repite la limpieza.
2. Si sale `0x1063` a medias, ciclo de batería. La cámara entra sola en el actualizador: lanzar `pmca` directo, sin R48
   (`USBError 5` = falta el ciclo).
3. **No armar el SWD.** Para mirar, solo lecturas (`scripts/cam/swd_leer_klog.cfg`, boottime `0x834C0000`, klog
   `0x834E0000`) o el muestreo PCSR, y siempre con el arranque terminado.

**D. Dejar que la escalera termine**
- Tras el `Done`, encender y **no tocar nada**. Habrá varios apagados y reinicios solos, con la pantalla apagada y el LED
  rojo parpadeando: **no es un error**.
- Termina cuando aparecen imagen y menú. En el registro: `MODE#11`, `SSBI Create Completed!` y `Tc 0E3`.
- Si se queda encendida sin interfaz más de unos minutos, ver §7.

**E. Comprobar**
1. Interruptor: apagar y encender. Debe salir `MODE#2` y no colgarse.
2. Batería fuera: debe salir `MODE#11` + `WARMBOOT`, sin volver a sellar, con imagen y menú.
3. R48 + `scripts/cam/ushell_pull_part.py <repo> /dev/nflasha5 <dir> 8` y luego
   `python analysis/camera-dumps/20261128-411-wbi1/audita.py <volcado concatenado>` (cambiando el DAT). Exigir:
   - `WBI1` con `_ssboot` y SSBI `2/3/0/2/2`;
   - `sesion_fotografiada` OK;
   - 0 fallos.

**F. Empaquetar el CFW «con la WBI lista»** (hecho: `--lista`, [informe](film-pb-1-wbi-lista-20261128.md))
- El CFW que se distribuye lleva en `nflasha5` la `WBI1` sellada del paso E sobre **el mismo tar del paquete BIS**: el
  `--lista` con `-` como origen produce exactamente eso, el 4.12, auditado con 0 fallos. Quien lo instale arranca
  directamente en caliente, sin recorrer la escalera.
- Una base nueva (otra escalera) se registra cambiando `BASE_TAR`/`BASE_TAR_SHA`/`BASE_DAT`/`VOLCADO` en
  `scripts/wbi/wbi_parche.py`.
- **INFERENCIA:** la WBI lleva el estado de la cámara que la fabricó (ajustes, fecha). Sony distribuye la suya igual.

## 7. Trampas y errores cometidos (para no repetirlos)

- **Leer la escalera como una avería.** Tomé sus reinicios por un bucle provocado por el SWD, y el parpadeo del LED por el
  error −201 de Loader2. Era la escritura de la imagen.
- **Armar el SWD a los 12 s del enlace:** en BIS ese momento todavía es el arranque. No hizo daño (`bp_enabled=0`), pero
  está prohibido y no hace falta.
- **Matar procesos con `pgrep -f`** con un patrón que también coincide con la propia orden: mató mi shell y dejó vivos
  `r48_instalar` y `openocd`. Matar por PID tras `ps -eo pid,cmd | grep -v grep`.
- **El traspaso de DeepSeek** atribuyó a «Sony BIS» la traza `boottime-mode12-reset.txt`. En realidad es una reanudación del
  CFW del 26-11 seguida de un arranque en frío. Está corregido.
- **Instalación:** no encadenar la shell del actualizador y `pmca` en el mismo arranque.

## 8. Lo que sigue abierto

- `FILM-PB-1-VIDEO-DMM`: el vídeo no se reproduce, ni recién grabado. `[DMM] err: Memory shortage` y luego
  `PB_DATA_ERROR`, también en arranque hot. No depende de la WBI; el sospechoso es el CFW (parche Silent de `av-cam.bin` o
  `/usr`).
- `FILM-PB-1-WBI-LISTA`: modo hecho y auditado (§6 F). Falta instalar el 4.12 en la cámara: debe arrancar en `MODE#11`
  con imagen, sin escalera.

## 9. Evidencia y commits

- Volcados: `analysis/camera-dumps/20261128-411-bis/` (instalación y registros), `…/20261128-411-wbi1/` (WBI sellada,
  `SHA256SUMS`, `audita.py`), `…/20261128-paso0-prof/`, `…/20261128-wbi1-sellada/` (4.10).
- Verificadores: `analysis/wbi-bis-20261128/verifica_411.py`, `verifica_no_inicio.py`; `scripts/wbi/audita_wbi.py`;
  `scripts/cam/setting_ocupado.py`.
- Commits:
  - `35b9b2bb`: causa del negro y diseño BIS;
  - `9e165907`…`10c03be6`: 4.11 y auditorías;
  - `3dc8cdcc`, `f2d40d3d`: acción 4 automática y `ViewScalarboot`;
  - `02c8e89a`: `/setting` verificada;
  - `f1c112e7`: 4.11 en cámara;
  - `7b6377ac`: auditoría de la WBI sellada.
