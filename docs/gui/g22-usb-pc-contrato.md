# G22 fila 12 — contrato offline de la conexión a PC (almacenamiento masivo / MTP)

**Estado de la fila: NO en el arnés.** Esta tanda es **solo estática**: no se ha ejecutado
firmware, QEMU ni cámara. Lo que hay aquí es lo que los bytes del firmware 3.21 prueban y
un comprobador que lo vuelve a medir sin arrancar nada. **No hay IGUAL, ni MEDIDO en
pantalla, ni soporte USB construido.**

## 1. Qué existe (VERIFICADO en bytes)

Todo sobre `firmware/extracted/fw321/…/dev/nflasha15_unpacked_unpacked` (fw 3.21). En estos
`.so`, `.text` y `.rodata` cumplen VA == offset, así que las direcciones son también
desplazamientos en el fichero.

| Pieza | Dónde | Evidencia |
|---|---|---|
| Registro de las cuatro vistas | `lib/viewUnified2.so` | `view/USBAUTO` `0x39752d`, `view/USBMASSSTORAGE` `0x39753a`, `view/USBMTP` `0x39754e`, `view/USBREMOTEPC` `0x39755a` |
| Nombre de biblioteca y entrada de cada vista | idem | `viewUsbMassStorage.so` `0x3a27bb` + `ViewUsbMassStorageToInstance` `0x3a27d1` (y los pares de Auto/MTP/RemotePc en `0x3a2796`…`0x3a2824`) |
| Implementación real | `lib/viewUnified6.so` **.dynsym** | `ViewUsbAutoToInstance` `0x14a83`, `ViewUsbMTPToInstance` `0x16e4b`, `ViewUsbMassStorageToInstance` `0x18b53`, `ViewUsbRemotePcToInstance` `0x1a0ff`; las cuatro `FUNC` de **36 B** |
| Selección de la vista | `lib/viewUnified2.so` `.text` | `DefRootView::ActionOpenUSB` = `0x172cad` (Thumb): `mov r4,r0` / `bl 0x172c80` / `subs r0,#1` / `cmp r0,#3` / `bhi` / `tbb` con **cuatro** ramas que cargan los cuatro nombres (`0x172ccc`, `0x172cde`, `0x172cf0`, `0x172d02`) y llaman `[vtable+0x10]` |
| Condición: qué byte decide | idem | el lector `0x172c80` hace `ldr r0,=0x0107001F; …; blx <getter>` y devuelve un byte; ese literal está en `0x172ca8`. Es una propiedad de **Backup `0x107001F`** (misma familia que `0x1070210`/`0x1070212` documentadas) |
| Registro de la acción | `lib/viewUnified2.so` `.data.rel.ro` | bloque de `0x28` B en `0x4510d0`: nombre `N11DefRootView13ActionOpenUSBE` (`0x4510d4`→cadena `0x39750d`), auto-puntero `0x4510d0` y tres punteros de código `0x172c49` / `0x172c6d` / `0x172cad` (chequeo / preparación / ejecución: **INFERENCIA** por el patrón de los demás registros) |
| Ajustes de la UI | `lib/viewUnified2.so` `.dynsym` (importados, `st_value 0`) | `cmnViewSettingNodeRootSetupUSBConnection`, `cmnViewSettingNodeRootUSBSupply`, `cmnViewSettingNodeRootSetupUSBLunSetting`; además `CmnViewNoHdmi::enterConcurrentHdmiUsbMode` y `ScalarView::isUSBDLmode` |
| Lado MPR | `lib/libObj.so` | `MprIf::USBEntry` `_ZN5MprIf8USBEntryEm`, `USBExit` `_ZN5MprIf7USBExitEm`, `USBHostEntry` `_ZN5MprIf12USBHostEntryEm` |
| Modelos | `lib/libObj.so` | `ModelUsbAuto/Mass/Mtp/Power/Host/LiveView/AppDownload…ToInstance` y los nombres `modelUsbMass.so` (`0xcbcdbb`), `modelUsbMtp.so`, `modelUsbAuto.so` |
| Interfaz de PC | `lib/libObj.so` | `libUsbControl.so` `0x34893` (nombre de biblioteca, no hay fichero en `lib/`) |

## 2. Estados (layouts) de cada vista (VERIFICADO, nombres RTTI en `viewUnified6.so`)

| Vista | Clases `LG_<vista>::LayoutST_*` |
|---|---|
| `viewUsbMassStorage` | `CHK_DEVICE`, `CONNECTING`, `CONNECTED_MASS`, `PMH_USB`, `USB_SUPPLY_DIALOG` |
| `viewUsbMTP` | las anteriores **+ `CONNECTED_MTP`** (`CHK_DEVICE`, `CONNECTING`, `CONNECTED_MASS`, `CONNECTED_MTP`, `PMH_USB`, `USB_SUPPLY_DIALOG`) |
| `viewUsbAuto` | `CHK_DEVICE`, `CONNECTING`, `CONNECTING_MASS`, `CONNECTING_MTP`, `CONNECTED_MASS`, `CONNECTED_MTP`, `PMH_USB`, `USB_SUPPLY_DIALOG` |
| `viewUsbRemotePc` | `CONNECTING`, `TIMEOUT` (más `layout_CMN_M_REMOTE_USB_CONNECTING`) |

