# Lo que hace falta medir en la cámara

> Lista de **dumps y mediciones** que no se pueden obtener sin la cámara, ordenados por cuánto
> desbloquean. Cada fila dice: qué dato falta, qué subsistema depende de él, cómo obtenerlo
> exactamente, riesgo y precauciones, y qué prueba se desbloquea.
>
> **Nada de esta lista se ha ejecutado.** No hay cámara en esta sesión, no se ha flasheado ni
> instalado nada. La autorización para cada punto la da el usuario **caso por caso**; los que
> escriben NVRAM (`0x1850000`/`0x1850001`) o instalan firmware necesitan autorización expresa y un
> Backup previo (fila T0NN, ver `docs/STATE.md`).
>
> Referencia de fidelidad: [`docs/reports/emu-fidelidad.md`](../reports/emu-fidelidad.md).

## Estado a 07-12-2026 (datos de la cámara 4.27)

| Antes | Ahora | Qué lo cambió |
|---|---|---|
| C-01, C-15, C-16 | **SUPERADAS** | El frío llega a la UI y D-17 está cerrado (termistor de caja): la NAND, el arranque y la cadena de suspensión ya no bloquean nada. Se conservan como historia. |
| C-03 | **CERRADA** | `20261206-sd-usb/MP_ROOT/MAH04211.MP4` + `.THM` (5,9 MB), `PRIVATE/M4ROOT/MEDIAPRO.XML` y `AVF_INFO/` — contenedor, códec, audio e índices reales. |
| C-06 | **CERRADA** | Los 4 volcados del 08-11 (`esram-0xc0000000.bin`, `+0xC00`) dan `00 00 01 00 02 00 03 00 04 00 05 00 ff ff`: seis bloques reservados, **sin** malos de fábrica. El modelo ya los tiene (`bad_pblks_fabrica`). |
| C-08 | **CERRADA** | `20261206-sd-formateada` (MBR, árbol y clúster): la SD emulada parte de ese estado (`completa.sd_crea`). |
| C-19 | **CERRADA** | Las 82 fotos de `20261206-sd-usb`: tamaño múltiplo de 32 768 B, `EOI` antes y **cola a ceros**. D-27 corregido en el emulador (`sd_sana_colas`). |
| C-17 | **CERRADA** | Tres fuentes coinciden en las 13 palabras (SRAM `+0x3F00`, service mode del 20-10 y PA `0x8cff9f40` de la RAM). Es el defecto del modelo (parche `182`) y sus códigos térmicos ya están aplicados (`186`: caja 655, batería 103, `.data` de `upm` en PA `0x8d0d4940`). Lo que quedaba abierto, la geometría, **no es un dato de la cámara que falte**: el chip medido (2048 B de página, 64 de repuesto, 4096 bloques/die, dos planos) ya está en el parche `184` (en la pila desde el 07-12), monta, provisiona, el frío llega al userland y la escalera sella (`runs/esc184`); C-21 **no hizo falta** (ver su fila). |
| C-21 | **NO HACE FALTA (07-12-2026)** | La geometría del chip que pedía un lector físico salió de los datos que ya había: los registros del controlador (`regiones-20261020/nandreg_*`: `0x170 = 0x800`, `0x180 = 0x40`, `0x140/0x270` dos planos) y el `init_param` de 45 palabras del eSRAM (`20261108-swd-344a/esram-0xc0000000.bin` +`0x1514`, maker `0xAD`). Con eso el parche `184` sirve el chip de la cámara, la NAND se provisiona y el frío llega al userland (`runs/arr184`); el reparto de planos salió de `nand.ko` y de los bytes de `dnflasha3`. |
| — | **C-22 (cerrada, respondida por el usuario)** | El aviso de fecha está cerrado en caliente (parche `188`) y en frío: con la pila interna buena, sacar la batería **conserva la hora** y la cámara arranca normal, sin aviso; el que la pierde es el CFW. El modelo ya lo reproduce (`runs/d33-frio`). |
| C-23 | **IDENTIFICADA (07-12-2026)** | La lectura es el ADC de la unidad 1, canal 11 (PA `0xF2407040`, `u16` de 10 bits) y el fallo era el fondo de escala: con 1023 cuentas la NTC divide por cero y devuelve el código 5. El modelo pone 655 cuentas (0x028F, `upm.data` del 06-12) = 29.8 °C y el error desaparece (0 en 120 s, `runs/temp-verifica`). Solo falta el número exacto del imager en hardware |
| C-05 | **AVANZADA** | La serie de color (41 looks + 10 PP + grano, RAW+JPEG de cada toma) sustituye a la carta: `serie_color.py` deja la referencia de ΔE (ruido de luz 7,27; look30 57,3; PP de 7,1 a 16,2; grano por debajo del ruido). |
| C-14 | **AVANZADA** | `ram_0x83400000.bin` (4 MiB) existe, pero se volcó con **Tweak abierto, no en la pantalla de disparo**: sirve para el formato del log, no para el estado de disparo. |
| C-07 | **AVANZADA** | `regiones-20261020/nandreg_0x20000_0x10000.bin` da los registros del controlador con la cámara en marcha; comparados con `init_reg_param` del modelo (ver la ficha). |

## Prioridad 1 — desbloquea la aceptación completa del CFW

### C-01. NAND + WBI de un estado que arranque hasta la pantalla de disparo

* **Qué falta:** una NAND (o solo su `nflasha5` + `/setting`) cuyo arranque en frío llegue a la
  pantalla de disparo. Con la NAND de fábrica del volcado, el emulador reproduce la cadena real
  `add_off_factor: 0x13` → `0x1d` → `SUS_ERROR` → apagado (D-01), así que **ninguna** prueba que
  empiece en frío vale como evidencia.
* **Subsistema:** arranque (11) y todo lo que cuelga de él.
* **Cómo:** en la cámara, con el firmware que se quiera probar, instalar el paquete por USB (R48 o
  `pmca-console firmware --reflash`), dejar acabar la escalera BIS hasta `SSBI Create Completed!`,
  apagar con la palanca y volver a encender hasta la pantalla de disparo. Después:
  `scripts/updater_nand_dump.py` en modo actualizador (PULL de `/dev/nflasha5` y `/dev/nflasha2`)
  más el `volcado` de RAM del arranque sano (`boottime` y `klog`).
* **Rango/tamaño:** `nflasha5` 60 MB (`0x3B40000`, `0x3C00000`) y `nflasha2` 13 MB; los anillos son
  dos buffers de 0x20000 B en `0x834E0000` y el de boottime.
* **Riesgo:** bajo (solo lectura). El volcado lleva el número de serie y los ajustes: no se versiona
  (`*.bin` está en `.gitignore`).
* **Desbloquea:** `tests/emu/test_devinfo_escalera.py`, `build/emu425/aceptacion428.py` completo, y
  `A6K_FRIO` (EMU-FID-FRIO).

### C-02. Estado de batería y térmico que el firmware lleva en `upm.data`

* **Qué falta:** los valores reales de la batería/térmica que el firmware escribe en `upm.data`
  (grupo de `upm.ko:.data`), para que el modelo no invente caja 637 (que da nivel 2 y nunca dispara).
* **Subsistema:** periféricos (9), térmica, y los apagados `OFF_BY_BOX_THERMAL`/`OFF_BY_MEDIA_THERMAL`.
* **Cómo:** con la cámara arrancada y estable, lectura por SWD de las palabras del grupo
  (`upm.data+0x390`, `+0x370`, `+0x130`) en dos condiciones de temperatura conocidas (una en frío y
  otra tras 5 min de vídeo), anotando la temperatura ambiente y la del cuerpo con termómetro.
* **Riesgo:** bajo (lectura). No escribir esas direcciones.
* **Desbloquea:** EMU-WBI-03-A (factores 19/15 predichos) y D-05.

### C-14. El log del *userland* de la cámara (área `0x83430000`) en la pantalla de disparo

