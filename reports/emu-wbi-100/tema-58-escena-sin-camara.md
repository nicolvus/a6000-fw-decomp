# Tema 58 — La escena de medida sin cámara, reconstruida en estático

| | |
|---|---|
| Caso | EMU-WBI-100 · reconstruir la escena (paquetes + NAND + instalación + sello) **sin cámara y sin QEMU** |
| Fecha | 01-12-2026 |
| Estado | **CERRADO CON LÍMITE**: la escena 3.21 se reconstruye y se verifica byte a byte; los paquetes 4.19/4.20 (sellada-PC) y 4.11 **no** son reconstruibles: falta el generador y faltan sus tres entradas (documentado, §2.4) |
| Ejecutado | `mkdata.py`, `mknand_synth.py`, `fwtool pack/unpack`, `guarda_sello.py`, verificador propio de cabecera — todo en estático, sin QEMU y sin instalar nada |
| Fuentes | `a6000-emulador/arnes/**` (commit `264857d`), repo principal `sony-a6000-electronic-shutter` (commit `9d1a640e`): `firmware/extracted/fw321`, `references/fwtool`, `scripts/e25_05/build_packages.py`; informes `arnes/reports/emu-wbi-100/*` |
| Ficheros propios | este informe; `$HOME/.cache/a6000-emu/pkgs/**` (paquetes + `SHA256SUMS` + `MANIFIESTO.md`); `$HOME/.cache/a6000-emu/escena58/**` (artefactos y verificadores). Ningún parche de máquina (no hacía falta) |

Etiquetas: **MEDIDO** (ejecutado aquí, con salida), **VERIFICADO EN BYTES** (offset/fichero/hash leído),
**INFERIDO** (se deduce del código o de los informes, se dice de dónde), **HIPÓTESIS** (a probar y cómo).

---

## 0. Respuesta corta

1. **El generador existe… en los informes, no en disco.** `scripts/gui/build_package_wbi_propio.py`
   (`--sellada-pc`) **no está en ningún commit** de ninguno de los dos repos (`git log --all -S"build_package_wbi_propio"`
   no devuelve nada) ni en ninguna copia de `/home/nicolas`. Tampoco existen sus tres entradas:
   `build/wbi_propio/candidato-bis-411/firmware.tar` (`36e33363…`), `…/package-4.11`,
   `build/wbi_propio/cfw-419/420-sellada-pc-a5` ni el volcado `analysis/camera-dumps/20261128-411-wbi1`.
   **No se pueden fabricar** y no los he inventado (§2.4).
2. **Lo que sí se reconstruye sin cámara, y lo he dejado hecho**: (a) el **contenedor** de un paquete
   (`.dat`/`.fdat` desde `firmware.tar`) —el `.fdat` sale **idéntico al oficial de Sony** y el empaquetado es
   determinista—; (b) la **WBI de fábrica 3.21** (`data/`); (c) la **NAND sintética** lógica de 464 257 024 B
   (MEDIDO, §3.3). Todo en `~/.cache/a6000-emu/pkgs/` y `~/.cache/a6000-emu/escena58/`.
3. **El sello, en estático**: vive en el miembro `0700_part_image/dev/nflasha5` del paquete → partición
   `nflasha5` (`0x3B40000`, 60 MiB). Es la **propia instantánea de RAM** del arranque caliente, no una firma;
   el contrato está en `arnes/scripts/wbi/guarda_sello.py` (6 reglas) y la WBI de fábrica **lo cumple**
   (MEDIDO: rc=0). Lo que cambia por variante son **estado por unidad** (batería/térmicos de `upm.ko:.data`,
   `gic_save`) y el **userland** que la foto tenía mapeado; tabla completa en §4.4.

---

## 1. Qué se ha ejecutado y qué no

| | |
|---|---|
| **No ejecutado** (por las reglas del encargo) | QEMU (`montar`, compilación, `provision.sh`), cámara, `pip install`, edición de `orden.txt`/`tablero.md`/`TRASPASO.md`/`PENDIENTES.md`, procesos ajenos |
| **Ejecutado** (sólo lectura de firmware + escritura en `~/.cache`) | `tools/mkdata.py` (WBI de fábrica), `tools/mknand_synth.py` (NAND sintética), `fwtool.py pack` ×2 + `unpack` (contenedor y rondín), `scripts/wbi/guarda_sello.py` (contrato del sello), verificador propio `escena58/wbi_cabecera.py` |
| **Verde** | las cuatro herramientas terminan con rc=0; hashes en §6 |

Ninguna de las herramientas ejecutadas arranca el invitado: `mkdata`/`mknand_synth`/`fwtool`/`guarda_sello`
son Python puro sobre ficheros (los dos últimos sólo descifran/comprueban). El único paso que **exige QEMU**
es `provision.sh` (programa la NAND física) y el arranque; quedan documentados, no lanzados (§3).

---

## 2. Parte 1 — Los generadores de paquetes CFW

### 2.1 Búsqueda (comandos y resultado)

```
$ grep -rn "sellada-pc\|build_package" scripts tools | head        # repo principal: nada
$ find / -name "build_package*"                                    # build_packages.py (e25_05), build_package_nflasha15.py
$ grep -rl "build_package_wbi_propio" /home/nicolas                # sólo informes/BRIEF/TRASPASO + logs de sesión
$ git log --all --oneline -S"build_package_wbi_propio"             # (vacío)
$ git log --all --oneline -S"wbi_propio"                           # (vacío)
$ git log --all --oneline -- "*build_package_wbi_propio*"          # (vacío)
$ find / -maxdepth 9 \( -name "cfw-42*" -o -name "cfw-41*" -o -name "wbi_propio" \)   # (vacío)
```

