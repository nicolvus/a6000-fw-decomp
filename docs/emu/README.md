# Emulador de la A6000 — guía de trabajo

> Todo lo de aquí se ejecuta en el PC. La cámara no hace falta para nada de esta página.
> Estado de fidelidad por subsistema: [`docs/reports/emu-fidelidad.md`](../reports/emu-fidelidad.md).
> Diferencias conocidas y cómo detectarlas: [`DIVERGENCIAS.md`](DIVERGENCIAS.md).
> Lo que **sí** exige la cámara: [`PENDIENTES-CAMARA.md`](PENDIENTES-CAMARA.md).

## 1. Montar el emulador (una vez)

```bash
cd sony-a6000-electronic-shutter
cp --reflink=always -a ~/.cache/a6000-emu/completo/a6000-qemu ~/.cache/a6000-emu/mio/   # 0 B: reflink
export A6000_COMPLETO=~/.cache/a6000-emu/mio
bash scripts/emu/montar.sh          # aplica scripts/emu/maquina/*.patch en el orden de orden.txt y compila
```

* `montar.sh` es idempotente: solo aplica los parches que faltan (marca `.aplicado-<parche>.<sha>`) y
  solo recompila si cambió algo.
* Todo `*.patch` de `scripts/emu/maquina/` tiene que estar en `orden.txt` **exactamente una vez**;
  `montar.sh` aborta si no cuadra y `tests/test_emu_wbi_25_integracion.py` lo comprueba sobre un
  árbol recién extraído de `28455f9`.
* Variables: `A6000_COMPLETO` (árbol de trabajo), `A6000_DUMP` (volcado `dev_nflasha.bin`),
  `A6000_ARRANQUE` (segundos hasta live view), `A6000_OLD=1` (anular la caché de compilación).
* Provisionar una NAND tarda ~15 s; arrancarla hasta live view, ~2-3 min.

**`montar.sh` es idempotente solo si los parches no se solapan.** Volver a montarlo sobre un árbol ya
parcheado puede decir «no aplica» en un parche cuyos contextos cambiaron otros posteriores (visto con
`116-pmic` el 06-12): el árbol compilado sigue siendo válido, pero para reaplicar en limpio hay que
partir de cero (`rm -rf $A6000_COMPLETO/a6000-qemu` y `bash scripts/emu/montar.sh`). Y `escalera --usb`
necesita el paquete `pmca/firmware` completo: `references/pmca` no lo trae, así que exporta
`A6000_PMCA_SRC=<Sony-PMCA-RE completo>` antes de montar (si falta, `montar.sh` avisa).

## 2. Probar un cambio sin construir ni sellar un `.dat`

```bash
M=~/Documents/a6000/sony-a6000-electronic-shutter
export A6000_COMPLETO=~/.cache/a6000-emu/mio
export A6000_DUMP=$M/analysis/camera-dumps/nand-20261020/dev_nflasha.bin

# ¿qué lleva esta NAND? hashes por partición (16 hex)
M/.venv/bin/python scripts/emu/emu.py hashes mi-camara.nand

# inyectar un firmware.tar o un firmware_packed.dat SOBRE una copia (segundos)
cp --reflink=always mi-camara.nand prueba.nand
M/.venv/bin/python scripts/emu/emu.py inject prueba.nand build/cfw428-listo/package-4.28/firmware_packed.dat
M/.venv/bin/python scripts/emu/emu.py inject prueba.nand paquete/firmware.tar --json   # con hashes
```

`inject` escribe los mismos miembros (`0700_part_image/dev/nflashaN`) en las mismas ventanas que el
actualizador (`partinf.conf`) y los ficheros de `0800_appli/setting/` en la FAT de `nflasha2`. La
equivalencia con un `.dat` instalado está probada contra la cámara: el miembro `nflasha3` del paquete
oficial 3.21 es byte a byte el prefijo de `dev_nflasha3.bin` del volcado real
(`tests/emu/test_inject.py`).

Límites que hay que saber:

* Si la FAT de `/setting` está llena, la copia falla **igual que en la cámara** (`0x1043`): no es un
  fallo del emulador. Borra `init_bk.bak` en la imagen o usa un paquete sin ficheros de `/setting`.
