# Traspaso FILM-PB-1-VIDEO-DMM

28-11-2026. Estado: **mapa corregido instalado; vídeo aún falla; tabla activa sin verificar**.

## Estado de la cámara y prueba

- Cámara ILCE-6000 con CFW 4.12. El usuario indicó que Telnet y ADB estaban activos. Tweak se reinstaló por USB con PMCA, cuya operación terminó al 100 %. El analizador local de PMCA mostró una advertencia al leer el APK.
- Se leyó `/setting/DmmConfig.bin`, se conservó una copia local y se instaló el candidato por ADB y Telnet, sin reiniciar la cámara. La lectura posterior del archivo desde la cámara coincide byte a byte con el candidato por SHA-256.
- SHA-256 anterior: `1f9275747212f2eed7b5aa41ce4af8348c18e2a4b7201a71e5665b195dee8715`. Candidato instalado: `9146e76d5398aff5631d142c336d3e27188ab6ce70af67979e62b37c808609a9`.
- El usuario intentó reproducir el mismo vídeo después de instalar el archivo y observó «no se puede visualizar». El anillo de la cámara registró repetidamente `Memory shortage(code=fffffeff type=92045)` y luego `PB_DATA_ERROR`. La captura local temporal está en `/tmp/a6000-dmm-ring-20261128.bin` y puede desaparecer al reiniciar el ordenador.
- La copia anterior recuperada de la cámara está en `/tmp/a6000-dmm-antes-20261128.bin`. Otra copia local de igual SHA-256 está en `build/film-pb1-dmm/DmmConfig.original.bin`. El candidato está en `build/film-pb1-dmm/DmmConfig.bin`. `build/` y `/tmp` son almacenamiento local, no forman parte del commit.

## Interpretación y límites

El archivo nuevo está comprobado en disco. Su carga en DMM **no está demostrada**. El mapa se reemplazó con la cámara encendida y no se pidió reinicializar el módulo. Las capturas anteriores del 4.12 muestran arranque rápido y reanudación de DMM desde tablas guardadas. La investigación estática indica que la lectura del archivo pertenece a la inicialización del módulo, no al callback de reanudación. Por tanto, el fallo observado no permite concluir si el mapa corregido resuelve la reproducción una vez cargado.

Se intentó una lectura de la tabla viva por `/dev/kmem`, pero el dispositivo respondió `No such device or address`. No se modificó la tabla en memoria. La captura de arranque anterior contiene dos extents AVC de `0x70800` bytes; el candidato eleva ambos a `0xAF000` y siete tamaños de pool padre de `0x800000` a `0xA00000`. La lectura del registro no identifica por sí sola la regla ni los propietarios activos.

El generador, las comprobaciones nativas aisladas, la auditoría de Silent y los detalles de las capturas están en [el informe técnico](film-pb-1-video-dmm-20261128.md). El código de WBI lo trabaja Claude en paralelo y debe mantenerse fuera de esta tarea.

## Continuación

1. Confirmar que la cámara está operativa y que el archivo de `/setting` conserva la huella del candidato.
2. Determinar una vía segura para que DMM se inicialice leyendo el archivo y verificar la tabla viva. El reinicio rápido puede restaurar la tabla anterior, de modo que la huella del archivo no basta.
3. Con dos extents `0x10C` de `0xAF000` y el pool padre correspondiente de `0xA00000` confirmados, repetir el vídeo fallido y uno recién grabado. Comprobar imagen, sonido, pausa y búsqueda, y repetir entrada y salida de Play tres veces.
4. Comprobar grabación, menú, disparo con Silent activado y desactivado y EFCS. Si persiste `0xfffffeff` con los tamaños correctos, capturar la regla y los propietarios de las reservas durante el fallo.

La reproducción, la persistencia después de apagar y encender y la preservación de todas las funciones permanecen pendientes de comprobación física.