**MEDIDO**: el script y los paquetes que citan `BRIEF.md:30`, `BRIEF.md:82` y `TRASPASO.md:84` no existen.
El `build/` no existe (`ls -d build` → *no such file*), nunca estuvo versionado (`git ls-files build` vacío) y el
`.gitignore` del repo principal ignora `firmware/` (línea 2) y los `.bin` de `analysis/camera-dumps/nand-*`
(línea 58), pero **no** menciona `build/`: el `build/wbi_propio/` simplemente **no se guardó**.

**INFERIDO**: las rutas `scripts/gui/…`, `scripts/emu/…`, `scripts/wbi/…` de los informes son del árbol de
trabajo de la sesión, anterior a partir el repo en `arnes/`. Hoy equivalen a `arnes/scripts/…`, y el generador
se perdió con el resto de `build/`.

### 2.2 Lo que **sí** hay en disco (y sirve)

| fichero | qué hace | estado |
|---|---|---|
| `scripts/e25_05/build_packages.py` (repo principal) | `pack(config, tar, updater, outdir)` y `unpack(dat, outdir)` con `fwtool`; valida cabecera/versión | **funciona** (usado aquí) |
| `references/fwtool/` (repo principal) | `pack`/`unpack` del `.dat`/`.fdat` (AES `CXD90014`), `wsony/wbi.py` (LZ77 de secciones) | **funciona** |
| `a6000-emulador/arnes/scripts/wbi/wbi_parche.py` | **el mecanismo del sello del PC**: parte de la WBI1 de la cámara (`VOLCADO`) y sustituye página a página lo que cambió el tar nuevo; recompón las secciones tocadas | necesita `VOLCADO` (ausente) |
| `…/wbi/injerta_bateria.py` | injerta en la WBI sellada en el PC los campos de batería/térmicos de la 4.11 | necesita `VOLCADO` + `upm.ko` (ausentes) |
| `…/wbi/guarda_sello.py` | **el contrato del sello** (6 reglas) + acta de diferencias declaradas + comprobación del paquete | **funciona** (§4.2) |
| `…/wbi/escalera.py` | etiqueta/verifica la escalera WBI0/WBI1 y las 4 entradas de reanudación | funciona salvo que importa `capstone` (no está en `.venvs/a6000`) |
| `a6000-main/scripts/gui/build_package_nflasha15.py` (untracked, en el worktree) | **el pariente más cercano** al generador ausente: sustituye `nflasha15` (+`part_image.sum`) en un tar base y empaqueta con versión; tiene `--sin-wbi` (quita `nflasha5`) | necesita un **tar base de CFW** que tampoco está (`analysis/e25-27/artifacts-338/…`, `analysis/gui/g22/base-380.tar`) |

`build_package_nflasha15.py:23` documenta lo que el generador ausente hacía con el sello:
`NFLASHA5 = "0700_part_image/dev/nflasha5"  # WBI1: instantánea de RAM …`, y `:40` explica que *sin* ese
miembro `ud_wbi_drop` (us_mkfs.sh) invalida la WBI y Loader3 arranca en frío. **VERIFICADO EN BYTES** en el
tar de fábrica: el miembro es una WBI1 completa (§4.1).

### 2.3 Lo que se ha reconstruido (MEDIDO)

| paso | comando | resultado |
|---|---|---|
| empaquetar 3.21 | `fwtool.py pack -c fw321/config.yaml -u fw321/updater.img -f fw321/firmware.tar -o pkgs/stock-3.21` | `firmware_packed.dat` **212 988 056 B** `29aef21a…`; `firmware_packed.fdat` **212 155 392 B** `603b42ec…` |
| ¿es el de Sony? | `sha256sum fw321/firmware.fdat` | `603b42ec9d2d…f0f90` → **idéntico**: el `.fdat` reconstruido es el oficial |
| ¿determinista? | segunda corrida en `escena58/pack2` | `.dat` byte a byte igual ⇒ **el contenedor es reproducible** |
| rondín | `fwtool.py unpack -f pkgs/…/firmware_packed.dat -o escena58/roundtrip` | `firmware.tar` = `97024649…d5a8`, 212 011 520 B → **idéntico al de entrada** |

Conclusión de la parte 1: **la cadena de contenedor está probada y es reproducible offline**; lo que no se
puede reconstruir es el **contenido** de los CFW (userland parcheado) ni el **sello** (WBI1 de la cámara).

### 2.4 Qué falta exactamente y por qué no se puede fabricar

| # | falta | ruta citada por los informes | evidencia de que falta | ¿fabricable? |
|---|---|---|---|---|
| 1 | el generador del sello | `scripts/gui/build_package_wbi_propio.py` (`--sellada-pc`) | no está en ningún commit ni copia; §2.1 | **no**: sin él no hay receta del `--sellada-pc` (sólo quedan sus *restos*: `wbi_parche.py` + `injerta_bateria.py` + los diffs propuestos de los temas 12/43) |
| 2 | tar base del 4.11 | `build/wbi_propio/candidato-bis-411/firmware.tar` (`36e33363…`) | disco y git | **no**: es el tar del CFW 4.11 (userland ya parcheado); su base (`analysis/e25-27/artifacts-338`, `analysis/gui/g22/base-380.tar`) tampoco está |
| 3 | paquete 4.11 genuina | `…/candidato-bis-411/package-4.11/firmware_packed.dat` | idem | **no** (depende de 2 y 4) |
| 4 | **WBI1 sellada por la cámara** (4.11) | `analysis/camera-dumps/20261128-411-wbi1/part00..07.bin` + `SHA256SUMS` | `ls` del dir: no existe; el `.gitignore:58` excluye `.bin` de `analysis/camera-dumps/nand-*` | **no**: es la RAM del arranque caliente de *esa* unidad (1164→970 secciones, 172 998 656 B de RAM) con calibración, claves y estado real de batería/sub-micro. Sólo se obtiene de la cámara (o de un backup del volcado) |
| 5 | paquetes 4.19/4.20 sellada-PC | `…/cfw-419-sellada-pc-a5/package-4.19` (`7edc515a…`), `…/cfw-420-sellada-pc-a5/package-4.20` (`a2da0f0f…`) | idem | **no**: son 2 + 4 + un injerto (`injerta_bateria.py`) sobre 4 |
| 6 | NAND lógica de la cámara | `analysis/camera-dumps/nand-20261020/dev_nflasha.bin` | sólo `README.md`, `shell.txt`, `SHA256SUMS` | **no** (necesita cámara) — **pero ya no hace falta**: `mknand_synth.py` la sustituye para la escena (§3) |
| 7 | `upm.ko` y demás binarios de la cámara | `analysis/camera-extract/usr/kmod/upm.ko` | sólo `manifest.json` + `README.md` | **no** desde aquí (haría falta el volcado de `/usr` de la cámara) |

