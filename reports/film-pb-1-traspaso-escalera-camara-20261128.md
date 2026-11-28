# FILM-PB-1 — Traspaso: escalera SSBI en la cámara (28-11-2026, 08:20–09:16)

Continúa [escalera SSBI](film-pb-1-wbi-escalera-ssbi-20261128.md). Sesión física autorizada por el usuario
(cámara + SWD). Etiquetas: **MEDIDO** (en la cámara, con evidencia), **INFERENCIA**, **PENDIENTE**.

## 0. Resultado final (09:38, reanudación normal) — prevalece sobre el resto

**La cámara completa la escalera y sella su `WBI1`, pero la reanudación de la foto del CFW sale en negro tanto en
modo perfilado como en modo normal.** Con la cabecera del paso 0 cambiada a `WBI0` + `_ssboot_pre` (§6), el arranque
siguiente dio `WARMBOOT` y `SSBI Create Completed!` (2,78 s, sin `start profiling`): la propia cámara reescribió
`nflasha5` como `WBI1` + `_ssboot`. Después:
- todos los `Ir *_res` terminan, `upm` llega a `go active(res)` y `ObjCamera` reanuda (`E Or 008_ObjCamera`);
- el panel se enciende **en negro** (usuario: «la pantalla en sí encendió pero en negro, luego apagó»), con
  `Mia CallForceOut(OFF)` y `execCheck retVal : 3`;
- llega un apagado (`add_off_factor: 0x7`) y `B Os 008_ObjCamera` **no cierra**; hay `mmc_hwip_system_off START`
  repetido desde los 15 s (intentos de suspensión).

⇒ **El negro y el bloqueo de `ObjCamera` no los causa el perfilado**: son propios de reanudar esta foto. Los pasos
2-3 de la escalera funcionan en esta cámara, y la `WBI1` resultante también arranca en negro. **MEDIDO**
(`analysis/camera-dumps/20261128-reanudacion-normal/`, `analysis/gui/ushell-wbi0-pre-d-20261128.log`).

**Estado en que queda la cámara:** `nflasha5` = `WBI1` del CFW sellada por la cámara ⇒ **cada encendido sale en
negro**. Para volver a usarla: R48 + paquete 4.09 (borra `nflasha5`, arranque en frío con Silent, sin vídeo).

**Siguiente experimento decisivo (aísla CFW frente a procedimiento):** repetir exactamente el paso 0 + `WBI0`
sobre un paquete **Sony 3.21 sin parches** (versión subida, sin `nflasha5`, `kemco.txt` con `memclr`).
- Si esa foto también sale en negro, el problema está en el procedimiento: las condiciones del frío o la conversión SWD.
- Si arranca bien, el culpable son los parches del CFW. Los candidatos son `av-cam.bin` (`nflasha3`, Silent), que en
  caliente carga Loader3 y LIRO restaura con `cp_backup` (0x43f430d9-0x4409ce00), o el `/usr`.

### 0a. Volcado de la WBI sellada por la cámara (09:44) — SIN ANALIZAR

Por petición del usuario se volcó `nflasha5` tras el sellado, y **no se ha analizado** (tarea para el siguiente agente).
- Ruta: `analysis/camera-dumps/20261128-wbi1-sellada/part00.bin … part07.bin` (8 trozos, 62 914 560 B en total;
  R48 + `scripts/cam/ushell_pull_part.py`, `pull.log`).
- SHA-256 del `nflasha5` concatenado: `491de85cd227f37fdcd213d461d69960d5f6d6407aa46fb691f3a744ded7493b`
  (sumas por trozo en `SHA256SUMS`).
- Qué cabe comprobar: que difiera de la foto del paso 0 (`20261128-paso0-prof`) solo en la cabecera
  (`WBI1` + `0x800523bc`) con `scripts/wbi/escalera.py` y `cmp`, y compararla con la WBI de Sony
  (`verifica_captura.py`, `fbm_tabla.py`, `montajes.py`).
- La cámara queda en el actualizador tras el volcado; al apagar y encender volverá a reanudar esta `WBI1` (negro).

## 0b. Estado antes de la reanudación normal

`nflasha5` tiene una foto `prof` **correcta** del CFW (paso 0, las tres condiciones de fábrica OK). El paso 1 se
atasca: la reanudación en perfilado deja la pantalla en negro y el apagado tipo 8 no termina porque `ObjCamera`
no completa su suspensión, así que la cabecera no avanza. **La cámara ahora mismo** está encendida y colgada en
ese apagado, con la pantalla en negro: hay que sacar la batería.

