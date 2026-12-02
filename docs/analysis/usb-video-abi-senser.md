# USB-V2 — ABI de la función USB SENSER de la cámara (reconstrucción estática)

Fecha: 02-12-2026. Complemento de [USB-V1](usb-video-camara-real.md): aquel informe dice *que* la cámara
tiene una función vendor de streaming y no UVC; este dice *cómo está montada por dentro* —lo que la auditoría
anterior dejó como «ABI sin reconstruir» (§8 de USB-V1)— y qué sigue faltando para los caminos A (U3) y B (U4).

Todo sale de tres binarios del firmware 3.21 (`firmware/extracted/fw321`, no versionado), sin cámara y sin
ejecutar nada:

| Binario | Qué aporta |
|---|---|
| `dev/nflasha15_unpacked_unpacked/kmod/usbg_sen.ko` | función SENSER: nodos, line discipline 17, canales, FIFOs, buffers |
| `dev/nflasha15_unpacked_unpacked/kmod/usbg_cmn.ko` | servicios comunes del gadgetcore de Sony (`usbg_cmn_new/reg/dereg/delete/make_ep_list/copy_probe_info`, `usb_sync_alloc_phys_buffer`) |
| `dev/nflasha15_unpacked_unpacked/lib/libusb.so` | lado de userland: `usb_senif_init/destroy`, `sen_desc_tbl`, `CUsbGadgetSen` |

Método: `pyelftools` + `capstone` sobre ELF32 ARM; `usbg_sen.ko` conserva `.symtab` (no está *stripped*), así
que cada offset va acompañado de su símbolo. Los números de esta nota se pueden reproducir con
`readelf -S/-s/-r` y un desensamblador.

## 1. Identidad USB

`sen_desc_tbl` (`libusb.so`, `.data.rel.ro` VA `0x19cc0`, 56 B) contiene:

- `0x00000200` / `0x00000100` repetidos: tamaños máximos de paquete de las dos direcciones (512 B IN,
  256 B OUT: *high speed*), dos juegos, uno por interfaz declarada;
- `+0x20`: `0x0336054c` = **VID:PID 054c:0336** en little-endian (lo que ya citaba USB-V1);
- `+0x24`: `bcdDevice 0x0100`; `+0x34`: **4** — número de endpoints que maneja la función.

Es una tabla propia de Sony, no un `usb_device_id` de Linux: la usan `usb_senif_init()` y el `GadgetSen` de
`libusb.so` para hablar con `/dev/usb/sen`.

## 2. Nodos y canales

`usbg_sen.ko` describe **dos canales** con dos `struct file_operations` distintas en `.data` (los punteros son
relocaciones; el contenido estático es cero):

| Canal | `open` | `release` | `ioctl` | Offsets en `.data` |
|---|---|---|---|---|
| `se` («send») | `fops_se_open` | `fops_se_release` | `fops_ioctl` | `+0xa8`…`+0xbc` |
| `te` («terminal») | `fops_te_open` | `fops_te_release` | `fops_ioctl` | `+0x110`…`+0x124` |

Comparten `fops_ioctl` (`0x784`), cuyo selector es reconocible: `(cmd >> 8) & 0xff == 0xe0` y
`cmd & 0xff <= 1` — es decir, comandos al estilo `_IO(0xe0, 0|1)` (`0xe001` aparece como constante explícita y
hay un segundo comando en el *literal pool*). Uno de ellos llama a `usbg_cmn_copy_probe_info`. Los nombres de
los nodos salen de `udif_devnodes`: `/dev/usb/sen` es el que consume `libusb.so`; conviven con
`/dev/usb/gadgetcore` y `/dev/usb/otgcore`.

## 3. Line discipline 17 (`usbgter`)

`init_module` (`.init.text`, dirección 0) acaba registrando una **line discipline de tty**:

```
ldr r0, #0x11                 ; N = 17
ldr r1, =&ldisc_ops (.data+0x158)
bl  tty_register_ldisc
```

`.data+0x15c` apunta al nombre `"usbgter"` (`.rodata.str1.1+0x1f3`); `usbg_ldisc_init` (`0x36d4`) prepara
esperas, mutex y dos búferes (`kmem_cache_alloc` de 0x20 y 0x200 B) antes de registrar. La tabla de callbacks
queda así (offsets desde `.data+0x158`):

| Campo | Offset | Símbolo |
|---|---|---|
| `magic` | `+0x00` | 0 estático (lo rellenará el runtime o no se comprueba en este kernel) |
| `name` | `+0x04` | `.rodata.str1.1+0x1f3` = `"usbgter"` |
| `open` / `close` | `+0x10` / `+0x14` | `usbg_sen_ldisc_open` / `usbg_sen_ldisc_close` |
| `read` / `write` | `+0x20` / `+0x24` | `usbg_sen_ldisc_read` / `usbg_sen_ldisc_write` |
| `ioctl` | `+0x28` | `usbg_sen_ldisc_ioctl` |
| `poll` | `+0x34` | `usbg_sen_ldisc_poll` |
| `receive_buf` | `+0x3c` | `usbg_sen_ldisc_receive_buf` |
| — | `+0x48` | `__this_module` |

