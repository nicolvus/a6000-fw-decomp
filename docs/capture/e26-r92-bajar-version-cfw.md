# E26-R92 — Bajar la versión numérica al instalar un CFW: guardas, `dat4` y `--reflash`

**Fecha:** 29-11-2026. **Estado:** CERRADO (offline). **Cámara:** no usada; ninguna escritura en
RAM, MMIO, NVRAM ni firmware. **Ejecución:** tests, Unicorn y `qemu-arm` sobre binarios extraídos;
ningún flasheo.

**Pregunta:** ¿se puede instalar en la cámara un CFW (o un paquete oficial) con un número de
versión **menor** que el instalado, y que la cámara quede con ese número menor?

**Respuesta corta:** **no de forma directa**; **sí con una condición previa**. Las dos guardas de
versión rechazan un paquete USER cuya versión no sea estrictamente mayor que la registrada. Pero la
versión registrada (`/setting/updater/dat4`, 2 B) es escribible desde el sistema normal con root
(el CFW lo da), y Sony trae `up.sh modver` para reescribirla. Bajando `dat4` a un valor inferior al
paquete, el mismo paquete de versión menor pasa las dos guardas y, al terminar, `CompleteUpdate`
deja `dat4` con la versión menor. **La vía más directa ya está implementada:** `pmca-console
firmware --reflash` (1.12.0) sube la versión *declarada* de la imagen para pasar la guarda,
flashea el contenido y luego escribe en `dat4` la versión *genuina* de la imagen por modo servicio;
está medido con 3.93↔3.94 y el propio `--help` lo anuncia para una versión menor. Sin root ni
claves, la única vía es un paquete con `modeType='O'` (VERSKIP), que acepta cualquier versión pero
reinstala de forma más invasiva.

## 1. Qué es «la versión» en esta cámara

| Dato | Dónde vive | Quién lo lee | Evidencia |
|---|---|---|---|
| Versión del paquete | Cabecera FDAT, `versionMinor`/`versionMajor` (offsets `0x20`/`0x21`) | Guardas del actualizador | Cabeceras leídas: oficial 3.21 y CFW 4.12, §6 |
| Versión instalada | `nflasha2` → `/setting/updater/dat4`, **2 B** (mayor en el byte alto, menor en el bajo) | `libupdaterufp.so` (sistema normal) y `sauu` (actualizador) | [R38](e26-r38-guard-y-entrada-updater.md) §2; lectura de `dat4` en `libupdaterufp` §3 |
| «Firmware válido» | `/setting/updater/comp`, 0 B | `CurrentFirmware::IsValid` | R38 §2–§3 |
| Versión que muestra el menú | La misma `dat4` | `libObj` `UpdaterWrapper::getVersion` → `UD_GET_DEFINFO` → `dat4` | `libObj.so` 0x420c90 y cadenas `/setting/updater/dat4`; §3.3 |
| Versión que escribe una instalación | La del FDAT | `CompleteUpdate` (`libupdaterbody.so` 0x152a8) | Test de R38 (`tests/test_e26_r38_guard_updater.py`) |

No hay una segunda copia de la versión instalada en `nflasha1`, `nflasha3` ni en `Backup.bin` que
las guardas consulten: ambas leen `dat4`. `dat2`/`dat3` son modelo y región.

## 2. Las dos guardas

### 2.1 Guarda del sistema normal (`libupdaterufp.so`, `CMD_CHK_GUARD`)

Antes de reiniciar al actualizador, PMCA envía el FDAT a la cámara y `libupdaterufp.so` hace
`CMD_CHK_GUARD`. En el binario del 3.21 (sha256 `b3fe0ce7…cb96`):

* `udtr_ufp_init` lee `dat4` y guarda el u16 en `set_version` (llamada a `udtr_get_version_info`
  en `0x2312`; la función abre `/setting/updater/dat4` en `0x12d4` y lee **2 B** en `0x1306`).
* La comprobación de versión (`udtr_version_condition_check`, según su cadena de log) compara la
  versión del paquete (`firm_version`) con `set_version` y solo acepta si la del paquete es
  **mayor** (`0x1250`: `cmp r2,r3; bhi`).
* Si el `modeType` del FDAT es `'O'` (VERSKIP) o `'U'` (USER), el handler lo admite; para `'O'`
  pone `verskip = 1` (`0x17e6`/`0x17de`) y la guarda salta la comparación de versión (`0x1246`).
* Cualquier otro `modeType` termina en datos inválidos (`0x1031`).