## 1. Lo que se hizo y se midió

| # | Hecho | Evidencia |
|---|---|---|
| 1 | **4.09 instalado** por R48: dos `0x1063` (al 60 % y al iniciar) y `Done` al tercero tras un ciclo de batería, como el precedente del 3.26 | `analysis/gui/install-memclr-409-{,b,c,d}-20261128.log` |
| 2 | **`memclr` en frío confirmado**: 11 líneas `memclr:` en las regiones `wbimem=` (la `0x80021000` excluida) y 4 más en el segundo 0 | `analysis/camera-dumps/20261128-409-memclr/klog.txt` |
| 3 | **El vídeo sigue sin reproducirse en frío** con `memclr` ⇒ la basura de las `wbimem=` **no** es la causa del frío sin vídeo (§2b del informe de la escalera queda refutado en esa parte). Silent aparece | usuario |
| 4 | **Paso 0 hecho**: arranque en frío limpio (batería fuera), cfg `swd_upm_coldoff_0x27.cfg` armado, interruptor ⇒ `NATIVE_OFF factor=0x7 motivo=0x1a codigo=0x1f` → `CONVERTED 0x27/0x1c/0x20`, `FIN clean=1` | `scratchpad/coldoff/paso0.log` (copiado abajo en §4) |
| 5 | **Foto `prof` del paso 0 verificada** (volcado por R48 + `ushell_pull_part.py`): `prof`, 1277 secciones, vector `_profile`, Loader3 OK, `/android/data` desmontado; `verifica_captura.py`: registro `upm` = fábrica, ventana `sa_dfdet` a cero, 0 páginas `0xFF` | `analysis/camera-dumps/20261128-paso0-prof/` (8 trozos, `SHA256SUMS`) |
| 6 | **Paso 1, reanudación en perfilado**: `WARMBOOT`, LIRO, `ssboot: basic: start profiling...`, todos los `Ir *_res` terminan (también `SyncAndroid_res`, `Android Loaded file bk1`), `upm` llega a `go active(res)`. **Pantalla y EVF en negro.** La app registra `ActionCallEypieceDetectOn` y `Mia CallForceOut(OFF)`, y el APO llega a los 60 s (`OFF_BY_APO1`). El interruptor no genera ningún `UPM_CMD_OFF_FACTOR` | `analysis/camera-dumps/20261128-paso1-perfil/` |
| 7 | **El hook convierte el mensaje del APO** (`factor 0x8, 0x1a, 0x21` → `0x27/0x1c/0x20`), dos veces; `upm` hace `stop profiling...done` y escribe el perfil (`fname_tbl num=157`, `event[0] num=4392`, `event[1] num=0`) | `20261128-paso1-perfil/klog5.bin`, `20261128-paso1-captura/c1-cfg.log` |
| 8 | **El apagado tipo 8 se atasca**: `add_off_factor: 0x27` → `go inact_app(active) by off: 0x27` → `I_INV_CMP go inact_app2`. Todos los objetos terminan su `Os` **salvo `B Os 008_ObjCamera`**, que nunca cierra. No hay `Is *_sus`, ni `SyncAndroid_sus`, ni `warm` ⇒ la cabecera sigue en `_profile`. Capturado cada 4 s durante 2,5 min (18 lecturas) | `analysis/camera-dumps/20261128-paso1-captura/boottime-final.txt`, `c1-bt-*.bin` |
| 9 | `upm.ko` está en la VA prevista en la cámara en marcha: `0x3f334fec` = `e5943004` (lectura por el AP de memoria con `swapper_pg_dir` en PA `0x80034000`) | sesión, §4 |

## 2. Lectura

- La foto del paso 0 es buena y está en NAND. Lo que falla es **la reanudación en modo perfilado** (stat 1) de
  esta foto: la interfaz no saca imagen y `ObjCamera` no puede suspenderse. **INFERENCIA**: es el mismo negro del
  4.07 (también stat 1). No está demostrado que una reanudación normal (stat 3/4) de esta foto falle igual: no se
  ha probado nunca.
- `ObjCamera` reanuda bien (`Or 008_ObjCamera` cierra en `onResuming`) pero no suspende. Junto con el negro, la
  hipótesis más directa es que el canal con el core AV/sensor (av-cam, que en caliente carga Loader3 y LIRO restaura
  con `cp_backup`) no responde en esta reanudación. **INFERENCIA**, sin medir.
