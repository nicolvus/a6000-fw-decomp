# Tema 34 — El anillo de boottime empieza por las líneas `L:` del cargador (BOOTTIME-TAKEOVER)

| | |
|---|---|
| Fecha | 1-12-2026 |
| Estado | **Cerrado** (causa exacta medida, parche de máquina, medida antes/después y test) |
| Parche | `scripts/emu/maquina/134-anillo-boottime-cargador.patch` (nuevo; aplica después de `17-loader3-fiel` y `121-anillo-boottime-etapa`) |
| Test | `tests/test_emu_wbi_34_boottime_takeover.py` (11 pasan, 2 se saltan: opt-in) |
| Evidencia | `analysis/emu-wbi-100/tema-34/` (con `SHA256SUMS`) |
| Árbol de trabajo | `$HOME/.cache/a6000-emu/ag34` (copia COW de `completo` + pila de `orden.txt` sin `132`, compilada con `ninja -j2`; un QEMU a la vez, matado por PID) |
| Cámara | **no se ha tocado** (todo sale de capturas ya versionadas) |

Etiquetas: **MEDIDO** (ejecutado en el emulador o leído en una captura, con ruta), **VERIFICADO EN
BYTES** (offset/fichero/registro), **INFERENCIA** (deducido del código o de los bytes, se dice de
dónde), **HIPÓTESIS**.

---

## 0. Resumen

Con la pila completa el anillo arrancaba en `fin = 0x12A` y las líneas `L:` del cargador no se
podían leer (tema 28 §7, tema 31 §2). El pendiente `BOOTTIME-TAKEOVER` suponía que faltaba modelar
en la placa el *takeover* del kernel (`boot_time_takeover`, `0x4018f328`). **No era eso.** Son dos
defectos del modelo, los dos medidos:

1. **El contador escrito encima de `fin`.** `a6k_bt_write()` (réplica de `c01fc2b8`, parche 17)
   publicaba `{cursor, contador}` como **dos palabras consecutivas en `hdr+8`**. En la cabecera,
   `+8` es el cursor y **`+0xC` es `fin`**; el contador vive en `+0x14`. Resultado: la primera línea
   del cargador dejaba `fin = contador+1` (= `0x12A`) y a partir de ahí `boot_time_add`
   (`0x4018eed8`) envolvía en cada registro y el anillo quedaba reducido a sus cuatro primeras
   ranuras (por eso `wpos` salía en `{0x18, 0x60, 0xA8, 0xF0}` y `count` congelado en 3).
2. **La DDR que encuentra el cargador no estaba perdida.** Con `RMEM#0` la cámara reanuda sobre una
   DDR **perdida**: su anillo empieza en la ranura `0x18` con `L: BOOT (VER 01.90)` y su klog dice
   `initialize logging buffer … nbit: 20(0x00000000)`. El modelo arrastraba los 297 registros del
   arranque anterior delante de las líneas del cargador (y su klog decía `keep`).

El *takeover* **no hay que modelarlo**: `check_boot_time_region` (`0x4018f34c`) termina llamando a
`boot_time_takeover` (`0x4018f3c0: bl 0x4018f328`), así que el kernel reanudado copia
`[hdr+8] → A[0x20]` por su cuenta (§2). Con la cabecera sana, la reanudación escribe **detrás** del
cargador sin que la placa toque nada.

Medido con el parche (`analysis/emu-wbi-100/tema-34/bt.bin`): cabecera `WCUN 0x18 0x8C70 0x1FFF8
0x40 0x1F3`, `bt.txt` empieza por las ocho líneas del cargador y detrás están los 499 registros de
la reanudación, con los ocho `EV OFF` (`act_cmp: 102`, **`act_cmp: 155`**, `f8`, `IM_RES_CMP ->
ACT_ALL`, `ON_CMP -> APP_ON`). El `diff_boottime` alinea los dos anillos **desde la primera línea**
con la cámara (§5).

---

## 1. Quién escribía en `fin` (MEDIDO)

Traza del modelo (instrumentación temporal del árbol, no va al repo; `sin-parche/qemu.log`):

```
t34 wbi_boot entrada  spa=0x91000000 slen=0x3c00000 mode=11 bt={WCUN,0x18,0x53a0,0x1fff8,0x40,0x129}
t34 bt_write cur=0x53a0 end=0x1fff8 cnt=297 ncur=0x53e8 "L: BOOT (VER 01.90)"
t34 bt_init  hdr={WCUN,0x18,0x53e8,0x12a,0x40,0x129} valida        <-- ¡fin ya es 0x12A!
t34 bt_write cur=0x18   end=0x12a   cnt=297 ncur=0x60   "L: log escape"
t34 bt_write cur=0x60   end=0x12a   cnt=297 ncur=0xa8   "L: load image"
...
t34 bt_write cur=0x18   end=0x12a   cnt=297 ncur=0x60   "L: Kernel Jump[MODE#11 NR_RES#0]"
```