* **Qué falta:** el volcado del área de log del userland de la cámara —la que en el emulador está en
  `0x83430000`, 64 KiB— **con la cámara encendida y en la pantalla de disparo**, más la lista de áreas
  de `ulogio` que lleva `/setting/ulogio.bin`. Sin eso no hay con qué comparar el único registro que
  sigue vivo cuando el klog del núcleo se para (D-12), y no se puede decidir si
  `[viewRootPowerSW] pExpModeLCD is NULL` y `[CAMERA_MAIN_IM] Error : GetImagerTemperature` son del
  emulador o de la cámara.
* **Subsistema:** Android/userland (10) y pantalla (7); es lo que hoy bloquea D-12.
* **Cómo:** con la cámara encendida y estable en la pantalla de disparo, volcar por SWD
  `0x83400000`–`0x83800000` (4 MiB; el área útil son 64 KiB, el resto da contexto) con el script de
  `scripts/updater_*`/openocd que ya se usa para `analysis/camera-dumps/*/esram-*`. Alternativa sin
  sonda: `pmca-console` o el shell del actualizador **no** sirven aquí (la cámara tiene que estar
  arrancada de verdad); si se puede, vale también un volcado de RAM completa
  (`ram_0x80000000.bin`, 1 GiB) como el de `full-20261020-nand`, pero **en modo disparo**, no en el
  actualizador.
* **Riesgo:** bajo: es lectura por SWD con la cámara encendida. No escribir nada, no reiniciar la
  sonda, y no dejarla conectada al apagar (la sonda se queda con el bus).
* **Desbloquea:** la prueba de oro `tests/emu/test_ulog_camara.py` (comparar la traza del userland
  emulador vs cámara, tarea por tarea) y la decisión sobre `pExpModeLCD`; hoy el emulador solo se puede
  comparar contra sí mismo en esa capa.

### C-15. Qué hace la cámara al final de cada paso de la escalera (reinicio del SoC)

* **Qué falta:** la secuencia real de un paso de escalera en la cámara, desde `Suspending console(s)`
  hasta el reinicio. En el emulador el invitado pide el reinicio escribiendo `0x11` en `0xF2915044`
  (`MISC_RSTREQ_SET`, `core.c:214-227` de la fuente de Sony) y **no llega a hacerlo** (D-16); para
  saber si el fallo es del modelo hay que ver qué escribe la cámara y qué `sus_error` deja antes.
* **Subsistema:** arranque/actualizador (11), y con él el sellado de la WBI y todo el CFW.
* **Cómo:** con la cámara corriendo una escalera (instalar el paquete por USB con `pmca-console firmware`,
  como en `analysis/camera-dumps/20261128-411-bis/install.log`), dejar corriendo `sonda`/`openocd` y
  capturar por SWD, en cada paso: (a) el `klog`/`ring` completo del paso, (b) el valor de
  `0xF2915044`/`0xF2915048` justo antes y después del reinicio, (c) el `pc` del último hilo vivo.
  Alternativa sin sonda: volcar la DDR entera tras el primer paso (como `full-20261020-nand`) y buscar
  en ella `Restarting system.` y la palabra `0x00000011` en la pila del hilo que reinicia.
* **Riesgo:** bajo (lectura). No escribir `0xF2915044` a mano: un valor equivocado lleva a un estado del
  que solo se sale quitando la batería.
* **Desbloquea:** D-16 y, detrás, EMU-FID-ESCALERA (WBI sellada) → el CFW se puede probar en la máquina
  completa. La prueba que se desbloquea es `tests/emu/test_devinfo_escalera.py` en verde más
  `python scripts/emu/aceptar.py NAND CARPETA` con `arranque`, `ui` y `foto` verdes.

### C-16. La cadena de suspensión de la cámara (`sus_error`) paso a paso

* **Qué falta:** qué `*_suspend()` devuelve error en la cámara cuando no lo hay, y con qué valor de
  `sus_error` sale cada paso. En el emulador **cada** paso acaba en `sus_error 1` y el sub-micro apaga
  en frío (D-17), así que la escalera no encadena; sin el dato de la cámara no se sabe si el fallo es
  del modelo (un dispositivo que no responde) o del propio paquete. **Dato de la fuente de Sony:** `sus_error`
  solo se pone si `udif_driver_suspend()` falla (`pm.c:249`), o sea que el candidato número uno es la pila
  USB/UDIF; lo que falta de la cámara es con qué valor sale `sus_error` en un apagado **bueno** (debería ser 0)
  y qué deja el `ring` en ese momento.
* **Subsistema:** arranque (11) y periféricos (9: `udif`/USB, imager, térmica).
* **Cómo:** con la cámara arrancada y la sonda puesta, provocar una suspensión normal (apagado por
  palanca) y volcar: (a) `ring`/`klog` completos, (b) la zona de hand-off `0x80021000`–`0x80021100`
  donde el kernel deja el factor y `sus_error`, (c) el `pc` de los cuatro núcleos durante la suspensión.
  Con eso se compara byte a byte con `runs/*/qemu.log` del emulador en el mismo paso.
  **Añadido el 05-12:** lo que más falta es el trío ``factor/motivo/código`` de ``upm``
  (``g_off_factor``, VA ``0x920141`` en la cámara) **después** de un paso de escalera y después de un
  apagado bueno: en el emulador sale ``0x1d/…/0x21`` y la cámara solo tiene documentados
  ``0x27/0x1c/0x20`` (WBI 3.21) y ``0x07/0x1b/0x1f`` (captura de suspensión). Son 3 bytes.
* **Riesgo:** bajo (lectura). La cámara se apaga sola en la prueba: no dejarla sin batería a medias ni
  cortar la sonda durante el apagado.
* **Desbloquea:** D-17 y la escalera completa (EMU-FID-ESCALERA); también el apagado limpio
  (`docs/emu/README.md` §5) y la comparación de `hand-off` que hoy solo se hace contra el volcado de
  `analysis/camera-dumps/20261128-411-wbi1`.

### C-17. El `devinfo` de NAND que usa la cámara de verdad (palabras 4, 5, 7, 8 y 12)

* **Qué falta:** el bloque `devinfo` que el firmware de la cámara lee al inicializar el NAND, tal cual,
  y las líneas de klog con que el driver lo imprime (geometría, bloques por die, umbral ECC, bloques
  malos iniciales). Hoy el parche `111-nand-devinfo-camara` afirma que sus valores (`0x1000, 0x56, …,
  0x186a0, …, 1`) salen de `analysis/camera-dumps/20261128-411-wbi1`, y el 112 los sustituye por los
  antiguos (`0x800, 0x2e, 5, 0xc350, 0, …, 4`) porque son los que sellan la WBI en la escalera BIS. No
  está verificado **qué palabra** decide el comportamiento en el modelo (`hw/arm/sony_a6000_nand.c`,
  `A6K_DEVINFO`): la 4 se usa como cota de bloques por die y las páginas del modelo son de 4096 B, así
  que un valor de cámara mal escalado cambia la aritmética sin cambiar el dispositivo físico.
* **Subsistema:** NAND (2) y arranque/actualizador (11).
* **Cómo:** en el actualizador (o en un arranque normal), con la sonda puesta, romper justo después de
  la inicialización del NAND (`mumin_devif_get_initial_bad_pblks` / `boss_lld_direct_get_ecc_thresh`,
  direcciones en `analysis/rea-independent`) y volcar la `struct` devinfo completa (13 `u32`) y la tabla
  de bloques malos. Si hay shell por telnet, basta `dmesg | grep -i -E "devinfo|nand|ecc"`.
* **Riesgo:** bajo (lectura; no escribe NAND). No cortar la alimentación durante el volcado.
* **Desbloquea:** decidir si `A6K_DEVINFO` debe ser el de la cámara o el antiguo. Mientras no haya dato,
  el defecto de las pruebas de escalera es `A6K_DEVINFO=antiguo` (superado el 07-12-2026: con el chip de
  la cámara en el modelo la escalera sella con su devinfo, `runs/esc184`)
  (`tests/emu/test_devinfo_escalera.py`) y **el efecto del valor real queda `NO_VERIFICADO`**; también
  desbloquea D-17 si la escalera solo sella con una de las dos juegos de valores.
