# CFW 4.28 — integración, verificación por bytes y aceptación en el emulador (03–04-12-2026)

**Área:** SA-6 (integrador). **Sin cámara real, sin flasheo, sin SWD.** Todo lo de este informe es
estático sobre los artefactos construidos o emulación de máquina completa (`build/emu425/harness.py`).

**/goal de esta tarea:** integrar, auditar y empaquetar el CFW 4.28 sobre `build/cfw425/firmware.tar`
(el 4.27 instalado) con solo las funciones de la base más los arreglos de SA-1 a SA-5.

## 0. Resultado en una línea

El 4.28 está construido en `build/cfw428/` con el comando de §2, **solo cambian `nflasha15` y
`part_image.sum`** (`nflasha3` sale byte a byte igual que el del 4.27 porque el `av-cam` no cambia),
el verificador nuevo `scripts/gui/verifica_cfw428.py` da `todo_ok` con `--reconstruye` (cada fichero de
`/usr` byte a byte el que produce el comando), y el paquete es
`build/cfw428/package-4.28/firmware_packed.dat` `aa29f7e9…df3fe`.

## 1. Qué entra y qué no

| Pieza | Origen | Estado en el 4.28 |
|---|---|---|
| Base | `build/cfw425/firmware.tar` (4.27 instalado, `e2c1de45…ff065`) | se conserva miembro a miembro salvo los tres de §3 |
| Funciones de la base | `--funciones film,pp,exfine,nr,fb` | sí: son las de la base, ni una más (sin ISO, sin *opengate*, sin S&Q) |
| F1 (SA-1) | `films.c` con `PID_PP[]`/`NPP`, `pids_film` sin la carpeta CFW | sí: `lib/viewUnified2.so` |
| F2 (SA-2) | `scripts/g57/focus_bracket_serie.py` (cueva `0x264ED8…0x2650D8` y tres ganchos en `libObj`) | sí: `lib/libObj.so`, solo él |
| F3 (SA-5) | tabla de grano 0/20/50/100 en `film_userland`, `films.c` a tres dígitos, `lutdcim.sh` con `LUT_OUT/<lut>/g<grano>/` y `-r` | sí (lo que va en el firmware es la tabla y el userland: `lib/viewUnified2.so`; el guion de la SD no viaja en el paquete) |
| F4 (SA-3) | `uxc_imagenes.reemplaza_iconos` sobre `image_cmn_169.uxc` (sustitución en su sitio) | sí: `share/app/image_cmn_169.uxc` con el SHA aprobado por el emulador |
| F5 (SA-4) | límite de velocidad de obturación en modo A | **DESCARTADO** (ver §7): no entra nada |

## 2. El comando exacto

```bash
P=/home/nicolas/Documents/a6000/sony-a6000-electronic-shutter/.venv/bin/python
cd /home/nicolas/Documents/a6000/work/camara-integrado

# 1) núcleo + /usr del CFW sobre la base 3.80 (como siempre), con iconos y motor de serie de F2
$P scripts/gui/build_cfw_film.py build/cfw428 --version 4.28 --funciones film,pp,exfine,nr,fb \
    --iconos --serie-fb

# 2) paquete sobre el 4.27 instalado: solo `nflasha3`, `nflasha15` y `part_image.sum` del tar nuevo
$P scripts/gui/reempaqueta_cfw.py build/cfw425/firmware.tar build/cfw428/pkg-4.28/firmware.tar \
    build/cfw428 4.28

# 3) verificación por bytes (falla si algo se sale de lo previsto)
$P scripts/gui/verifica_cfw428.py build/cfw428/firmware.tar --reconstruye \
    --dat build/cfw428/package-4.28/firmware_packed.dat \
    --json build/cfw428/verificacion.json
```

`--serie-fb` es nuevo y lo añade esta integración a `scripts/gui/build_cfw_film.py` (área de SA-6):
aplica `focus_bracket_serie.apply_bytes` sobre el `libObj.so` ya parcheado por PP y eco. Es **opt-in**
(por defecto `False`), así que `scripts/g57/construye_cfw428_fb.py` y cualquier otro guion que llame a
`build_files`/`main` siguen produciendo exactamente lo mismo que antes. No había otro agente usando el
fichero cuando se tocó (comprobado con `ps` antes y después).

