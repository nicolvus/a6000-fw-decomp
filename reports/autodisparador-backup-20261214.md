# El Backup del invitado: cómo lo lee, qué copia vive en `0x82EC0000` y por qué la fila 15 sigue en DIFIERE

14-12-2026. Continúa [`autodisparador-qemu-20261213.md`](autodisparador-qemu-20261213.md) §9 (fila 15 de
[`fidelidad-emulador-cfw-20261212.md`](fidelidad-emulador-cfw-20261212.md)) y las divergencias **D-43az** y
**D-43ba**. Sin cámara física, sin push. Siete arranques de la máquina completa y una corrida del arnés con
seis ventanas (`build/emu435/autodisp/`), una QEMU a la vez, `sh scripts/agent/pesado.sh -m 4G`, QEMU
apagada al acabar. El motor es `$A6000_COMPLETO=~/.cache/a6000-emu/emu-fidelidad` (`maq-ae` es un enlace a
él), que es el árbol contra el que se corrieron `a3`-`a7`.

## 1. En diez líneas

1. **La copia de RAM del Backup sí es el fichero.** En un arranque en frío, a los **2,39-2,51 s** la copia
   de `0x82EC0000` es **byte a byte** `/setting/Backup.bin`: 0 diferencias en 852 647 B, cabecera,
   `Data_CalChecksum` `0x0575562e` y tabla de propiedades incluidos (`probe/p1/copia-a-t2.51.bin` frente a
   `backup-N.bin`; `probe/p1/muestras.json`, `probe/p2/muestras.json`).
2. **Quien la deja ahí es el invitado**, en `stage 1` (`provision/loader.sh` → `a6kcopy -backup`), no el
   sub-micro: en el modelo no hay ninguna otra escritura a `0x82EC0000` (barrido de
   `scripts/emu/maquina/*.patch`). El sub-micro no publica nada parecido.
3. **La WBI no la pisa**: `0x82EC0000` no cae en ninguna de las 1 033 secciones de la imagen
   (`camara.nand` → `nflasha5`, `nsec` 1 033, hueco `0x82eb6000`-`0x82fc0000`), y el descriptor `A6KW` la
   mete en la lista de `keep` (`loader.sh`: `$BKPA $BKL`), así que sobrevive al `memclr` de la DDR.
4. **Donde se rompe de verdad: la reanudación caliente.** Un encendido HOT salta `stage 1`
   (`a6k_boot_reset`), así que nadie refresca la copia y la DDR conserva la del encendido anterior; en la
   cámara, Loader3 la recarga del NAND en **cada** arranque (frío o reanudación)
   ([`emu-wbi-100/tema-06-backup.md`](emu-wbi-100/tema-06-backup.md) §4).
5. **El ajuste de 4 B no se podía escribir desde el modelo**: `181` exigía `ptr >> 24 == 1`, y
   `0x010708FF` (el periodo del tick) mide 4. `pon_en_ram` se negaba antes de mandar la orden.
6. **Arreglado con el parche `211`** (`scripts/emu/maquina/211-backup-4b-y-carga.patch`): la escritura
   acepta 1, 2, 4 u 8 B con el tamaño comprobado contra la tabla, el `qom-get /machine backup` informa la
   copia viva (`ck`/`suma`/`ok|stale`) y `-M ...,backup-carga=RUTA` hace la copia de Loader3 en **cada**
   encendido (frío y caliente), apagado por omisión.
7. **El límite de la fila 15 no era la lectura del Backup.** En `r1` —ajuste `0x107010E=00` leído de vuelta,
   pantalla de disparo a los 57,6 s, seis ventanas armadas— la puerta `0x67DBF0` hace **8 búsquedas**, la
   rama del modo 2 `0x67DD3A` **5**, el armado `0x67DE2A` **0**, el CMP `0x66DE44` **0** y el tick
   `0x67E2F6` **0**; un pulso = `S2REQ` 1, `EXP_READY` 1 y **1 JPEG a los 2,0 s**.