**Consecuencia:** en el sistema normal, un paquete USER con versión menor se rechaza **antes de
escribir nada**. `set_version` se carga al inicializar el módulo; si se cambia `dat4` después de
ese arranque hay que reiniciar (o reconectar el servicio USB) para que la guarda lo vea.

### 2.2 Guarda del actualizador (`sauu`, `UpdaterHandler::isVersionOK`)

Ya reiniciada la cámara en el actualizador (`nflasha1`), `execute_ufp.sh` llama a `sauu` (USER),
`sauu -m` (MINOR) o `sauu -s` (VERSKIP). `isVersionOK` (`0xd3d0`, Thumb) hace:

1. modo accesorio → acepta;
2. `[this+0x15]` (VERSKIP, `-s`) → acepta **cualquier** versión;
3. compara mayor/menor del paquete (`[info+0x18]`/`[+0x1c]`) con los actuales (`[+4]`/`[+8]`):
   menor → rechaza; mayor → acepta;
4. iguales: acepta con MINOR (`-m`) o si `CurrentFirmware::IsValid` es falso (no existe `comp`);
   con `comp` presente y sin `-m` → rechaza.

La versión actual la pone `CurrentFirmware` leyendo `dat4`; la del paquete, la cabecera FDAT.

**Emulación del binario real** (`tests/test_e26_r92_bajar_version.py`, Unicorn 2.1.4, matriz en
`analysis/e26-r92/guard_matrix.txt`):

| Caso | Resultado |
|---|---|
| 4.12 → 3.21, `comp` presente | **RECHAZA** |
| 3.20 → 3.21 | **ACEPTA** |
| 3.21 → 3.21, `comp` presente | RECHAZA |
| 3.21 → 3.21, sin `comp` | ACEPTA |
| 4.12 → 3.21 con VERSKIP (`-s`) | **ACEPTA** |
| 3.21 → 3.21 con MINOR (`-m`) | ACEPTA |
| 4.12 → 3.99 | RECHAZA |
| 4.12 → 4.12, `comp` presente | RECHAZA |

### 2.3 Medición previa en cámara

La sonda `scripts/fdat_guard_probe.py` (solo `CMD_CHK_GUARD`, sin escribir) midió con 3.21
instalada: **3.20 rechazada, 3.21 rechazada, 3.22 aceptada, 9.99 aceptada** («Invalid version» en
las rechazadas). Es la misma regla «estrictamente mayor» que ejecuta `sauu`; la medición es de
[la guía de recuperación](custom-fw-recovery-and-install.md) (VERIFICADO en cámara, sesión previa).

## 3. Por qué `dat4` es la palanca

### 3.1 `dat4` es escribible desde el sistema normal

En el volcado de shell del sistema normal
([`analysis/camera-dumps/senser-shell-20261020-180946/shell.txt`](../../analysis/camera-dumps/senser-shell-20261020-180946/shell.txt)):

* línea 102: `/dev/nflasha2 /setting vfat rw,sync,...` — está montado **rw**;
* líneas 27447–27451: `/setting/updater/dat4` existe, es de **2 B** y `comp` está presente.

`/` y `/usr` están en ro (`dnflasha7`, `dnflasha15`), pero `/setting` no. El shell del CFW es root
(telnet/RemoteShutter), así que puede escribir esos 2 B.

### 3.2 Sony trae la herramienta: `up.sh modver`

`up.sh` es idéntico en el sistema normal y en el actualizador (E24-01) y está en `/usr/bin`; incluye:

* `func_modver()` (líneas 118–150): `ud_datcnv.elf -e -i … -o /setting/updater/dat4 -a`, con el
  formato de 4 caracteres que exige (`test ${#_newver} -eq 4`);
* `func_verskip()` (líneas 35–41): `touch /setting/updater/mode /setting/updater/mode6`;
* el despacho `modver`/`ver` (líneas 275/284).

`ud_datcnv.elf` (sha256 `43036fba…8dc5`) se ejecutó bajo `qemu-arm` con el root extraído:

* `0320` → bytes `20 03`;
* `21 03` → `0321`.

Es decir, `up.sh modver 0320` deja `dat4 = 3.20` (3.20); `up.sh modver 0412` lo devuelve a 4.12.
El script no toca el firmware: solo el registro de versión.

### 3.3 La versión que se ve también sale de `dat4`