Sin `--serie-fb`, `base-film.tar` tiene el `libObj` sin la serie; con él, el `libObj` del 4.28 es
**byte a byte** el del 4.27 más los bytes de la serie (`libObj.solo_la_serie: true`).

## 3. Hashes y miembros

| Miembro | 4.27 (base) | 4.28 | SHA-256 del 4.28 |
|---|---|---|---|
| `0700_part_image/dev/nflasha3` | 11 505 152 B `ead6f2ef…` | **igual** (el `av-cam` no cambia) | `ead6f2ef42b7e9ae5f62126a6fc08f16af2288fa86ee7b593599944f12888bee` |
| `0700_part_image/dev/nflasha15` | 85 992 960 B `e81538fb…` | 85 999 616 B | `460cf794c5c4b8827bd81391c0a774779558f53e9234b97115ad1fe16b37d241` |
| `0701_part_image_sum/part_image.sum` | `23c2a01b…` | `d7d227ef…` | `d7d227efcfbb0b1af8735a84338bb777b28be14a2774bfe62bcd64b5dfdda3a8` |

`part_image.sum` del 4.28 (líneas de los dos dispositivos que cambian):

```
0,81f8fa51,05204000,000001a4,00000000,000003e8,root,root,-1,-1,dev/nflasha15,
0,b99ebfcf,00af8e00,000001a4,00000000,000003e8,root,root,-1,-1,dev/nflasha3,
```

Ficheros de `/usr` que cambian frente al 4.27 (los demás 679 son idénticos: 685 ficheros en los dos):

| Fichero | 4.27 → 4.28 | SHA-256 del 4.28 | Qué arreglo |
|---|---|---|---|
| `lib/libObj.so` | 18 127 472 B | `712435517d02ed4899f1b6664ee5a44e8ed98cf69523dec1921b13753644d361` | F2 (serie de Focus Bracket) |
| `lib/viewUnified2.so` | 8 225 872 → 8 226 096 B | `2b8bf9f1aae9fc77b02e264425681cbcb5511259ba2141d01b5a38ac4350144b` | F1 (pids PP como lista) y F3 (tabla de grano 0/20/50/100) |
| `lib/CautionConfig.so` | 2 769 024 B | `0de312aa63498ca7b7eb349e7320d2325d507d900188a7078212f36c1a032132` | «Extra fine» y «OFF (total)» de NR (se reconstruye igual que en el 4.27, el contenido cambia por el `libObj`-menú) |
| `lib/viewUnified4.so` | 1 963 152 B | `06b8053aef88d3daa48196a1b9be6b321536f681ef4bd4007e580b8a49164aa9` | páginas del menú de PP |
| `lib/viewUnified7.so` | 459 024 B | `21a678813e923030f8cde0be194b34f3d3b62cdc663796280990d4efc258b089` | páginas del menú de PP |
| `share/app/image_cmn_169.uxc` | 25 204 848 B | `169cafaa01ce14e7a8ad53f516a844cb574d8ce241ea6dd9e42ec0f3a950bcc1` | F4 (iconos de Film y del selector PP) |

`lib/libmprctrl.so` y los 25 `share/app/string_*.uxc` salen **idénticos** al 4.27: los parches de
Extra fine y de la etiqueta de NR son idempotentes sobre la base (ya los llevaba) — no se pierde nada.

Núcleo (`av-cam.bin` dentro de `nflasha3`): 11 427 236 B,
`f30036544aa132f9092bf375c904d587b7cb910f9fb09e123fb1679811c72faa`, **el mismo del 4.27**: los parches
de Film, NR, PP y Focus Bracket que viajan son exactamente los de la base y no se tocan en esta
entrega (F1, F2, F3 y F4 son todos de `/usr`; lo único que cambia de F2 en el núcleo ya estaba).

## 4. Verificación por bytes: `scripts/gui/verifica_cfw428.py`

`build/cfw428/verificacion.json` (`todo_ok: true`), 20 s sin reconstruir y ~4 min con `--reconstruye`:

| Comprobación | Resultado |
|---|---|
| miembros cambiados ⊆ {`nflasha3`, `nflasha15`, `part_image.sum`} y `nflasha15` cambia | ✅ (`nflasha3` igual, ver §3) |
| CRC32 de `part_image.sum` para `dev/nflasha3` y `dev/nflasha15` | ✅ |
| `av-cam` == pipeline del comando (`pp`→`film`→`nr`→`fb`) y **0 B cambiados** frente al 4.27 | ✅ `avcam.pipeline_igual_al_comando`, `avcam.bytes_en_el_paquete`, `avcam.bytes_cambiados_vs_4_27 = 0` |
| cada parche byte a byte sobre el 3.80 base | ✅ PP, Film, NR y Focus Bracket, con sus conjuntos de bytes |
| cero solapes entre Film, NR, PP y fb | ✅ `avcam.sin_solapes` |
| cuevas de `av-cam` en `ZONA_G18` y sin pisarse | ✅ `avcam.cuevas_en_zona_g18`, `avcam.cuevas_sin_solape` |
| sin núcleo ISO y sin *opengate* | ✅ `avcam.sin_nucleo_iso`, `avcam.sin_opengate` (0 bytes coincidentes) |
| `libObj` == el del 4.27 + serie, y nada más | ✅ `libObj.solo_la_serie` (211 B de la serie, 14 bytes por gancho y el resto en la cueva) |
| serie de F2: ganchos `0x67DD50`/`0x67DD58`, gancho de toma `0x66DF4E`, cueva `0x264ED8…0x2650D8` escrita | ✅ |
| cueva de la serie dentro de la función muerta y celda `0x10E2C20` en la cola del `.bss` | ✅ |
| cueva de la serie sin solape con eco (`0x686DE6`/`0x686DFA`), con la del PP (`0xFCB000`) y con la de g61 (`0x2648D8…`) | ✅ |
| `.uxc` de imágenes = SHA aprobado, en la lista blanca, sustitución en su sitio, esqueleto y conformidad vacíos, mismo tamaño | ✅ `169cafaa…bcc1` |
| dentro de `/usr` solo cambian los 6 ficheros de §3, sin ficheros nuevos ni borrados | ✅ `usr.solo_lo_previsto` |
| cambian los tres que traen arreglo (`libObj`, `viewUnified2`, `image_cmn_169.uxc`) | ✅ `usr.obligatorios_cambian` |
| con `--reconstruye`: cada fichero de `/usr` byte a byte el que produce el comando | ✅ `reconstruye.iguales` (32 ficheros) |
| con `--dat`: el `.dat` que se entrega descomprime al **mismo** `firmware.tar` verificado (106 miembros) | ✅ `dat.igual_al_tar` |

El verificador **falla** (sale 1) si aparece un miembro de más, si un parche no está byte a byte, si
hay solape, si asoma el núcleo ISO o si el `.uxc` no es el aprobado: lo cubre
`tests/gui/test_verifica_cfw428.py` (9 pruebas), incluida una que cambia `darwin_core.bin` en el tar y
otra que falsea el sello del emulador.

**Un fallo real cazado por esto:** el primer empaquetado usó `build/cfw428/base-film.tar` como
`TAR_NUEVO` de `reempaqueta_cfw.py`; ese tar es el de `build_base_pp` (base 3.80 + `nflasha3` del CFW),
así que el `nflasha15` que entraba era **el de Sony** y el 4.28 se quedaba sin F1, F2 ni F3 en `/usr`
(`libObj.so` de 17 436 172 B). El verificador lo dijo en la primera pasada (`libObj.solo_la_serie:
false`, `libObj.mismo_tamano: false`) y el empaquetado se rehizo con `pkg-4.28/firmware.tar`.

## 5. Aceptación en el emulador

Comando (dentro de `harness.bloqueo()`, un QEMU por plaza, cola por tickets):

```bash
A6000_AGENTE=SA-6 A6000_EMU_ESPERA=18000 A6000_ARRANQUE=220 \
  $P reports/cfw-428-integracion-20261203/aceptacion_sa6.py --minutos 40 --objetivo ekit
# deja build/emu/SA6/aceptacion.json, las capturas de cada paso y build/emu/SA6/camara/
```

