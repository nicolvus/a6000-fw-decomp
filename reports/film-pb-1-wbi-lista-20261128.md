# FILM-PB-1 — CFW con la WBI lista en una sola pasada (`--lista`)

28-11-2026. Estático, sin cámara. Cierra `FILM-PB-1-WBI-LISTA` (construcción y prueba física). Antecedentes:
[informe completo](film-pb-1-wbi-cfw-informe-completo-20261128.md) §6 y [4.11 en la cámara](film-pb-1-cfw411-camara-20261128.md) §1b.
Etiquetas: **MEDIDO** (ejecutado aquí), **INFERENCIA**.

## 0. Resultado

- **Base de los CFW.** La base es la pareja que fabricó la cámara: el tar del 4.11 (SHA-256 `36e33363…`) y la `WBI1` que la
  cámara selló con él (`analysis/camera-dumps/20261128-411-wbi1/`, SSBI `2/3/0/2/2`, 0 fallos). Las auditorías comparan con esta
  base y las modificaciones parten de ella.
- **Una sola pasada.** `build_package_wbi_propio.py --lista TAR_DERIVADO SALIDA VERSION` adapta esa WBI al tar nuevo, empaqueta
  y audita. Ya no hace falta instalar el paquete BIS, esperar la escalera, volcar `nflasha5` y volver a empaquetar.
- **4.12 = 4.11 + WBI1 sellada (MEDIDO).** Se construye con `--lista - build/wbi_propio/lista-412 4.12`.
  - DAT `bea41edd…`.
  - `nflasha5` es byte a byte el volcado recortado (42 284 864 B).
  - Solo cambian `nflasha5` y `part_image.sum`.
  - Auditoría: 0 fallos y ninguna diferencia con la base. Mismos procesos, ficheros, módulos, montajes y 406 tareas, y el
    mismo momento de la foto (`11.542599`).
- **Cambio real en `/usr` (MEDIDO, `analysis/wbi-lista-20261128/demo.log`).**
  - Los cambios: un byte de `EI_PAD` en `/usr/bin/im.elf` y un byte en 8 páginas de texto de `/usr/lib/libmpr.so`. Son
    páginas que el proceso `im.elf` tiene mapeadas en la foto.
  - Control negativo, con la WBI sin adaptar: el auditor falla por el TOC de `/usr` y por las 8 páginas de solo lectura.
  - Con `--lista`: 10 páginas sustituidas en 3 secciones, más el TOC, y 0 fallos.
  - La página 0 de `im.elf` solo está en la caché de páginas y el auditor no la ve. Se comprueba aparte que la vieja
    desaparece de la RAM y que la nueva está.
- **Prueba física del 4.12 (MEDIDO + USUARIO, 28-11 20:50–21:08, `analysis/camera-dumps/20261128-412-lista/` y
  `20261128-412-wbi1/`).**
  - Instalación por USB con `pmca`. El primer intento dio `0x1043` al 95 %: `/setting` estaba llena otra vez, con un
    `init_bk.bak` de 6,8 MB. Se limpió con la shell, se hizo un ciclo de batería y `Done` a las 20:58:32.
  - Después de la instalación la cámara se quedó en modo carga. El interruptor no respondía y hubo que sacar la batería.
  - Primer encendido (SWD, solo lectura): `Kernel Jump[MODE#11]`, `WARMBOOT`, `liro resume (WBI)`, **sin**
    `SSBI Create Completed!` (no hubo escalera), `Tc 100` → `Vo 2` → `Vo 6` → `Tc 0E3` → `EV CamReady`. No hay errores en el
    klog.
  - El usuario confirma imagen, menú, Silent, apagado con el interruptor y arranque desde la batería: «perfecto todo».
  - Volcado de `nflasha5` después de las pruebas: `WBI1`, vector `_ssboot`. Los 42 284 864 B iniciales son **byte a byte la
    WBI del paquete**, y los 62 914 560 B son idénticos al volcado del 4.11 (SHA-256 `5adc717e…`). La cámara reanuda la WBI
    distribuida y no la reescribe.
