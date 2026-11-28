# FILM-PB-1 — CFW 4.11 en la cámara: la escalera BIS se completa sola y la WBI arranca con imagen y menú

28-11-2026, 19:02–19:50. Sesión física autorizada por el usuario (cámara + SWD solo de lectura).
Continúa el [traspaso final](film-pb-1-traspaso-final-detallado-20261128.md) (§0, auditoría) y el
[informe del 4.11](film-pb-1-cfw411-bis-20261128.md). Evidencia: `analysis/camera-dumps/20261128-411-bis/` (`SHA256SUMS`).
Etiquetas: **MEDIDO** (cámara + registro), **USUARIO** (observado por el usuario), **INFERENCIA**.

## 0. Resultado

**El 4.11 resuelve el negro y el cuelgue (MEDIDO + USUARIO).**
- La cámara recorrió sola la escalera de fábrica BIS → `prof` → optimización → `WBI0` → reinicio → `MODE#11`, y selló su
  propia `WBI1` (`SSBI Create Completed!`). Nadie pulsó nada ni hubo SWD.
- Arranques posteriores (hot por interruptor y desde la WBI tras sacar la batería): imagen en vivo, menú, Silent visible y
  funcionando (USUARIO), modelo de disparo `Tc 0E3` y `EV CamReady` (MEDIDO).
- El apagado por interruptor no se cuelga.

**Sigue sin reproducir vídeo**, ni grabado nuevo: `[DMM] err: Memory shortage(code=fffffeff type=92045)` y luego
`[ObjEffect]PB_DATA_ERROR` (pendiente `FILM-PB-1-VIDEO-DMM`). No depende de la WBI: pasa en `MODE#2` (hot) igual que
pasaba en frío con el 4.09.

## 1. Lo medido

| Momento | Registro | Lectura |
|---|---|---|
| 19:22:10 | `install.log`: `Done` (`pmca` directo, DAT `e71115c5…`) | 4.11 instalado |
| 1.º arranque | `cap/c1-bt-pre.bin`: `L: Kernel Jump[MODE#12 NR_RES#0]` | Loader3 elige **BIS** (cabecera `invl`, Backup `0x510027`=1) |
| tras la escalera | `bt-encendio.txt`: `L: load image`, `Kernel Jump[MODE#11]`, `PM: resume start`; `kl-encendio.txt`: `WARMBOOT`, `[LIRO]: liro resume (WBI)`, **`SSBI Create Completed!`** (3,05 s) | `pm_finish` sella `WBI1` |
| mismo arranque | `bt-encendio.txt`: `Tc 100` → `Vo 00000002` → `Vo 00000006` → **`Tc 0E3`** → `EV CamReady` | la cadena sana que faltaba en el 4.10 |
| apagado por interruptor + encendido | `bt-video.txt`: `Kernel Jump[MODE#2 NR_RES#2]` | arranque hot (RAM conservada, `mem`); el apagado no se colgó |
| batería fuera + encendido | `bt-bateria.txt`: `MODE#11`, `PM: resume start`, `go active(res)`, `Tc 0E3`, `EV CamReady`; `kl-bateria.txt`: `WARMBOOT`, `liro resume (WBI)`, sin `SSBI Create Completed!` | **reanuda la WBI1 sellada**, sin volver a sellar |
| reproducción | `ring-video.txt` 295,69 s / 296,34 s | `DMM Memory shortage` → `PB_DATA_ERROR` |

En esta cámara una `WBI1` se reanuda en `MODE#11`, como la del 4.10 (`chk_ssboot` `0xc01f20f2` acepta `WBI1` y `WBI0`).
`MODE#10` no ha aparecido.

## 1b. Auditoría del volcado de la WBI sellada (19:43–19:50)

Volcado por R48 + `scripts/cam/ushell_pull_part.py` (una sola sesión): `analysis/camera-dumps/20261128-411-wbi1/`
(8 trozos, 62 914 560 B, SHA-256 concatenado `5adc717e…ad13`). Resultado: **0 fallos** en `audita_wbi.audita(DAT 4.11, volcado)`.

