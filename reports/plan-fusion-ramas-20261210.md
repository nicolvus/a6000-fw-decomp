# Plan: fusionar `audit/cfw-427-aceptacion` en `cfw/422-integrado` (10-12-2026)

Cierra `EMU-RAMAS-MOTOR`. **Plan, no ejecutado.** Medido con `git merge-tree --write-tree` (no toca ningún árbol).

## Estado medido
- Base común `bc7f956f` (05-12). La rama de auditoría aporta 221 commits (cola de parches del motor `scripts/emu/maquina/` hasta `211`, `camara.py`, `docs/emu/DIVERGENCIAS.md`); la integrada, 85 (CFW 4.35, informes, `scripts/emu_pruebas/`, `humo.py`).
- Ficheros tocados: integrada 239, auditoría 163, **en ambas 8**. Fusión simulada: **7 conflictos, todos en documentación**: `docs/PENDIENTES.md`, `docs/STATE.md`, `knowledge/CURRENT.md`, `knowledge/PROGRESS.md` (a mano) y `docs/CORRECTIONS.md`, `docs/OPEN-QUESTIONS.md`, `analysis/s400_open_questions_triage/triage.json` (derivados: se regeneran).
- Ningún conflicto en código: `camara.py`, `orden.txt` y `DIVERGENCIAS.md` solo chocaron en el cherry-pick aislado porque faltaban `180–188`; con la rama entera entran limpios.
- Dependencia oculta: `scripts/emu_pruebas/*` y varios `tests/emu/test_ae_medida_*.py` fijan la ruta absoluta `/home/nicolas/Documents/a6000/work/auditoria-427-codex`. Hoy las medidas de esta rama **corren con el motor de la otra carpeta**.
- Parche `210` duplicado e idéntico (`scripts/emu_pruebas/parches/` y `scripts/emu/maquina/`).

## Pasos
0. **Antes de nada**: confirmar que Codex no escribe en `work/auditoria-427-codex` (`git -C … status`, ficheros modificados en 30 min). La fusión solo **lee** esa rama; no se toca su árbol. Sin RAM extra: no hay QEMU ni REA.
1. Respaldo: `git branch respaldo/integrado-pre-fusion-20261210 cfw/422-integrado`.
2. `git merge --no-ff audit/cfw-427-aceptacion` en `work/camara-integrado`.
3. Conflictos de las 4 docs manuales: **conservar ambos lados** (unión de filas; ids distintos). Comprobar IDs `D-43*` repetidos con texto distinto y renumerar el de la rama integrada si chocan.
4. Regenerar derivados: `knowledge-maintenance` (CORRECTIONS, OPEN-QUESTIONS, triage), `build_subsystem_index.py`.
5. Quitar la ruta absoluta: sustituir `/home/nicolas/Documents/a6000/work/auditoria-427-codex` por la raíz del propio repo (`Path(__file__).resolve().parents[N]` / `$(dirname …)`), en `scripts/emu_pruebas/*` y `tests/emu/test_ae_medida_*.py`. Borrar la copia duplicada del `210` en `scripts/emu_pruebas/parches/` y dejar la de `scripts/emu/maquina/`.
6. Verificación (todo con `pesado.sh`, una sola QEMU, `-n 2` mientras Codex corra):
   - `pytest -n 2` por carpetas `tests/gui`, `tests/lut`, `tests/g57`, `tests/emu` (esperado 427 + los de `test_backup_4b_y_carga.py` y los de la rama de auditoría); ruff sin avisos nuevos.
   - `cadena.py` 76/76 y `ack_753f.py` `ok: true`.
   - `humo.py` completo `ok: true` (~15 min), `humo-referencia.json` sin tocar.
   - Reconstruir el motor desde la cola `1xx–211` y comprobar `strings` (`iso-codigo`, `medida-ae-pl`, `backup-carga`) y que `humo.py` repite con el binario nuevo.
7. Commit de fusión + commit aparte de las rutas relativas + actualizar `EMU-RAMAS-MOTOR` a CERRADO. Sin push; el push lo ordena el usuario.

## Riesgos y reversión
- Riesgo principal: dos agentes escribiendo a la vez en las mismas docs de estado (hay una sola identidad de git). Mitigación: paso 0 y no fusionar mientras otra sesión trabaje.
- Reconstruir el motor es lo único pesado en RAM (compilación): `pesado.sh -m 6G`, sin Firefox/Edge abiertos.
- Reversión: `git reset --hard respaldo/integrado-pre-fusion-20261210` (ningún commit se pierde; la rama de auditoría no se modifica).
- Fuera de alcance: serie de Focus Bracket de 3 y carga USB (esperan datos de cámara).
