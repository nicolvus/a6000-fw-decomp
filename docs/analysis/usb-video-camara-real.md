# USB-V1 — Auditoría: ¿el modo de vídeo USB funcionaría en una cámara real?

**Estado: `NO_VERIFICADO` (estático), con veredicto claro por requisito.** Fecha: 02-12-2026.
Origen: el objetivo «modo de transmisión de vídeo por USB, sin pruebas en cámara», entregado en el repo del
emulador como `-M usb-video=` (`nicolvus/a6000-emulador`, commit `74d510a`). Esta auditoría responde a la
pregunta siguiente: **¿ese modo funcionaría en una A6000 real, y qué haría falta?**

Método: estático, sobre el firmware oficial **3.21** del actualizador (`firmware/extracted/fw321`), sus 175
librerías y sus 53 módulos (`nflasha15/lib`, `nflasha15/kmod`), las notas de ingeniería inversa del emulador
(`a6000-qemu/docs/reference/RE_USB*.md`) y el propio código del modo. Sin cámara y sin ejecutar firmware, como
manda la restricción del proyecto.

**Resumen en una línea: el modo, tal cual, no puede correr en una cámara — vive en QEMU; lo que sí está en la
cámara es una función USB de vídeo de Sony (vendor, no UVC) que un programa de usuario puede usar, y el camino
a UVC de verdad exige un módulo del kernel escrito contra el `gadgetcore` de Sony.**

---

## 1. Qué es lo auditado y por qué no es desplegable

| Pieza | Dónde vive | ¿Corre en la cámara? |
|---|---|---|
| `a6k-usbvideo` (dispositivo UVC) | `a6000-qemu/hw/usb/a6k_usbvideo.c`, se activa con la propiedad de máquina `-M usb-video=HOST:PORT` | **No**: es código de QEMU; la cámara no ejecuta QEMU |
| Cable A6KU (TCP) | `RE_USB_HOST_PATH.md` §5 | **No**: en la cámara el cable es USB real |
| `tools/usbvideo.py` (cliente) | PC | **Sí, en el PC**, pero hablando A6KU por TCP; su mitad de protocolo UVC vale tal cual, la de transporte no |

Es decir: el emulador valida **el protocolo y el cliente**, no el despliegue. Cualquier uso en una cámara real
necesita un emisor *dentro* del firmware.

## 2. Lo que la cámara 3.21 sí tiene (evidencia)

| Hecho | Evidencia (comando) |
|---|---|
| El USB de dispositivo es de Sony y **dirigido desde userland**: `/dev/usb/gadgetcore`, `/dev/usb/otgcore` y un nodo por función (`sen`, `massstorage`, `sicd_core`, `adb`, `ter`, `usbg_bspwr`, `cur`, `event`, `portmon`, `scsi`, `usbcore`) | `strings -n 6 lib/libusb.so \| grep "/dev/usb"` → 13 nodos |
| Cada función USB es un **módulo del kernel** que se registra en el gadgetcore de Sony | `nm -u kmod/usbg_sen.ko` → `usb_gadgetcore_register_driver`, `usb_gadgetcore_unregister_driver`, `usb_gadgetcore_stop_other_driver`, `usb_event_add_queue` |
| Existe una función de **streaming vendor** (SENSER) con nodo propio y line discipline 17 | `readelf -p .modinfo kmod/usbg_sen.ko` → `description=USB ST function driver`, `alias=tty-ldisc-17`; `libusb.so` → `sen_desc_tbl`, `usb_senif_*`, `CUsbGadgetSen`, `/dev/usb/sen` |
| Su tabla de descriptores es de userland y lleva **VID:PID 054c:0336** | `readelf -sW lib/libusb.so` → `sen_desc_tbl` (56 B, `.data.rel.ro` 0x19cc0); palabras 8-9 del volcado: `0x0336054c` |
| Los módulos se cargan desde disco por nombre | `strings lib/libusb.so` → `/usr/kmod/ehci-hcd.ko`, `/usr/kmod/sd_mod.ko`, …; `CUsbSvc::ko_insmod` |
| **Sin `CONFIG_MODVERSIONS`**: un módulo externo solo necesita el `vermagic` correcto, no los CRC de símbolos | `readelf -SW kmod/usbg_sen.ko \| grep versions` → no hay sección `__versions`; `vermagic=3.0.27_nl-rt106 SMP preempt mod_unload ARMv7` |
| El compilador del kernel es **GCC 4.5.1 (Sony CE Linux 8.2.1.1)**, ARM EABI5 | `readelf -p .comment kmod/usbg_sen.ko` |
| Hay un canal de **búferes de stream con mmap** entre procesos: `/dev/stream2` | `strings lib/libmpr.so` → `/dev/stream2`, `stream2::mmap()`, `GetConnectedSNCVAdrs`, `AddListForStream2ES`; `kmod/stream2.ko` exporta `stream_mmap`, `stream_ioctl` |
| El servidor de streaming de la casa existe y es userland | `lib/libInfraStreamingServer.so` → `InfraStreamingServer_init/exit`, `sendSyncMsg` |

