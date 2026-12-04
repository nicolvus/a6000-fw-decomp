# Grano de Film: de la fila del menú al JPEG (F3, 03-12-2026)

**Estado: la cadena está entera y medida en el PC y en la máquina completa con SD; el 4.27 instalado no puede verse el grano
por tres motivos independientes, y solo uno de ellos se arregla con la tarjeta.** Este informe fija la causa con bytes, el arreglo,
las medidas y lo que falta por verificar en la cámara.

## 1. Qué se rompía

El aviso de la cámara fue «el grano no funciona» con el 4.27. La auditoría del 03-12
([punto 3](../reports/camara-auditoria-funciones-20261203.md)) dejó la cadena como «no calificable como grano automático por toma» y con cuatro
sospechosos. Comprobados uno a uno:

### 1.1 La fila existe (no había que crearla)

El `/usr` del 4.25 —byte a byte el del 4.27 instalado— **ya lleva** la fila «Grano» y el hilo que la lee:

| Comprobación | 4.22 (`build/cmp/t422`) | 4.25 (`build/cmp/t425`) |
|---|---|---|
| `share/app/string_*.uxc` con «Grano» | 0 de 66 | **25 de 66** |
| `lib/viewUnified2.so` | 8 216 112 B, sin `/tmp/film_grano` | 8 225 872 B, **con `/tmp/film_grano`** |

Es decir: el rótulo de la fila y sus opciones están en los textos, y el escritor del fichero (`GRANO_FICH` de `films.c`) está dentro
de `viewUnified2.so` (una sola referencia, la del hilo `films_hilo` que arranca en `DT_INIT`). **No se creó ninguna fila nueva.**

### 1.2 La tabla del menú era invisible (causa principal, y no la arregla la SD)

La fila guarda el **índice** y `films.c` lo traduce a la intensidad 0…100 de `textura_aplica` con esta tabla:

```python
GRANO = (("Off", 0), ("Suave", 3), ("Medio", 7), ("Fuerte", 12))     # antes
```

`textura.c` da una amplitud máxima de **±26 LSB** con `grano = 100` (`GRANO_MAX`, envolvente `l·(255−l)`). Con `grano = 12` la
amplitud en medios tonos es de **±3 LSB**, y eso, después de recomprimir a q=98, queda por debajo del ruido del propio recodificado.
Medido sobre una foto real de la cámara (`analysis/camera-dumps/20261026-T024-darwin-tipo0/fotos/DSC03085.JPG`, 6000×4000, recorte
central de 1500×1000, binario ARM real bajo `qemu-arm`, LUT identidad 17³):

| Intensidad | Alta frecuencia (σ del paso alto, canal G) | Diferencia media vs original |
|---|---|---|
| 0 (recodificado q=98, sin textura) | 1,251 (**+1,7 %**) | 0,22 LSB |
| 3 (antes «Suave») | 1,251 (+1,7 %) | 0,22 LSB |
| 7 (antes «Medio») | 1,252 (+1,8 %) | 0,48 LSB |
| **12 (antes «Fuerte»)** | **1,262 (+2,6 %)** | **0,94 LSB** |
| 20 («Suave» nuevo) | 1,294 (+5,2 %) | 1,52 LSB |
| 25 | 1,317 (+7,1 %) | 1,83 LSB |
| 35 | 1,391 (+13,1 %) | 2,56 LSB |
| 50 («Medio» nuevo) | 1,544 (+25,6 %) | 3,59 LSB |
| 70 | 1,801 (+46,5 %) | 5,05 LSB |
| **100 («Fuerte» nuevo)** | **2,213 (+79,9 %)** | **7,14 LSB** |

Sobre otra foto (`DSC03090.JPG`, escena más plana) la misma tabla da +22,9 / +97,2 / +248,5 %. Conclusión: el grano **sí llegaba a
los bytes** con la tabla vieja, pero «Fuerte» movía lo mismo que el recodificado y no se veía. Es la causa que explica el aviso
incluso con la tarjeta puesta.

