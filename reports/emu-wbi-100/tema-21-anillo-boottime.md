# Tema 21 — El anillo de `boottime` sobrevive al salto de etapa, como en la cámara

| | |
|---|---|
| Fecha | 30-11-2026 |
| Estado | **Cerrado** (causa exacta, parche, medida y test) |
| Parche | `scripts/emu/maquina/121-anillo-boottime-etapa.patch` (nuevo; aplica tras `01-` y es independiente de `17-`) |
| Test | `tests/test_emu_wbi_21_anillo_boottime.py` (11 casos) |
| Evidencia | `analysis/emu-wbi-100/tema-21/` (con `SHA256SUMS`) |
| Herramientas | `scripts/emu/completa.py registro`, `scripts/wbi/diff_boottime.py`, gdbstub de QEMU (watchpoints) |

Etiquetas: **MEDIDO** (leído en una captura o ejecutado en el emulador, con ruta), **VERIFICADO EN BYTES** (offset/fichero/registro), **INFERENCIA** (deducción desde el código o los bytes), **HIPÓTESIS** (a probar y cómo).

## 0. Resumen

La oleada 1 dejó medido que el anillo del emulador (`0x834C0000`) se llenaba en la etapa 1 y se
perdía al saltar a la etapa 2, y que la cabecera nueva quedaba con `fin = 0`: desde ahí toda
escritura pisaba la ranura `0x18` y sólo se leía `EV PIN_NOTIFY`. **El que borraba no era software
invitado**: era la propia placa emulada, en el camino `LD3: Load Image` del WBI con `RMEM#0`, que
ponía a cero los **1 GiB** de DDR con `address_space_set()` y después restauraba las secciones de
la imagen. Al no cubrir ninguna sección el anillo, se quedaba a cero. La cámara no hace eso: sus
doce regiones `wbimem=` no cubren `0x834C0000` (la última acaba justo ahí) y el anillo que escribe
Loader3 antes de `L: load image` lo adopta el kernel. El parche conserva los dos anillos
(`boottime` y `klog`) alrededor de ese borrado. Medido después: cabecera `fin = 0x1FFF8`, `wpos`
creciendo a `0xDD28`, **786 entradas** (297 del arranque de la etapa 1 + 489 de la reanudación),
8 líneas `EV OFF` legibles y el `klog` con `keep logging buffer` en vez de `initialize`.

## 1. Quién borra: la placa, no el invitado (MEDIDO + VERIFICADO EN BYTES)

El árbol montado por `scripts/emu/montar.sh` (base 28455f9 + `scripts/emu/maquina/*.patch`) tiene,
en `qemu/hw/arm/sony_a6000.c`, el sustituto de Loader3 para la imagen de arranque cálido
(`a6k_wbi_boot`, el que imprime `LD3: Load Image WBI1 MODE#11 (RMEM lost)`). En el bloque
`/* DDR as the bootloader found it */`:

```c
    if (s->ddr_keep) {
        address_space_write(as, A6K_DDR_BASE, MEMTXATTRS_UNSPECIFIED, s->ddr_keep, A6K_DDR_SIZE);
    } else {
        address_space_set(as, A6K_DDR_BASE, 0, A6K_DDR_SIZE, MEMTXATTRS_UNSPECIFIED);  /* 1 GiB a cero */
    }
```

* **MEDIDO (gdbstub de QEMU).** Con cuatro watchpoints de escritura puestos sobre el anillo
  (`0x434C0000` = PA `0x834C0000` en el mapa lineal del kernel, `+0xC` = `fin`, `+0x100`, y el
  `klog` en `0x434E0000`) desde la primera instrucción (`-S`), **ninguno disparó** al borrarse la
  región: no hay ninguna escritura de CPU a esas direcciones que explique el cero. Las únicas
  escrituras de CPU que se ven en toda la sesión son las dos del propio driver, y cada una en su
  corrida: el `str` de `fin` del init (`pc=0x40348058`, `846` paradas en 70 s; ver §2) y el `str`
  del mágico de `check_boot_time_region` (`pc=0x4018F3AC`, con `r12=0x4E554357`). Un borrado con
  `address_space_set()` en el host no pasa por la CPU emulada: por eso no lo ve ningún watchpoint
  y por eso no hay "instrucción" invitada que citar.