**Por qué el sello no se puede «generar» en el PC con lo que hay** (esto es lo importante):
el sello **no es una firma ni un CRC**: es la foto de la RAM. `guarda_sello.py:3-8` lo dice con precisión
(«CANDIDATO es la WBI1 que se va a empaquetar…») y `wbi_parche.py:1-10` explica que el PC sólo **adapta** una
WBI1 ya sellada por la cámara a un tar derivado, página a página, y **rechaza** lo que la RAM no permite
rehacer (kernel, initrd, módulos, ficheros creados/borrados). Sin la WBI de la cámara no hay de dónde copiar
las páginas: lo único que hay en disco es la WBI **de fábrica** del actualizador 3.21
(`fe080cda…`, 1164 secciones, fecha `0x20060224`), que es **otra foto** (estado de fábrica, sin la batería real
ni el userland de los CFW). Empaquetar ésa como `nflasha5` sería un experimento distinto —y falsearía CAM-418,
que consiste precisamente en comparar «sellada en el PC» contra «sellada en la cámara»—: el brief lo prohíbe
(«nunca valores inventados»).

### 2.5 Entrega

```
~/.cache/a6000-emu/pkgs/
├── MANIFIESTO.md                      # qué hay, qué falta y por qué (resumen de §2.3-§2.4)
├── SHA256SUMS                         # de los dos ficheros de abajo
└── stock-3.21/
    ├── firmware_packed.dat             # 29aef21ab9b5c2e98388974ac9749c2cbfb1815273b444e62f2e41398aa8892f
    └── firmware_packed.fdat            # 603b42ec9d2dd66b91e38c15a6a23e860fb8af46a072050903506672036f0f90  (= el oficial de Sony)
```

`stock-3.21` **es 3.21 de fábrica, no un CFW**: sirve para la escena y como prueba del contenedor; no reproduce
CAM-418. Los 4.19/4.20/4.11 **no** están (y no deben buscarse aquí).

---

## 3. Parte 2 — Receta completa y reproducible (comandos exactos)

### 3.1 Árboles y variables

```bash
export PATH=/home/nicolas/.venvs/a6000/bin:$PATH          # pytest/ninja/meson (encargo)
EMU=/home/nicolas/a6000-emulador                          # arnés (arnes/**, a6000-qemu/**)
MAIN=/home/nicolas/Documentos/a6000/sony-a6000-electronic-shutter   # firmware 3.21, fwtool, e25_05
export A6000_COMPLETO=$HOME/.cache/a6000-emu/ag58          # árbol de trabajo propio (nunca `completo`)
FW=$MAIN/firmware/extracted/fw321
```

**Prerrequisito de rutas (INFERIDO del código, comprobado):** `montar.sh:10` usa
`$REPO/references/external/a6k-emulator` y `montar.sh`/`completa.py` referencian `$REPO/scripts/emu/...`, pero
en este repo el arnés vive en `arnes/scripts/...` y `references/external/` está **vacío**. Para que `montar`
arranque hacen falta dos cosas que **no** he tocado (son del repo/entorno compartido):

```bash
ln -s arnes/scripts scripts        # 1) el layout que esperan montar.sh y completa.py
# 2) el árbol QEMU de referencia en references/external/a6k-emulator @ 28455f9
#    (o copiar el `a6000-qemu/` de este repo, que ya trae los 24 parches como commits)
```

### 3.2 Los cinco pasos

```bash
# ---- 0) montar el motor (COMPILA QEMU: sólo el agente maquina-158; yo NO lo he lanzado)
cd $EMU && python3 arnes/scripts/emu/completa.py montar

# ---- 1) data/: WBI de fábrica 3.21 + handoff + tramas del sub-micro  (13,7 s, MEDIDO)
cd $A6000_COMPLETO/a6000-qemu
python3 -I tools/mkdata.py --fwtool $MAIN/references/fwtool
#     salida: "wbi: 1164 sections, 172998656 bytes"  → data/wbi/{ram.bin,map.tsv},
#     data/handoff_80021000.bin, data/submicro_frames.bin

# ---- 2) NAND sintética: imagen LÓGICA de /dev/nflasha, sin cámara  (2,3 s, MEDIDO)
python3 -I tools/mknand_synth.py state/synth.bin --fw firmware --wbi data/wbi
#     (equivale a: python3 -I arnes/scripts/emu/maquina/mknand_synth.py … ; montar.sh la copia a tools/)

# ---- 3) instalar el paquete + programar la NAND FÍSICA  (lo hace QEMU: no lanzado)
cd $EMU
python3 arnes/scripts/emu/completa.py nand PAQUETE $A6000_COMPLETO/nand/pkg.nand --sintetica
#     = mknand_synth  →  instala_paquete_nand.instala()  →  ./provision.sh (QEMU de provisión)
#     PAQUETE = firmware.tar | firmware_packed.dat | '-' (nada)

# ---- 4) arrancar y medir
python3 arnes/scripts/emu/completa.py arrancar  NAND CARPETA --segundos 150
python3 arnes/scripts/emu/completa.py registro  NAND CARPETA --segundos 60     # boottime + klog
python3 arnes/scripts/emu/completa.py dmesg     NAND CARPETA --segundos 60     # log_buf del kernel
python3 arnes/scripts/emu/completa.py vuelca    NAND CARPETA/nflasha5.bin      # el sello, para auditar
```

