# FILM-PB-1 — verificar un CFW con WBI1 final

El candidato 4.10 contiene la WBI1 sellada el 28-11. En su RAM descomprimida hay una copia exacta de la tabla TPZL de su propio `nflasha15` (2.373 entradas, 18.984 bytes, dirección lineal de kernel `0x4d3b8000`). Esto comprueba que la tabla completa está presente. Falta determinar qué copia usa el controlador al reanudar y comprobar imagen, disparo silencioso y reproducción. El análisis solo lee archivos del PC.

Desde la raíz del repositorio, con el entorno del proyecto:

```bash
DAT=build/wbi_propio/candidato-sellada-410/package-4.10/firmware_packed.dat
DUMP=analysis/camera-dumps/20261128-wbi1-sellada
.venv/bin/python scripts/wbi/audita_cfw.py "$DAT" "$DUMP"
.venv/bin/python scripts/wbi/verifica_410.py "$DAT" --sesion analysis/camera-dumps/20261128-reanudacion-normal
```

El primer comando reutiliza la etapa de contenedor de `scripts/gui/harness/audita_cfw.py`, comprueba el miembro WBI frente al volcado, verifica su suma, las secciones y las instrucciones del vector de reanudación. Informa de las copias contiguas de la tabla completa en las secciones de RAM. Una búsqueda vacía deja la correspondencia sin verificar. El JSON conserva los resultados parciales del arnés. El segundo comando, con los registros históricos indicados, devuelve `sellado` y código 2.

Para construir otro candidato, usar un directorio de salida nuevo y el constructor existente. Para un volcado dividido, concatenar en orden exacto los ocho archivos verificados del mismo volcado en un archivo temporal local:

```bash
VOLCADO=$(mktemp)
cat "$DUMP"/part0{0..7}.bin > "$VOLCADO"
.venv/bin/python scripts/gui/build_package_wbi_propio.py --memclr "$VOLCADO" "$SALIDA_NUEVA" "$VERSION"
.venv/bin/python scripts/wbi/audita_cfw.py "$SALIDA_NUEVA/package-$VERSION/firmware_packed.dat" "$DUMP"
```

Para evaluar registros de un encendido concreto, usar `verifica_410.py DAT --sesion DIRECTORIO`. Para un DAT distinto del candidato 4.10 de referencia, añadir `--volcado VOLCADO` para auditar ese paquete primero. En el directorio de sesión se leen:

| Archivo | Evidencia del mismo encendido |
|---|---|
| `boottime.txt`, `klog.txt` | Un salto Loader3 a modo 10 y un WARMBOOT. Un sellado, perfilado o mezcla de modos impide declarar arranque directo. |
| `instalacion.txt` | Resultado observado de la instalación, versión y SHA-256 del DAT como palabra independiente. |
| `imagen.txt` | Imagen en vivo en el LCD que responde al cambiar el encuadre durante al menos 65 segundos desde que aparece, sin reactivar el equipo. Incluir una línea independiente `LCD_CONTINUO_S=75` con la duración real. |
| `silent.txt` | El operador documenta Silent activo, una foto guardada y la comprobación del obturador. |
| `video.txt` | El operador identifica el clip y observa reproducción con avance de fotogramas en la cámara. |

Cada acta lleva `OK` o `FALLO` en la primera línea y la observación concreta en las siguientes. Aportar con `--anillo ARCHIVO` el registro de aplicación del mismo encendido y de la ventana observada. Código 0 requiere arranque directo, verificación óptica, actas de instalación, Silent y vídeo, y al menos 65 s entre marcas del registro en orden creciente. El acta de imagen es opcional; un fallo observado prevalece. La cobertura temporal por sí sola no mide el LCD. La secuencia histórica `Mia CallForceOut(OFF) OK! (0)` seguida 55–65 s después por `OFF_BY_APO1` da código 1 incluso sin actas. En `20261128-paso1-perfil/ram2_83400000.bin` el intervalo fue 60,085 s. Los mensajes registran decisiones de la aplicación; la pantalla negra la observó el usuario. Código 1 indica fallo declarado o DAT distinto de la referencia. Código 2 indica evidencia insuficiente o un arranque distinto. Las huellas permiten identificar los archivos examinados. La asociación entre registros, actas y dispositivo es responsabilidad del operador. El verificador no autentica esas declaraciones. El módulo de apagado del arnés llega a la escritura de `warm` y sustituye periféricos; su resultado no acredita el arranque posterior.


## Medición óptica del LCD

Abrir [el patrón](../scripts/wbi/patron_lcd.html) en un monitor frente al objetivo de la A6000. El patrón invierte sus mitades clara y oscura cada dos segundos. Colocar un segundo dispositivo detrás de la cámara y grabar el LCD físico durante el encendido, dejando el marco visible. Mantener fuera de la toma el monitor original y sus reflejos. Grabar 70–90 s de imagen tras aparecer el patrón, en una sola toma fija de hasta 120 s, sin intervención ni cortes. Conservar el original y los registros del mismo encendido.

Elegir dentro del LCD una región que abarque ambas mitades por igual, sin iconos ni borde. Las coordenadas se miden en píxeles del fotograma codificado, antes de la rotación indicada por el teléfono. Ejemplo (sustituir coordenadas y rutas por las de la toma):

```bash
.venv/bin/python scripts/wbi/verifica_410.py "$DAT" --sesion "$SESION" --anillo "$ANILLO" \
    --lcd "$SESION/lcd.mp4" --zona 480:240:160:100
```

El informe `lcd_optico` registra el SHA-256 del vídeo, la región, las muestras y el número de inversiones. FFmpeg lee cuatro muestras por segundo. Se exige contraste entre mitades, al menos 30 inversiones y 65 s de patrón sostenido. Perder el patrón ya establecido produce código 1; un vídeo totalmente negro, corto o sin patrón reconocible deja la prueba sin acreditar (2). Se toleran dos muestras consecutivas de transición sin contraste. Esta prueba mide el contenido visible de la región filmada. La identificación física del LCD y la asociación con el encendido corresponden al operador. Las pruebas automatizadas usan vídeos sintéticos identificados como tales.
