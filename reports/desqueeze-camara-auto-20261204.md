# De-squeeze del OpenGate **sin PC**: el vigilante arranca solo en la cámara (04-12-2026)

**Área:** vídeo / SD (sobre OG-DESQ) · **Estado:** gancho en el generador, paquete 4.28 reconstruido y verificado
**por bytes**, vigilante y lote probados en el host (SD falsa, binario ARM real bajo `qemu-arm`). El arranque
automático **no se puede ejecutar dentro del emulador** y está medido por qué (§5); la cámara real queda pendiente.

Objetivo: que el `pasp` 27:32 de los clips OpenGate 1920×1080 lo ponga **la propia cámara al arrancar**, sin PC ni
telnet. La herramienta (binario `desqueeze`, lote `desqueeze.sh`, validador, informe) es de OG-DESQ
([informe](desqueeze-camara-20261204.md)); esto añade **solo el disparo**.

| Pieza | Ruta | Qué es |
|---|---|---|
| Gancho de arranque (una línea) | `scripts/gui/build_cfw_hooks.py` → `con_gancho_desqueeze` | inyecta la línea en `s_start_android.sh`, con `assert` de ancla única y sin duplicar (patrón G27) |
| Quién lo llama | `scripts/gui/build_cfw_film.py` (`build_files`) | deja `bin/s_start_android.sh` en el paquete de `/usr` de **todas** las builds |
| Lista blanca de `/usr` | `scripts/gui/verifica_cfw428.py` (`PREVISTOS`) | una ruta más: el resto del verificador sigue igual |
| Vigilante | `scripts/video/userland/desqueeze_watch.sh` → `LUT/` de la tarjeta | espera a la SD y pasa por el lote los clips nuevos |
| Lote (reutilizado) | `scripts/video/userland/desqueeze.sh` | ahora acepta ficheros sueltos: `desqueeze.sh ARCHIVO…` |
| Paquete | `build/cfw428-auto/package-4.28/firmware_packed.dat` | sha256 `7730fc231f12e701e4b1da3f235c8014cb11a6d2cb0885c9b8a5e14b23797735` (172 869 784 B) |
| Pruebas | `tests/video/test_desqueeze_watch.py` (4), `tests/video/test_desqueeze.py` (11), `tests/gui/test_cfw_boot_hook.py` (4) | 19 verdes |

---

## 1. La línea del arranque (y por qué no es `setsid`)

En `s_start_android.sh`, justo antes de `insmod /usr/kmod/usbg_adb.ko` (el ancla de G27), se añade **un bloque de
tres líneas** (comentario + orden + línea en blanco) y **nada más**. Diff del fichero que viaja en el paquete
(`debugfs cat /bin/s_start_android.sh` de su `nflasha15`) contra el de Sony:

```diff
--- original (1730 B, sha256 d44cff55ba9066e49cbe1501183c7cd5770a95b70dea57c6efc9feab26807e73)
+++ paquete  (1937 B, sha256 e93e916c7571c92b176f896cf9f1b851a3e85cb723db6f2cf2165cd94217d881)
@@ -47,6 +47,9 @@
 fi
 cd -
 
+# G127: de-squeeze de los clips OpenGate en cuanto la SD aparezca (el vigilante espera; no bloquea)
+( trap '' HUP; exec /bin/sh /android/mnt/sdcard/LUT/desqueeze_watch.sh ) >/tmp/desqueeze_watch.log 2>&1 &
+
 insmod /usr/kmod/usbg_adb.ko
 
 echo "Starting Android..."
```

+207 B, y `paquete.replace(GANCHO, "", 1) == original` byte a byte (prueba
`test_el_resto_del_fichero_es_identico_byte_a_byte`).

**`setsid`/`nohup` no existen en la cámara.** La petición los pedía; medido en el `busybox` de la cámara
(`nflasha7/bin/busybox`, sha256 `fd5c4cc7fe62f47c0bc10673f1f6eaa2374361cde2bc0eb7339383b74cd7a044`), su tabla de
applets es una lista NUL-separada de **91 nombres** en `.rodata` (0x29812): `[[ ash basename bunzip2 … swapon
switch_root sync syslogd tail tar taskset telnet telnetd test touch true umount uname uniq usleep vconfig wc
xargs zcat`. **Ni `setsid` ni `nohup`** (la única aparición de «setsid» en el binario está en la tabla de símbolos
dinámicos, entre `freeaddrinfo` y `getutent`: es `setsid(2)` de libc, no un applet). G09 ya había medido que
`nohup` no existe; esto lo cierra para los dos.