* **Medido el 06-12-2026 (control pedido, `runs/ctrl-{viejo,cam,cam2}`, `runs/sonda-devinfo`):** con la
  misma instalación por USB (`--usb`, `cfw428-listo2`, 4.11 → 4.28), las palabras `antiguo` **instalan
  el 100 % y sellan** (1580 líneas de klog, 260 de ulog, 5 pasos del *loader*), y las de la cámara no:
  el invitado **nunca** pide el modo actualización (`Darwin: state 4` = 0), Darwin dice «No devices
  found» y la escalera muere (`ulog` 0). Reproducido dos veces, la segunda con la máquina vacía, así que
  no es el puerto USB ni la carga. Bisecado palabra a palabra (`scripts/emu/sonda_devinfo.py`, ~2 min por
  variante, sin instalar): **la 4 sola (`n_pblks/die` 0x800 → 0x1000) rompe**, **la 5 sola (`max_bad`
  0x2e → 0x56) rompe**, y la 7, la 8 y la 12 **no** cambian nada. La traza NAND de las dos corridas
  (`runs/traza-devinfo/*/nand.trace`) no lleva ni un error: el invitado lee los mismos bloques hasta
  `blk 0x14…0x16` y con las de la cámara **se para en la primera página en blanco** (result 13), mientras
  con las viejas sigue hasta `blk 0x3a`. Probado también `NBLK 4096 × PPB 32` en el modelo (mismo total,
  513 MiB): el *loader* ya no encuentra ni la etapa 2, así que el reparto del volcado es **2048 × 64** y
  el modelo no puede adoptar la geometría de esas palabras sin el dato de la cámara.
  **Falta entonces:** la geometría física del chip (bloques/die, páginas/bloque, tamaño de página,
  planos y dies) y el sitio exacto donde el bootloader escribe `0x3F00` (y con qué cifras). Con eso se
  decide si la verdad es 2048×64 con otro significado para las palabras 4/5, o 4096×Ø con otro reparto.

### C-18. El código de temperatura de caja que publica av-cam (y el canal del termistor)

* **Valor ya medido (06-12, tarde, sin cámara):** con el volcado de 1 GiB y las tablas de páginas del
  propio volcado (`va_pa.py`), `upm.data+0x346` = `01 00 8f 02` → `{validez 1, 00, código 0x028F}`, y
  con ese código `upm` deja `nivel = 2` (`.data+0x124`) y `kind = 1` (`.data+0x120`). En el emulador el
  código sale **0** y el nivel **5**, de ahí `OFF_BY_BOX_THERMAL` (D-17). Prueba:
  `tests/emu/test_va_pa.py::test_c18_la_temperatura_de_caja`.
* **Qué falta todavía:** de dónde saca ese código (`GetImagerTemperature` del imager o un canal del
  ADC) y cuál es el canal del termistor: los 12 resultados del ADC (`+0x14 + 4*ch`) y una captura de
  `setCautionOffFactor()` en el anillo, con la cámara a temperatura ambiente.
* **Subsistema:** térmica/periféricos (9) y arranque (11).
* **Cómo:** con la cámara arrancada y la sonda puesta, a ~20 °C y tras 5 min: (a) volcar `upm.ko` en
  ejecución y leer `.data+0x346` (4 B) y `.data+0x124/0x120` (nivel y `kind`); (b) volcar los 12
  resultados del ADC (`+0x14 + 4*ch`) para identificar el canal del termistor; (c) capturar
  `setCautionOffFactor()` en el anillo. Con eso se compara con `runs/termica-traza/trazas.txt`.
* **Riesgo:** bajo (lectura). No inducir calor ni frío extremos.
* **Desbloquea:** D-17 (el apagado en frío) y el arranque hasta la pantalla de disparo (D-12), o sea
  toda la aceptación del CFW; también fija el valor por defecto del termistor en el modelo.

## Prioridad 2 — desbloquea vídeo y foto (lo que hoy fabrica el anfitrión)

### C-03. Un clip real y su audio

* **Qué falta:** un MP4 de la propia cámara con su pista de audio (códec, canales, frecuencia,
  bitrate) y su `PRIVATE/M4ROOT/CLIP/CnnnnM01.XML`; y la cabecera de un XAVC S 1080p.
* **Subsistema:** vídeo (6).
* **Cómo:** grabar 10 s con el objetivo tapado y sin tapar, extraer el clip y el XML por USB/MTP.
* **Riesgo:** nulo (solo lectura de la tarjeta).
* **Desbloquea:** la prueba de contenedor de la aceptación y D-09.

### C-19. El tamaño que la cámara escribe en la entrada de directorio de una foto

* **Qué falta:** el tamaño declarado en la entrada de directorio (`mdir`) de un JPEG de la cámara
  junto con el tamaño real del fichero y la posición de su `EOI`. Se espera que los tres coincidan
  (declarado = real = `EOI`+2); hoy el emulador declara **819 200** B para un JPEG de **708 710**
  (D-27).
* **Subsistema:** SD/FAT y ruta de guardado del encoder (4 y 6).
* **Cómo:** una foto con la tarjeta de la cámara, sacarla por lector y `mdir`/`ls -l` del fichero;
  alternativamente `mdir -i sd.img@@4194304 ::/DCIM/...` sobre una imagen de la tarjeta.
* **Riesgo:** nulo (lectura).
* **Desbloquea:** cerrar D-27 en el sitio correcto: si la cámara también declara un tamaño redondeado,
  el modelo ya es fiel y lo que hay que arreglar es la herramienta; si declara 708 710, el invitado del
  emulador está escribiendo un tamaño que la cámara no escribe y hay que buscar el punto.

### C-04. Reparto DMM al empezar a grabar

* **Qué falta:** el reparto real de memoria del mapa DMM cuando el firmware entra en grabación
  (`0x92045` y compañía), para modelar el `Memory shortage` sin adivinar.
* **Subsistema:** vídeo (6) e ISP (5).
* **Cómo:** con el mapa DMM de fábrica, arrancar, empezar a grabar y volcar por SWD la zona del mapa
  (la misma que usa `scripts/film-pb-1-dmm`), antes y después de pulsar REC.
* **Riesgo:** bajo (lectura).
* **Desbloquea:** `FILM-PB-1-VIDEO-DMM` y la prueba de grabación.

### C-05. Traza del bloque de color del ISP y una carta de color

* **Qué falta:** la base en ejecución de `0x437a4450` (bloque de color) y una foto de carta de color
  (ColorChecker) con ajustes fijos, para cerrar el ΔE del ISP modelado (hoy 4,8 de media y 7,1 en
  saturados; el criterio es <5).
* **Subsistema:** sensor/ISP (5), Film, PP, grano, NR.
* **Cómo:** foto de carta con luz estable (objetivo 50 mm, f/8, ISO 100, WB fijo), RAW+JPEG, y la
  traza de la base por SWD/REA en la misma sesión.
* **Riesgo:** nulo (foto normal).
* **Desbloquea:** la validación de Film/PP/grano/NR en el emulador; es el techo de la fase 2 (D-08).

## Prioridad 3 — desbloquea el arranque fiel y la NAND

### C-06. Contador real de bloques malos de fábrica y capacidad útil

* **Qué falta:** el número de bloques malos de fábrica (hoy hay tres listas incoherentes: `{0..5}`,
  siete entradas con `0x10` y contador 6) y la capacidad útil (`nand.g_dev+0xc8`).
* **Subsistema:** NAND (2) y actualizador (11).
* **Cómo:** lectura por SWD de `nand.g_dev+0xc8` y de `0xC0000C00` (lista) con la cámara arrancada; y
  una NAND **cruda** con área extra (no solo las ventanas `nflasha`).
* **Riesgo:** bajo (lectura).
* **Desbloquea:** `NAND-IBB-MARCA-REAL`, `EMU-WBI-14-NAND` y D-02 en su parte de bloques malos.

### C-07. NANDC registro a registro

* **Qué falta:** los 50 registros de `init_reg_param` que `lld.ko` escribe (el modelo los reconstruye
  con una regla regular y la real es irregular), leídos en la cámara tras el arranque.
* **Subsistema:** NAND (2).
* **Cómo:** volcado de la ventana `nandreg` (`0x20000`, ya usada en
  `analysis/camera-dumps/regiones-20261020`) con la cámara arrancada, y comparación contra
  `init_reg_param`.