## 3. Lo que la cámara **no** tiene (evidencia de ausencia)

| Falta | Evidencia |
|---|---|
| Nada de **UVC** en el firmware: ni clase `0x0e`, ni `VideoControl`/`VideoStreaming`, ni módulo `uvc`/`g_webcam` | `grep -ril VideoControl\|VideoStreaming lib bin` → vacío; `ls kmod \| grep -i uvc\|webcam` → vacío; `grep -ril uvc lib bin` → solo falsos positivos (`YUVCaution`, `YUVCoordinates`, `ruvCnt`) |
| Nada de **configfs/functionfs/libcomposite** (la vía estándar para un gadget UVC de userland) | `grep -ril functionfs\|libcomposite\|configfs lib bin` → vacío; ningún módulo de esos |
| Ninguna función USB cuyo **tipo de clase** sea de vídeo: las de la cámara son almacenamiento, PTP (`sicd`), ADB, alimentación y la vendor SENSER | nodos `/dev/usb/*` y `RE_USB.md` §0 (VID 054c; PID 0x047D, 0x02D7/0x034A/0x0641, 0x0336, 0x04EF, 0x03E2, 0x06A8) |

El núcleo está comprimido y no se puede leer por cadenas; lo anterior no prueba que el núcleo *no* tenga
configfs compilado, pero sí que **nadie lo usa**: ni un `.so`, ni un `.ko` del firmware lo nombra, y las
funciones USB de la cámara son módulos Sony registrados en su gadgetcore.

## 4. Veredicto por requisito

| # | Requisito para que «funcione en cámara real» | Veredicto | Evidencia |
|---|---|---|---|
| R1 | Un emisor UVC debe ejecutarse en la cámara | **NO CUMPLE hoy**: no existe, y el del emulador es QEMU | §1, §3 |
| R2 | El emisor tiene que poder ocupar el puerto USB como dispositivo de vídeo | **POSIBLE con trabajo**: hay gadgetcore de Sony con registro de drivers y descriptores desde userland; no hay vía estándar (configfs/functionfs) | §2, §3 |
| R3 | Debe poder leer fotogramas de la vista en vivo | **POSIBLE, con dos fuentes**: kernel (copiar el plano 1024×516 Y8 que escribe el motor, `RE_LIVEVIEW_IMAGE.md` §0) o userland (`/dev/stream2` con búferes ES ya codificados) | §2, `RE_LIVEVIEW_IMAGE.md` §0-§1 |
| R4 | El PC debe poder recibir sin software de Sony | **CUMPLE solo con cliente propio**: la función disponible es vendor (054c:0336), no UVC; un UVC real lo entendería cualquier SO | §2 |
| R5 | El ancho de banda debe caber en USB 2.0 HS | **CUMPLE, justo**: 640×480 YUY2 = 614 400 B/fotograma; 30 fps = 147 Mbit/s de carga (≈ 30 % del bus); con MJPEG bajaría ~10×. Medido en el emulador: 5,1 fps (TCG), no extrapolable a hardware | ejecución del cliente, §5 |
| R6 | No debe brickear la cámara ni exigir flasheo para probarlo | **CUMPLE si se prototipa en el emulador primero**: el emulador arranca el kernel real de la cámara y modela el UDC (`cxd90014-usbhdc`), así que un módulo real se puede cargar y ejercitar allí | `RE_USB_DEVICE_CONTROLLER.md`, `RE_USB_HOST_PATH.md` §4 |