Lo que sí hay, y es lo que hace falta: `trap '' HUP` (SIG_IGN heredado a través de `fork`+`exec`) y la tabla de
**enlaces** de `/bin` del rootfs real (`debugfs ls -l` sobre el ext2 de `nflasha7`): `sh`, `ash`, `cat`, `cp`,
`date`, `grep`, `sleep`, `mkdir`, `chmod`, `kill`, `sed`, `touch`, `ls`, `rm`, `mv`, `mount`, `dd`, `echo`… son
enlaces a `busybox` (modo `120777`), y **no** los son `wc`, `md5sum`, `cut`, `df`, `ps` (de ahí que `pp_ram.sh`
tuviera que llamar `/bin/busybox md5sum`). El vigilante usa solo los que **sí** están enlazados, y `date -r`, que
es la pieza crítica, se comprueba en los bytes: la cadena de opciones del applet es **`Rs:ud:r:I::D:`** (offset
0x34F5F de ese `busybox`), es decir `date -r FICHERO` está soportado.

Consecuencias del diseño:

* si **no hay tarjeta**, `/bin/sh` no encuentra el script, se queja en `/tmp/desqueeze_watch.log` y el arranque de
  Android sigue igual (prueba `test_sin_sd_no_rompe_el_arranque`: el script padre devuelve su propio código);
* no hay `sleep` ciego en el arranque: espera el vigilante (§2);
* `/tmp` es `nflasha10` (vfat, montada por `init` **antes** de lanzar `s_start_android.sh`; flags
  `c0ed0490` = `noatime,dirsync,synchronous`, **sin `noexec`**) → el log y el estado caben ahí.

## 2. El vigilante (`LUT/desqueeze_watch.sh`)

```sh
SD=${DESQ_SD:-/android/mnt/sdcard}
EST=${DESQ_ESTADO:-/tmp/desqueeze_watch.estado}
trap '' HUP                                        # sobrevive al shell de arranque; sin setsid/nohup en el busybox
while :; do
  for f in "$SD"/DCIM/*/*.MP4; do                  # no hay `find` en la cámara: glob, como el lote
    t=$(date -r "$f" +%s) || continue
    [ $(( $(date +%s) - t )) -ge "$QUIETO" ] || continue   # el que se está grabando cambia de fecha: se salta
    grep -qxF "$t $f" "$EST" && continue           # ya puesto con esa fecha
    /bin/sh "$SD/LUT/desqueeze.sh" "$f"            # el lote, con un fichero
    echo "$(date -r "$f" +%s) $f" >>"$EST"         # la fecha de después: no se repite
  done
  sleep "$CADA"                                    # 20 s por defecto
done
```

* **Espera a la SD** sin dormir a ciegas: si `/android/mnt/sdcard/LUT/desqueeze.sh` no está, la vuelta no hace nada.
  La tarjeta la monta Android (FuFsys) bastante después de este script, y así no hay carrera.
* **No toca el clip que se está grabando**: exige ≥10 s sin cambio de fecha (una grabación en curso la mueve).
* **No repite**: estado `fecha ruta` por clip en `/tmp` (no en la tarjeta), y el binario es idempotente por si acaso.
* **No crece sin freno**: el estado vive en `/tmp` (~50 B por clip puesto). Un clip que **falla** queda visto igual
  (si no, reintentaría cada 20 s y el log de la SD crecería); el lote a mano lo reintenta.
* El lote es el mismo de OG-DESQ: copia `LUT/desqueeze` a `/tmp/desqueeze` si falta, escribe `LUT/desqueeze.log` y
  devuelve 3 si algo falló.

### Qué va en la SD (`LUT/`)

```
LUT/desqueeze            binario ARM estático (29 152 B, build/desqueeze/desqueeze)
LUT/desqueeze.sh         este repo: scripts/video/userland/desqueeze.sh   (lote a mano y por clip)
LUT/desqueeze_watch.sh   este repo: scripts/video/userland/desqueeze_watch.sh  (el vigilante)
LUT/desqueeze.log        lo crea el lote (texto; una línea por clip)
```

Nada más: el estado y el binario en ejecución van a `/tmp` de la cámara. Los ficheros de la tarjeta se pueden
sobrescribir desde el PC cuando se quiera; el vigilante lee el `.sh` en cada vuelta, así que un `desqueeze.sh`
nuevo entra sin reiniciar.

## 3. El paquete 4.28 reconstruido

Misma versión (4.28) y misma receta que el entregado, más el gancho:

```bash
$P scripts/gui/build_cfw_film.py build/cfw428-auto --version 4.28 \
     --funciones film,pp,exfine,nr,fb,og,minss --iconos --serie-fb
$P scripts/gui/reempaqueta_cfw.py build/cfw425/firmware.tar \
     build/cfw428-auto/pkg-4.28/firmware.tar build/cfw428-auto 4.28
```

| Dato | Valor |
|---|---|
| Miembros que cambian (de 106) | `0700_part_image/dev/nflasha15`, `0700_part_image/dev/nflasha3`, `0701_part_image_sum/part_image.sum` — el mismo conjunto que el 4.28 entregado |
| `nflasha15` | 85 992 960 B (4.27) → **85 998 592 B** |
| Línea de `part_image.sum` | `0,8fc32082,05203c00,000001a4,00000000,000003e8,root,root,-1,-1,dev/nflasha15,` |
| `firmware.tar` | sha256 `1a8596a7c313a795e3e3e9651fed24d7b2bc0136cb7044233837bf8f3a0621cb` |
| `firmware_packed.dat` | sha256 `7730fc231f12e701e4b1da3f235c8014cb11a6d2cb0885c9b8a5e14b23797735` |
| En `/usr` (685 ficheros) | 32 cambian: los 31 del 4.28 entregado + **`/bin/s_start_android.sh`**; ninguno más |

```
$P scripts/gui/verifica_cfw428.py build/cfw428-auto/firmware.tar \
     --funciones film,pp,exfine,nr,fb,og,minss --reconstruye \
     --dat build/cfw428-auto/package-4.28/firmware_packed.dat --json build/cfw428-auto/verifica.json
…
"miembros_previstos": true, "sumas_ok": true, "usr.solo_lo_previsto": true,
"reconstruye.iguales": true, "dat.igual_al_tar": true, "todo_ok": true
```

`reconstruye.iguales` compara **33 ficheros** byte a byte (los que el comando deja en `files/`) con los que viajan
dentro del `nflasha15` del `.dat`, incluido `bin/s_start_android.sh`. El `cfw428-final` entregado
(`b49045a6…ea01`) **no se ha tocado**.

## 4. Emulador: lo que se midió y lo que no se puede

Se arrancó la cámara emulada (`scripts/emu/completa.py` + `build/emu425/harness.py`, plaza con `bloqueo()`) con la
NAND sellada que existe (`build/emu/SA3-iconos/escalera/escalera.nand`) y una SD de 4 GiB con
`LUT/{desqueeze,desqueeze.sh,desqueeze_watch.sh,muestra.mp4}`:

| Medición | Resultado |
|---|---|
| Arranque hasta live view | **OK** en dos corridas completas (75,2 s y 120,8 s; 4 y 5 diálogos de primera vez; captura `00-listo.png`); una tercera se paró a mano esperando diálogos y no cuenta |
| La cámara usa **esta** SD | la prepara y escribe en ella: tras un arranque con la tarjeta puesta, la imagen tenía `PRIVATE/AVCHD/BDMV/{MOVIEOBJ,INDEX}.BDM` y `PRIVATE/M4ROOT/{MEDIAPRO.XML,STATUS.BIN}` (de Sony) con `LUT/` intacto |
| Consola de invitado por `A6K_SHELL` (UART2, opción del motor) | **NO HAY SHELL**: `a6kshell: no shell on the socket`; el chardev TCP conecta y el invitado no contesta |
| Causa, en el motor | `LD3: Load Image WBI1 MODE#11 (RMEM lost): 1110 sections, 0xa4f8000 bytes, resume vector 0x800523bc` y `power-on, HOT resume (DDR kept) -> 0x800523cc` — la cámara **reanuda** la instantánea (WBI), no arranca Linux |
| Causa, dentro del invitado | `dmesg` **sin una línea de consola** (ni banner ni `Kernel command line`) y `[4.08] Restarting tasks ... done.` en el anillo (en otra lectura: `[LIRO]: entry_resume`, `PM: resume of devices complete after 2.349 msecs`): `/sbin/init` no corre y su `shell_loop` de ttyAM1 no abre nada |
| ¿Por qué no se instala el paquete y se arranca limpio? | la escalera BIS **no sella** desde el 03-12 22:45 (`"sellada": false, "pasos": []`, dos intentos propios y dos de SA-1) → sin sello el invitado se queda tras `init (1)` |