* `inject` **no** ejecuta el actualizador: no toca `dat4` (versión), ni Darwin, ni `part_image.sum`.
  Si tu prueba depende de la versión declarada, eso lo hace el `.dat` por USB (`completa.py escalera
  --usb`).

### 2 ter. Del `.dat` recién construido a la cámara viva en 27 s (lo normal desde el 11-12-2026)

```bash
PY=~/Documents/a6000/sony-a6000-electronic-shutter/.venv/bin/python
# arranca y deja CARPETA/api.sock; comprueba versión, fila Film y blob 0x150005
sh scripts/agent/pesado.sh -m 5G $PY scripts/emu_pruebas/arranca_paquete.py \
    build/cfw435/final/package-4.35 build/emu435/paq-arranque/r7 \
    --sd build/emu435/sd-compartida.img --parar
# la prueba corta del Film (un look propio y el primero OF): 136 s
sh scripts/agent/pesado.sh -m 5G $PY -u scripts/emu_pruebas/film_rapido.py \
    build/cfw-of/film-of/pkg-4.35 build/emu436/film-rapido/r2 \
    --nand-base build/emu435/isp-film/ctl/camara.nand \
    --looks analysis/lut/of6k/looks-todos.npz --catalogo analysis/lut/of6k/catalogo.json
```

No pasa por USB ni por la escalera: inyecta los miembros del paquete en una copia de la **imagen
lógica** de una NAND ya sellada (la saca el invitado una vez, D-25/D-30), provisiona con
`provision.sh` y espera **por condición** (BK4 y blob `FILM`), no por reloj. Medido: 26,7 s
(`reports/arranque-paquete-20261211.md`); con `--listo`, 167,9 s hasta la pantalla de disparo.

**La base tiene que estar en `invl`, no en `WBI1`**: si la NAND tiene la WBI viva, Loader3 reanuda
la instantánea vieja contra el `/usr` nuevo y el invitado muere en bucle (`LD3: Load Image WBI1 …
1006 sections` + `watchdog expired`). Por eso los paquetes del CFW llevan `nflasha5` de 0x40000 B
con la cabecera `invl` (`build_package_nflasha15.py --wbi invl`); `arranca_paquete.py` detecta la
combinación mala y aborta en 0,4 s. Receta y cifras: `build/emu435/paq-arranque/RESUMEN-tramo-b.md`.

Lo que el emulador **no** hace es el ISP (D-38/D-43g): el JPEG es el `still-source`. Para ver el look,
`scripts/emu_pruebas/foto_film.py` aplica en el anfitrión la gamma del ISP, la curva T y la LUT 5×9×9
que el firmware programó de verdad (`lee_isp_film.py` las lee del invitado). Y lo que esa cadena NO
reproduce de la cámara está medido en `reports/emulador-film-cadena-20261211.md`.

### 2 bis. Los artefactos con los que se prueba (y su hash)

La aceptación y las pruebas de función van sobre la **NAND sellada** que dejó la escalera por USB y
sobre el `.dat` del SSD. Si su hash cambia, lo que se mide ya no es lo mismo:

| Artefacto | Ruta | SHA-256 |
|---|---|---|
| NAND sellada (4.28 por USB, 5 pasos, `SSBI Create Completed!`) | `~/.cache/a6000-emu/emu-fidelidad/runs/esc-usb/escalera.nand` | `4388e32b16b7421cb7d32de1744a4fc4056bc81d223ffee8feed36ed8c3ea015` |
| WBI sellada volcada de esa NAND (`nflasha5`) | `…/runs/esc-usb/nflasha5.bin` | `d01a81435a66d51912c28a532137eaa99887f4227116934151ac4a59c4b5dd26` |
| Paquete que se instala | `/run/media/nicolas/<uuid>/a6000-archivo/build/cfw428-listo2/package-4.28/firmware_packed.dat` | (del SSD; lo comprueba `verifica`, que saca el juego de funciones del `container.json` del paquete o, si no lo trae, del 4.28 entregado: `film,pp,exfine,nr,fb,minss`) |
| Referencia 3.80 de `verifica` y de los constructores del CFW (no versionada) | `analysis/gui/g22/base-380.tar` — se rehace con `python3 scripts/gui/base_380.py --rehace` | `ac842a74221984627da3834130b403b2269bb819d64e9741d4a56105e16c2ab6` |

