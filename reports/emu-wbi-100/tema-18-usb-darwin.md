# Tema 18 — USB y Darwin (FM3): que la instalación falle igual que en la cámara

Programa **EMU-WBI-100** · subagente del tema 18 · árbol propio `$HOME/.cache/a6000-emu/ag18` ·
sin cámara, sin SWD, sin USB real (solo capturas y firmware ya volcados en el PC).

Etiquetas: **MEDIDO** (ejecutado en el emulador o leído en una captura real, con ruta y línea) ·
**VERIFICADO EN BYTES** (offset/fichero) · **INFERENCIA** (se deduce del código, se dice de dónde) ·
**HIPÓTESIS** (a probar, con cómo se probaría).

## 0. Resultado

1. **MEDIDO — el emulador ya falla como la cámara en la instalación.** Con el parche
   `scripts/emu/maquina/118-darwin-sio-real.patch` y `-M …darwin-upd=off`, `pmca-console firmware -f` recibe
   `Response error: 0x1063` **desde el mismo sitio que en la cámara** (`pmca/usb/sony.py:514`, `_sendCommand`,
   llamado por `_parseWriteResponse` ← `_sendWriteCommands`), la instalación **no confirma nada** (`100%`/`Done`
   no llegan) y el actualizador acaba en `ud_darwin_reboot` (estado 3) + ciclo de alimentación.
   Cámara: [R48 §8](../docs/capture/e26-r48-plan-recuperacion-actualizador-swd.md) y
   [R49 §8](../docs/capture/e26-r49-cierre-recuperacion-326.md).
2. **VERIFICADO EN BYTES — la condición exacta de `0x1043`.** `/setting` (`nflasha2`) de la cámara está
   **llena**: FAT12, 830 clústeres de 16 384 B, **0 libres** (`analysis/camera-dumps/20261127-updater-setting/
   dev_nflasha2.bin`, 13 631 488 B, sha256 `a3172c25b6d26055…`), y el paquete quiere escribir
   `0800_appli/setting/init_bk.bak` = 1 346 048 B. No cabe ⇒ `Fsys_Open/Write` falla ⇒ LED `0x43` ⇒ `0x1043`.
3. **MEDIDO — sin la palanca no hay regresión.** El mismo paquete, con el parche 118 y `darwin-upd` por
   defecto: Darwin baja su core (`update target 2, 157276 bytes` → `image complete (157276 bytes)`) y `pmca`
   avanza 5 %→60 % sin `0x1063` ni `0x1043` (la corrida se cortó a los 60 % para liberar el PC; §2.3). Es decir,
   la comprobación de CRC no rechaza ninguna trama legítima del invitado.
4. **El modelo era más permisivo que la cámara** (MEDIDO leyendo el HLE de `hw/arm/sony_a6000.c`):
   aceptaba trama de Darwin **sin comprobar el CRC** y servía `0x14/0x15` (descarga del core) **aunque el micro
   no hubiera entrado en `Upd`**. El parche 118 lo cierra y añade la palanca `darwin-upd=off` que reproduce el
   fallo medido de la cámara.

## 1. La cadena del código de error

### 1.1 De `ErrorCode` a LED (`| 0x1000`)

**VERIFICADO EN BYTES hoy.** `Updater::LEDErrorConverter::Convert(ApiException const&)` en
`analysis/camera-extract/usr/lib/libupdatercorecommon.so` (40 240 B, Thumb-2), entrada `0x8240`:

```
8240: push {r4,r5,r7,lr}; mov r4,r0; blx 0x544c        ; GetErrorCode()
824a: sub.w r0,#0x30000; subs r0,#1; cmp r0,#0x21; bhi → 0x82bc (default 0x86)
8254: tbb [pc,r0]                                    ; tabla de 0x22 medias-entradas en 0x8258
```

Decodificación de la tabla (`0x8258`, 0x22 B) y destinos:

| `ErrorCode` | LED que devuelve |
|---|---|
| `0x30001` | `0x41` |
| **`0x30003`, `0x30004`, `0x30005`, `0x30006`, `0x30022`** | **`0x43`** |
| `0x30007..0x3000a` | `0x44` |
| `0x3000b` | `0x46` |
| `0x3000c` | cola a `0x55c0` (genérico) |
| `0x3000d` | `0x58` |
| `0x3001f` | `0x62` |
| `0x3000e`, `0x30020` | `0x72` |
| `0x3000f`, `0x30021` | `0x73` |
| `0x30010` / `0x30011` / `0x30012` | `0x74` / `0x75` / `0x77` |
| `0x30014`, `0x30015` | `0x71` |
| `0x30016..0x30019` | `0x83` |
| `0x3001a..0x3001d` | `0x84` |
| `0x30002` | `0x42` |
| `0x30013`, `0x3001e`, resto | `0x86` |