Variantes y notas (todas MEDIDAS en el código de `completa.py`):

* **Sellar de verdad (escalera), no sólo arrancar**: `completa.py escalera PAQUETE CARPETA --minutos 20`
  (línea 432): instala, deja correr la escalera BIS hasta `SSBI Create Completed!` (`SELLADO`, línea 38),
  espera 20 s, y vuelca `nflasha5` → `CARPETA/nflasha5.bin` + `escalera.json`.
* **`-M sony-a6000,rtc-lost=on` es obligatorio para que el sello coincida** (`completa.py:440-442`): la cámara
  sella la palabra de traspaso `0x800210E4 = 1`; con `0`, `udate` toma el reloj del sub-micro y la WBI difiere.
* **Instalación «como en la cámara»**: `escalera … --usb` (línea 432 + `instala_usb` 379): arranca la NAND tal
  cual y lanza `pmca-console.py firmware -d socket -f DAT` contra el cable USB virtual
  (`$A6000_COMPLETO/pmca`, backend `a6000-qemu/tools/pmca-socket/socket.py`). Es el camino que usaron los
  informes. Sin `--usb`, `instala_paquete_nand.instala()` escribe los miembros del tar al principio de cada
  partición «como el actualizador» (y en `/setting` los ficheros de `0800_appli/setting/` vía `mcopy`).
* `completa.py nand` **sin** `--sintetica` usa `analysis/camera-dumps/nand-20261020/dev_nflasha.bin`
  (`completa.py:36`), que **no existe** → sin cámara hay que pasar `--sintetica` siempre.
* `--setting FICHERO...` copia a `/setting` ficheros que no viajan en el paquete (p. ej. `DmmConfig.bin`).

### 3.3 Qué he MEDIDO de esta receta

| paso | salida | hash |
|---|---|---|
| 1 `mkdata.py` | `wbi: 1164 sections, 172998656 bytes` → `data/wbi/ram.bin` (172 998 656 B), `map.tsv` (41 904 B), `handoff_80021000.bin` (4 096 B), `submicro_frames.bin` (256 B) | `756661f9…` / `9d852a9c…` / `202fa70d…` / `6a3652a0…` |
| 2 `mknand_synth.py` | `synth.bin` **464 257 024 B**; avisos: 6 bloques malos de fábrica; `/setting` 830 clusters (206 usados, 624 libres) y **faltan** los ficheros por unidad (facerec0-7, psd.bin, .hasp, .etools, updater/dat4); PMHOME con 22 ficheros del actualizador | `151a2f3c…` |
| 3 `provision.sh`/`arrancar` | **no ejecutado** (QEMU) | — |

`synth.bin` es la imagen **lógica** de `/dev/nflasha` (mismo layout que un `dev_nflasha.bin`): sirve como `$IMG`
de `provision.sh` **y** como base de `instala_paquete_nand.py`, que es exactamente lo que hace
`completa.py nand --sintetica`. Los avisos de `/setting` son los huecos por unidad de la cámara —el precio,
declarado por la herramienta, de no tener cámara.

### 3.4 Comparación con lo que usaron los informes (`arnes/bt419`, `arnes/bt420`)

`arnes/bt419` y `arnes/bt420` **no son scripts del repo**: son directorios de trabajo dentro del árbol
compartido `$A6000_COMPLETO/arnes/` (`tema-05:59`, `tema-10:194`, `tema-31:45`), con la NAND ya instalada y
sellada (`e.nand`) y el volcado del anillo (`bt.bin`). Hoy **no existen** (ni el árbol `completo` ni copias).

| concepto | informes (bt419/bt420) | receta de hoy | ¿importa? |
|---|---|---|---|
| NAND base | `dev_nflasha.bin` **de la cámara** (13,6 MB de `/setting` real) | `mknand_synth.py` (sólo actualizador) | **sí**: sin los ficheros por unidad de `/setting` y con la `/setting` más vacía, hay cosas que la cámara sí hace y el emulador no (declarado por la herramienta) |
| instalación | `pmca-console firmware -f` por USB virtual (Darwin real), reintentos ante `0x1063` (`tema-18`) | `instala_paquete_nand.instala()` (escritura directa) o `escalera --usb` para la fiel | **sí** para fidelidad del *camino*; **no** para el contenido de las particiones (los dos escriben el mismo `nflasha5`) |
| paquete | 4.19 `7edc515a…` / 4.20 `a2da0f0f…` | `stock-3.21` `29aef21a…` | **sí, bloqueante**: los CFW no existen (§2.4) |
| sellado | el del paquete (PC) o el de la cámara (4.11) | `completa.py escalera` (lo sella el invitado, desde la WBI de fábrica) | **sí**: sella *otra* cosa (3.21 de fábrica), no la 4.11 ni la del PC |
| arranque/medida | `completa.py arrancar|registro|dmesg` sobre `e.nand`, `-M …rtc-lost=on` | idéntico | no |
| árbol | `$A6000_COMPLETO` copiado con `--reflink` y compartido entre 20 agentes | `A6000_COMPLETO=…/ag58` propio | no (buena práctica; el BRIEF lo exige) |