Cada corrida copia la NAND (`cp --reflink=auto`) y arranca **la copia**: la de `runs/esc-usb` no se
toca (D-21). Cuando una prueba dé un resultado raro, lo primero es comparar estos hashes.

## 3. Arrancar, pulsar teclas, leer estado

```bash
# arrancar 200 s y guardar capturas y klog
M/.venv/bin/python scripts/emu/completa.py arrancar prueba.nand build/emu/MIA --segundos 200

# la cámara con API (una plaza de emulador; ver build/emu425/harness.py)
cd build/emu425 && ../../$M/.venv/bin/python - <<'PY'
from pathlib import Path
from harness import bloqueo, Camara
with bloqueo():
    with Camara(Path("build/emu/MIA"), sd=True) as c:
        c.listo()                     # espera el arranque y cierra los diálogos de primera vez
        c.tecla("m"); c.tecla("down"); c.tecla("ret")
        c.captura("menu.png")         # PNG del búfer del invitado (no es un dibujo del anfitrión)
        print(c.backup(0x107021A))    # bytes de la propiedad del Backup, leídos de la RAM del invitado
        print(c.capturas())           # nº de JPEG en la SD emulada
        print(c.tramas_lente())       # tramas F0 del bus de la montura (0x1D = paso de enfoque)
PY
```

Reglas de convivencia: **dos plazas** de emulador (`bloqueo()`), `MemAvailable ≥ 1500 MiB` para la
segunda, y un núcleo por QEMU. Mata procesos por PID. `harness.py estado` dice quién ocupa cada plaza.

### 3.0. Saber por dónde va el arranque sin mirar la pantalla

Dos lecturas, las dos de la RAM del invitado (nada de OCR):

```bash
# el klog del núcleo (0x834E0000) y el log del *userland* (0x83430000), que no es el mismo
M/.venv/bin/python -c "import sys; sys.path.insert(0,'scripts/emu'); import completa as C; \
s=C.Sesion(__import__('pathlib').Path('prueba.nand'), __import__('pathlib').Path('build/emu/MIA')); \
print(len(s.klog()), 'klog'); print('\n'.join(s.ulog()[-8:]))"

# ¿qué le falta al arranque? la primera línea de la cámara que el emulador todavía no escribe
M/.venv/bin/python scripts/emu/frontera.py analysis/camera-dumps/20261128-410-arranque/klog.txt build/emu/MIA/klog.txt
```

Sin esto se diagnostica mal: en frío el anillo del núcleo se para a los 3,4 s, pero el userland sigue
escribiendo en `0x83430000` (medido el 05-12-2026, `runs/frio-tex`). `frontera.py` dice hoy `rmon:H`.

### 3.0 bis. Menú y Fn de verdad, y qué se puede leer de la pantalla

Con la NAND sellada (`runs/esc-usb/escalera.nand`) y SD, `Camara.listo()` deja la cámara en la
**pantalla de disparo** (P, MF, 24M FINE, ISO AUTO; 45 colores) y las teclas del arnés son del menú
real: `m` abre el menú («Lista de aplicaciones», pestaña de aplicaciones), `right` pasa a la pestaña
siguiente («Borrar / Modo visualización / Índice imágenes…») y `ret` vuelve. Medido el 06-12 en
`runs/func-menu` (capturas del búfer, `func-menu.json`): 4 diálogos de primera vez, menú y navegación
por pestañas, y un JPEG en la SD (`capturas: 1`). `f` (Fn) sobre la pestaña de reproducción **no**
abre nada: el mismo marco y la misma pantalla. **Fn se prueba desde la vista en vivo** (medido el 06-12,
`runs/fn-vivo`): `f` abre la rejilla, la celda seleccionada se lee por el naranja de la rejilla
(`camara.celda_resaltada` = 1, la del flash) y `ret` vuelve.

Dos avisos medidos el 06-12 (`D-24`) que hay que traer al arnés: esa NAND arranca **dentro de la
aplicación de PlayMemories** (aviso «www.sony.net/pm», se cierra con `ret`, y luego «Introducción al
servicio», se sale con `m`) y el monitor se apaga solo si nadie toca la cámara (captura de 973 B).
`camara.listo()` ya cierra las dos pantallas y `camara.espera_pantalla()` espera a que la pantalla se
quede quieta antes de pulsar: sin eso la tecla se pierde y el menú no abre. Para recorrer el menú y
buscar una fila por su rótulo:

```bash
python scripts/emu/explora_menu.py ~/.cache/a6000-emu/emu-fidelidad/runs/barrido --busca "erfil"
python scripts/emu/probe_menu.py  ~/.cache/a6000-emu/emu-fidelidad/runs/sonda --teclas up,up,right,down
```

Lo que `camara.estado()` lee sin OCR: firma SHA-1 del framebuffer, **fila resaltada** por su banda
naranja (`fila_resaltada`, p. ej. `(120, 133)` en el menú), **pestaña activa** por el marco claro de
la celda (`pestana_resaltada`: 3 = aplicaciones, 4 = reproducción, `None` en la vista en vivo), los
10 ids del Backup desde la RAM del invitado, el contador de JPEG de la SD y el último klog. Ojo: la
barra naranja de debajo del número es la **página**, no la pestaña.

### 3.0 ter. La palanca del `devinfo` NAND, con nombre

`A6K_DEVINFO` acepta los 13 enteros o un nombre: `antiguo` (0x800/0x2e/5/0xc350, el defecto y el único
juego con el que la escalera sella) y `camara` (los bytes de la WBI 4.11: 0x1000/0x56/5/0x186a0). El
alias se expande al importar `completa` (lo hereda hasta el QEMU del provisionado) y `scripts/emu/devinfo.py`
es la única copia de los dos juegos.

```bash
# ¿el actualizador entra en modo actualización con estas palabras? (~2 min, no instala)
M/.venv/bin/python scripts/emu/sonda_devinfo.py              # las 7 variantes
M/.venv/bin/python scripts/emu/sonda_devinfo.py camara       # solo las de la cámara
```

Medido el 06-12: `antiguo` entra en 4-20 s; `camara` **no entra nunca** y la escalera por USB muere con
«No devices found». Palabra a palabra, la 4 sola (`n_pblks/die`) y la 5 sola (`max_bad`) rompen; la 7,
la 8 y la 12 no. Es el síntoma de que la ficha del chip del modelo (2048 × 64 × 4096 B) no es la de esas
palabras, y la geometría real es el dato pendiente (C-17).

## 3 bis. Aceptación con una sola orden

```bash
M/.venv/bin/python scripts/emu/aceptar.py NAND CARPETA --paquete firmware_packed.dat
M/.venv/bin/python scripts/emu/aceptar.py --solo-offline CARPETA      # 1 min, sin QEMU
```

Corre los pasos y deja `CARPETA/aceptacion.json` con un veredicto por paso (`pila`, `devinfo`,
`inject`, `verifica`, `arranque`, `estado`, `ui`, `foto`, **`funcion_pp`**, `fn`, `menu`, `funciones`,
`apagado`) y el veredicto final `LISTO`/`NO LISTO` con la causa. **`funcion_pp` es el primero que mide el
efecto de una función del CFW sobre la foto**: dispara, escribe el selector de Picture Profile en la
copia de RAM del Backup (`qom-set /machine backup 107031C=06`), lo lee de vuelta, vuelve a disparar la
misma escena y exige que los dos JPEG (recortados en el `EOI`, D-27) sean distintos. Va **antes** de
`fn`/`menu`, y entre foto y foto espera a que la pantalla deje de estar negra —tras cada foto se queda
~2 min así y en ese rato se pierden las teclas (D-29)— y cierra el aviso de fecha si reaparece (D-28). El paso `menu` (06-12) abre el menú con `m`, comprueba que hay un
renglón resaltado y que `right` pasa a la pestaña siguiente (3 → 4), y lo cierra con `ret`: es la
primera función del CFW medida de punta a punta, sin OCR. El paso `fn` (06-12) abre la rejilla desde
la vista en vivo, exige que `celda_resaltada` diga qué celda está seleccionada y la cierra **con `f`**
(medido: `ret` no la cierra; si ninguna de las tres salidas vuelve a la vista en vivo, el paso `menu`
sale `BLOQUEADO` con la causa en vez de medir dentro de Fn). `funciones` lee de la cámara en marcha el
gancho de Focus Bracket y los selectores del Backup.. Si los diálogos de primera vez no se
cierran, `listo()` corta por reloj (`tope_s`, 300 s por defecto) y deja `dialogos_incompletos`: la
aceptación marca `ui` como `BLOQUEADO` con la causa en vez de seguir midiendo sobre otra pantalla. `CARPETA` se resuelve a absoluta (QEMU
arranca con el cwd del árbol del emulador). **El estado se lee, no se interpreta**: firma del framebuffer, fila y
pestaña resaltadas por color, Backup de la RAM, contador de la SD, klog y PC. El OCR no decide nada.
Si la UI no llega a la pantalla de disparo, los pasos que dependen de ella salen `BLOQUEADO` con la
causa, nunca en verde.