`libObj.so` `UpdaterWrapper::getVersion` (0x420c90) pide la información al servicio de actualización
y combina dos u16; el servicio (`UD_GET_DEFINFO`) abre `/setting/updater/dat4` (cadenas
`/setting/updater/dat4`, `UD_GET_DEFINFO can not open version file`). Por eso, tras bajar `dat4`,
el menú y `pmca info` muestran la versión baja de forma coherente hasta que se instala el paquete
(o se restaura `dat4`).

### 3.4 El camino ya implementado: `pmca-console firmware --reflash`

La versión instalada de `pmca-console` (**1.12.0**) trae el modo que hace justo esto, sin telnet:

```
$ pmca-console firmware --help
--reflash   Re-flash the same (or a lower) version in two steps: raise the image's declared
            version so the camera accepts it, then restore the genuine version over service
            mode. Needs the chip's FDAT key and the service-mode keys
--restore-version   Finish an interrupted re-flash: write the remembered genuine version back
                    to a camera left reporting 9.99
--set-version <VERSION>   Set the reported firmware version by hand (e.g. 1.10) over service mode
```

Flujo (código de `masterflai/pmca-re-reloaded`, `crates/pmca-app/src/firmware.rs`, revisado en
[G105](../gui/g105-builds-por-funcion.md) §3):

1. lee la versión instalada y reescribe la versión **declarada** del FDAT a la instalada + 1 (el
   mínimo que pasa la guarda);
2. flashea el contenido real del paquete (p. ej. 3.21) por el camino USER;
3. entra en **modo servicio** y escribe en `/setting/updater/dat4` la versión **genuina** de la
   imagen (p. ej. 3.21), guardando la pendiente en `pending-version.json`.

Si el paso 3 se corta, la cámara queda reportando la versión subida (4.13) hasta
`firmware --restore-version`, que la termina. **Medido en esta cámara** con 3.93→3.94:
`analysis/camera-dumps/20261124-inc392-swd/install-3.93-exfine.log`:

```
Re-flash mode: the image version was raised so the camera accepts it; the reported firmware
version stays unchanged.
Updating firmware: 3.93 -> 3.94
...
Restoring the genuine firmware version via service mode…
...
The camera reports its real version again: 3.93.
```

Las claves necesarias están presentes (`pmca-console keys status`: FDAT y servicio, «All key
material is present»). El caso **3.21 sobre 4.12** no se ha ejecutado, pero es el mismo flujo con
una imagen de versión menor; el propio `--help` lo anuncia como «same (or a lower) version».

Comando y recuperación:

```
pmca-console firmware <paquete>.dat --flash --confirm --reflash
pmca-console firmware --restore-version      # si el modo servicio falló
pmca-console firmware --set-version 3.21     # ajuste manual del reportado
```

## 4. Mecanismo A — reescribir `dat4` a mano e instalar en USER (alternativa si no hay `--reflash`)

**Requisitos:** cámara con CFW/root (telnet), `/setting` rw, batería > 50 %, cable directo, paquete
con la misma modelo/región (`0x41030035`, región 0) y versión **mayor que el `dat4` falso**.

Procedimiento (para bajar de 4.12/4.11 a 3.21; sirve igual para un CFW 3.9x):

1. En la cámara: `up.sh modver 0320` (o el valor inmediatamente inferior al paquete; p. ej. `0320`
   para instalar 3.21, `0392` para instalar 3.93). Verificar:
   `ud_datcnv.elf -d -i /setting/updater/dat4 -o /tmp/v -a && cat /tmp/v` → `0320`.
2. Entrar al actualizador **saltando la guarda del sistema normal**, que cachea `set_version` en
   `udtr_ufp_init`: `up.sh user` (crea `mode`+`mode1` y llama a `ud_send_lsi.elf 2`; la cámara
   reinicia al actualizador). Es el mismo camino que usa PMCA para `switchMode`, pero ejecutado a
   mano después de cambiar `dat4`. Si se prefiere el camino normal, reiniciar en frío y comprobar
   que `pmca` no diga `Invalid version`; una reanudación desde la WBI puede conservar el
   `set_version` viejo.
3. En el PC, con la cámara ya en modo actualizador:
   `pmca-console firmware -f <paquete>.dat` (PMCA detecta `SonyUpdaterDevice`, hace `checkGuard`
   contra el `sauu` del actualizador y escribe). Debe imprimir `Updating from version 3.20 to
   version 3.21`; si no, abortar antes de «Writing firmware».
4. El actualizador instala en USER (`sauu` ya aceptó 3.21 > 3.20): no reescribe la tabla de
   particiones y no formatea `nflasha24`.