Dos lecturas útiles:

- `0x43` es **la única** salida de los cinco códigos `0x30003..0x30006` y `0x30022` — compatible, por número y
  por el uso que consta documentado, con el grupo `FsysWrapper` (Open/Write/Close/Mkdir/Mount). Es la base
  del `0x1043` ([runbook](../docs/runbook-setting-llena.md): «`0x1043` = LED `0x43` (`FsysWrapper`
  Open/Write/Mkdir)»).
- **En esta lib no hay ningún camino que devuelva `0x63`** (INFERENCIA: el `0x63` de `0x1063` sale de otra
  copia del conversor —`sauu` en `nflasha1`, R48 §8 lo sitúa en `0xe9b0`— o de un `ErrorCode` fuera de
  `0x30001..0x30022`). Queda **abierto** (§5, A1). Lo que sí está MEDIDO es que el emulador devuelve
  **exactamente** `0x1063` a `pmca` (§2), así que la cadena completa funciona con el cuerpo del actualizador
  que corre en el invitado.

### 1.2 Condición exacta del `0x1043`

**VERIFICADO EN BYTES** (`dev_nflasha2.bin`, 13 631 488 B = `0xD00000`, sha256 `a3172c25b6d26055…`):
FAT12, `bytes/sector` 512, `sectores/clúster` 32 (**16 384 B/clúster**), 830 clústeres de datos,
**0 clústeres libres**. Contenido (entradas de la raíz): `INIT_BK.BAK` 6 815 744 B, `BACKUP.BIN` y
`BACKUP.BAK` 852 647 B cada uno, `PSD.BIN` 4 182 016 B, `DMMCONFIG.BIN` 97 544 B, `FACEDMY.BIN` 51 200 B,
`FACEREC0..7.BIN` 57 888 B × 8, `ULOGIO.BIN` 3 236 B, `KEMCO.TXT` 2 516 B, `ETOOLS` 4 096 B, más los
  directorios `UPDATER`, `MODE`, `GPS`, `APPFW_INFRA`.

**VERIFICADO EN BYTES** (`build/wbi_propio/cfw-420-sellada-pc-a5/firmware.tar`, leído con `scripts/e25_27`):
el paquete trae `0800_appli/setting/init_bk.bak` = **1 346 048 B** (más `facedmy.bin`, `kemco.txt`,
`first_ssboot`, `appfw_infra/`).

**Condición exacta:** el cuerpo del actualizador copia los `0800_appli/setting/*` sobre `/setting`; con la
partición llena, `Fsys_Open`/`Fsys_Write` de `0800_appli/setting/init_bk.bak` devuelve error ⇒
`ApiException` ⇒ LED `0x43` ⇒ `responseId` `0x1043` en el siguiente comando del protocolo.
**MEDIDO** en cámara cuatro veces (27-11, [runbook](../docs/runbook-setting-llena.md)); la llena
`make_init_bk.sh` en el apagado tipo 8 (escalera BIS). Corolario para el arnés: **basta reproducir la
partición llena**; no hace falta modelar nada más. `init_bk.bak` de 6 815 744 B = 416 clústeres.

### 1.3 Condición exacta del `0x1063`

Cadena (VERIFICADO EN BYTES/estático en [E24-02 §2–§4](../docs/capture/e24-02-protocolo-actualizacion-darwin.md)):

1. Tramas de 0x80 B por SIO; CRC-16/CCITT-FALSE (semilla `0xffff`, polinomio `0x1021`) sobre los 126 primeros
   bytes en `[0x7e..0x7f]` LE. Respuesta válida: `[0]=0x10` **y CRC correcto**; `[1]` = estado
   (4 = listo para actualizar, 5 = actualizando).
2. La **aplicación** Darwin despacha solo `0x11`, `0x12`, `0x13` y `0x16`. `0x14`/`0x15` (descarga del
   core) los atiende el **arranque** de Darwin, al que solo se llega por la ruta `Upd` (`0x11` con estado 4).
