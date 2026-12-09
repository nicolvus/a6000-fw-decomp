# E1 — la escalera BIS se repite en cada arranque (CFW 4.34): reproducción en QEMU y recuperación

09-12-2026. Rama `cfw/422-integrado`. Máquina completa (`scripts/emu/completa.py` sobre
`~/.cache/a6000-emu/maq-pruebas`), NAND sellada de la 4.34 (`build/emu434/usb/escalera.nand`, copiada
nunca arrancada) y paquete `build/cfw434/final/package-4.34/firmware_packed.dat`. **Sin cámara física**:
no se ha instalado, flasheado ni tocado nada.

Etiquetas: **MEDIDO** (QEMU, con su ruta), **VERIFICADO** (bytes o instrucciones citadas), **INFERENCIA**,
**NO_VERIFICADO**.

---

## 0. Resultado (≤10 líneas)

1. **E1 se reproduce**: cortar la batería **45 s después del `Done`** deja `nflasha5` en `prof`; desde
   ahí **cada** encendido en frío vuelve a entrar en la escalera (`LD3: Load Image prof MODE#12 (RMEM
   lost)`), no sella y **el interruptor no apaga** — hay que sacar la batería, como en la cámara.
   §3
2. **La causa es una sola condición, en Loader3 y en bytes**: `chk_ssboot` (VA `0xc01f281e`) devuelve 1
   —y el selector de modo `FUN_c01f1de6` pasa a **modo 12 (BIS)**— cuando
   `Backup[0x510027] != 0`, el bit 6 del registro `+0x14` del PMIC (IC 7) vale 0 **y** `nflasha5[0:4]` es
   `invl` **o** `prof`. Se evalúa **en cada encendido**, leyendo la cabecera de la NAND; nada queda
   latcheado. §2.1
3. **Por eso el bucle**: la cabecera solo avanza **al final** de cada peldaño (`prof` en el paso 0 y 1,
   `WBI0` en el 2, `WBI1` en el 3) y el peldaño siguiente necesita la **RAM retenida**. Si se corta la
   batería con `prof` en la NAND, `prof` + `RMEM#0` **se cuelga reanudando drivers** (medido en la
   cámara, ≥7 arranques) y la NAND se queda en `prof` para siempre. §2.3
4. **im.elf no es el que lo repite**: es Sony (`md5 a8fe0d32…`, no está entre los ficheros que la 4.34
   sustituye en `nflasha15`) y, con el factor de apagado **`0x27` (OFF_BY_BIS)**, escribe **`warm`
   siempre**, sin mirar el contador `Backup[0x940004]` (ese contador solo decide en modo 1, es decir,
   con un factor distinto de `0x27`). §2.2
5. **`/setting` no es la causa**: la cámara está en el estado que deja la propia escalera
   (`init_bk.bak` 6 815 744 B, sin `iniok`, `first_ssboot` de 0 B) y ese estado **no cambia** la
   decisión de Loader3, que no lee `/setting` para esto. §4
6. **Recuperación** (`reinicia_escalera.py`, sin reinstalar): reescribir la cabecera `invl` en `nflasha5`
   y no tocar la cámara hasta que la escalera selle. Validado en el emulador: con `invl` el primer
   arranque en frío hace la escalera entera y **sella** (`{"sellada": true}`). §5
7. **Falta una lectura de la cámara para cerrar del todo**: el sector 0 de `nflasha5` (44 B) — si dice
   `prof` cierra la historia tal como está aquí; si dice `invl`, el bucle es el mismo por otro peldaño.
   Es exactamente lo que imprime `reinicia_escalera.py --solo-leer`. §6

---

## 1. Qué vio el usuario y qué hay que reproducir

Secuencia del usuario con la 4.34 (relato, sin instrumentación): la cámara **no encendió** tras el
`Done` de la instalación por USB; sacó la batería; al encender arrancó la escalera (objetivo abierto
~15 s, apagado a ~42 s, encendido y a los ~15 s la pantalla de fecha) y **desde entonces cada encendido
repite la escalera** y hay que sacar la batería. No son las apps (borradas).

Lo que hay que reproducir, entonces, es un **estado de la NAND** (no un fallo de las apps) en el que
*cada* encendido en frío vuelva a entrar en la escalera y no haya forma de apagar con el interruptor.

## 2. Por qué Loader3 / im.elf lo repiten

### 2.1 Loader3 real: qué decide y con qué bytes