* **Riesgo:** bajo (lectura).
* **Desbloquea:** `NAND-NANDC-REGS` y la geometría que ve MuMin.

## Prioridad 4 — desbloquea periféricos

### C-08. Tarjeta formateada en cámara (sector 0 y clase)

* **Qué falta:** el sector 0 de una tarjeta formateada **en la cámara** (¿superfloppy?) y el campo de
  velocidad `+0x24` que el firmware lee, más un par `MP4 + AVF_INFO/AVIN0001.INP` de la propia cámara.
* **Subsistema:** SD (4).
* **Cómo:** formatear en la cámara una SDHC de 32 GB, sacar los primeros 512 B y el `+0x24` del
  `ObjMedia` (por telnet/REA), y grabar un clip para tener el par con `AVF_INFO`.
* **Riesgo:** bajo; **formatea la tarjeta** (usar una que no tenga fotos).
* **Desbloquea:** D-04 y la prueba de reproducción/recuento.

### C-09. Estados de error del objetivo

* **Qué falta:** la trama real cuando el objetivo falla (códigos `241 LENS FIRMERR`, `253 timeout`,
  `255 gave up`). Lo único que hay en los volcados es un error **transitorio** de recepción:
  `[MOUNT_ERROR]: [BL]CAM_INFO2_RCV_WAIT_TIMEOUT_ERR[Timer=6..8(ms)][ErrCnt=1]`, una vez por sesión, en cinco
  volcados (`20261107-swd-339-pantalla-negra/kernel-log-ram-0x83400000.txt:11`,
  `20261109-swd-360/klog.txt:7156`, `20261110-swd-369/klog.txt:41`,
  `20261117-traza-T2T6/objetivo/log.txt:239`); **no** hay ninguna línea `[BL]LensErr %02X%02X` (la que daría
  el byte de estado) ni un `OFF_BY_LENS_ERR`/`OFF_BY_MECH_ERR` en ningún volcado. Y en el emulador, medido el
  08-12: sin `-M lens=ekit` no hay ni una trama (el objetivo es `none` por omisión) y con
  `lens=ekit,lens-silent=on` el cuerpo manda 4 tramas del bloque `0x01` en 45 s, ninguna contestada, y el
  invitado no escribe ni una línea `[BL]` ni saca el factor (`runs/d07-lens-ekit`).
* **Subsistema:** periféricos (9), lente.
* **Cómo:** con la cámara encendida, desconectar el objetivo (o usar uno con contactos sucios) y
  capturar la trama `F0` con `A6K_LENS_LOG` equivalente en cámara: registro del bus por SWD o por el
  driver.
* **Riesgo:** bajo (no hay escritura). No forzar el montaje.
* **Desbloquea:** D-07 (`OFF_BY_LENS_ERR`/`OFF_BY_MECH_ERR`).
* **Precisado el 08-12-2026 (lo que ya se sabe del lado del modelo):** el cuerpo pide el **bloque 7**
  con `f00a0002000700130055` a t≈9,2 s y el byte que consume es el **5 del bloque** (`lensInfo[38]`);
  con `lens-firmware-error=0x5a` el modelo lo devuelve tal cual. Lo que falta no es la trama de
  petición, es **la respuesta de un objetivo que falla y lo que el cuerpo escribe después**: la línea
  `[BL]` del anillo boottime (o del `ulog`) y el valor de `lensInfo[38]` que traía. Sin eso no se puede
  afirmar ni negar que salga `OFF_BY_LENS_ERR`/`OFF_BY_MECH_ERR` (§17.23).

### C-10. Muescas del dial de modos

* **Qué falta:** el número de cada posición del dial de modos (`w2`) y el formato del giro, que el
  arnés entrega pero el firmware no traduce a cambio de modo.
* **Subsistema:** entradas (8).
* **Cómo:** girar el dial por todas las posiciones con la cámara en marcha y registrar el evento de
  `InfraInput` de cada muesca (`[INPUTSERVICE] … insert key_code=`), más la posición que muestra el
  OSD.
* **Riesgo:** nulo.
* **Desbloquea:** la navegación por dial en la aceptación.

## Prioridad 5 — menor valor para el CFW

### C-11. Visor/EVF y color del panel

* **Qué falta:** resolución y color reales del LCD y del visor, y qué eventos genera el sensor de ojo.
* **Subsistema:** pantalla/EVF (7).
* **Cómo:** foto del panel con la cámara encendida en una pantalla de color plano + registro de los
  eventos `KEY_TACT_FINDER`/`SLIKEY_EVF_OPEN`.
* **Riesgo:** nulo.
* **Desbloquea:** la parte de EVF del arnés (hoy ausente).

### C-12. Protocolo `osal_uipc` entre procesos

* **Qué falta:** el protocolo de `BufferManager`/`OpenUnit`/`CloseUnit` de `osal_uipc`, que el modelo
  sustituye por un stub (`0x80000010` + `mmap`).
* **Subsistema:** Android/userland (10).
* **Cómo:** traza de las llamadas de `libosal_uipc.so` en la cámara con la app de Android arrancada
  (SWD o instrumentación del `.so` fuera de la cámara); no hace falta escribir nada.
* **Riesgo:** medio (tocar la instrumentación puede colgar Android); hacerlo en una sesión dedicada.
* **Desbloquea:** el arranque de apps Android en el emulador.

### C-13. Lecturas de CPU/SoC

* **Qué falta:** `0xF2A01000` (¿lo decodifica el SoC?), el mapa de registros del MPCore y el AUX del
  PL310 tras reset.
* **Subsistema:** CPU/SoC (1).
* **Cómo:** lectura por SWD de esas tres ventanas tras un arranque normal.
* **Riesgo:** bajo (lectura).
* **Desbloquea:** D-06 (MMIO sin decodificar).

## Lo que **no** hace falta pedir

Estos datos ya están en el repo y no hay que volver a medirlos:

* El `devinfo` NAND de 13 palabras: `analysis/camera-dumps/20261128-411-wbi1` (PA `0x4cff9f40`).
* La WBI 4.11 sellada, la NAND 3.21 y 3.37, la NVRAM BK4 y las regiones MMIO:
  `analysis/camera-dumps/{20261128-411-wbi1,nand-20261020,nand-20261105-total,nvram-referencia-20261020-214913,regiones-20261020}`.
* Los anillos de arranque (encendido, caliente, batería, vídeo): `analysis/camera-dumps/20261128-411-bis`
  y `20261130-420-instalacion`.
* El mapa de teclas físico y la tabla de traducción: `docs/gui/g22-t7-mapa-teclas.md`.
* Los formatos de partición y la geometría de `/setting`: `reports/emu-wbi-100/tema-14-nand.md`.

### C-21. Un volcado crudo del chip de NAND (con las páginas de repuesto)

* **Qué falta:** leer la NAND **física**, no el dispositivo lógico: los primeros MiB bastan, con la
  página entera (datos + repuesto). En la cámara no hay herramienta para eso (`/dev/mem` solo deja la
  System RAM, y `nandc` a `0x10000000` no se puede leer: da error de bus y en octubre una tanda que lo
  incluía reinició la cámara), así que pide un lector de chip o una sesión con el programador de
  fábrica. Alternativa de bajo riesgo: el log del arranque del **cargador** si imprime la geometría
  que sondea (ONFI: tamaño de página, planos, bloques por die, id del fabricante).
* **Por qué:** los registros del controlador dicen 2048 B de página, 64 B de repuesto y dos planos
  (`reg 0x170/0x180/0x140/0x270`, ficha C-07). Con eso ya está hecho el parche experimental `184`
  (geometría de la cámara, `init_param` medido, reparto del grupo de 128 páginas en dos planos sacado
  de `nand.ko`): `a6k-provision: OK`, tabla `nflasha0: p1 … p23` y el frío **se para** tras
  `WBI partition[5]`, con la CPU en el reposo del kernel, `info irq`/`info pic` vacíos y las últimas
  órdenes NAND sin un solo fallo (`grp rd plane 0 page 0 n 128 nb 2 b0 0x3b6 b1 0x3b7`) — o sea que
  **no falta ninguna interrupción ni finalización del modelo**: lo que no cuadra es el **contenido**
  de esas 128 páginas comparado con lo que el invitado escribió al provisionar. Ver
  `docs/reports/emu-fidelidad.md` §17.8 y §17.8bis.