Que `viewUsbMassStorage` **no** tenga `LayoutST_CONNECTED_MTP` y `viewUsbAuto` sí tenga
`CONNECTING_MASS`/`CONNECTING_MTP` es la prueba de que las cuatro vistas no son alias: cada
una tiene su juego de pantallas. Los estados son los nombres de las clases de layout; **su
valor numérico no se ha localizado** (no hay tabla de estados en `.rodata`).

## 3. Condición para abrirlas (lo que se puede afirmar hoy)

1. `DefRootView::ActionOpenUSB` lee **Backup `0x107001F`** y solo abre si el valor está en
   **1..4**, una vista por valor, en el orden del registro (Auto, Mass Storage, MTP, Remote
   PC). La correspondencia valor→vista es **INFERENCIA**: el orden del `tbb` y el orden de
   los nombres coincide con el del menú «Conexión USB» de la cámara, pero no se ha leído el
   `CautionConfig`/`uxc` que fija las etiquetas.
2. **Los nombres de biblioteca del registro no existen en disco** (`viewUsbMassStorage.so`,
   `viewUsbMTP.so`, `viewUsbAuto.so`, `viewUsbRemotePc.so`, `modelUsb*.so`: ninguno está en
   `lib/`). Las cuatro entradas sí están exportadas por `viewUnified6.so`. Que no haya fichero y sí
   símbolo **no demuestra por sí solo** el mecanismo de carga en ejecución: **INFERENCIA**
   (resolución por símbolo entre módulos ya cargados, no `dlopen` de un fichero).
3. **Quién dispara la acción (VERIFICADO en bytes, corrige lo que decía antes esta ficha).**
   El árbol raíz la registra con el **id 3**: `FirstViewExec` (vtable `0x4515C8`) recibe en su
   `Initialize` (`viewUnified2+0x176ED6`) `addAction(3, new ActionOpenUSB)` — `movs r2,#3` en
   **`0x176EFC`**, fábrica `0x176AEE`, ctor `0x176794` (vtable `0x4510E8`, RTTI
   `N11DefRootView13ActionOpenUSBE`) y `b.w` al veneer Thumb de `addAction@plt` (`0xE5F40`;
   el símbolo está en `0xE5F44`, por eso ningún `bl` apunta ahí). Su `Exec` (`0x176589`) ejecuta
   ese id con **`execAction(3)` en `0x1765B4`**. `DispatchEvent` **no** lleva ese id: su
   argumento es `ViewBase::GetEventId()` (`0x17E02E`) y la implementación del árbol (`0x176550`)
   solo distingue `cmp r1,#2` y `cmp r1,#4`; el 3 cae en el camino por omisión (`0x17657C`) y no
   ejecuta nada. Qué evento de la cámara real termina en ese `Exec` sigue **NO_VERIFICADO**.

## 4. Qué falta en el arnés (contrastado con `live.py`, el shim y el registro)

- **Nadie abre estas vistas**: `OPENVIEW` abre por nombre lo que pida el perfil; ninguna
  ruta del arnés pide `view/USBMASSSTORAGE` ni `view/USBMTP` (grep en `scripts/gui/harness`).
- **No hay modelo USB**: `ModelUsb*` no se instancia en el arnés y la propiedad
  `0x107001F` no está en `bk.tbl` (no aparece en `gen_bk.py` ni en el volcado usado).
- **No hay canal USB**: el shim emula `uipc`, backup, `dmm` y `0xd9016e`; no hay ningún
  camino que entregue a la UI un aviso de conexión USB (ni Darwin ni `upm.ko`, cuyos
  mensajes `0x924127`/`0x9201xx` están documentados en `g75`).
- **No hay medidor**: la fila 12 de `g22-funciones-identicas.md` no tiene paso en
  `autoprueba.py`, así que no hay PASS/FAIL que la cubra.

## 5. Contrato verificable (esto es lo que se entrega ejecutable)

`scripts/gui/harness/usb_pc_contract.py` relee los `.so` (solo lectura) y comprueba los
ocho controles de arriba. `argparse` con `--usr DIR` y `--json`; códigos de salida **0**
contrato cumplido, **1** control fallido o `.so` con estructura no válida (truncado, sin
`.dynsym` o que no es ELF: mensaje por stderr, nunca una traza), **2** falta el firmware o
un `.so` requerido, y **2** de uso si `--usr` va sin valor. Una cadena ausente se informa
como `FALLA ... faltan [...]`, sin `KeyError`. `tests/test_g22_usb_pc_contract.py` fija
los números de 3.21 (5 casos, se omiten sin firmware) y añade la regresión de las cadenas
borradas, la de un nombre de vista ausente, un `.so` real truncado, un fichero que no es
ELF, los ficheros requeridos incompletos y `--usr` sin valor (6 casos, corren siempre).