### 3 bis quinquies. Lo que la tarjeta y los ajustes copian de la cámara

Cuatro cosas del emulador salen de datos medidos en la cámara el 06-12-2026 y no de una suposición:

* **La tarjeta nace como la deja la cámara al formatear** (`completa.sd_crea`, C-08):
  `analysis/camera-dumps/20261206-sd-formateada/contenido` — AVF_INFO con INP/BNP de 32 MiB, M4ROOT,
  AVCHD/BDMV, SONYCARD.IND, DCIM/10040101 y MP_ROOT/100ANV01. El MBR es el suyo (una partición `0x0C`
  no activa en el sector 8192). Si el volcado no está, la tarjeta se crea vacía y no se inventa nada.
* **La cola del JPEG se pone a ceros** (`completa.sd_cola_ceros`/`sd_sana_colas`, C-19/D-27): las 82
  fotos de la cámara tienen tamaño múltiplo de 32 768 B, el `EOI` antes y ceros detrás; el invitado del
  emulador volcaba en la cola restos de su búfer. El paso `cola` de la aceptación exige que ya no quede
  nada que sanear.
* **El selector de Picture Profile** (`scripts/emu/pp.py`): PP1…PP9 = `00`…`08`, **Off = `09`**,
  PP10 = `0A`. `pp.otro(v)` da otro perfil válido para medir el efecto en diferencial.
* **El efecto se mide por píxeles** (`camara.huella_jpeg`): dos JPEG con distinto PP pueden diferir solo
  en APP1/EXIF. Si los píxeles no cambian, el paso sale `BLOQUEADO` con la causa (el ISP es sintético),
  nunca verde.

Y la referencia para cuando el ISP aplique algo: `scripts/emu/serie_color.py` deja el ΔE de la serie de
la cámara en `runs/serie-color/delta-e.json` — **ruido de luz 7,27**, los 41 looks de Film de 8,6 a 57,3,
los PP de 7,1 a 16,2 y el grano (20/50) por debajo del ruido. El criterio será que el ΔE
emulador-cámara de cada look quede por debajo de ese ruido.

### 3 bis quater. Ajustes del CFW en la NAND, fuera de la cámara

`scripts/emu/ajustes_nand.py` lee y escribe ficheros de la FAT de `/setting` de una imagen de NAND y
sabe reescribir una propiedad del `Backup.bin` con el checksum `Data_CalChecksum` recalculado:

```bash
python scripts/emu/ajustes_nand.py get NAND 0x107031C          # selector de Picture Profile
python scripts/emu/ajustes_nand.py pon NAND 0x107031C 06       # deja una copia NAND-ajustes.nand
```

**Ojo: la NAND del modelo no es un volcado lógico.** El `/setting` de la cámara está en `0x640000` del
dispositivo **lógico** (`partinf.conf`), pero el fichero del modelo es el **chip** (parche `184`), y el
reparto lógico→físico lo hace el invitado: medido, la FAT de `/setting` de una NAND del modelo aparece
en `0x14440000` (bloque 2594) y repartida, no en `0x640000` — y en el chip anterior estaba en
`0x12D00000`. Por eso `ajustes_nand.py` solo sirve sobre un volcado lógico; para la NAND del modelo el
camino es el del invitado (D-25):

```bash
python scripts/emu/completa.py setting lista  NAND            # qué hay en /setting (mdir)
python scripts/emu/completa.py setting lee    NAND --salida Backup.bin
python scripts/emu/completa.py setting escribe NAND Backup.bin [--salida NAND2]
```

