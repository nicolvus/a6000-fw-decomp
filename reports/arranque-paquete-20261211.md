# Arranque rápido de un paquete en el emulador (sin USB, sin escalera): 28-60 s medidos

**Fecha:** 11-12-2026 · **Rama:** `cfw/422-integrado` · **Herramienta:** `scripts/emu_pruebas/arranca_paquete.py`

## Qué se pedía

De un `firmware_packed.dat` recién construido a la cámara emulada **viva con ese CFW** en menos de 5 min, sin
cable USB ni escalera BIS, con las tres comprobaciones del CFW (versión, fila Film y blob `0x150005`) y los
tiempos por fase. El camino de antes (medido, no se repite aquí): `scripts/g57/instala_435_sobre_434.py`
(~25 min de instalación USB) + sellado BIS + arranque en frío (~4 min).

## Camino que se implementa

1. **Imagen lógica de la NAND sellada** (una vez, cacheada): el chip (`nand=` del modelo) no tiene un
   desplazamiento lógico (D-25: el reparto lo hace `mumin_map_tulist` dentro de `nand.ko`), así que el volcado
   lógico (`/dev/nflasha`, 0x1D900000 B) lo saca **el invitado**: initramfs de provisión con
   `a6kcopy -f2p /dev/nflasha 0x91000000` + `pmemsave`. **13,3 s** la primera vez; después `cp --reflink=auto`
   (0,0 s en btrfs). Cacheado en `build/emu435/logicas/logica-9844df3e9ce7a14a.nand` (495 976 448 B, el mismo
   tamaño que el volcado de la cámara).
2. **Copia + inyección** con `instala_paquete_nand.instala()` sobre una copia reflink de la imagen lógica:
   **0,25 s** (escribe `nflasha15` 0x5203C00 B, `nflasha5` 0x40000 B, `nflasha3`, `nflasha7`, `nflasha16` y 5
   ficheros de `/setting`). Medido: de las particiones del paquete **solo cambian `nflasha15` y la cabecera
   `invl` de `nflasha5`**; `nflasha16`, `nflasha3` y `nflasha7` ya son idénticas en la base.
3. **Provisión** con `./provision.sh` del motor: **15,1-20,1 s** (programa el chip de 539 000 832 B con la pila
   NAND del invitado).
4. **Arranque** con `srv.py` + `api.sock`: **10,5-15,2 s** hasta que el Backup es legible y el hilo del CFW ha
   publicado el blob. La cámara queda viva y las tres comprobaciones cuestan **1,2 s**.

## Los tres tiempos (tres corridas seguidas, misma máquina, código final)

`build/emu435/paq-arranque/{t1,t2,t3}/arranca_paquete.json`:

| corrida | paquete | copia+inyección | provisión | arranque (BK4/blob) | comprobaciones | **total** |
|---|---|---|---|---|---|---|
| t1 | 0,10 s | 0,39 s | 15,09 s | 9,95 s | 1,14 s | **26,76 s** |
| t2 | 0,10 s | 0,36 s | 15,07 s | 10,06 s | 1,14 s | **26,81 s** |
| t3 | 0,10 s | 0,37 s | 15,07 s | 9,94 s | 1,15 s | **26,72 s** |

Dentro del arranque: `BK4` en `0x82EC0000` a **1,1 s** (lo pone el *loader*, que copia `/setting/Backup.bin` a la
PA de su palabra 0) y el blob `FILM` a **9,7 s**, que es el primer instante en que el userland del CFW ha
corrido. Con la caché fría (sin `firmware.tar` desempaquetado) la primera corrida de la sesión costó **58,59 /
59,61 / 49,69 s** (`build/emu435/paq-arranque/r{3,4,5}`), porque desempaquetar el `.dat` son **22,7 s**
(`B.unpack`) y la imagen lógica de la base hay que sacarla una vez (**13,3 s**). Con `--listo` (pantalla de
disparo) la corrida mide además `pantalla_s` = **74,6 s** y `listo_s` = **132,1 s** → **total 167,9 s**
(`build/emu435/paq-arranque/r6-listo`).

## Las tres comprobaciones del CFW (evidencia)

`build/emu435/paq-arranque/t1/{cfw-version,fila-film,blob-film}.json` (idéntico en `t2`/`t3`):

* **(a) versión** — `version: "4.35"` (`build/cfw435/final/config-435.yaml`), `sha256_dat`
  `1aafcfbf…` = el de `build/cfw435/final/package-4.35/SHA256SUMS`, y el `/usr` que arranca QEMU es el del
  paquete: `usr_sha256_paquete == usr_sha256_nand == 8bf526dc451170aedd2edf41d40f8f0c1889f971b852f9f9adb9ec160ec62a97`
  (85 998 592 B en 0x8B40000). `loader_arranque` = `stage 2 — kernel 3478912 B, initrd 4079616 B from NAND` +
  `package wbi_memclr` → **arranque en frío del núcleo de la cámara**, que es lo que hace que corra el `/usr`
  nuevo y no la RAM sellada. `looks_en_blob = 41 = looks_catalogo`.
