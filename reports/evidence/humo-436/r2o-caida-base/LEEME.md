# La corrida `r2o` se cayó verificando la base (`13-12-2026`)

* `minss-traceback.log` — `build/emu435/humo436/r2o/minss.log`: el bloque de Min.SS murió en
  `_base_valida` → `restaura.SondaApi` con `ConnectionRefusedError: [Errno 111] Connection refused`,
  porque `_arranca(...)` había devuelto `False` (la base `humo-snap1` se había quedado **sin**
  `estado.mig`) y nadie miraba el resultado.  Se conserva tal cual: es la prueba del fallo.
* Las carpetas de sesión (`build/emu434/humo-snap1*`) **se reutilizan en cada corrida** y la siguiente
  las reescribió, así que el `cat: …/humo-snap1/estado.mig: No such file or directory` se leyó durante el
  diagnóstico pero no se guardó a tiempo: hoy el mecanismo está **reproducido a propósito** en
  `build/emu435/humo436/prueba-guardar/dos-veces.json` (segunda orden `guardar` sobre la misma ruta).
* `resultados-humo-12-12-con-fallo.json` (en la carpeta de arriba) es el punto de partida: el `clara-off`
  del 12-12 con «no hay cabecera BK4 en 0x82EC0000».