### 1.3 `lutdcim.sh` omitía la foto ya procesada y no avisaba de la memoria

- La salida era `LUT_OUT/<lut>/`, sin el grano en la ruta: si la foto ya tenía copia, **se omitía aunque el grano fuese otro**
  («0 fotos»). Cambiar de Suave a Fuerte no cambiaba nada.
- No activaba el modo de coste mínimo (`-r`, G122 §V4), que da el mismo byte con la mitad de tiempo.
- Con textura, `textura_aplica` necesita 3·w·h (RGB) + 2·w·h (luminancia y máscara) ≈ **120 MB a 24 MP**; si `malloc` fallaba,
  `textura.c` volvía **sin error** y el JPEG salía sin grano sin que nadie se enterase.

### 1.4 El disparador del procesado no existe: es un lote que se lanza a mano

No hay ningún llamador automático dentro de la cámara: `lutjpg` es un binario de la SD y el JPEG lo procesa `lutdcim.sh` desde el
shell (telnet). Eso no cambia y **no se puede disimular**: el grano es post-proceso, no una etapa del ISP. Lo que sí se puede es
que el lote sea correcto, rápido y se pueda lanzar justo después de un disparo (`ultima`).

## 2. Arreglo

| Fichero | Cambio |
|---|---|
| `scripts/lut/film_userland.py` | tabla del menú `0 / 20 / 50 / 100` (la escala es la de `textura_aplica`: 100 = ±26 LSB) |
| `scripts/lut/userland/films.c` | la intensidad se escribe como texto decimal **sin ceros delante y hasta tres dígitos** («0», «20», «50», «100»); antes el búfer era de 2 dígitos |
| `scripts/lut/userland/lutdcim.sh` | ruta de salida `LUT_OUT/<lut>/g<grano>/` (cambiar el grano rehace la foto), `-r`, guarda de memoria (150 MB, `/proc/meminfo`) con `exit 2`, argumento `ultima`, y resumen con nº de fallos (`exit 3`) |
| `scripts/lut/sd_textura.py` | (nuevo) deja lista la carpeta que va a la SD: compila/copia `LUT/lutjpg`, escribe la LUT y copia el lote |
| `tests/lut/test_grano_cadena.py` | (nuevo) 8 regresiones: tabla visible, tres dígitos, `-t`, `-r`, reproceso al cambiar el grano, guarda de memoria, `ultima` y cadena completa con el binario ARM |

### Reproducir

```bash
P=/home/nicolas/Documents/a6000/sony-a6000-electronic-shutter/.venv/bin/python
cd /home/nicolas/Documents/a6000/work/camara-integrado

# 1) las pruebas del PC (textura, tres dígitos, lote, cadena con el binario ARM)
$P -m pytest tests/lut/test_grano_cadena.py -q

# 2) el binario y la carpeta de la SD
$P scripts/lut/lutjpg.py                       # build/lutjpg/lutjpg (necesita zig y libjpeg estática)
$P scripts/lut/sd_textura.py CARPETA           # CARPETA/LUT/{lutjpg,LUT1.cube,lutdcim.sh}

# 3) en la máquina completa (arnés de SA-0): NAND sellada + SD y un disparo; después el lote sobre lo extraído
$P scripts/emu/completa.py sd crear sd.img --carpeta CARPETA     # la carpeta de sd_textura.py
$P build/emu425/harness.py humo build/emu/SA5 --sd              # arranque, menú y una foto en DCIM
$P scripts/emu/completa.py sd extrae sd.img sd-extraida
printf '100\n' > grano && \
  env LUT_SD=sd-extraida LUTJPG_BIN=<envoltorio de qemu-arm> FILM_GRANO=grano MEMINFO=/proc/meminfo \
  sh scripts/lut/userland/lutdcim.sh
```