5. Al terminar, `CompleteUpdate` escribe `dat4 = 3.21`; el menú y `pmca` muestran 3.21.

**Si se aborta** antes de instalar, la cámara sigue con el firmware 4.12 pero reporta 3.20; se
restaura con `up.sh modver 0412` y reinicio. No hay cambio de firmware.

**Riesgos:** el paquete 3.21 reemplaza `/usr` (se pierden los parches del CFW), invalida la WBI del
4.12 con `ud_wbi_drop` y escribe la `nflasha5` del 3.21 (el paquete oficial la incluye, 42 MB). Es
una vuelta a stock, no un cambio de número cosmético. La región/modelo no se tocan.

## 5. Mecanismo B — VERSKIP (sin root; más invasivo, no probado)

La cabecera FDAT tiene `modeType` en el offset **0x10** (`'U'` USER, `'O'` VERSKIP, `'M'` MINOR,
`'P'` PRODUCT). El guard del sistema normal acepta `'O'` y pone `verskip = 1`; entonces
`switchMode` ejecuta `up.sh ver` (no `up.sh user`), que crea `mode` + `mode6` y reinicia. En el
actualizador, `execute_ufp.sh` ve `cur_mode = 6` y ejecuta `sauu -s`, que acepta **cualquier**
versión. También se puede disparar desde root con `up.sh ver`, sin parchear el paquete.

Para fabricar el paquete: partir del FDAT **descifrado**, poner `modeType='O'` en el byte `0x10`,
recalcular el CRC32 de los bytes `12..0x200` (cabecera de `0x200` B) en el offset 8, y volver a
cifrar el contenedor. `fwtool` ya tiene las rutinas (`FdatHeader`, `_calcCrc`, `encryptFdat`), pero
`readFdat`/`writeFdat` solo aceptan `'U'`: hay que parchear después de `writeFdat` y antes de
cifrar. La constante existe: `updateModeVerskip = b'O'` en
[`fwtool/sony/fdat.py`](../../references/fwtool/fwtool/sony/fdat.py).

**Por qué no es la primera opción:** VERSKIP no es el camino USER. En el cuerpo del paquete:

* `us_mkfs.sh` ejecuta `edisx.elf /dev/nflasha partinf.conf` (reescribe la tabla de particiones) y
  `uc_mkfs.elf -m full` (formatea completo, no solo la app);
* `endupdate.sh` ejecuta `ud_fsys_format.elf /dev/nflasha24` (User Storage), que en el
  `partinf.conf` del 3.21 mide **0 B**; R38 ya avisó de un posible error 48;
* `us_crc32sum_appli.sh` restaura `dat2/3/4` y vuelve a crear `mode` + `mode6` a mitad del proceso.

No se ha probado en cámara. Es la vía si no hay root o si el USER falla, no la recomendada.

## 6. Cabeceras reales (modelo/región y versión)

| Paquete | FDAT | `modeType` | `luwFlag` | Versión | Modelo | Región |
|---|---|---|---|---|---|---|
| Oficial 3.21 | offset `0x8c`, 212 987 904 B | `U` | `N` | **3.21** | `0x41030035` | 0 |
| CFW 4.12 | offset `0x8c`, 213 554 176 B | `U` | `N` | **4.12** | `0x41030035` | 0 |

El 3.21 oficial es, por tanto, un descenso directo desde 4.12/4.11: mismo modelo y región, versión
menor, `modeType` USER. No pasa las guardas tal cual; sí tras el paso A.

## 7. Lo que **no** funciona

* Poner una versión menor en el FDAT y usar el camino USER normal: **rechazado** por la guarda del
  sistema normal y por `sauu` (medido y emulado).
* Cámara stock sin root **ni claves de servicio**: no hay forma de escribir `dat4` ni `mode6` con
  los comandos normales; el primer CFW debe tener versión mayor. Con `--reflash` y las claves
  (mecanismo C) sí se puede; sin claves, la única vía es el `modeType='O'` del mecanismo B (no
  probada).
* Después de instalar 9.99 no hay versión BCD mayor: el formato de `fwtool` es `^(\d)\.(\d{2})$`
  (un dígito y dos dígitos hexadecimales), así que 9.99 es el techo. Para volver a instalar algo
  después hay que bajar `dat4`, usar `--reflash`/`--set-version` o VERSKIP.

## 8. Evidencia reproducible

* `python -m pytest -q tests/test_e26_r92_bajar_version.py` → **11 passed**.
  Incluye la matriz de `sauu` con el binario real, la lectura de `dat4` y el modo `'O'` de
  `libupdaterufp`, el `up.sh modver`/`ver`, y la ida y vuelta de `ud_datcnv` con `qemu-arm`.