```
$ .venv/bin/python scripts/gui/harness/usb_pc_contract.py            # 8 OK, salida 0
$ .venv/bin/python -m pytest tests/test_g22_usb_pc_contract.py -q    # 11 passed
$ .venv/bin/ruff check scripts/gui/harness/usb_pc_contract.py tests/test_g22_usb_pc_contract.py
$ .venv/bin/mypy  scripts/gui/harness/usb_pc_contract.py tests/test_g22_usb_pc_contract.py
```

Salida real (27-11-2026):

```
OK   registro-de-vistas: view/USBAUTO @0x39752d / view/USBMASSSTORAGE @0x39753a /
     view/USBMTP @0x39754e / view/USBREMOTEPC @0x39755a
OK   lanzadores-en-el-registro: 8/8 cadenas · viewUsbMassStorage.so @0x3a27bb …
OK   entradas-reales-en-viewUnified6: … @0x18b53 36B …
OK   lanzadores-sin-fichero: ninguno de los 7 nombres del registro existe en lib/
OK   seleccion-por-backup: 4 nombres referidos en 0x172ccc..0x172d02 (0x36 B) y
     Backup 0x107001f en 0x172ca8
OK   estados-de-cada-vista: massstorage 5 · mtp 6 · auto 8 · remotepc 2
OK   modelos-usb-en-libObj: 5/5 ModelUsb*ToInstance · MprIf::USBEntry/USBExit/USBHostEntry
OK   ajustes-usb-de-la-ui: 3/3 nodos de ajuste en viewUnified2.so
```

Límite del comprobador: mide **presencia y estructura** (cadenas, símbolos, un `tbb` de
cuatro ramas y un literal), no ejecuta la cadena. Un `OK` aquí no dice que la vista se
pinte, ni que la cámara acepte el ajuste, ni que el PC vea la tarjeta.

## 6. Control `USBPC` del shim: ejecutar esa ruta sin cámara

`USBPC=<1..4>` (apagado por omisión, `0` o ausente = apagado) hace dos cosas por la ruta
medida, sin inventar llamadas:

1. **sintetiza el Backup `0x107001F`** devolviendo 1 byte desde `bk_find` — la misma tabla que
   sirve `BackupManager::Bkup_Read`, así que no se parchea memoria ajena;
2. **ejecuta la acción con `execAction(3)`** (`_ZN11DefRootView21ActionCheckerListBase10execActionEi`)
   sobre la lista y la acción que captura el propio `addAction` del firmware (comprobando que la
   acción es `ActionOpenUSB` por su vtable `base+0x4510E8`).

Qué vista abre cada valor sale del `tbb` de la acción: `1` = `view/USBAUTO`, `2` =
`view/USBMASSSTORAGE`, `3` = `view/USBMTP`, `4` = `view/USBREMOTEPC`.

| variable | efecto |
|---|---|
| `USBPC=<0..4>` | 0 o ausente: apagado (no toca el Backup ni ejecuta nada). 1..4: valor sintetizado de `0x107001F` |
| `USBPCW=s` | plazo para ver el registro del árbol (`addAction` id 3) antes de desarmarse; 120 por defecto |
| `USBPCAT=s` | espera de calma antes de armar la ejecución; 5 por defecto (`CALMA` si está puesta) |

Concurrencia y vida: el hilo del shim **no** llama al ejecutor de acciones (el mapa es del hilo
de la UI); arma `usbpc_pend` e `issue_cmd` lo consume en el hilo de la UI, igual que la marca
«Z» (`msg_pend`). Antes de resolver `execAction` y llamarlo se revalida `readable()` y las
vtables (`0x4515C8` del árbol, `0x4510E8` de la acción); una captura posterior reemplaza a la
anterior. **Fail-closed**: sin `viewUnified2` mapeada, sin el registro del id 3, sin
`execAction` o con los punteros ya inválidos, el control se **desarma** (`usbpc_m = 0`, deja de
sintetizar el Backup) y escribe `[shim] USBPC: desarmado (…): … no se emite nada`.

## 7. Siguiente paso (medición en QEMU, no hecha aquí)

1. **A/B mínimo**: `USBPC=0` (o sin la variable) debe dar el mismo PNG y el mismo registro de
   vistas que el arranque de control —la interposición de `addAction` no puede cambiar nada—;
   `USBPC=2` debe mostrar `capturada ActionOpenUSB (vptr <base+0x4510e8>)` y
   `execAction(3) … -> r` y abrir `view/USBMASSSTORAGE`.
2. **A/B del Backup con el mismo id**: `USBPC=1` y `USBPC=4` deben abrir vistas distintas
   (`view/USBAUTO` / `view/USBREMOTEPC`) con el **mismo** id 3.
3. **Repetir el ciclo** (abrir el árbol dos veces) para comprobar la recaptura: el puntero
   vigente sustituye al anterior en vez de quedarse anclado al primero.
4. Solo después, decidir si la fila 12 pasa a IGUAL: eso exige medir la vista y el ajuste en la
   cámara, no solo en QEMU.
