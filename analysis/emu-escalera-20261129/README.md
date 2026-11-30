# Escalera BIS en el emulador: sellar la WBI en el PC

Informe: [`reports/film-pb-1-wbi-escalera-emulada-20261129.md`](../../reports/film-pb-1-wbi-escalera-emulada-20261129.md).

## Qué hay aquí

- El parche vive ahora en el arnés: `scripts/emu/maquina/01-loader3-escalera-wbi.patch` (sobre
  `references/external/a6k-emulator/a6000-qemu`, commit `28455f9`). `scripts/emu/montar.sh` lo aplica y compila;
  `scripts/emu/completa.py` es la CLI y el servicio de la pestaña «Máquina completa» del lanzador.
  - `qemu/hw/arm/sony_a6000.c`: hace lo que Loader3 con la WBI.
    - Lee la imagen que deja el cargador de primera etapa en el descriptor `A6KW`, carga sus secciones LZPT y salta
      al vector de la cabecera.
    - Tras `OFF_BY_BIS` (0x27) arranca con la DDR retenida (`RMEM#27`), y lo mismo con el `em_reboot(1)` del
      peldaño 2.
    - Toma la línea de comandos de `/setting/kemco.txt`.
    - Opciones: `bis-retain=on|off` (`off` = pérdida de RAM, como un corte de batería) y `ddr-dump=PREFIJO`
      (diagnóstico).
  - `qemu/hw/misc/cxd90014_sa.c`: el compresor de `ssboot.bin` en los núcleos SA 0-2, como los usa
    `arch/arm/mach-cxd90014/cmpr.c`. Escribe un contenedor `TPZL` con registros LZPT `0xF0`/`0x0F` por página de
    4 KiB.
  - `qemu/hw/usb/cxd90014_usbhdc.c`: el cambio de VBUS (GIC 232, sensible a nivel) queda en alto hasta que el
    controlador lee `OTG +0x10`. Sin eso, el gadget USB no arranca tras reanudar una WBI.
  - `qemu/hw/misc/cxd90014_sysctl.c`: el pin `MISC_DBGMODE` (`+0x30`) se lee con el bit 0 a 1, como en el cuerpo de
    serie. Así `wdt_init` arma la vigilancia e `irq/254-rstreq`.
  - `qemu/target/arm` (`cpu.h`, `helper.c`): `ACTLR` del Cortex-A5 de lectura/escritura (reinicio `0x6000`, bit 5
    RAZ/WI) y `TTBRn.NOS`/`PRRR.NOSn` RAZ/WI, como la cámara. Sin esto la WBI se sella sin SMP y la cámara se
    cuelga al reanudarla (informe §5b).
  - Encendido HOT tras WBI (informe §6): `a6k_power_off` reinicia el WDT (`cxd4115_timer.c`, que además avisa al
    vencer). En el HOT la placa escribe `MODE#2` en la propiedad `0x51000F` del Backup en RAM, y
    `cxd90014_ldec.c` descomprime una vez por ráfaga (antes era cuadrático y el WDT vencía).
  - `provision/loader.sh`, `provision/a6kcopy.c` (`-bkget`): la decisión de modo de Loader3.
    - `invl` + Backup `0x510027` ≠ 0 → `MODE#12` en frío.
    - `prof` → `MODE#12` cargando la imagen.
    - `WBI0`/`WBI1` → `MODE#11`.
    - Escribe Backup `0x51000F` con el modo, y prepara la imagen junto con av-cam, idt_cam, Backup y MUMIN.
  - `provision/build-a6kcopy.sh`: `a6kcopy` con clang/lld, sin NEON.
  - `provision/vuelca.sh`, `vuelca_wbi.sh`: sacan `nflasha5` de una NAND emulada.
  - `escalera.sh`: lanza la escalera y la vigila por el monitor de QEMU, sin tocar al invitado.
- `scripts/emu/instala_paquete_nand.py` (en el repo): aplica un `firmware.tar` sobre el volcado NAND completo como el
  actualizador, usando `partinf.conf` del paquete y la FAT de `/setting`.

## Reproducir

```sh
.venv/bin/python scripts/emu/completa.py montar                                   # ~/.cache/a6000-emu/completo
.venv/bin/python scripts/emu/completa.py escalera build/wbi_propio/candidato-bis-415/firmware.tar SALIDA \
    --setting build/film-pb1-dmm/DmmConfig.bin                                   # nflasha5.bin sellada en SALIDA
```