- **Por qué se llenó `/setting` antes de instalar (MEDIDO 22:48, `analysis/camera-dumps/20261128-412-setting/`).**
  - El 4.12 no la llena. Tras la instalación, al menos dos reanudaciones de la WBI y un apagado con el interruptor, `/setting` tiene el
    `init_bk.bak` del paquete (1 346 048 B, clúster 70) y 333 clústeres libres de 830 (`raiz.txt`).
  - La llenó la escalera BIS del 4.11. Cada apagado tipo 8 corre `make_init_bk.sh` (`tar cvf /setting/init_bk.bak data/`).
    El tar de `/android/data` no cabe y se come todo el hueco: 333 libres + 83 del `init_bk.bak` viejo = 416 clústeres =
    6 815 744 B, justo el tamaño cortado, sin `iniok`. Antes no pasaba porque los CFW arrancaban en frío y no había apagados
    tipo 8 (salvo los `echo warm` del 27-11, que lo causaron la primera vez).
  - La WBI sellada guarda en la RAM ese directorio lleno (página `0x8cf2f000`: `INIT_BK.BAK` 6 815 744 B en el clúster 9), pero
    no lo reescribe. La primera reanudación borró `first_ssboot` del paquete (entrada borrada en el clúster 9, 4 B), escribió
    el mismo bloque de la raíz y la flash conserva la entrada nueva.
  - Solo un CFW `--bis` (con escalera) volverá a llenarla. Antes de la siguiente instalación hay que borrar el `init_bk.bak`
    ([runbook](../docs/runbook-setting-llena.md)). Falta medir qué ocupa más de 6,8 MB en `/android/data` (CAM-SETTING-2).

## 1. Cómo funciona

`scripts/wbi/wbi_parche.py`:

1. **Formato.** La cabecera tiene `flag = 9` (comprimida, LZ77) y no lleva suma por sección. Solo hay que recalcular la XOR
   `meta_cksum` de cada descriptor y `r_data_size` (D9 §3.1). Medido en la WBI sellada: 970 secciones y 42 496 registros, todos
   de 4096 B. 42 425 son LZ77 `0xF0` y 71 almacenados `0x0F`, así que Loader3 acepta los dos tipos (la cámara reanudó esta
   imagen).
2. **Qué cambió.** Se comparan los miembros del tar nuevo con los de la base. En `nflasha3/7/15/16` se descomprime el TPZL y
   se comparan la imagen descomprimida página a página y los ficheros uno a uno (`debugfs rdump` / `mcopy`).
3. **Por contenido.** Cada página de 4 KB que cambia (de la imagen, de un fichero o de un miembro) se busca en la RAM de la foto
   y se sustituye por la nueva. Esto cubre la caché de páginas y los búferes de bloque. No se usan las páginas uniformes (todo
   ceros o todo `0xFF`). Si una página vieja tiene dos destinos distintos, el modo se niega.
4. **Por mapeo.** Se recorren las tablas de páginas de cada proceso (la maquinaria del auditor: `resolutor`, `Proceso`). Cada
   página mapeada de un fichero cambiado recibe, en cada palabra que cambia, `nuevo − viejo`.
   - Es exacto si la palabra no está reubicada (la RAM vale lo viejo) o si su reubicación es aditiva: en REL de ARM, `ABS32` y
     `RELATIVE` suman el addend del fichero.
   - Así se cubren las copias privadas, como el texto reubicado de `libmpr.so` (TEXTREL, 128 507 reubicaciones), que la
     búsqueda por contenido no puede encontrar.
5. **TOC TPZL.** Se sustituye byte a byte donde esté en la RAM. Si cambia de longitud, el modo se niega.
6. **Recompresión.** Solo de las secciones tocadas: se conservan los registros de las páginas iguales y se recomprime cada
   página cambiada con `min(LZ77, almacenado)` (`tpzl._splice`). El resto de la imagen queda idéntico.