* **VERIFICADO EN BYTES**: la rama existe en el árbol montado y es la única que escribe DDR a cero
  en ese camino (`a6k_boot_reset` sólo borra con `A6K_RESET_POWER`, y aquí el reset es `SOC`).
* **MEDIDO (log de la placa)**: `sony-a6000: LD3: Load Image WBI1 MODE#11 (RMEM lost): 1007
  sections, 0xa5e3000 bytes, resume vector 0x800523bc`
  (`analysis/emu-wbi-100/tema-21/emulador-20261130-419-corregido/qemu.log`). Es decir: 1 GiB a
  cero y después 173 MB de secciones; el anillo no está entre ellas.
* **INFERENCIA (por qué no se notó antes)**: el invitado sigue vivo después (el kernel reanuda),
  así que el cero parece "cosa del kernel". El volcado de la oleada 1
  (`analysis/emu-wbi-100/tema-08/emulador-20261130-419/bt-despues-del-reset.bin`) es el estado
  posterior: cabecera `WCUN 0x18 0x18 0x00000000 0x40 0xD4`, una sola cadena legible.

Confirmación por el otro lado (**MEDIDO**): ese mismo borrado se lleva por delante el `klog`, y
por eso el kernel de la etapa 2 arranca su `klog` desde cero y lo dice:
`[ 0.006534] klog: initialize logging buffer: 0x00020000@0x834e0000, magic wrong nbit: 20(0x00000000)`
(`analysis/emu-wbi-100/tema-08/emulador-20261130-419/klog-despues-del-reset.bin`).

## 2. Por qué `fin = 0` deja el anillo inservible (VERIFICADO EN BYTES)

El driver del anillo vive en el kernel de Sony, en `.text` (`docs/reference/kernel_syms.txt` del
árbol montado). Desensamblado con Capstone sobre `…/nflasha3_unpacked_unpacked/vmlinux.bin`
(base VA `0x40038000` = offset 0, `_stext = 0x40038160`):

| Símbolo | VA | Qué hace |
|---|---|---|
| `boot_time_add` | `0x4018EED8` | escribe el registro en `hdr + A[0x20]`; si `A[0x20]+texto+8 > [hdr+0xC]` **envuelve** a `[hdr+4]` (`0x4018EF3C`–`0x4018EF48`) y el registro se escribe igual en el cursor viejo; al final publica `[hdr+8] = A[0x20]` (`0x4018F074: str r2,[r3,#8]`) e incrementa `[hdr+0x14]` |
| `check_boot_time_region` | `0x4018F34C` | valida `[hdr+0] == "WCUN"`, cursores `≤ [hdr+0xC]` y alineados a 4; si algo falla escribe `[hdr+0]="WCUN"`, `[hdr+4]=[hdr+8]=0x18`, `[hdr+0x10]=A[0]`, `[hdr+0x14]=0`. **No toca `[hdr+0xC]`** |
| `boot_time_resume` | `0x4018F3D0` | op de reanudación (syscore): sólo llama a la anterior |
| init del anillo | `0x40347FD0` (`.init.text`), early param en `0x40347F2C` | lee `boottime=<len>@<pa>` con `memparse`, calcula `fin = 0x18 + floor((len-0x18)/(texto+8))·(texto+8)` (`0x40348050`–`0x40348058`), publica `A[0]=texto`, `A[4]=pa-0x40000000`, `A[8]=ranuras`, y llama a `check_boot_time_region` |

Consecuencias, todas **MEDIDAS** en los volcados:

* Con `len = 0x20000` y `texto = 0x40`, `fin = 0x1FFF8` — el mismo valor que escribe Loader3
  (`c01fc314`, tema 7 §2) y el que tienen las tres capturas de la cámara
  (`bt-encendio.bin`, `bt.bin` 4.11 y 4.19).
* Con `fin = 0`, `0x18 + 0x48 > 0` siempre: **todas** las entradas se escriben en `0x18`, y
  `[hdr+8]` (el cursor publicado) no avanza nunca. El contador sí sube, porque la resta
  `fin - start` es de 32 bits **sin signo** (`rsb`, `0x4018EFA0`) y da `0xFFFFFFE8 / 0x48`, un
  número enorme: de ahí el `count = 0xD4` con una sola cadena legible.