| Comprobación | 4.11 (cámara) | Sony 3.21 | 4.10 (negro) |
|---|---|---|---|
| Cabecera / vector | `WBI1`, `0x800523bc` (stat 4), Loader3 sin errores | igual | igual (promovida a mano) |
| Secciones | 970 | 1164 | 1277 |
| SSBI `stat/img/op/res/state` | **`2/3/0/2/2`** | `2/3/0/2/2` | `0/1/0/0/0` |
| Sesión fotografiada | `OFF_BY_BIS` 21,83 s, **sin encendido previo**, SD 0 → **OK** | `OFF_BY_BIS` 31,02 s, sin encendido | tecla de encendido 19,40 s, SD 3 |
| Condiciones de fábrica | registro `upm` `0x27/0x1c/0x20`, `memclr`, sin páginas `0xFF`, modo 12 y `AppBootBis` 2 | — | modo 1 |
| Kernel / módulos / solo lectura | 763/849 páginas iguales, 37 módulos iguales, 1 880 páginas RO iguales | — | — |
| `CamManager` | `0xb1` (listo) | `0xb1` | `0xb1` |

La WBI del CFW es ahora una foto de fábrica auténtica: mismo estado SSBI que la de Sony y sesión BIS sin encendido.

## 2. Correcciones de esta sesión

- **Lectura errónea corregida.** Durante la escalera la cámara se apagó y se reinició varias veces sola, y el LED rojo
  parpadeó un patrón. Lo interpreté como un bucle de reinicios provocado por el SWD y como un código de error de Loader2
  (−201, «1 largo + 2 medianos + 1 corto»). **Era la escalera**: los apagados `OFF_BY_BIS` y el `em_reboot(1)` del peldaño
  de optimización, con la NAND escribiendo la imagen. **INFERENCIA** sobre el LED: indicador de acceso durante la escritura,
  no un código del cargador (el arranque siguiente llegó a `SSBI Create Completed!`).
- **El SWD no hizo falta.** Los cuatro intentos de armar `swd_upm_coldoff_0x27.cfg` acabaron en `INTERRUPTED` en 0,3 s
  (la cámara se estaba apagando o reiniciando por la escalera), con `CLEAN … bp_enabled=0` en los cuatro núcleos: no se
  cambió nada. La escalera es autónoma: la vista `ViewSnapShotBoot` pide el `OFF_BY_BIS` sola (traspaso final, §0).
- **Muestreo PCSR (solo lectura) con la cámara «sin hacer nada»:** núcleos 1-3 en `wfi` (`0x40049e98`) y el 0 en el
  kernel: era el arranque BIS sin interfaz, no un cuelgue del cargador.

## 3. Instalación: trampas medidas

- `pmca` se cuelga en `Initializing firmware update` si en el mismo arranque del actualizador ya hubo una sesión de shell
  (la limpieza de `/setting`): dos veces hoy y una con el 4.09. `r48_instalar.sh` ya no repite la limpieza si ya salió OK.
- `/setting` verificada con `scripts/cam/setting_ocupado.py`: 411/830 clústeres, 6 704 KB libres (`init_bk.bak` de 1,35 MB
  borrado y confirmado por el listado posterior).
- Un `0x1063` al 60 % deja la cámara arrancando sola en el actualizador: R48 no hace falta, basta `pmca` directo tras un
  ciclo de batería (`USBError Errno 5` si se reintenta sin ciclo).

## 4. Pendiente

1. `FILM-PB-1-VIDEO-DMM`: localizar por estático qué reduce el reparto de `DMM` en el CFW (parche Silent de `av-cam.bin`
   o el `/usr` modificado) para que el búfer de reproducción quepa.
2. ~~Volcar y auditar `nflasha5`~~ **hecho** (§1b): 0 fallos, `2/3/0/2/2` como Sony.
