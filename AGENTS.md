# Sony A6000 — instrucciones de proyecto (Codex)

Silencio estricto durante la ejecución: prohibido emitir comentarios, reflexiones o narraciones intermedias entre herramientas (ej.: "Confirmo que...", "Ahora buscaré...", "Reviso ahora..."). Solo ejecuta y piensa en silencio. Cero gasto de tokens visibles durante la ejecución; comenta únicamente al finalizar por completo la tarea.

Antes de investigar manualmente, usa el sistema de conocimiento en
`scripts/knowledge/` (skills en `.agents/skills/`, enlazadas a la fuente
canónica en `.claude/skills/`: `knowledge-navigation`, `contradiction-audit`,
`knowledge-maintenance`, `session-checkpoint`).

Al empezar una sesión: lee `knowledge/CURRENT.md` (resumen operativo breve) antes de
releer el repo, luego los pendientes relevantes de `docs/PENDIENTES.md` y solo los informes
necesarios (índice por subsistema: `docs/INDEX.md`); `knowledge/PROGRESS.md` (historial) solo
si necesitas el detalle de cómo se llegó al estado actual.
Al terminar: informe → PENDIENTES → `docs/STATE.md` (si cambió una conclusión) → `CURRENT.md`
(solo si cambió el contexto mínimo; ≤ ~150 líneas) → `PROGRESS.md` → `scripts/knowledge/build_subsystem_index.py`.
Después de editar cualquier `.md` indexado: corre `knowledge-maintenance`.
Antes de reutilizar un hallazgo: corre `contradiction-audit` (puede estar corregido/superado).

## Regla permanente: el orden del repo lo fija `ORDEN.md` y su copia vive en `a6000-handoff-context`

`ORDEN.md` es la fuente única del orden del repo: qué documento manda, jerarquía, dónde va cada
cosa. `https://github.com/nicolvus/a6000-handoff-context` (privado) guarda una copia de lectura en
`estado/ORDEN.md` y `estado/ORDER.md`, para los agentes que no tienen este repo a mano. Al empezar
cada sesión y antes de decidir algo sobre el orden del repo, ejecuta `bash scripts/agent/sync_rules.sh`:
baja lo vigente a `.handoff-rules/` y lista qué difiere de las copias locales. Si la copia y `ORDEN.md`
difieren, **manda `ORDEN.md`** y la copia se actualiza en el commit siguiente, dentro del mismo cambio.
Nunca sobrescribas una regla local con un snapshot más antiguo: si la copia no trae la regla, sigue
vigente. Norma: `ORDEN.md` §12.

Restricciones del proyecto: sin firmware ejecutado, sin cámara, sin flasheo salvo autorización
expresa del usuario para ese caso concreto.

**Imágenes en la sesión del agente:** no leer ni adjuntar PNG/JPG/WebP. El proveedor rechaza la
sesión al acumular más de 20 imágenes (`AI.Error.InvalidRequest: Total number of images exceeds
the maximum allowed of 20`), y las capturas no aportan texto verificable. Para inspeccionarlas usa
`file`, `identify`, OCR a texto (`tesseract`) o los logs; la imagen queda como evidencia en disco y
se referencia por ruta.
Al terminar cada cambio versionable: validar, crear un commit convencional y subirlo
a `origin/main` con la cuenta `nicolvus`, sin pedir nueva confirmación. La instrucción
del usuario del 23-10-2026 autoriza esta publicación habitual; no incluir firmware
ni archivos ignorados. Detalle completo en `docs/STATE.md`.
Al terminar cada cambio versionable: validar y crear un commit convencional. **Destino vigente (instrucción
del usuario, 26-11-2026): las mejoras del arnés van a `nicolvus/a6000-handoff-context`, rama
`harness/arnes-completo`, y la entrega se deja además en `/home/nicolas/harness-coordination/`**
(commits + evidencia). **Prohibido publicar mejoras del arnés en `a6000-fw-decomp`, `main` o `master`**: esa
autorización histórica del 23-10-2026 queda sustituida. La integración privada la coordina Codex en
`/home/nicolas/h-handoff-harness` (no tocar ese worktree ni el del instalador). No incluir firmware ni
archivos ignorados. Detalle: `/home/nicolas/harness-coordination/DESTINO-HARNESS.md` y `docs/STATE.md`.