`saca /dev/nflasha2` a RAM con `a6kcopy` en su initramfs de provisión, lo lee/escribe con `mtools` sobre
una copia y lo vuelve a programar por la ventana `provision=`. Para el efecto de una función sobre el
JPEG sigue mandando el Backup de la RAM (`camara.lector_backup`), que es el que lee el userland.

Con la cámara **en marcha** se escribe un ajuste en la copia de RAM del Backup —la tabla que lee el
userland, igual que cuando la interfaz escribe uno— por la **propiedad `backup`** de la máquina
(parche `181-backup-escritura.patch`): reusa `a6k_backup_set_u8`, la misma función que escribe la
interfaz, y recalcula `Data_CalChecksum`.

```bash
python scripts/emu/api.py --socket ~/.cache/a6000-emu/emu-fidelidad/api.sock \
    '{"cmd": "ajuste", "id": "0x107031C", "valor": "06"}'
python scripts/emu/prueba_efecto_pp.py CARPETA      # dispara, cambia el ajuste y vuelve a disparar
python scripts/emu/prueba_efecto_pp.py CARPETA --pid 0x1070107 --valor 05   # el mismo diferencial para NR
```

Medido el 06-12 en `runs/efecto-qom`: `00` → `06`, la cámara sigue viva, saca la segunda foto y
**los dos JPEG difieren** (primer byte distinto en el **268**): el Picture Profile llega al encoder.
Es el paso `funcion_pp` de la aceptación. El gdbstub ya solo se usa para leer.

El JPEG está completo (`ffd9` en 708 708, 708 710 B, igual que el golden) pero la entrada de
directorio declara 819 200 B y detrás del `EOI` quedan restos del disco: `completa.sd_lee` recorta en
el `EOI` (D-27); comparar el fichero entero contra la cámara no vale todavía.

### 3 bis ter. Cámara lista en un segundo: prearrancar y reutilizar

El snapshot por migración de QEMU todavía no devuelve la cámara a la vida (D-23), pero el caso de uso
—«probar en segundos»— sí está cubierto: se arranca **una vez**, se deja la cámara en la pantalla de
disparo y se pausa; cada prueba la reanuda en milisegundos. Medido: **98 ms** de entrega, misma firma
de pantalla, foto y apagado limpio (`runs/pool`).

```bash
# 1) imagen de partida: sale de la app de PlayMemories una vez y apaga limpio
python scripts/emu/prepara_arranque.py ~/.cache/a6000-emu/emu-fidelidad/runs/estado-listo
# 2) cámaras prearrancadas y pausadas (cada una con su copia reflink de NAND y su SD)
python scripts/emu/caliente.py prepara ~/.cache/a6000-emu/emu-fidelidad/runs/estado-listo/camara.nand ~/.cache/a6000-emu/emu-fidelidad/runs/pool --cuantas 2
# 3) un cliente se lleva una (ya reanudada) y suelta el hueco al terminar
python scripts/emu/caliente.py toma   ~/.cache/a6000-emu/emu-fidelidad/runs/pool
python scripts/emu/caliente.py suelta ~/.cache/a6000-emu/emu-fidelidad/runs/pool --indice 0
```

En Python, `caliente.toma(carpeta)` devuelve un `caliente.Externa`, que es un `Sesion` del arnés
(mismos `tecla`, `captura`, `hmp`, `klog`) pero **sin lanzar QEMU**.

## 3 ter. API de control (JSON por socket)

```bash
M/.venv/bin/python scripts/emu/api.py servidor NAND --socket /tmp/a6k.sock --sd sd.img &
M/.venv/bin/python scripts/emu/api.py cliente '{"cmd": "estado"}'
M/.venv/bin/python scripts/emu/api.py cliente '{"cmd": "tecla", "k": "m"}'
M/.venv/bin/python scripts/emu/api.py cliente '{"cmd": "parar"}'
```

Una orden por línea, una respuesta JSON por línea, sin dormidas fijas: `estado` (firma del framebuffer,
fila y pestaña resaltadas, Backup de la RAM, contador de la SD), `tecla`, `pc`, `captura`, `memoria`,
`klog`, `ulog` (el log del *userland*, que sigue vivo cuando el del núcleo se para), `espera` (por
evento), `backup`, `sd` (lista/extrae), `apaga` y `parar`. Una orden mala contesta
`{"ok": false, "error": …}` y el servidor sigue. Medido de punta a punta sobre la NAND del CFW:
`pc` → `0x40049E9C`, `estado.firma` → `554c82206e46b962`, `memoria 0x80000000` → `694d754d` («MuMi»).