`--objetivo ekit` es obligatorio para lo que decide la entrega: sin objetivo emulado **no hay ni una trama
de lente**, así que el `0x1D` de Focus Bracket no se puede medir. El lanzador añade dos cosas que el
worktree no da (ver §5.3) y una medida: **el selector de PP por Backup**, `0x107031C` (00 = PP1, 01 = PP2,
01–03 = PP3…), leído después de cada elección (`pp_selector_cambia`, `pp_selector_vuelve_a_pp1`, dentro del
mismo `aceptacion.json`).

### 5.1 Qué mide cada paso (la lista que pidió la entrega)

| Paso | Medida | Veredicto que tiene que dar |
|---|---|---|
| Escalera BIS | `SSBI Create Completed!` en el klog y `nflasha5.bin` volcado | `sellada: true` |
| Live view | OCR de la pantalla de disparo tras `Camara.listo()` | sin pantalla negra |
| Fn ×3 | 3 aperturas/cierres, `power-on` de QEMU, `assert` en dmesg, `osd_pin send failed` en klog | 0 nuevos, 0 asserts, 0 `osd_pin` |
| Film | Off → 2 → 1 con `0x1070210` (00 → 02 → 01) y su ACK `0x1070216`; OCR de «desactivada» | valores correctos y **sin modal** |
| PP | PP1 → PP2 → PP1 por OCR **y** `0x107031C` (00 → 01 → 00) | cambia y vuelve, sin reinicio |
| NR | fila de High ISO NR abierta y `0x1070107` leído | fila presente |
| Focus Bracket | N = 3 con paso, **un** pulso: 3 capturas nuevas y 2 tramas `0x1D` | 3 y 2 (no un verde con 0 capturas) |
| Grano | fila «Grano» y JPEG con «Fuerte» **distinto** del de «Off» (tamaño y SHA-256) | distinto, con SD |
| Foto | contador de la SD +1 y JPEG válido | foto nueva |
| Apagado/arranque | `apaga()`/`enciende()` y live view otra vez | arranca |

### 5.2 Resultado: **no concluyente — la escalera BIS no sella, y la causa es del emulador**

Cuatro intentos (dos míos, dos de SA-1) con la misma receta dan `"sellada": false, "pasos": []`:

* el huésped arranca (klog: `Memory policy…`, `memplug: section group…`, `nflasha0: unknown partition
  table`, `init (1): /proc/1/oom_adj is deprecated`) y **se queda ahí**: el anillo klog no pasa de
  `t = 1,73 s` y QEMU se queda al ~10 % de CPU con la pantalla en negro
  (`build/emu/SA6/escalera/vm/qemu.log` termina en `stage 2 — package wbi_memclr, hand-off page as found`);
* **no es la receta**: el tar de la escalera es el del 4.25 **byte a byte** salvo `nflasha15` y
  `part_image.sum` (`build/emu/SA6/escalera/paquete-escalera.tar`, comprobado miembro a miembro), y lleva
  `dev/nflasha5` con cabecera `invl` (0x40000 B) y el `DmmConfig.bin` de 97 544 B que hacen falta para
  arrancar en el peldaño 0;
* **no es el `/usr` inválido**: `e2fsck -fn` da el mismo resultado en el 4.28, en el paquete de SA-3 (que
  selló) y en el 4.25 (rc 4, «free counters»), y los 685 ficheros están todos;
* **no es el tamaño**: el `nflasha15` del 4.28 (86 000 128 B en el de SA-3, 85 999 616 B en este) cabe
  holgado en la partición de 104 857 600 B.

**Causa medida (orquestador, 04-12 ~01:40) y confirmada en el código del emulador:** `provision.sh` es de
**un solo inquilino** y no lo dice:

```sh
LOG="$E/state/provision.log"                     # provision.sh:32 — UN log para todas las provisiones
- serial file:"$LOG"                             # y QEMU lo trunca al abrirlo
for i in $(seq 1 240); do … grep -q "a6k-provision: OK" "$LOG" && break; done
grep -qE "a6k-provision: .*(missing|FAIL)" "$LOG" && { kill $QP; exit 1; }
…
mv "$OUT.tmp" "$OUT"                             # se mueve aunque el OK sea de OTRA sesión
```