* `python -m pytest -q tests/test_e26_r38_guard_updater.py tests/test_e26_r39_estatico_profundo.py
  tests/test_e26_r26_updater_mode.py` → **17 passed**.
* `analysis/e26-r92/guard_matrix.txt` — salida de la emulación.
* `analysis/e26-r92/headers.txt` — cabeceras 3.21 y 4.12, offsets y constantes.
* `analysis/e26-r92/ud_datcnv.txt` — `0320` ↔ `20 03` y `21 03` ↔ `0321`.
* `analysis/camera-dumps/senser-shell-20261020-180946/shell.txt:102,27447-27451` — `/setting` rw y
  `dat4` de 2 B.
* `pmca-console firmware --help` — `--reflash` («same (or a lower) version», sube la declarada y
  restaura la genuina por modo servicio), `--restore-version`, `--set-version`; `pmca-console keys
  status` — FDAT y servicio presentes.
* `analysis/camera-dumps/20261124-inc392-swd/install-3.93-exfine.log` — `--reflash` medido:
  «image version was raised… 3.93 -> 3.94», «Restoring the genuine firmware version…», «real
  version again: 3.93»; el primer intento dejó la versión subida y `--restore-version` la cerró.
* [G105](../gui/g105-builds-por-funcion.md) §3/§5 — revisión del código de
  `masterflai/pmca-re-reloaded` y uso de `--reflash`/`--restore-version` en esta cámara.
* `docs/capture/e26-r38-guard-y-entrada-updater.md` §1–§3 — guarda, `dat4`/`comp` y
  `CompleteUpdate`.
* `docs/capture/custom-fw-recovery-and-install.md` — medición 3.20/3.21 rechazadas, 3.22/9.99
  aceptadas.

## 9. Límites

* **No se ha tocado la cámara**: ni `up.sh modver`, ni `pmca`, ni un paquete VERSKIP. El mecanismo A
  está verificado en código, en el script de Sony, en la conversión de `dat4` y en la emulación de
  la guarda; falta la prueba física.
* `--reflash` está **medido en esta cámara para 3.93↔3.94** (misma versión): sube a 3.94, flashea y
  restaura 3.93. El caso **3.21 sobre 4.12 (versión menor)** no se ha ejecutado; el `--help` y el
  código lo anuncian, pero es una inferencia fuerte, no una medida.
* Si el modo servicio no aparece tras el flash, la cámara queda reportando la versión subida
  (4.13); `--restore-version` la cierra. Está medido en el log de 3.93: el primer intento falló y
  el segundo restauró 3.93.
* El guard del sistema normal se ha leído en estático; no se ha emulado su función completa. La
  regla «paquete > `dat4`» se apoya en el desensamblado (`0x1250`) y en la medición previa con
  `fdat_guard_probe.py`.
* Que `udtr_ufp_init` se ejecute al arrancar o al conectar USB no está medido; el procedimiento
  pide reiniciar, que cubre ambos casos.
* El mecanismo B (VERSKIP) no se ha probado; el aviso del `nflasha24` de 0 B es una inferencia de
  R38, no una medida.
* La versión de la cámara ahora mismo (4.11/4.12) y el `dat4` real no se han vuelto a leer; el
  estado de `STATE` dice 4.12. La conclusión no depende de 4.11 vs 4.12: ambas son mayores que 3.21.

## 10. Recomendación

* Si el objetivo es **volver al 3.21 oficial**: `pmca-console firmware <3.21.dat> --flash --confirm
  --reflash` (mecanismo C). Sube la versión declarada a 4.13, instala el contenido 3.21 y restaura
  `dat4 = 3.21` por modo servicio; si el modo servicio falla, `firmware --restore-version` lo
  termina. Es el camino con menos pasos y el único ya medido en esta cámara para el flujo
  subir→flashear→restaurar (3.93↔3.94). Si no hay claves de servicio, mecanismo A.
* Si el objetivo es **un CFW antiguo** (3.93, 4.05…): no hace falta bajar nada; se puede construir
  el mismo CFW con `--version` mayor que la instalada e instalarlo. Si se quiere que la cámara
  **reporte** la versión antigua, usar `--reflash` (o A) con el paquete de esa versión.
* **No usar VERSKIP** salvo que no haya root ni claves: reescribe la tabla de particiones y
  formatea completo, y no está probado en esta cámara.