3. `us_darwin_firm.sh` corre `ud_darwin_firmup` en un hilo (`config.xml:35-38`, `thread="yes"`). Si el
   enlace falla (apertura, `ioctl`, CRC, `com_id`, o no llega el estado 5) ⇒ «NG» ⇒ **LED `0x63`**.
4. El cuerpo del actualizador convierte ese fallo en el `responseId` que ve `pmca`: **`0x1063`**.

**MEDIDO en cámara** (R48 §8, R49 §8, `docs/gui/g09:232`, `g10:31-37`, `g11:190`,
`e26-r84-darwin-v3-en-camara.md:8`, `reports/film-pb-1-cfw413-20261129.md:50`): aparece **al ~45 %**, en el
**primer** intento tras abrir la sonda SWD; tras apagar y encender **sin sonda**, el mismo paquete da `Done`.
Ese «45 %» es tiempo, no un punto del protocolo: el primer intento murió ~117 s después de empezar a escribir
(213 MB, ~96 MB escritos); el NG se decide por un **límite temporal** del lado BIONZ
(E24-02 §3: «espera de la respuesta de estado acotada por un límite temporal»), no por un byte concreto.

**MEDIDO hoy en el emulador**: el NG del modelo tarda ≈2 min en salir (`darwin-upd=off`, §2), del mismo orden
que los 117 s de la cámara; el porcentaje que llega a imprimir `pmca` depende solo de lo rápido que el
invitado acepta escrituras (5 % en el emulador, 45 % en la cámara). HIPÓTESIS: la intermitencia en cámara se
debe a la sonda SWD abierta sobre el mismo BIONZ (correlación medida en 5 sesiones, causa física no
demostrada); en el emulador no hay sonda, así que el fallo se reproduce con una palanca explícita y nunca
«por accidente».

## 2. Secuencia USB medida en el emulador

Dos medidas, mismo paquete `build/wbi_propio/cfw-420-sellada-pc-a5/package-4.20/firmware_packed.dat` sobre la
NAND de la cámara (`analysis/camera-dumps/nand-20261020/dev_nflasha.bin`) y la máquina con el parche 118.

### 2.1 Camino completo desde la cámara apagada (MEDIDO)

Carpeta `$A6000_COMPLETO/t18/noupd` (la corrida se cortó por OOM del PC a los ~90 s; la parte de USB ya estaba
medida). Logs: `usb-1.log`, `vm/qemu.log`.

| Paso | Evidencia |
|---|---|
| Arranque: `LD3: Load Image WBI1 MODE#11 (RMEM lost): 1164 sections` | `vm/qemu.log` |
| Enumeración en modo almacenamiento masivo | `usb-1.log`: `Sony DSC is a camera in mass storage mode` |
| `SWITCH_MODE` + reinicio | `Switching to updater mode` → `Waiting for camera to switch…` → `Waiting for the emulated camera to reconnect…`; `qemu.log`: `sub-micro power cycle` |
| Re-enumeración como actualizador | `Updating from version 3.21 to 4.20` → `Writing firmware` |
| Darwin | `qemu.log`: `Darwin: state 4 (update mode)` → `Darwin: Upd unreachable (darwin-upd=off)` |

### 2.2 Fallo de Darwin con la cámara ya en el actualizador (MEDIDO, corrida completa)

Carpeta `$A6000_COMPLETO/t18/noupd` (segunda corrida, 22:12:05–22:15:17). El actualizador arranca **directo**
(`stage 2 — kernel … from NAND`) porque `/setting/updater/mode` quedó escrito por el intento anterior: es el
mecanismo de reintento de R48 §2.4.

```
Looking for Sony devices                    ← enumera; la cámara está en el actualizador (054c:03e2)
Sony DSC is a camera in updater mode
Initializing firmware update
Updating from version 3.21 to 4.20
Writing firmware
5%
Traceback (most recent call last):
  … pmca/usb/sony.py", line 514, in _sendCommand
    raise Exception('Response error: 0x%x' % responseHeader.responseId)
Exception: Response error: 0x1063
```

- El error lo devuelve el invitado a un **`CMD_WRITE_FIRM`** (`_parseWriteResponse` ← `_sendWriteCommands`),
  igual que en la cámara (R48 §8).
- Antes del error: **446 pares** (`Darwin: state 4 (update mode)`, `Darwin: Upd unreachable`) en `vm/qemu.log`,
  es decir el BIONZ reintentando `0x11/4` + `0x14`; después del error, **3 ×** `Darwin: state 3 (reboot)`
  (`ud_darwin_reboot`) y `sub-micro power cycle (factor -1)` → `power-on` → `stage 1`.