Con dos sesiones a la vez (dos plazas del arnés), la provisión de una **lee el `OK` de la otra** (y da su
NAND por buena a medias) o la **mata el `FAIL` de la otra**; la NAND que sale arranca y se cuelga en
`init`. Encaja con lo medido: mi escalera corrió mientras vivían las sesiones de SA-1
(`build/emu/SA1-r2-antes2`), SA-2 (`build/g57-f8`) y SA-0 (`build/emu/SA0-acept4`), y el orquestador vio
morir uno de sus controles por esto mismo. **Arreglo, de SA-0** (no del paquete): log/estado por sesión en
`provision.sh` o un cerrojo propio para la provisión, aparte del de las plazas. El binario de QEMU se
reenlazó a las 22:45 (después de las dos últimas NAND que sellaron, 22:21 y 22:39), pero el reenlace no
explica sola la parada: la concurrencia sí.

### 5.3 NAND sellada para SA-1b y SA-2

La ruta publicada es **`build/emu/SA6/escalera/escalera.nand`** (537 935 872 B) y **no se borra ni se
mueve**. Contiene el paquete de la escalera `build/emu/SA6/escalera/paquete-escalera.tar`, que es el
`firmware.tar` del 4.25 con **solo** estos tres miembros del 4.28:

| Miembro | SHA-256 |
|---|---|
| `0700_part_image/dev/nflasha15` | `460cf794c5c4b8827bd81391c0a774779558f53e9234b97115ad1fe16b37d241` |
| `0700_part_image/dev/nflasha3` | `ead6f2ef42b7e9ae5f62126a6fc08f16af2288fa86ee7b593599944f12888bee` (= el del 4.27) |
| `0701_part_image_sum/part_image.sum` | `d7d227efcfbb0b1af8735a84338bb777b28be14a2774bfe62bcd64b5dfdda3a8` |

es decir, el paquete `build/cfw428/package-4.28/firmware_packed.dat`
`aa29f7e9724f23a13f229975e9f2fbd496332004e387b995f3390beccf2df3fe`. **Estado de esa NAND:** escrita y
con el 4.28 instalado, **sin sellar** (`escalera.json` no existe: el peldaño 0 no completó en ninguna de
las corridas de §5.2). Mientras siga así, la única NAND sellada de un 4.28 que hay en el worktree es la de
SA-3 — `build/emu/SA3-iconos/escalera/escalera.nand`, sellada a las 22:21, con el paquete
`89627f0894c23a97ec330e3765f00f13defe7758a25fdf6ab348677c611b7e9f` (4.28 con iconos, **sin** F1, F2 ni
F3): sirve para las pruebas de interfaz, no para las de Film/PP ni para la serie de Focus Bracket.

## 6. Tests y `ruff`

```
$P -m pytest tests/lut tests/g57 tests/gui tests/emu -q     -> 111 passed, 2 skipped
$P -m pytest tests -q                                       -> (ver §6.2)
ruff check scripts/gui/verifica_cfw428.py tests/gui/test_verifica_cfw428.py \
           reports/cfw-428-integracion-20261203/aceptacion_sa6.py  -> All checks passed
ruff check scripts/gui/build_cfw_film.py                    -> EXE001 + I001 (preexistentes en HEAD)
```

## 7. Límites: lo que **no** se ha probado

* **No se ha instalado en la cámara.** Todo lo de este informe es estático sobre los artefactos o
  emulación de máquina completa. El `.dat` no se ha flasheado, no se ha usado SWD y la cámara real sigue
  con el 4.27.
* **Emulación, no cámara.** La aceptación de §5 es la máquina completa de `build/emu425` (QEMU + NAND
  emulada con el volcado del 20-10-2026), con la pantalla leída por OCR y los valores leídos del Backup
  emulado. Un fallo que dependa del sensor, del objetivo real, del reloj o del `/setting` de tu unidad no
  lo puede ver.
* **El grano (F3)** se valida en el emulador por el camino corto —que el JPEG con «Fuerte» sale
  **distinto** del de «Off»—, no repitiendo la medida de textura de SA-5 (+1 047 % de alta frecuencia con
  el binario ARM real sobre un JPEG de la cámara, `reports/grano-f3-cadena-20261203.md`). El guion
  `lutdcim.sh` con `LUT_OUT/<lut>/g<grano>/` y `-r` **no viaja en el paquete**: vive en la tarjeta.