## 5. Lo que el emulador prueba y lo que no

| Probado (en el emulador, 02-12-2026) | No probado (y no se puede sin cámara) |
|---|---|
| Descriptores y peticiones de clase UVC bien formados: enumeración, 183 B de configuración, `probe`/`commit`, `OVERFLOW`/`CANCELLED` | Enumeración por un host real a través del UDC de la cámara (el modelo responde en el cable, no en el UDC) |
| Un fotograma completo por transferencia, con cabecera UVC y `FID` alternando | Reparto isocrono/bulk real, `suspend`/`resume`, `SET_INTERFACE` desde un host real |
| Extremo a extremo con la cámara emulada: arranque, pantalla de disparo, dos fotogramas distintos de 614 400 B | Que la fuente de imagen exista en hardware en el punto donde se lee (aquí la escribe la AIF; allí el motor RC y el ISP) |
| Cliente válido como referencia de protocolo | Rendimiento y latencia reales (aquí 5,1 fps por TCG) |
| — | Consumo, calor y desgaste de tener el sensor y el enlace activos |

## 6. Caminos a una cámara real

### A. UVC de verdad, con un módulo del kernel contra el gadgetcore de Sony
Lo que hay que escribir: `usbg_uvc.ko` — registrar el driver (`usb_gadgetcore_register_driver`), aportar los
descriptores UVC (los del modo del emulador sirven de borrador: VC + VS alt 0/1, YUY2 640×480), atender las
peticiones de clase en EP0, mover datos por los endpoints y tomar los fotogramas del plano de la vista en vivo
(copia en el kernel) o de `/dev/stream2`.

- **Superficie de API que hay que rellenar** (la de las cuatro funciones que ya existen): registrar y
  desregistrar el driver (`usb_gadgetcore_register_driver` / `usb_gadgetcore_unregister_driver`), pedir el
  puerto (`usb_gadgetcore_stop_other_driver`) y encolar eventos (`usb_event_add_queue`); están en
  `usbg_sen`, `usbg_stillimage`, `usbg_storage` y `usbg_buspower` por igual, y `usbg_cmn.ko` exporta los
  ayudantes de plantilla (`usbg_cmn_new/reg/dereg/delete`, `usbg_cmn_make_ep_list`, `usbg_cmn_copy_probe_info`,
  `usb_sync_alloc_phys_buffer`). Es decir: hay un molde, no una API documentada.
- **A favor**: `CONFIG_MODVERSIONS` apagado (§2) y el emulador arranca el kernel real → se puede cargar y
  ejercitar el módulo en el emulador antes de tocar hardware, con el UDC modelado.
- **En contra**: hay que reconstruir la ABI del gadgetcore (símbolos y estructuras que solo se ven en
  `usbg_sen/stillimage/storage.ko`), compilar con GCC 4.5.1 / ARM EABI5 para el `vermagic` exacto, copiar el
  módulo a `/usr/kmod` (partición de NAND) y **cualquier fallo en el kernel deja la cámara sin arrancar**.
- **Riesgo**: alto; exige plan de recuperación (ver E24-xx) y autorización expresa. Estimación honesta: varias
  sesiones de RE + una de compilación/emulador antes de la primera prueba física.

### B. Vídeo por la función vendor que ya existe (sin tocar el kernel)
Un programa de usuario abre la función SENSER (`usb_senif_*` de `libusb.so`, nodo `/dev/usb/sen`, ldisc 17),
lee fotogramas de `/dev/stream2` y los empuja por los endpoints bulk; el PC usa `libusb` con 054c:0336.