La tabla se ha re-hecho con tres medidas y no a ojo: 20 es el primer valor que se separa del recodificado (+5 %), 50 el que se ve
sin discusión (+26…97 %) y 100 el máximo del mecanismo (±26 LSB). No se ha tocado `textura.c` ni `lutjpg.c`.

### Construcción con el arreglo

```
$P scripts/gui/build_cfw_film.py build/cfw428-SA5 --version 4.28 --funciones film,pp,exfine,nr,fb
```

- `firmware.tar` SHA-256 `fe971d82d47270b78832d1df88fd50d569d5fd8b7fa59f68671cf68fc4f67aca`
- `.dat` SHA-256 `21cd8418b75adfad2f2aeaf457ab7c1e9c9a3471cd3b4ea7beace927a842a4f3`
- El `/usr` del 4.28 frente al del 4.25: **solo `lib/viewUnified2.so`** (8 225 872 → 8 226 096 B). La tabla vieja aparece
  exactamente 1 vez en el del 4.25 y 0 en el del 4.28; la nueva (`00 14 32 64` = 0, 20, 50, 100) al revés: 0 y 1.
- `verifica_cfw424.py` contra el 4.25 (no hay base 4.22 en el worktree): el av-cam del 4.28 es **byte a byte el del 4.25**
  (`avcam.bytes_cambiados_vs_4_22: 0`), con Film, NR y Focus Bracket presentes y sin solapes (`avcam.sin_solapes: true`) y sin el
  núcleo ISO (`avcam.sin_nucleo_iso: true`). Los miembros que difieren son nflasha15 y los sumarios, como se espera.

## 3. Qué debe llevar la SD (exacto)

```
/                          raíz de la tarjeta (FAT32)
├── LUT/
│   ├── lutjpg             binario ARM estático (416 296 B), Cortex-A5 sin NEON; `scripts/lut/lutjpg.py` lo compila
│   ├── LUT1.cube          LUT 3D de cualquier tamaño (`LUT_3D_SIZE` 2…129). Identidad = solo grano; un look = color + grano
│   └── lutdcim.sh         el lote (copia de `scripts/lut/userland/lutdcim.sh`)
├── DCIM/100MSDCF/*.JPG    las fotos las escribe la cámara; los originales NO se tocan
└── LUT_OUT/LUT1/g<grano>/ lo crea el lote: <carpeta>_<foto>.JPG
```

- En la cámara: `sh /android/mnt/sdcard/LUT/lutdcim.sh` (o `… lutdcim.sh LUT/LUT1.cube 98 ultima` para solo la última foto).
- `/tmp/film_grano` **no va en la SD**: lo escribe el hilo de la GUI con la intensidad del menú (`cat /tmp/film_grano` en telnet
  tiene que decir `100` con «Fuerte»).
- La carpeta se prepara sola con `scripts/lut/sd_textura.py CARPETA` (y `--lista` imprime este cuadro).
- Sin grano (`Off`), la salida es `LUT_OUT/<lut>/…` como en G91.

## 4. Prueba en la máquina completa con SD

Una sola sesión de QEMU, en la plaza `emu.lock.1` del arnés de SA-0 (`with bloqueo(): Camara(carpeta, sd=True)`), con la NAND
sellada 4.25 (la del 4.27 instalado; la NAND de `build/emu425/escalera` no se toca: el arnés copia) y la SD que prepara
`sd_textura.py`. Evidencia en `build/grano-f3/` (`grano.log`, `fase.json`, capturas, la SD extraída y los JPEG).

Qué pasó, en orden:

- Arranque: 12 avisos de primera vez aceptados, primero a los **20,9 s**; pantalla de disparo a los **686 s** (había dos QEMU a la
  vez en la máquina, el arranque se estira).
- **Disparo correcto**: la cámara escribió `DCIM/10040101/DSC03046.JPG`, 6000×4000, EXIF `SONY` / `ILCE-6000`, 819 200 B,
  sha256 `b496f60c2c115e67…`.