* **MEDIDO**: el `fin = 0x12A` sale de la **primera** línea del cargador: en ese momento el
  contador valía `297` y el modelo escribió `297+1` en `+0xC`. `0x129 + 1 = 0x12A` es la firma
  exacta que dejaron medidas el tema 28 (`count=0x129`, `fin=0x12a`) y el tema 31.
* **MEDIDO**: desde ahí el cargador sólo usa las ranuras `0x18/0x60/0xA8/0xF0` y `L: normal load
  config` pisa el `L: BOOT` que había quedado en `0x53a0`. De ahí el `bt.txt` del tema 31: tres
  ranuras de la etapa 2 al principio, 292 de la etapa 1 detrás y **una sola** línea `L:`.
* **VERIFICADO EN BYTES** (Capstone sobre `vmlinux.bin` de `fw321`, base VA `0x40038000`):
  `boot_time_add` (`0x4018eed8`) lee el cursor de `A+0x20` (`A = 0x403a5d40`), envuelve a
  `[hdr+4]` si `cursor + texto + 8 > [hdr+0xC]` (`0x4018ef3c-0x4018ef48`), publica
  `[hdr+8] = A[0x20]` al final (`0x4018f068-0x4018f074`) y lleva el contador en `[hdr+0x14]`
  (`0x4018ef9c`: `ldr r8,[r6,#0x14]` … `strlo r8,[r6,#0x14]`). **`fin` no se toca nunca.**

---

## 2. El *takeover* del kernel no hay que modelarlo (VERIFICADO EN BYTES)

Desensamblado de las tres funciones del anillo (mismo `vmlinux.bin`):

| símbolo | VA | lo que hace |
|---|---|---|
| `boot_time_takeover` | `0x4018f328` | `ldr r3,=A ; ldr r2,[r3,#4] ; ldr r2,[r2,#8] ; str r2,[r3,#0x20]` → `A[0x20] = [hdr+8]` |
| `check_boot_time_region` | `0x4018f34c` | valida `WCUN`, cursores ≤ `fin` y alineados; si algo falla escribe `WCUN`, `+4 = +8 = 0x18`, `texto` y `contador = 0` (**no toca `fin`**); **y siempre acaba en `0x4018f3c0: bl #0x4018f328`** (llama al *takeover*) |
| `boot_time_resume` | `0x4018f3d0` | operación de `syscore`: si hay anillo, `bl #0x4018f34c` |

Es decir: **el kernel reanudado adopta por sí solo el cursor que dejó el cargador** en `[hdr+8]`,
porque el `syscore_resume` de la reanudación pasa por `boot_time_resume → check_boot_time_region →
boot_time_takeover`. El init del anillo (`0x40347fd0`) hace lo mismo: calcula
`fin = 0x18 + 0x48·((len-0x18)/0x48) = 0x1FFF8` y termina en la misma llamada
(`0x40348080: bl #0x4018f34c`).

**Consecuencia**: la hipótesis del tema 31 («haría falta modelar el *takeover* en la placa») queda
descartada con la medida de §5: con `fin` sano y la DDR perdida, la reanudación escribe en la
ranura 8 sin que la placa escriba ni una palabra en `A`. La placa sólo tenía que **dejar de
romper la cabecera**.

---

## 3. Lo que dicen las capturas de la cámara (MEDIDO)

| captura | cabecera del anillo | primeras ranuras | klog |
|---|---|---|---|
| `camera-dumps/20261128-reanudacion-normal/bt-0.bin` (reanudación) | `WCUN 0x18 0xC618 0x1FFF8 0x40 0x2BF` (704 ranuras) | `L: BOOT (VER 01.90)`, `L: load image`, `L: normal load config`, `L: check POWER[…]`×2, `L: check BACKUP[…]`, `L: Kernel Jump[MODE#11 NR_RES#0]`, `0: PM: resume start`, `1: calibrate_delay`… | `[2.641541] klog: initialize logging buffer: … nbit: 20(0x00000000)` |
| `camera-dumps/20261130-419-reflash/lectura/0001-203730/bt.bin` | `WCUN 0x18 0x19098 0x1FFF8 0x40 0x590` (1 424 ranuras) | idéntico (siete `L:` y detrás la reanudación) | `initialize … nbit: 20` y, 100 líneas después, `keep … nbit: 0` |
| `camera-dumps/20261128-411-bis/bt-encendio.bin` (frío) | `WCUN 0x18 0xA848 0x1FFF8 0x40 0x255` | `L: BOOT (VER 01.90)` primero | `initialize … nbit: 20` |