* **Qué desbloquea:** D-30 y D-32 — la escalera BIS sellando con el `devinfo` de la cámara, que es
  el único camino que queda abierto para eso. **Resuelto sin cámara el 07-12-2026**: la parada era el reparto de
  una tirada que arranca en el plano 1 (EMU-FID-NAND184-LDEC, `docs/reports/emu-fidelidad.md` §17.10) y con el
  arreglo la escalera sella con el devinfo de la cámara (`runs/esc184`); esta ficha queda solo como respaldo
  para una geometría medida del chip. Ver `docs/emu/NAND_PROTOCOL.md` §1 y §4.
* **Riesgo:** bajo si es un lector externo sobre el chip desmontado; alto si se hace con la cámara en
  marcha. No se pide: queda anotado.

### C-22. Encender en frío con la hora puesta (batería fuera unos segundos) — **RESPONDIDA POR EL USUARIO (07-12-2026)**

* **Respuesta (dato del usuario, 07-12-2026):** en la cámara real, con la **pila interna buena**, sacar la
  batería **conserva la hora** y la cámara arranca normal, sin aviso de fecha. Al cambiar el CFW sí se
  pierde la hora (y entonces vuelve el aviso). Es decir: el reloj del sub-micro va con pila propia y la
  batería no lo borra; lo que lo borra es el flasheo.
* **Qué se midió en el modelo con eso:** el caso ya es fiel. Con `-M rtc-persist` (el reloj conservado) y
  el parche `188`, el frío deja la **pantalla de disparo** a los 45 s, sin aviso, con `ulog` 354 y una foto
  de 6000×4000 en 3,1 s con la fecha puesta (`runs/d33-frio`). Lo que parecía «pide apagarse y deja la
  pantalla negra» es el **autoapagado de la propia cámara** por inactividad (`OFF_BY_APO1`, `factor 8`) a
  los ~1 minuto sin teclas, y por eso una captura a 140 s sale negra (`runs/d33g1`, `runs/d33f1`). La
  instalación de un CFW sigue arrancando con `rtc-lost=on`, así que un CFW nuevo vuelve a pedir la fecha,
  como la cámara.
* **Qué desbloquea:** cierra D-33 en frío y en caliente.

### C-23. La temperatura del IMX210 tal como la lee `av-cam` 3.21 — **IDENTIFICADA EN EL MODELO (07-12-2026)**

* **Lo que ya está medido (no hace falta la cámara):** la implementación de `GetImagerTemperature` es
  `0x435434A8` (Thumb; slot `0x6C` de la vtable `0x43FCC090`; fichero `0x24A8` de `av-cam.bin`, base
  `0x43541000`) y lee el **ADC de la unidad 1, canal 11**, o sea el `u16` de **PA `0xF2407040`**
  (`0xF2406014 + 4*11`, `hw/misc/cxd90014_adc.c`), en cuentas de 10 bits. Con eso invierte la NTC de su
  literal pool: `v = x*3.1/1023`, `R = 4700*v/(3.1-v)`, `T = 298.15/(1 + ln(R/10000)*298.15/3380) - 273.15`.
  A fondo de escala (`x = 1023`) el divisor `3.1 - x*3.1/1023` se anula y la función devuelve el código
  **5** con `*out = 0` — de ahí el `Error : GetImagerTemperature` de una vez por segundo. Verificado con
  gdb sobre la máquina en marcha (`runs/temp-gdb3/gdb.txt`: `x = 1023`, `a = 1`, `b = 11`,
  `0xF2407040 = 0x03FF`).
* **RESUELTA EL 08-12-2026 SIN LA CÁMARA: el número estaba en los volcados.** El barrido de los 12 canales
  de la unidad 1 (`0x4398E470`) deja su array de `u16` en VA `0x43F84B98` = PA `0x83F84B98`, dentro de los
  volcados de 1 GiB: **canal 11 = 656** en `20261206-serie-color/datos/ram_0x80000000.bin` (pantalla de
  disparo) y **663** en `ram-servicio-20261020/ram_0x80000000.bin` (modo servicio). La NTC de `0x435434A8`
  los lleva a **29.6536 °C** y **28.8454 °C**, y la cámara tiene escritas **2965** y **2885** centésimas en su
  global VA `0x4401D34A` = PA `0x8401D34A` (`strh r3,[r2]` de `0x437B87BE`), o sea los dos pares cuadran a
  <0.01 °C. El parche `201-adc-imager-medido.patch` pone `A6K_ADC_IMAGER_MEDIDO = 656` (el del volcado de la
  pantalla de disparo) y `tests/emu/test_temperatura_imager.py` lo vuelve a leer del volcado.
* **Si algún día se quiere confirmar en hardware (opcional, ya no bloquea nada):** con la pantalla de
  disparo y a temperatura ambiente, leer **`u16` en PA `0xF2407040`** (registro de resultado del ADC, unidad 1
  canal 11) y anotar también la temperatura ambiente; el valor tiene que ser 656 ± 2 a ~29.7 °C. La vía sin
  tocar el SoC que ya funcionó son los dos volcados de RAM del párrafo anterior.
* **Por qué:** la cadena térmica del invitado depende de esta lectura y hasta el 08-12 el modelo usaba el
  código de **otro** termistor (la caja).
* **Riesgo:** bajo, es una lectura.
* **Qué desbloquea:** nada pendiente: la ficha **`EMU-FID-TEMP-IMAGER-VALOR`** está cerrada con los volcados
  y D-34 con ella.

### C-24. ¿La cámara escribe su NAND en cada arranque? (lo que sostiene D-21)

* **Qué falta:** confirmar en la cámara que un encendido **escribe** la NAND, que es la premisa de
  D-21 (por eso el maestro del arnés es de solo lectura y se copia). En el modelo está medido: la misma
  NAND recién provisionada da 364 líneas de `klog` en el primer arranque y 107 en el segundo
  (`runs/acept-cfw4` frente a `runs/acept-cfw3`), con la WBI y las marcas de arranque escritas.
* **Cómo, en la cámara (lectura, con el telnet que ya se usa):** con la cámara apagada y la batería
  puesta, `md5sum` de las particiones que el invitado escribe, antes y después de **un** encendido:
  ```sh
  # antes de encender (o tras apagar limpio) y otra vez tras un encendido completo a la pantalla de disparo
  for p in 1 2 5; do dd if=/dev/nflasha$p bs=64k 2>/dev/null | md5sum; done
  dd if=/dev/nflasha bs=512 count=262144 2>/dev/null | md5sum     # primeras 128 MiB, incluida la WBI
  ```
* **Formato:** los tres `md5sum` por partición y el del primer tramo del dispositivo, antes y después.
  Lo que decide es si **cambian**; cuánto (en bytes) se puede acotar con `cmp -l` de los volcados.
* **Riesgo:** nulo, es lectura (`dd if=`), y no se toca `/setting` ni la WBI.
* **Qué desbloquea:** si la cámara **no** escribiera en cada arranque, D-21 sería una divergencia del
  modelo (y el maestro podría arrancarse sin consecuencias); si escribe, queda confirmado que el «no
  arranca igual la segunda vez» es fiel y que la única salida es copiar la maestra.

### C-25. La palanca: cuánto tarda la cámara en apagarse y con qué `OffFactor` (D-24)

* **Qué falta:** el tiempo, desde que se lleva la palanca a OFF hasta que la pantalla se apaga, en el
  estado **justo después de aceptar el aviso de PlayMemories**; y el factor que el userland registra.
  En el modelo son **3,5 s** con `stay off (poff=auto, off data latched, next 0x21, sus_error 0)` →
  `sub-micro power off (factor 7, warm, wake 81 81 81)`, igual con 300 ms que con 600 ms de pulsación
  (`runs/d24b`).