* **La serie de Focus Bracket (F2)** se prueba con N = 3 y la montura emulada (dos tramas `0x1D`). El
  número de tomas, el tiempo entre ellas y el comportamiento con un objetivo concreto quedan para la
  cámara; en el emulador cuenta las tramas la sonda de lente, no el objetivo.
* **Los iconos (F4)** van aprobados por la corrida de SA-3 (`analysis/gui/f4-iconos/emulador-aprobado.json`:
  escalera + arranque + Fn ×3 + foto + 0 asserts + 0 `osd_pin`) y aquí se comprueba que el `.uxc` que
  viaja es **ese** fichero exacto (SHA-256) y que es sustitución en su sitio. Que el dibujo se vea en cada
  pantalla del menú en la cámara real no se ha mirado.
* **F5 está descartado** y no hay ni un byte suyo en el paquete: el límite de velocidad en modo A no se
  puede hacer en el emisor de `libObj` (`0x6fc210`/`0x6fc730`) porque solo escribe el espejo de la AE de
  `av-cam` (`0x43edf684`), **sin ningún lector** en toda la imagen; el número del OSD llega por el
  mensaje `0x2014` de `av-cam` y el de la foto sale de `[r8+0x15e]`, en otro objeto
  (`reports/shutter-f5-espejo-sin-lector-20261203.md`, §0 y §7). No se reintenta.
* **La instalación por USB** (`pmca-console firmware --flash`) no se ha emulado en esta corrida: la
  escalera se ha hecho programando las particiones desde el PC, como en las pruebas anteriores.

## 8. Instalación y prueba (para el usuario)

El paquete es `build/cfw428/package-4.28/firmware_packed.dat`
(`aa29f7e9724f23a13f229975e9f2fbd496332004e387b995f3390beccf2df3fe`) con su `SHA256SUMS` al lado. El
`.fdat` (`dbbeca57…5ec3e`) es el mismo paquete para el actualizador que lo pida así.

```bash
cd build/cfw428/package-4.28
sha256sum -c SHA256SUMS          # firmware_packed.dat: OK  (y firmware_packed.fdat: OK)
```

Pasos (cuando autorices la instalación):

1. **Antes**: apunta la versión que tiene la cámara y asegúrate de que es la 4.27 (o menor). El paquete
   declara **4.28** (`config-428.yaml`), así que la guarda de versión lo acepta; **no** lo intentes sobre
   una 4.28 o superior sin leer `docs/STATE.md` §«Descenso de versión al instalar un CFW».
2. Instala con el procedimiento de siempre (`pmca-console firmware --flash`, `README.md` §«…»). No hay
   nada que preparar en la tarjeta para el firmware.
3. **Prueba, en este orden**, y apunta lo que veas:
   1. Arranque y live view, sin pantalla negra ni reinicios.
   2. **Fn** tres veces seguidas (abrir/cerrar): ni reinicio ni menú muerto.
   3. **Film**: Off → look 2 → look 1. Con el 4.27 salía «Función desactivada actualmente» y se quedaba
      en «1 Ektachrome»; ahora tiene que cambiar, y los iconos de la lista son los nuevos.
   4. **Picture Profile**: PP1 → PP2 → PP1.
   5. **High ISO NR**: la fila tiene que estar y ofrecer «OFF (total)».
   6. **Focus Bracket** (carpeta «CFW»): N = 3 y paso «Grueso», **un** pulso del disparador → tres fotos
      con el enfoque movido entre ellas (con el 4.27 salía una).
   7. **Grano** con la tarjeta preparada (`LUT/lutjpg`, `LUT/LUT1.cube`, `LUT/lutdcim.sh`): una foto con
      «Fuerte» y otra con «Off»; la de grano tiene que salir en `LUT_OUT/<lut>/g100/` y con textura.
   8. **Foto** normal y **apagado/arranque**; el look de Film y el ajuste de Focus Bracket deben seguir
      puestos después de apagar.
4. Si algo falla, para diagnosticarlo hace falta: captura de la pantalla, versión que muestra el menú y,
   si puedes, el `Backup.bin` de `/setting` antes y después.

Marcha atrás: reinstalar el 4.27 (mismo procedimiento con su `.dat`) o `pmca-console firmware --reflash`
si la guarda de versión se queja.