Dos lecturas que importan para el modelo:

* **`fin` es siempre `0x1FFF8`**, el valor de `c01fc314` / del early param del kernel. Ni el
  cargador ni la reanudación lo cambian.
* El klog de la reanudación **se inicializa** (`nbit: 20` = el búfer no valía): la DDR se perdió en
  ese arranque. Es la prueba independiente de que el cargador reanudó sobre memoria perdida (§4).
  Nota para el orquestador: el criterio que dejó el tema 21 para `ARNES-LOG-ESCAPE` («que salga
  `keep logging buffer`») **contradice a la cámara en la reanudación**; la línea fiel es
  `initialize … nbit: 20`. Con este parche el emulador ya la imprime (§5).

---

## 4. El parche

`scripts/emu/maquina/134-anillo-boottime-cargador.patch` (5 hunks, sólo `qemu/hw/arm/sony_a6000.c`):

1. **`a6k_bt_write`**: publica el cursor en `+8` y el contador en **`+0x14`**, con dos escrituras de
   4 B (antes: un almacén de 8 B que metía el contador en `fin`). Réplica fiel de `c01fc2b8`
   —**VERIFICADO EN BYTES** por el tema 7 §2— y coherente con lo que se lee en las tres capturas.
2. **`a6k_log_windows_wipe()`** (nueva): pone a cero las dos ventanas de `boottime=`/`klog.` que
   declara la línea de órdenes, resolviéndolas con el `a6k_log_windows()` del parche 121.
3. **Se barre la ventana antes de `a6k_ld3_boot()`**, es decir antes de la primera línea `L:`, y
   **sólo si `s->ddr_keep` es NULL** (la misma condición con la que `a6k_wbi_boot` decide que la DDR
   se ha perdido, `RMEM#0`). Con `RMEM#27` no se toca nada.
4. **La copia de las dos ventanas (parche 121) se toma justo antes del borrado**, no antes de las
   líneas: el cargador ya ha escrito `L: BOOT`, [`L: log escape`] y `L: load image`, y ésas son las
   que el kernel tiene que adoptar (las doce `wbimem=` de la cámara no cubren el anillo: la última
   acaba justo en `0x834C0000`). El resto de DDR se sigue borrando igual.

No cambia ninguna sección de la imagen, ni el vector de reanudación, ni el camino `RMEM#27`, ni el
`alog` (que sí cae dentro de un `wbimem=` y se sigue borrando, como la cámara).

Por qué es fiel y no más permisivo: el único estado que la placa pone a cero de más es el que la
cámara también pierde (lo dicen su cabecera —`L: BOOT` en la ranura 0— y su klog —`nbit: 20`), y el
cargador del modelo sigue escribiendo en el mismo sitio que el real (`c01fc314`/`c01fc2b8`).

---

## 5. Medida (MEDIDO)

Misma NAND (`ag21/arnes/bt419/e.nand`, la WBI 4.19 que selló la cámara), mismo árbol, mismo
lanzador; 90 s y una serie de volcados:

```
A6000_COMPLETO=$HOME/.cache/a6000-emu/ag34 .venv/bin/python run34.py \
  ~/.cache/a6000-emu/ag21/arnes/bt419/e.nand $A6000_COMPLETO/t34/r4-final \
  --segundos 90 --serie 2,4,6,10,20,40
```

| | sin el parche (tema 28 §7 · tema 31 §2 · `sin-parche/bt.bin`) | **con el parche** (`bt.bin`) | cámara (`bt-0.bin`) |
|---|---|---|---|
| cabecera | `WCUN 0x18 0xA8 0x12A 0x40 0x129` | `WCUN 0x18 0x8C70 0x1FFF8 0x40 0x1F3` | `WCUN 0x18 0xC618 0x1FFF8 0x40 0x2BF` |
| `fin` | **0x12A** (= `count`+1) | **0x1FFF8** | **0x1FFF8** |
| líneas `L:` al principio | 0 (`L: BOOT` pisada) | **8 seguidas, desde la ranura 0x18** | **7 seguidas, desde la ranura 0x18** |
| `L:` sueltas | 1 (`L: normal load config`) | 0 | 0 |
| registros legibles | 297 | 499 | 703 |
| `0: PM: resume start` | no | sí, ranura 8 | sí, ranura 7 |
| líneas `EV OFF` | **0** | **8** (`act_cmp: 102`, `155`, `f8`, `IM_RES_CMP -> ACT_ALL`, `ON_CMP -> APP_ON`…) | 12 (39 en la 419) |
| klog del invitado | `keep logging buffer` (nbit 0) | `initialize logging buffer … nbit: 20(0x00000000)` | `initialize logging buffer … nbit: 20(0x00000000)` |