* **Cómo, en la cámara:** cronómetro (o el reloj del log) desde la palanca hasta que la pantalla queda
  negra, tras aceptar el aviso de PlayMemories; y el anillo del *userland* de `0x83430000` volcado en
  ese momento (la receta de C-14: 4 MiB desde PA `0x83400000`, y el anillo empieza en `0x83430000`).
  En ese anillo la línea a buscar es `[M_ROOT] setCautionOffFactor() OffFactor : OFF_BY_KEY`
  (en el modelo: `runs/d33g1`, `runs/d33-final`).
* **Formato:** un `u32` de segundos (o décimas) y las líneas `OffFactor`/`power-off line p0.10` del
  anillo; si se puede, el valor de `factor` con el que el sub-micro apaga.
* **Riesgo:** nulo (cronómetro y un volcado de RAM ya permitido).
* **Qué desbloquea:** poner el número de `Sesion.apaga` (`PALANCA_MS`) y el tiempo de apagado del arnés
  contra el de la cámara, en vez de contra lo que el modelo tarda.

### C-26. Después de una actualización por USB, ¿necesita la cámara un segundo encendido? (D-35)

* **Qué falta:** un dato de usuario sobre el encendido que sigue a una instalación por USB: si la
  cámara **alguna vez** se quedó en la pantalla del cargador (o en negro) y hubo que apagarla y
  encenderla otra vez. En el modelo pasó **1 de 4** encendidos en frío tras instalar el 07-12
  (`runs/esc-sin113`: se quedó en `stage 1 (loader)`, sin una línea más en 5 min y con `klog`/`ulog` a
  cero) y **no ha vuelto a pasar en 12** el 08-12 (4 desde el PC y 8 por el cable; D-35 cerrada con
  0 atascos), así que lo que falta es el numerador de la cámara para saber si es una rareza compartida.
* **Cómo, en la cámara:** anotar, en cada actualización por USB que se haga, (1) si la cámara llegó
  sola a la pantalla de disparo, (2) si se quedó en la pantalla del actualizador/cargador o en negro,
  (3) qué LED hacía y (4) si un apagado/encendido la recuperó. Con el telnet ya abierto, el mismo dato
  queda en el anillo del cargador (PA `0x834E0000`, la receta de `completa.Sesion.klog`).
* **Formato:** un recuento «N actualizaciones, M encendidos que no llegaron», y por cada uno la marca
  del cargador donde se quedó (`stage 1 (loader)`, `stage 2 — kernel … from NAND`, `LD3: Load Image`)
  leída del anillo o del LED.
* **Riesgo:** nulo: no se flashea nada para esto, solo se anota lo que pase en la próxima
  actualización que se haga por USB.
* **Qué desbloquea:** saber si aquel 1 de 4 es una rareza compartida con la cámara o algo que el modelo
  ya no hace (0 de 12); el arnés guarda `atasco.json` con las cuatro CPU y la cola del cargador si vuelve,
  así que lo que falta para comparar es el recuento de la cámara.

### C-27. El bloque de 0x100 B de `0xF3015700` que el invitado copia en el arranque (D-06)

* **Qué falta:** el contenido de **`0xF3015700..0xF30157FF`** (256 B) tal como está en la cámara **con
  la pantalla de disparo puesta**. Es el bloque que `av-cam` se trae de una vez con `ldm.w`/`stm.w` de
  16 B (`0x439C5350/58`, **549 lecturas × 64** en la corrida de §17.21) y en el emulador son **ceros**:
  ningún dispositivo de la máquina lo reclama, así que QEMU devuelve 0.
* **Por qué importa:** es la única de las direcciones sin modelar que el invitado copia **entera** a su
  memoria (las demás son *getters* de un bit o de un campo). Con los 357 registros a 0 el invitado
  arranca y dispara, pero con **todos a `0xFFFFFFFF`** (prueba de sensibilidad `A6K_REGFILE_VENENO=1`)
  arranca igual y **no dispara** (`runs/d06-veneno2` frente a `runs/d04-197`): el valor de alguno de
  esos registros sí cambia la conducta, y este bloque es el candidato.
* **Cómo, en la cámara:** con Telnet/REA ya abierto y la cámara en la pantalla de disparo, leer 256 B
  desde la PA `0xF3015700` (o desde la VA que la mapea, si el mapa de la 4.20 la desplaza) y guardarlas
  en un fichero; repetir con el objetivo tapado y en el menú, para ver si cambia. Si el acceso directo
  no está permitido, sirve el volcado del *userland* que ya se toma para otras fichas **mientras la
  copia esté hecha** (la copia ocurre en el arranque; lo que vale es el contenido en esa ventana).
* **Formato:** 256 B en hexadecimal, 16 por línea, con la PA de origen y la marca de tiempo; y una
  segunda copia con el menú abierto. Nada más.
* **Riesgo:** nulo (sólo lectura).
* **Qué desbloquea:** decidir si ese bloque se modela con los bytes de la cámara (y con qué
  comportamiento) o si se queda documentado como «se lee 0 y no cambia nada»; hoy es lo único que
  impide cerrar D-06 y D-10 con dato medido en vez de con la sensibilidad del veneno.

## Prioridad 1 añadida el 08-12-2026 — el techo del sensor/ISP y del vídeo (D-08 y D-09)

Las dos son lo único que separa al emulador de poder probar un ajuste de imagen. La ruta ya está medida en
`av-cam` (`docs/reports/emu-fidelidad.md` §17.26); lo que falta **solo lo puede dar la cámara**.

### C-28. Qué enciende el byte `[obj+0x62B]` y qué curvas deja cada Picture Profile (afinada 08-12-2026)

**Lo que ya no hace falta** (§17.31): el disparador del cargador `0x43817494` está resuelto en bytes —lo llama
`FUN_43819A3C`, caso `estado == 2` del despachador `FUN_43794E0C`, y a ése sólo lo llama `FUN_43A46EFA` (caso 0
de `[obj+0x66c]`) **si `[obj+0x62B] != 0`**—, y también está medido que escribir la propiedad `0x107031C` **no**
dispara nada. Lo que falta es **qué pone ese byte a 1 y qué curvas escribe cada PP**.

* **Qué falta, exactamente**, con la cámara arrancada en la pantalla de disparo y cambiando el Picture Profile
  **en el menú** (`Off → PP1 → PP10 → Off`, y una segunda pasada de `PP1` al final para ver si es estable):
  1. **`0x200` B** desde la propiedad **`0x1070300`** (cubre el selector `0x107031C` y las 54 propiedades de 1 B
     que lee el cargador, en el orden `+0`, `id−0x1e`, `id−0x32`, `id+0x46`…) **y `0x100` B** desde
     **`0x1070400`**.  La pregunta concreta: **cuál de esos bytes cambia al cambiar de PP** y si alguno es el
     que el firmware copia a `[settings+0x2a3]` / `[r5+0x2c]+0xb0`.
  2. **`0x60` palabras (0x180 B) desde `0xF3215300`** (curva de tono, 96×u32), **`0x20`** desde
     **`0xF3215500`** (matriz 3×3 Q10 y flags) y **`0x10`** desde **`0xF32156A0`** (saturación), en cada paso.
  3. *Opcional si hay SWD y consola:* el **byte `[obj+0x62B]`** y **`[settings+0x2a3]`** leídos en vivo (sólo
     lectura) mientras se cambia de PP; confirma que el camino se abre por ahí y no por otro.
* **Por qué:** el camino está en bytes, pero el emulador no puede saber si el invitado *quiere* aplicar el PP
  porque ese byte llega a 0 en la copia del bloque de ajustes; y sin las curvas de cada PP no se puede decidir
  si lo que escribe `0x43B6747C` (tono), `0x43B675E0` (matriz) o `0x43B69312` (saturación) debe cambiar el
  fotograma.
* **Cómo:** `REA`/telnet con la cámara en la pantalla de disparo y `bk.elf`/`devmem` para las propiedades y el
  bloque `0xF32xxxxx` (el mapa `docs/A6000_ISP_REGISTER_MAP.md` del árbol de QEMU dice que leer ese bloque es
  seguro: 11 264 palabras leídas en la cámara sin cuelgue). **Formato:** una línea por paso `PPx` con
  `id=valor`, la tabla de 96 palabras en hexadecimal de 8 dígitos, 4 por línea, y la marca de tiempo.