**Dos diferencias que conviene corregir en los informes** (para el orquestador):

1. **Contradicción de quién selló `bt419`**: `tema-31:359` y `tema-34:149` lo llaman «la 4.19 **que selló la
   cámara**», mientras `tema-02:289` y `TRASPASO.md` describen el 4.19/4.20 como **sellados en el PC** (y el
   caso CAM-418 depende de eso). Lectura probable (**INFERIDO**): «sellada *a partir de* la WBI de la cámara»
   (= `wbi_parche.py` sobre el volcado del 4.11), no «sellada por la cámara». Tal como está, induce a error.
2. **La ruta del generador**: citarlo como `arnes/scripts/wbi/wbi_parche.py` (que existe) y declarar
   `build_package_wbi_propio.py` como **perdido**, en vez de remitir a él como si estuviera (§2.1).

---

## 4. Parte 3 — El sello de la WBI: dónde vive, quién lo escribe, qué cambia por variante

### 4.1 Dónde vive, verificado en bytes

**VERIFICADO EN BYTES** sobre la WBI **de fábrica** del 3.21 (la única completa en disco):
`$FW/firmware.tar_unpacked/0700_part_image/dev/nflasha5`, 42 293 120 B, sha256 `fe080cda9f330537…c3f04`.

| campo (nombre de `guarda_sello.py`) | offset | valor | nota |
|---|---|---|---|
| `magic` | 0x00 | `WBI1` | firma que exige Loader3 (`escalera.py:30`) |
| `numSections` | 0x04 | **1164** | 32 B de descriptor por sección, al final |
| `flag` | 0x08 | `0x9` | bit 0 = comprimida; bit 3 |
| `resumeVector` | 0x0C | `0x800523BC` | entrada `_ssboot` ⇒ `ssboot_stat = 4` (`escalera.py:1-16`) |
| `version` | 0x10 | `0x20060224` | `guarda_sello` exige este valor |
| `sectorSize` | 0x14 | `0x200` | |
| `dataSize` | 0x18 | **41 993 728** | datos comprimidos (10 252 «páginas» de 4 KiB) |
| `kernelStart/kernelSize/kernelChecksum` | 0x1C/0x20/0x24 | `0`/`0`/`0x0F0F0F0F` | sin kernel embebido |
| `oDataSize` | 0x28 | **172 998 656** | RAM que representa = **42 236 páginas de 4 KiB** |
| tabla de secciones | `0x40000 + dataSize` = 0x284C600 | 1164 × 8 palabras | `meta_cksum` = XOR de las 7 primeras ^ `0x0F0F0F0F` |
| longitud del miembro | — | `0x40000 + dataSize + 32·nsec` = **42 293 120** | **resto tras la tabla: 0 B** ⇒ la imagen es exactamente eso |

Y el destino del sello en la NAND, **VERIFICADO EN BYTES** en `0300_partconf/partinf.conf` del 3.21:
`nflasha5` empieza en **`0x3B40000`** y mide **`0x3C00000` (60 MiB)**. `instala_paquete_nand.py` escribe ahí el
miembro; `wbi_parche.wbi_base()` (`:58`) recorta un volcado de la partición con la misma fórmula — por eso el
volcado de la 4.11 son 62 914 560 B (60 MiB, la partición entera) y el miembro empaquetado 39 539 680 B.

Cifras de las tres fotos (las dos últimas, de los informes; la primera, medida aquí):

| foto | fichero | secciones | RAM (páginas 4 KiB) | `dataSize` implícito |
|---|---|---|---|---|
| 3.21 de fábrica | `fw321/…/dev/nflasha5` | **1164** | 42 236 | 41 993 728 (VERIFICADO) |
| 4.20 sellada-PC | `nflasha5` del DAT `a2da0f0f…` | 1 007 | 42 467 | 39 245 312 (INFERIDO: 39 539 680 − 0x40000 − 32·1007) |
| 4.11 cámara | `20261128-411-wbi1/part00..07.bin` | 970 | 42 496 | — (la partición entera, 60 MiB) |

### 4.2 El contrato del sello (código que **sí** existe): `arnes/scripts/wbi/guarda_sello.py`

Seis reglas, todas derivadas de ficheros del repo (docstring, reglas 1-6, líneas 17-41): (1) contrato del miembro
(`WBI1`, vector `0x800523bc`, longitud `0x40000+dataSize+32·nsec`); (2) reglas de Loader3
(`escalera.valida_loader3`); (3) escalera SSBI leída de la propia imagen (las 4 entradas `mov r1,#1..#4`);
(4) **palabras selladas que la cámara y el firmware comparten**: `[0x800523a0]=2` (`ssboot_stat`),
`[0x803946bc]=0` (`pm_is_mem_alive`), `[0x8037947c]=4`; (5) **delta página a página contra una BASE**, con
«acta» que declara cada diferencia permitida (y prohíbe declarar `numSections`, el reparto de secciones y la
ventana `0x800523a0..0x800523cc`); (6) coherencia con el paquete (`nflasha5` == la WBI auditada, y su línea de
`part_image.sum` en CRC-32 y tamaño).

**MEDIDO** (contrato que la WBI de fábrica cumple, y que por tanto debe cumplir cualquier sello que se fabrique):