Dos datos de kernel que hacían falta para un módulo externo: `sizeof(struct tty_ldisc_ops)` aquí es **0x48**
(72 B, 4 más que el `3.0` de manual: este kernel lleva un campo extra antes de `receive_buf`) y
`sizeof(struct module)` = **0x12c** (300 B, `.gnu.linkonce.this_module`). `.ko` sin `__versions`, vermagic
`3.0.27_nl-rt106 SMP preempt mod_unload ARMv7`, GCC 4.5.1.

## 4. Flujo de datos dentro del driver

`init_module` monta el *piping* antes de registrar nada:

1. Dos llamadas a `usbg_cmn_reg` con punteros a la **misma sección anónima con addends 0 y 0x44**
   (`R_ARM_ABS32`): son **dos instancias de driver de 0x44 B** cada una. `usbg_cmn_reg` (`usbg_cmn.ko`, `0x0`,
   112 B) lee `[drv+0x3c]` (descriptor), `[drv+0x40]` (callback), construye un id de 32 bits
   `(u16[desc+6] << 20) | u16[desc+8]` y registra; coherente con los dos canales `se`/`te`. La hipótesis es que
   una instancia es SENSER y la otra el `usbgcon` que aparece en `.rodata`.
2. Dos `Backup_read_4Byte` sobre registros del controlador cerca de `0x0fa00a0` + `arch_phys_to_cache`: de ahí
   sale el tamaño del área; si es menor que `0x8000` el módulo falla con `-ENOMEM`.
3. `sen_fifo_setup(&globals+0x48, base + tamaño/2, tamaño/4)`: **dos anillos**, mitad y mitad, uno por sentido.
4. Cuatro `kmem_cache_alloc(0xd0)` en `ptbl_ep_data` (BSS): cuatro descriptores de endpoint de 208 B, uno por
   cada endpoint de la tabla de §1.

Cerrojos (`usbg_*_lock` en `.rodata.str1.1`, nombres de instrumentación): `usbg_ep_se_lock`, `usbg_ep_te_lock`,
`usbg_rx_buf_lock`, `usbg_tx_buf_lock`, `usbg_comp_usb_req_lock`. Hilos del kernel: `usb_ldisc_tx` y
`usbgtertx` (el `tx_thread` de `0x2530`). Trazas: `[usbter %s][%3d]entry/exit/err=%d`, con
`fops_se_ioctl_send`, `fops_se_ioctl_receive`, `usbg_sen_ldisc_update_ep_data`, `usbg_ldisc_start/stop`.

## 5. Qué cierra esto y qué no

**Cierra** la pregunta de si el canal SENSER es un protocolo opaco a nivel de kernel: **no lo es**. El driver
expone un **flujo de bytes bidireccional** (tty: `read`/`write`/`poll`, más un `ioctl` de control
`_IO(0xe0,n)`) sobre endpoints bulk, con FIFOs simétricas y un hilo de transmisión. El driver no interpreta
fotogramas: no hay cabeceras, ni geometría, ni marcas de fin de imagen en el código desensamblado.

**No cierra** dos cosas, y ninguna se puede resolver desde la cámara:

1. **El formato del cable** (qué manda el userland de Sony antes y alrededor de cada fotograma). Vive en el
   programa de PC, no en el firmware; su mejor fuente son las herramientas de Sony para el PC y una captura de
   bus, no este firmware.
2. **Los comandos del canal de control**: se conoce su *forma* (`_IO(0xe0, n)`, `n ∈ {0,1}` más al menos otro),
   no su semántica ni la estructura que copia `usbg_cmn_copy_probe_info`.

Con esto, el paso siguiente de cada camino queda acotado:

- **U3 (módulo UVC propio)**: ya hay `sizeof(struct module)` y `sizeof(tty_ldisc_ops)`, la forma de la
  instancia que consume `usbg_cmn_reg` (`+0x3c` descriptor, `+0x40` callback, id compuesto) y el tamaño de
  `usbg_cmn_make_ep_list` (128 B). Falta el contenido de esas estructuras (`probe`/`disconnect`, lista de
  endpoints) y prototiparlo en el emulador con el kernel real emulado.
- **U4 (userland sobre SENSER)**: el transporte ya está descrito (ldisc 17 + `/dev/usb/sen` + bulk + `ioctl`
  `0xe0`); lo que falta es el formato del cable, que se puede atacar *sin* la cámara si aparece una captura del
  software de Sony o se modela SENSER en el emulador y se inventa el formato (entonces dejaría de ser compatible
  con Sony, que es una decisión de producto, no un hallazgo).

## 6. Límites

- Estático: no se ha ejecutado el firmware ni cargado los módulos; el «campo extra» de `tty_ldisc_ops` es
  inferencia de offsets, no de una cabecera del kernel de Sony.
- Los `magic`/`num` que el kernel rellena en runtime no se ven en el binario.
- El desensamblado de `usbg_cmn.ko` (firmas de `usbg_cmn_reg` y `make_ep_list`) y de `libusb.so`
  (`usb_senif_init`) queda pendiente: es el siguiente trozo de U3 y no bloquea U4.
