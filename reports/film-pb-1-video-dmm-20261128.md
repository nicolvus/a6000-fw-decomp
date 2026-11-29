# FILM-PB-1-VIDEO-DMM — Reserva AVC de Zima

28-11-2026. Causa de tamaño verificada y corrección probada en PC. La prueba física está pendiente.

## De la traza al mapa activo

El [anillo físico del 4.11](../analysis/camera-dumps/20261128-411-bis/ring-video.txt#L208) registra
`Memory shortage(code=fffffeff type=92045)` a los 295,687 s y `PB_DATA_ERROR` a los 296,342 s.
REA localiza el mensaje en `dmm.ko` y sus dos emisores en los manejadores de reserva nueva y
*rendezvous*. `0xfffffeff` es `-0x101`. La búsqueda de una disposición padre en
`.text+0xCC9C` puede producirlo cuando no admite otra instancia bajo la regla activa o cuando
agota los candidatos. El registro conserva el tipo y el resultado, sin el conjunto de propietarios
ni la regla activa en el momento de Play.

En ambos AV-CAM, `ZimaAvcDecCreateInstance` (`0x4391AE38`) pide `0x92045` en `0x4391AEBA`.
El literal está en `0x4391AF60`. La comparación Thumb en `0x4391AEDC` exige al menos
`0xAF000` bytes **por instancia**. El retorno es `0x81000000` si falla la reserva y
`0x83000000` si el tamaño recibido es insuficiente. En esta última rama el creador sale sin
guardar el handle ni llamar a Free. La liberación posterior por otros componentes durante el Play
físico queda por medir.

La tabla efectiva se leyó a través de `dmm_unit_tbl_GetUnitTbl` y `dmm_ext_tbl_GetExtentTbl`,
siguiendo los literales reubicados del módulo y las páginas del proceso `im.elf`. Los módulos
estaban en `0x3F0D2000` y los punteros a las tablas en `0x3F147A60` y `0x3F178F38` en las
dos capturas de arranque. La regla capturada era 0 en ambos casos.

| Mapa efectivo | Revisiones visibles en RAM | Unidad | Dos registros del extento `0x10C` | Pool padre `0x14` |
| --- | --- | --- | --- | --- |
| Sony 3.21 de fábrica | `2014/03/05` | `0x92045` → `0x10C` | `0xAF000` cada uno | `0xA00000` en las siete alternativas |
| Cámara con 4.11 | `2013/11/18` | `0x92045` → `0x10C` | `0x70800` cada uno | `0x800000` en las siete alternativas |

El `/setting/DmmConfig.bin` de los cuatro volcados FAT (20-10, 05-11, 05-11-total y 27-11)
es idéntico, de 97 544 bytes, SHA-256 `1f9275747212f2eed7b5aa41ce4af8348c18e2a4b7201a71e5665b195dee8715`.
Sus registros coinciden con los observados en el 4.11. La [raíz FAT de Sony](evidence/film-pb-1-ssbi-20261126/B5.md#22-el-fat12-de-setting-está-entero-en-la-página-phys-0x8d2a6000-verificado)
registra 94 916 bytes para el archivo de fábrica. El actualizador del 4.11 lee el listado de
`/setting` con el archivo de 97 544 bytes. El tar 4.11 y el 3.21 dejan ese archivo a la provisión
de la cámara. Un arranque que recompone DMM desde ese mapa de 2013 produce reservas demasiado
pequeñas para Zima, también con el AV-CAM original. Esto corrige la atribución del fallo a los
parches Silent o a una propiedad del modo de arranque.

## Auditoría de procesos y cambios de Silent

Se compararon por contenido los tar de Sony 3.21, 4.09 y 4.11. Los cambios funcionales del 4.11
están en `nflasha3`, Darwin y `/usr`, además de los cambios de arranque ya registrados.
El volcado de `/usr` conserva las 744 rutas inventariadas, incluidos enlaces y directorios.
Las 28 diferencias de fichero coinciden byte a byte con el overlay Silent utilizado para
construir el paquete.

| Componente | Diferencias verificadas en 4.11 |
| --- | --- |
| AV-CAM | 233 bytes en 24 tramos. Ocho sitios lógicos del selector, paquete de captura y cálculo de exposición Silent. La rutina Zima es idéntica a Sony. [Inventario de los ocho sitios](film-pb-1-sub-avcam-parches-20261126.md#31-integrados-ya-venían-en-la-base-del-cfw-233-b) |
| Darwin | 22 bytes. Compuerta de captura y dos llamadas redirigidas. [Compuerta y llamadas](../docs/capture/e25-24b-implementacion-selector.md) |
| `libObj.so` | 33 bytes del eco local del setter Silent. Regenerarlo desde Sony con `patch_libobj_eco.apply_bytes` reproduce el archivo completo. |
| `viewUnified2.so` y `CautionConfig.so` | Entrada del menú y descriptor de proceso `0x12`. Los hilos de medios de `im.elf` están presentes en ambas capturas. |
| 25 `string_*.uxc` | Textos del menú Silent. |
| `dmm.ko`, `libmpr.so`, `libmprctrl.so`, `libIMDB.so`, `im.elf`, `/usr/sabin` | Archivos idénticos a Sony. |

El inventario de tareas archivadas agrupa los hilos por espacio de direcciones. El mismo
`im.elf` aloja 117 hilos en ambos arranques, incluidos `InfraDecoder`, `InfraAvEffector` e
`InfraMovieEncod`. También aparecen `mediaserver`, `avindex.process` y los lanzadores en ambos.
El 4.11 tiene además un proceso `arasoftkeyboard`. Estas capturas describen el arranque, previo
al intento de Play. No se pueden usar como inventario de reservas o procesos en el instante del fallo.

## Corrección y controles

[`patch_dmm_playback.py`](../scripts/gui/patch_dmm_playback.py) acepta el archivo de 2013
verificado. Restaura los dos tamaños `0x70800 → 0xAF000` y los siete tamaños padre
`0x800000 → 0xA00000` medidos en Sony. Conserva el resto de las palabras, incluido el pool
de vídeo `0x1F4` de 32 MiB, todas las unidades, las cuotas y los demás hermanos de `0x10C`.
La suma anterior de los hijos era `0x7ED700`; con la corrección queda en `0x86A700` antes
de la alineación. Los hijos caben en 10 MiB con todas las alineaciones base válidas probadas.
Cada alternativa conserva margen en sus 48 MiB.

La regresión usa una copia del FAT histórico. La ejecución aislada de las instrucciones de
`ZimaAvcDecCreateInstance` en Unicorn dio el mismo resultado con AV-CAM de Sony y del 4.11.
El límite simulado fue la respuesta del gestor y las dependencias de la apertura.

| Respuesta suministrada | Retorno nativo | Llamada de creación |
| --- | --- | --- |
| Reserva aceptada, `0x70800` | `0x83000000` | Ausente |
| Reserva aceptada, `0xAF000` | `0` | Alcanzada, handle guardado |
| Reserva rechazada | `0x81000000` | Ausente |

La salida local se genera desde el volcado conocido, en la raíz del repositorio.

```sh
mkdir -p build/film-pb1-dmm
mcopy -i analysis/camera-dumps/20261127-updater-setting/dev_nflasha2.bin \
  ::DmmConfig.bin build/film-pb1-dmm/DmmConfig.original.bin
.venv/bin/python scripts/gui/patch_dmm_playback.py \
  build/film-pb1-dmm/DmmConfig.original.bin build/film-pb1-dmm/DmmConfig.bin
```

SHA-256 de salida `9146e76d5398aff5631d142c336d3e27188ab6ce70af67979e62b37c808609a9`.
El generador crea un fichero nuevo y rechaza sobrescribir uno existente.

### Reproducción del código de falta de memoria

Antes de probar las reservas, la réplica pasa el archivo completo por el lector DMM y por
`dmm_ext_tbl_Init` y `dmm_unit_tbl_Init`, con la zona de datos inicializada a cero. El límite
simulado es la lectura inicial del fichero. La inicialización devuelve 0 con ambos archivos
y consume hasta `0x17D04`. La comparación de toda la zona de datos resultante encuentra
exactamente los nueve tamaños previstos y conserva las tablas de unidades y el resto del mapa.

En una réplica aislada se cargaron las páginas archivadas de DMM del 4.11. Se ejecutaron
`dmm_unit_ctrl_Alloc` y `dmm_unit_ctrl_Free` con sus tablas y la regla de la captura.
La réplica sustituye las dos funciones externas de escritura de memoria y detiene cualquier
otra llamada al núcleo. Los nueve cambios del generador se aplican solo a la copia de las tablas
de la réplica. [Script](../analysis/film-pb1-dmm/replay_alloc.py)

| Entrada | Primer y segundo `0x92045` simultáneos | Tercero con ambos ocupados | Liberar y reservar de nuevo |
| --- | --- | --- | --- |
| Mapa 2013 | Dos reservas de `0x70800`, rechazadas por Zima por tamaño | `0xFFFFFEFF`, mismo código del anillo | La liberación explícita devuelve 0 |
| Mapa corregido | Dos reservas de `0xAF000`, suficientes para Zima | `0xFFFFFEFF`, se mantiene la cuota | Cuatro ciclos con dos reservas y dos liberaciones correctas |

En ambas ramas se mantienen simultáneamente las unidades de control `0x92043` y `0x92044`,
con sus tamaños originales `0x73F000` y `0x14FA000`. La prueba reproduce cómo las dos
reservas cortas retenidas pueden terminar en el código físico. Falta observar la secuencia
de solicitudes y liberaciones durante Play en la cámara.

```sh
cat analysis/camera-dumps/20261128-411-wbi1/part*.bin > build/film-pb1-dmm/411-captura.bin
PYTHONPATH=. .venv/bin/python analysis/film-pb1-dmm/replay_alloc.py \
  build/film-pb1-dmm/411-captura.bin analysis/camera-extract/usr/kmod/dmm.ko \
  build/film-pb1-dmm/DmmConfig.original.bin
```

## Activación en el 4.12

La lectura USB anterior al cambio de alcance identificó una A6000 con firmware 4.12.
El actualizador leyó `/setting/DmmConfig.bin` en `nflasha2`. Los 97 544 bytes dieron
el mismo MD5 `af67a64fe5c0a056585852b1547c2f2a` que el mapa de 2013 archivado. La orden solo
leyó el archivo y el montaje. La desconexión del actualizador terminó con una excepción
USB y el regreso al modo normal quedó sin verificar.

El callback de reanudación de `dmm.ko` llama solo a `dmm_ctrl_HotPlugPwrDwnUnit` y
`dmm_unit_ctrl_ResumeUnit` (`.text+0x14` y `+0x18`). La lectura del archivo la hace
`dmm_module_InitModule` durante la inicialización. El 4.12 arranca en `MODE#11` y sus
registros muestran `resume start: dmm` y `resume end: dmm`. [Traza del 4.12](../analysis/camera-dumps/20261128-412-lista/kl-enc2.txt#L71)

Se verificaron las ocho partes de las capturas físicas del 4.11 y el 4.12.
Las dos suman 62 914 560 bytes y comparten SHA-256
`5adc717e8f273b607d8d095d1f8387a99819321fce4cbaf754ca73d0b511ad13`.
En una prueba estática se copiaron en memoria los miembros del tar base, se añadió
`0800_appli/setting/DmmConfig.bin` corregido y su registro CRC en `appli.sum`, y se
llamó a `wbi_lista` con esa diferencia. El resultado sustituyó **cero páginas** y
devolvió la misma imagen. Al leer de nuevo sus tablas DMM aparecen dos tamaños
`0x70800` y siete tamaños padre `0x800000`. El ensayo se limitó a copias locales
de los datos.

Por ello, la comprobación para un arranque de prueba es la tabla activa de DMM.
Si posteriormente se prepara una imagen de arranque rápido para distribuir la
corrección, debe capturarse tras inicializar DMM con el mapa nuevo y verificar esas
nueve palabras en la captura.

## Límites y criterio físico de cierre

La prueba requiere autorización específica y una sesión independiente de la de WBI.
Verificar la huella del archivo actual, conservarlo como control de vuelta atrás y aplicar la
corrección a `/setting/DmmConfig.bin`. Verificar la nueva carga del mapa y buscar dos extents
`0x10C` de tamaño `0xAF000` durante el uso de Play. La lectura del disco por sí sola es
insuficiente porque DMM conserva sus tablas entre reanudaciones. La carga de
`DmmConfigExtra.bin` añade grupos y deja en uso el mapa base ya inicializado.

Reproducir el mismo clip que fallaba y uno recién grabado. Repetir entrada y salida de Play tres
veces, comprobar imagen, sonido, pausa y búsqueda, y conservar el anillo y la regla DMM.
Comprobar además disparo con Silent activado y desactivado, EFCS, menú y grabación. Si persiste
`-0x101` con los tamaños correctos, capturar propietarios y regla activa para resolver el
conflicto de reserva. La cámara sigue pendiente de esta verificación.