```
$ python3 arnes/scripts/wbi/guarda_sello.py $FW/firmware.tar_unpacked/0700_part_image/dev/nflasha5
OK …: WBI1 1164 secciones, vector 0x800523bc, 42293120 B, sha256 fe080cda9f330537… [local]      rc=0
$ python3 …/guarda_sello.py MISMA --base MISMA --nueva-acta /tmp/a.json
borrador de acta en /tmp/a.json: 0 páginas, 0 campos — revísalo y pásalo con --acta
RECHAZADO …: …   borrador de acta escrito: no es un veredicto                              rc=1
```

El segundo caso documenta la herramienta de comparación que el encargo pide: **`--base` + `--nueva-acta`
produce el acta (delta de páginas y de campos de cabecera) y `--acta` la exige para aprobar**. Ese es el
instrumento con el que otro agente puede comparar 4.20 contra 4.11 sin cámara (§4.5).

### 4.3 Quién escribe el sello

| dónde | quién | cómo | evidencia |
|---|---|---|---|
| **cámara** | kernel `pm_finish` al reanudar por `_ssboot_pre`/`_ssboot`; `cxd90014_ssboot_stat` (`VA 0x400523a0`) fija la etapa | escribe WBI0/WBI1 y `_ssboot` en `nflasha5` | `escalera.py:1-16` (de `arch/arm/mach-cxd90014/{resume.S,pm.c}` del OSS de Sony); `guarda_sello.py` regla 4 |
| **PC (sesión, generador perdido)** | `scripts/gui/build_package_wbi_propio.py --sellada-pc` (envoltorio: tar + sello + `pack`) | sustituía el `nflasha5` del tar y empaquetaba con versión | citado en `BRIEF.md:30`, `TRASPASO.md:84`; **no existe** (§2.1) |
| **PC (lo que sobrevive)** | `wbi_parche.py` (`carga_volcado`/`wbi_base`/`secciones`/`parchea`/`wbi_lista`) y `injerta_bateria.py` (`injerta`) | copia página a página de la WBI1 de la cámara al delta del tar nuevo y recompón sólo las secciones tocadas (LZ77, registros de 4096 B) | `wbi_parche.py:1-10,29-38,58-70,115,338`; `injerta_bateria.py:27-30,60` |
| **emulador** | `completa.py escalera` (invitado real) + `vuelca_wbi.sh` (`vuelca`) | corre la escalera BIS hasta `SSBI Create Completed!` y extrae `nflasha5` | `completa.py:38,432-470,372` |

Resumen: **no hay en el repo ningún script que *escriba* el sello**; hay un *adaptador* (`wbi_parche`), un
*injerto* (`injerta_bateria`), un *guardia* (`guarda_sello`), un *etiquetador* (`escalera --paso`) y el
*sellador real* que es el kernel de la cámara (o su ejecución en el emulador).

### 4.4 Qué campos sellados cambian por variante

Todo lo de esta tabla es estado **dentro** de las secciones de RAM de la WBI (VA = PA − 0x40000000):

| # | zona | dirección / offset | qué es | 4.11 cámara | 4.19/4.20 PC | quién lo escribe / arregla |
|---|---|---|---|---|---|---|
| 1 | cabecera | 0x00/0x04/0x0C/0x18 | `magic`, `numSections`, `resumeVector`, `dataSize` | `WBI1`/970/`0x800523BC`/— | `WBI1`/1007/`0x800523BC`/39 245 312 | recorte + `parchea()` (`wbi_parche.py:58,115`) |
| 2 | `upm.ko:.data` | **+0x348, +0x390, +0x454** | temperatura de **caja** en crudo (`{01 00 <u16>}`, 1/16 °C) | `0x027D` (38,2 °C) | `0x0263` (34,4 °C, **inventada**) | `injerta_bateria.py:30` (`CAMPOS`) |
| 3 | `upm.ko:.data` | **+0x3BC, +0x370** | 2.º valor térmico del pack | `0x67` | `0x6D` | idem |
| 4 | `upm.ko:.data` | **+0x130** | gear/estado de batería | `3` | `1` | idem |
| 5 | `upm.ko:.data` | **+0x088, +0x0CC, +0x0E0, +0x0FC, +0x134, +0x138, +0x2EC, +0x350** | tipo/id/autenticación/nivel de batería (grupo `upm_seq_battery_type/_authentication/_level_option`, `upm_calc_battery_level_watt`, `k_upm_sus_battery`) | batería real | `0x09`/`0xFF02`/`0xFFFF`/`1` | idem (`injerta_bateria.py:28-30`) |
| 6 | GIC `gic_save` | **PA `0x80393F80` + 0x14** (`enable[5]`, líneas 160-191) | máscara del distribuidor | `0xE0000403` (**171 LDEC y 172 NANDC enmascaradas**) | `0xE0001C03` (**habilitadas**) | cámara: `gic_cxd90014_suspend`; PC: el modelo LDEC/NANDC del árbol (parche `122`) |
| 7 | userland mapeado | páginas de `libObj.so`/`CautionConfig.so` con el bloque inyectado (**26 páginas** en la 4.20) | estado de usuario que la foto tenía escrito | — (el 4.11 no trae ese bloque) | presente | el sellado copia lo mapeado; `parchea()`/`mapeadas()` |
| 8 | montón del kernel | 4 913 páginas | punteros del *allocator* | — | — | mecánico: **no** semántico (`tema-09`) |
| 9 | palabra de traspaso | PA `0x800210E4` | reloj perdido | `1` | `1` sólo con `rtc-lost=on` | `udate_init_clock` / HLE `sony_a6000.c` (`tema-10:51`) |
| 10 | escalera | 0x800523A0 / 0x803946BC / 0x8037947C | `ssboot_stat`=2, `pm_is_mem_alive`=0, `pm`=4 | = | = | MISMOS en las tres fotos (`guarda_sello.py` regla 4); **no** son diferencias |

