# Auditoría de la 4.29 sobre los binarios del DAT y la máquina completa

8 de diciembre de 2026. Paquete de ensayo `773c09458c679964bab97d6bba6195e0077c55792821fdb13e42de4d3a8b29b3`. Pruebas locales con QEMU, Unicorn y la máquina LIRO. La cámara física quedó fuera de esta sesión.

## Integridad del paquete

El actualizador identifica un cuerpo `0x41030035` y firmware 4.29 en modo de usuario (`U`). La extracción verificó el contenedor y dio el mismo tar que el de construcción. Frente a 4.27 cambian `nflasha3`, `nflasha15` y su tabla de sumas. `/bin/im.elf` coincide byte a byte con la 4.27. `nflasha5` conserva los 262 144 bytes de la cabecera `invl` de la 4.27, por lo que la WBI se debe fabricar después de instalar.

## Comportamiento de los ejecutables extraídos

| Función | Evidencia de ejecución |
|---|---|
| Film y PP | El gancho real de `viewUnified2.so` dejó disponibles las seis filas de Film con un look activo. Al pasar Film a Off, liberó el selector PP. La lista contiene 32 PIDs de PP y ninguno de Film. El Action/Cmp real pasó los 11 índices de PP, con 62 conversiones por índice. La cadena LibObj → LIRO cargó PP1 Movie, PP2 Still y PP3 ITU709 dos veces con la orden de curva completa y los primeros bytes del gancho de Film intactos. |
| Efecto de Film | El `av-cam` empaquetado pasó cinco pruebas de la tabla LUT y el tono para foto y vídeo, reintento, retorno a Off y rechazo de tablas inválidas o pertenecientes a otro look. |
| Silent | El gancho del `av-cam` empaquetado dejó los campos de captura intactos en Off y aplicó la temporización electrónica en cuatro valores de Tv dentro de su rango. En la muestra fuera del rango siguió el cálculo de fábrica. |
| Min.SS | Off y saturación de ISO devuelven Tv `0x1400` en la escena sintética. Al elegir 1/125 el gancho devuelve `0x16f7`. El cambio aparece para los cuatro valores probados del primer argumento interno. El firmware llama esa rutina por al menos tres sitios de exposición. Faltan la correspondencia con el dial y la prueba con ISO fijo para certificar el alcance anunciado. |
| Focus Bracket | Sobre el `libObj` empaquetado, 3/5/10/15/20/30 tomas dan N−1 rearmes. En el `av-cam` del mismo paquete, tres finales de captura producen dos tramas `1d10000026`. Un objeto en reposo con una serie antigua todavía en la celda global recibe la primera solicitud de captura y queda sin armar de nuevo. Falta probar si el invitado llega a ese estado al cancelar o fallar una captura. |
| Extra Fine | La ruta de lectura y la de construcción de la tabla obtienen 6282/13402 a partir de los valores Fine 4188/6701. La ruta Fine queda intacta. |
| High ISO NR | El gancho extraído fuerza nivel cero con `OFF (total)`. Conserva cada nivel de fábrica con las otras tres opciones y cuando el lector de Backup no devuelve valor. |

La máquina LIRO y Unicorn ejecutan las rutinas ARM sobre entradas controladas. El menú real, el actualizador, el almacenamiento y la WBI se ejercen por separado en QEMU.

## Arranque e instalación

El control por inyección del tar con el binario anterior llegó a `init (1)`. Pasó 240 s en la misma línea de `oom_adj` con 359 líneas del kernel y ninguna de userland. El arnés cerró por atasco con cero peldaños BIS y sin WBI sellada.

La prueba por USB usa otro QEMU con la pila hasta 201 y una NAND privada provisionada desde el volcado 3.21. El actualizador del invitado identificó la subida 3.21 → 4.29. Los logs están en el directorio indicado por `build/auditoria-camara/ruta-qemu.txt`.