* **Riesgo:** nulo (sólo lectura del ISP; para el Backup, leer, nunca escribir).
* **Desbloquea:** D-08 y el paso `funcion_pp` de la aceptación (hoy `BLOQUEADO` con causa).

### C-29. El motor RC (`0xF3880000`) en Movie, antes y después de REC (afinada 08-12-2026)

**Lo que ya no hace falta:** saber si «el codificador» está modelado. El primer fallo del emulador está **antes**
y no es del motor: `rcct_DistCorrectionV` (`0x4394171C`) → `ResizeVSeqCt` (`0x43944AF0`) → `0x43B4FC02` devuelve
NULL (error 7) porque `[slot+0x164] != 0`, y quien cierra la ranura es el ISR en **`0x43B50C38`**, que llama al
método de sondeo `vtable[2]` de `slot[0x150]` y **sólo acepta el valor 1** (§17.31). Modelar los registros de
estado del motor (`201-rc-estado-motor.patch`) **no cambia el síntoma**: 83-84 frente a 100 errores en 30 s.

* **Qué falta, exactamente**, con la cámara en **modo Movie**, objetivo tapado y sin tapar, y **grabando 10 s**:
  1. **64 palabras desde `0xF3880000`** (y `0x10` desde `0xF3882000` y `0xF3886000`) muestreadas **cada 100 ms
     durante 3 s antes de pulsar REC y durante los 10 s de REC**.  Interesan: `0xF388001C` bits `[17:16]`
     (el driver compara con **3 = terminado**, `0x43B5036A`), **bit 24 de `0xF3882008`** y **bit 24 de
     `0xF3886008`** (`0x43B50374`; en el emulador el invitado escribe `0x01000000` ahí y sondea hasta que se
     borre: 70 escrituras y 500 lecturas en 8 s) y **bit 19 de `0xF3882004`**.
  2. La **cola del `ulog`** en esos mismos 13 s: si la cámara **también** escribe `RC_ERR:0x07` /
     `rcct_DistCorrectionV` / `RCV overflow` en Movie, el fallo es real y el modelo no debe callarlo; si no
     aparece nunca, el que falta es el método de sondeo.
  3. El bloque **`0xF3015300`** (0x180 B, tabla de tono de vídeo) y **`0xF3015600`** (0x30 palabras) antes y
     después de REC, y el clip de C-03 con su XML.
* **Por qué:** el bucle «escribe el bit 24 y espera a que se borre» no lo puede resolver el modelo sin saber si
  en la cámara lo borra **el hardware** (auto-clear) o **el driver** con otra escritura, y qué valor toma
  `[17:16]` del registro de estado al completar una secuencia de resize.
* **Cómo:** como C-14 (SWD con la cámara encendida, o `devmem` si hay consola), en modo disparo y en modo Movie,
  antes y después de REC. **Formato:** una línea por muestra `t_us; registro; valor` en hexadecimal de 8 dígitos.
* **Riesgo:** bajo (lectura). No dejar la sonda conectada al apagar.
* **Desbloquea:** D-09 y la prueba de grabación; junto con **C-03** (el clip y su audio) es todo lo que falta
  para decir si el vídeo se puede probar en el emulador o hay que seguir fabricándolo en el anfitrión.

### C-30. Los oops de la cámara con su `Code:` y el tiempo del relleno de parámetros del imager

> **PETICIÓN FIRME (08-12-2026, tarde):** las cuatro medidas que la dejaban en provisional están hechas y con
> evidencia, y **el cero no es del sellado emulado**: está en la imagen cálida de **la propia cámara**, que es byte a
> byte la que el actualizador 3.21 trae en su `nflasha5` (repo principal,
> `analysis/camera-dumps/nand-20261020/dev_nflasha5.bin`,
> `sha256 fe080cda…`: bloque `0x3c515` a cero, página entera a cero y 80 páginas de 4 KiB no cero contra 82 del
> emulador, con 51 508 B de diferencia y **0 en el bloque**).  Los 16 arranques con la copia y el destino en sha256, el determinismo
> de la carga y el escritor del bloque están en §17.28 de `docs/reports/emu-fidelidad.md` y en
> `docs/emu/informe-liro-wbi-20261208.md`.  **Y 08-12 (noche) queda descartado el otro candidato del lado del
> emulador: el reparto de hilos de TCG.**  Con `-accel tcg,thread=single` (los cuatro vCPU de uno en uno) los
> 16 arranques del perfil dan **las mismas 7 trampas `0x43a3aa5a` que con `thread=multi`**, y el orden de las dos
> tareas se invierte igual sin paralelismo; `single` además cuesta caro (foto 6,8-10,1 s contra 3,2-4,4 s, 5 de
> 16 arranques sin pantalla en 60 s).  §17.29.  O sea: lo que queda de la carrera es **el firmware**, y la cámara
> es la única que puede decir si lo pierde ella también.
> **T-G (cierre global, 08-12-2026):** la cifra no se ha movido — **8 de 16 arranques con reinicio del
> vigilante y 6 de 16 con la trampa `0x43a3aa5a`** con `hilos=2` (`runs/cierre-20261208/perfil.json`), más
> **2 de 16 que pierden el disparo sin caerse** (`b10` y `b13`: pantalla puesta, ningún JPEG, ni oops ni
> reinicio, D-38) y **una de tres corridas de tiempos que no llega a la pantalla** en 120 s. §17.38.

* **Qué hace falta, y es distinto de lo que se pensaba:** ya **no** hace falta la copia cálida (el cero viene de
  Sony).  Hacen falta dos cosas:
  1. **Dos o más volcados de oops de la cámara con su línea `Code:`**, del anillo `klog` de un arranque normal
     (`0x20000 B` en PA `0x834E0000`, la misma que lee el emulador).  La pregunta concreta: ¿alguno de sus oops es
     **esta trampa** — `PC is at 0x43a3aa5a`, `LR is at 0x43a3aa69`, `r0=0 r1=0 r2=0xb0 r4=43f7f5ee` y
     `Code: f0a0 2000 bd08 2300 (701b) b508` — o son siempre las suyas (`free_block+0x4c`, `memcpy+0xcc`)?  Si sale
     la trampa, el emulador está siendo **fiel a un fallo del firmware** y la ficha se cierra como
     NO_DIVERGENCIA; si no sale nunca, la cámara gana una carrera que el emulador pierde y hay que buscar qué
     tiempo suyo falta.
  2. **Cuánto tarda el imager en rellenar el bloque de parámetros** (`0x43f7f5ee`, `FUN_438fb0cc`) después de una
     reanudación cálida, y cuánto tarda la primera conversión que lo lee (`FUN_43b28d88`).  En el emulador las dos
     llegan ~430-530 ms después del `cp_backup` y a **9-195 ms** una de otra, y ese orden decide el oops (medido
     con ticks y PC: **5 de 5 y 6 de 6** de los arranques con la conversión por delante toman la trampa, §17.29(b)).
     Con los dos tiempos de la cámara se sabe cuál de los dos órdenes es el suyo.  Sirve cualquier traza: los
     mensajes del `klog` alrededor de `liro resume (WBI)` con sus marcas de tiempo.  **El dato que afina la
     petición:** el oops del emulador cae **0,32 s después de `liro resume complete`** (`cp_backup` 4,599749,
     `entry_resume` 4,604151, `complete` 4,710967, `Restarting tasks` 4,719, oops 5,030813;
     `runs/liro-wbi-16-20261208-1140/b1/klog.txt`), o sea **fuera** de la ventana de la reanudación (la cámara la
     hace en **30,469 ms** (medido: `2.991383` → `3.021852`): `analysis/camera-dumps/senser-shell-20261020-180946/shell.txt:27553-27555`, `cp_backup`
     2,991383 → `complete` 3,021852).  Lo que hay que cronometrar es la **primera iteración de los dos bucles de
     15 Hz** después de `Restarting tasks ... done.`, no el `memcpy`.