Así que **el arranque automático no se puede ejecutar en este emulador**: no hay donde escribir la línea. Es el
caso (b) del enunciado, bloqueado por una causa medida, no por falta de ganas; la evidencia que sí queda es
byte a byte (§1, §3) y la del host (§5). El script que hace la prueba completa está en
`reports/evidence/desqueeze-auto-20261204/sesion.py`: si mañana hay una NAND que arranque en frío (o un emulador con
shell), hace los cuatro pasos sin tocarlo (lanza la línea, `ps`, clip que aparece, `pull` + `ffprobe`).

## 5. Pruebas (host, SD falsa, binario ARM real bajo `qemu-arm`)

| # | Prueba | Qué fija |
|---|---|---|
| 1 | `test_gancho_una_sola_vez_y_repetirlo_salta` | el gancho entra una vez y aplicarlo dos veces (o sin el ancla) revienta |
| 2 | `test_el_resto_del_fichero_es_identico_byte_a_byte` | quitar la línea devuelve el `s_start_android.sh` de Sony exacto |
| 3 | `test_sin_sd_no_rompe_el_arranque` | con la SD ausente el script padre sigue y devuelve su código; el error va al log de `/tmp` |
| 4 | `test_el_paquete_lleva_esa_linea_en_nflasha15` | lo que viaja en el `.dat` es **este** texto (bytes del `nflasha15`) |
| 5 | `test_espera_a_la_sd_y_procesa_el_clip_que_aparece` | arranca sin SD, no muere, y cuando la tarjeta aparece pone el `pasp` (`ffprobe` 1:1/16:9 → 27:32/3:2) |
| 6 | `test_no_toca_el_clip_recien_escrito_y_no_repite` | el clip con fecha de ahora queda intacto; el viejo se procesa una sola vez (contador de llamadas = 1) |
| 7 | `test_estado_en_tmp_y_nada_escrito_en_la_sd` | el estado va a `/tmp`; en la tarjeta solo aparece `LUT/desqueeze.log` |
| 8 | `test_un_clip_que_falla_no_se_reintenta_cada_ronda` | un fallo no genera bucle: el clip queda intacto, una línea de estado y `0 clips, 1 fallos` |
| 9 | `test_lanzador_con_ficheros_sueltos` | `desqueeze.sh ARCHIVO` hace solo ese fichero y `-r ARCHIVO` lo deshace |

```
$ pytest tests/video tests/gui/test_cfw_boot_hook.py -q
...................                                        [100%]
19 passed
$ ruff check scripts/video tests/video scripts/gui/build_cfw_hooks.py tests/gui/test_cfw_boot_hook.py
All checks passed!
```

## 6. Qué queda sin verificar (cámara real, lista corta)

1. **Que el vigilante siga vivo** tras el arranque: `ps` en la cámara a los 30 s y a los 5 min
   (`/bin/ps | grep desqueeze_watch`) y `cat /tmp/desqueeze_watch.log` (`watch: inicio …`). Es la pieza que G29
   midió rota con un `( … ) &` pelado; aquí hay `trap '' HUP`, pero **el `ps` de la cámara es la prueba que falta**.
2. **Que `/tmp` sea escribible** en la cámara tal como está medida la partición (vfat sin `noexec`): el arranque
   debe dejar `/tmp/desqueeze` ejecutable; si no, poner `DESQ_BIN` en `/android/data/desqueeze` en el lote.
3. **Que la SD aparezca en `/android/mnt/sdcard`** con el clip y que el vigilante lo vea (log del lote) y deje
   `ffprobe` en 27:32 / 3:2 **sin tocarlo a mano**.
4. Que un clip grabado *mientras* el vigilante mira **no** se toque (el clip de la grabación sigue creciendo) y que
   al parar la grabación lo pille en la vuelta siguiente.
5. La reproducción interna de la cámara con el `pasp` puesto (sigue igual que en OG-DESQ: sin probar).

## 7. Límites conocidos

* El estado no distingue tarjetas: si se cambia de SD, los clips de la nueva se procesan igual (la fecha+ruta manda)
  y los ya puestos se vuelven a mirar una vez (el binario no escribe nada). Sin coste real.
* Un clip que falle queda visto hasta que se cambie su fecha o se borre `/tmp/desqueeze_watch.estado`.
* El vigilante no sabe si el clip se está **reproduciendo** en la cámara; solo evita el que se graba.

---

**Evidencia en el repo:** `reports/evidence/desqueeze-auto-20261204/` (`sesion.py` ejecutable, `sesion.json`,
`sesion.log`, `sin-shell.txt`, `emulador.txt`, `arranque.json`) · verificador y JSON en `build/cfw428-auto/` (no
versionado).