Serie del anillo (`serie-cabeceras.txt`), que enseña el barrido y el arranque limpio:

```
ring-002: cabecera a cero            (DDR perdida, antes de que escriba nadie)
ring-004/006: WCUN 0x18 0x53a0 0x1fff8 0x129   (arranque anterior; lo barre el cargador)
ring-010: WCUN 0x18 0x0408 0x1fff8 0x000e      (cargador + primeros registros de la reanudación)
ring-020: WCUN 0x18 0x3858 0x1fff8 0x00c8
ring-040: WCUN 0x18 0x8c70 0x1fff8 0x01f3
```

Interesante y coherente con la cámara: a partir de `ring-010` el `wpos` **nunca baja**, o sea que la
reanudación sólo añade (el *takeover* del kernel funciona).

### Diff normalizado contra la cámara (`diff-camara-vs-emulador.txt`)

```
= A:1     L: BOOT (VER 01.90)                = B:1     L: BOOT (VER 01.90)
+ B:2     L: log escape   [LOADER]           (primera divergencia: el modelo añade esta línea)
```

Clases alineadas: `INIT_RESUME` 90/90, `PIN_NOTIFY` 18/18, `EV OFF:contador` 3/3,
`EV OFF:ACT_ALL` 1/1, `EV OFF:APP_ON` 1/1, `LOADER` 7/8 (la octava es `L: log escape`, §7). Los dos
anillos se pueden ya comparar línea a línea **desde la primera**, que era el objetivo.

Lo que sigue sin salir en el emulador es el caso CAM-418: `EV OFF:factor` (`add_off_factor: 0x13`)
y `EV OFF:inact_app` (`check: 0x1` → `0x1d` → `SUS_ERROR`) están en la cámara y no aquí. Eso es de
los temas 3/4/12 y ahora, por fin, es medible en cada arranque.

---

## 6. Cómo se ha comprobado (y qué no se ha hecho)

```
# árbol COW propio y pila completa (sin 132: no aplica, §7) con ninja -j2
cp -a --reflink=always ~/.cache/a6000-emu/completo ~/.cache/a6000-emu/ag34
A6000_COMPLETO=$HOME/.cache/a6000-emu/ag34 PATH=/tmp/t34/bin:$PATH bash montar34.sh   # = montar.sh

# el parche aplica en cualquier árbol prístino de la pila, sin fuzz
git apply --check 134-anillo-boottime-cargador.patch && patch -p1 --dry-run --fuzz=0 < …
# y el resultado es idéntico al binario medido (diff del .c)

# test (offline: capturas + artefactos + texto del parche)
.venv/bin/python -m pytest tests/test_emu_wbi_34_boottime_takeover.py -q   # 11 pasan, 2 se saltan
.venv/bin/ruff check tests/test_emu_wbi_34_boottime_takeover.py            # All checks passed
.venv/bin/python -m mypy tests/test_emu_wbi_34_boottime_takeover.py        # Success
```

* Un QEMU a la vez, `nice -n 10`, siempre con `free -m` ≥ 2 500 MB disponibles y **matado por PID**
  (`Sesion.para()` del arnés). No queda ningún `qemu-system-arm` de este tema.
* Las NAND y sus copias, siempre dentro de `$HOME/.cache/a6000-emu/ag34` (nunca `/tmp`: no admite
  reflink).
* Cámara: no se ha tocado. No se ha flasheado, ni escrito en la SD, ni en la NVRAM.

---

## 7. Límites y lo que queda abierto