Lo que **no** cambia entre variantes y por tanto no puede explicar CAM-418: los térmicos *en reposo* del
`upm` sellado (mismos en 4.11 y 4.20 salvo los campos inventados de la 4.19/4.20), el `spool g_off_factor`
(`0x27/0x1c/0x20`), y la escalera. La diferencia viva es **la fase del LC** (correcciones C-2) y el
`gic_save[5]`.

### 4.5 Receta para comparar 4.20 vs 4.11 sin cámara

Si (y sólo si) aparecen los dos ficheros, **así se comparan sellos sin cámara ni QEMU**:

```bash
export PATH=/home/nicolas/.venvs/a6000/bin:$PATH
EMU=/home/nicolas/a6000-emulador; MAIN=/home/nicolas/Documentos/a6000/sony-a6000-electronic-shutter
C411=$MAIN/analysis/camera-dumps/20261128-411-wbi1      # volcado de la cámara (part00..07.bin + SHA256SUMS)
P420=$MAIN/build/wbi_propio/cfw-420-sellada-pc-a5/package-4.20/firmware_packed.dat
P411=$MAIN/build/wbi_propio/candidato-bis-411/package-4.11/firmware_packed.dat

cd $EMU
# 1) contrato + delta página a página (acta) entre los dos sellos
python3 arnes/scripts/wbi/guarda_sello.py $P411 --paquete $P411 --base $P420 --nueva-acta /tmp/acta.json
# 2) auditoría completa del paquete contra el volcado de la cámara (0 fallos es el criterio del programa)
PYTHONPATH=$MAIN/scripts:$MAIN/references/fwtool $MAIN/.venv/bin/python \
  arnes/scripts/wbi/audita_wbi.py $P420 --volcado $C411 --referencia $P411 --base-411
# 3) diff global por espacio virtual, con atribución (kernel/módulos/userland/pilas)
python3 arnes/scripts/wbi/diff_ram.py --a $C411 --b $P420 --json /tmp/diff420-411.json
# 4) ventanas concretas (p. ej. GIC y escalera)
python3 arnes/analysis/emu-wbi-100/tema-54/campo.py --va 0x40393F80 --n 0x28
python3 arnes/scripts/wbi/wbi_cabecera.py $P411        # anexo §7: cabecera sin capstone
```

Estado de esas herramientas **hoy** (MEDIDO): (4), la de `wbi_cabecera.py`, corre con
`/home/nicolas/.venvs/a6000`; (1) corre; (2) **necesita** `pyelftools`+`capstone` (no están en
`.venvs/a6000`: sí en `$MAIN/.venv` y en `a6000-arnes/.venv`) y **el paquete `e25_27`**, que **no está en el
repo principal** (sí en `a6000-arnes/scripts/e25_27` y en el worktree `a6000-main`); (3) necesita lo mismo que
(2). Sin los ficheros de las rutas, cualquiera de las cuatro falla en el acto: (2)-(4) por `e25_27`/paquete
ausente. **T58-2** abajo.

---

## 5. Límites y lo que **no** está demostrado

1. **No** he reconstruido los paquetes 4.19/4.20 ni la 4.11: faltan generador y entradas (§2.4). Lo entregado
   en `pkgs/` es 3.21 de fábrica.
2. **No** hay NAND física: `synth.bin` es la imagen **lógica**; `provision.sh` (QEMU) no se ha lanzado.
3. **No** he comprobado que `synth.bin` reproduzca la NAND de la cámara: la verificación de `mknand_synth`
   (`--verifica`) necesita `dev_nflasha.bin`, que no existe. Lo que sí está medido es que el sector 0, el
   reparto de `/setting` y PMHOME salen del algoritmo declarado y que la herramienta **declara** los huecos.
4. **No** he verificado los 1 007/970 secciones de la 4.20/4.11 (no están): la coherencia `dataSize = 39 539 680
   − 0x40000 − 32·1007` es **INFERIDA** con la fórmula que sí verifiqué en la 3.21.
5. **HIPÓTESIS** sin cerrar (heredada): la relación entre el `gic_save[5]` de la 4.20 y el fallo real sólo se
   puede dirimir con el parche `122` aplicado y una corrida; no es estático.
6. Los artefactos de `~/.cache` caducan: este informe lleva rutas + hashes para poder rehacerlos con los
   comandos de §2.3 y §3.2.

## 6. Ficheros creados y hashes

| ruta | bytes | sha256 |
|---|---|---|
| `~/.cache/a6000-emu/pkgs/stock-3.21/firmware_packed.dat` | 212 988 056 | `29aef21ab9b5c2e98388974ac9749c2cbfb1815273b444e62f2e41398aa8892f` |
| `~/.cache/a6000-emu/pkgs/stock-3.21/firmware_packed.fdat` | 212 155 392 | `603b42ec9d2dd66b91e38c15a6a23e860fb8af46a072050903506672036f0f90` |
| `~/.cache/a6000-emu/escena58/data/wbi/ram.bin` | 172 998 656 | `756661f9479d4ad0e73a92e69f5f1467d4d3c2bd92373eb32a84af7c84de7eef` |
| `~/.cache/a6000-emu/escena58/data/wbi/map.tsv` | 41 904 | `9d852a9cb4f9dfb233d0889198021005385561a509f41019887d25977683faa9` |
| `~/.cache/a6000-emu/escena58/data/handoff_80021000.bin` | 4 096 | `202fa70d1fb5612bf67ba475e436eaa70cba068976d6b0d7ba0548e89fbd3987` |
| `~/.cache/a6000-emu/escena58/data/submicro_frames.bin` | 256 | `6a3652a0f9a0c15e636f1842bf765ef6c1ed5726ca3306a7878d071bc12010eb` |
| `~/.cache/a6000-emu/escena58/synth.bin` | 464 257 024 | `151a2f3c337e676f9123a103a41bf912fa2d03bd5be7d9c248f8a34fa4fbdb26` |
| `~/.cache/a6000-emu/escena58/cabecera-factory-321.json` | — | `d0b5eda13542f53215d6380c58187b7e614752b33b65331f806869631b7c4c45` |
| `~/.cache/a6000-emu/escena58/wbi_cabecera.py` | — | `0f38be455f901fb149119010b41eed3649c89f93639f84cbe88959e002f159ed` |
| `~/.cache/a6000-emu/pkgs/{SHA256SUMS,MANIFIESTO.md}`, `escena58/{SHA256SUMS,entorno.txt,guarda-sello-factory.json,acta-vacia.json,audita-stock321.json}` | — | ver los `SHA256SUMS` |