8. **La causa es el campo `[+0x19c]` del objeto, y es de ejecución**: solo lo escriben dos funciones
   (`0x688684` ← llamante único `0x68b608`; `0x6899dc` ← llamante único `0x68a114`), ninguna está en la
   tabla de 151 casos del despachador `0x69C608`, y en `r1` la ventana de `0x688684` se armó en una copia
   distinta de la que pulsa (`0x87581684` frente a `0x8a726bf0`, tres bases).
9. **El invitado escribe el intervalo**: `0x10708FF` sale `00c8b2d3` (13 152 723 ms) en `r1`, del orden del
   valor que trae el Backup de la cámara (`00c8f291`, 13 172 369 ms) — o sea, lo pone el *software*, no el
   fichero, y el valor del chip no es el que el invitado usa.
10. **Fila 15: `DIFIERE`, causa `ejecución`** (no `emulador` genérico): ya están descartados la lectura del
    fichero, la copia en RAM y la palanca del ajuste; falta la traza de la cámara de `0x688684`/`[+0x19c]`
    en el instante de pulsar.

## 2. Cómo lee el invitado el Backup, en bytes

| Paso | Quién | Evidencia |
|---|---|---|
| 1. `/setting/Backup.bin` vive en la FAT de `nflasha2`; su **palabra 0 es la PA** donde va la copia (`0x82EC0000`) | cabecera del fichero (`backup-N.bin` `+0x0` = `00 00 ec 82`) | `build/emu435/autodisp/backup-N.bin` |
| 2. **Loader3** copia el fichero entero a esa PA en **cada** encendido | en el modelo, `stage 1` del invitado: `a6kcopy -backup /mnt/setting/Backup.bin` (`provision/loader.sh:39`) | `probe/p1/muestras.json` (t=2,51 s, `suma == ck`) |
| 3. La imagen WBI **no** trae esa región y el descriptor la conserva | `keep[]` = `{0x80000000 0x20000, 0x82EC0000 0xD02A7, …}`; `0x82EC0000` fuera de las 1 033 secciones | `loader.sh:104`, `sony_a6000.c` `a6k_wbi_boot`, tabla de `nflasha5` |
| 4. `backup.ko` valida cookie (`0xAAAAAAAA`) y revisión y **monta los punteros** sobre la copia de RAM | `backupfile_init` `0x53e4`, `Data_init` | `reports/emu-wbi-100/tema-06-backup.md` §2 y §4 |
| 5. El userland lee por `Backup_read`, con los ids literales en el módulo: `0x688778` = `0e 01 07 01` (`0x0107010E`), `0x68877C` = `ff 08 07 01` (`0x010708FF`), `0x688780` (`0x01070900`) | `pvt_ActionSetSelfTimerModefromBackup` `0x688684` | `build/cfw435/stage/files/lib/libObj.so`; `reports/rea-autodisparador-20261213.md` §c |
| 6. **Nada del sub-micro**: el micro publica batería/temperatura y el apagado, no la tabla de ajustes | barrido de `0x82EC0000` en los 58 parches | `grep -n 82EC0000 scripts/emu/maquina/*.patch` (solo `01` y `181`) |

Medido, no deducido: al arrancar con `backup-carga` (**palanca 211**) la copia ya está a los **0,8 s**
(`probe/q4/sonda.json` → `bk4_s: 0.8`, `BK4 … ck=0x0575562e suma=0x0575562e ok`), y sin la palanca aparece a
los 2,4-2,5 s con el mismo contenido (`probe/p1`). En los dos casos el `ck` guardado y la suma calculada
coinciden: el fichero llega íntegro.

## 3. Qué se ha corregido en el modelo (parche `211`, D-43az y D-43bb)

`scripts/emu/maquina/211-backup-4b-y-carga.patch`, **el último de `orden.txt`**, un solo fichero
(`qemu/hw/arm/sony_a6000.c`), las dos palancas apagadas por omisión:

1. **Ajustes de 1, 2, 4 u 8 B** (D-43bb). `a6k_backup_set(id, bytes, n)` comprueba que `n` es el `size
   code` de la tabla y escribe con el mismo checksum (`Data_CalChecksum`); `a6k_backup_set_u8` sigue
   existiendo como envoltorio de 1 B para el modo de arranque `0x0051000F`. El monitor acepta
   `PID=VALOR` con 2, 4, 8 o 16 dígitos hexa.
2. **`qom-get /machine backup`** informa la copia viva en una línea:
   `BK4 pa=0x82ec0000 ns=403 np=17167 total=0xd02a7 ck=0x0575562e suma=0x0575562e ok`.
3. **`-M ...,backup-carga=RUTA`** (D-43az): en cada **encendido** (frío y caliente) el modelo copia el
   fichero a la PA de su palabra 0, como Loader3; en el encendido caliente va **antes** de fijar
   `0x0051000F = 2`, para no pisarlo, y no se dispara en el reset con el que `stage 1` entra en la imagen
   (allí el invitado acaba de escribir el modo con `a6kcopy -bkset`).

### 3.1 Prueba de que falla sin el cambio y pasa con él

| Qué | Sin el cambio | Con el cambio | Evidencia |
|---|---|---|---|
| Escritura de 4 B del tick | `181` exigía `ptr >> 24 == 1` → se rechaza; `pon_en_ram` se negaba antes de mandar la orden («solo se escriben ajustes de 1 B») | `10708FF=00` (1 B sobre un ajuste de 4) **falla** con «el tamaño no es el de la tabla» y `10708FF=e8030000` **se escribe** y se lee de vuelta `e8030000` | `probe/q4/sonda.json` → `ordenes.{1B_sobre_4B,4B}`, `despues`; `scripts/emu/maquina/181-backup-escritura.patch` (línea `if ((ptr >> 24) != 1 …) return false;`) |
| Copia de RAM en el encendido | sin propiedad: la copia aparece cuando termina `stage 1` (2,4-2,5 s) y en un HOT no se refresca nunca | con `backup-carga`: copia **a los 0,8 s** del encendido y log `211 Loader3: Backup de …, 0xd02a7 B en 0x82ec0000 (BK4)` | `probe/q4/sonda.json` (`bk4_s`), `probe/p1/muestras.json` (sin palanca), `r1/vm/qemu.log:5` |
| El camino de 1 B del modo de arranque | — | `107010E=00` sigue aceptándose y el modo `0x0051000F` se escribe igual que antes | `probe/q4/sonda.json` → `ordenes.1B_sobre_1B`, `despues.0x107010E = 00` |

`NO_VERIFICADO`: la medida del lado «sin el cambio» con el **binario** anterior. El árbol compilado
pre-`211` era `emu-fidelidad` (se recompiló en el sitio) y el otro árbol del caché
(`~/.cache/a6000-emu/completo`, 25 parches) usa la geometría de NAND vieja (4096 B/página, parche `184`
sin aplicar) y no abre esta NAND. Queda cubierto por el texto de `181` y por
`tests/emu/test_backup_4b_y_carga.py`.

## 4. La corrida del arnés (`r1`) y el veredicto de la fila 15

`build/emu435/autodisp/r1`, `--modo ram --autodisp 0x00 --rtc-vivo --reloj a7/reloj.bin
--backup-carga backup-N.bin --ventanas puerta_0x67dbf0,directo_0x67dd3a,arma_0x67de2a,modo_0x688684,cmp_0x66de44,disparo_0x67e2f6`:

| Medida | Valor | Ruta |
|---|---|---|
| pantalla de disparo | 57,6 s | `r1/serie.jsonl` → `disparo_listo` |
| ajuste en RAM antes/después | `02` → `00` (`qom-set /machine backup 107010E=00`) | `r1/serie.jsonl` → `ajuste_ram` |
| ajustes leídos antes del pulso | `107010E=00`, `10708FF=00c8b2d3`, `1070900=00`, FB `00/00` | `r1/serie.json` → `ajustes_antes_del_disparo` |
| ventanas | `puerta` 8 búsquedas, `directo` 5, `arma` 0, `cmp` 0, `tick` 0, `modo_0x688684` 0 | `r1/serie.json` → `watch`, `resumen` |
| bases | **tres** (`0x86F5_…`, `0x8838_…`, `0x8A72_…`): `modo` se armó en otra copia que la cadena | `r1/serie.json` → `bases._unica.una_sola = false` |
| disparos y fotos | `S2REQ` 1, `EXP_READY` 1, **1 JPEG a los 2,0 s**, `tramas_1d` 0 | `r1/serie.json` → `disparos`, `jpegs`, `tramas_1d` |

Con eso, la fila 15 queda **`DIFIERE`, causa `ejecución`**: el `cmp r3,#2` de `0x67DD36` sigue leyendo 2
porque `[+0x19c]` nunca se ha escrito desde el Backup en el arranque medido, y el dato que falta no está
en ningún binario (es la traza de la cámara). La cadena del autodisparador, con el pulso, **no se ha podido
medir disparando la serie**: no hay armado, así que no hay ni `TimerEvent`, ni tick, ni `(0x3100,0x750a)`.
El camino del ack `(0x3100,0x753F)` de `0x66DE44` tampoco se alcanza, así que **no** se ha probado Focus
Bracket ×3 con paso Grueso contra 3 JPEG ni las tramas `0x1D` (`r1/tramas_1d = []`).

Lo que sí se ha ganado: con `211` el ajuste del chip y el de la RAM son **la misma cosa** en cualquier
encendido, y el intervalo de 4 B se puede poner y leer de vuelta desde el modelo; la fila 15 ya no puede
caer por «la palanca no llega» ni por «la copia no es el fichero».

## 5. Lo que queda

- **De cámara (ejecución)**: valor de `[+0x19c]` y ejecución de `0x688684` en el instante de pulsar, con
  `0x107010E` conocido; es el `EMU-FID-AUTODISPARADOR` de `docs/PENDIENTES.md`.
- **De modelo**: `D-43au` (tres copias de `libObj` a la vez) sigue impidiendo atribuir ceros a la copia que
  ejecuta; y el `02`/`00c8b2d3` que el arnés ve en la copia de RAM (y que no aparece en cinco arranques en
  frío sin pulsar teclas) queda como `NO_VERIFICADO` en `EMU-BACKUP-ORIGEN`.
- **De la pila**: `montar.sh` no puede reconstruir el árbol desde `28455f9` hoy: `204-medida-ae-ventana`
  llega ya aplicado y `208` trae la cabecera `+++ hw/arm/…` sin el prefijo `b/`. No lo toca este informe,
  pero está medido (`patch -p1 --dry-run` sobre un árbol recién extraído) y se anota en PENDIENTES.

## 6. Artefactos

| Qué | Ruta |
|---|---|
| Copia de RAM completa a los 2,51 s y a los 12,11 s | `build/emu435/autodisp/probe/p1/copia-{a,b}-t*.bin`, `p1/muestras.json` |
| Serie de muestras de la copia (85 s) | `build/emu435/autodisp/probe/p2/muestras.json` |
| Intentos de armar `0x688684` / `0x6899dc` sin llegar a la UI | `build/emu435/autodisp/probe/{p6,p7}/armado.json` |
| Prueba de la propiedad `backup` con 1 y 4 B | `build/emu435/autodisp/probe/q4/sonda.json` |
| Corrida con seis ventanas y un pulso | `build/emu435/autodisp/r1/{serie.json,serie.jsonl,watch-caliente.txt,vm/qemu.log}` |
| Parche y pruebas | `scripts/emu/maquina/211-backup-4b-y-carga.patch`, `tests/emu/test_backup_4b_y_carga.py` |