## 4. La escalera BIS (sellado de la WBI)

```bash
M/.venv/bin/python scripts/emu/completa.py escalera PAQUETE CARPETA --minutos 20     # instala y sella
A6000_ESCALERA=1 A6000_PAQUETE=... $M/.venv/bin/python -m pytest tests/emu/test_devinfo_escalera.py -q
```

`escalera` instala el paquete en la NAND desde el PC, provisiona, arranca y espera
`SSBI Create Completed!`; luego vuelca `nflasha5` a `CARPETA/nflasha5.bin`. Con `--usb` instala por el
cable USB virtual con el actualizador de Sony (Darwin), como la cámara.

**Topes del arnés** (ninguno tapa el rojo: si se agotan, la corrida queda NO sellada y se apunta en
`corte`): `--minutos` es el tope de la escalera ya instalada (20 por defecto); y, para un encendido que
deja de avanzar, `UMBRAL_ATASCO_S` = 240 s sin mover el anillo del núcleo (`klog`) más
`GRACIA_ATASCO_S` = 90 s, tras los cuales la corrida se cierra con `corte: "atasco"` y su
`atasco.json` (CPU y marcas del cargador). Medido el 08-12 en `runs/d35/usb1`: 28,6 de los 53,8 min de
una escalera `--usb` eran esa espera muerta —la NAND no se escribía desde las 04:39:46 y la corrida
acabó a las 05:08:21—, mientras que la instalación de Darwin, que sí hace trabajo, son 23,3 min.

**No midas el sellado con `A6K_DEBUG_CONSOLE=1`.** Con la consola de depuración puesta, las **4 de 4**
escaleras por USB de `runs/d35` completan sus cinco pasos (`stage 1` ×5, `stage 2` ×4, el último
`LD3: Load Image WBI0`) y se quedan ahí: el anillo del núcleo clavado en 344-345 líneas con
`[ 4.4] Restarting system.`, CPU0 en reposo y sin `SSBI Create Completed!`. Sin ella, la misma escalera
sella a los **90 s** de instalar con `klog` de ~1 600 líneas (`runs/d35c`). La corrida lo avisa en su
JSON (`aviso_consola`) y lo abierto es *por qué* lo impide (`EMU-FID-ESCALERA-CONSOLA`).

Con `--updater` (o `--usb`) deja `/setting/updater/mode`, que es lo que el actualizador escribe antes de
reiniciar: Loader3 entonces arranca el **núcleo del actualizador** (`nflasha1:/boot/vmlinux.bin`, 977 KB)
en vez del de la cámara (3,4 MB), que es el camino real de la escalera.

`--updater` **solo** no instala, y es fiel: el userland del actualizador pide el modo actualización al
sub-micro (`Darwin: state 4 (update mode)`) y espera al PC que manda el paquete. El JSON de la corrida lo
dice (`esperando_pc: true` y su `nota_updater`). El camino que instala es `--usb`, con el cable virtual.
Ejemplo:

```bash
M/.venv/bin/python scripts/emu/completa.py escalera - CARPETA --updater --minutos 15
```

**Cuidado con el estado de partida.** Una NAND de fábrica provisionada del volcado **se apaga** en
frío: es la cadena real `add_off_factor: 0x13` → `0x1d` → `SUS_ERROR` (D-01). Para arrancar de verdad
hace falta una NAND sellada o un estado con la batería inyectada (`scripts/wbi/injerta_bateria.py`).

## 5. Bisecar la pila de parches

`orden.txt` es la lista; `montar.sh` aplica lo que falta. Para saber qué parche rompe algo:

```bash
A6K_DEVINFO="0,0xc0000c00,6,1,0x800,0x2e,5,0xc350,0,0,0,0,4"   # devinfo viejo, sin recompilar
A6K_ESTRICTO=trampa A6K_TRAZA=1                                  # MMIO sin decodificar: traza y trampa
A6K_LENS_LOG=1                                                   # trama F0 completa en hexa
A6K_PTW_LOG=1                                                    # fallos del *page walk* con va/pa/TTBR (162)
A6K_NAND=... A6K_SD=...                                          # dispositivos de la máquina
```