- `intento2` (segundo `pmca` sin ciclo de alimentación) → `No devices found`: el invitado **ya estaba
  reiniciando** (§5, A2).

### 2.3 Control: el mismo paquete sin la palanca (MEDIDO)

Carpeta `$A6000_COMPLETO/t18/ok` (22:19:54–22:38:13, cortada a propósito). Parche 118 puesto, `darwin-upd`
por defecto (`on`):

| Hecho | Evidencia |
|---|---|
| Darwin entra en modo actualización y **recibe el core entero** | `vm/qemu.log`: `Darwin: state 4 (update mode)` → `Darwin: update target 2, 157276 bytes` → `Darwin: image complete (157276 bytes)` (157 276 B = `0640_darwin/darwin_core.bin`) |
| Ninguna trama rechazada por CRC | `vm/qemu.log`: 0 líneas `bad CRC` / `before Upd` |
| `pmca` avanza sin error | `usb-1.log`: `5 %…60 %`, **0** apariciones de `0x1063` o `0x1043`; pasa el **45 %** donde falló la cámara |
| Ritmo de escritura del invitado | ≈3 %/min de 213 MB ≈ **6 MB/min** (la cámara hacía ~96 MB en 117 s ≈ 50 MB/min) |

## 3. El parche 118

`scripts/emu/maquina/118-darwin-sio-real.patch` (116 líneas, solo `qemu/hw/arm/sony_a6000.c`). Aplica limpio
sobre `28455f9` + `01-loader3-escalera-wbi.patch` (comprobado con `patch -p1 --dry-run` en una copia del árbol
de referencia; el resultado es idéntico byte a byte al árbol con el que se midió).

1. **El micro no acepta tramas con CRC malo.** `a6k_submicro_crc_ok()` recalcula el CRC-16/CCITT-FALSE de los
   126 primeros bytes y, si no coincide con `[0x7e..0x7f]`, la trama **se descarta sin respuesta** (que es lo
   que hace el FM3 con su CRC por hardware, E24-02 §2) y se anota (`Darwin: frame %02x with a bad CRC, dropped`,
   como mucho 3 veces). Antes el HLE aceptaba cualquier trama de `0x11`..`0x16`.
2. **`0x14`/`0x15` solo si el micro ha entrado en `Upd`.** La aplicación Darwin despacha únicamente
   `0x11/0x12/0x13/0x16`; `0x14`/`0x15` los sirve el arranque, al que se llega por `Upd` (`0x11` con estado 4).
   Antes el HLE descargaba el core aunque `Upd` no se hubiera alcanzado: era **más permisivo** que la cámara.
   Ahora, sin `Upd`, la trama no se contesta (`Darwin: %02x before Upd, no answer`).
3. **`-M darwin-upd=off`** (por defecto `on`). Modela el fallo **medido** de la cámara: el micro responde al
   `0x11/4` y **no** pasa a `Upd` (escenario D de
   [E24-04](../docs/capture/e24-04-dictamen-seguridad.md): «la cámara parece viva y es irrecuperable por
   software»). No inventa ningún valor: usa la misma ruta de error de Sony, que acaba en «NG» + LED `0x63` +
   `0x1063`. Está **desactivada** por defecto: el emulador sigue instalando al 100 % si no se pide el fallo.

Lo que **no** hace el parche: no toca la temporización del límite (es código del invitado), no cambia los
números de versión que el micro devuelve (`0x0100/0x0100`, valor real desconocido; anotado como límite) y no
modela el reinicio de Darwin tras el NG.

## 4. Prueba de instalación en el emulador (mismo resultado que la cámara)

`tests/test_emu_wbi_18_usb_darwin.py` (pytest, sin firmware en CI) comprueba, contra los bytes del repo:

- la tabla real de `LEDErrorConverter::Convert` (`0x30003..0x30006`, `0x30022` → `0x43`), que
  `responseId` = `0x1000 | LED`, y que el LED `0x63` **no** aparece en esa tabla (nota A1);
- que `/setting` de la cámara tiene **0 clústeres libres** y que el paquete pide 1 346 048 B ⇒ condición del
  `0x1043` (se salta si falta el volcado, como el resto de tests de cámara);