- El apagado manual con el interruptor no llega a `upm` en este estado; el APO sí. El hook no necesita al usuario
  si se arma antes de los ~60 s.

## 3. Siguiente paso recomendado (el más corto)

Saltar los pasos 1-2 y probar **directamente una reanudación normal** de la foto buena:

1. Sacar la batería (la cámara está colgada).
2. `python3 scripts/wbi/escalera.py analysis/camera-dumps/20261128-paso0-prof/<concatenado> --paso pre --salida X`
   ⇒ `WBI0` + vector `_ssboot_pre` (solo cambian 8 B del sector 0).
3. Escribir **solo el sector 0** desde la shell del actualizador (R48 + `scripts/cam/ushell.py`): subir los 512 B y
   `dd of=/dev/nflasha5 bs=512 count=1 conv=notrunc`. Es la misma escritura de 512 B que hace `ud_wbi_drop.elf`.
   O un paquete con `build_package_wbi_propio.py`, que exige `WBI1`: habría que darle `--paso ssboot`
   (`WBI1` + `_ssboot`), sin el sellado de la cámara.
4. Encender: Loader3 modo 11 → stat 3 → `pm_finish` sella `WBI1` (`SSBI Create Completed!`). Mirar si hay imagen
   en vivo y si reproduce vídeo. Imagen sin optimizar ⇒ primera carga más lenta, sin otra consecuencia.
5. Si sale negro igual, el problema no es el perfilado sino la reanudación de esta foto, y hay que medir
   `ObjCamera`/av-cam (log de `im.elf` en `0x83400000`, `scripts/wbi/logs_ram.py`).

Alternativa: `--paso optimize` aprovechando el `/log/ssbi_prof.bin` real del paso 1. **Riesgo**: se escribió con la
cámara después colgada; si no se sincronizó a NAND antes de sacar la batería puede no existir o estar truncado.

Vuelta atrás en cualquier caso: R48 + paquete 4.09 (o 4.08), que borra `nflasha5`.

## 4. Herramientas y ficheros nuevos

| Fichero | Qué es |
|---|---|
| `scripts/cam/swd_leer_klog.cfg` | lee cualquier zona física por el AP de memoria sin detener la CPU (`OUT`, `ADDR`, `SIZE`) |
| `scripts/cam/escalera_captura.sh` | bucle: espera enlace, arma el cfg del apagado, lee boottime+klog cada 4 s hasta perder el enlace |
| `scripts/wbi/verifica_captura.py` | condición 2 cambiada a «ventana `sa_dfdet` `0x96800000` a cero» (`phys_memclr` es `__initdata`) |
| `analysis/camera-dumps/20261128-paso0-prof/` | foto `prof` buena del CFW (8×8 MiB) |
| `analysis/camera-dumps/20261128-paso1-perfil/`, `-paso1-captura/`, `-paso23/` | logs de las reanudaciones en perfilado y del apagado atascado |

## 6. Cómo se escribió el sector 0 (procedimiento probado)

1. `python3 scripts/wbi/escalera.py <paso0 concatenado> --paso pre --salida X`; `head -c 512 X > h.bin`
   (difieren 5 B: firma y byte bajo del vector).
2. R48 → actualizador; `scripts/cam/ushell_push_exec.py <repo> h.bin /tmp_updater/h.bin "<orden>"`. La orden
   compara la suma del sector actual con la del paso 0 y la de `h.bin` con la esperada, escribe con
   `busybox dd if=h.bin of=/dev/nflasha5 bs=512 count=1` y relee.
3. Trampas medidas: el `busybox printf` del actualizador no genera bien `\000` (hay que subir el fichero por `PUSH`);
   su `dd` (BusyBox 1.13.4) no admite `conv=`; una segunda sesión en el mismo arranque del actualizador se cuelga en
   `Initializing firmware update` (hace falta un ciclo de batería).

## 7. Pendientes que deja

- ~~Probar §3 (reanudación normal)~~ **hecho**: sella `WBI1` y sale en negro (§0).
- Experimento Sony 3.21 sin parches con el mismo procedimiento (§0).
- Devolver la cámara a un estado usable (R48 + 4.09).
- Causa del negro y de `ObjCamera` sin suspender en la reanudación en perfilado.
- Causa del frío sin vídeo: con `memclr` sigue igual; vuelve a [búsqueda del decodificador](film-pb-1-busqueda-decodificador-frio-20261128.md) C1/C3.
- `0x1063` en la instalación (Darwin): dos veces hoy, `Done` al tercer intento.