- **El shell de la cámara no responde** en esta NAND: 8 intentos por el socket de UART2 (`A6K_SHELL`, `console=ttyAM1`) dieron
  `ShellError` y luego `TimeoutError`, sin una sola línea de vuelta. Por eso `lutdcim.sh` **no se ha podido lanzar dentro del
  invitado**; queda como la limitación §6.1.
- **La fila «Grano» no se pudo fijar en esta sesión**: el aviso de área/fecha no lleva botón naranja grande, así que
  `completa.dialogo()` no lo reconoce, `listo()` lo dio por bueno y la cámara se quedó en la pantalla «Ajuste fecha/hora»; el Backup
  `0x107021A` se leyó `00` y las teclas del menú se fueron a los ajustes de fecha. Es un fallo del arnés, no del grano (§6.2).
- **La cadena del JPEG sí está medida con la captura de la cámara y la misma SD.** Con el árbol extraído de la tarjeta
  (`build/grano-f3/sd`: `LUT/lutjpg` 416 296 B, `LUT/LUT1.cube` identidad 17³, `LUT/lutdcim.sh`) y `/tmp/film_grano` = `100`:

```
$ env LUT_SD=build/grano-f3/sd LUTJPG_BIN=<envoltorio de qemu-arm> … sh scripts/lut/userland/lutdcim.sh
1 fotos -> …/LUT_OUT/LUT1/g100 (-t 100,0,0,0)         # 24 MP con -r: 6,4 s, 0,27 s/MP en qemu-arm
```

| JPEG (6000×4000) | Bytes | sha256 | σ paso alto (G) | media \|Δ\| vs original |
|---|---|---|---|---|
| original de la cámara | 819 200 | `b496f60c…` | 0,898 | — |
| `LUT_OUT/LUT1/…` (grano Off) | 738 317 | `1bbaaeec…` | 0,886 (−1,4 % por la recompresión) | 0,07 LSB |
| `LUT_OUT/LUT1/g100/…` (**Fuerte**) | 17 449 633 | `c8f63f31…` | **10,161 (+1 047 % frente a sin grano)** | **7,78 LSB (máx 39)** |

La imagen sintética del emulador es muy lisa (σ 0,9), así que el grano se dispara; sobre las fotos reales de la cámara la subida es
la de §1.2 (+5 / +26…97 / +80…248 %). El tamaño del JPEG con «Fuerte» (17 MB a q=98) es la factura de rellenar de ruido 24 MP.

**Segunda sesión, para fijar el grano en el menú: no llegó.** Con `sd=True`, la SD y `listo(dialogos=0)` se aceptaron 2 avisos
(primero a los 15,8 s) y a los ~640 s la pantalla quedó **negra con «SERROR»** en el OSD (el `qemu.log` no muestra `power-on` de
más: la cámara se quedó en el estado de excepción). El Backup `0x107021A` se leyó `00` y el menú no se abrió. No hay `assert` en
`dmesg`/`klog` (la RAM estaba ya reiniciada). Evidencia: `build/grano-f3/sesion2/` (`menu.log`, `menu.json`, `d.png`). Con esto, la
lectura del Backup por el menú queda pendiente para el arnés de SA-0 (`abre_ajuste`/`abre_carpeta` por OCR).

## 5. Regresiones

`tests/lut/test_grano_cadena.py` (8 pruebas, todas verdes). Las dos que fallan **con el código anterior**:

- `test_la_tabla_del_menu_se_ve_sobre_una_foto_de_la_camara`: con 0/3/7/12 mide +0,3 / +0,9 / +3,7 % en el recorte del test, por
  debajo de los umbrales 4 / 20 / 50 %; con 0/20/50/100 mide +9,8 / +49,4 / +144,1 %.