* **(b) fila Film** — las 7 propiedades del CFW están en la tabla del Backup de la cámara: `0x1070210` (Kodak,
  16 opciones), `0x1070211` (Fujifilm, 15), `0x107020C` (Fujifilm Sim, 10), `0x107020D` (B/N, 4), `0x107021A`
  (Grano, 4), `0x1070219` (Film Simulation, lista única, 42) y el ACK `0x1070218`.
* **(c) blob `0x150005`** — con el look 1 (`kodak_ektachrome_100`) escrito por la lista única
  (`qom-set /machine backup 1070219=01`, `ok: true`, `antes 00 → despues 01`), el blob empieza por `46494c4d`
  («FILM») y su sha256 es **idéntico** al de `film_userland.blob_esperado(1, analysis/lut/g97/looks.npz)`
  (`e8cc529c…`), comparando todo menos la copia del usuario (`0x1800…0x182C`, 44 B).

## Las otras dos vías, medidas, y por qué no

* **(2) reescribir solo los ficheros cambiados del `/usr`.** El `/usr` es una partición **ext2 dentro de un
  TPZL** (`nflasha15`), no una FAT: `mtools` no la toca, y escribir un fichero suelto exige descomprimir la
  imagen (86 MB), escribirlo y recomprimir el TPZL — mientras que la partición entera se escribe en **0,15 s**
  (`--solo-nflasha15`, medido) porque el invitado la descomprime al arrancar.  Se midió la vía mínima entera
  (`build/emu435/paq-arranque/via2-solo-usr/`): **25,55 s** de total (inyección 0,15 s, provisión 15,06 s,
  arranque 9,01 s) y **la misma evidencia** de las tres comprobaciones, con el invitado reanudando la WBI
  (`LD3: Load Image WBI1 MODE#11 (RMEM lost): 1006 sections`) en vez de arrancar en frío.  O sea: la cabecera
  `invl` de `nflasha5` no hace falta para probar el CFW, y no hay nada que ganar reescribiendo ficheros
  (0,15 s ya es el suelo: el 96 % del tiempo es provisión + arranque).
* **(3) parchear la RAM de un snapshot con `qom-set /machine poke`.** Restaurar una base cuesta, medido en este
  repo, **2,12-2,18 s** hasta la cámara viva (`t_migracion` 0,22 s, `t_backup` 0,22 s, `t_pantalla` 0,49 s;
  `build/emu434/humo-clara-off/restauracion.json`), y un `poke` de 4 B tarda **0,7 ms** (medido hoy:
  `qom-set /machine poke 8f000000=deadbeef` → leído `deadbeef` en `build/emu435/paq-arranque/vias.json`); una
  NAND **ya provisionada** que arranca por reanudación está viva en **1,87 s** (mismo fichero). Es imbatible
  cuando lo que cambia son **tablas** (los 213 `poke` de `orden.txt`), pero un paquete del CFW cambia **código**
  y datos de `/usr` (`libObj.so`, `viewUnified2.so`, `CautionConfig.so`, los `.uxc`): hay que meter la partición
  entera (86 MB) y que el invitado la descomprima y la cargue él, y un `poke` exigiría traducir VA→PA de cada
  módulo en cada corrida. (Intento de medir la restauración de `build/emu434/auto-5abcbf02e0/estado.mig`:
  se quedó >7 min dentro de `restaura.espera` sin llegar a escuchar; no se investigó — NO_VERIFICADO.)

## Qué queda NO_VERIFICADO

* Que la cámara emulada con este camino llegue **siempre** a la pantalla de disparo: en `r6-listo` la pantalla
  se pinta a los 74,6 s y `camara.listo` tarda 132,1 s más, pero es **una** corrida (y la pantalla de disparo
  llega a veces al menú de cuadrícula, D-43av).
* El ISP no se ejecuta en el modelo (D-38): que el blob lleve la tabla correcta no dice cómo queda la foto.
* El escalón del paquete (`part_image.sum` y los `.sum`) no se escribe (D-11): esta vía no reproduce al
  actualizador, solo deja una NAND arrancable con el CFW.

## Reproducir

```bash
P=/home/nicolas/Documents/a6000/sony-a6000-electronic-shutter/.venv/bin/python
sh scripts/agent/pesado.sh -m 5G $P scripts/emu_pruebas/arranca_paquete.py \
    build/cfw435/final/package-4.35 build/emu435/paq-arranque/r7 \
    --sd build/emu435/sd-compartida.img --espera 240 --parar
$P -m pytest tests/emu/test_arranca_paquete.py -q          # lo barato (0,4 s)
A6000_ARRANCA_PAQUETE=1 $P -m pytest tests/emu/test_arranca_paquete.py -q   # + punta a punta (~50 s)
```