`analysis/camera-dumps/updater-20261020-175427/bootloader.bin` (491 520 B; `sha256 eb420385…`), VA =
offset − `0x22800` + `0xc01f0000`, Thumb. REA (`open_binary` raw-arm, entry `0xc01cd800`) y desensamblado
con capstone sobre los mismos bytes:

| Qué | Dónde | Bytes / instrucciones | Etiqueta |
|---|---|---|---|
| Lee la cabecera (44 B) de `nflasha5` sector 0 | `FUN_c01fbf0e` | `sub sp,#0x2c` + `0x2c` B copiados a `0xc00c1400` | VERIFICADO |
| Compara la firma | `0xc01f2b84`=**`invl`**, `0xc01f2ba6`=**`prof`**, `0xc01f2be6`=**`WBI0`** | `memcmp(sp, DAT, 4)`; las cuatro cadenas están en `0xc01f2db4`: `invl\0\0\0\0prof\0\0\0\0WBI1\0\0\0\0WBI0` | VERIFICADO |
| **`chk_ssboot`** | `0xc01f281e` | literal `0x00510018` (`+0xf` ⇒ **propiedad `0x00510027`**); `FUN_c01f5614()` = bit 6 del registro `+0x14` del PMIC (IC 7) — el modelo lo llama «BIS gate»; log `BOM:-chk BIS %s%s`; **`return 1` si `invl` o `prof`** | VERIFICADO |
| Selector de modo | `0xc01f1de6` | `bl 0xc01f281e; cbz; mov r0,#0xc` → **modo 12 (`0xc`)** | VERIFICADO |
| Camino del modo 12 | `FUN_c01f09e4` | `mode==0xc` ⇒ `LD3:Reset Bkup` (`FUN_c01f3514` = «date type», **no** toca el flag BIS); y `mode==0xc && prof` ⇒ `LD3:Load Image 2nd` → `FUN_c01f2c06` copia el vector `+0x0C`; `mode==0xc && invl` ⇒ **sin imagen** ⇒ arranque en frío (`stage 2`) | VERIFICADO |
| Modo 11 (WBI0/WBI1) | `FUN_c01f09e4` | `mode==0xa/0xb` ⇒ `LD3:Load Image` → vector `+0x0C` | VERIFICADO |

> **De qué binario es esta prueba.** `bootloader.bin` es el cargador del volcado del actualizador
> (`Loader2 Ver.33.01.90 (Jan 24 2014 22:07:33)` en `0x6a62`; la captura de la cámara del 08-11 muestra
> `Loader3 Ver.33.01.90 (Jan 24 2014 22:07:49)` y las mismas líneas `BOM:-chk BIS` / `BOM:<<BootMode: 11>>`),
> así que la **decisión** que se cita aquí es la de la generación que corre en la cámara. Las líneas
> `L: check POWER[KEY_E#… RMEM#… R_REQ#…]` que imprime el modelo **no** están en este binario (no hay
> `KEY_L`/`RMEM`/`R_REQ` en sus cadenas): están en los volcados del anillo de la cámara
> (`analysis/camera-dumps/mem-20261020-log/log.txt`), o sea son de una generación del cargador más nueva
> que la que acompaña a estos paquetes. Es la divergencia D-42.

Consecuencia, y es toda la historia de E1: **la decisión se toma en cada encendido** (Loader3 corre en
cada `power-on`, relee `nflasha5` y no guarda nada) y **mientras el sector 0 diga `invl` o `prof` la
cámara vuelve a entrar en la escalera**. El propio Loader3 lo deja escrito en su anillo:
`BOM:<<BootMode: 12>>` (en la cámara solo se ha capturado el caso `11`:
`analysis/camera-dumps/20261108-swd-348/loader-log-0xc0060000.txt:70`).

### 2.2 im.elf: qué escribe y cuándo

`/usr/bin/im.elf` de la cámara = el de `fw321` (`md5 a8fe0d3289fe8a392299e7a945a30c1d`), y **la 4.34 no
lo cambia**: `build/cfw434/stage/nflasha15-434.bin.json` lista los 35 ficheros que sí sustituye y
`bin/im.elf` no está. Desensamblado (VA = offset + `0x8000`):