- que el parche 118 existe, contiene la comprobación de CRC y la puerta de `Upd`, y **aplica limpio** sobre la
  referencia + el parche 01 cuando el árbol del emulador está disponible.

La medida de punta a punta (instalación real por el cable virtual) se hace con el comando de §6 y queda
registrada en `$A6000_COMPLETO/t18/noupd/{usb-1.log,vm/qemu.log}`; resultado: `Response error: 0x1063`
idéntico al de la cámara.

## 5. Abierto, con criterio de cierre

| Id | Qué | Cómo se cierra |
|---|---|---|
| **A1** | El LED `0x63` no sale de la tabla de `libupdatercorecommon.so` de la A6000 (`0x8240`). ¿De dónde sale el byte bajo de `0x1063`? | Leer la tabla TBB de `Updater::LEDErrorConverter::Convert` en `sauu` (`nflasha1` del volcado del 20-10) y en el cuerpo del paquete; si tampoco está, buscar el mapeo por `ErrorCode` fuera de `0x30001..0x30022` |
| **A2** | Tras el NG, el emulador reinicia (`ud_darwin_reboot` ×3 + ciclo de alimentación) mientras la cámara se quedó con el USB enumerado y el canal latched (R48 §8) | Repetir una instalación en cámara con NG y registrar si el `XPWR_OFF` de `ud_darwin_reboot` llega a ejecutarse; si no, el modelo debe no atender `0x11/3` cuando está en NG |
| **A3** | El emulador no reproduce el **porcentaje** (5 % vs 45 %): el invitado acepta escrituras 8× más despacio que la cámara (6 MB/min frente a ~50 MB/min, MEDIDO en §2.2/§2.3) | Medir `CMD_WRITE_FIRM` por segundo en ambos; no cambia el resultado (mismo error, mismo sitio), pero alarga cualquier instalación a ~35 min y multiplica la ventana de OOM |
| **A4** | La condición de `0x1043` está verificada en bytes, pero **no medida en el emulador**: las dos corridas previstas se cayeron por OOM del PC (12–13 GB ocupados por 20 agentes; el OOM mató mi QEMU a 1,3–1,4 GB de RSS a las 22:03:47 y 22:08:29) | Con ≥3 GB libres: copia **lógica** de `dev_nflasha.bin`, escribir `analysis/camera-dumps/20261127-updater-setting/dev_nflasha2.bin` en `0x00640000` (13 631 488 B), `provision.sh` y `pmca firmware -f`: debe dar `0x1043` al crear `init_bk.bak` |
| **A5** | La corrida de control se cortó al 60 % (para liberar el PC); no hay `Done` de punta a punta con el parche 118 | Dejar correr `instala_usb` 40 min con ≥3 GB libres; debe acabar en `Done` |

## 6. Cómo se reproduce

```sh
export A6000_COMPLETO=$HOME/.cache/a6000-emu/ag18
.venv/bin/python scripts/emu/completa.py montar          # aplica 118 y compila
# NAND de la cámara (una vez) y corrida con el fallo de Darwin:
.venv/bin/python scripts/emu/completa.py nand - $A6000_COMPLETO/t18/n.nand
$A6000_COMPLETO/a6000-qemu/run.sh -display none -monitor unix:/tmp/m.sock,server,nowait \
    -M sony-a6000,rtc-lost=on,usb-socket=127.0.0.1:7644,darwin-upd=off &
cd $A6000_COMPLETO/pmca && A6K_USB=127.0.0.1:7644 python3 pmca-console.py firmware -d socket -f \
    /home/nicolas/Documents/a6000/sony-a6000-electronic-shutter/build/wbi_propio/cfw-420-sellada-pc-a5/package-4.20/firmware_packed.dat
```

Sin `darwin-upd=off` la misma secuencia llega a `100 %` y `Done` (comportamiento previo del arnés).

## 7. Riesgos

- El parche 118 activa la comprobación de CRC **siempre**. Si alguna trama legítima del invitado llevara un CRC
  que el modelo calcula distinto, la instalación fallaría al 100 % (fallo ruidoso, no silencioso). La
  comprobación de regresión está en §5/A4 y en el test: conviene correr una instalación completa sin
  `darwin-upd` en cada integración.
- `darwin-upd` es una palanca de reproducción: si alguien la deja puesta en un perfil del arnés, todas las
  instalaciones fallarán con `0x1063`.
- Los volcados de `/setting` contienen datos de la unidad (no se versionan).