* **Subsistema:** LIRO / `av-cam` y el vigilante del SoC (D-37, EMU-FID-LIRO-OOPS).
* **Por qué:** en el emulador, `liro-kliro_99` toma un oops de **división 0/0** (`PC 0x43a3aa5a`, `strb r3,[r3]`,
  `r0=0 r1=0`) porque lee el bloque de parámetros **antes** de que la tarea del imager lo rellene: el `memcpy` del
  `cp_backup` lo deja a cero (lo que trae la copia cálida, que es la de fábrica) y el relleno llega ~430 ms
  después.  Cada oops deja al invitado en el camino de error de Sony con las interrupciones cortadas y **el
  vigilante reinicia a los 500,5 ms** (§17.27: ese camino no tiene final).  **El reparto de hilos de TCG está
  descartado con número** (7 trampas de 16 con `thread=single` y 7 con `thread=multi`; §17.29), así que la
  única pregunta que queda es la de la cámara.  El modelo **no escribe** en ese
  bloque: sus únicos escritores son el `.bss` de la etapa 1, el `memcpy` del núcleo y el relleno de av-cam, todos
  del invitado.  El binario de la cámara sí está en el repo principal
  (`analysis/camera-dumps/{nand-20261020,nand-20261105}/dev_nflasha5.bin`, 60 MB cada uno, y las `wbi1`
  versionadas solo traen `SHA256SUMS` y los `pull.log`): decodificado con `fwtool` tiene el bloque **a cero**, así
  que la copia cálida ya no es lo que hay que pedir.  Lo que sigue abierto del lado del emulador es que el
  `nflasha5` que sella el invitado (`WBI1`+**999** secciones) no es el de fábrica (`WBI1`+1 164): compararlos
  sección por sección no se ha hecho.
* **Cómo:** en un arranque normal, volcar el anillo `klog` (`0x20000@0x834E0000`) tras cualquier oops, **antes**
  de apagarla; y una traza con marcas de tiempo de los mensajes entre `liro resume (WBI)` y 1 s después (el
  `klog` sirve).  **Formato:** hexadecimal crudo para el anillo, con la dirección del volcado y el firmware
  (3.21 o 4.27); las trazas, en texto con sus marcas.
* **Riesgo:** bajo (lectura).  No hace falta apagar en cálido ni sacar la batería.
* **Desbloquea:** EMU-FID-LIRO-OOPS y, con él, el criterio de **0 reinicios por vigilante en 16 arranques** de
  `completa.arranques_perfil(16, …, hilos=2)` (D-37).  El vigilante ya está medido y **no se toca**; el modelo
  de LIRO tampoco, porque el bloque es RAM del invitado.

### C-31. El cronómetro del LCD después de una foto y la ventana del segundo disparo (D-29)

* **Qué falta:** (1) el **tiempo que la foto está en el LCD** y el que tarda en volver la vista en vivo desde que
  se pulsa el disparador; (2) cuánto tarda en admitir **otra toma**; (3) el valor de dos ajustes del menú, que es
  el número contra el que se compara el emulador: **Ajustes de disparo → Revisión automática** (2 s / 5 s / 10 s /
  Off) y **Ajustes → Ahorro de energía → Inicio ahorro energía** (10 s / 20 s / 1 min / 2 min / 5 min / 30 min /
  Off).
* **Subsistema:** captura y pantalla (D-29, `EMU-FID-SEGUNDO-DISPARO`).
* **Cómo:** con la cámara en la pantalla de disparo (M, 1/250, ISO 100, JPEG, trípode o apoyada), grabar el LCD
  con un móvil a ≥ 30 fps **sin tocar la cámara**: 2 s de vista en vivo, **un disparo**, 10 s sin tocar nada,
  **segundo disparo**, 5 s más y parar.  Con el vídeo se mide: la foto en pantalla (fotogramas), la vuelta de la
  vista en vivo, y el hueco entre las dos tomas.  Si no se puede grabar, basta con los **dos valores del menú** y
  el tiempo a ojo entre las dos tomas.
* **Formato:** el vídeo tal cual (mp4/mov, sin recodificar ni audio) con su nombre de fichero, más una línea con
  los dos ajustes leídos en el menú y el firmware.  Nada de volcados.
* **Riesgo:** **nulo**: es una grabación del LCD y dos fotos normales; no se toca RAM, NVRAM ni firmware.
* **Por qué se pide si la ficha está cerrada:** el cierre de D-29 compara el emulador con la cámara por el ajuste
  de **2 s** de Revisión automática (`reports/elf-atlas.json:32411`), el APO1 medido de **59,7 s**
  (`knowledge/PROGRESS.md:1515`) y el EXIF de dos tomas en el mismo segundo
  (`analysis/camera-dumps/20261206-sd-usb/DCIM/DSC04305.JPG` y `DSC04306.JPG`); el cronómetro del **panel** no
  está medido en la cámara.  Con el vídeo, `runs/d29-*` se contrasta fotograma a fotograma en vez de por ajuste.
* **Desbloquea:** cerrar el último hueco de la ficha (D-29 en `docs/emu/DIVERGENCIAS.md` y §17.30 de
  `docs/reports/emu-fidelidad.md`) y el criterio de `tests/emu/test_segundo_disparo.py` con el número del LCD
  (hoy: segundo disparo ≤ 10 s, que es una cota, no la medida de la cámara).

### C-32. Los valores reales de los registros que el invitado lee como 0 sin modelar (D-06, T-C)

* **Qué falta:** el contenido **real** de los bloques de periféricos que el invitado lee y el modelo
  sirve como **0** porque ningún dispositivo los reclama. No es una dirección suelta: son **733**
  direcciones (la lista, por bloques y con su lector, en `analysis/emu-mmio-d06/clase-c.json` y
  `analysis/emu-mmio-d06/inventario.json`), y las que de verdad pesan son cuatro:
  `0xF3021000..0xF3021354` (214 registros, 214 *getters* de campo de `av-cam` en `0x43A3A0xx`,
  ~293 lecturas de cada uno por arranque), `0xF3015700..0xF30157FF` y `0xF3115700..0xF31157FF`
  (0x100 B cada uno, copiados en bloque con `ldm.w`/`stm.w` desde `0x439C5350/58`; el primero es
  **C-27**), `0xF2804000..0xF2805FFF` (88 registros) y los 344 sueltos de `0xF30A/0xF30B/0xF3014/0xF3015/0xF3114/0xF3115/0xF3C0x/
  0xFC0x` que están en la lista.
* **Por qué importa:** con todos a `0xFFFFFFFF` la cámara **arranca igual y no dispara** (18,2 s,
  klog 108, ulog 354, sin oops: `runs/tc-30-veneno-todos`), pero **cada** uno de los 10 bloques en que
  se han repartido esas 733 direcciones, envenenado por separado, **sí dispara en 3,0-4,0 s**
  (§17.37 de `docs/reports/emu-fidelidad.md`). O sea que hay un registro (o una combinación de dos) que
  decide la ruta del disparo y no se puede modelar sin su valor: inventarlo cambia la conducta, y hoy
  el 0 es lo único que se ha medido como bueno.
* **Cómo, en la cámara:** con la cámara en la pantalla de disparo y Telnet/REA ya abierto, leer los
  bloques de la lista en el orden en que están (4 B por registro), guardarlos y **repetir la lectura en
  tres momentos**: arranque recién llegado a la pantalla de disparo, con el menú abierto y **después de
  una foto**.  Si el acceso directo a esas ventanas no está permitido, sirve el volcado de RAM del
  *userland* que ya se toma para otras fichas **mientras el invitado tiene la copia hecha** (la de
  `0xF3015700` y la de `0xF3021000` se copian en el arranque).
* **Formato:** por bloque, un `.bin` del tamaño del bloque (o hexadecimal, 16 B por línea) con la PA de
  origen, el momento (arranque / menú / después de foto) y el firmware; y una línea por bloque con el
  ajuste de la cámara (modo, ISO, velocidad) si se tomó en el menú.  Nada más.
* **Riesgo:** nulo: sólo lectura de registros, no se escribe RAM, NVRAM ni firmware.
* **Qué desbloquea:** modelar con dato medido (no a ciegas) los dos bloques que el invitado copia
  enteros y el que más lee, y cerrar D-06 con la ruta del disparo dependiendo de valores de la cámara
  en vez de ceros.  Es además la condición para poder decir si el modelo sirve para probar un ajuste
  de imagen (D-08/D-09).