| Qué | Dónde | Bytes / instrucciones | Etiqueta |
|---|---|---|---|
| `main` elige «modo» del apagado | `0xa258`..`0xa282` | `cmp r3,#0x27` (`0xa266`) ⇒ **`r0=2`**; si no, otro global `==1` y `argv[1]!=0` ⇒ `r0=1`; si no `r0=0` | VERIFICADO |
| modo 2 (factor **`0x27`**) | `0x9fca` `cmp r5,#2` → `0xa012` | `write(fd,"warm",4)` — **no toca el contador** | VERIFICADO |
| modo 1 | `0x9fd4`..`0xa01a` | incrementa `Backup[0x940004]` (`0x9f68`, literal `0x00940004`) y compara con el límite: por debajo → `WARM(warm_count=%d)` + `warm`; por encima → `SUS(warm_count=%d)` + **`mem`** | VERIFICADO |
| modo 0 | `0x9fe8` `bne 0xa030` | **`mem`** | VERIFICADO |

Es decir: **en el apagado de la escalera (`OFF_BY_BIS`, factor `0x27`) im.elf arma la fabricación de la
imagen siempre**; el camino `mem` —el que documenta `CURRENT.md` como «la cámara ya no fabrica su WBI»—
solo existe con un factor distinto de `0x27`. Así que im.elf **no** es el que repite la escalera: el
bucle aparece cuando ese apagado **no llega a completarse** (corte de batería, cuelgue del invitado).

### 2.3 Por qué se repite el peldaño

Mapa por bytes de los cuatro peldaños (`reports/film-pb-1-wbi-horneado-auditoria-20261129.md` §1-§2):