* `check_boot_time_region` no devuelve el `fin` que falta: si el anillo se ha borrado, la
  cabecera queda *reparada pero inservible* (`fin = 0`). Eso es exactamente lo que se veía.

## 3. Por qué la cámara no lo borra (MEDIDO en capturas + la propia línea de órdenes)

* **MEDIDO**: en la cámara, un encendido **en frío** deja el anillo con las líneas del cargador y
  del kernel: `analysis/camera-dumps/20261128-411-bis/bt-encendio.bin` empieza por
  `L: BOOT (VER 01.90)` y su cabecera es `WCUN 0x18 0xA848 0x1FFF8 0x40 0x255`
  (**VERIFICADO EN BYTES**). O sea: el salto cargador→kernel no borra nada y `fin` es válido.
* **MEDIDO**: la 4.19 de la cámara (`…/20261130-419-reflash/lectura/0001-203730/bt.bin`) lleva
  `fin = 0x1FFF8` y dos ciclos dentro (`wpos = 0x19098`).
* **VERIFICADO EN BYTES** (línea de órdenes de la cámara, la misma que modela la placa en
  `sony_a6000.c:126-127`): `boottime=0x20000@0x834C0000 klog.addr=0x834E0000 klog.size=0x20000
  alog.addr=0x8345ffc0 alog.size=0x60040 …`. Los doce `wbimem=` de esa misma línea **no** cubren
  `0x834C0000` ni `0x834E0000`: el último (`wbimem=0x500000@0x82FC0000`) acaba exactamente en
  `0x834C0000`. El `alog`, en cambio, **sí** cae dentro de ese `wbimem` y por eso la cámara lo
  borra en frío: en el parche se conserva sólo los dos anillos, nunca el `alog`.
* **INFERENCIA**: el cargador escribe la cabecera y sus `L:` *antes* de cargar la imagen, y la
  imagen no incluye esa ventana; por eso el kernel, al arrancar, encuentra un `WCUN` válido, el
  early param recalcula el mismo `fin` y `check_boot_time_region` no repara nada.
* **MEDIDO** (testigo independiente, tras el parche): el kernel lo dice en su `klog`:
  `[ 0.004337] klog: keep logging buffer: 0x00020000@0x834e0000, magic wrong nbit: 0`. Antes
  decía `initialize logging buffer` (§1). Ese "keep" es el mismo mecanismo que pide
  `ARNES-LOG-ESCAPE`: se cumple solo cuando el contenido sobrevive. **HIPÓTESIS** (para ese
  pendiente): que el criterio de cierre consista en comprobar justo esta línea, que ahora sale.

## 4. El parche

`scripts/emu/maquina/121-anillo-boottime-etapa.patch` (114 líneas, sobre
`qemu/hw/arm/sony_a6000.c`, aplica limpio tras `01-loader3-escalera-wbi.patch`; comprobado
también **en los dos órdenes** respecto a `17-loader3-fiel.patch`, `patch --dry-run` rc=0):

1. Dos funciones nuevas junto a `a6k_wbi_boot`: `a6k_cmd_u32()` (lee un número de la línea de
   órdenes) y `a6k_log_windows()` (resuelve `boottime=<len>@<pa>` y `klog.addr=`/`klog.size=`,
   valida con `a6k_ddr_range` y, opcionalmente, **guarda** el contenido).
2. En `a6k_wbi_boot`, antes del borrado: `int nlog = a6k_log_windows(s, logs, true);`
3. Después del bloque `if (s->ddr_keep) … else { clear }`: repone cada ventana con
   `address_space_write()` y libera.

No toca ninguna otra rama: el camino con `ddr_keep` (RMEM retenida) sigue restaurando la DDR
entera como antes, y el `prof` con `RMEM#0` sigue aparcando las CPUs. Tampoco cambia el número de
secciones ni el vector de reanudación.

Por qué es fiel y no más permisivo: los dos anillos son precisamente los dos bufers que la línea
de órdenes declara **fuera** de todo `wbimem=`; el `alog`, que sí está dentro, se sigue borrando.
El resto de DDR (módulos, ventanas `wbimem`, estantería de la etapa 1) se sigue poniendo a cero.

## 5. Medida después del parche

Comando (**MEDIDO**):