Las palancas de cada parche están en su cabecera (`grep -n "A6K_" scripts/emu/maquina/*.patch`).

### Ver la cadena de suspensión (y por qué la escalera se apaga en frío)

El núcleo corta el registro en `Suspending console(s)` salvo que su línea de órdenes lleve
`no_console_suspend`. `Sesion` tiene el atajo:

```python
s = C.Sesion(nand, carpeta, cmdline_extra="no_console_suspend")
...
print("\n".join(s.dmesg()))     # UDIF: suspend start/end: <dispositivo> … y el que falla
```

**Cuidado: la suspensión no es la causa del apagado en frío (corregido el 06-12).** La cadena de
dispositivos está limpia; el apagado lo decide **antes** el invitado por temperatura de caja: la trama
del sub-micro llevaba `+0x3A = 0` («sin medida»), upm la leía como nivel 5 y escribía
`[M_ROOT] setCautionOffFactor() OffFactor : OFF_BY_BOX_THERMAL`. Con
`170-termistor-caja-medido.patch` (`+0x3A = 0x027D`) ni la NAND de fábrica ni la del CFW se apagan y
las dos pintan el diálogo de primera vez. Para verlo en vivo:

```bash
# traza de la decisión térmica de upm (escribe en el anillo del invitado y en un fichero)
python scripts/emu/completa.py arrancar NAND CARPETA --segundos 200   # con -M termica=si,ver abajo
```

```python
s = C.Sesion(nand, carpeta, ("-M", f"sony-a6000,termica=si,trazas={carpeta}/trazas.txt"))
```

`caja=<código>` dentro de la banda `0x244..0x2B4` es sano (`nivel=2, motivo=normal`); `caja=0` es el
aviso máximo. La palanca `-M sony-a6000,thermal-codes=BOX[,BATT]` y `A6K_TRAMA_POKE="0x3a=.."` sirven
para bisecar sin recompilar.

**La NAND maestra es de solo lectura (D-21).** El invitado la escribe en cada arranque (sella la WBI,
deja marcas), así que el maestro se copia con `cp --reflink=auto` a `runs/<paso>/` y se arranca la
copia; arrancar el maestro «para mirar» invalida las corridas siguientes (se quedan en ~107 líneas de
`klog`).

Con `no_console_suspend` se ve la cadena entera de ~40 dispositivos. Medido el 05-12: **todas** terminan en
`UDIF: suspend end`, `PM: late suspend of devices complete` y `Disabling non-boot CPUs`, así que el
fallo que deja `sus_error = 1` en `0x80021060` no es de ningún `.suspend()` de dispositivo: está en
`udif_driver_suspend()`, que corre en `cxd90014_pm_prepare()` (`pm.c:249`) **antes** de congelar los
procesos y no imprime nada. El volcado de la cámara en un apagado bueno trae `sus_error = 0`
(`tests/emu/test_handoff_camara.py`).

## 6. Pruebas

```bash
M/.venv/bin/python -m pytest tests/emu -q                       # 70 pruebas, 6 omitidas (sin QEMU)
M/.venv/bin/python -m pytest tests/test_emu_wbi_25_integracion.py tests/test_order.py -q
python3 scripts/audit/check_order.py
```

Lo que corre sin cámara ni firmware no prueba comportamiento: prueba que el modelo y los parches
dicen lo que creemos. La evidencia de comportamiento sale de `completa.py arrancar/escalera` y de los
volcados de `analysis/camera-dumps/`.

## 7. Espacio y limpieza

* Todo lo grande vive en `~/.cache/a6000-emu/` (btrfs, reflinks). Una NAND son 512 MiB lógicos;
  copiarla con `cp --reflink=always` cuesta 0 B hasta que se escribe.
* `btrfs filesystem du -s <dir>` dice lo que ocupa de verdad; `du` miente con reflinks.
* Las carpetas de ejecución (`runs/`, `build/emu/*`) se pueden borrar por PID de proceso terminado:
  guarda las N de la última tanda y todas las fallidas.
* `build/` está fuera de git: no se commitea nada de ahí.