| Paso | Quién escribe la cabecera | Cabecera resultante | Necesita |
|---|---|---|---|
| 0 MINSSBI | kernel `do_make_image(_profile)` en el apagado tipo 8 | `prof` + `0x800523A4` | RAM retenida del arranque en frío |
| 1 PROFILE | `cxd_rewrite_wbheader("prof",_optimize)` | `prof` + `0x800523AC` | **RAM retenida** (RMEM#27) |
| 2 OPTSSBI | nueva imagen con `_ssboot_pre` | `WBI0` + `0x800523B4` | RAM retenida |
| 3 SSBOOT_PRE | `cxd90014_pm_finish` (`pm.c:273`) | `WBI1` + `0x800523BC` | RAM retenida |

Todo lo que no sea llegar al paso 3 deja la NAND en `invl`/`prof`/`WBI0`, y `invl`/`prof` vuelven a
entrar en modo 12. **`prof` es el único estado que además no aguanta un corte de batería**: con `RMEM#0`
la reanudación de esa foto se cuelga antes de los drivers (medido en la cámara: `hwtimer`, `fusb_o`,
`dmac`, `ldec`; ≥7 arranques, informe del 29-11 §0.3). `invl` sí aguanta (no hay imagen que reanudar:
arranca el kernel en frío y el paso 0 se rehace), y `WBI0`/`WBI1` también (reanudan con `RMEM#0`).

## 3. Barrido: qué corte deja la escalera en bucle

La escalera arranca **en el primer encendido después del `Done`**, no durante la instalación: en
`build/emu434/corte45/vm0/qemu.log` el `Done` va seguido de `stage 2 — package wbi_memclr`, del
`OFF_BY_BIS` del paso 0 y del `LD3: Load Image prof … (RMEM kept) … 0x800523a4` del paso 1, todo dentro
de los 45 s siguientes. Por eso el barrido se hace **cortando la batería a distintos tiempos del
`Done`** (cada corte es una instalación real, una QEMU cada vez) y después **tres encendidos en frío con
el interruptor entre medias**; el peldaño se vuelca de la NAND por el invitado
(`scripts/emu_pruebas/lee_estado_nand.py`, sector 0 + tabla de `reinicia_escalera.py`).

| Corte | `nflasha5` al cortar (bytes) | 1.er frío | 2.º frío | 3.er frío | Evidencia |
|---|---|---|---|---|---|
| 20 s (`corte20`, medido antes) | `invl` (la escalera no había empezado) | **sella** (`sellada: true`) | `LD3: Load Image WBI1 MODE#11 (RMEM lost)` — arranca normal | ídem | `build/emu434/corte20/corte.json` |
| **45 s (`corte45`, esta sesión)** | **`prof`** `+0x800523a4` (1370 secciones, `0x9963000` B) | **`prof` + `RMEM lost` → aparcado; `sellada: false`, `apaga: false`** | **ídem** | **ídem** | `build/emu434/corte45/{corte.json,nflasha5.bin,vm1,vm2,vm3}` |
| interruptor off→on (medido antes) | — | reanudación en caliente (`MODE#2`), no es un frío | — | — | `EMU-434-FALLOS`, informe del arnés |
| **tras `WBI0` sin sellar** (`corteWB`, esta sesión; el evento cayó a los **54 s** del `Done`) | `WBI0` `+0x800523b4` (1001 secciones, `0xa5cc000` B) | `LD3: Load Image WBI0 MODE#11 (RMEM lost)` → **sella** (`sellada: true`) en **35,7 s**; el interruptor **sí** apaga | `LD3: Load Image WBI1 MODE#11 (RMEM lost)` — arranca normal (240 s de tope, sin escalera) | ídem | `build/emu434/corteWB/{barrido.json,corte.nand,vm1,vm2,vm3}` (el `corte.nand` acaba en `WBI1` porque los tres fríos escriben: el estado al cortar lo dice el `LD3` del 1.er frío) |

**Conclusión del barrido**: de los cuatro cortes, **solo `prof` deja la escalera en bucle**. `invl`
(20 s) y `WBI0` (54 s) **se recuperan solos** en el primer frío (sellan en 110 s y 36 s), y el
interruptor apaga (no son un frío). Es la tabla de Loader3 leída al revés.

Detalle del corte de 45 s:

* `vm0/qemu.log`: instalación y principio de la escalera —
  `stage 2 — package wbi_memclr`, `power-on after OFF_BY_BIS (DDR kept, RMEM#27)` y
  `LD3: Load Image prof MODE#12 (RMEM kept): 1370 sections, 0x9963000 bytes, resume vector 0x800523a4`.
  **Ahí se corta** (batería fuera = QEMU fuera).
* `vm1|vm2|vm3/qemu.log`: los tres fríos, idénticos — `power-on (DDR and IRAM cleared)`,
  `L: check POWER[KEY_E#0 KEY_L#201 RMEM#0 …]`, `LD3: Load Image prof MODE#12 (RMEM lost): 1370
  sections, 0x9963000 bytes, resume vector 0x80026800` y el aviso
  `warning: sony-a6000: LD3: prof image with RMEM#0: the camera hangs resuming drivers; CPUs parked`.
* `arranque-1.png`: **640×480 de un solo color** (negro; `identify` + PIL: 1 color, 307 200 px).
  Es el invitado aparcado, no una pantalla pintada.
* `apaga: false` en los tres: la tecla ON/OFF **no apaga** (el invitado está aparcado y no atiende) —
  «hay que sacar la batería», reproducido.
* Además, dentro de un mismo frío Loader3 corre **dos veces** (segunda tanda de `L: check POWER…` al
  final de `vm1/qemu.log`): el vigilante del modelo reinicia el SoC aparcado y la escalera vuelve a
  entrar sola, que es el bucle literal.

Y el peldaño, en bytes (`build/emu434/corte45/nflasha5.bin`):

```
offset 0x00: 70 72 6f 66  5a 05 00 00  09 00 00 00  a4 23 05 80   → "prof", 1370 secc., vector 0x800523A4
```

## 4. `/setting` y `nflasha17`

Estado de la cámara (`build/cfw434/setting.log`, shell del actualizador, 21:51): `first_ssboot` **0 B**
presente, **sin** `iniok`, `init_bk.bak` **6 815 744 B**, 23 ficheros. Ese `init_bk.bak` es el corte que
deja `make_init_bk.sh` (`rm iniok; tar cvf /setting/init_bk.bak data/`) cuando `/setting` se llena:
6 815 744 = 83 clústeres del `init_bk.bak` de fábrica (1 346 048 B) + los 333 libres
([`docs/runbook-setting-llena.md`](../docs/runbook-setting-llena.md),
[`reports/emu-wbi-100/tema-18-usb-darwin.md`](../reports/emu-wbi-100/tema-18-usb-darwin.md) §2). Y el
`first_ssboot` de 0 B es el del paquete (`0800_appli/setting/first_ssboot`, 4 B `"UUG\n"`, md5
`4db1cb93…`) **sin los 4 bytes**: la entrada existe y el contenido no.

**Medido en el emulador, y no es la causa:**

1. `/setting` del modelo en el corte de 45 s (`build/emu434/corte45/setting/setting.img`): 23 ficheros,
   `iniok` **0 B presente**, `init_bk.bak` **1 350 656 B**, **5 472 256 B libres**, `first_ssboot`
   **no está**. O sea, el modelo **no** llena la partición como la cámara: su `data/` (lo que tarra
   `make_init_bk.sh`) es más pequeño.
2. Con `/setting` **casi llena a mano** (relleno de 5 300 000 B verificado por relectura, `igual: true`)
   y la cabecera `invl`, la escalera **avanza y sella igual**: `prof` `a4` → `prof` `ac` → `WBI0` `b4`
   → `SSBI Create Completed!` en **95,3 s** (`build/emu434/recupera-llena/recuperacion.json`). La
   partición llena **no** bloquea la escalera; lo único que cambia es que no se puede escribir `iniok`
   (que es la pantalla de fecha de la cámara, no el bucle).
3. `nflasha17` (`/android/data`) **no lo abre Loader3** para esta decisión: sus únicas entradas medidas
   son `nflasha5` sector 0, `Backup[0x510027]` y el bit 6 del PMIC (`FUN_c01f5614`, §2.1), y el
   único sistema de ficheros que monta es `nflasha2` (`LD3:Init FAT` → `FAT:Mounted partition 2`). Las
   apps borradas solo cambian lo que `syncandroid` marca en `/android/data/backup` (`ssboot.tta`), que
   **no** se consulta en la ruta `0x920143 → 0x92014f → warm/mem` (A7 §2.9 y C5 §H6 del 26-11).

Que el `/setting` del modelo no acabe lleno **sí** es una divergencia que hay que anotar (D-41): lo que
difiere es el **contenido de `/android/data`** con el que se tarra, no el modelo del apagado.

## 5. Receta de recuperación

**Qué hay que hacer** (idéntico a `scripts/cam/reinicia_escalera.py`, que ya existía para esto):

1. Escribir el miembro `0700_part_image/dev/nflasha5` del paquete (0x40000 B que empiezan por `invl`) en
   el **sector 0 de `/dev/nflasha5`**, desde la shell del actualizador y sin reinstalar nada.
2. Borrar `/setting/init_bk.bak` (libera 6,8 MB y deja que el siguiente apagado tipo 8 vuelva a crear
   `iniok`).
3. **No tocar la cámara** hasta que la escalera selle (ver la condición, abajo).

**Validado en el emulador, sobre la NAND que estaba en bucle** (`build/emu434/corte45/camara.nand`, la
de `prof` + `RMEM#0` que repite la escalera): `scripts/emu_pruebas/recupera_escalera_emu.py` escribe
`invl` **por el invitado** (mismo camino que la cámara: `nand.ko` + `a6kcopy`, 262 144 B,
md5 `d8ab240226a9cf86205d306f77d0e72c`, cabecera `69 6e 76 6c … bc 23 05 80`) y la enciende en frío:

```
stage 1 (loader)
stage 2 — kernel 3478912 B, initrd 4079616 B from NAND          ← con invl NO hay imagen (frío de verdad)
power-on after OFF_BY_BIS (DDR kept, RMEM#27)   →  LD3: Load Image prof MODE#12 … 0x800523a4   (paso 0)
power-on after OFF_BY_BIS (DDR kept, RMEM#27)   →  LD3: Load Image prof MODE#12 … 0x800523ac   (paso 1)
power-on after OFF_BY_BIS (DDR kept, RMEM#27)   →  LD3: Load Image WBI0 MODE#11 … 0x800523b4   (paso 2)
SSBI Create Completed!                                        →  WBI1 sellada
```

`sellada: true` a los **110,4 s** del encendido y **`apaga: true`** (el interruptor ya apaga, al revés
que en el bucle). Evidencia: `build/emu434/recupera-a/recuperacion.json` y
`build/emu434/recupera-a/recuperada-vm/qemu.log`.

**Condición exacta que debe cumplir la cámara** (deducida de lo medido, no de una suposición):

* **Batería llena** y cable **desconectado** durante la escalera: el apagado tipo 8 es el que fabrica la
  imagen y una caída de tensión lo corta; `BOM:chk lowbatt_off` es otra rama de apagado (no fabrica).
* **No tocar la cámara, no sacar la batería y no pulsar el interruptor** desde el encendido hasta que la
  escalera selle: **≥ 5 min** (el modelo tarda 110 s; ×2,7 de margen). Si se toca, se pierde la RAM
  retenida y se cae en el estado `prof` + `RMEM#0`, que es el bucle.
* Después de sellar, la cámara arranca de `WBI1` en ~15-20 s; el aviso de fecha seguirá apareciendo
  hasta que `iniok` se pueda escribir (por eso el paso 2 de la receta borra `init_bk.bak`).

**Si no se puede entrar en la shell del actualizador**: el mismo efecto lo da **reinstalar el `.dat` por
USB** (el actualizador reescribe `nflasha5` = `invl`), pero con `/setting` lleno la fase de aplicación
puede fallar con `0x1043` (`docs/runbook-setting-llena.md`) — no está medido en este emulador y queda
NO_VERIFICADO.

## 6. Lo que falta y lo que no está verificado

* **La lectura que cierra el caso**: `nflasha5` **sector 0** de la cámara. Es lo que imprime
  `python3 -u scripts/cam/reinicia_escalera.py <repo> <firmware.tar|.dat> --solo-leer` desde la shell
  del actualizador (`SECTOR0 | PELDAÑO`) y **no escribe nada**. Si dice `prof` (lo más probable, por el
  `init_bk.bak` de 6,8 MB y la falta de `iniok`), la historia de §2 y §3 es la de la cámara tal cual; si
  dice `invl`, el bucle es el mismo por el peldaño anterior.
* **NO_VERIFICADO**: hasta dónde llega la cámara en un arranque `prof` + `RMEM#0`. El modelo aparca las
  CPUs antes de pintar (pantalla negra); el usuario vio la pantalla de fecha **en el arranque anterior**
  (el del paso 1 con RAM retenida). No hay captura de la cámara en el estado aparcado.
* **NO_VERIFICADO**: que la cámara entre en la shell del actualizador con el bucle en marcha (sin SWD).
  El camino de `reinicia_escalera.py` supone la cámara ya en el actualizador.
* **NO_VERIFICADO**: el número exacto de ciclos que aguanta la NAND antes de que el `prof` se degrade
  (no se ha visto ningún error de ECC en el modelo).
* **Divergencias nuevas**, registradas en `../auditoria-427-codex/docs/emu/DIVERGENCIAS.md`: **D-40**
  (`prof` + `RMEM#0`: el modelo aparca las CPUs en `0x80026800` donde la cámara se cuelga),
  **D-41** (`/setting` del modelo no se llena como el de la cámara) y **D-42** (el Loader3 sustituto
  emite solo una parte del log del real).
* **No se ha tocado el modelo**: E1 se reproduce con el arnés tal como estaba; lo que faltaba era el
  **tiempo del corte** (20 s → antes de la escalera; 45 s → dentro del paso 1) y una herramienta que
  corte por evento.

## 7. Cómo se repite

```
sh scripts/emu_pruebas/prepara_maq.sh
export A6000_COMPLETO=~/.cache/a6000-emu/maq-pruebas
export A6000_DUMP=$HOME/Documents/a6000/sony-a6000-electronic-shutter/analysis/camera-dumps/nand-20261020/dev_nflasha.bin

# con el venv del repo: pmca-console necesita axmlparserpy (con el python3 del sistema, ModuleNotFoundError)
PY=$HOME/Documents/a6000/sony-a6000-electronic-shutter/.venv/bin/python

# 1. el bucle (instala, corta la batería donde el paso 1 empieza y enciende 3 veces en frío)
$PY scripts/emu_pruebas/barrido_escalera.py \
    build/cfw434/final/package-4.34/firmware_packed.dat build/emu434/corte45 \
    --evento 'LD3: Load Image prof' --ocurrencia 1 --arranques 3

# 2. el estado, en bytes: sector 0 de nflasha5 y /setting, por el invitado
$PY scripts/emu_pruebas/lee_estado_nand.py build/emu434/corte45/camara.nand \
    --nflasha5 build/emu434/corte45/nflasha5.bin
$PY scripts/emu_pruebas/lee_estado_nand.py build/emu434/corte45/camara.nand \
    --setting-carpeta "$PWD/build/emu434/corte45/setting"

# 3. la recuperación (invl por el invitado) y el encendido que tiene que sellar
$PY scripts/emu_pruebas/recupera_escalera_emu.py build/emu434/corte45/camara.nand \
    build/cfw434/final/package-4.34/firmware_packed.dat --salida build/emu434/recupera-a/camara.nand
```

Pruebas que fijan la tabla de peldaños (sin QEMU, 0,2 s): `python3 -m pytest tests/emu/test_escalera_peldano.py -q`.