```
A6000_COMPLETO=$HOME/.cache/a6000-emu/ag21 .venv/bin/python scripts/emu/completa.py registro \
  $HOME/.cache/a6000-emu/ag21/arnes/t21/e419.nand /tmp/t21/reg60b --segundos 60
```

| | Sin parche (tema 8) | Con parche 121 |
|---|---|---|
| cabecera `bt` | `WCUN 0x18 0x18 0x00000000 0x40 0xD4` | `WCUN 0x18 0xDD28 0x1FFF8 0x40 0x312` |
| cadenas `bt.txt` | 2 (`WCUN` + 1) | 817 |
| entradas hasta `wpos` | 1 legible de 0xD4 contadas | 786 = 297 etapa 1 + 489 reanudación |
| líneas `EV OFF` legibles | 0 | 8 (incluye `IM_RES_CMP -> ACT_ALL`, `act_cmp` 102/155/f8, `ON_CMP -> APP_ON`) |
| `klog` | `initialize logging buffer`, 1 línea | `keep logging buffer`, 290 líneas (183 de la etapa 1 + 107 de la reanudación, que empieza en `WARMBOOT`) |

Reparto completo en `analysis/emu-wbi-100/tema-21/reparto-etapas.txt`. Las tres primeras entradas
del anillo corregido son `0: setup_arch`, `0: vfs_caches_init_early()`, `0: mem_init()` (etapa 1)
y las de la reanudación empiezan en `0: PM: resume start` (**MEDIDO**). Con esto se cumple el
criterio de cierre que dejó el tema 8 (`bt.txt` con ≥ 300 líneas de la reanudación —489—, `fin ≥
0x1FFF8` y `wpos` creciendo) y queda satisfecho el criterio 1 de la oleada (poder ver `EV OFF` en
el emulador).

### Comparación normalizada cámara 4.19 vs emulador (con `diff_boottime.py`)

`analysis/emu-wbi-100/tema-21/diff-camara419-vs-emulador-desde-IM_RES_CMP.txt` (**MEDIDO**):

```
  = A:1   1:  92 M  EV OFF IM_RES_CMP -> ACT_ALL       = B:1   3:  92 M  EV OFF IM_RES_CMP -> ACT_ALL
  = A:2   0:  94 B  Ia 094_act_all                      = B:2   0:  94 B  Ia 094_act_all
  …
  = A:14  0:  94 M  EV OFF: act_cmp: 155, act_count:1   = B:14  0:  94 M  EV OFF: act_cmp: 155, act_count:1
  - A:15  2:   3 B  LC start.                          [LC]
  - A:16  2:  92 M  EV OFF add_off_factor: 0x13        [EV OFF:factor]
  (B no tiene nada en ese punto)
```

**Lo que arregla este tema**: la reanudación del emulador ya se puede leer y alinear con la de la
cámara hasta el hito `act_cmp: 155`. **Lo que sigue faltando** (y ya no es de este tema): el
`LC start.` y el `add_off_factor: 0x13` que la 4.19 mete justo ahí (térmico de caja, tema 3/4/12),
y detrás `go inact_app(active) by check: 0x1`, `0x1d` y `SUS_ERROR`. En el emulador la reanudación
sigue derecha hasta `ON_CMP -> APP_ON`. Con el anillo legible ese hueco es ahora medible en cada
arranque, que era el objetivo.

## 6. Cómo se ha comprobado que no es el kernel el que borraba

1. Se arrancó QEMU con `-S` (invitado parado) y `-gdb tcp:127.0.0.1:1234`; en una segunda corrida
   sin `-S` se repitió para ver la otra escritura (`watchpoints-gdbstub-434c0008.log`).
2. Cliente RSP mínimo en Python (`Z2` = watchpoint de escritura) sobre `0x434C0000` (mágico),
   `0x434C000C` (`fin`), `0x434C0100` y `0x434E0000` (`klog`), y `c` en bucle registrando
   `pc/lr/r0-r3` de cada parada (`analysis/emu-wbi-100/tema-21/watchpoints-gdbstub.log`).
3. Resultado: **846 paradas, todas en `pc=0x40348058`** (el `str` de `fin` del init del kernel);
   ninguna en la zona del `memset` ni al borrarse la región. El cero de la oleada 1 no lo produce
   ninguna instrucción invitada.

