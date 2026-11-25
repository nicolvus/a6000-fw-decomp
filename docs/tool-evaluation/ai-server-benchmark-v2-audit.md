# Auditoría de ejecución y abstención del benchmark v2

## Hallazgos reproducidos

1. El ejecutor descartaba el código de salida: un proceso que terminaba con error y sin stdout se puntuaba como abstención correcta en una consulta negativa. Ahora registra `exit_code` y `execution_ok`, y muestra ERROR sin sumar un acierto. En ripgrep el código 1 sigue significando búsqueda válida sin coincidencias; otros errores no.
2. El evaluador aceptaba como abstención cualquier texto que contuviera «sin resultados» o «sin relaciones», incluso si el resto afirmaba un hecho inventado. Ahora exige salida vacía o el mensaje completo emitido por las herramientas. La presencia de un mensaje de abstención dentro de una respuesta mayor no basta.
3. Las búsquedas genéricas podían producir decenas de millones de caracteres. El ejecutor limita la salida a 1 MiB y la duración a 30 s; identifica el caso incompleto como ERROR, no como abstención. Se termina únicamente el grupo del subproceso lanzado por el benchmark.

Las regresiones están en `tests/knowledge/test_benchmark_v2_execution.py`. Comprobaron error de búsqueda, ejecutable ausente, salida excesiva, tiempo agotado, abstención genuina y abstención acompañada de una afirmación fabricada. La prueba de reporte usa un corpus sintético y no modifica respuestas de referencia.

## Límites

La línea base previa no conserva stdout ni códigos de salida por comparación: sus 57 resultados no permiten auditar individualmente qué evidencia se mostró ni descartar todos los falsos positivos. La versión con límites cambia las condiciones de ejecución; sus resultados no son directamente comparables con la versión anterior. La coincidencia de cadena de afirmación y ruta no demuestra que la fuente respalde semánticamente la afirmación. La diferencia de RSS máximo acumulado no es memoria aislada por proceso y los tokens son una estimación por caracteres.

Pendiente: conservar resultados y procedencia de forma segura, revisar criterios y evidencia de las 57 comparaciones, medir errores de ejecución por separado y comparar versiones en un corpus y condiciones equivalentes. Las afirmaciones técnicas del firmware siguen sujetas a sus fuentes originales y a la auditoría de contradicciones del proyecto.