7. **Empaquetado y auditoría.** El tar resultante lleva la `WBI1` adaptada y `part_image.sum` corregido. Se empaqueta, se
   desempaqueta para comprobarlo y se audita con `audita_wbi.audita` contra la base 4.11. Si hay algún fallo no hay paquete
   válido. El informe queda en `SALIDA/auditoria-lista.json`.

## 2. Cuándo se niega (y hay que volver a la escalera)

- Cambia `vmlinux.bin`, `initrd.img` o un `.ko`: el kernel y los módulos de la foto son los viejos.
- Un fichero se crea, se borra, cambia de tamaño, de tipo o de destino de enlace: los inodos y los dentries en memoria guardan
  lo viejo.
- Cambian las reubicaciones o los segmentos de un ELF.
- Un cambio cae en una palabra con reubicación no aditiva (`GLOB_DAT`, `JUMP_SLOT`).
- En una página mapeada, la RAM no vale lo del fichero viejo. Por ejemplo, datos escribibles que el programa ya modificó.
- La imagen descomprimida cambia de tamaño o el TOC TPZL cambia de longitud.

En esos casos se recorre el camino largo (informe completo §6 A–E) y la WBI nueva pasa a ser la base: se cambian `BASE_TAR`,
`BASE_TAR_SHA`, `BASE_DAT` y `VOLCADO` en `wbi_parche.py`.

## 3. Límites

- **El auditor solo compara páginas mapeadas.** Las páginas que solo están en la caché (la página 0 de `im.elf`, varias de
  `libmpr.so`) no las mira. `--lista` las sustituye por contenido; la prueba lo comprueba buscando en la RAM.
- **INFERENCIA:** las páginas de un fichero cambiado que no están en la RAM de la foto se leerán de la flash nueva al
  reanudar, como en cualquier reanudación.
- **INFERENCIA:** quedan fuera de las dos búsquedas una copia en RAM que no esté alineada a página y que no venga de un mapeo
  (un búfer propio de una aplicación con datos de un fichero) y los datos derivados (una tabla calculada a partir de un
  fichero). El auditor tampoco los ve. Para los parches de bytes en código del CFW no se ha visto ninguno.
- Los miembros de fuera de las particiones (`0800_appli/…`) que cambian de tamaño se listan pero no se buscan.
- El paquete de la prueba (`build/wbi_propio/lista-demo/`) lleva bytes invertidos en el texto de `libmpr.so`: **no instalar**.

## 4. Uso

```bash
# CFW = 4.11 con su WBI (4.12)
.venv/bin/python scripts/gui/build_package_wbi_propio.py --lista - build/wbi_propio/lista-412 4.12
# CFW derivado del 4.11 (tar con /usr parcheado, mismo tamaño de ficheros)
.venv/bin/python scripts/gui/build_package_wbi_propio.py --lista NUEVO.tar SALIDA VERSION
# Auditar cualquier paquete contra la base 4.11
.venv/bin/python scripts/wbi/audita_wbi.py PAQUETE.dat --base-411 --json informe.json
```

Necesita en local `build/wbi_propio/candidato-bis-411/` (tar y DAT del 4.11) y los trozos `part0*.bin` del volcado, que se
verifican con su `SHA256SUMS`. Tarda unos 10 min: dos auditorías completas.

## 5. Evidencia

- Código: `scripts/wbi/wbi_parche.py`, `scripts/gui/build_package_wbi_propio.py` (`--lista`, `_empaqueta`),
  `scripts/wbi/audita_wbi.py` (`resolutor`, `--base-411`).
- Tests: `tests/test_wbi_parche.py` (6). Prueba real: `analysis/wbi-lista-20261128/demo_parche.py` y `demo.log`.