Efecto colateral útil: esas paradas prueban dos cosas. (a) El init del anillo calcula
`fin = 0x1FFF8` de verdad (`r0 = 0x71C = 1820` ranuras con `len = 0x20000`, §2) y **lo escribe**;
con el árbol sin parche ese valor se pierde porque la placa borra DDR *después*, en el
`Load Image`. (b) En esta NAND el invitado de la etapa 1 repite ese init ~12 veces por segundo
(`846` paradas en 70 s, cada 83 ms) mientras el cargador no llega a saltar; es un bucle del
invitado que no toca este tema y no se ha investigado. La escritura del `fin` desaparece en
cuanto el `.init.text` se libera: en la etapa 2 sólo queda `boot_time_resume`, que no lo repone.
Por eso el parche tiene que conservar la cabecera, no reescribirla.

## 7. Límites y lo que queda abierto

* **No** se ha probado la combinación con `17-loader3-fiel.patch` (las siete líneas `L:` del
  cargador) en QEMU: los dos parches aplican en cualquier orden (**MEDIDO** con `patch --dry-run`),
  pero falta medir el árbol con los dos y comprobar que además de conservarse el anillo aparecen
  `L: BOOT (VER 01.90)` … `L: Kernel Jump[MODE#11]` como primera entrada. Criterio de cierre:
  `bt.txt` empieza por `L: BOOT (VER 01.90)` y las 297 entradas de la etapa 1 siguen detrás.
  Es el primer paso de la integración del tema 7.
* El `wpos` de la etapa 2 sale del `A[0x20]` que trae la imagen sellada en el PC (BSS del kernel
  restaurada), no del `[hdr+8]`. En esta medida coincidió (la ventana quedó a cero y el kernel
  escribió desde la ranura 0 del cargador: `0xDD28 = 0x18 + 786·0x48`). Si alguna vez no coincide,
  el anillo se reescribirá desde media tabla: **HIPÓTESIS** de que en la cámara lo resuelve
  `boot_time_takeover` (`0x4018F328`, copia `[hdr+8]` a `A[0x20]`), que sólo se llama desde
  `cxd90014_pm_enter` (`0x40052298`) y por tanto llega con la imagen de suspensión. Se probaría
  sellando en el PC con la ventana ya escrita.
* La ventana del anillo está dentro de `memrsv=0x13B1000@0x82D90000`, así que el kernel no la
  reparte; los tests lo fijan para que nadie mueva el anillo fuera de ahí sin enterarse.
* No se ha tocado la cámara, ni firmware, ni NAND real: todo sale de capturas ya versionadas y de
  un árbol COW propio (`$HOME/.cache/a6000-emu/ag21`).

## 8. Ficheros

| Fichero | Qué |
|---|---|
| `scripts/emu/maquina/121-anillo-boottime-etapa.patch` | **nuevo**, el parche de máquina |
| `tests/test_emu_wbi_21_anillo_boottime.py` | **nuevo**, 11 casos: modelo del escritor, artefactos y el parche |
| `analysis/emu-wbi-100/tema-21/emulador-20261130-419-corregido/` | `bt.bin`, `bt.txt`, `klog.bin`, `klog.txt`, `qemu.log` del arranque de 60 s con el parche |
| `analysis/emu-wbi-100/tema-21/diff-camara419-vs-emulador-*.txt` | tres diffs normalizados contra la 4.19 de la cámara |
| `analysis/emu-wbi-100/tema-21/reparto-etapas.txt` | reparto etapa 1 / reanudación del anillo corregido |
| `analysis/emu-wbi-100/tema-21/watchpoints-gdbstub*.log` | las dos sesiones de watchpoints del §6 |
| `analysis/emu-wbi-100/tema-21/SHA256SUMS` | hashes de todo lo anterior |

Comandos de reproducción (raíz del repo):

```
A6000_COMPLETO=$HOME/.cache/a6000-emu/ag21 .venv/bin/python scripts/emu/completa.py registro \
  <NAND con el 4.19 sellado> /tmp/reg --segundos 60
.venv/bin/python scripts/wbi/diff_boottime.py comparar \
  analysis/camera-dumps/20261130-419-reflash/lectura/0001-203730 \
  analysis/emu-wbi-100/tema-21/emulador-20261130-419-corregido --desde IM_RES_CMP --ventana 24
.venv/bin/python -m pytest tests/test_emu_wbi_21_anillo_boottime.py -q
```