1. **Las líneas del cargador no son idénticas a las de la cámara** (nuevo pendiente propuesto,
   `BOOTTIME-LINEAS-PARAM`): el modelo imprime `L: log escape` y `RMEM#FFFFFFFF … R_REQ#1
   KEY_L#21`, la cámara `RMEM#0 … R_REQ#0 H/C#0 KEY_L#201` y **sin** `log escape`. Es la única
   divergencia que queda en las ocho primeras líneas (`diff-camara-vs-emulador.txt`). Viene de
   `a6k_wbi_boot`, que llama a `a6k_ld3_boot(s, true, …)`/`a6k_ld3_jump(…, r_req=true, …)` con
   `r_req` fijo y con el `rmem` que le pasa `a6k_off_factor()`; se cierra decidiendo de dónde sale
   `R_REQ` en `MODE#11` (Backup `0x51001E`/PMIC) y midiendo la línea en los tres arranques de
   `20261128-411-bis` (allí `R_REQ#0`).
2. **`ARNES-LOG-ESCAPE`**: su criterio («`keep logging buffer`») hay que reescribirlo, porque la
   cámara **inicializa** el klog al reanudar (§3). Con este parche el emulador imprime la línea de
   la cámara.
3. **El caso CAM-418** (`add_off_factor: 0x13` → `0x1d` → `SUS_ERROR`) sigue sin reproducirse:
   ahora se ve el anillo entero de la reanudación y se puede comparar hasta `act_cmp: 155`, así que
   el hueco es de los temas 3/4/12, no del anillo.
4. **Integración** (para el orquestador, no tocado por este tema): `132-lc-start.patch` **no
   aplica** sobre la pila de `orden.txt` (3 de 4 hunks fallan) y `130-termica-traza.patch` **no
   está** en `orden.txt`, así que `montar.sh` aborta con «no está en orden.txt». Yo he montado con
   una lista privada sin `132`. Mi línea (`134-…`) sí está añadida a `orden.txt`, la última, para
   que el parche entre en la pila.
5. Medido sólo con la NAND de la 4.19 reflasheada (`bt419`). La 4.11 genuina y la 4.20 sellada en el
   PC no se han vuelto a arrancar en esta sesión.

---

## 8. Ficheros

| Fichero | Qué |
|---|---|
| `scripts/emu/maquina/134-anillo-boottime-cargador.patch` | **nuevo**, el parche de máquina (5 hunks) |
| `scripts/emu/maquina/orden.txt` | **+1 línea**, la de este parche (la última) |
| `tests/test_emu_wbi_34_boottime_takeover.py` | **nuevo**, 13 casos (11 pasan, 2 se saltan) |
| `analysis/emu-wbi-100/tema-34/bt.bin`, `bt.txt`, `klog.bin`, `klog.txt`, `qemu.log` | arranque de 90 s **con** el parche |
| `analysis/emu-wbi-100/tema-34/sin-parche/` | el mismo arranque **sin** el parche (reproducción del defecto) |
| `analysis/emu-wbi-100/tema-34/serie-cabeceras.txt` | cabecera del anillo a 2/4/6/10/20/40 s |
| `analysis/emu-wbi-100/tema-34/diff-camara-vs-emulador.txt` | `diff_boottime.py comparar` contra `20261128-reanudacion-normal` |
| `analysis/emu-wbi-100/tema-34/SHA256SUMS` | hashes de todo lo anterior |

Comandos de reproducción (raíz del repo):

```
A6000_COMPLETO=$HOME/.cache/a6000-emu/<tu árbol> .venv/bin/python scripts/emu/completa.py registro \
  <NAND con la WBI sellada> /tmp/t34/reg --segundos 90
head -9 /tmp/t34/reg/bt.txt          # L: BOOT … L: Kernel Jump[MODE#11 NR_RES#0]
.venv/bin/python scripts/wbi/diff_boottime.py comparar \
  analysis/camera-dumps/20261128-reanudacion-normal analysis/emu-wbi-100/tema-34 --ventana 24
.venv/bin/python -m pytest tests/test_emu_wbi_34_boottime_takeover.py -q
```

## 9. Enlaces

- Antecedente del anillo que sobrevive al borrado: [`tema-21-anillo-boottime.md`](tema-21-anillo-boottime.md)
  (§7, donde quedó abierto el *takeover*), [`tema-28-pila-arranque.md`](tema-28-pila-arranque.md) (§10.1)
  y [`tema-31-cola.md`](tema-31-cola.md) (§2, medida del defecto).
- Formatos del cargador (`c01fc314`, `c01fc2b8`) verificados en bytes: [`tema-07-loader3.md`](tema-07-loader3.md) §2.
- Layout del anillo y primera medida del emulador: [`tema-08-boottime.md`](tema-08-boottime.md).
- Herramientas: `scripts/wbi/diff_boottime.py`, `scripts/emu/completa.py`, `scripts/emu/montar.sh`.