## 7. Anexo: verificador de cabecera sin dependencias (`escena58/wbi_cabecera.py`)

Sustituye a `escalera.py` cuando no hay `capstone` (es lo que he usado para la tabla de §4.1): implementa
`valida_loader3` y la fórmula de longitud, y lee `stat` del vector.

```python
#!/usr/bin/env python3
"""Sello WBI1: cabecera, tabla de secciones y comprobaciones de Loader3 (escalera.py, sin capstone).
Uso: wbi_cabecera.py IMAGEN [--json]"""
import argparse, hashlib, json, struct
CABECERA, SECTOR, KERN_CKSUM = 0x40000, 0x200, 0x0F0F0F0F
STAT = {0: "CREATE_MINSSBI", 1: "PROFILE", 2: "CREATE_OPTSSBI", 3: "SSBOOT_PRE", 4: "SSBOOT"}
VECTORES = {0x800523A4: 1, 0x800523AC: 2, 0x800523B4: 3, 0x800523BC: 4}

def analiza(d):
    fver, nsec, flag, rv, dver, sec, rd, ks, kn, kc, od = struct.unpack("<4s10I", d[:44])
    t, errores, sr, so = CABECERA + rd, [], 0, 0
    for i in range(nsec):
        e = struct.unpack_from("<8I", d, t + 32 * i)
        acc = KERN_CKSUM
        for x in e[:7]:
            acc ^= x
        if acc != e[7]:
            errores.append(f"meta_cksum sección {i}")
        sr += e[1]; so += e[4]
    if sr != rd: errores.append(f"Σr={sr:#x} != r_data={rd:#x}")
    if so != od: errores.append(f"Σo={so:#x} != o_data={od:#x}")
    if not rv or rv % 4: errores.append(f"resume_vector {rv:#x}")
    if sec != SECTOR: errores.append(f"sector_size {sec:#x}")
    if not flag & 4 and kc != KERN_CKSUM: errores.append(f"kern_cksum {kc:#x}")
    return {"fichero_bytes": len(d), "firma": fver.decode("latin1"), "secciones": nsec,
            "flag": f"0x{flag:08x}", "resume_vector": f"0x{rv:08x}", "stat": STAT.get(VECTORES.get(rv, -1), "?"),
            "date": f"0x{dver:08x}", "sector": f"0x{sec:x}", "r_data": rd, "o_data": od,
            "paginas_datos_4k": rd // 4096, "paginas_ram_4k": od // 4096, "tabla_offset": f"0x{t:x}",
            "tam_formula_0x40000_rd_32n": CABECERA + rd + 32 * nsec,
            "resto_tras_tabla": len(d) - (CABECERA + rd + 32 * nsec), "kern_cksum": f"0x{kc:08x}",
            "sha256": hashlib.sha256(d).hexdigest(), "errores_loader3": errores}

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("imagen"); ap.add_argument("--json", action="store_true")
    a = ap.parse_args(); r = analiza(open(a.imagen, "rb").read())
    print(json.dumps(r, indent=1, ensure_ascii=False) if a.json else "\n".join(f"{k}: {v}" for k, v in r.items()))
```

Salida sobre la de fábrica: `firma: WBI1 · secciones: 1164 · stat: SSBOOT · r_data: 41993728 · o_data:
172998656 · paginas_ram_4k: 42236 · tam_formula_0x40000_rd_32n: 42293120 · resto_tras_tabla: 0 ·
errores_loader3: []` (MEDIDO).

## 8. Pendientes propuestos (IDs nuevos; no toco `docs/PENDIENTES.md`)

| id | qué | criterio de cierre |
|---|---|---|
| **T58-1** | Corregir en los informes quién selló `bt419` (`tema-31:359`, `tema-34:149` dicen «la cámara»; `TRASPASO`/`tema-02` dicen «en el PC») y sustituir la cita del generador perdido por `wbi_parche.py` + nota de pérdida | los tres informes dicen lo mismo y citan sólo ficheros que existen |
| **T58-2** | Recuperar en el repo el paquete `scripts/e25_27` (o vendorizarlo) y documentar `PYTHONPATH` + `pyelftools`/`capstone` para `audita_wbi.py`, `wbi_parche.py`, `instala_paquete_nand.py` | `audita_wbi.py --veredicto` corre desde el clone del emulador sin pasos manuales no documentados |
| **T58-3** | `ln -s arnes/scripts scripts` (o parametrizar `REF`/`LISTA` en `montar.sh`): hoy `montar` no puede ni empezar en este repo | `montar.sh` llega al final desde un clone limpio |
| **T58-4** | Si aparece un backup de `build/wbi_propio/`: re-ejecutar §2.3-§2.4 (hashes `36e33363…`, `7edc515a…`, `a2da0f0f…`) y publicar los tres paquetes en `pkgs/` | los tres `.dat` reproducidos con sha256 igual al citado |
