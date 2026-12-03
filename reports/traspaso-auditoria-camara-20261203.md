# Traspaso de auditoría y focus bracketing

Fecha 03-12-2026. Objetivo pausado: auditar los puntos 2–9 para preparar ensayos en cámara y desarrollar focus bracketing controlado desde la cámara.

El trabajo está en `/home/nicolas/Documents/a6000/work/auditoria-camara`, rama `audit/camara-focus`, base `ed6ad3f7`. Hay cambios sin commit ni push. El árbol principal `sony-a6000-electronic-shutter` ya tenía cambios propios del usuario y abundantes archivos sin seguimiento. No descartarlos ni mezclarlos.

## Evidencia obtenida

- [Auditoría por función](camara-auditoria-funciones-20261203.md) identifica ramas, pruebas y límites. Film `140848e8` ocupa `0x43fb7e90–0x43fb8150`; el parche NR de `5fbe4e8f` sobrescribe diez bytes desde `0x43fb7f80` sin rechazar el solape. Reproducido en un búfer sintético.
- Film reutiliza `CELDA+0xa` para el contador de reintentos y para restaurar el modo de gamma. Su restauración foto/vídeo requiere pruebas con transiciones en una misma instancia.
- NR fuerza el nivel cero para todas las opciones del menú. El UVC disponible corre en QEMU. El grano depende de un procesador por lotes que no se encontró invocado automáticamente. Los tres looks B/N conservan el estilo existente. Hay 39 iconos para 42 opciones de Film.
- Pruebas aisladas: Film/textura/JPEG 50 aprobadas y una omitida; monocromo 9 aprobadas; NR 13 aprobadas; USB 9 aprobadas. El conjunto completo del worktree informó 12 fallos, 6 errores, 1563 aprobadas y 3208 omitidas, con artefactos locales faltantes. Logs `/tmp/a6-film-final.log` y `/tmp/a6-audit-ci.log`.

## Trabajo local pendiente de revisión

En `tools/focus-bracket/` hay un prototipo Android controlado con los botones de la cámara. Compila, firma y ejecuta una autoprueba de secuenciación. El APK temporal está en `tools/focus-bracket/out/FocusBracket.apk`. Utiliza `CameraEx.shiftFocusPosition(I)Z`, firma comprobada estáticamente en el ODEX 3.21. La apertura de cámara, vista previa, toma, guardado, movimiento, cancelación y compatibilidad del objetivo no están verificadas en el cuerpo. El diseño es una aplicación de cámara y todavía no está integrado en el menú nativo del CFW. Revisar si esa presentación satisface el requisito antes de considerarla terminada.

Se modificaron `docs/PENDIENTES.md`, `docs/STATE.md`, `knowledge/PROGRESS.md`, `docs/CORRECTIONS.md` y `docs/OPEN-QUESTIONS.md`. Se regeneró el índice y el grafo, con 3684 relaciones en ambas reconstrucciones. La ejecución anterior de `tests/knowledge tests/test_order.py` dio 78 aprobadas y 3 fallos antes de recolocar las filas nuevas al final de PENDIENTES. Repetirla en el estado actual y revisar la evidencia histórica con hash que falló. La copia aislada no contiene todos los artefactos ignorados del árbol principal. `scripts/audit/check_order.py` pasó antes del último ajuste documental, repetirlo.

## Próximo paso

Revisar el prototipo y su secuencia real de fin de movimiento, completar los controles de regresión y resolver los fallos de validación sin modificar trabajo ajeno. Auditar las funciones restantes contra una imagen conjunta identificada, corregir los solapes y verificar el resultado antes de cualquier prueba física. Aplicar las instrucciones de sesión física y la autorización específica correspondientes. Al completar los cambios versionables, validarlos y publicar según las instrucciones del repositorio.