- **A favor**: cero kernel, cero flasheo; se puede prototipar contra el emulador en cuanto el emulador modele
  SENSER.
- **En contra**: el formato del cable SENSER **no está documentado** (habría que reconstruirlo, y su mejor
  fuente son las herramientas de PC de Sony, no la cámara); el modo PC Remote puede tener la función ocupada; y
  no sería UVC, así que haría falta nuestro cliente en el PC. El *transporte* sí está ya descrito en
  [USB-V2](usb-video-abi-senser.md): ldisc 17 `usbgter`, dos canales con `ioctl _IO(0xe0,n)`, bulk 512/256 B y
  FIFOs simétricas — lo que falta es lo que va dentro del flujo, no cómo viaja.
- **Riesgo**: medio-bajo para la cámara, alto en incógnitas.

### C. Lo que ya existe en la cámara
La cámara ya entrega vista en vivo por Wi-Fi (orbe, app *Smart Remote Control*, ver
[H1](../PENDIENTES.md)) y tiene un modo PC Remote por USB (PID 0x0641) con su servidor PTP
(`/dev/usb/sicd_core`). Si ese modo ya manda imagen al PC es **`NO_VERIFICADO`**: no hay captura de bus ni
cámara. Si lo hiciera, «vídeo por USB» ya estaría resuelto por Sony y el trabajo sería solo de cliente.

## 7. Plan de validación cuando haya cámara (todo lectura primero)

1. `scripts/usb_video_probe.py` con la cámara en PC Remote y en MTP (`--json` para guardar el resultado): es
   `lsusb -v` de solo lectura sobre sysfs, ya probado offline con `tests/test_usb_video_probe.py`. Anota PIDs,
   interfaces y endpoints, y marca explícitamente si aparece 054c:0336 (SENSER) y si apareciera alguna interfaz
   de clase vídeo. Contrastar con `lsusb -v` si hace falta el descriptor completo (requiere root).
2. Abrir `Imaging Edge` (o el software de Sony) y ver si llega vista en vivo por USB: eso decide si el camino C
   existe y con qué función.
3. Si C existe: capturar el tráfico USB (usbmon, solo lectura) y documentar el protocolo de streaming de Sony.
4. Si C no existe: decidir A o B. En ambos casos, **primero en el emulador**: A cargando el módulo real en el
   kernel real emulado; B modelando SENSER en el emulador (`cxd90014-usbhdc` + un chardev SENSER) y hablando
   con él desde el cliente.
5. Solo con A o B funcionando en el emulador y plan de recuperación verificado: tocar la cámara, y con
   autorización expresa para escribir `/usr/kmod` (A) o ejecutar el programa (B).

## 8. Límites de esta auditoría

- Todo es **estático**; no se ha ejecutado firmware ni se ha tocado una cámara (no hay ninguna accesible).
- El núcleo de la cámara está comprimido y no se ha leído: lo que dice de configfs/functionfs es *ausencia de
  uso*, no prueba de ausencia en la configuración.
- La ABI del gadgetcore está **parcialmente** reconstruida en [USB-V2](usb-video-abi-senser.md) (nodos, dos
  canales, ldisc 17, FIFOs, tamaños de `struct module` y `struct tty_ldisc_ops`); sigue sin leerse la firma de
  `usbg_cmn_reg`/`usbg_cmn_make_ep_list`, que es lo que necesitaría el camino A.
- El protocolo SENSER es un hueco reconocido; nada de §6-B se apoya en una suposición sobre su formato.
- No se llegó a usar el shell del huésped del emulador en esta sesión (no respondió), así que quedan
  `NO_VERIFICADO`: si el kernel de la cámara expone `/proc/kallsyms` (ayudaría a reconstruir la ABI) y si
  `/usr/kmod` es escribible en caliente en el emulador para cargar un módulo de prueba. El resto de §6-A se
  apoya en los binarios, no en esa vía.