- `test_lutdcim_rehace_la_foto_cuando_cambia_el_grano`: el `lutdcim.sh` de HEAD, ejecutado en el mismo escenario, responde
  «1 fotos» con grano 20 y **«0 fotos»** con grano 100 (no rehace nada) y llama a `lutjpg` sin `-r`; el nuevo responde «1 fotos»
  las dos veces y deja `LUT_OUT/LUT1/g20/…` y `LUT_OUT/LUT1/g100/…`.

Medido con `pytest tests/lut/test_grano_cadena.py` (8 passed) y `ruff` limpio en los ficheros nuevos.

## 6. Límites (lo que no está verificado)

### 6.1 El shell de la cámara no responde en la NAND del 4.25 (arnés)

`A6K_SHELL` (`console=ttyAM1` + `shell-socket`, la vía que documenta el emulador en `docs/reference/RE_GUEST_SHELL.md`) no contesta
en esta NAND: 8 conexiones, cero bytes. Candidatos a mirar por SA-0: el arranque de la 4.25 pasa por un **HOT resume** antes del
`Kernel Jump MODE#2`, y `RE_UART_RESUME.md` describe justo el `BUG` del driver PL011 de Sony (printk bajo el candado del puerto) en
el primer TX después de un resume; `loglevel=4` lo evita en el firmware 1.10, no está medido aquí. Mientras no haya shell, **el lote
hay que lanzarlo con telnet en la cámara real** (que es como se usa) y en el emulador solo se puede medir la cadena por piezas.

### 6.2 El aviso de área/fecha no lo ve `completa.dialogo()` (arnés)

`dialogo()` cuenta píxeles naranjas (botón de acción grande). El aviso de «Configuración área / Fecha/Hora» no los tiene: pulsado
«abajo»+«Intro» a mano desaparece, pero `listo()` no lo detecta, se queda esperando y luego deja la cámara **dentro** de «Ajuste
fecha/hora», donde las teclas del menú cambian la fecha en vez de navegar. Medido: `dlg.png` del 03-12 22:12 con el diálogo en
pantalla y `dialogo() = False`. Arreglo propuesto (SA-0): reconocerlo por OCR («Configuración área», «Ajuste fecha/hora») o por la
presencia de «Cancelar»/«Intro» en la franja inferior.

- **El 4.27 instalado tiene la tabla vieja.** El arreglo entra con el 4.28: hasta que no se instale una build con esta tabla, en la
  cámara el grano seguirá siendo el de antes (+0,94 LSB de media en «Fuerte»), aunque la SD esté perfecta.
- El id `0x107021A` sigue **sin probarse en cámara**: es 1 B de valor 0 de fábrica según el hueco de G123. Tampoco se ha podido
  leer del Backup en el emulador (§4, el menú no llegó a abrirse por el diálogo de fecha): lo que hay de la fila es la evidencia de
  bytes de §1.1 y la prueba del hilo en Unicorn (`tests/lut/test_grano_cadena.py`). La persistencia real tras apagado, sin medir.
- Tiempo y memoria reales: los 24 MP con `-t` piden ~120 MB y el binario ARM tarda ~15 s por foto bajo `qemu-arm`; en la Cortex-A5
  de la cámara no hay cronómetro. El lote comprueba `/proc/meminfo` antes de empezar, pero no mide el pico real.
- **No es automático por toma**: hay que lanzar el lote (o `ultima`) por telnet. Automatizarlo exigiría un llamador dentro de la
  cámara que hoy no existe.
- El modo `-r` da el mismo byte que el normal (G122 §V4, `tests/test_g120_textura.py`), pero no se ha medido su tiempo en el hardware.
- Observación de otra área, no tocada aquí: `tests/lut/test_film_gris_f1.py` (SA-1) deja `pp_menu_spec.M.TREE` apuntando a las
  filas de Film y hace fallar `tests/test_cfw_ajustes.py::test_menu_descriptor_solo_respaldo` y `…_tabla_valores_no_nula`
  (`KeyError: 'film1'`) cuando se ejecutan en la misma sesión de pytest. Por separado, los dos pasan.