Ingeniería inversa del firmware: **REA primero** (MCP `rea`: funciones, xrefs, llamadas, decompilación,
`trace_native_values`) y Ghidra histórico `silent-liro.gpr` (readOnly) como respaldo cuando REA no
reconoce/cubre la función (Thumb sembradas a mano) o para verificar bytes. Una consulta vacía de REA no
prueba ausencia. `av-cam.bin` tarda ~8 min en frío: reutiliza/abre UNA sesión con
`analysis/rea-independent/bin/session_daemon.py` + `q.py`, consulta por lotes y ciérrala al acabar el hito.
REA y Ghidra comparten motor; verifica lo decisivo contra bytes/instrucciones. Reglas completas:
`docs/STATE.md` § "Política de ingeniería inversa". Foco: obturador electrónico.

Servidor MCP compartido con Claude Code: ver `knowledge/PROGRESS.md` (Fase 6)
para el snippet de `~/.codex/config.toml` necesario para habilitarlo aquí.

## Regla permanente: subagentes de Vibe en DeepSeek V4.1 Flash max

Todo subagente que se abra desde Vibe (`agents.spawn`) debe lanzarse con el perfil
`deepseek-flash-max` (`config_name = "deepseek-flash-max"`, definido en
`~/.vibe/agents/deepseek-flash-max.toml` con `active_model = "deepseek-v4-1-flash-1017"`;
el alias lleva `thinking = "max"` en el `[[models]]` de `~/.vibe/config.toml`). El agente
principal conserva su modelo configurado: esta regla fija solo el modelo de los
subagentes. Si el perfil aún no está cargado en la sesión (tras crearlo hace falta
`/reload`), no lanzar subagentes con otro modelo sin avisar al usuario.

Orden del repositorio: `ORDEN.md` y su gemelo `ORDER.md` son vinculantes (dónde va cada fichero, nombres, estados,
pares ES/EN de la wiki); compruébalo con `python3 scripts/audit/check_order.py` y `python3 -m pytest tests/test_order.py`
antes de cada commit.

Pendientes: `docs/PENDIENTES.md` es el índice maestro de lo que falta. Regla permanente: toda tarea que se haga, descarte o reabra actualiza ese documento en el mismo commit, y todo pendiente nuevo que se descubra se añade allí (ID nuevo, origen y criterio de cierre). No se cierra una fase sin revisarlo.

## Regla permanente: reinicio experimental en cada sesión física

La cámara puede cambiar de lugar, orientación y escena entre sesiones. Antes de cada experimento físico, identificar de nuevo cámara e IP actuales; comprobar Telnet y RemoteShutter, modelo, versión y hashes pertinentes, originales T050, punteros GOT y mapa de memoria. Localizar de nuevo M, cap y demás objetos dinámicos antes de usarlos; no reutilizar direcciones históricas sin verificarlas. Confirmar estabilidad y disponibilidad de la cámara.

Registrar una línea base propia antes de fotografiar: objetivo y focal, apertura, ISO, velocidad efectiva, modo y configuración de obturador, luz, escena y encuadre, temperatura si disponible, balance de blancos, batería y condiciones relevantes. Marcar como desconocido lo que no se pueda medir. Para comparaciones cuantitativas, crear controles en la misma sesión, mantener escena, luz, apertura, ISO y encuadre constantes en lo posible, conservar RAW originales y metadatos, y verificar velocidad efectiva. No comparar sesiones distintas sin demostrar equivalencia.

Distinguir histórico, actual y comparable. Verificar integridad inicial y final, estado de firmware, acceso a memoria y ausencia de modificaciones en cada sesión; registrar condiciones, evidencia y resultados. Solo lecturas y fotografías normales autorizadas: sin escribir RAM, MMIO, firmware ni NVRAM. No hace falta repetir la ingeniería inversa estática; sí toda validación experimental física.
